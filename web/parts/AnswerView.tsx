import type { Answer, Papers, Stance } from "../lib/api.ts";
import { ANY_LABEL, countsText, LABELS, WARNING } from "../lib/texts.ts";
import { PaperLine, PaperList } from "./PaperList.tsx";

const SIDES: [Stance, string][] = [
  ["supports", "Supports"],
  ["contradicts", "Contradicts"],
  ["answers", "Papers behind this answer"],
];

/** Shows only what passed the check: React writes it as text, so no paper can bring its own HTML. */
export function AnswerView({ papers, answer }: { papers: Papers; answer: Answer }) {
  const used = new Set(answer.judgements.map((j) => j.paper));
  const others = { ...papers, papers: papers.papers.filter((p) => !used.has(p.n)) };
  return (
    <>
      {answer.label && (
        <div className="label">
          <strong>{answer.label}</strong>
          {used.size > 0 && (
            <>
              <span className="sides" aria-hidden="true">
                {answer.supports > 0 && <span className="supports" style={{ flexGrow: answer.supports }} />}
                {answer.contradicts > 0 && <span className="contradicts" style={{ flexGrow: answer.contradicts }} />}
              </span>
              <span>{countsText(answer.supports, answer.contradicts)}</span>
            </>
          )}
          <p className="note">{LABELS[answer.label] ?? ANY_LABEL}</p>
        </div>
      )}

      {answer.sentences.length > 0 && (
        <p className="answer">
          {answer.sentences.map((sentence) => (
            <span key={sentence.text}>
              {sentence.text}{" "}
              {sentence.papers.map((n) => (
                <a key={n} href={`#paper-${n}`} aria-label={`paper ${n}`}>
                  [{n}]
                </a>
              ))}{" "}
            </span>
          ))}
        </p>
      )}
      <p className="warning">{WARNING}</p>

      {SIDES.map(([stance, title]) => {
        const rows = answer.judgements.filter((j) => j.stance === stance);
        if (rows.length === 0) return null;
        return (
          <div key={stance}>
            <h3 className={stance}>{title}</h3>
            <ol className="papers">
              {rows.map((row) => {
                const paper = papers.papers.find((p) => p.n === row.paper);
                return (
                  paper && (
                    <li key={row.paper} id={`paper-${row.paper}`}>
                      <PaperLine paper={paper} />
                      <blockquote>
                        <mark>{row.quote}</mark>
                      </blockquote>
                    </li>
                  )
                );
              })}
            </ol>
          </div>
        );
      })}

      <details>
        <summary>
          {others.papers.length} more {others.papers.length === 1 ? "paper" : "papers"} that we read
        </summary>
        <PaperList papers={others} />
      </details>
    </>
  );
}
