import { useEffect, useRef, useState } from "react";

import { type Doubt, report, type Shown } from "../lib/api.ts";
import { doubts, SAID } from "../lib/texts.ts";
import { Button } from "../ui/button.tsx";

/** Below every answer. A click sends its number and the reason, and nothing that somebody has typed. */
export function Wrong({ shown, answer }: { shown: Shown; answer: string }) {
  const [state, setState] = useState<keyof typeof SAID>("nothing");
  const said = useRef<HTMLParagraphElement>(null);

  useEffect(() => {
    // The pressed button is gone. Without this, a keyboard would start again at the top of the page.
    if (state === "thanks") said.current?.focus();
  }, [state]);

  async function send(reason: Doubt) {
    if (state === "sending") return;
    setState("sending");
    setState((await report(answer, reason)) ? "thanks" : "lost");
  }

  return (
    <section className="flex flex-col gap-4 border-t pt-8" aria-labelledby="wrong">
      <h2 id="wrong">Is something wrong here?</h2>
      {state !== "thanks" && (
        <ul className="flex flex-wrap gap-2">
          {doubts(shown).map(([reason, text]) => (
            <li key={reason}>
              <Button variant="outline" size="wrap" onClick={() => send(reason)}>
                {text}
              </Button>
            </li>
          ))}
        </ul>
      )}
      <p role="status" tabIndex={-1} ref={said} className="max-w-[64ch] text-soft">
        {SAID[state]}
      </p>
    </section>
  );
}
