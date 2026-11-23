"""Runs only against an explicitly supplied disposable database; CI provisions it."""
import os
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
from sqlalchemy import text
import pytest
from labops.config import Settings
from labops.main import create_app
from conftest import login, propose


@pytest.mark.skipif(not os.getenv("LABOPS_POSTGRES_TEST_URL"), reason="Disposable PostgreSQL URL not configured")
def test_real_pgvector_retrieval_and_competing_approvals(tmp_path):
    settings = Settings(database_url=os.environ["LABOPS_POSTGRES_TEST_URL"], var_dir=tmp_path, seed_demo=True,
        auth_secret="postgres-ci-only-secret-"*3, ai_mode="offline")
    with TestClient(create_app(settings)) as client:
        with client.app.state.db.session() as session:
            extensions = set(session.execute(text("SELECT extname FROM pg_extension")).scalars())
            assert {"vector", "btree_gist"}.issubset(extensions)
            assert session.execute(text("SELECT embedding <=> embedding FROM chunks LIMIT 1")).scalar() == 0
        first = propose(client, key="pg-race-first")
        second = propose(client, key="pg-race-second")
        headers = login(client, True)
        def approve(request_id):
            return client.post("/api/labs/music/requests/" + request_id + "/decision", headers=headers, json={"decision": "approve"}).status_code
        with ThreadPoolExecutor(max_workers=2) as executor:
            statuses = list(executor.map(approve, [first["id"], second["id"]]))
        assert sorted(statuses) == [200, 409]
