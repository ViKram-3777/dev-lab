import pytest

from app.ingest import ingest_csv


def ingest(text, **kwargs):
    raw = text.encode("utf-8") if isinstance(text, str) else text
    return ingest_csv(raw, **kwargs)


@pytest.fixture
def sales():
    """A small dataset with a bit of everything."""
    rows = ["id,date,region,qty,price,flag"]
    regions = ["North", "South", "East"]
    for i in range(1, 61):
        rows.append(f"{i},2024-0{1 + i % 9}-{10 + i % 15},{regions[i % 3]},{i % 7 + 1},{10 + i * 1.5:.2f},{'yes' if i % 4 else 'no'}")
    return ingest("\n".join(rows))
