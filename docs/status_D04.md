# December 4 D04 Status

Audit cut: 2026-12-01. Source of requirements: the user-supplied
`VYRO_MVP_Plan_to_14th_December.docx`, section “4th December”. The source DOCX
is outside this repository; task requirements below are summarized from it.
See [handover_D03_D04.md](./handover_D03_D04.md) for the combined task audit,
run metrics, live per-signal counts, Docker acceptance, and evidence bundle.

## Verification commands

- `python -m pytest -q` — **258 passed, 1 skipped**; the opt-in single-signal
  live SUMO/MQTT test was separately run against Compose Mosquitto — **1 passed**.
- `ruff check backend controller sim scripts` — passed.
- `python -m pyright sim\headless_runner.py sim\build_comparison_csv.py sim\tripinfo_to_metrics.py`
  — passed. Repository-wide pyright is not clean due to existing errors in
  unrelated backend/controller/bridge/test files.
- From `dashboard/`: `npm.cmd run lint`, `npm.cmd test -- --run`, and
  `npm.cmd run build` passed; 38 frontend tests passed. `npm.cmd audit` found
  zero vulnerabilities.
- `docker compose config --quiet` and `docker info --format '{{.ServerVersion}}'`
  passed. The Linux Docker engine is operational; Compose services were built,
  started, and health-checked. Two Docker-backed five-minute integrations are
  recorded below.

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

### D04.08 — Docker Compose runtime verified

- **Plan requirement:** `docker compose up` starts Mosquitto, backend, and
  dashboard.
- **Implementation/files:** `compose.yaml`, `backend/Dockerfile`,
  `backend/logging.json`,
  `dashboard/Dockerfile`, `dashboard/nginx.conf`,
  `mosquitto/config/mosquitto.conf`.
- **Tests:** `backend/tests/test_compose_config.py`,
  `backend/tests/test_compose_integration.py`.
- **Executed:** `docker compose config --quiet`,
  `docker compose up -d --build --force-recreate backend dashboard`,
  authenticated MQTT positive/negative probes, backend health, dashboard HTTP
  and proxied scenario API checks.
- **Evidence:** Mosquitto and backend were healthy; dashboard was running and
  returned HTTP 200. Compose defaulted to all nine IDs from `sim/signals.json`.
  The broker password file was mode 600, owned by UID/GID 1883, and the active
  Mosquitto process ran as UID 1883. The backend became unhealthy only during
  intentional broker-loss injection, then returned healthy after broker
  restart. No Docker permission bypass or security weakening was used.

### D04.09 — CI compatibility fix implemented; prior remote failure recorded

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
  with `RuntimeError: local Mosquitto exited`. GitHub reports no artifacts for
  that run, and its job log contains neither broker stderr nor the Mosquitto
  subprocess exit code; the Linux startup cause remains unconfirmed.
  Run 46700526656/job 142832450416 exposed a missing `traci.__version__`
  attribute; the strict metadata-fallback fix subsequently passed in
  46710154395/job 142867096184. That run reached Mosquitto startup and failed
  with exit code 3 opening the workspace config. Artifact 15522700923 confirms
  mode 0644, owner UID/GID 1001, launcher readability, and searchable parent
  directories. The runner installed Mosquitto 2.0.22-5build1, matching Ubuntu
  Resolute; its packaged AppArmor profile for `/usr/sbin/mosquitto`, if active
  on the runner, permits config reads under `/etc/mosquitto`, not the workspace.
  This is the best-supported explanation, but the failed runner's profile
  status and kernel denial were not captured. The working-tree correction
  stages a temporary config in `/etc/mosquitto/conf.d` and an owner-only
  password file in `/etc/mosquitto`, without changing the profile or
  authentication; remote verification is still required.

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

### D04.13 — Docker gate passes; M1 remains incomplete

- **Plan requirement:** Start with Docker Compose; pass five-minute
  all-signal run and broker-kill fallback; tag v0.2.
- **Implementation/files:** `compose.yaml`, `backend/Dockerfile`,
  `backend/logging.json`, `scripts/run_m1_live.py`, backend/bridge/dashboard
  code and workflow.
