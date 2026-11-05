"""Chart builder: validates a chart spec, filters/aggregates with pandas and returns Chart.js-ready data."""
import numpy as np
import pandas as pd

from .util import fmt_number, is_text, to_py

CHART_TYPES = ("bar", "line", "scatter", "histogram", "pie")
AGGS = ("count", "sum", "mean", "median", "min", "max")
RESOLUTIONS = ("auto", "day", "week", "month", "quarter", "year")
MAX_FILTERS, MAX_GROUPS, MAX_SCATTER_POINTS, MAX_TOP_N = 5, 6, 2000, 50
FILTER_OPS = {"numeric": ("eq", "ne", "gt", "ge", "lt", "le"), "datetime": ("eq", "gt", "ge", "lt", "le"),
              "text": ("eq", "ne", "contains", "in")}


class ChartError(ValueError):
    """The spec cannot be drawn; the message is safe to show to the user."""


# -------------------------------------------------------------------- helpers
def _column(df, roles, name, label, allowed=None):
    if not name or name not in df.columns:
        raise ChartError(f"Choose a column for {label}.")
    if allowed and roles[name] not in allowed:
        raise ChartError(f"“{name}” can't be used for {label} (it is a {roles[name]} column).")
    return name


def _clamp_int(value, low, high, default):
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


def apply_filters(df, roles, filters):
    if not filters:
        return df
    if not isinstance(filters, list) or len(filters) > MAX_FILTERS:
        raise ChartError(f"Use at most {MAX_FILTERS} filters.")
    mask = pd.Series(True, index=df.index)
    for flt in filters:
        name, op, value = flt.get("column"), flt.get("op"), flt.get("value")
        if name not in df.columns:
            raise ChartError("A filter refers to a column that does not exist.")
        series, role = df[name], roles[name]
        if op == "is_missing":
            mask &= series.isna(); continue
        if op == "not_missing":
            mask &= series.notna(); continue
        family = "numeric" if pd.api.types.is_numeric_dtype(series) else "datetime" if role == "datetime" else "text"
        if op not in FILTER_OPS[family]:
            raise ChartError(f"Filter “{op}” does not apply to “{name}”.")
        if value in (None, "") or (isinstance(value, list) and not value):
            raise ChartError(f"Enter a value for the filter on “{name}”.")
        try:
            if family == "numeric":
                value = float(value)
            elif family == "datetime":
                value = pd.Timestamp(value)
        except (TypeError, ValueError) as exc:
            raise ChartError(f"“{value}” is not a valid value for “{name}”.") from exc
        if op == "contains":
            mask &= series.astype(str).str.contains(str(value), case=False, regex=False, na=False)
        elif op == "in":
            wanted = value if isinstance(value, list) else [v.strip() for v in str(value).split(",") if v.strip()]
            mask &= series.astype(str).isin([str(v) for v in wanted])
        else:
            compare = {"eq": series == value, "ne": series != value, "gt": series > value, "ge": series >= value,
                       "lt": series < value, "le": series <= value}[op]
            if family == "text":
                compare = series.astype(str).str.lower() == str(value).lower() if op == "eq" else series.astype(str).str.lower() != str(value).lower()
            mask &= compare.fillna(False)
    return df[mask]


def _aggregate(frame, keys, y, agg):
    grouped = frame.groupby(keys, observed=True, dropna=True)
    return grouped.size() if agg == "count" else getattr(grouped[y], agg)()


def _period(series, resolution):
    """Datetime series -> (period start timestamps, label format)."""
    if resolution == "day":
        return series.dt.normalize(), "%Y-%m-%d"
    if resolution == "week":
        return series.dt.to_period("W-SUN").dt.start_time, "%Y-%m-%d"
    if resolution == "month":
        return series.dt.to_period("M").dt.start_time, "%Y-%m"
    if resolution == "quarter":
        return series.dt.to_period("Q").dt.start_time, "%Y-Q%q"
    return series.dt.to_period("Y").dt.start_time, "%Y"


def _auto_resolution(series):
    span = (series.max() - series.min()).days
    return "day" if span <= 120 else "month" if span <= 1100 else "year"


def _label(ts, fmt):
    return f"{ts.year}-Q{(ts.month - 1) // 3 + 1}" if "%q" in fmt else ts.strftime(fmt)


