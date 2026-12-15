# Person 3 Final MVP Audit

**Audit date:** 2026-12-15
**Branch:** `fix/p3-final-mvp-remediation`
**Audited HEAD:** `009019b26f5724c6bb04a8fbd96d7d55831e4982`
**Working tree:** remediation changes remain uncommitted; no push or tag was made.

## Overall status

**PARTIAL.** The 300-second M1 control-loop and broker-fallback run and three consecutive 600-second canonical normal-demand demos now have live evidence. Each demo passed strict all-signal MQTT and WebSocket smoke acceptance and command/ACK reconciliation, with zero simulator-end timeouts. The 1,500 msg/s backend-processing target and external release/backup-video/alert-contract gates remain open.

### Task-count reconciliation

The prior report gave aggregate counts of **31 VERIFIED, 10 PARTIAL, 4 BLOCKED, and 1 DEFERRED** across 46 rows. Re-reading the supplied plan shows 48 explicit P3 task IDs; that earlier matrix omitted D14.03 and D14.05. Its per-task initial classifications were not preserved consistently, so this report does not invent an initial status for each row. The original aggregate is retained above and the final classification below is per task.

| Final status | Count |
|---|---:|
| VERIFIED | 37 |
| PARTIAL | 7 |
| BLOCKED | 4 |
| DEFERRED | 0 |
| **Total** | **48** |

Heavy-demand remains deferred by the approved scope decision; it is not one of these 48 P3 task IDs.

## Final task matrix

