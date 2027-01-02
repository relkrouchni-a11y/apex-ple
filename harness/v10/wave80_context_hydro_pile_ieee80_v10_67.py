"""APEX-HERMES v10.67 — Wave 80 Module:
Prefix-Cache-Aware Long-Horizon Context Management (LazySweep / MAR+MX / Contexture / TACO)
+ Deterministic Engineering Verifiers (NRCS TR-55 & Rational Method, FHWA GEC-12 Driven Piles,
USACE Infinite Slope Stability, IEEE Std 80-2013 Grounding, IESNA Lumen Method, ISO 9613-2 Acoustics).

Strictly non-Kaggle primary sources:
- LazySweep: arXiv:2612.28038 (Dec 2026) — Mark Now, Sweep Later under prefix caching
- MAR + MX: arXiv:2611.22238v1 (Nov 2026) — Context Has a Price (break-even + deterministic digests)
- Contexture: arXiv:2611.26980v1 (Nov 2026) — Tool-operation supersession + pressure-gated commit
- TACO: arXiv:2604.19572v3 (May 2026) — Frozen regex rule pool + Critical Bypass
- USDA-NRCS TR-55 / NEH-630 Subpart H & FHWA HEC-22 (4th Ed., 2024)
- FHWA GEC-12 (NHI-16-009) & USACE EM 1110-2-1902
- IEEE Std 80-2013, IESNA Lighting Handbook, ISO 9613-2 / ASHRAE Acoustics
"""

from __future__ import annotations

import math
import re
import shlex
from dataclasses import dataclass, field
from typing import Any


# =============================================================================
# 1. PREFIX-CACHE-AWARE LONG-HORIZON CONTEXT MANAGEMENT
# =============================================================================

@dataclass
class ContextSegment:
    """Tracked prompt segment for LazySweep (arXiv:2612.28038)."""
    idx: int
    tokens: int
    stub_tokens: int
    dead: bool = False
    swept: bool = False
    rent_paid: float = 0.0

    @property
    def reclaimable(self) -> int:
        return max(0, self.tokens - self.stub_tokens)


def lazy_sweep_step(
    segments: list[ContextSegment],
    w: float = 1.0,
    r: float = 0.08,
    eviction_q: float = 0.0,
) -> list[int]:
    """Online LazySweep (arXiv:2612.28038): amortizes KV re-prefill against cached rent.

    Returns indices of segments swept (replaced with stubs) before the next LLM call.
    """
    r_eff = r + (w - r) * max(0.0, min(1.0, eviction_q))
    dead_unswept = [s for s in segments if s.dead and not s.swept]
    if not dead_unswept:
        return []

    swept_ids: list[int] = []
    for c_seg in dead_unswept:
        suffix = [s for s in segments if s.idx >= c_seg.idx]
        rent = sum(
            s.rent_paid + r_eff * s.reclaimable
            for s in suffix
            if s.dead and not s.swept
        )
        rewrite_tokens = sum(
            s.stub_tokens if (s.dead and not s.swept) else s.tokens
            for s in suffix
            if not s.swept
        )
        price = (w - r_eff) * rewrite_tokens
        if rent >= price:
            for s in suffix:
                if s.dead and not s.swept:
                    s.swept = True
                    swept_ids.append(s.idx)
            break

    for s in segments:
        if s.dead and not s.swept:
            s.rent_paid += r_eff * s.reclaimable
    return swept_ids


_MX_KEEP_LINE_RE = re.compile(
    r"^(def |class |async def |func |fn |ERROR|FAIL|PASS|CRITICAL|Traceback|File \"|@@ )"
)


def mar_should_flush(
    obs_tokens: list[int],
    masked: list[bool],
    turn_t: int,
    c: float = 0.1,
    keep_recent: int = 10,
    max_turns: int = 250,
    median_turns: int = 59,
    floor_rem: int = 25,
) -> bool:
    """Closed-form MAR break-even rule (arXiv:2611.22238v1, Eq. 2): R * c * B > (1 - c) * S."""
    cutoff = max(0, len(obs_tokens) - keep_recent)
    b_tok = sum(obs_tokens[i] for i in range(cutoff) if not masked[i])
    if b_tok <= 0:
        return False
    s_tok = sum(obs_tokens[i] for i in range(len(obs_tokens)) if i >= cutoff or not masked[i])
    rem = min(max_turns - turn_t, max(median_turns - turn_t, floor_rem))
    return (rem * c * b_tok) > ((1.0 - c) * s_tok)


