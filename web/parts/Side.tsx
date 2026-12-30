"use client";

import { cn } from "cn";
import { Folder, Library, Plus, Settings2 } from "lucide-react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { type ReactNode, Suspense } from "react";

import type { Person } from "../lib/login.ts";
import type { Project } from "../lib/projects.ts";
import { Logo } from "./Logo.tsx";

const plain =
  "inline-flex size-11 shrink-0 items-center justify-center rounded-lg text-soft transition-colors hover:bg-track hover:text-foreground [&_svg]:size-5";
/** A button that has a sign only. `top`: the one in the corner of the menu. */
export const ICON = { plain, top: cn(plain, "absolute top-2.5 left-2.5") };

type Props = { person?: Person; projects?: Project[]; onGo: () => void };

/** The menu: my projects, a new one, and my account. The frame puts it beside the page or above it. */
export function Side(props: Props) {
  return (
    <Suspense>
      <Menu {...props} />
    </Suspense>
  );
}

function Menu({ person, projects, onGo }: Props) {
  const path = usePathname();
  const id = useSearchParams().get("id");
  const row = (to: string, sign: ReactNode, text: string, here = path === to) => (
    <Link
      href={to}
      aria-current={here ? "page" : undefined}
      onClick={onGo}
      className="flex min-h-11 items-center gap-3 rounded-lg px-3 text-foreground no-underline transition-colors hover:bg-track aria-[current=page]:bg-card aria-[current=page]:font-semibold aria-[current=page]:shadow-soft [&_svg]:size-5 [&_svg]:shrink-0 [&_svg]:text-soft"
    >
      {sign}
      <span className="truncate">{text}</span>
    </Link>
  );
  return (
    <nav aria-label="Menu" className="flex flex-1 flex-col gap-4 p-2.5">
      <div className="pl-12">
        <Logo href="/home/" />
      </div>
      <div className="flex flex-1 flex-col gap-0.5">
        {row("/home/", <Library aria-hidden="true" />, "Your projects")}
        {projects?.map(({ id: number, name }) => (
          <div key={number} className="flex flex-col pl-3">
            {row(`/project/?id=${number}`, <Folder aria-hidden="true" />, name, path === "/project/" && id === number)}
          </div>
        ))}
        {row("/new/", <Plus aria-hidden="true" />, "New project")}
      </div>
      {person && row("/settings/", <Settings2 aria-hidden="true" />, person.mail)}
    </nav>
  );
}
