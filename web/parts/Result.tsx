import { useEffect, useRef, useState } from "react";

import type { Answer, Shown } from "../lib/api.ts";
import type { Judged as Verdicts } from "../lib/lab.ts";
import { funnel, groups, pieces, sideOf } from "../lib/papers.ts";
import { dollars, large, spent } from "../lib/steps.ts";
import { caption, headline, savedText, WARNING } from "../lib/texts.ts";
import { Behind, type Tab } from "./Behind.tsx";
import { Clock } from "./Clock.tsx";
import { Judged } from "./Judged.tsx";
import { EmptySquares, PaperItem, Squares, ToPaper } from "./Papers.tsx";
import { Progress, Timeline } from "./Steps.tsx";
import { Wrong } from "./Wrong.tsx";

type Props = {
  shown: Shown;
  busy: boolean;
  awake: boolean; // the API has said that it's there
  first?: Tab; // which tab is open at the start
  judged?: Verdicts; // only in the lab
};

/** One question: first what happens, then the conclusion, its reasons, and what's behind them.
 *  React writes every word as text, so no paper and no model can bring its own HTML. */
export function Result({ shown, busy, awake, first, judged }: Props) {
  const { papers, answer, problem } = shown;
  const [tab, setTab] = useState<Tab | undefined>(first);
  const [all, setAll] = useState(false); // also the papers that are folded away at first
  const [place, setPlace] = useState<{ id: string; scroll: boolean }>();
  const title = useRef<HTMLHeadingElement>(null);
  const saved = !!shown.by;

  useEffect(() => {
    // The link to a saved answer may stand far below. The answer begins at the top.
    if (!saved) return;
    window.scrollTo(0, 0);
    title.current?.focus({ preventScroll: true });
  }, [saved]);

  useEffect(() => {
    // Only now is it drawn. Before the press, it may have been folded away.
    const part = place && document.getElementById(place.id);
    part?.focus({ preventScroll: true });
    if (place?.scroll) part?.scrollIntoView({ block: "center" });
  }, [place]);

  function goTo(paper: number, scroll = true) {
    setTab(sideOf(shown, paper) === "rest" ? "rest" : "evidence");
    setAll(true);
    setPlace({ id: `paper-${paper}`, scroll });
  }

  function goToSteps() {
    setTab("steps");
    setPlace({ id: "every-step", scroll: true });
  }

  return (
    <>
      <section className="result" aria-label="Result">
        <div className="said">
          <div>
            <h1 className="asked" ref={title} tabIndex={-1}>
              {shown.text}
            </h1>
            <p role="status" className="big">
              {headline(shown, busy, awake)}
            </p>
            {busy && (
              <p className="narrow small quiet time">
                Step {Math.min(7, shown.steps.length + 1)} of 7, <Clock shown={shown} plus={spent(shown, "seconds")} />{" "}
                seconds so far
              </p>
            )}
            {shown.by && <p className="small quiet">{savedText(shown.by)}</p>}
          </div>
          {busy && !papers && <EmptySquares />}
          {papers && <Squares groups={groups(shown, busy)} go={answer && goTo} />}
          <p className={problem ? undefined : "small quiet"}>{caption(shown, busy)}</p>
          {papers?.incomplete && (
            <p className="small quiet">The search ran out of time: some papers may be missing.</p>
          )}
          {answer && <Sentences shown={shown} answer={answer} go={goTo} />}
          {!answer && papers && (
            <ol className="papers two">
              {papers.papers.map((paper) => (
                <PaperItem key={paper.n} paper={paper} />
              ))}
            </ol>
          )}
        </div>
        {answer ? <Funnel shown={shown} goToSteps={goToSteps} /> : <Progress shown={shown} busy={busy} />}
      </section>

      {judged && <Judged judged={judged} />}
      {papers && answer && (
        <Behind
          shown={shown}
          papers={papers}
          answer={answer}
          tab={tab}
          all={all}
          refused={judged?.dropped}
          open={setTab}
          goTo={goTo}
        />
      )}
      {answer && <Wrong shown={shown} answer={answer.request_id} />}
      {problem && shown.steps.length > 0 && (
        <section className="part">
          <h2>How far it got</h2>
          <Timeline shown={shown} />
        </section>
      )}
    </>
  );
}

/** The answer in a few sentences, with the numbers of the papers behind them. */
function Sentences({ shown, answer, go }: { shown: Shown; answer: Answer; go: (paper: number) => void }) {
  return (
    <>
      {answer.sentences.length > 0 && (
        <div className="sentences">
          {answer.sentences.map((sentence) => (
            <p key={sentence.text}>
              {pieces(sentence).map((piece, at) =>
                typeof piece === "string" ? (
                  piece
                ) : (
                  <span key={at} className="sources">
                    {piece.map((n) => (
                      <ToPaper key={n} n={n} side={sideOf(shown, n)} look="source" go={go} />
                    ))}
                  </span>
                ),
              )}
            </p>
          ))}
        </div>
      )}
      <p className="notice">{WARNING}</p>
    </>
  );
}

/** From many papers to a few quotes, in numbers. */
function Funnel({ shown, goToSteps }: { shown: Shown; goToSteps: () => void }) {
  const { title, rows } = funnel(shown);
  const seconds = spent(shown, "seconds"); // a sample written by hand took no time
  return (
    <aside className="side" aria-label="From papers to quotes">
      <h2>{title}</h2>
      {rows.length > 0 && (
        <dl className="funnel">
          {rows.map(([n, text]) => (
            <div key={text}>
              <dt className="number">{large(n)}</dt>
              <dd>{text}</dd>
            </div>
          ))}
        </dl>
      )}
      <div className="foot">
        {seconds > 0 && (
          <span className="small time">
            {seconds.toFixed(1)} seconds, {dollars(spent(shown, "cost"))}
          </span>
        )}
        <button className="link" onClick={goToSteps}>
          See every step
        </button>
      </div>
    </aside>
  );
}