def mx_deterministic_digest(step_k: int, text: str, max_lines: int = 12) -> str:
    """Zero-LLM MX deterministic digest with recall-k pointer (arXiv:2611.22238v1)."""
    if len(text) <= 300:
        return text
    kept = [ln.strip() for ln in text.splitlines() if _MX_KEEP_LINE_RE.search(ln)]
    head = kept[:max_lines]
    body = "\n".join(head) if head else text[:200].replace("\n", " ")
    return f"[digest step={step_k} chars={len(text)}; run `recall {step_k}` for full]\n{body}"


@dataclass
class ToolObservation:
    """Tracked tool observation for Contexture supersession (arXiv:2611.26980v1)."""
    turn: int
    kind: str  # "read", "edit", "shell", "test"
    target: str
    tokens: int
    passed: bool = True
    superseded_at: int | None = None


def normalize_shell_target(cmd: str) -> str:
    try:
        toks = shlex.split(cmd)
        return " ".join(toks[:3])
    except ValueError:
        return cmd.strip()[:80]


def mark_contexture_supersessions(obs: list[ToolObservation], cur: ToolObservation) -> None:
    """Marks superseded prior observations; failing tests are NEVER superseded until a passing rerun."""
    for prev in obs:
        if prev.superseded_at is not None or prev.turn >= cur.turn:
            continue
        if cur.kind in ("read", "edit") and prev.kind in ("read", "edit") and prev.target == cur.target:
            if prev.passed:
                prev.superseded_at = cur.turn
        elif cur.kind == "test" and prev.kind == "test" and prev.target == cur.target:
            if cur.passed:
                prev.superseded_at = cur.turn
        elif cur.kind == "shell" and prev.kind == "shell" and prev.target == cur.target:
            if prev.passed:
                prev.superseded_at = cur.turn


def select_contexture_commit_batch(
    obs: list[ToolObservation],
    cur_turn: int,
    cached_prefix_tokens: int,
    kv_occupancy: float,
    grace_rounds: int = 2,
    reprefill_cap: int = 6,
    overflow: bool = False,
) -> list[ToolObservation]:
    """Cold commit (cost==0) or pressure-gated commit (kv_occupancy>0.80 and cost<=6*gain)."""
    eligible = [
        o for o in obs
        if o.superseded_at is not None and (cur_turn - o.superseded_at) >= grace_rounds
    ]
    if not eligible:
        return []
    earliest_idx = min(obs.index(o) for o in eligible)
    prefix_before_cut = sum(o.tokens for o in obs[:earliest_idx])
    gain = sum(o.tokens for o in eligible)
    cost = max(0, cached_prefix_tokens - prefix_before_cut)
    if cost == 0:
        return eligible
    if overflow or (kv_occupancy > 0.80 and cost <= reprefill_cap * gain):
        return eligible
    return []


_TACO_CRITICAL_RE = re.compile(
    r"(Traceback \(most recent call last\)|SyntaxError|Segmentation fault|FATAL:|panic:|AssertionError|CRITICAL)",
    re.IGNORECASE,
)


@dataclass
class TACORule:
    """Frozen regex compression rule (arXiv:2604.19572v3)."""
    rule_id: str
    trigger_regex: str
    keep_patterns: list[str] = field(default_factory=list)
    strip_patterns: list[str] = field(default_factory=list)
    keep_first_n: int = 5
    keep_last_n: int = 10
    max_lines: int = 40
    summary_header: str = "[taco-compressed]"
    priority: int = 0
    confidence: float = 0.85
    times_applied: int = 0

    @property
    def score(self) -> float:
        return self.confidence * (self.times_applied + 1)


def apply_taco_compression(
    command: str,
    output: str,
    rules: list[TACORule],
) -> tuple[str, str | None]:
    """Entry-time observational compression with Eq. 1 Critical Bypass (never strips errors)."""
    if _TACO_CRITICAL_RE.search(output):
        return output, None
    matched = [r for r in rules if re.search(r.trigger_regex, command)]
    if not matched:
        return output, None
    rule = max(matched, key=lambda r: (r.priority, r.score))
    lines = output.splitlines()
    if len(lines) <= rule.max_lines:
        return output, None

    keep_res = [re.compile(p) for p in rule.keep_patterns]
    strip_res = [re.compile(p) for p in rule.strip_patterns]
    head = lines[:rule.keep_first_n]
    tail = lines[-rule.keep_last_n:] if rule.keep_last_n > 0 else []
    mid_end = len(lines) - rule.keep_last_n if rule.keep_last_n > 0 else len(lines)
    mid = lines[rule.keep_first_n:mid_end]
    kept_mid = [
        ln for ln in mid
        if (not any(sr.search(ln) for sr in strip_res))
        and (not keep_res or any(kr.search(ln) for kr in keep_res))
    ]
    omitted = len(mid) - len(kept_mid)
    rule.times_applied += 1
    out = "\n".join([rule.summary_header, *head, *kept_mid, f"... ({omitted} lines omitted)", *tail])
    return out, rule.rule_id


