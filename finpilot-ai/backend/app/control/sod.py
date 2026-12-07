"""Separation des taches (LOT D) : regles d'incompatibilite adoptees, detection deterministe de CANDIDATS de cumul, fiche d'analyse,
controles compensatoires, liaison avec les tests de conformite du LOT C, matrice des responsabilites, tableau de bord.

Le logiciel detecte, calcule, rapproche et explique ; l'auditeur examine, apprecie et conclut. Un candidat n'est JAMAIS une conclusion :
un cumul calcule a partir de responsabilites declarees n'est pas necessairement un cumul exerce, un cumul confirme n'est pas une
faiblesse significative, et un controle compensatoire mentionne ne supprime jamais le candidat. Aucun LLM, aucune faiblesse creee."""

import hashlib
import json
from collections import Counter
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.control import ctest, lotc, org
from app.control import registry as rg
from app.control import sod_reference as ref
from app.core.errors import ConflictError, NotFoundError, ValidationFailure
from app.persistence.control_models import IcControl
from app.persistence.knowledge_models import KnActor, KnProcess, KnRiskLink
from app.persistence.lotc_models import IcTest
from app.persistence.lotd_models import IcSodCandidate, IcSodRule
from app.persistence.models import AuditEngagement
from app.planning import common as cm

RULE_STATES = {"inactive": "Adoptée, non activée", "active": "Active", "excluded": "Exclue (justifiée)"}
CANDIDATE_STATES = {
    "to_examine": "À examiner", "insufficient": "Informations insuffisantes", "potential": "Incompatibilité potentielle", "observed": "Cumul constaté", "dismissed": "Cumul écarté",
    "comp_identified": "Contrôle compensatoire identifié", "comp_to_verify": "Contrôle compensatoire à vérifier", "obsolete": "Candidat devenu obsolète",
}  # fmt: skip
DECIDABLE = {"to_examine", "insufficient", "potential", "observed", "dismissed", "comp_identified", "comp_to_verify"}
REVIEW_STATES = {"draft": "Brouillon", "in_review": "En revue", "reviewed": "Revu", "to_review": "À revoir après modification"}
FILE_FIELDS = ["expected_situation", "identified_situation", "corroboration", "explanations", "contradictions", "it_rights", "info_needed"]
RULE_EDITABLE = ["title", "description", "nature_a", "nature_b", "domain", "cycle_keys", "process_ids", "scope_mode", "conditions", "exceptions", "risk_ids", "objective_ids", "compensating_hints"]
NOTE = (
    "Détection informatique ≠ appréciation professionnelle. Un cumul calculé à partir de responsabilités déclarées n'est pas nécessairement "
    "un cumul exercé ; un cumul confirmé n'est pas automatiquement une faiblesse significative ; un contrôle compensatoire déclaré mais non "
    "vérifié ne rend pas le cumul maîtrisé et ne supprime jamais le candidat. L'absence de candidat peut résulter de responsabilités "
    "insuffisamment documentées."
)


def _iso(d: Any) -> str | None:
    return d.isoformat() if d else None


