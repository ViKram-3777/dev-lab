"""Small helpers shared across modules."""
import math
from datetime import date, datetime

import numpy as np
import pandas as pd


def to_py(value):
    """Recursively convert numpy/pandas values to plain JSON-safe Python (NaN/inf -> None)."""
    if value is None or value is pd.NaT:
        return None
    if isinstance(value, dict):
        return {str(k): to_py(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_py(v) for v in value]
    if isinstance(value, np.ndarray):
        return [to_py(v) for v in value.tolist()]
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        number = float(value)
        return None if math.isnan(number) or math.isinf(number) else number
    if isinstance(value, pd.Timestamp):
        return None if pd.isna(value) else (value.date().isoformat() if value == value.normalize() else value.isoformat(timespec="seconds"))
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if pd.isna(value):
        return None
    return str(value)


def fmt_number(value):
    """Short readable number for labels (4 significant digits)."""
    if value is None:
        return ""
    if float(value).is_integer() and abs(value) < 1e15:
        return f"{int(value):,}".replace(",", "")
    return f"{value:.4g}"


def is_text(series):
    """True for string/object columns (pandas 2 uses object, pandas 3 uses a dedicated str dtype)."""
    return pd.api.types.is_string_dtype(series) or pd.api.types.is_object_dtype(series)
