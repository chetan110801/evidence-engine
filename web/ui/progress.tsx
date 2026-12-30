"use client";

import { Progress as Primitive } from "@base-ui/react/progress";
import { cn } from "cn";

/** How much of something is done, from 0 to 1. Only where that is known: `label` says of what. */
export function Progress({ share, label, className }: { share: number; label: string; className?: string }) {
  return (
    <Primitive.Root value={Math.round(share * 100)} aria-label={label} data-slot="progress" className={className}>
      <Primitive.Track className={cn("h-1.5 overflow-hidden rounded-full bg-track")}>
        <Primitive.Indicator className="h-full rounded-full bg-primary transition-[width] motion-reduce:transition-none" />
      </Primitive.Track>
    </Primitive.Root>
  );
}
