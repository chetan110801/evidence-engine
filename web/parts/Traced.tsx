import { cn } from "cn";

import { type Judged, type Line, plain } from "../lib/lab.ts";
import { dollars } from "../lib/steps.ts";
import { card } from "../ui/card.tsx";
import { Fold } from "../ui/fold.tsx";
import { Table, TableCell, TableHead, TableRow } from "../ui/table.tsx";

/** What leaves for LangSmith about the question above: the API makes these lines and sends them. */
export function Traced({ trace, leaves }: Pick<Judged, "trace" | "leaves">) {
  if (trace.length === 0) return null; // step 1 has turned the question away
  return (
    <section className={cn(card({ variant: "quiet" }), "gap-2")} aria-label="What LangSmith gets">
      <h2 className="text-lg">What LangSmith gets</h2>
      <p>
        Times, costs, and what came out in numbers. No word of the question, and nothing that shows what it was.{" "}
        {leaves
          ? "It leaves as soon as the answer is there. If it doesn't arrive, the terminal says why."
          : "There's no key for LangSmith on this laptop, so nothing leaves."}
      </p>
      <Fold title="Look at it">
        <Table label="The trace" className="text-sm">
          <thead>
            <TableRow>
              <TableHead>Line</TableHead>
              <TableHead>What it says</TableHead>
              <TableHead>It took</TableHead>
            </TableRow>
          </thead>
          <tbody>
            {trace.map((line, n) => (
              <TableRow key={line.id}>
                <TableCell className={cn(n > 0 && "pl-5 sm:pl-10")}>{line.name}</TableCell>
                <TableCell>
                  {Object.entries({ ...line.inputs, ...line.outputs }).map(([name, given]) => (
                    <div key={name}>
                      {name}: {plain(given)}
                    </div>
                  ))}
                  {line.error && <div className="text-destructive">error: {line.error}</div>}
                </TableCell>
                <TableCell className="whitespace-nowrap tabular-nums">
                  {seconds(line).toFixed(1)} s<div>{cost(line)}</div>
                </TableCell>
              </TableRow>
            ))}
          </tbody>
        </Table>
        <p className="text-sm text-muted-foreground">
          Besides that: the number of the request, the release, the model&apos;s name, and the tokens.
        </p>
      </Fold>
    </section>
  );
}

const seconds = (line: Line) => (Date.parse(line.end_time) - Date.parse(line.start_time)) / 1000;

function cost({ extra }: Line): string {
  const paid = extra.metadata.usage_metadata?.total_cost;
  return paid ? dollars(paid) : "";
}
