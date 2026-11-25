"""Exercise live Gemini through the local synthetic demo API; no API key is read here."""
import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import httpx


BASE_PAYLOAD = {
    "message": "Two microphones for a dry, sheltered outdoor performance. Windscreens are provided; no 48 V input is available.",
    "starts_at": "2030-03-01T10:00:00+05:30", "ends_at": "2030-03-01T12:00:00+05:30",
    "items": [], "environment": "outdoor", "weather": "dry_sheltered", "phantom_power": "unavailable",
}
CASES = [
    {"id": "outdoor-replan", "lab": "music", "expected": "proposed", "changes": {}, "codes": [],
        "selected": ["music:MIC-02", "music:MIC-03"], "replan": True},
    {"id": "weather-clarification", "lab": "music", "expected": "needs_clarification",
        "changes": {"weather": "unknown", "message": "Two microphones for an outdoor performance; weather is not confirmed."},
        "codes": ["weather_confirmation"]},
    {"id": "wet-event-blocked", "lab": "music", "expected": "blocked",
        "changes": {"weather": "wet", "message": "Two microphones for an outdoor performance exposed to rain."},
        "codes": ["policy_dry_only"]},
    {"id": "sensor-outdoor-blocked", "lab": "robotics", "expected": "blocked",
        "changes": {"message": "One sensor kit for a sheltered outdoor environmental demonstration.",
            "items": [{"category": "sensor_kit", "quantity": 1}]}, "codes": ["insufficient_inventory"]},
    {"id": "training-clarification", "lab": "robotics", "expected": "needs_clarification",
        "changes": {"message": "One soldering station for an indoor workshop; training is not completed.",
            "items": [{"category": "soldering_station", "quantity": 1}], "environment": "indoor", "training": []},
        "codes": ["training_required"]},
    {"id": "indoor-compatible", "lab": "music", "expected": "proposed",
        "changes": {"message": "One microphone for an indoor recording with a confirmed compatible 48 V input.",
            "items": [{"category": "microphone", "quantity": 1}], "environment": "indoor", "phantom_power": "available"},
        "codes": [], "selected": ["music:MIC-01"]},
]


