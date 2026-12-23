# MVP estimator, congestion detector, and controller

## Estimator

`estimate_queues()` uses lane queue counts when present and falls back to
detector counts when the queue field is absent. The live orchestrator passes
intersection observations only. No live probe distance is inferred from GPS.
The estimator library can
also count supplied probe vehicles that are within 50 m of the stop line and
travelling at no more than 0.5 m/s. When both sources are present, it takes the
larger count per approach rather than adding them, to avoid double-counting.
The controller receives only these observations; it must not read SUMO
ground-truth state.

## Congestion detector v0

`CongestionDetector` accepts a caller-computed speed ratio:

`observed mean speed / configured free-flow speed`

The detector tracks each approach independently. A ratio at or below 0.5 must
persist for 10 seconds before congestion activates. Ratios between 0.5 and 0.6
do not activate congestion and do not clear an active alert. A ratio at or
above 0.6 clears the alert immediately. Missing data resets a pending
activation dwell but leaves an active alert unchanged. Observations require
timezone-aware UTC timestamps that do not move backwards for an approach.

The detector is pure logic; it does not fetch speeds or publish alerts. Its
thresholds and dwell default are in [config_mvp.yaml](../controller/config_mvp.yaml).

## Phase-pressure controller

For each configured green phase, pressure is the sum of its configured
detector counts multiplied by the phase weight (default 1.0). The controller
selects the highest-pressure phase, subtracting the configured switching
penalty (default 0.0) from alternatives. A demanded phase that exceeds its
maximum wait can receive starvation priority. When the current green reaches
its maximum-green cap (default 120 seconds), the controller can rotate to a
demanded alternative in configured phase order. On equal pressure, it prefers
the current phase, then the lower phase index, avoiding arbitrary switches when
detector counts are missing or all queues are empty.

Every selected action is checked against the trusted signal configuration.
The minimum-green duration and configured yellow/all-red clearance sequence
remain mandatory. The Yerevan MVP network has only one valid green phase per
signal, so its current topology offers no competing phase for weight or
switching-penalty tuning.

## MVP configuration and tuning

[config_mvp.yaml](../controller/config_mvp.yaml) records the current estimator,
controller, and detector defaults. It is a declarative reference profile; the
pure controller does not read files, and runtime signal topology/timing
continues to come from the caller's trusted configuration.

The final normal tuning matrix used seeds 100-109. VYRO's aggregate waiting
time and time loss were lower than fixed time, but VYRO lost both measures on
seed 106 and had small losses on both measures on seed 108. A candidate
81-second maximum-green cap was tested on the same routes; all 20 fixed/VYRO
KPI rows were identical to the original matrix. No weight, spillback, or
minimum-green change is justified by this evidence. The seed-106 and seed-108
losses remain documented for follow-up; heavy-scenario tuning remains blocked
by incomplete heavy-run evidence.

The bridge feeds observed approach mean speed relative to the edge speed
limit into the congestion detector. Detection is informational. It does not
alter phase timing. The estimator uses lane halting counts when present.
Approach vehicle counts retain their original meaning. The live controller
waits for fresh observations from configured signals. On timeout only
updated signals are considered. The bridge checks safety again before
applying queued commands and advancing SUMO.

## Optional learned green timing

The controller can load an offline-trained decision-tree regressor that predicts
the current green phase's queue five seconds ahead from only its observed queue
count and elapsed green time. If the prediction is at least half a vehicle, it
requests a five-second green review interval. Repeated fresh observations can
extend service, but the trusted minimum-green, maximum-green, and yellow/all-red
checks remain authoritative. If the model is not configured, the existing
pressure controller runs unchanged.

`python sim/train_timing_model.py` collects training labels from future SUMO queue
observations while exercising green phases up to their configured maximum on
training seeds 200-204, fits the tree, and evaluates fixed,
pressure, and model-assisted timing on `TUNING_SEEDS` (100-109). It does not use
the held-out seeds. The simulator is permitted to provide future queue labels
during training only; runtime inference receives detector counts and phase time
through the controller API and has no simulator dependency. The model and
training data are experimental artifacts, not evidence that the synthetic
network or demand represents a real intersection. Review the paired evaluation
metrics before enabling it in the backend with `VYRO_TIMING_MODEL_FILE`.
