"""A case is a text with an expected result. Its saved answers stand in a file of their own."""

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from evidence_engine.records import Kind
from evidence_engine.services.saved import Exchange

HERE = Path(__file__).parent
CASES, SAVED, RUNS = HERE / "cases", HERE / "saved", HERE / "runs"


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    text: str
    kind: Kind
    why: str  # why this case is worth having. Its first sentence stands on the page Quality
    expected: dict[str, Any]  # fields of the run and the values they must have
    key_papers: tuple[
        str, ...
    ] = ()  # papers a good search finds, from reviews, not from our search
    # A mistake that we know and haven't repaired: the field that comes out wrong, and why.
    fails_today: dict[str, str] = Field(default_factory=dict)


def load(case_id: str) -> Case:
    return Case.model_validate_json((CASES / f"{case_id}.json").read_text(encoding="utf-8"))


def all_ids() -> list[str]:
    return sorted(file.stem for file in CASES.glob("*.json"))


def load_saved(case_id: str) -> list[Exchange]:
    file = SAVED / f"{case_id}.json"
    if not file.exists():
        return []
    return [Exchange.model_validate(e) for e in json.loads(file.read_text(encoding="utf-8"))]


def invented(saved: list[Exchange]) -> bool:
    """Did a person make up its papers? Then they stand in this one file and nowhere else."""
    return any(e.step == "search" and e.by == "hand" for e in saved)


def renewed(saved: list[Exchange], sent: list[Exchange]) -> list[Exchange]:
    """The saved answers as they are, now with the fingerprints of what our code sends today."""
    now = {e.step: e.request for e in sent}
    return [e.model_copy(update={"request": now.get(e.step, e.request)}) for e in saved]


def key_paper_read(case: Case, given: list[dict[str, Any]]) -> bool | None:
    """Was one of its key papers among those that the model got to read? None: it names none."""
    wanted = set(case.key_papers)
    return any({paper["id"], paper["doi"]} & wanted for paper in given) if wanted else None


def folder_for(name: str | None = None) -> Path:
    """Runs with the same name, such as replays, overwrite each other. Without a name, a run gets
    the next number and is kept, the first one too."""
    numbers = [int(f.name) for f in RUNS.glob("[0-9]*") if f.name.isdigit()]
    folder = RUNS / (name or f"{max(numbers, default=0) + 1:04}")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def records(folder: Path) -> list[dict[str, Any]]:
    """What a run left in its folder: a file for each case, or one file with SciFact's pairs."""
    files = sorted(f for f in folder.glob("*.json") if f.name not in ("summary.json", "human.json"))
    read = [json.loads(f.read_text(encoding="utf-8")) for f in files]
    return [r for one in read for r in (one if isinstance(one, list) else [one])]


def save(case_id: str, exchanges: list[Exchange]) -> None:
    """One exchange a line: a changed answer is then one changed line in a pull request."""
    lines = ",\n".join(
        json.dumps(e.model_dump(exclude_defaults=True), ensure_ascii=False) for e in exchanges
    )
    SAVED.mkdir(exist_ok=True)
    (SAVED / f"{case_id}.json").write_text(f"[\n{lines}\n]\n", encoding="utf-8")
