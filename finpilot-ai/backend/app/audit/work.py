"""Mission d'audit complète : planification, feuilles maîtresses, programme de travail, échantillons audités,
anomalies relevées, points d'audit, synthèse et clôture. Tout calcul est déterministe (Decimal, aucun LLM).
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounting.chart import AccountMapping, get_mapping, matches
from app.accounting.classification import CATEGORIES, BalanceClassification
from app.audit import engine as eng
from app.audit import lead as ld
from app.audit import misstatements as mst
from app.audit import mus
from app.audit import planning as pl
from app.audit import service as svc
from app.audit import versions_diff as vd
from app.core.errors import ConflictError, NotFoundError
from app.diagnostic import balance as bal
from app.imports.service import get_org
from app.persistence.models import (
    AccountingEntry,
    AuditEngagement,
    AuditFinding,
    AuditMisstatement,
    AuditProcedure,
    AuditSampleItem,
    AuditWorkpaper,
    TrialBalance,
)
from app.versioning import service as versions

ZERO = Decimal(0)
PROC_STATUS = {
    "not_started": "Non commencée",
    "in_progress": "En cours",
    "done": "Terminée",
    "not_applicable": "Non applicable",
}
RISK = {"high": "Élevé", "medium": "Moyen", "low": "Faible"}
FINDING_STATUS = {"open": "Ouvert", "communicated": "Communiqué à la direction", "closed": "Clos"}


def _now() -> datetime:
    return datetime.now(UTC)


def _mapping(session: Session, org_id: str) -> AccountMapping | None:
    return get_mapping(get_org(session, org_id).chart_of_accounts)


# ---------- données ----------


def _ids(session: Session, org_id: str) -> set[str]:
    ver = versions.current_version(session, org_id)
    if ver is None:
        return set()
    return versions.batch_ids_for(session, org_id, ver.id)


def balance_periods(session: Session, org_id: str, e: AuditEngagement) -> list[str]:
    ids = _ids(session, org_id)
    if not ids:
        return []
    return sorted(
        set(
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
    )


def chosen_periods(session: Session, org_id: str, e: AuditEngagement) -> tuple[str | None, str | None]:
    plan = e.planning or {}
    avail = balance_periods(session, org_id, e)
    n = plan.get("balance_period_n")
    if n is None:
        for cand in (f"{e.date_to:%Y-%m}", f"{e.date_to:%Y}"):
            if cand in avail:
                n = cand
                break
    n1 = plan.get("balance_period_n1")
    if n1 is None and n in avail:
        i = avail.index(n)
        n1 = avail[i - 1] if i > 0 else None
    return n, n1


def _balance(
    session: Session, org_id: str, e: AuditEngagement, period: str
) -> tuple[dict[str, ld.BalLine] | None, str | None]:
    rows = list(
        session.scalars(
            select(TrialBalance).where(
                TrialBalance.organization_id == org_id,
                TrialBalance.batch_id.in_(_ids(session, org_id)),
                TrialBalance.currency == e.currency,
                TrialBalance.period == period,
            )
        )
    )
    if not rows:
        return None, f"Aucune balance pour la période {period}."
    out: dict[str, ld.BalLine] = {}
    for r in rows:
        if r.closing_debit is None or r.closing_credit is None:
            return None, f"Balance {period} : soldes de clôture incomplets (compte {r.account_code})."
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
        prev = out.get(r.account_code)
        if prev is not None:  # plusieurs lignes pour un même compte : cumul
            out[r.account_code] = ld.BalLine(
                prev.closing + r.closing_debit - r.closing_credit,
                None if prev.opening is None or opening is None else prev.opening + opening,
                None if prev.movement is None or movement is None else prev.movement + movement,
                prev.label,
            )
        else:
            out[r.account_code] = ld.BalLine(
                r.closing_debit - r.closing_credit, opening, movement, r.account_label
            )
    return out, None


def _journal_net(session: Session, org_id: str, e: AuditEngagement) -> dict[str, Decimal] | None:
    rows = list(
        session.execute(
            select(AccountingEntry.account_code, AccountingEntry.debit, AccountingEntry.credit).where(
                AccountingEntry.organization_id == org_id,
                AccountingEntry.batch_id.in_(_ids(session, org_id)),
                AccountingEntry.currency == e.currency,
                AccountingEntry.entry_date >= e.date_from,
                AccountingEntry.entry_date <= e.date_to,
            )
        )
    )
    if not rows:
        return None
    out: dict[str, Decimal] = {}
    for acc, d, c in rows:
        out[acc] = out.get(acc, ZERO) + d - c
    return out


# ---------- planification ----------


def cycles(e: AuditEngagement) -> list[pl.Cycle]:
    raw = (e.planning or {}).get("cycles") or pl.DEFAULT_CYCLES
    return [pl.Cycle.model_validate(c) for c in raw]


def benchmarks(session: Session, org_id: str, e: AuditEngagement) -> dict[str, dict[str, Any]]:
    """Valeur de chaque repère avec sa provenance ; « indisponible » avec le motif, jamais zéro."""
    out: dict[str, dict[str, Any]] = {}
    mapping = _mapping(session, org_id)
    jn = _journal_net(session, org_id, e)
    n, _ = chosen_periods(session, org_id, e)
    bal_n, why_bal = _balance(session, org_id, e, n) if n else (None, "Aucune période de balance retenue.")
    for key in ("revenue", "expenses", "result"):
        label, practice = pl.BENCHMARKS[key]
        if mapping is None:
            out[key] = {
                "label": label,
                "practice": practice,
                "value": None,
                "reason": "Référentiel comptable non configuré pour le dossier.",
            }
            continue
        src: dict[str, Decimal] | None = jn
        origin = f"journal du {e.date_from} au {e.date_to}"
        if src is None and bal_n is not None:
            src = {a: b.movement if b.movement is not None else b.closing for a, b in bal_n.items()}
            origin = f"balance {n}"
        if src is None:
            out[key] = {
                "label": label,
                "practice": practice,
                "value": None,
                "reason": "Ni journal ni balance dans le périmètre de la mission.",
            }
            continue
        rev = -sum((v for a, v in src.items() if matches(a, mapping.revenue_prefixes)), ZERO)
        exp = sum((v for a, v in src.items() if matches(a, mapping.expense_prefixes)), ZERO)
        val = {"revenue": rev, "expenses": exp, "result": abs(rev - exp)}[key]
        out[key] = {
            "label": label,
            "practice": practice,
            "value": str(val) if val > 0 else None,
            "reason": None if val > 0 else "Valeur nulle ou négative : repère inutilisable.",
            "source": origin,
        }
        if key == "result":  # la valeur absolue ne doit pas masquer le sens du résultat
            out[key]["result_sign"] = "déficit" if rev - exp < 0 else ("bénéfice" if rev - exp > 0 else "nul")
    org = get_org(session, org_id)
    cls = (
        BalanceClassification.model_validate(org.balance_classification)
        if org.balance_classification
        else None
    )
    for key in ("total_assets", "equity"):
        label, practice = pl.BENCHMARKS[key]
        if bal_n is None or cls is None or mapping is None:
            reason = (
                why_bal
                if bal_n is None
                else (
                    "Classification du bilan non déclarée." if cls is None else "Référentiel non configuré."
                )
            )
            out[key] = {"label": label, "practice": practice, "value": None, "reason": reason}
            continue
        closing = {a: b.closing for a, b in bal_n.items()}
        r = bal.read_period(n or "", closing, True, {}, mapping, cls, e.currency)
        if not r.usable:
            out[key] = {"label": label, "practice": practice, "value": None, "reason": " ".join(r.reasons)}
            continue
        bval: Decimal | None
        if key == "equity":
            eq = r.amounts.get("equity")
            bval = None if eq is None else eq + (r.result_added or ZERO)
        else:
            assets = [r.amounts.get(k) for k, v in CATEGORIES.items() if v[1] == "asset"]
            bval = None if any(a is None for a in assets) else sum((a for a in assets if a is not None), ZERO)
        out[key] = {
            "label": label,
            "practice": practice,
            "value": str(bval) if bval and bval > 0 else None,
            "reason": None if bval and bval > 0 else "Catégories non déclarées ou total non positif.",
            "source": f"balance {n}, classification déclarée par {cls.confirmed_by}",
        }
    out["manual"] = {"label": pl.BENCHMARKS["manual"][0], "practice": "—", "value": None, "reason": None}
    return out


def set_planning(
    session: Session,
    org_id: str,
    e: AuditEngagement,
    plan: pl.MaterialityPlan,
    cyc: list[pl.Cycle] | None,
    period_n: str | None,
    period_n1: str | None,
) -> AuditEngagement:
    svc.ensure_open(e)
    if cyc is not None:
        ov = pl.overlapping(cyc)
        if ov:
            raise ConflictError("Préfixes attribués à deux cycles : " + ", ".join(ov) + ".")
        if len({c.key for c in cyc}) != len(cyc):
            raise ConflictError("Clés de cycle en double.")
    avail = balance_periods(session, org_id, e)
    for p in (period_n, period_n1):
        if p is not None and p not in avail:
            raise ConflictError(f"Période de balance inconnue : {p}.")
    planning = dict(e.planning or {})
    planning.update(balance_period_n=period_n, balance_period_n1=period_n1)
    if cyc is not None:
        planning["cycles"] = [c.model_dump() for c in cyc]
    e.planning = dict(planning)  # périodes d'abord : le repère de bilan en dépend
    if plan.benchmark == "manual":
        base = plan.benchmark_value
        source = "montant saisi par l'auditeur"
    else:
        bm = benchmarks(session, org_id, e)[plan.benchmark]
        if bm["value"] is None:
            raise ConflictError(f"Repère « {bm['label']} » indisponible : {bm['reason']}")
        base, source = Decimal(bm["value"]), bm.get("source", "")
    assert base is not None
    th = pl.compute_thresholds(base, plan)
    planning["materiality"] = plan.model_dump(mode="json") | {
        "benchmark_value": str(base),
        "benchmark_source": source,
        "overall": str(th["overall"]),
        "performance": str(th["performance"]),
        "trivial": str(th["trivial"]),
        "decided_at": _now().isoformat(),
        "formula": "seuil global = repère × % ; seuil de travail = seuil global × % ; "
        "seuil d'anomalies insignifiantes = seuil global × %",
    }
    e.planning = dict(planning)  # nouvelle valeur : colonne JSON non suivie en mutation
    e.materiality = th["overall"]
    e.performance_materiality = th["performance"]
    e.trivial_threshold = th["trivial"]
    e.materiality_basis = plan.justification
    session.commit()
    return e


# ---------- feuilles maîtresses ----------


def lead_schedule(session: Session, org_id: str, e: AuditEngagement) -> dict[str, Any]:
    n, n1 = chosen_periods(session, org_id, e)
    if n is None:
        return {
            "status": "insufficient",
            "reason": "Aucune balance N retenue (planification) ou disponible.",
            "available_periods": balance_periods(session, org_id, e),
        }
    bal_n, why = _balance(session, org_id, e, n)
    if bal_n is None:
        return {
            "status": "insufficient",
            "reason": why,
            "available_periods": balance_periods(session, org_id, e),
        }
    bal_n1, why1 = _balance(session, org_id, e, n1) if n1 else (None, "Pas de balance N-1 retenue.")
    mapping = _mapping(session, org_id)
    plp = tuple((mapping.revenue_prefixes + mapping.expense_prefixes) if mapping else ["6", "7"])
    res = ld.build(bal_n, bal_n1, _journal_net(session, org_id, e), cycles(e), svc.working_threshold(e), plp)
    notes = []
    if bal_n1 is None:
        notes.append(f"N-1 non disponible : {why1} Variations et continuité non vérifiables.")
    if res["checks"]["opening_blank"]:
        notes.append(
            "Colonnes d'ouverture de la balance N toutes à zéro alors que N-1 a des soldes : ouverture "
            "considérée comme non renseignée, continuité N-1 → N non vérifiable."
        )
    if res["checks"]["journal_available"] is False:
        notes.append(
            "Aucun journal dans la période de la mission : rapprochement balance / journal non vérifiable."
        )
    return {
        "status": "completed",
        "period_n": n,
        "period_n1": n1,
        **res,
        "notes": notes,
        "cycles_note": pl.CYCLES_NOTE,
    }


def freeze_lead(session: Session, org_id: str, e: AuditEngagement, author: str) -> AuditWorkpaper:
    svc.ensure_open(e)
    res = lead_schedule(session, org_id, e)
    if res["status"] != "completed":
        raise ConflictError(res["reason"])
    ver = versions.current_version(session, org_id)
    assert ver is not None
    w = AuditWorkpaper(
        engagement_id=e.id,
        organization_id=org_id,
        data_version_id=ver.id,
        kind="lead",
        code="lead_schedule",
        title=f"Feuilles maîtresses {res['period_n1'] or '—'} → {res['period_n']}",
        result=res,
        engine_version=versions.ENGINE_RULES_VERSION,
        created_by=author,
    )
    session.add(w)
    session.commit()
    return w


# ---------- programme de travail ----------


def procedures(session: Session, e: AuditEngagement) -> list[AuditProcedure]:
    return list(
        session.scalars(
            select(AuditProcedure)
            .where(AuditProcedure.engagement_id == e.id)
            .order_by(AuditProcedure.created_at, AuditProcedure.id)
        )
    )


def init_program(session: Session, e: AuditEngagement) -> list[AuditProcedure]:
    svc.ensure_open(e)
    existing = {(p.cycle, p.title) for p in procedures(session, e)}
    base = _now()
    for i, (cyc, title, assertions, test_code) in enumerate(pl.LIBRARY):
        if (cyc, title) in existing:
            continue
        # horodatage croissant : l'ordre de la bibliothèque est conservé à l'affichage
        session.add(
            AuditProcedure(
                engagement_id=e.id,
                cycle=cyc,
                title=title,
                assertions=assertions,
                test_code=test_code,
                source="library",
                workpaper_ids=[],
                created_at=base + timedelta(microseconds=i),
            )
        )
    session.commit()
    return procedures(session, e)


def get_procedure(session: Session, e: AuditEngagement, pid: str) -> AuditProcedure:
    p = session.get(AuditProcedure, pid)
    if p is None or p.engagement_id != e.id:
        raise NotFoundError("Procédure introuvable.")
    return p


def add_procedure(
    session: Session, e: AuditEngagement, cycle: str, title: str, assertions: str, test_code: str | None
) -> AuditProcedure:
    svc.ensure_open(e)
    if test_code is not None and test_code not in eng.META:
        raise ConflictError(f"Test inconnu : {test_code}.")
    bad = [a for a in assertions.split() if a not in pl.ASSERTIONS]
    if bad:
        raise ConflictError("Assertions inconnues : " + ", ".join(bad) + ".")
    p = AuditProcedure(
        engagement_id=e.id,
        cycle=cycle,
        title=title,
        assertions=assertions,
        test_code=test_code,
        source="custom",
        workpaper_ids=[],
    )
    session.add(p)
    session.commit()
    return p


def _clear_signoffs(p: AuditProcedure) -> None:
    p.prepared_by = p.prepared_at = p.reviewed_by = p.reviewed_at = None


def update_procedure(
    session: Session, e: AuditEngagement, p: AuditProcedure, changes: dict[str, Any]
) -> AuditProcedure:
    """Toute modification efface les visas : la procédure doit être revisée (traçabilité de la revue)."""
    svc.ensure_open(e)
    if "status" in changes and changes["status"] not in PROC_STATUS:
        raise ConflictError("Statut de procédure inconnu.")
    if "workpaper_ids" in changes:
        ids = changes["workpaper_ids"]
        known = set(session.scalars(select(AuditWorkpaper.id).where(AuditWorkpaper.engagement_id == e.id)))
        if any(i not in known for i in ids):
            raise ConflictError("Feuille de travail inconnue dans cette mission.")
    for k, v in changes.items():
        setattr(p, k, v)
    _clear_signoffs(p)
    session.commit()
    return p


def run_procedure(
    session: Session, org_id: str, e: AuditEngagement, p: AuditProcedure, author: str
) -> AuditWorkpaper:
    if not p.test_code:
        raise ConflictError("Cette procédure n'a pas de test automatique associé.")
    w = svc.add_test(session, org_id, e, p.test_code, eng.TestParams(), author)
    p.workpaper_ids = [*p.workpaper_ids, w.id]
    if p.status == "not_started":
        p.status = "in_progress"
    _clear_signoffs(p)
    session.commit()
    return w


def sign(session: Session, e: AuditEngagement, p: AuditProcedure, role: str, name: str) -> AuditProcedure:
    svc.ensure_open(e)
    name = name.strip()
    if not name:
        raise ConflictError("Nom obligatoire.")
    if role == "preparer":
        if p.status == "done" and not (p.conclusion or "").strip():
            raise ConflictError("Procédure terminée sans conclusion : visa refusé.")
        if p.status == "not_applicable" and not (p.na_reason or "").strip():
            raise ConflictError("Non applicable sans justification : visa refusé.")
        if p.status not in ("done", "not_applicable"):
            raise ConflictError("Seule une procédure terminée ou non applicable peut être visée.")
        p.prepared_by, p.prepared_at = name, _now()
        p.reviewed_by = p.reviewed_at = None
    elif role == "reviewer":
        if not p.prepared_by:
            raise ConflictError("Revue impossible avant le visa du préparateur.")
        if name.casefold() == p.prepared_by.casefold():
            raise ConflictError("Le réviseur doit être une autre personne que le préparateur.")
        p.reviewed_by, p.reviewed_at = name, _now()
    else:
        raise ConflictError("Rôle inconnu.")
    session.commit()
    return p


# ---------- échantillons audités ----------


def record_item(
    session: Session,
    e: AuditEngagement,
    w: AuditWorkpaper,
    ref: str,
    audited: Decimal,
    note: str,
    auditor: str,
) -> AuditSampleItem:
    svc.ensure_open(e)
    if w.kind != "sample":
        raise ConflictError("Feuille qui n'est pas un échantillon.")
    if audited < 0:
        raise ConflictError("Valeur auditée négative refusée.")
    refs = {str(i["source_row"]) for i in w.result.get("items", [])}
    if ref not in refs:
        raise ConflictError("Élément inconnu dans cet échantillon.")
    it = AuditSampleItem(
        workpaper_id=w.id, item_ref=ref, audited_value=audited, note=note.strip(), auditor=auditor.strip()
    )
    session.add(it)
    session.commit()
    return it


def sample_results(session: Session, w: AuditWorkpaper) -> dict[str, AuditSampleItem]:
    last: dict[str, AuditSampleItem] = {}
    for it in session.scalars(
        select(AuditSampleItem)
        .where(AuditSampleItem.workpaper_id == w.id)
        .order_by(AuditSampleItem.created_at, AuditSampleItem.id)
    ):
        last[it.item_ref] = it
    return last


def book_value(item: dict[str, Any]) -> Decimal:
    """Valeur comptable d'un élément d'échantillon. Les échantillons tirés avant l'ajout du champ « amount »
    n'ont que débit et crédit : la valeur est alors débit + crédit (même définition que la population)."""
    if item.get("amount") is not None:
        return Decimal(str(item["amount"]))
    return Decimal(str(item.get("debit") or 0)) + Decimal(str(item.get("credit") or 0))


