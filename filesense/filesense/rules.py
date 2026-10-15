"""Rule matching and destination rendering (pure functions)."""
import calendar
import fnmatch
import re
from datetime import datetime

from .util import safe_component, split_name

MONTHS = list(calendar.month_name)  # index 1..12 (English names)


def rule_matches(rule, name, size, age_seconds):
    m = rule.match
    lowered = name.lower()
    if m.extensions and not any(lowered.endswith("." + ext) for ext in m.extensions):
        return False
    if m.name_glob and not any(fnmatch.fnmatch(lowered, pattern.lower()) for pattern in m.name_glob):
        return False
    if m.name_regex is not None and not m.name_regex.search(name):
        return False
    if m.min_size is not None and size < m.min_size:
        return False
    if m.max_size is not None and size > m.max_size:
        return False
    if m.older_than_days is not None and age_seconds < m.older_than_days * 86400:
        return False
    return True


def find_rule(rules, name, size, age_seconds):
    """First matching rule wins; None when nothing matches."""
    return next((rule for rule in rules if rule_matches(rule, name, size, age_seconds)), None)


def render_destination(rule, name, mtime_ns):
    """Folder (relative path parts) for a file according to the rule's template."""
    when = datetime.fromtimestamp(mtime_ns / 1e9)
    stem, suffix = split_name(name)
    values = {
        "year": f"{when.year:04d}", "month": f"{when.month:02d}", "month_name": MONTHS[when.month],
        "day": f"{when.day:02d}", "ext": suffix.lstrip(".").lower() or "no-extension",
        "stem": stem, "name": name,
    }
    rendered = rule.destination.format_map({k: safe_component(v) for k, v in values.items()})
    return [safe_component(part) for part in re.split(r"[\\/]+", rendered) if part not in ("", ".")]
