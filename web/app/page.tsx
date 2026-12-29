import { Bottom } from "../parts/Bottom.tsx";
import { Engine } from "../parts/Engine.tsx";
import { How } from "../parts/How.tsx";
import { Sample } from "../parts/Sample.tsx";
import { Top } from "../parts/Top.tsx";

export default function Page() {
  return (
    <>
      <Top here="Ask" />
      <main className="wide">
        <Engine
          intro={
            <div className="flex flex-col gap-4">
              <h1 className="max-w-[20ch] text-[clamp(2rem,4.8vw,3.375rem)] leading-[1.08]">
                What do research papers say about it?
              </h1>
              <p className="max-w-[44ch] text-xl/8 text-soft">
                You get a short answer, and the exact sentence from every paper behind it.
              </p>
            </div>
          }
          note="Free, no sign-up. About 8 seconds."
          beside={<Sample />}
          below={<How />}
        />
      </main>
      <Bottom />
    </>
  );
}