def evaluate_sample(
    session: Session, e: AuditEngagement, w: AuditWorkpaper, confidence: Decimal
) -> dict[str, Any]:
    if w.kind != "sample":
        raise ConflictError("Feuille qui n'est pas un échantillon.")
    res = sample_results(session, w)
    items = [
        {
            "ref": str(i["source_row"]),
            "book": book_value(i),
            "audited": res[str(i["source_row"])].audited_value if str(i["source_row"]) in res else None,
        }
        for i in w.result.get("items", [])
    ]
    tolerable = svc.working_threshold(e)
    if w.result.get("method") == "mus":
        interval = Decimal(str(w.result["params"]["interval"]))
        return {"method": "mus", **mus.evaluate(items, interval, confidence, tolerable)}
    pending = [i["ref"] for i in items if i["audited"] is None]
    if pending:
        return {
            "method": "random",
            "status": "incomplete",
            "pending": pending,
            "reason": f"{len(pending)} élément(s) sans valeur auditée.",
        }
    pairs = [(str(i["ref"]), Decimal(str(i["book"])), Decimal(str(i["audited"]))) for i in items]
    mis = [
        {"ref": ref, "book": str(book), "audited": str(aud), "misstatement": str(book - aud)}
        for ref, book, aud in pairs
        if book != aud
    ]
    total = sum((book - aud for _, book, aud in pairs), ZERO)
    return {
        "method": "random",
        "status": "evaluated",
        "misstatements": mis,
        "net_misstatement": str(total),
        "reading": "Échantillon aléatoire non statistique : anomalies constatées sans extrapolation. "
        "L'extrapolation éventuelle relève du jugement de l'auditeur.",
    }