| Task ID | Final status | Acceptance evidence / remaining gap |
|---|---|---|
| 1.05 | VERIFIED | Pytest CI configuration; current local Python suites pass. |
| 1.06 | VERIFIED | Docker Compose broker/backend MQTT integration and health checks pass. |
| 1.13 | VERIFIED | FastAPI health and live MQTT subscriber verified in Docker. |
| 1.14 | VERIFIED | Pydantic schemas, examples, validation, and schema tests pass. |
| 1.21 | VERIFIED | Fake generator tests and live SUMO vehicle telemetry verified. |
| 1.22 | VERIFIED | Live telemetry, decisions, commands, ACKs, and WebSocket acceptance verified. |
| 1.29 | VERIFIED | Versioned schemas and payload examples are exercised by tests and live traffic. |
| 1.30 | VERIFIED | SQLite logging, bounded writer, retention, and persisted live records verified. |
| 1.37 | VERIFIED | Compose starts broker, backend, and dashboard with health checks. |
| 1.38 | PARTIAL | Initial-release / integration-bug tracking remains incomplete; no release was authorized. |
| N30.01 | VERIFIED | Canonical communication contracts and topics are consistent with backend models. |
| N30.08 | VERIFIED | Advisory uses `vyro/v1/vehicle/advisory`; live publish-to-WebSocket path is exercised. |
| N30.09 | VERIFIED | SignalCommand/ACK models, examples, and live command/ACK matching verified. |
| N30.10 | VERIFIED | Command publishing, matching ACKs, timeout handling, and failure cases tested. |
| D01.07 | VERIFIED | `/state` and `/scenario` exercised by live startup and integration tests. |
| D01.08 | VERIFIED | Real controller-to-command orchestration activated and observed in the live loop. |
| D01.09 | VERIFIED | Messages, commands, and ACKs persisted and reconciled from Docker SQLite. |
| D02.07 | VERIFIED | Real single-signal controller decision and bridge application verified. |
| D02.08 | VERIFIED | Applied/rejected/timeout ACK behavior and unmatched/delayed cases tested. |
| D02.09 | VERIFIED | Simulated-bridge integration tests and live broker/SUMO round trip pass. |
| D02.13 | VERIFIED | Shared live round trip observed for all nine configured signals. |
| D03.07 | VERIFIED | All-signal command batches observed in the official M1 and demo runs. |
| D03.08 | VERIFIED | Broker-loss fallback observed for all nine signals in the M1 run. |
| D03.09 | VERIFIED | Malformed payload validation and rate-limit regression tests pass. |
| D03.13 | VERIFIED | 300-second live all-signal M1 run completed; evidence is linked below. |
| D04.07 | VERIFIED | Backend defects found in this remediation round were fixed with focused regression tests. |
| D04.08 | VERIFIED | Broker, backend, and dashboard Compose startup and readiness verified. |
| D04.09 | VERIFIED | Control-loop/fallback integration tests and local CI-equivalent suites pass. |
| D04.13 | VERIFIED | Official five-minute live control-loop and broker-fallback evidence recorded. |
| D07.07 | VERIFIED | Live applied-command latency distribution measured from 2,574 matched ACKs. |
| D07.08 | PARTIAL | A 1,024-message bounded in-flight window improved a 1,500/s run to 1,485.25 backend-accepted msg/s with no loss, still 14.75/s below target. A 1,550/s headroom run saturated backend processing and missed its drain deadline. |
| D07.09 | VERIFIED | Broker, bridge, backend, and WebSocket recovery paths exercised; see recovery evidence. |
| D08.07 | PARTIAL | Current advisory flow persists and broadcasts; a 48-hour stale advisory is also accepted because no freshness policy is defined. |
| D08.08 | BLOCKED | P2 has no agreed congestion-alert transport schema/topic for backend WebSocket delivery. |
| D08.09 | VERIFIED | `docs/topics.md` was reconciled with current topics, REST endpoints, and WebSocket events. |
| D09.07 | VERIFIED | Canonical one-command startup uses `sim/demo_mvp.json`; three full 600-second normal/seed-102 runs and strict live smoke passed. |
| D09.08 | VERIFIED | Full smoke requires fresh telemetry, decisions, and correctly matched applied ACKs on MQTT and WebSocket for all nine signals. |
| D09.09 | VERIFIED | Docker base images are digest-pinned and backend dependencies locked; clean rebuild passed. |
| D09.13 | BLOCKED | Feature-freeze acceptance awaits shared P1/P2/P4 evidence and approval. |
| D10.07 | VERIFIED | Full presentation-length runs verified deterministic shutdown, drained pending commands, and zero new timeout statuses. |
| D10.08 | VERIFIED | All nine fallback signals observed 4.83 seconds after broker interruption in the latest M1 run. |
| D10.09 | PARTIAL | Sanitized source/evidence and Docker-image backups are prepared and checksummed; only one physical drive is available. |
| D10.13 | VERIFIED | Three consecutive full canonical normal/seed-102 600-second runs passed with 9/9 smoke coverage and zero command timeouts. |
| D11.05 | PARTIAL | Clean Docker rebuild, local suites, and quickstart passed; no clean-machine installation was performed. |
| D11.06 | PARTIAL | P3-owned blockers were remediated; cross-team alert, archive, and release dependencies remain. |
| D11.07 | BLOCKED | Release-tag readiness requires final approval; no tag was created or moved. |
| D14.03 | PARTIAL | One-command full simulation and smoke pass; P4 backup-video readiness is not evidenced. |
| D14.05 | BLOCKED | Shared final demonstration acceptance depends on P1/P2/P4 evidence and approval. |

## Confirmed defects, fixes, and residuals

