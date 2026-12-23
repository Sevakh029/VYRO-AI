import {
  messageTimestamp,
  isCommandLifecycleStatus,
  parseTopicMessage,
  STALE_THRESHOLD_MS,
  VEHICLE_STATE_TTL_MS,
  type AckMessage,
  type AuxiliaryTopicMessage,
  type CommandMessage,
  type CommandLifecycleStatus,
  type ControllerDecision,
  type DashboardMessage,
  type IntersectionState,
  type MetricsSnapshot,
  type VehicleState,
  type WebSocketStatus,
} from "./types";

export interface TrackedItem<T> {
  value: T;
  lastUpdated: number;
  stale: boolean;
  source: "live" | "mock";
}

export interface DashboardStore {
  vehicles: Record<string, TrackedItem<VehicleState>>;
  vehicleFrame?: TrackedItem<VehicleState>[];
  intersections: Record<string, TrackedItem<IntersectionState>>;
  commandHistory: TrackedItem<CommandMessage | AckMessage>[];
  decisions: Record<string, TrackedItem<ControllerDecision>>;
  metrics: TrackedItem<MetricsSnapshot> | null;
  metricsHistory: TrackedItem<MetricsSnapshot>[];
  advisories: Record<string, TrackedItem<AuxiliaryTopicMessage>>;
  hasLiveIntersectionData: boolean;
  hasLiveCommandData: boolean;
  hasLiveDecisionData: boolean;
  hasLiveMetricsData: boolean;
  status: WebSocketStatus;
  droppedMessages: number;
}

export type DashboardStoreAction =
  | { type: "status"; status: WebSocketStatus }
  | { type: "reconnecting" }
  | {
      type: "message";
      value: unknown;
      receivedAt: number;
      source?: "live" | "mock";
    }
  | { type: "prune"; now: number }
  | { type: "dropped-message" };

export function createInitialDashboardStore(): DashboardStore {
  return {
    vehicles: {},
    intersections: {},
    commandHistory: [],
    decisions: {},
    metrics: null,
    metricsHistory: [],
    advisories: {},
    hasLiveIntersectionData: false,
    hasLiveCommandData: false,
    hasLiveDecisionData: false,
    hasLiveMetricsData: false,
    status: "connecting",
    droppedMessages: 0,
  };
}

export function isStale<T>(
  item: TrackedItem<T> | null | undefined,
  now: number,
  thresholdMs = STALE_THRESHOLD_MS,
): boolean {
  return (
    item !== null &&
    item !== undefined &&
    (item.stale || now - item.lastUpdated > thresholdMs)
  );
}

function markStale<T>(
  items: Record<string, TrackedItem<T>>,
): Record<string, TrackedItem<T>> {
  return Object.fromEntries(
    Object.entries(items).map(([key, item]) => [
      key,
      { ...item, stale: true },
    ]),
  );
}

function markStoreStale(store: DashboardStore): DashboardStore {
  return {
    ...store,
    vehicles: markStale(store.vehicles),
    vehicleFrame: store.vehicleFrame?.map(item => ({ ...item, stale: true })),
    intersections: markStale(store.intersections),
    commandHistory: store.commandHistory.map((item) => ({
      ...item,
      stale: true,
    })),
    decisions: markStale(store.decisions),
    metrics: store.metrics ? { ...store.metrics, stale: true } : null,
    metricsHistory: store.metricsHistory.map((item) => ({
      ...item,
      stale: true,
    })),
    advisories: markStale(store.advisories),
    status: "reconnecting",
  };
}

function tracked<T>(
  value: T,
  lastUpdated: number,
  source: "live" | "mock",
): TrackedItem<T> {
  return { value, lastUpdated, stale: false, source };
}

function getSignalId(message: IntersectionState): string {
  return message.signal_id ?? message.intersection_id ?? "";
}

function getCommandId(message: CommandMessage | AckMessage): string {
  return message.command_id;
}

function isLifecycleStatus(
  message: CommandMessage | AckMessage,
): message is CommandLifecycleStatus {
  return isCommandLifecycleStatus(message);
}

function sameCommand(command: CommandMessage, ack: AckMessage): boolean {
  const signal = "signal_id" in command ? command.signal_id : command.intersection_id;
  if (signal !== ("signal_id" in ack ? ack.signal_id : ack.intersection_id)) return false;
  if (isLifecycleStatus(ack)) return true;
  const phase = "phase" in command ? command.phase : command.phase_id;
  const applied = "phase" in ack ? ack.phase : ack.phase_id;
  return (applied === undefined || String(applied) === String(phase)) &&
    (command.hold_s === undefined || ack.hold_s === undefined || ack.hold_s === command.hold_s);
}

