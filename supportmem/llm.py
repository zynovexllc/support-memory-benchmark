"""OpenAI-compatible chat client: global rate limit, Retry-After back-off, disk cache, usage ledger.

The code uses two logical model roles, "cheap" (generator, consolidator, cross-judge) and "strong"
(data generator, judge). They are mapped to real model names with MODEL_CHEAP / MODEL_STRONG. The
cache key is computed from the request with the role name, so cached responses stay valid whichever
provider or model name you configure.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "cache" / "llm"
LEDGER = ROOT / "results" / "llm_calls.jsonl"
RATE_PER_MIN = float(os.environ.get("LLM_RATE_PER_MIN", "9"))
ROLE_DEFAULTS = {"cheap": "gpt-5-nano", "strong": "gpt-5.4"}

_lock = threading.Lock()
_last_start = [0.0]


class CacheMiss(RuntimeError):
    """Raised in cache-only mode (LLM_CACHE_ONLY=1) when a request is not in cache/llm."""


def _config() -> dict[str, str]:
    """Environment variables win over a local .env file (KEY=VALUE lines)."""
    vals: dict[str, str] = {}
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip()
    vals.update({k: v for k, v in os.environ.items() if k.startswith(("OPENAI_", "MODEL_", "LLM_"))})
    return vals


def resolve_model(role: str, cfg: dict[str, str] | None = None) -> str:
    cfg = _config() if cfg is None else cfg
    return cfg.get(f"MODEL_{role.upper()}") or ROLE_DEFAULTS.get(role, role)


def cache_key(body: dict) -> str:
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def _pace() -> None:
    gap = 60.0 / RATE_PER_MIN
    with _lock:
        now = time.time()
        wait = _last_start[0] + gap - now
        if wait > 0:
            time.sleep(wait)
        _last_start[0] = time.time()


def chat(model: str, messages: list[dict], *, tag: str, json_mode: bool = True,
         reasoning_effort: str | None = None, max_attempts: int = 8) -> dict:
    """Returns {"content", "usage", "cost", "latency", "cached"}; cached by request hash."""
    body: dict = {"model": model, "messages": messages}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    if reasoning_effort:
        body["reasoning_effort"] = reasoning_effort
    cpath = CACHE / f"{cache_key(body)}.json"
    if cpath.exists():
        out = json.loads(cpath.read_text())
        out["cached"] = True
        return out
    cfg = _config()
    if cfg.get("LLM_CACHE_ONLY") == "1":
        raise CacheMiss(f"no cached response for tag={tag!r} (LLM_CACHE_ONLY=1)")
    base = cfg.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    token = cfg.get("OPENAI_API_KEY")
    if not token:
        raise RuntimeError("OPENAI_API_KEY is not set (see .env.example)")
    data = json.dumps({**body, "model": resolve_model(model, cfg)}).encode()
    opener = urllib.request.build_opener()
    for attempt in range(1, max_attempts + 1):
        _pace()
        req = urllib.request.Request(f"{base}/chat/completions", data=data, headers={
            "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        t0 = time.time()
        try:
            with opener.open(req, timeout=300) as r:
                payload = json.loads(r.read())
            latency = time.time() - t0
            content = payload["choices"][0]["message"]["content"] or ""
            out = {"content": content, "usage": payload.get("usage", {}),
                   "cost": None, "latency": latency,
                   "model": payload.get("model"), "cached": False}
            CACHE.mkdir(parents=True, exist_ok=True)
            cpath.write_text(json.dumps(out))
            LEDGER.parent.mkdir(parents=True, exist_ok=True)
            with _lock, LEDGER.open("a") as f:
                f.write(json.dumps({"ts": time.time(), "tag": tag, "model": model,
                                    "latency": round(latency, 2), "cost": out["cost"],
                                    "usage": out["usage"], "attempt": attempt}) + "\n")
            return out
        except urllib.error.HTTPError as e:
            retry = e.headers.get("Retry-After") if e.headers else None
            wait = float(retry) if retry and retry.replace(".", "").isdigit() else 10 * attempt
            if e.code in (429, 500, 502, 503, 504) and attempt < max_attempts:
                time.sleep(min(wait, 120))
                continue
            raise RuntimeError(f"LLM HTTP {e.code}: {e.read()[:300]!r}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt < max_attempts:
                time.sleep(10 * attempt)
                continue
            raise
    raise RuntimeError("unreachable")


def chat_json(model: str, messages: list[dict], *, tag: str, **kw) -> tuple[dict, dict]:
    out = chat(model, messages, tag=tag, **kw)
    txt = out["content"].strip()
    if txt.startswith("```"):
        txt = txt.strip("`").split("\n", 1)[1] if "\n" in txt else txt
    try:
        return json.loads(txt), out
    except json.JSONDecodeError:
        start, end = txt.find("{"), txt.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(txt[start:end + 1]), out
            except json.JSONDecodeError:
                pass
        return {"_parse_error": txt[:500]}, out
