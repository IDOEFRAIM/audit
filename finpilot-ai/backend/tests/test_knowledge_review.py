"""Etape II (suite) : controles structurels, risques (registre unique), revue du dossier, contrat etape III, exports.
Garde-fous metier : un signal n'est pas un risque, rien n'est fusionne ni evalue automatiquement, la planification validee
n'est jamais modifiee silencieusement, un controle identifie n'est pas un controle evalue."""

import io
from typing import Any

import openpyxl
import pytest
from fastapi.testclient import TestClient

from tests.conftest import Importer
from tests.test_audit_mission import mission
from tests.test_knowledge import kb, post
from tests.test_planning import A, _pdf_text, _ready, base, include, ok, setup


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


@pytest.fixture
def ctx(client: TestClient, org: str, imp: Importer) -> tuple[str, str]:
    aid, _ = setup(client, org, imp)
    include(client, base(org, aid), "purchases")
    return org, aid


def node(i: str, label: str, **x: Any) -> dict[str, Any]:
    return {"id": i, "label": label, "kind": "activity", "category": "execution", "status": "declared", **x}


def put(client: TestClient, b: str, pid: str, **k: Any) -> Any:
    return client.put(f"{b}/processes/{pid}", json={"author": A, **k})


def make_process(client: TestClient, b: str) -> tuple[dict[str, Any], dict[str, Any]]:
    actor = post(client, f"{b}/actors", kind="function", name="Responsable achats")
    p = post(client, f"{b}/processes", title="Cycle achats", cycle_key="purchases")
    return actor, p


