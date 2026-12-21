import os

os.environ["DISABLE_MONITOR_THREAD"] = "true"

import pytest

from app.main import app, run_check_cycle, services, services_lock


@pytest.fixture(autouse=True)
def clear_services():
    """Clear global services dict after each test to prevent state leakage."""
    yield
    with services_lock:
        services.clear()


def test_health_endpoint():
    client = app.test_client()
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok"}


def test_add_and_get_service():
    client = app.test_client()
    data = {"name": "svc1", "url": "https://example.com", "interval": 5}
    resp = client.post("/service", json=data)
    assert resp.status_code == 201

    status = client.get("/service/svc1")
    assert status.status_code == 200
    json_data = status.get_json()
    assert json_data["name"] == "svc1"
    assert json_data["url"] == data["url"]
    assert isinstance(json_data["is_up"], bool)


def test_add_duplicate_service():
    client = app.test_client()
    data = {"name": "svc2", "url": "https://example.com", "interval": 5}
    assert client.post("/service", json=data).status_code == 201
    resp2 = client.post("/service", json=data)
    assert resp2.status_code == 400
    assert "already exists" in resp2.get_json()["error"]


def test_get_unknown_service():
    client = app.test_client()
    resp = client.get("/service/doesnotexist")
    assert resp.status_code == 404
    assert "Service not found" in resp.get_json()["error"]


def test_missing_fields():
    client = app.test_client()
    resp = client.post("/service", json={"name": ""})
    assert resp.status_code == 400
    assert "Missing 'name' or 'url'" in resp.get_json()["error"]


def test_reject_invalid_url_scheme():
    client = app.test_client()
    resp = client.post(
        "/service",
        json={"name": "bad", "url": "file:///etc/passwd", "interval": 5},
    )
    assert resp.status_code == 400
    assert "Invalid URL" in resp.get_json()["error"]


def test_reject_invalid_interval():
    client = app.test_client()
    resp = client.post(
        "/service",
        json={"name": "bad-int", "url": "https://example.com", "interval": 0},
    )
    assert resp.status_code == 400


def test_metrics_after_check_cycle(monkeypatch):
    class DummyResponse:
        status_code = 200

    monkeypatch.setattr(
        "app.main.requests.get",
        lambda url, timeout, allow_redirects=False: DummyResponse(),
    )

    client = app.test_client()
    client.post(
        "/service",
        json={"name": "svc3", "url": "https://example.com", "interval": 1},
    )
    run_check_cycle()

    resp = client.get("/metrics")
    assert resp.status_code == 200
    text = resp.get_data(as_text=True)
    assert "service_tracker_total_services 1.0" in text
    assert "service_tracker_active_services 1.0" in text
    assert 'service_tracker_uptime_ratio{name="svc3"} 1.0' in text