def mus_size(
    session: Session,
    org_id: str,
    e: AuditEngagement,
    confidence: Decimal,
    tolerable: Decimal | None,
    min_amount: Decimal,
) -> dict[str, Any]:
    lines, _ = svc.load_lines(session, org_id, e)
    pop = [ln for ln in lines if ln.amount > 0 and ln.amount >= min_amount]
    bv = sum((ln.amount for ln in pop), ZERO)
    tm = tolerable or svc.working_threshold(e)
    try:
        out = mus.sample_size(bv, tm, confidence)
    except ValueError as exc:
        raise ConflictError(str(exc)) from exc
    out["population_lines"] = len(pop)
    out["population_note"] = (
        "Population = lignes du journal (débit + crédit) de la mission : chaque ligne est "
        "une unité de sélection."
    )
    return out


# ---------- anomalies relevées ----------


def _equity_prefixes(e: AuditEngagement) -> list[str]:
    for c in cycles(e):
        if c.key == "equity":
            return c.prefixes
    return ["10", "11", "12", "13", "14", "15"]


def add_misstatement(
    session: Session, org_id: str, e: AuditEngagement, body: mst.MisstatementIn
) -> AuditMisstatement:
    svc.ensure_open(e)
    if body.workpaper_id is not None:
        svc.get_workpaper(session, e, body.workpaper_id)
    mapping = _mapping(session, org_id)
    plp = (mapping.revenue_prefixes + mapping.expense_prefixes) if mapping else ["6", "7"]
    lines = [ln.model_dump(mode="json") for ln in body.lines]
    fx = mst.effects(lines, plp, _equity_prefixes(e))
    m = AuditMisstatement(
        engagement_id=e.id,
        description=body.description.strip(),
        kind=body.kind,
        cycle=body.cycle,
        lines=lines,
        amount=fx["amount"],
        effect_result=fx["effect_result"],
        effect_equity=fx["effect_equity"],
        status="proposed",
        workpaper_id=body.workpaper_id,
        created_by=body.created_by.strip(),
    )
    session.add(m)
    session.commit()
    return m


