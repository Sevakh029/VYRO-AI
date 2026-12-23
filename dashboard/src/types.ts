export type WebSocketTopic =
  | "vyro/v1/vehicle/state"
  | "vyro/v1/intersection/state"
  | "vyro/v1/controller/command"
  | "vyro/v1/controller/ack"
  | "vyro/v1/controller/decision"
  | "vyro/v1/vehicle/advisory"
  | "vyro/v1/metrics/snapshot"
  | "vyro/v1/preemption/request";

interface TimestampFields {
  schema_version: string;
  ts_utc?: string;
  timestamp?: string;
  [key: string]: unknown;
}

export interface VehicleState extends TimestampFields {
  vehicle_id: string;
  latitude: number;
  longitude: number;
  speed_mps: number;
  heading_deg: number;
  vehicle_type?: "car" | "minibus" | "truck" | "emergency" | "unknown";
  edge_id?: string;
}

export interface IntersectionState extends TimestampFields {
  signal_id?: string;
  intersection_id?: string;
  phase?: string | number;
  phase_id?: string | number;
  time_in_phase_s?: number;
  detector_counts?: Record<string, number>;
  lane_queue_counts?: Record<string, number> | null;
}

interface SignalIdentity {
  command_id: string;
  reason: string;
}

export interface SignalCommand extends TimestampFields, SignalIdentity {
  signal_id: string;
  phase: string | number;
  hold_s: number;
  ts_utc: string;
}

export interface LegacySignalCommand extends TimestampFields, SignalIdentity {
  intersection_id: string;
  phase_id: string | number;
  hold_s?: number;
}

export interface ControllerAck extends TimestampFields, SignalIdentity {
  command_id: string;
  signal_id: string;
  phase: string | number;
  hold_s: number;
  applied: boolean;
  ts_utc: string;
}

export interface CommandLifecycleStatus extends TimestampFields {
  topic: "vyro/v1/controller/ack";
  command_id: string;
  signal_id: string;
  status:
    | "pending"
    | "applied"
    | "rejected"
    | "delayed_applied"
    | "delayed_rejected"
    | "publish_failed"
    | "timeout"
    | "duplicate"
    | "unknown";
  reason?: string;
  ts_utc: string;
}

export interface ControllerDecision extends TimestampFields {
  signal_id: string;
  state_phase: number | string;
  time_in_phase_s: number;
  phase_wait_s?: Record<string, number>;
  pressure_per_phase: Record<string, number>;
  decisions: {
    action: {
      phase_id?: number | string;
      phase?: number | string;
      hold_s?: number;
      reason?: string;
    };
    safety: string;
  }[];
}

export interface LegacyControllerAck extends TimestampFields, SignalIdentity {
  command_id: string;
  intersection_id: string;
  phase_id?: string | number;
  hold_s?: number;
  applied: boolean;
}

export interface MetricsSnapshot extends TimestampFields {
  vehicle_count: number;
  mean_speed_mps: number;
  stopped_vehicle_count: number;
  mean_waiting_time_s: number;
  seed?: number | null;
  scenario_label?: string | null;
  fallback_count?: number | null;
  observed_approaches?: string[] | null;
  congested_approaches?: string[] | null;
}

export interface AuxiliaryTopicMessage {
  topic: "vyro/v1/vehicle/advisory" | "vyro/v1/preemption/request";
  vehicle_id?: string;
  command_id?: string;
  ts_utc?: string;
  timestamp?: string;
  [key: string]: unknown;
}

export type CommandMessage =
  | (SignalCommand & { topic: "vyro/v1/controller/command" })
  | (LegacySignalCommand & { topic: "vyro/v1/controller/command" });

export type AckMessage =
  | (ControllerAck & { topic: "vyro/v1/controller/ack" })
  | CommandLifecycleStatus
  | (LegacyControllerAck & { topic: "vyro/v1/controller/ack" });

export type DashboardMessage =
  | (VehicleState & { topic: "vyro/v1/vehicle/state" })
  | (IntersectionState & { topic: "vyro/v1/intersection/state" })
  | CommandMessage
  | AckMessage
  | (ControllerDecision & { topic: "vyro/v1/controller/decision" })
  | (MetricsSnapshot & { topic: "vyro/v1/metrics/snapshot" })
  | AuxiliaryTopicMessage;

export type WebSocketStatus = "connecting" | "open" | "reconnecting" | "closed";

export const STALE_THRESHOLD_MS = 5_000;
export const VEHICLE_STATE_TTL_MS = 15_000;

const WEB_SOCKET_TOPICS: readonly WebSocketTopic[] = [
  "vyro/v1/vehicle/state",
  "vyro/v1/intersection/state",
  "vyro/v1/controller/command",
  "vyro/v1/controller/ack",
  "vyro/v1/controller/decision",
  "vyro/v1/vehicle/advisory",
  "vyro/v1/metrics/snapshot",
  "vyro/v1/preemption/request",
];

