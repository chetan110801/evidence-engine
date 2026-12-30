"use client";

import { cn } from "cn";
import { CircleAlert, CircleCheck, FileText, FileUp, Plus, Trash2 } from "lucide-react";
import { type ReactNode, useEffect, useEffectEvent, useRef, useState } from "react";

import { deleteDocument, type Document, KINDS, shownNames } from "../lib/documents.ts";
import { Trouble } from "../lib/projects.ts";
import { newsText, picturesText, troubleText } from "../lib/texts.ts";
import { type Upload, uploads } from "../lib/uploads.ts";
import { Button } from "../ui/button.tsx";
import { Progress } from "../ui/progress.tsx";
import { useMine } from "./Frame.tsx";
import { Said } from "./Said.tsx";
import { ICON } from "./Side.tsx";
import { Sure } from "./Sure.tsx";
import { Unconfirmed } from "./Unconfirmed.tsx";
import { useAct } from "./useAct.ts";

type Props = {
  project: string;
  documents: Document[];
  fresh: ReadonlySet<string>; // those that weren't ready when somebody opened this page
  travelling: Upload[]; // files that aren't there yet
  gone: (document: string) => void;
};

/** The documents of a project, and the way to add more: with a button, or by dropping them on the page. */
export function Documents({ project, documents, fresh, travelling, gone }: Props) {
  const { person } = useMine();
  const title = useRef<HTMLHeadingElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const names = shownNames([...documents, ...travelling.map(({ file }) => file)].map(({ name }) => name));
  const empty = names.length === 0;
  const add = (files: File[]) => uploads.add(project, files);
  const over = useDrop(person.confirmed, add);
  const choose = () => picker.current?.click();

  return (
    <section aria-labelledby="documents" className="flex flex-col gap-3">
      <div className={cn("flex items-center justify-between gap-4", empty && "sr-only")}>
        <h2 id="documents" ref={title} tabIndex={-1} className="outline-none">
          Documents
        </h2>
        {!empty && person.confirmed && (
          <Button variant="outline" aria-label="Add documents" onClick={choose}>
            <Plus aria-hidden="true" />
            Add
          </Button>
        )}
      </div>
      <input
        ref={picker}
        type="file"
        multiple
        hidden
        accept={KINDS}
        aria-label="Files"
        onChange={({ target }) => {
          add([...(target.files ?? [])]);
          target.value = ""; // so the same file can be chosen again
        }}
      />
      {!empty && (
        <ul aria-label="Documents">
          {documents.map((one, n) => (
            <There
              key={one.id}
              document={one}
              fresh={fresh.has(one.id)}
              name={names[n]!}
              gone={() => {
                gone(one.id);
                title.current?.focus(); // the button that had the keyboard is gone, too
              }}
            />
          ))}
          {travelling.map((one, n) => (
            <OnItsWay key={one.key} upload={one} name={names[documents.length + n]!} />
          ))}
        </ul>
      )}
      {!person.confirmed && <Unconfirmed />}
      {person.confirmed && (empty || over) && (
        <div
          className={cn(
            "flex flex-col items-center justify-center gap-3.5 rounded-2xl border-2 border-dashed border-input bg-card px-5 py-10 text-center",
            over && "border-primary",
            !empty && "pointer-events-none fixed inset-3 z-50 bg-background/90", // above the page, wherever they are on it
          )}
        >
          <FileUp aria-hidden="true" className="size-7 text-primary" />
          <p>
            {/* With a finger, nobody drops anything. */}
            <strong className="block pointer-coarse:hidden">Drop your files here</strong>
            <strong className="hidden pointer-coarse:block">Add your files</strong>
            <span className="text-sm text-muted-foreground">PDF, Word or text, up to 20 MB each</span>
          </p>
          {empty && <Button onClick={choose}>Choose files</Button>}
        </div>
      )}
      <News documents={documents} travelling={travelling} />
    </section>
  );
}

function Row({ sign, name, side, children }: { sign: ReactNode; name: string; side?: ReactNode; children?: ReactNode }) {
  return (
    <li className="flex flex-col border-t py-1.5 first:border-t-0 [&>div>svg]:size-5 [&>div>svg]:shrink-0">
      <div className="flex min-h-11 items-center gap-3">
        {sign}
        <span className="flex-1">{name}</span>
        {side}
      </div>
      {children && <div className="flex flex-col items-start gap-3 pb-3 pl-8">{children}</div>}
    </li>
  );
}

const FILE = <FileText aria-hidden="true" className="text-muted-foreground" />;
const ALERT = <CircleAlert aria-hidden="true" className="text-warn" />;
const small = "text-sm text-muted-foreground";

