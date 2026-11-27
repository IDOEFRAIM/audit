"""Rapport editable : construction des sections (moteur), edition encadree, finalisation en PDF.

Principe : les chiffres viennent UNIQUEMENT du moteur et sont figes dans les `blocks` de chaque section
a la creation du brouillon (aucun LLM). L'utilisateur peut commenter, exclure une section ou ajouter une
section libre ; ces textes sont rendus a part, etiquetes « rediges par l'utilisateur », et ne remplacent
jamais un chiffre calcule. Un brouillon est rattache a UNE version de donnees ; si le dossier evolue, il est
signale obsolete et se revise (nouveau brouillon, commentaires reportes), il n'est pas recalcule en silence.
"""

import re
from contextlib import suppress
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any, Literal

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.models import AnalysisResult, Comparison
from app.analytics.service import analyze_org, compare_periods
from app.core.config import Settings
from app.core.errors import AppError, ConflictError, NotFoundError, ValidationFailure
from app.core.format import fmt_decimal
from app.imports.service import get_org
from app.investigation.models import InvestigationResult
from app.persistence.models import (
    AccountingAnomaly,
    AnalysisNote,
    AnalysisReport,
    AnalysisRun,
    DataVersion,
    ReportDraft,
)
from app.reports.diagnostic_section import diagnostic_section, notes_blocks
from app.reports.pdf import DISCLAIMER, SEVERITY_FR, _clean, _styles, _table, fmt_metric
from app.reports.service import reports_dir
from app.versioning import service as versions

MAX_COMMENT = 5000
MAX_FREE_SECTIONS = 20
MAX_TITLE = 200
SOURCES_KEY = "sources"
AGG_FR = {"expenses": "Charges", "revenue": "Produits", "result": "Résultat"}
VARIATION_FR = {
    "defined": "Variation calculée.",
    "reference_zero": "Variation en % non définie : la période de référence vaut zéro.",
    "period_without_movement": "Variation en % non calculée : une période est sans mouvement.",
    "not_comparable": "Périodes non comparables.",
}

Block = dict[str, Any]
Section = dict[str, Any]


def _money(v: Decimal | None) -> str:
    return "Données insuffisantes" if v is None else fmt_decimal(v)


def _pct(v: Decimal | None) -> str:
    return "n/d" if v is None else f"{fmt_decimal(v)} %"


def _text(t: str, style: str = "body") -> Block:
    return {"type": "text", "text": t, "style": style}


def _bullets(items: list[str]) -> Block:
    return {"type": "bullets", "items": items}


def _tbl(header: list[str], rows: list[list[str]], widths: list[float]) -> Block:
    return {"type": "table", "header": header, "rows": rows, "widths": widths}


def _section(
    key: str, kind: str, title: str, blocks: list[Block], *, required: bool = False, run_id: str | None = None
) -> Section:
    return {
        "key": key,
        "kind": kind,
        "title": title,
        "origin": "engine",
        "included": True,
        "required": required,
        "blocks": blocks,
        "commentary": "",
        "run_id": run_id,
    }


# ---------------------------------------------------------------- construction (moteur uniquement)


def _summary(a: AnalysisResult) -> Section:
    key = {m.code: m for m in a.metrics}
    lines = [
        f"{m.label} ({m.period}) : {fmt_metric(m)}"
        for c in ("revenue", "expenses", "result", "treasury")
        if (m := key.get(c)) is not None
    ]
    blocks: list[Block] = [_bullets(lines or ["Aucun indicateur calculable sur ces données."])]
    rows = [[p.period, _money(p.revenue), _money(p.expenses), _money(p.result)] for p in a.series]
    blocks.append(_tbl(["Période", "Produits", "Charges", "Résultat"], rows, [30, 46, 46, 48]))
    pts = [p for p in a.series if p.revenue is not None and p.expenses is not None][-12:]
    if pts:
        blocks.append(
            {
                "type": "chart",
                "categories": [p.period for p in pts],
                "series": [
                    {"name": "Produits", "values": [str(p.revenue) for p in pts]},
                    {"name": "Charges", "values": [str(p.expenses) for p in pts]},
                ],
            }
        )
        blocks.append(
            _text("Graphique de visualisation : les valeurs exactes sont celles des tableaux.", "small")
        )
    return _section("summary", "summary", "Synthèse chiffrée", blocks)


