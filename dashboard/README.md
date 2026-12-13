# React + Vite

This template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the ESLint configuration

If you are developing a production application, we recommend using TypeScript with type-aware lint rules enabled. Check out the [TS template](https://github.com/vitejs/vite/tree/main/packages/create-vite/template-react-ts) for information on how to integrate TypeScript and [`typescript-eslint`](https://typescript-eslint.io) in your project.

## Mock signal states

Set `VITE_USE_MOCK_SIGNALS=true` in the dashboard environment to generate
IntersectionState updates for the network's signal IDs once per second. Mock
updates stop and are removed from the store when the first live intersection
message arrives. The generator is disabled by default.

## Why this phase?

The decision panel expects a controller decision-log feed, which is not yet part
of the backend WebSocket contract (TODO(D02.07)). Until it is available, set
`VITE_USE_MOCK_DECISIONS=true` to display a clearly labeled local demo fixture.

## Live KPI trends

The KPI cards and trend lines read the latest 60 `MetricsSnapshot` messages from
the WebSocket. The current backend schema provides vehicle count, mean speed,
and stopped-vehicle count; mean waiting time remains unavailable until the
upstream schema includes it (TODO(D01.11)). For a local-only demo, set
`VITE_USE_MOCK_KPIS=true`; the mock stream stops when live metrics arrive.

## All-signal status

The signal table derives its inventory from the selected network GeoJSON and
displays received intersection state, controller command, and acknowledgement
messages. Since D03.07 is not present in the repository, set
`VITE_USE_MOCK_COMMANDS=true` to exercise a visibly labeled command/ack demo
round trip; live command or acknowledgement data disables that mock stream.

## Run status

The run-status panel polls the backend `/state` endpoint and posts reset requests
to `/scenario`. If the backend is unavailable, the panel preserves the last
known state and marks it stale instead of displaying a successful reset.

## Demo menu

Open `#/scenario` or choose **Demo menu** in the top navigation. Select normal
or heavy and Webster (fixed-time) or VYRO, then explicitly start or stop the run
through the existing `POST /scenario` contract. The page links to policy
comparison. D01.07 and D03.03 scenario dependencies are absent, so no
additional scenario data or behavior is assumed.
See [`docs/demo-script.md`](../docs/demo-script.md) for the timed walkthrough
and its seed/API limitations.

Live run views label the scenario and seed returned by the backend. The current
`/state` contract does not include a seed, so the dashboard explicitly reports
that it was not provided. The comparison view labels scenario and seed IDs from
the imported CSV rows; it does not infer or fabricate missing seeds.

## Network edge speed

The map estimates edge speed by matching fresh WebSocket `VehicleState`
positions to the nearest mapped road segment and averaging vehicle speeds on
that segment. This is an approximate dashboard estimate, not simulator
ground-truth data. Unobserved edges are gray; the legend uses km/h (TODO(1.31)
for an upstream edge-speed contract).

## Policy comparison

Open `#/comparison` or choose **Policy comparison** in the top navigation.
The page imports one or more CSV files selected from `results/`; it requires
`policy`, `waiting_time_s`, and `time_loss_s` headers, with optional `scenario`
and `seed` columns. With seed IDs, it shows mean ± sample standard deviation by
policy and scenario; a single-seed standard deviation is shown as unavailable.
Source filenames are listed for provenance.
The actual results files and D04.01 result contract are not present, so no
experiment values are bundled or fabricated.

## Network health

The health panel reads latency samples from `/metrics/command-latency` and
computes acknowledgement rate from correlated WebSocket command/ack messages.
The backend does not expose fallback count or a full D07.07 health contract;
`VITE_USE_MOCK_HEALTH=true` enables a clearly labeled local demo fixture.

## Congestion alerts

The D08.08 WebSocket alert contract is not present in the repository. Until it
is defined, the alert panel shows connection/empty/stale states and no live
alerts. Set `VITE_USE_MOCK_ALERTS=true` to display an explicitly labeled
dashboard-only demo fixture; it is not a real vehicle or simulator alert.

## Vehicle advisories

Vehicle map popups show the latest `vyro/v1/vehicle/advisory` message stored
for that vehicle, including its type, message, and stale state. This uses the
existing WebSocket advisory schema; the popup remains explicit when no
advisory has been received.

## Restart and stale-data checks

The WebSocket client reconnects after disconnects and the live dashboard keeps
retained stream values visibly stale until fresh data arrives. See
[`docs/kill-test-checklist.md`](../docs/kill-test-checklist.md) for the manual
broker/backend restart procedure.
