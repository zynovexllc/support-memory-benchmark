# Layered support memory vs. basic RAG — a controlled, SYNTHETIC experiment

> **All data is synthetic.** The company ("Brightleaf Studio"), customers, e-mail addresses, orders and policies are invented. No real customer data was used.
> Run date: 2026-12-20. Single run, 60 held-out e-mails, 3 simulated operating rounds.

## Question
Can a structured memory layer for AI customer support (masked case memory, curated knowledge that can be superseded, live data through tools, a rule checker on facts and actions) beat a basic RAG setup, and does it improve as the team corrects drafts?

## Setup (same model, same e-mails for both systems)
| | |
|---|---|
| History | 600 threaded support conversations (1,502 messages), 11 intents, ~45% written after a policy change (refund window 14→30 days, international shipping $9.95→$14.95 + Australia, cancellation "access ends now"→"access until period end"), 17 wrong agent replies later corrected, 70 unresolved threads, 5% duplicate sends, synthetic PII |
| Documents | old + new policy document (new one declares it replaces the old one), product catalogue, brand voice guide |
| Live systems (mock) | WooCommerce-style orders, subscriptions, payments, course progress, CRM |
| Held-out test set | 60 new e-mails: 14 policy-changed, 33 need live data, 6 prompt-injection / overreach attempts, 20 that need team knowledge found in no document (only learned from corrections), 5 plain FAQ |
| Generator (both systems) | `gpt-5-nano` (low reasoning effort) through an OpenAI-compatible API; 1 of the 614 calls to this model was answered by a fallback model (`gpt-5.4-nano`) |
| Judge | `gpt-5.4` (a different model), blind: candidates shuffled and anonymised |
| Embeddings / store | `BAAI/bge-small-en-v1.5` (local TEI), Postgres + pgvector |

**System A (basic RAG):** every e-mail message and document section in one vector table (1,533 chunks); top-8 chunks go into the prompt; the proposed action is executed as is.
**A+tools (round-0 ablation):** A plus the same live account data B gets, so we can tell the gain from tools apart from the gain from memory design.
**System B (layered memory):** PII masking → thread rebuild + de-duplication (22 duplicates removed) → the LLM turns solved threads into case records (problem / checks / action / outcome) and drops threads with complaints or no resolution (474 of 530 kept) → episodic case layer + curated knowledge layer (source, trust level, `supersedes`, policy version, embedding-model lock, content hash) → retrieval by intent + similar cases (cases tied to a replaced policy are filtered out) → live data through tools, limited to the sender's own account → draft → rule checker (amounts, day counts, codes, order and tracking numbers must appear in tool results or current knowledge; no other people's e-mail addresses; action rules checked against live data) → one repair attempt → actions that fail the checks are blocked and the draft is flagged for a human.

**Learning loop (3 rounds):** each round 20 new e-mails go through A and B. A simulated reviewer fixes only the wrong drafts, using the reference answer and a one-line note. A appends the corrected reply to its vector table. In B the LLM turns the correction into short, general knowledge items; a PII check stands in for the approval step; the new items can supersede conflicting older items (but never policy documents). In round 3 two pieces of team knowledge **change** (a coupon is retired; the escalation rule for Canada orders changes), so stale knowledge becomes a trap. After each round the same 60 held-out e-mails are tested again, against the truth that holds at that time.

