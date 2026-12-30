import type { ReactNode } from "react";

import { Notice } from "../ui/notice.tsx";

/** What went wrong with something that somebody has just pressed. The place is there before the text
 *  comes, so that whoever listens to the page hears it at once. */
export function Said({ trouble, children }: { trouble?: string; children?: ReactNode }) {
  return (
    <div role="status" className="empty:hidden">
      {trouble && (
        <Notice variant="warn" role="none">
          {trouble}
          {children}
        </Notice>
      )}
    </div>
  );
}
