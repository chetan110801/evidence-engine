"use client";

import { Tabs as Primitive } from "@base-ui/react/tabs";
import { cn } from "cn";
import type { ComponentProps } from "react";

export const Tabs = Primitive.Root;

/** The arrow keys go from tab to tab, and each one opens at once. */
export function TabsList({ className, children, ...props }: ComponentProps<typeof Primitive.List>) {
  return (
    <Primitive.List
      data-slot="tabs-list"
      activateOnFocus
      className={cn("relative flex flex-wrap border-b", className)}
      {...props}
    >
      {children}
      <Primitive.Indicator className="absolute top-[calc(var(--active-tab-top)+var(--active-tab-height)-2px)] left-(--active-tab-left) h-0.75 w-(--active-tab-width) rounded-t-sm bg-primary transition-[left,top,width] duration-200 motion-reduce:transition-none" />
    </Primitive.List>
  );
}

export function TabsTrigger({ className, ...props }: ComponentProps<typeof Primitive.Tab>) {
  return (
    <Primitive.Tab
      data-slot="tabs-trigger"
      className={cn(
        // Three of them fit beside each other on a phone
        "min-h-12 px-[clamp(0.3rem,1.6vw,0.75rem)] font-medium text-muted-foreground transition-colors hover:text-foreground data-active:text-foreground",
        className,
      )}
      {...props}
    />
  );
}

export function TabsContent({ className, ...props }: ComponentProps<typeof Primitive.Panel>) {
  return <Primitive.Panel data-slot="tabs-content" className={cn("pt-6", className)} {...props} />;
}
