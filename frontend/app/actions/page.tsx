import { WorkspacePage } from "@/components/pages/workspace-page";

export default function ActionsPage() {
  return (
    <WorkspacePage
      eyebrow="Engagement"
      title="Recommended actions"
      description="Turn customer insights into thoughtful next steps."
      icon="WandSparkles"
      endpoint="/api/v1/actions"
      message="There are no recommended actions to show."
      detail="Recommendations will be generated from your connected customer and experience signals."
    />
  );
}
