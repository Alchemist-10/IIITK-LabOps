# Groq agents and local RAG

Groq mode runs live intent extraction, policy and inventory tools, both verifier passes, and source-grounded document ingestion without Google credentials. Retrieval uses learned **BAAI/bge-base-en-v1.5** embeddings through FastEmbed on CPU, combined with the existing BM25 ranking. These are not the offline hash vectors. The 768-dimensional model fits the existing SQLite/pgvector schema.

## Setup

Install the local embedding extra from the repository root:

```powershell
uv sync --frozen --extra dev --extra local
```

For a fresh checkout, first start the default offline demo once with `scripts/start.ps1` to initialize the database, then stop it. Add these settings to the ignored `.env`:

```dotenv
LABOPS_AI_MODE=groq
GROQ_API_KEY=your-private-key
LABOPS_FAST_MODEL=openai/gpt-oss-20b
LABOPS_REASONING_MODEL=openai/gpt-oss-120b
```

Create a key at [Groq Console](https://console.groq.com/keys). Keep it on the server, outside Git and the frontend. Free-tier request/token limits still apply and depend on your account. The model IDs above were available to the connected account on November 25, 2026; verify availability if deploying elsewhere.

While the server is stopped, rebuild the existing index:

```powershell
.venv\Scripts\python.exe scripts/reindex_local.py
.\scripts\start.ps1
```

The first reindex downloads the embedding model into ignored `var/embedding-models`. Later embeddings run locally. Migration backs up SQLite and prepares vectors before committing them. It preserves source IDs, source versions, text, page numbers, grounded rules, and request histories; it makes no Groq/Gemini generation calls. PostgreSQL reuses the native 768-dimensional vector column. Model runtime/weights must also be installed and cached in a container if using Groq mode there.

## Execution and limits

The small model handles intent; the larger model handles policy/inventory tool use, document extraction and verification. Specialists make one explicitly named, model-originated tool call round (at most four calls), then a separate JSON summary from the real tool results. This avoids a provider incompatibility between JSON mode and tool conversations. JSON is validated against the stage schema. Tools remain allowlisted; backend compatibility, permissions, manager approval and transactional reservation guards remain authoritative.

Each streamed call records the actual provider/model and token usage. Short provider rate limits with a `Retry-After` below 60 seconds receive one visible cooldown/retry. Longer/exhausted quotas fail clearly. No live failure becomes an offline success and no request is automatically booked. Token price estimates use separate `LABOPS_GROQ_FAST_INPUT_USD_PER_MILLION`, `LABOPS_GROQ_FAST_OUTPUT_USD_PER_MILLION`, `LABOPS_GROQ_REASONING_INPUT_USD_PER_MILLION` and `LABOPS_GROQ_REASONING_OUTPUT_USD_PER_MILLION` variables; old Gemini prices are never reused. Blank rates mean unknown cost, not zero.

Health should show `mode: groq` and `retrieval: fastembed:BAAI/bge-base-en-v1.5`. The UI labels new checks **GROQ LIVE**. Old Gemini histories remain recorded historical evidence; they do not represent new Google calls.

Use the dry outdoor microphone demo with phantom power **Unavailable**. Expect a source-backed Studio C48 exclusion, Field D1 replacements, another verifier audit, and a proposal for staff review. The included policies and equipment remain synthetic fixtures.

## Measured validation

[Groq validation report](../artifacts/groq-live.json): two synthetic microphone runs completed with two verifier passes, exact source quotes, actual model-originated inventory/retrieval tools, and MIC-02/MIC-03 proposals. The browser run completed in 7.8 seconds and showed live activity before its result. All 31 active chunks across seven documents use the local embedding provider. An in-memory document-ingestion check passed with the Google client disabled and Hugging Face offline. These smoke checks do not establish general accuracy or an availability guarantee; development model/protocol failures preceded the final configuration.