def misstatements(session: Session, e: AuditEngagement) -> list[AuditMisstatement]:
    return list(
        session.scalars(
            select(AuditMisstatement)
            .where(AuditMisstatement.engagement_id == e.id)
            .order_by(AuditMisstatement.created_at)
        )
    )


def decide(session: Session, e: AuditEngagement, mid: str, status: str, by: str) -> AuditMisstatement:
    svc.ensure_open(e)
    m = session.get(AuditMisstatement, mid)
    if m is None or m.engagement_id != e.id:
        raise NotFoundError("Anomalie introuvable.")
    if status not in ("corrected", "uncorrected", "proposed"):
        raise ConflictError("Décision inconnue.")
    if not by.strip():
        raise ConflictError("Nom obligatoire.")
    m.status, m.decided_by, m.decided_at = status, by.strip(), _now()
    session.commit()
    return m


def misstatement_summary(session: Session, e: AuditEngagement) -> dict[str, Any]:
    rows = [
        {"status": m.status, "effect_result": m.effect_result, "effect_equity": m.effect_equity}
        for m in misstatements(session, e)
    ]
    return mst.summary(rows, e.materiality, e.trivial_threshold)


# ---------- points d'audit ----------


def findings(session: Session, e: AuditEngagement) -> list[AuditFinding]:
    return list(
        session.scalars(
            select(AuditFinding).where(AuditFinding.engagement_id == e.id).order_by(AuditFinding.created_at)
        )
    )