function upsertCommand(
  history: TrackedItem<CommandMessage | AckMessage>[],
  incoming: TrackedItem<CommandMessage | AckMessage>,
): TrackedItem<CommandMessage | AckMessage>[] {
  const message = incoming.value;
  // Correlate both arrival orders. An unrelated ACK must not hide the real timeout.
  if (message.topic === "vyro/v1/controller/ack") {
    const command = history.find((entry) =>
      entry.value.topic === "vyro/v1/controller/command" &&
      entry.value.command_id === message.command_id)?.value;
    if (command?.topic === "vyro/v1/controller/command" && !sameCommand(command, message)) {
      return history;
    }
  } else {
    history = history.filter(({ value }) =>
      value.topic !== "vyro/v1/controller/ack" ||
      value.command_id !== message.command_id || sameCommand(message, value));
  }
  const index = history.findIndex(
    (entry) =>
      entry.value.topic === message.topic &&
      getCommandId(entry.value) === getCommandId(message),
  );

  if (index >= 0) {
    if (
      isLifecycleStatus(history[index].value) && history[index].value.status !== "pending" &&
      !isLifecycleStatus(message)
    ) {
      return history;
    }
    // A queued notification may arrive after the bridge has already replied.
    if (isLifecycleStatus(message) && message.status === "pending" &&
        history[index].value.topic === "vyro/v1/controller/ack") return history;
    const updated = [...history];
    updated[index] = incoming;
    return updated;
  }

  return [...history, incoming].slice(-100);
}

function updateMessage(
  store: DashboardStore,
  message: DashboardMessage,
  receivedAt: number,
  source: "live" | "mock",
): DashboardStore {
  const lastUpdated = messageTimestamp(message, receivedAt);

  switch (message.topic) {
    case "vyro/v1/vehicle/state":
      if (store.vehicles[message.vehicle_id]?.lastUpdated > lastUpdated) return store;
      return {
        ...store,
        vehicles: {
          ...store.vehicles,
          [message.vehicle_id]: tracked(message, lastUpdated, source),
        },
      };
    case "vyro/v1/intersection/state":
      if (store.intersections[getSignalId(message)]?.source === source &&
          store.intersections[getSignalId(message)].lastUpdated > lastUpdated) return store;
      const currentIntersections =
        source === "live"
          ? Object.fromEntries(
              Object.entries(store.intersections).filter(
                ([, item]) => item.source !== "mock",
              ),
            )
          : store.intersections;
      return {
        ...store,
        hasLiveIntersectionData:
          store.hasLiveIntersectionData || source === "live",
        intersections: {
          ...currentIntersections,
          [getSignalId(message)]: tracked(message, lastUpdated, source),
        },
      };
    case "vyro/v1/controller/command":
    case "vyro/v1/controller/ack": {
      const commandHistory =
        source === "live"
          ? store.commandHistory.filter((item) => item.source !== "mock")
          : store.commandHistory;
      return {
        ...store,
        hasLiveCommandData: store.hasLiveCommandData || source === "live",
        commandHistory: upsertCommand(
          commandHistory,
          tracked(message, lastUpdated, source),
        ),
      };
    }
    case "vyro/v1/controller/decision":
      if (store.decisions[message.signal_id]?.source === source &&
          store.decisions[message.signal_id].lastUpdated > lastUpdated) return store;
      return {
        ...store,
        hasLiveDecisionData: store.hasLiveDecisionData || source === "live",
        decisions: {
          ...store.decisions,
          [message.signal_id]: tracked(message, lastUpdated, source),
        },
      };
    case "vyro/v1/metrics/snapshot":
      {
        if (store.metrics?.source === source && store.metrics.lastUpdated > lastUpdated) {
          return store;
        }
        const history =
          source === "live"
            ? store.metricsHistory.filter((item) => item.source !== "mock")
            : store.metricsHistory;
        const incoming = tracked(message, lastUpdated, source);
        const latest = history.at(-1);
        const metricsHistory =
          latest?.lastUpdated === lastUpdated
            ? [...history.slice(0, -1), incoming]
            : [...history, incoming].slice(-60);
      return {
        ...store,
        // Each bridge tick stamps all positions together, then publishes metrics.
        // Retain this complete frame while the next batch arrives.
        vehicleFrame: source === "live"
          ? snapshotVehicles(store.vehicles, latest?.lastUpdated, lastUpdated)
          : undefined,
        metrics: incoming,
        metricsHistory,
        hasLiveMetricsData: store.hasLiveMetricsData || source === "live",
      };
      }
    case "vyro/v1/vehicle/advisory": {
      const key =
        message.vehicle_id ??
        message.command_id ??
        message.ts_utc ??
        message.timestamp ??
        String(receivedAt);
      const previous = store.advisories[key];
      if (previous && previous.lastUpdated > lastUpdated) return store;
      return {
        ...store,
        advisories: {
          ...store.advisories,
          [key]: tracked(message, lastUpdated, source),
        },
      };
    }
    case "vyro/v1/preemption/request":
      return store;
  }
}

