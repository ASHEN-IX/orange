import { Suspense } from "react";
import { ModelsPage } from "@/components/pages/intelligence-pages";
export default function Page() {
  return (
    <Suspense fallback={<div className="state">Loading workspace…</div>}>
      <ModelsPage />
    </Suspense>
  );
}
