type Place = "Ask" | "Quality" | "Lab";

const PLACES = [
  ["Ask", "/"],
  ["Quality", "/quality/"],
];
const ON_A_LAPTOP = [
  ["Lab", "/lab/"],
  ["Repair agent", "http://localhost:4000"],
];

/** The top of every page: where am I, and where else can I go? */
export function Top({ here }: { here: Place }) {
  return (
    <header className="border-b bg-card">
      <div className="wide flex flex-wrap items-center gap-x-5 py-2">
        <a className="flex h-11 items-center gap-2.5 text-lg font-semibold text-foreground no-underline" href="/">
          <svg width="24" height="24" viewBox="0 0 22 22" fill="none" stroke="currentColor" aria-hidden="true">
            <rect x="1" y="1" width="20" height="20" rx="4" strokeWidth="1.6" />
            <path d="M5 6.5h12M5 15.5h8" strokeWidth="1.6" />
            <rect x="4" y="9" width="14" height="4" fill="#ffd84d" stroke="none" />
          </svg>
          Evidence engine
        </a>
        <nav aria-label="Pages" className="flex flex-wrap gap-1">
          {[...PLACES, ...(here === "Lab" ? ON_A_LAPTOP : [])].map(([name, address]) => (
            <a
              key={name}
              href={address}
              aria-current={name === here ? "page" : undefined}
              className="flex h-9 items-center rounded-lg px-3 font-medium text-muted-foreground no-underline transition-colors hover:text-foreground aria-[current=page]:bg-muted aria-[current=page]:text-foreground"
            >
              {name}
            </a>
          ))}
        </nav>
      </div>
    </header>
  );
}
