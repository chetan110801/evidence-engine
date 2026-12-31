// A question that somebody takes along from their own documents to the research papers. It stays in the
// memory of this tab: an address would end up in logs. And it's only written into the box there. Whether
// it leaves for a paper search, they decide themselves.

let carried = "";

export const carry = (text: string) => void (carried = text);

/** Only once: whoever comes back later finds an empty box. */
export function carriedText(): string {
  const text = carried;
  carried = "";
  return text;
}
