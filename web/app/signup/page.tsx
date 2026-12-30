import type { Metadata } from "next";

import { Door } from "../../parts/Door.tsx";

export const metadata: Metadata = { title: "Sign up · Evidence engine" };

export default function Page() {
  return <Door fresh />;
}
