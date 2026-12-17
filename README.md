<p align="center"><img src="web/icon.svg" width="56" height="56" alt="LabOps logo"></p>
<h1 align="center">LabOps</h1>
<p align="center"><strong>Equipment borrowing with cited guidance and manager approval.</strong></p>

<p align="center">
  <a href="docs/portfolio-demo.md"><strong>Walkthrough</strong></a> ·
  <a href="#quick-start">Run locally</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#evaluation">Evaluation</a>
</p>

<p align="center">
  <a href="https://github.com/Alchemist-10/IIITK-LabOps/actions/workflows/ci.yml"><img src="https://github.com/Alchemist-10/IIITK-LabOps/actions/workflows/ci.yml/badge.svg?branch=main" alt="LabOps quality gate"></a>
</p>

LabOps checks a borrowing request against lab policies, equipment manuals, and inventory. It cites the guidance behind its proposal, revises incompatible selections, and gives a manager the evidence needed to approve the reservation.

## See a request in action

A student requests **two microphones for a sheltered outdoor event** with no 48 V phantom power. LabOps cites the Studio C48 manual, excludes `MIC-01`, and proposes Field D1 units `MIC-02` and `MIC-03` for manager review.

<p align="center">
  <a href="docs/screenshots/labops-equipment-desk.jpg"><img src="docs/screenshots/labops-equipment-desk.jpg" width="820" alt="LabOps manager dashboard showing available equipment, the review queue with one microphone request, active loans, and source documents"></a>
</p>

[Follow the full demo](docs/portfolio-demo.md) to see the cited replanning, a competing approval, and equipment collection and return. The demo uses synthetic fixtures and runs without model credentials.

| Cited proposal | Agent timeline | Versioned source |
| :---: | :---: | :---: |
| [![Two Field D1 microphones proposed after Studio C48 was excluded](docs/verification-preview.jpg)](docs/verification-preview.jpg) | [![Recorded policy, inventory, compatibility, and replanning steps above the manager approval controls](docs/screenshots/labops-agent-timeline.jpg)](docs/screenshots/labops-agent-timeline.jpg) | [![Expanded Studio C48 manual showing the 48 V phantom power requirement](docs/screenshots/labops-source-manual.jpg)](docs/screenshots/labops-source-manual.jpg) |

## Quick start

From a fresh checkout, use **Python 3.12** and **uv**.

~~~sh
uv sync --frozen --extra dev
uv run uvicorn labops.main:app --host 127.0.0.1 --port 8765
~~~

