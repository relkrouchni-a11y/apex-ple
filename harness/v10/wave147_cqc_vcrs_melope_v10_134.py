"""
APEX-HERMES v10.134 (Wave 147) — Deterministic Engineering & Anytime-Valid Evaluation Guards
=============================================================================================
Pure-Python stdlib verification guards covering 3 orthogonal non-Kaggle axes:
  1. Seismic Dynamics: Der Kiureghian (1981) CQC vs SRSS modal combination (EC8 EN 1998-1
     §4.3.3.3.2 closely-spaced-mode gate) & ASCE 7-22 §12.8.4.3 torsional amplification A_x
     + §12.8.6 inelastic story drift delta_x / Table 12.12-1 drift limits.
  2. Vapor-Compression Refrigeration Cycle (VCRS): First/Second Law enthalpy closure,
     isentropic compressor efficiency, Carnot Kelvin ceiling, exact NIST SP 811 chiller
     conversions (TR, kW/TR, EER), and condenser subcooling COP gain.
  3. MEL-OPE (arXiv:2612.20518, Gao, Guo, Liu, Zhou, Dec 2026): Martingale Empirical
     Likelihood Off-Policy Evaluation — anytime-valid betting martingale confidence
     sequences (Eq. 12–15, Thm. 1) and width-optimal calibrated direction a* (Eq. 16, Thm. 3).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Exact NIST SP 811 Appendix B conversion constants
KW_PER_TR = 3.516853        # 1 refrigeration ton = 12,000 Btu_IT/h = 3.516853 kW
BTU_H_PER_TR = 12000.0
EER_PER_COP = 3.412141      # 1 W = 3.412141633 Btu_IT/h -> EER = 3.412141 * COP_R
KELVIN_OFFSET = 273.15

# ASCE 7-22 Table 12.12-1 allowable story drift ratio ("All other structures")
ASCE7_22_DRIFT_RATIO_TABLE: Dict[str, float] = {
    "I": 0.020,
    "II": 0.020,
    "III": 0.015,
    "IV": 0.010,
}


# ---------------------------------------------------------------------------
# Axis 1: Seismic CQC Modal Combination & ASCE 7-22 Torsion / Story Drift
# ---------------------------------------------------------------------------

def cqc_correlation_coeff(period_i: float, period_j: float, zeta_i: float, zeta_j: float) -> float:
    """Der Kiureghian (1981) modal cross-correlation coefficient rho_ij.

    Uses r = T_i / T_j = omega_j / omega_i. Symmetric in (i, j).
    """
    if period_i <= 0.0 or period_j <= 0.0:
        raise ValueError("Modal periods must be strictly positive.")
    if zeta_i <= 0.0 or zeta_j <= 0.0 or zeta_i >= 1.0 or zeta_j >= 1.0:
        raise ValueError("Damping ratios must be in (0, 1).")
    if period_i == period_j and zeta_i == zeta_j:
        return 1.0
    r = period_i / period_j
    num = 8.0 * math.sqrt(zeta_i * zeta_j) * (zeta_i + r * zeta_j) * (r ** 1.5)
    den = (
        (1.0 - r * r) ** 2
        + 4.0 * zeta_i * zeta_j * r * (1.0 + r * r)
        + 4.0 * (zeta_i * zeta_i + zeta_j * zeta_j) * (r * r)
    )
    return num / den


def seismic_cqc_modal_guard(
    periods_s: Sequence[float],
    responses: Sequence[float],
    dampings: Sequence[float],
    claimed_combined: Optional[float] = None,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """Verify CQC modal combination vs SRSS, retaining algebraic signs on modal responses.

    Flags EC8 EN 1998-1 §4.3.3.3.2 closely-spaced modes (min(T_i,T_j)/max(T_i,T_j) > 0.90)
    and catches SRSS under/over-estimation or sign-stripping traps.
    """
    n = len(periods_s)
    if n < 2 or len(responses) != n or len(dampings) != n:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Need >=2 modes with matching lengths."}

    rho_matrix: List[List[float]] = []
    closely_spaced_pairs: List[Tuple[int, int, float]] = []
    cqc_sq = 0.0
    cqc_abs_sq = 0.0
    srss_sq = 0.0

    for i in range(n):
        row: List[float] = []
        srss_sq += responses[i] * responses[i]
        for j in range(n):
            rho = cqc_correlation_coeff(periods_s[i], periods_s[j], dampings[i], dampings[j])
            row.append(rho)
            cqc_sq += rho * responses[i] * responses[j]
            cqc_abs_sq += rho * abs(responses[i]) * abs(responses[j])
            if j > i:
                ratio_le_1 = min(periods_s[i], periods_s[j]) / max(periods_s[i], periods_s[j])
                if ratio_le_1 > 0.90:
                    closely_spaced_pairs.append((i + 1, j + 1, ratio_le_1))
        rho_matrix.append(row)

    r_cqc = math.sqrt(max(0.0, cqc_sq))
    r_cqc_unsigned = math.sqrt(max(0.0, cqc_abs_sq))
    r_srss = math.sqrt(srss_sq)
    srss_err_pct = ((r_srss - r_cqc) / r_cqc * 100.0) if r_cqc > 0.0 else 0.0
    cqc_required = len(closely_spaced_pairs) > 0

    flags: List[str] = []
    status = "PASS"

    if claimed_combined is not None:
        rel_err = abs(claimed_combined - r_cqc) / r_cqc if r_cqc > 0.0 else abs(claimed_combined)
        if rel_err > rel_tol:
            status = "FAIL_CQC_MISMATCH"
            if abs(claimed_combined - r_srss) / max(r_srss, 1e-12) <= 0.01:
                flags.append("TRAP_SRSS_USED_INSTEAD_OF_CQC")
            elif abs(claimed_combined - r_cqc_unsigned) / max(r_cqc_unsigned, 1e-12) <= 0.01:
                flags.append("TRAP_MODAL_SIGNS_DROPPED")
            else:
                flags.append("CLAIMED_RESPONSE_OUT_OF_TOLERANCE")

    return {
        "status": status,
        "r_cqc": r_cqc,
        "r_srss": r_srss,
        "srss_err_pct": srss_err_pct,
        "rho_matrix": rho_matrix,
        "cqc_required_ec8": cqc_required,
        "closely_spaced_pairs": closely_spaced_pairs,
        "flags": flags,
    }


def asce7_22_torsion_drift_guard(
    delta_a: float,
    delta_b: float,
    story_height: float,
    cd: float,
    ie: float,
    delta_xe_top: float,
    delta_xe_bot: float,
    risk_category: str = "II",
    claimed_ax: Optional[float] = None,
    claimed_drift: Optional[float] = None,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """Verify ASCE 7-22 §12.8.4.3 torsional amplification A_x and §12.8.6 story drift."""
    if story_height <= 0.0 or cd <= 0.0 or ie <= 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Non-positive physical parameter."}
    rc = risk_category.strip().upper()
    if rc not in ASCE7_22_DRIFT_RATIO_TABLE:
        return {"status": "FAIL_INVALID_INPUT", "reason": f"Unknown Risk Category: {risk_category}"}

    delta_max = max(abs(delta_a), abs(delta_b))
    delta_avg = abs(0.5 * (delta_a + delta_b))
    if delta_avg <= 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Average displacement must be > 0."}

    torsion_ratio = delta_max / delta_avg
    if torsion_ratio > 1.4:
        irregularity = "EXTREME_TYPE_1B"
    elif torsion_ratio > 1.2:
        irregularity = "TYPE_1A"
    else:
        irregularity = "NONE"

    ax_raw = (delta_max / (1.2 * delta_avg)) ** 2
    ax = min(3.0, max(1.0, ax_raw))
    ax_unsquared_trap = min(3.0, max(1.0, delta_max / (1.2 * delta_avg)))

    delta_x_top = cd * delta_xe_top / ie
    delta_x_bot = cd * delta_xe_bot / ie
    story_drift = abs(delta_x_top - delta_x_bot)
    elastic_drift = abs(delta_xe_top - delta_xe_bot)
    ie_numerator_trap = abs(delta_xe_top - delta_xe_bot) * cd * ie

    allowable_drift = ASCE7_22_DRIFT_RATIO_TABLE[rc] * story_height
    drift_dcr = story_drift / allowable_drift
    drift_ok = story_drift <= allowable_drift

    flags: List[str] = []
    status = "PASS" if drift_ok else "FAIL_DRIFT_LIMIT_EXCEEDED"

    if claimed_ax is not None:
        if abs(claimed_ax - ax) / ax > rel_tol:
            status = "FAIL_AX_MISMATCH"
            if abs(claimed_ax - ax_unsquared_trap) / max(ax_unsquared_trap, 1e-12) <= 0.01:
                flags.append("TRAP_AX_FORGOT_SQUARING")
            elif ax_raw > 3.0 and abs(claimed_ax - ax_raw) / ax_raw <= 0.01:
                flags.append("TRAP_AX_UNCLAMPED_ABOVE_3")
            else:
                flags.append("CLAIMED_AX_OUT_OF_TOLERANCE")

    if claimed_drift is not None:
        if abs(claimed_drift - story_drift) / max(story_drift, 1e-12) > rel_tol:
            status = "FAIL_DRIFT_MISMATCH"
            if abs(claimed_drift - ie_numerator_trap) / max(ie_numerator_trap, 1e-12) <= 0.01:
                flags.append("TRAP_IE_IN_NUMERATOR")
            elif abs(claimed_drift - elastic_drift) / max(elastic_drift, 1e-12) <= 0.01:
                flags.append("TRAP_RAW_ELASTIC_DRIFT")
            else:
                flags.append("CLAIMED_DRIFT_OUT_OF_TOLERANCE")

    return {
        "status": status,
        "delta_max": delta_max,
        "delta_avg": delta_avg,
        "torsion_ratio": torsion_ratio,
        "torsional_irregularity": irregularity,
        "ax": ax,
        "story_drift": story_drift,
        "allowable_drift": allowable_drift,
        "drift_dcr": drift_dcr,
        "drift_ok": drift_ok,
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# Axis 2: Vapor-Compression Refrigeration Cycle (VCRS) & NIST SP 811 Chiller
# ---------------------------------------------------------------------------

def vcrs_refrigeration_cycle_guard(
    m_dot_kg_s: float,
    h1_kj_kg: float,
    h2s_kj_kg: float,
    h3_kj_kg: float,
    t_evap_c: float,
    t_cond_c: float,
    eta_s: float = 1.0,
    claimed_cop_r: Optional[float] = None,
    claimed_q_h_kw: Optional[float] = None,
    claimed_cop_carnot: Optional[float] = None,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """Verify VCRS First/Second Law balance, compressor efficiency, and Carnot Kelvin limit."""
    if m_dot_kg_s <= 0.0 or eta_s <= 0.0 or eta_s > 1.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "m_dot must be > 0 and eta_s in (0, 1]."}
    if h2s_kj_kg <= h1_kj_kg or h1_kj_kg <= h3_kj_kg:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Require h2s > h1 > h3 for VCRS."}

    t_l_k = t_evap_c + KELVIN_OFFSET
    t_h_k = t_cond_c + KELVIN_OFFSET
    if t_l_k <= 0.0 or t_h_k <= t_l_k:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Require T_H > T_L > 0 K."}

    h4 = h3_kj_kg  # Isenthalpic expansion
    h2a = h1_kj_kg + (h2s_kj_kg - h1_kj_kg) / eta_s
    q_l_kw = m_dot_kg_s * (h1_kj_kg - h4)
    w_comp_kw = m_dot_kg_s * (h2a - h1_kj_kg)
    q_h_kw = m_dot_kg_s * (h2a - h3_kj_kg)
    first_law_err_kw = abs(q_h_kw - (q_l_kw + w_comp_kw))

    cop_r = q_l_kw / w_comp_kw
    cop_hp = cop_r + 1.0
    cop_carnot = t_l_k / (t_h_k - t_l_k)
    eta_second_law = cop_r / cop_carnot

    # Common traps
    cop_ideal = (h1_kj_kg - h4) / (h2s_kj_kg - h1_kj_kg)
    h2a_div_trap = h2s_kj_kg / eta_s
    cop_div_trap = (h1_kj_kg - h4) / max(h2a_div_trap - h1_kj_kg, 1e-12)
    carnot_celsius_trap = t_evap_c / (t_cond_c - t_evap_c) if t_cond_c != t_evap_c else 0.0

    flags: List[str] = []
    status = "PASS"

    if eta_second_law > 1.0 + 1e-9:
        status = "FAIL_SECOND_LAW_VIOLATION"
        flags.append("COP_EXCEEDS_CARNOT_LIMIT")

    if claimed_cop_r is not None and abs(claimed_cop_r - cop_r) / cop_r > rel_tol:
        status = "FAIL_COP_MISMATCH"
        if eta_s < 1.0 and abs(claimed_cop_r - cop_ideal) / cop_ideal <= 0.01:
            flags.append("TRAP_FORGOT_ISENTROPIC_EFFICIENCY")
        elif eta_s < 1.0 and abs(claimed_cop_r - cop_div_trap) / max(cop_div_trap, 1e-12) <= 0.01:
            flags.append("TRAP_DIVIDED_TOTAL_H2S_BY_ETAS")
        else:
            flags.append("CLAIMED_COP_OUT_OF_TOLERANCE")

    if claimed_q_h_kw is not None and abs(claimed_q_h_kw - q_h_kw) / q_h_kw > rel_tol:
        status = "FAIL_FIRST_LAW_QH_MISMATCH"
        if abs(claimed_q_h_kw - q_l_kw) / q_l_kw <= 0.01:
            flags.append("TRAP_OMITTED_COMPRESSOR_WORK_IN_QH")
        else:
            flags.append("CLAIMED_QH_OUT_OF_TOLERANCE")

    if claimed_cop_carnot is not None and abs(claimed_cop_carnot - cop_carnot) / cop_carnot > rel_tol:
        status = "FAIL_CARNOT_MISMATCH"
        if abs(claimed_cop_carnot - carnot_celsius_trap) <= 0.02:
            flags.append("TRAP_CARNOT_CELSIUS_INSTEAD_OF_KELVIN")
        else:
            flags.append("CLAIMED_CARNOT_OUT_OF_TOLERANCE")

    return {
        "status": status,
        "h2a_kj_kg": h2a,
        "q_l_kw": q_l_kw,
        "q_l_tr": q_l_kw / KW_PER_TR,
        "w_comp_kw": w_comp_kw,
        "q_h_kw": q_h_kw,
        "first_law_err_kw": first_law_err_kw,
        "cop_r": cop_r,
        "cop_hp": cop_hp,
        "cop_carnot": cop_carnot,
        "eta_second_law": eta_second_law,
        "flags": flags,
    }


def chiller_conversion_subcool_guard(
    cop_r: float,
    claimed_kw_per_tr: Optional[float] = None,
    claimed_eer: Optional[float] = None,
    h1_kj_kg: Optional[float] = None,
    h2a_kj_kg: Optional[float] = None,
    h3_sat_kj_kg: Optional[float] = None,
    h3_sub_kj_kg: Optional[float] = None,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """Verify exact NIST SP 811 chiller conversions (kW/TR, EER) and subcooling COP gain."""
    if cop_r <= 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "COP_R must be > 0."}

    kw_per_tr = KW_PER_TR / cop_r
    eer = EER_PER_COP * cop_r
    kw_per_tr_3412_trap = EER_PER_COP / cop_r

    flags: List[str] = []
    status = "PASS"

    if claimed_kw_per_tr is not None and abs(claimed_kw_per_tr - kw_per_tr) / kw_per_tr > rel_tol:
        status = "FAIL_KW_PER_TR_MISMATCH"
        if abs(claimed_kw_per_tr - kw_per_tr_3412_trap) / kw_per_tr_3412_trap <= 0.005:
            flags.append("TRAP_USED_3412_INSTEAD_OF_3516853")
        else:
            flags.append("CLAIMED_KW_PER_TR_OUT_OF_TOLERANCE")

    if claimed_eer is not None and abs(claimed_eer - eer) / eer > rel_tol:
        status = "FAIL_EER_MISMATCH"
        flags.append("CLAIMED_EER_OUT_OF_TOLERANCE")

    subcool_info: Dict[str, float] = {}
    if (
        h1_kj_kg is not None
        and h2a_kj_kg is not None
        and h3_sat_kj_kg is not None
        and h3_sub_kj_kg is not None
    ):
        w_spec = h2a_kj_kg - h1_kj_kg
        if w_spec > 0.0 and h3_sub_kj_kg < h3_sat_kj_kg:
            cop_base = (h1_kj_kg - h3_sat_kj_kg) / w_spec
            cop_sub = (h1_kj_kg - h3_sub_kj_kg) / w_spec
            subcool_info = {
                "delta_h_sub_kj_kg": h3_sat_kj_kg - h3_sub_kj_kg,
                "cop_base": cop_base,
                "cop_sub": cop_sub,
                "cop_gain_pct": (cop_sub - cop_base) / cop_base * 100.0,
            }

    return {
        "status": status,
        "cop_r": cop_r,
        "kw_per_tr": kw_per_tr,
        "eer": eer,
        "subcooling": subcool_info,
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# Axis 3: MEL-OPE (arXiv:2612.20518, Gao et al., Dec 2026)
# ---------------------------------------------------------------------------

def mel_ope_promotion_guard(
    scores: Sequence[float],
    theta_min: float,
    alpha: float = 0.05,
    eta: float = 0.9,
    k_g: float = 1.0,
    betas: Optional[Sequence[float]] = None,
    grid_points: int = 101,
) -> Dict[str, Any]:
    """Anytime-valid MEL-OPE betting martingale confidence sequence (arXiv:2612.20518, Thm. 1).

    Checks whether the mixture e-process E_n(theta_min) >= 1/alpha while enforcing that all
    betting fractions lie strictly inside B = [-eta/K_L, eta/K_L].
    """
    n = len(scores)
    if n == 0 or not (0.0 < alpha < 1.0) or not (0.0 < eta < 1.0) or k_g <= 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Invalid MEL-OPE parameters."}

    max_beta = eta / k_g
    if betas is None:
        # Symmetric 11-point betting grid inside [-max_beta, max_beta]
        step = max_beta / 5.0
        beta_grid = [-max_beta + k * step for k in range(11)]
    else:
        beta_grid = list(betas)
        if any(abs(b) > max_beta + 1e-12 for b in beta_grid):
            return {
                "status": "FAIL_BET_OUTSIDE_DOMAIN",
                "max_beta": max_beta,
                "betas": beta_grid,
                "flags": ["TRAP_BET_EXCEEDS_ETA_OVER_KL"],
            }

    threshold = 1.0 / alpha

    def e_value_at(theta: float) -> float:
        total = 0.0
        for b in beta_grid:
            prod = 1.0
            for s in scores:
                l_i = s - theta
                factor = 1.0 + b * l_i
                if factor <= 0.0:
                    prod = 0.0
                    break
                prod *= factor
            total += prod
        return total / len(beta_grid)

    e_at_theta_min = e_value_at(theta_min)

    # Compute anytime-valid confidence sequence C_n = {theta in [0, 1] : E_n(theta) < 1/alpha}
    in_cs: List[float] = []
    for k in range(grid_points):
        th = k / (grid_points - 1)
        if e_value_at(th) < threshold:
            in_cs.append(th)

    cs_lower = min(in_cs) if in_cs else 1.0
    cs_upper = max(in_cs) if in_cs else 0.0
    promote = e_at_theta_min >= threshold and cs_lower > theta_min

    return {
        "status": "PASS_PROMOTE" if promote else "HOLD_INSUFFICIENT_EVIDENCE",
        "n": n,
        "theta_min": theta_min,
        "threshold": threshold,
        "e_at_theta_min": e_at_theta_min,
        "cs_lower": cs_lower,
        "cs_upper": cs_upper,
        "promote": promote,
        "flags": [] if promote else ["ANYTIME_VALID_HOLD"],
    }


def _solve_linear_system(a: List[List[float]], b: List[float]) -> Optional[List[float]]:
    """Gaussian elimination with partial pivoting (pure Python stdlib)."""
    m = len(b)
    aug = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(m):
        pivot_row = max(range(col, m), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot_row][col]) < 1e-12:
            return None
        aug[col], aug[pivot_row] = aug[pivot_row], aug[col]
        piv = aug[col][col]
        for j in range(col, m + 1):
            aug[col][j] /= piv
        for r in range(m):
            if r != col:
                factor = aug[r][col]
                for j in range(col, m + 1):
                    aug[r][j] -= factor * aug[col][j]
    return [aug[i][m] for i in range(m)]


def mel_ope_optimal_direction_guard(
    omega_hat: Sequence[Sequence[float]],
    n: int,
    w_target: float,
) -> Dict[str, Any]:
    """MEL-OPE width-optimal direction a* = Omega^{-1} e_1 / sqrt(e_1^T Omega^{-1} e_1) (Eq. 16, Thm. 3).

    Verifies variance reduction V_cal = 1 / (e_1^T Omega^{-1} e_1) vs uncalibrated V_dr = Omega[0][0],
    computes asymptotic CS width 2 * sqrt(V_cal * log(n) / n), and traps singular Omega or premature stop.
    """
    m = len(omega_hat)
    if m < 1 or n < 2 or w_target <= 0.0 or any(len(row) != m for row in omega_hat):
        return {"status": "FAIL_INVALID_INPUT", "reason": "Invalid matrix or sample size."}

    e1 = [1.0] + [0.0] * (m - 1)
    omega_list = [[float(x) for x in row] for row in omega_hat]
    v_dr = omega_list[0][0]
    if v_dr <= 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Omega[0][0] must be > 0."}

    sol = _solve_linear_system(omega_list, e1)
    if sol is None or sol[0] <= 1e-12:
        width_dr = 2.0 * math.sqrt(v_dr * math.log(n) / n)
        return {
            "status": "FAIL_SINGULAR_OMEGA_FALLBACK_E1",
            "a_star": e1,
            "unit_dir": e1,
            "v_cal": v_dr,
            "v_dr": v_dr,
            "width_cal": width_dr,
            "width_dr": width_dr,
            "flags": ["TRAP_COLLINEAR_SINGULAR_OMEGA"],
        }

    denom_sqrt = math.sqrt(sol[0])
    a_star = [x / denom_sqrt for x in sol]
    norm_a = math.sqrt(sum(x * x for x in a_star))
    unit_dir = [x / norm_a for x in a_star]
    v_cal = 1.0 / sol[0]
    variance_reduction_pct = (1.0 - v_cal / v_dr) * 100.0
    width_cal = 2.0 * math.sqrt(v_cal * math.log(n) / n)
    width_dr = 2.0 * math.sqrt(v_dr * math.log(n) / n)

    if width_cal <= w_target:
        status = "PASS_WIDTH_TARGET_MET"
        flags: List[str] = []
    else:
        status = "HOLD_WIDTH_ABOVE_TARGET"
        flags = ["TRAP_PREMATURE_STOP_WIDTH_EXCEEDED"]

    return {
        "status": status,
        "a_star": a_star,
        "unit_dir": unit_dir,
        "v_cal": v_cal,
        "v_dr": v_dr,
        "variance_reduction_pct": variance_reduction_pct,
        "width_cal": width_cal,
        "width_dr": width_dr,
        "w_target": w_target,
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# Unified Wave 147 Dispatcher
# ---------------------------------------------------------------------------

def run_wave147_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch any subset of Wave 147 guards from a structured dict payload."""
    results: Dict[str, Any] = {}
    if "cqc" in payload:
        results["cqc"] = seismic_cqc_modal_guard(**payload["cqc"])
    if "torsion_drift" in payload:
        results["torsion_drift"] = asce7_22_torsion_drift_guard(**payload["torsion_drift"])
    if "vcrs" in payload:
        results["vcrs"] = vcrs_refrigeration_cycle_guard(**payload["vcrs"])
    if "chiller" in payload:
        results["chiller"] = chiller_conversion_subcool_guard(**payload["chiller"])
    if "mel_ope_promotion" in payload:
        results["mel_ope_promotion"] = mel_ope_promotion_guard(**payload["mel_ope_promotion"])
    if "mel_ope_direction" in payload:
        results["mel_ope_direction"] = mel_ope_optimal_direction_guard(**payload["mel_ope_direction"])
    return results


