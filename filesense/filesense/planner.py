"""Turn a folder + rules into a Plan (what WOULD happen). Nothing here touches the filesystem except reading."""
import fnmatch
import os
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .rules import find_rule, render_destination
from .util import split_name


@dataclass
class Item:
    src: Path
    size: int
    mtime_ns: int
    outcome: str                 # "move" | "copy" | "skip"
    rule: "str | None" = None
    dst: "Path | None" = None
    reason: str = ""


@dataclass
class Plan:
    source: Path
    target: Path
    items: list = field(default_factory=list)

    @property
    def actionable(self):
        return [i for i in self.items if i.outcome != "skip"]

    def summary(self):
        todo = self.actionable
        return {"files": len(todo), "bytes": sum(i.size for i in todo), "skipped": len(self.items) - len(todo),
                "by_rule": dict(Counter(i.rule for i in todo)),
                "skip_reasons": dict(Counter(i.reason for i in self.items if i.outcome == "skip"))}


def unique_destination(dst, claimed):
    """Never overwrite: 'a.pdf' -> 'a (1).pdf' -> 'a (2).pdf' (also avoids names claimed in the same run)."""
    candidate, (stem, suffix), n = dst, split_name(dst.name), 0
    while candidate in claimed or os.path.lexists(candidate):
        n += 1
        candidate = dst.with_name(f"{stem} ({n}){suffix}")
    return candidate


def _is_inside(path, folder):
    return folder is not None and (path == folder or folder in path.parents)


def walk(source, target, recursive):
    """Yield (path, stat, kind) with kind in {'file', 'symlink', 'error'}. Never follows symlinks."""
    exclude = target if target != source else None
    stack = [source]
    while stack:
        directory = stack.pop()
        try:
            entries = sorted(os.scandir(directory), key=lambda e: e.name.lower())
        except OSError as exc:
            yield directory, None, f"error: cannot read folder ({exc.strerror})"
            continue
        subdirs = []
        for entry in entries:
            path = Path(entry.path)
            if entry.is_symlink():
                yield path, None, "symlink"
            elif entry.is_dir(follow_symlinks=False):
                if recursive and not entry.name.startswith(".") and not _is_inside(path.resolve(), exclude):
                    subdirs.append(path)
            elif entry.is_file(follow_symlinks=False):
                try:
                    yield path, entry.stat(follow_symlinks=False), "file"
                except OSError as exc:
                    yield path, None, f"error: {exc.strerror}"
        stack.extend(reversed(subdirs))


def build_plan(source, target, config, *, recursive=False, now=None, only=None, conflict=None):
    """`only` restricts planning to specific files (used by the watcher); `now` is injectable for tests."""
    source, target = Path(source).resolve(), Path(target).resolve()
    now = time.time() if now is None else now
    policy = conflict or config.settings.conflict
    plan, claimed = Plan(source, target), set()

    for path, st, kind in walk(source, target, recursive):
        if only is not None and path not in only:
            continue
        if kind == "symlink":
            plan.items.append(Item(path, 0, 0, "skip", reason="symbolic link (never followed)"))
            continue
        if st is None:
            plan.items.append(Item(path, 0, 0, "skip", reason=kind))
            continue
        base = {"src": path, "size": st.st_size, "mtime_ns": st.st_mtime_ns}
        name, age = path.name, now - st.st_mtime_ns / 1e9
        if any(fnmatch.fnmatch(name.lower(), pattern.lower()) for pattern in config.settings.ignore):
            plan.items.append(Item(**base, outcome="skip", reason="ignored by settings"))
            continue
        if age < config.settings.min_age_seconds:
            plan.items.append(Item(**base, outcome="skip", reason="modified recently (may still be written)"))
            continue
        rule = find_rule(config.rules, name, st.st_size, age)
        if rule is None:
            plan.items.append(Item(**base, outcome="skip", reason="no matching rule"))
            continue
        dst = target.joinpath(*render_destination(rule, name, st.st_mtime_ns), name)
        if dst == path:
            plan.items.append(Item(**base, outcome="skip", rule=rule.name, reason="already in place"))
            continue
        note = ""
        if os.path.lexists(dst) or dst in claimed:
            if policy == "skip":
                plan.items.append(Item(**base, outcome="skip", rule=rule.name, reason="destination already exists"))
                continue
            dst, note = unique_destination(dst, claimed), "renamed to avoid overwriting"
        claimed.add(dst)
        plan.items.append(Item(**base, outcome=rule.action, rule=rule.name, dst=dst, reason=note))
    return plan
