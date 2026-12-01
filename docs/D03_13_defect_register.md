# D03.13 Defect Register

| Defect | Fix | Regression evidence | Remaining status |
|---|---|---|---|
| Nine signals had only one valid green phase and identical aggregate pressure | Compared all nine entries with `yerevan_v0.net.xml`; confirmed each actual program has only green phase 0 plus yellow/all-red phases. Added phase-specific approach detectors and logging. | Controller and orchestrator tests for north/east distributions and phase-specific pressure. | No legitimate alternative green phases exist in the network; no artificial phases were invented. |
| Libsumo ground-truth import guard was incomplete | Added `libsumo` to the controller forbidden-import boundary. | `controller/tests/test_import_boundaries.py`. | Closed. |
| Heavy validator accepted missing or `arrival=-1` trip records | Validator now rejects missing arrivals and negative arrivals. | `sim/tests/test_run_demand_scenario.py`. | Closed as a validator fix; heavy run remains blocked by 150 invalid routes, 164 waiting vehicles, 398 running vehicles, and 114 finished trips at 1,800 s. |
| Heavy run has invalid routes and does not drain | Teleportation remains disabled; unfinished arrivals are rejected and raw trip/completion evidence is preserved. | Heavy run: 676 loaded, 512 inserted, 398 running, 164 waiting, 114 ended at 1,800 s; about 150 invalid/no-valid-route warnings. | Open. Network has 516 edges, but only 399/516 (77.3%) in the largest connected component; clipped turn restrictions and disconnected fringe roads are documented. Consider connected-area rebuild, authoritative turn-restriction repair, or validated connected OD generation as scope-changing options; do not arbitrarily replace the network or reduce demand. |
| Publication failures were not persisted consistently | Publication-failure statuses now include command ID, signal ID, reason, and topic and invoke the status callback. | `backend/tests/test_command_bus.py`; SQLite status persistence test; native runs and both Docker 300-second broker-loss runs. | Healthy lifecycle and post-loss publication failure persistence verified. Docker run evidence includes terminal IDs for attempted publishes that the broker could not accept. |
| Timeout statuses lacked persisted command IDs | `_fallback` now sets `command_id`; SQLite logger extracts command ID directly from status or acknowledgement. | Timeout and SQLite status tests; native and Docker runs have complete per-command terminal-status evidence. | Closed for tested native and Docker lifecycle paths; nine broker-boundary commands in the first accepted Docker run persisted terminal timeouts after broker loss. |
| Applied/rejected/duplicate/unknown statuses were not all broadcast/persisted | Terminal acknowledgement paths now publish persisted status callbacks. | Command-bus and WebSocket broadcast tests. | Closed. |
| Async SQLite writer timestamps reflected drain time and transactions queued behind row-wise persistence | Capture timestamps at submission; batch up to 64 asynchronous writes in one transaction with per-write savepoints; preserve rows and individual error propagation; retain WAL and skip retention scans below the configured limit. | `backend/tests/test_sqlite_logger.py`; native runs; Docker repeat `sim/output/docker-m1-300s-pass3-round3/` (16,722 timing samples, max queue wait 213.624 ms). | Earlier writer backlog is still the best-supported cause of the original stall (prior waits exceeded 15 s with over 1,300 queued writes). Native and Docker runs reconcile full command lifecycles. |
| Live harness reconciled only shortly after initial acknowledgments and misclassified broker-stop latency | Reconcile complete run windows; scope acknowledgments per run; timestamp broker-stop request; use immediate Docker broker kill; reconcile failed-publication command IDs and require per-signal fallback. | `sim/tests/test_m1_live_harness.py`; native evidence; `sim/output/docker-m1-300s-pass2-round3/` and `pass3-round3/` command-lifecycle maps. | Two Docker runs reached 300, killed at 240, reconciled published commands and unpublished terminal failures, and verified all nine fallbacks. The initial false healthy-period failure remains preserved under `docker-m1-300s-run1-round3/`. |
| Round 3 diagnostic recorded backend lifecycle/telemetry gaps | Added callback-stage timing and backend persistence instrumentation; generic batched SQLite writer addresses the observed persistence queue pressure without dropping records or weakening command timeouts. | Preserved failed diagnostics plus two final 300-second runs. Successful runs had SQLite queue waits below 350 ms and all acknowledgments/statuses reconciled. | Earlier gaps are no longer reproduced in final native runs; SQLite backlog is the strongest supported cause, but remote CI's separate Mosquitto startup failure is unconfirmed. |
| SUMO/headless configuration and live bridge behavior could diverge | Added canonical SUMO phase adapter; share phase safety/configuration; apply `hold_s` consistently and support configured multi-green programs without inventing phases. | `controller/tests/test_sumo_config.py`; controller/headless/bridge synthetic tests. | Implementation tested; Yerevan network has only one actual green phase per signal, so no genuine competition is demonstrated. |
| randomTrips command used unsupported `--threads` option | Removed the unsupported option; added platform-aware SUMO tool discovery/command construction and corrected the 60-second workflow label. | `sim/tests/test_sumo_tools.py`; CI workflow retained/enabled. | Linux CI completed all 450 seed-100 trips with zero teleports/collisions; a later version-probe error is tracked separately below. |
| CI SUMO version probe assumed `traci.__version__` exists | Route CI through `validate_sumo_tool_versions`; use installed distribution metadata when module version attributes are absent, while retaining binary/module/distribution equality checks and bundled-placeholder validation. | `sim/tests/test_sumo_mqtt_bridge.py`; strict validator regression tests; CI run 46710154395 passed the Python 3.11/3.12 and dashboard jobs and reached live M1. | The missing-metadata failure is resolved. Live M1 remains blocked by Mosquitto config access; current working-tree fix stages config/password under the Ubuntu Mosquitto AppArmor-allowed paths pending remote verification. |
| Dashboard matched an old acknowledgment by signal only | Correlate acknowledgments by `command_id` and present pending, rejected, timeout, and stale states accurately. | `dashboard/src/components/PerSignalPanel.test.tsx`. | Closed by focused tests. |
| Dashboard had no live per-edge speed observation path | Add optional `edge_id` to the vehicle-state contract, validate geometry in backend, aggregate incoming edge speeds, and preserve distinct missing-observation styling. | Backend validation/schema tests; `dashboard/src/components/roadSpeed.test.ts` and `MapArea.test.jsx`; Compose dashboard/backend availability checks. | Closed by tests; Compose UI availability was verified, but map rendering was not separately browser-validated. |
| Reset did not clear runtime state | Added `InMemoryTrafficState.reset()` and reset endpoint behavior. | `test_scenario_reset_clears_runtime_state`. | Closed. |
| Vehicle validation lacked network bounds and realistic speed ceiling | Added Yerevan network geofence and 300 km/h ceiling. | `backend/tests/test_validation.py` and message-handler tests. | Closed. |
| Per-signal status was split across separate views | Added consolidated `PerSignalPanel` for phase, time, last command, and acknowledgement. | `dashboard/src/components/PerSignalPanel.test.tsx`. | Closed. |
| Road edges had no observation-aware speed style | Added missing-observation, free, moderate, and congested styles plus legend. | `dashboard/src/components/MapArea.test.jsx`. | Closed. |
| Seed terminology conflicted with the MVP plan | Restored `TUNING_SEEDS=100–109` and `HELD_OUT_SEEDS=1000–1019` in code and documentation; experiment runner rejects other seeds. | `controller/tests/test_seeds.py`; experiment runner test; paired runs use tuning/evaluation seeds 100–102 only. | Closed; no held-out seed used. |
| Experiment runner lacked seed-list pairing/provenance protections | Added seed-list matrix, equivalent route pairing, incomplete-run rejection, raw trip/completion evidence, source/input hashes, runtime SUMO/libsumo version, and no-overwrite behavior. | `sim/tests/test_experiment_runner.py`, `test_tripinfo_to_metrics.py`; real six-run Round 3 matrix. | Implemented and exercised; Yerevan's single-green-phase limitation prevents adaptive-benefit claims. |
| Docker Compose M1 gate was blocked | Fixed missing signal configuration in the backend image, defaulted Compose to all nine signals, enabled INFO-level SQLite timing logs, and extended the harness for authenticated readiness, exact broker failure injection, and command-ID reconciliation. | Compose build/health; positive and negative MQTT auth probes; two Docker 300-second runs at broker kill 240; sanitized logs and per-command maps. | Local Docker acceptance passes. Run 46710154395 reached live M1 but Mosquitto exited 3 opening a workspace config despite mode 0644 and searchable ancestors. Ubuntu Resolute's Mosquitto AppArmor profile, if active on the runner, only grants config reads under `/etc/mosquitto`; this is the best-supported cause, but the runner's kernel denial was not captured. The secure staging fix is pending remote verification. Heavy-demand scope remains unresolved. |

