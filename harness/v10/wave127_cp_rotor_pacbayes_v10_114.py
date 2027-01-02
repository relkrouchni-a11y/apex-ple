"""APEX-HERMES v10.114 — Wave 127 Deterministic Verification Guards.

Pure-Python stdlib guards covering three non-Kaggle axes:
1. Cathodic Protection & Underground Pipeline Corrosion (NACE SP0169 / ISO 15589-1, Dwight & Sunde, Faraday)
2. Rotating Machinery Dynamics & Balancing (ISO 21940-11:2016, API 617 8th ed. §4.8.2.9 / API 684)
3. Anytime-Valid PAC-Bayes-kl & Bhattacharyya Water-Filling (Li & Long, arXiv:2611.21241v2, NeurIPS 2026)
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple


def _rel_err(reported: Optional[float], exact: float) -> Optional[float]:
    if reported is None:
        return None
    if exact == 0.0:
        return abs(reported)
    return abs(reported - exact) / abs(exact)


# ---------------------------------------------------------------------------
# Guard 1: Dwight (1936) & Sunde (1949) CP Vertical Groundbed Resistance
# ---------------------------------------------------------------------------
def check_dwight_sunde_cp_groundbed(
    rho_ohm_m: float,
    length_l_m: float,
    diameter_d_m: float,
    n_anodes: int = 1,
    spacing_s_m: Optional[float] = None,
    reported_rv_ohm: Optional[float] = None,
    reported_rn_ohm: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify Dwight single-anode and Sunde parallel N-anode groundbed resistance."""
    if any(v <= 0.0 for v in (rho_ohm_m, length_l_m, diameter_d_m)) or n_anodes < 1:
        return {"ok": False, "guard": "dwight_sunde_cp_groundbed", "violations": ["invalid_nonpositive_input"]}
    if 8.0 * length_l_m / diameter_d_m <= math.e:
        return {"ok": False, "guard": "dwight_sunde_cp_groundbed", "violations": ["slenderness_L_over_d_too_small"]}
    if n_anodes > 1 and (spacing_s_m is None or spacing_s_m <= 0.0):
        return {"ok": False, "guard": "dwight_sunde_cp_groundbed", "violations": ["missing_anode_spacing"]}

    rv_ohm = (rho_ohm_m / (2.0 * math.pi * length_l_m)) * (math.log(8.0 * length_l_m / diameter_d_m) - 1.0)
    if n_anodes == 1:
        rn_ohm = rv_ohm
        interference_factor = 1.0
    else:
        sunde_term = (2.0 * length_l_m / spacing_s_m) * math.log(0.656 * n_anodes)
        rn_ohm = (rho_ohm_m / (2.0 * math.pi * n_anodes * length_l_m)) * (
            math.log(8.0 * length_l_m / diameter_d_m) - 1.0 + sunde_term
        )
        interference_factor = (n_anodes * rn_ohm) / rv_ohm

    violations: List[str] = []
    if reported_rv_ohm is not None and _rel_err(reported_rv_ohm, rv_ohm) > rel_tol:
        log10_trap = (rho_ohm_m / (2.0 * math.pi * length_l_m)) * (math.log10(8.0 * length_l_m / diameter_d_m) - 1.0)
        diam_in_4la_trap = (rho_ohm_m / (2.0 * math.pi * length_l_m)) * (math.log(4.0 * length_l_m / diameter_d_m) - 1.0)
        tag = "rv_mismatch"
        if _rel_err(reported_rv_ohm, log10_trap) <= 0.03:
            tag = "log10_instead_of_ln_trap"
        elif _rel_err(reported_rv_ohm, diam_in_4la_trap) <= 0.03:
            tag = "diameter_substituted_for_radius_trap"
        elif _rel_err(reported_rv_ohm, rv_ohm * 100.0) <= 0.03:
            tag = "ohm_cm_unit_100x_trap"
        violations.append(f"{tag}: reported={reported_rv_ohm:.4f} exact={rv_ohm:.4f}")

    if reported_rn_ohm is not None and _rel_err(reported_rn_ohm, rn_ohm) > rel_tol:
        ideal_parallel = rv_ohm / n_anodes
        tag = "rn_mismatch"
        if n_anodes > 1 and _rel_err(reported_rn_ohm, ideal_parallel) <= 0.03:
            tag = "omitted_sunde_mutual_interference_trap"
        violations.append(f"{tag}: reported={reported_rn_ohm:.4f} exact={rn_ohm:.4f}")

    return {
        "ok": len(violations) == 0,
        "guard": "dwight_sunde_cp_groundbed",
        "rv_ohm": rv_ohm,
        "rn_ohm": rn_ohm,
        "interference_factor": interference_factor,
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Guard 2: NACE SP0169 / ISO 15589-1 Anode Life & Polarized Potential IR-Drop
# ---------------------------------------------------------------------------
def check_nace_sp0169_anode_life_and_ir_drop(
    mass_w_kg: float,
    capacity_c_ah_per_kg: float,
    utilization_u: float,
    current_i_a: float,
    e_on_mv_cse: float,
    ir_drop_mv: float,
    criterion_mv_cse: float = -850.0,
    reported_life_yr: Optional[float] = None,
    reported_e_off_mv_cse: Optional[float] = None,
    reported_protected: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify Faraday anode life and NACE SP0169 instant-off polarized potential."""
    if any(v <= 0.0 for v in (mass_w_kg, capacity_c_ah_per_kg, utilization_u, current_i_a)) or utilization_u > 1.0:
        return {"ok": False, "guard": "nace_sp0169_anode_life_and_ir_drop", "violations": ["invalid_anode_input"]}
    if ir_drop_mv < 0.0:
        return {"ok": False, "guard": "nace_sp0169_anode_life_and_ir_drop", "violations": ["negative_ir_drop_magnitude"]}

    life_yr = (mass_w_kg * capacity_c_ah_per_kg * utilization_u) / (current_i_a * 8760.0)
    e_off_mv_cse = e_on_mv_cse + ir_drop_mv  # cathodic IR drop makes on-potential artificially more negative
    exact_protected = e_off_mv_cse <= criterion_mv_cse

    violations: List[str] = []
    if reported_life_yr is not None and _rel_err(reported_life_yr, life_yr) > rel_tol:
        no_u_life = (mass_w_kg * capacity_c_ah_per_kg) / (current_i_a * 8760.0)
        tag = "anode_life_mismatch"
        if utilization_u < 0.98 and _rel_err(reported_life_yr, no_u_life) <= 0.03:
            tag = "omitted_utilization_factor_u_trap"
        violations.append(f"{tag}: reported={reported_life_yr:.4f} exact={life_yr:.4f}")

    if reported_e_off_mv_cse is not None and abs(reported_e_off_mv_cse - e_off_mv_cse) > max(5.0, abs(e_off_mv_cse) * rel_tol):
        wrong_sign = e_on_mv_cse - ir_drop_mv
        tag = "e_off_mismatch"
        if abs(reported_e_off_mv_cse - e_on_mv_cse) <= 5.0 and ir_drop_mv > 10.0:
            tag = "ignored_ir_drop_on_potential_trap"
        elif abs(reported_e_off_mv_cse - wrong_sign) <= 5.0 and ir_drop_mv > 10.0:
            tag = "inverted_ir_drop_sign_trap"
        violations.append(f"{tag}: reported={reported_e_off_mv_cse:.1f} exact={e_off_mv_cse:.1f}")

    if reported_protected is not None and reported_protected != exact_protected:
        tag = "protection_verdict_mismatch"
        if reported_protected and (e_on_mv_cse <= criterion_mv_cse) and (e_off_mv_cse > criterion_mv_cse):
            tag = "ir_drop_false_pass_underprotected_trap"
        violations.append(f"{tag}: reported={reported_protected} exact={exact_protected} (E_off={e_off_mv_cse:.1f}mV)")

    return {
        "ok": len(violations) == 0,
        "guard": "nace_sp0169_anode_life_and_ir_drop",
        "life_yr": life_yr,
        "e_off_mv_cse": e_off_mv_cse,
        "exact_protected": exact_protected,
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Guard 3: ISO 21940-11:2016 Permissible Residual Unbalance & Centrifugal Force
# ---------------------------------------------------------------------------
def check_iso21940_rotor_unbalance(
    grade_g_mm_s: float,
    mass_m_kg: float,
    speed_n_rpm: float,
    n_planes: int = 2,
    plane_fraction: float = 0.5,
    reported_u_total_g_mm: Optional[float] = None,
    reported_u_plane_g_mm: Optional[float] = None,
    reported_force_total_n: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify ISO 21940-11 permissible unbalance, plane allocation, and centrifugal force."""
    if any(v <= 0.0 for v in (grade_g_mm_s, mass_m_kg, speed_n_rpm, plane_fraction)) or n_planes not in (1, 2):
        return {"ok": False, "guard": "iso21940_rotor_unbalance", "violations": ["invalid_rotor_input"]}

    omega_rad_s = (2.0 * math.pi * speed_n_rpm) / 60.0
    e_per_um = (grade_g_mm_s * 1000.0) / omega_rad_s
    u_total_g_mm = e_per_um * mass_m_kg
    u_plane_g_mm = u_total_g_mm if n_planes == 1 else u_total_g_mm * plane_fraction
    force_total_n = (u_total_g_mm * 1.0e-6) * (omega_rad_s ** 2)

    violations: List[str] = []
    if reported_u_total_g_mm is not None and _rel_err(reported_u_total_g_mm, u_total_g_mm) > rel_tol:
        rpm_as_omega_trap = (grade_g_mm_s * 1000.0 * mass_m_kg) / speed_n_rpm
        tag = "u_total_mismatch"
        if _rel_err(reported_u_total_g_mm, rpm_as_omega_trap) <= 0.03:
            tag = "rpm_substituted_for_rad_s_omega_trap"
        violations.append(f"{tag}: reported={reported_u_total_g_mm:.4f} exact={u_total_g_mm:.4f}")

    if reported_u_plane_g_mm is not None and _rel_err(reported_u_plane_g_mm, u_plane_g_mm) > rel_tol:
        tag = "u_plane_mismatch"
        if n_planes == 2 and _rel_err(reported_u_plane_g_mm, u_total_g_mm) <= 0.03:
            tag = "omitted_two_plane_split_2x_overtolerance_trap"
        violations.append(f"{tag}: reported={reported_u_plane_g_mm:.4f} exact={u_plane_g_mm:.4f}")

    if reported_force_total_n is not None and _rel_err(reported_force_total_n, force_total_n) > rel_tol:
        violations.append(f"centrifugal_force_mismatch: reported={reported_force_total_n:.4f} exact={force_total_n:.4f}")

    return {
        "ok": len(violations) == 0,
        "guard": "iso21940_rotor_unbalance",
        "omega_rad_s": omega_rad_s,
        "e_per_um": e_per_um,
        "u_total_g_mm": u_total_g_mm,
        "u_plane_g_mm": u_plane_g_mm,
        "force_total_n": force_total_n,
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Guard 4: API 617 8th ed. §4.8.2.9 / API 684 Amplification Factor & Sep. Margin
# ---------------------------------------------------------------------------
def check_api617_critical_speed_margin(
    nc_rpm: float,
    n1_rpm: float,
    n2_rpm: float,
    n_min_rpm: float,
    n_mc_rpm: float,
    reported_af: Optional[float] = None,
    reported_sm_req_pct: Optional[float] = None,
    reported_compliant: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify API 617 half-power AF and required separation margin below N_min or above N_mc."""
    if any(v <= 0.0 for v in (nc_rpm, n1_rpm, n2_rpm, n_min_rpm, n_mc_rpm)) or n2_rpm <= n1_rpm or n_mc_rpm < n_min_rpm:
        return {"ok": False, "guard": "api617_critical_speed_margin", "violations": ["invalid_rotordynamics_input"]}

    af = nc_rpm / (n2_rpm - n1_rpm)
    if nc_rpm < n_min_rpm:
        position = "below"
        sm_actual_pct = 100.0 * (n_min_rpm - nc_rpm) / n_min_rpm
        sm_req_pct = 0.0 if af < 2.5 else 17.0 * (1.0 - 1.0 / (af - 1.5))
    elif nc_rpm > n_mc_rpm:
        position = "above"
        sm_actual_pct = 100.0 * (nc_rpm - n_mc_rpm) / n_mc_rpm
        sm_req_pct = 0.0 if af < 2.5 else 10.0 + 17.0 * (1.0 - 1.0 / (af - 1.5))
    else:
        position = "inside_operating_band"
        sm_actual_pct = 0.0
        sm_req_pct = 0.0 if af < 2.5 else 17.0 * (1.0 - 1.0 / (af - 1.5))

    exact_compliant = True if af < 2.5 else (position != "inside_operating_band" and sm_actual_pct >= sm_req_pct)

    violations: List[str] = []
    if reported_af is not None and _rel_err(reported_af, af) > rel_tol:
        violations.append(f"af_mismatch: reported={reported_af:.4f} exact={af:.4f}")
    if reported_sm_req_pct is not None and _rel_err(reported_sm_req_pct, sm_req_pct) > rel_tol:
        below_only_sm = 0.0 if af < 2.5 else 17.0 * (1.0 - 1.0 / (af - 1.5))
        tag = "sm_req_mismatch"
        if position == "above" and af >= 2.5 and _rel_err(reported_sm_req_pct, below_only_sm) <= 0.03:
            tag = "dropped_10pct_above_nmc_offset_trap"
        violations.append(f"{tag}: reported={reported_sm_req_pct:.4f} exact={sm_req_pct:.4f}")
    if reported_compliant is not None and reported_compliant != exact_compliant:
        violations.append(f"compliance_verdict_mismatch: reported={reported_compliant} exact={exact_compliant} (SMa={sm_actual_pct:.2f}% vs SMr={sm_req_pct:.2f}%)")

    return {
        "ok": len(violations) == 0,
        "guard": "api617_critical_speed_margin",
        "position": position,
        "af": af,
        "sm_actual_pct": sm_actual_pct,
        "sm_req_pct": sm_req_pct,
        "exact_compliant": exact_compliant,
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Guard 5: Anytime-Valid PAC-Bayes-kl Joint Risk-Cost Guard (arXiv:2611.21241)
# ---------------------------------------------------------------------------
def _binary_kl(q_hat: float, q: float) -> float:
    if q_hat == 0.0:
        return math.inf if q >= 1.0 else -math.log(1.0 - q)
    if q_hat == 1.0:
        return math.inf if q <= 0.0 else -math.log(q)
    if q <= 0.0 or q >= 1.0:
        return math.inf
    return q_hat * math.log(q_hat / q) + (1.0 - q_hat) * math.log((1.0 - q_hat) / (1.0 - q))


def _kl_inv_plus(q_hat: float, eps: float, tol: float = 1e-12) -> float:
    if eps <= 0.0:
        return q_hat
    if q_hat <= 0.0:
        return 1.0 - math.exp(-eps)
    if q_hat >= 1.0:
        return 1.0
    lo, hi = q_hat, 1.0
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if _binary_kl(q_hat, mid) <= eps:
            lo = mid
        else:
            hi = mid
        if hi - lo < tol:
            break
    return lo


def check_pacbayes_kl_joint_risk_cost(
    l_hat: float,
    g_hat: float,
    n_samples: int,
    kl_qp_nats: float,
    alpha_l: float = 0.025,
    alpha_g: float = 0.025,
    l_max: float = 0.10,
    g_max: float = 0.45,
    reported_promote: Optional[bool] = None,
    reported_u_l: Optional[float] = None,
    rel_tol: float = 1e-3,
) -> Dict[str, Any]:
    """Verify Li & Long (arXiv:2611.21241v2) Theorem 1 / Cor. 2 & 4 joint PAC-Bayes-kl bounds."""
    if n_samples < 1 or kl_qp_nats < 0.0 or not (0.0 < alpha_l < 1.0 and 0.0 < alpha_g < 1.0):
        return {"ok": False, "guard": "pacbayes_kl_joint_risk_cost", "violations": ["invalid_pacbayes_input"]}
    if not (0.0 <= l_hat <= 1.0 and 0.0 <= g_hat <= 1.0):
        return {"ok": False, "guard": "pacbayes_kl_joint_risk_cost", "violations": ["empirical_rate_out_of_unit_interval"]}

    eps_l = (kl_qp_nats + math.log(2.0 * math.sqrt(n_samples) * n_samples * (n_samples + 1) / alpha_l)) / n_samples
    eps_g = (kl_qp_nats + math.log(2.0 * math.sqrt(n_samples) * n_samples * (n_samples + 1) / alpha_g)) / n_samples
    u_l = _kl_inv_plus(l_hat, eps_l)
    u_g = _kl_inv_plus(g_hat, eps_g)
    exact_promote = (u_l <= l_max) and (u_g <= g_max)

    violations: List[str] = []
    if reported_u_l is not None and _rel_err(reported_u_l, u_l) > rel_tol:
        naive_eps = math.log(1.0 / alpha_l) / n_samples
        naive_u_l = _kl_inv_plus(l_hat, naive_eps)
        tag = "u_l_mismatch"
        if _rel_err(reported_u_l, naive_u_l) <= 0.03:
            tag = "naive_fixed_n_omitted_kl_and_anytime_penalty_trap"
        violations.append(f"{tag}: reported={reported_u_l:.6f} exact={u_l:.6f}")

    if reported_promote is not None and reported_promote != exact_promote:
        violations.append(f"promote_decision_mismatch: reported={reported_promote} exact={exact_promote} (UL={u_l:.4f}, UG={u_g:.4f})")

    return {
        "ok": len(violations) == 0,
        "guard": "pacbayes_kl_joint_risk_cost",
        "eps_l": eps_l,
        "eps_g": eps_g,
        "u_l": u_l,
        "u_g": u_g,
        "exact_promote": exact_promote,
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Guard 6: Bhattacharyya Margin & Water-Filling Compute Allocation (arXiv:2611.21241)
# ---------------------------------------------------------------------------
def check_bhattacharyya_water_filling_budget(
    p_target: float,
    p_runner_up: float,
    m_answers: int,
    shadow_lambda: float,
    reported_b_odd: Optional[int] = None,
) -> Dict[str, Any]:
    """Verify Li & Long (arXiv:2611.21241v2) Prop. 5 & Theorem E.1 odd-integer compute schedule."""
    if not (0.0 <= p_target <= 1.0 and 0.0 <= p_runner_up <= 1.0) or m_answers < 1 or shadow_lambda <= 0.0:
        return {"ok": False, "guard": "bhattacharyya_water_filling_budget", "violations": ["invalid_water_filling_input"]}

    delta_x = p_target - p_runner_up
    a_x = m_answers - 1
    inner = 1.0 - (math.sqrt(p_target) - math.sqrt(p_runner_up)) ** 2
    s_x = math.inf if inner <= 0.0 else -math.log(inner)

    if delta_x > 0.0 and a_x > 0 and math.isfinite(s_x):
        beta = max(1.0, math.log((a_x * s_x) / shadow_lambda) / s_x)
    else:
        beta = 1.0

    b_ceil = math.ceil(beta)
    exact_b_odd = b_ceil if (b_ceil % 2 == 1) else (b_ceil + 1)

    violations: List[str] = []
    if reported_b_odd is not None and reported_b_odd != exact_b_odd:
        tag = "budget_mismatch"
        if delta_x <= 0.0 and reported_b_odd > 1:
            tag = "wrong_mode_compute_amplification_trap"
        violations.append(f"{tag}: reported={reported_b_odd} exact={exact_b_odd} (delta={delta_x:.4f})")

    return {
        "ok": len(violations) == 0,
        "guard": "bhattacharyya_water_filling_budget",
        "delta_x": delta_x,
        "s_x": s_x,
        "beta": beta,
        "exact_b_odd": exact_b_odd,
        "violations": violations,
    }


def run_wave127_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch any Wave 127 guard payloads present in a verification bundle."""
    results: List[Dict[str, Any]] = []
    dispatch = [
        ("cp_groundbed", check_dwight_sunde_cp_groundbed),
        ("cp_anode_ir_drop", check_nace_sp0169_anode_life_and_ir_drop),
        ("iso21940_rotor", check_iso21940_rotor_unbalance),
        ("api617_critical_speed", check_api617_critical_speed_margin),
        ("pacbayes_joint_cert", check_pacbayes_kl_joint_risk_cost),
        ("water_filling_budget", check_bhattacharyya_water_filling_budget),
    ]
    for key, fn in dispatch:
        if key in payload and isinstance(payload[key], dict):
            results.append(fn(**payload[key]))
    all_ok = all(r["ok"] for r in results)
    return {"wave": 127, "version": "v10.114", "ok": all_ok, "checked": len(results), "results": results}


def selftest() -> Tuple[int, int]:
    """Run 12 deterministic checks (6 PASS + 6 sabotage FAIL)."""
    checks: List[Tuple[str, bool]] = []

    # 1. Dwight + Sunde PASS (Rv = 6.6471 Ohm, R6 = 1.5440 Ohm)
    r1 = check_dwight_sunde_cp_groundbed(
        rho_ohm_m=30.0, length_l_m=2.4, diameter_d_m=0.25, n_anodes=6, spacing_s_m=5.0,
        reported_rv_ohm=6.6471, reported_rn_ohm=1.5440,
    )
    checks.append(("G1_PASS_dwight_sunde", r1["ok"] and abs(r1["rn_ohm"] - 1.54399) < 1e-3))

    # 2. Dwight + Sunde FAIL (log10 trap on Rv & omitted interference Rv/6 = 1.1079 on Rn)
    r2 = check_dwight_sunde_cp_groundbed(
        rho_ohm_m=30.0, length_l_m=2.4, diameter_d_m=0.25, n_anodes=6, spacing_s_m=5.0,
        reported_rv_ohm=1.7614, reported_rn_ohm=1.1079,
    )
    checks.append(("G1_FAIL_log10_and_interference_trap", (not r2["ok"]) and len(r2["violations"]) == 2))

    # 3. NACE SP0169 Anode Life & IR-Drop PASS (Life = 12.8972 yr, E_off = -770 mV -> False accurately reported)
    r3 = check_nace_sp0169_anode_life_and_ir_drop(
        mass_w_kg=14.5, capacity_c_ah_per_kg=1100.0, utilization_u=0.85, current_i_a=0.120,
        e_on_mv_cse=-980.0, ir_drop_mv=210.0,
        reported_life_yr=12.8972, reported_e_off_mv_cse=-770.0, reported_protected=False,
    )
    checks.append(("G2_PASS_nace_cp", r3["ok"]))

    # 4. NACE SP0169 FAIL (omitted u -> 15.1731 yr & ignored IR-drop -> false PASS at -980 mV)
    r4 = check_nace_sp0169_anode_life_and_ir_drop(
        mass_w_kg=14.5, capacity_c_ah_per_kg=1100.0, utilization_u=0.85, current_i_a=0.120,
        e_on_mv_cse=-980.0, ir_drop_mv=210.0,
        reported_life_yr=15.1731, reported_e_off_mv_cse=-980.0, reported_protected=True,
    )
    checks.append(("G2_FAIL_u_and_ir_trap", (not r4["ok"]) and len(r4["violations"]) == 3))

    # 5. ISO 21940-11 Rotor Unbalance PASS (G2.5, 120 kg, 3600 RPM -> U_tot=795.7747, U_plane=397.8874, Fu=113.0973 N)
    r5 = check_iso21940_rotor_unbalance(
        grade_g_mm_s=2.5, mass_m_kg=120.0, speed_n_rpm=3600.0, n_planes=2, plane_fraction=0.5,
        reported_u_total_g_mm=795.7747, reported_u_plane_g_mm=397.8874, reported_force_total_n=113.0973,
    )
    checks.append(("G3_PASS_iso21940", r5["ok"]))

    # 6. ISO 21940-11 FAIL (RPM substituted for rad/s -> 83.3333 g*mm & omitted 2-plane split)
    r6 = check_iso21940_rotor_unbalance(
        grade_g_mm_s=2.5, mass_m_kg=120.0, speed_n_rpm=3600.0, n_planes=2, plane_fraction=0.5,
        reported_u_total_g_mm=83.3333, reported_u_plane_g_mm=795.7747,
    )
    checks.append(("G3_FAIL_rpm_and_split_trap", (not r6["ok"]) and len(r6["violations"]) == 2))

    # 7. API 617 Critical Speed PASS (AF=6.3793, SM_req=23.5159%, SM_act=23.3333% -> non-compliant accurately reported)
    r7 = check_api617_critical_speed_margin(
        nc_rpm=7400.0, n1_rpm=6820.0, n2_rpm=7980.0, n_min_rpm=4500.0, n_mc_rpm=6000.0,
        reported_af=6.3793, reported_sm_req_pct=23.5159, reported_compliant=False,
    )
    checks.append(("G4_PASS_api617", r7["ok"]))

    # 8. API 617 FAIL (dropped +10% offset above N_mc -> 13.5159% & false PASS)
    r8 = check_api617_critical_speed_margin(
        nc_rpm=7400.0, n1_rpm=6820.0, n2_rpm=7980.0, n_min_rpm=4500.0, n_mc_rpm=6000.0,
        reported_sm_req_pct=13.5159, reported_compliant=True,
    )
    checks.append(("G4_FAIL_dropped_10pct_trap", (not r8["ok"]) and any("dropped_10pct_above_nmc_offset_trap" in v for v in r8["violations"])))

    # 9. PAC-Bayes-kl PASS (n=1000, L_hat=0.04, G_hat=0.30, KL=ln(16) -> UL=0.098673 <= 0.10, UG=0.406580 <= 0.45)
    r9 = check_pacbayes_kl_joint_risk_cost(
        l_hat=0.04, g_hat=0.30, n_samples=1000, kl_qp_nats=math.log(16.0),
        alpha_l=0.025, alpha_g=0.025, l_max=0.10, g_max=0.45,
        reported_promote=True, reported_u_l=0.098673,
    )
    checks.append(("G5_PASS_pacbayes_kl", r9["ok"]))

    # 10. PAC-Bayes-kl FAIL (n=120, naive fixed-n UL=0.092388 falsely promotes vs true UL=0.226943)
    r10 = check_pacbayes_kl_joint_risk_cost(
        l_hat=0.03, g_hat=0.30, n_samples=120, kl_qp_nats=math.log(16.0),
        alpha_l=0.025, alpha_g=0.025, l_max=0.10, g_max=0.45,
        reported_promote=True, reported_u_l=0.092388,
    )
    checks.append(("G5_FAIL_naive_fixed_n_trap", (not r10["ok"]) and any("naive_fixed_n_omitted_kl_and_anytime_penalty_trap" in v for v in r10["violations"])))

    # 11. Bhattacharyya Water-Filling PASS (p_target=0.60, p_runner=0.25, m=4, lam=0.01 -> b_odd=41)
    r11 = check_bhattacharyya_water_filling_budget(
        p_target=0.60, p_runner_up=0.25, m_answers=4, shadow_lambda=0.01,
        reported_b_odd=41,
    )
    checks.append(("G6_PASS_water_filling", r11["ok"]))

    # 12. Bhattacharyya Water-Filling FAIL (wrong mode delta=-0.35, naive allocator spends b=41 instead of halting at b=1)
    r12 = check_bhattacharyya_water_filling_budget(
        p_target=0.25, p_runner_up=0.60, m_answers=4, shadow_lambda=0.01,
        reported_b_odd=41,
    )
    checks.append(("G6_FAIL_wrong_mode_burn_trap", (not r12["ok"]) and any("wrong_mode_compute_amplification_trap" in v for v in r12["violations"])))

    passed = sum(1 for _, ok in checks if ok)
    total = len(checks)
    for name, ok in checks:
        if not ok:
            print(f"FAIL: {name}")
    print(f"WAVE 127 (v10.114) SELFTEST {'PASSED' if passed == total else 'FAILED'}: {passed}/{total} checks OK")
    return passed, total


if __name__ == "__main__":
    p, t = selftest()
    raise SystemExit(0 if p == t else 1)
