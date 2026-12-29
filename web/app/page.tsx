import { Engine } from "../parts/Engine.tsx";
import { How } from "../parts/How.tsx";
import { Sample } from "../parts/Sample.tsx";
import { Top } from "../parts/Top.tsx";

export default function Page() {
  return (
    <>
      <Top />
      <main className="wide">
        <Engine
          intro={
            <div className="part">
              <h1>What do research papers say about it?</h1>
              <p className="lead">You get a short answer, and the exact sentence from every paper behind it.</p>
            </div>
          }
          note="Free, no sign-up. About 8 seconds."
          beside={<Sample />}
          below={<How />}
        />
      </main>
      <footer className="bottom">
        <div className="wide">
          <p>
            <strong>Your question.</strong> We keep it and the answer for 30 days, without your name or address.
            OpenRouter and the company that runs the language model get the question, OpenAlex gets the search made from
            it. Please don&apos;t type anything personal.
          </p>
          <p>
            Made from abstracts. It can be wrong, and it isn&apos;t medical advice.{" "}
            <a href="https://github.com/chetan110801/evidence-engine">Source code</a>
          </p>
        </div>
      </footer>
    </>
  );
}
