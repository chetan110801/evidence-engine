"""The built pages in a real browser, with the real API and saved answers behind them.

Not part of a plain `pytest`, because it needs the built page (web/out) and a browser:

    uv run --group browser playwright install --with-deps --only-shell chromium   # once
    uv run --group browser pytest web
"""

import asyncio
import json
import logging
import re
import threading
import time
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import uvicorn
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import expect, sync_playwright
from pydantic import SecretStr

from evals import cases, quality
from evals.lab import Records, create_lab
from evidence_engine.api import create_app
from evidence_engine.services.interface import Json
from evidence_engine.services.saved import SavedServices
from evidence_engine.services.traces import Traces
from evidence_engine.settings import get_settings
from tests.conftest import nobody_outside  # noqa: F401 - the rule for all tests

BUILT = Path(__file__).parent / "out"
SAVED = Path(__file__).parent / "lib" / "examples"
CLAIM = "Power posing increases testosterone"
LANGUAGES = "Speaking two languages delays dementia"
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


@pytest.fixture
def records():
    """What the app writes down about each question."""
    records = Records()
    log = logging.getLogger("evidence_engine.request")
    log.addHandler(records)
    yield records
    log.removeHandler(records)


class Reports(logging.Handler):
    """What the app writes down when somebody calls an answer wrong."""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.seen: list[Json] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.seen.append(vars(record)["report"])


@pytest.fixture
def reports():
    reports = Reports()
    log = logging.getLogger("evidence_engine.report")
    log.addHandler(reports)
    yield reports.seen
    log.removeHandler(reports)


def the_only(records):
    """The app notices a moment later that a visitor has gone."""
    for _ in range(100):
        if not records.runs:
            time.sleep(0.05)
    [run] = records.runs.values()
    return run


