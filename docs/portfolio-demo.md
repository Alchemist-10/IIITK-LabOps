# LabOps workflow and demo

A student needs two microphones for a sheltered outdoor performance without a 48 V power source. LabOps checks the manuals, explains why one microphone is incompatible, proposes two replacements, and sends the result to a manager. The fixtures and accounts in this walkthrough are synthetic.

## Read the result

| Stage | What to look for |
| --- | --- |
| Retrieve | The proposal includes guidance from the [Music & Events policy](../examples/music/policy.md) and equipment manuals, with source versions and exact passages in **Retrieved guidance**. |
| Verify and replan | The [Studio C48 manual](../examples/music/manual-studio.md) says “Requires 48 V phantom power.” The verifier excludes `MIC-01` and proposes Field D1 units `MIC-02` and `MIC-03`. The [Field D1 manual](../examples/music/manual-field.md) confirms operation without phantom power. |
| Review | The student sees **Awaiting review**. A manager can inspect the equipment list, exclusions, and source passages before approving the reservation. |
| Resolve a conflict | With two open proposals for the same interval and units, the first approval succeeds. The second approval returns HTTP `409` because availability is checked again during approval. |
| Complete the loan | The manager records collection and return. The student can reopen the request to inspect the saved history and current state. |

## How the workflow runs

~~~mermaid
flowchart TD
    Request["Student submits a borrowing request"] --> Queue["Save request and analysis job"]
    Queue --> Research["Research lab policy and manuals with hybrid retrieval"]
    Research --> Inventory["Check inventory and allocate candidate units"]
    Inventory --> Verify{"Verify against sources and event inputs"}
    Verify -->|Incompatible units| Retry{"Can the workflow replan?"}
    Retry -->|Yes| Inventory
    Retry -->|No| Block["Record blocked outcome"]
    Verify -->|Missing or conflicting evidence| Clarify["Ask student for clarification"]
    Verify -->|Supported proposal| Review["Save proposal for manager review"]
    Review -->|Manager approves| Reserve{"Recheck availability in booking transaction"}
    Reserve -->|Available| Loan["Reserve units and track collection and return"]
    Reserve -->|Already reserved| Conflict["Reject competing approval"]
    Queue -.-> Activity["Save activity for stream and replay"]
    Verify -.-> Activity
~~~

- **Evidence.** [Retrieval](../src/labops/retrieval.py) combines BM25 and vector scoring inside the authenticated lab. The [coordinator](../src/labops/agents.py) passes source passages and available units to the [verifier](../src/labops/verification.py).
- **Recovery.** The [job worker](../src/labops/jobs.py) leases persisted jobs. A different worker can retry an expired job from its saved inputs. The stream can replay missed events from its last cursor. The [activity guide](live-activity.md) explains the two recovery paths.
- **Approval.** The [service](../src/labops/service.py) applies role checks and revalidates the proposal inside the reservation transaction. The [PostgreSQL schema](../src/labops/database.py) also enforces non-overlapping reservations.

## Run the scenario

Use Python 3.12 and [uv](https://docs.astral.sh/uv/) from the repository root. The PowerShell commands start an offline demo with a fresh SQLite database and seeded accounts.

~~~powershell
uv sync --frozen --extra dev
$env:LABOPS_ENV = "development"
$env:LABOPS_AI_MODE = "offline"
$env:LABOPS_SEED_DEMO = "true"
$env:LABOPS_DATABASE_URL = "sqlite:///var/portfolio-demo-$([guid]::NewGuid().ToString('N')).db"
uv run python -m uvicorn labops.main:app --host 127.0.0.1 --port 8765
~~~

1. Open http://127.0.0.1:8765, choose **Student desk**, and select **Music & Events**.
2. Request two microphones for a daytime interval. Set **Event location** to **Outdoors**, **Outdoor conditions** to **Dry and sheltered**, and **48 V phantom-power input** to **Unavailable**. Choose **Check and prepare request**.
3. Open **Agent activity history** and find the source passage and the Studio C48 exclusion. Submit a second request for the same two microphones and the same interval before either request is approved.
4. Sign out and choose **Manager desk**. In **Requests**, open the first proposal. Review the cited guidance and choose **Approve reservation**. Attempt to approve the second proposal to see the reservation conflict.
5. Reopen the first reservation and choose **Record collection**, then **Record return**. Reopen it as a student to see the updated status.

## Reproduce the checks

These focused tests use synthetic data and cover citations, replanning, saved activity, a competing approval, the loan lifecycle, and worker recovery.

~~~sh
uv run pytest -q tests/test_activity.py::test_stream_contains_scoped_sources_replanning_and_persistent_history tests/test_activity.py::test_expired_lease_is_reclaimed_and_stale_worker_cannot_publish tests/test_workflows.py::test_approval_rechecks_conflicts_and_is_idempotent tests/test_loan_updates.py::test_loan_updates_and_calendar_follow_authorized_lifecycle
~~~

The walkthrough uses the deterministic offline baseline. The separate [Groq setup](groq.md) uses live agents with local learned embeddings, and the [evaluation section](../README.md#evaluation) describes the scope of the published checks.
