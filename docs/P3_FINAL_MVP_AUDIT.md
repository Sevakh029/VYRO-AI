# Person 3 Final MVP Audit

**Audit date:** 2026-12-15
**Branch:** `fix/p3-final-mvp-remediation`
**Tested HEAD:** `5cc44b007cb7478d273fd239a880df286619e131`
**Working tree:** Round 4 changes are uncommitted; no commit, push, or tag was made.

## Overall status

**PARTIAL.** Round 4 verified the 1,500 accepted msg/s requirement in three sustained runs and repeated both the 300-second M1 and a full 600-second canonical normal-demand demo. P3 remains short of final acceptance because shared contracts, physical backup, clean-machine installation, backup-video, and release approvals remain open.

### Task-count reconciliation

The prior report gave aggregate counts of **31 VERIFIED, 10 PARTIAL, 4 BLOCKED, and 1 DEFERRED** across 46 rows. Re-reading the supplied plan shows 48 explicit P3 task IDs; that earlier matrix omitted D14.03 and D14.05. Its per-task initial classifications were not preserved consistently, so this report does not invent an initial status for each row. The original aggregate is retained above and the final classification below is per task.

| Final status | Count |
|---|---:|
| VERIFIED | 38 |
| PARTIAL | 6 |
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
| D07.08 | VERIFIED | Three independent 60-second runs offered 1,550 msg/s and measured 1,528.45–1,532.60 backend-accepted msg/s. All publisher PUBACKs were broker-delivered and persisted; broker-drop deltas and write failures were zero, queues drained, and post-load recovery passed. |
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
| High acceptance gap | Earlier load runs either measured below 1,500 accepted msg/s or had broker/backend messages unaccounted for at the drain deadline. | The harness now reconciles publisher submissions/PUBACKs, Mosquitto drop counters, backend accepted/rejected counts, SQLite persistence, queue drain, service restarts, and a recovery canary. The fast-path persistence change retained the bounded queue and validation. Three Round 4 runs passed D07.08. |
| Medium | The orchestrator continued publishing near simulator shutdown, producing nine final-boundary timeout statuses in each earlier seed-100 run. | `scripts/start_mvp.ps1 -WaitForCompletion` now stops the orchestrator ten simulation seconds before the end and verifies pending-command drain and unchanged fallback count. Three canonical full runs verified zero end-boundary timeouts. |
| Medium | PowerShell `Start-Process` with redirected streams exposed no `ExitCode` on the returned process object. The first supervised attempt therefore returned a false failure despite reaching simulation end. | The workflow now emits an explicit diagnostic and requires the terminal `end_reached` tick at the configured simulation time before reporting completion. The failed attempt is retained at `sim/output/mvp-startup/20261215-023746/`; it is excluded from the three successful runs. |
| High acceptance gap | At 1,500 requested publications/s with 512 in-flight, the publisher refused 33,679 of 89,978 submissions and backend ingress reached 856.8/s. Raising the test publisher's bounded in-flight window to 1,024 allowed all 89,978 to arrive and persist but reached only 1,485.25 accepted msg/s during the window. At 1,550 offered msg/s, backend ingress fell to 568.15/s and 56,226 broker-delivered messages were not accounted for by the 180-second drain deadline; backend CPU peaked at 155.39%. | No validation, logging, or safety behavior was disabled, and the 5,000-message publisher queue was not increased. The 1,024 in-flight cap is retained as a justified test-harness setting. The live bottleneck is backend full-path CPU/ingestion under sustained load; SQLite drained with zero write failures, but the exact CPU-heavy function remains unisolated. D07.08 remains PARTIAL. |
| Medium / policy gap | A 48-hour-old advisory with a valid schema was accepted and broadcast. | No stale-advisory TTL is defined by the shared contract. No TTL was invented; D08.07 remains PARTIAL pending an agreed policy. |
| Blocked dependency | The P2 congestion detector has no agreed event schema/topic for the backend/dashboard boundary. | No guessed transport contract was added; D08.08 remains BLOCKED on P2. |

### Backend test-count discrepancy

The historical 151- and 165-pass reports cannot be reproduced from their original environments because their exact source snapshots and collection logs were not retained. Round 4 discovery reports **187 backend tests**; `python -m pytest backend/tests -q` passes all 187, and `python -m pytest -q` reports **362 passed, 1 skipped**. The default skip is the opt-in live SUMO/MQTT test; it was separately run with `VYRO_RUN_MQTT_E2E=1` and passed.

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

