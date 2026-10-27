import pytest

from filesense.config import ConfigError, default_config, load_config, parse_config
from filesense.rules import find_rule, render_destination, rule_matches
from filesense.util import human_size, parse_size, safe_component, split_name
from tests.conftest import OLD, make_config

RULE = {"name": "r", "destination": "x"}


def bad(**changes):
    return {"rules": [{**RULE, **changes}]}


def test_sample_config_is_valid_and_ends_with_catch_all():
    config = default_config()
    assert len(config.rules) >= 10 and config.rules[-1].name == "Other"


@pytest.mark.parametrize("raw, fragment", [
    ({"rules": [RULE], "oops": 1}, "unknown option"),
    ({"rules": []}, "at least one"),
    ({"rules": [RULE, RULE]}, "duplicate rule name"),
    (bad(name=""), "needs a name"),
    (bad(destination="../escape"), "'..'"),
    (bad(destination="a/../b"), "'..'"),
    (bad(destination="/abs"), "relative"),
    (bad(destination="C:\\x"), "relative"),
    (bad(destination="~/x"), "relative"),
    (bad(destination="{nope}"), "unknown placeholder"),
    (bad(destination="{year.real}"), "unknown placeholder"),
    (bad(destination="{year"), "invalid destination template"),
    (bad(action="delete"), "action must be"),
    (bad(match={"name_regex": "(["}), "regular expression"),
    (bad(match={"min_size": "lots"}), "invalid size"),
    (bad(match={"min_size": "2MB", "max_size": "1MB"}), "larger than max_size"),
    (bad(match={"older_than_days": -1}), "older_than_days"),
    (bad(match={"extensoins": ["jpg"]}), "unknown option"),
    ({"rules": [RULE], "settings": {"conflict": "overwrite"}}, "conflict must be"),
    ({"rules": [RULE], "settings": {"min_age_seconds": -3}}, "min_age_seconds"),
    ({"rules": [RULE], "folders": [{"name": "a", "source": "x"}, {"name": "a", "source": "y"}]}, "unique name"),
])
def test_invalid_configs_are_rejected_with_clear_messages(raw, fragment):
    with pytest.raises(ConfigError, match=fragment):
        parse_config(raw)


def test_load_config_errors_and_relative_folders(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "missing.toml")
    broken = tmp_path / "broken.toml"
    broken.write_text("[[rules]\nname=")
    with pytest.raises(ConfigError, match="invalid TOML"):
        load_config(broken)
    good = tmp_path / "sub" / "filesense.toml"
    good.parent.mkdir()
    good.write_text('[[rules]]\nname="a"\ndestination="x"\n[[folders]]\nname="d"\nsource="in"\ntarget="out"\nrecursive=true\n')
    folder = load_config(good).folder("d")
    assert folder.source == (good.parent / "in") and folder.target == (good.parent / "out") and folder.recursive


def test_matching_semantics():
    config = make_config([
        {"name": "Big", "destination": "big", "match": {"min_size": "1MB", "extensions": ["mp4"]}},
        {"name": "Archive", "destination": "a", "match": {"extensions": [".TAR.GZ"]}},
        {"name": "Invoice", "destination": "i", "match": {"name_regex": "(?i)invoice", "extensions": ["pdf"]}},
        {"name": "Old", "destination": "o", "match": {"name_glob": ["report-*"], "older_than_days": 30}},
        {"name": "Rest", "destination": "r"},
    ])
    names = lambda name, size=10, age=0: find_rule(config.rules, name, size, age).name  # noqa: E731
    assert names("clip.mp4", size=5_000_000) == "Big" and names("clip.mp4", size=10) == "Rest"
    assert names("backup.TAR.GZ") == "Archive" and names("backup.gz") == "Rest"
    assert names("My-INVOICE.pdf") == "Invoice" and names("invoice.txt") == "Rest"
    assert names("report-q1.txt", age=40 * 86400) == "Old" and names("report-q1.txt", age=86400) == "Rest"
    assert not rule_matches(config.rules[0], "x.mp4", 10, 0)


def test_destination_templates_use_file_date_and_are_sanitised():
    config = make_config([{"name": "r", "destination": "{year}/{month}-{month_name}/{day}/{ext}/{stem}"}])
    rule = config.rules[0]
    mtime_ns = int(OLD * 1e9)
    assert render_destination(rule, "Photo.JPG", mtime_ns) == ["2025", "03-March", "14", "jpg", "Photo"]
    assert render_destination(rule, "noext", mtime_ns)[3] == "no-extension"
    assert render_destination(rule, "a:b?.txt", mtime_ns)[-1] == "a_b_"
    assert render_destination(rule, "archive.tar.gz", mtime_ns)[3] == "tar.gz"


def test_util_helpers():
    assert parse_size("10MB") == 10 * 1024 ** 2 and parse_size("1.5 gb") == int(1.5 * 1024 ** 3) and parse_size(2048) == 2048
    for invalid in ("10 parsecs", "-1", True, -5):
        with pytest.raises(ValueError):
            parse_size(invalid)
    assert human_size(512) == "512 B" and human_size(1536) == "1.5 KB"
    assert safe_component("con") == "_con" and safe_component("..") == "_" and safe_component("a/b\\c") == "a_b_c"
    assert split_name("a.tar.gz") == ("a", ".tar.gz") and split_name(".bashrc") == (".bashrc", "") and split_name("x.JPG") == ("x", ".JPG")
