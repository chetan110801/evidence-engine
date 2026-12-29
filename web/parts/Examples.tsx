import { EXAMPLES } from "../lib/examples.ts";
import { sides, sidesText } from "../lib/papers.ts";

/** Answers that we saved. Each one is a link with an address of its own, so it can be shared. */
export function Examples() {
  return (
    <section className="part" aria-labelledby="saved">
      <div className="heading">
        <h2 id="saved">Already answered</h2>
        <p className="small quiet">We saved these answers, so they open at once.</p>
      </div>
      <ul className="saved">
        {EXAMPLES.map((one) => (
          <li key={one.text}>
            <a href={`#${one.answer.request_id}`}>
              <strong>{one.text}</strong>
              <span>{one.answer.label ?? "A question: no label"}</span>
              <span className="patches" aria-hidden="true">
                {sides(one).map(({ side, papers }) => papers.map((n) => <span key={n} className={`patch ${side}`} />))}
              </span>
              <span className="small quiet">{sidesText(one)}</span>
            </a>
          </li>
        ))}
      </ul>
    </section>
  );
}
