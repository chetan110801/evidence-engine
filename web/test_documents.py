"""Documents in a real browser: somebody adds them, watches them being read, and deletes them. The
database, the login, the files and the queue behind the page are those of the lab (conftest.py)."""

import asyncio
import threading
from urllib.parse import unquote

import pytest
from playwright.sync_api import expect

from evals import laptop
from evidence_engine.documents import reading
from tests import files
from tests.browser import SITE, Visit, browser_at, everybody_can_use, press

RENT = "The rent is due on the third day of each month. Whoever pays later owes interest on it."


def a_file(name, content):
    return {"name": name, "mimeType": "", "buffer": content}


LEASE = a_file("lease.pdf", files.a_pdf(files.page("# 3. Rent", RENT)))
RULES = a_file("House rules.docx", files.a_word_file(files.paragraph(RENT)))
SCAN = a_file("Old notes.pdf", files.a_pdf(pictures=2))
HALF = a_file("letters.pdf", files.a_pdf(files.page(RENT), pictures=3))
FILM = a_file("film.mp4", b"\0\0\0\x20ftypisom" + bytes(2000))


DOWN = {"status": 503, "json": {"detail": "projects_down"}}


def waits(monkeypatch, where, name):
    """Whoever calls this function waits until the test says so."""
    go, real = threading.Event(), getattr(where, name)

    async def later(*given):
        await asyncio.to_thread(go.wait)
        return await real(*given)

    monkeypatch.setattr(where, name, later)
    return go


@pytest.fixture
def reader(monkeypatch):
    """Nothing is read until the test says so."""
    go = waits(monkeypatch, reading, "read")
    yield go
    go.set()


@pytest.fixture
def shelf(monkeypatch):
    """No file is put away until the test says so."""
    go = waits(monkeypatch, laptop.Folder, "put")
    yield go
    go.set()


class Held(list):
    """Uploads that don't arrive until the test lets them."""

    def __init__(self, page):
        self.page = page
        page.route("**/documents", self.append)

    def wait_for(self, number):
        while len(self) < number:
            self.page.wait_for_timeout(5)
        return self

    def let(self, name):
        """Two travel at the same time, and either may be the first to get here."""
        sent = {unquote(route.request.headers["x-file-name"]): route for route in self}
        sent[name].continue_()


class Visitor(Visit):
    def begin(self, mail, project="My flat"):
        """An account whose address is confirmed, with one empty project."""
        self.sign_up(mail).make(project).confirm(mail)
        expect(self.page.get_by_role("button", name="Choose files")).to_be_visible()
        return self

    def add(self, *some):
        self.page.get_by_label("Files", exact=True).set_input_files(list(some))
        return self

    def row(self, name):
        """The line of one document."""
        there = self.page.get_by_role("list", name="Documents").get_by_role("listitem")
        return there.filter(has_text=name)

    def says(self, name, text):
        expect(self.row(name)).to_contain_text(text)
        return self

    def there(self, *names):
        """These documents, and no others."""
        rows = self.page.get_by_role("list", name="Documents").get_by_role("listitem")
        expect(rows).to_have_count(len(names))
        for name in names:
            expect(self.row(name)).to_be_visible()
        return self


@pytest.fixture
def ada(site, people):
    with browser_at("about:blank", 360) as page:
        yield Visitor(page).begin(people[0])