These are historical Round 3 failures; see the Round 4 evidence below for the completed acceptance. The publisher queue remains bounded at 5,000 and the in-flight window remains 1,024. No acceptance threshold, backend validation, SQLite logging, or safety behavior was weakened.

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
| `python -m pytest -q` | 362 passed, 1 skipped; exit 0 |
| `python -m pytest backend/tests -q` | 187 passed; exit 0 |
| Opt-in live MQTT/SUMO pytest | 1 passed in 1.73 s with installed SUMO, Compose Mosquitto on port 1884, and `VYRO_RUN_MQTT_E2E=1`; exit 0 |
| `ruff check .` | Passed; exit 0 |
| Dashboard tests | 23 files, 81 tests passed using `npm.cmd --prefix dashboard test -- --maxWorkers=2`; exit 0 |
| Dashboard lint / production build | Passed; exit 0 |
| `docker compose config --quiet` | Passed; exit 0 |
| Backend image rebuild | `docker compose up -d --build --no-deps backend`; exit 0, healthy image `sha256:d42ec0c3518ce2aa55f5e4d1d5e0d1d4b6aa8c207a8cac603303602b56420270` |
| PowerShell parser validation | `scripts/start_mvp.ps1` parsed without syntax errors; exit 0 |
| Canonical startup | One Round 4 600-second normal/seed-102/VYRO demo passed, in addition to the three Round 3 runs |
| `git diff --check` / conflict check | Passed; `git ls-files -u` is empty. |

Latest GitHub Actions run 100 (`49493432094`) passed all four jobs on commit `5cc44b007cb7478d273fd239a880df286619e131`. Its live-M1 job ran 60 simulation seconds; it does **not** validate the Round 4 uncommitted worktree.

## Backup, release readiness, and external dependencies

Sanitized source/evidence and Docker-image archives with SHA-256 checksums are prepared under `sim/output/p3-round2-backups/`: `vyro-p3-worktree-and-evidence-20261215.zip` and `vyro-docker-images-20261215.tar`. Their checksums and entry/image manifests are in `SHA256SUMS.txt` and `BACKUP_MANIFEST.json`; ZIP CRC and Docker tar readability checks passed. Only one physical disk was detected, so the required two-independent-drive backup is **not** verified and D10.09 remains PARTIAL. The backup does not contain `.env`, credentials, generated databases, or `node_modules`.

Release publication is not authorized and no tag was created. The branch is not ready for a final release tag. Outstanding shared dependencies:

- **P2:** define the congestion-alert transport contract; confirm final result rows and archived `results/mvp/`.
- **P1:** provide/approve official experiment artifacts and any required SUMO/network sign-off.
- **P4:** provide backup video and final dashboard/demo evidence.
- **Team/release owner:** approve feature freeze and release candidate.
- **Operations:** copy and verify the backup on a second independent physical drive; clean-machine installation evidence is also absent.

Known limits: the network has one valid green phase per signal; no alternate phases were fabricated. Heavy-demand remains deferred. No clean-machine install or backup-video review was performed. The 1,500 accepted msg/s target passed three controlled 60-second runs; higher maximum capacity was not measured.

## Current worktree and evidence manifest

The three canonical run directories are `sim/output/mvp-startup/20261215-105335/`, `20261215-110733/`, and `20261215-111917/`. Their logs, smoke results, and JSON run metadata are raw artifacts. The independently reconciled command/ACK results are in `sim/output/p3-round3-canonical-demos/command-ack-final.json`; a checksum manifest is recorded beside it. All output paths are ignored by Git.

The Round 4 source diff is limited to the files listed below. The earlier tracked `trips.trips.xml` artifact was restored to the exact HEAD blob after the first route-generation invocation; the updated generator now explicitly writes its trip output beside the generated route. No unresolved Git index entries remain.

## Round 4 acceptance evidence

### D07.08 sustained backend throughput

The Round 3 1,485.25 msg/s run remained below the 1,500 threshold. A later old-image 1,550 msg/s baseline also recorded a Mosquitto dropped-counter delta of 519; SQLite drained and persisted all messages delivered to the backend. The older 568.15 msg/s / 56,226 unaccounted-at-deadline run remains a failed historical result; it is not counted as acceptance.

The source-level profile identified per-telemetry `Future` and completion-callback allocation on the fire-and-forget logging path. Telemetry now enters the same bounded SQLite writer queue without creating a completion future; command/ACK writes that need completion tracking retain futures, and enqueue/write failures remain explicitly counted and logged. A local cProfile run increased callback-path throughput from the previous 5,000/0.376 s (~13.3k/s) to 5,000/0.23064 s (~21.68k/s). This is a microprofile, not the contractual benchmark.

