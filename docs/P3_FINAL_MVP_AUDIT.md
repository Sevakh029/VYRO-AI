# Person 3 Final MVP Audit

**Audit date:** 2026-12-15
**Branch:** `fix/p3-final-mvp-remediation`
**Audited HEAD:** `d68851bbb7bc8e37a66334f8d782cd8a1e838f5d`
**Merge in progress:** `origin/main` at `923faba88991f18bd2a9a9b67bf0403078b1aa78`
**Working tree:** merge resolution is uncommitted; no commit, push, or tag was made.

## Overall status

**PARTIAL.** The 300-second M1 control-loop and broker-fallback run, strict live smoke, and independent recovery checks have evidence. Three earlier normal-demand demonstrations used the superseded seed-100 configuration and each recorded nine simulator-end timeouts; they do not establish acceptance for the approved seed-102 configuration. The 1,500 msg/s backend-processing target and external release/backup-video/alert-contract gates remain open.

### Task-count reconciliation

The prior report gave aggregate counts of **31 VERIFIED, 10 PARTIAL, 4 BLOCKED, and 1 DEFERRED** across 46 rows. Re-reading the supplied plan shows 48 explicit P3 task IDs; that earlier matrix omitted D14.03 and D14.05. Its per-task initial classifications were not preserved consistently, so this report does not invent an initial status for each row. The original aggregate is retained above and the final classification below is per task.

| Final status | Count |
|---|---:|
| VERIFIED | 34 |
| PARTIAL | 10 |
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
| D09.07 | PARTIAL | Startup now uses the canonical seed-102 config and generated routes; full live startup acceptance has not been rerun after merge resolution. |
| D09.08 | VERIFIED | Full smoke requires fresh telemetry, decisions, and correctly matched applied ACKs on MQTT and WebSocket for all nine signals. |
| D09.09 | VERIFIED | Docker base images are digest-pinned and backend dependencies locked; clean rebuild passed. |
| D09.13 | BLOCKED | Feature-freeze acceptance awaits shared P1/P2/P4 evidence and approval. |
| D10.07 | PARTIAL | Shutdown behavior was hardened; nine commands still time out at the exact simulation-end boundary in each full run. |
| D10.08 | VERIFIED | All nine fallback signals observed about 3.82 wall-clock seconds after broker interruption. |
| D10.09 | PARTIAL | Sanitized source/evidence and Docker-image backups are prepared and checksummed; only one physical drive is available. |
| D10.13 | PARTIAL | Three historical normal/seed-100 runs passed 9/9 smoke coverage but do not use the approved seed-102 config and each had nine boundary timeouts. |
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
| Medium | The orchestrator continued publishing near simulator shutdown, producing nine final-boundary timeout statuses in each earlier seed-100 run. | `scripts/start_mvp.ps1 -WaitForCompletion` now stops the orchestrator ten simulation seconds before the end and verifies pending-command drain and unchanged fallback count. This revised shutdown path still needs a complete live demo run. |
| Medium | PowerShell `Start-Process` with redirected streams exposed no `ExitCode` on the returned process object. The first supervised attempt therefore returned a false failure despite reaching simulation end. | The workflow now emits an explicit diagnostic and requires the terminal `end_reached` tick at the configured simulation time before reporting completion. The failed attempt is retained at `sim/output/mvp-startup/20261215-023746/`; it is excluded from the three successful runs. |
| High acceptance gap | At 1,500 requested publications/s, the bounded publisher refused 50,014 submissions; the actual accepted rate was 583.35/s. Backend CPU peaked at 93.06%. | Validation, bounded queues, persistence, and safety behavior were not weakened. No speculative timeout/queue increase was made. The CPU hotspot is not yet isolated; D07.08 remains PARTIAL. |
| Medium / policy gap | A 48-hour-old advisory with a valid schema was accepted and broadcast. | No stale-advisory TTL is defined by the shared contract. No TTL was invented; D08.07 remains PARTIAL pending an agreed policy. |
| Blocked dependency | The P2 congestion detector has no agreed event schema/topic for the backend/dashboard boundary. | No guessed transport contract was added; D08.08 remains BLOCKED on P2. |

### Backend test-count discrepancy

