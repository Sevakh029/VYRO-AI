import { afterEach, describe, expect, it, vi } from "vitest";
import {
  createInitialDashboardStore,
  dashboardStoreReducer,
  isStale,
} from "./store";
import { STALE_THRESHOLD_MS, VEHICLE_STATE_TTL_MS } from "./types";

const receivedAt = Date.parse("2026-11-24T12:00:00Z");

function vehicle(vehicleId: string, timestamp?: string) {
  return {
    topic: "vyro/v1/vehicle/state",
    schema_version: "0.2",
    vehicle_id: vehicleId,
    latitude: 40.18,
    longitude: 44.51,
    speed_mps: 4,
    heading_deg: 90,
    ...(timestamp ? { ts_utc: timestamp } : {}),
  };
}

function command(commandId: string) {
  return {
    topic: "vyro/v1/controller/command",
    schema_version: "0.2",
    command_id: commandId,
    signal_id: "signal-1",
    phase: 2,
    hold_s: 10,
    reason: "queue_pressure",
    ts_utc: "2026-11-24T12:00:00Z",
  };
}

function acknowledgement(commandId: string) {
  return {
    topic: "vyro/v1/controller/ack",
    schema_version: "0.2",
    command_id: commandId,
    signal_id: "signal-1",
    phase: 2,
    hold_s: 10,
    applied: true,
    reason: "applied",
    ts_utc: "2026-11-24T12:00:00Z",
  };
}

afterEach(() => {
  vi.useRealTimers();
});

function receive(value: unknown, now = receivedAt) {
  return dashboardStoreReducer(createInitialDashboardStore(), {
    type: "message",
    value,
    receivedAt: now,
  });
}

