"""Module 3 : analyse préliminaire, seuil de signification, registre et matrice des risques.

Principes (non négociables) :
- l'analyse préliminaire RÉUTILISE les moteurs déterministes existants (balance, journal, tests d'écritures,
  anomalies d'import) ; chaque signal porte ses chiffres exacts (Decimal) et ses sources ;
- un signal est un POINT D'ATTENTION à investiguer : ni une preuve, ni une fraude, ni un test d'audit concluant ;
- le risque lié au contrôle reste « Non évalué » tant que l'auditeur ne l'a pas évalué : il n'est jamais déduit
  d'une balance ;
- aucun pourcentage de probabilité : seulement des niveaux qualitatifs (Non évalué / Faible / Modéré / Élevé) ;
- la relation RA = RI × RC × RND est conceptuelle ; la grille de la cible de non-détection est explicite,
  configurable et une SUGGESTION : l'auditeur décide.
"""

import hashlib
import json
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit import engine as eng
from app.audit import planning as audit_pl
from app.audit import service as svc
from app.audit import work
from app.core.errors import ConflictError, NotFoundError, ValidationFailure
from app.persistence.models import AccountingAnomaly, AuditControl, AuditEngagement
from app.persistence.planning_models import PlanObjective, PlanRisk, PlanRiskGrid
from app.planning import cache
from app.planning import common as cm
from app.planning import library as lib
from app.planning import mapping as mp
from app.planning import scope as sc
from app.versioning import service as versions

ZERO = Decimal(0)
Q2 = Decimal("0.01")
RELATION_NOTE = (
    "RA = RI × RC × RND est une relation conceptuelle, pas un calcul de probabilités. Les niveaux sont qualitatifs ; "
    "aucun pourcentage de risque n'est produit. La cible de risque de non-détection ci-dessous est une suggestion "
    "issue d'une grille explicite et modifiable ; l'auditeur la fixe et la justifie."
)
# Grille de suggestion (configurable) : niveau de risque d'anomalies significatives (RAS) -> niveau ACCEPTABLE
# de risque de non-détection. Plus le RAS est élevé, plus le RND acceptable est bas (donc plus de travaux).
DETECTION_GRID = {"low": "high", "moderate": "moderate", "high": "low"}
RANK = {"low": 1, "moderate": 2, "high": 3}
PRELIM_TESTS = [
    "duplicate_lines",
    "unbalanced_entries",
    "round_amounts",
    "period_end",
    "near_threshold",
    "weekend_entries",
    "post_closing_reversals",
    "sequence_gaps",
]  # « above_materiality » est une sélection d'éléments, pas un détecteur d'anomalie : écarté des signaux
NON_DISCRIMINATING_RATE = Decimal(
    "0.30"
)  # un test qui retient plus de 30 % de la population ne discrimine pas
MAX_SIGNALS = 200
# Niveaux de lecture d'un résultat (du plus neutre au plus engageant). Un résultat n'est JAMAIS un risque validé :
# il devient au mieux un « risque à évaluer » proposé, que le professionnel accepte, modifie ou rejette.
SIGNAL_LEVELS = {
    "descriptive": "Information descriptive",
    "analytical": "Résultat analytique",
    "unusual": "Signal inhabituel",
    "potential_anomaly": "Anomalie potentielle",
}
_LEVEL_OF_KIND = {
    "account_variation": "analytical",
    "concentration": "analytical",
    "unusual_balance": "unusual",
    "opening_gap": "unusual",
    "journal_test": "potential_anomaly",
    "balance_journal_gap": "potential_anomaly",
    "balance_unbalanced": "potential_anomaly",
    "open_anomalies": "potential_anomaly",
    "unmapped_accounts": "unusual",
}
CLOSING_KEYWORDS = (
    "dotation", "amortissement", "provision", "variation de stock", "inventaire", "régularisation", "regularisation",
    "charges à payer", "produits constatés", "intérêts", "interets", "écart de conversion", "cca", "fnp",
)  # libellés usuels d'écritures de clôture (heuristique documentée : un libellé n'est pas une justification)
RECURRENCE_MIN_MONTHS = 6  # un même compte et un même montant sur au moins 6 mois distincts = régularité, pas anomalie

# Critères de déclenchement, niveau retenu et limites, par test (affichés avec chaque signal)
JOURNAL_CRITERIA: dict[str, dict[str, str]] = {
    "duplicate_lines": {"level": "potential_anomaly", "criteria": "Même pièce/date/compte/montant saisi plusieurs fois.",
                        "limits": "Des opérations légitimes identiques existent (abonnements) : vérifier les pièces."},
    "sequence_gaps": {"level": "potential_anomaly", "criteria": "Numéro manquant dans une série de pièces séquentielle.",
                      "limits": "Suppose une numérotation continue ; une série partielle ou multi-sites donne des faux positifs."},
    "unbalanced_entries": {"level": "potential_anomaly", "criteria": "Pièce dont Σ débit ≠ Σ crédit.", "limits": "Dépend de l'extraction du journal."},
    "post_closing_reversals": {"level": "potential_anomaly", "criteria": "Pièce de fin d'exercice contre-passée juste après la clôture.",
                               "limits": "Une extourne de régularisation est normale ; seule la séparation des exercices est en jeu."},
    "period_end": {"level": "unusual", "criteria": "Écriture ≥ seuil de travail datée dans les derniers jours de l'exercice.",
                   "limits": "Les écritures de clôture usuelles (dotations, inventaire) sont attendues : le libellé ne les justifie pas."},
    "round_amounts": {"level": "unusual", "criteria": "Montant rond ≥ seuil de travail.",
                      "limits": "Loyers, abonnements et échéanciers sont ronds par nature (régularité mensuelle distinguée)."},
    "near_threshold": {"level": "unusual", "criteria": "Montant juste sous un seuil d'approbation ou de signification.",
                       "limits": "Dépend du seuil retenu ; un montant isolé n'est pas un fractionnement."},
    "weekend_entries": {"level": "unusual", "criteria": "Écriture datée un samedi ou dimanche, montant ≥ seuil de travail.",
                        "limits": "Certaines activités travaillent le week-end ; le seuil exclut les montants inférieurs (voir observation distincte)."},
}


def _recurring_count(code: str, exceptions: list[dict[str, Any]]) -> int:
    """Nombre d'exceptions de montants ronds expliquées par une régularité (même compte, même montant, ≥ 6 mois) :
    écartées du taux de discrimination pour ne pas masquer les exceptions isolées derrière des loyers mensuels."""
    if code != "round_amounts":
        return 0
    groups: dict[tuple[str, str], list[str]] = {}
    for x in exceptions:
        groups.setdefault((x["account_code"], x["amount"]), []).append(x["entry_date"][:7])
    return sum(len(v) for v in groups.values() if len(set(v)) >= RECURRENCE_MIN_MONTHS)


