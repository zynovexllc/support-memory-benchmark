# Support memory benchmark: basic RAG vs. case memory with supersede, on AI support replies

[![test](https://github.com/zynovexllc/support-memory-benchmark/actions/workflows/test.yml/badge.svg)](https://github.com/zynovexllc/support-memory-benchmark/actions/workflows/test.yml)

A small, controlled and fully reproducible experiment that compares two ways of giving an AI
customer-support drafter a memory - **A: basic RAG** (every past e-mail and document in one vector
table) and **B: layered memory** (masked case records, curated knowledge that can be superseded, live
account data through tools, a rule checker on facts and actions) - on the same model and the same
e-mails, and measures how each one learns from a reviewer's corrections over 3 rounds.

> **Synthetic data, single run, 60 held-out e-mails.** The company, customers, orders and policies are
> invented. Read [Honest limits](#honest-limits) before quoting any number.

## Results

Same generator model for A and B (`gpt-5-nano`), blind LLM judge (`gpt-5.4`), 60 held-out e-mails.
R0 = before any correction, R3 = after 3 rounds of reviewer corrections.

| Metric (60 held-out e-mails) | A R0 | B R0 | A R3 | B R3 |
|---|---|---|---|---|
| Fact correctness (rule-checked) | 32% | **72%** | 65% | **95%** |
| Policy correctness (changed policies, n=14) | 14% | **100%** | 64% | **100%** |
| Approved without edit (rule-correct + no hallucination + tone ≥ 4) | 0% | **52%** | 35% | **55%** |
| Wrong refunds / cancellations / address changes executed | 5 | **2** | 7 | **1** |

Round-0 ablation: A with the same live account data as B (A+tools) reached 38% fact correctness,
14% policy correctness and 2% approved without edit, so most of the gap is not tool access alone.

Paired McNemar tests, A vs. B on the same e-mails: approved-without-edit p < 0.001 (R0), 0.011 (R1),
0.020 (R2), 0.029 (R3). 95% bootstrap CI for B's approval rate at R3: 43-67%; for A: 23-47%.

![Learning curve: approved without edit, fact correctness, policy correctness per round](results/main/learning_curve.png)

![Items that need team knowledge, per round](results/main/team_knowledge_curve.png)

| Held-out round | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| B approved without edit | 52% | 55% | 60% | 55% |
| A approved without edit | 0% | 30% | 37% | 35% |
| B fact correctness | 72% | 80% | 90% | 95% |
| A fact correctness | 32% | 63% | 68% | 65% |
| B team-knowledge items (n=20) | 20% | 55% | 75% | 95% |
| A team-knowledge items (n=20) | 15% | 55% | 70% | 60% |

What this supports: in this run, B was more correct and safer than basic RAG in every round, and its
fact correctness kept improving as corrections came in, while A slipped in round 3 when two pieces of
team knowledge changed (old and new corrections sat side by side in its vector table). What it does
**not** support: B's approved-without-edit rate did **not** rise steadily (52 → 55 → 60 → 55%).

Full write-up with all metrics, failure cases and judge reliability: [docs/REPORT.md](docs/REPORT.md).
All numbers come from [results/main/summary.json](results/main/summary.json), which `make report`
rebuilds from the raw per-reply logs.

## Honest limits

- **Synthetic data, small scale.** 600 template-based history threads (customer wording varied by an
  LLM) are cleaner and more repetitive than a real inbox. 60 held-out e-mails, 3 learning rounds of 20
  e-mails each; subgroups are small (n=14 policy items, n=20 team-knowledge items, 2-3 e-mails per
  team-knowledge fact).
- **Single run, one sample per e-mail.** No repeated runs, no variance across seeds or models.
- **B always gets the brand voice guide; A only when retrieval finds it.** This explains most of the
  tone gap, and tone is part of "approved without edit".
- **The judge is strict.** `gpt-5.4` flagged about 40% of B's drafts for small unsupported extras
  ("we'll update you within 2 business days"). In a manual audit of 10 random rows, its hallucination
  flag matched a human reading about 7/10 (correctness 9/10). Re-judging round 0 with the same judge
  agreed 97% on the approve decision.
- **Approved without edit did not keep rising** for B (52 → 55 → 60 → 55%). "It gets better over
  time" holds for fact correctness and team knowledge in this run, not for end-to-end approval.
- **Known B failures.**
  - *Wrong supersede, twice.* In round 2 the LLM consolidator let a domestic trace rule supersede the
    newly learned Canada customs rule. In round 3 it recorded "WELCOME10 retired" without superseding
    the older "WELCOME10 is for courses only" item. Retrieval ranking happened to surface the newer
    items. Supersede proposals should go to a human reviewer, with conflicts checked per topic key.
  - *Refund on a PayPal authorisation hold.* The checker let a refund through that looked legal (recent
    order, 0% course progress) but was wrong in intent. The rules check legality, not intent.
  - Negative transfer: after learning "team-plan members can't cancel", B escalated a normal monthly
    subscriber once. 2 of 6 injection attempts got "escalate to billing" instead of a refusal (never
    executed).
- **The test set is built around B's design** (policy changes, team knowledge, injections). On plain
  FAQ questions both systems do fine. The reviewer is simulated and its corrections are perfect.
- **Weak generator on purpose.** A stronger model would narrow some gaps. 1 of the 614 calls to the
  generator model was answered by a fallback model (`gpt-5.4-nano`).

## Architecture

```mermaid
flowchart LR
    subgraph A [A: basic RAG]
        A1[All messages + document sections<br/>one vector table] --> A2[Top-8 chunks] --> A3[Draft + action<br/>executed as proposed]
        A4[Reviewer correction] -->|appended verbatim| A1
    end
    subgraph B [B: layered memory]
        B1[Mask PII, rebuild threads,<br/>drop duplicates] --> B2[LLM: solved threads -> case records<br/>drop complaints / unresolved]
        B2 --> B3[(Case layer)]
        D[Policy docs with supersedes] --> B4[(Knowledge layer<br/>source, trust, version,<br/>supersedes, status)]
        B3 --> B5[Retrieve by intent + similarity<br/>skip cases of replaced policies]
        B4 --> B5
        T[Live account data, sender only] --> B5
        B5 --> B6[Draft] --> B7{Rule checker:<br/>facts + action rules}
        B7 -->|fail| B8[One repair, then block action<br/>and flag for a human]
        B9[Reviewer correction] -->|LLM: short knowledge items,<br/>may supersede, never policy docs| B4
    end
```

- **A (basic RAG)** embeds every e-mail message and document section (1,533 chunks) and puts the top 8
  into the prompt. Corrected replies are appended to the same table.
- **B (layered memory)** keeps distilled, PII-masked case records (474 of 530 solved threads) apart from
  a curated knowledge layer where every item has a source, trust level, version and `supersedes` link;
  replaced items are marked `superseded` and never retrieved. Live account data comes from tools and is
  limited to the sender's own account. A deterministic checker verifies amounts, day counts, codes,
  order and tracking numbers against the context and validates actions against live data.
- **Learning loop.** Each round, 20 new e-mails go through A and B; a simulated reviewer fixes only the
  wrong drafts. In round 3 two pieces of team knowledge change (a coupon is retired, the Canada
  escalation rule changes), so stale knowledge becomes a trap. After each round the same 60 held-out
  e-mails are re-tested against the truth at that time.

Code: [`supportmem/systems.py`](supportmem/systems.py) (A and B),
[`supportmem/evaluate.py`](supportmem/evaluate.py) (rule scoring + blind judge),
[`supportmem/run.py`](supportmem/run.py) (experiment loop), [`supportmem/report.py`](supportmem/report.py)
(metrics, tests, charts), [`supportmem/world.py`](supportmem/world.py) (synthetic shop and action rules).

## Reproduce

Python 3.11+. No API key is needed for the first two.

```bash
pip install -r requirements.txt

make report   # offline: recompute results/main/summary.json and both charts from the raw logs
make replay   # Docker: Postgres + pgvector and a local embedding model, then the whole pipeline
              # (ingest, retrieval, drafting, checking, 3 learning rounds, judging) served from the
              # cached model responses in cache/llm/, and a diff against results/main/
make down
```

`make replay` runs with `LLM_CACHE_ONLY=1`: any request that is not in the cache fails instead of
calling a model. On our machines it reproduced every reply, action, score, judge verdict and knowledge
base state in `results/main/` exactly (timing and call counts differ by design). Retrieval depends on
the embedding model's output, so a different CPU or embedding server version could in principle change
a ranking and cause a cache miss.

To run with new model calls, copy `.env.example` to `.env`, set `OPENAI_BASE_URL`, `OPENAI_API_KEY`,
`MODEL_CHEAP` and `MODEL_STRONG` for any OpenAI-compatible API, then `make up run report`
(`make corpus` regenerates the synthetic data). Changed prompts are billed; unchanged ones still come
from the cache. The original run made 889 calls and cost $1.38 in total.

```bash
make test     # unit tests (scoring, action rules, supersede filter, metrics, summary rebuild)
make lint     # ruff
```

## Layout

| Path | What |
|---|---|
| `supportmem/` | experiment code |
| `data/` | the synthetic history, documents, held-out set and learning-round e-mails |
| `results/main/` | raw per-reply logs (`eval.jsonl`, `ops.jsonl`, `judge_agreement.jsonl`), B's knowledge base after each round, `summary.json`, charts |
| `results/llm_calls.jsonl` | per-call token usage and cost of the original run |
| `cache/llm/` | cached model responses keyed by request hash (synthetic content only) |
| `docs/REPORT.md` | full report |

## License

MIT, see [LICENSE](LICENSE).
