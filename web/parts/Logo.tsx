/** The name of the app, with its sign: a page and a sentence marked in it. It leads to the start. */
export function Logo({ href = "/" }: { href?: string }) {
  return (
    <a className="flex h-11 items-center gap-2.5 text-lg font-semibold whitespace-nowrap text-foreground no-underline" href={href}>
      <svg width="24" height="24" viewBox="0 0 22 22" fill="none" stroke="currentColor" aria-hidden="true">
        <rect x="1" y="1" width="20" height="20" rx="4" strokeWidth="1.6" />
        <path d="M5 6.5h12M5 15.5h8" strokeWidth="1.6" />
        <rect x="4" y="9" width="14" height="4" fill="#ffd84d" stroke="none" />
      </svg>
      Evidence engine
    </a>
  );
}