def classify_journal_test(code: str, exceptions: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    """Niveau de lecture (observation / signal inhabituel / anomalie potentielle) et données justificatives d'un test."""
    meta = JOURNAL_CRITERIA.get(code, {"level": "unusual", "criteria": "", "limits": ""})
    level = meta["level"]
    extra: dict[str, Any] = {}
    if code == "period_end" and exceptions:
        usual = [x for x in exceptions if any(k in (x.get("description") or "").lower() for k in CLOSING_KEYWORDS)]
        extra["closing_like"] = len(usual)
        if len(usual) == len(exceptions):
            level = "descriptive"  # uniquement des libellés usuels de clôture : observation, à rapprocher des justificatifs
    if code == "round_amounts" and exceptions:
        groups: dict[tuple[str, str], set[str]] = {}
        for x in exceptions:
            groups.setdefault((x["account_code"], x["amount"]), set()).add(x["entry_date"][:7])
        recurring = {k for k, months in groups.items() if len(months) >= RECURRENCE_MIN_MONTHS}
        rest = [x for x in exceptions if (x["account_code"], x["amount"]) not in recurring]
        extra["recurring_groups"] = [{"account": k[0], "amount": k[1], "months": len(groups[k])} for k in sorted(recurring)]
        extra["non_recurring"] = len(rest)
        if not rest:
            level = "descriptive"
    return level, extra


SIGNAL_NOTE = (
    "Un signal est un point d'attention à investiguer : ce n'est ni une preuve, ni une fraude, "
    "ni le résultat d'un test d'audit concluant."
)


def _sid(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def _pct(delta: Decimal, base: Decimal) -> Decimal | None:
    return None if base == 0 else (delta / abs(base) * 100).quantize(Q2, ROUND_HALF_UP)


def _exception_amount(r: Any) -> str | None:
    """Montant cumulé des lignes en exception ; None si la liste est tronquée (montant non fiable)."""
    if r.truncated:
        return None
    try:
        return str(
            sum(
                (Decimal(str(x.get("debit", 0))) + Decimal(str(x.get("credit", 0))) for x in r.exceptions),
                Decimal(0),
            )
        )
    except (ArithmeticError, TypeError):
        return None


def risk_triggers(cycle_key: str | None, evidence: list[dict[str, Any]]) -> set[str]:
    """Déclencheurs d'un risque, pour retrouver les travaux de réponse (voir library.RISK_TASKS)."""
    out: set[str] = set()
    for ev in evidence:
        k = ev.get("kind")
        if k == "journal_test":
            out.add(f"journal:{ev['facts'].get('test')}")
        elif k == "account_variation" and cycle_key:
            out.add(f"variation:{cycle_key}")
            out.add("variation:*")
        elif k == "unusual_balance":
            out.add("unusual_balance")
            if cycle_key:
                out.add(f"unusual_balance:{cycle_key}")
        elif k in {"opening_gap", "open_anomalies", "balance_journal_gap", "balance_unbalanced"}:
            out.add(k)
    return out


def _nature(v: Decimal) -> str:
    return "créditeur" if v < 0 else "débiteur"


def _account_variation(
    n: Decimal, n1: Decimal, threshold: Decimal, thr_pct: Decimal
) -> dict[str, Any] | None:
    """Variation d'un compte lue dans le SENS NATUREL du solde (un produit en hausse est une hausse, malgré le
    signe crédit). Retourne None si elle n'atteint pas les seuils. Aucun pourcentage si la base est nulle ou si le
    sens du solde change (l'écart brut est alors donné sans pourcentage)."""
    raw = n - n1
    if abs(raw) < threshold:
        return None
    same_sign = n != 0 and n1 != 0 and (n > 0) == (n1 > 0)
    if same_sign:
        d_abs = abs(n) - abs(n1)
        pc = _pct(d_abs, abs(n1))
        if pc is None or abs(pc) < thr_pct:
            return None
        way = "hausse" if d_abs > 0 else "baisse"
        return {
            "delta": str(d_abs),
            "delta_raw": str(raw),
            "delta_pct": str(pc),
            "nature": _nature(n),
            "reading": f"{way} du solde {_nature(n)} de {cm.fmt_amount(abs(d_abs))} ({cm.fmt_pct(abs(pc))} %)",
        }
    if n1 == 0:
        return {
            "delta": str(abs(n)),
            "delta_raw": str(raw),
            "delta_pct": None,
            "nature": _nature(n),
            "reading": f"nouveau solde {_nature(n)} de {cm.fmt_amount(abs(n))} (absent en N-1)",
        }
    if n == 0:
        return {
            "delta": str(-abs(n1)),
            "delta_raw": str(raw),
            "delta_pct": None,
            "nature": _nature(n1),
            "reading": f"solde {_nature(n1)} de {cm.fmt_amount(abs(n1))} soldé en N",
        }
    return {
        "delta": str(raw),
        "delta_raw": str(raw),
        "delta_pct": None,
        "nature": _nature(n),
        "reading": f"changement de sens du solde ({_nature(n1)} en N-1, {_nature(n)} en N) : écart de {cm.fmt_amount(abs(raw))}",
    }


# Sens habituel du solde par préfixe (le plus long l'emporte) : D = débiteur, C = créditeur. Choix de travail, non
# normatif ; un solde de sens inhabituel est un point à examiner (découvert, avance, erreur de classement…).
_SIGN = [
    ("28", "C"),
    ("29", "C"),
    ("39", "C"),
    ("10", "C"),
    ("11", "C"),
    ("16", "C"),
    ("401", "C"),
    ("421", "C"),
    ("431", "C"),
    ("7", "C"),
    ("24", "D"),
    ("31", "D"),
    ("411", "D"),
    ("52", "D"),
    ("57", "D"),
    ("6", "D"),
    ("603", "X"),
    ("609", "X"),
]  # variations de stocks et rabais : l'un ou l'autre sens est normal


def _unusual_sign(account: str, closing: Decimal, threshold: Decimal) -> str | None:
    best: tuple[int, str] | None = None
    for p, s in _SIGN:
        if account.startswith(p) and (best is None or len(p) > best[0]):
            best = (len(p), s)
    if best is None or best[1] == "X" or abs(closing) < threshold:
        return None
    if (best[1] == "D" and closing < 0) or (best[1] == "C" and closing > 0):
        return f"solde {_nature(closing)} de {cm.fmt_amount(abs(closing))}, sens inhabituel pour ce type de compte"
    return None


# ---------- analyse financière préliminaire ----------


def run_preliminary(
    session: Session, e: AuditEngagement, author: str, variation_pct: Decimal | None = None
) -> dict[str, Any]:
    """Calcule et MÉMORISE l'analyse préliminaire (rattachée à la version des données utilisée)."""
    cm.ensure_editable(session, e)
    h = cm.header(session, e)
    res = compute_preliminary(session, e, variation_pct)
    ver = res["data_version_id"]
    h.analysis_data_version_id = ver
    st = dict(h.settings or {})
    if st.get("prelim"):  # mémorise l'analyse précédente pour la comparaison avant / après
        st["prelim_previous"] = st["prelim"]
    if variation_pct is not None and str(variation_pct) != str(st.get("variation_threshold_pct", "20")):
        cm.record(
            session,
            e,
            "settings",
            "variation_threshold_pct",
            "update",
            {"variation_threshold_pct": st.get("variation_threshold_pct", "20")},
            {"variation_threshold_pct": str(variation_pct)},
            author,
            justification="Seuil de variation modifié",
        )
        st["variation_threshold_pct"] = str(variation_pct)  # le choix du seuil est conservé et tracé
    st["prelim"] = {
        "data_version_id": ver,
        "ran_at": cm.now().isoformat(),
        "result": res,
        "mapping_sig": mp.signature(session, e),
    }
    h.settings = st
    cm.touch_status(h)
    cm.record(
        session,
        e,
        "analysis",
        None,
        "run",
        None,
        {"signals": len(res["signals"]), "data_version_id": ver},
        author,
        origin="rule",
    )
    session.commit()
    return res


def stored_preliminary(session: Session, e: AuditEngagement) -> dict[str, Any] | None:
    h = cm.header(session, e)
    p = (h.settings or {}).get("prelim")
    if not p:
        return None
    cur = cm.current_version_id(session, e)
    work_now = svc.working_threshold(e)
    work_then = Decimal(str((p["result"].get("thresholds") or {}).get("working", work_now)))
    reasons = []
    if p["data_version_id"] != cur:
        reasons.append("données comptables modifiées depuis l'analyse")
    if work_then != work_now:
        reasons.append(f"seuil de travail modifié ({work_then} → {work_now})")
    if p.get("mapping_sig") and p["mapping_sig"] != mp.signature(session, e):
        reasons.append("rattachement des comptes aux cycles modifié depuis l'analyse")
    return {
        **p["result"],
        "ran_at": p["ran_at"],
        "stale": bool(reasons),
        "stale_reasons": reasons,
        "current_data_version_id": cur,
    }


def compute_preliminary(
    session: Session, e: AuditEngagement, variation_pct: Decimal | None = None
) -> dict[str, Any]:
    """Analyse préliminaire, avec cache rattaché à la version des données et à TOUS les paramètres qui influencent le
    résultat (réglages, seuils, périmètre des cycles, statuts d'anomalies) : jamais servie périmée."""
    h = cm.header(session, e)
    ids = versions.batch_ids_for(session, e.organization_id, cm.current_version_id(session, e) or "")
    ano = (
        sorted(
            session.execute(
                select(AccountingAnomaly.status, func.count())
                .where(
                    AccountingAnomaly.organization_id == e.organization_id,
                    AccountingAnomaly.batch_id.in_(ids),
                )
                .group_by(AccountingAnomaly.status)
            ).all()
        )
        if ids
        else []
    )
    settings = {k: v for k, v in cm.settings(h).items() if k not in {"prelim", "prelim_previous", "dismissed_signals"}}
    key = (
        "prelim",
        *cache.data_key(session, e),
        str(variation_pct),
        json.dumps(settings, sort_keys=True, default=str),
        json.dumps(e.planning or {}, sort_keys=True, default=str),
        str(svc.working_threshold(e)),
        tuple((c.key, c.status, tuple(c.prefixes)) for c in sc.cycles(session, e)),
        mp.signature(session, e),
        tuple((a[0], a[1]) for a in ano),
    )
    return cache.cached(key, lambda: _compute_preliminary(session, e, variation_pct))  # type: ignore[no-any-return]


def _compute_preliminary(
    session: Session, e: AuditEngagement, variation_pct: Decimal | None = None
) -> dict[str, Any]:
    h = cm.header(session, e)
    pct_thr = (
        variation_pct
        if variation_pct is not None
        else Decimal(str(cm.settings(h)["variation_threshold_pct"]))
    )
    org = e.organization_id
    ver_id = cm.current_version_id(session, e)
    signals: list[dict[str, Any]] = []
    unavailable: list[dict[str, str]] = []
    facts: dict[str, Any] = {}
    mapping = sc.account_mapping(session, e)
    threshold = svc.working_threshold(e)
    labels = {c.key: c.label for c in sc.cycles(session, e)}
    fx = sc.foreign_currency(session, e)
    if fx["excluded"]:
        unavailable.append(
            {
                "analysis": "devises",
                "reason": f"Lignes dans une autre devise que {e.currency} exclues (écritures : {fx['entries'] or 0} ; "
                f"soldes : {fx['balances'] or 0} ; montants par devise : {fx['amounts']}). Analyses non couvertes : "
                f"{' ; '.join(fx['affected'])}. {fx['note']}",
            }
        )

    def sig(
        kind: str,
        cycle: str | None,
        title: str,
        f: dict[str, Any],
        sources: list[dict[str, str]],
        account: str | None = None,
        level: str | None = None,
    ) -> None:
        if len(signals) < MAX_SIGNALS:
            lv = level or _LEVEL_OF_KIND.get(kind, "analytical")
            signals.append(
                {
                    "id": _sid(kind, cycle or "", account or ""),
                    "kind": kind,
                    "level": lv,
                    "level_label": SIGNAL_LEVELS[lv],
                    "cycle_key": cycle,
                    "cycle_label": labels.get(cycle or ""),
                    "title": title,
                    "facts": f,
                    "sources": sources,
                    "is_signal": True,
                }
            )

    if mapping["status"] != "completed":
        unavailable.append({"analysis": "balance_et_variations", "reason": mapping["reason"]})
    else:
        basis = mapping["basis"]
        has_n1 = mapping["period_n1"] is not None and any(
            a["closing_n1"] is not None for c in mapping["cycles"] for a in c["accounts"]
        )
        if not has_n1:
            unavailable.append(
                {
                    "analysis": "variations_n_n1",
                    "reason": "Balance N-1 absente : la comparaison N/N-1 n'est pas réalisée (aucune variation inventée).",
                }
            )
        else:
            by_cycle_pct = cm.settings(h).get("variation_threshold_by_cycle") or {}
            for c in mapping["cycles"]:
                thr_pct = pct_thr
                if variation_pct is None and c["key"] in by_cycle_pct:
                    thr_pct = Decimal(str(by_cycle_pct[c["key"]]))  # seuil contextualisé par cycle
                for a in c["accounts"]:
                    if a["closing_n1"] is None:
                        continue
                    v = _account_variation(
                        Decimal(a["closing_n"]), Decimal(a["closing_n1"]), threshold, thr_pct
                    )
                    if v is None:
                        continue
                    sig(
                        "account_variation",
                        c["key"],
                        f"Compte {a['account']} : {v['reading']}",
                        {
                            "account": a["account"],
                            "closing_n": a["closing_n"],
                            "closing_n1": a["closing_n1"],
                            **{k: x for k, x in v.items() if k != "reading"},
                            "reading": v["reading"],
                            "variation_threshold_pct": str(thr_pct),
                            "working_threshold": str(threshold),
                        },
                        [{"type": "balance_account", "ref": a["account"]}],
                        a["account"],
                    )
        for c in mapping["cycles"]:  # soldes de sens inhabituel (indépendant de N-1)
            for a in c["accounts"]:
                u = _unusual_sign(a["account"], Decimal(a["closing_n"]), threshold)
                if u:
                    sig(
                        "unusual_balance",
                        c["key"],
                        f"Compte {a['account']} : {u}",
                        {"account": a["account"], "closing_n": a["closing_n"], "reading": u},
                        [{"type": "balance_account", "ref": a["account"]}],
                        a["account"],
                    )
        if mapping["unmapped"]:
            sig(
                "unmapped_accounts",
                None,
                f"{len(mapping['unmapped'])} compte(s) non rattaché(s) à un cycle",
                {"accounts": [u["account"] for u in mapping["unmapped"][:20]]},
                [{"type": "mapping", "ref": basis}],
            )
        sales = next((c for c in mapping["cycles"] if c["key"] == "sales"), None)
        if sales:
            rev = [a for a in sales["accounts"] if a["account"].startswith("7")]
            tot = sum((abs(Decimal(a["closing_n"])) for a in rev), ZERO)
            if len(rev) >= 2 and tot > 0:
                top = max(rev, key=lambda a: abs(Decimal(a["closing_n"])))
                share = (abs(Decimal(top["closing_n"])) / tot * 100).quantize(Q2, ROUND_HALF_UP)
                facts["revenue_top_account_share_pct"] = str(share)
                if share >= 70:
                    sig(
                        "concentration",
                        "sales",
                        f"Concentration des produits sur le compte {top['account']} ({share} %)",
                        {"account": top["account"], "share_pct": str(share), "revenue_accounts": len(rev)},
                        [{"type": "balance_account", "ref": top["account"]}],
                        top["account"],
                    )
    # contrôles de la balance et rapprochement avec le journal (moteur des feuilles maîtresses)
    lead = work.lead_schedule(session, org, e)
    if lead.get("status") == "completed":
        chk = lead["checks"]
        facts["balance_n_balanced"] = chk["balance_n_balanced"]
        if not chk["balance_n_balanced"]:
            sig(
                "balance_unbalanced",
                None,
                "Balance N déséquilibrée",
                {"sum": chk["balance_n_sum"]},
                [{"type": "lead_schedule", "ref": lead["period_n"]}],
            )
        if chk.get("recon_gaps"):
            sig(
                "balance_journal_gap",
                None,
                f"{chk['recon_gaps']} écart(s) entre balance et journal",
                {"gaps": chk["recon_gaps"]},
                [{"type": "lead_schedule", "ref": lead["period_n"]}],
            )
        if chk.get("opening_gaps"):
            sig(
                "opening_gap",
                None,
                f"{chk['opening_gaps']} compte(s) dont l'ouverture N diffère de la clôture N-1",
                {"gaps": chk["opening_gaps"]},
                [{"type": "lead_schedule", "ref": lead["period_n"]}],
            )
        if chk.get("journal_available") is False:
            unavailable.append(
                {
                    "analysis": "rapprochement_balance_journal",
                    "reason": "Aucun journal dans la période de la mission.",
                }
            )
    else:
        unavailable.append({"analysis": "feuilles_maitresses", "reason": str(lead.get("reason"))})
    # tests d'écritures (moteur existant, non persistés ici)
    tests_run: dict[str, Any] = {}
    try:
        lines, _ = svc.load_lines(session, org, e, 90)
        in_period = [x for x in lines if x.entry_date <= e.date_to]
        for code in PRELIM_TESTS:
            window = lines if code in eng.EXTENDED_WINDOW else in_period
            params = eng.TestParams(period_end=e.date_to)
            r = eng.run_test(code, window, threshold, params)
            tests_run[code] = {
                "status": r.status,
                "exceptions": r.exceptions_count,
                "population": r.population,
            }
            if r.status != "completed":
                unavailable.append({"analysis": f"test_{code}", "reason": r.reason or "non applicable"})
            elif (
                r.exceptions_count > 0
                and r.population
                and (
                    Decimal(r.exceptions_count - _recurring_count(code, r.exceptions)) / Decimal(r.population)
                    > NON_DISCRIMINATING_RATE
                )
            ):
                facts.setdefault("non_discriminating_tests", []).append(
                    {
                        "test": code,
                        "label": r.label,
                        "exceptions": r.exceptions_count,
                        "population": r.population,
                    }
                )
            elif r.exceptions_count > 0:
                lvl, extra = classify_journal_test(code, r.exceptions)
                meta_c = JOURNAL_CRITERIA.get(code, {})
                sig(
                    "journal_test",
                    None,
                    f"{r.label} : {r.exceptions_count} exception(s)",
                    {
                        **extra,
                        "criteria": meta_c.get("criteria", ""),
                        "evidence": [
                            {k: x.get(k) for k in ("entry_id", "entry_date", "account_code", "amount", "description")}
                            for x in r.exceptions[:5]
                        ],
                        "test": code,
                        "label": r.label,
                        "exceptions": r.exceptions_count,
                        "population": r.population,
                        "exception_rate_pct": str(
                            (Decimal(r.exceptions_count) * 100 / Decimal(max(r.population, 1))).quantize(Q2)
                        ),
                        "population_amount": r.population_amount,
                        "exception_amount": _exception_amount(r),
                        "limits": "Un test de dépistage retient des éléments à examiner : une exception n'est pas "
                        "une irrégularité, et l'absence d'exception ne prouve rien. " + meta_c.get("limits", ""),
                        "threshold": str(threshold),
                    },
                    [{"type": "journal_test", "ref": code}],
                    code,
                    level=lvl,
                )
                if code == "weekend_entries":  # pertinence qualitative sous le seuil : UNE observation agrégée, pas une liste
                    low = e.trivial_threshold or (threshold * Decimal("0.05"))
                    sub_thr = [x for x in eng.run_test(code, window, low, params).exceptions if Decimal(x["amount"]) < threshold]
                    if sub_thr:
                        sig(
                            "journal_test",
                            None,
                            f"Écritures de week-end sous le seuil de travail : {len(sub_thr)} (observation)",
                            {
                                "test": "weekend_entries_low",
                                "label": "Écritures de week-end sous le seuil de travail",
                                "exceptions": len(sub_thr),
                                "population": r.population,
                                "exception_amount": str(sum((Decimal(x["amount"]) for x in sub_thr), ZERO)),
                                "criteria": f"Écriture de week-end dont le montant est ≥ {low} (seuil d'anomalies insignifiantes) et < {threshold} (seuil de travail).",
                                "evidence": [{k: x.get(k) for k in ("entry_id", "entry_date", "account_code", "amount", "description")} for x in sub_thr[:5]],
                                "limits": "Pertinence qualitative sous le seuil de travail : une seule observation agrégée, jamais une liste d'alertes ; "
                                "le caractère significatif reste à apprécier.",
                            },
                            [{"type": "journal_test", "ref": code}],
                            "weekend_entries_low",
                            level="descriptive",
                        )
    except ConflictError as exc:
        unavailable.append({"analysis": "tests_ecritures", "reason": exc.message})
    # anomalies d'import ouvertes
    ids = versions.batch_ids_for(session, org, ver_id) if ver_id else set()
    anos = (
        list(
            session.scalars(
                select(AccountingAnomaly).where(
                    AccountingAnomaly.organization_id == org,
                    AccountingAnomaly.batch_id.in_(ids),
                    AccountingAnomaly.status == "open",
                )
            )
        )
        if ids
        else []
    )
    facts["open_anomalies"] = {s: sum(1 for a in anos if a.severity == s) for s in ("high", "medium", "low")}
    if facts["open_anomalies"]["high"]:
        sig(
            "open_anomalies",
            None,
            f"{facts['open_anomalies']['high']} anomalie(s) de gravité élevée ouverte(s)",
            facts["open_anomalies"],
            [{"type": "anomalies", "ref": "détection FinPilot"}],
        )
    # ratios simples (valeurs du moteur de repères)
    bm = work.benchmarks(session, org, e)
    rev = bm["revenue"]["value"]
    exp = bm["expenses"]["value"]
    if rev and exp:
        r_d, e_d = Decimal(rev), Decimal(exp)
        facts["ratios"] = {
            "revenue": rev,
            "expenses": exp,
            "result": str(r_d - e_d),
            "expenses_to_revenue_pct": str((e_d / r_d * 100).quantize(Q2, ROUND_HALF_UP)),
            "source": bm["revenue"].get("source"),
        }
    else:
        unavailable.append({"analysis": "ratios", "reason": "Produits ou charges indisponibles."})
    return {
        "status": "completed" if signals or facts else "insufficient",
        "data_version_id": ver_id,
        "signals": signals,
        "unavailable": unavailable,
        "facts": facts,
        "tests": tests_run,
        "thresholds": {"working": str(threshold), "variation_pct": str(pct_thr)},
        "note": SIGNAL_NOTE,
    }


# ---------- règles de proposition de risques (déterministes) ----------

CYCLE_VARIATION_RULES: dict[str, tuple[str, list[str], str, str]] = {
    "sales": (
        "Comptabilisation inappropriée de ventes (réalité, séparation des exercices)",
        ["occurrence", "cutoff"],
        "complexity",
        "revue des opérations de vente significatives et contrôles de séparation des exercices",
    ),
    "purchases": (
        "Dettes fournisseurs ou charges non exhaustives ou mal rattachées",
        ["completeness", "cutoff"],
        "volume",
        "recherche de dettes non enregistrées",
    ),
    "treasury": (
        "Soldes de trésorerie non justifiés",
        ["existence", "accuracy"],
        "materiality",
        "rapprochements bancaires et confirmations",
    ),
    "inventory": (
        "Existence ou valorisation des stocks",
        ["existence", "valuation"],
        "estimate",
        "assistance à l'inventaire et contrôle de la valorisation",
    ),
    "fixed_assets": (
        "Acquisitions, cessions ou amortissements mal comptabilisés",
        ["existence", "valuation"],
        "estimate",
        "examen des mouvements d'immobilisations",
    ),
    "payroll": (
        "Charges de personnel inexactes ou incomplètes",
        ["accuracy", "completeness"],
        "volume",
        "rapprochement de la paie avec la comptabilité",
    ),
    "equity": (
        "Variation des capitaux propres non justifiée par les décisions des associés",
        ["existence", "presentation"],
        "other",
        "rapprochement avec les statuts, procès-verbaux et décisions d'affectation",
    ),
    "debt": (
        "Emprunts : existence, exhaustivité et classement court / long terme",
        ["existence", "completeness", "classification"],
        "other",
        "confirmation des prêteurs et recalcul des intérêts",
    ),
    "taxes": (
        "Dettes et charges fiscales inexactes ou incomplètes",
        ["completeness", "accuracy"],
        "other",
        "rapprochement avec les déclarations fiscales déposées",
    ),
    "other_third": (
        "Comptes d'attente et autres tiers non justifiés",
        ["existence", "valuation"],
        "other",
        "analyse et justification des soldes des comptes d'attente",
    ),
    "other_pl": (
        "Charges ou produits exceptionnels non justifiés",
        ["occurrence", "classification"],
        "unusual_change",
        "examen de la nature et des justificatifs des opérations non courantes",
    ),
}
GENERIC_VARIATION = (
    "Variation significative à expliquer",
    ["accuracy"],
    "unusual_change",
    "analyse de la variation et revue des opérations significatives",
)


def propose_risks(session: Session, e: AuditEngagement, prelim: dict[str, Any]) -> list[dict[str, Any]]:
    """Transforme les signaux en PROPOSITIONS de risques (jamais enregistrées ici).

    Consolidation : les variations de comptes d'un même cycle donnent UN risque (liste des comptes en preuve) ; les
    signaux convergents du journal (fin de période, contre-passations) sont rattachés au risque du cycle des ventes
    ou des achats. Chaque proposition porte le fait observé (chiffres du moteur), le signal, l'hypothèse à
    investiguer (non démontrée) et les informations manquantes ; le risque lié au contrôle n'est jamais évalué ;
    aucune conclusion de fraude."""
    have = {
        r.signal_key
        for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id))
        if r.signal_key
    } | set((cm.header(session, e).settings or {}).get("dismissed_signals", []))  # écartés par l'auditeur
    sigs = [x for x in prelim["signals"] if x.get("level") != "descriptive"]  # une observation descriptive ne devient pas un risque proposé
    out: list[dict[str, Any]] = []
    hyp = "À investiguer : la cause n'est pas connue et aucune conclusion n'est tirée (hypothèse non démontrée)."
    ic = "Évaluation du contrôle interne (non évalué à ce stade)"

    def add(
        key: str,
        cyc: str | None,
        title: str,
        assertions: list[str],
        category: str,
        factors: list[str],
        fact: str,
        evidence: list[dict[str, Any]],
        resp: str,
        missing: list[str],
    ) -> None:
        if key in have:
            return
        out.append(
            {
                "signal_key": key,
                "cycle_key": cyc,
                "title": title,
                "category": category,
                "assertions": assertions,
                "factors": factors,
                "fact": fact,
                "signal": evidence[0]["title"],
                "hypothesis": hyp,
                "missing_info": missing + [ic],
                "response": f"Réponse envisagée : {resp}.",
                "evidence": evidence,
                "inherent_level": "not_assessed",
                "control_level": "not_assessed",
            }
        )

    absorbed: set[str] = set()
    journal = {s["facts"]["test"]: s for s in sigs if s["kind"] == "journal_test"}
    by_cycle: dict[str, list[dict[str, Any]]] = {}
    for s in sigs:
        if s["kind"] in {"account_variation", "unusual_balance"} and s["cycle_key"]:
            by_cycle.setdefault(s["cycle_key"], []).append(s)
    for cyc, group in by_cycle.items():
        title, assertions, category, resp = CYCLE_VARIATION_RULES.get(cyc, GENERIC_VARIATION)
        var = [s for s in group if s["kind"] == "account_variation"]
        sign = [s for s in group if s["kind"] == "unusual_balance"]
        if var:
            top = sorted(var, key=lambda s: -abs(Decimal(s["facts"]["delta"])))[:4]
            fact = (
                "Variations de comptes (sens naturel du solde) : "
                + " ; ".join(f"{s['facts']['account']} {s['facts']['reading']}" for s in top)
                + "."
            )
            if len(var) > len(top):
                fact += f" (+{len(var) - len(top)} autre(s) compte(s))."
            evidence = list(var)
            conv = [journal[t] for t in ("period_end", "post_closing_reversals") if t in journal]
            if cyc in {"sales", "purchases"} and conv:
                evidence += conv
                absorbed.update(c["id"] for c in conv)
                fact += " Signaux convergents du journal : " + " ; ".join(c["title"] for c in conv) + "."
            add(
                f"var:{cyc}",
                cyc,
                title,
                assertions,
                category,
                ["Changement inhabituel", "Importance financière"],
                fact,
                evidence,
                resp,
                [
                    "Évolution de l'activité sur l'exercice",
                    "Contrats ou opérations majeurs",
                    "Politique de comptabilisation applicable",
                ],
            )
        if sign:
            fact = (
                "Soldes de sens inhabituel : "
                + " ; ".join(f"{s['facts']['account']} {s['facts']['reading']}" for s in sign)
                + "."
            )
            add(
                f"sign:{cyc}",
                cyc,
                "Solde de sens inhabituel à examiner (classification, découvert, erreur)",
                ["classification", "presentation", "existence"],
                "other",
                ["Changement inhabituel"],
                fact,
                list(sign),
                "analyse du solde et, pour la trésorerie, rapprochement et confirmation bancaires"
                if cyc == "treasury"
                else "analyse du solde et de sa classification",
                ["Nature du solde de sens inhabituel"],
            )
    for s in sigs:
        k, f = s["kind"], s["facts"]
        if k == "journal_test":
            if s["id"] in absorbed:
                continue  # déjà portée comme signal convergent d'un risque de cycle
            add(
                s["id"],
                None,
                f"Écritures à examiner : {f.get('label', f['test'])}",
                ["occurrence", "accuracy"],
                "unusual_change",
                ["Susceptibilité à la fraude"],
                f"{f['exceptions']} exception(s) sur {f['population']} lignes pour le test « {f.get('label', f['test'])} ».",
                [s],
                "revue des écritures concernées et de leurs justificatifs",
                ["Explication des écritures concernées par la direction"],
            )
        elif k == "balance_journal_gap":
            add(
                s["id"],
                None,
                "Écarts entre balance et journal",
                ["accuracy", "completeness"],
                "complexity",
                [],
                f"{f['gaps']} compte(s) dont le mouvement de la balance diffère du journal.",
                [s],
                "rapprochement balance / journal et identification de la source des écarts",
                ["Périmètre exact du journal fourni"],
            )
        elif k == "opening_gap":
            add(
                s["id"],
                None,
                "Écarts d'ouverture entre N-1 et N",
                ["accuracy", "presentation"],
                "other",
                [],
                f"{f['gaps']} compte(s) dont le solde d'ouverture N diffère du solde de clôture N-1 "
                "(à rapprocher notamment de l'affectation du résultat).",
                [s],
                "rapprochement des soldes d'ouverture avec la balance N-1 définitive",
                ["Décision d'affectation du résultat", "Balance N-1 définitive"],
            )
        elif k == "balance_unbalanced":
            add(
                s["id"],
                None,
                "Balance déséquilibrée",
                ["accuracy", "completeness"],
                "complexity",
                [],
                f"Somme des soldes de la balance N : {f['sum']}.",
                [s],
                "vérifier l'intégrité de l'export de la balance",
                ["Export complet de la balance"],
            )
        elif k == "open_anomalies":
            add(
                s["id"],
                None,
                "Anomalies de données ouvertes",
                ["accuracy"],
                "complexity",
                [],
                f"{f['high']} anomalie(s) de gravité élevée ouverte(s) dans les données importées.",
                [s],
                "traiter les anomalies de données avant de s'appuyer sur les analyses",
                [],
            )
        elif k == "unmapped_accounts":
            add(
                s["id"],
                None,
                "Comptes non rattachés à un cycle",
                ["classification", "completeness"],
                "other",
                [],
                f"Comptes non rattachés : {', '.join(f['accounts'][:8])}.",
                [s],
                "rattacher les comptes aux cycles ou documenter leur exclusion",
                ["Nature des comptes non rattachés"],
            )
        elif k == "concentration":
            add(
                s["id"],
                "sales",
                "Concentration des produits sur un compte",
                ["occurrence"],
                "volume",
                ["Volume important"],
                f"Le compte {f['account']} représente {f['share_pct']} % des produits ({f['revenue_accounts']} comptes).",
                [s],
                "revue des principales opérations de ce compte",
                ["Nature de l'activité concentrée"],
            )
    return out