function snapshotVehicles(
  vehicles: DashboardStore["vehicles"], previous: number | undefined, current: number,
) {
  const candidates = Object.values(vehicles).filter(item =>
    item.source === "live" && !isStale(item, current) &&
    item.lastUpdated > (previous ?? current - STALE_THRESHOLD_MS) && item.lastUpdated <= current);
  const newest = candidates.reduce((time, item) => Math.max(time, item.lastUpdated), -Infinity);
  return candidates.filter(item => item.lastUpdated === newest);
}

export function pruneExpiredVehicles(
  store: DashboardStore,
  now = Date.now(),
): DashboardStore {
  const vehicles = Object.fromEntries(
    Object.entries(store.vehicles).filter(
      ([, item]) => now - item.lastUpdated <= VEHICLE_STATE_TTL_MS,
    ),
  );
  let changed = Object.keys(vehicles).length !== Object.keys(store.vehicles).length;
  for (const [key, item] of Object.entries(vehicles)) {
    if (!item.stale && isStale(item, now)) {
      vehicles[key] = { ...item, stale: true };
      changed = true;
    }
  }
  return !changed
    ? store
    : {
        ...store, vehicles,
        vehicleFrame: store.vehicleFrame?.filter(item => now - item.lastUpdated <= VEHICLE_STATE_TTL_MS)
          .map(item => isStale(item, now) ? { ...item, stale: true } : item),
      };
}

export function dashboardStoreReducer(
  store: DashboardStore,
  action: DashboardStoreAction,
): DashboardStore {
  switch (action.type) {
    case "status":
      return { ...store, status: action.status };
    case "reconnecting":
      return markStoreStale(store);
    case "prune": {
      let pruned = pruneExpiredVehicles(store, action.now);
      const advisories = { ...pruned.advisories };
      let changed = false;
      for (const [key, item] of Object.entries(advisories)) {
        if (action.now - item.lastUpdated > VEHICLE_STATE_TTL_MS && !pruned.vehicles[key]) {
          delete advisories[key];
          changed = true;
        } else if (!item.stale && isStale(item, action.now)) {
          advisories[key] = { ...item, stale: true };
          changed = true;
        }
      }
      if (changed) pruned = { ...pruned, advisories };
      const intersections = { ...pruned.intersections };
      for (const [key, item] of Object.entries(intersections)) {
        if (!item.stale && isStale(item, action.now)) {
          intersections[key] = { ...item, stale: true };
          pruned = { ...pruned, intersections };
        }
      }
      if (pruned.metrics && !pruned.metrics.stale && isStale(pruned.metrics, action.now)) {
        return { ...pruned, metrics: { ...pruned.metrics, stale: true } };
      }
      return pruned;
    }
    case "dropped-message":
      return { ...store, droppedMessages: store.droppedMessages + 1 };
    case "message": {
      const message = parseTopicMessage(action.value);
      const source = action.source ?? "live";
      if (!message) {
        return { ...store, droppedMessages: store.droppedMessages + 1 };
      }
      if (source === "mock") {
        if (
          (message.topic === "vyro/v1/intersection/state" &&
            store.hasLiveIntersectionData) ||
          ((message.topic === "vyro/v1/controller/command" ||
            message.topic === "vyro/v1/controller/ack") &&
            store.hasLiveCommandData) ||
          (message.topic === "vyro/v1/controller/decision" &&
            store.hasLiveDecisionData) ||
          (message.topic === "vyro/v1/metrics/snapshot" &&
            store.hasLiveMetricsData) ||
          (message.topic !== "vyro/v1/intersection/state" &&
            message.topic !== "vyro/v1/controller/command" &&
            message.topic !== "vyro/v1/controller/ack" &&
            message.topic !== "vyro/v1/metrics/snapshot")
        ) {
          return store;
        }
      }
      return updateMessage(store, message, action.receivedAt, source);
    }
  }
}
