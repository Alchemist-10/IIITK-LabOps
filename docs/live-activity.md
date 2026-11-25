# Live agent activity

Submit a request or choose **Update and recheck**. The dialog shows a live activity panel beside the request summary on desktop and below it on mobile.

## What is displayed

- Real start/completion/failure events from the coordinator, policy specialist, inventory specialist, verifier, replanning, and proposal steps.
- The model currently being called and provider-reported token totals as calls finish.
- **Retrieved guidance** with exact excerpts, filenames, source versions, pages, and hybrid retrieval scores. A retrieval score is not a confidence percentage.
- Candidate unit IDs/models and source-backed reasons for excluding units during replanning.
- An additional verifier pass for replacement equipment. Explicit backend facts supply timezone, overnight status, applicable faculty approval, and required training. Unresolved model questions cannot disappear merely because allocation was repeated.

Retrieved passages are distinct from verified constraints. Model review questions are labeled as such. The panel does not expose hidden chain of thought, raw prompts, API keys, or another lab's documents, and does not simulate step durations.

The result opens the existing request details with **Agent activity history** expanded. Reopening a request shows the saved history as **RECORDED**, not a new live execution. Older requests created before this feature do not acquire a fabricated history.

## Transport and persistence

The browser uses authenticated `fetch` and a UTF-8 SSE reader:

- `POST /api/labs/{lab_id}/requests/stream`: create, with `Idempotency-Key`.
- `PUT /api/labs/{lab_id}/requests/{request_id}/stream`: revise an owned, editable request.
- Existing JSON endpoints remain available and also persist activity for new analyses.

Authentication, membership, ownership, and input checks precede stream creation. SSE frames are `connected`, `activity`, and a terminal `result` or `error`. Activity includes `run.started`, operation starts/completions/failures, retrieval results, candidate allocations, verification findings, and replan events. Every activity event has an ordered ID, trace ID, UTC timestamp, and elapsed milliseconds. A terminal result is not stored recursively inside its own activity history.

The application permits four streaming workers per process. Each trace records at most 256 activity events with an explicit truncation marker; buffers are bounded and idle connections receive heartbeats. Idempotent replay returns the stored result without another analysis. A display callback failure does not change business decisions.

Closing the panel leaves the local server checking the request. If the connection is interrupted, the UI directs the user to Requests instead of automatically starting another paid analysis. A known provider failure preserves the activity and permits an explicit retry against the same request ID. A background result cannot replace a newly opened form or render under a different signed-in account/lab.

Groq live mode is also supported: agent status and model spans use the active provider, and retrieval passages identify the local learned embedding provider. See [Groq setup](groq.md).

Generation calls allow 60 seconds per attempt. Transport failures and provider 500/502/503/504 responses receive one application-controlled retry, shown as **Gemini retry** in the live and saved timeline. SDK generation retries are disabled to avoid multiplying attempts. Each attempt has its own model span; partial answers are discarded before retry, and tools execute only after a complete response. Short rate limits are retried only when Google supplies a cooldown below 60 seconds; the panel displays the wait. Daily quotas, zero quotas, authentication failures, and validation failures are not automatically retried. Provider failure remains possible after the bounded retry; the UI reports it rather than switching silently to an offline result.

Streams attach to the current server process. Finished histories persist in the request plan, but this feature does not add distributed job resumption after server termination. Production hosting must provide worker CPU after client disconnect or use a durable job service. Cloud deployment and remote trace delivery remain separate work.

## Validation

The [live activity report](../artifacts/live-activity.json) records a real Gemini-backed browser run. The panel displayed the Operations agent and seven retrieved passages while the final result was still pending. A subsequent revision exercised the final replacement audit and produced MIC-02/MIC-03 with a cited Studio C48 exclusion and no remaining clarification issues.

Automated tests cover incremental delivery over a real HTTP socket before paused analysis is released, client disconnect without cancellation/duplication, authorization, idempotent replay, provider failures, same-ID retry, bounded history/worker capacity, and preservation of final-pass model questions. Browser parser tests cover split UTF-8/CRLF frames, incomplete streams, terminal errors, and absence of automatic resubmission. The existing 100 offline acceptance cases passed. Desktop/mobile browser checks found no horizontal overflow, and the checked activity view had no automated accessibility violations.
