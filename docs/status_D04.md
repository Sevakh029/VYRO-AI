# December 4 D04 Status

Audit cut: 2026-12-01. Source of requirements: the user-supplied
`VYRO_MVP_Plan_to_14th_December.docx`, section “4th December”. The source DOCX
is outside this repository; task requirements below are summarized from it.
See [handover_D03_D04.md](./handover_D03_D04.md) for the combined task audit,
run metrics, live per-signal counts, Docker failure, and evidence bundle.

## Verification commands

- `pytest -q` — **254 passed, 1 skipped**; skipped test:
  `sim/tests/test_sumo_mqtt_control_e2e.py`, gated on
  `VYRO_RUN_MQTT_E2E=1`.
- The opt-in single-signal test was separately run with a local broker:
  `VYRO_RUN_MQTT_E2E=1 pytest sim\tests\test_sumo_mqtt_control_e2e.py -q` —
  **1 passed**.
- `python -m ruff check .` — passed.
- `python -m pyright sim\headless_runner.py sim\build_comparison_csv.py sim\tripinfo_to_metrics.py`
  — passed. Repository-wide pyright is not clean due to existing errors in
  unrelated backend/controller/bridge/test files.
- From `dashboard/`: `npm run lint`, `npm test`, and `npm run build`
  — passed; 38 frontend tests passed.
- `docker compose config --quiet` — passed.
- `docker compose up -d --build` and `docker info --format '{{.ServerVersion}}'`
  — failed because Docker Desktop's Linux engine returned HTTP 500. No Compose
  services were verified running.

The full suite covers the test files listed per task below; those files were
not all invoked as separate pytest commands. The actual SUMO experiment files
record their parameters in `run.json`, but the original terminal command
history for the six experiments was not retained. Re-run commands below are
reproducible reconstructions from that metadata, not claimed verbatim shell
history.

## P1

### D04.01 — Fixed-time runs complete; not tuning evidence

- **Plan requirement:** Webster fixed-time baseline, normal scenario, seeds
  100–102, producing `metrics.csv`.
- **Implementation/files:** `sim/generate_fixed_time_plan.py`,
  `sim/experiment_runner.py`, `sim/headless_runner.py`;
  `sim/plans/yerevan_v0_webster.add.xml`.
- **Tests:** `sim/tests/test_generate_fixed_time_plan.py`,
  `sim/tests/test_experiment_runner.py`.
- **Executed:** Full `python -m pytest -q`; genuine fixed SUMO runs preserved in
  `sim/output/d04-experiment/normal_fixed_seed{100,101,102}/`.
- **Re-run command pattern:** `python sim\experiment_runner.py --policy fixed --scenario normal --seed 100 --end 1800 --routes sim\output\d04_webster_seed100\normal_seed100.rou.xml --output sim\output\d04-experiment`.
- **Evidence:** All three run metadata files specify 1,800 seconds, the same
  route set as the corresponding VYRO run, and the Webster additional file.
  Each metrics row has 450 arrived trips. Per the original MVP plan, seeds
  100–102 are MVP tuning/evaluation seeds.
  The latest paired regeneration is preserved under
  `sim/output/r2-experiment-round3/` with corrected runtime dependency
  metadata, completion evidence, and source/input hashes.

### D04.02 — Real metrics repeat verified; automated test is mocked

- **Plan requirement:** Same seed twice yields identical `metrics.csv`.
- **Implementation/files:** `sim/experiment_runner.py`,
  `sim/headless_runner.py`.
- **Tests:** `sim/tests/test_experiment_runner.py::test_repeated_fixed_seed_metrics_are_identical`;
  this test uses a fake runner.
- **Executed:** Full `python -m pytest -q`; separately compared real seed-100
  CSVs in `sim/output/d04_webster_seed100/` and
  `sim/output/d04_webster_seed100_repeat/`.