def _indicators(a: AnalysisResult) -> Section:
    rows = []
    for m in a.metrics:
        detail = m.formula + (
            f" — Motif : {m.reason}" if m.status == "insufficient_data" and m.reason else ""
        )
        rows.append([m.label, m.period, fmt_metric(m), detail])
    return _section(
        "indicators",
        "indicators",
        "Indicateurs financiers",
        [_tbl(["Indicateur", "Période", "Valeur", "Formule / hypothèses"], rows, [38, 18, 32, 82])],
    )


def _accounts(a: AnalysisResult) -> Section | None:
    if not a.top_accounts:
        return None
    rows = [
        [
            t.account_code,
            t.account_label or "—",
            "Produit" if t.kind == "revenue" else "Charge",
            f"{fmt_decimal(t.amount)} {a.currency or ''}".strip(),
        ]
        for t in a.top_accounts[:10]
    ]
    return _section(
        "accounts",
        "accounts",
        "Principaux comptes de résultat",
        [_tbl(["Compte", "Libellé", "Nature", "Montant"], rows, [24, 74, 24, 48])],
    )


def _comparison(c: Comparison) -> Section:
    rows = [
        [AGG_FR.get(d.name, d.name), _money(d.value_a), _money(d.value_b), _money(d.delta), _pct(d.delta_pct)]
        for d in c.deltas
    ]
    return _section(
        "comparison",
        "comparison",
        f"Comparaison {c.period_a} → {c.period_b}",
        [
            _tbl(["Agrégat", c.period_a, c.period_b, "Écart", "Écart %"], rows, [30, 35, 35, 38, 32]),
            _text(c.formula, "small"),
        ],
    )


def _anomalies(items: list[AccountingAnomaly]) -> Section:
    if not items:
        return _section(
            "anomalies",
            "anomalies",
            "Anomalies et points à vérifier",
            [_text("Aucune anomalie ouverte (détection à lancer si elle n'a pas été exécutée).")],
        )
    order = {"high": 0, "medium": 1, "low": 2}
    top = sorted(items, key=lambda x: (order.get(x.severity, 3), x.id))[:15]
    rows = []
    for an in top:
        src = ", ".join(str(n) for n in an.source_rows[:8]) or "—"
        if len(an.source_rows) > 8:
            src += f" … (+{len(an.source_rows) - 8})"
        rows.append([SEVERITY_FR.get(an.severity, an.severity), an.description, an.rule, src])
    blocks: list[Block] = [
        _tbl(["Sévérité", "Description", "Règle", "Lignes source"], rows, [20, 90, 34, 26])
    ]
    if len(items) > len(top):
        blocks.append(_text(f"{len(items) - len(top)} autre(s) anomalie(s) non listée(s).", "small"))
    return _section("anomalies", "anomalies", "Anomalies et points à vérifier", blocks)


