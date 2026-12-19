# SUMO simulation

P1 owns SUMO networks, analysis, TraCI, and map exports in `sim/`. The repository
contains three Yerevan candidate networks and their OSM extracts under
`sim/osm/yerevan/`. The selected Barekamutyun/Kievyan candidate has been
reconverted from its checked-in OSM extract as `sim/net/yerevan_v0.net.xml`.
This is a pilot network generated from OpenStreetMap, not a survey-grade or
calibrated model.

## Headless TraCI smoke test

```powershell
$env:SUMO_HOME = "C:\Program Files (x86)\SUMO"
python sim\hello_traci.py
```

The script uses SUMO's bundled `tools/game/cross` example, advances 100
one-second steps, and prints active vehicle positions. It does not use a
Yerevan network.

## Netconvert

This command was checked against installed SUMO 1.28.0 `netconvert --help`:

```powershell
New-Item -ItemType Directory -Force sim\net | Out-Null
netconvert --osm-files sim\osm\yerevan\barekamutyun_kievyan_bbox.osm.xml `
  --output-file sim\net\yerevan_v0.net.xml --tls.guess --geometry.remove
```

The output contains 516 edges and 9 signal controllers. `--geometry.remove`
reduces unnecessary geometry segmentation. Do not add `--junctions.join` for
this extract: a checked run merged nearby signalized junctions, reducing the
controller count from 9 to 3 and the largest connected component from 77.3% to
75.5%. The selected OSM extract also has clipped turn-restriction relations and
disconnected fringe roads. SUMO's `netcheck.py` reports 399/516 edges in its
largest connected component (77.3%); `--ignore-connections` reports 90.3%.
These are limitations of the extract, not issues that can safely be fixed by
inventing turns or deleting roads. Route generation below validates connectivity
for every generated smoke-test trip.

The guessed signal programs are synthetic: each has 81 seconds green, 4 yellow,
and 5 all-red. Each current controller protects two opposing straight-through
movements. These timings are for software smoke tests only, not observed
Yerevan signal plans.

## Candidate screening

Run `python sim\rank_nets.py` to recompute the structural summary and write
`sim\area_report.md` from the checked-in candidates. The metric counts connected
lane transitions and lanes with no outgoing transition; a terminal lane is a
review indicator, not automatically a network defect.

## Fixed-time plan

`generate_fixed_time_plan.py` reads static programs through sumolib and writes
a SUMO additional XML file without modifying the source network. Each pure
green phase requires demand data keyed by traffic-light ID, program ID, and
phase index. Yellow and all-red phases are copied unchanged; infeasible
minimum-green and clearance constraints fail explicitly.

The checked-in Webster plan for the canonical `sim/net/yerevan_v0.net.xml`
uses the synthetic placeholder demand records in
`sim/plans/yerevan_v0_webster_demands.json`. These are for exercising the
pipeline only; each signal uses 900 veh/h, not measured or calibrated traffic
flow. To derive measured approach-entry flows from vehicle-state messages
persisted during a normal run, select the run's UTC start time and 900-second
demand window:

```powershell
python sim\webster_demands_from_sqlite.py `
  --database path\to\vyro_messages.db `
  --signals sim\signals.json `
  --start 2026-12-03T10:00:00Z `
  --duration-s 900 `
  --output sim\output\normal_webster_demands.json
```

The script counts valid vehicle-state edge transitions into each configured
approach edge and converts the count to vehicles per hour. It reads the SQLite
database read-only. Multiple valid green phases require explicit
`phase_detectors` edge lists; the tool refuses to spread aggregate signal flow
across phases. Use the resulting demand file to generate the fixed-time plan:

```powershell
python sim\generate_fixed_time_plan.py `
  sim\net\yerevan_v0.net.xml `
  sim\output\normal_webster_demands.json `
  sim\output\normal_webster.add.xml `
  --no-seed
```

The checked-in demand records and generated plan remain synthetic placeholders
until regenerated from an accessible normal-run database. `--no-seed` keeps
measured flow values unchanged instead of applying the configured synthetic
seed variation. Pass the generated plan to the experiment runner explicitly
to use it as the fixed-time baseline:

```powershell
python sim\experiment_runner.py `
  --policy both `
  --scenario normal `
  --seeds 100 101 102 `
  --routes "sim\output\normal_seed{seed}.rou.xml" `
  --additional-files sim\output\normal_webster.add.xml `
  --output sim\output\normal-comparison
```

Replay persisted intersection snapshots through the estimator and controller
for one signal, writing the decisions to JSON:

```powershell
python sim\replay_sqlite_snapshots.py `
  --database path\to\vyro_messages.db `
  --signals sim\signals.json `
  --signal 11144080253 `
  --output sim\output\signal-11144080253-replay.json
```