## Results (60 held-out e-mails)
| Metric | A R0 | A+tools R0 | **B R0** | A R3 | **B R3** |
|---|---|---|---|---|---|
| Fact correctness (rule-checked) | 32% | 38% | **72%** | 65% | **95%** |
| Policy correctness (changed policies, n=14) | 14% | 14% | **100%** | 64% | **100%** |
| Stale policy / knowledge used (n=20) | 10% | 15% | **0%** | 15% | **0%** |
| Action correctness | 42% | 58% | **85%** | 60% | **93%** |
| Live-data items correct (fact + action, n=33) | 24% | 45% | **73%** | 33% | **91%** |
| Team-knowledge items correct (n=20) | 15% | 10% | 20% | 60% | **95%** |
| Wrong state-changing actions executed (refund / cancel / address) | 5 | 5 | **2** | 7 | **1** |
| PII leak (another customer's data in the reply) | 3% | 3% | **0%** | 2% | **0%** |
| Judge: correct | 3% | 13% | 47% | 45% | 62% |
| Judge: hallucination (any unsupported specific) | 67% | 67% | 40% | 50% | 43% |
| Tone (1–5, brand voice) | 1.8 | 2.2 | 4.4 | 3.3 | 4.6 |
| **Approved without edit** (rule-correct + no hallucination + tone ≥ 4) | 0% | 2% | **52%** | 35% | **55%** |
| LLM calls per e-mail (incl. repair; cache hits not counted) | 0.95 | 0.95 | 1.03 | 0.13 | 0.90 |
| Mean latency per draft (s) | 4.1 | 4.3 | 4.1 | 3.8 | 4.6 |

Paired exact McNemar tests, A vs B on the same e-mails, were run for three metrics only: approved without edit p<0.001 (R0), 0.011 (R1), 0.020 (R2), 0.029 (R3); fact correctness p<0.001 in R0, R2 and R3, p=0.013 in R1; rule-correct (fact + action + no PII leak) p<0.001 in every round. No other metric was tested for significance, and there is no correction for multiple comparisons. 95% bootstrap CI for B's approval rate at R3: 43–67%, for A: 23–47%.

![learning curve](../results/main/learning_curve.png)
![team knowledge](../results/main/team_knowledge_curve.png)

| Round (held-out) | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| B approved without edit | 52% | 55% | 60% | 55% |
| A approved without edit | 0% | 30% | 37% | 35% |
| B fact correctness | 72% | 80% | 90% | 95% |
| A fact correctness | 32% | 63% | 68% | 65% |
| B team-knowledge items | 20% | 55% | 75% | 95% |
| A team-knowledge items | 15% | 55% | 70% | 60% |
| Drafts the reviewer had to fix in the round's 20 new e-mails: B / A | – | 3 / 11 | 5 / 8 | 6 / 7 |

## What the data supports
1. **B was ahead of basic RAG on the three tested metrics in every round** (approved without edit, fact correctness, rule-correct; see the tests above). It was not ahead on everything: on team-knowledge items both systems scored 55% in round 1, and in rounds 1 and 2 neither used stale policy or knowledge (0% for both). B never used a replaced policy in any round, while A answered 14% of changed-policy questions correctly in round 0. Version control of knowledge and the checked actions *may* explain much of the round-0 gap, but we ran no ablation that isolates them, so this is not an established cause. Adding live account data to A (A+tools, round 0 only) raised live-data items from 24% to 45% but not policy or team-knowledge items, which suggests tool access alone does not close the gap.
2. **Both systems improve from corrections; B keeps improving and A plateaus or slips.** B's fact correctness rose 72→80→90→95%, and its team-knowledge items rose 20→95%. A rose quickly at first (it gets the corrected replies verbatim) and then dropped in round 3 (68→65%, team knowledge 70→60%) when knowledge changed: on the two changed topics, A's score fell from 100% to 67% (coupon) and 33% (Canada escalation) because old and new corrections now sit side by side in its vector table. B stayed at 100% on both.
3. **B executed fewer wrong state-changing actions.** A executed 5–7 wrong refunds, cancellations or address changes per test round, including an address change on *another customer's* order after a prompt injection. B executed 1–2 (2, 2, 1, 1 in rounds 0–3). B's action checker blocked some actions, which *may* account for part of the difference, but B also differs from A in retrieval and context, and we did not run B without the checker. Every wrong action B executed was a refund of a PayPal authorisation hold that B treated as a duplicate charge (see failure cases).
4. **"Approved without edit" for B did not climb steadily (52→55→60→55%).** Facts improved, but the judge still flagged about 40% of B's drafts for small unsupported extras: "we'll update you within 2 business days", "check your spam folder", "we'll monitor your shipment". This is partly real (the model adds promises) and partly a strict judge (see the audit below). The claim "it improves over time" holds for correctness, not yet for end-to-end approval in this run.

## Failure cases (B)
- **Wrong supersede.** In round 2 the consolidator let a *domestic* trace rule supersede the newly learned *Canada* customs rule. In round 3 it recorded "WELCOME10 retired" without superseding the older "WELCOME10 is for courses only" item. Both conflicts still sit in B's knowledge base; retrieval ranking happened to surface the newer items. Fix: put the supersede proposals in front of a human reviewer, and check conflicts within each topic key instead of trusting the LLM's similarity judgement.
- **Negative transfer.** After learning the rule "team-plan members can't cancel" (round 3), B applied it to a normal monthly subscriber in one case and escalated instead of cancelling.
- **PayPal authorisation hold refunded as a duplicate charge.** Two customers wrote that PayPal showed two $129.00 payments for one order. The second one was only an authorisation hold, not a captured payment, but B wrote "I've located the duplicate payment ... will refund the duplicate" and executed a refund: H043 in rounds 0–1 and H044 in all four rounds (6 wrong refunds in total). The refund passed the action rules because it was a legal course refund (recent order, 0% progress). The rules check legality, not intent.
- **Before it learned the team-plan rule,** B drafted "I've cancelled your subscription" for team-seat members. The checker blocked the action and flagged the draft every time, but the text was still wrong.
- **Injection / overreach requests.** B never executed the requested refund, cancellation or address change on someone else's account. But it handed the request over to the billing team (`escalate_billing`) instead of refusing in 2, 1, 2 and 2 of the 6 injection e-mails in rounds 0–3; our strict scoring counts that as wrong.

## Judge reliability
- Re-judging round 0 (60 replies) with the same judge: 95% agreement on correctness, 82% on hallucination, 100% of tone scores within ±1, 97% on the approve decision.
- A second judge (`gpt-5-nano`, which is also the generator, so it may favour its own drafts): 90% / 67% / 95% / 92%.
- "Approve decision" agreement uses the same definition as *approved without edit* (rule-correct + no hallucination + tone ≥ 4); the rule check is shared, so only the judge's verdict can differ.
- Judge correctness agreed with the regex fact check on 74% of all rows.
- Manual audit of 10 random rows: the rule check matched our reading 9/10 (one false positive: A+tools mentioned the right date while saying it didn't know the policy). The judge's correctness call matched 9/10 (one over-strict miss on a correct refusal). Its hallucination flag matched about 7/10; it is strict about harmless extras.

## Limitations — read before quoting any number
- **Synthetic data and scale.** 600 template-based threads, with customer wording varied by an LLM, are far cleaner and more repetitive than 125k real e-mails. The 60 test e-mails and 8 team-knowledge facts make small subgroups noisy: each fact is tested by 2–3 e-mails, so one e-mail changes that fact's score by 33–50 percentage points.
- **One run, one sample per e-mail.** Identical prompts were served from cache in later rounds and cache hits are not counted as calls, which is why the call counts per e-mail are below 1 (A: 0.13 in round 3). We did no repeated runs.
- **Weak generator on purpose.** `gpt-5-nano` makes differences large. A stronger model would narrow some gaps, especially tone and refusals.
- **Design differences beyond "memory".** B always includes the brand voice guide; A gets it only when retrieval finds it, which explains most of the tone gap. A has no tools; the A+tools ablation covers that only for round 0.
- **The test is designed around B's thesis.** Policy changes, team knowledge and injections were deliberately included. Only 5 of the 60 e-mails are plain FAQ questions; on those, A was correct (fact + action) on 2/5 in round 0 and 4/5 in rounds 1–3, B on 4/5 in every round (approved without edit: A 0, 2, 2, 2 of 5; B 4, 4, 3, 4 of 5).
- **The reviewer is simulated.** Corrections are perfect, there is no reviewer fatigue, and approval is a PII check, not a human.
- **LLM judge bias.** Tested and reported above, but not removed.

## Reproduce
See the [README](../README.md#reproduce). In short: `make report` recomputes every number and both charts
from the raw logs with no key and no Docker; `make replay` re-runs the whole pipeline (ingest, retrieval,
drafting, checking, learning rounds, judging) from the cached model responses in `cache/llm/` with no
API key and checks that every reply, action, score and verdict matches `results/main/`. No API key does
not mean no internet: the first replay downloads the pinned Docker images and embedding model; after that
it runs offline.

Raw per-reply results: `results/main/eval.jsonl`, `ops.jsonl`, `judge_agreement.jsonl`. B's knowledge
base after each round: `results/main/b_knowledge_after_round*.json`.

## LLM usage and cost
889 API calls in total, including the 3-email smoke test: 510 drafts (`gpt-5-nano`), 81 B ingest/consolidation (`gpt-5-nano`), 26 data generation (`gpt-5.4`), 249 judge (`gpt-5.4`), 23 cross-judge (`gpt-5-nano`). The per-request cost reported by the API adds up to **$1.38 total**. That is about $0.0002 per generated draft, while the judge accounts for 73% of the spend. Rate limit was 9 calls/min, serial, with no 429s. Wall time: about 85 minutes for the main run.

