"""Exports du LOT C (PDF et Excel) sur les moteurs existants : programme de tests, fiches d'appreciation, cheminement, population,
echantillon, feuille de test, registre des exceptions, synthese, conclusion et visas. Dossiers de travail : versions, sources, preuves,
dates, perimetres et limites. Aucune affirmation de conformite normative ; statistiques descriptives ; aucun score."""

import io
from datetime import UTC, datetime
from typing import Any

import openpyxl
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy.orm import Session

from app.control import assess, ctest, lotc, walk
from app.control import pop as pp
from app.core.errors import ValidationFailure
from app.imports.service import get_org
from app.persistence.models import AuditEngagement
from app.planning import xlsx_export as xl
from app.planning.pdf import _tbl
from app.reports.draft import _render_blocks
from app.reports.pdf import _clean, _styles

DOCS = {
    "program": "Programme de tests de conformité", "design": "Fiche d'appréciation de la conception", "implementation": "Fiche de vérification de la mise en œuvre",
    "walkthrough": "Fiche de cheminement d'une transaction", "population": "Documentation de la population", "sample": "Liste de l'échantillon", "sheet": "Feuille de test détaillée",
    "exceptions": "Registre des exceptions", "summary": "Synthèse des résultats", "conclusion": "Conclusion et visas",
}  # fmt: skip
DISCLAIMER = (
    "Dossier de travail produit par FinPilot AI, outil d'aide à l'audit. Les conclusions sont celles de l'auditeur (appréciations professionnelles, jamais des scores) ; "
    "les statistiques sont descriptives et ne sont pas des estimations de la population entière ; une exception n'est pas automatiquement une faiblesse du contrôle interne ; "
    "aucune conformité normative n'est affirmée ; les auteurs et visas sont déclaratifs (l'application n'authentifie pas les utilisateurs)."
)


def _s(v: Any) -> str:
    if v is None or v == "":
        return "—"
    if isinstance(v, dict):
        if set(v) >= {"from", "to"}:
            return f"{v['from']} → {v['to'] or 'en cours'}" + (
                f" (v{v['version']})" if "version" in v else ""
            )
        if "version" in v and "from" in v:
            return f"v{v['version']} : {v['from']} → {v.get('to') or 'en cours'}"
        return "; ".join(f"{k} : {_s(x)}" for k, x in v.items())
    if isinstance(v, list):
        return "; ".join(_s(x) for x in v) or "—"
    if isinstance(v, bool):
        return "oui" if v else "non"
    return str(v)


Section = dict[str, Any]


def _kv(title: str, pairs: list[tuple[str, Any]]) -> Section:
    return {"title": title, "kv": [[k, _s(v)] for k, v in pairs]}


def _table(title: str, header: list[str], rows: list[list[Any]], widths: list[int] | None = None) -> Section:
    w = widths or [round(170 / len(header))] * len(header)
    return {"title": title, "header": header, "rows": [[_s(c) for c in r] for r in rows], "widths": w}


