import { SAMPLE } from "../lib/examples.ts";

/** One paper of a saved answer. It shows what the page can do before anybody has asked. */
export function Sample() {
  const { text, papers, answer } = SAMPLE;
  const row = answer.judgements.find(({ stance }) => stance === "contradicts");
  const paper = papers.papers.find(({ n }) => n === row?.paper);
  if (!row || !paper) return null; // a new saved answer may have no such paper
  return (
    <figure className="sample">
      <p className="small quiet">
        One paper about the claim <strong>{text}</strong>
      </p>
      <p className="heading">
        <strong className="tag">Contradicts it</strong>
        <span className="small quiet">{[paper.year, paper.journal].filter(Boolean).join(" · ")}</span>
      </p>
      <p>
        <strong>{paper.title}</strong>
      </p>
      <blockquote>
        <mark>{row.quote}</mark>
      </blockquote>
      <figcaption className="small quiet">
        Yellow always means: copied word for word from the paper. Our code checks that, not the model.
      </figcaption>
    </figure>
  );
}
