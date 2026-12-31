# Tooling: the small decisions

One line each: the choice, why, and what else was considered. The decisions that shape the product are in [DECISIONS.md](DECISIONS.md). The owner can overrule any line here.

## 21 December 2026 · the skeleton
- **Python 3.14** (installed by uv, 3.14.x only), not 3.15: one version on the laptop, in CI and in the container, and nothing in 3.15 that we need. Moving up is a decision.
- **src layout, built with uv_build**: tests import the installed package, never a file that happens to sit in the working folder.
- **ty 1.5 as the type checker**, not mypy 2.5 or pyright: stable since 1.0 (1 Dec 2026), much faster, and the same toolchain as uv and ruff. Astral reports 95% typing-spec conformance against mypy's 57%.
- **Ruff for lint and format**, line length 100, rules E/W/F/I/B/UP/SIM/C4/RUF/S/PT/N/DTZ/T20/LOG/G/ASYNC/ANN; tests may skip annotations and use `assert`.
- **One version of each tool, in uv.lock**: ruff and ty run in pre-commit through `uv run`, so the editor, the hooks and CI all use the locked versions. The remote hooks (hygiene checks, uv-lock, gitleaks) are pinned by tag.
- **pre-commit 4.7**, not prek: the standard. prek is a faster drop-in that reads the same config, if hook time ever matters.
- **Secrets are caught in three places**: gitleaks in pre-commit (staged changes), gitleaks in CI (every commit, since local hooks can be skipped), and GitHub's secret scanning with push protection (free for public repos, switched on).
- **`uv audit` in CI**: the locked dependencies are checked against the OSV vulnerability database on every PR. It's still marked experimental in uv 0.14, so CI opts in explicitly.
- **Settings with pydantic-settings**: plain variable names (LOG_LEVEL, LOG_FORMAT), read once through `get_settings()`, frozen. `hide_input_in_errors=True`, because without it a wrong value is printed in the startup error, and that could be a key pasted into the wrong line (tested).
- **Logging: the standard library plus a 40-line JSON formatter**, not structlog or python-json-logger: no dependency, and the field names are the ones Cloud Logging reads (`severity`, `message`, `time`). The request ID comes from a ContextVar, so concurrent requests never mix. `LOG_FORMAT=console` gives readable lines locally.
- **GitHub Actions pinned by commit SHA**, with the version in a comment: a tag can be moved to point at malicious code (the tj-actions compromise, March 2025). Dependabot updates the SHAs.
- **CI runs on `ubuntu-24.04`**, pinned rather than `ubuntu-latest`, so the runner changes only when we decide.
- **Dependabot for uv, pre-commit and GitHub Actions**, weekly, minor and patch updates grouped, with a 7-day cooldown after each release (its default is 3).
- **AGENTS.md only, no CLAUDE.md**: Claude Code reads AGENTS.md itself when there's no CLAUDE.md (since v2.1.277, September 2026); a CLAUDE.md would replace it rather than add to it.
- **Line endings normalised to LF** (`.gitattributes`): the repo is edited from Windows and Linux.
- **Conventional Commits** (`feat:`, `fix:`, `docs:`, `chore:`) and matching branch prefixes: a history that reads like a changelog.

## 26 December 2026 · smaller before the first commit
- **No database and no folder for decision records (ADRs).** The first draft had a local Postgres and an ADR template. The design needs neither: OpenAlex holds the papers, and [DECISIONS.md](DECISIONS.md) holds the decisions.

