# P2 status

Audit scope: Week 1 steps 1.01-1.40 plus N30.05-N30.07, D01.04-D01.06, D02.04-D02.06.
The attached plan text was not present as a repository file; no Week 1 step-by-step acceptance criteria beyond the prompt checklist could be verified without guessing.

| Step ID | Status | Evidence (file path + test name) | What is wrong or absent |
|---|---|---|---|
| 1.01-1.40 | unverified | `python -m pytest`; no plan/checklist file in the repository | The per-step plan is not available locally, so individual acceptance criteria cannot be checked. |
| N30.05 | done | `controller/src/vyro_controller/state.py::Action`, `controller/src/vyro_controller/decide.py::decide`; `controller/tests/test_state.py`, `controller/tests/test_decide.py::test_decide_returns_safe_pressure_action` | - |
| N30.06 | done | `controller/src/vyro_controller/pressure.py::PressureController`; `controller/tests/test_types_pressure_safety.py`, `controller/tests/test_decide.py::test_decide_returns_safe_pressure_action` | - |
| N30.07 | done | `controller/src/vyro_controller/safety.py`; `controller/tests/test_safety.py` | - |
| D01.04 | done | `controller/src/vyro_controller/estimator.py::estimate_queues`, `estimate_state`; `controller/tests/test_estimator.py` | The estimator uses state/detector/probe observations only and has no SUMO/TraCI import dependency. |
| D01.05 | done | `backend/src/vyro_backend/adapters.py::intersection_to_state`, `state_to_intersection`, `command_to_action`, `action_to_command`; `backend/tests/test_controller_schema_contract.py` | - |
| D01.06 | done | `controller/src/vyro_controller/decide.py::decide`; `controller/tests/test_decide.py::test_decide_rechecks_pressure_action_and_holds_on_unsafe_switch`, `test_decide_emits_no_action_for_unconfigured_observed_phase` | Every candidate is passed through `apply_safety`; unsafe switches become holds or no action, and the focused test passes. |
| D02.04 | implemented; real-database replay pending | `sim/replay_sqlite_snapshots.py`; `sim/tests/test_replay_sqlite_snapshots.py::test_replays_valid_snapshots_through_estimator_and_controller` | Replays valid intersection-state rows for one configured signal, estimates queues, calls `decide()`, and writes JSON. The supplied database path was not present on this machine, so no user-database replay artifact could be produced. |
| D02.05 | done | `controller/src/vyro_controller/types.py`, `controller/src/vyro_controller/pressure.py`; `controller/tests/test_decide.py::test_max_green_cap_rotates_to_starved_demanded_phases`, `test_max_green_cap_holds_when_no_competing_phase_has_demand` | Green phases default to a 120-second cap (configurable per phase). Once capped, a phase with competing demand rotates to the next demanded green phase in configured order; existing clearance and minimum-green safety remain in force. |
| D02.06 | partial; measured input unavailable | `sim/webster_demands_from_sqlite.py`; `sim/generate_fixed_time_plan.py --no-seed`; `sim/tests/test_webster_demands_from_sqlite.py` | Added generation of phase flows from valid vehicle edge transitions in a selected normal-run SQLite time window, plus a no-seed path that preserves measured values. The checked-in demand file/plan still uses synthetic 900 veh/h placeholders because the supplied database path is not accessible in this checkout. |

## Additional scheduled P2 tasks

| Step ID | Status | Evidence | Notes |
|---|---|---|---|
| D03.04 | implemented | `backend/tests/test_orchestrator.py::test_multiple_signal_actions_are_published`, `test_default_controller_runs_real_decide_for_one_configured_signal`; `controller/src/vyro_controller/decide.py` | All configured signals are decided from `signals.json`; the current Yerevan network has one valid green phase per signal. |
| D03.05 | done | `controller/tests/test_safety.py::test_minimum_green_blocks_switch`, `controller/tests/test_decide.py` | Minimum green and clearance constraints remain enforced. |
| D03.06 | done | `controller/tests/test_import_boundaries.py::test_controller_imports_do_not_depend_on_transport_or_simulator_modules` | Forbidden simulator/transport dependencies remain guarded by AST tests. |
| D04.04 | implemented and exercised | `sim/headless_runner.py`, `sim/experiment_runner.py`; `sim/run_tuning_matrix.py` normal runs | The normal tuning matrix ran headlessly without MQTT. SUMO's TraCI fallback was used because the installed libsumo DLL could not load. |
| D04.05 | done; extended normal matrix reproduced | `results/tuning/normal_{fixed,vyro}_seed{100..104}/metrics.csv`, `run.json`; `sim/build_tuning_results.py` | All ten normal runs completed with 450 arrivals each. Heavy seeds remain incomplete because the heavy scenario did not drain safely. |
| D04.06 | done | `docs/status_D03.md`; `controller/tests/test_safety.py`, `controller/tests/test_decide.py`, `controller/tests/test_import_boundaries.py` | Controller remediation and regression tests are recorded; no safety constraint was weakened. |
| D07.01 | initial normal matrix complete; expanded losses recorded; heavy blocked | `results/tuning-d08-final/comparison.csv`, `losses.md`; `docs/status_D07.md` | The 100-109 normal matrix found VYRO losses on seeds 106 and 108; heavy comparison lacks complete runs. |
| D07.04 | normal losses reviewed; heavy blocked | `results/tuning-d08-final/losses.md`; `docs/tuning_D07.md` | Seeds 106 and 108 lose; the single-green topology offers no phase-selection weight or spillback fix. Heavy losses remain unknown. |
| D07.05 | no safe/effective tuning change justified | `docs/tuning_D07.md`; `results/tuning-d08-maxgreen81/` | An 81 s maximum-green candidate yielded identical KPI rows to the 120 s default; no safety constraint was weakened. |
| D07.06 | done | `sim/evaluate_queue_estimates.py`; `results/tuning/queue-estimates/normal_vyro_seed100.csv`; `sim/tests/test_evaluate_queue_estimates.py`; `controller/tests/test_import_boundaries.py` | Per-approach queue comparison ran for normal VYRO seed 100; ground-truth import guard passes. |

| D08.04 | done | `controller/src/vyro_controller/congestion.py::CongestionDetector`; `controller/tests/test_congestion.py` | Pure per-approach speed-ratio detector with 10 s activation dwell, 0.5 activation ratio, 0.6 recovery hysteresis, UTC/monotonic validation, and missing-observation behavior. |
| D08.05 | done for normal seeds 100-109; heavy blocked | `controller/config_mvp.yaml`; `docs/tuning_D07.md`; local `results/tuning-d08-final/` and `results/tuning-d08-maxgreen81/` | The final normal matrix found losses on seeds 106 and 108. The tested 81 s maximum-green candidate produced identical KPI rows, so no weight/spillback/minimum-green change was retained. Heavy evidence remains incomplete. |
| D08.06 | done | `docs/algorithms.md`; `controller/config_mvp.yaml` | Documents estimator, detector defaults and hysteresis, phase-pressure policy, safety constraints, and tuning outcome. |
