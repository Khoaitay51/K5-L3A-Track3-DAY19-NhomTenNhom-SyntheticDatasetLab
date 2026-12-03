"""Minimal Ollama HTTP client for LAB 19 rollouts (Docker / local)."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


DEFAULT_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
DEFAULT_TIMEOUT_S = float(os.environ.get("OLLAMA_TIMEOUT_S", "120"))
DEFAULT_RETRIES = int(os.environ.get("OLLAMA_RETRIES", "2"))


@dataclass
class OllamaResponse:
    model: str
    text: str
    latency_ms: int
    raw: dict[str, Any]


class OllamaError(RuntimeError):
    """Raised when Ollama is unreachable or returns an unusable payload."""


def _http_json(
    method: str,
    url: str,
    payload: dict[str, Any] | None = None,
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> dict[str, Any]:
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise OllamaError(f"HTTP {exc.code} from {url}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise OllamaError(f"Cannot reach Ollama at {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise OllamaError(f"Timeout talking to Ollama at {url}") from exc

    try:
        return json.loads(body) if body else {}
    except json.JSONDecodeError as exc:
        raise OllamaError(f"Non-JSON response from {url}: {body[:200]!r}") from exc


def list_models(base_url: str = DEFAULT_BASE_URL, timeout_s: float = 10.0) -> list[str]:
    """Return model names from /api/tags."""
    payload = _http_json("GET", f"{base_url}/api/tags", timeout_s=timeout_s)
    models = payload.get("models") or []
    names: list[str] = []
    for item in models:
        name = item.get("name") or item.get("model")
        if name:
            names.append(str(name))
    return names


def resolve_model(
    preferred: str | None = None,
    base_url: str = DEFAULT_BASE_URL,
) -> str:
    """Pick a model: CLI/env override, else first tag from the running Ollama."""
    candidate = (preferred or os.environ.get("OLLAMA_MODEL") or "").strip()
    available = list_models(base_url=base_url)
    if not available:
        raise OllamaError(
            f"No models found at {base_url}/api/tags. "
            "Pull one first, e.g. `ollama pull qwen2.5:3b`."
        )
    if candidate:
        if candidate in available:
            return candidate
        # Allow short name match (qwen2.5 matches qwen2.5:3b)
        for name in available:
            if name == candidate or name.startswith(candidate + ":") or candidate.startswith(name):
                return name
        raise OllamaError(
            f"Requested model {candidate!r} not in Ollama tags: {available}"
        )
    return available[0]


def chat(
    messages: list[dict[str, str]],
    model: str | None = None,
    temperature: float = 0.7,
    base_url: str = DEFAULT_BASE_URL,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    retries: int = DEFAULT_RETRIES,
) -> OllamaResponse:
    """Call /api/chat (non-stream) and return assistant text."""
    resolved = resolve_model(preferred=model, base_url=base_url)
    payload = {
        "model": resolved,
        "messages": messages,
        "stream": False,
        "options": {"temperature": temperature},
    }

    last_err: Exception | None = None
    for attempt in range(retries + 1):
        started = time.perf_counter()
        try:
            raw = _http_json(
                "POST",
                f"{base_url}/api/chat",
                payload=payload,
                timeout_s=timeout_s,
            )
            text = ""
            msg = raw.get("message") or {}
            if isinstance(msg, dict):
                text = str(msg.get("content") or "")
            if not text:
                text = str(raw.get("response") or "")
            latency_ms = int((time.perf_counter() - started) * 1000)
            return OllamaResponse(
                model=resolved,
                text=text,
                latency_ms=latency_ms,
                raw=raw,
            )
        except OllamaError as exc:
            last_err = exc
            if attempt >= retries:
                break
            time.sleep(1.5 * (attempt + 1))

    assert last_err is not None
    raise last_err


def ping(base_url: str = DEFAULT_BASE_URL) -> dict[str, Any]:
    """Health check helper used by Makefile / run_all.sh."""
    models = list_models(base_url=base_url)
    return {
        "ok": True,
        "base_url": base_url,
        "models": models,
        "default_model": models[0] if models else None,
    }


if __name__ == "__main__":
    try:
        info = ping()
        print(json.dumps(info, ensure_ascii=False, indent=2))
    except OllamaError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        raise SystemExit(1) from exc
