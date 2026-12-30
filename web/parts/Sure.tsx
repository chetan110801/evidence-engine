import { type ReactNode, useEffect, useState } from "react";

import { troubleText } from "../lib/texts.ts";
import { Button } from "../ui/button.tsx";
import { Card } from "../ui/card.tsx";
import { Said } from "./Said.tsx";

const focus = (title: HTMLElement | null) => title?.focus();

type Props = {
  title: string;
  under?: "h2" | "h3";
  children: ReactNode; // what goes with it
  busy: boolean;
  trouble: string;
  onYes: () => void;
  onNo: () => void;
};

/** Before something goes for good. The keyboard moves here, and back to where it was if they keep it. */
export function Sure({ title, under: Title = "h2", children, busy, trouble, onYes, onNo }: Props) {
  const [before] = useState(() => document.activeElement);
  useEffect(() => () => void (before instanceof HTMLElement && before.isConnected && before.focus()), [before]);
  return (
    <Card role="group" aria-label={title}>
      <Title ref={focus} tabIndex={-1} className="text-lg font-semibold outline-none">
        {title}
      </Title>
      <p className="text-soft">{children}</p>
      <Said trouble={trouble && troubleText(trouble)} />
      <div className="flex flex-wrap gap-2.5">
        <Button
          variant="outline"
          disabled={busy}
          className="border-destructive text-destructive hover:not-disabled:border-destructive hover:not-disabled:bg-destructive-soft"
          onClick={onYes}
        >
          Yes, delete it
        </Button>
        <Button variant="outline" onClick={onNo}>
          Keep it
        </Button>
      </div>
    </Card>
  );
}