| Severity | Root cause and reproduction | Resolution / remaining status |
|---|---|---|
| High | The former smoke test accepted health/MQTT/WebSocket connectivity without proving live control; earlier output had nine intersections but only four matching applied ACKs. | `scripts/smoke_mvp.py` now independently requires all configured signals' fresh telemetry, controller decisions, matched command/ACK pairs, and WebSocket delivery. Negative tests cover missing signal coverage, stale/retained/malformed/unmatched/rejected evidence. |
| High acceptance gap | Load harness drained against requested submissions, including messages refused before enqueue, so it could report false incomplete-drain results. | Drain accounting now follows broker-delivered run IDs and independently checks backend receipt and SQLite persistence. Regression tests were added. Corrected run still fails the genuine 1,500/s acceptance target. |
| Medium | The orchestrator continued publishing near simulator shutdown, producing nine final-boundary timeout statuses in each earlier seed-100 run. | `scripts/start_mvp.ps1 -WaitForCompletion` now stops the orchestrator ten simulation seconds before the end and verifies pending-command drain and unchanged fallback count. Three canonical full runs verified zero end-boundary timeouts. |
| Medium | PowerShell `Start-Process` with redirected streams exposed no `ExitCode` on the returned process object. The first supervised attempt therefore returned a false failure despite reaching simulation end. | The workflow now emits an explicit diagnostic and requires the terminal `end_reached` tick at the configured simulation time before reporting completion. The failed attempt is retained at `sim/output/mvp-startup/20261215-023746/`; it is excluded from the three successful runs. |
| High acceptance gap | At 1,500 requested publications/s with 512 in-flight, the publisher refused 33,679 of 89,978 submissions and backend ingress reached 856.8/s. Raising the test publisher's bounded in-flight window to 1,024 allowed all 89,978 to arrive and persist but reached only 1,485.25 accepted msg/s during the window. At 1,550 offered msg/s, backend ingress fell to 568.15/s and 56,226 broker-delivered messages were not accounted for by the 180-second drain deadline; backend CPU peaked at 155.39%. | No validation, logging, or safety behavior was disabled, and the 5,000-message publisher queue was not increased. The 1,024 in-flight cap is retained as a justified test-harness setting. The live bottleneck is backend full-path CPU/ingestion under sustained load; SQLite drained with zero write failures, but the exact CPU-heavy function remains unisolated. D07.08 remains PARTIAL. |
| Medium / policy gap | A 48-hour-old advisory with a valid schema was accepted and broadcast. | No stale-advisory TTL is defined by the shared contract. No TTL was invented; D08.07 remains PARTIAL pending an agreed policy. |
| Blocked dependency | The P2 congestion detector has no agreed event schema/topic for the backend/dashboard boundary. | No guessed transport contract was added; D08.08 remains BLOCKED on P2. |

### Backend test-count discrepancy

The historical 151- and 165-pass reports cannot be reproduced from their original environments because their exact source snapshots and collection logs were not retained. The discrepancy is therefore attributable only to differing/stale test snapshots or test-selection scope; it is not evidence that valid tests were deleted. A current diff and test inventory show no test removals. Current discovery reports **178 backend tests**; `python -m pytest backend/tests -q` passes all 178, and `python -m pytest -q` reports **351 passed, 1 skipped**. The one skip is the opt-in live SUMO/MQTT test; it was separately run with the documented opt-in and passed.

## Official M1 and command latency

Latest official run evidence: `sim/output/p3-round3-m1-live-20261215/summary.json`, with raw broker/backend/bridge logs in the same directory.

- Simulation reached **300 seconds** in 350.266 wall-clock seconds; all nine configured signals were covered.
- Broker interruption was requested at simulation second 240 and observed at 241; all nine fallback events were recorded 4.83 seconds after the broker kill. Broker restoration returned healthy.
- Healthy interval: **2,385/2,385** commands acknowledged; 2,367 applied and 18 safety-rejected because the requested phase transition was not configured; **zero healthy-operation timeouts and zero healthy-operation publish failures**.
- Across the full run including the intentional outage: 2,394 published, 2,385 acknowledged, 36 publish failures, and 9 timeouts. These failures/timeouts occurred during the broker outage, not healthy operation.
- No command was in flight at the shutdown boundary. The nine timeout statuses are not counted as applied.
- SQLite persistence instrumentation recorded 16,848 samples, max queue depth 83, max queue wait 241.851 ms, and max write 241.798 ms.
- Separate applied-command latency distribution evidence is retained under `sim/output/p3-round2-final-m1-300s-recovered/command-latency.json`: 2,574 applied ACK samples, mean 663.87 ms, p50 646.99 ms, p95 1,215.00 ms, max 1,396.01 ms.

## D07.08 sustained-load evidence

