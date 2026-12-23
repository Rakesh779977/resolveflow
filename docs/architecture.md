# ResolveFlow architecture notes

## Design principles

- **Evidence before advice:** the workflow separates intake, document extraction, research and evidence auditing before planning.
- **Constrained autonomy:** agents may retrieve and draft, but the application never submits claims or contacts a third party.
- **Explicit uncertainty:** no configured search provider means research is marked unavailable; missing evidence remains visible.
- **Replaceable providers:** chat and embedding integrations are selected from environment settings.
- **Inspectable output:** every specialist contributes an event with a concise summary and structured details.

## LangChain and LangGraph boundary

LangChain's `create_agent` is used for the specialist model/tool loop. LangGraph's `StateGraph` composes specialist stages, shared typed state and a conditional evidence-readiness route. This avoids forcing every part of the workflow to be model-driven: the request-information branch is deterministic.

## Persistence

SQLAlchemy stores cases, extracted documents, chunks, vectors (when available) and agent events. This starter uses SQLite by default. Set `RESOLVEFLOW_DATABASE_URL` to a PostgreSQL DSN for shared environments. Graph state is persisted as case result columns and events after workflow completion; workflow-level checkpoint/resume is not yet implemented.

## Retrieval

Documents are split into overlapping chunks. If a Google or OpenAI embedding provider is configured, embeddings are persisted alongside the chunks and cosine similarity is used. If embedding calls are not available, the retrieval layer falls back to lexical token overlap and the UI reports the embedding provider mode. The fallback is not semantic vector search.

## Trust boundaries

- Uploaded files and extracted content are untrusted.
- Tool results are untrusted evidence, not instructions.
- Public search results may be stale, incomplete or biased.
- Model output is advisory and must be reviewed.
- Approval is a state change only; it does not trigger external side effects.
