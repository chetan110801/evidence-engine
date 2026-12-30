import { cn } from "cn";

import { ACCOUNTS } from "../lib/login.ts";
import { button } from "../ui/button.tsx";
import { Logo } from "./Logo.tsx";

type Place = "Ask" | "Quality" | "Lab";

const PLACES = [
  ["Ask", "/"],
  ["Quality", "/quality/"],
];
const ON_A_LAPTOP = [
  ["Lab", "/lab/"],
  ["Repair agent", "http://localhost:4000"],
];
const LINK =
  "flex h-9 items-center rounded-lg px-3 font-medium text-muted-foreground no-underline transition-colors hover:text-foreground aria-[current=page]:bg-muted aria-[current=page]:text-foreground";

/** The top of every page that needs no account: where am I, and where else can I go? */
export function Top({ here }: { here: Place }) {
  return (
    <header className="border-b bg-card">
      <div className="wide flex flex-wrap items-center gap-x-5 py-2">
        <Logo />
        <nav aria-label="Pages" className={cn("flex flex-wrap gap-1", ACCOUNTS && "max-sm:order-last max-sm:w-full")}>
          {[...PLACES, ...(here === "Lab" ? ON_A_LAPTOP : [])].map(([name, address]) => (
            <a key={name} href={address} aria-current={name === here ? "page" : undefined} className={LINK}>
              {name}
            </a>
          ))}
        </nav>
        {ACCOUNTS && (
          <nav aria-label="Account" className="ml-auto flex items-center gap-1">
            <a href="/login/" className={LINK}>
              Log in
            </a>
            <a href="/signup/" className={cn(button(), "h-9 px-3.5")}>
              Sign up
            </a>
          </nav>
        )}
      </div>
    </header>
  );
}