Latest sustained-load evidence: `sim/output/p3-round3-load/inflight1024-headroom-summary.json` and `inflight1024-headroom-raw.jsonl` (run `load-9fafe0fb9ad54299928d68e3b99c0924`). The closest target run used a 1,500/s offer and is recorded in `inflight1024-summary.json` and `inflight1024-raw.jsonl` (run `load-131f3f1d18734feb842a25c85e337d0c`).

| Measurement | 512 in-flight, 1,500/s offer | 1,024 in-flight, 1,500/s offer | 1,024 in-flight, 1,550/s offer |
|---|---:|---:|---:|
| Backend accepted rate during 60 s | 856.8 msg/s | 1,485.25 msg/s | 568.15 msg/s |
| Requested / publisher-queued messages | 89,978 / 56,299 | 89,978 / 89,978 | 92,977 / 92,692 |
| Publisher failures / PUBACKed | 33,679 / 56,299 | 0 / 89,978 | 285 / 92,692 |
| Broker-delivered run messages | 56,299 | 89,978 | 92,692 |
| Backend accepted / rejected by drain deadline | 56,299 / 0 | 89,978 / 0 | 36,466 / 0 |
| SQLite persisted run messages / write failures | 56,299 / 0 | 89,978 / 0 | 36,466 / 0 |
| Broker-to-backend not accounted by drain deadline | 0 | 0 | 56,226 |
| Drain after measurement / queue depth | 9.641 s / 0 | 5.110 s / 0 | 184.719 s / 0 |
| Backend CPU / memory peak | 76.80% / 42.17 MiB | 68.41% / 177 MiB | 155.39% / 229.6 MiB |
| Post-load canary persisted | 10/10 | 10/10 | 10/10 |

The bounded publisher queue remains 5,000 messages; only the publisher in-flight cap changed from 512 to 1,024. The 1,500/s offer fully drained and persisted without loss, but its measured accepted rate was 14.75 msg/s below the acceptance threshold. The 1,550/s run overloaded the backend; it did not prove message loss, but 56,226 broker-delivered messages remained unaccounted for at the harness's 180-second deadline. SQLite queue depth returned to zero and recorded no write failures. A direct callback profile reached 13,108 callbacks/s, so it is not an end-to-end capacity result; the exact CPU-heavy point in the full live path remains to be isolated. The load harness now requires backend accepted throughput of at least 1,500 msg/s before setting `backend_acceptance_passed`; D07.08 remains **PARTIAL**.

## Recovery, fallback, and advisory evidence

- Broker interruption/restoration and all-signal fallback: official M1 evidence above.
- Bridge interruption/restart and fresh command/ACK recovery: `sim/output/p3-round2-recovery/bridge-interruption.json` and `bridge-restart.json`.
- WebSocket disconnect/reconnect received distinct fresh applied ACKs before and after reconnect: `sim/output/p3-round2-recovery/websocket-reconnect.json`.
- Backend restart during simulation resumed the real control loop and passed strict all-signal smoke: `sim/output/mvp-startup/20261215-013636/`.
- Duplicate, delayed, unmatched, and timeout ACK cases are covered by command-bus tests. No separate expiry policy is specified by the current command contract.
- Advisory live test used `vyro/v1/vehicle/advisory`: two current valid deliveries, duplicate delivery, one 48-hour stale advisory accepted/broadcast, and two malformed/missing-field rejections; three valid rows persisted in SQLite. Evidence: `sim/output/p3-round2-advisory-live/evidence.json`.

## Three consecutive canonical full demo runs

All runs used `sim/demo_mvp.json` (normal scenario, seed 102, VYRO policy, 600 simulation seconds) and completed `scripts/start_mvp.ps1 -WaitForCompletion` without manual intervention. Each strict smoke record requires all nine signals' telemetry, controller decisions, and correctly matched applied command/ACK pairs independently on MQTT and WebSocket. Each run stopped the orchestrator at simulation second 590, drained pending commands to zero, reached simulation second 600, and recorded zero end-boundary timeouts and no increase in fallback count. Per-run smoke logs and `run-info.json` are in the listed directories; all command IDs reconcile to ACKs matching command ID, signal ID, and phase in `sim/output/p3-round3-canonical-demos/command-ack-final.json`.

