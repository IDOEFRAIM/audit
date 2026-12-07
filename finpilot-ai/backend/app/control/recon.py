"""Rapprochement DETERMINISTE entre deux jeux de donnees d'une interface (LOT E), sur les populations du LOT C (versionnees, avec empreinte).

Cles, champs, regles de correspondance, tolerances, unites, devises, periodes et exclusions sont CHOISIS par l'auditeur. Aucune
correspondance n'est creee lorsque plusieurs enregistrements sont possibles (correspondance ambigue). Une difference d'unite ou de devise
n'est jamais traitee comme un ecart numerique sans regle de conversion explicite. Montants et quantites en `Decimal` ; l'ecart exactement
egal a la tolerance est conforme (borne incluse). Le resultat BRUT est fige ; les decisions de l'auditeur s'ajoutent sans l'effacer.
Les ecarts peuvent devenir une population du LOT C (aucun systeme parallele de tests)."""

import hashlib
import json
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.audit import service as svc
from app.control import pop as pp
from app.core.errors import ConflictError, ValidationFailure
from app.persistence.lote_models import IcItInterface, IcItRecon
from app.persistence.models import AuditEngagement
from app.planning import common as cm

FIELD_KINDS = {"amount": "Montant / quantité (Decimal)", "date": "Date", "text": "Texte (normalisé)"}
CATEGORIES = {
    "matched": "Correspondance certaine conforme", "difference": "Correspondance certaine avec écart", "not_comparable": "Non comparable (unité ou devise différente sans règle)", "ambiguous": "Correspondance ambiguë",
    "source_only": "Présent dans la source, absent de la destination", "dest_only": "Présent dans la destination, absent de la source", "duplicate_source": "Identifiant dupliqué dans la source", "duplicate_dest": "Identifiant dupliqué dans la destination",
    "excluded": "Exclusion motivée",
}  # fmt: skip
DECISIONS = {"explained": "Expliqué", "confirmed": "Écart confirmé", "dismissed": "Écarté (justifié)", "deepen": "Approfondissement nécessaire"}
MAX_LIST = 2000
NOTE = (
    "Résultats déterministes et reproductibles (paramètres, versions et empreintes figés). Une absence d'enregistrement n'est pas une anomalie établie : "
    "elle peut provenir d'un décalage de période, d'un rejet documenté ou d'une population incomplète. Aucune conclusion n'est portée."
)


def _norm_key(v: Any) -> str:
    return " ".join(str(v if v is not None else "").split()).casefold()


def _val(item: dict[str, Any], f: str) -> Any:
    if f in {"ref", "date", "amount"}:
        return item.get(f)
    return (item.get("data") or {}).get(f)


def _check_params(p: Any) -> dict[str, Any]:
    if not isinstance(p, dict):
        raise ValidationFailure("Paramètres de rapprochement : objet attendu.")
    for k in ("key_source", "key_dest"):
        if not str(p.get(k) or "").strip():
            raise ValidationFailure("Clés de rapprochement obligatoires (key_source, key_dest) : aucune clé n'est supposée.")
    comps = []
    for c in p.get("compare") or []:
        if not isinstance(c, dict) or not c.get("source_field") or not c.get("dest_field") or c.get("kind") not in FIELD_KINDS:
            raise ValidationFailure("Champ à comparer : source_field, dest_field et kind (" + ", ".join(FIELD_KINDS) + ") obligatoires.")
        tol = c.get("tolerance", "0")
        if pp.parse_amount(tol) is None or pp.parse_amount(tol) < 0:  # type: ignore[operator]  # noqa: PLR2004
            raise ValidationFailure("Tolérance explicite invalide (Decimal positif ou nul).")
        comps.append({"source_field": c["source_field"], "dest_field": c["dest_field"], "kind": c["kind"], "tolerance": str(pp.parse_amount(tol)), "unit_source": c.get("unit_source"), "unit_dest": c.get("unit_dest"),
                      "currency_source": c.get("currency_source"), "currency_dest": c.get("currency_dest"), "conversion_factor": c.get("conversion_factor")})  # fmt: skip
        if c.get("conversion_factor") is not None and (pp.parse_amount(c["conversion_factor"]) is None or pp.parse_amount(c["conversion_factor"]) == 0):
            raise ValidationFailure("Facteur de conversion explicite invalide.")
    excl = []
    for x in p.get("exclusions") or []:
        if not isinstance(x, dict) or x.get("side") not in {"source", "dest"} or not x.get("ref") or len(str(x.get("reason") or "").strip()) < 10:
            raise ValidationFailure("Exclusion : côté (source / dest), référence et motif (10 caractères) obligatoires.")
        excl.append({"side": x["side"], "ref": str(x["ref"]), "reason": x["reason"], "kind": x.get("kind", "excluded")})
    period = p.get("period") or {}
    return {"key_source": p["key_source"], "key_dest": p["key_dest"], "compare": comps, "exclusions": excl, "period": {"from": period.get("from"), "to": period.get("to")}, "date_field_source": p.get("date_field_source") or "date", "date_field_dest": p.get("date_field_dest") or "date"}


