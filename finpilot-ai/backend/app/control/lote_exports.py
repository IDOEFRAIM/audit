"""Exports du LOT E (PDF et Excel) sur les moteurs existants : 13 documents de travail. Sources, versions, periodes, preuves, decisions et
limites inclus ; aucune affirmation de conformite normative ; aucun rapport global des faiblesses (lot F)."""

from typing import Any

from sqlalchemy.orm import Session

from app.control import ctest, itg, lote, org, recon, sod
from app.control import lotc_exports as lx
from app.core.errors import ValidationFailure
from app.imports.service import get_org
from app.persistence.models import AuditEngagement

DOCS = {
    "systems": "Inventaire des systèmes significatifs", "system_process": "Matrice des systèmes et processus", "questionnaire": "Questionnaire d'appréciation informatique", "accounts": "Registre des accès examinés",
    "access_sod": "Synthèse des incompatibilités informatiques", "changes": "Registre des changements examinés", "backups": "Synthèse des sauvegardes et restaurations", "interfaces": "Cartographie des interfaces",
    "recon": "Résultats de rapprochement entre systèmes", "tests": "Feuilles de tests informatiques", "assessments": "Fiches d'appréciation par domaine", "dependencies": "Matrice des dépendances informatiques",
    "limits": "Synthèse des exceptions et limites",
}  # fmt: skip
DISCLAIMER = (
    "Dossier de travail produit par FinPilot AI, outil d'aide à l'audit. Les calculs sont déterministes ; les décisions, appréciations et conclusions sont celles de l'auditeur. Aucun score de maturité "
    "informatique ; un domaine hors périmètre n'est pas satisfaisant ; un type de compte n'est pas une irrégularité ; une déficience informatique n'invalide pas automatiquement les contrôles applicatifs ; "
    "aucune conformité normative n'est affirmée ; les auteurs et visas sont déclaratifs (aucune authentification)."
)
_kv, _table = lx._kv, lx._table  # noqa: SLF001
Section = dict[str, Any]


def _params(p: dict[str, Any]) -> dict[str, Any]:
    q = dict(p)
    per = q.pop("period", None) or {}
    q["période"] = f"du {per.get('from') or '…'} au {per.get('to') or '…'}" if (per.get("from") or per.get("to")) else "non restreinte"
    return q


