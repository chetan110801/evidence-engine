# Decisions

The choices that shape the evidence engine, and what would make us change them. The design itself is in [DESIGN.md](DESIGN.md).

**Status:** proposed on 25 December 2026, D3, D5 and D12 made more exact on 26 December, approved by the owner the same day. D10 is the owner's own decision. D14 was added on 26 December, when the owner asked for all three kinds of judge. D15 was added on 27 December, during a review of the code that the owner had asked for, and waits for the owner's yes. D16 was asked for and approved by the owner on 27 December. D17 was proposed on 29 December and approved the same day. D18 was proposed on 29 December, after the first measurement, and waits for the owner's OK. D19 was decided by the owner in the evening of that day, and is built. D20 to D28 were approved by the owner on 30 December, together, as one feature: your own documents.

"Measured" means: we ran it on 25 December 2026 (for D15 and D16 on 27 December); the appendix of DESIGN.md says how. The numbers after "Background" are pages of the author's own study notes, which aren't part of this repository.

---

## D1 · Ask OpenAlex at the moment of the question
**Choice:** every search goes to OpenAlex live. We store no papers, so there is no vector database.

**Alternatives**
- copy a part of OpenAlex into our own PostgreSQL, with keyword and vector search
- pay for a search service and load the papers there

**Reason:** OpenAlex searches 302 million works and answers in about 1.1 s (measured). New papers and retractions arrive there without any work of ours. At 30 questions a day, an index of our own would mean copying, embedding and updating millions of abstracts for no visible benefit.

**Cost:** $0.002 a search. We depend on a service we can't repair, and we can't change how it ranks. When it's overloaded, it refuses searches without a key first (seen on 29 December), so no release goes out without one.

**What would change our mind:** a key paper is missing in more than 2 of 10 test cases *because of the search*. Or we pass 500 searches a day. Or we add texts that OpenAlex doesn't have, such as classic books.

**Since 30 December 2026** the last one is the case, for documents that somebody brings along. They get a search of their own (D20). Papers are still searched live.

*Background: 32, 41*

---

## D2 · A small model writes the search query
**Choice:** the model turns the visitor's sentence into a keyword query. If that fails, code builds a simpler one from the visitor's words.

**Alternatives**
- search with the visitor's own words
- only the query built by code
- OpenAlex's search by meaning

**Reason (measured):** the visitor's own words found five papers or fewer for 3 of 10 topics. Queries written by hand in the papers' words had fitting papers at the top for 10 of 10, queries built by code for 8 of 10. The search by meaning refused 10 of 12 requests, then answered all 12 eight minutes later, so we can't rely on it without a key.

**Cost:** one more model call: $0.0001 and about a second (estimate). One more part that can fail.

**What would change our mind:** on the test set, the model's queries find no more key papers than the ones built by code. Then the call goes.

*Background: 13*

---

## D3 · OpenAlex's reranker is on
**Choice:** OpenAlex reorders its 100 best matches by how well they answer the query, and we take the first 25.

**Alternatives**
- OpenAlex's normal order
- a reranking model of our own

**Reason:** in our example it moved a study with the opposite result to second place, so the visitor sees both sides.

**Cost:** $0.001, which doubles the price of a search, and a few tenths of a second: median 1.1 s instead of 0.8 s for the same twelve queries, each asked once (measured).

**Careful:** its score can't tell us whether there is *enough* evidence. A claim we made up scored 0.07 with one query and 0.79 with another (measured).

**What would change our mind:** without it, just as many key papers are among the 12 we read.

*Background: 13*

---

## D4 · One model call reads all 12 papers, code computes the label
**Choice:** one call fills in one form: a stance and a quote for each paper, and the answer sentences. Code counts the checked rows and derives the label.

**Alternatives**
- one call per paper and one more for the answer: 13 calls
- a small classification model that only says "supports" or "contradicts"
- the model writes the label as well

**Reason:** one call is the simplest thing that can work, and it sees all papers together. A label computed by code is the same for the same counts, and we can test it without a model.

**Cost:** if the form is broken, the whole answer is lost. With 12 texts at once, the model may mix up papers. The quote check catches that, because a quote has to be in *that* paper.

**What would change our mind:** fewer than 80 of the 100 SciFact pairs are right, or more than 1 in 20 quotes belong to another paper. Then we use one call per paper, side by side.

*Background: 07, 14*

---

