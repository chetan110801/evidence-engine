import type { Metadata } from "next";

import { Settings } from "../../../parts/Settings.tsx";

export const metadata: Metadata = { title: "Settings · Evidence engine" };

export default function Page() {
  return <Settings />;
}
