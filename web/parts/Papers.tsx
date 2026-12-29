import { cn } from "cn";
import { ArrowUpRight } from "lucide-react";

import type { Paper, Shown } from "../lib/api.ts";
import { facts, type Group, paperOf, type Side, sideOf } from "../lib/papers.ts";
import { HoverCard, HoverCardContent, HoverCardTrigger } from "../ui/hover-card.tsx";

const SAYS: Record<Side, string> = {
  supports: "which supports it",
  contradicts: "which contradicts it",
  answers: "which answers it",
  rest: "which doesn't count",
};

const STRONG: Record<Side, string> = {
  supports: "bg-supports text-on-supports",
  contradicts: "bg-contradicts text-on-contradicts",
  answers: "bg-foreground text-background",
  rest: "border-input bg-card",
};

// Inside a sentence, where strong colours would be louder than the words
const SOFT: Record<Side, string> = {
  supports: "bg-supports-soft text-supports-text",
  contradicts: "bg-contradicts-soft text-contradicts-text",
  answers: "bg-track",
  rest: "bg-track",
};

const LOOKS = {
  square: { colours: STRONG, look: "grid size-10 rounded-md border border-transparent" },
  source: { colours: SOFT, look: "inline-grid h-6.5 min-w-6.5 rounded-sm px-1.5 text-sm" },
};

/** A paper without its number: only which side it's on. */
export function Patch({ side, className }: { side: Side; className?: string }) {
  return (
    <span
      data-slot="patch"
      data-side={side}
      aria-hidden="true"
      className={cn("size-3.5 shrink-0 rounded-[3px] border border-transparent", STRONG[side], className)}
    />
  );
}

type ToPaper = { n: number; shown: Shown; kind: keyof typeof LOOKS; go: (paper: number) => void };

/** The number of a paper. The pointer shows what it says, and a press leads to it, wherever it stands
 *  on this page. */
export function ToPaper({ n, shown, kind, go }: ToPaper) {
  const side = sideOf(shown, n);
  const { paper, quote } = paperOf(shown, n);
  const { colours, look } = LOOKS[kind];
  return (
    <HoverCard>
      <HoverCardTrigger
        delay={250}
        closeDelay={80}
        href={`#paper-${n}`}
        aria-label={`Paper ${n}, ${SAYS[side]}`}
        data-slot={kind}
        data-side={side}
        className={cn(
          "place-items-center font-semibold text-foreground no-underline hover:inset-ring-2 hover:inset-ring-current",
          look,
          colours[side],
        )}
        onClick={(event) => {
          event.preventDefault(); // it may be folded away, and only `go` can open it
          go(n);
        }}
      >
        {n}
      </HoverCardTrigger>
      {paper && (
        <HoverCardContent>
          <p className="leading-snug font-semibold">{paper.title}</p>
          <p className="mt-1 text-sm text-muted-foreground">{facts(paper)}</p>
          {quote ? (
            <blockquote className="mt-2 line-clamp-6 text-base/7">
              <mark>{quote}</mark>
            </blockquote>
          ) : (
            <p className="mt-2 text-sm text-soft">No checked sentence from this one, so it doesn&apos;t count.</p>
          )}
        </HoverCardContent>
      )}
    </HoverCard>
  );
}

/** One square for each paper, in the colour of its side. */
export function Squares({ groups, shown, go }: { groups: Group[]; shown: Shown; go?: (paper: number) => void }) {
  return (
    <div className="flex flex-wrap gap-x-7 gap-y-4">
      {groups.map(({ side, title, papers }) => (
        <div key={side} role="group" aria-label={title}>
          <strong>{title}</strong>
          <div className="mt-1.5 flex flex-wrap gap-1">
            {papers.map((n) =>
              go ? (
                <ToPaper key={n} n={n} shown={shown} kind="square" go={go} />
              ) : (
                <span
                  key={n}
                  data-slot="square"
                  className={cn(LOOKS.square.look, "place-items-center font-semibold", STRONG[side])}
                >
                  {n}
                </span>
              ),
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

/** Their places, until the papers are there. */
export function EmptySquares() {
  return (
    <div aria-hidden="true">
      <strong>Papers</strong>
      <div className="mt-1.5 flex flex-wrap gap-1">
        {Array.from({ length: 12 }, (_, n) => (
          <span
            key={n}
            className="size-10 rounded-md bg-track motion-safe:animate-pulse"
            style={{ animationDelay: `${n * 90}ms` }}
          />
        ))}
      </div>
    </div>
  );
}

type Item = { paper: Paper & { n?: number }; side?: Side; quote?: string; retracted?: boolean };

/** A paper with its number, its link and, if it has one, the checked sentence. */
export function PaperItem({ paper, side = "rest", quote, retracted }: Item) {
  return (
    <li
      id={paper.n ? `paper-${paper.n}` : undefined}
      tabIndex={-1}
      className="grid grid-cols-[auto_minmax(0,1fr)] items-start gap-x-3 gap-y-2 rounded-xl border bg-card p-4 shadow-soft focus:outline-3 focus:outline-offset-2 focus:outline-primary"
    >
      {paper.n && (
        <span
          className={cn(
            "grid size-6.5 place-items-center rounded-sm border border-transparent text-sm font-semibold",
            STRONG[side],
          )}
        >
          {paper.n}
        </span>
      )}
      <div className="col-start-2">
        <a
          href={paper.link}
          target="_blank"
          rel="noreferrer"
          className={cn(
            "pr-5 leading-snug font-semibold text-foreground decoration-input hover:text-primary",
            retracted && "line-through",
          )}
        >
          {paper.title}
          {/* Outside the line, in the room that the link leaves for it: so it never stands alone on the next one */}
          <ArrowUpRight aria-hidden="true" className="absolute mt-1 ml-0.5 inline size-4 text-muted-foreground" />
          <span className="sr-only"> (opens in a new tab)</span>
        </a>
        <p className="mt-1 text-sm text-muted-foreground">{facts(paper)}</p>
      </div>
      {quote && (
        <blockquote className="col-span-2 sm:col-span-1 sm:col-start-2">
          <mark>{quote}</mark>
        </blockquote>
      )}
    </li>
  );
}
