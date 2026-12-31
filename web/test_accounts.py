"""Accounts and projects in a real browser: the built page, the real API, a real Postgres, and
Google's own stand-in for its login (conftest.py)."""

import re

import pytest
from playwright.sync_api import expect

from tests.browser import (
    SITE,
    WORD,
    Visit,
    browser_at,
    everybody_can_use,
    press,
    slow_phone,
    the_mail,
)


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
    expect(page.get_by_role("list", name="Your projects")).to_have_text("Ada's secretEmpty")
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
    expect(page.get_by_role("list", name="Your projects")).to_have_text("Still hereEmpty")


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
        expect(page.get_by_role("list", name="Your projects")).to_have_text("FirstEmpty")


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
    expect(page.get_by_role("list", name="Your projects")).to_have_text("MineEmpty")
    expect(press_again).to_have_count(0)


def test_logging_out_counts_for_every_tab(phone, people):
    page, (ada, _) = phone.page, people
    phone.sign_up(ada).make("Mine")
    other = page.context.new_page()
    other.goto(f"{SITE}/home/")
    expect(other.get_by_role("list", name="Your projects")).to_have_text("MineEmpty")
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
