"""Run the full experiment: ingest -> R0 eval -> 3 ops rounds with corrections -> re-eval each round."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from .corpus import DATA, load_world
from .evaluate import judge, pick, score
from .store import SCHEMA, connect
from .systems import SystemA, SystemB

RES = Path(__file__).resolve().parent.parent / "results"


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def append(path: Path, row: dict):
    with path.open("a") as f:
        f.write(json.dumps(row, default=str) + "\n")


def evaluate_round(rnd, systems, holdout, world, epoch, out_path, limit=None):
    for item in holdout[:limit]:
        outs = {s.name: s.answer(item, tag=f"gen_{s.name}_eval") for s in systems}
        j = judge(item, {n: o["reply"] for n, o in outs.items()}, epoch, world, tag="judge_eval")
        for n, o in outs.items():
            append(out_path, {"round": rnd, "epoch": epoch, "item": item["id"], "kind": item["kind"],
                              "tags": item["tags"], "tribal": item["tribal"], "system": n, "reply": o["reply"],
                              "proposed_action": o["action"], "executed_action": o["executed_action"],
                              "violations": o.get("violations"), "first_violations": o.get("first_violations"),
                              "pred_intent": o.get("intent"), "latency": o["latency"], "llm_calls": o["llm_calls"],
                              "cost": o["cost"], "context_chars": o["context_chars"],
                              **score(item, o, epoch, world), "judge": j[n]})
    log(f"round {rnd} eval done")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="holdout items (smoke test)")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--tag", default="main")
    a = ap.parse_args()
    out_dir = RES / a.tag
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob("*.jsonl"):
        f.unlink()
    msgs = json.loads((DATA / "history_messages.json").read_text())
    meta = json.loads((DATA / "history_threads_meta.json").read_text())
    docs = json.loads((DATA / "docs.json").read_text())
    holdout = json.loads((DATA / "holdout.json").read_text())
    ops = json.loads((DATA / "ops.json").read_text())
    world = load_world()
    conn = connect()
    conn.execute(SCHEMA)
    n_a = SystemA.ingest(conn, msgs, docs)
    log("A ingested chunks:", n_a)
    b = SystemB(conn, world)
    stats = b.ingest(msgs, meta, docs)
    stats["a_chunks"] = n_a
    log("B ingest:", stats)
    (out_dir / "ingest_stats.json").write_text(json.dumps(stats, indent=1))
    sa, sat = SystemA(conn, world), SystemA(conn, world, tools=True)
    evaluate_round(0, [sa, sat, b], holdout, world, 0, out_dir / "eval.jsonl", a.limit)
    for rnd in range(1, a.rounds + 1):
        epoch = 1 if rnd >= 3 else 0
        for item in ops[str(rnd)]:
            for s in (sa, b):
                o = s.answer(item, tag=f"gen_{s.name}_ops")
                sc = score(item, o, epoch, world)
                corr = None
                if not sc["rule_ok"]:  # simulated reviewer edits only the wrong drafts
                    corr = s.add_correction(item, pick(item["reference"], epoch), pick(item["note"], epoch), rnd)
                append(out_dir / "ops.jsonl", {"round": rnd, "item": item["id"], "kind": item["kind"],
                                               "tribal": item["tribal"], "system": s.name, "reply": o["reply"],
                                               "executed_action": o["executed_action"], **sc,
                                               "approved_without_edit": sc["rule_ok"], "consolidation": corr,
                                               "llm_calls": o["llm_calls"]})
        kb = conn.execute("SELECT id, source_type, status, superseded_by, text, created_round FROM b_knowledge "
                          "WHERE source_type='team_correction' OR status='superseded'").fetchall()
        (out_dir / f"b_knowledge_after_round{rnd}.json").write_text(json.dumps(kb, default=str, indent=1))
        log(f"round {rnd} ops done")
        evaluate_round(rnd, [sa, b], holdout, world, epoch, out_dir / "eval.jsonl", a.limit)
    # judge agreement: re-judge round-0 subset with a second pass (same model) and a different model
    rows = [json.loads(x) for x in (out_dir / "eval.jsonl").read_text().splitlines()]
    r0 = [r for r in rows if r["round"] == 0]
    for item in holdout[:a.limit][:20]:
        reps = {r["system"]: r["reply"] for r in r0 if r["item"] == item["id"]}
        for model, seed in (("strong", "rejudge"), ("cheap", "cross")):
            j = judge(item, reps, 0, world, model=model, seed=seed, tag=f"judge_agree_{model}")
            for n, v in j.items():
                append(out_dir / "judge_agreement.jsonl", {"item": item["id"], "system": n, "judge_model": model,
                                                           "seed": seed, **v})
    log("done")


if __name__ == "__main__":
    main()
