import json
from dataclasses import replace
import socket
from threading import Event, Thread
import httpx
import pytest
import uvicorn
from fastapi import HTTPException
from sqlalchemy import select
from conftest import login, payload
from datetime import timedelta
from labops.auth import authenticate
from labops.database import AnalysisJob, BorrowRequest, Document, Reservation, now
from labops.jobs import AnalysisQueue
from labops.schemas import BorrowInput
from labops.service import LeaseLost
from labops.telemetry import InvestigationTrace, setup_telemetry


def frames(text):
    result = []
    for block in text.split('\n\n'):
        lines = block.splitlines()
        kind = next((line[7:] for line in lines if line.startswith('event: ')), None)
        data = next((line[6:] for line in lines if line.startswith('data: ')), None)
        if kind and data:
            result.append((kind, json.loads(data)))
    return result


def test_stream_contains_scoped_sources_replanning_and_persistent_history(client):
    response = client.post('/api/labs/music/requests/stream', headers={**login(client),'Idempotency-Key':'stream-proof'}, json=payload())
    assert response.status_code == 200 and response.headers['content-type'].startswith('text/event-stream')
    wire = frames(response.text)
    events = [data for kind,data in wire if kind == 'activity']
    result = next(data for kind,data in wire if kind == 'result')
    assert result['status'] == 'proposed'
    assert result['plan']['activity'] == events
    assert len(events) <= InvestigationTrace.MAX_EVENTS
    replan = next(e for e in events if e['type'] == 'replan.started')
    assert any(c['quote'] == 'Requires 48 V phantom power.' for c in replan['data']['citations'])
    replacement = next(e for e in events if e['type'] == 'allocation.proposed' and e['data']['pass_number'] == 2)
    assert replan['id'] < replacement['id']
    assert {a['unit_id'] for a in replacement['data']['units']} == {'MIC-02','MIC-03'}
    retrieved = [c for e in events if e['type']=='retrieval.results' for c in e['data']['sources']]
    assert retrieved
    with client.app.state.db.session() as session:
        for citation in retrieved:
            source = session.get(Document,citation['document_id'])
            assert source.lab_id == 'music' and citation['quote'] in source.content
        assert session.get(BorrowRequest,result['id']).plan['activity'] == events
    assert all('plan' not in e['data'] for e in events)  # No recursive terminal payload.


def test_stream_authorization_precedes_work_and_replay_is_idempotent(client, monkeypatch):
    calls=[]
    original=client.app.state.service.planner.analyze
    def observed(*args,**kwargs):
        calls.append(True)
        return original(*args,**kwargs)
    monkeypatch.setattr(client.app.state.service.planner,'analyze',observed)
    endpoint='/api/labs/music/requests/stream'
    assert client.post(endpoint,json=payload()).status_code == 401
    headers={**login(client),'Idempotency-Key':'same-stream'}
    assert client.post('/api/labs/makers/requests/stream',headers=headers,json=payload()).status_code == 403
    assert not calls
    first=frames(client.post(endpoint,headers=headers,json=payload()).text)
    second=frames(client.post(endpoint,headers=headers,json=payload()).text)
    assert len(calls)==1
    assert next(d['id'] for k,d in first if k=='result') == next(d['id'] for k,d in second if k=='result')
    assert not any(k=='activity' for k,d in second)
    record=next(d for k,d in first if k=='result')
    assert client.put('/api/labs/music/requests/'+record['id']+'/stream',headers=login(client,manager=True),json=payload()).status_code == 404


