import os

import pytest

from filesense.cli import main
from filesense.dedupe import find_duplicates, plan_dedupe
from filesense.executor import apply_plan, undo_run
from filesense.watcher import Watcher
from tests.conftest import OLD, make_config, make_file


def test_find_duplicates_by_content_not_name(folder):
    make_file(folder, "a.txt", "same content", mtime=OLD), make_file(folder / "sub", "copy of a.txt", "same content", mtime=OLD + 100)
    make_file(folder, "b.txt", "same length!"), make_file(folder, "unique.txt", "something else entirely")
    make_file(folder, "empty1.txt", ""), make_file(folder, "empty2.txt", "")  # empty files are ignored
    groups = find_duplicates(folder)
    assert len(groups) == 1 and sorted(p.name for p, _ in groups[0]) == ["a.txt", "copy of a.txt"]


@pytest.mark.parametrize("keep, survivor", [("oldest", "a.txt"), ("newest", "copy.txt")])
def test_dedupe_keeps_one_moves_rest_and_is_undoable(folder, journal, keep, survivor):
    make_file(folder, "a.txt", "dup", mtime=OLD), make_file(folder, "copy.txt", "dup", mtime=OLD + 500)
    plan = plan_dedupe(folder, find_duplicates(folder), keep=keep)
    result = apply_plan(plan, journal, mode="dedupe")
    assert result.done == 1 and (folder / survivor).exists()
    assert len(list((folder / "_Duplicates").iterdir())) == 1
    undo_run(journal, result.run_id)
    assert (folder / "a.txt").exists() and (folder / "copy.txt").exists() and not (folder / "_Duplicates").exists()
    assert find_duplicates(folder)[0]  # nothing was ever deleted
    with pytest.raises(ValueError):
        plan_dedupe(folder, [], keep="random")


def test_watcher_waits_until_files_are_stable(folder, journal):
    config = make_config()
    watcher = Watcher(folder, folder, config, journal)
    file = make_file(folder, "download.jpg", "part")
    assert watcher.scan() is None and file.exists()                     # first sighting: not stable yet
    file.write_bytes(b"part two")                                       # still growing -> signature changed
    assert watcher.scan() is None and file.exists()
    result = watcher.scan()                                             # unchanged across two scans -> organized
    assert result.done == 1 and not file.exists()
    assert watcher.scan() is None
    assert journal.runs()[0]["mode"] == "watch"


def test_watcher_only_touches_stable_files(folder, journal):
    watcher = Watcher(folder, folder, make_config(), journal)
    make_file(folder, "old.jpg")
    watcher.scan()
    make_file(folder, "new.jpg")                                        # appears after the first scan
    result = watcher.scan()
    assert result.done == 1 and (folder / "new.jpg").exists() and not (folder / "old.jpg").exists()


@pytest.fixture
def cli(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    journal = str(tmp_path / "j.sqlite")

    def run(*argv):
        code = main([*argv, "--journal", journal] if argv[0] not in ("init", "check") else list(argv))
        out = capsys.readouterr()
        return code, out.out, out.err
    return run


def test_cli_preview_apply_history_undo(cli, tmp_path):
    inbox = tmp_path / "inbox"
    make_file(inbox, "photo.jpg", "img"), make_file(inbox, "notes.txt", "txt")
    code, out, _ = cli("organize", str(inbox))
    assert code == 0 and "Preview only" in out and (inbox / "photo.jpg").exists()   # preview changes nothing

    code, out, _ = cli("organize", str(inbox), "--apply")
    assert code == 0 and "Run #1 recorded" in out and not (inbox / "photo.jpg").exists()
    assert (inbox / "Images" / "2025" / "March" / "photo.jpg").exists()

    code, out, _ = cli("history")
    assert code == 0 and "organize" in out and "ok" in out
    code, out, _ = cli("show", "1")
    assert code == 0 and "photo.jpg" in out

    code, out, _ = cli("undo")
    assert code == 0 and "restored 2 file(s)" in out and (inbox / "photo.jpg").exists()
    code, out, err = cli("undo", "1")
    assert code == 2 and "already been undone" in err


def test_cli_errors_init_check_and_dedupe(cli, tmp_path):
    code, _, err = cli("organize", str(tmp_path / "nope"))
    assert code == 2 and "does not exist" in err
    code, _, err = cli("organize")
    assert code == 2 and "SOURCE" in err
    assert cli("init")[0] == 0 and (tmp_path / "filesense.toml").exists()
    code, _, err = cli("init")
    assert code == 2 and "already exists" in err
    code, out, _ = cli("check", "Invoice-2026.pdf", "--size", "2MB")
    assert code == 0 and "Invoices and receipts" in out and "Documents/Invoices/" in out
    assert "matches no rule" not in cli("check", "mystery.zzz")[1]  # falls through to the catch-all "Other"
    (tmp_path / "filesense.toml").write_text('[[rules]]\nname="a"\ndestination="x"\nbogus=1\n')
    code, _, err = cli("history")
    assert code == 2 and "unknown option" in err

    (tmp_path / "filesense.toml").unlink()
    make_file(tmp_path / "d", "a.bin", "same"), make_file(tmp_path / "d", "b.bin", "same")
    code, out, _ = cli("dedupe", str(tmp_path / "d"))
    assert code == 0 and "Preview only" in out and (tmp_path / "d" / "b.bin").exists()
    code, out, _ = cli("dedupe", str(tmp_path / "d"), "--apply")
    assert code == 0 and "Done: 1" in out and (tmp_path / "d" / "_Duplicates").is_dir()