| Independent run | Offered | Backend accepted during 60 s | Accepted/s | Broker delivered / persisted | Rate-limited rejects by drain | Broker drops | Drain after window | Queue peak / final | Recovery |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 (`load-a1124d15f1e74694bdd65b58a2f38594`) | 1,550/s | 91,721 | 1,528.683 | 92,976 / 92,976 | 1,255 | 0 | 4.172 s | 309 / 0 | 10/10 canary |
| 2 (`load-b5511a21dd8e4e77b69e497262f2c3a2`) | 1,550/s | 91,707 | 1,528.450 | 92,976 / 92,976 | 1,137 | 0 | 4.078 s | 445 / 0 | 10/10 canary |
| 3 (`load-66593b974b1f45f182207a0cd1631d48`) | 1,550/s | 91,956 | 1,532.600 | 92,977 / 92,977 | 1,021 | 0 | 4.110 s | 445 / 0 | 10/10 canary |

All publisher submissions received PUBACKs; broker delivery, backend receipt, and SQLite persistence reconcile exactly after each drain. All rejections are explicitly attributed to the configured rate limiter and persisted. In run 2, 250 messages arrived after the 60-second measurement window (132 accepted and 118 rate-limited); they were still accounted for and persisted by drain. There were no broker drops, unexplained gaps, SQLite failures, or service restarts. Sampled backend memory peaked at 172.7 MiB and sampled CPU at 32.96% across these runs. The benchmark kept the existing bounded 5,000-message publisher queue and 1,024 in-flight cap; it did not alter the 1,500 accepted msg/s threshold.

Raw summaries, JSONL samples, console output, and the callback profile are in `sim/output/p3-round4/`.

### Official M1 and active-control combined load

Round 4 M1 evidence is in `sim/output/p3-round4/m1-300s-live/`. It reached 300 simulation seconds in 333.078 wall-clock seconds and intentionally interrupted the broker at simulation second 240. All nine signals entered fallback. In the healthy interval, 2,331/2,331 commands were acknowledged (2,304 applied, 27 safety-rejected; zero timeouts or publish failures). Across the whole run, 2,340 commands were published, 2,331 acknowledged, 36 publish-failed, and 9 timed out during the intentional broker outage. These nine outage timeouts were not counted as applied. The simulator-end boundary had zero in-flight commands; fallback count did not increase at shutdown; broker restoration and backend health succeeded with no service restart. SQLite persistence recorded 16,470 samples, max queue depth 88, max queue wait 93.412 ms, and max write 91.866 ms.

The separate active-control integration was the full 600-second canonical run `20261215-124600`, with monitor samples in `sim/output/p3-round4/canonical-demo-monitor.jsonl` and the derived summary in `canonical-demo-summary.json`. It carried 300 normal-demand routes; 256 trips completed and 44 vehicles remained active at the configured end. Over the 670.371-second observation window, 40,826 valid MQTT messages were accepted at 61.001 messages/s. The only 67 rejections were Compose health-check messages on the healthcheck topic; the other 40,826 records were accepted. This included 23,292 vehicle states, 5,364 intersection states, 5,787 commands, 5,787 ACKs, and 596 metrics snapshots. Applied-command latency had 5,726 samples (mean 596.654 ms). SQLite recorded 69,828 writes, max sampled queue depth 33, zero write failures, and final queue depth zero; backend CPU peaked at 34.71% and memory at 111.2 MiB.

### Cross-transport smoke and command reconciliation

The full canonical run reached simulation second 600, stopped the orchestrator at second 590, drained pending commands to zero, recorded no additional timeout, and had no increase in fallback count (9 before and after; the nine were from the prior intentional M1 outage). SQLite reconciliation for the run found 5,787/5,787 published commands with matching ACK fields: 5,726 applied, 61 safely rejected by phase validation, zero ACK field mismatches, and zero commands pending at end.

The strict live smoke observed fresh telemetry and decisions and matched the same command ID plus signal, phase, hold duration, and applied ACK through MQTT and WebSocket for all 9/9 signals. The post-fix smoke recheck's MQTT, WebSocket, and cross-transport ID maps are identical. Its raw output is `sim/output/p3-round4/canonical-demo-smoke-recheck.log`; per-signal command/ACK counts are in `canonical-command-reconciliation.json`. Unit tests reject mismatched IDs, signal IDs, phases, hold durations, stale/retained/malformed messages, and incomplete signal coverage.

