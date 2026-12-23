"""Exercise only a fresh, uniquely named Docker Compose project on private loopback ports."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORTS = {"mosquitto": (28884, 1883), "backend": (28880, 8000), "dashboard": (25783, 80)}


def environment(out: Path) -> dict[str, str]:
    overlay = out / "isolated.yaml"
    project = out.name
    overlay.write_text("services:\n" + "".join(
        f"  {service}:\n    container_name: {project}-{service}\n"
        f'    ports: !override ["127.0.0.1:{host}:{internal}"]\n'
        for service, (host, internal) in PORTS.items()
    ), encoding="utf8")
    env = os.environ.copy()
    for key in ("MQTT_USERNAME", "MQTT_PASSWORD", "COMPOSE_PROFILES", "COMPOSE_ENV_FILES"):
        env.pop(key, None)
    env.update(
        COMPOSE_PROJECT_NAME=project,
        COMPOSE_PATH_SEPARATOR=os.pathsep,
        COMPOSE_FILE=os.pathsep.join(map(str, [ROOT / "compose.yaml", overlay])),
        VYRO_QA_PROJECT=project,
        VYRO_API_PORT="28880", VYRO_DASHBOARD_PORT="25783",
        MQTT_HOST="127.0.0.1", MQTT_PORT="28884", NO_PROXY="127.0.0.1,localhost",
        PATH=str(Path(sys.executable).parent) + os.pathsep + env["PATH"],
        PYTHONPATH=os.pathsep.join(map(str, [ROOT, ROOT / "controller/src", ROOT / "backend/src"])),
    )
    return env


def validate(config: dict, project: str) -> None:
    if config["name"] != project or set(config["services"]) != set(PORTS):
        raise ValueError("Unexpected Compose project or services")
    for name, (port, target) in PORTS.items():
        service = config["services"][name]
        bindings = [(p["host_ip"], int(p["published"]), p["target"]) for p in service["ports"]]
        if service["container_name"] != f"{project}-{name}" or bindings != [
            ("127.0.0.1", port, target)
        ]:
            raise ValueError(f"Unsafe binding for {name}")
        for volume in service.get("volumes", []):
            if volume["type"] == "bind" and not volume.get("read_only"):
                raise ValueError("Unexpected writable host mount")
    if set(config["volumes"]) != {"backend-data", "mosquitto-data"}:
        raise ValueError("Unexpected volumes")
    for name, spec in config["volumes"].items():
        if spec.get("external") or spec.get("name") != f"{project}_{name}":
            raise ValueError("Refusing shared volume")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("config", "load", "fallback", "demo"))
    parser.add_argument("--reference-routes", type=Path)
    parser.add_argument("--receipt", type=Path, help="New file recording the isolated project ID")
    parser.add_argument("--no-cache", action="store_true", help="Rebuild isolated images first")
    args = parser.parse_args()
    project = "vyroqa" + secrets.token_hex(6)
    out = ROOT / "sim/output/candidate" / project
    out.mkdir(parents=True)
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as receipt:
            receipt.write(project)
    env = environment(out)
    print(f"{args.mode} evidence at {out}", flush=True)

    def run(*cmd: str, capture: bool = False) -> bytes:
        return subprocess.run(cmd, cwd=ROOT, env=env, check=True,
                              stdout=subprocess.PIPE if capture else None).stdout or b""

    def compose(*cmd: str, capture: bool = False) -> bytes:
        return run("docker", "compose", *cmd, capture=capture)

    def save(name: str, result: object) -> None:
        (out / f"{name}.json").write_text(json.dumps(result, indent=2), encoding="utf8")

    # The rendered configuration contains credentials. Never print or archive it.
    validate(json.loads(compose("config", "--format", "json", capture=True)), project)
    save("isolation", dict(project=project, mode=args.mode, ports=PORTS))
    if args.mode == "config":
        save("result", {"completed": True, "mode": args.mode})
        return
    if args.mode == "demo" and not (args.reference_routes and args.reference_routes.is_file()):
        parser.error("Demo requires --reference-routes from the stored reference")
    run("docker", "version", "--format", "{{.Server.Version}}")
    for port, _ in PORTS.values():
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    if compose("ps", "--all", "-q", capture=True).strip():
        raise RuntimeError("Project already in use")
    if run("docker", "volume", "ls", "--format", "{{.Name}}", capture=True).decode().find(
        project + "_"
    ) != -1:
        raise RuntimeError("Volume already in use")

    def backend(code: str) -> bytes:
        return compose("exec", "-T", "backend", "python", "-c", code, capture=True)

    def sources() -> None:
        files = [
            p.relative_to(ROOT).as_posix()
            for d in ("backend", "controller")
            for p in (ROOT / d / "src").rglob("*.py")
        ] + ["sim/signals.json", "backend/requirements.lock"]
        hashes = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in files}
        seen = json.loads(backend(
            "import json,hashlib,pathlib;print(json.dumps({p:hashlib.sha256("
            f"pathlib.Path(p).read_bytes()).hexdigest() for p in {files!r}" + "}))"
        ))
        save("source-check", {"expected": hashes, "image": seen})
        if seen != hashes:
            raise RuntimeError("Source mismatch")
        for path in ["/", "/api/health", "/yerevan_network.geojson", "/mvp-verified.csv"]:
            with urllib.request.urlopen("http://127.0.0.1:25783" + path, timeout=10) as response:
                body = response.read()
            if not body or (path == "/api/health" and json.loads(body)["mqtt_connected"] != "true"):
                raise RuntimeError(f"Bad proxy response at {path}")
            if path.endswith((".csv", ".geojson")) and body != (
                ROOT / "dashboard/public" / path[1:]
            ).read_bytes():
                raise RuntimeError(f"Stale image data at {path}")

    run(sys.executable, "-m", "sim.verify_mvp", "results/mvp", "--check-docs", "--dashboard")
    try:
        if args.no_cache:
            compose("build", "--no-cache")
            save("rebuild", {"no_cache": True, "completed": True})
        if args.mode == "demo":
            for i in range(1, 4):
                run("powershell.exe", "-NoProfile", "-File", "scripts/start_mvp.ps1",
                    "-WaitForCompletion")
                runs = sorted((ROOT / "sim/output/mvp-startup" / project).glob("*/run-info.json"))
                if len(runs) != i:
                    raise RuntimeError("Missing demo evidence")
                info = json.loads(runs[-1].read_text(encoding="utf-8-sig"))
                if info["result"] != "full_simulation_and_smoke_passed":
                    raise RuntimeError("Incomplete demo")
                sources()
                from sim.verify_demo import demo_reference

                save(f"parity-{i}", json.loads(run(
                    sys.executable, "-m", "sim.verify_demo",
                    str(demo_reference(ROOT, info["commit_sha"])),
                    str(args.reference_routes.resolve()), info["routes_file"],
                    str(runs[-1].parent / "tripinfo.xml"), capture=True,
                )))
        else:
            compose("up", "--wait", "--build", "--wait-timeout", "150")
            sources()
            # Run inside the fresh service with its configured credentials.
            compose("exec", "-T", "backend", "python", "-m", "vyro_backend.hello_mqtt",
                    "--host", "mosquitto", "--port", "1883")
            save("hello", {"qos": 1, "matched": True})
            if args.mode == "fallback":
                run(sys.executable, "scripts/run_m1_live.py", "--docker-services",
                    "--broker-port", "28884", "--live-seconds", "300", "--broker-kill-after",
                    "240", "--seed", "102", "--output-dir", str(out / "fallback"))
                sources()
            else:
                for i in range(1, 4):
                    summary = out / f"load-{i}.json"
                    run(sys.executable, "scripts/load_test_mqtt.py", "--port", "28884", "--rate",
                        "1550", "--duration-s", "60", "--output", str(summary),
                        "--raw-output", str(out / f"samples-{i}.jsonl"))
                    save(f"validated-{i}", json.loads(run(
                        sys.executable, "-m", "scripts.check_saved_runs",
                        "--load-window", str(summary), str(out / f"samples-{i}.jsonl"),
                        capture=True,
                    )))
            query = (
                "import sqlite3,json; c=sqlite3.connect('file:/app/data/vyro_messages.db?mode=ro',"
                "uri=True);print(json.dumps([c.execute('pragma integrity_check').fetchone()[0],"
                "c.execute('select count(*) from received_messages').fetchone()[0]]))"
            )
            before = json.loads(backend(query))
            compose("stop", "backend")
            compose("up", "--wait", "backend")
            after = json.loads(backend(query))
            save("restart", dict(before=before, after=after))
            if before[0] != "ok" or after[0] != "ok" or not 0 < before[1] <= after[1]:
                raise RuntimeError("Persistent storage verification failed")
            sources()
        save("result", {"completed": True, "mode": args.mode})
    finally:
        # No down -v. Leave evidence volumes intact and never address the existing stack.
        compose("down", "--timeout", "30")


if __name__ == "__main__":
    main()
