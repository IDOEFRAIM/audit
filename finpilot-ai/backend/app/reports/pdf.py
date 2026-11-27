"""Generation du rapport PDF (reportlab). Fonctionne sans LLM.

Tous les montants viennent du moteur (Decimal) et sont formates en texte ; les graphiques utilisent
des floats UNIQUEMENT pour le dessin. Les libelles issus des fichiers importes sont echappes
(reportlab interprete un balisage dans les Paragraph).
"""

from datetime import datetime
from decimal import Decimal
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.ai.schemas import AskResponse
from app.analytics.models import AnalysisResult, Comparison, Metric
from app.core.format import fmt_decimal
from app.persistence.models import AccountingAnomaly

SEVERITY_FR = {"high": "Élevée", "medium": "Moyenne", "low": "Faible"}
MAX_ANOMALIES = 15
MAX_ACCOUNTS = 10

DISCLAIMER = (
    "Ce rapport est une aide à l'analyse produite par un moteur de calcul à partir des fichiers "
    "importés. Ce n'est ni un audit, ni une certification, ni un avis comptable, fiscal ou juridique. "
    "Les anomalies signalées sont des points à vérifier, pas des constats d'irrégularité."
)


def _clean(text: object) -> str:
    """Texte sur : remplace les caracteres hors WinAnsi usuels, echappe le balisage."""
    s = str(text).replace("−", "-").replace(" ", " ").replace(" ", " ")
    s = s.replace("→", "->").replace("’", "'").replace("Σ", "somme")
    return escape(s.encode("cp1252", errors="replace").decode("cp1252"))


def fmt_metric(m: Metric) -> str:
    if m.value is None:
        return "Données insuffisantes"
    if m.unit == "%":
        return f"{fmt_decimal(m.value)} %"
    if m.unit == "ratio":
        return fmt_decimal(m.value)
    return f"{fmt_decimal(m.value)} {m.unit}"


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=base["Title"], fontSize=20, spaceAfter=4, alignment=0),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontSize=13, spaceBefore=12, spaceAfter=4,
                             textColor=colors.HexColor("#0f172a")),
        "body": ParagraphStyle("b", parent=base["BodyText"], fontSize=9, leading=12),
        "small": ParagraphStyle("s", parent=base["BodyText"], fontSize=7.5, leading=9.5,
                                textColor=colors.HexColor("#475569")),
        "cell": ParagraphStyle("c", parent=base["BodyText"], fontSize=8, leading=10),
    }