| Run ID | Startup duration | Simulation | Published | Applied | Rejected | Timeout | Signal coverage |
|---|---:|---:|---:|---:|---:|---:|---:|
| `20261215-105335` | 71.360 s | 600 s | 6,066 | 5,993 | 73 | 0 | 9/9 MQTT + WebSocket |
| `20261215-110733` | 11.935 s | 600 s | 5,877 | 5,814 | 63 | 0 | 9/9 MQTT + WebSocket |
| `20261215-111917` | 11.877 s | 600 s | 5,868 | 5,804 | 64 | 0 | 9/9 MQTT + WebSocket |

Across the three runs, all **17,811/17,811** published commands have a matching terminal ACK; 17,611 were applied and 200 were correctly rejected by phase validation. There were zero unmatched ACKs and zero timeouts. Per-signal counts and UTC query windows are in the machine-readable reconciliation JSON. The earlier seed-100 runs remain historical and are not included.

## Merge-resolution changes

`sim/demo_mvp.json` is the sole active demo configuration: normal/VYRO, seed 102, and 600 seconds. `sim/generate_demo_routes.py` now generates the configured route using the shared SUMO command builder, and `scripts/run_m1_live.py` invokes it rather than relying on ignored seed-specific files from a developer checkout. The CI live job no longer generates unrelated seed-100 routes. The P3 startup preflight, Compose/dashboard health checks, strict smoke, evidence logging, and process cleanup are retained alongside upstream's configured signal file, realtime pacing, tripinfo output, and selected seed.

The full-demo shutdown stops the orchestrator before SUMO's end and checks pending commands, cumulative fallback count, and orchestrator state through the additive `/metrics/command-status` endpoint. The three canonical live runs now verify this drain behavior end to end. Clean-checkout route-generation tests remain separate from M1/demo acceptance.

`docs/MVP_SCOPE_DECISION.md` remains authoritative: normal traffic is mandatory; heavy demand and its experiment matrix are post-MVP deferred. No congestion-alert topic was invented because P2 still has not provided an agreed transport contract. The advisory contract requires UTC timestamps but defines no maximum age; stale valid advisories remain accepted by the backend.

## Verification results

| Command/check | Result |
|---|---|
| `python -m pytest -q` | 351 passed, 1 skipped |
| `python -m pytest backend/tests -q` | 178 passed |
| Opt-in live MQTT/SUMO pytest | 1 passed in 2.61 s with `VYRO_RUN_MQTT_E2E=1`, Compose Mosquitto, and SUMO; temporary broker container/network were removed |
| `python -m ruff check .` | Passed |
| Dashboard `npm ci` | Passed from merged lockfile |
| Dashboard lint | Passed |
| Dashboard tests | 23 files, 81 tests passed using `npm.cmd --prefix dashboard test -- --maxWorkers=2` |
| Dashboard production build | Passed |
| Dependency audit note | `npm ci` reports one low-severity npm advisory; no unrelated dependency change was made. |
| `docker compose config --quiet` | Passed |
| PowerShell parser validation | `scripts/start_mvp.ps1` parsed without syntax errors |
| Docker Compose configuration and canonical startup/build | Passed; three complete 600-second Compose-backed demos |
| Full live smoke / canonical demo | Three consecutive runs passed with 9/9 MQTT and WebSocket signal coverage |
| `git diff --check` and `git diff --cached --check` | Passed; Git reported CRLF normalization warnings only. `git ls-files -u` is empty and no conflict markers remain. |

Remote GitHub Actions run 95 passed on the branch's old commit `f3e89f6`; it does **not** validate the current uncommitted worktree.

## Backup, release readiness, and external dependencies

