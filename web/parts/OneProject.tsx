"use client";

import { Ellipsis, Pencil, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import { deleteProject, renameProject } from "../lib/projects.ts";
import { troubleText } from "../lib/texts.ts";
import { uploads } from "../lib/uploads.ts";
import { Button, button } from "../ui/button.tsx";
import { Input, Label } from "../ui/field.tsx";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "../ui/menu.tsx";
import { Documents } from "./Documents.tsx";
import { useMine } from "./Frame.tsx";
import { Said } from "./Said.tsx";
import { ICON } from "./Side.tsx";
import { Sure } from "./Sure.tsx";
import { useAct } from "./useAct.ts";
import { useOpened } from "./useOpened.ts";

/** One project. Its number stands in the address. That opens nothing: the API gives it to nobody but its owner. */
export function OneProject() {
  const id = useSearchParams().get("id") ?? "";
  return <Opened key={id} id={id} />;
}

function Opened({ id }: { id: string }) {
  const { projects, put, drop } = useMine();
  const { found, trouble, travelling, fresh, look, gone } = useOpened(id);
  const [doing, setDoing] = useState<"rename" | "delete">();
  const { busy, trouble: refused, act } = useAct();
  const router = useRouter();
  // The menu knows its name already, so nobody waits for that.
  const name = projects?.find((one) => one.id === id)?.name ?? found?.name;
  // An address with something else than a number leads nowhere, too.
  const nowhere = trouble === "not_there" || trouble === "unreadable";

  useEffect(() => {
    if (name) document.title = `${name} · Evidence engine`;
  }, [name]);

  const rename = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const wanted = String(new FormData(event.currentTarget).get("name"));
    void act(async () => {
      put(await renameProject(id, wanted));
      setDoing(undefined);
    });
  };

  const remove = () =>
    act(async () => {
      await deleteProject(id);
      for (const { key } of travelling) uploads.drop(key);
      drop(id);
      router.replace("/home/");
    });

  if (nowhere || (!name && trouble)) {
    return (
      <>
        <h1>{nowhere ? "Nothing here" : "This project can't be opened"}</h1>
        <Said trouble={troubleText(nowhere ? "not_there" : trouble)} />
        <Link href="/home/" className={`${button({ variant: "outline" })} self-start`}>
          Your projects
        </Link>
      </>
    );
  }
  if (!name) return <OneMoment />;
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
              defaultValue={name}
              onFocus={(event) => event.target.select()}
            />
          </div>
          <Said trouble={refused && troubleText(refused)} />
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
          <h1 className="pt-0.5">{name}</h1>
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
        <Sure title="Delete this project?" busy={busy} trouble={refused} onYes={remove} onNo={() => setDoing(undefined)}>
          Everything in it goes with it. You can&apos;t bring it back.
        </Sure>
      )}
      {found ? (
        <Documents project={id} documents={found.documents} fresh={fresh} travelling={travelling} gone={gone} />
      ) : trouble ? (
        <Said trouble={troubleText(trouble)}>
          <Button variant="outline" className="mt-3 flex" onClick={look}>
            Try again
          </Button>
        </Said>
      ) : (
        <OneMoment />
      )}
    </>
  );
}

function OneMoment() {
  return (
    <p role="status" className="text-muted-foreground">
      One moment
    </p>
  );
}
