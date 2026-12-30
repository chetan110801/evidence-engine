"""Accounts and projects in a real browser: the built page, the real API, a real Postgres, and
Google's own stand-in for its login. Needs `docker compose up -d --wait`, and what web/test_page.py
needs.

Nothing here leaves this machine: the browser may not ask for anything else either.
"""

import re
from uuid import uuid4

import httpx2
import pytest
from playwright.sync_api import expect

from evals import laptop
from evals.lab import create_lab
from evidence_engine.documents.store import Store
from tests.browser import browser_at, everybody_can_use, press, running, slow_phone
from tests.conftest import database, nobody_outside  # noqa: F401 - fixtures

SITE = "http://localhost:8000"
WORD = "long enough"
OURS = re.compile(r"^(http://(localhost:8000|127\.0\.0\.1:9099)|data:|blob:)")
OWNER = {"Authorization": "Bearer owner"}  # the stand-in's word for somebody who may do everything


@pytest.fixture
def people():
    """Addresses of two people. Afterwards their logins go away, and nobody else's: the stand-in
    also belongs to the lab."""
    ada, bob = (f"{name}-{uuid4().hex[:8]}@test.example" for name in ("ada", "bob"))
    yield ada, bob
    accounts = (
        f"{laptop.LOGIN}/identitytoolkit.googleapis.com/v1/projects/{laptop.PROJECT}/accounts"
    )
    found = httpx2.post(f"{accounts}:lookup", json={"email": [ada, bob]}, headers=OWNER).json()
    for one in found.get("users", []):
        httpx2.post(f"{accounts}:delete", json={"localId": one["localId"]}, headers=OWNER)


