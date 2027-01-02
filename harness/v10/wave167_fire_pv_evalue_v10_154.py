"""APEX-HERMES v10.154 (Wave 167) — Deterministic Engineering & Agent-Control Guards.

Pure Python 3 stdlib deterministic verifiers covering:
  1. NFPA 13 Metric Sprinkler Hydraulics (Hazen-Williams, Elevation Loss, K-Factor, Velocity)
  2. NFPA 92 Axisymmetric Smoke Plume & Volumetric Exhaust Sizing
  3. Solar PV String Voltage Window (NEC 690.7 / NOCT), ILR, Two-Way DC Drop & IEC 61724 PR
  4. Off-Grid / Microgrid Battery Bank Sizing (Ah, Nameplate vs Usable kWh, 48V Bus Drop)
  5. Cost-Optimal Adaptive Generation Depth & Efficiency-Loss Bound (Bielakova, arXiv:2612.17256v1)
  6. Anytime-Valid aGRAPA E-Process & Ville Stopping Rule + Variance Component Estimators

Zero external dependencies; safe for Kaggle Stage 2 offline execution.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence


def _rel_err(claimed: float, exact: float) -> float:
    denom = abs(exact) if abs(exact) > 1e-12 else 1.0
    return abs(claimed - exact) / denom


def verify_nfpa13_sprinkler_hydraulics(
    flow_lpm: float,
    internal_d_mm: float,
    c_factor: float = 120.0,
    length_m: float = 1.0,
    delta_z_m: float = 0.0,
    p_term_bar: float = 0.0,
    density_mm_min: Optional[float] = None,
    coverage_area_m2: Optional[float] = None,
    k_metric: float = 80.0,
    claimed_pm_bar_m: Optional[float] = None,
    claimed_p_total_bar: Optional[float] = None,
    claimed_q_head_lpm: Optional[float] = None,
    claimed_p_head_bar: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify NFPA 13 SI Hazen-Williams pipe loss, elevation loss, velocity & sprinkler K-factor."""
    if flow_lpm <= 0 or internal_d_mm <= 0 or c_factor <= 0 or length_m < 0 or k_metric <= 0:
        raise ValueError("Invalid NFPA 13 hydraulic parameters.")

    pm_bar_m = (6.05e5 * (flow_lpm ** 1.85)) / ((c_factor ** 1.85) * (internal_d_mm ** 4.87))
    dp_fric_bar = pm_bar_m * length_m
    dp_elev_bar = 0.0981 * delta_z_m
    p_total_bar = p_term_bar + dp_fric_bar + dp_elev_bar
    velocity_m_s = (flow_lpm / 60000.0) / (math.pi * ((internal_d_mm / 1000.0) ** 2) / 4.0)

    q_head_req: Optional[float] = None
    p_head_req: Optional[float] = None
    if density_mm_min is not None and coverage_area_m2 is not None:
        q_head_req = density_mm_min * coverage_area_m2
        p_head_req = max(0.5, (q_head_req / k_metric) ** 2)

    passed = True
    traps: List[str] = []

    if claimed_pm_bar_m is not None and _rel_err(claimed_pm_bar_m, pm_bar_m) > rel_tol:
        passed = False
        pm_lps = (6.05e5 * ((flow_lpm / 60.0) ** 1.85)) / ((c_factor ** 1.85) * (internal_d_mm ** 4.87))
        pm_d4 = (6.05e5 * (flow_lpm ** 1.85)) / ((c_factor ** 1.85) * (internal_d_mm ** 4.0))
        pm_wet120 = (6.05e5 * (flow_lpm ** 1.85)) / ((120.0 ** 1.85) * (internal_d_mm ** 4.87))
        if _rel_err(claimed_pm_bar_m, pm_lps) <= 0.05:
            traps.append("CONFUSED_LPS_WITH_LPM_IN_HAZEN_WILLIAMS")
        elif _rel_err(claimed_pm_bar_m, pm_d4) <= 0.05:
            traps.append("USED_D4_INSTEAD_OF_D4_87")
        elif abs(c_factor - 100.0) < 1e-6 and _rel_err(claimed_pm_bar_m, pm_wet120) <= 0.02:
            traps.append("USED_WET_C120_ON_DRY_STEEL_SYSTEM")
        else:
            traps.append("HAZEN_WILLIAMS_LOSS_MISMATCH")

    if claimed_p_total_bar is not None and _rel_err(claimed_p_total_bar, p_total_bar) > rel_tol:
        passed = False
        traps.append("TOTAL_PRESSURE_MISMATCH")

    if claimed_q_head_lpm is not None and p_head_req is not None:
        q_us_k = 5.6 * math.sqrt(p_head_req)
        if _rel_err(claimed_q_head_lpm, q_head_req) > rel_tol:
            passed = False
            if _rel_err(claimed_q_head_lpm, q_us_k) <= 0.03:
                traps.append("USED_US_K56_WITH_BAR_INSTEAD_OF_METRIC_K80")
            else:
                traps.append("HEAD_FLOW_MISMATCH")

    if claimed_p_head_bar is not None and p_head_req is not None:
        if _rel_err(claimed_p_head_bar, p_head_req) > rel_tol:
            passed = False
            p_us_k = (q_head_req / 5.6) ** 2
            if _rel_err(claimed_p_head_bar, p_us_k) <= 0.03:
                traps.append("USED_US_K56_WITH_BAR_INSTEAD_OF_METRIC_K80")
            else:
                traps.append("HEAD_PRESSURE_MISMATCH")

    return {
        "pass": passed,
        "pm_bar_m": round(pm_bar_m, 6),
        "dp_fric_bar": round(dp_fric_bar, 4),
        "dp_elev_bar": round(dp_elev_bar, 4),
        "p_total_bar": round(p_total_bar, 4),
        "velocity_m_s": round(velocity_m_s, 4),
        "q_head_req_lpm": round(q_head_req, 4) if q_head_req is not None else None,
        "p_head_req_bar": round(p_head_req, 4) if p_head_req is not None else None,
        "traps": traps,
    }


