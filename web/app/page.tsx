import { Engine } from "../parts/Engine.tsx";

export default function Page() {
  return (
    <main>
      <header>
        <h1>Evidence Engine</h1>
        <p>What do research papers say about it? You get a short answer and the exact sentence from each paper.</p>
      </header>
      <Engine />
      <footer>
        <h2>Your question</h2>
        <p>
          We keep the question and the answer for 30 days, without your name or address. OpenRouter and the
          company that runs the language model get the question, OpenAlex gets the search made from it. Please
          don&apos;t type anything personal.
        </p>
        <p>
          Papers: <a href="https://openalex.org">OpenAlex</a>. This is not medical advice.
        </p>
      </footer>
    </main>
  );
}
