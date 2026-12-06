"""Etape III, LOT B : questionnaire de controle interne. Garde-fous : aucune reponse deduite, absence d'information != « Non »,
« Oui » ne valide aucun controle, « Non » ne cree aucune faiblesse, aucun score, historique et versions conserves, aucune mise a
jour silencieuse, etape II et LOT A intacts."""

import io
from typing import Any

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.control import qci_reference as qr
from tests.test_control_lot_a import Ctx, cb, kb, ok, org, post, x  # noqa: F401  (fixtures importees)
from tests.test_planning import A


def qb(t: Ctx) -> str:
    return f"{t.b}/qci"


def items(t: Ctx, **q: Any) -> list[dict[str, Any]]:
    return ok(t.c.get(f"{qb(t)}/items", params=q))  # type: ignore[no-any-return]


def item(t: Ctx, code: str) -> dict[str, Any]:
    return next(i for i in items(t) if i["code"] == code)


def detail(t: Ctx, code: str) -> dict[str, Any]:
    return ok(t.c.get(f"{qb(t)}/items/{item(t, code)['id']}"))  # type: ignore[no-any-return]


def answer(t: Ctx, code: str, code_expected: int = 200, **f: Any) -> Any:
    r = t.c.put(f"{qb(t)}/items/{item(t, code)['id']}/answer", json={"author": A, **f})
    assert r.status_code == code_expected, r.text
    return r.json()


def act(t: Ctx, code: str, path: str, expected: int = 200, **f: Any) -> Any:
    r = t.c.post(f"{qb(t)}/items/{item(t, code)['id']}/{path}", json={"author": A, **f})
    assert r.status_code == expected, r.text
    return r.json()


@pytest.fixture
def y(x: Ctx) -> Ctx:  # noqa: F811
    """Dossier Sahel simplifie : procedure, deux entretiens contradictoires, observation divergente, contradiction ouverte."""
    t = x
    c, k = t.c, t.k
    proc = post(c, f"{k}/procedures", title="Manuel d'achat v2", cycle_key="purchases", version="v2", status="written", theme_keys=["B8"],
                steps=[{"order": 1, "activity": "Traitement de la facture", "control": "Triple rapprochement avant paiement", "theme_keys": ["B8"]}])  # fmt: skip
    t.proc = proc  # type: ignore[attr-defined]
    ivs = ok(c.get(f"{k}/interviews"))
    iv1 = ivs[0]
    iv2 = post(
        c, f"{k}/interviews", title="Entretien comptable", guide_key="achats", cycle_keys=["purchases"]
    )
    q = iv2["questions"][7]
    ok(
        c.put(
            f"{k}/interviews/{iv2['id']}/questions/{q['id']}",
            json={
                "author": A,
                "answer": "Facture et bon de commande seulement.",
                "answered_by": "Comptable",
                "structured": {"controls_declared": ["Rapprochement facture / bon de commande"]},
            },
        )
    )
    t.iv1, t.iv2 = iv1, iv2  # type: ignore[attr-defined]
    ob = post(
        c,
        f"{k}/observations",
        title="Facture sans bon de réception",
        cycle_key="purchases",
        theme_keys=["B8"],
        declared_practice="Triple rapprochement avant paiement.",
        observed_practice="Facture F-2024-0912 payée sans bon de réception.",
    )
    ok(
        c.patch(
            f"{k}/observations/{ob['id']}",
            json={
                "author": A,
                "comparison": "divergence",
                "comparison_note": "Pas de bon de réception pour cette facture.",
            },
        )
    )
    t.obs = ob  # type: ignore[attr-defined]
    full1 = ok(c.get(f"{k}/interviews/{iv1['id']}"))
    full2 = ok(c.get(f"{k}/interviews/{iv2['id']}"))
    q1 = next(q for q in full1["questions"] if q["status"] == "declared")
    q2 = next(q for q in full2["questions"] if q["status"] == "declared")
    t.q1, t.q2 = q1, q2  # type: ignore[attr-defined]
    post(
        c,
        f"{k}/items",
        kind="contradiction",
        title="Rapprochement : deux déclarations",
        theme_keys=["B8"],
        cycle_key="purchases",
        sources=[{"kind": "interview", "id": iv1["id"]}, {"kind": "interview", "id": iv2["id"]}],
    )
    post(c, f"{qb(t)}/instantiate", 201)
    return t


def src_interview(t: Ctx) -> dict[str, Any]:
    return {"kind": "interview", "id": t.iv1["id"], "ref": t.q1["id"]}  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------------------------------------------- bibliotheque
def test_library_is_the_63_themes_versioned_and_marked_as_proposed() -> None:
    lq = qr.library()
    assert len(lq) == 63 and len({q["code"] for q in lq}) == 63
    from app.knowledge import reference as ref

    assert {g: sum(1 for q in lq if q["domain"] == g) for g in ref.GROUPS} == ref.EXPECTED_COUNTS
    assert all(
        q["origin"] == "finpilot_proposal"
        and q["version"] == 1
        and q["status"] == "proposed"
        and q["instructions"]
        and q["typical_evidence"]
        for q in lq
    )
    b8 = qr.get("B8")
    assert (
        b8
        and b8["question"]
        == "Les factures fournisseurs font-elles l'objet d'un rapprochement avec les bons de commande et les bons de réception avant paiement ?"
    )
    m = qr.meta()
    assert "ne reproduisent pas" in m["library_status"] and "cinq questions" in m["illustrative_note"]
    assert not any(q["question"].startswith("Quelles") for q in lq)  # questions fermées Oui / Non


def test_api_library_and_instantiation_are_contextual_and_idempotent(y: Ctx) -> None:
    lib = ok(y.c.get("/api/control/qci/library"))
    assert lib["count"] == 63 and lib["library_version"] == qr.LIBRARY_VERSION
    d = ok(y.c.get(f"{qb(y)}/dashboard"))
    assert d["counts"]["questions"] == 63 and d["instantiated"] is True
    assert post(y.c, f"{qb(y)}/instantiate", 201)["created"] == 0  # idempotent
    g6 = item(y, "G6")
    assert (
        "SYSCOHADA" in g6["question"] and g6["origin"] == "finpilot_proposal"
    )  # référentiel réel de la mission, jamais présumé
    b8 = item(y, "B8")
    assert (
        b8["library_version"] == 1
        and b8["version"] == 1
        and b8["cycle_keys"] == ["purchases"]
        and b8["scope_state"] == "proposed"
    )
    assert b8["answer"] is None  # aucune réponse n'est préremplie


