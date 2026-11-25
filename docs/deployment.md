# Deployment and live integrations

## Local development

Run from the repository root using Python 3.12. The start.ps1 script loads a local .env without executing shell expressions. Do not commit .env.

SQLite/offline mode exercises the complete borrowing workflow and local persistence. Its vectors are lexical hash vectors, not learned semantic embeddings. It performs no Gemini calls and reports model metrics as unavailable.

## PostgreSQL and pgvector

Start Docker, then run:

~~~sh
docker compose up -d db
~~~

Set LABOPS_DATABASE_URL:

~~~text
postgresql+psycopg://labops:local-development-only@localhost:5433/labops
~~~

Use development credentials only locally. A fresh database initializes vector/btree_gist extensions, tables, a reservation exclusion constraint, and LangGraph checkpoint tables. The application account needs migration privileges in this first release; production teams should split a migration role from a restricted runtime role.

For the isolated PostgreSQL integration test, supply LABOPS_POSTGRES_TEST_URL pointing to a DISPOSABLE empty database. Never point this test at real lab data. CI creates its own service.

Schema v1 is initialized idempotently from SQLAlchemy metadata and explicit constraints. This first release has no upgrade migration history; preserve backups and add versioned migrations before evolving a live schema.

## Live Groq without Gemini

See [Groq and local RAG](groq.md) for CPU embeddings, model setup, and safe index migration. Install the `local` extra in any runtime/container using this mode.

## Live Gemini

Set LABOPS_AI_MODE=gemini. Choose either:

- LABOPS_GEMINI_BACKEND=vertex, GOOGLE_CLOUD_PROJECT, GOOGLE_CLOUD_LOCATION=global, and Application Default Credentials.
- LABOPS_GEMINI_BACKEND=api_key and GEMINI_API_KEY for local experimentation.

Pin supported model IDs in LABOPS_FAST_MODEL, LABOPS_REASONING_MODEL, and LABOPS_EMBEDDING_MODEL. Defaults are configurable starting points; availability varies by project, region, and date.

For the API-key backend on Windows, copy `.env.example` to `.env` if it does not already exist, then set:

~~~dotenv
LABOPS_AI_MODE=gemini
LABOPS_GEMINI_BACKEND=api_key
GEMINI_API_KEY=your-private-key
LABOPS_FAST_MODEL=gemini-3.1-flash-lite
LABOPS_REASONING_MODEL=gemini-3.5-flash-lite
LABOPS_EMBEDDING_MODEL=gemini-embedding-001
~~~

Start with `./scripts/start.ps1`, which loads `.env`; plain `uvicorn` does not load that file automatically. Keep the key server-side and out of Git. On an existing offline database, reupload the active source documents in live mode before testing retrieval, or choose a separate fresh database for a clean live demo. Back up existing data before changing indexes. Changing only generation models does not require rebuilding embeddings.

Gemini mode uses actual bounded tool-calling loops for policy research and inventory investigation, structured intent extraction, a separate verification call, and actual document/query embeddings. Ingestion also extracts supported constraints with Gemini, rejects fabricated source quotes, and routes conditional/unsupported restrictions to staff review. Deterministic guards remain authoritative. The offline parser recognizes explicit supported phrases; an Equipment model metadata line matching inventory is recommended. Ambiguous restrictions require staff annotation/clarification. Image-only scanned PDFs require OCR before import.

Switching embedding modes requires reindexing: start with a new database or replace/reupload sources in the chosen mode. Retrieval refuses to mix incompatible vector providers.

Model errors fail the analysis visibly; live calls never silently fall back to an offline result. Each specialist has at most two research turns with four calls per turn, followed by a schema-constrained summary. Native tool responses retain Gemini function-call parts and thought signatures. Generation uses a bounded output limit, a 60-second provider request timeout, and at most two provider attempts. Provider quota/capacity errors are actionable and carry a trace ID; they cannot reserve equipment.

## Traces and cost

Each workflow node, retrieval, tool call, and generation creates an OpenTelemetry span. The app also persists operation timings for the manager's Insights screen. Raw document text, passwords, and credentials are not span attributes.

- Direct Cloud Trace: install the cloud extra, set LABOPS_TRACE_EXPORTER=cloudtrace, and configure ADC/project plus Cloud Trace writer permission.
- OTLP/HTTP: set OTEL_EXPORTER_OTLP_ENDPOINT and optional standard OTEL_EXPORTER_OTLP_HEADERS. Use a collector with a Cloud Trace exporter or a Langfuse-compatible endpoint. Keep authentication headers in environment variables/Secret Manager.

TTFT measures the first visible streamed text chunk. Output throughput uses the client-observed first-to-last text chunk interval; a single text chunk has no measured generation rate and remains null. These are generation metrics, not retrieval metrics.

Set per-million-token input/output USD prices for both tiers to enable estimated model cost. Missing prices remain unknown. Estimates include reported reasoning output tokens but exclude infrastructure, embedding ingestion costs, caching discounts, and currency conversion.

Insights separates offline and live spans. Its known-cost total counts only priced planning calls and displays coverage, so historical unpriced calls are not silently counted as free. The validation setup uses standard paid text-token reference rates from [Google's pricing page](https://aistudio.google.com/docs/pricing): $0.25 input / $1.50 output per million for Gemini 3.1 Flash-Lite and $0.30 / $2.50 for Gemini 3.5 Flash-Lite, checked November 24, 2026. These are reference estimates, not actual charges or a promise about free-tier allowance. Update rates when models or pricing change.

## Cloud Run

Prepare a Cloud SQL PostgreSQL instance with pgvector; a service account with Vertex AI, Cloud SQL client, Secret Manager accessor, and Cloud Trace writer access; and enable the corresponding APIs. Create Secret Manager secrets:

- labops-database-url: SQLAlchemy PostgreSQL URL. Cloud SQL Unix sockets use a host query parameter naming /cloudsql/PROJECT:REGION:INSTANCE.
- labops-auth-secret: at least 32 random characters.
- labops-admin-email
- labops-admin-password: at least 14 characters.

Run scripts/deploy-cloud-run.ps1 with the selected project, service account email, and instance connection name. The script deploys privately, disables demo seeding, requires PostgreSQL, and references Secret Manager. Review target resource costs before running it.

Use Cloud Run authenticated access/proxy to open the private service, then the app's administrator credentials to sign in and onboard labs. The Docker image packages code, web assets, and templates. Container-local files are disposable; production business and LangGraph state both use PostgreSQL.

Deployment assets are included. Actual deployment, authenticated Gemini execution, and remote trace delivery require external credentials and must be verified in the target account.
