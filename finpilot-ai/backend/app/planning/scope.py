"""Module 1 : périmètre de la mission (entité, nature, documents, cycles et rattachement des comptes).

Le rattachement des comptes aux cycles est DÉTERMINISTE (préfixe le plus long des cycles de la mission, modifiables)
et jamais produit par un LLM. Un compte non couvert est « non rattaché » : il n'est jamais affecté arbitrairement.
Une absence de compte ne permet pas de conclure qu'un cycle est « non applicable ».
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.audit import work
from app.core.errors import ConflictError, NotFoundError, ValidationFailure
from app.persistence.models import AuditEngagement, Document, ImportBatch
from app.persistence.planning_models import PlanCycle, PlanDocument
from app.planning import cache
from app.planning import common as cm
from app.planning import library as lib
from app.planning import mapping as mp

ZERO = Decimal(0)
Q2 = Decimal("0.01")
SIGNIFICANT_WEIGHT_PCT = Decimal(
    5
)  # un cycle pesant au moins 5 % du total brut est « financièrement important »


# ---------- entité et nature de la mission ----------


def set_header(
    session: Session,
    e: AuditEngagement,
    author: str,
    *,
    reference: str | None = None,
    engagement_type: str | None = None,
    responsible: str | None = None,
    deadline: date | None = None,
    general_objective: str | None = None,
    settings: dict[str, Any] | None = None,
) -> None:
    h = cm.ensure_editable(session, e)
    old = cm.jsonable(h, ["reference", "engagement_type", "responsible", "deadline", "general_objective"])
    if engagement_type is not None:
        if engagement_type not in lib.ENGAGEMENT_TYPES:
            raise ValidationFailure("Nature de mission inconnue.")
        h.engagement_type = engagement_type
    if reference is not None:
        h.reference = reference.strip() or None
    if responsible is not None:
        h.responsible = responsible.strip() or None
    if deadline is not None:
        if deadline < e.date_from:
            raise ValidationFailure("L'échéance ne peut pas précéder le début de l'exercice.")
        h.deadline = deadline
    if general_objective is not None:
        h.general_objective = general_objective.strip() or None
    if settings is not None:
        h.settings = _checked_settings(cm.settings(h) | settings)
    cm.touch_status(h)
    new = cm.jsonable(h, ["reference", "engagement_type", "responsible", "deadline", "general_objective"])
    cm.record(session, e, "header", e.id, "update", old, new | {"settings": h.settings}, author)
    session.commit()


def _checked_settings(s: dict[str, Any]) -> dict[str, Any]:
    try:
        hpd = Decimal(str(s["hours_per_day"]))
    except Exception as exc:  # noqa: BLE001
        raise ValidationFailure("Heures par jour invalides.") from exc
    if not (Decimal(1) <= hpd <= Decimal(16)):
        raise ValidationFailure("Heures par jour : entre 1 et 16.")
    days = s["working_days"]
    if not isinstance(days, list) or not days or any(not isinstance(d, int) or d < 0 or d > 6 for d in days):
        raise ValidationFailure("Jours travaillés : liste de 0 (lundi) à 6 (dimanche).")
    for hol in s.get("holidays", []):
        date.fromisoformat(str(hol))
    pct = Decimal(str(s["variation_threshold_pct"]))
    if pct <= 0 or pct > 1000:
        raise ValidationFailure("Seuil de variation : pourcentage positif.")
    imp = Decimal(str(s.get("importance_weight_pct", "5")))
    if imp <= 0 or imp > 100:
        raise ValidationFailure("Seuil d'importance d'un cycle : pourcentage entre 0 et 100.")
    rr = Decimal(str(s.get("review_hours_ratio", "0.15")))
    if rr < 0 or rr > 1:
        raise ValidationFailure("Part d'heures de revue : entre 0 et 1.")
    rules = s.get("assignment_rules") or {"below_min_experience": "forbid"}
    if not isinstance(rules, dict) or rules.get("below_min_experience", "forbid") not in {"forbid", "with_supervision"}:
        raise ValidationFailure("Règle d'affectation : « forbid » ou « with_supervision ».")
    mx = s.get("min_experience_by_template") or {}
    if not isinstance(mx, dict) or any(v not in lib.EXPERIENCE_RANK for v in mx.values()):
        raise ValidationFailure("Niveaux d'expérience minimaux par modèle : valeurs connues uniquement.")
    by_cycle = s.get("variation_threshold_by_cycle") or {}
    if not isinstance(by_cycle, dict):
        raise ValidationFailure("Seuils de variation par cycle : dictionnaire {cycle: pourcentage}.")
    for k, v in by_cycle.items():
        if not (0 < Decimal(str(v)) <= 1000):
            raise ValidationFailure(f"Seuil de variation du cycle {k} : pourcentage positif.")
    return {
        **s,
        "hours_per_day": str(hpd),
        "variation_threshold_pct": str(pct),
        "importance_weight_pct": str(imp),
        "review_hours_ratio": str(rr),
        "assignment_rules": {"below_min_experience": rules.get("below_min_experience", "forbid")},
        "min_experience_by_template": dict(mx),
        "variation_threshold_by_cycle": {k: str(Decimal(str(v))) for k, v in by_cycle.items()},
    }


def set_entity(session: Session, e: AuditEngagement, profile: dict[str, Any], author: str) -> None:
    h = cm.ensure_editable(session, e)
    unknown = set(profile) - set(lib.ENTITY_FIELDS)
    if unknown:
        raise ValidationFailure("Champs inconnus : " + ", ".join(sorted(unknown)) + ".")
    old = dict(h.entity or {})
    new = dict(old)
    for k, v in profile.items():
        txt = str(v).strip() if v is not None else ""
        if txt:
            new[k] = txt
        else:
            new.pop(k, None)
    h.entity = new
    cm.touch_status(h)
    cm.record(session, e, "entity", e.id, "update", old, new, author)
    session.commit()


def entity_status(h: Any) -> dict[str, Any]:
    ent = h.entity or {}
    rows = []
    for key, (label, level) in lib.ENTITY_FIELDS.items():
        rows.append(
            {"key": key, "label": label, "level": level, "value": ent.get(key), "filled": bool(ent.get(key))}
        )
    return {
        "fields": rows,
        "missing_required": [r["label"] for r in rows if r["level"] == "required" and not r["filled"]],
        "missing_recommended": [r["label"] for r in rows if r["level"] == "recommended" and not r["filled"]],
    }


# ---------- cycles ----------


def cycles(session: Session, e: AuditEngagement) -> list[PlanCycle]:
    rows = list(session.scalars(select(PlanCycle).where(PlanCycle.engagement_id == e.id)))
    order = {c["key"]: i for i, c in enumerate(lib.CYCLES)}
    return sorted(rows, key=lambda r: (order.get(r.key, 999), r.label))


def seed_cycles(session: Session, e: AuditEngagement, author: str) -> int:
    """Ajoute les cycles de la bibliothèque absents (idempotent : ne modifie ni ne supprime rien)."""
    cm.ensure_editable(session, e)
    have = {c.key for c in cycles(session, e)}
    added = 0
    for c in lib.CYCLES:
        if c["key"] in have:
            continue
        session.add(
            PlanCycle(
                engagement_id=e.id,
                key=c["key"],
                label=c["label"],
                prefixes=list(c["prefixes"]),
                status="to_review",
                origin="library",
            )
        )
        added += 1
    if added:
        cm.record(session, e, "cycle", None, "seed", None, {"added": added}, author, origin="system")
    session.commit()
    return added


def add_custom_cycle(
    session: Session,
    e: AuditEngagement,
    key: str,
    label: str,
    prefixes: list[str],
    author: str,
    description: str | None = None,
) -> PlanCycle:
    cm.ensure_editable(session, e)
    key = key.strip().lower()
    if not key or not all(ch.isalnum() or ch == "_" for ch in key):
        raise ValidationFailure("Clé de cycle : lettres, chiffres et _ uniquement.")
    if any(c.key == key for c in cycles(session, e)):
        raise ConflictError("Un cycle porte déjà cette clé.")
    _check_prefixes(session, e, prefixes, key)
    c = PlanCycle(
        engagement_id=e.id,
        key=key,
        label=cm.clean(label, "Libellé"),
        prefixes=prefixes,
        description=description,
        status="to_review",
        origin="custom",
    )
    session.add(c)
    cm.record(session, e, "cycle", key, "create", None, {"label": label, "prefixes": prefixes}, author)
    session.commit()
    return c


def _check_prefixes(session: Session, e: AuditEngagement, prefixes: list[str], own_key: str) -> None:
    for p in prefixes:
        if not p.strip() or not p.isalnum():
            raise ValidationFailure(f"Préfixe invalide : « {p} ».")
    taken = {p: c.key for c in cycles(session, e) if c.key != own_key for p in c.prefixes}
    clash = [f"{p} ({taken[p]})" for p in prefixes if p in taken]
    if clash:
        raise ConflictError("Préfixes déjà attribués à un autre cycle : " + ", ".join(clash) + ".")


def get_cycle(session: Session, e: AuditEngagement, key: str) -> PlanCycle:
    c = session.scalars(
        select(PlanCycle).where(PlanCycle.engagement_id == e.id, PlanCycle.key == key)
    ).first()
    if c is None:
        raise NotFoundError("Cycle introuvable dans cette mission.")
    return c


def set_cycle(
    session: Session,
    e: AuditEngagement,
    key: str,
    author: str,
    *,
    status: str | None = None,
    justification: str | None = None,
    comment: str | None = None,
    prefixes: list[str] | None = None,
    entities: list[str] | None = None,
    particularities: str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    h = cm.ensure_editable(session, e)
    c = get_cycle(session, e, key)
    old = {"status": c.status, "justification": c.justification, "prefixes": c.prefixes}
    if prefixes is not None:
        _check_prefixes(session, e, prefixes, key)
        c.prefixes = prefixes
    if entities is not None:
        c.entities = [x.strip() for x in entities if x.strip()]
    if comment is not None:
        c.comment = comment.strip() or None
    if particularities is not None:
        c.particularities = particularities.strip() or None
    if description is not None:
        c.description = description.strip() or None
    if justification is not None:
        c.justification = justification.strip() or None
    impact: dict[str, Any] | None = None
    if status is not None:
        if status not in lib.CYCLE_STATUSES:
            raise ValidationFailure("Statut de cycle inconnu.")
        if status in {"excluded", "not_applicable"}:
            if len((c.justification or "").strip()) < 10:
                raise ValidationFailure(
                    "Une exclusion ou un « non applicable » exige une justification (10 caractères au moins). "
                    "L'absence de compte ou de donnée ne suffit pas à conclure."
                )
            if status != c.status:  # une nouvelle exclusion doit etre re-validee
                c.exclusion_validated_by = None
                c.exclusion_validated_at = None
        c.status = status
        c.decided_by = author.strip() or None
        if status == "included" and old["status"] != "included":
            from app.planning import impact as imp

            impact = imp.cycle_inclusion_impact(session, e, key)
    cm.touch_status(h)
    cm.record(
        session,
        e,
        "cycle",
        key,
        "update",
        old,
        {"status": c.status, "justification": c.justification, "prefixes": c.prefixes},
        author,
        justification=c.justification if status in {"excluded", "not_applicable"} else None,
    )
    session.commit()
    return {"cycle": cycle_out(c), "impact": impact}


def validate_exclusion(session: Session, e: AuditEngagement, key: str, by: str) -> PlanCycle:
    cm.ensure_editable(session, e)
    c = get_cycle(session, e, key)
    if c.status not in {"excluded", "not_applicable"}:
        raise ConflictError("Ce cycle n'est ni exclu ni non applicable.")
    c.exclusion_validated_by = cm.clean(by, "Validateur")
    c.exclusion_validated_at = cm.now()
    cm.record(session, e, "cycle", key, "validate_exclusion", None, {"by": by}, by)
    session.commit()
    return c


def cycle_out(c: PlanCycle) -> dict[str, Any]:
    return {
        "key": c.key,
        "label": c.label,
        "description": c.description,
        "prefixes": c.prefixes,
        "status": c.status,
        "status_label": lib.CYCLE_STATUSES.get(c.status, c.status),
        "justification": c.justification,
        "comment": c.comment,
        "entities": c.entities,
        "particularities": c.particularities,
        "origin": c.origin,
        "decided_by": c.decided_by,
        "exclusion_validated_by": c.exclusion_validated_by,
        "exclusion_validated_at": c.exclusion_validated_at.isoformat() if c.exclusion_validated_at else None,
    }


# ---------- rattachement des comptes ----------


def _pct(part: Decimal, whole: Decimal) -> str | None:
    return None if whole == 0 else str((part / whole * 100).quantize(Q2, ROUND_HALF_UP))


def _journal_activity(session: Session, e: AuditEngagement) -> dict[str, Decimal] | None:
    """Σ(débit + crédit) du journal par compte (version courante, période et devise de la mission). Mis en cache
    par version de données : le journal n'est relu qu'après un changement de données."""

    def compute() -> dict[str, Decimal] | None:
        try:
            lns, _ = svc.load_lines(session, e.organization_id, e)
        except ConflictError:
            return None
        out: dict[str, Decimal] = {}
        for ln in lns:
            out[ln.account_code] = out.get(ln.account_code, ZERO) + ln.debit + ln.credit
        return out

    return cache.cached(("activity", *cache.data_key(session, e)), compute, copy_result=False)  # type: ignore[no-any-return]


def foreign_currency(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Écritures et soldes exprimés dans une AUTRE devise que celle de la mission : exclus des analyses (jamais convertis ni
    additionnés à des montants d'une devise incompatible). Restriction prise en charge : une mission = UNE devise.
    Montants séparés par devise, analyses affectées, décision documentée requise avant validation."""
    from sqlalchemy import func

    from app.persistence.models import AccountingEntry, TrialBalance
    from app.versioning import service as versions

    empty: dict[str, Any] = {"entries": {}, "balances": {}, "amounts": {}, "excluded": False, "affected": [], "decision": None}
    ver = versions.current_version(session, e.organization_id)
    if ver is None:
        return empty
    ids = versions.batch_ids_for(session, e.organization_id, ver.id)
    ent = session.execute(
        select(AccountingEntry.currency, func.count(), func.sum(AccountingEntry.debit), func.sum(AccountingEntry.credit))
        .where(
            AccountingEntry.organization_id == e.organization_id,
            AccountingEntry.batch_id.in_(ids),
            AccountingEntry.entry_date >= e.date_from,
            AccountingEntry.entry_date <= e.date_to,
            AccountingEntry.currency != e.currency,
        )
        .group_by(AccountingEntry.currency)
    ).all()
    bal = session.execute(
        select(TrialBalance.currency, func.count(), func.sum(TrialBalance.closing_debit), func.sum(TrialBalance.closing_credit))
        .where(
            TrialBalance.organization_id == e.organization_id,
            TrialBalance.batch_id.in_(ids),
            TrialBalance.currency != e.currency,
        )
        .group_by(TrialBalance.currency)
    ).all()
    amounts: dict[str, dict[str, str]] = {}
    for cur, _n, d, c in ent:
        amounts.setdefault(cur, {})["journal_debit"] = str(d or 0)
        amounts[cur]["journal_credit"] = str(c or 0)
    for cur2, _n2, d2, c2 in bal:
        amounts.setdefault(cur2, {})["balance_closing_debit"] = str(d2 or 0)
        amounts[cur2]["balance_closing_credit"] = str(c2 or 0)
    affected: list[str] = []
    if ent:
        affected += ["Tests sur les écritures (doublons, fin de période, week-end, montants ronds, ruptures)",
                     "Activité du journal par cycle (importance des cycles)", "Rapprochement balance / journal", "Repères du seuil de signification issus du journal"]
    if bal:
        affected += ["Soldes et variations de comptes (balances)", "Poids des cycles", "Analyse des variations N / N-1"]
    excluded = bool(ent or bal)
    signature = "|".join(sorted(f"{k}:{v}" for k, vs in amounts.items() for v in sorted(vs.values()))) + f"#{len(ent)}#{len(bal)}"
    decision = (cm.settings(cm.header(session, e)).get("currency_decision") or None) if excluded else None
    return {
        "entries": {k: int(n) for k, n, _d, _c in ent},
        "balances": {k: int(n) for k, n, _d, _c in bal},
        "amounts": amounts,
        "excluded": excluded,
        "affected": affected,
        "mission_currency": e.currency,
        "signature": signature,
        "decision": decision if decision and decision.get("signature") == signature else None,
        "note": "Restriction : une mission est traitée dans UNE devise (celle de la mission). Les lignes dans une autre devise "
        "sont exclues des analyses, jamais converties ni additionnées ; FinPilot n'embarque pas de conversion de devises : "
        "l'analyse présentée ne couvre donc PAS ces données.",
    }


