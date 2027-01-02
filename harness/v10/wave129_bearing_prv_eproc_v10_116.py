"""APEX-HERMES v10.116 (Wave 129) — Deterministic Physical & Test-Time Scaling Guards.

Strictly non-Kaggle grounded guards:
1. AASHTO LRFD Bridge Design Specifications 9th Ed. §14.7.5 (Method B) —
   Steel-Laminated Elastomeric Bridge Bearings (combined strain & stability/buckling).
2. API Standard 520 Part I (10th Ed., SI) —
   Gas/Vapor Pressure Relief Valve (PRV) Sizing (critical & subcritical flow).
3. Agbeyegbe & Agbeyegbe (arXiv:2611.26592v1, 2026-11-19) —
   Anytime-Valid Self-Consistency Certification & Correlated Rollout ESS Budget Guard.

Pure Python stdlib only. Zero external dependencies.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# Standard API 526 effective discharge areas (mm^2)
API526_ORIFICES_MM2: Tuple[Tuple[str, float], ...] = (
    ("D", 71.0),
    ("E", 126.0),
    ("F", 198.0),
    ("G", 325.0),
    ("H", 506.0),
    ("J", 830.0),
    ("K", 1186.0),
    ("L", 1841.0),
    ("M", 2323.0),
    ("N", 2800.0),
    ("P", 4116.0),
    ("Q", 7129.0),
    ("R", 10323.0),
    ("T", 16774.0),
)


def _select_api526_orifice(area_mm2: float) -> Optional[Tuple[str, float]]:
    for letter, area in API526_ORIFICES_MM2:
        if area >= area_mm2:
            return (letter, area)
    return None


def guard_elastomeric_bearing_strain_aashto_14_7_5(
    L: float,
    W: float,
    h_ri: float,
    n_eff: float,
    h_rt: float,
    G_min: float,
    P_st: float,
    P_cy: float,
    theta_st: float,
    theta_cy: float,
    delta_st: float,
    delta_cy: float,
    F_y: float,
    delta_F_th: float,
    claimed_gamma_comb: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """AASHTO LRFD §14.7.5.3.2, §14.7.5.3.3, §14.7.5.3.5 Rectangular Bearing Guard.

    Consistent USCS (in, kips, ksi) or SI (mm, N, MPa) units.
    Catches silent LLM traps:
      - Omitting 1.75 cyclic amplification factor (-18% to -19% unconservative)
      - Substituting h_rt for single interior layer thickness h_ri (6x-10x blowup)
      - Omitting 1/n_eff in rotational strain gamma_r
    """
    if min(L, W, h_ri, n_eff, h_rt, G_min, F_y, delta_F_th) <= 0.0:
        raise ValueError("Geometric, material, and strength parameters must be positive.")

    area = L * W
    S_i = (L * W) / (2.0 * h_ri * (L + W))
    sigma_st = P_st / area
    sigma_cy = P_cy / area
    sigma_s = sigma_st + sigma_cy

    delta_total = abs(delta_st) + abs(delta_cy)
    shear_geom_ok = h_rt >= 2.0 * delta_total

    D_a = 1.4  # Rectangular pad
    D_r = 0.5  # Rectangular pad

    gamma_a_st = D_a * sigma_st / (G_min * S_i)
    gamma_a_cy = D_a * sigma_cy / (G_min * S_i)
    gamma_r_st = D_r * ((L / h_ri) ** 2) * (abs(theta_st) / n_eff)
    gamma_r_cy = D_r * ((L / h_ri) ** 2) * (abs(theta_cy) / n_eff)
    gamma_s_st = abs(delta_st) / h_rt
    gamma_s_cy = abs(delta_cy) / h_rt

    gamma_st_sum = gamma_a_st + gamma_r_st + gamma_s_st
    gamma_cy_sum = gamma_a_cy + gamma_r_cy + gamma_s_cy
    gamma_comb = gamma_st_sum + 1.75 * gamma_cy_sum

    # Steel shim thickness (§14.7.5.3.5)
    h_s_service = 3.0 * h_ri * sigma_s / F_y
    h_s_fatigue = 2.0 * h_ri * sigma_cy / delta_F_th
    h_s_req = max(h_s_service, h_s_fatigue)

    flags: List[str] = []
    if not shear_geom_ok:
        flags.append(f"SHEAR_DEFORM_FAIL: h_rt={h_rt:.4f} < 2*delta_s={2.0*delta_total:.4f}")
    if gamma_a_st > 3.0:
        flags.append(f"STATIC_AXIAL_STRAIN_EXCEEDED: gamma_a_st={gamma_a_st:.4f} > 3.0")
    if gamma_comb > 5.0:
        flags.append(f"COMBINED_STRAIN_EXCEEDED: gamma_comb={gamma_comb:.4f} > 5.0")

    claim_match = True
    if claimed_gamma_comb is not None:
        rel_err = abs(claimed_gamma_comb - gamma_comb) / max(gamma_comb, 1e-12)
        if rel_err > rel_tol:
            claim_match = False
            no_175 = gamma_st_sum + gamma_cy_sum
            if abs(claimed_gamma_comb - no_175) / max(no_175, 1e-12) <= 0.02:
                flags.append("TRAP_OMITTED_1_75_CYCLIC_FACTOR")
            else:
                flags.append(
                    f"CLAIMED_GAMMA_MISMATCH: claimed={claimed_gamma_comb:.4f} vs exact={gamma_comb:.4f}"
                )

    return {
        "pass": len(flags) == 0,
        "S_i": S_i,
        "sigma_st": sigma_st,
        "sigma_cy": sigma_cy,
        "sigma_s": sigma_s,
        "gamma_a_st": gamma_a_st,
        "gamma_a_cy": gamma_a_cy,
        "gamma_r_st": gamma_r_st,
        "gamma_r_cy": gamma_r_cy,
        "gamma_s_st": gamma_s_st,
        "gamma_s_cy": gamma_s_cy,
        "gamma_comb": gamma_comb,
        "h_s_req": h_s_req,
        "shear_geom_ok": shear_geom_ok,
        "claim_match": claim_match,
        "flags": flags,
    }


def guard_elastomeric_bearing_stability_aashto_14_7_5_3_4(
    L: float,
    W: float,
    h_ri: float,
    h_rt: float,
    G_min: float,
    sigma_s: float,
    fixed_against_translation: bool = False,
    claimed_sigma_allow: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """AASHTO LRFD §14.7.5.3.4 Stability (Buckling) Limit Guard.

    Enforces:
      - Interchange L and W if L > W
      - Free to translate (Eq. 14.7.5.3.4-4): sigma_s <= G*S_i / (2A - B) when 2A > B
      - Fixed against translation (Eq. 14.7.5.3.4-5): sigma_s <= G*S_i / (A - B) when A > B
      - Catches non-AASHTO 2*G*S_i/(2A - B) fixed-translation denominator trap.
    """
    if min(L, W, h_ri, h_rt, G_min) <= 0.0 or sigma_s < 0.0:
        raise ValueError("Invalid bearing stability inputs.")

    L_stab, W_stab = (W, L) if L > W else (L, W)
    S_i = (L_stab * W_stab) / (2.0 * h_ri * (L_stab + W_stab))

    A = (1.92 * h_rt / L_stab) / math.sqrt(1.0 + 2.0 * L_stab / W_stab)
    B = 2.67 / ((S_i + 2.0) * (1.0 + L_stab / (4.0 * W_stab)))

    denom = (A - B) if fixed_against_translation else (2.0 * A - B)
    unconditionally_stable = denom <= 0.0
    sigma_allow = float("inf") if unconditionally_stable else (G_min * S_i) / denom

    flags: List[str] = []
    if not unconditionally_stable and sigma_s > sigma_allow:
        flags.append(
            f"STABILITY_BUCKLING_FAIL: sigma_s={sigma_s:.4f} > sigma_allow={sigma_allow:.4f}"
        )

    claim_match = True
    if claimed_sigma_allow is not None and not unconditionally_stable:
        rel_err = abs(claimed_sigma_allow - sigma_allow) / max(sigma_allow, 1e-12)
        if rel_err > rel_tol:
            claim_match = False
            if fixed_against_translation and (2.0 * A - B) > 0.0:
                wrong_fixed = 2.0 * G_min * S_i / (2.0 * A - B)
                if abs(claimed_sigma_allow - wrong_fixed) / max(wrong_fixed, 1e-12) <= 0.02:
                    flags.append("TRAP_FIXED_STABILITY_WRONG_2A_MINUS_B_DENOM")
                else:
                    flags.append(
                        f"CLAIMED_STABILITY_MISMATCH: claimed={claimed_sigma_allow:.4f} vs exact={sigma_allow:.4f}"
                    )
            else:
                flags.append(
                    f"CLAIMED_STABILITY_MISMATCH: claimed={claimed_sigma_allow:.4f} vs exact={sigma_allow:.4f}"
                )

    return {
        "pass": len(flags) == 0,
        "L_stab": L_stab,
        "W_stab": W_stab,
        "S_i": S_i,
        "A": A,
        "B": B,
        "unconditionally_stable": unconditionally_stable,
        "sigma_allow": sigma_allow,
        "claim_match": claim_match,
        "flags": flags,
    }


def guard_prv_gas_critical_api520(
    W_kg_h: float,
    M_kg_kmol: float,
    k: float,
    T_K: float,
    Z: float,
    P_set_kPag: float,
    overpressure_frac: float = 0.10,
    P_atm_kPa: float = 101.325,
    P2_kPaa: float = 101.325,
    K_d: float = 0.975,
    K_b: float = 1.0,
    K_c: float = 1.0,
    claimed_area_mm2: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """API 520 Part I (10th Ed., SI) Critical Gas/Vapor PRV Sizing Guard.

    Enforces:
      - Absolute pressure P1 = P_set_kPag*(1 + overpressure) + P_atm_kPa
      - Absolute temperature T_K > 150 K (guards against Celsius input)
      - Critical regime check P2 <= P_cf = P1 * (2/(k+1))^(k/(k-1))
      - Real-gas applicability check (0.8 <= Z <= 1.1)
    """
    if min(W_kg_h, M_kg_kmol, Z, K_d, K_b, K_c) <= 0.0 or k <= 1.0:
        raise ValueError("Invalid PRV physical parameters.")

    flags: List[str] = []
    if T_K < 150.0:
        flags.append(f"TRAP_TEMP_LIKELY_CELSIUS_NOT_KELVIN: T_K={T_K:.2f}")
    if not (0.8 <= Z <= 1.1):
        flags.append(f"REAL_GAS_ANNEX_B_REQUIRED: Z={Z:.3f} outside [0.8, 1.1]")

    P1_kPaa = P_set_kPag * (1.0 + overpressure_frac) + P_atm_kPa
    r_crit = (2.0 / (k + 1.0)) ** (k / (k - 1.0))
    P_cf_kPaa = r_crit * P1_kPaa
    is_critical = P2_kPaa <= P_cf_kPaa
    if not is_critical:
        flags.append(
            f"REGIME_MISMATCH_SUBCRITICAL: P2={P2_kPaa:.2f} > P_cf={P_cf_kPaa:.2f} kPaa"
        )

    C = 0.03948 * math.sqrt(k * ((2.0 / (k + 1.0)) ** ((k + 1.0) / (k - 1.0))))
    area_mm2 = (W_kg_h / (C * K_d * P1_kPaa * K_b * K_c)) * math.sqrt(
        (T_K * Z) / M_kg_kmol
    )
    orifice = _select_api526_orifice(area_mm2)

    claim_match = True
    if claimed_area_mm2 is not None:
        rel_err = abs(claimed_area_mm2 - area_mm2) / max(area_mm2, 1e-12)
        if rel_err > rel_tol:
            claim_match = False
            P1_gauge = P_set_kPag * (1.0 + overpressure_frac)
            area_gauge = (W_kg_h / (C * K_d * P1_gauge * K_b * K_c)) * math.sqrt(
                (T_K * Z) / M_kg_kmol
            )
            if abs(claimed_area_mm2 - area_gauge) / max(area_gauge, 1e-12) <= 0.02:
                flags.append("TRAP_GAUGE_PRESSURE_INSTEAD_OF_ABSOLUTE")
            else:
                flags.append(
                    f"CLAIMED_AREA_MISMATCH: claimed={claimed_area_mm2:.2f} vs exact={area_mm2:.2f} mm2"
                )

    return {
        "pass": len(flags) == 0,
        "P1_kPaa": P1_kPaa,
        "r_crit": r_crit,
        "P_cf_kPaa": P_cf_kPaa,
        "is_critical": is_critical,
        "C": C,
        "area_mm2": area_mm2,
        "api526_orifice": orifice[0] if orifice else "EXCEEDS_T",
        "api526_area_mm2": orifice[1] if orifice else None,
        "claim_match": claim_match,
        "flags": flags,
    }


def guard_prv_gas_subcritical_api520(
    W_kg_h: float,
    M_kg_kmol: float,
    k: float,
    T_K: float,
    Z: float,
    P_set_kPag: float,
    P2_kPaa: float,
    overpressure_frac: float = 0.10,
    P_atm_kPa: float = 101.325,
    K_d: float = 0.975,
    K_c: float = 1.0,
    claimed_area_mm2: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """API 520 Part I (10th Ed., SI Eq. 19 & Eq. 22) Subcritical Gas/Vapor PRV Guard.

    Enforces exact SI constant 17.9 in the NUMERATOR:
      A_sub = (17.9 * W) / (F2 * Kd * Kc) * sqrt((T * Z) / (M * P1 * (P1 - P2)))
    Catches the catastrophic 17.9-in-denominator trap (-99.69% / 320.41x undersizing)
    and critical-equation-on-subcritical-flow trap (-12.93% undersizing).
    """
    if min(W_kg_h, M_kg_kmol, Z, K_d, K_c) <= 0.0 or k <= 1.0:
        raise ValueError("Invalid PRV subcritical inputs.")

    flags: List[str] = []
    if T_K < 150.0:
        flags.append(f"TRAP_TEMP_LIKELY_CELSIUS_NOT_KELVIN: T_K={T_K:.2f}")

    P1_kPaa = P_set_kPag * (1.0 + overpressure_frac) + P_atm_kPa
    if P2_kPaa >= P1_kPaa:
        raise ValueError("Backpressure P2 must be strictly less than P1.")

    r_crit = (2.0 / (k + 1.0)) ** (k / (k - 1.0))
    r = P2_kPaa / P1_kPaa
    is_subcritical = r > r_crit
    if not is_subcritical:
        flags.append(f"REGIME_MISMATCH_CRITICAL: r={r:.4f} <= r_crit={r_crit:.4f}")

    F2 = math.sqrt(
        (k / (k - 1.0)) * (r ** (2.0 / k)) * ((1.0 - r ** ((k - 1.0) / k)) / (1.0 - r))
    )
    # Exact API 520 Part I Eq. 19 (SI): 17.9 in NUMERATOR
    area_mm2 = (17.9 * W_kg_h / (F2 * K_d * K_c)) * math.sqrt(
        (T_K * Z) / (M_kg_kmol * P1_kPaa * (P1_kPaa - P2_kPaa))
    )
    # Cross-check with Eq. 24 K_b equivalence
    C = 0.03948 * math.sqrt(k * ((2.0 / (k + 1.0)) ** ((k + 1.0) / (k - 1.0))))
    K_b_eq24 = math.sqrt(
        ((2.0 * k / (k - 1.0)) * (r ** (2.0 / k) - r ** ((k + 1.0) / k)))
        / (k * ((2.0 / (k + 1.0)) ** ((k + 1.0) / (k - 1.0))))
    )
    area_crit_naive = (W_kg_h / (C * K_d * P1_kPaa * K_c)) * math.sqrt(
        (T_K * Z) / M_kg_kmol
    )
    orifice = _select_api526_orifice(area_mm2)

    claim_match = True
    if claimed_area_mm2 is not None:
        rel_err = abs(claimed_area_mm2 - area_mm2) / max(area_mm2, 1e-12)
        if rel_err > rel_tol:
            claim_match = False
            area_denom_bug = area_mm2 / (17.9 * 17.9)
            if abs(claimed_area_mm2 - area_denom_bug) / max(area_denom_bug, 1e-12) <= 0.02:
                flags.append("TRAP_17_9_IN_DENOMINATOR_320X_UNDERSIZE")
            elif abs(claimed_area_mm2 - area_crit_naive) / max(area_crit_naive, 1e-12) <= 0.02:
                flags.append("TRAP_CRITICAL_EQ_APPLIED_TO_SUBCRITICAL_FLOW")
            else:
                flags.append(
                    f"CLAIMED_AREA_MISMATCH: claimed={claimed_area_mm2:.2f} vs exact={area_mm2:.2f} mm2"
                )

    return {
        "pass": len(flags) == 0,
        "P1_kPaa": P1_kPaa,
        "r": r,
        "r_crit": r_crit,
        "is_subcritical": is_subcritical,
        "F2": F2,
        "K_b_eq24": K_b_eq24,
        "area_mm2": area_mm2,
        "api526_orifice": orifice[0] if orifice else "EXCEEDS_T",
        "api526_area_mm2": orifice[1] if orifice else None,
        "claim_match": claim_match,
        "flags": flags,
    }


def guard_ess_correlated_rollout_budget_2611_26592(
    n: int,
    Q: int,
    rho: float,
    sigma2: float = 1.0,
    sat_cap: float = 0.85,
    min_marginal_gain: float = 0.05,
    require_population_optimal: bool = False,
) -> Dict[str, Any]:
    """Effective Sample Size & Rollout Allocation Guard (arXiv:2611.26592v1).

    Implements Proposition 3.3, Theorem 5.1 (Information Saturation: n_eff -> 1/rho),
    and Proposition 6.3 (variance-minimizing budget allocation under N = Q*n is n = 1).
    """
    if n < 1 or Q < 1 or not (0.0 <= rho <= 1.0) or sigma2 <= 0.0:
        raise ValueError("Invalid ESS allocation parameters.")

    n_eff = n / (1.0 + (n - 1) * rho)
    n_eff_next = (n + 1) / (1.0 + n * rho)
    marginal_gain = n_eff_next - n_eff
    cap = float("inf") if rho == 0.0 else (1.0 / rho)
    saturation = 0.0 if rho == 0.0 else (n_eff / cap)
    vif = 1.0 + (n - 1) * rho

    sigma_B2 = rho * sigma2
    sigma_W2 = (1.0 - rho) * sigma2
    N = Q * n
    var_pooled = (n * sigma_B2 + sigma_W2) / N
    var_opt_n1 = (sigma_B2 + sigma_W2) / N

    flags: List[str] = []
    if rho > 0.0 and saturation >= sat_cap:
        flags.append(f"ESS_SATURATED: {saturation:.4%} >= {sat_cap:.0%}")
    if marginal_gain < min_marginal_gain:
        flags.append(f"LOW_MARGINAL_GAIN: {marginal_gain:.6f} < {min_marginal_gain}")
    if require_population_optimal and rho > 0.0 and n > 1:
        flags.append(f"SUBOPTIMAL_ALLOCATION: n={n}>1, VIF={vif:.4f}x")

    return {
        "pass": len(flags) == 0,
        "allow_more_within_unit": len(flags) == 0,
        "n_eff": n_eff,
        "cap": cap,
        "saturation": saturation,
        "marginal_gain": marginal_gain,
        "vif": vif,
        "var_pooled": var_pooled,
        "var_opt_n1": var_opt_n1,
        "flags": flags,
    }


def guard_eprocess_realized_vs_pop_2611_26592(
    unit_streams: Sequence[Sequence[float]],
    claim_scope: str,
    lam: float = 0.5,
    epsilon: float = 0.05,
    B: float = 1.0,
    rho_est: float = 0.0,
) -> Dict[str, Any]:
    """Anytime-Valid E-Process Scope Guard (arXiv:2611.26592v1).

    Implements Theorem 2.2 (Ville), Proposition 4.1 (single-unit e-process failure under
    population null H_0^pop when rho > 0), Theorem 4.2 (realized-null validity), and
    Theorem 6.2 (prompt-level population validity).
    """
    if claim_scope not in ("realized", "population"):
        raise ValueError("claim_scope must be 'realized' or 'population'.")
    if not (0.0 < lam <= 1.0 / B) or not (0.0 < epsilon < 1.0) or len(unit_streams) < 1:
        raise ValueError("Invalid e-process guard parameters.")

    threshold = 1.0 / epsilon

    def _run_eprocess(xs: Sequence[float]) -> Tuple[float, Optional[int]]:
        M = 1.0
        first_cross: Optional[int] = None
        for idx, x in enumerate(xs, start=1):
            if abs(x) > B + 1e-12:
                raise ValueError(f"Observation |x|={abs(x)} exceeds bound B={B}.")
            M *= (1.0 + lam * x)
            if first_cross is None and M >= threshold:
                first_cross = idx
        return M, first_cross

    Q = len(unit_streams)
    if claim_scope == "realized":
        if Q != 1:
            raise ValueError("Realized-scope certification expects Q == 1 unit stream.")
        M_val, cross = _run_eprocess(unit_streams[0])
        return {
            "pass": M_val >= threshold,
            "certified": M_val >= threshold,
            "M": M_val,
            "threshold": threshold,
            "first_crossing_idx": cross,
            "silent_trap_detected": False,
            "flags": [] if M_val >= threshold else ["REALIZED_BELOW_THRESHOLD"],
        }

    # Population scope: must aggregate independent unit summaries U_q (Thm. 6.2)
    unit_means = [sum(s) / len(s) for s in unit_streams]
    M_Q, cross_Q = _run_eprocess(unit_means)
    M_single, cross_single = _run_eprocess(unit_streams[0])
    trap = Q == 1 and rho_est > 0.0 and M_single >= threshold and M_Q < threshold
    flags: List[str] = []
    if trap:
        flags.append("TRAP_SINGLE_UNIT_NOT_POPULATION_VALID")
    elif M_Q < threshold:
        flags.append("INSUFFICIENT_UNIT_EVIDENCE")

    return {
        "pass": M_Q >= threshold,
        "certified": M_Q >= threshold,
        "M_Q": M_Q,
        "M_single_unit": M_single,
        "threshold": threshold,
        "first_crossing_Q": cross_Q,
        "first_crossing_single_n": cross_single,
        "silent_trap_detected": trap,
        "flags": flags,
    }


def run_wave129_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified dispatcher for Wave 129 (v10.116) deterministic guards."""
    results: Dict[str, Any] = {}
    if "bearing_strain" in payload:
        results["bearing_strain"] = guard_elastomeric_bearing_strain_aashto_14_7_5(
            **payload["bearing_strain"]
        )
    if "bearing_stability" in payload:
        results["bearing_stability"] = guard_elastomeric_bearing_stability_aashto_14_7_5_3_4(
            **payload["bearing_stability"]
        )
    if "prv_critical" in payload:
        results["prv_critical"] = guard_prv_gas_critical_api520(**payload["prv_critical"])
    if "prv_subcritical" in payload:
        results["prv_subcritical"] = guard_prv_gas_subcritical_api520(
            **payload["prv_subcritical"]
        )
    if "ess_budget" in payload:
        results["ess_budget"] = guard_ess_correlated_rollout_budget_2611_26592(
            **payload["ess_budget"]
        )
    if "eprocess_cert" in payload:
        results["eprocess_cert"] = guard_eprocess_realized_vs_pop_2611_26592(
            **payload["eprocess_cert"]
        )
    results["all_pass"] = all(v["pass"] for v in results.values())
    return results