def auto_link_objectives(
    session: Session, e: AuditEngagement, cycle_key: str | None, assertions: list[str]
) -> list[str]:
    """Objectifs non rejetés du même cycle partageant au moins une assertion (rattachement déterministe,
    modifiable par l'auditeur). Un risque de niveau états financiers (sans cycle) n'est relié à aucun objectif."""
    if cycle_key is None:
        return []
    return [
        o.id
        for o in session.scalars(
            select(PlanObjective).where(
                PlanObjective.engagement_id == e.id, PlanObjective.cycle_key == cycle_key
            )
        )
        if o.status != "rejected" and set(o.assertions) & set(assertions)
    ]


# ---------- registre ----------


def risks(session: Session, e: AuditEngagement) -> list[PlanRisk]:
    return list(
        session.scalars(
            select(PlanRisk).where(PlanRisk.engagement_id == e.id).order_by(PlanRisk.created_at, PlanRisk.id)
        )
    )


def current_grid(session: Session) -> tuple[int, dict[str, str]]:
    """(version, grille) en vigueur : dernière version enregistrée, sinon la grille de base (version 0)."""
    g = session.scalars(select(PlanRiskGrid).order_by(PlanRiskGrid.version.desc())).first()
    return (g.version, dict(g.mapping)) if g else (0, dict(DETECTION_GRID))


