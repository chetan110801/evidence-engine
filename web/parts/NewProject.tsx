"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import { Trouble } from "../lib/api.ts";
import { newProject } from "../lib/projects.ts";
import { troubleText } from "../lib/texts.ts";
import { Button } from "../ui/button.tsx";
import { Input, Label } from "../ui/field.tsx";
import { useMine } from "./Frame.tsx";
import { Said } from "./Said.tsx";

export function NewProject() {
  const { put } = useMine();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [trouble, setTrouble] = useState("");
  const router = useRouter();

  // While they think about a name, the code of the next page comes. Otherwise they'd wait for it.
  useEffect(() => router.prefetch("/project/"), [router]);

  async function make(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setTrouble("");
    try {
      const made = await newProject(name);
      put(made);
      router.push(`/project/?id=${made.id}`);
    } catch (error) {
      setTrouble(troubleText(error instanceof Trouble ? error.reason : "broken"));
      setBusy(false);
    }
  }

  return (
    <>
      <div className="flex flex-col gap-2">
        <h1>New project</h1>
        <p className="text-lg text-soft">For documents that belong together. The answers come only from them.</p>
      </div>
      <form className="flex max-w-xl flex-col items-start gap-5" onSubmit={make}>
        <div className="flex w-full flex-col gap-1.5">
          <Label htmlFor="name">Name</Label>
          <Input
            id="name"
            required
            pattern=".*\S.*"
            title="At least one letter"
            maxLength={80}
            autoComplete="off"
            placeholder="For example: The Stoics"
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </div>
        <Said trouble={trouble} />
        <Button type="submit" disabled={busy}>
          {busy ? "One moment" : "Create the project"}
        </Button>
      </form>
    </>
  );
}
