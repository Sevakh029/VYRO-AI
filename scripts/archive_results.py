"""Create reproducible SHA-256 checksums for an MVP result directory."""

import argparse
import hashlib
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    directory = args.directory.resolve()
    if not directory.is_dir():
        raise SystemExit(f"Result directory not found: {directory}")

    output = (args.output or directory / "SHA256SUMS").resolve()
    lines = []
    for path in sorted(directory.rglob("*")):
        if path.is_file() and path.resolve() != output:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            lines.append(f"{digest}  {path.relative_to(directory).as_posix()}")
    output.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
