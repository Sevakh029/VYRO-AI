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
- no live Docker five-minute all-signal run or broker-kill run is claimed.

The downloadable evidence archive is a local session artifact, not committed to
the repository. Attach it to the eventual GitHub review manually if desired.
Its live backend log has local MQTT username strings redacted; `.env` and
Mosquitto password files are excluded. The source experiments and original logs
remain in ignored `sim/output/`.

## Executive decision

**D03 and D04 are not fully complete. Do not tag v0.2, push, merge, or declare
M1 complete.** The 300-second local process integration demonstrated the
all-signal path and fixed-time fallback, but:

1. Docker Compose model validation passes while Docker Desktop's Linux engine
   cannot start, so D04.08 and the Docker requirement in D04.13 are blocked.
2. The live database has eight persisted commands without matching
   acknowledgments; the backend log contains eight timeout warnings and 36
   MQTT publication failures after broker loss.
3. Timeout warnings are not persisted to the SQLite `acknowledgement_statuses`
   table (zero rows). The logged timeout command IDs do not match persisted
   `published_commands` rows.
4. The real 1.5× heavy-demand run did not drain by 1,800 seconds.
5. D03.09 lacks a Yerevan-network geofence; D03.12 road-speed colouring and
   legend are absent. D03.10 and D03.11 remain only partially verified.
6. No D03.13 issue IDs or complete D03.13 defect log were created. As a result,
   the D04.03/.06/.07/.11 “fix bugs from D03.13 log” completion claims cannot
   be mapped to an authoritative list.
7. The plan calls seeds 100–102 tuning seeds, but repository policy reserves
   them as `TEST_SEEDS`. They were used only as test/evaluation seeds; no
   `HELD_OUT_SEEDS` (1000–1019) were used.

## Verification commands actually run

| Command | Result |
|---|---|
| `python -m pytest -q` | 215 passed, 1 skipped. Ran with SUMO installed and the live opt-in environment variable unset. |
| `python -m ruff check .` | Passed. |
| `python -m pyright sim\headless_runner.py sim\build_comparison_csv.py sim\tripinfo_to_metrics.py` | 0 errors. A repository-wide pyright invocation still reports existing errors outside these focused files. |
| `npm run lint` in `dashboard/` | Passed. |
| `npm test -- --run` in `dashboard/` | 8 test files, 29 tests passed. |
| `npm run build` in `dashboard/` | TypeScript check and Vite production build passed. |
| `docker compose config --quiet` | Passed; this validates configuration only, not service startup. |
| `docker compose up -d --build` | Failed because Docker Desktop Linux-engine API `/_ping` returned HTTP 500. |
| `docker info --format '{{.ServerVersion}}'` | Failed with the Docker API response reproduced below. |
| `python sim\run_demand_scenario.py --seed 100 --scenario heavy --output-dir sim\output\d03-heavy-seed100 --additional-files sim\plans\yerevan_v0_webster.add.xml` | Real SUMO ran to 1,800 s and failed drain validation; exact counts below. |

The following is the effective M1 harness invocation reconstructed from the
saved run parameters; the original shell invocation line was not retained:

```powershell
python scripts/run_m1_live.py --live-seconds 300 --broker-kill-after 240 --realtime-delay 1 --broker-port 1884
```

The harness used local Mosquitto, FastAPI, Vite, and SUMO processes rather than
Docker. A separate 60-second run exercised the dashboard `/api` proxy.

The six 1,800-second experiment metadata files preserve inputs and parameters,
but not the original terminal command transcript. A reproducible command
pattern is documented in [status_D04.md](./status_D04.md); it is not represented
as verbatim command history.

## D04 experiment results and reproducibility

All six CSVs are real tripinfo-derived SUMO/libsumo results. Each run recorded
450 arrived trips and ended at 1,800 seconds. `waiting` and `timeLoss` are
means per arrived trip.

| Seed | Policy | Mean waiting (s) | Mean time loss (s) | Arrived |
|---:|---|---:|---:|---:|
| 100 | fixed | 13.2977778 | 32.3909778 | 450 |
| 100 | VYRO | 13.9511111 | 32.7828000 | 450 |
| 101 | fixed | 7.8977778 | 23.2686444 | 450 |
| 101 | VYRO | 5.6177778 | 20.4801111 | 450 |
| 102 | fixed | 6.3955556 | 23.7539333 | 450 |
| 102 | VYRO | 7.0622222 | 24.0593111 | 450 |

VYRO has lower waiting/time loss on seed 101 and higher values on seeds 100 and
102; no uniform improvement is supported. Since each signal has only one
configured valid green phase, these runs do not establish adaptive selection
between competing green phases.

For repeated seed 100, both fixed CSVs have SHA-256
`eef412ad1b2faa39d984eb1f87299f2233bb539d20d5df5d21bfffcbb68bd121`; both
VYRO CSVs have SHA-256
`533e64d38b432e9bac4210d9bca6a7e029441077a19bb4d233259d9adf5be2ef`.
The generated route files differ bytewise because their generated comments
contain different timestamps and output paths; only the metric CSV identity is
claimed. The automated test named
`test_repeated_fixed_seed_metrics_are_identical` uses a fake runner, so the
real repeat is additional manual/runtime evidence.

The `run.json` files record Git revision
`2515b1bdfd3ed385bb11e5fddf05248402a367f4` and
`git_worktree_clean: false`. Thus the recorded revision does not alone identify
all source changes used in the run.

## 300-second live M1 evidence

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

The separate real harness covers more of the plan: all nine signals, live
SUMO/MQTT/backend/dashboard processes, applied acknowledgments, a 240-second
broker kill, and fallback for all nine. It is not a complete substitute for
the skipped test or D04.13 acceptance because it is a different manually
executed harness, does not run inside Docker Compose, does not establish
per-command ACK completeness, and exposes the timeout/database traceability
gap above.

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
