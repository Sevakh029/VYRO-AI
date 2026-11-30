# December 3 D03 Status

Audit cut: 2026-12-01. Source of requirements: the user-supplied
`VYRO_MVP_Plan_to_14th_December.docx`, section “3rd December”. The source DOCX
is outside this repository; task requirements below are summarized from it.
See [handover_D03_D04.md](./handover_D03_D04.md) for combined evidence,
per-signal live-run counts, skipped-test analysis, and the downloadable evidence
bundle.

## Verification commands

- Full Python suite: `python -m pytest -q` — **215 passed, 1 skipped**. The skip
  is the opt-in single-signal SUMO/MQTT pytest described under D03.13.
- Python lint: `python -m ruff check .` — passed.
- Dashboard: `npm run lint`, `npm test -- --run`, and `npm run build` from
  `dashboard/` — passed; 29 frontend tests passed.
- Compose model: `docker compose config --quiet` — passed. Runtime startup did
  not pass; see D04.08 and the handover.
- The real 300-second integration and heavy-demand commands are recorded on
  their task entries. Test-file names below were included in the full pytest
  invocation; they were not all run as separate commands.

## P1

### D03.01 — Partial

- **Plan requirement:** Apply queued commands for all signals per simulation
  tick and acknowledge each command.
- **Implementation:** `sim/sumo_mqtt_bridge.py` queues command payloads and
  drains them before the next simulation step.
- **Tests:** `sim/tests/test_sumo_mqtt_bridge.py::test_bridge_processes_mqtt_phase_commands_and_publishes_ack`.
- **Executed:** `python -m pytest -q`; 300-second M1 harness described at
  D03.13.
- **Evidence:** M1 SQLite contains 1,556 persisted commands and 1,548 applied
  acknowledgments. Eight persisted commands have no matching acknowledgment
  after broker loss; the backend also logged eight timeout warnings. The
  implementation exists, but an all-command acknowledgement pass is not
  evidenced.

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
  currently tests only for presence of an `arrival` attribute, not a
  non-negative arrival value; that can misclassify unfinished trips if earlier
  summary checks do not fail.

## P2

### D03.04 — Implemented and exercised

- **Plan requirement:** Make one decision per configured signal per tick using
  `signals.json`.
- **Implementation:** `backend/src/vyro_backend/orchestrator.py`,
  `controller/src/vyro_controller/decide.py`, `sim/signals.json`.
- **Tests:** `backend/tests/test_orchestrator.py::test_multiple_signal_actions_are_published`,
  `test_default_controller_runs_real_decide_for_one_configured_signal`.
- **Executed:** `python -m pytest -q`; 300-second M1 harness.
- **Evidence:** The live database records 1,556 decisions across all nine
  configured signals (172–173 per signal). The current signal configuration
  allows only one valid green phase per signal; the run does not demonstrate
  selection among competing green phases.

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
- **Executed:** `python -m pytest -q`; 300-second M1 harness.
- **Evidence:** The live database records 1,556 controller decisions and 1,556
  commands. Following broker shutdown, the backend logged 36 MQTT publish
  failures with MQTT return code 4; those are transport failures, not bridge
  rejections.

### D03.08 — Fallback verified for all nine signals

- **Plan requirement:** Kill broker mid-run and verify fallback for every
  signal.
- **Implementation:** `sim/sumo_mqtt_bridge.py::enforce_command_timeouts`,
  `backend/src/vyro_backend/command_bus.py::_fallback`.
- **Tests:** `sim/tests/test_sumo_mqtt_bridge.py::test_bridge_reverts_to_fixed_time_after_broker_stops`,
  `backend/tests/test_command_bus.py::test_command_bus_fallback_is_counted_when_ack_never_arrives`.
- **Executed:** `python -m pytest -q`; 300-second M1 harness with broker killed
  after 240 seconds and a 5-second bridge command timeout.
- **Evidence:** `sim/output/m1-live-300s/bridge.log` contains one fixed-time
  fallback line for each of the nine signal IDs. Backend log has eight command
  timeout warnings. These are distinct from the bridge’s nine fallback lines.

