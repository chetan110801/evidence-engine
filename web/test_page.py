"""The built page in a real browser, with the real API and saved answers behind it.

Not part of a plain `pytest`, because it needs the built page (web/out) and a browser:

    uv run --group browser playwright install --with-deps --only-shell chromium   # once
    uv run --group browser pytest web
"""

import asyncio
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright

from evals import cases
from evidence_engine.api import create_app
from evidence_engine.services.interface import Json
from evidence_engine.services.saved import SavedServices

BUILT = Path(__file__).parent / "out"
CLAIM = "Power posing increases testosterone"


class Held(SavedServices):
    """The saved answers of all cases. The reading step waits until the test lets it go."""

    def __init__(self) -> None:
        super().__init__(e for case in cases.all_ids() for e in cases.load_saved(case))
        self.go = threading.Event()

    async def model(self, step: str, body: Json) -> Json:
        if step == "judge":
            await asyncio.to_thread(self.go.wait, 10)
        return await super().model(step, body)


@pytest.fixture
def services(tmp_path, monkeypatch):
    """The API and the page, at the addresses they have on a laptop."""
    assert (BUILT / "index.html").exists(), "build the page first: npm run build"
    monkeypatch.chdir(tmp_path)  # no .env here, so no key is loaded
    services = Held()
    api = uvicorn.Server(uvicorn.Config(create_app(services), port=8000, log_config=None))
    files = partial(SimpleHTTPRequestHandler, directory=BUILT)
    page = ThreadingHTTPServer(("127.0.0.1", 3000), files)
    threads = [threading.Thread(target=run, daemon=True) for run in (api.run, page.serve_forever)]
    for thread in threads:
        thread.start()
    for _ in range(500):
        if not api.started:
            time.sleep(0.01)
    assert api.started, "the API didn't start: is port 8000 taken?"
    yield services
    services.go.set()
    api.should_exit = True
    page.shutdown()
    for thread in threads:
        thread.join(10)
    page.server_close()


@pytest.fixture
def phone(services):
    """The page on a small phone, 360 pixels wide. Afterwards: no error, and nothing too wide."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 360, "height": 740})
        errors = []
        page.on("pageerror", errors.append)
        page.goto("http://localhost:3000")
        yield page
        width = page.evaluate("document.documentElement.scrollWidth")
        browser.close()
    assert errors == []
    assert width <= 360


def ask(phone, text):
    phone.get_by_label("A question or a claim").fill(text)
    phone.get_by_role("button", name="Ask").click()


def test_a_visitor_types_a_claim(phone, services):
    result = phone.get_by_role("region", name="Result")
    ask(phone, CLAIM)

    # The papers are there before the model has read them, and nobody can ask twice.
    expect(phone.get_by_role("status")).to_have_text("Reading 12 papers…")
    expect(result.get_by_role("link")).to_have_count(12)
    expect(result.locator("blockquote")).to_have_count(0)
    expect(phone.get_by_role("button", name="Asking…")).to_be_disabled()

    services.go.set()
    expect(result).to_contain_text("Papers disagree")
    expect(result).to_contain_text("1 supports · 5 contradict")
    expect(result.locator("blockquote")).to_have_count(6)
    expect(phone.get_by_role("button", name="Ask")).to_be_enabled()

    # Every number in the answer leads to a paper with its quote.
    marks = [mark.get_attribute("href") for mark in result.locator("a[href^='#']").all()]
    assert marks
    for mark in marks:
        expect(result.locator(f"{mark} blockquote")).to_be_visible()


def test_when_something_fails_the_visitor_reads_a_sentence(phone):
    result = phone.get_by_role("region", name="Result")
    ask(phone, "No saved case has this text")
    expect(result).to_contain_text("Something went wrong on our side")

    phone.context.set_offline(True)
    ask(phone, CLAIM)
    expect(result).to_contain_text("The app can't be reached")

    # The examples are part of the page: they work without the API.
    phone.get_by_role("button", name=CLAIM).click()
    expect(result.locator("blockquote")).to_have_count(6)
