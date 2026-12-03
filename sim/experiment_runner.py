"""Reproducible SUMO experiment metadata and policy runner."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path

from vyro_controller.seeds import HELD_OUT_SEEDS, TUNING_SEEDS

try:
    from .headless_runner import run_headless, write_metrics
except ImportError:
    from headless_runner import run_headless, write_metrics


def git_revision(root: Path) -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def is_worktree_clean(root: Path) -> bool:
    result = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    return not result.stdout.strip()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dependency_versions() -> dict[str, str]:
    from importlib.metadata import PackageNotFoundError, version

    versions: dict[str, str] = {"python": sys.version.split()[0]}
    for package in (
        "paho-mqtt",
        "pydantic",
        "sumolib",
        "traci",
        "pytest",
        "ruff",
    ):
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            versions[package] = "not-installed"
    try:
        import libsumo

        versions["libsumo"] = str(libsumo.getVersion()[1])
    except ImportError:
        versions["libsumo"] = "not-importable"
    return versions


def _relative_path(path: Path, root: Path) -> Path:
    try:
        return path.resolve().relative_to(root.resolve())
    except ValueError:
        return path.resolve()


def run_experiment(
    *,
    root: Path,
    network_file: Path,
    routes_file: Path,
    signals_file: Path,
    policy: str,
    scenario: str,
    seed: int,
    end_s: int,
    output_dir: Path,
    additional_files: Path | None = None,
    runner: Callable[..., Mapping[str, object]] = run_headless,
) -> dict[str, object]:
    if policy not in {"fixed", "vyro"}:
        raise ValueError("policy must be fixed or vyro")
    if scenario not in {"normal", "heavy"}:
        raise ValueError("scenario must be normal or heavy")
    if seed in HELD_OUT_SEEDS:
        raise ValueError("HELD_OUT_SEEDS are reserved for the final post-MVP experiment")
    if seed not in TUNING_SEEDS:
        raise ValueError("MVP evaluation experiments may use TUNING_SEEDS only")

    if additional_files is None:
        candidate = (
            signals_file.resolve().parent
            / "plans"
            / "yerevan_v0_webster.add.xml"
        )
        additional_files = candidate if candidate.is_file() else None
    elif not additional_files.is_file():
        raise FileNotFoundError(additional_files)

    run_id = f"{scenario}_{policy}_seed{seed}"
    run_dir = output_dir / run_id
    if run_dir.exists():
        raise FileExistsError(f"Refusing to overwrite experiment evidence: {run_dir}")
    run_dir.mkdir(parents=True, exist_ok=True)
    metrics = runner(
        network_file=network_file,
        routes_file=routes_file,
        signals_file=signals_file,
        policy=policy,
        seed=seed,
        end_s=end_s,
        additional_files=additional_files,
        evidence_dir=run_dir,
    )
    completion_file = run_dir / "completion.json"
    if runner is run_headless and not completion_file.is_file():
        raise RuntimeError("headless simulation did not preserve completion evidence")
    completion = (
        json.loads(completion_file.read_text(encoding="utf-8"))
        if completion_file.is_file()
        else None
    )
    write_metrics(run_dir / "metrics.csv", metrics)
    source_files = (
        root / "sim" / "experiment_runner.py",
        root / "sim" / "headless_runner.py",
        root / "sim" / "tripinfo_to_metrics.py",
        root / "controller" / "src" / "vyro_controller" / "decide.py",
        root / "controller" / "src" / "vyro_controller" / "pressure.py",
        root / "controller" / "src" / "vyro_controller" / "safety.py",
        root / "controller" / "src" / "vyro_controller" / "sumo_config.py",
    )
    rerun_command = (
        f'python sim/experiment_runner.py --policy {policy} '
        f'--scenario {scenario} --seed {seed} --end {end_s} '
        f'--routes "{_relative_path(routes_file, root).as_posix()}" '
        f'--output "<output-directory>"'
    )
    if additional_files is not None:
        rerun_command += (
            f' --additional-files '
            f'"{_relative_path(additional_files, root).as_posix()}"'
        )
    record: dict[str, object] = {
        "run_id": run_id,
        "policy": policy,
        "scenario": scenario,
        "seed": seed,
        "end_s": end_s,
        "git_revision": git_revision(root),
        "git_worktree_clean": is_worktree_clean(root),
        "dependency_versions": dependency_versions(),
        "libsumo_version": (
            completion.get("libsumo_version") if completion is not None else None
        ),
        "completion_evidence": completion,
        "source_sha256": {
            _relative_path(path, root).as_posix(): sha256_file(path)
            for path in source_files
        },
        "input_sha256": {
            "network": sha256_file(network_file),
            "signals": sha256_file(signals_file),
            "routes": sha256_file(routes_file),
            "additional_files": (
                sha256_file(additional_files)
                if additional_files is not None
                else None
            ),
        },
        "rerun_command": rerun_command,
        "network": str(_relative_path(network_file, root)),
        "signals": str(_relative_path(signals_file, root)),
        "routes": str(_relative_path(routes_file, root)),
        "additional_files": (
            _relative_path(additional_files, root).as_posix()
            if additional_files is not None
            else None
        ),
        "created_at": datetime.now(UTC).isoformat(),
    }
    (run_dir / "run.json").write_text(
        json.dumps(record, indent=2) + "\n",
        encoding="utf-8",
    )
    return record


def run_experiment_matrix(
    *,
    root: Path,
    network_file: Path,
    signals_file: Path,
    scenario: str,
    seeds: list[int],
    routes_template: str,
    end_s: int,
    output_dir: Path,
    policies: tuple[str, ...] = ("fixed", "vyro"),
    additional_files: Path | None = None,
    runner: Callable[..., Mapping[str, object]] = run_headless,
) -> list[dict[str, object]]:
    if not seeds:
        raise ValueError("at least one seed is required")
    if len(set(seeds)) != len(seeds):
        raise ValueError("seed list must not contain duplicates")
    if len(seeds) > 1 and "{seed}" not in routes_template:
        raise ValueError("multi-seed runs require a routes path containing {seed}")
    records: list[dict[str, object]] = []
    for seed in seeds:
        routes_file = Path(
            routes_template.format(seed=seed, scenario=scenario)
        ).resolve()
        for policy in policies:
            records.append(
                run_experiment(
                    root=root,
                    network_file=network_file,
                    routes_file=routes_file,
                    signals_file=signals_file,
                    policy=policy,
                    scenario=scenario,
                    seed=seed,
                    end_s=end_s,
                    output_dir=output_dir,
                    additional_files=additional_files,
                    runner=runner,
                )
            )
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", choices=("fixed", "vyro", "both"), required=True)
    parser.add_argument("--scenario", choices=("normal", "heavy"), required=True)
    seed_group = parser.add_mutually_exclusive_group(required=True)
    seed_group.add_argument("--seed", type=int)
    seed_group.add_argument("--seeds", type=int, nargs="+")
    parser.add_argument("--end", type=int, default=1800)
    parser.add_argument(
        "--routes",
        required=True,
        help="route file; supports {seed} and {scenario}",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("results") / "mvp",
    )
    parser.add_argument(
        "--additional-files",
        type=Path,
        help="optional SUMO additional file; defaults to the canonical Webster plan",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    policies = ("fixed", "vyro") if args.policy == "both" else (args.policy,)
    seeds = args.seeds if args.seeds is not None else [args.seed]
    records = run_experiment_matrix(
        root=root,
        network_file=root / "sim" / "net" / "yerevan_v0.net.xml",
        signals_file=root / "sim" / "signals.json",
        scenario=args.scenario,
        seeds=seeds,
        routes_template=args.routes,
        end_s=args.end,
        output_dir=args.output.resolve(),
        policies=policies,
        additional_files=args.additional_files,
    )
    print(json.dumps(records, indent=2))


if __name__ == "__main__":
    main()
