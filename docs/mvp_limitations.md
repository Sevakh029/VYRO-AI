# MVP limitations

**Evidence status:** The official `results/mvp/` directory is not present in this
checkout. Final MVP KPIs and claims therefore remain unverified; this note does
not treat tuning or archived dashboard data as final evaluation evidence.

## Results and seed policy

- The baseline is the fixed-time policy; VYRO is the controller under test.
  Available normal-demand tuning uses synthetic 900 veh/h demand, not measured
  or calibrated Yerevan traffic ([sim/README.md](../sim/README.md)).
- The completed normal tuning matrix uses seeds 100-109. It is tuning evidence,
  not the missing final `results/mvp/` evaluation
  ([tuning_D07.md](./tuning_D07.md)).
- The checked-in dashboard CSV contains only normal-scenario rows for seeds
  100-102. It is an archived sample, not the complete fixed/VYRO ×
  normal/heavy × seeds 100-109 result set. Dashboard labels now reflect loaded
  rows; no final comparison can be claimed until the official result set exists.
- Seeds 1000-1019 are held out and must not be used for tuning or demos. The
  50 available run manifests inspected for this audit did not use them; keep
  them reserved for final evaluation.
- Heavy demand is deferred by the MVP scope decision. Prior heavy runs did not
  drain safely and must not be reported as passing
  ([MVP_SCOPE_DECISION.md](./MVP_SCOPE_DECISION.md),
  [D03_13_defect_register.md](./D03_13_defect_register.md)).

## System and interpretation limits

- The Yerevan OSM pilot is not calibrated for real traffic, and each configured
  signal has only one valid green phase. Results do not demonstrate real-world
  gains or adaptive selection among competing movements
  ([needs_sumo.md](./needs_sumo.md), [algorithms.md](./algorithms.md)).
- Queue-estimator comparison against SUMO checks simulator count semantics;
  it does not establish accuracy from real roadside sensors
  ([tuning_D07.md](./tuning_D07.md)).
- Controller latency was measured on the development host only. The
  presentation-machine check is still outstanding
  ([status_P2.md](./status_P2.md)).

Do not publish final KPI claims, heavy-scenario success, real-world traffic
benefits, or presentation-machine performance until their required evidence is
available and reviewed.
