import { useState } from "react";

import { Trouble } from "../lib/projects.ts";

export const reasonFor = (error: unknown) => (error instanceof Trouble ? error.reason : "broken");

/** One thing at a time, however often somebody presses. `trouble`: why the last one didn't work, in one
 *  word (lib/texts.ts has the sentence for it). */
export function useAct(why = reasonFor) {
  const [busy, setBusy] = useState(false);
  const [trouble, setTrouble] = useState("");

  async function act(work: () => Promise<unknown>) {
    if (busy) return;
    setBusy(true);
    setTrouble("");
    await work().catch((error) => setTrouble(why(error)));
    setBusy(false);
  }
  return { busy, trouble, act };
}
