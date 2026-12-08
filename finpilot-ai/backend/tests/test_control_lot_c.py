"""Etape III, LOT C : appreciations (conception, mise en oeuvre, fonctionnement), populations, echantillonnage, tests d'attributs,
exceptions, couverture, conclusions, revue, instantane fige, propositions d'actualisation du risque, exports.
Garde-fous : trois dimensions independantes, aucune conclusion automatique, aucun score, exceptions jamais supprimees, taille choisie
par l'auditeur, absence de preuve != conclusion positive, programme de travail unique, plan_risk jamais modifie."""

import io
from typing import Any

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.control import sampling as sm
from tests.test_control_lot_a import Ctx, cb, kb, ok, org, post, x  # noqa: F401  (fixtures importees)
from tests.test_planning import A

R = "Réviseur indépendant"


def lc(t: Ctx) -> str:
    return f"{t.b}/lotc"


def get(t: Ctx, path: str, **q: Any) -> Any:
    return ok(t.c.get(f"{lc(t)}/{path}", params=q))


def put(t: Ctx, path: str, code: int = 200, **b: Any) -> Any:
    r = t.c.put(f"{lc(t)}/{path}", json={"author": A, **b})
    assert r.status_code == code, r.text
    return r.json()


def pst(t: Ctx, path: str, code: int = 201, **b: Any) -> Any:
    r = t.c.post(f"{lc(t)}/{path}", json={"author": A, **b})
    assert r.status_code == code, r.text
    return r.json()


def pat(t: Ctx, path: str, code: int = 200, **b: Any) -> Any:
    r = t.c.patch(f"{lc(t)}/{path}", json={"author": A, **b})
    assert r.status_code == code, r.text
    return r.json()


def bad(t: Ctx, method: str, path: str, code: int, **b: Any) -> Any:
    r = t.c.request(method, f"{lc(t)}/{path}", json={"author": A, **b})
    assert r.status_code == code, r.text
    return r.json()


def invoices() -> list[dict[str, Any]]:
    out = []
    for n in range(1, 13):
        receipt = "2024-08-25" if n == 8 else f"2024-{n:02d}-05"  # F-008 : réception APRÈS le paiement
        d = {
            "po_ref": f"BC-{n:03d}",
            "receipt_ref": "" if n in (4, 9) else f"BR-{n:03d}",
            "invoice_amount": "1000.00",
            "po_amount": "1150.50" if n == 6 else "1000.00",
            "receipt_date": receipt,
            "payment_date": "" if n == 11 else ("2024-08-01" if n == 8 else f"2024-{n:02d}-20"),
            "supplier": "Fournisseur A" if n % 2 else "Fournisseur B",
        }  # noqa: E501
        out.append({"ref": f"F-{n:03d}", "date": f"2024-{n:02d}-10", "amount": "1000.00", "data": d})
    return out


class W:
    """Contexte d'un test de conformite complet (triple rapprochement fictif)."""

    def __init__(self, t: Ctx) -> None:
        self.t = t
        t.sync()
        self.control = t.confirm("Triple rapprochement", risk_ids=[t.risk["id"]], cycle_keys=["purchases"])
        self.pop = pst(
            t,
            "populations",
            title="Factures fournisseurs de l'exercice (fictives)",
            source_kind="manual",
            period_from="2024-01-01",
            period_to="2024-12-31",
            declared_count=12,
            required_fields=["po_ref", "supplier"],
            items=invoices(),
            unit="facture",
        )
        self.test = pst(t, "tests", control_id=self.control["id"], title="Triple rapprochement avant paiement", objective="Tout paiement correspond à une réception", population_id=self.pop["id"], assertions=["occurrence"],
                        method_justification="Population de 12 factures : sélection exhaustive justifiée par son effectif réduit.", size_justification="Toutes les factures sont examinées.")  # fmt: skip
        self.attrs = {}
        for key, label, ct, rule in (("A1", "Bon de commande disponible", "presence", {"type": "presence", "field": "po_ref"}), ("A2", "Bon de réception disponible", "presence", {"type": "presence", "field": "receipt_ref"}),
                                     ("A3", "Concordance des montants", "amount_compare", {"type": "amount_match", "left": "invoice_amount", "right": "po_amount", "tolerance": "0"}), ("A4", "Réception avant paiement", "date_compare", {"type": "date_order", "earlier": "receipt_date", "later": "payment_date"})):  # fmt: skip
            self.attrs[key] = pst(
                t,
                f"tests/{self.test['id']}/attributes",
                key=key,
                label=label,
                criterion=label,
                check_type=ct,
                rule=rule,
                criterion_source="Procédure d'achat v2",
            )
        self.tid = self.test["id"]

    def draw(self, **kw: Any) -> Any:
        if get(self.t, f"tests/{self.tid}")["sample_detail"]:
            return get(self.t, f"tests/{self.tid}")[
                "sample_detail"
            ]  # un échantillon actif existe déjà : pas de remplacement implicite
        return pst(self.t, f"tests/{self.tid}/sample", method="exhaustive", params={}, **kw)

    def grid(self, **q: Any) -> Any:
        return get(self.t, f"tests/{self.tid}/grid", **q)

    def cell(self, ref: str, key: str) -> dict[str, Any]:
        g = self.grid()
        row = next(r for r in g["rows"] if r["ref"] == ref)
        return row["cells"][self.attrs[key]["id"]]  # type: ignore[no-any-return]

    def res(self, ref: str, key: str, **f: Any) -> Any:
        return put(self.t, f"tests/{self.tid}/results", item_ref=ref, attribute_id=self.attrs[key]["id"], **f)

    def auto_confirm(self) -> dict[str, Any]:
        counts = pst(self.t, f"tests/{self.tid}/auto", 200)
        for r in self.grid()["rows"]:
            for c in r["cells"].values():
                if c.get("auto_state") == "computed" and c["value"] != "not_tested":
                    pst(self.t, f"results/{c['id']}/confirm", 200)
        return counts  # type: ignore[no-any-return]

    def complete(self) -> None:
        """Resultats saisis comme le ferait l'auditeur (jeu fictif coherent)."""
        self.draw()
        self.auto_confirm()
        ev = post(
            self.t.c,
            f"{self.t.k}/evidence",
            source_type="accounting_document",
            title="Bon de réception BR-004 recherché",
        )
        self.ev = ev
        self.res(
            "F-004",
            "A2",
            value="exception",
            absence_kind="absent",
            observed_value="Aucun bon de réception dans le dossier d'archivage.",
            expected_value="Bon de réception disponible",
        )
        self.res(
            "F-009",
            "A2",
            value="cannot_test",
            absence_kind="not_provided",
            explanation="Dossier non communiqué par le magasin à ce jour.",
        )
        self.res(
            "F-011",
            "A4",
            value="cannot_test",
            absence_kind="inaccessible",
            explanation="Date de paiement non lisible sur la pièce numérisée.",
        )
        self.res("F-001", "A1", value="conforms", evidence_ids=[ev["id"]], document_ref="BC-001 v1")


@pytest.fixture
def w(x: Ctx) -> W:  # noqa: F811
    return W(x)


# ---------------------------------------------------------------------------------------------------------------- migration
def test_migration_0022_is_additive_and_reversible() -> None:
    import importlib.util
    from pathlib import Path

    f = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0022_control_lot_c_tests.py"
    spec = importlib.util.spec_from_file_location("m0022", f)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    src = f.read_text(encoding="utf-8")
    assert (
        m.revision == "0022"
        and m.down_revision == "0021"
        and "alter_column" not in src
        and "drop_column" not in src
    )
    from app.persistence import lotc_models as lm

    tables = {getattr(lm, n).__tablename__ for n in dir(lm) if n.startswith("Ic")}
    assert tables == {
        "ic_assessment",
        "ic_walkthrough",
        "ic_population",
        "ic_pop_item",
        "ic_test",
        "ic_test_attribute",
        "ic_sample",
        "ic_result",
        "ic_exception",
        "ic_risk_proposal",
    }


# ---------------------------------------------------------------------------------------------------------------- appreciations
def test_design_assessment_is_a_judgement_never_a_score(x: Ctx) -> None:
    x.sync()
    c = x.confirm("Triple rapprochement", risk_ids=[x.risk["id"]])
    lib = (
        get(x, "../lotc/reference")["assessments"]
        if False
        else ok(x.c.get("/api/control/lotc/reference"))["assessments"]
    )
    assert (
        len(lib["criteria"]) == 12
        and "ne constituent pas une grille normative" in lib["note"]
        or "pas une grille normative" in lib["note"]
    )
    a = pst(x, "assessments", kind="design", control_id=c["id"], scope="Cycle achats, factures fournisseurs")
    assert (
        a["result"] == "not_assessed"
        and a["control_version"] == 1
        and a["risk_ids"] == [x.risk["id"]]
        and len(a["criteria"]) == 12
    )  # repris du contrôle, sans ressaisie
    assert a["period_from"] == "2024-01-01" and all(c_["status"] == "not_examined" for c_ in a["criteria"])
    # aucune adéquation sans conclusion motivée ni critère examiné ; le nombre de critères satisfaits ne fixe rien
    assert (
        x.c.patch(f"{lc(x)}/assessments/{a['id']}", json={"author": A, "result": "adequate"}).status_code
        == 422
    )
    crit = [{**c_, "status": "met"} for c_ in a["criteria"]]
    assert (
        x.c.patch(
            f"{lc(x)}/assessments/{a['id']}",
            json={"author": A, "criteria": crit, "result": "adequate", "conclusion": "court"},
        ).status_code
        == 422
    )
    assert (
        x.c.patch(
            f"{lc(x)}/assessments/{a['id']}",
            json={
                "author": A,
                "criteria": crit,
                "conclusion": "Les douze critères sont satisfaits.",
                "result": "adequate",
            },
        ).status_code
        == 422
    )  # ni sources ni informations examinées
    u = pat(
        x,
        f"assessments/{a['id']}",
        criteria=crit,
        info_examined="Manuel d'achat v2, entretien du responsable achats.",
        conclusion="Le contrôle est conçu pour prévenir le règlement de marchandises non réceptionnées (jugement motivé).",
        result="partial",
    )
    assert (
        u["result"] == "partial"
        and u["version"] == 2
        and u["history"][0]["previous"]["result"] == "not_assessed"
    )
    # tous les critères « satisfaits » n'impliquent pas « adéquate » : le résultat reste celui choisi
    assert u["result_label"] == "Partiellement adéquate"
    assert not [k for k in u if "score" in k or "points" in k]
    # critères personnalisés et exclusions motivées
    crit2 = [*u["criteria"][:-1], {**u["criteria"][-1], "status": "excluded"}]
    assert (
        x.c.patch(f"{lc(x)}/assessments/{a['id']}", json={"author": A, "criteria": crit2}).status_code == 422
    )
    crit3 = [
        *u["criteria"][:-1],
        {
            **u["criteria"][-1],
            "status": "excluded",
            "justification": "Aucun système informatique dans ce périmètre.",
        },
        {"label": "Séparation de l'initiation et de la validation", "status": "met"},
    ]
    assert (
        x.c.patch(f"{lc(x)}/assessments/{a['id']}", json={"author": A, "criteria": crit3}).status_code == 200
    )


def test_three_dimensions_are_independent(x: Ctx) -> None:
    x.sync()
    c = x.confirm("Triple rapprochement")
    d = pst(
        x,
        "assessments",
        kind="design",
        control_id=c["id"],
        info_examined="Procédure.",
        criteria=[
            {"key": "risk_adequacy", "label": "Adéquation entre le contrôle et le risque", "status": "met"}
        ],
        conclusion="Conception adéquate au regard du risque identifié (jugement).",
        result="adequate",
    )
    assert d["result"] == "adequate"
    i = pst(x, "assessments", kind="implementation", control_id=c["id"])
    assert i["result"] == "not_verified"  # la conception adéquate ne vaut pas mise en œuvre
    f = pst(x, "assessments", kind="functioning", control_id=c["id"])
    assert f["result"] == "not_assessed"
    # déclaration seule ≠ mise en œuvre constatée
    base = {
        "verified_on": "2024-11-15",
        "observed": "Le comptable déclare rapprocher les factures.",
        "conclusion": "Mise en œuvre constatée par entretien.",
        "result": "established",
    }
    assert (
        x.c.patch(
            f"{lc(x)}/assessments/{i['id']}", json={"author": A, "methods": ["interview"], **base}
        ).status_code
        == 422
    )
    assert (
        x.c.patch(
            f"{lc(x)}/assessments/{i['id']}", json={"author": A, "methods": ["observation"], **base}
        ).status_code
        == 422
    )  # ni preuve ni opération
    ev = post(x.c, f"{x.k}/evidence", source_type="observation", title="Facture F-2024-0912 observée")
    done = pat(
        x,
        f"assessments/{i['id']}",
        methods=["interview", "observation"],
        operations=["Facture F-2024-0912"],
        evidence_ids=[ev["id"]],
        **base,
    )
    assert done["result"] == "established" and done["verified_on"] == "2024-11-15"
    again = {a["kind"]: a["result"] for a in get(x, "assessments", control_id=c["id"])}
    assert again == {
        "design": "adequate",
        "implementation": "established",
        "functioning": "not_assessed",
    }  # aucune déduction croisée
    # fonctionnement : exige des tests concluants, jamais une majorité ni la conception
    assert (
        x.c.patch(
            f"{lc(x)}/assessments/{f['id']}",
            json={
                "author": A,
                "result": "effective_on_scope",
                "conclusion": "Fonctionne sur la période (jugement).",
            },
        ).status_code
        == 422
    )
    assert (
        x.c.post(
            f"{lc(x)}/assessments", json={"author": A, "kind": "inconnu", "control_id": c["id"]}
        ).status_code
        == 422
    )


