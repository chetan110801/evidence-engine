"""The structure of the code, as a test: which part may know which.

If a step imported the live services, no test and no eval could put saved answers in their place.
"""

import ast
import sys
from pathlib import Path

import httpx2
import pytest

import evidence_engine

HOME = Path(evidence_engine.__file__).parent


def imports(file: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            found |= {node.module} | {f"{node.module}.{name.name}" for name in node.names}
        elif isinstance(node, ast.Import):
            found |= {name.name for name in node.names}
    return found


def test_no_test_reaches_the_internet():
    """What every test is kept from (conftest.py), so that none asks a real service by mistake."""
    with pytest.raises(pytest.fail.Exception, match="a test wants to reach 'nobody"):
        httpx2.get("https://nobody.invalid")  # no such address exists, whatever happens


def test_steps_and_pipelines_know_the_interface_and_no_real_service():
    for file in [
        *(*HOME.glob("steps/*.py"), *HOME.glob("documents/asking/*.py")),
        *(HOME / "pipeline.py", HOME / "waiting.py"),
    ]:
        known = imports(file)
        assert not known & {"httpx2", "evidence_engine.services.live", "fastapi"}, file.name


def test_only_three_steps_can_use_the_language_model():
    """None of them checks anything. And the check knows no service at all."""
    users = {f.stem for f in HOME.rglob("*.py") if "evidence_engine.services.form" in imports(f)}
    assert users == {"query", "judge", "answer"}
    for check in (HOME / "steps/check.py", HOME / "documents/asking/check.py"):
        assert not any("services" in name for name in imports(check))


def test_your_own_documents_stand_apart():
    """Queries stand in one file. What answers from papers doesn't know that there are accounts."""
    talks = {f.name for f in HOME.rglob("*.py") if "psycopg" in imports(f)}
    assert talks == {"store.py", "migrate.py"}
    for file in HOME.rglob("*.py"):
        if "documents" not in file.parts and file.name != "api.py":
            assert not any("documents" in name for name in imports(file)), file.name


def test_the_reader_of_files_knows_nothing_that_is_worth_stealing():
    """No network, no database, no settings: a file that takes it over finds nothing in there."""
    ours = "evidence_engine.documents.reading"
    for file in HOME.glob("documents/reading/*.py"):
        for name in imports(file):
            first = name.split(".")[0]
            assert name.startswith(ours) or first in {"pypdfium2", *sys.stdlib_module_names}, name
            assert first not in {"socket", "urllib", "http", "ssl"}, name


def test_the_app_never_needs_the_evals():
    for file in HOME.rglob("*.py"):
        assert not any(name.split(".")[0] == "evals" for name in imports(file)), file.name
