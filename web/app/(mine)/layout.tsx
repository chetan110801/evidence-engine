import type { ReactNode } from "react";

import { Frame } from "../../parts/Frame.tsx";

/** The pages that need an account. The brackets of this folder don't show in an address. */
export default function Layout({ children }: { children: ReactNode }) {
  return <Frame>{children}</Frame>;
}
