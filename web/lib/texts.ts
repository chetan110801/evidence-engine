// What the page says in each case. Every reason the API can give has a text here.

import type { Doubt, Problem, Shown } from "./api.ts";
import { type Own, outOfOwn, type Spot } from "./own.ts";
import { count } from "./steps.ts";

export const WARNING =
  "Made from abstracts, not from whole papers. It can be wrong: open the papers before you rely on it.";

/** The largest line of the page: what happens right now, and later the conclusion. */
export function headline(shown: Shown, busy: boolean, awake: boolean): string {
  if (busy) return happening(shown, awake);
  if (shown.problem) return problemText(shown.problem).head;
  if (!shown.answer) return "Stopped";
  const { label, judgements } = shown.answer;
  return label ?? count(judgements.length, "paper answers it", "papers answer it");
}

/** Read from the steps that are done. */
function happening({ steps, papers }: Shown, awake: boolean): string {
  const done = new Set(steps.map((step) => step.name));
  if (done.has("judge")) return "Checking every quote";
  if (papers?.papers.length) return `Reading ${count(papers.papers.length, "paper", "papers")}`;
  if (done.has("query")) return "Searching for papers";
  return awake || done.has("limit") ? "Choosing the search words" : "Waking up";
}

/** The line below the squares: how to read them, or what to do now. */
export function caption(shown: Shown, busy: boolean): string {
  if (busy) {
    return shown.papers
      ? "You can open them already. A square gets its colour when its quote has been checked."
      : "The papers come first, the answer a few seconds later.";
  }
  if (shown.problem) return problemText(shown.problem).more;
  if (!shown.answer) return "Nothing more will come. Ask again whenever you like.";
  if (shown.answer.label === "Not enough evidence") {
    return "The papers we found don't answer this. It can also mean that we can't read the right one: for many papers, only the publisher has the abstract.";
  }
  return shown.answer.label
    ? "One square is one paper. The label counts the papers that we found. It doesn't say what is true."
    : "One square is one paper.";
}

/** What can be wrong with this answer. One without quotes can't have a quote that doesn't fit. */
export function doubts({ papers, answer }: Shown): [Doubt, string][] {
  const quotes = !!answer?.judgements.length;
  const all: [boolean, Doubt, string][] = [
    [quotes, "quote_doesnt_fit", `A quote doesn't fit the ${papers?.kind}`],
    [quotes && papers?.kind === "claim", "wrong_side", "A paper is on the wrong side"],
    [quotes, "says_more", "The answer says more than its papers"],
    [!quotes, "papers_missing", "Papers about it are missing"],
    [true, "something_else", "Something else"],
  ];
  return all.filter(([fits]) => fits).map(([, reason, text]) => [reason, text]);
}

/** What the page says after a click on one of them. */
export const SAID = {
  nothing: "",
  sending: "Sending …",
  thanks:
    "Thank you. A person reads this. If it's a mistake of ours, it becomes a test that every later version has to pass.",
  lost: "That didn't reach us. Please try again in a minute.",
};

export function savedText(by: string): string {
  return by === "hand"
    ? "A sample: the papers and quotes are real, the model's part was written by a person."
    : "A real answer that we saved.";
}

const clock = (until: string | null) =>
  until ? new Date(until).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "later";

export function problemText({ reason, until }: Problem): { head: string; more: string } {
  const time = clock(until);
  switch (reason) {
    case "empty":
      return { head: "Nothing to look for yet", more: "Type a question or a claim first." };
    case "too_long":
      return { head: "That's too long", more: "Please use at most 500 characters." };
    case "slow_down":
      return { head: "Too many questions in a short time", more: `You can ask again from ${time}.` };
    case "search_down":
      return { head: "The paper search isn't answering", more: "Try again in a minute." };
    case "used_up":
      return { head: "Today's searches are used up", more: `New ones from ${time}. The saved answers still work.` };
    case "no_answer":
      return {
        head: "No answer this time",
        more: "We couldn't write one that passes our check. These are the papers that we found.",
      };
    case "offline":
      return { head: "The app can't be reached", more: "Are you online? The saved answers work without it." };
    default:
      return { head: "Something went wrong on our side", more: "We can see it in our log." };
  }
}

