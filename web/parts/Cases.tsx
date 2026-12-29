import { Fragment, useState } from "react";

import { type Ran, runCases, value } from "../lib/lab.ts";
import { Button } from "../ui/button.tsx";
import { Table, TableCell, TableHead, TableRow } from "../ui/table.tsx";

/** All cases at once, with their saved answers: what runs before every merge, on the page. */
export function Cases() {
  const [done, setDone] = useState<{ cases: Ran[]; scores: Record<string, unknown> }>();
  const passed = done?.cases.filter((one) => one.passed).length;
  const known = done?.cases.filter((one) => one.known).length;
  return (
    <section className="flex flex-col items-start gap-5" aria-label="The evals">
      <h2>Run the evals</h2>
      <p className="max-w-[80ch] text-soft">
        Every case is a question whose right result we know. They run here with saved answers: that is free, and it
        tests our code. How good the model is, only a run with the real model can tell (about $0.001 for each case).
      </p>
      <Button onClick={async () => setDone(await runCases())}>Run all cases</Button>
      {done && (
        <>
          <p role="status">
            {passed} of {done.cases.length} passed{known ? `, ${known} failed because of a mistake that we know` : ""}.
            Rules broken: {value(done.scores["rules broken (must be 0)"])}.
          </p>
          <div className="w-full">
            <Table label="All cases" className="text-sm">
              <thead>
                <TableRow>
                  <TableHead>Case</TableHead>
                  <TableHead>Expected</TableHead>
                  <TableHead>Got</TableHead>
                </TableRow>
              </thead>
              <tbody>
                {done.cases.map((one) => (
                  <Fragment key={one.case}>
                    <TableRow>
                      <TableCell>
                        {one.passed ? "✓" : "✗"} {one.case}
                      </TableCell>
                      {[one.expected, one].map((from, n) => (
                        <TableCell key={n}>
                          {Object.keys(one.expected).map((field) => (
                            <div key={field}>
                              {field}: {value(from[field])}
                            </div>
                          ))}
                        </TableCell>
                      ))}
                    </TableRow>
                    {one.known && (
                      <TableRow>
                        <TableCell colSpan={3}>We know: {Object.values(one.fails_today).join(" ")}</TableCell>
                      </TableRow>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </Table>
          </div>
        </>
      )}
    </section>
  );
}
