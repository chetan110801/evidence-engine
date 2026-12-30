import { cn } from "cn";
import { ArrowUp, Square } from "lucide-react";
import { type KeyboardEvent, type MouseEvent, type Ref, useEffect, useRef, useState } from "react";

import { Button } from "../ui/button.tsx";
import { Label } from "../ui/field.tsx";

type Props = {
  text: string;
  busy: boolean;
  small?: boolean; // something has been asked, so everybody knows what the box is for
  note?: string; // what a visitor wants to know before the first question
  box: Ref<HTMLFormElement>;
  onText: (text: string) => void;
  onAsk: () => void;
  onStop: () => void;
};

/** One line that grows with its text. Enter asks, Shift and Enter begin a new line. */
export function AskBox({ text, busy, small, note, box, onText, onAsk, onStop }: Props) {
  const large = !!note && !small; // before the first question, it's the largest thing to press
  const field = useRef<HTMLTextAreaElement>(null);

  // On a slow phone, people type before our code runs. What stands there by then counts, too.
  const [ready, setReady] = useState(false);
  useEffect(() => {
    setReady(true);
    if (field.current?.value) onText(field.current.value);
  }, []);

  function key(event: KeyboardEvent<HTMLTextAreaElement>) {
    // While a Japanese or Chinese word is being put together, Enter only finishes the word.
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    if (!busy) event.currentTarget.form?.requestSubmit(); // the browser says so if it's empty
  }

  // One button for both. Two would change places under the pointer, and the browser would count one
  // press for both of them. For the same reason, the second press of a double click doesn't count.
  function press(event: MouseEvent<HTMLButtonElement>) {
    if (event.detail > 1) return;
    if (busy) onStop();
    else event.currentTarget.form?.requestSubmit();
  }
  return (
    <form
      ref={box}
      className="flex flex-col gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        onAsk();
      }}
    >
      <Label htmlFor="text" className={cn(small && "sr-only")}>
        A question or a claim
      </Label>
      <div
        className={cn(
          "flex items-end gap-2 rounded-2xl border border-input bg-card p-2 pl-4 shadow-soft transition-colors",
          "has-[textarea:focus-visible]:border-primary has-[textarea:focus-visible]:ring-3 has-[textarea:focus-visible]:ring-primary/30",
          large && "flex-wrap items-center p-3 pl-5 shadow-lifted",
        )}
      >
        <textarea
          ref={field}
          id="text"
          rows={1}
          required
          maxLength={500}
          readOnly={busy}
          placeholder="Speaking two languages delays dementia"
          className={cn(
            "field-sizing-content max-h-44 flex-1 resize-none py-2.5 text-lg/6 outline-none read-only:text-soft",
            large && "min-h-20 basis-full text-xl/7",
          )}
          value={text}
          onChange={(event) => onText(event.target.value)}
          onKeyDown={key}
        />
        {large && <span className="flex-1 text-sm text-muted-foreground">{note}</span>}
        <Button
          variant={busy ? "outline" : "default"}
          className="min-w-24 transition-none"
          disabled={!ready}
          onClick={press}
        >
          {busy ? <Square className="size-3.5 fill-current" /> : <ArrowUp />}
          {busy ? "Stop" : "Ask"}
        </Button>
      </div>
    </form>
  );
}
