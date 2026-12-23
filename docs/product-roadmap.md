# Product roadmap

## P0 — Before public multi-user deployment
- Authentication and secure sessions.
- Per-user/tenant authorization on every case/document endpoint.
- Upload malware scanning, quotas and private object storage.
- Rate limits and audit logs.
- Database migrations and backups.

## P1 — Stronger agent runtime
- PostgreSQL LangGraph checkpointer.
- Durable background execution queue.
- Streaming events to frontend.
- Timeouts, retry policies and provider fallback.
- Explicit budgets for model tokens, tool calls and wall-clock time.

## P2 — Better knowledge and grounding
- pgvector or dedicated vector database.
- Hybrid BM25 + vector retrieval and reranking.
- Page/paragraph citations and source previews.
- Scanned PDF OCR and image understanding.
- Source freshness and official-domain preference.

## P3 — Evaluations and observability
- Golden dataset of anonymized support cases.
- Structured extraction accuracy metrics.
- Retrieval precision/recall.
- Citation entailment checks.
- Human reviewer ratings.
- LangSmith traces and cost dashboards.

## P4 — Safe integrations
- Gmail read-only import first.
- Draft creation with preview.
- Sending only after explicit user approval.
- Follow-up reminders and user-configurable retention.
