"""What the tests in a real browser share: the app at its address, a page of a certain width, and
the question whether everybody can use what is on it."""

import atexit
import re
import threading
import time
from collections.abc import Generator
from contextlib import contextmanager
from functools import cache
from pathlib import Path
from typing import Any, Literal, Self

import httpx2
import uvicorn
from axe_playwright_python.sync_playwright import Axe
from fastapi import FastAPI
from playwright.sync_api import Browser, Locator, Page, Route, expect, sync_playwright

BUILT = Path(__file__).parents[1] / "web" / "out"
SITE = "http://localhost:8000"
WORD = "long enough"
OURS = re.compile(r"^(http://(localhost:8000|127\.0\.0\.1:9099)|data:|blob:)")
Scheme = Literal["light", "dark"]


@contextmanager
def running(app: FastAPI) -> Generator[None]:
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


@cache
def _chromium() -> Browser:
    """One for all tests, because it takes a second to start. Each test has a context of its own:
    it shares no login and no memory with the others."""
    playwright = sync_playwright().start()
    atexit.register(playwright.stop)
    return playwright.chromium.launch()


@contextmanager
def browser_at(address: str, width: int, scheme: Scheme = "light") -> Generator[Page]:
    """A page in a browser. Afterwards: no error, and nothing wider than the screen."""
    size: Any = {"width": width, "height": 740}
    context = _chromium().new_context(viewport=size, color_scheme=scheme)
    try:
        page = context.new_page()
        errors: list[Any] = []
        page.on("pageerror", errors.append)
        page.goto(address)
        yield page
        seen = page.evaluate("document.documentElement.scrollWidth")
    finally:  # also after a failed test. Otherwise its page goes on asking the API
        context.close()
    assert errors == []
    assert seen <= width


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


def everybody_can_use(page: Page) -> None:
    """The checks of axe-core for WCAG 2.2, levels A and AA: text that can be read, a name for
    everything that can be pressed, and enough room to press it."""
    page.evaluate(NOTHING_MOVES)
    levels = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"]
    # At both ends of an open menu stands a sign that nobody sees or hears. A keyboard that gets
    # there is led on at once. Axe takes it for a place where one gets stuck.
    but = {"exclude": [["[data-base-ui-focus-guard]"]]}
    found = Axe().run(page, but, {"runOnly": levels, "resultTypes": ["violations"]})
    assert found.violations_count == 0, found.generate_report()
    # WCAG lets links inside a sentence be smaller. A thumb doesn't.
    small = page.locator("button, [data-slot=source], [data-slot=square]").evaluate_all(
        """all => all.filter(a => a.checkVisibility())
            .filter(a => a.offsetHeight < 24 || a.offsetWidth < 24).map(a => a.outerHTML)"""
    )
    assert small == []
    assert page.evaluate(BROKEN_WORDS) == []


@contextmanager
def slow_phone(page: Page) -> Generator[None]:
    """The page is there, but its code isn't. That comes at the end."""
    held: list[Route] | None = []

    def hold(route: Route) -> None:
        if held is None:
            route.continue_()
        else:
            held.append(route)

    page.route("**/*.js", hold)
    yield
    code, held = held, None
    for route in code:
        route.continue_()


def press(page: Page, name: str) -> None:
    page.get_by_role("button", name=name, exact=True).click()


class Visit:
    """What a person does, in their own words."""

    def __init__(self, page: Page) -> None:
        self.page = page
        page.context.route(lambda url: not OURS.match(url), lambda route: route.abort())

    def title(self, text: str) -> Self:
        heading = self.page.get_by_role("heading", level=1, name=text, exact=True)
        expect(heading).to_be_visible()
        return self

    def fill(self, **fields: str) -> Self:
        for label, text in fields.items():
            self.page.get_by_label(label.replace("_", "-"), exact=True).fill(text)
        return self

    def sign_up(self, mail: str) -> Self:
        self.page.goto(f"{SITE}/signup/")
        self.title("Create your account").fill(E_mail=mail, Password=WORD)
        press(self.page, "Sign up")
        return self.title("New project")

    def log_in(self, mail: str, password: str = WORD) -> Self:
        self.title("Log in").fill(E_mail=mail, Password=password)
        press(self.page, "Log in")
        return self

    def make(self, name: str) -> Self:
        self.page.goto(f"{SITE}/new/")
        self.fill(Name=name)
        press(self.page, "Create the project")
        return self.title(name)

    def menu(self) -> Locator:
        """The menu, wherever this screen has it."""
        size = self.page.viewport_size
        if size and size["width"] < 768:
            press(self.page, "Open the menu")
        return self.page.get_by_role("navigation", name="Menu")

    def go(self, name: str) -> Self:
        self.menu().get_by_role("link", name=name).click()
        return self

    def confirm(self, mail: str) -> Self:
        """Open the link in our mail, somewhere else, and come back to this page."""
        httpx2.get(the_mail(mail)["link"])
        self.page.evaluate("dispatchEvent(new Event('focus'))")
        return self

    def log_out(self, mail: str) -> None:
        self.go(mail).title("Settings")
        press(self.page, "Log out")
        self.page.wait_for_url(f"{SITE}/")


def the_mail(to: str) -> dict[str, str]:
    """What a mailbox would hold."""
    mails = httpx2.get(f"{SITE}/v1/lab/mails").json()
    return next(mail for mail in mails if mail["to"] == to)
