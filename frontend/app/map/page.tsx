import { Suspense } from "react";
import { GeoPage } from "@/components/pages/geo-page";
export default function Page() {
  return (
    <Suspense fallback={<div className="state">Loading workspace…</div>}>
      <GeoPage />
    </Suspense>
  );
}
