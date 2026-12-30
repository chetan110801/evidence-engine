"use client";

import { Menu as Primitive } from "@base-ui/react/menu";
import { cn } from "cn";
import { type ComponentProps, useRef } from "react";

export const Menu = Primitive.Root;
export const MenuTrigger = Primitive.Trigger;

/** A few things to do with what it hangs on. The arrow keys go through them. */
export function MenuContent({ className, ...props }: ComponentProps<typeof Primitive.Popup>) {
  // Beside its button, and not at the end of the page: whoever listens finds it where it belongs.
  const here = useRef<HTMLDivElement>(null);
  return (
    <>
      <div ref={here} className="absolute" />
      <Primitive.Portal container={here}>
        <Primitive.Positioner align="end" sideOffset={6} collisionPadding={12} className="z-50">
          <Primitive.Popup
            data-slot="menu"
            className={cn(
              "min-w-44 origin-(--transform-origin) rounded-xl border bg-popover p-1.5 shadow-lifted transition-[opacity,scale] duration-150 outline-none data-ending-style:scale-97 data-ending-style:opacity-0 data-starting-style:scale-97 data-starting-style:opacity-0 motion-reduce:transition-none",
              className,
            )}
            {...props}
          />
        </Primitive.Positioner>
      </Primitive.Portal>
    </>
  );
}

export function MenuItem({ className, ...props }: ComponentProps<typeof Primitive.Item>) {
  return (
    <Primitive.Item
      data-slot="menu-item"
      className={cn(
        "flex min-h-11 cursor-pointer items-center gap-3 rounded-lg px-3 outline-none select-none data-highlighted:bg-muted [&_svg]:size-4.5 [&_svg]:shrink-0",
        className,
      )}
      {...props}
    />
  );
}
