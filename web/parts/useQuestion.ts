import { useEffect, useRef, useState } from "react";

import { askOwn, grown, type Own } from "../lib/own.ts";

/** One question at a time to the documents of this project, and all that came of it. Only this page knows
 *  it: whoever leaves the project, or loads the page again, begins anew. */
export function useQuestion(project: string) {
  const [asked, setAsked] = useState<Own>();
  const [busy, setBusy] = useState(false);
  const [turn, setTurn] = useState(0); // counts the questions: the same one can be asked twice
  const work = useRef<AbortController>(undefined);

  const stop = () => work.current?.abort();
  useEffect(() => stop, []); // whoever leaves doesn't wait any more

  async function ask(text: string, documents: number) {
    if (work.current) return;
    const mine = new AbortController();
    let now: Own = { text, documents, steps: [] };
    work.current = mine;
    setBusy(true);
    setTurn((turn) => turn + 1);
    setAsked(now);
    for await (const event of askOwn(project, text, mine.signal)) {
      now = grown(now, event);
      setAsked(now);
    }
    work.current = undefined;
    setBusy(false);
  }

  return { asked, busy, turn, ask, stop };
}