def _in_period(item: dict[str, Any], field: str, period: dict[str, Any]) -> bool:
    f, t = period.get("from"), period.get("to")
    if not f and not t:
        return True
    d = pp.parse_date(_val(item, field))
    if d is None:
        return True  # date inconnue : l'element reste dans le perimetre (visible), jamais ecarte silencieusement
    return not ((f and d < date.fromisoformat(f)) or (t and d > date.fromisoformat(t)))


def _compare(c: dict[str, Any], a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    va, vb = _val(a, c["source_field"]), _val(b, c["dest_field"])
    base = {"source_field": c["source_field"], "dest_field": c["dest_field"], "source_value": None if va is None else str(va), "dest_value": None if vb is None else str(vb), "kind": c["kind"]}
    if va in (None, "") or vb in (None, ""):
        return {**base, "result": "missing", "reason": "Valeur absente d'un des deux jeux : comparaison impossible (n'est pas un écart)."}
    if c["kind"] == "amount":
        differs = (c.get("unit_source") or None) != (c.get("unit_dest") or None) or (c.get("currency_source") or None) != (c.get("currency_dest") or None)
        if differs and c.get("conversion_factor") is None:
            return {**base, "result": "not_comparable", "reason": "Unité ou devise différente sans règle de conversion explicite : non comparable (n'est pas un écart numérique)."}
        x, y = pp.parse_amount(va), pp.parse_amount(vb)
        if x is None or y is None:
            return {**base, "result": "missing", "reason": "Valeur non interprétable."}
        if c.get("conversion_factor") is not None:
            x = x * (pp.parse_amount(c["conversion_factor"]) or Decimal(1))
        diff = abs(x - y)
        tol = pp.parse_amount(c["tolerance"]) or Decimal(0)
        return {**base, "result": "match" if diff <= tol else "difference", "difference": str(diff), "tolerance": str(tol), "reason": f"Écart {diff} (tolérance {tol}, borne incluse)."}
    if c["kind"] == "date":
        d1, d2 = pp.parse_date(va), pp.parse_date(vb)
        if d1 is None or d2 is None:
            return {**base, "result": "missing", "reason": "Date non interprétable."}
        days = abs((d1 - d2).days)
        tol_days = int(pp.parse_amount(c["tolerance"]) or 0)
        return {**base, "result": "match" if days <= tol_days else "difference", "difference": str(days), "tolerance": str(tol_days), "reason": f"Écart de {days} jour(s) (tolérance {tol_days})."}
    same = _norm_key(va) == _norm_key(vb)
    return {**base, "result": "match" if same else "difference", "reason": "Comparaison textuelle normalisée."}


def execute(session: Session, e: AuditEngagement, source_items: list[dict[str, Any]], dest_items: list[dict[str, Any]], params: dict[str, Any]) -> dict[str, Any]:
    """Calcul PUR (aucune ecriture) : resultat BRUT, ordre deterministe (ordre d'import puis cle)."""
    p = _check_params(params)
    excl = {(x["side"], _norm_key(x["ref"])): x for x in p["exclusions"]}
    sa: dict[str, list[dict[str, Any]]] = defaultdict(list)
    sb: dict[str, list[dict[str, Any]]] = defaultdict(list)
    excluded: list[dict[str, Any]] = []
    out_of_period = {"source": 0, "dest": 0}
    for side, items, key, dfield, store in (("source", source_items, p["key_source"], p["date_field_source"], sa), ("dest", dest_items, p["key_dest"], p["date_field_dest"], sb)):
        for it in items:
            k = _norm_key(_val(it, key))
            if (side, k) in excl or (side, _norm_key(it.get("ref"))) in excl:
                x = excl.get((side, k)) or excl[(side, _norm_key(it.get("ref")))]
                excluded.append({"side": side, "ref": it.get("ref"), "key": k, "reason": x["reason"], "kind": x["kind"]})
                continue
            if not _in_period(it, dfield, p["period"]):
                out_of_period[side] += 1
                continue
            store[k].append(it)
    res: dict[str, list[dict[str, Any]]] = {c: [] for c in CATEGORIES}
    res["excluded"] = excluded
    for k in sorted(set(sa) | set(sb)):
        a_l, b_l = sa.get(k, []), sb.get(k, [])
        if not k:
            for it in a_l:
                res["source_only"].append({"key": "", "source_ref": it.get("ref"), "note": "Clé vide : élément non rapprochable"})
            for it in b_l:
                res["dest_only"].append({"key": "", "dest_ref": it.get("ref"), "note": "Clé vide : élément non rapprochable"})
            continue
        if len(a_l) > 1:
            res["duplicate_source"].append({"key": k, "refs": [x.get("ref") for x in a_l], "count": len(a_l)})
        if len(b_l) > 1:
            res["duplicate_dest"].append({"key": k, "refs": [x.get("ref") for x in b_l], "count": len(b_l)})
        if a_l and not b_l:
            res["source_only"].append({"key": k, "source_ref": a_l[0].get("ref"), "count": len(a_l)})
        elif b_l and not a_l:
            res["dest_only"].append({"key": k, "dest_ref": b_l[0].get("ref"), "count": len(b_l)})
        elif len(a_l) == 1 and len(b_l) == 1:
            comps = [_compare(c, a_l[0], b_l[0]) for c in p["compare"]]
            row = {"key": k, "source_ref": a_l[0].get("ref"), "dest_ref": b_l[0].get("ref"), "comparisons": comps}
            if any(c["result"] == "difference" for c in comps):
                res["difference"].append(row)
            elif any(c["result"] == "not_comparable" for c in comps):
                res["not_comparable"].append(row)
            else:
                res["matched"].append(row)
        else:
            res["ambiguous"].append({"key": k, "source_refs": [x.get("ref") for x in a_l], "dest_refs": [x.get("ref") for x in b_l], "note": "Plusieurs enregistrements possibles : aucune correspondance n'est créée automatiquement."})
    counts = {c: len(v) for c, v in res.items()}
    missing = []
    if not p["compare"]:
        missing.append("Aucun champ à comparer défini : seule la présence des clés est examinée.")
    if any(c["result"] == "missing" for r in res["matched"] + res["difference"] for c in r["comparisons"]):
        missing.append("Certaines valeurs à comparer sont absentes d'un des jeux (comparaison impossible, pas un écart).")
    return {
        "counts": counts, "sizes": {"source": len(source_items), "dest": len(dest_items), "out_of_period_source": out_of_period["source"], "out_of_period_dest": out_of_period["dest"]},
        "lists": {c: v[:MAX_LIST] for c, v in res.items()}, "truncated": {c: len(v) for c, v in res.items() if len(v) > MAX_LIST}, "missing_info": missing, "params": p, "note": NOTE,
    }  # fmt: skip


def _items(session: Session, e: AuditEngagement, pid: str) -> tuple[Any, list[dict[str, Any]]]:
    pop = pp.get(session, e, pid)
    return pop, pp.item_dicts(pp.items_of(session, e, pid))


def run(session: Session, e: AuditEngagement, author: str, source_population_id: str, dest_population_id: str, params: Any, interface_id: str | None = None) -> IcItRecon:
    svc.ensure_open(e)
    if source_population_id == dest_population_id:
        raise ValidationFailure("Deux jeux de données distincts sont requis.")
    ps, si = _items(session, e, source_population_id)
    pd_, di = _items(session, e, dest_population_id)
    if interface_id:
        cm.get_row(session, IcItInterface, interface_id, e, "Interface")
    res = execute(session, e, si, di, params)
    h = hashlib.sha1(json.dumps([res["params"], ps.fingerprint, pd_.fingerprint, ps.version, pd_.version], sort_keys=True, default=str).encode()).hexdigest()[:40]  # noqa: S324
    r = IcItRecon(
        engagement_id=e.id, interface_id=interface_id, source_population_id=ps.id, dest_population_id=pd_.id, source_fingerprint=ps.fingerprint, dest_fingerprint=pd_.fingerprint, source_version=ps.version, dest_version=pd_.version,
        params=res["params"], results=res, decisions=[], run_hash=h, executed_at=cm.now(), created_by=author, history=[],
    )  # fmt: skip
    session.add(r)
    session.flush()
    r.history = [{"at": cm.now().isoformat(), "by": author, "action": "run", "run_hash": h}]
    cm.record(session, e, "ic_it_recon", r.id, "run", None, {"counts": res["counts"]}, author, origin="rule")
    session.commit()
    return r


def stale(session: Session, e: AuditEngagement, r: IcItRecon) -> dict[str, Any]:
    reasons = []
    for side, pid, fp in (("source", r.source_population_id, r.source_fingerprint), ("destination", r.dest_population_id, r.dest_fingerprint)):
        try:
            pop = pp.get(session, e, pid)
        except Exception:  # noqa: BLE001
            reasons.append(f"Jeu {side} supprimé")
            continue
        if pop.fingerprint != fp:
            reasons.append(f"Jeu de données {side} modifié depuis le rapprochement (v{pop.version}) : résultat conservé, à relancer pour une nouvelle appréciation")
    return {"stale": bool(reasons), "reasons": reasons}


def decide(session: Session, e: AuditEngagement, rid: str, author: str, category: str, key: str, decision: str, note: str | None) -> IcItRecon:
    svc.ensure_open(e)
    r: IcItRecon = cm.get_row(session, IcItRecon, rid, e, "Rapprochement")
    if category not in CATEGORIES or category in {"matched"}:
        raise ValidationFailure("Catégorie inconnue ou sans décision requise.")
    if decision not in DECISIONS:
        raise ValidationFailure("Décision inconnue (" + ", ".join(DECISIONS) + ").")
    why = cm.clean(note, "Motivation de la décision", 15)
    if not any(x.get("key") == key for x in (r.results.get("lists") or {}).get(category, [])):
        raise ValidationFailure("Élément introuvable dans cette catégorie du résultat brut.")
    r.decisions = [*(r.decisions or []), {"category": category, "key": key, "decision": decision, "note": why, "by": author, "at": cm.now().isoformat()}]  # le résultat brut n'est JAMAIS modifié
    cm.record(session, e, "ic_it_recon", r.id, "decide", None, {"category": category, "decision": decision}, author, justification=why)
    session.commit()
    return r


def to_population(session: Session, e: AuditEngagement, rid: str, author: str, categories: list[str] | None = None) -> IcItRecon:
    """Cree une POPULATION du LOT C (jeu d'ecarts) pour alimenter un test d'attributs ; ne cree aucun test ni exception."""
    svc.ensure_open(e)
    r: IcItRecon = cm.get_row(session, IcItRecon, rid, e, "Rapprochement")
    if r.population_id:
        raise ConflictError("Une population d'écarts a déjà été créée pour ce rapprochement.")
    cats = categories or ["difference", "source_only", "dest_only", "duplicate_source", "duplicate_dest", "ambiguous", "not_comparable"]
    items = []
    for c in cats:
        if c not in CATEGORIES or c in {"matched", "excluded"}:
            raise ValidationFailure("Catégorie inconnue.")
        for x in (r.results.get("lists") or {}).get(c, []):
            ref = f"{c}:{x.get('key')}"
            items.append({"ref": ref, "data": {"category": c, "key": x.get("key"), "source_ref": x.get("source_ref") or ";".join(map(str, x.get("refs", x.get("source_refs", [])))), "dest_ref": x.get("dest_ref") or ";".join(map(str, x.get("dest_refs", []))),
                                               "comparisons": json.dumps(x.get("comparisons", []), ensure_ascii=False)[:400]}})  # fmt: skip
    if not items:
        raise ConflictError("Aucun écart à transmettre.")
    pop = pp.create(session, e, author, title=f"Écarts de rapprochement {r.run_hash[:8] if r.run_hash else r.id[:8]}", source_kind="other", source_label="Rapprochement entre systèmes (LOT E)", declared_count=len(items), items=items, unit="écart",
                    limits="Population dérivée d'un rapprochement : sa complétude dépend des jeux de données sources et des paramètres figés.", period_from=e.date_from, period_to=e.date_to)  # fmt: skip
    r.population_id = pop.id
    r.history = [*(r.history or []), {"at": cm.now().isoformat(), "by": author, "action": "to_population", "population_id": pop.id}]
    cm.record(session, e, "ic_it_recon", r.id, "to_population", None, {"population": pop.id}, author)
    session.commit()
    return r


def out(session: Session, e: AuditEngagement, r: IcItRecon, detail: bool = True) -> dict[str, Any]:
    names: dict[str, str | None] = {}
    for pid in (r.source_population_id, r.dest_population_id):
        try:
            names[pid] = pp.get(session, e, pid).title
        except Exception:  # noqa: BLE001
            names[pid] = None
    res = r.results or {}
    warnings: list[str] = []
    for side, pid in (("source", r.source_population_id), ("destination", r.dest_population_id)):
        try:
            if pp.get(session, e, pid).verification_state != "verified":
                warnings.append(f"Complétude du jeu {side} non établie (population non vérifiée par l'auditeur) : une absence d'enregistrement peut venir d'une population incomplète.")
        except Exception:  # noqa: BLE001, S110
            pass
    d = {"population_warnings": warnings, "id": r.id, "interface_id": r.interface_id, "source_population_id": r.source_population_id, "source": names[r.source_population_id], "source_version": r.source_version, "source_fingerprint": r.source_fingerprint, "dest_population_id": r.dest_population_id,
        "dest": names[r.dest_population_id], "dest_version": r.dest_version, "dest_fingerprint": r.dest_fingerprint, "params": r.params, "counts": res.get("counts"), "sizes": res.get("sizes"), "missing_info": res.get("missing_info"), "run_hash": r.run_hash,
        "executed_at": r.executed_at.isoformat() if r.executed_at else None, "decisions": r.decisions, "population_id": r.population_id, "stale": stale(session, e, r), "category_labels": CATEGORIES, "decision_labels": DECISIONS, "note": NOTE, "history": r.history,
    }  # fmt: skip
    if detail:
        d["lists"], d["truncated"] = res.get("lists"), res.get("truncated")
    return d


def listing(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    from sqlalchemy import select

    return [out(session, e, r, False) for r in session.scalars(select(IcItRecon).where(IcItRecon.engagement_id == e.id, IcItRecon.removed_at.is_(None)).order_by(IcItRecon.created_at))]