def grid_by_version(session: Session, version: int | None) -> dict[str, str]:
    if not version:
        return dict(DETECTION_GRID)
    g = session.scalars(select(PlanRiskGrid).where(PlanRiskGrid.version == version)).first()
    return dict(g.mapping) if g else dict(DETECTION_GRID)


def grid_history(session: Session) -> dict[str, Any]:
    """Grille en vigueur, historique des versions (justification, auteur, date) et missions concernées par version
    (missions ayant au moins un risque validé évalué avec cette version)."""
    rows = list(session.scalars(select(PlanRiskGrid).order_by(PlanRiskGrid.version)))
    used: dict[int, dict[str, int]] = {}
    for r in session.scalars(select(PlanRisk).where(PlanRisk.grid_version.is_not(None))):
        used.setdefault(int(r.grid_version or 0), {}).setdefault(r.engagement_id, 0)
        used[int(r.grid_version or 0)][r.engagement_id] += 1
    titles = {e.id: e.title for e in session.scalars(select(AuditEngagement))}

    def missions(v: int) -> list[dict[str, Any]]:
        return [{"engagement_id": i, "title": titles.get(i, i), "validated_risks": n} for i, n in used.get(v, {}).items()]

    cur_v, cur = current_grid(session)
    return {
        "current": {"version": cur_v, "mapping": cur},
        "versions": [
            {"version": 0, "mapping": DETECTION_GRID, "rationale": "Grille de base de FinPilot (choix de conception, à valider).", "author": "FinPilot", "created_at": None, "missions": missions(0)},
            *[{"version": g.version, "mapping": g.mapping, "rationale": g.rationale, "author": g.author, "created_at": g.created_at.isoformat(), "missions": missions(g.version)} for g in rows],
        ],
        "rule": "Niveau combiné = le plus élevé entre risque inhérent (RI) et risque lié au contrôle (RC) ; la grille associe à ce "
        "niveau le risque de non-détection (RND) acceptable. Qualitatif : aucune probabilité. Une nouvelle version n'altère "
        "jamais les évaluations déjà validées.",
    }