# ---------------------------------------------------------------------------
# 12 Deterministic Unit Selftests
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    passed = 0
    total = 12

    # Test 1: CQC same-sign closely spaced modes (r=0.95, zeta=0.05) + SRSS underestimate trap
    t1 = seismic_cqc_modal_guard([0.95, 1.00], [100.0, 100.0], [0.05, 0.05], claimed_combined=189.283194)
    assert t1["status"] == "PASS" and t1["cqc_required_ec8"]
    assert abs(t1["rho_matrix"][0][1] - 0.7914063784) < 1e-6
    assert abs(t1["r_cqc"] - 189.283194) < 1e-4
    assert abs(t1["srss_err_pct"] - (-25.2858)) < 1e-2
    t1_trap = seismic_cqc_modal_guard([0.95, 1.00], [100.0, 100.0], [0.05, 0.05], claimed_combined=141.421356)
    assert t1_trap["status"] == "FAIL_CQC_MISMATCH" and "TRAP_SRSS_USED_INSTEAD_OF_CQC" in t1_trap["flags"]
    passed += 1

    # Test 2: CQC opposite-sign modes (R2=-100) + sign-stripping & SRSS overestimate traps
    t2 = seismic_cqc_modal_guard([0.95, 1.00], [100.0, -100.0], [0.05, 0.05], claimed_combined=64.590034)
    assert t2["status"] == "PASS"
    assert abs(t2["r_cqc"] - 64.590034) < 1e-4
    assert abs(t2["srss_err_pct"] - 118.9523) < 1e-2
    t2_trap = seismic_cqc_modal_guard([0.95, 1.00], [100.0, -100.0], [0.05, 0.05], claimed_combined=189.283194)
    assert t2_trap["status"] == "FAIL_CQC_MISMATCH" and "TRAP_MODAL_SIGNS_DROPPED" in t2_trap["flags"]
    passed += 1

    # Test 3: CQC unequal damping (zeta_1=0.02, zeta_2=0.05, r=0.92)
    t3 = seismic_cqc_modal_guard([0.92, 1.00], [120.0, 90.0], [0.02, 0.05], claimed_combined=174.400439)
    assert t3["status"] == "PASS"
    assert abs(t3["rho_matrix"][0][1] - 0.3664589338) < 1e-6
    assert abs(t3["r_cqc"] - 174.400439) < 1e-4
    passed += 1

    # Test 4: ASCE 7-22 torsion A_x & RC III story drift PASS + traps (unsquared A_x, I_e in numerator, raw elastic)
    t4 = asce7_22_torsion_drift_guard(
        delta_a=1.68, delta_b=1.02, story_height=144.0, cd=5.5, ie=1.25,
        delta_xe_top=0.65, delta_xe_bot=0.30, risk_category="III",
        claimed_ax=1.075446, claimed_drift=1.5400,
    )
    assert t4["status"] == "PASS" and t4["torsional_irregularity"] == "TYPE_1A"
    assert abs(t4["ax"] - 1.075446) < 1e-5
    assert abs(t4["story_drift"] - 1.5400) < 1e-5
    assert abs(t4["drift_dcr"] - 0.7130) < 1e-3
    t4_ax_trap = asce7_22_torsion_drift_guard(
        delta_a=1.68, delta_b=1.02, story_height=144.0, cd=5.5, ie=1.25,
        delta_xe_top=0.65, delta_xe_bot=0.30, risk_category="III", claimed_ax=1.037037,
    )
    assert t4_ax_trap["status"] == "FAIL_AX_MISMATCH" and "TRAP_AX_FORGOT_SQUARING" in t4_ax_trap["flags"]
    t4_ie_trap = asce7_22_torsion_drift_guard(
        delta_a=1.68, delta_b=1.02, story_height=144.0, cd=5.5, ie=1.25,
        delta_xe_top=0.65, delta_xe_bot=0.30, risk_category="III", claimed_drift=2.40625,
    )
    assert t4_ie_trap["status"] == "FAIL_DRIFT_MISMATCH" and "TRAP_IE_IN_NUMERATOR" in t4_ie_trap["flags"]
    passed += 1

    # Test 5: ASCE 7-22 A_x upper clamp at 3.0 + raw elastic drift trap
    t5 = asce7_22_torsion_drift_guard(
        delta_a=2.50, delta_b=-0.20, story_height=144.0, cd=5.5, ie=1.25,
        delta_xe_top=0.65, delta_xe_bot=0.30, risk_category="III", claimed_drift=0.35,
    )
    assert abs(t5["ax"] - 3.0) < 1e-9 and t5["torsional_irregularity"] == "EXTREME_TYPE_1B"
    assert t5["status"] == "FAIL_DRIFT_MISMATCH" and "TRAP_RAW_ELASTIC_DRIFT" in t5["flags"]
    passed += 1

    # Test 6: VCRS R-134a ideal cycle (eta_s=1.0)
    t6 = vcrs_refrigeration_cycle_guard(
        m_dot_kg_s=0.05, h1_kj_kg=239.16, h2s_kj_kg=275.39, h3_kj_kg=95.47,
        t_evap_c=-18.77, t_cond_c=31.31, eta_s=1.0,
        claimed_cop_r=3.9661, claimed_q_h_kw=8.9960, claimed_cop_carnot=5.0795,
    )
    assert t6["status"] == "PASS"
    assert abs(t6["q_l_kw"] - 7.1845) < 1e-4 and abs(t6["q_l_tr"] - 2.0429) < 1e-3
    assert abs(t6["eta_second_law"] - 0.7808) < 1e-3 and t6["first_law_err_kw"] < 1e-12
    passed += 1

    # Test 7: VCRS R-134a actual cycle (eta_s=0.80) + Carnot Celsius, eta_s, h2s/eta_s & Q_H traps
    t7 = vcrs_refrigeration_cycle_guard(
        m_dot_kg_s=0.05, h1_kj_kg=239.16, h2s_kj_kg=275.39, h3_kj_kg=95.47,
        t_evap_c=-18.77, t_cond_c=31.31, eta_s=0.80,
        claimed_cop_r=3.1728, claimed_q_h_kw=9.4489,
    )
    assert t7["status"] == "PASS" and abs(t7["h2a_kj_kg"] - 284.4475) < 1e-4
    t7_c_trap = vcrs_refrigeration_cycle_guard(
        m_dot_kg_s=0.05, h1_kj_kg=239.16, h2s_kj_kg=275.39, h3_kj_kg=95.47,
        t_evap_c=-18.77, t_cond_c=31.31, eta_s=0.80, claimed_cop_carnot=-0.3748,
    )
    assert "TRAP_CARNOT_CELSIUS_INSTEAD_OF_KELVIN" in t7_c_trap["flags"]
    t7_div_trap = vcrs_refrigeration_cycle_guard(
        m_dot_kg_s=0.05, h1_kj_kg=239.16, h2s_kj_kg=275.39, h3_kj_kg=95.47,
        t_evap_c=-18.77, t_cond_c=31.31, eta_s=0.80, claimed_cop_r=1.3675,
    )
    assert "TRAP_DIVIDED_TOTAL_H2S_BY_ETAS" in t7_div_trap["flags"]
    t7_qh_trap = vcrs_refrigeration_cycle_guard(
        m_dot_kg_s=0.05, h1_kj_kg=239.16, h2s_kj_kg=275.39, h3_kj_kg=95.47,
        t_evap_c=-18.77, t_cond_c=31.31, eta_s=0.80, claimed_q_h_kw=7.1845,
    )
    assert "TRAP_OMITTED_COMPRESSOR_WORK_IN_QH" in t7_qh_trap["flags"]
    passed += 1

    # Test 8: NIST SP 811 chiller conversions (kW/TR, EER), 3.412 trap, and subcooling COP gain
    t8 = chiller_conversion_subcool_guard(
        cop_r=3.172840, claimed_kw_per_tr=1.1084, claimed_eer=10.8262,
        h1_kj_kg=239.16, h2a_kj_kg=275.39, h3_sat_kj_kg=95.47, h3_sub_kj_kg=87.83,
    )
    assert t8["status"] == "PASS"
    assert abs(t8["kw_per_tr"] - 1.10842) < 1e-4 and abs(t8["eer"] - 10.8262) < 1e-3
    assert abs(t8["subcooling"]["cop_gain_pct"] - 5.317) < 0.02
    t8_trap = chiller_conversion_subcool_guard(cop_r=3.172840, claimed_kw_per_tr=1.0754)
    assert t8_trap["status"] == "FAIL_KW_PER_TR_MISMATCH" and "TRAP_USED_3412_INSTEAD_OF_3516853" in t8_trap["flags"]
    passed += 1

    # Test 9: MEL-OPE promotion PASS (n=45, scores=[0.75±0.05], theta_min=0.4)
    scores_45 = [0.75 + (0.05 if i % 2 == 0 else -0.05) for i in range(45)]
    t9 = mel_ope_promotion_guard(scores_45, theta_min=0.4, alpha=0.05, eta=0.9, k_g=1.0)
    assert t9["status"] == "PASS_PROMOTE" and t9["promote"]
    assert t9["e_at_theta_min"] >= 20.0 and t9["cs_lower"] > 0.4
    passed += 1

    # Test 10: MEL-OPE premature stopping HOLD (n=8) + out-of-domain bet trap
    scores_8 = scores_45[:8]
    t10_hold = mel_ope_promotion_guard(scores_8, theta_min=0.4, alpha=0.05, eta=0.9, k_g=1.0)
    assert t10_hold["status"] == "HOLD_INSUFFICIENT_EVIDENCE" and not t10_hold["promote"]
    assert t10_hold["e_at_theta_min"] < 20.0
    t10_bet = mel_ope_promotion_guard(scores_45, theta_min=0.4, alpha=0.05, eta=0.9, k_g=1.0, betas=[1.2])
    assert t10_bet["status"] == "FAIL_BET_OUTSIDE_DOMAIN"
    passed += 1

    # Test 11: MEL-OPE optimal direction a* PASS (64% variance cut) + premature stop HOLD (n=50)
    omega = [[0.25, 0.20], [0.20, 0.25]]
    t11 = mel_ope_optimal_direction_guard(omega, n=200, w_target=0.12)
    assert t11["status"] == "PASS_WIDTH_TARGET_MET"
    assert abs(t11["v_cal"] - 0.09) < 1e-9 and abs(t11["variance_reduction_pct"] - 64.0) < 1e-6
    assert abs(t11["a_star"][0] - 10.0 / 3.0) < 1e-5 and abs(t11["a_star"][1] - (-8.0 / 3.0)) < 1e-5
    assert abs(t11["width_cal"] - 0.097657) < 1e-4 and t11["width_dr"] > 0.12
    t11_hold = mel_ope_optimal_direction_guard(omega, n=50, w_target=0.12)
    assert t11_hold["status"] == "HOLD_WIDTH_ABOVE_TARGET" and abs(t11_hold["width_cal"] - 0.167829) < 1e-4
    passed += 1

    # Test 12: MEL-OPE singular collinear Omega fallback + unified dispatcher smoke test
    t12_sing = mel_ope_optimal_direction_guard([[0.25, 0.25], [0.25, 0.25]], n=200, w_target=0.12)
    assert t12_sing["status"] == "FAIL_SINGULAR_OMEGA_FALLBACK_E1"
    disp = run_wave147_guards({
        "cqc": {"periods_s": [0.95, 1.00], "responses": [100.0, 100.0], "dampings": [0.05, 0.05]},
        "chiller": {"cop_r": 3.172840},
        "mel_ope_direction": {"omega_hat": omega, "n": 200, "w_target": 0.12},
    })
    assert len(disp) == 3 and disp["cqc"]["status"] == "PASS" and disp["mel_ope_direction"]["status"] == "PASS_WIDTH_TARGET_MET"
    passed += 1

    print(f"wave147_cqc_vcrs_melope_v10_134 selftests: {passed}/{total} PASS")


if __name__ == "__main__":
    _run_selftests()
