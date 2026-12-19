# MVP limitations

## Results and seed policy

- Compare the ten paired tuning seeds 100 through 109 using a validated
  results/mvp archive. See the [verification instructions](../README.md).
- The routes are synthetic. At second 600 some trips have yet to finish.
  Live values describe a different population from the full-run means.
- Historical dashboard samples and D07 notes are not launch inputs.
  Preserve held-out seeds 1000 through 1019 for later evaluation.
- Local checks on a modified branch cannot certify a release candidate.
  Retain the patch, input hashes, logs and exact revision together.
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
