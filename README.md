# LabOps

**Equipment planning that checks the evidence before it books the equipment.**

LabOps turns a borrowing request into a cited equipment proposal, checks manuals against event conditions, revises incompatible selections, and pauses for an authorized manager. Multiple labs use the same borrowing workflow through YAML, inventory CSV, and document uploads.

**[See the end-to-end walkthrough](docs/portfolio-demo.md).** Follow a synthetic microphone request from source retrieval and replanning through manager review, a competing reservation, and return. The walkthrough includes a workflow diagram and commands for reproducing the result without model credentials.

This repository is an engineering project, not an official IIIT Kottayam service. Included inventories, policies, equipment names, and manuals are explicitly synthetic demonstration fixtures.

## Run locally

Python 3.12 is required. From the repository root:

~~~powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
~~~

Open http://127.0.0.1:8765. The sign-in screen offers student and manager demo identities. Development-only credentials: aarav@labops.demo or meera@labops.demo, password labops-demo.

**Gemini-free live setup:** use [Groq agents with local RAG](docs/groq.md). Add your Groq key, install the `local` extra, and run the reindex script before starting the server.

The default local mode needs no cloud credentials. It uses deterministic extraction/verification and lexical hash-vector plus BM25 retrieval, clearly labeled OFFLINE DEMO. Live Gemini mode and true model embeddings are configurable; see [deployment](docs/deployment.md).

Live integration was exercised on November 24, 2026. That historical validation used Gemini 3.1 Flash-Lite for intent/research, Gemini 3.5 Flash-Lite for verification, and Gemini Embedding 001 for hybrid retrieval. See the [measured live validation](docs/live-validation.md) and [raw smoke report](artifacts/live-smoke.json): six synthetic acceptance cases completed across seven attempts, including one recorded provider failure and retry. This is a small smoke test, not a general accuracy or production-performance claim.

For reproducible dependencies, use uv with the committed lockfile:

~~~sh
uv sync --frozen --extra dev
uv run uvicorn labops.main:app --host 127.0.0.1 --port 8765
~~~

## What works

- Student planning, clarification, proposal revision, request tracking, and a manager review/collection/return workflow.
- Live agent activity in the request dialog: stage starts/completions, retrieved passages, candidate equipment, cited exclusions, and replanning. Browser reconnections replay missed events. If a worker stops, another can reclaim the saved check after its lease expires.
- Individual inventory units with maintenance state; staff-only status changes.
- Policy/manual ingestion from PDFs, Markdown, and text. Image-only pages use local English OCR. Managers compare the recognized text with the original before publication. Original files and source versions persist in the database.
- Hybrid retrieval scoped to the authenticated lab; actual pgvector distance queries on PostgreSQL.
- LangGraph policy research, inventory investigation, verification, bounded replanning, and durable human approval.
- Evidence checks for explicit power, environmental, and conflicting-document constraints. Missing evidence produces clarification.
- Multi-lab onboarding through a validated YAML schema, inventory CSV, and documents; Music and Robotics use the same importer.
- Administrator account/membership provisioning, authorization, idempotent requests/approvals, concurrent booking checks, database-level overlap prevention, and audit events.
- Role-scoped loan updates and authenticated calendar downloads for approved or collected loans.
- OpenTelemetry instrumentation, local trace inspection, dynamic/single-model routing, real streamed token/latency measurements in live mode, and optional cost estimates from configured prices.
- 100 explicit synthetic golden scenarios plus API, authorization, concurrency, restart, onboarding, and PostgreSQL tests.

## Try the verification loop

