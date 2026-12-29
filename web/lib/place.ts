// Which answer the address asks for: the part behind the #.
//
// Somebody can press a card while the page is still starting. In that moment the framework writes back
// the address it began with, and only the event still knows the new one. So this file listens from the
// moment it's loaded, before any part of the page is ready.

let place = "";
let tell: (() => void) | undefined;

if (typeof window !== "undefined") {
  place = location.hash;
  addEventListener("hashchange", ({ newURL }) => {
    place = new URL(newURL).hash;
    tell?.();
  });
}

/** Calls `open` now, if the address asks for an answer, and then after every change. */
export function watch(open: (place: string) => void): () => void {
  tell = () => {
    if (location.hash !== place) history.replaceState(null, "", place || location.pathname);
    open(place);
  };
  if (place) tell();
  return () => (tell = undefined);
}
