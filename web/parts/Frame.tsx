"use client";

import { Menu as MenuSign } from "lucide-react";
import { usePathname } from "next/navigation";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { Trouble } from "../lib/api.ts";
import { ACCOUNTS, logOut, lookAgain, type Person, watch } from "../lib/login.ts";
import { myProjects, type Project } from "../lib/projects.ts";
import { troubleText } from "../lib/texts.ts";
import { uploads } from "../lib/uploads.ts";
import { Button } from "../ui/button.tsx";
import { Sheet, SheetClose, SheetContent, SheetTrigger } from "../ui/sheet.tsx";
import { Said } from "./Said.tsx";
import { ICON, Side } from "./Side.tsx";

type Mine = {
  person: Person;
  projects?: Project[]; // undefined: still on their way
  trouble?: string; // why they didn't come, in one word
  load: () => void;
  put: (project: Project) => void; // a new one, or what is true about one now
  drop: (id: string) => void;
  leave: () => Promise<void>;
};

const Here = createContext<Mine | undefined>(undefined);

/** Two places outside of a page's own column, which a page can fill: the line above it, and the side. */
type Places = Record<"bar" | "beside", HTMLElement | null>;
const Around = createContext<Places>({ bar: null, beside: null });

export function Into({ place, children }: { place: keyof Places; children: ReactNode }) {
  const node = useContext(Around)[place];
  return node && createPortal(children, node);
}

/** The one that changed last stands first, as in the API's list. */
const newest = (a: Project, b: Project) => Date.parse(b.changed) - Date.parse(a.changed);

export function useMine(): Mine {
  const mine = useContext(Here);
  if (!mine) throw new Error("this part belongs inside the frame");
  return mine;
}

/** What stands around every page that needs an account: the menu, and the question who is here. Whoever
 *  isn't logged in is led to the door, and afterwards back to where they wanted to go. */
export function Frame({ children }: { children: ReactNode }) {
  const [person, setPerson] = useState<Person>();
  const [projects, setProjects] = useState<Project[]>();
  const [trouble, setTrouble] = useState<string>();
  const [open, setOpen] = useState(true); // beside the page, on a wide screen
  const [pulled, setPulled] = useState(false); // above the page, on a phone
  const [bar, setBar] = useState<HTMLElement | null>(null);
  const [beside, setBeside] = useState<HTMLElement | null>(null);
  const around = useMemo(() => ({ bar, beside }), [bar, beside]);
  const leaving = useRef(false);
  const path = usePathname();

  // A new load of the page, not only a new view: nothing of this person stays in the memory.
  const toTheDoor = () => {
    const wanted = encodeURIComponent(location.pathname + location.search);
    uploads.clear();
    if (!leaving.current) location.replace(`/login/?next=${wanted}`);
  };

  useEffect(() => {
    if (!ACCOUNTS) return location.replace("/"); // no link leads here then
    return watch((now) => (now ? setPerson(now) : toTheDoor()), setTrouble);
  }, []);
  useEffect(() => setPulled(false), [path]);

  const load = useCallback(() => {
    setTrouble(undefined);
    myProjects().then(setProjects, async (error) => {
      const reason = error instanceof Trouble ? error.reason : "broken";
      if (reason === "log_in") await logOut(); // the account is gone, or its login has ended elsewhere
      else setTrouble(reason);
    });
  }, []);

  const put = useCallback(
    (one: Project) => setProjects((all) => all && [one, ...all.filter(({ id }) => id !== one.id)].sort(newest)),
    [],
  );
  const drop = useCallback((gone: string) => setProjects((all) => all?.filter(({ id }) => id !== gone)), []);

  const mail = person?.mail;
  useEffect(() => {
    if (mail !== undefined) load();
  }, [mail, load]);

  // They confirm their address somewhere else, and come back to this page.
  useEffect(() => {
    if (mail === undefined) return;
    const look = () => void lookAgain().catch(() => undefined); // the next time, it may work
    look();
    addEventListener("focus", look);
    return () => removeEventListener("focus", look);
  }, [mail]);

  const mine: Mine | undefined = person && {
    person,
    projects,
    trouble,
    load,
    put,
    drop,
    leave: async () => {
      leaving.current = true;
      await logOut();
      location.assign("/");
    },
  };

  const side = <Side person={person} projects={projects} onGo={() => setPulled(false)} />;

  return (
    <Here value={mine}>
      <div className="flex flex-1">
        {open && (
          <div className="sticky top-0 flex h-screen w-67 shrink-0 flex-col overflow-y-auto border-r bg-muted max-md:hidden">
            <button type="button" aria-label="Close the menu" aria-expanded="true" className={ICON.top} onClick={() => setOpen(false)}>
              <MenuSign aria-hidden="true" />
            </button>
            {side}
          </div>
        )}
        <div className="flex flex-1 flex-col">
          <header className="flex h-16 items-center px-2.5">
            {!open && (
              <button type="button" aria-label="Open the menu" aria-expanded="false" className={`${ICON.plain} max-md:hidden`} onClick={() => setOpen(true)}>
                <MenuSign aria-hidden="true" />
              </button>
            )}
            <Sheet open={pulled} onOpenChange={setPulled}>
              <SheetTrigger aria-label="Open the menu" className={`${ICON.plain} md:hidden`}>
                <MenuSign aria-hidden="true" />
              </SheetTrigger>
              <SheetContent label="Menu" className="md:hidden">
                <SheetClose aria-label="Close the menu" className={ICON.top}>
                  <MenuSign aria-hidden="true" />
                </SheetClose>
                {side}
              </SheetContent>
            </Sheet>
            <div ref={setBar} className="flex-1" />
          </header>
          <main className="mx-auto w-full max-w-202 gap-9 px-[clamp(1rem,3vw,1.5rem)] pt-2 pb-18 has-data-broad:max-w-260 has-data-talk:pb-0">
            <Around value={around}>{mine ? children : <Waiting trouble={trouble} />}</Around>
          </main>
        </div>
        <div ref={setBeside} className="contents" />
      </div>
    </Here>
  );
}

/** Before anybody knows who is here. Mostly too short to be read. */
function Waiting({ trouble }: { trouble?: string }) {
  return trouble ? (
    <Said trouble={troubleText(trouble)}>
      <Button variant="outline" className="mt-3 flex" onClick={() => location.reload()}>
        Try again
      </Button>
    </Said>
  ) : (
    <p role="status" className="text-muted-foreground">
      One moment
    </p>
  );
}

/** Why the projects didn't come, with a way to try again. */
export function NoProjects() {
  const { trouble, load } = useMine();
  return (
    <Said trouble={trouble && troubleText(trouble)}>
      <Button variant="outline" className="mt-3 flex" onClick={load}>
        Try again
      </Button>
    </Said>
  );
}