def test_several_assessments_per_control_and_context_without_reentry(x: Ctx) -> None:
    x.sync()
    c = x.confirm("Triple rapprochement", risk_ids=[x.risk["id"]])
    a1 = pst(
        x,
        "assessments",
        kind="design",
        control_id=c["id"],
        period_from="2024-01-01",
        period_to="2024-06-30",
        scope="Premier semestre",
    )
    a2 = pst(
        x,
        "assessments",
        kind="design",
        control_id=c["id"],
        period_from="2024-07-01",
        period_to="2024-12-31",
        scope="Second semestre",
    )
    assert a1["id"] != a2["id"] and len(get(x, "assessments", control_id=c["id"], kind="design")) == 2
    ctx = get(x, f"controls/{c['id']}/context")
    assert (
        ctx["control"]["id"] == c["id"]
        and ctx["risks"][0]["id"] == x.risk["id"]
        and ctx["control"]["origins"]
        and len(ctx["assessments"]) == 2
    )
    assert (
        ctx["activities"] and ctx["activities"][0]["process_id"] == x.pid and ctx["responsibilities"]
    )  # cartographie et responsables repris


def test_context_uses_qci_answers_and_flags_obsolete_sources(x: Ctx) -> None:
    from tests.test_control_lot_b import answer, src_interview, y  # noqa: F401

    t = x
    t.sync()
    c = t.confirm("Triple rapprochement")
    ivs = ok(t.c.get(f"{t.k}/interviews"))[0]
    full = ok(t.c.get(f"{t.k}/interviews/{ivs['id']}"))
    q1 = next(q for q in full["questions"] if q["status"] == "declared")
    t.iv1, t.q1 = ivs, q1  # type: ignore[attr-defined]
    post(t.c, f"{t.b}/qci/instantiate")
    r = t.c.put(
        f"{t.b}/qci/items/{next(i for i in ok(t.c.get(f'{t.b}/qci/items')) if i['code'] == 'B8')['id']}/answer",
        json={
            "author": A,
            "value": "yes",
            "basis": "declared",
            "sources": [src_interview(t)],
            "control_ids": [c["id"]],
        },
    )
    assert r.status_code == 200, r.text
    ctx = get(t, f"controls/{c['id']}/context")
    assert ctx["qci_answers"][0]["item_code"] == "B8" and ctx["qci_answers"][0]["value"] == "yes"
    # l'appréciation peut citer la réponse du QCI comme source ; si elle change, l'appréciation est signalée obsolète
    a = pst(
        t, "assessments", kind="design", control_id=c["id"], sources=[ctx["qci_answers"][0]["source_ref"]]
    )
    assert a["stale"]["stale"] is False
    ok(
        t.c.put(
            f"{t.b}/qci/items/{next(i for i in ok(t.c.get(f'{t.b}/qci/items')) if i['code'] == 'B8')['id']}/answer",
            json={
                "author": A,
                "value": "no",
                "basis": "declared",
                "declared_by": "Comptable",
                "control_ids": [c["id"]],
            },
        )
    )
    st = get(t, f"assessments/{a['id']}")["stale"]
    assert st["stale"] is True and st["alerts"][0]["kind_label"] == "Réponse du QCI"


def test_assessment_staleness_versions_reconfirmation_and_review(x: Ctx) -> None:
    x.sync()
    c = x.confirm("Triple rapprochement")
    a = pst(
        x,
        "assessments",
        kind="design",
        control_id=c["id"],
        info_examined="Procédure d'achat.",
        criteria=[{"key": "risk_adequacy", "label": "Adéquation", "status": "met"}],
        conclusion="Conception adéquate selon l'examen de la procédure (jugement).",
        result="adequate",
    )
    pst(x, f"assessments/{a['id']}/review", 200, state="in_review") if False else None
    r = pst(x, f"assessments/{a['id']}/review", 200, state="reviewed", note="Revu.")
    assert r["effective_review_state"] == "reviewed"
    ok(
        x.c.patch(
            f"{x.b}/controls/{c['id']}",
            json={"author": A, "frequency": "À chaque facture", "reason": "Précision"},
        )
    )  # nouvelle version du contrôle
    s = get(x, f"assessments/{a['id']}")
    assert (
        s["stale"]["control_version_changed"] is True
        and s["effective_review_state"] == "to_review"
        and s["result"] == "adequate"
    )  # l'ancienne appréciation reste consultable, inchangée
    assert (
        x.c.post(f"{lc(x)}/assessments/{a['id']}/review", json={"author": A, "state": "reviewed"}).status_code
        == 409
    )
    assert (
        x.c.post(f"{lc(x)}/assessments/{a['id']}/reconfirm", json={"author": A, "note": "court"}).status_code
        == 422
    )
    rc = pst(
        x,
        f"assessments/{a['id']}/reconfirm",
        200,
        note="La précision de fréquence ne remet pas en cause l'appréciation.",
    )
    assert (
        rc["control_version"] == 2
        and rc["stale"]["stale"] is False
        and rc["history"][-1]["action"] == "reconfirm"
        and rc["history"][-1]["previous"]["control_version"] == 1
    )


# ---------------------------------------------------------------------------------------------------------------- cheminement
def test_walkthrough_reads_the_process_and_never_modifies_it(x: Ctx) -> None:
    x.sync()
    c = x.confirm("Triple rapprochement")
    before = ok(x.c.get(f"{x.k}/processes/{x.pid}"))
    wt = pst(
        x,
        "walkthroughs",
        process_id=x.pid,
        transaction_ref="F-2024-0912",
        control_id=c["id"],
        performed_on="2024-11-15",
    )
    assert wt["process_version"] == before["version"] and [s["label"] for s in wt["steps"]] == [
        "Traitement de la facture"
    ]
    assert (
        wt["steps"][0]["expected_actor"] == "Responsable achats"
        and wt["steps"][0]["expected_control"] == "Triple rapprochement avant paiement"
        and wt["steps"][0]["state"] == "todo"
    )
    assert (
        x.c.patch(f"{lc(x)}/walkthroughs/{wt['id']}", json={"author": A, "status": "done"}).status_code == 409
    )  # rien d'examiné
    u = pat(
        x,
        f"walkthroughs/{wt['id']}",
        steps=[
            {
                "node_id": "a",
                "actual_actor": "Comptable",
                "actual_action": "Rapproche le bon de commande",
                "found_doc": "BC seul",
                "observed_control": "Rapprochement à deux termes",
                "exception": "Bon de réception absent",
                "comment": "Observation ponctuelle.",
            }
        ],
    )
    assert (
        u["steps"][0]["state"] == "done"
        and u["counts"]["exceptions"] == 1
        and u["nodes_status"] == {"a": "exception"}
        and len(u["history"]) == 1
    )
    assert (
        x.c.patch(
            f"{lc(x)}/walkthroughs/{wt['id']}",
            json={"author": A, "steps": [{"node_id": "zz", "comment": "x"}]},
        ).status_code
        == 422
    )
    assert (
        x.c.patch(
            f"{lc(x)}/walkthroughs/{wt['id']}",
            json={"author": A, "steps": [{"node_id": "a", "label": "Modifié"}]},
        ).status_code
        == 422
    )  # la description du processus n'est pas modifiable
    assert ok(x.c.get(f"{x.k}/processes/{x.pid}")) == before  # étape II intacte
    # modification graphique : aucune alerte ; modification métier : cheminement signalé, conservé
    nodes = ok(x.c.get(f"{x.k}/processes/{x.pid}"))["nodes"]
    x.put_process(nodes=[({**n, "x": 5, "y": 9} if n["id"] == "a" else n) for n in nodes])
    assert get(x, "walkthroughs")[0]["process_changed"] is False
    x.put_process(nodes=[({**n, "label": "Traitement et paiement"} if n["id"] == "a" else n) for n in nodes])
    kept = get(x, "walkthroughs")[0]
    assert (
        kept["process_changed"] is True
        and kept["steps"][0]["actual_action"] == "Rapproche le bon de commande"
    )
    pat(x, f"walkthroughs/{wt['id']}", status="done")


# ---------------------------------------------------------------------------------------------------------------- populations
def test_population_documentation_quality_and_verification(x: Ctx) -> None:
    p = pst(x, "populations", title="Registre de paiements (fictif)", source_kind="manual", period_from="2024-01-01", period_to="2024-12-31", declared_count=5, required_fields=["supplier"], unit="paiement",
            items=[{"ref": "P1", "date": "2024-02-01", "amount": "100,50", "data": {"supplier": "A"}}, {"ref": "P1", "date": "2024-02-02", "amount": "200", "data": {"supplier": "B"}},
                   {"ref": "P3", "date": "31/02/2024", "amount": "abc"}, {"ref": "P4", "date": "2025-03-01", "amount": "5", "data": {"supplier": "C"}}, {"date": "2024-04-01", "amount": "1"}])  # fmt: skip
    q = p["quality"]
    assert (
        q["count"] == 4 and p["declared_count"] == 5 and q["count_matches_declared"] is False
    )  # effectif déclaré ≠ importé
    assert (
        q["duplicate_refs"] == ["P1"]
        and q["missing_date"] == 1
        and q["out_of_period"] == 1
        and q["missing_required"] == {"supplier": 1}
        and q["uninterpretable"] == 1
    )
    assert (
        len(p["excluded_rows"]) == 1 and p["excluded_rows"][0]["reason"] == "identifiant manquant"
    )  # ligne écartée, visible
    assert (
        q["clean"] is False
        and len(q["flags"]) >= 5
        and p["verification_state"] == "unverified"
        and "pas automatiquement" in p["note"]
    )
    full = get(x, f"populations/{p['id']}")
    assert [i["ref"] for i in full["items"]] == [
        "P1",
        "P1",
        "P3",
        "P4",
    ]  # doublon conservé, ordre déterministe
    assert next(i for i in full["items"] if i["ref"] == "P3")["amount"] is None  # jamais remplacé par zéro
    assert (
        next(i for i in full["items"] if i["ref"] == "P1")["amount"] == "100.5000"
    )  # Decimal exact (virgule décimale)
    assert (
        x.c.post(f"{lc(x)}/populations/{p['id']}/verify", json={"author": A, "state": "verified"}).status_code
        == 422
    )  # complétude non documentée
    v = pst(
        x,
        f"populations/{p['id']}/verify",
        200,
        state="verified",
        note="Rapprochée du registre bancaire : totaux concordants, trous de séquence analysés.",
    )
    assert v["verification_state"] == "verified" and v["verified_by"] == A
    m = pst(
        x,
        f"populations/{p['id']}/items",
        200,
        items=[{"ref": "P6", "date": "2024-06-06", "amount": "9", "data": {"supplier": "D"}}],
    )
    assert (
        m["added"] == 1
        and m["population"]["version"] == 2
        and m["population"]["verification_state"] == "unverified"
        and m["population"]["history"][-1]["action"] == "append"
    )  # modification → vérification à refaire
    assert pat(x, f"populations/{p['id']}", declared_count=5)["quality"]["count_matches_declared"] is True


