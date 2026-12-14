$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".env")) {
    throw "Missing .env. Copy .env.example to .env and set MQTT_USERNAME and MQTT_PASSWORD."
}

Get-Content ".env" | Where-Object { $_ -match "^[A-Za-z_][A-Za-z0-9_]*=" } | ForEach-Object {
    $name, $value = $_ -split "=", 2
    [Environment]::SetEnvironmentVariable($name.Trim(), $value.Trim().Trim('"'), "Process")
}
if (-not $env:MQTT_HOST) { $env:MQTT_HOST = "127.0.0.1" }
if (-not $env:MQTT_PORT) { $env:MQTT_PORT = "1884" }

docker compose up -d --build

if (-not $env:SUMO_HOME) {
    throw "SUMO_HOME is not set."
}

$demoConfigPath = Join-Path $root "sim\demo_mvp.json"
$demo = Get-Content -Raw $demoConfigPath | ConvertFrom-Json

if ($demo.scenario -ne "normal" -or $demo.policy -ne "vyro") {
    throw "Frozen MVP demo config must use normal scenario and vyro policy."
}
if ($demo.seed -ne 102 -or $demo.duration_seconds -ne 600) {
    throw "Frozen MVP demo config must use seed 102 and a 600-second duration."
}

$routes = Join-Path $root $demo.routes_file
New-Item -ItemType Directory -Force (Join-Path $root "sim\output") | Out-Null
$network = Join-Path $root $demo.network_file
$randomTrips = Join-Path $env:SUMO_HOME "tools\randomTrips.py"
$python = "python"

& $python $randomTrips --net-file $network --route-file $routes --begin 0 --end $demo.duration_seconds --period $demo.demand_period_seconds --seed $demo.seed --validate --threads 1
if ($LASTEXITCODE -ne 0) { throw "randomTrips failed." }

$env:PYTHONPATH = "backend/src"
Start-Process -FilePath "python" -ArgumentList "sim\sumo_mqtt_bridge.py", $network, $routes, "--signals", (Join-Path $root $demo.signals_file), "--end", $demo.duration_seconds, "--realtime-delay", "1", "--tripinfo-output", (Join-Path $root "sim\output\mvp-normal-seed102-tripinfo.xml") -WorkingDirectory $root -ErrorAction Stop
Write-Host "VYRO MVP dashboard: http://127.0.0.1:5173"
