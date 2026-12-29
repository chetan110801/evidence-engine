import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "cn";
import type { ComponentProps } from "react";

const look = cva(
  "inline-flex w-fit shrink-0 items-center gap-1 rounded-md px-2 py-0.5 text-sm font-semibold [&_svg]:size-3.5 [&_svg]:stroke-3",
  {
    variants: {
      variant: {
        default: "bg-muted text-soft",
        good: "bg-good-soft text-good",
        bad: "bg-destructive-soft text-destructive",
      },
    },
    defaultVariants: { variant: "default" },
  },
);

/** In one or two words what came of something. */
export function Badge({ className, variant, ...props }: ComponentProps<"span"> & VariantProps<typeof look>) {
  return <span data-slot="badge" className={cn(look({ variant }), className)} {...props} />;
}
