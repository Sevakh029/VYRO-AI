# D03.13 Defect Register

| Defect | Fix | Regression evidence | Remaining status |
|---|---|---|---|
| Nine signals had only one valid green phase and identical aggregate pressure | Compared all nine entries with `yerevan_v0.net.xml`; confirmed each actual program has only green phase 0 plus yellow/all-red phases. Added phase-specific approach detectors and logging. | Controller and orchestrator tests for north/east distributions and phase-specific pressure. | No legitimate alternative green phases exist in the network; no artificial phases were invented. |
| Libsumo ground-truth import guard was incomplete | Added `libsumo` to the controller forbidden-import boundary. | `controller/tests/test_import_boundaries.py`. | Closed. |
| Heavy validator accepted missing or `arrival=-1` trip records | Validator now rejects missing arrivals and negative arrivals. | `sim/tests/test_run_demand_scenario.py`. | Closed as a validator fix; heavy run remains blocked by 150 invalid routes, 164 waiting vehicles, 398 running vehicles, and 114 finished trips at 1,800 s. |
| Heavy run has invalid routes and does not drain | Teleportation remains disabled; unfinished arrivals are rejected and raw trip/completion evidence is preserved. | Heavy run: 676 loaded, 512 inserted, 398 running, 164 waiting, 114 ended at 1,800 s; about 150 invalid/no-valid-route warnings. | Open. Network has 516 edges, but only 399/516 (77.3%) in the largest connected component; clipped turn restrictions and disconnected fringe roads are documented. Consider connected-area rebuild, authoritative turn-restriction repair, or validated connected OD generation as scope-changing options; do not arbitrarily replace the network or reduce demand. |
| Publication failures were not persisted consistently | Publication-failure statuses now include command ID, signal ID, reason, and topic and invoke the status callback. | `backend/tests/test_command_bus.py`; SQLite status persistence test; 60-second real broker-loss run. | Implementation and live 60-second persistence verified; five-minute integration remains open. |
| Timeout statuses lacked persisted command IDs | `_fallback` now sets `command_id`; SQLite logger extracts command ID directly from status or acknowledgement. | Timeout and SQLite status tests; live run verifies no healthy timeout on 60-second acceptance. | Unit/60-second behavior closed; five-minute failed run leaves five commands without terminal status. |
| Applied/rejected/duplicate/unknown statuses were not all broadcast/persisted | Terminal acknowledgement paths now publish persisted status callbacks. | Command-bus and WebSocket broadcast tests. | Closed. |
| Async SQLite writer timestamps reflected drain time, obscuring event ordering | Capture command, acknowledgment, status, and message timestamps when queued; avoid retention scans below the configured limit. | `backend/tests/test_sqlite_logger.py`; `sim/tests/test_m1_live_harness.py`; live evidence below. | 60-second run passes exact lifecycle reconciliation; five-minute live attempt remains unresolved. |
| Live harness reconciled only shortly after initial acknowledgments | Reconcile the complete healthy interval, constrain boundary snapshots by event timestamps/command IDs, distinguish post-loss transport errors, and require per-signal fallback after shutdown. | `sim/tests/test_m1_live_harness.py`; real 60-second and failed 300-second attempts. | 60-second acceptance passes with 333 commands: 324 applied, 9 boundary-in-flight and later timed out, 36 post-loss publication failures, and fallback on all 9 signals. Five-minute attempt failed with five commands lacking terminal records. |
| SUMO/headless configuration and live bridge behavior could diverge | Added canonical SUMO phase adapter; share phase safety/configuration; apply `hold_s` consistently and support configured multi-green programs without inventing phases. | `controller/tests/test_sumo_config.py`; controller/headless/bridge synthetic tests. | Implementation tested; Yerevan network has only one actual green phase per signal, so no genuine competition is demonstrated. |
| randomTrips command used unsupported `--threads` option | Removed the unsupported option; added platform-aware SUMO tool discovery/command construction and corrected the 60-second workflow label. | `sim/tests/test_sumo_tools.py`; CI workflow retained/enabled. | Local regression tests pass; remote GitHub Actions rerun pending. |
| Dashboard matched an old acknowledgment by signal only | Correlate acknowledgments by `command_id` and present pending, rejected, timeout, and stale states accurately. | `dashboard/src/components/PerSignalPanel.test.tsx`. | Closed by focused tests. |
| Dashboard had no live per-edge speed observation path | Add optional `edge_id` to the vehicle-state contract, validate geometry in backend, aggregate incoming edge speeds, and preserve distinct missing-observation styling. | Backend validation/schema tests; `dashboard/src/components/roadSpeed.test.ts` and `MapArea.test.jsx`. | Closed by tests; Docker live observation integration remains blocked. |
| Reset did not clear runtime state | Added `InMemoryTrafficState.reset()` and reset endpoint behavior. | `test_scenario_reset_clears_runtime_state`. | Closed. |
| Vehicle validation lacked network bounds and realistic speed ceiling | Added Yerevan network geofence and 300 km/h ceiling. | `backend/tests/test_validation.py` and message-handler tests. | Closed. |
| Per-signal status was split across separate views | Added consolidated `PerSignalPanel` for phase, time, last command, and acknowledgement. | `dashboard/src/components/PerSignalPanel.test.tsx`. | Closed. |
| Road edges had no observation-aware speed style | Added missing-observation, free, moderate, and congested styles plus legend. | `dashboard/src/components/MapArea.test.jsx`. | Closed. |
| Seed terminology conflicted with the MVP plan | Set `TUNING_SEEDS=(1,2,3,4,5)`, `TEST_SEEDS=100–109`, and `HELD_OUT_SEEDS=1000–1019` in code and `AGENTS.md`. | `controller/tests/test_seeds.py`; experiment runner test; real paired runs use 100–102 only. | Closed; no held-out seed used. |
| Experiment runner lacked seed-list pairing/provenance protections | Added seed-list matrix, equivalent route pairing, incomplete-run rejection, raw trip/completion evidence, source/input hashes, runtime SUMO/libsumo version, and no-overwrite behavior. | `sim/tests/test_experiment_runner.py`, `test_tripinfo_to_metrics.py`; real six-run Round 3 matrix. | Implemented and exercised; Yerevan's single-green-phase limitation prevents adaptive-benefit claims. |
| Docker Compose M1 gate was blocked | Docker engine availability was checked and its HTTP 500 failure recorded. | Compose model/integration tests; no service-health claim. | Open: administrator elevation/WSL/Docker Desktop startup required. |

No defect was closed by weakening safety constraints, changing demand, enabling teleportation, editing result numbers, or using held-out seeds.

Current live evidence: `sim/output/r2-live-60s-20261201-h/` passes the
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
The five-minute defect remains open. Docker acceptance remains blocked by the
documented Docker Desktop Linux-engine HTTP 500/admin setup requirement.
