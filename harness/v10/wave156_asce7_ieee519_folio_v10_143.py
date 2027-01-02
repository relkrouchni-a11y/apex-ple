"""
APEX-HERMES v10.143 (Wave 156) — Deterministic Seismic, Power-Quality & Context-Folding Guards
==============================================================================================
Pure Python 3 stdlib module implementing six zero-dependency deterministic
verification guards derived from verified non-Kaggle authoritative sources:

1. asce7_22_elf_base_shear_guard
   - ASCE 7-22 Chapter 12.8 Equivalent Lateral Force (ELF) Method 2:
     Eqs. (12.8-1, 12.8-3..7, 12.8-12..14) seismic response coefficient C_s
     with upper/lower bounds (including S_1 >= 0.6g floor), base shear V=C_s*W,
     vertical distribution exponent k (linearly interpolated on 0.5 < T < 2.5s),
     story forces F_x, story shears V_x, and overturning moment M_0.

2. asce7_22_torsional_ax_guard
   - ASCE 7-22 §12.8.4.3 Eq. (12.8-15) accidental torsional amplification
     factor A_x = (delta_max / (1.2 * delta_avg))^2 bounded to [1.0, 3.0],
     catching omitted 1.2 factor (+44%) and omitted 3.0 cap (+10.2%).

3. three_phase_pfc_sizing_guard
   - Balanced 3-phase Power Factor Correction (Eaton/Electrical4U/Schneider):
     Q_c = P*(tan(phi1) - tan(phi2)), C_Y vs C_Delta = C_Y/3, line current
     reduction I_1 -> I_2, and capacitor voltage derating (V_sys / U_N)^2.

4. ieee519_harmonic_resonance_detuning_guard
   - IEEE 519-2022 Table 1 PCC voltage THD/individual harmonic limits, parallel
     resonance order h_r = sqrt(S_sc / Q_c) near 6-pulse harmonics (5,7,11,13),
     and detuned reactor sizing (h_tuned = 1/sqrt(p), V_cap = V_sys/(1-p)).

5. folio_layout_headroom_guard
   - Folio Recoverable Multi-Resolution Context Folding (Ruan et al., Nov 2026,
     arXiv:2611.16627, Eqs. 2-3): post-fold landing point S = B + L + D,
     multi-resolution budget split (L_out, L_head, L_tail), and fold-thrashing
     prevention against APEX-HERMES v12.1's 200k/0.45 safety line.

6. folio_landing_priced_fold_guard
   - Folio landing-priced rebuild trigger (arXiv:2611.16627, Eqs. 4-5):
     K_t = rho_w*(L + D_t), E_t = E_{t-1} + max(0, h_t - S_t), firing
     LANDING_PRICED when E_t >= lambda*K_t or SAFETY_LINE fallback when dossier
     bloat / cache misses stall E_t.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. ASCE 7-22 Chapter 12.8 ELF Base Shear & Vertical Distribution Guard
# ---------------------------------------------------------------------------

def asce7_22_elf_base_shear_guard(
    sds: float,
    sd1: float,
    s1: float,
    r_factor: float,
    ie: float,
    t_period: float,
    tl_period: float,
    stories: Sequence[Tuple[float, float]],
    claimed_v: Optional[float] = None,
    claimed_roof_f: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    ASCE 7-22 §12.8.1.1 (Method 2) & §12.8.3 ELF seismic base shear and vertical
    force distribution.
    stories: sequence of (w_i, h_i) ordered bottom-to-top or top-to-bottom.
    """
    if sds <= 0.0 or sd1 <= 0.0 or s1 < 0.0 or r_factor <= 0.0 or ie <= 0.0:
        raise ValueError("sds, sd1, r_factor, ie must be > 0 and s1 >= 0")
    if t_period <= 0.0 or tl_period <= 0.0 or not stories:
        raise ValueError("t_period, tl_period must be > 0 and stories non-empty")

    r_over_ie = r_factor / ie
    cs_base = sds / r_over_ie  # Eq. (12.8-3)
    if t_period <= tl_period:
        cs_max = sd1 / (t_period * r_over_ie)  # Eq. (12.8-4)
    else:
        cs_max = (sd1 * tl_period) / ((t_period ** 2) * r_over_ie)  # Eq. (12.8-5)

    cs_min_1 = max(0.044 * sds * ie, 0.01)  # Eq. (12.8-6)
    cs_min_2 = (0.5 * s1) / r_over_ie if s1 >= 0.6 else 0.0  # Eq. (12.8-7)

    cs_capped = min(cs_base, cs_max)
    cs_gov = max(cs_capped, cs_min_1, cs_min_2)

    if cs_gov == cs_min_2 and s1 >= 0.6 and cs_min_2 > max(cs_capped, cs_min_1):
        governing_eq = "Eq_12.8-7_S1_ge_0.6_floor"
    elif cs_gov == cs_min_1 and cs_min_1 > cs_capped:
        governing_eq = "Eq_12.8-6_general_floor"
    elif cs_max < cs_base:
        governing_eq = "Eq_12.8-4_or_5_upper_bound"
    else:
        governing_eq = "Eq_12.8-3_base"

    w_total = sum(w for w, _ in stories)
    if w_total <= 0.0:
        raise ValueError("Total seismic weight W must be > 0")
    v_base = cs_gov * w_total

    if t_period <= 0.5:
        k_exp = 1.0
    elif t_period >= 2.5:
        k_exp = 2.0
    else:
        k_exp = 1.0 + 0.5 * (t_period - 0.5)

    # Sort stories by height ascending for consistent indexing (roof = last)
    sorted_stories = sorted(stories, key=lambda pair: pair[1])
    whk = [w * (h ** k_exp) for w, h in sorted_stories]
    sum_whk = sum(whk)
    cvx = [val / sum_whk for val in whk]
    fx = [c * v_base for c in cvx]
    m0 = sum(f * h for f, (_, h) in zip(fx, sorted_stories))
    roof_f = fx[-1]

    # Trap references
    v_no_max_trap = cs_base * w_total
    v_no_min_trap = cs_capped * w_total
    v_no_s1_floor_trap = max(cs_capped, cs_min_1) * w_total
    wh1 = [w * h for w, h in sorted_stories]
    roof_f_k1_trap = (wh1[-1] / sum(wh1)) * v_base

    warnings: List[str] = []
    passed = True
    rel_err_v: Optional[float] = None

    if claimed_v is not None:
        rel_err_v = abs(claimed_v - v_base) / max(v_base, 1e-15)
        if rel_err_v > rel_tol:
            passed = False
            warnings.append(
                f"CLAIMED_V_MISMATCH(claimed={claimed_v:.4f},true={v_base:.4f},rel_err={rel_err_v:.4%})"
            )
            if abs(claimed_v - v_no_max_trap) / max(v_no_max_trap, 1e-15) <= 0.02:
                warnings.append("TRAP_FORGOT_CS_MAX_UPPER_BOUND")
            if abs(claimed_v - v_no_min_trap) / max(v_no_min_trap, 1e-15) <= 0.02:
                warnings.append("TRAP_FORGOT_CS_MIN_LOWER_BOUND")
            if s1 >= 0.6 and abs(claimed_v - v_no_s1_floor_trap) / max(v_no_s1_floor_trap, 1e-15) <= 0.02:
                warnings.append("TRAP_FORGOT_EQ_12_8_7_S1_FLOOR")

    if claimed_roof_f is not None:
        rel_err_rf = abs(claimed_roof_f - roof_f) / max(roof_f, 1e-15)
        if rel_err_rf > rel_tol:
            passed = False
            warnings.append(
                f"CLAIMED_ROOF_F_MISMATCH(claimed={claimed_roof_f:.4f},true={roof_f:.4f},rel_err={rel_err_rf:.4%})"
            )
            if k_exp > 1.05 and abs(claimed_roof_f - roof_f_k1_trap) / max(roof_f_k1_trap, 1e-15) <= 0.02:
                warnings.append("TRAP_USED_K_1_0_INSTEAD_OF_INTERPOLATED_K")

    return {
        "guard": "asce7_22_elf_base_shear_guard",
        "pass": passed,
        "governing_eq": governing_eq,
        "cs_base": round(cs_base, 6),
        "cs_max": round(cs_max, 6),
        "cs_min_1": round(cs_min_1, 6),
        "cs_min_2": round(cs_min_2, 6),
        "cs_gov": round(cs_gov, 6),
        "w_total": round(w_total, 4),
        "v_base": round(v_base, 4),
        "k_exp": round(k_exp, 4),
        "roof_f": round(roof_f, 4),
        "fx_bottom_to_top": [round(val, 4) for val in fx],
        "overturning_moment_m0": round(m0, 4),
        "rel_err_v": round(rel_err_v, 6) if rel_err_v is not None else None,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 2. ASCE 7-22 §12.8.4.3 Accidental Torsional Amplification Factor A_x Guard
# ---------------------------------------------------------------------------

def asce7_22_torsional_ax_guard(
    delta_1: float,
    delta_2: float,
    claimed_ax: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    ASCE 7-22 Eq. (12.8-15): A_x = (delta_max / (1.2 * delta_avg))^2,
    clamped to [1.0, 3.0].
    """
    delta_max = max(abs(delta_1), abs(delta_2))
    delta_avg = 0.5 * (delta_1 + delta_2)
    if delta_avg <= 0.0:
        raise ValueError("Average story displacement delta_avg must be > 0")

    ratio = delta_max / delta_avg
    ax_raw = (delta_max / (1.2 * delta_avg)) ** 2
    ax_bounded = min(max(ax_raw, 1.0), 3.0)
    ax_no_12_trap = ratio ** 2

    warnings: List[str] = []
    passed = True
    rel_err: Optional[float] = None

    if ratio > 1.2:
        warnings.append("TORSIONAL_IRREGULARITY_ACTIVE_RATIO_GT_1_2")

    if claimed_ax is not None:
        rel_err = abs(claimed_ax - ax_bounded) / max(ax_bounded, 1e-15)
        if rel_err > rel_tol:
            passed = False
            warnings.append(
                f"CLAIMED_AX_MISMATCH(claimed={claimed_ax:.4f},true={ax_bounded:.4f},rel_err={rel_err:.4%})"
            )
            if abs(claimed_ax - ax_no_12_trap) / max(ax_no_12_trap, 1e-15) <= 0.02:
                warnings.append("TRAP_OMITTED_1_2_FACTOR_IN_AX")
            if ax_raw > 3.0 and abs(claimed_ax - ax_raw) / max(ax_raw, 1e-15) <= 0.02:
                warnings.append("TRAP_OMITTED_3_0_CAP_ON_AX")

    return {
        "guard": "asce7_22_torsional_ax_guard",
        "pass": passed,
        "delta_max": round(delta_max, 4),
        "delta_avg": round(delta_avg, 4),
        "ratio_max_over_avg": round(ratio, 4),
        "ax_raw": round(ax_raw, 4),
        "ax_bounded": round(ax_bounded, 4),
        "rel_err": round(rel_err, 6) if rel_err is not None else None,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 3. 3-Phase Power Factor Correction Capacitor Sizing Guard
# ---------------------------------------------------------------------------

def three_phase_pfc_sizing_guard(
    p_kw: float,
    pf1: float,
    pf2: float,
    v_ll_v: float,
    freq_hz: float = 60.0,
    connection: str = "delta",
    claimed_qc_kvar: Optional[float] = None,
    claimed_c_uf: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Balanced 3-phase power factor correction bank sizing (Q_c, C_Y vs C_Delta,
    line current reduction I_1 -> I_2).
    """
    if p_kw <= 0.0 or v_ll_v <= 0.0 or freq_hz <= 0.0:
        raise ValueError("p_kw, v_ll_v, freq_hz must be > 0")
    if not (0.0 < pf1 < pf2 <= 1.0):
        raise ValueError("Require 0 < pf1 < pf2 <= 1.0 (lagging power factor improvement)")

    conn = connection.lower()
    if conn not in ("delta", "wye"):
        raise ValueError("connection must be 'delta' or 'wye'")

    phi1 = math.acos(pf1)
    phi2 = math.acos(pf2)
    qc_kvar = p_kw * (math.tan(phi1) - math.tan(phi2))
    qc_var = qc_kvar * 1e3
    omega = 2.0 * math.pi * freq_hz

    c_y_f = qc_var / (omega * (v_ll_v ** 2))
    c_delta_f = c_y_f / 3.0
    c_target_uf = (c_delta_f if conn == "delta" else c_y_f) * 1e6

    i1_a = (p_kw * 1e3) / (math.sqrt(3.0) * v_ll_v * pf1)
    i2_a = (p_kw * 1e3) / (math.sqrt(3.0) * v_ll_v * pf2)
    ic_a = qc_var / (math.sqrt(3.0) * v_ll_v)

    qc_cos_trap = abs(pf2 - pf1) * p_kw

    warnings: List[str] = []
    passed = True
    rel_err_qc: Optional[float] = None
    rel_err_c: Optional[float] = None

    if claimed_qc_kvar is not None:
        rel_err_qc = abs(claimed_qc_kvar - qc_kvar) / max(qc_kvar, 1e-15)
        if rel_err_qc > rel_tol:
            passed = False
            warnings.append(
                f"CLAIMED_QC_MISMATCH(claimed={claimed_qc_kvar:.2f},true={qc_kvar:.2f},rel_err={rel_err_qc:.4%})"
            )
            if abs(claimed_qc_kvar - qc_cos_trap) / max(qc_cos_trap, 1e-15) <= 0.02:
                warnings.append("TRAP_USED_COS_INSTEAD_OF_TAN_FOR_QC")

    if claimed_c_uf is not None:
        rel_err_c = abs(claimed_c_uf - c_target_uf) / max(c_target_uf, 1e-15)
        if rel_err_c > rel_tol:
            passed = False
            warnings.append(
                f"CLAIMED_C_UF_MISMATCH(claimed={claimed_c_uf:.2f},true={c_target_uf:.2f},rel_err={rel_err_c:.4%})"
            )
            if conn == "delta" and abs(claimed_c_uf - c_y_f * 1e6) / (c_y_f * 1e6) <= 0.02:
                warnings.append("TRAP_FORGOT_FACTOR_3_BETWEEN_C_Y_AND_C_DELTA")

    return {
        "guard": "three_phase_pfc_sizing_guard",
        "pass": passed,
        "connection": conn,
        "qc_kvar": round(qc_kvar, 4),
        "c_y_uf": round(c_y_f * 1e6, 2),
        "c_delta_uf": round(c_delta_f * 1e6, 2),
        "c_target_uf": round(c_target_uf, 2),
        "i1_a": round(i1_a, 2),
        "i2_a": round(i2_a, 2),
        "ic_a": round(ic_a, 2),
        "current_reduction_pct": round((1.0 - pf1 / pf2) * 100.0, 2),
        "rel_err_qc": round(rel_err_qc, 6) if rel_err_qc is not None else None,
        "rel_err_c": round(rel_err_c, 6) if rel_err_c is not None else None,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 4. IEEE 519-2022 Parallel Harmonic Resonance & Detuned Reactor Guard
# ---------------------------------------------------------------------------

def ieee519_harmonic_resonance_detuning_guard(
    s_sc_mva: float,
    q_c_mvar: float,
    v_sys_kv: float,
    freq_hz: float = 60.0,
    detuning_p: Optional[float] = None,
    measured_thd_pct: Optional[float] = None,
    claimed_hr: Optional[float] = None,
    claimed_v_cap_v: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Parallel harmonic resonance order h_r = sqrt(S_sc / Q_c), IEEE 519-2022 Table 1
    PCC voltage THD limit check, and detuned reactor tuning & capacitor voltage rise.
    """
    if s_sc_mva <= 0.0 or q_c_mvar <= 0.0 or v_sys_kv <= 0.0 or freq_hz <= 0.0:
        raise ValueError("s_sc_mva, q_c_mvar, v_sys_kv, freq_hz must be > 0")

    hr = math.sqrt(s_sc_mva / q_c_mvar)
    hr_no_sqrt_trap = s_sc_mva / q_c_mvar
    fr_hz = hr * freq_hz

    # IEEE 519-2022 Table 1 voltage distortion limits at PCC
    if v_sys_kv <= 1.0:
        thd_limit_pct, indiv_limit_pct = 8.0, 5.0
    elif v_sys_kv <= 69.0:
        thd_limit_pct, indiv_limit_pct = 5.0, 3.0
    elif v_sys_kv <= 161.0:
        thd_limit_pct, indiv_limit_pct = 2.5, 1.5
    else:
        thd_limit_pct, indiv_limit_pct = 1.5, 1.0

    # Check proximity to dominant 6-pulse harmonics (5, 7, 11, 13)
    near_harmonics = [h for h in (5, 7, 11, 13) if abs(hr - h) <= 0.5]
    resonance_hazard = len(near_harmonics) > 0

    warnings: List[str] = []
    passed = True

    if resonance_hazard:
        warnings.append(f"PARALLEL_RESONANCE_HAZARD_NEAR_HARMONICS({near_harmonics})")

    if measured_thd_pct is not None and measured_thd_pct > thd_limit_pct:
        passed = False
        warnings.append(
            f"IEEE519_VOLTAGE_THD_EXCEEDED(measured={measured_thd_pct:.2f}%,limit={thd_limit_pct:.1f}%)"
        )

    h_tuned: Optional[float] = None
    f_tuned_hz: Optional[float] = None
    v_cap_v: Optional[float] = None
    v_cap_plus10_v: Optional[float] = None
    v_sys_v = v_sys_kv * 1e3

    if detuning_p is not None:
        if detuning_p >= 1.0 or detuning_p <= 0.0:
            raise ValueError("detuning_p must be a decimal in (0, 1), e.g., 0.07 for 7%")
        h_tuned = 1.0 / math.sqrt(detuning_p)
        f_tuned_hz = h_tuned * freq_hz
        v_cap_v = v_sys_v / (1.0 - detuning_p)
        v_cap_plus10_v = v_cap_v * 1.10

    if claimed_hr is not None:
        rel_err_hr = abs(claimed_hr - hr) / max(hr, 1e-15)
        if rel_err_hr > rel_tol:
            passed = False
            warnings.append(f"CLAIMED_HR_MISMATCH(claimed={claimed_hr:.4f},true={hr:.4f})")
            if abs(claimed_hr - hr_no_sqrt_trap) / max(hr_no_sqrt_trap, 1e-15) <= 0.02:
                warnings.append("TRAP_OMITTED_SQRT_IN_HR")

    if claimed_v_cap_v is not None and v_cap_v is not None:
        rel_err_vc = abs(claimed_v_cap_v - v_cap_v) / max(v_cap_v, 1e-15)
        if rel_err_vc > rel_tol:
            passed = False
            warnings.append(f"CLAIMED_VCAP_MISMATCH(claimed={claimed_v_cap_v:.2f},true={v_cap_v:.2f})")
            if abs(claimed_v_cap_v - v_sys_v) / v_sys_v <= 0.015:
                warnings.append("TRAP_FORGOT_CAPACITOR_VOLTAGE_BOOST_1_OVER_1_MINUS_P")

    return {
        "guard": "ieee519_harmonic_resonance_detuning_guard",
        "pass": passed,
        "h_r": round(hr, 4),
        "f_r_hz": round(fr_hz, 2),
        "resonance_hazard": resonance_hazard,
        "near_harmonics": near_harmonics,
        "ieee519_thd_limit_pct": thd_limit_pct,
        "ieee519_indiv_limit_pct": indiv_limit_pct,
        "h_tuned": round(h_tuned, 4) if h_tuned is not None else None,
        "f_tuned_hz": round(f_tuned_hz, 2) if f_tuned_hz is not None else None,
        "v_cap_v": round(v_cap_v, 2) if v_cap_v is not None else None,
        "v_cap_plus10_v": round(v_cap_plus10_v, 2) if v_cap_plus10_v is not None else None,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 5. Folio Multi-Resolution Layout & Safety-Line Headroom Guard
#    (Ruan et al., Nov 2026, arXiv:2611.16627, Eqs. 2-3)
# ---------------------------------------------------------------------------

def folio_layout_headroom_guard(
    prefix_b_tokens: int,
    layout_l_tokens: int,
    dossier_d_tokens: int,
    context_window_tokens: int = 200000,
    safety_share: float = 0.45,
    alpha: float = 0.2,
    beta: float = 0.2,
    min_headroom_tokens: int = 10000,
) -> Dict[str, Any]:
    """
    Folio Eq. (2-3) post-fold landing point S = B + L + D and multi-resolution
    split (L_out, L_head, L_tail) with thrashing prevention against the hard
    safety line (e.g. APEX-HERMES v12.1 200k * 0.45 = 90,000 tokens).
    """
    if min(prefix_b_tokens, layout_l_tokens, dossier_d_tokens) < 0:
        raise ValueError("Token sizes B, L, D must be >= 0")
    if context_window_tokens <= 0 or not (0.0 < safety_share <= 1.0):
        raise ValueError("context_window_tokens > 0 and safety_share in (0, 1] required")
    if not (0.0 <= alpha < 1.0) or not (0.0 <= beta < 1.0):
        raise ValueError("alpha and beta must be in [0, 1)")

    safety_line = int(context_window_tokens * safety_share)
    landing_s = prefix_b_tokens + layout_l_tokens + dossier_d_tokens
    margin_tokens = safety_line - landing_s
    headroom_ok = margin_tokens >= min_headroom_tokens
    thrashing_risk = landing_s >= safety_line

    l_out = int(round(alpha * layout_l_tokens))
    l_head = int(round(beta * (1.0 - alpha) * layout_l_tokens))
    l_tail = layout_l_tokens - l_out - l_head
    l_recommended_max = max(0, safety_line - prefix_b_tokens - dossier_d_tokens - min_headroom_tokens)

    warnings: List[str] = []
    if thrashing_risk:
        warnings.append(
            f"TRAP_LANDING_POINT_INVERSION_FOLD_THRASHING(S={landing_s}>=safety={safety_line})"
        )
    elif not headroom_ok:
        warnings.append(
            f"LOW_FOLD_HEADROOM(margin={margin_tokens}<min={min_headroom_tokens})"
        )

    return {
        "guard": "folio_layout_headroom_guard",
        "pass": not thrashing_risk and headroom_ok,
        "safety_line_tokens": safety_line,
        "landing_s_tokens": landing_s,
        "margin_tokens": margin_tokens,
        "thrashing_risk": thrashing_risk,
        "headroom_ok": headroom_ok,
        "l_out_tokens": l_out,
        "l_head_tokens": l_head,
        "l_tail_tokens": l_tail,
        "l_recommended_max": l_recommended_max,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 6. Folio Landing-Priced Context Fold Trigger Guard
#    (Ruan et al., Nov 2026, arXiv:2611.16627, Eqs. 4-5)
# ---------------------------------------------------------------------------

def folio_landing_priced_fold_guard(
    prefix_b_tokens: int,
    layout_l_tokens: int,
    dossier_d_tokens: int,
    rho_w: float,
    turn_trace: Sequence[Tuple[int, int]],
    lam: float = 1.0,
    context_window_tokens: int = 200000,
    safety_share: float = 0.45,
    claimed_trigger: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Simulates Folio Eq. (4-5) over turn_trace = [(h_t, ctx_t), ...]:
      S_t = B + L + D_t,  K_t = rho_w * (L + D_t),
      E_t = E_{t-1} + max(0, h_t - S_t).
    Triggers LANDING_PRICED when E_t >= lam * K_t, or SAFETY_LINE when
    ctx_t >= int(window * safety_share).
    """
    if rho_w <= 0.0 or lam <= 0.0 or not turn_trace:
        raise ValueError("rho_w > 0, lam > 0, and non-empty turn_trace required")

    safety_line = int(context_window_tokens * safety_share)
    s_t = prefix_b_tokens + layout_l_tokens + dossier_d_tokens
    k_t = rho_w * float(layout_l_tokens + dossier_d_tokens)
    threshold = lam * k_t

    e_accum = 0.0
    trigger_type = "NONE"
    trigger_step: Optional[int] = None
    e_history: List[float] = []

    for idx, (h_t, ctx_t) in enumerate(turn_trace, start=1):
        excess = max(0, h_t - s_t)
        e_accum += float(excess)
        e_history.append(e_accum)
        if e_accum >= threshold:
            trigger_type = "LANDING_PRICED"
            trigger_step = idx
            break
        if ctx_t >= safety_line:
            trigger_type = "SAFETY_LINE"
            trigger_step = idx
            break

    warnings: List[str] = []
    if s_t >= safety_line:
        warnings.append("LANDING_POINT_EXCEEDS_SAFETY_LINE_SHRINK_L_OR_D")
    if trigger_type == "SAFETY_LINE":
        warnings.append("SAFETY_LINE_FALLBACK_HIT_TRIM_DOSSIER_OR_LAYOUT")

    passed = True
    if claimed_trigger is not None and claimed_trigger.upper() != trigger_type:
        passed = False
        warnings.append(f"CLAIMED_TRIGGER_MISMATCH(claimed={claimed_trigger.upper()},true={trigger_type})")

    return {
        "guard": "folio_landing_priced_fold_guard",
        "pass": passed,
        "trigger_type": trigger_type,
        "trigger_step": trigger_step,
        "s_t_tokens": s_t,
        "k_t_cached_equiv": round(k_t, 2),
        "e_final": round(e_accum, 2),
        "e_history": [round(val, 2) for val in e_history],
        "safety_line_tokens": safety_line,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Unified Wave 156 Dispatcher
# ---------------------------------------------------------------------------

def run_wave156_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch one or more Wave 156 guards by key."""
    results: Dict[str, Any] = {}
    if "asce7_elf" in payload:
        results["asce7_elf"] = asce7_22_elf_base_shear_guard(**payload["asce7_elf"])
    if "asce7_ax" in payload:
        results["asce7_ax"] = asce7_22_torsional_ax_guard(**payload["asce7_ax"])
    if "pfc_sizing" in payload:
        results["pfc_sizing"] = three_phase_pfc_sizing_guard(**payload["pfc_sizing"])
    if "ieee519_resonance" in payload:
        results["ieee519_resonance"] = ieee519_harmonic_resonance_detuning_guard(
            **payload["ieee519_resonance"]
        )
    if "folio_layout" in payload:
        results["folio_layout"] = folio_layout_headroom_guard(**payload["folio_layout"])
    if "folio_fold" in payload:
        results["folio_fold"] = folio_landing_priced_fold_guard(**payload["folio_fold"])
    all_pass = all(v.get("pass", False) for v in results.values()) if results else True
    return {"wave": "156", "version": "v10.143", "all_pass": all_pass, "results": results}


# ---------------------------------------------------------------------------
# Self-Test Suite (12 Deterministic Unit Tests)
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    passed = 0
    total = 12

    # T1: ASCE 7-22 BM1 4-story ELF exact benchmark (Cs_max governs, k=1.35)
    bm1_stories = [(1200.0, 15.0), (1200.0, 27.0), (1200.0, 39.0), (900.0, 51.0)]
    r1 = asce7_22_elf_base_shear_guard(
        sds=0.80, sd1=0.50, s1=0.45, r_factor=8.0, ie=1.25, t_period=1.20, tl_period=8.0,
        stories=bm1_stories, claimed_v=292.9688, claimed_roof_f=106.5815,
    )
    assert r1["pass"] and abs(r1["cs_gov"] - 0.065104) < 1e-5 and abs(r1["k_exp"] - 1.35) < 1e-4
    assert abs(r1["overturning_moment_m0"] - 11328.4824) < 0.05
    passed += 1

    # T2: ASCE 7-22 BM1 traps — forgot Cs_max (+92%) & k=1.0 on roof force (-11.83%)
    r2 = asce7_22_elf_base_shear_guard(
        sds=0.80, sd1=0.50, s1=0.45, r_factor=8.0, ie=1.25, t_period=1.20, tl_period=8.0,
        stories=bm1_stories, claimed_v=562.50, claimed_roof_f=93.9711,
    )
    assert (not r2["pass"]) and ("TRAP_FORGOT_CS_MAX_UPPER_BOUND" in r2["warnings"])
    assert "TRAP_USED_K_1_0_INSTEAD_OF_INTERPOLATED_K" in r2["warnings"]
    passed += 1

    # T3: ASCE 7-22 BM2A high-seismic S_1 >= 0.6g floor governing + missing S_1 floor trap (-13.96%)
    r3_ok = asce7_22_elf_base_shear_guard(
        sds=1.10, sd1=0.80, s1=0.90, r_factor=8.0, ie=1.0, t_period=2.60, tl_period=8.0,
        stories=[(10000.0, 100.0)], claimed_v=562.50,
    )
    r3_trap = asce7_22_elf_base_shear_guard(
        sds=1.10, sd1=0.80, s1=0.90, r_factor=8.0, ie=1.0, t_period=2.60, tl_period=8.0,
        stories=[(10000.0, 100.0)], claimed_v=484.00,
    )
    assert r3_ok["pass"] and r3_ok["governing_eq"] == "Eq_12.8-7_S1_ge_0.6_floor"
    assert (not r3_trap["pass"]) and ("TRAP_FORGOT_EQ_12_8_7_S1_FLOOR" in r3_trap["warnings"])
    passed += 1

    # T4: ASCE 7-22 BM2B torsional amplification A_x exact + omitted 1.2 & omitted 3.0 cap traps
    r4_ok = asce7_22_torsional_ax_guard(2.40, 1.20, claimed_ax=1.2346)
    r4_no12 = asce7_22_torsional_ax_guard(2.40, 1.20, claimed_ax=1.7778)
    r4_cap = asce7_22_torsional_ax_guard(3.60, -0.30, claimed_ax=3.3058)
    assert r4_ok["pass"] and abs(r4_ok["ax_bounded"] - 1.2346) < 1e-3
    assert (not r4_no12["pass"]) and ("TRAP_OMITTED_1_2_FACTOR_IN_AX" in r4_no12["warnings"])
    assert (not r4_cap["pass"]) and ("TRAP_OMITTED_3_0_CAP_ON_AX" in r4_cap["warnings"])
    passed += 1

    # T5: 3-phase PFC BM1 exact benchmark (480V/60Hz, 500kW, 0.75 -> 0.95, Delta)
    r5 = three_phase_pfc_sizing_guard(
        p_kw=500.0, pf1=0.75, pf2=0.95, v_ll_v=480.0, freq_hz=60.0, connection="delta",
        claimed_qc_kvar=276.62, claimed_c_uf=1061.56,
    )
    assert r5["pass"] and abs(r5["c_y_uf"] - 3184.67) < 0.05 and abs(r5["i1_a"] - 801.88) < 0.05
    assert abs(r5["i2_a"] - 633.06) < 0.05
    passed += 1

    # T6: 3-phase PFC traps — forgot factor 3 (C_Y reported as C_Delta) & cos-for-tan (-63.8%)
    r6 = three_phase_pfc_sizing_guard(
        p_kw=500.0, pf1=0.75, pf2=0.95, v_ll_v=480.0, freq_hz=60.0, connection="delta",
        claimed_qc_kvar=100.0, claimed_c_uf=3184.67,
    )
    assert (not r6["pass"]) and ("TRAP_USED_COS_INSTEAD_OF_TAN_FOR_QC" in r6["warnings"])
    assert "TRAP_FORGOT_FACTOR_3_BETWEEN_C_Y_AND_C_DELTA" in r6["warnings"]
    passed += 1

    # T7: IEEE 519-2022 BM2 parallel resonance at h_r=5.0 + 7% detuned reactor voltage rise
    r7 = ieee519_harmonic_resonance_detuning_guard(
        s_sc_mva=7.5, q_c_mvar=0.300, v_sys_kv=0.480, freq_hz=60.0,
        detuning_p=0.07, measured_thd_pct=6.5, claimed_hr=5.0, claimed_v_cap_v=516.13,
    )
    assert r7["pass"] and r7["resonance_hazard"] and (5 in r7["near_harmonics"])
    assert r7["ieee519_thd_limit_pct"] == 8.0 and abs(r7["h_tuned"] - 3.7796) < 1e-3
    assert abs(r7["v_cap_plus10_v"] - 567.74) < 0.05
    passed += 1

    # T8: IEEE 519-2022 traps — omitted sqrt in h_r (25 vs 5) & omitted 1/(1-p) voltage boost
    r8 = ieee519_harmonic_resonance_detuning_guard(
        s_sc_mva=7.5, q_c_mvar=0.300, v_sys_kv=0.480, freq_hz=60.0,
        detuning_p=0.07, claimed_hr=25.0, claimed_v_cap_v=480.0,
    )
    assert (not r8["pass"]) and ("TRAP_OMITTED_SQRT_IN_HR" in r8["warnings"])
    assert "TRAP_FORGOT_CAPACITOR_VOLTAGE_BOOST_1_OVER_1_MINUS_P" in r8["warnings"]
    passed += 1

    # T9: Folio layout & headroom PASS (B=12k, L=30k, D=4k -> S=46k < 90k safety line)
    r9 = folio_layout_headroom_guard(
        prefix_b_tokens=12000, layout_l_tokens=30000, dossier_d_tokens=4000,
        context_window_tokens=200000, safety_share=0.45,
    )
    assert r9["pass"] and r9["landing_s_tokens"] == 46000 and r9["l_out_tokens"] == 6000
    assert r9["l_head_tokens"] == 4800 and r9["l_tail_tokens"] == 19200
    passed += 1

    # T10: Folio Trap 2 — Landing-point inversion / fold thrashing (S=95k >= 90k)
    r10 = folio_layout_headroom_guard(
        prefix_b_tokens=25000, layout_l_tokens=50000, dossier_d_tokens=20000,
        context_window_tokens=200000, safety_share=0.45,
    )
    assert (not r10["pass"]) and r10["thrashing_risk"] and r10["margin_tokens"] == -5000
    assert r10["l_recommended_max"] == 35000
    passed += 1

    # T11: Folio Eq. (4-5) PASS (LANDING_PRICED at t=3) & Trap 1 (SAFETY_LINE fallback at t=2)
    r11_ok = folio_landing_priced_fold_guard(
        prefix_b_tokens=12000, layout_l_tokens=30000, dossier_d_tokens=4000, rho_w=2.0,
        turn_trace=[(60000, 62000), (70000, 72000), (80000, 82000), (85000, 87000)],
        claimed_trigger="LANDING_PRICED",
    )
    r11_trap = folio_landing_priced_fold_guard(
        prefix_b_tokens=12000, layout_l_tokens=30000, dossier_d_tokens=20000, rho_w=12.5,
        turn_trace=[(82000, 85000), (40000, 92000)],
        claimed_trigger="SAFETY_LINE",
    )
    assert r11_ok["pass"] and r11_ok["trigger_step"] == 3 and r11_ok["e_final"] == 72000.0
    assert r11_trap["pass"] and r11_trap["trigger_step"] == 2 and r11_trap["e_final"] == 20000.0
    passed += 1

    # T12: Unified dispatcher smoke test across all 6 guards
    r12 = run_wave156_guards({
        "asce7_elf": {
            "sds": 0.80, "sd1": 0.50, "s1": 0.45, "r_factor": 8.0, "ie": 1.25,
            "t_period": 1.20, "tl_period": 8.0, "stories": bm1_stories,
        },
        "asce7_ax": {"delta_1": 2.40, "delta_2": 1.20},
        "pfc_sizing": {"p_kw": 500.0, "pf1": 0.75, "pf2": 0.95, "v_ll_v": 480.0},
        "ieee519_resonance": {"s_sc_mva": 7.5, "q_c_mvar": 0.300, "v_sys_kv": 0.480, "detuning_p": 0.07},
        "folio_layout": {"prefix_b_tokens": 12000, "layout_l_tokens": 30000, "dossier_d_tokens": 4000},
        "folio_fold": {
            "prefix_b_tokens": 12000, "layout_l_tokens": 30000, "dossier_d_tokens": 4000,
            "rho_w": 2.0, "turn_trace": [(60000, 62000), (70000, 72000), (80000, 82000)],
        },
    })
    assert r12["all_pass"] and len(r12["results"]) == 6
    passed += 1

    print(f"wave156_asce7_ieee519_folio_v10_143 selftests: {passed}/{total} PASS")


if __name__ == "__main__":
    _run_selftests()
