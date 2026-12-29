import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import "./look.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "Evidence engine",
  description: "What do research papers say about it? An answer with a checked quote from each paper.",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
