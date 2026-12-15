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

Seed 102 was selected because it has both the lowest VYRO waiting time
(4.8578 s) and the lowest VYRO time loss (19.7446 s) among the completed
five-seed normal D07 matrix. It improves fixed time in both KPIs:

| KPI | Fixed | VYRO | VYRO change |
| --- | ---: | ---: | ---: |
| Waiting (s) | 6.3956 | 4.8578 | -24.0% |
| Time loss (s) | 23.7539 | 19.7446 | -16.9% |

The demo is 600 simulation seconds and uses the normal 2.0-second trip period.
It generates `sim/output/mvp-normal-seed102.rou.xml` at startup. Seed 102 is
one of the reserved tuning seeds and is not held out.
