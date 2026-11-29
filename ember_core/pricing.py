"""Muse Ember prices and cost math.

Source: https://dev.meta.ai/docs/pricing-rate-limits (read 2026-11-29).
muse-ember-1.0, Standard mode, per 1M tokens:

    tier                      cached input   input   output
    <= 200K input tokens         $0.004      $0.10   $0.50
    >  200K input tokens         $0.012      $0.30   $1.50

The tier is set by the request's total input tokens (cached included), and a
long-context request is billed at the long rates in full. `cached_tokens` is a
subset of input tokens, billed at the cached rate instead of the input rate.
Reasoning tokens are part of output tokens.

All math is done in Decimal so that a re-count of the ledger matches the sum of
the per-call values exactly.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

MODEL = "muse-ember-1.0"
LONG_CONTEXT_THRESHOLD = 200_000
CONTEXT_WINDOW = 1_048_576

_M = Decimal(1_000_000)
RATES = {
    "standard": {"cached": Decimal("0.004"), "input": Decimal("0.10"), "output": Decimal("0.50")},
    "long": {"cached": Decimal("0.012"), "input": Decimal("0.30"), "output": Decimal("1.50")},
}

# Ledger values are stored with 9 decimals (a nano-dollar); one call can cost less than a micro-dollar.
QUANT = Decimal("0.000000001")


def normalize_usage(usage: dict | None) -> dict:
    """Map Chat Completions or Responses usage to {input, cached, output, reasoning}."""
    u = usage or {}
    if "prompt_tokens" in u or "completion_tokens" in u:
        inp = u.get("prompt_tokens") or 0
        out = u.get("completion_tokens") or 0
        cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
        reasoning = (u.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0
    else:
        inp = u.get("input_tokens") or 0
        out = u.get("output_tokens") or 0
        cached = (u.get("input_tokens_details") or {}).get("cached_tokens") or 0
        reasoning = (u.get("output_tokens_details") or {}).get("reasoning_tokens") or 0
    return {"input": int(inp), "cached": int(min(cached, inp)), "output": int(out), "reasoning": int(reasoning)}


def tier_for(input_tokens: int) -> str:
    return "long" if input_tokens > LONG_CONTEXT_THRESHOLD else "standard"


def cost_tokens(input_tokens: int, output_tokens: int, cached_tokens: int = 0) -> Decimal:
    r = RATES[tier_for(input_tokens)]
    cached = min(cached_tokens, input_tokens)
    usd = ((input_tokens - cached) * r["input"] + cached * r["cached"] + output_tokens * r["output"]) / _M
    return usd.quantize(QUANT, rounding=ROUND_HALF_UP)


def cost_usage(usage: dict | None) -> Decimal:
    n = normalize_usage(usage)
    return cost_tokens(n["input"], n["output"], n["cached"])


def to_float(d: Decimal) -> float:
    return float(d.quantize(QUANT, rounding=ROUND_HALF_UP))
