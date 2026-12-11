# VYRO — MVP Scope Decision

**Decision date:** December 2, 2026

**MVP deadline:** December 14, 2026

## Team Decision

The team has expressed agreement to prioritize normal-demand traffic scenarios for the December 14 MVP.

## Mandatory Requirements

- Normal-demand traffic simulation.
- Control of all nine configured traffic signals.
- Intelligent traffic signal optimization.
- Safety constraints and phase validation.
- MQTT broker-failure fallback.
- Reproducible experiments.
- Dashboard functionality.
- Docker integration.
- Successful automated CI checks.

## Deferred Requirements

Heavy-demand traffic support and related network optimization are postponed until after December 14, 2026.

Heavy-demand support remains a future development objective and is not permanently removed from the project.

## D07.01 Evidence Interpretation

Heavy-scenario tuning evidence is deferred with heavy-demand support. D07.01
for the MVP therefore requires successful normal-scenario tuning evidence over
tuning seeds 100-104. Any heavy matrix run remains diagnostic and must not be
reported as a passing scenario unless its route set drains without teleports or
collisions.

## Acceptance Conditions

This scope reduction must not weaken existing safety, reliability, testing, or reproducibility requirements.

M1 acceptance remains subject to final evidence review.