Sanitized source/evidence and Docker-image archives with SHA-256 checksums are prepared under `sim/output/p3-round2-backups/`: `vyro-p3-worktree-and-evidence-20261215.zip` and `vyro-docker-images-20261215.tar`. Their checksums and entry/image manifests are in `SHA256SUMS.txt` and `BACKUP_MANIFEST.json`; ZIP CRC and Docker tar readability checks passed. Only one physical disk was detected, so the required two-independent-drive backup is **not** verified and D10.09 remains PARTIAL. The backup does not contain `.env`, credentials, generated databases, or `node_modules`.

Release publication is not authorized and no tag was created. The branch is not ready for a final release tag. Outstanding shared dependencies:

- **P2:** define the congestion-alert transport contract; confirm final result rows and archived `results/mvp/`.
- **P1:** provide/approve official experiment artifacts and any required SUMO/network sign-off.
- **P4:** provide backup video and final dashboard/demo evidence.
- **Team/release owner:** approve feature freeze and release candidate.
- **Operations:** copy and verify the backup on a second independent physical drive; clean-machine installation evidence is also absent.

Known limits: the network has one valid green phase per signal; no alternate phases were fabricated. Heavy-demand remains deferred. No clean-machine install or backup-video review was performed. The 1,500 msg/s target remains incomplete.

## Current worktree and evidence manifest

The three canonical run directories are `sim/output/mvp-startup/20261215-105335/`, `20261215-110733/`, and `20261215-111917/`. Their logs, smoke results, and JSON run metadata are raw artifacts. The independently reconciled command/ACK results are in `sim/output/p3-round3-canonical-demos/command-ack-final.json`; a checksum manifest is recorded beside it. All output paths are ignored by Git.

Current working-tree changes are limited to:

- Backend: `app.py`, `command_bus.py`, `latency.py`, `message_handler.py`, `mqtt_subscriber.py`, `sqlite_logger.py`, `validation.py`.
- Tests: `backend/tests/test_command_bus.py`, `test_message_handler.py`, `test_mqtt_subscriber.py`, `test_smoke_mvp.py`, `test_sqlite_logger.py`, `test_validation.py`; `sim/tests/test_load_test_mqtt.py`, `test_sumo_mqtt_control_e2e.py`; dashboard `RunStatus.test.jsx`, `ScenarioPage.test.jsx`.
- Scripts: `scripts/load_test_mqtt.py`, `scripts/smoke_mvp.py`.
- Documentation: this audit and `docs/status_P3.md`.

The generated `trips.trips.xml` side effect from route generation was restored byte-for-byte to HEAD. No unresolved Git index entries remain. No commit, push, or tag was created.

## Changed source, tests, and documentation

- `.github/workflows/ci.yml`
- `README.md`
- `backend/Dockerfile`
- `backend/requirements.lock` (new)
- `backend/src/vyro_backend/app.py`
- `backend/src/vyro_backend/command_bus.py`
- `backend/src/vyro_backend/message_handler.py`
- `backend/src/vyro_backend/mqtt_subscriber.py`
- `backend/src/vyro_backend/sqlite_logger.py`
- `backend/src/vyro_backend/websocket_manager.py`
- `backend/tests/test_compose_config.py`
- `backend/tests/test_message_handler.py`
- `backend/tests/test_sqlite_logger.py`
- `backend/tests/test_smoke_mvp.py` (new)
- `compose.yaml`
- `dashboard/Dockerfile`
- `dashboard/src/store.test.ts`
- `docs/P3_FINAL_MVP_AUDIT.md`
- `docs/status_P3.md`
- `docs/topics.md`
- `docs/scenarios.md`
- `pyproject.toml`
- `scripts/load_test_mqtt.py` (new)
- `scripts/README.md`
- `scripts/run_m1_live.py`
- `scripts/smoke_mvp.py`
- `scripts/start_mvp.ps1`
- `sim/generate_demo_routes.py` (new)
- `sim/README.md`
- `sim/tests/test_demo_config.py`
- `sim/tests/test_generate_demo_routes.py` (new)
- `sim/tests/test_m1_live_harness.py`
- `backend/tests/test_app_wiring.py`
- `backend/tests/test_command_bus.py`
- `sim/tests/test_load_test_mqtt.py` (new)
