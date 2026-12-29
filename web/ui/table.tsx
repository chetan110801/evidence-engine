import { cn } from "cn";
import type { ComponentProps } from "react";

/** A wide table scrolls: the page doesn't, and no word gets broken. The arrow keys can move only what
 *  has the focus, so the box around it can have it, and needs a name. */
export function Table({ label, className, ...props }: ComponentProps<"table"> & { label: string }) {
  return (
    <div
      data-slot="table"
      role="group"
      aria-label={label}
      tabIndex={0}
      className="overflow-x-auto rounded-xl border bg-card wrap-normal shadow-soft"
    >
      <table className={cn("w-full text-left", className)} {...props} />
    </div>
  );
}

export function TableRow({ className, ...props }: ComponentProps<"tr">) {
  return <tr className={cn("border-b last:border-b-0 in-[thead]:border-b", className)} {...props} />;
}

export function TableHead({ className, ...props }: ComponentProps<"th">) {
  return (
    <th
      scope="col"
      className={cn("px-2.5 py-2.5 text-sm font-semibold text-muted-foreground sm:px-4", className)}
      {...props}
    />
  );
}

export function TableCell({ className, ...props }: ComponentProps<"td">) {
  return <td className={cn("px-2.5 py-2.5 align-top sm:px-4", className)} {...props} />;
}
