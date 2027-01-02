"""APEX-HERMES v10.125 (Wave 138) — Deterministic Engineering & Agent-Harness Guards.

Three non-redundant axes grounded outside Kaggle:
1. ASCE/SEI 7-22 Chapter 7 Snow Loads & Roof-Step Drifts:
   - `asce722_snow_load_guard`: Flat roof snow load p_f = 0.7*C_e*C_t*p_g (Eq. 7.3-1,
     no I_s multiplier), sloped p_s = C_s*p_f, low-slope minimum load p_m = min(p_g, p_m_max)
     (Table 7.3-4: 25/30/35/40 psf for RC I-IV), §7.10 Rain-on-Snow surcharge (+8 psf when
     p_g <= p_m_max and slope < W/50 deg), and LRFD 1.0S / ASD 0.7S combination audit.
   - `asce722_snow_drift_guard`: Snow density gamma = min(0.13*p_g + 14, 30) pcf (Eq. 7.7-1),
     balanced depth h_b = p_s/gamma, clear height h_c = h_r - h_b, ASCE 7-22 Eq. 7.6-1
     leeward drift h_d = 1.5*sqrt(p_g^0.74 * l_u^0.70 * W_2^1.7 / gamma), truncation at h_c
     with width w = min(4*h_d^2/h_c, 8*h_c), windward drift 0.75*h_d(l_L) with 1:8 slope,
     and peak drift surcharge p_d = h_d_eff * gamma.
2. TEMA / Bowman-Mueller-Nagle (1940) Shell-and-Tube Heat Exchanger LMTD F_t & eps-NTU:
   - `tema_lmtd_ft_guard`: Counterflow LMTD (exact dT1 == dT2 limit), P/R dimensionless
     ratios, N-shells-in-series P_1 transform (exact R == 1 limit), asymptotic feasibility
     bound P_max(R) = 2/(1 + R + sqrt(R^2 + 1)), closed-form F_t(P_1, R) (exact L'Hopital
     R == 1 limit), TEMA F_t >= 0.75 / 0.80 floor, and UA = Q / (F_t * LMTD_cf) audit.
   - `tema_eps_ntu_equivalence_guard`: 1-2 shell-and-tube eps-NTU forward/inverse closed
     forms and exact thermodynamic equivalence check UA_LMTD == NTU_12 * C_min and
     F_t == NTU_cf / NTU_12.
3. PACE — Anytime-Valid Acceptance Tests for Self-Evolving Agents (arXiv:2606.08106v1,
   Zayx Shawn, June 2026):
   - `pace_betting_commit_gate`: Paired anytime-valid log-wealth betting e-process over
     discordant pairs (ties discarded), ell_i = W*ln(1+lam) + L*ln(1-lam), COMMIT iff
     ell_i >= -ln(alpha) (Ville's inequality per-candidate false-commit bound <= alpha).
   - `pace_futility_guard`: Exact zero-power-loss early stopping & pre-flight minimum-pair
     feasibility guard d_min = ceil(-ln(alpha)/ln(1+lam)), w_need, and ell_max.

Pure Python standard library only.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence


# ---------------------------------------------------------------------------
# Axis 1: ASCE/SEI 7-22 Chapter 7 Snow Loads & Roof-Step Drifts
# ---------------------------------------------------------------------------

_ASCE722_PM_MAX_PSF: Dict[int, float] = {
    1: 25.0,
    2: 30.0,
    3: 35.0,
    4: 40.0,
}


def asce722_snow_load_guard(
    p_g_psf: float,
    c_e: float,
    c_t: float,
    risk_category: int = 2,
    c_s: float = 1.0,
    roof_slope_deg: float = 0.0,
    eave_to_ridge_w_ft: Optional[float] = None,
    claimed_p_f_psf: Optional[float] = None,
    claimed_governing_uniform_psf: Optional[float] = None,
    claimed_lrfd_factor: Optional[float] = None,
    claimed_asd_factor: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Audit ASCE/SEI 7-22 Eq. 7.3-1 flat/sloped snow load, Table 7.3-4 p_m, and §7.10 ROS."""
    if p_g_psf < 0.0 or c_e <= 0.0 or c_t <= 0.0 or c_s <= 0.0:
        return {"status": "FAIL", "flags": ["INVALID_SNOW_INPUTS"]}
    if risk_category not in _ASCE722_PM_MAX_PSF:
        return {"status": "FAIL", "flags": ["INVALID_RISK_CATEGORY"]}

    p_f = 0.7 * c_e * c_t * p_g_psf
    p_s = c_s * p_f
    p_m_max = _ASCE722_PM_MAX_PSF[risk_category]
    low_slope_pm_applies = roof_slope_deg < 15.0
    p_m = min(p_g_psf, p_m_max) if low_slope_pm_applies else 0.0

    ros_applies = False
    ros_psf = 0.0
    if (
        eave_to_ridge_w_ft is not None
        and eave_to_ridge_w_ft > 0.0
        and 0.0 < p_g_psf <= p_m_max
        and roof_slope_deg < (eave_to_ridge_w_ft / 50.0)
    ):
        ros_applies = True
        ros_psf = 8.0  # ASCE 7-22 §7.10 (+8 psf, up from 7-16's +5 psf)

    p_balanced_with_ros = p_s + ros_psf
    governing_uniform = max(p_balanced_with_ros, p_m)
    lrfd_uniform = 1.0 * governing_uniform
    asd_uniform = 0.7 * governing_uniform

    flags: List[str] = []
    if claimed_p_f_psf is not None and p_f > 0.0:
        rel_err = abs(claimed_p_f_psf - p_f) / p_f
        if rel_err > tol_rel:
            # Check for classic double-counted I_s trap (RC III 1.1 or RC IV 1.2)
            if claimed_p_f_psf > p_f * 1.08:
                flags.append("DOUBLE_COUNTED_IS_OR_OVERSTATED_PF")
            else:
                flags.append("PF_MISMATCH")

    if claimed_governing_uniform_psf is not None and governing_uniform > 0.0:
        if claimed_governing_uniform_psf < governing_uniform * (1.0 - tol_rel):
            if ros_applies and abs(claimed_governing_uniform_psf - p_s) / max(p_s, 1e-9) < 0.03:
                flags.append("OMITTED_ROS_AND_OR_PM_UNDERDESIGN")
            elif p_m > p_balanced_with_ros and claimed_governing_uniform_psf < p_m * (1.0 - tol_rel):
                flags.append("OMITTED_MINIMUM_SNOW_LOAD_PM")
            else:
                flags.append("GOVERNING_UNIFORM_SNOW_UNDERDESIGN")
        elif claimed_governing_uniform_psf > governing_uniform * (1.0 + tol_rel):
            flags.append("GOVERNING_UNIFORM_SNOW_OVERSTATED")

    if claimed_lrfd_factor is not None and abs(claimed_lrfd_factor - 1.0) > 0.02:
        flags.append("STALE_ASCE716_LRFD_FACTOR_NOT_1_0S")
    if claimed_asd_factor is not None and abs(claimed_asd_factor - 0.7) > 0.02:
        flags.append("STALE_ASCE716_ASD_FACTOR_NOT_0_7S")

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "p_f_psf": round(p_f, 4),
        "p_s_psf": round(p_s, 4),
        "p_m_max_psf": p_m_max,
        "p_m_psf": round(p_m, 4),
        "ros_applies": ros_applies,
        "ros_psf": ros_psf,
        "governing_uniform_psf": round(governing_uniform, 4),
        "lrfd_uniform_psf": round(lrfd_uniform, 4),
        "asd_uniform_psf": round(asd_uniform, 4),
    }


