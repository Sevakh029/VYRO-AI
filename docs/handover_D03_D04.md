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
- GitHub Actions run `46710154395`, job `142867096184`, passed Python
  3.11/3.12 and dashboard CI but Mosquitto exited 3 opening its config;
  artifact `15522700923` confirms the file and all ancestor permissions were
  readable/searchable;
- the runner installed Mosquitto `2.0.22-5build1`, matching Ubuntu Resolute.
  Its packaged AppArmor profile for `/usr/sbin/mosquitto`, if active on the
  runner, only permits config reads under `/etc/mosquitto`, making this the
  best-supported root-cause diagnosis. The current uncommitted fix stages the
  config and `0600` password file in allowed paths and collects profile/kernel
  diagnostics; the failed runner's kernel denial was not preserved, so remote
  verification is still required;
- formal team approval is still needed before treating normal-only operation as
  an approved scope reduction for the heavy-demand limitation.

Docker was subsequently restored and accepted locally through Compose. See
the Docker acceptance record below; the earlier Docker/WSL blocker is retained
as historical evidence only.

The downloadable evidence archive is a local session artifact, not committed to
the repository. Attach it to the eventual GitHub review manually if desired.
Its live backend log has local MQTT username strings redacted; `.env` and
Mosquitto password files are excluded. The source experiments and original logs
remain in ignored `sim/output/`.

## Executive decision

**D03 and D04 are not fully complete. Do not tag v0.2, push, merge, or declare
M1 complete.** The mandatory Docker gate now passes locally; remote CI and the
heavy-demand/scope decision remain open:

1. Two Docker Compose five-minute runs reached simulation time 300 and killed
   Mosquitto at time 240 (exit 137). Healthy command lifecycles reconciled
   2,385/2,385 (2,358 applied, 27 safety-rejected) and 2,376/2,376 (2,357
   applied, 19 safety-rejected). Both verified all nine fallbacks. Full
   command-ID/ack/status maps and sanitized logs are preserved under
   `sim/output/docker-m1-300s-pass2-round3/` and
   `sim/output/docker-m1-300s-pass3-round3/`.
2. The earlier failed Docker attempt exposed a harness boundary issue: graceful
   broker-stop latency classified nine post-disconnection failures as healthy.
   The stop-request boundary, immediate broker kill, and time-critical monitor
   now produce exact tick-240 failure injection; corrected runs had no healthy
   publication failures or timeouts.
3. Compose services were verified: Mosquitto/backend healthy, dashboard HTTP
   200 and scenario proxy operational. Valid MQTT credentials connected,
   invalid credentials were rejected, and the password file was readable by
   the active non-root Mosquitto process.
4. The native 60-second run reconciled all 351 healthy commands (all applied),
   persisted 45 post-loss publication failures, and verified fallback for all
   nine signals.
5. Two native 300-second runs killed the broker at simulation time 240 and
   reached time 300. They reconciled all 2,295 (2,268 applied, 27
   safety-rejected) and 2,223 (2,205 applied, 18 safety-rejected) healthy
   commands, with no missing acknowledgments/statuses or boundary commands.
   Each persisted 45 post-loss publication failures and verified fallback on
   all nine signals. These are not Docker acceptance.
6. The real 1.5× heavy-demand run did not drain by 1,800 seconds; its validator
   now rejects unfinished trips but the network/routing defect remains open.
7. Yerevan signals have one actual green phase each, so no genuine competing
   phase optimization is evidenced.
8. Earlier stalls correlated with SQLite queue pressure. Batched transactions
   reduced measured max queue waits from more than 15 seconds to 328/344 ms in
   native runs; Compose instrumentation measured 16,722 writes, with 45.638 ms
   average and 213.624 ms maximum queue wait in the repeat run.
9. CI compatibility, D03.09–D03.12, experiment provenance, and SQLite event
   timestamps have been remediated and tested; D03/D04 details are in the
   status docs/register. No issue IDs were created.
10. The missing TraCI version-metadata failure was resolved and run
    46710154395/job 142867096184 reached the live M1 step. It failed because
    Ubuntu Resolute's Mosquitto AppArmor profile, if active on the runner,
    restricts config reads to `/etc/mosquitto`; the targeted staging fix is
    uncommitted and requires a remote rerun. Artifact 15522700923 contains the
    POSIX access evidence.
11. `TUNING_SEEDS=100–109` and `HELD_OUT_SEEDS=1000–1019`; no held-out seed
   was used.

## Verification commands actually run

