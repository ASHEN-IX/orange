import { WorkspacePage } from "@/components/pages/workspace-page";

export default async function CustomerDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <WorkspacePage
      eyebrow="Customer profile"
      title={`Customer ${id}`}
      description="A unified view of customer activity and experience."
      icon="ContactRound"
      endpoint={`/api/v1/customers/${encodeURIComponent(id)}`}
      message="This customer profile is not available yet."
      detail="A customer record will appear once the customer detail endpoint is connected."
    />
  );
}