/** What went wrong with an account or a project. The words come from Firebase (lib/login.ts) or from our
 *  API (documents/api.py). An empty text: they know it already. */
export function troubleText(reason: string): string {
  switch (reason) {
    case "invalid-credential":
    case "wrong-password":
    case "user-not-found": // the same sentence: nobody learns whether an address has an account here
      return "This address and this password don't fit together.";
    case "email-already-in-use":
      return "There's an account with this address already. Log in instead.";
    case "invalid-email":
      return "This doesn't look like an e-mail address.";
    case "weak-password":
    case "password-does-not-meet-requirements":
      return "Please choose a longer password.";
    case "too-many-requests":
      return "Too many tries. Please wait a few minutes.";
    case "user-disabled":
      return "This account is closed.";
    case "popup-blocked":
      return "Your browser has blocked Google's window. Allow it for this page, then try again.";
    case "account-exists-with-different-credential":
      return "You signed up with a password. Please log in with it.";
    case "popup-closed-by-user":
    case "cancelled-popup-request":
      return "";
    case "log_in":
      return "Please log in again.";
    case "projects_down":
      return "Your projects can't be reached right now. Please try again in a minute.";
    case "too_many_projects":
      return "You have three projects, and there can't be more for now. Delete one first.";
    case "not_there":
      return "There's no such project. It may have been deleted, or it belongs to another account.";
    case "unreadable":
      return "This name can't be used. Please try another one.";
    // Why a file doesn't get in
    case "confirm_first":
      return "Please confirm first that your address is yours. The link stands in the mail that we've sent you.";
    case "too_big":
      return "This file has more than 20 MB, and that's the most we can take.";
    case "wrong_kind":
      return "We can read PDF, Word (.docx) and text files. This is something else.";
    case "not_here":
      return "Your browser can't open it. If it's a folder, open it and add the files in it.";
    case "already_there":
      return "You already have this one.";
    case "too_many_documents":
      return "There can be 20 documents in a project. Delete one first.";
    case "no_room":
      return "All your files together may have 100 MB. Delete one that you don't need any more.";
    // Why nobody can read it
    case "no_text":
      return "There's no text in it. If it's a scan, its pages are pictures, and we can't read those yet.";
    case "locked":
      return "It's locked with a password. Save a copy without one, and add that.";
    case "damaged":
      return "This file is damaged. Can you open it yourself?";
    case "too_many_pages":
      return "All your documents together may have 1,000 pages. With this one, there would be more.";
    case "too_hard":
      return "Reading it took too long, so we've stopped. Save it once more as a PDF, and add that.";
    case "lost":
      return "It broke off on its way to us. Please add it again.";
    case "our_mistake":
      return "We couldn't read it, and that's a mistake of ours. We can see it in our log.";
    case "offline":
    case "network-request-failed":
      return "We can't be reached. Are you online?";
    case "broken":
    default:
      return "Something went wrong on our side. Please try again.";
  }
}

/** Below a document that was read only in part. */
export const picturesText = (pictures: number, pages: number) =>
  pictures === 1
    ? `1 of its ${pages} pages is a picture, which we can't read.`
    : `${pictures} of its ${pages} pages are pictures, which we can't read.`;

// ---------------------------------------------------------------- questions to somebody's own documents

/** Next to the box: what an answer can come from. `all`: with those that are still on their way. */
export function sourceText(ready: number, all: number): string {
  if (!ready) return `You can ask as soon as ${all === 1 ? "it has" : "one of them has"} been read`;
  if (ready < all) return ready === 1 ? "Only from the one that's ready" : `Only from the ${ready} that are ready`;
  return ready === 1 ? "Only from your document" : `Only from your ${ready} documents`;
}

