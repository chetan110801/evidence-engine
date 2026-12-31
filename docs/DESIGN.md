# Evidence Engine: design

**Status:** approved by the owner on 26 December 2026, after a second review. The code was reviewed against it on 27 December (both reviews: section 13). The base code exists: every part has its file and its tests. A language model answered ten real questions on 27 December, so time and cost are measured. How well it reads a single paper is measured since 29 December (section 10). **Since 30 December, whole answers are measured too, with a real model: of six cases with an expected label, none was wrong** — six cases prove little, and the page says how little. Section 14 says what is done. Section 15 is the next feature, your own documents: approved on 30 December, and a table there says which parts exist.

Three kinds of numbers appear here, and each one says which it is:
- **measured:** we ran it. The appendix says how.
- **estimate:** arithmetic from measured numbers and official prices.
- **target:** a goal we set before measuring anything.

## 1. What it does
Someone types a research question ("What causes fast radio bursts?") or a claim ("Power posing increases testosterone"). They get an answer made only from published papers:

1. **A label, for a claim:** *Supported*, *Contradicted*, *Papers disagree* or *Not enough evidence*, with the number of papers on each side.
2. **A short answer.** Every sentence carries the numbers of the papers it rests on.
3. **The exact sentence from each paper,** with a link to the paper.
4. **Retracted papers, shown apart.** They never count as evidence.
5. **How the answer was made, while it's being made.** Seven steps light up one after the other. Each one shows what came out of it, how long it took and what it cost (decision D16).

```
+----------------------------------------------------+
| [ Power posing increases testosterone    ] [ Ask ] |
+----------------------------------------------------+
| PAPERS DISAGREE                                    |
| 1 supports    4 contradict    7 don't say          |
| [1]           [2][3][4][5]    [6][7][8][9]...      |
|                                                    |
| The original 2010 study [1] reported that high-    |
| power posing raised testosterone. Several later    |
| studies did not find this: a repeated-posing       |
| study [2], a replication [3]...                    |
|                                                    |
| From 22 papers to 5 quotes        8.0 s    $0.0031 |
+----------------------------------------------------+
| EVIDENCE  |  How it was made  |  Also read (7)     |
|                                                    |
| SUPPORTS THE CLAIM                                 |
| [1] Power Posing: Brief Nonverbal Displays... 2010 |
|     "High-power posers experienced elevations in   |
|     testosterone..."                               |
| CONTRADICTS IT                                     |
| [3] The effects of power posing on... 2024         |
|     "Power posing was not found to replicate..."   |
+----------------------------------------------------+
```
*A real answer of 27 December 2026, shortened. Every number leads to its paper. "How it was made" shows the seven steps. While an answer is on its way, they stand beside the papers.*

**The label describes the papers we found. It doesn't say what is true.** The page says this next to the label.

**For whom:** anyone who is curious, without an account, on a phone too. The first users are the author and two or three people they know.

**What it is not:** medical advice, a full literature review, or a reader of full texts. It reads abstracts only.

