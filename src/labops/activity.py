"""Display transport for the persistent analysis queue."""
import asyncio
import json
import time

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from .jobs import ACTIVE


def frame(kind, data, sequence=None):
    prefix = f"id: {sequence}\n" if sequence is not None else ""
    return prefix + "event: " + kind + "\ndata: " + json.dumps(data, ensure_ascii=False) + "\n\n"


async def wait_for_check(queue, submission):
    job_id, _, legacy = submission
    if legacy is not None:
        return legacy
    while True:
        job, _ = await run_in_threadpool(queue.snapshot, job_id)
        if job.state == "finished":
            return job.response
        if job.state == "failed":
            error = job.response
            headers = {"X-LabOps-Trace-ID": error["trace_id"]} if error.get("trace_id") else None
            raise HTTPException(error["status"], error["message"], headers=headers)
        await asyncio.sleep(0.2)


def stream_check(queue, job_id, after=0, replay=True, legacy=None):
    async def stream():
        cursor = after
        yield frame("connected", {"job_id": job_id})
        if legacy is not None:
            yield frame("result", legacy)
            return
        last_frame = time.monotonic()
        while True:
            job, events = await run_in_threadpool(queue.snapshot, job_id, cursor if replay else None)
            for row in events:
                cursor = row.sequence
                yield frame("activity", row.event, cursor)
                last_frame = time.monotonic()
            if job.state not in ACTIVE:
                yield frame("result" if job.state == "finished" else "error", job.response)
                return
            if time.monotonic() - last_frame >= 10:
                yield ": keep-alive\n\n"
                last_frame = time.monotonic()
            await asyncio.sleep(0.25)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={
        "Cache-Control": "no-store", "X-Accel-Buffering": "no"})
