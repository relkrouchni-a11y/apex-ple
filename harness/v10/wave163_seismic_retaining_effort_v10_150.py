"""
APEX-HERMES v10.150 (Wave 163) — Deterministic Guards for:
  1. Seismic Building Dynamics (ASCE 7-22 Section 12.8 ELF: T_a, C_s, V, C_vx, M_ot, A_x)
  2. Geotechnical Retaining Wall Stability (Rankine Earth Pressure, Groundwater Uplift,
     Overturning, Sliding, Middle-Third Eccentricity & Tension Lift-Off Bearing)
  3. Stop-and-Ship Effort Reallocation & Shared-Budget Routing for Self-Verifying Agents
     (Bicakcioglu, Dalkilic & Kurban, Dec 6 2026, arXiv:2612.10099v1)

Pure Python 3 stdlib only. Zero external dependencies.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

# ASCE 7-22 Table 12.8-2 approximate period parameters: (C_t_US_ft, C_t_SI_m, x)
ASCE7_PERIOD_TABLE: Dict[str, Tuple[float, float, float]] = {
    "steel_mrf": (0.028, 0.0724, 0.80),
    "concrete_mrf": (0.016, 0.0466, 0.90),
    "steel_ebf": (0.030, 0.0731, 0.75),
    "steel_brbf": (0.030, 0.0731, 0.75),
    "other": (0.020, 0.0488, 0.75),
}


# =============================================================================
# AXIS 1: ASCE 7-22 SEISMIC EQUIVALENT LATERAL FORCE (ELF) GUARDS
# =============================================================================

def verify_asce7_elf_base_shear(
    structure_type: str,
    story_heights: Sequence[float],
    story_weights: Sequence[float],
    s_ds: float,
    s_d1: float,
    s_1: float,
    t_l: float,
    r_factor: float,
    i_e: float,
    units: str = "us",
    t_override: Optional[float] = None,
    claimed_t_a: Optional[float] = None,
    claimed_c_s: Optional[float] = None,
    claimed_base_shear: Optional[float] = None,
    claimed_k: Optional[float] = None,
    claimed_roof_force: Optional[float] = None,
    claimed_m_ot: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Guard 1: ASCE 7-22 Section 12.8 ELF base shear V = C_s * W, vertical distribution
    F_x = C_vx * V, story shears V_x, and base overturning moment M_ot.
    Catches:
      - Omitting C_s_max cap on medium/long-period buildings (T > T_s)
      - Inverting R/I_e as R*I_e in denominator (-36% error for I_e=1.25)
      - Hardcoding k = 1.0 when T > 0.5 s
      - Ignoring S_1 >= 0.6 lower bound Eq. 12.8-7
    """
    if structure_type not in ASCE7_PERIOD_TABLE:
        return {"ok": False, "flags": ["UNKNOWN_STRUCTURE_TYPE"]}
    if not story_heights or len(story_heights) != len(story_weights):
        return {"ok": False, "flags": ["INVALID_STORY_ARRAYS"]}
    if min(s_ds, s_d1, t_l, r_factor, i_e) <= 0.0 or s_1 < 0.0:
        return {"ok": False, "flags": ["INVALID_SEISMIC_PARAMS"]}
    if units not in ("us", "si"):
        return {"ok": False, "flags": ["INVALID_UNITS"]}

    c_t_us, c_t_si, x_exp = ASCE7_PERIOD_TABLE[structure_type]
    c_t = c_t_us if units == "us" else c_t_si
    h_n = max(story_heights)
    w_total = sum(story_weights)
    if h_n <= 0.0 or w_total <= 0.0:
        return {"ok": False, "flags": ["NONPOSITIVE_HEIGHT_OR_WEIGHT"]}

    t_a = c_t * (h_n ** x_exp)
    t_used = t_override if (t_override is not None and t_override > 0.0) else t_a

    r_over_ie = r_factor / i_e
    c_s_base = s_ds / r_over_ie
    if t_used <= t_l:
        c_s_max = s_d1 / (t_used * r_over_ie)
    else:
        c_s_max = (s_d1 * t_l) / ((t_used ** 2) * r_over_ie)

    c_s_min1 = max(0.044 * s_ds * i_e, 0.01)
    c_s_min2 = (0.5 * s_1 / r_over_ie) if s_1 >= 0.6 else 0.0
    c_s_min = max(c_s_min1, c_s_min2)
    c_s = max(min(c_s_base, c_s_max), c_s_min)

    v_base = c_s * w_total

    if t_used <= 0.5:
        k_exp = 1.0
    elif t_used >= 2.5:
        k_exp = 2.0
    else:
        k_exp = 1.0 + 0.5 * (t_used - 0.5)

    wh_k = [w * (h ** k_exp) for w, h in zip(story_weights, story_heights)]
    sum_wh_k = sum(wh_k)
    c_vx = [val / sum_wh_k for val in wh_k]
    f_x = [c * v_base for c in c_vx]
    m_ot = sum(f * h for f, h in zip(f_x, story_heights))
    roof_idx = max(range(len(story_heights)), key=lambda i: story_heights[i])
    roof_force = f_x[roof_idx]

    flags: List[str] = []
    if claimed_t_a is not None and abs(claimed_t_a - t_a) / t_a > rel_tol:
        flags.append("APPROX_PERIOD_TA_MISMATCH")

    if claimed_c_s is not None and abs(claimed_c_s - c_s) / c_s > rel_tol:
        c_s_inv_rie = s_ds / (r_factor * i_e)
        if abs(claimed_c_s - c_s_inv_rie) / max(c_s_inv_rie, 1e-12) <= rel_tol:
            flags.append("INVERTED_R_OVER_IE_AS_R_TIMES_IE")
        elif c_s_max < c_s_base and abs(claimed_c_s - c_s_base) / c_s_base <= rel_tol:
            flags.append("OMITTED_CS_MAX_PERIOD_CAP")
        else:
            flags.append("CS_COEFFICIENT_MISMATCH")

    if claimed_base_shear is not None and abs(claimed_base_shear - v_base) / v_base > rel_tol:
        flags.append("BASE_SHEAR_V_MISMATCH")

    if claimed_k is not None and abs(claimed_k - k_exp) > max(0.01, rel_tol * k_exp):
        if t_used > 0.5 and abs(claimed_k - 1.0) <= 1e-3:
            flags.append("HARDCODED_K_EQ_1_FOR_T_GT_05")
        else:
            flags.append("VERTICAL_EXPONENT_K_MISMATCH")

    if claimed_roof_force is not None and abs(claimed_roof_force - roof_force) / roof_force > rel_tol:
        # Check if k=1 was erroneously used for roof force
        wh_1 = [w * h for w, h in zip(story_weights, story_heights)]
        roof_f_k1 = v_base * (wh_1[roof_idx] / sum(wh_1))
        if t_used > 0.5 and abs(claimed_roof_force - roof_f_k1) / roof_f_k1 <= rel_tol:
            flags.append("ROOF_FORCE_USED_K_EQ_1")
        else:
            flags.append("ROOF_FORCE_MISMATCH")

    if claimed_m_ot is not None and abs(claimed_m_ot - m_ot) / m_ot > rel_tol:
        flags.append("OVERTURNING_MOMENT_MOT_MISMATCH")

    return {
        "ok": len(flags) == 0,
        "flags": flags,
        "t_a": t_a,
        "t_used": t_used,
        "c_s_base": c_s_base,
        "c_s_max": c_s_max,
        "c_s_min": c_s_min,
        "c_s": c_s,
        "base_shear_v": v_base,
        "k_exp": k_exp,
        "c_vx": c_vx,
        "f_x": f_x,
        "roof_force": roof_force,
        "m_ot": m_ot,
    }


