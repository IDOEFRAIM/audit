"""Exports du LOT F (PDF et Excel) sur les moteurs existants : matrice complete / par cycle, registre et fiches de constats, limitations,
exceptions, recommandations, reponses de la direction, syntheses par cycle et globale, RAPPORT des faiblesses, dossier interne.
Chaque document porte mission, perimetre, version, date de generation, statut de revue ; les inconnues sont signalees ; aucun score ;
aucune affirmation de conformite normative."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.control import consol, finding, lotc, matrix, report
from app.control import lotc_exports as lx
from app.core.errors import ValidationFailure
from app.imports.service import get_org
from app.persistence.lotc_models import IcException
from app.persistence.lotf_models import IcCycleConclusion, IcFinding
from app.persistence.models import AuditEngagement
from app.planning import common as cm

DOCS = {
    "matrix": "Matrice complète des risques et des contrôles", "matrix_cycle": "Matrice des risques et des contrôles par cycle", "findings": "Registre des constats", "finding_sheets": "Fiches individuelles de constat",
    "limitations": "Registre des limitations des travaux", "exceptions": "Synthèse des exceptions", "recommendations": "Registre des recommandations", "responses": "Synthèse des réponses de la direction", "cycles": "Synthèse d'évaluation par cycle",
    "global": "Synthèse globale des travaux", "report": "Rapport des faiblesses du contrôle interne", "internal": "Dossier interne de justification",
}  # fmt: skip
_kv, _table, _s = lx._kv, lx._table, lx._s  # noqa: SLF001
Section = dict[str, Any]


def _stamp(e: AuditEngagement) -> str:
    return f"Mission : {e.title} · exercice {e.date_from} → {e.date_to}"


def _matrix_rows(session: Session, e: AuditEngagement, cycle: str | None) -> list[list[Any]]:
    m = matrix.matrix(session, e, view="control")
    fs = [f for f in session.scalars(select(IcFinding).where(IcFinding.engagement_id == e.id, IcFinding.removed_at.is_(None)))]
    rows = []
    for c in m["by_control"]:
        if cycle and cycle not in (c.get("cycle_keys") or []):
            continue
        cid = c.get("control_id") or c.get("id")
        mine = [f for f in fs if cid in (f.control_ids or [])]
        lc = c.get("lotc") or {}
        rows.append([", ".join(c.get("cycle_keys") or []) or "—", c.get("title"), ", ".join(str(r.get("title", r)) if isinstance(r, dict) else str(r) for r in c.get("risks", [])[:3]) or "—", c.get("execution_mode_label") or c.get("execution_mode"), c.get("frequency") or "—",
                     (lc.get("design") or {}).get("label"), (lc.get("implementation") or {}).get("label"), (lc.get("functioning") or {}).get("label"), len(lc.get("tests") or []),
                     sum(int(t.get("exceptions") or 0) for t in lc.get("tests") or []), "; ".join(f"{f.ref} ({finding.QUALIFICATIONS[f.qualification]})" for f in mine) or "—", "OUI" if lc.get("stale_any") else "à jour"])  # fmt: skip
    return rows


def build(session: Session, e: AuditEngagement, doc: str, test_id: str | None, ref_id: str | None) -> tuple[str, list[Section]]:
    if doc not in DOCS:
        raise ValidationFailure("Document inconnu.")
    fs = [f for f in session.scalars(select(IcFinding).where(IcFinding.engagement_id == e.id, IcFinding.removed_at.is_(None)).order_by(IcFinding.created_at))]
    outs = [finding.finding_out(session, e, f, True) for f in fs]
    if doc in {"matrix", "matrix_cycle"}:
        cyc = ref_id if doc == "matrix_cycle" else None
        rows = _matrix_rows(session, e, cyc)
        return DOCS[doc] + (f" — cycle {cyc}" if cyc else ""), [_kv("Identification", [("Mission", e.title), ("Périmètre", f"cycle {cyc}" if cyc else "tous les cycles"), ("Nature", "Projection calculée des objets existants (aucune copie de conclusions) ; contrôle partagé compté une fois")]),
                                                                _table("Contrôles, évaluations et constats", ["Cycle", "Contrôle", "Risques", "Nature", "Fréquence", "Conception", "Mise en œuvre", "Fonctionnement", "Tests", "Exceptions", "Constats", "Source modifiée"], rows or [["—"] * 12], [14, 34, 34, 16, 14, 18, 18, 18, 8, 10, 36, 14])]
    if doc == "findings":
        return DOCS[doc], [_kv("Lecture", [("Mission", e.title), ("Avertissement", finding.NOTE)]),
                           _table("Constats (qualification, revue, communication et actualité indépendantes)", ["Réf.", "Intitulé", "Catégories", "Qualification", "Sévérité", "Revue", "Communication", "Actualité", "Version"],
                                  [[o["ref"], o["title"], o["category_labels"], o["qualification_label"], o["severity_label"], o["review_label"], o["communication_label"], o["freshness"]["label"], f"v{o['version']}"] for o in outs] or [["Aucun constat", *([""] * 8)]], [12, 44, 30, 26, 16, 18, 22, 22, 8])]
    if doc in {"finding_sheets", "internal"}:
        secs: list[Section] = []
        for o in outs:
            if ref_id and o["id"] != ref_id:
                continue
            secs.append(_kv(f"{o['ref']} — {o['title']}", [("Qualification / sévérité / revue", f"{o['qualification_label']} / {o['severity_label']} / {o['review_label']}"), ("Cycles / catégories", f"{', '.join(o['cycle_keys']) or '—'} / {', '.join(o['category_labels']) or '—'}"), ("Critère", (o["criterion"] or {}).get("text")),
                                                          ("Source du critère", (o["criterion"] or {}).get("source")), ("Condition constatée", (o["condition"] or {}).get("text")), ("Cause", f"{o['cause_label']}" + (f" — {o['cause'].get('text')}" if o["cause"].get("text") else "")),
                                                          ("Effets", (o["effect"] or {}).get("text")), ("Montants (jamais sommés)", [f"{a['amount']} {a['currency']} ({'observé' if a['nature'] == 'observed' else 'estimation'}) : {a['source']}" for a in (o["effect"] or {}).get("amounts") or []] or "Impact financier non quantifié"),
                                                          ("Périmètre / période", f"{o['scope_text'] or '—'} / {o['period_from'] or '?'} → {o['period_to'] or '?'}"), ("Limites", o["limits"]), ("Justification de la qualification", o["qualification_note"]),
                                                          ("Justification de la sévérité", (o["severity"] or {}).get("justification")), ("Significative (décision motivée)", (o["severity"] or {}).get("significant")), ("Contrôles compensatoires", o["compensating"]),
                                                          ("Recommandations", [f"{r['ref']} : {r['text']} — réponse : {r['response']['state_label']}" for r in o["recommendations"]] or "Aucune"), ("Résultats sources associés", [f"{lk['source_kind_label']} : {lk['label']} ({lk['freshness']})" for lk in o["links"]])]
                                 + ([("Contradictions", o["contradictions"]), ("Historique", [f"{h['at'][:10]} {h['by']} {h['action']}" for h in o["history"]])] if doc == "internal" else [])))  # fmt: skip
        return DOCS[doc], secs or [_kv("Aucun constat", [("Information", "Aucun constat enregistré.")])]
    if doc == "limitations":
        lims = [i for i in consol.items(session, e) if i["category"] in {"limitation", "gap"}]
        return DOCS[doc], [_table("Limitations des travaux et lacunes documentaires (distinctes des faiblesses)", ["Catégorie", "Élément", "Détail", "État", "Décision"], [[i["category_label"], i["label"], i["detail"], i["state"], i["decision"]["label"] if i["decision"] else "—"] for i in lims] or [["Aucune", "", "", "", ""]], [30, 70, 60, 14, 30])]
    if doc == "exceptions":
        rows = [[x.item_ref, x.decision, x.expected_value, x.observed_value, (x.raw or {}).get("value") or "exception", x.explanation, x.decision_note] for x in session.scalars(select(IcException).where(IcException.engagement_id == e.id, IcException.removed_at.is_(None)))]
        return DOCS[doc], [_table("Exceptions (résultat brut conservé ; une exception n'est pas une faiblesse)", ["Élément", "Décision", "Attendu", "Constaté", "Résultat brut", "Explication", "Motivation"], rows or [["Aucune exception", *([""] * 6)]], [18, 16, 36, 36, 14, 40, 40])]
    if doc in {"recommendations", "responses"}:
        rows = []
        for o in outs:
            for r in o["recommendations"]:
                rows.append([r["ref"], o["ref"], r["text"], r["service"], r["priority"], r["owner_proposed"], r["due_proposed"], r["response"]["state_label"], r["response"].get("comments"), "oui" if r["accepted_by_management"] else "non (aucun accord documenté)", r["response"].get("action_proposed")])
        hdr = ["Réf.", "Constat", "Recommandation", "Service", "Priorité", "Responsable proposé", "Échéance proposée", "Réponse", "Commentaires", "Acceptée par la direction", "Action proposée"]
        return DOCS[doc], [_table("Recommandations (proposées par l'auditeur) et réponses (jamais présumées)", hdr, rows or [["Aucune", *([""] * 10)]], [12, 10, 50, 20, 10, 20, 16, 22, 30, 22, 30])]
    if doc == "cycles":
        rows = [[s["cycle_key"], s["risks"], s["objectives"], s["controls"], s["controls_evaluated"], s["controls_not_evaluated"], s["tests"], s["tests_not_concluded"], s["exceptions"], s["potential_findings"], s["confirmed_weaknesses"], s["limitations"], s["gaps"], s["sources_changed"], s["conclusion"]["label"]] for s in report.cycle_synthesis(session, e)]
        return DOCS[doc], [_table("Synthèse par cycle (aucun score ; l'absence de faiblesse confirmée ne démontre pas l'efficacité)", ["Cycle", "Risques", "Objectifs", "Contrôles", "Évalués", "Non évalués", "Tests", "Non conclus", "Exceptions", "Potentiels", "Confirmées", "Limitations", "Lacunes", "Sources modifiées", "Appréciation"], rows or [["—"] * 15], [14, 10, 10, 10, 10, 10, 8, 10, 10, 10, 10, 12, 10, 12, 30])]
    if doc == "global":
        d = consol.dashboard(session, e)
        concl = [report.conclusion_out(c) for c in session.scalars(select(IcCycleConclusion).where(IcCycleConclusion.engagement_id == e.id, IcCycleConclusion.removed_at.is_(None)))]
        return DOCS[doc], [_kv("Travaux et résultats (distincts)", [("Éléments du centre de consolidation", d["items"]), ("Constats", d["findings"]), ("Propositions de rapprochement (non appliquées)", d["proposals"]), ("Lecture", d["reading_note"])]),
                           _table("Appréciations motivées par cycle", ["Cycle", "Résultat", "Appréciation", "Points ouverts", "Revue"], [[c["cycle_key"], c["label"], c["text"], c["open_points"], c["review_state"]] for c in concl] or [["Aucune appréciation de cycle", "", "", "", ""]], [20, 36, 80, 40, 14]),
                           _kv("Avertissement", [("Opinion d'audit", "Aucune opinion d'audit n'est produite ; la validation par cycle et la clôture de l'étape III relèvent du LOT G.")])]
    # rapport
    reps = report.reports(session, e)
    r = next((x for x in reps if x.id == ref_id), reps[-1] if reps else None)
    if r is None:
        c = report.build_content(session, e, "management", [], [f.id for f in fs if f.qualification == "confirmed"], list(report.SECTIONS))
        head = "PRÉVISUALISATION — DOCUMENT NON ENREGISTRÉ, NON REVU"
        meta = [("Statut", head), ("Version", "—")]
    else:
        c = r.content
        meta = [("Statut", report.report_out(r)["mention"] or report.REPORT_STATES[r.state]), ("Version", f"v{r.version}"), ("Niveau", "Dossier interne" if r.level == "internal" else "Rapport destiné à la direction"), ("Généré le", cm.now().isoformat()[:0] + str(r.generated_at)[:16])]
    sections = c.get("sections") or list(report.SECTIONS)
    secs2: list[Section] = [_kv("Page de garde", [("Titre", r.title if r else "Rapport des faiblesses du contrôle interne"), *meta, ("Mission", c["mission"]), ("Exercice", c["period"]), ("Devise", c["currency"]), ("Avertissement", c["disclaimer"])])]
    if "methodology" in sections:
        secs2.append(_kv(report.SECTIONS["methodology"], [("Méthodologie", c["methodology"]), ("Périmètre (cycles)", c["cycles"] or "tous")]))
    if "summary" in sections:
        secs2.append(_kv(report.SECTIONS["summary"], list(c["summary"].items())))
        secs2.append(_table("Synthèse par cycle (aucun score)", ["Cycle", "Contrôles", "Évalués", "Tests", "Exceptions", "Potentiels", "Confirmées", "Limitations", "Appréciation"], [[s["cycle_key"], s["controls"], s["controls_evaluated"], s["tests"], s["exceptions"], s["potential_findings"], s["confirmed_weaknesses"], s["limitations"], s["conclusion"]["label"]] for s in c["cycle_synthesis"]] or [["—"] * 9], [16, 14, 14, 12, 14, 14, 16, 16, 40]))
    if "weaknesses" in sections:
        for w in c["weaknesses"]:
            secs2.append(_kv(f"{w['ref']} — {w['title']}", [("Cycles / processus", f"{', '.join(w['cycles']) or '—'} / {', '.join(w['processes']) or '—'}"), ("Importance appréciée", w["severity"] + (" — qualifiée significative par l'auditeur" if w["significant"] else "")), ("Critère", w["criterion"]), ("Situation constatée", w["condition"]),
                                                              ("Cause", f"{w['cause_state']} : {w['cause']}"), ("Conséquences", w["effects"]), ("Montants (non sommés)", w["amounts"]), ("Risques associés", w["risks"]), ("Éléments probants", w["evidence"]), ("Contrôles compensatoires", w["compensating"] or "Aucun documenté"),
                                                              ("Limites", w["limits"]), ("Recommandations", [f"{r_['ref']} : {r_['text']}" for r_ in w["recommendations"]] or "Aucune"), ("Réponses de la direction", [f"{r_['ref']} : {r_['response_state']}" for r_ in w["recommendations"]] or "Aucune"), ("Revue", w["review"])]))
        if not c["weaknesses"]:
            secs2.append(_kv(report.SECTIONS["weaknesses"], [("Information", "Aucune faiblesse confirmée dans le périmètre retenu. Cela ne démontre pas que le contrôle interne est efficace.")]))
    if "limitations" in sections:
        secs2.append(_table(report.SECTIONS["limitations"], ["Limitation", "Détail"], [[x["label"], x["detail"]] for x in c["limitations"]] or [["Aucune limitation enregistrée", ""]], [90, 90]))
    if "missing" in sections:
        secs2.append(_table(report.SECTIONS["missing"], ["Information à obtenir", "Détail"], [[x["label"], x["detail"]] for x in c["missing"]] or [["Aucune", ""]], [90, 90]))
    if c.get("potential_findings"):
        secs2.append(_table("DOSSIER INTERNE — constats potentiels (non confirmés)", ["Réf.", "Intitulé", "Cause", "Contradictions", "Limites"], [[w["ref"], w["title"], w["cause"], w.get("contradictions"), w["limits"]] for w in c["potential_findings"]], [14, 60, 40, 40, 40]))
    return DOCS[doc], secs2


def render_pdf(session: Session, org_id: str, e: AuditEngagement, doc: str, test_id: str | None = None, ref_id: str | None = None) -> bytes:
    get_org(session, org_id)
    return lx.render_pdf(session, org_id, e, doc, test_id, ref_id, builder=build, disclaimer=report.DISCLAIMER)


def build_xlsx(session: Session, e: AuditEngagement, doc: str, test_id: str | None = None, ref_id: str | None = None) -> bytes:
    return lx.build_xlsx(session, e, doc, test_id, ref_id, builder=build, disclaimer=report.DISCLAIMER)


_ = lotc
