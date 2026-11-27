from decimal import Decimal

from fastapi.testclient import TestClient

from app.core.config import Settings
from tests.conftest import FIXTURES


def test_demo_loads_clearly_labelled_and_is_idempotent(client: TestClient, settings: Settings) -> None:
    settings.fixtures_dir = FIXTURES
    r = client.post("/api/demo")
    assert r.status_code == 200 and r.json()["name"].startswith("[DÉMO]")
    org = r.json()["id"]
    assert client.post("/api/demo").json()["id"] == org
    assert len(client.get("/api/organizations").json()) == 1
    res = client.get(f"/api/organizations/{org}/analysis").json()
    m = next(m for m in res["metrics"] if m["code"] == "result" and m["period"] == "2024-01")
    assert Decimal(m["value"]) == Decimal("600000")
    assert len(client.get(f"/api/organizations/{org}/imports").json()) == 2


def test_demo_missing_fixtures_is_explicit_error(client: TestClient, settings: Settings, tmp_path) -> None:  # type: ignore[no-untyped-def]
    settings.fixtures_dir = tmp_path
    assert client.post("/api/demo").status_code == 404
    assert client.get("/api/organizations").json() == []
