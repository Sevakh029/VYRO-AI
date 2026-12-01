import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { PerSignalPanel } from "./PerSignalPanel";

afterEach(cleanup);

describe("PerSignalPanel", () => {
  it("shows phase, time, command, and acknowledgement for a signal", () => {
    const timestamp = "2026-12-01T10:00:00Z";
    render(
      <PerSignalPanel
        now={Date.parse(timestamp)}
        intersections={{
          "signal-1": {
            value: {
              topic: "vyro/v1/intersection/state",
              schema_version: "0.2",
              signal_id: "signal-1",
              phase: 2,
              time_in_phase_s: 12,
              timestamp,
            },
            lastUpdated: Date.parse(timestamp),
            stale: false,
            source: "live",
          },
        }}
        history={[
          {
            value: {
              topic: "vyro/v1/controller/command",
              schema_version: "0.2",
              command_id: "command-1",
              signal_id: "signal-1",
              phase: 2,
              hold_s: 15,
              reason: "queue_pressure",
              ts_utc: timestamp,
            },
            lastUpdated: Date.parse(timestamp),
            stale: false,
            source: "live",
          },
          {
            value: {
              topic: "vyro/v1/controller/ack",
              schema_version: "0.2",
              command_id: "command-1",
              signal_id: "signal-1",
              phase: 2,
              hold_s: 15,
              applied: true,
              reason: "applied",
              ts_utc: timestamp,
            },
            lastUpdated: Date.parse(timestamp),
            stale: false,
            source: "live",
          },
        ]}
      />,
    );

    expect(screen.getByText("signal-1")).toBeTruthy();
    expect(screen.getByText("Phase 2")).toBeTruthy();
    expect(screen.getByText("12 s")).toBeTruthy();
    expect(screen.getByText("Applied")).toBeTruthy();
  });

  it("does not match an older acknowledgement to the latest pending command", () => {
    const first = "2026-12-01T10:00:00Z";
    const second = "2026-12-01T10:00:05Z";
    render(
      <PerSignalPanel
        now={Date.parse(second)}
        intersections={{}}
        history={[
          {
            value: {
              topic: "vyro/v1/controller/command",
              schema_version: "0.2",
              command_id: "command-old",
              signal_id: "signal-1",
              phase: 1,
              hold_s: 15,
              reason: "old",
              ts_utc: first,
            },
            lastUpdated: Date.parse(first),
            stale: false,
            source: "live",
          },
          {
            value: {
              topic: "vyro/v1/controller/ack",
              schema_version: "0.2",
              command_id: "command-old",
              signal_id: "signal-1",
              phase: 1,
              hold_s: 15,
              applied: true,
              reason: "applied",
              ts_utc: first,
            },
            lastUpdated: Date.parse(first),
            stale: false,
            source: "live",
          },
          {
            value: {
              topic: "vyro/v1/controller/command",
              schema_version: "0.2",
              command_id: "command-new",
              signal_id: "signal-1",
              phase: 2,
              hold_s: 15,
              reason: "new",
              ts_utc: second,
            },
            lastUpdated: Date.parse(second),
            stale: false,
            source: "live",
          },
        ]}
      />,
    );

    expect(screen.getByText("Phase 2")).toBeTruthy();
    expect(screen.getByText("Pending")).toBeTruthy();
  });

  it("shows a timed-out latest command instead of reusing an older ack", () => {
    const timestamp = "2026-12-01T10:00:00Z";
    render(
      <PerSignalPanel
        now={Date.parse(timestamp) + 31_000}
        intersections={{}}
        history={[
          {
            value: {
              topic: "vyro/v1/controller/command",
              schema_version: "0.2",
              command_id: "command-timeout",
              signal_id: "signal-1",
              phase: 2,
              hold_s: 15,
              reason: "test",
              ts_utc: timestamp,
            },
            lastUpdated: Date.parse(timestamp),
            stale: false,
            source: "live",
          },
        ]}
      />,
    );

    expect(screen.getByText("Timed out")).toBeTruthy();
  });
});
