"""Dataset profiling: per-column statistics, data-quality findings, correlations and chart suggestions."""
import re

import numpy as np
import pandas as pd

from .util import is_text, to_py

HIST_BINS = 12
MAX_CORR_COLUMNS = 12
NON_NEGATIVE_HINT = re.compile(r"(price|qty|quantity|amount|count|units|revenue|salary|age|cost|total|sales|weight|height)", re.I)
MEASURE_HINTS = ("revenue", "sales", "amount", "total", "profit", "income", "cost", "price", "value", "units", "quantity", "qty")  # best first


# ------------------------------------------------------------------ columns
def _numeric_stats(values):
    data = values.to_numpy(dtype=float)
    q1, median, q3 = np.percentile(data, [25, 50, 75])
    iqr = q3 - q1
    outliers = int(((data < q1 - 1.5 * iqr) | (data > q3 + 1.5 * iqr)).sum()) if iqr > 0 else 0
    counts, edges = np.histogram(data, bins=HIST_BINS)
    return {"min": data.min(), "max": data.max(), "mean": data.mean(), "median": median, "std": data.std(ddof=1) if len(data) > 1 else 0.0,
            "q1": q1, "q3": q3, "sum": data.sum(), "zeros": int((data == 0).sum()), "negatives": int((data < 0).sum()),
            "outliers": outliers, "histogram": {"counts": counts, "edges": edges}}


def _column_profile(series, role, n_rows):
    values = series.dropna()
    missing = n_rows - len(values)
    out = {"name": series.name, "role": role, "dtype": str(series.dtype), "missing": missing,
           "missing_pct": round(missing / n_rows * 100, 1) if n_rows else 0.0, "unique": int(values.nunique())}
    if len(values) == 0:
        return out
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        out["numeric"] = _numeric_stats(values)
    if pd.api.types.is_datetime64_any_dtype(series):
        out["datetime"] = {"min": values.min(), "max": values.max(), "span_days": int((values.max() - values.min()).days)}
    if is_text(series) or role in ("boolean", "categorical", "identifier"):
        counts = values.astype(str).value_counts().head(8)
        out["top"] = [{"value": str(k), "count": int(v), "pct": round(v / len(values) * 100, 1)} for k, v in counts.items()]
        out["avg_length"] = round(float(values.astype(str).str.len().mean()), 1)
    out["sample"] = [str(v) for v in values.drop_duplicates().head(5)]
    return out


# ----------------------------------------------------------------- findings
def _finding(level, title, detail, columns=()):
    return {"level": level, "title": title, "detail": detail, "columns": list(columns)}


def _findings(df, roles, columns, meta, duplicates):
    n = len(df)
    found, outlier_cols = [], []
    if meta.get("bad_lines"):
        found.append(_finding("warning", "Malformed lines skipped", f"{meta['bad_lines']} line(s) had the wrong number of fields and were left out."))
    if duplicates:
        found.append(_finding("warning", "Duplicate rows", f"{duplicates:,} rows ({duplicates / n * 100:.1f}%) are exact copies of another row. "
                                                          "Download the cleaned CSV to remove them."))
    for col in columns:
        name, role = col["name"], col["role"]
        if col["missing_pct"] >= 60:
            found.append(_finding("warning", "Mostly empty column", f"“{name}” is {col['missing_pct']:.0f}% empty; consider ignoring it.", [name]))
        elif col["missing_pct"] >= 15:
            found.append(_finding("info", "Missing values", f"“{name}” has {col['missing']:,} missing values ({col['missing_pct']:.0f}%).", [name]))
        if col["unique"] == 1 and col["missing"] < n:
            found.append(_finding("info", "Constant column", f"“{name}” has the same value in every row, so it carries no information.", [name]))
        if role == "text" and col["unique"] > 50:
            found.append(_finding("info", "High-cardinality text", f"“{name}” has {col['unique']:,} distinct values; it is treated as free text, not a category.", [name]))
        stats = col.get("numeric")
        if stats and role == "numeric":
            if stats["outliers"] / max(n - col["missing"], 1) >= 0.01:
                outlier_cols.append((name, stats["outliers"], stats["max"]))
            if stats["negatives"] and NON_NEGATIVE_HINT.search(name):
                found.append(_finding("warning", "Unexpected negative values", f"“{name}” has {stats['negatives']:,} negative value(s), which is unusual for this kind of column.", [name]))
    if outlier_cols:
        listing = ", ".join(f"“{name}” ({count:,})" for name, count, _ in outlier_cols[:4])
        found.append(_finding("info", "Possible outliers", f"Values far outside the typical range (beyond 1.5×IQR) in {listing}. "
                                                           "They may be genuine large orders or data-entry errors.", [name for name, _, _ in outlier_cols]))
    for name, count in meta.get("unparsed", {}).items():
        found.append(_finding("warning", "Mixed types", f"“{name}” is mostly numbers, but {count:,} value(s) could not be read as numbers and were treated as missing.", [name]))
    if meta.get("trimmed"):
        total = sum(meta["trimmed"].values())
        found.append(_finding("info", "Whitespace trimmed", f"{total:,} text value(s) had leading or trailing spaces; they were trimmed so that “ North” and “North” match.", list(meta["trimmed"])))
    order = {"warning": 0, "info": 1}
    return sorted(found, key=lambda f: order[f["level"]])


