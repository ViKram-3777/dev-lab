"""Apply a Plan to the filesystem (journaling every step) and undo a finished run."""
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class RunResult:
    run_id: "int | None"
    done: int = 0
    failed: int = 0
    skipped: int = 0
    bytes: int = 0
    errors: list = field(default_factory=list)


def apply_plan(plan, journal, *, mode="organize"):
    """Move/copy every actionable item. One failing file never aborts the run; nothing is ever overwritten."""
    todo = plan.actionable
    result = RunResult(run_id=None, skipped=len(plan.items) - len(todo))
    if not todo:
        return result
    result.run_id = journal.start_run(mode, plan.source, plan.target)
    for item in todo:
        status, message = "done", item.reason
        try:
            if os.path.lexists(item.dst):  # appeared since planning: refuse instead of overwriting
                raise FileExistsError("destination appeared after planning")
            item.dst.parent.mkdir(parents=True, exist_ok=True)
            if item.outcome == "copy":
                shutil.copy2(item.src, item.dst)
            else:
                shutil.move(os.fspath(item.src), os.fspath(item.dst))
        except OSError as exc:
            status, message = "failed", str(exc)
            result.failed += 1
            result.errors.append(f"{item.src.name}: {exc}")
        else:
            result.done += 1
            result.bytes += item.size
        journal.add_operation(result.run_id, rule=item.rule, action=item.outcome, src=item.src, dst=item.dst,
                              size=item.size, status=status, message=message)
    journal.finish_run(result.run_id)
    return result


@dataclass
class UndoResult:
    run_id: int
    undone: int = 0
    failed: int = 0
    messages: list = field(default_factory=list)


def _prune_empty_dirs(directory, stop):
    """Remove folders the run created if they are now empty (never the target root itself)."""
    while directory != stop and stop in directory.parents:
        try:
            directory.rmdir()
        except OSError:
            break
        directory = directory.parent


def undo_run(journal, run_id):
    """Reverse a run: move files back (never overwriting) and delete copies we made. Partial undo is allowed."""
    run = journal.get_run(run_id)
    if run is None:
        raise LookupError(f"run {run_id} not found")
    if run["undone"]:
        raise ValueError(f"run {run_id} has already been undone")
    target = Path(run["target"])
    result = UndoResult(run_id)
    for op in reversed([o for o in journal.operations(run_id) if o["status"] == "done"]):
        src, dst = Path(op["src"]), Path(op["dst"])
        problem = None
        try:
            if not os.path.lexists(dst):
                problem = "file is no longer at its new location"
            elif op["action"] == "copy":
                if dst.stat().st_size != op["size"]:
                    problem = "copy was modified since; left in place"
                else:
                    dst.unlink()
            elif os.path.lexists(src):
                problem = "something already exists at the original location"
            elif dst.stat().st_size != op["size"]:
                problem = "file changed since it was organized; left in place"
            else:
                src.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(os.fspath(dst), os.fspath(src))
            if problem is None:
                _prune_empty_dirs(dst.parent, target)
        except OSError as exc:
            problem = str(exc)
        if problem:
            result.failed += 1
            result.messages.append(f"{dst.name}: {problem}")
            journal.set_operation_status(op["id"], "undo_failed", problem)
        else:
            result.undone += 1
            journal.set_operation_status(op["id"], "undone")
    if result.failed == 0:
        journal.mark_undone(run_id)
    return result
