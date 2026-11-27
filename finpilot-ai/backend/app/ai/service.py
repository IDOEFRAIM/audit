"""Orchestration de l'analyste IA :
 1 comprendre la question (+ memoire minimale) -> 2 plan d'outils (deterministe) -> 3 outils autorises
 -> 4 faits -> 5 contexte -> 6 LLM (explication, facultative) -> 7 validation -> 8 sources et limites.
Toute defaillance (LLM absent, lent, occupe, invalide, chiffres non justifies) bascule sur la synthese
deterministe : l'application reste utilisable sans LLM."""

import hashlib
import logging
import threading
import time
import uuid
from collections import OrderedDict
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.client import LLMClient, LLMError
from app.ai.facts import Fact, FactBook
from app.ai.fallback import Draft, build_deterministic
from app.ai.planner import Plan, make_plan
from app.ai.prompt import PROMPT_VERSION, build_messages
from app.ai.schemas import AnswerContext, AnswerOut, AskRequest, AskResponse, ToolTrace
from app.ai.state import ConversationState, LastInvestigation, load_state
from app.ai.tools import AnomalyRecord, ToolContext, run_tool
from app.ai.validate import RejectedAnswer, parse_answer, validate_answer
from app.analytics.service import analyze_org, compare_periods
from app.core.errors import AppError, NotFoundError
from app.imports.service import get_org
from app.investigation.models import InvestigationResult, InvestigationScope
from app.investigation.service import investigate
from app.persistence.models import AccountingAnomaly, AIConversation, AnalysisRun
from app.versioning import service as versions

log = logging.getLogger("finpilot.ai")

FALLBACK_MESSAGES = {
    "llm_disabled": "Réponse déterministe demandée : l'IA locale n'a pas été sollicitée.",
    "llm_unavailable": "Le serveur LLM local est indisponible : synthèse déterministe affichée.",
    "llm_timeout": "Le LLM local a mis trop de temps à répondre : synthèse déterministe affichée.",
    "llm_busy": "Une autre rédaction IA est déjà en cours : synthèse déterministe affichée "
                "(réessayez ensuite).",
    "llm_bad_response": "La réponse du LLM local était inexploitable : synthèse déterministe affichée.",
    "llm_config": "La configuration du LLM est invalide : synthèse déterministe affichée.",
    "invalid_structure": "La réponse de l'IA n'avait pas la structure attendue : synthèse déterministe "
                         "affichée.",
    "unknown_fact": "L'IA a cité des faits inexistants : réponse rejetée, synthèse déterministe affichée.",
    "numeric_validation_failed": "L'IA a produit des chiffres non justifiés par les calculs : réponse "
                                 "rejetée, synthèse déterministe affichée.",
    "unsupported_reference": "L'IA a cité une référence réglementaire non fournie par les données : réponse "
                             "rejetée, synthèse déterministe affichée.",
    "no_data": "Aucune donnée importée.",
    "out_of_scope": "Question hors périmètre (fiscalité, réglementation, audit).",
}
BASE_LIMITS = [
    "Tous les chiffres proviennent des calculs du serveur à partir des données importées.",
    "Cette analyse ne constitue ni un audit, ni une certification des comptes, ni un avis professionnel.",
    "Contexte mémorisé entre les questions : périodes, sujet et comptes uniquement ; il est écarté si "
    "les données importées changent.",
]
VARIATION_INTENTS = {"expense_increase", "result_change", "revenue_change", "account_detail"}

# Une seule rédaction LLM à la fois (llama-server a un seul emplacement de calcul) : une seconde demande
# n'attend pas derrière une rédaction de plusieurs minutes, elle reçoit immédiatement la synthèse.
_LLM_LOCK = threading.Lock()
# Cache de rédactions DÉJÀ VALIDÉES, clé = organisation + empreinte des données + prompt exact : toute
# modification des données ou des faits change la clé (aucune réponse périmée).
_CACHE: OrderedDict[str, Draft] = OrderedDict()
CACHE_MAX = 32


def clear_cache() -> None:
    _CACHE.clear()


def _anomaly_records(session: Session, org_id: str) -> list[AnomalyRecord]:
    rows = session.scalars(select(AccountingAnomaly).where(
        AccountingAnomaly.organization_id == org_id,
        AccountingAnomaly.batch_id.in_(versions.active_batch_ids(session, org_id))))
    return [AnomalyRecord(r.id, r.kind, r.severity, r.rule, dict(r.observed or {}),
                          list(r.source_rows or []), r.status) for r in rows]


def _sources(draft: Draft, facts: list[Fact]) -> list[Fact]:
    by_id = {f.id: f for f in facts}
    seen: list[str] = []
    for c in draft.observations:
        for i in c.fact_ids:
            if i in by_id and i not in seen:
                seen.append(i)
    return [by_id[i] for i in seen]