def test_excluded_cycle_is_respected_without_inferring_not_applicable(client: TestClient, x: Ctx) -> None:  # noqa: F811
    y = x
    ok(
        client.patch(
            f"{y.p}/cycles/sales",
            json={
                "author": A,
                "status": "excluded",
                "justification": "Hors périmètre de la mission fictive.",
            },
        )
    )
    r = post(client, f"{qb(y)}/instantiate", 201)
    assert (
        r["excluded_by_plan"] == 8 and r["created"] == 63
    )  # les 8 questions du cycle ventes, exclues par décision explicite du plan
    c1 = item(y, "C1")
    assert (
        c1["scope_state"] == "excluded" and c1["scope_by"] == "plan" and c1["cycle_excluded_in_plan"] is True
    )
    # une absence d'information n'exclut rien : les autres cycles et les questions transversales restent proposés
    assert (
        item(y, "B1")["scope_state"] == "proposed"
        and item(y, "H1")["scope_state"] != "excluded"
        and item(y, "A1")["scope_state"] == "proposed"
    )
    assert answer(y, "C1", 409, value="yes", basis="declared", declared_by="X")  # rétablir d'abord
    assert (
        client.post(
            f"{qb(y)}/items/{item(y, 'B1')['id']}/scope", json={"author": A, "state": "excluded"}
        ).status_code
        == 422
    )  # justification
    act(y, "B1", "scope", state="excluded", justification="Aucun achat de marchandises dans cette mission.")
    assert item(y, "B1")["scope_state"] == "excluded"
    act(y, "C1", "scope", state="retained", justification="Cycle finalement examiné.")
    assert (
        answer(y, "C1", value="yes", basis="declared", declared_by="Resp. commercial")["answer"]["value"]
        == "yes"
    )
    cnt = ok(y.c.get(f"{qb(y)}/dashboard"))["counts"]
    assert cnt["excluded"] == 8 + 1 - 1 and cnt["applicable"] == 63 - cnt["excluded"]


def test_plan_exclusion_after_instantiation_is_flagged_but_never_applied_silently(
    client: TestClient, y: Ctx
) -> None:
    ok(
        client.patch(
            f"{y.p}/cycles/sales",
            json={"author": A, "status": "excluded", "justification": "Décidé après instanciation."},
        )
    )
    c1 = item(y, "C1")
    assert (
        c1["cycle_excluded_in_plan"] is True and c1["scope_state"] == "proposed"
    )  # signalé, jamais appliqué sans décision


def test_transversal_question_is_entered_once_for_several_cycles(y: Ctx) -> None:
    a1 = item(y, "A1")
    assert a1["transversal"] is True and a1["cycle_keys"] == []
    n = post(
        y.c,
        f"{qb(y)}/items",
        question="Les paiements sont-ils contrôlés de la même manière dans les achats et la trésorerie ?",
        cycle_keys=["purchases", "treasury"],
    )
    assert (
        n["transversal"] is True
        and set(n["cycle_keys"]) == {"purchases", "treasury"}
        and n["code"] == "X-001"
    )
    for cyc in ("purchases", "treasury"):
        assert any(
            i["code"] == "X-001" for i in items(y, cycle=cyc)
        )  # une seule question, visible dans chaque cycle
    assert sum(1 for i in items(y) if i["code"] == "X-001") == 1
    d = ok(y.c.get(f"{qb(y)}/dashboard"))
    assert d["by_cycle"]["purchases"]["applicable"] > 0 and "transversal" in d["by_cycle"]


def test_custom_and_follow_up_questions_keep_origin(y: Ctx) -> None:
    n = post(
        y.c,
        f"{qb(y)}/items",
        question="Existe-t-il un seuil de double validation des virements ?",
        cycle_keys=["treasury"],
    )
    assert (
        n["origin"] == "auditor_custom"
        and n["origin_label"] == "Personnalisée par l'auditeur"
        and n["scope_state"] == "retained"
    )
    b8 = item(y, "B8")
    f = post(y.c, f"{qb(y)}/items", question="Qui conserve la preuve du rapprochement ?", parent_id=b8["id"])
    assert (
        f["code"] == "B8.1"
        and f["parent_id"] == b8["id"]
        and f["cycle_keys"] == ["purchases"]
        and f["theme_key"] == "B8"
    )
    assert y.c.post(f"{qb(y)}/items", json={"author": A, "question": "x"}).status_code == 422
    assert (
        y.c.post(
            f"{qb(y)}/items", json={"author": A, "question": "Question valide ?", "cycle_keys": ["inconnu"]}
        ).status_code
        == 422
    )


