"""A realistic, deterministic demo dataset (with deliberate data-quality issues for the profiler to find)."""
import io

import numpy as np
import pandas as pd

PRODUCTS = {
    "Electronics": (["Wireless Earbuds", "Smart Speaker", "Phone Charger", "Webcam", "Tablet"], 120),
    "Furniture": (["Desk Chair", "Standing Desk", "Bookshelf", "Floor Lamp"], 210),
    "Office Supplies": (["Notebook Pack", "Gel Pens", "Stapler", "Desk Organizer", "Printer Paper"], 14),
    "Clothing": (["Rain Jacket", "Running Shoes", "Wool Socks", "Denim Jeans"], 55),
    "Groceries": (["Coffee Beans", "Green Tea", "Olive Oil", "Granola"], 9),
}


def make_sample_csv():
    rng = np.random.default_rng(42)
    n = 2400
    dates = pd.Timestamp("2024-01-01") + pd.to_timedelta(rng.integers(0, 730, n), unit="D")
    category = rng.choice(list(PRODUCTS), n, p=[0.2, 0.12, 0.28, 0.2, 0.2])
    product = [rng.choice(PRODUCTS[c][0]) for c in category]
    base = np.array([PRODUCTS[c][1] for c in category], dtype=float)
    price = np.round(base * rng.lognormal(0, 0.18, n), 2)
    season = np.where(np.isin(dates.month, [11, 12]), 1.45, np.where(np.isin(dates.month, [6, 7]), 0.85, 1.0))
    growth = 1 + (dates - dates.min()).days / 730 * 0.35
    units = np.maximum(1, rng.poisson(2.2 * season * growth)).astype(int)
    discount = rng.choice([0, 0.05, 0.1, 0.15, 0.2, 0.3], n, p=[0.45, 0.15, 0.15, 0.1, 0.1, 0.05])
    revenue = np.round(units * price * (1 - discount), 2)
    revenue[rng.choice(n, 6, replace=False)] *= 20  # outliers
    rating = rng.choice([1, 2, 3, 4, 5], n, p=[0.05, 0.08, 0.17, 0.35, 0.35]).astype(float)
    rating[rng.random(n) < 0.08] = np.nan
    returned = np.where(rng.random(n) < np.where(category == "Electronics", 0.11, 0.04), "Yes", "No")
    notes = np.where(rng.random(n) < 0.07, rng.choice(["gift order", "express shipping", "bulk discount", "damaged box"], n), None)
    region = rng.choice(["North", "South", "East", "West", "Central"], n, p=[0.26, 0.22, 0.2, 0.2, 0.12]).astype(object)
    region[rng.choice(n, 40, replace=False)] = [" " + r for r in region[rng.choice(n, 40, replace=False)]][:40]
    frame = pd.DataFrame({
        "order_id": [f"ORD-{i:05d}" for i in range(1, n + 1)], "order_date": dates.strftime("%Y-%m-%d"), "region": region,
        "category": category, "product": product, "customer_segment": rng.choice(["Consumer", "Corporate", "Small Business"], n, p=[0.55, 0.3, 0.15]),
        "units": units, "unit_price": price, "discount": discount, "revenue": revenue, "rating": rating, "returned": returned, "notes": notes})
    frame = pd.concat([frame, frame.sample(25, random_state=1)], ignore_index=True)  # exact duplicates
    buffer = io.StringIO()
    frame.to_csv(buffer, index=False)
    return buffer.getvalue().encode("utf-8")
