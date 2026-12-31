import { cn } from "cn";
import { ArrowRight, Check, FileText } from "lucide-react";
import Link from "next/link";
import { type ReactNode, useEffect, useRef, useState } from "react";

import { carry } from "../lib/carry.ts";
import { type Own, perDocument, type Spot } from "../lib/own.ts";
import { count, dollars, spent } from "../lib/steps.ts";
import { madeTexts, ownHeadline, ownMore, placeText } from "../lib/texts.ts";
import { Button, button } from "../ui/button.tsx";
import { Fold } from "../ui/fold.tsx";
import { Beside, type Place } from "./Beside.tsx";
import { Into } from "./Frame.tsx";

type Props = {
  home: string; // the address of the project
  name: string; // its name
  asked: Own;
  busy: boolean;
  nameOf: (spot: Spot) => string; // of a document, as the project shows it
  reading: boolean; // a document is open, says the address
  onRead: () => void;
  onClose: () => void;
  onAgain: () => void;
  children: ReactNode; // the box for the next question
};

/** One question to somebody's own documents: first what happens, then what they say, each sentence with
 *  the words that it rests on. A press on them opens the document at that place. */
export function Talk({ home, name, asked, busy, nameOf, reading, onRead, onClose, onAgain, children }: Props) {
  const { text, spots, answer, problem } = asked;
  const [open, setOpen] = useState<Place[]>([]); // one for each document, in the order in which they were opened
  const [here, setHere] = useState<string>(); // the one that is seen
  const pressed = useRef<Element>(null); // what opened it. The keyboard goes back there
  const title = useRef<HTMLHeadingElement>(null);
  const more = ownMore(asked);
  const silent = answer?.sentences.length === 0;

  useEffect(() => {
    window.scrollTo(0, 0);
    title.current?.focus({ preventScroll: true });
  }, []);

  function show(place: Place) {
    pressed.current = document.activeElement;
    const known = open.some((one) => one.document === place.document);
    setOpen(known ? open.map((one) => (one.document === place.document ? place : one)) : [...open, place]);
    setHere(place.document);
    if (!reading) onRead();
  }

  function close() {
    setHere(undefined);
    onClose();
  }

  function put(document: string) {
    const others = open.filter((one) => one.document !== document);
    setOpen(others);
    if (!others.length) close();
    else if (here === document) setHere(others[0]!.document);
  }

  const seen = reading ? open.find((one) => one.document === here) : undefined;

  return (
    <>
      <Into place="bar">
        <nav aria-label="Where you are" className="flex items-center gap-2 text-sm text-muted-foreground">
          <Link href={home} className="flex min-h-11 shrink-0 items-center px-2 text-base text-soft no-underline hover:underline">
            {name}
          </Link>
          <span aria-hidden="true" className="max-lg:hidden">
            /
          </span>
          <span className="truncate text-base max-lg:hidden">{text}</span>
        </nav>
      </Into>
      <div data-talk className="mx-auto flex w-full max-w-170 flex-1 flex-col">
        <article aria-busy={busy} className="flex flex-1 flex-col gap-4.5 pb-8">
          <h1
            ref={title}
            tabIndex={-1}
            dir="auto"
            className="text-[1.0625rem] leading-normal font-medium tracking-normal text-wrap text-soft outline-none"
          >
            {text}
          </h1>
          <p role="status" dir="auto" className="text-[clamp(1.5625rem,3vw,1.75rem)]/[1.22] font-semibold tracking-tight text-balance">
            <span className={cn(busy && "shimmer")}>{ownHeadline(asked, busy)}</span>
          </p>
          {busy && spots && <Found spots={spots} nameOf={nameOf} />}
          {!busy && more && <p className="text-soft">{more}</p>}
          {!busy && !answer && problem?.reason !== "not_there" && (
            <Button variant="outline" className="self-start" onClick={onAgain}>
              Ask again
            </Button>
          )}
          {answer?.sentences.map(({ text, proof }, n) => (
            <div key={n} className="flex flex-col gap-2">
              <p dir="auto">{text}</p>
              <button
                type="button"
                data-slot="quote"
                aria-expanded={seen === proof}
                onClick={(event) => event.detail < 2 && show(proof)}
                className="flex flex-col gap-2 rounded-xl border bg-card px-4.5 pt-3.5 pb-3 text-left shadow-soft transition-colors hover:border-primary aria-expanded:border-primary aria-expanded:ring-1 aria-expanded:ring-primary"
              >
                <span dir="auto" className="block w-full font-serif text-[1.0625rem]/[1.72]">
                  <mark>{proof.quote}</mark>
                </span>
                <Source spot={proof} name={nameOf(proof)} />
              </button>
            </div>
          ))}
          {silent && (
            <div className="flex flex-wrap gap-2.5">
              <Link href="/" className={button({ variant: "outline" })} onClick={() => carry(text)}>
                Ask research papers
              </Link>
              <Link href={home} className={button({ variant: "outline" })}>
                Add a document
              </Link>
            </div>
          )}
          {answer && <Made asked={asked} nameOf={nameOf} show={show} />}
        </article>
        <div className="sticky bottom-0 bg-background pb-5 before:pointer-events-none before:absolute before:inset-x-0 before:bottom-full before:h-9 before:bg-linear-to-t before:from-background before:to-transparent">
          {children}
        </div>
      </div>
      {seen && (
        <Beside open={open} here={seen.document} nameOf={nameOf} onTurn={setHere} onPut={put} onClose={close} back={pressed} />
      )}
    </>
  );
}

