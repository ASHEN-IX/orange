import { Suspense } from "react";
import { CustomersPage } from "@/components/pages/customers-page";
export default function Page() {
  return (
    <Suspense fallback={<div className="state">Loading workspace…</div>}>
      <CustomersPage />
    </Suspense>
  );
}
