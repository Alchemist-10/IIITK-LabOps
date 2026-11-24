# Live agent activity in LabOps

## User outcome

While a borrowing request is being checked, the student can see the current agent, actual retrieved citations, proposed units, verification findings, and replanning directly in the request dialog. The completed request retains an activity history. The existing equipment-desk visual language and manager approval workflow remain in place.

## Selected approach

Use a server-sent event response over authenticated `fetch` for request creation and revision. This fits the existing Python/FastAPI and buildless browser application without a new service or frontend framework.

Alternatives considered: polling would need a separate job-start API and shared live-event storage; WebSockets would add connection/authentication machinery without a two-way interaction requirement. Neither is needed for this feature.

## What the panel shows

- Current agent and completed/failed stages, with actual elapsed times.
- Coordinator, policy research, inventory investigation, verification, and each replan pass.
- Model/tool activity labels and measured usage after each model call finishes.
- Retrieved guidance cards containing exact excerpts, filename, source version, page, and retrieval score. Retrieved evidence is labeled separately from verified constraints.
- Candidate equipment and subsequent replacements, including the source-backed reason for exclusions.
- Final proposal, clarification, blocked outcome, or actionable provider error.

This is observable execution activity and sourced findings. It does not expose hidden model reasoning, credentials, raw prompts, or unrelated labs' documents. No timer simulates progress or invents agent messages.

## Interaction

Submitting a new or revised request opens the activity panel inside the existing dialog. On wide screens it sits beside the form; on narrow screens it stacks below a compact request summary. Running, completed, and failed states use text and icons as well as color. The final result opens the existing proposal details, with an expandable activity history available there.

The user can close the dialog while the server finishes the analysis; closing is not represented as cancellation. A completed older submission must not replace a newly opened form or expose results after a different account signs in. Disconnects explain that the request may still be running and offer a route back to Requests instead of automatically creating a duplicate job.

## Backend contract

Add streaming siblings of the existing create/revise endpoints. Authenticate and validate lab membership, request ownership, and input before starting work. Preserve existing JSON endpoints and idempotency behavior.

Add an optional event callback to the existing investigation trace. Span entry/exit emits operation events; retrieval and workflow nodes emit bounded, structured evidence/allocation/verification events. Existing authorization and deterministic booking guards remain authoritative.

Use a bounded worker pool and per-stream event buffer. Heartbeats keep an idle connection open while the model is running. Terminal events report the result or sanitized failure. No automatic client retry starts another paid analysis. Persist a bounded activity history in the existing request plan when the run finishes, including failed-attempt history where appropriate; terminal result payloads are not recursively stored inside their own history.

The live stream is attached to the current server process. It is not a new durable distributed job system or a guarantee of resuming an interrupted model call after server termination. Completed proposals, audits, and their stored histories remain persistent.

## Verification

- Prove over a real local HTTP connection that the first activity event arrives before a deliberately paused analysis completes.
- Exercise retrieved quotes and replan events against the existing offline fixture workflow.
- Check authorization before streaming, idempotent replay, provider failures, bounded buffering, and persisted history without recursive payloads.
- Check the browser stream parser with split UTF-8/chunk boundaries and error frames.
- Verify desktop/mobile panel layout and request-result navigation in the browser, then run one real Gemini request to observe live citations and replanning.
- Run the existing regression checks, commit the completed change, and push to the previously requested repository.
