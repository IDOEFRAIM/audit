import pytest
from fastapi.testclient import TestClient

from app.ai.client import LLMConfigError, OpenAICompatClient
from app.core.config import Settings
from tests.conftest import Importer


def test_defaults_are_local_only() -> None:
    s = Settings()
    assert s.host == "127.0.0.1" and s.llm_base_url.startswith("http://127.0.0.1")
    assert s.llm_allow_remote is False and s.single_user_mode is True
    assert "*" not in s.cors_origins


def test_remote_llm_refused_by_default() -> None:
    with pytest.raises(LLMConfigError):
        OpenAICompatClient(Settings(llm_base_url="https://api.example.com/v1"))
    with pytest.raises(LLMConfigError):
        OpenAICompatClient(Settings(llm_base_url="http://0.0.0.0:8080/v1"))


def test_cors_rejects_unknown_origin(client: TestClient) -> None:
    r = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_upload_filename_traversal_is_neutralised(
    client: TestClient, imp: Importer, settings: Settings
) -> None:
    staged = imp.stage(
        "journal",
        "../../../evil.csv",
        b"entry_id,entry_date,account_code,debit,credit,currency\nA,2024-01-01,521,1,0,XOF\n",
    )
    assert staged["batch_id"]
    root = settings.upload_dir.resolve()
    files = [p for p in settings.data_dir.rglob("*") if p.is_file() and p.suffix != ".db"]
    assert files and all(root in p.resolve().parents for p in files)
    assert not any(p.name == "evil.csv" for p in files)  # stocke sous un nom genere


def test_upload_too_large_and_bad_type_rejected(client: TestClient, imp: Importer) -> None:
    assert imp.upload("journal", "big.csv", b"a" * (2 * 1024 * 1024)).status_code in (413, 422)
    assert imp.upload("journal", "x.exe", b"MZ").status_code in (415, 422)


def test_unknown_org_is_404_everywhere(client: TestClient) -> None:
    for path in ("analysis", "anomalies", "reports", "imports"):
        assert client.get(f"/api/organizations/{'0' * 32}/{path}").status_code == 404
