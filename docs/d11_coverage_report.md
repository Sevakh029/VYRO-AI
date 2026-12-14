# D11 P2 test and coverage report

**Snapshot tested:** local `main`, commit `5193a07`
**Runtime:** Python 3.13.2 on Windows
**Status:** This is evidence for the current snapshot, not release-candidate sign-off.
The prerequisite D10.13 three-run demo gate remains unverified.

## Python test suite

The full configured Python suite collected 309 tests: **308 passed, 1 skipped**
in 33.20 seconds. The skipped case is
`sim/tests/test_sumo_mqtt_control_e2e.py`, which requires
`VYRO_RUN_MQTT_E2E=1`, SUMO, and a live broker. The run emitted 30 warnings,
including `ResourceWarning`s from installed `sumolib` geometry code.

The local Python invocation used:

```powershell
$env:PYTHONPATH = "controller/src;backend/src;sim"
python -m pytest --cov=controller/src/vyro_controller --cov=backend/src/vyro_backend --cov=sim --cov-report=term-missing
python -m coverage report --omit="sim/tests/*"
```

Coverage for production Python sources, omitting simulator test modules from
the aggregate:

| Scope | Statements | Missed | Coverage |
|---|---:|---:|---:|
| All measured production Python sources | 4,562 | 1,176 | 74% |
| Controller | 756 | 134 | 82% |
| Backend | 1,598 | 277 | 83% |

Controller modules with the lowest measured coverage were `decide.py` at 54%,
`safety.py` at 76%, and `types.py` at 78%. These are coverage observations,
not evidence of blocking defects; no coverage threshold was specified.

## Other checks

- Dashboard: 11 test files, 43 tests passed; production build succeeded.
- Ruff: `python -m ruff check .` passed.
- Python 3.11 and 3.12 were not installed on this machine; the local run used
  Python 3.13.2. CI's 3.11/3.12 matrix was not rerun here.

## D11.04 controller review

No controller test failed, and this run did not identify a blocking controller
bug. No controller code was changed. This does not substitute for checking
controller issues from the D10.01 presentation run or retesting after D10.13.
