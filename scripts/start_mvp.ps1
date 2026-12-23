param(
    [switch]$Stop,
    [switch]$SkipSmoke,
    [switch]$WaitForCompletion
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$stackName = "vyro"
$apiPort = 8000
$webPort = 5173
$logDir = Join-Path $root "sim\output\mvp-startup"
if ($env:VYRO_QA_PROJECT) {
    if ($env:VYRO_QA_PROJECT -notmatch '^vyroqa[0-9a-f]{12}$' -or
        $env:VYRO_QA_PROJECT -ne $env:COMPOSE_PROJECT_NAME -or -not $env:COMPOSE_FILE) {
        throw "Invalid isolated Compose context"
    }
    $stackName = $env:VYRO_QA_PROJECT
    $logDir = Join-Path $logDir $stackName
    $apiPort = 28880
    $webPort = 25783
}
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
            Where-Object {
                $_.CommandLine -like "*$bridgeScript*" -and
                $_.CommandLine.Contains($logDir + "\") -and
                ($env:VYRO_QA_PROJECT -or $_.CommandLine -notlike "*\mvp-startup\vyroqa*")
            }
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
    if ($name -in @("MQTT_USERNAME", "MQTT_PASSWORD", "MQTT_HOST", "MQTT_PORT")) {
        [Environment]::SetEnvironmentVariable($name.Trim(), $value.Trim().Trim('"'), "Process")
    }
}
if (-not $env:MQTT_USERNAME -or -not $env:MQTT_PASSWORD) {
    throw ".env must define MQTT_USERNAME and MQTT_PASSWORD."
}
$env:VYRO_API_PORT = "$apiPort"
$env:VYRO_DASHBOARD_PORT = "$webPort"
if ($env:VYRO_QA_PROJECT) {
    $env:MQTT_HOST = "127.0.0.1"
    $env:MQTT_PORT = "28884"
}
if (-not $env:MQTT_HOST) { $env:MQTT_HOST = "127.0.0.1" }
if (-not $env:MQTT_PORT) { $env:MQTT_PORT = "1884" }
$env:PYTHONPATH = "$root\backend\src;$root\controller\src;$env:PYTHONPATH"

& python -c "from paho.mqtt.client import Client; from pydantic import BaseModel; from websockets.sync.client import connect; from vyro_backend.schemas import VehicleState"
if ($LASTEXITCODE -ne 0) {
    throw "MVP Python dependencies are missing. Install them with: python -m pip install -e '.[backend,sim]'"
}

$configPath = Join-Path $root "sim\demo_mvp.json"
if (-not (Test-Path $configPath)) { throw "Approved demo config missing: $configPath" }
$demo = Get-Content $configPath -Raw | ConvertFrom-Json
if (
    $demo.scenario -ne "normal" -or
    $demo.policy -ne "vyro" -or
    $demo.seed -ne 102 -or
    $demo.duration_seconds -ne 600
) {
    throw "Approved MVP demo config must use normal/VYRO, seed 102, and 600 seconds."
}
$runInfo = [ordered]@{
    run_id = $runId
    started_at_utc = $startupStartedAt.ToUniversalTime().ToString("o")
    commit_sha = (git rev-parse HEAD).Trim()
    working_tree_status = @(git status --porcelain)
    scenario = $demo.scenario
    seed = $demo.seed
    policy = $demo.policy
    configured_demo_duration_s = $demo.duration_seconds
    result = "running"
}
$runInfo | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $runInfoPath -Encoding UTF8
$network = Join-Path $root $demo.network_file
$routes = Join-Path $evidenceDir (Split-Path -Leaf $demo.routes_file)
$signals = Join-Path $root $demo.signals_file
New-Item -ItemType Directory -Force (Split-Path $routes) | Out-Null
if (-not (Test-Path $network)) { throw "SUMO network missing: $network" }
if (-not (Test-Path $signals)) { throw "SUMO signal config missing: $signals" }
& python sim\generate_demo_routes.py --config $configPath --output-dir $evidenceDir
if ($LASTEXITCODE -ne 0) {
    throw "Canonical SUMO route generation failed with exit code $LASTEXITCODE."
}
if (-not (Test-Path $routes)) { throw "SUMO route generation did not create: $routes" }
$runInfo.routes_file = $routes

if (Test-Path "results\mvp\matrix.csv") {
    & python -m sim.verify_mvp results/mvp --dashboard
    if ($LASTEXITCODE -ne 0) { throw "Comparison evidence validation failed." }
} elseif (Test-Path "dashboard\public\mvp-verified.csv") {
    throw "Cannot verify the comparison CSV without results/mvp. Restore the evidence first."
}
Write-StartupLog "Starting Docker Compose services"
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { throw "docker compose up failed with exit code $LASTEXITCODE" }

$deadline = (Get-Date).AddSeconds(120)
$dashboardError = "dashboard health check has not completed"
do {
    $statusLines = @(docker compose ps --format json)
    if ($LASTEXITCODE -eq 0) {
        $statusLines | Out-File -FilePath (Join-Path $evidenceDir "compose-status.jsonl")
    }
    $healthStates = @(docker inspect "$stackName-mosquitto" "$stackName-backend" --format '{{.State.Health.Status}}' 2>&1)
    $servicesHealthy = (
        $LASTEXITCODE -eq 0 -and
        $healthStates.Count -eq 2 -and
        @($healthStates | Where-Object { $_ -ne "healthy" }).Count -eq 0
    )
    if ($servicesHealthy) {
        try {
            $dashboardResponse = Invoke-WebRequest -Uri "http://127.0.0.1:$webPort/" -TimeoutSec 3 -UseBasicParsing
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
$stopBeforeRun = @{
    name = $demo.scenario
    action = "stop"
    policy = $demo.policy
} | ConvertTo-Json -Compress
$scenarioState = Invoke-RestMethod `
    -Uri "http://127.0.0.1:$apiPort/scenario" `
    -Method Post `
    -ContentType "application/json" `
    -Body $stopBeforeRun `
    -TimeoutSec 5
if ($scenarioState.status -ne "stopped") {
    throw "Backend orchestrator could not be stopped before the demo."
}
$commandStatusBeforeRun = Invoke-RestMethod `
    -Uri "http://127.0.0.1:$apiPort/metrics/command-status" `
    -TimeoutSec 5
if ($commandStatusBeforeRun.orchestrator_running -or $commandStatusBeforeRun.pending_count -ne 0) {
    throw "Backend did not reach an idle command state before the demo."
}
$runInfo.fallback_count_before_simulation = [int]$commandStatusBeforeRun.fallback_count
$runInfo | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $runInfoPath -Encoding UTF8

$tripInfo = Join-Path $evidenceDir "tripinfo.xml"
$bridgeArgs = @(
    "`"$root\sim\sumo_mqtt_bridge.py`"",
    "`"$network`"",
    "`"$routes`"",
    "--scenario-label", "$($demo.scenario)",
    "--seed", "$($demo.seed)",
    "--additional-files", "`"$(Join-Path $root $demo.additional_files)`"",
    "--signals",
    "`"$signals`"",
    "--host",
    $env:MQTT_HOST,
    "--port",
    $env:MQTT_PORT,
    "--end",
    "$($demo.duration_seconds)",
    "--await-signal-batch",
    "--realtime-delay",
    "1",
    "--tripinfo-output",
    "`"$tripInfo`""
)
$bridgeProcess = Start-Process -WindowStyle Hidden -FilePath "python" -ArgumentList $bridgeArgs -WorkingDirectory $root -RedirectStandardOutput $bridgeLog -RedirectStandardError $bridgeErrorLog -PassThru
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
$runInfo.dashboard_url = "http://127.0.0.1:$webPort"
$runInfo | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $runInfoPath -Encoding UTF8
if ($WaitForCompletion) {
    Write-StartupLog "Monitoring the bridge and draining pending commands before SUMO ends"
    $drainAtSimulationTime = [double]$demo.duration_seconds - 10
    $orchestratorStopRequested = $false
    $lastSimulationTime = $null
    $bridgeStream = $null
    $bridgeReader = $null
    try {
        $bridgeStream = [System.IO.File]::Open(
            $bridgeLog,
            [System.IO.FileMode]::Open,
            [System.IO.FileAccess]::Read,
            [System.IO.FileShare]::ReadWrite
        )
        $bridgeReader = New-Object System.IO.StreamReader($bridgeStream)
        while (-not $bridgeProcess.HasExited) {
            $line = $bridgeReader.ReadLine()
            if ($null -eq $line) {
                Start-Sleep -Milliseconds 100
                $bridgeProcess.Refresh()
                continue
            }
            if ($line -match "bridge_tick.*sim_time=(\d+(?:\.\d+)?)") {
                $lastSimulationTime = [double]$matches[1]
            }
            if (
                -not $orchestratorStopRequested -and
                $null -ne $lastSimulationTime -and
                $lastSimulationTime -ge $drainAtSimulationTime
            ) {
                $stopScenario = @{
                    name = $demo.scenario
                    action = "stop"
                    policy = $demo.policy
                } | ConvertTo-Json -Compress
                $scenarioState = Invoke-RestMethod `
                    -Uri "http://127.0.0.1:$apiPort/scenario" `
                    -Method Post `
                    -ContentType "application/json" `
                    -Body $stopScenario `
                    -TimeoutSec 5
                if ($scenarioState.status -ne "stopped") {
                    throw "Backend did not stop the orchestrator for command draining."
                }
                $orchestratorStopRequested = $true
                $runInfo.orchestrator_stopped_at_simulation_s = $lastSimulationTime
                $runInfo.orchestrator_stopped_at_utc = (Get-Date).ToUniversalTime().ToString("o")

                $drainDeadline = (Get-Date).AddSeconds(10)
                do {
                    $commandStatus = Invoke-RestMethod `
                        -Uri "http://127.0.0.1:$apiPort/metrics/command-status" `
                        -TimeoutSec 5
                    if ($commandStatus.pending_count -eq 0) { break }
                    Start-Sleep -Milliseconds 200
                } while ((Get-Date) -lt $drainDeadline)
                if ($commandStatus.pending_count -ne 0) {
                    throw "Pending commands did not drain before the simulator boundary."
                }
                if ($commandStatus.orchestrator_running) {
                    throw "Backend orchestrator is still running after the stop request."
                }
                if (
                    [int]$commandStatus.fallback_count -ne
                    [int]$runInfo.fallback_count_before_simulation
                ) {
                    throw "Command timeouts occurred during the demo command drain."
                }
                $runInfo.pending_commands_after_drain = [int]$commandStatus.pending_count
                $runInfo.fallback_count_after_drain = [int]$commandStatus.fallback_count
                $runInfo | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $runInfoPath -Encoding UTF8
                Write-StartupLog "Orchestrator stopped at SUMO time $lastSimulationTime; pending commands drained"
            }
        }
        $bridgeProcess.WaitForExit()
        $bridgeProcess.Refresh()
        if ($null -ne $bridgeProcess.ExitCode -and $bridgeProcess.ExitCode -ne 0) {
            throw "SUMO bridge exited with code $($bridgeProcess.ExitCode). Log: $bridgeLog"
        }
        if (-not $orchestratorStopRequested) {
            throw "SUMO bridge ended before the command-drain point. Log: $bridgeLog"
        }
        if ($null -eq $bridgeProcess.ExitCode) {
            Write-StartupLog "Bridge exit code is unavailable with redirected output; final simulation-end evidence will be verified"
        }

        $finalBridgeLines = Get-Content -LiteralPath $bridgeLog -Tail 100
        $lastBridgeTick = $finalBridgeLines |
            Where-Object { $_ -match "bridge_tick.*sim_time=" } |
            Select-Object -Last 1
        if (
            -not $lastBridgeTick -or
            $lastBridgeTick -notmatch "sim_time=$($demo.duration_seconds)\.000" -or
            $lastBridgeTick -notmatch "end_reached.*True"
        ) {
            throw "SUMO bridge exited without reaching the configured $($demo.duration_seconds)-second end. Log: $bridgeLog"
        }
        $finalCommandStatus = Invoke-RestMethod `
            -Uri "http://127.0.0.1:$apiPort/metrics/command-status" `
            -TimeoutSec 5
        if (
            $finalCommandStatus.pending_count -ne 0 -or
            $finalCommandStatus.orchestrator_running -or
            [int]$finalCommandStatus.fallback_count -ne
            [int]$runInfo.fallback_count_before_simulation
        ) {
            throw "Final command status does not show a clean, timeout-free shutdown."
        }

        $runInfo.simulation_time_reached_s = [double]$demo.duration_seconds
        $runInfo.bridge_end_reached = $true
        $runInfo.pending_commands_at_end = [int]$finalCommandStatus.pending_count
        $runInfo.fallback_count_at_end = [int]$finalCommandStatus.fallback_count
        if ($SkipSmoke) {
            $runInfo.result = "full_simulation_passed_smoke_skipped"
        } else {
            $runInfo.result = "full_simulation_and_smoke_passed"
        }
        $runInfo | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $runInfoPath -Encoding UTF8
        Write-StartupLog "SUMO completed with no pending commands or additional timeouts"
    } catch {
        $bridgeProcess.Refresh()
        if (-not $bridgeProcess.HasExited) {
            Stop-BridgeProcessTree -ProcessId $bridgeProcess.Id
        }
        throw
    } finally {
        if ($null -ne $bridgeReader) { $bridgeReader.Dispose() }
        if ($null -ne $bridgeStream) { $bridgeStream.Dispose() }
    }
}
Write-StartupLog "VYRO MVP dashboard: http://127.0.0.1:$webPort"
