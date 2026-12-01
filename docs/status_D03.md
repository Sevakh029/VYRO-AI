# December 3 D03 Status

Audit cut: 2026-12-01. Source of requirements: the user-supplied
`VYRO_MVP_Plan_to_14th_December.docx`, section “3rd December”. The source DOCX
is outside this repository; task requirements below are summarized from it.
See [handover_D03_D04.md](./handover_D03_D04.md) for combined evidence,
per-signal live-run counts, skipped-test analysis, and the downloadable evidence
bundle.

## Verification commands

- Full Python suite: `python -m pytest -q` — **258 passed, 1 skipped**.
  The opt-in single-signal live test was then run against the Compose broker:
  **1 passed**.
- Python lint: `ruff check backend controller sim scripts` — passed.
- Dashboard `npm.cmd test -- --run`, `npm.cmd run lint`, `npm.cmd run build`,
  and `npm.cmd audit` — 38 tests passed, lint/build passed, zero vulnerabilities.
- `docker compose config --quiet` and `docker compose up -d --build
  --force-recreate backend dashboard` — passed. Mosquitto and backend were
  healthy; dashboard returned HTTP 200 and its proxied scenario API worked.
- Two Docker-backed, 300-second all-signal runs reached simulation time 300,
  injected broker failure at time 240, reconciled command IDs/statuses, and
  verified fallback for all nine signals; evidence is listed under D03.13.
- An initial Docker attempt and all earlier native-process and Round 2 failures
  remain preserved. The first attempt's healthy-period failure was a harness
  boundary error; the corrected repeat runs are separate evidence directories.

## P1

### D03.01 — Implemented and exercised in native-process integrations

- **Plan requirement:** Apply queued commands for all signals per simulation
  tick and acknowledge each command.
- **Implementation:** `sim/sumo_mqtt_bridge.py` queues command payloads and
  drains them before the next simulation step.
- **Tests:** `sim/tests/test_sumo_mqtt_bridge.py::test_bridge_processes_mqtt_phase_commands_and_publishes_ack`.
- **Executed:** `pytest -q`; real 60-second and 300-second harness invocations
  are listed under D03.13.
- **Evidence:** Final-code integrations reconciled all 351 healthy commands
  in the 60-second run and all 2,295 and 2,223 healthy commands in two
  300-second runs. Both five-minute runs killed the broker at simulation time
  240, reached time 300, persisted complete terminal statuses, and verified
  fallback on all nine signals. Docker Compose acceptance is separately
  verified in D03.13.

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
- **Executed:** `pytest -q`; final native 60-second and two 300-second
  integrations passed full healthy-period reconciliation.
- **Evidence:** The final runs reconciled 351, 2,295, and 2,223 healthy
  commands, respectively. All nine configured signals received applied
  acknowledgments before broker loss, all commands had terminal statuses, and
  no healthy timeout or publication failure occurred. The 300-second details
  and evidence paths are recorded under D03.13.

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

### D03.12 — Implemented and tested; Compose availability verified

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
  Compose dashboard/backend availability was verified; map rendering was not
  separately browser-validated.

## All teams

### D03.13 — Docker integrations pass; remote CI and heavy-scope items remain open

- **Plan requirement:** Five-minute all-signal live run through the whole
  control path, with contract gaps logged as issues.
- **Implementation:** `scripts/run_m1_live.py`,
  `sim/sumo_mqtt_bridge.py`, backend orchestrator/command bus, dashboard
  `/api` proxy.
- **Tests:** `sim/tests/test_sumo_mqtt_control_e2e.py::test_live_sumo_mqtt_command_ack_round_trip`
  is a one-signal round trip, not the five-minute all-signal test.
- **Executed:** `python -m pytest -q` — 258 passed, one opt-in test skipped;
  separately ran the opt-in test against Compose Mosquitto — 1 passed.
  Final native-process runs are preserved under
  `sim/output/r3-final-60s-simkill40-20261201-173408/`,
  `sim/output/r3-final-300s-simkill240-first-20261201-173541/`, and
  `sim/output/r3-final-300s-simkill240-repeat-20261201-174202/`. They
  reconciled 351, 2,295, and 2,223 healthy commands, respectively, with no
  missing acknowledgments/statuses or shutdown-boundary commands; all nine
  signals had applied acknowledgments and verified post-loss fallback. The
  five-minute native runs persisted 45 post-loss publication failures each.
  Docker Compose runs are preserved under
  `sim/output/docker-m1-300s-pass2-round3/` and
  `sim/output/docker-m1-300s-pass3-round3/`; both reached 300, killed the
  broker at 240, and verified nine-signal fallback. Their command lifecycle
  reconciliation files contain command-ID/ack/status maps, including
  post-disconnection publication-failed IDs. Healthy intervals had zero
  publication failures/timeouts. Safety rejections were only unconfigured
  phase transitions (27 and 19). The second Docker run measured 16,722 SQLite
  samples, with 45.638 ms average and 213.624 ms maximum queue wait.
  The first Docker attempt exposed a harness cutoff bug: graceful broker-stop
  latency made post-disconnection failures appear healthy. The monitor now
  timestamps the stop request, injects SIGKILL at simulation time 240, and
  reconciles post-run statuses by command ID. Remote CI remains failed on the
  previously audited commit pending an authorized rerun. No GitHub issue IDs
  were created.

