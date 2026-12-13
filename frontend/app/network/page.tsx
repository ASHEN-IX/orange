import { WorkspacePage } from "@/components/pages/workspace-page";

export default function NetworkPage() {
  return (
    <WorkspacePage
      eyebrow="Experience"
      title="Network experience"
      description="Monitor service experience across the network."
      icon="Network"
      endpoint="/api/v1/network/overview"
      message="Network experience data is not connected."
      detail="Service quality signals and network trends will appear here when available from the API."
    />
  );
}
