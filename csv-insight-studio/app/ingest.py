"""CSV ingestion: robust decoding and parsing, then type and role detection.

Everything is first read as text and converted deliberately, so we decide what counts as a number,
a date or a category (and can report what could not be converted) instead of trusting pandas defaults.
"""
import csv
import io
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .util import is_text

NA_VALUES = ["", "NA", "N/A", "n/a", "NaN", "nan", "null", "NULL", "None", "#N/A"]
BOOL_WORDS = {"true", "false", "yes", "no", "y", "n"}
DELIMITERS = [",", ";", "\t", "|"]
ROLES = ("numeric", "datetime", "boolean", "categorical", "text", "identifier")
_DATE_HINT = re.compile(
    r"^(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{1,2}[ -](jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)"
    r"|(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2})", re.I)
_NUM_NOISE = re.compile(r"[,\s$€£₹]")
_ID_NAME = re.compile(r"(^|[_\s-])(id|uuid|guid|key|index|no|num|number|code)$|^id([_\s-]|$)", re.I)


class IngestError(ValueError):
    """The upload cannot be used; the message is safe to show to the user."""


@dataclass
class Ingested:
    df: pd.DataFrame
    roles: dict
    str_columns: list
    meta: dict = field(default_factory=dict)


# ------------------------------------------------------------------ decoding
def decode_bytes(raw):
    if not raw.strip():
        raise IngestError("The file is empty.")
    if b"\x00" in raw[:8192]:
        raise IngestError("This looks like a binary file, not a CSV.")
    for encoding, label in (("utf-8-sig", "utf-8"), ("cp1252", "windows-1252")):
        try:
            return raw.decode(encoding), label
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1"), "latin-1"


def detect_delimiter(text):
    """Pick the delimiter that splits the first lines into the same number of fields most consistently."""
    lines = [line for line in text.splitlines()[:30] if line.strip()]
    best, best_score = ",", -1.0
    for delimiter in DELIMITERS:
        try:
            counts = [len(next(csv.reader([line], delimiter=delimiter))) - 1 for line in lines]
        except csv.Error:
            continue
        if not counts or counts[0] == 0:
            continue
        consistency = sum(c == counts[0] for c in counts) / len(counts)
        score = consistency * counts[0]
        if consistency >= 0.8 and score > best_score:
            best, best_score = delimiter, score
    return best


def _clean_columns(columns):
    seen, cleaned = {}, []
    for index, raw in enumerate(columns, 1):
        name = re.sub(r"\s+", " ", str(raw)).strip()
        if not name or name.lower().startswith("unnamed:"):
            name = f"column_{index}"
        name = name[:80]
        count = seen.get(name.lower(), 0) + 1
        seen[name.lower()] = count
        cleaned.append(name if count == 1 else f"{name}_{count}")
    return cleaned


# ------------------------------------------------------------ type inference
def _guess_dayfirst(values):
    firsts = values.str.extract(r"^(\d{1,2})[/.-]\d{1,2}[/.-]\d{2,4}")[0].dropna().astype(int)
    return bool(len(firsts) and firsts.max() > 12)


def _try_numeric(series):
    """-> (numeric series | None, unparsed_count). Leading-zero codes (zip codes, ids) stay text."""
    nonnull = series.dropna()
    if nonnull.empty or nonnull.str.match(r"^0\d+$").mean() > 0.01:
        return None, 0
    if len(nonnull) > 5000:  # cheap pre-check on a sample so obviously-textual columns skip the full clean-and-convert pass
        sample = nonnull.sample(300, random_state=0).str.replace(_NUM_NOISE, "", regex=True)
        if pd.to_numeric(sample, errors="coerce").notna().mean() < 0.5:
            return None, 0
    numbers = pd.to_numeric(series.str.replace(_NUM_NOISE, "", regex=True), errors="coerce")
    parsed = int(numbers.notna().sum())
    if parsed / len(nonnull) < 0.95:
        return None, 0
    return numbers, len(nonnull) - parsed


def _try_datetime(series):
    nonnull = series.dropna()
    if len(nonnull) == 0:
        return None
    sample = nonnull.head(60)
    if sample.str.match(_DATE_HINT).mean() < 0.8:
        return None
    try:
        parsed = pd.to_datetime(series, errors="coerce", format="mixed", dayfirst=_guess_dayfirst(nonnull), utc=True)
    except (ValueError, TypeError):
        return None
    if parsed.notna().sum() / len(nonnull) < 0.95:
        return None
    return parsed.dt.tz_localize(None)