def get_finding(session: Session, e: AuditEngagement, fid: str) -> AuditFinding:
    f = session.get(AuditFinding, fid)
    if f is None or f.engagement_id != e.id:
        raise NotFoundError("Point d'audit introuvable.")
    return f


# ---------- synthèse et clôture ----------


def blockers(session: Session, e: AuditEngagement) -> list[str]:
    out: list[str] = []
    current = versions.current_version(session, e.organization_id)
    sheets = list(session.scalars(select(AuditWorkpaper).where(AuditWorkpaper.engagement_id == e.id)))
    if not sheets:
        out.append("Aucune feuille de travail")
    assessed = vd.assess_workpapers(session, e.organization_id, e)
    for w in sheets:
        a = assessed[w.id]
        if a["state"] == "superseded":
            continue  # remplacée par une feuille identique sur la version courante : non bloquante
        st = svc.workpaper_state(session, w, current)
        if st["conclusion"] not in svc.CONCLUDING:
            out.append(f"{w.title} : sans conclusion")
        elif st["stale"] and a["state"] == "impacted":
            out.append(
                f"{w.title} : calculée sur une version de données antérieure, données modifiées depuis "
                f"({'; '.join(a['reasons'])}) : à revoir ou à refaire"
            )
    for p in procedures(session, e):
        if p.status not in ("done", "not_applicable"):
            out.append(f"Procédure « {p.title} » : {PROC_STATUS[p.status].lower()}")
        elif not p.prepared_by or not p.reviewed_by:
            out.append(
                f"Procédure « {p.title} » : visa {'du préparateur' if not p.prepared_by else 'de revue'} "
                "manquant"
            )
    undecided = [m for m in misstatements(session, e) if m.status == "proposed"]
    if undecided:
        out.append(f"{len(undecided)} anomalie(s) sans décision de l'entité (corrigée / non corrigée)")
    return out


