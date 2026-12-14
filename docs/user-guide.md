# VYRO dashboard user guide

## Quickstart

1. Follow the repository [quickstart](../README.md#installation) to create the
   Python environment and configure local MQTT credentials.
2. Start the broker with `docker compose up -d --build`, then start the
   FastAPI backend as described in the repository README.
3. Start the dashboard:

   ```powershell
   cd dashboard
   npm ci
   npm run dev
   ```

4. Open <http://localhost:5173>. The backend WebSocket defaults to
   `ws://127.0.0.1:8000/ws`; use the dashboard environment variables documented
   in [dashboard/README.md](../dashboard/README.md) to override its host.
5. To see live map and signal data, run the configured SUMO/MQTT bridge. The
   [demo script](./demo-script.md) describes the current end-to-end route.

The dashboard is a separate development server; the current Compose
configuration does not serve it.

## Pages

### Live dashboard

The live dashboard displays MetricsSnapshot cards and trends, the network map,
signal state, controller command/ack history, run status, congestion-alert
feed state, and network-health measurements. Data comes from the backend
WebSocket or documented backend HTTP endpoints. Map edge speed is an estimate
from fresh WebSocket vehicle locations and the static network geometry; it is
not simulator ground truth.

Loading, error, empty, and stale states are explicit. A **Stale data** badge
means retained WebSocket data has not been refreshed. On a recovered socket,
the badge clears as fresh messages arrive for the retained streams.

### Demo menu

Select **Demo menu** in the top navigation. Choose normal/heavy and
Webster (fixed-time)/VYRO, then choose **Start run** or **Stop run**. The page
uses the existing backend `/scenario` contract and shows its confirmed state.
The current `/state` response does not provide a seed; the UI labels this
instead of inferring one.

The API records a selected policy but does not confirm that a fixed-time
program is applied by the SUMO bridge. Do not treat selecting Webster as proof
of a completed fixed-time control run.

### Policy comparison

Select **Policy comparison** to import source CSV files. Required columns are
`policy`, `waiting_time_s`, and `time_loss_s`; `scenario` and `seed` identify
the comparison groups. Seeded rows are summarized by policy and scenario as
mean ± sample standard deviation; unseeded rows are not included. Duplicate
scenario/policy/seed samples are rejected. Source filenames and scenario/seed
IDs remain visible for provenance.

No experiment values are bundled. Do not treat an empty page or an opt-in demo
fixture as a measured result.

## Demo fixtures and missing upstream feeds

Demo fixtures are disabled by default and must remain visibly labeled:

- `VITE_USE_MOCK_KPIS=true` provides mock MetricsSnapshot data.
- `VITE_USE_MOCK_DECISIONS=true` provides a decision-log fixture.
- `VITE_USE_MOCK_COMMANDS=true` provides command/ack demo messages.
- `VITE_USE_MOCK_SIGNALS=true` provides intersection-state messages.
- `VITE_USE_MOCK_HEALTH=true` provides demo health values.
- `VITE_USE_MOCK_ALERTS=true` provides a UI-only congestion-alert fixture.

The decision log, backend seed field, D08.08 alert contract, fallback-count
endpoint, and verified fixed-time control integration are not available in
this checkout. Fixtures do not replace these dependencies.

## If data is missing or stale

1. Check that the dashboard shows **Live** and the backend is healthy at
   <http://127.0.0.1:8000/health>.
2. If the header reports **Reconnecting** or **Stale data**, wait for the
   backend/broker to recover and for new messages to arrive. Do not interpret
   retained stale values as current.
3. A healthy WebSocket does not guarantee every feed is active. Check each
   panel's empty/error state and verify that the relevant MQTT producer is
   running.
4. For broker/backend restart testing, follow the
   [manual kill-test checklist](./kill-test-checklist.md).
