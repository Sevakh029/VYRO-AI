param(
    [switch]$Stop,
    [switch]$SkipSmoke,
    [switch]$WaitForCompletion
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$logDir = Join-Path $root "sim\output\mvp-startup"
New-Item -ItemType Directory -Force $logDir | Out-Null
$pidFile = Join-Path $logDir "bridge.pid"
$runId = Get-Date -Format "yyyyMMdd-HHmmss"
$evidenceDir = Join-Path $logDir $runId
$bridgeLog = Join-Path $evidenceDir "bridge.log"
$bridgeErrorLog = Join-Path $evidenceDir "bridge-error.log"
$startupLog = Join-Path $evidenceDir "startup.log"
$smokeLog = Join-Path $evidenceDir "smoke.log"
$runInfoPath = Join-Path $evidenceDir "run-info.json"

function Write-StartupLog {
    param([Parameter(Mandatory)][string]$Message)
    New-Item -ItemType Directory -Force (Split-Path $startupLog) | Out-Null
    $line = "{0:u} {1}" -f (Get-Date), $Message
    Write-Host $line
    Add-Content -LiteralPath $startupLog -Value $line
}

function Stop-BridgeProcessTree {
    param([Parameter(Mandatory)][int]$ProcessId)
    $children = Get-CimInstance Win32_Process -Filter "ParentProcessId = $ProcessId" -ErrorAction Stop
    foreach ($child in $children) {
        Stop-BridgeProcessTree -ProcessId ([int]$child.ProcessId)
    }
    $process = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    if ($process) {
        Stop-Process -Id $ProcessId -Force
        $process.WaitForExit(5000)
    }
}

function Stop-ExistingBridge {
    $bridgeScript = Join-Path $root "sim\sumo_mqtt_bridge.py"
    $bridgeProcesses = @(
        Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction Stop |
            Where-Object { $_.CommandLine -like "*$bridgeScript*" }
    )
    $recordedPid = $null
    if (Test-Path $pidFile) {
        $recordedPid = [int](Get-Content $pidFile -Raw)
        if (
            -not ($bridgeProcesses | Where-Object { $_.ProcessId -eq $recordedPid }) -and
            (Get-Process -Id $recordedPid -ErrorAction SilentlyContinue)
        ) {
            Write-StartupLog "PID file $pidFile points to a different process; leaving PID $recordedPid untouched"
        }
        Remove-Item -Force $pidFile
    }
    foreach ($bridge in $bridgeProcesses) {
        $bridgePid = [int]$bridge.ProcessId
        Write-StartupLog "Stopping existing SUMO bridge process tree PID $bridgePid"
        Stop-BridgeProcessTree -ProcessId $bridgePid
    }
}

if ($Stop) {
    Stop-ExistingBridge
    docker compose down
    if ($LASTEXITCODE -ne 0) { throw "docker compose down failed with exit code $LASTEXITCODE" }
    Write-StartupLog "VYRO MVP stack stopped"
    exit 0
}

New-Item -ItemType Directory -Force $evidenceDir | Out-Null
$startupStartedAt = Get-Date
foreach ($command in @("docker", "python")) {
    if (-not (Get-Command $command -ErrorAction SilentlyContinue)) {
        throw "Prerequisite missing: $command"
    }
}
if (-not (Test-Path ".env")) {
    throw "Missing .env. Copy .env.example to .env and set MQTT_USERNAME and MQTT_PASSWORD."
}
if (-not $env:SUMO_HOME) {
    if (-not (Test-Path "C:\Program Files (x86)\SUMO")) {
        throw "SUMO_HOME is not set and SUMO was not found in the standard Windows location."
    }
    $env:SUMO_HOME = "C:\Program Files (x86)\SUMO"
}

$dockerVersion = docker version --format '{{.Server.Version}}' 2>&1
if ($LASTEXITCODE -ne 0) { throw "Docker Desktop is unavailable: $dockerVersion" }
docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw "docker compose config validation failed" }