def _table(rows: list[list[object]], widths: list[float], st: dict[str, ParagraphStyle]) -> Table:
    data = [[Paragraph(_clean(c), st["cell"]) for c in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    return t


def _series_chart(a: AnalysisResult) -> Drawing | None:
    pts = [p for p in a.series if p.revenue is not None and p.expenses is not None]
    if not pts:
        return None
    pts = pts[-12:]
    d = Drawing(170 * mm, 60 * mm)
    ch = VerticalBarChart()
    ch.x, ch.y, ch.width, ch.height = 15 * mm, 10 * mm, 145 * mm, 45 * mm
    ch.data = [[float(p.revenue or 0) for p in pts], [float(p.expenses or 0) for p in pts]]
    ch.categoryAxis.categoryNames = [p.period for p in pts]
    ch.valueAxis.valueMin = min(0.0, *(v for s in ch.data for v in s))  # axe ancre a zero
    ch.categoryAxis.labels.fontSize = 7
    ch.valueAxis.labels.fontSize = 7
    ch.bars[0].fillColor = colors.HexColor("#0f766e")
    ch.bars[1].fillColor = colors.HexColor("#b45309")
    d.add(ch)
    return d


def build_pdf(
    org_name: str, analysis: AnalysisResult, comparison: Comparison | None,
    anomalies: list[AccountingAnomaly], ai: AskResponse | None, generated_at: datetime,
) -> bytes:
    st = _styles()
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                            bottomMargin=18 * mm, title=f"Rapport FinPilot - {org_name}"[:100],
                            author="FinPilot AI")
    el: list[Any] = []
    period = (f"{analysis.periods[0]} → {analysis.periods[-1]}" if analysis.periods else "aucune période")
    el += [Paragraph("Rapport d'analyse financière", st["title"]),
           Paragraph(_clean(f"{org_name} — période analysée : {period}"), st["body"]),
           Paragraph(_clean(f"Devise : {analysis.currency or 'n/d'} · Référentiel : "
                            f"{analysis.mapping_name or 'non configuré'} · Source : "
                            f"{analysis.source or 'n/d'} · Généré le {generated_at:%d/%m/%Y %H:%M} UTC"),
                     st["small"]),
           Spacer(1, 4), Paragraph(_clean(DISCLAIMER), st["small"])]

    if analysis.no_data:
        el += [Paragraph("Synthèse", st["h2"]),
               Paragraph(_clean(analysis.message or "Aucune donnée importée."), st["body"])]
    else:
        # Synthese chiffree (aucun LLM)
        key = {m.code: m for m in analysis.metrics}  # derniere periode calculee par code
        lines = []
        for code in ("revenue", "expenses", "result", "treasury"):
            m = key.get(code)
            if m is not None:
                lines.append(f"{m.label} ({m.period}) : {fmt_metric(m)}")
        el += [Paragraph("Synthèse", st["h2"])]
        for ln in lines or ["Aucun indicateur calculable sur ces données."]:
            el.append(Paragraph(_clean("• " + ln), st["body"]))

        srows: list[list[object]] = [["Période", "Produits", "Charges", "Résultat"]]
        for p in analysis.series:
            def g(v: Decimal | None) -> str:
                return "Données insuffisantes" if v is None else fmt_decimal(v)
            srows.append([p.period, g(p.revenue), g(p.expenses), g(p.result)])
        el += [Spacer(1, 4), _table(srows, [30 * mm, 46 * mm, 46 * mm, 48 * mm], st)]

        el.append(Paragraph("Indicateurs financiers", st["h2"]))
        rows: list[list[object]] = [["Indicateur", "Période", "Valeur", "Formule / hypothèses"]]
        for m in analysis.metrics:
            detail = m.formula
            if m.status == "insufficient_data" and m.reason:
                detail += f" — Motif : {m.reason}"
            rows.append([m.label, m.period, fmt_metric(m), detail])
        el.append(_table(rows, [38 * mm, 18 * mm, 32 * mm, 82 * mm], st))

        chart = _series_chart(analysis)
        if chart is not None:
            el.append(KeepTogether([
                Paragraph("Produits (vert) et charges (orange) par période", st["h2"]), chart,
                Paragraph("Graphique de visualisation : les valeurs exactes sont celles des tableaux.",
                          st["small"])]))

        if analysis.top_accounts:
            el.append(Paragraph("Principaux comptes de résultat", st["h2"]))
            rows = [["Compte", "Libellé", "Nature", "Montant"]]
            for t in analysis.top_accounts[:MAX_ACCOUNTS]:
                rows.append([t.account_code, t.account_label or "—",
                             "Produit" if t.kind == "revenue" else "Charge",
                             f"{fmt_decimal(t.amount)} {analysis.currency or ''}"])
            el.append(_table(rows, [24 * mm, 74 * mm, 24 * mm, 48 * mm], st))

    if comparison is not None:
        el.append(Paragraph(_clean(f"Comparaison {comparison.period_a} → {comparison.period_b}"), st["h2"]))
        names = {"revenue": "Produits", "expenses": "Charges", "result": "Résultat"}
        rows = [["Agrégat", comparison.period_a, comparison.period_b, "Écart", "Écart %"]]
        for d in comparison.deltas:
            def f(v: Decimal | None) -> str:
                return "Données insuffisantes" if v is None else fmt_decimal(v)
            rows.append([names.get(d.name, d.name), f(d.value_a), f(d.value_b), f(d.delta),
                         "n/d" if d.delta_pct is None else f"{fmt_decimal(d.delta_pct)} %"])
        el.append(_table(rows, [30 * mm, 35 * mm, 35 * mm, 38 * mm, 32 * mm], st))
        el.append(Paragraph(_clean(comparison.formula), st["small"]))

    el.append(Paragraph("Anomalies et points à vérifier", st["h2"]))
    if not anomalies:
        el.append(Paragraph("Aucune anomalie ouverte (détection à lancer si elle n'a pas été exécutée).",
                            st["body"]))
    else:
        order = {"high": 0, "medium": 1, "low": 2}
        top = sorted(anomalies, key=lambda x: (order.get(x.severity, 3), x.id))[:MAX_ANOMALIES]
        rows = [["Sévérité", "Description", "Règle", "Lignes source"]]
        for an in top:
            src = ", ".join(str(n) for n in an.source_rows[:8]) or "—"
            if len(an.source_rows) > 8:
                src += f" … (+{len(an.source_rows) - 8})"
            rows.append([SEVERITY_FR.get(an.severity, an.severity), an.description, an.rule, src])
        el.append(_table(rows, [20 * mm, 90 * mm, 34 * mm, 26 * mm], st))
        if len(anomalies) > len(top):
            rest = len(anomalies) - len(top)
            el.append(Paragraph(f"{rest} autre(s) anomalie(s) non listée(s).", st["small"]))

    if ai is not None:
        el.append(Paragraph("Synthèse rédigée par l'IA locale", st["h2"]))
        el.append(Paragraph("Texte généré par un LLM local ; les chiffres cités ont été validés par le "
                            "serveur contre les faits calculés. À relire avant tout usage.", st["small"]))
        for o in ai.answer.observations:
            el.append(Paragraph(_clean(f"• {o.text} [{', '.join(o.fact_ids)}]"), st["body"]))
        for label, items in (("Interprétations", ai.answer.interpretations),
                             ("Hypothèses", ai.answer.hypotheses),
                             ("Points à vérifier", ai.answer.checks)):
            if items:
                el.append(Paragraph(f"<b>{label}</b>", st["body"]))
                el += [Paragraph(_clean("• " + i), st["body"]) for i in items]

    el.append(Paragraph("Sources, hypothèses et limites", st["h2"]))
    for b in analysis.data_quality.batches:
        el.append(Paragraph(_clean(f"• Fichier importé : {b.original_name} ({b.kind}, {b.row_count} lignes, "
                                   f"lot {b.batch_id})"), st["body"]))
    seen: set[str] = set()
    for m in analysis.metrics:
        for a in m.assumptions:
            if a not in seen:
                seen.add(a)
                el.append(Paragraph(_clean("• Hypothèse : " + a), st["body"]))
    for n in analysis.data_quality.notes:
        el.append(Paragraph(_clean("• " + n), st["body"]))
    el.append(Paragraph("• Les indicateurs « Données insuffisantes » ne sont jamais remplacés par zéro.",
                        st["body"]))
    el.append(Paragraph("• Mode mono-utilisateur local ; rapport non destiné à un usage réglementaire.",
                        st["body"]))

    def footer(c: Any, _doc: Any) -> None:
        c.saveState()
        c.setFont("Helvetica", 7)
        c.drawString(20 * mm, 10 * mm, "FinPilot AI - rapport d'aide à l'analyse, non certifié")
        c.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Page {c.getPageNumber()}")
        c.restoreState()

    doc.build(el, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
