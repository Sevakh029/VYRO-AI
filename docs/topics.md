# MQTT topics

All VYRO MQTT messages use JSON UTF-8 payloads in the `vyro/v1/#` namespace.
Publish and subscribe with QoS 1.

| Topic | Direction | Schema |
| --- | --- | --- |
| `vyro/v1/vehicle/state` | vehicle/bridge -> backend | `VehicleState` |
| `vyro/v1/intersection/state` | bridge -> backend | `IntersectionState` |
| `vyro/v1/controller/command` | backend -> bridge | `SignalCommand` |
| `vyro/v1/controller/ack` | bridge -> backend | `ControllerAck` |
| `vyro/v1/vehicle/advisory` | bridge advisory agent -> backend -> dashboard | `VehicleAdvisory` |
| `vyro/v1/preemption/request` | controller -> bridge | `PreemptionRequest` |
| `vyro/v1/metrics/snapshot` | bridge -> backend -> dashboard | `MetricsSnapshot` |

The backend also broadcasts a WebSocket event tagged
`vyro/v1/controller/decision`, containing the controller's per-phase pressure
and decisions. It is logged in SQLite and is not an MQTT publication.

Schemas use `schema_version`. v0.1 is the starting set and v0.2 changes are
additive, requiring Pydantic models, examples, controller adapters, dashboard
types, and tests to stay synchronized. Freeze to v1.0 only after v0.2 validation.

## Backend HTTP and WebSocket API

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/health` | GET | MQTT readiness after successful subscription acknowledgement. |
| `/state` | GET | Latest accepted intersection, command and scenario state plus up to 10,000 recent vehicle identities. |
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

The agent emits an advisory when an observed vehicle enters a congested
approach. It retries a failed MQTT submission on the next matching sample.
It suppresses repeated notices during continuous observation of that vehicle
on that congested edge. A new episode can follow an observation gap. An
advisory records an observation and does not authorize a driving action.
The UI marks data older than five seconds as stale. The dashboard uses its
own origin for /ws and /api by default. Override VITE_BACKEND_WS_HOST only
when an explicitly separate development backend is required.

The bridge passes congestion and observation IDs in MetricsSnapshot.
See [the interface contracts](contracts.md) for semantics. The dashboard
proxies /api requests to the backend. Scenario actions operate on backend
state. They do not change the route seed or restart the bridge.

## Backend command and acknowledgement flow

Reset stops new decisions and clears the scenario snapshot. It preserves
pending command IDs until acknowledgement or timeout. The bus emits pending
before the MQTT handoff. The most recent 10,000 terminal command identities
are retained for duplicate and delayed acknowledgement matching. Older
acknowledgements outside that window can become unknown. SQLite retains
the separate command and acknowledgement records for reconciliation.

The backend validates `SignalCommand` payloads and publishes them with QoS 1 on
`vyro/v1/controller/command`. It subscribes to `vyro/v1/controller/ack`, validates
`ControllerAck` payloads, and matches each ack to a pending command by
`command_id`. Applied, rejected, timeout, unmatched, and publication-failure
outcomes are recorded by the command bus. An unmatched or timed-out ack is never
treated as successful application.
