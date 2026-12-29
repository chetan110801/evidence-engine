import type { Paper } from "../lib/api.ts";
import type { Group, Side } from "../lib/papers.ts";

const SAYS: Record<Side, string> = {
  supports: "which supports it",
  contradicts: "which contradicts it",
  answers: "which answers it",
  rest: "which doesn't count",
};

type ToPaper = { n: number; side: Side; look: string; go: (paper: number) => void };

/** The number of a paper. A press leads to it, wherever it stands on this page. */
export function ToPaper({ n, side, look, go }: ToPaper) {
  return (
    <a
      className={`${look} ${side}`}
      href={`#paper-${n}`}
      aria-label={`Paper ${n}, ${SAYS[side]}`}
      onClick={(event) => {
        event.preventDefault(); // it may be folded away, and only `go` can open it
        go(n);
      }}
    >
      {n}
    </a>
  );
}

/** One square for each paper, in the colour of its side. */
export function Squares({ groups, go }: { groups: Group[]; go?: (paper: number) => void }) {
  return (
    <div className="squares">
      {groups.map(({ side, title, papers }) => (
        <div key={side} role="group" aria-label={title}>
          <strong>{title}</strong>
          <div>
            {papers.map((n) =>
              go ? (
                <ToPaper key={n} n={n} side={side} look="square" go={go} />
              ) : (
                <span key={n} className={`square ${side}`}>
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
    <div className="squares" aria-hidden="true">
      <div>
        <strong>Papers</strong>
        <div>
          {Array.from({ length: 12 }, (_, n) => (
            <span key={n} className="square" />
          ))}
        </div>
      </div>
    </div>
  );
}

/** A paper with its number, its link and, if it has one, the checked sentence. */
export function PaperItem({ paper, side, quote }: { paper: Paper & { n?: number }; side?: Side; quote?: string }) {
  return (
    <li className="paper" id={paper.n ? `paper-${paper.n}` : undefined} tabIndex={-1}>
      {paper.n && <span className={`square little ${side ?? "rest"}`}>{paper.n}</span>}
      <div>
        <a href={paper.link} target="_blank" rel="noreferrer">
          {paper.title}
        </a>
        <p className="small quiet">{[paper.year, paper.type, paper.journal].filter(Boolean).join(" · ")}</p>
        {quote && (
          <blockquote>
            <mark>{quote}</mark>
          </blockquote>
        )}
      </div>
    </li>
  );
}
