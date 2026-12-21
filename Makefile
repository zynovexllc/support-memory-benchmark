.PHONY: help report replay up down clean run corpus test lint

help:      ## list targets
	@grep -E '^[a-z]+:.*##' Makefile | sed 's/:.*## /\t/'

report:    ## offline, no key, no Docker: recompute summary.json + charts from results/main/*.jsonl
	python3 -m supportmem.report main

replay:    ## no API key (first start downloads images + embedding model, then offline): full pipeline (ingest, 4 test rounds, 3 learning rounds, judging) from cache/llm/, then diff against results/main
	docker compose up -d --wait --wait-timeout 900
	LLM_CACHE_ONLY=1 python3 -m supportmem.run --tag replay
	python3 -m supportmem.verify_replay replay

up:        ## start Postgres + pgvector and the local embedding model
	docker compose up -d --wait --wait-timeout 900

down:      ## stop the local services (the database is discarded; the cached embedding model is kept)
	docker compose down

clean:     ## stop the services and also delete the cached embedding model volume
	docker compose down -v

run:       ## full run with your own model API (.env); cached requests are reused, new ones are billed
	python3 -m supportmem.run --tag main

corpus:    ## regenerate the synthetic data in data/ (uses the "strong" model for phrasing)
	python3 -m supportmem.corpus 600

test:      ## unit tests
	python3 -m unittest discover -s tests -t . -v

lint:      ## ruff
	ruff check .
