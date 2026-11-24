# Live validation — November 24, 2026

LabOps was run locally with the API-key backend, SQLite, Gemini generation, and learned Gemini embeddings. This does not represent a Cloud Run deployment or a real institutional pilot.

## Configuration and index

- Intent, policy research, and inventory investigation: `gemini-3.1-flash-lite`, minimal thinking.
- Evidence verification: `gemini-3.5-flash-lite`, low thinking.
- Embeddings: `gemini-embedding-001`, normalized 768-dimensional vectors, combined with BM25.
- Seven active synthetic documents across Music, Robotics, and the locally onboarded Makers Lab were indexed into 31 chunks. Existing source versions and reservations were preserved; pending proposals require a fresh check after source replacement.
- API authentication and model availability were checked against the configured Google project without exposing its key.

Newer Flash models returned capacity/deadline errors during setup, while the Pro model had no available free-tier quota in this account. The selected routes were tested rather than assumed available. Model IDs and rates remain configurable; there is no automatic fallback to offline results.

## Acceptance smoke test

This six-case report is the baseline recorded before live activity streaming. The later [live activity validation](live-activity.md) also checks the panel and the additional final replacement audit.

The [raw report](../artifacts/live-smoke.json) preserves the final outcome for each case and every attempt:

| Case | Verified outcome |
| --- | --- |
| Two outdoor microphones without phantom power | Replanned away from Studio C48 to two Field D1 units, with exact source quotes |
| Unconfirmed outdoor weather | Requested clarification |
| Wet outdoor performance | Blocked by source policy and equipment constraints |
| Indoor-only sensor requested outdoors | Rejected incompatible units and blocked the unfulfillable allocation |
| Soldering without completed training | Requested training confirmation |
| Indoor recording with compatible 48 V input | Proposed the Studio C48 |

All six cases completed with the expected outcomes and model-invoked guidance/inventory tools. One case initially failed with a provider 503 and passed on retry: seven attempts, six successful attempts, and five of six first attempts passing. Approval, collection, and return were also exercised through the authenticated API.

Observed request times ranged from about 27 to 69 seconds, with a 68.8-second p95 across seven attempts. This is interactive-demo latency, not a low-latency production result. Provider latency and sequential model calls remain optimization work.

The six priced successful attempts have a combined standard paid-rate model estimate of $0.00985615. The overall cost remains unknown because a failed attempt lacks complete usage metadata. Embeddings, infrastructure, caching discounts, and actual free-tier billing are excluded. No routing savings or superiority over a baseline is claimed.

The [isolated ingestion report](../artifacts/live-ingestion.json) checks document extraction and embeddings using the final model configuration. A synthetic Field D1 manual retains its dry-use rule and does not acquire a phantom-power requirement from the phrase “does not require phantom power.” No live source version was changed by that isolated check.

## Scope of the evidence

These are authored synthetic acceptance cases. Exact quote integrity checks source text, not complete semantic faithfulness. The six-case smoke test does not establish general live accuracy, unseen-domain performance, real adoption, or enterprise readiness. The full 100-case live evaluation, independent semantic judging, a controlled routing comparison, and remote trace delivery remain separate validation work.

The offline 100-case regression corpus also passed after the live-integration fixes. Backend tests cover source/configuration disagreements, provider failures without reservations, tool-response history, permissions, concurrency, and separate offline/live metrics. Browser checks covered the equipment desk, filters, request details, desktop/mobile overflow, and accessibility. Automated audits reported no violations on the checked desk and dialog; the select/close contrast checks that the audit could not resolve were checked using computed foreground/background colors.
