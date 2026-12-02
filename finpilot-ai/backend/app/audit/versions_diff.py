"""Comparaison de versions de données d'une mission : écarts de balance compte par compte et impact sur les
feuilles de travail.

Déterministe, sans LLM, lecture seule. Deux usages :
- `balance_diff` : « V1 contre V2 » : comptes créés, supprimés ou dont le solde a varié, impact indicatif
  sur le résultat, écart par rapport au seuil de travail ;
- `assess_workpapers` : pour chaque feuille de travail calculée sur une version antérieure, dit si elle est
  remplacée par une feuille identique sur la version courante, impactée par les données modifiées, ou non
  impactée. Rien n'est supprimé ni modifié : les anciennes feuilles restent consultables.

Prudence : en cas de doute (règles modifiées, données historiques absentes, type de feuille inconnu), une
feuille est déclarée impactée, jamais non impactée.
"""

from collections import Counter
from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounting.chart import get_mapping, matches
from app.audit import service as svc
from app.imports.service import get_org
from app.persistence.models import (
    AccountingEntry,
    AuditEngagement,
    AuditWorkpaper,
    DataVersion,
    TrialBalance,
)
from app.versioning import service as versions

ZERO = Decimal(0)
JOURNAL_EXTENSION_DAYS = 90  # certains tests lisent aussi les jours suivant la clôture
MAX_LISTED = 200  # comptes listés au plus dans une comparaison (le total reste exact)
MAX_REASON_ACCOUNTS = 6

LIMITS = (
    "Comparaison des soldes de clôture de la balance entre deux versions de données de la même période. "
    "L'impact sur le résultat est indicatif (produits − charges d'après les comptes de gestion du "
    "référentiel) et ne remplace pas la revue de l'auditeur. Un compte inchangé n'est pas pour autant "
    "correct : seule la variation entre versions est mesurée."
)


# ---------- lecture des données d'une version ----------


def _journal_counter(
    session: Session, org_id: str, ids: set[str], e: AuditEngagement, extra_days: int
) -> Counter[tuple[Any, ...]]:
    """Lignes du journal de la mission (période et devise), comparées sur leur CONTENU : un réimport qui
    ne change que l'ordre ou le numéro de ligne n'est pas une modification."""
    rows = session.execute(
        select(
            AccountingEntry.entry_id,
            AccountingEntry.entry_date,
            AccountingEntry.account_code,
            AccountingEntry.debit,
            AccountingEntry.credit,
            AccountingEntry.description,
            AccountingEntry.journal_code,
        ).where(
            AccountingEntry.organization_id == org_id,
            AccountingEntry.batch_id.in_(ids),
            AccountingEntry.entry_date >= e.date_from,
            AccountingEntry.entry_date <= e.date_to + timedelta(days=extra_days),
            AccountingEntry.currency == e.currency,
        )
    )
    return Counter(tuple(r) for r in rows)


def journal_changed_accounts(
    session: Session,
    org_id: str,
    e: AuditEngagement,
    old: DataVersion,
    new: DataVersion,
    extra_days: int = JOURNAL_EXTENSION_DAYS,
) -> set[str]:
    a = _journal_counter(session, org_id, versions.batch_ids_for(session, org_id, old.id), e, extra_days)
    b = _journal_counter(session, org_id, versions.batch_ids_for(session, org_id, new.id), e, extra_days)
    return {k[2] for k in list((a - b).keys()) + list((b - a).keys())}


Bal = dict[str, dict[str, Any]]


