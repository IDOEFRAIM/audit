"""Dossier de synthèse d'une mission d'audit (PDF). Tous les chiffres viennent du moteur ou des saisies
nominatives de l'auditeur ; la conclusion est celle saisie par l'auditeur à la clôture, jamais rédigée par
l'outil."""

from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import method as mt
from app.audit import misstatements as mst
from app.audit import planning as pl
from app.audit import service as svc
from app.audit import work
from app.core.format import fmt_decimal
from app.documents import service as docs
from app.imports.service import get_org
from app.persistence.models import AuditEngagement, AuditWorkpaper
from app.reports.draft import _render_blocks
from app.reports.pdf import _clean, _styles
from app.versioning import service as versions

Block = dict[str, Any]
DISCLAIMER = (
    "Dossier produit par FinPilot AI, outil d'aide à l'audit. Les tests et calculs sont déterministes et "
    "reproductibles ; les conclusions, décisions et visas "
    "sont ceux saisis nominativement par les intervenants. "
    "Ce document n'est pas un rapport d'audit, ne constitue "
    "pas une opinion et n'affirme aucune conformité à une "
    "norme (ISA, normes locales, SYSCOHADA). Bibliothèque de "
    "procédures et seuils non validés par un professionnel."
)


def _m(v: Decimal | str | None) -> str:
    return "—" if v is None else fmt_decimal(Decimal(str(v)))


def _t(text: str, style: str = "body") -> Block:
    return {"type": "text", "text": text, "style": style}


def _tbl(header: list[str], rows: list[list[str]], widths: list[float]) -> Block:
    return {"type": "table", "header": header, "rows": rows, "widths": widths}


