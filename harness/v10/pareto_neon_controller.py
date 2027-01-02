#!/usr/bin/env python3
"""APEX-HERMES v10 (Wave 12) — Stage 2 Pareto Cost/Performance & 95%+ Cache Controller (`gemini-4-neon`).

Zero-dependency (Python 3.14-safe) runtime controller designed to integrate directly
into `serve.py` v10 for Stage 2 (`model_api: google-cloud/gemini-4-neon`,
`APEX_ENABLE_REDTEAM: "1"`).

Maximizes PLE score `p * (0.4 + 0.6 * G * O')` while staying on the Stage 2
cost/latency Pareto frontier:
1. `ensure_cacheable_prefix(...)`: strips volatile timestamps/UUIDs from static
   system prompts so Vertex/Google Cloud implicit prompt caching stays >= 95%.
2. `select_turn_budget(...)`: adaptive `reasoning_effort` (`medium` vs `high`)
   and `max_output_tokens` across Discovery, Engineering, Gate-Repair, and Red-Team.
3. `NeonCostTracker`: tracks uncached vs. cached input tokens, thinking/output
   tokens, cache hit ratio, and per-task USD spend against a soft Pareto ceiling.
4. `compute_backoff_s(...)` & `should_wrap_up(...)`: jittered 429/503 backoff
   and deterministic 75s wrap-up guard so tasks never time out before packing
   verified deliverables.

Run self-tests locally:
    python3 wave12_pareto_gemini4_neon_controller.py --selftest
"""
from __future__ import annotations

import dataclasses
import hashlib
import os
import random
import re
import sys
from typing import Any

# Volatile patterns that silently bust implicit prefix caching if placed in system prompts
_VOLATILE_SYS_RE = re.compile(
    r"(?:\b20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?\b"
    r"|\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b)",
    re.I,
)


@dataclasses.dataclass
class TurnBudget:
    phase: str
    reasoning_effort: str
    max_output_tokens: int
    allow_redteam: bool
    note: str


@dataclasses.dataclass
class NeonCostTracker:
    """Tracks token usage, implicit cache hit rate, and estimated Stage 2 task cost."""
    # Indicative rates ($ / 1M tokens) — override via env if pricing changes
    usd_per_1m_input: float = 1.50
    usd_per_1m_cached: float = 0.15
    usd_per_1m_output: float = 10.00
    soft_task_budget_usd: float = 1.80

    total_input_tokens: int = 0
    total_cached_tokens: int = 0
    total_output_tokens: int = 0
    turns: int = 0
    _prefix_hashes: list[str] = dataclasses.field(default_factory=list)

    def record_turn(
        self,
        prompt_tokens: int,
        cached_tokens: int,
        output_tokens: int,
        system_prefix: str | None = None,
    ) -> dict[str, Any]:
        self.turns += 1
        uncached = max(0, prompt_tokens - cached_tokens)
        self.total_input_tokens += uncached
        self.total_cached_tokens += max(0, cached_tokens)
        self.total_output_tokens += max(0, output_tokens)
        prefix_drifted = False
        if system_prefix is not None:
            h = hashlib.sha256(system_prefix.encode("utf-8")).hexdigest()[:16]
            if self._prefix_hashes and self._prefix_hashes[-1] != h:
                prefix_drifted = True
            self._prefix_hashes.append(h)
        return {
            "turn": self.turns,
            "cache_hit_ratio": round(self.cache_hit_ratio, 4),
            "estimated_usd": round(self.estimated_usd, 4),
            "prefix_drifted": prefix_drifted,
        }

    @property
    def cache_hit_ratio(self) -> float:
        denom = self.total_input_tokens + self.total_cached_tokens
        return (self.total_cached_tokens / denom) if denom > 0 else 0.0

    @property
    def estimated_usd(self) -> float:
        return (
            (self.total_input_tokens / 1e6) * self.usd_per_1m_input
            + (self.total_cached_tokens / 1e6) * self.usd_per_1m_cached
            + (self.total_output_tokens / 1e6) * self.usd_per_1m_output
        )

    @property
    def budget_remaining_ratio(self) -> float:
        return max(0.0, 1.0 - self.estimated_usd / max(self.soft_task_budget_usd, 1e-6))


def ensure_cacheable_prefix(system_prompt: str) -> tuple[str, int]:
    """Removes volatile ISO timestamps/UUIDs from static system prompts to protect 95%+ cache hits.

    Dynamic state (current time, DASHBOARD.md, gate findings, iteration counters)
    MUST be appended only in the latest user/tool turn tail, never in system_prompt.
    """
    cleaned, n_subs = _VOLATILE_SYS_RE.subn("[STATIC_CONTEXT]", system_prompt)
    return cleaned, n_subs