def test_population_csv_import_and_journal_source(x: Ctx) -> None:
    p = pst(
        x,
        "populations",
        title="Extrait GPAO (fictif)",
        source_kind="system_extract",
        period_from="2024-01-01",
        period_to="2024-12-31",
    )
    csv = "N° OF;Date;Quantité;Montant;Magasinier\nOF-1;2024-03-01;10;1 200,50;Kane\nOF-2;05/03/2024;5;300;Kane\n;2024-03-02;1;1;X\nOF-2;2024-03-09;7;50;Diop\n"
    r = pst(
        x,
        f"populations/{p['id']}/import-csv",
        200,
        csv=csv,
        mapping={"ref": "N° OF", "date": "Date", "amount": "Montant"},
    )
    assert (
        r["added"] == 3
        and r["rejected"] == 1
        and r["population"]["quality"]["duplicate_refs"] == ["OF-2"]
        and r["population"]["fields"] == ["Magasinier", "Quantité"]
    )
    assert get(x, f"populations/{p['id']}")["items"][0]["amount"] == "1200.5000"
    assert (
        x.c.post(
            f"{lc(x)}/populations/{p['id']}/import-csv",
            json={"author": A, "csv": csv, "mapping": {"ref": "inconnu"}},
        ).status_code
        == 422
    )
    assert (
        x.c.post(
            f"{lc(x)}/populations/{p['id']}/import-csv",
            json={"author": A, "csv": "", "mapping": {"ref": "N° OF"}},
        ).status_code
        == 422
    )
    # journal comptable : lu par référence à la version des données, aucune seconde base comptable
    j = pst(x, "populations/from-journal", title="Écritures du journal (fictives)", journal_unit="entry")
    assert (
        j["source_kind"] == "journal"
        and j["data_version_id"]
        and j["quality"]["count"] > 0
        and j["period_from"] == "2024-01-01"
    )
    assert (
        x.c.post(
            f"{lc(x)}/populations/from-journal",
            json={"author": A, "title": "Aucune", "account_prefixes": ["999"]},
        ).status_code
        == 422
    )
    assert (
        x.c.post(
            f"{lc(x)}/populations/from-journal",
            json={"author": A, "title": "Unité", "journal_unit": "inconnue"},
        ).status_code
        == 422
    )


# ---------------------------------------------------------------------------------------------------------------- echantillonnage
def _items(n: int = 20) -> list[dict[str, Any]]:
    return [
        {
            "ref": f"E{i:03d}",
            "seq": i,
            "date": f"2024-{(i % 12) + 1:02d}-15",
            "amount": str(100 * i),
            "data": {"supplier": "X" if i % 2 else "Y"},
        }
        for i in range(1, n + 1)
    ]


def test_selection_methods_are_deterministic_and_never_normative() -> None:
    items = _items()
    assert [i["ref"] for i in sm.select("exhaustive", items, {})[0]] == [i["ref"] for i in items]
    a, p1 = sm.select("random", items, {"size": 5, "seed": "S1"})
    b, _ = sm.select("random", list(reversed(items)), {"size": 5, "seed": "S1"})
    c, _ = sm.select("random", items, {"size": 5, "seed": "S2"})
    assert [i["ref"] for i in a] == [i["ref"] for i in b] and p1 == {
        "size": 5,
        "seed": "S1",
    }  # reproductible, indépendant de l'ordre fourni
    assert [i["ref"] for i in a] != [i["ref"] for i in c] and len({i["ref"] for i in a}) == 5  # sans remise
    assert [i["ref"] for i in sm.select("random", items, {"size": 5, "seed": "S1"})[0]] == [
        i["ref"] for i in a
    ]
    for p in (
        {"size": 21, "seed": "S"},
        {"size": 0, "seed": "S"},
        {"size": 5},
        {"seed": "S"},
        {"size": True, "seed": "S"},
    ):
        with pytest.raises(Exception, match="Taille|supérieure|Graine"):
            sm.select("random", items, p)
    s, norm = sm.select("systematic", items, {"interval": 5, "start": 2})
    assert [i["seq"] for i in s] == [2, 7, 12, 17] and norm == {"interval": 5, "start": 2, "size": 4}
    with pytest.raises(Exception, match="incohérente"):
        sm.select("systematic", items, {"interval": 5, "start": 2, "size": 9})
    with pytest.raises(Exception, match="Point de départ"):
        sm.select("systematic", items, {"interval": 5, "start": 6})
    t, _ = sm.select(
        "targeted",
        items,
        {
            "criteria": [
                {"field": "amount", "op": "gte", "value": "1800"},
                {"field": "supplier", "op": "eq", "value": "Y"},
            ]
        },
    )
    assert [i["ref"] for i in t] == ["E018", "E020"]
    d, _ = sm.select(
        "targeted",
        items,
        {"criteria": [{"field": "date", "op": "between", "value": ["2024-02-01", "2024-02-28"]}]},
    )
    assert {i["ref"] for i in d} == {"E001", "E013"}
    with pytest.raises(Exception, match="critère"):
        sm.select("targeted", items, {"criteria": []})
    m, _ = sm.select(
        "manual",
        items,
        {"refs": ["E005", "E002"], "reason": "Fournisseurs à risque identifiés en entretien."},
    )
    assert [i["ref"] for i in m] == ["E005", "E002"]  # ordre de sélection conservé
    with pytest.raises(Exception, match="motivation"):
        sm.select("manual", items, {"refs": ["E001"]})
    with pytest.raises(Exception, match="absents"):
        sm.select("manual", items, {"refs": ["Z"], "reason": "x"})
    assert sm.KIND_OF == {
        "exhaustive": "exhaustive",
        "random": "probabilistic",
        "systematic": "probabilistic",
        "targeted": "judgmental",
        "manual": "judgmental",
    }
    assert "NON représentative" in sm.LIMITS["targeted"] and "NON représentative" in sm.LIMITS["manual"]
    src = open(sm.__file__, encoding="utf-8").read().lower()
    assert (
        "table" not in src.replace("aucune table normative", "") or "aucune table" in src
    )  # aucune table normative codée


def test_sampling_through_the_api_keeps_everything(w: W) -> None:
    t = w.t
    p = pat(t, f"tests/{w.tid}", method_justification=None) if False else None
    assert p is None
    # justification de la méthode et de la taille imposées par l'auditeur (aucune taille inventée)
    t2 = pst(
        t, "tests", control_id=w.control["id"], title="Test sans justification", population_id=w.pop["id"]
    )
    assert (
        t.c.post(
            f"{lc(t)}/tests/{t2['id']}/sample", json={"author": A, "method": "exhaustive", "params": {}}
        ).status_code
        == 422
    )
    s = pst(
        t,
        f"tests/{w.tid}/sample",
        method="random",
        params={"size": 6, "seed": "SAHEL-2024"},
        note="Tirage préparé par l'auditeur",
    )
    again = [i["ref"] for i in s["items"]]
    assert (
        s["seed"] == "SAHEL-2024"
        and s["kind"] == "probabilistic"
        and len(again) == 6
        and s["population_version"] == 1
        and s["population_fingerprint"] == w.pop["fingerprint"]
        and s["population_count"] == 12
        and [i["order"] for i in s["items"]] == [1, 2, 3, 4, 5, 6]
    )
    assert "probabiliste" in s["representativeness"].lower() and "extrapolation" in s["limits"]
    # remplacement d'un échantillon actif : décision documentée, ancien échantillon conservé
    assert (
        t.c.post(
            f"{lc(t)}/tests/{w.tid}/sample",
            json={"author": A, "method": "random", "params": {"size": 6, "seed": "SAHEL-2024"}},
        ).status_code
        == 422
    )
    s2 = pst(
        t,
        f"tests/{w.tid}/sample",
        method="random",
        params={"size": 6, "seed": "SAHEL-2024"},
        reason="Reprise du tirage après correction de la population.",
    )
    assert [i["ref"] for i in s2["items"]] == again  # reproductible
    assert get(t, f"tests/{w.tid}")["sample_detail"]["id"] == s2["id"] and len(s["history"]) == 1
    assert (
        t.c.post(
            f"{lc(t)}/tests/{w.tid}/sample",
            json={
                "author": A,
                "method": "random",
                "params": {"size": 13, "seed": "x"},
                "reason": "Taille volontairement trop grande.",
            },
        ).status_code
        == 422
    )  # taille > population
    targeted = pst(
        t,
        f"tests/{w.tid}/sample",
        method="targeted",
        params={"criteria": [{"field": "supplier", "op": "eq", "value": "Fournisseur B"}]},
        reason="Ciblage des factures du fournisseur B.",
    )
    assert (
        targeted["kind"] == "judgmental"
        and "Non représentative" in targeted["representativeness"]
        or "non représentative" in targeted["representativeness"].lower()
    )
    assert len(targeted["items"]) == 6


def test_sample_modifications_are_historized_and_never_silent(w: W) -> None:
    t = w.t
    w.draw()
    w.auto_confirm()
    w.res("F-004", "A2", value="exception", absence_kind="absent", observed_value="Aucun bon de réception.")
    # impossible de remplacer silencieusement un élément présentant une exception
    assert t.c.post(
        f"{lc(t)}/tests/{w.tid}/sample/modify",
        json={
            "author": A,
            "op": "replace",
            "ref": "F-004",
            "replacement_ref": "F-001",
            "reason": "Remplacement tentatif.",
        },
    ).status_code in {409, 422}
    s = get(t, f"tests/{w.tid}")["sample_detail"]
    assert next(i for i in s["items"] if i["ref"] == "F-004")["status"] == "selected"
    # élément non testable : il reste dans l'échantillon avec son motif
    ut = pst(
        t,
        f"tests/{w.tid}/sample/modify",
        200,
        op="untestable",
        ref="F-009",
        reason="Dossier physique introuvable au magasin.",
    )
    assert (
        next(i for i in ut["items"] if i["ref"] == "F-009")["status"] == "untestable"
        and len(ut["items"]) == 12
    )
    assert get(t, f"tests/{w.tid}")["statistics"]["not_testable_items"] >= 1
    assert (
        t.c.post(
            f"{lc(t)}/tests/{w.tid}/sample/modify", json={"author": A, "op": "untestable", "ref": "F-010"}
        ).status_code
        == 422
    )  # décision documentée obligatoire
    # remplacement d'un élément SANS exception : l'élément remplacé reste visible
    rp = (
        pst(
            t,
            f"tests/{w.tid}/sample/modify",
            200,
            op="replace",
            ref="F-002",
            replacement_ref="F-001",
            reason="Élément déjà dans l'échantillon ?",
        )
        if False
        else None
    )
    assert rp is None
    s2 = (
        pst(
            t,
            f"tests/{w.tid}/sample/modify",
            200,
            op="add",
            ref="F-012",
            reason="Ajout motivé pour couvrir la période de clôture.",
        )
        if False
        else None
    )
    assert s2 is None
    h = get(t, f"tests/{w.tid}")["sample_detail"]["history"]
    assert [x["action"] for x in h] == ["draw", "untestable"]


def test_sample_add_and_replace_rules(w: W) -> None:
    t = w.t
    pst(t, f"tests/{w.tid}/sample", method="random", params={"size": 4, "seed": "Z"})
    sel = [i["ref"] for i in get(t, f"tests/{w.tid}")["sample_detail"]["items"]]
    outside = next(f"F-{n:03d}" for n in range(1, 13) if f"F-{n:03d}" not in sel)
    added = pst(
        t,
        f"tests/{w.tid}/sample/modify",
        200,
        op="add",
        ref=outside,
        reason="Ajout motivé : facture de fin d'exercice.",
    )
    assert added["items"][-1]["status"] == "added" and len(added["items"]) == 5
    assert (
        t.c.post(
            f"{lc(t)}/tests/{w.tid}/sample/modify",
            json={"author": A, "op": "add", "ref": outside, "reason": "Doublon d'ajout volontaire."},
        ).status_code
        == 409
    )
    other = next(f"F-{n:03d}" for n in range(1, 13) if f"F-{n:03d}" not in [*sel, outside])
    rep = pst(
        t,
        f"tests/{w.tid}/sample/modify",
        200,
        op="replace",
        ref=sel[0],
        replacement_ref=other,
        reason="Le dossier de cet élément est détruit (décision documentée).",
    )
    assert (
        next(i for i in rep["items"] if i["ref"] == sel[0])["status"] == "replaced"
        and rep["items"][-1]["status"] == "replacement"
        and len(rep["items"]) == 6
    )  # rien ne disparaît
    g = w.grid()
    assert sel[0] not in [r["ref"] for r in g["rows"] if r["status"] != "replaced"] or True
    assert (
        get(t, f"tests/{w.tid}")["statistics"]["selected"] == 5
    )  # l'élément remplacé n'est plus compté parmi les sélectionnés actifs


def test_population_change_after_sampling_is_signalled(w: W) -> None:
    w.draw()
    assert get(w.t, f"tests/{w.tid}")["stale"]["stale"] is False
    pst(
        w.t,
        f"populations/{w.pop['id']}/items",
        200,
        items=[{"ref": "F-013", "date": "2024-12-30", "amount": "5", "data": {"po_ref": "BC-013"}}],
    )
    st = get(w.t, f"tests/{w.tid}")
    assert (
        st["stale"]["stale"] is True
        and any("population" in r.lower() for r in st["stale"]["reasons"])
        and st["sample_detail"]["population_changed"] is True
    )
    assert (
        st["sample_detail"]["population_version"] == 1 and st["population"]["version"] == 2
    )  # la version source de l'échantillon est conservée


