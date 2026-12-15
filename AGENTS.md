# VYRO Repository Agent Guide

## Architecture

- `controller/` owns the pure-Python traffic-control library. It must not depend on MQTT,
  FastAPI, SUMO, TraCI, file I/O, or simulator ground-truth data.
- `backend/` owns FastAPI, MQTT ingestion, in-memory state, logging, and WebSocket APIs.
- `mosquitto/` owns broker configuration.
- `docs/` owns cross-team architecture and working records.
- `sim/` owns P1 SUMO network conversion, net analysis, TraCI and export tools.
- `schemas/` owns the shared example JSON payloads.
- `agents/` owns agent-specific operational configuration and .gitkeep placeholders.
- `experiments/` owns experiment metadata and source CSV references; result output is gitignored.
- `dashboard/` is P4-owned React/TypeScript dashboard code.
- P1 owns SUMO networks and TraCI integration.
- P2 owns schemas of estimator/controller behavior and pure control algorithms.
- P4 owns the React dashboard and network map.

## MQTT Topics

Frozen topics in the vyro/v1 namespace:

- `vyro/v1/vehicle/state`
- `vyro/v1/intersection/state`
- `vyro/v1/controller/command`
- `vyro/v1/controller/ack`
- `vyro/v1/vehicle/advisory`
- `vyro/v1/metrics/snapshot`

Schemas use a `schema_version` field. v0.1 is the starting schema set.
The v0.2 change set is applied in the Phase 4 PR and must be additive.
Every change updates Pydantic models, examples, adapters, dashboard types, and tests.
Freeze to v1.0 only after v0.2 validation is complete; it is not a current freeze.
Backend Pydantic models are authoritative. P2 proposes schema changes by PR.

Use the `vyro/v1/#` namespace and JSON UTF-8 payloads.

## Dashboard Contracts and Boundaries

D11.07's final contract set is not present in the repository. The following
records the current implementation only; it is not a new schema freeze.

- The dashboard is a read-only client of backend WebSocket/HTTP APIs and
  user-selected source CSVs. It must not publish MQTT messages or read SUMO,
  TraCI, or simulator ground truth.
- The backend `/ws` currently forwards validated messages from
  `vyro/v1/vehicle/state`, `vyro/v1/intersection/state`,
  `vyro/v1/controller/command`, `vyro/v1/controller/ack`,
  `vyro/v1/vehicle/advisory`, `vyro/v1/metrics/snapshot`, and
  `vyro/v1/preemption/request`. The WebSocket message includes its MQTT topic.
- `MetricsSnapshot` currently provides `vehicle_count`, `mean_speed_mps`,
  `stopped_vehicle_count`, timestamp, and `schema_version`. Mean waiting time
  is optional and is unavailable when omitted.
- `GET /state` returns current in-memory state, including scenario name,
  status, and policy. It does not provide a run seed. `POST /scenario` accepts
  `name`, `action` (`start`, `stop`, or `reset`), and policy (`fixed` or
  `vyro`). Do not claim that a selected policy or stop action controls SUMO
  unless the bridge integration confirms it.
- `GET /metrics/command-latency` currently returns `count`, `mean_ms`, and
  buckets, but this checkout does not wire measured samples into the endpoint.
  Fallback count is not exposed by the backend (TODO(D07.07)).
- The `vyro/v1/vehicle/advisory` payload identifies `vehicle_id`,
  `advisory_type`, `message`, timestamp, and `schema_version`. No separate
  congestion-alert topic/schema is defined (TODO(D08.08)); do not present
  generic advisories as congestion alerts.
- The controller decision-log feed is not part of the current backend
  WebSocket contract (TODO(D02.07)). Any demo decision or alert fixture must be
  opt-in and visibly labeled as demo data.
- Comparison inputs are user-selected CSV files with `policy`,
  `waiting_time_s`, and `time_loss_s`; `scenario` and integer `seed` are used
  for grouping. Never report experiment numbers without their source CSV.
- The dashboard's current mock toggles are `VITE_USE_MOCK_KPIS`,
  `VITE_USE_MOCK_DECISIONS`, `VITE_USE_MOCK_COMMANDS`,
  `VITE_USE_MOCK_SIGNALS`, `VITE_USE_MOCK_HEALTH`, and
  `VITE_USE_MOCK_ALERTS`. Mocks must never be confused with live messages.

## Conventions

- Python requires 3.11+.
- Schemas and public message shapes belong in Pydantic models in `backend/src/vyro_backend/`.
- All wall-clock experiment timestamps and state timestamps must be timezone-aware UTC.
- Tests use pytest. Controller tests must use the reserved seed constants.
- Reserved seeds live in `controller/src/vyro_controller/seeds.py`:
  `TUNING_SEEDS` is `tuple(range(100, 110))`, matching the MVP plan.
- `HELD_OUT_SEEDS` is `tuple(range(1000, 1020))`; it is not for tuning, demo selection,
  or evaluation until the final experiment after MVP freeze.
- Keep one feature per branch and add the focused tests with it.
- Commits must not contain secrets, credentials, generated result files, or virtual environments.

## Never Do

- Never let the controller read SUMO ground truth or use hidden simulator state.
- Never use held-out seeds for tuning, demos, or evaluation before the final experiment.
- Never report or commit experiment numbers without the source CSV.
- Never merge a changed schema without updating examples and all affected packages.
- Never weaken the minimum-green, yellow/all-red, or valid-phase safety constraints.
- Never call SUMO/TraCI APIs unless their behavior is checked against the installed or official API.
