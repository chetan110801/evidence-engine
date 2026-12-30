import { cn } from "cn";

import { SAMPLE } from "../lib/examples.ts";
import { Badge } from "../ui/badge.tsx";
import { card } from "../ui/card.tsx";

/** One paper of a saved answer. It shows what the page can do before anybody has asked. */
export function Sample() {
  const { text, papers, answer } = SAMPLE;
  const row = answer.judgements.find(({ stance }) => stance === "contradicts");
  const paper = papers.papers.find(({ n }) => n === row?.paper);
  if (!row || !paper) return null; // a new saved answer may have no such paper
  return (
    <figure className={cn(card(), "gap-3.5 shadow-lifted")}>
      <p className="text-sm text-muted-foreground">
        One paper about the claim{" "}
        <a href={`#${answer.request_id}`} className="font-semibold">
          {text}
        </a>
      </p>
      <p className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <Badge className="bg-contradicts-soft text-contradicts-text">Contradicts it</Badge>
        <span className="text-sm text-muted-foreground">{[paper.year, paper.journal].filter(Boolean).join(" · ")}</span>
      </p>
      <p className="leading-snug font-semibold">{paper.title}</p>
      <blockquote>
        <mark>{row.quote}</mark>
      </blockquote>
      <figcaption className="border-t pt-3.5 text-sm text-muted-foreground">
        Yellow always means: copied word for word from the paper. Our code checks that, not the model.
      </figcaption>
    </figure>
  );
}
