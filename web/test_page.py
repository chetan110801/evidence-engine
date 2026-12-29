"""The built pages in a real browser, with the real API and saved answers behind them.

Not part of a plain `pytest`, because it needs the built page (web/out) and a browser:

    uv run --group browser playwright install --with-deps --only-shell chromium   # once
    uv run --group browser pytest web
"""

import asyncio
import re
import threading
import time
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright

from evals import cases
from evals.lab import create_lab
from evidence_engine.api import create_app
from evidence_engine.services.interface import Json
from evidence_engine.services.saved import SavedServices

BUILT = Path(__file__).parent / "out"
CLAIM = "Power posing increases testosterone"
STEPS = ["Limit", "Query", "Search", "Prepare", "Judge", "Check", "Record"]


class Held(SavedServices):
    """The saved answers of all cases. The reading step waits until the test lets it go."""

    def __init__(self) -> None:
        super().__init__(e for case in cases.all_ids() for e in cases.load_saved(case))
        self.go = threading.Event()

    async def model(self, step: str, body: Json) -> Json:
        if step == "judge":
            await asyncio.to_thread(self.go.wait, 10)
        return await super().model(step, body)


@contextmanager
def running(app):
    """The API at the address it has on a laptop."""
    assert (BUILT / "index.html").exists(), "build the page first: npm run build"
    api = uvicorn.Server(uvicorn.Config(app, port=8000, log_config=None))
    thread = threading.Thread(target=api.run, daemon=True)
    thread.start()
    for _ in range(500):
        if not api.started:
            time.sleep(0.01)
    assert api.started, "the API didn't start: is port 8000 taken?"
    try:
        yield
    finally:  # also after a failed test. Otherwise the next ones fail as well, at the taken port
        api.should_exit = True
        thread.join(10)


@pytest.fixture
def services(tmp_path, monkeypatch):
    """What visitors have: the API, and the page from another address."""
    monkeypatch.chdir(tmp_path)  # no .env here, so no key is loaded
    services = Held()
    page = ThreadingHTTPServer(
        ("127.0.0.1", 3000), partial(SimpleHTTPRequestHandler, directory=BUILT)
    )
    thread = threading.Thread(target=page.serve_forever, daemon=True)
    thread.start()
    with running(create_app(services)):
        yield services
        services.go.set()
    page.shutdown()
    thread.join(10)
    page.server_close()


@contextmanager
def browser_at(address, width):
    """A page in a browser. Afterwards: no error, and nothing wider than the screen."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": 740})
        errors = []
        page.on("pageerror", errors.append)
        page.goto(address)
        yield page
        seen = page.evaluate("document.documentElement.scrollWidth")
        browser.close()
    assert errors == []
    assert seen <= width


@pytest.fixture
def phone(services):
    with browser_at("http://localhost:3000", 360) as page:
        yield page


def ask(page, text):
    page.get_by_label("A question or a claim").fill(text)
    page.get_by_role("button", name="Ask", exact=True).click()


def step(page, name):
    """A step's row, with its state in the class."""
    return page.get_by_role("region", name="Steps").locator("li").nth(STEPS.index(name))


def test_a_visitor_types_a_claim_and_watches_the_steps(phone, services):
    result = phone.get_by_role("region", name="Result")
    expect(step(phone, "Judge")).to_have_class("waiting")
    ask(phone, CLAIM)

    # The papers are there before the model has read them, and nobody can ask twice.
    expect(phone.get_by_role("status")).to_have_text("Reading 12 papers…")
    expect(result.get_by_role("link")).to_have_count(12)
    expect(result.locator("blockquote")).to_have_count(0)
    expect(phone.get_by_role("button", name="Asking…")).to_be_disabled()
    for name in STEPS[:4]:
        expect(step(phone, name)).to_have_class("done")
    expect(step(phone, "Search")).to_contain_text("22 papers match")
    expect(step(phone, "Judge")).to_have_class("running")
    expect(step(phone, "Check")).to_have_class("waiting")

    services.go.set()
    expect(result).to_contain_text("Papers disagree")
    expect(result).to_contain_text("1 supports · 4 contradict")
    expect(result.locator("blockquote")).to_have_count(5)
    expect(phone.get_by_role("button", name="Ask", exact=True)).to_be_enabled()
    for name in STEPS:
        expect(step(phone, name)).to_have_class("done")
    expect(step(phone, "Check")).to_contain_text("5 quotes stand in their papers, 0 refused")

    # Every number in the answer leads to a paper with its quote.
    marks = [mark.get_attribute("href") for mark in result.locator("a[href^='#']").all()]
    assert marks
    for mark in marks:
        expect(result.locator(f"{mark} blockquote")).to_be_visible()


