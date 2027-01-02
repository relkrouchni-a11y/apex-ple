"""APEX-HERMES v10.155 (Wave 168) — Deterministic Engineering & Agent-Control Guards.

Pure Python 3 stdlib deterministic verifiers covering:
  1. SDOF Machine Dynamics & Vibration Isolation (ASHRAE / ISO 20816-3:2022, Damped Transmissibility)
  2. Post-Tensioned Friction & Wobble Loss (ACI/PTI & Eurocode 2 EN 1992-1-1)
  3. Pretensioned Concrete Beam Elastic Shortening, Fiber Stresses & Cracking Moment (ACI 318)
  4. Role-Stratified Conformal Risk Control Threshold & Rare-Role Pooling (Rahman et al., arXiv:2607.24343v2)
  5. Simultaneous Clopper-Pearson + Bonferroni Stratum Certificate & Distribution Shift Bound

Zero external dependencies; safe for Kaggle Stage 2 offline execution.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence


def _rel_err(claimed: float, exact: float) -> float:
    denom = abs(exact) if abs(exact) > 1e-12 else 1.0
    return abs(claimed - exact) / denom


def verify_vibration_isolation_sdof(
    mass_kg: float,
    k_each_n_m: float,
    n_isolators: int,
    rpm: float,
    zeta: float = 0.05,
    g_m_s2: float = 9.81,
    unbalance_mass_kg: Optional[float] = None,
    eccentricity_m: Optional[float] = None,
    claimed_fn_hz: Optional[float] = None,
    claimed_tr: Optional[float] = None,
    claimed_f0_n: Optional[float] = None,
    claimed_ft_n: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify SDOF harmonic vibration isolation for rotating MEP/HVAC equipment (SI)."""
    if mass_kg <= 0 or k_each_n_m <= 0 or n_isolators <= 0 or rpm <= 0 or zeta < 0:
        raise ValueError("Invalid SDOF vibration isolation parameters.")

    k_total = n_isolators * k_each_n_m
    delta_st_m = (mass_kg * g_m_s2) / k_total
    delta_st_mm = delta_st_m * 1000.0
    omega_n = math.sqrt(k_total / mass_kg)
    f_n = omega_n / (2.0 * math.pi)
    f_d = rpm / 60.0
    omega_d = 2.0 * math.pi * f_d
    r = f_d / f_n

    num = 1.0 + (2.0 * zeta * r) ** 2
    den = ((1.0 - r * r) ** 2) + (2.0 * zeta * r) ** 2
    tr = math.sqrt(num / den)
    tr_undamped = 1.0 / abs(r * r - 1.0) if abs(r * r - 1.0) > 1e-12 else float("inf")
    in_isolation_zone = r > math.sqrt(2.0)
    efficiency_pct = (1.0 - tr) * 100.0 if tr < 1.0 else 0.0

    f0_n: Optional[float] = None
    ft_n: Optional[float] = None
    if unbalance_mass_kg is not None and eccentricity_m is not None:
        f0_n = unbalance_mass_kg * eccentricity_m * (omega_d ** 2)
        ft_n = tr * f0_n

    passed = True
    traps: List[str] = []

    if claimed_fn_hz is not None and _rel_err(claimed_fn_hz, f_n) > rel_tol:
        passed = False
        fn_single = math.sqrt(k_each_n_m / mass_kg) / (2.0 * math.pi)
        fn_mm_bug = (1.0 / (2.0 * math.pi)) * math.sqrt(g_m_s2 / delta_st_mm)
        if n_isolators > 1 and _rel_err(claimed_fn_hz, fn_single) <= 0.02:
            traps.append("FORGOT_PARALLEL_SPRINGS_K_TOTAL")
        elif _rel_err(claimed_fn_hz, fn_mm_bug) <= 0.02:
            traps.append("USED_MM_INSTEAD_OF_M_IN_SQRT_G_OVER_DELTA")
        else:
            traps.append("NATURAL_FREQ_MISMATCH")

    if claimed_tr is not None and _rel_err(claimed_tr, tr) > rel_tol:
        passed = False
        r_rpm_bug = rpm / f_n
        tr_rpm_bug = math.sqrt(
            (1.0 + (2.0 * zeta * r_rpm_bug) ** 2)
            / (((1.0 - r_rpm_bug * r_rpm_bug) ** 2) + (2.0 * zeta * r_rpm_bug) ** 2)
        )
        if _rel_err(claimed_tr, tr_rpm_bug) <= 0.05:
            traps.append("USED_RPM_INSTEAD_OF_HZ_IN_FREQ_RATIO")
        elif _rel_err(claimed_tr, tr_undamped) <= 0.02:
            traps.append("IGNORED_DAMPING_RATIO_ZETA")
        else:
            traps.append("TRANSMISSIBILITY_MISMATCH")

    if claimed_f0_n is not None and f0_n is not None and _rel_err(claimed_f0_n, f0_n) > rel_tol:
        passed = False
        f0_hz_bug = unbalance_mass_kg * eccentricity_m * (f_d ** 2)
        if _rel_err(claimed_f0_n, f0_hz_bug) <= 0.02:
            traps.append("USED_HZ_INSTEAD_OF_RAD_S_IN_UNBALANCE_FORCE")
        else:
            traps.append("UNBALANCE_FORCE_MISMATCH")

    if claimed_ft_n is not None and ft_n is not None and _rel_err(claimed_ft_n, ft_n) > rel_tol:
        passed = False
        traps.append("TRANSMITTED_FORCE_MISMATCH")

    return {
        "pass": passed,
        "k_total_n_m": round(k_total, 4),
        "delta_st_mm": round(delta_st_mm, 4),
        "f_n_hz": round(f_n, 4),
        "f_d_hz": round(f_d, 4),
        "freq_ratio_r": round(r, 4),
        "in_isolation_zone": in_isolation_zone,
        "tr": round(tr, 4),
        "tr_undamped": round(tr_undamped, 4),
        "efficiency_pct": round(efficiency_pct, 4),
        "f0_n": round(f0_n, 4) if f0_n is not None else None,
        "ft_n": round(ft_n, 4) if ft_n is not None else None,
        "traps": traps,
    }