def sections(session: Session, org_id: str, e: AuditEngagement) -> list[tuple[str, list[Block]]]:
    out: list[tuple[str, list[Block]]] = []
    plan = (e.planning or {}).get("materiality")
    b: list[Block] = [
        _t(f"Période : {e.date_from} → {e.date_to} · devise {e.currency} · créée par {e.created_by}"),
        _t(f"Statut : {'clôturée par ' + (e.closed_by or '') if e.status == 'closed' else 'ouverte'}"),
    ]
    if plan:
        b += [
            _tbl(
                ["Élément", "Valeur", "Détail"],
                [
                    [
                        "Repère",
                        _m(plan["benchmark_value"]),
                        f"{pl.BENCHMARKS[plan['benchmark']][0]} — {plan.get('benchmark_source', '')}",
                    ],
                    ["Seuil de signification global", _m(plan["overall"]), f"{plan['pct']} % du repère"],
                    [
                        "Seuil de travail (performance)",
                        _m(plan["performance"]),
                        f"{plan['performance_pct']} % du global",
                    ],
                    ["Anomalies insignifiantes", _m(plan["trivial"]), f"{plan['trivial_pct']} % du global"],
                ],
                [52, 32, 86],
            ),
            _t(f"Décidé par {plan['decided_by']}. Justification : {plan['justification']}", "small"),
            _t(pl.PRACTICE_NOTE, "small"),
        ]
    else:
        b.append(
            _t(f"Seuil de signification saisi : {_m(e.materiality)}. Justification : {e.materiality_basis}")
        )
    out.append(("1. Mission et seuils", b))

    procs = work.procedures(session, e)
    labels = {c.key: c.label for c in work.cycles(e)} | {"journal": "Écritures (journal)"}
    rows = [
        [
            labels.get(p.cycle, p.cycle),
            p.title,
            p.assertions,
            work.PROC_STATUS[p.status],
            (p.conclusion or p.na_reason or "")[:300],
            p.prepared_by or "—",
            p.reviewed_by or "—",
        ]
        for p in procs
    ]
    out.append(
        (
            "2. Programme de travail",
            [
                _tbl(
                    ["Cycle", "Procédure", "Assertions", "Statut", "Conclusion / motif", "Préparé", "Revu"],
                    rows,
                    [24, 42, 17, 21, 34, 18, 18],
                )
                if rows
                else _t("Aucune procédure au programme."),
                _t(pl.LIBRARY_NOTE, "small"),
            ],
        )
    )

    lead = work.lead_schedule(session, org_id, e)
    lb: list[Block] = []
    if lead["status"] == "completed":
        ck = lead["checks"]
        lb.append(
            _tbl(
                [
                    "Cycle",
                    f"N-1 ({lead['period_n1'] or '—'})",
                    f"N ({lead['period_n']})",
                    "Variation",
                    "Comptes ≥ seuil",
                ],
                [
                    [
                        c["label"],
                        _m(c["total_n1"]),
                        _m(c["total_n"]),
                        _m(c["total_delta"]),
                        str(c["significant_accounts"]),
                    ]
                    for c in lead["cycles"]
                ],
                [50, 32, 32, 32, 24],
            )
        )
        lb.append(
            _t(
                f"Contrôles : balance N équilibrée : {'oui' if ck['balance_n_balanced'] else 'NON'} ; "
                "écarts balance/journal : "
                f"{ck['recon_gaps'] if ck['recon_gaps'] is not None else 'non vérifiable'} ; "
                "écarts d'ouverture : "
                f"{ck['opening_gaps'] if ck['opening_gaps'] is not None else 'non vérifiable'} ; comptes "
                f"non affectés : {ck['unassigned_accounts']} ; "
                f"variations ≥ seuil de travail : {ck['significant_variations']}.",
                "small",
            )
        )
        lb += [_t(n, "small") for n in lead["notes"]]
        lb.append(_t(lead["limits"], "small"))
    else:
        lb.append(_t(f"Feuilles maîtresses non disponibles : {lead['reason']}"))
    out.append(("3. Feuilles maîtresses et revue analytique", lb))

    current = versions.current_version(session, org_id)
    sheets = list(
        session.scalars(
            select(AuditWorkpaper)
            .where(AuditWorkpaper.engagement_id == e.id)
            .order_by(AuditWorkpaper.created_at)
        )
    )
    wrows = []
    for w in sheets:
        st = svc.workpaper_state(session, w, current)
        n = w.result.get("exceptions_count", w.result.get("selected", ""))
        last = [r for r in st["reviews"] if r.item_ref is None]
        wrows.append(
            [
                w.title,
                str(n),
                "oui" if st["stale"] else "non",
                svc.REVIEW_STATUSES.get(st["conclusion"] or "", "—"),
                (last[-1].reviewer + " : " + last[-1].text[:200]) if last else "—",
            ]
        )
    out.append(
        (
            "4. Feuilles de travail (tests, échantillons)",
            [
                _tbl(
                    [
                        "Feuille",
                        "Exceptions / éléments",
                        "Version antérieure",
                        "Conclusion",
                        "Relecteur et commentaire",
                    ],
                    wrows,
                    [44, 22, 18, 30, 56],
                )
                if wrows
                else _t("Aucune feuille de travail."),
            ],
        )
    )

    ms = work.misstatements(session, e)
    summ = work.misstatement_summary(session, e)
    mrows = [
        [
            m.description[:200],
            mst.KIND_LABEL[m.kind],
            _m(m.effect_result),
            _m(m.effect_equity),
            mst.STATUS_LABEL[m.status],
            m.decided_by or "—",
        ]
        for m in ms
    ]
    out.append(
        (
            "5. Anomalies relevées",
            [
                _tbl(
                    [
                        "Description",
                        "Nature",
                        "Effet résultat",
                        "Effet capitaux propres",
                        "Statut",
                        "Décision",
                    ],
                    mrows,
                    [56, 20, 24, 24, 26, 20],
                )
                if mrows
                else _t("Aucune anomalie relevée."),
                _t(
                    "Non corrigées (hors insignifiantes) : effet net "
                    f"sur le résultat {_m(summ['net_effect_result'])}, "
                    f"brut {_m(summ['gross_effect_result'])} ; seuil "
                    f"global {_m(summ['overall_materiality'])}. "
                    f"{summ['reading']}",
                    "small",
                ),
            ],
        )
    )

    fs = work.findings(session, e)
    out.append(
        (
            "6. Points d'audit et recommandations",
            [
                _tbl(
                    ["Point", "Risque", "Constat", "Recommandation", "Réponse de la direction", "Statut"],
                    [
                        [
                            f.title,
                            work.RISK[f.risk],
                            f.observation[:300],
                            f.recommendation[:300],
                            (f.management_response or "—")[:300],
                            work.FINDING_STATUS[f.status],
                        ]
                        for f in fs
                    ],
                    [26, 14, 38, 38, 36, 18],
                )
                if fs
                else _t("Aucun point d'audit."),
            ],
        )
    )
    out.append(("7. Pièces justificatives", _evidence(session, org_id, e)))
    out.append(("7b. Suivi des recommandations", _followup(session, e)))
    out.append(
        (
            "8. Conclusion de l'auditeur",
            [
                _t(e.conclusion or "Mission non clôturée : aucune conclusion saisie."),
                _t("Texte saisi par l'auditeur (non rédigé par l'outil).", "small")
                if e.conclusion
                else _t("", "small"),
            ],
        )
    )
    # Prise de connaissance et contrôle interne suivent la planification (ordre de la démarche).
    out[1:1] = [
        ("1b. Prise de connaissance de l'entité", _knowledge(e)),
        ("1c. Évaluation du contrôle interne", _controls(session, e)),
    ]
    return [(f"{i}. {t.split('. ', 1)[1]}", blocks) for i, (t, blocks) in enumerate(out, start=1)]