/** Below a quote: the document, and where in it. */
function Source({ spot, name }: { spot: Spot; name: string }) {
  const where = placeText(spot);
  return (
    <span className="flex w-full items-center justify-between gap-2 text-sm text-muted-foreground">
      <span>
        <strong className="text-soft">{name}</strong>
        {where && `, ${where}`}
      </span>
      <ArrowRight aria-hidden="true" className="size-4.5 shrink-0" />
    </span>
  );
}

/** While the model reads: in which documents the search has found something. */
function Found({ spots, nameOf }: { spots: Spot[]; nameOf: (spot: Spot) => string }) {
  return (
    <ul className="max-w-105">
      {perDocument(spots).map(({ spot, many }) => (
        <li key={spot.document} className="flex min-h-12 items-center gap-3 border-t first:border-t-0">
          <FileText aria-hidden="true" className="size-5 shrink-0 text-muted-foreground" />
          <span className="flex-1">{nameOf(spot)}</span>
          <span className="shrink-0 text-sm text-muted-foreground">{count(many, "passage", "passages")}</span>
        </li>
      ))}
    </ul>
  );
}

type MadeProps = { asked: Own; nameOf: (spot: Spot) => string; show: (spot: Spot) => void };

/** For whoever wants to know why they should believe it. */
function Made({ asked, nameOf, show }: MadeProps) {
  const { searched, read, checked } = madeTexts(asked);
  return (
    <Fold title="How this was made">
      <ol className="flex flex-col gap-2.5 rounded-xl bg-muted px-4.5 py-4">
        <Done>{searched}</Done>
        {asked.spots && (
          <Done>
            {read}
            <ul>
              {asked.spots.map((spot) => (
                <li key={`${spot.document} ${spot.place}`}>
                  <Button variant="link" size="wrap" onClick={(event) => event.detail < 2 && show(spot)}>
                    {[nameOf(spot), placeText(spot)].filter(Boolean).join(", ")}
                  </Button>
                </li>
              ))}
            </ul>
          </Done>
        )}
        {asked.spots && <Done>{checked}</Done>}
        <li className="border-t pt-3 text-sm text-muted-foreground">
          The check proves that the words stand there. Whether they fit the sentence, you can see yourself.
          <span className="mt-1 block tabular-nums">
            {spent(asked, "seconds").toFixed(1)} s of work, {dollars(spent(asked, "cost"))}
          </span>
        </li>
      </ol>
    </Fold>
  );
}

function Done({ children }: { children: ReactNode }) {
  return (
    <li className="grid grid-cols-[auto_minmax(0,1fr)] gap-2.5">
      <Check aria-hidden="true" className="mt-0.75 size-4.5 text-good" />
      <div>{children}</div>
    </li>
  );
}
