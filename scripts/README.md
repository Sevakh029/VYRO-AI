# Simulation and runner scripts

## MVP demo

Install the host-side Python dependencies, set `SUMO_HOME` and Docker `.env`
credentials, then run:

```powershell
python -m pip install -e ".[backend,sim]"
scripts\start_mvp.ps1
```

The startup script checks these imports before starting the demo. This installs
the backend dependencies used by the full smoke check as well as the SUMO
simulation dependencies used by route generation and the bridge.

The script reads `sim/demo_mvp.json`, which freezes the normal scenario,
VYRO policy, seed 102, and a 600-second run. It generates the routes, starts
Docker Compose, health-checks the services, runs full all-signal smoke
acceptance, and starts the SUMO-to-MQTT bridge. Add `-WaitForCompletion` for an
unattended full run; the orchestrator is stopped ten simulation seconds before
the end and pending commands must drain without timeouts before SUMO finishes.
Heavy-demand functionality is deferred by `docs/MVP_SCOPE_DECISION.md` and is
not part of MVP acceptance.

## Headless experiment runner

Generate and run one scenario/policy/seed pair:

```powershell
python sim\experiment_runner.py `
  --policy vyro `
  --scenario normal `
  --seed 102 `
  --end 1800 `
  --routes "sim\output\normal_seed{seed}.rou.xml" `
  --output results\demo
```

Run the approved tuning matrix:

```powershell
python sim\run_tuning_matrix.py `
  --seeds 100 101 102 103 104 105 106 107 108 109 `
  --scenarios normal `
  --output results\tuning
```

Only tuning seeds 100-109 are accepted for MVP experiments. Held-out seeds
1000-1019 must not be used for demos or evaluation. The normal scenario is the
mandatory MVP scenario; heavy-demand runs are deferred.

## Live bridge

Generate routes first, then start the broker/backend and bridge:

```powershell
$env:SUMO_HOME = "C:\Program Files (x86)\SUMO"
docker compose up -d --build

python sim\run_demand_scenario.py `
  --scenario normal `
  --seed 102 `
  --output-dir sim\output\demo

python sim\sumo_mqtt_bridge.py `
  sim\net\yerevan_v0.net.xml `
  sim\output\demo\normal_seed102.rou.xml `
  --signals sim\signals.json `
  --end 600
```

Set `MQTT_HOST`, `MQTT_PORT`, `MQTT_USERNAME`, and `MQTT_PASSWORD` as needed.
The bridge publishes the frozen `vyro/v1/#` topics.
