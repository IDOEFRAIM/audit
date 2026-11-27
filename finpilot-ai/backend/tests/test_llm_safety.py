"""Lot 4 (risques residuels) : le verrou LLM est TOUJOURS libere ; SQLite n'est jamais bloque pendant
une redaction IA lente."""

import json
from collections import OrderedDict

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.ai import service as ai_service
from app.ai.client import LLMBadResponse, LLMTimeout, LLMUnavailable
from tests.test_ai import FakeLLM, good_answer, use_llm
from tests.test_dossiers_versions import FEB, JAN, dossier, new_dossier, ok_import, run_status

Q = "Pourquoi mes charges ont-elles augmenté ?"


@pytest.fixture
def case(client: TestClient) -> str:
    ai_service.clear_cache()
    oid = new_dossier(client)
    ok_import(client, oid, "jan.csv", JAN)
    ok_import(client, oid, "feb.csv", FEB)
    return oid


def ask(client: TestClient, oid: str, **kw: object):  # type: ignore[no-untyped-def]
    return client.post(f"/api/organizations/{oid}/ai/ask", json={"question": Q, "use_llm": True, **kw})


def assert_lock_free() -> None:
    assert ai_service._LLM_LOCK.acquire(blocking=False), "le verrou LLM est reste pris"
    ai_service._LLM_LOCK.release()


# ---------- A : liberation du verrou dans tous les cas ----------

def test_lock_released_when_the_pre_llm_commit_fails(client: TestClient, case: str,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    """Situation exacte du risque : le commit echoue APRES l'acquisition du verrou."""
    use_llm(client, good_answer)
    real_commit = Session.commit
    calls = {"n": 0}

    def flaky(self: Session) -> None:
        calls["n"] += 1
        if calls["n"] == 1:           # premier commit de la requete = celui qui precede l'appel LLM
            raise OperationalError("COMMIT", {}, Exception("database is locked"))
        real_commit(self)

    monkeypatch.setattr(Session, "commit", flaky)
    with pytest.raises(OperationalError):
        ask(client, case)
    monkeypatch.undo()
    assert_lock_free()
    assert ask(client, case).json()["mode"] == "llm"          # et le service repart normalement


@pytest.mark.parametrize("exc", [LLMTimeout("t"), LLMUnavailable("u"), LLMBadResponse("b")])
def test_lock_released_when_the_provider_fails(client: TestClient, case: str, exc: Exception) -> None:
    def boom(_: str, __: str) -> str:
        raise exc

    use_llm(client, boom)
    d = ask(client, case).json()
    assert d["mode"] == "deterministic" and d["fallback_reason"].startswith("llm_")
    assert_lock_free()


def test_lock_released_when_validation_rejects_the_answer(client: TestClient, case: str) -> None:
    use_llm(client, lambda s, u: json.dumps({"observations": [
        {"text": "Les charges valent 987654 XOF.", "fact_ids": ["F1"]}]}))
    d = ask(client, case).json()
    assert d["fallback_reason"] == "numeric_validation_failed"
    assert_lock_free()


def test_lock_released_and_answer_kept_when_caching_fails(client: TestClient, case: str,
                                                           monkeypatch: pytest.MonkeyPatch) -> None:
    class BrokenCache(OrderedDict):  # type: ignore[type-arg]
        def __setitem__(self, k: object, v: object) -> None:
            raise RuntimeError("cache indisponible")

    use_llm(client, good_answer)
    monkeypatch.setattr(ai_service, "_CACHE", BrokenCache())
    d = ask(client, case).json()
    assert d["mode"] == "llm" and d["cache_hit"] is False        # un incident de cache n'invalide pas la reponse
    assert_lock_free()


class ClientCancelled(BaseException):
    """Simule une interruption brutale (annulation/arret) : BaseException, pas Exception."""


def test_lock_released_on_cancellation_style_interruption(client: TestClient, case: str) -> None:
    def interrupted(_: str, __: str) -> str:
        raise ClientCancelled

    use_llm(client, interrupted)
    with pytest.raises(ClientCancelled):
        ask(client, case)
    assert_lock_free()


# ---------- B : SQLite non bloque pendant une redaction lente ----------

def test_import_and_rename_succeed_while_the_llm_is_slow(client: TestClient, case: str) -> None:
    seen: dict[str, int] = {}

    def slow(system: str, user: str) -> str:
        # Pendant la « generation » : un import complet (ecritures) ET une modification du dossier.
        r1 = client.patch(f"/api/organizations/{case}", json={"name": "Renommé pendant la rédaction"})
        r2 = client.delete(f"/api/organizations/{case}/imports/{FEB_BATCH['id']}")
        seen.update(rename=r1.status_code, delete=r2.status_code)
        return good_answer(system, user)

    FEB_BATCH = {"id": next(i["id"] for i in dossier(client, case)["imports"] if i["original_name"] == "feb.csv")}
    use_llm(client, slow)
    d = ask(client, case).json()
    assert seen == {"rename": 200, "delete": 200}
    # La reponse est etiquetee avec la version sur laquelle ses FAITS ont ete calcules (V2), meme si une
    # V3 est apparue pendant la redaction ; elle est donc signalee comme obsolete (jamais presentee comme V3).
    assert d["mode"] == "llm" and d["data_version"]["number"] == 2
    cur = dossier(client, case)
    assert cur["current_version"]["number"] == 3 and cur["organization"]["name"] == "Renommé pendant la rédaction"
    assert run_status(client, case, d["run_id"])["status"] in ("obsolete", "partially_impacted")


def test_concurrent_llm_request_is_refused_fast_and_lock_survives(client: TestClient, case: str) -> None:
    use_llm(client, good_answer)
    assert ai_service._LLM_LOCK.acquire(blocking=False)
    try:
        d = ask(client, case).json()
    finally:
        ai_service._LLM_LOCK.release()
    assert d["fallback_reason"] == "llm_busy"
    assert_lock_free()


def test_fake_llm_has_no_hidden_state_between_tests() -> None:
    assert FakeLLM(lambda s, u: "").calls == []