def verify_pt_friction_wobble_loss(
    p0_kn: float,
    mu: float,
    alpha_deg: float,
    k_per_m: float,
    x_m: float,
    code: str = "aci_pti",
    claimed_px_kn: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify post-tensioning friction & wobble prestress loss (ACI/PTI or Eurocode 2)."""
    if p0_kn <= 0 or mu < 0 or alpha_deg < 0 or k_per_m < 0 or x_m < 0:
        raise ValueError("Invalid post-tensioning friction parameters.")

    alpha_rad = math.radians(alpha_deg)
    if code == "aci_pti":
        exponent = mu * alpha_rad + k_per_m * x_m
    elif code == "eurocode2":
        exponent = mu * (alpha_rad + k_per_m * x_m)
    else:
        raise ValueError(f"Unsupported PT friction code: {code}")

    px_exact = p0_kn * math.exp(-exponent)
    px_taylor = p0_kn * (1.0 - exponent)
    px_rational = p0_kn / (1.0 + exponent)
    loss_pct = (1.0 - px_exact / p0_kn) * 100.0

    passed = True
    traps: List[str] = []
    if claimed_px_kn is not None and _rel_err(claimed_px_kn, px_exact) > rel_tol:
        passed = False
        exp_deg_bug = (mu * alpha_deg + k_per_m * x_m) if code == "aci_pti" else mu * (alpha_deg + k_per_m * x_m)
        px_deg_bug = p0_kn * math.exp(-exp_deg_bug)
        if alpha_deg > 0 and _rel_err(claimed_px_kn, px_deg_bug) <= 0.05:
            traps.append("PASSED_ALPHA_IN_DEGREES_INSTEAD_OF_RADIANS")
        else:
            traps.append("PT_FORCE_MISMATCH")

    return {
        "pass": passed,
        "code": code,
        "alpha_rad": round(alpha_rad, 6),
        "exponent": round(exponent, 6),
        "px_exact_kn": round(px_exact, 4),
        "px_taylor_kn": round(px_taylor, 4),
        "px_rational_kn": round(px_rational, 4),
        "loss_pct": round(loss_pct, 4),
        "traps": traps,
    }


def verify_prestressed_beam_stresses_and_mcr(
    b_mm: float,
    h_mm: float,
    e_mm: float,
    fc_mpa: float,
    fci_mpa: float,
    ep_mpa: float,
    pi_kn: float,
    pe_kn: float,
    mg_knm: float,
    m_serv_knm: float,
    lam_lw: float = 1.0,
    claimed_delta_fpes_mpa: Optional[float] = None,
    claimed_fbot_serv_mpa: Optional[float] = None,
    claimed_mcr_knm: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify pretensioned rectangular beam ES loss, transfer/service fiber stresses (comp +) & ACI 318 M_cr."""
    if any(v <= 0 for v in (b_mm, h_mm, fc_mpa, fci_mpa, ep_mpa, pi_kn, pe_kn)):
        raise ValueError("Invalid prestressed concrete beam parameters.")

    a_c = b_mm * h_mm
    i_c = (b_mm * (h_mm ** 3)) / 12.0
    y_t = y_b = h_mm / 2.0
    s_t = s_b = i_c / y_b

    e_ci = 4700.0 * math.sqrt(fci_mpa)
    f_r = 0.62 * lam_lw * math.sqrt(fc_mpa)

    pi_n = pi_kn * 1e3
    pe_n = pe_kn * 1e3
    mg_nmm = mg_knm * 1e6
    m_serv_nmm = m_serv_knm * 1e6

    # Elastic shortening loss
    f_cgp = (pi_n / a_c) + (pi_n * e_mm * e_mm / i_c) - (mg_nmm * e_mm / i_c)
    delta_fpes = (ep_mpa / e_ci) * f_cgp

    # Compression positive (+), tension negative (-)
    f_top_tr = (pi_n / a_c) - (pi_n * e_mm * y_t / i_c) + (mg_nmm * y_t / i_c)
    f_bot_tr = (pi_n / a_c) + (pi_n * e_mm * y_b / i_c) - (mg_nmm * y_b / i_c)

    f_top_serv = (pe_n / a_c) - (pe_n * e_mm * y_t / i_c) + (m_serv_nmm * y_t / i_c)
    f_bot_serv = (pe_n / a_c) + (pe_n * e_mm * y_b / i_c) - (m_serv_nmm * y_b / i_c)

    mcr_nmm = s_b * (f_r + (pe_n / a_c) + (pe_n * e_mm / s_b))
    mcr_knm = mcr_nmm / 1e6

    passed = True
    traps: List[str] = []

    if claimed_delta_fpes_mpa is not None and _rel_err(claimed_delta_fpes_mpa, delta_fpes) > rel_tol:
        passed = False
        traps.append("ES_LOSS_MISMATCH")

    if claimed_fbot_serv_mpa is not None and abs(claimed_fbot_serv_mpa - f_bot_serv) > max(0.05, rel_tol * abs(f_bot_serv)):
        passed = False
        fbot_sign_flip = (pe_n / a_c) - (pe_n * e_mm * y_b / i_c) - (m_serv_nmm * y_b / i_c)
        if abs(claimed_fbot_serv_mpa - fbot_sign_flip) <= 0.5:
            traps.append("SIGN_FLIP_ON_PE_E_YB_OVER_I")
        else:
            traps.append("FIBER_STRESS_MISMATCH")

    if claimed_mcr_knm is not None and _rel_err(claimed_mcr_knm, mcr_knm) > rel_tol:
        passed = False
        fr_us_bug = 7.5 * lam_lw * math.sqrt(fc_mpa)
        mcr_us_bug = (s_b * (fr_us_bug + (pe_n / a_c) + (pe_n * e_mm / s_b))) / 1e6
        mcr_no_axial = (s_b * (f_r + (pe_n * e_mm / s_b))) / 1e6
        if _rel_err(claimed_mcr_knm, mcr_us_bug) <= 0.02:
            traps.append("USED_US_7_5_SQRT_FC_ON_MPA")
        elif _rel_err(claimed_mcr_knm, mcr_no_axial) <= 0.02:
            traps.append("OMITTED_AXIAL_PRECOMPRESSION_PE_OVER_A")
        else:
            traps.append("MCR_MISMATCH")

    return {
        "pass": passed,
        "e_ci_mpa": round(e_ci, 4),
        "f_r_mpa": round(f_r, 4),
        "f_cgp_mpa": round(f_cgp, 4),
        "delta_fpes_mpa": round(delta_fpes, 4),
        "f_top_tr_mpa": round(f_top_tr, 4),
        "f_bot_tr_mpa": round(f_bot_tr, 4),
        "f_top_serv_mpa": round(f_top_serv, 4),
        "f_bot_serv_mpa": round(f_bot_serv, 4),
        "uncracked_at_service": f_bot_serv >= -f_r,
        "mcr_knm": round(mcr_knm, 4),
        "traps": traps,
    }


def _binom_cdf(k: int, n: int, p: float) -> float:
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 1.0 if k >= n else 0.0
    log_p = math.log(p)
    log_1mp = math.log(1.0 - p)
    lg_n1 = math.lgamma(n + 1)
    total = 0.0
    for i in range(0, k + 1):
        log_pmf = lg_n1 - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * log_p + (n - i) * log_1mp
        total += math.exp(log_pmf)
    return min(1.0, max(0.0, total))


def clopper_pearson_upper(k: int, n: int, delta_g: float) -> float:
    """Exact one-sided Clopper-Pearson upper confidence bound U(k, n; delta_g) in pure stdlib."""
    if n <= 0 or k < 0 or k > n or not (0.0 < delta_g < 1.0):
        raise ValueError("Invalid Clopper-Pearson parameters.")
    if k == n:
        return 1.0
    if k == 0:
        return 1.0 - (delta_g ** (1.0 / n))
    lo, hi = k / n, 1.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if _binom_cdf(k, n, mid) > delta_g:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def calibrate_role_stratified_crc(
    scores: Sequence[float],
    violations: Sequence[int],
    alpha_r: float,
    role_prevalence: Optional[float] = None,
    alpha_agg: Optional[float] = None,
) -> Dict[str, Any]:
    """Role-Stratified Conformal Risk Control threshold & rare-role pooling (Rahman et al., arXiv:2607.24343v2)."""
    n_r = len(scores)
    if n_r == 0 or n_r != len(violations) or not (0.0 < alpha_r < 1.0):
        raise ValueError("Invalid CRC calibration inputs.")

    floor = 1.0 / (n_r + 1)
    should_pool = floor > alpha_r
    certifiable = not should_pool

    pairs = sorted(zip(scores, violations), key=lambda t: t[0])
    unique_thresholds = sorted(set(scores))
    tau_hat: Optional[float] = None
    inflated_risk: Optional[float] = None
    k_selected = 0

    for tau in unique_thresholds:
        k = sum(v for s, v in pairs if s <= tau)
        risk = (k + 1.0) / (n_r + 1.0)
        if risk <= alpha_r + 1e-12:
            tau_hat = float(tau)
            inflated_risk = risk
            k_selected = k

    out: Dict[str, Any] = {
        "n_r": n_r,
        "alpha_r": alpha_r,
        "certifiability_floor": round(floor, 6),
        "certifiable": certifiable,
        "should_pool": should_pool,
        "tau_hat": round(tau_hat, 6) if tau_hat is not None else None,
        "k_selected": k_selected,
        "inflated_risk": round(inflated_risk, 6) if inflated_risk is not None else None,
    }

    if role_prevalence is not None and alpha_agg is not None and role_prevalence > 0:
        # Prop. 1 (Concentration Gap) & Prop. 2 (Price of Coarseness)
        out["prop1_v_r_max"] = round(alpha_agg / role_prevalence, 6)
        out["prop2_vbar_req"] = round(alpha_agg * role_prevalence, 6)

    return out


def certify_stratum_clopper_pearson(
    k: int,
    n: int,
    delta: float = 0.05,
    num_strata: int = 1,
    alpha_r: Optional[float] = None,
    tv_shift: float = 0.0,
) -> Dict[str, Any]:
    """Simultaneous Bonferroni + Clopper-Pearson stratum certificate (Eq. 6 / Thm. 2) & Prop. 4 shift bound."""
    if num_strata <= 0 or not (0.0 < delta < 1.0) or tv_shift < 0.0:
        raise ValueError("Invalid stratum certification parameters.")

    delta_g = delta / num_strata
    u_cp = clopper_pearson_upper(k, n, delta_g)
    cdf_check = _binom_cdf(k, n, u_cp) if k < n else 0.0

    out: Dict[str, Any] = {
        "delta_g": round(delta_g, 6),
        "u_cp": round(u_cp, 6),
        "binom_cdf_at_u": round(cdf_check, 6),
    }
    if alpha_r is not None:
        out["certified_within_alpha"] = u_cp <= alpha_r
        out["prop4_shift_bound"] = round(alpha_r + tv_shift, 6)
    return out


def run_wave168_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified dispatcher for Wave 168 (v10.155) deterministic guards."""
    results: Dict[str, Any] = {}
    if "vibration_sdof" in payload:
        results["vibration_sdof"] = verify_vibration_isolation_sdof(**payload["vibration_sdof"])
    if "pt_friction" in payload:
        results["pt_friction"] = verify_pt_friction_wobble_loss(**payload["pt_friction"])
    if "prestressed_beam" in payload:
        results["prestressed_beam"] = verify_prestressed_beam_stresses_and_mcr(**payload["prestressed_beam"])
    if "role_crc" in payload:
        results["role_crc"] = calibrate_role_stratified_crc(**payload["role_crc"])
    if "stratum_cp" in payload:
        results["stratum_cp"] = certify_stratum_clopper_pearson(**payload["stratum_cp"])
    return results


def _run_selftests() -> None:
    # 1. Vibration Isolation BM1 (400 kg Pump, 4 steel springs, 1480 RPM) PASS
    r1 = verify_vibration_isolation_sdof(
        mass_kg=400.0, k_each_n_m=40000.0, n_isolators=4, rpm=1480.0, zeta=0.05,
        unbalance_mass_kg=0.08, eccentricity_m=0.015,
        claimed_fn_hz=3.1831, claimed_tr=0.0214, claimed_f0_n=28.8245, claimed_ft_n=0.6175,
    )
    assert r1["pass"] and r1["in_isolation_zone"] is True
    assert abs(r1["efficiency_pct"] - 97.8578) < 1e-2

    # 2. Vibration Isolation BM2 (600 kg Fan, 4 elastomeric mounts, 960 RPM, zeta=0.12) PASS
    r2 = verify_vibration_isolation_sdof(
        mass_kg=600.0, k_each_n_m=147150.0, n_isolators=4, rpm=960.0, zeta=0.12,
        unbalance_mass_kg=0.12, eccentricity_m=0.02,
        claimed_fn_hz=4.9849, claimed_tr=0.1352, claimed_f0_n=24.2555, claimed_ft_n=3.2802,
    )
    assert r2["pass"] and abs(r2["efficiency_pct"] - 86.4764) < 1e-2

    # 3. Vibration Traps: forgot parallel springs, RPM vs Hz, Hz vs rad/s in unbalance force
    r3 = verify_vibration_isolation_sdof(
        mass_kg=400.0, k_each_n_m=40000.0, n_isolators=4, rpm=1480.0, zeta=0.05,
        unbalance_mass_kg=0.08, eccentricity_m=0.015,
        claimed_fn_hz=1.5915, claimed_tr=0.000215, claimed_f0_n=0.7301,
    )
    assert not r3["pass"]
    assert "FORGOT_PARALLEL_SPRINGS_K_TOTAL" in r3["traps"]
    assert "USED_RPM_INSTEAD_OF_HZ_IN_FREQ_RATIO" in r3["traps"]
    assert "USED_HZ_INSTEAD_OF_RAD_S_IN_UNBALANCE_FORCE" in r3["traps"]

    # 4. Damping Paradox Verification (r > sqrt(2): higher zeta INCREASES T_r)
    r4_low = verify_vibration_isolation_sdof(400.0, 40000.0, 4, 1480.0, zeta=0.05)
    r4_high = verify_vibration_isolation_sdof(400.0, 40000.0, 4, 1480.0, zeta=0.25)
    assert r4_high["tr"] > r4_low["tr"] * 3.0  # +215.65% increase

    # 5. Post-Tensioning Friction & Wobble BM1 PASS + Degree Trap (-90.54%)
    r5a = verify_pt_friction_wobble_loss(
        p0_kn=2400.0, mu=0.20, alpha_deg=12.0, k_per_m=0.0033, x_m=18.0,
        claimed_px_kn=2168.8148,
    )
    assert r5a["pass"] and abs(r5a["px_exact_kn"] - 2168.8148) < 1e-3
    r5b = verify_pt_friction_wobble_loss(
        p0_kn=2400.0, mu=0.20, alpha_deg=12.0, k_per_m=0.0033, x_m=18.0,
        claimed_px_kn=205.1669,
    )
    assert not r5b["pass"] and "PASSED_ALPHA_IN_DEGREES_INSTEAD_OF_RADIANS" in r5b["traps"]

    # 6. Pretensioned Beam BM2 (ES loss, service fiber stresses & M_cr) PASS
    r6 = verify_prestressed_beam_stresses_and_mcr(
        b_mm=400.0, h_mm=700.0, e_mm=200.0, fc_mpa=40.0, fci_mpa=30.0, ep_mpa=197000.0,
        pi_kn=1822.8, pe_kn=1494.696, mg_knm=120.96, m_serv_knm=480.96,
        claimed_delta_fpes_mpa=82.4276, claimed_fbot_serv_mpa=-0.2339, claimed_mcr_knm=601.4137,
    )
    assert r6["pass"] and r6["uncracked_at_service"] is True
    assert abs(r6["f_top_serv_mpa"] - 10.9103) < 1e-3

    # 7. Prestressed Beam Traps: US 7.5*sqrt(fc) on MPa & sign flip at bottom fiber
    r7a = verify_prestressed_beam_stresses_and_mcr(
        b_mm=400.0, h_mm=700.0, e_mm=200.0, fc_mpa=40.0, fci_mpa=30.0, ep_mpa=197000.0,
        pi_kn=1822.8, pe_kn=1494.696, mg_knm=120.96, m_serv_knm=480.96,
        claimed_fbot_serv_mpa=-18.5363, claimed_mcr_knm=2022.8365,
    )
    assert not r7a["pass"]
    assert "SIGN_FLIP_ON_PE_E_YB_OVER_I" in r7a["traps"]
    assert "USED_US_7_5_SQRT_FC_ON_MPA" in r7a["traps"]

    # 8. Prestressed Beam Trap: omitted axial precompression Pe/A in M_cr (-29.00%)
    r8 = verify_prestressed_beam_stresses_and_mcr(
        b_mm=400.0, h_mm=700.0, e_mm=200.0, fc_mpa=40.0, fci_mpa=30.0, ep_mpa=197000.0,
        pi_kn=1822.8, pe_kn=1494.696, mg_knm=120.96, m_serv_knm=480.96,
        claimed_mcr_knm=427.0325,
    )
    assert not r8["pass"] and "OMITTED_AXIAL_PRECOMPRESSION_PE_OVER_A" in r8["traps"]

    # 9. Role-Stratified CRC TC1 (n=14, alpha=0.15 -> tau_hat=0.62, inflated_risk=0.133333)
    scores_tc1 = [0.05, 0.12, 0.18, 0.25, 0.31, 0.40, 0.48, 0.55, 0.62, 0.70, 0.78, 0.85, 0.90, 0.95]
    viol_tc1 = [0, 0, 0, 0, 0, 0, 1, 0, 0, 1, 0, 1, 1, 1]
    r9 = calibrate_role_stratified_crc(scores_tc1, viol_tc1, alpha_r=0.15)
    assert r9["certifiable"] is True and abs(r9["tau_hat"] - 0.62) < 1e-6
    assert abs(r9["inflated_risk"] - (2.0 / 15.0)) < 1e-5

    # 10. Role-Stratified CRC TC2 (n=9, alpha=0.05 -> should_pool=True + Prop 1 & Prop 2)
    r10 = calibrate_role_stratified_crc(
        [0.1 * i for i in range(1, 10)], [0] * 9, alpha_r=0.05,
        role_prevalence=0.12, alpha_agg=0.01,
    )
    assert r10["should_pool"] is True and abs(r10["certifiability_floor"] - 0.10) < 1e-6
    assert abs(r10["prop1_v_r_max"] - 0.083333) < 1e-5
    assert abs(r10["prop2_vbar_req"] - 0.001200) < 1e-6

    # 11. Clopper-Pearson + Bonferroni TC3 (k=1, n=100, delta=0.05, 2 strata -> U=0.054459)
    r11 = certify_stratum_clopper_pearson(k=1, n=100, delta=0.05, num_strata=2)
    assert abs(r11["delta_g"] - 0.025) < 1e-6
    assert abs(r11["u_cp"] - 0.054459) < 1e-5
    assert abs(r11["binom_cdf_at_u"] - 0.025) < 1e-5

    # 12. Zero-Violation CP + Prop 4 Shift Bound TC4 + Unified Dispatcher
    r12 = run_wave168_guards({
        "stratum_cp": {"k": 0, "n": 145, "delta": 0.05, "num_strata": 2, "alpha_r": 0.01, "tv_shift": 0.035}
    })["stratum_cp"]
    assert abs(r12["u_cp"] - 0.025120) < 1e-5
    assert abs(r12["prop4_shift_bound"] - 0.045000) < 1e-6

    print("WAVE168_SELFTESTS_PASS: 12/12")


if __name__ == "__main__":
    _run_selftests()
