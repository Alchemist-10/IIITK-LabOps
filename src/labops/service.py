from datetime import datetime, timezone
from uuid import uuid4
import hashlib
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from .auth import require_lab
from .database import Asset, AuditEvent, BorrowRequest, Lab, Reservation, SpanRecord, User, now
from .schemas import BorrowInput
from .telemetry import InvestigationTrace
from .verification import available_assets, verify


def request_view(request, user=None):
    return {"id": request.id, "lab_id": request.lab_id, "user_id": request.user_id,
        "user_name": user.name if user else None, "payload": request.payload, "plan": request.plan,
        "status": request.status, "created_at": request.created_at.isoformat(), "updated_at": request.updated_at.isoformat()}


class BorrowingService:
    def __init__(self, db, settings, planner, tracer):
        self.db, self.settings, self.planner, self.tracer = db, settings, planner, tracer

    def create(self, user, lab_id, payload, key, event_sink=None):
        if not 1 <= len(key) <= 100:
            raise HTTPException(422, "Provide an Idempotency-Key of 1 to 100 characters")
        with self.db.session(serialized=True) as session:
            require_lab(session, user, lab_id)
            if self.db.is_postgres:
                scoped_key = (user.id + ":" + lab_id + ":" + key).encode()
                lock_key = int.from_bytes(hashlib.sha256(scoped_key).digest()[:8], "big") % (2**63)
                session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_key})
            existing = session.scalar(select(BorrowRequest).where(BorrowRequest.lab_id == lab_id,
                BorrowRequest.user_id == user.id, BorrowRequest.idempotency_key == key))
            if existing:
                if existing.payload != payload.model_dump(mode="json"):
                    raise HTTPException(409, "This idempotency key was used with different request data")
                return request_view(existing, user)
            lab = session.get(Lab, lab_id)
            request = BorrowRequest(lab_id=lab_id, user_id=user.id, idempotency_key=key,
                payload=payload.model_dump(mode="json"), lab_version=lab.version)
            session.add(request)
            session.flush()
            request_id = request.id
        return self.analyze(user, lab_id, request_id, event_sink=event_sink)

    def analyze(self, user, lab_id, request_id, revised_payload=None, event_sink=None):
        trace = InvestigationTrace(self.tracer, lab_id, self.settings.ai_mode, event_sink=event_sink)
        try:
            with self.db.session() as session:
                require_lab(session, user, lab_id)
                request = session.get(BorrowRequest, request_id)
                if not request or request.lab_id != lab_id or request.user_id != user.id:
                    raise HTTPException(404, "Request not found")
                if request.status in {"approved", "collected", "returned", "rejected"}:
                    raise HTTPException(409, "This request cannot be revised")
                lab = session.get(Lab, lab_id)
                payload = revised_payload or BorrowInput.model_validate(request.payload)
                trace.emit("run.started", request_id=request_id, mode=self.settings.ai_mode)
                revision = request.plan.get("analysis_revision", 0) + 1
                thread_id = lab_id + ":" + request_id + ":" + str(revision)
                plan = self.planner.analyze(session, lab, payload, trace, thread_id)
                plan["analysis_revision"] = revision
                plan["activity"] = list(trace.events)
                lab_version = lab.version
            with self.db.session(serialized=True) as session:
                request = session.get(BorrowRequest, request_id, with_for_update=True)
                # Prevent two analyses from overwriting a newer revision or approved record.
                if request.status in {"approved", "collected", "returned", "rejected"} or request.plan.get("analysis_revision", 0) >= revision:
                    raise HTTPException(409, "Request changed during analysis. Reload it.")
                request.payload, request.plan = payload.model_dump(mode="json"), plan
                request.status, request.lab_version, request.updated_at = plan["status"], lab_version, now()
                session.add(AuditEvent(lab_id=lab_id, request_id=request.id, actor_id=user.id,
                    action="request.analyzed", detail={"status": request.status, "mode": self.settings.ai_mode, "revision": revision}))
                response = request_view(request, user)
            return response
        except HTTPException:
            raise
        except Exception as exc:
            code = getattr(exc, "code", None)
            provider = "Groq" if self.settings.ai_mode == "groq" else "Gemini"
            message = "Analysis failed (" + type(exc).__name__ + "). Check provider configuration or retry."
            import httpx
            if isinstance(exc, httpx.TimeoutException):
                message = f"{provider} did not respond within the time limit after a retry. Your request is saved; try checking it again shortly."
            elif isinstance(exc, httpx.TransportError):
                message = f"The server could not maintain its connection to {provider}. Your request is saved; check network access and try again."
            if code == 429:
                message = ("Groq quota reached. Check Groq Console limits or wait for quota recovery." if self.settings.ai_mode == "groq" else "Gemini quota reached. Check AI Studio usage or wait for the quota to reset.")
            elif code in {500, 502, 503, 504}:
                message = f"{provider} is temporarily unavailable. Please retry this request."
            elif code in {401, 403}:
                message = f"{provider} access was denied. Check the server's API key and model permissions."
            trace.emit("run.failed", request_id=request_id, message=message + " No booking was made.")
            with self.db.session(serialized=True) as session:
                request = session.get(BorrowRequest, request_id)
                if request and request.status in {"analyzing", "analysis_failed"}:
                    request.status = "analysis_failed"
                    request.plan = {**request.plan, "activity": list(trace.events), "trace_id": trace.id, "mode": self.settings.ai_mode}
                elif request and request.status in {"proposed", "blocked", "needs_clarification"}:
                    request.plan = {**request.plan, "last_attempt": {"status": "failed", "activity": list(trace.events), "trace_id": trace.id}}
            raise HTTPException(503, message + " No booking was made.", headers={"X-LabOps-Trace-ID": trace.id}) from exc
        finally:
            self.persist_trace(trace)

    def persist_trace(self, trace):
        with self.db.session() as session:
            for record in trace.records:
                session.add(SpanRecord(trace_id=trace.id, lab_id=trace.lab_id, **record))

    def decide(self, user, lab_id, request_id, decision, note=""):
        trace = InvestigationTrace(self.tracer, lab_id, self.settings.ai_mode)
        thread_id = None
        try:
            with self.db.session(serialized=True) as session:
                require_lab(session, user, lab_id, manager=True)
                request = session.get(BorrowRequest, request_id, with_for_update=True)
                if not request or request.lab_id != lab_id:
                    raise HTTPException(404, "Request not found")
                if request.status == ("approved" if decision == "approve" else "rejected"):
                    return request_view(request, session.get(User, request.user_id))
                if request.status != "proposed":
                    raise HTTPException(409, "Only a verified proposal can be reviewed")
                lab = session.get(Lab, lab_id)
                if request.lab_version != lab.version:
                    raise HTTPException(409, "Lab guidance changed. The student must recheck the proposal.")
                thread_id = request.plan["thread_id"]
                with trace.span("booking." + decision):
                    if decision == "approve":
                        payload = BorrowInput.model_validate(request.plan["payload"])
                        selected = request.plan["selected"]
                        if not selected:
                            raise HTTPException(409, "Proposal has no equipment")
                        # Stable row-lock ordering prevents deadlocks and serializes competing approvals.
                        list(session.scalars(select(Asset).where(Asset.id.in_(selected)).order_by(Asset.id).with_for_update()))
                        checks = verify(session, lab, payload, selected)
                        if checks["issues"]:
                            raise HTTPException(409, "Proposal needs re-verification before approval")
                        available = {a.id for a in available_assets(session, lab_id, payload)}
                        if not set(selected).issubset(available):
                            raise HTTPException(409, "Equipment availability changed. Recheck this request.")
                        expected = sum(need.quantity for need in payload.items)
                        if len(set(selected)) != expected:
                            raise HTTPException(409, "Equipment allocation does not satisfy the request")
                        for asset_id in selected:
                            session.add(Reservation(request_id=request.id, asset_id=asset_id,
                                starts_at=payload.starts_at, ends_at=payload.ends_at, active=True))
                        request.status = "approved"
                    else:
                        request.status = "rejected"
                    request.updated_at = now()
                    session.add(AuditEvent(lab_id=lab_id, request_id=request.id, actor_id=user.id,
                        action="request." + request.status, detail={"note": note}))
                    session.flush()
                    response = request_view(request, session.get(User, request.user_id))
            # The business transaction is authoritative; framework checkpoint synchronization is recoverable.
            try:
                with self.db.session() as session:
                    self.planner.resume(session, session.get(Lab, lab_id), trace, thread_id, response["status"])
            except Exception:
                response["checkpoint_sync_pending"] = True
            return response
        except IntegrityError as exc:
            raise HTTPException(409, "A competing request reserved this equipment. Recheck availability.") from exc
        finally:
            self.persist_trace(trace)

    def transition(self, user, lab_id, request_id, action):
        with self.db.session(serialized=True) as session:
            require_lab(session, user, lab_id, manager=True)
            request = session.get(BorrowRequest, request_id, with_for_update=True)
            if not request or request.lab_id != lab_id:
                raise HTTPException(404, "Request not found")
            transitions = {"collect": ("approved", "collected"), "return": ("collected", "returned")}
            if action not in transitions or request.status != transitions[action][0]:
                raise HTTPException(409, "Invalid loan transition")
            request.status = transitions[action][1]
            request.updated_at = now()
            if action == "return":
                for reservation in session.scalars(select(Reservation).where(Reservation.request_id == request.id)):
                    reservation.active = False
            session.add(AuditEvent(lab_id=lab_id, request_id=request.id, actor_id=user.id, action="loan." + action))
            return request_view(request, session.get(User, request.user_id))