/** The largest line of an answer: what happens right now, and later what the documents say. */
export function ownHeadline(own: Own, busy: boolean): string {
  const { documents, steps, spots, answer, problem } = own;
  if (busy) {
    if (steps.some(({ name }) => name === "answer")) return "Checking every quote";
    if (spots) return `Reading the ${passages(spots.length)}`;
    return documents === 1 ? "Searching your document" : `Searching your ${documents} documents`;
  }
  if (problem) return ownProblemText(problem).head;
  if (!answer) return "Stopped";
  if (answer.sentences.length) {
    return answer.headline ?? `Here is what your ${documents === 1 ? "document says" : "documents say"}.`;
  }
  return documents === 1 ? "Your document doesn't say." : "Your documents don't say.";
}

const passages = (many: number) => (many === 1 ? "passage that fits best" : `${many} passages that fit best`);

/** Below that line, if there's no answer: why not, and what now. */
export function ownMore({ spots, answer, problem }: Own): string {
  if (problem) return ownProblemText(problem).more;
  if (!answer) return "You can ask it again.";
  if (answer.sentences.length) return "";
  const many = spots?.length ?? 0;
  const why = many === 1 ? "The passage that fits best doesn't answer it. " : `None of the ${passages(many)} answers it. `;
  return `${many ? why : ""}So you get no answer, instead of a guess.`;
}

function ownProblemText({ reason, until }: Problem): { head: string; more: string } {
  const wait = "Please try again in a minute.";
  switch (reason) {
    case "slow_down":
      return { head: "Too many questions in a short time", more: `You can ask again from ${clock(until)}.` };
    case "used_up":
      return { head: "Today's answers are used up", more: `New ones from ${clock(until)}.` };
    case "no_answer":
      return { head: "No answer this time", more: `We couldn't make one that passes our check. ${wait}` };
    case "projects_down":
      return { head: "Your documents can't be reached right now", more: wait };
    case "not_there":
      return { head: "This project isn't there any more", more: "Perhaps it was deleted in another window." };
    case "log_in":
      return { head: "Please log in again", more: "Your login has ended." };
    case "offline":
      return { head: "We can't be reached", more: "Are you online?" };
    case "empty":
      return { head: "Nothing to look for yet", more: "Type a question first." };
    case "too_long":
      return { head: "That's too long", more: "Please use at most 500 characters." };
    default:
      return { head: "Something went wrong on our side", more: `We can see it in our log. ${wait}` };
  }
}

/** Where in its document: "3. Rent, page 2". Empty for a text that has neither. */
export const placeText = ({ heading, page }: Pick<Spot, "heading" | "page">) =>
  [heading, page && `page ${page}`].filter(Boolean).join(", ");

/** How an answer was made: the search, the reading, the check. */
export function madeTexts(own: Own): { searched: string; read: string; checked: string } {
  const { sentences = 0, refused = {} } = outOfOwn(own, "check");
  const lost = Object.values(refused).reduce((all, many) => all + many, 0);
  const where = own.documents === 1 ? "document" : `${own.documents} documents`;
  const found = sentences === 1 ? "Found the quote in its document" : "Found every quote in its document";
  const left = count(lost, "sentence that didn't pass is", "sentences that didn't pass are");
  return {
    searched: `Searched your ${where}, by words and by meaning`,
    read: `Read the ${passages(own.spots?.length ?? 0)}`,
    checked: !sentences
      ? own.spots?.length === 1
        ? "It doesn't answer the question"
        : "None of them answers the question"
      : `${found}, word for word${lost ? `. ${left} left out` : ""}`,
  };
}

/** Why a document can't be opened beside an answer. */
export const openText = (reason: string) =>
  reason === "not_there" ? "This document isn't there any more." : troubleText(reason);

/** For whoever listens to the page: "Documents: 1 being read, 2 ready". */
export function newsText(numbers: Record<string, number>): string {
  const some = Object.entries(numbers).filter(([, number]) => number);
  return some.length ? `Documents: ${some.map(([what, number]) => `${number} ${what}`).join(", ")}` : "";
}
