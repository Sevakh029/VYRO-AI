# December 4 D04 Status

Audit cut: 2026-12-01. Source of requirements: the user-supplied
`VYRO_MVP_Plan_to_14th_December.docx`, section “4th December”. The source DOCX
is outside this repository; task requirements below are summarized from it.
See [handover_D03_D04.md](./handover_D03_D04.md) for the combined task audit,
run metrics, live per-signal counts, Docker failure, and evidence bundle.

## Verification commands

- `python -m pytest -q` — **215 passed, 1 skipped**; skipped test:
  `sim/tests/test_sumo_mqtt_control_e2e.py`, gated on
  `VYRO_RUN_MQTT_E2E=1`.
- `python -m ruff check .` — passed.
- `python -m pyright sim\headless_runner.py sim\build_comparison_csv.py sim\tripinfo_to_metrics.py`
  — passed. Repository-wide pyright is not clean due to existing errors in
  unrelated backend/controller/bridge/test files.
- From `dashboard/`: `npm run lint`, `npm test -- --run`, and `npm run build`
  — passed; 29 frontend tests passed.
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

### D04.03 — Partial; no D03.13 issue list to map fixes against

- **Plan requirement:** Fix simulation/bridge bugs recorded by D03.13.
- **Implementation/files:** `sim/sumo_mqtt_bridge.py`,
  `sim/run_demand_scenario.py`, `sim/tests/test_sumo_mqtt_bridge.py`.
- **Tests:** `sim/tests/test_sumo_mqtt_bridge.py` (bridge phase validation,
  current-phase hold, timeout fallback); full `python -m pytest -q`.