def verify_nfpa92_smoke_plume(
    q_total_kw: float,
    z_m: float,
    t0_c: float = 20.0,
    convective_frac: float = 0.70,
    cp_kj_kg_k: float = 1.005,
    claimed_m_kg_s: Optional[float] = None,
    claimed_v_m3_s: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify NFPA 92 axisymmetric smoke plume mass flow, temperature rise, density & exhaust volume."""
    if q_total_kw <= 0 or z_m <= 0 or not (0 < convective_frac <= 1.0):
        raise ValueError("Invalid NFPA 92 smoke plume parameters.")

    qc = convective_frac * q_total_kw
    z_l = 0.166 * (qc ** 0.4)
    if z_m >= z_l:
        regime = "ABOVE_FLAME"
        m_kg_s = 0.071 * (qc ** (1.0 / 3.0)) * (z_m ** (5.0 / 3.0)) + 0.0018 * qc
    else:
        regime = "WITHIN_FLAME"
        m_kg_s = 0.032 * (qc ** 0.6) * z_m

    delta_t_k = qc / (m_kg_s * cp_kj_kg_k)
    t_s_k = (t0_c + 273.15) + delta_t_k
    rho_s = 353.0 / t_s_k
    v_m3_s = m_kg_s / rho_s

    passed = True
    traps: List[str] = []

    if claimed_m_kg_s is not None and _rel_err(claimed_m_kg_s, m_kg_s) > rel_tol:
        passed = False
        m_no_07 = (
            0.071 * (q_total_kw ** (1.0 / 3.0)) * (z_m ** (5.0 / 3.0)) + 0.0018 * q_total_kw
            if z_m >= 0.166 * (q_total_kw ** 0.4)
            else 0.032 * (q_total_kw ** 0.6) * z_m
        )
        if _rel_err(claimed_m_kg_s, m_no_07) <= 0.02:
            traps.append("OMITTED_0_7_CONVECTIVE_FRACTION")
        else:
            traps.append("MASS_FLOW_MISMATCH")

    if claimed_v_m3_s is not None and _rel_err(claimed_v_m3_s, v_m3_s) > rel_tol:
        passed = False
        v_ambient = m_kg_s / 1.2
        if _rel_err(claimed_v_m3_s, v_ambient) <= 0.02:
            traps.append("USED_AMBIENT_DENSITY_INSTEAD_OF_HOT_SMOKE_RHO_S")
        else:
            traps.append("VOLUMETRIC_EXHAUST_MISMATCH")

    return {
        "pass": passed,
        "regime": regime,
        "q_c_kw": round(qc, 4),
        "z_l_m": round(z_l, 4),
        "m_kg_s": round(m_kg_s, 4),
        "delta_t_k": round(delta_t_k, 4),
        "t_s_k": round(t_s_k, 4),
        "rho_s_kg_m3": round(rho_s, 4),
        "v_m3_s": round(v_m3_s, 4),
        "traps": traps,
    }


def verify_pv_string_dc_and_pr(
    v_oc_stc: float,
    v_mp_stc: float,
    p_mod_wp: float,
    beta_voc_per_c: float,
    beta_vmp_per_c: float,
    noct_c: float,
    t_min_c: float,
    t_amb_max_c: float,
    g_w_m2: float,
    v_inv_max: float,
    v_mppt_min: float,
    n_s: int,
    n_p: int = 1,
    p_ac_rated_kw: Optional[float] = None,
    # Optional DC cable drop
    i_dc_a: Optional[float] = None,
    cable_len_oneway_m: Optional[float] = None,
    cable_area_mm2: Optional[float] = None,
    t_cond_c: float = 70.0,
    # Optional IEC 61724 PR
    e_ac_kwh: Optional[float] = None,
    h_poa_kwh_m2: Optional[float] = None,
    claimed_voc_max_v: Optional[float] = None,
    claimed_vmp_min_v: Optional[float] = None,
    claimed_dv_v: Optional[float] = None,
    claimed_pr: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify PV string cold Voc / hot Vmp window, ILR, two-way DC cable drop & IEC 61724 PR."""
    if beta_voc_per_c >= 0 or beta_vmp_per_c >= 0:
        raise ValueError("PV voltage temperature coefficients beta_voc and beta_vmp must be negative.")

    v_oc_mod_max = v_oc_stc * (1.0 + beta_voc_per_c * (t_min_c - 25.0))
    n_s_max = math.floor(v_inv_max / v_oc_mod_max)
    v_oc_str_max = n_s * v_oc_mod_max

    t_cell_max = t_amb_max_c + ((noct_c - 20.0) / 800.0) * g_w_m2
    v_mp_mod_min = v_mp_stc * (1.0 + beta_vmp_per_c * (t_cell_max - 25.0))
    n_s_min = math.ceil(v_mppt_min / v_mp_mod_min)
    v_mp_str_min = n_s * v_mp_mod_min
    v_mp_str_stc = n_s * v_mp_stc

    p_dc_kwp = (n_s * n_p * p_mod_wp) / 1000.0
    ilr = (p_dc_kwp / p_ac_rated_kw) if p_ac_rated_kw and p_ac_rated_kw > 0 else None

    dv_v: Optional[float] = None
    dv_pct: Optional[float] = None
    if None not in (i_dc_a, cable_len_oneway_m, cable_area_mm2):
        rho_t = 0.01724 * (1.0 + 0.00393 * (t_cond_c - 20.0))
        dv_v = (2.0 * i_dc_a * cable_len_oneway_m * rho_t) / cable_area_mm2
        dv_pct = 100.0 * dv_v / v_mp_str_stc

    pr: Optional[float] = None
    if e_ac_kwh is not None and h_poa_kwh_m2 is not None and p_dc_kwp > 0 and h_poa_kwh_m2 > 0:
        y_f = e_ac_kwh / p_dc_kwp
        y_r = h_poa_kwh_m2 / 1.0
        pr = y_f / y_r

    passed = (n_s_min <= n_s <= n_s_max)
    traps: List[str] = []
    if not passed:
        traps.append("STRING_LENGTH_OUTSIDE_INVERTER_WINDOW")

    if claimed_voc_max_v is not None and _rel_err(claimed_voc_max_v, v_oc_str_max) > rel_tol:
        passed = False
        voc_wrong_sign = n_s * v_oc_stc * (1.0 - beta_voc_per_c * (t_min_c - 25.0))
        if _rel_err(claimed_voc_max_v, voc_wrong_sign) <= 0.02:
            traps.append("SIGN_ERROR_ON_BETA_VOC_COLD")
        else:
            traps.append("VOC_MAX_MISMATCH")

    if claimed_vmp_min_v is not None and _rel_err(claimed_vmp_min_v, v_mp_str_min) > rel_tol:
        passed = False
        vmp_tamb = n_s * v_mp_stc * (1.0 + beta_vmp_per_c * (t_amb_max_c - 25.0))
        if _rel_err(claimed_vmp_min_v, vmp_tamb) <= 0.02:
            traps.append("USED_TAMB_INSTEAD_OF_TCELL_IN_VMP_MIN")
        else:
            traps.append("VMP_MIN_MISMATCH")

    if claimed_dv_v is not None and dv_v is not None and _rel_err(claimed_dv_v, dv_v) > rel_tol:
        passed = False
        if _rel_err(claimed_dv_v, dv_v / 2.0) <= 0.02:
            traps.append("MISSING_FACTOR_OF_2_IN_DC_LOOP")
        else:
            traps.append("DC_VOLTAGE_DROP_MISMATCH")

    if claimed_pr is not None and pr is not None and _rel_err(claimed_pr, pr) > rel_tol:
        passed = False
        traps.append("PR_MISMATCH")

    return {
        "pass": passed,
        "n_s_min": n_s_min,
        "n_s_max": n_s_max,
        "v_oc_str_max_v": round(v_oc_str_max, 4),
        "t_cell_max_c": round(t_cell_max, 4),
        "v_mp_str_min_v": round(v_mp_str_min, 4),
        "p_dc_kwp": round(p_dc_kwp, 4),
        "ilr": round(ilr, 4) if ilr is not None else None,
        "dv_v": round(dv_v, 4) if dv_v is not None else None,
        "dv_pct": round(dv_pct, 4) if dv_pct is not None else None,
        "pr": round(pr, 4) if pr is not None else None,
        "traps": traps,
    }


def verify_battery_bank_sizing(
    e_daily_wh: float,
    d_aut_days: float,
    v_sys_v: float,
    dod: float,
    eta_inv: float,
    eta_batt: float,
    claimed_c_ah: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify off-grid / microgrid battery bank Ah, nameplate kWh & usable energy."""
    if any(x <= 0 for x in (e_daily_wh, d_aut_days, v_sys_v)) or not (0 < dod <= 1 and 0 < eta_inv <= 1 and 0 < eta_batt <= 1):
        raise ValueError("Invalid battery bank sizing parameters.")

    c_ah = (e_daily_wh * d_aut_days) / (v_sys_v * dod * eta_inv * eta_batt)
    e_nameplate_kwh = (c_ah * v_sys_v) / 1000.0
    e_usable_dc_kwh = e_nameplate_kwh * dod
    e_usable_ac_kwh = (e_daily_wh * d_aut_days) / 1000.0

    passed = True
    traps: List[str] = []
    if claimed_c_ah is not None and _rel_err(claimed_c_ah, c_ah) > rel_tol:
        passed = False
        c_no_factors = (e_daily_wh * d_aut_days) / v_sys_v
        c_no_eta = (e_daily_wh * d_aut_days) / (v_sys_v * dod)
        if _rel_err(claimed_c_ah, c_no_factors) <= 0.02:
            traps.append("OMITTED_DOD_AND_EFFICIENCIES")
        elif _rel_err(claimed_c_ah, c_no_eta) <= 0.02:
            traps.append("OMITTED_INVERTER_AND_BATTERY_EFFICIENCY")
        else:
            traps.append("BATTERY_AH_MISMATCH")

    return {
        "pass": passed,
        "c_ah": round(c_ah, 4),
        "e_nameplate_kwh": round(e_nameplate_kwh, 4),
        "e_usable_dc_kwh": round(e_usable_dc_kwh, 4),
        "e_usable_ac_kwh": round(e_usable_ac_kwh, 4),
        "traps": traps,
    }


def compute_adaptive_generation_depth(
    tau2: float,
    sigma2: float,
    c0_over_c1: float,
    delta: float = 0.0,
) -> Dict[str, Any]:
    """Compute cost-optimal generation depth J_general*, J_EA* & efficiency-loss bound (Bielakova, arXiv:2612.17256v1)."""
    if tau2 <= 0 or sigma2 <= 0 or c0_over_c1 <= 0 or delta < 0:
        raise ValueError("Invalid parameters for adaptive generation depth.")

    j_general = math.sqrt(c0_over_c1 * (sigma2 / tau2))
    j_ea = math.sqrt(c0_over_c1 * (sigma2 / (tau2 + delta * delta)))

    tau = math.sqrt(tau2)
    sigma = math.sqrt(sigma2)
    s = delta / tau
    d = math.sqrt(1.0 + s * s)
    u = (1.0 / math.sqrt(c0_over_c1)) * (sigma / tau)

    f_ea_norm = tau2 * ((d + u) ** 2)
    f_gen_norm = tau2 * (1.0 + u) * (d * d + u)
    l_exact = 1.0 - (f_ea_norm / f_gen_norm)
    l_bound = ((d - 1.0) / (d + 1.0)) ** 2

    return {
        "j_general_star": round(j_general, 6),
        "j_ea_star": round(j_ea, 6),
        "f_ea_over_c0": round(f_ea_norm, 6),
        "f_gen_over_c0": round(f_gen_norm, 6),
        "l_exact": round(l_exact, 6),
        "l_bound": round(l_bound, 6),
    }


def evaluate_agrapa_eprocess(
    y_stream: Sequence[float],
    lambdas: Sequence[float],
    delta_0: float = 0.0,
    alpha: float = 0.05,
    eps: float = 0.001,
) -> Dict[str, Any]:
    """Evaluate anytime-valid task-level e-process & Ville stopping rule (arXiv:2612.17256v1 Eq. 2)."""
    if len(y_stream) != len(lambdas) or not y_stream or not (0.0 < alpha < 1.0):
        raise ValueError("Invalid e-process stream inputs.")

    upper_clip = (1.0 - eps) / (1.0 + delta_0)
    threshold = 1.0 / alpha
    e_val = 1.0
    e_trajectory: List[float] = []
    stop_step: Optional[int] = None

    for idx, (y_g, lam_raw) in enumerate(zip(y_stream, lambdas), start=1):
        lam_g = max(0.0, min(upper_clip, float(lam_raw)))
        factor = 1.0 + lam_g * (float(y_g) - delta_0)
        e_val *= factor
        e_trajectory.append(round(e_val, 6))
        if stop_step is None and e_val >= threshold:
            stop_step = idx

    return {
        "stopped": stop_step is not None,
        "stop_step": stop_step,
        "threshold": round(threshold, 6),
        "final_e_value": round(e_val, 6),
        "e_trajectory": e_trajectory,
    }


def compute_agrapa_bet_and_variance(
    tasks: Optional[Sequence[Sequence[float]]] = None,
    delta_hat_prev: Optional[float] = None,
    tau2_hat: Optional[float] = None,
    sigma2_hat: Optional[float] = None,
    j_g: int = 1,
    gamma_g: float = 0.002,
    delta_0: float = 0.0,
    eps: float = 0.001,
    y_g: Optional[float] = None,
) -> Dict[str, Any]:
    """Compute within/between-task variance components & clipped aGRAPA bet (arXiv:2612.17256v1 Eq. 3)."""
    out: Dict[str, Any] = {}
    if tasks is not None:
        n = len(tasks)
        if n < 2:
            raise ValueError("Need at least 2 completed tasks for variance components.")
        means = [sum(t) / len(t) for t in tasks]
        ss_within = sum(sum((x - m) ** 2 for x in t) for t, m in zip(tasks, means))
        df_within = sum(len(t) - 1 for t in tasks)
        s2 = max(1e-10, ss_within / df_within)
        y_bar = sum(means) / n
        var_y = sum((m - y_bar) ** 2 for m in means) / (n - 1)
        mean_inv_j = sum(1.0 / len(t) for t in tasks) / n
        t2 = max(1e-10, var_y - s2 * mean_inv_j)
        out["task_means"] = [round(m, 6) for m in means]
        out["sigma2_hat"] = round(s2, 6)
        out["tau2_hat"] = round(t2, 6)
        out["rho_hat"] = round(t2 / (t2 + s2), 6)
        if sigma2_hat is None:
            sigma2_hat = s2
        if tau2_hat is None:
            tau2_hat = t2

    if None not in (delta_hat_prev, tau2_hat, sigma2_hat):
        delta_pos = max(float(delta_hat_prev) - delta_0, 0.0)
        v_j = float(tau2_hat) + float(sigma2_hat) / float(j_g)
        raw_lam = delta_pos / (v_j + delta_pos * delta_pos + gamma_g)
        upper = (1.0 - eps) / (1.0 + delta_0)
        lam_g = max(0.0, min(upper, raw_lam))
        out["v_j"] = round(v_j, 6)
        out["raw_lambda"] = round(raw_lam, 6)
        out["lambda_g"] = round(lam_g, 6)
        if y_g is not None:
            out["e_factor"] = round(1.0 + lam_g * (y_g - delta_0), 6)

    return out


def run_wave167_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified dispatcher for Wave 167 (v10.154) deterministic guards."""
    results: Dict[str, Any] = {}
    if "nfpa13" in payload:
        results["nfpa13"] = verify_nfpa13_sprinkler_hydraulics(**payload["nfpa13"])
    if "nfpa92" in payload:
        results["nfpa92"] = verify_nfpa92_smoke_plume(**payload["nfpa92"])
    if "pv_string" in payload:
        results["pv_string"] = verify_pv_string_dc_and_pr(**payload["pv_string"])
    if "battery_bank" in payload:
        results["battery_bank"] = verify_battery_bank_sizing(**payload["battery_bank"])
    if "adaptive_depth" in payload:
        results["adaptive_depth"] = compute_adaptive_generation_depth(**payload["adaptive_depth"])
    if "agrapa_eprocess" in payload:
        results["agrapa_eprocess"] = evaluate_agrapa_eprocess(**payload["agrapa_eprocess"])
    if "agrapa_bet" in payload:
        results["agrapa_bet"] = compute_agrapa_bet_and_variance(**payload["agrapa_bet"])
    return results


def _run_selftests() -> None:
    # 1. NFPA 13 BM1 DN100 Feeder + OH2 Sprinkler PASS
    r1 = verify_nfpa13_sprinkler_hydraulics(
        flow_lpm=1500.0, internal_d_mm=102.3, c_factor=120.0, length_m=30.0,
        delta_z_m=12.0, p_term_bar=1.5, density_mm_min=8.1, coverage_area_m2=12.0,
        k_metric=80.0, claimed_pm_bar_m=0.010543, claimed_p_total_bar=2.9935,
        claimed_q_head_lpm=97.2, claimed_p_head_bar=1.4762,
    )
    assert r1["pass"] and abs(r1["p_total_bar"] - 2.9935) < 1e-3
    assert abs(r1["velocity_m_s"] - 3.0416) < 1e-3

    # 2. NFPA 13 Traps: L/s vs L/min & US K=5.6 with bar
    r2 = verify_nfpa13_sprinkler_hydraulics(
        flow_lpm=1500.0, internal_d_mm=102.3, c_factor=120.0,
        density_mm_min=8.1, coverage_area_m2=12.0, k_metric=80.0,
        claimed_pm_bar_m=0.00000541, claimed_p_head_bar=301.2704,
    )
    assert not r2["pass"]
    assert "CONFUSED_LPS_WITH_LPM_IN_HAZEN_WILLIAMS" in r2["traps"]
    assert "USED_US_K56_WITH_BAR_INSTEAD_OF_METRIC_K80" in r2["traps"]

    # 3. NFPA 92 BM2 5 MW Atrium Smoke Plume PASS (above-flame) & flame-zone cross-check
    r3 = verify_nfpa92_smoke_plume(
        q_total_kw=5000.0, z_m=15.0, t0_c=20.0,
        claimed_m_kg_s=104.6482, claimed_v_m3_s=96.7711,
    )
    assert r3["pass"] and r3["regime"] == "ABOVE_FLAME"
    assert abs(r3["rho_s_kg_m3"] - 1.0814) < 1e-3
    r3_low = verify_nfpa92_smoke_plume(q_total_kw=5000.0, z_m=3.0)
    assert r3_low["regime"] == "WITHIN_FLAME" and abs(r3_low["m_kg_s"] - 12.8443) < 1e-3

    # 4. NFPA 92 Traps: omitted 0.7 convective fraction & ambient density 1.2 kg/m^3
    r4 = verify_nfpa92_smoke_plume(
        q_total_kw=5000.0, z_m=15.0, claimed_m_kg_s=119.7645, claimed_v_m3_s=87.2068,
    )
    assert not r4["pass"]
    assert "OMITTED_0_7_CONVECTIVE_FRACTION" in r4["traps"]
    assert "USED_AMBIENT_DENSITY_INSTEAD_OF_HOT_SMOKE_RHO_S" in r4["traps"]

    # 5. PV String BM1 (17s x 2p 550Wp, 1000V inv, 70C DC drop, IEC 61724 PR) PASS
    r5 = verify_pv_string_dc_and_pr(
        v_oc_stc=49.6, v_mp_stc=41.6, p_mod_wp=550.0, beta_voc_per_c=-0.0028,
        beta_vmp_per_c=-0.0032, noct_c=45.0, t_min_c=-15.0, t_amb_max_c=40.0,
        g_w_m2=1000.0, v_inv_max=1000.0, v_mppt_min=200.0, n_s=17, n_p=2,
        p_ac_rated_kw=15.0, i_dc_a=13.22, cable_len_oneway_m=45.0, cable_area_mm2=6.0,
        t_cond_c=70.0, e_ac_kwh=29850.0, h_poa_kwh_m2=1980.0,
        claimed_voc_max_v=937.6384, claimed_vmp_min_v=602.5344,
        claimed_dv_v=4.0905, claimed_pr=0.8062,
    )
    assert r5["pass"] and r5["n_s_max"] == 18 and r5["n_s_min"] == 6
    assert abs(r5["ilr"] - 1.2467) < 1e-3

    # 6. PV Traps: sign error on beta_Voc, T_amb instead of T_cell, missing factor 2 in DC loop
    r6 = verify_pv_string_dc_and_pr(
        v_oc_stc=49.6, v_mp_stc=41.6, p_mod_wp=550.0, beta_voc_per_c=-0.0028,
        beta_vmp_per_c=-0.0032, noct_c=45.0, t_min_c=-15.0, t_amb_max_c=40.0,
        g_w_m2=1000.0, v_inv_max=1000.0, v_mppt_min=200.0, n_s=17,
        i_dc_a=13.22, cable_len_oneway_m=45.0, cable_area_mm2=6.0, t_cond_c=70.0,
        claimed_voc_max_v=748.7616, claimed_vmp_min_v=673.2544, claimed_dv_v=2.0452,
    )
    assert not r6["pass"]
    assert "SIGN_ERROR_ON_BETA_VOC_COLD" in r6["traps"]
    assert "USED_TAMB_INSTEAD_OF_TCELL_IN_VMP_MIN" in r6["traps"]
    assert "MISSING_FACTOR_OF_2_IN_DC_LOOP" in r6["traps"]

    # 7. Off-Grid Battery Bank BM2 PASS + Trap (omitted DoD & efficiencies)
    r7a = verify_battery_bank_sizing(
        e_daily_wh=12000.0, d_aut_days=3.0, v_sys_v=48.0, dod=0.80, eta_inv=0.94,
        eta_batt=0.95, claimed_c_ah=1049.8320,
    )
    assert r7a["pass"] and abs(r7a["e_nameplate_kwh"] - 50.3919) < 1e-3
    r7b = verify_battery_bank_sizing(
        e_daily_wh=12000.0, d_aut_days=3.0, v_sys_v=48.0, dod=0.80, eta_inv=0.94,
        eta_batt=0.95, claimed_c_ah=750.0,
    )
    assert not r7b["pass"] and "OMITTED_DOD_AND_EFFICIENCIES" in r7b["traps"]

    # 8. Bielakova TC1: Weak-signal adaptive generation depth & efficiency-loss bound
    r8 = compute_adaptive_generation_depth(
        tau2=0.11, sigma2=0.11, c0_over_c1=10.0, delta=0.25 * math.sqrt(0.11),
    )
    assert abs(r8["j_general_star"] - 3.162278) < 1e-5
    assert abs(r8["j_ea_star"] - 3.067860) < 1e-5
    assert abs(r8["l_exact"] - 0.000165) < 1e-5 and abs(r8["l_bound"] - 0.000230) < 1e-5

    # 9. Bielakova TC2: Strong-signal adaptive generation depth & loss bound
    r9 = compute_adaptive_generation_depth(
        tau2=0.11, sigma2=0.11, c0_over_c1=1.0, delta=2.0 * math.sqrt(0.11),
    )
    assert abs(r9["j_general_star"] - 1.0) < 1e-6
    assert abs(r9["j_ea_star"] - 0.447214) < 1e-5
    assert abs(r9["l_exact"] - 0.127322) < 1e-5 and abs(r9["l_bound"] - 0.145898) < 1e-5

    # 10. Bielakova TC3: Clipped aGRAPA bet (interior & upper-clipped)
    r10a = compute_agrapa_bet_and_variance(
        delta_hat_prev=0.15, tau2_hat=0.11, sigma2_hat=0.11, j_g=5, gamma_g=0.002, y_g=0.40,
    )
    assert abs(r10a["lambda_g"] - 0.958466) < 1e-5 and abs(r10a["e_factor"] - 1.383387) < 1e-5
    r10b = compute_agrapa_bet_and_variance(
        delta_hat_prev=0.50, tau2_hat=0.01, sigma2_hat=0.02, j_g=10, gamma_g=0.001, y_g=-1.0,
    )
    assert abs(r10b["lambda_g"] - 0.999) < 1e-6 and abs(r10b["e_factor"] - 0.001) < 1e-6

    # 11. Bielakova TC4a: Variance component estimators
    r11 = compute_agrapa_bet_and_variance(
        tasks=[[1, 1, 0, 1], [1, 0, 0, 1], [1, 1, 1, 1], [1, 1, 0, 1]],
    )
    assert abs(r11["sigma2_hat"] - 0.208333) < 1e-5 and r11["tau2_hat"] <= 1e-6

    # 12. Bielakova TC4b: 6-task Ville stopping rule (stops at step 5: E_5 = 20.9263 >= 20.0) + Dispatcher
    r12 = run_wave167_guards({
        "agrapa_eprocess": {
            "y_stream": [0.80, 0.90, 0.70, 0.85, 0.95, 0.75],
            "lambdas": [0.999] * 6,
            "alpha": 0.05,
        }
    })
    ep = r12["agrapa_eprocess"]
    assert ep["stopped"] is True and ep["stop_step"] == 5
    assert abs(ep["e_trajectory"][4] - 20.926300) < 1e-4

    print("WAVE167_SELFTESTS_PASS: 12/12")


if __name__ == "__main__":
    _run_selftests()
