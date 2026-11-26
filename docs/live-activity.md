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

The application runs up to four jobs per process. Each trace records at most 256 activity events with an explicit truncation marker. Idle connections receive heartbeats. Idempotent replay returns the stored result without another analysis. Display transport is separate from business decisions.

Closing the panel leaves the worker checking the request. If reconnection attempts are exhausted, the UI directs the user to Requests. A known provider failure preserves the activity and permits an explicit retry against the same request ID. A background result cannot replace a newly opened form or render under a different signed-in account/lab.

Groq live mode is also supported: agent status and model spans use the active provider, and retrieval passages identify the local learned embedding provider. See [Groq setup](groq.md).

Generation calls allow 60 seconds per attempt. Transport failures and provider 500/502/503/504 responses receive one application-controlled retry, shown as **Gemini retry** in the live and saved timeline. SDK generation retries are disabled to avoid multiplying attempts. Each attempt has its own model span; partial answers are discarded before retry, and tools execute only after a complete response. Short rate limits are retried only when Google supplies a cooldown below 60 seconds; the panel displays the wait. Daily quotas, zero quotas, authentication failures, and validation failures are not automatically retried. Provider failure remains possible after the bounded retry; the UI reports it rather than switching silently to an offline result.

Submissions create a request and a job in one database transaction. The stream announces its `job_id` in `connected` and identifies each activity frame with an SSE `id`. Rejoin with `GET /api/labs/{lab_id}/analysis/{job_id}/events?after={id}`. Access requires both lab membership and request ownership. The UI reconnects with GET and the last displayed event cursor. Reopening an active request under Requests replays the check from the beginning.

Each worker holds a 45-second database lease and renews it every eight seconds. On PostgreSQL, `FOR UPDATE SKIP LOCKED` lets multiple workers safely claim jobs. An expired job can restart from its saved inputs with a fresh graph run and a new attempt number. A stale worker cannot append events or commit a proposal. The final proposal, trace summaries, and job result commit together. A check that loses its worker three times ends with an error and remains available for a manual recheck. Provider errors retain their original retry limits. Manager approval and reservation transactions are separate from analysis recovery.

Under Cloud Run, set instance-based billing and at least one minimum instance or provide a separate continuously running worker. This keeps queue processing available after the browser disconnects. A lost worker may have sent provider calls before it stopped, so provider calls can repeat during recovery.

## Validation

The [live activity report](../artifacts/live-activity.json) records a real Gemini-backed browser run. The panel displayed the Operations agent and seven retrieved passages while the final result was still pending. A subsequent revision exercised the final replacement audit and produced MIC-02/MIC-03 with a cited Studio C48 exclusion and no remaining clarification issues.

Automated tests cover incremental delivery over a real HTTP socket, client disconnect and rejoin, authorization, idempotent submissions, provider failures, stale-worker fencing, expired-lease recovery, and final-pass model questions. Browser parser tests cover split UTF-8/CRLF frames, incomplete streams, terminal errors, cursor-based reconnection, and duplicate suppression. The historical activity report includes the desktop and mobile checks from the original panel release.
