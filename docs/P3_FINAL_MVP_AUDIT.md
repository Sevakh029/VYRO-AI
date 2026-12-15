# Person 3 Final MVP Audit

**Audit date:** 2026-12-15
**Branch:** `fix/p3-final-mvp-remediation`
**Audited HEAD:** `f3e89f6b868d5f2fb6849ee077b25ddb8e92b61b`
**Working tree:** contains the uncommitted changes listed below; no commit, push, merge, or tag was made.

## Overall status

**PARTIAL.** The 300-second M1 control-loop and broker-fallback run, strict live smoke, three complete normal-demand demonstrations, and the independent recovery checks have evidence. The 1,500 msg/s backend-processing target was not reached, nine commands per demo timed out at the simulator-end boundary, and external release/backup-video/alert-contract gates remain open.

### Task-count reconciliation

The prior report gave aggregate counts of **31 VERIFIED, 10 PARTIAL, 4 BLOCKED, and 1 DEFERRED** across 46 rows. Re-reading the supplied plan shows 48 explicit P3 task IDs; that earlier matrix omitted D14.03 and D14.05. Its per-task initial classifications were not preserved consistently, so this report does not invent an initial status for each row. The original aggregate is retained above and the final classification below is per task.

| Final status | Count |
|---|---:|
| VERIFIED | 36 |
| PARTIAL | 8 |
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
| D07.08 | PARTIAL | Sustained publisher calls reached 1,499.617/s, but only 583.35/s were accepted/delivered/processed; 50,014 submissions were refused. |
| D07.09 | VERIFIED | Broker, bridge, backend, and WebSocket recovery paths exercised; see recovery evidence. |
| D08.07 | PARTIAL | Current advisory flow persists and broadcasts; a 48-hour stale advisory is also accepted because no freshness policy is defined. |
| D08.08 | BLOCKED | P2 has no agreed congestion-alert transport schema/topic for backend WebSocket delivery. |
| D08.09 | VERIFIED | `docs/topics.md` was reconciled with current topics, REST endpoints, and WebSocket events. |
| D09.07 | VERIFIED | One-command startup activates the configured policy, waits for health, and runs strict smoke. |
| D09.08 | VERIFIED | Full smoke requires fresh telemetry, decisions, and correctly matched applied ACKs on MQTT and WebSocket for all nine signals. |
| D09.09 | VERIFIED | Docker base images are digest-pinned and backend dependencies locked; clean rebuild passed. |
| D09.13 | BLOCKED | Feature-freeze acceptance awaits shared P1/P2/P4 evidence and approval. |
| D10.07 | PARTIAL | Shutdown behavior was hardened; nine commands still time out at the exact simulation-end boundary in each full run. |
| D10.08 | VERIFIED | All nine fallback signals observed about 3.82 wall-clock seconds after broker interruption. |
| D10.09 | PARTIAL | Sanitized source/evidence and Docker-image backups are prepared and checksummed; only one physical drive is available. |
| D10.13 | VERIFIED | Three consecutive supervised normal/seed-100 runs each reached 600 simulation seconds and passed 9/9 smoke coverage; boundary timeouts are disclosed below. |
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
| Medium | After SUMO exited, the orchestrator continued publishing during the backend stale-state grace period, producing 45 timeout statuses per unsupervised run. | `scripts/start_mvp.ps1 -WaitForCompletion` waits for the configured end and stops the orchestrator immediately. Supervised runs now have nine final-boundary timeouts rather than 45; the remaining batch is still a documented limitation. |
| Medium | PowerShell `Start-Process` with redirected streams exposed no `ExitCode` on the returned process object. The first supervised attempt therefore returned a false failure despite reaching simulation end. | The workflow now emits an explicit diagnostic and requires the terminal `end_reached` tick at the configured simulation time before reporting completion. The failed attempt is retained at `sim/output/mvp-startup/20261215-023746/`; it is excluded from the three successful runs. |
| High acceptance gap | At 1,500 requested publications/s, the bounded publisher refused 50,014 submissions; the actual accepted rate was 583.35/s. Backend CPU peaked at 93.06%. | Validation, bounded queues, persistence, and safety behavior were not weakened. No speculative timeout/queue increase was made. The CPU hotspot is not yet isolated; D07.08 remains PARTIAL. |
| Medium / policy gap | A 48-hour-old advisory with a valid schema was accepted and broadcast. | No stale-advisory TTL is defined by the shared contract. No TTL was invented; D08.07 remains PARTIAL pending an agreed policy. |
| Blocked dependency | The P2 congestion detector has no agreed event schema/topic for the backend/dashboard boundary. | No guessed transport contract was added; D08.08 remains BLOCKED on P2. |

