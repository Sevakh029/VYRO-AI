# December 4 D04 Status

Audit cut: 2026-12-01. Source of requirements: the user-supplied
`VYRO_MVP_Plan_to_14th_December.docx`, section “4th December”. The source DOCX
is outside this repository; task requirements below are summarized from it.
See [handover_D03_D04.md](./handover_D03_D04.md) for the combined task audit,
run metrics, live per-signal counts, Docker failure, and evidence bundle.

## Verification commands

- `pytest -q` — **243 passed, 1 skipped**; skipped test:
  `sim/tests/test_sumo_mqtt_control_e2e.py`, gated on
  `VYRO_RUN_MQTT_E2E=1`.
- The opt-in single-signal test was separately run with a local broker:
  `VYRO_RUN_MQTT_E2E=1 pytest sim\tests\test_sumo_mqtt_control_e2e.py -q` —
  **1 passed**.
- `python -m ruff check .` — passed.
- `python -m pyright sim\headless_runner.py sim\build_comparison_csv.py sim\tripinfo_to_metrics.py`
  — passed. Repository-wide pyright is not clean due to existing errors in
  unrelated backend/controller/bridge/test files.
- From `dashboard/`: `npm run lint`, `npm test -- --run`, and `npm run build`
  — passed; 35 frontend tests passed.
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
  Each metrics row has 450 arrived trips. The repo policy reserves 100–109 as
  `TEST_SEEDS`; these runs were not tuning runs, despite the plan's label.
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
- **Executed:** Full pytest; real 60-second live run passed and a configured
  300-second live attempt failed before broker shutdown.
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
  trips. These seeds are `TEST_SEEDS`, not tuning seeds. Only one valid green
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

### D04.07 — Lifecycle persistence verified at 60 seconds; five-minute acceptance unresolved

- **Plan requirement:** Fix backend defects recorded by D03.13.
- **Implementation/files:** `backend/src/vyro_backend/command_bus.py`,
  `sqlite_logger.py`, `app.py`; tests in `backend/tests/test_command_bus.py`,
  `test_sqlite_logger.py`, and `test_orchestrator.py`.
- **Tests:** Full `python -m pytest -q`, including command/ack timeout unit
  cases.
- **Executed:** Full suite and a real 60-second SUMO/MQTT run; a five-minute
  run was attempted and failed the healthy-operation reconciliation gate.
- **Evidence:** The successful run persisted 333 healthy-interval commands,
  324 applied acknowledgments/statuses, and nine commands in flight at broker
  shutdown. Those nine later persisted as timeouts; 36 post-loss publication
  failures also persisted with command IDs. No healthy-operation rejection,
  timeout, or publication failure occurred. Status/ack/message timestamps are
  captured at event submission, and message-retention work is skipped below
  its limit. The five-minute attempt preserved five commands without terminal
  status before harness termination. Last bridge telemetry was at SUMO time
  24 s; the same network/routes completed in a standalone SUMO 1.28.0 diagnostic
  through time 300, but that does not isolate the integrated TraCI/MQTT stall.
  See D03.13 and the handover.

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
  `/_ping` request. WSL and Virtual Machine Platform could not be enabled
  without administrator elevation. No container startup or Docker health
  check is claimed.

### D04.09 — CI compatibility fix implemented; remote verification pending

- **Plan requirement:** CI exercises bridge → backend → command → ack →
  fallback.
- **Implementation/files:** `.github/workflows/ci.yml`,
  `scripts/run_m1_live.py`.
- **Tests:** `backend/tests/test_compose_integration.py`,
  `sim/tests/test_sumo_mqtt_control_e2e.py`; full Python and dashboard suites.
- **Executed:** Local `pytest -q`, Ruff, dashboard lint/tests/build, and the
  real 60-second integration.
- **Evidence:** GitHub Actions run 46526567236 failed because
  `randomTrips.py --threads 1` was unsupported. The option was removed,
  portable SUMO executable discovery is covered on Linux/Windows command
  construction, and the workflow step now accurately says 60 seconds. The
  latest remote branch run remains the failing audit-baseline run; the updated
  workflow has not been pushed or rerun remotely. No push was made. This is not
  a five-minute Docker Compose run.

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
- **Executed:** Compose configuration passed; the opt-in single-signal live
  test passed separately. A native-process 60-second all-signal run passed; a
  configured 300-second run with broker kill at 240 seconds failed before
  reaching broker shutdown. `docker compose up -d --build` remains blocked.
- **Evidence:** The 60-second run reconciled 333 commands: 324 applied and
  nine in flight at the broker-loss boundary, all later terminally persisted;
  fallback was verified for all nine signals. It does not satisfy the
  five-minute criterion. The 300-second attempt ended with five commands
  lacking acknowledgments/statuses in its preserved database. Docker services
  were not started. D04.13 remains incomplete; no v0.2 tag was created.

## Remaining administrator action

In elevated PowerShell, enable WSL and Virtual Machine Platform, then reboot:

```powershell
dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart
dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart
```

After reboot, install/configure WSL, start Docker Desktop, and verify:

```powershell
wsl --install --no-distribution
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
- Seed terminology was reconciled: `TUNING_SEEDS=(1,2,3,4,5)`,
  `TEST_SEEDS=100–109`, and `HELD_OUT_SEEDS=1000–1019`; no held-out seed was
  used.
- `scripts/run_m1_live.py` now requires all configured signals to have applied
  acknowledgments and reconciles command-ID statuses throughout healthy
  operation. In the final-code 60-second run, 333 commands were published;
  324 applied before shutdown and nine were in flight at the broker boundary.
  All nine in-flight commands later persisted as timeouts, 36 post-loss
  publication failures were persisted, and all nine signals entered
  fixed-time fallback. A 300-second configured attempt failed the healthy
  lifecycle gate with five commands left without acknowledgments or statuses;
  that evidence remains preserved and unresolved.
- `SQLiteMessageLogger` timestamps events at submission and avoids retention
  scans until the configured message limit is exceeded.
- D04.08, D04.13, M1 completion, tags, push, merge, and release declaration
  remain blocked until Docker/WSL setup succeeds.

The Compose stack and health checks must pass before D04.08/D04.13 can be
closed. Do not tag v0.2 or declare M1 complete while that gate is blocked.
