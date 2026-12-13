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
| Simulation bridge | P1 | Python | implemented for `VehicleState`; other commands planned |
| Mosquitto MQTT broker | P1/P2 | Mosquitto config | implemented |
| FastAPI, MQTT ingestion, state, WebSocket | P2/P3 | Python | implemented |
| Estimator | P2/P3 | Python | proposed |
| Detector and detector-count ingestion | P2/P3 | Pydantic / Python | simulated |
| Controller library: Webster baseline | P2 | Python | implemented |
| Controller phase selection | P2 | Python | proposed |
| Safety validation and preemption coordination | P2/P3 | Python | simulated |
| Vehicle agents and synthetic advisories | P3 | Python | simulated |
| SQLite message logging | P3 | Python / SQLite | implemented |
| React dashboard and network map | P4 | JavaScript / TypeScript / React | implemented |

## Message types and topics

The repository schemas are Pydantic models in `backend/src/vyro_backend/schemas/`
and have v0.2 JSON examples in `schemas/examples/`. The frozen topic namespace
is `vyro/v1/#`.

| Message type | MQTT topic | Example file |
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

## Dashboard integration contracts

The dashboard connects to the FastAPI WebSocket at `/ws`. The backend subscribes
to `vyro/v1/#`, validates MQTT payloads with the Pydantic schemas, then
broadcasts each accepted JSON payload with its MQTT `topic` added. The dashboard
consumes these topics:

| Topic | Dashboard handling |
| --- | --- |
| `vyro/v1/vehicle/state` | `vehicle_id`, `latitude`, `longitude`, `speed_mps`, `heading_deg`, `timestamp`, `schema_version` |
| `vyro/v1/intersection/state` | `intersection_id`, `phase_id`, `time_in_phase_s`, `detector_counts`, `timestamp`, `schema_version` |
| `vyro/v1/controller/command` | `command_id`, `signal_id`, `phase`, `hold_s`, `reason`, `ts_utc`, `schema_version` |
| `vyro/v1/controller/ack` | `command_id`, `signal_id`, `phase`, `hold_s`, `applied`, `reason`, `ts_utc`, `schema_version` |
| `vyro/v1/vehicle/advisory` | `vehicle_id`, `advisory_type`, `message`, `timestamp`, `schema_version` |
| `vyro/v1/metrics/snapshot` | `vehicle_count`, `mean_speed_mps`, `stopped_vehicle_count`, `timestamp`, `schema_version` |
| `vyro/v1/preemption/request` | Validated by the dashboard parser; currently not rendered |

`MetricsSnapshot` does not currently define mean waiting time. There is also no
decision-log WebSocket message in the backend schema set. The dashboard must
show these values as unavailable unless an upstream contract is added; local
demo fixtures are opt-in and labeled as mock data.

The run-status panel uses `GET /state`, whose response includes a `scenario`
object (`name`, `status`, `policy`), and `POST /scenario`. The request fields
are `name`, `action` (`start`, `stop`, or `reset`), and `policy` (`fixed` or
`vyro`); the response is the updated scenario object. `GET /health` reports
backend and MQTT connectivity. These REST endpoints do not replace the
WebSocket stream for live vehicle, signal, command, acknowledgement, advisory,
or metric data.

The network layer is the checked-in GeoJSON, while live vehicle markers and
estimated road-edge speeds come only from WebSocket `VehicleState` messages.
Comparison data are read only from user-selected experiment CSV files; no
simulator ground-truth state is consumed by the dashboard.

## Known unknowns for Week 2

- **Calibrated demand:** the Yerevan network uses synthetic routes and placeholder
  900-veh/h demand, not measured traffic counts.
- **Network completeness:** the selected OSM extract has clipped turn restrictions
  and disconnected fringe roads; its practical route coverage is not yet settled.
- **Controller policy:** the current `decide()` API holds the observed phase; a
  validated queue-pressure or Webster dynamic policy is proposed.
- **TraCI command integration:** MQTT command and acknowledgement schemas exist,
  but applying live phase changes and reporting end-to-end acknowledgements to
  SUMO remain planned.
- **Preemption integration:** preemption coordination exists as a Python helper,
  but its TraCI and MQTT operating behavior is not yet validated.
