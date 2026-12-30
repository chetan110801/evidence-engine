import type { Metadata } from "next";

import { Home } from "../../../parts/Home.tsx";

export const metadata: Metadata = { title: "Your projects · Evidence engine" };

export default function Page() {
  return <Home />;
}