def dashboard(session: Session, e: AuditEngagement) -> dict[str, Any]:
    procs = procedures(session, e)
    current = versions.current_version(session, e.organization_id)
    sheets = list(session.scalars(select(AuditWorkpaper).where(AuditWorkpaper.engagement_id == e.id)))
    concluded = sum(
        1 for w in sheets if svc.workpaper_state(session, w, current)["conclusion"] in svc.CONCLUDING
    )
    fs = findings(session, e)
    return {
        "procedures": {k: sum(1 for p in procs if p.status == k) for k in PROC_STATUS}
        | {"total": len(procs), "reviewed": sum(1 for p in procs if p.reviewed_by)},
        "workpapers": {"total": len(sheets), "concluded": concluded},
        "misstatements": misstatement_summary(session, e),
        "findings": {k: sum(1 for f in fs if f.risk == k) for k in RISK} | {"total": len(fs)},
        "blockers": blockers(session, e) if e.status == "open" else [],
        "thresholds": {
            "overall": str(e.materiality),
            "performance": None if e.performance_materiality is None else str(e.performance_materiality),
            "trivial": None if e.trivial_threshold is None else str(e.trivial_threshold),
            "working": str(svc.working_threshold(e)),
        },
    }


def close(session: Session, e: AuditEngagement, closed_by: str, conclusion: str) -> AuditEngagement:
    svc.ensure_open(e)
    if not closed_by.strip() or not conclusion.strip():
        raise ConflictError("Le nom et la conclusion de l'auditeur sont obligatoires.")
    b = blockers(session, e)
    if b:
        raise ConflictError("Clôture impossible : " + " ; ".join(b) + ".")
    e.status, e.closed_by, e.closed_at, e.conclusion = "closed", closed_by.strip(), _now(), conclusion.strip()
    session.commit()
    return e
