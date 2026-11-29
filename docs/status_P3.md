# P3 status

Audit scope: Week 1 steps 1.01-1.40 plus N30.01, N30.08-N30.10, D01.07-D01.09, D02.07-D02.09.
The attached plan text was not present as a repository file; no Week 1 step-by-step acceptance criteria beyond the prompt checklist could be verified without guessing.

| Step ID | Status | Evidence (file path + test name) | What is wrong or absent |
|---|---|---|---|
| 1.01-1.40 | unverified | `python -m pytest`; no plan/checklist file in the repository | The per-step plan is not available locally, so individual acceptance criteria cannot be checked. |
| 1.38 | missing | no release/tag command run | Live 1.33 gate is skipped, so v0.0.1 must not be tagged. |
| P3 hygiene | done | `.gitignore::node_modules/`; `git ls-files node_modules`; `npm ci` | `node_modules/` is ignored and removed from the git index; `npm ci` completed successfully in `dashboard/` (engine warnings only). |
| N30.01 | done | `docs/contracts.md`; `backend/src/vyro_backend/schemas/intersection_state.py`, `signal_command.py`, `controller_ack.py`; `backend/tests/test_schemas.py::test_intersection_state_accepts_canonical_names_and_serializes_them`; `test_controller_schema_contract.py` | Canonical names and additive legacy aliases are verified; topics/QoS and command/ack fields match the contract. |
| N30.08 | partial | `backend/src/vyro_backend/schemas/`; `backend/tests/test_schemas.py`, `test_message_handler.py` | Pydantic schemas/tests exist, but legacy/canonical shape compatibility prevents full contract freeze. |
| N30.09 | partial | `backend/src/vyro_backend/mqtt_subscriber.py`; `backend/tests/test_mqtt_subscriber.py`, `test_publish_path.py` | MQTT publish/subscribe code/tests exist; live broker credentials and broker round trips need runtime verification. |
| N30.10 | partial | `compose.yaml`; `mosquitto/config/mosquitto.conf`; `backend/tests/test_compose_config.py`, `test_compose_integration.py` | Compose uses `.env` credentials and tests exist, but main CI status was not queried and the live broker stack was not started here. |
| D01.07 | done | `backend/src/vyro_backend/in_memory_state.py`; `backend/tests/test_in_memory_state.py`, `test_message_handler.py` | - |
| D01.08 | done | `backend/src/vyro_backend/command_bus.py`; `backend/tests/test_command_bus.py`, `test_bridge_commands.py` | - |
| D01.09 | done | `backend/src/vyro_backend/app.py`, `mqtt_subscriber.py`, `websocket_manager.py`; `backend/tests/test_websocket_broadcast.py`, `test_mqtt_subscriber.py` | - |
| D02.07 | done | `backend/src/vyro_backend/orchestrator.py::tick`; `backend/tests/test_orchestrator.py::test_default_controller_runs_real_decide_for_one_configured_signal`, `test_controller_action_is_published_with_its_hold_duration` | One configured signal now uses real `decide()` as the default controller and its decision, pressure, and safety result are logged. |
| D02.08 | done | `backend/src/vyro_backend/orchestrator.py`, `backend/tests/test_orchestrator.py::test_multiple_signal_actions_are_published`, `test_orchestrator_rejects_action_not_in_trusted_config`, `test_orchestrator_controls_only_configured_signal` | Multi-signal orchestration, stale-state skipping, trusted-config rejection, and one-signal control are tested. |
| D02.09 | done | `backend/src/vyro_backend/sqlite_logger.py`; `backend/tests/test_sqlite_logger.py`, `test_latency.py` | Command/ack logging and latency histogram code are covered by focused tests. |
