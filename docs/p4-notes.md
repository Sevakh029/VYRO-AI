# P4 work notes

## 2 December

- **Done:** D02.10 decision panel with per-phase pressure, selected phase, and
  reason; D02.11 MetricsSnapshot KPI cards and 60-snapshot trend lines; D02.12
  dashboard lint added to CI.
- **Mocked:** Opt-in decision-log fixture (`VITE_USE_MOCK_DECISIONS`) and
  MetricsSnapshot fixture (`VITE_USE_MOCK_KPIS`), labeled in the UI with their
  missing dependency IDs. Mean waiting time is shown as unavailable, not zero.
- **Blocked / not verified:** The one-signal live round trip was not run; there
  is no decision-log feed or running backend/bridge/SUMO integration available
  in this task. D02.07 is absent from the repository.
- **Needs from P1/P2/P3:** P2 to provide the D02.07 decision-log WebSocket
  contract/feed and D01.11 mean-waiting-time field. P3 to confirm/produce live
  MetricsSnapshot messages for D02.01. No backend, bridge, or controller files
  were changed.
- **Validation:** Dashboard lint, tests (27 passed), and build passed. Python
  lint passed; pytest passed (183 passed, 1 skipped because SUMO is not
  installed). D02.12 CI covers those checks.