def run(base_url, output, resume=False):
    results, lifecycle, attempts = [], [], []
    with httpx.Client(base_url=base_url, timeout=180) as client:
        health = client.get('/api/health').raise_for_status().json()
        if health['mode'] not in {'gemini','groq'} or not health['demo']:
            raise RuntimeError('This smoke test requires live AI mode and the synthetic demo identities. Do not run against real lab data.')
        if resume and Path(output).exists():
            previous=json.loads(Path(output).read_text(encoding='utf-8'))
            if previous['models'] != health['models'] or previous['retrieval'] != health['retrieval']:
                raise RuntimeError('Resume requires the same model and retrieval configuration.')
            results=list(previous['cases'])
            attempts=list(previous.get('attempts',previous['cases']))
            lifecycle=list(previous['lifecycle'])
        def login(email):
            response = client.post('/api/auth/login', json={'email': email, 'password': 'labops-demo'}).raise_for_status()
            return {'Authorization': 'Bearer ' + response.json()['token']}
        student, manager = login('aarav@labops.demo'), login('meera@labops.demo')
        run_id = uuid4().hex[:12]
        for case in CASES:
            if any(r['case']==case['id'] and r['passed'] for r in results):
                continue
            started = perf_counter()
            response = client.post('/api/labs/' + case['lab'] + '/requests', headers={**student, 'Idempotency-Key': 'live-smoke-' + run_id + '-' + case['id']}, json={**BASE_PAYLOAD, **case['changes']})
            elapsed = round((perf_counter()-started)*1000, 2)
            data = response.json()
            plan = data.get('plan', {})
            trace_id=plan.get('trace_id') or response.headers.get('X-LabOps-Trace-ID')
            issues = {i['code'] for i in plan.get('issues', [])}
            documents = {d['id']:d for d in client.get('/api/labs/' + case['lab'] + '/documents', headers=manager).raise_for_status().json()}
            citations = list(plan.get('citations', []))
            for step in plan.get('history', []):
                citations.extend(step.get('citations', []))
            integrity = bool(citations) and all(c['document_id'] in documents and c['quote'] in documents[c['document_id']]['content'] for c in citations)
            insights = client.get('/api/labs/' + case['lab'] + '/insights', headers=manager).raise_for_status().json()
            spans = [s for s in insights['spans'] if s['trace_id'] == trace_id]
            generations = [s for s in spans if s['name'].startswith('model.')]
            tools = sorted({s['name'] for s in spans if s['attributes'].get('labops.tool_origin') == 'model'})
            passed = (response.status_code == 200 and data.get('status') == case['expected'] and set(case['codes']).issubset(issues)
                and integrity and {'tool.search_guidance', 'tool.check_inventory'}.issubset(tools))
            if 'selected' in case:
                passed = passed and set(plan.get('selected', [])) == set(case['selected'])
            if case.get('replan'):
                passed = passed and plan.get('revisions', 0) > 0
            result = {'case':case['id'], 'request_id':data.get('id'), 'trace_id':trace_id, 'expected':case['expected'],
                'actual':data.get('status', str(response.status_code)), 'passed':bool(passed), 'issue_codes':sorted(issues),
                'selected':plan.get('selected', []), 'revisions':plan.get('revisions', 0), 'citations_checked':len(citations),
                'citation_quote_integrity':bool(integrity), 'model_invoked_tools':tools, 'latency_ms':elapsed,
                'input_tokens':sum(s['attributes'].get('gen_ai.usage.input_tokens') or 0 for s in generations),
                'output_tokens':sum(s['attributes'].get('gen_ai.usage.output_tokens') or 0 for s in generations),
                'reasoning_tokens':sum(s['attributes'].get('gen_ai.usage.reasoning_tokens') or 0 for s in generations),
                'estimated_model_cost_usd':sum(s['attributes']['labops.estimated_model_cost_usd'] for s in generations)
                    if generations and all(s['attributes'].get('labops.estimated_model_cost_usd') is not None for s in generations) else None,
                'generations':[{'stage':s['name'], 'model':s['attributes'].get('gen_ai.request.model'),
                    'ttft_ms':s['attributes'].get('labops.ttft_ms'), 'output_tokens_per_second':s['attributes'].get('labops.output_tokens_per_second')} for s in generations]}
            attempts.append(result)
            results=[r for r in results if r['case'] != case['id']] + [result]
            print(json.dumps({k:result[k] for k in ['case','actual','passed','latency_ms','input_tokens','model_invoked_tools']}), flush=True)
            if case['id'] == 'outdoor-replan' and passed:
                for action, body, expected in [('decision',{'decision':'approve','note':'Synthetic live smoke test'},'approved'),('collect',None,'collected'),('return',None,'returned')]:
                    transition = client.post('/api/labs/music/requests/' + data['id'] + '/' + action, headers=manager, json=body)
                    state = transition.json().get('status', str(transition.status_code))
                    lifecycle.append({'action':action,'status':state,'passed':transition.status_code == 200 and state == expected})
            if response.status_code != 200:
                break  # Preserve the failure and avoid stacking calls against a broken provider.
    results.sort(key=lambda r:next(i for i,c in enumerate(CASES) if c['id']==r['case']))
    latencies = sorted(r['latency_ms'] for r in attempts)
    first_attempts={}
    for attempt in attempts:
        first_attempts.setdefault(attempt['case'],attempt)
    report = {'recorded_at':datetime.now(timezone.utc).isoformat(), 'mode':health['mode'], 'retrieval':health['retrieval'],
        'models':health['models'], 'routing':health['routing'], 'scenarios':len(results), 'passed':sum(r['passed'] for r in results),
        'p95_request_latency_ms':latencies[max(0, math.ceil(len(latencies)*.95)-1)] if latencies else None,
        'input_tokens':sum(r['input_tokens'] for r in attempts), 'output_tokens':sum(r['output_tokens'] for r in attempts),
        'reasoning_tokens':sum(r.get('reasoning_tokens',0) for r in attempts),
        'estimated_model_cost_usd':sum(r['estimated_model_cost_usd'] for r in attempts)
            if attempts and all(r['estimated_model_cost_usd'] is not None for r in attempts) else None,
        'attempt_count':len(attempts), 'successful_attempts':sum(r['passed'] for r in attempts),
        'known_model_cost_usd':sum(r['estimated_model_cost_usd'] for r in attempts if r['estimated_model_cost_usd'] is not None),
        'priced_attempts':sum(r['estimated_model_cost_usd'] is not None for r in attempts),
        'first_attempt_pass_rate':sum(r['passed'] for r in first_attempts.values())/max(len(first_attempts),1),
        'lifecycle':lifecycle, 'cases':results, 'attempts':attempts,
        'limitations':['Six synthetic acceptance smoke cases, not the full 100-case live benchmark or real student adoption.',
            'Quote integrity verifies exact source text, not complete semantic faithfulness. No independent judge is included.',
            'Token counts are provider-reported; cost is not an invoice. No cost savings or general accuracy claim is inferred.']}
    report['limitations'].append('Resume preserves failed attempts. Token totals cover recorded provider usage; failed calls may lack usage metadata.')
    report['limitations'].append('Cost uses configured standard paid token rates, including reported reasoning tokens, and excludes embeddings, infrastructure, free-tier allowances, and caching discounts.')
    Path(output).parent.mkdir(parents=True,exist_ok=True)
    Path(output).write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    if len(results) != len(CASES) or not all(r['passed'] for r in results) or not all(r['passed'] for r in lifecycle):
        raise SystemExit(1)
    print(json.dumps({'live_smoke':'passed','scenarios':len(results),'lifecycle':len(lifecycle)}),flush=True)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url',default='http://127.0.0.1:8765')
    parser.add_argument('--output',default='artifacts/live-smoke.json')
    parser.add_argument('--resume',action='store_true',help='Skip already passing cases with the same configuration; retain every prior attempt.')
    args=parser.parse_args()
    run(args.base_url,args.output,args.resume)
