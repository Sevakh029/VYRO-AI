# MQTT topics

All VYRO MQTT messages use JSON UTF-8 payloads in the `vyro/v1/#` namespace.
Publish and subscribe with QoS 1.

| Topic | Direction | Schema |
| --- | --- | --- |
| `vyro/v1/vehicle/state` | vehicle/bridge -> backend | `VehicleState` |
| `vyro/v1/intersection/state` | bridge -> backend | `IntersectionState` |
| `vyro/v1/controller/command` | backend -> bridge | `SignalCommand` |
| `vyro/v1/controller/ack` | bridge -> backend | `ControllerAck` |
| `vyro/v1/vehicle/advisory` | backend/agent -> vehicle/dashboard | `VehicleAdvisory` |
| `vyro/v1/preemption/request` | controller -> bridge | `PreemptionRequest` |
| `vyro/v1/metrics/snapshot` | backend -> dashboard | `MetricsSnapshot` |

The backend also broadcasts a WebSocket event tagged
`vyro/v1/controller/decision`, containing the controller's per-phase pressure
and decisions. It is logged in SQLite and is not an MQTT publication.

Schemas use `schema_version`. v0.1 is the starting set and v0.2 changes are
additive, requiring Pydantic models, examples, controller adapters, dashboard
types, and tests to stay synchronized. Freeze to v1.0 only after v0.2 validation.

## Backend HTTP and WebSocket API

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/health` | GET | Backend and MQTT subscriber readiness. |
| `/state` | GET | Latest in-memory vehicle, intersection, command, and scenario state. |
| `/scenario` | POST | Start, stop, or reset the `fixed` or `vyro` policy. |
| `/metrics/command-latency` | GET | Command-to-acknowledgement latency histogram. |
| `/metrics/command-status` | GET | Pending command count, cumulative fallback count, and orchestrator running state. |
| `/metrics/ingestion` | GET | Per-topic received, accepted, and rejected message counters. |
| `/metrics/persistence` | GET | SQLite queue and write-latency metrics. |
| `/ws` | WebSocket | Validated MQTT messages and backend status/decision events. |

Valid `vyro/v1/vehicle/advisory` messages are schema-validated, persisted,
and broadcast over `/ws` with the MQTT topic attached. The dashboard recognizes
the same topic and stores advisories by vehicle ID. Invalid advisory payloads
are rejected by backend validation and do not become WebSocket events. The
shared contract requires a UTC timestamp but defines no maximum message age, so
the backend does not reject an otherwise valid advisory solely because it is
old.

The congestion detector currently has no backend/MQTT event contract or
WebSocket alert event. Do not infer a topic or payload until P2 supplies the
integration contract; the D08.08 handoff remains an explicit dependency.

## Backend command and acknowledgement flow

The backend validates `SignalCommand` payloads and publishes them with QoS 1 on
`vyro/v1/controller/command`. It subscribes to `vyro/v1/controller/ack`, validates
`ControllerAck` payloads, and matches each ack to a pending command by
`command_id`. Applied, rejected, timeout, unmatched, and publication-failure
outcomes are recorded by the command bus. An unmatched or timed-out ack is never
treated as successful application.
