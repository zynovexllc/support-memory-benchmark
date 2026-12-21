# Security policy

This repository is a research benchmark on **synthetic data**. It contains no real customer data, no
credentials and no production code paths. The mock "live systems" and action rules exist only inside
the experiment.

## Reporting a vulnerability

Please do not open a public issue with details. Use **Report a vulnerability** on the repository's
Security tab (GitHub private vulnerability reporting). If that button is not available, open an issue
that only asks for a private contact, without any details.

## Handling secrets

- `make report` and `make replay` need no API key.
- For new model calls, put `OPENAI_API_KEY` in a local `.env` (ignored by git) or the environment.
  Never commit it. `.env.example` contains placeholders only.
- The cache in `cache/llm/` stores model responses (synthetic content, token usage, latency), never
  request headers or keys. If you run with your own key, review new cache files before sharing them.
- The local services in `docker-compose.yml` bind to `127.0.0.1` only and use a throwaway database
  password; do not expose them.
