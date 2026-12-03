"""
test_llm.py - what is actually sent to each LLM provider (no network: a fake HTTP transport).
RUN: python -m pytest tests/test_llm.py -q
"""
import json

import httpx
import openai

from src.generate.llm import LLMClient

REPLY = {"id": "x", "object": "chat.completion", "created": 0, "model": "m",
         "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}],
         "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}


def client_that_records(sent: list) -> LLMClient:
    def handler(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json=REPLY)
    fake = openai.OpenAI(api_key="test", base_url="https://example.test/v1",
                         http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    llm = LLMClient.__new__(LLMClient)          # skip the key check: no real keys in tests
    llm.clients = {"groq": fake, "sarvam": fake}
    return llm


def test_sarvam_thinking_is_switched_off():
    # stress test run 3: sarvam-105b used all its tokens thinking and returned empty answers
    sent = []
    client_that_records(sent)._call("sarvam", [{"role": "user", "content": "q"}], 700, 0.2)
    assert "reasoning_effort" in sent[0] and sent[0]["reasoning_effort"] is None


def test_groq_main_model_request_is_unchanged():
    sent = []
    client_that_records(sent)._call("groq", [{"role": "user", "content": "q"}], 700, 0.2)
    assert "reasoning_effort" not in sent[0]
    assert sent[0]["max_tokens"] == 2000                 # room for gpt-oss to think


def test_quick_model_thinks_little():
    sent = []
    client_that_records(sent)._call("groq", [{"role": "user", "content": "q"}], 500, 0.0,
                                    model="openai/gpt-oss-20b")
    assert sent[0]["reasoning_effort"] == "low"
