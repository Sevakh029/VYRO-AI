# December 3 D03 Status

Audit cut: 2026-12-01. Source of requirements: the user-supplied
`VYRO_MVP_Plan_to_14th_December.docx`, section “3rd December”. The source DOCX
is outside this repository; task requirements below are summarized from it.
See [handover_D03_D04.md](./handover_D03_D04.md) for combined evidence,
per-signal live-run counts, skipped-test analysis, and the downloadable evidence
bundle.

## Verification commands

- Full Python suite: `pytest -q` — **243 passed, 1 skipped**. The skip
  is the opt-in single-signal SUMO/MQTT pytest described under D03.13.
- Python lint: `python -m ruff check .` — passed.
- Dashboard: `npm run lint`, `npm test -- --run`, and `npm run build` from
  `dashboard/` — passed; 35 frontend tests passed.
- Compose model: `docker compose config --quiet` — passed. Runtime startup did
  not pass; see D04.08 and the handover.
- The real 60-second acceptance passed; the requested 300-second run stopped
  early on unreconciled commands. Heavy-demand evidence is recorded below.
  Test-file names below were included in the full pytest
  invocation; they were not all run as separate commands.
- Separately executed the opt-in single-signal live test with local Mosquitto:
  `VYRO_RUN_MQTT_E2E=1 pytest sim\tests\test_sumo_mqtt_control_e2e.py -q` —
  **1 passed**.

## P1

### D03.01 — Partial; 300-second acceptance remains unresolved

- **Plan requirement:** Apply queued commands for all signals per simulation
  tick and acknowledge each command.
- **Implementation:** `sim/sumo_mqtt_bridge.py` queues command payloads and
  drains them before the next simulation step.
- **Tests:** `sim/tests/test_sumo_mqtt_bridge.py::test_bridge_processes_mqtt_phase_commands_and_publishes_ack`.
- **Executed:** `pytest -q`; real 60-second and 300-second harness invocations
  are listed under D03.13.
- **Evidence:** The 60-second run persisted 333 published commands, 324
  applied acknowledgments, and nine commands in flight at shutdown that later
  received timeout statuses. The 300-second
  invocation stopped during healthy operation after the lifecycle check found
  unreconciled commands; its preserved database has five final commands
  without acknowledgments/statuses. The full five-minute acceptance is not
  passed.

### D03.02 — Complete for recorded fixed/VYRO runs

- **Plan requirement:** Experiment runner accepts policy, scenario, and seed
  list and writes a run directory with Git hash, seed, and config.
- **Implementation:** `sim/experiment_runner.py`,
  `sim/run_demand_scenario.py`, `sim/build_comparison_csv.py`.
- **Tests:** `sim/tests/test_experiment_runner.py`,
  `sim/tests/test_build_comparison_csv.py`.
- **Executed:** `python -m pytest -q`; actual 1,800-second fixed/VYRO runs are
  recorded under `sim/output/d04-experiment/`.
- **Evidence:** Each of the six run directories contains `metrics.csv` and
  `run.json` with policy, scenario, seed, end time, Git revision, input paths,
  Webster additional file, and UTC creation time. The recorded worktree was
  dirty; the Git revision alone is not a complete source snapshot.

### D03.03 — Incomplete; heavy scenario fails drain acceptance

- **Plan requirement:** Heavy demand is 1.5× normal and the 15-minute run is
  checked/fixed for teleports and gridlock.
- **Implementation:** `sim/run_demand_scenario.py` sets normal period to 2.0 s
  and heavy period to 1.333 s, approximately 1.5× the arrival rate.
- **Tests:** `sim/tests/test_run_demand_scenario.py`; its scenario test asserts
  the 1.333 s period.