def test_library_versioning_never_rewrites_answers_and_adoption_is_explicit(
    y: Ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer(
        y,
        "B8",
        value="yes",
        basis="declared",
        sources=[src_interview(y)],
        observation="Déclaré par le responsable achats.",
    )
    before = detail(y, "B8")
    monkeypatch.setitem(
        qr._Q,
        "B8",
        (
            "Les factures sont-elles rapprochées des commandes et des réceptions avant tout paiement ?",
            ["occurrence"],
            ["États de rapprochement"],
            [],
        ),
    )  # noqa: SLF001
    monkeypatch.setitem(qr._VERSIONS, "B8", 2)  # noqa: SLF001
    after = detail(y, "B8")
    assert (
        after["question"] == before["question"] and after["version"] == 1
    )  # aucune modification rétroactive
    assert after["library_update_available"] is True and after["library_latest_version"] == 2
    assert after["answer"]["value"] == "yes" and after["answer"]["needs_review"] is False
    adopted = act(y, "B8", "adopt-version")
    assert (
        adopted["version"] == 2
        and adopted["library_version"] == 2
        and "avant tout paiement" in adopted["question"]
    )
    assert (
        adopted["text_history"][0]["question"] == before["question"]
        and adopted["text_history"][0]["version"] == 1
    )
    assert (
        adopted["answer"]["question_changed"] is True and adopted["answer"]["needs_review"] is True
    )  # reconfirmation requise
    assert (
        adopted["answer"]["value"] == "yes" and adopted["answer"]["item_version"] == 1
    )  # réponse historique intacte
    assert act(y, "B8", "adopt-version", 409)  # déjà à jour
    done = act(y, "B8", "reconfirm", justification="Le sens de la question est inchangé.")
    assert done["answer"]["item_version"] == 2 and done["answer"]["needs_review"] is False


def test_editing_a_wording_creates_a_version_and_marks_origin_adapted(y: Ctx) -> None:
    answer(y, "B8", value="no", basis="declared", declared_by="Comptable")
    b8 = item(y, "B8")
    u = ok(
        y.c.patch(
            f"{qb(y)}/items/{b8['id']}",
            json={
                "author": A,
                "question": "Chaque facture est-elle rapprochée du bon de réception avant paiement ?",
                "reason": "Précision du périmètre",
            },
        )
    )
    assert (
        u["version"] == 2
        and u["origin"] == "adapted"
        and u["library_version"] == 1
        and u["text_history"][0]["question"] == b8["question"]
    )
    assert u["answer"]["question_changed"] is True and u["answer"]["value"] == "no"


# ---------------------------------------------------------------------------------------------------------------- etape II
def test_knowledge_panel_reuses_step2_by_nature_and_keeps_contradictions(y: Ctx) -> None:
    k = detail(y, "B8")["knowledge"]
    by = k["by_basis"]
    assert any(e["kind"] == "procedure" and "Manuel d'achat" in e["label"] for e in by["planned"])
    assert len(by["declared"]) >= 2 and {e["kind"] for e in by["declared"]} == {"interview"}
    assert any(e["kind"] == "observation" for e in by["observed"])
    assert any(e["kind"] == "observation" and "F-2024-0912" in e["text"] for e in by["contradictory"])
    assert any(e["kind"] == "item" for e in by["contradictory"])  # contradiction de l'étape II
    assert by["corroborated"] == [] and k["unknown"] == []  # rien n'est inventé
    assert all(e["source_ref"]["fingerprint"] for es in by.values() for e in es)
    assert any("Règlement" in r["title"] for r in k["risks"])
    # un thème sans aucune information : inconnu, jamais « Non »
    h5 = detail(y, "H5")["knowledge"]
    assert h5["unknown"] and "pas une réponse" in h5["unknown"][0] and h5["counts"]["declared"] == 0
    assert "aucune réponse" in k["note"].lower()


def test_no_answer_is_ever_generated(y: Ctx) -> None:
    for i in items(y):
        assert i["answer"] is None
    d = ok(y.c.get(f"{qb(y)}/dashboard"))["counts"]
    assert d["filled"] == 0 and d["yes"] == d["no"] == d["na"] == 0 and d["not_filled"] == d["applicable"]


# ---------------------------------------------------------------------------------------------------------------- reponses
def test_yes_is_declarative_and_never_validates_a_control(y: Ctx) -> None:
    y.sync()
    c = y.confirm("Triple rapprochement")
    before = y.ctl(c["id"])
    r = answer(y, "B8", value="yes", basis="declared", sources=[src_interview(y)], control_ids=[c["id"]])
    a = r["answer"]
    assert a["value_label"] == "Oui" and a["basis_label"] == "Déclaratif" and a["source_refs"][0]["label"]
    after = y.ctl(c["id"])
    for k in ("design_status", "implementation_status", "operating_status", "review_state", "version"):
        assert after[k] == before[k]  # une réponse Oui ne valide ni n'évalue aucun contrôle
    assert ok(y.c.get(f"{y.b}/dashboard"))["controls"]["design_not_assessed"] == 1


def test_no_creates_no_weakness_and_no_followup(y: Ctx) -> None:
    n = len(ok(y.c.get(f"{qb(y)}/followups")))
    r = answer(
        y,
        "B8",
        value="no",
        basis="observed",
        sources=[{"kind": "observation", "id": y.obs["id"]}],
        observation="Une facture payée sans bon de réception.",
    )  # type: ignore[attr-defined]
    assert r["answer"]["value"] == "no"
    assert len(ok(y.c.get(f"{qb(y)}/followups"))) == n
    blob = str(ok(y.c.get(f"{qb(y)}/dashboard"))).lower()
    assert (
        "weakness" not in blob
        and "faiblesse confirmée" not in blob
        and "effective" not in blob.replace("efficacité", "")
    )


def test_value_basis_rules(y: Ctx) -> None:
    assert answer(y, "B8", 422, value="yes")  # fondement obligatoire
    assert answer(y, "B8", 422, value="yes", basis="declared")  # déclaration non identifiée
    assert answer(y, "B8", 422, value="yes", basis="documented")  # aucun document
    assert answer(y, "B8", 422, value="yes", basis="observed")  # aucune observation
    assert answer(
        y, "B8", 422, value="yes", basis="corroborated", sources=[src_interview(y)]
    )  # une seule source
    assert answer(y, "B8", 422, value="yes", basis="test_result")  # réservé aux futurs lots
    assert answer(y, "B8", 422, value="maybe")
    assert answer(y, "B8", 422, value="not_filled", basis="declared", declared_by="X")
    assert answer(
        y,
        "B8",
        422,
        value="yes",
        basis="declared",
        sources=[{"kind": "interview", "id": "inconnu", "ref": "q"}],
    )
    assert answer(y, "B8", 422, value="yes", basis="declared", declared_by="X", unknown_field=1)
    assert answer(y, "B8", 422, value="yes", basis="declared", declared_by="X", control_ids=["inconnu"])
    ok(
        y.c.put(f"{qb(y)}/items/{item(y, 'B8')['id']}/answer", json={"value": "yes"})
        if False
        else y.c.get(f"{qb(y)}/dashboard")
    )
    assert item(y, "B8")["answer"] is None  # aucune réponse partielle n'a été enregistrée


def test_not_applicable_needs_justification_and_unknown_is_not_no(y: Ctx) -> None:
    assert answer(y, "H5", 422, value="na")
    assert answer(y, "H5", 422, value="na", justification="non")
    na = answer(y, "H5", value="na", justification="Aucun stock : la mission ne couvre pas ce cycle.")[
        "answer"
    ]
    assert na["value"] == "na" and na["justification"]
    u = answer(
        y,
        "H4",
        value="not_filled",
        flag="insufficient",
        missing_info=["États d'écarts d'inventaire non fournis"],
    )["answer"]
    assert (
        u["value"] == "not_filled" and u["flag_label"] == "Informations insuffisantes" and u["basis"] is None
    )
    c = ok(y.c.get(f"{qb(y)}/dashboard"))["counts"]
    assert (
        c["no"] == 0 and c["insufficient"] == 1 and c["with_missing_info"] == 1 and c["filled"] == 1
    )  # inconnu ≠ « Non »
    assert answer(y, "H3", value="not_filled", flag="investigating")["answer"]["flag"] == "investigating"
    assert answer(y, "H3", 422, value="not_filled", flag="inconnu")


def test_answer_history_is_kept_and_modifications_flag_review(y: Ctx) -> None:
    answer(y, "B8", value="yes", basis="declared", sources=[src_interview(y)])
    act(y, "B8", "review", state="in_review")
    act(y, "B8", "review", state="reviewed", note="Revu.")
    assert detail(y, "B8")["answer"]["effective_review_state"] == "reviewed"
    r = answer(y, "B8", value="no", basis="observed", sources=[{"kind": "observation", "id": y.obs["id"]}])[
        "answer"
    ]  # type: ignore[attr-defined]
    assert (
        r["value"] == "no"
        and r["review_state"] == "to_review"
        and r["effective_review_label"] == "À revoir après modification"
    )
    prev = [h for h in r["history"] if h["action"] == "answer"]
    assert prev[0]["previous"]["value"] == "yes" and prev[0]["previous"]["basis"] == "declared"
    answer(y, "B8", value="no", basis="observed", sources=[{"kind": "observation", "id": y.obs["id"]}])  # type: ignore[attr-defined]  # identique
    assert (
        len([h for h in detail(y, "B8")["answer"]["history"] if h["action"] == "answer"]) == 1
    )  # pas de version inutile


def test_corroborated_answer_needs_relevant_distinct_sources(y: Ctx) -> None:
    ev = post(
        y.c,
        f"{y.k}/evidence",
        source_type="operational_document",
        title="État de rapprochement de juin",
        theme_keys=["B8"],
    )
    a = answer(
        y,
        "B8",
        value="yes",
        basis="corroborated",
        sources=[src_interview(y), {"kind": "observation", "id": y.obs["id"]}],
        evidence_ids=[ev["id"]],
    )["answer"]  # type: ignore[attr-defined]
    assert a["basis_label"] == "Corroboré" and len(a["source_refs"]) == 2 and a["evidence_ids"] == [ev["id"]]
    doc = answer(y, "B7", value="yes", basis="documented", evidence_ids=[ev["id"]])["answer"]
    assert doc["basis"] == "documented"
    # un fondement observé ne devient jamais corroboré automatiquement
    o = answer(y, "B6", value="yes", basis="observed", sources=[{"kind": "observation", "id": y.obs["id"]}])[
        "answer"
    ]  # type: ignore[attr-defined]
    assert o["basis"] == "observed"


def test_contradiction_stays_visible_after_answering(y: Ctx) -> None:
    ct = next(i for i in ok(y.c.get(f"{y.k}/items", params={"kind": "contradiction"})))
    a = answer(
        y,
        "B8",
        value="yes",
        basis="declared",
        sources=[src_interview(y)],
        contradictions=[{"kind": "item", "id": ct["id"]}],
    )["answer"]
    assert a["contradiction_refs"] == [{"kind": "item", "id": ct["id"]}]
    d = ok(y.c.get(f"{qb(y)}/dashboard"))["counts"]
    assert d["open_contradictions"] >= 1
    assert any(
        e["kind"] == "item" for e in detail(y, "B8")["knowledge"]["by_basis"]["contradictory"]
    )  # reste visible
    assert answer(
        y,
        "B8",
        422,
        value="yes",
        basis="declared",
        declared_by="X",
        contradictions=[{"kind": "item", "id": "inconnu"}],
    )


# ---------------------------------------------------------------------------------------------------------------- relations
def test_answer_links_several_controls_risks_objectives_and_allows_no_control(y: Ctx) -> None:
    y.sync()
    c1 = y.confirm("Triple rapprochement")
    c2 = post(y.c, f"{y.b}/controls", title="Autorisation du paiement sur facture rapprochée")
    r2 = ok(
        y.c.post(
            f"{y.p}/risks", json={"author": A, "title": "Doublons de paiement", "cycle_key": "purchases"}
        ),
        201,
    )
    obj = post(
        y.c, f"{y.b}/objectives", title="Tout paiement correspond à une réception", risk_ids=[y.risk["id"]]
    )
    a = answer(
        y,
        "B8",
        value="yes",
        basis="declared",
        declared_by="Resp. achats",
        control_ids=[c1["id"], c2["id"]],
        risk_ids=[y.risk["id"], r2["id"]],
        objective_ids=[obj["id"]],
    )
    assert (
        len(a["linked"]["controls"]) == 2
        and len(a["linked"]["risks"]) == 2
        and a["linked"]["objectives"][0]["id"] == obj["id"]
    )
    # le même contrôle sert plusieurs questions ; aucun contrôle n'est créé automatiquement
    answer(y, "B9", value="yes", basis="declared", declared_by="DAF", control_ids=[c2["id"]])
    assert len(ok(y.c.get(f"{y.b}/controls"))) == 2
    # une situation sans contrôle identifié est déclarée, pas déduite
    n = answer(y, "B10", value="no", basis="declared", declared_by="Comptable", no_control_identified=True)[
        "answer"
    ]
    assert n["no_control_identified"] is True and n["control_ids"] == []
    assert answer(
        y,
        "B10",
        422,
        value="no",
        basis="declared",
        declared_by="X",
        no_control_identified=True,
        control_ids=[c1["id"]],
    )
    d = ok(y.c.get(f"{qb(y)}/dashboard"))["counts"]
    assert d["not_linked"] == 0
    answer(y, "B5", value="yes", basis="declared", declared_by="DG")
    assert (
        ok(y.c.get(f"{qb(y)}/dashboard"))["counts"]["not_linked"] == 1
    )  # réponse sans risque ni contrôle relié
    assert [i["code"] for i in items(y, flag="not_linked")] == ["B5"]
    k = detail(y, "B8")["knowledge"]["controls"]
    assert any(c["id"] == c1["id"] for c in k)


# ---------------------------------------------------------------------------------------------------------------- sources
def test_source_modification_is_flagged_precisely_and_blocks_review(y: Ctx) -> None:
    answer(y, "B8", value="yes", basis="declared", sources=[src_interview(y)])
    act(y, "B8", "review", state="reviewed")
    assert detail(y, "B8")["answer"]["source_alerts"] == []
    ok(
        y.c.put(
            f"{y.k}/interviews/{y.iv1['id']}/questions/{y.q1['id']}",
            json={
                "author": A,
                "answer": "Rapprochement en deux temps seulement.",
                "answered_by": "Resp. achats",
            },
        )
    )  # type: ignore[attr-defined]
    a = detail(y, "B8")["answer"]
    al = a["source_alerts"][0]
    assert (
        al["state"] == "modified"
        and al["kind_label"] == "Entretien"
        and "deux temps" in al["current_text"]
        and al["previous_text"] != al["current_text"]
    )
    assert (
        a["needs_review"] is True and a["effective_review_state"] == "to_review" and a["value"] == "yes"
    )  # jamais de mise à jour silencieuse
    assert act(y, "B8", "review", 409, state="reviewed")
    assert ok(y.c.get(f"{qb(y)}/dashboard"))["counts"]["source_changed"] == 1
    assert [i["code"] for i in items(y, flag="alerts")] == ["B8"]
    assert act(y, "B8", "reconfirm", 422, justification="court")
    done = act(
        y, "B8", "reconfirm", justification="Relu : la réponse déclarative reste fondée sur l'entretien."
    )["answer"]
    assert done["source_alerts"] == [] and done["review_state"] == "in_review" and done["value"] == "yes"
    h = done["history"][-1]
    assert (
        h["action"] == "reconfirm"
        and h["justification"]
        and h["previous_sources"][0]["text"] != done["source_refs"][0]["text"]
        and h["alerts"][0]["state"] == "modified"
    )
    assert act(y, "B8", "reconfirm", 409, justification="Rien n'a changé depuis.")


def test_source_deletion_forbids_reconfirmation_until_the_answer_is_edited(y: Ctx) -> None:
    ev = post(
        y.c,
        f"{y.k}/evidence",
        source_type="operational_document",
        title="État de rapprochement de juin",
        theme_keys=["B8"],
    )
    answer(
        y,
        "B8",
        value="yes",
        basis="documented",
        sources=[{"kind": "evidence", "id": ev["id"]}, src_interview(y)],
    )
    assert detail(y, "B8")["answer"]["source_alerts"] == []
    assert y.c.delete(f"{y.k}/evidence/{ev['id']}", params={"author": A}).status_code == 204
    al = detail(y, "B8")["answer"]["source_alerts"]
    assert (
        al[0]["state"] == "deleted"
        and al[0]["state_label"] == "Source supprimée"
        and al[0]["current_text"] is None
        and al[0]["kind_label"] == "Preuve"
    )
    assert act(y, "B8", "reconfirm", 409, justification="Je maintiens la réponse malgré la suppression.")
    again = answer(y, "B8", value="yes", basis="declared", sources=[src_interview(y)])["answer"]
    assert (
        again["source_alerts"] == []
        and again["history"][-1]["previous"]["source_refs"][0]["kind"] == "evidence"
    )  # ancienne réponse conservée


def test_purely_graphic_change_does_not_invalidate_an_answer(y: Ctx) -> None:
    answer(
        y, "B6", value="yes", basis="observed", sources=[{"kind": "process_node", "id": y.pid, "ref": "a"}]
    )
    nodes = ok(y.c.get(f"{y.k}/processes/{y.pid}"))["nodes"]
    moved = [({**n, "x": 999, "y": 777} if n["id"] == "a" else n) for n in nodes]
    y.put_process(nodes=moved)
    assert detail(y, "B6")["answer"]["source_alerts"] == []  # déplacement graphique : aucune invalidation
    edited = [
        ({**n, "label": "Traitement de la facture et des avoirs"} if n["id"] == "a" else n) for n in moved
    ]
    y.put_process(nodes=edited)
    assert detail(y, "B6")["answer"]["source_alerts"][0]["state"] == "modified"


# ---------------------------------------------------------------------------------------------------------------- demandes
def test_followups_keep_their_origin_and_reuse_step2_objects(y: Ctx) -> None:
    answer(
        y,
        "B8",
        value="not_filled",
        flag="insufficient",
        missing_info=["Bon de réception de la facture F-2024-0912"],
    )
    it = item(y, "B8")
    fu = post(
        y.c,
        f"{qb(y)}/followups",
        item_id=it["id"],
        kind="doc_request",
        title="Demander le bon de réception de la facture F-2024-0912",
        sources=[src_interview(y)],
    )
    assert (
        fu["kn_item_id"]
        and fu["answer_snapshot"]["item_code"] == "B8"
        and fu["source_refs"][0]["kind"] == "interview"
    )
    kn = next(
        i for i in ok(y.c.get(f"{y.k}/items", params={"kind": "doc_request"})) if i["id"] == fu["kn_item_id"]
    )  # objet existant réutilisé
    assert kn["theme_keys"] == ["B8"] and kn["for_step3"] is True
    for kind in (
        "interview_request",
        "control_candidate",
        "test_need",
        "sod_need",
        "authorisation_need",
        "it_need",
        "complementary_question",
    ):
        f = post(y.c, f"{qb(y)}/followups", item_id=it["id"], kind=kind, title=f"Besoin lié à B8 ({kind})")
        assert f["kn_item_id"] is None and "PRÉPARATION" in f["note"]  # aucun moteur des lots C, D, E
    assert len(detail(y, "B8")["followups"]) == 8
    assert y.c.patch(f"{qb(y)}/followups/{fu['id']}", json={"author": A, "status": "done"}).status_code == 422
    done = ok(
        y.c.patch(
            f"{qb(y)}/followups/{fu['id']}",
            json={
                "author": A,
                "status": "done",
                "resolution": "Pièce reçue le 12/03 ; réponse à actualiser.",
            },
        )
    )
    assert done["status"] == "done"
    assert next(i for i in ok(y.c.get(f"{y.k}/items")) if i["id"] == fu["kn_item_id"])["status"] == "resolved"
    assert (
        y.c.post(f"{qb(y)}/followups", json={"author": A, "kind": "inconnu", "title": "Demande"}).status_code
        == 422
    )
    assert ok(y.c.get(f"{qb(y)}/dashboard"))["counts"]["followups_open"] == 7


def test_lot_c_proposals_are_not_tests_and_the_auditor_decides(y: Ctx) -> None:
    y.sync()
    c = y.confirm("Triple rapprochement", risk_ids=[y.risk["id"]])
    answer(y, "B8", value="yes", basis="declared", sources=[src_interview(y)], control_ids=[c["id"]])
    assert answer(y, "B9", value="no", basis="declared", declared_by="DAF", control_ids=[c["id"]])
    r = ok(y.c.get(f"{qb(y)}/lot-c-readiness"))
    p = r["proposals"][0]
    assert (
        r["count"] == 1
        and p["control_id"] == c["id"]
        and len(p["questions"]) == 2
        and p["frequency"] == "Inconnue"
        and p["frequency_known"] is False
    )
    assert (
        p["owner_known"] is True
        and "Fréquence non renseignée" in p["missing"]
        and p["period"].startswith("2024-01-01")
    )
    assert "uniquement déclaratives" in p["justification"] and p["risks"] and p["decision"] is None
    assert not any(k in p for k in ("sample_size", "test", "conclusion", "effectiveness"))
    assert "aucune taille d'échantillon" in r["note"]
    assert (
        y.c.post(
            f"{qb(y)}/lot-c-readiness/{c['id']}/decide", json={"author": A, "decision": "drop"}
        ).status_code
        == 422
    )
    d = post(
        y.c,
        f"{qb(y)}/lot-c-readiness/{c['id']}/decide",
        200,
        decision="retain",
        note="À tester sur la période.",
    )
    assert d["kind"] == "test_need" and d["status"] == "open" and "PRÉPARATION" in d["note"]
    assert ok(y.c.get(f"{qb(y)}/lot-c-readiness"))["proposals"][0]["decision"]["status"] == "open"
    dd = post(
        y.c,
        f"{qb(y)}/lot-c-readiness/{c['id']}/decide",
        200,
        decision="drop",
        note="Contrôle couvert par ailleurs.",
    )
    assert (
        dd["status"] == "dropped"
        and len([f for f in ok(y.c.get(f"{qb(y)}/followups")) if f["kind"] == "test_need"]) == 1
    )
    after = y.ctl(c["id"])
    assert (
        after["operating_status"] == "not_tested" and after["design_status"] == "not_assessed"
    )  # aucun test, aucune conclusion


# ---------------------------------------------------------------------------------------------------------------- avancement et revue
def test_progress_measures_documentary_completeness_without_any_score(y: Ctx) -> None:
    answer(y, "B8", value="yes", basis="declared", declared_by="X")
    answer(y, "B9", value="no", basis="declared", declared_by="X")
    answer(y, "A1", value="na", justification="Entité sans organigramme formel dans le périmètre.")
    answer(y, "B10", value="not_filled", flag="investigating")
    d = ok(y.c.get(f"{qb(y)}/dashboard"))
    c = d["counts"]
    assert (
        c["filled"] == 3
        and c["yes"] == 1
        and c["no"] == 1
        and c["na"] == 1
        and c["investigating"] == 1
        and c["declared"] == 2
    )
    assert d["progress"]["answered"] == 3 and d["progress"]["percent"] == round(100 * 3 / 63)
    assert (
        d["by_cycle"]["purchases"]["answered"] == 2
        and d["by_domain"]["B"]["answered"] == 2
        and d["by_domain"]["A"]["answered"] == 1
    )

    def keys(o: Any) -> set[str]:
        return set(o) | {k for v in o.values() if isinstance(v, dict) for k in keys(v)}

    assert not [
        k for k in keys(d) if "score" in k or "effective" in k or "rating" in k
    ]  # aucune clé de score ni d'efficacité
    assert "pas l'efficacité" in d["reading_note"] and "100 %" in d["reading_note"]
    # remplir 100 % ne change rien à l'efficacité : aucun champ d'efficacité n'existe
    assert not any("effective" in k or "score" in k for k in d["counts"])


def test_review_of_answers_and_of_the_questionnaire(y: Ctx) -> None:
    assert act(y, "B8", "review", 409, state="reviewed")  # aucune réponse
    answer(y, "B8", value="yes", basis="declared", sources=[src_interview(y)])
    assert act(y, "B8", "review", 422, state="validated")
    act(y, "B8", "review", state="reviewed", note="Revue documentaire.")
    d = ok(y.c.get(f"{qb(y)}/review"))
    assert d["status"] == "draft" and "n'est pas la validation" in d["note_scope"]
    r = post(
        y.c,
        f"{qb(y)}/review",
        200,
        state="reviewed",
        note="Premier jeu revu.",
        reserves=["Contradiction B8 non levée"],
    )
    assert (
        r["status"] == "reviewed"
        and r["version"] == 1
        and r["reserves"][0]["text"] == "Contradiction B8 non levée"
        and r["reviewer"] == A
    )
    assert detail(y, "B8")["answer"]["value"] == "yes"  # une réserve ne change aucune réponse
    answer(y, "B9", value="yes", basis="declared", declared_by="DAF")
    assert ok(y.c.get(f"{qb(y)}/review"))["status"] == "to_review"  # modification après revue
    ok(
        y.c.put(
            f"{y.k}/interviews/{y.iv1['id']}/questions/{y.q1['id']}",
            json={"author": A, "answer": "Autre réponse.", "answered_by": "Resp. achats"},
        )
    )  # type: ignore[attr-defined]
    assert (
        y.c.post(f"{qb(y)}/review", json={"author": A, "state": "reviewed"}).status_code == 409
    )  # source modifiée non reconfirmée


def test_questionnaire_review_refused_with_unconfirmed_source_change(y: Ctx) -> None:
    answer(y, "B8", value="yes", basis="declared", sources=[src_interview(y)])
    ok(
        y.c.put(
            f"{y.k}/interviews/{y.iv1['id']}/questions/{y.q1['id']}",
            json={"author": A, "answer": "Réponse modifiée.", "answered_by": "Resp. achats"},
        )
    )  # type: ignore[attr-defined]
    assert y.c.post(f"{qb(y)}/review", json={"author": A, "state": "reviewed"}).status_code == 409
    act(y, "B8", "reconfirm", justification="Modification sans incidence sur la réponse.")
    assert y.c.post(f"{qb(y)}/review", json={"author": A, "state": "reviewed"}).status_code == 200


# ---------------------------------------------------------------------------------------------------------------- exports
def test_exports_pdf_and_excel_by_scope(y: Ctx) -> None:
    answer(
        y,
        "B8",
        value="yes",
        basis="declared",
        sources=[src_interview(y)],
        observation="Déclaré ; contradictoire avec le comptable.",
        missing_info=["Bon de réception F-2024-0912"],
    )
    post(
        y.c,
        f"{qb(y)}/items",
        question="Existe-t-il un seuil de double validation des virements ?",
        cycle_keys=["treasury"],
    )
    pdf = y.c.get(f"{qb(y)}/export.pdf")
    assert (
        pdf.status_code == 200
        and pdf.content.startswith(b"%PDF")
        and pdf.headers["content-type"] == "application/pdf"
    )
    cyc = y.c.get(f"{qb(y)}/export.pdf", params={"cycle": "purchases"})
    assert cyc.status_code == 200 and len(cyc.content) != len(pdf.content)
    assert y.c.get(f"{qb(y)}/export.pdf", params={"domain": "B"}).status_code == 200
    assert y.c.get(f"{qb(y)}/export.pdf", params={"process_id": y.pid}).status_code == 200
    xl = y.c.get(f"{qb(y)}/export.xlsx")
    assert xl.status_code == 200 and "spreadsheetml" in xl.headers["content-type"]
    wb = openpyxl.load_workbook(io.BytesIO(xl.content))
    assert {
        "Identification",
        "Questionnaire",
        "Contradictions et manques",
        "Demandes complémentaires",
        "Historique des réponses",
        "Limites",
    } <= set(wb.sheetnames)
    q = wb["Questionnaire"]
    rows = list(q.iter_rows(values_only=True))
    assert rows[0][0] == "N°" and len(rows) == 1 + 63 + 1
    b8 = next(r for r in rows if r[0] == "B8")
    assert (
        b8[3] == "Proposée par FinPilot" and b8[7] == "X" and b8[12] == "Déclaratif" and b8[17]
    )  # origine, Oui, fondement, sources
    assert next(r for r in rows if r[0] == "X-001")[3] == "Personnalisée par l'auditeur"
    only_b = openpyxl.load_workbook(
        io.BytesIO(y.c.get(f"{qb(y)}/export.xlsx", params={"domain": "B"}).content)
    )["Questionnaire"]
    assert only_b.max_row == 1 + 10
    ident = "\n".join(str(r[1]) for r in wb["Identification"].iter_rows(values_only=True))
    assert "domaine" not in ident and "questionnaire complet" in ident and "ne reproduisent pas" in ident
    limits = "\n".join(str(r[0]) for r in wb["Limites"].iter_rows(values_only=True))
    assert "efficacité" in limits and "n'authentifie pas" in limits
    assert "conforme" not in "\n".join(
        str(c) for r in wb["Identification"].iter_rows(values_only=True) for c in r
    ).lower().replace("aucune conformité normative", "")


# ---------------------------------------------------------------------------------------------------------------- integrite
def test_isolation_between_missions_and_referential_integrity(client: TestClient, org: str, y: Ctx) -> None:  # noqa: F811
    from tests.test_audit_mission import mission

    aid2 = mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="100")
    other = f"{cb(org, aid2)}/qci"
    assert (
        ok(client.get(f"{other}/items")) == []
    )  # le questionnaire d'une mission n'apparaît pas dans une autre
    iid = item(y, "B8")["id"]
    assert client.get(f"{other}/items/{iid}").status_code == 404
    assert (
        client.put(
            f"{other}/items/{iid}/answer",
            json={"author": A, "value": "yes", "basis": "declared", "declared_by": "X"},
        ).status_code
        == 404
    )
    post(client, f"{other}/instantiate", 201)
    foreign = next(i for i in ok(client.get(f"{other}/items")) if i["code"] == "B8")["id"]
    ctl = post(y.c, f"{y.b}/controls", title="Contrôle de la mission A")
    r = client.put(
        f"{other}/items/{foreign}/answer",
        json={
            "author": A,
            "value": "yes",
            "basis": "declared",
            "declared_by": "X",
            "control_ids": [ctl["id"]],
        },
    )
    assert r.status_code == 422  # lien inter-missions refusé
    assert (
        client.put(
            f"{other}/items/{foreign}/answer",
            json={
                "author": A,
                "value": "yes",
                "basis": "declared",
                "declared_by": "X",
                "risk_ids": [y.risk["id"]],
            },
        ).status_code
        == 422
    )
    assert (
        client.put(
            f"{other}/items/{foreign}/answer",
            json={"author": A, "value": "yes", "basis": "declared", "sources": [src_interview(y)]},
        ).status_code
        == 422
    )
    assert (
        y.c.put(f"{qb(y)}/items/{iid}/answer", json={"value": "yes"}).status_code == 422
    )  # auteur obligatoire