def _h(obj: Any) -> str:
    return hashlib.sha1(json.dumps(obj, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()[:40]  # noqa: S324


def _hist(row: Any, author: str, action: str, **extra: Any) -> None:
    row.history = [*(row.history or []), {"at": cm.now().isoformat(), "by": author, "action": action, **extra}]


# ------------------------------------------------------------------ regles d'incompatibilite
def _rule(session: Session, e: AuditEngagement, rid: str) -> IcSodRule:
    r: IcSodRule = cm.get_row(session, IcSodRule, rid, e, "Règle d'incompatibilité")
    if r.removed_at is not None:
        raise ValidationFailure("Règle retirée.")
    return r


def rules_of(session: Session, e: AuditEngagement) -> list[IcSodRule]:
    return list(session.scalars(select(IcSodRule).where(IcSodRule.engagement_id == e.id, IcSodRule.removed_at.is_(None)).order_by(IcSodRule.key)))


def rule_out(r: IcSodRule) -> dict[str, Any]:
    return {
        "id": r.id, "key": r.key, "title": r.title, "description": r.description, "nature_a": r.nature_a, "nature_b": r.nature_b, "nature_a_label": org.NATURES.get(r.nature_a), "nature_b_label": org.NATURES.get(r.nature_b),
        "domain": r.domain, "cycle_keys": r.cycle_keys, "process_ids": r.process_ids, "scope_mode": r.scope_mode, "scope_label": ref.SCOPE_MODES.get(r.scope_mode), "conditions": r.conditions, "exceptions": r.exceptions,
        "risk_ids": r.risk_ids, "objective_ids": r.objective_ids, "compensating_hints": r.compensating_hints, "origin": r.origin, "library_version": r.library_version, "version": r.version, "state": r.state,
        "state_label": RULE_STATES.get(r.state, r.state), "decision_note": r.decision_note, "decided_by": r.decided_by, "decided_at": _iso(r.decided_at), "history": r.history,
        "validation_status": "validée par l'auditeur pour cette mission" if r.state == "active" else ("exclue (justifiée)" if r.state == "excluded" else "non appliquée (aucune décision d'activation)"),
    }  # fmt: skip


def _check_rule_fields(session: Session, e: AuditEngagement, f: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in f.items() if k in RULE_EDITABLE}
    for k in ("nature_a", "nature_b"):
        if k in out and out[k] not in org.NATURES:
            raise ValidationFailure("Nature de responsabilité inconnue (" + ", ".join(org.NATURES) + ").")
    if "scope_mode" in out and out["scope_mode"] not in ref.SCOPE_MODES:
        raise ValidationFailure("Périmètre d'application inconnu (processus, cycle, transversal).")
    if "process_ids" in out:
        cm.ids_in_mission(session, KnProcess, list(out["process_ids"] or []), e, "Processus")
    return out


def library(session: Session, e: AuditEngagement) -> dict[str, Any]:
    adopted = {r.key: r for r in rules_of(session, e)}
    lib = ref.library()
    lib["rules"] = [{**r, "adopted": r["key"] in adopted, "adopted_state": adopted[r["key"]].state if r["key"] in adopted else None, "adopted_id": adopted[r["key"]].id if r["key"] in adopted else None,
                     "nature_a_label": org.NATURES[r["nature_a"]], "nature_b_label": org.NATURES[r["nature_b"]]} for r in lib["rules"]]  # fmt: skip
    return lib


def adopt(session: Session, e: AuditEngagement, author: str, key: str) -> IcSodRule:
    """Adopte une regle PROPOSEE dans la mission : elle reste NON ACTIVE tant que l'auditeur ne l'a pas activee par une decision motivee."""
    svc.ensure_open(e)
    p = ref.by_key(key)
    if p is None:
        raise NotFoundError("Règle de la bibliothèque introuvable.")
    if any(r.key == key for r in rules_of(session, e)):
        raise ConflictError("Cette règle est déjà adoptée dans la mission.")
    r = IcSodRule(
        engagement_id=e.id, key=key, title=p["title"], description=p["description"], nature_a=p["nature_a"], nature_b=p["nature_b"], domain=p["domain"], scope_mode=p["scope_mode"],
        compensating_hints=list(p["compensating_hints"]), origin="proposed", library_version=ref.LIBRARY_VERSION, state="inactive", created_by=author, history=[],
    )  # fmt: skip
    session.add(r)
    session.flush()
    _hist(r, author, "adopt", library_version=ref.LIBRARY_VERSION)
    cm.record(session, e, "ic_sod_rule", r.id, "adopt", None, {"key": key}, author)
    session.commit()
    return r


def create_rule(session: Session, e: AuditEngagement, author: str, **f: Any) -> IcSodRule:
    svc.ensure_open(e)
    c = _check_rule_fields(session, e, f)
    for k in ("title", "nature_a", "nature_b"):
        if not c.get(k):
            raise ValidationFailure("Intitulé et deux natures de responsabilité obligatoires.")
    if c["nature_a"] == c["nature_b"]:
        raise ValidationFailure("Une règle d'incompatibilité oppose deux natures différentes.")
    n = len([x for x in rules_of(session, e) if x.origin == "custom"]) + 1
    r = IcSodRule(engagement_id=e.id, key=f"CUS-{n:02d}", origin="custom", state="inactive", created_by=author, history=[], **{**{"scope_mode": "process"}, **c})
    session.add(r)
    session.flush()
    _hist(r, author, "create")
    cm.record(session, e, "ic_sod_rule", r.id, "create", None, {"key": r.key}, author)
    session.commit()
    return r


def update_rule(session: Session, e: AuditEngagement, rid: str, author: str, reason: str | None = None, **f: Any) -> IcSodRule:
    """Personnalisation versionnee : l'ancienne version est conservee dans l'historique ; les candidats issus de l'ancienne version sont
    signales a revoir a la prochaine execution (jamais modifies retroactivement)."""
    svc.ensure_open(e)
    r = _rule(session, e, rid)
    c = _check_rule_fields(session, e, f)
    ch = {k: v for k, v in c.items() if getattr(r, k) != v}
    if not ch:
        return r
    why = cm.clean(reason, "Justification de la modification", 10)
    prev = {k: getattr(r, k) for k in RULE_EDITABLE}
    for k, v in ch.items():
        setattr(r, k, v)
    if r.nature_a == r.nature_b:
        raise ValidationFailure("Une règle d'incompatibilité oppose deux natures différentes.")
    _hist(r, author, "update", version=r.version, reason=why, previous=prev)
    r.version += 1
    cm.record(session, e, "ic_sod_rule", r.id, "update", {k: str(prev[k])[:80] for k in ch}, {"version": r.version}, author, justification=why)
    session.commit()
    return r


def set_rule_state(session: Session, e: AuditEngagement, rid: str, author: str, state: str, note: str | None) -> IcSodRule:
    svc.ensure_open(e)
    r = _rule(session, e, rid)
    if state not in RULE_STATES:
        raise ValidationFailure("État de règle inconnu (inactive, active, excluded).")
    why = cm.clean(note, "Motif de la décision", 15 if state == "excluded" else 10)
    old = r.state
    r.state, r.decision_note, r.decided_by, r.decided_at = state, why, author, cm.now()
    _hist(r, author, "state", **{"from": old, "to": state, "note": why})
    cm.record(session, e, "ic_sod_rule", r.id, "state", {"state": old}, {"state": state}, author, justification=why)
    session.commit()
    return r


# ------------------------------------------------------------------ detection
def _compact(r: dict[str, Any], actors: dict[str, Any], procs: dict[str, str]) -> dict[str, Any]:
    return {
        "id": r["id"], "nature": r["nature"], "nature_label": r["nature_label"], "process_id": r["process_id"], "process": procs.get(r["process_id"] or ""), "node_id": r["node_id"], "activities": r["activities"],
        "basis": r["basis"], "bases": sorted(set(r["bases"])), "planned_only": r["planned_only"], "template_unconfirmed": r["template_unconfirmed"], "undated": r["undated"],
        "periods": [{"from": _iso(a), "to": _iso(b)} for a, b in r["periods"]], "routes": r["routes"], "sources": r["sources"], "evidence_ids": r["evidence_ids"],
    }  # fmt: skip


def _scope_of(rule: IcSodRule, ra: dict[str, Any], rb: dict[str, Any], scope: dict[str, Any]) -> tuple[str, str, str] | str:
    """(kind, identifiant, libelle) si les deux responsabilites ont un perimetre commun ; sinon un motif d'exclusion (`excluded:…`) ou
    `insufficient:…` lorsque le perimetre ne peut pas etre determine."""
    mode = scope.get("mode")
    if mode == "chain":
        nodes = {(n.get("process_id"), n.get("node_id")) for n in scope.get("nodes") or []}

        def inside(r: dict[str, Any]) -> bool:
            return (r["process_id"], r["node_id"]) in nodes or (r["process_id"], None) in nodes

        if inside(ra) and inside(rb):
            return "chain", _h(sorted(map(str, nodes)))[:12], "Chaîne d'activités définie par l'auditeur"
        return "excluded:hors de la chaîne d'activités définie"
    if mode == "activity":
        targets = [(n.get("process_id"), n.get("node_id")) for n in scope.get("nodes") or []][:1]
        if not targets:
            return "excluded:activité non précisée"
        pid, nid = targets[0]
        touches = (ra["process_id"], ra["node_id"]) == (pid, nid) or (rb["process_id"], rb["node_id"]) == (pid, nid)
        if touches and ra["process_id"] == rb["process_id"] == pid:
            return "activity", f"{pid}:{nid}", "Analyse ciblée d'une activité"
        return "excluded:hors de l'activité ciblée"
    if scope.get("process_ids") and not ({ra["process_id"], rb["process_id"]} & set(scope["process_ids"])) and None not in (ra["process_id"], rb["process_id"]):
        return "excluded:hors du processus analysé"
    if scope.get("cycle_key") and scope["cycle_key"] not in (ra["cycle_key"], rb["cycle_key"]):
        return "excluded:hors du cycle analysé"
    if rule.process_ids and any(r["process_id"] and r["process_id"] not in rule.process_ids for r in (ra, rb)):
        return "excluded:hors du périmètre de la règle (processus)"
    if rule.cycle_keys and any(r["cycle_key"] and r["cycle_key"] not in rule.cycle_keys for r in (ra, rb)):
        return "excluded:hors du périmètre de la règle (cycle)"
    sm = scope.get("mode") if scope.get("mode") in {"cycle", "cross_process"} else rule.scope_mode
    if sm == "cross_process":
        return "cross_process", "*", "Analyse transversale (tous processus de la personne)"
    if sm == "cycle":
        if ra["cycle_key"] and ra["cycle_key"] == rb["cycle_key"]:
            return "cycle", ra["cycle_key"], f"Cycle {ra['cycle_key']}"
        if not ra["cycle_key"] or not rb["cycle_key"]:
            return "insufficient:cycle non précisé pour l'une des responsabilités"
        return "excluded:cycles différents"
    if ra["process_id"] and rb["process_id"]:
        if ra["process_id"] == rb["process_id"]:
            return "process", ra["process_id"], "Même processus"
        return f"excluded:processus indépendants ({ra['process_id']} / {rb['process_id']})"
    return "insufficient:processus non précisé pour l'une des responsabilités : le périmètre commun ne peut pas être établi"


def _risks_for(session: Session, e: AuditEngagement, rule: IcSodRule, pids: set[str]) -> list[str]:
    out = list(rule.risk_ids or [])
    for k in session.scalars(select(KnRiskLink).where(KnRiskLink.engagement_id == e.id, KnRiskLink.removed_at.is_(None))):
        if pids & set(k.process_ids or []) and k.risk_id not in out:
            out.append(k.risk_id)
    return out


def detect(session: Session, e: AuditEngagement, scope: dict[str, Any] | None = None) -> dict[str, Any]:
    """Calcul PUR (aucune ecriture) : candidats, paires ecartees avec explication, informations a completer."""
    scope = scope or {}
    eff = org.effective(session, e)
    actors = eff["actors"]
    procs = {p.id: p.title for p in session.scalars(select(KnProcess).where(KnProcess.engagement_id == e.id, KnProcess.removed_at.is_(None)))}
    found: dict[str, dict[str, Any]] = {}
    excluded: list[dict[str, Any]] = []
    active = [r for r in rules_of(session, e) if r.state == "active"]
    for rule in active:
        for sid, resps in eff["by_subject"].items():
            ra_l = [r for r in resps if r["nature"] == rule.nature_a]
            rb_l = [r for r in resps if r["nature"] == rule.nature_b]
            if not ra_l or not rb_l:
                continue
            groups: dict[tuple[str, str], dict[str, Any]] = {}
            for ra in ra_l:
                for rb in rb_l:
                    sc = _scope_of(rule, ra, rb, scope)
                    if isinstance(sc, str):
                        kind, _, why = sc.partition(":")
                        if kind == "insufficient":
                            g = groups.setdefault(("unknown", "?"), {"label": "Périmètre commun non déterminé", "a": {}, "b": {}, "pairs": [], "insufficient": why})
                            g["a"][ra["id"]], g["b"][rb["id"]] = ra, rb
                            g["pairs"].append((ra, rb))
                        else:
                            excluded.append({"rule": rule.key, "subject": actors[sid].name if sid in actors else sid, "subject_id": sid, "reason": why, "a": ra["activities"], "b": rb["activities"]})
                        continue
                    g = groups.setdefault((sc[0], sc[1]), {"label": sc[2], "a": {}, "b": {}, "pairs": [], "insufficient": None})
                    g["a"][ra["id"]], g["b"][rb["id"]] = ra, rb
                    g["pairs"].append((ra, rb))
            for (kind, gid), g in groups.items():
                ovs = [org.overlap(a, b) for a, b in g["pairs"]]
                states = {o["state"] for o in ovs}
                if "overlap" in states:
                    ov = next(o for o in ovs if o["state"] == "overlap")
                    froms = [o["from"] for o in ovs if o["state"] == "overlap"]
                    tos = [o["to"] for o in ovs if o["state"] == "overlap"]
                    ov = {**ov, "from": min(froms), "to": max(tos)}
                elif "unknown" in states:
                    ov = next(o for o in ovs if o["state"] == "unknown")
                else:
                    subject_name = actors[sid].name if sid in actors else sid
                    excluded.append({"rule": rule.key, "subject": subject_name, "subject_id": sid, "reason": "responsabilités successives sans chevauchement (" + ovs[0]["explanation"] + ")", "a": [x for r in g["a"].values() for x in r["activities"]], "b": [x for r in g["b"].values() for x in r["activities"]]})
                    continue
                A = [_compact(r, actors, procs) for r in g["a"].values()]
                B = [_compact(r, actors, procs) for r in g["b"].values()]
                pids = {x["process_id"] for x in A + B if x["process_id"]}
                missing: list[str] = []
                if g["insufficient"]:
                    missing.append(g["insufficient"])
                if ov["state"] == "unknown":
                    missing.append("Dates de début / de fin des responsabilités (simultanéité non établie)")
                if all(x["planned_only"] for x in A) or all(x["planned_only"] for x in B):
                    missing.append("Une des responsabilités n'est que PRÉVUE (aucune confirmation déclarée ou observée)")
                if any(x["template_unconfirmed"] for x in A + B):
                    missing.append("Responsabilité issue d'un modèle de cartographie non confirmé")
                if not (any(x["sources"] or x["evidence_ids"] for x in A) and any(x["sources"] or x["evidence_ids"] for x in B)):
                    missing.append("Source ou preuve non rattachée à l'une des responsabilités")
                srcs: list[dict[str, Any]] = []
                evs: list[str] = []
                for x in A + B:
                    for rt in x["routes"]:
                        s = rt.get("source")
                        if s and s not in srcs:
                            srcs.append(s)
                    for s in x["sources"]:
                        if s not in srcs:
                            srcs.append(s)
                    evs += [i for i in x["evidence_ids"] if i not in evs]
                sname = actors[sid].name if sid in actors else sid
                acts = [{"process_id": x["process_id"], "process": x["process"], "node_id": x["node_id"], "activity": " ; ".join(x["activities"]), "nature": x["nature"]} for x in A + B]
                bases = {"a": ", ".join(sorted({b for x in A for b in x["bases"]})), "b": ", ".join(sorted({b for x in B for b in x["bases"]}))}
                fp = _h([rule.key, sid, kind, gid])
                core = {"rule": [rule.key, rule.version, rule.nature_a, rule.nature_b, rule.scope_mode], "a": [(x["id"], x["periods"], x["bases"], [(r["type"], r.get("via_actor_id"), str(r.get("source"))) for r in x["routes"]]) for x in A],
                        "b": [(x["id"], x["periods"], x["bases"], [(r["type"], r.get("via_actor_id"), str(r.get("source"))) for r in x["routes"]]) for x in B], "overlap": [ov["state"], ov["from"], ov["to"]], "scope": [kind, gid]}  # fmt: skip
                found[fp] = {
                    "fingerprint": fp, "input_hash": _h(core), "rule_id": rule.id, "rule_key": rule.key, "rule_version": rule.version, "rule_title": rule.title, "subject_id": sid, "subject": sname,
                    "subject_kind": actors[sid].kind if sid in actors and actors[sid].kind == "person" else "function", "process_id": next(iter(sorted(pids)), None) if kind in {"process", "activity"} else None,
                    "cycle_key": next((x for x in [*(r["cycle_key"] for r in g["a"].values()), *(r["cycle_key"] for r in g["b"].values())] if x), None) if kind != "cross_process" else None, "scope_kind": "process" if kind == "unknown" else kind,
                    "scope_label": g["label"] + (" — " + ", ".join(procs.get(p, p) for p in sorted(pids)) if pids else ""), "resp_a": A, "resp_b": B, "activities": acts, "overlap": ov, "bases": bases, "sources": srcs,
                    "evidence_ids": evs, "risk_ids": _risks_for(session, e, rule, pids), "missing": missing, "state0": "insufficient" if g["insufficient"] else "to_examine",
                    "limits": "Détection fondée sur des responsabilités " + (bases["a"] + " / " + bases["b"]) + " : un cumul calculé n'est pas nécessairement un cumul exercé ; aucune conclusion n'est portée.",
                    "explanation": f"{sname} cumule « {org.NATURES[rule.nature_a]} » et « {org.NATURES[rule.nature_b]} » ({g['label']}) selon la règle {rule.key} v{rule.version}. {ov['explanation']}",
                }  # fmt: skip
    return {"candidates": found, "excluded": excluded, "rules_applied": [{"key": r.key, "version": r.version, "title": r.title} for r in active], "without_actor": eff["without_actor"], "unclassified": eff["unclassified"], "homonyms": eff["homonyms"]}


def _cand(session: Session, e: AuditEngagement, cid: str) -> IcSodCandidate:
    c: IcSodCandidate = cm.get_row(session, IcSodCandidate, cid, e, "Candidat de cumul")
    if c.removed_at is not None:
        raise ValidationFailure("Candidat retiré.")
    return c


def candidates_of(session: Session, e: AuditEngagement) -> list[IcSodCandidate]:
    return list(session.scalars(select(IcSodCandidate).where(IcSodCandidate.engagement_id == e.id, IcSodCandidate.removed_at.is_(None)).order_by(IcSodCandidate.created_at)))


COMPUTED = ["rule_version", "rule_key", "subject_kind", "process_id", "cycle_key", "scope_kind", "scope_label", "resp_a", "resp_b", "activities", "overlap", "bases", "sources", "evidence_ids", "risk_ids", "missing", "limits", "explanation"]


def run(session: Session, e: AuditEngagement, author: str, scope: dict[str, Any] | None = None, persist: bool = True) -> dict[str, Any]:
    """Execute l'analyse. IDEMPOTENT : une situation deja detectee (meme empreinte) n'est pas dupliquee ; elle est « inchangee »,
    « modifiee » (decision a reconfirmer, ancienne decision CONSERVEE) ou devient « obsolete » si elle n'est plus detectee."""
    if persist:
        svc.ensure_open(e)
    d = detect(session, e, scope)
    existing = {c.fingerprint: c for c in candidates_of(session, e)}
    report: dict[str, list[dict[str, Any]]] = {"new": [], "unchanged": [], "modified": [], "obsolete": [], "reactivated": []}
    now = cm.now()
    partial = bool(scope and (scope.get("mode") or scope.get("process_ids") or scope.get("cycle_key")))
    for fp, c in d["candidates"].items():
        cur = existing.get(fp)
        brief = {"fingerprint": fp, "subject": c["subject"], "rule": c["rule_key"]}
        if cur is None:
            report["new"].append(brief)
            if persist:
                row = IcSodCandidate(engagement_id=e.id, fingerprint=fp, input_hash=c["input_hash"], rule_id=c["rule_id"], subject_id=c["subject_id"], state=c["state0"], created_by=author, history=[], **{k: c[k] for k in COMPUTED})
                session.add(row)
                session.flush()
                _hist(row, author, "detect", rule=f"{c['rule_key']} v{c['rule_version']}")
                cm.record(session, e, "ic_sod_candidate", row.id, "detect", None, {"rule": c["rule_key"], "subject": c["subject"]}, author, origin="rule")
            continue
        was_obsolete = cur.state == "obsolete"
        if cur.input_hash == c["input_hash"] and not was_obsolete:
            report["unchanged"].append(brief)
            continue
        (report["reactivated"] if was_obsolete else report["modified"]).append(brief)
        if persist:
            decided = bool(cur.decided_by)
            prev = {k: getattr(cur, k) for k in COMPUTED}
            _hist(cur, author, "redetect", version=cur.version, previous=prev, input_hash=cur.input_hash, was_obsolete=was_obsolete)
            for k in COMPUTED:
                setattr(cur, k, c[k])
            cur.input_hash, cur.rule_id = c["input_hash"], c["rule_id"]
            cur.version += 1
            if was_obsolete:
                prev_state = next((h.get("from") for h in reversed(cur.history) if h.get("action") == "obsolete"), "to_examine")
                cur.state = prev_state if decided else c["state0"]
            if decided:
                cur.stale = {"state": "changed", "since": now.isoformat(), "reason": "Les données sources ou la règle ont changé depuis la décision de l'auditeur : décision à reconfirmer (conservée telle quelle).", "needs_reconfirmation": True}
                if cur.review_state in {"reviewed", "in_review"}:
                    cur.review_state = "to_review"
            else:
                cur.stale = {}
            cm.record(session, e, "ic_sod_candidate", cur.id, "redetect", None, {"version": cur.version}, author, origin="rule")
    if not partial:  # une analyse partielle ne rend pas obsolete ce qui est hors de son perimetre
        for fp, cur in existing.items():
            if fp in d["candidates"] or cur.state == "obsolete":
                continue
            report["obsolete"].append({"fingerprint": fp, "rule": cur.rule_key})
            if persist:
                _hist(cur, author, "obsolete", **{"from": cur.state})
                cur.state = "obsolete"
                cur.stale = {"state": "obsolete", "since": now.isoformat(), "reason": "La situation n'est plus détectée (source, règle ou activation modifiée) ; la décision antérieure est conservée.", "needs_reconfirmation": bool(cur.decided_by)}
                cm.record(session, e, "ic_sod_candidate", cur.id, "obsolete", None, None, author, origin="rule")
    if persist:
        session.commit()
    return {
        "persisted": persist, "summary": {k: len(v) for k, v in report.items()}, "report": report, "excluded": d["excluded"], "rules_applied": d["rules_applied"], "without_actor": d["without_actor"],
        "unclassified": d["unclassified"], "homonyms": d["homonyms"], "scope": scope or {"mode": "rules"},
        "note": "Les paires écartées sont visibles avec leur explication : l'absence de candidat n'établit pas l'absence de cumul si les responsabilités sont insuffisamment documentées.",
    }  # fmt: skip


# ------------------------------------------------------------------ controles compensatoires (vue)
def compensating_view(session: Session, e: AuditEngagement, control_id: str) -> dict[str, Any]:
    c = rg.get_control(session, e, control_id)
    summ = lotc.control_summary(session, e, c.id)
    tests = summ["tests"]
    verified = any(t["conclusion"] == "effective" and t["work_state"] in {"Revu", "Conclu"} and not t["stale"] for t in tests) or (summ["functioning"]["result"] == "effective_on_scope" and not summ["functioning"]["stale"])
    return {
        "control_id": c.id, "title": c.title, "version": c.version, "execution_mode": c.execution_mode, "frequency": c.frequency, "design": summ["design"], "implementation": summ["implementation"], "functioning": summ["functioning"],
        "tests": tests, "exceptions_in_tests": sum(t["exceptions"] or 0 for t in tests), "verified": verified, "it_dependency": bool(c.system_ids) or c.execution_mode in {"automatic", "system_dependent"},
        "verification": "vérifié (test concluant revu ou fonctionnement apprécié « efficace sur le périmètre testé », à jour)" if verified else "déclaré ou identifié : non vérifié",
    }  # fmt: skip


def cand_out(session: Session, e: AuditEngagement, c: IcSodCandidate, detail: bool = True) -> dict[str, Any]:
    names = {a.id: a.name for a in session.scalars(select(KnActor).where(KnActor.engagement_id == e.id))}
    rule = session.get(IcSodRule, c.rule_id)
    comps = []
    for x in c.compensating or []:
        try:
            v = compensating_view(session, e, x["control_id"])
        except Exception:  # noqa: BLE001
            v = {"control_id": x["control_id"], "title": None, "verified": False, "verification": "contrôle supprimé ou introuvable"}
        comps.append({**x, "view": v})
    return {
        "id": c.id, "fingerprint": c.fingerprint, "rule_id": c.rule_id, "rule_key": c.rule_key, "rule_version": c.rule_version, "current_rule_version": rule.version if rule else None, "rule_title": rule.title if rule else None,
        "rule_state": rule.state if rule else None, "subject_id": c.subject_id, "subject": names.get(c.subject_id, c.subject_id), "subject_kind": c.subject_kind, "process_id": c.process_id, "cycle_key": c.cycle_key,
        "scope_kind": c.scope_kind, "scope_label": c.scope_label, "resp_a": c.resp_a, "resp_b": c.resp_b, "activities": c.activities, "overlap": c.overlap, "bases": c.bases, "sources": c.sources, "evidence_ids": c.evidence_ids,
        "risk_ids": c.risk_ids, "missing": c.missing, "limits": c.limits, "explanation": c.explanation, "state": c.state, "state_label": CANDIDATE_STATES.get(c.state, c.state),
        "file": {k: getattr(c, k) for k in FILE_FIELDS}, "compensating": comps, "test_ids": c.test_ids, "decision_note": c.decision_note, "decided_by": c.decided_by, "decided_at": _iso(c.decided_at),
        "review_state": c.review_state, "review_label": REVIEW_STATES.get(c.review_state), "review_by": c.review_by, "review_note": c.review_note, "stale": c.stale or {}, "needs_reconfirmation": bool((c.stale or {}).get("needs_reconfirmation")),
        "lot_f_flag": c.lot_f_flag, "lot_f_note": c.lot_f_note, "issue_key": c.issue_key, "version": c.version, "history": c.history, "created_by": c.created_by, "note": NOTE,
    }  # fmt: skip


def listing(session: Session, e: AuditEngagement, state: str | None = None, rule_key: str | None = None, subject_id: str | None = None) -> list[dict[str, Any]]:
    return [cand_out(session, e, c, False) for c in candidates_of(session, e) if (not state or c.state == state) and (not rule_key or c.rule_key == rule_key) and (not subject_id or c.subject_id == subject_id)]


def update_file(session: Session, e: AuditEngagement, cid: str, author: str, **f: Any) -> IcSodCandidate:
    svc.ensure_open(e)
    c = _cand(session, e, cid)
    ch = {k: v for k, v in f.items() if k in FILE_FIELDS and getattr(c, k) != v}
    if not ch:
        return c
    _hist(c, author, "file", previous={k: getattr(c, k) for k in ch})
    for k, v in ch.items():
        setattr(c, k, v)
    if c.review_state in {"reviewed", "in_review"}:
        c.review_state = "to_review"
    cm.record(session, e, "ic_sod_candidate", c.id, "file", None, {"fields": sorted(ch)}, author)
    session.commit()
    return c


def decide(session: Session, e: AuditEngagement, cid: str, author: str, state: str, note: str | None) -> IcSodCandidate:
    """Decision PROFESSIONNELLE motivee. Distincte de la detection : n'efface jamais la detection ni le cumul initial."""
    svc.ensure_open(e)
    c = _cand(session, e, cid)
    if state not in DECIDABLE:
        raise ValidationFailure("État de décision inconnu.")
    if c.state == "obsolete":
        raise ConflictError("Candidat obsolète : relancez l'analyse ; sa décision historique est conservée et ne peut plus être modifiée.")
    why = cm.clean(note, "Décision motivée", 20)
    if state == "observed" and not (c.corroboration or "").strip():
        raise ConflictError("« Cumul constaté » exige des éléments corroborants documentés dans la fiche (un cumul calculé n'est pas un cumul exercé).")
    if state in {"comp_identified", "comp_to_verify"} and not c.compensating:
        raise ConflictError("Associez d'abord un contrôle compensatoire au candidat.")
    if state == "comp_identified":
        views = [compensating_view(session, e, x["control_id"]) for x in c.compensating]
        if not any(v["verified"] for v in views):
            raise ConflictError("« Contrôle compensatoire identifié » exige un contrôle dont le fonctionnement est vérifié (test concluant revu ou fonctionnement apprécié et à jour) ; sinon retenez « à vérifier ». Le cumul initial reste conservé.")
    if state == "dismissed" and not ((c.explanations or "").strip() or (c.contradictions or "").strip()):
        raise ConflictError("« Cumul écarté » exige les explications ou éléments obtenus dans la fiche.")
    old = c.state
    _hist(c, author, "decide", **{"from": old, "to": state, "note": why})
    c.state, c.decision_note, c.decided_by, c.decided_at, c.decided_on_hash = state, why, author, cm.now(), c.input_hash
    c.stale = {}
    if c.review_state in {"reviewed", "in_review"}:
        c.review_state = "to_review"
    cm.record(session, e, "ic_sod_candidate", c.id, "decide", {"state": old}, {"state": state}, author, justification=why)
    session.commit()
    return c


def reconfirm(session: Session, e: AuditEngagement, cid: str, author: str, justification: str | None) -> IcSodCandidate:
    svc.ensure_open(e)
    c = _cand(session, e, cid)
    if not (c.stale or {}).get("needs_reconfirmation"):
        raise ConflictError("Aucune reconfirmation requise.")
    if c.state == "obsolete":
        raise ConflictError("Un candidat obsolète n'est pas reconfirmé : relancez l'analyse (il redevient actif s'il est de nouveau détecté) ou conservez sa décision historique.")
    why = cm.clean(justification, "Justification de la reconfirmation", 20)
    _hist(c, author, "reconfirm", note=why, previous_hash=c.decided_on_hash)
    c.decided_on_hash, c.stale, c.decided_by, c.decided_at = c.input_hash, {}, author, cm.now()
    c.review_state = "in_review"
    cm.record(session, e, "ic_sod_candidate", c.id, "reconfirm", None, None, author, justification=why)
    session.commit()
    return c


def review(session: Session, e: AuditEngagement, cid: str, author: str, state: str, note: str | None) -> IcSodCandidate:
    svc.ensure_open(e)
    c = _cand(session, e, cid)
    if state not in {"draft", "in_review", "reviewed"}:
        raise ValidationFailure("État de revue inconnu.")
    if state == "reviewed":
        if not c.decided_by:
            raise ConflictError("Une fiche sans décision motivée ne peut pas être marquée revue.")
        if (c.stale or {}).get("needs_reconfirmation"):
            raise ConflictError("Revue refusée : la décision doit d'abord être reconfirmée après modification des sources.")
        if author.strip().casefold() == (c.decided_by or "").strip().casefold():
            raise ConflictError("Le réviseur doit être une autre personne que l'auteur de la décision (visas déclaratifs).")
    old = c.review_state
    c.review_state, c.review_by, c.review_note = state, author, note
    _hist(c, author, "review", **{"from": old, "to": state, "note": note})
    cm.record(session, e, "ic_sod_candidate", c.id, "review", {"review_state": old}, {"review_state": state}, author, justification=note)
    session.commit()
    return c


def add_compensating(session: Session, e: AuditEngagement, cid: str, author: str, control_id: str, note: str | None) -> IcSodCandidate:
    """Associe un contrôle EXISTANT du registre : le candidat n'est jamais supprime ni requalifie automatiquement."""
    svc.ensure_open(e)
    c = _cand(session, e, cid)
    ctl = rg.get_control(session, e, control_id)
    if any(x["control_id"] == ctl.id for x in c.compensating or []):
        raise ConflictError("Ce contrôle est déjà associé.")
    c.compensating = [*(c.compensating or []), {"control_id": ctl.id, "control_version": ctl.version, "note": note, "linked_by": author, "linked_at": cm.now().isoformat()}]
    _hist(c, author, "comp_add", control=ctl.title)
    cm.record(session, e, "ic_sod_candidate", c.id, "comp_add", None, {"control": ctl.title}, author)
    session.commit()
    return c


def remove_compensating(session: Session, e: AuditEngagement, cid: str, author: str, control_id: str) -> IcSodCandidate:
    svc.ensure_open(e)
    c = _cand(session, e, cid)
    if c.state in {"comp_identified", "comp_to_verify"} and len(c.compensating or []) <= 1:
        raise ConflictError("Modifiez d'abord la décision avant de retirer le seul contrôle compensatoire associé.")
    c.compensating = [x for x in c.compensating or [] if x["control_id"] != control_id]
    _hist(c, author, "comp_remove", control_id=control_id)
    cm.record(session, e, "ic_sod_candidate", c.id, "comp_remove", None, None, author)
    session.commit()
    return c


def link_test(session: Session, e: AuditEngagement, cid: str, author: str, test_id: str) -> IcSodCandidate:
    """Relie un test EXISTANT du moteur du LOT C (aucun second moteur) : resultats et exceptions restent dans ic_result / ic_exception."""
    svc.ensure_open(e)
    c = _cand(session, e, cid)
    t: IcTest = cm.get_row(session, IcTest, test_id, e, "Test")
    if t.id in (c.test_ids or []):
        raise ConflictError("Test déjà relié.")
    c.test_ids = [*(c.test_ids or []), t.id]
    _hist(c, author, "test_link", test=t.title)
    cm.record(session, e, "ic_sod_candidate", c.id, "test_link", None, {"test": t.title}, author)
    session.commit()
    return c


def flag_lot_f(session: Session, e: AuditEngagement, cid: str, author: str, flag: bool, note: str | None, issue_key: str | None = None) -> IcSodCandidate:
    """Signalement pour la preparation du rapport des faiblesses : AUCUN constat n'est cree (consolidation au lot F)."""
    svc.ensure_open(e)
    c = _cand(session, e, cid)
    if flag:
        cm.clean(note, "Motif du signalement", 10)
    c.lot_f_flag, c.lot_f_note, c.issue_key = flag, note, (issue_key or None)
    _hist(c, author, "lot_f", flag=flag, note=note, issue_key=issue_key)
    cm.record(session, e, "ic_sod_candidate", c.id, "lot_f", None, {"flag": flag}, author)
    session.commit()
    return c


# ------------------------------------------------------------------ matrice et tableau de bord
def matrix(session: Session, e: AuditEngagement, view: str = "person", nature: str | None = None, origin: str | None = None, state: str | None = None, at: str | None = None) -> dict[str, Any]:
    """Matrice des responsabilites (projection des donnees de l'etape II). Une cellule vide est « non renseignée », JAMAIS une absence certaine."""
    if view not in {"person", "function", "process", "cycle", "time"}:
        raise ValidationFailure("Vue inconnue (person, function, process, cycle, time).")
    eff = org.effective(session, e)
    actors = eff["actors"]
    procs = {p.id: p.title for p in session.scalars(select(KnProcess).where(KnProcess.engagement_id == e.id, KnProcess.removed_at.is_(None)))}
    cands = candidates_of(session, e)
    at_d: date | None = None
    if at:
        try:
            at_d = date.fromisoformat(at[:10])
        except ValueError as exc:
            raise ValidationFailure("Date invalide (AAAA-MM-JJ).") from exc

    def status_at(r: dict[str, Any]) -> str:
        if at_d is None:
            return "n/a"
        res: set[str] = set()
        for f, t in r["periods"]:
            if (f is not None and at_d < f) or (t is not None and at_d > t):
                res.add("inactive")
            elif f is not None and t is not None:
                res.add("active")
            else:
                res.add("uncertain")  # borne inconnue : aucune hypothèse
        return "active" if "active" in res else ("uncertain" if "uncertain" in res else "inactive")

    rows: dict[str, dict[str, Any]] = {}

    def key_of(r: dict[str, Any], sid: str) -> tuple[str, str]:
        if view in {"person", "function", "time"}:
            return sid, actors[sid].name if sid in actors else sid
        if view == "process":
            return r["process_id"] or "-", procs.get(r["process_id"] or "", "Processus non précisé")
        return r["cycle_key"] or "-", r["cycle_key"] or "Cycle non précisé"

    for sid, resps in eff["by_subject"].items():
        a = actors.get(sid)
        if view == "function" and a is not None and a.kind == "person":
            # vue par fonction : responsabilites obtenues par la fonction (voie « par une fonction »)
            for r in resps:
                for rt in r["routes"]:
                    if rt.get("via_actor_id"):
                        fid = rt["via_actor_id"]
                        rows.setdefault(fid, {"key": fid, "label": actors[fid].name, "kind": "function", "cells": {}, "persons": []})
                        if a.name not in rows[fid]["persons"]:
                            rows[fid]["persons"].append(a.name)
                        _put(rows[fid], r, status_at(r), nature, origin)
            continue
        for r in resps:
            k, label = key_of(r, sid)
            row = rows.setdefault(k, {"key": k, "label": label, "kind": a.kind if a and view in {"person", "time", "function"} else view, "cells": {}, "functions": [actors[f].name for f in org.functions_of(a, actors)] if a and a.kind == "person" else []})
            _put(row, r, status_at(r), nature, origin)
    cand_by_subject: dict[str, list[dict[str, str]]] = {}
    for c in cands:
        if c.state != "obsolete" and (not state or c.state == state):
            cand_by_subject.setdefault(c.subject_id, []).append({"id": c.id, "rule": c.rule_key, "state": c.state, "state_label": CANDIDATE_STATES.get(c.state, c.state)})
    out_rows = []
    for k, row in sorted(rows.items(), key=lambda kv: kv[1]["label"].casefold()):
        row["candidates"] = cand_by_subject.get(k, []) if view in {"person", "function", "time"} else [x for sid, v in cand_by_subject.items() for x in v if any(r["process_id"] == k or (r["cycle_key"] == k) for r in eff["by_subject"].get(sid, []))] if view in {"process", "cycle"} else []
        if state and view in {"person", "function", "time"} and not row["candidates"]:
            continue
        out_rows.append(row)
    return {
        "view": view, "at": _iso(at_d), "natures": org.NATURES, "rows": out_rows, "filters": {"nature": nature, "origin": origin, "state": state},
        "origins": org.ROUTE_LABELS, "without_actor": eff["without_actor"], "unclassified": eff["unclassified"], "homonyms": [[actors[i].name for i in g] for g in eff["homonyms"]],
        "note": "Une cellule vide est « non renseignée » : elle ne représente pas une absence certaine de responsabilité. La matrice est une projection de l'organisation de l'étape II.",
    }  # fmt: skip


def _put(row: dict[str, Any], r: dict[str, Any], st: str, nature: str | None, origin: str | None) -> None:
    if nature and r["nature"] != nature:
        return
    if origin and not any(rt["type"] == origin for rt in r["routes"]):
        return
    cell = row["cells"].setdefault(r["nature"], [])
    cell.append(
        {"id": r["id"], "activities": r["activities"], "process_id": r["process_id"], "basis": r["basis"], "bases": sorted(set(r["bases"])), "routes": [{"type": x["type"], "label": x["type_label"], "via": x.get("via"), "source": x.get("source")} for x in r["routes"]],
         "periods": [{"from": _iso(a), "to": _iso(b)} for a, b in r["periods"]], "undated": r["undated"], "status_at": st, "sources": r["sources"], "evidence_ids": r["evidence_ids"], "node_id": r["node_id"]}
    )  # fmt: skip


def dashboard(session: Session, e: AuditEngagement) -> dict[str, Any]:
    eff = org.effective(session, e)
    actors = eff["actors"]
    cands = candidates_of(session, e)
    rules = rules_of(session, e)
    live = [c for c in cands if c.state != "obsolete"]
    by = Counter(c.state for c in cands)
    persons = {sid for sid in eff["by_subject"] if sid in actors and actors[sid].kind == "person"}
    funcs = {a.id for a in actors.values() if a.kind != "person"}
    procs = {r["process_id"] for rs in eff["by_subject"].values() for r in rs if r["process_id"]}
    comp_unev = 0
    for c in live:
        for x in c.compensating or []:
            try:
                if not compensating_view(session, e, x["control_id"])["verified"]:
                    comp_unev += 1
            except Exception:  # noqa: BLE001
                comp_unev += 1
    return {
        "persons_analysed": len(persons), "functions_analysed": len(funcs & {rt["via_actor_id"] for rs in eff["by_subject"].values() for r in rs for rt in r["routes"] if rt.get("via_actor_id")} | {s for s in eff["by_subject"] if s in funcs}),
        "processes_analysed": len(procs), "structured_responsibilities": sum(len(v) for v in eff["by_subject"].values()), "without_actor": len(eff["without_actor"]), "unclassified": len(eff["unclassified"]),
        "rules": {"adopted": len(rules), "active": sum(1 for r in rules if r.state == "active"), "excluded": sum(1 for r in rules if r.state == "excluded"), "library": len(ref.LIBRARY)},
        "candidates": {"total": len(live), "by_state": dict(by), "to_examine": by.get("to_examine", 0), "observed": by.get("observed", 0), "dismissed": by.get("dismissed", 0), "insufficient": by.get("insufficient", 0),
                       "obsolete": by.get("obsolete", 0), "to_reconfirm": sum(1 for c in cands if (c.stale or {}).get("needs_reconfirmation")), "flagged_lot_f": sum(1 for c in live if c.lot_f_flag)},
        "compensating": {"identified": by.get("comp_identified", 0), "to_verify": by.get("comp_to_verify", 0), "linked_unverified": comp_unev},
        "homonyms": len(eff["homonyms"]), "stale_sources": sum(1 for c in cands if c.stale),
        "reading_note": "Ces compteurs décrivent l'avancement documentaire ; ils ne mesurent pas le niveau réel de maîtrise du contrôle interne. Aucun score global n'est calculé.",
    }  # fmt: skip


def control_summary(session: Session, e: AuditEngagement, control_id: str) -> dict[str, Any]:
    """Projection pour la matrice risques-controles : cumuls potentiels / constates relies au controle (par risque ou compensation)."""
    c = session.get(IcControl, control_id)
    risks = set(c.risk_ids or []) if c else set()
    rel = []
    for x in candidates_of(session, e):
        comp = any(y["control_id"] == control_id for y in x.compensating or [])
        if x.state != "obsolete" and (comp or risks & set(x.risk_ids or [])):
            rel.append({"id": x.id, "rule": x.rule_key, "state": x.state, "state_label": CANDIDATE_STATES.get(x.state), "compensating": comp, "stale": bool(x.stale)})
    return {"candidates": rel, "potential": sum(1 for r in rel if r["state"] in {"to_examine", "potential", "insufficient"}), "observed": sum(1 for r in rel if r["state"] == "observed"), "compensating_for": sum(1 for r in rel if r["compensating"])}


def create_test(session: Session, e: AuditEngagement, cid: str, author: str, control_id: str, **f: Any) -> dict[str, Any]:
    """Prepare un test d'investigation via le moteur du LOT C (procedure du programme de travail + plan de test) et le relie au candidat."""
    svc.ensure_open(e)
    c = _cand(session, e, cid)
    ctl = rg.get_control(session, e, control_id)
    f.setdefault("title", f"Séparation des tâches — {c.rule_key} — {c.subject_id[:6]}")
    f.setdefault("risk_ids", list(c.risk_ids or []))
    f.setdefault("process_ids", [c.process_id] if c.process_id else [])
    t = ctest.create(session, e, author, ctl.id, **f)
    c = _cand(session, e, cid)
    c.test_ids = [*(c.test_ids or []), t.id]
    _hist(c, author, "test_create", test=t.title)
    session.commit()
    return ctest.out(session, e, t)


def linked_tests(session: Session, e: AuditEngagement, cid: str) -> list[dict[str, Any]]:
    c = _cand(session, e, cid)
    return [ctest.out(session, e, t) for tid in c.test_ids or [] if (t := session.get(IcTest, tid)) is not None and t.engagement_id == e.id and t.removed_at is None]
