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

For a native development backend start only the broker with
`docker compose up -d mosquitto`. The full Compose stack includes a backend
and dashboard. Avoid two processes on the same port.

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

### Windows demo and verified comparison

Use Python 3.11, SUMO 1.28.0 with its tools, Docker Desktop in Linux mode and
a private .env configured above. Use a clean project on an idle host with
ports 1884, 8000 and 5173 free. Do not run the native servers alongside it.

Prepare the comparison once from the repository root. If results/mvp exists,
skip generation and verify the existing archive first. Use a separate
checkout for new evidence if an archive is already present.

~~~powershell
$env:SUMO_HOME = "C:\Program Files (x86)\SUMO"
python sim/run_tuning_matrix.py --scenarios normal --seeds 100 101 102 103 104 105 106 107 108 109 --output results/mvp
python -m sim.verify_mvp results/mvp --dashboard
python scripts/archive_results.py results/mvp
~~~

Stop on a nonzero exit. The verifier checks revision, source and input hashes,
SUMO completion, vehicle IDs, metrics and aggregates. Retain the archive with
the checkout and patch. The generated dashboard file requires a rebuild.
A live stack without a verified comparison cannot pass release acceptance.

Start one complete demo and open http://127.0.0.1:5173 in a browser.
Follow the [walkthrough](docs/demo-script.md).

~~~powershell
.\scripts\start_mvp.ps1 -WaitForCompletion
~~~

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

Check broker authentication, subscription, QoS 1 acknowledgement and receipt
of the same non-retained message from the running backend container.

```powershell
docker compose exec -T backend python -m vyro_backend.hello_mqtt --host mosquitto --port 1883
```

For a native broker, provide MQTT_HOST, MQTT_PORT, MQTT_USERNAME and
MQTT_PASSWORD through the environment and run `python -m vyro_backend.hello_mqtt`.
The check exits unsuccessfully on a timeout or a missing acknowledgement.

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


### Isolated candidate checks

If another VYRO stack is already running, leave its ports and databases
alone. Use [the isolated checks](docs/candidate-checks.md) for build,
throughput, recovery and three complete rehearsals. They use unique
Compose projects, volumes and loopback ports. The dashboard forwards
/api and /ws through its own origin by default. The current release
comparison uses the frozen plan. The separate two-turn network candidate
requires scientific review before it can replace any reference.
