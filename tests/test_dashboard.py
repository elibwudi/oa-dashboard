"""用公开的合成样例复核跨期办结、会签和接口汇总。"""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    from backend import app, sync
    monkeypatch.setattr(app, 'service', sync.Service(tmp_path, sync.Snapshot.example()))
    return TestClient(app.app, base_url="http://127.0.0.1")


def test_api_totals(client):
    assert client.get("/").status_code == 200
    source = client.get("/api/source").json()
    assert source["as_of"] == "2025-06-30 05:00:00"
    assert source["mode"] == "demo"
    assert source["departments"]
    data = client.get("/api/dashboard?start=2025-06-01&end=2025-06-30").json()
    assert data["totals"] == dict(started=11, completed=9, pending=4, handled=9,
                                  pending_flows=3, hours=29.0, work_hours=9.8)
    assert len(data["daily"]) == 30
    for field in ("completed", "started"):
        for group in ("daily", "origins", "templates"):
            assert sum(r[field] for r in data[group]) == data["totals"][field]
    for group in ("nodes", "templates", "origins", "handling"):
        assert sum(r["pending"] for r in data[group]) == data["totals"]["pending"]
    for group in ("nodes", "handling", "people"):
        assert sum(r["handled"] for r in data[group]) == data["totals"]["handled"]
    assert all(r["name"].startswith("P") for r in data["people"])
    one = client.get("/api/dashboard?start=2025-06-29&end=2025-06-29").json()
    assert one["totals"]["pending"] == data["totals"]["pending"]


def test_input(client):
    assert client.get('/api/dashboard?start=2025-05-01&end=2025-06-01').status_code == 422
    assert client.get('/api/dashboard?start=2025-06-10&end=2025-06-01').status_code == 422
    assert client.get('/api/dashboard?start=2025-06-10&end=2025-07-01').status_code == 422
    assert client.get('/api/dashboard?start=2025-06-09&end=2025-06-10&department=xyz').status_code == 422
    assert client.get('/api/source', headers={'host':'example.org'}).status_code == 400
    assert client.get('/flows.csv').status_code == 404