Open [the local workspace](http://127.0.0.1:8765) and choose **Student desk** or **Manager desk**. The default offline demo uses deterministic verification and BM25 with hash-vector retrieval.

<details>
<summary>Windows setup without uv</summary>

~~~powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
~~~

The development accounts are `aarav@labops.demo` and `meera@labops.demo`. Both use the password `labops-demo`.

</details>

For live model calls, see [Groq with local learned embeddings](docs/groq.md) or the [Gemini and deployment configuration](docs/deployment.md).

## What LabOps does

| Capability | Behind the scenes |
| --- | --- |
| **Find and verify evidence** | Lab-scoped hybrid retrieval, LangGraph research and inventory steps, and cited checks for power, environment, and conflicting guidance. Unresolved inputs go back to the student for clarification. |
| **Keep checks recoverable** | Server-sent events stream progress and retrieved passages. Saved events replay after a reconnect. A different worker can restart a check from saved inputs after its lease expires. |
| **Guard reservations** | Managers review proposals and record loans. Approval rechecks availability inside a transaction, and PostgreSQL enforces non-overlapping bookings. Role checks govern inventory changes, loan updates, and calendar downloads. |
| **Onboard labs and publish guidance** | Validated YAML, inventory CSV, and PDF, Markdown, or text files configure a lab. Managers compare OCR output from scanned manuals with the original before publishing a source version. |
| **Inspect system behavior** | OpenTelemetry traces capture agent and tool activity. Live model spans include provider timing and token counts, with optional cost estimates. |

To see scanned guidance change the result, upload the [synthetic scanned manual](tests/fixtures/scanned-manual.pdf) from the **Evidence library** as a manager in a fresh demo database. Poppler and Tesseract are required. Publish it after review, then rerun the outdoor scenario to see the new restriction on the Field D1.

## Architecture

~~~mermaid
flowchart TD
  UI["Student and manager workspace"] --> API["FastAPI · role checks"]
  API --> Queue["Persist request and analysis job"]
  Queue --> Research["LangGraph · policy retrieval and inventory"]
  Research --> Verify{"Verify candidates against sources"}
  Verify -->|Replan within limits| Research
  Verify -->|Missing or conflicting evidence| Clarify["Ask for clarification"]
  Verify -->|Incompatible after replanning| Block["Record blocked outcome"]
  Verify -->|Supported proposal| Review["Manager review"]
  Review -->|Approve| Reserve["Recheck and reserve in a transaction"]
  Research --> DB[("PostgreSQL · pgvector")]
  Reserve --> DB
  Queue -.-> Trace["Saved activity · OpenTelemetry"]
  Verify -.-> Trace
~~~

The job queue preserves inputs and fences stale workers. The booking transaction applies role, inventory, and overlap checks independently of model results. [System design](docs/design.md) · [Activity stream and recovery](docs/live-activity.md)

## Evaluation

| Check | What was measured |
| --- | --- |
| [Offline evaluation](artifacts/evaluation-offline.json) | **100 synthetic scenarios** across 20 authored families. The gate checks outcomes, issue codes, required replanning, and exact source quotations. |
| [Live Gemini smoke run](docs/live-validation.md) | **6 synthetic cases completed across 7 attempts**, including one provider failure and retry, on November 24, 2026. [Raw report](artifacts/live-smoke.json) |
| [CI quality gate](.github/workflows/ci.yml) | API and browser stream tests, offline evaluation, PostgreSQL/pgvector integration, and the container OCR toolchain. |

The offline and live reports cover the synthetic fixtures described in each run. The offline holdout shares authored scenario families, and exact quotes measure source integrity. Production accuracy and usage require separate evidence.

~~~sh
uv run pytest -q
node --test tests/activity-stream.test.cjs
uv run python -m labops.evaluation --output var/evaluation-offline.json
~~~

<details>
<summary>Run live benchmarks and routing comparisons</summary>

With provider credentials configured, run the synthetic smoke suite against the local demo or compare routing on the same holdout cases.

~~~sh
uv run python scripts/smoke_live.py --output var/live-smoke.json
uv run python scripts/smoke_live.py --output var/live-smoke.json --resume
uv run python -m labops.evaluation --mode gemini --routing single --split holdout --judge --output var/live-single.json
uv run python -m labops.evaluation --mode gemini --routing dynamic --split holdout --judge --output var/live-dynamic.json
uv run python scripts/compare_benchmarks.py var/live-single.json var/live-dynamic.json
~~~

These commands make billable provider calls. The smoke suite requires live mode with demo identities and retains earlier attempts. The optional semantic judge uses a 0.9 threshold and should be reviewed alongside human labels, latency, and cost. Judge overhead is tracked separately from workflow latency and token totals.

</details>

## Extend or deploy

- **Add a lab.** The manager can use **Add a lab** with the [Robotics example](examples/robotics/lab.yaml), its inventory CSV, and its policy and manuals. Scope each manual with an `Equipment model:` line. Staff can annotate restrictions the parser cannot interpret.
- **Deploy privately.** The [deployment guide](docs/deployment.md) covers PostgreSQL, provider credentials, Cloud Run, and telemetry. Production disables demo identities and requires PostgreSQL, a strong signing secret, and an administrator bootstrap.
- **Run a staff pilot.** The [pilot checklist](docs/pilot.md) covers walkthroughs and collecting usage evidence. Faculty approval and training declarations are reviewed by staff. Institutional identity, training, and synchronization require separate integrations.

| Path | Contents |
| --- | --- |
| [`src/labops`](src/labops) · [`web`](web) | API, agents, retrieval, booking, telemetry, and the workspaces |
| [`examples`](examples) · [`evals`](evals) | Lab onboarding bundles and authored scenario expectations |
| [`tests`](tests) · [`scripts`](scripts) · [`docs`](docs) | Tests, tooling, design, and operational guides |

LabOps is an independent engineering project. The included inventories, equipment, policies, and manuals are synthetic.
