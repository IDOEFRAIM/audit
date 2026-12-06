"""Etape III, LOT A : objectifs de controle, registre des controles, candidats issus de l'etape II, provenance et detection de
changements, matrice documentaire, reprise assistee de l'historique. Garde-fous : absence de preuve != conclusion positive,
lacune != faiblesse, aucune efficacite calculee, aucune donnee de l'etape II modifiee, registre de risques unique."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import Importer
from tests.test_knowledge_review import node
from tests.test_planning import A, base, include, ok, setup


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def kb(o: str, aid: str) -> str:
    return f"/api/organizations/{o}/audits/{aid}/knowledge"


def cb(o: str, aid: str) -> str:
    return f"/api/organizations/{o}/audits/{aid}/control"


def post(client: TestClient, url: str, code: int = 201, **body: Any) -> Any:
    return ok(client.post(url, json={"author": A, **body}), code)


class Ctx:
    def __init__(self, client: TestClient, o: str, aid: str) -> None:
        self.c, self.o, self.aid = client, o, aid
        self.k, self.p, self.b = kb(o, aid), base(o, aid), cb(o, aid)
        self.pid = ""
        self.risk: dict[str, Any] = {}

    def put_process(self, **k: Any) -> Any:
        return ok(self.c.put(f"{self.k}/processes/{self.pid}", json={"author": A, **k}))

    def sync(self) -> Any:
        return post(self.c, f"{self.b}/sync", 200)

    def cands(self, **q: Any) -> list[dict[str, Any]]:
        return ok(self.c.get(f"{self.b}/candidates", params=q))  # type: ignore[no-any-return]

    def cand(self, text_part: str) -> dict[str, Any]:
        return next(x for x in self.cands() if text_part in x["text"])

    def confirm(self, text_part: str, **f: Any) -> dict[str, Any]:
        return post(self.c, f"{self.b}/candidates/{self.cand(text_part)['id']}/confirm", **f)  # type: ignore[no-any-return]

    def ctl(self, cid: str) -> dict[str, Any]:
        return ok(self.c.get(f"{self.b}/controls/{cid}"))  # type: ignore[no-any-return]

    def matrix(self, **q: Any) -> dict[str, Any]:
        return ok(self.c.get(f"{self.b}/matrix", params=q))  # type: ignore[no-any-return]


@pytest.fixture
def x(client: TestClient, org: str, imp: Importer) -> Ctx:
    aid, _ = setup(client, org, imp)
    include(client, base(org, aid), "purchases")
    t = Ctx(client, org, aid)
    risk = ok(
        client.post(
            f"{t.p}/risks",
            json={
                "author": A,
                "title": "Règlement de marchandises non réceptionnées",
                "cycle_key": "purchases",
                "assertions": ["occurrence", "completeness"],
            },
        ),
        201,
    )
    t.risk = risk
    actor = post(client, f"{t.k}/actors", kind="function", name="Responsable achats")
    t.actor = actor  # type: ignore[attr-defined]
    p = post(client, f"{t.k}/processes", title="Cycle achats", cycle_key="purchases")
    t.pid = p["id"]
    t.put_process(
        lanes=[{"id": "l", "label": "Achats", "actor_id": actor["id"]}],
        nodes=[
            node("s", "Début", kind="start", category=None, lane_id="l"),
            node(
                "a", "Traitement de la facture", lane_id="l", controls=["Triple rapprochement avant paiement"]
            ),
            node("e", "Fin", kind="end", category=None, lane_id="l"),
        ],
        edges=[{"id": "1", "source": "s", "target": "a"}, {"id": "2", "source": "a", "target": "e"}],
    )
    iv = post(
        client, f"{t.k}/interviews", title="Entretien achats", guide_key="achats", cycle_keys=["purchases"]
    )
    q = iv["questions"][7]
    ok(
        client.put(
            f"{t.k}/interviews/{iv['id']}/questions/{q['id']}",
            json={
                "author": A,
                "answer": "Rapprochement.",
                "answered_by": "Resp. achats",
                "structured": {"controls_declared": ["Rapprochement facture, bon de commande et réception"]},
            },
        )
    )
    post(
        client,
        f"{t.k}/observations",
        title="Réception",
        cycle_key="purchases",
        observed_practice="BL seul",
        controls_observed=["Contrôle du bon de livraison à la réception"],
    )
    post(
        client,
        f"{t.k}/systems",
        name="GPAO",
        kind="erp",
        controls=[
            {"text": "Blocage d'une sortie supérieure au stock", "nature": "automatic", "origin": "declared"}
        ],
    )
    ok(
        client.post(
            f"/api/organizations/{org}/audits/{aid}/controls",
            json={
                "cycle": "purchases",
                "risk": "Paiement sans réception",
                "risk_level": "high",
                "control": "Visa du comptable avant paiement",
                "design": "effective",
                "operating": "effective",
                "created_by": A,
            },
        ),
        201,
    )
    return t


def test_migration_head_adds_tables_only(client: TestClient) -> None:
    from app.persistence.control_models import IcCandidate, IcControl, IcObjective

    assert {IcObjective.__tablename__, IcControl.__tablename__, IcCandidate.__tablename__} == {
        "ic_objective",
        "ic_control",
        "ic_candidate",
    }
    import importlib.util
    from pathlib import Path

    f = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0020_control_lot_a.py"
    spec = importlib.util.spec_from_file_location("m0020", f)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.revision == "0020" and m.down_revision == "0019"
    assert "drop_column" not in f.read_text(encoding="utf-8") and "alter_column" not in f.read_text(
        encoding="utf-8"
    )


def test_sync_creates_candidates_for_all_sources_and_is_idempotent(x: Ctx) -> None:
    r1 = x.sync()
    assert (
        r1["created"] == 5 and r1["changed"] == 5
    )  # cartographie, entretien, observation, système, ancienne saisie
    kinds = {c["kind"] for c in x.cands()}
    assert kinds == {"process_node", "interview", "observation", "system", "legacy_control"}
    assert all(c["state"] == "candidate" and c["source_state"] == "up_to_date" for c in x.cands())
    ids = sorted(c["id"] for c in x.cands())
    r2 = x.sync()
    assert r2["created"] == 0 and r2["changed"] == 0  # rejouer ne crée rien
    assert sorted(c["id"] for c in x.cands()) == ids
    assert ok(x.c.get(f"{x.b}/dashboard"))["candidates"]["by_state"] == {"candidate": 5}


def test_candidate_bases_are_not_mixed(x: Ctx) -> None:
    x.sync()
    by = {c["kind"]: c["basis"] for c in x.cands()}
    assert (
        by["interview"] == "declared"
        and by["observation"] == "observed"
        and by["legacy_control"] == "historical"
    )
    assert by["process_node"] == "declared"


def test_confirm_creates_stable_control_with_independent_unassessed_statuses(x: Ctx) -> None:
    x.sync()
    c = x.confirm("Triple rapprochement")
    assert (
        c["design_status"] == "not_assessed"
        and c["implementation_status"] == "not_verified"
        and c["operating_status"] == "not_tested"
    )
    assert c["review_state"] == "draft" and c["version"] == 1 and c["identification_status"] == "identified"
    assert c["process_ids"] == [x.pid] and c["activity_refs"] == [{"process_id": x.pid, "node_id": "a"}]
    assert c["origins"][0]["state"] == "linked" and c["source_refs"][0]["fingerprint"]
    assert c["frequency"] is None  # jamais inventée
    assert x.cand("Triple rapprochement")["control_id"] == c["id"]
    # une seconde confirmation du même candidat est refusée (pas de doublon silencieux)
    assert (
        x.c.post(f"{x.b}/candidates/{x.cand('Triple')['id']}/confirm", json={"author": A}).status_code == 409
    )


def test_several_origins_one_control_and_similarity_is_only_a_proposal(x: Ctx) -> None:
    x.sync()
    c = x.confirm("Triple rapprochement", risk_ids=[x.risk["id"]])
    d = x.cand("Rapprochement facture, bon de commande")
    assert (
        d["state"] == "candidate" and d["control_id"] is None
    )  # similitude != identité : aucun rapprochement automatique
    assert (
        d["similar_controls"] == []
    )  # deux formulations sémantiquement proches mais textuellement éloignées : rien d'inventé
    near = post(
        x.c, f"{x.b}/controls", title="Rapprochement facture, bon de commande et réception des marchandises"
    )
    sim = x.cand("Rapprochement facture, bon de commande")["similar_controls"]
    assert (
        sim and sim[0]["id"] == near["id"] and sim[0]["score"] >= 0.55
    )  # simple proposition, l'auditeur décide
    assert x.cand("Rapprochement facture, bon de commande")["control_id"] is None
    linked = post(x.c, f"{x.b}/candidates/{d['id']}/link", 200, control_id=c["id"])
    assert {o["kind"] for o in linked["origins"]} == {"process_node", "interview"}
    assert {o["basis"] for o in linked["origins"]} == {"declared"}
    # plusieurs relations (risques, objectifs) sur un même contrôle
    r2 = ok(
        x.c.post(
            f"{x.p}/risks", json={"author": A, "title": "Doublons de paiement", "cycle_key": "purchases"}
        ),
        201,
    )
    up = ok(x.c.patch(f"{x.b}/controls/{c['id']}", json={"author": A, "risk_ids": [x.risk["id"], r2["id"]]}))
    assert up["version"] == 2 and len(up["risk_ids"]) == 2
    # déjà rattaché à un autre contrôle : refus d'un second rattachement
    other = post(x.c, f"{x.b}/controls", title="Autre contrôle distinct")
    assert (
        x.c.post(
            f"{x.b}/candidates/{d['id']}/link", json={"author": A, "control_id": other["id"]}
        ).status_code
        == 409
    )


def test_dissociate_reject_and_restore_keep_history(x: Ctx) -> None:
    x.sync()
    c = x.confirm("Triple rapprochement")
    cand_id = c["origins"][0]["id"]
    assert (
        x.c.post(f"{x.b}/candidates/{cand_id}/reject", json={"author": A, "note": "motif long"}).status_code
        == 409
    )  # lié
    d = post(x.c, f"{x.b}/candidates/{cand_id}/dissociate", 200, note="Mauvais rapprochement")
    assert d["state"] == "candidate" and d["control_id"] is None
    assert [h["action"] for h in d["link_history"]] == ["confirm", "dissociate"]
    assert x.ctl(c["id"])["source_refs"] == [] and x.ctl(c["id"])["history"][-1]["dissociated"]
    assert (
        x.c.post(f"{x.b}/candidates/{cand_id}/reject", json={"author": A}).status_code == 422
    )  # motif obligatoire
    r = post(x.c, f"{x.b}/candidates/{cand_id}/reject", 200, note="Doublon d'une autre formulation")
    assert r["state"] == "rejected" and r["reject_reason"]
    assert post(x.c, f"{x.b}/candidates/{cand_id}/restore", 200)["state"] == "candidate"


def test_merge_keeps_both_histories_and_identifies_cycles(x: Ctx) -> None:
    x.sync()
    a = x.confirm("Triple rapprochement", cycle_keys=["purchases"])
    b = x.confirm("Rapprochement facture, bon de commande", cycle_keys=["sales"])
    m = post(
        x.c,
        f"{x.b}/controls/{b['id']}/merge",
        200,
        into_id=a["id"],
        reason="Même contrôle, deux formulations",
    )
    assert {o["kind"] for o in m["origins"]} == {"process_node", "interview"}
    assert set(m["cycle_keys"]) == {"purchases", "sales"} and m["version"] == 2
    assert m["history"][-1]["merged_from"]["id"] == b["id"]
    assert x.c.get(f"{x.b}/controls/{b['id']}").status_code == 422  # retiré
    assert (
        x.c.post(f"{x.b}/controls/{a['id']}/merge", json={"author": A, "into_id": a["id"]}).status_code == 422
    )


def test_source_change_is_never_silent_and_step2_data_untouched(x: Ctx) -> None:
    x.sync()
    c = x.confirm("Triple rapprochement")
    post(x.c, f"{x.b}/controls/{c['id']}/review", 200, state="validated", note="Revue du contrôle")
    fp_before = ok(x.c.get(f"{x.k}/dossier"))["review"]["fingerprint"]
    nodes = ok(x.c.get(f"{x.k}/processes/{x.pid}"))["nodes"]
    nodes = [
        ({**n, "controls": ["Triple rapprochement avant paiement ET visa du DAF"]} if n["id"] == "a" else n)
        for n in nodes
    ]
    x.put_process(nodes=nodes)
    fp_changed = ok(x.c.get(f"{x.k}/dossier"))["review"]["fingerprint"]
    assert fp_changed != fp_before  # l'étape II détecte son propre changement
    # détection en lecture seule : le changement est signalé AVANT toute synchronisation, sans rien écrire
    assert ok(x.c.get(f"{x.b}/dashboard"))["pending_sync"] == {
        "new": 0,
        "changed": 1,
        "missing": 0,
        "total": 1,
    }
    assert x.ctl(c["id"])["source_alerts"] == []
    r = x.sync()
    assert r["modified"] == 1
    assert ok(x.c.get(f"{x.b}/dashboard"))["pending_sync"]["total"] == 0
    cur = x.ctl(c["id"])
    assert (
        cur["source_alerts"][0]["state"] == "modified"
        and "ET visa du DAF" in cur["source_alerts"][0]["current_text"]
    )
    assert cur["source_alerts"][0]["previous_text"] == "Triple rapprochement avant paiement"
    assert cur["origins"][0]["text_history"][0]["text"] == "Triple rapprochement avant paiement"
    assert cur["review_state"] == "validated"  # jamais modifié silencieusement
    # la validation est refusée tant qu'une source modifiée n'est pas prise en compte
    post(x.c, f"{x.b}/controls/{c['id']}/review", 200, state="in_review")
    assert (
        x.c.post(f"{x.b}/controls/{c['id']}/review", json={"author": A, "state": "validated"}).status_code
        == 409
    )
    d = ok(x.c.get(f"{x.b}/dashboard"))
    assert d["alerts"] and d["alerts"][0]["control_id"] == c["id"]
    post(
        x.c,
        f"{x.b}/candidates/{cur['origins'][0]['id']}/acknowledge",
        200,
        note="Relu : formulation enrichie",
    )
    assert x.ctl(c["id"])["source_alerts"] == []
    assert x.ctl(c["id"])["history"][-1]["source_ack"]
    ack = x.ctl(c["id"])["history"][-1]
    assert (
        ack["previous_text"] == "Triple rapprochement avant paiement"
        and "ET visa du DAF" in ack["current_text"]
    )
    assert x.ctl(c["id"])["review_state"] != "validated"  # la prise en compte n'est pas une validation
    post(x.c, f"{x.b}/controls/{c['id']}/review", 200, state="validated")
    # l'étape II n'a pas été modifiée par les opérations de l'étape III
    assert ok(x.c.get(f"{x.k}/processes/{x.pid}"))["nodes"][1]["controls"] == [
        "Triple rapprochement avant paiement ET visa du DAF"
    ]


def test_source_deleted_and_replaced_states(x: Ctx) -> None:
    x.sync()
    c = x.confirm("Triple rapprochement")
    # suppression de la formulation à la source
    nodes = [
        ({**n, "controls": []} if n["id"] == "a" else n)
        for n in ok(x.c.get(f"{x.k}/processes/{x.pid}"))["nodes"]
    ]
    x.put_process(nodes=nodes)
    assert x.sync()["deleted"] == 1
    al = x.ctl(c["id"])["source_alerts"]
    assert al and al[0]["state"] == "deleted" and al[0]["state_label"] == "Source supprimée"
    assert x.cand("Triple")["state"] == "linked"  # le candidat et le lien subsistent (historique conservé)
    # la même formulation réapparaît ailleurs : source remplacée, jamais une identité présumée
    nodes = [
        ({**n, "controls": ["Triple rapprochement avant paiement"]} if n["id"] == "s" else n) for n in nodes
    ]
    x.put_process(nodes=nodes)
    r = x.sync()
    assert r["created"] == 1


def test_source_replaced_detection(x: Ctx) -> None:
    x.sync()
    x.confirm("Triple rapprochement")
    nodes = ok(x.c.get(f"{x.k}/processes/{x.pid}"))["nodes"]
    moved = [
        (
            {**n, "controls": []}
            if n["id"] == "a"
            else ({**n, "controls": ["Triple rapprochement avant paiement"]} if n["id"] == "e" else n)
        )
        for n in nodes
    ]
    x.put_process(nodes=moved)
    r = x.sync()
    assert r["replaced"] == 1 and r["created"] == 1
    old = next(c for c in x.cands() if c["source_state"] == "replaced")
    assert old["replaced_by_key"].startswith("process_node:") and old["state"] == "linked"


def test_control_update_versions_history_and_reopens_with_affected_cycles(x: Ctx) -> None:
    x.sync()
    c = x.confirm("Triple rapprochement", risk_ids=[x.risk["id"]])
    post(x.c, f"{x.b}/controls/{c['id']}/review", 200, state="validated")
    assert "purchases" in x.ctl(c["id"])["affected_cycles"]
    u = ok(
        x.c.patch(
            f"{x.b}/controls/{c['id']}",
            json={
                "author": A,
                "frequency": "À chaque facture",
                "frequency_basis": "declared",
                "reason": "Précision obtenue en entretien",
            },
        )
    )
    assert (
        u["version"] == 2 and u["review_state"] == "reopened"
    )  # pas de validation silencieusement maintenue
    h = u["history"][-1]
    assert (
        h["version"] == 1
        and h["changes"]["frequency"] == {"old": None, "new": "À chaque facture"}
        and h["reason"]
    )
    # modification identique : aucune nouvelle version
    assert (
        ok(x.c.patch(f"{x.b}/controls/{c['id']}", json={"author": A, "frequency": "À chaque facture"}))[
            "version"
        ]
        == 2
    )
    assert x.c.patch(f"{x.b}/controls/{c['id']}", json={"author": A, "inconnu": 1}).status_code == 422
    assert (
        x.c.patch(f"{x.b}/controls/{c['id']}", json={"author": A, "control_type": "efficace"}).status_code
        == 422
    )


def test_unknown_is_declared_not_assumed(x: Ctx) -> None:
    x.sync()
    c = x.confirm("Triple rapprochement", declare_unknown=True)
    assert set(c["unknown_fields"]) >= {"frequency", "trigger"}
    # une information renseignée ne peut pas être déclarée inconnue
    assert (
        x.c.patch(f"{x.b}/controls/{c['id']}", json={"author": A, "frequency": "Mensuelle"}).status_code
        == 422
    )
    ok(
        x.c.patch(
            f"{x.b}/controls/{c['id']}", json={"author": A, "unknown_fields": [], "frequency": "Mensuelle"}
        )
    )
    # des champs inconnus déclarés ne sont pas des lacunes
    cid = x.confirm("Contrôle du bon de livraison", declare_unknown=True)["id"]
    codes = {
        g["code"] for ctl in x.matrix(view="control")["by_control"] if ctl["id"] == cid for g in ctl["gaps"]
    }
    assert "control_no_frequency" not in codes and "control_no_owner" not in codes


def test_validation_requires_origin_or_evidence(x: Ctx) -> None:
    c = post(x.c, f"{x.b}/controls", title="Contrôle saisi sans origine")
    assert c["origins"] == [] and c["identification_status"] == "identified"
    assert (
        x.c.post(f"{x.b}/controls/{c['id']}/review", json={"author": A, "state": "validated"}).status_code
        == 409
    )


def test_objectives_proposal_is_idempotent_and_never_retained_automatically(x: Ctx) -> None:
    r = post(x.c, f"{x.b}/objectives/propose", 200)
    assert r["created"] == 2 and all(o["status"] == "candidate" and o["proposed"] for o in r["objectives"])
    assert all(o["library_version"] and o["origin"] == "library_proposal" for o in r["objectives"])
    assert post(x.c, f"{x.b}/objectives/propose", 200)["created"] == 0
    oid = r["objectives"][0]["id"]
    assert (
        x.c.post(f"{x.b}/objectives/{oid}/decide", json={"author": A, "status": "rejected"}).status_code
        == 422
    )  # justification
    d = post(
        x.c, f"{x.b}/objectives/{oid}/decide", 200, status="retained", note="Pertinent pour le cycle achats"
    )
    assert d["status"] == "retained" and d["decided_by"] == A
    # la proposition ne modifie ni les risques ni la planification
    risk = next(r for r in ok(x.c.get(f"{x.p}/risks"))["risks"] if r["id"] == x.risk["id"])
    assert risk["control_level"] == "not_assessed" and risk["inherent_level"] == x.risk["inherent_level"]


def test_objective_links_only_to_existing_risks_of_the_mission(x: Ctx) -> None:
    assert (
        x.c.post(
            f"{x.b}/objectives", json={"author": A, "title": "Objectif", "risk_ids": ["inconnu"]}
        ).status_code
        == 422
    )
    o = post(
        x.c,
        f"{x.b}/objectives",
        title="Tout paiement correspond à une réception",
        risk_ids=[x.risk["id"]],
        assertions=["occurrence"],
    )
    assert o["origin"] == "auditor" and o["status"] == "retained" and o["risk_ids"] == [x.risk["id"]]
    assert (
        x.c.post(
            f"{x.b}/objectives", json={"author": A, "title": "O", "assertions": ["fantaisie"]}
        ).status_code
        == 422
    )
    u = ok(
        x.c.patch(
            f"{x.b}/objectives/{o['id']}",
            json={"author": A, "title": "Tout paiement fournisseur correspond à une réception constatée"},
        )
    )
    assert (
        u["version"] == 2
        and u["history"][0]["changes"]["title"]["old"] == "Tout paiement correspond à une réception"
    )


def test_matrix_is_a_projection_with_documentary_gaps_and_filters(x: Ctx) -> None:
    x.sync()
    m0 = x.matrix()
    row = m0["by_risk"][0]
    assert m0["projection"] is True and "pas une source" in m0["note"] and "faiblesse" in m0["gap_note"]
    assert {g["code"] for g in row["gaps"]} == {"risk_no_objective", "risk_no_control"}
    assert all(g["kind"] == "documentary" for g in row["gaps"])
    obj = post(
        x.c, f"{x.b}/objectives", title="Tout paiement correspond à une réception", risk_ids=[x.risk["id"]]
    )
    c = x.confirm("Triple rapprochement", risk_ids=[x.risk["id"]], objective_ids=[obj["id"]])
    m1 = x.matrix()
    row = m1["by_risk"][0]
    assert (
        row["gaps"] == []
        and row["controls"][0]["id"] == c["id"]
        and row["objectives"][0]["control_ids"] == [c["id"]]
    )
    ctl_gaps = {g["code"] for g in row["controls"][0]["gaps"]}
    assert (
        "control_no_frequency" in ctl_gaps
        and "control_not_validated" in ctl_gaps
        and "control_no_owner" not in ctl_gaps
    )
    # aucune efficacité ni conclusion dans la matrice
    flat = str(m1).lower()
    assert "effective" not in flat.replace("not_assessed", "") and "weakness" not in flat
    assert row["controls"][0]["design_status"] == "not_assessed"
    # vues et filtres
    assert x.matrix(view="objective")["by_objective"][0]["controls"][0]["id"] == c["id"]
    assert x.matrix(view="control")["by_control"][0]["id"] == c["id"]
    assert x.matrix(view="cycle")["groups"]
    assert x.matrix(view="process")["groups"][0]["controls"][0]["id"] == c["id"]
    assert x.matrix(cycle="sales")["by_risk"] == []
    assert x.matrix(gap="risk_no_control")["by_risk"] == []
    assert x.matrix(view="control", gap="control_no_frequency")["by_control"][0]["id"] == c["id"]
    assert x.matrix(view="control", status="validated")["by_control"] == []
    assert x.matrix(risk_id=x.risk["id"])["totals"]["risks"] == 1
    # projection : rien n'est stocké par la matrice
    assert ok(x.c.get(f"{x.b}/controls"))[0]["id"] == c["id"] and len(ok(x.c.get(f"{x.b}/controls"))) == 1


def test_dashboard_never_reports_efficacy(x: Ctx) -> None:
    x.sync()
    x.confirm("Triple rapprochement")
    d = ok(x.c.get(f"{x.b}/dashboard"))
    assert d["controls"]["total"] == 1 and d["controls"]["design_not_assessed"] == 1
    assert d["controls"]["implementation_not_verified"] == 1 and d["controls"]["operating_not_tested"] == 1
    assert d["candidates"]["by_state"] == {"candidate": 4, "linked": 1}
    assert d["legacy"]["pending"] == 1 and d["legacy"]["positive_historical"] == 1
    assert any("efficacité" in c.lower() or "absence de preuve" in c.lower() for c in d["caveats"])
    assert "proposé" in d["referential"]["status"].lower()
    assert "efficacité" not in {k for k in d["controls"]}


def test_legacy_resumption_is_assisted_and_never_validates_positive_appraisals(x: Ctx) -> None:
    before = ok(x.c.get(f"/api/organizations/{x.o}/audits/{x.aid}/controls"))
    x.sync()
    lg = ok(x.c.get(f"{x.b}/legacy"))
    it = lg["items"][0]
    assert lg["legacy_total"] == 1 and it["historical_positive"] and "refaire" in it["reconfirmation"]
    assert it["legacy"]["design"] == "effective" and it["state"] == "candidate"  # lisible, jamais appliqué
    c = x.confirm("Visa du comptable")
    assert (
        c["design_status"] == "not_assessed"
        and c["operating_status"] == "not_tested"
        and c["review_state"] == "draft"
    )
    assert c["risk_ids"] == []  # le risque en texte libre n'est jamais converti
    assert "refaite" in c["limits"]
    after = ok(x.c.get(f"/api/organizations/{x.o}/audits/{x.aid}/controls"))
    assert (
        after["controls"] == before["controls"] and after["summary"] == before["summary"]
    )  # aucune perte ni modification
    assert ok(x.c.get(f"{x.b}/legacy"))["items"][0]["state"] == "linked"


def test_planning_control_provisional_remains_compatible(x: Ctx) -> None:
    def risk() -> dict[str, Any]:
        return next(r for r in ok(x.c.get(f"{x.p}/risks"))["risks"] if r["id"] == x.risk["id"])

    before = risk()
    x.sync()
    x.confirm("Triple rapprochement", risk_ids=[x.risk["id"]])
    after = risk()
    for k in ("control_level", "control_provisional", "inherent_level", "detection_level", "status"):
        assert after[k] == before[k]  # aucun niveau modifié automatiquement


def test_risk_register_stays_single(x: Ctx) -> None:
    n = len(ok(x.c.get(f"{x.p}/risks"))["risks"])
    x.sync()
    post(x.c, f"{x.b}/objectives/propose", 200)
    x.confirm("Triple rapprochement", risk_ids=[x.risk["id"]])
    assert len(ok(x.c.get(f"{x.p}/risks"))["risks"]) == n
    import app.persistence.control_models as cmod

    assert not hasattr(cmod, "IcRisk")


def test_mission_isolation_and_whitelist(client: TestClient, org: str, imp: Importer, x: Ctx) -> None:
    from tests.test_audit_mission import mission

    aid2 = mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="100")
    other = cb(org, aid2)
    assert ok(client.get(f"{other}/controls")) == []
    r = client.post(
        f"{other}/controls", json={"author": A, "title": "Contrôle autre mission", "risk_ids": [x.risk["id"]]}
    )
    assert r.status_code == 422  # lien inter-missions refusé
    assert (
        client.post(
            f"{x.b}/controls", json={"author": A, "title": "Contrôle", "design_status": "effective"}
        ).status_code
        == 422
    )
    assert client.post(f"{x.b}/controls", json={"title": "Sans auteur"}).status_code == 422
    assert (
        client.get(
            f"{other}/controls/{post(client, f'{x.b}/controls', title='Contrôle A')['id']}"
        ).status_code
        == 404
    )


def test_drop_control_requires_reason_and_restore(x: Ctx) -> None:
    c = post(x.c, f"{x.b}/controls", title="Contrôle abandonné")
    assert x.c.post(f"{x.b}/controls/{c['id']}/drop", json={"author": A}).status_code == 422
    d = post(x.c, f"{x.b}/controls/{c['id']}/drop", 200, note="Doublon avec un autre contrôle")
    assert d["identification_status"] == "dropped" and x.matrix(view="control")["by_control"] == []
    assert post(x.c, f"{x.b}/controls/{c['id']}/restore", 200)["identification_status"] == "identified"


def test_remove_control_releases_candidates(x: Ctx) -> None:
    x.sync()
    c = x.confirm("Triple rapprochement")
    assert x.c.delete(f"{x.b}/controls/{c['id']}", params={"author": A}).status_code == 204
    assert x.cand("Triple")["state"] == "candidate" and x.cand("Triple")["control_id"] is None
    assert ok(x.c.get(f"{x.b}/controls")) == []


def test_reference_lists_caveats_and_proposed_status(x: Ctx) -> None:
    r = ok(x.c.get("/api/control/reference"))
    assert "PROPOSÉ" in r["referential_status"] and len(r["caveats"]) >= 4
    assert set(r["source_states"]) == {"up_to_date", "modified", "deleted", "inaccessible", "replaced"}


def test_acknowledging_a_change_reopens_a_validated_control(x: Ctx) -> None:
    x.sync()
    c = x.confirm("Triple rapprochement")
    post(x.c, f"{x.b}/controls/{c['id']}/review", 200, state="validated")
    nodes = [
        ({**n, "controls": ["Triple rapprochement ET visa"]} if n["id"] == "a" else n)
        for n in ok(x.c.get(f"{x.k}/processes/{x.pid}"))["nodes"]
    ]
    x.put_process(nodes=nodes)
    x.sync()
    assert x.ctl(c["id"])["review_state"] == "validated"  # rien ne change silencieusement
    post(x.c, f"{x.b}/candidates/{x.ctl(c['id'])['origins'][0]['id']}/acknowledge", 200)
    assert x.ctl(c["id"])["review_state"] == "reopened"  # prise en compte != revalidation