def compact_repair_findings_text(findings_json: str, max_chars: int = 6000) -> str:
    """Runtime helper for serve.py: preserves CRITICAL defects verbatim while trimming verbose non-critical bloat."""
    if len(findings_json) <= max_chars:
        return findings_json
    lines = findings_json.splitlines()
    crit_lines = [ln for ln in lines if _TACO_CRITICAL_RE.search(ln) or '"code"' in ln or '"path"' in ln or '"detail"' in ln]
    joined = "\n".join(crit_lines)
    if len(joined) <= max_chars:
        return f"[TACO-MX compacted from {len(findings_json)} chars; all critical fields preserved]\n{joined}"
    return joined[:max_chars - 64] + f"\n... [truncated {len(joined) - (max_chars - 64)} chars]"


# =============================================================================
# 2. STORMWATER HYDROLOGY (NRCS TR-55 & RATIONAL METHOD)
# =============================================================================

def verify_nrcs_cn_runoff(
    cn: float,
    precip: float,
    claimed_q: float,
    unit: str = "in",
    ia_ratio: float = 0.20,
    rel_tol: float = 0.02,
    abs_tol: float = 1e-3,
) -> dict[str, Any]:
    """NRCS TR-55 / NEH-630 Subpart H direct runoff with strict P > Ia guard."""
    if not (0.0 < cn <= 100.0) or precip < 0.0 or not (0.0 <= ia_ratio <= 1.0):
        return {"ok": False, "code": "WAVE80_NRCS_CN_DOMAIN_FAIL", "detail": f"Invalid CN={cn}, P={precip}, lambda={ia_ratio}"}
    s = ((1000.0 / cn) - 10.0) if unit == "in" else ((25400.0 / cn) - 254.0)
    ia = ia_ratio * s
    q_true = 0.0 if precip <= ia else ((precip - ia) ** 2) / (precip - ia + s)
    err = abs(claimed_q - q_true)
    ok = err <= max(abs_tol, rel_tol * abs(q_true))
    code = "OK" if ok else ("WAVE80_NRCS_CN_UNGUARDED_IA_FAIL" if precip <= ia and claimed_q > abs_tol else "WAVE80_NRCS_CN_RUNOFF_FAIL")
    return {
        "ok": ok,
        "code": code,
        "S": round(s, 6),
        "Ia": round(ia, 6),
        "Q_true": round(q_true, 6),
        "Q_claimed": claimed_q,
    }


def verify_rational_peak_discharge(
    c_runoff: float,
    intensity: float,
    area: float,
    claimed_qp: float,
    unit_system: str = "SI_ha",
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """FHWA HEC-22 Rational Method: Qp = C*i*A/Ku (Ku=1.0 IP, 360 SI_ha, 3.6 SI_km2)."""
    ku_map = {"IP": 1.0, "SI_ha": 360.0, "SI_km2": 3.6}
    if unit_system not in ku_map:
        return {"ok": False, "code": "WAVE80_RATIONAL_UNIT_FAIL", "detail": f"Unknown unit_system={unit_system}"}
    ku = ku_map[unit_system]
    qp_true = (c_runoff * intensity * area) / ku
    ok = abs(claimed_qp - qp_true) <= max(1e-4, rel_tol * abs(qp_true))
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE80_RATIONAL_SI_DIVISOR_FAIL",
        "Qp_true": round(qp_true, 6),
        "Qp_claimed": claimed_qp,
        "Ku": ku,
    }


# =============================================================================
# 3. GEOTECHNICAL: INFINITE SLOPE STABILITY & FHWA GEC-12 DRIVEN PILES
# =============================================================================

