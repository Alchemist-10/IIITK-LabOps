"""Database-backed analysis queue. Only the current lease can publish a proposal."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import logging
from threading import Event, Thread

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select

from .auth import require_lab
from .database import AnalysisEvent, AnalysisJob, BorrowRequest, Lab, User, now
from .schemas import BorrowInput
from .service import LeaseLost, request_view

logger = logging.getLogger(__name__)
ACTIVE = ("queued", "running")
IMMUTABLE = {"approved", "collected", "returned", "rejected"}
MAX_ATTEMPTS = 3
LEASE_DURATION = timedelta(seconds=45)


class JobLease:
    def __init__(self, db, job_id, attempt):
        self.db, self.job_id, self.attempt = db, job_id, attempt

    def check(self, session):
        job = session.get(AnalysisJob, self.job_id, with_for_update=True)
        if job.state != "running" or job.attempt != self.attempt or job.lease_until.replace(tzinfo=now().tzinfo) <= now():
            raise LeaseLost()
        return job

    def renew(self):
        with self.db.session(serialized=True) as session:
            self.check(session).lease_until = now() + LEASE_DURATION

    def emit(self, event):
        with self.db.session(serialized=True) as session:
            self.check(session)
            session.add(AnalysisEvent(job_id=self.job_id, sequence=self.attempt * 1000 + event["id"],
                event=event))

    def finish(self, session, state, response):
        job = self.check(session)
        job.state, job.response, job.lease_until = state, response, None


class AnalysisQueue:
    def __init__(self, db, service, workers=4):
        self.db, self.service, self.workers = db, service, workers
        self.wake = Event()
        self.stop = Event()

    def __enter__(self):
        self.pool = ThreadPoolExecutor(max_workers=self.workers, thread_name_prefix="labops-job")
        self.thread = Thread(target=self.dispatch, name="labops-queue", daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.wake.set()
        self.thread.join()

    def submit(self, user, lab_id, payload, key, request_id=None):
        if not 1 <= len(key) <= 100:
            raise HTTPException(422, "Provide an Idempotency-Key of 1 to 100 characters")
        data = payload.model_dump(mode="json")
        with self.db.session(serialized=True) as session:
            require_lab(session, user, lab_id)
            # Serialize submissions by this requester, including creation before a request row exists.
            session.get(User, user.id, with_for_update=True)
            if request_id:
                record = session.get(BorrowRequest, request_id, with_for_update=True)
                if not record or record.lab_id != lab_id or record.user_id != user.id:
                    raise HTTPException(404, "Request not found")
                operation = "revise:" + key
            else:
                record = session.scalar(select(BorrowRequest).where(BorrowRequest.lab_id == lab_id,
                    BorrowRequest.user_id == user.id, BorrowRequest.idempotency_key == key).with_for_update())
                operation = "initial"
            if record:
                existing = session.scalar(select(AnalysisJob).where(AnalysisJob.request_id == record.id,
                    AnalysisJob.operation_key == operation))
                if existing:
                    if existing.payload != data:
                        raise HTTPException(409, "This idempotency key was used with different request data")
                    return existing.id, existing.state not in ACTIVE, None
                if not request_id:
                    if record.payload != data:
                        raise HTTPException(409, "This idempotency key was used with different request data")
                    if record.status != "analyzing":
                        return None, True, request_view(record, user)  # Before the queue was introduced.
                elif record.status in IMMUTABLE:
                    raise HTTPException(409, "This request cannot be revised")
                if session.scalar(select(AnalysisJob.id).where(AnalysisJob.request_id == record.id,
                        AnalysisJob.state.in_(ACTIVE)).limit(1)):
                    raise HTTPException(409, "A check is already running for this request. Rejoin it from Requests.")
            pending = session.scalar(select(func.count()).select_from(AnalysisJob).join(BorrowRequest).where(
                BorrowRequest.user_id == user.id, AnalysisJob.state.in_(ACTIVE)))
            if pending >= 8:
                raise HTTPException(429, "You already have eight checks waiting or running.", headers={"Retry-After": "10"})
            if not record:
                record = BorrowRequest(lab_id=lab_id, user_id=user.id, idempotency_key=key, payload=data,
                    lab_version=session.get(Lab, lab_id).version)
                session.add(record)
                session.flush()
            job = AnalysisJob(request_id=record.id, operation_key=operation, payload=data)
            session.add(job)
            session.flush()
            job_id = job.id
        self.wake.set()
        return job_id, False, None

    def claim(self):
        with self.db.session(serialized=True) as session:
            job = session.scalar(select(AnalysisJob).where(or_(AnalysisJob.state == "queued",
                and_(AnalysisJob.state == "running", AnalysisJob.lease_until <= now())))
                .order_by(AnalysisJob.created_at, AnalysisJob.id).limit(1).with_for_update(skip_locked=True))
            if not job:
                return None
            job.attempt += 1
            job.state, job.lease_until = "running", now() + LEASE_DURATION
            return JobLease(self.db, job.id, job.attempt)

    def dispatch(self):
        running = {}
        # Keep renewing active jobs during a graceful shutdown. A process kill is handled by lease expiry.
        with self.pool:
            while running or not self.stop.is_set():
                try:
                    for future, lease in list(running.items()):
                        if future.done():
                            del running[future]
                            future.result()
                        elif lease.next_renew <= now():
                            try:
                                lease.renew()
                            except LeaseLost:
                                pass
                            lease.next_renew = now() + timedelta(seconds=8)
                    while not self.stop.is_set() and len(running) < self.workers and (lease := self.claim()):
                        lease.next_renew = now() + timedelta(seconds=8)
                        future = self.pool.submit(self.run, lease)
                        future.add_done_callback(lambda _: self.wake.set())
                        running[future] = lease
                except Exception:
                    logger.exception("Analysis queue dispatch failed; will retry")
                self.wake.wait(0.4)
                self.wake.clear()

    def run(self, lease):
        with self.db.session() as session:
            job = session.get(AnalysisJob, lease.job_id)
            record = session.get(BorrowRequest, job.request_id)
            user = session.get(User, record.user_id)
        try:
            if lease.attempt > MAX_ATTEMPTS:
                raise HTTPException(503, "The worker restarted too many times. Recheck this request from Requests.")
            self.service.analyze(user, record.lab_id, record.id, BorrowInput.model_validate(job.payload), lease)
        except LeaseLost:
            return
        except HTTPException as exc:
            # Provider failures already commit their error and trace with the request. Other failures land here.
            self.fail(lease, record.id, str(exc.detail), exc.status_code)
        except Exception:
            logger.exception("Analysis job failed")
            self.fail(lease, record.id, "The check could not finish. Recheck this request from Requests.", 500)

    def fail(self, lease, request_id, message, status):
        try:
            with self.db.session(serialized=True) as session:
                record = session.get(BorrowRequest, request_id, with_for_update=True)
                lease.finish(session, "failed", {"message": message, "status": status})
                if record.status == "analyzing":
                    record.status, record.updated_at = "analysis_failed", now()
        except LeaseLost:
            pass

    def authorize(self, user, lab_id, job_id):
        with self.db.session() as session:
            require_lab(session, user, lab_id)
            job = session.get(AnalysisJob, job_id)
            record = session.get(BorrowRequest, job.request_id) if job else None
            if not record or record.user_id != user.id or record.lab_id != lab_id:
                raise HTTPException(404, "Check not found")

    def snapshot(self, job_id, after=None):
        with self.db.session() as session:
            job = session.get(AnalysisJob, job_id)
            events = []
            if after is not None:
                events = list(session.scalars(select(AnalysisEvent).where(AnalysisEvent.job_id == job_id,
                    AnalysisEvent.sequence > after).order_by(AnalysisEvent.sequence)))
            return job, events
