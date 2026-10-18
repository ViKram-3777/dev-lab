import os

import pytest

from filesense.executor import apply_plan, undo_run
from filesense.planner import build_plan
from tests.conftest import make_config, make_file

CONFIG = make_config()


def plan_for(folder, config=CONFIG, **kwargs):
    return build_plan(folder, kwargs.pop("target", folder), config, **kwargs)


def outcomes(plan):
    return {i.src.name: (i.outcome, i.reason) for i in plan.items}


def test_plan_routes_files_and_skips_the_rest(folder):
    make_file(folder, "a.jpg"), make_file(folder, "b.PDF"), make_file(folder, "c.xyz"), make_file(folder, ".hidden.jpg")
    make_file(folder, "d.tmp")
    plan = plan_for(folder)
    got = outcomes(plan)
    assert got["a.jpg"][0] == "move" and got["b.PDF"][0] == "move"
    assert got["c.xyz"] == ("skip", "no matching rule") and got[".hidden.jpg"][1] == "ignored by settings"
    assert plan.summary()["files"] == 2 and plan.summary()["by_rule"] == {"Images": 1, "Docs": 1}
    assert next(i for i in plan.items if i.src.name == "a.jpg").dst == folder.resolve() / "Images" / "2025" / "a.jpg"


def test_planning_never_touches_the_filesystem(folder):
    make_file(folder, "a.jpg")
    plan_for(folder)
    assert sorted(p.name for p in folder.iterdir()) == ["a.jpg"]


def test_recent_files_are_left_alone(folder):
    import time
    make_file(folder, "fresh.jpg", mtime=time.time())
    plan = plan_for(folder, make_config(min_age_seconds=60))
    assert outcomes(plan)["fresh.jpg"][1].startswith("modified recently")


def test_conflicts_rename_never_overwrite_and_dont_collide_within_a_run(folder):
    make_file(folder, "a.jpg", "one"), make_file(folder / "sub", "a.jpg", "two"), make_file(folder / "sub2", "a.jpg", "three")
    existing = make_file(folder / "Images" / "2025", "a.jpg", "existing")
    plan = plan_for(folder, recursive=True)
    moves = [i for i in plan.items if i.outcome == "move" and i.src != existing]
    names = sorted(i.dst.name for i in moves)
    assert names == ["a (1).jpg", "a (2).jpg", "a (3).jpg"] and len({i.dst for i in moves}) == 3
    assert next(i for i in plan.items if i.src == existing).reason == "already in place"
    skip = plan_for(folder, recursive=True, conflict="skip")
    assert sum(1 for i in skip.items if i.reason == "destination already exists") == 3


def test_compound_extension_conflict_naming(folder):
    config = make_config([{"name": "A", "destination": "Arc", "match": {"extensions": ["tar.gz"]}}])
    make_file(folder, "x.tar.gz", "1"), make_file(folder / "Arc", "x.tar.gz", "2")
    assert plan_for(folder, config).actionable[0].dst.name == "x (1).tar.gz"


def test_symlinks_are_never_followed(folder, tmp_path):
    outside = make_file(tmp_path / "outside", "secret.jpg")
    try:
        os.symlink(outside, folder / "link.jpg")
        os.symlink(tmp_path / "outside", folder / "linkdir")
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not supported here")
    plan = plan_for(folder, recursive=True)
    assert outcomes(plan)["link.jpg"][1].startswith("symbolic link") and not plan.actionable


def test_target_inside_source_is_not_rescanned(folder):
    make_file(folder, "a.jpg"), make_file(folder / "sorted" / "Images", "old.jpg")
    plan = plan_for(folder, target=folder / "sorted", recursive=True)
    assert {i.src.name for i in plan.items} == {"a.jpg"}


