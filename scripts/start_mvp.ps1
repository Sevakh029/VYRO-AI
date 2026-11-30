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

$routes = Join-Path $root "sim\output\mvp.rou.xml"
New-Item -ItemType Directory -Force (Join-Path $root "sim\output") | Out-Null
$network = Join-Path $root "sim\net\yerevan_v0.net.xml"
$randomTrips = Join-Path $env:SUMO_HOME "tools\randomTrips.py"
$python = "python"

& $python $randomTrips --net-file $network --route-file $routes --begin 0 --end 600 --period 2 --seed 100 --validate --threads 1
if ($LASTEXITCODE -ne 0) { throw "randomTrips failed." }

$env:PYTHONPATH = "backend/src"
Start-Process -FilePath "python" -ArgumentList "sim\sumo_mqtt_bridge.py", $network, $routes -WorkingDirectory $root -ErrorAction Stop
Write-Host "VYRO MVP dashboard: http://127.0.0.1:5173"
