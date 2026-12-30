"use client";

import { CircleCheck } from "lucide-react";
import { useState } from "react";

import { reasonOf, sendNewPassword } from "../lib/login.ts";
import { troubleText } from "../lib/texts.ts";
import { Button } from "../ui/button.tsx";
import { useMine } from "./Frame.tsx";
import { OnThisLaptop } from "./Mails.tsx";
import { Said } from "./Said.tsx";
import { Unconfirmed } from "./Unconfirmed.tsx";
import { useAct } from "./useAct.ts";

export function Settings() {
  const { person, leave } = useMine();
  const [sent, setSent] = useState(false);
  const { busy, trouble, act } = useAct(reasonOf);

  const change = () => {
    setSent(false);
    void act(() => sendNewPassword(person.mail).then(() => setSent(true)));
  };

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
        {!person.confirmed && <Unconfirmed />}
        <div className="flex flex-wrap gap-2.5">
          {person.password && (
            <Button variant="outline" disabled={busy} onClick={change}>
              Change password
            </Button>
          )}
          <Button variant="outline" disabled={busy} onClick={() => act(leave)}>
            Log out
          </Button>
        </div>
        <Said trouble={trouble && troubleText(trouble)} />
        <div role="status" className="empty:hidden">
          {sent && (
            <>
              <p>We&apos;ve sent you a link.</p>
              <OnThisLaptop />
            </>
          )}
        </div>
      </section>
    </>
  );
}