def test_stream_failure_is_terminal_sanitized_and_retry_reuses_request(client, monkeypatch):
    class QuotaError(Exception):
        code=429
    original=client.app.state.service.planner.analyze
    def failed(session,lab,payload,trace,thread_id):
        with trace.span('agent.policy'):
            raise QuotaError('private credential must not appear')
    monkeypatch.setattr(client.app.state.service.planner,'analyze',failed)
    headers={**login(client),'Idempotency-Key':'failed-stream'}
    response=client.post('/api/labs/music/requests/stream',headers=headers,json=payload())
    wire=frames(response.text)
    assert not any(k=='result' for k,d in wire)
    assert 'quota reached' in next(d['message'] for k,d in wire if k=='error')
    assert 'private credential' not in response.text
    request_id=next(d['data']['request_id'] for k,d in wire if k=='activity' and d['type']=='run.started')
    with client.app.state.db.session() as session:
        record=session.get(BorrowRequest,request_id)
        assert record.status=='analysis_failed' and record.plan['activity'][-1]['type']=='run.failed'
        assert not list(session.scalars(select(Reservation)))
    monkeypatch.setattr(client.app.state.service.planner,'analyze',original)
    retried=frames(client.put('/api/labs/music/requests/'+request_id+'/stream',headers=headers,json=payload()).text)
    assert next(d['status'] for k,d in retried if k=='result')=='proposed'
    with client.app.state.db.session() as session:
        assert len(list(session.scalars(select(BorrowRequest))))==1


def test_replanned_units_are_audited_again_and_unresolved_questions_are_not_lost(client,monkeypatch):
    planner=client.app.state.service.planner
    monkeypatch.setattr(planner,'settings',replace(planner.settings,ai_mode='gemini'))
    monkeypatch.setattr(planner.gateway,'specialist',lambda *args,**kwargs:{'summary':'Read tool data','uncertainties':[]})
    audits=[]
    def review(prompt,trace,stage,*args,**kwargs):
        audits.append(prompt)
        return {'text':'{"summary":"Review","uncertainties":["Confirm an unresolved technical condition."]}'}
    monkeypatch.setattr(planner.gateway,'generate',review)
    response=client.post('/api/labs/music/requests/stream',headers={**login(client),'Idempotency-Key':'reaudit'},json=payload())
    result=next(d for k,d in frames(response.text) if k=='result')
    assert result['plan']['revisions']==1 and len(audits)==2
    assert result['status']=='needs_clarification'
    assert any(issue['code']=='model_uncertainty' for issue in result['plan']['issues'])
    assert '"overnight": false' in audits[-1]
    assert '"faculty_approval_required_for_this_request": false' in audits[-1]
    assert '"unit_id": "MIC-02"' in audits[-1]
    assert '"model": "Field D1"' in audits[-1]
    assert 'does not require phantom power' in audits[-1]


def test_activity_is_bounded_and_broken_display_sink_does_not_break_checks():
    tracer,provider=setup_telemetry()
    def broken(event):
        raise ConnectionError('closed browser')
    trace=InvestigationTrace(tracer,'music','offline',event_sink=broken)
    for i in range(400):
        trace.emit('example',index=i)
    assert len(trace.events)==trace.MAX_EVENTS
    assert trace.events[-1]['type']=='activity.truncated'
    provider.shutdown()


def test_expired_lease_is_reclaimed_and_stale_worker_cannot_publish(client):
    db = client.app.state.db
    headers = login(client)
    # Stop the live dispatcher so the test controls both worker lifetimes.
    queue = client.app.state.analysis_queue
    queue.stop.set()
    queue.wake.set()
    queue.thread.join(5)
    with db.session() as session:
        user = authenticate(headers['Authorization'][7:], client.app.state.settings.auth_secret, session)
    job_id, _, _ = queue.submit(user, 'music', BorrowInput.model_validate(payload()), 'crash-recovery')
    with db.session() as session:
        request_id = session.get(AnalysisJob, job_id).request_id
    stale = queue.claim()
    stale.emit({'id': 1, 'type': 'operation.started', 'data': {'name': 'agent.coordinator'}})
    with db.session(serialized=True) as session:
        session.get(AnalysisJob, job_id).lease_until = now() - timedelta(seconds=1)
    replacement = AnalysisQueue(db, client.app.state.service)
    live = replacement.claim()
    assert live.job_id == job_id and live.attempt == 2
    with pytest.raises(LeaseLost), db.session(serialized=True) as session:
        stale.finish(session, 'finished', {'invalid': True})
    with pytest.raises(LeaseLost):
        stale.emit({'id': 2, 'type': 'operation.completed'})
    replacement.run(live)
    path = f'/api/labs/music/analysis/{job_id}/events'
    assert client.get(path, headers=login(client, manager=True)).status_code == 404
    stream = client.get(path + '?after=1001', headers=headers)
    assert 'id: 1001\n' not in stream.text
    assert 'id: 2001\n' in stream.text
    result = next(data for kind, data in frames(stream.text) if kind == 'result')
    assert result['id'] == request_id and result['status'] == 'proposed'
    with db.session() as session:
        assert session.get(BorrowRequest, request_id).plan['analysis_revision'] == 1
        assert not list(session.scalars(select(Reservation)))