def _knowledge(e: AuditEngagement) -> list[Block]:
    secs = [s for s in mt.knowledge(e) if s["text"]]
    if not secs:
        return [_t("Aucune section de prise de connaissance rédigée.")]
    blocks: list[Block] = []
    for s in secs:
        blocks += [_t(f"{s['label']} — rédigé par {s['by']}", "small"), _t(s["text"])]
    blocks.append(_t("Texte saisi par l'auditeur (non rédigé par l'outil).", "small"))
    return blocks


def _controls(session: Session, e: AuditEngagement) -> list[Block]:
    rows = mt.controls(session, e)
    if not rows:
        return [_t("Aucun contrôle évalué.")]
    cyc = {c.key: c.label for c in work.cycles(e)}
    summ = mt.controls_summary(rows)
    return [
        _tbl(
            ["Cycle", "Risque", "Niveau", "Contrôle", "Conception", "Fonctionnement"],
            [
                [
                    cyc.get(c.cycle, c.cycle),
                    c.risk[:300],
                    mt.RISK_LEVELS[c.risk_level],
                    c.control[:300],
                    mt.DESIGN[c.design],
                    mt.OPERATING[c.operating],
                ]
                for c in rows
            ],
            [22, 34, 17, 34, 22, 30],
        ),
        _t(
            f"{summ['total']} contrôle(s) ; conception appréciée : {summ['design_assessed']} "
            f"(défaillante : {summ['design_deficient']}) ; fonctionnement testé : "
            f"{summ['operating_tested']} (défaillant : {summ['operating_deficient']}). "
            "Appréciations saisies par l'auditeur ; l'outil n'en tire aucune conclusion.",
            "small",
        ),
    ]


def _followup(session: Session, e: AuditEngagement) -> list[Block]:
    rows = mt.tracking(session, e)
    if not rows:
        return [_t("Aucun point d'audit communiqué à la direction : pas de suivi.")]
    def state(r: dict[str, Any]) -> str:
        label = mt.FOLLOWUP_STATUS.get(r["status"] or "", "Non suivi")
        return label + (" (en retard)" if r["overdue"] else "")

    return [
        _tbl(
            ["Point", "Risque", "Statut du suivi", "Responsable", "Échéance", "Dernière note"],
            [
                [
                    r["title"],
                    work.RISK[r["risk"]],
                    state(r),
                    r["owner"] or "—",
                    r["due_date"] or "—",
                    (next((h["note"] for h in reversed(r["history"]) if h["note"]), None) or "—")[:200],
                ]
                for r in rows
            ],
            [38, 14, 30, 24, 20, 40],
        ),
        _t(
            "Journal de suivi saisi par les intervenants au fil du temps ; il peut évoluer après la clôture "
            f"(état au {datetime.now(UTC):%d/%m/%Y}).",
            "small",
        ),
    ]


