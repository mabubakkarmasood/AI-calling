"""Resolve writable dirs for per-catalog dictionary JSON on disk."""
from __future__ import annotations

import os
from pathlib import Path
from uuid import UUID

from app.services.file_storage_utils import write_text_file

_APP_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_ROOT = _APP_ROOT / "data" / "catalog_dictionary"
_writable_cache: dict[str, Path] = {}


def _env_path(name: str, default: Path) -> Path:
    raw = os.environ.get(name, "").strip()
    return Path(raw) if raw else default


def _fallback_dir() -> Path:
    return Path("/tmp/ai_calling/catalog_dictionary/projects")


def dictionary_projects_primary() -> Path:
    return _env_path("CATALOG_DICTIONARY_PROJECTS_DIR", _DEFAULT_ROOT / "projects")


def dictionary_projects_dir() -> Path:
    return _writable_cache.get("dictionary_projects", dictionary_projects_primary())


def dictionary_projects_read_dirs() -> list[Path]:
    seen: set[str] = set()
    out: list[Path] = []
    for d in (dictionary_projects_dir(), _fallback_dir(), dictionary_projects_primary()):
        key = str(d.resolve()) if d.exists() else str(d)
        if key in seen:
            continue
        seen.add(key)
        out.append(d)
    return out


def dictionary_project_file(catalog_id: UUID) -> Path | None:
    name = f"{catalog_id}.json"
    for directory in dictionary_projects_read_dirs():
        path = directory / name
        if path.is_file():
            return path
    return None


def write_dictionary_file(catalog_id: UUID, content: str) -> Path:
    return write_text_file(
        primary=dictionary_projects_primary(),
        fallback_subdir="catalog_dictionary/projects",
        filename=f"{catalog_id}.json",
        content=content,
        cache_key="dictionary_projects",
    )
