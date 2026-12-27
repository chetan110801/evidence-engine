import { useState } from "react";

import { type Ran, runCases, value } from "../lib/lab.ts";

/** All cases at once, with their saved answers: what runs before every merge, on the page. */
export function Cases() {
  const [done, setDone] = useState<{ cases: Ran[]; scores: Record<string, unknown> }>();
  const passed = done?.cases.filter((one) => one.passed).length;
  return (
    <section className="try" aria-label="The evals">
      <h2>Run the evals</h2>
      <p>
        Every case is a question whose right result we know. They run here with saved answers: that is free, and it
        tests our code. How good the model is, only a run with the real model can tell (about $0.001 for each case).
      </p>
      <button onClick={async () => setDone(await runCases())}>Run all cases</button>
      {done && (
        <>
          <p role="status">
            {passed} of {done.cases.length} passed. Rules broken: {value(done.scores["rules broken (must be 0)"])}.
          </p>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Case</th>
                  <th>Expected</th>
                  <th>Got</th>
                </tr>
              </thead>
              <tbody>
                {done.cases.map((one) => (
                  <tr key={one.case}>
                    <td>
                      {one.passed ? "✓" : "✗"} {one.case}
                    </td>
                    {[one.expected, one].map((from, n) => (
                      <td key={n}>
                        {Object.keys(one.expected).map((field) => (
                          <div key={field}>
                            {field}: {value(from[field])}
                          </div>
                        ))}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
