# Contributing

1. Create a feature branch.
2. Keep the API contract and Pydantic schemas aligned with the frontend TypeScript types.
3. Add tests for new routes, graph branches, tools and failure paths.
4. Never commit API keys, customer data, uploaded documents or local database files.
5. Run backend tests and the frontend production build before opening a pull request.
6. Document provider costs, external side effects and data-sharing implications for new AI tools.

For AI workflow changes, include an evaluation case and verify that every generated factual claim is grounded in user-provided evidence or an identified source.
