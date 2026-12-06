"""Etape II (donnees structurees pour l'etape III) : systemes d'information, responsabilites, delegations, regles, mise en
page des cartographies, couverture du contrat. Garde-fous : aucune valeur inventee, absence d'information ≠ absence de
controle ≠ inefficacite, controles identifies jamais evalues, aucune detection d'incompatibilite."""

from typing import Any

from fastapi.testclient import TestClient

from tests.test_audit_mission import mission
from tests.test_knowledge import kb, post
from tests.test_knowledge_review import ctx, make_process, node, org, put  # noqa: F401,F811
from tests.test_planning import A, ok


def test_system_register_distinguishes_missing_unknown_and_none_declared(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    owner = post(client, f"{b}/actors", kind="function", name="Responsable comptable")
    s = post(
        client,
        f"{b}/systems",
        name="Logiciel comptable",
        kind="accounting",
        business_owner_id=owner["id"],
        technical_owner="Prestataire X",
        access_management="Comptes nominatifs déclarés",
        controls=[{"text": "Blocage des périodes clôturées", "nature": "automatic", "origin": "declared"}],
        user_profiles=[{"profile": "Comptable", "users": 3}],
    )
    assert (
        s["controls_evaluated"] is False
        and "backups" in s["missing"]
        and "business_owner_id" not in s["missing"]
    )
    up = ok(
        client.patch(
            f"{b}/systems/{s['id']}",
            json={
                "author": A,
                "declared_unknown": ["backups"],
                "field_status": {"incidents": "none_declared", "logging": "unverified"},
            },
        )
    )
    assert (
        "backups" not in up["missing"] and "incidents" not in up["missing"] and "logging" in up["missing"]
    )  # inconnu / aucun déclaré ≠ manquant
    assert up["declared_unknown_labels"] == ["Sauvegardes"]
    bad = lambda **x: client.patch(f"{b}/systems/{s['id']}", json={"author": A, **x}).status_code  # noqa: E731
    assert bad(kind="magie") == 422 and bad(controls=[{"text": "x", "nature": "excellent"}]) == 422
    assert bad(interfaces=[{"system_id": s["id"], "direction": "out"}]) == 422  # pas d'auto-interface
    assert bad(declared_unknown=["access_management"]) == 422  # information renseignée ≠ inconnue
    erp = post(
        client,
        f"{b}/systems",
        name="ERP stocks",
        kind="stock",
        interfaces=[{"system_id": s["id"], "direction": "out", "description": "Écritures de stock"}],
    )
    assert erp["interfaces"][0]["system_id"] == s["id"]
    other = mission(client, o, date_from="2024-01-01", date_to="2024-12-31", materiality="100")
    foreign = post(client, kb(o, other) + "/systems", name="Autre")
    assert (
        client.post(
            f"{b}/systems", json={"author": A, "name": "x", "interfaces": [{"system_id": foreign["id"]}]}
        ).status_code
        == 404
    )  # isolation


def test_activity_can_use_several_systems_and_deleted_system_is_a_blocking_error(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    actor, p = make_process(client, b)
    s1 = post(client, f"{b}/systems", name="Compta")
    s2 = post(client, f"{b}/systems", name="Stocks")
    ev = post(client, f"{b}/evidence", source_type="interview", title="CR")
    g = ok(
        put(
            client,
            b,
            p["id"],
            lanes=[],
            nodes=[
                node(
                    "a",
                    "Réception",
                    actor_id=actor["id"],
                    system_ids=[s1["id"], s2["id"]],
                    evidence_ids=[ev["id"]],
                )
            ],
            edges=[],
        )
    )
    assert g["nodes"][0]["system_ids"] == [s1["id"], s2["id"]]
    sv = {x["name"]: x for x in ok(client.get(f"{b}/systems"))["systems"]}
    assert (
        sv["Compta"]["linked_process_ids"] == [p["id"]] and "process_ids" not in sv["Compta"]["missing"]
    )  # lien issu de la cartographie
    assert sv["Compta"]["used_in_activities"][0]["activity"] == "Réception"
    assert (
        put(client, b, p["id"], nodes=[node("a", "Réception", system_ids=["absent"])], edges=[]).status_code
        == 404
    )
    assert client.delete(f"{b}/systems/{s2['id']}", params={"author": A}).status_code == 204
    g = ok(client.get(f"{b}/processes/{p['id']}"))
    assert any(c["code"] == "dangling_reference" and c["severity"] == "error" for c in g["checks"])
    c = ok(client.get(f"{b}/step3/contract"))
    assert [x["name"] for x in c["systems"]] == ["Compta"] and all(
        x["evaluated"] is False for x in c["it_controls"]
    )


def test_responsibility_matrix_is_independent_of_the_diagram_and_handles_shared_temporary_and_multi_function(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    tres = post(client, f"{b}/actors", kind="function", name="Trésorier")
    caiss = post(client, f"{b}/actors", kind="function", name="Caissier")
    pers = post(client, f"{b}/actors", kind="person", name="Cheikh", function_ids=[tres["id"], caiss["id"]])
    assert not ok(client.get(f"{b}/processes"))  # aucune cartographie : la matrice existe quand même
    r1 = post(
        client,
        f"{b}/responsibilities",
        actor_id=tres["id"],
        activity="Rapprochement bancaire",
        category="reconciliation",
        basis="declared",
        cycle_key="treasury",
    )
    post(
        client,
        f"{b}/responsibilities",
        actor_id=caiss["id"],
        activity="Encaissement",
        category="execution",
        basis="observed",
        shared_with=[tres["id"]],
    )
    post(
        client,
        f"{b}/responsibilities",
        actor_id=pers["id"],
        activity="Signature des virements",
        category="authorisation",
        basis="declared",
        valid_from="2025-01-01",
        valid_to="2025-03-31",
        delegated_from_id=tres["id"],
    )
    m = ok(client.get(f"{b}/responsibilities/matrix"))
    assert len(m["rows"]) == 3 and m["incompatibility_detection"].startswith("non développée")
    eff = next(x for x in m["effective_by_person"] if x["person"] == "Cheikh")
    assert set(eff["categories"]) == {"reconciliation", "execution", "authorisation"} and eff[
        "functions"
    ] == ["Trésorier", "Caissier"]
    assert eff["categories"]["reconciliation"] == ["Trésorier"]  # héritée via la fonction, jamais dupliquée
    assert any(r["shared"] for r in m["rows"]) and any(r["valid_to"] == "2025-03-31" for r in m["rows"])
    bad = lambda **x: (
        client.post(
            f"{b}/responsibilities",
            json={"author": A, "actor_id": tres["id"], "activity": "x", "category": "control", **x},
        ).status_code
    )  # noqa: E731
    assert bad(category="magie") == 422 and bad(basis="supposée") == 422
    assert bad(valid_from="2025-05-01", valid_to="2025-01-01") == 422 and bad(valid_from="01/05/2025") == 422
    assert bad(node_id="n1") == 422 and bad(process_id="absent") == 404
    assert (
        client.patch(f"{b}/responsibilities/{r1['id']}", json={"author": A, "basis": "observed"}).status_code
        == 200
    )
    # un processus alimente aussi la matrice (origine « process »)
    _, p = make_process(client, b)
    ok(
        put(
            client,
            b,
            p["id"],
            lanes=[],
            nodes=[
                node("a", "Autorisation", actor_id=tres["id"], category="authorisation", status="observed")
            ],
            edges=[],
        )
    )
    m = ok(client.get(f"{b}/responsibilities/matrix"))
    assert {r["origin"] for r in m["rows"]} == {"table", "process"}


def test_rules_delegations_distinguish_formal_declared_observed_and_never_invent_thresholds(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    daf = post(
        client,
        f"{b}/actors",
        kind="function",
        name="DAF",
        delegations=[
            {
                "scope": "Signature des virements courants",
                "to": "Trésorier",
                "valid_from": "2025-01-01",
                "valid_to": "2025-06-30",
                "basis": "declared",
            }
        ],
    )
    assert (
        client.post(
            f"{b}/actors",
            json={
                "author": A,
                "name": "Z",
                "delegations": [{"scope": "x", "valid_from": "2025-06-01", "valid_to": "2025-01-01"}],
            },
        ).status_code
        == 422
    )
    d = ok(client.get(f"{b}/delegations"))
    assert d[0]["temporary"] is True and d[0]["without_source"] is True and d[0]["holder"] == "DAF"
    pr = post(
        client,
        f"{b}/procedures",
        title="Autorisation des dépenses",
        version="1",
        status="written",
        rules=[
            {
                "kind": "ceiling",
                "text": "Plafond d'autorisation du DAF",
                "value": "5 000 000",
                "currency": "XOF",
                "source": "Manuel §3",
                "authority_id": daf["id"],
                "operation": "Dépense",
                "scope": "Achats de fonctionnement",
                "valid_from": "2024-01-01",
                "exceptions": ["Urgence : accord du DG"],
                "expected_documents": ["Bon de commande signé"],
                "basis": "formal",
            },
            {
                "kind": "validation",
                "text": "La DAF valide aussi par téléphone",
                "source": "Entretien DAF",
                "basis": "declared",
            },
        ],
    )
    rules = ok(client.get(f"{b}/rules"))["rules"]
    assert (
        {r["basis"] for r in rules} == {"formal", "declared"}
        and rules[0]["authority"] == "DAF"
        and rules[0]["procedure_version"] == "1"
    )
    assert rules[1]["value"] is None and rules[1]["currency"] is None  # aucun seuil inventé
    bad = lambda rule: (
        client.patch(f"{b}/procedures/{pr['id']}", json={"author": A, "rules": [rule]}).status_code
    )  # noqa: E731
    assert bad({"kind": "ceiling", "text": "x", "source": "s", "currency": "XOF"}) == 422  # devise sans seuil
    assert bad({"kind": "ceiling", "text": "x", "source": "s", "value": "1", "basis": "rêvée"}) == 422
    assert bad({"kind": "ceiling", "text": "x", "source": "s", "magie": 1}) == 422
    assert bad({"kind": "ceiling", "text": "x", "source": "", "value": "1"}) == 422
    ok(client.patch(f"{b}/procedures/{pr['id']}", json={"author": A, "version": "2"}))
    assert all(
        r["stale_version"] for r in ok(client.get(f"{b}/rules"))["rules"]
    )  # la règle date de la version 1


def test_layout_only_change_does_not_touch_business_data_validation_or_dossier_fingerprint(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    actor, p = make_process(client, b)
    ev = post(client, f"{b}/evidence", source_type="interview", title="CR")
    nodes = [
        node("a", "A", actor_id=actor["id"], evidence_ids=[ev["id"]], x=10, y=20),
        node("b", "B", actor_id=actor["id"], evidence_ids=[ev["id"]], x=200, y=20),
    ]
    edges = [{"id": "1", "source": "a", "target": "b"}]
    ok(put(client, b, p["id"], lanes=[], nodes=nodes, edges=edges))
    post(client, f"{b}/processes/{p['id']}/validate", code=200, justification="Relu avec le responsable.")
    before = ok(client.get(f"{b}/review"))["fingerprint"]
    moved = [{**n, "x": n["x"] + 500, "y": 300} for n in nodes]
    g = ok(put(client, b, p["id"], lanes=[], nodes=moved, edges=edges))
    assert (
        g["status"] == "validated" and g["version"] == 1 and g["validated_by"] == A
    )  # validation et version conservées
    assert [(n["x"], n["y"]) for n in g["nodes"]] == [(510, 300), (700, 300)]  # positions persistées
    assert ok(client.get(f"{b}/review"))["fingerprint"] == before  # le dossier n'est pas invalidé
    assert (
        g["nodes"][0]["evidence_ids"] == [ev["id"]] and g["nodes"][0]["actor_id"] == actor["id"]
    )  # sources et responsabilités conservées
    # un changement de contenu (libellé) archive la version et repasse en brouillon
    g = ok(put(client, b, p["id"], lanes=[], nodes=[{**moved[0], "label": "A bis"}, moved[1]], edges=edges))
    assert g["version"] == 2 and g["status"] == "draft"
    assert ok(client.get(f"{b}/review"))["fingerprint"] != before


def test_step3_coverage_is_structural_and_never_equates_missing_with_negative(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    cov = ok(client.get(f"{b}/step3/coverage"))
    assert set(cov) == {
        "qci",
        "compliance_tests",
        "segregation_of_duties",
        "authorisations",
        "it_controls",
        "change_detection",
    }
    assert cov["qci"]["missing"] == 63 and cov["qci"]["states"]["not_filled"] == 63
    assert cov["compliance_tests"]["evaluated"] == 0 and cov["it_controls"]["evaluated"] == 0
    assert (
        "développée" in cov["segregation_of_duties"]["incompatibility_detection"]
        and "développés" in cov["authorisations"]["conformity_tests"]
    )
    for k in ("qci", "compliance_tests", "segregation_of_duties", "authorisations", "it_controls"):
        assert (
            cov[k]["to_collect_in_step3"]
            and "≠" in cov[k]["legitimate_missing"]
            or "jamais" in cov[k]["legitimate_missing"]
            or "inventé" in cov[k]["legitimate_missing"]
        )
    assert {"systems", "responsibilities", "processes"} <= set(cov["change_detection"]["modules"])


def test_interview_minutes_export_is_per_interview_and_states_unanswered_questions(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    iv: dict[str, Any] = post(
        client,
        f"{b}/interviews",
        title="Entretien trésorerie",
        cycle_keys=["purchases"],
        guide_key="tresorerie",
    )
    q = iv["questions"][0]
    ok(
        client.put(
            f"{b}/interviews/{iv['id']}/questions/{q['id']}",
            json={"author": A, "answer": "Le trésorier tient la caisse.", "answered_by": "Trésorier"},
        )
    )
    r = client.get(f"{b}/interviews/{iv['id']}/minutes.pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    from tests.test_planning import _pdf_text

    txt = " ".join(_pdf_text(r.content).split())
    assert (
        "Compte rendu d'entretien" in txt
        and "Le trésorier tient la caisse." in txt
        and "aucune réponse" in txt
        and "réponse négative" in txt
    )
    assert client.get(f"{b}/interviews/absent/minutes.pdf").status_code == 404


def test_pdf_contains_the_process_diagram_with_conditions_and_loops(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    from app.knowledge import diagram as dg

    o, aid = ctx
    b = kb(o, aid)
    actor, p = make_process(client, b)
    lanes = [{"id": "l", "label": "Magasin", "actor_id": actor["id"]}]
    nodes = [
        node("a", "Réception des marchandises", lane_id="l", actor_id=actor["id"]),
        node("d", "Réception conforme ?", kind="decision", lane_id="l", actor_id=actor["id"]),
        node("e", "Fin", kind="end", category=None, lane_id="l"),
    ]
    edges = [
        {"id": "1", "source": "a", "target": "d"},
        {"id": "2", "source": "d", "target": "a", "label": "non : nouvelle réception"},
        {"id": "3", "source": "d", "target": "e", "label": "oui"},
    ]
    g = ok(put(client, b, p["id"], lanes=lanes, nodes=nodes, edges=edges))
    drws = dg.drawings(g)
    assert drws and drws[0].width > 0
    assert any(
        "nouvelle réception" in getattr(s, "text", "") for s in drws[0].contents
    )  # condition du lien de retour
    from tests.test_planning import _pdf_text

    txt = " ".join(_pdf_text(client.get(f"{b}/export.pdf").content).split())
    assert "Diagramme (segment 1)" in txt and "nouvelle réception" in txt


def test_risk_title_can_be_corrected_by_the_auditor_and_keeps_its_history(
    client: TestClient, ctx: tuple[str, str]
) -> None:
    o, aid = ctx
    b = kb(o, aid)
    iv = post(client, f"{b}/interviews", title="E")
    r = post(
        client,
        f"{b}/risk-proposals",
        title="Quels documents sont produits ?",
        cycle_key="purchases",
        sources=[{"kind": "interview", "id": iv["id"]}],
    )
    up = ok(
        client.patch(
            f"{b}/risks/{r['id']}/assessment",
            json={"author": A, "title": "Absence de bon de réception à la facturation"},
        )
    )
    assert up["title"] == "Absence de bon de réception à la facturation"
    assert any(h["action"] == "update" for h in ok(client.get(f"{b}/risks/{r['id']}/history")))
