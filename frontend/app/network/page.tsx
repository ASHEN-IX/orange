import { Suspense } from "react";
import { NetworkPage } from "@/components/pages/intelligence-pages";
export default function Page() {
  return (
    <Suspense fallback={<div className="state">Loading workspace…</div>}>
      <NetworkPage />
    </Suspense>
  );
}
