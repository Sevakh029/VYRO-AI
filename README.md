# VYRO-AI
VYRO is a 12-week, simulation-based prototype for central traffic-state estimation and
adaptive traffic-signal control. The implementation is split into the role-owned areas
described in the project plan.

## Installation

PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev,backend,sim]"
Copy-Item .env.example .env
```

Linux/macOS:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev,backend,sim]"
cp .env.example .env
```

Set a non-placeholder `MQTT_USERNAME` and `MQTT_PASSWORD` in `.env`.
`pyproject.toml` is the source of truth for Python dependencies.
The broker creates its password file once in the persistent `mosquitto-data`
volume. To rotate credentials, stop the stack and recreate that volume after
updating `.env`; this also removes broker persistence data.
Docker Compose reads `.env` automatically. For Python processes run on the host,
load the same values into the shell environment:

```powershell
$env:MQTT_USERNAME = "your-user"
$env:MQTT_PASSWORD = "your-password"
```

```bash
set -a
source .env
set +a
```

## P2: Central Controller

The pure-Python controller package lives in `controller/`.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev,backend,sim]"
python -m pytest
python -m ruff check .
```

P2 reading and setup notes are in
[controller/docs/day-1-reading-notes.md](controller/docs/day-1-reading-notes.md).

## P3: Backend and communications

Start the MQTT broker:

```powershell
docker compose up -d --build
```

Linux/macOS:

```bash
docker compose up -d --build
```

Run the backend API:

```powershell
.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "backend/src"
python -m uvicorn vyro_backend.app:app --host 127.0.0.1 --port 8000
```

Linux/macOS:

```bash
PYTHONPATH=backend/src python -m uvicorn vyro_backend.app:app --host 127.0.0.1 --port 8000
```

Check it at <http://127.0.0.1:8000/health>.

For a complete Windows demo startup, set `SUMO_HOME`, copy and configure
`.env`, then run:

```powershell
$env:SUMO_HOME = "C:\Program Files (x86)\SUMO"
.\scripts\start_mvp.ps1
```

The script uses the approved `sim/demo_mvp.json` configuration (normal/VYRO,
seed 102, 600 seconds), generates routes from that configuration, starts and
health-checks the Compose services, launches the SUMO bridge, and runs full live
smoke acceptance. It fails unless all configured signals have fresh telemetry,
decisions, MQTT command/ACK pairs, and matching WebSocket-delivered command/ACK
pairs. Stop the bridge and stack with `.\scripts\start_mvp.ps1 -Stop`.
For an unattended run, add `-WaitForCompletion`; the script stops the
orchestrator ten simulation seconds before the end, verifies pending commands
drain without additional timeouts, and then verifies SUMO reaches the configured
end. The Compose stack remains available until `-Stop` is run.
Each invocation stores startup metadata, smoke output, and bridge logs in its
own `sim/output/mvp-startup/<run-id>/` directory. Docker runtime dependencies
are pinned in `backend/requirements.lock`; container base images and Mosquitto
are pinned by digest.

Run the MQTT hello-world pair in separate terminals:

```powershell
$env:PYTHONPATH = "backend/src"
python -m vyro_backend.mqtt_subscriber
python -m vyro_backend.hello_mqtt
```

Linux/macOS:

```bash
PYTHONPATH=backend/src python -m vyro_backend.mqtt_subscriber
PYTHONPATH=backend/src python -m vyro_backend.hello_mqtt
```

Run the fake-vehicle publisher in another terminal. It publishes the 200 stable
vehicle IDs once per second to `vyro/v1/vehicle/state`; broker settings can be
overridden with `MQTT_HOST` and `MQTT_PORT`:

```powershell
$env:PYTHONPATH = "backend/src"
python -m vyro_backend.fake_vehicle_generator
```

Linux/macOS:

```bash
PYTHONPATH=backend/src python -m vyro_backend.fake_vehicle_generator
```

The backend validates supported MQTT topics against their existing schemas and
broadcasts valid messages to WebSocket clients at `ws://127.0.0.1:8000/ws`.
Supported topics include vehicle/intersection state, signal commands and
`vyro/v1/controller/ack`. Advisory and metrics topics are
`vyro/v1/vehicle/advisory` and `vyro/v1/metrics/snapshot`. Preemption requests
use `vyro/v1/preemption/request`.
Public schemas use `schema_version: "0.2"` for the current additive v0.2 set.

The SQLite message log is stored at `VYRO_SQLITE_DB_PATH`; Docker uses
`/app/data/vyro_messages.db`.

## Dashboard

See the [dashboard user guide](docs/user-guide.md) for dashboard pages,
data-source limitations, and troubleshooting.

```bash
cd dashboard
npm ci
npm run dev
npm run build
npm test
```

The dashboard is included in the Docker Compose stack at
<http://127.0.0.1:5173>. For local dashboard development, use the separate Vite
development server shown above.

The map is centered on Yerevan and displays the selected pilot network exported
to `dashboard/public/yerevan_network.geojson`, including its road geometry and
traffic-signal locations. The source OSM network is a candidate extract, not a
survey-grade map.

## SUMO simulation

No real SUMO results are committed. See [sim/README.md](sim/README.md) and
[docs/needs_sumo.md](docs/needs_sumo.md) for setup and netconvert commands.
The installed SUMO example has been smoke-tested headlessly. Candidate network
screening is reproducible with `python sim/rank_nets.py`; it overwrites
`sim/area_report.md` from the checked-in network files.

 