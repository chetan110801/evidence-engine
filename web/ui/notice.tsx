import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "cn";
import { Info, TriangleAlert } from "lucide-react";
import type { ComponentProps } from "react";

const look = cva("flex gap-3 rounded-lg px-4 py-3 [&>svg]:mt-0.75 [&>svg]:size-4.5 [&>svg]:shrink-0", {
  variants: {
    variant: {
      default: "bg-muted text-soft",
      warn: "bg-warn-soft text-warn",
    },
  },
  defaultVariants: { variant: "default" },
});

/** Something to know before going on. shadcn/ui calls it "Alert" and interrupts whoever listens to the
 *  page. This one waits until it's reached. */
export function Notice({ className, variant, children, ...props }: ComponentProps<"div"> & VariantProps<typeof look>) {
  const Icon = variant === "warn" ? TriangleAlert : Info;
  return (
    <div data-slot="notice" role="note" className={cn(look({ variant }), className)} {...props}>
      <Icon aria-hidden="true" />
      <div>{children}</div>
    </div>
  );
}