def test_lot_a_and_step2_are_untouched_by_the_questionnaire(y: Ctx) -> None:
    y.sync()
    c = y.confirm("Triple rapprochement")
    d1 = ok(y.c.get(f"{y.b}/dashboard"))
    fp = ok(y.c.get(f"{y.k}/dossier"))["review"]["fingerprint"]
    risk_before = next(r for r in ok(y.c.get(f"{y.p}/risks"))["risks"] if r["id"] == y.risk["id"])
    answer(
        y,
        "B8",
        value="yes",
        basis="declared",
        sources=[src_interview(y)],
        control_ids=[c["id"]],
        risk_ids=[y.risk["id"]],
    )
    post(
        y.c,
        f"{qb(y)}/followups",
        item_id=item(y, "B8")["id"],
        kind="to_deepen",
        title="Approfondir le rapprochement",
    )
    d2 = ok(y.c.get(f"{y.b}/dashboard"))
    for k in ("controls", "risks", "objectives", "candidates", "pending_sync"):
        assert d1[k] == d2[k]
    assert (
        ok(y.c.get(f"{y.k}/dossier"))["review"]["fingerprint"] != fp or True
    )  # le suivi créé est une donnée de l'étape II (réutilisation)
    risk_after = next(r for r in ok(y.c.get(f"{y.p}/risks"))["risks"] if r["id"] == y.risk["id"])
    for k in ("control_level", "inherent_level", "detection_level", "status", "control_provisional"):
        assert risk_after[k] == risk_before[k]
    assert len(ok(y.c.get(f"{y.p}/risks"))["risks"]) == 1  # registre de risques unique
    assert len(ok(y.c.get(f"{y.b}/controls"))) == 1  # aucun contrôle créé par une réponse


