# D07.01 Normal tuning comparison

## Evidence

Source run: `results/tuning/comparison.csv`

The first tuning run used the MVP tuning seeds 100-104 for a normal
1,800-second scenario. It contains 450 arrived trips for every fixed and VYRO
run.

| Policy | Waiting mean (s) | Waiting std (s) | Time loss mean (s) | Time loss std (s) |
| --- | ---: | ---: | ---: | ---: |
| Fixed | 8.8311 | 2.7736 | 25.9731 | 3.9621 |
| VYRO | 7.9293 | 2.3332 | 23.2081 | 2.7623 |

The aggregate is generated from per-run `metrics.csv` and `run.json` evidence;
the generator refuses missing metrics or mismatched run metadata. The current
Yerevan network has only one legitimate green phase per signal, so the adaptive
VYRO result does not demonstrate selection among competing green phases.

## D08.02 MVP demo selection

The 10-minute presentation demo uses the normal scenario, VYRO policy, and seed
102, frozen in `sim/demo_mvp.json`. Seed 102 has the lowest VYRO waiting time
and the lowest VYRO time loss in the completed five-seed normal matrix:

| Seed | Fixed waiting | VYRO waiting | Fixed time loss | VYRO time loss |
| ---: | ---: | ---: | ---: | ---: |
| 102 | 6.3956 s | 4.8578 s | 23.7539 s | 19.7446 s |

The demo duration is 600 simulation seconds. `scripts/start_mvp.ps1` generates
the normal 2-second-period route set for seed 102 and starts the live bridge at
real-time speed.

## Heavy scenario

Heavy seeds 100-104 were attempted, but SUMO reported teleports and the heavy
run was not retained as complete tuning evidence. This follows the plan-permitted
normal-only scope when the heavy scenario cannot drain safely. No heavy metrics
were typed or inferred.

## D07.04 loss review

No complete heavy comparison is available. In the normal matrix, VYRO had lower
aggregate waiting and time loss, but seed-level analysis is required before
changing controller weights: any fix must remain confined to tuning seeds
100-109 and must preserve the minimum-green, clearance, and ground-truth guard.

# D07.02 Live/headless parity

A reusable parity command compares the exact live bridge `tripinfo.xml` with the
matching headless run's `metrics.csv`:

```powershell
python sim\measure_live_headless_parity.py `
  --headless-metrics sim\output\d07-tuning-normal\normal_vyro_seed100\metrics.csv `
  --live-tripinfo sim\output\<live-evidence>\tripinfo.xml `
  --output sim\output\<live-evidence>\parity.json
```

The live run is parameterized by `--seed` and `--policy` in
`scripts/run_m1_live.py`. The default remains seed 100 and policy `vyro`.
Parity rejects any difference in waiting, time loss, duration, or arrived-trip
count beyond the configured absolute tolerance.

Status: the parity implementation and tests are complete. A live comparison for
seed 100 was not executed in this session because Docker and Mosquitto are not
available from the current shell. It is not recorded as passed based on unit
evidence alone.

# D07.03 Parity fixes

The live and headless controllers now use `getSpentDuration()` for elapsed green
phase time instead of independently deriving it from phase duration and next
switch. Both runners advance one SUMO step before reading state and deciding.
Headless and live command application retain the same positive `hold_s` and
safety validation semantics.
