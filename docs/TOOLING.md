# Tooling: the small decisions

One line each: the choice, why, and what else was considered. The decisions that shape the product are in [DECISIONS.md](DECISIONS.md). The owner can overrule any line here.

## 21 December 2026 · the skeleton
- **Python 3.14** (installed by uv, 3.14.x only), not 3.15: one version on the laptop, in CI and in the container, and nothing in 3.15 that we need. Moving up is a decision.
- **src layout, built with uv_build**: tests import the installed package, never a file that happens to sit in the working folder.
- **ty 1.5 as the type checker**, not mypy 2.5 or pyright: stable since 1.0 (1 Dec 2026), much faster, and the same toolchain as uv and ruff. Astral reports 95% typing-spec conformance against mypy's 57%.
- **Ruff for lint and format**, line length 100, rules E/W/F/I/B/UP/SIM/C4/RUF/S/PT/N/DTZ/T20/LOG/G/ASYNC/ANN; tests may skip annotations and use `assert`.
- **One version of each tool, in uv.lock**: ruff and ty run in pre-commit through `uv run`, so the editor, the hooks and CI all use the locked versions. The remote hooks (hygiene checks, uv-lock, gitleaks) are pinned by tag.
- **pre-commit 4.7**, not prek: the standard. prek is a faster drop-in that reads the same config, if hook time ever matters.
- **Secrets are caught in three places**: gitleaks in pre-commit (staged changes), gitleaks in CI (every commit, since local hooks can be skipped), and GitHub's secret scanning with push protection (free for public repos, switched on).
- **`uv audit` in CI**: the locked dependencies are checked against the OSV vulnerability database on every PR. It's still marked experimental in uv 0.14, so CI opts in explicitly.
- **Settings with pydantic-settings**: plain variable names (APP_ENV, LOG_LEVEL, LOG_FORMAT), read once through `get_settings()`, frozen. `hide_input_in_errors=True`, because without it a wrong value is printed in the startup error, and that could be a key pasted into the wrong line (tested).
- **Logging: the standard library plus a 40-line JSON formatter**, not structlog or python-json-logger: no dependency, and the field names are the ones Cloud Logging reads (`severity`, `message`, `time`). The request ID comes from a ContextVar, so concurrent requests never mix. `LOG_FORMAT=console` gives readable lines locally.
- **GitHub Actions pinned by commit SHA**, with the version in a comment: a tag can be moved to point at malicious code (the tj-actions compromise, March 2025). Dependabot updates the SHAs.
- **CI runs on `ubuntu-24.04`**, pinned rather than `ubuntu-latest`, so the runner changes only when we decide.
- **Dependabot for uv, pre-commit and GitHub Actions**, weekly, minor and patch updates grouped, with a 7-day cooldown after each release (its default is 3).
- **AGENTS.md only, no CLAUDE.md**: Claude Code reads AGENTS.md itself when there's no CLAUDE.md (since v2.1.277, September 2026); a CLAUDE.md would replace it rather than add to it.
- **Line endings normalised to LF** (`.gitattributes`): the repo is edited from Windows and Linux.
- **Conventional Commits** (`feat:`, `fix:`, `docs:`, `chore:`) and matching branch prefixes: a history that reads like a changelog.

## 26 December 2026 · smaller before the first commit
- **No database and no folder for decision records (ADRs).** The first draft had a local Postgres and an ADR template. The design needs neither: OpenAlex holds the papers, and [DECISIONS.md](DECISIONS.md) holds the decisions.