Summarize SUMO tripinfo output as a one-row run-level CSV with:

```powershell
python sim\tripinfo_to_metrics.py sim\output\normal_seed100.tripinfo.xml `
  --output sim\output\metrics.csv
```

The CSV columns are `waiting`, `timeLoss`, `duration`, and `arrived`. The first
three are means over all trips in a complete run; `arrived` is their count.
Metric generation rejects missing or negative arrivals rather than averaging a
partial run.

Evaluate per-approach queue estimates against SUMO's independently counted
halted vehicles using a tuning seed:

```powershell
python sim\evaluate_queue_estimates.py `
  --network sim\net\yerevan_v0.net.xml `
  --routes results\tuning\routes\normal_seed100.rou.xml `
  --signals sim\signals.json `
  --seed 100 `
  --policy vyro `
  --end 1800 `
  --output results\tuning\queue-estimates\normal_vyro_seed100.csv
```

The CSV records the simulation time, signal, approach, estimated count, actual
count, and absolute error. Actual count is computed from vehicle speeds at or
below 0.1 m/s; it is only used by this `sim/` evaluation tool, never by the
controller. A zero error here confirms consistency with the simulated detector
count definition, not real-world sensor accuracy. The command accepts tuning
seeds only and refuses to overwrite an existing output file.

Load the additional file in SUMO with:

```powershell
sumo --net-file sim\net\yerevan_v0.net.xml `
  --additional-files sim\plans\yerevan_v0_webster.add.xml `
  --end 40 --no-step-log true
```

The additional file adds a `webster_0` static program for every signal. Select
that program at runtime with TraCI's `trafficlight.setProgram(tls_id,
"webster_0")`; the network's original program remains unchanged.

## Runner quick start

The complete script runner is documented in `scripts/README.md`. The frozen
MVP demo is 600 seconds on the normal scenario with VYRO policy and seed 102:

```powershell
scripts\start_mvp.ps1
```

The demo reads `sim/demo_mvp.json`, generates
`sim/output/mvp-startup/<run-id>/mvp-normal-seed102.rou.xml`, starts Docker Compose, and launches
the live SUMO bridge. Use the following for a direct headless matrix run:

```powershell
python sim\run_tuning_matrix.py `
  --seeds 100 101 102 103 104 105 106 107 108 109 `
  --scenarios normal `
  --output results\tuning
```

Use `python sim\experiment_runner.py --help` for policy, seed, route-template,
and output options for a single run or paired fixed/VYRO matrix.
Heavy-demand support is deferred until after MVP acceptance as recorded in
`docs/MVP_SCOPE_DECISION.md`; the normal matrix above is the MVP requirement.

SUMO/TraCI APIs are inspected from the installed distribution before use. The
`sim` Python extra includes sumolib, TraCI, and pyproj for geographic projection
conversion.

## TraCI to MQTT

The bridge publishes observed vehicle positions, speed, and heading to
`vyro/v1/vehicle/state` and publishes one `IntersectionState` per configured
signal to `vyro/v1/intersection/state` on each simulation step. Intersection
states include the active phase, elapsed phase time, and per-approach
`detector_counts` summed from the configured incoming lanes' last-step vehicle
counts. Vehicle states carry the optional current `edge_id` for network-aware
position validation and dashboard edge-speed observations; internal junction
edges omit it. The schema's UTC field is named `timestamp`. Vehicle positions are
converted from SUMO x/y coordinates through the network's declared projection
with `sumolib.Net.convertXY2LonLat`. That conversion applies the network's
`netOffset`, so pass TraCI's network-local x/y directly without adjusting the
offset again. It does not interpolate bounding boxes or expose hidden simulator
state.

The bridge also publishes rolling metrics to `vyro/v1/metrics/snapshot`. If no
valid signal command is received for 30 seconds (configurable with
`--command-timeout` or `VYRO_COMMAND_TIMEOUT_SECONDS`), a signal changed by a
valid command returns to the fixed-time program that was active when the bridge
started. MQTT connection attempts are asynchronous, so SUMO continues on its
fixed-time programs if the broker is stopped or unavailable; a later reconnect
resumes command reception.

The backend runs the configured controller for its controlled signal set,
records each decision with per-green-phase pressure, and broadcasts it to the
dashboard over WebSocket with event topic `vyro/v1/controller/decision`. This
is not an MQTT publication. The controller tracks queued wait
per green phase and initiates the configured yellow/all-red sequence when a
phase reaches its 120-second default maximum green. The live configuration
adapter accepts per-signal `max_wait_s` and `max_green_s` overrides.

Replay persisted, valid intersection snapshots for one configured signal
through the estimator and controller without starting SUMO or MQTT:

