"""Controles informatiques (LOT E) : perimetre par systeme, comptes et droits, enregistrements d'examen (changements, sauvegardes,
exploitation, rapports, parametrages), interfaces, dependances CONFIRMEES, alertes de propagation, tableau de bord, matrice.

Le logiciel structure, rapproche et signale ; l'auditeur decide. `kn_system` (etape II) reste l'UNIQUE referentiel des systemes. Rien
n'est deduit du type d'un compte, aucune significativite n'est calculee, un domaine hors perimetre n'est jamais « satisfaisant », une
sauvegarde reussie ne prouve pas la restauration, un rapport genere automatiquement n'est pas une preuve suffisante, et la propagation
d'alertes ne produit jamais de conclusion, de hausse de risque ni d'invalidation retroactive. Aucun score de maturite informatique."""

import hashlib
import json
from collections import Counter
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.control import evid, org
from app.control import pop as pp
from app.core.errors import ConflictError, ValidationFailure
from app.knowledge import structure as st2
from app.persistence.control_models import IcControl
from app.persistence.knowledge_models import KnActor, KnEvidence, KnProcess, KnSystem
from app.persistence.lotc_models import IcAssessment, IcPopulation, IcTest
from app.persistence.lote_models import IcItAccount, IcItDependency, IcItInterface, IcItRecord, IcItScope
from app.persistence.models import AuditEngagement
from app.planning import common as cm

DOMAINS = {"access": "Gestion des accès", "change": "Gestion des changements", "operations": "Exploitation et sauvegardes", "interfaces": "Interfaces et échanges de données"}
DEP_DOMAINS = {**DOMAINS, "data_reliability": "Fiabilité des données produites"}
ACCOUNT_KINDS = {"individual": "Compte individuel", "shared": "Compte partagé", "technical": "Compte technique", "privileged": "Compte privilégié"}
ACCOUNT_STATUS = {"active": "Actif", "disabled": "Désactivé", "unknown": "Statut inconnu"}
VERIFICATION = {"declared": "Déclaré", "documented": "Documenté", "observed": "Constaté", "verified": "Vérifié sur pièce"}
RECORD_KINDS = {"change": "Changement", "backup": "Sauvegarde", "restore": "Test de restauration", "job": "Traitement planifié", "incident": "Incident", "report": "Rapport informatique", "parameter": "Paramétrage d'un contrôle applicatif"}
CHANGE_KINDS = {"application": "Changement applicatif", "parameter": "Changement de paramétrage", "fix": "Correction", "migration": "Migration", "urgent": "Changement urgent", "interface": "Modification d'interface"}
PRESENCE = {"documented": "Documenté", "observed": "Constaté", "declared": "Déclaré seulement", "none_found": "Effectivement absent", "not_provided": "Non communiqué", "inaccessible": "Inaccessible", "not_examined": "Non encore examiné"}
SCOPE_EDITABLE = ["period_from", "period_to", "app_version", "modules", "environment", "sites", "process_ids", "data_examined", "domains_in", "access_limits"]
ACCOUNT_EDITABLE = ["account_ref", "person_id", "function_id", "profile", "rights_declared", "rights_observed", "account_kind", "status", "granted_on", "modified_on", "disabled_on", "granted_by", "last_activity", "person_left_on", "verification", "business_meaning", "source", "evidence_ids"]
RECORD_EDITABLE = ["ref", "title", "occurred_on", "period_from", "period_to", "status", "control_ids", "data", "evidence_ids", "limits"]
IFACE_EDITABLE = ["source_system_id", "dest_system_id", "title", "data_nature", "frequency", "mode", "trigger", "owner", "controls", "recon_config", "evidence_ids"]
NOTE = (
    "Aucun score de maturité informatique. Un domaine hors périmètre n'est pas « satisfaisant » ; un type de compte (partagé, technique, privilégié) n'est "
    "jamais une irrégularité en soi ; un droit technique ne prouve pas son usage ; une sauvegarde réussie ne prouve pas la restauration ; une déficience "
    "informatique ne démontre pas l'inefficacité de tous les contrôles applicatifs."
)


def _iso(d: Any) -> str | None:
    return d.isoformat() if d else None


def _d(v: Any, what: str) -> date | None:
    if v in (None, ""):
        return None
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError as exc:
        raise ValidationFailure(f"{what} : date invalide (AAAA-MM-JJ).") from exc


