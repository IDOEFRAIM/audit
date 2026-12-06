"""Etape II : prise de connaissance. Garde-fous metier : l'absence d'information n'est pas une reponse negative, une
declaration n'est pas un controle efficace, le registre de risques reste unique, la planification n'est jamais modifiee."""

import pytest
from fastapi.testclient import TestClient

from app.knowledge import reference as ref
from tests.conftest import Importer
from tests.test_audit_mission import mission
from tests.test_planning import A, base, include, ok, setup


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def kb(o: str, aid: str) -> str:
    return f"/api/organizations/{o}/audits/{aid}/knowledge"


@pytest.fixture
def ctx(client: TestClient, org: str, imp: Importer) -> tuple[str, str]:
    aid, _ = setup(client, org, imp)
    return org, aid


def post(client: TestClient, url: str, code: int = 201, **body: object) -> dict:
    return ok(client.post(url, json={"author": A, **body}), code)  # type: ignore[no-any-return]


def test_reference_is_the_63_themes_without_invented_wording() -> None:
    assert len(ref.THEMES) == 63
    assert {g: sum(1 for t in ref.THEMES if t["group"] == g) for g in ref.GROUPS} == ref.EXPECTED_COUNTS
    assert len({t["key"] for t in ref.THEMES}) == 63
    assert all(t["source"] == ref.SOURCE for t in ref.THEMES)
    # le référentiel comptable est contextualisé : jamais présumé SYSCOHADA
    assert "SYSCOHADA" in ref.accounting_framework_question("SYSCOHADA")["question"]
    none = ref.accounting_framework_question(None)
    assert none["framework"] is None and "pas présumé" in none["question"]
    assert "from_control_test" in ref.ANSWER_STATES and "illustrant" in ref.ILLUSTRATIVE_NOTE


def test_sheet_reuses_planning_and_never_invents(client: TestClient, ctx: tuple[str, str]) -> None:
    o, aid = ctx
    b = kb(o, aid)
    s = ok(client.get(f"{b}/sheet"))
    fw = next(f for f in s["fields"] if f["key"] == "accounting_framework")
    assert fw["value"] == "SYSCOHADA" and fw["origin"] == "planning"  # repris sans ressaisie
    assert "Fournisseurs importants" in s["missing"]  # inconnu reste inconnu
    put = lambda k, **x: client.put(f"{b}/sheet/{k}", json={"author": A, **x})  # noqa: E731
    assert put("key_suppliers", status="filled").status_code == 422  # pas de valeur : refusé
    assert put("key_suppliers", value="X", status="unknown").status_code == 422
    assert put("nope", value="X").status_code == 422
    r = ok(put("key_suppliers", value="Deux fournisseurs principaux", source="Entretien DAF"))
    assert "Fournisseurs importants" not in r["missing"]
    assert ok(put("key_suppliers", status="unknown"))["missing"].count("Fournisseurs importants") == 1


