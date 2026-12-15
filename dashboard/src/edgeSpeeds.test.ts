import { describe, expect, it } from "vitest";
import { edgeSpeedColor, estimateEdgeSpeeds } from "./edgeSpeeds";

const edge = {
  properties: { edge_id: "edge-1" },
  geometry: { coordinates: [[0, 0], [0.001, 0]] },
};

describe("edge speed estimates", () => {
  it("averages only fresh vehicle observations matched to nearby edges", () => {
    const speeds = estimateEdgeSpeeds(
      [
        { latitude: 0.00001, longitude: 0.00025, speed_mps: 2 },
        { latitude: -0.00001, longitude: 0.00075, speed_mps: 8 },
        { latitude: 0.01, longitude: 0.0005, speed_mps: 15 },
      ],
      [edge],
    );

    expect(speeds["edge-1"]).toBe(5);
  });

  it("uses neutral color when there is no speed and distinguishes speed bands", () => {
    expect(edgeSpeedColor(undefined)).toBe("#65758b");
    expect(edgeSpeedColor(1)).toBe("#e5534b");
    expect(edgeSpeedColor(3)).toBe("#f0b429");
    expect(edgeSpeedColor(10)).toBe("#3dcc7a");
  });

  it("ignores malformed and unmatched vehicle data", () => {
    expect(
      estimateEdgeSpeeds(
        [{ latitude: Number.NaN, longitude: 0, speed_mps: 3 }],
        [edge],
      ),
    ).toEqual({});
    expect(
      estimateEdgeSpeeds(
        [{ latitude: 10, longitude: 10, speed_mps: 3 }],
        [edge],
      ),
    ).toEqual({});
  });
});