### Route warnings and scope

Seed 102, normal demand, requested duration 600 s, and period 2 s produce 300 final valid route entries. SUMO's aggregated output reports 69 warnings for each of three overlapping categories: mandatory edge not reachable, no connection between edges, and no valid route. The aggregates do not expose unique trip IDs, so the exact unique failed-candidate count cannot be reconstructed by summing them. Validation/resampling still produced 300 final routes; the generated route file has zero invalid entries. In the canonical run, 256 of 300 trips completed and 44 remained active at the end. Route legality and total demand are preserved, but P1 must assess whether rejected origin/destination candidates affect network representativeness or experiment validity.

Route generation previously wrote SUMO's intermediate trip file to the repository root. `sim/sumo_tools.py` now passes an explicit route-adjacent `--output-trip-file`; the test verifies the path, the seed-102 route reproduces 300 valid routes, and the tracked root `trips.trips.xml` hash matches HEAD. No network, seed, demand rate, or heavy-traffic behavior was changed. Normal traffic remains mandatory; heavy demand remains deferred by `MVP_SCOPE_DECISION.md`.

### Remaining requirements and external owners

- **P2/schema owner:** agree the advisory maximum age/clock-skew and stale-message behavior; define the congestion-alert topic and payload before backend transport is implemented.
- **P4/dashboard owner:** confirm rendering/consumption of the agreed alert contract and provide the requested final backup-video artifact.
- **P1/SUMO network owner:** review the 69 aggregated route-warning counts and determine whether network connectivity or route-sample validity needs a change.
- **Team/release owner:** provide feature-freeze, release-tag, and shared final-demo approvals; no tag was created.
- **Operations/IT:** provide a second physically independent backup drive and a clean machine/VM for installation evidence. C: and D: have space, but physical-disk separation was not verified.

No model training was needed or started. Hardware observed: Intel Core 5 210H (8 cores/12 logical processors), 16 GiB RAM, 12 Docker CPUs and 7.6 GiB Docker memory, Intel integrated graphics and no NVIDIA GPU. Available disk space was approximately 92.5 GiB on C: and 738.8 GiB on D:; the two volumes may share one physical disk.

### GitHub CI and worktree identity

GitHub Actions run `49493432094` (run 100) succeeded on baseline commit `5cc44b007cb7478d273fd239a880df286619e131`; dashboard, Python 3.11, Python 3.12, and live-M1 jobs passed. The live-M1 CI job ran 60 simulated seconds, not the full 300-second local experiment. This CI result does not test the current uncommitted Round 4 changes.

Current branch is `fix/p3-final-mvp-remediation`; HEAD remains `5cc44b007cb7478d273fd239a880df286619e131`. Round 4 files remain uncommitted. The prior `P3_ROUND3_HANDOVER.md` and `P3_ROUND3_EVIDENCE.zip` are preserved and unchanged.

### Round 4 modified source and documentation

| File | Reason |
|---|---|
| `backend/src/vyro_backend/command_bus.py` | Validate delayed ACK signal, phase, and hold fields against the timed-out command; preserve expected fields in timeout status. |
| `backend/src/vyro_backend/message_handler.py` | Use the bounded fire-and-forget SQLite message enqueue path. |
| `backend/src/vyro_backend/sqlite_logger.py` | Avoid unnecessary per-message futures for telemetry while retaining bounded backpressure, persistence, and explicit error reporting. |
| `backend/tests/test_command_bus.py` | Cover delayed valid/mismatched, duplicate, and unknown ACK cases. |
| `backend/tests/test_smoke_mvp.py` | Cover cross-transport command-ID/field mismatches and consistent shared-ID output. |
| `backend/tests/test_sqlite_logger.py` | Verify asynchronous persistence, queue drain, and failure reporting. |
| `scripts/load_test_mqtt.py` | Track broker drops, complete message attribution, drain, health/restarts, and recovery without changing acceptance thresholds. |
| `scripts/smoke_mvp.py` | Require the same fully matching applied command/ACK across MQTT and WebSocket and report that shared ID consistently. |
| `sim/tests/test_load_test_mqtt.py` | Regress load accounting and service-state checks. |
| `sim/sumo_tools.py` | Keep SUMO intermediate trip output adjacent to the generated route. |
| `sim/tests/test_sumo_tools.py` | Assert the explicit route-adjacent trip output path. |
| `docs/P3_FINAL_MVP_AUDIT.md`, `docs/status_P3.md` | Update the acceptance matrix, evidence, and remaining blockers. |
