# VYRO Architecture

## Component diagram

```mermaid
flowchart LR
    SUMO[SUMO network and vehicles] -->|TraCI| BRIDGE[Simulation Bridge]
    BRIDGE -->|publish| MQTT[Mosquitto MQTT broker]
    MQTT -->|vehicle/intersection state| CENTRAL

    subgraph CENTRAL["Central Service"]
        API[FastAPI]
        EST[Estimator<br/>planned]
        DET[Detector<br/>planned]
        CTRL[Controller library]
        SAFE[Safety layer]
        API --> EST
        EST --> DET
        DET --> CTRL
        CTRL --> SAFE
    end

    MQTT <-->|commands and acknowledgements| CENTRAL
    CENTRAL --> VEH[Vehicle Agents]
    CENTRAL --> WS[WebSocket]
    WS --> DASH[React dashboard]
    CENTRAL --> SQL[(SQLite logging)]

    SUMO -.->|headless mode| CTRL
```

In headless mode, SUMO or a test runner calls the pure `vyro_controller`
library directly; it does not use MQTT or simulator ground truth. The
architecture diagram is the target integration: some components are not yet
implemented in the running system.

## Components

| Component | Owner | Language | Status |
| --- | --- | --- | --- |
| SUMO network and synthetic routes | P1 | XML / SUMO | simulated |
| TraCI integration | P1 | Python | implemented |
| Simulation bridge | P1 | Python | publishes vehicle/intersection state and rolling metrics; validates commands, applies them through TraCI, acknowledges them, and falls back to fixed time |
| Mosquitto MQTT broker | P1/P2 | Mosquitto config | implemented |
| FastAPI, MQTT ingestion, state, WebSocket | P2/P3 | Python | implemented |
| Estimator | P2 | Python | v0 implemented for counts and map-matched probe observations |
| Detector and detector-count ingestion | P2/P3 | Pydantic / Python | simulated |
| Controller library: Webster baseline | P2 | Python | implemented |
| Controller phase selection | P2 | Python | pressure policy, starvation tracking, and configurable maximum-green cap implemented |
| Safety validation and preemption coordination | P2/P3 | Python | phase/minimum-green/transition validation implemented; preemption simulated |
| Vehicle agents and synthetic advisories | P3 | Python | simulated |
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

The M1 live path is: SUMO and the P1 bridge publish `VehicleState`,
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