def set_grid(session: Session, mapping: dict[str, str], rationale: str, author: str) -> dict[str, Any]:
    if set(mapping) != set(RANK) or any(v not in RANK for v in mapping.values()):
        raise ValidationFailure("La grille associe chacun des niveaux low / moderate / high à un niveau de RND.")
    if not (RANK[mapping["low"]] >= RANK[mapping["moderate"]] >= RANK[mapping["high"]]):
        raise ValidationFailure("Un risque combiné plus élevé ne peut pas autoriser un RND plus élevé (grille incohérente).")
    why = cm.clean(rationale, "Justification", 10)
    who = cm.clean(author, "Auteur")
    cur_v, cur = current_grid(session)
    if cur == mapping:
        raise ValidationFailure("Cette grille est identique à la version en vigueur.")
    session.add(PlanRiskGrid(version=cur_v + 1, mapping=dict(mapping), rationale=why, author=who))
    session.commit()
    return grid_history(session)


def detection_suggestion(ri: str, rc: str, grid: dict[str, str] | None = None) -> dict[str, Any]:
    """Suggestion (non contraignante) du niveau acceptable de risque de non-détection."""
    g = grid or DETECTION_GRID
    if ri not in RANK:
        return {
            "suggested": None,
            "provisional": True,
            "reason": "Risque inhérent non évalué : aucune suggestion.",
        }
    if rc not in RANK:
        return {
            "suggested": g[ri],
            "provisional": True,
            "reason": "Risque lié au contrôle non évalué : suggestion provisoire fondée sur le seul risque "
            "inhérent (l'efficacité des contrôles n'est pas présumée).",
        }
    combined = max(ri, rc, key=lambda x: RANK[x])
    return {
        "suggested": g[combined],
        "provisional": False,
        "reason": "Grille explicite : niveau le plus élevé entre risque inhérent et risque lié au contrôle.",
    }


