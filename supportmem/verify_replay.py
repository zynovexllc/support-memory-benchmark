"""Compare a replayed run (results/<tag>/) with the committed run (results/main/).

Timing and call-count fields differ by design (a replay is served from cache/llm/), so they are
ignored. Everything else - every reply, action, score and judge verdict - must be identical.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IGNORED = {"latency", "llm_calls", "cost"}
FILES = ["eval.jsonl", "ops.jsonl", "judge_agreement.jsonl", "ingest_stats.json",
         "b_knowledge_after_round1.json", "b_knowledge_after_round2.json", "b_knowledge_after_round3.json"]


def _load(path: Path):
    if path.suffix == ".jsonl":
        return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    return json.loads(path.read_text())


def diff_rows(expected: list[dict], actual: list[dict]) -> list[str]:
    problems = []
    if len(expected) != len(actual):
        problems.append(f"row count {len(actual)} != {len(expected)}")
    for i, (e, a) in enumerate(zip(expected, actual)):
        for k in sorted(set(e) | set(a)):
            if k not in IGNORED and e.get(k) != a.get(k):
                problems.append(f"row {i} field {k!r} differs")
    return problems


def compare(tag: str, base: str = "main") -> list[str]:
    problems = []
    for name in FILES:
        e_path, a_path = ROOT / "results" / base / name, ROOT / "results" / tag / name
        if not a_path.exists():
            problems.append(f"{name}: missing in results/{tag}/")
            continue
        e, a = _load(e_path), _load(a_path)
        if isinstance(e, list) and e and isinstance(e[0], dict):
            problems += [f"{name}: {p}" for p in diff_rows(e, a)]
        elif e != a:
            problems.append(f"{name}: differs")
    return problems


def main() -> int:
    tag = sys.argv[1] if len(sys.argv) > 1 else "replay"
    problems = compare(tag)
    for p in problems[:50]:
        print("DIFF", p)
    if problems:
        print(f"replay does NOT match results/main ({len(problems)} differences)")
        return 1
    print(f"replay matches results/main: {', '.join(FILES)} identical (ignoring {', '.join(sorted(IGNORED))})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
