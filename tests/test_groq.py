import json
from types import SimpleNamespace
from unittest.mock import patch
import httpx
import pytest
from labops.config import Settings
from labops.models import ModelGateway, rate_limit_cooldown
from labops.groq_adapter import GroqError
from labops.retrieval import Embedder
from labops.telemetry import InvestigationTrace, setup_telemetry


def wire(chunks):
    return "".join("data: " + json.dumps(chunk) + "\n\n" for chunk in chunks) + "data: [DONE]\n\n"


def text_response(text):
    return [{"choices": [{"delta": {"content": text}, "finish_reason": "stop"}],
        "x_groq": {"usage": {"prompt_tokens": 50, "completion_tokens": 20, "completion_time": .1}}}]


def test_groq_native_tool_fragments_and_summary_never_call_google(tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "private-test-key")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    bodies, executed = [], []
    tool = [{"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "call-1", "function": {"name": "search_guidance", "arguments": '{"query":'}}]}, "finish_reason": None}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": '"microphones"}'}}]}, "finish_reason": "tool_calls"}]}]
    def handle(request):
        assert request.url.host == "api.groq.com"
        bodies.append(json.loads(request.content))
        return httpx.Response(200, text=wire(tool if len(bodies) == 1 else text_response('{"summary":"Cited evidence","uncertainties":[]}')))
    original = httpx.Client
    tracer, provider = setup_telemetry()
    trace = InvestigationTrace(tracer, "music", "groq")
    with patch("labops.groq_adapter.httpx.Client", side_effect=lambda **kw: original(transport=httpx.MockTransport(handle), **kw)), patch("labops.models.make_client", side_effect=AssertionError("Google must not be called")):
        gateway = ModelGateway(Settings(ai_mode="groq", var_dir=tmp_path))
        result = gateway.specialist("policy", "Find microphone guidance", {"search_guidance": ("Read scoped sources",
            {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
            lambda query: executed.append(query) or [{"source": "manual.md", "quote": "Must remain dry."}])}, trace)
    assert executed == ["microphones"]
    assert result["summary"] == "Cited evidence"
    assert bodies[0]["tool_choice"] == {"type": "function", "function": {"name": "search_guidance"}}
    assert bodies[0]["tools"][0]["function"]["parameters"]["additionalProperties"] is False
    assert "Must remain dry." in json.dumps(bodies[1]["messages"])
    assert "tools" not in bodies[1] and bodies[1]["response_format"] == {"type": "json_object"}
    assert any(r["name"] == "tool.search_guidance" and r["attributes"]["labops.tool_origin"] == "model" for r in trace.records)
    assert trace.records[-1]["attributes"]["gen_ai.system"] == "groq"
    assert trace.records[-1]["attributes"]["gen_ai.usage.input_tokens"] == 50
    assert trace.records[-1]["attributes"]["labops.output_tokens_per_second"] == 200
    assert trace.records[-1]["attributes"]["gen_ai.usage.reasoning_tokens"] is None
    assert "private-test-key" not in json.dumps(trace.events)
    provider.shutdown()


def test_groq_truncated_tool_response_cannot_execute_tools(tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "private-test-key")
    response = [{"choices": [{"delta": {}, "finish_reason": "length"}]}]
    original = httpx.Client
    tracer, provider = setup_telemetry()
    trace = InvestigationTrace(tracer, "music", "groq")
    with patch("labops.groq_adapter.httpx.Client", side_effect=lambda **kw: original(transport=httpx.MockTransport(lambda req: httpx.Response(200, text=wire(response))), **kw)):
        with pytest.raises(ValueError, match="incomplete"):
            ModelGateway(Settings(ai_mode="groq", var_dir=tmp_path)).specialist("operations", "Check inventory",
                {"check_inventory": ("Inventory", {"type": "object", "properties": {}}, lambda: pytest.fail("must not execute"))}, trace)
    provider.shutdown()


def test_groq_error_is_sanitized_and_uses_bounded_retry_header(tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "private-test-key")
    original = httpx.Client
    tracer, provider = setup_telemetry()
    trace = InvestigationTrace(tracer, "music", "groq")
    def handle(req):
        return httpx.Response(429, headers={"Retry-After": "15"}, text='{"error":"echoed private user document"}')
    with patch("labops.groq_adapter.httpx.Client", side_effect=lambda **kw: original(transport=httpx.MockTransport(handle), **kw)):
        with pytest.raises(GroqError) as error:
            ModelGateway(Settings(ai_mode="groq", var_dir=tmp_path))._generate_once("request", trace, "intent")
    assert rate_limit_cooldown(error.value) == 16
    assert "private" not in str(error.value) and "private" not in json.dumps(trace.events)
    provider.shutdown()


def test_local_embeddings_are_learned_768_vectors_not_hash_or_google(tmp_path):
    settings = Settings(ai_mode="groq", var_dir=tmp_path)
    encoder = SimpleNamespace(embed=lambda contents: iter([SimpleNamespace(tolist=lambda: [1.0] + [0.0]*767)]))
    with patch("labops.retrieval.local_encoder", return_value=encoder), patch("labops.models.make_client", side_effect=AssertionError("Google must not be called")):
        embedder = Embedder(settings)
        result = embedder.embed("equipment")
    assert embedder.provider == "fastembed:BAAI/bge-base-en-v1.5"
    assert len(result) == 768 and sum(x*x for x in result) == 1


def test_groq_json_with_wrong_types_is_rejected(tmp_path, monkeypatch):
    from jsonschema import ValidationError
    monkeypatch.setenv("GROQ_API_KEY", "private-test-key")
    original = httpx.Client
    tracer, provider = setup_telemetry()
    trace = InvestigationTrace(tracer, "music", "groq")
    with patch("labops.groq_adapter.httpx.Client", side_effect=lambda **kw: original(transport=httpx.MockTransport(
            lambda req: httpx.Response(200, text=wire(text_response('{"summary":"Review","uncertainties":"wrong type"}')))), **kw)):
        with pytest.raises(ValidationError):
            ModelGateway(Settings(ai_mode="groq", var_dir=tmp_path)).generate("Review", trace, "verification", True)
    assert trace.events[-1]["type"] == "operation.failed"
    provider.shutdown()
