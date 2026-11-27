from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.ai import service
from app.ai.client import LLMClient, LLMConfigError, LLMError, LLMStatus, OpenAICompatClient
from app.ai.schemas import AskRequest, AskResponse, StatusOut
from app.core.config import Settings, get_settings
from app.persistence.db import get_session

router = APIRouter(tags=["ai"])


class _BrokenClient:
    """Client de repli quand la configuration LLM est invalide (ex. hote non local)."""

    def __init__(self, settings: Settings, error: LLMConfigError) -> None:
        self._s, self._e = settings, error

    def complete(self, system: str, user: str) -> str:
        raise self._e

    def status(self) -> LLMStatus:
        return LLMStatus(self._s.llm_base_url, self._s.llm_model, False, str(self._e))


def get_llm_client(settings: Annotated[Settings, Depends(get_settings)]) -> LLMClient:
    try:
        return OpenAICompatClient(settings)
    except LLMConfigError as exc:
        return _BrokenClient(settings, exc)


Db = Annotated[Session, Depends(get_session)]
Llm = Annotated[LLMClient, Depends(get_llm_client)]


@router.get("/ai/status", response_model=StatusOut)
def ai_status(llm: Llm) -> StatusOut:
    try:
        s = llm.status()
    except LLMError as exc:  # pragma: no cover - defensif
        return StatusOut(configured_url="", model="", reachable=False, detail=str(exc))
    return StatusOut(configured_url=s.configured_url, model=s.model, reachable=s.reachable, detail=s.detail)


@router.post("/organizations/{org_id}/ai/ask", response_model=AskResponse)
def ask(org_id: str, body: AskRequest, db: Db, llm: Llm) -> AskResponse:
    return service.ask(db, llm, org_id, body)


@router.get("/organizations/{org_id}/ai/conversations/{conv_id}")
def conversation(org_id: str, conv_id: str, db: Db) -> dict[str, Any]:
    return service.get_conversation(db, org_id, conv_id)