- **Executed:** `python sim\run_demand_scenario.py --seed 100 --scenario heavy --output-dir sim\output\d03-heavy-seed100 --additional-files sim\plans\yerevan_v0_webster.add.xml`.
- **Evidence:** Real SUMO ran to 1,800 s but did not drain: 676 loaded, 512
  inserted, 398 still running, 164 waiting, 114 ended; summary reports 0
  teleports and 0 collisions. The runner correctly exited non-zero for the
  backlog. `tripinfo` has 512 rows, of which 114 have `arrival >= 0` and 398
  have `arrival = -1`. Residual demand/gridlock was not fixed. The validator
  now rejects missing arrival values and `arrival=-1`; this corrects metric
  classification but does not make the heavy run pass. Network/routing
  correction remains open.

## P2

### D03.04 — Implemented and exercised

- **Plan requirement:** Make one decision per configured signal per tick using
  `signals.json`.
- **Implementation:** `backend/src/vyro_backend/orchestrator.py`,
  `controller/src/vyro_controller/decide.py`, `sim/signals.json`.
- **Tests:** `backend/tests/test_orchestrator.py::test_multiple_signal_actions_are_published`,
  `test_default_controller_runs_real_decide_for_one_configured_signal`.
- **Executed:** `pytest -q`; real 60-second all-signal live run.
- **Evidence:** The current Yerevan programs have one legitimate green phase
  per signal, plus clearance phases. The real 60-second database records 324
  applied acknowledgments across all nine signals, with nine additional
  commands in flight at broker shutdown. This validates the live
  control path, not competition among alternative green phases.

### D03.05 — Complete

- **Plan requirement:** Prevent phase flicker with a minimum-switch-time rule.
- **Implementation:** `controller/src/vyro_controller/safety.py`,
  `controller/src/vyro_controller/decide.py`.
- **Tests:** `controller/tests/test_safety.py::test_minimum_green_blocks_switch`,
  plus the controller safety/decision tests in the full suite.
- **Executed:** `python -m pytest -q`.
- **Evidence:** An unsafe switch before the configured minimum green is rejected;
  yellow/all-red clearance sequencing remains enforced. No safety interval was
  weakened for the live run.

### D03.06 — Complete for the import-boundary requirement

- **Plan requirement:** Fail tests if estimator/controller imports simulator
  ground truth or simulator/transport dependencies.
- **Implementation:** `controller/src/vyro_controller/` remains pure Python;
  runtime integration passes observed state into the library.
- **Tests:** `controller/tests/test_import_boundaries.py::test_controller_imports_do_not_depend_on_transport_or_simulator_modules`.
- **Executed:** `python -m pytest -q`.
- **Evidence:** The AST test rejects simulator, TraCI, backend, transport,
  filesystem, and other forbidden imports and direct file I/O in controller
  sources. This is a source-boundary test, not a general dynamic taint analysis.

## P3

### D03.07 — Implemented and exercised

- **Plan requirement:** Publish commands for all configured signals on each
  controller tick.
- **Implementation:** `backend/src/vyro_backend/orchestrator.py`,
  `backend/src/vyro_backend/command_bus.py`.
- **Tests:** `backend/tests/test_orchestrator.py::test_multiple_signal_actions_are_published`,
  `backend/tests/test_command_bus.py::test_command_bus_publishes_batch_with_v11_ids_and_ack_cancels_fallback`.
- **Executed:** `pytest -q`; 60-second live run passed; 300-second run failed
  before broker shutdown.
- **Evidence:** In the final 60-second run, 333 commands were published during
  the healthy interval; 324 were applied and nine were legitimately in flight
  at broker shutdown. Those nine later persisted as timeouts without fabricated
  acknowledgments. After intentional broker shutdown, 36 publication failures
  were persisted with IDs; none occurred during healthy operation.

### D03.08 — Fallback verified for all nine signals in the 60-second run

- **Plan requirement:** Kill broker mid-run and verify fallback for every
  signal.
- **Implementation:** `sim/sumo_mqtt_bridge.py::enforce_command_timeouts`,
  `backend/src/vyro_backend/command_bus.py::_fallback`.
