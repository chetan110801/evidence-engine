"use client";

import { useState } from "react";

import { chooseModels, type Lab } from "../lib/lab.ts";
import { Choice } from "../ui/field.tsx";
import { Notice } from "../ui/notice.tsx";

const FREE = "They compare words only. That's enough to watch every part work, and says nothing about quality.";
const PAID =
  "Each document also costs something once: about $0.0002 for 16 pages. Those that are there already get read by this model as soon as you open their project.";

/** In the lab: who answers from somebody's own documents? Nothing that costs money starts by itself. */
export function OwnModels({ own }: { own: NonNullable<Lab["own"]> }) {
  const [real, setReal] = useState(own.real);
  const [failed, setFailed] = useState(false);
  const choose = (wanted: boolean) =>
    chooseModels(wanted).then(
      () => (setReal(wanted), setFailed(false)),
      () => setFailed(true),
    );
  return (
    <section aria-labelledby="own" className="flex flex-col gap-5">
      <div>
        <h2 id="own">Your own documents</h2>
        <p className="text-soft">
          They have pages of their own, the same as for visitors: <a href="/home/">open your projects</a>.
        </p>
      </div>
      <fieldset className="flex flex-col gap-3">
        <legend className="mb-2 font-semibold">Who answers there?</legend>
        <div className="flex flex-wrap gap-2">
          <Choice name="own" checked={!real} onChange={() => choose(false)}>
            Stand-ins, free
          </Choice>
          <Choice name="own" checked={real} disabled={!own.key} onChange={() => choose(true)}>
            The real models, about $0.001 for a question
          </Choice>
        </div>
        <p role="status" className="text-soft">
          {real ? PAID : FREE}
          {!own.key && " The real models need a key."}
        </p>
        {failed && <Notice variant="warn">The lab doesn&apos;t answer. Is it still running?</Notice>}
      </fieldset>
    </section>
  );
}
