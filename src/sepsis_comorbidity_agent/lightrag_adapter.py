"""LightRAG adapter for sepsis × comorbidity evidence retrieval.

Custom embedding function bypasses LightRAG's built-in openai_embed because Volcengine
Ark's multimodal endpoint (/v3/embeddings/multimodal) returns a non-standard response:
    body.data.embedding            (single object, NOT body.data[0].embedding)
We call the Volcengine API directly with urllib and return np.ndarray, which LightRAG's
EmbeddingFunc wrapper accepts.

The chat function uses DeepSeek (deepseek-v4-flash) for entity extraction during indexing
and for the final answer composition during retrieval.

Usage:
    from sepsis_comorbidity_agent.lightrag_adapter import build_lightrag, index_evidence

    rag = build_lightrag()              # configured for our env
    index_evidence(rag, "data/seed/evidence_chunks.jsonl")  # build index
    results = await rag.aquery("sepsis × CKD fluid overload", param=QueryParam(mode="hybrid"))
"""
from __future__ import annotations

import asyncio
import json
import os
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
from dotenv import load_dotenv

# Load .env from project root on import
load_dotenv()

# ============================================================
# Custom embedding function (Volcengine Ark multimodal)
# ============================================================
_ARK_EMBED_URL = "https://ark.cn-beijing.volces.com/api/v3/embeddings/multimodal"


async def volcengine_embed(
    texts: list[str],
    model: str | None = None,
    **kwargs,
) -> np.ndarray:
    """Custom embedding function for Volcengine Ark multimodal endpoint.

    Returns np.ndarray shape (len(texts), 2048) — what LightRAG's EmbeddingFunc expects.
    Handles the non-standard `body.data.embedding` response shape.

    Called one text at a time because the multimodal endpoint takes a single content list
    per request (batch support exists but is rate-limited; sequential is safer).
    """
    api_key = os.getenv("ARK_DOUBAO_API_KEY") or os.getenv("HUANYU_EMBED_API_KEY")
    endpoint_id = os.getenv("HUANYU_EMBED_ENDPOINT_ID")
    if not api_key or not endpoint_id:
        raise RuntimeError(
            "Volcengine embedding credentials missing. "
            "Set ARK_DOUBAO_API_KEY and HUANYU_EMBED_ENDPOINT_ID in .env"
        )

    embeddings: list[np.ndarray] = []
    for text in texts:
        # Truncate very long texts to avoid API limits
        if len(text) > 4000:
            text = text[:4000]
        payload = {
            "model": endpoint_id,
            "input": [{"type": "text", "text": text}],
        }
        req = urllib.request.Request(
            _ARK_EMBED_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
        )
        # Run blocking urllib call in thread pool to stay async-friendly
        loop = asyncio.get_event_loop()

        def _call() -> list[float]:
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = json.loads(resp.read())
            # Volcengine multimodal returns: body["data"]["embedding"]
            data = body["data"]
            if isinstance(data, dict):
                return data["embedding"]
            elif isinstance(data, list) and len(data) > 0:
                # Defensive: handle future list-shape change
                return data[0]["embedding"]
            else:
                raise RuntimeError(f"Unexpected embedding response shape: {type(data)}")

        emb = await loop.run_in_executor(None, _call)
        embeddings.append(np.array(emb, dtype=np.float32))

    return np.array(embeddings)


# ============================================================
# DeepSeek chat completion (for LightRAG entity extraction / arbiter)
# ============================================================
async def deepseek_complete(
    prompt: str,
    system_prompt: str | None = None,
    history_messages: list[dict] | None = None,
    **kwargs,
) -> str:
    """DeepSeek chat completion for LightRAG's entity extraction + clustering.

    Uses DeepSeek V4 Flash (cheap + fast). Returns the assistant message text.

    IMPORTANT: max_tokens is floored at 2048 because DeepSeek sometimes returns
    empty/truncated responses below that threshold, which breaks LightRAG's
    entity-extraction delimiter parsing (produces 0 entities per chunk).
    """
    from openai import AsyncOpenAI

    api_key = os.getenv("DEEPSEEK_API_KEY") or os.getenv("HUANYU_BULK_API_KEY")
    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
    model = os.getenv("LLM_CHAT_MODEL", "deepseek-chat")  # DeepSeek resolves to v4-flash

    if not api_key:
        raise RuntimeError("DEEPSEEK_API_KEY missing in .env")

    # Floor max_tokens at 2048 — LightRAG passes small values (e.g. 512) for
    # some calls that cause DeepSeek to return empty/truncated extractions.
    max_tokens = max(int(kwargs.get("max_tokens", 2048) or 2048), 2048)
    temperature = float(kwargs.get("temperature", 0.0) or 0.0)

    client = AsyncOpenAI(api_key=api_key, base_url=base_url)

    messages: list[dict] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    if history_messages:
        messages.extend(history_messages)
    messages.append({"role": "user", "content": prompt})

    # Retry up to 3 times on empty/truncated responses
    last_err = None
    for attempt in range(3):
        try:
            response = await client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            content = response.choices[0].message.content or ""
            # Reject empty or too-short responses (likely truncated)
            if len(content.strip()) >= 50:
                return content
            # Too short → retry with larger max_tokens
            max_tokens = min(max_tokens * 2, 8192)
        except Exception as e:
            last_err = e
            await asyncio.sleep(1.0 * (attempt + 1))

    if last_err:
        raise last_err
    return ""