def _provisional(session: Session, r: PlanRisk, legacy: bool) -> bool:
    """Caractère provisoire du risque lié au contrôle : calcul HISTORIQUE (`legacy`) tant que la mission n'a pas adopté, pour ce risque,
    la décision explicite et revue du LOT D (`ic_risk_basis`) ; jamais déduit de l'existence d'un contrôle ou d'un test."""
    from app.control import lotd

    return bool(lotd.effective_provisional(session, r, legacy)["provisional"])


def out(session: Session, r: PlanRisk, cur_ver: str | None) -> dict[str, Any]:
    has_ic = (
        session.scalars(
            select(AuditControl).where(
                AuditControl.engagement_id == r.engagement_id, AuditControl.design != "not_assessed"
            )
        ).first()
        is not None
    )
    # un risque VALIDÉ garde la grille appliquée à sa validation (jamais modifié rétroactivement)
    if r.status == "validated" and r.grid_version is not None:
        gv, grid = r.grid_version, grid_by_version(session, r.grid_version)
    else:
        gv, grid = current_grid(session)
    det = {**detection_suggestion(r.inherent_level, r.control_level, grid), "grid_version": gv}
    return {
        "id": r.id,
        "cycle_key": r.cycle_key,
        "title": r.title,
        "description": r.description,
        "category": r.category,
        "category_label": lib.RISK_CATEGORIES.get(r.category, r.category),
        "accounts": r.accounts,
        "assertions": r.assertions,
        "objective_ids": r.objective_ids,
        "factors": r.factors,
        "origin": r.origin,
        "evidence": r.evidence,
        "fact": r.fact,
        "signal": (r.evidence[0]["title"] if r.evidence else None),
        "hypothesis": r.hypothesis,
        "inherent_level": r.inherent_level,
        "control_level": r.control_level,
        "control_provisional": _provisional(session, r, r.control_level == "not_assessed" or not has_ic),
        "detection_level": r.detection_level,
        "detection_suggestion": det,
        "rationale": r.rationale,
        "missing_info": r.missing_info,
        "status": r.status,
        "significant": r.significant,
        "significant_justification": r.significant_justification,
        "response": r.response,
        "assessed_by": r.assessed_by,
        "decided_by": r.decided_by,
        "stale": bool(r.data_version_id and cur_ver and r.data_version_id != cur_ver),
        "relation_note": RELATION_NOTE,
        "lineage": r.lineage or {},
    }