Get-Content ".env" | Where-Object { $_ -match "^[A-Za-z_][A-Za-z0-9_]*=" } | ForEach-Object {
    $name, $value = $_ -split "=", 2
    [Environment]::SetEnvironmentVariable($name.Trim(), $value.Trim().Trim('"'), "Process")
}
if (-not $env:MQTT_USERNAME -or -not $env:MQTT_PASSWORD) {
    throw ".env must define MQTT_USERNAME and MQTT_PASSWORD."
}
if (-not $env:MQTT_HOST) { $env:MQTT_HOST = "127.0.0.1" }
if (-not $env:MQTT_PORT) { $env:MQTT_PORT = "1884" }
$env:PYTHONPATH = "backend/src"

$configPath = Join-Path $root "scripts\demo_config.json"
if (-not (Test-Path $configPath)) { throw "Approved demo config missing: $configPath" }
$demo = Get-Content $configPath -Raw | ConvertFrom-Json
if ($demo.scenario -ne "normal" -or $demo.seed -notin 100..109) {
    throw "demo_config.json must specify the approved normal scenario and a tuning seed 100-109."
}
$runInfo = [ordered]@{
    run_id = $runId
    started_at_utc = $startupStartedAt.ToUniversalTime().ToString("o")
    commit_sha = (git rev-parse HEAD).Trim()
    working_tree_status = @(git status --porcelain)
    scenario = $demo.scenario
    seed = $demo.seed
    policy = $demo.policy
    configured_demo_duration_s = $demo.demo_duration_s
    result = "running"
}
$runInfo | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $runInfoPath -Encoding UTF8
$network = Join-Path $root $demo.network
$routes = Join-Path $root "sim\output\mvp_startup_seed$($demo.seed).rou.xml"
New-Item -ItemType Directory -Force (Split-Path $routes) | Out-Null
if (-not (Test-Path $network)) { throw "SUMO network missing: $network" }
if (-not (Test-Path $routes)) {
    $randomTrips = Join-Path $env:SUMO_HOME "tools\randomTrips.py"
    if (-not (Test-Path $randomTrips)) { throw "SUMO randomTrips.py missing: $randomTrips" }
    & python $randomTrips --net-file $network --route-file $routes --begin 0 --end $demo.demo_duration_s --period 2 --seed $demo.seed
    if ($LASTEXITCODE -ne 0) { throw "randomTrips failed with exit code $LASTEXITCODE" }
} else {
    Write-StartupLog "Reusing demo routes: $routes"
}

Write-StartupLog "Starting Docker Compose services"
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { throw "docker compose up failed with exit code $LASTEXITCODE" }

$deadline = (Get-Date).AddSeconds(120)
$dashboardError = "dashboard health check has not completed"
do {
    $statusLines = @(docker compose ps --format json)
    if ($LASTEXITCODE -eq 0) {
        $statusLines | Out-File -FilePath (Join-Path $logDir "compose-status.jsonl")
    }
    $healthStates = @(docker inspect vyro-mosquitto vyro-backend --format '{{.State.Health.Status}}' 2>&1)
    $servicesHealthy = (
        $LASTEXITCODE -eq 0 -and
        $healthStates.Count -eq 2 -and
        @($healthStates | Where-Object { $_ -ne "healthy" }).Count -eq 0
    )
    if ($servicesHealthy) {
        try {
            $dashboardResponse = Invoke-WebRequest -Uri "http://127.0.0.1:5173/" -TimeoutSec 3 -UseBasicParsing
            if ($dashboardResponse.StatusCode -eq 200) { break }
        } catch {
            $dashboardError = $_.Exception.Message
        }
    }
    Start-Sleep -Seconds 2
} while ((Get-Date) -lt $deadline)
if ((Get-Date) -ge $deadline) {
    docker compose ps
    docker compose logs --tail 100
    throw "Docker services and dashboard did not become healthy within 120 seconds. Last dashboard error: $dashboardError. See $logDir for status evidence."
}