def build(session: Session, e: AuditEngagement, doc: str, test_id: str | None, ref_id: str | None) -> tuple[str, list[Section]]:
    if doc not in DOCS:
        raise ValidationFailure("Document inconnu.")
    syss = itg.systems(session, e)
    if doc == "systems":
        rows = [[s["name"], s["kind_label"], s["scope"]["significance_label"], s["scope"]["significance_note"], f"{s['scope']['period_from'] or '—'} → {s['scope']['period_to'] or '—'}", s["scope"]["app_version"],
                 ", ".join(f"{d['label']} : {d['state_label']}" for d in s["scope"]["domains"]), s["scope"]["access_limits"], s["missing_labels"]] for s in syss]
        return DOCS[doc], [_table("Systèmes (étape II) et périmètre d'audit informatique — la significativité est une décision motivée de l'auditeur", ["Système", "Type", "Significativité", "Motivation", "Période", "Version", "Domaines", "Limites d'accès", "Informations manquantes"],
                                  rows or [["Aucun système", *([""] * 8)]], [20, 14, 18, 28, 20, 12, 40, 22, 26])]  # fmt: skip
    if doc == "system_process":
        rows = [[s["name"], ", ".join(p["title"] for p in s["processes"]) or "—", ", ".join(s.get("cycle_keys") or []) or "—", ", ".join(c["title"] for c in s["controls"]) or "—", s["financial_data"], s["technical_owner"]] for s in syss]
        return DOCS[doc], [_table("Systèmes × processus × contrôles", ["Système", "Processus", "Cycles", "Contrôles associés", "Données financières", "Responsable technique"], rows or [["Aucun système", "", "", "", "", ""]], [24, 40, 22, 44, 32, 24])]
    if doc == "questionnaire":
        rows = []
        for s in syss:
            for d in s["scope"]["domains"]:
                a = itg.latest_it_assessment(session, e, s["id"], d["domain"])
                ab = lote.assessment_brief(session, e, a) if a else None
                rows.append([s["name"], d["label"], d["state_label"], d.get("justification"), ab["label"] if ab else "Non évalué", "OBSOLÈTE" if ab and ab["stale"] else ("à jour" if ab else "—"), ab["limits"] if ab else None])
        return DOCS[doc], [_table("Appréciation par système et domaine (aucun score)", ["Système", "Domaine", "Périmètre", "Justification d'exclusion", "Appréciation", "Actualité", "Limites"], rows or [["—"] * 7], [22, 28, 26, 30, 24, 14, 36])]
    if doc == "accounts":
        rows = [[a["account_ref"], a["person"] or "(propriétaire inconnu)", a["function"], a["profile"], a["kind_label"], a["status_label"], f"{a['granted_on'] or '?'} → {a['disabled_on'] or '—'}", a["rights_declared"], a["rights_observed"], a["verification_label"], a["source"]] for a in itg.accounts(session, e)]
        return DOCS[doc], [_table("Comptes et droits examinés (le type de compte n'est jamais une irrégularité en soi)", ["Compte", "Personne", "Fonction", "Profil", "Type", "Statut", "Période", "Droits déclarés", "Droits constatés", "Vérification", "Source"], rows or [["Aucun compte", *([""] * 10)]], [16, 18, 16, 16, 14, 12, 22, 22, 22, 14, 20])]
    if doc == "access_sod":
        cands = itg.access_candidates(session, e)["candidates"]
        sods = [c for c in sod.listing(session, e) if any(r["type"] == "it_access" for x in c["resp_a"] + c["resp_b"] for r in x["routes"])]
        return DOCS[doc], [_table("Divergences organisation / accès (candidats à examiner)", ["Compte", "Personne", "Situation", "Détail", "Limites"], [[c["account"], c["person"], c["label"], c["detail"], c["limits"]] for c in cands] or [["Aucun candidat", "", "", "", ""]], [20, 20, 40, 60, 40]),
                           _table("Cumuls potentiels (moteur LOT D) mobilisant des droits informatiques confirmés", ["Personne", "Règle", "État", "Bases"], [[c["subject"], f"{c['rule_key']} v{c['rule_version']}", c["state_label"], c["bases"]] for c in sods] or [["Aucun", "", "", ""]], [30, 30, 30, 40])]
    if doc == "changes":
        rows = [[r["ref"], r["system"], r["title"], r["data"].get("change_kind"), r["data"].get("requested_on"), r["data"].get("authorization"), r["data"].get("authorized_by"), r["data"].get("tests_done"), r["data"].get("validated_on"), r["data"].get("deployed_on"),
                 f"{r['data'].get('version_from') or '?'} → {r['data'].get('version_to') or '?'}", r["status_label"], r["notes"]] for r in itg.records(session, e, "change")]
        return DOCS[doc], [_table("Changements examinés (un changement urgent n'est pas automatiquement une exception)", ["Réf.", "Système", "Description", "Nature", "Demande", "Autorisation", "Autorisé par", "Tests", "Validation", "Mise en prod.", "Versions", "Statut", "Notes"], rows or [["Aucun changement", *([""] * 12)]], [10, 14, 22, 12, 12, 14, 14, 10, 12, 12, 16, 12, 30])]
    if doc == "backups":
        rows = []
        for s in syss:
            bs = itg.backup_status(session, e, s["id"])
            rows.append([s["name"], "oui" if bs["declared"] else "non", "oui" if bs["documented"] else "non", "oui" if bs["observed"] else "non", "oui" if bs["restore_tested"] else "NON (non testée)", bs["failures"], bs["note"]])
        recs = [[r["system"], r["kind_label"], r["title"], r["status_label"], r["data"], r["limits"]] for r in itg.records(session, e) if r["kind"] in {"backup", "restore", "job", "incident"}]
        return DOCS[doc], [_table("Sauvegardes : déclarée / documentée / constatée / restauration testée", ["Système", "Déclarée", "Documentée", "Constatée", "Restauration testée", "Échecs", "Lecture"], rows or [["—"] * 7], [24, 14, 16, 14, 24, 12, 60]),
                           _table("Enregistrements d'exploitation", ["Système", "Type", "Intitulé", "Statut", "Données", "Limites"], recs or [["Aucun", "", "", "", "", ""]], [20, 18, 30, 14, 60, 30])]
    if doc == "interfaces":
        m = itg.interfaces_map(session, e)
        names = {s["id"]: s["name"] for s in m["systems"]}
        return DOCS[doc], [_table("Interfaces entre systèmes (déclarées étape II / documentées)", ["Source", "Destination", "Libellé", "État"], [[names.get(x["source_system_id"], x.get("target_name")), names.get(x["dest_system_id"], x.get("target_name")), x["label"], "Documentée" if x["state"] == "documented" else "Déclarée seulement"] for x in m["edges"]] or [["Aucune interface", "", "", ""]], [40, 40, 60, 30]),
                           _table("Détail des interfaces documentées", ["Interface", "Nature des données", "Fréquence", "Mode", "Contrôles"], [[i["title"], i["data_nature"], i["frequency"], i["mode"], i["controls"]] for i in m["documented"]] or [["Aucune", "", "", "", ""]], [36, 30, 20, 20, 70])]
    if doc == "recon":
        runs = recon.listing(session, e)
        secs: list[Section] = []
        for r in runs:
            if ref_id and r["id"] != ref_id:
                continue
            c = r["counts"] or {}
            secs.append(_kv(f"Rapprochement {r['run_hash'][:8] if r['run_hash'] else r['id'][:8]} — {r['source']} → {r['dest']}", [("Versions des jeux (source / destination)", f"v{r['source_version']} / v{r['dest_version']}"), ("Empreintes", f"{r['source_fingerprint']} / {r['dest_fingerprint']}"), ("Paramètres figés", _params(r["params"])),
                                                                                                                                       ("Tailles", r["sizes"]), ("Résultats", {recon.CATEGORIES[k]: v for k, v in c.items()}), ("Informations manquantes", r["missing_info"]), ("Décisions de l'auditeur", [f"{d['category']}/{d['key']} : {recon.DECISIONS[d['decision']]} — {d['note']}" for d in r["decisions"]]),
                                                                                                                                       ("Actualité", "; ".join(r["stale"]["reasons"]) or "à jour"), ("Lecture", r["note"])]))  # fmt: skip
        return DOCS[doc], secs or [_kv("Aucun rapprochement", [("Information", "Aucun rapprochement exécuté.")])]
    if doc == "tests":
        if test_id:
            return lx.build(session, e, "sheet", test_id, None)
        ctl_ids = {c.id for c in itg.app_controls(session, e)}
        ts = [t for t in ctest.listing(session, e) if t["control_id"] in ctl_ids]
        return DOCS[doc], [_table("Tests des contrôles informatiques / applicatifs (utiliser test_id pour la feuille détaillée)", ["Test", "Contrôle (v testée)", "Période", "État", "Conclusion", "Exceptions"], [[t["title"], f"{t['control_title']} (v{t['control_version']})", f"{t['period_from']} → {t['period_to']}", t["work_state_label"], t["conclusion_label"], t["stats"]["exception_results"]] for t in ts] or [["Aucun test", "", "", "", "", ""]], [50, 44, 26, 20, 26, 12])]
    if doc == "assessments":
        ass = [a for a in lote.listing(session, e) if not ref_id or a["id"] == ref_id]
        return DOCS[doc], [_kv(f"{a['kind_label']} — {a['title']}", [("Système / domaine", f"{a['system_id']} / {a['domain_label']}"), ("Contrôle", a["control_id"]), ("Périmètre", a["scope"]), ("Période", f"{a['period_from']} → {a['period_to']}"), ("Tests", a["test_ids"]), ("Enregistrements", a["record_ids"]),
                                                                    ("Informations manquantes", a["missing_info"]), ("Travaux complémentaires", a["complementary_work"]), ("Contrôles compensatoires", a["compensating_notes"]), ("Dépendances non évaluées", a.get("dependencies_not_evaluated")), ("Limites", a["limits"]),
                                                                    ("Résultat (appréciation professionnelle)", a["result_label"]), ("Conclusion motivée", a["conclusion"]), ("Revue", a["effective_review_label"]), ("Actualité", "; ".join(a["stale"]["reasons"]) or "à jour")]) for a in ass] or [_kv("Aucune appréciation", [("Information", "Aucune fiche.")])]  # fmt: skip
    if doc == "dependencies":
        m = itg.dependency_matrix(session, e)
        rows = []
        for r in m["rows"]:
            rows.append([r["control"], f"v{r['control_version']}", r["declared_mode"], r["system"], " ; ".join(f"{c['label']} : {c['dependency']}" + (f" ({c['assessment']['label']}{', OBSOLÈTE' if c['assessment']['stale'] else ''})" if c["assessment"] else "") for c in r["domains"]), len(r["tests"]), r["unassessed_dependencies"]])
        return DOCS[doc], [_table("Contrôles applicatifs × systèmes × domaines (dépendances confirmées par l'auditeur ; « not_assessed » n'est pas « sans dépendance »)", ["Contrôle", "Version", "Nature déclarée", "Système", "Domaines (dépendance / appréciation)", "Tests", "Non évaluées"], rows or [["Aucun contrôle applicatif", *([""] * 6)]], [30, 10, 16, 20, 90, 10, 12])]
    d = lote.lot_f_contract(session, e)
    return DOCS[doc], [_kv("Synthèse (aucun constat définitif ; lot F)", [("Faiblesses potentielles à examiner", len(d["potential_weaknesses"])), ("Exceptions confirmées", len(d["confirmed_exceptions"])), ("Cumuls constatés", len(d["observed_cumuls"])), ("Contrôles insuffisamment évalués", len(d["insufficiently_assessed"])),
                                                                          ("Limitations des travaux", len(d["work_limitations"])), ("Alertes de réexamen", len(d["alerts"])), ("Lecture", d["status"])]),
                       _table("Limitations des travaux", ["Type", "Détail"], [[x.get("kind"), x.get("note") or x.get("limits") or x.get("title")] for x in d["work_limitations"]] or [["Aucune", ""]], [40, 130]),
                       _table("Alertes de réexamen (aucun effet automatique)", ["Système", "Raisons", "Contrôles", "Tests", "Appréciations"], [[a["system"], a["reasons"], [c["title"] for c in a["impacted"]["controls"]], [t["title"] for t in a["impacted"]["tests"]], len(a["impacted"]["assessments"])] for a in d["alerts"]] or [["Aucune", "", "", "", ""]], [26, 70, 36, 36, 14])]  # fmt: skip


def render_pdf(session: Session, org_id: str, e: AuditEngagement, doc: str, test_id: str | None = None, ref_id: str | None = None) -> bytes:
    get_org(session, org_id)
    return lx.render_pdf(session, org_id, e, doc, test_id, ref_id, builder=build, disclaimer=DISCLAIMER)


def build_xlsx(session: Session, e: AuditEngagement, doc: str, test_id: str | None = None, ref_id: str | None = None) -> bytes:
    return lx.build_xlsx(session, e, doc, test_id, ref_id, builder=build, disclaimer=DISCLAIMER)


_ = org