async def deepseek_complete_with_usage(
    prompt: str,
    system_prompt: str | None = None,
    history_messages: list[dict] | None = None,
    **kwargs,
) -> tuple[str, dict]:
    """Variant that also returns token usage (for budget tracking)."""
    from openai import AsyncOpenAI

    api_key = os.getenv("DEEPSEEK_API_KEY") or os.getenv("HUANYU_BULK_API_KEY")
    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
    model = os.getenv("LLM_CHAT_MODEL", "deepseek-chat")
    max_tokens = max(int(kwargs.get("max_tokens", 2048) or 2048), 2048)
    temperature = float(kwargs.get("temperature", 0.0) or 0.0)
    client = AsyncOpenAI(api_key=api_key, base_url=base_url)

    messages: list[dict] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    if history_messages:
        messages.extend(history_messages)
    messages.append({"role": "user", "content": prompt})

    response = await client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    usage = {
        "prompt_tokens": getattr(response.usage, "prompt_tokens", 0),
        "completion_tokens": getattr(response.usage, "completion_tokens", 0),
        "total_tokens": getattr(response.usage, "total_tokens", 0),
    }
    return response.choices[0].message.content or "", usage


# ============================================================
# LightRAG instance factory
# ============================================================
def build_lightrag(
    workspace_dir: str | Path = "data/processed/lightrag_index",
    embedding_dim: int = 2048,
):
    """Construct a configured LightRAG instance with Volcengine embedding + DeepSeek chat.

    Returns a LightRAG object ready for `await rag.apipipeline_enqueue(...)` or
    `await rag.ainsert(...)` / `await rag.aquery(...)`.
    """
    from lightrag import LightRAG, QueryParam
    from lightrag.base import EmbeddingFunc

    workspace = Path(workspace_dir)
    workspace.mkdir(parents=True, exist_ok=True)

    # Wrap our async embed function with EmbeddingFunc so LightRAG knows its dim
    embed_func = EmbeddingFunc(
        embedding_dim=embedding_dim,
        max_token_size=4000,
        func=lambda texts: volcengine_embed(texts),
    )

    rag = LightRAG(
        working_dir=str(workspace),
        embedding_func=embed_func,
        llm_model_func=deepseek_complete,  # async (prompt, system_prompt, ...) -> str
        llm_model_name="deepseek-chat (deepseek-v4-flash)",
        llm_model_max_async=4,  # conservative rate limit
        summary_context_size=8192,
    )
    return rag


# ============================================================
# Lifecycle helpers — LightRAG 1.5+ requires explicit storage init
# ============================================================
async def init_storages(rag) -> None:
    """Initialize pipeline + KV + vector + graph storages (required before ainsert/aquery)."""
    if hasattr(rag, "initialize_storages"):
        await rag.initialize_storages()


async def finalize_storages(rag) -> None:
    """Flush + close storages. Call after all operations complete."""
    if hasattr(rag, "finalize_storages"):
        await rag.finalize_storages()


# ============================================================
# Indexing helper
# ============================================================
async def index_evidence(
    rag,
    evidence_path: str | Path = "data/seed/evidence_chunks.jsonl",
    limit: int | None = None,
) -> dict:
    """Index evidence chunks into LightRAG. Caller MUST call init_storages(rag) first.

    Each chunk's `text` field is the indexed content; metadata (entities_a/b, risk_types,
    evidence_level) is preserved as a prefix header for retrieval context.

    Returns a summary dict: {n_indexed, n_failed, total_chunks}.
    """
    evidence_path = Path(evidence_path)
    chunks = []
    with open(evidence_path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            chunks.append(json.loads(line))
    if limit:
        chunks = chunks[:limit]

    n_ok, n_fail = 0, 0
    for c in chunks:
        # Build a contextualized text with metadata header
        header = (
            f"[Evidence {c.get('evidence_id','')} | Level {c.get('evidence_level','?')} | "
            f"Source: {c.get('source','?')} | Type: {c.get('source_type','?')}]\n"
            f"Title: {c.get('title','')}\n"
            f"Entities B: {', '.join(c.get('entities_b',[]))}\n"
            f"Risk types: {', '.join(c.get('risk_types',[]))}\n"
            f"Citation: {c.get('citation_hint','')}\n"
            f"DOI: {c.get('doi','')} PMID: {c.get('pmid','')}\n\n"
        )
        text = header + c.get("text", "")
        try:
            await rag.ainsert(text)
            n_ok += 1
            # Pace calls to respect rate limits
            if n_ok % 5 == 0:
                await asyncio.sleep(1.0)
        except Exception as e:
            print(f"  [FAIL] {c.get('evidence_id','?')}: {type(e).__name__}: {str(e)[:120]}")
            n_fail += 1

    return {"n_indexed": n_ok, "n_failed": n_fail, "total_chunks": len(chunks)}


# ============================================================
# Query helper
# ============================================================
async def query_evidence(
    rag,
    query: str,
    mode: str = "hybrid",
    top_k: int = 10,
) -> str:
    """Query the LightRAG index. Caller MUST call init_storages(rag) first.

    Returns the LLM-synthesized answer with citations (may be empty string on failure).
    """
    from lightrag import QueryParam
    param = QueryParam(mode=mode, top_k=top_k)
    try:
        result = await rag.aquery(query, param=param)
        return result or ""
    except Exception as e:
        print(f"  [query FAIL] {type(e).__name__}: {str(e)[:200]}")
        return ""


if __name__ == "__main__":
    # Smoke test
    async def smoke():
        rag = build_lightrag()
        # Just test embedding works through the wrapper
        emb = await volcengine_embed(["sepsis × CKD test"])
        print(f"Embedding OK: shape={emb.shape}")
        # Test chat
        ans = await deepseek_complete("Reply with: OK")
        print(f"Chat OK: {ans!r}")

    asyncio.run(smoke())
