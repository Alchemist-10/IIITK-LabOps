from types import SimpleNamespace
from unittest.mock import patch
from labops.config import Settings
from labops.models import ModelGateway
from labops.models import rate_limit_cooldown
from labops.onboarding import extract_rules, merge_grounded_rules
from labops.telemetry import InvestigationTrace, setup_telemetry


def test_only_short_provider_rate_limits_are_retried(tmp_path):
    import pytest
    class Limited(Exception):
        code = 429
        details = {"error": {"details": [
            {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": "RequestsPerMinute", "quotaValue": "5"}]},
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "20.4s"}]}}
    error = Limited()
    assert rate_limit_cooldown(error) == 22
    tracer, provider = setup_telemetry()
    trace = InvestigationTrace(tracer, "music", "gemini")
    gateway = ModelGateway(Settings(var_dir=tmp_path))
    with patch.object(gateway, "_generate_once", side_effect=[error, {"text": "ok"}]), patch("time.sleep") as sleep:
        assert gateway.generate("request", trace, "intent")["text"] == "ok"
        sleep.assert_called_once_with(22)
    error.details["error"]["details"][0]["violations"][0]["quotaId"] = "RequestsPerDay"
    assert rate_limit_cooldown(error) is None
    with patch.object(gateway, "_generate_once", side_effect=error) as call, patch("time.sleep"):
        with pytest.raises(Limited):
            gateway.generate("request", trace, "intent")
        assert call.call_count == 1
    error.details["error"]["details"][0]["violations"][0].update(quotaId="RequestsPerMinute", quotaValue="0")
    assert rate_limit_cooldown(error) is None
    provider.shutdown()


def test_transport_timeout_discards_partial_stream_and_retries_visibly(tmp_path):
    import httpx
    settings = Settings(var_dir=tmp_path, ai_mode="gemini")
    tracer, provider = setup_telemetry()
    trace = InvestigationTrace(tracer, "music", "gemini")
    closed = []
    def incomplete(**kwargs):
        yield SimpleNamespace(text='{"items": BROKEN', function_calls=[], usage_metadata=None)
        raise httpx.ReadTimeout("provider stalled")
    good_chunk = SimpleNamespace(text='{"items":[]}', function_calls=[], usage_metadata=None)
    clients = [SimpleNamespace(models=SimpleNamespace(generate_content_stream=incomplete), close=lambda: closed.append(1)),
        SimpleNamespace(models=SimpleNamespace(generate_content_stream=lambda **kw: iter([good_chunk])), close=lambda: closed.append(2))]
    with patch("labops.models.make_client", side_effect=clients) as factory, patch("time.sleep"):
        result = ModelGateway(settings).generate("Find equipment", trace, "intent")
    assert result["text"] == '{"items":[]}'
    assert closed == [1, 2]
    assert factory.call_count == 2
    assert all(c.kwargs == {"retry_attempts": 1} for c in factory.call_args_list)
    retry = [e for e in trace.events if e["type"] == "provider.retry"]
    assert len(retry) == 1 and retry[0]["data"]["reason"] == "timeout"
    assert len([r for r in trace.records if r["name"] == "model.intent"]) == 2
    provider.shutdown()


def test_generation_retry_is_bounded_and_does_not_retry_credentials(tmp_path):
    import httpx
    import pytest
    settings = Settings(var_dir=tmp_path, ai_mode="gemini")
    tracer, provider = setup_telemetry()
    gateway = ModelGateway(settings)
    trace = InvestigationTrace(tracer, "music", "gemini")
    with patch.object(gateway, "_generate_once", side_effect=httpx.ReadTimeout("stall")) as call, patch("time.sleep"):
        with pytest.raises(httpx.ReadTimeout):
            gateway.generate("Find equipment", trace, "intent")
        assert call.call_count == 2
    class Denied(Exception):
        code = 403
    with patch.object(gateway, "_generate_once", side_effect=Denied()) as call, patch("time.sleep"):
        with pytest.raises(Denied):
            gateway.generate("Find equipment", trace, "intent")
        assert call.call_count == 1
    class Unavailable(Exception):
        code = 503
    with patch.object(gateway, "_generate_once", side_effect=[Unavailable(), {"text": "ok"}]) as call, patch("time.sleep"):
        assert gateway.generate("Find equipment", trace, "intent")["text"] == "ok"
        assert call.call_count == 2
    provider.shutdown()


def test_negated_requirement_does_not_become_a_restriction():
    rules = extract_rules([(1, "Equipment model: Test D1\n\nDoes not require 48 V phantom power.")])
    assert not rules


def test_supported_policy_clauses_do_not_create_redundant_review_flags():
    baseline = extract_rules([(1, "Overnight loans need faculty approval.\n\nSoldering stations require completed soldering-safety training.")])
    reviews = [{"kind": "needs_review", "value": None, "model": None, "quote": "Overnight loans need faculty approval", "page": 1},
        {"kind": "needs_review", "value": None, "model": "Soldering stations", "quote": "require completed soldering-safety training", "page": 1}]
    combined = merge_grounded_rules(baseline, reviews)
    assert {rule["kind"] for rule in combined} == {"overnight_requires_faculty", "training_required"}
    assert next(rule for rule in combined if rule["kind"] == "training_required")["category"] == "soldering_station"


def test_compound_unknown_policy_condition_still_needs_review():
    baseline = extract_rules([(1, "Overnight loans need faculty approval.")])
    unknown = {"kind": "needs_review", "value": None, "model": None, "quote": "Overnight loans need faculty approval and an external insurance certificate", "page": 1}
    assert unknown in merge_grounded_rules(baseline, [unknown])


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
    with patch.object(gateway, "generate", side_effect=replies) as generate:
        result = gateway.specialist("operations", "Find a microphone",
            {"check_inventory": ("Read inventory", {"type": "object", "properties": {}}, lambda: executed.append(True) or [{"unit_id":"MIC-01"}])}, trace)
    assert executed == [True]
    assert result["summary"] == "One unit available"
    assert trace.records[0]["name"] == "tool.check_inventory"
    conversation = generate.call_args.args[0]
    assert conversation[1].role == "model"
    assert conversation[1].parts[0].function_call.name == "check_inventory"
    assert conversation[2].parts[0].function_response.response == {"result": [{"unit_id": "MIC-01"}]}
    assert generate.call_args_list[0].kwargs["force_tools"] is True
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