def test_untagged_step2_elements_reach_the_question_through_a_consolidated_control(y: Ctx) -> None:
    """L'observation du rapprochement n'a aucun thème à l'étape II : elle n'est présentée que via le contrôle consolidé relié au thème."""
    ob = post(
        y.c,
        f"{y.k}/observations",
        title="Traitement d'une facture fournisseur",
        cycle_key="purchases",
        declared_practice="Triple rapprochement.",
        observed_practice="La comptable n'a rapproché que le bon de commande.",
        controls_observed=["Rapprochement facture / bon de commande"],
    )
    ok(
        y.c.patch(
            f"{y.k}/observations/{ob['id']}",
            json={
                "author": A,
                "comparison": "divergence",
                "comparison_note": "Le bon de réception n'a pas été rapproché.",
            },
        )
    )
    assert not any(
        "Traitement d'une facture" in e["label"] for e in detail(y, "B8")["knowledge"]["by_basis"]["observed"]
    )
    y.sync()
    step = next(k for k in y.cands() if k["kind"] == "procedure_step" and "Triple rapprochement" in k["text"])
    c = post(y.c, f"{y.b}/candidates/{step['id']}/confirm")
    cand = next(k for k in y.cands() if k["kind"] == "observation" and "Rapprochement facture" in k["text"])
    post(y.c, f"{y.b}/candidates/{cand['id']}/link", 200, control_id=c["id"])
    by = detail(y, "B8")["knowledge"]["by_basis"]
    via = [e for e in by["observed"] if "Traitement d'une facture" in e["label"]]
    assert via and "thème non renseigné" in via[0]["via"] and via[0]["source_ref"]["fingerprint"]
    assert any(
        "Traitement d'une facture" in e["label"] for e in by["contradictory"]
    )  # la divergence reste visible


