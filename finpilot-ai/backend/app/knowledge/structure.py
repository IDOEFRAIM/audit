"""Etape II : donnees structurees preparant les sous-etapes 3 a 5 de l'etape III (sans les realiser).

- Referentiel des SYSTEMES d'information (controles informatiques identifies, jamais evalues).
- RESPONSABILITES structurees (matrice exploitable sans le diagramme ; partagees, temporaires, prevues/declarees/observees).
- DELEGATIONS declarees et REGLES d'autorisation de l'entite (autorite, perimetre, seuil/devise, validite, exceptions,
  justificatifs, procedure et version sources). Aucun seuil, aucune delegation ni regle n'est invente ; aucune detection
  d'incompatibilite ni test de conformite ici.
"""

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import ValidationFailure
from app.knowledge import reference as ref
from app.knowledge import risks as kr
from app.knowledge import service as ks
from app.persistence.knowledge_models import (
    KnActor,
    KnEvidence,
    KnProcedure,
    KnProcess,
    KnResponsibility,
    KnSystem,
)
from app.persistence.models import AuditEngagement
from app.planning import common as cm

SYSTEM_KINDS = {
    "accounting": "Comptabilité",
    "erp": "ERP / gestion intégrée",
    "stock": "Gestion des stocks",
    "production": "Gestion de production",
    "payroll": "Paie",
    "banking": "Banque / paiements",
    "other": "Autre",
}
DOC_FIELDS = {
    "function": "Fonction du système",
    "business_owner_id": "Responsable métier",
    "technical_owner": "Responsable technique",
    "process_ids": "Processus concernés",
    "user_profiles": "Utilisateurs et profils",
    "access_management": "Gestion des accès",
    "interfaces": "Interfaces avec d'autres systèmes",
    "financial_data": "Données financières traitées",
    "backups": "Sauvegardes",
    "logging": "Journalisation",
    "change_procedure": "Procédures de modification",
    "incidents": "Incidents connus",
    "controls": "Contrôles informatiques identifiés",
}
SYS_F = [
    "name", "kind", "function", "business_owner_id", "technical_owner", "cycle_keys", "process_ids", "user_profiles",
    "access_management", "interfaces", "financial_data", "backups", "logging", "change_procedure", "incidents",
    "controls", "evidence_ids", "sources", "field_status", "declared_unknown",
]  # fmt: skip
FIELD_STATUSES = {
    "declared": "Déclaré",
    "observed": "Observé",
    "documented": "Documenté",
    "unverified": "Non vérifié",
    "none_declared": "Aucun (déclaré)",
}
CONTROL_NATURES = {"automatic": "Automatique", "manual": "Manuel", "unknown": "Nature inconnue"}
SYS_NOTE = (
    "Référentiel minimal : il consigne ce que l'entité déclare ou ce qui est observé. Une information absente est « manquante » "
    "(pas une réponse négative) ; « inconnue » est une déclaration explicite. Les contrôles listés sont identifiés, non évalués : "
    "l'appréciation des contrôles informatiques relève de l'étape III."
)
RESP_F = [
    "actor_id", "activity", "category", "basis", "cycle_key", "process_id", "node_id", "shared_with", "valid_from", "valid_to",
    "delegated_from_id", "sources", "evidence_ids", "comment",
]  # fmt: skip
BASES = {"planned": "Prévue", "declared": "Déclarée", "observed": "Observée"}
RULE_BASES = {"formal": "Règle formalisée", "declared": "Pratique déclarée", "observed": "Pratique observée"}
RULE_KEYS = [
    "kind", "text", "value", "currency", "source", "basis", "authority_id", "operation", "scope", "valid_from", "valid_to",
    "exceptions", "expected_documents", "evidence_ids", "procedure_version",
]  # fmt: skip
RESP_NOTE = (
    "Matrice préparatoire : qui fait quoi (nature de la responsabilité, base prévue / déclarée / observée). Aucune détection "
    "d'incompatibilité : elle relève de l'étape III."
)


def _date(v: Any, what: str) -> date | None:
    if v in (None, ""):
        return None
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        raise ValidationFailure(f"Date invalide pour « {what} » (format AAAA-MM-JJ attendu).") from None


def _period(a: Any, b: Any, what: str) -> None:
    da, db = _date(a, what), _date(b, what)
    if da and db and db < da:
        raise ValidationFailure(f"{what} : la fin de validité précède le début.")