- **Evidence:** Fixed metrics SHA-256 is
  `eef412ad1b2faa39d984eb1f87299f2233bb539d20d5df5d21bfffcbb68bd121` in both
  runs. VYRO metrics SHA-256 is
  `533e64d38b432e9bac4210d9bca6a7e029441077a19bb4d233259d9adf5be2ef` in both.
  The raw route XML hashes differ because generated comments/config paths
  differ; byte-identical route files were not demonstrated. Metrics were
  byte-identical.

### D04.03 — Partial; defect register created, heavy scenario remains open

- **Plan requirement:** Fix simulation/bridge bugs recorded by D03.13.
- **Implementation/files:** `sim/sumo_mqtt_bridge.py`,
  `sim/run_demand_scenario.py`, `sim/tests/test_sumo_mqtt_bridge.py`.
- **Tests:** `sim/tests/test_sumo_mqtt_bridge.py` (bridge phase validation,
  current-phase hold, timeout fallback); full `python -m pytest -q`.
- **Executed:** Full pytest; final-code 60-second and two 300-second native
  live integrations passed their lifecycle/fallback gates.
- **Evidence:** The D03.13 defect register maps confirmed bridge/controller
  defects to fixes and regression tests. Canonical SUMO phase configuration
  and `hold_s` semantics are shared between live and headless paths. The
  heavy scenario still fails to drain; see
  [status_D03.md](./status_D03.md#d0303--incomplete-heavy-scenario-fails-drain-acceptance).

## P2

### D04.04 — Headless libsumo runner complete and exercised

- **Plan requirement:** Use libsumo and the same controller library, without
  MQTT, integrated with the experiment runner.
- **Implementation/files:** `sim/headless_runner.py`,
  `sim/experiment_runner.py`, `sim/tripinfo_to_metrics.py`.
- **Tests:** `sim/tests/test_experiment_runner.py`,
  `sim/tests/test_tripinfo_to_metrics.py`.
- **Executed:** Full `python -m pytest -q`; six real 1,800-second fixed/VYRO
  runs.
- **Evidence:** VYRO uses `vyro_controller.decide()` and tripinfo-derived
  metrics. `run.json` records run inputs, seed, policy, duration, Git hash,
  worktree state, UTC timestamp, hashes, completion data, and SUMO/libsumo
  1.28.0 runtime version. The canonical phase adapter is shared with the live
  bridge.

### D04.05 — VYRO runs complete; not tuning evidence

- **Plan requirement:** VYRO headless normal runs for seeds 100–102, producing
  `metrics.csv`.
- **Implementation/files:** `sim/headless_runner.py`,
  `sim/experiment_runner.py`.
- **Tests:** `sim/tests/test_experiment_runner.py`,
  `sim/tests/test_tripinfo_to_metrics.py`.
- **Executed:** Full `pytest -q`; real VYRO results preserved in
  `sim/output/r2-experiment-round3/normal_vyro_seed{100,101,102}/`.
- **Re-run command pattern:** Same as D04.01 with `--policy vyro` and seeds
  100, 101, and 102.
- **Evidence:** Each VYRO run ended at 1,800 seconds and recorded 450 arrived
  trips on MVP tuning/evaluation seeds. Only one valid green
  phase is configured for each signal, so results do not demonstrate
  selection between competing green phases or prove a general VYRO benefit.

### D04.06 — Controller remediation tested; network limits adaptive evidence

- **Plan requirement:** Fix controller defects recorded by D03.13.
- **Implementation/files:** `controller/src/vyro_controller/`,
  `controller/tests/test_safety.py`, `controller/tests/test_decide.py`.
- **Tests:** Full `python -m pytest -q`; controller safety, decision, and
  import-boundary tests pass.
- **Executed:** Full Python suite.
- **Evidence:** Phase-specific detector pressure, safety-preserving
  multi-phase sequencing, live/headless configuration parity, and `hold_s`
  behavior have focused regression tests. All nine Yerevan programs still
  have only one green phase, so the real network cannot establish competing
  adaptive selection.

## P3

### D04.07 — Lifecycle persistence verified in native 60- and 300-second runs

- **Plan requirement:** Fix backend defects recorded by D03.13.
- **Implementation/files:** `backend/src/vyro_backend/command_bus.py`,
  `sqlite_logger.py`, `app.py`; tests in `backend/tests/test_command_bus.py`,
  `test_sqlite_logger.py`, and `test_orchestrator.py`.
- **Tests:** Full `python -m pytest -q`, including command/ack timeout unit
  cases.
- **Executed:** Full suite and final-code 60-second plus two 300-second
  SUMO/MQTT runs with authenticated local Mosquitto.
- **Evidence:** The 60-second run reached simulation time 60 and reconciled
  all 351 healthy commands (all applied); broker loss at 40 produced 45
  persisted post-loss publication failures and fallback on all nine signals.
  The 300-second runs reached time 300 and killed the broker at time 240.
  They reconciled all 2,295 (2,268 applied, 27 safety-rejected) and 2,223
  (2,205 applied, 18 safety-rejected) healthy commands, respectively, with no
  missing acknowledgments/statuses or shutdown-boundary commands. Each run
  persisted 45 post-loss publication failures and verified fallback for all
  nine signals. Batched SQLite persistence held maximum queue waits to 328/344
  ms, supporting the earlier backlog diagnosis. These are native-process runs,
  not Docker acceptance; see D03.13 and the handover.

### D04.08 — Blocked at Docker runtime

- **Plan requirement:** `docker compose up` starts Mosquitto, backend, and
  dashboard.
- **Implementation/files:** `compose.yaml`, `backend/Dockerfile`,
  `dashboard/Dockerfile`, `dashboard/nginx.conf`,
  `mosquitto/config/mosquitto.conf`.
- **Tests:** `backend/tests/test_compose_config.py`,
  `backend/tests/test_compose_integration.py`.
- **Executed:** `docker compose config --quiet` passed;
  `docker compose up -d --build` and `docker info --format '{{.ServerVersion}}'`
  failed.
- **Evidence/blocker:** Docker Desktop Linux-engine API request returned:
  `request returned 500 Internal Server Error for API route and version http://%2F%2F.%2Fpipe%2FdockerDesktopLinuxEngine/v1.56/info, check if the server supports the requested API version`.
  The Compose startup attempt also returned HTTP 500 on the Docker engine
  `/_ping` request. `wsl --status` confirms WSL is not installed. No container
  startup or Docker health check is claimed. Required human action: from
  elevated PowerShell, run `wsl --install` and restart when prompted; then
  start Docker Desktop and verify its Linux engine before rerunning Compose.

### D04.09 — CI compatibility fix implemented; remote verification pending

- **Plan requirement:** CI exercises bridge → backend → command → ack →
  fallback.
- **Implementation/files:** `.github/workflows/ci.yml`,
  `scripts/run_m1_live.py`.
- **Tests:** `backend/tests/test_compose_integration.py`,
  `sim/tests/test_sumo_mqtt_control_e2e.py`; full Python and dashboard suites.
- **Executed:** Local full pytest and Ruff suites, dashboard lint/tests/build,
  and real native-process 60-second plus two 300-second integrations.
- **Evidence:** GitHub Actions run 46526567236 failed because
  `randomTrips.py --threads 1` was unsupported. The option was removed,
  portable SUMO executable discovery is covered on Linux/Windows command
  construction, and the workflow step now accurately says 60 seconds.
  Subsequent run 46622484264/job 142555547329 completed all 450 normal
  seed-100 trips on SUMO 1.25.0 with zero teleports/collisions, then failed
  with `RuntimeError: local Mosquitto exited`. The run contains no broker log
  or Mosquitto subprocess exit code, so Linux privilege dropping, the
  mode-600 password file, parent-directory traversal, port conflicts, and
  configuration compatibility remain unconfirmed causes. The harness now
  waits for authenticated MQTT readiness and records sanitized broker/path/
  process diagnostics; CI uploads that evidence on failure, and SUMO/TraCI/
  sumolib versions are checked for compatibility. On local SUMO 1.28.0,
  bundled TraCI reports `0.0.0`; its source is accepted only when colocated
  with matching-version sumolib in the same `tools` directory. CI's 1.25.0
  Mosquitto exit still lacks stderr and subprocess exit code. The fixes have
  not been pushed or remotely rerun. No push was made.

## P4

### D04.10 — Comparison page complete

- **Plan requirement:** Read results CSVs and compare policy waiting time and
  time loss.
- **Implementation/files:** `dashboard/src/components/ComparisonPanel.jsx`,
  `dashboard/public/mvp-results.csv`, `sim/build_comparison_csv.py`.
- **Tests:** `dashboard/src/components/ComparisonPanel.test.jsx`,
  `sim/tests/test_build_comparison_csv.py`.
- **Executed:** `pytest -q`; dashboard lint, 35 Vitest tests, and
  production build.
- **Evidence:** The page reads six genuine rows for fixed/VYRO × seeds
  100–102 and displays per-policy means. Values are in the handover and the
  evidence bundle.

### D04.11 — UI remediation implemented and tested; D03 issue IDs absent

- **Plan requirement:** Fix UI issues recorded by D03.13.
- **Implementation/files:** Dashboard map, signal marker, command/ack panel,
  `ComparisonPanel.jsx`, `DemoControls.jsx`.
- **Tests:** 35 Vitest tests, including `PerSignalPanel.test.tsx`,
  `roadSpeed.test.ts`, and `MapArea.test.jsx`; backend reset-specific tests.
- **Executed:** `npm run lint`, `npm test -- --run`, `npm run build` in
  `dashboard/`; separate live dashboard proxy smoke test.
- **Evidence:** Command acknowledgments match by command ID, including a newer
  pending command after an older applied acknowledgment. Incoming edge speed
  observations change road colors; missing observations are distinct from
  congestion. No D03.13 issue IDs exist.

### D04.12 — Complete

- **Plan requirement:** Update architecture documentation with contracts and
  topics.
- **Implementation/files:** `docs/architecture.md`, `docs/contracts.md`,
  `docs/topics.md`, `sim/README.md`.
- **Tests:** No documentation-specific test exists; full Python/dashboard
  verification was run.
- **Executed:** Full verification command set listed above.
- **Evidence:** Architecture and SUMO docs describe component ownership,
  topics, live/headless flows, experiment metadata, and fallback behavior.

## All teams

### D04.13 — Incomplete; do not tag v0.2

- **Plan requirement:** Start with Docker Compose; pass five-minute
  all-signal run and broker-kill fallback; tag v0.2.
- **Implementation/files:** `compose.yaml`, `scripts/run_m1_live.py`,
  backend/bridge/dashboard code and workflow.
- **Tests:** Compose config/integration tests and the opt-in single-signal
  pytest; full suite as above.
- **Executed:** Compose configuration and the opt-in single-signal test passed.
  Final-code native-process 60-second and two 300-second all-signal runs
  passed. `docker compose up -d --build` remains blocked because the Docker
  Linux engine returns HTTP 500 and WSL is not installed.
- **Evidence:** All healthy-period commands in the 60-second and both
  300-second runs had acknowledgments and terminal statuses; all nine signals
  entered verified fallback after broker loss. The two five-minute runs
  reached simulation time 300 and killed the broker at 240. This satisfies
  the native integration criteria but not the mandatory Docker Compose gate.
  D04.13 remains incomplete; no v0.2 tag was created.

## Remaining administrator action

`wsl --status` reports that WSL is not installed. From elevated PowerShell,
install WSL and restart when prompted:

```powershell
wsl --install
```

After reboot, start Docker Desktop and verify its Linux engine, then rerun the
Compose acceptance:

```powershell
docker info
docker compose up -d --build
docker compose ps
```

## Remediation update

- Docker was rechecked after remediation. The Linux engine API still returned
  HTTP 500, so no Compose service health or Docker M1 run is claimed.
- The latest fixed/VYRO libsumo reruns for seeds 100–102 are under
  `sim/output/r2-experiment-round3/`. Each pair used the same route file for
  that seed; runtime versions, completion evidence, and source/input hashes
  are preserved.
- Seed policy now matches the MVP plan: `TUNING_SEEDS=100–109` and
  `HELD_OUT_SEEDS=1000–1019`; no held-out seed was used.
- `scripts/run_m1_live.py` now requires all configured signals to have applied
  acknowledgments and reconciles command-ID statuses throughout healthy
  operation. The final-code 60-second run reconciled 351/351 commands, and
  two 300-second runs reconciled 2,295/2,295 and 2,223/2,223 commands. Each run
  verified broker-loss fallback for all nine signals.
- `SQLiteMessageLogger` timestamps events at submission, batches async writes
  in bounded transactions with per-write savepoints, and avoids retention
  scans until the configured message limit is exceeded. The two final
  300-second runs measured maximum queue waits of 328 and 344 ms.
- D04.08, D04.13, M1 completion, tags, push, merge, and release declaration
  remain blocked until Docker/WSL setup succeeds.

The Compose stack and health checks must pass before D04.08/D04.13 can be
closed. Do not tag v0.2 or declare M1 complete while that gate is blocked.

## Round 3 live integration (native-process; not Docker acceptance)

The original simulation-time-24 failure and intermediate lifecycle/backlog
failures remain preserved. The strongest supported root cause was SQLite
writer backlog from per-record async transactions: earlier failures exceeded
1,300 queued writes and 15 seconds of queue wait. The final logger batches up
to 64 writes per transaction with per-write savepoints and preserves errors
and records.

Final evidence directories:

- `sim/output/r3-final-60s-simkill40-20261201-173408/`: reached simulation
  time 60; broker killed at 40; 351/351 healthy commands reconciled (351
  applied); 45 post-loss publication failures persisted; fallback verified
  for all nine signals.
- `sim/output/r3-final-300s-simkill240-first-20261201-173541/`: reached time
  300; broker killed at 240; 2,295/2,295 commands reconciled (2,268 applied,
  27 safety-rejected); 45 post-loss failures persisted; all nine fallbacks
  verified.
- `sim/output/r3-final-300s-simkill240-repeat-20261201-174202/`: repeat
  reached time 300; broker killed at 240; 2,223/2,223 commands reconciled
  (2,205 applied, 18 safety-rejected); 45 post-loss failures persisted; all
  nine fallbacks verified.

All three runs had no missing acknowledgments/statuses, healthy timeouts or
publication failures, or shutdown-boundary commands. The 300-second runs'
maximum measured SQLite queue waits were 328 ms and 344 ms. These results
support the persistence-backlog diagnosis and establish native-process
stability, but do not pass the mandatory Docker Compose gate. The one-time
backend telemetry gap and CI Mosquitto exit remain separately documented;
remote CI has not been rerun.

The harness now treats a safety-rejected command as a reconciled terminal
outcome, while healthy-period publication failures and acknowledgment timeouts
remain failures. Rejections are reported in the run summary and do not bypass
bridge safety validation.

The seed policy was restored to MVP tuning/evaluation seeds 100–109 and final
held-out seeds 1000–1019; no held-out seed was used. Dashboard command status
and timeout display now follow backend lifecycle events/configuration rather
than a hardcoded 30-second frontend timeout. The CI npm advisory affected
dev-only `cross-spawn@7.0.6` through ESLint; `npm ls --omit=dev` found no
production instance. The lockfile resolves compatible `cross-spawn@7.1.2`;
`npm ci` and `npm audit` passed with zero reported vulnerabilities.