def test_structural_checks_distinguish_errors_from_warnings_and_allow_loops(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    actor, p = make_process(client, b)
    ev = post(client, f"{b}/evidence", source_type="interview", title="Compte rendu achats")
    lanes = [{"id": "l", "label": "Achats", "actor_id": actor["id"]}]
    nodes = [
        node("s", "Début", kind="start", category=None, lane_id="l"),
        node("a", "Contrôle de réception", lane_id="l", evidence_ids=[ev["id"]]),
        node("d", "Conforme ?", kind="decision", lane_id="l", evidence_ids=[ev["id"]]),
        node("r", "Retour fournisseur", lane_id="l"),
        node("e", "Fin", kind="end", category=None, lane_id="l"),
    ]
    edges = [
        {"id": "1", "source": "s", "target": "a"},
        {"id": "2", "source": "a", "target": "d"},
        {"id": "3", "source": "d", "target": "e"},  # condition non renseignée
        {"id": "4", "source": "d", "target": "r", "label": "non"},
        {"id": "5", "source": "r", "target": "a", "label": "nouvelle réception"},  # boucle métier légitime
    ]
    g = ok(put(client, b, p["id"], lanes=lanes, nodes=nodes, edges=edges))
    by = {c["code"]: c for c in g["checks"]}
    assert "condition_missing" in by and by["condition_missing"]["severity"] == "warning"
    assert by["no_source"]["node_id"] == "r"  # activité sans source documentée
    assert not [c for c in g["checks"] if c["severity"] == "error"]  # la boucle n'est pas une erreur
    assert "unreachable" not in by and "dead_end" not in by
    # branche sans suite documentée alors qu'une fin explicite existe
    nodes2 = [*nodes, node("x", "Archivage", lane_id="l", evidence_ids=[ev["id"]])]
    g = ok(put(client, b, p["id"], nodes=nodes2, edges=[*edges, {"id": "6", "source": "a", "target": "x"}]))
    assert any(c["code"] == "dead_end" and c["node_id"] == "x" for c in g["checks"])
    # référence supprimée : erreur bloquante (validation refusée), pas un avertissement
    ok(put(client, b, p["id"], nodes=nodes, edges=edges))
    assert client.delete(f"{b}/evidence/{ev['id']}", params={"author": A}).status_code == 204
    g = ok(client.get(f"{b}/processes/{p['id']}"))
    assert any(c["code"] == "dangling_reference" and c["severity"] == "error" for c in g["checks"])
    r = client.post(
        f"{b}/processes/{p['id']}/validate", json={"author": A, "justification": "Relu avec le responsable."}
    )
    assert r.status_code == 422


def propose(client: TestClient, b: str, **x: Any) -> dict[str, Any]:
    iv = post(client, f"{b}/interviews", title="Entretien achats", cycle_keys=["purchases"])
    body = {
        "title": "Règlement de marchandises non réceptionnées",
        "cycle_key": "purchases",
        "sources": [{"kind": "interview", "id": iv["id"]}],
        **x,
    }
    return post(client, f"{b}/risk-proposals", **body)


def test_risk_proposal_uses_single_register_and_invents_nothing(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b, pb = kb(o, aid), base(o, aid)
    actor, p = make_process(client, b)
    ok(
        put(
            client,
            b,
            p["id"],
            lanes=[],
            nodes=[node("a", "Réception", actor_id=actor["id"], controls=["Rapprochement BL/BC"])],
            edges=[],
        )
    )
    r = propose(
        client,
        b,
        process_id=p["id"],
        node_ids=["a"],
        causes="Réception non documentée",
        assertions=["occurrence"],
    )
    assert r["target"] == "risk" and r["status"] == "proposed"
    reg = ok(client.get(f"{b}/risks/register", params={"knowledge_only": True}))
    risk = next(x for x in reg["risks"] if x["id"] == r["id"])
    assert risk["origin"] == "knowledge" and risk["stage"] == "proposal"
    assert (
        risk["inherent_level"] == "not_assessed" and risk["residual_risk"] is None
    )  # aucune valeur arbitraire
    ctrl = risk["link"]["controls"]
    assert ctrl == [
        {"origin": "declared", "text": "Rapprochement BL/BC", "ref": {"process_id": p["id"], "node_id": "a"}}
    ]
    # registre UNIQUE : le même risque est visible dans la planification (étape I)
    assert r["id"] in {x["id"] for x in ok(client.get(f"{pb}/risks"))["risks"]}
    # source inexistante / inconnue refusée ; plusieurs-à-plusieurs jamais fusionnés
    assert (
        client.post(
            f"{b}/risk-proposals",
            json={"author": A, "title": "x", "sources": [{"kind": "interview", "id": "absent"}]},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"{b}/risk-proposals", json={"author": A, "title": "x", "sources": [{"kind": "magie", "id": "1"}]}
        ).status_code
        == 422
    )
    r2 = propose(client, b, assertions=["occurrence"])
    assert any(s["risk_id"] == r["id"] and "même cycle" in s["reasons"] for s in r2["similar"])
    assert len(ok(client.get(f"{b}/risks/register"))["risks"]) >= 2  # pas de fusion automatique
    rec = post(
        client,
        f"{b}/risks/{r2['id']}/reconcile",
        code=200,
        other_risk_id=r["id"],
        decision="same",
        justification="Même fait générateur constaté.",
    )
    assert "Aucune fusion" in rec["note"]
    assert (
        client.post(
            f"{b}/risks/{r2['id']}/reconcile",
            json={"author": A, "other_risk_id": r["id"], "decision": "same", "justification": "court"},
        ).status_code
        == 422
    )
    assert len(ok(client.get(f"{b}/risks/register"))["risks"]) >= 2
    hist = ok(client.get(f"{b}/risks/{r2['id']}/history"))
    assert any(h["action"] == "reconcile_same" and h["author"] == A for h in hist)
    # appréciation motivée par l'auditeur : validation impossible sans niveau et justification
    assert (
        client.post(f"{b}/risks/{r['id']}/decision", json={"author": A, "status": "validated"}).status_code
        == 409
    )
    ok(
        client.patch(
            f"{b}/risks/{r['id']}/assessment",
            json={
                "author": A,
                "inherent_level": "moderate",
                "rationale": "Réception sans bon observée une fois.",
            },
        )
    )
    d = post(client, f"{b}/risks/{r['id']}/decision", code=200, status="validated")
    assert d["stage"] == "retained" and d["residual_risk"] is None
    # isolation : le risque d'une autre mission est refusé
    aid2 = mission(client, o, date_from="2024-01-01", date_to="2024-12-31", materiality="100")
    assert (
        client.put(f"{kb(o, aid2)}/risks/{r['id']}/link", json={"author": A, "causes": "x"}).status_code
        == 422
    )


def test_validated_plan_is_not_modified_by_risk_or_revision_proposals(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b, pb = kb(o, aid), base(o, aid)
    _ready(client, pb)
    ok(client.post(f"{pb}/submit-review", json={"author": A}))
    ok(client.post(f"{pb}/validate", json={"author": "Associé"}), 201)
    n_risks = len(ok(client.get(f"{pb}/risks"))["risks"])
    r = propose(client, b)
    assert r["target"] == "signal" and r["deferred"] is True  # conservé comme signal, registre inchangé
    assert len(ok(client.get(f"{pb}/risks"))["risks"]) == n_risks
    assert ok(client.get(pb))["mission"]["status"] == "validated"
    rev = post(
        client,
        f"{b}/plan-revisions",
        title="Nouveau cycle stocks",
        reason="Les stocks sont significatifs.",
        impacts=["cycles"],
    )
    assert ok(client.get(pb))["mission"]["status"] == "validated"  # rien n'est modifié silencieusement
    assert (
        client.post(
            f"{b}/plan-revisions", json={"author": A, "title": "x", "reason": "court", "impacts": []}
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"{b}/plan-revisions/{rev['id']}/decision",
            json={"author": A, "accept": True, "justification": "ok"},
        ).status_code
        == 422
    )
    d = post(
        client,
        f"{b}/plan-revisions/{rev['id']}/decision",
        code=200,
        accept=True,
        justification="Décision de l'auditeur après entretien.",
    )
    assert d["revision_opened"] is True
    assert ok(client.get(pb))["mission"]["status"] == "to_revise"
    assert (
        client.post(
            f"{b}/plan-revisions/{rev['id']}/decision",
            json={"author": A, "accept": False, "justification": "Déjà traité ici."},
        ).status_code
        == 409
    )


def test_dossier_review_lifecycle_tracks_changes_and_requires_decision_on_reserves(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    assert ok(client.get(f"{b}/review"))["status"] == "draft"
    assert (
        client.post(
            f"{b}/review/validate", json={"author": A, "justification": "Relu en entier."}
        ).status_code
        == 409
    )  # pas en revue
    # erreur structurelle bloquante : soumission refusée
    _, p = make_process(client, b)
    ok(
        put(
            client,
            b,
            p["id"],
            lanes=[],
            nodes=[node("a", "A")],
            edges=[{"id": "1", "source": "a", "target": "zzz"}],
        )
    )
    assert client.post(f"{b}/review/submit", json={"author": A}).status_code == 409
    ok(put(client, b, p["id"], edges=[]))
    s = post(client, f"{b}/review/submit", code=200)
    assert s["status"] == "in_review" and s["prepared_by"] == A
    v = client.post(
        f"{b}/review/validate", json={"author": "Associé", "justification": "Revue complète du dossier."}
    )
    assert v.status_code == 422  # réserves (lacunes, thèmes non renseignés…) sans décision documentée
    assert ok(client.get(f"{b}/dashboard"))["reserves"]["total"] > 0
    v = post(
        client,
        f"{b}/review/validate",
        code=200,
        author="Associé",
        justification="Revue complète du dossier.",
        decision="Réserves acceptées : investigations complémentaires prévues à l'étape III.",
    )
    assert v["status"] == "validated" and v["version"] == 1 and not v["needs_review"]
    # modification après validation : détectée par module, nouvelle revue requise
    post(client, f"{b}/actors", kind="person", name="Magasinier")
    s = ok(client.get(f"{b}/review"))
    assert s["needs_review"] and "Organisation" in s["changed_modules"] and "nouvelle revue" in s["label"]
    r = client.post(f"{b}/review/reopen", json={"author": A, "reason": "court"})
    assert r.status_code == 422
    s = post(client, f"{b}/review/reopen", code=200, reason="Ajout d'un acteur après validation.")
    assert s["status"] == "draft" and [h["event"] for h in s["history"]] == [
        "validated",
        "reopened",
    ]  # historique conservé
    post(client, f"{b}/review/submit", code=200)
    v2 = post(
        client,
        f"{b}/review/validate",
        code=200,
        author="Associé",
        justification="Seconde revue du dossier.",
        decision="Mêmes réserves, acceptées par l'auditeur.",
    )
    assert v2["version"] == 2 and len(v2["history"]) == 3


def test_step3_contract_keeps_identified_controls_unevaluated_and_missing_distinct(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    actor, p = make_process(client, b)
    ok(
        put(
            client,
            b,
            p["id"],
            lanes=[],
            nodes=[
                node(
                    "a",
                    "Rapprochement",
                    actor_id=actor["id"],
                    category="reconciliation",
                    controls=["Triple rapprochement"],
                    status="observed",
                    theme_keys=["B8"],
                )
            ],
            edges=[],
        )
    )
    post(
        client,
        f"{b}/procedures",
        title="Procédure achats",
        cycle_key="purchases",
        status="written",
        steps=[{"activity": "Facture", "control": "Visa du comptable", "output_doc": "Facture visée"}],
        rules=[{"kind": "frequency", "text": "Mensuelle", "value": "mensuelle", "source": "Manuel"}],
    )
    c = ok(client.get(f"{b}/step3/contract"))
    assert all(x["evaluated"] is False for x in c["controls_identified"])
    origins = {x["origin"] for x in c["controls_identified"]}
    assert {"observed", "planned"} <= origins
    assert c["responsibility_matrix"][0]["category"] == "reconciliation"
    assert not [
        k for k in c if "incompat" in k or "conflict" in k
    ]  # aucune détection de séparation des tâches
    themes = {t["key"]: t for t in c["theme_mapping"]}
    assert themes["B8"]["mapped"]
    assert themes["B1"]["missing"] is True  # information manquante, jamais une réponse « non »
    q = ok(client.get(f"{b}/qci-contract"))
    assert next(t for t in q["themes"] if t["key"] == "B1")["qci_answer"] is None
    # non-applicabilité motivée
    assert (
        client.put(
            f"{b}/themes/B1", json={"author": A, "applicable": False, "justification": "court"}
        ).status_code
        == 422
    )
    ok(
        client.put(
            f"{b}/themes/B1",
            json={"author": A, "applicable": False, "justification": "Aucun achat : entité de services."},
        )
    )
    c = ok(client.get(f"{b}/step3/contract"))
    t = next(t for t in c["theme_mapping"] if t["key"] == "B1")
    assert t["missing"] is False and "services" in t["not_applicable_justification"]
    # référence mémorisée par l'étape III : changement de source détecté
    rv = ok(client.get(f"{b}/review"))
    chk = ok(
        client.get(
            f"{b}/step3/reference-check", params={"version": rv["version"], "fingerprint": rv["fingerprint"]}
        )
    )
    assert chk["stale"] is False
    post(client, f"{b}/actors", kind="person", name="Nouveau")
    chk = ok(
        client.get(
            f"{b}/step3/reference-check", params={"version": rv["version"], "fingerprint": rv["fingerprint"]}
        )
    )
    assert chk["stale"] is True
    u = post(
        client,
        f"{b}/step3/update-requests",
        title="Actualiser la cartographie achats",
        sources=[{"kind": "process", "id": p["id"]}],
    )
    assert any(x["id"] == u["id"] for x in ok(client.get(f"{b}/step3/contract"))["update_requests"])


def test_exports_identify_version_and_state_neutralise_formulas_and_respect_filter(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    actor, p = make_process(client, b)
    ok(put(client, b, p["id"], lanes=[], nodes=[node("a", "=SOMME(A1)", actor_id=actor["id"])], edges=[]))
    post(client, f"{b}/processes", title="Cycle ventes", cycle_key="sales")
    pdf = client.get(f"{b}/export.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    txt = _pdf_text(pdf.content)
    assert (
        "BROUILLON" in txt and "non validé" in txt.lower() and "Cycle achats" in txt and "Cycle ventes" in txt
    )
    filt = _pdf_text(client.get(f"{b}/export.pdf", params={"cycle_key": "sales"}).content)
    assert "Cycle ventes" in filt and "Cycle achats" not in filt  # filtre de cycle respecté
    x = client.get(f"{b}/export.xlsx")
    assert x.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(x.content))
    assert {"Sources et versions", "Activités et responsabilités", "Contrôles identifiés", "Risques"} <= set(
        wb.sheetnames
    )
    cells = [
        c.value
        for row in wb["Activités et responsabilités"].iter_rows()
        for c in row
        if isinstance(c.value, str)
    ]
    assert "'=SOMME(A1)" in cells and "=SOMME(A1)" not in cells  # injection de formule neutralisée
    assert any(
        "Brouillon" in str(c.value) or "BROUILLON" in str(c.value)
        for row in wb["Sources et versions"].iter_rows()
        for c in row
    )
    assert client.get(f"{b}/export.pdf", params={"cycle_key": "inconnu"}).status_code == 422


def test_dashboard_uses_explicit_rules_and_per_cycle_progress(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    post(client, f"{b}/interviews", title="E1", cycle_keys=["purchases"])
    _, p = make_process(client, b)
    ok(put(client, b, p["id"], lanes=[], nodes=[node("a", "A sans responsable")], edges=[]))
    d = ok(client.get(f"{b}/dashboard"))
    assert d["modules"]["interviews"]["total"] == 1 and d["modules"]["interviews"]["done"] == 0
    assert d["modules"]["processes"]["rule"]
    assert any(
        c["cycle_key"] == "purchases" and c["processes"] == 1 and c["interviews"] == 1 for c in d["cycles"]
    )
    assert d["to_review"]["incomplete_processes"] and "efficacité" in d["note"]
    assert p["id"] in {x["id"] for x in d["to_review"]["incomplete_processes"]}


def test_procedure_version_change_flags_validated_map_and_divergence_feeds_a_risk(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    """Scénarios 3 et 7 : une divergence procédure/observation alimente une proposition de risque ; une nouvelle version
    de procédure signale la cartographie validée et le risque concernés, sans rien modifier."""
    o, aid = ctx
    b = kb(o, aid)
    actor, p = make_process(client, b)
    proc = post(
        client,
        f"{b}/procedures",
        title="Procédure achats",
        cycle_key="purchases",
        version="1",
        status="written",
        steps=[{"activity": "Rapprochement facture/BC/BR", "control": "Triple rapprochement"}],
    )
    ob = post(
        client,
        f"{b}/observations",
        title="Traitement observé",
        cycle_key="purchases",
        declared_practice="Rapprochement systématique.",
        observed_practice="Bon de réception absent.",
        comparison="divergence",
        comparison_note="Bon de réception non disponible lors de l'observation.",
    )
    ev = post(client, f"{b}/evidence", source_type="observation", title="Fiche d'observation")
    ok(
        put(
            client,
            b,
            p["id"],
            lanes=[],
            nodes=[
                node(
                    "a",
                    "Rapprochement",
                    actor_id=actor["id"],
                    procedure_ids=[proc["id"]],
                    evidence_ids=[ev["id"]],
                )
            ],
            edges=[],
        )
    )
    post(
        client,
        f"{b}/processes/{p['id']}/validate",
        code=200,
        justification="Relu avec le responsable achats.",
    )
    r = post(
        client,
        f"{b}/risk-proposals",
        title="Règlement de marchandises non réceptionnées",
        cycle_key="purchases",
        sources=[{"kind": "observation", "id": ob["id"]}, {"kind": "procedure", "id": proc["id"]}],
        process_id=p["id"],
        node_ids=["a"],
    )
    assert r["target"] == "risk"
    assert (
        ok(client.get(f"{b}/procedures/{proc['id']}/impact"))["review_suggested"] is False
    )  # version inchangée
    ok(client.patch(f"{b}/procedures/{proc['id']}", json={"author": A, "version": "2"}))
    imp = ok(client.get(f"{b}/procedures/{proc['id']}/impact"))
    assert imp["review_suggested"] is True and imp["previous_versions"] == 1
    assert [x["id"] for x in imp["validated_processes_to_review"]] == [p["id"]] and imp["risks"][0][
        "risk_id"
    ] == r["id"]
    assert (
        ok(client.get(f"{b}/processes/{p['id']}"))["status"] == "validated"
    )  # indicatif : rien n'est modifié
    divs = ok(client.get(f"{b}/observations/divergences"))
    assert divs and "Bon de réception" in divs[0]["observed"]


def test_iso_dates_from_the_api_are_accepted_and_invalid_dates_refused(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    """Défaut corrigé en qualification : une date ISO reçue en JSON provoquait une erreur 500 à l'écriture."""
    o, aid = ctx
    b = kb(o, aid)
    iv = post(client, f"{b}/interviews", title="Entretien daté", planned_date="2025-02-10")
    assert iv["planned_date"] == "2025-02-10"
    held = ok(
        client.patch(
            f"{b}/interviews/{iv['id']}", json={"author": A, "status": "held", "actual_date": "2025-02-12"}
        )
    )
    assert held["actual_date"] == "2025-02-12"
    ob = post(client, f"{b}/observations", title="Observation datée", observed_at="2025-02-12T09:30:00")
    assert ob["observed_at"].startswith("2025-02-12")
    ev = post(
        client, f"{b}/evidence", source_type="interview", title="Preuve datée", evidence_date="2025-02-12"
    )
    assert ev["evidence_date"] == "2025-02-12"
    r = client.patch(f"{b}/interviews/{iv['id']}", json={"author": A, "actual_date": "12/02/2025"})
    assert r.status_code == 422 and "Date invalide" in r.text


def test_exports_cite_provenance_contradictions_reserves_and_use_french_labels(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    """Qualification des exports : provenance des risques, contradictions avec les deux déclarations, réserves, libellés
    français (aucun code technique), pagination et pied de page identifiant la version."""
    o, aid = ctx
    b = kb(o, aid)
    a = post(client, f"{b}/actors", kind="function", name="Responsable achats")
    c = post(client, f"{b}/actors", kind="function", name="Comptable")
    iv1 = post(
        client,
        f"{b}/interviews",
        title="Entretien A",
        cycle_keys=["purchases"],
        guide_key="achats",
        interviewee_id=a["id"],
    )
    iv2 = post(
        client,
        f"{b}/interviews",
        title="Entretien B",
        cycle_keys=["purchases"],
        guide_key="achats",
        interviewee_id=c["id"],
    )
    q1, q2 = iv1["questions"][4]["id"], iv2["questions"][4]["id"]
    for iv, q, txt in (
        (iv1, q1, "Toutes les commandes sont validées."),
        (iv2, q2, "Les commandes urgentes sont régularisées après réception."),
    ):
        ok(
            client.put(
                f"{b}/interviews/{iv['id']}/questions/{q}",
                json={"author": A, "answer": txt, "answered_by": "X"},
            )
        )
    post(
        client,
        f"{b}/items",
        kind="contradiction",
        title="Validation des commandes urgentes",
        sources=[
            {
                "kind": "interview",
                "id": iv1["id"],
                "ref": q1,
                "statement": "Toutes les commandes sont validées.",
            },
            {
                "kind": "interview",
                "id": iv2["id"],
                "ref": q2,
                "statement": "Les commandes urgentes sont régularisées après réception.",
            },
        ],
    )
    r = post(
        client,
        f"{b}/risk-proposals",
        title="Commandes urgentes non validées",
        cycle_key="purchases",
        sources=[{"kind": "interview", "id": iv1["id"]}],
    )
    assert r["target"] == "risk"
    txt = " ".join(
        _pdf_text(client.get(f"{b}/export.pdf").content).split()
    )  # retours à la ligne des tableaux
    assert (
        "Contradictions entre déclarations" in txt
        and "Toutes les commandes sont validées" in txt
        and "régularisées après réception" in txt
    )
    assert "Entretien : Entretien A" in txt  # provenance du risque
    assert (
        "Réserves, limites et investigations non réalisées" in txt and "Page 1" in txt and "BROUILLON" in txt
    )
    assert " function " not in txt and "planned" not in txt and "Fonction" in txt  # libellés français
    wb = openpyxl.load_workbook(io.BytesIO(client.get(f"{b}/export.xlsx").content))
    assert {"Contradictions", "Réserves", "Provenance des activités", "Procédure-pratique"} <= set(
        wb.sheetnames
    )
    rows_ = [[c.value for c in row] for row in wb["Contradictions"].iter_rows(min_row=2)]
    assert (
        rows_
        and "Toutes les commandes sont validées" in str(rows_[0][2])
        and "régularisées" in str(rows_[0][2])
    )
    risk_rows = [[c.value for c in row] for row in wb["Risques"].iter_rows(min_row=2)]
    assert (
        "Entretien : Entretien A" in str(risk_rows[0][5]) and risk_rows[0][3] == "Non évalué"
    )  # rien n'est complété


def test_observation_with_observed_practice_counts_as_done_in_the_dashboard(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    """Défaut de qualification : une observation renseignée restait « prévue » et n'était pas comptée dans l'avancement."""
    o, aid = ctx
    b = kb(o, aid)
    done = post(client, f"{b}/observations", title="Réalisée", observed_practice="Constaté sur place.")
    todo = post(client, f"{b}/observations", title="À réaliser")
    assert done["status"] == "done" and todo["status"] == "planned"
    d = ok(client.get(f"{b}/dashboard"))
    assert d["modules"]["observations"]["done"] == 1 and d["modules"]["observations"]["total"] == 2
