import type { Paper, Papers } from "../lib/api.ts";

export function PaperLine({ paper }: { paper: Paper & { n?: number } }) {
  return (
    <>
      {paper.n && <span className="number">[{paper.n}] </span>}
      <a href={paper.link} target="_blank" rel="noreferrer">
        {paper.title}
      </a>
      <span className="note"> {[paper.year, paper.type, paper.journal].filter(Boolean).join(" · ")}</span>
    </>
  );
}

export function PaperList({ papers }: { papers: Papers }) {
  return (
    <>
      {papers.incomplete && <p className="note">The search ran out of time: some papers may be missing.</p>}
      <ol className="papers">
        {papers.papers.map((paper) => (
          <li key={paper.n}>
            <PaperLine paper={paper} />
          </li>
        ))}
      </ol>
      {papers.retracted.length > 0 && (
        <>
          <h3>Retracted, not counted</h3>
          <ol className="papers retracted">
            {papers.retracted.map((paper) => (
              <li key={paper.link}>
                <PaperLine paper={paper} />
              </li>
            ))}
          </ol>
        </>
      )}
    </>
  );
}
