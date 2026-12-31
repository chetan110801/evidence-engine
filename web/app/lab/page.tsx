"use client";

import { useEffect, useState } from "react";

import { judge, type Lab, openLab, set } from "../../lib/lab.ts";
import { Cases } from "../../parts/Cases.tsx";
import { Engine } from "../../parts/Engine.tsx";
import { Mails } from "../../parts/Mails.tsx";
import { OwnModels } from "../../parts/OwnModels.tsx";
import { Timeline } from "../../parts/Steps.tsx";
import { Top } from "../../parts/Top.tsx";
import { TryCheck } from "../../parts/TryCheck.tsx";
import { Choice } from "../../ui/field.tsx";
import { Notice } from "../../ui/notice.tsx";

const hint = (free: boolean) =>
  free ? "Free: we saved the answers to this one." : "Asks the real services: about $0.001 for the model.";

const STEPS = (
  <section className="flex flex-col gap-5">
    <h2>What happens when you ask</h2>
    <Timeline />
  </section>
);

/** The visitor's page with switches: it needs evals/lab.py on the same laptop. */
export default function LabPage() {
  const [lab, setLab] = useState<Lab | null>();
  const [broken, setBroken] = useState("nothing");

  useEffect(() => {
    openLab().then(setLab, () => setLab(null));
  }, []);

  return (
    <>
      <Top here="Lab" />
      <main className="wide">
        <div className="flex flex-col gap-3">
          <h1>The lab</h1>
          <p className="text-lg text-soft">
            The real app on this laptop. Ask something and watch the seven steps. Then break one part and ask again.
          </p>
        </div>
        {lab === null && (
          <Notice variant="warn">
            The lab isn&apos;t running. Start it in the project&apos;s folder: <code>uv run python -m evals.lab</code>
          </Notice>
        )}
        {lab && (
          <>
            <Engine
              before={(question) => set(broken, question)}
              after={judge}
              cases={lab.cases}
              hint={hint}
              below={STEPS}
            >
              <fieldset className="flex flex-col gap-3">
                <legend className="mb-2 font-semibold">What breaks?</legend>
                <div className="flex flex-wrap gap-2">
                  {lab.breaks.map(({ name, title }) => (
                    <Choice key={name} name="broken" checked={broken === name} onChange={() => setBroken(name)}>
                      {title}
                    </Choice>
                  ))}
                </div>
                <p className="text-soft">{lab.breaks.find(({ name }) => name === broken)?.expect}</p>
              </fieldset>
            </Engine>
            {lab.own && <OwnModels own={lab.own} />}
            <TryCheck />
            <Cases />
            <Mails />
          </>
        )}
      </main>
    </>
  );
}
