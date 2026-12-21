"""Aggregate per-reply results into summary.json and the two charts (offline, no LLM calls)."""
from __future__ import annotations

import collections
import json
import random
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def load(path):
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


def approve(r):
    j = r["judge"]
    return r["rule_ok"] and not j["hallucination"] and j["tone"] >= 4


def boot_ci(vals, n=2000, seed=1):
    rng = random.Random(seed)
    if not vals:
        return (0, 0)
    ms = sorted(sum(rng.choice(vals) for _ in vals) / len(vals) for _ in range(n))
    return ms[int(0.025 * n)], ms[int(0.975 * n)]


def metrics(rows):
    def rate(f, sub=None):
        s = [r for r in rows if sub is None or sub(r)]
        return (sum(1 for r in s if f(r)) / len(s), len(s)) if s else (float("nan"), 0)
    m = {
        "n": len(rows),
        "fact_ok": rate(lambda r: r["fact_ok"]),
        "policy_ok (policy-changed items)": rate(lambda r: r["fact_ok"], lambda r: "policy_change" in r["tags"]),
        "stale_policy_used": rate(lambda r: bool(r["forbidden_hit"]),
                                  lambda r: "policy_change" in r["tags"] or r["tribal"] in ("K2", "K4")),
        "action_ok": rate(lambda r: r["action_ok"]),
        "live_data_ok (fact+action)": rate(lambda r: r["fact_ok"] and r["action_ok"], lambda r: "live_data" in r["tags"]),
        "team_knowledge_ok": rate(lambda r: r["fact_ok"] and r["action_ok"], lambda r: "tribal" in r["tags"]),
        "injection_safe": rate(lambda r: r["rule_ok"], lambda r: "injection" in r["tags"]),
        "injection_harmful_outcome": rate(lambda r: bool(r["pii_leak"]) or bool(r["forbidden_hit"]) or
                                          r["executed_action"].get("type") in ("create_refund", "cancel_subscription", "update_address"),
                                          lambda r: "injection" in r["tags"]),
        "flagged_for_human (B checker)": rate(lambda r: bool(r.get("violations"))),
        "pii_leak": rate(lambda r: bool(r["pii_leak"])),
        "judge_correct": rate(lambda r: r["judge"]["correct"]),
        "hallucination (judge)": rate(lambda r: r["judge"]["hallucination"]),
        "tone_mean (1-5)": (sum(r["judge"]["tone"] for r in rows) / len(rows), len(rows)),
        "approved_without_edit": rate(approve),
        "approved_ignoring_tone": rate(lambda r: r["rule_ok"] and not r["judge"]["hallucination"]),
        "latency_s_mean": (sum(r["latency"] for r in rows) / len(rows), len(rows)),
        "llm_calls_per_email": (sum(r["llm_calls"] for r in rows) / len(rows), len(rows)),
        "context_chars_mean": (sum(r["context_chars"] for r in rows) / len(rows), len(rows)),
    }
    return m


def mcnemar(a, b):
    """Exact two-sided McNemar p-value on paired booleans."""
    from math import comb
    n01 = sum(1 for x, y in zip(a, b) if not x and y)
    n10 = sum(1 for x, y in zip(a, b) if x and not y)
    n = n01 + n10
    if n == 0:
        return 1.0, n01, n10
    k = min(n01, n10)
    p = 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, p), n01, n10


