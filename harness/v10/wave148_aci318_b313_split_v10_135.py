"""
APEX-HERMES v10.135 (Wave 148) — Deterministic Engineering & Test-Time Allocation Guards
========================================================================================
Pure-Python stdlib verification guards covering 3 orthogonal non-Kaggle axes:
  1. Structural RC (ACI 318-19 Chapter 25): Rebar tension development length l_d (§25.4.2.4),
     Class A/B lap splices (§25.5.2), and standard 90°/180° hook development l_dh (§25.4.3.1).
  2. Process Piping (ASME B31.3): Straight-pipe internal pressure wall thickness (§304.1.2,
     Table 304.1.1 Y-coefficient, 12.5% mill under-tolerance) & welded branch connection area
     replacement reinforcement (§304.3.3, A_2 + A_3 + A_4 >= A_1).
  3. SPLIT (arXiv:2610.23255, Srinivasan Iyengar, Oct 16, 2026): Allocating Test-Time Compute
     under Imperfect Verifiers — Prop. 1 multi-generator success & mixing criterion, Prop. 2(c)
     correlated Beta-Binomial re-verification guard, and Prop. 3(b) discrete-bin argmax inversion.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# Axis 1: ACI 318-19 Chapter 25 Rebar Development, Lap Splices & Hooks
# ---------------------------------------------------------------------------

def aci318_19_rebar_dev_splice_guard(
    bar_size: int,
    d_b_in: float,
    f_y_psi: float,
    f_c_psi: float,
    clear_cover_in: float,
    cc_spacing_in: float,
    top_bar: bool = False,
    epoxy_coated: bool = False,
    k_tr_in: float = 0.0,
    lam: float = 1.0,
    splice_class: str = "B",
    claimed_ld_in: Optional[float] = None,
    claimed_splice_in: Optional[float] = None,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """Verify ACI 318-19 §25.4.2.4 tension development length l_d and §25.5.2 lap splice."""
    if d_b_in <= 0.0 or f_y_psi <= 0.0 or f_c_psi <= 0.0 or lam <= 0.0 or clear_cover_in < 0.0 or cc_spacing_in <= d_b_in:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Non-positive or geometrically invalid RC parameter."}

    # §25.4.1.4 concrete strength cap: sqrt(f'c) <= 100 psi
    sqrt_fc_raw = math.sqrt(f_c_psi)
    sqrt_fc = min(100.0, sqrt_fc_raw)

    # Table 25.4.2.5 modification factors
    psi_t = 1.3 if top_bar else 1.0
    clear_spacing_in = cc_spacing_in - d_b_in
    if epoxy_coated:
        psi_e = 1.5 if (clear_cover_in < 3.0 * d_b_in or clear_spacing_in < 6.0 * d_b_in) else 1.2
    else:
        psi_e = 1.0
    psi_te_raw = psi_t * psi_e
    psi_te = min(1.7, psi_te_raw)

    psi_s = 0.8 if bar_size <= 6 else 1.0

    # Grade factor psi_g (new in ACI 318-19)
    if f_y_psi <= 60000.0:
        psi_g = 1.0
    elif f_y_psi <= 80000.0:
        psi_g = 1.15
    else:
        psi_g = 1.3

    c_b = min(clear_cover_in + 0.5 * d_b_in, 0.5 * cc_spacing_in)
    confinement_raw = (c_b + k_tr_in) / d_b_in
    confinement = min(2.5, confinement_raw)

    ld_raw = (3.0 / 40.0) * (f_y_psi / (lam * sqrt_fc)) * (psi_te * psi_s * psi_g / confinement) * d_b_in
    ld_in = max(12.0, ld_raw)

    sc = splice_class.strip().upper()
    splice_prohibited = bar_size > 11
    if splice_prohibited:
        splice_len_in = float("nan")
    else:
        mult = 1.0 if sc == "A" else 1.3
        splice_len_in = max(12.0, mult * ld_raw)

    # Quantified LLM traps
    ld_no_te_cap = (3.0 / 40.0) * (f_y_psi / (lam * sqrt_fc)) * (psi_te_raw * psi_s * psi_g / confinement) * d_b_in
    ld_no_conf_cap = (3.0 / 40.0) * (f_y_psi / (lam * sqrt_fc)) * (psi_te * psi_s * psi_g / confinement_raw) * d_b_in
    ld_wrong_psis = (3.0 / 40.0) * (f_y_psi / (lam * sqrt_fc)) * (psi_te * 0.8 * psi_g / confinement) * d_b_in
    ld_no_psig = (3.0 / 40.0) * (f_y_psi / (lam * sqrt_fc)) * (psi_te * psi_s * 1.0 / confinement) * d_b_in

    flags: List[str] = []
    status = "PASS"

    if splice_prohibited and claimed_splice_in is not None:
        status = "FAIL_SPLICE_PROHIBITED_GT_NO11"
        flags.append("TRAP_LAP_SPLICE_EXCEEDS_NO11")

    if claimed_ld_in is not None and abs(claimed_ld_in - ld_in) / ld_in > rel_tol:
        status = "FAIL_LD_MISMATCH"
        trap_candidates: List[Tuple[float, str]] = []
        if psi_te_raw > 1.7:
            trap_candidates.append((abs(claimed_ld_in - ld_no_te_cap) / ld_no_te_cap, "TRAP_FORGOT_PSI_T_PSI_E_1_7_CAP"))
        if confinement_raw > 2.5:
            trap_candidates.append((abs(claimed_ld_in - ld_no_conf_cap) / ld_no_conf_cap, "TRAP_FORGOT_CONFINEMENT_2_5_CAP"))
        if bar_size >= 7:
            trap_candidates.append((abs(claimed_ld_in - ld_wrong_psis) / ld_wrong_psis, "TRAP_APPLIED_PSI_S_0_8_TO_LARGE_BAR"))
        if psi_g > 1.0:
            trap_candidates.append((abs(claimed_ld_in - ld_no_psig) / ld_no_psig, "TRAP_OMITTED_ACI318_19_PSI_G"))
        trap_candidates.sort(key=lambda x: x[0])
        if trap_candidates and trap_candidates[0][0] <= 0.01:
            flags.append(trap_candidates[0][1])
        else:
            flags.append("CLAIMED_LD_OUT_OF_TOLERANCE")

    if not splice_prohibited and claimed_splice_in is not None:
        if abs(claimed_splice_in - splice_len_in) / splice_len_in > rel_tol:
            status = "FAIL_SPLICE_MISMATCH"
            if sc == "B" and abs(claimed_splice_in - ld_in) / ld_in <= 0.01:
                flags.append("TRAP_OMITTED_CLASS_B_1_3_FACTOR")
            else:
                flags.append("CLAIMED_SPLICE_OUT_OF_TOLERANCE")

    return {
        "status": status,
        "ld_raw_in": ld_raw,
        "ld_in": ld_in,
        "splice_class": sc,
        "splice_len_in": splice_len_in,
        "splice_prohibited": splice_prohibited,
        "psi_te": psi_te,
        "psi_s": psi_s,
        "psi_g": psi_g,
        "confinement_ratio": confinement,
        "flags": flags,
    }


def aci318_19_standard_hook_guard(
    d_b_in: float,
    f_y_psi: float,
    f_c_psi: float,
    epoxy_coated: bool = False,
    confined_ties_or_6db: bool = False,
    inside_column_core_or_6db: bool = False,
    lam: float = 1.0,
    claimed_ldh_in: Optional[float] = None,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """Verify ACI 318-19 §25.4.3.1 standard hook development length l_dh (d_b^1.5 / 55)."""
    if d_b_in <= 0.0 or f_y_psi <= 0.0 or f_c_psi <= 0.0 or lam <= 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Non-positive hook parameter."}

    sqrt_fc = min(100.0, math.sqrt(f_c_psi))
    psi_e = 1.2 if epoxy_coated else 1.0
    psi_r = 1.0 if confined_ties_or_6db else 1.6
    psi_o = 1.0 if inside_column_core_or_6db else 1.25
    psi_c = (f_c_psi / 15000.0 + 0.6) if f_c_psi < 6000.0 else 1.0

    ldh_calc = (f_y_psi * psi_e * psi_r * psi_o * psi_c) / (55.0 * lam * sqrt_fc) * (d_b_in ** 1.5)
    ldh_min = max(8.0 * d_b_in, 6.0)
    ldh_in = max(ldh_calc, ldh_min)

    # Legacy ACI 318-14 trap: 0.02 * psi_e * f_y * d_b / (lam * sqrt(f'c))
    ldh_legacy_318_14 = max(0.02 * psi_e * f_y_psi * d_b_in / (lam * sqrt_fc), ldh_min)

    flags: List[str] = []
    status = "PASS"
    if claimed_ldh_in is not None and abs(claimed_ldh_in - ldh_in) / ldh_in > rel_tol:
        status = "FAIL_LDH_MISMATCH"
        if abs(claimed_ldh_in - ldh_legacy_318_14) / ldh_legacy_318_14 <= 0.015:
            flags.append("TRAP_LEGACY_ACI318_14_HOOK_FORMULA")
        else:
            flags.append("CLAIMED_LDH_OUT_OF_TOLERANCE")

    return {
        "status": status,
        "ldh_in": ldh_in,
        "ldh_min_in": ldh_min,
        "psi_e": psi_e,
        "psi_r": psi_r,
        "psi_o": psi_o,
        "psi_c": psi_c,
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# Axis 2: ASME B31.3 §304.1.2 Pipe Wall & §304.3.3 Branch Area Replacement
# ---------------------------------------------------------------------------

def asme_b313_y_coeff(material: str, temp_f: float) -> float:
    """ASME B31.3 Table 304.1.1 Y-coefficient for t < D/6."""
    m = material.strip().lower()
    if "cast" in m:
        return 0.0
    if "ferritic" in m or "carbon" in m or "a106" in m or "a53" in m:
        if temp_f <= 900.0:
            return 0.4
        if temp_f <= 950.0:
            return 0.5
        return 0.7
    if "austenitic" in m or "stainless" in m or "304" in m or "316" in m:
        if temp_f <= 1050.0:
            return 0.4
        if temp_f <= 1100.0:
            return 0.5
        return 0.7
    return 0.4


def asme_b313_pipe_wall_guard(
    p_psi: float,
    od_in: float,
    s_psi: float,
    e_factor: float = 1.0,
    w_factor: float = 1.0,
    y_coeff: float = 0.4,
    corrosion_in: float = 0.0,
    mill_tol_frac: float = 0.125,
    claimed_t_nom_req_in: Optional[float] = None,
    claimed_t_press_in: Optional[float] = None,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """Verify ASME B31.3 §304.1.2 Eq. 3a pressure thickness, t_m = t + c, and nominal ordering wall."""
    if p_psi <= 0.0 or od_in <= 0.0 or s_psi <= 0.0 or e_factor <= 0.0 or w_factor <= 0.0 or not (0.0 <= mill_tol_frac < 0.5):
        return {"status": "FAIL_INVALID_INPUT", "reason": "Invalid ASME B31.3 pipe parameter."}

    t_press = (p_psi * od_in) / (2.0 * (s_psi * e_factor * w_factor + p_psi * y_coeff))
    t_barlow_trap = (p_psi * od_in) / (2.0 * s_psi * e_factor * w_factor)
    t_m = t_press + corrosion_in
    t_nom_req = t_m / (1.0 - mill_tol_frac)

    thin_wall_valid = (t_press < od_in / 6.0) and (p_psi / (s_psi * e_factor) <= 0.385)
    flags: List[str] = []
    status = "PASS" if thin_wall_valid else "WARN_THICK_WALL_REGIME"

    if claimed_t_press_in is not None and abs(claimed_t_press_in - t_press) / t_press > rel_tol:
        status = "FAIL_T_PRESS_MISMATCH"
        if y_coeff > 0.0 and abs(claimed_t_press_in - t_barlow_trap) / t_barlow_trap <= 0.005:
            flags.append("TRAP_OMITTED_Y_COEFFICIENT_BARLOW")
        else:
            flags.append("CLAIMED_T_PRESS_OUT_OF_TOLERANCE")

    if claimed_t_nom_req_in is not None and abs(claimed_t_nom_req_in - t_nom_req) / t_nom_req > rel_tol:
        status = "FAIL_T_NOM_MISMATCH"
        if mill_tol_frac > 0.0 and abs(claimed_t_nom_req_in - t_m) / t_m <= 0.01:
            flags.append("TRAP_OMITTED_12_5_MILL_TOLERANCE")
        else:
            flags.append("CLAIMED_T_NOM_OUT_OF_TOLERANCE")

    return {
        "status": status,
        "t_press_in": t_press,
        "t_m_in": t_m,
        "t_nom_req_in": t_nom_req,
        "thin_wall_valid": thin_wall_valid,
        "flags": flags,
    }


def asme_b313_branch_reinforcement_guard(
    p_psi: float,
    d_h_in: float,
    t_h_nom_in: float,
    d_b_in: float,
    t_b_nom_in: float,
    s_psi: float,
    beta_deg: float = 90.0,
    e_factor: float = 1.0,
    w_factor: float = 1.0,
    y_coeff: float = 0.4,
    corrosion_in: float = 0.0,
    mill_tol_frac: float = 0.125,
    pad_t_r_in: float = 0.0,
    pad_od_in: float = 0.0,
    weld_area_in2: float = 0.0,
    claimed_pass: Optional[bool] = None,
    claimed_a1_in2: Optional[float] = None,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """Verify ASME B31.3 §304.3.3 welded branch connection area replacement."""
    if not (45.0 <= beta_deg <= 90.0) or d_b_in > d_h_in or p_psi <= 0.0 or s_psi <= 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Branch geometry outside §304.3.3 scope."}

    sin_b = math.sin(math.radians(beta_deg))
    t_h_min = t_h_nom_in * (1.0 - mill_tol_frac)
    t_b_min = t_b_nom_in * (1.0 - mill_tol_frac)
    t_h_press = (p_psi * d_h_in) / (2.0 * (s_psi * e_factor * w_factor + p_psi * y_coeff))
    t_b_press = (p_psi * d_b_in) / (2.0 * (s_psi * e_factor * w_factor + p_psi * y_coeff))

    th_corr = t_h_min - corrosion_in
    tb_corr = t_b_min - corrosion_in
    pipe_ok = (th_corr >= t_h_press) and (tb_corr >= t_b_press)

    d1 = (d_b_in - 2.0 * tb_corr) / sin_b
    d2 = min(d_h_in, max(d1, tb_corr + th_corr + 0.5 * d1))
    l4 = min(2.5 * th_corr, 2.5 * tb_corr + pad_t_r_in)

    a1 = t_h_press * d1 * (2.0 - sin_b)
    a2 = (2.0 * d2 - d1) * (th_corr - t_h_press)
    a3 = (2.0 * l4 * (tb_corr - t_b_press)) / sin_b
    if pad_t_r_in > 0.0 and pad_od_in > d_b_in / sin_b:
        a4_pad = (min(2.0 * d2, pad_od_in) - d_b_in / sin_b) * pad_t_r_in
    else:
        a4_pad = 0.0
    a4 = a4_pad + weld_area_in2

    a_avail = a2 + a3 + a4
    margin = a_avail - a1
    is_pass = pipe_ok and (a_avail >= a1)

    # Traps
    a1_no_lateral_factor = t_h_press * d1
    # Uncorroded trap (forgetting c in d1, L4, A2, A3)
    d1_uncorr = (d_b_in - 2.0 * t_b_min) / sin_b
    d2_uncorr = min(d_h_in, max(d1_uncorr, t_b_min + t_h_min + 0.5 * d1_uncorr))
    l4_uncorr = min(2.5 * t_h_min, 2.5 * t_b_min + pad_t_r_in)
    a1_uncorr = t_h_press * d1_uncorr * (2.0 - sin_b)
    a2_uncorr = (2.0 * d2_uncorr - d1_uncorr) * (t_h_min - t_h_press)
    a3_uncorr = (2.0 * l4_uncorr * (t_b_min - t_b_press)) / sin_b
    uncorr_false_pass = (a2_uncorr + a3_uncorr + a4) >= a1_uncorr

    flags: List[str] = []
    status = "PASS" if is_pass else ("FAIL_STRAIGHT_PIPE_WALL" if not pipe_ok else "FAIL_PAD_REQUIRED")

    if claimed_a1_in2 is not None and abs(claimed_a1_in2 - a1) / a1 > rel_tol:
        status = "FAIL_A1_MISMATCH"
        if beta_deg < 89.9 and abs(claimed_a1_in2 - a1_no_lateral_factor) / a1_no_lateral_factor <= 0.01:
            flags.append("TRAP_FORGOT_2_MINUS_SIN_BETA")
        else:
            flags.append("CLAIMED_A1_OUT_OF_TOLERANCE")

    if claimed_pass is not None and claimed_pass != is_pass:
        status = "FAIL_VERDICT_MISMATCH"
        if claimed_pass and not is_pass and uncorr_false_pass:
            flags.append("TRAP_UNCORRODED_WALL_FALSE_PASS")
        else:
            flags.append("CLAIMED_VERDICT_WRONG")

    return {
        "status": status,
        "is_pass": is_pass,
        "pipe_ok": pipe_ok,
        "t_h_press_in": t_h_press,
        "t_b_press_in": t_b_press,
        "d1_in": d1,
        "d2_in": d2,
        "l4_in": l4,
        "a1_in2": a1,
        "a2_in2": a2,
        "a3_in2": a3,
        "a4_in2": a4,
        "a_avail_in2": a_avail,
        "margin_in2": margin,
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# Axis 3: SPLIT (arXiv:2610.23255, Srinivasan Iyengar, Oct 16, 2026)
# ---------------------------------------------------------------------------

def _split_multi_gen_success(
    p_list: Sequence[float],
    n_list: Sequence[int],
    tau: float,
    fpr: float,
    steps: int = 200,
) -> float:
    """Exact Proposition 1 Eq. (1) multi-generator success integral via composite Simpson's rule."""
    if steps % 2 != 0:
        steps += 1
    a_list = [tau * p for p in p_list]
    s_list = [tau * p + fpr * (1.0 - p) for p in p_list]

    def integrand(u: float) -> float:
        total = 0.0
        for m in range(len(p_list)):
            nm = n_list[m]
            if nm <= 0 or a_list[m] == 0.0:
                continue
            term = nm * a_list[m] * ((1.0 - s_list[m] * u) ** (nm - 1))
            for l_idx in range(len(p_list)):
                if l_idx != m and n_list[l_idx] > 0:
                    term *= (1.0 - s_list[l_idx] * u) ** n_list[l_idx]
            total += term
        return total

    h = 1.0 / steps
    acc = integrand(0.0) + integrand(1.0)
    for i in range(1, steps):
        acc += (4.0 if i % 2 == 1 else 2.0) * integrand(i * h)
    return acc * h / 3.0


