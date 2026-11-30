export function getRoadSpeedObservation(feature: unknown): number | null {
  if (typeof feature !== "object" || feature === null) return null;
  const properties = (feature as { properties?: unknown }).properties;
  if (typeof properties !== "object" || properties === null) return null;
  const record = properties as Record<string, unknown>;
  const raw = record.mean_speed_mps ?? record.speed_mps;
  return typeof raw === "number" && Number.isFinite(raw) && raw >= 0
    ? raw
    : null;
}

export function getRoadSpeedStyle(feature: unknown): {
  color: string;
  weight: number;
  opacity: number;
} {
  const speedMps = getRoadSpeedObservation(feature);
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
