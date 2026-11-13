import io
import os
import sqlite3
import time

import pandas as pd
import pytest

from app import create_app
from app.sample import make_sample_csv

CSV = "id,date,region,qty,zip\n" + "\n".join(f"{i},2024-01-{i % 28 + 1:02d},{'N' if i % 2 else 'S'},{i % 9 + 1},0{1000 + i}" for i in range(1, 41))


def make_app(tmp_path, **config):
    return create_app({"TESTING": True, "SECRET_KEY": "test", "DATABASE": str(tmp_path / "t.sqlite"), "UPLOAD_DIR": str(tmp_path / "files"), **config},
                      instance_path=str(tmp_path))


@pytest.fixture
def app(tmp_path):
    return make_app(tmp_path)


@pytest.fixture
def client(app):
    return app.test_client()


def headers(client):
    client.get("/")
    with client.session_transaction() as sess:
        return {"X-CSRF-Token": sess["csrf"]}


def upload(client, content=CSV, name="data.csv", **kwargs):
    raw = content.encode() if isinstance(content, str) else content
    return client.post("/api/datasets", data={"file": (io.BytesIO(raw), name)}, headers=headers(client), content_type="multipart/form-data", **kwargs)


def new_dataset(client, **kw):
    response = upload(client, **kw)
    assert response.status_code == 201, response.get_json()
    return response.get_json()["dataset"]["id"]


def test_pages_and_security_headers(client):
    response = client.get("/")
    assert response.status_code == 200 and "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["X-Frame-Options"] == "DENY" and client.get("/nope").status_code == 404 and client.get("/api/nope").get_json()["error"]


def test_upload_list_profile_and_workspace(client):
    created = upload(client).get_json()["dataset"]
    assert created["rows"] == 40 and created["columns"] == 5 and created["name"] == "data.csv" and 0 <= created["quality"] <= 100
    assert [d["id"] for d in client.get("/api/datasets").get_json()["datasets"]] == [created["id"]]
    detail = client.get(f"/api/datasets/{created['id']}").get_json()
    assert detail["roles"]["date"] == "datetime" and detail["roles"]["id"] == "identifier" and detail["profile"]["rows"] == 40
    page = client.get(f"/d/{created['id']}")
    assert page.status_code == 200 and b"data.csv" in page.data


def test_sample_dataset_has_planted_findings(client):
    response = client.post("/api/datasets/sample", headers=headers(client))
    assert response.status_code == 201
    profile = client.get(f"/api/datasets/{response.get_json()['dataset']['id']}").get_json()["profile"]
    assert profile["duplicates"] == 25 and len(profile["suggestions"]) >= 4


@pytest.mark.parametrize("content, name, status, fragment", [
    (CSV, "data.exe", 415, "csv"), (b"", "empty.csv", 422, "empty"), (b"a,b\x00\x01", "bin.csv", 422, "binary"),
    ("a,b,c\n", "header.csv", 422, "no data rows"), (b"\xff\xd8\xff\xe0\x00\x10JFIF", "photo.csv", 422, "binary"),
])
def test_upload_validation(client, content, name, status, fragment):
    response = upload(client, content, name)
    assert response.status_code == status and fragment in response.get_json()["error"].lower()


def test_upload_requires_a_file_and_csrf(client):
    assert client.post("/api/datasets", data={}, headers=headers(client), content_type="multipart/form-data").status_code == 400
    assert client.post("/api/datasets", data={"file": (io.BytesIO(b"a\n1"), "x.csv")}, content_type="multipart/form-data").status_code == 400  # no CSRF token
    assert client.delete("/api/datasets/" + "a" * 32).status_code == 400


def test_size_and_shape_limits(tmp_path):
    small = make_app(tmp_path / "a", MAX_CONTENT_LENGTH=500).test_client()
    response = upload(small, "x\n" + "1234567890\n" * 100)
    assert response.status_code == 413 and "too large" in response.get_json()["error"]
    rows = make_app(tmp_path / "b", MAX_ROWS=10).test_client()
    assert upload(rows).status_code == 422 and "Too many rows" in upload(rows).get_json()["error"]


def test_unexpected_analysis_errors_become_422_not_500(tmp_path, monkeypatch):
    client = make_app(tmp_path).test_client()
    monkeypatch.setattr("app.api.build_profile", lambda *a, **k: 1 / 0)
    response = upload(client)
    assert response.status_code == 422 and "could not be analyzed" in response.get_json()["error"]


def test_datasets_are_private_to_their_owner(app):
    alice, mallory = app.test_client(), app.test_client()
    dataset_id = new_dataset(alice)
    token = headers(mallory)
    assert mallory.get("/api/datasets").get_json()["datasets"] == []
    for method, url in [("get", f"/api/datasets/{dataset_id}"), ("get", f"/d/{dataset_id}"), ("get", f"/api/datasets/{dataset_id}/rows"),
                        ("get", f"/api/datasets/{dataset_id}/download"), ("get", f"/api/datasets/{dataset_id}/profile.json"),
                        ("delete", f"/api/datasets/{dataset_id}")]:
        assert getattr(mallory, method)(url, headers=token).status_code == 404, url
    assert mallory.post(f"/api/datasets/{dataset_id}/chart", json={"type": "histogram", "x": "qty"}, headers=token).status_code == 404
    assert alice.get(f"/api/datasets/{dataset_id}").status_code == 200  # and the owner is unaffected


@pytest.mark.parametrize("bad_id", ["zzz", "0" * 31, "g" * 32, "..%2F..%2Fetc%2Fpasswd", "a" * 33])
def test_malformed_ids_are_rejected(client, bad_id):
    assert client.get(f"/api/datasets/{bad_id}").status_code == 404
    assert client.delete(f"/api/datasets/{bad_id}", headers=headers(client)).status_code == 404


