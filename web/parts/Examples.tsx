import { cn } from "cn";
import { ArrowRight } from "lucide-react";

import { EXAMPLES } from "../lib/examples.ts";
import { sides, sidesText } from "../lib/papers.ts";
import { card } from "../ui/card.tsx";
import { Patch } from "./Papers.tsx";

/** Answers that we saved. Each one is a link with an address of its own, so it can be shared. */
export function Examples() {
  return (
    <section className="flex flex-col gap-5" aria-labelledby="saved">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 id="saved">Already answered</h2>
        <p className="text-sm text-muted-foreground">We saved these answers, so they open at once.</p>
      </div>
      <ul className="grid grid-cols-[repeat(auto-fit,minmax(min(14.5rem,100%),1fr))] gap-4">
        {EXAMPLES.map((one) => (
          <li key={one.text}>
            <a
              href={`#${one.answer.request_id}`}
              className={cn(
                card(),
                "group h-full gap-2 text-foreground no-underline transition-[border-color,box-shadow] hover:border-primary hover:shadow-lifted",
              )}
            >
              <strong className="mb-auto pb-2 text-lg/6">{one.text}</strong>
              <span className="flex flex-wrap gap-1">
                {sides(one).map(({ side, papers }) => papers.map((n) => <Patch key={n} side={side} className="size-3" />))}
              </span>
              <span className="font-medium">{one.answer.label ?? "A question: no label"}</span>
              <span className="flex items-center justify-between gap-2 text-sm text-muted-foreground">
                {sidesText(one)}
                <ArrowRight
                  aria-hidden="true"
                  className="size-4.5 shrink-0 transition-transform group-hover:translate-x-0.5 group-hover:text-primary"
                />
              </span>
            </a>
          </li>
        ))}
      </ul>
    </section>
  );
}
