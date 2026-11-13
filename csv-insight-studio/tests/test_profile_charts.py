import json

import numpy as np
import pandas as pd
import pytest

from app.charts import ChartError, apply_filters, build_chart
from app.profile import build_profile, correlations
from app.sample import make_sample_csv
from app.ingest import ingest_csv
from app.tables import table_page
from tests.conftest import ingest


@pytest.fixture(scope="module")
def demo():
    result = ingest_csv(make_sample_csv())
    return result.df, result.roles, build_profile(result.df, result.roles, result.meta)


def test_profile_finds_the_planted_issues(demo):
    _, _, profile = demo
    titles = {f["title"] for f in profile["findings"]}
    assert {"Duplicate rows", "Mostly empty column", "Possible outliers", "Whitespace trimmed"} <= titles
    assert profile["duplicates"] == 25 and profile["rows"] == 2425 and 0 <= profile["quality"]["score"] <= 100
    assert profile["findings"][0]["level"] == "warning"                       # warnings are listed before infos
    json.dumps(profile)                                                      # fully JSON-safe (no NaN, numpy or Timestamp objects)


def test_numeric_statistics_match_numpy(demo):
    df, _, profile = demo
    column = next(c for c in profile["column_profiles"] if c["name"] == "revenue")
    values = df["revenue"].dropna().to_numpy()
    stats = column["numeric"]
    assert stats["mean"] == pytest.approx(values.mean()) and stats["median"] == pytest.approx(np.median(values))
    assert stats["std"] == pytest.approx(values.std(ddof=1)) and sum(stats["histogram"]["counts"]) == len(values)
    assert len(stats["histogram"]["edges"]) == len(stats["histogram"]["counts"]) + 1


def test_categorical_and_datetime_profiles(demo):
    _, _, profile = demo
    by_name = {c["name"]: c for c in profile["column_profiles"]}
    assert by_name["region"]["top"][0]["pct"] > 15 and by_name["region"]["unique"] == 5
    assert by_name["order_date"]["datetime"]["min"].startswith("2024-01") and by_name["order_date"]["datetime"]["span_days"] > 700
    assert by_name["notes"]["missing_pct"] > 90


def test_findings_for_specific_problems():
    rows = ["price,qty,label,mixed,const"]
    for i in range(40):
        rows.append(f"{-5 if i == 3 else 10 + i},{i},{'a' if i % 2 else 'b'},{'x' if i == 7 else i},same")
    rows.append(rows[5])
    profile = build_profile(*(lambda r: (r.df, r.roles, r.meta))(ingest("\n".join(rows))))
    found = {(f["title"], tuple(f["columns"])) for f in profile["findings"]}
    assert ("Unexpected negative values", ("price",)) in found and ("Mixed types", ("mixed",)) in found
    assert ("Constant column", ("const",)) in found and any(f["title"] == "Duplicate rows" for f in profile["findings"])


def test_correlations_ignore_identifiers_and_rank_by_strength():
    df = pd.DataFrame({"id": range(1, 31), "x": np.arange(30.0), "y": np.arange(30.0) * 2 + 1, "noise": np.random.default_rng(1).normal(size=30)})
    roles = {"id": "identifier", "x": "numeric", "y": "numeric", "noise": "numeric"}
    corr = correlations(df, roles)
    assert "id" not in corr["columns"] and corr["pairs"][0]["r"] == pytest.approx(1.0) and {corr["pairs"][0]["a"], corr["pairs"][0]["b"]} == {"x", "y"}
    assert correlations(df[["id", "x"]], roles) == {"columns": ["x"], "matrix": [], "pairs": []}


def test_every_suggested_chart_actually_builds(demo):
    df, roles, profile = demo
    assert 3 <= len(profile["suggestions"]) <= 6
    for spec in profile["suggestions"]:
        assert build_chart(df, roles, spec)["rows_used"] > 0


