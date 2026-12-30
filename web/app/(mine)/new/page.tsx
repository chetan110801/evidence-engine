import type { Metadata } from "next";

import { NewProject } from "../../../parts/NewProject.tsx";

export const metadata: Metadata = { title: "New project · Evidence engine" };

export default function Page() {
  return <NewProject />;
}
