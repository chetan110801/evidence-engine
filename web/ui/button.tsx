import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "cn";
import type { ComponentProps } from "react";

/** The look alone, for a link that leads to the next thing to do. */
export const button = cva(
  "inline-flex shrink-0 items-center justify-center gap-2 rounded-lg border font-semibold transition-colors select-none disabled:opacity-60 aria-disabled:opacity-60 [&_svg]:size-4.5 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        // The one thing that most people want to do here
        default:
          "border-transparent bg-primary text-primary-foreground no-underline hover:not-disabled:bg-[color-mix(in_oklab,var(--primary),var(--foreground)_15%)]",
        outline:
          "border-input bg-card text-foreground no-underline hover:not-disabled:border-foreground hover:not-disabled:bg-muted aria-pressed:border-primary aria-pressed:inset-ring aria-pressed:inset-ring-primary",
        // Reads like a link, and stays on this page
        link: "border-transparent text-primary underline underline-offset-3 hover:text-foreground",
      },
      size: {
        default: "h-11 px-5 whitespace-nowrap", // big enough for a thumb
        wrap: "min-h-11 px-4 py-1.5 text-left font-normal", // a text that may need two lines
      },
    },
    compoundVariants: [{ variant: "link", className: "px-0 text-left font-normal" }],
    defaultVariants: { variant: "default", size: "default" },
  },
);

export function Button({ className, variant, size, ...props }: ComponentProps<"button"> & VariantProps<typeof button>) {
  return <button data-slot="button" type="button" className={cn(button({ variant, size }), className)} {...props} />;
}
