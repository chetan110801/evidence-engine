/** The end of every page for visitors: what happens to a question, and how far to trust an answer. */
export function Bottom() {
  return (
    <footer className="border-t bg-muted text-sm text-soft">
      <div className="wide grid gap-x-16 gap-y-5 pt-8 pb-10 md:grid-cols-2">
        <p>
          <strong>Your question.</strong> We keep it and the answer for 30 days, without your name or address.
          OpenRouter and the company that runs the language model get the question, OpenAlex gets the search made from it.
          LangSmith shows us how long each step took, and gets none of your words.
          Please don&apos;t type anything personal.
        </p>
        <p>
          Made from abstracts. It can be wrong, and it isn&apos;t medical advice.{" "}
          <a href="https://github.com/chetan110801/evidence-engine">Source code</a>
        </p>
      </div>
    </footer>
  );
}
