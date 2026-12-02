"""Lot 4 : l'analyste utilise l'enquete deterministe, garde un contexte minimal, mesure ses temps."""

import json

import pytest
from fastapi.testclient import TestClient

from app.ai import service as ai_service
from tests.conftest import FIXTURES, Importer
from tests.test_ai import FakeLLM, good_answer, use_llm
from tests.test_analysis_api import load
from tests.test_investigation import csv, exp, rev


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def ask(client: TestClient, org_id: str, q: str, **kw: object) -> dict:  # type: ignore[type-arg]
    r = client.post(f"/api/organizations/{org_id}/ai/ask", json={"question": q, "use_llm": False, **kw})
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


@pytest.fixture
def case(client: TestClient, org: str, imp: Importer) -> str:
    ai_service.clear_cache()
    load(
        imp,
        "journal",
        "j.csv",
        csv(
            rev("R1", "2024-01-05", "701000", 1000),
            rev("R2", "2024-02-05", "701000", 1500),
            exp("E1", "2024-01-06", "601000", 400),
            exp("E2", "2024-01-07", "622000", 100),
            exp("E3", "2024-02-06", "601000", 900),
            exp("E4", "2024-02-07", "622000", 100),
            exp("E5", "2024-02-08", "661000", 300),
        ),
    )
    return org


def test_expense_question_uses_investigation_instantly_without_llm(client: TestClient, case: str) -> None:
    fake = use_llm(client, good_answer)
    d = ask(client, case, "Pourquoi mes charges ont-elles augmenté ?")
    assert d["intent"] == "expense_increase" and d["mode"] == "deterministic" and fake.calls == []
    assert [t["name"] for t in d["tools_called"]] == ["investigate_variation"]
    srcs = d["answer"]["sources"]
    by_label = {(s["label"], s["period"]): s for s in srcs}
    assert by_label[("Charges", "2024-01")]["value"] in ("500", "500.0000")
    assert any(s["account_code"] == "601000" and s["label"].startswith("Contribution") for s in srcs)
    assert any(
        s["label"] == "Nombre d'écritures du compte 601000" and "lignes sources" in (s["note"] or "")
        for s in srcs
    )
    assert d["answer"]["hypotheses"] and d["answer"]["hypotheses"][0].startswith("Hypothèse non démontrée")
    assert any("Simplifié" in lim or "simplifié" in lim for lim in d["limits"])
    t = d["timings_ms"]
    assert set(t) == {"preparation", "llm", "validation", "total"} and t["llm"] == 0 and t["total"] < 2000
    assert d["context"] == {
        **d["context"],
        "aggregate": "expenses",
        "period_a": "2024-01",
        "period_b": "2024-02",
    }


def test_follow_up_reuses_context(client: TestClient, case: str) -> None:
    d1 = ask(client, case, "Pourquoi mes charges ont-elles augmenté entre 2024-01 et 2024-02 ?")
    conv = d1["conversation_id"]
    d2 = ask(client, case, "Et pour les produits ?", conversation_id=conv)
    assert d2["intent"] == "revenue_change" and d2["context"]["follow_up"] is True
    assert (d2["context"]["period_a"], d2["context"]["period_b"]) == ("2024-01", "2024-02")
    assert any(s["label"] == "Produits" and s["period"] == "2024-02" for s in d2["answer"]["sources"])
    # sans conversation : meme question = aucun contexte (pas de periode devinee a partir de rien)
    d3 = ask(client, case, "Et pour les produits ?")
    assert d3["context"]["follow_up"] is False and d3["intent"] != "revenue_change"