| Command | Result |
|---|---|
| `python -m pytest -q` | 258 passed, 1 opt-in test skipped; separately ran the opt-in live SUMO/MQTT test against the Compose broker: 1 passed. |
| `ruff check backend controller sim scripts` | Passed. |
| `python -m pyright sim\headless_runner.py sim\build_comparison_csv.py sim\tripinfo_to_metrics.py` | 0 errors. A repository-wide pyright invocation still reports existing errors outside these focused files. |
| `npm.cmd run lint` in `dashboard/` | Passed. |
| `npm.cmd test -- --run` in `dashboard/` | 11 test files, 38 tests passed. |
| `npm.cmd run build` in `dashboard/` | TypeScript check and Vite production build passed. |
| `npm.cmd audit` in `dashboard/` | Zero vulnerabilities. |
| `docker compose config --quiet` and `docker info --format '{{.ServerVersion}}'` | Passed. |
| `docker compose up -d --build --force-recreate backend dashboard` | Passed; Mosquitto/backend healthy, dashboard available. |
| Two `python scripts\run_m1_live.py --docker-services --live-seconds 300 --broker-kill-after 240 --realtime-delay 1 --output-dir ...` runs | Both reached 300, broker killed at 240, all nine fallbacks verified, full per-command status evidence saved. |
| `python sim\run_demand_scenario.py --seed 100 --scenario heavy --output-dir sim\output\d03-heavy-seed100 --additional-files sim\plans\yerevan_v0_webster.add.xml` | Real SUMO ran to 1,800 s and failed drain validation; exact counts below. |

The historical Round 2 runs used these exact commands:

```powershell
python scripts/run_m1_live.py --live-seconds 60 --broker-kill-after 40 --realtime-delay 1 --broker-port 1884 --output-dir sim\output\r2-live-60s-20261201-f
python scripts/run_m1_live.py --live-seconds 60 --broker-kill-after 40 --realtime-delay 1 --broker-port 1884 --output-dir sim\output\r2-live-60s-20261201-h
python scripts/run_m1_live.py --live-seconds 300 --broker-kill-after 240 --realtime-delay 1 --broker-port 1884 --output-dir sim\output\r2-live-300s-20261201-g
```

The Round 3 final-code commands were:

```powershell
python scripts\run_m1_live.py --live-seconds 60 --broker-kill-after 40 --output-dir sim\output\r3-final-60s-simkill40-20261201-173408
python scripts\run_m1_live.py --live-seconds 300 --broker-kill-after 240 --output-dir sim\output\r3-final-300s-simkill240-first-20261201-173541
python scripts\run_m1_live.py --live-seconds 300 --broker-kill-after 240 --output-dir sim\output\r3-final-300s-simkill240-repeat-20261201-174202
```

These runs used local authenticated Mosquitto, FastAPI, Vite, and SUMO
processes, not Docker. Earlier Round 2 failures and all final evidence remain
preserved under `sim/output/`.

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

## Round 3 native-process integrations (not Docker acceptance)

The original Round 2 failure at simulation time 24 seconds and intermediate
failures remain preserved. Earlier failures accumulated over 1,300 SQLite
writes and more than 15 seconds of queue wait while acknowledgment callbacks
continued to complete. The strongest supported root cause is SQLite writer
backlog from separate transactions per asynchronous record. The final logger
uses bounded batches of up to 64 writes with per-write savepoints and preserves
individual record/error semantics.

Final evidence:

- The 60-second run reached SUMO time 60 and killed the broker at time 40.
  It reconciled 351/351 healthy commands (all applied), had zero missing
  terminal statuses, persisted 45 post-loss publication failures, and verified
  fallback on all nine signals.
- The first 300-second run reached time 300 and killed the broker at time 240.
  It reconciled 2,295/2,295 healthy commands (2,268 applied, 27
  safety-rejected), with no shutdown-boundary commands, 45 post-loss
  publication failures, and fallback for all nine signals.
- The repeat 300-second run reached time 300 and killed the broker at time 240.
  It reconciled 2,223/2,223 healthy commands (2,205 applied, 18
  safety-rejected), with no shutdown-boundary commands, 45 post-loss
  publication failures, and fallback for all nine signals.

The maximum SQLite queue waits in the 300-second runs were 328 ms and 344 ms.
This supports the backlog diagnosis, though it does not prove that the earlier
one-off backend telemetry gap had no other contributing cause. These runs
used native Windows processes, not the mandatory Docker Compose environment.
Bridge instrumentation in the healthy period measured a maximum 18-command
snapshot, 31 ms per command application, 79 ms for a snapshot batch, 16 ms per
SUMO step, 47 ms for a TraCI query, and 16 ms for MQTT callbacks. The first
300-second run's maximum complete tick was 422 ms.

