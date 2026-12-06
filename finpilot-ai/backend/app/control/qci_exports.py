"""Exports du questionnaire de controle interne (PDF et Excel) sur les moteurs existants (reportlab, openpyxl).

Portee : global, par cycle, par domaine, par processus. Chaque export identifie la mission, la portee, la bibliotheque et les
versions des questions, l'origine des formulations (les formulations proposees par FinPilot sont identifiables), les reponses
et leur fondement, les contradictions, les informations manquantes, l'etat de revue et les limites. Aucune affirmation de
conformite normative ; aucune efficacite ; aucune note globale."""

import io
from datetime import UTC, datetime
from typing import Any

import openpyxl
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.control import qci
from app.control import qci_reference as qr
from app.imports.service import get_org
from app.persistence.control_models import IcControl
from app.persistence.knowledge_models import KnProcess
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanRisk
from app.planning import library as lib
from app.planning import xlsx_export as xl
from app.planning.pdf import _tbl
from app.reports.draft import _render_blocks
from app.reports.pdf import _clean, _styles

DISCLAIMER = (
    "Questionnaire de contrôle interne produit par FinPilot AI, outil d'aide à l'audit. Les formulations « proposées par FinPilot » "
    "sont des propositions élaborées à partir de thèmes d'un document métier ; elles ne reproduisent pas ce document, ne sont pas "
    "validées professionnellement et ne constituent pas les règles de l'entité auditée. Une réponse, même « Oui », ne démontre ni la "
    "conception, ni la mise en œuvre, ni l'efficacité d'un contrôle ; une information absente n'est pas une réponse « Non ». "
    "Aucune conformité normative n'est affirmée ; les revues sont déclaratives."
)


def _scope_label(
    session: Session, e: AuditEngagement, cycle: str | None, domain: str | None, process_id: str | None
) -> str:
    bits = []
    if cycle:
        bits.append("cycle : " + next((c["label"] for c in lib.CYCLES if c["key"] == cycle), cycle))
    if domain:
        bits.append("domaine : " + qr.meta()["domains"].get(domain, domain))
    if process_id:
        p = session.get(KnProcess, process_id)
        bits.append("processus : " + (p.title if p else process_id))
    return " · ".join(bits) or "questionnaire complet"


def _data(
    session: Session, e: AuditEngagement, cycle: str | None, domain: str | None, process_id: str | None
) -> dict[str, Any]:
    its = qci.items(session, e, cycle=cycle, domain=domain, process_id=process_id)
    risks = {r.id: r.title for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id))}
    ctrls = {c.id: c.title for c in session.scalars(select(IcControl).where(IcControl.engagement_id == e.id))}
    rows = []
    for o in its:
        a = o["answer"] or {}
        rows.append({
            "o": o, "a": a, "risks": [risks.get(r, r) for r in a.get("risk_ids", [])], "controls": [ctrls.get(c, c) for c in a.get("control_ids", [])],
            "sources": [f"{s['label']} (v{s['version']})" if s["version"] else s["label"] for s in a.get("source_refs", [])] + [f"preuve {x}" for x in a.get("evidence_ids", [])],
        })  # fmt: skip
    return {
        "rows": rows, "state": qci.dossier_state(session, e), "dash": qci.dashboard(session, e),
        "followups": qci.followups(session, e),
        "scope": _scope_label(session, e, cycle, domain, process_id), "cycle": cycle,
    }  # fmt: skip


def _val(a: dict[str, Any]) -> str:
    v = a.get("value_label") or "Non renseigné"
    return v + (f" — {a['flag_label']}" if a.get("flag_label") else "")


