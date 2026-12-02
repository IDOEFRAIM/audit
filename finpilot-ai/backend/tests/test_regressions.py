"""Tests de regression des defauts identifies apres la Phase 6 (Lot 1)."""

import json

import pytest
from fastapi.testclient import TestClient

from app.ai.facts import Fact
from app.ai.fallback import build_deterministic
from app.ai.schemas import LLMAnswer
from app.ai.validate import RejectedAnswer, validate_answer
from app.api.ai import get_llm_client
from tests.conftest import FIXTURES, Importer
from tests.test_ai import FakeLLM
from tests.test_analysis_api import load


@pytest.fixture
def demo(client: TestClient, org_id: str, imp: Importer) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    load(imp, "journal", "j.csv", (FIXTURES / "journal_demo.csv").read_bytes())
    return org_id


def ask(client: TestClient, org: str, q: str) -> dict:  # type: ignore[type-arg]
    r = client.post(f"/api/organizations/{org}/ai/ask", json={"question": q, "use_llm": False})
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def test_A_period_is_never_duplicated_in_labels(client: TestClient, demo: str) -> None:
    """Defaut A : « Produits (2024-01) (2024-01) ». La periode est un champ distinct du libelle."""
    for q in (
        "Compare les performances des deux derniers mois.",
        "Pourquoi mes charges ont-elles augmenté ?",
    ):
        r = ask(client, demo, q)
        for f in r["answer"]["sources"]:
            assert not f["period"] or f["period"] not in f["label"], f
        for o in r["answer"]["observations"]:
            for period in ("2024-01", "2024-02"):
                assert o["text"].count(f"({period})") <= 1, o["text"]


def test_B_no_cited_accounts_without_accounts(client: TestClient, demo: str) -> None:
    """Defaut B : pas de « comptes cites » quand aucun compte n'est fourni."""
    # Cause reelle : les observations etaient tronquees a 8 faits alors que l'interpretation citait des
    # comptes (leurs faits venaient apres). Desormais les comptes cites sont dans les observations.
    for q in (
        "Compare les performances des deux derniers mois.",
        "Pourquoi mes charges ont-elles augmenté ?",
    ):
        r = ask(client, demo, q)
        text = " ".join(r["answer"]["interpretations"] + r["answer"]["checks"]).lower()
        listed = {s["account_code"] for s in r["answer"]["sources"] if s["account_code"]}
        in_obs = {i for o in r["answer"]["observations"] for i in o["fact_ids"]}
        cited_in_obs = {
            s["account_code"] for s in r["answer"]["sources"] if s["account_code"] and s["id"] in in_obs
        }
        if "comptes cités" in text or "comptes contributeurs" in text or "écritures cités" in text:
            assert cited_in_obs, "comptes cités mais absents des observations"
        assert cited_in_obs == listed
    d = build_deterministic(
        "result_change", [Fact(id="F1", label="x", value="1", unit="XOF", status="computed", source="s")]
    )
    assert "comptes cités" not in " ".join(d.interpretations)


def test_C_comparison_with_empty_period_is_not_presented_as_a_drop(client: TestClient, demo: str) -> None:
    """Defaut C : « -100 % » sur une periode sans mouvement."""
    r = ask(client, demo, "Compare les performances des deux derniers mois.")
    blob = json.dumps(r, ensure_ascii=False)
    assert "-100 %" not in " ".join(o["text"] for o in r["answer"]["observations"])
    assert "sans mouvement" in blob and "zéro confirmé" in blob


@pytest.mark.parametrize(
    "text",
    [
        "Les charges sont de trois cent mille XOF.",
        "Le résultat a doublé, passant de cent à deux cents.",
        "Environ deux millions de produits.",
    ],
)
def test_D_numbers_in_words_rejected(text: str) -> None:
    facts = [Fact(id="F1", label="Charges", value="300", unit="XOF", status="computed", source="s")]
    ans = LLMAnswer.model_validate({"observations": [{"text": text, "fact_ids": ["F1"]}]})
    with pytest.raises(RejectedAnswer):
        validate_answer(ans, facts)


def test_D_numbers_in_words_rejected_end_to_end(client: TestClient, demo: str) -> None:
    fake = FakeLLM(
        lambda s, u: json.dumps(
            {"observations": [{"text": "Les produits sont de mille XOF en janvier.", "fact_ids": ["F1"]}]}
        )
    )
    client.app.dependency_overrides[get_llm_client] = lambda: fake  # type: ignore[attr-defined]
    r = client.post(
        f"/api/organizations/{demo}/ai/ask",
        json={"question": "Quelles anomalies nécessitent une vérification ?"},
    ).json()
    assert r["mode"] == "deterministic" and r["fallback_reason"] == "numeric_validation_failed"


def test_E_mapping_is_flagged_as_simplified(client: TestClient, demo: str) -> None:
    """E : le mapping SYSCOHADA par prefixes n'est jamais presente comme exhaustif ou valide."""
    res = client.get(f"/api/organizations/{demo}/analysis").json()
    assert "simplifié" in res["mapping_disclaimer"] and "validé" in res["mapping_disclaimer"]
    inv = client.post(
        f"/api/organizations/{demo}/investigations",
        json={"aggregate": "revenue", "period_a": "2024-01", "period_b": "2024-02"},
    ).json()
    assert inv["mapping_disclaimer"] and any(
        m["text"] == inv["mapping_disclaimer"] for m in inv["missing_information"]
    )