def decide_currency(session: Session, e: AuditEngagement, note: str, author: str) -> dict[str, Any]:
    """Décision documentée du professionnel face à l'exclusion de données en devise étrangère (liée à l'état exact des données :
    toute nouvelle donnée étrangère exige une nouvelle décision)."""
    h = cm.ensure_editable(session, e)
    fx = foreign_currency(session, e)
    if not fx["excluded"]:
        raise ValidationFailure("Aucune donnée en devise étrangère à décider.")
    why = cm.clean(note, "Décision documentée", 20)
    dec = {"signature": fx["signature"], "note": why, "by": cm.clean(author, "Auteur"), "at": cm.now().isoformat()}
    st = dict(h.settings or {})
    st["currency_decision"] = dec
    h.settings = st
    cm.touch_status(h)
    cm.record(session, e, "scope", "currency", "currency_decision", None, {"amounts": fx["amounts"]}, author, justification=why)
    session.commit()
    return dec


def account_mapping(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Rattache les comptes de la balance N (à défaut du journal) aux cycles de la mission."""
    org = e.organization_id
    rows = cycles(session, e)
    n, n1 = work.chosen_periods(session, org, e)
    bal_n = bal_n1 = None
    reason: str | None = None
    basis = None
    if n is not None:
        bal_n, reason = work._balance(session, org, e, n)  # noqa: SLF001
        if bal_n is not None:
            basis = f"balance {n}"
    if bal_n is not None and n1 is not None:
        bal_n1, _ = work._balance(session, org, e, n1)  # noqa: SLF001
    accounts: dict[str, dict[str, Any]] = {}
    if bal_n is not None:
        for code, b in bal_n.items():
            prev = bal_n1.get(code) if bal_n1 else None
            accounts[code] = {
                "closing_n": b.closing,
                "closing_n1": prev.closing if prev else (ZERO if bal_n1 is not None else None),
                "label": b.label,
            }
    else:
        net = work._journal_net(session, org, e)  # noqa: SLF001
        if net is not None:
            basis = f"journal du {e.date_from} au {e.date_to}"
            accounts = {c: {"closing_n": v, "closing_n1": None, "label": None} for c, v in net.items()}
    if not accounts:
        return {
            "status": "insufficient",
            "reason": reason
            or "Ni balance ni journal importés pour cette mission : rattachement impossible.",
            "cycles": [],
            "unmapped": [],
            "basis": None,
            "inconsistencies": [],
        }
    threshold = svc.working_threshold(e)
    importance_pct = Decimal(str(cm.settings(cm.header(session, e)).get("importance_weight_pct", "5")))
    total_abs = sum((abs(a["closing_n"]) for a in accounts.values()), ZERO)
    # activité = Σ(débit + crédit) du journal de la période : un cycle à gros flux et petit solde (trésorerie) compte
    activity = _journal_activity(session, e)
    total_act = sum(activity.values(), ZERO) if activity else ZERO
    by_cycle: dict[str, list[str]] = {}
    unmapped: list[dict[str, Any]] = []
    ovr = mp.overrides(session, e)
    cls: dict[str, dict[str, Any]] = {}
    for code in sorted(accounts):
        cls[code] = mp.classify(code, rows, ovr)
        k = cls[code]["cycle"]
        a = accounts[code]
        if k is None:
            unmapped.append({"account": code, "label": a["label"], "closing_n": str(a["closing_n"]), "mapping_status": "unrecognised"})
        else:
            by_cycle.setdefault(k, []).append(code)
    out: list[dict[str, Any]] = []
    labels = {c.key: c for c in rows}
    for c in rows:
        codes = by_cycle.get(c.key, [])
        tot = sum((accounts[x]["closing_n"] for x in codes), ZERO)
        gross = sum((abs(accounts[x]["closing_n"]) for x in codes), ZERO)
        sig_accounts = [x for x in codes if abs(accounts[x]["closing_n"]) >= threshold]
        act_pct = (
            _pct(sum((activity.get(x, ZERO) for x in codes), ZERO), total_act)
            if activity and total_act
            else None
        )
        out.append(
            {
                "key": c.key,
                "label": c.label,
                "status": c.status,
                "accounts_count": len(codes),
                "accounts": [
                    {
                        "account": x,
                        "label": accounts[x]["label"],
                        "closing_n": str(accounts[x]["closing_n"]),
                        "closing_n1": None
                        if accounts[x]["closing_n1"] is None
                        else str(accounts[x]["closing_n1"]),
                        "mapping_status": cls[x]["status"],
                        "candidates": cls[x]["candidates"],
                    }
                    for x in codes
                ],
                "net_n": str(tot),
                "gross_n": str(gross),
                "weight_pct": _pct(gross, total_abs),
                "significant_accounts": sig_accounts,
                # importance = poids dans le total brut ≥ seuil configurable (paramètre du dossier) ; ce n'est pas un
                # score de risque. Les comptes ≥ seuil de travail restent listés (significant_accounts).
                "activity_pct": act_pct,
                "financially_important": bool(
                    (
                        _pct(gross, total_abs) is not None
                        and Decimal(_pct(gross, total_abs) or 0) >= importance_pct
                    )
                    or (act_pct is not None and Decimal(act_pct) >= importance_pct)
                ),
            }
        )
    inc: list[dict[str, Any]] = []
    for r in out:
        c = labels[r["key"]]
        if c.status in {"excluded", "not_applicable"} and r["significant_accounts"]:
            inc.append(
                {
                    "severity": "warning",
                    "cycle": c.key,
                    "message": f"Cycle « {c.label} » {lib.CYCLE_STATUSES[c.status].lower()} mais "
                    f"{len(r['significant_accounts'])} compte(s) ≥ seuil de travail "
                    f"({', '.join(r['significant_accounts'][:5])}).",
                }
            )
        if c.status == "included" and c.prefixes and r["accounts_count"] == 0:
            inc.append(
                {
                    "severity": "info",
                    "cycle": c.key,
                    "message": f"Cycle « {c.label} » inclus sans compte rattaché dans {basis} : "
                    "à confirmer (cela ne prouve pas qu'il soit sans objet).",
                }
            )
        if c.status == "to_review" and r["financially_important"]:
            inc.append(
                {
                    "severity": "info",
                    "cycle": c.key,
                    "message": f"Cycle « {c.label} » financièrement important et encore à examiner.",
                }
            )
    if unmapped:
        inc.append(
            {
                "severity": "warning",
                "cycle": None,
                "message": f"{len(unmapped)} compte(s) non rattaché(s) à un cycle : "
                + ", ".join(u["account"] for u in unmapped[:8])
                + ".",
            }
        )
    to_confirm = [
        {"account": x, "label": accounts[x]["label"], "candidates": v["candidates"], "note": v.get("note")}
        for x, v in cls.items()
        if v["status"] == "to_confirm"
    ]
    if to_confirm:
        inc.append(
            {
                "severity": "warning",
                "cycle": None,
                "message": f"{len(to_confirm)} compte(s) à confirmer (rattachement ambigu) : "
                + ", ".join(t["account"] for t in to_confirm[:8])
                + ".",
            }
        )
    return {
        "status": "completed",
        "to_confirm": to_confirm,
        "basis": basis,
        "period_n": n,
        "period_n1": n1,
        "threshold": str(threshold),
        "cycles": out,
        "unmapped": unmapped,
        "inconsistencies": inc,
        "total_gross_n": str(total_abs),
        "note": (
            "Rattachement par préfixes de comptes modifiables (choix de travail, non validé). "
            f"« Financièrement important » : poids dans le total brut des soldes OU part de l'activité du journal "
            f"≥ {importance_pct} % (réglage du dossier « importance_weight_pct », à contextualiser) ; "
            "ce n'est pas un score de risque."
        ),
    }


# ---------- documents de référence ----------


def documents(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    rows = list(
        session.scalars(
            select(PlanDocument)
            .where(PlanDocument.engagement_id == e.id, PlanDocument.removed_at.is_(None))
            .order_by(PlanDocument.created_at)
        )
    )
    out = []
    for d in rows:
        status, result, obsolete = "enregistré", None, False
        if d.batch_id:
            b = session.get(ImportBatch, d.batch_id)
            if b is None:
                status, obsolete = "introuvable", True
            else:
                status = {
                    "committed": "importé",
                    "superseded": "remplacé (obsolète)",
                    "deleted": "supprimé (obsolète)",
                    "staged": "en attente",
                }.get(b.status, b.status)
                obsolete = b.status in {"superseded", "deleted"}
                rep = b.validation_report or {}
                result = ("valide" if rep.get("can_commit") else "à examiner") if rep else None
        out.append(
            {
                "id": d.id,
                "kind": d.kind,
                "kind_label": lib.DOC_KINDS.get(d.kind, d.kind),
                "name": d.name,
                "doc_date": d.doc_date.isoformat() if d.doc_date else None,
                "fiscal_year": d.fiscal_year,
                "source": d.source,
                "version": d.version,
                "reference": d.reference,
                "batch_id": d.batch_id,
                "document_id": d.document_id,
                "processing_status": status,
                "validation_result": result,
                "obsolete": obsolete,
                "created_by": d.created_by,
            }
        )
    return out


def add_document(
    session: Session,
    e: AuditEngagement,
    author: str,
    *,
    kind: str,
    name: str,
    doc_date: date | None = None,
    fiscal_year: str | None = None,
    source: str | None = None,
    version: str | None = None,
    reference: str | None = None,
    batch_id: str | None = None,
    document_id: str | None = None,
) -> PlanDocument:
    cm.ensure_editable(session, e)
    if kind not in lib.DOC_KINDS:
        raise ValidationFailure("Type de document inconnu.")
    if batch_id:
        b = session.get(ImportBatch, batch_id)
        if b is None or b.organization_id != e.organization_id:
            raise ValidationFailure("Import introuvable pour ce dossier client.")
    if document_id:
        dd = session.get(Document, document_id)
        if dd is None or dd.organization_id != e.organization_id:
            raise ValidationFailure("Pièce introuvable pour ce dossier client.")
    d = PlanDocument(
        engagement_id=e.id,
        kind=kind,
        name=cm.clean(name, "Nom"),
        doc_date=doc_date,
        fiscal_year=fiscal_year,
        source=source,
        version=version,
        reference=reference,
        batch_id=batch_id,
        document_id=document_id,
        created_by=cm.clean(author, "Auteur"),
    )
    session.add(d)
    cm.record(session, e, "document", None, "create", None, {"kind": kind, "name": name}, author)
    session.commit()
    return d


def remove_document(session: Session, e: AuditEngagement, did: str, author: str) -> None:
    cm.ensure_editable(session, e)
    d = cm.get_row(session, PlanDocument, did, e, "Document")
    d.removed_at = cm.now()
    cm.record(session, e, "document", did, "remove", {"name": d.name}, None, author)
    session.commit()


def auto_documents(session: Session, e: AuditEngagement, author: str) -> int:
    """Référence les imports comptables actifs (balance, journal) comme documents de la mission, une seule fois."""
    cm.ensure_editable(session, e)
    from app.versioning import service as versions

    ver = versions.current_version(session, e.organization_id)
    if ver is None:
        return 0
    have = {
        d.batch_id for d in session.scalars(select(PlanDocument).where(PlanDocument.engagement_id == e.id))
    }
    added = 0
    for bid in sorted(versions.batch_ids_for(session, e.organization_id, ver.id)):
        if bid in have:
            continue
        b = session.get(ImportBatch, bid)
        if b is None:
            continue
        kind = "trial_balance" if b.kind == "trial_balance" else "ledger"
        name = b.source_file.original_name if b.source_file else f"Import {bid[:8]}"
        session.add(
            PlanDocument(
                engagement_id=e.id,
                kind=kind,
                name=name,
                batch_id=bid,
                source="import FinPilot",
                version=f"V{ver.number}",
                fiscal_year=",".join(b.periods or []) or None,
                created_by=author or "système",
            )
        )
        added += 1
    if added:
        cm.record(
            session, e, "document", None, "auto_reference", None, {"added": added}, author, origin="system"
        )
    session.commit()
    return added


# ---------- synthèse du module ----------


def scope_overview(session: Session, e: AuditEngagement) -> dict[str, Any]:
    h = cm.header(session, e)
    rows = cycles(session, e)
    ent = entity_status(h)
    mapping = account_mapping(session, e)
    docs = documents(session, e)
    typ_label, supported = lib.ENGAGEMENT_TYPES.get(h.engagement_type, (h.engagement_type, False))
    missing: list[str] = [f"Information entité obligatoire manquante : {m}" for m in ent["missing_required"]]
    if not rows:
        missing.append("Aucun cycle défini : chargez la bibliothèque de cycles.")
    pending = [c.label for c in rows if c.status == "to_review"]
    if rows and pending:
        missing.append(f"{len(pending)} cycle(s) encore à examiner.")
    kinds = {d["kind"] for d in docs}
    for k in ("engagement_letter", "trial_balance"):
        if k not in kinds:
            missing.append(f"Document de référence non associé : {lib.DOC_KINDS[k]}.")
    limits = []
    if not supported:
        limits.append(
            f"La nature « {typ_label} » n'est pas pleinement prise en charge : la méthodologie "
            "de FinPilot est conçue pour l'audit financier externe."
        )
    if mapping["status"] != "completed":
        limits.append(mapping["reason"])
    return {
        "reference": h.reference,
        "engagement_type": h.engagement_type,
        "engagement_type_label": typ_label,
        "methodology_supported": supported,
        "responsible": h.responsible,
        "deadline": h.deadline.isoformat() if h.deadline else None,
        "general_objective": h.general_objective,
        "settings": cm.settings(h),
        "entity": ent,
        "cycles": [cycle_out(c) for c in rows],
        "mapping": mapping,
        "documents": docs,
        "missing": missing,
        "limits": limits,
        "included": [c.key for c in rows if c.status == "included"],
        "excluded": [c.key for c in rows if c.status in {"excluded", "not_applicable"}],
    }
