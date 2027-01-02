"""APEX-HERMES v10.118 (Wave 131) — Deterministic Physical & Test-Time Scaling Guards.

Strictly non-Kaggle grounded guards:
1. Industrial Steam Piping Sizing & Flash Steam Recovery (Spirax Sarco Engineering
   Guide, ASME B31.1, Engineering ToolBox / IAPWS-IF97 saturated steam properties) —
   velocity + Unwin pressure drop + flash fraction & vessel diameter (<= 3.0 m/s).
2. Driven Pile Axial Capacity & Pile Group Efficiency (API RP 2A / RP 2GEO, FHWA
   GEC-12, Converse-Labarre & Terzaghi-Peck block failure).
3. Pause and Reflect: Conformal Aggregation for Chain-of-Thought Reasoning
   (Gu, Yu, Partovi Nia & Asgharian, NeurIPS 2026, arXiv:2605.14098v2) —
   Score-separability gate (Thm. 1 / Prop. 3.3 / Prop. 3.6) & Finite-Sample CRC
   threshold guard (Thm. 2).

Pure Python stdlib only. Zero external dependencies.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


def guard_steam_pipe_velocity_unwin_spirax(
    m_dot_kg_h: float,
    v_g_m3_kg: float,
    d_i_mm: float,
    L_eq_m: float,
    P1_abs_bar: float,
    steam_regime: str = "saturated",
    claimed_v_m_s: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Steam Pipe Velocity & Unwin Metric Pressure Drop Guard (Spirax Sarco / ETB).

    Enforces:
      - v = (4 * m_dot * v_g) / (3600 * pi * d_i^2) within regime velocity cap
        (wet <= 25 m/s, saturated <= 40 m/s, superheated <= 60 m/s)
      - Unwin metric delta_p = 0.6753e6 * q^2 * l * (1 + 91.4/d) / (rho * d^5) [Pa]
      - Pressure drop <= 10% of P1_abs_bar.
    """
    if steam_regime not in ("wet", "saturated", "superheated"):
        raise ValueError("steam_regime must be 'wet', 'saturated', or 'superheated'.")
    if min(m_dot_kg_h, v_g_m3_kg, d_i_mm, L_eq_m, P1_abs_bar) <= 0.0:
        raise ValueError("Steam pipe parameters must be strictly positive.")

    d_i_m = d_i_mm / 1000.0
    area_m2 = 0.25 * math.pi * d_i_m * d_i_m
    v_m_s = (m_dot_kg_h * v_g_m3_kg) / (3600.0 * area_m2)
    rho_kg_m3 = 1.0 / v_g_m3_kg

    dp_Pa = (
        0.6753e6
        * (m_dot_kg_h ** 2)
        * L_eq_m
        * (1.0 + 91.4 / d_i_mm)
        / (rho_kg_m3 * (d_i_mm ** 5))
    )
    dp_bar = dp_Pa / 1e5
    dp_pct = 100.0 * dp_bar / P1_abs_bar

    v_max = {"wet": 25.0, "saturated": 40.0, "superheated": 60.0}[steam_regime]
    flags: List[str] = []
    if v_m_s > v_max:
        flags.append(f"STEAM_VELOCITY_EXCEEDS_LIMIT: {v_m_s:.2f} > {v_max:.1f} m/s ({steam_regime})")
    if dp_pct > 10.0:
        flags.append(f"UNWIN_PRESSURE_DROP_EXCEEDS_10PCT: {dp_pct:.2f}% of P1_abs")

    claim_match = True
    if claimed_v_m_s is not None:
        if abs(claimed_v_m_s - v_m_s) / max(v_m_s, 1e-12) > rel_tol:
            claim_match = False
            flags.append(f"CLAIMED_VELOCITY_MISMATCH: claimed={claimed_v_m_s:.2f} vs exact={v_m_s:.2f}")

    return {
        "pass": len(flags) == 0,
        "v_m_s": v_m_s,
        "v_max_m_s": v_max,
        "dp_kPa": dp_Pa / 1000.0,
        "dp_bar": dp_bar,
        "dp_pct_P1": dp_pct,
        "claim_match": claim_match,
        "flags": flags,
    }


