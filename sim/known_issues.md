# Known simulation issues

## Yerevan pilot network reachability

The canonical `sim/net/yerevan_v0.net.xml` is a pilot network generated from a
clipped OpenStreetMap extract, not a calibrated or fully connected traffic
model. Existing screening found 399/516 edges (77.3%) in the largest connected
component. `randomTrips.py --validate` may sample unreachable edge pairs and
emit routing warnings while retrying.

Observed with the seeded 15-minute normal-demand run (`--seed 23`, SUMO 1.28.0):

- Route generation emitted 87 warnings each for unreachable mandatory edges,
  missing connections, and invalid sampled routes. It still produced all 450
  requested trips after validation/retries.
- With teleporting disabled, all 450 vehicles inserted and arrived; there were
  0 teleports and 0 collisions. Demand ended at 900 seconds and the last
  vehicle arrived at 1145 seconds during the 900-second drain allowance.
- This verifies the selected seed and synthetic demand profile only. It does
  not establish real-world traffic volumes, network-wide connectivity, or
  deadlock-free behavior for every seed.

The 1.5x heavy profile remains unresolved. The recorded seed-100 run loaded
676 trips but inserted only 512 by the 1,800-second horizon; 398 were still
running, 164 were waiting, and only 114 had ended. The run reported zero
teleports and collisions, but it did not drain and must not be treated as a
pass. Keep the 1.5x demand unchanged while repairing the route/network issue,
then rerun the full scenario with the completion validator.


## Normal seed 100 and measured timing

The normal 900 s demand window and 1,800 s horizon drain for seeds
100 through 109 on the frozen plan. The separate 30 s measured-flow
fixed plan exposed a deadlock at priority junction 629916541. All 450
route sequences have valid connections. Vehicles 300 and 317 teleported
at SUMO second 965 and 266 at 967. Left-turn holding lengths of 4.09 m
and 3.44 m leave vehicles inside the conflict area. The next signal on
23635021#3 is 0.12 m away. The blockage persisted through green windows.
Turning off teleportation left 104 vehicles unfinished.

The unmodified netconvert round trip reproduced all three teleports.
The review candidate places both left-turn waits before entry. All 20
paired-policy cells drained using the same routes and measured plan.
Retain the failed control. The corrected network remains isolated pending
geometry and methodology review. See [candidate checks](../docs/candidate-checks.md).
