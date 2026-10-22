"""Find byte-identical files and (optionally) move the extra copies aside. Nothing is ever deleted."""
import hashlib
import os
from collections import defaultdict
from pathlib import Path

from .planner import Item, Plan, unique_destination, walk

DUPLICATES_DIR = "_Duplicates"
CHUNK = 1024 * 1024
KEEP_STRATEGIES = ("oldest", "newest", "shortest-path")


def file_hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def find_duplicates(root, *, recursive=True, min_size=1):
    """Groups of identical files. Cheap pre-filter by size, then full SHA-256 only where sizes collide."""
    root = Path(root).resolve()
    skip = root / DUPLICATES_DIR
    by_size = defaultdict(list)
    for path, st, kind in walk(root, skip, recursive):
        if kind == "file" and st.st_size >= min_size and not path.name.startswith("."):
            by_size[st.st_size].append((path, st))
    groups = []
    for candidates in by_size.values():
        if len(candidates) < 2:
            continue
        by_hash = defaultdict(list)
        for path, st in candidates:
            try:
                by_hash[file_hash(path)].append((path, st))
            except OSError:
                continue
        groups.extend(sorted(g, key=lambda e: str(e[0])) for g in by_hash.values() if len(g) > 1)
    return sorted(groups, key=lambda g: str(g[0][0]))


def _keeper(group, strategy):
    if strategy == "newest":
        return max(group, key=lambda e: (e[1].st_mtime_ns, str(e[0])))
    if strategy == "shortest-path":
        return min(group, key=lambda e: (len(str(e[0])), str(e[0])))
    return min(group, key=lambda e: (e[1].st_mtime_ns, str(e[0])))


def plan_dedupe(root, groups, keep="oldest"):
    """A Plan that moves every non-kept copy into <root>/_Duplicates (undoable like any other run)."""
    if keep not in KEEP_STRATEGIES:
        raise ValueError(f"keep must be one of {KEEP_STRATEGIES}")
    root = Path(root).resolve()
    plan, claimed = Plan(root, root), set()
    for group in groups:
        keeper = _keeper(group, keep)
        for path, st in group:
            if path == keeper[0]:
                continue
            dst = unique_destination(root / DUPLICATES_DIR / path.name, claimed)
            claimed.add(dst)
            plan.items.append(Item(path, st.st_size, st.st_mtime_ns, "move", "duplicate", dst,
                                   f"identical to {keeper[0].name}"))
    return plan
