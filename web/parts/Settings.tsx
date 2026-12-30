"use client";

import { CircleCheck } from "lucide-react";
import { useState } from "react";

import { reasonOf, sendNewPassword, sendProof } from "../lib/login.ts";
import { troubleText } from "../lib/texts.ts";
import { Button } from "../ui/button.tsx";
import { Notice } from "../ui/notice.tsx";
import { useMine } from "./Frame.tsx";
import { OnThisLaptop } from "./Mails.tsx";
import { Said } from "./Said.tsx";

export function Settings() {
  const { person, leave } = useMine();
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [trouble, setTrouble] = useState("");

  async function act(work: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setTrouble("");
    setSent(false);
    await work().catch((error) => setTrouble(troubleText(reasonOf(error))));
    setBusy(false);
  }
  const send = (work: () => Promise<void>) => () => act(() => work().then(() => setSent(true)));

  return (
    <>
      <h1>Settings</h1>
      <section className="flex flex-col gap-4">
        <h2>Account</h2>
        <p className="flex flex-wrap items-center gap-x-2.5">
          {person.mail}
          {person.confirmed && (
            <span className="flex items-center gap-1.5 text-sm text-good">
              <CircleCheck aria-hidden="true" className="size-4.5" />
              Confirmed
            </span>
          )}
        </p>
        {!person.confirmed && (
          <Notice>
            <p>
              We&apos;ve sent you a mail. Its link confirms that this address is yours, and you need that before you can add
              documents.
            </p>
            <OnThisLaptop />
            <Button variant="link" disabled={busy} onClick={send(sendProof)}>
              Send it again
            </Button>
          </Notice>
        )}
        <div className="flex flex-wrap gap-2.5">
          {person.password && (
            <Button variant="outline" disabled={busy} onClick={send(() => sendNewPassword(person.mail))}>
              Change password
            </Button>
          )}
          <Button variant="outline" disabled={busy} onClick={() => act(leave)}>
            Log out
          </Button>
        </div>
        <Said trouble={trouble} />
        <div role="status" className="empty:hidden">
          {sent && (
            <>
              <p>We&apos;ve sent you a link.</p>
              {person.confirmed && <OnThisLaptop />}
            </>
          )}
        </div>
      </section>
    </>
  );
}
