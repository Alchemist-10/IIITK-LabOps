from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, JSON, LargeBinary, String, Text, UniqueConstraint, create_engine, event, text
from pgvector.sqlalchemy import Vector
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.pool import StaticPool


def uid():
    return str(uuid4())


def now():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(Text)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)


class Lab(Base):
    __tablename__ = "labs"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    config: Mapped[dict] = mapped_column(JSON)
    version: Mapped[int] = mapped_column(Integer, default=1)


class Membership(Base):
    __tablename__ = "memberships"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    lab_id: Mapped[str] = mapped_column(ForeignKey("labs.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(20))


class Asset(Base):
    __tablename__ = "assets"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    lab_id: Mapped[str] = mapped_column(ForeignKey("labs.id"), index=True)
    unit_id: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(100))
    model: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(60), index=True)
    status: Mapped[str] = mapped_column(String(30), default="available")
    capabilities: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (UniqueConstraint("lab_id", "unit_id"),)


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    lab_id: Mapped[str] = mapped_column(ForeignKey("labs.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    version: Mapped[int] = mapped_column(Integer, default=1)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    kind: Mapped[str] = mapped_column(String(20), default="policy")
    content: Mapped[str] = mapped_column(Text)
    rules: Mapped[list] = mapped_column(JSON, default=list)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Chunk(Base):
    __tablename__ = "chunks"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    lab_id: Mapped[str] = mapped_column(ForeignKey("labs.id"), index=True)
    content: Mapped[str] = mapped_column(Text)
    page: Mapped[int] = mapped_column(Integer, default=1)
    embedding: Mapped[list] = mapped_column(JSON().with_variant(Vector(768), "postgresql"))
    embedding_provider: Mapped[str] = mapped_column(String(100))


class DocumentOriginal(Base):
    __tablename__ = "document_originals"
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    ocr_pages: Mapped[list] = mapped_column(JSON, default=list)
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False)


class BorrowRequest(Base):
    __tablename__ = "borrow_requests"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    lab_id: Mapped[str] = mapped_column(ForeignKey("labs.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(100))
    payload: Mapped[dict] = mapped_column(JSON)
    plan: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="analyzing")
    lab_version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint("user_id", "lab_id", "idempotency_key"),)


class AnalysisJob(Base):
    __tablename__ = "analysis_jobs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    request_id: Mapped[str] = mapped_column(ForeignKey("borrow_requests.id"), index=True)
    operation_key: Mapped[str] = mapped_column(String(110))
    payload: Mapped[dict] = mapped_column(JSON)
    state: Mapped[str] = mapped_column(String(12), default="queued")
    attempt: Mapped[int] = mapped_column(Integer, default=0)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    response: Mapped[dict | None] = mapped_column(JSON)
    __table_args__ = (UniqueConstraint("request_id", "operation_key"), Index("analysis_jobs_queue", "state", "lease_until", "created_at"))


class AnalysisEvent(Base):
    __tablename__ = "analysis_events"
    job_id: Mapped[str] = mapped_column(ForeignKey("analysis_jobs.id"), primary_key=True)
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True)
    event: Mapped[dict] = mapped_column(JSON)


class Reservation(Base):
    __tablename__ = "reservations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    request_id: Mapped[str] = mapped_column(ForeignKey("borrow_requests.id"), index=True)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id"), index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (UniqueConstraint("request_id", "asset_id"), CheckConstraint("ends_at > starts_at", name="reservation_time_order"))


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    lab_id: Mapped[str] = mapped_column(ForeignKey("labs.id"), index=True)
    request_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    actor_id: Mapped[str] = mapped_column(String(36))
    action: Mapped[str] = mapped_column(String(60))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SpanRecord(Base):
    __tablename__ = "spans"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    trace_id: Mapped[str] = mapped_column(String(40), index=True)
    lab_id: Mapped[str] = mapped_column(String(40), index=True)
    name: Mapped[str] = mapped_column(String(100))
    duration_ms: Mapped[float] = mapped_column(Float)
    attributes: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SchemaRevision(Base):
    __tablename__ = "schema_revision"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)


# Keep each revision additive and explicit. Revision 1 also adopts existing installations.
SCHEMA_TABLES = {
    1: (User, Lab, Membership, Asset, Document, Chunk, BorrowRequest, Reservation, AuditEvent, SpanRecord),
    2: (DocumentOriginal, AnalysisJob, AnalysisEvent),
}


class Database:
    def __init__(self, url):
        options = {"pool_pre_ping": True}
        if url.startswith("sqlite"):
            options["connect_args"] = {"check_same_thread": False, "timeout": 30}
            if ":memory:" in url:
                options["poolclass"] = StaticPool
        self.engine = create_engine(url, **options)
        self.is_postgres = self.engine.dialect.name == "postgresql"
        if not self.is_postgres:
            @event.listens_for(self.engine, "connect")
            def sqlite_setup(connection, _):
                connection.execute("PRAGMA foreign_keys=ON")
                connection.execute("PRAGMA journal_mode=WAL")

    def initialize(self):
        with self.engine.begin() as connection:
            if self.is_postgres:
                # Serialize first-run schema initialization across Cloud Run instances.
                connection.execute(text("SELECT pg_advisory_xact_lock(76843012)"))
                connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
                connection.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
            else:
                connection.exec_driver_sql("BEGIN IMMEDIATE")
            revisions = SchemaRevision.__table__
            revisions.create(connection, checkfirst=True)
            applied = set(connection.execute(revisions.select()).scalars())
            if applied - SCHEMA_TABLES.keys():
                raise RuntimeError("Database schema is newer than this application. Use the matching release.")
            for number, tables in SCHEMA_TABLES.items():
                if number not in applied:
                    Base.metadata.create_all(connection, tables=[table.__table__ for table in tables])
                    connection.execute(revisions.insert().values(id=number))
            if self.is_postgres:
                connection.execute(text("""DO $$ BEGIN
                  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='reservation_no_overlap') THEN
                    ALTER TABLE reservations ADD CONSTRAINT reservation_no_overlap
                    EXCLUDE USING gist (asset_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&) WHERE (active);
                  END IF;
                END $$"""))
                connection.execute(text("""DO $$ BEGIN
                  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='reservation_time_order') THEN
                    ALTER TABLE reservations ADD CONSTRAINT reservation_time_order CHECK (ends_at > starts_at);
                  END IF;
                END $$"""))
            else:
                for operation in ["INSERT", "UPDATE"]:
                    connection.execute(text(f"""CREATE TRIGGER IF NOT EXISTS reservation_guard_{operation.lower()}
                      BEFORE {operation} ON reservations WHEN NEW.active=1 BEGIN
                      SELECT RAISE(ABORT, 'reservation conflict') WHERE NEW.ends_at <= NEW.starts_at
                      OR EXISTS (SELECT 1 FROM reservations r WHERE r.asset_id=NEW.asset_id AND r.active=1
                        AND r.id != NEW.id AND r.starts_at < NEW.ends_at AND r.ends_at > NEW.starts_at);
                    END"""))

    @contextmanager
    def session(self, serialized=False):
        with self.engine.connect() as connection:
            if serialized and not self.is_postgres:
                connection.exec_driver_sql("BEGIN IMMEDIATE")
            with Session(connection, expire_on_commit=False) as session:
                try:
                    yield session
                    session.flush()
                    connection.commit()
                except Exception:
                    connection.rollback()
                    raise
