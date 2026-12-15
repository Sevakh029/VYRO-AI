# P3 Status

**Updated:** 2026-12-15 (Round 4)
**Branch:** `fix/p3-final-mvp-remediation`
**Baseline HEAD:** `5cc44b007cb7478d273fd239a880df286619e131`
**Working tree:** Round 4 changes are uncommitted; no commit, push, or tag was made.

## Overall

**PARTIAL — 38 VERIFIED, 6 PARTIAL, 4 BLOCKED, 0 DEFERRED across 48 explicit P3 tasks.**

Normal traffic remains the mandatory MVP scenario. High/heavy traffic is deferred by
[`MVP_SCOPE_DECISION.md`](MVP_SCOPE_DECISION.md) and is not an MVP blocker.

## Round 4 verified evidence

- **D07.08 throughput:** Three independent 60-second MQTT runs offered 1,550 msg/s
  and reached 1,528.450, 1,528.683, and 1,532.600 backend-accepted msg/s. All
  publisher PUBACKs were broker-delivered and persisted; Mosquitto drop-counter
  deltas and SQLite write failures were zero. Bounded writer queues drained in
  4.078–4.172 seconds, containers did not restart, and all 10/10 post-load
  recovery canaries persisted.
- **Official M1:** The Round 4 run reached 300 simulation seconds in 333.078
  wall-clock seconds. During healthy operation all 2,331 commands were
  acknowledged (2,304 applied, 27 safety-rejected), with zero timeouts or publish
  failures. The intentional broker outage at second 240 triggered fallback for
  all nine signals; its nine timeouts and 36 publish failures are outage events,
  not healthy-operation or simulator-end failures. Shutdown had zero in-flight
  commands; broker restoration and backend health succeeded.
- **Canonical normal demo:** Run `20261215-124600` completed a full 600-second
  normal/VYRO/seed-102 simulation. Strict smoke observed all nine signals and
  the same applied command/ACK IDs on MQTT and WebSocket. The orchestrator
  stopped at second 590, drained pending commands to zero, reached second 600,
  recorded no new timeout, and had no increase in fallback count. Per-signal
  SQLite reconciliation found 5,787/5,787 matching ACKs: 5,726 applied, 61
  correctly rejected by phase validation, zero field mismatches, and zero
  pending commands.
- **Combined control/transport measurements:** The canonical demo sampled
  40,826 valid accepted MQTT events over 670.371 seconds (61.001/s), 5,726
  applied-command latency samples (596.654 ms mean), 69,828 persisted writes,
  max sampled SQLite queue depth 33, zero write failures, backend CPU max
  34.71%, and memory max 111.2 MiB. Separately, M1 covered the controller and
  fallback path under broker interruption.
- **Route evidence:** Normal seed 102 requested and generated 300 valid routes.
  SUMO reported 69 warnings in each of three overlapping categories (unreachable
  mandatory edge, no connection between edges, no valid route). These aggregate
  counters do not reveal unique trip IDs; the final validated route file has 300
  entries and no invalid routes. The latest 600-second demo completed 256 trips,
  with 44 vehicles active at the end. P1 must assess whether rejected candidate
  routes affect network representativeness.
- **Regression fixes:** Delayed ACKs with mismatched signal/phase/hold fields are
  not accepted as applied. Smoke acceptance intersects matching command IDs and
  ACK identities across MQTT and WebSocket. Telemetry SQLite enqueue avoids an
  unnecessary per-message completion future without removing bounded backpressure
  or persistence. SUMO intermediate trip output is now route-adjacent instead of
  modifying a repository-root file.

## Verification

- `python -m pytest -q`: **362 passed, 1 skipped**, exit 0.
- `python -m pytest backend/tests -q`: **187 passed**, exit 0.
- Opt-in live SUMO/MQTT test: **1 passed**, exit 0.
- `ruff check .`: passed, exit 0.
- Dashboard: **81 tests passed**, lint and production build passed.
- Docker Compose validation passed; modified backend image rebuilt and is healthy.
- PowerShell startup-script parser validation passed.
- One full 600-second canonical startup/smoke run and the official 300-second
  M1 run passed.
- `git diff --check` passes and `git ls-files -u` is empty.

Latest GitHub Actions run 100 (`49493432094`) passed all four jobs on the baseline
commit above. The live CI job ran 60 simulation seconds and did not test the
uncommitted Round 4 working tree.

## Remaining gaps and owners

- **D08.07 advisory freshness:** No maximum age or clock-skew policy is approved.
  P2/schema owner must define it before backend rejection behavior and tests can
  be finalized. A 48-hour-old valid advisory was previously accepted.
- **D08.08 congestion alerts:** Blocked until P2 defines the transport topic and
  payload; P4/dashboard owner should confirm consumption/rendering after that.
  No guessed schema or topic was added.
- **D10.09 physical backup:** A second physically independent drive and
  verification of the copied archive are required. C: and D: have free space,
  but physical-disk separation was not established.
- **D11.05 clean installation:** A clean machine/VM and owner-provided access are
  needed to produce independent installation evidence.
- **D14.03 backup video:** P4 must provide the final backup video.
- **D09.13, D11.07, D14.05:** Team/release owner and P1/P2/P4 must provide shared
  feature-freeze, release-tag, and final demonstration approvals. No release tag
  was created.
- **P1 route review:** Confirm the cause/impact of the aggregated route warnings
  on the Yerevan network and whether the validated sample is representative.

No model training was required or started. Hardware observed: Intel Core 5 210H
(8 cores/12 logical processors), 16 GiB RAM, 12 Docker CPUs and 7.6 GiB Docker
memory, Intel integrated graphics, no NVIDIA GPU. Heavy demand remains deferred.

## Evidence

The complete 48-task matrix, detailed measurements, experiment failures, file
change list, checksums, and external dependencies are in
[`P3_FINAL_MVP_AUDIT.md`](P3_FINAL_MVP_AUDIT.md) and the Round 4 handover.

- Round 4 raw results: `sim/output/p3-round4/`
- Round 4 M1 logs: `sim/output/p3-round4/m1-300s-live/`
- Round 4 canonical run: `sim/output/mvp-startup/20261215-124600/`
- Previous three canonical runs: `sim/output/mvp-startup/20261215-105335/`,
  `20261215-110733/`, and `20261215-111917/`
- Previous per-signal reconciliation: `sim/output/p3-round3-canonical-demos/`

The prior `P3_ROUND3_HANDOVER.md` and `P3_ROUND3_EVIDENCE.zip` remain preserved.
The branch is not ready for final release acceptance while the blockers above
remain.