def _balance_map(session: Session, org_id: str, ids: set[str], currency: str, period: str) -> Bal:
    rows = session.scalars(
        select(TrialBalance).where(
            TrialBalance.organization_id == org_id,
            TrialBalance.batch_id.in_(ids),
            TrialBalance.currency == currency,
            TrialBalance.period == period,
        )
    )
    out: Bal = {}
    for r in rows:
        closing = (
            r.closing_debit - r.closing_credit
            if r.closing_debit is not None and r.closing_credit is not None
            else None
        )
        opening = (
            r.opening_debit - r.opening_credit
            if r.opening_debit is not None and r.opening_credit is not None
            else None
        )
        movement = (
            r.movement_debit - r.movement_credit
            if r.movement_debit is not None and r.movement_credit is not None
            else None
        )
        cur = out.get(r.account_code)
        if cur is None:
            out[r.account_code] = {
                "label": r.account_label,
                "closing": closing,
                "opening": opening,
                "movement": movement,
            }
        else:  # plusieurs lignes pour un même compte : cumul (None contamine, jamais zéro)
            for k, v in (("closing", closing), ("opening", opening), ("movement", movement)):
                cur[k] = None if cur[k] is None or v is None else cur[k] + v
    return out


def balance_changed_accounts(
    session: Session,
    org_id: str,
    e: AuditEngagement,
    old: DataVersion,
    new: DataVersion,
    period: str,
) -> set[str]:
    a = _balance_map(session, org_id, versions.batch_ids_for(session, org_id, old.id), e.currency, period)
    b = _balance_map(session, org_id, versions.batch_ids_for(session, org_id, new.id), e.currency, period)
    return {c for c in set(a) | set(b) if _line_key(a.get(c)) != _line_key(b.get(c))}


def _line_key(x: dict[str, Any] | None) -> tuple[Any, ...] | None:
    return None if x is None else (x["closing"], x["opening"], x["movement"])


def _available_periods(session: Session, org_id: str, e: AuditEngagement, vs: list[DataVersion]) -> list[str]:
    out: set[str] = set()
    for v in vs:
        ids = versions.batch_ids_for(session, org_id, v.id)
        if ids:
            out |= set(
                session.scalars(
                    select(TrialBalance.period)
                    .where(
                        TrialBalance.organization_id == org_id,
                        TrialBalance.batch_id.in_(ids),
                        TrialBalance.currency == e.currency,
                    )
                    .distinct()
                )
            )
    return sorted(out)


# ---------- comparaison de balances ----------


def _result_of(bal: Bal, rev_prefixes: list[str], exp_prefixes: list[str]) -> Decimal | None:
    total = ZERO
    for code, x in bal.items():
        is_rev, is_exp = matches(code, rev_prefixes), matches(code, exp_prefixes)
        if not (is_rev or is_exp):
            continue
        if x["closing"] is None:
            return None  # solde incomplet : pas de chiffre plutôt qu'un faux chiffre
        total -= x["closing"]  # résultat = produits − charges = −(somme des soldes débit − crédit)
    return total


def _money(v: Decimal | None) -> str | None:
    return None if v is None else str(v)