def build(
    session: Session, e: AuditEngagement, doc: str, test_id: str | None, ref_id: str | None
) -> tuple[str, list[Section]]:
    if doc not in DOCS:
        raise ValidationFailure("Document inconnu.")
    if doc == "program":
        ts = ctest.listing(session, e)
        return DOCS[doc], [_table("Tests de conformité (programme de travail)", ["Test", "Contrôle (v testée)", "Période", "Population", "Méthode / taille", "Responsable", "Échéance", "État", "Conclusion", "Procédure"],
                                  [[t["title"], f"{t['control_title']} (v{t['control_version']})", f"{t['period_from']} → {t['period_to']}", t["population_title"], f"{t['method_label'] or '—'} / {t['sample_size'] or '—'}", t["owner"] or (t["plan_task"] or {}).get("owner_id"), t["due_date"], t["work_state_label"], t["conclusion_label"],
                                    f"{(t['procedure'] or {}).get('status')} ; préparé : {(t['procedure'] or {}).get('prepared_by') or '—'} ; revu : {(t['procedure'] or {}).get('reviewed_by') or '—'}"] for t in ts] or [["Aucun test", "", "", "", "", "", "", "", "", ""]], [24, 24, 18, 16, 16, 14, 12, 12, 16, 22])]  # fmt: skip
    if doc in {"design", "implementation"}:
        rows = [a for a in assess.listing(session, e, None, doc) if not ref_id or a["id"] == ref_id]
        secs: list[Section] = []
        for a in rows:
            secs.append(_kv(f"{a['control_title']} — v{a['control_version']}", [("Périmètre", a["scope"]), ("Période", f"{a['period_from']} → {a['period_to']}"), ("Contrôle attendu", a["expected"]), ("Contrôle constaté", a["observed"]), ("Méthodes", a["method_labels"]), ("Date de vérification", a["verified_on"]),
                                             ("Personnes rencontrées", a["people"]), ("Opérations examinées", a["operations"]), ("Documents examinés", a["documents"]), ("Systèmes", a["systems"]), ("Écarts", a["deviations"]), ("Limites", a["limits"]), ("Informations examinées", a["info_examined"]),
                                             ("Résultat (appréciation professionnelle)", a["result_label"]), ("Conclusion motivée", a["conclusion"]), ("Revue", a["effective_review_label"]), ("Sources", [f"{s['label']} (v{s['version']})" for s in a["source_refs"]]), ("Preuves", a["evidence_ids"]),
                                             ("Actualité", "OBSOLÈTE : " + "; ".join(x["state_label"] for x in a["stale"]["alerts"]) if a["stale"]["stale"] else "à jour")]))  # fmt: skip
            if a["criteria"]:
                secs.append(
                    _table(
                        "Critères d'appréciation (proposés par FinPilot, configurables ; non normatifs)",
                        ["Critère", "Origine", "État", "Justification"],
                        [
                            [
                                c["label"],
                                c["origin"],
                                assess.CRITERION_STATES[c["status"]],
                                c["justification"],
                            ]
                            for c in a["criteria"]
                        ],
                        [60, 20, 30, 60],
                    )
                )
            secs.append(
                _table(
                    "Historique",
                    ["Date", "Auteur", "Action"],
                    [[h.get("at"), h.get("by"), h.get("action") or "modification"] for h in a["history"]]
                    or [["—", "—", "—"]],
                    [50, 50, 70],
                )
            )
        return DOCS[doc], secs or [_kv("Aucune appréciation", [("Information", "Aucune fiche enregistrée.")])]
    if doc == "walkthrough":
        ws = [w for w in walk.listing(session, e) if not ref_id or w["id"] == ref_id]
        secs = []
        for w in ws:
            secs.append(
                _kv(
                    f"Transaction {w['transaction_ref']} — {w['process_title']}",
                    [
                        (
                            "Version de la cartographie",
                            f"v{w['process_version']} (courante : v{w['current_process_version']})",
                        ),
                        ("Date", w["performed_on"]),
                        ("Statut", w["status"]),
                        ("Limites", w["limits"]),
                        ("Cartographie modifiée depuis", w["process_changed"]),
                    ],
                )
            )
            secs.append(
                _table(
                    "Activités",
                    [
                        "Activité",
                        "Acteur prévu",
                        "Acteur constaté",
                        "Action constatée",
                        "Document attendu",
                        "Document retrouvé",
                        "Contrôle prévu",
                        "Contrôle constaté",
                        "Validation",
                        "Exception",
                        "Commentaire",
                    ],
                    [
                        [
                            s["label"],
                            s["expected_actor"],
                            s["actual_actor"],
                            s["actual_action"],
                            s["expected_doc"],
                            s["found_doc"],
                            s["expected_control"],
                            s["observed_control"],
                            s["validation"],
                            s["exception"],
                            s["comment"],
                        ]
                        for s in w["steps"]
                    ],
                    [18, 14, 14, 18, 14, 14, 16, 16, 12, 14, 14],
                )
            )
        return DOCS[doc], secs or [
            _kv("Aucun cheminement", [("Information", "Aucun cheminement enregistré.")])
        ]
    if doc == "population":
        ps = [p for p in pp.listing(session, e) if not ref_id or p["id"] == ref_id]
        secs = []
        for p in ps:
            q = p["quality"]
            secs.append(_kv(p["title"], [("Source", f"{p['source_kind_label']} — {p['source_label']}"), ("Version des données", p["data_version_id"]), ("Période", f"{p['period_from']} → {p['period_to']}"), ("Inclusion", p["inclusion"]), ("Exclusion", p["exclusion"]), ("Unité", p["unit"]),
                                          ("Effectif importé / déclaré", f"{q.get('count')} / {p['declared_count']}"), ("Vérification de l'auditeur", p["verification_label"]), ("Note de vérification", p["verification_note"]), ("Empreinte / version", f"{p['fingerprint']} / v{p['version']}"),
                                          ("Contrôles de qualité", q.get("flags") or "aucun constat technique"), ("Limites", p["limits"]), ("Alertes", p["alerts"])]))  # fmt: skip
        return DOCS[doc], secs or [
            _kv("Aucune population", [("Information", "Aucune population documentée.")])
        ]
    t = ctest._t(session, e, test_id) if test_id else None  # noqa: SLF001
    if doc == "exceptions":
        xs = [ctest.exception_out(session, x) for x in ctest.exceptions_of(session, e, test_id)]
        return DOCS[doc], [_table("Exceptions (résultats bruts conservés)", ["Élément", "Critère attendu", "Situation constatée", "Explication reçue", "Cause", "Effet potentiel", "Décision", "Justification", "Résultat actuel"],
                                  [[x["item_ref"], x["expected_value"], x["observed_value"], x["explanation"], ("connue : " if x["cause_known"] else "inconnue ") + _s(x["cause"]), x["effect"], x["decision_label"], x["decision_note"], x["current_result_value"]] for x in xs] or [["Aucune exception", "", "", "", "", "", "", "", ""]],
                                  [14, 22, 24, 22, 18, 16, 16, 20, 14])]  # fmt: skip
    if t is None:
        raise ValidationFailure("Test obligatoire pour ce document.")
    d = ctest.out(session, e, t, True)
    if doc == "sample":
        s = d["sample_detail"]
        secs = [_kv("Échantillon", [("Test", d["title"]), ("Méthode", s and s["method_label"]), ("Nature", s and s["kind_label"]), ("Représentativité", s and s["representativeness"]), ("Paramètres", s and s["params"]), ("Graine", s and s["seed"]), ("Population (version / empreinte)", s and f"v{s['population_version']} / {s['population_fingerprint']}"),
                                    ("Effectif de la population", s and s["population_count"]), ("Taille choisie", d["sample_size"]), ("Justification de la méthode", d["method_justification"]), ("Justification de la taille", d["size_justification"]), ("Paramètres de taille documentés", d["size_params"]), ("Limites de la méthode", s and s["limits"]), ("Population modifiée depuis", s and s["population_changed"])])]  # fmt: skip
        if s:
            secs.append(
                _table(
                    "Éléments (ordre de sélection)",
                    ["Ordre", "Référence", "Statut", "Motif"],
                    [[i["order"], i["ref"], i["status"], i.get("reason")] for i in s["items"]],
                    [20, 60, 40, 50],
                )
            )
            secs.append(
                _table(
                    "Historique de l'échantillon",
                    ["Date", "Auteur", "Action", "Motif"],
                    [[h.get("at"), h.get("by"), h.get("action"), h.get("reason")] for h in s["history"]],
                    [45, 35, 30, 60],
                )
            )
        return DOCS[doc], secs
    if doc == "sheet":
        g = ctest.grid(session, e, t.id)
        attrs = g["attributes"]
        head = [
            "Élément",
            "Date",
            "Montant",
            *[a["key"] for a in attrs],
            "Exceptions",
            "Preuves",
            "Commentaires",
        ]
        rws = []
        for r in g["rows"]:
            rws.append([r["ref"], r["date"], r["amount"], *[r["cells"][a["id"]]["value_label"] + (" (à confirmer)" if r["cells"][a["id"]].get("auto_state") == "computed" else "") for a in attrs], "oui" if r["has_exception"] else "", "; ".join(x for a in attrs for x in (r["cells"][a["id"]].get("evidence_ids") or [])), "; ".join(_s(r["cells"][a["id"]].get("comment")) for a in attrs if r["cells"][a["id"]].get("comment"))])  # fmt: skip
        return DOCS[doc], [_table("Attributs", ["Clé", "Intitulé", "Critère attendu", "Type", "Obligatoire", "Source du critère"], [[a["key"], a["label"], a["criterion"], a["check_type_label"], a["mandatory"], a["criterion_source"]] for a in attrs], [14, 40, 50, 24, 16, 26]),
                           _table("Feuille de test", head, rws or [["Aucun élément"] + [""] * (len(head) - 1)], [22, 16, 16, *[max(10, int(60 / max(1, len(attrs))))] * len(attrs), 14, 18, 30])]  # fmt: skip
    st = d["statistics"]
    if doc == "summary":
        cov = d["coverage"]
        return DOCS[doc], [_kv("Synthèse (statistiques descriptives)", [("Test", d["title"]), ("Contrôle (version testée / courante)", f"v{d['control_version']} / v{d['current_control_version']}"), ("Taille de la population", st["population_size"]), ("Éléments sélectionnés", st["selected"]), ("Éléments examinés", st["examined"]),
                                                                       ("Entièrement testés", st["fully_tested"]), ("Partiellement testés", st["partially_tested"]), ("Non testables", st["not_testable_items"]), ("Éléments avec au moins une exception", st["items_with_exception"]),
                                                                       ("Résultats d'attributs en exception", st["exception_results"]), ("Résultats non applicables", st["na_results"]), ("Résultats non conclus", st["unconcluded_results"]), ("Lecture", st["note"])]),
                           _table("Taux par attribut (dénominateur affiché)", ["Attribut", "Exceptions", "Dénominateur (testés)", "Taux d'exception (%)", "Non testés", "Impossibles à tester"], [[v["label"], v["exceptions"], v["denominator"], v["exception_rate"], v["not_tested"], v["cannot_test"]] for v in st["per_attribute"].values()], [50, 20, 30, 30, 20, 20]),
                           _kv("Taux distincts", [("Éléments avec exception / examinés", f"{st['rates']['items_with_exception_rate']['numerator']} / {st['rates']['items_with_exception_rate']['denominator']} = {st['rates']['items_with_exception_rate']['rate']} %"), ("Complétude des travaux", f"{st['rates']['completeness_rate']['numerator']} / {st['rates']['completeness_rate']['denominator']} = {st['rates']['completeness_rate']['rate']} %"),
                                                  ("Exceptions par décision", st["exceptions_by_decision"])]),  # fmt: skip
                           _kv("Couverture temporelle", [("Période visée", cov["target_period"]), ("Intervalles couverts", cov["covered"]), ("Périodes non couvertes", cov["uncovered"]), ("Jours couverts / visés", f"{cov['covered_days']} / {cov['target_days']}"), ("Hors exercice", cov["outside_exercise"]), ("Date intermédiaire", cov["intermediate_date"]), ("Versions du contrôle", cov["control_versions"]), ("Note", cov["note"])])]  # fmt: skip
    c = d["conclusion_text"] or {}
    rv = d["review"] or {}
    return DOCS[doc], [_kv("Conclusion du test", [("Test", d["title"]), ("Contrôle (version testée)", f"{d['control_title']} v{d['control_version']}"), ("Objectif", d["objective"]), ("Périmètre", d["scope"]), ("Période", f"{d['period_from']} → {d['period_to']}"), ("Méthode / taille", f"{d['method_label']} / {d['sample_size']}"),
                                                    ("Conclusion de l'auditeur", d["conclusion_label"]), ("Justification", c.get("justification")), ("Limites", c.get("limits") or d["limits"]), ("Éléments probants", c.get("evidence")), ("Travaux complémentaires", c.get("followup")), ("Résultats (extrait)", c.get("results")), ("Exceptions", c.get("exceptions")),
                                                    ("Actualité", "; ".join(d["stale"]["reasons"]) or "à jour")]),  # fmt: skip
                       _kv("Revue et visas (déclaratifs)", [("Préparateur", (d["procedure"] or {}).get("prepared_by")), ("Réviseur", (d["procedure"] or {}).get("reviewed_by")), ("État de travail", d["work_state_label"]), ("Soumis par / le", f"{rv.get('submitted_by')} / {rv.get('submitted_at')}"), ("Dernière revue", f"{rv.get('state')} — {rv.get('note')}"),
                                                           ("Instantané figé (feuille de travail)", d["workpaper_ids"]), ("La revue est indépendante du résultat professionnel", "oui")]),  # fmt: skip
                       _table("Historique des revues", ["Date", "Par", "Action", "Note"], [[h.get("at"), h.get("by"), h.get("action"), h.get("note")] for h in rv.get("history", [])] or [["—", "—", "—", "—"]], [45, 35, 30, 60])]  # fmt: skip


