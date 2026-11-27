from datetime import datetime
from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

from app.ai.facts import Fact


class Claim(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    fact_ids: list[str] = Field(min_length=1, max_length=8)


class LLMAnswer(BaseModel):
    """Structure exigee du modele. Les champs inconnus (ex. tool_calls) sont ignores."""

    model_config = ConfigDict(extra="ignore")
    observations: list[Claim] = Field(default_factory=list, max_length=5)
    interpretations: list[str] = Field(default_factory=list, max_length=3)
    hypotheses: list[str] = Field(default_factory=list, max_length=3)
    checks: list[str] = Field(
        default_factory=list, max_length=4, validation_alias=AliasChoices("checks", "points_a_verifier")
    )


class AnswerOut(BaseModel):
    observations: list[Claim]
    interpretations: list[str]
    hypotheses: list[str]
    checks: list[str]
    sources: list[Fact]


class ToolTrace(BaseModel):
    name: str
    args: dict[str, object]


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    use_llm: bool = True
    conversation_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")
    source: Literal["journal", "trial_balance"] | None = None


class AnswerContext(BaseModel):
    """Contexte memorise et utilise pour cette reponse (transparence : rien de cache a l'utilisateur)."""

    aggregate: str | None = None
    period_a: str | None = None
    period_b: str | None = None
    accounts: list[str] = []
    follow_up: bool = False  # question resolue grace au contexte precedent
    invalidated: bool = False  # contexte precedent ecarte car les donnees ont change
    open_questions: list[str] = []


class AskResponse(BaseModel):
    conversation_id: str
    question: str
    intent: str
    mode: Literal["llm", "deterministic"]
    fallback_reason: str | None
    fallback_message: str | None
    answer: AnswerOut
    limits: list[str]
    tools_called: list[ToolTrace]
    generated_at: datetime
    context: AnswerContext = AnswerContext()
    cache_hit: bool = False
    # Temps mesures (ms) : preparation (analyse+outils), llm (appel complet), validation, total.
    timings_ms: dict[str, int] = {}
    # Mesures du serveur llama.cpp quand disponibles : prompt_n, prompt_ms, predicted_n, predicted_ms.
    llm_server_timings: dict[str, float] | None = None
    # Provenance : version des donnees sur laquelle cette reponse a ete calculee (jamais une autre).
    data_version: dict[str, object] | None = None
    run_id: str | None = None


class StatusOut(BaseModel):
    configured_url: str
    model: str
    reachable: bool
    detail: str
