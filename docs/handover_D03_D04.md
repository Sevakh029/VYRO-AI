# D03/D04 Independent Technical Handover

Audit cut: 2026-12-01. Requirement source: the user-supplied
`VYRO_MVP_Plan_to_14th_December.docx` (the DOCX is in the user's Downloads
folder, not tracked in this repository). This handover reports observed
evidence, not a milestone declaration.

Detailed task-by-task files, tests, commands, and evidence:

- [D03.01–D03.13 task status](./status_D03.md)
- [D04.01–D04.13 task status](./status_D04.md)

## Remediation status

The December 3/4 remediation register is
[D03_13_defect_register.md](./D03_13_defect_register.md).

Resolved in the remediation branch:

- phase/approach pressure traceability and the explicit `libsumo` ground-truth
  import guard;
- `arrival=-1` and missing-trip rejection;
- network-bounds and realistic-speed vehicle validation;
- reset behavior;
- per-signal status, road-speed classification/legend, and focused tests;
- seed terminology reconciliation;
- command publish-failure, timeout, acknowledgement, duplicate, and SQLite status
  reconciliation.

Remains unresolved:

- the heavy scenario did not drain and is blocked by invalid/no-valid-route
  warnings and backlog;
- Docker Desktop/WSL administrator setup remains blocked, so Compose startup and
  Docker M1 acceptance remain unexecuted;
- the real 60-second all-signal run passed, but the latest five-minute live run
  failed its healthy-operation command reconciliation gate. Five commands were
  missing acknowledgments/statuses in the preserved failure database.

The downloadable evidence archive is a local session artifact, not committed to
the repository. Attach it to the eventual GitHub review manually if desired.
Its live backend log has local MQTT username strings redacted; `.env` and
Mosquitto password files are excluded. The source experiments and original logs
remain in ignored `sim/output/`.

## Executive decision

**D03 and D04 are not fully complete. Do not tag v0.2, push, merge, or declare
M1 complete.** Current verified work and blockers:

1. Docker Compose model validation passes while Docker Desktop's Linux engine
   cannot start, so D04.08 and the Docker requirement in D04.13 are blocked.
2. The 60-second native-process live run published 333 healthy-interval
   commands; 324 were applied and nine were in flight at broker shutdown.
   Those nine later persisted as timeouts without fabricated acknowledgments;
   36 post-loss publication failures were persisted and all nine signals
   entered fixed-time fallback.
3. The five-minute native-process run failed before broker shutdown when
   commands remained unreconciled; no five-minute pass is claimed.
4. The real 1.5× heavy-demand run did not drain by 1,800 seconds; its validator
   now rejects unfinished trips but the network/routing defect remains open.
5. Yerevan signals have one actual green phase each, so no genuine competing
   phase optimization is evidenced.
6. CI compatibility, D03.09–D03.12, experiment provenance, and SQLite event
   timestamps have been remediated and tested; D03/D04 details are in the
   status docs/register. No issue IDs were created.
7. `TUNING_SEEDS=(1,2,3,4,5)`, `TEST_SEEDS=100–109`, and
   `HELD_OUT_SEEDS=1000–1019`; no held-out seed was used.

## Verification commands actually run

| Command | Result |
|---|---|
| `pytest -q` | 243 passed, 1 skipped. Live opt-in environment variable was unset. |
| `python -m ruff check .` | Passed. |
| `python -m pyright sim\headless_runner.py sim\build_comparison_csv.py sim\tripinfo_to_metrics.py` | 0 errors. A repository-wide pyright invocation still reports existing errors outside these focused files. |
| `npm run lint` in `dashboard/` | Passed. |
| `npm test -- --run` in `dashboard/` | 11 test files, 35 tests passed. |
| `npm run build` in `dashboard/` | TypeScript check and Vite production build passed. |
| `docker compose config --quiet` | Passed; this validates configuration only, not service startup. |
| `docker compose up -d --build` | Failed because Docker Desktop Linux-engine API `/_ping` returned HTTP 500. |
| `docker info --format '{{.ServerVersion}}'` | Failed with the Docker API response reproduced below. |
| `python sim\run_demand_scenario.py --seed 100 --scenario heavy --output-dir sim\output\d03-heavy-seed100 --additional-files sim\plans\yerevan_v0_webster.add.xml` | Real SUMO ran to 1,800 s and failed drain validation; exact counts below. |

The current successful 60-second run and the failed five-minute attempt used
these exact commands:

