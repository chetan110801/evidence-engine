/** For somebody who is here for the first time. After an answer, all seven steps can be seen. */
export function How() {
  return (
    <section className="part">
      <h2>How an answer is made</h2>
      <ol className="thirds">
        <li>
          <h3>1. Find</h3>
          <p>
            A small model turns your sentence into search words. <a href="https://openalex.org">OpenAlex</a>, an open
            catalogue of research, returns the papers that fit best.
          </p>
        </li>
        <li>
          <h3>2. Read</h3>
          <p>
            The model reads up to 12 abstracts. For each paper it says which side it&apos;s on, and names the sentence
            that shows it.
          </p>
        </li>
        <li>
          <h3>3. Check</h3>
          <p>
            Plain code looks for that sentence in the abstract. If it isn&apos;t there word for word, it&apos;s thrown
            away. The label is counted by code, too.
          </p>
        </li>
      </ol>
    </section>
  );
}