describe("dashboard store", () => {
  it("ignores delayed vehicle samples and marks silent vehicles offline before removal", () => {
    const state = receive(vehicle("a", new Date(receivedAt).toISOString()));
    const late = dashboardStoreReducer(state, {
      type: "message", receivedAt: receivedAt + 1,
      value: vehicle("a", new Date(receivedAt - 1000).toISOString()),
    });
    expect(late.vehicles.a.lastUpdated).toBe(receivedAt);
    const silent = dashboardStoreReducer(late, {
      type: "prune", now: receivedAt + STALE_THRESHOLD_MS + 1,
    });
    expect(silent.vehicles.a.stale).toBe(true);
  });
  it("uses message timestamps and falls back to local receive time", () => {
    const fromMessage = receive(vehicle("vehicle-1", "2026-11-24T11:59:59Z"));
    const fromLocalTime = receive(vehicle("vehicle-2"));

    expect(fromMessage.vehicles["vehicle-1"].value.vehicle_id).toBe("vehicle-1");
    expect(fromMessage.vehicles["vehicle-1"].lastUpdated).toBe(receivedAt - 1000);
    expect(fromLocalTime.vehicles["vehicle-2"].lastUpdated).toBe(receivedAt);
  });

  it("keeps a 48-hour-old advisory timestamp stale instead of fresh", () => {
    const timestamp = new Date(receivedAt - 48 * 60 * 60 * 1000).toISOString();
    const store = receive(
      {
        topic: "vyro/v1/vehicle/advisory",
        schema_version: "0.2",
        vehicle_id: "vehicle-1",
        advisory_type: "risk",
        message: "Collision risk",
        ts_utc: timestamp,
      },
      receivedAt,
    );
    const advisory = store.advisories["vehicle-1"];

    expect(advisory.lastUpdated).toBe(Date.parse(timestamp));
    expect(isStale(advisory, receivedAt)).toBe(true);
  });

  it("keeps the latest state per pid and marks it stale on reconnect without duplication", () => {
    const populated = dashboardStoreReducer(receive(vehicle("vehicle-1")), {
      type: "message",
      value: { ...vehicle("vehicle-1"), speed_mps: 9 },
      receivedAt: receivedAt + 100,
    });
    const reconnecting = dashboardStoreReducer(populated, { type: "reconnecting" });

    expect(Object.keys(reconnecting.vehicles)).toEqual(["vehicle-1"]);
    expect(reconnecting.vehicles["vehicle-1"].value.speed_mps).toBe(9);
    expect(isStale(reconnecting.vehicles["vehicle-1"], receivedAt)).toBe(true);

    const recovered = dashboardStoreReducer(reconnecting, {
      type: "message",
      value: vehicle("vehicle-1"),
      receivedAt: receivedAt + 100,
    });
    expect(isStale(recovered.vehicles["vehicle-1"], receivedAt + 100)).toBe(false);
  });

  it("indexes intersections by signal and retains the latest metrics snapshot", () => {
    let store = dashboardStoreReducer(createInitialDashboardStore(), {
      type: "message",
      value: {
        topic: "vyro/v1/intersection/state",
        schema_version: "0.2",
        signal_id: "signal-1",
        phase: 2,
      },
      receivedAt,
    });
    store = dashboardStoreReducer(store, {
      type: "message",
      value: {
        topic: "vyro/v1/metrics/snapshot",
        schema_version: "0.2",
        vehicle_count: 2,
        mean_speed_mps: 8,
        stopped_vehicle_count: 1,
        mean_waiting_time_s: 3,
      },
      receivedAt,
    });

    expect(store.intersections["signal-1"].value.phase).toBe(2);
    expect(store.metrics?.value.vehicle_count).toBe(2);
  });

  it("retains a bounded live metrics history and the latest controller decision", () => {
    let store = createInitialDashboardStore();
    for (let index = 0; index < 65; index += 1) {
      store = dashboardStoreReducer(store, {
        type: "message",
        value: {
          topic: "vyro/v1/metrics/snapshot",
          schema_version: "0.2",
          vehicle_count: index,
          mean_speed_mps: index / 10,
          stopped_vehicle_count: index % 4,
          mean_waiting_time_s: index,
          timestamp: new Date(receivedAt + index * 1000).toISOString(),
        },
        receivedAt: receivedAt + index * 1000,
      });
    }
    store = dashboardStoreReducer(store, {
      type: "message",
      value: {
        topic: "vyro/v1/controller/decision",
        schema_version: "0.2",
        signal_id: "signal-1",
        state_phase: 0,
        time_in_phase_s: 12,
        pressure_per_phase: { "0": 2, "2": 5 },
        decisions: [
          {
            action: { phase_id: 2, hold_s: 15, reason: "queue_pressure" },
            safety: "pending",
          },
        ],
        timestamp: "2026-11-24T12:01:05Z",
        ts_utc: "2026-11-24T12:01:05Z",
      },
      receivedAt: receivedAt + 65_000,
    });

    expect(store.metricsHistory).toHaveLength(60);
    expect(store.metricsHistory[0].value.vehicle_count).toBe(5);
    expect(store.decisions["signal-1"].value.pressure_per_phase["2"]).toBe(5);
  });

  it("removes mock intersections and ignores later mocks after live data arrives", () => {
    let store = dashboardStoreReducer(createInitialDashboardStore(), {
      type: "message",
      source: "mock",
      value: {
        topic: "vyro/v1/intersection/state",
        schema_version: "0.2",
        intersection_id: "mock-signal",
        phase_id: 1,
        time_in_phase_s: 2,
        detector_counts: {},
        timestamp: "2026-11-24T12:00:00Z",
      },
      receivedAt,
    });
    store = dashboardStoreReducer(store, {
      type: "message",
      value: {
        topic: "vyro/v1/intersection/state",
        schema_version: "0.2",
        intersection_id: "live-signal",
        phase_id: 2,
        time_in_phase_s: 1,
        detector_counts: {},
        timestamp: "2026-11-24T12:00:01Z",
      },
      receivedAt: receivedAt + 1000,
    });
    const afterLateMock = dashboardStoreReducer(store, {
      type: "message",
      source: "mock",
      value: {
        topic: "vyro/v1/intersection/state",
        schema_version: "0.2",
        intersection_id: "late-mock",
        phase_id: 0,
        time_in_phase_s: 0,
        detector_counts: {},
        timestamp: "2026-11-24T12:00:02Z",
      },
      receivedAt: receivedAt + 2000,
    });

    expect(store.hasLiveIntersectionData).toBe(true);
    expect(Object.keys(store.intersections)).toEqual(["live-signal"]);
    expect(afterLateMock.intersections).toBe(store.intersections);
  });

  it("drops malformed messages and increments droppedMessages", () => {
    const store = receive(
      { ...vehicle("bad-vehicle"), speed_mps: "fast" },
    );

    expect(store.vehicles["bad-vehicle"]).toBeUndefined();
    expect(store.droppedMessages).toBe(1);
  });

  it("caps the combined command and acknowledgement history at 100", () => {
    let store = createInitialDashboardStore();
    for (let index = 0; index < 105; index += 1) {
      store = dashboardStoreReducer(store, {
        type: "message",
        value:
          index % 2 === 0
            ? command(`command-${index}`)
            : acknowledgement(`command-${index}`),
        receivedAt,
      });
    }

    store = dashboardStoreReducer(store, {
      type: "message",
      value: acknowledgement("command-104"),
      receivedAt: receivedAt + 1,
    });

    expect(store.commandHistory).toHaveLength(100);
    expect(store.commandHistory.at(-1)?.value.topic).toBe("vyro/v1/controller/ack");
    expect(
      store.commandHistory.filter(
        (item) =>
          item.value.topic === "vyro/v1/controller/ack" &&
          item.value.command_id === "command-104",
      ),
    ).toHaveLength(1);
  });

  it("keeps authoritative lifecycle status when the raw acknowledgement arrives later", () => {
    let store = dashboardStoreReducer(receive(command("command-1")), {
      type: "message",
      value: {
        topic: "vyro/v1/controller/ack",
        schema_version: "0.2",
        command_id: "command-1",
        signal_id: "signal-1",
        status: "delayed_applied",
        ts_utc: "2026-11-24T12:00:01Z",
      },
      receivedAt: receivedAt + 1000,
    });

    store = dashboardStoreReducer(store, {
      type: "message",
      value: acknowledgement("command-1"),
      receivedAt: receivedAt + 1001,
    });

    const status = store.commandHistory.find(
      (item) => item.value.topic === "vyro/v1/controller/ack",
    )?.value;
    expect(status && "status" in status ? status.status : undefined).toBe(
      "delayed_applied",
    );
  });

  it("removes command mocks and ignores later ones after a live command arrives", () => {
    let store = dashboardStoreReducer(createInitialDashboardStore(), {
      type: "message",
      source: "mock",
      value: command("mock-command"),
      receivedAt,
    });
    store = dashboardStoreReducer(store, {
      type: "message",
      value: command("live-command"),
      receivedAt: receivedAt + 1,
    });
    const afterLateMock = dashboardStoreReducer(store, {
      type: "message",
      source: "mock",
      value: command("late-mock-command"),
      receivedAt: receivedAt + 2,
    });

    expect(store.hasLiveCommandData).toBe(true);
    expect(
      store.commandHistory.map((item) => item.value.command_id),
    ).toEqual(["live-command"]);
    expect(afterLateMock.commandHistory).toBe(store.commandHistory);
  });

  it("ignores mock metrics after the first live snapshot arrives", () => {
    const metrics = (vehicleCount: number) => ({
      topic: "vyro/v1/metrics/snapshot",
      schema_version: "0.2",
      vehicle_count: vehicleCount,
      mean_speed_mps: 8,
      stopped_vehicle_count: 1,
      mean_waiting_time_s: 0,
      timestamp: "2026-11-24T12:00:00Z",
    });
    let store = dashboardStoreReducer(createInitialDashboardStore(), {
      type: "message",
      source: "mock",
      value: metrics(10),
      receivedAt,
    });
    store = dashboardStoreReducer(store, {
      type: "message",
      value: metrics(20),
      receivedAt: receivedAt + 1,
    });
    const afterLateMock = dashboardStoreReducer(store, {
      type: "message",
      source: "mock",
      value: metrics(30),
      receivedAt: receivedAt + 2,
    });

    expect(store.hasLiveMetricsData).toBe(true);
    expect(store.metrics?.value.vehicle_count).toBe(20);
    expect(afterLateMock.metrics).toBe(store.metrics);
  });

  it("marks entries stale after the threshold using fake time", () => {
    vi.useFakeTimers();
    vi.setSystemTime(receivedAt);
    const store = receive(vehicle("vehicle-1"), Date.now());
    const item = store.vehicles["vehicle-1"];

    expect(isStale(item, Date.now())).toBe(false);
    vi.advanceTimersByTime(STALE_THRESHOLD_MS + 1);
    expect(isStale(item, Date.now())).toBe(true);
  });

  it("removes vehicles after the 15 second TTL using fake time", () => {
    vi.useFakeTimers();
    vi.setSystemTime(receivedAt);
    let store = receive(vehicle("vehicle-1"), Date.now());

    vi.advanceTimersByTime(VEHICLE_STATE_TTL_MS + 1);
    store = dashboardStoreReducer(store, { type: "prune", now: Date.now() });
    expect(
      Object.keys(store.vehicles),
    ).toEqual([]);
  });
});

