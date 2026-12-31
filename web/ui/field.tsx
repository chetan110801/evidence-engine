import { cn } from "cn";
import type { ComponentProps } from "react";

// The letters have 16 pixels. With smaller ones, phones zoom in as soon as somebody types.
const FIELD = "w-full min-h-11 rounded-lg border border-input bg-card px-3.5 py-2";

export function Label({ className, ...props }: ComponentProps<"label">) {
  return <label data-slot="label" className={cn("font-semibold", className)} {...props} />;
}

export function Input({ className, ...props }: ComponentProps<"input">) {
  return <input data-slot="input" className={cn(FIELD, className)} {...props} />;
}

/** As high as its text. A browser that can't do that lets it scroll. */
export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return <textarea data-slot="textarea" className={cn(FIELD, "field-sizing-content", className)} {...props} />;
}

/** One of several: a card with a round sign, and the whole card can be pressed. */
export function Choice({ className, children, ...props }: ComponentProps<"input">) {
  return (
    <label
      data-slot="choice"
      className={cn(
        "inline-flex min-h-11 items-center gap-2.5 rounded-lg border border-input bg-card px-4 py-1.5 transition-colors not-has-disabled:hover:border-foreground has-checked:border-primary has-checked:inset-ring has-checked:inset-ring-primary has-disabled:text-muted-foreground",
        className,
      )}
    >
      <input type="radio" className="size-4 shrink-0 accent-primary" {...props} />
      {children}
    </label>
  );
}
