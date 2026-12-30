"use client";

import { Dialog } from "@base-ui/react/dialog";
import { cn } from "cn";
import type { ComponentProps } from "react";

export const Sheet = Dialog.Root;
export const SheetTrigger = Dialog.Trigger;
export const SheetClose = Dialog.Close;

/** Slides in from the left and lies above the page. Escape and a press beside it close it, and the
 *  keyboard stays inside until then. `label` says what it is to whoever can't see it. */
export function SheetContent({ className, label, ...props }: ComponentProps<typeof Dialog.Popup> & { label: string }) {
  return (
    <Dialog.Portal>
      <Dialog.Backdrop className="fixed inset-0 z-40 bg-black/40 transition-opacity duration-200 data-ending-style:opacity-0 data-starting-style:opacity-0 motion-reduce:transition-none" />
      <Dialog.Popup
        data-slot="sheet"
        aria-label={label}
        className={cn(
          "fixed inset-y-0 left-0 z-50 flex w-75 max-w-[calc(100vw-3rem)] flex-col overflow-y-auto bg-muted shadow-lifted transition-transform duration-200 outline-none data-ending-style:-translate-x-full data-starting-style:-translate-x-full motion-reduce:transition-none",
          className,
        )}
        {...props}
      />
    </Dialog.Portal>
  );
}
