"""Orchestration : analyse + comparaison + anomalies (+ resume IA valide optionnel) -> PDF stocke."""

import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import service as ai_service
from app.ai.client import LLMClient
from app.ai.schemas import AskRequest, AskResponse
from app.analytics.models import Comparison
from app.analytics.service import analyze_org, compare_periods
from app.core.config import Settings
from app.core.errors import AppError, NotFoundError
from app.imports.service import get_org
from app.persistence.models import AccountingAnomaly, AnalysisReport
from app.reports.pdf import build_pdf
from app.versioning import service as versions

log = logging.getLogger("finpilot.reports")
AI_QUESTION = "Fais une synthèse générale de la situation financière et des points à vérifier."


def reports_dir(settings: Settings) -> Path:
    d = settings.data_dir / "reports"
    d.mkdir(parents=True, exist_ok=True)
    return d


def generate(
    session: Session, settings: Settings, llm: LLMClient, org_id: str, *,
    source: Literal["journal", "trial_balance"] | None = None, currency: str | None = None,
    include_ai_summary: bool = False,
) -> tuple[AnalysisReport, str | None]:
    """Retourne (rapport, motif si le resume IA demande n'a pas ete inclus)."""
    org = get_org(session, org_id)
    analysis = analyze_org(session, org_id, source=source, currency=currency)

    comparison: Comparison | None = None
    if len(analysis.periods) >= 2:
        try:
            comparison = compare_periods(session, org_id, analysis.periods[-2], analysis.periods[-1],
                                         source=source, currency=currency)
        except AppError as exc:
            log.info("comparaison omise du rapport : %s", exc.message)

    anomalies = list(session.scalars(select(AccountingAnomaly).where(
        AccountingAnomaly.organization_id == org_id, AccountingAnomaly.status == "open")))

    ai: AskResponse | None = None
    ai_skip: str | None = None
    if include_ai_summary:
        if analysis.no_data:
            ai_skip = "Aucune donnée : résumé IA non généré."
        else:
            resp = ai_service.ask(session, llm, org_id, AskRequest(
                question=AI_QUESTION, use_llm=True, currency=currency, source=source))
            if resp.mode == "llm":  # seule une reponse validee par le serveur est incluse
                ai = resp
            else:
                ai_skip = ("Résumé IA non inclus : " + (resp.fallback_message or
                           "réponse non validée") + " Le rapport reste complet sans lui.")

    now = datetime.now(UTC)
    pdf = build_pdf(org.name, analysis, comparison, anomalies, ai, now)

    version = versions.current_version(session, org_id)
    rep = AnalysisReport(
        organization_id=org_id, ai_summary_included=ai is not None,
        data_version_id=version.id if version else None,
        period=(f"{analysis.periods[0]}..{analysis.periods[-1]}" if analysis.periods else "n/d"),
        pdf_path="")
    session.add(rep)
    session.flush()  # id genere ; nom de fichier = id (jamais derive d'une entree utilisateur)
    name = f"{rep.id}.pdf"
    (reports_dir(settings) / name).write_bytes(pdf)
    rep.pdf_path = name
    session.commit()
    return rep, ai_skip


def pdf_file(session: Session, settings: Settings, org_id: str, report_id: str) -> Path:
    get_org(session, org_id)
    rep = session.get(AnalysisReport, report_id)
    if rep is None or rep.organization_id != org_id:
        raise NotFoundError("Rapport introuvable.")
    base = reports_dir(settings).resolve()
    path = (base / rep.pdf_path).resolve()
    if path.parent != base or not path.is_file():  # garde anti path traversal
        raise NotFoundError("Fichier du rapport introuvable.")
    return path