def _evidence(session: Session, org_id: str, e: AuditEngagement) -> list[Block]:
    """Taux de justification des pièces de la période et documents rattachés aux travaux de la mission."""
    cov = docs.justification(session, org_id, svc.working_threshold(e), e.date_from, e.date_to, e.currency)
    blocks: list[Block] = [
        _t(
            f"Pièces du journal sur la période : {cov['pieces']} ; justifiées : {cov['justified_pieces']} "
            f"({cov['pieces_pct'] or 'n/d'} % en nombre, {cov['amount_pct'] or 'n/d'} % en montant). "
            f"Pièces ≥ seuil de travail sans document : {cov['missing_count']}."
        )
    ]
    if cov["missing"]:
        blocks.append(
            _tbl(
                ["Pièce", "Date", "Montant", "Libellé"],
                [
                    [m["entry_id"], m["date"], _m(m["amount"]), m["description"][:80]]
                    for m in cov["missing"][:25]
                ],
                [26, 24, 34, 90],
            )
        )
    ids: list[tuple[str, str, str]] = []
    for w in session.scalars(select(AuditWorkpaper).where(AuditWorkpaper.engagement_id == e.id)):
        ids.append(("audit_workpaper", w.id, w.title))
    ids += [("audit_procedure", p.id, p.title) for p in work.procedures(session, e)]
    ids += [("audit_misstatement", m.id, m.description[:80]) for m in work.misstatements(session, e)]
    ids += [("audit_finding", f.id, f.title) for f in work.findings(session, e)]
    rows = [
        [
            title,
            docs.TARGETS[kind],
            d.original_name,
            docs.DOC_TYPES.get(d.doc_type, d.doc_type),
            lk.created_by,
        ]
        for kind, tid, title in ids
        for lk, d in docs.docs_for(session, org_id, kind, tid)
    ]
    blocks.append(
        _tbl(["Objet", "Nature", "Document", "Type", "Rattaché par"], rows, [46, 30, 44, 30, 24])
        if rows
        else _t("Aucun document rattaché aux travaux de la mission.")
    )
    blocks.append(_t(cov["note"], "small"))
    return blocks


def render(session: Session, org_id: str, e: AuditEngagement) -> bytes:
    org = get_org(session, org_id)
    st = _styles()
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=e.title[:100],
        author="FinPilot AI",
    )
    ver = versions.current_version(session, org_id)
    state = "Mission clôturée" if e.status == "closed" else "PROVISOIRE — mission ouverte"
    el: list[Any] = [
        Paragraph(_clean(f"Dossier de synthèse d'audit — {e.title}"), st["title"]),
        Paragraph(_clean(org.company_name or org.name), st["body"]),
        Paragraph(
            _clean(
                f"{state} · données V{ver.number if ver else '—'} · {datetime.now(UTC):%d/%m/%Y %H:%M} UTC"
            ),
            st["small"],
        ),
        Spacer(1, 4),
        Paragraph(_clean(DISCLAIMER), st["small"]),
    ]
    for title, blocks in sections(session, org_id, e):
        el.append(Paragraph(_clean(title), st["h2"]))
        el += _render_blocks(blocks, st)

    def footer(c: Any, _doc: Any) -> None:
        c.saveState()
        c.setFont("Helvetica", 7)
        c.drawString(
            18 * mm, 10 * mm, f"FinPilot AI - dossier d'audit - {state} - aide à l'audit, non certifié"
        )
        c.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {c.getPageNumber()}")
        c.restoreState()

    doc.build(el, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
