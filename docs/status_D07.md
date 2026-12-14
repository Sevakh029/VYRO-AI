# D07 status

## D07.01 — Normal complete; heavy blocked

The normal-scenario tuning matrix was rerun with tuning seeds 100-104 for
fixed-time and VYRO policies. Ten completed runs and generated reports are
under the local, gitignored `results/tuning/` directory:

- `matrix.csv`
- `comparison.csv` and `aggregate.json`
- `losses.md`

Each run completed 1,800 seconds with 450 arrivals. Waiting mean ± std is
8.831 ± 2.774 s fixed and 6.580 ± 0.981 s VYRO; time-loss mean ± std is
25.973 ± 3.962 s fixed and 22.000 ± 1.167 s VYRO. The generated loss list
contains no normal seed-level waiting or time-loss losses for VYRO.

Heavy seeds 100-104 still lack complete tuning evidence because the prior heavy
run did not drain safely and reported teleports. No heavy result is inferred.

The expanded D08.05 normal matrix covers seeds 100-109 and supersedes the
seed-level conclusion above: it found VYRO losses on seeds 106 and 108. See
`docs/tuning_D07.md` and the local, gitignored
`results/tuning-d08-final/losses.md` for the follow-up.

## D07.02 — Implemented

`sim/compare_headless_live.py` compares same-scenario, same-policy, and same-seed
headless/live KPI CSVs. It rejects missing key pairs, validates finite metrics,
and emits a JSON pass/fail parity report.

## D07.03 — Implemented

The headless runner now falls back to TraCI when libsumo cannot load in the
installed SUMO environment. This removes a DLL/API split between the
experiment runner and live SUMO integration.

The parity report provides the command-delay and KPI comparison mechanism.
Live KPI execution is environment-dependent and must supply the live CSV
generated from the live tripinfo output.

## D07.04 — Initial normal losses reviewed; expanded losses recorded

The original seeds 100-104 matrix reported no seed where VYRO loses to fixed
time. The expanded seeds 100-109 normal matrix found losses on seeds 106 and
108. Heavy losses cannot be reviewed without complete heavy evidence. The
single valid green phase per signal provides no justified phase-weight or
spillback fix.

## D07.05 — No tuning change justified by available evidence

No controller weights or spillback term were changed. The D08.05 follow-up
tested an 81-second maximum-green cap against the original 120-second default
on the same seeds and routes; all 20 KPI rows were identical. The current
network has one valid green per signal, so phase weights and switching
penalties cannot resolve the observed losses. Heavy evidence remains
incomplete. This avoids speculative tuning and preserves all safety
constraints.

## D07.06 — Queue evaluation implemented and exercised

`sim/evaluate_queue_estimates.py` compares estimator output with independently
counted SUMO vehicles per approach and writes a CSV time series. The seed-100
normal VYRO run produced 1,800 samples for each of 18 approaches, with zero
mean absolute error. This validates simulation count semantics, not real sensor
accuracy. The CSV is
`results/tuning/queue-estimates/normal_vyro_seed100.csv`.
`controller/tests/test_import_boundaries.py` still passes, so the pure
controller remains free of simulator and ground-truth imports.
