import { useEffect, useState } from "react";

/** Counts the seconds since this moment, on the clock of the browser. */
export function Clock({ from }: { from: number }) {
  const [now, setNow] = useState(from);
  useEffect(() => {
    const timer = setInterval(() => setNow(performance.now()), 100);
    return () => clearInterval(timer);
  }, []);
  return <>{(Math.max(0, now - from) / 1000).toFixed(1)}</>;
}