def investigation_section(run: AnalysisRun) -> Section:
    r = InvestigationResult.model_validate(run.result)
    if r.status != "completed":
        raise ValidationFailure("Une enquête impossible ne peut pas figurer dans un rapport.")
    cur = r.currency or ""
    blocks: list[Block] = [
        _text(
            f"Données V{(r.data_version or {}).get('number', '?')} · règles {r.rules_version or 'n/d'}",
            "small",
        ),
        _tbl(
            ["", r.scope.period_a, r.scope.period_b, "Écart", "Écart %"],
            [
                [
                    AGG_FR[r.scope.aggregate],
                    _money(r.total_a),
                    _money(r.total_b),
                    _money(r.total_change),
                    _pct(r.total_change_pct),
                ]
            ],
            [34, 34, 34, 38, 30],
        ),
        _text(VARIATION_FR.get(r.variation_status or "", ""), "small"),
        _text(r.sign_convention, "small"),
    ]
    notes = [
        f"{d.period} : {d.state}" + (f" — {' ; '.join(d.notes)}" if d.notes else "") for d in r.diagnostics
    ]
    if notes:
        blocks += [_text("État des périodes", "bold"), _bullets(notes)]
    if r.contributions:
        rows = [
            [
                c.account_code,
                c.account_label or "—",
                _money(c.amount_a),
                _money(c.amount_b),
                _money(c.delta),
                _pct(c.share_of_change_pct),
            ]
            for c in r.contributions
        ]
        blocks += [
            _text("Contribution de chaque compte à la variation", "bold"),
            _tbl(
                ["Compte", "Libellé", r.scope.period_a, r.scope.period_b, "Contribution", "Part"],
                rows,
                [22, 46, 28, 28, 30, 16],
            ),
        ]
        if r.reconciliation is not None:
            rec = r.reconciliation
            blocks.append(
                _text(
                    f"Réconciliation : somme des contributions {_money(rec.sum_of_contributions)} {cur} "
                    f"/ écart total {_money(rec.total_change)} {cur} — "
                    + ("exacte." if rec.reconciled else f"écart résiduel {_money(rec.residual)}."),
                    "small",
                )
            )
    if r.components:
        blocks += [
            _text("Décomposition produits / charges", "bold"),
            _tbl(
                ["Composante", r.scope.period_a, r.scope.period_b, "Écart", "Effet sur le résultat"],
                [
                    [
                        c.label,
                        _money(c.amount_a),
                        _money(c.amount_b),
                        _money(c.delta),
                        _money(c.effect_on_result),
                    ]
                    for c in r.components
                ],
                [40, 30, 30, 30, 40],
            ),
        ]
    if r.rubriques:
        blocks += [
            _text("Par rubrique (libellés indicatifs, mapping non validé)", "bold"),
            _tbl(
                ["Rubrique", "Libellé", r.scope.period_a, r.scope.period_b, "Contribution", "Part"],
                [
                    [
                        x.key,
                        x.label,
                        _money(x.amount_a),
                        _money(x.amount_b),
                        _money(x.delta),
                        _pct(x.share_of_change_pct),
                    ]
                    for x in r.rubriques[:10]
                ],
                [16, 50, 28, 28, 30, 18],
            ),
        ]
    ev = [(e.account_code, e.period, ln) for e in r.evidence for ln in e.lines[:3]][:12]
    if ev:
        blocks += [
            _text("Écritures sources (extrait)", "bold"),
            _tbl(
                ["Compte", "Période", "Pièce", "Date", "Ligne", "Effet"],
                [
                    [a, p, ln.entry_id or "—", ln.entry_date or "—", str(ln.source_row), _money(ln.effect)]
                    for a, p, ln in ev
                ],
                [22, 22, 30, 28, 18, 50],
            ),
        ]
    if r.findings:
        blocks += [_text("Constats", "bold"), _bullets([f"{f.id} — {f.text}" for f in r.findings])]
    if r.related_anomalies:
        blocks += [
            _text("Anomalies rapprochées", "bold"),
            _bullets([f"{a.description} ({a.reason})" for a in r.related_anomalies]),
        ]
    if r.hypotheses:
        blocks += [
            _text("Hypothèses — non démontrées", "bold"),
            _bullets(
                [f"{h.text} (fondée sur : {h.basis} ; à vérifier : {h.verification})" for h in r.hypotheses]
            ),
        ]
    if r.missing_information:
        blocks += [
            _text("Informations manquantes", "bold"),
            _bullets([m.text for m in r.missing_information]),
        ]
    if r.suggested_checks:
        blocks += [_text("Vérifications proposées", "bold"), _bullets(r.suggested_checks)]
    if r.mapping_disclaimer:
        blocks.append(_text(r.mapping_disclaimer, "small"))
    sc = r.scope
    return _section(
        f"investigation:{sc.aggregate}:{sc.period_a}:{sc.period_b}",
        "investigation",
        f"Investigation — {run.title}",
        blocks,
        run_id=run.id,
    )


