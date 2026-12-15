# Dashboard demo script v1

## Run setup

- **Demand seed:** `100` (`TEST_SEEDS`; use for reproducible test/demo inputs,
  not controller tuning).
- **Scenario:** normal synthetic demand.
- **Policy:** VYRO for the live run.
- **Duration:** 5 minutes of dashboard walkthrough.

The dashboard `/state` contract does not expose a seed. Seed 100 is used to
generate the SUMO route file; it will not appear as a live dashboard seed until
the upstream API provides that field.

Prepare the route file before the timed walkthrough. With the team's installed
SUMO environment configured, run from the repository root:

```powershell
python sim\run_demand_scenario.py --seed 100
```

This performs a separate 15-minute synthetic demand validation and creates
`sim\output\normal_seed100.rou.xml`. Start the configured broker/backend stack
and dashboard, then start the live bridge in another terminal. Keep MQTT
credentials in the local environment, not in command history or this document.

```powershell
$env:SUMO_HOME = "C:\Program Files (x86)\SUMO"
python sim\sumo_mqtt_bridge.py `
  sim\net\yerevan_v0.net.xml `
  sim\output\normal_seed100.rou.xml
```

Start the dashboard with `cd dashboard; npm run dev` and open
`http://localhost:5173`.

## Timed click path

| Time | Click / action | Expected on-screen result |
| --- | --- | --- |
| 0:00 | Open the dashboard and wait for incoming MQTT/WebSocket data. | Header changes to **Live**. KPI, signal, and map panels show only values received by the dashboard; panels with no messages remain empty or unavailable. |
| 0:30 | Click **Demo menu** in the top navigation. | The menu displays the current run context. The seed label says **Not provided** because `/state` has no seed field. |
| 0:45 | Choose **Normal** for Traffic scenario and **VYRO** for Policy, then click **Start run**. | The menu shows `normal · running` and policy `vyro` after a successful `/scenario` response. |
| 1:15 | Click **Live dashboard**. | Fresh WebSocket data remains visible. The edge-speed legend uses km/h; absent MetricsSnapshot waiting-time data remains unavailable rather than zero. |
| 2:00 | Check the signal table and network-health panel. | Current command/ack data is displayed when received. Health metrics without backend samples or fallback-count support remain unavailable; no demo fixture is enabled by default. |
| 4:15 | Click **Policy comparison**. | Without a sourced CSV, the page shows its empty state. Do not report comparison values. If an approved result CSV is supplied, verify its scenario and seed IDs and source filename before discussing its mean ± standard deviation. |
| 4:45 | Click **Demo menu**, then **Stop run**. | The menu shows `normal · stopped` after the API confirms the request. Stop the bridge process separately with Ctrl+C; `/scenario` does not stop the SUMO bridge. |

## Contract and evidence limits

- D08.08 alerts, D07.07 health counters, and the D01.07/D03.03 scenario
  dependencies are not present. Their dashboard states are explicitly
  unavailable unless an opt-in demo fixture is enabled.
- The current `/scenario` API records the selected policy, but this dashboard
  contract does not confirm that a fixed-time plan is applied by the bridge.
  Do not claim a Webster-vs-VYRO control comparison from the menu selection
  alone.
- The dashboard does not set the SUMO seed. Seed 100 identifies the generated
  demand route file only; live run state reports the seed as unavailable.
- No `results/*.csv` experiment output is bundled. Do not present invented
  waiting-time, time-loss, or policy-comparison numbers.