No defect was closed by weakening safety constraints, changing demand, enabling teleportation, editing result numbers, or using held-out seeds.

Historical Round 2 evidence: `sim/output/r2-live-60s-20261201-h/` passed the
60-second healthy command lifecycle and nine-signal fallback checks.
`sim/output/r2-live-300s-20261201-g/` is a failed five-minute attempt: five
commands lacked persisted acknowledgments/statuses when the healthy-operation
gate stopped the run. Its last telemetry reports SUMO time 24 s; bridge-originated
messages stop at that point, and the five unacknowledged commands were published
at the same final simulation step. A standalone diagnostic with SUMO 1.28.0,
the same network and route files, and `--end 300` exited successfully; its
tripinfo contains 90 arrivals through time 296 s out of 450 scheduled trips.
This confirms standalone network progress but does not isolate the integrated
TraCI/MQTT stall. Evidence is in
`sim/output/r2-live-diagnostic-20261202-a/tripinfo.xml`. Network SHA-256:
`0863C4D1056E6E00DC1CB68780E5991CFE4444BA70F509292FCEDF01C4CEAB2B`;
route SHA-256:
`9309C28663AF0D421378B2BDDED4855EBEA24D036B20C6A6B3AD446F42C90DC1`.
These failures remain preserved as historical evidence; subsequent final-code
native-process and Docker Compose runs are listed below. The earlier Docker
Desktop/WSL blocker was resolved by the user.

