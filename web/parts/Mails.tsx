"use client";

import { type FormEvent, useEffect, useState } from "react";

import { type Mail, readMails } from "../lib/lab.ts";
import { LAPTOP } from "../lib/login.ts";
import { Button, button } from "../ui/button.tsx";
import { Card } from "../ui/card.tsx";
import { Input, Label } from "../ui/field.tsx";

const ABOUT: Record<string, string> = {
  VERIFY_EMAIL: "Confirm your address",
  PASSWORD_RESET: "Choose a new password",
};

/** Only on a laptop: whoever waits for a mail there would wait for ever. */
export function OnThisLaptop() {
  if (!LAPTOP) return null;
  return (
    <p className="text-sm text-muted-foreground">
      This laptop sends no mails. The link stands <a href="/lab/#mails">in the lab</a>.
    </p>
  );
}

/** In the lab: the links that Google would send by mail. */
export function Mails() {
  const [mails, setMails] = useState<Mail[] | null>();
  const look = () => void readMails().then(setMails, () => setMails(null));
  useEffect(look, []);
  return (
    <section id="mails" aria-label="Mails" className="flex scroll-mt-4 flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
        <div>
          <h2>Mails</h2>
          <p className="text-soft">This laptop sends none. These links would stand in them.</p>
        </div>
        <Button variant="outline" onClick={look}>
          Look again
        </Button>
      </div>
      <div role="status">
        {mails === null && <p className="text-soft">There&apos;s no login on this laptop right now. It needs Docker.</p>}
        {mails?.length === 0 && <p className="text-soft">None yet. Sign up, and the first one comes.</p>}
      </div>
      {!!mails?.length && (
        <Card className="gap-0 py-1">
          <ul>
            {mails.map(({ to, about, link }) => (
              <li key={link} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-b py-3 last:border-b-0">
                <span>
                  <strong>{ABOUT[about] ?? about}</strong>
                  <span className="block text-sm text-muted-foreground">to {to}</span>
                </span>
                {about === "PASSWORD_RESET" ? (
                  <NewPassword link={link} />
                ) : (
                  <a href={link} target="_blank" rel="noreferrer" className={button({ variant: "outline" })}>
                    Open the link
                  </a>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </section>
  );
}

/** Google has a page of its own behind this link. Its stand-in on the laptop hasn't. */
function NewPassword({ link }: { link: string }) {
  const [said, setSaid] = useState("");
  async function change(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const password = String(new FormData(event.currentTarget).get("password"));
    // If it worked, the stand-in leads on to our start page. Nobody has to go there.
    const address = `${link}&newPassword=${encodeURIComponent(password)}`;
    const answer = await fetch(address, { redirect: "manual" }).catch(() => undefined);
    setSaid(answer?.type === "opaqueredirect" ? "Done. Now log in with it." : "This link doesn't work any more.");
  }
  if (said) return <p role="status">{said}</p>;
  return (
    <form className="flex flex-wrap items-end gap-2.5" onSubmit={change}>
      <Label className="flex flex-col gap-1.5">
        New password
        <Input name="password" type="password" autoComplete="new-password" required minLength={8} className="font-normal" />
      </Label>
      <Button type="submit" variant="outline">
        Change it
      </Button>
    </form>
  );
}