The dashboard now displays authoritative backend lifecycle events and uses
backend timeout configuration rather than a hardcoded 30-second timeout.
`cross-spawn@7.0.6` was a dev-only transitive dependency through ESLint; the
production dependency tree contains no copy. The lockfile resolves 7.1.2, and
`npm ci`/`npm audit` report zero vulnerabilities. Seed terminology is restored
to MVP tuning/evaluation seeds 100–109 and final held-out seeds 1000–1019;
none of the held-out seeds was used.

Run `46710154395`, job `142867096184`, passed Python/dashboard checks and
reached live M1. Its Mosquitto config was owner-readable (`0644`, UID/GID
1001) and every parent directory was searchable, but the broker exited 3.
Ubuntu Resolute's packaged Mosquitto AppArmor profile, if active on the runner,
permits config reads only under `/etc/mosquitto`, matching the workspace failure.
The local Docker container exposed no AppArmor profile/securityfs. The exact
remote kernel denial was not retained. The working-tree fix stages config
under `/etc/mosquitto/conf.d` and the password file under `/etc/mosquitto`
with mode `0600`, and adds failure-time profile/kernel evidence. It is not yet
remotely verified. The earlier run `46622484264` has no artifact, so its
original startup failure remains independently unresolved. Local SUMO 1.28.0
and sumolib 1.28.0 remain compatible; no held-out seed was used.

## Historical Round 2 live evidence

### Successful 60-second run

Exact command:

```powershell
python scripts/run_m1_live.py --live-seconds 60 --broker-kill-after 40 --realtime-delay 1 --broker-port 1884 --output-dir sim\output\r2-live-60s-20261201-f
```

Round 2 final-code evidence directory:
`sim/output/r2-live-60s-20261201-h/`. The `-f` directory is an earlier
successful run retained as historical evidence.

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

This historical 60-second harness run covers all nine signals and the
40-second healthy interval, then verifies post-loss fallback for each signal.
The Round 3 runs above supersede it for per-command reconciliation. The
one-signal opt-in pytest remains distinct from both.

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

## Historical Docker Desktop blocker (resolved)

The following blocker and requested administrator action are retained for
audit history. The user subsequently enabled virtualization, installed WSL 2,
and restored Docker Desktop's Linux engine; the current Compose gate passed.

Observed Docker CLI error:

```text
request returned 500 Internal Server Error for API route and version http://%2F%2F.%2Fpipe%2FdockerDesktopLinuxEngine/v1.56/info, check if the server supports the requested API version
```

The Compose attempt also failed while pinging the Docker Desktop Linux engine
with HTTP 500. `docker compose config --quiet` succeeds because it does not
need a running daemon. At the earlier audit cut, `wsl --status` reported that WSL was not installed.
The previously requested action was:

```powershell
wsl --install
```

The environment limitation is now resolved; no administrator action remains.
The following commands now succeed and are recorded in the current acceptance:

```powershell
docker info
docker compose up -d --build
docker compose ps
```

The existing Windows Mosquitto service occupies port 1883; Compose maps host
access on 1884, while container-to-container MQTT uses 1883. No host service
was stopped and no safety constraint was changed.

## Current Docker Compose acceptance

The two accepted runs were invoked on `fix/d03-d04-remediation` with:

```powershell
python scripts\run_m1_live.py --docker-services --live-seconds 300 --broker-kill-after 240 --realtime-delay 1 --output-dir sim\output\docker-m1-300s-pass2-round3
python scripts\run_m1_live.py --docker-services --live-seconds 300 --broker-kill-after 240 --realtime-delay 1 --output-dir sim\output\docker-m1-300s-pass3-round3
```

Both reached exactly simulation time 300 and killed the Compose Mosquitto
container at simulation tick 240 (exit code 137). All nine signals entered
fixed-time fallback. The per-run `command_lifecycle_reconciliation.json`
files scope command, acknowledgment, and terminal-status IDs to the exact run
window. Sanitized service logs and process evidence are in the same directories.
The repeat's SQLite instrumentation recorded 16,722 writes, 45.638 ms average
and 213.624 ms maximum queue wait. The initial false-failure attempt is
preserved under `sim/output/docker-m1-300s-run1-round3/` and is not counted as
an acceptance run.

See [status_D04.md](./status_D04.md) for per-run command counts, safety
rejections, service health, tests, and remaining gates. Docker acceptance
passes; the remote CI failure and heavy-demand/scope decision still prevent
declaring M1 complete.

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