### Backend test-count discrepancy

The previous report's 151 backend passes were a stale snapshot, not missing or overwritten tests. Current discovery reports **167 backend passes**. Sixteen focused cases are now present for the backend regressions (including strict smoke acceptance, ingestion/backpressure, and retention); no removed backend tests were found. The separately reported 165 was an intermediate run before the last two cases were included. Final results: `python -m pytest -q` is **332 passed, 1 skipped**, and `python -m pytest backend/tests -q` is **167 passed**. The one full-suite skip is the opt-in live test; it was run separately with its documented opt-in and passed.

## Official M1 and command latency

Evidence: `sim/output/p3-round2-final-m1-300s-recovered/summary.json` and `command-latency.json`.

- Simulation reached **300 seconds**; all nine configured signals were covered.
- Broker interruption occurred at simulation time 242; fallback was observed for every signal about **3.82 wall-clock seconds** after interruption, with approximately 1.1 ms spread across signals.
- Broker and backend MQTT connectivity recovered after broker restoration.
- Healthy interval: 2,601 commands acknowledged; 2,574 applied and 27 rejected by configured phase validation; **zero healthy-operation timeouts and zero healthy-operation publish failures**.
- During the outage: 36 publish failures and 9 timeouts were recorded.
- Latency uses 2,574 applied ACKs: mean **663.87 ms**, p50 **646.99 ms**, p95 **1,215.00 ms**, max **1,396.01 ms**. All nine signals are represented.
- SQLite persistence metrics: 18,360 samples, maximum queue depth 93, maximum queue wait 189.417 ms, maximum write 184.611 ms.

## D07.08 sustained-load evidence

Evidence: `sim/output/p3-round2-load-final-20261215-015933/load-summary.json` and `load-raw.jsonl`.

| Measurement | Result |
|---|---:|
| Requested publisher call rate | 1,499.617 msg/s |
| Requested submissions | 89,977 |
| Publisher submissions refused | 50,014 |
| PUBACK / broker-observed / backend-received / SQLite-persisted | 39,963 |
| Achieved accepted / broker / backend ingress rate | 583.35 msg/s |
| Backend accepted / rejected | 39,963 / 0 |
| Unexpected loss after accepted publication | 0 |
| Post-load drain | 9.875 s; final queue depth 0 |
| Peak SQLite queue depth | 298 |
| SQLite batch write mean / p95 | 17.72 ms / 28.20 ms |
| SQLite queue wait mean / p95 | 9.34 ms / 22.56 ms |
| Backend CPU peak / memory peak | 93.06% / about 137 MiB |
| Post-load canary persisted | 10/10 |
| Command latency / ACK completion | No command loop was active; no command samples to report |

Requested call rate is not reported as achieved throughput. The acceptance target was **not met**.

## Recovery, fallback, and advisory evidence

- Broker interruption/restoration and all-signal fallback: official M1 evidence above.
- Bridge interruption/restart and fresh command/ACK recovery: `sim/output/p3-round2-recovery/bridge-interruption.json` and `bridge-restart.json`.
- WebSocket disconnect/reconnect received distinct fresh applied ACKs before and after reconnect: `sim/output/p3-round2-recovery/websocket-reconnect.json`.
- Backend restart during simulation resumed the real control loop and passed strict all-signal smoke: `sim/output/mvp-startup/20261215-013636/`.
- Duplicate, delayed, unmatched, and timeout ACK cases are covered by command-bus tests. No separate expiry policy is specified by the current command contract.
- Advisory live test used `vyro/v1/vehicle/advisory`: two current valid deliveries, duplicate delivery, one 48-hour stale advisory accepted/broadcast, and two malformed/missing-field rejections; three valid rows persisted in SQLite. Evidence: `sim/output/p3-round2-advisory-live/evidence.json`.

## Three consecutive full demo runs

All three runs used `scripts/demo_config.json` (normal scenario, seed 100, VYRO policy, 600 simulation seconds), returned success from `scripts/start_mvp.ps1 -WaitForCompletion`, and passed strict startup smoke with nine configured signals represented on MQTT and WebSocket. Full per-run smoke output is in each `smoke.log`; command/status reconciliation is in each `command-ack-final.json`.