def verify_infinite_slope_fs(
    c_prime: float,
    phi_deg: float,
    beta_deg: float,
    depth_z: float,
    gamma: float,
    claimed_fs: float,
    parallel_seepage: bool = True,
    gamma_w: float = 9.81,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """USACE EM 1110-2-1902 infinite slope FS (dry vs parallel seepage with gamma'/gamma_sat)."""
    phi_r = math.radians(phi_deg)
    beta_r = math.radians(beta_deg)
    denom = gamma * depth_z * math.sin(beta_r) * math.cos(beta_r)
    cohesion_term = c_prime / denom
    if parallel_seepage:
        gamma_prime = gamma - gamma_w
        friction_term = (gamma_prime / gamma) * (math.tan(phi_r) / math.tan(beta_r))
    else:
        friction_term = math.tan(phi_r) / math.tan(beta_r)
    fs_true = cohesion_term + friction_term
    ok = abs(claimed_fs - fs_true) <= max(1e-3, rel_tol * abs(fs_true))
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE80_INFINITE_SLOPE_SEEPAGE_FAIL",
        "FS_true": round(fs_true, 6),
        "FS_claimed": claimed_fs,
    }


def verify_fhwa_driven_pile_sand_beta(
    wt_depth: float,
    z_mid: float,
    gamma_above: float,
    gamma_sat: float,
    beta_coeff: float,
    claimed_fs: float,
    gamma_w: float = 9.81,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """FHWA GEC-12 beta-method in sand: f_s = beta * sigma'_v using EFFECTIVE stress below WT."""
    if z_mid <= wt_depth:
        sigma_v_eff = gamma_above * z_mid
    else:
        sigma_v_eff = gamma_above * wt_depth + (gamma_sat - gamma_w) * (z_mid - wt_depth)
    fs_true = beta_coeff * sigma_v_eff
    ok = abs(claimed_fs - fs_true) <= max(1e-3, rel_tol * abs(fs_true))
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE80_FHWA_PILE_TOTAL_STRESS_FAIL",
        "sigma_v_eff": round(sigma_v_eff, 4),
        "fs_true": round(fs_true, 4),
        "fs_claimed": claimed_fs,
    }


def verify_fhwa_driven_pile_clay_alpha(
    diameter_m: float,
    length_m: float,
    s_u_kpa: float,
    sigma_v_eff_kpa: float,
    claimed_ru_kn: float,
    rel_tol: float = 0.03,
) -> dict[str, Any]:
    """FHWA GEC-12 / API alpha-method in clay: f_s = alpha*s_u, q_b = 9*s_u."""
    psi = s_u_kpa / max(sigma_v_eff_kpa, 1e-6)
    alpha = min(1.0, 0.5 * (psi ** -0.5) if psi <= 1.0 else 0.5 * (psi ** -0.25))
    f_s = alpha * s_u_kpa
    q_b = 9.0 * s_u_kpa
    r_s = f_s * (math.pi * diameter_m * length_m)
    r_b = q_b * (math.pi * (diameter_m ** 2) / 4.0)
    r_u = r_s + r_b
    ok = abs(claimed_ru_kn - r_u) <= max(1e-2, rel_tol * abs(r_u))
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE80_FHWA_PILE_CLAY_ALPHA_FAIL",
        "alpha": round(alpha, 5),
        "R_u_true": round(r_u, 4),
        "R_u_claimed": claimed_ru_kn,
    }


# =============================================================================
# 4. IEEE STD 80-2013 GROUNDING, IESNA LUMEN METHOD & ISO 9613-2 ACOUSTICS
# =============================================================================

def verify_ieee80_grounding(
    rho: float,
    rho_s: float,
    h_s_m: float,
    t_s: float,
    body_weight_kg: int,
    claimed_e_touch: float,
    claimed_e_step: float,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """IEEE Std 80-2013 Annex B tolerable touch & step voltage verifier (h_s strictly in meters)."""
    k = 0.116 if body_weight_kg == 50 else 0.157
    cs = 1.0 - (0.09 * (1.0 - rho / rho_s)) / (2.0 * h_s_m + 0.09)
    e_touch = (1000.0 + 1.5 * cs * rho_s) * k / math.sqrt(t_s)
    e_step = (1000.0 + 6.0 * cs * rho_s) * k / math.sqrt(t_s)
    ok_touch = abs(claimed_e_touch - e_touch) <= max(0.5, rel_tol * abs(e_touch))
    ok_step = abs(claimed_e_step - e_step) <= max(0.5, rel_tol * abs(e_step))
    ok = ok_touch and ok_step
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE80_IEEE80_TOUCH_STEP_SWAP_FAIL",
        "Cs": round(cs, 6),
        "E_touch_true": round(e_touch, 2),
        "E_step_true": round(e_step, 2),
    }


