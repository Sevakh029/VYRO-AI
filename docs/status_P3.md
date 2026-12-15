# P3 Status

**Updated:** 2026-12-15
**Branch:** `fix/p3-final-mvp-remediation`
**Audited HEAD:** `009019b26f5724c6bb04a8fbd96d7d55831e4982`
**Working tree:** P3 source, tests, and documentation remain uncommitted.

## Overall

**PARTIAL — 37 VERIFIED, 7 PARTIAL, 4 BLOCKED, 0 DEFERRED across 48 explicit P3 task IDs.**

Normal traffic remains the mandatory MVP scenario. High/heavy traffic is deferred by
[`MVP_SCOPE_DECISION.md`](MVP_SCOPE_DECISION.md) and is not an MVP blocker.

## Verified live acceptance

- **M1:** Official 300-second Docker/MQTT/SUMO run completed. Nine signals were
  covered; 2,385 healthy commands were acknowledged (2,367 applied, 18 rejected
  by configured phase validation), with zero healthy-interval timeouts or publish
  failures. Broker interruption produced fallback for all nine signals. Nine
  timeouts and 36 publish failures were during the intentional outage.
- **Three consecutive canonical demos:** `scripts/start_mvp.ps1 -WaitForCompletion`
  completed normal/VYRO, seed 102, 600-second simulations three times. All three
  passed strict all-signal MQTT and WebSocket smoke, reached simulation second 600,
  drained pending commands to zero, and had no end-boundary timeouts or added
  fallback activity. Across the demos, 17,811 commands reconciled to matching
  command/signal/phase ACKs: 17,611 applied, 200 safety-rejected, zero unmatched,
  zero timeouts. Per-signal results are in
  `sim/output/p3-round3-canonical-demos/command-ack-final.json`.
- **Tests and checks:** Python 351 passed, 1 opt-in live test skipped by default;
  backend 178 passed. The opt-in SUMO/MQTT case was also run separately and passed.
  Ruff, PowerShell syntax, Docker Compose validation, dashboard lint/build, and all
  81 dashboard tests passed.
- **Recovery:** Broker fallback/restoration, bridge restart, backend restart,
  WebSocket reconnect, and post-load recovery evidence is retained under
  `sim/output/p3-round2-recovery/`, `sim/output/p3-round3-m1-live-20261215/`, and
  the canonical demo directories.

## Remaining gaps

- **D07.08:** The 512-in-flight baseline achieved 856.8 backend accepted msg/s.
  A 1,024-in-flight test accepted and persisted all 89,978 messages but reached
  only 1,485.25 accepted msg/s during the 60-second window. At a 1,550/s offer,
  backend CPU peaked at 155.39%, ingress fell to 568.15/s, and 56,226 broker
  deliveries were unaccounted for at the drain deadline. The load target remains
  incomplete. Evidence: `sim/output/p3-round3-load/inflight1024-summary.json`,
  `inflight1024-headroom-summary.json`, and their raw JSONL samples.
- **D08.07:** Advisory delivery works, but the shared contract specifies no
  freshness TTL; a valid 48-hour-old advisory is still accepted. Do not invent a
  TTL without schema-owner agreement.
- **D08.08:** Blocked on P2's agreed congestion-alert transport contract. Heavy
  traffic itself is deferred and is not the reason for this blocker.
- **D10.09:** Sanitized backup archives and checksums are prepared, but a second
  independent physical drive is unavailable.
- **D11.05:** Clean Docker rebuild, local quickstart, and tests passed; a clean
  machine installation was not evidenced.
- **D11.06:** P3-owned defects were remediated; cross-team/release dependencies
  remain.
- **D14.03:** One-command startup, 600-second simulation, and strict smoke passed;
  P4 backup-video readiness is not evidenced.
- **D09.13, D11.07, D14.05:** Shared feature-freeze, release-tag, and final demo
  approval remain external gates. No tag or release was created.

## Evidence and GitHub

The official M1 evidence is in `sim/output/p3-round3-m1-live-20261215/`.
Canonical demo logs are under `sim/output/mvp-startup/20261215-105335/`,
`20261215-110733/`, and `20261215-111917/`. The command/ACK reconciliation and
checksums are under `sim/output/p3-round3-canonical-demos/`.

The full acceptance matrix, detailed load accounting, run table, and external
dependencies are in [`P3_FINAL_MVP_AUDIT.md`](P3_FINAL_MVP_AUDIT.md). Historical
151-versus-165 test counts cannot be reproduced because their exact source
snapshots and collection logs were not retained; current discovery has 178 backend
tests, with no valid test removals in the current diff.

Remote GitHub Actions has not tested this uncommitted worktree. No commit, push,
merge, or release tag was created. The branch is suitable for preparing a review
once the remaining P3 load target and external acceptance gates are acknowledged;
it is not ready for final release acceptance.
