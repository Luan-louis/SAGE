"""Unified LLM client for sepsis × comorbidity screening.

Wraps DeepSeek (sync + async) with retry, structured output support,
and a stub fallback for offline testing.

Used by:
  - safety_agent.py (full_system LLM arbiter)
  - naive_rag.py (pure_llm baseline)
  - run_baselines.py (all 4 methods)
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any

from dotenv import load_dotenv
from openai import AsyncOpenAI, OpenAI

load_dotenv()


def _get_deepseek_creds() -> tuple[str, str, str]:
    api_key = os.getenv("DEEPSEEK_API_KEY") or os.getenv("HUANYU_BULK_API_KEY", "")
    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
    model = os.getenv("LLM_CHAT_MODEL", "deepseek-chat")
    return api_key, base_url, model


# ============================================================
# Sync interface (simpler for batch processing)
# ============================================================
def chat_sync(
    prompt: str,
    system_prompt: str | None = None,
    history: list[dict] | None = None,
    model: str | None = None,
    temperature: float = 0.0,
    max_tokens: int = 2048,
    timeout: int = 30,
    retries: int = 1,
) -> str:
    """Synchronous chat completion via DeepSeek.

    Floors max_tokens at 2048 (DeepSeek sometimes returns empty below this).

    DeepSeek V4 Flash may spend tokens on internal reasoning. We disable
    thinking by default for batch throughput and fall back to
    ``reasoning_content`` if ``content`` is empty.
    """
    api_key, base_url, default_model = _get_deepseek_creds()
    if not api_key:
        raise RuntimeError("LLM API key is not configured.")

    model = model or default_model
    max_tokens = max(max_tokens, 2048)

    messages: list[dict] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": prompt})

    client = OpenAI(api_key=api_key, base_url=base_url, timeout=timeout)
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            # Prefer non-thinking mode for cheaper/faster batch inference.
            # Fall back without extra_body if the endpoint rejects it.
            create_kwargs = dict(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            try:
                resp = client.chat.completions.create(
                    **create_kwargs,
                    extra_body={"thinking": {"type": "disabled"}},
                )
            except Exception:
                resp = client.chat.completions.create(**create_kwargs)

            msg = resp.choices[0].message
            content = (msg.content or "").strip()
            if not content:
                # Some V4 responses put text only in reasoning_content
                content = (
                    getattr(msg, "reasoning_content", None)
                    or getattr(msg, "reasoning", None)
                    or ""
                )
                if isinstance(content, str):
                    content = content.strip()
                else:
                    content = ""
            # Accept any non-empty answer; short replies (e.g. "OK") are valid
            if content:
                return content
        except Exception as e:
            last_err = e
            if attempt < retries:
                import time
                time.sleep(1.0 * (attempt + 1))
    if last_err:
        raise last_err
    return ""


# ============================================================
# Structured output — extract risk level from LLM response
# ============================================================
_RISK_PATTERN = re.compile(
    r'\b(HIGH|MEDIUM|LOW|UNKNOWN)\b',
    re.IGNORECASE,
)


def parse_risk_level(text: str) -> str:
    """Extract HIGH/MEDIUM/LOW/UNKNOWN from LLM response.

    Looks for explicit labels; falls back to UNKNOWN.
    """
    if not text:
        return "unknown"
    # First try a labeled pattern
    m = re.search(r'(?:risk[_\s-]*level|risk|severity)[:\s]*["\']*([A-Z]+)', text, re.IGNORECASE)
    if m:
        candidate = m.group(1).upper()
        if candidate in ("HIGH", "MEDIUM", "LOW", "UNKNOWN"):
            return candidate.lower()
    # Fall back to first occurrence
    m = _RISK_PATTERN.search(text)
    if m:
        return m.group(1).lower()
    return "unknown"


def parse_json_response(text: str) -> dict[str, Any] | None:
    """Try to extract a JSON object from LLM response (handles ```json fences)."""
    if not text:
        return None
    # Strip ```json fences
    m = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', text, re.DOTALL)
    if m:
        text = m.group(1)
    else:
        # Find raw JSON object
        m = re.search(r'\{[^{}]*"(?:risk_level|risk)"[^{}]*\}', text, re.DOTALL)
        if m:
            text = m.group(0)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


# ============================================================
# Stub fallback (for offline testing / no API key)
# ============================================================
def _stub_response(prompt: str) -> str:
    """Deterministic stub response when no API key configured."""
    prompt_lower = prompt.lower()
    if any(kw in prompt_lower for kw in ["ckd", "kidney", "renal"]):
        return "risk_level: HIGH\nrisk_type: antagonistic_treatment_effect\nrationale: CKD requires dose adjustment and fluid overload caution in sepsis."
    if any(kw in prompt_lower for kw in ["cirrhos", "liver"]):
        return "risk_level: HIGH\nrisk_type: synergistic_progression\nrationale: Cirrhosis amplifies sepsis mortality via SBP and coagulopathy."
    if any(kw in prompt_lower for kw in ["neutropen", "transplant", "hiv", "immunosupp"]):
        return "risk_level: HIGH\nrisk_type: synergistic_progression\nrationale: Immunocompromised host requires broadened empiric coverage."
    return "risk_level: UNKNOWN\nrationale: Insufficient information."


# ============================================================
# Async wrapper (re-exports lightrag_adapter functions for consistency)
# ============================================================
async def chat_async(
    prompt: str,
    system_prompt: str | None = None,
    history: list[dict] | None = None,
    **kwargs,
) -> str:
    """Async wrapper using lightrag_adapter's deepseek_complete."""
    from .lightrag_adapter import deepseek_complete
    return await deepseek_complete(
        prompt, system_prompt=system_prompt, history_messages=history, **kwargs
    )


if __name__ == "__main__":
    # Smoke test
    print("[sync]", chat_sync("Reply with: OK")[:50])
    print("[parse]", parse_risk_level("The risk_level is HIGH based on..."))
    print("[json]", parse_json_response('```json\n{"risk_level": "medium"}\n```'))