def asce722_snow_drift_guard(
    p_g_psf: float,
    p_s_psf: float,
    h_r_ft: float,
    l_u_ft: float,
    w_2: float,
    l_l_ft: Optional[float] = None,
    claimed_gamma_pcf: Optional[float] = None,
    claimed_p_d_leeward_psf: Optional[float] = None,
    claimed_total_peak_psf: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Audit ASCE/SEI 7-22 Eq. 7.7-1 density cap and Eq. 7.6-1 leeward/windward snow drifts."""
    if p_g_psf <= 0.0 or p_s_psf < 0.0 or h_r_ft <= 0.0 or l_u_ft <= 0.0 or not (0.0 < w_2 <= 1.0):
        return {"status": "FAIL", "flags": ["INVALID_DRIFT_INPUTS"]}

    gamma_raw = 0.13 * p_g_psf + 14.0
    gamma = min(gamma_raw, 30.0)
    gamma_capped = gamma_raw > 30.0

    h_b = p_s_psf / gamma
    h_c = max(0.0, h_r_ft - h_b)
    drift_required = (h_b > 0.0) and ((h_c / h_b) >= 0.2)

    h_d_raw = 1.5 * math.sqrt((p_g_psf ** 0.74) * (l_u_ft ** 0.70) * (w_2 ** 1.7) / gamma)
    if not drift_required:
        h_d_eff = 0.0
        w_leeward = 0.0
        truncated = False
    elif h_d_raw <= h_c:
        h_d_eff = h_d_raw
        w_leeward = 4.0 * h_d_eff
        truncated = False
    else:
        h_d_eff = h_c
        w_leeward = min(4.0 * (h_d_raw ** 2) / h_c, 8.0 * h_c) if h_c > 0.0 else 0.0
        truncated = True

    p_d_leeward = h_d_eff * gamma
    total_peak_leeward = p_s_psf + p_d_leeward

    windward: Optional[Dict[str, float]] = None
    if l_l_ft is not None and l_l_ft > 0.0 and drift_required:
        h_d_w_raw = 0.75 * 1.5 * math.sqrt((p_g_psf ** 0.74) * (l_l_ft ** 0.70) * (w_2 ** 1.7) / gamma)
        h_d_w_eff = min(h_d_w_raw, h_c)
        w_windward = 8.0 * h_d_w_eff  # 1:8 windward slope in ASCE 7-22 (untruncated)
        p_d_w = h_d_w_eff * gamma
        windward = {
            "h_d_raw_ft": round(h_d_w_raw, 4),
            "h_d_eff_ft": round(h_d_w_eff, 4),
            "width_ft": round(w_windward, 4),
            "p_d_psf": round(p_d_w, 4),
            "total_peak_psf": round(p_s_psf + p_d_w, 4),
        }

    flags: List[str] = []
    if claimed_gamma_pcf is not None:
        if claimed_gamma_pcf > 30.0 + 1e-6:
            flags.append("OMITTED_30_PCF_SNOW_DENSITY_CAP")
        elif abs(claimed_gamma_pcf - gamma) / gamma > tol_rel:
            flags.append("SNOW_DENSITY_MISMATCH")

    if claimed_p_d_leeward_psf is not None and p_d_leeward > 0.0:
        if claimed_p_d_leeward_psf <= 1e-6:
            flags.append("OMITTED_LEEWARD_DRIFT_SURCHARGE")
        elif abs(claimed_p_d_leeward_psf - p_d_leeward) / p_d_leeward > tol_rel:
            flags.append("LEEWARD_DRIFT_SURCHARGE_MISMATCH")

    if claimed_total_peak_psf is not None and total_peak_leeward > 0.0:
        if claimed_total_peak_psf < total_peak_leeward * (1.0 - tol_rel):
            flags.append("TOTAL_PEAK_ROOF_STEP_UNDERDESIGN")
        elif claimed_total_peak_psf > total_peak_leeward * (1.0 + tol_rel):
            flags.append("TOTAL_PEAK_ROOF_STEP_OVERSTATED")

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "gamma_pcf": round(gamma, 4),
        "gamma_capped": gamma_capped,
        "h_b_ft": round(h_b, 4),
        "h_c_ft": round(h_c, 4),
        "drift_required": drift_required,
        "h_d_leeward_raw_ft": round(h_d_raw, 4),
        "h_d_leeward_eff_ft": round(h_d_eff, 4),
        "leeward_truncated": truncated,
        "leeward_width_ft": round(w_leeward, 4),
        "p_d_leeward_psf": round(p_d_leeward, 4),
        "total_peak_leeward_psf": round(total_peak_leeward, 4),
        "windward": windward,
    }


# ---------------------------------------------------------------------------
# Axis 2: TEMA / Bowman-Mueller-Nagle (1940) Shell-and-Tube LMTD F_t & eps-NTU
# ---------------------------------------------------------------------------

def _counterflow_lmtd(dt1: float, dt2: float) -> float:
    if dt1 <= 0.0 or dt2 <= 0.0:
        raise ValueError("Terminal temperature differences must be strictly positive")
    if abs(dt1 - dt2) / max(dt1, dt2) < 1e-9:
        return 0.5 * (dt1 + dt2)
    return (dt1 - dt2) / math.log(dt1 / dt2)


def _single_shell_ft(p1: float, r: float) -> Dict[str, Any]:
    s = math.sqrt(r * r + 1.0)
    p_max = 2.0 / (1.0 + r + s)
    b = (2.0 / p1) - 1.0 - r
    if p1 <= 0.0 or p1 >= p_max or (b - s) <= 0.0:
        return {
            "feasible": False,
            "f_t": None,
            "p_max": p_max,
            "s": s,
            "b": b,
            "b_minus_s": b - s,
        }
    denom = math.log((b + s) / (b - s))
    if abs(r - 1.0) < 1e-9:
        # Exact L'Hopital limit as R -> 1
        f_t = (math.sqrt(2.0) * p1 / (1.0 - p1)) / denom
    else:
        num = (s / (r - 1.0)) * math.log((1.0 - p1) / (1.0 - p1 * r))
        f_t = num / denom
    return {
        "feasible": True,
        "f_t": f_t,
        "p_max": p_max,
        "s": s,
        "b": b,
        "b_minus_s": b - s,
    }


def tema_lmtd_ft_guard(
    t_h_in: float,
    t_h_out: float,
    t_c_in: float,
    t_c_out: float,
    q_watts: float,
    n_shells: int = 1,
    f_t_floor: float = 0.75,
    claimed_f_t: Optional[float] = None,
    claimed_ua_w_per_k: Optional[float] = None,
    tol_rel: float = 0.015,
) -> Dict[str, Any]:
    """Audit TEMA / Bowman-Mueller-Nagle (1940) LMTD F_t correction, N-shell transform, and UA."""
    if n_shells < 1 or q_watts <= 0.0:
        return {"status": "FAIL", "flags": ["INVALID_TEMA_INPUTS"]}

    dt1 = t_h_in - t_c_out
    dt2 = t_h_out - t_c_in
    if dt1 <= 0.0 or dt2 <= 0.0 or (t_h_in - t_c_in) <= 0.0 or (t_c_out - t_c_in) <= 0.0:
        return {"status": "FAIL", "flags": ["THERMODYNAMIC_CROSS_OR_INVALID_TEMPS"]}

    lmtd_cf = _counterflow_lmtd(dt1, dt2)
    amtd = 0.5 * (dt1 + dt2)
    p = (t_c_out - t_c_in) / (t_h_in - t_c_in)
    r = (t_h_in - t_h_out) / (t_c_out - t_c_in)

    if n_shells == 1:
        p1 = p
    elif abs(r - 1.0) < 1e-9:
        p1 = p / (n_shells - (n_shells - 1) * p)
    else:
        ratio = (1.0 - p * r) / (1.0 - p)
        if ratio <= 0.0:
            return {"status": "FAIL", "flags": ["N_SHELL_TRANSFORM_SINGULAR"]}
        w_pow = ratio ** (1.0 / n_shells)
        p1 = (1.0 - w_pow) / (r - w_pow)

    res = _single_shell_ft(p1, r)
    flags: List[str] = []
    if not res["feasible"] or res["f_t"] is None:
        flags.append("SINGLE_SHELL_TEMPERATURE_CROSS_SINGULARITY")
        return {
            "status": "FAIL",
            "flags": flags,
            "lmtd_cf_k": round(lmtd_cf, 6),
            "amtd_k": round(amtd, 6),
            "P": round(p, 6),
            "P_1": round(p1, 6),
            "R": round(r, 6),
            "P_max": round(res["p_max"], 6),
            "B_minus_S": round(res["b_minus_s"], 6),
            "f_t": None,
            "ua_w_per_k": None,
        }

    f_t = float(res["f_t"])
    dt_m = f_t * lmtd_cf
    ua = q_watts / dt_m
    ua_naive_no_ft = q_watts / lmtd_cf
    ua_naive_amtd = q_watts / amtd

    if f_t < f_t_floor:
        flags.append("TEMA_FT_BELOW_DESIGN_FLOOR")

    if claimed_f_t is not None:
        if abs(claimed_f_t - 1.0) < 1e-6 and f_t < 0.985:
            flags.append("OMITTED_FT_CORRECTION_FACTOR")
        elif abs(claimed_f_t - f_t) / f_t > tol_rel:
            flags.append("FT_MISMATCH")

    if claimed_ua_w_per_k is not None:
        if abs(claimed_ua_w_per_k - ua_naive_no_ft) / ua_naive_no_ft < 0.005 and abs(ua - ua_naive_no_ft) / ua > tol_rel:
            flags.append("UA_UNDERDESIGN_OMITTED_FT")
        elif abs(claimed_ua_w_per_k - ua_naive_amtd) / ua_naive_amtd < 0.005 and abs(ua - ua_naive_amtd) / ua > tol_rel:
            flags.append("UA_UNDERDESIGN_AMTD_INSTEAD_OF_LMTD")
        elif claimed_ua_w_per_k < ua * (1.0 - tol_rel):
            flags.append("UA_UNDERDESIGN")
        elif claimed_ua_w_per_k > ua * (1.0 + tol_rel):
            flags.append("UA_OVERSTATED")

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "lmtd_cf_k": round(lmtd_cf, 6),
        "amtd_k": round(amtd, 6),
        "P": round(p, 6),
        "P_1": round(p1, 6),
        "R": round(r, 6),
        "P_max": round(res["p_max"], 6),
        "f_t": round(f_t, 6),
        "dt_m_k": round(dt_m, 6),
        "ua_w_per_k": round(ua, 4),
        "ua_naive_no_ft_w_per_k": round(ua_naive_no_ft, 4),
    }


def tema_eps_ntu_equivalence_guard(
    t_h_in: float,
    t_h_out: float,
    t_c_in: float,
    t_c_out: float,
    q_watts: float,
    claimed_ntu: Optional[float] = None,
    tol_rel: float = 1e-4,
) -> Dict[str, Any]:
    """Verify 1-2 shell-and-tube eps-NTU closed form and exact equivalence with LMTD F_t."""
    dt_h = t_h_in - t_h_out
    dt_c = t_c_out - t_c_in
    dt_max = t_h_in - t_c_in
    if dt_h <= 0.0 or dt_c <= 0.0 or dt_max <= 0.0 or q_watts <= 0.0:
        return {"status": "FAIL", "flags": ["INVALID_EPS_NTU_INPUTS"]}

    c_h = q_watts / dt_h
    c_c = q_watts / dt_c
    c_min = min(c_h, c_c)
    c_max = max(c_h, c_c)
    c_r = c_min / c_max
    eps = max(dt_h, dt_c) / dt_max

    s = math.sqrt(1.0 + c_r * c_r)
    e_arg = ((2.0 / eps) - (1.0 + c_r)) / s
    if e_arg <= 1.0:
        return {
            "status": "FAIL",
            "flags": ["EPS_NTU_1_2_INFEASIBLE_ASYMPTOTE"],
            "eps": round(eps, 6),
            "c_r": round(c_r, 6),
            "E_arg": round(e_arg, 6),
        }

    ntu_12 = (1.0 / s) * math.log((e_arg + 1.0) / (e_arg - 1.0))
    # Forward check: eps_fwd = 2 / (1 + C_r + s * coth(NTU * s / 2))
    x = 0.5 * ntu_12 * s
    coth_x = math.cosh(x) / math.sinh(x)
    eps_fwd = 2.0 / (1.0 + c_r + s * coth_x)

    # Pure counterflow NTU_cf
    if abs(c_r - 1.0) < 1e-9:
        ntu_cf = eps / (1.0 - eps)
    else:
        ntu_cf = math.log((1.0 - eps * c_r) / (1.0 - eps)) / (1.0 - c_r)

    f_t_from_ntu = ntu_cf / ntu_12
    ua_ntu = ntu_12 * c_min

    lmtd_audit = tema_lmtd_ft_guard(
        t_h_in=t_h_in,
        t_h_out=t_h_out,
        t_c_in=t_c_in,
        t_c_out=t_c_out,
        q_watts=q_watts,
        n_shells=1,
        f_t_floor=0.0,
    )
    ua_lmtd = lmtd_audit.get("ua_w_per_k")
    equiv_rel_err = abs(ua_ntu - ua_lmtd) / ua_ntu if ua_lmtd is not None else 1.0

    flags: List[str] = []
    if abs(eps_fwd - eps) > 1e-7 or equiv_rel_err > 1e-3:
        flags.append("EPS_NTU_LMTD_EQUIVALENCE_MISMATCH")
    if claimed_ntu is not None and abs(claimed_ntu - ntu_12) / ntu_12 > tol_rel:
        flags.append("CLAIMED_NTU_MISMATCH")

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "eps": round(eps, 6),
        "c_r": round(c_r, 6),
        "ntu_12": round(ntu_12, 6),
        "ntu_cf": round(ntu_cf, 6),
        "f_t_from_ntu": round(f_t_from_ntu, 6),
        "ua_ntu_w_per_k": round(ua_ntu, 4),
        "equiv_rel_err": equiv_rel_err,
    }


# ---------------------------------------------------------------------------
# Axis 3: PACE — Anytime-Valid Acceptance Tests (arXiv:2606.08106v1)
# ---------------------------------------------------------------------------

def pace_betting_commit_gate(
    discordant_outcomes: Sequence[int],
    alpha: float = 0.05,
    lam: float = 0.5,
    claimed_commit: Optional[bool] = None,
) -> Dict[str, Any]:
    """PACE paired anytime-valid betting e-process (arXiv:2606.08106v1, Eq. 2 & Alg. 1)."""
    if not (0.0 < alpha < 1.0) or not (0.0 < lam < 1.0):
        return {"status": "FAIL", "flags": ["INVALID_PACE_PARAMS"]}

    log_thresh = -math.log(alpha)
    log_win = math.log(1.0 + lam)
    log_loss = math.log(1.0 - lam)

    wins = 0
    losses = 0
    log_wealth = 0.0
    peak_log_wealth = 0.0
    commit_step: Optional[int] = None

    for idx, w in enumerate(discordant_outcomes, start=1):
        if w not in (0, 1):
            return {"status": "FAIL", "flags": ["INVALID_DISCORDANT_OUTCOME"]}
        if w == 1:
            wins += 1
            log_wealth += log_win
        else:
            losses += 1
            log_wealth += log_loss
        if log_wealth > peak_log_wealth:
            peak_log_wealth = log_wealth
        if commit_step is None and log_wealth >= log_thresh - 1e-12:
            commit_step = idx

    decision = "COMMIT" if commit_step is not None else "REJECT"
    greedy_would_commit = wins > losses
    flags: List[str] = []
    if claimed_commit is not None:
        if claimed_commit and decision != "COMMIT":
            flags.append("GREEDY_FALSE_COMMIT_BLOCKED_BY_PACE")
        elif (not claimed_commit) and decision == "COMMIT":
            flags.append("MISSED_VALID_PACE_COMMIT")

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "decision": decision,
        "commit_step": commit_step,
        "wins": wins,
        "losses": losses,
        "log_wealth": round(log_wealth, 6),
        "wealth": round(math.exp(min(log_wealth, 700.0)), 6),
        "peak_wealth": round(math.exp(min(peak_log_wealth, 700.0)), 6),
        "log_threshold": round(log_thresh, 6),
        "threshold": round(1.0 / alpha, 6),
        "greedy_would_commit": greedy_would_commit,
    }


def pace_futility_guard(
    wins: int,
    losses: int,
    remaining_budget: int,
    alpha: float = 0.05,
    lam: float = 0.5,
    claimed_action: Optional[str] = None,
) -> Dict[str, Any]:
    """PACE zero-power-loss futility early-stop & pre-flight d_min feasibility guard."""
    if wins < 0 or losses < 0 or remaining_budget < 0 or not (0.0 < alpha < 1.0) or not (0.0 < lam < 1.0):
        return {"status": "FAIL", "flags": ["INVALID_FUTILITY_PARAMS"]}

    log_thresh = -math.log(alpha)
    log_win = math.log(1.0 + lam)
    log_loss = math.log(1.0 - lam)

    d_min = math.ceil(log_thresh / log_win)
    log_wealth = wins * log_win + losses * log_loss
    log_wealth_max = log_wealth + remaining_budget * log_win

    if log_wealth >= log_thresh - 1e-12:
        w_need = 0
        action = "COMMIT_NOW"
    else:
        w_need = max(0, math.ceil((log_thresh - log_wealth - 1e-12) / log_win))
        action = "REJECT_FUTILITY" if remaining_budget < w_need else "CONTINUE"

    flags: List[str] = []
    if wins == 0 and losses == 0 and remaining_budget < d_min:
        flags.append("UNDERPOWERED_EVAL_POOL_BELOW_D_MIN")
    if claimed_action is not None and claimed_action != action:
        flags.append("FUTILITY_ACTION_MISMATCH")

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "action": action,
        "d_min": d_min,
        "w_need": w_need,
        "log_wealth": round(log_wealth, 6),
        "wealth": round(math.exp(min(log_wealth, 700.0)), 6),
        "log_wealth_max": round(log_wealth_max, 6),
        "wealth_max": round(math.exp(min(log_wealth_max, 700.0)), 6),
    }


# ---------------------------------------------------------------------------
# Unified Wave 138 Dispatcher
# ---------------------------------------------------------------------------

def run_wave138_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Run all applicable Wave 138 (v10.125) guards on a structured payload."""
    results: Dict[str, Any] = {}
    if "asce722_snow_load" in payload:
        results["asce722_snow_load"] = asce722_snow_load_guard(**payload["asce722_snow_load"])
    if "asce722_snow_drift" in payload:
        results["asce722_snow_drift"] = asce722_snow_drift_guard(**payload["asce722_snow_drift"])
    if "tema_lmtd_ft" in payload:
        results["tema_lmtd_ft"] = tema_lmtd_ft_guard(**payload["tema_lmtd_ft"])
    if "tema_eps_ntu" in payload:
        results["tema_eps_ntu"] = tema_eps_ntu_equivalence_guard(**payload["tema_eps_ntu"])
    if "pace_betting" in payload:
        results["pace_betting"] = pace_betting_commit_gate(**payload["pace_betting"])
    if "pace_futility" in payload:
        results["pace_futility"] = pace_futility_guard(**payload["pace_futility"])

    all_pass = all(r.get("status") == "PASS" for r in results.values())
    return {
        "wave": 138,
        "version": "v10.125",
        "overall_status": "PASS" if (results and all_pass) else "FAIL",
        "guards_run": len(results),
        "results": results,
    }


# ---------------------------------------------------------------------------
# 12 Deterministic Selftests
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    # 1. ASCE 7-22 Benchmark 1 PASS (RC III, p_g=140, C_e=1.0, C_t=1.10)
    r1 = asce722_snow_load_guard(
        p_g_psf=140.0, c_e=1.0, c_t=1.10, risk_category=3,
        claimed_p_f_psf=107.80, claimed_governing_uniform_psf=107.80,
        claimed_lrfd_factor=1.0, claimed_asd_factor=0.7,
    )
    assert r1["status"] == "PASS" and abs(r1["p_f_psf"] - 107.80) < 1e-2, r1

    # 2. ASCE 7-22 Benchmark 1 FAIL (double-counted I_s=1.1 + stale 1.6S LRFD)
    r2 = asce722_snow_load_guard(
        p_g_psf=140.0, c_e=1.0, c_t=1.10, risk_category=3,
        claimed_p_f_psf=118.58, claimed_lrfd_factor=1.6,
    )
    assert r2["status"] == "FAIL", r2
    assert "DOUBLE_COUNTED_IS_OR_OVERSTATED_PF" in r2["flags"], r2
    assert "STALE_ASCE716_LRFD_FACTOR_NOT_1_0S" in r2["flags"], r2

    # 3. ASCE 7-22 Benchmark 2 PASS vs FAIL (low-slope p_g=25 <= 30, +8 psf ROS + p_m)
    r3_pass = asce722_snow_load_guard(
        p_g_psf=25.0, c_e=0.9, c_t=1.08, risk_category=2,
        roof_slope_deg=0.597, eave_to_ridge_w_ft=40.0,
        claimed_governing_uniform_psf=25.01,
    )
    assert r3_pass["status"] == "PASS" and r3_pass["ros_applies"] and r3_pass["ros_psf"] == 8.0, r3_pass
    r3_fail = asce722_snow_load_guard(
        p_g_psf=25.0, c_e=0.9, c_t=1.08, risk_category=2,
        roof_slope_deg=0.597, eave_to_ridge_w_ft=40.0,
        claimed_governing_uniform_psf=17.01,
    )
    assert r3_fail["status"] == "FAIL" and "OMITTED_ROS_AND_OR_PM_UNDERDESIGN" in r3_fail["flags"], r3_fail

    # 4. ASCE 7-22 Drift PASS (p_g=140 -> gamma capped 30 pcf, truncated drift = 132.20, total = 240.0)
    r4 = asce722_snow_drift_guard(
        p_g_psf=140.0, p_s_psf=107.80, h_r_ft=8.0, l_u_ft=120.0, w_2=0.55, l_l_ft=50.0,
        claimed_gamma_pcf=30.0, claimed_p_d_leeward_psf=132.20, claimed_total_peak_psf=240.0,
    )
    assert r4["status"] == "PASS" and r4["gamma_capped"] and r4["leeward_truncated"], r4
    assert abs(r4["leeward_width_ft"] - 27.24) < 0.05, r4
    assert r4["windward"] is not None and abs(r4["windward"]["p_d_psf"] - 90.73) < 0.1, r4

    # 5. ASCE 7-22 Drift FAIL (uncapped gamma=32.20 pcf + omitted drift)
    r5 = asce722_snow_drift_guard(
        p_g_psf=140.0, p_s_psf=107.80, h_r_ft=8.0, l_u_ft=120.0, w_2=0.55,
        claimed_gamma_pcf=32.20, claimed_p_d_leeward_psf=0.0, claimed_total_peak_psf=107.80,
    )
    assert r5["status"] == "FAIL", r5
    assert "OMITTED_30_PCF_SNOW_DENSITY_CAP" in r5["flags"], r5
    assert "OMITTED_LEEWARD_DRIFT_SURCHARGE" in r5["flags"], r5

    # 6. TEMA Benchmark A PASS (1-shell 1-2, F_t=0.975821, UA=6091.88 W/K)
    r6 = tema_lmtd_ft_guard(
        t_h_in=150.0, t_h_out=100.0, t_c_in=30.0, t_c_out=50.0, q_watts=500000.0,
        n_shells=1, f_t_floor=0.80, claimed_f_t=0.975821, claimed_ua_w_per_k=6091.88,
    )
    assert r6["status"] == "PASS" and abs(r6["f_t"] - 0.975821) < 1e-4, r6

    # 7. TEMA Benchmark B FAIL (N=1 singularity at 20 K cross) -> PASS (N=2 shells, F_t=0.871003)
    r7_fail = tema_lmtd_ft_guard(
        t_h_in=120.0, t_h_out=70.0, t_c_in=40.0, t_c_out=90.0, q_watts=500000.0, n_shells=1,
    )
    assert r7_fail["status"] == "FAIL" and "SINGLE_SHELL_TEMPERATURE_CROSS_SINGULARITY" in r7_fail["flags"], r7_fail
    r7_pass = tema_lmtd_ft_guard(
        t_h_in=120.0, t_h_out=70.0, t_c_in=40.0, t_c_out=90.0, q_watts=500000.0,
        n_shells=2, f_t_floor=0.80, claimed_f_t=0.871003, claimed_ua_w_per_k=19135.02,
    )
    assert r7_pass["status"] == "PASS" and abs(r7_pass["f_t"] - 0.871003) < 1e-4, r7_pass

    # 8. TEMA Naive F_t=1.0 trap caught on N=2 shell benchmark
    r8 = tema_lmtd_ft_guard(
        t_h_in=120.0, t_h_out=70.0, t_c_in=40.0, t_c_out=90.0, q_watts=500000.0,
        n_shells=2, claimed_f_t=1.0, claimed_ua_w_per_k=16666.67,
    )
    assert r8["status"] == "FAIL", r8
    assert "OMITTED_FT_CORRECTION_FACTOR" in r8["flags"], r8
    assert "UA_UNDERDESIGN_OMITTED_FT" in r8["flags"], r8

    # 9. TEMA eps-NTU <-> LMTD F_t exact equivalence PASS (Benchmark A)
    r9 = tema_eps_ntu_equivalence_guard(
        t_h_in=150.0, t_h_out=100.0, t_c_in=30.0, t_c_out=50.0, q_watts=500000.0,
        claimed_ntu=0.609188,
    )
    assert r9["status"] == "PASS" and r9["equiv_rel_err"] < 1e-6, r9
    assert abs(r9["f_t_from_ntu"] - 0.975821) < 1e-4, r9

    # 10. PACE Betting Commit Gate PASS (10W/1L -> COMMIT at pair 11, E=28.83252) & FAIL (6W/4L greedy trap)
    r10_pass = pace_betting_commit_gate([1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 1], alpha=0.05, lam=0.5, claimed_commit=True)
    assert r10_pass["status"] == "PASS" and r10_pass["decision"] == "COMMIT" and r10_pass["commit_step"] == 11, r10_pass
    assert abs(r10_pass["wealth"] - 28.83252) < 1e-3, r10_pass
    r10_fail = pace_betting_commit_gate([1, 1, 0, 1, 0, 1, 1, 0, 1, 0], alpha=0.05, lam=0.5, claimed_commit=True)
    assert r10_fail["status"] == "FAIL" and r10_fail["decision"] == "REJECT", r10_fail
    assert "GREEDY_FALSE_COMMIT_BLOCKED_BY_PACE" in r10_fail["flags"], r10_fail

    # 11. PACE Futility Guard (CONTINUE vs REJECT_FUTILITY vs UNDERPOWERED_EVAL_POOL)
    r11_cont = pace_futility_guard(wins=4, losses=4, remaining_budget=12, alpha=0.05, lam=0.5, claimed_action="CONTINUE")
    assert r11_cont["status"] == "PASS" and r11_cont["w_need"] == 11, r11_cont
    r11_stop = pace_futility_guard(wins=2, losses=6, remaining_budget=12, alpha=0.05, lam=0.5, claimed_action="REJECT_FUTILITY")
    assert r11_stop["status"] == "PASS" and r11_stop["w_need"] == 16, r11_stop
    r11_under = pace_futility_guard(wins=0, losses=0, remaining_budget=6, alpha=0.05, lam=0.5)
    assert r11_under["status"] == "FAIL" and "UNDERPOWERED_EVAL_POOL_BELOW_D_MIN" in r11_under["flags"] and r11_under["d_min"] == 8, r11_under

    # 12. Unified Wave 138 Dispatcher PASS across all 6 guards
    r12 = run_wave138_guards({
        "asce722_snow_load": {"p_g_psf": 140.0, "c_e": 1.0, "c_t": 1.10, "risk_category": 3, "claimed_p_f_psf": 107.80},
        "asce722_snow_drift": {"p_g_psf": 140.0, "p_s_psf": 107.80, "h_r_ft": 8.0, "l_u_ft": 120.0, "w_2": 0.55},
        "tema_lmtd_ft": {"t_h_in": 150.0, "t_h_out": 100.0, "t_c_in": 30.0, "t_c_out": 50.0, "q_watts": 500000.0},
        "tema_eps_ntu": {"t_h_in": 150.0, "t_h_out": 100.0, "t_c_in": 30.0, "t_c_out": 50.0, "q_watts": 500000.0},
        "pace_betting": {"discordant_outcomes": [1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 1]},
        "pace_futility": {"wins": 2, "losses": 6, "remaining_budget": 12},
    })
    assert r12["overall_status"] == "PASS" and r12["guards_run"] == 6, r12
    print("WAVE138_SELFTESTS_PASS: 12/12")


if __name__ == "__main__":
    _run_selftests()
