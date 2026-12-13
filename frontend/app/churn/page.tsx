import { WorkspacePage } from "@/components/pages/workspace-page";

export default function ChurnPage() {
  return (
    <WorkspacePage
      eyebrow="Retention"
      title="Churn intelligence"
      description="Understand retention signals and emerging risk."
      icon="Activity"
      endpoint="/api/v1/churn/overview"
      relatedEndpoints={[{ label: "Prediction models", path: "/api/v1/models/health" }]}
      message="Churn insights are not available yet."
      detail="Risk indicators and retention trends will be shown when the churn API is connected."
    />
  );
}
