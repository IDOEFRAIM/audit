"""Regles d'attributs SPECIALISEES pour les autorisations (LOT D), branchees sur le moteur de tests du LOT C (`ic_test_attribute.rule`,
`ic_result`, `ic_exception`) : aucun second moteur, aucune feuille de test specialisee.

Chaque regle est versionnee (avec l'attribut), reproductible, expliquee, reliee a ses donnees d'entree, a la regle d'autorisation
utilisee (identifiant, version, empreinte) et aux delegations. Une resolution indeterminee (donnee manquante, regle ambigue ou
contradictoire, delegation ambigue, devise differente, absence de regle documentee) donne « indetermine » : jamais conforme, jamais
exception. Le resultat reste « calcule a confirmer » jusqu'a confirmation ou contestation par l'auditeur."""

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.control import authz
from app.control import pop as pp
from app.core.errors import ValidationFailure
from app.persistence.knowledge_models import KnActor
from app.persistence.lotd_models import IcAuthDelegation, IcAuthRule
from app.persistence.models import AuditEngagement
from app.planning import common as cm

TYPES = {"auth_authority", "auth_delegation", "auth_joint", "auth_successive", "auth_before_exec"}
LABELS = {
    "auth_authority": "Autorité constatée parmi les autorités attendues",
    "auth_delegation": "Délégation valide à la date, dans le périmètre et sous le plafond",
    "auth_joint": "Présence de toutes les validations conjointes",
    "auth_successive": "Respect de l'ordre des validations successives",
    "auth_before_exec": "Validation antérieure à l'exécution",
}
REQUIRED: dict[str, list[str]] = {
    "auth_authority": ["approver_field"],
    "auth_delegation": ["approver_field"],
    "auth_joint": ["approvers_field"],
    "auth_successive": ["approvals_field"],
    "auth_before_exec": ["auth_date_field"],
}
UNRESOLVED = {"insufficient_data", "no_rule", "rule_ambiguous", "delegation_ambiguous"}
ENGINE = "lotd-auth-1"


def check_static(rule: dict[str, Any]) -> dict[str, Any]:
    t = rule.get("type")
    if t not in TYPES:
        raise ValidationFailure("Règle d'autorisation inconnue.")
    miss = [k for k in REQUIRED[t] if not rule.get(k)]
    if not (rule.get("operation") or rule.get("operation_field")):
        miss.append("operation ou operation_field")
    if miss:
        raise ValidationFailure("Règle incomplète : " + ", ".join(miss) + ". Aucune valeur n'est supposée (opération, devise, montant, date).")
    cur = rule.get("currency")
    if cur and (len(str(cur)) != 3 or not str(cur).isalpha()):
        raise ValidationFailure("Devise : code à trois lettres.")
    return dict(rule)


def _val(item: dict[str, Any], f: str | None) -> Any:
    if not f:
        return None
    if f in {"amount", "date", "ref"}:
        return item.get(f)
    return (item.get("data") or {}).get(f)


def _split(v: Any) -> list[str]:
    return [x.strip() for x in str(v or "").replace("|", ";").split(";") if x.strip()]


class Directory:
    """Annuaire des acteurs de la mission (identifiants et noms) pour identifier l'autorite CONSTATEE sans homonymie ambigue."""

    def __init__(self, session: Session, e: AuditEngagement) -> None:
        self.actors = {a.id: a for a in session.scalars(select(KnActor).where(KnActor.engagement_id == e.id, KnActor.removed_at.is_(None)))}

    def find(self, text: Any) -> tuple[KnActor | None, str | None]:
        t = str(text or "").strip()
        if not t:
            return None, "autorité constatée absente des données"
        if t in self.actors:
            return self.actors[t], None
        hits = [a for a in self.actors.values() if cm.fold(a.name) == cm.fold(t)]
        if len(hits) == 1:
            return hits[0], None
        if len(hits) > 1:
            return None, f"« {t} » désigne plusieurs acteurs (homonymes) : utiliser l'identifiant"
        return None, f"« {t} » non identifié dans le référentiel des acteurs : à rapprocher par l'auditeur (ce n'est pas une exception)"


