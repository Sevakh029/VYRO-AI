# VYRO Controller

This directory owns the pure-Python `vyro_controller` library. Its core API must not import
MQTT, FastAPI, SUMO, TraCI, file I/O, or simulator ground-truth data.

## Setup

From the repository root:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

Install the optional ML training dependency before using the SUMO training tool:

```powershell
python -m pip install -e ".[ml]"
```

## Phase status

- **Phase 0:** repository skeleton and test tooling.
- **Day 1 P2:** Python dependencies, Webster/max-pressure reading notes, and toy-flow tests.
- **Controller contract:** `SystemState` matches `IntersectionState`; pressure actions
  are translated to `SignalCommand` by the backend orchestrator. See
  [state_spec.md](docs/state_spec.md).
- **Queue estimator:** `estimate_state()` fuses per-approach counts with stopped
  probe observations near the stop line without using simulator ground truth.
- **Pressure controller:** `decide()` selects only configured phases and rechecks
  each result through the safety layer.
- **Webster baseline:** `vyro_controller.webster` calculates bounded cycle lengths and
  minimum-green-constrained splits. The SUMO file adapter is in
  `sim/generate_fixed_time_plan.py`, outside the pure controller package.
- **Optional learned timing model:** `DecisionTreeQueueModel` runs an offline-trained
  regression tree using only observed queue counts and elapsed green time. It can
  request a short green extension when it predicts a queue will remain, but the
  normal phase selection and trusted minimum-green, clearance, and maximum-green
  checks remain in force. The default controller does not load a model unless one
  is explicitly configured.

## Training and enabling the timing model

The training runner collects current queue observations and five-second-ahead queue
labels from SUMO while exercising green phases through the configured maximum-green
bound. It uses training seeds outside both reserved seed sets. It trains the
tree on those observations and compares `fixed`, `vyro`, and `vyro_ai` on
`TUNING_SEEDS`; it never uses `HELD_OUT_SEEDS`.

From the repository root, with SUMO installed and `SUMO_HOME` set:

```powershell
python sim\train_timing_model.py `
  --train-seeds 200 201 202 203 204 `
  --evaluation-seeds 100 101 102 103 104 105 106 107 108 109 `
  --output results\ai-timing
```

The run writes `timing_model.json`, training CSVs, paired evaluation metrics, and
an evaluation summary under the output directory. Review the evaluation before
enabling the model; the included SUMO network and demand are synthetic and are not
calibrated for real intersections.

To load the model in the backend's existing VYRO controller, set
`VYRO_TIMING_MODEL_FILE=/app/ai-model/timing_model.json` in `.env`, then rebuild
the backend with `docker compose up -d --build backend`. Compose mounts
`results\ai-timing` read-only at `/app/ai-model`. Leave the setting empty to keep
the deterministic pressure controller active. An invalid configured model fails
backend startup rather than silently reverting to another policy.

## Tests

```powershell
python -m pytest
python -m ruff check controller/src controller/tests
```

## Seeds

`TUNING_SEEDS` (`100–109`) are the MVP tuning and evaluation seeds.
`HELD_OUT_SEEDS` (`1000–1019`) are reserved for the final post-MVP experiment.

