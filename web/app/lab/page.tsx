"use client";

import { useEffect, useState } from "react";

import { judge, type Lab, openLab, set } from "../../lib/lab.ts";
import { Cases } from "../../parts/Cases.tsx";
import { Engine } from "../../parts/Engine.tsx";
import { Timeline } from "../../parts/Steps.tsx";
import { Top } from "../../parts/Top.tsx";
import { TryCheck } from "../../parts/TryCheck.tsx";

const hint = (free: boolean) =>
  free ? "Free: we saved the answers to this one." : "Asks the real services: about $0.001 for the model.";

const STEPS = (
  <section className="part">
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
      <Top>
        <nav aria-label="Pages">
          <a href="/">Ask</a>
          <a href="/lab/" aria-current="page">
            Lab
          </a>
          <a href="http://localhost:4000">Repair agent</a>
        </nav>
      </Top>
      <main className="wide">
        <div className="part">
          <h1>The lab</h1>
          <p>The real app on this laptop. Ask something and watch the seven steps. Then break one part and ask again.</p>
        </div>
        {lab === null && (
          <p className="notice">
            The lab isn&apos;t running. Start it in the project&apos;s folder: <code>uv run python -m evals.lab</code>
          </p>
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
              <fieldset className="part">
                <legend>What breaks?</legend>
                <div className="choices">
                  {lab.breaks.map(({ name, title }) => (
                    <label key={name}>
                      <input type="radio" name="broken" checked={broken === name} onChange={() => setBroken(name)} />
                      {title}
                    </label>
                  ))}
                </div>
                <p>{lab.breaks.find(({ name }) => name === broken)?.expect}</p>
              </fieldset>
            </Engine>
            <TryCheck />
            <Cases />
          </>
        )}
      </main>
    </>
  );
}
