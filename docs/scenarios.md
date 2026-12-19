# MVP Simulation Scenario

Status: normal demand is mandatory for MVP. Heavy demand is deferred until
after MVP acceptance by [MVP_SCOPE_DECISION.md](MVP_SCOPE_DECISION.md).

This document describes the canonical normal-demand scenario and its
reproducible experiment inputs. Heavy-demand implementation and its experiment
matrix are not MVP acceptance requirements.

## Normal scenario inputs

Normal MVP experiment runs use these inputs unless a command explicitly says
otherwise:

| Input | Frozen file or value |
| --- | --- |
| Canonical network | `sim/net/yerevan_v0.net.xml` |
| Signal configuration | `sim/signals.json` |
| Fixed-time baseline | `sim/plans/yerevan_v0_webster.add.xml` |
| Synthetic Webster demand records | `sim/plans/yerevan_v0_webster_demands.json` |
| Demand window | 900 seconds |
| Simulation horizon | 1800 seconds, including 900 seconds for draining |
| Policies | `fixed` and `vyro` |
| Route seed source | `TUNING_SEEDS = (100, 101, 102, 103, 104, 105, 106, 107, 108, 109)` |

The canonical fixed-time baseline is the checked-in synthetic Webster plan.
It is for software comparison and smoke testing, not a measured Yerevan plan.
Do not substitute a different network or additional file in a frozen
matrix without naming and reviewing the change.

The route-generation and SUMO processes both receive the same scenario seed.
The SUMO route file names and completion evidence identify the seed and
scenario so that a run cannot be mistaken for another matrix cell.

## Normal scenario

| Property | Frozen value |
| --- | --- |
| Name | `normal` |
| Route period | 2.0 seconds |
| Demand duration | 900 seconds |
| Route file template | `results/tuning/routes/normal_seed{seed}.rou.xml` |
| Synthetic demand-run output prefix | `sim/output/normal_seed{seed}` |
| Tuning seeds | 100-104 for the D07 baseline; 100-109 for the final tune |
| Required fixed/VYRO matrix seeds | 100-109 |

Normal route generation uses:

```powershell
python sim/run_tuning_matrix.py --seeds 100 101 102 103 104 105 106 107 108 109 --scenarios normal
```

For a standalone demand run:

```powershell
python sim/run_demand_scenario.py --scenario normal --seed 100 --output-dir sim/output/demand-normal-seed100 --additional-files sim/plans/yerevan_v0_webster.add.xml
```

## Deferred heavy-demand scenario

The simulation tools may retain diagnostic heavy-demand options, but heavy
demand, its 1.333-second trip period, and its experiment matrix are deferred
until after MVP acceptance. Do not treat missing heavy-demand evidence as an
MVP blocker or report diagnostic results as MVP acceptance evidence.

## Reproducible matrix

The normal fixed-versus-VYRO matrix is:

- one scenario: `normal`
- ten seeds: 100-109
- two policies: `fixed`, `vyro`
- 20 fixed/VYRO runs

Run the normal scenario with:

```powershell
python sim/run_tuning_matrix.py --seeds 100 101 102 103 104 105 106 107 108 109 --scenarios normal --output results/tuning
```

The experiment runner writes one directory per cell:

- `results/tuning/normal_fixed_seed100/`
- `results/tuning/normal_vyro_seed100/`

The pattern continues for seeds 101-109. The runner records source hashes,
input hashes, the git revision/worktree state, and route and completion
evidence in `run.json` and `completion.json`.

## Seed policy

Seeds 100-109 are the only tuning and MVP evaluation seeds.

- `TUNING_SEEDS` is `tuple(range(100, 110))`.
- `HELD_OUT_SEEDS` is `tuple(range(1000, 1020))`.
- Held-out seeds are reserved for the final post-MVP experiment.
- Held-out seeds must not be used for tuning, demos, or MVP evaluation.
- A run or result outside the approved seed sets must be labeled diagnostic,
  not final MVP evidence.

## Completion and evidence rules

A frozen scenario run is complete only when:

- all generated trips are inserted;
- all trips finish;
- tripinfo contains no unfinished or negative-arrival trips;
- the route set drains before the 1800-second horizon;
- SUMO reports zero teleports;
- SUMO reports zero collisions;
- the scenario, seed, network, route file, fixed plan, and policy are recorded;
- result CSVs and checksums are retained for any reported MVP numbers.

Never report or commit experiment numbers without their source CSV and
completion evidence.

## MVP 10-minute demo

The presentation demo uses the normal scenario, VYRO policy, and seed 102.
It is configured in `sim/demo_mvp.json` and started with
`scripts/start_mvp.ps1`.

Seed 102 is the approved tuning seed. Each launch uses a separate route and
tripinfo file under sim/output/mvp-startup. The 600-second presentation
generates 300 vehicles at a two-second period and ends with trips in progress.
Compare live arrivals over identical routes and observation windows.

The full comparison uses 900 seconds of demand and a drain period through
1800 seconds. Each policy and seed must finish all 450 trips. Use only
verified results/mvp/matrix.csv and aggregate.csv for these claims.

## Checking the presentation window

Generate the reference before starting the presentation. Use an empty
reference directory on the same revision and preserve it with the run.

~~~powershell
python sim/generate_demo_routes.py --output-dir results/demo-check
$routes = "results/demo-check/mvp-normal-seed102.rou.xml"
python sim/experiment_runner.py --policy vyro --scenario normal --seed 102 --routes $routes --end 1800 --output results/demo-check
~~~

After a full launch, set $run to the new startup evidence directory and
check run-info.json, the configured seed and plan, the smoke result and
the final bridge tick. Compare the completed trips with the stored window.

~~~powershell
python -m sim.verify_demo results/demo-check/normal_vyro_seed102 $routes "$run/mvp-normal-seed102.rou.xml" "$run/tripinfo.xml"
~~~

The verifier compares arrival, duration, waiting time and time loss per ID.
It cannot certify the host, presenter or release revision by itself.

## Measured-flow check

The frozen plan uses synthetic flow inputs. To measure approach entries
in simulation time, run normal seed 102 with one-second steps and save
SUMO FCD output. Keep this diagnostic outside the controller and live feeds.

~~~powershell
sumo -n sim/net/yerevan_v0.net.xml -r results/mvp/routes/normal_seed102.rou.xml --seed 102 --end 1800 --step-length 1 --time-to-teleport -1 --fcd-output results/demo-check/fcd.xml --summary-output results/demo-check/summary.xml
python -m sim.webster_demands_from_fcd results/demo-check/fcd.xml results/demo-check/flows.json
python sim/generate_fixed_time_plan.py sim/net/yerevan_v0.net.xml results/demo-check/flows.json results/demo-check/measured.add.xml --no-seed
python sim/experiment_runner.py --policy fixed --scenario normal --seed 100 --end 1800 --routes results/mvp/routes/normal_seed100.rou.xml --additional-files results/demo-check/measured.add.xml --output results/demo-check/measured
~~~

The measured candidate failed at priority junction 629916541 on seed 100.
Retain the failed result. A diagnostic using a 37-second minimum cycle
recovers the frozen timings because that minimum binds. This does not
establish approval for the constraint. Resolve the baseline with the
simulation and controller owners before release.