## D03 outstanding items

1. Re-run GitHub Actions after approval. Run 46710154395/job 142867096184
   passed Python 3.11/3.12 and dashboard, then Mosquitto exited 3 opening its
   config. Artifact 15522700923 records mode 0644, owner UID/GID 1001,
   launcher readability, and searchable ancestors. Ubuntu Resolute's Mosquitto
   AppArmor profile, if active on the runner, permits config reads under
   `/etc/mosquitto`, not the workspace. This is the best-supported explanation,
   but the failed run preserved no profile status or kernel denial. The current
   working-tree change stages the temporary config and 0600 password file under
   those allowed paths and captures profile/kernel-denial diagnostics; remote
   verification is pending.
2. Resolve heavy-route connectivity/backlog; preserve the `arrival=-1`
   validator fix and rerun unchanged 1.5× demand.
3. Create issue IDs if required by the plan's issue-tracking criterion.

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
  fallback. One 60-second and two 300-second native-process runs now pass
  their lifecycle and fallback gates. Docker Compose acceptance is separately
  verified in D03.13.

See [D03_13_defect_register.md](./D03_13_defect_register.md).

## Round 3 native-process integrations (Docker gate separately verified)

The original Round 2 five-minute failure at simulation time 24 seconds and
intermediate failures remain preserved. The strongest supported cause was
SQLite writer backlog: asynchronous messages and lifecycle rows previously
opened separate transactions, and failed runs accumulated over 1,300 queued
writes with queue waits above 15 seconds while acknowledgment callbacks still
completed. The asynchronous logger now uses bounded batches of up to 64 writes
in a shared transaction, isolated by per-write savepoints, while retaining each
row and propagating individual failures.

The final-code runs passed with native SUMO, authenticated Mosquitto, FastAPI,
and Vite processes (not Docker):

- `sim/output/r3-final-60s-simkill40-20261201-173408/`: SUMO reached 60;
  broker loss at simulation second 40. All nine signals were acknowledged.
  All 351 healthy-period commands had acknowledgments and terminal statuses
  (351 applied); no healthy failures or boundary-in-flight commands. Forty-
  five post-loss publication failures were persisted and all nine signals
  entered fixed-time fallback.
- `sim/output/r3-final-300s-simkill240-first-20261201-173541/`: SUMO reached
  300; broker loss at 240. All 2,295 healthy-period commands reconciled:
  2,268 applied and 27 safety-rejected, with no missing acknowledgments or
  terminal statuses. No healthy timeout/publication failure or boundary
  command remained. Forty-five post-loss publication failures were persisted;
  all nine signals entered fallback.
- `sim/output/r3-final-300s-simkill240-repeat-20261201-174202/`: repeat also
  reached 300 with broker loss at 240. All 2,223 healthy-period commands
  reconciled (2,205 applied, 18 safety-rejected); no missing acknowledgments
  or statuses, no boundary commands, 45 post-loss publication failures, and
  fallback for all nine signals.

In the two 300-second runs, maximum observed SQLite queue wait was 328 ms and
344 ms, respectively; maximum batch write times were 297 ms and 282 ms. This
supports the persistence-backlog diagnosis and verifies stable native-process
integration, but does not close the Docker Compose acceptance gate or explain
the unavailable remote CI broker stderr/exit code.

Bridge timing evidence also shows no long-running per-tick operation in the
healthy interval: pending-command snapshots peaked at 18 commands, individual
command application at 31 ms, snapshot batch processing at 79 ms, SUMO
simulation steps at 16 ms, and TraCI queries at 47 ms. The first 300-second
run's maximum complete tick was 422 ms; MQTT callbacks peaked at 16 ms.

An initial 60-second rerun stopped before simulation startup because SUMO 1.28
ships bundled TraCI with the placeholder `__version__="0.0.0"`. The version
check was corrected to accept that sentinel only when TraCI and matching
sumolib are co-located in the same SUMO `tools` directory; the rerun then
passed. The Linux CI run used SUMO 1.25.0 and completed its 450 seed-100 trips,
but its Mosquitto startup failure remains unconfirmed pending a remote rerun.
Docker/WSL availability was subsequently restored. See the Docker acceptance
results in [status_D04.md](./status_D04.md) and
[handover_D03_D04.md](./handover_D03_D04.md); the historical failure evidence
is retained.
