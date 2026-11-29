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
| D02.04 | partial | `controller/src/vyro_controller/estimator.py`, `controller/tests/test_estimator.py` | Estimator behavior exists, but no dedicated D02 role/acceptance test names or result artifact are identifiable. |
| D02.05 | partial | `controller/src/vyro_controller/pressure.py`, `controller/tests/test_types_pressure_safety.py` | Pressure behavior exists, but a dedicated D02 acceptance case is not identifiable. |
| D02.06 | partial | `controller/src/vyro_controller/safety.py`, `controller/tests/test_safety.py`, `controller/tests/test_decide.py` | Safety code/tests exist, but D02-specific acceptance evidence is not identifiable. |
