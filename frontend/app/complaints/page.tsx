import { Suspense } from "react";
import { ComplaintsPage } from "@/components/pages/intelligence-pages";
export default function Page() {
  return (
    <Suspense fallback={<div className="state">Loading workspace…</div>}>
      <ComplaintsPage />
    </Suspense>
  );
}
