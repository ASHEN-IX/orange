import { WorkspacePage } from "@/components/pages/workspace-page";

export default function MapPage() {
  return (
    <WorkspacePage
      eyebrow="Geography"
      title="Customer map"
      description="Explore customer experience signals by location."
      icon="Map"
      endpoint="/api/v1/geo/governorates"
      message="The map will be available when location data is connected."
      detail="MapLibre is ready to render your regional customer data. No locations are shown until they are provided by the API."
    />
  );
}