const COMMAND_LIFECYCLE_STATUSES = [
  "pending",
  "applied",
  "rejected",
  "delayed_applied",
  "delayed_rejected",
  "publish_failed",
  "timeout",
  "duplicate",
  "unknown",
] as const;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function isCommandLifecycleStatus(
  value: unknown,
): value is CommandLifecycleStatus {
  return (
    isRecord(value) &&
    value.topic === "vyro/v1/controller/ack" &&
    isNonEmptyString(value.command_id) &&
    isNonEmptyString(value.signal_id) &&
    (value.reason === undefined || typeof value.reason === "string") &&
    COMMAND_LIFECYCLE_STATUSES.some((status) => status === value.status) &&
    isValidTimestamp(value.ts_utc) &&
    hasValidTimestampFields(value)
  );
}

export function isWebSocketTopic(value: unknown): value is WebSocketTopic {
  return (
    typeof value === "string" &&
    WEB_SOCKET_TOPICS.some((topic) => topic === value)
  );
}

function isNonEmptyString(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}

function isFiniteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

export function isValidTimestamp(value: unknown): boolean {
  return (
    typeof value === "string" &&
    /T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)$/.test(value) &&
    Number.isFinite(Date.parse(value))
  );
}

function hasValidTimestampFields(value: Record<string, unknown>): boolean {
  return (
    typeof value.schema_version === "string" &&
    (value.ts_utc === undefined || isValidTimestamp(value.ts_utc)) &&
    (value.timestamp === undefined || isValidTimestamp(value.timestamp))
  );
}

function isVehicleState(
  value: Record<string, unknown>,
): value is VehicleState & { topic: "vyro/v1/vehicle/state" } {
  return (
    value.topic === "vyro/v1/vehicle/state" &&
    hasValidTimestampFields(value) &&
    isNonEmptyString(value.vehicle_id) &&
    isFiniteNumber(value.latitude) && Math.abs(value.latitude) <= 90 &&
    isFiniteNumber(value.longitude) && Math.abs(value.longitude) <= 180 &&
    isFiniteNumber(value.speed_mps) && value.speed_mps >= 0 &&
    isFiniteNumber(value.heading_deg) &&
    (value.edge_id === undefined ||
      value.edge_id === null ||
      isNonEmptyString(value.edge_id)) &&
    (value.vehicle_type === undefined ||
      ["car", "minibus", "truck", "emergency", "unknown"].some(
        (vehicleType) => vehicleType === value.vehicle_type,
      ))
  );
}

function isIntersectionState(
  value: Record<string, unknown>,
): value is IntersectionState & { topic: "vyro/v1/intersection/state" } {
  const hasIdentity =
    isNonEmptyString(value.signal_id) ||
    isNonEmptyString(value.intersection_id);
  const hasPhase =
    isNonEmptyString(value.phase) ||
    isFiniteNumber(value.phase) ||
    isNonEmptyString(value.phase_id) ||
    isFiniteNumber(value.phase_id);
  const counts = value.detector_counts;

  return (
    value.topic === "vyro/v1/intersection/state" &&
    hasValidTimestampFields(value) &&
    hasIdentity &&
    hasPhase &&
    (value.time_in_phase_s === undefined ||
      isFiniteNumber(value.time_in_phase_s)) &&
    (value.lane_queue_counts == null ||
      (isRecord(value.lane_queue_counts) && Object.values(value.lane_queue_counts)
        .every((count) => isFiniteNumber(count) && count >= 0 && Number.isInteger(count)))) &&
    (counts === undefined ||
      (isRecord(counts) && Object.values(counts).every(isFiniteNumber)))
  );
}

function isSignalCommand(
  value: Record<string, unknown>,
): value is CommandMessage {
  const canonical = value.signal_id !== undefined || value.phase !== undefined;
  const identity = canonical
    ? isNonEmptyString(value.signal_id) &&
      (isNonEmptyString(value.phase) || isFiniteNumber(value.phase)) &&
      isFiniteNumber(value.hold_s) &&
      value.hold_s > 0 &&
      isValidTimestamp(value.ts_utc)
    : isNonEmptyString(value.intersection_id) &&
      (isNonEmptyString(value.phase_id) || isFiniteNumber(value.phase_id));

  return (
    value.topic === "vyro/v1/controller/command" &&
    hasValidTimestampFields(value) &&
    isNonEmptyString(value.command_id) &&
    isNonEmptyString(value.reason) &&
    identity &&
    (value.hold_s === undefined ||
      (isFiniteNumber(value.hold_s) && value.hold_s > 0))
  );
}

