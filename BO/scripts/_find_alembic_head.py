"""Print alembic revision heads (revisions nothing points back to)."""
from __future__ import annotations

import os
import re

VERSIONS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "alembic", "versions")


def main() -> None:
    revisions: dict[str, str] = {}
    down_revisions: set[str] = set()
    for filename in os.listdir(VERSIONS_DIR):
        if not filename.endswith(".py"):
            continue
        with open(os.path.join(VERSIONS_DIR, filename), encoding="utf-8") as handle:
            source = handle.read()
        rev = re.search(r"^revision\s*=\s*[\"'](.+?)[\"']", source, re.M)
        down = re.search(r"^down_revision\s*=\s*[\"'](.+?)[\"']", source, re.M)
        if rev:
            revisions[rev.group(1)] = filename
        if down:
            down_revisions.add(down.group(1))
    for head in sorted(rev for rev in revisions if rev not in down_revisions):
        print(head, revisions[head])


if __name__ == "__main__":
    main()