Start with the [reviewer walkthrough](docs/portfolio-demo.md#run-the-scenario) for the exact inputs, cited exclusion, replacement IDs, and approval order. It explains how to create two proposals before approving either one so the second approval exercises the booking conflict guard.

To show recovery, refresh the page while a check is running and reopen it under **Requests**. The agent panel replays saved activity and follows new events. Once it completes, the request shows its recorded history.

To demonstrate scanned guidance, use a fresh demo database and upload the synthetic `tests/fixtures/scanned-manual.pdf` as a manager. On the **Evidence library** page, compare the recognized text with the original and publish the scan. This adds a restriction on the Field D1 microphone, so rerun the outdoor scenario to see it affect the proposal. This requires Poppler and Tesseract.

The backend always enforces booking rules. A model cannot approve a request or override equipment state.

During the check, the live activity panel shows each agent running and fills **Retrieved guidance** with exact excerpts, source versions, pages, and retrieval scores. The **Replanning** box explains equipment exclusions with citations and updates the candidate units. The configured live model audits the replacement selection again. When the result opens, expand **Agent activity history** to review the saved run. See [live activity](docs/live-activity.md) for the stream contract and verified behavior.

## Architecture

The [walkthrough diagram](docs/portfolio-demo.md#how-the-workflow-runs) shows where the job queue, agent verification, and booking transaction interact. This diagram maps the main service components.

~~~mermaid
flowchart TD
  UI[Student and manager workspace] --> API[FastAPI and authorization]
  API --> C[Coordinator]
  C --> P[Policy research and hybrid retrieval]
  P --> O[Inventory investigation]
  O --> V[Compatibility verifier]
  V -->|incompatible; bounded retries| O
  V -->|unknown or conflicting| Q[Clarification]
  V -->|supported proposal| H[Persistent staff approval]
  H --> B[Transactional reservation guards]
  P --> DB[(PostgreSQL and pgvector)]
  B --> DB
  C --> T[OpenTelemetry and persisted spans]
~~~

Offline mode is a deterministic baseline. Gemini and Groq modes execute bounded tool-calling specialist loops and a separate verification call. Baseline verdicts and typed backend guards remain authoritative. Framework checkpoints preserve execution state; reservations remain authoritative business records.

## Evaluation

~~~sh
pytest -q
python -m labops.evaluation --output artifacts/evaluation-offline.json
~~~

The committed [offline report](artifacts/evaluation-offline.json) is a measured run, not live LLM performance. The golden corpus has 20 authored acceptance families with five variations each: power compatibility, weather uncertainty, wet conditions, limits, overnight approval, missing manuals, maintenance, training, unavailable categories, and injection attempts. Holdout variations share the same families and are not a claim of unseen-domain generalization.

The gate checks expected outcomes, issue codes, required replanning, and exact source-quote integrity. Quote integrity does not establish general semantic faithfulness. Live runs also measure required tool-name conformance; typed guards and outcome labels cover arguments and behavior separately. Concurrent bookings, permissions, policy invalidation, cross-lab access, and restart recovery have separate tests.

With credentials configured, compare real model routing on the same holdout cases:

~~~sh
python -m labops.evaluation --mode gemini --routing single --split holdout --judge --output artifacts/live-single.json
python -m labops.evaluation --mode gemini --routing dynamic --split holdout --judge --output artifacts/live-dynamic.json
python scripts/compare_benchmarks.py artifacts/live-single.json artifacts/live-dynamic.json
~~~

These commands make billable model/embedding/judge calls. The optional semantic judge is fallible and gates scores below 0.9; human labels remain necessary. Judge overhead is separate from workflow latency and token totals. Report quality together with cost and latency. No cost savings are claimed before measurement.

GitHub Actions gates changes on the tests and offline corpus, and separately provisions PostgreSQL/pgvector for real integration checks.

For a smaller live integration check against a running local demo:

~~~powershell
.venv\Scripts\python.exe scripts/smoke_live.py
# Resume a failed case without discarding prior attempts or repeating passing cases:
.venv\Scripts\python.exe scripts/smoke_live.py --resume
~~~

This creates synthetic requests, approves/collects/returns one loan, and makes actual provider calls through the server. It refuses non-demo or offline servers. The report preserves failed attempts; the full 100-case live evaluation and independent semantic judge remain separate checks.

## Onboard another lab

Use the manager's Add a lab screen, change the lab ID in examples/robotics/lab.yaml, and upload that config with its CSV and Markdown documents. No code changes are needed for the supported borrowing capabilities. Different hardware integrations or new approval systems require code.

Every manual must identify its scope with a line such as:

~~~text
Equipment model: Studio C48
~~~

Supported explicit phrases include Requires 48 V phantom power, Outdoor use is prohibited/permitted, and It must remain dry. Unknown restrictions need staff annotation. The initial parser is conservative, not a universal technical-document understanding claim.

## Deployment and current boundaries

See [deployment instructions](docs/deployment.md) for PostgreSQL, model credentials, Cloud Trace/Langfuse, and private Cloud Run deployment. Production disables demo identities, requires a strong signing secret and PostgreSQL, and bootstraps an administrator from secrets.

Faculty approval and training are declarations checked by the manager. Institutional identity/training integrations and email or calendar synchronization require institutional access. Originals for new uploads are stored with their source versions in the database. See the [pilot checklist](docs/pilot.md) for running a staff walkthrough and recording real usage evidence.

The project does not establish real student adoption, external technical-discovery sessions, live model accuracy, or a completed GCP deployment. Use those claims only after doing and measuring that work.

## Repository

- src/labops: API, authorization, ingestion, retrieval, agents, verification, reservations, telemetry.
- web: responsive, same-origin student/manager interface without third-party scripts.
- examples: reproducible Music and Robotics onboarding bundles.
- tests: behavior and invariant checks.
- evals/golden.jsonl: authored scenario expectations.
- docs: design and deployment notes.
- scripts: startup, dataset materialization, and private Cloud Run deployment.
