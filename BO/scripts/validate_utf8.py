#!/usr/bin/env python3
"""Fail CI/deploy if any Python source is not valid UTF-8 (prevents 0x97 Windows dash crashes)."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def main() -> int:
    errors: list[str] = []
    for path in sorted(ROOT.rglob("*.py")):
        if ".venv" in path.parts or "__pycache__" in path.parts:
            continue
        data = path.read_bytes()
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            rel = path.relative_to(ROOT)
            errors.append(f"{rel}: {exc}")
    if errors:
        print("Invalid UTF-8 in Python files:", file=sys.stderr)
        for line in errors:
            print(f"  {line}", file=sys.stderr)
        return 1
    print(f"OK: {sum(1 for _ in ROOT.rglob('*.py'))} Python files are valid UTF-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
