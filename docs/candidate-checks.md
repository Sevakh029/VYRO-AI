# Candidate verification on Windows

Use the isolated development checkout. Never point load generation or fault
injection at a demonstration stack. Close any other verification run in this
checkout first. Leave the Desktop checkout, its containers and volumes alone.
The script needs Docker Desktop with Compose support for !override, access
to the Linux engine, working Python 3.11, Node, SUMO 1.28 and a local .env
containing the two MQTT credentials. Keep credentials out of evidence.

## Run from normal Windows PowerShell

~~~powershell
Set-Location -LiteralPath 'C:\Users\Admin\Documents\ChatGPT\VYRO\VYRO-AI'
$python = 'C:\Users\Admin\Desktop\Project\VYRO-AI\.venv\Scripts\python.exe'
$env:PYTHONPATH = "$PWD\controller\src;$PWD\backend\src;$PWD"
$routes = '..\qa\approved\mvp-normal-seed102.rou.xml'
git status --short --branch
docker version --format '{{.Server.Version}}'
if ($LASTEXITCODE) { throw 'Cannot reach Docker Desktop from this terminal' }
docker compose config --quiet
if ($LASTEXITCODE) { throw 'Check Compose and the local .env file' }
& $python scripts\verify_candidate.py config
if ($LASTEXITCODE) { throw 'Isolation validation failed' }
& $python scripts\verify_candidate.py load
if ($LASTEXITCODE) { throw 'Inspect the new load evidence' }
& $python scripts\verify_candidate.py fallback
if ($LASTEXITCODE) { throw 'Inspect the new forced broker outage evidence' }
& $python scripts\verify_candidate.py demo --reference-routes $routes
if ($LASTEXITCODE) { throw 'Inspect the three launch and parity records' }
~~~

Run each mode separately if one is blocked. The demo opens no browser.
Visit http://127.0.0.1:25783/ during the demo. On a clean, dedicated host
the standard launcher and port 5173 still apply. Use the README on that host.
Each mode uses a new project and named volumes. It validates the effective
configuration in memory before starting services. Loopback ports are 28884,
28880 and 25783. The fallback mode kills only the new project's broker after
240 simulated seconds and checks recovery during the 300-second test. Load
uses three 60-second windows at 1,550 requested per second and the minimum
1,500 accepted per second. Keep all three result JSONs and raw samples.
SQLite retention can remove earlier records after each run is reconciled.
Never sum surviving rows as an estimate of cumulative traffic.

The command prints its evidence directory under sim/output/candidate.
Check isolation.json, source-check.json, load or fallback outputs, restart.json
where applicable, and result.json. For demo, retain parity-1 through parity-3
and the matching project folder in sim/output/mvp-startup. The launcher checks
the nine signals, stops new decisions before the end, checks for pending
commands and verifies the configured duration. Do not touch controls during
any of the three parity runs. The wrapper stops only its project and preserves
named volumes. Do not run a plain compose down against the existing stack.

## Check the browser in a separate rehearsal

Verify that the initial live indicator, normal demand and seed 102 are visible.
Confirm vehicle movement, nine phase markers, road colours and units. Open a
marker after an advisory and compare the vehicle ID with SQLite. Confirm
recent commands have matching applied acknowledgements and that an
interruption marks telemetry stale. Verify keyboard controls, narrow-screen
layout, start, stop, reset, disconnect and recovery. Review the comparison
table against results/mvp/matrix.csv and aggregate.csv. Capture the browser,
UTC timestamps, run ID, UI version and any failures. A fresh backend starts
in stopped fixed mode. Select VYRO and start again only after checking fresh
telemetry. If the bridge stops, preserve its logs and launch a fresh run.
A restarted run is diagnostic and cannot satisfy an uninterrupted gate.

## Review the science before selecting a baseline

The canonical network and fixed plan stay unchanged. Rebuild the two
review-only variants in a new folder by running the following command.

~~~powershell
& $python -m sim.propose_junction "sim/output/review-$([guid]::NewGuid().ToString('N'))"
~~~

At junction 629916541 two left-turn waiting spaces are 4.09 m and 3.44 m.
A five-metre car cannot fit inside either. The candidate sets contPos to zero
only on these connections so that vehicles yield before entering. Compare
both priority and conflict records against the round-trip conversion control.
Do not generalize the effect to real traffic. The team must confirm geometry,
waiting rules, the flow-to-saturation convention for simultaneous greens,
and whether the original approach calibration can transfer. If approved,
repeat calibration, export the companion map and signals, regenerate all
normal pairs in a fresh folder, compare the repeat and repeat the live
window. Retain the failed seed, the rejected network and the frozen results.

## Backups and acceptance

After explicit release approval, use the signed-off source revision, the
exact image IDs from the accepted stack, the approved matrix and source
XML, demo config, run logs, and offline backup video. Put copies on two
independent drives. For an accepted stack still running on the dedicated
machine, export images into an empty backup directory as follows.