def _h(obj: Any) -> str:
    return hashlib.sha1(json.dumps(obj, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()[:40]  # noqa: S324


def _hist(row: Any, author: str, action: str, **extra: Any) -> None:
    row.history = [*(row.history or []), {"at": cm.now().isoformat(), "by": author, "action": action, **extra}]


def _system(session: Session, e: AuditEngagement, sid: str) -> KnSystem:
    s_: KnSystem = cm.get_row(session, KnSystem, sid, e, "Système")
    if s_.removed_at is not None:
        raise ValidationFailure("Système retiré.")
    return s_


def system_fingerprint(s_: KnSystem) -> str:
    return _h([s_.name, s_.kind, s_.function, s_.business_owner_id, s_.technical_owner, s_.process_ids, s_.user_profiles, s_.interfaces, s_.controls, s_.access_management, s_.backups, s_.logging, s_.change_procedure, s_.financial_data])


def _ev(session: Session, e: AuditEngagement, ids: Any) -> list[str]:
    return cm.ids_in_mission(session, KnEvidence, list(ids or []), e, "Preuve")


# ------------------------------------------------------------------ perimetre
def _scope(session: Session, e: AuditEngagement, sid: str) -> IcItScope | None:
    return session.scalars(select(IcItScope).where(IcItScope.engagement_id == e.id, IcItScope.system_id == sid, IcItScope.removed_at.is_(None))).first()


def _domain_list(v: Any) -> list[str]:
    out = []
    for d in v or []:
        if d not in DOMAINS and not str(d).startswith("custom:"):
            raise ValidationFailure("Domaine inconnu (" + ", ".join(DOMAINS) + " ; domaine propre préfixé « custom: »).")
        out.append(str(d))
    return list(dict.fromkeys(out))


def set_scope(session: Session, e: AuditEngagement, author: str, system_id: str, reason: str | None = None, **f: Any) -> IcItScope:
    """Definit ou modifie le perimetre informatique d'un systeme (versionne, ancien etat conserve). Une modification apres des appreciations
    les signale « a revoir » sans modifier leurs resultats."""
    svc.ensure_open(e)
    sysrow = _system(session, e, system_id)
    sc = _scope(session, e, system_id)
    c = {k: v for k, v in f.items() if k in SCOPE_EDITABLE or k in {"domains_out"}}
    for k in ("period_from", "period_to"):
        if k in c:
            c[k] = _d(c[k], k)
    if "domains_in" in c:
        c["domains_in"] = _domain_list(c["domains_in"])
    if "domains_out" in c:
        outs = []
        for x in c["domains_out"] or []:
            dom = x.get("domain") if isinstance(x, dict) else None
            if dom not in DOMAINS and not str(dom).startswith("custom:"):
                raise ValidationFailure("Domaine exclu inconnu.")
            if len(str(x.get("justification") or "").strip()) < 15:
                raise ValidationFailure("Un domaine exclu exige une justification (15 caractères) : il n'est jamais présenté comme satisfaisant.")
            outs.append({"domain": dom, "justification": x["justification"]})
        c["domains_out"] = outs
        if set(c.get("domains_in", sc.domains_in if sc else [])) & {o["domain"] for o in outs}:
            raise ValidationFailure("Un domaine ne peut pas être à la fois retenu et exclu.")
    if "process_ids" in c:
        c["process_ids"] = cm.ids_in_mission(session, KnProcess, list(c["process_ids"] or []), e, "Processus")
    pf, pt = c.get("period_from", sc.period_from if sc else None), c.get("period_to", sc.period_to if sc else None)
    if pf and pt and pt < pf:
        raise ValidationFailure("Période incohérente.")
    if sc is None:
        sc = IcItScope(engagement_id=e.id, system_id=system_id, created_by=author, history=[], source_fingerprint=system_fingerprint(sysrow), **c)
        session.add(sc)
        session.flush()
        _hist(sc, author, "create")
        cm.record(session, e, "ic_it_scope", sc.id, "create", None, {"system": sysrow.name}, author)
    else:
        ch = {k: v for k, v in c.items() if getattr(sc, k) != v}
        if not ch:
            return sc
        why = cm.clean(reason, "Justification de la modification du périmètre", 10)
        _hist(sc, author, "update", version=sc.version, reason=why, previous={k: (_iso(getattr(sc, k)) if isinstance(getattr(sc, k), date) else getattr(sc, k)) for k in ch})
        for k, v in ch.items():
            setattr(sc, k, v)
        sc.version += 1
        sc.source_fingerprint = system_fingerprint(sysrow)
        cm.record(session, e, "ic_it_scope", sc.id, "update", None, {"version": sc.version}, author, justification=why)
    session.commit()
    return sc


def decide_significance(session: Session, e: AuditEngagement, author: str, system_id: str, significant: bool, note: str | None) -> IcItScope:
    """Decision MOTIVEE de significativite (jamais calculee)."""
    svc.ensure_open(e)
    sysrow = _system(session, e, system_id)
    why = cm.clean(note, "Motivation de la décision de significativité", 20)
    sc = _scope(session, e, system_id) or set_scope(session, e, author, system_id)
    old = sc.significant
    sc.significant, sc.significance_note = significant, why
    _hist(sc, author, "significance", **{"from": old, "to": significant, "note": why})
    cm.record(session, e, "ic_it_scope", sc.id, "significance", {"significant": old}, {"significant": significant, "system": sysrow.name}, author, justification=why)
    session.commit()
    return sc


def add_system_change(session: Session, e: AuditEngagement, author: str, system_id: str, **f: Any) -> IcItScope:
    """Changement pendant l'exercice (version, migration, parametrage, droits, prestataire, interface, incident, regles) : les
    appreciations et tests restent associes a la version et a la periode effectivement examinees."""
    svc.ensure_open(e)
    _system(session, e, system_id)
    kind = f.get("kind")
    kinds = {"version", "migration", "parameter", "rights", "provider", "interface", "incident", "rules"}
    if kind not in kinds:
        raise ValidationFailure("Nature de changement inconnue (" + ", ".join(sorted(kinds)) + ").")
    on = _d(f.get("date"), "Date du changement")
    if on is None and not str(f.get("date_unknown_note") or "").strip():
        raise ValidationFailure("Date du changement obligatoire (une date inconnue se documente dans date_unknown_note).")
    sc = _scope(session, e, system_id) or set_scope(session, e, author, system_id)
    entry = {"kind": kind, "date": _iso(on), "description": cm.clean(f.get("description"), "Description", 5), "version_from": f.get("version_from"), "version_to": f.get("version_to"), "evidence_ids": _ev(session, e, f.get("evidence_ids")), "by": author, "at": cm.now().isoformat()}
    sc.changes = [*(sc.changes or []), entry]
    sc.version += 1
    _hist(sc, author, "system_change", entry=entry)
    cm.record(session, e, "ic_it_scope", sc.id, "system_change", None, {"kind": kind}, author)
    session.commit()
    return sc


def scope_out(session: Session, e: AuditEngagement, sc: IcItScope | None, sysrow: KnSystem) -> dict[str, Any]:
    domains = [{"domain": d, "label": DOMAINS[d], "state": ("retained" if sc and d in (sc.domains_in or []) else ("excluded" if sc and any(o["domain"] == d for o in sc.domains_out or []) else "not_decided"))} for d in DOMAINS]
    for d in domains:
        d["state_label"] = {"retained": "Retenu pour examen", "excluded": "Exclu (justifié) — non évalué", "not_decided": "À décider"}[d["state"]]
        if d["state"] == "excluded" and sc:
            d["justification"] = next(o["justification"] for o in sc.domains_out if o["domain"] == d["domain"])
    stale = bool(sc and sc.source_fingerprint != system_fingerprint(sysrow))
    return {
        "system_id": sysrow.id, "significant": sc.significant if sc else None, "significance_label": "Non décidée" if not sc or sc.significant is None else ("Significatif" if sc.significant else "Non significatif (décision motivée)"),
        "significance_note": sc.significance_note if sc else None, "scope_id": sc.id if sc else None, "period_from": _iso(sc.period_from) if sc else None, "period_to": _iso(sc.period_to) if sc else None, "app_version": sc.app_version if sc else None,
        "modules": sc.modules if sc else [], "environment": sc.environment if sc else None, "sites": sc.sites if sc else [], "process_ids": sc.process_ids if sc else [], "data_examined": sc.data_examined if sc else [], "domains": domains,
        "access_limits": sc.access_limits if sc else None, "changes": sc.changes if sc else [], "version": sc.version if sc else 0, "history": sc.history if sc else [], "source_changed": stale,
        "source_note": "Le système (étape II) a été modifié depuis la décision de périmètre : à reconfirmer." if stale else None,
    }  # fmt: skip


def systems(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Inventaire = `kn_system` (etape II) + perimetre d'audit ; aucune duplication."""
    out = []
    scopes = {s_.system_id: s_ for s_ in session.scalars(select(IcItScope).where(IcItScope.engagement_id == e.id, IcItScope.removed_at.is_(None)))}
    procs = {p.id: p.title for p in session.scalars(select(KnProcess).where(KnProcess.engagement_id == e.id))}
    for base in st2.systems(session, e):
        row = session.get(KnSystem, base["id"])
        if row is None:
            continue
        ctrls = [c for c in session.scalars(select(IcControl).where(IcControl.engagement_id == e.id, IcControl.removed_at.is_(None))) if row.id in (c.system_ids or [])]
        out.append({**base, "scope": scope_out(session, e, scopes.get(row.id), row), "processes": [{"id": p, "title": procs.get(p, p)} for p in base["linked_process_ids"]], "controls": [{"id": c.id, "title": c.title, "execution_mode": c.execution_mode, "risk_ids": c.risk_ids} for c in ctrls],
                    "accounts": session.scalars(select(IcItAccount).where(IcItAccount.system_id == row.id, IcItAccount.removed_at.is_(None))).all().__len__()})  # fmt: skip
    return out


# ------------------------------------------------------------------ comptes et droits
def _acc(session: Session, e: AuditEngagement, aid: str) -> IcItAccount:
    a: IcItAccount = cm.get_row(session, IcItAccount, aid, e, "Compte")
    if a.removed_at is not None:
        raise ValidationFailure("Compte retiré.")
    return a


def _check_account(session: Session, e: AuditEngagement, f: dict[str, Any]) -> dict[str, Any]:
    c = {k: v for k, v in f.items() if k in ACCOUNT_EDITABLE}
    for k in ("granted_on", "modified_on", "disabled_on", "last_activity", "person_left_on"):
        if k in c:
            c[k] = _d(c[k], k)
    for k, allowed, what in (("account_kind", ACCOUNT_KINDS, "Type de compte"), ("status", ACCOUNT_STATUS, "Statut"), ("verification", VERIFICATION, "Vérification")):
        if k in c and c[k] not in allowed:
            raise ValidationFailure(f"{what} inconnu.")
    for k in ("person_id", "function_id"):
        if c.get(k):
            cm.get_row(session, KnActor, c[k], e, "Acteur")
    if "evidence_ids" in c:
        c["evidence_ids"] = _ev(session, e, c["evidence_ids"])
    if "business_meaning" in c:
        out = []
        for m in c["business_meaning"] or []:
            if not isinstance(m, dict) or m.get("nature") not in org.NATURES:
                raise ValidationFailure("Signification métier : nature de responsabilité connue obligatoire (" + ", ".join(org.NATURES) + ").")
            if m.get("process_id"):
                cm.get_row(session, KnProcess, m["process_id"], e, "Processus")
            out.append({"nature": m["nature"], "process_id": m.get("process_id"), "note": m.get("note")})
        c["business_meaning"] = out
    if c.get("granted_on") and c.get("disabled_on") and c["disabled_on"] < c["granted_on"]:
        raise ValidationFailure("Désactivation antérieure à l'attribution.")
    return c


def create_account(session: Session, e: AuditEngagement, author: str, system_id: str, **f: Any) -> IcItAccount:
    svc.ensure_open(e)
    _system(session, e, system_id)
    c = _check_account(session, e, f)
    c["account_ref"] = cm.clean(c.get("account_ref"), "Identifiant du compte")
    a = IcItAccount(engagement_id=e.id, system_id=system_id, created_by=author, history=[], **c)
    session.add(a)
    session.flush()
    _hist(a, author, "create")
    cm.record(session, e, "ic_it_account", a.id, "create", None, {"account": a.account_ref}, author)
    session.commit()
    return a


def update_account(session: Session, e: AuditEngagement, aid: str, author: str, reason: str | None = None, **f: Any) -> IcItAccount:
    svc.ensure_open(e)
    a = _acc(session, e, aid)
    c = _check_account(session, e, f)
    ch = {k: v for k, v in c.items() if getattr(a, k) != v}
    if not ch:
        return a
    why = cm.clean(reason, "Justification de la modification", 10)
    _hist(a, author, "update", version=a.version, reason=why, previous={k: (_iso(getattr(a, k)) if isinstance(getattr(a, k), date) else getattr(a, k)) for k in ch})
    for k, v in ch.items():
        setattr(a, k, v)
    a.version += 1
    cm.record(session, e, "ic_it_account", a.id, "update", None, {"version": a.version}, author, justification=why)
    session.commit()
    return a


def remove_account(session: Session, e: AuditEngagement, aid: str, author: str) -> None:
    svc.ensure_open(e)
    a = _acc(session, e, aid)
    a.removed_at = cm.now()
    cm.record(session, e, "ic_it_account", a.id, "remove", None, None, author)
    session.commit()


def account_out(session: Session, a: IcItAccount, names: dict[str, str] | None = None) -> dict[str, Any]:
    names = names or {}
    return {
        "id": a.id, "system_id": a.system_id, "account_ref": a.account_ref, "person_id": a.person_id, "person": names.get(a.person_id or ""), "function_id": a.function_id, "function": names.get(a.function_id or ""), "profile": a.profile,
        "rights_declared": a.rights_declared, "rights_observed": a.rights_observed, "account_kind": a.account_kind, "kind_label": ACCOUNT_KINDS.get(a.account_kind), "status": a.status, "status_label": ACCOUNT_STATUS.get(a.status),
        "granted_on": _iso(a.granted_on), "modified_on": _iso(a.modified_on), "disabled_on": _iso(a.disabled_on), "granted_by": a.granted_by, "last_activity": _iso(a.last_activity), "person_left_on": _iso(a.person_left_on),
        "verification": a.verification, "verification_label": VERIFICATION.get(a.verification), "business_meaning": a.business_meaning, "source": a.source, "evidence_ids": a.evidence_ids, "version": a.version, "history": a.history,
    }  # fmt: skip


def accounts(session: Session, e: AuditEngagement, system_id: str | None = None) -> list[dict[str, Any]]:
    names = {x.id: x.name for x in session.scalars(select(KnActor).where(KnActor.engagement_id == e.id))}
    q = select(IcItAccount).where(IcItAccount.engagement_id == e.id, IcItAccount.removed_at.is_(None)).order_by(IcItAccount.created_at)
    return [account_out(session, a, names) for a in session.scalars(q) if not system_id or a.system_id == system_id]


def access_candidates(session: Session, e: AuditEngagement, system_id: str | None = None) -> dict[str, Any]:
    """CANDIDATS a examiner (jamais des faiblesses) : divergences potentielles entre organisation et acces. Aucun jugement n'est porte sur le
    type du compte ; un droit declare mais non constate, ou constate mais non declare, reste une information a rapprocher."""
    names = {x.id: x.name for x in session.scalars(select(KnActor).where(KnActor.engagement_id == e.id))}
    eff = org.effective(session, e)
    out: list[dict[str, Any]] = []

    def add(a: IcItAccount, code: str, label: str, detail: str) -> None:
        out.append({"account_id": a.id, "account": a.account_ref, "system_id": a.system_id, "person": names.get(a.person_id or ""), "code": code, "label": label, "detail": detail, "state": "to_examine",
                    "limits": "Candidat à examiner : une divergence calculée n'est pas une faiblesse confirmée ; un droit technique ne prouve pas qu'il a été utilisé."})  # fmt: skip

    for a in session.scalars(select(IcItAccount).where(IcItAccount.engagement_id == e.id, IcItAccount.removed_at.is_(None))):
        if system_id and a.system_id != system_id:
            continue
        if not a.person_id:
            add(a, "owner_unknown", "Propriétaire du compte inconnu", "Aucune personne n'est associée à ce compte (information à compléter ; n'est pas une irrégularité en soi).")
        if a.person_left_on and a.status == "active" and (a.disabled_on is None or a.disabled_on > a.person_left_on):
            add(a, "left_active", "Compte actif après le départ déclaré", f"Départ déclaré le {a.person_left_on.isoformat()} ; statut « actif » et pas de désactivation antérieure ou égale au départ connue.")
        if a.person_left_on and a.status == "unknown":
            add(a, "left_status_unknown", "Statut du compte inconnu après un départ", "Départ déclaré ; statut du compte non établi : informations insuffisantes.")
        if a.rights_declared and a.rights_observed:
            only_d, only_o = sorted(set(a.rights_declared) - set(a.rights_observed)), sorted(set(a.rights_observed) - set(a.rights_declared))
            if only_d:
                add(a, "declared_not_observed", "Droit déclaré mais non constaté", ", ".join(only_d))
            if only_o:
                add(a, "observed_not_declared", "Droit constaté mais non déclaré", ", ".join(only_o))
        if a.rights_declared and not a.rights_observed and a.verification in {"declared", "documented"}:
            add(a, "rights_unverified", "Droits effectifs non constatés", "Seuls des droits déclarés sont disponibles : le constat des droits effectifs reste à obtenir.")
        if a.account_kind == "privileged" and not a.person_id:
            add(a, "privileged_no_owner", "Compte privilégié sans responsable identifié", "À examiner avec le responsable technique du système.")
        if a.person_id and a.function_id:
            resp = {r["nature"] for r in eff["by_subject"].get(a.person_id, [])}
            meaning = {m["nature"] for m in a.business_meaning or []}
            extra = sorted(meaning - resp)
            if extra:
                add(a, "rights_beyond_function", "Droit dont la nature n'apparaît pas dans les responsabilités organisationnelles", "Natures confirmées pour ce droit : " + ", ".join(org.NATURES[n] for n in extra) + " (absentes des responsabilités de la personne : à rapprocher).")
    return {"candidates": out, "by_code": dict(Counter(c["code"] for c in out)), "note": NOTE}


# ------------------------------------------------------------------ enregistrements d'examen
def _rec(session: Session, e: AuditEngagement, rid: str) -> IcItRecord:
    r: IcItRecord = cm.get_row(session, IcItRecord, rid, e, "Enregistrement")
    if r.removed_at is not None:
        raise ValidationFailure("Enregistrement retiré.")
    return r


DATA_FIELDS: dict[str, list[str]] = {
    "change": ["change_kind", "requester", "owner", "requested_on", "authorization", "authorized_by", "tests_done", "validated_by", "validated_on", "deployed_on", "version_from", "version_to", "financial_impact", "urgent_procedure_ref", "documentation"],
    "backup": ["frequency_expected", "data_backed_up", "method", "owner", "results", "failures", "corrective_actions"],
    "restore": ["tested", "tested_on", "result", "restored_data"],
    "job": ["schedule", "log_available", "failure", "rerun", "responsible", "completeness_control", "authorized_correction"],
    "incident": ["severity", "description", "responsible", "corrective_actions", "resolved_on", "log_available"],
    "report": ["report_name", "report_version", "extraction_params", "filters", "generated_on", "extracted_by", "completeness_control", "accuracy_control", "manual_changes", "used_by_tests", "population_ids", "reliability_limits"],
    "parameter": ["control_id", "expected", "observed", "criterion_source", "inspected_on", "access", "system_version", "capture"],
}  # fmt: skip


def _check_data(session: Session, e: AuditEngagement, kind: str, data: Any) -> dict[str, Any]:
    data = dict(data or {})
    bad = set(data) - set(DATA_FIELDS[kind])
    if bad:
        raise ValidationFailure("Champ(s) non admis pour ce type : " + ", ".join(sorted(bad)) + ".")
    for k in data:
        if k.endswith("_on") and data[k]:
            data[k] = _iso(_d(data[k], k))
    if kind == "change":
        if data.get("change_kind") and data["change_kind"] not in CHANGE_KINDS:
            raise ValidationFailure("Nature de changement inconnue.")
        if data.get("authorization") and data["authorization"] not in PRESENCE:
            raise ValidationFailure("État de l'autorisation inconnu (" + ", ".join(PRESENCE) + ").")
    if kind == "report":
        if data.get("manual_changes") not in (None, "yes", "no", "unknown"):
            raise ValidationFailure("Modifications manuelles : yes, no ou unknown.")
        cm.ids_in_mission(session, IcTest, list(data.get("used_by_tests") or []), e, "Test")
        cm.ids_in_mission(session, IcPopulation, list(data.get("population_ids") or []), e, "Population")
    if kind == "parameter":
        if data.get("access") not in (None, "accessible", "inaccessible", "not_provided"):
            raise ValidationFailure("Accès au paramétrage : accessible, inaccessible ou not_provided.")
        if data.get("control_id"):
            cm.get_row(session, IcControl, data["control_id"], e, "Contrôle")
    return dict(data)


def create_record(session: Session, e: AuditEngagement, author: str, system_id: str, kind: str, **f: Any) -> IcItRecord:
    svc.ensure_open(e)
    sysrow = _system(session, e, system_id)
    if kind not in RECORD_KINDS:
        raise ValidationFailure("Type d'enregistrement inconnu (" + ", ".join(RECORD_KINDS) + ").")
    c = {k: v for k, v in f.items() if k in RECORD_EDITABLE}
    c["data"] = _check_data(session, e, kind, c.get("data"))
    for k in ("occurred_on", "period_from", "period_to"):
        if k in c:
            c[k] = _d(c[k], k)
    if c.get("status", "declared") not in VERIFICATION:
        raise ValidationFailure("Statut inconnu (déclaré, documenté, constaté, vérifié).")
    c["title"] = cm.clean(c.get("title"), "Intitulé", 3)
    c["control_ids"] = cm.ids_in_mission(session, IcControl, list(c.get("control_ids") or []), e, "Contrôle")
    c["evidence_ids"] = _ev(session, e, c.get("evidence_ids"))
    r = IcItRecord(engagement_id=e.id, system_id=system_id, kind=kind, created_by=author, history=[], source_fingerprint=system_fingerprint(sysrow), **c)
    session.add(r)
    session.flush()
    _hist(r, author, "create")
    cm.record(session, e, "ic_it_record", r.id, "create", None, {"kind": kind, "title": r.title}, author)
    session.commit()
    return r


def update_record(session: Session, e: AuditEngagement, rid: str, author: str, reason: str | None = None, **f: Any) -> IcItRecord:
    svc.ensure_open(e)
    r = _rec(session, e, rid)
    c = {k: v for k, v in f.items() if k in RECORD_EDITABLE}
    if "data" in c:
        c["data"] = _check_data(session, e, r.kind, c["data"])
    for k in ("occurred_on", "period_from", "period_to"):
        if k in c:
            c[k] = _d(c[k], k)
    if "control_ids" in c:
        c["control_ids"] = cm.ids_in_mission(session, IcControl, list(c["control_ids"] or []), e, "Contrôle")
    if "evidence_ids" in c:
        c["evidence_ids"] = _ev(session, e, c["evidence_ids"])
    ch = {k: v for k, v in c.items() if getattr(r, k) != v}
    if not ch:
        return r
    why = cm.clean(reason, "Justification de la modification", 10)
    _hist(r, author, "update", version=r.version, reason=why, previous={k: (_iso(getattr(r, k)) if isinstance(getattr(r, k), date) else getattr(r, k)) for k in ch})
    for k, v in ch.items():
        setattr(r, k, v)
    r.version += 1
    cm.record(session, e, "ic_it_record", r.id, "update", None, {"version": r.version}, author, justification=why)
    session.commit()
    return r


def remove_record(session: Session, e: AuditEngagement, rid: str, author: str) -> None:
    svc.ensure_open(e)
    r = _rec(session, e, rid)
    r.removed_at = cm.now()
    cm.record(session, e, "ic_it_record", r.id, "remove", None, None, author)
    session.commit()


def compare_parameter(r: IcItRecord) -> dict[str, Any]:
    """Compare parametrage attendu / constate. Ne pretend JAMAIS avoir inspecte un logiciel inaccessible : resultat `undetermined`."""
    d = r.data or {}
    if d.get("access") in {"inaccessible", "not_provided"}:
        return {"result": "undetermined", "reason": "Paramétrage non accessible ou non communiqué : aucune inspection n'a eu lieu (ce n'est pas une exception)."}
    if d.get("expected") in (None, "") or d.get("observed") in (None, ""):
        return {"result": "undetermined", "reason": "Valeur attendue ou constatée absente : comparaison impossible."}
    x, y = pp.parse_amount(d["expected"]), pp.parse_amount(d["observed"])
    if x is not None and y is not None:
        return {"result": "match" if x == y else "difference", "reason": f"Comparaison Decimal : attendu {x} / constaté {y}.", "difference": str(abs(x - y))}
    same = cm.fold(str(d["expected"])) == cm.fold(str(d["observed"]))
    return {"result": "match" if same else "difference", "reason": "Comparaison textuelle normalisée (valeurs non numériques)."}


def record_out(session: Session, e: AuditEngagement, r: IcItRecord) -> dict[str, Any]:
    sysrow = session.get(KnSystem, r.system_id)
    d = r.data or {}
    notes: list[str] = []
    if r.kind == "change":
        if d.get("change_kind") == "urgent":
            notes.append("Un changement urgent n'est pas automatiquement une exception : une procédure particulière peut être prévue par l'entité.")
        if not d.get("authorization") or d["authorization"] in {"not_examined", "declared"}:
            notes.append("Autorisation non documentée dans cet enregistrement (information à compléter ; n'est pas une exception certaine).")
    if r.kind == "backup":
        notes.append("Une sauvegarde réussie ne prouve pas que les données pourront être restaurées : voir les tests de restauration.")
    if r.kind == "report":
        notes.append("Un rapport généré automatiquement n'est pas une preuve suffisante en soi : complétude, exactitude et modifications manuelles à documenter.")
    return {
        "id": r.id, "system_id": r.system_id, "system": sysrow.name if sysrow else None, "kind": r.kind, "kind_label": RECORD_KINDS[r.kind], "ref": r.ref, "title": r.title, "occurred_on": _iso(r.occurred_on), "period_from": _iso(r.period_from),
        "period_to": _iso(r.period_to), "status": r.status, "status_label": VERIFICATION.get(r.status), "control_ids": r.control_ids, "data": d, "evidence_ids": r.evidence_ids, "limits": r.limits, "notes": notes,
        "comparison": compare_parameter(r) if r.kind == "parameter" else None, "source_changed": bool(sysrow and r.source_fingerprint != system_fingerprint(sysrow)), "version": r.version, "history": r.history, "created_by": r.created_by,
    }  # fmt: skip


def records(session: Session, e: AuditEngagement, kind: str | None = None, system_id: str | None = None) -> list[dict[str, Any]]:
    q = select(IcItRecord).where(IcItRecord.engagement_id == e.id, IcItRecord.removed_at.is_(None)).order_by(IcItRecord.created_at)
    return [record_out(session, e, r) for r in session.scalars(q) if (not kind or r.kind == kind) and (not system_id or r.system_id == system_id)]


def backup_status(session: Session, e: AuditEngagement, system_id: str) -> dict[str, Any]:
    """Distingue sauvegarde declaree, documentee, constatee et restauration testee (jamais deduite d'une sauvegarde reussie)."""
    recs = [r for r in session.scalars(select(IcItRecord).where(IcItRecord.engagement_id == e.id, IcItRecord.system_id == system_id, IcItRecord.removed_at.is_(None), IcItRecord.kind.in_(["backup", "restore"])))]
    b = [r for r in recs if r.kind == "backup"]
    rs = [r for r in recs if r.kind == "restore"]
    return {
        "system_id": system_id, "declared": any(r.status == "declared" for r in b), "documented": any(r.status == "documented" for r in b), "observed": any(r.status in {"observed", "verified"} for r in b),
        "restore_tested": any((r.data or {}).get("tested") is True and r.status in {"observed", "verified", "documented"} for r in rs), "restore_records": len(rs), "failures": sum(1 for r in b if (r.data or {}).get("failures")),
        "note": "Une sauvegarde constatée n'est pas une restauration testée ; l'absence de journal communiqué n'est pas un échec certain du traitement.",
    }  # fmt: skip


# ------------------------------------------------------------------ interfaces
def _iface(session: Session, e: AuditEngagement, iid: str) -> IcItInterface:
    i: IcItInterface = cm.get_row(session, IcItInterface, iid, e, "Interface")
    if i.removed_at is not None:
        raise ValidationFailure("Interface retirée.")
    return i


def _check_iface(session: Session, e: AuditEngagement, f: dict[str, Any]) -> dict[str, Any]:
    c = {k: v for k, v in f.items() if k in IFACE_EDITABLE}
    for k in ("source_system_id", "dest_system_id"):
        if c.get(k):
            _system(session, e, c[k])
    if c.get("source_system_id") and c.get("source_system_id") == c.get("dest_system_id"):
        raise ValidationFailure("Une interface relie deux systèmes différents.")
    if "evidence_ids" in c:
        c["evidence_ids"] = _ev(session, e, c["evidence_ids"])
    return c


def create_interface(session: Session, e: AuditEngagement, author: str, **f: Any) -> IcItInterface:
    svc.ensure_open(e)
    c = _check_iface(session, e, f)
    c["title"] = cm.clean(c.get("title"), "Intitulé", 3)
    i = IcItInterface(engagement_id=e.id, created_by=author, history=[], **c)
    session.add(i)
    session.flush()
    _hist(i, author, "create")
    cm.record(session, e, "ic_it_interface", i.id, "create", None, {"title": i.title}, author)
    session.commit()
    return i


def update_interface(session: Session, e: AuditEngagement, iid: str, author: str, reason: str | None = None, **f: Any) -> IcItInterface:
    svc.ensure_open(e)
    i = _iface(session, e, iid)
    c = _check_iface(session, e, f)
    ch = {k: v for k, v in c.items() if getattr(i, k) != v}
    if not ch:
        return i
    why = cm.clean(reason, "Justification de la modification", 10)
    _hist(i, author, "update", version=i.version, reason=why, previous={k: getattr(i, k) for k in ch})
    for k, v in ch.items():
        setattr(i, k, v)
    i.version += 1
    cm.record(session, e, "ic_it_interface", i.id, "update", None, {"version": i.version}, author, justification=why)
    session.commit()
    return i


def interface_out(session: Session, i: IcItInterface) -> dict[str, Any]:
    names = {s_.id: s_.name for s_ in session.scalars(select(KnSystem).where(KnSystem.engagement_id == i.engagement_id))}
    return {"id": i.id, "source_system_id": i.source_system_id, "source": names.get(i.source_system_id or ""), "dest_system_id": i.dest_system_id, "dest": names.get(i.dest_system_id or ""), "title": i.title, "data_nature": i.data_nature,
            "frequency": i.frequency, "mode": i.mode, "trigger": i.trigger, "owner": i.owner, "controls": i.controls, "recon_config": i.recon_config, "evidence_ids": i.evidence_ids, "version": i.version, "history": i.history}  # fmt: skip


def interfaces_map(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Cartographie simple : interfaces DECLAREES (kn_system.interfaces, etape II) et interfaces DOCUMENTEES (ic_it_interface). Pas d'editeur de graphe."""
    sysmap = {s_.id: s_ for s_ in session.scalars(select(KnSystem).where(KnSystem.engagement_id == e.id, KnSystem.removed_at.is_(None)))}
    by_name = {cm.fold(v.name): k for k, v in sysmap.items()}
    edges: list[dict[str, Any]] = []
    for s_ in sysmap.values():
        for x in s_.interfaces or []:
            tid = x.get("system_id") or by_name.get(cm.fold(str(x.get("name") or "")))
            direction = x.get("direction", "unknown")
            src, dst = (s_.id, tid) if direction in {"out", "both", "unknown"} else (tid, s_.id)
            edges.append({"source_system_id": src, "dest_system_id": dst, "label": x.get("description") or x.get("name"), "direction": direction, "state": "declared", "interface_id": None, "target_name": x.get("name")})
    docs = [interface_out(session, i) for i in session.scalars(select(IcItInterface).where(IcItInterface.engagement_id == e.id, IcItInterface.removed_at.is_(None)))]
    for d in docs:
        match = next((x for x in edges if {x["source_system_id"], x["dest_system_id"]} == {d["source_system_id"], d["dest_system_id"]}), None)
        if match:
            match["state"], match["interface_id"] = "documented", d["id"]
        else:
            edges.append({"source_system_id": d["source_system_id"], "dest_system_id": d["dest_system_id"], "label": d["title"], "direction": "out", "state": "documented", "interface_id": d["id"], "target_name": d["dest"]})
    return {"systems": [{"id": s_.id, "name": s_.name, "kind": s_.kind} for s_ in sysmap.values()], "edges": edges, "documented": docs, "note": "Une interface déclarée à l'étape II n'est pas encore documentée dans le détail (contrôles de complétude, d'exactitude, rejets) : à compléter."}


# ------------------------------------------------------------------ dependances
def add_dependency(session: Session, e: AuditEngagement, author: str, control_id: str, system_id: str, domain: str, state: str, note: str | None) -> IcItDependency:
    """Dependance CONFIRMEE (ou rejetee) par l'auditeur ; jamais supposee ; motivee (20 caracteres)."""
    svc.ensure_open(e)
    cm.get_row(session, IcControl, control_id, e, "Contrôle")
    _system(session, e, system_id)
    if domain not in DEP_DOMAINS:
        raise ValidationFailure("Domaine inconnu.")
    if state not in {"confirmed", "rejected"}:
        raise ValidationFailure("Une dépendance est confirmée ou rejetée par l'auditeur (aucune supposition).")
    why = cm.clean(note, "Motivation de la décision sur la dépendance", 20)
    ex = session.scalars(select(IcItDependency).where(IcItDependency.engagement_id == e.id, IcItDependency.control_id == control_id, IcItDependency.system_id == system_id, IcItDependency.domain == domain, IcItDependency.removed_at.is_(None))).first()
    if ex is not None:
        _hist(ex, author, "update", **{"from": ex.state, "to": state, "note": why})
        ex.state, ex.note, ex.decided_by = state, why, author
        d = ex
    else:
        d = IcItDependency(engagement_id=e.id, control_id=control_id, system_id=system_id, domain=domain, note=why, state=state, decided_by=author, created_by=author, history=[])
        session.add(d)
        session.flush()
        _hist(d, author, "create", state=state, note=why)
    cm.record(session, e, "ic_it_dependency", d.id, "decide", None, {"domain": domain, "state": state}, author, justification=why)
    session.commit()
    return d


def dependencies(session: Session, e: AuditEngagement) -> list[IcItDependency]:
    return list(session.scalars(select(IcItDependency).where(IcItDependency.engagement_id == e.id, IcItDependency.removed_at.is_(None)).order_by(IcItDependency.created_at)))


def app_controls(session: Session, e: AuditEngagement) -> list[IcControl]:
    return [c for c in session.scalars(select(IcControl).where(IcControl.engagement_id == e.id, IcControl.removed_at.is_(None))) if c.system_ids or c.execution_mode in {"automatic", "system_dependent"}]


def latest_it_assessment(session: Session, e: AuditEngagement, system_id: str, domain: str) -> IcAssessment | None:
    rows = [a for a in session.scalars(select(IcAssessment).where(IcAssessment.engagement_id == e.id, IcAssessment.removed_at.is_(None), IcAssessment.kind == "it")) if (a.ext or {}).get("system_id") == system_id and (a.ext or {}).get("domain") == domain]
    return rows[-1] if rows else None


def dependency_matrix(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Controle applicatif | systeme | domaine ITGC | test | appreciation | periode | limites | actualite. Projection : rien n'est suppose."""
    from app.control import lote

    deps = dependencies(session, e)
    sysnames = {s_.id: s_.name for s_ in session.scalars(select(KnSystem).where(KnSystem.engagement_id == e.id))}
    rows: list[dict[str, Any]] = []
    for c in app_controls(session, e):
        tests = [t for t in session.scalars(select(IcTest).where(IcTest.engagement_id == e.id, IcTest.removed_at.is_(None), IcTest.control_id == c.id))]
        sys_list: list[str | None] = list(c.system_ids or []) or [None]
        for sid in sys_list:
            cells = []
            for dom in DEP_DOMAINS:
                d = next((x for x in deps if x.control_id == c.id and x.system_id == sid and x.domain == dom), None)
                a = latest_it_assessment(session, e, sid, dom) if sid and dom in DOMAINS else None
                cells.append({"domain": dom, "label": DEP_DOMAINS[dom], "dependency": d.state if d else "not_assessed", "note": d.note if d else None,
                              "assessment": lote.assessment_brief(session, e, a) if a else None})  # fmt: skip
            rows.append({"control_id": c.id, "control": c.title, "control_version": c.version, "declared_mode": c.execution_mode, "system_id": sid, "system": sysnames.get(sid or ""), "domains": cells,
                         "tests": [{"id": t.id, "title": t.title, "conclusion": t.conclusion, "period": [_iso(t.period_from), _iso(t.period_to)], "control_version": t.control_version} for t in tests],
                         "unassessed_dependencies": sum(1 for x in cells if x["dependency"] == "not_assessed")})  # fmt: skip
    return {"rows": rows, "domains": DEP_DOMAINS, "note": "Les dépendances sont confirmées ou rejetées par l'auditeur : « non évaluée » n'est pas « sans dépendance »."}


# ------------------------------------------------------------------ alertes de propagation (lecture seule)
def alerts(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Alertes et demandes de reexamen. Ne produit JAMAIS de conclusion d'inefficacite, de hausse de risque, de faiblesse confirmee ni
    d'invalidation retroactive : elle identifie seulement les travaux potentiellement a revoir."""
    from app.control import lote

    out: list[dict[str, Any]] = []
    sysmap = {s_.id: s_ for s_ in session.scalars(select(KnSystem).where(KnSystem.engagement_id == e.id, KnSystem.removed_at.is_(None)))}
    deps = dependencies(session, e)

    def impacted(system_id: str) -> dict[str, Any]:
        ctrls = [c for c in app_controls(session, e) if system_id in (c.system_ids or []) or any(d.control_id == c.id and d.system_id == system_id and d.state == "confirmed" for d in deps)]
        cids = {c.id for c in ctrls}
        tests = [t for t in session.scalars(select(IcTest).where(IcTest.engagement_id == e.id, IcTest.removed_at.is_(None))) if t.control_id in cids]
        reports = [r for r in session.scalars(select(IcItRecord).where(IcItRecord.engagement_id == e.id, IcItRecord.system_id == system_id, IcItRecord.kind == "report", IcItRecord.removed_at.is_(None)))]
        pops = {pid for r in reports for pid in (r.data or {}).get("population_ids", [])}
        rtests = {tid for r in reports for tid in (r.data or {}).get("used_by_tests", [])}
        ass = [a for a in session.scalars(select(IcAssessment).where(IcAssessment.engagement_id == e.id, IcAssessment.removed_at.is_(None))) if a.control_id in cids or (a.ext or {}).get("system_id") == system_id]
        risks = sorted({r for c in ctrls for r in c.risk_ids or []})
        return {"controls": [{"id": c.id, "title": c.title} for c in ctrls], "tests": [{"id": t.id, "title": t.title, "control_version": t.control_version, "period": [_iso(t.period_from), _iso(t.period_to)]} for t in tests if True],
                "reports": [{"id": r.id, "title": r.title} for r in reports], "populations": sorted(pops), "tests_using_reports": sorted(rtests), "assessments": [{"id": a.id, "kind": a.kind} for a in ass], "risks": risks}  # fmt: skip

    for sid, sysrow in sysmap.items():
        sc = session.scalars(select(IcItScope).where(IcItScope.engagement_id == e.id, IcItScope.system_id == sid, IcItScope.removed_at.is_(None))).first()
        reasons: list[str] = []
        if sc is not None and sc.source_fingerprint != system_fingerprint(sysrow):
            reasons.append("Système modifié (étape II) depuis la décision de périmètre")
        if sc is not None and sc.changes:
            reasons.append(f"{len(sc.changes)} changement(s) pendant l'exercice documenté(s) : les travaux restent associés à la version et à la période examinées")
        for a in session.scalars(select(IcAssessment).where(IcAssessment.engagement_id == e.id, IcAssessment.removed_at.is_(None), IcAssessment.kind.in_(["it", "it_auto"]))):
            if (a.ext or {}).get("system_id") == sid and lote.assessment_stale(session, e, a)["stale"]:
                reasons.append(f"Appréciation informatique « {a.title} » devenue obsolète")
        for r in session.scalars(select(IcItRecord).where(IcItRecord.engagement_id == e.id, IcItRecord.system_id == sid, IcItRecord.removed_at.is_(None))):
            if r.source_fingerprint != system_fingerprint(sysrow):
                reasons.append(f"Enregistrement « {r.title} » établi sur une version antérieure des informations du système")
        if reasons:
            out.append({"system_id": sid, "system": sysrow.name, "reasons": reasons, "impacted": impacted(sid), "request": "Demande de réexamen : aucune conclusion, aucun niveau de risque ni résultat historique n'est modifié.", "automatic_effects": "aucun"})
    out += evid.alerts(session, e)
    return out


# ------------------------------------------------------------------ tableau de bord
def dashboard(session: Session, e: AuditEngagement) -> dict[str, Any]:
    syss = systems(session, e)
    scopes = [s_["scope"] for s_ in syss]
    recs = records(session, e)
    deps = dependencies(session, e)
    ctrls = app_controls(session, e)
    mat = dependency_matrix(session, e)
    ass = [a for a in session.scalars(select(IcAssessment).where(IcAssessment.engagement_id == e.id, IcAssessment.removed_at.is_(None), IcAssessment.kind.in_(["it", "it_auto"])))]
    domain_states = Counter(d["state"] for sc in scopes for d in sc["domains"])
    return {
        "systems": {"total": len(syss), "significant": sum(1 for s_ in scopes if s_["significant"] is True), "not_significant": sum(1 for s_ in scopes if s_["significant"] is False), "undecided": sum(1 for s_ in scopes if s_["significant"] is None)},
        "domains": {"retained": domain_states.get("retained", 0), "excluded": domain_states.get("excluded", 0), "not_decided": domain_states.get("not_decided", 0), "assessed": len({((a.ext or {}).get("system_id"), (a.ext or {}).get("domain")) for a in ass if a.kind == "it" and a.result != "not_assessed"})},
        "application_controls": len(ctrls), "dependencies": {"confirmed": sum(1 for d in deps if d.state == "confirmed"), "rejected": sum(1 for d in deps if d.state == "rejected"), "unassessed": sum(r["unassessed_dependencies"] for r in mat["rows"])},
        "records": dict(Counter(r["kind"] for r in recs)), "accounts": len(accounts(session, e)), "access_candidates": len(access_candidates(session, e)["candidates"]), "interfaces": len(interfaces_map(session, e)["documented"]),
        "assessments": {"total": len(ass), "by_result": dict(Counter(a.result for a in ass))}, "alerts": len(alerts(session, e)), "source_changed": sum(1 for s_ in scopes if s_["source_changed"]),
        "reading_note": "Avancement documentaire uniquement : " + NOTE,
    }  # fmt: skip


_ = (Decimal, ConflictError)
