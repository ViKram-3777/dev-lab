"""Load and strictly validate the TOML configuration (typos fail loudly instead of being ignored)."""
import os
import re
import string
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .defaults import SAMPLE_CONFIG
from .util import parse_size

ALLOWED_FIELDS = {"year", "month", "month_name", "day", "ext", "stem", "name"}
ACTIONS = ("move", "copy")
CONFLICT_POLICIES = ("rename", "skip")
DEFAULT_IGNORE = ("*.tmp", "*.crdownload", "*.part", "*.partial", "*.download", ".*", "Thumbs.db", "desktop.ini")


class ConfigError(ValueError):
    """Raised for any problem in the configuration file; the message is safe to show to the user."""


@dataclass(frozen=True)
class Match:
    extensions: tuple = ()
    name_glob: tuple = ()
    name_regex: "re.Pattern | None" = None
    min_size: "int | None" = None
    max_size: "int | None" = None
    older_than_days: "float | None" = None


@dataclass(frozen=True)
class Rule:
    name: str
    destination: str
    action: str = "move"
    match: Match = field(default_factory=Match)


@dataclass(frozen=True)
class Folder:
    name: str
    source: Path
    target: Path
    recursive: bool = False


@dataclass(frozen=True)
class Settings:
    conflict: str = "rename"
    min_age_seconds: float = 10.0
    ignore: tuple = DEFAULT_IGNORE
    journal: "Path | None" = None


@dataclass(frozen=True)
class Config:
    settings: Settings
    rules: tuple
    folders: tuple = ()

    def folder(self, name):
        return next((f for f in self.folders if f.name == name), None)


def _check_keys(table, allowed, where):
    unknown = set(table) - set(allowed)
    if unknown:
        raise ConfigError(f"{where}: unknown option(s): {', '.join(sorted(unknown))}")


def _string_list(value, where):
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise ConfigError(f"{where} must be a list of non-empty strings")
    return [v.strip() for v in value]


def _path(value, base_dir, where):
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where} must be a non-empty path string")
    path = Path(os.path.expandvars(value)).expanduser()
    return Path(os.path.normpath(path if path.is_absolute() else base_dir / path))


def validate_destination(template, where):
    if not isinstance(template, str) or not template.strip():
        raise ConfigError(f"{where}: destination must be a non-empty string")
    if re.match(r"^([A-Za-z]:|[\\/]|~)", template):
        raise ConfigError(f"{where}: destination must be a relative path (it is placed inside the target folder)")
    if any(part == ".." for part in re.split(r"[\\/]+", template)):
        raise ConfigError(f"{where}: destination may not contain '..'")
    try:
        fields = {name for _, name, _, _ in string.Formatter().parse(template) if name is not None}
    except ValueError as exc:
        raise ConfigError(f"{where}: invalid destination template ({exc})") from exc
    unknown = fields - ALLOWED_FIELDS
    if unknown:
        raise ConfigError(f"{where}: unknown placeholder(s) {sorted(unknown)}; allowed: {sorted(ALLOWED_FIELDS)}")
    return template


def _parse_match(table, where):
    if not isinstance(table, dict):
        raise ConfigError(f"{where} must be a table")
    _check_keys(table, {"extensions", "name_glob", "name_regex", "min_size", "max_size", "older_than_days"}, where)
    extensions = tuple(e.lower().lstrip(".") for e in _string_list(table.get("extensions", []), f"{where}.extensions"))
    globs = tuple(_string_list(table.get("name_glob", []), f"{where}.name_glob"))
    regex = None
    if "name_regex" in table:
        try:
            regex = re.compile(table["name_regex"])
        except (re.error, TypeError) as exc:
            raise ConfigError(f"{where}.name_regex is not a valid regular expression ({exc})") from exc
    sizes = {}
    for key in ("min_size", "max_size"):
        if key in table:
            try:
                sizes[key] = parse_size(table[key])
            except ValueError as exc:
                raise ConfigError(f"{where}.{key}: {exc}") from exc
    if "min_size" in sizes and "max_size" in sizes and sizes["min_size"] > sizes["max_size"]:
        raise ConfigError(f"{where}: min_size is larger than max_size")
    older = table.get("older_than_days")
    if older is not None and (isinstance(older, bool) or not isinstance(older, (int, float)) or older < 0):
        raise ConfigError(f"{where}.older_than_days must be a number >= 0")
    return Match(extensions, globs, regex, sizes.get("min_size"), sizes.get("max_size"), older)


def parse_config(raw, base_dir=None):
    base_dir = Path(base_dir or Path.cwd())
    _check_keys(raw, {"settings", "rules", "folders"}, "config")

    table = raw.get("settings", {})
    _check_keys(table, {"conflict", "min_age_seconds", "ignore", "journal"}, "[settings]")
    conflict = table.get("conflict", "rename")
    if conflict not in CONFLICT_POLICIES:
        raise ConfigError(f"[settings] conflict must be one of {CONFLICT_POLICIES}")
    min_age = table.get("min_age_seconds", 10)
    if isinstance(min_age, bool) or not isinstance(min_age, (int, float)) or min_age < 0:
        raise ConfigError("[settings] min_age_seconds must be a number >= 0")
    ignore = tuple(_string_list(table["ignore"], "[settings] ignore")) if "ignore" in table else DEFAULT_IGNORE
    journal = _path(table["journal"], base_dir, "[settings] journal") if "journal" in table else None
    settings = Settings(conflict, float(min_age), ignore, journal)

    rules, seen = [], set()
    raw_rules = raw.get("rules")
    if not isinstance(raw_rules, list) or not raw_rules:
        raise ConfigError("config needs at least one [[rules]] entry")
    for index, entry in enumerate(raw_rules, 1):
        name = entry.get("name")
        where = f"rule #{index}" + (f" '{name}'" if name else "")
        _check_keys(entry, {"name", "destination", "action", "match"}, where)
        if not isinstance(name, str) or not name.strip():
            raise ConfigError(f"{where}: every rule needs a name")
        if name in seen:
            raise ConfigError(f"{where}: duplicate rule name")
        seen.add(name)
        action = entry.get("action", "move")
        if action not in ACTIONS:
            raise ConfigError(f"{where}: action must be one of {ACTIONS}")
        rules.append(Rule(name, validate_destination(entry.get("destination"), where), action,
                          _parse_match(entry.get("match", {}), f"{where} match")))

    folders, folder_names = [], set()
    for index, entry in enumerate(raw.get("folders", []), 1):
        where = f"folder #{index}"
        _check_keys(entry, {"name", "source", "target", "recursive"}, where)
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip() or name in folder_names:
            raise ConfigError(f"{where}: needs a unique name")
        folder_names.add(name)
        source = _path(entry.get("source"), base_dir, f"{where} source")
        recursive = entry.get("recursive", False)
        if not isinstance(recursive, bool):
            raise ConfigError(f"{where}: recursive must be true or false")
        folders.append(Folder(name, source, _path(entry["target"], base_dir, f"{where} target") if "target" in entry else source, recursive))
    return Config(settings, tuple(rules), tuple(folders))


def load_config(path):
    path = Path(path)
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"config file not found: {path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path}: invalid TOML ({exc})") from exc
    return parse_config(raw, base_dir=path.resolve().parent)


def default_config():
    return parse_config(tomllib.loads(SAMPLE_CONFIG))