~~~powershell
$backup = Join-Path $HOME ("VYRO-backup-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $backup | Out-Null
if (git status --porcelain --untracked-files=no) { throw 'A clean approved checkout is required' }
git bundle create "$backup\source.bundle" HEAD
if ($LASTEXITCODE) { throw 'Source backup failed' }
$ids = @(docker compose images -q | Sort-Object -Unique)
if ($LASTEXITCODE -or $ids.Count -ne 3) { throw 'Verify the three release images' }
docker image save --output "$backup\images.tar" @ids
if ($LASTEXITCODE) { throw 'Image export failed' }
Copy-Item -LiteralPath 'results\mvp' -Destination "$backup\mvp" -Recurse
Copy-Item -LiteralPath 'sim\demo_mvp.json' -Destination $backup
~~~

Add the reviewed video and sanitized logs to this directory before hashing.
Do not copy .env or private broker password files. Replace the two drive
letters with the verified external drive letters. Never overwrite an existing
backup. Preserve the original hash list independently.

~~~powershell
$prefix = $backup.Length + 1
Get-ChildItem -LiteralPath $backup -File -Recurse | ForEach-Object {
    [pscustomobject]@{Path=$_.FullName.Substring($prefix); SHA256=(Get-FileHash -LiteralPath $_.FullName).Hash}
} | Export-Csv "$backup\hashes.csv" -NoTypeInformation -Encoding UTF8
foreach ($drive in 'E:\','F:\') {
    $target = Join-Path $drive (Split-Path $backup -Leaf)
    if (Test-Path -LiteralPath $target) { throw 'Destination already exists' }
    Copy-Item -LiteralPath $backup -Destination $target -Recurse
}
~~~

On a second machine, open PowerShell in each copied directory and run the
checks below. Verify the hash list against the independent copy first.

~~~powershell
Import-Csv .\hashes.csv | ForEach-Object {
    if ((Get-FileHash -LiteralPath $_.Path -ErrorAction Stop).Hash -ne $_.SHA256) { throw $_.Path }
}
git bundle list-heads .\source.bundle
if ($LASTEXITCODE) { throw 'Cannot read Git bundle' }
tar -tf .\images.tar | Select-Object -First 12
Import-Csv .\mvp\matrix.csv | Measure-Object
~~~

Open the video offline and test restoration of the approved revision and
images on the clean machine. Record the machine, operator, time, both drive
IDs, checksums, opened files, playback and restored startup result. Obtain
the owners' approval before creating any tag, publishing or presenting the
candidate as a release.

## Current 2D candidate and reference files

Use the coordinated PowerShell block in [final-verification.md](final-verification.md)
for the complete campaign on an idle host with AC power. Run one campaign only.
The individual modes above are for fault isolation. Before starting, run the
following from the checkout with the same Python environment and route path.

~~~powershell
& $python -m sim.verify_mvp results/mvp --check-docs --dashboard
if ($LASTEXITCODE) { throw 'Preserve the existing matrix and investigate the mismatch' }
& $python -m scripts.verify_release --reference-routes $routes --preflight-only
if ($LASTEXITCODE) { throw 'Inspect the preflight evidence' }
~~~

The paired normal comparison uses seeds 100 through 109 and full drain.
The separate 600-second live run uses the approved 300-vehicle seed 102 route.
These populations are different. The demo verifier prefers a reference
under results/demo-reference/<HEAD>/normal_vyro_seed102. The legacy location
remains available only subject to the same revision, input and trip checks.
Never edit old metadata. To create a missing reference with the existing inputs,
use a fresh output directory and retain the original reference alongside it.

~~~powershell
$revision = git rev-parse HEAD
if ($LASTEXITCODE) { throw 'Cannot identify revision' }
$output = "results/demo-reference/$revision"
if (Test-Path -LiteralPath $output) { throw 'Reference directory already exists. Preserve and inspect it.' }
& $python sim/experiment_runner.py --policy vyro --scenario normal --seed 102 --end 1800 --routes $routes --additional-files sim/plans/yerevan_v0_webster.add.xml --output $output
if ($LASTEXITCODE) { throw 'Reference run failed' }
~~~

For a new checkout with **no existing results/mvp** and approved unchanged
inputs, generate the matrix before verification. If an old matrix exists,
retain its full directory and arrange a separate approved output location.
Do not overwrite it or reuse another revision's dashboard export.

~~~powershell
if (Test-Path -LiteralPath results/mvp) { throw 'Preserve existing comparison' }
& $python sim/run_tuning_matrix.py --scenarios normal --seeds 100 101 102 103 104 105 106 107 108 109 --output results/mvp
if ($LASTEXITCODE) { throw 'Inspect route and run logs' }
~~~

### Reading the dashboard

Network, Junction and Analysis share a sticky header. Check the current
scenario and seed in the header whenever the feed is live. Analysis uses
the complete saved comparison and labels its own population. The 3D
control is disabled. All map layers use local data. No map tiles are fetched.

Use Map options to locate a vehicle or signal by ID, switch the road speed
layer or reset the view. A vehicle symbol follows its reported front position.
An internal junction position can have no public road ID. Do not infer a
road speed from that position. The visible viewport is only part of the fleet.
Stopped markers use speed at or below 0.1 m/s. SUMO also considers positive
waiting time for its network total. Speed is the mean of up to 60 network
samples converted to km/h. Use Home, End or arrow keys on a chart. Gaps show
missing observations. Signal detail links navigate to the matching status
card. The command history has a separate filter.

During telemetry loss, expect neutral lamps, stale values, an unavailable
fallback counter and a disabled Start button. The counter after reconnect
is cumulative. A backend restart returns to stopped fixed mode. Confirm
fresh data before starting VYRO. Never use diagnostic interruptions for
uninterrupted parity. Preserve WebSocket text events one JSON message per
line in arrival order for independent reducer checks. Set VYRO_CAPTURE to
the absolute path of that private capture before running the dashboard tests.
