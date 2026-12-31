"use client";

import { cn } from "cn";
import { Folder, Plus } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef } from "react";

import { count } from "../lib/steps.ts";
import { button } from "../ui/button.tsx";
import { card } from "../ui/card.tsx";
import { NoProjects, useMine } from "./Frame.tsx";

export function Home() {
  const { projects, load } = useMine();
  // What the frame knows stands here at once. Whoever comes back also gets what has changed since.
  const known = useRef(!!projects);
  useEffect(() => {
    if (known.current) load();
  }, [load]);
  const add = (
    <Link href="/new/" className={button()}>
      <Plus aria-hidden="true" />
      New project
    </Link>
  );
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1>Your projects</h1>
        {!!projects?.length && add}
      </div>
      <NoProjects />
      {projects?.length === 0 && (
        <div className={cn(card(), "items-start gap-5 p-[clamp(1.25rem,4vw,2rem)]")}>
          <p className="max-w-[52ch] text-lg text-soft">
            A project holds documents that belong together. The answers in it come only from them.
          </p>
          {add}
        </div>
      )}
      {!!projects?.length && (
        <ul className="grid gap-3.5 sm:grid-cols-2" aria-label="Your projects">
          {projects.map(({ id, name, documents }) => (
            <li key={id}>
              <Link
                href={`/project/?id=${id}`}
                className={cn(card(), "flex-row items-center gap-3.5 px-5 py-4.5 font-semibold text-foreground no-underline transition-colors hover:border-primary")}
              >
                <Folder aria-hidden="true" className="size-5.5 shrink-0 text-soft" />
                <span>
                  {name}
                  <span className="block text-sm font-normal text-muted-foreground">
                    {documents ? count(documents, "document", "documents") : "Empty"}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      <p className="text-soft">
        No documents at hand? <a href="/">Ask research papers</a> instead.
      </p>
    </>
  );
}