def balance_diff(
    session: Session,
    org_id: str,
    e: AuditEngagement,
    from_id: str | None = None,
    to_id: str | None = None,
    period: str | None = None,
) -> dict[str, Any]:
    cur = versions.current_version(session, org_id)
    new = versions.get_version(session, org_id, to_id) if to_id else cur
    if new is None:
        return {"status": "unavailable", "reason": "Aucune donnée importée.", "limits": LIMITS}
    if from_id:
        old = versions.get_version(session, org_id, from_id)
    elif new.parent_version_id:
        old = versions.get_version(session, org_id, new.parent_version_id)
    else:
        return {
            "status": "unavailable",
            "reason": "Une seule version de données : rien à comparer.",
            "to_version": versions.version_ref(new),
            "limits": LIMITS,
        }
    head: dict[str, Any] = {
        "from_version": versions.version_ref(old),
        "to_version": versions.version_ref(new),
        "imports": versions.diff_versions(old, new),
        "limits": LIMITS,
    }
    if old.id == new.id:
        return {"status": "unavailable", "reason": "Les deux versions sont identiques.", **head}
    avail = _available_periods(session, org_id, e, [old, new])
    if period is None:
        from app.audit import work  # import tardif : work utilise ce module pour les blocages

        period = work.chosen_periods(session, org_id, e)[0]
    if period is None or period not in avail:
        return {
            "status": "insufficient",
            "reason": "Aucune période de balance à comparer : choisissez une période disponible."
            if avail
            else "Aucune balance dans ces versions.",
            "available_periods": avail,
            **head,
        }
    a = _balance_map(session, org_id, versions.batch_ids_for(session, org_id, old.id), e.currency, period)
    b = _balance_map(session, org_id, versions.batch_ids_for(session, org_id, new.id), e.currency, period)
    threshold = svc.working_threshold(e)
    rows: list[dict[str, Any]] = []
    created = removed = changed = unchanged = over = 0
    net = abs_total = ZERO
    for code in sorted(set(a) | set(b)):
        x, y = a.get(code), b.get(code)
        if x is not None and y is not None and _line_key(x) == _line_key(y):
            unchanged += 1
            continue
        status = "created" if x is None else "removed" if y is None else "changed"
        created += status == "created"
        removed += status == "removed"
        changed += status == "changed"
        oc = None if x is None else x["closing"]
        nc = None if y is None else y["closing"]
        old_v = ZERO if x is None else oc  # compte créé : solde antérieur nul (le compte n'existait pas)
        new_v = ZERO if y is None else nc
        delta = None if old_v is None or new_v is None else new_v - old_v
        is_over = delta is not None and abs(delta) >= threshold
        over += is_over
        if delta is not None:
            net += delta
            abs_total += abs(delta)
        rows.append(
            {
                "account": code,
                "label": (y or x or {}).get("label"),
                "status": status,
                "old_closing": _money(oc),
                "new_closing": _money(nc),
                "delta": _money(delta),
                "over_threshold": is_over,
                "other_fields_changed": status == "changed"
                and x is not None
                and y is not None
                and x["closing"] == y["closing"],
            }
        )
    rows.sort(key=lambda r: -abs(Decimal(r["delta"])) if r["delta"] is not None else Decimal(-1))
    mapping = get_mapping(get_org(session, org_id).chart_of_accounts)
    if mapping is None:
        impact: dict[str, Any] = {
            "value": None,
            "reason": "Référentiel comptable non configuré pour le dossier.",
        }
    else:
        ro = _result_of(a, mapping.revenue_prefixes, mapping.expense_prefixes)
        rn = _result_of(b, mapping.revenue_prefixes, mapping.expense_prefixes)
        if ro is None or rn is None:
            impact = {"value": None, "reason": "Soldes de clôture incomplets sur les comptes de gestion."}
        else:
            impact = {
                "value": str(rn - ro),
                "old_result": str(ro),
                "new_result": str(rn),
                "reason": None,
                "note": "Résultat = produits − charges (comptes de gestion du référentiel), indicatif.",
            }
    return {
        "status": "completed",
        **head,
        "period": period,
        "available_periods": avail,
        "working_threshold": str(threshold),
        "accounts": rows[:MAX_LISTED],
        "accounts_truncated": len(rows) > MAX_LISTED,
        "summary": {
            "created": created,
            "removed": removed,
            "changed": changed,
            "unchanged": unchanged,
            "modified_total": created + removed + changed,
            "over_threshold": over,
            "net_delta": str(net),
            "absolute_delta": str(abs_total),
            "result_impact": impact,
        },
    }


# ---------- feuilles de travail face aux versions ----------


def _same_config(a: AuditWorkpaper, b: AuditWorkpaper) -> bool:
    pa, pb = dict(a.result.get("params") or {}), dict(b.result.get("params") or {})
    pa.pop("seed", None)
    pb.pop("seed", None)
    return pa == pb


def _superseded_by(
    w: AuditWorkpaper,
    sheets: list[AuditWorkpaper],
    versions_by_id: dict[str, DataVersion],
    current: DataVersion,
) -> AuditWorkpaper | None:
    """Feuille plus récente, de même nature et mêmes paramètres, calculée sur la version courante."""
    for o in sheets:
        v = versions_by_id.get(o.data_version_id)
        if (
            o.id != w.id
            and o.kind == w.kind
            and o.code == w.code
            and o.created_at > w.created_at
            and v is not None
            and v.fingerprint == current.fingerprint
            and _same_config(o, w)
        ):
            return o
    return None