def _check(session: Session, e: AuditEngagement, f: dict[str, Any]) -> dict[str, Any]:
    if f.get("cycle_key") is not None:
        sc.get_cycle(session, e, f["cycle_key"])
    if f.get("assertions") is not None:
        bad = [a for a in f["assertions"] if a not in lib.ASSERTIONS]
        if bad:
            raise ValidationFailure("Assertion inconnue : " + ", ".join(bad) + ".")
    if f.get("category") is not None and f["category"] not in lib.RISK_CATEGORIES:
        raise ValidationFailure("Catégorie de risque inconnue.")
    if f.get("objective_ids") is not None:
        f["objective_ids"] = cm.ids_in_mission(session, PlanObjective, f["objective_ids"], e, "Objectif")
    for lv in ("inherent_level", "detection_level"):
        if f.get(lv) is not None:
            cm.level_ok(f[lv])
    return f


def create(
    session: Session, e: AuditEngagement, author: str, *, origin: str = "manual", **f: Any
) -> PlanRisk:
    h = cm.ensure_editable(session, e)
    if origin not in {"manual", "deterministic", "ai", "document", "prior_report", "rule", "knowledge"}:
        raise ValidationFailure("Origine de risque inconnue.")
    _check(session, e, f)
    if f.get("control_level", "not_assessed") != "not_assessed":
        raise ValidationFailure("Le risque lié au contrôle s'évalue après création, avec justification.")
    ev = f.get("evidence") or []
    if origin in {"deterministic", "ai", "rule"} and not ev:
        raise ValidationFailure("Une proposition automatique doit citer au moins un signal source.")
    if ev:
        known = _known_signal_ids(session, e)
        unknown = [x.get("id") for x in ev if x.get("id") not in known]
        if unknown:
            raise ValidationFailure(
                "Preuve inconnue de l'analyse préliminaire : " + ", ".join(map(str, unknown))
            )
    r = PlanRisk(
        engagement_id=e.id,
        cycle_key=f.get("cycle_key"),
        title=cm.clean(f.get("title"), "Intitulé"),
        description=f.get("description"),
        category=f.get("category", "other"),
        accounts=f.get("accounts", []),
        assertions=f.get("assertions", []),
        objective_ids=f.get("objective_ids", []),
        factors=f.get("factors", []),
        origin=origin,
        signal_key=f.get("signal_key"),
        evidence=ev,
        fact=f.get("fact"),
        hypothesis=f.get("hypothesis"),
        inherent_level=f.get("inherent_level", "not_assessed"),
        missing_info=f.get("missing_info", []),
        response=f.get("response"),
        status="proposed",
        rationale=f.get("rationale"),
        data_version_id=cm.current_version_id(session, e),
        created_by=cm.clean(author, "Auteur"),
        assessed_by=author if f.get("rationale") else None,
    )
    session.add(r)
    session.flush()
    cm.touch_status(h)
    cm.record(
        session,
        e,
        "risk",
        r.id,
        "create",
        None,
        {"title": r.title, "origin": origin},
        author,
        origin="user" if origin == "manual" else "rule",
    )
    session.commit()
    return r


def _known_signal_ids(session: Session, e: AuditEngagement) -> set[str]:
    p = stored_preliminary(session, e)
    return {s["id"] for s in p["signals"]} if p else set()


def update(session: Session, e: AuditEngagement, rid: str, author: str, **f: Any) -> PlanRisk:
    h = cm.ensure_editable(session, e)
    r: PlanRisk = cm.get_row(session, PlanRisk, rid, e, "Risque")
    f = _check(session, e, {k: v for k, v in f.items() if v is not None})
    old = {
        k: getattr(r, k) for k in ("title", "inherent_level", "control_level", "detection_level", "status")
    }
    if "control_level" in f:
        cm.level_ok(f["control_level"])
        if (
            f["control_level"] != "not_assessed"
            and len((f.get("rationale") or r.rationale or "").strip()) < 10
        ):
            raise ValidationFailure(
                "Évaluer le risque lié au contrôle exige une justification professionnelle "
                "(10 caractères au moins) : il n'est jamais déduit de la balance."
            )
    for k in (
        "title",
        "description",
        "category",
        "accounts",
        "assertions",
        "objective_ids",
        "factors",
        "hypothesis",
        "inherent_level",
        "control_level",
        "detection_level",
        "rationale",
        "missing_info",
        "response",
        "cycle_key",
    ):
        if k in f:
            setattr(r, k, f[k].strip() if isinstance(f[k], str) else f[k])
    if any(k in f for k in ("inherent_level", "control_level", "detection_level", "rationale")):
        r.assessed_by = cm.clean(author, "Auteur")
    if r.status == "validated":  # toute modification de fond annule la validation
        r.status, r.decided_by, r.decided_at = "proposed", None, None
    cm.touch_status(h)
    cm.record(
        session,
        e,
        "risk",
        rid,
        "update",
        old,
        {k: getattr(r, k) for k in old},
        author,
        justification=f.get("rationale"),
    )
    session.commit()
    return r


def decide(
    session: Session, e: AuditEngagement, rid: str, status: str, author: str, comment: str | None = None
) -> PlanRisk:
    h = cm.ensure_editable(session, e)
    if status not in {"validated", "rejected", "proposed", "provisional"}:
        raise ValidationFailure("Décision inconnue.")
    r: PlanRisk = cm.get_row(session, PlanRisk, rid, e, "Risque")
    if status == "provisional" and (r.inherent_level == "not_assessed" or len((comment or "").strip()) < 10):
        raise ValidationFailure(
            "Une évaluation provisoire exige un risque inhérent évalué et une justification documentée (10 caractères au moins)."
        )
    if status == "validated":
        if r.inherent_level == "not_assessed" or len((r.rationale or "").strip()) < 10:
            raise ConflictError(
                "Validation impossible : évaluez le risque inhérent et justifiez l'évaluation "
                "(évaluation professionnelle requise)."
            )
        if not r.response:
            r.response = lib.DEFAULT_RESPONSE
    if status == "rejected" and len((comment or "").strip()) < 5:
        raise ValidationFailure("Un rejet doit être motivé.")
    old = {"status": r.status}
    if status == "validated":
        r.grid_version = current_grid(session)[0]
    r.status = status
    r.decided_by = cm.clean(author, "Auteur") if status != "proposed" else None
    r.decided_at = cm.now() if status != "proposed" else None
    cm.touch_status(h)
    cm.record(
        session, e, "risk", rid, f"decide_{status}", old, {"status": status}, author, justification=comment
    )
    session.commit()
    return r


