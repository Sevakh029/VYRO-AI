interface Point {
  latitude: number;
  longitude: number;
}

interface VehicleObservation extends Point {
  speed_mps: number;
}

interface RoadFeature {
  properties?: { edge_id?: unknown };
  geometry?: { coordinates?: unknown };
}

const METERS_PER_DEGREE = 111_320;
const MAX_MATCH_DISTANCE_METERS = 35;

function isPoint(value: unknown): value is [number, number] {
  return (
    Array.isArray(value) &&
    value.length >= 2 &&
    typeof value[0] === "number" &&
    Number.isFinite(value[0]) &&
    typeof value[1] === "number" &&
    Number.isFinite(value[1])
  );
}

function distanceToEdge(point: Point, coordinates: unknown): number {
  if (!Array.isArray(coordinates)) return Number.POSITIVE_INFINITY;
  const longitudeScale =
    METERS_PER_DEGREE * Math.cos((point.latitude * Math.PI) / 180);
  let minimum = Number.POSITIVE_INFINITY;

  for (let index = 0; index < coordinates.length - 1; index += 1) {
    const start = coordinates[index];
    const end = coordinates[index + 1];
    if (!isPoint(start) || !isPoint(end)) continue;

    const x1 = (start[0] - point.longitude) * longitudeScale;
    const y1 = (start[1] - point.latitude) * METERS_PER_DEGREE;
    const dx = (end[0] - start[0]) * longitudeScale;
    const dy = (end[1] - start[1]) * METERS_PER_DEGREE;
    const lengthSquared = dx * dx + dy * dy;
    const projection =
      lengthSquared === 0
        ? 0
        : Math.max(0, Math.min(1, -(x1 * dx + y1 * dy) / lengthSquared));
    const x = x1 + projection * dx;
    const y = y1 + projection * dy;
    minimum = Math.min(minimum, Math.hypot(x, y));
  }

  return minimum;
}

export function estimateEdgeSpeeds(
  vehicles: VehicleObservation[],
  roadFeatures: RoadFeature[],
): Record<string, number> {
  const aggregates = new Map<string, { total: number; count: number }>();

  for (const vehicle of vehicles) {
    if (
      !Number.isFinite(vehicle.latitude) ||
      !Number.isFinite(vehicle.longitude) ||
      !Number.isFinite(vehicle.speed_mps) ||
      vehicle.speed_mps < 0
    ) {
      continue;
    }

    let nearestEdge: string | null = null;
    let nearestDistance = MAX_MATCH_DISTANCE_METERS;
    for (const feature of roadFeatures) {
      const edgeId = feature.properties?.edge_id;
      if (typeof edgeId !== "string" || edgeId.trim().length === 0) continue;
      const distance = distanceToEdge(vehicle, feature.geometry?.coordinates);
      if (distance < nearestDistance) {
        nearestDistance = distance;
        nearestEdge = edgeId;
      }
    }

    if (nearestEdge === null) continue;
    const aggregate = aggregates.get(nearestEdge) ?? { total: 0, count: 0 };
    aggregate.total += vehicle.speed_mps;
    aggregate.count += 1;
    aggregates.set(nearestEdge, aggregate);
  }

  return Object.fromEntries(
    [...aggregates].map(([edgeId, aggregate]) => [
      edgeId,
      aggregate.total / aggregate.count,
    ]),
  );
}

export function edgeSpeedColor(speedMps: number | undefined): string {
  if (speedMps === undefined || !Number.isFinite(speedMps)) return "#65758b";
  const speedKph = speedMps * 3.6;
  if (speedKph < 5) return "#e5534b";
  if (speedKph < 20) return "#f0b429";
  return "#3dcc7a";
}
