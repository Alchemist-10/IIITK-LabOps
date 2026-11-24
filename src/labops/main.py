from contextlib import asynccontextmanager, ExitStack
from collections import Counter, defaultdict
from pathlib import Path
import json
import math
import time
from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from .agents import Planner, checkpointer
from .activity import ActivityStreams
from .auth import authenticate, password_hash, require_lab, token_for, verify_password
from .config import ROOT, Settings
from .database import Asset, AuditEvent, BorrowRequest, Database, Document, Lab, Membership, SpanRecord, User
from .onboarding import onboard, prepare_bundle, prepare_document, store_document
from .retrieval import Embedder, Retriever
from .schemas import AssetStatusInput, BorrowInput, DecisionInput, LoginInput, MemberInput
from .seed import seed
from .service import BorrowingService, request_view
from .telemetry import setup_telemetry
from .verification import asset_view


def create_app(settings=None):
    settings = settings or Settings()
    db = Database(settings.database_url)
    embedder = Embedder(settings)
    retriever = Retriever(db, embedder)
    tracer, provider = setup_telemetry()
    embedder.tracer = tracer

    @asynccontextmanager
    async def lifespan(app):
        db.initialize()
        seed(db, settings, embedder)
        with ExitStack() as stack:
            saver = stack.enter_context(checkpointer(settings))
            planner = Planner(settings, retriever, saver)
            app.state.service = BorrowingService(db, settings, planner, tracer)
            app.state.activity_streams = stack.enter_context(ActivityStreams())
            yield
        provider.shutdown()
        db.engine.dispose()

    app = FastAPI(title="LabOps", version="0.1.0", lifespan=lifespan)
    app.state.db, app.state.settings = db, settings
    login_attempts = defaultdict(list)

    @app.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; script-src 'self'; connect-src 'self'; frame-ancestors 'none'"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def current_user(authorization: str = Header(default="")):
        if not authorization.startswith("Bearer "):
            raise HTTPException(401, "Sign in to continue")
        with db.session() as session:
            return authenticate(authorization[7:], settings.auth_secret, session)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "mode": settings.ai_mode, "database": db.engine.dialect.name,
            "retrieval": embedder.provider, "demo": settings.seed_demo,
            "models": {"fast": settings.fast_model, "reasoning": settings.reasoning_model}, "routing": settings.routing}

    @app.post("/api/auth/login")
    def login(data: LoginInput, request: Request):
        address = request.client.host if request.client else "unknown"
        instant = time.monotonic()
        login_attempts[address] = [stamp for stamp in login_attempts[address] if instant - stamp < 60]
        if len(login_attempts[address]) >= 20:
            raise HTTPException(429, "Too many login attempts. Try again in one minute.")
        login_attempts[address].append(instant)
        with db.session() as session:
            user = session.scalar(select(User).where(User.email == data.email.lower().strip()))
            if not user or not verify_password(data.password, user.password_hash):
                raise HTTPException(401, "Email or password is incorrect")
            return {"token": token_for(user, settings.auth_secret), "user": {"id": user.id, "name": user.name, "email": user.email, "is_admin": user.is_admin}}

    @app.get("/api/me")
    def me(user=Depends(current_user)):
        return {"id": user.id, "name": user.name, "email": user.email, "is_admin": user.is_admin}

    @app.get("/api/labs")
    def labs(user=Depends(current_user)):
        with db.session() as session:
            rows = session.execute(select(Lab, Membership).join(Membership).where(Membership.user_id == user.id)).all()
            return [{"id": lab.id, "name": lab.name, "config": lab.config, "version": lab.version, "role": membership.role} for lab, membership in rows]

    @app.get("/api/admin/members")
    def members(user=Depends(current_user)):
        if not user.is_admin:
            raise HTTPException(403, "Administrator access required")
        with db.session() as session:
            rows = session.execute(select(User, Membership, Lab).join(Membership, Membership.user_id == User.id).join(Lab, Lab.id == Membership.lab_id)).all()
            return [{"name": person.name, "email": person.email, "lab": lab.name, "role": member.role} for person, member, lab in rows]

    @app.post("/api/admin/members")
    def add_member(payload: MemberInput, user=Depends(current_user)):
        if not user.is_admin:
            raise HTTPException(403, "Administrator access required")
        with db.session(serialized=True) as session:
            if not session.get(Lab, payload.lab_id):
                raise HTTPException(404, "Lab not found")
            person = session.scalar(select(User).where(User.email == payload.email.lower().strip()))
            created = person is None
            if created:
                if len(payload.password) < 14:
                    raise HTTPException(422, "New accounts need a password of at least 14 characters")
                person = User(email=payload.email.lower().strip(), name=payload.name, password_hash=password_hash(payload.password))
                session.add(person)
                session.flush()
            elif payload.password:
                raise HTTPException(409, "This account exists. Leave password blank to assign lab membership without resetting credentials.")
            membership = session.get(Membership, (person.id, payload.lab_id))
            if membership:
                membership.role = payload.role
            else:
                session.add(Membership(user_id=person.id, lab_id=payload.lab_id, role=payload.role))
            session.add(AuditEvent(lab_id=payload.lab_id, actor_id=user.id, action="membership.assigned", detail={"user_id": person.id, "role": payload.role}))
            return {"created_account": created, "name": person.name, "lab_id": payload.lab_id, "role": payload.role}

    @app.get("/api/labs/{lab_id}/assets")
    def assets(lab_id, user=Depends(current_user)):
        with db.session() as session:
            require_lab(session, user, lab_id)
            return [asset_view(a) for a in session.scalars(select(Asset).where(Asset.lab_id == lab_id).order_by(Asset.category, Asset.id))]

    @app.get("/api/labs/{lab_id}/requests")
    def requests(lab_id, user=Depends(current_user)):
        with db.session() as session:
            member = require_lab(session, user, lab_id)
            query = select(BorrowRequest, User).join(User).where(BorrowRequest.lab_id == lab_id)
            if member.role == "student":
                query = query.where(BorrowRequest.user_id == user.id)
            return [request_view(r, person) for r, person in session.execute(query.order_by(BorrowRequest.created_at.desc())).all()]

    @app.patch("/api/labs/{lab_id}/assets/{asset_id}")
    def update_asset(lab_id, asset_id, payload: AssetStatusInput, user=Depends(current_user)):
        with db.session(serialized=True) as session:
            require_lab(session, user, lab_id, manager=True)
            asset = session.get(Asset, asset_id, with_for_update=True)
            if not asset or asset.lab_id != lab_id:
                raise HTTPException(404, "Equipment not found")
            asset.status = payload.status
            lab = session.get(Lab, lab_id, with_for_update=True)
            lab.version += 1
            session.add(AuditEvent(lab_id=lab_id, actor_id=user.id, action="equipment.status_changed", detail={"unit_id": asset.unit_id, "status": asset.status}))
            return asset_view(asset)

    @app.post("/api/labs/{lab_id}/requests")
    def create_request(lab_id, payload: BorrowInput, request: Request, idempotency_key: str = Header(default=""), user=Depends(current_user)):
        return request.app.state.service.create(user, lab_id, payload, idempotency_key)

    @app.put("/api/labs/{lab_id}/requests/{request_id}")
    def revise(lab_id, request_id, payload: BorrowInput, request: Request, user=Depends(current_user)):
        return request.app.state.service.analyze(user, lab_id, request_id, payload)

    @app.post("/api/labs/{lab_id}/requests/stream")
    def stream_create(lab_id, payload: BorrowInput, request: Request, idempotency_key: str = Header(default=""), user=Depends(current_user)):
        if not 1 <= len(idempotency_key) <= 100:
            raise HTTPException(422, "Provide an Idempotency-Key of 1 to 100 characters")
        with db.session() as session:
            require_lab(session, user, lab_id)
        return request.app.state.activity_streams.response(lambda sink:
            request.app.state.service.create(user, lab_id, payload, idempotency_key, event_sink=sink))

    @app.put("/api/labs/{lab_id}/requests/{request_id}/stream")
    def stream_revise(lab_id, request_id, payload: BorrowInput, request: Request, user=Depends(current_user)):
        with db.session() as session:
            require_lab(session, user, lab_id)
            record = session.get(BorrowRequest, request_id)
            if not record or record.lab_id != lab_id or record.user_id != user.id:
                raise HTTPException(404, "Request not found")
            if record.status in {"approved", "collected", "returned", "rejected"}:
                raise HTTPException(409, "This request cannot be revised")
        return request.app.state.activity_streams.response(lambda sink:
            request.app.state.service.analyze(user, lab_id, request_id, payload, event_sink=sink))

    @app.post("/api/labs/{lab_id}/requests/{request_id}/decision")
    def decide(lab_id, request_id, payload: DecisionInput, request: Request, user=Depends(current_user)):
        return request.app.state.service.decide(user, lab_id, request_id, payload.decision, payload.note)

    @app.post("/api/labs/{lab_id}/requests/{request_id}/{action}")
    def transition(lab_id, request_id, action, request: Request, user=Depends(current_user)):
        return request.app.state.service.transition(user, lab_id, request_id, action)

    @app.get("/api/labs/{lab_id}/documents")
    def documents(lab_id, user=Depends(current_user)):
        with db.session() as session:
            require_lab(session, user, lab_id)
            return [{"id": d.id, "name": d.name, "version": d.version, "kind": d.kind, "content": d.content,
                "constraints": len(d.rules)} for d in session.scalars(select(Document).where(Document.lab_id == lab_id, Document.active.is_(True)).order_by(Document.name))]

    @app.post("/api/labs/{lab_id}/documents")
    async def upload_document(lab_id, file: UploadFile, user=Depends(current_user)):
        with db.session() as session:
            require_lab(session, user, lab_id, manager=True)
        try:
            prepared = prepare_document(file.filename or "document.txt", await file.read(10 * 1024 * 1024 + 1), embedder, lab_id)
            with db.session(serialized=True) as session:
                document = store_document(session, lab_id, prepared, embedder)
                lab = session.get(Lab, lab_id, with_for_update=True)
                lab.version += 1
                session.add(AuditEvent(lab_id=lab_id, actor_id=user.id, action="document.updated", detail={"name": document.name, "version": document.version}))
                return {"id": document.id, "version": document.version, "lab_version": lab.version}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/api/admin/labs")
    async def onboarding(config_yaml: UploadFile, inventory_csv: UploadFile, documents: list[UploadFile] = File(), user=Depends(current_user)):
        if not user.is_admin:
            raise HTTPException(403, "Administrator access required")
        try:
            config_data = await config_yaml.read(65537)
            inventory_data = await inventory_csv.read(2 * 1024 * 1024 + 1)
            if len(config_data) > 65536 or len(inventory_data) > 2 * 1024 * 1024 or len(documents) > 20:
                raise ValueError("Bundle exceeds upload limits")
            files = [(f.filename or "document.txt", await f.read(10 * 1024 * 1024 + 1)) for f in documents]
            bundle = prepare_bundle(config_data.decode("utf-8-sig"), inventory_data.decode("utf-8-sig"), files, embedder)
            with db.session(serialized=True) as session:
                lab = onboard(session, bundle, embedder, user.id)
                return {"id": lab.id, "name": lab.name, "units": len(bundle[1]), "documents": len(bundle[2])}
        except (ValueError, UnicodeDecodeError) as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/api/labs/{lab_id}/insights")
    def insights(lab_id, user=Depends(current_user)):
        with db.session() as session:
            require_lab(session, user, lab_id, manager=True)
            spans = list(session.scalars(select(SpanRecord).where(SpanRecord.lab_id == lab_id).order_by(SpanRecord.created_at.desc()).limit(500)))
            # A live session must not present earlier offline timings as live metrics.
            spans = [span for span in spans if span.attributes.get("labops.mode") == settings.ai_mode]
            workflows = [s.duration_ms for s in spans if s.name == "workflow.borrowing"]
            generations = [s for s in spans if s.name.startswith("model.") and s.name != "model.document_extraction"]
            costs = [s.attributes.get("labops.estimated_model_cost_usd") for s in generations]
            known_costs = [cost for cost in costs if cost is not None]
            ordered = sorted(workflows)
            return {"mode": settings.ai_mode, "routing": settings.routing, "workflow_count": len(workflows),
                "p95_ms": ordered[min(len(ordered) - 1, math.ceil(len(ordered) * 0.95) - 1)] if ordered else None,
                "input_tokens": sum(s.attributes.get("gen_ai.usage.input_tokens") or 0 for s in generations),
                "output_tokens": sum(s.attributes.get("gen_ai.usage.output_tokens") or 0 for s in generations),
                "estimated_model_cost_usd": sum(known_costs) if known_costs else None,
                "priced_model_calls": len(known_costs), "model_calls": len(generations),
                "spans": [{"trace_id": s.trace_id, "name": s.name, "duration_ms": s.duration_ms, "attributes": s.attributes} for s in spans]}

    @app.get("/api/labs/{lab_id}/audit")
    def audit(lab_id, user=Depends(current_user)):
        with db.session() as session:
            require_lab(session, user, lab_id, manager=True)
            return [{"action": e.action, "detail": e.detail, "created_at": e.created_at.isoformat()} for e in session.scalars(select(AuditEvent).where(AuditEvent.lab_id == lab_id).order_by(AuditEvent.created_at.desc()).limit(100))]

    @app.get("/api/templates/{slug}/{filename}")
    def template(slug, filename):
        if slug not in {"music", "robotics"} or filename not in {"lab.yaml", "inventory.csv", "policy.md", "manual-studio.md", "manual-field.md", "manual-sensor.md"}:
            raise HTTPException(404)
        path = ROOT / "examples" / slug / filename
        if not path.is_file():
            raise HTTPException(404)
        return FileResponse(path, filename=filename)

    app.mount("/static", StaticFiles(directory=ROOT / "web"), name="static")

    @app.get("/")
    def index():
        return FileResponse(ROOT / "web" / "index.html")

    return app


app = create_app()