def test_when_something_fails_the_visitor_reads_a_sentence(phone):
    result = phone.get_by_role("region", name="Result")
    ask(phone, "No saved case has this text")
    expect(result).to_contain_text("Something went wrong on our side")
    expect(step(phone, "Query")).to_have_class("failed")

    phone.context.set_offline(True)
    ask(phone, CLAIM)
    expect(result).to_contain_text("The app can't be reached")

    # The examples are part of the page: they play without the API.
    phone.get_by_role("button", name=CLAIM).click()
    expect(result.locator("blockquote")).to_have_count(5)
    expect(result).to_contain_text("A real answer that we saved")
    expect(step(phone, "Judge")).to_contain_text("4.0 s")  # the time of the real request


def test_the_lab_breaks_a_part_and_judges_what_comes_out(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with running(create_lab(pace=0)), browser_at("http://localhost:8000/lab/", 1200) as page:
        result = page.get_by_role("region", name="Result")
        judged = page.get_by_role("region", name="What the evals say")
        page.get_by_role("button", name=CLAIM).click()
        expect(judged).to_contain_text("✓ label: Papers disagree")

        page.get_by_label("The model changes a quote").check()
        expect(page.get_by_text("Step 6 doesn't find that quote")).to_be_visible()
        page.get_by_role("button", name=CLAIM).click()
        expect(result).to_contain_text("0 support · 4 contradict")
        expect(judged).to_contain_text("✓ No rule is broken")
        expect(judged).to_contain_text("✗ label: Contradicted. This case expects: Papers disagree")
        step(page, "Check").locator("summary").click()
        expect(step(page, "Check").locator("s")).to_contain_text("certainly")

        # Chosen while a question runs, a switch waits for the next question.
        page.get_by_label("The paper search is down").check()
        page.get_by_role("button", name=CLAIM).click()
        page.get_by_label("Nothing", exact=True).check()
        expect(step(page, "Search")).to_have_class("failed")
        expect(step(page, "Search")).to_contain_text("HTTP 503")
        expect(step(page, "Judge")).to_have_class("skipped")

        # Step 6 alone, with a quote that lost its "no".
        check = page.get_by_role("region", name="Try the check")
        check.get_by_role("button", name="Check it").click()
        expect(check.get_by_role("status")).to_contain_text("turn its meaning")
        check.get_by_role("button", name="Word for word").click()
        expect(check.get_by_role("status")).to_contain_text("It counts")

        evals = page.get_by_role("region", name="The evals")
        evals.get_by_role("button", name="Run all cases").click()
        count = re.compile(rf"\d+ of {len(cases.all_ids())} passed.*Rules broken: 0", re.DOTALL)
        expect(evals.get_by_role("status")).to_have_text(count)


def test_the_lab_says_which_mistakes_we_know(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    load, why = cases.load, "The label is too strict."
    known = {"expected": {"label": "Supported"}, "fails_today": {"label": why}}

    def spoilt(case_id):
        case = load(case_id)
        return case.model_copy(update=known if case.text == CLAIM else {"fails_today": {}})

    monkeypatch.setattr(cases, "load", spoilt)
    with running(create_lab(pace=0)), browser_at("http://localhost:8000/lab/", 360) as page:
        page.get_by_role("button", name=CLAIM).click()
        judged = page.get_by_role("region", name="What the evals say")
        expect(judged).to_contain_text(f"This case expects: Supported. We know: {why}")
        evals = page.get_by_role("region", name="The evals", exact=True)
        evals.get_by_role("button", name="Run all cases").click()
        expect(evals.get_by_role("status")).to_contain_text("1 failed because of a mistake that we")
        expect(evals.get_by_text(f"We know: {why}")).to_be_visible()


def test_two_cases_with_the_same_words_stay_apart(tmp_path, monkeypatch):
    """Whoever has chosen the second one and presses Ask gets the second one again."""
    monkeypatch.chdir(tmp_path)
    texts = {case_id: cases.load(case_id).text for case_id in cases.all_ids()}
    first, second = [case_id for case_id in texts if texts[case_id] == texts["retracted"]]
    with running(create_lab(pace=0)), browser_at("http://localhost:8000/lab/", 1200) as page:
        with page.expect_request("**/v1/lab/switch") as chosen:
            page.get_by_role("button", name=texts[second]).nth(1).click()
        assert chosen.value.post_data_json["case"] == second
        expect(page.get_by_role("region", name="What the evals say")).to_be_visible()
        with page.expect_request("**/v1/lab/switch") as again:
            page.get_by_role("button", name="Ask", exact=True).click()
        assert again.value.post_data_json["case"] == second != first


def test_the_lab_says_so_when_it_isnt_running(services):
    with browser_at("http://localhost:3000/lab/", 360) as page:
        expect(page.get_by_text("The lab isn't running")).to_be_visible()