def test_from_an_empty_project_to_documents_that_have_been_read(site, people):
    """Step 2 of the design is done when this works (docs/DESIGN.md, section 15)."""
    with browser_at("about:blank", 360) as page:
        visit = Visitor(page)
        visit.sign_up(people[0]).make("My flat")
        expect(page.get_by_text("you need that before you can add documents")).to_be_visible()
        expect(page.get_by_role("button", name="Choose files")).to_have_count(0)
        visit.confirm(people[0])
        with page.expect_file_chooser() as chooser:
            press(page, "Choose files")
        assert chooser.value.is_multiple()
        assert chooser.value.element.get_attribute("accept") == ".pdf,.docx,.txt,.md"
        chooser.value.set_files([LEASE, RULES, SCAN, HALF, FILM])
        # Empty again: a browser says nothing when somebody chooses what the field holds already.
        expect(page.get_by_label("Files", exact=True)).to_have_value("")
        # The name without its ending, as people know it.
        visit.there("lease", "House rules", "Old notes", "letters", "film.mp4")
        visit.says("lease", "Ready").says("House rules", "Ready")
        visit.says("Old notes", "If it's a scan, its pages are pictures")
        visit.says("letters", "3 of its 4 pages are pictures, which we can't read")
        visit.says("film.mp4", "We can read PDF, Word (.docx) and text files")
        expect(page.get_by_role("status").filter(has_text="Documents:")).to_have_text(
            "Documents: 3 ready, 1 not read, 1 refused"
        )
        press(page, "Remove film.mp4")
        press(page, "Remove Old notes")
        visit.there("lease", "House rules", "letters")

        press(page, "Delete lease")
        expect(page.get_by_role("heading", name="Delete lease?")).to_be_focused()
        press(page, "Keep it")
        expect(page.get_by_role("button", name="Delete lease")).to_be_focused()
        press(page, "Delete lease")
        press(page, "Yes, delete it")
        visit.there("House rules", "letters")
        expect(page.get_by_role("heading", name="Documents")).to_be_focused()

        page.reload()  # it's all at the API, not only here
        visit.title("My flat").there("House rules", "letters")
        expect(visit.row("letters")).to_contain_text("3 of its 4 pages")
        expect(visit.row("House rules")).not_to_contain_text("Ready")  # that was news once
        expect(page.get_by_role("status").filter(has_text="Documents:")).to_have_count(0)
        visit.go("Your projects")
        expect(page.get_by_role("link", name="My flat 2 documents")).to_be_visible()


def test_what_somebody_sees_while_it_takes_time(ada, reader):
    page = ada.page
    held = Held(page)
    ada.add(LEASE, RULES, a_file("a third.txt", b"Something short"))
    ada.there("lease", "House rules", "a third")
    expect(page.get_by_role("progressbar", name="lease is on its way")).to_be_visible()
    held.wait_for(2)
    page.wait_for_timeout(100)
    assert len(held) == 2  # two at a time, so that each of them is there sooner
    press(page, "Cancel a third")
    ada.there("lease", "House rules")

    held.let("lease.pdf")
    ada.says("lease", "Reading").says("House rules", "Cancel")
    # They look at something else meanwhile. That stops nothing.
    ada.go("Your projects").title("Your projects")
    held.let("House rules.docx")
    expect(page.get_by_role("list", name="Your projects")).to_contain_text("My flat")
    ada.go("My flat").title("My flat").there("lease", "House rules")
    ada.says("lease", "Reading").says("House rules", "Reading")
    reader.set()
    ada.says("lease", "Ready").says("House rules", "Ready")


def test_a_file_that_somebody_stops_in_the_middle(ada, reader):
    page = ada.page
    held = Held(page)
    ada.add(LEASE)
    held.wait_for(1)
    with page.expect_event("requestfailed"):  # the browser has given it up
        press(page, "Cancel lease")
    expect(page.get_by_role("button", name="Choose files")).to_be_visible()
    # Not with `unroute`: Playwright then sends on whatever it still holds, the cancelled one, too.
    ada.add(RULES)
    held.wait_for(2).let("House rules.docx")
    ada.there("House rules")
    page.reload()
    ada.there("House rules")


def test_what_has_left_cant_be_stopped_any_more(ada, shelf):
    """All of it is at the API, which is still busy with it."""
    ada.add(LEASE)
    on_its_way = ada.page.get_by_role("progressbar", name="lease is on its way")
    expect(on_its_way).to_have_attribute("aria-valuenow", "100")
    expect(ada.page.get_by_role("button", name="Cancel lease")).to_have_count(0)
    shelf.set()
    ada.says("lease", "Ready")


def test_when_a_file_doesnt_arrive(ada):
    page = ada.page
    page.context.set_offline(True)
    ada.add(LEASE).says("lease", "We can't be reached. Are you online?")
    page.context.set_offline(False)
    press(page, "Try again")
    ada.says("lease", "Ready")

    refused = {"status": 409, "json": {"detail": "too_many_documents"}}
    page.route("**/documents", lambda route: route.fulfill(**refused))
    ada.add(RULES).says("House rules", "There can be 20 documents in a project")
    expect(page.get_by_role("button", name="Try again")).to_have_count(0)  # it wouldn't help
    page.unroute("**/documents")
    press(page, "Remove House rules")
    ada.add(LEASE)
    twice = ada.row("lease.pdf")  # two that would look the same show their endings
    expect(twice).to_have_count(2)
    expect(twice.last).to_contain_text("You already have this one")


