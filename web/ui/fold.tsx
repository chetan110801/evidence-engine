import { cn } from "cn";
import { ChevronRight } from "lucide-react";
import type { ComponentProps, ReactNode } from "react";

/** Something for those who want to know more. The browser folds it out by itself. */
export function Fold({ title, className, children, ...props }: Omit<ComponentProps<"details">, "title"> & { title: ReactNode }) {
  return (
    <details data-slot="fold" className={cn("group/fold", className)} {...props}>
      <summary className="flex min-h-11 w-fit list-none items-center gap-1.5 font-semibold [&::-webkit-details-marker]:hidden">
        <ChevronRight aria-hidden="true" className="size-5 shrink-0 transition-transform group-open/fold:rotate-90" />
        {title}
      </summary>
      <div className="flex flex-col gap-4 pt-2">{children}</div>
    </details>
  );
}