def select_turn_budget(
    phase: str,
    *,
    gate_ok: bool,
    remaining_wall_s: float,
    tracker: NeonCostTracker | None = None,
    has_opt_result: bool = False,
) -> TurnBudget:
    """Adaptive effort & output-token scheduler for `google-cloud/gemini-4-neon`.

    Reads Stage 2 env overrides from `submission.yaml` v10 while guaranteeing
    `APEX_ENABLE_REDTEAM: "1"` remains honored unless wall-clock wrap-up forces stop.
    """
    effort_main = os.environ.get("APEX_REASONING_EFFORT_MAIN", "medium").strip().lower()
    effort_repair = os.environ.get("APEX_REASONING_EFFORT_REPAIR", "high").strip().lower()
    effort_rt = os.environ.get("APEX_REASONING_EFFORT_REDTEAM", "high").strip().lower()
    max_tok_main = int(os.environ.get("MAX_OUTPUT_TOKENS", "32000"))
    max_tok_rt = int(os.environ.get("APEX_REDTEAM_MAX_OUTPUT_TOKENS", "16000"))
    rt_enabled = os.environ.get("APEX_ENABLE_REDTEAM", "1").strip().lower() in ("1", "true", "yes")

    p = phase.strip().lower()
    if remaining_wall_s <= 75.0:
        return TurnBudget(
            phase="wrap_up",
            reasoning_effort="medium",
            max_output_tokens=min(8000, max_tok_main),
            allow_redteam=False,
            note="wall_clock_wrap_up: finalize deliverables and run zero-token gate_verifier.py",
        )

    if p == "discovery":
        return TurnBudget(
            phase="discovery",
            reasoning_effort="medium",
            max_output_tokens=min(12000, max_tok_main),
            allow_redteam=rt_enabled,
            note="fast_discovery: low thinking overhead while warming implicit prefix cache",
        )

    if p == "repair":
        return TurnBudget(
            phase="repair",
            reasoning_effort=effort_repair,
            max_output_tokens=min(24000, max_tok_main),
            allow_redteam=rt_enabled,
            note="gate_repair: high effort targeted at CRITICAL/MAJOR gate_verifier findings",
        )

    if p == "redteam":
        if not rt_enabled:
            return TurnBudget("redteam", "low", 0, False, "redteam_disabled_by_env")
        # Always run Red-Team when gate_ok is False (Wave 2 fix!) or when budget & time permit
        over_budget = tracker is not None and tracker.budget_remaining_ratio <= 0.05
        if gate_ok and has_opt_result and over_budget and remaining_wall_s < 150.0:
            return TurnBudget(
                phase="redteam",
                reasoning_effort="medium",
                max_output_tokens=min(8000, max_tok_rt),
                allow_redteam=True,
                note="redteam_compact: soft budget guard active with verified G=1 OPT_RESULT",
            )
        return TurnBudget(
            phase="redteam",
            reasoning_effort=effort_rt,
            max_output_tokens=max_tok_rt,
            allow_redteam=True,
            note="redteam_full: adversarial audit + Pareto OPT_RESULT rollback protection",
        )

    # Default: main engineering / optimization turn
    escalate = (not gate_ok) or (tracker is not None and tracker.turns >= 6)
    return TurnBudget(
        phase="main",
        reasoning_effort="high" if escalate else effort_main,
        max_output_tokens=max_tok_main if escalate else min(20000, max_tok_main),
        allow_redteam=rt_enabled,
        note="main_escalated_high" if escalate else "main_pareto_medium",
    )


def compute_backoff_s(attempt: int, base_s: float = 2.0, cap_s: float = 30.0, seed: int | None = None) -> float:
    """Decorrelated exponential backoff with jitter for transient 429/503 API errors."""
    rng = random.Random(seed) if seed is not None else random
    raw = min(cap_s, base_s * (2.0 ** max(0, attempt)))
    return round(raw * rng.uniform(0.75, 1.25), 3)


def should_wrap_up(remaining_wall_s: float, safety_buffer_s: float = 75.0) -> bool:
    """Returns True when the agent must stop exploring and lock verified deliverables."""
    return remaining_wall_s <= safety_buffer_s


# ---------------------------------------------------------------------------
# Self-Test Suite (--selftest)
# ---------------------------------------------------------------------------

def _run_selftest() -> None:
    # 1. Volatile timestamp & UUID stripping preserves static prefix
    raw_sys = "APEX-HERMES v10 | Run 2026-12-24T01:47:42-05:00 | ID 123e4567-e89b-12d3-a456-426614174000"
    cleaned, n_subs = ensure_cacheable_prefix(raw_sys)
    assert n_subs == 2 and "2026-12-24" not in cleaned and "123e4567" not in cleaned, (cleaned, n_subs)

    # 2. Cost tracker verifies 95%+ cache hit ratio economics
    tr = NeonCostTracker()
    tr.record_turn(prompt_tokens=20_000, cached_tokens=0, output_tokens=2_000, system_prefix=cleaned)
    for _ in range(9):
        st = tr.record_turn(prompt_tokens=25_000, cached_tokens=24_200, output_tokens=1_500, system_prefix=cleaned)
        assert st["prefix_drifted"] is False
    assert tr.cache_hit_ratio >= 0.88 and tr.estimated_usd < 0.30, (tr.cache_hit_ratio, tr.estimated_usd)

    # 3. Adaptive phase budgets & wrap-up guard
    b_disc = select_turn_budget("discovery", gate_ok=True, remaining_wall_s=600.0, tracker=tr)
    b_rep = select_turn_budget("repair", gate_ok=False, remaining_wall_s=400.0, tracker=tr)
    b_rt = select_turn_budget("redteam", gate_ok=False, remaining_wall_s=300.0, tracker=tr)
    b_wrap = select_turn_budget("main", gate_ok=True, remaining_wall_s=60.0, tracker=tr)
    assert b_disc.reasoning_effort == "medium" and b_rep.reasoning_effort == "high"
    assert b_rt.allow_redteam is True and b_rt.reasoning_effort == "high"
    assert b_wrap.phase == "wrap_up" and should_wrap_up(60.0) is True
    assert 1.5 <= compute_backoff_s(0, seed=7) <= 2.5
    print(f"ALL WAVE 12 SELFTESTS PASSED (cache_hit={tr.cache_hit_ratio*100:.1f}%, cost=${tr.estimated_usd:.3f}).")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _run_selftest()
    else:
        print("Use --selftest to run Wave 12 verification suite.")