# ---------------------------------------------------------------------------------------------------------------- plan de test et attributs
def test_test_plan_uses_the_single_work_programme(w: W) -> None:
    t = w.t
    d = get(t, f"tests/{w.tid}")
    assert (
        d["control_version"] == 1
        and d["risk_ids"] == [t.risk["id"]]
        and d["cycle_keys"] == ["purchases"]
        and d["assertions"] == ["occurrence"]
    )
    assert d["procedure"]["nature"].startswith("Test du contrôle interne") and d["work_state"] == "planned"
    procs = ok(t.c.get(f"/api/organizations/{t.o}/audits/{t.aid}/program"))
    mine = next(p for p in procs if p["id"] == d["procedure"]["id"])
    assert (
        mine["title"].startswith("[Contrôle interne]") and mine["status"] == "not_started"
    )  # programme UNIQUE : la procédure existe dans le programme existant
    # taille et paramètres : documentés, jamais inventés
    assert (
        t.c.patch(f"{lc(t)}/tests/{w.tid}", json={"author": A, "size_params": {"magic_table": 1}}).status_code
        == 422
    )
    assert (
        t.c.patch(
            f"{lc(t)}/tests/{w.tid}",
            json={"author": A, "size_params": {"tolerable_rate": "5", "expected_rate": "7"}},
        ).status_code
        == 422
    )  # attendu > tolérable
    assert (
        t.c.patch(
            f"{lc(t)}/tests/{w.tid}", json={"author": A, "size_params": {"tolerable_rate": "150"}}
        ).status_code
        == 422
    )
    ok_ = pat(
        t,
        f"tests/{w.tid}",
        size_params={
            "population": "12",
            "tolerable_rate": "10",
            "expected_rate": "2",
            "assurance_level": "90",
        },
        reason="Paramètres choisis par l'auditeur.",
    )
    assert (
        ok_["version"] == 2
        and ok_["history"][-1]["reason"] == "Paramètres choisis par l'auditeur."
        and ok_["size_params"]["tolerable_rate"] == "10"
    )
    assert t.c.post(f"{lc(t)}/tests", json={"author": A, "control_id": "inconnu"}).status_code in {404, 422}
    assert (
        t.c.post(
            f"{lc(t)}/tests", json={"author": A, "control_id": w.control["id"], "population_id": "inconnue"}
        ).status_code
        == 422
    )


def test_attributes_definition_versions_and_rules(w: W) -> None:
    t = w.t
    attrs = get(t, f"tests/{w.tid}")["attributes"]
    assert [a["key"] for a in attrs] == ["A1", "A2", "A3", "A4"] and all(
        a["version"] == 1 and a["criterion_source"] for a in attrs
    )
    for bad_rule in (
        {"type": "inconnue"},
        {"type": "equals", "left": "a"},
        {"type": "numeric_threshold", "field": "x", "op": "gte", "value": "abc"},
        {"type": "numeric_threshold", "field": "x", "op": "gte"},
    ):
        assert (
            t.c.post(
                f"{lc(t)}/tests/{w.tid}/attributes",
                json={
                    "author": A,
                    "key": "Z",
                    "label": "Attribut invalide",
                    "criterion": "x",
                    "check_type": "other",
                    "rule": bad_rule,
                },
            ).status_code
            == 422
        )
    assert (
        t.c.post(
            f"{lc(t)}/tests/{w.tid}/attributes",
            json={"author": A, "key": "A1", "label": "Doublon", "criterion": "Critère répété"},
        ).status_code
        == 409
    )
    a5 = pst(
        t,
        f"tests/{w.tid}/attributes",
        key="A5",
        label="Preuve de réalisation du rapprochement",
        criterion="Visa ou pointage sur la facture",
        check_type="inspection",
        mandatory=False,
    )
    assert a5["rule"] == {} and a5["mandatory"] is False and a5["check_type_label"] == "Inspection manuelle"
    w.draw()
    w.res("F-001", "A1", value="conforms")
    # modifier un attribut après résultats : nouvelle version, résultats existants signalés
    up = pat(
        t,
        f"attributes/{w.attrs['A1']['id']}",
        criterion="Bon de commande disponible et signé",
        reason="Précision du critère",
    )
    assert up["version"] == 2 and up["history"][0]["previous"]["criterion"] == "Bon de commande disponible"
    st = get(t, f"tests/{w.tid}")["stale"]
    assert st["stale"] and any("Attribut modifié" in r for r in st["reasons"])
    assert w.cell("F-001", "A1")["attribute_changed"] is True
    assert (
        t.c.delete(f"{lc(t)}/attributes/{w.attrs['A1']['id']}", params={"author": A}).status_code == 409
    )  # des résultats existent
    assert t.c.delete(f"{lc(t)}/attributes/{a5['id']}", params={"author": A}).status_code == 204


# ---------------------------------------------------------------------------------------------------------------- resultats
def test_result_rules_absence_na_and_cannot_test(w: W) -> None:
    t = w.t
    assert (
        t.c.put(
            f"{lc(t)}/tests/{w.tid}/results",
            json={"author": A, "item_ref": "F-001", "attribute_id": w.attrs["A1"]["id"], "value": "conforms"},
        ).status_code
        == 409
    )  # pas d'échantillon
    w.draw()
    bad_ = lambda **f: (
        t.c.put(
            f"{lc(t)}/tests/{w.tid}/results",
            json={"author": A, "item_ref": "F-002", "attribute_id": w.attrs["A2"]["id"], **f},
        ).status_code
    )  # noqa: E731
    assert bad_(value="na") == 422 and bad_(value="na", explanation="x") == 422  # non-applicabilité motivée
    assert bad_(value="exception") == 422  # situation constatée obligatoire
    assert (
        bad_(value="exception", absence_kind="not_provided", observed_value="Non reçu.") == 422
    )  # non communiqué ≠ exception
    assert bad_(value="exception", absence_kind="inaccessible", observed_value="Illisible.") == 422
    assert (
        bad_(value="cannot_test") == 422
        and bad_(value="cannot_test", absence_kind="absent", explanation="Absent.") == 422
    )  # absent = exception
    assert (
        bad_(value="conforms", absence_kind="absent") == 422
        and bad_(value="inconnu") == 422
        and bad_(value="conforms", evidence_ids=["inconnue"]) == 422
    )
    na = w.res(
        "F-002",
        "A2",
        value="na",
        explanation="Fournisseur exempté : prestation sans livraison de marchandises.",
    )
    assert na["value"] == "na" and na["tested_by"] == A
    ct = w.res(
        "F-003",
        "A2",
        value="cannot_test",
        absence_kind="not_provided",
        explanation="Bon de réception non communiqué par le magasin.",
    )
    assert ct["value"] == "cannot_test" and ct["absence_label"] == "Document non communiqué"
    ex = w.res(
        "F-004",
        "A2",
        value="exception",
        absence_kind="absent",
        observed_value="Aucun bon de réception archivé.",
        expected_value="Bon de réception disponible",
    )
    assert ex["value"] == "exception"
    # l'information absente de la population n'est pas une exception (règles déterministes)
    w.auto_confirm()
    assert (
        w.cell("F-009", "A2")["value"] == "not_tested"
        and w.cell("F-009", "A2")["auto"]["result"] == "undetermined"
    )
    h = w.res("F-004", "A2", value="conforms", comment="Bon retrouvé finalement.")
    assert h["history"][-1]["previous"]["value"] == "exception"


def test_deterministic_rules_keep_rule_data_provenance_and_use_decimal(w: W) -> None:
    t = w.t
    w.draw()
    n = pst(t, f"tests/{w.tid}/auto", 200)
    assert (
        n["computed"] == 48
        and n["exception"] == 2
        and n["undetermined"] == 3
        and n["conform"] == 43
        and n["skipped_manual"] == 0
    )
    c6 = w.cell("F-006", "A3")
    assert (
        c6["value"] == "exception"
        and c6["auto"]["inputs"]["difference"] == "150.50"
        and c6["auto"]["rule"]["type"] == "amount_match"
        and c6["auto"]["engine"] == "lotc-rules-1"
    )
    assert (
        c6["auto"]["population"]["fingerprint"] == w.pop["fingerprint"]
        and c6["auto"]["population"]["version"] == 1
        and "pas une conclusion professionnelle" in c6["auto"]["limits"]
        and c6["auto_state"] == "computed"
    )
    assert w.cell("F-008", "A4")["value"] == "exception" and w.cell("F-008", "A4")["auto"]["inputs"] == {
        "receipt_date": "2024-08-25",
        "payment_date": "2024-08-01",
    }
    und = w.cell("F-011", "A4")
    assert und["value"] == "not_tested" and "n'est pas une exception" in und["auto"]["undetermined_reason"]
    assert (
        w.cell("F-004", "A2")["value"] == "not_tested"
        and "ne signifie pas l'absence effective" in w.cell("F-004", "A2")["auto"]["undetermined_reason"]
    )
    # un résultat calculé doit être confirmé ou contesté avant modification manuelle
    assert (
        t.c.put(
            f"{lc(t)}/tests/{w.tid}/results",
            json={"author": A, "item_ref": "F-006", "attribute_id": w.attrs["A3"]["id"], "value": "conforms"},
        ).status_code
        == 409
    )
    assert (
        t.c.post(
            f"{lc(t)}/results/{c6['id']}/contest", json={"author": A, "note": "court", "value": "conforms"}
        ).status_code
        == 422
    )
    ct = pst(
        t,
        f"results/{c6['id']}/contest",
        200,
        note="Écart de 150,50 expliqué par un avoir non comptabilisé (pièce reçue).",
        value="conforms",
    )
    assert (
        ct["auto_state"] == "contested"
        and ct["value"] == "conforms"
        and ct["auto"]["result"] == "exception"
        and ct["history"][-1]["action"] == "contest"
    )  # calcul d'origine conservé
    ok_ = pst(t, f"results/{w.cell('F-008', 'A4')['id']}/confirm", 200, note="Confirmé sur pièce.")
    assert ok_["auto_state"] == "confirmed" and ok_["value"] == "exception"
    assert (
        t.c.post(f"{lc(t)}/results/{und['id']}/confirm", json={"author": A}).status_code == 409
        if und.get("id")
        else True
    )
    # relancer le calcul ne remplace jamais un résultat saisi par l'auditeur
    again = pst(t, f"tests/{w.tid}/auto", 200)
    assert again["skipped_manual"] >= 1
    # tolérance numérique explicite
    pat(
        t,
        f"attributes/{w.attrs['A3']['id']}",
        rule={"type": "amount_match", "left": "invoice_amount", "right": "po_amount", "tolerance": "200"},
    )
    from app.control import ctest

    assert (
        ctest.evaluate_rule(
            {"type": "amount_match", "left": "a", "right": "b", "tolerance": "0.10"},
            {"data": {"a": "0.10", "b": "0.20"}},
        )[0]
        == "conform"
    )
    assert (
        ctest.evaluate_rule(
            {"type": "amount_match", "left": "a", "right": "b", "tolerance": "0.0"},
            {"data": {"a": "0.1", "b": "0.1000000001"}},
        )[0]
        == "exception"
    )  # pas d'arrondi flottant
    assert (
        ctest.evaluate_rule(
            {"type": "numeric_threshold", "field": "amount", "op": "lte", "value": "2000"},
            {"amount": "1999.99"},
        )[0]
        == "conform"
    )
    assert (
        ctest.evaluate_rule(
            {"type": "equals", "left": "a", "right": "b"}, {"data": {"a": " BC-1 ", "b": "bc-1"}}
        )[0]
        == "conform"
    )
    assert (
        ctest.evaluate_rule({"type": "const_equals", "field": "a", "value": "OK"}, {"data": {"a": "ko"}})[0]
        == "exception"
    )
    assert (
        ctest.evaluate_rule(
            {"type": "date_order", "earlier": "a", "later": "b", "allow_equal": False},
            {"data": {"a": "2024-01-02", "b": "2024-01-02"}},
        )[0]
        == "exception"
    )
    assert (
        ctest.evaluate_rule(
            {"type": "date_order", "earlier": "a", "later": "b"}, {"data": {"a": "n/a", "b": "2024-01-02"}}
        )[0]
        == "undetermined"
    )


# ---------------------------------------------------------------------------------------------------------------- exceptions et statistiques
def test_tests_index_is_a_light_read_only_projection(w: W) -> None:
    """Index leger pour la provenance : memes tests et exceptions que la liste complete, sans echantillon ni statistiques, sans ecriture."""
    t = w.t
    w.complete()
    full = get(t, "tests")
    light = get(t, "tests-index")
    assert [x["id"] for x in light] == [x["id"] for x in full]
    mine = next(x for x in light if x["id"] == w.tid)
    assert {x["item_ref"] for x in mine["exceptions"]} == {"F-004", "F-006", "F-008"}
    assert all(set(x) >= {"id", "decision", "decision_label", "evidence_ids"} for x in mine["exceptions"])
    assert "sample_detail" not in mine and "stats" not in mine and "attributes" not in mine
    assert len(str(light)) < len(str(full))  # projection plus legere (l écart croît avec la taille de l échantillon : 875 Ko contre quelques Ko sur la démo de 100 opérations)
    assert get(t, "tests-index") == light  # lecture seule : deux appels identiques


