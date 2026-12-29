import { useEffect, useState } from "react";

import type { Shown } from "../lib/api.ts";
import { FASTER } from "../lib/examples.ts";

/** Counts while a step is running. `plus`: what the steps before it have taken. */
export function Clock({ shown, plus = 0 }: { shown: Shown; plus?: number }) {
  const [now, setNow] = useState(shown.since);
  useEffect(() => {
    const timer = setInterval(() => setNow(performance.now()), 100);
    return () => clearInterval(timer);
  }, []);
  const faster = shown.by ? FASTER : 1; // a saved answer is played back faster than it came
  return <>{(plus + (Math.max(0, now - shown.since) / 1000) * faster).toFixed(1)}</>;
}