def _sources(a: AnalysisResult, v: DataVersion) -> Section:
    items = [
        f"Fichier importé : {b['original_name']} ({b['kind']}, {b['row_count']} lignes, "
        f"SHA-256 {str(b['sha256'])[:16]}…)"
        for b in v.batches
    ]
    seen: set[str] = set()
    for m in a.metrics:
        for h in m.assumptions:
            if h not in seen:
                seen.add(h)
                items.append("Hypothèse : " + h)
    items += list(a.data_quality.notes)
    items += [
        "Les indicateurs « Données insuffisantes » ne sont jamais remplacés par zéro.",
        "Mode mono-utilisateur local ; rapport non destiné à un usage réglementaire.",
        "Les commentaires de l'utilisateur ne sont ni calculés ni vérifiés par le moteur.",
    ]
    return _section(
        SOURCES_KEY, "sources", "Sources, hypothèses et limites", [_bullets(items)], required=True
    )


def build_sections(
    session: Session,
    org_id: str,
    version: DataVersion,
    *,
    source: Literal["journal", "trial_balance"] | None,
    currency: str | None,
    run_ids: list[str],
) -> list[Section]:
    analysis = analyze_org(session, org_id, source=source, currency=currency)
    if analysis.no_data:
        raise ValidationFailure(analysis.message or "Aucune donnée importée : rapport impossible.")
    out: list[Section] = [_summary(analysis), _indicators(analysis)]
    if (acc := _accounts(analysis)) is not None:
        out.append(acc)
    if len(analysis.periods) >= 2:
        with suppress(AppError):  # comparaison non possible : section simplement absente
            cmp_ = compare_periods(
                session, org_id, analysis.periods[-2], analysis.periods[-1], source=source, currency=currency
            )
            out.append(_comparison(cmp_))
    out.append(
        _anomalies(
            list(
                session.scalars(
                    select(AccountingAnomaly).where(
                        AccountingAnomaly.organization_id == org_id, AccountingAnomaly.status == "open"
                    )
                )
            )
        )
    )
    for rid in dict.fromkeys(run_ids):
        run = session.get(AnalysisRun, rid)
        if run is None or run.organization_id != org_id or run.kind not in ("investigation", "diagnostic"):
            raise NotFoundError("Investigation ou diagnostic introuvable pour ce dossier.")
        rv = session.get(DataVersion, run.data_version_id)
        if rv is None or rv.fingerprint != version.fingerprint:
            raise ConflictError(
                f"L'analyse « {run.title} » n'a pas été calculée sur la version V{version.number} "
                "des données : relancez-la depuis le dossier avant de l'inclure."
            )
        notes = list(
            session.scalars(
                select(AnalysisNote).where(AnalysisNote.run_id == run.id).order_by(AnalysisNote.created_at)
            )
        )
        if run.kind == "diagnostic":
            sec = diagnostic_section(run, notes)
        else:
            sec = investigation_section(run)
            sec["blocks"] += notes_blocks(notes)
        if all(x["key"] != sec["key"] for x in out):  # meme perimetre deja inclus : une seule section
            out.append(sec)
    out.append(_sources(analysis, version))
    return out


# ---------------------------------------------------------------- service (CRUD + finalisation)


def get_draft(session: Session, org_id: str, draft_id: str) -> ReportDraft:
    get_org(session, org_id)
    d = session.get(ReportDraft, draft_id)
    if d is None or d.organization_id != org_id:
        raise NotFoundError("Brouillon de rapport introuvable.")
    return d


def is_stale(session: Session, d: ReportDraft) -> tuple[bool, DataVersion | None]:
    cur = versions.current_version(session, d.organization_id)
    old = session.get(DataVersion, d.data_version_id)
    stale = cur is not None and old is not None and cur.fingerprint != old.fingerprint
    return stale, cur