# --------------------------------------------------------------------- chart builder
def test_bar_aggregations_and_sorting(demo):
    df, roles, _ = demo
    chart = build_chart(df, roles, {"type": "bar", "x": "category", "y": "revenue", "agg": "sum"})
    totals = df.groupby("category")["revenue"].sum().sort_values(ascending=False)
    assert chart["labels"] == totals.index.tolist() and chart["datasets"][0]["data"] == pytest.approx(totals.tolist())
    asc = build_chart(df, roles, {"type": "bar", "x": "category", "y": "revenue", "agg": "mean", "sort": "value_asc", "top_n": 3})
    assert len(asc["labels"]) == 3 and asc["datasets"][0]["data"] == sorted(asc["datasets"][0]["data"]) and "top 3" in asc["notes"][0]
    count = build_chart(df, roles, {"type": "bar", "x": "region", "agg": "count"})
    assert sum(count["datasets"][0]["data"]) == df["region"].notna().sum()


def test_grouped_bars_keep_top_groups_and_merge_the_rest():
    df = pd.DataFrame({"a": list("xy") * 40, "g": [f"g{i % 9}" for i in range(80)], "v": range(80)})
    roles = {"a": "categorical", "g": "categorical", "v": "numeric"}
    chart = build_chart(df, roles, {"type": "bar", "x": "a", "y": "v", "agg": "sum", "group_by": "g"})
    assert len(chart["datasets"]) == 7 and "Other" in [d["label"] for d in chart["datasets"]]


@pytest.mark.parametrize("resolution, expected_first, expected_len", [("year", "2024", 2), ("quarter", "2024-Q1", 8), ("month", "2024-01", 24)])
def test_line_chart_date_resolution_fills_gaps(demo, resolution, expected_first, expected_len):
    df, roles, _ = demo
    chart = build_chart(df, roles, {"type": "line", "x": "order_date", "y": "units", "agg": "sum", "resolution": resolution})
    assert chart["labels"][0] == expected_first and len(chart["labels"]) == expected_len and None not in chart["datasets"][0]["data"]


def test_line_chart_gaps_stay_empty_for_averages_and_zero_for_sums():
    df = pd.DataFrame({"d": pd.to_datetime(["2024-01-05", "2024-03-05"]), "v": [10.0, 20.0]})
    roles = {"d": "datetime", "v": "numeric"}
    mean = build_chart(df, roles, {"type": "line", "x": "d", "y": "v", "agg": "mean", "resolution": "month"})
    total = build_chart(df, roles, {"type": "line", "x": "d", "y": "v", "agg": "sum", "resolution": "month"})
    assert mean["datasets"][0]["data"] == [10.0, None, 20.0] and total["datasets"][0]["data"] == [10.0, 0.0, 20.0]


def test_scatter_samples_large_inputs_and_reports_correlation():
    rng = np.random.default_rng(0)
    x = rng.normal(size=5000)
    df = pd.DataFrame({"x": x, "y": x * 2 + rng.normal(scale=0.1, size=5000), "g": rng.choice(list("abc"), 5000)})
    roles = {"x": "numeric", "y": "numeric", "g": "categorical"}
    chart = build_chart(df, roles, {"type": "scatter", "x": "x", "y": "y"})
    assert len(chart["datasets"][0]["points"]) == 2000 and chart["correlation"] > 0.99 and "random sample" in chart["notes"][0]
    assert len(build_chart(df, roles, {"type": "scatter", "x": "x", "y": "y", "group_by": "g"})["datasets"]) == 3


def test_histogram_bins_and_summary(demo):
    df, roles, _ = demo
    chart = build_chart(df, roles, {"type": "histogram", "x": "unit_price", "bins": 8})
    assert len(chart["labels"]) == 8 and sum(chart["datasets"][0]["data"]) == df["unit_price"].notna().sum() and chart["summary"]["min"] <= chart["summary"]["median"]
    assert 5 <= len(build_chart(df, roles, {"type": "histogram", "x": "unit_price"})["labels"]) <= 40


def test_pie_groups_the_tail_and_rejects_negative_totals():
    df = pd.DataFrame({"c": [f"c{i}" for i in range(20)] * 2, "v": range(40)})
    roles = {"c": "categorical", "v": "numeric"}
    chart = build_chart(df, roles, {"type": "pie", "x": "c", "top_n": 5})
    assert chart["labels"][-1] == "Other" and len(chart["labels"]) == 6 and sum(chart["datasets"][0]["data"]) == 40
    negative = pd.DataFrame({"c": ["a", "b"], "v": [-5, 3]})
    with pytest.raises(ChartError, match="negative"):
        build_chart(negative, roles, {"type": "pie", "x": "c", "y": "v", "agg": "sum"})
    with pytest.raises(ChartError, match="Count or Sum"):
        build_chart(df, roles, {"type": "pie", "x": "c", "y": "v", "agg": "mean"})