The earlier 151- and 165-pass reports were stale snapshots from different test collections, not evidence that tests were removed. The prior remediation checkout collected 167 backend tests; the merge-resolution regression tests add two more, so current backend discovery reports **169 passed**. No valid tests were removed or overwritten. Current results are `python -m pytest -q`: **339 passed, 1 skipped**, and `python -m pytest backend/tests -q`: **169 passed**. The opt-in live test was run separately with its documented opt-in and passed.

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

## Three historical full demo runs

All three runs used the superseded `scripts/demo_config.json` (normal scenario, seed 100, VYRO policy, 600 simulation seconds), returned success from `scripts/start_mvp.ps1 -WaitForCompletion`, and passed strict startup smoke with nine configured signals represented on MQTT and WebSocket. They are retained as historical engineering evidence only; they do not satisfy the canonical seed-102 demo requirement. Full per-run smoke output is in each `smoke.log`; command/status reconciliation is in each `command-ack-final.json`.

| Run ID | Startup duration | Simulation | Published | Applied | Rejected | Timeout | Signal coverage |
|---|---:|---:|---:|---:|---:|---:|---:|
| `20261215-024545` | 57.213 s | 600 s | 756 | 734 | 13 | 9 | 9/9 applied |
| `20261215-025112` | 44.755 s | 600 s | 819 | 801 | 9 | 9 | 9/9 applied |
| `20261215-025500` | 51.473 s | 600 s | 783 | 739 | 35 | 9 | 9/9 applied |

The nine timeouts in each run are commands left pending at the final simulation boundary; they are not counted as applied. Compose was stopped after each run's SQLite reconciliation. The earlier failed supervised attempt `20261215-023746` is not counted in the sequence.

## Merge-resolution changes

`sim/demo_mvp.json` is the sole active demo configuration: normal/VYRO, seed 102, and 600 seconds. `sim/generate_demo_routes.py` now generates the configured route using the shared SUMO command builder, and `scripts/run_m1_live.py` invokes it rather than relying on ignored seed-specific files from a developer checkout. The CI live job no longer generates unrelated seed-100 routes. The P3 startup preflight, Compose/dashboard health checks, strict smoke, evidence logging, and process cleanup are retained alongside upstream's configured signal file, realtime pacing, tripinfo output, and selected seed.

The full-demo shutdown now stops the orchestrator before SUMO's end and checks pending commands, cumulative fallback count, and orchestrator state through the additive `/metrics/command-status` endpoint. This is source-level remediation only until a complete live run verifies it. The clean-checkout route-generation tests do not substitute for M1 or demo acceptance.

`docs/MVP_SCOPE_DECISION.md` remains authoritative: normal traffic is mandatory; heavy demand and its experiment matrix are post-MVP deferred. No congestion-alert topic was invented because P2 still has not provided an agreed transport contract. The advisory contract requires UTC timestamps but defines no maximum age; stale valid advisories remain accepted by the backend.

## Verification results

| Command/check | Result |
|---|---|
| `python -m pytest -q` | 339 passed, 1 skipped |
| `python -m pytest backend/tests -q` | 169 passed |
| Opt-in live MQTT/SUMO pytest | 1 passed in 2.61 s with `VYRO_RUN_MQTT_E2E=1`, Compose Mosquitto, and SUMO; temporary broker container/network were removed |
| `python -m ruff check .` | Passed |
| Dashboard `npm ci` | Passed from merged lockfile |
| Dashboard lint | Passed |
| Dashboard tests | 23 files, 81 tests passed using `npm.cmd --prefix dashboard test -- --maxWorkers=2` |
| Dashboard production build | Passed |
| Dependency audit note | `npm ci` reports one low-severity npm advisory; no unrelated dependency change was made. |
| `docker compose config --quiet` | Passed |
| PowerShell parser validation | `scripts/start_mvp.ps1` parsed without syntax errors |
| Clean Docker image rebuild / full Compose startup | Not rerun after merge resolution |
| Full live smoke / full 600-second demo | Not rerun after merge resolution; prior seed-100 runs are historical only |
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

Known limits: the network has one valid green phase per signal; no alternate phases were fabricated. Heavy-demand remains deferred. No clean-machine install or backup-video review was performed. The 1,500 msg/s target and zero-boundary-timeout demo gate remain incomplete.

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
