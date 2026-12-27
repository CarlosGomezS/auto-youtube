import json

import httpx2
import pytest
from google import genai
from google.genai import types

from src.llm import GeminiLLM, LLMRefusal, LLMUnavailable
from src.script_generator import SCRIPT_SCHEMA

OPTS = {"gemini_models": ["modelo-a", "modelo-b"], "max_tokens": 100}
MESSAGES = [{"role": "user", "content": "hola"}, {"role": "assistant", "content": "{}"}, {"role": "user", "content": "corrige"}]


def gemini(handler):
    """SDK real de Gemini con la red simulada."""
    seen = []

    def respond(request):
        seen.append(request)
        status, body = handler(str(request.url))
        return httpx2.Response(status, json=body)
    options = types.HttpOptions(httpx_client=httpx2.Client(transport=httpx2.MockTransport(respond)))
    return GeminiLLM(OPTS, genai.Client(api_key="x", http_options=options), sleep=lambda s: None), seen


def answer(text="{}", reason="STOP"):
    return 200, {"candidates": [{"content": {"role": "model", "parts": [{"text": text}]}, "finishReason": reason}]}


def error(code):
    return code, {"error": {"code": code, "message": "x", "status": "X"}}


def test_sends_schema_and_roles():
    llm, seen = gemini(lambda url: answer('{"a": 1}'))
    assert llm.ask("sistema", MESSAGES, SCRIPT_SCHEMA) == '{"a": 1}'
    body = json.loads(seen[0].content)
    assert [c["role"] for c in body["contents"]] == ["user", "model", "user"]
    assert "original_angle" in json.dumps(body["generationConfig"])


@pytest.mark.parametrize("code,left", [(429, 2), (404, 1), (503, 2)])
def test_falls_back_to_next_free_model(code, left):
    llm, seen = gemini(lambda url: error(code) if "modelo-a" in url else answer())
    assert llm.ask("s", MESSAGES, SCRIPT_SCHEMA) == "{}"
    assert len(seen) == 2 and len(llm.models) == left


def test_saturated_models_are_tried_again():
    answers = [error(503), error(503), error(503), answer('{"b": 2}')]
    llm, seen = gemini(lambda url: answers.pop(0))
    assert llm.ask("s", MESSAGES, SCRIPT_SCHEMA) == '{"b": 2}' and len(seen) == 4


def test_all_models_exhausted_and_bad_key():
    with pytest.raises(LLMUnavailable, match="próximo turno"):
        gemini(lambda url: error(429))[0].ask("s", MESSAGES, SCRIPT_SCHEMA)
    with pytest.raises(LLMUnavailable, match="GEMINI_API_KEY"):
        gemini(lambda url: error(403))[0].ask("s", MESSAGES, SCRIPT_SCHEMA)


def test_refusal():
    with pytest.raises(LLMRefusal):
        gemini(lambda url: answer("", "SAFETY"))[0].ask("s", MESSAGES, SCRIPT_SCHEMA)


def test_network_error_uses_next_model():
    def handler(url):
        if "modelo-a" in url:
            raise httpx2.ReadTimeout("lento")
        return answer()
    assert gemini(handler)[0].ask("s", MESSAGES, SCRIPT_SCHEMA) == "{}"