def _run_selftests() -> Tuple[int, int]:
    passed = 0
    total = 12

    # 1. Bearing strain PASS (Benchmark 1 USCS)
    r1 = guard_elastomeric_bearing_strain_aashto_14_7_5(
        L=10.0, W=24.0, h_ri=0.5, n_eff=6.0, h_rt=3.0, G_min=0.095,
        P_st=140.0, P_cy=65.0, theta_st=0.006, theta_cy=0.003,
        delta_st=1.0, delta_cy=0.25, F_y=36.0, delta_F_th=24.0,
        claimed_gamma_comb=3.0615,
    )
    assert r1["pass"] and abs(r1["gamma_comb"] - 3.061495) < 1e-4, r1
    passed += 1

    # 2. Bearing strain FAIL (Trap: omitted 1.75 cyclic factor)
    r2 = guard_elastomeric_bearing_strain_aashto_14_7_5(
        L=10.0, W=24.0, h_ri=0.5, n_eff=6.0, h_rt=3.0, G_min=0.095,
        P_st=140.0, P_cy=65.0, theta_st=0.006, theta_cy=0.003,
        delta_st=1.0, delta_cy=0.25, F_y=36.0, delta_F_th=24.0,
        claimed_gamma_comb=2.4999,
    )
    assert not r2["pass"] and "TRAP_OMITTED_1_75_CYCLIC_FACTOR" in r2["flags"], r2
    passed += 1

    # 3. Bearing stability PASS (Benchmark 2 SI fixed against translation)
    r3 = guard_elastomeric_bearing_stability_aashto_14_7_5_3_4(
        L=200.0, W=500.0, h_ri=10.0, h_rt=100.0, G_min=0.80,
        sigma_s=9.0, fixed_against_translation=True, claimed_sigma_allow=12.6968,
    )
    assert r3["pass"] and abs(r3["sigma_allow"] - 12.696754) < 1e-3, r3
    passed += 1

    # 4. Bearing stability FAIL (Trap: free translation buckling + wrong fixed denom)
    r4 = guard_elastomeric_bearing_stability_aashto_14_7_5_3_4(
        L=200.0, W=500.0, h_ri=10.0, h_rt=100.0, G_min=0.80,
        sigma_s=9.0, fixed_against_translation=True, claimed_sigma_allow=9.8049,
    )
    assert not r4["pass"] and "TRAP_FIXED_STABILITY_WRONG_2A_MINUS_B_DENOM" in r4["flags"], r4
    passed += 1

    # 5. PRV critical PASS (API 520 BM 1, orifice P)
    r5 = guard_prv_gas_critical_api520(
        W_kg_h=24270.0, M_kg_kmol=51.0, k=1.11, T_K=348.0, Z=0.90,
        P_set_kPag=517.0, P2_kPaa=101.325, claimed_area_mm2=3698.91,
    )
    assert r5["pass"] and r5["api526_orifice"] == "P" and abs(r5["area_mm2"] - 3698.91) < 0.5, r5
    passed += 1

    # 6. PRV critical FAIL (Trap: gauge pressure instead of absolute)
    r6 = guard_prv_gas_critical_api520(
        W_kg_h=24270.0, M_kg_kmol=51.0, k=1.11, T_K=348.0, Z=0.90,
        P_set_kPag=517.0, P2_kPaa=101.325, claimed_area_mm2=4357.94,
    )
    assert not r6["pass"] and "TRAP_GAUGE_PRESSURE_INSTEAD_OF_ABSOLUTE" in r6["flags"], r6
    passed += 1

    # 7. PRV subcritical PASS (API 520 BM 2, orifice Q, 17.9 in numerator)
    r7 = guard_prv_gas_subcritical_api520(
        W_kg_h=24270.0, M_kg_kmol=51.0, k=1.11, T_K=348.0, Z=0.90,
        P_set_kPag=517.0, P2_kPaa=532.025, claimed_area_mm2=4248.25,
    )
    assert r7["pass"] and r7["api526_orifice"] == "Q" and abs(r7["area_mm2"] - 4248.25) < 1.0, r7
    passed += 1

    # 8. PRV subcritical FAIL (Trap: 17.9 in denominator -> 13.26 mm2, 320.41x undersize)
    r8 = guard_prv_gas_subcritical_api520(
        W_kg_h=24270.0, M_kg_kmol=51.0, k=1.11, T_K=348.0, Z=0.90,
        P_set_kPag=517.0, P2_kPaa=532.025, claimed_area_mm2=13.26,
    )
    assert not r8["pass"] and "TRAP_17_9_IN_DENOMINATOR_320X_UNDERSIZE" in r8["flags"], r8
    passed += 1

    # 9. ESS rollout budget PASS (Guard 1A: rho=0.05, n=4)
    r9 = guard_ess_correlated_rollout_budget_2611_26592(n=4, Q=1, rho=0.05)
    assert r9["pass"] and abs(r9["n_eff"] - 3.478261) < 1e-4, r9
    passed += 1

    # 10. ESS rollout budget FAIL (Guard 1B: AIME rho=0.480, n=16 -> 93.66% sat, 8.20x VIF)
    r10 = guard_ess_correlated_rollout_budget_2611_26592(
        n=16, Q=1, rho=0.480, require_population_optimal=True
    )
    assert not r10["pass"] and abs(r10["n_eff"] - 1.951220) < 1e-4 and abs(r10["vif"] - 8.2) < 1e-4, r10
    passed += 1

    # 11. E-process certification PASS (Guard 2A: Q=11 independent units, M_Q=28.8325)
    r11 = guard_eprocess_realized_vs_pop_2611_26592(
        unit_streams=[[1.0]] * 6 + [[-1.0]] + [[1.0]] * 4,
        claim_scope="population",
        lam=0.5,
        epsilon=0.05,
    )
    assert r11["pass"] and r11["first_crossing_Q"] == 11 and abs(r11["M_Q"] - 28.832520) < 1e-4, r11
    passed += 1

    # 12. E-process certification FAIL (Guard 2B: Q=1, n=8, rho=0.48 -> M_8=25.63 vs M_Q=1.50)
    r12 = guard_eprocess_realized_vs_pop_2611_26592(
        unit_streams=[[1.0] * 8],
        claim_scope="population",
        lam=0.5,
        epsilon=0.05,
        rho_est=0.480,
    )
    assert (
        not r12["pass"]
        and r12["silent_trap_detected"]
        and "TRAP_SINGLE_UNIT_NOT_POPULATION_VALID" in r12["flags"]
    ), r12
    passed += 1

    return passed, total


if __name__ == "__main__":
    p, t = _run_selftests()
    print(f"wave129_bearing_prv_eproc_v10_116 selftest: {p}/{t} PASS")