def test_actors_separate_entity_from_auditors_and_validate_structure(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    d = post(client, f"{b}/actors", kind="direction", name="Direction financière")
    s = post(client, f"{b}/actors", kind="service", name="Comptabilité", parent_id=d["id"])
    p1 = post(
        client, f"{b}/actors", kind="person", name="Awa", function_ids=[s["id"], d["id"]]
    )  # plusieurs fonctions
    post(client, f"{b}/actors", kind="person", name="Moussa", function_ids=[s["id"]])  # fonction partagée
    # lien hiérarchique circulaire, délégation sans périmètre, acteur inexistant
    assert client.patch(f"{b}/actors/{d['id']}", json={"author": A, "parent_id": s["id"]}).status_code == 422
    assert (
        client.patch(f"{b}/actors/{p1['id']}", json={"author": A, "delegations": [{"to": "x"}]}).status_code
        == 422
    )
    assert (
        client.patch(f"{b}/actors/{p1['id']}", json={"author": A, "parent_id": "absent"}).status_code == 404
    )
    assert client.post(f"{b}/actors", json={"author": A, "name": "Z", "inconnu": 1}).status_code == 422
    res = ok(client.get(f"{b}/actors"))
    assert len(res["actors"]) == 4 and all(a["side"] == "entity" for a in res["actors"])
    assert all(a["side"] == "auditor" for a in res["auditors"])  # deux référentiels distincts
    assert client.delete(f"{b}/actors/{p1['id']}", params={"author": A}).status_code == 204
    assert len(ok(client.get(f"{b}/actors"))["actors"]) == 3
    # isolation : un acteur d'une autre mission est refusé
    aid2 = mission(client, o, date_from="2024-01-01", date_to="2024-12-31", materiality="100")
    foreign = post(client, kb(o, aid2) + "/actors", kind="person", name="Autre")
    assert (
        client.patch(f"{b}/actors/{s['id']}", json={"author": A, "holder_ids": [foreign["id"]]}).status_code
        == 404
    )


def test_one_evidence_many_links_and_status_vocabulary(client: TestClient, ctx: tuple[str, str]) -> None:
    o, aid = ctx
    b = kb(o, aid)
    ev = post(
        client,
        f"{b}/evidence",
        source_type="interview",
        title="Entretien achats du 12/03",
        status="declared",
        theme_keys=["B8"],
    )
    assert ev["collector"] == A and ev["status"] == "declared"
    assert (
        post(client, f"{b}/evidence", source_type="procedure_manual", title="Manuel", status="documented")[
            "status"
        ]
        == "documented"
    )
    for bad in (
        {"source_type": "rumeur", "title": "x"},
        {"source_type": "photo", "title": "x", "status": "prouvé"},
        {"source_type": "photo", "title": "x", "document_id": "absent"},
        {"source_type": "photo", "title": "x", "theme_keys": ["Z9"]},
    ):
        assert client.post(f"{b}/evidence", json={"author": A, **bad}).status_code == 422
    it = post(client, f"{b}/items", kind="to_deepen", title="Rapprochement des factures")
    for kind, tid in (("item", it["id"]), ("theme", "B8"), ("item", it["id"])):  # doublon ignoré
        ok(client.post(f"{b}/evidence/{ev['id']}/links", json={"author": A, "kind": kind, "target_id": tid}))
    assert len(ok(client.get(f"{b}/evidence"))[0]["links"]) == 2
    assert len(ok(client.get(f"{b}/evidence"))) == 2  # jamais dupliquée
    assert (
        client.post(
            f"{b}/evidence/{ev['id']}/links", json={"author": A, "kind": "poubelle", "target_id": "x"}
        ).status_code
        == 422
    )


def test_interview_guide_declaration_is_not_effective_control_and_missing_is_not_no(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    guides = {g["key"]: g for g in ok(client.get(f"{b}/guides"))}
    assert len(guides) == 11 and len(guides["achats"]["questions"]) == 10
    g6 = guides["comptable"]["questions"][-1]
    assert "SYSCOHADA" in g6["text"] and g6["theme_keys"] == ["G6"]
    iv = post(
        client, f"{b}/interviews", title="Entretien achats", guide_key="achats", cycle_keys=["purchases"]
    )
    assert len(iv["questions"]) == 10 and all(q["status"] == "unanswered" for q in iv["questions"])
    c0 = ok(client.get(f"{b}/qci-contract"))
    assert c0["counts"]["not_filled"] == 63 and c0["counts"]["declarative"] == 0  # rien ≠ « Non »
    assert all(t["qci_answer"] is None and t["control_effectiveness"] == "not_assessed" for t in c0["themes"])
    q = iv["questions"][7]  # B8 : rapprochement facture / commande / réception
    ans = ok(
        client.put(
            f"{b}/interviews/{iv['id']}/questions/{q['id']}",
            json={
                "author": A,
                "answer": "Le comptable rapproche toutes les factures.",
                "answered_by": "Resp. achats",
                "structured": {"controls_declared": ["rapprochement 3 voies"]},
            },
        )
    )
    assert ans["status"] == "declared"
    c1 = ok(client.get(f"{b}/qci-contract"))
    b8 = next(t for t in c1["themes"] if t["key"] == "B8")
    assert (
        b8["answer_state"] == "declarative" and b8["control_effectiveness"] == "not_assessed"
    )  # déclaré ≠ contrôle efficace
    assert c1["counts"]["corroborated"] == 0 and c1["counts"]["from_control_test"] == 0
    assert ok(client.get(f"{b}/interviews", params={"cycle_key": "purchases"}))[0]["id"] == iv["id"]
    assert ok(client.get(f"{b}/interviews", params={"cycle_key": "sales"})) == []
    assert (
        client.patch(f"{b}/interviews/{iv['id']}", json={"author": A, "status": "inventé"}).status_code == 422
    )
    assert (
        client.put(f"{b}/interviews/{iv['id']}/questions/zzz", json={"author": A, "answer": "x"}).status_code
        == 404
    )
    # thème non applicable : justifié, jamais confondu avec « non renseigné »
    th = lambda **x: client.put(f"{b}/themes/D4", json={"author": A, **x})  # noqa: E731
    assert th(applicable=False, justification="court").status_code == 422
    ok(th(applicable=False, justification="Aucune caisse : paiements exclusivement bancaires."))
    assert (
        next(t for t in ok(client.get(f"{b}/qci-contract"))["themes"] if t["key"] == "D4")["answer_state"]
        == "not_applicable"
    )
    ok(th(applicable=True))
    assert (
        next(t for t in ok(client.get(f"{b}/qci-contract"))["themes"] if t["key"] == "D4")["answer_state"]
        == "not_filled"
    )


def test_contradictions_are_kept_side_by_side_and_never_auto_resolved(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    a = post(
        client,
        f"{b}/interviews",
        title="Achats",
        cycle_keys=["purchases"],
        questions=[{"text": "Autorisation des commandes", "theme_keys": ["B5"]}],
    )
    c = post(
        client,
        f"{b}/interviews",
        title="Comptabilité",
        cycle_keys=["purchases"],
        questions=[{"text": "Autorisation des commandes", "theme_keys": ["B5"]}],
    )
    for iv, who, val in ((a, "Resp. achats", "directeur"), (c, "Comptable", "chef de service")):
        ok(
            client.put(
                f"{b}/interviews/{iv['id']}/questions/{iv['questions'][0]['id']}",
                json={"author": A, "answer": "x", "answered_by": who, "structured": {"authorisations": val}},
            )
        )
    conf = ok(client.get(f"{b}/interviews/conflicts"))
    assert len(conf) == 1 and conf[0]["theme_key"] == "B5" and len(conf[0]["statements"]) == 2
    assert "ne désigne pas" in conf[0]["note"]
    src = [
        {"kind": "interview", "id": a["id"], "statement": "toutes validées avant"},
        {"kind": "interview", "id": c["id"], "statement": "urgentes régularisées après"},
    ]
    assert (
        client.post(
            f"{b}/items", json={"author": A, "kind": "contradiction", "title": "x", "sources": src[:1]}
        ).status_code
        == 422
    )
    it = post(
        client, f"{b}/items", kind="contradiction", title="Commandes urgentes", sources=src, theme_keys=["B5"]
    )
    assert next(t for t in ok(client.get(f"{b}/qci-contract"))["themes"] if t["key"] == "B5")[
        "contradictions_open"
    ] == [it["id"]]
    assert (
        client.patch(f"{b}/items/{it['id']}", json={"author": A, "status": "resolved"}).status_code == 422
    )  # pas de décision implicite
    done = ok(
        client.patch(
            f"{b}/items/{it['id']}",
            json={
                "author": A,
                "status": "resolved",
                "resolution": "Pratique confirmée par l'observation du 14/03.",
            },
        )
    )
    assert done["status"] == "resolved" and len(done["sources"]) == 2


def test_conversion_creates_items_actor_and_a_single_register_risk_proposal(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    include(client, base(o, aid), "purchases")
    iv = post(client, f"{b}/interviews", title="Achats", guide_key="achats")
    q = iv["questions"][9]  # B10
    ok(
        client.put(
            f"{b}/interviews/{iv['id']}/questions/{q['id']}",
            json={"author": A, "answer": "Pas de contrôle des doublons de paiement."},
        )
    )
    src = {"kind": "interview", "id": iv["id"], "ref": q["id"]}

    def cv(t: str, **x: object):
        return client.post(
            f"{b}/convert",
            json={"author": A, "source": src, "target": t, "title": "Doublons de paiement", **x},
        )

    assert ok(cv("to_deepen"), 201)["target"] == "to_deepen"
    assert ok(cv("doc_request", cycle_key="purchases"), 201)["target"] == "doc_request"
    assert ok(cv("actor"), 201)["target"] == "actor"
    assert cv("inconnu").status_code == 422
    before = len(ok(client.get(f"{base(o, aid)}/risks"))["risks"])
    res = ok(cv("risk", cycle_key="purchases"), 201)
    risks = ok(client.get(f"{base(o, aid)}/risks"))["risks"]
    assert len(risks) == before + 1  # registre UNIQUE
    r = next(x for x in risks if x["id"] == res["id"])
    assert r["origin"] == "knowledge" and r["status"] == "proposed" and r["inherent_level"] == "not_assessed"
    items = ok(client.get(f"{b}/items", params={"kind": "risk_proposal"}))
    assert items[0]["risk_id"] == res["id"] and items[0]["sources"][0]["id"] == iv["id"]
    # une proposition sans source est refusée
    assert (
        client.post(f"{b}/risk-proposals", json={"author": A, "title": "x", "sources": []}).status_code == 422
    )


def test_observation_divergence_and_corroboration(client: TestClient, ctx: tuple[str, str]) -> None:
    o, aid = ctx
    b = kb(o, aid)
    tpl = ok(client.get(f"{b}/observation-templates"))
    assert "goods_receipt" in tpl["templates"] and "généralise" in tpl["note"]
    ob = post(
        client,
        f"{b}/observations",
        title="Réception",
        template_key="goods_receipt",
        cycle_key="purchases",
        theme_keys=["B6"],
        declared_practice="Le magasinier compare BL et BC.",
        observed_practice="Seul le BL est utilisé.",
        structured={"actor": "magasinier", "document_produced": "BL"},
    )
    assert ob["comparison"] == "insufficient"
    assert (
        client.patch(
            f"{b}/observations/{ob['id']}", json={"author": A, "comparison": "divergence"}
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"{b}/observations/{ob['id']}", json={"author": A, "structured": {"magie": 1}}
        ).status_code
        == 422
    )
    ok(
        client.patch(
            f"{b}/observations/{ob['id']}",
            json={
                "author": A,
                "comparison": "divergence",
                "comparison_note": "Le BC n'a pas été présenté lors de la réception observée.",
            },
        )
    )
    div = ok(client.get(f"{b}/observations/divergences"))
    assert (
        div[0]["declared"].startswith("Le magasinier")
        and div[0]["observed"] == "Seul le BL est utilisé."
        and "généralisable" in div[0]["for_step3"]
    )
    assert next(t for t in ok(client.get(f"{b}/qci-contract"))["themes"] if t["key"] == "B6")[
        "contradictions_open"
    ] == [ob["id"]]
    ok(
        client.patch(
            f"{b}/observations/{ob['id']}", json={"author": A, "comparison": "match", "comparison_note": ""}
        )
    )
    b6 = next(t for t in ok(client.get(f"{b}/qci-contract"))["themes"] if t["key"] == "B6")
    assert b6["answer_state"] == "corroborated" and b6["control_effectiveness"] == "not_assessed"


def test_procedures_rules_versions_and_matrix(client: TestClient, ctx: tuple[str, str]) -> None:
    o, aid = ctx
    b = kb(o, aid)
    actor = post(client, f"{b}/actors", kind="function", name="Responsable achats")
    steps = [
        {"order": 1, "activity": "Demande d'achat", "actor_id": actor["id"]},
        {"order": 2, "activity": "Approbation", "approver": "DG"},
    ]
    p = post(
        client,
        f"{b}/procedures",
        title="Procédure achats",
        cycle_key="purchases",
        status="unwritten",
        steps=steps,
        version="v1",
    )
    assert p["status"] == "unwritten" and [s["order"] for s in p["steps"]] == [1, 2]
    patch = lambda **x: client.patch(f"{b}/procedures/{p['id']}", json={"author": A, **x})  # noqa: E731
    assert (
        patch(rules=[{"kind": "ceiling", "text": "Plafond d'autorisation"}]).status_code == 422
    )  # source obligatoire
    assert patch(rules=[{"kind": "magie", "text": "x", "source": "y"}]).status_code == 422
    assert patch(steps=[{"order": 1, "activity": "a"}, {"order": 1, "activity": "b"}]).status_code == 422
    assert patch(status="inventé").status_code == 422
    assert patch(history=[]).status_code == 422  # l'historique n'est pas modifiable à la main
    r = ok(
        patch(
            rules=[
                {
                    "kind": "ceiling",
                    "text": "Au-delà d'un seuil fixé par la direction, double signature",
                    "value": None,
                    "source": "Entretien DG",
                }
            ],
            version="v2",
            status="partial",
        )
    )
    assert (
        r["rules"][0]["value"] is None and r["history"][0]["version"] == "v1"
    )  # aucun seuil inventé ; version archivée
    r = ok(
        patch(
            matrix=[
                {
                    "step_order": 2,
                    "criterion": "Approbation écrite",
                    "declared": "Oui",
                    "observed": "Non constaté",
                    "outcome": "gap",
                    "explanation": "Une seule observation",
                }
            ]
        )
    )
    res = ok(client.get(f"{b}/procedures"))
    assert res["gaps"][0]["outcome"] == "gap" and "absence de manuel" in res["note"]
    assert patch(matrix=[{"outcome": "bof"}]).status_code == 422


def test_process_map_template_structural_checks_validation_and_versions(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    tpl = ok(client.get(f"{b}/process-templates"))
    assert set(tpl["templates"]) == {
        "purchases",
        "sales",
        "treasury",
        "payroll",
        "taxes",
        "accounting",
        "inventory",
        "fixed_assets",
    }
    p = post(client, f"{b}/processes", title="Cycle achats", template_key="purchases")
    assert len(p["nodes"]) == 16 and all(n["status"] == "planned" for n in p["nodes"])  # modèle ≠ réalité
    # séquences complètes du cahier des charges (LOT 6.7)
    assert {k: len(v) for k, v in tpl["templates"].items()} == {
        "purchases": 16,
        "sales": 10,
        "treasury": 7,
        "payroll": 10,
        "taxes": 9,
        "accounting": 9,
        "inventory": 7,
        "fixed_assets": 9,
    }
    codes = {c["code"] for c in p["checks"]}
    assert {"no_known_owner", "unconfirmed_template"} <= codes
    assert (
        len(p["table"]) == 16 and p["table"][0]["activity"] == "Expression du besoin"
    )  # vue tabulaire du même modèle
    actor = post(client, f"{b}/actors", kind="function", name="Resp. achats")
    nodes = [
        {"id": "a", "label": "Début", "kind": "start", "lane_id": "l1"},
        {"id": "b", "label": "Décision", "kind": "decision", "lane_id": "l1", "category": "validation"},
        {"id": "c", "label": "Oui", "lane_id": "l1", "category": "execution"},
        {"id": "x", "label": "Orpheline", "category": "control"},
    ]
    edges = [
        {"id": "1", "source": "a", "target": "b"},
        {"id": "2", "source": "b", "target": "c"},
        {"id": "3", "source": "c", "target": "zzz"},
    ]
    put = lambda **k: client.put(f"{b}/processes/{p['id']}", json={"author": A, **k})  # noqa: E731
    assert (
        put(
            lanes=[{"id": "l1", "label": "Achats", "actor_id": actor["id"]}],
            nodes=[{"id": "q", "label": "x", "lane_id": "absent"}],
            edges=[],
        ).status_code
        == 422
    )
    assert put(lanes=[], nodes=[{"id": "q", "label": "x", "category": "magie"}], edges=[]).status_code == 422
    g = ok(put(lanes=[{"id": "l1", "label": "Achats", "actor_id": actor["id"]}], nodes=nodes, edges=edges))
    codes = {c["code"] for c in g["checks"]}
    assert {"invalid_connection", "branch_incomplete", "isolated_activity", "no_known_owner"} <= codes
    assert next(c for c in g["checks"] if c["code"] == "no_known_owner")["node_id"] == "x"
    assert (
        client.post(
            f"{b}/processes/{p['id']}/validate",
            json={"author": A, "justification": "Processus relu avec le responsable."},
        ).status_code
        == 422
    )
    fixed = ok(put(edges=edges[:2]))
    assert "invalid_connection" not in {c["code"] for c in fixed["checks"]}
    assert (
        client.post(
            f"{b}/processes/{p['id']}/validate", json={"author": A, "justification": "court"}
        ).status_code
        == 422
    )
    v = post(
        client,
        f"{b}/processes/{p['id']}/validate",
        code=200,
        justification="Processus relu avec le responsable achats.",
    )
    assert v["status"] == "validated" and v["validated_by"] == A
    again = ok(put(title="Cycle achats révisé"))
    assert (
        again["version"] == 2 and again["status"] == "draft" and again["validated_by"] is None
    )  # révision, version archivée
    cmp_ = ok(client.get(f"{b}/processes/{p['id']}/comparison"))
    assert sum(cmp_["counts"].values()) == 4


def test_planning_impact_is_indicative_and_dossier_states_gaps(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    pb, b = base(o, aid), kb(o, aid)
    include(client, pb, "sales")
    ok(
        client.patch(
            f"{pb}/cycles/purchases",
            json={
                "author": A,
                "status": "excluded",
                "justification": "Hors périmètre selon la lettre de mission.",
            },
        )
    )
    cyc = lambda: {c["key"]: c["status"] for c in ok(client.get(f"{pb}/scope"))["cycles"]}  # noqa: E731
    before = cyc()
    post(
        client,
        f"{b}/interviews",
        title="Achats",
        cycle_keys=["purchases"],
        documents_requested=["Manuel des procédures d'achat"],
    )
    imp_ = ok(client.get(f"{b}/planning-impact"))
    assert (
        imp_["cycles_excluded_but_worked"][0]["cycle_key"] == "purchases" and imp_["review_suggested"] is True
    )
    assert "Manuel des procédures d'achat" in imp_["documents_requested_not_in_checklist"]
    assert cyc() == before  # aucune modification du plan
    d = ok(client.get(f"{b}/dossier"))
    assert (
        "Aucun processus cartographié" in d["gaps"]
        and d["counts"]["interviews"] == 1
        and d["themes"]["not_filled"] == 63
    )
    assert "ne conclut ni" in d["note"] and "jamais une réponse négative" in d["note"]
    events = ok(client.get(f"{pb}/events"))["events"]
    assert any(ev["entity"] == "kn_interview" for ev in events)  # modifications journalisées
