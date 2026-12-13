import type { Region } from "./contracts";
export const layers = {
  degraded: "CX below 65 (%)",
  churn: "High churn risk (%)",
  qos: "QoS deficit (%)",
  qoe: "QoE deficit (%)",
  complaints: "Complaints per 100 customers",
};
export type Layer = keyof typeof layers;
export const normalizeRegion = (name: string) => {
  const normalized = name
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z]/g, "");
  return normalized === "elkef" ? "kef" : normalized;
};
export function metric(
  region: Region | undefined,
  layer: Layer,
): number | null {
  if (!region) return null;
  switch (layer) {
    case "degraded":
      return region.scored_customer_count
        ? (100 *
            ((region.cxi_classifications["Severely degraded"] ?? 0) +
              (region.cxi_classifications.Critical ?? 0))) /
            region.scored_customer_count
        : null;
    case "churn":
      return region.customer_count
        ? (100 * region.high_risk_customer_count) / region.customer_count
        : null;
    case "qos":
      return region.qos_average == null ? null : 100 - region.qos_average;
    case "qoe":
      return region.qoe_average == null ? null : 100 - region.qoe_average;
    case "complaints":
      return region.customer_count
        ? (100 * region.complaint_count) / region.customer_count
        : null;
  }
}