| Run ID | Startup duration | Simulation | Published | Applied | Rejected | Timeout | Signal coverage |
|---|---:|---:|---:|---:|---:|---:|---:|
| `20261215-024545` | 57.213 s | 600 s | 756 | 734 | 13 | 9 | 9/9 applied |
| `20261215-025112` | 44.755 s | 600 s | 819 | 801 | 9 | 9 | 9/9 applied |
| `20261215-025500` | 51.473 s | 600 s | 783 | 739 | 35 | 9 | 9/9 applied |

The nine timeouts in each run are commands left pending at the final simulation boundary; they are not counted as applied. The runs are successful for startup, duration, and all-signal smoke acceptance, but are not error-free. Compose was stopped after each run's SQLite reconciliation. The earlier failed supervised attempt `20261215-023746` is not counted in the consecutive sequence.

## Verification results

| Command/check | Result |
|---|---|
| `python -m pytest -q` | 332 passed, 1 skipped |
| `python -m pytest backend/tests -q` | 167 passed |
| Opt-in live MQTT/SUMO pytest | 1 passed in 10.02 s with `VYRO_RUN_MQTT_E2E=1`, Docker Mosquitto, SUMO, and local configuration |
| `python -m ruff check .` | Passed |
| Python coverage | 83%; 2,515 statements, 416 missed |
| Dashboard `npm ci` | Passed |
| Dashboard lint | Passed |
| Dashboard tests | 11 files, 43 tests passed using `npm test -- --maxWorkers=2` |
| Dashboard production build | Passed |
| Dependency audit note | `npm ci` reports one low-severity npm advisory; no unrelated dependency change was made. |
| `docker compose config --quiet` | Passed |
| Clean Docker image rebuild | Passed; pinned backend/dashboard images rebuilt |
| Docker Compose health and dashboard | Broker/backend healthy; dashboard HTTP 200 |
| Full live smoke | Passed in all three accepted demo runs; 9/9 telemetry/decision/applied-pair coverage independently required on MQTT and WebSocket |
| `git diff --check` | Passed after final edits |

Remote GitHub Actions run 95 passed on the branch's old commit `f3e89f6`; it does **not** validate the current uncommitted worktree.

## Backup, release readiness, and external dependencies

Sanitized source/evidence and Docker-image archives with SHA-256 checksums are prepared under `sim/output/p3-round2-backups/`: `vyro-p3-worktree-and-evidence-20261215.zip` and `vyro-docker-images-20261215.tar`. Their checksums and entry/image manifests are in `SHA256SUMS.txt` and `BACKUP_MANIFEST.json`; ZIP CRC and Docker tar readability checks passed. Only one physical disk was detected, so the required two-independent-drive backup is **not** verified and D10.09 remains PARTIAL. The backup does not contain `.env`, credentials, generated databases, or `node_modules`.

Release publication is not authorized and no tag was created. The branch is not ready for a final release tag. Outstanding shared dependencies:

- **P2:** define the congestion-alert transport contract; confirm final result rows and archived `results/mvp/`.
- **P1:** provide/approve official experiment artifacts and any required SUMO/network sign-off.
- **P4:** provide backup video and final dashboard/demo evidence.
- **Team/release owner:** approve feature freeze and release candidate.
- **Operations:** copy and verify the backup on a second independent physical drive; clean-machine installation evidence is also absent.

Known limits: the network has one valid green phase per signal; no alternate phases were fabricated. Heavy-demand remains deferred. No clean-machine install or backup-video review was performed. The 1,500 msg/s target and zero-boundary-timeout demo gate remain incomplete.

## Changed source, tests, and documentation

- `README.md`
- `backend/Dockerfile`
- `backend/requirements.lock` (new)
- `backend/src/vyro_backend/app.py`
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
- `docs/P3_FINAL_MVP_AUDIT.md`
- `docs/status_P3.md`
- `docs/topics.md`
- `pyproject.toml`
- `scripts/demo_config.json` (new)
- `scripts/load_test_mqtt.py` (new)
- `scripts/run_m1_live.py`
- `scripts/smoke_mvp.py`
- `scripts/start_mvp.ps1`
- `sim/tests/test_load_test_mqtt.py` (new)
- `sim/tests/test_m1_live_harness.py`