```powershell
python scripts/run_m1_live.py --live-seconds 60 --broker-kill-after 40 --realtime-delay 1 --broker-port 1884 --output-dir sim\output\r2-live-60s-20261201-f
python scripts/run_m1_live.py --live-seconds 60 --broker-kill-after 40 --realtime-delay 1 --broker-port 1884 --output-dir sim\output\r2-live-60s-20261201-h
python scripts/run_m1_live.py --live-seconds 300 --broker-kill-after 240 --realtime-delay 1 --broker-port 1884 --output-dir sim\output\r2-live-300s-20261201-g
```

The harness used local Mosquitto, FastAPI, Vite, and SUMO processes rather than
Docker. The first run passed; the second stopped during healthy-operation
reconciliation and did not reach broker shutdown.

The six 1,800-second experiment metadata files preserve inputs and parameters,
but not the original terminal command transcript. A reproducible command
pattern is documented in [status_D04.md](./status_D04.md); it is not represented
as verbatim command history.

## D04 experiment results and reproducibility

The current paired experiment set is
`sim/output/r2-experiment-round3/`, regenerated with:

```powershell
python sim\experiment_runner.py --policy both --scenario normal --seeds 100 101 102 --end 1800 --routes "sim/output/d04_seed{seed}/normal_seed{seed}.rou.xml" --output sim\output\r2-experiment-round3
```

Each fixed/VYRO pair uses the same route file for its seed. All six genuine
SUMO/libsumo runs completed at 1,800 seconds with 450 arrived trips, 0
teleports and 0 collisions. `run.json` records Python 3.11.9, SUMO/libsumo
1.28.0, Git revision `0b3d2b91ae0d2483131b7db0da2cef958a89d608`,
`git_worktree_clean: false`, rerun commands, dependency versions, source
SHA-256s, input hashes, tripinfo/summary hashes, and run-completion evidence.
The libsumo runtime package version is now correctly recorded as `SUMO 1.28.0`.
No held-out seeds were used.

The CSV columns `waiting` and `timeLoss` are means per arrived trip:

| Seed | Policy | Mean waiting (s) | Mean time loss (s) | Arrived |
|---:|---|---:|---:|---:|
| 100 | fixed | 13.2977778 | 32.3909778 | 450 |
| 100 | VYRO | 8.3000000 | 24.8002222 | 450 |
| 101 | fixed | 7.8977778 | 23.2686444 | 450 |
| 101 | VYRO | 9.8155556 | 24.7759778 | 450 |
| 102 | fixed | 6.3955556 | 23.7539333 | 450 |
| 102 | VYRO | 4.8577778 | 19.7445778 | 450 |

VYRO has lower waiting/time loss on seeds 100 and 102 and higher waiting/time
loss on seed 101; no uniform improvement is supported. Since each Yerevan
signal has only one configured green phase, these runs do not establish
adaptive selection between competing green phases.

The six `metrics.csv` SHA-256 values, in table order, are:

- fixed 100: `eef412ad1b2faa39d984eb1f87299f2233bb539d20d5df5d21bfffcbb68bd121`
- VYRO 100: `5b57cf57c04de334f2530ba41010aa864bf9fd7cbba5b3e3ff9617b0827761ca`
- fixed 101: `e0b1840f24835ceb4715ab0f6b12775a8719ef5e83c0992e7f2261e31135c43d`
- VYRO 101: `fa19a02de8f235cd2c12968662e374900384724d2e9d918e766b14b90ced75ff`
- fixed 102: `f7b60bbfe1c80ddefc50fcba2a876b111eba2800198ed2b65ac80cb2aa854a3e`
- VYRO 102: `f5c0c4a356bb3daa1d65393319eb41f3fae970335e60338b41d49bf1dda81732`

Earlier experiment directories remain preserved as historical evidence. The
automated repeated-seed test uses a fake runner; actual metric reproducibility
was separately checked on real SUMO runs.

## Current Round 2 live acceptance evidence

### Successful 60-second run

Exact command:

```powershell
python scripts/run_m1_live.py --live-seconds 60 --broker-kill-after 40 --realtime-delay 1 --broker-port 1884 --output-dir sim\output\r2-live-60s-20261201-f
```

Current final-code evidence directory:
`sim/output/r2-live-60s-20261201-h/`. The `-f` directory is an earlier
successful run retained as evidence.

