"""The release script with stand-ins for gcloud, git and uv: what happens, and in which order."""

import json
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "deploy" / "release.sh"
# Shell functions that take the place of the programs. Bash finds them in its environment, so
# nothing has to be executable: the box in which an agent repairs this app runs no file in /tmp.
STAND_IN = """() {
  echo "NAME $*" >> "$LOG"
  case "NAME $*" in
    "git status"*) printf '%s' "$CHANGES" ;;
    "git rev-parse"*) echo abc1234 ;;
    *"services describe"*) cat "$TRAFFIC" ;;
    *"versions describe"*) [[ " $KEYS " == *" $6 "* ]] && echo projects/1/secrets/key/versions/7 ;;
    "uv run"*) return "$SMOKE" ;;
  esac
}"""
NEEDED = "openrouter-api-key openalex-api-key"
RUNNING = [
    {"revisionName": "app-7", "percent": 100},
    {"revisionName": "app-8", "tag": "candidate", "url": "https://candidate.example"},
]


@pytest.fixture
def release(tmp_path):
    log, traffic = tmp_path / "log", tmp_path / "traffic"
    log.touch()
    traffic.write_text(json.dumps({"status": {"traffic": RUNNING}}))

    def run(*args, smoke=0, changes="", keys=NEEDED):
        env = {
            **{f"BASH_FUNC_{x}%%": STAND_IN.replace("NAME", x) for x in ("gcloud", "git", "uv")},
            "PATH": os.environ["PATH"],
            "PAGE_ORIGIN": "https://page.example",
            "LOG": str(log),
            "TRAFFIC": str(traffic),
            "SMOKE": str(smoke),
            "CHANGES": changes,
            "KEYS": keys,
        }
        done = subprocess.run(["bash", SCRIPT, *args], env=env, capture_output=True, text=True)
        lines = log.read_text().splitlines()
        return done, [x for x in lines if "describe" not in x and not x.startswith("git")]

    return run


def test_visitors_come_only_after_three_good_answers(release):
    done, [deploy, questions, keep_old, switch] = release()
    assert done.returncode == 0, done.stderr
    assert "--no-traffic" in deploy
    assert "--max-instances 1 " in deploy  # the limits per visitor live in its memory
    assert "RELEASE=abc1234" in deploy
    assert "evals.smoke https://candidate.example" in questions
    assert "--update-tags previous=app-7" in keep_old
    assert "--to-tags candidate=100" in switch


def test_a_version_that_answers_badly_never_gets_visitors(release):
    done, calls = release(smoke=1)
    assert done.returncode == 1
    assert "stay on app-7" in done.stderr
    assert not any("update-traffic" in call for call in calls)


def test_a_release_keeps_its_keys(release):
    """With "latest", a new key would reach the visitors whenever the container happens to start
    again. As a number it comes with the next release, which has to answer the questions first."""
    _, [deploy, *_] = release()
    assert "OPENROUTER_API_KEY=openrouter-api-key:7,OPENALEX_API_KEY=openalex-api-key:7" in deploy


def test_nothing_is_released_without_its_keys(release):
    for key in NEEDED.split():
        done, calls = release(keys=key)  # one of them is there, and the other isn't
        assert done.returncode != 0
        assert calls == []


def test_traces_are_an_extra(release):
    """Without a key for LangSmith the app is released all the same, and sends none."""
    done, [deploy, *_] = release()
    assert done.returncode == 0
    assert "langsmith" not in deploy


def test_the_traces_of_visitors_stand_apart_from_those_of_the_laptop(release):
    _, [deploy, *_] = release(keys=f"{NEEDED} langsmith-api-key")
    assert ",LANGSMITH_API_KEY=langsmith-api-key:7" in deploy
    assert "LANGSMITH_PROJECT=evidence-engine " in deploy  # the laptop adds "-dev"


def test_a_release_is_one_commit(release):
    done, calls = release(changes=" M src/evidence_engine/api.py")
    assert done.returncode == 1
    assert calls == []


def test_undo_is_one_command(release):
    done, [switch] = release("undo")
    assert done.returncode == 0
    assert "--to-tags previous=100" in switch