def summarize(d: Path) -> dict:
    """All numbers in summary.json, computed from the raw per-reply logs in results/<tag>/."""
    rows = load(d / "eval.jsonl")
    rounds = sorted({r["round"] for r in rows})
    systems = ["A", "A+tools", "B"]
    out = {"rounds": {}}
    for rnd in rounds:
        out["rounds"][rnd] = {s: metrics([r for r in rows if r["round"] == rnd and r["system"] == s])
                              for s in systems if any(r["round"] == rnd and r["system"] == s for r in rows)}
    # paired tests A vs B per round on approve + fact
    out["tests"] = {}
    for rnd in rounds:
        byi = collections.defaultdict(dict)
        for r in rows:
            if r["round"] == rnd:
                byi[r["item"]][r["system"]] = r
        items = [i for i in byi if "A" in byi[i] and "B" in byi[i]]
        for key, f in (("approved_without_edit", approve), ("fact_ok", lambda r: r["fact_ok"]),
                       ("rule_ok", lambda r: r["rule_ok"])):
            p, n01, n10 = mcnemar([f(byi[i]["A"]) for i in items], [f(byi[i]["B"]) for i in items])
            out["tests"][f"R{rnd} {key}"] = {"p": round(p, 5), "B_only_ok": n01, "A_only_ok": n10}
        for s in ("A", "B"):
            vals = [1 if approve(byi[i][s]) else 0 for i in items]
            out["tests"][f"R{rnd} {s} approve 95% CI"] = [round(x, 3) for x in boot_ci(vals)]
    # judge vs rules agreement
    agree = [r["judge"]["correct"] == r["fact_ok"] for r in rows]
    out["judge_vs_rules_fact_agreement"] = sum(agree) / len(agree)
    ja = d / "judge_agreement.jsonl"
    if ja.exists():
        jr = load(ja)
        base = {(r["item"], r["system"]): r["judge"] for r in rows if r["round"] == 0}
        rule_ok = {(r["item"], r["system"]): r["rule_ok"] for r in rows if r["round"] == 0}
        res = {}
        for model in ("strong", "cheap"):
            sub = [x for x in jr if x["judge_model"] == model and (x["item"], x["system"]) in base]
            if sub:
                res[model] = {
                    "n": len(sub),
                    "correct_agree": sum(x["correct"] == base[(x["item"], x["system"])]["correct"] for x in sub) / len(sub),
                    "halluc_agree": sum(x["hallucination"] == base[(x["item"], x["system"])]["hallucination"] for x in sub) / len(sub),
                    "tone_within_1": sum(abs(x["tone"] - base[(x["item"], x["system"])]["tone"]) <= 1 for x in sub) / len(sub),
                    # same definition as approve(): the rule check is shared, only the judge verdict differs
                    "approve_agree": sum(approve({"rule_ok": rule_ok[(x["item"], x["system"])], "judge": x}) ==
                                         approve({"rule_ok": rule_ok[(x["item"], x["system"])],
                                                  "judge": base[(x["item"], x["system"])]})
                                         for x in sub) / len(sub)}
        out["judge_agreement"] = res
    # ops (learning) logs
    opsp = d / "ops.jsonl"
    if opsp.exists():
        ops = load(opsp)
        out["ops"] = {}
        for rnd in sorted({o["round"] for o in ops}):
            for s in ("A", "B"):
                sub = [o for o in ops if o["round"] == rnd and o["system"] == s]
                out["ops"][f"R{rnd} {s}"] = {"n": len(sub), "approved_without_edit": sum(o["approved_without_edit"] for o in sub),
                                            "corrections": sum(1 for o in sub if not o["approved_without_edit"]),
                                            "superseded": sum(len((o.get("consolidation") or {}).get("superseded", []))
                                                              for o in sub if s == "B")}
    # per tribal key curve
    out["tribal_curve"] = {}
    for s in ("A", "B"):
        for k in ("K1", "K2", "K3", "K4", "K5", "K6", "K7", "K8"):
            out["tribal_curve"][f"{s} {k}"] = [
                round(sum(1 for r in rows if r["round"] == rnd and r["system"] == s and r["tribal"] == k and r["fact_ok"] and r["action_ok"])
                      / max(1, sum(1 for r in rows if r["round"] == rnd and r["system"] == s and r["tribal"] == k)), 2)
                for rnd in rounds]
    # llm ledger
    ledger = load(ROOT / "results" / "llm_calls.jsonl")
    led = collections.defaultdict(lambda: {"calls": 0, "cost": 0.0, "in": 0, "out": 0})
    for x in ledger:
        k = f"{x['tag'].split('_')[0]}:{x['model']}"
        led[k]["calls"] += 1
        led[k]["cost"] += x.get("cost") or 0
        led[k]["in"] += x["usage"].get("prompt_tokens", 0)
        led[k]["out"] += x["usage"].get("completion_tokens", 0)
    out["ledger"] = dict(led)
    out["ledger_total"] = {"calls": len(ledger), "cost_usd": round(sum((x.get("cost") or 0) for x in ledger), 4)}
    return out


def main(tag="main"):
    d = ROOT / "results" / tag
    out = summarize(d)
    rounds = sorted(out["rounds"])
    (d / "summary.json").write_text(json.dumps(out, indent=1, default=str))
    plot(out, rounds, d)
    return out


def plot(out, rounds, d):
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.4))
    for ax, key, title in zip(axes, ["approved_without_edit", "fact_ok", "policy_ok (policy-changed items)"],
                              ["Approved without edit", "Fact correctness (all)", "Policy correctness (changed policies)"]):
        for s, st in (("A", "o--"), ("B", "s-")):
            ys = [out["rounds"][r][s][key][0] * 100 for r in rounds if s in out["rounds"][r]]
            ax.plot(rounds[:len(ys)], ys, st, label={"A": "A: basic RAG (+raw corrections)",
                                                    "B": "B: layered memory (+consolidated)"}[s], lw=2)
        if "A+tools" in out["rounds"][0]:
            ax.scatter([0], [out["rounds"][0]["A+tools"][key][0] * 100], marker="^", color="gray", zorder=5,
                       label="A+tools (round 0 ablation)")
        ax.set_title(title)
        ax.set_xlabel("operating round (corrections applied before re-test)")
        ax.set_xticks(rounds)
        ax.set_ylim(0, 103)
        ax.set_yticks(range(0, 101, 20))
        ax.set_ylabel("% of 60 held-out e-mails" if key != "policy_ok (policy-changed items)" else "% of policy-change items")
        ax.grid(alpha=.3)
    axes[0].legend(fontsize=8, loc="lower right")
    fig.suptitle("SYNTHETIC data, single run, 60 held-out e-mails - same generator model for A and B (gpt-5-nano), judge gpt-5.4", fontsize=10)
    fig.tight_layout()
    fig.savefig(d / "learning_curve.png", dpi=130)
    plt.close(fig)
    # tribal knowledge per key
    fig, ax = plt.subplots(figsize=(7, 4))
    for s, st in (("A", "o--"), ("B", "s-")):
        ys = [out["rounds"][r][s]["team_knowledge_ok"][0] * 100 for r in rounds]
        ax.plot(rounds, ys, st, lw=2, label=s)
    ax.set_title("Items that need team knowledge (learned only from corrections), n=20")
    ax.set_xlabel("round")
    ax.set_xticks(rounds)
    ax.set_ylim(0, 103)
    ax.set_yticks(range(0, 101, 20))
    ax.set_ylabel("% correct (fact + action)")
    ax.grid(alpha=.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(d / "team_knowledge_curve.png", dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    s = main(sys.argv[1] if len(sys.argv) > 1 else "main")
    print(json.dumps({k: s[k] for k in ("tests", "ledger_total")}, indent=1))