it("preserves the newest decision when older pressure data arrives late", () => {
  let store = createInitialDashboardStore();
  for (const phase of [2, 0]) {
    const timestamp = new Date(receivedAt + phase * 1000).toISOString();
    store = dashboardStoreReducer(store, {
      type: "message", receivedAt: receivedAt + 3000,
      value: {
        topic: "vyro/v1/controller/decision", schema_version: "0.2",
        signal_id: "signal-1", state_phase: phase, time_in_phase_s: 12,
        pressure_per_phase: { "0": 2, "2": 5 },
        decisions: [{
          action: { phase_id: 2, hold_s: 15, reason: "queue_pressure" }, safety: "pending",
        }],
        timestamp, ts_utc: timestamp,
      },
    });
  }
  expect(store.decisions["signal-1"].value.state_phase).toBe(2);
});


it.each([{ phase: 3 }, { signal_id: "other" }, { hold_s: 11 }])(
  "ignores mismatched acknowledgements in both arrival orders %j", (change) => {
    const cmd = command("x");
    const bad = { ...acknowledgement("x"), ...change };
    for (const order of [[cmd, bad], [bad, cmd]]) {
      let store = createInitialDashboardStore();
      for (const value of order) {
        store = dashboardStoreReducer(store, { type: "message", value, receivedAt });
      }
      expect(store.commandHistory.map((item) => item.value.topic))
        .toEqual(["vyro/v1/controller/command"]);
      store = dashboardStoreReducer(store, {
        type: "message", value: acknowledgement("x"), receivedAt,
      });
      expect(store.commandHistory).toHaveLength(2);
    }
  },
);