## D5 · Quotes are checked by code, and dropped when they don't match
**Choice:** a quote must be at least five words long and stand in the abstract word for word. If it doesn't, that row is gone.

**Alternatives**
- trust the model's citation
- ask the model to correct the quote
- let a second model judge it

**Reason:** the comparison is free, takes milliseconds, and no text can talk it into an exception.

**Cost:** a correct finding is lost when the model changes one word. And the check proves that a sentence exists, not that it means what the answer says (DESIGN.md, section 5).

**What would change our mind:** more than 1 in 10 quotes are dropped: then the model gets one more try. Or the hand check finds sentences that don't follow from their quotes: then a second model reads them.

*Background: 14*

---

## D6 · Claude Haiku 5.5 through OpenRouter, for now
**Choice:** one small model for both steps, called through one function of ours.

**Alternatives** (price per million tokens read / written)
- GPT-6 Luna: $0.10 / $0.50, the same price
- DeepSeek V4.1 Flash: $0.02 / $0.10
- Claude Sonnet 5.6: $2 / $10
- a free model: 50 requests a day, and no promise that it answers

**Reason:** it belongs to the cheapest class that supports filling in a fixed form. Through OpenRouter, changing the model is one line, and one prepaid account has a hard daily limit.

**This choice rested on price only.** Since 29 December we know how both small models read: D18 proposes the other one for the judge.

**Cost:** one more company between us and the model. A small model misreads more papers than a large one.

**What would change our mind:** the test set. Another model reads better for the same money, or as well for less.

*Background: 08*

---

## D7 · No database in the first version
**Choice:** records of requests go to the log for 30 days. Test cases and test runs are files in the repository.

**Alternatives**
- PostgreSQL
- a file database such as SQLite inside the container

**Reason:** nothing in the requirements reads an old answer. A file inside the container disappears whenever Cloud Run stops it.

**Cost:** an answer can't be shared by link. A repeated question is paid for again. The limit per visitor starts from zero when the container restarts.

**What would change our mind:** any of these three starts to hurt, or there is more than one container.

**Since 30 December 2026** this decision is about papers only. Documents that somebody brings along need a database (D21).

*Background: 04*

---

## D8 · First the papers, then the checked answer
**Choice:** the page shows the papers as soon as the search is done, and the answer only after the check.

**Alternatives**
- show the answer word by word while the model writes it
- show everything at the end

**Reason:** the visitor has something to read after about 4 s (target). A sentence shown too early can't be taken back when its quote turns out to be missing.

**Cost:** the answer appears all at once, after up to 12 s (target).

**What would change our mind:** visitors leave before the answer arrives.

*Background: 06*

---

## D9 · The page on Vercel, the API on Cloud Run
**Choice:** the page is a set of static files built with Next.js. The API is a container with FastAPI.

**Alternatives**
- one container that serves both
- a ready-made interface kit for Python

**Reason:** the container sleeps when nobody visits. That's why it costs nothing, and why the first visit has to wait for it. Static files are there at once, and the page wakes the API while the visitor types.

**Cost:** two places to release to, and the API must allow calls from the page's address.

