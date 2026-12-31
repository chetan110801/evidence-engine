import { cn } from "cn";
import { ArrowLeft, X } from "lucide-react";
import {
  type ReactNode,
  type RefObject,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";

import { oneDocument, type OpenDocument } from "../lib/documents.ts";
import { type Block, layout, type Part } from "../lib/layout.ts";
import type { Proof, Spot } from "../lib/own.ts";
import { openText, placeText } from "../lib/texts.ts";
import { Button } from "../ui/button.tsx";
import { Sheet, SheetContent } from "../ui/sheet.tsx";
import { Into } from "./Frame.tsx";
import { Said } from "./Said.tsx";
import { ICON } from "./Side.tsx";
import { reasonFor } from "./useAct.ts";

/** Where a document is opened. With the letters of a quote, these are yellow. */
export type Place = Spot & Partial<Pick<Proof, "start" | "end">>;

type Props = {
  open: Place[];
  here: string; // the document that is seen
  nameOf: (spot: Spot) => string;
  onTurn: (document: string) => void;
  onPut: (document: string) => void; // away with this one
  onClose: () => void;
  back: RefObject<Element | null>; // where the keyboard goes afterwards
};

/** The documents that an answer has led to. On a wide screen they stand beside it, on a small one above it. */
export function Beside({ open, here, nameOf, onTurn, onPut, onClose, back }: Props) {
  const wide = useWide();
  const inside = (
    <>
      <div className="flex min-h-16 shrink-0 items-end gap-1 overflow-x-auto px-3 pt-3">
        <button type="button" aria-label="Back to the answer" className={cn(ICON.plain, "mb-0.5 lg:hidden")} onClick={onClose}>
          <ArrowLeft aria-hidden="true" />
        </button>
        {open.map((one) => (
          <div
            key={one.document}
            data-here={one.document === here || undefined}
            className="flex shrink items-center rounded-t-xl border border-b-0 border-transparent text-soft data-here:shrink-0 data-here:border-border data-here:bg-card data-here:font-semibold data-here:text-foreground max-lg:data-here:max-w-[calc(100%-3.5rem)]"
          >
            <button
              type="button"
              aria-pressed={one.document === here}
              className="min-h-12 truncate pl-4 text-left hover:text-foreground"
              onClick={() => onTurn(one.document)}
            >
              {nameOf(one)}
            </button>
            <button
              type="button"
              aria-label={`Close ${nameOf(one)}`}
              className={cn(ICON.plain, "w-10 hover:bg-transparent")}
              onClick={() => onPut(one.document)}
            >
              <X aria-hidden="true" />
            </button>
          </div>
        ))}
      </div>
      {open.map((one) => (
        <Leaf key={one.document} place={one} name={nameOf(one)} hidden={one.document !== here} led={wide} />
      ))}
    </>
  );

  useEffect(() => {
    // The sheet does this by itself.
    if (wide) return () => void (back.current instanceof HTMLElement && back.current.focus());
  }, [wide, back]);

  if (!wide) {
    return (
      <Sheet open onOpenChange={onClose}>
        <SheetContent label="Documents" className="w-full max-w-none" finalFocus={back as RefObject<HTMLElement | null>}>
          {inside}
        </SheetContent>
      </Sheet>
    );
  }
  return (
    <Into place="beside">
      <aside
        aria-label="Documents"
        className="sticky top-0 flex h-screen w-[38vw] max-w-176 shrink-0 flex-col border-l bg-muted"
        onKeyDown={(event) => event.key === "Escape" && onClose()}
      >
        {inside}
      </aside>
    </Into>
  );
}

const SIDES = "px-[clamp(2.5rem,4vw,3.25rem)]"; // the numbers of the pages stand in there

type LeafProps = { place: Place; name: string; hidden: boolean; led: boolean };

/** One document around one place, or all of it. `led`: the keyboard is led here, too. */
function Leaf({ place, name, hidden, led }: LeafProps) {
  const { document, place: at, start, end } = place;
  const [found, setFound] = useState<OpenDocument>();
  const [whole, setWhole] = useState(false);
  const [trouble, setTrouble] = useState("");
  const paper = useRef<HTMLDivElement>(null);
  const title = useId();
  const there = found?.pieces.some((piece) => piece.place === at) ?? false;
  const complete = found?.pieces.length === found?.length;

  useEffect(() => {
    if (there && (complete || !whole)) return;
    let over = false;
    setTrouble("");
    oneDocument(document, whole ? undefined : at).then(
      (one) => over || setFound(one),
      (error) => over || setTrouble(reasonFor(error)),
    );
    return () => void (over = true);
  }, [document, at, whole, there, complete]);

  useLayoutEffect(() => {
    // Not `scrollIntoView`: that would also move the answer beside it.
    const box = paper.current;
    const wanted = box?.querySelector("mark, [data-wanted]");
    if (hidden || !box || !wanted) return;
    box.scrollTop += wanted.getBoundingClientRect().top - box.getBoundingClientRect().top - box.clientHeight / 4;
  }, [found, place, hidden]);

  useEffect(() => {
    if (led && !hidden) paper.current?.focus({ preventScroll: true });
  }, [place, hidden, led]);

  const yellow = start === undefined || end === undefined ? undefined : { place: at, start, end };
  const blocks = found && there ? layout(found.pieces, yellow) : [];
  const wanted = yellow ? undefined : blocks.find((block) => block.place === at);
  const where = placeText(place);
  return (
    <div hidden={hidden} className="flex min-h-0 flex-1 flex-col border-t bg-card wrap-anywhere">
      <div className={cn(SIDES, "border-b text-sm text-muted-foreground")}>
        <div className="mx-auto flex min-h-13 max-w-140 items-center justify-between gap-4 py-1">
          <h2 id={title} className="text-sm font-normal tracking-normal">
            <span className={cn(where && "sr-only")}>
              {name}
              {where && ", "}
            </span>
            {where}
          </h2>
          {there && !complete && (
            <Button variant="link" className="text-sm" disabled={whole && !trouble} onClick={() => setWhole(true)}>
              Whole document
            </Button>
          )}
        </div>
      </div>
      <div
        ref={paper}
        role="region"
        aria-labelledby={title}
        tabIndex={0} // so that the arrow keys scroll it
        className={cn(SIDES, "flex-1 overflow-y-auto pt-6 pb-12 focus-visible:-outline-offset-3")}
      >
        <div className="mx-auto flex max-w-140 flex-col gap-4.5">
          <Said trouble={trouble && openText(trouble)} />
          {!blocks.length && !trouble && (
            <p role="status" className="text-muted-foreground">
              One moment
            </p>
          )}
          {blocks.map((block, n) => (
            <Drawn key={n} block={block} wanted={block === wanted} />
          ))}
        </div>
      </div>
    </div>
  );
}

/** A heading, a paragraph or a table. */
function Drawn({ block: { kind, level, rows }, wanted }: { block: Block; wanted: boolean }) {
  const mark = wanted ? { "data-wanted": true } : {};
  if (kind === "table") {
    return (
      <div {...mark} tabIndex={0} role="region" aria-label="Table" className="overflow-x-auto wrap-normal">
        <table className="text-sm">
          <tbody>
            {rows.map((cells, n) => (
              <tr key={n} className="border-t first:border-t-0">
                {cells.map((parts, m) => (
                  <td key={m} dir="auto" className="relative max-w-72 min-w-12 px-2 py-1.5 align-top first:pl-0">
                    <Words parts={parts} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }
  const [[parts]] = rows as [[Part[]]];
  if (kind === "heading") {
    return (
      <h3 {...mark} dir="auto" className={cn("relative mt-2 font-serif font-semibold", level === 1 && "text-lg")}>
        <Words parts={parts} />
      </h3>
    );
  }
  return (
    <p {...mark} dir="auto" className="relative font-serif text-[1.0625rem]/[1.72] whitespace-pre-line">
      <Words parts={parts} />
    </p>
  );
}

/** Where a page begins, its number stands in the margin. */
function Words({ parts }: { parts: Part[] }): ReactNode {
  return parts.map(({ text, yellow, page }, n) => (
    <span key={n}>
      {page !== undefined && (
        <span aria-hidden="true" data-page={page} className="absolute -left-9 w-7 text-right font-sans text-xs leading-7 text-muted-foreground select-none">
          p.&#8239;{page}
        </span>
      )}
      {yellow ? <mark>{text}</mark> : text}
    </span>
  ));
}

const WIDE = "(min-width: 64rem)"; // what Tailwind calls "lg"

function listen(tell: () => void) {
  const query = matchMedia(WIDE);
  query.addEventListener("change", tell);
  return () => query.removeEventListener("change", tell);
}

const useWide = () => useSyncExternalStore(listen, () => matchMedia(WIDE).matches);