def _quality(n, total_cells, missing_cells, duplicates, findings):
    flagged = sum(1 for f in findings if f["title"] in ("Mixed types", "Unexpected negative values", "Malformed lines skipped"))
    parts = {"completeness": 100 - (missing_cells / total_cells * 100 if total_cells else 0),
             "uniqueness": 100 - (duplicates / n * 100 if n else 0),
             "consistency": max(0, 100 - 15 * flagged)}
    score = round(0.5 * parts["completeness"] + 0.25 * parts["uniqueness"] + 0.25 * parts["consistency"])
    return {"score": max(0, min(100, score)), "parts": {k: round(v, 1) for k, v in parts.items()}}


# ------------------------------------------------------------- correlations
def correlations(df, roles):
    cols = [c for c in df.columns if roles[c] == "numeric" and df[c].nunique() >= 3][:MAX_CORR_COLUMNS]
    if len(cols) < 2:
        return {"columns": cols, "matrix": [], "pairs": []}
    matrix = df[cols].corr(method="pearson", min_periods=3)
    pairs = []
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            r = matrix.loc[a, b]
            if pd.notna(r):
                pairs.append({"a": a, "b": b, "r": round(float(r), 3)})
    pairs.sort(key=lambda p: -abs(p["r"]))
    return {"columns": cols, "matrix": [[None if pd.isna(v) else round(float(v), 3) for v in row] for row in matrix.to_numpy()], "pairs": pairs[:8]}


# -------------------------------------------------------------- suggestions
def _measure(df, roles):
    """The most 'business-like' numeric column (revenue beats units beats anything else)."""
    numeric = [c for c in df.columns if roles[c] == "numeric"]
    for hint in MEASURE_HINTS:
        match = next((c for c in numeric if hint in c.lower()), None)
        if match:
            return match
    return numeric[0] if numeric else None


def suggest_charts(df, roles, corr):
    """Up to six starting-point charts chosen from the structure of the data."""
    suggestions = []
    numeric = [c for c in df.columns if roles[c] == "numeric"]
    # only categories that are reasonably complete make useful default charts
    categorical = [c for c in df.columns if roles[c] in ("categorical", "boolean") and 2 <= df[c].nunique() <= 30 and df[c].isna().mean() < 0.3]
    dates = [c for c in df.columns if roles[c] == "datetime"]
    measure = _measure(df, roles)
    if dates and measure:
        suggestions.append({"type": "line", "x": dates[0], "y": measure, "agg": "sum", "title": f"{measure} over time"})
    if categorical and measure:
        suggestions.append({"type": "bar", "x": categorical[0], "y": measure, "agg": "sum", "title": f"{measure} by {categorical[0]}"})
    if corr["pairs"] and abs(corr["pairs"][0]["r"]) >= 0.4:
        top = corr["pairs"][0]
        suggestions.append({"type": "scatter", "x": top["a"], "y": top["b"], "title": f"{top['a']} vs {top['b']} (r = {top['r']:.2f})"})
    spread = next((c for c in numeric if c != measure), measure)
    if spread:
        suggestions.append({"type": "histogram", "x": spread, "title": f"Distribution of {spread}"})
    for col in categorical[1:3]:
        suggestions.append({"type": "pie", "x": col, "agg": "count", "title": f"Share of rows by {col}"})
        break
    if len(categorical) >= 1 and len(numeric) >= 2:
        other = next((c for c in numeric if c != measure), None)
        if other:
            suggestions.append({"type": "bar", "x": categorical[-1], "y": other, "agg": "mean", "title": f"Average {other} by {categorical[-1]}"})
    return suggestions[:6]


# --------------------------------------------------------------------- main
def build_profile(df, roles, meta):
    n, n_cols = len(df), len(df.columns)
    columns = [_column_profile(df[c], roles[c], n) for c in df.columns]
    missing_cells = int(df.isna().sum().sum())
    duplicates = int(df.duplicated().sum())
    findings = _findings(df, roles, columns, meta, duplicates)
    corr = correlations(df, roles)
    return to_py({
        "rows": n, "columns": n_cols, "memory_kb": round(df.memory_usage(deep=True).sum() / 1024),
        "missing_cells": missing_cells, "missing_pct": round(missing_cells / (n * n_cols) * 100, 2) if n and n_cols else 0.0,
        "duplicates": duplicates, "quality": _quality(n, n * n_cols, missing_cells, duplicates, findings),
        "role_counts": pd.Series(list(roles.values())).value_counts().to_dict(),
        "column_profiles": columns, "findings": findings, "correlations": corr,
        "suggestions": suggest_charts(df, roles, corr),
        "notes": {"encoding": meta.get("encoding"), "delimiter": meta.get("delimiter"), "bad_lines": meta.get("bad_lines", 0)},
    })
