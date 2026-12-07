"""Exports du LOT D (PDF et Excel) sur les moteurs du LOT C : matrice des responsabilites, regles d'incompatibilite retenues, registre des
candidats, fiches d'analyse, controles compensatoires, regles d'autorisation, delegations, resolutions d'autorites, feuilles de test des
autorisations (extension de l'export du LOT C), exceptions, fiches d'appreciation, synthese.

Chaque document porte mission, perimetre, periode, regles et versions, sources, preuves, informations manquantes, resultats, decisions,
limites et etat de revue. Aucune affirmation de conformite normative ; aucun rapport global des faiblesses (lot F)."""

from typing import Any

from sqlalchemy.orm import Session

from app.control import authz, ctest, lotd, sod
from app.control import lotc_exports as lx
from app.control import sod_reference as ref
from app.core.errors import ValidationFailure
from app.imports.service import get_org
from app.persistence.models import AuditEngagement

DOCS = {
    "sod_matrix": "Matrice des responsabilités", "sod_rules": "Bibliothèque des règles d'incompatibilité retenues", "sod_candidates": "Registre des candidats de cumul",
    "sod_files": "Fiches d'analyse des cumuls", "sod_comp": "Synthèse des contrôles compensatoires", "auth_rules": "Registre des règles d'autorisation", "auth_delegations": "Registre des délégations",
    "auth_resolutions": "Résultats de résolution des autorités", "auth_sheet": "Feuille de test des autorisations", "auth_exceptions": "Synthèse des exceptions d'autorisation",
    "assessments": "Fiches d'appréciation (séparation des tâches, autorisations)", "summary": "Synthèse de la séparation des tâches et des autorisations",
}  # fmt: skip
DISCLAIMER = (
    "Dossier de travail produit par FinPilot AI, outil d'aide à l'audit. La détection est informatique et déterministe ; les décisions, appréciations et conclusions sont celles de l'auditeur. "
    "Un cumul calculé à partir de responsabilités déclarées n'est pas nécessairement un cumul exercé ; un cumul ou une exception n'est pas automatiquement une faiblesse significative ; "
    "une absence de candidat ne démontre pas l'absence de cumul ; aucune conformité normative n'est affirmée ; les auteurs et visas sont déclaratifs (aucune authentification)."
)
_s = lx._s  # noqa: SLF001
_kv = lx._kv  # noqa: SLF001
_table = lx._table  # noqa: SLF001
Section = dict[str, Any]


def _ov(o: dict[str, Any]) -> str:
    labels = {"overlap": "Chevauchement établi", "unknown": "Incertitude temporelle (dates manquantes)", "disjoint": "Périodes successives"}
    d = f" du {o['from']} au {o['to']}" if o.get("from") else ""
    return f"{labels.get(o.get('state', ''), o.get('state'))}{d} — {o.get('explanation') or ''}"


def _src(sources: list[dict[str, Any]]) -> str:
    return "; ".join(f"{s.get('kind')}:{str(s.get('id'))[:8]}" + (f"/{s['ref']}" if s.get("ref") else "") for s in sources) or "—"