def test_account_detail_follow_up_returns_source_entries(client: TestClient, case: str) -> None:
    conv = ask(client, case, "Pourquoi mes charges ont-elles augmenté ?")["conversation_id"]
    d = ask(client, case, "Détaille le compte 661000", conversation_id=conv)
    assert d["intent"] == "account_detail" and d["context"]["follow_up"] is True
    ev = [s for s in d["answer"]["sources"] if s["label"] == "Nombre d'écritures du compte 661000"]
    assert ev and ev[0]["period"] == "2024-02" and "lignes sources" in ev[0]["note"]
    assert all(s["account_code"] == "661000" for s in d["answer"]["sources"] if s["account_code"])


def test_context_invalidated_when_data_changes(client: TestClient, case: str, imp: Importer) -> None:
    conv = ask(client, case, "Pourquoi mes charges ont-elles augmenté ?")["conversation_id"]
    load(imp, "journal", "j2.csv", csv(exp("Z1", "2024-03-05", "601000", 50)))  # nouvel import
    d = ask(client, case, "Et pour les produits ?", conversation_id=conv)
    assert d["context"]["invalidated"] is True and d["context"]["follow_up"] is False
    assert any("ont changé" in lim for lim in d["limits"])
    # une fois reconstruit sur les nouvelles donnees, le contexte vaut de nouveau
    d2 = ask(client, case, "Pourquoi mes charges ont-elles augmenté ?", conversation_id=conv)
    assert d2["context"]["invalidated"] is False and d2["context"]["period_b"] == "2024-03"


def test_absent_period_is_reported_not_invented(client: TestClient, case: str) -> None:
    d = ask(client, case, "Pourquoi mes charges ont-elles augmenté en 2024-09 ?")
    miss = [s for s in d["answer"]["sources"] if s["value"] is None] or [
        o for o in d["answer"]["observations"] if "absente" in o["text"]
    ]
    assert miss or any("absente" in c for c in d["answer"]["checks"] + d["limits"])
    assert not any(
        s["value"] and s["label"] == "Charges" and s["period"] == "2024-09" for s in d["answer"]["sources"]
    )


def test_empty_period_not_presented_as_drop_in_assistant(client: TestClient, org: str, imp: Importer) -> None:
    load(imp, "journal", "j.csv", (FIXTURES / "journal_demo.csv").read_bytes())
    d = ask(client, org, "Pourquoi mes produits ont-ils baissé ?")
    assert d["intent"] == "revenue_change"
    text = json.dumps(d, ensure_ascii=False)
    assert "-100" not in " ".join(o["text"] for o in d["answer"]["observations"])
    assert "sans mouvement" in text or "zéro confirmé" in text


def test_validated_llm_answer_is_cached_and_invalidated_by_data(
    client: TestClient, case: str, imp: Importer
) -> None:
    fake = use_llm(client, good_answer)
    q = "Pourquoi mes charges ont-elles augmenté ?"
    d1 = ask(client, case, q, use_llm=True)
    d2 = ask(client, case, q, use_llm=True)
    assert d1["mode"] == d2["mode"] == "llm" and d1["cache_hit"] is False and d2["cache_hit"] is True
    assert len(fake.calls) == 1 and d2["timings_ms"]["llm"] == 0
    load(imp, "journal", "j2.csv", csv(exp("Z1", "2024-03-05", "601000", 50)))
    d3 = ask(client, case, q, use_llm=True)
    assert d3["cache_hit"] is False and len(fake.calls) == 2  # donnees modifiees => aucune reponse perimee


def test_rejected_llm_answer_is_not_cached(client: TestClient, case: str) -> None:
    bad = FakeLLM(
        lambda s, u: json.dumps(
            {"observations": [{"text": "Les charges valent 424242 XOF.", "fact_ids": ["F1"]}]}
        )
    )
    client.app.dependency_overrides[ai_service_dep()] = lambda: bad  # type: ignore[attr-defined]
    q = "Pourquoi mes charges ont-elles augmenté ?"
    d1, d2 = ask(client, case, q, use_llm=True), ask(client, case, q, use_llm=True)
    assert d1["fallback_reason"] == d2["fallback_reason"] == "numeric_validation_failed"
    assert len(bad.calls) == 2 and not d2["cache_hit"]


