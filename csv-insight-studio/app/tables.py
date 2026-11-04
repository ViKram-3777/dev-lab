"""Server-side paging, sorting and searching for the data table."""
import pandas as pd

from .util import is_text, to_py

MAX_PAGE_SIZE = 200


def table_page(df, roles, *, page=1, page_size=25, sort=None, direction="asc", query=""):
    frame = df
    query = (query or "").strip()
    if query:
        text_cols = [c for c in frame.columns if is_text(frame[c])]
        mask = pd.Series(False, index=frame.index)
        for col in text_cols:
            mask |= frame[col].str.contains(query, case=False, regex=False, na=False)
        frame = frame[mask]
    if sort in frame.columns:
        frame = frame.sort_values(sort, ascending=(direction != "desc"), kind="stable", na_position="last")
    page_size = max(5, min(MAX_PAGE_SIZE, page_size))
    total = len(frame)
    pages = max(1, -(-total // page_size))
    page = max(1, min(page, pages))
    chunk = frame.iloc[(page - 1) * page_size: page * page_size]
    return to_py({"columns": [{"name": c, "role": roles[c]} for c in frame.columns], "rows": chunk.to_numpy(dtype=object).tolist(),
                  "total": total, "page": page, "pages": pages, "page_size": page_size})