function OnItsWay({ upload: { key, sent, reason, document }, name }: { upload: Upload; name: string }) {
  const drop = () => uploads.drop(key);
  if (reason) {
    const passes = ["offline", "projects_down", "broken"].includes(reason); // the next time, it may work
    return (
      <Row sign={ALERT} name={name} side={<Aside name={name} says="Remove" onClick={drop} />}>
        <p className={small}>{troubleText(reason)}</p>
        {passes && (
          <Button variant="outline" onClick={() => uploads.again(key)}>
            Try again
          </Button>
        )}
      </Row>
    );
  }
  if (document) return <Row sign={FILE} name={name} side={<Reading />} />;
  // Once all of it has left, there's nothing to stop any more.
  return (
    <Row sign={FILE} name={name} side={sent < 1 && <Aside name={name} says="Cancel" onClick={drop} />}>
      <Progress share={sent} label={`${name} is on its way`} className="w-full" />
    </Row>
  );
}

type ThereProps = { document: Document; fresh: boolean; name: string; gone: () => void };

function There({ document: { id, state, problem, pages, pictures }, fresh, name, gone }: ThereProps) {
  const [asked, setAsked] = useState(false);
  const { busy, trouble, act } = useAct();
  const remove = () =>
    act(async () => {
      await deleteDocument(id).catch((error) => {
        if (!(error instanceof Trouble && error.reason === "not_there")) throw error; // it's gone already
      });
      gone();
    });
  if (state === "failed") {
    return (
      <Row sign={ALERT} name={name} side={<Aside name={name} says="Remove" disabled={busy} onClick={remove} />}>
        <p className={small}>{troubleText(problem ?? "broken")}</p>
        <Said trouble={trouble && troubleText(trouble)} />
      </Row>
    );
  }
  const side = (
    <>
      {state !== "ready" && <Reading />}
      {state === "ready" && fresh && (
        <span className="flex items-center gap-1.5 text-sm text-good [&_svg]:size-4.5">
          <CircleCheck aria-hidden="true" />
          Ready
        </span>
      )}
      <button type="button" aria-label={`Delete ${name}`} className={cn(ICON.plain, "-mr-3")} onClick={() => setAsked(true)}>
        <Trash2 aria-hidden="true" />
      </button>
    </>
  );
  const more = pictures > 0 || asked;
  return (
    <Row sign={FILE} name={name} side={side}>
      {more && (
        <>
          {pictures > 0 && <p className={small}>{picturesText(pictures, pages)}</p>}
          {asked && (
            <Sure title={`Delete ${name}?`} under="h3" busy={busy} trouble={trouble} onYes={remove} onNo={() => setAsked(false)}>
              The file goes, and everything that we have read in it. You can&apos;t bring it back.
            </Sure>
          )}
        </>
      )}
    </Row>
  );
}

/** What can be done with a file that isn't there: one word at the end of its line. */
function Aside({ name, says, ...props }: { name: string; says: string; disabled?: boolean; onClick: () => void }) {
  return (
    <Button variant="link" aria-label={`${says} ${name}`} {...props}>
      {says}
    </Button>
  );
}

const Reading = () => <span className="shimmer text-sm">Reading</span>;

/** For whoever listens to the page: what becomes of their files. Nothing, as long as nothing happens. */
function News({ documents, travelling }: { documents: Document[]; travelling: Upload[] }) {
  const news = newsText({
    "on the way": travelling.filter(({ reason, document }) => !reason && !document).length,
    "being read": documents.filter(({ state }) => state === "waiting" || state === "reading").length,
    ready: documents.filter(({ state }) => state === "ready").length,
    "not read": documents.filter(({ state }) => state === "failed").length,
    refused: travelling.filter(({ reason }) => reason).length,
  });
  const [first] = useState(news);
  const [begun, setBegun] = useState(false);
  useEffect(() => {
    if (news !== first) setBegun(true);
  }, [news, first]);
  return (
    <p role="status" className="sr-only">
      {begun && news}
    </p>
  );
}

/** Files can be dropped anywhere on the page: without this, the browser would leave it and open them.
 *  Returns whether some are above it right now. */
function useDrop(allowed: boolean, take: (files: File[]) => void): boolean {
  const [over, setOver] = useState(false);
  const dragged = useEffectEvent((event: DragEvent) => {
    if (!event.dataTransfer?.types.includes("Files")) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = allowed ? "copy" : "none";
    setOver(true);
  });
  const dropped = useEffectEvent((event: DragEvent) => {
    if (!event.dataTransfer?.types.includes("Files")) return;
    event.preventDefault();
    setOver(false);
    if (allowed) take([...event.dataTransfer.files]);
  });
  useEffect(() => {
    const drag = (event: DragEvent) => dragged(event);
    const drop = (event: DragEvent) => dropped(event);
    const leave = (event: DragEvent) => void (event.relatedTarget ?? setOver(false)); // only out of the window
    addEventListener("dragover", drag);
    addEventListener("dragleave", leave);
    addEventListener("drop", drop);
    return () => {
      removeEventListener("dragover", drag);
      removeEventListener("dragleave", leave);
      removeEventListener("drop", drop);
    };
  }, []);
  return over;
}