def build(session: Session, e: AuditEngagement, doc: str, test_id: str | None, ref_id: str | None) -> tuple[str, list[Section]]:
    if doc not in DOCS:
        raise ValidationFailure("Document inconnu.")
    if doc == "sod_matrix":
        m = sod.matrix(session, e, "person")
        cols = list(m["natures"])
        rows = []
        for r in m["rows"]:
            cells = [", ".join(f"{'/'.join(c['activities'])} [{'+'.join(c['bases'])}]" for c in r["cells"].get(n, [])) or "non renseigné" for n in cols]
            rows.append([r["label"], ", ".join(r.get("functions", [])) or "—", *cells, ", ".join(f"{c['rule']}:{c['state_label']}" for c in r["candidates"]) or "—"])
        return DOCS[doc], [_table("Matrice des responsabilités (personne × nature) — « non renseigné » n'est pas une absence certaine", ["Personne", "Fonctions", *m["natures"].values(), "Candidats"], rows or [["Aucune responsabilité", *([""] * (len(cols) + 2))]], [22, 18, *([14] * len(cols)), 18]),
                           _kv("Informations à compléter", [("Responsabilités sans acteur", len(m["without_actor"])), ("Activités non classées", len(m["unclassified"])), ("Homonymes", m["homonyms"]), ("Note", m["note"])])]  # fmt: skip
    if doc == "sod_rules":
        rs = [sod.rule_out(r) for r in sod.rules_of(session, e)]
        return DOCS[doc], [_kv("Bibliothèque", [("Version de la bibliothèque FinPilot", ref.LIBRARY_VERSION), ("Statut", ref.LIBRARY_NOTE)]),
                           _table("Règles adoptées dans la mission", ["Clé", "Intitulé", "Natures", "Périmètre", "Version", "État", "Décision", "Origine"],
                                  [[r["key"], r["title"], f"{r['nature_a_label']} / {r['nature_b_label']}", r["scope_label"], f"v{r['version']}", r["state_label"], f"{r['decided_by'] or '—'} : {r['decision_note'] or '—'}", r["origin"]] for r in rs] or [["Aucune règle adoptée", "", "", "", "", "", "", ""]], [14, 40, 30, 28, 10, 22, 40, 14])]  # fmt: skip
    cands = [c for c in sod.listing(session, e) if not ref_id or c["id"] == ref_id]
    if doc == "sod_candidates":
        return DOCS[doc], [_table("Candidats de cumul (détection déterministe ; aucune conclusion)", ["Personne", "Règle (version)", "Périmètre", "Chevauchement", "Bases", "État", "Revue", "Informations manquantes"],
                                  [[c["subject"], f"{c['rule_key']} v{c['rule_version']}", c["scope_label"], c["overlap"].get("state") + (f" {c['overlap'].get('from')}→{c['overlap'].get('to')}" if c["overlap"].get("from") else ""), c["bases"], c["state_label"], c["review_label"], c["missing"]] for c in cands] or [["Aucun candidat", "", "", "", "", "", "", ""]], [24, 22, 36, 26, 22, 24, 16, 46]),
                           _kv("Lecture", [("Avertissement", sod.NOTE)])]  # fmt: skip
    if doc == "sod_files":
        secs: list[Section] = []
        for c in cands:
            full = sod.cand_out(session, e, sod._cand(session, e, c["id"]))  # noqa: SLF001
            secs.append(_kv(f"{c['subject']} — {c['rule_key']} v{c['rule_version']} — {c['state_label']}", [("Explication du moteur", c["explanation"]), ("Responsabilité A", [f"{x['nature_label']} : {', '.join(x['activities'])} ({', '.join(x['bases'])})" for x in c["resp_a"]]),
                                                                                                          ("Responsabilité B", [f"{x['nature_label']} : {', '.join(x['activities'])} ({', '.join(x['bases'])})" for x in c["resp_b"]]), ("Voies de provenance A", [r["type_label"] + (f" via {r['via']}" if r.get("via") else "") for x in c["resp_a"] for r in x["routes"]]),
                                                                                                          ("Voies de provenance B", [r["type_label"] + (f" via {r['via']}" if r.get("via") else "") for x in c["resp_b"] for r in x["routes"]]), ("Période de chevauchement", _ov(c["overlap"])), ("Sources", _src(c["sources"])), ("Preuves", c["evidence_ids"]), ("Risques", c["risk_ids"]),
                                                                                                          ("Situation attendue", full["file"]["expected_situation"]), ("Situation identifiée", full["file"]["identified_situation"]), ("Éléments corroborants", full["file"]["corroboration"]), ("Explications obtenues", full["file"]["explanations"]),
                                                                                                          ("Contradictions", full["file"]["contradictions"]), ("Droits informatiques", full["file"]["it_rights"]), ("Informations manquantes", c["missing"] + ([full["file"]["info_needed"]] if full["file"]["info_needed"] else [])),
                                                                                                          ("Contrôles compensatoires", [f"{x['view'].get('title')} ({x['view'].get('verification')})" for x in full["compensating"]]), ("Limites", c["limits"]), ("Décision motivée", f"{c['decided_by'] or '—'} ({c['decided_at'] or '—'}) : {c['decision_note'] or '—'}"),
                                                                                                          ("Revue", f"{c['review_label']} — {c['review_by'] or '—'}"), ("Actualité", c["stale"].get("reason") or "à jour"), ("Signalé pour le lot F", c["lot_f_flag"])]))  # fmt: skip
        return DOCS[doc], secs or [_kv("Aucune fiche", [("Information", "Aucun candidat.")])]
    if doc == "sod_comp":
        rows = []
        for c in cands:
            full = sod.cand_out(session, e, sod._cand(session, e, c["id"]))  # noqa: SLF001
            for x in full["compensating"]:
                v = x["view"]
                rows.append([c["subject"], c["rule_key"], v.get("title"), f"v{v.get('version')}" if v.get("version") else "—", v.get("design", {}).get("label"), v.get("implementation", {}).get("label"), v.get("functioning", {}).get("label"), len(v.get("tests", [])), v.get("exceptions_in_tests"), v.get("verification"), c["state_label"]])
        return DOCS[doc], [_table("Contrôles compensatoires associés (le candidat initial est toujours conservé)", ["Personne", "Règle", "Contrôle", "Version", "Conception", "Mise en œuvre", "Fonctionnement", "Tests", "Exceptions", "Vérification", "État du candidat"], rows or [["Aucun contrôle compensatoire associé", *([""] * 10)]], [18, 12, 30, 10, 18, 18, 18, 10, 12, 30, 22])]  # fmt: skip
    if doc == "auth_rules":
        rs = [authz.rule_out(session, e, r) for r in authz.rules_of(session, e)]
        chk = authz.rule_set_checks(session, e)
        return DOCS[doc], [_table("Règles d'autorisation structurées (à partir de l'étape II ; aucun seuil générique)", ["Clé", "Opération", "Autorité(s) / mode", "Intervalle", "Validité", "Source (procédure v)", "Base", "Statut", "Version"],
                                  [[r["key"], r["operation"], "; ".join(a["name"] for a in r["authorities"]) + " — " + (r["mode_label"] or ""), r["interval"], f"{r['valid_from'] or '—'} → {r['valid_to'] or '—'}", f"{r['procedure_title'] or 'directe'} (v{r['procedure_version'] or '—'})", r["basis"], r["status_label"] + (" : " + "; ".join(r["errors"] + r["ambiguities"] + r["stale"]) if r["errors"] or r["ambiguities"] or r["stale"] else ""), f"v{r['version']}"] for r in rs] or [["Aucune règle structurée", *([""] * 8)]], [12, 24, 40, 30, 24, 30, 12, 36, 10]),
                           _kv("Cohérence de l'ensemble", [("Chevauchements", chk["overlaps"]), ("Lacunes de couverture (n'impliquent pas l'absence d'autorisation requise)", chk["gaps"]), ("Contradictions non résolues", chk["contradictions"]), ("Note", authz.NOTE)])]  # fmt: skip
    if doc == "auth_delegations":
        ds = [authz.delegation_out(session, e, d) for d in authz.delegations_of(session, e)]
        dc = authz.delegation_set_checks(session, e)
        return DOCS[doc], [_table("Délégations structurées", ["Délégant", "Délégataire", "Pouvoir / périmètre", "Montant max.", "Validité", "Source", "Sous-délégation", "État", "Alertes"],
                                  [[d["from"], d["to"], f"{d['power'] or ''} {d['scope'] or ''}", f"{d['max_amount'] or '—'} {d['currency'] or ''}", f"{d['valid_from'] or '?'} → {d['valid_to'] or '?'}", d["source"] or "(aucune)", d["subdelegation"], d["state"], d["errors"] + d["warnings"] + d["stale"]] for d in ds] or [["Aucune délégation structurée", *([""] * 8)]], [20, 20, 40, 20, 26, 26, 16, 14, 50]),
                           _kv("Cohérence de l'ensemble", [("Délégations concurrentes", dc["concurrent"]), ("Chaînes circulaires", dc["circular"]), ("Pouvoirs potentiellement supérieurs", dc["higher_than_delegator"]), ("Sous-délégations non établies", dc["subdelegation_unverified"])])]  # fmt: skip
    # tests d'autorisation
    auth_tests = [t for t in ctest.listing(session, e) if any((a.rule or {}).get("type", "").startswith("auth_") for a in ctest.attributes_of(session, e, t["id"])) and (not test_id or t["id"] == test_id)]
    if doc == "auth_sheet":
        if test_id:
            return lx.build(session, e, "sheet", test_id, None)
        return DOCS[doc], [_table("Tests d'autorisation (utiliser test_id pour la feuille détaillée)", ["Test", "Contrôle", "Période", "État", "Conclusion", "Exceptions"], [[t["title"], t["control_title"], f"{t['period_from']} → {t['period_to']}", t["work_state_label"], t["conclusion_label"], t["stats"]["exception_results"]] for t in auth_tests] or [["Aucun test", "", "", "", "", ""]], [50, 36, 28, 22, 28, 14])]  # fmt: skip
    if doc == "auth_resolutions":
        rows = []
        for t in auth_tests:
            attrs = {a.id: a for a in ctest.attributes_of(session, e, t["id"])}
            for r in ctest.results_of(session, e, t["id"]):
                attr = attrs.get(r.attribute_id)
                if not attr or not (attr.rule or {}).get("type", "").startswith("auth_") or not r.auto:
                    continue
                inp: dict[str, Any] = r.auto.get("inputs") or {}
                rows.append([t["title"], r.item_ref, attr.label, inp.get("opération"), inp.get("amount"), inp.get("currency"), inp.get("date"), inp.get("résolution"), inp.get("règle"), inp.get("autorités attendues"), inp.get("approbateur constaté") or inp.get("validations constatées"), r.auto.get("result"), r.auto.get("undetermined_reason") or "", r.auto_state or "saisi"])  # fmt: skip
        return DOCS[doc], [_table("Résolutions et résultats calculés (règle, version, données, provenance conservées ; à confirmer par l'auditeur)", ["Test", "Opération", "Attribut", "Nature", "Montant", "Devise", "Date", "Résolution", "Règle", "Autorité attendue", "Constatée", "Résultat calculé", "Indétermination", "État"], rows or [["Aucun résultat calculé", *([""] * 13)]], [16, 12, 22, 16, 12, 8, 12, 18, 14, 22, 20, 12, 30, 12])]  # fmt: skip
    if doc == "auth_exceptions":
        rows = []
        for t in auth_tests:
            for x in ctest.exceptions_of(session, e, t["id"]):
                rows.append([t["title"], x.item_ref, x.expected_value, x.observed_value, (x.raw or {}).get("value") or "exception", x.decision, x.explanation, x.decision_note, x.review_state])
        return DOCS[doc], [_table("Exceptions d'autorisation (résultat brut conservé ; aucune qualification automatique en faiblesse)", ["Test", "Opération", "Attendu", "Constaté", "Résultat brut", "Décision", "Explication", "Motivation", "Revue"], rows or [["Aucune exception", *([""] * 8)]], [24, 14, 28, 28, 14, 14, 30, 30, 12])]  # fmt: skip
    if doc == "assessments":
        ass = lotd.list_assessments(session, e)
        secs = []
        for a in ass:
            secs.append(_kv(f"{a['kind_label']} — {a['title']}", [("Périmètre", a["scope"]), ("Période", f"{a['period_from']} → {a['period_to']}"), ("Risques", a["risk_ids"]), ("Candidats examinés", [f"{c['rule']}: {c['state_label']}" for c in a["candidates"]]), ("Tests", a["test_ids"]),
                                                                  ("Exceptions", [f"{x['item']}: {x['decision']}" for x in a["exceptions"]]), ("Contrôles compensatoires / notes", a["compensating_notes"]), ("Preuves", a["evidence_ids"]), ("Limites", a["limits"]), ("Résultat (appréciation professionnelle)", a["result_label"]),
                                                                  ("Conclusion motivée", a["conclusion"]), ("Revue", a["effective_review_label"]), ("Actualité", "; ".join(a["stale"]["reasons"]) or "à jour"), ("Lecture", a["note"])]))  # fmt: skip
        return DOCS[doc], secs or [_kv("Aucune appréciation", [("Information", "Aucune fiche enregistrée.")])]
    d = lotd.dashboard(session, e)
    return DOCS[doc], [_kv("Séparation des tâches", [(k, v) for k, v in d["sod"].items() if k != "reading_note"]), _kv("Autorisations et validations", [(k, v) for k, v in d["authorization"].items() if k != "reading_note"]),
                       _kv("Appréciations et risque", [("Appréciations", d["assessments"]), ("Propositions d'actualisation du risque", d["risk_proposals"]), ("Décisions sur le caractère provisoire", d["risk_basis"])]), _kv("Lecture", [("Avertissement", d["reading_note"])])]  # fmt: skip


def render_pdf(session: Session, org_id: str, e: AuditEngagement, doc: str, test_id: str | None = None, ref_id: str | None = None) -> bytes:
    get_org(session, org_id)
    return lx.render_pdf(session, org_id, e, doc, test_id, ref_id, builder=build, disclaimer=DISCLAIMER)


def build_xlsx(session: Session, e: AuditEngagement, doc: str, test_id: str | None = None, ref_id: str | None = None) -> bytes:
    return lx.build_xlsx(session, e, doc, test_id, ref_id, builder=build, disclaimer=DISCLAIMER)
