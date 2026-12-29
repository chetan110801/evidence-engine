import type { KeyboardEvent, MouseEvent, Ref } from "react";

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
      className={note && !small ? "ask large" : "ask"}
      onSubmit={(event) => {
        event.preventDefault();
        onAsk();
      }}
    >
      <label htmlFor="text" className={small ? "hidden" : undefined}>
        A question or a claim
      </label>
      <div>
        <textarea
          id="text"
          rows={1}
          required
          maxLength={500}
          readOnly={busy}
          placeholder="Speaking two languages delays dementia"
          value={text}
          onChange={(event) => onText(event.target.value)}
          onKeyDown={key}
        />
        {note && !small && <span className="small quiet">{note}</span>}
        <button type="button" className={busy ? "button" : "button first"} onClick={press}>
          {busy ? "Stop" : "Ask"}
        </button>
      </div>
    </form>
  );
}
