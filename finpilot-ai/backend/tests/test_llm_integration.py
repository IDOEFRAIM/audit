"""Tests d'integration FACULTATIFS avec un vrai llama-server (desactives par defaut).

Lancer :  pytest -m llm_integration -o addopts=""   (llama-server doit tourner sur 127.0.0.1:8080)
"""

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from tests.test_analysis_api import TWO_MONTHS, load

pytestmark = pytest.mark.llm_integration


def _server_up() -> bool:
    try:
        return httpx.get(f"{Settings().llm_base_url}/models", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


@pytest.mark.skipif(not _server_up(), reason="llama-server injoignable")
def test_real_model_answer_is_validated_or_falls_back(client: TestClient, org_id: str, imp) -> None:  # type: ignore[no-untyped-def]
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    load(imp, "journal", "j.csv", TWO_MONTHS)
    r = client.post(
        f"/api/organizations/{org_id}/ai/ask",
        json={"question": "Compare les performances des deux derniers mois."},
    )
    assert r.status_code == 200
    d = r.json()
    assert d["mode"] in ("llm", "deterministic")
    assert d["answer"]["observations"]  # llm valide OU repli : jamais vide
    print("MODE:", d["mode"], d["fallback_reason"])
