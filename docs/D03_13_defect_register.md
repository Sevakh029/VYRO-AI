# D03.13 Defect Register

| Defect | Fix | Regression evidence | Remaining status |
|---|---|---|---|
| Nine signals had only one valid green phase and identical aggregate pressure | Compared all nine entries with `yerevan_v0.net.xml`; confirmed each actual program has only green phase 0 plus yellow/all-red phases. Added phase-specific approach detectors and logging. | Controller and orchestrator tests for north/east distributions and phase-specific pressure. | No legitimate alternative green phases exist in the network; no artificial phases were invented. |
| Libsumo ground-truth import guard was incomplete | Added `libsumo` to the controller forbidden-import boundary. | `controller/tests/test_import_boundaries.py`. | Closed. |
| Heavy validator accepted missing or `arrival=-1` trip records | Validator now rejects missing arrivals and negative arrivals. | `sim/tests/test_run_demand_scenario.py`. | Closed as a validator fix; heavy run remains blocked by 150 invalid routes, 164 waiting vehicles, 398 running vehicles, and 114 finished trips at 1,800 s. |
| Heavy rerun used SUMO teleport behavior | Restored explicit teleport disablement with `--time-to-teleport -1`; reran without enabling teleportation. | Genuine heavy rerun produced 0 new requirement bypass and failed drain acceptance. | Open: network/routing/congestion defect. |
| Publication failures were not persisted consistently | Publication-failure statuses now include command ID, signal ID, reason, and topic and invoke the status callback. | `backend/tests/test_command_bus.py`; SQLite status persistence test. | Closed for implementation; Docker broker-loss evidence requires Docker or a live broker run. |
| Timeout statuses lacked persisted command IDs | `_fallback` now sets `command_id`; SQLite logger extracts command ID directly from status or acknowledgement. | Timeout and SQLite status tests. | Closed. |
| Applied/rejected/duplicate/unknown statuses were not all broadcast/persisted | Terminal acknowledgement paths now publish persisted status callbacks. | Command-bus and WebSocket broadcast tests. | Closed. |
| Reset did not clear runtime state | Added `InMemoryTrafficState.reset()` and reset endpoint behavior. | `test_scenario_reset_clears_runtime_state`. | Closed. |
| Vehicle validation lacked network bounds and realistic speed ceiling | Added Yerevan network geofence and 300 km/h ceiling. | `backend/tests/test_validation.py` and message-handler tests. | Closed. |
| Per-signal status was split across separate views | Added consolidated `PerSignalPanel` for phase, time, last command, and acknowledgement. | `dashboard/src/components/PerSignalPanel.test.tsx`. | Closed. |
| Road edges had no observation-aware speed style | Added missing-observation, free, moderate, and congested styles plus legend. | `dashboard/src/components/MapArea.test.jsx`. | Closed. |
| Seed terminology conflicted with the MVP plan | Reconciled tuning seeds to 100–109 and held-out/final-test seeds to 1000–1019 in code and AGENTS.md. | `controller/tests/test_seeds.py`; experiment runner test. | Closed. |
| Docker Compose M1 gate was blocked | Docker engine availability was checked and its HTTP 500 failure recorded. | Compose model/integration tests; no service-health claim. | Open: administrator elevation/WSL/Docker Desktop startup required. |

No defect was closed by weakening safety constraints, changing demand, enabling teleportation, editing result numbers, or using held-out seeds.
