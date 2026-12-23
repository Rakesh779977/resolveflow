# AI stack and extension points

## Runtime composition

ResolveFlow intentionally uses two layers:

1. **LangChain agents** (`create_agent`) provide each specialist with a model, a focused system prompt and case-scoped tools.
2. **LangGraph StateGraph** controls the full case workflow. It moves structured shared state between specialists and routes incomplete cases to an information-gathering path.

The graph is explicit and inspectable. Not every step needs to be autonomous: routing, persistence, validation and approval remain deterministic application code.

## Agent/tool mapping

| Specialist | Tools currently available | Expected output |
|---|---|---|
| Intake | Case-scoped evidence search and public web search | Issue classification, entities, missing facts |
| Document Intelligence | Case-scoped evidence search | Facts with filename/excerpt references |
| Policy Research | Public web search and evidence search | Findings with source title/URL/excerpt |
| Evidence Auditor | Evidence search | Supported claims, gaps, conflicts, readiness |
| Resolution Planner | Evidence search and web search | Ordered action plan, risks, assumptions |
| Communication Writer | Evidence search | Subject, draft body, placeholders, safety notes |

In the current code both case tools are available to each agent. A useful enhancement is to narrow each specialist's tool set to least privilege.

## Providers

### Chat models

- Google: `ChatGoogleGenerativeAI`, default model ID `gemini-3.8-flash`.
- OpenAI: `ChatOpenAI`, default fallback model `gpt-4.1-mini`.
- Demo: deterministic fallback output, no external model calls.

The Google model ID is configurable because provider model availability changes. Consult the provider's current model catalogue before selecting a production model.

### Embeddings

- Google: `GoogleGenerativeAIEmbeddings`, default `models/gemini-embedding-001`.
- OpenAI: `OpenAIEmbeddings`, `text-embedding-3-small`.
- Demo: lexical token-overlap retrieval. This is not semantic vector search.

Embeddings are stored in a JSON column for portability in this starter. For a larger corpus, migrate to PostgreSQL + pgvector and add hybrid sparse/dense retrieval and reranking.

### Web research

The `search_public_web` LangChain tool calls Tavily when `RESOLVEFLOW_TAVILY_API_KEY` is set. If it is not set, the tool reports that live research is unavailable. The fallback deliberately does not create fake policies, citations or search results.

### Tracing

LangChain can emit traces to LangSmith when `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY` and `LANGSMITH_PROJECT` are set. Do not enable tracing on sensitive real cases until you have reviewed what data is transmitted and configured appropriate redaction/retention.

## Important enhancements

1. Add schema validation and repair/retry policies for malformed or semantically incomplete structured outputs.
2. Make tools least-privilege per agent.
3. Add source-level citations with page/paragraph offsets.
4. Add retrieval evaluation (precision@k, recall@k, MRR) on a curated case corpus.
5. Add agent evaluation (schema validity, factuality, citation support, actionability, tool success and cost).
6. Add adversarial tests for prompt injection in PDF text, OCR and search results.
7. Add persistent LangGraph checkpointers so a case can resume mid-workflow after a crash.
8. Add streaming graph events to the frontend.
9. Add token/call budgets, timeouts and retry policies to control agent cost.
10. Add a policy for source freshness, official domains and conflicting sources.