def _get_conversation(session: Session, org_id: str, conv_id: str | None) -> AIConversation:
    if conv_id:
        conv = session.get(AIConversation, conv_id)
        if conv is None or conv.organization_id != org_id:  # isolation des organisations
            raise NotFoundError("Conversation introuvable.")
        return conv
    conv = AIConversation(organization_id=org_id, messages=[])
    session.add(conv)
    session.flush()
    return conv


def _ms(start: float) -> int:
    return round((time.perf_counter() - start) * 1000)


def _next_state(plan: Plan, prev: ConversationState | None, fp: str, facts: list[Fact],
                inv: InvestigationResult | None, req: AskRequest) -> ConversationState:
    """Etat memorise apres ce tour. Les sujets sans periode/agregat (ex. anomalies) conservent le
    contexte precedent."""
    accounts = list(prev.accounts) if prev else []
    last = prev.last_investigation if prev else None
    open_q = list(prev.open_questions) if prev else []
    if inv is not None:
        last = LastInvestigation(
            aggregate=inv.scope.aggregate, period_a=inv.scope.period_a, period_b=inv.scope.period_b,
            status=inv.status, total_change=None if inv.total_change is None else str(inv.total_change),
            top_accounts=[c.account_code for c in inv.contributions if c.delta != 0][:5])
        accounts = last.top_accounts
        open_q = [f.text for f in inv.findings if f.kind == "data_state" and f.severity == "attention"]
        if inv.status == "completed":
            open_q.append("Cause économique de la variation non établie : à confirmer sur pièces.")
    return ConversationState(
        fingerprint=fp, topic=plan.intent, aggregate=plan.aggregate or (prev.aggregate if prev else None),
        period_a=plan.period_a or (prev.period_a if prev else None),
        period_b=plan.period_b or (prev.period_b if prev else None),
        currency=req.currency or (prev.currency if prev else None),
        source=req.source or (prev.source if prev else None), accounts=accounts, last_investigation=last,
        fact_sources=sorted({f.source for f in facts})[:20], open_questions=open_q[:5])


def _enrich_deterministic(draft: Draft, inv: InvestigationResult | None, focus: str | None) -> None:
    """Complete la synthese deterministe avec les hypotheses et verifications de l'enquete. Pour le
    detail d'un compte, seules les verifications de CE compte (et les generales) sont gardees."""
    if inv is None or inv.status != "completed":
        return
    hyps = inv.hypotheses[:1] if focus else inv.hypotheses[:2]
    draft.hypotheses = [f"Hypothèse non démontrée : {h.text}" for h in hyps] or draft.hypotheses
    extra = [c for c in inv.suggested_checks if not focus or focus in c or "compte" not in c.lower()]
    draft.checks = (draft.checks[:1] + extra)[:5]


