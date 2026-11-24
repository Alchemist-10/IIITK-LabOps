# Live activity implementation plan

Approved design: [live activity](../specs/2026-11-24-live-activity-design.md).

1. Add bounded structured activity events to investigation traces and emit retrieval, allocation, verification, and replan facts from the existing workflow.
2. Persist completed/failed activity without embedding terminal result payloads recursively.
3. Add authorized streaming create/revise endpoints using a bounded worker pool and SSE heartbeats. Keep JSON endpoints working.
4. Build a browser stream parser and a responsive activity panel using escaped source text and real operation states. Preserve activity on completion and handle disconnects without duplicate submission.
5. Test true incremental HTTP delivery, permissions, failures, idempotency, persistence, and fragmented UTF-8 event parsing.
6. Verify the panel with one live Gemini request, run regression checks, and push to the requested repository.
