"""Asynchronous client for any OpenAI-compatible endpoint (vLLM, Ollama, LM Studio, cloud APIs).

* Sampling parameters and a deterministic seed are set explicitly on every request.
* Per-call metrics are captured: prompt/completion tokens, latency and time to first token.
* Structured output is requested with ``response_format=json_schema``; if a server rejects the
  schema the call is retried without it and the reply is parsed leniently.
* In the ``mock`` profile no network call is made: agents return canned replies.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from typing import Any, Callable, Optional

from . import settings

_clients: dict[str, Any] = {}


def stage_seed(*parts: object) -> int:
    """Deterministic 32-bit seed from any identifying parts (material, stage, attempt...)."""
    digest = hashlib.sha256(":".join(str(p) for p in parts).encode()).hexdigest()
    return int(digest[:8], 16)


def _client(base_url: str):
    if base_url not in _clients:
        from openai import AsyncOpenAI  # lazy import: the mock profile does not need it

        cfg = settings.get()
        _clients[base_url] = AsyncOpenAI(
            base_url=base_url, api_key=cfg.api_key, timeout=cfg.request_timeout_s
        )
    return _clients[base_url]


def parse_json_lenient(text: str) -> Any:
    """``json.loads`` that tolerates Markdown fences and leading/trailing prose."""
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```\s*$", "", t).strip()
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        match = re.search(r"[\{\[].*[\}\]]", t, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise


def _schema_rejected(err: Exception) -> bool:
    s = str(err).lower()
    return any(k in s for k in ("response_format", "json_schema", "structured"))


async def chat(
    agent: str,
    system: str,
    user: str,
    *,
    seed: int,
    json_schema: Optional[dict] = None,
    stream: bool = False,
    on_token: Optional[Callable[[str], None]] = None,
    mock_reply: Optional[str] = None,
) -> tuple[str, dict]:
    """Run one agent call. Returns ``(text, metrics)``."""
    cfg = settings.get()
    if cfg.mock:
        await asyncio.sleep(0.01)
        text = mock_reply if mock_reply is not None else "{}"
        if on_token:
            for piece in re.findall(r"\S+\s*", text):
                on_token(piece)
        return text, {"prompt_tokens": 0, "completion_tokens": 0, "latency_s": 0.01, "ttft_s": 0.0}

    spec = cfg.agents[agent]
    endpoint = cfg.endpoint_for(agent)
    client = _client(endpoint.base_url)
    kwargs: dict[str, Any] = dict(
        model=endpoint.model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=spec.temperature,
        top_p=spec.top_p,
        seed=seed,
    )
    if spec.max_tokens:  # no cap when unset: the server allows up to its context length
        kwargs["max_tokens"] = spec.max_tokens
    if json_schema is not None:
        kwargs["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": f"{agent}_output", "schema": json_schema},
        }

    last_err: Optional[Exception] = None
    for attempt in range(cfg.max_retries + 1):
        t0 = time.perf_counter()
        try:
            if stream:
                return await _stream(client, kwargs, t0, on_token)
            r = await client.chat.completions.create(**kwargs)
            usage = getattr(r, "usage", None)
            return r.choices[0].message.content or "", {
                "prompt_tokens": getattr(usage, "prompt_tokens", 0) or 0,
                "completion_tokens": getattr(usage, "completion_tokens", 0) or 0,
                "latency_s": time.perf_counter() - t0,
                "ttft_s": None,
            }
        except Exception as err:  # noqa: BLE001 - retried and re-raised below
            last_err = err
            if "response_format" in kwargs and _schema_rejected(err):
                kwargs.pop("response_format")
                continue
            await asyncio.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Agent '{agent}' failed after retries: {last_err}")


async def _stream(client, kwargs: dict, t0: float, on_token) -> tuple[str, dict]:
    s = await client.chat.completions.create(
        stream=True, stream_options={"include_usage": True}, **kwargs
    )
    ttft: Optional[float] = None
    parts: list[str] = []
    reasoning: list[str] = []
    usage = {"prompt_tokens": 0, "completion_tokens": 0}
    async for chunk in s:
        if getattr(chunk, "usage", None):
            usage = {
                "prompt_tokens": chunk.usage.prompt_tokens or 0,
                "completion_tokens": chunk.usage.completion_tokens or 0,
            }
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta
        piece = getattr(delta, "content", None)
        if piece:
            if ttft is None:
                ttft = time.perf_counter() - t0
            parts.append(piece)
            if on_token:
                on_token(piece)
        else:
            # some servers/parsers put the whole answer in a "reasoning" field when streaming
            extra = getattr(delta, "reasoning_content", None) or getattr(delta, "reasoning", None)
            if extra:
                reasoning.append(extra)
    text = "".join(parts)
    if not text.strip() and reasoning:
        # an empty sheet is worse than an answer that arrived in the wrong field
        text = "".join(reasoning).replace("<turn|>", "").strip()
        usage["fallback"] = "reasoning"
        if on_token:
            on_token(text)
    usage.update({"latency_s": time.perf_counter() - t0, "ttft_s": ttft})
    return text, usage


async def embed(texts: list[str]) -> list[list[float]]:
    """Embed texts with the configured embeddings endpoint (hashed vectors in mock mode)."""
    cfg = settings.get()
    if cfg.mock or cfg.embeddings is None:
        return [hashed_embedding(t) for t in texts]
    client = _client(cfg.embeddings.base_url)
    r = await client.embeddings.create(model=cfg.embeddings.model, input=texts)
    return [item.embedding for item in r.data]


def hashed_embedding(text: str, dim: int = 256) -> list[float]:
    """Deterministic bag-of-words vector. Good enough to test retrieval without a model."""
    vec = [0.0] * dim
    for token in re.findall(r"[a-záéíóúüñ0-9]+", text.lower()):
        h = int(hashlib.md5(token.encode()).hexdigest(), 16)
        vec[h % dim] += 1.0
    norm = sum(v * v for v in vec) ** 0.5 or 1.0
    return [v / norm for v in vec]