Final native-process integrations:

- `sim/output/r3-final-60s-simkill40-20261201-173408/` reached simulation time
  60, lost the broker at time 40, reconciled all 351 healthy commands (all
  applied), persisted 45 post-loss publication failures, and verified fallback
  for all nine signals.
- `sim/output/r3-final-300s-simkill240-first-20261201-173541/` reached time
  300, lost the broker at 240, reconciled all 2,295 healthy commands (2,268
  applied, 27 safety-rejected), persisted 45 post-loss publication failures,
  and verified fallback for all nine signals.
- `sim/output/r3-final-300s-simkill240-repeat-20261201-174202/` repeated the
  300/240 run and reconciled all 2,223 healthy commands (2,205 applied, 18
  safety-rejected), persisted 45 post-loss publication failures, and verified
  fallback for all nine signals.

All three runs had no healthy-period publication failures or timeouts, missing
acknowledgments, missing terminal statuses, or shutdown-boundary commands.
The 300-second runs measured maximum SQLite queue waits of 328 and 344 ms,
versus more than 15 seconds and over 1,300 queued writes in earlier failures.
This supports SQLite persistence backlog as the earlier stall's cause. These
are native-process runs. Docker Compose acceptance is recorded in
[status_D04.md](./status_D04.md); the remote CI Mosquitto startup failure
remains unresolved pending an authorized rerun.