# ---------------- systèmes ----------------


def _sys_check(
    session: Session, e: AuditEngagement, f: dict[str, Any], me: str | None = None
) -> dict[str, Any]:
    out = dict(f)
    if "kind" in out and out["kind"] not in SYSTEM_KINDS:
        raise ValidationFailure("Type de système inconnu.")
    if out.get("business_owner_id"):
        ks.get(session, KnActor, out["business_owner_id"], e, "Responsable métier")
    if "cycle_keys" in out:
        out["cycle_keys"] = [ks.cycle(c) for c in ks.clist(out["cycle_keys"])]
    if "process_ids" in out:
        ks.ids_ok(session, KnProcess, ks.clist(out["process_ids"]), e, "Processus")
    if "evidence_ids" in out:
        ks.ids_ok(session, KnEvidence, ks.clist(out["evidence_ids"]), e, "Preuve")
    if "sources" in out:
        out["sources"] = kr._check_sources(session, e, ks.clist(out["sources"]))
    for p in ks.clist(out.get("user_profiles")):
        if not str(p.get("profile", "")).strip():
            raise ValidationFailure("Profil utilisateur : intitulé obligatoire.")
    for i in ks.clist(out.get("interfaces")):
        if not (i.get("system_id") or str(i.get("name", "")).strip()):
            raise ValidationFailure("Interface : système cible (existant ou nom) obligatoire.")
        if i.get("system_id"):
            if i["system_id"] == me:
                raise ValidationFailure("Un système ne s'interface pas avec lui-même.")
            ks.get(session, KnSystem, i["system_id"], e, "Système interfacé")
        if i.get("direction", "unknown") not in {"in", "out", "both", "unknown"}:
            raise ValidationFailure("Interface : sens inconnu (in, out, both, unknown).")
    for c in ks.clist(out.get("controls")):
        if not str(c.get("text", "")).strip():
            raise ValidationFailure("Contrôle informatique identifié : texte obligatoire.")
        if (
            c.get("nature", "unknown") not in CONTROL_NATURES
            or c.get("origin", "declared") not in kr.CONTROL_ORIGINS
        ):
            raise ValidationFailure(
                "Contrôle informatique : nature (automatique, manuel, inconnue) ou origine invalide."
            )
    for inc in ks.clist(out.get("incidents")):
        if not str(inc.get("description", "")).strip():
            raise ValidationFailure("Incident : description obligatoire.")
        _date(inc.get("date"), "date de l'incident")
    fs = out.get("field_status") or {}
    bad = [k for k, v in fs.items() if k not in DOC_FIELDS or v not in FIELD_STATUSES]
    if bad:
        raise ValidationFailure("Statut d'information invalide pour : " + ", ".join(sorted(bad)) + ".")
    unk = ks.clist(out.get("declared_unknown"))
    if [k for k in unk if k not in DOC_FIELDS]:
        raise ValidationFailure("Champ inconnu dans la liste des informations déclarées inconnues.")
    return out


def _filled(r: Any, k: str) -> bool:
    v = getattr(r, k)
    return bool(v.strip()) if isinstance(v, str) else bool(v)


def _usage(session: Session, e: AuditEngagement) -> dict[str, dict[str, Any]]:
    """Processus et activités qui référencent chaque système (liens issus des cartographies)."""
    use: dict[str, dict[str, Any]] = {}
    for p in ks.live(session, KnProcess, e):
        for n in p.nodes or []:
            for sid in n.get("system_ids") or []:
                u = use.setdefault(sid, {"processes": [], "activities": []})
                if p.id not in u["processes"]:
                    u["processes"].append(p.id)
                u["activities"].append(
                    {"process_id": p.id, "process": p.title, "node_id": n["id"], "activity": n["label"]}
                )
    return use


def system_out(r: KnSystem, usage: dict[str, Any] | None = None) -> dict[str, Any]:
    status = r.field_status or {}
    unknown = set(r.declared_unknown or [])
    u = (usage or {}).get(r.id, {"processes": [], "activities": []})
    linked = bool(r.process_ids or u["processes"])
    missing = [
        k
        for k in DOC_FIELDS
        if not (linked if k == "process_ids" else _filled(r, k))
        and k not in unknown
        and status.get(k) != "none_declared"
    ]
    return {
        "id": r.id,
        **ks.snap(r, SYS_F),
        "kind_label": SYSTEM_KINDS.get(r.kind, r.kind),
        "linked_process_ids": sorted(set(r.process_ids or []) | set(u["processes"])),
        "used_in_activities": u["activities"],
        "missing": missing,
        "missing_labels": [DOC_FIELDS[k] for k in missing],
        "declared_unknown_labels": [DOC_FIELDS[k] for k in unknown if k in DOC_FIELDS],
        "controls_evaluated": False,
    }