- **Tests:** `sim/tests/test_sumo_mqtt_bridge.py::test_bridge_reverts_to_fixed_time_after_broker_stops`,
  `backend/tests/test_command_bus.py::test_command_bus_fallback_is_counted_when_ack_never_arrives`.
- **Executed:** `pytest -q`; live harness with broker killed after 40 seconds.
- **Evidence:** `sim/output/r2-live-60s-20261201-h/bridge.log` contains one
  post-shutdown fixed-time fallback for each of the nine signal IDs. The 60s
  database records nine post-loss timeouts and 36 publication failures, all
  with command IDs; no healthy-operation timeout/rejection/failure occurred.
  The separate 300s attempt did not reach broker shutdown and is not a pass.

### D03.09 — Implemented and unit-tested; live malformed injection not run

- **Plan requirement:** Reject impossible speeds and off-network positions,
  rate-limit incoming messages, and test malformed messages.
- **Implementation:** `backend/src/vyro_backend/validation.py`,
  `message_handler.py`, `schemas/vehicle_state.py`.
- **Tests:** `backend/tests/test_validation.py::test_vehicle_validation_rejects_impossible_coordinates_and_speeds`,
  `test_rate_limiter_rejects_load_above_limit`;
  `backend/tests/test_message_handler.py::test_invalid_or_unsupported_messages_are_not_stored`.
- **Executed:** `python -m pytest -q`.
- **Evidence:** Non-finite/negative speed, out-of-Earth-range coordinates,
  malformed schemas, oversized messages, and rate-limit overflow are rejected.
  Positions are checked against Yerevan road geometry and an edge-ID
  observation must be spatially consistent. No live malformed-message
  injection was performed.

## P4

### D03.10 — Implemented and tested; live page not browser-validated

- **Plan requirement:** For every signal show phase, time-in-phase, last
  command, and acknowledgment.
- **Implementation:** `dashboard/src/components/PerSignalPanel.tsx` shows
  phase, time, latest command, and acknowledgment matched by `command_id`.
- **Tests:** `dashboard/src/components/PerSignalPanel.test.tsx` covers pending,
  rejected, timeout, stale, and an older applied acknowledgment followed by a
  newer pending command.
- **Executed:** `npm run lint`, `npm test -- --run`, and `npm run build` from
  `dashboard/`.
- **Evidence:** The consolidated panel and command-ID correlation are covered
  by focused frontend tests. The live harness did not automate browser
  interaction.

### D03.11 — Implemented and reset-specific tests pass

- **Plan requirement:** Provide run status and reset button.
- **Implementation:** `dashboard/src/components/DemoControls.jsx`,
  `backend/src/vyro_backend/app.py` (`/scenario` reset action).
- **Tests:** Reset-specific backend state and scenario tests verify the reset
  endpoint clears vehicles, intersections, commands, and scenario state.
- **Executed:** Frontend lint/tests/build; live M1 harness starts VYRO but does
  not exercise reset.
- **Evidence:** Actual reset behavior is verified through dedicated tests; it
  was not exercised during the live M1 run.

### D03.12 — Implemented and tested; Docker observation integration blocked

- **Plan requirement:** Color network edges by speed and show a legend.
- **Implementation:** Vehicle observations carry optional `edge_id`; backend
  validates the ID against network geometry and publishes the additive field;
  dashboard aggregates edge speeds and distinguishes missing observations
  from observed congestion.
- **Tests:** `dashboard/src/components/roadSpeed.test.ts`,
  `dashboard/src/components/MapArea.test.jsx`, and backend schema/validation
  tests cover styling, legend, missing data, and incoming speed observations.
- **Executed:** Full dashboard lint/tests/build and Python suite.
- **Evidence:** Incoming observations change the computed road color in tests.
  Docker-based integration remains blocked by the engine issue.

## All teams

### D03.13 — Partial; 60-second run passes, five-minute acceptance fails

- **Plan requirement:** Five-minute all-signal live run through the whole
  control path, with contract gaps logged as issues.