### D03.09 — Partial; network-specific off-network check is absent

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
  The current validator checks global latitude/longitude ranges; it does not
  check whether a valid Earth coordinate lies within the Yerevan network
  bounds. No live malformed-message injection was performed.

## P4

### D03.10 — Partial; the requested per-signal panel is split across views

- **Plan requirement:** For every signal show phase, time-in-phase, last
  command, and acknowledgment.
- **Implementation:** `dashboard/src/components/SignalMarker.jsx` shows signal
  phase/time; `dashboard/src/components/CommandAckPanel.tsx` provides a
  signal-filtered command/acknowledgment table.
- **Tests:** `dashboard/src/components/SignalMarker.test.jsx` covers phase,
  live time, stale state, and missing fields. There is no dedicated
  CommandAckPanel test.
- **Executed:** `npm run lint`, `npm test -- --run`, and `npm run build` from
  `dashboard/`.
- **Evidence:** The information is available in separate map and global-log
  views, but no single per-signal panel binds all four requested fields.

### D03.11 — Implemented; reset path not specifically verified

- **Plan requirement:** Provide run status and reset button.
- **Implementation:** `dashboard/src/components/DemoControls.jsx`,
  `backend/src/vyro_backend/app.py` (`/scenario` reset action).
- **Tests:** `backend/tests/test_health.py::test_state_and_scenario_endpoints`
  covers scenario start/stop; no reset-specific UI or endpoint test exists.
- **Executed:** Frontend lint/tests/build; live M1 harness starts VYRO but does
  not exercise reset.
- **Evidence:** Start, stop, reset controls and status display are present.
  Reset behavior remains unverified in a live run.

### D03.12 — Not implemented

- **Plan requirement:** Color network edges by speed and show a legend.
- **Implementation:** `dashboard/src/components/MapArea.jsx` uses a fixed road
  color (`#3ecfb8`); no speed-derived edge style or speed legend is present.
- **Tests:** No edge-speed coloring/legend test exists.
- **Executed:** Dashboard lint/tests/build; these do not cover the missing
  feature.
- **Evidence:** The static road style is visible in source. This task remains
  open.

## All teams

### D03.13 — Partial; local live run completed, full sign-off not met

- **Plan requirement:** Five-minute all-signal live run through the whole
  control path, with contract gaps logged as issues.
- **Implementation:** `scripts/run_m1_live.py`,
  `sim/sumo_mqtt_bridge.py`, backend orchestrator/command bus, dashboard
  `/api` proxy.
- **Tests:** `sim/tests/test_sumo_mqtt_control_e2e.py::test_live_sumo_mqtt_command_ack_round_trip`
  is a one-signal round trip, not the five-minute all-signal test.
- **Executed:** Full suite `python -m pytest -q` skipped the opt-in test because
  `VYRO_RUN_MQTT_E2E` was not set to `1`. Separately ran the real 300-second
  harness with broker kill at 240 seconds, and a separate 60-second dashboard
  proxy smoke run.
- **Evidence:** The 300-second harness completed and found all nine signals
  with applied acknowledgments before broker loss; all nine fell back after
  broker loss. The database nevertheless has eight unmatched published
  commands; backend log has eight timeout warnings and 36 MQTT publication
  failures after disconnect. SQLite `acknowledgement_statuses` has zero rows.
  No GitHub issue IDs or D03.13 contract-gap issue log were created. The
  manual harness covers the principal behavioral path but is not a
  Docker-based substitute, does not prove every command was acknowledged, and
  does not reconcile timeout records to persisted command rows.

## D03 outstanding items

1. Make the 1.5× heavy run drain successfully and correct the `arrival=-1`
   validation gap; rerun and retain a passing real run.
2. Add a Yerevan-network geofence check (or document an explicitly approved
   network-boundary contract) and test it.
3. Implement speed-colored road edges and a legend.
4. Consolidate per-signal phase/time/last-command/ack information and test it;
   add a reset-specific test.
5. Reconcile command publication failures, timeouts, unmatched acknowledgments,
   and SQLite timeout-status persistence in the live test.
6. File issue IDs for the live-run gaps if the plan’s issue-tracking criterion
   is to be considered complete.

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

See [D03_13_defect_register.md](./D03_13_defect_register.md).