def verify_asce7_torsional_amplification(
    delta_max: float,
    delta_avg: float,
    claimed_a_x: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Guard 2: ASCE 7-22 Section 12.8.4.3 accidental torsional amplification factor
    A_x = (delta_max / (1.2 * delta_avg))^2, clamped to [1.0, 3.0].
    Catches:
      - Forgetting to square the ratio (-16.67% on Case A)
      - Omitting upper cap 3.0 (+19.57% on Case C) or lower floor 1.0
    """
    if delta_max <= 0.0 or delta_avg <= 0.0 or delta_max < delta_avg:
        return {"ok": False, "flags": ["INVALID_STORY_DRIFTS"]}

    ratio = delta_max / (1.2 * delta_avg)
    a_x_raw = ratio ** 2
    a_x = min(3.0, max(1.0, a_x_raw))
    irregularity_ratio = delta_max / delta_avg
    if irregularity_ratio > 1.4:
        irreg_type = "extreme_1b"
    elif irregularity_ratio > 1.2:
        irreg_type = "torsional_1a"
    else:
        irreg_type = "none"

    flags: List[str] = []
    if claimed_a_x is not None and abs(claimed_a_x - a_x) / a_x > rel_tol:
        if a_x_raw > 1.0 and abs(claimed_a_x - ratio) / max(ratio, 1e-12) <= rel_tol:
            flags.append("FORGOT_SQUARE_IN_AX")
        elif a_x_raw > 3.0 and abs(claimed_a_x - a_x_raw) / a_x_raw <= rel_tol:
            flags.append("OMITTED_AX_UPPER_CAP_3_0")
        elif a_x_raw < 1.0 and abs(claimed_a_x - a_x_raw) / max(a_x_raw, 1e-12) <= rel_tol:
            flags.append("OMITTED_AX_LOWER_FLOOR_1_0")
        else:
            flags.append("TORSIONAL_AX_MISMATCH")

    return {
        "ok": len(flags) == 0,
        "flags": flags,
        "irregularity_ratio": irregularity_ratio,
        "irregularity_type": irreg_type,
        "a_x_raw": a_x_raw,
        "a_x": a_x,
    }


# =============================================================================
# AXIS 2: GEOTECHNICAL RETAINING WALL STABILITY GUARDS (RANKINE / USACE)
# =============================================================================

def rankine_earth_pressure_coeffs(phi_deg: float, beta_deg: float = 0.0) -> Tuple[float, float]:
    """Rankine active K_a and passive K_p coefficients for level or sloping cohesionless backfill."""
    if not (0.0 < phi_deg < 89.0):
        raise ValueError("phi_deg must be in (0, 89)")
    if not (0.0 <= beta_deg < phi_deg):
        raise ValueError("beta_deg must satisfy 0 <= beta < phi")
    if beta_deg == 0.0:
        phi_rad = math.radians(phi_deg)
        k_a = (1.0 - math.sin(phi_rad)) / (1.0 + math.sin(phi_rad))
        k_p = 1.0 / k_a
        return k_a, k_p
    cb = math.cos(math.radians(beta_deg))
    cp = math.cos(math.radians(phi_deg))
    rad = math.sqrt(max(0.0, cb * cb - cp * cp))
    k_a = cb * (cb - rad) / (cb + rad)
    k_p = cb * (cb + rad) / (cb - rad)
    return k_a, k_p


def verify_retaining_wall_stability(
    wall_h_m: float,
    base_b_m: float,
    phi_deg: float,
    gamma_dry_kn_m3: float,
    sum_v_total_kn_m: float,
    sum_mr_kn_m_m: float,
    delta_base_deg: float,
    surcharge_q_kpa: float = 0.0,
    hw_m: float = 0.0,
    gamma_sat_kn_m3: Optional[float] = None,
    gamma_w_kn_m3: float = 9.81,
    include_base_uplift: bool = True,
    c_a_kpa: float = 0.0,
    p_p_kn_m: float = 0.0,
    beta_deg: float = 0.0,
    claimed_ka: Optional[float] = None,
    claimed_fs_ot: Optional[float] = None,
    claimed_fs_sl: Optional[float] = None,
    claimed_eccentricity_m: Optional[float] = None,
    claimed_q_max_kpa: Optional[float] = None,
    rel_tol: float = 0.025,
) -> Dict[str, Any]:
    """
    Guard 3 & 4: Geotechnical cantilever/gravity retaining wall external stability
    (Rankine K_a/K_p, dry + submerged soil + surcharge + hydrostatic water thrust + base uplift,
    FS_OT, FS_SL, middle-third eccentricity e, and trapezoidal vs tension lift-off bearing q_max).
    Catches:
      - Swapping K_a <-> K_p or passing degrees to math.sin/tan
      - Placing surcharge thrust at H/3 instead of H/2 (-33.3% surcharge moment)
      - Ignoring hydrostatic water pressure / submerged gamma'
      - Using trapezoidal q_max when |e| > B/6 (unconservative bearing underestimate)
    """
    if min(wall_h_m, base_b_m, gamma_dry_kn_m3, sum_v_total_kn_m, sum_mr_kn_m_m) <= 0.0:
        return {"ok": False, "flags": ["INVALID_WALL_INPUT"]}
    if hw_m < 0.0 or hw_m > wall_h_m:
        return {"ok": False, "flags": ["INVALID_GROUNDWATER_HEIGHT"]}

    k_a, k_p = rankine_earth_pressure_coeffs(phi_deg, beta_deg)
    cos_b = math.cos(math.radians(beta_deg))

    # Lateral thrusts (horizontal components) and overturning moments about toe
    p_aq = surcharge_q_kpa * wall_h_m * k_a * cos_b
    m_oq = p_aq * (wall_h_m / 2.0)

    if hw_m == 0.0:
        p_asoil = 0.5 * gamma_dry_kn_m3 * (wall_h_m ** 2) * k_a * cos_b
        m_osoil = p_asoil * (wall_h_m / 3.0)
        p_w = 0.0
        m_ow = 0.0
        u_uplift = 0.0
        m_ou = 0.0
    else:
        g_sat = gamma_sat_kn_m3 if gamma_sat_kn_m3 is not None else (gamma_dry_kn_m3 + 2.0)
        g_prime = g_sat - gamma_w_kn_m3
        h_dry = wall_h_m - hw_m
        p_a1 = 0.5 * k_a * (gamma_dry_kn_m3 * h_dry) * h_dry * cos_b
        p_a2 = k_a * (gamma_dry_kn_m3 * h_dry) * hw_m * cos_b
        p_a3 = 0.5 * k_a * (g_prime * hw_m) * hw_m * cos_b
        p_asoil = p_a1 + p_a2 + p_a3
        m_osoil = p_a1 * (hw_m + h_dry / 3.0) + p_a2 * (hw_m / 2.0) + p_a3 * (hw_m / 3.0)
        p_w = 0.5 * gamma_w_kn_m3 * (hw_m ** 2)
        m_ow = p_w * (hw_m / 3.0)
        u_uplift = (0.5 * gamma_w_kn_m3 * hw_m * base_b_m) if include_base_uplift else 0.0
        m_ou = u_uplift * (2.0 * base_b_m / 3.0)

    p_ah = p_asoil + p_aq + p_w
    sum_mo = m_osoil + m_oq + m_ow + m_ou
    sum_v_eff = sum_v_total_kn_m - u_uplift
    if sum_v_eff <= 0.0 or p_ah <= 0.0 or sum_mo <= 0.0:
        return {"ok": False, "flags": ["DEGENERATE_EQUILIBRIUM"]}

    fs_ot = sum_mr_kn_m_m / sum_mo
    fs_sl = (sum_v_eff * math.tan(math.radians(delta_base_deg)) + base_b_m * c_a_kpa + p_p_kn_m) / p_ah
    x_bar = (sum_mr_kn_m_m - sum_mo) / sum_v_eff
    ecc = (base_b_m / 2.0) - x_bar

    middle_third_ok = abs(ecc) <= (base_b_m / 6.0) + 1e-9
    q_max_trap = (sum_v_eff / base_b_m) * (1.0 + 6.0 * ecc / base_b_m)
    q_min_trap = (sum_v_eff / base_b_m) * (1.0 - 6.0 * ecc / base_b_m)
    if abs(ecc) >= (base_b_m / 2.0):
        q_max = math.inf
        q_min = 0.0
    elif middle_third_ok:
        q_max = q_max_trap
        q_min = q_min_trap
    else:
        q_max = (2.0 * sum_v_eff) / (3.0 * ((base_b_m / 2.0) - abs(ecc)))
        q_min = 0.0

    flags: List[str] = []
    if claimed_ka is not None and abs(claimed_ka - k_a) / k_a > rel_tol:
        if abs(claimed_ka - k_p) / k_p <= rel_tol:
            flags.append("SWAPPED_KA_AND_KP")
        else:
            flags.append("RANKINE_KA_MISMATCH")

    if claimed_fs_ot is not None and abs(claimed_fs_ot - fs_ot) / fs_ot > rel_tol:
        # Check if surcharge was erroneously placed at H/3 instead of H/2
        m_o_wrong_q = m_osoil + p_aq * (wall_h_m / 3.0) + m_ow + m_ou
        fs_ot_wrong_q = sum_mr_kn_m_m / m_o_wrong_q
        if surcharge_q_kpa > 0.0 and abs(claimed_fs_ot - fs_ot_wrong_q) / fs_ot_wrong_q <= rel_tol:
            flags.append("SURCHARGE_PLACED_AT_H_OVER_3_INSTEAD_OF_H_OVER_2")
        else:
            flags.append("FS_OVERTURNING_MISMATCH")

    if claimed_fs_sl is not None and abs(claimed_fs_sl - fs_sl) / fs_sl > rel_tol:
        flags.append("FS_SLIDING_MISMATCH")

    if claimed_eccentricity_m is not None and abs(claimed_eccentricity_m - ecc) > max(0.015, rel_tol * abs(ecc)):
        flags.append("ECCENTRICITY_MISMATCH")

    if claimed_q_max_kpa is not None and math.isfinite(q_max) and abs(claimed_q_max_kpa - q_max) / q_max > rel_tol:
        if not middle_third_ok and abs(claimed_q_max_kpa - q_max_trap) / max(abs(q_max_trap), 1e-12) <= rel_tol:
            flags.append("USED_TRAPEZOIDAL_QMAX_WHEN_ECC_GT_B_OVER_6")
        else:
            flags.append("BEARING_QMAX_MISMATCH")

    return {
        "ok": len(flags) == 0,
        "flags": flags,
        "k_a": k_a,
        "k_p": k_p,
        "p_ah_kn_m": p_ah,
        "p_w_kn_m": p_w,
        "u_uplift_kn_m": u_uplift,
        "sum_v_eff_kn_m": sum_v_eff,
        "sum_mo_kn_m_m": sum_mo,
        "fs_ot": fs_ot,
        "fs_sl": fs_sl,
        "x_bar_m": x_bar,
        "eccentricity_m": ecc,
        "middle_third_ok": middle_third_ok,
        "q_max_kpa": q_max,
        "q_min_kpa": q_min,
        "stable_external": (fs_ot >= 2.0) and (fs_sl >= 1.5) and middle_third_ok,
    }


# =============================================================================
# AXIS 3: STOP-AND-SHIP EFFORT REALLOCATION & BUDGET ROUTING GUARDS
# (Bicakcioglu, Dalkilic & Kurban, Dec 6 2026, arXiv:2612.10099v1)
# =============================================================================

def _expected_attempts(x: float, k_cap: Optional[int]) -> float:
    if not (0.0 <= x <= 1.0):
        raise ValueError(f"close rate x={x} out of [0, 1]")
    if k_cap is None:
        return math.inf if x == 0.0 else 1.0 / x
    if k_cap < 1:
        raise ValueError(f"cap K={k_cap} must be >= 1 or None")
    if x == 0.0:
        return float(k_cap)
    return (1.0 - (1.0 - x) ** k_cap) / x


def audit_stop_and_ship_forfeiture(
    p_t: float,
    eta_t: float,
    alpha_t: float,
    k_cap: Optional[int] = 10,
    max_forfeiture: float = 0.50,
    min_precision: float = 0.50,
    min_youden_j: float = 0.20,
    q_hat: Optional[float] = None,
    n_obs: int = 10,
) -> Dict[str, Any]:
    """
    Guard 5 (arXiv:2612.10099v1, Prop. 3.2, Remark 3.4, Prop. A.4):
    Computes stop-and-ship yield r_t = p_t*eta_t, close rate q_t, precision,
    Youden's J = eta_t - alpha_t, forfeited effort W_t^(K) <= W_t^(inf) = 1 - Prec_t,
    and Rogan-Gladen difficulty estimator variance Var(p_hat).
    """
    if not (0.0 <= p_t <= 1.0 and 0.0 <= eta_t <= 1.0 and 0.0 <= alpha_t <= 1.0):
        return {"ok": False, "flags": ["INVALID_PROBABILITY_INPUT"]}

    r_t = p_t * eta_t
    q_t = r_t + (1.0 - p_t) * alpha_t
    prec_t = (r_t / q_t) if q_t > 0.0 else 0.0
    youden_j = eta_t - alpha_t

    if q_t == 0.0:
        w_k = 0.0
        w_inf = 0.0
    else:
        w_k = 1.0 - _expected_attempts(q_t, k_cap) / _expected_attempts(r_t, k_cap)
        w_inf = 1.0 - prec_t
    cap_gap = w_inf - w_k

    rg_p_hat = None
    rg_var = None
    if q_hat is not None and abs(youden_j) > 1e-12 and n_obs >= 1:
        rg_p_hat = (q_hat - alpha_t) / youden_j
        rg_var = (q_t * (1.0 - q_t)) / (n_obs * (youden_j ** 2))

    flags: List[str] = []
    if youden_j < min_youden_j:
        flags.append("LOW_YOUDEN_J_IDENTIFIABILITY_COLLAPSE")
    if w_k > max_forfeiture:
        flags.append("EXCESSIVE_FORFEITED_EFFORT_W_K")
    if prec_t < min_precision:
        flags.append("LOW_SHIPMENT_PRECISION")

    return {
        "ok": len(flags) == 0,
        "flags": flags,
        "r_t": r_t,
        "q_t": q_t,
        "prec_t": prec_t,
        "youden_j": youden_j,
        "w_k": w_k,
        "w_inf": w_inf,
        "cap_gap": cap_gap,
        "rg_p_hat": rg_p_hat,
        "rg_var": rg_var,
    }


def route_shared_budget_knapsack(
    units: Sequence[Dict[str, Any]],
    total_budget: float,
    est_error_eps: float = 0.0,
) -> Dict[str, Any]:
    """
    Guard 6 (arXiv:2612.10099v1, Prop. A.1 & A.2):
    Optimal fractional-knapsack greedy shared-budget allocator for stop-and-ship
    agent teams: ranks open tasks by descending yield rate r_t, caps each at 1/q_t,
    computes V*(B), uniform-baseline gain, and estimation regret bound 2*eps*B.
    """
    if not units or total_budget <= 0.0 or est_error_eps < 0.0:
        return {"ok": False, "flags": ["INVALID_KNAPSACK_INPUT"]}

    ranked = sorted(units, key=lambda u: float(u["r_t"]), reverse=True)
    rem = float(total_budget)
    allocation: Dict[str, float] = {}
    v_star = 0.0
    for u in ranked:
        tid = str(u["task_id"])
        r_t = float(u["r_t"])
        q_t = float(u["q_t"])
        cap = math.inf if q_t == 0.0 else (1.0 / q_t)
        spend = min(rem, cap)
        allocation[tid] = round(spend, 6)
        v_star += r_t * spend
        rem = 0.0 if (rem - spend) <= 1e-12 else (rem - spend)

    # Compare against naive uniform allocation B / len(units)
    unif_b = float(total_budget) / len(units)
    v_uniform = sum(float(u["r_t"]) * min(unif_b, math.inf if float(u["q_t"]) == 0.0 else 1.0 / float(u["q_t"])) for u in units)

    return {
        "ok": True,
        "flags": [],
        "order": [str(u["task_id"]) for u in ranked],
        "allocation": allocation,
        "v_star": v_star,
        "v_uniform": v_uniform,
        "gain_over_uniform": v_star - v_uniform,
        "max_error_regret_2epsB": 2.0 * est_error_eps * total_budget,
        "unspent_budget": rem,
    }


# =============================================================================
# DISPATCHER
# =============================================================================

def run_wave163_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified Wave 163 (v10.150) dispatcher across all 6 guards."""
    results: Dict[str, Any] = {}
    all_ok = True
    if "asce7_elf" in payload:
        res = verify_asce7_elf_base_shear(**payload["asce7_elf"])
        results["asce7_elf"] = res
        all_ok = all_ok and res["ok"]
    if "asce7_torsion" in payload:
        res = verify_asce7_torsional_amplification(**payload["asce7_torsion"])
        results["asce7_torsion"] = res
        all_ok = all_ok and res["ok"]
    if "retaining_wall" in payload:
        res = verify_retaining_wall_stability(**payload["retaining_wall"])
        results["retaining_wall"] = res
        all_ok = all_ok and res["ok"]
    if "forfeiture_audit" in payload:
        res = audit_stop_and_ship_forfeiture(**payload["forfeiture_audit"])
        results["forfeiture_audit"] = res
        all_ok = all_ok and res["ok"]
    if "budget_knapsack" in payload:
        res = route_shared_budget_knapsack(**payload["budget_knapsack"])
        results["budget_knapsack"] = res
        all_ok = all_ok and res["ok"]
    return {"ok": all_ok, "wave": 163, "version": "v10.150", "results": results}


# =============================================================================
# 12 UNIT SELFTESTS
# =============================================================================

def _run_selftests() -> None:
    # T1: ASCE 7-22 BM1 4-story concrete SMF PASS
    r1 = verify_asce7_elf_base_shear(
        structure_type="concrete_mrf",
        story_heights=[13.0, 26.0, 39.0, 52.0],
        story_weights=[450.0, 450.0, 450.0, 350.0],
        s_ds=0.90, s_d1=0.54, s_1=0.62, t_l=8.0, r_factor=8.0, i_e=1.25, units="us",
        claimed_t_a=0.560432, claimed_c_s=0.140625, claimed_base_shear=239.0625,
        claimed_k=1.030216, claimed_roof_force=82.6144, claimed_m_ot=9059.2172,
    )
    assert r1["ok"], f"T1 failed: {r1}"
    print("PASS T1_asce7_bm1_concrete_smf")

    # T2: ASCE 7-22 Traps — inverted R*I_e (-36%), omitted C_s_max cap (+6.24%), hardcoded k=1
    r2a = verify_asce7_elf_base_shear(
        "concrete_mrf", [13.0, 26.0, 39.0, 52.0], [450.0, 450.0, 450.0, 350.0],
        0.90, 0.54, 0.62, 8.0, 8.0, 1.25, "us", claimed_c_s=0.090000, claimed_k=1.0,
    )
    assert not r2a["ok"]
    assert "INVERTED_R_OVER_IE_AS_R_TIMES_IE" in r2a["flags"]
    assert "HARDCODED_K_EQ_1_FOR_T_GT_05" in r2a["flags"]
    r2b = verify_asce7_elf_base_shear(
        "concrete_mrf", [15.0, 30.0, 45.0, 60.0], [450.0, 450.0, 450.0, 350.0],
        0.90, 0.54, 0.62, 8.0, 8.0, 1.25, "us", claimed_c_s=0.140625,
    )
    assert not r2b["ok"] and "OMITTED_CS_MAX_PERIOD_CAP" in r2b["flags"]
    print("PASS T2_asce7_elf_silent_traps")

    # T3: ASCE 7-22 Torsional Amplification BM2 (Type 1a=1.44, floor=1.0, cap=3.0)
    r3a = verify_asce7_torsional_amplification(1.80, 1.25, claimed_a_x=1.44)
    r3b = verify_asce7_torsional_amplification(1.15, 1.00, claimed_a_x=1.00)
    r3c = verify_asce7_torsional_amplification(2.50, 1.10, claimed_a_x=3.00)
    assert r3a["ok"] and r3b["ok"] and r3c["ok"]
    print("PASS T3_asce7_torsion_bm2_pass")

    # T4: ASCE 7-22 Torsional Traps (forgot square, omitted 3.0 cap)
    r4a = verify_asce7_torsional_amplification(1.80, 1.25, claimed_a_x=1.20)
    r4b = verify_asce7_torsional_amplification(2.50, 1.10, claimed_a_x=3.587)
    assert "FORGOT_SQUARE_IN_AX" in r4a["flags"]
    assert "OMITTED_AX_UPPER_CAP_3_0" in r4b["flags"]
    print("PASS T4_asce7_torsion_traps")

    # T5: Retaining Wall BM1 — Drained stable cantilever wall PASS
    r5 = verify_retaining_wall_stability(
        wall_h_m=5.0, base_b_m=3.2, phi_deg=32.0, gamma_dry_kn_m3=18.5,
        sum_v_total_kn_m=256.425, sum_mr_kn_m_m=476.1938, delta_base_deg=32.0,
        surcharge_q_kpa=15.0, claimed_ka=0.307259, claimed_fs_ot=2.7051,
        claimed_fs_sl=1.7028, claimed_eccentricity_m=0.4294, claimed_q_max_kpa=144.6561,
    )
    assert r5["ok"] and r5["stable_external"], f"T5 failed: {r5}"
    print("PASS T5_retaining_wall_bm1_drained")

    # T6: Retaining Wall BM2 — Groundwater failure & tension lift-off q_max=194.50 kPa
    r6 = verify_retaining_wall_stability(
        wall_h_m=5.0, base_b_m=3.2, phi_deg=32.0, gamma_dry_kn_m3=18.5,
        sum_v_total_kn_m=269.025, sum_mr_kn_m_m=503.2838, delta_base_deg=32.0,
        surcharge_q_kpa=15.0, hw_m=3.5, gamma_sat_kn_m3=20.5,
        claimed_fs_ot=1.4538, claimed_fs_sl=0.9591, claimed_eccentricity_m=0.8662,
        claimed_q_max_kpa=194.5000,
    )
    assert r6["ok"] and not r6["stable_external"] and not r6["middle_third_ok"], f"T6 failed: {r6}"
    print("PASS T6_retaining_wall_bm2_groundwater_liftoff")

    # T7: Retaining Wall Traps — swapped K_a/K_p, surcharge at H/3, trapezoidal q_max when e > B/6
    r7a = verify_retaining_wall_stability(
        5.0, 3.2, 32.0, 18.5, 256.425, 476.1938, 32.0, surcharge_q_kpa=15.0,
        claimed_ka=3.254588, claimed_fs_ot=3.0364,
    )
    assert "SWAPPED_KA_AND_KP" in r7a["flags"]
    assert "SURCHARGE_PLACED_AT_H_OVER_3_INSTEAD_OF_H_OVER_2" in r7a["flags"]
    r7b = verify_retaining_wall_stability(
        5.0, 3.2, 32.0, 18.5, 269.025, 503.2838, 32.0, surcharge_q_kpa=15.0,
        hw_m=3.5, gamma_sat_kn_m3=20.5, claimed_q_max_kpa=175.5601,
    )
    assert "USED_TRAPEZOIDAL_QMAX_WHEN_ECC_GT_B_OVER_6" in r7b["flags"]
    print("PASS T7_retaining_wall_silent_traps")

    # T8: Rankine Sloping Backfill Verification (phi=32 deg, beta=15 deg)
    ka_s, kp_s = rankine_earth_pressure_coeffs(32.0, 15.0)
    assert abs(ka_s - 0.340503) < 1e-4 and abs(kp_s - 2.740099) < 1e-4
    print("PASS T8_rankine_sloping_backfill")

    # T9: arXiv:2612.10099 TC1 Easy (PASS) & TC2 Hard (FAIL forfeiture + low precision)
    r9a = audit_stop_and_ship_forfeiture(p_t=0.50, eta_t=0.85, alpha_t=0.30, k_cap=10)
    assert r9a["ok"] and abs(r9a["w_k"] - 0.2581) < 1e-3 and abs(r9a["w_inf"] - 0.2609) < 1e-3
    r9b = audit_stop_and_ship_forfeiture(p_t=0.05, eta_t=0.85, alpha_t=0.30, k_cap=10)
    assert not r9b["ok"]
    assert "EXCESSIVE_FORFEITED_EFFORT_W_K" in r9b["flags"]
    assert "LOW_SHIPMENT_PRECISION" in r9b["flags"]
    assert abs(r9b["w_k"] - 0.6386) < 1e-3
    print("PASS T9_bicakcioglu2026_forfeiture_easy_vs_hard")

    # T10: arXiv:2612.10099 TC4 Rogan-Gladen Variance Collapse Trap (Youden J = 0.05 -> Var = 9.804)
    r10 = audit_stop_and_ship_forfeiture(
        p_t=0.40, eta_t=0.60, alpha_t=0.55, k_cap=10, q_hat=0.57, n_obs=10,
    )
    assert not r10["ok"]
    assert "LOW_YOUDEN_J_IDENTIFIABILITY_COLLAPSE" in r10["flags"]
    assert abs(r10["rg_var"] - 9.8040) < 1e-3
    print("PASS T10_bicakcioglu2026_rogan_gladen_trap")

    # T11: arXiv:2612.10099 TC6 Fractional Knapsack Shared-Budget Router (V*=1.341378, gain=+0.3327)
    r11 = route_shared_budget_knapsack(
        units=[
            {"task_id": "hard", "r_t": 0.0425, "q_t": 0.3275},
            {"task_id": "easy", "r_t": 0.4250, "q_t": 0.5750},
            {"task_id": "med", "r_t": 0.2890, "q_t": 0.4870},
        ],
        total_budget=4.0, est_error_eps=0.05,
    )
    assert r11["ok"] and r11["order"] == ["easy", "med", "hard"]
    assert abs(r11["v_star"] - 1.341378) < 1e-5
    assert abs(r11["gain_over_uniform"] - 0.332711) < 1e-5
    assert abs(r11["max_error_regret_2epsB"] - 0.400) < 1e-9
    print("PASS T11_bicakcioglu2026_knapsack_budget_router")

    # T12: Unified Wave 163 Dispatcher E2E PASS
    r12 = run_wave163_guards({
        "asce7_elf": {
            "structure_type": "concrete_mrf",
            "story_heights": [13.0, 26.0, 39.0, 52.0],
            "story_weights": [450.0, 450.0, 450.0, 350.0],
            "s_ds": 0.90, "s_d1": 0.54, "s_1": 0.62, "t_l": 8.0,
            "r_factor": 8.0, "i_e": 1.25, "units": "us", "claimed_base_shear": 239.0625,
        },
        "asce7_torsion": {"delta_max": 1.80, "delta_avg": 1.25, "claimed_a_x": 1.44},
        "retaining_wall": {
            "wall_h_m": 5.0, "base_b_m": 3.2, "phi_deg": 32.0, "gamma_dry_kn_m3": 18.5,
            "sum_v_total_kn_m": 256.425, "sum_mr_kn_m_m": 476.1938, "delta_base_deg": 32.0,
            "surcharge_q_kpa": 15.0, "claimed_fs_ot": 2.7051,
        },
        "forfeiture_audit": {"p_t": 0.50, "eta_t": 0.90, "alpha_t": 0.05, "k_cap": 3},
        "budget_knapsack": {
            "units": [{"task_id": "easy", "r_t": 0.425, "q_t": 0.575}, {"task_id": "med", "r_t": 0.289, "q_t": 0.487}],
            "total_budget": 3.0,
        },
    })
    assert r12["ok"], f"T12 failed: {r12}"
    print("PASS T12_wave163_dispatcher_e2e")
    print("ALL 12/12 WAVE 163 (v10.150) SELFTESTS PASSED")


if __name__ == "__main__":
    _run_selftests()