- **Implementation:** `scripts/run_m1_live.py`,
  `sim/sumo_mqtt_bridge.py`, backend orchestrator/command bus, dashboard
  `/api` proxy.
- **Tests:** `sim/tests/test_sumo_mqtt_control_e2e.py::test_live_sumo_mqtt_command_ack_round_trip`
  is a one-signal round trip, not the five-minute all-signal test.
- **Executed:** `pytest -q` — 243 passed, one opt-in single-signal test skipped.
  Separately ran `VYRO_RUN_MQTT_E2E=1 pytest sim\tests\test_sumo_mqtt_control_e2e.py -q`
  — 1 passed. The real 60-second run used:
  `python scripts/run_m1_live.py --live-seconds 60 --broker-kill-after 40 --realtime-delay 1 --broker-port 1884 --output-dir sim\output\r2-live-60s-20261201-h`.
  The five-minute attempt used 300/240 seconds and stopped on the healthy
  lifecycle gate before broker shutdown.
- **Evidence:** The 60-second SQLite database records 333 published commands,
  324 applied acknowledgments/statuses, and nine commands in flight at broker
  shutdown. Those nine persisted as post-shutdown timeouts; the database also
  records 36 post-loss `publish_failed` statuses. No healthy failure occurred,
  no acknowledgment was fabricated, and all nine signals fell back after
  shutdown. The five-minute failed attempt is preserved under
  `sim/output/r2-live-300s-20261201-g/`; five commands remained without
  acknowledgment/status when the harness stopped. Its last intersection
  telemetry reports SUMO time 24 s, with no later bridge-originated topics.
  A standalone SUMO 1.28.0 diagnostic on the same network/routes completed to
  time 300 with 90 arrivals by time 296 from 450 scheduled trips and no
  `arrival=-1` records. This does not isolate the integrated TraCI/MQTT stall;
  its diagnostic tripinfo is
  `sim/output/r2-live-diagnostic-20261202-a/tripinfo.xml`. M1 and the original
  five-minute gate remain incomplete. No GitHub issue IDs were created.

## D03 outstanding items

1. Investigate and fix the healthy-operation lifecycle failure in the
   five-minute live run, then rerun the full five-minute acceptance.
2. Resolve heavy-route connectivity/backlog; preserve the `arrival=-1`
   validator fix and rerun unchanged 1.5× demand.
3. Run Docker Compose integration after authorized Docker/WSL setup.
4. Create issue IDs if required by the plan's issue-tracking criterion.

## Remediation update

- Phase configuration was cross-checked against `sim/net/yerevan_v0.net.xml`. All nine
  actual programs contain only green phase 0 and yellow/all-red phases; no legitimate
  alternative green phase was omitted. Phase-pressure logging now uses relevant
  approach detectors rather than a signal-wide aggregate.
- `libsumo` was added explicitly to the controller import-boundary test.
- Heavy-trip validation now rejects missing arrivals and `arrival=-1`.
- The heavy scenario was rerun with teleportation explicitly disabled. It remains
  blocked: 676 loaded, 512 inserted, 398 running, 164 waiting, 114 ended, with 150
  invalid-route/no-valid-route warnings.
- Vehicle validation now enforces a 300 km/h speed ceiling and the Yerevan network
  geofence.
- Per-signal status and road-speed legend/color classification are implemented and
  tested.
- Scenario reset clears runtime vehicles, intersections, and commands.
- Command publication failures, acknowledgements, rejections, duplicates, unknown
  acknowledgements, and timeouts publish and persist lifecycle statuses.
- SQLite command/ack/message/status timestamps are captured at event submission
  rather than deferred writer execution. Message retention scans are skipped
  below the configured limit.
- The strengthened live harness distinguishes healthy-operation statuses,
  shutdown-boundary commands, post-loss transport failures, and per-signal
  fallback. A 60-second run passes; the five-minute attempt fails and remains
  an open acceptance item.

See [D03_13_defect_register.md](./D03_13_defect_register.md).
