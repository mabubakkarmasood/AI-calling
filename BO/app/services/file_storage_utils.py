"""Writable file helpers for on-disk JSON config (Docker bind-mount safe)."""
from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

_writable_cache: dict[str, Path] = {}


def _fallback_dir(subdir: str) -> Path:
    return Path("/tmp/ai_calling") / subdir


def _dedupe_dirs(dirs: list[Path]) -> list[Path]:
    out: list[Path] = []
    seen: set[str] = set()
    for d in dirs:
        key = str(d.resolve()) if d.exists() else str(d)
        if key in seen:
            continue
        seen.add(key)
        out.append(d)
    return out


def write_text_file(
    *,
    primary: Path,
    fallback_subdir: str,
    filename: str,
    content: str,
    cache_key: str,
) -> Path:
    """Write a file, retrying in /tmp when bind-mounted files are root-owned."""
    last_exc: OSError | None = None
    for directory in _dedupe_dirs([primary, _fallback_dir(fallback_subdir)]):
        path = directory / filename
        try:
            directory.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            _writable_cache[cache_key] = directory
            if directory != primary:
                logger.warning(
                    "Wrote %s using fallback dir %s (primary %s not writable)",
                    filename,
                    directory,
                    primary,
                )
            return path
        except OSError as exc:
            last_exc = exc
            logger.warning("Cannot write %s in %s: %s", filename, directory, exc)
    assert last_exc is not None
    raise last_exc