def ask(session: Session, llm: LLMClient, org_id: str, req: AskRequest) -> AskResponse:
    t_start = time.perf_counter()
    get_org(session, org_id)
    conv = _get_conversation(session, org_id, req.conversation_id)
    version = versions.current_version(session, org_id)  # version des donnees utilisee (None si vide)
    fp = version.fingerprint if version else "empty"
    state, invalidated = load_state(conv.state, fp)
    analysis = analyze_org(session, org_id, source=req.source, currency=req.currency)  # peut lever 422
    plan = make_plan(req.question, analysis.periods, state)
    book = FactBook()
    traces: list[ToolTrace] = []
    notes = list(plan.notes)
    reason: str | None = None
    draft: Draft | None = None
    mode = "deterministic"
    ctx: ToolContext | None = None

    if analysis.no_data:
        reason = "no_data"
    elif plan.intent == "out_of_scope":
        reason = "out_of_scope"
    else:
        def _compare(a: str, b: str) -> Any:
            return compare_periods(session, org_id, a, b, source=req.source, currency=req.currency)

        def _investigate(aggregate: str, a: str, b: str) -> InvestigationResult:
            return investigate(session, org_id, InvestigationScope(
                aggregate=aggregate, period_a=a, period_b=b, source=req.source,
                currency=req.currency))

        ctx = ToolContext(analysis, _anomaly_records(session, org_id), _compare, book, _investigate)
        for step in plan.steps:
            try:
                run_tool(ctx, step.tool, step.args)
                traces.append(ToolTrace(name=step.tool, args=step.args))
            except AppError as exc:  # ex. periode absente : on le signale, on ne l'invente pas
                notes.append(f"Outil {step.tool} indisponible : {exc.message}")
    inv = ctx.investigation if ctx else None
    t_prep = _ms(t_start)

    facts = book.facts
    t_llm = t_val = 0
    cache_hit = False
    server_timings: dict[str, float] | None = None
    if reason is None:
        if not facts:
            reason = "no_data"
        elif not req.use_llm:
            reason = "llm_disabled"
        else:
            system, user = build_messages(req.question, facts)
            # Cle : dossier + EMPREINTE des donnees et des regles + modele + version des instructions +
            # parametres + prompt exact (qui contient la question et les faits). Une redaction produite sur
            # une ancienne version des donnees ne peut donc jamais etre servie pour la version courante.
            model = str(getattr(llm, "model", ""))
            raw_key = f"{org_id}|{fp}|{model}|{PROMPT_VERSION}|{req.source}|{req.currency}|{system}|{user}"
            key = hashlib.sha256(raw_key.encode()).hexdigest()
            cached = _CACHE.get(key)
            if cached is not None:
                _CACHE.move_to_end(key)
                draft, mode, cache_hit = cached, "llm", True
            elif not _LLM_LOCK.acquire(blocking=False):
                reason = "llm_busy"
            else:
                # Ferme la transaction AVANT l'appel (potentiellement de plusieurs minutes) : sinon SQLite
                # garde son verrou et toute autre requete d'ecriture echoue ("database is locked").
                t0 = t1 = time.perf_counter()
                try:
                    session.commit()  # dans le try : le verrou est TOUJOURS libere, meme si le commit echoue
                    t0 = time.perf_counter()
                    raw = llm.complete(system, user)
                    t_llm = _ms(t0)
                    server_timings = getattr(llm, "last_timings", None)
                    t1 = time.perf_counter()
                    parsed = parse_answer(raw)
                    validate_answer(parsed, facts)
                    t_val = _ms(t1)
                    draft = Draft(parsed.observations, parsed.interpretations, parsed.hypotheses,
                                  parsed.checks)
                    mode = "llm"
                    try:
                        _CACHE[key] = draft
                        while len(_CACHE) > CACHE_MAX:
                            _CACHE.popitem(last=False)
                    except Exception:  # un incident de cache ne doit jamais faire echouer la reponse
                        log.warning("cache LLM indisponible", exc_info=True)
                except LLMError as exc:
                    t_llm = _ms(t0)
                    reason = exc.code
                except RejectedAnswer as exc:
                    t_val = _ms(t1)
                    reason = exc.code
                    log.info("reponse LLM rejetee : %s", exc.code)
                except ValidationError:
                    reason = "invalid_structure"
                finally:
                    _LLM_LOCK.release()

    if draft is None:
        draft = build_deterministic(plan.intent, facts, no_data=reason == "no_data")
        _enrich_deterministic(draft, inv, plan.focus_account)

    limits = list(BASE_LIMITS) + notes
    if invalidated:
        limits.append("Les données importées ont changé depuis le message précédent : le contexte mémorisé "
                      "(périodes, comptes) a été écarté.")
    if analysis.source:
        limits.append(f"Source des données : {'journal' if analysis.source == 'journal' else 'balance'}"
                      f" ; référentiel {analysis.mapping_name}.")
    if analysis.mapping_disclaimer and plan.intent in VARIATION_INTENTS:
        limits.append(analysis.mapping_disclaimer)
    if mode == "llm":
        limits.append("Texte rédigé par un LLM local ; chiffres et faits cités validés par le serveur.")

    new_state = _next_state(plan, state, fp, facts, inv, req)
    resp = AskResponse(
        conversation_id=conv.id, question=req.question, intent=plan.intent, mode=mode,
        fallback_reason=reason, fallback_message=FALLBACK_MESSAGES.get(reason) if reason else None,
        answer=AnswerOut(observations=draft.observations, interpretations=draft.interpretations,
                         hypotheses=draft.hypotheses, checks=draft.checks,
                         sources=_sources(draft, facts)),
        limits=limits, tools_called=traces, generated_at=datetime.now(UTC),
        context=AnswerContext(
            aggregate=new_state.aggregate, period_a=new_state.period_a, period_b=new_state.period_b,
            accounts=new_state.accounts, follow_up=plan.follow_up, invalidated=invalidated,
            open_questions=new_state.open_questions),
        cache_hit=cache_hit, llm_server_timings=server_timings,
        data_version=versions.version_ref(version) if version else None,
        timings_ms={"preparation": t_prep, "llm": t_llm, "validation": t_val, "total": _ms(t_start)})
    if version is not None and reason != "no_data":
        run_id = uuid.uuid4().hex
        resp.run_id = run_id
        session.add(AnalysisRun(
            id=run_id, organization_id=org_id, data_version_id=version.id, kind="ai_answer",
            title=req.question[:300],
            params={"question": req.question, "source": req.source, "currency": req.currency,
                    "intent": plan.intent, "mode": mode},
            result=resp.model_dump(mode="json"), engine_version=versions.ENGINE_RULES_VERSION,
            conversation_id=conv.id))
    conv.messages = [*conv.messages,
                     {"role": "user", "content": req.question, "at": resp.generated_at.isoformat()},
                     {"role": "assistant", "response": resp.model_dump(mode="json")}]
    conv.state = new_state.model_dump(mode="json")
    session.commit()
    return resp


def get_conversation(session: Session, org_id: str, conv_id: str) -> dict[str, Any]:
    get_org(session, org_id)
    conv = _get_conversation(session, org_id, conv_id)
    return {"id": conv.id, "messages": conv.messages, "state": conv.state}
