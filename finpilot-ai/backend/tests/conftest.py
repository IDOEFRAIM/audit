from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.main import create_app
from app.persistence.db import get_session, make_engine
from app.persistence.models import Base

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data", max_upload_mb=1)


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    eng = make_engine(f"sqlite:///{(tmp_path / 't.db').as_posix()}")
    Base.metadata.create_all(eng)
    return eng


@pytest.fixture
def client(settings: Settings, engine: Engine) -> Iterator[TestClient]:
    app = create_app()

    def _session() -> Iterator[Session]:
        with Session(engine, expire_on_commit=False) as s:
            yield s

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[get_settings] = lambda: settings
    yield TestClient(app)


@pytest.fixture
def org_id(client: TestClient) -> str:
    r = client.post("/api/organizations", json={"name": "Demo SARL (démo)"})
    assert r.status_code == 201
    return str(r.json()["id"])


class Importer:
    def __init__(self, client: TestClient, org_id: str) -> None:
        self.c, self.org = client, org_id

    def upload(self, kind: str, name: str, content: bytes):  # type: ignore[no-untyped-def]
        return self.c.post(f"/api/organizations/{self.org}/imports",
                           data={"kind": kind}, files={"file": (name, content)})

    def stage(self, kind: str, name: str, content: bytes) -> dict:  # type: ignore[type-arg]
        r = self.upload(kind, name, content)
        assert r.status_code == 201, r.text
        return r.json()  # type: ignore[no-any-return]

    def _post(self, batch: str, action: str, opts: dict):  # type: ignore[no-untyped-def,type-arg]
        return self.c.post(f"/api/organizations/{self.org}/imports/{batch}/{action}", json=opts)

    def validate(self, batch: str, opts: dict):  # type: ignore[no-untyped-def,type-arg]
        return self._post(batch, "validate", opts)

    def commit(self, batch: str, opts: dict):  # type: ignore[no-untyped-def,type-arg]
        return self._post(batch, "commit", opts)

    def run(self, kind: str, name: str, content: bytes, **extra: object):  # type: ignore[no-untyped-def]
        """stage + validate avec le mapping suggere. Retourne (staged, opts, rapport)."""
        staged = self.stage(kind, name, content)
        opts = {"mapping": staged["suggested_mapping"], **extra}
        r = self.validate(staged["batch_id"], opts)
        assert r.status_code == 200, r.text
        return staged, opts, r.json()


@pytest.fixture
def imp(client: TestClient, org_id: str) -> Importer:
    return Importer(client, org_id)