def _allowed(res: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"order": s["order"], "authority": s["authority"], "ids": {p["actor_id"] for p in s["persons"]} | {d["actor_id"] for d in s["delegates"]} | set(s["functions"])} for s in res["expected"]]


def _basis(session: Session, e: AuditEngagement, res: dict[str, Any]) -> dict[str, Any] | None:
    if not res.get("rule"):
        return None
    return {"rule_id": res["rule"]["id"], "rule_key": res["rule"]["key"], "rule_version": res["rule"]["version"], "rule_fingerprint": res["rule"]["fingerprint"], "state": res["state"], "engine": ENGINE,
            "delegations": [{"id": d.id, "version": d.version} for d in authz.delegations_of(session, e) if d.state == "structured"]}  # fmt: skip


def evaluate(session: Session, e: AuditEngagement, rule: dict[str, Any], item: dict[str, Any], directory: Directory | None = None, default_currency: str | None = None) -> tuple[str, dict[str, Any], str | None, dict[str, Any] | None]:
    """Retourne (resultat, donnees utilisees, motif d'indetermination, base de provenance)."""
    t = rule["type"]
    directory = directory or Directory(session, e)
    op = rule.get("operation") or _val(item, rule.get("operation_field"))
    amt = _val(item, rule.get("amount_field") or "amount")
    cur = rule.get("currency") or _val(item, rule.get("currency_field")) or default_currency
    d_on = _val(item, rule.get("date_field") or "date")
    ctx = {k: _val(item, f) for k, f in (rule.get("context_fields") or {}).items()}
    org_scope = rule.get("org_scope") or _val(item, rule.get("org_scope_field"))
    res = authz.resolve(session, e, operation=op, amount=amt, currency=cur, on_date=d_on, process_id=rule.get("process_id"), cycle_key=rule.get("cycle_key"), org_scope=org_scope, context=ctx)
    used: dict[str, Any] = {"operation": op, "amount": amt, "currency": cur, "date": d_on, "résolution": res["state_label"], "règle": f"{res['rule']['key']} v{res['rule']['version']}" if res.get("rule") else None}
    basis = _basis(session, e, res)
    if res["state"] in UNRESOLVED:
        why = "résolution des autorités non déterminée (" + res["state_label"] + ") : " + "; ".join([*res["missing"], *res["ambiguities"]] or ["voir le détail de la résolution"])
        return "undetermined", used, why + " — ne conclut ni à la conformité ni à l'exception", basis
    used["autorités attendues"] = " / ".join(s["authority"] for s in res["expected"])
    slots = _allowed(res)

    if t == "auth_authority":
        if res["mode"] in {"joint", "successive"}:
            return "undetermined", used, "la règle exige plusieurs validations : utiliser les attributs « validations conjointes » ou « ordre successif »", basis
        who, why = directory.find(_val(item, rule["approver_field"]))
        used["approbateur constaté"] = _val(item, rule["approver_field"])
        if who is None:
            return "undetermined", used, why, basis
        ok = any(who.id in s["ids"] for s in slots)
        return ("conform" if ok else "exception"), used, None, basis
    if t == "auth_delegation":
        who, why = directory.find(_val(item, rule["approver_field"]))
        used["approbateur constaté"] = _val(item, rule["approver_field"])
        if who is None:
            return "undetermined", used, why, basis
        if any(who.id in ({p["actor_id"] for p in s["persons"]} | set(s["functions"])) for s in res["expected"]):
            used["note"] = "titulaire direct : délégation sans objet"
            return "conform", used, None, basis
        for k, outcome in (("applicable", "conform"), ("excluded", "exception"), ("ambiguous", "undetermined")):
            hit = next((d for d in res["delegations"][k] if d["to_actor_id"] == who.id), None)
            if hit:
                used["délégation"] = hit["reason"]
                return outcome, used, (hit["reason"] if outcome == "undetermined" else None), basis
        return "undetermined", used, "aucune délégation structurée pour cet approbateur : vérifier si une délégation existe (non structurée) avant toute conclusion", basis
    if t == "auth_joint":
        names = _split(_val(item, rule["approvers_field"]))
        used["validations constatées"] = "; ".join(names) if names else None
        if not names:
            return "undetermined", used, "validations absentes des données de la population", basis
        found = [directory.find(n) for n in names]
        ids = {a.id for a, _ in found if a}
        unknown = [w for a, w in found if a is None and w]
        missing_slots = [s["authority"] for s in slots if not (ids & s["ids"])]
        if not missing_slots:
            return "conform", used, None, basis
        if unknown:
            return "undetermined", used, "validation(s) non identifiée(s) : " + "; ".join(unknown), basis
        used["validations manquantes"] = ", ".join(missing_slots)
        return "exception", used, None, basis
    if t == "auth_successive":
        pairs = []
        for token in _split(_val(item, rule["approvals_field"])):
            nm, _, dt = token.partition("@")
            pairs.append((nm.strip(), pp.parse_date(dt)))
        used["validations constatées"] = "; ".join(f"{n}@{d.isoformat() if d else '?'}" for n, d in pairs) or None
        if not pairs:
            return "undetermined", used, "validations absentes des données de la population", basis
        if any(d is None for _, d in pairs):
            return "undetermined", used, "date de validation manquante ou non interprétable", basis
        dirs = [directory.find(n) for n, _ in pairs]
        if any(a is None for a, _ in dirs):
            return "undetermined", used, "; ".join(w for a, w in dirs if a is None and w), basis
        order: list[date] = []
        for s in sorted(slots, key=lambda x: x["order"]):
            idx = next((i for i, (a, _) in enumerate(dirs) if a and a.id in s["ids"]), None)
            if idx is None:
                used["validation manquante"] = s["authority"]
                return "exception", used, None, basis
            d0 = pairs[idx][1]
            if d0 is not None:
                order.append(d0)
        ok = all(order[i] <= order[i + 1] for i in range(len(order) - 1))
        return ("conform" if ok else "exception"), used, None, basis
    # auth_before_exec
    if not res.get("prior_required"):
        return "undetermined", used, "la règle d'autorisation n'exige pas de validation préalable : critère non applicable en l'état (décision de l'auditeur : « non applicable » motivé si pertinent)", basis
    a_date = pp.parse_date(_val(item, rule["auth_date_field"]))
    x_date = pp.parse_date(_val(item, rule.get("exec_date_field") or "date"))
    used["date d'autorisation"], used["date d'exécution"] = (a_date.isoformat() if a_date else None), (x_date.isoformat() if x_date else None)
    if a_date is None or x_date is None:
        return "undetermined", used, "date d'autorisation ou d'exécution manquante ou non interprétable", basis
    return ("conform" if a_date <= x_date else "exception"), used, None, basis


def basis_changed(session: Session, e: AuditEngagement, basis: dict[str, Any] | None) -> list[str]:
    """Raisons pour lesquelles un calcul anterieur n'est plus a jour (regle ou delegation modifiee, retiree). Ne modifie rien."""
    if not basis:
        return []
    out: list[str] = []
    r = session.get(IcAuthRule, basis["rule_id"])
    if r is None or r.removed_at is not None:
        out.append(f"Règle {basis['rule_key']} supprimée")
    elif authz.rule_fingerprint(r) != basis["rule_fingerprint"]:
        out.append(f"Règle {basis['rule_key']} modifiée (calcul sur v{basis['rule_version']}, courante v{r.version})")
    elif authz.check_rule(session, e, r)["stale"]:
        out.append(f"Source de la règle {basis['rule_key']} modifiée")
    for d in basis.get("delegations", []):
        row = session.get(IcAuthDelegation, d["id"])
        if row is None or row.removed_at is not None:
            out.append("Délégation supprimée")
        elif row.version != d["version"]:
            out.append(f"Délégation modifiée (v{d['version']} → v{row.version})")
    return out