def split_allocation_mixing_guard(
    task_p_pairs: Sequence[Tuple[float, float]],
    n_total: int,
    tau: float,
    fpr: float,
    saturation_eps: float = 0.005,
) -> Dict[str, Any]:
    """SPLIT Prop. 1 multi-generator success, precision ceiling saturation & blind-spot mixing guard."""
    if not task_p_pairs or n_total < 2 or not (0.0 < tau <= 1.0) or not (0.0 <= fpr < 1.0):
        return {"status": "FAIL_INVALID_INPUT", "reason": "Invalid SPLIT allocation parameters."}

    n_a = n_total // 2
    n_b = n_total - n_a
    s_single_a = 0.0
    s_mix = 0.0
    ceiling_a_avg = 0.0
    mix_lhs = 0.0
    mix_rhs = 0.0
    tpr_thinned_avg = 0.0

    for p_a, p_b in task_p_pairs:
        a_a = tau * p_a
        s_a = a_a + fpr * (1.0 - p_a)
        s_n_a = (a_a / s_a) * (1.0 - (1.0 - s_a) ** n_total) if s_a > 0.0 else 0.0
        s_single_a += s_n_a
        ceiling_a_avg += (a_a / s_a) if s_a > 0.0 else 0.0
        tpr_thinned_avg += 1.0 - (1.0 - tau * p_a) ** n_total

        s_mix += _split_multi_gen_success([p_a, p_b], [n_a, n_b], tau, fpr)

        w_a = (1.0 - p_a) ** n_total
        mix_lhs += w_a * math.log(max(1.0 - p_b, 1e-15))
        mix_rhs += w_a * math.log(max(1.0 - p_a, 1e-15))

    m_tasks = len(task_p_pairs)
    s_single_a /= m_tasks
    s_mix /= m_tasks
    ceiling_a_avg /= m_tasks
    tpr_thinned_avg /= m_tasks
    mix_lhs /= m_tasks
    mix_rhs /= m_tasks

    mixing_helps = mix_lhs < mix_rhs
    gap_to_ceiling = max(0.0, ceiling_a_avg - s_single_a)
    saturated = gap_to_ceiling <= saturation_eps
    tpr_gap = tpr_thinned_avg - s_single_a
    bound_ok = (-1e-9 <= tpr_gap <= n_total * fpr + 1e-9)

    flags: List[str] = []
    if saturated and not mixing_helps:
        status = "HOLD_CEILING_SATURATED_CAP_N"
        flags.append("TRAP_COMPUTE_WASTED_AT_PRECISION_CEILING")
    elif mixing_helps and s_mix > s_single_a + 1e-6:
        status = "PASS_MIX_DOMINATES"
    else:
        status = "PASS_SINGLE_OK"

    return {
        "status": status,
        "s_single_a": s_single_a,
        "s_mix": s_mix,
        "mix_gain": s_mix - s_single_a,
        "ceiling_a": ceiling_a_avg,
        "gap_to_ceiling": gap_to_ceiling,
        "saturated": saturated,
        "mixing_helps": mixing_helps,
        "mix_lhs": mix_lhs,
        "mix_rhs": mix_rhs,
        "tpr_thinned_bound_ok": bound_ok,
        "flags": flags,
    }


