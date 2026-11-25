"""Re-embed existing chunks without changing source text, pages, rules or versions."""
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import sqlite3
from sqlalchemy import select
from labops.config import ROOT, Settings
from labops.database import AuditEvent, Chunk, Database, Document, User
from labops.retrieval import Embedder


def main():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                name, value = line.split("=", 1)
                os.environ[name.strip()] = value.strip().strip('"').strip("'")
    settings = Settings()
    if settings.ai_mode != "groq":
        raise ValueError("Set LABOPS_AI_MODE=groq before local reindexing")
    embedder, db = Embedder(settings), Database(settings.database_url)
    if db.engine.dialect.name == "sqlite":
        database_path = db.engine.url.database
        backup = settings.var_dir / ("before-local-rag-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".db")
        with sqlite3.connect(database_path) as original, sqlite3.connect(backup) as target:
            original.backup(target)
    with db.session() as session:
        chunks = [(c.id, c.document_id, c.content, c.lab_id) for c in session.scalars(select(Chunk).join(Document,
            Document.id == Chunk.document_id).where(Document.active.is_(True)))]
        admin = session.scalar(select(User.id).where(User.is_admin.is_(True)))
    # Prepare first, then atomically replace vectors. A failed download leaves
    # the current index intact. No generative model calls are needed to migrate.
    prepared = [(key, doc, content, lab, embedder.embed(content)) for key, doc, content, lab in chunks]
    with db.session(serialized=True) as session:
        for key, doc, content, lab, vector in prepared:
            current = session.get(Chunk, key)
            if not current or current.content != content or not session.get(Document, doc).active:
                raise ValueError("Documents changed during indexing; rerun the command")
            current.embedding, current.embedding_provider = vector, embedder.provider
        for lab in {row[3] for row in prepared}:
            session.add(AuditEvent(lab_id=lab, actor_id=admin, action="documents.reembedded",
                detail={"provider": embedder.provider, "chunks": sum(row[3] == lab for row in prepared)}))
    report = {"provider": embedder.provider, "dimensions": embedder.dimensions,
        "chunks": len(prepared), "documents": len({row[1] for row in prepared}), "generative_calls": 0}
    print(json.dumps(report))
    db.engine.dispose()


if __name__ == "__main__":
    main()
