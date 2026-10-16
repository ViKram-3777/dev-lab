"""Small helpers shared across modules (sizes, safe path components)."""
import re

_UNITS = {"b": 1, "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3, "tb": 1024 ** 4}
_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
COMPOUND_SUFFIXES = (".tar.gz", ".tar.bz2", ".tar.xz", ".tar.zst")


def parse_size(value):
    """'10MB' / '1.5 GB' / 2048 -> bytes. Raises ValueError for anything else."""
    if isinstance(value, bool):
        raise ValueError(f"invalid size: {value!r}")
    if isinstance(value, (int, float)):
        if value < 0:
            raise ValueError(f"size cannot be negative: {value!r}")
        return int(value)
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([kmgt]?b)?\s*", str(value).lower())
    if not match:
        raise ValueError(f"invalid size: {value!r} (use e.g. 500KB, 10MB, 1.5GB)")
    return int(float(match.group(1)) * _UNITS[match.group(2) or "b"])


def human_size(num_bytes):
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024


def safe_component(text):
    """Make one path component safe on every OS (no separators, reserved names, trailing dots)."""
    cleaned = _INVALID_CHARS.sub("_", str(text)).strip(" .") or "_"
    if cleaned.split(".")[0].lower() in _RESERVED:
        cleaned = "_" + cleaned
    return cleaned[:120]


def split_name(name):
    """('archive.tar.gz') -> ('archive', '.tar.gz'); ('photo.JPG') -> ('photo', '.JPG')."""
    lowered = name.lower()
    for suffix in COMPOUND_SUFFIXES:
        if lowered.endswith(suffix) and len(name) > len(suffix):
            return name[: -len(suffix)], name[-len(suffix):]
    dot = name.rfind(".")
    return (name, "") if dot <= 0 else (name[:dot], name[dot:])
