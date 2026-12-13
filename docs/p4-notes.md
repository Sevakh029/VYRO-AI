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

## 4 December

- **Done:** D04.10 CSV comparison page with policy bars, file provenance, and
  validation errors; D04.12 documented dashboard WebSocket topics, REST
  contracts, payload fields, and data boundaries in `architecture.md`.
- **Mocked:** No experiment values were fabricated. D04.01 and `results/*.csv`
  are absent, so the comparison page stays empty until users select source CSVs
  with the documented P4 input headers.
- **Blocked:** D04.11 had no D03.13 issue/log to act on (no local log and no
  repository GitHub issues were returned); no fixes are claimed. D04.13 could
  not be checked under Docker: Docker CLI is unavailable and the existing
  `compose.yaml` has no dashboard service.
- **Needs from P1/P2/P3:** P2/P3 to provide the D04.01 CSV contract and source
  results. P1/P3 to provide a dashboard Compose service or confirm the intended
  deployment path, then run the stack. Provide the D03.13 UI issue log before
  requesting D04.11 fixes. N30.01 is absent; the architecture update uses the
  contracts currently implemented in the repository.
- **Validation:** Dashboard lint passed; tests passed (43 tests); production
  build passed. Compose runtime verification remains blocked as above.

## 7 December

- **Done:** D07.10 comparison summaries show mean ± sample standard deviation
  for each policy/scenario when seeded CSV rows are imported; unseeded rows are
  excluded and duplicate policy/scenario/seed samples are rejected. D07.11 adds
  command latency and observed command/ack rate, with explicit empty/error/
  stale states. D07.12 adds a normal/heavy scenario selector at `#/scenario`
  that starts the selected scenario through the existing `/scenario` API.
- **Mocked / unavailable:** No `results/*.csv` inputs or D07.01 multi-seed
  results contract are present. Fallback count is not exposed and the existing
  command-latency endpoint has no observed samples wired in this checkout;
  `VITE_USE_MOCK_HEALTH=true` enables conspicuously labeled demo values only.
  D07.07, D01.07, and D03.03 are absent; the selector uses the existing
  `/state` and `/scenario` contracts and assumes only `normal` and `heavy`.
- **Needs from P1/P2/P3:** P3 to provide sourced seeded experiment CSVs and
  expose measured latency/fallback counts under D07.01/D07.07. Upstream owners
  to provide D01.07/D03.03 scenario contracts if additional scenario behavior
  is expected. No backend, bridge, or controller files were changed.
- **Validation:** Dashboard lint and production build passed; all 54 dashboard
  tests passed.

## 8 December

- **Done:** D08.10 congestion-alert panel supports loading, empty, disconnected,
  stale, and list states. D08.11 vehicle popups show the latest stored
  `vehicle/advisory` type/message and stale state. D08.12 extends `#/scenario`
  into a demo menu with fixed-time/VYRO policy, normal/heavy scenario,
  start/stop controls, and a comparison link.
- **Mocked / unavailable:** D08.08 and its alert WebSocket topic/schema are
  absent. `VITE_USE_MOCK_ALERTS=true` displays only a conspicuously labeled,
  UI-only fixture; no live alerts or simulator-derived alerts are claimed.
  D08.07 is absent, but the popup is built against the existing
  `vyro/v1/vehicle/advisory` schema and stored WebSocket messages.
- **Needs from P1/P2/P3:** P3 to provide the D08.08 WebSocket alert contract
  and producer. Confirm the D08.07 advisory producer is enabled in the live
  integration. Existing `/state` and `/scenario` API contracts support the
  demo controls, so no upstream changes were needed.
- **Validation:** Dashboard lint and production build passed; all 60 dashboard
  tests passed.

## 9 December — feature freeze

- **Done:** D09.10 adds scenario/seed context labels to live, demo, and CSV
  comparison views; comparison rows now show the imported seed IDs. Existing
  units, legends, loading, error, empty, and stale states remain explicit.
  D09.11 handles WebSocket errors/closed connections with automatic retry and
  a live-dashboard stale-data badge; the manual broker/backend kill checklist
  is in `docs/kill-test-checklist.md`. D09.12 adds the timed demo walkthrough
  in `docs/demo-script.md`.
- **Mocked / unavailable:** The backend `/state` response has no seed; live
  run labels correctly say **Not provided**. Seed 100 in the demo script is
  used by the synthetic route generator, not the dashboard API. The `/scenario`
  endpoint records the selected policy but does not confirm fixed-time control
  is applied. No results CSV is available, so no comparison values are claimed.
- **Blocked / not verified:** N30.11 is absent, the kill-test checklist was
  not run against broker/backend restarts, and Docker is unavailable here.
  The reconnect behavior is covered by a dashboard test instead.
- **Needs from P1/P2/P3:** P3 to expose the live run seed and confirm scenario
  policy application through the bridge; the integration owner to supply
  N30.11 and run the restart checklist. No upstream files were changed.
- **Validation:** Dashboard lint and production build passed; all 61 dashboard
  tests passed.

## 10 December — bug fixes only

- **Blocked:** D10.10 and D10.12 cannot proceed because the D10.01 findings
  log is not present in the repository. No UI defects or demo-script findings
  were invented.
- **Blocked:** D10.11 depends on D09.03 and `results/mvp`; neither is present
  or tracked. D07.10 comparison remains available for user-selected sourced
  CSV files, but no `results/mvp` data is claimed or synthesized.
- **Needs from P1/P2/P3:** Provide the D10.01 findings log, D09.03 comparison
  contract, and sourced `results/mvp` CSVs to resume these tasks.
- **Validation:** Dashboard lint and tests passed (61 tests); no code changes
  were made for this bug-fix-only block.

## 11 December

- **Done:** D11.08 provides the recording owner's exact click path and timing
  in `docs/video-checklist.md`; no video was recorded. D11.09 updates the root
  README and adds `docs/user-guide.md` for setup, dashboard pages, demos, and
  troubleshooting. D11.10 records the dashboard's observed APIs, topics,
  boundaries, and missing feeds in `AGENTS.md`.
- **Dependency limits:** D10.13 and D11.07 are absent. The guide reflects the
  code currently in the repository; the AGENTS update explicitly marks the
  contract list as current implementation, not a final schema freeze.
- **Validation:** Dashboard lint passed; all 61 dashboard tests passed.

## 12–13 December — slip buffer

- **Blocked in ID order:** D10.10 and D10.12 still require the D10.01 findings
  log; D10.11 still requires D09.03 and sourced `results/mvp` CSVs. Local
  searches and GitHub issue searches found no D10.01 log or D11.07 contract
  issue. No new features or unsupported fixes were added.
- **Final status:** The dashboard features that could be implemented against
  existing contracts are complete. Remaining items need upstream logs,
  contracts, result files, or integrated-stack verification; see the relevant
  dated sections above.

