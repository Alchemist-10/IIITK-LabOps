# LabOps design

Approved scope: evidence verification, configuration-driven multi-lab onboarding, model routing and OpenTelemetry, and reproducible evaluation gates. A single FastAPI service serves the web UI and APIs. LangGraph coordinates policy research, inventory investigation, compatibility verification, bounded replanning, and proposals. The database is authoritative for approval and reservation integrity.

Local development uses SQLite and deterministic, explicitly labeled offline extraction/retrieval. Gemini mode uses actual model calls, embeddings, provider token counts, and configured prices; offline benchmarks are never represented as live LLM benchmarks. PostgreSQL uses pgvector plus an exclusion constraint protecting individual asset reservations. Row locks serialize approvals; request idempotency and audit events are scoped by lab and user.

One versioned YAML schema describes existing borrowing capabilities. New domain integrations require code. Inventory CSV and PDF/Markdown sources use the same onboarding pipeline for Music and Robotics. Grounding checks require exact source excerpts; contradictory or absent evidence yields clarification. Backend guards apply regardless of model output. Updated policies invalidate earlier proposals.

The web experience offers student planning, inventory, request review, evidence, telemetry, and administrator onboarding. Demo identities are only available with explicit demo seeding in development. Production requires a durable PostgreSQL database, strong signing secret, no demo users, and an administrator bootstrap.

External dependencies not currently available: Gemini credentials, running PostgreSQL/Docker, OTLP collector credentials, and GCP deployment access. Deployment assets and live adapters will be included; unexecuted cloud/model checks will be reported.
