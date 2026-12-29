import { useEffect, useState } from "react";

import type { Shown } from "../lib/api.ts";

/** Counts while a step is running. `plus`: what the steps before it have taken. */
export function Clock({ shown, plus = 0 }: { shown: Shown; plus?: number }) {
  const [now, setNow] = useState(shown.since);
  useEffect(() => {
    const timer = setInterval(() => setNow(performance.now()), 100);
    return () => clearInterval(timer);
  }, []);
  return <>{(plus + Math.max(0, now - shown.since) / 1000).toFixed(1)}</>;
}