@pytest.mark.parametrize("spec, message", [
    ("nope", "Invalid chart"), ({"type": "radar"}, "Chart type"), ({"type": "bar", "y": "revenue"}, "Choose a column"),
    ({"type": "bar", "x": "ghost", "agg": "count"}, "Choose a column"), ({"type": "bar", "x": "region", "y": "region", "agg": "sum"}, "can't be used"),
    ({"type": "bar", "x": "region", "agg": "median-ish"}, "Aggregation"), ({"type": "bar", "x": "region", "agg": "count", "group_by": "region"}, "different column"),
    ({"type": "scatter", "x": "units", "y": "region"}, "can't be used"), ({"type": "histogram", "x": "region"}, "can't be used"),
    ({"type": "line", "x": "order_date", "agg": "count", "resolution": "decade"}, "resolution"),
    ({"type": "bar", "x": "unit_price", "agg": "count"}, "too many distinct"),
])
def test_invalid_specs_give_helpful_errors(demo, spec, message):
    df, roles, _ = demo
    with pytest.raises(ChartError, match=message):
        build_chart(df, roles, spec)


def test_filters(demo):
    df, roles, _ = demo
    count = lambda *f: len(apply_filters(df, roles, list(f)))  # noqa: E731
    assert count({"column": "units", "op": "gt", "value": 5}) == (df["units"] > 5).sum()
    assert count({"column": "region", "op": "eq", "value": "north"}) == (df["region"].str.lower() == "north").sum()  # text eq is case-insensitive
    assert count({"column": "region", "op": "in", "value": ["North", "South"]}) == df["region"].isin(["North", "South"]).sum()
    assert count({"column": "product", "op": "contains", "value": "desk"}) == df["product"].str.contains("desk", case=False).sum()
    assert count({"column": "order_date", "op": "ge", "value": "2025-01-01"}) == (df["order_date"] >= "2025-01-01").sum()
    assert count({"column": "rating", "op": "is_missing"}) == df["rating"].isna().sum() and count({"column": "rating", "op": "not_missing"}) == df["rating"].notna().sum()
    assert count({"column": "region", "op": "eq", "value": "North"}, {"column": "units", "op": "ge", "value": 3}) < count({"column": "region", "op": "eq", "value": "North"})
    for bad, message in [({"column": "units", "op": "contains", "value": "1"}, "does not apply"), ({"column": "units", "op": "gt", "value": "abc"}, "not a valid"),
                         ({"column": "ghost", "op": "eq", "value": 1}, "does not exist"), ({"column": "units", "op": "gt", "value": ""}, "Enter a value")]:
        with pytest.raises(ChartError, match=message):
            apply_filters(df, roles, [bad])
    with pytest.raises(ChartError, match="at most"):
        apply_filters(df, roles, [{"column": "units", "op": "gt", "value": 1}] * 6)
    with pytest.raises(ChartError, match="No rows match"):
        build_chart(df, roles, {"type": "bar", "x": "region", "agg": "count", "filters": [{"column": "units", "op": "gt", "value": 10**6}]})


def test_table_paging_sorting_and_search(demo):
    df, roles, _ = demo
    page = table_page(df, roles, page=2, page_size=10, sort="revenue", direction="desc")
    assert page["page"] == 2 and len(page["rows"]) == 10 and page["total"] == len(df)
    revenue_index = [c["name"] for c in page["columns"]].index("revenue")
    assert page["rows"][0][revenue_index] <= df["revenue"].nlargest(10).iloc[-1]
    search = table_page(df, roles, query="standing desk", page_size=50)
    assert 0 < search["total"] < len(df) and all("Standing Desk" in row for row in search["rows"])
    clamped = table_page(df, roles, page=10**6, page_size=10**6)
    assert clamped["page_size"] == 200 and clamped["page"] == clamped["pages"]
    assert table_page(df, roles, query="zzzz-not-there")["total"] == 0 and table_page(df, roles, sort="ghost")["total"] == len(df)
    json.dumps(page)
