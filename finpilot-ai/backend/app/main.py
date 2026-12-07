from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.ai import router as ai_router
from app.api.analysis import router as analysis_router
from app.api.audit import router as audit_router
from app.api.audit_bank import router as audit_bank_router
from app.api.audit_method import router as audit_method_router
from app.api.audit_requests import router as audit_requests_router
from app.api.audit_versions import router as audit_versions_router
from app.api.audit_work import router as audit_work_router
from app.api.classification import router as classification_router
from app.api.control import router as control_router
from app.api.control_lotc import router as control_lotc_router
from app.api.control_lotd import router as control_lotd_router
from app.api.control_lote import router as control_lote_router
from app.api.control_lotf import router as control_lotf_router
from app.api.control_lotg import router as control_lotg_router
from app.api.control_qci import router as control_qci_router
from app.api.demo import router as demo_router
from app.api.diagnostics import router as diagnostics_router
from app.api.documents import router as documents_router
from app.api.dossiers import router as dossiers_router
from app.api.health import router as health_router
from app.api.imports import router as imports_router
from app.api.investigations import router as investigations_router
from app.api.knowledge import router as knowledge_router
from app.api.planning import router as planning_router
from app.api.reports import router as reports_router
from app.core.config import get_settings
from app.core.errors import install_error_handlers


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="FinPilot AI", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=["*"],
    )
    install_error_handlers(app)
    from app.control import evid

    evid.install()  # versions de preuves fixees par les travaux (LOT G)
    app.include_router(health_router, prefix="/api")
    app.include_router(imports_router, prefix="/api")
    app.include_router(analysis_router, prefix="/api")
    app.include_router(demo_router, prefix="/api")
    app.include_router(ai_router, prefix="/api")
    app.include_router(reports_router, prefix="/api")
    app.include_router(investigations_router, prefix="/api")
    app.include_router(dossiers_router, prefix="/api")
    app.include_router(diagnostics_router, prefix="/api")
    app.include_router(classification_router, prefix="/api")
    app.include_router(audit_router, prefix="/api")
    app.include_router(audit_work_router, prefix="/api")
    app.include_router(audit_bank_router, prefix="/api")
    app.include_router(audit_requests_router, prefix="/api")
    app.include_router(audit_versions_router, prefix="/api")
    app.include_router(audit_method_router, prefix="/api")
    app.include_router(documents_router, prefix="/api")
    app.include_router(planning_router, prefix="/api")
    app.include_router(knowledge_router, prefix="/api")
    app.include_router(control_router, prefix="/api")
    app.include_router(control_qci_router, prefix="/api")
    app.include_router(control_lotc_router, prefix="/api")
    app.include_router(control_lotd_router, prefix="/api")
    app.include_router(control_lote_router, prefix="/api")
    app.include_router(control_lotf_router, prefix="/api")
    app.include_router(control_lotg_router, prefix="/api")
    return app


app = create_app()
