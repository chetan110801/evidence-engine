# Evidence Engine

Type a research question or a claim. Get a short answer made only from the abstracts of published papers, with the exact sentence from each paper it rests on.

**Status: the base code.** The whole path runs and has tests, and it has answered ten real questions. How well it reads a single paper [is measured](docs/DESIGN.md#10-how-we-measure-quality): in eight runs of the same 100 pairs, 71 to 76 papers stood where experts see them, and 14 to 17 on a wrong side. Whole answers are measured on seven test cases: of six with an expected label, none was wrong. That proves little yet, and nothing is online. Accounts and projects [for your own documents](docs/DESIGN.md#15-your-own-documents) are being built: so far, somebody can sign up, make a project and add documents. These are read and cut into passages, but nobody can ask them yet. Read [the design](docs/DESIGN.md) and [the decisions behind it](docs/DECISIONS.md).

![A claim with its label, one square for each paper, the answer, and below it the sentences from the papers](docs/page.png)

## The idea
A language model writes convincing sentences whether or not a source supports them. So here the model never has the last word:

- **Ordinary code checks every quote.** A quote that isn't in the paper's abstract, word for word, is dropped. So is one that leaves out the *no* or *not* in front of it. A sentence without a checked quote is dropped too. The page shows the whole sentence around each quote.
- **A claim gets a label:** *Supported*, *Contradicted*, *Papers disagree* or *Not enough evidence*. Code computes it from the checked quotes. The model doesn't choose it.
- **Retracted papers stand apart** and never count as evidence.
- **No papers, no answer.** If the search fails, the model doesn't fill the gap from what it learned in training.
- **Readers find what tests miss.** Below every answer, one click says what is wrong with it. A real mistake becomes a test case.

The label describes the papers that were found. It doesn't say what is true, and it isn't medical advice.

## What it's built with
| Part | With |
|---|---|
| the steps, one repeat, what follows a failure | LangGraph |
| the two calls of a small language model | LangChain, OpenRouter, Claude Haiku 5.5 |
| the quote check, the label, the time limits, the records | our own Python |
| the forms between all parts | Pydantic |
| a trace of each question, and measurements side by side | LangSmith |
| the API | FastAPI |
| who somebody is | Google's Firebase |
| projects, documents, and the wall between accounts | Postgres |
| reading PDF files | pypdfium2, and rules of our own |
| the page | Next.js, React, shadcn/ui, Tailwind CSS |
| the tests | pytest, Playwright, axe |

[Decision D19](docs/DECISIONS.md) says why, and what it costs.

## Try it
You need [uv](https://docs.astral.sh/uv/). Nothing here costs money without a key.

```bash
uv sync

# the test cases, with saved answers
uv run python -m evals --all --replay

# one question; put your OpenRouter key into .env
cp .env.example .env
uv run python -m evidence_engine "Is coffee healthy?"
```
Without a key, the last command still shows the papers, but no answer. If it says `search_down`, OpenAlex is probably overloaded. It then refuses searches that come without a key of its own, which is [free](https://help.openalex.org/api/authentication/).

**The lab** shows the real app at work, step by step, and a switch breaks one part of your choice. You need [Node.js](https://nodejs.org) to build the page once.

```bash
(cd web && npm ci && npm run build)
uv run python -m evals.lab
# then open http://localhost:8000/lab/
```
The questions listed on that page have saved answers and cost nothing.

With [Docker](https://docs.docker.com/get-started/get-docker/), the lab has accounts, projects and documents, too. It starts a database and Google's own stand-in for its login by itself. Nothing leaves your laptop: what would be a mail stands on the lab's page.

**Traces:** with a free [LangSmith](https://smith.langchain.com) key in `.env`, every question leaves one there. It shows how long each step took and what it cost, and no word of the question.

The API alone: `uv run uvicorn --factory evidence_engine.api:create_app`. The visitors' page alone: `npm run dev` in `web/`.

## Data
- **Papers:** [OpenAlex](https://openalex.org) (CC0), searched at the moment of the question. Abstracts only, no full texts.
- **Tests:** the plan is 40 cases of our own, and 100 pairs of a claim and an abstract, labelled by experts, from [SciFact](https://github.com/allenai/scifact). The pairs are measured. Seven of the 40 cases are written, in `evals/cases/`. Two of them use invented papers and say so.

## License
[MIT](LICENSE)