def system_view(session: Session, e: AuditEngagement, r: KnSystem) -> dict[str, Any]:
    return system_out(r, _usage(session, e))


def systems(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    use = _usage(session, e)
    return [system_out(r, use) for r in ks.live(session, KnSystem, e)]


def create_system(session: Session, e: AuditEngagement, author: str, **f: Any) -> KnSystem:
    ks.open_(e)
    f = _sys_check(session, e, f)
    f["name"] = cm.clean(f.get("name"), "Nom du système")
    return ks._new(session, e, KnSystem, "system", author, f, {"name": f["name"]})  # noqa: SLF001


def update_system(session: Session, e: AuditEngagement, rid: str, author: str, **f: Any) -> KnSystem:
    ks.open_(e)
    r = ks.get(session, KnSystem, rid, e, "Système")
    f = _sys_check(session, e, f, rid)
    old = ks.snap(r, ["name", "kind"])
    for k, v in f.items():
        setattr(r, k, v)
    if len(r.declared_unknown or []) and [k for k in r.declared_unknown if _filled(r, k)]:
        raise ValidationFailure("Une information renseignée ne peut pas être déclarée inconnue.")
    ks.log(session, e, "system", rid, "update", old, {"changed": sorted(f)}, author)
    session.commit()
    return r  # type: ignore[no-any-return]


def remove_system(session: Session, e: AuditEngagement, rid: str, author: str) -> None:
    ks._remove(session, e, KnSystem, "system", rid, author, "Système")  # noqa: SLF001


# ---------------- responsabilités ----------------


def _resp_check(session: Session, e: AuditEngagement, f: dict[str, Any]) -> dict[str, Any]:
    out = dict(f)
    if "actor_id" in out:
        ks.get(session, KnActor, out["actor_id"], e, "Acteur")
    if "category" in out and out["category"] not in ref.RESPONSIBILITY_CATEGORIES:
        raise ValidationFailure("Nature de responsabilité inconnue.")
    if "basis" in out and out["basis"] not in BASES:
        raise ValidationFailure("Base de la responsabilité inconnue (prévue, déclarée, observée).")
    if "cycle_key" in out:
        out["cycle_key"] = ks.cycle(out["cycle_key"])
    ks.ids_ok(session, KnActor, ks.clist(out.get("shared_with")), e, "Acteur partageant la responsabilité")
    if out.get("delegated_from_id"):
        ks.get(session, KnActor, out["delegated_from_id"], e, "Délégant")
    if out.get("process_id"):
        p = ks.get(session, KnProcess, out["process_id"], e, "Processus")
        if out.get("node_id") and out["node_id"] not in {n["id"] for n in p.nodes or []}:
            raise ValidationFailure("Activité inconnue dans ce processus.")
    elif out.get("node_id"):
        raise ValidationFailure("Une activité se désigne avec son processus.")
    _period(out.get("valid_from"), out.get("valid_to"), "Validité de la responsabilité")
    for k in ("valid_from", "valid_to"):
        if k in out:
            out[k] = _date(out[k], k)
    if "sources" in out:
        out["sources"] = kr._check_sources(session, e, ks.clist(out["sources"]))
    if "evidence_ids" in out:
        ks.ids_ok(session, KnEvidence, ks.clist(out["evidence_ids"]), e, "Preuve")
    return out


def resp_out(r: KnResponsibility) -> dict[str, Any]:
    return {"id": r.id, **ks.snap(r, RESP_F), "temporary": bool(r.valid_to or r.valid_from)}


def responsibilities(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    return [resp_out(r) for r in ks.live(session, KnResponsibility, e)]


def create_responsibility(session: Session, e: AuditEngagement, author: str, **f: Any) -> KnResponsibility:
    ks.open_(e)
    f = _resp_check(session, e, f)
    for k in ("actor_id", "category"):
        if not f.get(k):
            raise ValidationFailure("Acteur et nature de la responsabilité obligatoires.")
    f["activity"] = cm.clean(f.get("activity"), "Activité")
    return ks._new(
        session,
        e,
        KnResponsibility,
        "responsibility",
        author,
        f,
        {"actor": f["actor_id"], "category": f["category"]},
    )  # noqa: SLF001


def update_responsibility(
    session: Session, e: AuditEngagement, rid: str, author: str, **f: Any
) -> KnResponsibility:
    ks.open_(e)
    r = ks.get(session, KnResponsibility, rid, e, "Responsabilité")
    f = _resp_check(session, e, f)
    old = {"category": r.category, "basis": r.basis}
    for k, v in f.items():
        setattr(r, k, v)
    ks.log(
        session, e, "responsibility", rid, "update", old, {"category": r.category, "basis": r.basis}, author
    )
    session.commit()
    return r  # type: ignore[no-any-return]


def remove_responsibility(session: Session, e: AuditEngagement, rid: str, author: str) -> None:
    ks._remove(session, e, KnResponsibility, "responsibility", rid, author, "Responsabilité")  # noqa: SLF001


def responsibility_matrix(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Matrice acteur × nature, issue de la table de responsabilités ET des activités cartographiées (sans dépendre du
    diagramme). Une personne hérite des responsabilités de ses fonctions (`via`), sans les dupliquer."""
    actors = {a.id: a for a in ks.live(session, KnActor, e)}
    rows: list[dict[str, Any]] = []
    for r in ks.live(session, KnResponsibility, e):
        rows.append(
            {
                "origin": "table", "id": r.id, "actor_id": r.actor_id, "actor": actors[r.actor_id].name if r.actor_id in actors else None,
                "category": r.category, "activity": r.activity, "basis": r.basis, "shared": bool(r.shared_with),
                "shared_with": r.shared_with, "valid_from": r.valid_from.isoformat() if r.valid_from else None,
                "valid_to": r.valid_to.isoformat() if r.valid_to else None, "delegated_from_id": r.delegated_from_id,
                "process_id": r.process_id, "node_id": r.node_id, "cycle_key": r.cycle_key,
                "sources": r.sources, "evidence_ids": r.evidence_ids,
            }
        )  # fmt: skip
    for p in ks.live(session, KnProcess, e):
        lane_actor = {ln["id"]: ln.get("actor_id") for ln in p.lanes or []}
        for n in p.nodes or []:
            aid = n.get("actor_id") or lane_actor.get(n.get("lane_id") or "")
            if n.get("category") and aid:
                rows.append(
                    {
                        "origin": "process", "id": None, "actor_id": aid, "actor": actors[aid].name if aid in actors else None,
                        "category": n["category"], "activity": n["label"],
                        "basis": {"observed": "observed", "planned": "planned"}.get(n.get("status", ""), "declared"),
                        "shared": False, "shared_with": [], "valid_from": None, "valid_to": None, "delegated_from_id": None,
                        "process_id": p.id, "node_id": n["id"], "cycle_key": p.cycle_key,
                        "sources": n.get("source_refs", []), "evidence_ids": n.get("evidence_ids", []),
                    }
                )  # fmt: skip
    by_actor: dict[str, dict[str, Any]] = {}
    for x in rows:
        ba = by_actor.setdefault(
            x["actor_id"], {"actor_id": x["actor_id"], "actor": x["actor"], "categories": {}}
        )
        c = ba["categories"].setdefault(x["category"], {"bases": [], "count": 0})
        c["count"] += 1
        if x["basis"] not in c["bases"]:
            c["bases"].append(x["basis"])
    effective: list[dict[str, Any]] = []
    for a in actors.values():
        if a.kind != "person" or not a.function_ids:
            continue
        cats: dict[str, list[str]] = {}
        for fid in a.function_ids:
            for c in (by_actor.get(fid) or {}).get("categories", {}):
                cats.setdefault(c, []).append(actors[fid].name if fid in actors else fid)
        own = (by_actor.get(a.id) or {}).get("categories", {})
        for c in own:
            cats.setdefault(c, []).append("(directe)")
        effective.append(
            {"person_id": a.id, "person": a.name, "functions": [actors[f].name for f in a.function_ids if f in actors],
             "categories": {k: sorted(set(v)) for k, v in cats.items()}}
        )  # fmt: skip
    return {
        "rows": rows,
        "by_actor": list(by_actor.values()),
        "effective_by_person": effective,
        "categories": ref.RESPONSIBILITY_CATEGORIES,
        "bases": BASES,
        "incompatibility_detection": "non développée (étape III)",
        "note": RESP_NOTE,
    }


# ---------------- délégations et règles ----------------


def check_delegation(session: Session, e: AuditEngagement, d: Any) -> dict[str, Any]:
    if not isinstance(d, dict) or not str(d.get("scope", "")).strip():
        raise ValidationFailure("Une délégation déclarée décrit son périmètre (aucun plafond n'est inventé).")
    out = dict(d)
    for k in ("to_id", "from_id"):
        if out.get(k):
            ks.get(session, KnActor, out[k], e, "Acteur de la délégation")
    if out.get("basis", "declared") not in {"formal", "declared", "observed"}:
        raise ValidationFailure("Base de la délégation inconnue (formalisée, déclarée, observée).")
    _period(out.get("valid_from"), out.get("valid_to"), "Validité de la délégation")
    return out


def delegations(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Délégations DÉCLARÉES, à plat : titulaire, bénéficiaire, périmètre, validité (temporaire si dates), base et source."""
    out = []
    for a in ks.live(session, KnActor, e):
        for i, d in enumerate(a.delegations or []):
            out.append(
                {
                    "actor_id": a.id, "holder": a.name, "index": i, "to": d.get("to"), "to_id": d.get("to_id"),
                    "scope": d.get("scope"), "authority": d.get("authority"), "valid_from": d.get("valid_from"),
                    "valid_to": d.get("valid_to"), "temporary": bool(d.get("valid_from") or d.get("valid_to")),
                    "basis": d.get("basis", "declared"), "source": d.get("source"),
                    "without_source": not str(d.get("source") or "").strip(),
                }
            )  # fmt: skip
    return out


def normalise_rule(
    session: Session, e: AuditEngagement, r: Any, procedure_version: str | None
) -> dict[str, Any]:
    if not isinstance(r, dict) or r.get("kind") not in ks.RULE_KINDS or not str(r.get("text", "")).strip():
        raise ValidationFailure("Règle invalide : type connu et texte obligatoires.")
    if not str(r.get("source", "")).strip():
        raise ValidationFailure(
            "Chaque règle cite sa source (règle de l'entité, jamais une valeur supposée)."
        )
    bad = set(r) - set(RULE_KEYS)
    if bad:
        raise ValidationFailure("Champ(s) de règle non admis : " + ", ".join(sorted(bad)) + ".")
    out: dict[str, Any] = {k: r.get(k) for k in RULE_KEYS}
    out["basis"] = r.get("basis") or "formal"
    if out["basis"] not in RULE_BASES:
        raise ValidationFailure("Base de la règle inconnue (formalisée, déclarée, observée).")
    if out["currency"] and not str(out["value"] or "").strip():
        raise ValidationFailure(
            "Une devise ne s'indique qu'avec un seuil renseigné (aucun seuil n'est supposé)."
        )
    if out["authority_id"]:
        ks.get(session, KnActor, out["authority_id"], e, "Autorité compétente")
    _period(out["valid_from"], out["valid_to"], "Validité de la règle")
    out["exceptions"] = ks.clist(out["exceptions"])
    out["expected_documents"] = ks.clist(out["expected_documents"])
    out["evidence_ids"] = ks.ids_ok(session, KnEvidence, ks.clist(out["evidence_ids"]), e, "Preuve")
    out["procedure_version"] = out.get("procedure_version") or procedure_version
    return out


def authorisation_rules(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Règles internes de toutes les procédures, à plat, avec leur base (formalisée / déclarée / observée)."""
    names = {a.id: a.name for a in ks.live(session, KnActor, e)}
    out = []
    for p in ks.live(session, KnProcedure, e):
        for i, r in enumerate(p.rules or []):
            out.append(
                {
                    **{k: r.get(k) for k in RULE_KEYS}, "basis": r.get("basis") or "formal",
                    "basis_label": RULE_BASES.get(r.get("basis") or "formal"), "kind_label": ks.RULE_KINDS_FR.get(r.get("kind", "")),
                    "authority": names.get(r.get("authority_id") or ""), "procedure_id": p.id, "procedure": p.title,
                    "procedure_current_version": p.version, "rule_index": i,
                    "stale_version": bool(r.get("procedure_version") and p.version and r.get("procedure_version") != p.version),
                }
            )  # fmt: skip
    return out
