"use client";

import { Ellipsis, Pencil, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import { deleteProject, oneProject, type Project, renameProject, Trouble } from "../lib/projects.ts";
import { troubleText } from "../lib/texts.ts";
import { Button, button } from "../ui/button.tsx";
import { Card } from "../ui/card.tsx";
import { Input, Label } from "../ui/field.tsx";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "../ui/menu.tsx";
import { useMine } from "./Frame.tsx";
import { Said } from "./Said.tsx";
import { ICON } from "./Side.tsx";

const reason = (error: unknown) => (error instanceof Trouble ? error.reason : "broken");
const focus = (title: HTMLElement | null) => title?.focus();

/** One project. Its number stands in the address. That opens nothing: the API gives it to nobody but its owner. */
export function OneProject() {
  const id = useSearchParams().get("id") ?? "";
  return <Opened key={id} id={id} />;
}

function Opened({ id }: { id: string }) {
  const { projects, put, drop } = useMine();
  const [found, setFound] = useState<Project>();
  const [trouble, setTrouble] = useState("");
  const [doing, setDoing] = useState<"rename" | "delete">();
  const [busy, setBusy] = useState(false);
  const router = useRouter();
  // The menu knows its name already, so nobody waits for that.
  const project = found ?? projects?.find((one) => one.id === id);

  useEffect(() => {
    let over = false;
    oneProject(id).then(
      (one) => over || setFound(one),
      // An address with something else than a number leads nowhere, too.
      (error) => over || setTrouble(reason(error) === "unreadable" ? "not_there" : reason(error)),
    );
    return () => void (over = true);
  }, [id]);

  useEffect(() => {
    if (project) document.title = `${project.name} · Evidence engine`;
  }, [project]);

  async function act(work: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setTrouble("");
    await work().catch((error) => setTrouble(reason(error)));
    setBusy(false);
  }

  const rename = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const name = String(new FormData(event.currentTarget).get("name"));
    void act(async () => {
      const renamed = await renameProject(id, name);
      setFound(renamed);
      put(renamed);
      setDoing(undefined);
    });
  };

  const remove = () =>
    act(async () => {
      await deleteProject(id);
      drop(id);
      router.replace("/home/");
    });

  if (trouble === "not_there" || (!project && trouble)) {
    return (
      <>
        <h1>{trouble === "not_there" ? "Nothing here" : "This project can't be opened"}</h1>
        <Said trouble={troubleText(trouble)} />
        <Link href="/home/" className={`${button({ variant: "outline" })} self-start`}>
          Your projects
        </Link>
      </>
    );
  }
  if (!project) {
    return (
      <p role="status" className="text-muted-foreground">
        One moment
      </p>
    );
  }
  return (
    <>
      {doing === "rename" ? (
        <form className="flex flex-col gap-4" onSubmit={rename} onKeyDown={(event) => event.key === "Escape" && setDoing(undefined)}>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="name">Name of the project</Label>
            <Input
              id="name"
              name="name"
              required
              pattern=".*\S.*"
              title="At least one letter"
              maxLength={80}
              autoComplete="off"
              autoFocus
              defaultValue={project.name}
              onFocus={(event) => event.target.select()}
            />
          </div>
          <Said trouble={trouble && troubleText(trouble)} />
          <div className="flex flex-wrap gap-2.5">
            <Button type="submit" disabled={busy}>
              Save
            </Button>
            <Button variant="outline" onClick={() => setDoing(undefined)}>
              Cancel
            </Button>
          </div>
        </form>
      ) : (
        <div className="flex items-start justify-between gap-3">
          <h1 className="pt-0.5">{project.name}</h1>
          <Menu>
            <MenuTrigger aria-label="Rename or delete this project" className={ICON.plain}>
              <Ellipsis aria-hidden="true" />
            </MenuTrigger>
            <MenuContent>
              <MenuItem onClick={() => setDoing("rename")}>
                <Pencil aria-hidden="true" />
                Rename
              </MenuItem>
              <MenuItem onClick={() => setDoing("delete")}>
                <Trash2 aria-hidden="true" />
                Delete
              </MenuItem>
            </MenuContent>
          </Menu>
        </div>
      )}
      {doing === "delete" && (
        <Card role="group" aria-label="Delete this project?">
          <h2 ref={focus} tabIndex={-1} className="text-lg outline-none">
            Delete this project?
          </h2>
          <p className="text-soft">Everything in it goes with it. You can&apos;t bring it back.</p>
          <Said trouble={trouble && troubleText(trouble)} />
          <div className="flex flex-wrap gap-2.5">
            <Button
              variant="outline"
              disabled={busy}
              className="border-destructive text-destructive hover:not-disabled:border-destructive hover:not-disabled:bg-destructive-soft"
              onClick={remove}
            >
              Yes, delete it
            </Button>
            <Button variant="outline" onClick={() => setDoing(undefined)}>
              Keep it
            </Button>
          </div>
        </Card>
      )}
      <p className="text-soft">This project is empty.</p>
    </>
  );
}
