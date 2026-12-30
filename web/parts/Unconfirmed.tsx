"use client";

import { useState } from "react";

import { reasonOf, sendProof } from "../lib/login.ts";
import { troubleText } from "../lib/texts.ts";
import { Button } from "../ui/button.tsx";
import { Notice } from "../ui/notice.tsx";
import { OnThisLaptop } from "./Mails.tsx";
import { Said } from "./Said.tsx";
import { useAct } from "./useAct.ts";

/** For somebody who hasn't opened the link in our mail yet. As soon as they have, this goes by itself
 *  (Frame.tsx). */
export function Unconfirmed() {
  const [sent, setSent] = useState(false);
  const { busy, trouble, act } = useAct(reasonOf);
  const send = () => {
    setSent(false);
    void act(() => sendProof().then(() => setSent(true)));
  };
  return (
    <>
      <Notice>
        <p>
          We&apos;ve sent you a mail. Its link confirms that this address is yours, and you need that before you can add
          documents.
        </p>
        <OnThisLaptop />
        <Button variant="link" disabled={busy} onClick={send}>
          Send it again
        </Button>
      </Notice>
      <Said trouble={trouble && troubleText(trouble)} />
      <p role="status" className="empty:hidden">
        {sent && "We've sent you a link."}
      </p>
    </>
  );
}