- **Tests:** Compose config/integration tests and the opt-in single-signal
  pytest; full suite as above.
- **Executed:** Compose services were built, health-checked, and exercised in
  two genuine 300-second all-signal integrations. The opt-in single-signal
  live test also passed against the Compose broker.
- **Evidence:** Both Docker runs reached simulation time 300 and killed
  Mosquitto at simulation time 240 (exit code 137). Healthy command lifecycles
  reconciled 2,385/2,385 (2,358 applied, 27 safety-rejected) and 2,376/2,376
  (2,357 applied, 19 safety-rejected), with zero healthy timeouts/publication
  failures and all nine fallbacks. Post-loss failures were persisted with
  command IDs and terminal statuses. The v0.2 tag was already present in the
  repository; its presence does not establish that the current working tree
  has passed the acceptance gates. See the dated follow-up below for the
  latest remote CI result.

## Remaining acceptance blockers at the original audit cut

- Re-run remote CI after the AppArmor-path remediation.
- Resolve the documented heavy-route/backlog limitation or obtain formal
  approval for the plan-permitted normal-only scope reduction. Demand and
  network topology were not changed.
- No administrator action is currently required for Docker/WSL.

## Remediation update

- Docker/WSL was restored by the user. Compose validation, build, service
  health, authenticated MQTT, dashboard/backend access, and two Docker M1
  runs now pass; the earlier HTTP 500 is retained as historical evidence.
- The latest fixed/VYRO libsumo reruns for seeds 100–102 are under
  `sim/output/r2-experiment-round3/`. Each pair used the same route file for
  that seed; runtime versions, completion evidence, and source/input hashes
  are preserved.
- Seed policy now matches the MVP plan: `TUNING_SEEDS=100–109` and
  `HELD_OUT_SEEDS=1000–1019`; no held-out seed was used.
- `scripts/run_m1_live.py` requires applied acknowledgments for all configured
  signals and reconciles published and unpublished command IDs with terminal
  statuses. It scopes healthy-period checks to the broker-stop request and
  injects the Docker broker failure at simulation time 240.
- `SQLiteMessageLogger` timestamps events at submission, batches async writes
  in bounded transactions with per-write savepoints, and avoids retention
  scans until the configured message limit is exceeded. The two final
  300-second runs measured maximum queue waits of 328 and 344 ms.
- Docker acceptance passed. M1 completion and release declaration remain
  blocked by outstanding acceptance evidence and the heavy-demand run. The
  existing v0.2 tag is not a new tag created by this remediation.

Do not declare M1 complete while the remaining gates are open.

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

## Docker Compose M1 acceptance

Docker Desktop's Linux engine and Compose were operational. `docker info`,
`docker compose config --quiet`, the Compose build, and service health checks
passed. The backend and Mosquitto were healthy; the dashboard was running,
returned HTTP 200, and successfully proxied the scenario start/stop API.
Configured MQTT credentials connected and an invalid password was rejected.
The broker password file remained mode 600 and owned by the active Mosquitto
UID/GID 1883; its parent directories were searchable by that service account.
Host SUMO and Python TraCI both reported version 1.28.0.

The first Docker attempt is preserved under
`sim/output/docker-m1-300s-run1-round3/` but is not counted as acceptance: the
harness used the time after graceful Compose shutdown returned as its healthy
boundary, so failures after broker termination were misclassified as healthy.
The saved broker log shows the process terminated after simulation tick 240;
the error was in test-window classification, not a healthy-period MQTT fault.
The harness now timestamps the stop request, uses immediate SIGKILL for the
requested broker-loss injection, and does not perform database scans in the
time-critical simulation monitor.

Two corrected Docker runs passed:

