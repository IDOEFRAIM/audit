"""Sections de rapport issues d'un diagnostic enregistré et des notes de l'utilisateur (aucun calcul ici :
tout est lu dans le résultat figé de l'analyse)."""

import hashlib
from decimal import Decimal
from typing import Any

from app.core.format import fmt_decimal
from app.diagnostic.models import STATUS_LABEL, DiagnosticResult
from app.persistence.models import AnalysisNote, AnalysisRun

Block = dict[str, Any]
STATE_FR = {"ok": "Données lues", "no_movement": "Sans mouvement", "incomplete": "Possiblement incomplète"}


def _m(v: Decimal | None) -> str:
    return "Données insuffisantes" if v is None else fmt_decimal(v)


def _pct(v: Decimal | None) -> str:
    return "n/d" if v is None else f"{fmt_decimal(v)} %"


def _text(t: str, style: str = "body") -> Block:
    return {"type": "text", "text": t, "style": style}


def notes_blocks(notes: list[AnalysisNote]) -> list[Block]:
    if not notes:
        return []
    items = [f"{n.created_at:%d/%m/%Y} — {n.text}" for n in notes]
    return [
        _text("Observations de l'utilisateur (non calculées par le moteur)", "bold"),
        {"type": "bullets", "items": items},
    ]


