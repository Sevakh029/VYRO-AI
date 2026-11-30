import type { TrackedItem } from "../store";
import type { AckMessage, CommandMessage, IntersectionState } from "../types";

interface PerSignalPanelProps {
  intersections: Record<string, TrackedItem<IntersectionState>>;
  history: TrackedItem<CommandMessage | AckMessage>[];
  now?: number;
}

export function PerSignalPanel({
  intersections,
  history,
  now = Date.now(),
}: PerSignalPanelProps) {
  const signalIds = [...new Set([
    ...Object.keys(intersections),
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
            const latestAck = history
              .filter(
                (item) =>
                  item.value.topic === "vyro/v1/controller/ack" &&
                  "signal_id" in item.value &&
                  item.value.signal_id === signalId,
              )
              .sort((left, right) => right.lastUpdated - left.lastUpdated)[0]?.value;
            const acknowledgement =
              latestAck && "applied" in latestAck
                ? latestAck.applied
                  ? "Applied"
                  : "Rejected"
                : "Pending";
            const elapsed =
              timeInPhase === null
                ? "—"
                : `${Math.max(0, Math.floor(timeInPhase + Math.max(0, (now - (intersections[signalId]?.lastUpdated ?? now)) / 1000)))} s`;

            return (
              <article className="per-signal-card" key={signalId}>
                <h3>{signalId}</h3>
                <dl>
                  <dt>Phase</dt>
                  <dd>{phase === undefined ? "No data" : String(phase)}</dd>
                  <dt>Time in phase</dt>
                  <dd>{elapsed}</dd>
                  <dt>Last command</dt>
                  <dd>
                    {latestCommand && "phase" in latestCommand
                      ? `Phase ${latestCommand.phase}`
                      : "None"}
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
