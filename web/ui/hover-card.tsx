"use client";

import { PreviewCard } from "@base-ui/react/preview-card";
import { cn } from "cn";
import type { ComponentProps } from "react";

/** What stands behind a link, before anybody has pressed it. For the eyes only: whoever uses a finger or
 *  listens to the page never meets it. So nothing in it can be pressed, and all of it also stands where
 *  the link leads. */
export function HoverCard(props: ComponentProps<typeof PreviewCard.Root>) {
  return (
    <PreviewCard.Root
      onOpenChange={(open, change) => {
        if (open && change.reason === "trigger-hover" && change.trigger !== pointedAt) change.cancel();
      }}
      {...props}
    />
  );
}

/** The link on which the mouse has moved. A page can also change under a mouse that rests: an answer arrives, and
 *  a number lies there now. The browser calls that a hover, too, but nobody has pointed at anything. */
let pointedAt: Element | undefined;

export function HoverCardTrigger(props: ComponentProps<typeof PreviewCard.Trigger>) {
  return (
    <PreviewCard.Trigger
      onMouseMove={(event) => void (pointedAt = event.currentTarget)}
      onMouseLeave={() => void (pointedAt = undefined)}
      {...props}
    />
  );
}

export function HoverCardContent({ className, ...props }: ComponentProps<typeof PreviewCard.Popup>) {
  return (
    <PreviewCard.Portal aria-hidden="true">
      <PreviewCard.Positioner side="top" sideOffset={8} collisionPadding={16} className="z-50">
        <PreviewCard.Popup
          data-slot="hover-card"
          className={cn(
            "w-92 max-w-[calc(100vw-2rem)] origin-(--transform-origin) rounded-xl border bg-popover p-4 shadow-lifted transition-[opacity,scale] duration-150 data-ending-style:scale-97 data-ending-style:opacity-0 data-starting-style:scale-97 data-starting-style:opacity-0",
            className,
          )}
          {...props}
        />
      </PreviewCard.Positioner>
    </PreviewCard.Portal>
  );
}
