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

## 3 December

- **Done:** D03.10 all-signal status table; D03.11 backend run-status indicator
  and reset button; D03.12 map edge coloring and speed legend.
- **Mocked:** Opt-in command/ack round trips use the existing v0.2 message
  shapes (`VITE_USE_MOCK_COMMANDS`) and are labeled TODO(D03.07). Mock entries
  are removed when live command/ack data arrives.
- **Implemented against existing APIs:** D01.12 is not present as an ID, but
  `/state` and `/scenario` already exist; the dashboard polls status and posts
  reset requests without fabricating a successful response.
- **Approximation / blocked:** 1.31 is absent. Edge speed is estimated by
  matching fresh WebSocket vehicle coordinates to the nearest GeoJSON segment;
  it is not an authoritative edge-speed feed. The all-signals five-minute live
  control gate was not run because no backend/bridge/SUMO stack is running here.
- **Needs from P1/P2/P3:** P1 to confirm edge identity alignment for the
  network; P3 to provide edge association/speed in the live vehicle or metrics
  contract if nearest-edge estimates are insufficient. P3/P1 to run the
  integrated five-minute signal test. No upstream files were changed.
- **Validation:** Dashboard lint and build passed; tests passed (38 tests).

