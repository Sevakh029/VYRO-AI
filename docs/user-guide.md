# VYRO dashboard user guide

Follow the [Windows startup instructions](../README.md) and
[walkthrough](demo-script.md). Compose serves the dashboard on port 5173,
the backend on 8000, and MQTT on 1884. The Vite dev server is an alternative
for UI development. Run npm ci and npm run dev in dashboard only when the
Compose dashboard port is unused.

### Live dashboard

The live dashboard displays MetricsSnapshot cards and trends, the network map,
signal state, controller command/ack history, run status, congestion-alert
feed state, and network-health measurements. Data comes from the backend
WebSocket or documented backend HTTP endpoints. Map edge speed is an estimate
from fresh WebSocket vehicle locations and the static network geometry; it is
not simulator ground truth.

Loading, error, empty, and stale states are explicit. A **Stale data** badge
means retained WebSocket data has not been refreshed. On a recovered socket,
the badge clears as fresh messages arrive for the retained streams.

### Scenario controls

The policy selector chooses the next backend start action. Start controller
requires fresh normal-demand telemetry. Stop controller and Reset backend
operate on backend state. SUMO continues until the bridge exits. A fixed
selection alone cannot establish a completed fixed-time experiment.
The seed comes from the bridge. Use a new launch to restart the simulation.

### Policy comparison

The comparison link opens a section of the same page. The dashboard reads
/mvp-verified.csv, generated before the build by the verifier. Check the
ten pairs, source row counts and population deviations before presenting.
An empty page, partial CSV, historical sample or mock fixture is insufficient.

### Faults and recovery

A disconnected feed marks retained observations stale. Reconnect with the
same stack and check for fresh telemetry and new command IDs. Acknowledged
commands include explicit rejections. The fallback counter records actual
signal reversions. Follow the kill-test checklist on an isolated stack only.
Retain failed runs and restart the full demonstration sequence after fixes.


### Interruptions and advisories

A congested approach with a new observed vehicle can trigger a notice in
the live summary and vehicle popup. A stale notice describes a past
observation. Vehicle samples older than five seconds are marked stale and
drop from the map after fifteen seconds. Check the signal labels and
fresh KPI feed even when the WebSocket says Live. That label reports a
socket connection. A broker interruption can still stop telemetry.

[Candidate checks](candidate-checks.md) cover the presentation procedure,
scope of each recovery test, backups and second-machine verification.
