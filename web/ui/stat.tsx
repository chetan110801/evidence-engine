import { cn } from "cn";
import type { ComponentProps } from "react";

import { card } from "./card.tsx";

/** A measured number, large enough to be read first. */
export function Value({ className, ...props }: ComponentProps<"p">) {
  return (
    <p
      data-slot="value"
      className={cn("text-[clamp(1.375rem,3vw,1.875rem)] leading-tight font-semibold tracking-tight", className)}
      {...props}
    />
  );
}

/** Some of them side by side, each with what it counts. */
export function Numbers({ of }: { of: [value: string, text: string][] }) {
  return (
    <ul data-slot="numbers" className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
      {of.map(([value, text]) => (
        <li key={text} className={card({ size: "sm" })}>
          <Value>{value}</Value>
          <p className="text-soft">{text}</p>
        </li>
      ))}
    </ul>
  );
}

/** Where a share could lie, in percent. For the eyes only: the text beside it has to say it, too. */
export function Range({ low, high }: { low: number; high: number }) {
  return (
    <div data-slot="range" aria-hidden="true">
      <div className="h-3.5 overflow-hidden rounded-full border border-input bg-card">
        <span
          className="block h-full bg-[repeating-linear-gradient(135deg,var(--primary)_0_3px,var(--track)_3px_8px)]"
          style={{ marginLeft: `${low}%`, width: `${high - low}%` }}
        />
      </div>
      <p className="mt-1.5 flex justify-between gap-4 text-sm text-muted-foreground">
        <span>0%</span>
        <span>It lies in the striped part</span>
        <span>100%</span>
      </p>
    </div>
  );
}
