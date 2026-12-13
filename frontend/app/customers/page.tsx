import { WorkspacePage } from "@/components/pages/workspace-page";

export default function CustomersPage() {
  return (
    <WorkspacePage
      eyebrow="Directory"
      title="Customers"
      description="Search and understand your customer base."
      icon="UsersRound"
      endpoint="/api/v1/customers?page=1"
      message="Customer records will appear here."
      detail="Connect the customers API to browse, search, and segment customer profiles."
      search
    />
  );
}
