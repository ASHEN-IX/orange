import { Suspense } from "react";
import { ActionsPage } from "@/components/pages/intelligence-pages";
export default function Page() {
  return (
    <Suspense fallback={<div className="state">Loading workspace…</div>}>
      <ActionsPage />
    </Suspense>
  );
}
