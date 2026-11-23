from types import SimpleNamespace
from unittest.mock import patch
from labops.config import Settings
from labops.models import ModelGateway
from labops.onboarding import extract_rules
from labops.telemetry import InvestigationTrace, setup_telemetry


def test_negated_requirement_does_not_become_a_restriction():
    rules = extract_rules([(1, "Equipment model: Test D1\n\nDoes not require 48 V phantom power.")])
    assert not rules


def test_real_adapter_records_provider_usage_and_routes_verifier(tmp_path, monkeypatch):
    settings = Settings(var_dir=tmp_path, ai_mode="gemini")
    tracer, provider = setup_telemetry()
    trace = InvestigationTrace(tracer, "music", "gemini")
    usage = SimpleNamespace(prompt_token_count=120, candidates_token_count=30, thoughts_token_count=10)
    chunks = [SimpleNamespace(text='{"summary":', function_calls=[], usage_metadata=None),
        SimpleNamespace(text='"supported","uncertainties":[]}', function_calls=[], usage_metadata=usage)]
    fake = SimpleNamespace(models=SimpleNamespace(generate_content_stream=lambda **kwargs: iter(chunks)), close=lambda: None)
    monkeypatch.setenv("LABOPS_REASONING_INPUT_USD_PER_MILLION", "1")
    monkeypatch.setenv("LABOPS_REASONING_OUTPUT_USD_PER_MILLION", "2")
    with patch("labops.models.make_client", return_value=fake):
        response = ModelGateway(settings).generate("Audit evidence", trace, "verification", True)
    assert '"supported"' in response["text"]
    attrs = trace.records[0]["attributes"]
    assert attrs["gen_ai.request.model"] == settings.reasoning_model
    assert attrs["gen_ai.usage.input_tokens"] == 120
    assert attrs["gen_ai.usage.reasoning_tokens"] == 10
    assert abs(attrs["labops.estimated_model_cost_usd"] - .0002) < 1e-9
    assert attrs["labops.ttft_ms"] is not None
    provider.shutdown()


def test_specialist_executes_allowlisted_tool_and_keeps_bounded_context(tmp_path):
    settings = Settings(var_dir=tmp_path, ai_mode="gemini")
    tracer, provider = setup_telemetry()
    trace = InvestigationTrace(tracer, "music", "gemini")
    gateway = ModelGateway(settings)
    executed = []
    replies = [{"calls": [SimpleNamespace(name="check_inventory", args={})], "text": ""},
        {"calls": [], "text": '{"summary":"One unit available","uncertainties":[]}'}]
    with patch.object(gateway, "generate", side_effect=replies):
        result = gateway.specialist("operations", "Find a microphone",
            {"check_inventory": ("Read inventory", {"type": "object", "properties": {}}, lambda: executed.append(True) or [{"unit_id":"MIC-01"}])}, trace)
    assert executed == [True]
    assert result["summary"] == "One unit available"
    assert trace.records[0]["name"] == "tool.check_inventory"
    provider.shutdown()


def test_live_document_extraction_rejects_invented_quotes(tmp_path):
    import pytest
    from labops.onboarding import grounded_model_rules
    from labops.retrieval import Embedder
    settings = Settings(var_dir=tmp_path, ai_mode="gemini")
    tracer, provider = setup_telemetry()
    trace = InvestigationTrace(tracer, "music", "gemini")
    with patch("labops.models.ModelGateway.generate", return_value={"text": '{"rules":[{"model":"Test","kind":"outdoor_prohibited","value":true,"quote":"Invented prohibition","page":1}]}'}):
        with pytest.raises(ValueError):
            grounded_model_rules(["Equipment model: Test\nNo such rule exists."], Embedder(settings), trace)
    provider.shutdown()
