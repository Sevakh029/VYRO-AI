import { STALE_THRESHOLD_MS, type VehicleState } from "../types";
import type { TrackedItem } from "../store";

export function aggregateEdgeSpeeds(
  vehicles: TrackedItem<VehicleState>[],
  now: number,
): Record<string, number> {
  const totals = new Map<string, { speed: number; count: number }>();
  for (const item of vehicles) {
    if (
      item.stale ||
      now - item.lastUpdated > STALE_THRESHOLD_MS ||
      !item.value.edge_id
    ) {
      continue;
    }
    const current = totals.get(item.value.edge_id) ?? { speed: 0, count: 0 };
    current.speed += item.value.speed_mps;
    current.count += 1;
    totals.set(item.value.edge_id, current);
  }
  return Object.fromEntries(
    [...totals].map(([edgeId, total]) => [
      edgeId,
      total.speed / total.count,
    ]),
  );
}

export function getRoadSpeedObservation(
  feature: unknown,
  edgeSpeeds: Record<string, number> = {},
): number | null {
  if (typeof feature !== "object" || feature === null) return null;
  const properties = (feature as { properties?: unknown }).properties;
  if (typeof properties !== "object" || properties === null) return null;
  const record = properties as Record<string, unknown>;
  const edgeId = record.edge_id;
  if (
    typeof edgeId === "string" &&
    Object.prototype.hasOwnProperty.call(edgeSpeeds, edgeId)
  ) {
    return edgeSpeeds[edgeId];
  }
  const raw = record.mean_speed_mps ?? record.speed_mps;
  return typeof raw === "number" && Number.isFinite(raw) && raw >= 0
    ? raw
    : null;
}

export function getRoadSpeedStyle(
  feature: unknown,
  edgeSpeeds: Record<string, number> = {},
): {
  color: string;
  weight: number;
  opacity: number;
} {
  const speedMps = getRoadSpeedObservation(feature, edgeSpeeds);
  if (speedMps === null) {
    return { color: "#9299a3", weight: 4, opacity: 0.55 };
  }
  if (speedMps < 3) {
    return { color: "#e5534b", weight: 5, opacity: 0.9 };
  }
  if (speedMps < 8) {
    return { color: "#f0b429", weight: 5, opacity: 0.9 };
  }
  return { color: "#3ecfb8", weight: 5, opacity: 0.9 };
}