- **Executed:** Full pytest and real 300-second M1 harness.
- **Evidence:** Bridge configuration-path and current-phase-reset defects
  were corrected during integration. However, no D03.13 issue list or GitHub
  issue IDs exist, so it is not possible to attest that every logged D03.13
  simulation/bridge defect was fixed. The heavy scenario still fails to drain;
  see [status_D03.md](./status_D03.md#d0303--incomplete-heavy-scenario-fails-drain-acceptance).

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
  worktree state, and UTC timestamp.

### D04.05 — VYRO runs complete; not tuning evidence

- **Plan requirement:** VYRO headless normal runs for seeds 100–102, producing
  `metrics.csv`.
- **Implementation/files:** `sim/headless_runner.py`,
  `sim/experiment_runner.py`.
- **Tests:** `sim/tests/test_experiment_runner.py`,
  `sim/tests/test_tripinfo_to_metrics.py`.
- **Executed:** Full `python -m pytest -q`; real VYRO results preserved in
  `sim/output/d04-experiment/normal_vyro_seed{100,101,102}/`.
- **Re-run command pattern:** Same as D04.01 with `--policy vyro` and seeds
  100, 101, and 102.
- **Evidence:** Each VYRO run ended at 1,800 seconds and recorded 450 arrived
  trips. These seeds are `TEST_SEEDS`, not tuning seeds. Only one valid green
  phase is configured for each signal, so results do not demonstrate
  selection between competing green phases or prove a general VYRO benefit.

### D04.06 — Not evidenced as a D03 bug fix

- **Plan requirement:** Fix controller defects recorded by D03.13.
- **Implementation/files:** `controller/src/vyro_controller/`,
  `controller/tests/test_safety.py`, `controller/tests/test_decide.py`.
- **Tests:** Full `python -m pytest -q`; controller safety, decision, and
  import-boundary tests pass.
- **Executed:** Full Python suite.
- **Evidence:** No D03.13 controller defect/issue record was found, and no
  specific controller fix can be mapped to such a record. Passing tests
  establish current tested behavior, not completion of the plan's
  defect-fix task.

## P3

### D04.07 — Partial; timeout/rejection traceability remains incomplete

- **Plan requirement:** Fix backend defects recorded by D03.13.
- **Implementation/files:** `backend/src/vyro_backend/command_bus.py`,
  `sqlite_logger.py`, `app.py`; tests in `backend/tests/test_command_bus.py`,
  `test_sqlite_logger.py`, and `test_orchestrator.py`.
- **Tests:** Full `python -m pytest -q`, including command/ack timeout unit
  cases.
- **Executed:** Full suite and 300-second M1 harness.
- **Evidence:** M1 backend log contains eight timeout warnings and 36 MQTT
  command-publication failures (return code 4) after broker loss. The SQLite
  database has 1,548 applied acknowledgments, zero rejected acknowledgments,
  eight persisted published commands without matching acknowledgments, and
  zero rows in `acknowledgement_statuses`. The timeout command IDs do not map
  to persisted `published_commands` rows. Status is broadcast to WebSocket,
  but the live run does not persist timeout status rows. No D03.13 backend
  issue list exists to prove all earlier logged defects were fixed.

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

### D04.09 — CI workflow implemented; remote CI not run

- **Plan requirement:** CI exercises bridge → backend → command → ack →
  fallback.
- **Implementation/files:** `.github/workflows/ci.yml`,
  `scripts/run_m1_live.py`.
- **Tests:** `backend/tests/test_compose_integration.py`,
  `sim/tests/test_sumo_mqtt_control_e2e.py`; full Python and dashboard suites.
- **Executed:** Local `python -m pytest -q`, Ruff, dashboard lint/tests/build.
  No GitHub Actions run was initiated.
- **Evidence:** The workflow includes a live job using a locally started
  Mosquitto and a 60-second run with broker kill at 40 seconds; this is not a
  five-minute Docker Compose run. Workflow execution and service setup on
  GitHub remain unverified.

## P4

### D04.10 — Comparison page complete

- **Plan requirement:** Read results CSVs and compare policy waiting time and
  time loss.
- **Implementation/files:** `dashboard/src/components/ComparisonPanel.jsx`,
  `dashboard/public/mvp-results.csv`, `sim/build_comparison_csv.py`.
- **Tests:** `dashboard/src/components/ComparisonPanel.test.jsx`,
  `sim/tests/test_build_comparison_csv.py`.
- **Executed:** `python -m pytest -q`; dashboard lint, 29 Vitest tests, and
  production build.
- **Evidence:** The page reads six genuine rows for fixed/VYRO × seeds
  100–102 and displays per-policy means. Values are in the handover and the
  evidence bundle.

### D04.11 — Partial; D03 UI issue mapping absent

- **Plan requirement:** Fix UI issues recorded by D03.13.
- **Implementation/files:** Dashboard map, signal marker, command/ack panel,
  `ComparisonPanel.jsx`, `DemoControls.jsx`.
- **Tests:** 29 Vitest tests, including `SignalMarker.test.jsx` and
  `ComparisonPanel.test.jsx`; no dedicated command/ack panel or reset test.
- **Executed:** `npm run lint`, `npm test -- --run`, `npm run build` in
  `dashboard/`; separate live dashboard proxy smoke test.
- **Evidence:** Current UI passes its tests/build, but no D03.13 UI issue list
  or issue IDs exist, and D03.10/D03.11 remain only partially verified.
  Therefore fixes “from the D03.13 log” are not independently attributable.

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
- **Executed:** Compose configuration passed; live manual harness ran for 300
  seconds with broker kill at 240 seconds. `docker compose up -d --build`
  failed.
- **Evidence:** The native-process live harness verified all nine signals
  received applied acknowledgments and later logged fallback, but also has
  eight unmatched persisted commands and eight timeout warnings. It does not
  start the services through Docker Compose. D04.13 therefore fails the plan's
  Docker acceptance gate. No v0.2 tag was created.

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
- Genuine fixed and VYRO libsumo reruns for seeds 100–102 were created under
  `sim/output/d04-remediation-experiment/`. Each fixed/VYRO pair used the same
  route file for that seed.
- Seed terminology was reconciled with the approved MVP plan: tuning seeds are
  100–109 and held-out/final-test seeds 1000–1019 remain untouched.
- `scripts/run_m1_live.py` now requires all configured signals to have applied
  acknowledgements and reconciles published commands against acknowledgements
  during healthy operation before broker loss. Publication failures are rejected
  in that gate; broker-loss timeout/fallback is checked separately.
- D04.08, D04.13, M1 completion, tags, push, merge, and release declaration
  remain blocked until Docker/WSL setup succeeds.

The Compose stack and health checks must pass before D04.08/D04.13 can be
closed. Do not tag v0.2 or declare M1 complete while that gate is blocked.