def guard_flash_steam_vessel_spirax(
    m_cond_kg_h: float,
    h_f1_kJ_kg: float,
    h_f2_kJ_kg: float,
    h_fg2_kJ_kg: float,
    v_g2_m3_kg: float,
    h_fg1_kJ_kg: Optional[float] = None,
    v_g1_m3_kg: Optional[float] = None,
    v_up_max_m_s: float = 3.0,
    claimed_x_flash_pct: Optional[float] = None,
    claimed_D_vessel_mm: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Flash Steam Fraction & Minimum Flash Vessel Diameter Guard (Spirax Sarco).

    Enforces:
      - x_flash = (h_f1 - h_f2) / h_fg2 (downstream latent heat h_fg2, NOT h_fg1)
      - Q_flash = m_cond * x_flash * v_g2 / 3600 (downstream specific volume v_g2)
      - D_vessel_min = sqrt(4 * Q_flash / (pi * v_up_max)) with v_up_max <= 3.0 m/s.
    """
    if min(m_cond_kg_h, h_fg2_kJ_kg, v_g2_m3_kg, v_up_max_m_s) <= 0.0:
        raise ValueError("Flash steam parameters must be strictly positive.")
    if h_f1_kJ_kg <= h_f2_kJ_kg:
        raise ValueError("Upstream h_f1 must exceed downstream h_f2 for flashing.")

    x_flash = (h_f1_kJ_kg - h_f2_kJ_kg) / h_fg2_kJ_kg
    x_flash_pct = 100.0 * x_flash
    m_flash_kg_h = m_cond_kg_h * x_flash
    Q_flash_m3_s = m_flash_kg_h * v_g2_m3_kg / 3600.0
    D_vessel_min_mm = 1000.0 * math.sqrt(4.0 * Q_flash_m3_s / (math.pi * v_up_max_m_s))

    flags: List[str] = []
    claim_match = True
    if claimed_x_flash_pct is not None:
        if abs(claimed_x_flash_pct - x_flash_pct) / max(x_flash_pct, 1e-12) > rel_tol:
            claim_match = False
            if h_fg1_kJ_kg is not None and h_fg1_kJ_kg > 0.0:
                x_wrong = 100.0 * (h_f1_kJ_kg - h_f2_kJ_kg) / h_fg1_kJ_kg
                if abs(claimed_x_flash_pct - x_wrong) / max(x_wrong, 1e-12) <= 0.02:
                    flags.append("TRAP_USED_UPSTREAM_HFG1_INSTEAD_OF_HFG2")
                else:
                    flags.append(
                        f"CLAIMED_X_FLASH_MISMATCH: claimed={claimed_x_flash_pct:.2f}% vs exact={x_flash_pct:.2f}%"
                    )
            else:
                flags.append(
                    f"CLAIMED_X_FLASH_MISMATCH: claimed={claimed_x_flash_pct:.2f}% vs exact={x_flash_pct:.2f}%"
                )

    if claimed_D_vessel_mm is not None:
        if abs(claimed_D_vessel_mm - D_vessel_min_mm) / max(D_vessel_min_mm, 1e-12) > rel_tol:
            claim_match = False
            if v_g1_m3_kg is not None and v_g1_m3_kg > 0.0:
                Q_wrong = m_flash_kg_h * v_g1_m3_kg / 3600.0
                D_wrong = 1000.0 * math.sqrt(4.0 * Q_wrong / (math.pi * v_up_max_m_s))
                if abs(claimed_D_vessel_mm - D_wrong) / max(D_wrong, 1e-12) <= 0.03:
                    flags.append("TRAP_IGNORED_DOWNSTREAM_VG2_EXPANSION")
                else:
                    flags.append(
                        f"CLAIMED_VESSEL_D_MISMATCH: claimed={claimed_D_vessel_mm:.1f} vs exact={D_vessel_min_mm:.1f} mm"
                    )
            else:
                flags.append(
                    f"CLAIMED_VESSEL_D_MISMATCH: claimed={claimed_D_vessel_mm:.1f} vs exact={D_vessel_min_mm:.1f} mm"
                )

    return {
        "pass": len(flags) == 0,
        "x_flash_pct": x_flash_pct,
        "m_flash_kg_h": m_flash_kg_h,
        "Q_flash_m3_s": Q_flash_m3_s,
        "D_vessel_min_mm": D_vessel_min_mm,
        "claim_match": claim_match,
        "flags": flags,
    }


def guard_driven_pile_alpha_api_fhwa(
    D_m: float,
    layers: Sequence[Tuple[float, float, float, bool]],
    gamma_w_kN_m3: float = 9.81,
    N_c: float = 9.0,
    claimed_Q_u_kN: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """API RP 2A / RP 2GEO / FHWA GEC-12 Cohesive Clay Driven Pile Alpha-Method Guard.

    layers: sequence of (thickness_m, gamma_total_kN_m3, s_u_kPa, is_submerged).
    Enforces:
      - Buoyant unit weight gamma' = gamma_total - gamma_w for submerged layers
      - alpha = min(1.0, 0.5*psi^(-0.5) if psi <= 1.0 else 0.5*psi^(-0.25))
      - Catches total-unit-weight-below-GWT trap (+27.4% Q_u) and uncapped alpha>1.0 trap.
    """
    if D_m <= 0.0 or not layers:
        raise ValueError("Pile diameter and soil layers must be positive/non-empty.")

    P_m = math.pi * D_m
    A_p_m2 = 0.25 * math.pi * D_m * D_m

    def _compute(use_buoyant: bool, cap_alpha: bool) -> Tuple[float, float, float, bool]:
        sigma_v_top = 0.0
        Q_s = 0.0
        any_capped = False
        s_u_tip = layers[-1][2]
        for dz, gamma_tot, s_u, sub in layers:
            gamma_eff = (gamma_tot - gamma_w_kN_m3) if (sub and use_buoyant) else gamma_tot
            sigma_v_mid = sigma_v_top + 0.5 * gamma_eff * dz
            psi = s_u / max(sigma_v_mid, 1e-12)
            alpha_raw = 0.5 * (psi ** -0.5) if psi <= 1.0 else 0.5 * (psi ** -0.25)
            if alpha_raw > 1.0:
                any_capped = True
            alpha = min(1.0, alpha_raw) if cap_alpha else alpha_raw
            Q_s += alpha * s_u * P_m * dz
            sigma_v_top += gamma_eff * dz
        Q_p = N_c * s_u_tip * A_p_m2
        return Q_s, Q_p, Q_s + Q_p, any_capped

    Q_s, Q_p, Q_u, any_capped = _compute(use_buoyant=True, cap_alpha=True)
    _, _, Q_u_no_buoy, _ = _compute(use_buoyant=False, cap_alpha=True)
    _, _, Q_u_uncapped, _ = _compute(use_buoyant=True, cap_alpha=False)

    flags: List[str] = []
    claim_match = True
    if claimed_Q_u_kN is not None:
        if abs(claimed_Q_u_kN - Q_u) / max(Q_u, 1e-12) > rel_tol:
            claim_match = False
            if abs(claimed_Q_u_kN - Q_u_no_buoy) / max(Q_u_no_buoy, 1e-12) <= 0.02:
                flags.append("TRAP_TOTAL_UNIT_WEIGHT_USED_BELOW_GWT")
            elif any_capped and abs(claimed_Q_u_kN - Q_u_uncapped) / max(Q_u_uncapped, 1e-12) <= 0.02:
                flags.append("TRAP_OMITTED_ALPHA_CAP_LE_1_0")
            else:
                flags.append(f"CLAIMED_QU_MISMATCH: claimed={claimed_Q_u_kN:.2f} vs exact={Q_u:.2f} kN")

    return {
        "pass": len(flags) == 0,
        "Q_s_kN": Q_s,
        "Q_p_kN": Q_p,
        "Q_u_kN": Q_u,
        "alpha_cap_triggered": any_capped,
        "claim_match": claim_match,
        "flags": flags,
    }


def guard_pile_group_converse_labarre_block(
    m: int,
    n: int,
    D_m: float,
    s_m: float,
    L_m: float,
    Q_single_kN: float,
    s_u_avg_kPa: float,
    s_u_tip_kPa: float,
    claimed_Q_group_kN: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Converse-Labarre Pile Group Efficiency & Terzaghi-Peck Block Failure Guard.

    Enforces:
      - theta_deg = degrees(atan(D / s)) (DEGREES, NOT radians!)
      - eta = 1 - theta_deg * ((n - 1)*m + (m - 1)*n) / (90 * m * n)
      - Q_block = 2*(B_g + L_g)*L*s_u_avg + B_g*L_g*N_c_block*s_u_tip
      - Q_group = min(eta * m * n * Q_single, Q_block).
    """
    if m < 1 or n < 1 or min(D_m, s_m, L_m, Q_single_kN, s_u_avg_kPa, s_u_tip_kPa) <= 0.0:
        raise ValueError("Invalid pile group parameters.")

    theta_rad = math.atan(D_m / s_m)
    theta_deg = math.degrees(theta_rad)
    factor = ((n - 1) * m + (m - 1) * n) / (90.0 * m * n)
    eta = 1.0 - theta_deg * factor
    Q_group_cl = eta * m * n * Q_single_kN

    # Terzaghi-Peck block capacity
    B_g = min((m - 1) * s_m + D_m, (n - 1) * s_m + D_m)
    L_g = max((m - 1) * s_m + D_m, (n - 1) * s_m + D_m)
    N_c_block = min(5.0 * (1.0 + 0.2 * B_g / L_g) * (1.0 + 0.2 * L_m / B_g), 9.0)
    Q_block = 2.0 * (B_g + L_g) * L_m * s_u_avg_kPa + B_g * L_g * N_c_block * s_u_tip_kPa
    Q_group = min(Q_group_cl, Q_block)

    flags: List[str] = []
    claim_match = True
    if claimed_Q_group_kN is not None:
        if abs(claimed_Q_group_kN - Q_group) / max(Q_group, 1e-12) > rel_tol:
            claim_match = False
            eta_rad_bug = 1.0 - theta_rad * factor
            Q_rad_bug = min(eta_rad_bug * m * n * Q_single_kN, Q_block)
            if abs(claimed_Q_group_kN - Q_rad_bug) / max(Q_rad_bug, 1e-12) <= 0.02:
                flags.append("TRAP_CONVERSE_LABARRE_THETA_IN_RADIANS_NOT_DEGREES")
            else:
                flags.append(
                    f"CLAIMED_QGROUP_MISMATCH: claimed={claimed_Q_group_kN:.2f} vs exact={Q_group:.2f} kN"
                )

    return {
        "pass": len(flags) == 0,
        "theta_deg": theta_deg,
        "eta": eta,
        "Q_group_cl_kN": Q_group_cl,
        "Q_block_kN": Q_block,
        "Q_group_kN": Q_group,
        "governing": "converse_labarre" if Q_group_cl <= Q_block else "block_failure",
        "claim_match": claim_match,
        "flags": flags,
    }


def guard_conformal_score_separability_2605_14098(
    cal_nu_correct: Sequence[float],
    cal_nu_error: Sequence[float],
    lam: float,
) -> Dict[str, Any]:
    """Score-Separability & Selective-Accuracy-Gain Gate (arXiv:2605.14098v2, Thm. 1 / Prop. 3.3 / 3.6).

    Verifies that abstaining when vote-share nu <= lam strictly improves selective accuracy
    over unfiltered voting (Delta(lam) = S_cor(lam) - S_err(lam) > 0 and A_c(lam) > p_v).
    Blocks anti-separable verifiers where abstention destroys accuracy.
    """
    n_cor = len(cal_nu_correct)
    n_err = len(cal_nu_error)
    if n_cor == 0 or n_err == 0 or not (0.0 <= lam <= 1.0):
        raise ValueError("Need non-empty correct and error calibration sets and lam in [0, 1].")

    n_tot = n_cor + n_err
    p_v = n_cor / n_tot
    S_cor = sum(1 for v in cal_nu_correct if v > lam) / n_cor
    S_err = sum(1 for v in cal_nu_error if v > lam) / n_err
    delta = S_cor - S_err
    R_hat = (1.0 - p_v) * S_err
    yield_hat = p_v * S_cor + (1.0 - p_v) * S_err

    if yield_hat <= 0.0:
        return {
            "pass": False,
            "p_v": p_v,
            "S_cor": S_cor,
            "S_err": S_err,
            "delta": delta,
            "R_hat": R_hat,
            "yield": yield_hat,
            "A_c": 0.0,
            "accuracy_gain": -p_v,
            "flags": ["ZERO_YIELD_AT_THRESHOLD"],
        }

    # Theorem 1 Eq. (2) plug-in gain (algebraically equal to 1 - R_hat/yield_hat - p_v)
    acc_gain = (p_v * (1.0 - p_v) * delta) / (S_cor - (1.0 - p_v) * delta)
    A_c = p_v + acc_gain
    passed = delta > 0.0 and acc_gain > 0.0
    flags = [] if passed else [f"NON_SEPARABLE_VERIFIER: Delta={delta:.4f}, gain={acc_gain:.4f}"]

    return {
        "pass": passed,
        "p_v": p_v,
        "S_cor": S_cor,
        "S_err": S_err,
        "delta": delta,
        "R_hat": R_hat,
        "yield": yield_hat,
        "A_c": A_c,
        "accuracy_gain": acc_gain,
        "flags": flags,
    }


def guard_conformal_risk_control_threshold_2605_14098(
    cal_pairs: Sequence[Tuple[float, bool]],
    alpha: float,
    candidate_lam: float,
) -> Dict[str, Any]:
    """Finite-Sample Conformal Risk Control Threshold Guard (arXiv:2605.14098v2, Thm. 2).

    cal_pairs: sequence of (vote_share_nu, is_correct).
    Enforces finite-sample CRC bound:
      R_hat(lam) <= alpha - (1 - alpha) / n
    where R_hat(lam) = (1/n) * sum 1[nu_i > lam and not is_correct_i].
    Catches under-conservative thresholds that pass naive R_hat <= alpha.
    """
    n = len(cal_pairs)
    if n < 1 or not (0.0 < alpha < 1.0) or not (0.0 <= candidate_lam <= 1.0):
        raise ValueError("Invalid CRC threshold parameters.")

    crc_rhs = alpha - (1.0 - alpha) / n

    def _emp_risk(lam: float) -> float:
        return sum(1 for nu, ok in cal_pairs if (nu > lam and not ok)) / n

    # Exact infimum over candidate grid {0.0} U {distinct nu_i} U {1.0}
    grid = sorted(set([0.0, 1.0] + [nu for nu, _ in cal_pairs]))
    lam_hat_crc = 1.0
    for g in grid:
        if _emp_risk(g) <= crc_rhs + 1e-12:
            lam_hat_crc = g
            break

    R_cand = _emp_risk(candidate_lam)
    naive_ok = R_cand <= alpha + 1e-12
    crc_ok = R_cand <= crc_rhs + 1e-12

    flags: List[str] = []
    if not crc_ok:
        if naive_ok:
            flags.append("TRAP_NAIVE_EMPIRICAL_RISK_VIOLATES_FINITE_SAMPLE_CRC")
        else:
            flags.append(f"CRC_RISK_EXCEEDED: R_hat={R_cand:.4f} > rhs={crc_rhs:.4f}")

    return {
        "pass": crc_ok,
        "crc_rhs": crc_rhs,
        "lambda_hat_crc": lam_hat_crc,
        "R_hat_candidate": R_cand,
        "naive_ok": naive_ok,
        "crc_ok": crc_ok,
        "flags": flags,
    }


def run_wave131_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified dispatcher for Wave 131 (v10.118) deterministic guards."""
    results: Dict[str, Any] = {}
    if "steam_pipe" in payload:
        results["steam_pipe"] = guard_steam_pipe_velocity_unwin_spirax(**payload["steam_pipe"])
    if "flash_vessel" in payload:
        results["flash_vessel"] = guard_flash_steam_vessel_spirax(**payload["flash_vessel"])
    if "pile_alpha" in payload:
        results["pile_alpha"] = guard_driven_pile_alpha_api_fhwa(**payload["pile_alpha"])
    if "pile_group" in payload:
        results["pile_group"] = guard_pile_group_converse_labarre_block(**payload["pile_group"])
    if "crc_separability" in payload:
        results["crc_separability"] = guard_conformal_score_separability_2605_14098(
            **payload["crc_separability"]
        )
    if "crc_threshold" in payload:
        results["crc_threshold"] = guard_conformal_risk_control_threshold_2605_14098(
            **payload["crc_threshold"]
        )
    results["all_pass"] = all(v["pass"] for v in results.values())
    return results


def _run_selftests() -> Tuple[int, int]:
    passed = 0
    total = 12

    # 1. Steam pipe PASS (Benchmark 1: DN100 Sch 40 at 10 bar g, v=23.90 m/s, dp=2.93%)
    r1 = guard_steam_pipe_velocity_unwin_spirax(
        m_dot_kg_h=4000.0, v_g_m3_kg=0.1768, d_i_mm=102.3, L_eq_m=100.0,
        P1_abs_bar=11.01325, steam_regime="saturated", claimed_v_m_s=23.90,
    )
    assert r1["pass"] and abs(r1["v_m_s"] - 23.90) < 0.05 and abs(r1["dp_kPa"] - 32.29) < 0.2, r1
    passed += 1

    # 2. Steam pipe FAIL (DN80 Sch 40 exceeds 40 m/s and 10% pressure drop)
    r2 = guard_steam_pipe_velocity_unwin_spirax(
        m_dot_kg_h=4000.0, v_g_m3_kg=0.1768, d_i_mm=77.9, L_eq_m=100.0,
        P1_abs_bar=11.01325, steam_regime="saturated",
    )
    assert not r2["pass"] and len(r2["flags"]) == 2, r2
    passed += 1

    # 3. Flash steam PASS (Benchmark 2: 10 -> 1 bar g, x=12.53%, D_min=197.5 mm)
    r3 = guard_flash_steam_vessel_spirax(
        m_cond_kg_h=3000.0, h_f1_kJ_kg=781.34, h_f2_kJ_kg=505.57,
        h_fg2_kJ_kg=2201.02, v_g2_m3_kg=0.8800, h_fg1_kJ_kg=1998.36, v_g1_m3_kg=0.1768,
        claimed_x_flash_pct=12.53, claimed_D_vessel_mm=197.5,
    )
    assert r3["pass"] and abs(r3["D_vessel_min_mm"] - 197.5) < 0.5, r3
    passed += 1

    # 4. Flash steam FAIL (Traps: h_fg1 used instead of h_fg2 AND v_g1 used instead of v_g2)
    r4 = guard_flash_steam_vessel_spirax(
        m_cond_kg_h=3000.0, h_f1_kJ_kg=781.34, h_f2_kJ_kg=505.57,
        h_fg2_kJ_kg=2201.02, v_g2_m3_kg=0.8800, h_fg1_kJ_kg=1998.36, v_g1_m3_kg=0.1768,
        claimed_x_flash_pct=13.80, claimed_D_vessel_mm=88.5,
    )
    assert (
        not r4["pass"]
        and "TRAP_USED_UPSTREAM_HFG1_INSTEAD_OF_HFG2" in r4["flags"]
        and "TRAP_IGNORED_DOWNSTREAM_VG2_EXPANSION" in r4["flags"]
    ), r4
    passed += 1

    # 5. Driven pile alpha PASS (Benchmark 1: submerged 3-layer clay, Q_u=1807.35 kN)
    layers_bm1 = [(2.0, 18.0, 25.0, False), (8.0, 18.5, 45.0, True), (10.0, 19.5, 90.0, True)]
    r5 = guard_driven_pile_alpha_api_fhwa(D_m=0.60, layers=layers_bm1, claimed_Q_u_kN=1807.35)
    assert r5["pass"] and abs(r5["Q_u_kN"] - 1807.35) < 0.5, r5
    passed += 1

    # 6. Driven pile alpha FAIL (Trap: total unit weight below GWT -> 2303.04 kN, +27.4%)
    r6 = guard_driven_pile_alpha_api_fhwa(D_m=0.60, layers=layers_bm1, claimed_Q_u_kN=2303.04)
    assert not r6["pass"] and "TRAP_TOTAL_UNIT_WEIGHT_USED_BELOW_GWT" in r6["flags"], r6
    passed += 1

    # 7. Pile group PASS (Benchmark 2: 3x4, s=1.8m, eta=0.7098, Q_group=15394.72 kN)
    r7 = guard_pile_group_converse_labarre_block(
        m=3, n=4, D_m=0.60, s_m=1.80, L_m=20.0, Q_single_kN=1807.350,
        s_u_avg_kPa=65.50, s_u_tip_kPa=90.0, claimed_Q_group_kN=15394.72,
    )
    assert r7["pass"] and abs(r7["eta"] - 0.7098) < 1e-3, r7
    passed += 1

    # 8. Pile group FAIL (Trap: theta in radians instead of degrees -> 21578.36 kN, +40.2%)
    r8 = guard_pile_group_converse_labarre_block(
        m=3, n=4, D_m=0.60, s_m=1.80, L_m=20.0, Q_single_kN=1807.350,
        s_u_avg_kPa=65.50, s_u_tip_kPa=90.0, claimed_Q_group_kN=21578.36,
    )
    assert not r8["pass"] and "TRAP_CONVERSE_LABARRE_THETA_IN_RADIANS_NOT_DEGREES" in r8["flags"], r8
    passed += 1

    # 9. CRC score separability PASS (Guard 1: Delta=+0.5833, A_c=0.8333)
    r9 = guard_conformal_score_separability_2605_14098(
        cal_nu_correct=[0.95, 0.90, 0.85, 0.80, 0.75, 0.55],
        cal_nu_error=[0.82, 0.60, 0.52, 0.45],
        lam=0.70,
    )
    assert r9["pass"] and abs(r9["A_c"] - 0.833333) < 1e-4, r9
    passed += 1

    # 10. CRC score separability FAIL (Trap: Delta=-0.6667, abstention destroys -26.67 pp)
    r10 = guard_conformal_score_separability_2605_14098(
        cal_nu_correct=[0.88, 0.78, 0.68, 0.62, 0.55, 0.51],
        cal_nu_error=[0.94, 0.91, 0.86, 0.72],
        lam=0.70,
    )
    assert not r10["pass"] and abs(r10["accuracy_gain"] - (-0.266667)) < 1e-4, r10
    passed += 1

    cal_crc = [
        (0.95, True), (0.90, True), (0.85, True), (0.80, True), (0.75, True), (0.55, True),
        (0.82, False), (0.60, False), (0.52, False), (0.45, False),
    ]

    # 11. CRC finite-sample threshold PASS (lam=0.60 -> R_hat=0.10 <= rhs=0.12)
    r11 = guard_conformal_risk_control_threshold_2605_14098(
        cal_pairs=cal_crc, alpha=0.20, candidate_lam=0.60
    )
    assert r11["pass"] and abs(r11["lambda_hat_crc"] - 0.60) < 1e-6, r11
    passed += 1

    # 12. CRC finite-sample threshold FAIL (Trap: lam=0.55 passes naive 0.20<=0.20, fails CRC 0.20>0.12)
    r12 = guard_conformal_risk_control_threshold_2605_14098(
        cal_pairs=cal_crc, alpha=0.20, candidate_lam=0.55
    )
    assert (
        not r12["pass"]
        and r12["naive_ok"]
        and not r12["crc_ok"]
        and "TRAP_NAIVE_EMPIRICAL_RISK_VIOLATES_FINITE_SAMPLE_CRC" in r12["flags"]
    ), r12
    passed += 1

    return passed, total


if __name__ == "__main__":
    p, t = _run_selftests()
    print(f"wave131_steam_pile_crc_v10_118 selftest: {p}/{t} PASS")