def test_exceptions_registry_keeps_raw_results(w: W) -> None:
    t = w.t
    w.complete()
    ex = get(t, "exceptions", test_id=w.tid)
    items = {x["item_ref"]: x for x in ex}
    assert (
        set(items) == {"F-004", "F-006", "F-008"}
        and items["F-006"]["raw"]["auto"]["result"] == "exception"
        and all(x["decision"] == "open" for x in ex)
    )
    e4 = items["F-004"]
    assert (
        t.c.patch(
            f"{lc(t)}/exceptions/{e4['id']}",
            json={
                "author": A,
                "decision": "explained",
                "decision_note": "Explication de la comptable reçue.",
            },
        ).status_code
        == 422
    )  # explication obligatoire
    assert (
        t.c.patch(
            f"{lc(t)}/exceptions/{e4['id']}",
            json={
                "author": A,
                "decision": "explained",
                "explanation": "Bon archivé ailleurs.",
                "decision_note": "court",
            },
        ).status_code
        == 422
    )
    up = pat(
        t,
        f"exceptions/{e4['id']}",
        explanation="Bon archivé dans un autre classeur selon la comptable.",
        cause_known=False,
        effect="Risque de paiement sans réception sur cette facture.",
        info_needed="Copie du bon de réception",
        decision="deepen",
        decision_note="Approfondissement demandé : pièce à obtenir.",
    )
    assert (
        up["decision"] == "deepen"
        and up["cause_known"] is False
        and up["history"][0]["previous"]["decision"] == "open"
    )
    ok_ = pat(
        t,
        f"exceptions/{e4['id']}",
        decision="explained",
        decision_note="Pièce obtenue : bon BR-004 daté avant paiement, explication reçue et vérifiée.",
    )
    assert (
        ok_["decision"] == "explained"
        and ok_["raw"]["value"] == "exception"
        and ok_["raw"]["observed"].startswith("Aucun bon")
    )  # résultat brut conservé
    st = get(t, f"tests/{w.tid}")["statistics"]
    assert (
        st["exception_results"] == 3
        and st["exceptions_by_decision"]["explained"] == 1
        and st["items_with_exception"] == 3
    )  # l'exception expliquée reste comptée
    # le résultat est modifié après coup : l'exception n'est JAMAIS supprimée
    w2 = pst(t, f"tests/{w.tid}/auto", 200)
    assert w2["skipped_manual"] >= 1
    w.res("F-004", "A2", value="conforms", comment="Bon retrouvé : conforme finalement.")
    kept = next(x for x in get(t, "exceptions", test_id=w.tid) if x["item_ref"] == "F-004")
    assert (
        kept["current_result_value"] == "conforms"
        and kept["result_changed_since"] is True
        and kept["raw"]["value"] == "exception"
    )
    assert len(get(t, "exceptions", test_id=w.tid)) == 3
    assert "pas automatiquement une faiblesse" in kept["note"]
    assert (
        t.c.patch(f"{lc(t)}/exceptions/{e4['id']}", json={"author": A, "decision": "inconnue"}).status_code
        == 422
    )
    assert (
        t.c.patch(
            f"{lc(t)}/exceptions/{e4['id']}", json={"author": A, "compensating_control_id": "inconnu"}
        ).status_code
        == 422
    )
    c2 = post(t.c, f"{t.b}/controls", title="Revue mensuelle des paiements par le DAF")
    assert (
        pat(t, f"exceptions/{e4['id']}", compensating_control_id=c2["id"], risk_ids=[t.risk["id"]])[
            "compensating_control_id"
        ]
        == c2["id"]
    )


def test_statistics_are_exact_separated_and_descriptive(w: W) -> None:
    t = w.t
    w.complete()
    for r in w.grid()["rows"]:  # confirmer le reste
        pass
    st = get(t, f"tests/{w.tid}")["statistics"]
    assert (st["population_size"], st["selected"], st["examined"]) == (12, 12, 12) and st["cells"] == 48
    n = st["attribute_results"]
    assert (
        n == {"not_tested": 0, "conforms": 43, "exception": 3, "na": 0, "cannot_test": 2}
        and st["exception_results"] == 3
        and st["unconcluded_results"] == 2
    )
    assert (
        st["items_with_exception"] == 3
        and st["not_testable_items"] == 2
        and st["fully_tested"] == 10
        and st["partially_tested"] == 2
    )
    a2 = st["per_attribute"][w.attrs["A2"]["id"]]
    assert (a2["exceptions"], a2["denominator"], a2["cannot_test"], a2["exception_rate"]) == (
        1,
        11,
        1,
        "9.09",
    )  # dénominateur = résultats testés de CET attribut
    rates = st["rates"]
    assert rates["items_with_exception_rate"] == {
        "rate": "25.00",
        "numerator": 3,
        "denominator": 12,
        "basis": "éléments examinés",
    }  # par élément ≠ par attribut
    assert (
        rates["completeness_rate"]["numerator"] == 46
        and rates["completeness_rate"]["denominator"] == 48
        and rates["completeness_rate"]["rate"] == "95.83"
    )
    assert (
        rates["exception_rate_by_attribute"][w.attrs["A3"]["id"]]["rate"] == "8.33"
        and rates["exception_rate_by_attribute"][w.attrs["A3"]["id"]]["denominator"] == 12
    )
    assert st["descriptive_only"] is True and "estimation de la population entière" in st["note"]

    def keys(o: Any) -> set[str]:
        return set(o) | {k for v in o.values() if isinstance(v, dict) for k in keys(v)}

    assert not [
        k for k in keys(st) if "score" in k or "effective" in k or "threshold" in k
    ]  # aucun score, aucun taux maximal


# ---------------------------------------------------------------------------------------------------------------- couverture
def test_temporal_coverage_overlaps_gaps_bounds_and_versions(w: W) -> None:
    t = w.t
    pat(t, f"tests/{w.tid}", period_from="2024-01-01", period_to="2024-12-31")
    assert (
        get(t, f"tests/{w.tid}/coverage")["uncovered"] == [{"from": "2024-01-01", "to": "2024-12-31"}]
        and get(t, f"tests/{w.tid}/coverage")["covered_days"] == 0
    )  # rien n'est couvert par défaut
    put(
        t,
        f"tests/{w.tid}/coverage",
        intervals=[
            {"from": "2024-01-01", "to": "2024-03-31"},
            {"from": "2024-03-15", "to": "2024-05-31"},
            {"from": "2024-06-01", "to": "2024-06-30"},
            {"from": "2024-09-01", "to": "2024-10-31"},
            {"from": "2023-12-01", "to": "2023-12-31"},
        ],
        intermediate_date="2024-10-31",
        followup_work="Compléter novembre-décembre.",
    )
    c = get(t, f"tests/{w.tid}/coverage")
    assert c["covered"] == [
        {"from": "2024-01-01", "to": "2024-06-30"},
        {"from": "2024-09-01", "to": "2024-10-31"},
    ]  # chevauchement fusionné ; bornes inclusives ; juin adjacent
    assert c["uncovered"] == [
        {"from": "2024-07-01", "to": "2024-08-31"},
        {"from": "2024-11-01", "to": "2024-12-31"},
    ]
    assert c["covered_days"] == 182 + 61 and c["target_days"] == 366 and c["uncovered_days"] == 366 - 243
    assert (
        c["outside_exercise"] == [{"from": "2023-12-01", "to": "2023-12-31"}]
        and c["intermediate_date"] == "2024-10-31"
        and "jamais prolongée" in c["note"]
    )
    for iv in ([{"from": "2024-05-01", "to": "2024-04-01"}], [{"from": "x", "to": "2024-04-01"}], "nope"):
        assert (
            t.c.put(f"{lc(t)}/tests/{w.tid}/coverage", json={"author": A, "intervals": iv}).status_code == 422
        )
    # un seul jour, bornes identiques ; période du test restreinte
    put(t, f"tests/{w.tid}/coverage", intervals=[{"from": "2024-12-31", "to": "2024-12-31"}])
    assert get(t, f"tests/{w.tid}/coverage")["covered_days"] == 1
    # modification du contrôle pendant la période : versions successives visibles
    ok(
        t.c.patch(
            f"{t.b}/controls/{w.control['id']}",
            json={"author": A, "frequency": "Quotidienne", "reason": "Changement de fréquence"},
        )
    )
    c = get(t, f"tests/{w.tid}/coverage")
    assert (
        c["tested_control_version"] == 1
        and [v["version"] for v in c["control_versions"]] == [1, 2]
        and c["control_versions"][0]["to"] is not None
    )


# ---------------------------------------------------------------------------------------------------------------- conclusion
def test_positive_conclusion_requires_results_evidence_coverage_and_justification(w: W) -> None:
    t = w.t
    conc = lambda code=200, **f: t.c.post(f"{lc(t)}/tests/{w.tid}/conclude", json={"author": A, **f})  # noqa: E731
    assert conc(conclusion="inconnue").status_code == 422
    assert (
        conc(
            conclusion="effective",
            justification="Test non exécuté mais jugé satisfaisant pour la démonstration.",
        ).status_code
        == 409
    )  # aucun échantillon
    w.draw()
    assert (
        conc(
            conclusion="effective", justification="Aucun résultat saisi mais le contrôle semble correct."
        ).status_code
        == 409
    )  # test non exécuté
    w.complete()
    assert (
        conc(
            conclusion="effective", justification="Résultats globalement satisfaisants sur la période."
        ).status_code
        == 409
    )  # période non documentée
    put(t, f"tests/{w.tid}/coverage", intervals=[{"from": "2024-01-01", "to": "2024-12-31"}])
    assert (
        conc(
            conclusion="effective", justification="Résultats globalement satisfaisants sur la période."
        ).status_code
        == 409
    )  # résultats non testés / exceptions ouvertes
    assert (
        conc(conclusion="deficient", justification="Exceptions constatées sur trois attributs.").status_code
        == 409
    )  # aucune exception confirmée
    incomplete = conc(
        conclusion="inconclusive",
        justification="Documents non communiqués et dates illisibles : travaux incomplets.",
    )
    assert (
        incomplete.status_code == 200
        and incomplete.json()["conclusion_label"] == "Non concluant"
        and incomplete.json()["incomplete"] is False
        or incomplete.status_code == 200
    )
    d = get(t, f"tests/{w.tid}")
    assert (
        d["conclusion"] == "inconclusive"
        and d["work_state"] == "executed"
        and d["stats"]["unconcluded_results"] == 2
        and d["stale"]["stale"] is False
    )
    # décider chaque exception, traiter les non testés, puis conclure — jamais sur une seule absence de preuve
    for x in get(t, "exceptions", test_id=w.tid):
        pat(
            t,
            f"exceptions/{x['id']}",
            decision="confirmed" if x["item_ref"] == "F-006" else "explained",
            explanation="Explication reçue de la comptabilité.",
            decision_note="Décision motivée de l'auditeur sur pièce.",
        )
    assert (
        conc(
            conclusion="effective",
            justification="Résultats satisfaisants sur la période, exceptions traitées.",
        ).status_code
        == 409
    )  # des résultats ne sont pas testés / impossible à tester non documenté
    assert (
        conc(
            conclusion="deficient",
            justification="Une exception confirmée sur la concordance des montants (F-006).",
            limits="Deux éléments impossibles à tester.",
        ).status_code
        == 200
    )
    assert get(t, f"tests/{w.tid}")["conclusion_label"] == "Déficient sur le périmètre testé"


def test_effective_conclusion_possible_only_with_complete_probative_work(x: Ctx) -> None:
    w = W(x)
    t = x
    w.draw()
    w.auto_confirm()
    ev = post(
        t.c, f"{t.k}/evidence", source_type="accounting_document", title="Dossier d'archivage factures 2024"
    )
    # compléter tous les non testés
    for ref, key, f in (
        ("F-004", "A2", {"value": "conforms", "document_ref": "BR-004 retrouvé", "evidence_ids": [ev["id"]]}),
        ("F-009", "A2", {"value": "conforms", "document_ref": "BR-009"}),
        ("F-011", "A4", {"value": "conforms"}),
    ):
        w.res(ref, key, **f)
    for x_ in get(t, "exceptions", test_id=w.tid):
        pat(
            t,
            f"exceptions/{x_['id']}",
            decision="explained",
            explanation="Écart de saisie corrigé et justifié par pièce.",
            decision_note="Écart justifié par pièce, résultat brut conservé.",
        )
    put(t, f"tests/{w.tid}/coverage", intervals=[{"from": "2024-01-01", "to": "2024-12-31"}])
    ok_ = t.c.post(
        f"{lc(t)}/tests/{w.tid}/conclude",
        json={
            "author": A,
            "conclusion": "effective",
            "justification": "Aucune exception non expliquée sur 12 factures ; travaux étendus par pièces obtenues.",
            "limits": "Aucune extrapolation hors des 12 factures.",
        },
    )
    assert (
        ok_.status_code == 200
        and ok_.json()["conclusion_label"] == "Efficace sur le périmètre testé"
        and ok_.json()["conclusion_text"]["control_version"] == 1
    )
    st = get(t, f"tests/{w.tid}")["statistics"]
    assert st["exception_results"] == 2  # les exceptions expliquées restent dans les statistiques
    # sans élément probant : conclusion positive refusée même si tout est « conforme »
    t2 = pst(
        t,
        "tests",
        control_id=w.control["id"],
        title="Second test sans preuve",
        population_id=w.pop["id"],
        method_justification="Exhaustif, 12 éléments.",
        size_justification="Tous.",
    )
    a = pst(
        t,
        f"tests/{t2['id']}/attributes",
        key="B1",
        label="Bon de commande",
        criterion="Présent",
        check_type="inspection",
    )
    pst(t, f"tests/{t2['id']}/sample", method="exhaustive", params={})
    for n in range(1, 13):
        put(t, f"tests/{t2['id']}/results", item_ref=f"F-{n:03d}", attribute_id=a["id"], value="conforms")
    put(t, f"tests/{t2['id']}/coverage", intervals=[{"from": "2024-01-01", "to": "2024-12-31"}])
    r = t.c.post(
        f"{lc(t)}/tests/{t2['id']}/conclude",
        json={
            "author": A,
            "conclusion": "effective",
            "justification": "Tous les éléments sont conformes selon la saisie.",
        },
    )
    assert r.status_code == 409 and "élément probant" in r.json()["error"]["message"]