def _numeric_role(series, name, n_rows):
    values = series.dropna()
    if values.empty:
        return "numeric"
    unique = values.nunique()
    integral = bool((np.abs(values - np.round(values)) < 1e-9).all())
    if set(values.unique()) <= {0, 1} and unique <= 2:
        return "boolean"
    if integral and n_rows >= 20 and unique / len(values) >= 0.98:
        if _ID_NAME.search(name) or values.is_monotonic_increasing:
            return "identifier"
    return "numeric"


def _text_role(series, n_rows):
    values = series.dropna()
    if values.empty:
        return "categorical"
    unique, avg_len = values.nunique(), values.str.len().mean()
    if n_rows >= 20 and unique / len(values) >= 0.9:
        return "identifier" if avg_len <= 40 else "text"
    if avg_len > 40:
        return "text"
    return "categorical" if unique <= max(50, 0.2 * len(values)) else "text"


def _infer_column(series, name, n_rows, meta):
    if is_text(series):
        stripped = series.str.strip()
        trimmed = int((series.notna() & (series != stripped)).sum())
        if trimmed:
            meta["trimmed"][name] = trimmed
        series = stripped.mask(stripped == "")
        nonnull = series.dropna()
        lowered = nonnull.str.lower()
        if len(nonnull) and lowered.isin(BOOL_WORDS).all() and lowered.nunique() <= 2:
            # keep the user's own labels ("Yes"/"No"), only unifying spelling variants such as "yes"/"YES"/"Yes"
            canonical = nonnull.groupby(lowered).agg(lambda group: group.value_counts().idxmax())
            return series.map(lambda v: canonical[v.lower()] if isinstance(v, str) else v), "boolean"
        numbers, unparsed = _try_numeric(series)
        if numbers is not None:
            if unparsed:
                meta["unparsed"][name] = unparsed
            if numbers.notna().all() and bool((np.abs(numbers - np.round(numbers)) < 1e-9).all()):
                numbers = numbers.astype("int64")
            return numbers, _numeric_role(numbers, name, n_rows)
        dates = _try_datetime(series)
        if dates is not None:
            return dates, "datetime"
        return series, _text_role(series, n_rows)
    return series, "numeric"


def prepare_dataframe(raw_df, *, bad_lines=0):
    """Typed DataFrame + roles + notes from an all-text frame."""
    n_rows = len(raw_df)
    meta = {"trimmed": {}, "unparsed": {}, "bad_lines": bad_lines}
    columns, roles = {}, {}
    for name in raw_df.columns:
        columns[name], roles[name] = _infer_column(raw_df[name], name, n_rows, meta)
    df = pd.DataFrame(columns, index=raw_df.index)
    str_columns = [c for c in df.columns if is_text(df[c])]
    return df, roles, str_columns, meta


def _read_rows(text, delimiter):
    """Tokenise with the csv module so every row is checked explicitly (pandas silently truncates over-long rows).

    Rows with MORE fields than the header can't be aligned reliably: they are skipped and counted.
    Rows with fewer fields are padded with empty values (common in sloppy exports).
    """
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    header = next((row for row in reader if any(cell.strip() for cell in row)), None)
    if header is None:
        raise IngestError("No columns found. Is this a CSV file?")
    width, rows, bad = len(header), [], 0
    try:
        for row in reader:
            if not row:
                continue
            if len(row) > width:
                bad += 1
                continue
            rows.append(row + [""] * (width - len(row)))
    except csv.Error as exc:
        raise IngestError(f"Could not read this file as CSV ({exc}).") from exc
    return header, rows, bad


def ingest_csv(raw, *, max_rows=200_000, max_columns=200):
    text, encoding = decode_bytes(raw)
    delimiter = detect_delimiter(text)
    header, rows, bad_lines = _read_rows(text, delimiter)
    if len(header) > max_columns:
        raise IngestError(f"Too many columns ({len(header)}); the limit is {max_columns}.")
    if not rows:
        raise IngestError("The file has a header but no data rows.")
    if len(rows) > max_rows:
        raise IngestError(f"Too many rows ({len(rows):,}); the limit is {max_rows:,}.")

    frame = pd.DataFrame(rows, columns=_clean_columns(header), dtype=str)
    frame = frame.mask(frame.isin(NA_VALUES)).dropna(how="all").reset_index(drop=True)
    if frame.empty:
        raise IngestError("The file has no data rows.")
    df, roles, str_columns, meta = prepare_dataframe(frame, bad_lines=bad_lines)
    meta.update(encoding=encoding, delimiter=delimiter)
    return Ingested(df, roles, str_columns, meta)
