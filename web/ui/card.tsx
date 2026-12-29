import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "cn";
import type { ComponentProps } from "react";

/** The look alone, for a card that is a link, a figure or an item of a list. */
export const card = cva("flex flex-col rounded-xl border", {
  variants: {
    variant: {
      default: "bg-card shadow-soft",
      quiet: "border-transparent bg-muted", // beside the text, not a part of it
    },
    size: {
      default: "gap-4 p-5",
      sm: "gap-1.5 p-4",
    },
  },
  defaultVariants: { variant: "default", size: "default" },
});

export function Card({ className, variant, size, ...props }: ComponentProps<"div"> & VariantProps<typeof card>) {
  return <div data-slot="card" className={cn(card({ variant, size }), className)} {...props} />;
}
