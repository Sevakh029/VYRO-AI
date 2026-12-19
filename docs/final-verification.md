# VYRO | One coordinated verification procedure

Only normal demand is in scope. The scientific proposals below remain isolated. Run the Windows campaign once on the chosen candidate, after decisions affecting its network, controller or timings are settled. The existing approved development inputs can also be checked as-is, with their known scientific limits. A successful technical run cannot substitute for the team presentation.

## Decisions and physical actions

- [ ] **P1 and P2** inspect junction 629916541 in NetEdit. Review the two left turns and the diagnostic network in the accompanying evidence. Confirm actual turn priorities, waiting space and lane connectivity. Check the five directional OSM signal nodes and four signalized crossings against the site. Confirm the modeled approach directions and whether pedestrian service or distinct competing vehicle phases are required. Do not mark yellow or red as eligible green.
- [ ] **P2 with P1** approve or reject the proposed measured-flow definition and plan. Review the 81-second controller minimum inherited from the source program versus fixed green of 28 seconds and proposed green of 21 seconds. Confirm actual minimum green, maximum green, clearance, pedestrian service, saturation flow and offset assumptions. Approve any replacement inputs before running a replacement reference and paired matrix. Preserve every historical result and failed comparison.
- [ ] **P1–P4** agree the live probe input contract, normal-only selector, schema additions and final limitations. Link the missing integration issues and original schema PR or authorize replacement records. Approve a reviewed candidate commit, freeze, CI publication and tags separately. Confirm the exact presentation machine, operator, fresh checkout, private local credentials, target storage devices and second computer. Never treat the historic tags as certification of the new source.
- [ ] **P3 and P4** run the campaign below on the approved host. Keep all receipts including failures. Reconcile dashboard values against the signed-off CSVs, check the target layout, reconnect and latency, triage failures, and run all affected checks again after any change. Obtain passing CI on the exact revision and verify a clean-machine installation.
- [ ] **All four** rehearse and present. Record the complete approved stack without private terminals. Play the file offline through its end and keep the player ready. Copy the approved source, images, inputs, outputs, manifests and recording to two separate drives and restore them on a second machine. Record operator, revision, machine, drive IDs, checksums, playback and outcome. Confirm D14.01 through D14.05 individually. Release only after sign-off.

## Technical campaign

From normal Windows PowerShell on the development laptop, with Docker Desktop running, Python 3.11, SUMO 1.28, Node and the installed dependencies, use this block. On a different host substitute its equivalent absolute paths. Keep the existing reference files together, including the sibling trip XML. Use the repository's local credentials and never include them in a handover. Run on an idle host. Reserve loopback ports 28880, 28884 and 25783. The harness deliberately interrupts only its own isolated broker.

~~~powershell
Set-Location -LiteralPath "$env:USERPROFILE\Documents\ChatGPT\VYRO\VYRO-AI"
$python = "$env:USERPROFILE\Desktop\Project\VYRO-AI\.venv\Scripts\python.exe"
$env:PYTHONPATH = "$PWD\controller\src;$PWD\backend\src;$PWD"
$env:PATH = "$(Split-Path -Parent $python);$env:PATH"
$env:PYTHONUTF8 = "1"
$routes = "..\qa\approved\mvp-normal-seed102.rou.xml"
git status --short --branch
git rev-parse HEAD
& $python -m scripts.verify_release --reference-routes $routes
if ($LASTEXITCODE) { throw "Campaign stopped. Preserve the printed evidence folder and failing step." }
~~~

The command records the branch, HEAD and hashes of tracked and untracked nonignored files, checks the 20-cell matrix, documentation, route endpoints and 100 ms controller budget, validates Compose isolation, rebuilds without cache for load, exercises authenticated MQTT, runs three 60-second load windows, checks recovery and persistence, executes the 300-second outage at second 240 and launches the 600-second demo three times. Each step requires matching receipts. A source change invalidates the campaign. A failed stage stops the sequence. The script does not publish, tag or approve the build.

Open http://127.0.0.1:25783/ during the three demo runs. Leave the controls untouched during those runs. Observe movement, signals, actions, actual ACKs, alerts, health, comparison rows and freshness. Retain the printed campaign directory and matching project directories under `sim/output/candidate` and `sim/output/mvp-startup`. Inspect each run, including timeouts and any missed publication slots. Require ≥1,500 accepted messages/s per window, complete persistence and no unexplained losses. The full technical success marker is `technical_checks_passed`. The optional `--preflight-only` stops after configuration without reaching the engine.

## Dedicated presentation host

Use the approved build and its matching reference. With the same environment configured, run `.\scripts\start_mvp.ps1 -WaitForCompletion` and open http://127.0.0.1:5173/. Follow `docs/demo-script.md`. Confirm nine signals, fresh normal seed 102, command drain by the end and matching arrival records. Keep the partial live window separate from the full 450-arrival runs. After saving evidence, stop the dedicated stack with `.\scripts\start_mvp.ps1 -Stop`. Keep shared stacks untouched. Use the backup procedure in `docs/candidate-checks.md`.

## Reproduce the diagnostic proposal

Run `python -m sim.review_baseline ..\qa\new-normal-review` then `python -m sim.timing_control ..\qa\new-normal-review` with the same Python environment and SUMO tools available. Both commands require new output directories. Failed control cells remain in the CSV with validity flags. These commands never replace the approved network, routes, plan, signal definitions or archived matrix.


## Three-turn review option

To reproduce the narrower second proposal, run the following two commands
from the same PowerShell session, with the SUMO Python tools available.

~~~powershell
$env:PYTHONPATH += ";$env:SUMO_HOME\tools"
& $python -m sim.review_baseline ..\qa\three-turn-review --extra 3111055274
if ($LASTEXITCODE) { throw "Inspect every diagnostic outcome" }
& $python -m sim.timing_control ..\qa\three-turn-review
if ($LASTEXITCODE) { throw "Inspect the static timing checks" }
Import-Csv ..\qa\three-turn-review\timing-control\controls.csv | Where-Object clean -ne 'True'
~~~

Inspect the validity columns even if execution succeeds. The two-turn variant
sets contPos to zero on both short left-turn waiting areas at 629916541.
The three-turn proposal also treats the left from 23635021#0 to -684180386#2
at 3111055274. Review those priorities and node 311027586 in NetEdit. The
variant treating both adjacent junctions still teleported one vehicle at
82 seconds on seed 100. Keep the unmodified control and every failed trial.

The measurement counts incoming edge crossings over seconds 0 through 899
separately from departures on that edge. It scales each 900-second count to
an hourly rate and uses the larger directional mean for two simultaneous
single-lane through movements. These are simulated observations. They cannot
establish local traffic volumes, legal signal timings or pedestrian needs.