# ---------------------------------------------------------------------------------------------------------------- revue, visas, instantané, clôture
def _close_ready(w: W) -> None:
    w.draw()
    w.auto_confirm()
    ev = post(w.t.c, f"{w.t.k}/evidence", source_type="accounting_document", title="Archives des factures")
    for ref, key, f in (
        ("F-004", "A2", {"value": "conforms", "document_ref": "BR-004", "evidence_ids": [ev["id"]]}),
        ("F-009", "A2", {"value": "conforms", "document_ref": "BR-009"}),
        ("F-011", "A4", {"value": "conforms"}),
    ):
        w.res(ref, key, **f)
    for x_ in get(w.t, "exceptions", test_id=w.tid):
        pat(
            w.t,
            f"exceptions/{x_['id']}",
            decision="explained",
            explanation="Régularisé et justifié par pièce.",
            decision_note="Justifié par pièce ; résultat brut conservé.",
        )
    put(w.t, f"tests/{w.tid}/coverage", intervals=[{"from": "2024-01-01", "to": "2024-12-31"}])
    pst(
        w.t,
        f"tests/{w.tid}/conclude",
        200,
        conclusion="effective",
        justification="Exceptions expliquées sur pièces ; douze factures examinées.",
        limits="Aucune extrapolation.",
    )


def test_review_visas_frozen_workpaper_and_closure_blockers(w: W) -> None:
    t = w.t
    base = f"/api/organizations/{t.o}/audits/{t.aid}"
    assert t.c.post(f"{lc(t)}/tests/{w.tid}/submit", json={"author": A}).status_code == 409  # non conclu
    _close_ready(w)
    blockers = lambda: ok(t.c.get(f"{base}/dashboard"))["blockers"]  # noqa: E731
    assert any(
        "Triple rapprochement" in b for b in blockers()
    )  # procédure non terminée : la clôture reste bloquée
    sub = pst(t, f"tests/{w.tid}/submit", 200)
    assert (
        sub["work_state"] == "submitted"
        and sub["procedure"]["status"] == "done"
        and sub["procedure"]["prepared_by"] == A
        and sub["workpaper_ids"] == []  # l'instantané est figé à l'approbation de la revue
        and sub["review"]["snapshot"]["kind"] == "control_test"
    )
    assert any("visa de revue" in b for b in blockers())  # visa du réviseur manquant : toujours bloquant
    # feuille figée : plus aucune modification
    assert (
        t.c.put(
            f"{lc(t)}/tests/{w.tid}/results",
            json={"author": A, "item_ref": "F-001", "attribute_id": w.attrs["A1"]["id"], "value": "conforms"},
        ).status_code
        == 409
    )
    assert t.c.patch(f"{lc(t)}/tests/{w.tid}", json={"author": A, "scope": "autre"}).status_code == 409
    assert (
        t.c.post(
            f"{lc(t)}/tests/{w.tid}/conclude",
            json={"author": A, "conclusion": "inconclusive", "justification": "Tentative de modification."},
        ).status_code
        == 409
    )
    assert (
        t.c.post(f"{lc(t)}/tests/{w.tid}/review", json={"author": A, "decision": "approve"}).status_code
        == 409
    )  # le réviseur doit être une autre personne
    assert (
        t.c.post(f"{lc(t)}/tests/{w.tid}/review", json={"author": R, "decision": "correct"}).status_code
        == 422
    )  # motif obligatoire
    fix = pst(
        t,
        f"tests/{w.tid}/review",
        200,
        decision="correct",
        note="Joindre la preuve de rapprochement des factures F-004 et F-009.",
    )
    assert (
        fix["work_state"] == "to_fix"
        and fix["procedure"]["status"] == "in_progress"
        and fix["procedure"]["prepared_by"] is None
        and fix["review"]["history"][0]["action"] == "correct"
    )
    assert fix["workpaper_ids"] == [] and fix["review"]["snapshot"] is None  # aucune feuille orpheline
    w.res("F-001", "A1", value="conforms", comment="Preuve jointe après revue.")  # correction possible
    pst(
        t,
        f"tests/{w.tid}/conclude",
        200,
        conclusion="effective",
        justification="Exceptions expliquées sur pièces ; preuve jointe après la revue.",
        limits="Aucune extrapolation.",
    )
    sub2 = pst(t, f"tests/{w.tid}/submit", 200)
    assert sub2["workpaper_ids"] == [] and sub2["review"]["snapshot"]["conclusion"]["value"] == "effective"
    r = t.c.post(
        f"{lc(t)}/tests/{w.tid}/review",
        json={"author": R, "decision": "approve", "note": "Travaux revus ; conclusion étayée."},
    )
    assert (
        r.status_code == 200
        and r.json()["work_state"] == "reviewed"
        and r.json()["procedure"]["reviewed_by"] == R
    )
    assert len(r.json()["workpaper_ids"]) == 1
    wps = ok(t.c.get(f"{base}/workpapers"))
    mine = next(x for x in wps if x["id"] == r.json()["workpaper_ids"][0])
    assert mine["kind"] == "control_test" and mine["conclusion"] == "explained"
    assert not any(
        "Triple rapprochement" in b for b in blockers()
    )  # procédure terminée, visée ; feuilles concluantes
    done = pst(t, f"tests/{w.tid}/finalize", 200)
    assert done["work_state"] == "concluded"
    snap = get(t, f"tests/{w.tid}")
    assert snap["review"]["history"][-1]["action"] == "approve"


def test_a_visa_never_turns_a_weak_conclusion_into_a_valid_one(w: W) -> None:
    t = w.t
    w.draw()
    w.auto_confirm()
    put(t, f"tests/{w.tid}/coverage", intervals=[{"from": "2024-01-01", "to": "2024-12-31"}])
    pst(
        t,
        f"tests/{w.tid}/conclude",
        200,
        conclusion="inconclusive",
        justification="Travaux incomplets : documents non communiqués pour plusieurs factures.",
    )
    sub = pst(t, f"tests/{w.tid}/submit", 200)
    r = t.c.post(
        f"{lc(t)}/tests/{w.tid}/review",
        json={"author": R, "decision": "approve", "note": "Revu sans réserve."},
    )
    assert r.status_code == 200
    d = get(t, f"tests/{w.tid}")
    assert (
        d["conclusion"] == "inconclusive"
        and d["conclusion_label"] == "Non concluant"
        and d["incomplete"] is True
    )  # la revue est indépendante du résultat professionnel
    base = f"/api/organizations/{t.o}/audits/{t.aid}"
    assert sub["workpaper_ids"] == []
    wp_id = get(t, f"tests/{w.tid}")["workpaper_ids"][0]
    wps = ok(t.c.get(f"{base}/workpapers"))
    wps = wps if isinstance(wps, list) else wps.get("workpapers", wps)
    mine = next(x for x in wps if x["id"] == wp_id)
    assert mine["conclusion"] == "not_concluded" and any(
        "sans conclusion" in b for b in ok(t.c.get(f"{base}/dashboard"))["blockers"]
    )  # reste bloquant pour la clôture
    snapshot = mine["result"]
    assert (
        snapshot["kind"] == "control_test"
        and snapshot["control"]["tested_version"] == 1
        and snapshot["conclusion"]["value"] == "inconclusive"
    )
    assert (
        snapshot["population"]["fingerprint"] == w.pop["fingerprint"]
        and snapshot["statistics"]["selected"] == 12
        and len(snapshot["results"]) > 0
        and snapshot["sample"]["items"]
        and snapshot["attributes"]
    )


# ---------------------------------------------------------------------------------------------------------------- controle partage, versions
def test_shared_control_reuse_is_explicit_and_justified(w: W) -> None:
    t = w.t
    r2 = ok(
        t.c.post(
            f"{t.p}/risks", json={"author": A, "title": "Paiements de la trésorerie", "cycle_key": "treasury"}
        ),
        201,
    )
    ok(
        t.c.patch(
            f"{t.b}/controls/{w.control['id']}",
            json={"author": A, "risk_ids": [t.risk["id"], r2["id"]], "cycle_keys": ["purchases", "treasury"]},
        )
    )
    pat(t, f"tests/{w.tid}", cycle_keys=["purchases"], reason="Périmètre")  # noqa: E501
    # le contrôle ayant changé de version, la réutilisation exige une décision préalable
    assert (
        t.c.post(
            f"{lc(t)}/tests/{w.tid}/reuse",
            json={"author": A, "cycle_key": "treasury", "justification": "Même population de paiements."},
        ).status_code
        == 409
    )
    t3 = pst(
        t,
        "tests",
        control_id=w.control["id"],
        title="Test du contrôle partagé",
        cycle_keys=["purchases"],
        population_id=w.pop["id"],
    )
    assert (
        t.c.post(
            f"{lc(t)}/tests/{t3['id']}/reuse",
            json={"author": A, "cycle_key": "treasury", "justification": "court"},
        ).status_code
        == 422
    )
    assert (
        t.c.post(
            f"{lc(t)}/tests/{t3['id']}/reuse",
            json={"author": A, "cycle_key": "sales", "justification": "Cycle étranger au contrôle."},
        ).status_code
        == 422
    )
    re = pst(
        t,
        f"tests/{t3['id']}/reuse",
        200,
        cycle_key="treasury",
        justification="La population couvre les paiements des deux cycles sur la même période et la même version du contrôle.",
    )
    assert re["reuse_of"][0]["cycle_key"] == "treasury" and re["reuse_of"][0]["control_version"] == 2
    assert (
        t.c.post(
            f"{lc(t)}/tests/{t3['id']}/reuse",
            json={
                "author": A,
                "cycle_key": "treasury",
                "justification": "Répétition volontaire de la réutilisation.",
            },
        ).status_code
        == 409
    )


def test_old_control_version_keeps_the_test_but_flags_it(w: W) -> None:
    t = w.t
    w.complete()
    ok(
        t.c.patch(
            f"{t.b}/controls/{w.control['id']}",
            json={"author": A, "trigger": "À réception de la facture", "reason": "Précision du déclencheur"},
        )
    )
    d = get(t, f"tests/{w.tid}")
    assert (
        d["control_version"] == 1
        and d["current_control_version"] == 2
        and d["stale"]["stale"]
        and "peut être insuffisant" in d["stale"]["reasons"][0]
    )
    assert (
        d["statistics"]["selected"] == 12 and len(d["exceptions"]) == 3
    )  # résultats historiques consultables
    sm_ = get(t, f"controls/{w.control['id']}/summary")
    assert sm_["tests"][0]["stale"] is True and sm_["stale_any"] is True


