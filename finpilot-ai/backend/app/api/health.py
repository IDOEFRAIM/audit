from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict[str, object]:
    s = get_settings()
    return {
        "status": "ok",
        "mode": "single_user_local" if s.single_user_mode else "multi_user",
        "multi_tenant_security": False,
        "llm_configured_url": s.llm_base_url,
    }