function isControllerAck(
  value: Record<string, unknown>,
): value is AckMessage {
  if (isCommandLifecycleStatus(value)) return true;

  const canonical = value.signal_id !== undefined || value.phase !== undefined;
  const identity = canonical
    ? isNonEmptyString(value.signal_id) &&
      (isNonEmptyString(value.phase) || isFiniteNumber(value.phase)) &&
      isFiniteNumber(value.hold_s) &&
      value.hold_s > 0 &&
      isValidTimestamp(value.ts_utc)
    : isNonEmptyString(value.intersection_id) &&
      (value.phase_id === undefined ||
        isNonEmptyString(value.phase_id) ||
        isFiniteNumber(value.phase_id));

  return (
    value.topic === "vyro/v1/controller/ack" &&
    hasValidTimestampFields(value) &&
    isNonEmptyString(value.command_id) &&
    isNonEmptyString(value.reason) &&
    typeof value.applied === "boolean" &&
    identity &&
    (value.hold_s === undefined ||
      (isFiniteNumber(value.hold_s) && value.hold_s > 0))
  );
}

function isMetricsSnapshot(
  value: Record<string, unknown>,
): value is MetricsSnapshot & { topic: "vyro/v1/metrics/snapshot" } {
  return (
    value.topic === "vyro/v1/metrics/snapshot" &&
    hasValidTimestampFields(value) &&
    isFiniteNumber(value.vehicle_count) && Number.isInteger(value.vehicle_count) && value.vehicle_count >= 0 &&
    isFiniteNumber(value.mean_speed_mps) && value.mean_speed_mps >= 0 &&
    isFiniteNumber(value.stopped_vehicle_count) && Number.isInteger(value.stopped_vehicle_count) &&
    value.stopped_vehicle_count >= 0 && value.stopped_vehicle_count <= value.vehicle_count &&
    [value.observed_approaches, value.congested_approaches].every(
      (ids) => ids == null || (Array.isArray(ids) && ids.every(isNonEmptyString)),
    ) &&
    [value.seed, value.fallback_count].every(
      (n) => n == null || (isFiniteNumber(n) && Number.isInteger(n) && n >= 0),
    ) &&
    (value.scenario_label == null || isNonEmptyString(value.scenario_label)) &&
    isFiniteNumber(value.mean_waiting_time_s)
  );
}

function isControllerDecision(
  value: Record<string, unknown>,
): value is ControllerDecision & { topic: "vyro/v1/controller/decision" } {
  const pressure = value.pressure_per_phase;
  const decisions = value.decisions;
  return (
    value.topic === "vyro/v1/controller/decision" &&
    hasValidTimestampFields(value) &&
    isNonEmptyString(value.signal_id) &&
    (isNonEmptyString(value.state_phase) ||
      isFiniteNumber(value.state_phase)) &&
    isFiniteNumber(value.time_in_phase_s) &&
    value.time_in_phase_s >= 0 &&
    isRecord(pressure) &&
    Object.values(pressure).every(isFiniteNumber) &&
    Array.isArray(decisions) &&
    decisions.every((item) => {
      if (!isRecord(item) || !isRecord(item.action)) return false;
      const actionPhase = item.action.phase_id ?? item.action.phase;
      return (
        (isNonEmptyString(actionPhase) || isFiniteNumber(actionPhase)) &&
        isNonEmptyString(item.action.reason) &&
        isNonEmptyString(item.safety) &&
        (item.action.hold_s === undefined ||
          (isFiniteNumber(item.action.hold_s) && item.action.hold_s > 0))
      );
    })
  );
}

function isAuxiliaryTopicMessage(
  value: Record<string, unknown>,
): value is Record<string, unknown> & AuxiliaryTopicMessage {
  return (
    (value.topic === "vyro/v1/vehicle/advisory" ||
      value.topic === "vyro/v1/preemption/request") &&
    typeof value.schema_version === "string" &&
    (value.vehicle_id === undefined || isNonEmptyString(value.vehicle_id)) &&
    (value.command_id === undefined || isNonEmptyString(value.command_id)) &&
    (value.ts_utc === undefined || isValidTimestamp(value.ts_utc)) &&
    (value.timestamp === undefined || isValidTimestamp(value.timestamp))
  );
}

export function parseTopicMessage(value: unknown): DashboardMessage | null {
  if (!isRecord(value) || !isWebSocketTopic(value.topic)) return null;

  switch (value.topic) {
    case "vyro/v1/vehicle/state":
      return isVehicleState(value) ? value : null;
    case "vyro/v1/intersection/state":
      return isIntersectionState(value) ? value : null;
    case "vyro/v1/controller/command":
      return isSignalCommand(value) ? value : null;
    case "vyro/v1/controller/ack":
      return isControllerAck(value) ? value : null;
    case "vyro/v1/controller/decision":
      return isControllerDecision(value) ? value : null;
    case "vyro/v1/metrics/snapshot":
      return isMetricsSnapshot(value) ? value : null;
    case "vyro/v1/vehicle/advisory":
    case "vyro/v1/preemption/request":
      return isAuxiliaryTopicMessage(value) ? value : null;
  }
}

export function messageTimestamp(
  message: DashboardMessage,
  receivedAt: number,
): number {
  const timestamp = message.ts_utc ?? message.timestamp;
  if (typeof timestamp !== "string") return receivedAt;
  const parsed = Date.parse(timestamp);
  return Number.isFinite(parsed) ? parsed : receivedAt;
}