| Metric | Result |
|---|---:|
| Healthy commands published | 333 |
| Applied acknowledgments/statuses before shutdown | 324 / 324 |
| Rejected, timed out, or failed during healthy operation | 0 |
| In flight at broker shutdown boundary | 9 |
| In-flight commands terminally timed out after shutdown | 9 |
| Post-shutdown publication failures persisted with IDs | 36 |
| Signals with applied acknowledgment | 9 / 9 |
| Signals with post-shutdown fixed-time fallback | 9 / 9 |
| Commands without terminal status / null command IDs | 0 / 0 |
| Bridge exit code | 0 |

`acknowledgement_statuses` contains 324 `applied`, nine post-loss `timeout`,
and 36 post-loss `publish_failed` rows; there are no null command IDs. The nine
commands in flight at the broker boundary received no fabricated
acknowledgments and later persisted their timeout statuses. Publication
failures are expected transport failures after intentional broker shutdown.
The output includes per-signal fallback timestamps after broker termination.

### Five-minute attempt failed; acceptance remains open

Exact command:

```powershell
python scripts/run_m1_live.py --live-seconds 300 --broker-kill-after 240 --realtime-delay 1 --broker-port 1884 --output-dir sim\output\r2-live-300s-20261201-g
```

The harness exited non-zero during the healthy-operation lifecycle gate, before
intentional broker shutdown. Its preserved database has 205 published
commands, 200 applied acknowledgments/statuses, and five final commands with
no acknowledgment or terminal status. The output log shows the bridge
connection being reset when the harness cleaned up after failure; it does not
isolate why those five commands lacked terminal records. Its final bridge
telemetry is at SUMO time 24 s, after which bridge-originated MQTT topics stop.
A standalone SUMO 1.28.0 diagnostic on the same network and route file, run
with `--end 300 --step-length 1`, exited successfully: 90 of 450 scheduled
trips arrived by time 296, and no tripinfo record had `arrival=-1`. Diagnostic
output is `sim/output/r2-live-diagnostic-20261202-a/tripinfo.xml`. This narrows
the evidence to the integrated TraCI/MQTT/runtime path but does not isolate a
root cause. It remains a genuine failure, not a pass, and the 300-second task
remains open.

The old 300-second run below is retained as historical baseline evidence. It
predates the lifecycle persistence/timestamp remediation and must not be used
as the current acceptance result.

## Historical 300-second live M1 evidence (pre-Round 2)

The harness ran 300 seconds of wall-clock-paced SUMO, killed its local broker
after 240 seconds, and configured a 5-second bridge command timeout. Evidence
is in `sim/output/m1-live-300s/`: backend, bridge, broker, and dashboard logs;
SQLite database; runtime broker config; and SUMO tripinfo. The shareable archive
contains a redacted backend log because the raw log contains the local MQTT
username. `.env` and `mosquitto/data/passwords` are not included.

| Signal ID | Decisions | Persisted commands | Applied ACKs | Rejected ACKs | Unmatched persisted commands | Timeout warnings in backend log | Bridge fallback lines |
|---|---:|---:|---:|---:|---:|---:|---:|
| 11144080253 | 173 | 173 | 172 | 0 | 1 | 0 | 1 |
| 11144080256 | 173 | 173 | 172 | 0 | 1 | 1 | 1 |
| 11144080257 | 173 | 173 | 172 | 0 | 1 | 1 | 1 |
| 11282037248 | 173 | 173 | 172 | 0 | 1 | 1 | 1 |
| 12133698754 | 173 | 173 | 172 | 0 | 1 | 1 | 1 |
| 12133698755 | 173 | 173 | 172 | 0 | 1 | 1 | 1 |
| 12133698756 | 173 | 173 | 172 | 0 | 1 | 1 | 1 |
| 12133698757 | 173 | 173 | 172 | 0 | 1 | 1 | 1 |
| 3835488429 | 172 | 172 | 172 | 0 | 0 | 1 | 1 |
| **Total** | **1,556** | **1,556** | **1,548** | **0** | **8** | **8** | **9** |

Additional database/log facts:

- `received_acknowledgments`: 1,548 rows; all `applied=1`; zero negative
  acknowledgments.
- `received_messages`: zero `valid=0` rows during this live run.
- `acknowledgement_statuses`: zero rows, despite eight backend timeout warning
  lines. The timeout warning IDs have no matching published-command or
  acknowledgment rows. The eight unmatched persisted command rows are a
  separate set; their per-signal distribution is shown above.
- The backend log contains 36 command-publication failures with MQTT return
  code 4 after broker loss, one MQTT disconnect event, and 765 stale-state
  skips. Stale-state skips are not counted as rejected commands.
