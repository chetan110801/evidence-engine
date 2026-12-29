import { BookOpenText, Search, ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";

/** For somebody who is here for the first time. After an answer, all seven steps can be seen. */
export function How() {
  return (
    <section className="flex flex-col gap-5">
      <h2>How an answer is made</h2>
      <ol className="grid gap-x-10 gap-y-7 md:grid-cols-3">
        <Part sign={<Search />} title="1. Find">
          A small model turns your sentence into search words. <a href="https://openalex.org">OpenAlex</a>, an open
          catalogue of research, returns the papers that fit best.
        </Part>
        <Part sign={<BookOpenText />} title="2. Read">
          The model reads up to 12 abstracts. For each paper it says which side it&apos;s on, and names the sentence
          that shows it.
        </Part>
        <Part sign={<ShieldCheck />} title="3. Check">
          Plain code looks for that sentence in the abstract. If it isn&apos;t there word for word, it&apos;s thrown
          away. The label is counted by code, too.
        </Part>
      </ol>
    </section>
  );
}

function Part({ sign, title, children }: { sign: ReactNode; title: string; children: ReactNode }) {
  return (
    <li className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1">
      <span
        aria-hidden="true"
        className="row-span-2 grid size-10 place-items-center rounded-lg border bg-card text-primary shadow-soft [&>svg]:size-5"
      >
        {sign}
      </span>
      <h3>{title}</h3>
      <p className="text-soft">{children}</p>
    </li>
  );
}