def diagnostic_section(run: AnalysisRun, notes: list[AnalysisNote]) -> dict[str, Any]:
    r = DiagnosticResult.model_validate(run.result)
    periods = r.scope.periods or []
    key = "diagnostic:" + hashlib.sha1("|".join(periods).encode()).hexdigest()[:10]  # noqa: S324 (clé, non crypto)
    v = (r.data_version or {}).get("number", "?")
    blocks: list[Block] = [
        _text(f"Données V{v} · règles {r.rules_version or 'n/d'} · périodes : {', '.join(periods)}", "small"),
        _text(r.global_statement, "bold"),
    ]
    blocks.append(
        {
            "type": "table",
            "header": ["Période", "Produits", "Charges", "Résultat", "État"],
            "rows": [
                [
                    x.period,
                    _m(x.revenue if x.state != "no_movement" else None),
                    _m(x.expenses if x.state != "no_movement" else None),
                    _m(x.result if x.state != "no_movement" else None),
                    STATE_FR[x.state],
                ]
                for x in r.readings
            ],
            "widths": [24, 38, 38, 38, 32],
        }
    )
    blocks.append(
        {
            "type": "table",
            "header": ["Dimension", "Statut", "Base du statut", "Certitude"],
            "rows": [
                [
                    d.label,
                    STATUS_LABEL[d.status],
                    " ".join(d.status_basis)[:160],
                    {"limited": "Limitée", "moderate": "Moyenne", "insufficient": "Insuffisante"}[
                        d.certainty.level
                    ]
                    if d.status != "not_evaluated"
                    else "—",
                ]
                for d in r.dimensions
            ],
            "widths": [34, 40, 76, 20],
        }
    )
    for s in r.steps:
        tag = "N/N-1 " if s.kind == "year_over_year" else ""
        blocks.append(
            _text(
                f"{tag}{s.period_a} → {s.period_b}" + ("" if s.consecutive else " (non consécutives)"), "bold"
            )
        )
        blocks.append(
            {
                "type": "table",
                "header": ["Mesure", s.period_a, s.period_b, "Écart", "Écart %"],
                "rows": [
                    [m.label, _m(m.value_a), _m(m.value_b), _m(m.delta), _pct(m.pct)] for m in s.measures
                ],
                "widths": [46, 32, 32, 34, 26],
            }
        )
        if s.reconciliation is not None and s.contributions:
            blocks.append(
                {
                    "type": "table",
                    "header": ["Compte", "Libellé", "Contribution au résultat", "Part"],
                    "rows": [
                        [c.account_code, c.account_label or "—", _m(c.delta), _pct(c.share_of_change_pct)]
                        for c in s.contributions[:8]
                    ],
                    "widths": [24, 70, 40, 26],
                }
            )
            blocks.append(
                _text(
                    "Réconciliation : somme des contributions "
                    f"{_m(s.reconciliation.sum_of_contributions)} / écart du résultat "
                    f"{_m(s.reconciliation.total_change)} — "
                    + ("exacte." if s.reconciliation.reconciled else "NON RÉCONCILIÉE."),
                    "small",
                )
            )
    if r.balance is not None and r.balance.periods:
        b = r.balance
        cls = b.classification or {}
        blocks.append(
            _text(
                "Dimensions de bilan : classification déclarée par "
                f"{cls.get('confirmed_by') or 'n/d'} (empreinte {b.classification_fingerprint}), "
                "non validée par un professionnel.",
                "bold",
            )
        )
        for br in b.periods:
            if not br.usable:
                blocks.append(_text(f"Balance {br.period} inutilisable : {' '.join(br.reasons)}", "small"))
                continue
            rows = [
                [i.label, _m(i.value), i.unit if i.unit in ("%", "ratio") else "", i.reason or ""]
                for i in br.indicators
            ]
            blocks.append(_text(f"Balance {br.period}", "bold"))
            blocks.append(
                {
                    "type": "table",
                    "header": ["Indicateur", "Valeur", "Unité", "Motif si non calculé"],
                    "rows": rows,
                    "widths": [70, 32, 16, 52],
                }
            )
            if br.unclassified:
                blocks.append(
                    _text(
                        f"{len(br.unclassified)} compte(s) de bilan non classé(s) : "
                        + ", ".join(u.account_code for u in br.unclassified[:8]),
                        "small",
                    )
                )
    if r.balance is not None:
        for fl in r.balance.funds:
            blocks.append(_text(f"Emplois et ressources : {fl.period_a} → {fl.period_b}", "bold"))
            blocks.append(
                {
                    "type": "table",
                    "header": ["Poste", "Début", "Fin", "Variation", "Nature"],
                    "rows": [
                        [x.label, _m(x.value_a), _m(x.value_b), _m(x.delta),
                         {"use": "Emploi", "resource": "Ressource", "neutral": "Sans variation"}[x.kind]]
                        for x in fl.lines
                    ],
                    "widths": [60, 28, 28, 28, 26],
                }
            )
            if fl.total_uses is not None and fl.total_resources is not None:
                state = "réconcilié" if fl.reconciled else "NON RÉCONCILIÉ"
                blocks.append(
                    _text(f"Total emplois {_m(fl.total_uses)} / total ressources {_m(fl.total_resources)} — "
                          f"{state}.", "small")
                )
            for n in fl.notes:
                blocks.append(_text(n, "small"))
            blocks.append(_text(fl.limits, "small"))
    if r.findings:
        blocks += [
            _text("Constats", "bold"),
            {"type": "bullets", "items": [f"{f.id} — {f.text}" for f in r.findings]},
        ]
    if r.not_computable:
        blocks += [
            _text("Indicateurs non calculés (prérequis manquants)", "bold"),
            {"type": "bullets", "items": [f"{n.label} : {n.reason}" for n in r.not_computable]},
        ]
    if r.hypotheses:
        blocks += [
            _text("Hypothèses — non démontrées", "bold"),
            {"type": "bullets", "items": [f"{h.text} (à vérifier : {h.verification})" for h in r.hypotheses]},
        ]
    if r.missing_information:
        blocks += [
            _text("Informations manquantes", "bold"),
            {"type": "bullets", "items": [m.text for m in r.missing_information]},
        ]
    blocks += [
        _text(
            "Seuils de travail : "
            + str(r.thresholds.get("rupture_threshold_pct"))
            + " % (variation notable) — configurables, non normatifs, non validés.",
            "small",
        )
    ]
    blocks += notes_blocks(notes)
    return {
        "key": key,
        "kind": "diagnostic",
        "title": f"Diagnostic de performance — {run.title.split('(')[-1].rstrip(')')}",
        "origin": "engine",
        "included": True,
        "required": False,
        "blocks": blocks,
        "commentary": "",
        "run_id": run.id,
    }