@pytest.fixture
def network_client(client):
    listener=socket.socket()
    listener.bind(('127.0.0.1',0))
    ready=Event()
    class Server(uvicorn.Server):
        async def startup(self,sockets=None):
            await super().startup(sockets=sockets)
            ready.set()
    server=Server(uvicorn.Config(client.app,lifespan='off',log_level='error'))
    thread=Thread(target=lambda:server.run(sockets=[listener]),daemon=True)
    thread.start()
    assert ready.wait(5)
    try:
        with httpx.Client(base_url='http://127.0.0.1:'+str(listener.getsockname()[1]),timeout=10) as wire:
            yield wire
    finally:
        server.should_exit=True
        thread.join(5)
        listener.close()
        assert not thread.is_alive()


def test_actual_http_emits_agent_start_before_analysis_finishes(client,network_client,monkeypatch):
    release=Event()
    original=client.app.state.service.planner.analyze
    def paused(session,lab,payload,trace,thread_id):
        with trace.span('agent.coordinator'):
            assert release.wait(8)
        return original(session,lab,payload,trace,thread_id)
    monkeypatch.setattr(client.app.state.service.planner,'analyze',paused)
    try:
        with network_client.stream('POST','/api/labs/music/requests/stream',headers={**login(client),'Idempotency-Key':'incremental'},json=payload()) as response:
            chunks=[]
            saw_incremental=False
            for line in response.iter_lines():
                chunks.append(line)
                if 'operation.started' in line and 'agent.coordinator' in line and not saw_incremental:
                    assert not release.is_set()
                    saw_incremental=True
                    release.set()
                if line.startswith('event: result'):
                    break
            assert saw_incremental and any('retrieval.results' in line for line in chunks)
    finally:
        release.set()


def test_disconnect_does_not_cancel_or_duplicate_the_running_check(client,network_client,monkeypatch):
    release=Event()
    original=client.app.state.service.planner.analyze
    def paused(session,lab,payload,trace,thread_id):
        with trace.span('agent.coordinator'):
            assert release.wait(8)
        return original(session,lab,payload,trace,thread_id)
    monkeypatch.setattr(client.app.state.service.planner,'analyze',paused)
    try:
        headers = login(client)
        with network_client.stream('POST','/api/labs/music/requests/stream',headers={**headers,'Idempotency-Key':'disconnect'},json=payload()) as response:
            for line in response.iter_lines():
                if '"job_id"' in line:
                    job_id = json.loads(line[6:])['job_id']
                if 'operation.started' in line and 'agent.coordinator' in line:
                    break
        release.set()
        joined = network_client.get(f'/api/labs/music/analysis/{job_id}/events', headers=headers)
        assert any(kind == 'result' and data['status'] == 'proposed' for kind, data in frames(joined.text))
        with client.app.state.db.session() as session:
            records=list(session.scalars(select(BorrowRequest)))
            assert len(records)==1 and records[0].status=='proposed'
            assert records[0].plan['activity']
    finally:
        release.set()
