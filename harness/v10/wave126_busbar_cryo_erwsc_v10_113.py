"""APEX-HERMES v10.113 — Wave 126 Deterministic Verification Guards.

Pure-Python stdlib guards covering three non-Kaggle axes:
1. HV Rigid Busbar Short-Circuit Forces & Resonance (IEC 60865-1:2011, IEC 60909-0:2026, IEEE 605-2023)
2. Cryogenic Piping Contraction & WRC-107/537 Vessel Nozzles (ASME B31.3 Table C-1, ASME VIII Div. 2)
3. E-RWSC Anytime-Valid Inference-Time Alignment (Singh & Chowdhury, arXiv:2611.26413, Nov 2026)
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple


MU0_OVER_2PI = 2.0e-7  # N / A^2 (exact vacuum magnetic constant / 2pi)
SQRT3_OVER_2 = math.sqrt(3.0) / 2.0


def _rel_err(reported: Optional[float], exact: float) -> Optional[float]:
    if reported is None:
        return None
    if exact == 0.0:
        return abs(reported)
    return abs(reported - exact) / abs(exact)


# ---------------------------------------------------------------------------
# Guard 1: IEC 60865-1 / IEC 60909-0 / IEEE 605 HV Rigid Busbar Short-Circuit
# ---------------------------------------------------------------------------
def check_iec60865_busbar_short_circuit_stress(
    ik3_rms_a: float,
    r_over_x: float,
    span_l_m: float,
    phase_spacing_am_m: float,
    section_modulus_z_m3: float,
    rp02_pa: float,
    beta: float = 1.0,
    q_plastic: float = 1.5,
    v_sigma_vr: float = 1.0,
    reported_ip3_a: Optional[float] = None,
    reported_fm3_n: Optional[float] = None,
    reported_sigma_m_pa: Optional[float] = None,
    reported_pass: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify 3-phase rigid busbar peak short-circuit force and bending stress."""
    if any(v <= 0.0 for v in (ik3_rms_a, span_l_m, phase_spacing_am_m, section_modulus_z_m3, rp02_pa, beta, q_plastic, v_sigma_vr)):
        return {"ok": False, "guard": "iec60865_busbar_short_circuit_stress", "violations": ["invalid_nonpositive_input"]}
    if r_over_x < 0.0:
        return {"ok": False, "guard": "iec60865_busbar_short_circuit_stress", "violations": ["negative_r_over_x"]}

    kappa = 1.02 + 0.98 * math.exp(-3.0 * r_over_x)
    ip3_a = kappa * math.sqrt(2.0) * ik3_rms_a
    fm3_n = MU0_OVER_2PI * SQRT3_OVER_2 * (ip3_a ** 2) * (span_l_m / phase_spacing_am_m)
    sigma_m_pa = v_sigma_vr * beta * (fm3_n * span_l_m) / (8.0 * section_modulus_z_m3)
    allowable_pa = q_plastic * rp02_pa
    utilization = sigma_m_pa / allowable_pa
    exact_pass = sigma_m_pa <= allowable_pa

    violations: List[str] = []
    if reported_ip3_a is not None and _rel_err(reported_ip3_a, ip3_a) > rel_tol:
        violations.append(f"ip3_mismatch: reported={reported_ip3_a:.2f} exact={ip3_a:.2f}")
    if reported_fm3_n is not None and _rel_err(reported_fm3_n, fm3_n) > rel_tol:
        rms_trap_fm3 = MU0_OVER_2PI * SQRT3_OVER_2 * (ik3_rms_a ** 2) * (span_l_m / phase_spacing_am_m)
        no_sqrt3_trap = MU0_OVER_2PI * (ip3_a ** 2) * (span_l_m / phase_spacing_am_m)
        tag = "fm3_mismatch"
        if _rel_err(reported_fm3_n, rms_trap_fm3) <= 0.03:
            tag = "rms_instead_of_peak_ip3_trap"
        elif _rel_err(reported_fm3_n, no_sqrt3_trap) <= 0.03:
            tag = "omitted_sqrt3_over_2_trap"
        violations.append(f"{tag}: reported={reported_fm3_n:.2f} exact={fm3_n:.2f}")
    if reported_sigma_m_pa is not None and _rel_err(reported_sigma_m_pa, sigma_m_pa) > rel_tol:
        violations.append(f"sigma_m_mismatch: reported={reported_sigma_m_pa:.2f} exact={sigma_m_pa:.2f}")
    if reported_pass is not None and reported_pass != exact_pass:
        violations.append(f"pass_verdict_mismatch: reported={reported_pass} exact={exact_pass} (util={utilization:.4f})")

    return {
        "ok": len(violations) == 0,
        "guard": "iec60865_busbar_short_circuit_stress",
        "kappa": kappa,
        "ip3_a": ip3_a,
        "fm3_n": fm3_n,
        "sigma_m_pa": sigma_m_pa,
        "allowable_pa": allowable_pa,
        "utilization": utilization,
        "exact_pass": exact_pass,
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Guard 2: IEC 60865-1 / IEEE 605 Tubular Busbar Natural Frequency & Resonance
# ---------------------------------------------------------------------------
def check_iec60865_busbar_natural_frequency(
    youngs_modulus_pa: float,
    outer_diam_m: float,
    inner_diam_m: float,
    density_kg_m3: float,
    span_l_m: float,
    c_f: float = math.pi / 2.0,
    system_freq_hz: float = 50.0,
    resonance_band_frac: float = 0.20,
    reported_fc_hz: Optional[float] = None,
    reported_resonance_safe: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify tubular busbar fundamental natural frequency and +/-20% f & 2f resonance bands."""
    if any(v <= 0.0 for v in (youngs_modulus_pa, outer_diam_m, density_kg_m3, span_l_m, c_f, system_freq_hz)):
        return {"ok": False, "guard": "iec60865_busbar_natural_frequency", "violations": ["invalid_nonpositive_input"]}
    if inner_diam_m < 0.0 or inner_diam_m >= outer_diam_m:
        return {"ok": False, "guard": "iec60865_busbar_natural_frequency", "violations": ["invalid_inner_diameter"]}

    area_m2 = (math.pi / 4.0) * (outer_diam_m ** 2 - inner_diam_m ** 2)
    j_m4 = (math.pi / 64.0) * (outer_diam_m ** 4 - inner_diam_m ** 4)
    m_prime_kg_m = density_kg_m3 * area_m2
    fc_hz = (c_f / (span_l_m ** 2)) * math.sqrt((youngs_modulus_pa * j_m4) / m_prime_kg_m)

    in_f_band = (1.0 - resonance_band_frac) * system_freq_hz <= fc_hz <= (1.0 + resonance_band_frac) * system_freq_hz
    in_2f_band = (1.0 - resonance_band_frac) * (2.0 * system_freq_hz) <= fc_hz <= (1.0 + resonance_band_frac) * (2.0 * system_freq_hz)
    exact_safe = not (in_f_band or in_2f_band)

    violations: List[str] = []
    if reported_fc_hz is not None and _rel_err(reported_fc_hz, fc_hz) > rel_tol:
        solid_j = (math.pi / 64.0) * (outer_diam_m ** 4)
        solid_j_trap_fc = (c_f / (span_l_m ** 2)) * math.sqrt((youngs_modulus_pa * solid_j) / m_prime_kg_m)
        tag = "fc_mismatch"
        if inner_diam_m > 0.0 and _rel_err(reported_fc_hz, solid_j_trap_fc) <= 0.03:
            tag = "solid_inertia_on_hollow_tube_trap"
        violations.append(f"{tag}: reported={reported_fc_hz:.4f} exact={fc_hz:.4f}")
    if reported_resonance_safe is not None and reported_resonance_safe != exact_safe:
        violations.append(f"resonance_verdict_mismatch: reported={reported_resonance_safe} exact={exact_safe} (fc={fc_hz:.2f}Hz)")

    return {
        "ok": len(violations) == 0,
        "guard": "iec60865_busbar_natural_frequency",
        "j_m4": j_m4,
        "m_prime_kg_m": m_prime_kg_m,
        "fc_hz": fc_hz,
        "resonance_safe": exact_safe,
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Guard 3: ASME B31.3 Cryogenic Contraction & Guided-Cantilever Leg Sizing
# ---------------------------------------------------------------------------
def check_asme_b313_cryo_contraction_leg(
    pipe_length_mm: float,
    t_install_c: float,
    t_op_c: float,
    alpha_mean_per_k: float,
    youngs_modulus_mpa: float,
    outer_diam_mm: float,
    allowable_stress_sa_mpa: float,
    reported_delta_l_mm: Optional[float] = None,
    reported_l_leg_mm: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify cryogenic thermal contraction and M.W. Kellogg guided-cantilever leg length."""
    if any(v <= 0.0 for v in (pipe_length_mm, alpha_mean_per_k, youngs_modulus_mpa, outer_diam_mm, allowable_stress_sa_mpa)):
        return {"ok": False, "guard": "asme_b313_cryo_contraction_leg", "violations": ["invalid_nonpositive_input"]}

    delta_t_k = t_op_c - t_install_c
    delta_l_mm = alpha_mean_per_k * pipe_length_mm * delta_t_k
    abs_delta_mm = abs(delta_l_mm)
    l_leg_mm = math.sqrt((3.0 * youngs_modulus_mpa * outer_diam_mm * abs_delta_mm) / allowable_stress_sa_mpa)

    violations: List[str] = []
    if reported_delta_l_mm is not None and _rel_err(abs(reported_delta_l_mm), abs_delta_mm) > rel_tol:
        violations.append(f"delta_l_mismatch: reported={reported_delta_l_mm:.4f} exact={delta_l_mm:.4f}")
    if reported_l_leg_mm is not None and _rel_err(reported_l_leg_mm, l_leg_mm) > rel_tol:
        no_factor3_leg = math.sqrt((youngs_modulus_mpa * outer_diam_mm * abs_delta_mm) / allowable_stress_sa_mpa)
        tag = "l_leg_mismatch"
        if _rel_err(reported_l_leg_mm, no_factor3_leg) <= 0.03:
            tag = "omitted_factor_3_overstress_trap"
        violations.append(f"{tag}: reported={reported_l_leg_mm:.2f} exact={l_leg_mm:.2f}")

    return {
        "ok": len(violations) == 0,
        "guard": "asme_b313_cryo_contraction_leg",
        "delta_l_mm": delta_l_mm,
        "abs_delta_mm": abs_delta_mm,
        "l_leg_mm": l_leg_mm,
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Guard 4: WRC-107/537 Nozzle Bounds & ASME VIII Div. 2 Stress Categorization
# ---------------------------------------------------------------------------
def check_wrc107_537_nozzle_asme_viii2_stress(
    shell_mean_radius_rm_mm: float,
    shell_thickness_t_mm: float,
    nozzle_outer_radius_ro_mm: float,
    sm_mpa: float,
    pl_mpa: float,
    pb_mpa: float,
    q_mpa: float,
    reported_wrc_valid: Optional[bool] = None,
    reported_stress_pass: Optional[bool] = None,
) -> Dict[str, Any]:
    """Verify WRC-107/537 dimensionless bounds (gamma, beta) and ASME VIII Div. 2 stress limits."""
    if any(v <= 0.0 for v in (shell_mean_radius_rm_mm, shell_thickness_t_mm, nozzle_outer_radius_ro_mm, sm_mpa)):
        return {"ok": False, "guard": "wrc107_537_nozzle_asme_viii2_stress", "violations": ["invalid_nonpositive_input"]}
    if any(v < 0.0 for v in (pl_mpa, pb_mpa, q_mpa)):
        return {"ok": False, "guard": "wrc107_537_nozzle_asme_viii2_stress", "violations": ["negative_stress_input"]}

    gamma = shell_mean_radius_rm_mm / shell_thickness_t_mm
    beta = nozzle_outer_radius_ro_mm / shell_mean_radius_rm_mm
    wrc_valid = (5.0 <= gamma <= 300.0) and (beta <= 0.50)

    pl_pb = pl_mpa + pb_mpa
    pl_pb_q = pl_mpa + pb_mpa + q_mpa
    limit_15sm = 1.5 * sm_mpa
    limit_30sm = 3.0 * sm_mpa
    stress_pass = (pl_mpa <= limit_15sm) and (pl_pb <= limit_15sm) and (pl_pb_q <= limit_30sm)

    violations: List[str] = []
    if reported_wrc_valid is not None and reported_wrc_valid != wrc_valid:
        violations.append(f"wrc_validity_mismatch: reported={reported_wrc_valid} exact={wrc_valid} (gamma={gamma:.2f}, beta={beta:.4f})")
    if reported_stress_pass is not None and reported_stress_pass != stress_pass:
        tag = "stress_verdict_mismatch"
        if reported_stress_pass and (pl_pb > limit_15sm) and (pl_pb <= limit_30sm):
            tag = "pl_pb_compared_to_3sm_instead_of_1_5sm_trap"
        violations.append(f"{tag}: reported={reported_stress_pass} exact={stress_pass} (PL+Pb={pl_pb:.1f} vs 1.5Sm={limit_15sm:.1f})")

    return {
        "ok": len(violations) == 0,
        "guard": "wrc107_537_nozzle_asme_viii2_stress",
        "gamma": gamma,
        "beta": beta,
        "wrc_valid": wrc_valid,
        "pl_pb_mpa": pl_pb,
        "pl_pb_q_mpa": pl_pb_q,
        "limit_15sm_mpa": limit_15sm,
        "limit_30sm_mpa": limit_30sm,
        "stress_pass": stress_pass,
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Guard 5: E-RWSC Anytime-Valid Multi-Answer Alpha-Spending (arXiv:2611.26413)
# ---------------------------------------------------------------------------
def check_erwsc_alpha_spending_early_stop(
    wealth_en: float,
    first_seen_rank_j: int,
    alpha: float = 0.10,
    reported_certify: Optional[bool] = None,
    reported_threshold: Optional[float] = None,
    rel_tol: float = 1e-6,
) -> Dict[str, Any]:
    """Verify E-RWSC Theorem 1 / Eq. 8 union-bound alpha-spending early-stop rule."""
    if not (0.0 < alpha < 1.0) or first_seen_rank_j < 1 or wealth_en < 0.0:
        return {"ok": False, "guard": "erwsc_alpha_spending_early_stop", "violations": ["invalid_erwsc_input"]}

    pi_j = 1.0 / (first_seen_rank_j * (first_seen_rank_j + 1))
    exact_threshold = 1.0 / (alpha * pi_j)  # == j * (j + 1) / alpha
    exact_certify = wealth_en >= exact_threshold

    violations: List[str] = []
    if reported_threshold is not None and _rel_err(reported_threshold, exact_threshold) > rel_tol:
        violations.append(f"threshold_mismatch: reported={reported_threshold:.4f} exact={exact_threshold:.4f}")
    if reported_certify is not None and reported_certify != exact_certify:
        naive_threshold = 1.0 / alpha
        tag = "certify_decision_mismatch"
        if reported_certify and (wealth_en >= naive_threshold) and (wealth_en < exact_threshold):
            tag = "omitted_pi_j_alpha_spending_premature_stop_trap"
        violations.append(f"{tag}: reported={reported_certify} exact={exact_certify} (E={wealth_en:.4f}, thr={exact_threshold:.2f})")

    return {
        "ok": len(violations) == 0,
        "guard": "erwsc_alpha_spending_early_stop",
        "pi_j": pi_j,
        "exact_threshold": exact_threshold,
        "exact_certify": exact_certify,
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Guard 6: E-RWSC Admissible Kelly Stake Cap & Anti-Ruin Floor (arXiv:2611.26413)
# ---------------------------------------------------------------------------
def check_erwsc_kelly_anti_ruin_stake(
    theta_hat: float,
    agreement_x: int,
    p_dagger: float = 0.50,
    c_cap: float = 0.80,
    reported_lambda: Optional[float] = None,
    reported_multiplier: Optional[float] = None,
    rel_tol: float = 1e-4,
) -> Dict[str, Any]:
    """Verify E-RWSC Section 3 / Prop. 1 clipped Kelly bet and anti-ruin floor M >= 1 - c."""
    if not (0.50 <= p_dagger < 1.0) or not (0.0 < c_cap < 1.0) or agreement_x not in (0, 1):
        return {"ok": False, "guard": "erwsc_kelly_anti_ruin_stake", "violations": ["invalid_kelly_input"]}
    if not (0.0 <= theta_hat <= 1.0):
        return {"ok": False, "guard": "erwsc_kelly_anti_ruin_stake", "violations": ["theta_hat_out_of_bounds"]}

    raw_lambda = (theta_hat - p_dagger) / (p_dagger * (1.0 - p_dagger))
    max_admissible_lambda = c_cap / p_dagger
    exact_lambda = min(max(raw_lambda, 0.0), max_admissible_lambda)
    exact_mult = 1.0 + exact_lambda * (agreement_x - p_dagger)
    floor_mult = 1.0 - c_cap

    violations: List[str] = []
    if reported_lambda is not None:
        if reported_lambda > max_admissible_lambda + 1e-9:
            violations.append(f"unclipped_kelly_exceeds_anti_ruin_cap: reported={reported_lambda:.4f} cap={max_admissible_lambda:.4f}")
        elif _rel_err(reported_lambda, exact_lambda) > rel_tol:
            violations.append(f"lambda_mismatch: reported={reported_lambda:.4f} exact={exact_lambda:.4f}")
    if reported_multiplier is not None:
        if reported_multiplier < floor_mult - 1e-9:
            tag = "all_in_permanent_ruin_trap" if reported_multiplier <= 1e-9 else "anti_ruin_floor_violated"
            violations.append(f"{tag}: reported_mult={reported_multiplier:.4f} floor={floor_mult:.4f}")
        elif _rel_err(reported_multiplier, exact_mult) > rel_tol:
            violations.append(f"multiplier_mismatch: reported={reported_multiplier:.4f} exact={exact_mult:.4f}")

    return {
        "ok": len(violations) == 0,
        "guard": "erwsc_kelly_anti_ruin_stake",
        "raw_lambda": raw_lambda,
        "exact_lambda": exact_lambda,
        "exact_multiplier": exact_mult,
        "anti_ruin_floor": floor_mult,
        "violations": violations,
    }


def run_wave126_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch any Wave 126 guard payloads present in a verification bundle."""
    results: List[Dict[str, Any]] = []
    dispatch = [
        ("busbar_short_circuit", check_iec60865_busbar_short_circuit_stress),
        ("busbar_frequency", check_iec60865_busbar_natural_frequency),
        ("cryo_contraction_leg", check_asme_b313_cryo_contraction_leg),
        ("wrc107_nozzle_stress", check_wrc107_537_nozzle_asme_viii2_stress),
        ("erwsc_early_stop", check_erwsc_alpha_spending_early_stop),
        ("erwsc_kelly_stake", check_erwsc_kelly_anti_ruin_stake),
    ]
    for key, fn in dispatch:
        if key in payload and isinstance(payload[key], dict):
            results.append(fn(**payload[key]))
    all_ok = all(r["ok"] for r in results)
    return {"wave": 126, "version": "v10.113", "ok": all_ok, "checked": len(results), "results": results}


def selftest() -> Tuple[int, int]:
    """Run 12 deterministic checks (6 PASS + 6 sabotage FAIL)."""
    checks: List[Tuple[str, bool]] = []

    # 1. Busbar SC PASS (exact Al 6063-T6 benchmark: utilization 138.04% -> FAIL design, accurately reported)
    r1 = check_iec60865_busbar_short_circuit_stress(
        ik3_rms_a=40_000.0, r_over_x=0.10, span_l_m=2.0, phase_spacing_am_m=0.20,
        section_modulus_z_m3=12.0e-6, rp02_pa=170.0e6, beta=1.0, q_plastic=1.5, v_sigma_vr=1.0,
        reported_ip3_a=98_768.78, reported_fm3_n=16_896.63, reported_sigma_m_pa=352.0131e6, reported_pass=False,
    )
    checks.append(("G1_PASS_busbar_sc", r1["ok"] and abs(r1["fm3_n"] - 16_896.63) < 0.1))

    # 2. Busbar SC FAIL (RMS trap: 2,771.28 N instead of 16,896.63 N -> -83.60%)
    r2 = check_iec60865_busbar_short_circuit_stress(
        ik3_rms_a=40_000.0, r_over_x=0.10, span_l_m=2.0, phase_spacing_am_m=0.20,
        section_modulus_z_m3=12.0e-6, rp02_pa=170.0e6,
        reported_fm3_n=2_771.28, reported_pass=True,
    )
    checks.append(("G1_FAIL_rms_trap", (not r2["ok"]) and any("rms_instead_of_peak_ip3_trap" in v for v in r2["violations"])))

    # 3. Busbar Natural Frequency PASS (13.1213 Hz safe outside 50/100 Hz bands)
    r3 = check_iec60865_busbar_natural_frequency(
        youngs_modulus_pa=70.0e9, outer_diam_m=0.080, inner_diam_m=0.068,
        density_kg_m3=2700.0, span_l_m=4.0, c_f=math.pi / 2.0, system_freq_hz=50.0,
        reported_fc_hz=13.1213, reported_resonance_safe=True,
    )
    checks.append(("G2_PASS_busbar_fc", r3["ok"] and abs(r3["fc_hz"] - 13.1213) < 1e-3))

    # 4. Busbar Natural Frequency FAIL (solid J on hollow m' -> 18.9787 Hz, +44.64%)
    r4 = check_iec60865_busbar_natural_frequency(
        youngs_modulus_pa=70.0e9, outer_diam_m=0.080, inner_diam_m=0.068,
        density_kg_m3=2700.0, span_l_m=4.0, c_f=math.pi / 2.0, system_freq_hz=50.0,
        reported_fc_hz=18.9787,
    )
    checks.append(("G2_FAIL_solid_j_trap", (not r4["ok"]) and any("solid_inertia_on_hollow_tube_trap" in v for v in r4["violations"])))

    # 5. Cryogenic 304L DN150 PASS (DeltaL = -118.3680 mm, L_leg = 7464.72 mm)
    r5 = check_asme_b313_cryo_contraction_leg(
        pipe_length_mm=40_000.0, t_install_c=20.0, t_op_c=-196.0, alpha_mean_per_k=13.7e-6,
        youngs_modulus_mpa=193_000.0, outer_diam_mm=168.3, allowable_stress_sa_mpa=207.0,
        reported_delta_l_mm=-118.3680, reported_l_leg_mm=7_464.72,
    )
    checks.append(("G3_PASS_cryo_leg", r5["ok"] and abs(r5["l_leg_mm"] - 7_464.72) < 0.05))

    # 6. Cryogenic 304L FAIL (omitted factor 3 -> 4309.76 mm, -42.26% & 3x overstress)
    r6 = check_asme_b313_cryo_contraction_leg(
        pipe_length_mm=40_000.0, t_install_c=20.0, t_op_c=-196.0, alpha_mean_per_k=13.7e-6,
        youngs_modulus_mpa=193_000.0, outer_diam_mm=168.3, allowable_stress_sa_mpa=207.0,
        reported_l_leg_mm=4_309.76,
    )
    checks.append(("G3_FAIL_omit_3_trap", (not r6["ok"]) and any("omitted_factor_3_overstress_trap" in v for v in r6["violations"])))

    # 7. WRC-107/537 & ASME VIII-2 PASS (gamma=50, beta=0.15, PL+Pb=195<=207, PL+Pb+Q=375<=414)
    r7 = check_wrc107_537_nozzle_asme_viii2_stress(
        shell_mean_radius_rm_mm=1000.0, shell_thickness_t_mm=20.0, nozzle_outer_radius_ro_mm=150.0,
        sm_mpa=138.0, pl_mpa=120.0, pb_mpa=75.0, q_mpa=180.0,
        reported_wrc_valid=True, reported_stress_pass=True,
    )
    checks.append(("G4_PASS_wrc107", r7["ok"]))

    # 8. WRC-107/537 & ASME VIII-2 FAIL (beta=0.65 > 0.50 & PL+Pb=260 > 207 falsely passed vs 3Sm)
    r8 = check_wrc107_537_nozzle_asme_viii2_stress(
        shell_mean_radius_rm_mm=1000.0, shell_thickness_t_mm=20.0, nozzle_outer_radius_ro_mm=650.0,
        sm_mpa=138.0, pl_mpa=160.0, pb_mpa=100.0, q_mpa=100.0,
        reported_wrc_valid=True, reported_stress_pass=True,
    )
    checks.append(("G4_FAIL_beta_and_3sm_trap", (not r8["ok"]) and len(r8["violations"]) == 2))

    # 9. E-RWSC Alpha-Spending PASS (J=1, alpha=0.10, thr=20.0, E9=1.4^9=20.661047 -> certify=True)
    r9 = check_erwsc_alpha_spending_early_stop(
        wealth_en=1.40 ** 9, first_seen_rank_j=1, alpha=0.10,
        reported_certify=True, reported_threshold=20.0,
    )
    checks.append(("G5_PASS_erwsc_stop", r9["ok"]))

    # 10. E-RWSC Alpha-Spending FAIL (J=2, E8=14.7579 falsely stopped using naive 1/alpha=10 instead of 60)
    r10 = check_erwsc_alpha_spending_early_stop(
        wealth_en=1.40 ** 8, first_seen_rank_j=2, alpha=0.10,
        reported_certify=True,
    )
    checks.append(("G5_FAIL_naive_alpha_trap", (not r10["ok"]) and any("omitted_pi_j_alpha_spending_premature_stop_trap" in v for v in r10["violations"])))

    # 11. E-RWSC Kelly Anti-Ruin PASS (theta=0.70, lam=0.80, X=0 -> mult=0.60 >= 0.20)
    r11 = check_erwsc_kelly_anti_ruin_stake(
        theta_hat=0.70, agreement_x=0, p_dagger=0.50, c_cap=0.80,
        reported_lambda=0.80, reported_multiplier=0.60,
    )
    checks.append(("G6_PASS_kelly_admissible", r11["ok"]))

    # 12. E-RWSC Kelly Anti-Ruin FAIL (theta=0.95, all-in lam=2.0 -> mult=0.0 permanent ruin)
    r12 = check_erwsc_kelly_anti_ruin_stake(
        theta_hat=0.95, agreement_x=0, p_dagger=0.50, c_cap=0.80,
        reported_lambda=2.00, reported_multiplier=0.00,
    )
    checks.append(("G6_FAIL_all_in_ruin_trap", (not r12["ok"]) and any("all_in_permanent_ruin_trap" in v for v in r12["violations"])))

    passed = sum(1 for _, ok in checks if ok)
    total = len(checks)
    for name, ok in checks:
        if not ok:
            print(f"FAIL: {name}")
    print(f"WAVE 126 (v10.113) SELFTEST {'PASSED' if passed == total else 'FAILED'}: {passed}/{total} checks OK")
    return passed, total


if __name__ == "__main__":
    p, t = selftest()
    raise SystemExit(0 if p == t else 1)