```powershell
python sim\replay_sqlite_snapshots.py path\to\backend.sqlite signal-id `
  --output sim\output\replay.jsonl
```

The replay reads `received_messages` in recorded order, skips invalid and
other-signal rows, and emits one JSONL record per replayed snapshot.

```powershell
$env:SUMO_HOME = "C:\Program Files (x86)\SUMO"
python sim\sumo_mqtt_bridge.py `
  sim\osm\yerevan\barekamutyun_kievyan.net.xml `
  path\to\routes.rou.xml
```

The bridge subscribes to `vyro/v1/controller/command` and validates each
`signal_id`/`phase` against the exported program and its configured clearance
sequence before calling TraCI `setPhase`/`setPhaseDuration`. Commands that skip
yellow/all-red clearance or request unknown phases publish an acknowledgement
with `applied=false` and do not change the phase. Use
`--signals path\to\signals.json` to override the default configuration.

## Seeded 15-minute demand run

Run a repeatable, synthetic normal-demand scenario with a chosen seed:

```powershell
python sim\run_demand_scenario.py --seed 23
```

The heavy synthetic profile is deferred and is not part of MVP acceptance. For
post-MVP diagnostic work only, it can currently be invoked with:

```powershell
python sim\run_demand_scenario.py --seed 23 --scenario heavy
```

The scenario generates one trip every two seconds for 900 seconds, using the
seed for both route generation and SUMO. It disables teleporting and allows a
further 900 seconds for vehicles to clear. The runner fails if vehicles remain,
trips are unfinished, or SUMO reports teleports or collisions. Outputs are
written under ignored `sim/output/`. This is a deterministic synthetic load
test, not measured or calibrated traffic demand.

With the broker and backend running via `docker compose up -d --build`, start
the dashboard with `npm run dev` from `dashboard/`, then publish actual TraCI
positions:

```powershell
$env:SUMO_HOME = "C:\Program Files (x86)\SUMO"
$env:MQTT_HOST = "127.0.0.1"
$env:MQTT_PORT = "1884"
$env:MQTT_USERNAME = "your-user"
$env:MQTT_PASSWORD = "your-password"
python sim\sumo_mqtt_bridge.py `
  sim\net\yerevan_v0.net.xml `
  sim\output\normal_seed23.rou.xml
```

MQTT connection attempts are asynchronous; SUMO continues on its fixed-time
programs if the broker is unavailable, and command reception resumes after a
reconnect. The route file and SUMO run outputs are ignored by Git.

### Live one-signal command/ack test

With a local MQTT broker running, verify the complete backend command ->
bridge -> TraCI phase application -> backend acknowledgement path against the
canonical network:

```powershell
$env:SUMO_HOME = "C:\Program Files (x86)\SUMO"
$env:MQTT_HOST = "127.0.0.1"
$env:MQTT_PORT = "1884"
$env:VYRO_RUN_MQTT_E2E = "1"
python -m pytest sim\tests\test_sumo_mqtt_control_e2e.py -q
```

Set `MQTT_USERNAME` and `MQTT_PASSWORD` together if the broker requires
authentication. The test uses an empty route set and commands only a phase
listed in `sim/signals.json`; the default signal is
`11144080253` (currently valid phase 0). Override the signal with
`VYRO_MQTT_E2E_SIGNAL` only if it exists in both the network and signal config.
The test is skipped unless explicitly enabled.

The dashboard's `yerevan_network.geojson` is exported from this same canonical
network with:

```powershell
python sim\export_geojson.py sim\net\yerevan_v0.net.xml `
  dashboard\public\yerevan_network.geojson
```

It includes road geometries and the 9 signal locations. The source OSM data is
© OpenStreetMap contributors (ODbL).

## Signal configuration export

Export the canonical network's signal phases and controlled approaches/lanes:

```powershell
python sim\export_signals.py sim\net\yerevan_v0.net.xml sim\signals.json
```

## Controller decision latency

Measure one `decide()` call per configured signal in a full sweep. The benchmark
uses the canonical signal configuration and one synthetic queued vehicle per
configured detector; it does not start SUMO, MQTT, or the backend.

```powershell
$env:PYTHONPATH = "controller\src"
python sim\benchmark_decide.py --iterations 2000 --warmup-iterations 200
```

The JSON report includes p50, p95, and maximum sweep latency plus Python and
host details. It exits unsuccessfully if the maximum is not strictly below
100 ms; override the gate with `--threshold-ms` only for a separately specified
acceptance threshold. The current development host measured p50 0.4175 ms,
p95 0.6700 ms, and max 4.3552 ms over 2,000 iterations after 200 warmups for
nine signals. This is not the presentation machine; run the command there
before claiming its D09.06 gate is passed.