def test_a_document_that_cant_be_deleted_now(ada):
    page = ada.page
    ada.add(LEASE).says("lease", "Ready")
    page.route("**/v1/documents/**", lambda route: route.fulfill(**DOWN))
    press(page, "Delete lease")
    press(page, "Yes, delete it")
    ada.says("lease", "Your projects can't be reached right now")
    page.unroute("**/v1/documents/**")
    press(page, "Yes, delete it")
    expect(page.get_by_role("button", name="Choose files")).to_be_visible()


def test_a_project_that_cant_be_opened_now(ada):
    page = ada.page
    ada.go("Your projects").title("Your projects")
    page.route("**/v1/projects/*", lambda route: route.fulfill(**DOWN))
    ada.go("My flat").title("My flat")
    expect(page.get_by_text("Your projects can't be reached right now")).to_be_visible()
    page.unroute("**/v1/projects/*")
    press(page, "Try again")
    expect(page.get_by_role("button", name="Choose files")).to_be_visible()


def test_the_list_of_projects_knows_what_this_page_knows(ada):
    page = ada.page
    ada.add(LEASE).says("lease", "Ready")
    page.route("**/v1/projects", lambda route: None)  # the API takes for ever
    ada.go("Your projects").title("Your projects")
    expect(page.get_by_role("link", name="My flat 1 document")).to_be_visible()


def test_files_for_a_deleted_project_dont_travel_on(ada):
    page = ada.page
    held = Held(page)
    ada.add(LEASE)
    held.wait_for(1)
    press(page, "Rename or delete this project")
    page.get_by_role("menuitem", name="Delete").click()
    with page.expect_event("requestfailed") as stopped:
        press(page, "Yes, delete it")
    assert stopped.value == held[0].request
    ada.title("Your projects")


def test_logging_out_while_a_file_is_on_its_way(ada, people):
    """In this tab and in another one. The login has ended, so nobody is asked whether they really
    want to leave: whoever said no would go on seeing what isn't theirs any more."""
    page, asked = ada.page, []
    page.on("dialog", lambda dialog: (asked.append(dialog.type), dialog.accept()))
    held = Held(page)
    ada.add(LEASE)
    held.wait_for(1)
    other = Visitor(page.context.new_page())
    other.page.goto(f"{SITE}/home/")
    other.title("Your projects").log_out(people[0])
    ada.title("Log in")
    assert asked == []
    ada.log_in(people[0]).title("My flat").add(LEASE)
    held.wait_for(2)
    ada.log_out(people[0])
    assert asked == []


def test_two_tabs_with_the_same_project(ada):
    """What happens in one of them stands in the other one as soon as somebody looks at it."""
    page = ada.page
    other = Visitor(page.context.new_page())
    other.page.goto(page.url)
    other.title("My flat")
    ada.add(LEASE).says("lease", "Ready")
    come_back = "dispatchEvent(new Event('focus'))"
    other.page.evaluate(come_back)
    other.there("lease")
    ada.add(RULES).says("House rules", "Ready")
    other.go("Your projects")
    expect(other.page.get_by_role("link", name="My flat 2 documents")).to_be_visible()
    press(page, "Delete House rules")
    press(page, "Yes, delete it")
    ada.there("lease")
    other.go("My flat").title("My flat").there("lease")
    press(other.page, "Delete lease")
    press(other.page, "Yes, delete it")
    expect(other.page.get_by_role("button", name="Choose files")).to_be_visible()
    press(page, "Delete lease")  # here it still stands
    press(page, "Yes, delete it")
    expect(page.get_by_role("button", name="Choose files")).to_be_visible()

    press(other.page, "Rename or delete this project")
    other.page.get_by_role("menuitem", name="Delete").click()
    press(other.page, "Yes, delete it")
    other.title("Your projects")
    page.evaluate(come_back)
    ada.title("Nothing here")
    other.page.close()


DRAG = """([event, words]) => {
  const dragged = new DataTransfer();
  if (words) dragged.setData("text/plain", words);
  else dragged.items.add(new File(["The rent is due on the third day."], "dropped.txt"));
  return !document.body.dispatchEvent(new DragEvent(event, {
    dataTransfer: dragged, bubbles: true, cancelable: true
  }));
}"""