def ai_service_dep():  # type: ignore[no-untyped-def]
    from app.api.ai import get_llm_client

    return get_llm_client


def test_second_llm_request_does_not_queue_behind_the_first(client: TestClient, case: str) -> None:
    fake = use_llm(client, good_answer)
    assert ai_service._LLM_LOCK.acquire(blocking=False)  # une redaction est "en cours"
    try:
        d = ask(client, case, "Pourquoi mes charges ont-elles augmenté ?", use_llm=True)
    finally:
        ai_service._LLM_LOCK.release()
    assert d["fallback_reason"] == "llm_busy" and d["mode"] == "deterministic" and fake.calls == []
    assert d["answer"]["observations"]  # reponse immediate quand meme


def test_database_is_not_locked_while_the_llm_is_running(client: TestClient, case: str) -> None:
    """Regression : une redaction IA longue ne doit pas bloquer les autres requetes (SQLite)."""
    seen: dict[str, int] = {}

    def slow_llm(system: str, user: str) -> str:
        # Pendant l'appel au LLM, une autre requete qui ECRIT (creation de conversation) doit aboutir.
        r = client.post(
            f"/api/organizations/{case}/ai/ask",
            json={"question": "Quelles anomalies nécessitent une vérification ?", "use_llm": False},
        )
        seen["status"] = r.status_code
        return good_answer(system, user)

    use_llm(client, slow_llm)
    d = ask(client, case, "Pourquoi mes charges ont-elles augmenté ?", use_llm=True)
    assert d["mode"] == "llm" and seen["status"] == 200


def test_llm_lock_is_released_after_any_failure(client: TestClient, case: str) -> None:
    """Regression : un echec pendant la redaction ne doit jamais laisser le verrou LLM pris."""

    def boom(_: str, __: str) -> str:
        raise RuntimeError("erreur inattendue")

    use_llm(client, boom)
    with pytest.raises(RuntimeError):
        ask(client, case, "Pourquoi mes charges ont-elles augmenté ?", use_llm=True)
    assert ai_service._LLM_LOCK.acquire(blocking=False), "verrou LLM reste pris apres une erreur"
    ai_service._LLM_LOCK.release()


def test_llm_server_timings_are_exposed_when_provided(client: TestClient, case: str) -> None:
    fake = use_llm(client, good_answer)
    fake.last_timings = {
        "prompt_n": 120.0,
        "prompt_ms": 24000.0,
        "predicted_n": 80.0,
        "predicted_ms": 50000.0,
    }  # type: ignore[attr-defined]
    d = ask(client, case, "Pourquoi mes charges ont-elles augmenté ?", use_llm=True)
    assert d["llm_server_timings"]["prompt_ms"] == 24000.0
    assert d["timings_ms"]["validation"] >= 0


def test_invented_claim_about_investigation_rejected(client: TestClient, case: str) -> None:
    def invent(_: str, user: str) -> str:
        return json.dumps(
            {
                "observations": [
                    {"text": "Le compte 601000 augmente les charges de 777777 XOF.", "fact_ids": ["F1"]}
                ]
            }
        )

    use_llm(client, invent)
    d = ask(client, case, "Pourquoi mes charges ont-elles augmenté ?", use_llm=True)
    assert d["mode"] == "deterministic" and d["fallback_reason"] == "numeric_validation_failed"


def test_state_is_minimal_and_persisted(client: TestClient, case: str) -> None:
    conv = ask(client, case, "Pourquoi mes charges ont-elles augmenté ?")["conversation_id"]
    st = client.get(f"/api/organizations/{case}/ai/conversations/{conv}").json()["state"]
    assert set(st) >= {
        "fingerprint",
        "aggregate",
        "period_a",
        "period_b",
        "accounts",
        "last_investigation",
        "open_questions",
    }
    assert st["accounts"][0] == "601000" and "économique" in " ".join(st["open_questions"])