def test_apply_moves_journals_and_undo_restores_everything(folder, journal):
    make_file(folder, "a.jpg", "AAA"), make_file(folder, "b.pdf", "BB"), make_file(folder, "keep.xyz")
    result = apply_plan(plan_for(folder), journal)
    assert (result.done, result.failed, result.skipped) == (2, 0, 1)
    assert not (folder / "a.jpg").exists() and (folder / "Images" / "2025" / "a.jpg").read_text() == "AAA"
    run = journal.get_run(result.run_id)
    assert run["done"] == 2 and run["bytes"] == 5 and not run["undone"]

    undo = undo_run(journal, result.run_id)
    assert (undo.undone, undo.failed) == (2, 0)
    assert (folder / "a.jpg").read_text() == "AAA" and (folder / "b.pdf").exists()
    assert not (folder / "Images").exists() and not (folder / "Docs").exists()  # empty folders pruned
    assert journal.get_run(result.run_id)["undone"] == 1
    with pytest.raises(ValueError, match="already been undone"):
        undo_run(journal, result.run_id)
    with pytest.raises(LookupError):
        undo_run(journal, 999)


def test_undo_never_overwrites_or_removes_foreign_changes(folder, journal):
    make_file(folder, "a.jpg", "AAA"), make_file(folder, "b.pdf", "BB")
    result = apply_plan(plan_for(folder), journal)
    make_file(folder, "a.jpg", "someone elses new file")          # original spot got reused
    (folder / "Docs" / "b.pdf").write_text("edited and longer")   # organized file was modified
    undo = undo_run(journal, result.run_id)
    assert undo.undone == 0 and undo.failed == 2
    assert (folder / "a.jpg").read_text() == "someone elses new file" and (folder / "Docs" / "b.pdf").exists()
    assert journal.get_run(result.run_id)["undone"] == 0
    statuses = {o["status"] for o in journal.operations(result.run_id)}
    assert statuses == {"undo_failed"}


def test_copy_action_keeps_original_and_undo_removes_only_the_copy(folder, journal):
    config = make_config([{"name": "Backup", "destination": "Backup", "action": "copy", "match": {"extensions": ["pdf"]}}])
    make_file(folder, "a.pdf", "data")
    result = apply_plan(plan_for(folder, config), journal)
    assert (folder / "a.pdf").exists() and (folder / "Backup" / "a.pdf").exists()
    undo_run(journal, result.run_id)
    assert (folder / "a.pdf").exists() and not (folder / "Backup").exists()


def test_one_failure_does_not_abort_the_run(folder, journal):
    make_file(folder, "a.jpg"), make_file(folder, "b.jpg")
    plan = plan_for(folder)
    (folder / "a.jpg").unlink()  # vanishes between planning and applying
    result = apply_plan(plan, journal)
    assert (result.done, result.failed) == (1, 1) and "a.jpg" in result.errors[0]
    assert {o["status"] for o in journal.operations(result.run_id)} == {"done", "failed"}


def test_destination_that_appears_after_planning_is_not_overwritten(folder, journal):
    make_file(folder, "a.jpg", "mine")
    plan = plan_for(folder)
    make_file(folder / "Images" / "2025", "a.jpg", "theirs")
    result = apply_plan(plan, journal)
    assert result.failed == 1 and (folder / "Images" / "2025" / "a.jpg").read_text() == "theirs" and (folder / "a.jpg").exists()


def test_empty_plan_creates_no_run(folder, journal):
    make_file(folder, "nothing.xyz")
    result = apply_plan(plan_for(folder), journal)
    assert result.run_id is None and journal.runs() == []


def test_journal_statistics(folder, journal):
    make_file(folder, "a.jpg", "1"), make_file(folder, "b.jpg", "22"), make_file(folder, "c.pdf", "333")
    first = apply_plan(plan_for(folder), journal)
    stats = journal.stats()
    assert stats["files"] == 3 and stats["bytes"] == 6 and stats["runs"] == 1
    assert {r["rule"]: r["files"] for r in stats["by_rule"]} == {"Images": 2, "Docs": 1}
    undo_run(journal, first.run_id)
    assert journal.stats()["files"] == 0  # undone files no longer count as organized