def test_chart_and_rows_endpoints(client):
    dataset_id = new_dataset(client)
    chart = client.post(f"/api/datasets/{dataset_id}/chart", json={"type": "bar", "x": "region", "y": "qty", "agg": "sum"}, headers=headers(client))
    assert chart.status_code == 200 and sorted(chart.get_json()["labels"]) == ["N", "S"]
    bad = client.post(f"/api/datasets/{dataset_id}/chart", json={"type": "bar", "x": "region", "y": "region", "agg": "sum"}, headers=headers(client))
    assert bad.status_code == 422 and "can't be used" in bad.get_json()["error"]
    assert client.post(f"/api/datasets/{dataset_id}/chart", data="not json", headers=headers(client)).status_code == 422
    page = client.get(f"/api/datasets/{dataset_id}/rows?page=2&page_size=10&sort=qty&dir=desc").get_json()
    assert page["page"] == 2 and len(page["rows"]) == 10 and page["total"] == 40
    assert client.get(f"/api/datasets/{dataset_id}/rows?q=zzz").get_json()["total"] == 0


def test_download_cleans_duplicates_and_neutralises_formulas(client):
    csv = "name,amount\n" + "\n".join(["=SUM(A1)," + str(i) for i in range(5)] + ["dup,1", "dup,1", "@cmd,2", "ok,3"] * 3)
    dataset_id = new_dataset(client, content=csv)
    full = client.get(f"/api/datasets/{dataset_id}/download")
    assert full.mimetype == "text/csv" and "attachment" in full.headers["Content-Disposition"] and "-clean.csv" in full.headers["Content-Disposition"]
    text = full.get_data(as_text=True)
    assert "'=SUM(A1)" in text and "'@cmd" in text and "\n=SUM" not in text
    deduped = pd.read_csv(io.StringIO(client.get(f"/api/datasets/{dataset_id}/download?drop_duplicates=1").get_data(as_text=True)))
    assert len(deduped) < len(pd.read_csv(io.StringIO(text))) and not deduped.duplicated().any()
    assert client.get(f"/api/datasets/{dataset_id}/profile.json").mimetype == "application/json"


def test_delete_removes_file_and_cache(app, client):
    dataset_id = new_dataset(client)
    client.get(f"/api/datasets/{dataset_id}/rows")  # warms the in-memory cache
    path = os.path.join(app.config["UPLOAD_DIR"], f"{dataset_id}.csv")
    assert os.path.exists(path) and dataset_id in app.extensions["store"]._cache
    assert client.delete(f"/api/datasets/{dataset_id}", headers=headers(client)).status_code == 204
    assert not os.path.exists(path) and dataset_id not in app.extensions["store"]._cache
    assert client.get(f"/api/datasets/{dataset_id}").status_code == 404 and client.delete(f"/api/datasets/{dataset_id}", headers=headers(client)).status_code == 404


def test_only_the_newest_datasets_are_kept_per_user(tmp_path):
    app = make_app(tmp_path, MAX_DATASETS_PER_USER=2)
    client = app.test_client()
    ids = []
    for index in range(3):
        ids.append(new_dataset(client, name=f"d{index}.csv"))
        time.sleep(0.01)
    assert [d["name"] for d in client.get("/api/datasets").get_json()["datasets"]] == ["d2.csv", "d1.csv"]
    assert not os.path.exists(os.path.join(app.config["UPLOAD_DIR"], f"{ids[0]}.csv"))


def test_expired_datasets_and_orphan_files_are_pruned_on_startup(tmp_path):
    app = make_app(tmp_path)
    client = app.test_client()
    old_id, fresh_id = new_dataset(client, name="old.csv"), new_dataset(client, name="fresh.csv")
    orphan = os.path.join(app.config["UPLOAD_DIR"], "f" * 32 + ".csv")
    open(orphan, "w").write("a\n1")
    with sqlite3.connect(tmp_path / "t.sqlite") as db:
        db.execute("UPDATE datasets SET created_at = ? WHERE id = ?", (time.time() - 100 * 3600, old_id))
    make_app(tmp_path)  # a fresh process pointed at the same files prunes on startup
    with sqlite3.connect(tmp_path / "t.sqlite") as db:
        remaining = [row[0] for row in db.execute("SELECT name FROM datasets")]
    assert remaining == ["fresh.csv"]
    assert not os.path.exists(os.path.join(app.config["UPLOAD_DIR"], f"{old_id}.csv")) and not os.path.exists(orphan)
    assert os.path.exists(os.path.join(app.config["UPLOAD_DIR"], f"{fresh_id}.csv"))


def test_reloading_from_disk_preserves_types_and_results(app, client):
    dataset_id = new_dataset(client)
    store = app.extensions["store"]
    spec = {"type": "line", "x": "date", "y": "qty", "agg": "sum", "resolution": "month"}
    before = client.post(f"/api/datasets/{dataset_id}/chart", json=spec, headers=headers(client)).get_json()
    store._cache.clear()  # force a re-read of the saved CSV
    after = client.post(f"/api/datasets/{dataset_id}/chart", json=spec, headers=headers(client)).get_json()
    assert before == after
    first_page = client.get(f"/api/datasets/{dataset_id}/rows").get_json()
    assert first_page["rows"][0][4] == "01001"   # leading-zero zip code survived the round trip as text


def test_upload_rate_limit(tmp_path):
    client = make_app(tmp_path, UPLOADS_PER_MINUTE=3).test_client()
    codes = [upload(client).status_code for _ in range(5)]
    assert codes == [201, 201, 201, 429, 429]