- `bridge.log` contains one “returned to fixed-time program” line for each of
  the nine signal IDs.
- The local harness's pass condition waits for at least one applied ACK per
  signal before killing the broker; it does not assert that every command
  receives an ACK.

### Why the pytest live test was skipped

`sim/tests/test_sumo_mqtt_control_e2e.py` intentionally calls `pytest.skip`
unless `VYRO_RUN_MQTT_E2E=1`. The final full-suite command did not set that
variable, so the test skipped by design; the skip was not caused by missing
SUMO or Python dependencies. That pytest itself exercises one signal and one
command/ack round trip, not a five-minute nine-signal run.

The opt-in test was then executed separately against local Mosquitto on port
1884 with SUMO 1.28.0:

```powershell
VYRO_RUN_MQTT_E2E=1 pytest sim\tests\test_sumo_mqtt_control_e2e.py -q
```

Result: **1 passed**. The temporary broker was stopped after the test. This
does not replace the five-minute all-signal gate.

The successful current harness covers all nine signals and per-command
reconciliation during a 40-second healthy interval, then verifies post-loss
fallback for each signal. It is a 60-second native-process run, not the
five-minute Docker Compose gate; the configured five-minute native-process
attempt failed before broker shutdown. The one-signal opt-in pytest remains
distinct.

## Heavy-demand evidence

The heavy arrival interval is 1.333 seconds versus 2.0 seconds normal
(approximately 1.5× arrivals). The actual test-seed-100 run generated 676
trips and SUMO reached 1,800 seconds, but the queue did not clear:

| Metric at 1,800 s | Observed |
|---|---:|
| Loaded | 676 |
| Inserted | 512 |
| Running | 398 |
| Waiting for insertion | 164 |
| Ended | 114 |
| Teleports | 0 |
| Collisions | 0 |
| Tripinfo rows with `arrival >= 0` | 114 / 512 |
| Tripinfo rows with `arrival = -1` | 398 / 512 |

`run_demand_scenario.py` exited non-zero for failure to drain. Do not cite this
as a passing heavy scenario. Source artifacts remain under
`sim/output/d03-heavy-seed100/`.

The selected Yerevan extract has 516 edges and nine signal controllers;
`netcheck.py` reports 399/516 edges (77.3%) in the largest connected
component. Existing network notes identify clipped turn-restriction relations
and disconnected fringe roads. The heavy demand generator produced about 150
invalid-route/no-valid-route warnings. This is consistent with network or OD
coverage limitations but does not prove which warning caused each unfinished
trip. A defensible correction requires network-owner review and one of:
rebuilding the extract for a verified connected study area, repairing
turn-restriction/connectivity data from authoritative source data, or
restricting OD generation to validated connected edges. Each changes the
experiment scope and needs approval; no arbitrary replacement or demand
reduction was made.

## Docker Desktop blocker and administrator action

Observed Docker CLI error:

```text
request returned 500 Internal Server Error for API route and version http://%2F%2F.%2Fpipe%2FdockerDesktopLinuxEngine/v1.56/info, check if the server supports the requested API version
```

The Compose attempt also failed while pinging the Docker Desktop Linux engine
with HTTP 500. `docker compose config --quiet` succeeds because it does not
need a running daemon. The WSL/Virtual Machine Platform feature-enablement
attempt failed because the shell lacks elevation.

Required administrator action in elevated PowerShell:

```powershell
dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart
dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart
```

Reboot, then run:

```powershell
wsl --install --no-distribution
docker info
docker compose up -d --build
docker compose ps
```

Only after services start and their health/integration checks pass can
D04.08/D04.13 be closed. The existing Windows Mosquitto service occupies port
1883; Compose maps host access on 1884, while container-to-container MQTT uses
1883. Do not stop services or change safety constraints to work around the
blocker.

## Audit and release handling

- D03 and D04 task statuses, test files, and per-task commands are in the two
  linked status documents.
- No tag was created. No push or merge was performed.
- No GitHub issue IDs were created for D03.13 gaps; the missing issue record is
  itself an incomplete plan criterion.
- The local evidence bundle contains experiment CSVs/metadata, route inputs,
  configuration snapshots, hashes, M1 logs/database, per-signal summary, and
  heavy-run outputs. Review its manifest before attaching it to GitHub.
- No raw credentials are included in the bundle. The local raw backend log
  remains under ignored `sim/output/` and is not included unredacted.
