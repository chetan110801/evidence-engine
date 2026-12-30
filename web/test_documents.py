"""Documents in a real browser: somebody adds them, watches them being read, and deletes them. The
database, the login, the files and the queue behind the page are those of the lab (conftest.py)."""

import threading
from urllib.parse import unquote

import pytest
from playwright.sync_api import expect

from evidence_engine.documents import reading, work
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


@pytest.fixture
def reader(monkeypatch):
    """Nothing is read until the test says so."""
    go, real = threading.Event(), reading.read

    async def read(*given):
        while not go.is_set():
            await work.asyncio.sleep(0.01)
        return await real(*given)

    monkeypatch.setattr(work.reading, "read", read)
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
        chooser.value.set_files([LEASE, RULES, SCAN, HALF, FILM])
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
    press(page, "Cancel lease")
    expect(page.get_by_role("button", name="Choose files")).to_be_visible()
    page.unroute("**/documents")
    ada.add(RULES).there("House rules")
    page.reload()
    ada.there("House rules")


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
    down = {"status": 503, "json": {"detail": "projects_down"}}
    page.route("**/v1/documents/**", lambda route: route.fulfill(**down))
    press(page, "Delete lease")
    press(page, "Yes, delete it")
    ada.says("lease", "Your projects can't be reached right now")
    page.unroute("**/v1/documents/**")
    press(page, "Yes, delete it")
    expect(page.get_by_role("button", name="Choose files")).to_be_visible()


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


DROP = """(event) => {
  const files = new DataTransfer();
  files.items.add(new File(["The rent is due on the third day of each month."], "dropped.txt"));
  document.body.dispatchEvent(new DragEvent(event, {
    dataTransfer: files, bubbles: true, cancelable: true
  }));
}"""


def test_files_can_be_dropped_anywhere_on_the_page(site, people):
    with browser_at("about:blank", 1200) as page:
        visit = Visitor(page).begin(people[0]).add(LEASE).says("lease", "Ready")
        expect(page.get_by_text("Drop your files here")).to_have_count(0)
        page.evaluate(DROP, "dragover")
        expect(page.get_by_text("Drop your files here")).to_be_visible()
        page.evaluate(DROP, "dragleave")
        expect(page.get_by_text("Drop your files here")).to_have_count(0)
        page.evaluate(DROP, "dragover")
        page.evaluate(DROP, "drop")
        visit.there("lease", "dropped").says("dropped", "Ready")
        expect(page.get_by_text("Drop your files here")).to_have_count(0)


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
        page.evaluate(DROP, "dragover")
        everybody_can_use(page)
        page.evaluate(DROP, "dragleave")
        press(page, "Delete letters")
        everybody_can_use(page)
        reader.set()


def test_a_keyboard_is_enough_for_a_document(site, people):
    with browser_at("about:blank", 1200) as page:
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