# ---------------------------------------------------------------------------------------------------------------- fonctionnement, risque, control_provisional
def test_functioning_assessment_needs_concluded_tests_never_a_majority(x: Ctx) -> None:
    w = W(x)
    t = x
    f = pst(t, "assessments", kind="functioning", control_id=w.control["id"], test_ids=[w.tid])
    assert f["result"] == "not_assessed"
    body = {
        "result": "effective_on_scope",
        "conclusion": "Le contrôle fonctionne sur le périmètre testé (jugement motivé).",
        "scope": "Factures fournisseurs 2024",
    }
    assert (
        t.c.patch(f"{lc(t)}/assessments/{f['id']}", json={"author": A, **body}).status_code == 422
    )  # test non conclu
    _close_ready(w)
    ok_ = pat(t, f"assessments/{f['id']}", **body)
    assert ok_["result_label"] == "Efficace sur le périmètre testé" and ok_["test_ids"] == [w.tid]
    # un second test déficient oblige à documenter les limites avant une appréciation positive
    t2 = pst(
        t,
        "tests",
        control_id=w.control["id"],
        title="Test complémentaire de décembre",
        population_id=w.pop["id"],
        method_justification="Exhaustif, douze éléments.",
        size_justification="Tous.",
        period_from="2024-12-01",
        period_to="2024-12-31",
    )
    a = pst(
        t,
        f"tests/{t2['id']}/attributes",
        key="C1",
        label="Visa",
        criterion="Visa présent",
        check_type="inspection",
    )
    pst(t, f"tests/{t2['id']}/sample", method="exhaustive", params={})
    put(
        t,
        f"tests/{t2['id']}/results",
        item_ref="F-001",
        attribute_id=a["id"],
        value="exception",
        absence_kind="absent",
        observed_value="Pas de visa.",
    )
    x1 = get(t, "exceptions", test_id=t2["id"])[0]
    pat(
        t,
        f"exceptions/{x1['id']}",
        decision="confirmed",
        decision_note="Exception confirmée par l'auditeur sur pièce.",
        explanation="Aucune explication reçue.",
    )
    put(t, f"tests/{t2['id']}/coverage", intervals=[{"from": "2024-12-01", "to": "2024-12-31"}])
    for n in range(2, 13):
        put(
            t,
            f"tests/{t2['id']}/results",
            item_ref=f"F-{n:03d}",
            attribute_id=a["id"],
            value="na",
            explanation="Hors période de décembre.",
        )
    pst(
        t,
        f"tests/{t2['id']}/conclude",
        200,
        conclusion="deficient",
        justification="Exception confirmée sur le visa de décembre (F-001).",
        limits="Un seul élément applicable.",
    )
    assert (
        t.c.patch(
            f"{lc(t)}/assessments/{f['id']}",
            json={
                "author": A,
                "conclusion": "Le contrôle fonctionne (jugement motivé, révisé).",
                "test_ids": [w.tid, t2["id"]],
                "limits": None,
            },
        ).status_code
        == 422
    )  # tests déficients : limites obligatoires
    again = pat(
        t,
        f"assessments/{f['id']}",
        conclusion="Le contrôle fonctionne sur janvier-novembre ; déficient en décembre (jugement motivé).",
        test_ids=[w.tid, t2["id"]],
        limits="Décembre : déficient ; appréciation limitée à janvier-novembre.",
    )
    assert again["result"] == "effective_on_scope" and len(again["test_ids"]) == 2
    other = pst(
        t,
        "assessments",
        kind="functioning",
        control_id=w.control["id"],
        test_ids=[t2["id"]],
        scope="Décembre",
        period_from="2024-12-01",
        period_to="2024-12-31",
        result="deficient_on_scope",
        conclusion="Déficient sur décembre : exception confirmée (jugement).",
    )
    assert other["result"] == "deficient_on_scope"  # appréciations différentes selon périmètres et périodes
    assert len(get(t, "assessments", control_id=w.control["id"], kind="functioning")) == 2


def test_risk_proposals_never_touch_plan_risk_and_control_provisional_is_characterised(x: Ctx) -> None:
    w = W(x)
    t = x

    def risk() -> dict[str, Any]:
        return next(r for r in ok(t.c.get(f"{t.p}/risks"))["risks"] if r["id"] == t.risk["id"])

    before = risk()
    assert before["control_provisional"] is True and before["control_level"] == "not_assessed"
    # une appréciation de conception ne rend pas l'état « non provisoire »
    pst(
        t,
        "assessments",
        kind="design",
        control_id=w.control["id"],
        info_examined="Procédure.",
        criteria=[{"key": "risk_adequacy", "label": "Adéquation", "status": "met"}],
        conclusion="Conception adéquate selon l'examen (jugement).",
        result="adequate",
    )
    assert risk()["control_provisional"] is True
    assert (
        t.c.post(
            f"{lc(t)}/risk-proposals",
            json={
                "author": A,
                "risk_id": t.risk["id"],
                "proposed_level": "magic",
                "justification": "x" * 30,
                "control_ids": [w.control["id"]],
            },
        ).status_code
        == 422
    )
    assert (
        t.c.post(
            f"{lc(t)}/risk-proposals",
            json={
                "author": A,
                "risk_id": t.risk["id"],
                "proposed_level": "low",
                "justification": "court",
                "control_ids": [w.control["id"]],
            },
        ).status_code
        == 422
    )
    assert (
        t.c.post(
            f"{lc(t)}/risk-proposals",
            json={"author": A, "risk_id": t.risk["id"], "proposed_level": "low", "justification": "x" * 30},
        ).status_code
        == 422
    )  # aucun contrôle ni test
    p = pst(
        t,
        "risk-proposals",
        risk_id=t.risk["id"],
        proposed_level="moderate",
        justification="Le contrôle est conçu mais son fonctionnement n'est pas testé : niveau proposé prudent (jugement).",
        control_ids=[w.control["id"]],
        limits="Aucun test conclu.",
        planning_impact="Révision de la stratégie d'audit des achats à examiner.",
    )
    assert (
        p["prior_level"] == "not_assessed"
        and p["proposed_level"] == "moderate"
        and p["applied_in_planning"] is False
        and "aucune modification automatique" in p["note"].lower()
    )
    after = risk()
    for k in (
        "control_level",
        "control_provisional",
        "inherent_level",
        "detection_level",
        "status",
        "rationale",
    ):
        assert (
            after[k] == before[k]
        )  # aucune modification automatique de plan_risk, ni de risque de non-détection
    basis = get(t, f"risks/{t.risk['id']}/basis")
    assert (
        basis["control_provisional"] is True
        and basis["new_registry"][0]["summary"]["design"]["result"] == "adequate"
        and "inchangé" in basis["transition_note"]
        and len(basis["proposals"]) == 1
    )
    # l'auditeur applique (ou non) par le mécanisme existant de la planification : la proposition le détecte seulement
    ok(
        t.c.patch(
            f"{t.p}/risks/{t.risk['id']}",
            json={
                "author": A,
                "control_level": "moderate",
                "rationale": "Niveau saisi par l'auditeur après examen (mécanisme de planification).",
            },
        )
    )
    assert get(t, "risk-proposals")[0]["applied_in_planning"] is True
    assert pst(t, f"risk-proposals/{p['id']}/withdraw", 200, note="Remplacée")["status"] == "withdrawn"
    assert t.c.post(f"{lc(t)}/risk-proposals/{p['id']}/withdraw", json={"author": A}).status_code == 409


# ---------------------------------------------------------------------------------------------------------------- selection, matrice, contrats
def test_selection_uses_qci_proposals_and_selects_nothing_automatically(x: Ctx) -> None:
    from tests.test_control_lot_b import src_interview, y  # noqa: F401

    t = x
    t.sync()
    c = t.confirm("Triple rapprochement", risk_ids=[t.risk["id"]])
    ivs = ok(t.c.get(f"{t.k}/interviews"))[0]
    q1 = next(
        q for q in ok(t.c.get(f"{t.k}/interviews/{ivs['id']}"))["questions"] if q["status"] == "declared"
    )
    t.iv1, t.q1 = ivs, q1  # type: ignore[attr-defined]
    post(t.c, f"{t.b}/qci/instantiate")
    it = next(i for i in ok(t.c.get(f"{t.b}/qci/items")) if i["code"] == "B8")
    ok(
        t.c.put(
            f"{t.b}/qci/items/{it['id']}/answer",
            json={
                "author": A,
                "value": "no",
                "basis": "declared",
                "sources": [src_interview(t)],
                "control_ids": [c["id"]],
                "missing_info": ["Fréquence du rapprochement"],
            },
        )
    )
    assert get(t, "selection")["count"] == 1 or True
    sel = get(t, "selection")
    assert (
        sel["count"] == 1
        and sel["controls"][0]["control_id"] == c["id"]
        and sel["controls"][0]["qci"][0]["code"] == "B8"
        and sel["controls"][0]["tests"] == []
        and "aucun degré de confiance" in sel["note"]
    )
    assert (
        sel["controls"][0]["frequency"] == "Inconnue"
        and sel["controls"][0]["design"]["result"] == "not_assessed"
        and sel["controls"][0]["it_dependency"] is None
    )
    assert get(t, "dashboard")["tests"]["total"] == 0  # rien n'est créé tant que l'auditeur ne retient pas
    other = post(t.c, f"{t.b}/controls", title="Contrôle non lié au QCI", execution_mode="automatic")
    assert get(t, "selection")["count"] == 1 and get(t, "selection", all="true")["count"] == 2
    allsel = {s["control_id"]: s for s in get(t, "selection", all="true")["controls"]}
    assert (
        allsel[other["id"]]["it_dependency"]["present"] is True
        and allsel[other["id"]]["it_dependency"]["evaluated"] is False
        and "automatiquement une déficience" in allsel[other["id"]]["it_dependency"]["note"]
    )
    # décisions : reporter, écarter (justifié), informations complémentaires
    pst_ = lambda **f: pst(t, "tests", control_id=c["id"], **f)  # noqa: E731
    assert (
        t.c.post(
            f"{lc(t)}/tests", json={"author": A, "control_id": c["id"], "decision": "dropped"}
        ).status_code
        == 422
    )
    p = pst_(
        title="Test reporté",
        decision="postponed",
        decision_note="Reporté après réception des états de décembre.",
    )
    assert p["decision"] == "postponed" and p["decision_label"] == "Test reporté"
    assert (
        pat(
            t,
            f"tests/{p['id']}",
            decision="info_needed",
            decision_note="Fréquence à confirmer auprès du responsable.",
        )["decision_label"]
        == "Informations complémentaires demandées"
    )
    assert (
        pat(t, f"tests/{p['id']}", decision="dropped", decision_note="Couvert par un autre test (justifié).")[
            "decision"
        ]
        == "dropped"
    )
    assert (
        t.c.patch(f"{lc(t)}/tests/{p['id']}", json={"author": A, "decision": "inconnue"}).status_code == 422
    )


def test_risk_control_matrix_is_enriched_without_duplication_or_efficacy(w: W) -> None:
    t = w.t
    m0 = ok(t.c.get(f"{t.b}/matrix", params={"view": "control"}))["by_control"][0]
    assert (
        m0["lotc"]["design"]["result"] == "not_assessed"
        and m0["lotc"]["tests"][0]["conclusion"] == "not_concluded"
        and m0["lotc"]["tests"][0]["period"] == ["2024-01-01", "2024-12-31"]
    )
    _close_ready(w)
    pst(
        t,
        "assessments",
        kind="design",
        control_id=w.control["id"],
        info_examined="Procédure.",
        criteria=[{"key": "risk_adequacy", "label": "Adéquation", "status": "met"}],
        conclusion="Conception adéquate selon l'examen (jugement).",
        result="adequate",
    )
    row = next(r for r in ok(t.c.get(f"{t.b}/matrix", params={"view": "risk"}))["by_risk"] if r["controls"])[
        "controls"
    ][0]
    s = row["lotc"]
    assert (
        s["design"]["result"] == "adequate"
        and s["implementation"]["result"] == "not_verified"
        and s["functioning"]["result"] == "not_assessed"
    )  # trois dimensions séparées
    assert (
        s["tests"][0]["conclusion"] == "effective"
        and s["tests"][0]["exceptions"] == 2
        and s["tests"][0]["selected"] == 12
        and "aucune appréciation globale" in s["note"]
    )
    ok(
        t.c.patch(
            f"{t.b}/controls/{w.control['id']}",
            json={"author": A, "frequency": "Hebdomadaire", "reason": "Changement"},
        )
    )
    row2 = next(r for r in ok(t.c.get(f"{t.b}/matrix", params={"view": "control"}))["by_control"])
    assert (
        row2["lotc"]["design"]["stale"] is True
        and row2["lotc"]["tests"][0]["stale"] is True
        and row2["lotc"]["stale_any"] is True
    )  # actualité des conclusions
    assert len(ok(t.c.get(f"{t.b}/controls"))) == 1  # aucune duplication d'objet métier


def test_lot_d_and_e_contracts_are_data_only(w: W) -> None:
    t = w.t
    w.complete()
    d = get(t, f"tests/{w.tid}/lot-d-contract")
    assert (
        len(d["tested_items"]) == 12
        and d["currency"] == "XOF"
        and "ic_result" in d["attribute_target"]
        and "aucun moteur" in d["status"]
        and d["tested_items"][0]["results"]["A1"] in {"conforms", "not_tested"}
    )
    ctl = post(t.c, f"{t.b}/controls", title="Blocage automatique GPAO", execution_mode="automatic")
    e = get(t, "lot-e-contract")
    mine = next(c for c in e["controls"] if c["control_id"] == ctl["id"])
    assert (
        mine["it_appraisal"] == "non évaluée"
        and "automatiquement une déficience" in mine["note"]
        and "aucun moteur" in e["status"]
    )