@contextmanager
def browser_at(address, width, scheme="light"):
    """A page in a browser. Afterwards: no error, and nothing wider than the screen."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": 740}, color_scheme=scheme)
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


BROKEN_WORDS = r"""() => {
  const texts = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const broken = [], part = document.createRange();
  while (texts.nextNode())
    for (const word of texts.currentNode.data.matchAll(/[\p{L}\p{N}%$.,']+/gu)) {
      if (word[0].length > 20) continue; // an address may be broken: it's wider than a phone
      part.setStart(texts.currentNode, word.index);
      part.setEnd(texts.currentNode, word.index + word[0].length);
      const lines = new Set([...part.getClientRects()].map((r) => Math.round(r.top)));
      if (lines.size > 1) broken.push(word[0]);
    }
  return broken;
}"""


# What is just fading in can't be read yet, and that's no mistake. What turns for ever isn't
# waited for.
NOTHING_MOVES = """() => Promise.all(
  document.getAnimations()
    .filter((move) => move.effect.getComputedTiming().iterations !== Infinity)
    .map((move) => move.finished.catch(() => null)),
).then(() => true)"""


def everybody_can_use(page):
    """The checks of axe-core for WCAG 2.2, levels A and AA: text that can be read, a name for
    everything that can be pressed, and enough room to press it."""
    page.evaluate(NOTHING_MOVES)
    levels = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"]
    found = Axe().run(page, options={"runOnly": levels, "resultTypes": ["violations"]})
    assert found.violations_count == 0, found.generate_report()
    # WCAG lets links inside a sentence be smaller. A thumb doesn't.
    small = page.locator("button, [data-slot=source], [data-slot=square]").evaluate_all(
        "all => all.filter(a => a.offsetHeight < 24 || a.offsetWidth < 24).map(a => a.outerHTML)"
    )
    assert small == []
    assert page.evaluate(BROKEN_WORDS) == []


def press(page, name):
    page.get_by_role("button", name=name, exact=True).click()


def open_tab(page, name):
    page.get_by_role("tab", name=name, exact=True).click()


def ask(page, text):
    page.get_by_label("A question or a claim").fill(text)
    press(page, "Ask")


def saved(page, text):
    """The card of a saved answer."""
    return page.get_by_role("region", name="Already answered").get_by_role("link", name=text)


def start(page):
    """The title of the start page. It goes away with the first question."""
    return page.get_by_role("heading", name="What do research papers say about it?")


def headline(page):
    """The largest line of an answer: what happens right now, and later the conclusion."""
    return page.get_by_role("region", name="Result").get_by_role("status")


def step(page, name):
    """A step in the list beside the papers. It says itself how far it is."""
    steps = page.get_by_role("complementary", name="Steps").get_by_role("listitem")
    return steps.nth(STEPS.index(name))


def in_full(page, name):
    """The same step with everything about it."""
    return page.locator("#every-step > li").nth(STEPS.index(name))


def test_the_first_look_shows_what_an_answer_is_made_of(phone):
    expect(phone.get_by_text("Free, no sign-up. About 8 seconds.")).to_be_visible()
    sample, answer = phone.get_by_role("figure"), read_saved("power-posing")["answer"]
    expect(sample).to_contain_text(f"One paper about the claim {CLAIM}")
    quotes = [row["quote"] for row in answer["judgements"] if row["stance"] == "contradicts"]
    assert sample.locator("mark").inner_text() in quotes  # word for word, on the first page too

    for file in SAVED.glob("*.json"):
        one = read_saved(file.stem)
        card = saved(phone, one["text"])
        expect(card).to_contain_text(one["answer"]["label"] or "A question: no label")
        sides = [row["stance"] for row in one["answer"]["judgements"]]
        for side in ("supports", "contradicts", "answers"):
            patches = card.locator(f"[data-slot=patch][data-side={side}]")
            expect(patches).to_have_count(sides.count(side))
    expect(saved(phone, "Ganymede")).to_contain_text("2 papers read, none says it")
    expect(phone.get_by_text("Free, no sign-up")).to_have_count(1)
    sample.get_by_role("link", name=CLAIM).click()  # from the one paper to the whole answer
    expect(headline(phone)).to_have_text("Papers disagree")


def read_saved(name):
    return json.loads((SAVED / f"{name}.json").read_text(encoding="utf-8"))


def test_a_saved_answer_has_an_address_and_opens_at_once(phone):
    result = headline(phone)
    saved(phone, LANGUAGES).click()
    expect(result).to_have_text("Papers disagree")
    expect(phone.get_by_role("heading", name=LANGUAGES)).to_be_focused()
    assert phone.evaluate("scrollY") == 0  # its card stood far below
    assert phone.url.endswith("/#two-languages")

    phone.go_back()
    expect(start(phone)).to_be_visible()
    expect(result).to_have_count(0)
    expect(phone.get_by_label("A question or a claim")).to_have_value("")
    phone.go_forward()
    expect(result).to_have_text("Papers disagree")

    # Somebody got the address from a friend.
    phone.goto("about:blank")
    phone.goto("http://localhost:3000/#fast-radio-bursts")
    expect(result).to_have_text("7 papers answer it")
    expect(phone.get_by_label("A question or a claim")).to_have_value(
        "What causes fast radio bursts?"
    )


EARLY_CLICK = """
const write = history.replaceState;
history.replaceState = function (...given) {
  history.replaceState = write;
  location.hash = "#power-posing"; // somebody presses the card right now,
  return write.apply(this, given); // and the framework writes the old address back
};"""


def test_a_click_isnt_lost_while_the_page_is_starting(phone):
    phone.add_init_script(EARLY_CLICK)
    phone.goto("http://localhost:3000/")
    expect(headline(phone)).to_have_text("Papers disagree")
    assert phone.url.endswith("/#power-posing")


# The seconds of the steps alone. While it ran, the page counted those that the visitor had waited.
WORKED = re.compile(r"\d+\.\d s of work, \$\d")


def test_back_leads_to_the_start_and_not_out_of_the_app(phone, services, records):
    ask(phone, CLAIM)
    expect(headline(phone)).to_have_text("Reading 12 papers")
    assert phone.url.endswith("/#answer")  # nobody finds the question in the address
    phone.go_back()
    expect(start(phone)).to_be_visible()
    assert the_only(records)["left"]  # nobody waits any more, so the work has stopped, too
    services.go.set()
    phone.go_forward()
    expect(headline(phone)).to_have_text("Stopped")

    press(phone, "Ask")  # the question still stands in the box
    expect(headline(phone)).to_have_text("Papers disagree")
    phone.go_back()
    expect(start(phone)).to_be_visible()
    phone.go_forward()  # an answer is kept as long as the page is open
    expect(headline(phone)).to_have_text("Papers disagree")
    expect(phone.get_by_label("A question or a claim")).to_have_value(CLAIM)


def test_a_visitor_types_a_claim_and_watches_the_steps(phone, services):
    result = phone.get_by_role("region", name="Result")
    ask(phone, CLAIM)

    # The papers are there before the model has read them.
    expect(headline(phone)).to_have_text("Reading 12 papers")
    expect(result.get_by_role("group", name="12 papers to read")).to_be_visible()
    expect(result.get_by_role("link")).to_have_count(12)
    expect(phone.locator("blockquote")).to_have_count(0)
    expect(result).to_contain_text(re.compile(r"Step 5 of 7, \d+\.\d seconds so far"))
    for name in STEPS[:4]:
        expect(step(phone, name)).to_have_attribute("data-state", "done")
    expect(step(phone, "Judge")).to_have_attribute("data-state", "running")
    expect(step(phone, "Judge")).to_contain_text("Judge, running")  # for whoever listens
    expect(step(phone, "Judge")).to_contain_text("The model reads the 12 abstracts")
    expect(step(phone, "Check")).to_have_attribute("data-state", "waiting")

    services.go.set()
    expect(headline(phone)).to_have_text("Papers disagree")
    expect(result.get_by_role("group", name="1 supports")).to_have_text("1 supports1")
    expect(result.get_by_role("group", name="4 contradict").get_by_role("link")).to_have_count(4)
    expect(result.get_by_role("group", name="7 don't say").get_by_role("link")).to_have_count(7)
    expect(phone.locator("blockquote")).to_have_count(5)
    quote = phone.locator("#paper-1 blockquote")
    expect(quote).to_contain_text("High-power posers experienced elevations in testosterone")
    expect(phone.get_by_role("button", name="Ask", exact=True)).to_be_enabled()

    # What every answer says about itself, and the page about the question.
    expect(result).to_contain_text(WORKED)
    expect(result).to_contain_text("It doesn't say what is true")
    expect(result).to_contain_text("It can be wrong: open the papers before you rely on it")
    expect(phone.get_by_role("contentinfo")).to_contain_text(
        "We keep it and the answer for 30 days"
    )
    expect(phone.get_by_role("contentinfo")).to_contain_text("it isn't medical advice")

    # What stands behind it: one press away each.
    expect(phone.get_by_role("tab", name="Evidence", selected=True)).to_be_visible()
    press(phone, "See every step")
    expect(phone.get_by_role("tab", name="Evidence", selected=False)).to_be_visible()
    expect(in_full(phone, "Search")).to_contain_text("22 papers match")
    expect(in_full(phone, "Check")).to_contain_text("5 quotes stand in their papers, 0 refused")
    open_tab(phone, "Also read (7)")
    expect(phone.get_by_role("region", name="Behind the answer").get_by_role("link")).to_have_count(
        7
    )


def test_the_clock_counts_from_the_press(phone):
    """An app that has slept answers late, and the visitor has waited for that as well."""
    phone.route("**/v1/ask", lambda route: (time.sleep(1.5), route.continue_()))
    ask(phone, CLAIM)
    expect(headline(phone)).to_have_text("Reading 12 papers")
    said = phone.get_by_text("seconds so far")
    for line in (said.first, said.last):  # under the headline, and under the steps
        assert float(re.search(r"([\d.]+) seconds", line.inner_text())[1]) >= 1.5


def test_every_number_leads_to_its_paper(phone, services):
    services.go.set()
    ask(phone, LANGUAGES)
    expect(headline(phone)).to_have_text("Papers disagree")
    expect(phone.locator("blockquote")).to_have_count(6)  # three on each side at first
    numbers = phone.locator("[data-slot=sentences]").get_by_role("link")
    assert numbers.count() >= 10
    for number in numbers.all():
        n = number.inner_text()
        open_tab(phone, "How it was made")  # from wherever the visitor is
        number.click()
        paper = phone.locator(f"#paper-{n}")
        expect(paper).to_be_focused()
        expect(paper.locator("blockquote")).to_be_in_viewport()
    # Paper 6 is the one that says nothing about it.
    phone.get_by_role("link", name="Paper 6, which doesn't count").click()
    expect(phone.locator("#paper-6")).to_be_focused()
    expect(phone.locator("#paper-6 blockquote")).to_have_count(0)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_pointer_sees_what_stands_behind_a_number(services, scheme):
    with browser_at("http://localhost:3000/#power-posing", 1200, scheme) as page:
        answer, card = read_saved("power-posing"), page.locator("[data-slot=hover-card]")
        third = answer["answer"]["judgements"][2]
        [paper] = [one for one in answer["papers"]["papers"] if one["n"] == third["paper"]]
        page.locator("[data-slot=sentences]").get_by_role("link").nth(2).hover()
        expect(card).to_contain_text(paper["title"])
        expect(card.locator("mark")).to_have_text(third["quote"])
        everybody_can_use(page)
        page.get_by_role("link", name="Paper 6, which doesn't count").hover()
        expect(card).to_contain_text("No checked sentence from this one")
        page.mouse.move(5, 5)
        expect(card).to_have_count(0)


def test_nothing_opens_while_the_mouse_rests(services):
    """After a press, another page lies under the mouse. Nobody has pointed at what stands there."""
    with browser_at("http://localhost:3000/#power-posing", 390) as page:
        number = page.get_by_role("link", name="Paper 3, which contradicts it").first.bounding_box()
        here = number["x"] + number["width"] / 2, number["y"] + number["height"] / 2
        page.goto("http://localhost:3000")
        higher = "(card, y) => scrollBy(0, card.getBoundingClientRect().top + 20 - y)"
        saved(page, CLAIM).evaluate(higher, here[1])
        page.mouse.click(*here)
        expect(headline(page)).to_have_text("Papers disagree")
        under = "([x, y]) => document.elementFromPoint(x, y).closest('a')?.textContent === '3'"
        page.wait_for_function(under, arg=here)
        page.wait_for_timeout(600)  # twice as long as a preview needs
        preview = page.locator("[data-slot=hover-card]")
        expect(preview).to_have_count(0)
        page.mouse.move(5, 5)
        page.mouse.move(*here)  # now somebody does
        expect(preview).to_be_visible()


def test_stop_ends_the_work_and_not_only_the_waiting(phone, services, records):
    ask(phone, CLAIM)
    expect(headline(phone)).to_have_text("Reading 12 papers")
    press(phone, "Stop")
    expect(headline(phone)).to_have_text("Stopped")
    expect(step(phone, "Judge")).to_have_attribute("data-state", "skipped")
    run = the_only(records)
    assert run["left"]
    assert run["judgements"] == []
    phone.wait_for_timeout(300)
    expect(headline(phone)).to_have_text("Stopped")  # and it stays like that
    expect(phone.get_by_role("complementary", name="Steps")).to_contain_text(WORKED)

    # Some people always press twice. By then the button says "Stop".
    services.go.set()
    phone.get_by_role("button", name="Ask", exact=True).dblclick()
    expect(headline(phone)).to_have_text("Papers disagree")


def test_nobody_waits_until_a_trace_has_left(phone, services, monkeypatch):
    """The answer is there, and the API still holds the connection."""
    left = threading.Event()

    async def slow(self, run):
        await asyncio.to_thread(left.wait, 10)

    monkeypatch.setattr(Traces, "send", slow)
    services.go.set()
    ask(phone, CLAIM)
    expect(headline(phone)).to_have_text("Papers disagree")
    ask(phone, LANGUAGES)  # the button is back, and it works
    expect(phone.locator("#paper-1")).to_contain_text("bilingual", ignore_case=True)
    expect(phone.get_by_role("button", name="Ask", exact=True)).to_be_enabled()
    assert not left.is_set()
    left.set()


def test_when_something_fails_the_visitor_reads_a_sentence(phone):
    ask(phone, "No saved case has this text")
    expect(headline(phone)).to_have_text("Something went wrong on our side")
    expect(step(phone, "Query")).to_have_attribute("data-state", "failed")
    expect(in_full(phone, "Record")).to_contain_text("goes into our log")
    everybody_can_use(phone)

    phone.context.set_offline(True)
    ask(phone, CLAIM)
    expect(headline(phone)).to_have_text("The app can't be reached")

    # The saved answers are part of the page: they open without the API.
    saved(phone, CLAIM).click()
    expect(phone.locator("blockquote")).to_have_count(5)
    expect(phone.get_by_role("region", name="Result")).to_contain_text(
        "A real answer that we saved"
    )
    open_tab(phone, "How it was made")
    expect(in_full(phone, "Judge")).to_contain_text("4.0 s")  # the time of the real request


def test_a_keyboard_is_enough(services):
    services.go.set()
    with browser_at("http://localhost:3000", 1200) as page:
        keys = page.keyboard
        for _ in range(4):  # the name of the app, two places of the menu, the box
            keys.press("Tab")
        keys.press("Enter")  # nothing typed yet, so nothing is asked
        expect(page.get_by_role("region", name="Result")).to_have_count(0)
        keys.type(CLAIM)
        keys.press("Enter")
        expect(headline(page)).to_have_text("Papers disagree")
        keys.press("Tab")  # the button
        keys.press("Tab")  # the first square
        keys.press("Enter")
        expect(page.locator("#paper-1")).to_be_focused()

        page.get_by_role("tab", name="Evidence").focus()
        keys.press("ArrowRight")  # the next tab opens at once
        expect(in_full(page, "Judge")).to_be_visible()
        keys.press("ArrowRight")
        keys.press("ArrowRight")  # after the last one comes the first
        expect(page.locator("#paper-1")).to_be_visible()


@pytest.mark.parametrize("width", [360, 1200])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_everybody_can_use_every_state(services, width, scheme):
    with browser_at("http://localhost:3000", width, scheme) as page:
        everybody_can_use(page)
        ask(page, CLAIM)
        expect(headline(page)).to_have_text("Reading 12 papers")
        everybody_can_use(page)
        services.go.set()
        expect(headline(page)).to_have_text("Papers disagree")
        everybody_can_use(page)
        for tab in ("How it was made", "Also read (7)"):
            open_tab(page, tab)
            everybody_can_use(page)


@pytest.mark.parametrize("width", [360, 1200])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_how_good_it_is(services, width, scheme):
    shown = json.loads(quality.FILE.read_text(encoding="utf-8"))
    with browser_at("http://localhost:3000", width, scheme) as page:
        places = page.get_by_role("navigation", name="Pages")
        expect(places.get_by_role("link", name="Ask")).to_have_attribute("aria-current", "page")
        places.get_by_role("link", name="Quality").click()
        expect(page.get_by_role("heading", name="How good is it?")).to_be_visible()
        expect(places.get_by_role("link", name="Quality")).to_have_attribute("aria-current", "page")
        answers = shown["answers"]  # since 30 December there is a live run of all cases
        most = page.get_by_role("region", name="The number that counts most")
        wrong = f"{answers['wrong']} of {answers['of']}"
        expect(most).to_contain_text(f"How often is an answer wrong?{wrong}")
        low, high = answers["between"]
        expect(most).to_contain_text(f"the true share is between {low}% and {high}%")

        same_version = [run for run in shown["pairs"] if run["set"] == "exam" and run["todays"]]
        exam = same_version[-1]  # the newest run of the version that answers today
        got = " and ".join(str(run["right"]) for run in same_version)
        expect(
            page.get_by_text(f"read them {len(same_version)} times, and got {got} of 100 right")
        ).to_be_visible()
        marked = f"{exam['marked']:.0%}"
        counted = [f"{exam[kind]} of 100" for kind in ("right", "wrong_side", "says_less")]
        requests = ["0 of 68", "7.5 s", "$0.0032", "10 of 10"]
        expect(page.locator("[data-slot=value]")).to_have_text([wrong, *counted, marked, *requests])
        low, high = exam["between"]
        expect(page.get_by_text(f"between {low}% and {high}%, with 95% certainty")).to_be_visible()

        page.get_by_text("Compared with other models").click()
        versions = page.get_by_role("group", name="All versions").get_by_role("row")
        expect(versions).to_have_count(1 + 5)
        expect(versions.nth(1)).to_have_text("Claude Haiku 5.5 · today77%13%10%2.0 s")
        expect(versions.nth(2)).to_have_text("Claude Haiku 5.5, thinking first83%9%9%2.8 s")

        tried = page.locator("[data-slot=cases] > li")
        expect(tried).to_have_count(len(cases.all_ids()))
        known = [one for one in shown["cases"] if one["mistake"]]
        expect(page.get_by_text("Open mistake")).to_have_count(len(known))
        for n, one in enumerate(known):  # what isn't right yet stands first
            expect(tried.nth(n)).to_contain_text(one["text"])
            expect(tried.nth(n)).to_contain_text(one["mistake"])
        expect(page.get_by_text("Passes", exact=True)).to_have_count(
            len(shown["cases"]) - len(known)
        )
        everybody_can_use(page)


# ---------------------------------------------------------------- is something wrong here?


def wrong(page):
    return page.get_by_role("region", name="Is something wrong here?")


def test_a_visitor_calls_an_answer_wrong_without_a_word(services, records, reports):
    with browser_at("http://localhost:3000", 360) as page:
        ask(page, CLAIM)
        expect(headline(page)).to_have_text("Reading 12 papers")
        expect(wrong(page)).to_have_count(0)  # there is no answer yet
        services.go.set()
        press(page, "A paper is on the wrong side")
        thanks = wrong(page).get_by_role("status")
        expect(thanks).to_contain_text("Thank you. A person reads this.")
        expect(thanks).to_be_focused()  # the button is gone, and a keyboard goes on from here
        expect(wrong(page).get_by_role("button")).to_have_count(0)
        everybody_can_use(page)
    number = the_only(records)["request_id"]
    assert reports == [{"request_id": number, "reason": "wrong_side"}]


def test_the_api_takes_every_reason_that_the_page_offers(services, reports):
    offered = {
        "power-posing": 4,  # a claim
        "fast-radio-bursts": 3,  # a question has no sides
        "ganymede-mercury": 2,  # no quotes, so nothing to say about them
    }
    said = []
    with browser_at("http://localhost:3000", 1200) as page:
        for name, many in offered.items():
            page.goto(f"http://localhost:3000/#{name}")
            expect(wrong(page).get_by_role("button")).to_have_count(many)
        for n in range(4):
            page.goto("http://localhost:3000/#two-languages")
            wrong(page).get_by_role("button").nth(n).dblclick()  # still one report
            expect(wrong(page)).to_contain_text("Thank you.")
            page.goto("http://localhost:3000/")  # a new look at an answer begins anew
            said.append("two-languages")
        page.goto("http://localhost:3000/#ganymede-mercury")
        press(page, "Papers about it are missing")
        expect(wrong(page)).to_contain_text("Thank you.")
    assert [seen["request_id"] for seen in reports] == [*said, "ganymede-mercury"]
    assert len({seen["reason"] for seen in reports}) == 5


def test_a_report_that_gets_lost_can_be_sent_again(services, reports):
    with browser_at("http://localhost:3000/#power-posing", 360, "dark") as page:
        page.route("**/v1/wrong", lambda route: route.abort())
        press(page, "The answer says more than its papers")
        expect(wrong(page).get_by_role("status")).to_have_text(
            "That didn't reach us. Please try again in a minute."
        )
        everybody_can_use(page)
        page.unroute("**/v1/wrong")
        press(page, "The answer says more than its papers")
        expect(wrong(page).get_by_role("status")).to_contain_text("Thank you.")
    assert reports == [{"request_id": "power-posing", "reason": "says_more"}]


# ---------------------------------------------------------------- the lab


def test_the_lab_breaks_a_part_and_judges_what_comes_out(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with running(create_lab(pace=0)), browser_at("http://localhost:8000/lab/", 1200) as page:
        result = page.get_by_role("region", name="Result")
        judged = page.get_by_role("region", name="What the evals say")
        press(page, CLAIM)
        expect(judged).to_contain_text("✓ label: Papers disagree")
        traced = page.get_by_role("region", name="What LangSmith gets")
        expect(traced).to_contain_text("There's no key for LangSmith on this laptop")
        traced.get_by_text("Look at it").click()
        table = traced.get_by_role("group", name="The trace")
        expect(table).to_contain_text(f"characters: {len(CLAIM)}")
        expect(table).to_contain_text("incomplete: no")
        expect(table.get_by_role("row")).to_have_count(8)  # its head, the question, six steps
        expect(traced).not_to_contain_text("testosterone", ignore_case=True)
        everybody_can_use(page)

        page.get_by_label("The model changes a quote").check()
        expect(page.get_by_text("Step 6 doesn't find that quote")).to_be_visible()
        press(page, CLAIM)
        expect(result).to_contain_text("8 not counted")
        expect(judged).to_contain_text("✓ No rule is broken")
        expect(judged).to_contain_text("✗ label: Contradicted. This case expects: Papers disagree")
        expect(in_full(page, "Check").locator("s")).to_contain_text("certainly")
        everybody_can_use(page)
        press(page, "A quote doesn't fit the claim")
        expect(wrong(page)).to_contain_text("Thank you.")

        # Chosen while a question runs, a switch waits for the next question.
        page.get_by_label("The paper search is down").check()
        press(page, CLAIM)
        page.get_by_label("Nothing", exact=True).check()
        expect(step(page, "Search")).to_have_attribute("data-state", "failed")
        expect(in_full(page, "Search")).to_contain_text("HTTP 503")
        expect(step(page, "Judge")).to_have_attribute("data-state", "skipped")

        # Step 6 alone, with a quote that lost its "no".
        check = page.get_by_role("region", name="Try the check")
        press(check, "Check it")
        expect(check.get_by_role("status")).to_contain_text("turn its meaning")
        press(check, "Word for word")
        expect(check.get_by_role("status")).to_contain_text("It counts")

        evals = page.get_by_role("region", name="The evals", exact=True)
        press(evals, "Run all cases")
        count = re.compile(rf"\d+ of {len(cases.all_ids())} passed.*Rules broken: 0", re.DOTALL)
        expect(evals.get_by_role("status")).to_have_text(count)
        everybody_can_use(page)


def test_the_lab_says_what_leaves_and_where_it_failed(tmp_path, monkeypatch):
    """With a key. The failure of a step stands in the trace, and in the line of the question."""
    monkeypatch.chdir(tmp_path)
    with_key = get_settings().model_copy(update={"langsmith_api_key": SecretStr("any")})
    monkeypatch.setattr("evals.lab.get_settings", lambda: with_key)  # only the page believes it
    with running(create_lab(pace=0)), browser_at("http://localhost:8000/lab/", 360) as page:
        page.get_by_label("The paper search is down").check()
        press(page, CLAIM)
        traced = page.get_by_role("region", name="What LangSmith gets")
        expect(traced).to_contain_text("It leaves as soon as the answer is there")
        traced.get_by_text("Look at it").click()
        expect(traced.get_by_text("error: ")).to_have_text(
            ["error: search_down", "error: search: HTTP 503"]
        )
        everybody_can_use(page)

        page.get_by_label("Too many questions").check()  # turned away, so nothing leaves
        press(page, CLAIM)
        expect(page.get_by_role("region", name="What the evals say")).to_be_visible()
        expect(headline(page)).to_contain_text("Too many questions")
        expect(traced).to_have_count(0)


def test_the_lab_says_which_mistakes_we_know(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    load, why = cases.load, "The label is too strict."
    known = {"expected": {"label": "Supported"}, "fails_today": {"label": why}}

    def spoilt(case_id):
        case = load(case_id)
        return case.model_copy(update=known if case.text == CLAIM else {"fails_today": {}})

    monkeypatch.setattr(cases, "load", spoilt)
    with running(create_lab(pace=0)), browser_at("http://localhost:8000/lab/", 360) as page:
        press(page, CLAIM)
        judged = page.get_by_role("region", name="What the evals say")
        expect(judged).to_contain_text(f"This case expects: Supported. We know: {why}")
        evals = page.get_by_role("region", name="The evals", exact=True)
        press(evals, "Run all cases")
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
            press(page, "Ask")
        assert again.value.post_data_json["case"] == second != first


def test_the_lab_says_so_when_it_isnt_running(services):
    with browser_at("http://localhost:3000/lab/", 360) as page:
        expect(page.get_by_text("The lab isn't running")).to_be_visible()
        everybody_can_use(page)
