# VYRO Architecture

## Live path

```mermaid
flowchart TD
    S["SUMO via TraCI"] <--> B["Bridge and congestion advisories"]
    B <-->|"States, commands, acknowledgements"| M["Authenticated Mosquitto"]
    M <--> A["FastAPI and subscriber"]
    A <-->|"Observations and decisions"| C["Estimator, controller and safety checks"]
    A --> L[("SQLite")]
    A <-->|"HTTP and WebSocket"| D["Dashboard via nginx or Vite"]
    A -. "optional local, advisory-only inference" .-> AI["Ollama LLM"]
```

The bridge calculates approach speeds and publishes a vehicle advisory on entry
to an observed congestion episode. The subscriber advertises readiness after
a successful matching SUBACK. MQTT credentials stay in the services. Vite
and nginx forward the dashboard's same-origin /api and /ws requests.
The API and dashboard are local demonstration services without user logins.
Keep all published ports restricted to loopback.

The optional Ollama advisor receives fresh aggregate observed queue counts only.
It returns a constrained congestion label and a signal to review; it cannot
publish commands and is not connected to the controller decision path.

The orchestrator waits for a new observation from each configured signal.
On timeout it processes only the fresh subset. Delayed intersection and
vehicle samples cannot replace newer snapshots. It uses simulated lane counts
and the pure controller. Near-stop-line probes have estimator unit coverage.
The live bridge does not publish map-matched distances to stop lines.

The bridge validates a command before changing TraCI state. A broker
interruption may strand in-flight commands. Compare the backend timeout
counter to the bridge reversion count separately. When telemetry stops, the
controller waits for new samples. Restart the bridge to resume simulation.
After a backend restart the policy defaults to stopped and fixed. Recheck
health and the live seed before starting VYRO again.

## Components

| Component | Owner | Language | Status |
| --- | --- | --- | --- |
| SUMO network and synthetic routes | P1 | XML / SUMO | simulated |
| TraCI integration | P1 | Python | implemented |
| Simulation bridge | P1 | Python | publishes vehicle/intersection state and rolling metrics; validates commands, applies them through TraCI, acknowledges them, and falls back to fixed time |
| Mosquitto MQTT broker | P3 | Mosquitto config | implemented |
| FastAPI, MQTT ingestion, state, WebSocket | P2/P3 | Python | implemented |
| Estimator | P2 | Python | v0 implemented for counts and map-matched probe observations |
| Detector and detector-count ingestion | P2/P3 | Pydantic / Python | simulated |
| Controller library: Webster baseline | P2 | Python | implemented |
| Controller phase selection | P2 | Python | pressure policy, starvation tracking, and configurable maximum-green cap implemented |
| Safety validation and preemption coordination | P2/P3 | Python | phase/minimum-green/transition validation implemented; preemption simulated |
| Congestion advisory agent | P3 | Python | runs in the simulation bridge |
| Local LLM traffic advisor | P2/P3 | Ollama / Python | optional, advisory-only; never selects or applies signal commands |
| SQLite message logging | P3 | Python / SQLite | implemented |
| React dashboard and network map | P4 | JavaScript / TypeScript / React | implemented |

## Message types and topics

The repository schemas are Pydantic models in `backend/src/vyro_backend/schemas/`
and have v0.2 JSON examples in `schemas/examples/`. The frozen topic namespace
is `vyro/v1/#`.

| Message type | Topic / event | Example or storage |
| --- | --- | --- |
| `VehicleState` | `vyro/v1/vehicle/state` | `schemas/examples/vehicle_state.json` |
| `IntersectionState` | `vyro/v1/intersection/state` | `schemas/examples/intersection_state.json` |
| `SignalCommand` | `vyro/v1/controller/command` | `schemas/examples/signal_command.json` |
| `ControllerAck` | `vyro/v1/controller/ack` | `schemas/examples/controller_ack.json` |
| `VehicleAdvisory` | `vyro/v1/vehicle/advisory` | `schemas/examples/vehicle_advisory.json` |
| `PreemptionRequest` | `vyro/v1/preemption/request` | `schemas/examples/preemption_request.json` |
| `MetricsSnapshot` | `vyro/v1/metrics/snapshot` | `schemas/examples/metrics_snapshot.json` |

Messages use JSON UTF-8, QoS 1, and a `schema_version` field. Schema freezing
to v1.0 is not yet complete.

`ControllerDecision` is a backend WebSocket event tagged
`vyro/v1/controller/decision`, not an MQTT publication. The backend also
persists each event to its SQLite decision log.

## Known limitations

- **Calibrated demand:** the Yerevan network uses synthetic routes and placeholder
  900-veh/h demand, not measured traffic counts. Webster results are therefore
  pipeline smoke tests, not measured-flow baselines.
- **Network completeness:** the selected OSM extract has clipped turn restrictions
  and disconnected fringe roads; its practical route coverage is not yet settled.
- **Controller policy:** pressure selection, per-phase starvation protection,
  and a 120-second default maximum-green cap are implemented. The current
  Yerevan programs each expose only one green phase, so the network cannot
  demonstrate competition among alternative green phases.
- **Live acceptance:** command application, acknowledgement, dashboard event,
  and broker-loss fallback paths have automated and recorded integration
  coverage. Re-run the current remote CI workflow and preserve a fresh
  five-minute all-signal run before declaring the gate complete.
- **Preemption integration:** preemption coordination exists as a Python helper,
  but its TraCI and MQTT operating behavior is not yet validated.

## December 4 M1 integration

SUMO and the P1 bridge publish `VehicleState`,
`IntersectionState`, and `MetricsSnapshot`; FastAPI/P3 ingests and logs
messages and WebSocket state; P2 estimates queues and decides phases; P3
publishes a batch of `SignalCommand` messages; P1 validates each phase,
applies it through TraCI, and publishes `ControllerAck` acknowledgements.
Controller decisions, including phase pressure and selected actions, are
persisted and broadcast to the dashboard. The dashboard retains a bounded
`MetricsSnapshot` history for live stopped-vehicle and mean-speed trends.

The Docker Compose stack owns Mosquitto, FastAPI, and the dashboard. Broker
loss is handled by the bridge's fixed-time fallback; acknowledgement loss is
logged as timeout and never reported as an applied command.

The headless P2/P1 experiment path uses libsumo and the pure controller
library directly. It does not consume MQTT or publish live state. Every
experiment record stores the git revision, policy, scenario, seed, network,
signals configuration, routes, UTC creation time, and metrics CSV.