def create_draft(
    session: Session,
    org_id: str,
    *,
    title: str | None,
    source: Literal["journal", "trial_balance"] | None,
    currency: str | None,
    run_ids: list[str],
    previous: ReportDraft | None = None,
) -> ReportDraft:
    org = get_org(session, org_id)
    if org.status == "archived":
        raise ConflictError("Dossier archivé : création de rapport refusée.")
    version = versions.current_version(session, org_id)
    if version is None:
        raise ValidationFailure("Aucune donnée dans ce dossier : rapport impossible.")
    sections = build_sections(session, org_id, version, source=source, currency=currency, run_ids=run_ids)
    if previous is not None:  # report des commentaires (jamais des chiffres) d'un brouillon precedent
        old = {s["key"]: s for s in previous.sections}
        for s in sections:
            if (o := old.get(s["key"])) is not None:
                s["commentary"] = o.get("commentary", "")
                s["included"] = bool(o.get("included", True)) or s["required"]
        free = [dict(s) for s in previous.sections if s["origin"] == "user"]
        at = next(i for i, s in enumerate(sections) if s["key"] == SOURCES_KEY)
        sections[at:at] = free
    d = ReportDraft(
        organization_id=org_id,
        data_version_id=version.id,
        title=(title or f"Rapport — {org.name}")[:MAX_TITLE],
        params={"source": source, "currency": currency, "run_ids": run_ids},
        sections=sections,
        previous_draft_id=previous.id if previous else None,
    )
    session.add(d)
    session.commit()
    return d


_KEY = re.compile(r"^[\w:\-]{1,60}$")


def update_draft(
    session: Session,
    org_id: str,
    draft_id: str,
    *,
    expected_revision: int,
    title: str | None,
    edits: dict[str, dict[str, Any]],
    add_free: list[dict[str, str]],
    remove: list[str],
) -> ReportDraft:
    d = get_draft(session, org_id, draft_id)
    if d.status == "finalized":
        raise ConflictError("Rapport finalisé : il n'est plus modifiable. Créez une révision.")
    if d.revision != expected_revision:
        raise ConflictError(
            f"Le brouillon a été modifié ailleurs (révision {d.revision}) : rechargez-le avant de modifier."
        )
    sections = [dict(s) for s in d.sections]
    by_key = {s["key"]: s for s in sections}
    for key, e in edits.items():
        s = by_key.get(key)
        if s is None:
            raise NotFoundError(f"Section inconnue : {key}")
        if "commentary" in e and e["commentary"] is not None:
            s["commentary"] = e["commentary"].strip()[:MAX_COMMENT]
        if "included" in e and e["included"] is not None:
            if not e["included"] and s["required"]:
                raise ValidationFailure("Cette section est obligatoire : sources, hypothèses et limites.")
            s["included"] = bool(e["included"])
        if "title" in e and e["title"] is not None:
            if s["origin"] != "user":
                raise ValidationFailure("Le titre d'une section calculée n'est pas modifiable.")
            s["title"] = e["title"].strip()[:MAX_TITLE]
    for key in remove:
        s = by_key.get(key)
        if s is None or s["origin"] != "user":
            raise ValidationFailure(
                "Seules les sections libres peuvent être supprimées ; une section calculée peut être exclue."
            )
        sections.remove(s)
    for f in add_free:
        if sum(1 for s in sections if s["origin"] == "user") >= MAX_FREE_SECTIONS:
            raise ValidationFailure(f"Maximum {MAX_FREE_SECTIONS} sections libres.")
        n = 1
        while any(s["key"] == f"free:{n}" for s in sections) or f"free:{n}" in by_key:
            n += 1
        at = next(i for i, s in enumerate(sections) if s["key"] == SOURCES_KEY)
        sections.insert(
            at,
            {
                "key": f"free:{n}",
                "kind": "free",
                "title": f["title"].strip()[:MAX_TITLE] or "Section",
                "origin": "user",
                "included": True,
                "required": False,
                "blocks": [],
                "commentary": f.get("text", "").strip()[:MAX_COMMENT],
                "run_id": None,
            },
        )
    d.sections = sections  # nouvelle liste : SQLAlchemy detecte le changement JSON
    if title is not None:
        d.title = title.strip()[:MAX_TITLE] or d.title
    d.revision += 1
    session.commit()
    return d