@pytest.fixture
def site(database, people, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.chdir(tmp_path)  # no .env here, so no key is loaded
    try:
        laptop.like_a_new_project()
    except httpx2.ConnectError:
        pytest.fail("needs the login: docker compose up -d --wait")
    store = Store(laptop.APP.format(database), wait=2)
    with running(create_lab(pace=0, login=laptop.LaptopLogin(), store=store)):
        yield SITE


class Visit:
    """What a person does, in their own words."""

    def __init__(self, page):
        self.page = page
        page.context.route(lambda url: not OURS.match(url), lambda route: route.abort())

    def title(self, text):
        heading = self.page.get_by_role("heading", level=1, name=text, exact=True)
        expect(heading).to_be_visible()
        return self

    def fill(self, **fields):
        for label, text in fields.items():
            self.page.get_by_label(label.replace("_", "-"), exact=True).fill(text)
        return self

    def sign_up(self, mail):
        self.page.goto(f"{SITE}/signup/")
        self.title("Create your account").fill(E_mail=mail, Password=WORD)
        press(self.page, "Sign up")
        return self.title("New project")

    def log_in(self, mail, password=WORD):
        self.title("Log in").fill(E_mail=mail, Password=password)
        press(self.page, "Log in")
        return self

    def make(self, name):
        self.page.goto(f"{SITE}/new/")
        self.fill(Name=name)
        press(self.page, "Create the project")
        return self.title(name)

    def menu(self):
        """The menu, wherever this screen has it."""
        if self.page.viewport_size["width"] < 768:
            press(self.page, "Open the menu")
        return self.page.get_by_role("navigation", name="Menu")

    def go(self, name):
        self.menu().get_by_role("link", name=name).click()
        return self

    def log_out(self, mail):
        self.go(mail).title("Settings")
        press(self.page, "Log out")
        self.page.wait_for_url(f"{SITE}/")


@pytest.fixture
def phone(site):
    with browser_at("about:blank", 360) as page:
        yield Visit(page)


def test_a_second_account_sees_nothing_of_the_first(phone, people):
    """Step 1 of the design is done when this works (docs/DESIGN.md, section 15)."""
    ada, bob = people
    page = phone.page
    page.goto(SITE)
    page.get_by_role("link", name="Sign up").click()
    phone.title("Create your account").fill(E_mail=ada, Password=WORD)
    press(page, "Sign up")
    phone.title("New project").fill(Name="  Ada's   secret ")
    press(page, "Create the project")
    phone.title("Ada's secret")
    secret = page.url
    expect(page).to_have_title("Ada's secret · Evidence engine")
    phone.go("Your projects").title("Your projects")
    expect(page.get_by_role("list", name="Your projects")).to_have_text("Ada's secret")
    phone.log_out(ada)

    phone.sign_up(bob).go("Your projects").title("Your projects")
    expect(page.get_by_text("A project holds documents that belong together")).to_be_visible()
    page.goto(secret)  # Bob has the address
    phone.title("Nothing here")
    expect(page.get_by_text("belongs to another account")).to_be_visible()
    assert "Ada" not in page.content()
    phone.log_out(bob)

    # Whoever isn't logged in comes through the door, and then to where they wanted to go.
    page.goto(secret)
    phone.log_in(ada).title("Ada's secret")
    assert page.url == secret


@pytest.mark.parametrize("width", [360, 1200])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_everybody_can_use_every_page(site, people, width, scheme):
    with browser_at(f"{SITE}/login/", width, scheme) as page:
        visit = Visit(page)
        visit.log_in(people[0])
        expect(
            page.get_by_text("This address and this password don't fit together")
        ).to_be_visible()
        everybody_can_use(page)
        press(page, "Forgot your password?")
        visit.title("A new password")
        expect(page.get_by_label("E-mail")).to_be_focused()
        everybody_can_use(page)
        press(page, "Send the link")
        expect(page.get_by_role("heading", name="Look into your mailbox")).to_be_focused()
        everybody_can_use(page)

        page.goto(f"{SITE}/signup/")
        visit.title("Create your account")
        everybody_can_use(page)
        visit.sign_up(people[0])
        everybody_can_use(page)
        visit.go("Your projects").title("Your projects")
        everybody_can_use(page)
        visit.make("A name of eighty letters, which is as long as one can be: " + "x" * 22)
        everybody_can_use(page)
        press(page, "Rename or delete this project")
        everybody_can_use(page)
        page.get_by_role("menuitem", name="Delete").click()
        expect(page.get_by_role("heading", name="Delete this project?")).to_be_focused()
        everybody_can_use(page)
        visit.menu()
        everybody_can_use(page)
        page.keyboard.press("Escape")
        visit.go(people[0]).title("Settings")
        everybody_can_use(page)


def test_what_the_door_says(phone, people):
    page, (ada, _) = phone.page, people
    phone.sign_up(ada).log_out(ada)
    page.goto(f"{SITE}/signup/")
    phone.fill(E_mail=ada, Password="short")
    press(page, "Sign up")  # the browser itself says why nothing happens
    assert page.get_by_label("Password").evaluate("field => field.validity.tooShort")
    phone.fill(Password=WORD)
    press(page, "Sign up")
    expect(page.get_by_text("There's an account with this address already")).to_be_visible()

    page.get_by_role("link", name="Log in").click()
    said = page.get_by_role("status")
    phone.log_in(ada, "something else")
    expect(said).to_contain_text("don't fit together")
    known = said.inner_text()
    phone.log_in("nobody@test.example", "something else")
    expect(page.get_by_role("button", name="Log in", exact=True)).to_be_enabled()
    assert said.inner_text() == known  # so nobody learns who has an account here

    press(page, "Continue with Google")  # that needs a script of Google's, and none comes here
    expect(said).to_contain_text(re.compile("Are you online|on our side"))
    page.context.set_offline(True)
    phone.log_in(ada)
    expect(said).to_contain_text("We can't be reached")
    page.context.set_offline(False)
    press(page, "Log in")
    phone.title("Your projects")
    page.goto(f"{SITE}/login/")
    phone.title("Your projects")  # who is logged in has nothing to do at the door


def test_nobody_learns_who_has_an_account(phone, people):
    """Also when Google tells it to our page, because its setting for that is off."""
    page, said = phone.page, phone.page.get_by_role("status")

    def google_says(call, word):
        answer = {
            "json": {"error": {"message": word}},
            "headers": {"Access-Control-Allow-Origin": "*"},
        }
        page.route(f"**/accounts:{call}**", lambda route: route.fulfill(status=400, **answer))

    page.goto(f"{SITE}/login/")
    for word in ("EMAIL_NOT_FOUND", "INVALID_PASSWORD"):
        google_says("signInWithPassword", word)
        phone.log_in(people[0])
        expect(page.get_by_role("button", name="Log in", exact=True)).to_be_enabled()
        expect(said).to_have_text("This address and this password don't fit together.")
    google_says("sendOobCode", "EMAIL_NOT_FOUND")
    press(page, "Forgot your password?")
    press(page, "Send the link")
    expect(page.get_by_text("a link is on its way")).to_be_visible()


def test_a_password_manager_is_faster_than_our_code(phone, people):
    page, (ada, _) = phone.page, people
    with slow_phone(page):
        page.goto(f"{SITE}/signup/", wait_until="commit")
        phone.title("Create your account").fill(E_mail=ada, Password=WORD)
        # Now the browser would send the form itself, and the text would be gone.
        expect(page.get_by_role("button", name="Sign up")).to_be_disabled()
        assert page.locator("form").get_attribute("method") == "post"  # never into the address
        page.keyboard.press("Enter")
    press(page, "Sign up")
    phone.title("New project")
    assert page.url == f"{SITE}/new/"


def the_mail(to):
    """What a mailbox would hold."""
    mails = httpx2.get(f"{SITE}/v1/lab/mails").json()
    return next(mail for mail in mails if mail["to"] == to)


def test_somebody_has_forgotten_their_password(phone, people):
    page, (ada, _) = phone.page, people
    phone.sign_up(ada).make("Still here").log_out(ada)
    page.goto(f"{SITE}/login/")
    press(page, "Forgot your password?")
    phone.fill(E_mail=ada)
    press(page, "Send the link")
    expect(page.get_by_text("a link is on its way")).to_be_visible()
    assert the_mail(ada)["about"] == "PASSWORD_RESET"
    page.get_by_role("link", name="in the lab").click()
    mine = page.get_by_role("region", name="Mails").get_by_role("listitem").filter(has_text=ada)
    mine.first.get_by_label("New password").fill("another one")
    mine.first.get_by_role("button", name="Change it").click()
    expect(mine.first.get_by_role("status")).to_have_text("Done. Now log in with it.")

    page.goto(f"{SITE}/login/")
    phone.log_in(ada)
    expect(page.get_by_text("don't fit together")).to_be_visible()
    phone.log_in(ada, "another one").title("Your projects")
    expect(page.get_by_role("list", name="Your projects")).to_have_text("Still here")


def test_an_address_gets_confirmed_while_the_page_is_open(phone, people):
    page, (ada, _) = phone.page, people
    phone.sign_up(ada).go(ada).title("Settings")
    expect(page.get_by_text("you need that before you can add documents")).to_be_visible()
    before = the_mail(ada)
    press(page, "Send it again")
    expect(page.get_by_text("We've sent you a link.")).to_be_visible()
    after = the_mail(ada)
    assert before["link"] != after["link"]
    mailbox = page.context.new_page()
    mailbox.goto(after["link"])
    expect(mailbox.get_by_role("heading", name="Your projects")).to_be_visible()  # it leads back
    mailbox.close()
    page.evaluate("dispatchEvent(new Event('focus'))")  # what a browser says when they come back
    expect(page.get_by_text("Confirmed")).to_be_visible()
    expect(page.get_by_text("you need that before")).to_have_count(0)


def test_a_project_gets_another_name_and_goes(site, people):
    with browser_at("about:blank", 1200) as page:
        visit = Visit(page)
        visit.sign_up(people[0]).make("First").make("Second")
        listed = visit.menu().get_by_role("link", name=re.compile("First|Second|Third"))
        expect(listed).to_have_text(["Second", "First"])

        def choose(what):
            press(page, "Rename or delete this project")
            page.get_by_role("menuitem", name=what).click()

        choose("Rename")
        field = page.get_by_label("Name of the project")
        expect(field).to_be_focused()
        page.keyboard.type("Nobody wants this")
        page.keyboard.press("Escape")
        visit.title("Second")
        choose("Rename")
        page.keyboard.type("Third")  # the old name was selected
        page.keyboard.press("Enter")
        visit.title("Third")
        expect(listed).to_have_text(["Third", "First"])

        choose("Delete")
        press(page, "Keep it")
        visit.title("Third")
        choose("Delete")
        press(page, "Yes, delete it")
        visit.title("Your projects")
        expect(listed).to_have_text(["First"])
        expect(page.get_by_role("list", name="Your projects")).to_have_text("First")


def test_the_fourth_project(phone, people):
    phone.sign_up(people[0]).make("One").make("Two").make("Three")
    phone.page.goto(f"{SITE}/new/")
    phone.fill(Name="Four")
    phone.page.get_by_role("button", name="Create the project").dblclick()
    expect(phone.page.get_by_text("You have three projects")).to_be_visible()
    phone.go("Your projects").title("Your projects")
    expect(
        phone.page.get_by_role("list", name="Your projects").get_by_role("listitem")
    ).to_have_count(3)
    menu = phone.menu()
    expect(menu).to_be_visible()
    phone.page.go_back()  # on a phone, that's how people leave anything
    phone.title("New project")
    expect(menu).to_have_count(0)


def test_when_the_database_is_down(phone, people):
    page = phone.page
    phone.sign_up(people[0]).make("Mine")
    down = {"status": 503, "json": {"detail": "projects_down"}, "headers": {"Retry-After": "60"}}
    page.route("**/v1/projects**", lambda route: route.fulfill(**down))
    page.reload()
    phone.title("This project can't be opened")
    expect(page.get_by_text("Your projects can't be reached right now")).to_be_visible()
    page.get_by_role("link", name="Your projects").click()
    expect(page.get_by_text("Your projects can't be reached right now")).to_be_visible()
    everybody_can_use(page)
    page.goto(SITE)  # papers don't need the database
    page.get_by_role("region", name="Already answered").get_by_role("link").first.click()
    expect(page.locator("blockquote").first).to_be_visible()

    page.goto(f"{SITE}/home/")
    press_again = page.get_by_role("button", name="Try again")
    expect(press_again).to_be_visible()
    page.unroute("**/v1/projects**")
    press_again.click()
    expect(page.get_by_role("list", name="Your projects")).to_have_text("Mine")
    expect(press_again).to_have_count(0)


def test_logging_out_counts_for_every_tab(phone, people):
    page, (ada, _) = phone.page, people
    phone.sign_up(ada).make("Mine")
    other = page.context.new_page()
    other.goto(f"{SITE}/home/")
    expect(other.get_by_role("list", name="Your projects")).to_have_text("Mine")
    phone.log_out(ada)
    expect(other.get_by_role("heading", name="Log in")).to_be_visible()
    assert "Mine" not in other.content()
    other.close()


def test_a_keyboard_is_enough_to_make_a_project(site, people):
    with browser_at(f"{SITE}/signup/", 1200) as page:
        visit = Visit(page)
        keys = page.keyboard
        visit.title("Create your account")
        for _ in range(3):  # the name of the app, Google, the address
            keys.press("Tab")
        keys.type(people[0])
        keys.press("Tab")
        keys.type(WORD)
        keys.press("Enter")
        visit.title("New project")
        page.get_by_label("Name").focus()
        keys.type("By hand")
        keys.press("Enter")
        visit.title("By hand")
        press(page, "Close the menu")
        expect(page.get_by_role("navigation", name="Menu")).to_have_count(0)
        press(page, "Open the menu")
        expect(page.get_by_role("navigation", name="Menu")).to_be_visible()
