from fastapi import APIRouter

from app.core.config import get_settings

# Version candidate destinée à l'évaluation professionnelle (pas une version de production)
RELEASE = "planning-v1.0-rc1"

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict[str, object]:
    s = get_settings()
    return {
        "status": "ok",
        "mode": "single_user_local" if s.single_user_mode else "multi_user",
        "multi_tenant_security": False,
        "demo_mode": s.demo_mode,
        "release": RELEASE,
        "llm_configured_url": s.llm_base_url,
    }