# ---------------------------------------------------------------- rendu PDF


def _chart(b: Block) -> Drawing:
    d = Drawing(170 * mm, 60 * mm)
    ch = VerticalBarChart()
    ch.x, ch.y, ch.width, ch.height = 15 * mm, 10 * mm, 145 * mm, 45 * mm
    ch.data = [[float(Decimal(v)) for v in s["values"]] for s in b["series"]]  # dessin uniquement
    ch.categoryAxis.categoryNames = b["categories"]
    ch.valueAxis.valueMin = min(0.0, *(v for s in ch.data for v in s))  # axe ancre a zero
    ch.categoryAxis.labels.fontSize = 7
    ch.valueAxis.labels.fontSize = 7
    for bar, col in zip(ch.bars, ("#0f766e", "#b45309"), strict=False):
        bar.fillColor = colors.HexColor(col)
    d.add(ch)
    return d


def _render_blocks(blocks: list[Block], st: Any) -> list[Any]:
    el: list[Any] = []
    for b in blocks:
        t = b["type"]
        if t == "text":
            if b["text"]:
                txt = f"<b>{_clean(b['text'])}</b>" if b["style"] == "bold" else _clean(b["text"])
                el.append(Paragraph(txt, st["small" if b["style"] == "small" else "body"]))
        elif t == "bullets":
            el += [Paragraph(_clean("• " + i), st["body"]) for i in b["items"]]
        elif t == "table":
            el += [Spacer(1, 3), _table([b["header"], *b["rows"]], [w * mm for w in b["widths"]], st)]
        elif t == "chart":
            el.append(KeepTogether([_chart(b)]))
    return el


