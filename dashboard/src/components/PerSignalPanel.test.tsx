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

  it("shows the latest controller reason and selected-phase pressure", () => {
    const timestamp = "2026-12-03T10:00:00Z";
    render(
      <PerSignalPanel
        now={Date.parse(timestamp)}
        intersections={{}}
        history={[]}
        decisions={{
          "signal-1": {
            value: {
              topic: "vyro/v1/controller/decision",
              schema_version: "0.2",
              signal_id: "signal-1",
              state_phase: 0,
              time_in_phase_s: 30,
              pressure_per_phase: { "0": 1, "2": 7 },
              decisions: [
                {
                  action: {
                    phase_id: 2,
                    hold_s: 15,
                    reason: "starvation_protection",
                  },
                  safety: "pending",
                },
              ],
              timestamp,
              ts_utc: timestamp,
            },
            lastUpdated: Date.parse(timestamp),
            stale: false,
            source: "live",
          },
        }}
      />,
    );

    expect(screen.getByText("starvation_protection")).toBeTruthy();
    expect(screen.getByText("7.0")).toBeTruthy();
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

  it("uses backend lifecycle status instead of a frontend timeout", () => {
    const timestamp = "2026-12-01T10:00:00Z";
    render(
      <PerSignalPanel
        now={Date.parse(timestamp) + 60_000}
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
          {
            value: {
              topic: "vyro/v1/controller/ack",
              schema_version: "0.2",
              command_id: "command-timeout",
              signal_id: "signal-1",
              status: "pending",
              ts_utc: timestamp,
            },
            lastUpdated: Date.parse(timestamp),
            stale: false,
            source: "live",
          },
        ]}
      />,
    );

    expect(screen.getByText("Pending")).toBeTruthy();
  });

  it("shows publication-failed and delayed lifecycle events", () => {
    const timestamp = "2026-12-01T10:00:00Z";
    const at = Date.parse(timestamp);
    render(
      <PerSignalPanel
        now={at}
        intersections={{}}
        history={[
          ...["signal-failed", "signal-delayed"].flatMap((signalId, index) => {
            const commandId = `command-${index}`;
            return [
              {
                value: {
                  topic: "vyro/v1/controller/command" as const,
                  schema_version: "0.2",
                  command_id: commandId,
                  signal_id: signalId,
                  phase: 1,
                  hold_s: 15,
                  reason: "test",
                  ts_utc: timestamp,
                },
                lastUpdated: at,
                stale: false,
                source: "live" as const,
              },
              {
                value: {
                  topic: "vyro/v1/controller/ack" as const,
                  schema_version: "0.2",
                  command_id: commandId,
                  signal_id: signalId,
                  status: index === 0 ? "publish_failed" as const : "delayed_applied" as const,
                  ts_utc: timestamp,
                },
                lastUpdated: at,
                stale: false,
                source: "live" as const,
              },
            ];
          }),
        ]}
      />,
    );

    expect(screen.getByText("Publication failed")).toBeTruthy();
    expect(screen.getByText("Delayed (applied)")).toBeTruthy();
  });
});