def drag(page, event, words=""):
    """A file, or some words. Returns whether the page deals with it. If not, the browser does, and
    opens the file in place of our page."""
    return page.evaluate(DRAG, [event, words])


def test_files_can_be_dropped_anywhere_on_the_page(site, people):
    with browser_at("about:blank", 1200) as page:
        visit = Visitor(page).begin(people[0]).add(LEASE).says("lease", "Ready")
        expect(page.get_by_text("Drop your files here")).to_have_count(0)
        assert drag(page, "dragover")
        expect(page.get_by_text("Drop your files here")).to_be_visible()
        drag(page, "dragleave")
        expect(page.get_by_text("Drop your files here")).to_have_count(0)
        drag(page, "dragover")
        assert drag(page, "drop")
        visit.there("lease", "dropped").says("dropped", "Ready")
        expect(page.get_by_text("Drop your files here")).to_have_count(0)
        # Words that somebody drags to another place are none of our business.
        assert not drag(page, "dragover", "the third day")
        expect(page.get_by_text("Drop your files here")).to_have_count(0)


def test_files_that_are_dropped_before_the_address_is_confirmed(site, people):
    with browser_at("about:blank", 1200) as page:
        visit = Visitor(page)
        visit.sign_up(people[0]).make("My flat")
        expect(page.get_by_text("you need that before you can add documents")).to_be_visible()
        assert drag(page, "dragover")
        assert drag(page, "drop")
        visit.confirm(people[0])
        expect(page.get_by_role("button", name="Choose files")).to_be_visible()  # it's empty


def test_a_second_account_sees_none_of_these_documents(ada, people):
    page = ada.page
    ada.add(LEASE).says("lease", "Ready")
    address = page.url
    ada.log_out(people[0])
    ada.sign_up(people[1]).confirm(people[1])
    page.goto(address)
    ada.title("Nothing here")
    assert "lease" not in page.content()


@pytest.mark.parametrize("width", [360, 1200])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_everybody_can_use_every_state(site, people, reader, width, scheme):
    with browser_at("about:blank", width, scheme) as page:
        visit = Visitor(page)
        visit.sign_up(people[0]).make("My flat")
        everybody_can_use(page)
        visit.confirm(people[0])
        expect(page.get_by_role("button", name="Choose files")).to_be_visible()
        everybody_can_use(page)
        reader.set()
        long = a_file("Two hundred signs without a blank" + "x" * 160 + ".txt", RENT.encode())
        visit.add(HALF, SCAN, long).says("letters", "Ready").says("Two hundred", "Ready")
        visit.says("Old notes", "scan")
        reader.clear()
        held = Held(page)
        visit.add(LEASE, FILM, RULES).says("film", "We can read")
        held.wait_for(2).let("lease.pdf")
        visit.says("lease", "Reading").says("House rules", "Cancel")
        drag(page, "dragover")
        everybody_can_use(page)
        drag(page, "dragleave")
        press(page, "Delete letters")
        everybody_can_use(page)
        reader.set()


def test_a_keyboard_is_enough_for_a_document(site, people):
    with browser_at("about:blank", 1200) as page:
        # The browser reports a file chooser only to those who have asked for it before. A key opens
        # one faster than `expect_file_chooser` can ask.
        page.on("filechooser", lambda chooser: None)
        visit = Visitor(page).begin(people[0])
        page.get_by_role("button", name="Choose files").focus()
        with page.expect_file_chooser() as chooser:
            page.keyboard.press("Enter")
        chooser.value.set_files([LEASE])
        visit.says("lease", "Ready")
        page.get_by_role("button", name="Add documents").focus()
        page.keyboard.press("Tab")
        expect(page.get_by_role("button", name="Delete lease")).to_be_focused()
        page.keyboard.press("Enter")
        page.keyboard.press("Tab")
        page.keyboard.press("Enter")  # "Yes, delete it"
        expect(page.get_by_role("button", name="Choose files")).to_be_visible()


def test_the_address_of_the_page_in_a_new_project(site, people):
    """The way of somebody who begins: from the name of a project to its first document."""
    with browser_at("about:blank", 1200) as page:
        visit = Visitor(page)
        visit.sign_up(people[0]).confirm(people[0])
        visit.fill(Name="My flat")
        press(page, "Create the project")
        visit.title("My flat").add(LEASE).says("lease", "Ready")
        assert page.url.startswith(f"{SITE}/project/?id=")
