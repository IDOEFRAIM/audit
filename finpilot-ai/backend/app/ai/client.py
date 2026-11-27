"""Client HTTP pour un serveur compatible OpenAI (llama-server). Aucune dependance cloud.

Le client n'envoie JAMAIS de definition d'outils au modele : le modele ne peut appeler aucun outil.
Les corps de requete/reponse (donnees comptables) ne sont pas journalises.
"""

import ipaddress
import logging
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlparse

import httpx

from app.core.config import Settings

log = logging.getLogger("finpilot.ai")


class LLMError(Exception):
    code = "llm_error"


class LLMUnavailable(LLMError):
    code = "llm_unavailable"


class LLMTimeout(LLMError):
    code = "llm_timeout"


class LLMBadResponse(LLMError):
    code = "llm_bad_response"


class LLMConfigError(LLMError):
    code = "llm_config"


@dataclass(frozen=True)
class LLMStatus:
    configured_url: str
    model: str
    reachable: bool
    detail: str


class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...

    def status(self) -> LLMStatus: ...


def _is_local(host: str) -> bool:
    if host in {"localhost", "ip6-localhost"}:
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_loopback


class OpenAICompatClient:
    def __init__(self, settings: Settings) -> None:
        self.base_url = settings.llm_base_url.rstrip("/")
        self.model = settings.llm_model
        self.timeout_s = settings.llm_timeout_s
        self.max_tokens = settings.llm_max_tokens
        self.last_timings: dict[str, float] | None = None  # mesures du serveur (llama-server)
        host = urlparse(self.base_url).hostname or ""
        if not settings.llm_allow_remote and not _is_local(host):
            raise LLMConfigError(
                "LLM_BASE_URL doit pointer vers la machine locale (127.0.0.1/localhost) ; "
                "FINPILOT_LLM_ALLOW_REMOTE=true est requis pour un hote distant."
            )

    def complete(self, system: str, user: str) -> str:
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": self.max_tokens,
            "temperature": 0.2,
            "stream": False,
        }
        try:
            r = httpx.post(f"{self.base_url}/chat/completions", json=payload,
                           timeout=httpx.Timeout(self.timeout_s, connect=3.0))
            r.raise_for_status()
        except httpx.TimeoutException as exc:
            raise LLMTimeout("Le serveur LLM n'a pas répondu à temps.") from exc
        except httpx.HTTPStatusError as exc:
            log.warning("llm http status %s", exc.response.status_code)
            raise LLMUnavailable(f"Le serveur LLM a répondu {exc.response.status_code}.") from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailable("Serveur LLM injoignable.") from exc
        try:
            body = r.json()
            content = body["choices"][0]["message"]["content"]
            t = body.get("timings")  # llama-server : prompt_ms, predicted_ms, prompt_n, predicted_n
            if isinstance(t, dict):
                keys = ("prompt_n", "prompt_ms", "predicted_n", "predicted_ms")
                self.last_timings = {k: float(t[k]) for k in keys if isinstance(t.get(k), int | float)}
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMBadResponse("Réponse du serveur LLM illisible.") from exc
        if not isinstance(content, str) or not content.strip():
            raise LLMBadResponse("Réponse du serveur LLM vide.")
        return content

    def status(self) -> LLMStatus:
        try:
            r = httpx.get(f"{self.base_url}/models", timeout=httpx.Timeout(2.0))
            r.raise_for_status()
            return LLMStatus(self.base_url, self.model, True, "Serveur LLM joignable.")
        except httpx.HTTPError:
            return LLMStatus(self.base_url, self.model, False, "Serveur LLM injoignable.")