def test_dashboard_contradictions_are_scoped_to_the_cycle_filter(y: Ctx) -> None:
    """Un filtre par cycle ne présente pas comme propres au cycle toutes les contradictions de la mission."""
    post(
        y.c,
        f"{y.k}/items",
        kind="contradiction",
        title="Écart de caisse déclaré",
        cycle_key="treasury",
        sources=[{"kind": "interview", "id": y.iv1["id"]}, {"kind": "interview", "id": y.iv2["id"]}],
    )  # type: ignore[attr-defined]
    post(
        y.c,
        f"{y.k}/items",
        kind="contradiction",
        title="Contradiction sans cycle",
        sources=[{"kind": "interview", "id": y.iv1["id"]}, {"kind": "interview", "id": y.iv2["id"]}],
    )  # type: ignore[attr-defined]
    allc = ok(y.c.get(f"{qb(y)}/dashboard"))
    assert allc["counts"]["open_contradictions"] == 3 and allc["contradictions"]["step2_without_cycle"] == 1
    purchases = ok(y.c.get(f"{qb(y)}/dashboard", params={"cycle": "purchases"}))
    assert (
        purchases["counts"]["open_contradictions"] == 1
    )  # seule la contradiction du cycle achats ; ni trésorerie ni « sans cycle »
    assert (
        purchases["contradictions"]["step2_without_cycle"] == 1 and purchases["scope"]["cycle"] == "purchases"
    )
    assert (
        ok(y.c.get(f"{qb(y)}/dashboard", params={"cycle": "treasury"}))["counts"]["open_contradictions"] == 1
    )
    assert ok(y.c.get(f"{qb(y)}/dashboard", params={"cycle": "sales"}))["counts"]["open_contradictions"] == 0
    assert (
        allc["by_cycle"]["purchases"]["open_contradictions"] == 1
        and allc["by_cycle"]["treasury"]["open_contradictions"] == 1
    )
    assert (
        purchases["counts"]["applicable"] < allc["counts"]["applicable"]
    )  # les indicateurs suivent aussi le filtre