def render_pdf(
    session: Session,
    org_id: str,
    e: AuditEngagement,
    cycle: str | None = None,
    domain: str | None = None,
    process_id: str | None = None,
) -> bytes:
    org = get_org(session, org_id)
    d = _data(session, e, cycle, domain, process_id)
    sty = _styles()
    buf = io.BytesIO()
    st = d["state"]
    foot = f"Questionnaire de contrôle interne · {d['scope']} · bibliothèque {qr.LIBRARY_VERSION} · revue : {st['status_label']}"

    def footer(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.drawString(18 * mm, 10 * mm, _clean(foot)[:150])
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"QCI — {e.title}"[:100],
        author="FinPilot AI",
    )
    c = d["dash"]["counts"]
    el: list[Any] = [
        Spacer(1, 40),
        Paragraph(_clean("Questionnaire de contrôle interne"), sty["title"]),
        Paragraph(_clean(e.title), sty["h2"]),
        Paragraph(_clean(org.company_name or org.name), sty["body"]),
        Paragraph(_clean(f"Exercice {e.date_from} → {e.date_to} · devise {e.currency}"), sty["body"]),
        Paragraph(
            _clean(
                f"Périmètre de l'export : {d['scope']} · généré le {datetime.now(UTC):%d/%m/%Y %H:%M} UTC"
            ),
            sty["small"],
        ),
        Spacer(1, 8),
        Paragraph(_clean(DISCLAIMER), sty["small"]),
        Spacer(1, 8),
        Paragraph(_clean("1. Identification et état de revue"), sty["h2"]),
    ]
    el += _render_blocks(
        [
            _tbl(
                ["Élément", "Valeur"],
                [
                    ["Bibliothèque de questions", f"{qr.LIBRARY_VERSION} — {qr.LIBRARY_STATUS}"],
                    [
                        "Revue du questionnaire",
                        f"{st['status_label']} (version {st['version']}) — {st['reviewer'] or 'non revu'}",
                    ],
                    [
                        "Questions applicables / renseignées",
                        f"{c['applicable']} / {c['filled']} (complétude documentaire, pas une mesure d'efficacité)",
                    ],
                    [
                        "Réponses déclaratives / documentées / observées / corroborées",
                        f"{c['declared']} / {c['documented']} / {c['observed']} / {c['corroborated']}",
                    ],
                    [
                        "Contradictions ouvertes · informations manquantes · sources modifiées",
                        f"{c['open_contradictions']} · {c['with_missing_info']} · {c['source_changed']}",
                    ],
                    ["Réserves de revue", "; ".join(r["text"] for r in st["reserves"]) or "aucune"],
                ],
                [60, 110],
            ),
        ],
        sty,
    )
    el.append(Paragraph(_clean("2. Questions et réponses"), sty["h2"]))
    cur_dom = None
    pend: list[Any] = []
    for r in d["rows"]:
        o, a = r["o"], r["a"]
        if o["domain_label"] != cur_dom:
            if pend:
                el += _render_blocks(
                    [
                        _tbl(
                            [
                                "N°",
                                "Question (origine, version)",
                                "Réponse",
                                "Fondement",
                                "Observation / justification",
                                "Risques · contrôles · sources",
                            ],
                            pend,
                            [12, 50, 20, 18, 36, 38],
                        )
                    ],
                    sty,
                )
                pend = []
            cur_dom = o["domain_label"]
            el.append(Paragraph(_clean(f"{cur_dom}"), sty["h2"]))
        scope = "exclue : " + (o["scope_reason"] or "") if o["scope_state"] == "excluded" else ""
        pend.append([
            o["code"], f"{o['question']} [{o['origin_label']} · v{o['version']}{' · transversale' if o['transversal'] else ''}] {scope}", _val(a), a.get("basis_label") or "—",
            "; ".join(x for x in [a.get("observation"), a.get("justification")] if x) or "—",
            " | ".join(x for x in ["Risques : " + ", ".join(r["risks"]) if r["risks"] else "", "Contrôles : " + ", ".join(r["controls"]) if r["controls"] else "", "Sources : " + ", ".join(r["sources"]) if r["sources"] else ""] if x) or "—",
        ])  # fmt: skip
    if pend:
        el += _render_blocks(
            [
                _tbl(
                    [
                        "N°",
                        "Question (origine, version)",
                        "Réponse",
                        "Fondement",
                        "Observation / justification",
                        "Risques · contrôles · sources",
                    ],
                    pend,
                    [12, 50, 20, 18, 36, 38],
                )
            ],
            sty,
        )
    el.append(
        Paragraph(_clean("3. Contradictions, informations manquantes et changements de sources"), sty["h2"])
    )
    pts = [
        [
            r["o"]["code"],
            "Contradiction signalée" if r["a"].get("contradiction_refs") else "",
            "; ".join(r["a"].get("missing_info", [])),
            "; ".join(f"{x['state_label']} : {x['label']}" for x in r["a"].get("source_alerts", [])),
        ]
        for r in d["rows"]
        if r["a"].get("contradiction_refs") or r["a"].get("missing_info") or r["a"].get("source_alerts")
    ]
    el += _render_blocks(
        [
            _tbl(
                ["N°", "Contradiction", "Informations manquantes", "Sources modifiées"],
                pts or [["—", "Aucune", "Aucune", "Aucune"]],
                [14, 40, 60, 56],
            )
        ],
        sty,
    )
    el.append(Paragraph(_clean("4. Demandes complémentaires"), sty["h2"]))
    fu = [
        [f["kind_label"], f["title"], f["status"], (f.get("answer_snapshot") or {}).get("item_code") or "—"]
        for f in d["followups"]
    ]
    el += _render_blocks(
        [
            _tbl(
                ["Type", "Intitulé", "Statut", "Question"],
                fu or [["—", "Aucune demande", "—", "—"]],
                [44, 80, 20, 26],
            )
        ],
        sty,
    )
    el.append(Paragraph(_clean("5. Limites"), sty["h2"]))
    el += _render_blocks(
        [
            {
                "type": "bullets",
                "items": [
                    qr.GENERIC_NOTE,
                    qr.LIBRARY_STATUS,
                    d["dash"]["reading_note"],
                    "Les revues et auteurs sont déclaratifs (l'application n'authentifie pas les utilisateurs).",
                ],
            }
        ],
        sty,
    )
    doc.build(el, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def build_xlsx(
    session: Session,
    e: AuditEngagement,
    cycle: str | None = None,
    domain: str | None = None,
    process_id: str | None = None,
) -> bytes:
    d = _data(session, e, cycle, domain, process_id)
    wb = openpyxl.Workbook()
    default = wb.active
    if default is not None:
        wb.remove(default)
    st, c = d["state"], d["dash"]["counts"]
    s = xl.Sheet(wb, "Identification", ["Élément", "Valeur"], [38, 90])
    for k, v in [
        ("Mission", e.title),
        ("Exercice", f"{e.date_from} → {e.date_to}"),
        ("Périmètre de l'export", d["scope"]),
        ("Bibliothèque de questions", qr.LIBRARY_VERSION),
        ("Statut de la bibliothèque", qr.LIBRARY_STATUS),
        ("Revue du questionnaire", st["status_label"]),
        ("Version revue", st["version"]),
        ("Revu par", st["reviewer"]),
        ("Questions applicables", c["applicable"]),
        ("Questions renseignées", c["filled"]),
        ("Contradictions ouvertes", c["open_contradictions"]),
        ("Sources modifiées", c["source_changed"]),
        ("Généré le (UTC)", f"{datetime.now(UTC):%Y-%m-%d %H:%M}"),
        ("Avertissement", DISCLAIMER),
    ]:
        s.add([k, v])
    s = xl.Sheet(
        wb,
        "Questionnaire",
        [
            "N°",
            "Domaine",
            "Question",
            "Origine",
            "Version",
            "Cycles",
            "Périmètre",
            "Oui",
            "Non",
            "N-A",
            "Non renseigné",
            "État",
            "Fondement",
            "Observations",
            "Justification",
            "Risques",
            "Contrôles",
            "Sources et preuves",
            "Revue",
        ],
        [8, 24, 70, 22, 9, 22, 12, 6, 6, 6, 12, 22, 14, 40, 40, 34, 34, 44, 22],
    )
    for r in d["rows"]:
        o, a = r["o"], r["a"]
        v = a.get("value") or "not_filled"
        s.add([o["code"], o["domain_label"], o["question"], o["origin_label"], o["version"], [next((x["label"] for x in lib.CYCLES if x["key"] == k), k) for k in o["cycle_keys"]] or "Transversal", {"proposed": "Proposée", "retained": "Retenue", "excluded": "Exclue"}[o["scope_state"]],
               "X" if v == "yes" else "", "X" if v == "no" else "", "X" if v == "na" else "", "X" if v == "not_filled" else "", a.get("flag_label") or "", a.get("basis_label") or "", a.get("observation"), a.get("justification"),
               r["risks"], r["controls"], r["sources"], a.get("effective_review_label") or "Brouillon"])  # fmt: skip
    s = xl.Sheet(
        wb,
        "Contradictions et manques",
        ["N°", "Contradiction", "Informations manquantes", "Sources modifiées", "Actions"],
        [8, 30, 60, 60, 40],
    )
    for r in d["rows"]:
        a = r["a"]
        if a.get("contradiction_refs") or a.get("missing_info") or a.get("source_alerts"):
            s.add(
                [
                    r["o"]["code"],
                    "Contradiction signalée" if a.get("contradiction_refs") else "",
                    a.get("missing_info"),
                    [f"{x['state_label']} : {x['label']}" for x in a.get("source_alerts", [])],
                    "",
                ]
            )
    s = xl.Sheet(
        wb,
        "Demandes complémentaires",
        ["Type", "Intitulé", "Statut", "Question", "Détail", "Résolution"],
        [34, 60, 12, 12, 50, 40],
    )
    for f in d["followups"]:
        s.add(
            [
                f["kind_label"],
                f["title"],
                f["status"],
                (f.get("answer_snapshot") or {}).get("item_code"),
                f["detail"],
                f["resolution"],
            ]
        )
    s = xl.Sheet(
        wb,
        "Historique des réponses",
        ["N°", "Date", "Auteur", "Action", "Valeur précédente", "Fondement précédent"],
        [8, 22, 24, 18, 18, 18],
    )
    for r in d["rows"]:
        for h in r["a"].get("history", []):
            p = h.get("previous") or {}
            s.add([r["o"]["code"], h.get("at"), h.get("by"), h.get("action"), p.get("value"), p.get("basis")])
    s = xl.Sheet(wb, "Limites", ["Limite"], [150])
    for t in [
        qr.GENERIC_NOTE,
        qr.LIBRARY_STATUS,
        d["dash"]["reading_note"],
        "Les revues et auteurs sont déclaratifs (l'application n'authentifie pas les utilisateurs).",
    ]:
        s.add([t])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