def verify_iesna_lumen_method(
    length_ft: float,
    width_ft: float,
    h_rc_ft: float,
    n_fixtures: int,
    lumens_per_fixture: float,
    cu: float,
    llf: float,
    claimed_rcr: float,
    claimed_fc: float,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """IESNA Lumen Method: RCR = 5*h_rc*(L+W)/(L*W), E_fc = N*Phi*CU*LLF/(L*W), 1 fc = 10.76391 lux."""
    rcr_true = 5.0 * h_rc_ft * (length_ft + width_ft) / (length_ft * width_ft)
    fc_true = (n_fixtures * lumens_per_fixture * cu * llf) / (length_ft * width_ft)
    ok_rcr = abs(claimed_rcr - rcr_true) <= max(0.02, rel_tol * abs(rcr_true))
    ok_fc = abs(claimed_fc - fc_true) <= max(0.1, rel_tol * abs(fc_true))
    ok = ok_rcr and ok_fc
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE80_IESNA_LUMEN_RCR_FAIL",
        "RCR_true": round(rcr_true, 4),
        "E_fc_true": round(fc_true, 2),
        "E_lux_true": round(fc_true * 10.76391, 2),
    }


def verify_iso9613_acoustics(
    levels_db: list[float],
    claimed_total_db: float,
    distance_m: float,
    claimed_a_div_db: float,
    hemispherical: bool = False,
    abs_tol_db: float = 0.15,
) -> dict[str, Any]:
    """ISO 9613-2 incoherent dB addition (10*log10) & geometric divergence (+11 spherical / +8 hemispherical)."""
    tot_true = 10.0 * math.log10(sum(10.0 ** (lv / 10.0) for lv in levels_db))
    a_div_true = 20.0 * math.log10(distance_m) + (8.0 if hemispherical else 11.0)
    ok_tot = abs(claimed_total_db - tot_true) <= abs_tol_db
    ok_div = abs(claimed_a_div_db - a_div_true) <= abs_tol_db
    ok = ok_tot and ok_div
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE80_ISO9613_DB_ADDITION_FAIL",
        "L_total_true": round(tot_true, 4),
        "A_div_true": round(a_div_true, 4),
    }


# =============================================================================
# 5. WAVE 80 SELFTEST SUITE
# =============================================================================

