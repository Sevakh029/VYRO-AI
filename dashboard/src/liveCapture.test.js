// Optional integration check against an actual /ws capture in arrival order.
import { readFileSync } from "node:fs";
import { env } from "node:process";
import { expect, it } from "vitest";
import { createInitialDashboardStore, dashboardStoreReducer } from "./store";
import { isCommandLifecycleStatus, parseTopicMessage } from "./types";

const capture = env.VYRO_CAPTURE;
it.skipIf(!capture)("reconciles recorded live frames and lifecycle events", () => {
  let store = createInitialDashboardStore();
  let snapshots = 0;
  let outcomes = 0;
  let positions = 0;
  const mismatches = [];
  const signals = new Set();
  for (const line of readFileSync(capture, "utf8").trim().split(/\r?\n/)) {
    const value = JSON.parse(line);
    const msg = parseTopicMessage(value);
    if (!msg) throw Error("Invalid captured " + value.topic + " " + value.status);
    store = dashboardStoreReducer(store, {
      type: "message", value, receivedAt: Date.parse(value.timestamp ?? value.ts_utc),
    });
    if (msg.topic === "vyro/v1/metrics/snapshot") {
      snapshots++;
      if (store.vehicleFrame?.length !== msg.vehicle_count) mismatches.push(snapshots);
      positions += store.vehicleFrame?.length ?? 0;
    }
    if (msg.topic === "vyro/v1/intersection/state") {
      signals.add(msg.signal_id ?? msg.intersection_id ?? "");
    }
    if (isCommandLifecycleStatus(msg) && msg.status === "applied") {
      const ack = store.commandHistory.find(x => x.value.topic === msg.topic &&
        x.value.command_id === msg.command_id);
      if (ack?.value.status !== "applied") throw Error("Missing applied command " + msg.command_id);
      outcomes++;
    }
  }
  console.log({ snapshots, positions, mismatches, outcomes, signals: signals.size });
  expect(store.droppedMessages).toBe(0);
  expect(signals.size).toBe(9);
  expect(snapshots).toBeGreaterThan(1);
  expect(outcomes).toBeGreaterThan(0);
  expect(mismatches).toEqual([]);
});
