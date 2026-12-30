import type { Metadata } from "next";
import { Suspense } from "react";

import { OneProject } from "../../../parts/OneProject.tsx";

export const metadata: Metadata = { title: "Project · Evidence engine" };

export default function Page() {
  // The number of the project is known only in the browser: this page is one file for all of them.
  return (
    <Suspense>
      <OneProject />
    </Suspense>
  );
}
