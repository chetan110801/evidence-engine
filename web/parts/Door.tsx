"use client";

import { LockKeyhole } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";

import { ACCOUNTS, logIn, reasonOf, sendNewPassword, signUp, watch, withGoogle } from "../lib/login.ts";
import { next } from "../lib/projects.ts";
import { troubleText } from "../lib/texts.ts";
import { Button } from "../ui/button.tsx";
import { Card } from "../ui/card.tsx";
import { Input, Label } from "../ui/field.tsx";
import { Logo } from "./Logo.tsx";
import { OnThisLaptop } from "./Mails.tsx";
import { Said } from "./Said.tsx";

type Step = "door" | "lost" | "sent";
type Work = (mail: string, password: string) => Promise<string | void>;

/** A new form has taken the place of another one: whoever listens to the page hears its title. */
const focus = (title: HTMLElement | null) => title?.focus();

/** Sign up, log in, or get a new password. Google's Firebase checks all of it (lib/login.ts). */
export function Door({ fresh }: { fresh?: boolean }) {
  const [step, setStep] = useState<Step>("door");
  const [mail, setMail] = useState(""); // for the next form
  const [busy, setBusy] = useState(false);
  const [trouble, setTrouble] = useState("");
  // On a slow phone, people see the page before our code runs. Until then nothing can be pressed.
  const [ready, setReady] = useState(false);
  const field = useRef<HTMLInputElement>(null);
  const pressed = useRef(false);
  const router = useRouter();

  // Whoever is logged in already has nothing to do here.
  useEffect(() => {
    if (!ACCOUNTS) return location.replace("/"); // no link leads here then
    const go = (person: unknown) => {
      if (person && !pressed.current) router.replace(next(location.search, location.origin));
    };
    setReady(true);
    return watch(go, () => undefined, true); // if Firebase can't be reached, they learn it when they press
  }, [router]);

  /** Returns where to go afterwards, or nothing if they stay here. */
  async function act(work: () => Promise<string | void>) {
    if (busy) return;
    pressed.current = true;
    setBusy(true);
    setTrouble("");
    try {
      const place = await work();
      if (place) return router.replace(place); // still busy, until the next page is there
    } catch (error) {
      setTrouble(troubleText(reasonOf(error)));
    }
    setBusy(false);
  }

  // The fields keep their text themselves, and it is read here. So it doesn't matter who wrote it, or
  // when: a password manager is often faster than our code.
  const submit = (work: Work) => (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const written = new FormData(event.currentTarget);
    void act(() => work(String(written.get("mail")), String(written.get("password"))));
  };

  /** To another form. The address that they have written goes along. */
  function turn(to: Step) {
    setMail(field.current?.value ?? mail);
    setTrouble("");
    setStep(to);
  }

  const address = (
    <Field name="mail" label="E-mail">
      <Input
        ref={field}
        id="mail"
        name="mail"
        type="email"
        required
        autoComplete={fresh ? "email" : "username"}
        autoFocus={step === "lost"}
        defaultValue={mail}
      />
    </Field>
  );

  return (
    <main className="items-center justify-center gap-5 px-4 py-8">
      <Logo />
      <div className="w-full max-w-102">
        <Card className="gap-4.5 rounded-2xl p-[clamp(1.375rem,5vw,2rem)]">
          {step === "door" && (
            <>
              <Title moved={!!mail}>{fresh ? "Create your account" : "Log in"}</Title>
              <Button
                variant="outline"
                disabled={busy || !ready}
                onClick={() =>
                  act(async () => ((await withGoogle()) ? "/new/" : next(location.search, location.origin)))
                }
              >
                <GoogleSign />
                Continue with Google
              </Button>
              <p className="flex items-center gap-3.5 text-sm text-muted-foreground before:h-px before:flex-1 before:bg-border after:h-px after:flex-1 after:bg-border">
                or
              </p>
              <form
                method="post" // a password must never stand in an address, whoever sends this form
                className="flex flex-col gap-4.5"
                onSubmit={submit(async (mail, password) => {
                  if (fresh) await signUp(mail, password);
                  else await logIn(mail, password);
                  return fresh ? "/new/" : next(location.search, location.origin);
                })}
              >
                {address}
                <Field name="password" label="Password" hint={fresh && "At least 8 characters"}>
                  <Input
                    id="password"
                    name="password"
                    type="password"
                    required
                    minLength={fresh ? 8 : undefined}
                    autoComplete={fresh ? "new-password" : "current-password"}
                    aria-describedby={fresh ? "password-hint" : undefined}
                  />
                </Field>
                <Said trouble={trouble} />
                <Button type="submit" disabled={busy || !ready}>
                  {busy ? "One moment" : fresh ? "Sign up" : "Log in"}
                </Button>
              </form>
              <div className="flex flex-col items-center text-sm text-muted-foreground">
                {!fresh && (
                  <Button variant="link" className="text-sm" disabled={!ready} onClick={() => turn("lost")}>
                    Forgot your password?
                  </Button>
                )}
                <p>
                  {fresh ? "You have an account? " : "New here? "}
                  <Link href={fresh ? "/login/" : "/signup/"}>{fresh ? "Log in" : "Sign up"}</Link>
                </p>
              </div>
            </>
          )}

          {step === "lost" && (
            <form
              className="flex flex-col gap-4.5"
              onSubmit={submit(async (mail) => {
                // Firebase says no more than we do here, whether there's an account or not.
                await sendNewPassword(mail);
                turn("sent");
              })}
            >
              <Title>A new password</Title>
              <p className="text-soft">We send you a link. With it, you choose a new one.</p>
              {address}
              <Said trouble={trouble} />
              <Button type="submit" disabled={busy}>
                {busy ? "One moment" : "Send the link"}
              </Button>
              <Button variant="link" className="self-center" onClick={() => turn("door")}>
                Back
              </Button>
            </form>
          )}

          {step === "sent" && (
            <>
              <Title moved>Look into your mailbox</Title>
              <p className="text-soft">
                If there&apos;s an account with this address, a link is on its way. It works for one hour.
              </p>
              <OnThisLaptop />
              <Button variant="outline" onClick={() => turn("door")}>
                Back to log in
              </Button>
            </>
          )}
        </Card>
      </div>
      <p className="flex items-center gap-2 text-sm text-muted-foreground">
        <LockKeyhole aria-hidden="true" className="size-4.5 shrink-0" />
        No other account can open your documents.
      </p>
    </main>
  );
}

function Title({ moved, children }: { moved?: boolean; children: ReactNode }) {
  return (
    <h1 ref={moved ? focus : undefined} tabIndex={-1} className="text-[1.625rem] outline-none">
      {children}
    </h1>
  );
}

function Field({ name, label, hint, children }: { name: string; label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={name}>{label}</Label>
      {children}
      {hint && (
        <p id={`${name}-hint`} className="text-sm text-muted-foreground">
          {hint}
        </p>
      )}
    </div>
  );
}

/** Google wants its sign on this button, in these colours. */
function GoogleSign() {
  return (
    <svg viewBox="0 0 48 48" aria-hidden="true">
      <path
        fill="#EA4335"
        d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"
      />
      <path
        fill="#4285F4"
        d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"
      />
      <path
        fill="#FBBC05"
        d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"
      />
      <path
        fill="#34A853"
        d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"
      />
    </svg>
  );
}
