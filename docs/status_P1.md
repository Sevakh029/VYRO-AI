# P1 status

Audit scope: Week 1 steps 1.01-1.40 plus N30.02-N30.04, D01.01-D01.03, D02.01-D02.03, and D02.13.
The attached plan text was not present as a repository file; no Week 1 step-by-step acceptance criteria beyond the prompt checklist could be verified without guessing.

| Step ID | Status | Evidence (file path + test name) | What is wrong or absent |
|---|---|---|---|
| 1.01-1.40 | unverified | `python -m pytest`; no plan/checklist file in the repository | The per-step plan is not available locally, so individual acceptance criteria cannot be checked. |
| 1.26 | partial | `sim/sumo_mqtt_bridge.py::apply_command`; `sim/tests/test_sumo_mqtt_bridge.py::test_bridge_applies_valid_command_and_publishes_ack`, `test_bridge_rejects_invalid_phase_and_does_not_apply_phase` | Bridge and fake-bridge tests exist, but the live command path is not run in the default suite. |
| 1.33 | unverified | `sim/tests/test_sumo_mqtt_control_e2e.py::test_live_sumo_mqtt_command_ack_round_trip`; default pytest skips it because `VYRO_RUN_MQTT_E2E` is unset | Real SUMO/MQTT/dashboard live run was not demonstrated. |
| N30.02 | done | `sim/signals.json`; `sim/tests/test_export_signals.py::test_signals_json_matches_exported_network_phases` | - |
| N30.03 | done | `sim/sumo_mqtt_bridge.py::apply_command`, `sumo_mqtt_bridge.py::process_pending_commands`; `sim/tests/test_sumo_mqtt_bridge.py::test_bridge_rejects_invalid_phase_and_does_not_apply_phase`, `test_bridge_rejects_unknown_signal` | Invalid or unknown phases are rejected and leave the fake/current phase unchanged. |
| N30.04 | partial | `controller/src/vyro_controller/seeds.py`; `sim/run_demand_scenario.py::main`; `controller/tests/test_seeds.py` | Seed constants and CLI seed support exist, but no shared UTC helper is owned by P1; timestamps are still spread across modules. |
| D01.01 | done | `backend/src/vyro_backend/schemas/intersection_state.py::IntersectionState`; `sim/sumo_mqtt_bridge.py::publish_intersection_state`; `backend/tests/test_schemas.py::test_intersection_state_accepts_canonical_names_and_serializes_them`; `sim/tests/test_sumo_mqtt_bridge.py::test_bridge_publishes_intersection_state` | Canonical `signal_id`, `phase`, `ts_utc` serialization is now supported, with additive legacy input compatibility. |
| D01.02 | partial | `sim/sumo_mqtt_bridge.py::on_message`, `apply_command`, `publish_ack`; `sim/tests/test_sumo_mqtt_bridge.py::test_bridge_applies_valid_command_and_publishes_ack`, `test_bridge_rejects_invalid_phase_and_does_not_apply_phase` | Subscription, validation, apply, and ack code/tests exist with fake TraCI/MQTT; live broker/SUMO round trip is skipped. |
| D01.03 | partial | `sim/run_demand_scenario.py::validate_completed_run`, `main`; `sim/tests/test_run_demand_scenario.py`; `sim/known_issues.md` | 15-minute demand and deadlock/teleport checks are implemented; no real 15-minute held-out run was completed here. |
| D02.01 | done | `backend/src/vyro_backend/schemas/metrics_snapshot.py::MetricsSnapshot`; `sim/tests/test_sumo_mqtt_bridge.py::test_bridge_publishes_metrics_snapshot` | - |
| D02.02 | partial | `sim/sumo_mqtt_bridge.py::degrade_to_fixed_time`; `sim/tests/test_sumo_mqtt_bridge.py::test_bridge_falls_back_to_fixed_time_when_mqtt_disconnects` | Fixed-time fallback code and fake-broker test exist; the broker-stopped live SUMO run is untested. |
| D02.03 | done | `sim/tripinfo_to_metrics.py::summarize_tripinfo`, `write_metrics_csv`; `sim/tests/test_tripinfo_to_metrics.py::test_tripinfo_summary_averages_completed_trips_and_counts_arrivals` | - |
| D02.13 | unverified | `sim/tests/test_sumo_mqtt_control_e2e.py::test_live_sumo_mqtt_command_ack_round_trip`; integration branch exists | Live one-signal SUMO->MQTT control round trip is skipped in this environment and requires broker credentials plus live SUMO. |