def _names(codes: set[str]) -> str:
    ordered = sorted(codes)
    more = len(ordered) - MAX_REASON_ACCOUNTS
    return ", ".join(ordered[:MAX_REASON_ACCOUNTS]) + (f" et {more} autre(s)" if more > 0 else "")


def _impact_reasons(
    session: Session,
    org_id: str,
    e: AuditEngagement,
    w: AuditWorkpaper,
    old: DataVersion,
    current: DataVersion,
) -> list[str]:
    reasons: list[str] = []
    d = versions.diff_versions(old, current)
    if w.engine_version != versions.ENGINE_RULES_VERSION or d["rules_changed"]:
        reasons.append("règles de calcul ou référentiel modifiés")
    ok, missing = versions.reproducibility(session, old)
    if not ok:
        reasons.append("données historiques absentes (" + ", ".join(missing) + ")")
    kinds = {s["kind"] for s in d["added_imports"] + d["removed_imports"]}
    if w.kind in ("test", "sample"):
        if "journal" in kinds:
            acc = journal_changed_accounts(session, org_id, e, old, current)
            if acc:
                reasons.append(f"écritures modifiées dans la période de la mission (comptes {_names(acc)})")
    elif w.kind == "lead":
        if "journal" in kinds:
            acc = journal_changed_accounts(session, org_id, e, old, current, 0)
            if acc:
                reasons.append(f"écritures du journal modifiées (comptes {_names(acc)})")
        if "trial_balance" in kinds:
            for p in {w.result.get("period_n"), w.result.get("period_n1")} - {None}:
                acc = balance_changed_accounts(session, org_id, e, old, current, str(p))
                if acc:
                    reasons.append(f"balance {p} modifiée (comptes {_names(acc)})")
    else:
        reasons.append("type de feuille non évalué : considérée comme impactée par prudence")
    return reasons


def assess_workpapers(session: Session, org_id: str, e: AuditEngagement) -> dict[str, dict[str, Any]]:
    """État de chaque feuille de la mission face à la version courante des données.

    - current      : calculée sur la version courante ;
    - superseded   : version antérieure, remplacée par une feuille identique sur la version courante
                     (ne bloque plus la clôture, reste consultable) ;
    - impacted     : version antérieure et données modifiées touchant la feuille : à revoir ou à refaire ;
    - unaffected   : version antérieure mais les données qu'elle utilise sont identiques : son résultat
                     serait le même sur la version courante.
    """
    current = versions.current_version(session, org_id)
    sheets = list(
        session.scalars(
            select(AuditWorkpaper)
            .where(AuditWorkpaper.engagement_id == e.id)
            .order_by(AuditWorkpaper.created_at, AuditWorkpaper.id)
        )
    )
    out: dict[str, dict[str, Any]] = {}
    if current is None:
        return {w.id: {"state": "current", "reasons": [], "superseded_by": None} for w in sheets}
    vers = {
        v.id: v for v in session.scalars(select(DataVersion).where(DataVersion.organization_id == org_id))
    }
    for w in sheets:
        old = vers.get(w.data_version_id)
        if old is None or old.fingerprint == current.fingerprint:
            out[w.id] = {"state": "current", "reasons": [], "superseded_by": None}
            continue
        sup = _superseded_by(w, sheets, vers, current)
        if sup is not None:
            out[w.id] = {
                "state": "superseded",
                "reasons": ["remplacée par une feuille identique calculée sur la version courante"],
                "superseded_by": sup.id,
            }
            continue
        reasons = _impact_reasons(session, org_id, e, w, old, current)
        out[w.id] = {
            "state": "impacted" if reasons else "unaffected",
            "reasons": reasons
            or ["les données utilisées par cette feuille sont identiques dans la version courante"],
            "superseded_by": None,
        }
    return out
