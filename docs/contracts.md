# VYRO interface contracts

This document is the baseline for cross-component message and experiment
contracts. MQTT payloads are UTF-8 JSON, use `schema_version`, and use the
`vyro/v1/` topic namespace. MQTT publish and subscribe operations use QoS 1.

## MQTT topics

| Topic | Direction | Message |
| --- | --- | --- |
| `vyro/v1/vehicle/state` | vehicle/bridge -> backend | `VehicleState` |
| `vyro/v1/intersection/state` | bridge -> backend | `IntersectionState` |
| `vyro/v1/controller/command` | backend -> bridge | `SignalCommand` |
| `vyro/v1/controller/ack` | bridge -> backend | `ControllerAck` |
| `vyro/v1/vehicle/advisory` | backend/agent -> vehicle/dashboard | `VehicleAdvisory` |
| `vyro/v1/preemption/request` | controller -> bridge | `PreemptionRequest` |
| `vyro/v1/metrics/snapshot` | bridge -> backend -> dashboard | `MetricsSnapshot` |

## WebSocket events

| Event topic | Direction | Payload |
| --- | --- | --- |
| `vyro/v1/controller/decision` | backend -> dashboard | `ControllerDecision`: signal ID, current phase and elapsed time, per-phase wait and pressure, and selected actions |

This event is broadcast over the backend WebSocket and persisted to SQLite; it
is not published to MQTT.

`vyro/v1/vehicle/advisory` is the single advisory topic. Identify the target
vehicle in the `VehicleAdvisory.vehicle_id` payload field; do not create a
separate topic per vehicle or publish advisories on an unversioned topic.

## Signal commands and acknowledgements

`SignalCommand` requests a phase for one configured signal. All listed fields
are required. `ControllerAck` reports whether that exact request was applied
and echoes its identifying and requested-value fields.

| Field | `SignalCommand` | `ControllerAck` | Contract |
| --- | --- | --- | --- |
| `command_id` | required | required | Non-empty unique command identifier; the acknowledgement must match the request. |
| `signal_id` | required | required | Stable ID of the controlled signal; the acknowledgement must match the request. |
| `phase` | required | required | Configured phase identifier; the acknowledgement must match the request. |
| `hold_s` | required | required | Finite positive duration in seconds; the acknowledgement reports the requested duration. |
| `applied` | — | required | Boolean indicating whether the command was applied. |
| `reason` | required | required | Non-empty explanation/category for the command or its outcome; explain rejection when `applied` is false. |
| `ts_utc` | required | required | UTC timestamp for command creation or acknowledgement, respectively. |
| `schema_version` | required | required | Message schema version. |

An acknowledgement with `applied: false` is not a successful phase change.
Timeouts or missing acknowledgements must not be interpreted as proof that a
command was applied. Command handling must remain subject to the signal's
configured phase and safety constraints.

## Required phase configuration per signal

Before a signal can receive commands, its trusted configuration must define:

- its stable `signal_id`;
- the complete set of valid phase identifiers for that signal;
- for every phase, a positive minimum green duration;
- the yellow and all-red clearance durations required when transitioning from
  that phase; and
- the permitted phase-transition/conflict relationships needed to ensure that
  conflicting movements are never given green simultaneously.

Reject a command for an unknown signal or unconfigured phase. Enforce minimum
green and required yellow/all-red clearance during transitions; `hold_s` does
not override those safety constraints. Do not infer valid phases, movement
conflicts, or clearance timings from live traffic state.

## UTC timestamps

All wire timestamps are ISO 8601 UTC strings ending in `Z`, for example
`2026-11-20T10:00:00Z`. Timestamps must identify an actual UTC instant; do not
send naive datetimes or local-time offsets. Internal wall-clock experiment and
state timestamps must also be timezone-aware UTC.

## Random seed rules

Use the reserved controller seeds from
`controller/src/vyro_controller/seeds.py`:

- `TUNING_SEEDS = tuple(range(100, 110))` are the MVP tuning and evaluation seeds.
- `HELD_OUT_SEEDS = tuple(range(1000, 1020))` are reserved for the final post-MVP
  experiment and must not be used for tuning, demos, or evaluation.

Record each seed so an experiment can be reproduced; never report MVP results
as held-out results.

## Contract evolution

This document establishes the baseline for subsequent changes. Make changes
additively: preserve existing topic names, field meanings, and compatibility.
New optional fields or new topics may be added without changing existing
behavior. A change that removes, renames, or changes the meaning or requiredness
of a field is breaking and requires an explicitly coordinated versioned
migration; it is not an additive change.

The backend accepts legacy `intersection_id`, `phase_id`, and `timestamp`
fields for compatibility. Publishers and WebSocket payloads emit the canonical
`signal_id`, `phase`, and `ts_utc` names. The shared advisory topic
`vyro/v1/vehicle/advisory` is used for all vehicle advisories.

`VehicleState.edge_id` is an optional additive observation containing the SUMO
road-edge identifier for the vehicle's current road. Internal junction edges
may omit it. When present, the backend validates that the identifier exists in
the selected network geometry and that the observed position is within 35 m of
that edge.

## Local MVP changes pending team review

Existing v0.2 fields and topics remain. Consumers that forbid unknown fields
need the matching schema update before the new bridge starts.

- IntersectionState.detector_counts remains vehicle counts per approach.
  Optional lane_queue_counts carries halting counts by incoming lane.
- Optional MetricsSnapshot fields include seed, scenario_label and
  fallback_count. The latter increments once per actual signal reversion
  during this bridge process. Backend timeout counts are separate.
- observed_approaches and congested_approaches are optional arrays of edge
  IDs. The bridge uses a speed ratio below 0.5 for ten simulation seconds
  and a 0.6 recovery threshold. A missing observation interrupts dwell
  and marks retained alerts stale. Absent data cannot prove zero alerts.
- Controller decisions expose decisions[].action.phase_id. Check applied
  acknowledgements before describing a proposed phase as applied. The
  dashboard acknowledgement rate covers the observed command history.
  It includes explicit negative acknowledgements.
- Vehicle advisories are keyed by vehicle_id and ordered by timestamp.
  The UI marks stale data independently of backend message validation.


## Command delivery checks

A phase is a nonnegative JSON integer. A hold is a positive finite JSON number.
The acknowledgement's applied field is a JSON boolean. Detector and lane
counts must be nonnegative integers with nonempty, unpadded IDs. The live
bridge requires a complete safety program for every signal. A duration replaces
the remaining phase time. The backend and bridge independently reject holds
that would cut short minimum green or clearance, or exceed maximum green.
Commands outside the configured timeout window, older timestamps and repeated
last command IDs cannot refresh the fallback deadline. An acknowledgement
with a different signal, phase or hold leaves the real command pending.

See [final verification](final-verification.md) for the isolated campaign.
The approved source program exports 81 s green as its controller minimum.
A single static green of the same length reproduced the controller on all
ten tuning seeds in the first diagnostic geometry trial. Do not claim
traffic-responsive phase selection or measured field improvement.