**The account has an end** ([Google's page](https://docs.cloud.google.com/free), read on 29 December 2026). The sign-up needs a card or another payment method, with a hold of at most $1. The trial closes after 90 days, and everything on it stops. So it has to become a paid account before that. The free amounts stay the same.

**The page's free plan** is "for your personal or non-commercial use" ([Vercel's terms](https://vercel.com/legal/terms), section 4, read on 29 December 2026). This app is that: nobody pays, and there are no ads. If that changes, the page needs a paid plan or another host.

**If Google doesn't take our card:** the same container on [Render's free plan](https://render.com/docs/free). It has one instance, so the limits per visitor still hold, 512 MB and a tenth of a processor. It sleeps after 15 quiet minutes and needs about a minute to wake up. Our uptime check asks every 5 minutes, so it would stay awake, and the 750 free hours last for a whole month. Not tried yet.

**What would change our mind:** we measure the wake-up, and it takes less than a second. Then one container is simpler.

*Background: 05, 06*

---

## D10 · Health questions are treated like all others
**Decided by the owner on 25 December 2026.**

**Choice:** a claim about a treatment gets the same label and the same general warning as any other claim.

**Alternatives**
- refuse health questions
- show papers and quotes for them, but no label
- count only reviews of many studies for them

**Reason:** the least work for a first version with a handful of known users. Our labelled test set, SciFact, is about biology and medicine, so this is also the field we can measure best.

**Cost:** the highest risk in this design. A wrong label about a treatment can hurt someone who believes it.

**What would change our mind:** one wrong label on a health claim in the hand check, or visitors we don't know. Then health topics show papers and quotes without a label.

*Background: 02*

---

## D11 · Copies count once, retracted papers stand apart
**Choice:** papers with the same title are merged, and the newest one is kept. Retracted papers are shown in a box of their own and never counted.

**Alternatives**
- count every result
- leave OpenAlex's default, which hides retracted papers

**Reason (measured):** for "Vitamin C prevents the common cold", four of 25 results were versions of one review. They would have counted four times. And a visitor who has heard of a retracted study should see that it was withdrawn. Hiding it looks as if we had missed it.

**Cost:** two different papers with the same title become one. OpenAlex's mark is missing on some old copies, so we also read the title, which can fail in other languages.

**What would change our mind:** the test cases show wrong merges.

---

## D12 · Forty cases of our own and 100 from SciFact
**Choice:** our own cases test the whole path. SciFact tests the reading step alone. The search results are saved, so every version gets the same input. They stay in the form OpenAlex sends, a list of words with positions, because OpenAlex doesn't publish abstracts as plain text and this repository is public.

**Alternatives**
- only our own cases
- only a public test set
- a model writes the cases
- wait for real users

**Reason:** our cases cover what visitors ask, also outside medicine. SciFact has labels by experts, which we can't produce ourselves. With saved results, two versions can be compared, and a run costs about $0.07 (estimate).

**Cost:** someone has to choose and check every one of the 40 cases by hand. Forty cases can't show a difference smaller than about 16 points. Saved results grow old, so one run a week is live.

**What would change our mind:** two versions differ, and we can't tell whether it's luck. Then we need more cases, taken from real failures.

*Background: 13, 26*

---

## D13 · One deadline, and repeats only in one place
**Choice:** a request may take 25 s in total. A failed call is repeated once, if there's time left. Since 30 December LangGraph does that (D19). The automatic repeats of all libraries beneath it are off.

**Alternatives**
- leave each library's own timeouts and repeats
- no repeats at all

**Reason:** repeats multiply. If three layers each try three times, one request becomes 27 calls, exactly when the other side is already overloaded. In one place we can count them and stop in time.

**Cost:** we set the limits ourselves, and tests count the calls.

**What would change our mind:** nothing so far. The limits themselves change with the measured times.

*Background: 24*

---

## D14 · Three kinds of judge, each for what it does best
**Choice:** code judges whatever a rule can decide. A second model judges whether a sentence follows from its quotes. A person judges a sample, and with it also the second model.

**Alternatives**
- only rules: free and exact, but blind to a sentence that says more than its quote
- only a model as judge: reads everything, but nobody knows how often it is wrong
- only people: the best judgement, but not for every answer of every version

**Reason:** the three make different mistakes, so each covers what the others can't see. A model that judges without being compared with a person gives a number that looks exact and means nothing. The second model gets one narrow question with three possible answers instead of a mark from 1 to 10, because two judges can agree on the first and hardly ever on the second.

**Cost:** a person has to judge about 50 sentences before the second model counts, and again when it changes. A judged test run costs more than an unjudged one; how much, the first run will show.

**What would change our mind:** the second model doesn't reach a kappa of 0.6 with a person, even with better instructions. Then we drop it and read more ourselves.

*Background: 13, 26*

---

## D15 · The visitor reads the whole sentence, and a quote without its denial doesn't count
**Choice:** our code finds the quote in the abstract and shows the whole sentence around it. If a word in front of the quote, in the same part of the sentence, denies it or leaves it open (*no, not, never, without, failed to, whether* and a few more), that row is gone.

**Alternatives**
- show what the model quoted, as our first version did
- tell the model to quote whole sentences: that changes the prompt, and nothing enforces it
- show the whole sentence, but refuse nothing: the label would still be wrong
- a second model compares each quote with its sentence, in every request: seconds, money, and one more part that can fail

**Reason (measured):** "power posing increases testosterone in healthy adults", cut out of "We found no evidence that …", passed every check and gave the label *Supported*. In 3,019 of 45,952 sentences from SciFact's abstracts, the denial can be cut off like that. The rule costs nothing and takes no time.

**Cost:** a short list of English words that we have to look after. And it isn't complete: a denial behind the quote, or in another part of the sentence, passes. Looking there as well refused more right quotes than wrong ones. What helps then is that the visitor reads the whole sentence.

**What would change our mind:** the hand check finds right quotes among the refused ones, or false labels that the list doesn't see in more than 1 of 20 answers. Then a second model reads the sentences.

*Background: 14, 26*

---

## D16 · Every step is shown live, and a lab breaks them
**Choice:** after each step, the API sends the page what came out of it, its time and its cost, taken from the record we keep anyway. What the check refused reaches a visitor only as a number with a reason. For ourselves there is the lab: the same page on a laptop, where a switch breaks one part and the evals judge every answer.

**Alternatives**
- only a waiting sign: less to build, but nobody sees why the answer can be trusted
- a tracing service such as Langfuse or LangSmith: made for developers, and strong at searching thousands of requests. One more account, one more company that gets the questions, and a visitor sees nothing of it. (Since D19 there is one besides, for ourselves, and it doesn't get the questions)
- a second address for the details, apart from the answer: two sources can tell two stories
- broken parts only in the tests: exact and repeatable, and those stay. But nobody can watch them
- switches in the live service: one mistake, and a visitor finds them

**Reason:** this app promises that an answer can be checked. The steps show how it was made, and they fill a wait of 7.5 s (median, measured). And a safeguard that you have seen at work is easier to trust and to explain than one that only a test knows.

**Cost:** a stream that is 1.1 kB larger, more page to test, and a lab that has to change with the app.

**What would change our mind:** visitors don't open the steps, or the steps confuse them. Then they move into the lab. A tracing service for ourselves comes in with D19.

*Background: 06, 27*

---

## D17 · New pages: the conclusion first, its proof one click away
**Status:** proposed on 29 December 2026, approved by the owner the same day. The ready-made parts that were turned down here come in with D19.

**Choice:** three pages instead of one long one.
- *Ask:* the box, one example of a checked quote, and the saved answers.
- *Answer:* the label and one square for each paper stand on top. While an answer is on its way, the seven steps run next to the papers that are being read. Below it, three tabs: the evidence, the steps, and the papers that don't say anything.
- *Quality:* how often an answer was right, from the results of the evals. Where nothing is measured yet, the page says so.

Below each answer, four buttons ask "Is something wrong here?". A click writes the number of the answer and the reason into the log. The pages consist of about ten small parts of our own, which are made of the ready-made ones of D19. One file holds the colours, letters and sizes.

**Alternatives**
- polish the one page: the least work, but after an answer it stays 2,380 pixels long (measured)
- ready-made parts (shadcn/ui, with AI Elements by Vercel): many parts at once, and other developers know them. But they bring a second system for styles and more packages to update
- a text field for complaints: it says more than four reasons. But people type private things into it, and those have to be protected
- no buttons until strangers visit, as section 12 of the design said until then

**Reason:** a visitor wants to know two things: what do the papers say, and can I trust it? Both belong on the first screen. And a wrong answer raises no error, so only a reader finds it. The buttons turn what readers find into test cases.

**Cost:** the page and its tests in the browser are written anew. Three font files that we serve ourselves, 84 kB (measured). A second address in the API that takes the number of an answer and a reason, with the same limits as a question.

**As it grows:** pages are ready-made files. Vercel's free plan ends at 1,000,000 of them a month. A first visit loads up to 13 (measured), which is enough for about 2,500 visits a day. Then the same files move to a paid plan or to another host. What visitors call wrong is read by a person as long as that's possible. If it's one answer in a hundred (a guess), 10,000 visitors a day send 300 reports: the list begins with the answers that were called wrong most often. 1,000,000 send 30,000: then a second model sorts them, and a person reads a sample.

**Built (29 December):**
- the answer, on its way and finished, and the lab. After an answer, the page is 2,253 pixels long (measured with the saved answer `/#power-posing`, 1,280 pixels wide, with the four buttons)
- the start page. Each saved answer has an address of its own, such as `/#power-posing`, so it can be passed on. *Back* leads from an answer to the start page and not out of the app. Whoever goes back while an answer is on its way also ends the work on it, as *Stop* does
- the page *Quality*. On top stands the number that counts most, and it's missing. Then come the 100 pairs, the comparison with other models, the first ten requests, the test cases with the open mistake first, and what the app can't do
- "Is something wrong here?" below every answer. A question has no sides, so it gets three buttons. An answer without quotes gets two: "Papers about it are missing", because the first three reasons make no sense there, and "Something else". The weekly command lists what was called wrong, with its question

**What would change our mind:** we watch three visitors, and they miss the evidence.

*Background: 06, 27*

---

## D18 · GPT-6 Luna judges the papers
**Status:** proposed on 29 December 2026, waits for the owner's OK. Until then Claude Haiku 5.5 judges.

**Choice:** step 5 uses GPT-6 Luna in place of Claude Haiku 5.5. The query (step 2) stays as it is until the cases can measure it.

**Alternatives** (150 pairs to choose, then 100 others as an exam; DESIGN.md, section 10)
- stay with Haiku 5.5: 15 of 100 papers on a false side
- Haiku 5.5 that thinks first: 13 of 150 on a false side instead of 20, but about 14 s for an answer. R6 allows 12
- DeepSeek V4.1 Flash: the cheapest, and quick. 13 of 150, but in one of eight whole answers four quotes weren't in the abstracts
- a middle model, such as Claude Sonnet 5.6: 20 times the price for each token, which breaks R9. Not measured

**Reason:** our rule was there before the measurement: the version with fewer false sides wins, even if it says less more often. In the exam it was 7 against 15, on all 250 pairs 17 against 35. It's quicker, too: 3.6 s instead of 4.6 s for 12 papers. And it costs a third less.

**Cost:** it says "doesn't say" more often. Of the 167 pairs in which the paper does say something, a visitor would miss 38 instead of 25. The visitor's text then goes to two companies behind OpenRouter instead of one. The saved answers and the page's examples have to be made anew, for about $0.01. And the model that judges our sentences in the evals comes from OpenAI today. It must come from another maker than the judge, so Haiku takes its place.

**As it grows:** at 10,000 visitors a day the judge costs $23 a day instead of $35 (estimate).

**Measured since:** on 30 December, Haiku 5.5 read the same 100 pairs eight times. It put 14 to 17 papers on a false side, never fewer. GPT-6 Luna's 7 comes from one run, so its own spread is unknown, but it would need twice Haiku's spread to reach 14.

**What would change our mind:** the 40 cases show something else. SciFact is about biology and medicine, and each of its pairs has one paper, not twelve.

*Background: 08, 26*

---

## D19 · Ready-made tools carry the steps, our own code keeps the promise
**Status:** decided by the owner on 29 December 2026: every part uses the best tool there is today. Which tool takes which part was settled by a trial the same day. **Built** (30 December): all of it. **Measured** (30 December): the same 100 pairs four times with each version, and all seven cases live. No damage that this measurement could see; what it could not see stands below. **Open:** the first trace at the real LangSmith.

**Choice:**

| Part | Tool |
|---|---|
| The steps: their order, one repeat, what happens after a failure | LangGraph |
| The two calls of the model | LangChain's client for OpenRouter |
| Watching: one trace for each question, with the time and the cost of every step | LangSmith, without the visitor's words |
| Measuring: the cases as a data set, and each version as an experiment next to the others | LangSmith |
| The parts of the page | shadcn/ui with Tailwind CSS, still on Next.js and React |

Our own code stays where the app keeps its promise: the time limits, the two forms that the model fills in, the check of the quotes, the label, the search at OpenAlex, the limits for each visitor, and one record for each request. What a visitor sees of the steps still comes from that record.

**Alternatives**
- our own pipeline, as before: 164 lines and no new package. But whatever it should do next, we have to write
- only LangSmith, on top of our own functions: the traces without the graph. The smallest change, and the way back if the graph doesn't earn its place
- LangGraph's own server, together with LangChain's parts for React: less code between the page and the steps. But both are made for conversations with a history, and here every question stands alone
- Vercel's AI SDK for the stream: made for chats that write word by word. Here an answer is shown only after its check (D8)
- Langfuse in place of LangSmith: open source, and we could run it ourselves. That would be one more server to look after
- for the page, a finished library such as Material UI: more parts at once. But they stay in a package, and whoever wants another look works against it. The parts of shadcn/ui are files in our own repository, so we change them like all our code

**Reason:** LangGraph has ready-made most of what our pipeline did by hand. In a trial with pretend services it did the same in all six cases: all well, the query's model hangs, the search fails once, its budget is used up, the judge is down, the judge hangs. And LangSmith puts an old prompt next to a new one, question by question. With single records we'd have to do that by hand.

**What building it changed.** Four things that the tools can do stayed with us:
- **The time limits.** LangGraph can stop a step that takes too long, but it counts each attempt anew: a judge with a limit of 15 s could take 30. It knows no deadline for the whole request either. So our code sets both, as before, and a repeat starts only if there's time for it.
- **The forms.** LangChain can put a form into the request and check the reply. But it words the request in its own way. Then no saved answer would fit any more, and a comparison before and after would mix two changes. So our code builds the request, LangChain sends it as it is, and our code checks the reply. Fourteen real requests from the cases arrived word for word, with one field more: `"stream": false`.
- **The traces.** LangChain sends them without a line of ours. But even with inputs and outputs hidden, they hold the text of every error, and a provider's error can repeat the question: in a trial the visitor's words left eight times. And they leave from the background, when Cloud Run has already taken the processor away. So our code makes the trace from our own record, out of named fields only, and sends it before the request ends, with one plain request. The visitor has the answer by then. What we give up is what LangChain's traces show by themselves, such as every request word for word. That stands in no trace, on purpose.
- **The experiments.** LangSmith's own program would run our cases itself, and send the name and the e-mail address along that git knows. So our program runs them, as before, and a finished measurement goes up as a whole.

**Cost** (measured on a laptop):
- the graph adds 3 ms to a question, LangChain's client 3 ms to each of the two calls, a trace 2 ms. If LangSmith hangs, the answer comes as quickly as before, and the request ends up to 2 s later
- the program starts in 1.2 s instead of 0.4 s, and holds 113 MB of memory instead of 59. Whoever comes first after a pause waits for that, and a small server in the cloud needs longer than a laptop
- it runs with 50 packages instead of 20, and all of them want updates
- it saved no code of ours. The files concerned have 525 lines and had 438 (without comments). The traces are 116 lines more, the experiments 92
- more code between us and the model, with surprises. Four that we found: with its repeats switched off in the obvious way, the library repeats a failed call for up to an hour. Without a limit of ours, it gives up after 5 s, and the judge often needs longer. It loads 187 modules in the middle of the first visitor's question. And a variable in the shell is enough to send every question to LangSmith. Each one has a test now
- one more company learns when somebody asks, how long the text is, and how long each step takes. No word of the visitor leaves, nor anything made from it. A test holds a list of every text that may, so whoever adds one thinks about it once
- the steps are almost a straight line. So LangGraph brings less here than in a program that waits or goes back
- a first visit to the page loads 58 kB more: 289 instead of 231. 37 of them are the two parts with difficult behaviour, the tabs and the card that shows a quote as soon as the pointer stands on its number

**What the measurement of 30 December says** (the numbers: DESIGN.md, appendix). The same 100 pairs ran four times with the old code and four times with the new one, in turns, for $0.195. Old: 74, 74, 74, 76 right. New: 71, 72, 73, 74. The gap of 2 points is no proof of damage, because two runs of the *same* version already differ in about 5 of 100 answers, and a gap this size comes up by luck in 11% of cases. The three things that LangChain changes in a request are named in the appendix; none of them changes a word that the model reads. All seven cases ran live for $0.0134, with no wrong label and no broken rule.

**What this measurement could not see:** a loss of one or two points, a change that only shows on other kinds of question, and anything that goes wrong under load or after days of running. For the first, 100 pairs are too few; for the second, SciFact is biology and medicine only; for the third, nothing but the real service will tell us. So this is not "LangGraph costs nothing", it is "on our exam, with eight runs, nothing was lost that we could measure".

**As it grows:** LangSmith's free plan holds 5,000 traces a month, each for 14 days. Thirty questions a day are 900. At 30,000 a day we'd send a sample, one in 200. If a flood of questions uses the month up earlier, LangSmith refuses the rest. That costs us traces, and no visitor an answer.

**What would change our mind:** the same cases, before and after: worse answers, or clearly slower ones. Or an update breaks the steps twice in a month. Then our own pipeline comes back: it was one file behind one function, and it still is.

*Background: 17, 26, 27*

---

**D20 to D28 belong to one feature: your own documents** (DESIGN.md, section 15). The owner approved it on 30 December 2026. What they describe is planned until the table "Building it" there says that it's done.

---

## D20 · A search of our own for your documents
**Choice:** we read, cut and store the documents ourselves, search them ourselves, and give the model the 8 passages that fit best.

**Alternatives**
- a finished service, such as the file search of Gemini or OpenAI: there in a day. But when it misses a passage, nobody can say why, and nobody can repair it
- the whole documents in every question: nothing to build, and nothing gets missed. Three books are about 320,000 tokens, so about $0.03 a question instead of $0.002 to $0.003 (estimate), if they fit at all. For one short document it may well be better
- an agent that searches by itself until it has enough: better for questions with several steps, but slower and dearer

**Reason:** finding the right place is what this feature stands or falls with. It has to be ours, so that we can measure and improve each part of it.

**Cost:** the most code of all ways, and a store that holds other people's texts.

**What would change our mind:** the measurement. The whole documents in the question are the version that every other one has to beat.

*Background: 32, 41*

---

## D21 · One Postgres for everything, at Neon
**Choice:** accounts, projects, passages, embeddings and conversations lie in one Postgres database, with the extension *pgvector* for the search by meaning. In production it runs at Neon, on a laptop in a container. **Papers still need no database** (D7), and the app also runs without one.

**Alternatives**
- Supabase: as good, with logins included. But its free plan stops after a week without visitors, and its own mails go only to the team
- Cloud SQL, Google's Postgres: from about $8 a month, and it never sleeps
- a vector database of its own, such as Qdrant or Pinecone: fast with many millions of passages. But then two stores have to agree about who owns what, and about what is deleted

**Reason:** the search by words, the search by meaning and the wall between people stand in one place. A deletion is one step for all tables. Neon is free up to 1 GB and 400 hours a month, and it sleeps when nobody asks.

**Cost:** the first question after a pause waits until it's awake. Its nearest place to India is Singapore, so the API moves there, too. And one more company holds the texts.

**What would change our mind:** the free hours or the gigabyte are used up. Then Neon's paid plan or Cloud SQL, with the same tables.

*Background: 04, 21*

---

## D22 · No index: every passage of a project is compared
**Choice:** Postgres compares the question with every passage of the project, by meaning and by words. The embeddings are stored with half the precision (`halfvec`).

**Alternatives**
- an index for meaning (HNSW): looks at some of the passages only. Quick with many, but it misses a few
- an index for words (GIN): the wall makes it useless here. Postgres may not look at a word of a row before it has checked the owner, so it doesn't use the index at all (tried)

**Reason (measured):** a full account has at most about 1,350 passages. With one processor, both searches together take 15 ms, and nothing is missed. With half the precision, 5,994 of 6,000 results stay the same, and a full account takes 10 MB instead of 15.5.

**Cost:** the time grows with the project: 29 ms for 10,000 passages, about a second for 110,000.

**What would change our mind:** a project with more than 10,000 passages. Our limits don't allow one today.

*Background: 13*

---

## D23 · Google's Firebase knows who you are, the database keeps people apart
**Choice:** people sign up with an e-mail address and a password, or with Google. Firebase checks both, sends the mails and gives the page a signed token. Our API checks the signature itself. After that, two more walls: every query is about one account, and the database refuses rows of anybody else (DESIGN.md, section 15). An account is needed for own documents only.

**Alternatives**
- a login of our own: then we'd store passwords, send mails and learn from our own mistakes
- Clerk or Auth0: fine products, but one more company
- the login of the database's provider (Supabase): ties two choices together
- a user name in place of the address: whoever forgets the password can only get a new one by e-mail, so we need the address in any case
- only our own filters, without the wall in the database: less to set up, and one forgotten filter shows a stranger's contract

**Reason:** free up to 50,000 people a month, and we never see a password. The check of a token is a few lines and asks nobody, once Google's public keys are there.

**Cost:** Google knows who uses this app. A token stays good for up to an hour, also when somebody's account has just been closed. And every table needs its rule: a test looks for one that has none.

**What would change our mind:** people who may not use Google. Our tables hold Firebase's number for each person in one place only, so another provider changes one column.

*Background: 21*

---

## D24 · Passages follow the headings, about 400 tokens each
**Choice:** code cuts along headings and paragraphs. A table stays whole. In front of each passage, the search also reads the title and the heading. Passages don't overlap, and in their order they are the whole text.

**Alternatives**
- fixed lengths: simple, but they cut sentences in two
- passages that overlap: a sentence at an edge has its surroundings. But the same words are found twice and take two of the 8 places
- a model that writes a line of context for each passage: finds more in published tests, and costs a call for each passage. An experiment for later

**Reason:** a passage about one thing gets an embedding for one thing. And because nothing overlaps, the page can show the document from its passages.

**Cost:** a PDF has no headings, only letters that look different. On papers that nobody had looked at, our code finds about 9 of 10 (DESIGN.md, section 15). Where it misses one, no word is lost, but the passage carries the name of the heading before it.

**What would change our mind:** the marked paragraph is missing among the 30 in more than 1 of 10 questions, and other lengths find it.

*Background: 11*

---

## D25 · By words and by meaning, then a reranker
**Choice:** two searches, joined by rank, and a reranker that puts the best 8 of 30 on top.

**Alternatives**
- words alone: finds names, numbers and paragraphs of a law, but no other word for the same thing
- meaning alone: the opposite
- no reranker: a second less, and most of the price of a question

**Reason:** each of the two finds what the other misses. A reranker reads the question and a passage together, which an embedding can't. OpenAlex's own did that for papers (D3).

**Cost:** the reranker is the dearest part: $0.0010 to $0.0025 of $0.002 to $0.003 a question (estimate). It has to earn its place, so it's measured with and without.

**What would change our mind:** without it, the right passage is among the 8 just as often.

*Background: 13*

---

## D26 · A quote for every sentence, or no sentence
**Choice:** the model fills in a form: sentences, each with the number of a passage and a quote from it. Code looks up each quote, as for papers (D5). If a sentence goes, the headline goes, too. If none is left, the answer is "Your documents don't say".

**Alternatives**
- Claude's own citations: exact by design, but only with the models of one company
- free text with numbers behind the sentences: most tools do that. Nobody checks whether the number is right
- ask the model nicely to stay with the documents: in a trial of ours, we took the evidence away, and a model still answered 7 of 14 questions

**Reason:** the promise "only from your documents" is kept by code and not by a request.

**Cost:** a right sentence is lost when the model changes one word of its quote. And a quote can be there without supporting its sentence.

**What would change our mind:** more than 1 in 10 quotes are refused. Then the model gets one more try.

*Background: 14*

---

## D27 · Files are read in the background, in a process of their own
**Choice:** the API stores the file and puts a note into a queue. The queue then calls the API again, which reads the file. In production that's Google's *Cloud Tasks*, on a laptop a task in the same program. PDFs are read by *pypdfium2*, the engine inside Chrome, in a separate process with a limit on time and memory.

**Alternatives**
- reading while the person waits: simpler, but a closed page would end it
- a service of its own for reading: the right thing once many files come at the same time
- *pypdf* and *pdfminer.six*, both free to use: on the same 30 papers 8 and 28 times slower, and neither gets more sentences whole
- *PyMuPDF*: its licence (AGPL) would bind everybody who uses our code
- *Docling*: reads tables better, but brings PyTorch along, a very large package
- a model that looks at each page: reads scans, too, and costs more. That's how scans could come in later

**Reason:** the page can be closed, and a failed try is repeated by the queue. A queue promises to call at least once, so a call may come twice. Each document counts its tries, only the newest one may write, and it writes all passages in one step. So reading a file twice ends as reading it once. A file that is made to break its reader ends one small process.

**Cost:** a file has a state that the page has to ask for. And a PDF knows neither paragraphs nor tables, only where each letter stands. About 600 lines of our own work out the rest, and they need a measure of their own (`evals/reading.py`).

**What would change our mind:** reading takes longer than the queue allows, or it slows down the questions.

*Background: 11*

---

## D28 · Models in one place, and no company that collects the text
**Choice:** Claude Haiku 5.5 completes and answers, as for papers. For the embeddings two candidates are measured on the same questions: OpenAI's *text-embedding-3-small* ($0.02 per million tokens) and Perplexity's *pplx-embed-v1-0.6b* ($0.004, open). A reranker from Cohere or Voyage. Every name stands in the settings, once.

**Alternatives**
- a larger model for the answer: 20 times the price, which breaks R18
- an embedding model in our own container: no text leaves, but the container needs gigabytes of memory

**Reason:** prices and models change every few months, so the test questions decide. One rule stands above quality and price: **a company that collects the text is out.** OpenRouter can enforce it for each request, for embeddings as well ([its documentation](https://openrouter.ai/docs/projects/docs/api_reference/embeddings)). For rerankers we haven't found that yet, so it's checked before the first real document.

**Cost:** a new embedding model means new numbers for every passage. For three books that's less than one cent.

**What would change our mind:** the measurement, once a quarter or when a model goes away.

*Background: 08*