def _top_groups(frame, col, limit=MAX_GROUPS):
    """Keep the `limit` most frequent groups; merge the rest into 'Other'."""
    keep = frame[col].astype(str).value_counts().head(limit).index
    labelled = frame[col].astype(str)
    return labelled.where(labelled.isin(keep), "Other")


def _metric_title(agg, y):
    return "Number of rows" if agg == "count" else f"{agg.capitalize()} of {y}"


# --------------------------------------------------------------------- builder
def build_chart(df, roles, spec):
    if not isinstance(spec, dict):
        raise ChartError("Invalid chart specification.")
    kind = spec.get("type")
    if kind not in CHART_TYPES:
        raise ChartError(f"Chart type must be one of: {', '.join(CHART_TYPES)}.")
    frame = apply_filters(df, roles, spec.get("filters"))
    if frame.empty:
        raise ChartError("No rows match the current filters.")
    builder = {"bar": _bar_or_line, "line": _bar_or_line, "scatter": _scatter, "histogram": _histogram, "pie": _pie}[kind]
    result = builder(frame, roles, spec, kind)
    result.update(type=kind, rows_used=int(len(frame)), rows_total=int(len(df)))
    return to_py(result)


def _measure(frame, roles, spec, kind):
    agg = spec.get("agg") or ("count" if kind == "pie" else "sum")
    if agg not in AGGS:
        raise ChartError(f"Aggregation must be one of: {', '.join(AGGS)}.")
    y = None
    if agg != "count":
        y = _column(frame, roles, spec.get("y"), "the value (Y) axis", allowed=("numeric",))
    return agg, y


def _bar_or_line(frame, roles, spec, kind):
    x = _column(frame, roles, spec.get("x"), "the X axis")
    agg, y = _measure(frame, roles, spec, kind)
    group = spec.get("group_by") or None
    if group:
        _column(frame, roles, group, "grouping", allowed=("categorical", "boolean", "text", "identifier"))
        if group == x:
            raise ChartError("Group by a different column than the X axis.")
    top_n = _clamp_int(spec.get("top_n"), 1, MAX_TOP_N, 12)
    notes = []
    work = frame.dropna(subset=[x]).copy()
    if work.empty:
        raise ChartError(f"“{x}” has no values to plot.")

    chronological = roles[x] == "datetime"
    if chronological:
        resolution = spec.get("resolution") or "auto"
        if resolution not in RESOLUTIONS:
            raise ChartError("Unknown date resolution.")
        if resolution == "auto":
            resolution = _auto_resolution(work[x])
        work["__x"], fmt = _period(work[x], resolution)
        notes.append(f"Grouped by {resolution}")
    elif pd.api.types.is_numeric_dtype(work[x]) and roles[x] in ("numeric", "boolean"):
        if work[x].nunique() > 60 and kind == "bar":
            raise ChartError(f"“{x}” has too many distinct numbers for a bar chart. Try a histogram, or a line/scatter chart.")
        work["__x"] = work[x]
    else:
        work["__x"] = work[x].astype(str)

    keys = ["__x"] + (["__g"] if group else [])
    if group:
        work["__g"] = _top_groups(work, group)
    result = _aggregate(work, keys, y, agg)

    if group:
        table = result.unstack("__g")
        if agg in ("sum", "count"):
            table = table.fillna(0)
        order_values = table.sum(axis=1)
    else:
        table = result.to_frame("value")
        order_values = table["value"]

    if chronological:
        table = table.sort_index()
        freq = {"day": "D", "week": "W-MON", "month": "MS", "quarter": "QS", "year": "YS"}[resolution]
        full = pd.date_range(table.index.min(), table.index.max(), freq=freq)
        if len(full) <= 1000:  # show empty periods as zero (sums/counts) or gaps (averages) instead of skipping them
            table = table.reindex(full)
            if agg in ("sum", "count"):
                table = table.fillna(0)
        labels = [_label(ts, fmt) for ts in table.index]
    else:
        sort = spec.get("sort") or ("label" if kind == "line" else "value_desc")
        if sort == "label":
            table = table.sort_index()
        else:
            table = table.loc[order_values.sort_values(ascending=(sort == "value_asc")).index]
        if len(table) > top_n and kind == "bar":
            table = table.iloc[:top_n]
            notes.append(f"Showing the top {top_n}")
        elif len(table) > 200:
            raise ChartError("Too many points for a line chart. Choose a column with fewer distinct values.")
        labels = [fmt_number(v) if isinstance(v, (int, float, np.number)) else str(v) for v in table.index]

    metric = _metric_title(agg, y)
    datasets = [{"label": str(col), "data": table[col].tolist()} for col in table.columns]
    if not group:
        datasets[0]["label"] = metric
    title = f"{metric} by {x}" if not chronological else f"{metric} over time"
    return {"title": title + (f", split by {group}" if group else ""), "labels": labels, "datasets": datasets,
            "x_label": x, "y_label": metric, "notes": notes, "agg": agg, "grouped": bool(group)}