Stop-ExistingBridge
$bridgeArgs = @("`"$root\sim\sumo_mqtt_bridge.py`"", "`"$network`"", "`"$routes`"", "--host", $env:MQTT_HOST, "--port", $env:MQTT_PORT, "--end", $demo.demo_duration_s)
$bridgeProcess = Start-Process -FilePath "python" -ArgumentList $bridgeArgs -WorkingDirectory $root -RedirectStandardOutput $bridgeLog -RedirectStandardError $bridgeErrorLog -PassThru
Set-Content -LiteralPath $pidFile -Value $bridgeProcess.Id
Start-Sleep -Seconds 3
$bridgeProcess.Refresh()
if ($bridgeProcess.HasExited) {
    throw "SUMO bridge exited immediately with code $($bridgeProcess.ExitCode). Log: $bridgeLog"
}

Write-StartupLog "SUMO bridge started as PID $($bridgeProcess.Id)"
if (-not $SkipSmoke) {
    & python scripts\smoke_mvp.py --full --timeout 60 --mqtt-host $env:MQTT_HOST --mqtt-port $env:MQTT_PORT --scenario $demo.scenario --policy $demo.policy 2>&1 | Tee-Object -FilePath $smokeLog
    if ($LASTEXITCODE -ne 0) {
        throw "Full MVP smoke test failed. Diagnostics: $startupLog and $bridgeLog"
    }
    $runInfo.result = "startup_and_smoke_passed"
} else {
    $runInfo.result = "startup_passed_smoke_skipped"
}
$runInfo.bridge_pid = $bridgeProcess.Id
$runInfo.startup_duration_s = [math]::Round(((Get-Date) - $startupStartedAt).TotalSeconds, 3)
$runInfo.dashboard_url = "http://127.0.0.1:5173"
$runInfo | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $runInfoPath -Encoding UTF8
if ($WaitForCompletion) {
    Write-StartupLog "Waiting for the configured SUMO simulation to finish"
    $bridgeProcess.WaitForExit()
    $bridgeProcess.Refresh()
    if ($null -ne $bridgeProcess.ExitCode -and $bridgeProcess.ExitCode -ne 0) {
        throw "SUMO bridge exited with code $($bridgeProcess.ExitCode). Log: $bridgeLog"
    }

    $finalBridgeLines = Get-Content -LiteralPath $bridgeLog -Tail 100
    $lastBridgeTick = $finalBridgeLines |
        Where-Object { $_ -match "bridge_tick.*sim_time=" } |
        Select-Object -Last 1
    if (
        -not $lastBridgeTick -or
        $lastBridgeTick -notmatch "sim_time=$($demo.demo_duration_s)\.000" -or
        $lastBridgeTick -notmatch "end_reached.*True"
    ) {
        throw "SUMO bridge exited without reaching the configured $($demo.demo_duration_s)-second end. Log: $bridgeLog"
    }
    if ($null -eq $bridgeProcess.ExitCode) {
        Write-StartupLog "Bridge exit code is unavailable with redirected output; final simulation-end evidence was verified"
    }

    $stopScenario = @{
        name = $demo.scenario
        action = "stop"
        policy = $demo.policy
    } | ConvertTo-Json -Compress
    $scenarioState = Invoke-RestMethod `
        -Uri "http://127.0.0.1:8000/scenario" `
        -Method Post `
        -ContentType "application/json" `
        -Body $stopScenario `
        -TimeoutSec 5
    if ($scenarioState.status -ne "stopped") {
        throw "Backend did not stop the orchestrator after SUMO completion. Inspect $startupLog and $bridgeLog"
    }

    $runInfo.simulation_time_reached_s = [double]$demo.demo_duration_s
    $runInfo.bridge_end_reached = $true
    $runInfo.orchestrator_stopped_at_utc = (Get-Date).ToUniversalTime().ToString("o")
    $runInfo.result = "full_simulation_and_smoke_passed"
    $runInfo | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $runInfoPath -Encoding UTF8
    Write-StartupLog "SUMO completed and the orchestrator was stopped cleanly"
}
Write-StartupLog "VYRO MVP dashboard: http://127.0.0.1:5173"