## 26 December 2026 · the base code
- **httpx2 instead of httpx** for the search (OpenRouter's library brings httpx along for the calls of the model): a fork with the same interface, actively maintained by the Pydantic team.
- **Server-Sent Events from FastAPI itself** (`fastapi.sse`), no extra library. The page reads them with `fetch`, because the browser's `EventSource` can only send GET requests.
- **One file knows the model's provider** (`services/live.py`). At first it sent the request itself, since 30 December through LangChain's client (D19). The form is a Pydantic class of ours, then as now.
- **`require_parameters` in every model request**: two of the five companies that run Haiku don't support forms with a fixed schema, and without this line OpenRouter may pick one of them.
- **Model replies in the saved cases are marked** `"by": "hand"` or `"by": "live"`. The first six were written by hand, because no key existed yet. Three cases have real replies since 27 December. The page says which kind it shows.
- **pytest-xdist** runs the tests side by side on the laptop (`-n 6`).
- **Next.js as plain files** (`output: "export"`), without a library for the state: these pages don't need one. Its tests use Node's own test runner.
- **The page's examples come from the cases** (`python -m evals.examples`), and a test compares them. So a changed field in the API stops the page's type check.
- **Two-stage Dockerfile, and a `.dockerignore` that lists what goes in**, not what stays out: a forgotten `.env` can't get into an image.
- **uvicorn without its access log**, because that would hold IP addresses; one process, because it mostly waits.
- **The release is a shell script with `gcloud`**, not Terraform and not a workflow on GitHub: there is one service, and no key for the cloud has to lie at GitHub. Its test uses shell functions in place of `gcloud`, `git` and `uv`.

## 27 December 2026 · the review of the code
- **One line of code finds the end of a sentence**, not a language library such as spaCy: it finds 96.5% of the ends in 5,183 abstracts, and when it misses one, the visitor reads one sentence more. A library would be the largest dependency in the container.
- **A publisher's mark at the start of a title means "retracted", not the word alone**: `RETRACTED:`, `[Withdrawn]`, `Retracted article`. The word also starts the titles of papers about retractions.
- **An exact sign test in a few lines** (`evals/compare.py`) and no library for statistics: it needs only the numbers of better and worse cases.
- **SciFact's runs lie in numbered folders like all the others**, so the same program compares them.
- **The load test asks the system for a free port.** With a fixed one, two runs at the same time got in each other's way.
- **`repair.toml` names a list of test results** (`results`, in the JUnit format that pytest writes by itself), so that a repair tool can compare the tests by name.
- **`ask` in `repair.toml` changes two settings, not our code:** the address of the model, and a key that says "none". A switch "I run in a repair" would be a second way through the app, and what is tested there wouldn't be what visitors get.
- **`saved` in `repair.toml` names where new answers are kept**, and `ask` keeps them. Every test that replays a case needs them after a changed prompt, and so do the page's examples.
- **`cases` in `repair.toml` names the file of each case.** The repair tool shows the question or the claim to the person who decides, and marks its words in the change.
- **Each example of the page is a file of its own**, named after its case. In one file for all four, two changes to different cases would get in each other's way.

## 27 December 2026 · the page in a real browser
- **A small test of the page has five seconds** (`--test-timeout` in `web/package.json`). Node's own limit is none: a test that waits for something that never comes would hang, and not fail.
- **Playwright opens the built page in Chromium** (`web/test_page.py`), with the real API and saved answers behind it. Not a simulated page (jsdom): that knows neither the network nor the width of a phone. Not by hand: nobody repeats that after every change.
- **A dependency group of its own** (`browser`): the browser and its driver take about 460 MB, and neither a plain `pytest` nor the box of a repair agent needs them.

## 27 December 2026 · the live steps and the lab
- **The lab stands in `evals/`**, not in the app: the container gets only `src/`, so no visitor can reach a switch. It listens on 127.0.0.1 only, because whoever reaches it can spend our money.
- **One page with two entrances**, `/` and `/lab/`: what we try out in the lab is what visitors get.
- **The page sends its switches right before each question.** A state that only the server knows can differ from what the page shows, and in our first version it did.
- **No library for charts**: a bar that shows seconds is one element with a width.
- **`trailingSlash` in Next.js**: a plain file server then finds `/lab/` without a rule of its own.

## 29 December 2026 · before the first release
- **A release names the version of each key**, not `latest`, as [Google advises](https://docs.cloud.google.com/run/docs/configuring/services/secrets) for keys in environment variables. Otherwise a new key would reach visitors whenever the container starts again.
- **No *liveness probe***, the question "are you still there?" that Cloud Run can ask a container every few seconds, to replace one that hangs. Google's page on [billing](https://docs.cloud.google.com/run/docs/configuring/billing-settings) says that such probes need the mode that charges for idle time, too. Our check from outside calls every 5 minutes, so the container is never idle long enough to go away: about $40 a month (estimate), instead of nothing. And nothing we know of can hang it: every call to the outside has a time limit, and the ugliest text that our limits let through takes 0.12 s (measured). If it happens anyway, the check from outside sends an e-mail.

## 29 December 2026 · a case that fails
- **A known mistake stands in the file of its case** (`fails_today`), not on a branch that waits for the repair: there, the numbers of `main` would look better than the app is. And not in a list of its own, because that would have to be kept in step with the cases.
- **It names the field that comes out wrong,** not only the case: a note for the whole case would also excuse the next mistake in it.
- **When the case passes again, that's a line on the screen and no error.** Otherwise the pull request with the repair would turn red because of its own success.

## 29 December 2026 · the new look
- **IBM Plex, from our own address** (three files, 84 kB, SIL Open Font License), not from Google Fonts: a visitor's address goes to no further company, and a browser loads only the letters that it needs. *Sans* is the app. *Serif* on yellow is copied word for word from a paper. *Mono* is what a machine wrote. No other use, so nobody mistakes our words for a paper's.
- **`look.css` holds the colours, the letters and the sizes**, `globals.css` only what this app has. The second project uses the same file.
- **`light-dark()` in CSS**, not a second list of colours for the dark: each colour has both of its values in one line, so neither gets forgotten.
- **axe-core looks at every state of the page** (`axe-playwright-python`, in the browser tests). Not Lighthouse, which opens a page once and sees no answer. A program finds unreadable text and buttons without a name. Whether a page makes sense, it can't tell.
- **One button that says *Ask* or *Stop***, not two: two would change places under the pointer. In our first version, a press on *Stop* also asked again at once, and the browser test found it.
- **Enter asks, Shift+Enter begins a new line**, as in other apps that have such a box.
- **The numbers stand in a sentence where the model wrote them**, not in a row at its end: so a reader sees which paper says which part.
- **Never more than two columns of papers**: in three, a quote is one narrow strip.

## 29 December 2026 · the start page
- **A saved answer opens at once.** Before, its steps were played again, four times as fast as they were. Whoever opens a saved answer wants to read it, and the steps with their real times are one click away.
- **The part of an address behind `#` says what is shown** (`/#power-posing`): ready-made files need no server for that, and a browser never sends this part to anybody. The other way was a page of its own for each saved answer: more files, for the same thing.
- **An answer to one's own question is called `#answer`**, whatever was asked, and it's kept only until the page is closed. To keep it longer, it would have to lie in the browser or with us.
- **The saved answers are links and not buttons**: they can be copied, opened in a second tab and reached with the keyboard, without code of ours.
- **The example on the start page is read from a saved answer**, title, year, side and sentence. So it can't promise something that the app doesn't do.
- **After a stop nothing is shown any more, also nothing that had already arrived**: several events can come in one piece.
- **The address is watched from the moment `lib/place.ts` is loaded,** not from when React is ready. In between, the framework writes back the address it began with: with a processor six times slower, 2 of 60 early clicks on a saved answer got lost (measured). Now none does.

## 29 December 2026 · the page Quality
- **One file with all its numbers** (`web/lib/quality.json`), written by `evals/quality.py`, as the examples are. The page could count them itself, but then the rules for counting would stand in two languages.
- **"Open mistake" comes from the note in the file of the case** (`fails_today`), not from a run. A test already makes sure that every case without such a note passes. And a repair agent, which may not touch the page, would otherwise break our own test with every good repair.
- **Every score now names its command and its day.** So the page can tell a run with everything asked anew from one with saved papers. The seven runs of 29 December got their day afterwards, from the commit that brought them.
- **The range around a share is computed in a few lines** (Clopper and Pearson's exact interval), without a library: SciPy would be the largest package that the evals need. We compared the two for 384 counts, and none differs by more than rounding.
- **The menu stands in one part** (`Top.tsx`). Visitors get two places, the lab two more.
- **The first sentence of a case's `why` is its line on the page.** Two texts for one case would soon say different things.
- **The browser tests look for words that are broken in two,** in every state they check, because we had overlooked one on a phone. Only what is longer than 20 letters may break, such as an address.

## 29 December 2026 · "Is something wrong here?"
- **What visitors call wrong is one line more in the log.** There, it stands next to the record of the answer and is deleted with it after 30 days. A database would be one more thing to protect.
- **The limit for reports is a second one of the same kind** (`VisitorLimit`), not the one for questions: whoever helps us shouldn't have to wait for an answer.
- **The API answers with nothing (204),** because the sentence that thanks belongs to the page, like all the others.
- **After the click, the keyboard goes on at the thanks.** The pressed button is gone, and the browser would begin at the top of the page again.

## 29 December 2026 · the page from ready-made parts
- **shadcn/ui's parts are files in our repository** (`web/ui/`), taken over by hand from version 4.24.1, and only those that the pages need. Its command-line tool would write its own colours and letters next to ours.
- **Tailwind's names point at our colours** (`@theme inline` in `look.css`). So `light-dark()` stays the only switch between light and dark, and no part lists a second look for the dark.
- **Base UI only where the behaviour is difficult**: the tabs (arrow keys, and what a screen reader says) and the card on a number (a short delay, Escape, the edges of the screen). Buttons, fields, one of several, a list that folds out: the browser does these well by itself. The two weigh 37 of the 289 kB of a first visit (measured by building the page without them).
- **The card on a number is for the eyes only** (`aria-hidden`): whoever uses a finger or listens to the page never meets it. So nothing in it can be pressed, and all of it also stands where the number leads.
- **No soft change of colour on the button that says *Ask* or *Stop***: in the tenth of a second in between, its letters were hard to read. axe found it in the browser tests.
- **The browser tests look at colours only when nothing moves any more** (30 December). The headline fades in, and half-way its contrast is 1. On a busy laptop, axe looked at that moment once. With all movements slowed down to 3 s, it did so every time, until the tests waited.
- **A light runs over the step that is at work**, and over the headline. Whoever has asked the device for less motion sees plain letters.
- **The arrow behind a link stands in a room of its own**, not in the line: otherwise it sometimes stood alone on the next one.
- **What we looked at before:** Consensus, Elicit and Perplexity for the box and the sources, Linear and Langfuse for the menu and the steps, and shadcn/ui's *Prompt Input*, *Inline Citation*, *Trace* and *Suggestion*.

## 30 December 2026 · LangGraph and LangChain inside
- **One graph serves all requests** (`pipeline.py`). It's put together once, at the start. What belongs to a single request comes along with it: its record, its services, its deadline.
- **LangGraph saves nothing here.** A request takes about eight seconds. If the server dies meanwhile, the visitor asks again, and that is cheaper than a database.
- **What a step hands on is a class with fixed fields, not a dictionary.** So the type check knows them. But LangGraph silently ignores a wrong name in what a step gives back: only the tests of the whole way notice that.
- **The pause before a repeat lasts 0.1 to 1.1 seconds** (before: 0.1 to 0.5). LangGraph adds up to a second, at random. A repeat starts only if the longest pause still fits into the step's time.
- **The obvious switch against repeats makes it worse** (`services/live.py`): with `max_retries=0`, OpenRouter's library beneath LangChain's client takes its own rule, and repeats a failed call for up to an hour. `retries: None` ends all of them.
- **The library gets a limit of 25 seconds.** Without one it gives up after 5, and the judge often needs longer. The real limits are set by the step.
- **What the library loads at its first call, we load at the start** (`services/live.py`): 187 modules, a fifth of a second on a laptop. Otherwise the first visitor waits for it, and everybody else, too.
- **No second processor during the start,** which Google offers (`--cpu-boost`). Loading libraries is work for a single one: in our container, two were no quicker than one (measured).
- **`finish_reason: "error"` counts as no answer.** The provider reports a failure in the middle of writing with status 200 and half a text, and the library hands that on like any other answer.
- **An error doesn't name its cause.** The message of a broken form repeats what the model wrote, and that can be a sentence from an abstract or the visitor's words. Errors get into logs.
- **LangGraph's own log lines are off below WARNING,** because it writes one with the whole error at every repeat. Our record says the same in one word.
- **LangChain's own traces are switched off in the code** (`services/form.py`). Otherwise a variable in someone's shell would be enough to send every question to LangSmith. Ours are built from the record.
- **Our calls don't say that they come from LangChain** (`app_url`, `app_title`), which its client does by itself.
- **The pretend provider in the tests sends whole answers.** The library refuses one that lacks a number or a header, which our own code didn't need.

## 30 December 2026 · traces and experiments at LangSmith
- **One plain request for a trace** (`POST /runs/batch`), not LangSmith's client. Its documentation recommends the client. But that one works in a second thread, and on Cloud Run nothing works any more once the request has ended.
- **A trace leaves before the request ends,** after the answer. The page is finished as soon as the answer is there: it doesn't wait for the end of the connection.
- **Two seconds at most, then a minute without another try.** Otherwise a LangSmith that hangs would keep every request open, and one container has room for 40. A hundred failures at once are one line in our log.
- **A visitor who leaves has a trace, too.** The framework stops our code then, so this one piece is protected against it (`shield`, from anyio, which now stands among our packages by name).
- **A question that step 1 turns away has none.** A flood of those would use up the month.
- **An error is the one that counted.** A call that failed once and then worked says so in its numbers, not as an error. Otherwise LangSmith's list of failed requests would be full of good ones.
- **The cost is the one that the provider names.** Without it LangSmith computes its own from a list of prices, and knows nothing of OpenAlex.
- **Traces from a laptop stand apart from those of visitors:** the project is called `evidence-engine-dev`, and a release sets its own name. The load test sends none.
- **The key for LangSmith is the only one a release can do without.**
- **A pair has the same number in every experiment,** computed from its claim, its paper and the right answer. That's how two versions can stand side by side. How LangSmith uses that number isn't written down, so the first real upload has to show it.
- **The measurements of 29 December have only their day,** not the time of each pair. New ones have both.
- **No test reaches the internet** (`tests/conftest.py`): one that looks up any address but this machine's has failed. None of ours did. But a test that forgets its stand-in would pass without this rule: our code takes a trace that was refused for a bad connection, and goes on.

## 30 December 2026 · the page, seen as a visitor
- **A quote opens only on a number where the mouse has moved** (`web/ui/hover-card.tsx`). The page also changes under a mouse that rests: an answer arrives, and a number lies there now. A browser calls that a hover, too, so a card opened by itself and covered the headline.
- **"Seconds so far" counts from the press.** Until then it added up the finished steps, so the time until the first one arrived was lost: with an app that has to wake up, the clock would have jumped back to 0. A finished answer says "7.5 s of work": the steps alone, as the record has them.
- **The claim above the example on the start page is a link** to its whole answer. It looked like something to press, and nothing happened.

## 30 December 2026 · papers and texts of an odd form
- **A paper that our record can't take is left out, and counted** (`steps/prepare.py`). There is no list of what can be wrong with one: if building the record fails, or writing it, the paper is unreadable.
- **More than half unreadable is an error of ours.** One in 25 is an accident. Most of them mean that OpenAlex has changed its form, and then an answer from the rest would hide it.
- **Our code writes each event itself** (`raw_data` in `api.py`). FastAPI would do it after our function has handed the event over, so an error in there got past our `except`: the visitor saw the stream stop, and heard no reason.
- **A request that nobody can read gets one word and status 422.** FastAPI's own answer repeats the whole input, and breaks where that can't be written. Our page doesn't send one: where a text box is full, Chrome never cuts an emoji in half (tried).
- **The log writes half an emoji as `\ud83d`** (`logs.py`), which JSON reads as the same sign. Before, Python refused to write the line, and the record of that request was lost.

## 30 December 2026 · accounts, projects and the wall between them
- **Plain SQL in one file** (`documents/store.py`), with psycopg and its pool of connections. A library that writes the queries, such as SQLAlchemy, would hide what this file has to show: each of them names its owner.
- **No open connection without a visitor:** none at the start, and after a minute without work it goes. Neon counts the hours in which a database is awake, and a single connection keeps it so. The first request after a pause opens a new one.
- **A query may take ten seconds.** Then the database ends it, and the page says that the projects can't be reached.
- **The database's own messages stay out of our log.** They can repeat a row, and with it what somebody wrote. The log names the rule that was broken, and nothing more.
- **Forty lines of our own bring the tables up to date** (`documents/migrate.py`), not Alembic: numbered files, each once, all in one step. A fingerprint notices if somebody changes a file that has run.
- **Such a file only adds.** While a release is under way, the version before still works with the new tables.
- **The number of a project is random** (`gen_random_uuid`). So an address tells nobody how many there are, or which one comes next.
- **The first visit makes the account, inside the database** (`enter()`), because the app's own role may neither read nor change the table of accounts.
- **PyJWT checks the login token,** and a few lines of ours fetch Google's keys as often as its reply says. Google's own package for servers would bring its database and its file store along. If Google can't be reached, the keys we have go on working until they end.
- **On a laptop, Google's own stand-in for its login** (`compose.yaml`, `Dockerfile.login`). The page talks to it with the same library as later to the real Firebase, without an account, a key or a mail. The lab shows the links that would stand in one.
- **Its tokens aren't signed.** Only `evals/laptop.py` believes them. The app refuses them, and nothing of `evals/` is in its container. Both have a test.
- **There, the number of a person is their address.** If the stand-in forgets an account, whoever signs up again still finds their projects.
- **Nothing younger than a week** gets into that container (`npm --before`), or among our own packages.
- **The ports are 15432 and 9099.** A database that somebody has on their laptop already uses 5432.
- **Firebase's code comes only with the pages that need it** (`import()` in `lib/login.ts`), and no other file of the page knows it. Google's script for its login belongs to the two pages with its button.
- **Behind the links in a mail stand Firebase's own pages.** From there, a button leads back to ours.
- **One page for all projects,** and the number stands in the address (`/project/?id=…`). The website is plain files, so there can't be one for each. The number opens nothing by itself.
- **The door reads its fields when a button is pressed,** and its buttons wait until our code is there. A password manager is quicker than our code, and what it had filled in was lost. The question box had the same gap.
- **A confirmed address needs a new token.** The old one goes on saying "not confirmed" for up to an hour, in the other tabs, too. So the page compares the two whenever somebody comes back to it (`lookAgain`). A test with two tabs has found that.
- **The code of a project's page comes while somebody types its name.** React holds a page back for 0.3 s if its code comes late, and here it did so twice: 862 ms after the press, and now 79.
- **Each process of the tests has a database of its own.** Without Docker, these tests are left out on a laptop. In CI they fail instead: there, nobody would notice the gap.
- **One browser for all tests of the page,** with a fresh context for each. That saves about a second a test.
- **The page can be built without accounts** (`NEXT_PUBLIC_FIREBASE_PROJECT=`), and then nothing leads there. CI builds it both ways.

## 31 December 2026 · documents in a project
- **The first bytes of a file say which kind it is** (`reading/kinds.py`), not its name and not what the browser says.
- **A file travels as it is, with its name in a header.** A form would need one more package, and our code couldn't stop as simply after 20 MB.
- **Four uploads at a time** in one program, because each lies in its memory for a moment.
- **pypdfium2 gives us each letter with its place** (`reading/pdf.py`), not its finished text. Only the places show columns, headings and tables.
- **A Word file needs no package:** it's a zip with XML in it (`reading/word.py`). What it may become when it's unpacked has a limit.
- **Four calls to Google in plain HTTP** (`google.py`), for the files and the queue. Google's own packages would bring a second HTTP library and gRPC along.
- **One document at a time is read,** and the container has 1 GB of memory, half of it for the reader's process.
- **What is deleted is gone.** Google's store would keep it for seven more days, so `deploy/setup.sh` switches that off.
- **All six settings for own documents, or none.** With one missing, the app doesn't start.
- **On a laptop, a folder and a task in the same program** take the places of Google's store and queue (`evals/laptop.py`).
- **Files on their way belong to no page** (`web/lib/uploads.ts`), so they go on while somebody looks at another one. They travel with `XMLHttpRequest`, because `fetch` can't say how much has left.
- **The page asks for news** after half a second, then less and less often, at most every three seconds, and only while something is being read. An open connection for each visitor would be quicker by a moment, and keep the server awake.
- **"Ready" stands only at a document that wasn't ready when somebody opened the page.** Later, that's no news.
- **CI reads a small PDF inside the real container** (`tests/keys.pdf`): the limits of the reader's process are different there.
- **Dependabot leaves out new versions of Python, Node and the database.** Each is a change of its own, in several files at once.
- **An exam for the reader is worth something once.** Whoever looks at what went wrong and then changes a rule adds its papers to those that the rules were made with (`MADE_WITH` in `evals/reading.py`).
