import { cn } from "cn";
import { CircleAlert, CircleCheck, CircleDashed, CircleMinus, CirclePause, CircleUserRound, LoaderCircle } from "lucide-react";
import type { ComponentProps } from "react";

const SIGNS = {
  waiting: { Icon: CircleDashed, look: "text-muted-foreground" },
  running: { Icon: LoaderCircle, look: "text-primary motion-safe:animate-spin" },
  done: { Icon: CircleCheck, look: "text-good" },
  failed: { Icon: CircleAlert, look: "text-destructive" },
  skipped: { Icon: CircleMinus, look: "text-muted-foreground" },
  stopped: { Icon: CirclePause, look: "text-warn" }, // it can go on
  asks: { Icon: CircleUserRound, look: "text-primary" }, // a person's turn
};

/** How far a step is. */
export type TraceState = keyof typeof SIGNS;

/** The state as a sign. For those who listen, it has to stand beside it as a word. */
export function TraceIcon({ state, className }: { state: TraceState; className?: string }) {
  const { Icon, look } = SIGNS[state];
  return <Icon data-slot="trace-icon" aria-hidden="true" className={cn("size-5 shrink-0", look, className)} />;
}

/** The name of a step. While it runs, a light goes over it. */
export function TraceTitle({ state, className, ...props }: ComponentProps<"span"> & { state: TraceState }) {
  return <span data-slot="trace-title" className={cn(state === "running" && "shimmer font-semibold", className)} {...props} />;
}
