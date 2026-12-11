# D07 status

## D07.01 — Complete for the MVP normal scenario

The normal-scenario tuning matrix was executed with tuning seeds 100-104 for
fixed-time and VYRO policies. Ten completed runs are preserved under
`results/tuning-d07-final/`; the matrix, aggregate mean/std, and VYRO loss list
are:

- `matrix.csv`
- `aggregate.csv`
- `losses.md`

The MVP normal-scenario mean waiting time was 8.831 s fixed versus 7.929 s
VYRO. The mean time loss was 25.973 s fixed versus 23.208 s VYRO.

Heavy-demand tuning remains deferred by `docs/MVP_SCOPE_DECISION.md`.
`sim/run_tuning_matrix.py` supports approved heavy runs, but this repository
does not report a passing heavy result because the prior heavy route set did
not drain.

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