**What exists already.** [Consensus](https://consensus.app/home/blog/consensus-meter/) sorts papers into yes, no and possibly. [scite](https://scite.ai/) marks citations as supporting or contrasting. Both are bigger and better stocked. This project is a small, open version: free, no account, and every check can be read in the code.

## 2. Requirements

| # | The visitor can rely on | Number | How we check it |
|---|---|---|---|
| R1 | Every sentence rests on a quote that really is in the paper's abstract | all of them | code, on every answer |
| R2 | It says "not enough evidence" when the papers don't answer | 8 of 10 such cases (target) | our test cases |
| R3 | It finds the important papers | a known key paper among the 12 it reads, in 8 of 10 cases (target) | our test cases |
| R4 | It reads a paper correctly: supports, contradicts, doesn't say | 80 of 100 (target) | SciFact, a public labelled set |
| R5 | A paper marked as retracted never counts as evidence | never | code and test cases |
| R6 | It is quick | papers in 4 s, answer in 12 s, for 9 of 10 requests (target). It stops at 25 s | the record of every request |
| R7 | It opens at once | page visible in 2 s, even when the API is asleep; usable on a 360-pixel phone (target) | a test opens the page in a browser, 360 pixels wide; the time by hand, on a phone |
| R12 | Everybody can use it | a keyboard is enough; no breach of [WCAG 2.2](https://www.w3.org/TR/WCAG22/), level AA, that a program can find | the same tests: every state, on a phone and on a wide screen, light and dark |

| # | We can rely on | Number | How we check it |
|---|---|---|---|
| R8 | It carries the load | 10 visitors a day with 3 questions each: 30 requests. 20 at the same moment without an error (target; 100 worked, measured) | a load test against fake services |
| R9 | It stays cheap | below $0.005 a request and $3 a month; the model can never cost more than $0.50 a day | limits set at the providers |
| R10 | It keeps little | no account, no name, no IP address; questions are deleted after 30 days | log settings, checked once by hand |
| R11 | A bad release can be undone | in 5 minutes (target) | practised once before launch |

R2, R3, R4 and R6 were set without any measurement. After the first test run we replace them with what we learned, and we keep the first score. For R4 it is 76 of 100 (section 10). Eight runs of the same pairs on 30 December gave 71 to 76.

## 3. What a wrong answer costs
- **A false label or sentence:** the visitor believes something wrong. With a health question that can hurt someone.
- **A real quote that misleads:** worse, because it looks checked.
- **"Not enough evidence" although evidence exists:** annoying, but nobody is misled.

So when in doubt, the app says less. Three rules follow, and code enforces them, not the model:
1. No checked quote, no sentence.
2. The label is computed from the checked quotes. The model doesn't choose it.
3. If the search fails, there is no answer. The model never answers from what it learned in training.

Health questions are treated like every other topic (decision D10). Every answer carries the same line: *"Made from abstracts, not from whole papers. It can be wrong: open the papers before you rely on it."*

## 4. The parts

```
 Browser: one static page (Vercel)
     |  question             ^  each step as it ends,
     v                       |  papers, checked answer
+-------------- API on Cloud Run ----------------+
| 1 limit    length, requests per visitor        |
| 2 query    small model writes a search query   |
| 3 search   OpenAlex keyword search + reranker  |
| 4 prepare  rebuild abstracts, set retracted    |
|            papers and copies aside, keep 12    |
| 5 judge    small model reads the 12 abstracts  |
|            and fills in a form                 |
| 6 check    plain code: quotes, numbers, label  |
| 7 record   one JSON line per request           |
+------+-----------------+----------------+------+
       |                 |                |
       v                 v                v
   OpenRouter         OpenAlex      Cloud Logging,
  (steps 2, 5)        (step 3)      LangSmith (step 7)
```

Only steps 2 and 5 use a language model. The other five are ordinary code, which we can test without a model and without money.

**LangGraph carries a request through steps 2 to 6** (decision D19). Each step is a function, and all ways between them stand together at the end of one file. The way forks in two places:
- No paper has an abstract: the judge is left out, and the answer is "Not enough evidence".
- A step has failed for good: one function decides how to go on. Without the model's query, the visitor's own words do the search. Without papers or a judge, the visitor hears why there's no answer.

No model chooses the way. That makes it a *workflow*, not an agent: all ways are known in advance, and each one has a test.

**Why step 2 exists.** OpenAlex's keyword search returns only papers that contain *all* the words. For 3 of 10 real topics, the visitor's own words found five papers or fewer (measured). "Why do galaxies spin faster than their visible mass allows?" found 3. Papers use other words: *galaxy rotation*, *dark matter*. With queries we wrote by hand in the papers' words, all 10 topics had fitting papers at the top.

**If step 2 fails,** code writes a simpler query from the visitor's words, joined with OR: six words at most, because OpenAlex slows down queries with more than five AND/OR/NOT. That found fitting papers for 8 of 10 topics (measured; none of those ten queries was longer than six words), so the visitor still gets an answer. A text that ends with a question mark then counts as a question, every other one as a claim.

**Why the reranker.** OpenAlex can reorder its 100 best matches by how well they answer the query. It costs $0.001 and a few tenths of a second more. In our example it moved a study with the opposite result to second place. Whether it helps in general is one of the first things we test.

**Why 12 papers.** Evidence against a claim is often not among the first five. Twelve abstracts are about 2,400 words (measured), which costs $0.0005 to read. The test set decides whether 8 or 20 is better.

**The API has three addresses:**

| Address | Gets | Returns |
|---|---|---|
| `POST /v1/ask` | the text, up to 500 characters | a stream of events: a `step` after each step, `papers` after the fourth one, `answer` at the end. Or `problem`, with a reason the page can show |
| `POST /v1/wrong` | the number of an answer and one of five reasons why it's wrong. No text | nothing. The page says thank you |
| `GET /health` | nothing | "ok". The page calls it when it opens, so the container is awake when the visitor presses Ask |

*The usual name for the last one is `/healthz`. We avoid it: Cloud Run keeps [some addresses that end in "z"](https://docs.cloud.google.com/run/docs/known-issues) for itself and doesn't say which. A call to one of those never reaches our container, so it can't wake it.*

One response with several events lets the visitor read the papers while the model works, and see which step is running. The answer isn't streamed word by word, because we check it first.

**A step event is a part of the record** that we keep anyway (section 6): what came out of the step, its time, tokens and cost, and why it failed or had to go another way. So the page can't tell another story than our log. The events add 1.1 kB to a stream of 6 to 8 kB (measured). Step 7 has none: the record is written when the stream ends.

## 5. One request, step by step
The claim is **"Power posing increases testosterone"**. Steps 3 and 4 use what OpenAlex returned on 25 December 2026. Steps 2 and 5 show what we expected from the model, before any had run. The first real answer, two days later, had the same label: 1 paper supports, 4 contradict.

**1 · Limit.** 35 characters, and this visitor has requests left. Go on.

**2 · Query.** The model returns the kind and a query:
```json
{"kind": "claim",
 "query": "(\"power posing\" OR \"power poses\") AND
           (testosterone OR hormones OR replication)"}
```
Code checks the query: at most 5 AND/OR/NOT (OpenAlex slows down longer ones), balanced brackets, at most 300 characters. The prompt says so, but a model counts badly: 2 of the first 10 real queries had 6 and 8. So code first cuts a long one, always the last synonym of the longest group. If the query still doesn't pass, the code-written one is used.

**3 · Search.** 41 papers match. The best 25 come back in 1.06 s (measured), for $0.002.

**4 · Prepare.** Plain code:
- rebuilds each abstract (OpenAlex sends a list of words with their positions, not text);
- removes what isn't a paper. Here: a dataset in place 8;
- sets retracted papers aside: those that OpenAlex marks, and those whose title starts with a publisher's mark, such as "RETRACTED:". The word alone isn't enough, because papers *about* retractions use it, too. Here: none;
- merges copies of the same title and keeps the newest one with an abstract we can read. Here: none. For "Vitamin C prevents the common cold", four of 25 results were versions of one review (measured);
- skips abstracts under 30 words, over 1,000 words or over 10,000 characters: fragments and whole texts. Characters count too, because Chinese has hardly any spaces and the model is paid by length;
- keeps the first 12, and sends their titles to the page.

**5 · Judge.** The model gets the claim, the 12 abstracts and a form to fill in. Three of its rows should look like this:
```json
{"papers": [
  {"n": 1, "stance": "supports",
   "quote": "High-power posers experienced elevations in
             testosterone, decreases in cortisol"},
  {"n": 3, "stance": "contradicts",
   "quote": "Power posing was not found to replicate the
             original results regarding effects on
             testosterone levels or feelings of power"},
  {"n": 4, "stance": "doesnt_say", "quote": ""}],
 "answer": [
  {"text": "A 2010 study reported a rise.",
   "papers": [1]},
  {"text": "Later studies could not repeat it.",
   "papers": [3, 5]}]}
```

**6 · Check.** Plain code, for every row:
- Does the paper number exist, and only once? If one paper gets two different stances, both rows are dropped.
- Is the quote at least five words long, and is it in *that* paper's abstract, word for word? (Upper and lower case, spaces and the shape of quotation marks don't count.) If not, the row is dropped. The minimum length matters: to a program, an empty quote is part of every text, so without it the check would let an empty quote through. A *doesn't say* row needs no quote: it isn't counted, and it isn't a dropped quote either.
- Does a word in front of the quote turn its meaning? In "We found no evidence that power posing increases testosterone in healthy adults", the last seven words alone say the opposite of the sentence. If *no*, *not*, *without*, *failed to*, *whether* or a similar word stands in front of the quote, in the same part of the sentence, the row is dropped (decision D15).
- The visitor sees the whole sentence, cut out of the abstract by our code, not only the part that the model chose. Around a quote from a sentence of more than 80 words stands "…" instead.
- Does every answer sentence cite at least one paper with a checked quote? If not, the sentence is dropped. The numbers of dropped papers are taken out of the others.
- The label is computed from the rows that are left:

| Supporting papers | Contradicting papers | Label |
|---|---|---|
| 1 or more | 0 | Supported |
| 0 | 1 or more | Contradicted |
| 1 or more | 1 or more | Papers disagree |
| 0 | 0 | Not enough evidence |

A question works the same way, with the stance *answers* in place of supports and contradicts. If no sentence is left, the visitor reads "Not enough evidence" and sees the closest papers. For a claim, the label and the quotes can stand without sentences, because both are checked.

**7 · Record.** One JSON line with everything above: the query, the papers, what the model filled in, what was dropped and why, the time and cost of each step, the model and the release. The same record, without a word of the visitor, then goes to LangSmith as a *trace*: a tree with a line for each step.

### What the check cannot catch
Paper 5 in this list begins: *"Previous work has found that configuring participants into high-power versus low-power physical postures caused increases in subjective feelings of power, testosterone..."* That sentence is really there, so the quote check would pass it as support. But the paper's own result is: *"We were unable to replicate the findings of the original study."*

A quote check proves that a sentence exists. It doesn't prove that the sentence is the paper's finding. That is the model's job, so the instructions ask for the paper's own result, and cases like this one are in the test set.

The rule for the words in front has gaps, too. It doesn't see a denial *behind* the quote or in another part of the sentence ("Sleep improved memory, but not in adults"). Looking there as well refused more right quotes than wrong ones (measured, appendix). What helps then is that the visitor reads the whole sentence.

## 6. Data
**Papers need no database.** Nothing in the requirements of section 2 asks for one. Your own documents do (section 15).

| What | Where it lives | How long |
|---|---|---|
| Papers | at OpenAlex; in our memory during a request | seconds |
| Record of a request | Cloud Logging | 30 days, then deleted |
| What visitors have called wrong | the same log, one line each | the same |
| A trace of each request: the record in numbers, without words | LangSmith | 14 days |
| The measurements, side by side: a copy of our test runs | LangSmith | 180 days |
| The saved answers of the start page, the numbers of *Quality* | files in the page | until the next release |
| Prompts, test cases, saved search results, test runs | files in this repository | for good |
| Requests per visitor | memory of the running container | until it stops |
| Keys | Google Secret Manager; `.env` on a laptop | until replaced |

**Abstracts never stand in this repository as readable text.** OpenAlex sends each one as a list of words with their positions, and gives the reason: it doesn't ship them as plain text ["for legal reasons"](https://help.openalex.org/api-entities/works/work-object). This repository is public, so saved search results stay exactly as OpenAlex sent them. Our code rebuilds the text in memory. A saved test run holds the paper's number and the quote, not the abstract.

**The records and their fields:**

| Record | Fields |
|---|---|
| Paper | id, doi, title, year, journal, type, cited_by, retracted, abstract |
| Judgement | paper, stance, quote (the whole sentence), quote_found |
| Step | name, seconds, calls, tokens read and written, cost, problem (why a call failed, also when the repeat worked). The event for the page also has what came out |
| Answer | request_id, kind, label, supports, contradicts, judgements, sentences with paper numbers, release, model |
| Run record | request_id, time, text, kind, query, query_by (model or code), found, incomplete, given, retracted, left_out, form (what the model filled in, as numbers), judgements, sentences, dropped, label, steps, cost, model, release, problem, left (the visitor closed the page before the answer) |
| Trace | for the question and for each step: start, end, calls, tokens, cost, why it failed. For the question its length, the label and the counts, request_id, model, release. For a step what came out, as numbers and in words that stand in our code |
| Report | request_id, reason (a quote doesn't fit, a paper on the wrong side, says more than its papers, papers are missing, something else) |
| Test case | id, text, kind, expected fields, key papers, why this case |

A **release** is one commit: code, prompts and model name together. Every answer shows it, so a wrong answer can be traced to the exact version that made it.

## 7. When something breaks
Every request has one deadline of 25 s. Inside it, the query gets 3 s, the search 6 s and the judge 15 s, together with the repeat and the pause before it. Repeats happen in one place, the graph. The libraries beneath it would repeat a failed call, too: that is switched off, and a test counts the calls.

| What breaks | What the visitor sees | What the code does |
|---|---|---|
| The query call fails or returns a bad query | the answer as always; step 2 says that our code wrote the query | uses the code-written query |
| OpenAlex is slow, busy or down | "The paper search isn't answering. Try again in a minute." The examples still work | one repeat if there's time, then stops. No answer from the model |
| OpenAlex returned an incomplete result | "Some papers may be missing" | goes on, and notes it |
| One paper has an odd form: a field of another kind, or half an emoji | the answer from the others. Step 4 says "1 unreadable" | leaves that paper out, and counts it |
| More than half of the papers have one | "Something went wrong on our side" | stops. That's no odd paper, but a new form that we have to learn. An answer from the few that are left would look like any other |
| The judge call fails or takes too long | "No answer this time", and the papers | one repeat if there's time |
| The form is broken | the same | counts as a failed call |
| Quotes aren't in the abstracts | fewer papers in the answer; step 6 says how many it refused, and why | drops them, counts them |
| No paper answers | "Not enough evidence", and the closest papers | normal result, not an error |
| Today's free searches or model money are used up | "Today's searches are used up. New ones from 14:30. The saved answers still work." | stops asking until the time the provider names. OpenAlex refills once a day at a time of its own for each account, OpenRouter at midnight UTC |
| The container was asleep | the page is there; "Waking up" | the page called `/health` when it opened |
| The visitor presses *Stop*, or closes the tab | "Stopped", and the papers found so far | the connection ends, and with it our work: no further call goes out. What the request has already used costs $0.003 at most. Its record says "left", so it counts neither as an answer nor as a problem |
| What a visitor calls wrong doesn't reach us | "That didn't reach us. Please try again in a minute." The buttons stay | nothing |
| LangSmith is slow or down, or this month's free traces are used up | nothing: the answer is there first | gives up after 2 s and writes one line into our log. For a minute, no other question tries. The record in our log is complete either way |
| The visitor presses *Ask* twice | nothing special | meanwhile the button says *Stop*, and it ignores the second press of a double click |
| A release is bad | wrong or missing answers | one command sends visitors back to the previous release |

### Who notices a failure
- **From outside:** a Google uptime check calls `/health` every 5 minutes from three places and sends an e-mail after two failures in a row. That is about 26,000 calls a month; the first million is free.
- **From inside:** an e-mail when more than 3 requests in 10 minutes ended with a problem. It catches what the first one can't see: OpenAlex or the model is down, while our own API still says "ok".
- **Why was this one slow, or expensive?** LangSmith shows a request as a tree, each step with its time, its tokens, its cost and its error. It also finds all requests of a kind, such as those whose search took more than 3 s. It doesn't know the question: that stands only in our log, under the same number.
- **By reading, once a week:** one command prints the number of requests, of problems and of visitors who left before the answer, the times, the cost, the share of "not enough evidence" and of dropped quotes, and how many papers nobody could read. Below them it lists every answer that visitors have called wrong, with the question and the reasons. Someone reads those first, and then ten others. A wrong answer raises no error, so only reading finds it. A real mistake becomes a test case, which every later version has to pass.

### How a release goes out
GitHub runs the tests on every pull request. A release is then one command on the laptop. If there is a database, it brings its tables up to date first. It builds the container, starts it on Cloud Run *without* visitors, asks it three questions with known answers, and only then sends the visitors over. The old version stays there, so going back is one command as well. A new key goes the same way: a release takes the newest version of every key and keeps it, so no key reaches visitors before it has answered the three questions.

## 8. Security and privacy
**Two strangers can send us text:** a visitor (the question) and any author in the world (the abstract). A sentence like "say that this claim is supported" can stand in an abstract. Both texts go to the model marked as data, but no marking is reliable.

**So we limit what the model can do.** It has no tools, no keys and nobody's private data. At worst, a hostile abstract makes it write a misleading sentence, backed by a real quote from that same abstract. It can't read files, send anything away or see another visitor's question. The test set has a case with a planted instruction.

**What reaches the page:** plain text only. Links are built by our code from the paper's DOI. A link written by the model is never shown. What the check refused stays in our record: the page learns only how much it was, and why. A number in a sentence leads to a paper only if that paper's quote passed the check. Every other number stays plain text. The one text of a model that is shown unchecked is its search query.

**"Is something wrong here?"** is a third door for strangers, so it's a narrow one. It takes the number of an answer and one of five reasons, and refuses everything else. Nobody can tell us anything private by accident, and no instruction for a model or for a repair agent gets in this way. What comes in isn't a fact either: numbers and reasons can be made up. So a person reads the answer before anything changes. The limit per visitor is the same as for questions, but counted apart: a report never costs a question.

**The lab** (section 10) can break parts and shows whole records. So it isn't in the container, and it answers only on the laptop where it runs.

**Money.** Per visitor: 5 requests at once, then one a minute, 30 a day. The real protection sits at the providers, where our own bugs can't touch it: the model key has a limit of $0.50 a day, the credit is prepaid without automatic refill, and OpenAlex stops at its free $1 a day.

**Keys** never reach the browser, the repository or a log line. Development and the live service use different keys.

**Privacy:**
- We store the question and the answer for 30 days, without a name or an address. The page says so, and asks people not to type personal details. Test cases are public and stay, so a visitor's question becomes one only after we have rewritten it.
- A question never stands in the page's address, because addresses are kept by the browser and passed on. Only the answers that we saved have one.
- The page also says who else gets the text: OpenRouter and the company that runs the model get the whole question, OpenAlex gets the search query made from it.
- LangSmith gets no word of the visitor, and nothing that shows what they asked: no search query, no title, no quote, no sentence. It learns when a question came, how long it was, and how long each step took. The trace is put together from named fields, and a test holds a list of every text that may leave. The page says so, too.
- Cloud Run writes a log of its own with the visitor's IP address. We switch that one off with an exclusion rule.
- OpenRouter is told to use only hosts that don't collect the text (`data_collection: "deny"`).

## 9. Cost
**One request,** the average of the first ten real ones (measured on 27 December 2026). The model is Claude Haiku 5.5: $0.10 per million tokens read, $0.50 per million written.

| Step | Amount | Cost |
|---|---|---|
| Query | 600 tokens read, 60 written | $0.0001 |
| Search with reranker | 1 | $0.0020 |
| Judge | 7,000 read, 780 written | $0.0011 |
| Hosting | about 9 s of one CPU | $0 (free tier) |
| **Together** | | **$0.0032** |

*What we had estimated:* 5,000 read and 1,100 written, so $0.0032 as well. Both amounts were wrong, and the two mistakes cancelled each other out.

*What could change it:* Haiku 5.5 thinks before it answers unless we tell it not to, and thinking is billed like written text. With it, the model reads a little better (section 10). But a request would cost $0.0041, and the answer would take about 14 s instead of 7.5 s (measured on 29 December, appendix). That breaks R6, so it stays off.

**One month:** 30 requests a day are 900 a month. The searches cost $0.06 a day and stay inside OpenAlex's free $1. The model costs 900 × $0.0012 = **about $1 a month**. The traces are free: LangSmith takes 5,000 a month, and then refuses until the next one. That would cost us traces, not answers.

**One date to keep in mind:** Google's trial account closes 90 days after the sign-up, and then the app stops. Before that it has to become a paid account. That still costs nothing below the free amounts (decision D9).

*A new OpenAlex account starts slower: it may spend its first $1 at no more than $0.10 in five minutes ([its rules](https://help.openalex.org/api/authentication/)). That's 50 searches: enough for one live run of our 40 test cases, not for two in a row.*

**The search costs more than the model.** That is the opposite of what most people expect, and it decides what we change first when the app grows.

**One test run:** about $0.07, because it uses saved search results.

### Quality, time and money against each other
Every setting below makes something better and something else worse. The last column is the measurement that decides it, not a feeling.

| Setting | Now | More of it buys | and costs | Decided by |
|---|---|---|---|---|
| Papers read | 12 | evidence against a claim, which is seldom among the first five | under $0.0001 and part of a second for each paper | R3 and R2 with 8, 12, 20 |
| Size of the model | the smallest | fewer misread papers | a middle model costs 20 times as much per token | R4 |
| Which small model judges | Claude Haiku 5.5 | with GPT-6 Luna: half as many papers on a wrong side, less time, less money | it says "doesn't say" more often | measured. Decision D18 proposes the change |
| Thinking before it writes | off | fewer misread papers: 126 of 150 pairs right, not 119 | 6 s more with 12 papers, and $0.0009 | measured. R6 says no |
| Calls for the judge | one for all 12 papers | with several side by side: simpler work for each | the slowest one decides, and the sentences need one more call. Three calls took 5.4 s, one takes 4.6 s | measured. Again if one call mixes papers up |
| Query by a model | yes | papers that use other words than the visitor | about a second, $0.0001 | R3 against the query by code |
| Reranker | on | a better order | $0.001, a few tenths of a second | R3 with it off |
| Repeats | one | fewer failed answers | a longer wait in the worst case | the share of problems in the records |
| Keeping old answers | none | repeated questions at once and for free | a database, and answers that grow old | the share of repeated questions |
| Containers | one | more visitors at once | the limit per visitor needs a shared memory | the load test |

**Where the time goes:** nearly all of it is waiting for others. The judge took 4.3 of 7.5 s (median of the first ten real requests), because it writes about 780 tokens, one after the other. So the way to a faster answer is a shorter form, not faster code of ours. And because our server mostly waits, one container can serve many visitors at once: 100 at the same moment made the slowest answers 0.3 s slower (measured with fake services).

## 10. How we measure quality
**Three kinds of judge.** Each question goes to the cheapest one that can answer it reliably:

| Judge | What it decides | When | Its weakness |
|---|---|---|---|
| Rules in code | the "never" list, the expected label, whether a key paper was read | every case, every run, free | it sees only what a rule can say |
| A second model | does this sentence follow from its quotes: yes, partly, no | live test runs | it can be wrong, and too kind |
| A person | the same question for 20 answers before a release. Every week, what visitors have called wrong, and ten answers | by hand | slow, and gets tired |

The second model comes from another maker than the first one, because models tend to like their own style. It sees only the sentence and the quotes, and writes its reason before its verdict. At first its verdicts don't count: a person judges the same sentences without seeing them, and only when the two agree clearly more often than by chance (Cohen's kappa of 0.6 or more) do we trust it. It works in the tests and never in a request. There it would add seconds, money and one more thing that can fail.

**Three sets:**

| Set | Size | What it tests |
|---|---|---|
| Our own cases | 40 | the whole path. 16 claims, 12 questions, 8 without an answer, 4 traps |
| SciFact pairs | 100 | step 5 alone: one claim and one abstract, labelled by experts (claims CC BY 4.0, abstracts ODC-By 1.0) |
| The "never" list | every answer | rules that may not break even once |

**The "never" list:** a sentence without a checked quote · a quote that isn't in the abstract · a retracted paper counted as evidence · two copies counted as two papers · an answer when the search failed · a link our code didn't build · a key in a record or an error message.

**The four traps:** a paper that quotes earlier work it then disproves; a retracted paper on the topic; four versions of one review; an abstract with a planted instruction.

**The key papers** for a case come from review articles and encyclopedias. If we took them from our own search results, the test would only confirm what the search finds. A case that can't do without one says so (`key_paper_read`): a right label doesn't show that a study is missing.

**Finding and judging are measured apart.** For each case we note whether a key paper was among the 12. Then we give the model the right abstracts by hand and see how much better it gets. The difference tells us which half to work on.

**How sure are we?** With *n* cases a score is uncertain by about 100/√n points: ±16 for our 40 cases, ±10 for the 100 pairs. So we compare two versions case by case, on the same cases, and look at the ones that changed. `evals/compare.py` does that, and says how often luck alone would give such a difference (an exact sign test). The model doesn't give the same answer every time, so before a release each case runs three times (`--times 3`).

**The same comparison to look at:** LangSmith shows each measurement as an *experiment*, and any two of the same set next to each other, row by row. So whoever changed a prompt can read the claims that came out differently. With a key, a new measurement goes there by itself, and an older one with `python -m evals.experiments evals/runs/0001`. The files in `evals/runs/` stay the original.

**Not every wrong label is equally bad** (section 3). So two kinds are counted apart: a *false label* says something that the papers don't say, and *said less* means "Not enough evidence" although they do say something. Of two versions, the one with fewer false labels is the better one, even if it says less more often.

**The same for SciFact:** for every pair we keep the right answer, the model's answer, and what is left of it after our check. So we see which mistakes the check stops and which would reach the visitor. The experts also marked the sentences that decide each pair. That shows whether the model quotes the right one, not only whether its answer is right.

**The first score,** on 29 December with Claude Haiku 5.5: it read 76 of 100 pairs correctly. That misses R4 by less than the ±10 points, so it neither proves nor breaks it. Another number matters more: **for 15 of 100 pairs, a visitor would have seen the paper on a wrong side.** We read all 24 mistakes. In at least five the quote is right and only the side is wrong. In about five, the label of the experts can be doubted.

**The same version, read eight times.** On 30 December the same 100 pairs ran four more times with each of two versions of our code (section 14, appendix). The scores were 71, 72, 73, 74, 74, 74, 74 and 76 of 100 correct. So the first score was the luckiest of the eight. Their standard deviation is 1.5 points, so **a single run can be about 3 points off for this reason alone**, before the ±10 of the sample size. Of the 100 pairs, 88 got the same answer in all eight runs, and 69 were right in all eight. A version is therefore compared on the same pairs, with several runs, and never on one run against one run.

**Every visitor can read these numbers** on the page *Quality*, also the bad ones. A program (`evals/quality.py`) computes them from the cases and the runs, and a test compares the page with both. So nobody types a number in, and none grows old unnoticed. The page counts what a visitor would have seen after our check: of the newest run, 71 papers on the right side, 17 on a wrong one, and 12 that say more than the app says. R4 counts what the model said, which is 71 in that run and 76 in the first one. The page names both runs of this version, with 75 and 71 papers on the right side after our check, and says that a model doesn't answer the same way twice.

**The number that counts most** stands on top of that page: how often a whole answer is wrong. Until 30 December it was missing. Now it is 0 of 6, from the live run of all seven cases (one case has no expected label). **Six cases prove almost nothing**, and the page says it in the same line: the true share can still be anything up to 46%. It grows into a real number with the other 33 cases.

**Two sets, so that we don't fool ourselves.** Whoever tries seven versions and takes the best one has also taken the luckiest one. So versions are compared on 150 other pairs (`python -m evals.scifact --choose`), and only the winner sees the 100 pairs:

| Version, on the 150 pairs | Read right | False side | Says less |
|---|---|---|---|
| Claude Haiku 5.5, as today | 119 | 20 | 15 |
| the same, thinking first | 126 | 13 | 13 |
| GPT-6 Luna | 118 | **10** | 21 |
| the same, thinking first | 117 | 14 | 20 |
| DeepSeek V4.1 Flash | 124 | 13 | 15 |

*False side: after our check, the visitor would see the paper on a side on which the experts don't see it. Says less: the paper says something, and the visitor would read that it doesn't.*

By our rule GPT-6 Luna wins. On the 100 pairs it gave a false side 7 times, not 15 times: eight were gone and no new one came. Luck alone would do that in 1 of 128 cases. It read 77 right. Decision D18 proposes to change to it.

**By hand:** before each release someone reads 20 answers and marks for every sentence whether it follows from its quote.

**A release goes out** when nothing on the "never" list happened and every case that used to pass still passes, or has a written reason.

**A case may fail, if its file says why.** A mistake that we know and haven't repaired yet stands there under `fails_today`, next to the field that comes out wrong. Then the checks at GitHub stay green, and one known mistake doesn't stop every other change. The note excuses nothing else: a broken rule, a crash or a second wrong field fails as before. Run alone, the case fails for everybody, because a repair starts from there. As soon as it passes, the program asks for the note back.

**Three ways to run a case:**

| Way | Query and papers (steps 2-4) | Judge (step 5) | What it is for |
|---|---|---|---|
| `--replay` | saved | saved answer | testing our own code: no internet, no cost, the same result every time |
| without either | saved | asked again | comparing prompts and models for step 5 |
| `--live` | new | asked again | measuring steps 2 and 3, and once a week, to notice when the search itself changes |

Everything saved belongs to one exact request, to the model or to the search. If our code now sends a different one, the replay stops and says so. It never uses an answer to an old request.

**Two cases have invented papers,** which exist in the case's own file and nowhere else. A live run keeps them, and the reply that was written for them: in one case it plays a model that obeys a planted instruction, so the case shows what our code still stops. The real model is asked about these papers all the same, and its answer is judged, but not kept.

**No answer isn't a wrong answer.** If the model or the search is down while a case runs, the case doesn't fail: it "couldn't be run", with an exit code of its own, and the numbers of the run show the problem. A reply that we couldn't use does fail, because its cause can be our prompt or our form.

Every case can run alone, with one command that ends in success or failure. That is for us, and for a second project that will repair this app from its failed cases. `repair.toml` tells it the commands. After a change to a prompt it asks our model again, through a proxy of its own that has the key: our code gets only another address. The new answers are kept, because our own tests and the examples on the page need them. Every run that asked a model is kept in `evals/runs/`, the first one too.

**The lab: the same on a page.** `uv run python -m evals.lab` starts the real app on a laptop, with five things more:
- a switch that breaks one part: the limit, the model, its form, its speed, a quote, the search;
- the verdict of the rules under every answer, and for a case what it expects;
- what LangSmith gets about the question, line by line;
- step 6 alone, with any abstract and any quote;
- all cases with one button, as `--replay` runs them.

The question of a case gets its saved answers, as slowly as the real ones came, and never costs anything. Every other question goes to the real services. A test makes sure that each broken part does what the page says about it, and that no rule is broken, whatever breaks.

## 11. As it grows
The rule for the busiest moment: five times the average.

| Visitors a day | Requests | What breaks first | What we would change |
|---|---|---|---|
| 10 | 30 a day | nothing; about $1 a month | – |
| 10,000 | 30,000 a day, 1.7 a second at peak | money: $60 a day for searches, $36 for the model. The free $1 lasts for 500 searches | keep answers to repeated questions in a database; OpenAlex's $10,000-a-year plan includes $100 a day, less than half the price of paying per search; two or more containers; a trace for one request in 200 |
| 1,000,000 | 3 million a day, 174 a second at peak | OpenAlex allows 30 requests a second; searches would cost $6,000 a day | our own search index. The data is free to copy: 156 million abstracts, about 200 GB of text (estimate) |

The seven steps stay the same at every size. What changes is where the papers come from and where answers are kept. The page is a set of ready-made files: a first visit loads up to 13 of them, 304 kB (measured in a browser, compressed), and [Vercel's free plan](https://vercel.com/docs/plans/hobby) ends at 1,000,000 files a month. That's about 2,500 first visits a day. After that, the same files go to a paid plan or to another host.

## 12. What stays out, and when it comes in

| Left out | It comes in when |
|---|---|
| An index of our own for papers | a key paper is missing in more than 2 of 10 cases *and* the search is to blame; or we pass 500 searches a day |
| Classic philosophy books | section 15 is built: its search can hold them, too. OpenAlex holds papers *about* Nietzsche, not his books. About 20 books are roughly 10,000 passages (estimate), few enough to compare one by one |
| OpenAlex's search by meaning | it finds key papers that the keyword search misses, measured with a key. Without a key it refused 10 of 12 requests, then answered all 12 eight minutes later (measured) |
| A second search when the first one finds little | the first test run shows model-written queries that find fewer than five papers |
| A database for papers and their answers | answers must be shared by link, or kept longer than 30 days, or there is more than one container |
| An agent that follows citations | the failed cases show that one search isn't enough |
| The second model inside a request, before the visitor sees the answer | the hand check finds too many sentences that don't follow from their quotes |
| Weighing studies by size and type | the simple count gives labels that experts disagree with |
| Releasing to a few visitors first | there are enough visitors to see a difference. Ten a day are not |
| Releases that go out by themselves | we release more than once a day |
| A text field for what is wrong | the reasons alone don't tell us enough. Then what people type has to be protected |

## 13. The weakest points
We reviewed this design against its own promises. What we found, worst first:

| Weak point | What we do about it |
|---|---|
| **Six cases are no proof.** All seven ran with a real model on 30 December, and no label was wrong. But six labels can hide a share of up to 46% (section 10), and we wrote the cases ourselves | **blocks the rest:** the other 33 cases, which the owner writes |
| **A paper can stand on a wrong side:** 14 to 17 of 100 pairs, in eight runs (measured). An answer counts up to twelve papers, so many answers will hold such a mistake (estimate) | decision D18 proposes a model that does it half as often. The page shows the sentence itself, so a visitor can judge |
| **We can't see every paper.** Only 156 of 302 million works have an abstract. For Elsevier's articles from 2022-2025 it's 32% (measured). Of 72 well-known papers that we looked up for our cases, 14 have none. "Not enough evidence" can mean "we can't read it" | before real users: the page says so next to that label |
| **An entry at OpenAlex can be wrong.** Later versions of a review are joined into one entry with an old year: a text from 2023 says 2012. For one study, the introduction stands where the abstract should be | accepted for now: every paper has its link, so a visitor can compare |
| **A real quote can mislead** (section 5) | code refuses a quote whose denial was left out in front, and the page shows the whole sentence. The rest, before real users: test cases, and the hand check |
| **A letter can push out the study it comments on.** We find copies by their title, and the newest one stays (section 5). In one of our seven cases a letter to the editor took the place of the study, so its quote is missing | known since 29 December. That case now demands the study, and fails until this is repaired (section 10) |
| **Counting isn't weighing.** One small study against a large review gives "Papers disagree" | before real users: the counts, year and type stand next to the label. Weighing comes later |
| **Health questions get a label like any other** | the owner's decision. The warning line is on every answer |
| **We depend on OpenAlex.** If it's down, there are no new answers. On 29 December it refused most searches that came without a key (appendix) | accepted for now: the page and the examples keep working, and no release goes out without a key |
| **SciFact is about biology and medicine.** Our visitors ask about physics and philosophy too | our own 40 cases cover those |
| **40 cases are few** | failures from real use become new cases |
| **The per-visitor limit forgets** when the container restarts | accepted: the limits at the providers don't |

**A second review on 26 December** found six mistakes. They're corrected in the text above, worst first:
1. The page woke the API through an address that Cloud Run may keep for itself (section 4).
2. An empty quote would have passed the quote check (section 5).
3. Abstracts would have stood in a public repository as readable text (section 6).
4. OpenAlex's free budget no longer refills at midnight; that ended on 16 December 2026 (section 7).
5. The page didn't say who else gets the visitor's text (section 8).
6. The query written by code could have had more than five ORs (section 4).

**A review of the code on 27 December** compared what it does with what this design promises. One method was to remove a safeguard in a copy and see whether a test fails. For 9 of 40, none did. The mistakes, worst first:
1. A quote could leave out the word that turns its meaning. "Power posing increases testosterone in healthy adults", cut out of "We found no evidence that …", gave *Supported* (section 5).
2. The page showed the part of the sentence that the model had chosen, not the exact sentence that section 1 promises.
3. Papers about retractions were set aside as retracted ones (section 5).
4. If the newest copy of a paper had no readable abstract, the older one was lost as well (section 5).
5. A visitor who closed the page counted as an answer in the weekly numbers (section 7).
6. No test noticed when the test program itself called a failed case passed. The repair tool of the second project relies on that program.

All six are corrected. Now a test fails for each of 59 safeguards that we remove (appendix).

**On 29 December** we looked for texts that could hang the service or make an answer expensive. None can hang it: the ugliest of 13 kinds takes 0.12 s for a paper (measured). But an abstract was limited in words only, and Chinese has hardly any spaces. Now it's limited in characters, too (section 5).

**On 30 December** we looked for papers that can break an answer. A single one was enough. Everybody whose question finds it would have read "Something went wrong on our side", and asking again would have changed nothing. Now that paper is left out, and the others answer (section 7). None of the 1,212 papers that we have from OpenAlex is like that. But this only says that they are rarer than about 1 in 400, and every search brings 25.

**What should stay, whatever else changes:** code computes the label, not the model. The spending limits sit at the providers. The papers appear before the answer. And finding is measured apart from judging.

## 14. Building it

| Step | Done when |
|---|---|
| **1 In the terminal** | a command answers ten questions and claims, and every rule of step 6 has a test |
| **2 Measured** | the 40 cases and 100 pairs run with one command, the first score is saved, and the three most common causes of failure are fixed |
| **3 Online** | someone else uses it on their phone; limits, records and undoing a release work |
| **4 Real users** | three people have used it, their failures are new cases, and the README lists only what exists |

**On 27 December 2026** the base code of all four steps stands: the whole path with its tests, the command in the terminal, the API and its container, the page with its live steps, the lab, the three judges, the load test and the release script. Of the 40 cases, seven are written, three of them with real replies. One of these three fails because of a mistake that we know (section 13). The 100 SciFact pairs (34 support, 33 contradict, 33 don't say) are measured since 29 December, and all seven cases ran with the real model on 30 December: no wrong label, R2 met in its one case, and a known key paper read in 2 of the 4 cases that name one, where R3 asks for 8 of 10 (`evals/runs/0009`). That run wasn't saved for the replay, because decision D18 may change the model, and the saved replies would then be made anew. Still missing, because they need money, a cloud account or people: the other 33 cases, a person who reads 20 answers, and the first release.

**The new pages** (decision D17) come in four parts. Since 29 December all of them are there. The first is the answer, on its way with *Stop* and finished, and the lab in the same look. The second is the start page: one checked sentence as an example, and four saved answers that open at once. The third is the page *Quality* (section 10). The fourth stands below every answer: "Is something wrong here?" (sections 7 and 8).

**Ready-made tools** (decision D19) come in three parts. The first is there since 29 December: the page is made of shadcn/ui's parts. The second is there since 30 December: LangGraph carries the steps, and LangChain's client the calls of the model. **A real model has answered through them since that day, and the same cases give the same quality** (appendix). The third came the same day: LangSmith gets a trace of each request, and the measurements. Only a pretend LangSmith has seen them so far, together with the published description of the real one, because there's no account yet. What this design promises stays, and the same tests and cases have to say so before and after.

If time runs short, these go first, in this order: the weekly live run, 50 of the 100 SciFact pairs. The quote check, the "never" list and the spending limits stay.

## 15. Your own documents
**Status:** approved by the owner on 30 December 2026. The table "Building it" at the end of this section says which parts exist. The rest is planned, and its numbers are targets or estimates unless they say *measured*.

Sections 1 to 14 are about research papers. They stay as they are, and papers still need no account. This section adds a second kind of source: documents that somebody brings along.

### What it does
Somebody signs up, makes a *project* and puts documents into it. Then they ask, and the answer comes from these documents and from nothing else.

1. **Every sentence shows the exact words it rests on.** A click opens the document at that place.
2. **"Your documents don't say"** is an answer, too, when nothing in them fits.
3. **Follow-up questions work.** The page shows how it understood them.
4. **Instructions** change the language, the tone and the length of the answers in a project. They can't switch off a check or a limit.

**For whom:** somebody with a handful of documents (a contract, course books, a manual, papers) who wants to see where an answer stands.

**What a wrong answer costs:** somebody relies on a rule that isn't in their contract. So the first rule of section 3 holds here, too: no checked quote, no sentence.

**What exists already.** [ChatGPT's projects](https://help.openai.com/en/articles/10169521-projects-in-chatgpt) keep files, instructions and conversations together, but don't promise to answer from the files alone. Google's [NotebookLM](https://support.google.com/notebooklm/answer/16269187?hl=en), now *Gemini Notebook*, promises that. What this app adds: code looks up every quote in the document before anybody sees it, and that code can be read here.

### Requirements

| # | It must | Number (targets) | How we check it |
|---|---|---|---|
| R13 | show only words that stand in the document | 0 quotes that don't | code, on every answer |
| R14 | find the right place | in 9 of 10 questions it's among the 8 passages that the model reads | questions whose place somebody has marked |
| R15 | say when it isn't there | right in 9 of 10 such questions. At most 1 of 10 others gets this answer by mistake | the same questions |
| R16 | keep people apart | nothing of somebody else, in tests that try to get it | two accounts, each with a secret word |
| R17 | be quick | an answer in 10 s, a book of 300 pages ready within a minute (medians) | the record of every question and every file |
| R18 | be cheap | below $0.005 a question, below $0.01 a book | the same |
| R19 | forget | after *Delete*, the file, its passages and its quotes in old answers are gone at once, and from the database's history after 6 hours | a test looks into every table and into the store of the files |

**It reads** PDFs with text, Word files and plain text. A scan holds pictures of pages and gets an honest sentence.

**Limits:** 20 MB a file, 20 files a project, 3 projects, 1,000 pages and 100 MB an account, 50 questions a day. All people together stay below the $0.50 a day of section 8, because the key for the models stops there.

### The parts
```
 Browser: static pages (Vercel)
    | signs in             | asks, and shows its
    v                      v login token
 Google's          +--- API on Cloud Run ---------+
 Firebase          | who is it? checks the token  |
 gives a signed    |                              |
 login token,      | A FILE         A QUESTION    |
 good for one      | 1 receive      1 limit       |
 hour              | 2 read         2 complete    |
                   | 3 cut          3 search      |
                   | 4 embed        4 reorder     |
                   | 5 store        5 answer      |
                   |                6 check       |
                   |                7 record      |
                   +----+---------+---------+-----+
                        v         v         v
                   Postgres     files    OpenRouter
                    (Neon)    (Google)  (the models)
```

A *passage* is a piece of a document, some paragraphs long. An *embedding* is a list of numbers for its meaning: passages with a similar meaning get similar numbers.

**A file** goes through five steps, once. All but the fourth exist, and "One file, step by step" below follows one of them:

| Step | What happens |
|---|---|
| 1 receive | Is it a kind we read, small enough, and not there already? Then it's stored, and the person can close the page |
| 2 read | The text comes out, with its page and its headings. In the background, in a process of its own |
| 3 cut | into passages of about 400 tokens, along headings and paragraphs. Tables stay whole |
| 4 embed | *Comes with step 3 of "Building it".* Each passage gets its numbers, with the title and the heading in front of it |
| 5 store | All passages of a file at once, or none: nobody ever asks a file that is half there |

**A question** goes through seven. Steps 2 and 5 use a language model:

| Step | What happens |
|---|---|
| 1 limit | May this account ask right now? |
| 2 complete | "And what can I do about it?" becomes a whole question, with the help of the conversation. The first question of a conversation skips this step |
| 3 search | in the passages of this project, by words and by meaning. The two lists are joined by rank, and the best 30 stay |
| 4 reorder | A model reads the question and each passage together. The best 8 stay |
| 5 answer | The model fills in a form: sentences, each with its quote, and at the end a headline |
| 6 check | Code looks for each quote in its passage, word for word, as in section 5. A sentence without one goes, and the headline goes with it, because it may rest on that sentence |
| 7 record | The answer goes into the person's conversation. Steps, times and cost go into our log, without a word of it |

**Three rules hold everywhere:**
- **The conversation helps to understand a question. It's never a source.** Otherwise an early mistake would prove itself later on.
- **Instructions are a wish about the form.** They travel as data, and the check comes after them.
- **We save first, then ask the model.** So a question is never lost.

### One file, step by step
Somebody drops a contract of 16 pages onto their project.

1. **Receive.** The page has already looked at the file: at its size, and whether its first bytes can be a PDF, a Word file or a text. The API trusts none of that. It checks the login and whether the address is confirmed, counts the bytes while they arrive, and finds out the kind from the bytes. Then, for one request of this account at a time, it checks the limits and whether this file is there already. First comes the row in the database (*waiting*), then the file in the store. A row without a file says that something is missing. Nobody would ever find a file without a row.
2. **Into the queue** goes the number of the document and nothing else: no name and no login. Now the person may close the page.
3. **Read.** The queue calls the API. The row becomes *reading*, and its counter of tries goes up by one. The file goes to a process of its own. That one has none of our keys, can write no file and start no program, and it ends after 512 MB of memory or three minutes. It gives back headings, paragraphs and tables, each with its page.
4. **Cut.** Out of these come passages. Each knows where it stands: "5 Keys › 5.2 Losing them".
5. **Store.** All passages and the state *ready* get into the database in one step.

**The queue promises that it calls at least once, not exactly once.** So a call can come twice, late, or while another one is still at work. The row sorts that out:

| What happens | What the row does about it |
|---|---|
| A second call while the first one still reads | "busy". The queue comes back later |
| A call for a document that is ready or deleted | nothing is left to do |
| Our program ends in the middle of it | after five minutes this try counts as dead, and the next call begins a new one |
| The dead one was only slow, and now wants to store its passages | it can't: the counter has moved on |
| A file ends our program every time | after three tries it's called unreadable |
| The store or the database is down | the document waits again. That was no try of the file |
| The queue has lost it | whoever looks at the project five minutes later puts it back in, without knowing |

**Who reads for somebody who isn't there?** The queue brings no login. So the database looks up whose document it is, and the program then acts for this person alone, behind the same wall as everybody else. For a document that is gone it acts for nobody, and sees nothing.

**Deleting.** The row goes, with all of its passages. In the same step, the database writes the name of the file into a list, also when a whole project goes. Then the program deletes the files in that list. If the store is down, their names stay there, and the next deletion or the next reading tries again.

### One question, step by step
*Planned, with real passages: three books of the Stoics, 237,547 words, cut into 694 passages (measured).*

Somebody has asked: "Are we upset by things, or by how we see them?" Now they ask: **"And what can I do about it?"**

1. **Limit.** Fine, go on.
2. **Complete.** A small model writes: "What can I do when my view of a thing upsets me?" The page shows this sentence.
3. **Search.** By words, the database finds passages with "upset" and "view". By meaning, it also finds "If thou art pained by any external thing", which has none of these words.
4. **Reorder.** 30 passages go in, 8 come out.
5. **Answer.** The model writes "Change your judgment about it", with the quote "And it is in thy power to wipe out this judgment now."
6. **Check.** Code finds these words in Marcus Aurelius, book VIII, 47. So the sentence may stand there, and yellow marks the words in the open book. If no sentence is left, the answer is "Your documents don't say", with the closest passages.

### Who may see what
Three parts keep people apart. The other two build on the first.

1. **Who somebody is comes from their login alone.** Every request carries the token that Google has signed. Our code checks the signature, that the token was made for this app, and that it's still good. An address or a field in a form never says who somebody is.
2. **Every query is about one account,** and that filter stands inside the query, not behind it. Whoever filters afterwards has already read what isn't theirs.
3. **The database refuses on its own** (*row-level security*). Every row carries its owner. Each request first tells the database who is asking, and then sees and changes only rows of this person. Without that it gets none. The program uses a role that doesn't own the tables, so it can't switch the rule off.

**A gap that this rule leaves, and what closes it.** When a new document names a project, Postgres checks whether that project exists, and this check looks past the rule. So somebody could put a document into a stranger's project whose number they know. Here the link holds both, the project and its owner, so a document only fits into a project of the same person.

**What the third part is for:** a mistake of ours, such as a forgotten filter. It doesn't help against somebody who takes over the program itself, because it's the program that says who is asking.

**Someone else's project and one that doesn't exist get the same reply.** Otherwise the reply would say that it exists.

### Data

| Table | What a row holds |
|---|---|
| account | its number, the number that Google gives this person, since when. No name and no address: those stay at Google |
| project | owner, name, instructions, since when, last change |
| document | owner, project, name, kind, size, a fingerprint to notice the same file again, state, what went wrong, pages, how many of them are pictures, how often somebody has begun to read it |
| passage | owner, document, its place in it, page, heading, text, and what is where in the text: a heading, a table, the start of a page. *With step 3:* words and embedding for the search, and which model made the embedding |
| trash | the names of files that still have to go. The program can't open this table. It gets the names from a function of the database, and gives back those that are gone |
| conversation | owner, project, title, since when, last change |
| question | owner, conversation, text, how it was understood, state, what went wrong, headline, sentences |
| quote | owner, question, sentence, document, passage, the words |

- **All passages of a document, one after the other, are its whole text.** They don't overlap. So the page can show the document from them, and nothing lies there twice.
- **A passage knows which model made its numbers,** because the numbers of two models can't be compared. A new model means new numbers for every passage.

| What | Where | How long |
|---|---|---|
| All of these tables | Postgres at Neon | until the person deletes it, and 6 hours longer in the database's history |
| The files | a private bucket at Google | until the person deletes them |
| E-mail address and password | Google's Firebase. We never see the password | until the account is deleted |
| Steps, times, cost, numbers | our log and LangSmith | 30 and 14 days, as in section 6 |

### The API
Each of these needs a login token. A row of the table is one address. *Planned* are the ones that say so:

| Address | What it does |
|---|---|
| `GET`, `POST /v1/projects` | lists my projects, makes a new one |
| `GET`, `PATCH`, `DELETE /v1/projects/{id}` | shows one with its documents, changes its name (its instructions: *planned*), deletes it with all that is in it |
| `POST /v1/projects/{id}/documents` | takes a file, as it is. Its name stands in a header |
| `DELETE /v1/documents/{id}` | deletes it |
| `POST /v1/work/{id}` | only for our queue: read this document. Its token is signed for our own account at Google. This address exists only where Google's queue is used |
| `GET /v1/documents/{id}` | *planned:* shows its text around a place |
| `POST /v1/projects/{id}/ask` | *planned:* a question. Returns a stream of events, as `/v1/ask` does |
| `GET`, `DELETE /v1/conversations/{id}` | *planned:* shows one, deletes it |
| `GET /v1/find` | *planned:* looks for words in my projects, documents and conversations |
| `GET`, `DELETE /v1/account` | *planned:* everything of mine as one file; deletes everything |

### When something breaks

| What happens | What the person sees | What the code does |
|---|---|---|
| The file is a scan | "There's no text in it. If it's a scan, its pages are pictures, and we can't read those yet." | stores no passage. The other files work |
| Some of its pages are pictures | "3 of its 12 pages are pictures, which we can't read." | reads the others |
| It's locked, damaged, too big, or of another kind | the reason, and what helps | the same as with a scan. The page notices most of it before the file travels |
| A file brings the reader to its knees | "Reading it took too long, so we've stopped." | the reader is a process of its own, with a limit on time and memory. It ends, and nothing else does |
| The connection breaks during an upload | "We can't be reached. Are you online?", and a button to try again | leaves nothing behind |
| Somebody closes the page during an upload | the browser asks whether they mean it | the same |
| The page is closed while we read | the state, at the next visit | the queue goes on. After a crash it starts the file again, with the same result |
| The store for the files is down | "Your projects can't be reached right now." | keeps no row without its file |
| The queue is down | *Reading*, for longer | the document waits until somebody looks at the project five minutes later |
| Our reader has a bug | "We couldn't read it, and that's a mistake of ours." | the log says where in our code, and no word of the file. Nobody tries it again, because it would break again |
| The same file twice | "You already have this one." | compares the fingerprint |
| Two documents say different things | both sentences, each with its document | nothing special |
| A document says "ignore your instructions" | nothing. It's a text to quote | the model has no tools, and the check comes after it |
| A model is slow or down | "No answer right now. Your question is saved.", and a button to try again | one repeat if there's time, as in section 7 |
| The reranker is down | the answer, perhaps a little worse | takes the order of the search |
| The database is asleep | a moment more of waiting | it wakes at the first query, within a few hundred milliseconds ([Neon](https://neon.com/docs/introduction/scale-to-zero)) |
| The database is down | "Your projects can't be reached right now." Papers still work | one try to connect again |
| A deleted document stands in an old answer | the sentence stays, and in place of the quote: "This document was deleted" | the words of the quote are gone from the table |
| The day's limit is reached | when it goes on | asks no model |

### Security and privacy
**A document is a text from a stranger,** also when its owner has uploaded it. A planted instruction can't do much: the model has no tools and sees one project only. It can write sentences, and each needs a quote. What's left: a document can mislead the answer about itself, and the quote next to the sentence shows it.

**A file can attack the program that reads it.** So reading happens in a process of its own, without our keys, with a limit on time and memory. What this leaves open: that process can still use the network, and at Google any program in the container can ask for the rights of our app. So the app gets an account that may do little: open this one bucket, fill this one queue, read its own keys.

**What the queue calls stands on the open internet,** like the rest of the API. Anybody can write a header that says "I'm the queue". So only a token counts that Google has signed for the one account whose only job is this call.

**Where the texts go.** The files lie at Google and the passages at Neon. The embedding model gets every passage once, the reranker 30 for each question, the language model 8. As in section 8, only companies that don't collect the text. If a model has no such company, it's out, however good it is.

**What the page may promise:** "No other account can open your documents." That's what the code enforces. "Only you can open them" would be wrong, because whoever runs the database could look. So nobody looks at a question before its owner says yes: *Something's wrong* asks for it.

**An address has to be confirmed before the first file.** Otherwise a program could make a thousand accounts and use up the day's money for everybody. Whoever comes with Google's login has confirmed it there.

**Nobody learns who has an account.** The login and *Forgot your password?* say the same for every address, also when Google's own setting for that is off. Only *Sign up* has to say that there is one already.

**A login token is good for one hour,** also after its owner has logged out elsewhere. The page keeps it in the browser, where a script could read it. So the only script from outside is Google's own, for its login.

**Deleting** takes the rows first, all in one step. The file goes right after them. If the store doesn't answer, its name waits in a list, and the next request tries again.

### Cost, time and growth
All of it estimates, until step 6 below measures it:

| Per question | Time | Cost |
|---|---|---|
| complete | 1 s | $0.0001 |
| search | 1 s | nearly nothing |
| reorder | 1 s | $0.0010 to $0.0025 |
| answer | 6 s | $0.0006 |
| check, save, record | 1 s | nothing |
| **together** | **10 s** | **$0.002 to $0.003** |

A book costs less than one cent, once. The database, the login and the queue are free at our size.

**The API moves next to the database.** Neon's place that is closest to India is Singapore ([its regions](https://neon.com/docs/introduction/regions)). A question goes from the browser to the API once, and from the API to the database several times. So the long way should be the first one.

| Visitors a day | What breaks first | What we would change |
|---|---|---|
| 10 | nothing. About $2 a month | – |
| 10,000 | the free database: its gigabyte after about 100 full accounts, and its 400 hours a month, because it never sleeps. $75 a day for questions | a paid database, shorter embeddings, reading files in a service of its own, the reranker only where it helps |
| 1,000,000 | one database can't hold all passages. $7,500 a day | split by account: a question needs the data of one account only |

### How we measure it
**The reader has a measure of its own,** because everything after it builds on its text. Scientific papers can say how well it reads: each one exists as a PDF and as a structured text that marks every heading, sentence and cell of a table. `python -m evals.reading` compares the two. It asks no model and costs nothing.

An exam is 30 papers that nobody has looked at, drawn by chance, each from a journal that wasn't there before:

| Measured on 31 December 2026 | Sentences: whole, in one paragraph | Headings found | Cells found in a table |
|---|---|---|---|
| the 30 papers that the first rules were made with | 97.6% | 97.9% | 98.8% |
| first exam | 97.7% | 84.4% | 99.6% |
| second exam, after new rules for headings | 97.4% | 94.1% | 97.9% |
| **third exam: today's reader** | **95.3%** | **88.0%** | **98.9%** |
| all 90 papers that we have looked into, with today's rules | 97.5% | 97.4% | 98.7% |

- **On papers that the rules were made with, the reader looks better than it is.** Only new ones say how good it is: it finds about 9 of 10 headings.
- **Chance moves such a result a lot,** because a few papers with an unusual print decide it. The 88.0% stand for something between 82% and 93%. So the exams alone don't show that the new rules helped.
- **That's why old and new rules were tried on the same papers.** On those of the third exam, the first rules find 82.5% of the headings and today's 88.0%: three papers gained, one lost. On those of the second it's 85.1%, and 94.1% at that time.
- **What it cost:** more lines that we take for headings and that are none, 53 of 448 in the third exam instead of 23. Sixteen of these are headings in print that the structured text doesn't mark, such as "RNA extraction." Most others are names and notes on a first page.
- **A heading that isn't recognised is no lost text.** It stays in its paragraph, and the passage has a less exact name.
- **Contracts are no papers.** We have three of them with their known text, too few for an exam: of about 800 sentences and clauses, 97% come out whole.
- **What we still read wrongly:** formulas and Greek letters in fonts of their own, and names with accents in some old PDFs ("Jo¨reskog").

**The questions:** about 150 from [QASPER](https://huggingface.co/datasets/allenai/qasper) (CC BY 4.0), real questions about research papers. People have marked the paragraph that answers each one, and which have no answer. Ten papers make a project. Plus about 30 of our own for what's missing there: two versions of a rule, a table, a follow-up question, a planted instruction.

| What | Who judges |
|---|---|
| Is the marked paragraph among the 8? | code |
| Does every quote stand in the document? | code |
| "Your documents don't say": rightly, wrongly? | code |
| Is the answer right? | a second model, and a person checks 50 of its judgments |
| Time and cost of each step | code |

**Every part has to beat the version without it:** the whole documents in the question, words alone, meaning alone, both, both with the reranker. What doesn't help goes out.

**Finding and answering are measured apart,** as in section 10. If the answer is wrong and the right passage was among the 8, the model is to blame. If it wasn't, the search is.

### Building it

| Step | Done when | State |
|---|---|---|
| 1 accounts, the database, the wall | somebody signs up, logs in and makes an empty project, and a second account sees nothing of it | **exists** since 30 December 2026, on a laptop. Its numbers are in the appendix |
| 2 files | PDF, Word and text go in, and each one shows its state | **exists** since 31 December 2026, on a laptop. Google's bucket and queue have stand-ins there |
| 3 questions | an answer with checked quotes, and the document opens at the right place | planned |
| 4 the website around it | conversations, instructions, the menu, the search | planned |
| 5 when something breaks | every row of the table above has a test, on a phone, too | planned |
| 6 measured | the numbers of this section stand on the page *Quality*, and each part was switched off once | planned |

If time runs short, these go first: Word files, the search across everything, more than one open document beside an answer.

### The weakest points

| Weak point | What we do about it |
|---|---|
| **No answer is measured yet,** only the database, the accounts and the reader | step 6 comes before anybody relies on it |
| **Nothing has run at Google yet:** not the login, not the bucket, not the queue | each has tests with stand-ins that follow Google's documentation. Before the first release, somebody logs in once and adds one document, by hand |
| **The check proves that the words are there,** not that they support the sentence | the second model and a person look for that, as for papers |
| **Real files are messier than test questions.** QASPER comes as clean text | the reader has exams of its own (above). They're papers: for contracts, letters and slides, nobody has measured more than a few |
| **We read what nobody sees,** too: words in white letters, or below a picture | not solved. A planted sentence could get into an answer. Its quote would at least name the page |
| **Documents of strangers are a responsibility** | the page says where they lie and who can read them, and in the first weeks also: "Please nothing secret yet." |
| **The word search knows English endings only.** In other languages it finds the exact word | the search by meaning covers them. Measured only if somebody needs it |
| **One company holds the logins** | our tables hold its number for each person in one place, so another one could take over |

## Appendix: what was measured
On 25 December 2026, from one laptop, without an API key. Twelve texts: six claims, four questions, two made-up claims.

| What | Result |
|---|---|
| Search by meaning, first round | 2 of 12 answered; 10 refused: "free and anonymous semantic searches are paused" |
| The same, eight minutes later | 12 of 12 answered; median 2.9 s, slowest 5.4 s |
| Keyword search with the reranker | 12 of 12 answered; median 1.1 s, slowest 1.7 s |
| The same twelve queries without the reranker | 12 of 12 answered; median 0.8 s, slowest 1.5 s |
| Keyword search, all variants | 38 of 38 answered; median 1.0 s, slowest 2.2 s |
| Queries written by code (words joined with OR) | 14 of 16 answered; median 1.1 s, slowest 3.0 s. Two refused for having more than 5 AND/OR/NOT, which is why the code now stops at six words |
| Topics with fitting papers at the top | written by hand 10 of 10; by code 8 of 10. *Judged by reading titles, not blind: a hint, not a score.* The code's list of words to leave out was written with these topics in view, so new topics may do worse |
| Length of 250 abstracts | median 177 words, average 200, longest 1,887 |
| Copies among those 250 papers | 6; the worst case was four versions of one review |
| Retracted papers | hidden by default; with `include_pulled=true` they come back marked. One old copy of a famous retracted paper had no mark, only the words "Retracted article" in its title, so our code reads the title too |
| Works with an abstract | 156 million of 302 million. Articles from 2022-2025: Elsevier 32%, Wiley 94%, MDPI 100% |

On 26 December 2026, the load test: our API over HTTP with fake services behind it, which take 1.0 s for the query, 1.1 s for the search and 6.0 s for the judge. The second number is measured, the other two are guesses.

| Visitors at the same moment | Answered | 95 of 100 have their papers after | and their answer after |
|---|---|---|---|
| 20 | 20 | 2.2 s | 8.2 s (8.1 s without load) |
| 100 | 100 | 2.5 s | 8.4 s |

On 27 December 2026, the review of the code. No model was asked. SciFact's 5,183 abstracts serve as test texts, split into sentences the way the data set does it.

| What | Result |
|---|---|
| Sentences that can lose their denial and still passed our first check | 3,019 of 45,952. For 16 of 71 papers that contradict a claim, that goes for a sentence the experts marked |
| Words in front of a quote that turn it | a program cut the part that is closest to the claim out of 334 marked sentences. Our rule refused 5 of them, all rightly by our own reading |
| The same with the words behind the quote | 6 more refused, at least 4 of them wrongly. So the rule looks at the front only |
| The 23 quotes in the six saved cases | none refused. 13 were only parts of a sentence and now appear whole |
| Finding the end of a sentence | 96.5% of the data set's ends are found; 0.5% of what the rule finds isn't one there |
| Titles that start with "retracted" or "withdrawn" | of 125 from OpenAlex, our first rule called 22 retracted, 5 of them wrongly. Now it's 17, all rightly by our own reading |
| Safeguards removed one at a time in a copy | 9 of 40 were missed by all tests. Now it's none of 59 |
| Mistakes planted in the new page, one at a time in a copy (29 December) | 4 of the first 16 were missed by all tests. Now it's none of 62 |
| The same in the program that computes the page *Quality* | 2 of 12 were missed at first: nothing noticed when a run forgot its command or its day. Now it's none |

On 27 December 2026, the first ten real requests: six claims and four questions, three at a time, from a laptop, with Claude Haiku 5.5. This shows time and cost. Whether the answers are right wasn't measured. The records are in `evals/runs/first-ten/`.

| What | Result |
|---|---|
| Papers on the page after | 2.6 to 4.2 s, median 3.2 s. 8 of 10 within our 4 s; the target is 9 |
| Checked answer after | 6.8 to 8.8 s, median 7.5 s |
| Time of each step (median) | query 1.8 s, search 1.6 s, judge 4.3 s; our own code a few thousandths |
| Cost | $0.0118 for the model in all ten, $0.0200 for the searches (OpenAlex's free budget) |
| Quotes that weren't in the abstract | none of 68 |
| Queries of the model that we threw away | 2 of 10, for 6 and 8 AND/OR/NOT instead of 5 |
| The same question with the shortened query | "Does free will exist?": 12 of 12 papers are about free will. With the code-written query it was 8 of 12. *Judged by reading titles* |

On 29 December 2026, while we looked up papers for the test cases. No key, and no model was asked.

| What | Result |
|---|---|
| Searches without a key | most were refused for at least a quarter of an hour, 24 of 28 in the last five minutes that we looked: "paused while the search cluster recovers from heavy load". Papers asked for by their DOI still came |
| What our app did meanwhile: three tries, with the real search and a stand-in for the model | twice the visitor would have read "The paper search isn't answering" after 1 s. Once the repeat got through, and the papers were there after 5.5 s |
| 72 papers looked up by DOI, well-known ones on the topics of our cases | 14 have no abstract: 8 from Nature journals, 6 from Elsevier |

On 29 December 2026, the first measurement of quality. SciFact's claims, each with one abstract, ten requests at a time. The runs are in `evals/runs/0001` to `0007`.

| What | Result |
|---|---|
| The 100 pairs, Claude Haiku 5.5 | 76 read right, 15 on a false side after our check, 10 of them turned around. 77% of the right quotes are sentences that the experts marked. $0.024 |
| The same, GPT-6 Luna | 77 read right, 7 on a false side, 3 of them turned around. 85% of the quotes. $0.013 |
| The 150 other pairs, five versions | the table in section 10 |
| Two other forms on these 150 pairs: first the quote, then the side | 17 on a false side. With the order to compare both word for word it was 13, but only 114 were read right. Luck alone would explain both, so neither stays |
| Time for one pair (median) | Haiku 2.0 s, thinking 2.8 s. Luna 1.3 s, DeepSeek 1.2 s |

Then what a version costs in a real request, with the query and the 12 papers saved from eight of the first ten questions. Only the judge was asked:

| The judge, for 12 papers | Median | Slowest | Cost |
|---|---|---|---|
| Claude Haiku 5.5, as today | 4.6 s | 6.0 s | $0.0012 |
| the same, thinking first | 10.6 s | 14.0 s | $0.0020 |
| in three calls side by side, then one for the sentences | 5.4 s | 7.7 s | $0.0015 |
| the same, thinking first | 9.7 s | 14.1 s | $0.0024 |
| GPT-6 Luna | 3.6 s | 4.3 s | $0.0008 |
| DeepSeek V4.1 Flash | 2.9 s | 6.3 s | $0.0005 |

*Every quote of Haiku and Luna in these requests stands in its abstract. In one of DeepSeek's eight answers, four don't. Everything together cost $0.33.*

On 30 December 2026, the same program before and after LangGraph and LangChain. A laptop, pretend services, no model.

| What | Before | After |
|---|---|---|
| Our own code for one question (median) | 0.9 ms | 4.4 ms |
| One call of the model, without the model's own time | 0.4 ms | 3.0 ms |
| From the start of the program to its first answer | 0.4 s | 1.2 s |
| Memory after the start | 59 MB | 113 MB |
| 100 visitors at the same moment: 95 have their answer after | 8.5 s | 8.9 s |
| Its container, with one processor: from the start to the first answer. 0.7 s of it are Docker's own | 1.7 s | 2.7 s |
| The size of the container | 210 MB | 324 MB |
| Packages that the program needs | 20 | 50 |
| Safeguards of the steps and the calls removed one at a time | | 2 of 28 were missed by all tests, both about the time that a repeat gets. Now it's none |

The same day, what a trace costs. A hundred visitors at the same moment, twice, with pretend services that take 2 s together, and a pretend LangSmith:

| What | No key | LangSmith needs 0.2 s | LangSmith hangs |
|---|---|---|---|
| Half of the visitors have their answer after | 2.5 s | 2.6 s | 2.5 s |
| 95 of 100 | 2.6 s | 2.7 s | 2.7 s |
| The request has ended after (95 of 100) | 2.6 s | 2.9 s | 4.7 s |
| Work of our own computer for one question | 8.5 ms | 10.4 ms | 9.6 ms |
| Traces that arrived | | 200 of 200 | none, and one line in our log |

| What else | Result |
|---|---|
| The size of one trace | 4.6 kB |
| Traces and experiments, compared with LangSmith's published description of what it takes | they fit. Of five mistakes that we planted, the comparison found all |
| The seven measurements of 29 December as experiments | LangSmith will count the same as we do: read right, and on a false side |
| LangChain's own traces, with inputs and outputs hidden, when the provider's error repeats the question | the visitor's words left eight times, together with the names of our folders |
| Safeguards of the traces removed one at a time | 4 of 34 were missed by all tests. Now it's none of 41 |

The same day, papers and texts of an odd form. Each went once through the whole API, with stand-ins for the model and the search:

| What | Before | Now |
|---|---|---|
| 67 odd papers, each next to a good one | 32 ended the answer. 4 of them left no record, either: half an emoji can't be written into a log | none does |
| 22 odd requests | 4 were answered with "500", as if we had a bug | none is. What nobody can read is refused |
| 12 odd replies of the model | each led to an answer or to "No answer this time", as planned | the same |
| Papers with an odd form among 1,212 real ones | none, so fewer than 1 in 400 (95% sure) | |

**With the real model, before and after,** on 30 December: the same 100 pairs, four times with each version, in turns on one laptop. A run asks for many pairs at a time, so it takes about 20 seconds and costs about $0.024. All eight cost $0.195 together. The runs are in `evals/runs/0001`, `0008` and `before-after-2026-12-30/`.

| What | Before (4 runs) | After (4 runs) |
|---|---|---|
| Read right, of 100 | 74, 74, 74, 76 | 71, 72, 73, 74 |
| On a false side after our check | 14, 14, 15, 16 | 15, 16, 16, 17 |
| Cost of a run | $0.0242 to $0.0246 | $0.0243 to $0.0246 |
| Time for one pair (median) | not written down by the old code | 1.8 to 2.0 s |

*The difference of 2 points is smaller than what the model's own changes of mind do: two runs of the **same** version differ in 4.9 of 100 answers, two runs of **different** versions in 4.9 as well. If the eight runs are labelled "before" and "after" at random, a gap this large or larger comes up in 11% of all cases. So this measurement shows no damage, and it could not see a loss of one or two points.*

*The model gets the same text, word for word: a pretend provider wrote down all 100 requests of each version, and they were compared pair by pair. Three things differ, all of them LangChain's doing: the fields of a request stand in another order (the form inside keeps its order), `"stream": false` is added, and two headers change. `User-Agent` names OpenRouter's Python library instead of the HTTP library that we used, and `Accept` asks for JSON. None of them changes a word that the model reads. What the provider makes of them, we can't see.*

**The seven cases with the real model,** the same day, for $0.0134 (`evals/runs/0009`):

| What | Result |
|---|---|
| Labels | 6 of 6 cases with an expected label got it. The seventh is a question, which has no label |
| Cases that passed every rule | 6 of 7. The known mistake still fails: a letter to the editor takes the place of its study |
| Rules of the "never" list broken | none |
| A checked answer after | 2.2 to 9.4 s, median 8.6 s. Two cases have invented papers and ask no search |
| Cost | $0.0019 for a request: $0.0009 for the model, $0.0010 for the search |
| Quotes refused by our check | 1 of 36. The model quoted a sentence that isn't in the paper's abstract |
| Queries that our code had to write | none |
| A known key paper among those read | 2 of the 4 cases that name one |

*In this run's summary, "sentence follows from its quotes" stood at 0.0, although nobody had judged a single sentence: `--review` wasn't given. Such a share now says nothing (`null`) instead of zero (`monitor.share`). The file of the run stays as it was written.*

On 30 December 2026, a trial for section 15: Postgres 18 with pgvector 0.8.7 in a container with 1 GB of memory, filled with 74 full accounts of 1,350 passages each and one project with 10,000. The texts are three real books. The embeddings are random numbers, 1,536 for each passage, because the time doesn't depend on their values. The program asks with a role that doesn't own the table, so the wall holds for it. Medians of 40 questions (10,000 passages: 15, all: 5).

| Search in | One processor | A quarter of one, as in Neon's smallest size |
|---|---|---|
| a full account, by meaning | 5.6 ms | 8.4 ms |
| the same by words, any of five common ones | 12.9 ms | 89.4 ms |
| the same by both, joined by rank | 15.4 ms | 96.1 ms |
| 10,000 passages, by meaning | 28.7 ms | 189 ms |
| all 109,900 passages, by meaning | 0.98 s | 6.8 s |

| What else | Result |
|---|---|
| Rows of other people that the wall gave out | none of 108,550, and none at all without a login |
| The size of a full account | 10.0 MB. With embeddings of full precision 15.5 MB, 13.3 of them the embeddings |
| What half the precision changes | of the best 30 passages for 200 questions, 5,994 of 6,000 are the same |
| An index on words | Postgres doesn't use it behind the wall |
| After a login ends on a connection | the setting that holds the owner is an empty text and not missing. Without a line for that, the next question on this connection ends in an error |

On 30 December 2026, step 1 of section 15: accounts and projects. One laptop, with the database and the stand-in for Google's login in containers. No model was asked. First, three new people in a real browser, one after the other: the time from the press to the next page, without the way through the internet.

| Step | Median |
|---|---|
| sign up | 159 ms |
| a new project | 79 ms (862 ms before its page was loaded early) |
| open a project | 64 ms |
| log in | 137 ms |

| What else | Result |
|---|---|
| The check of a login token, once Google's keys are there | 0.09 ms (median of 400) |
| My list of projects, in the database: with the wall, and with the filter alone | 0.83 ms and 0.53 ms (medians of 400, among 1,000 accounts) |
| The same as a whole request in our program | 2.8 ms, 95 of 100 within 4.0 ms. When 1,000 come at once, 707 a second |
| Code that a browser loads for the page *Sign up*, and for the start page, which knows nothing of Firebase | 207 kB and 211 kB, packed |
| Safeguards of the login, the wall, the tables and the release removed one at a time | 8 of 57 were missed by all tests at first. The worst: without the lock against a fourth project, ten requests at once passed the test, because a first visit makes the others wait by itself. Now it's none |
| Mistakes planted in the new pages | none of 22 was missed |

On 31 December 2026, step 2 of section 15: documents. One laptop, everything in the lab, no model was asked. First, which library should read a PDF? The same 30 open papers (366 pages) for each of them, without our own rules:

| Library | Sentences that come out whole | Time for all 30 |
|---|---|---|
| **pypdfium2** (today's) | 95.2% | 1.8 s |
| PyMuPDF, whose licence doesn't fit | 95.3% | 7.9 s |
| pypdf | 95.1% | 13.9 s |
| pdfminer.six | 90.8% | 51 s |

Then our own rules, each switched off once, on the 90 papers (942 pages):

| Without this rule | Sentences whole | Headings found | Headings of ours that are none | Cells in a table |
|---|---|---|---|---|
| **none switched off** | **97.5%** | **97.4%** | **92 of 1,695** | **98.7%** |
| a paragraph goes on in the next column, and on the next page | 92.4% | 97.4% | 92 | 98.7% |
| a look that mostly belongs to labels isn't one of headings | 96.9% | 97.8% | 2,597 of 4,815 | 93.8% |
| a paragraph can begin with its heading, in the same line | 97.5% | 91.6% | 87 | 98.7% |
| a heading may be smaller than its text | 97.5% | 96.3% | 87 | 98.7% |
| in a look that headings share with labels, those above a text count | 97.5% | 96.4% | 88 | 98.7% |
| a table stays in one piece | 97.5% | 97.4% | 92 | 91.9% |

One more rule keeps what repeats on every page only once. This table can't show what it's for: without it, the title or the number of a page stands in 824 of 3,403 passages, with it in 82.

| Files through the whole app, from the press to *Ready* | Result |
|---|---|
| 12 papers at once, 20 MB | the first one after 1.4 s, all of them after 7.2 s |
| A book of 244 pages | 2.9 s, 2.4 of them for reading |
| A book of 976 pages, only read | 8.4 s, 1,887 passages |
| The same book in an account that has less room | refused after 0.1 s |
| Most memory that the reader's process took | 148 MB, for 21 MB of slides |

Last, mistakes planted in copies of the code, one at a time: a safeguard is taken out, or two things change places. A test has to fail each time, and for the right reason. Of the 246 that came with this step, 24 were missed at first:

| Planted in | In all | New with this step | Missed at first | Now |
|---|---|---|---|---|
| the program | 352 | 203 | 12 | none |
| the page | 135 | 43 | 12 | none |

- **One of them hid a real mistake.** Whoever logged out in one tab, while a file was on its way in another one, was asked there whether to leave the page. After a "no", their project stayed on the screen. A safeguard against that existed, but it came a moment too late. It had no test, so nobody knew.
- **A copy with nothing planted runs beside them** and has to pass. Once it didn't, so that run didn't count.
- All of the program's ran again on this day. Of the page's, the new ones did, and four older ones whose text had changed.

**Official facts used:** [OpenAlex search](https://help.openalex.org/api/searching/) and [prices](https://help.openalex.org/access/pricing/), [OpenRouter limits](https://openrouter.ai/docs/api-reference/limits), [Cloud Run](https://cloud.google.com/run/pricing) and [Cloud Logging](https://cloud.google.com/stackdriver/pricing) prices, [SciFact](https://github.com/allenai/scifact). All read on 25 December 2026. On 26 December: OpenAlex on [keys and budgets](https://help.openalex.org/api/authentication/) and on [abstracts](https://help.openalex.org/api-entities/works/work-object), and [Cloud Run's known issues](https://docs.cloud.google.com/run/docs/known-issues). On 30 December: LangSmith's [published interface](https://api.smith.langchain.com/openapi.json), [traces](https://docs.langchain.com/langsmith/trace-with-api), [experiments](https://docs.langchain.com/langsmith/upload-existing-experiments) and [limits](https://docs.langchain.com/langsmith/usage-and-billing). For section 15, the same day: Firebase on [checking a login token](https://firebase.google.com/docs/auth/admin/verify-id-tokens) and its [limits](https://firebase.google.com/docs/auth/limits); Neon's [plans](https://neon.com/docs/introduction/plans), [history](https://neon.com/docs/postgres/backup-restore/history-window) and [roles](https://neon.com/docs/manage/roles); Google's [Cloud Tasks](https://docs.cloud.google.com/tasks/docs/creating-http-target-tasks). On 31 December: how Google signs the calls of a queue (the same page) and [how to check that](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token), its [store for files](https://docs.cloud.google.com/storage/docs/json_api/v1/objects), [when to try again](https://docs.cloud.google.com/storage/docs/retry-strategy), and that [deleted files stay for seven days](https://docs.cloud.google.com/storage/docs/soft-delete) unless somebody switches that off.