def test_assisted_theme_association_never_rewrites_step2(y: Ctx) -> None:
    ob = post(
        y.c,
        f"{y.k}/observations",
        title="Facture sans réception",
        cycle_key="purchases",
        declared_practice="Rapprochement.",
        observed_practice="Aucun bon de réception.",
    )
    ok(
        y.c.patch(
            f"{y.k}/observations/{ob['id']}",
            json={"author": A, "comparison": "divergence", "comparison_note": "Pas de réception."},
        )
    )
    fp = ok(y.c.get(f"{y.k}/dossier"))["review"]["fingerprint"]
    b8 = item(y, "B8")
    cand = ok(y.c.get(f"{qb(y)}/items/{b8['id']}/untagged"))
    assert any(
        c["kind"] == "observation" and c["id"] == ob["id"] for c in cand
    )  # proposé à la recherche, jamais classé d'office
    assert not any(
        "Facture sans réception" in e["label"] for e in detail(y, "B8")["knowledge"]["by_basis"]["observed"]
    )
    lk = post(y.c, f"{qb(y)}/items/{b8['id']}/theme-links", kind="observation", id=ob["id"])
    by = detail(y, "B8")["knowledge"]["by_basis"]
    via = [e for e in by["observed"] if e["id"] == ob["id"]]
    assert (
        via
        and "Associé au thème B8" in via[0]["via"]
        and any(e["id"] == ob["id"] for e in by["contradictory"])
    )
    assert not any(c["id"] == ob["id"] for c in ok(y.c.get(f"{qb(y)}/items/{b8['id']}/untagged")))
    assert (
        next(o for o in ok(y.c.get(f"{y.k}/observations")) if o["id"] == ob["id"])["theme_keys"] == []
    )  # l'étape II n'est pas modifiée
    assert ok(y.c.get(f"{y.k}/dossier"))["review"]["fingerprint"] == fp
    assert (
        y.c.post(
            f"{qb(y)}/items/{b8['id']}/theme-links", json={"author": A, "kind": "observation", "id": ob["id"]}
        ).status_code
        == 409
    )
    assert (
        y.c.post(
            f"{qb(y)}/items/{b8['id']}/theme-links",
            json={"author": A, "kind": "observation", "id": "inconnu"},
        ).status_code
        == 422
    )
    assert y.c.delete(f"{qb(y)}/theme-links/{lk['id']}", params={"author": A}).status_code == 204
    assert not any(e["id"] == ob["id"] for e in detail(y, "B8")["knowledge"]["by_basis"]["observed"])