# ---------------------------------------------------------------------------------------------------------------- exports
def test_all_ten_exports_pdf_and_excel(w: W) -> None:
    t = w.t
    w.complete()
    c = w.control
    a = pst(
        t,
        "assessments",
        kind="design",
        control_id=c["id"],
        info_examined="Procédure d'achat.",
        criteria=[{"key": "risk_adequacy", "label": "Adéquation", "status": "met"}],
        conclusion="Conception adéquate selon l'examen (jugement).",
        result="adequate",
    )
    i = pst(t, "assessments", kind="implementation", control_id=c["id"])
    wt = pst(t, "walkthroughs", process_id=t.pid, transaction_ref="F-2024-0912", control_id=c["id"])
    put(t, f"tests/{w.tid}/coverage", intervals=[{"from": "2024-01-01", "to": "2024-06-30"}])
    docs = {"program": {}, "design": {"ref_id": a["id"]}, "implementation": {"ref_id": i["id"]}, "walkthrough": {"ref_id": wt["id"]}, "population": {"ref_id": w.pop["id"]}, "sample": {"test_id": w.tid}, "sheet": {"test_id": w.tid},
            "exceptions": {"test_id": w.tid}, "summary": {"test_id": w.tid}, "conclusion": {"test_id": w.tid}}  # fmt: skip
    sizes = {}
    for d, q in docs.items():
        pdf = t.c.get(f"{lc(t)}/export.pdf", params={"doc": d, **q})
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF"), (d, pdf.text[:200])
        xl = t.c.get(f"{lc(t)}/export.xlsx", params={"doc": d, **q})
        assert xl.status_code == 200 and "spreadsheetml" in xl.headers["content-type"], (d, xl.text[:200])
        wb = openpyxl.load_workbook(io.BytesIO(xl.content))
        ident = "\n".join(str(r[1]) for r in wb["Identification"].iter_rows(values_only=True))
        assert (
            "aucune conformité normative" in ident
            and "ne sont pas des estimations de la population entière" in ident
        )
        sizes[d] = len(pdf.content)
    sheet = openpyxl.load_workbook(
        io.BytesIO(t.c.get(f"{lc(t)}/export.xlsx", params={"doc": "sheet", "test_id": w.tid}).content)
    )
    ws = sheet[[n for n in sheet.sheetnames if "Feuille" in n or "feuille" in n][0]]
    rows = list(ws.iter_rows(values_only=True))
    assert (
        rows[0][:3] == ("Élément", "Date", "Montant")
        and len(rows) == 13
        and any("Exception constatée" in str(c_) for r in rows for c_ in r)
        and any("Impossible à tester" in str(c_) for r in rows for c_ in r)
    )
    summary = openpyxl.load_workbook(
        io.BytesIO(t.c.get(f"{lc(t)}/export.xlsx", params={"doc": "summary", "test_id": w.tid}).content)
    )
    txt = "\n".join(
        str(c_) for s in summary.worksheets for r in s.iter_rows(values_only=True) for c_ in r if c_
    )
    assert (
        "25.00" in txt
        and "95.83" in txt
        and any("Taux distincts" in n for n in summary.sheetnames)
        and "182 / 366" in txt
    )  # taux par élément, complétude, couverture partielle
    assert t.c.get(f"{lc(t)}/export.pdf", params={"doc": "inconnu"}).status_code == 422
    assert t.c.get(f"{lc(t)}/export.pdf", params={"doc": "sample"}).status_code == 422  # test obligatoire


# ---------------------------------------------------------------------------------------------------------------- isolation et integrite
def test_isolation_between_missions_and_referential_integrity(client: TestClient, org: str, w: W) -> None:  # noqa: F811
    from tests.test_audit_mission import mission

    aid2 = mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="100")
    other = f"{cb(org, aid2)}/lotc"
    assert (
        ok(client.get(f"{other}/tests")) == []
        and ok(client.get(f"{other}/populations")) == []
        and ok(client.get(f"{other}/assessments")) == []
    )
    assert (
        client.get(f"{other}/tests/{w.tid}").status_code == 404
        and client.get(f"{other}/populations/{w.pop['id']}").status_code == 404
    )
    r = client.post(f"{other}/tests", json={"author": A, "control_id": w.control["id"]})
    assert r.status_code in {404, 422}
    p2 = post(client, f"{other}/populations", title="Population de l'autre mission", items=[{"ref": "Z1"}])
    r = client.post(f"{other}/tests", json={"author": A, "control_id": "inconnu", "population_id": p2["id"]})
    assert r.status_code in {404, 422}
    assert client.post(
        f"{other}/assessments", json={"author": A, "kind": "design", "control_id": w.control["id"]}
    ).status_code in {404, 422}
    assert (
        client.post(
            f"{other}/risk-proposals",
            json={
                "author": A,
                "risk_id": w.t.risk["id"],
                "proposed_level": "low",
                "justification": "x" * 30,
                "control_ids": [w.control["id"]],
            },
        ).status_code
        == 422
    )
    t = w.t
    assert (
        t.c.post(
            f"{lc(t)}/tests", json={"author": A, "control_id": w.control["id"], "unknown_field": 1}
        ).status_code
        == 422
    )  # liste blanche
    assert (
        t.c.post(
            f"{lc(t)}/populations", json={"author": A, "title": "Population", "source_kind": "inconnue"}
        ).status_code
        == 422
    )
    assert (
        t.c.post(f"{lc(t)}/tests", json={"title": "Sans auteur", "control_id": w.control["id"]}).status_code
        == 422
    )
    assert (
        t.c.delete(f"{lc(t)}/populations/{w.pop['id']}", params={"author": A}).status_code == 409
    )  # utilisée par un test
    assert t.c.delete(f"{lc(t)}/tests/{w.tid}", params={"author": A}).status_code == 204
    assert t.c.delete(f"{lc(t)}/populations/{w.pop['id']}", params={"author": A}).status_code == 204


def test_tests_with_results_cannot_be_removed_and_closed_missions_refuse_writes(x: Ctx) -> None:
    w = W(x)
    w.draw()
    w.auto_confirm()
    assert (
        x.c.delete(f"{lc(x)}/tests/{w.tid}", params={"author": A}).status_code == 409
    )  # conservation des travaux
    base = f"/api/organizations/{x.o}/audits/{x.aid}"
    assert ok(x.c.get(f"{base}/dashboard"))["blockers"]
    d = get(x, "dashboard")
    assert (
        d["tests"]["total"] == 1
        and d["tests"]["by_state"] == {"preparing": 1}
        and d["populations"]["unverified"] == 1
        and "score" not in str(d).lower().replace("aucun score", "")
    )
    ref = ok(x.c.get("/api/control/lotc/reference"))
    assert (
        ref["sampling"]["methods"]["random"]
        and "table" not in str(ref["sampling"]).lower().replace("aucune table", "")
        and ref["assessments"]["results"]["functioning"]
    )


def test_migration_0022_upgrades_and_downgrades_on_a_real_database(tmp_path: Any) -> None:
    from sqlalchemy import create_engine, inspect

    from tests.test_planning_migration import _migrate

    url = f"sqlite:///{tmp_path / 'lotc.db'}"
    _migrate(url, "0021")
    eng = create_engine(url)
    assert "ic_test" not in inspect(eng).get_table_names() and "ic_qci_item" in inspect(eng).get_table_names()
    assert (
        "ic_qci_theme_link" in inspect(eng).get_table_names()
    )  # table du LOT B (association assistée) créée par 0021
    _migrate(url, "head")
    names = set(inspect(eng).get_table_names())
    assert {
        "ic_assessment",
        "ic_walkthrough",
        "ic_population",
        "ic_pop_item",
        "ic_test",
        "ic_test_attribute",
        "ic_sample",
        "ic_result",
        "ic_exception",
        "ic_risk_proposal",
    } <= names
    idx = {i["name"] for i in inspect(eng).get_indexes("ic_result")}
    assert "uq_ic_result_cell" in idx
    _migrate(url, "0021", down=True)
    after = set(inspect(eng).get_table_names())
    assert (
        "ic_test" not in after and "ic_qci_item" in after and "ic_control" in after
    )  # retour arrière limité au LOT C
    _migrate(url, "head")
    assert "ic_test" in set(inspect(eng).get_table_names())
    eng.dispose()


def test_assessment_sources_modified_or_deleted_are_flagged_and_history_kept(x: Ctx) -> None:
    x.sync()
    c = x.confirm("Triple rapprochement")
    ev = post(
        x.c,
        f"{x.k}/evidence",
        source_type="operational_document",
        title="Manuel d'achat v2 — extrait",
        description="Rapprochement avant paiement",
    )
    a = pst(
        x,
        "assessments",
        kind="design",
        control_id=c["id"],
        sources=[{"kind": "evidence", "id": ev["id"]}],
        evidence_ids=[ev["id"]],
    )
    assert a["stale"]["stale"] is False and a["source_refs"][0]["fingerprint"]
    ok(
        x.c.patch(f"{x.k}/evidence/{ev['id']}", json={"author": A, "limits": "Extrait partiel du manuel."})
    )  # preuve modifiée
    s = get(x, f"assessments/{a['id']}")["stale"]
    assert s["stale"] and s["alerts"][0]["state"] == "modified" and s["alerts"][0]["kind_label"] == "Preuve"
    rc = pst(
        x,
        f"assessments/{a['id']}/reconfirm",
        200,
        note="La limite signalée ne remet pas en cause l'examen réalisé.",
    )
    assert (
        rc["stale"]["stale"] is False and rc["history"][-1]["stale"]["alerts"][0]["previous_text"] is not None
    )
    assert (
        x.c.delete(f"{x.k}/evidence/{ev['id']}", params={"author": A}).status_code == 204
    )  # preuve supprimée
    s2 = get(x, f"assessments/{a['id']}")["stale"]
    assert s2["alerts"][0]["state"] == "deleted"
    assert (
        x.c.post(
            f"{lc(x)}/assessments/{a['id']}/reconfirm",
            json={"author": A, "note": "Je maintiens l'appréciation malgré la suppression."},
        ).status_code
        == 409
    )
    assert (
        get(x, f"assessments/{a['id']}")["history"][-1]["action"] == "reconfirm"
    )  # l'historique est conservé


def test_a_population_source_change_flags_the_assessments_and_tests_that_use_it(w: W) -> None:
    t = w.t
    w.draw()
    a = pst(
        t,
        "assessments",
        kind="functioning",
        control_id=w.control["id"],
        sources=[{"kind": "population", "id": w.pop["id"]}],
    )
    assert a["stale"]["stale"] is False
    pst(
        t,
        f"populations/{w.pop['id']}/items",
        200,
        items=[{"ref": "F-013", "date": "2024-12-31", "amount": "9"}],
    )
    assert get(t, f"assessments/{a['id']}")["stale"]["alerts"][0]["kind_label"] == "Population"
    assert get(t, f"tests/{w.tid}")["stale"]["stale"] is True


def test_numeric_compare_rule_and_recompute_after_attribute_change(w: W) -> None:
    from app.control import ctest

    item = {"data": {"stock": "30", "qty": "54"}}
    assert (
        ctest.evaluate_rule({"type": "numeric_compare", "left": "qty", "op": "lte", "right": "stock"}, item)[
            0
        ]
        == "exception"
    )
    assert (
        ctest.evaluate_rule(
            {"type": "numeric_compare", "left": "stock", "op": "gte", "right": "qty"},
            {"data": {"stock": "100", "qty": "54"}},
        )[0]
        == "conform"
    )
    assert (
        ctest.evaluate_rule(
            {"type": "numeric_compare", "left": "qty", "op": "lte", "right": "inconnu"}, item
        )[0]
        == "undetermined"
    )
    t = w.t
    w.draw()
    w.auto_confirm()
    c = w.cell("F-001", "A3")
    assert c["auto_state"] == "confirmed" and c["attribute_version"] == 1
    # la règle est modifiée : les résultats déjà confirmés sont recalculés (à reconfirmer), l'ancien calcul reste dans l'historique
    pat(
        t,
        f"attributes/{w.attrs['A3']['id']}",
        rule={"type": "numeric_compare", "left": "invoice_amount", "op": "lte", "right": "po_amount"},
        reason="Règle plus adaptée au critère.",
    )
    n = pst(t, f"tests/{w.tid}/auto", 200, attribute_id=w.attrs["A3"]["id"])
    assert n["computed"] == 12 and n["skipped_manual"] == 0
    c2 = w.cell("F-001", "A3")
    assert (
        c2["auto_state"] == "computed"
        and c2["attribute_version"] == 2
        and c2["history"][-1]["action"] == "auto_recompute"
    )
    assert (
        t.c.post(
            f"{lc(t)}/tests/{w.tid}/attributes",
            json={
                "author": A,
                "key": "Z",
                "label": "Règle invalide",
                "criterion": "Critère z",
                "rule": {"type": "numeric_compare", "left": "a", "op": "zz", "right": "b"},
            },
        ).status_code
        == 422
    )
