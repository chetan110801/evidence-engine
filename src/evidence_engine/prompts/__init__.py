"""The instructions for the model, one file for each step that uses it."""

from importlib.resources import files


def load(name: str) -> str:
    return files(__name__).joinpath(f"{name}.md").read_text(encoding="utf-8")
