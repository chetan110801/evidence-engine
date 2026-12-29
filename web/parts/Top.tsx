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
    <header className="top">
      <div className="wide">
        <a className="name" href="/">
          <svg width="22" height="22" viewBox="0 0 22 22" fill="none" stroke="currentColor" aria-hidden="true">
            <rect x="1" y="1" width="20" height="20" rx="4" strokeWidth="1.6" />
            <path d="M5 6.5h12M5 15.5h8" strokeWidth="1.6" />
            <rect x="4" y="9" width="14" height="4" fill="#ffd84d" stroke="none" />
          </svg>
          Evidence engine
        </a>
        <nav aria-label="Pages">
          {[...PLACES, ...(here === "Lab" ? ON_A_LAPTOP : [])].map(([name, address]) => (
            <a key={name} href={address} aria-current={name === here ? "page" : undefined}>
              {name}
            </a>
          ))}
        </nav>
      </div>
    </header>
  );
}
