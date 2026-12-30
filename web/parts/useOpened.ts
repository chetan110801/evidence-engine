import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";

import { oneProject, type OpenProject } from "../lib/projects.ts";
import { uploads } from "../lib/uploads.ts";
import { useMine } from "./Frame.tsx";
import { reasonFor } from "./useAct.ts";

/** One project with its documents, and what is true about it now: it looks again while a document is
 *  being read, and when somebody comes back to this page. */
export function useOpened(id: string) {
  const { put } = useMine();
  const [found, setFound] = useState<OpenProject>();
  const [trouble, setTrouble] = useState("");
  const turn = useRef(0);
  const fresh = useRef(new Set<string>()); // whoever has added or seen them wants to hear when they're ready
  const travelling = useSyncExternalStore(uploads.watch, uploads.now, uploads.now).filter(({ project }) => project === id);
  const arrived = travelling.filter(({ document }) => document).length;
  const atWork = found?.documents.some(({ state }) => state === "waiting" || state === "reading") ?? false;

  const look = useCallback(async () => {
    const mine = ++turn.current;
    const there = uploads.now().filter(({ project, document }) => project === id && document);
    try {
      const one = await oneProject(id);
      if (mine !== turn.current) return; // somebody has asked after us, and knows more
      for (const { document } of there) fresh.current.add(document!.id);
      for (const { id, state } of one.documents) if (state !== "ready") fresh.current.add(id);
      setFound(one);
      setTrouble("");
      put({ ...one, documents: one.documents.length });
      for (const { key } of there) uploads.drop(key); // from now on, they stand among the documents
    } catch (error) {
      if (mine === turn.current) setTrouble(reasonFor(error));
    }
  }, [id, put]);

  useEffect(() => {
    void look();
    addEventListener("focus", look);
    return () => {
      removeEventListener("focus", look);
      turn.current += 1; // whatever is still on its way comes too late
    };
  }, [look]);

  useEffect(() => {
    if (!atWork && !arrived) return;
    let over = false;
    let pause = 500; // most documents take less than a second, and a long book ten
    let clock = setTimeout(next, arrived ? 0 : pause);
    async function next() {
      await look();
      pause = Math.min(pause * 1.4, 5000);
      if (!over) clock = setTimeout(next, pause);
    }
    return () => {
      over = true;
      clearTimeout(clock);
    };
  }, [atWork, arrived, look]);

  /** This document has been deleted. */
  const gone = (document: string) => {
    setFound((one) => one && { ...one, documents: one.documents.filter((other) => other.id !== document) });
    void look();
  };

  return { found, trouble, travelling, fresh: fresh.current, look, gone };
}