def render_pdf(
    session: Session,
    d: ReportDraft,
    *,
    final: bool,
    stale: bool,
    current: DataVersion | None,
    generated_at: datetime,
) -> bytes:
    org = get_org(session, d.organization_id)
    v = session.get(DataVersion, d.data_version_id)
    assert v is not None
    st = _styles()
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=d.title[:100],
        author="FinPilot AI",
    )
    state = "Version finale" if final else "BROUILLON — non finalisé, ne pas diffuser"
    el: list[Any] = [
        Paragraph(_clean(d.title), st["title"]),
        Paragraph(
            _clean(
                f"{org.company_name or org.name} — périodes : "
                f"{(v.periods[0] + ' → ' + v.periods[-1]) if v.periods else 'n/d'}"
            ),
            st["body"],
        ),
        Paragraph(
            _clean(
                f"Données V{v.number} (empreinte {v.fingerprint[:12]}) · règles {v.rules_version} · "
                f"devises : {', '.join(v.currencies) or 'n/d'} · {state} · "
                f"{generated_at:%d/%m/%Y %H:%M} UTC · révision {d.revision}"
            ),
            st["small"],
        ),
    ]
    if stale and current is not None:
        el.append(
            Paragraph(
                _clean(
                    f"ATTENTION : les données du dossier ont évolué depuis ce rapport "
                    f"(version actuelle V{current.number}). "
                    f"Les chiffres ci-dessous correspondent à la version V{v.number}."
                ),
                st["body"],
            )
        )
    el += [Spacer(1, 4), Paragraph(_clean(DISCLAIMER), st["small"])]
    for s in d.sections:
        if not s["included"]:
            continue
        el.append(Paragraph(_clean(s["title"]), st["h2"]))
        el += _render_blocks(s["blocks"], st)
        if s["commentary"].strip():
            el.append(Spacer(1, 3))
            el.append(
                Paragraph(
                    "<i>Commentaire rédigé par l'utilisateur (non calculé par le moteur)</i>", st["small"]
                )
            )
            el += [Paragraph(_clean(par), st["body"]) for par in s["commentary"].split("\n") if par.strip()]

    def footer(c: Any, _doc: Any) -> None:
        c.saveState()
        c.setFont("Helvetica", 7)
        c.drawString(
            20 * mm,
            10 * mm,
            f"FinPilot AI - données V{v.number} - "
            + ("rapport final" if final else "BROUILLON")
            + " - aide à l'analyse, non certifié",
        )
        c.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Page {c.getPageNumber()}")
        c.restoreState()

    doc.build(el, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def preview_pdf(session: Session, org_id: str, draft_id: str) -> bytes:
    d = get_draft(session, org_id, draft_id)
    stale, cur = is_stale(session, d)
    session.commit()  # current_version peut creer la V1 d'un dossier ancien : on ferme la transaction
    return render_pdf(
        session,
        d,
        final=d.status == "finalized",
        stale=stale,
        current=cur,
        generated_at=d.finalized_at or datetime.now(UTC),
    )


def finalize(
    session: Session,
    settings: Settings,
    org_id: str,
    draft_id: str,
    *,
    expected_revision: int,
    accept_stale: bool,
) -> ReportDraft:
    d = get_draft(session, org_id, draft_id)
    if d.status == "finalized":
        raise ConflictError("Ce rapport est déjà finalisé.")
    if d.revision != expected_revision:
        raise ConflictError(f"Le brouillon a été modifié ailleurs (révision {d.revision}) : rechargez-le.")
    stale, cur = is_stale(session, d)
    if stale and not accept_stale:
        raise ConflictError(
            "Les données du dossier ont changé depuis ce brouillon. Créez une révision sur les "
            "données actuelles, ou confirmez explicitement l'émission sur l'ancienne version."
        )
    if not any(s["included"] for s in d.sections):
        raise ValidationFailure("Aucune section incluse.")
    now = datetime.now(UTC)
    pdf = render_pdf(session, d, final=True, stale=stale, current=cur, generated_at=now)
    v = session.get(DataVersion, d.data_version_id)
    assert v is not None
    rep = AnalysisReport(
        organization_id=org_id,
        ai_summary_included=False,
        data_version_id=v.id,
        period=(f"{v.periods[0]}..{v.periods[-1]}" if v.periods else "n/d"),
        pdf_path="",
    )
    session.add(rep)
    session.flush()
    name = f"{rep.id}.pdf"
    (reports_dir(settings) / name).write_bytes(pdf)
    rep.pdf_path = name
    d.status, d.finalized_at, d.report_id, d.stale_at_finalization = "finalized", now, rep.id, stale
    d.revision += 1
    session.commit()
    return d


def revise(session: Session, org_id: str, draft_id: str) -> ReportDraft:
    """Nouveau brouillon sur les donnees ACTUELLES : chiffres recalcules par le moteur, commentaires et
    sections libres reportes. Le brouillon d'origine (et son PDF final) restent intacts."""
    d = get_draft(session, org_id, draft_id)
    run_ids: list[str] = []
    for rid in d.params.get("run_ids", []):
        old = session.get(AnalysisRun, rid)
        if old is None:
            continue
        cur = versions.current_version(session, org_id)
        if cur is not None and old.data_version_id != cur.id:
            from app.diagnostic.models import DiagnosticScope
            from app.diagnostic.service import diagnose_recorded
            from app.investigation.models import InvestigationScope
            from app.investigation.service import investigate_recorded

            new_run: str | None
            if old.kind == "diagnostic":
                new_run = diagnose_recorded(
                    session,
                    org_id,
                    DiagnosticScope.model_validate({**old.params, "version_id": None}),
                    previous_run_id=old.id,
                ).run_id
            else:
                new_run = investigate_recorded(
                    session,
                    org_id,
                    InvestigationScope.model_validate({**old.params, "version_id": None}),
                    previous_run_id=old.id,
                ).run_id
            if new_run is None:  # analyse devenue impossible : on ne l'inclut pas, la note la signale
                continue
            run_ids.append(new_run)
        else:
            run_ids.append(rid)
    new = create_draft(
        session,
        org_id,
        title=d.title,
        source=d.params.get("source"),
        currency=d.params.get("currency"),
        run_ids=run_ids,
        previous=d,
    )
    dropped = len(d.params.get("run_ids", [])) - len(run_ids)
    if dropped:
        new.params = {**new.params, "dropped_investigations": dropped}
        session.commit()
    return new
