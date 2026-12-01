import { describe, expect, it } from "vitest";
import { dashboardStoreReducer, createInitialDashboardStore } from "../store";
import { aggregateEdgeSpeeds, getRoadSpeedStyle } from "./roadSpeed";

describe("edge speed observations", () => {
  it("uses incoming vehicle observations to update the road colour", () => {
    const timestamp = "2026-12-01T10:00:00Z";
    let store = createInitialDashboardStore();
    store = dashboardStoreReducer(store, {
      type: "message",
      receivedAt: Date.parse(timestamp),
      value: {
        topic: "vyro/v1/vehicle/state",
        schema_version: "0.2",
        vehicle_id: "vehicle-1",
        edge_id: "edge-1",
        latitude: 40.2,
        longitude: 44.5,
        speed_mps: 2,
        heading_deg: 0,
        ts_utc: timestamp,
      },
    });

    const speeds = aggregateEdgeSpeeds(
      Object.values(store.vehicles),
      Date.parse(timestamp),
    );
    const road = {
      type: "Feature",
      properties: { edge_id: "edge-1" },
    };

    expect(getRoadSpeedStyle(road, speeds).color).toBe("#e5534b");
    expect(getRoadSpeedStyle({ properties: { edge_id: "edge-missing" } }, speeds).color)
      .toBe("#9299a3");
  });
});
