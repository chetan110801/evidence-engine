# Evidence Engine

Ask a research question about physics, astronomy or philosophy, and get an answer built only from papers and primary texts, with every statement cited. For a contested claim it lays out the evidence for and against, and it flags retracted work.

**Status:** in development; design phase.

## What it will do
- **Search** about 100k papers (OpenAlex) and classic philosophy texts (Project Gutenberg) with hybrid keyword + vector search and a reranker.
- **Ask:** answers whose citations are checked in code; it says "not enough evidence" instead of guessing.
- **For and against:** which papers support or contradict a claim, with retracted papers flagged.
- **Research mode:** an agent that follows citations for hard questions, within step and spend budgets.

## How it's built
- Evals on a public benchmark (SciFact) and a hand-written golden set, gating every pull request.
- One gateway for every model call: retries, fallbacks, spend caps, tracing.
- Logs, traces and metrics, with SLOs, dashboards and alerts.
- Deployed on Google Cloud by CI/CD; infrastructure as code.
- Every design decision recorded as an ADR.

## Data
Paper metadata from [OpenAlex](https://openalex.org) (CC0). Classic texts from [Project Gutenberg](https://www.gutenberg.org) (public domain in the US). Evaluation claims from [SciFact](https://github.com/allenai/scifact).
