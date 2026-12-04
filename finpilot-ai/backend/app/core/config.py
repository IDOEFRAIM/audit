"""Configuration applicative (variables d'environnement, prefixe FINPILOT_)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FINPILOT_", env_file=".env", extra="ignore")

    # Mode mono-utilisateur local : AUCUNE securite multi-tenant de production.
    single_user_mode: bool = True
    # Environnement de DÉMONSTRATION isolé : données fictives uniquement (FINPILOT_DEMO_MODE=true)
    demo_mode: bool = False
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"])

    data_dir: Path = BACKEND_ROOT / "data"
    database_url: str | None = None  # defaut : sqlite dans data_dir
    max_upload_mb: int = 20
    fixtures_dir: Path = BACKEND_ROOT.parent / "fixtures"

    # LLM local (llama-server, API compatible OpenAI). Optionnel.
    llm_base_url: str = "http://127.0.0.1:8080/v1"
    llm_model: str = "qwen3-8b-q4_k_m"
    llm_timeout_s: float = 120.0
    llm_max_tokens: int = 400
    # Par defaut le LLM doit etre local (boucle locale) : aucune donnee comptable vers un cloud.
    llm_allow_remote: bool = False

    @property
    def sqlite_url(self) -> str:
        return self.database_url or f"sqlite:///{(self.data_dir / 'finpilot.db').as_posix()}"

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"


@lru_cache
def get_settings() -> Settings:
    return Settings()
