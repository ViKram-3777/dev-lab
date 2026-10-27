import os
import time
from datetime import datetime

import pytest

from filesense.config import parse_config
from filesense.journal import Journal

OLD = datetime(2025, 3, 14, 12, 0).timestamp()  # default mtime for test files: 14 March 2025, local time


def make_file(directory, name, content="x", mtime=OLD):
    path = directory / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode())
    os.utime(path, (mtime, mtime))
    return path


def make_config(rules=None, **settings):
    rules = rules or [
        {"name": "Images", "destination": "Images/{year}", "match": {"extensions": ["jpg", "png"]}},
        {"name": "Docs", "destination": "Docs", "match": {"extensions": ["pdf", "txt"]}},
    ]
    return parse_config({"settings": {"min_age_seconds": 0, **settings}, "rules": rules})


@pytest.fixture
def journal(tmp_path):
    return Journal(tmp_path / "journal.sqlite")


@pytest.fixture
def folder(tmp_path):
    path = tmp_path / "inbox"
    path.mkdir()
    return path