def _scatter(frame, roles, spec, _kind):
    x = _column(frame, roles, spec.get("x"), "the X axis", allowed=("numeric",))
    y = _column(frame, roles, spec.get("y"), "the Y axis", allowed=("numeric",))
    color = spec.get("group_by") or None
    cols = [x, y] + ([color] if color else [])
    work = frame[cols].dropna(subset=[x, y])
    if work.empty:
        raise ChartError("No rows have values for both axes.")
    notes = []
    if len(work) > MAX_SCATTER_POINTS:
        notes.append(f"Showing a random sample of {MAX_SCATTER_POINTS:,} of {len(work):,} points")
        work = work.sample(MAX_SCATTER_POINTS, random_state=0)
    if color:
        _column(frame, roles, color, "colouring", allowed=("categorical", "boolean", "text", "identifier"))
        work = work.assign(__g=_top_groups(work, color))
        datasets = [{"label": str(g), "points": [{"x": a, "y": b} for a, b in zip(part[x], part[y])]} for g, part in work.groupby("__g")]
    else:
        datasets = [{"label": f"{y} vs {x}", "points": [{"x": a, "y": b} for a, b in zip(work[x], work[y])]}]
    r = work[x].corr(work[y]) if len(work) > 2 else None
    return {"title": f"{y} vs {x}", "datasets": datasets, "x_label": x, "y_label": y, "notes": notes,
            "correlation": None if r is None or pd.isna(r) else round(float(r), 3)}


def _histogram(frame, roles, spec, _kind):
    x = _column(frame, roles, spec.get("x"), "the column to bin", allowed=("numeric",))
    values = frame[x].dropna().to_numpy(dtype=float)
    if len(values) == 0:
        raise ChartError(f"“{x}” has no values to plot.")
    bins = spec.get("bins")
    if bins in (None, "", "auto"):
        bins = int(np.clip(len(np.histogram_bin_edges(values, bins="auto")) - 1, 5, 40))
    else:
        bins = _clamp_int(bins, 2, 100, 10)
    counts, edges = np.histogram(values, bins=bins)
    labels = [f"{fmt_number(edges[i])} – {fmt_number(edges[i + 1])}" for i in range(len(counts))]
    return {"title": f"Distribution of {x}", "labels": labels, "datasets": [{"label": "Rows", "data": counts.tolist()}],
            "x_label": x, "y_label": "Number of rows", "notes": [f"{bins} bins"],
            "summary": {"mean": float(values.mean()), "median": float(np.median(values)), "min": float(values.min()), "max": float(values.max())}}


def _pie(frame, roles, spec, kind):
    x = _column(frame, roles, spec.get("x"), "the categories", allowed=("categorical", "boolean", "text", "identifier"))
    agg, y = _measure(frame, roles, spec, kind)
    if agg not in ("count", "sum"):
        raise ChartError("Pie charts show shares, so use Count or Sum.")
    top_n = _clamp_int(spec.get("top_n"), 2, 12, 8)
    work = frame.dropna(subset=[x]).assign(__x=lambda d: d[x].astype(str))
    result = _aggregate(work, "__x", y, agg).sort_values(ascending=False)
    if (result < 0).any():
        raise ChartError("Pie charts can't show negative totals. Try a bar chart.")
    notes = []
    if len(result) > top_n:
        other = result.iloc[top_n:].sum()
        result = pd.concat([result.iloc[:top_n], pd.Series({"Other": other})])
        notes.append(f"Top {top_n} shown, the rest grouped as Other")
    metric = _metric_title(agg, y)
    return {"title": f"{metric} by {x}", "labels": [str(i) for i in result.index], "datasets": [{"label": metric, "data": result.tolist()}],
            "x_label": x, "y_label": metric, "notes": notes, "agg": agg}
