#!/usr/bin/env python3
"""
Repair Python files that contain Windows-1252 byte 0x97 (bad em-dash) or other
invalid UTF-8. Run inside the backend container on production:

  docker compose exec backend python scripts/fix_invalid_utf8.py

Then restart:
  docker compose restart backend
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]

# Windows-1252 0x97 is often a mangled em-dash; map to ASCII hyphen.
REPLACEMENTS = {
    "\x97": "-",   # win-1252 em dash saved as raw byte in UTF-8 context
    "\u2014": "-", # em dash
    "\u2013": "-", # en dash
    "\u2026": "...",  # ellipsis
    "\u2192": "->",   # arrow
}


def repair_bytes(data: bytes) -> tuple[bytes, bool]:
    """Return repaired UTF-8 bytes and whether anything changed."""
    try:
        text = data.decode("utf-8")
        changed = False
        for old, new in REPLACEMENTS.items():
            if old in text:
                text = text.replace(old, new)
                changed = True
        return text.encode("utf-8"), changed
    except UnicodeDecodeError:
        # Decode as latin-1 (preserves every byte), fix, re-encode as UTF-8.
        text = data.decode("latin-1")
        for old, new in REPLACEMENTS.items():
            text = text.replace(old, new)
        return text.encode("utf-8"), True


def main() -> int:
    fixed: list[str] = []
    still_bad: list[str] = []

    for path in sorted(ROOT.rglob("*.py")):
        if ".venv" in path.parts or "__pycache__" in path.parts:
            continue
        raw = path.read_bytes()
        try:
            raw.decode("utf-8")
            new_raw, changed = repair_bytes(raw)
            if changed:
                path.write_bytes(new_raw)
                fixed.append(str(path.relative_to(ROOT)))
            continue
        except UnicodeDecodeError:
            pass

        new_raw, _ = repair_bytes(raw)
        try:
            new_raw.decode("utf-8")
            path.write_bytes(new_raw)
            fixed.append(str(path.relative_to(ROOT)))
        except UnicodeDecodeError as exc:
            still_bad.append(f"{path.relative_to(ROOT)}: {exc}")

    if fixed:
        print("Fixed files:")
        for f in fixed:
            print(f"  {f}")
    else:
        print("No files needed repair.")

    if still_bad:
        print("\nStill invalid (manual fix needed):", file=sys.stderr)
        for line in still_bad:
            print(f"  {line}", file=sys.stderr)
        return 1

    print(f"\nDone. Re-run: python scripts/validate_utf8.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