def _beta_binomial_majority(k: int, mean: float, kappa: float) -> float:
    """Exact E_{q ~ Beta(mean*kappa, (1-mean)*kappa)}[B_k(q)] via log-gamma."""
    alpha = mean * kappa
    beta = (1.0 - mean) * kappa
    log_beta_ab = math.lgamma(alpha) + math.lgamma(beta) - math.lgamma(alpha + beta)
    total = 0.0
    for j in range((k + 1) // 2, k + 1):
        log_comb = math.lgamma(k + 1) - math.lgamma(j + 1) - math.lgamma(k - j + 1)
        log_beta_num = math.lgamma(alpha + j) + math.lgamma(beta + k - j) - math.lgamma(alpha + beta + k)
        total += math.exp(log_comb + log_beta_num - log_beta_ab)
    return total


def split_reverify_argmax_guard(
    p: float,
    tau: float,
    fpr: float,
    kappa_c: float,
    kappa_w: float,
    k_reverify: int = 3,
    bin_rc: Optional[Sequence[float]] = None,
    bin_rw: Optional[Sequence[float]] = None,
    n_argmax: int = 8,
) -> Dict[str, Any]:
    """SPLIT Prop. 2(c) correlated re-verification guard + Prop. 3(b) argmax top-bin inversion guard."""
    if k_reverify < 1 or k_reverify % 2 == 0 or not (0.0 < p < 1.0) or kappa_c <= 0.0 or kappa_w <= 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Require odd k_reverify >= 1 and positive parameters."}

    t1 = _beta_binomial_majority(1, tau, kappa_c)
    f1 = _beta_binomial_majority(1, fpr, kappa_w)
    tk = _beta_binomial_majority(k_reverify, tau, kappa_c)
    fk = _beta_binomial_majority(k_reverify, fpr, kappa_w)

    ratio_1 = f1 / t1
    ratio_k = fk / tk
    ceil_1 = (p * t1) / (p * t1 + (1.0 - p) * f1)
    ceil_k = (p * tk) / (p * tk + (1.0 - p) * fk)
    reverify_helps = ratio_k < ratio_1

    flags: List[str] = []
    status = "PASS"
    if k_reverify > 1 and not reverify_helps:
        status = "FAIL_BLOCK_CORRELATED_REVERIFY"
        flags.append("TRAP_CORRELATED_MAJORITY_LOWERS_CEILING")

    argmax_info: Dict[str, Any] = {}
    if bin_rc is not None and bin_rw is not None and len(bin_rc) == len(bin_rw) and len(bin_rc) >= 2:
        r_tot = [rc + rw for rc, rw in zip(bin_rc, bin_rw)]

        def p_at_n(n_val: int) -> float:
            cum = 0.0
            acc = 0.0
            for rc, rt in zip(bin_rc, r_tot):
                prev = cum
                cum += rt
                if rt > 0.0:
                    acc += (cum ** n_val - prev ** n_val) * (rc / rt)
            return acc

        p_n = p_at_n(n_argmax)
        # Find peak N on [1..max(n_argmax, 32)]
        best_n = 1
        best_p = p_at_n(1)
        for cand_n in range(2, max(n_argmax, 32) + 1):
            val = p_at_n(cand_n)
            if val > best_p:
                best_p = val
                best_n = cand_n
        top_bin_prec = bin_rc[-1] / r_tot[-1] if r_tot[-1] > 0.0 else 0.0
        inverted = (n_argmax > best_n) and (p_n < best_p - 0.01)
        if inverted:
            status = "FAIL_ARGMAX_TOP_BIN_INVERSION"
            flags.append("TRAP_SCALING_N_DEGRADES_ACCURACY")
        argmax_info = {
            "p_n": p_n,
            "best_n": best_n,
            "best_p": best_p,
            "top_bin_prec": top_bin_prec,
            "inverted": inverted,
        }

    return {
        "status": status,
        "t1": t1,
        "f1": f1,
        "tk": tk,
        "fk": fk,
        "ratio_1": ratio_1,
        "ratio_k": ratio_k,
        "ceil_1": ceil_1,
        "ceil_k": ceil_k,
        "reverify_helps": reverify_helps,
        "argmax": argmax_info,
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# Unified Wave 148 Dispatcher
# ---------------------------------------------------------------------------

def run_wave148_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch any subset of Wave 148 guards from a structured dict payload."""
    results: Dict[str, Any] = {}
    if "aci_dev_splice" in payload:
        results["aci_dev_splice"] = aci318_19_rebar_dev_splice_guard(**payload["aci_dev_splice"])
    if "aci_hook" in payload:
        results["aci_hook"] = aci318_19_standard_hook_guard(**payload["aci_hook"])
    if "b313_wall" in payload:
        results["b313_wall"] = asme_b313_pipe_wall_guard(**payload["b313_wall"])
    if "b313_branch" in payload:
        results["b313_branch"] = asme_b313_branch_reinforcement_guard(**payload["b313_branch"])
    if "split_mix" in payload:
        results["split_mix"] = split_allocation_mixing_guard(**payload["split_mix"])
    if "split_reverify" in payload:
        results["split_reverify"] = split_reverify_argmax_guard(**payload["split_reverify"])
    return results


# ---------------------------------------------------------------------------
# 12 Deterministic Unit Selftests
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    passed = 0
    total = 12

    # Test 1: ACI 318-19 Benchmark 1 (#8 Gr 60 top epoxy-coated bar) + psi_t*psi_e cap & Class B traps
    t1 = aci318_19_rebar_dev_splice_guard(
        bar_size=8, d_b_in=1.0, f_y_psi=60000.0, f_c_psi=4000.0,
        clear_cover_in=1.5, cc_spacing_in=6.0, top_bar=True, epoxy_coated=True,
        splice_class="B", claimed_ld_in=60.4786, claimed_splice_in=78.6221,
    )
    assert t1["status"] == "PASS" and abs(t1["ld_in"] - 60.4786) < 1e-3 and abs(t1["splice_len_in"] - 78.6221) < 1e-3
    t1_cap = aci318_19_rebar_dev_splice_guard(
        bar_size=8, d_b_in=1.0, f_y_psi=60000.0, f_c_psi=4000.0,
        clear_cover_in=1.5, cc_spacing_in=6.0, top_bar=True, epoxy_coated=True, claimed_ld_in=69.3725,
    )
    assert "TRAP_FORGOT_PSI_T_PSI_E_1_7_CAP" in t1_cap["flags"]
    t1_clsb = aci318_19_rebar_dev_splice_guard(
        bar_size=8, d_b_in=1.0, f_y_psi=60000.0, f_c_psi=4000.0,
        clear_cover_in=1.5, cc_spacing_in=6.0, top_bar=True, epoxy_coated=True,
        splice_class="B", claimed_splice_in=60.4786,
    )
    assert "TRAP_OMITTED_CLASS_B_1_3_FACTOR" in t1_clsb["flags"]
    passed += 1

    # Test 2: ACI 318-19 Benchmark 2 (#5 Gr 80 bar, confinement cap 2.5 & psi_g=1.15) + traps
    t2 = aci318_19_rebar_dev_splice_guard(
        bar_size=5, d_b_in=0.625, f_y_psi=80000.0, f_c_psi=4000.0,
        clear_cover_in=1.5, cc_spacing_in=6.0, splice_class="B",
        claimed_ld_in=21.8197, claimed_splice_in=28.3656,
    )
    assert t2["status"] == "PASS" and abs(t2["ld_in"] - 21.8197) < 1e-3 and t2["confinement_ratio"] == 2.5
    t2_conf = aci318_19_rebar_dev_splice_guard(
        bar_size=5, d_b_in=0.625, f_y_psi=80000.0, f_c_psi=4000.0,
        clear_cover_in=1.5, cc_spacing_in=6.0, claimed_ld_in=18.8101,
    )
    assert "TRAP_FORGOT_CONFINEMENT_2_5_CAP" in t2_conf["flags"]
    t2_psig = aci318_19_rebar_dev_splice_guard(
        bar_size=5, d_b_in=0.625, f_y_psi=80000.0, f_c_psi=4000.0,
        clear_cover_in=1.5, cc_spacing_in=6.0, claimed_ld_in=18.9737,
    )
    assert "TRAP_OMITTED_ACI318_19_PSI_G" in t2_psig["flags"]
    passed += 1

    # Test 3: ACI 318-19 Benchmark 3A/3B (#8 standard 90-deg hook) + legacy 318-14 trap
    t3a = aci318_19_standard_hook_guard(
        d_b_in=1.0, f_y_psi=60000.0, f_c_psi=4000.0, claimed_ldh_in=29.8979,
    )
    assert t3a["status"] == "PASS" and abs(t3a["ldh_in"] - 29.8979) < 1e-3
    t3b = aci318_19_standard_hook_guard(
        d_b_in=1.0, f_y_psi=60000.0, f_c_psi=4000.0,
        confined_ties_or_6db=True, inside_column_core_or_6db=True, claimed_ldh_in=14.9489,
    )
    assert t3b["status"] == "PASS" and abs(t3b["ldh_in"] - 14.9489) < 1e-3
    t3_trap = aci318_19_standard_hook_guard(
        d_b_in=1.0, f_y_psi=60000.0, f_c_psi=4000.0, claimed_ldh_in=18.9737,
    )
    assert "TRAP_LEGACY_ACI318_14_HOOK_FORMULA" in t3_trap["flags"]
    passed += 1

    # Test 4: ACI 318-19 #14 bar lap splice prohibition (§25.5.1.1) + psi_s=0.8 trap on #8
    t4_14 = aci318_19_rebar_dev_splice_guard(
        bar_size=14, d_b_in=1.693, f_y_psi=60000.0, f_c_psi=4000.0,
        clear_cover_in=2.0, cc_spacing_in=6.0, claimed_splice_in=80.0,
    )
    assert t4_14["status"] == "FAIL_SPLICE_PROHIBITED_GT_NO11"
    t4_psis = aci318_19_rebar_dev_splice_guard(
        bar_size=8, d_b_in=1.0, f_y_psi=60000.0, f_c_psi=4000.0,
        clear_cover_in=1.5, cc_spacing_in=6.0, top_bar=True, epoxy_coated=True, claimed_ld_in=48.3828,
    )
    assert "TRAP_APPLIED_PSI_S_0_8_TO_LARGE_BAR" in t4_psis["flags"]
    passed += 1

    # Test 5: ASME B31.3 §304.1.2 straight pipe wall (10" Sch 40 at 650 psig) + 12.5% & Barlow traps
    t5 = asme_b313_pipe_wall_guard(
        p_psi=650.0, od_in=10.750, s_psi=20000.0, y_coeff=asme_b313_y_coeff("A106 Gr. B", 400.0),
        corrosion_in=0.0625, mill_tol_frac=0.125, claimed_t_press_in=0.17245, claimed_t_nom_req_in=0.26851,
    )
    assert t5["status"] == "PASS" and abs(t5["t_press_in"] - 0.17245) < 1e-4 and abs(t5["t_nom_req_in"] - 0.26851) < 1e-4
    t5_mill = asme_b313_pipe_wall_guard(
        p_psi=650.0, od_in=10.750, s_psi=20000.0, corrosion_in=0.0625, claimed_t_nom_req_in=0.23495,
    )
    assert "TRAP_OMITTED_12_5_MILL_TOLERANCE" in t5_mill["flags"]
    t5_barlow = asme_b313_pipe_wall_guard(
        p_psi=2000.0, od_in=10.750, s_psi=20000.0, claimed_t_press_in=0.53750,
    )
    assert "TRAP_OMITTED_Y_COEFFICIENT_BARLOW" in t5_barlow["flags"]
    passed += 1

    # Test 6: ASME B31.3 §304.3.3 Benchmark 1 (10"x4" Sch 40 at 300 psig — self-reinforced PASS)
    t6 = asme_b313_branch_reinforcement_guard(
        p_psi=300.0, d_h_in=10.750, t_h_nom_in=0.365, d_b_in=4.500, t_b_nom_in=0.237,
        s_psi=20000.0, corrosion_in=0.0625, claimed_pass=True,
    )
    assert t6["status"] == "PASS" and abs(t6["a1_in2"] - 0.33743) < 1e-4 and abs(t6["margin_in2"] - 0.48730) < 1e-4
    passed += 1

    # Test 7: ASME B31.3 §304.3.3 Benchmark 2a/2b (650 psig FAIL unreinforced -> PASS with pad) + uncorroded trap
    t7a = asme_b313_branch_reinforcement_guard(
        p_psi=650.0, d_h_in=10.750, t_h_nom_in=0.365, d_b_in=4.500, t_b_nom_in=0.237,
        s_psi=20000.0, corrosion_in=0.0625,
    )
    assert t7a["status"] == "FAIL_PAD_REQUIRED" and abs(t7a["margin_in2"] - (-0.31792)) < 1e-4
    t7_trap = asme_b313_branch_reinforcement_guard(
        p_psi=650.0, d_h_in=10.750, t_h_nom_in=0.365, d_b_in=4.500, t_b_nom_in=0.237,
        s_psi=20000.0, corrosion_in=0.0625, claimed_pass=True,
    )
    assert t7_trap["status"] == "FAIL_VERDICT_MISMATCH" and "TRAP_UNCORRODED_WALL_FALSE_PASS" in t7_trap["flags"]
    t7b = asme_b313_branch_reinforcement_guard(
        p_psi=650.0, d_h_in=10.750, t_h_nom_in=0.365, d_b_in=4.500, t_b_nom_in=0.237,
        s_psi=20000.0, corrosion_in=0.0625, pad_t_r_in=0.250, pad_od_in=7.500, claimed_pass=True,
    )
    assert t7b["status"] == "PASS" and abs(t7b["a4_in2"] - 0.75000) < 1e-4 and abs(t7b["margin_in2"] - 0.46843) < 1e-4
    passed += 1

    # Test 8: ASME B31.3 45-deg lateral branch (2 - sin(beta)) trap (-22.7% error)
    t8 = asme_b313_branch_reinforcement_guard(
        p_psi=300.0, d_h_in=10.750, t_h_nom_in=0.365, d_b_in=4.500, t_b_nom_in=0.237,
        s_psi=20000.0, beta_deg=45.0, corrosion_in=0.0625, claimed_a1_in2=0.47719,
    )
    assert t8["status"] == "FAIL_A1_MISMATCH" and "TRAP_FORGOT_2_MINUS_SIN_BETA" in t8["flags"]
    assert abs(t8["a1_in2"] - 0.61696) < 1e-4
    passed += 1

    # Test 9: SPLIT Prop. 1 homogeneous check (Eq. 1 matches closed form) + anti-correlated blind-spot mixing
    t9_hom = split_allocation_mixing_guard([(0.30, 0.30)], n_total=8, tau=0.90, fpr=0.05)
    assert abs(t9_hom["s_single_a"] - 0.837058) < 1e-5 and abs(t9_hom["s_mix"] - 0.837058) < 1e-5
    assert t9_hom["tpr_thinned_bound_ok"]
    t9_het = split_allocation_mixing_guard([(0.80, 0.10), (0.10, 0.80)], n_total=8, tau=0.90, fpr=0.05)
    assert t9_het["status"] == "PASS_MIX_DOMINATES" and t9_het["mixing_helps"]
    assert abs(t9_het["s_single_a"] - 0.721996) < 1e-4 and abs(t9_het["s_mix"] - 0.940268) < 1e-4
    passed += 1

    # Test 10: SPLIT Prop. 1 precision ceiling saturation cap (N=64)
    t10 = split_allocation_mixing_guard([(0.30, 0.30)], n_total=64, tau=0.90, fpr=0.05)
    assert t10["status"] == "HOLD_CEILING_SATURATED_CAP_N" and t10["saturated"]
    assert abs(t10["ceiling_a"] - 0.885246) < 1e-5
    passed += 1

    # Test 11: SPLIT Prop. 2(c) correlated Beta-Binomial majority vote lowers precision ceiling (BLOCK k>1)
    t11 = split_reverify_argmax_guard(
        p=0.30, tau=0.70, fpr=0.60, kappa_c=1.0, kappa_w=10.0, k_reverify=15,
    )
    assert t11["status"] == "FAIL_BLOCK_CORRELATED_REVERIFY" and not t11["reverify_helps"]
    assert abs(t11["ceil_1"] - 0.333333) < 1e-4 and abs(t11["ceil_k"] - 0.307247) < 1e-4
    passed += 1

    # Test 12: SPLIT Prop. 3(b) argmax top-bin inversion (N=64 degrades vs peak N=8) + dispatcher smoke test
    t12 = split_reverify_argmax_guard(
        p=0.30, tau=0.90, fpr=0.05, kappa_c=50.0, kappa_w=50.0, k_reverify=1,
        bin_rc=[0.10, 0.15, 0.04], bin_rw=[0.60, 0.05, 0.06], n_argmax=64,
    )
    assert t12["status"] == "FAIL_ARGMAX_TOP_BIN_INVERSION" and 6 <= t12["argmax"]["best_n"] <= 9
    assert t12["argmax"]["best_p"] >= 0.5156 and abs(t12["argmax"]["p_n"] - 0.400413) < 1e-4
    disp = run_wave148_guards({
        "aci_hook": {"d_b_in": 1.0, "f_y_psi": 60000.0, "f_c_psi": 4000.0},
        "b313_wall": {"p_psi": 300.0, "od_in": 10.75, "s_psi": 20000.0, "corrosion_in": 0.0625},
        "split_mix": {"task_p_pairs": [(0.8, 0.1), (0.1, 0.8)], "n_total": 8, "tau": 0.9, "fpr": 0.05},
    })
    assert len(disp) == 3 and disp["aci_hook"]["status"] == "PASS" and disp["split_mix"]["status"] == "PASS_MIX_DOMINATES"
    passed += 1

    print(f"wave148_aci318_b313_split_v10_135 selftests: {passed}/{total} PASS")


if __name__ == "__main__":
    _run_selftests()
