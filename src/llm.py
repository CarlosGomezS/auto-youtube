"""Adaptadores de modelo de lenguaje: Gemini (gratis, por defecto) y Claude (de pago, opcional)."""
from __future__ import annotations

import logging
import re
import time
from typing import Any, Protocol

from .config import require_env

log = logging.getLogger("llm")


class LLMError(RuntimeError):
    """El modelo no ha dado una respuesta utilizable."""


class LLMRefusal(LLMError):
    """El modelo se niega a tratar el tema."""


class LLMUnavailable(LLMError):
    """Ningún modelo responde o se ha agotado la cuota: no sirve de nada probar otro tema."""


class LLM(Protocol):
    def ask(self, system: str, messages: list[dict[str, str]], schema: dict[str, Any]) -> str:
        """Devuelve un texto JSON que sigue `schema`. Los mensajes usan los roles user y assistant."""


class GeminiLLM:
    """Cada modelo tiene su propio cupo gratuito: si uno falla o se agota, se pasa al siguiente."""

    REFUSALS = {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"}

    def __init__(self, opts: dict[str, Any], client: Any | None = None, sleep: Any = time.sleep,
                 rounds: int = 6):
        from google import genai
        self.models, self.max_tokens, self.sleep = list(opts["gemini_models"]), opts["max_tokens"], sleep
        self.rounds = rounds
        self.client = client or genai.Client(api_key=require_env("GEMINI_API_KEY"),
                                             http_options=genai.types.HttpOptions(timeout=240_000))

    def ask(self, system: str, messages: list[dict[str, str]], schema: dict[str, Any]) -> str:
        from google.genai import types
        contents = [types.Content(role="model" if m["role"] == "assistant" else "user",
                                  parts=[types.Part(text=m["content"])]) for m in messages]
        config = types.GenerateContentConfig(system_instruction=system, response_mime_type="application/json",
                                             response_json_schema=schema, max_output_tokens=self.max_tokens)
        return self._generate(contents, config)

    def look(self, system: str, parts: list[str | bytes], schema: dict[str, Any]) -> str:
        """Igual que `ask`, con textos e imágenes JPEG intercalados."""
        from google.genai import types
        content = types.Content(role="user", parts=[types.Part(text=p) if isinstance(p, str) else
                                                    types.Part.from_bytes(data=p, mime_type="image/jpeg") for p in parts])
        return self._generate([content], types.GenerateContentConfig(
            system_instruction=system, response_mime_type="application/json", response_json_schema=schema,
            max_output_tokens=self.max_tokens, media_resolution=types.MediaResolution.MEDIA_RESOLUTION_LOW))

    def _generate(self, contents: list[Any], config: Any) -> str:
        import httpx2
        from google.genai import errors
        for turn in range(self.rounds):
            for model in list(self.models):
                try:
                    return self._read(self.client.models.generate_content(model=model, contents=contents, config=config))
                except errors.APIError as exc:
                    if exc.code in (401, 403) or "API key" in str(exc):
                        raise LLMUnavailable("Gemini rechaza GEMINI_API_KEY: revisa el secreto") from exc
                    if exc.code == 400:
                        raise LLMError(f"Gemini rechaza la petición: {exc}") from exc
                    limit = re.findall(r"quota(?:Id|Value)'?\"?: ['\"]?([\w-]+)", str(exc)) if exc.code == 429 else []
                    log.warning("%s no disponible (error %s) %s", model, exc.code, " ".join(dict.fromkeys(limit)))
                    if exc.code == 404 or (exc.code == 429 and "PerDay" in str(exc)):
                        self.models = [m for m in self.models if m != model]  # retirado o sin cupo hasta mañana
                except (httpx2.TransportError, OSError) as exc:
                    log.warning("%s: fallo de red (%s)", model, type(exc).__name__)
            if not self.models:
                break
            if turn < self.rounds - 1:
                self.sleep(min(20 * (turn + 1), 90))  # saturación o límite por minuto: se pasa solo
        raise LLMUnavailable("Ningún modelo gratuito de Gemini responde ahora mismo; se intentará en el próximo turno")

    def _read(self, response: Any) -> str:
        if not response.candidates:
            raise LLMRefusal("Gemini ha bloqueado el tema")
        reason = getattr(response.candidates[0].finish_reason, "name", "")
        if reason in self.REFUSALS:
            raise LLMRefusal(f"Gemini ha bloqueado la respuesta ({reason})")
        if reason == "MAX_TOKENS":
            raise LLMError("Respuesta cortada: sube script.max_tokens en config.yaml")
        return response.text or ""


class ClaudeLLM:
    def __init__(self, opts: dict[str, Any], client: Any | None = None):
        self.model, self.max_tokens = opts["claude_model"], opts["max_tokens"]
        if client is None:
            try:
                import anthropic
            except ImportError as exc:
                raise LLMUnavailable("Para usar Claude añade 'anthropic>=2.25,<3' a requirements.txt") from exc
            client = anthropic.Anthropic(api_key=require_env("ANTHROPIC_API_KEY"), max_retries=4, timeout=600)
        self.client = client

    def ask(self, system: str, messages: list[dict[str, str]], schema: dict[str, Any]) -> str:
        response = self.client.messages.create(
            model=self.model, max_tokens=self.max_tokens, system=system, messages=messages,
            output_config={"format": {"type": "json_schema", "schema": schema}})
        if response.stop_reason == "refusal":
            raise LLMRefusal("Claude ha rechazado el tema")
        if response.stop_reason == "max_tokens":
            raise LLMError("Respuesta cortada: sube script.max_tokens en config.yaml")
        return "".join(block.text for block in response.content if block.type == "text")


PROVIDERS = {"gemini": GeminiLLM, "claude": ClaudeLLM}