| Evidence directory | Simulation / broker kill | Healthy commands | Terminal lifecycle | Fallback |
|---|---:|---|---|---|
| `sim/output/docker-m1-300s-pass2-round3/` | 300 / 240; broker exit 137 | 2,385/2,385 acknowledged; 2,358 applied, 27 safety-rejected | 2,394 published command IDs; 2,385 acknowledgments; nine post-loss timeouts and 36 failed-publication command IDs; no missing terminal status | all nine signals |
| `sim/output/docker-m1-300s-pass3-round3/` | 300 / 240; broker exit 137 | 2,376/2,376 acknowledged; 2,357 applied, 19 safety-rejected | 2,376 published command IDs; 45 failed-publication command IDs after loss injection began; no missing terminal status | all nine signals |

Every rejected command was rejected because `phase transition is not
configured`; phase safety was not weakened. Healthy-period publication-failure
and timeout counts were zero in both runs. Per-command acknowledgment and
terminal-status maps are in each run's
`command_lifecycle_reconciliation.json`; sanitized Mosquitto/backend/bridge/
dashboard logs, process-health records, tripinfo, diagnostics, Compose state,
and summaries are alongside them. The 45 failed-publication IDs are explicit
terminal status records even though the broker could not accept those
commands.

After enabling INFO-level backend instrumentation in the Compose image, the
repeat run recorded 16,722 SQLite persistence samples: average queue wait
45.638 ms, maximum 213.624 ms, maximum queued-at-submit 108, maximum queue
depth 84, and maximum write time 197.501 ms. The earlier corrected run preceded
the logging change and therefore has no SQLite timing samples; its lifecycle
evidence remains valid.

The full Python suite passed 257 tests with one opt-in skip; the opt-in live
SUMO/MQTT test then passed separately. Ruff passed. Dashboard tests (38),
lint, TypeScript/production build, and `npm audit` (zero vulnerabilities)
passed. The standalone opt-in test ran after the Docker runs and intentionally
used a separate command bus; the Compose backend recorded its unmatched
acknowledgment as `unknown`, outside both integration evidence windows.
Mosquitto and backend were restarted after acceptance and finished healthy;
the dashboard remained available.

Run 46710154395/job 142867096184 passed Python and dashboard CI and reached
live M1, where Mosquitto exited 3 opening the workspace config. Artifact
15522700923 confirms normal DAC access. Ubuntu Resolute's packaged Mosquitto
AppArmor profile, if active on the runner, restricts config reads to
`/etc/mosquitto`; the current
working-tree remediation stages config and the 0600 password file in its
allowed paths and adds failure-time profile/kernel diagnostics. The failed
runner's audit denial was not retained, and this fix has not been pushed or
remotely verified.

## 2026-12-03 follow-up audit

This follow-up supersedes older statements above about the latest CI run, the
v0.2 tag, and outstanding implementation work:

- The local `v0.2` tag exists and points to `bd52264`, the same base commit as
  `HEAD`; it predates the uncommitted changes described below.
- Latest recorded `main` CI run
  [46747863413](https://github.com/Sevakh029/VYRO-AI/actions/runs/46747863413)
  succeeded on `bd52264`. The live-M1 job ran a 60-second all-signal
  integration, reached time 60, killed Mosquitto at time 40, reconciled
  351/351 healthy commands, and verified fixed-time fallback for all nine
  signals. It is not a fresh run of the current working tree or a
  five-minute run.
- This work added the SQLite snapshot replay command, per-phase starvation
  tracking and 120-second default maximum-green protection, dashboard
  decision/pressure display, and bounded live KPI trend history/chart. The
  architecture, contracts, topics, and simulation instructions now document
  those features.
- Verification on this working tree: Python **265 passed, 2 skipped**;
  Ruff passed; dashboard **42 tests passed**, lint and production build
  passed. The two Python skips require an installed SUMO binary and an
  explicitly enabled live broker test.
- Still open: the 1.5x heavy scenario has not been repaired or rerun; the
  Webster plan still uses placeholder rather than measured flows; and no
  fresh five-minute acceptance run was executed from this checkout. Existing
  five-minute Docker passes are recorded above, but their ignored
  `sim/output` evidence directories are not present in this checkout for
  independent revalidation.
- Issue creation was authorized, but no issues could be created in this
  session: the available GitHub integration is read-only and the browser
  redirected to sign-in. The repository currently has zero open issues.