def bulk_decide(
    session: Session,
    e: AuditEngagement,
    ids: list[str],
    status: str,
    author: str,
    comment: str,
    inherent_level: str | None = None,
) -> dict[str, Any]:
    """Décision groupée EXPLICITE sur des propositions de risques (jamais automatique, jamais « validé ») :
    - « rejected » : rejet motivé ; - « provisional » : évaluation provisoire documentée (niveau inhérent commun et
    justification), à confirmer ou à laisser provisoire. Chaque risque garde sa trace individuelle."""
    cm.ensure_editable(session, e)
    why = cm.clean(comment, "Justification", 10)
    if status not in {"rejected", "provisional"}:
        raise ValidationFailure("Une décision groupée est un rejet motivé ou une évaluation provisoire documentée.")
    if status == "provisional":
        if inherent_level is None or inherent_level == "not_assessed":
            raise ValidationFailure("Évaluation provisoire groupée : choisissez un niveau de risque inhérent.")
        cm.level_ok(inherent_level)
    done: list[str] = []
    for rid in dict.fromkeys(ids):
        r: PlanRisk = cm.get_row(session, PlanRisk, rid, e, "Risque")
        if r.status not in {"proposed", "provisional"}:
            continue
        if status == "provisional":
            r.inherent_level = inherent_level or r.inherent_level
            r.rationale = (r.rationale + " | " if r.rationale else "") + f"Évaluation provisoire groupée : {why}"
        decide(session, e, rid, status, author, why)
        done.append(rid)
    return {"done": done, "status": status}


def set_significant(
    session: Session, e: AuditEngagement, rid: str, significant: bool, justification: str, author: str
) -> PlanRisk:
    h = cm.ensure_editable(session, e)
    r: PlanRisk = cm.get_row(session, PlanRisk, rid, e, "Risque")
    if significant:
        if len((justification or "").strip()) < 10:
            raise ValidationFailure(
                "La qualification de risque significatif exige un jugement professionnel "
                "documenté (10 caractères au moins)."
            )
        if r.inherent_level == "not_assessed":
            raise ConflictError("Évaluez d'abord le risque inhérent.")
    r.significant = significant
    r.significant_justification = justification.strip() if significant else None
    r.assessed_by = cm.clean(author, "Auteur")
    cm.touch_status(h)
    cm.record(
        session,
        e,
        "risk",
        rid,
        "set_significant",
        None,
        {"significant": significant},
        author,
        justification=justification,
    )
    session.commit()
    return r


def matrix(
    session: Session, e: AuditEngagement, filters: dict[str, str | None] | None = None
) -> dict[str, Any]:
    f = filters or {}
    cur = cm.current_version_id(session, e)
    rows = [out(session, r, cur) for r in risks(session, e)]
    for key, field in (
        ("cycle", "cycle_key"),
        ("category", "category"),
        ("level", "inherent_level"),
        ("status", "status"),
    ):
        if f.get(key):
            rows = [x for x in rows if x[field] == f[key]]
    if f.get("assertion"):
        rows = [x for x in rows if f["assertion"] in x["assertions"]]
    by_cycle: dict[str, dict[str, int]] = {}
    for x in rows:
        c = by_cycle.setdefault(
            x["cycle_key"] or "global", {"low": 0, "moderate": 0, "high": 0, "not_assessed": 0}
        )
        c[x["inherent_level"]] += 1
    obj_ids = {
        o.id
        for o in session.scalars(select(PlanObjective).where(PlanObjective.engagement_id == e.id))
        if o.status != "rejected"
    }
    uncovered = [
        x["id"]
        for x in rows
        if x["status"] != "rejected" and not [i for i in x["objective_ids"] if i in obj_ids]
    ]
    return {
        "cycle_labels": {c.key: c.label for c in sc.cycles(session, e)},
        "risks": rows,
        "by_cycle": by_cycle,
        "uncovered": uncovered,
        "note": "Aucun score global n'est calculé : les niveaux sont qualitatifs, par risque. "
        + RELATION_NOTE,
    }


def _cleanup_unused() -> None:  # pragma: no cover
    _ = NotFoundError


# ---------- seuil de signification (réutilise le moteur d'audit existant) ----------


def materiality_view(session: Session, e: AuditEngagement) -> dict[str, Any]:
    h = cm.header(session, e)
    plan = (e.planning or {}).get("materiality")
    bm = work.benchmarks(session, e.organization_id, e)
    base_changed: dict[str, Any] | None = None
    if plan and plan.get("benchmark") in bm and plan["benchmark"] != "manual":
        cur_val = bm[plan["benchmark"]].get("value")
        stored = plan.get("benchmark_value")
        if stored is not None and cur_val != stored:
            try:
                delta = (
                    str(((Decimal(cur_val) - Decimal(stored)) / Decimal(stored) * 100).quantize(Decimal("0.01")))
                    if cur_val is not None and Decimal(stored) != 0
                    else None
                )
            except Exception:  # noqa: BLE001
                delta = None
            base_changed = {
                "stored": stored,
                "current": cur_val,
                "delta_pct": delta,
                "reason": None if cur_val is not None else bm[plan["benchmark"]].get("reason"),
                "note": "Le repère a changé depuis la décision : les seuils ne sont PAS recalculés automatiquement ; "
                "le professionnel confirme ou ajuste.",
            }
    return {
        "defined": plan is not None,
        "base_changed": base_changed,
        "plan": plan,
        "benchmarks": bm,
        "specific": (h.settings or {}).get("specific_thresholds", []),
        "current": {
            "overall": str(e.materiality),
            "performance": None if e.performance_materiality is None else str(e.performance_materiality),
            "trivial": None if e.trivial_threshold is None else str(e.trivial_threshold),
        },
        "practice_note": audit_pl.PRACTICE_NOTE,
        "benchmark_labels": {k: v[0] for k, v in audit_pl.BENCHMARKS.items()},
        "declarative_note": cm.DECLARATIVE_NOTE,
    }


def set_materiality(
    session: Session, e: AuditEngagement, plan: audit_pl.MaterialityPlan, author: str
) -> dict[str, Any]:
    h = cm.ensure_editable(session, e)
    n, n1 = work.chosen_periods(session, e.organization_id, e)
    old = {"overall": str(e.materiality), "performance": str(e.performance_materiality)}
    work.set_planning(session, e.organization_id, e, plan, None, n, n1)  # calcul Decimal du moteur existant
    cm.touch_status(h)
    cm.record(
        session,
        e,
        "materiality",
        e.id,
        "set",
        old,
        {
            "overall": str(e.materiality),
            "performance": str(e.performance_materiality),
            "benchmark": plan.benchmark,
        },
        author,
        justification=plan.justification,
        impacted=["analysis", "risks", "tasks"],
    )
    session.commit()
    return materiality_view(session, e)


def add_specific_threshold(
    session: Session,
    e: AuditEngagement,
    label: str,
    prefixes: list[str],
    amount: Decimal,
    justification: str,
    author: str,
) -> dict[str, Any]:
    h = cm.ensure_editable(session, e)
    if amount <= 0 or amount >= e.materiality:
        raise ValidationFailure(
            "Un seuil spécifique est positif et inférieur au seuil de signification global."
        )
    st = dict(h.settings or {})
    items = list(st.get("specific_thresholds", []))
    items.append(
        {
            "label": cm.clean(label, "Libellé"),
            "prefixes": prefixes,
            "amount": str(amount),
            "justification": cm.clean(justification, "Justification", 10),
            "by": cm.clean(author, "Auteur"),
            "at": cm.now().isoformat(),
        }
    )
    st["specific_thresholds"] = items
    h.settings = st
    cm.record(session, e, "materiality", None, "add_specific", None, items[-1], author)
    session.commit()
    return materiality_view(session, e)


_ = svc  # noqa: F841