def render_pdf(
    session: Session,
    org_id: str,
    e: AuditEngagement,
    doc: str,
    test_id: str | None = None,
    ref_id: str | None = None,
    builder: Any = None,
    disclaimer: str | None = None,
) -> bytes:
    org = get_org(session, org_id)
    title, secs = (builder or build)(session, e, doc, test_id, ref_id)
    sty = _styles()
    buf = io.BytesIO()
    foot = f"{title} · {e.title}"

    def footer(canvas: Any, d: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.drawString(18 * mm, 10 * mm, _clean(foot)[:150])
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {d.page}")
        canvas.restoreState()

    pdf = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=title[:100],
        author="FinPilot AI",
    )
    el: list[Any] = [Spacer(1, 30), Paragraph(_clean(title), sty["title"]), Paragraph(_clean(e.title), sty["h2"]), Paragraph(_clean(org.company_name or org.name), sty["body"]),
                     Paragraph(_clean(f"Exercice {e.date_from} → {e.date_to} · devise {e.currency} · généré le {datetime.now(UTC):%d/%m/%Y %H:%M} UTC"), sty["small"]), Spacer(1, 6), Paragraph(_clean(disclaimer or DISCLAIMER), sty["small"])]  # fmt: skip
    for s in secs:
        el.append(Paragraph(_clean(s["title"]), sty["h2"]))
        if "kv" in s:
            el += _render_blocks([_tbl(["Élément", "Valeur"], s["kv"], [55, 115])], sty)
        else:
            el += _render_blocks([_tbl(s["header"], s["rows"], s["widths"])], sty)
    pdf.build(el, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def build_xlsx(
    session: Session, e: AuditEngagement, doc: str, test_id: str | None = None, ref_id: str | None = None, builder: Any = None, disclaimer: str | None = None
) -> bytes:
    title, secs = (builder or build)(session, e, doc, test_id, ref_id)
    wb = openpyxl.Workbook()
    first = wb.active
    if first is not None:
        wb.remove(first)
    s = xl.Sheet(wb, "Identification", ["Élément", "Valeur"], [40, 100])
    for k, v in [
        ("Document", title),
        ("Mission", e.title),
        ("Exercice", f"{e.date_from} → {e.date_to}"),
        ("Devise", e.currency),
        ("Généré le (UTC)", f"{datetime.now(UTC):%Y-%m-%d %H:%M}"),
        ("Avertissement", disclaimer or DISCLAIMER),
    ]:
        s.add([k, v])
    used: set[str] = {"Identification"}
    for i, sec in enumerate(secs):
        name = (
            (sec["title"][:28] or f"Feuille {i + 1}")
            .replace("/", "-")
            .replace(":", "-")
            .replace("?", "")
            .replace("*", "")
        )
        while name in used:
            name = name[:26] + f"_{i}"
        used.add(name)
        if "kv" in sec:
            sh = xl.Sheet(wb, name, ["Élément", "Valeur"], [40, 100])
            for k, v in sec["kv"]:
                sh.add([k, v])
        else:
            sh = xl.Sheet(wb, name, sec["header"], [max(12, w * 2) for w in sec["widths"]])
            for r in sec["rows"]:
                sh.add(r)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


_ = lotc  # noqa: F841  (module conserve pour extensions d'export)
