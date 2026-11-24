"""Authenticated, bounded display transport; the borrowing service owns all decisions."""
from concurrent.futures import ThreadPoolExecutor
import json
from queue import Queue, Empty
from threading import BoundedSemaphore
from fastapi import HTTPException
from fastapi.responses import StreamingResponse


def frame(kind, data):
    return "event: " + kind + "\ndata: " + json.dumps(data, ensure_ascii=False) + "\n\n"


class ActivityStreams:
    def __init__(self, workers=4):
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="labops-activity")
        self.slots = BoundedSemaphore(workers)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.pool.shutdown(wait=True)

    def response(self, analyze):
        if not self.slots.acquire(blocking=False):
            raise HTTPException(429, "All live checks are busy. Try again shortly.", headers={"Retry-After": "10"})
        # Each trace emits at most 256 events, plus a terminal frame and sentinel.
        events = Queue(maxsize=512)

        def work():
            try:
                result = analyze(lambda event: events.put_nowait(("activity", event)))
                events.put_nowait(("result", result))
            except HTTPException as exc:
                events.put_nowait(("error", {"message": exc.detail, "status": exc.status_code}))
            except Exception:
                events.put_nowait(("error", {"message": "The check could not finish. Open Requests to inspect its status.", "status": 500}))
            finally:
                events.put_nowait(None)
                self.slots.release()

        try:
            self.pool.submit(work)
        except Exception:
            self.slots.release()
            raise

        def stream():
            yield frame("connected", {"message": "Activity connection ready"})
            while True:
                try:
                    event = events.get(timeout=10)
                except Empty:
                    yield ": keep-alive\n\n"
                    continue
                if event is None:
                    return
                yield frame(*event)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={
            "Cache-Control": "no-store", "X-Accel-Buffering": "no"})
