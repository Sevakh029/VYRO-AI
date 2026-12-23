import type { TrackedItem } from "../store";
import type {
  AckMessage,
  CommandMessage,
  ControllerDecision,
  IntersectionState,
} from "../types";
import { isCommandLifecycleStatus, STALE_THRESHOLD_MS } from "../types";

interface PerSignalPanelProps {
  intersections: Record<string, TrackedItem<IntersectionState>>;
  history: TrackedItem<CommandMessage | AckMessage>[];
  decisions?: Record<string, TrackedItem<ControllerDecision>>;
  now?: number;
}

export function PerSignalPanel({
  intersections,
  history,
  decisions = {},
  now = Date.now(),
}: PerSignalPanelProps) {
  const signalIds = [...new Set([
    ...Object.keys(intersections),
    ...Object.keys(decisions),
    ...history
      .map((item) => item.value)
      .filter((value) => "signal_id" in value)
      .map((value) => String(value.signal_id)),
  ])].sort();

  return (
    <section className="card per-signal-panel" aria-labelledby="per-signal-heading">
      <div className="panel-heading">
        <h2 id="per-signal-heading">Per-signal status</h2>
        <p>Current phase, time in phase, and latest command acknowledgement.</p>
      </div>
      {signalIds.length === 0 ? (
        <p className="per-signal-empty">No signal observations yet.</p>
      ) : (
        <div className="per-signal-grid">
          {signalIds.map((signalId) => {
            const state = intersections[signalId]?.value;
            const phase = state?.phase ?? state?.phase_id;
            const timeInPhase =
              typeof state?.time_in_phase_s === "number"
                ? state.time_in_phase_s
                : null;
            const commands = history
              .filter(
                (item) =>
                  item.value.topic === "vyro/v1/controller/command" &&
                  "signal_id" in item.value &&
                  item.value.signal_id === signalId,
              )
              .sort((left, right) => right.lastUpdated - left.lastUpdated);
            const latestCommand = commands[0]?.value;
            const latestCommandItem = commands[0];
            const latestAckItem = latestCommand
              ? history
              .filter(
                (item) =>
                  item.value.topic === "vyro/v1/controller/ack" &&
                  "signal_id" in item.value &&
                  item.value.signal_id === signalId &&
                  item.value.command_id === latestCommand.command_id,
              )
              .sort((left, right) => right.lastUpdated - left.lastUpdated)[0]
              : undefined;
            const decision = decisions[signalId];
            const latestDecision = decision && !decision.stale &&
              now - decision.lastUpdated <= STALE_THRESHOLD_MS ? decision.value : undefined;
            const latestDecisionAction = latestDecision?.decisions.at(-1)?.action;
            const decisionPhase =
              latestDecisionAction?.phase_id ?? latestDecisionAction?.phase;
            const phasePressure =
              decisionPhase === undefined
                ? null
                : latestDecision?.pressure_per_phase[String(decisionPhase)];
            const commandIsStale =
              latestCommandItem !== undefined &&
              latestCommandItem.stale;
            const ackIsStale =
              latestAckItem !== undefined &&
              latestAckItem.stale;
            let acknowledgement = "None";
            if (latestCommandItem) {
              if (
                latestAckItem &&
                isCommandLifecycleStatus(latestAckItem.value)
              ) {
                const status = latestAckItem.value.status;
                const labels: Record<typeof status, string> = {
                  pending: "Pending",
                  applied: "Applied",
                  rejected: "Rejected",
                  delayed_applied: "Delayed (applied)",
                  delayed_rejected: "Delayed (rejected)",
                  publish_failed: "Publication failed",
                  timeout: "Timed out",
                  duplicate: "Duplicate",
                  unknown: "Unknown",
                };
                acknowledgement = labels[status];
                if (ackIsStale) acknowledgement += " (stale)";
              } else if (latestAckItem && "applied" in latestAckItem.value) {
                acknowledgement = latestAckItem.value.applied
                  ? "Applied"
                  : "Rejected";
                if (ackIsStale) acknowledgement += " (stale)";
              } else if (commandIsStale) {
                acknowledgement = "Stale";
              } else {
                acknowledgement = "Pending";
              }
            }
            const stateIsStale =
              intersections[signalId] !== undefined &&
              (intersections[signalId].stale ||
                now - intersections[signalId].lastUpdated > STALE_THRESHOLD_MS);
            const elapsed =
              timeInPhase === null
                ? "—"
                : `${Math.max(0, Math.floor(timeInPhase))} s`;

            return (
              <article className="per-signal-card" id={"signal-" + signalId} key={signalId}>
                <h3>{signalId}</h3>
                <dl>
                  <dt>Phase</dt>
                  <dd>
                    {phase === undefined
                      ? "No data"
                      : stateIsStale
                        ? `Stale (${String(phase)})`
                        : String(phase)}
                  </dd>
                  <dt>Time in phase</dt>
                  <dd>{stateIsStale ? "Stale" : elapsed}</dd>
                  <dt>Last command</dt>
                  <dd>
                    {latestCommand && "phase" in latestCommand
                      ? `Phase ${latestCommand.phase}`
                      : "None"}
                  </dd>
                  <dt>Why this phase?</dt>
                  <dd>{latestDecisionAction?.reason ?? "No decision data"}</dd>
                  <dt>Phase pressure</dt>
                  <dd>
                    {typeof phasePressure === "number"
                      ? phasePressure.toFixed(1)
                      : "—"}
                  </dd>
                  <dt>Acknowledgement</dt>
                  <dd>{acknowledgement}</dd>
                </dl>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