def run_wave80_selftest() -> dict[str, Any]:
    """Verifies clean engineering & context-policy math + 6 deterministic sabotage catches."""
    # --- A. Context management algorithms ---
    segs = [
        ContextSegment(idx=0, tokens=1000, stub_tokens=40, dead=True),
        ContextSegment(idx=1, tokens=1000, stub_tokens=40, dead=True),
        ContextSegment(idx=2, tokens=200, stub_tokens=40, dead=False),
    ]
    swept_any: list[int] = []
    for _ in range(15):
        swept_any.extend(lazy_sweep_step(segs, w=1.0, r=0.08))
    assert 0 in swept_any and 1 in swept_any, f"LazySweep failed to amortize sweep: {swept_any}"

    assert mar_should_flush([2000] * 12, [False] * 12, turn_t=15, c=0.1, keep_recent=10) is False
    assert mar_should_flush([20000, 20000] + [1000] * 10, [False] * 12, turn_t=15, c=0.1, keep_recent=10) is True
    dig = mx_deterministic_digest(7, "noise\n" * 80 + "ERROR: zero division\n" + "ok\n" * 20)
    assert "recall 7" in dig and "ERROR: zero division" in dig

    obs = [
        ToolObservation(turn=1, kind="test", target="pytest test_a.py", tokens=500, passed=False),
        ToolObservation(turn=2, kind="test", target="pytest test_a.py", tokens=500, passed=False),
    ]
    mark_contexture_supersessions(obs, obs[1])
    assert obs[0].superseded_at is None, "Failing test must NOT be superseded by another failure"
    pass_obs = ToolObservation(turn=3, kind="test", target="pytest test_a.py", tokens=400, passed=True)
    obs.append(pass_obs)
    mark_contexture_supersessions(obs, pass_obs)
    assert obs[0].superseded_at == 3 and obs[1].superseded_at == 3
    batch = select_contexture_commit_batch(obs, cur_turn=5, cached_prefix_tokens=0, kv_occupancy=0.5)
    assert len(batch) == 2

    rule = TACORule(rule_id="r_pytest", trigger_regex=r"pytest", keep_patterns=[r"PASSED|FAILED"], max_lines=5, keep_first_n=1, keep_last_n=1)
    crit_out = "Traceback (most recent call last):\n" + "line\n" * 20
    c_res, c_rid = apply_taco_compression("pytest -q", crit_out, [rule])
    assert c_rid is None and c_res == crit_out, "TACO Critical Bypass failed"
    verb_out = "\n".join([f"info line {i}" for i in range(25)] + ["3 PASSED"])
    v_res, v_rid = apply_taco_compression("pytest -q", verb_out, [rule])
    assert v_rid == "r_pytest" and "omitted" in v_res

    # --- B. Clean engineering ground-truth checks ---
    assert verify_nrcs_cn_runoff(80, 4.0, 2.0417, unit="in")["ok"]
    assert verify_nrcs_cn_runoff(60, 1.0, 0.0, unit="in")["ok"]
    assert verify_rational_peak_discharge(0.75, 101.6, 4.8562, 1.0279, unit_system="SI_ha")["ok"]
    assert verify_infinite_slope_fs(5.0, 30.0, 25.0, 2.5, 19.62, 0.8852, parallel_seepage=True)["ok"]
    assert verify_fhwa_driven_pile_sand_beta(2.0, 10.0, 18.0, 20.0, 0.50, 58.76)["ok"]
    assert verify_fhwa_driven_pile_clay_alpha(0.4, 12.0, 60.0, 54.0, 508.49)["ok"]
    assert verify_ieee80_grounding(400.0, 2500.0, 0.102, 0.5, 50, 621.04, 1992.02)["ok"]
    assert verify_iesna_lumen_method(22.0, 15.0, 6.5, 6, 2600.0, 0.80, 0.85, 3.6439, 32.15)["ok"]
    assert verify_iso9613_acoustics([80.0, 80.0], 83.01, 100.0, 51.00, hemispherical=False)["ok"]

    # --- C. 6 Deterministic Sabotage Checks ---
    sabotages = [
        verify_nrcs_cn_runoff(60, 1.0, 0.0175, unit="in"),                                # unguarded P < Ia
        verify_rational_peak_discharge(0.75, 101.6, 4.8562, 370.04, unit_system="SI_ha"), # missing /360
        verify_infinite_slope_fs(5.0, 30.0, 25.0, 2.5, 19.62, 1.5043, parallel_seepage=True), # omitted gamma'/gamma_sat
        verify_fhwa_driven_pile_sand_beta(2.0, 10.0, 18.0, 20.0, 0.50, 98.00),            # total stress instead of effective
        verify_ieee80_grounding(400.0, 2500.0, 0.102, 0.5, 50, 1992.02, 621.04),          # swapped touch/step 1.5 vs 6.0
        verify_iso9613_acoustics([80.0, 80.0], 86.02, 100.0, 51.00, hemispherical=False), # 20*log10 instead of 10*log10
    ]
    caught = [s["code"] for s in sabotages if not s["ok"]]
    assert len(caught) == 6, f"Expected 6 sabotage catches, got {caught}"
    return {
        "ok": True,
        "wave": 80,
        "version": "v10.67",
        "sabotage_caught": len(caught),
        "caught_codes": caught,
    }



def run_wave80_context_hydro_pile_ieee80_guard(
    nrcs_spec: dict[str, Any] | None = None,
    rational_spec: dict[str, Any] | None = None,
    slope_spec: dict[str, Any] | None = None,
    pile_spec: dict[str, Any] | None = None,
    ieee80_spec: dict[str, Any] | None = None,
    acoustics_spec: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Unified engine guard for Wave 80 deterministic engineering checks."""
    blocking: list[dict[str, Any]] = []
    checks: list[tuple[str, Any, dict[str, Any] | None]] = [
        ("nrcs", verify_nrcs_cn_runoff, nrcs_spec),
        ("rational", verify_rational_peak_discharge, rational_spec),
        ("slope", verify_infinite_slope_fs, slope_spec),
        ("pile", verify_fhwa_driven_pile_sand_beta, pile_spec),
        ("ieee80", verify_ieee80_grounding, ieee80_spec),
        ("acoustics", verify_iso9613_acoustics, acoustics_spec),
    ]
    for name, fn, spec in checks:
        if spec is None:
            continue
        res = fn(**spec)
        if not res.get("ok"):
            blocking.append({
                "code": res["code"],
                "detail": f"Wave 80 {name} check failed: {res}",
                "mechanism": f"VERIFIED_MECHANISM: Wave 80 deterministic {name} formula guard",
            })
    return {"passed": len(blocking) == 0, "blocking_errors": blocking}


if __name__ == "__main__":
    print(run_wave80_selftest())
