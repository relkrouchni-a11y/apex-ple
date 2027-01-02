"""APEX-HERMES v10.121 — Wave 134 Deterministic Engineering & Verification Guards.

Pure-Python stdlib guards (zero external dependencies) covering:
1. NFPA 20 (2022/2025) & UL 448 Stationary Fire Pumps (3-point curve, total
   churn overpressure vs 175 psi, WHP/BHP & 1.15 motor SF, 15 ft/s suction
   velocity at 150% rated flow).
2. FHWA GEC-11 (NHI-10-024) & AASHTO LRFD §11.10 Mechanically Stabilized Earth
   (MSE) Walls (external sliding/Meyerhof eccentricity/bearing, Simplified
   Method internal pullout with K_r/K_a, F*, bilinear L_e, and C=2).
3. BCEA (arXiv:2606.16667v5, Xu et al., Dec 2026) — Post-Acquisition
   Clopper-Pearson Risk + Hoeffding Compute Certification (Prop. 1, Thm. 1/5)
   and Second-Look Value-of-Information Continuation Band Gate (Thm. 2 Eqs. 7-8).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# 1. NFPA 20 / UL 448 — 3-Point Curve, Total Churn Overpressure & BHP
# ---------------------------------------------------------------------------
def guard_nfpa20_curve_churn_bhp(
    Q_rated_gpm: float,
    P_rated_psi: float,
    P_churn_pump_psi: float,
    P_100_psi: float,
    P_150_psi: float,
    P_suction_static_psi: float,
    eta_150: float,
    motor_rated_hp: float,
    *,
    system_rating_psi: float = 175.0,
    motor_service_factor: float = 1.15,
    claimed_total_churn_psi: Optional[float] = None,
    claimed_whp_150: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Deterministic NFPA 20 / UL 448 fire pump curve, churn, and BHP guard."""
    issues: List[str] = []
    if min(Q_rated_gpm, P_rated_psi, eta_150, motor_rated_hp, system_rating_psi) <= 0:
        return {"ok": False, "issues": ["invalid_nonpositive_nfpa20_input"]}

    max_churn_psi = 1.40 * P_rated_psi
    min_150_psi = 0.65 * P_rated_psi
    if P_churn_pump_psi > max_churn_psi + 1e-9:
        issues.append(
            f"ul448_churn_exceeds_140pct: P_churn={P_churn_pump_psi:.2f} psi > 1.40*P_rated={max_churn_psi:.2f} psi"
        )
    if P_100_psi < P_rated_psi - 1e-9:
        issues.append(
            f"ul448_rated_below_100pct: P_100={P_100_psi:.2f} psi < P_rated={P_rated_psi:.2f} psi"
        )
    if P_150_psi < min_150_psi - 1e-9:
        issues.append(
            f"ul448_overload_below_65pct: P_150={P_150_psi:.2f} psi < 0.65*P_rated={min_150_psi:.2f} psi"
        )

    P_total_churn = P_suction_static_psi + P_churn_pump_psi
    churn_overpressure = P_total_churn > system_rating_psi + 1e-9
    if churn_overpressure:
        issues.append(
            f"nfpa20_4_7_7_1_churn_overpressure: P_total_churn={P_total_churn:.2f} psi > {system_rating_psi:.2f} psi (relief valve prohibited by 4.7.7.2)"
        )

    Q_150 = 1.50 * Q_rated_gpm
    whp_150 = (Q_150 * P_150_psi) / 1714.0
    bhp_150 = whp_150 / eta_150
    max_motor_bhp = motor_rated_hp * min(motor_service_factor, 1.15)
    if bhp_150 > max_motor_bhp + 1e-9:
        issues.append(
            f"nfpa20_9_5_motor_overload: BHP_150={bhp_150:.2f} hp > max_allowed={max_motor_bhp:.2f} hp"
        )

    if claimed_total_churn_psi is not None:
        if abs(claimed_total_churn_psi - P_total_churn) / max(P_total_churn, 1e-9) > rel_tol:
            if abs(claimed_total_churn_psi - P_churn_pump_psi) / max(P_churn_pump_psi, 1e-9) < 0.02:
                issues.append(
                    f"omitted_static_suction_churn_trap: claimed={claimed_total_churn_psi:.2f} psi omits P_suction_static={P_suction_static_psi:.2f} psi (true={P_total_churn:.2f} psi)"
                )
            else:
                issues.append(
                    f"claimed_total_churn_mismatch: claimed={claimed_total_churn_psi:.2f} vs {P_total_churn:.2f} psi"
                )

    if claimed_whp_150 is not None:
        if abs(claimed_whp_150 - whp_150) / max(whp_150, 1e-9) > rel_tol:
            wrong_ft_by_1714 = (Q_150 * (P_150_psi * 2.31)) / 1714.0
            if abs(claimed_whp_150 - wrong_ft_by_1714) / max(wrong_ft_by_1714, 1e-9) < 0.03:
                issues.append(
                    f"whp_head_ft_div_1714_trap: claimed_WHP={claimed_whp_150:.2f} (used ft/1714 = 2.31x error) vs true {whp_150:.2f} hp"
                )
            else:
                issues.append(
                    f"claimed_whp_mismatch: claimed={claimed_whp_150:.2f} vs {whp_150:.2f} hp"
                )

    return {
        "ok": len(issues) == 0,
        "max_churn_psi": round(max_churn_psi, 2),
        "min_150_psi": round(min_150_psi, 2),
        "P_total_churn_psi": round(P_total_churn, 2),
        "churn_overpressure": churn_overpressure,
        "WHP_150_hp": round(whp_150, 2),
        "BHP_150_hp": round(bhp_150, 2),
        "max_motor_bhp": round(max_motor_bhp, 2),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# 2. NFPA 20 Table 4.28 — Suction Velocity (<= 15 ft/s at 150% Flow)
# ---------------------------------------------------------------------------
def guard_nfpa20_suction_velocity(
    Q_rated_gpm: float,
    pipe_id_in: float,
    P_suction_150_psig: float,
    *,
    max_velocity_fps: float = 15.0,
    claimed_velocity_fps: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Deterministic NFPA 20 suction velocity check at 150% rated capacity."""
    issues: List[str] = []
    if Q_rated_gpm <= 0 or pipe_id_in <= 0:
        return {"ok": False, "issues": ["invalid_nonpositive_suction_input"]}

    Q_150 = 1.50 * Q_rated_gpm
    v_100 = 0.408498 * Q_rated_gpm / (pipe_id_in ** 2)
    v_150 = 0.408498 * Q_150 / (pipe_id_in ** 2)

    if v_150 > max_velocity_fps + 1e-9:
        issues.append(
            f"nfpa20_suction_velocity_exceeded: v_150={v_150:.2f} ft/s > {max_velocity_fps:.2f} ft/s"
        )
    if P_suction_150_psig < 0.0:
        issues.append(
            f"nfpa20_negative_suction_pressure: P_suction_150={P_suction_150_psig:.2f} psig < 0 psig (suction lift prohibited for horizontal split-case)"
        )

    if claimed_velocity_fps is not None:
        if abs(claimed_velocity_fps - v_150) / max(v_150, 1e-9) > rel_tol:
            if abs(claimed_velocity_fps - v_100) / max(v_100, 1e-9) < 0.03:
                issues.append(
                    f"suction_velocity_100pct_trap: claimed={claimed_velocity_fps:.2f} ft/s (at 100% flow, -33.3% low) vs true v_150={v_150:.2f} ft/s"
                )
            else:
                issues.append(
                    f"claimed_velocity_mismatch: claimed={claimed_velocity_fps:.2f} vs v_150={v_150:.2f} ft/s"
                )

    return {
        "ok": len(issues) == 0,
        "v_100_fps": round(v_100, 2),
        "v_150_fps": round(v_150, 2),
        "passes_velocity": v_150 <= max_velocity_fps + 1e-9,
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# 3. FHWA GEC-11 / AASHTO LRFD §11.10 — MSE External Stability
# ---------------------------------------------------------------------------
def guard_mse_external_stability_gec11(
    H_m: float,
    L_m: float,
    gamma_r_kNm3: float,
    gamma_b_kNm3: float,
    phi_b_deg: float,
    phi_f_deg: float,
    q_kPa: float = 0.0,
    *,
    design_basis: str = "ASD",
    claimed_sigma_v_kPa: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Deterministic FHWA GEC-11 MSE wall external stability (sliding, e, Meyerhof sigma_v)."""
    issues: List[str] = []
    if min(H_m, L_m, gamma_r_kNm3, gamma_b_kNm3, phi_b_deg, phi_f_deg) <= 0:
        return {"ok": False, "issues": ["invalid_nonpositive_mse_input"]}

    L_min = max(0.70 * H_m, 2.5)
    if L_m < L_min - 1e-9:
        issues.append(f"mse_min_length_fail: L={L_m:.2f} m < max(0.7H, 2.5m)={L_min:.2f} m")

    K_ab = math.tan(math.radians(45.0 - phi_b_deg / 2.0)) ** 2
    V = gamma_r_kNm3 * H_m * L_m
    M_R = V * (L_m / 2.0)

    P_a_soil = 0.5 * K_ab * gamma_b_kNm3 * (H_m ** 2)
    P_a_q = K_ab * q_kPa * H_m
    P_a = P_a_soil + P_a_q
    M_O_soil = P_a_soil * (H_m / 3.0)
    M_O_q = P_a_q * (H_m / 2.0)
    M_O = M_O_soil + M_O_q

    R_slide = V * math.tan(math.radians(phi_f_deg))
    if design_basis.upper() == "LRFD":
        # Strength Ib for sliding/eccentricity (EV_min=1.0, EH_max=1.5, LS=1.75)
        H_f = 1.50 * P_a_soil + 1.75 * P_a_q
        M_O_f = 1.50 * M_O_soil + 1.75 * M_O_q
        slide_ratio = (1.0 * R_slide) / max(H_f, 1e-9)
        slide_limit = 1.0
        e = (L_m / 2.0) - (M_R - M_O_f) / V
        e_limit = L_m / 4.0
        # Strength Ia bearing (EV_max=1.35)
        V_b = 1.35 * V
        e_b = (L_m / 2.0) - (1.35 * M_R - M_O_f) / V_b
        sigma_v = V_b / (L_m - 2.0 * e_b)
    else:
        slide_ratio = R_slide / max(P_a, 1e-9)
        slide_limit = 1.50
        e = (L_m / 2.0) - (M_R - M_O) / V
        e_limit = L_m / 6.0
        sigma_v = V / (L_m - 2.0 * e)

    if slide_ratio < slide_limit - 1e-9:
        issues.append(f"mse_sliding_fail: ratio={slide_ratio:.3f} < {slide_limit:.2f}")
    if e > e_limit + 1e-9:
        issues.append(f"mse_eccentricity_fail: e={e:.4f} m > limit={e_limit:.4f} m")

    sigma_trap = (V / L_m) * (1.0 + 6.0 * e / L_m)
    sigma_nom = V / L_m
    if claimed_sigma_v_kPa is not None:
        if abs(claimed_sigma_v_kPa - sigma_v) / max(sigma_v, 1e-9) > rel_tol:
            if design_basis.upper() == "ASD" and abs(claimed_sigma_v_kPa - sigma_trap) / max(sigma_trap, 1e-9) < 0.02:
                issues.append(
                    f"trapezoidal_vs_meyerhof_trap: claimed={claimed_sigma_v_kPa:.2f} kPa (trapezoidal) vs Meyerhof={sigma_v:.2f} kPa (+{(claimed_sigma_v_kPa/sigma_v-1)*100:.2f}%)"
                )
            elif design_basis.upper() == "ASD" and abs(claimed_sigma_v_kPa - sigma_nom) / max(sigma_nom, 1e-9) < 0.02:
                issues.append(
                    f"omitted_eccentricity_bearing_trap: claimed={claimed_sigma_v_kPa:.2f} kPa (V/L) vs Meyerhof={sigma_v:.2f} kPa ({(claimed_sigma_v_kPa/sigma_v-1)*100:.2f}% non-conservative)"
                )
            else:
                issues.append(
                    f"claimed_sigma_v_mismatch: claimed={claimed_sigma_v_kPa:.2f} vs {sigma_v:.2f} kPa"
                )

    return {
        "ok": len(issues) == 0,
        "design_basis": design_basis.upper(),
        "K_ab": round(K_ab, 6),
        "P_a_kN_m": round(P_a, 2),
        "slide_ratio": round(slide_ratio, 3),
        "eccentricity_m": round(e, 4),
        "e_limit_m": round(e_limit, 4),
        "sigma_v_meyerhof_kPa": round(sigma_v, 2),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# 4. FHWA GEC-11 / AASHTO LRFD §11.10 — MSE Internal Pullout (Simplified Method)
# ---------------------------------------------------------------------------
def guard_mse_internal_pullout_gec11(
    H_m: float,
    L_m: float,
    z_m: float,
    gamma_r_kNm3: float,
    phi_r_deg: float,
    S_v_m: float,
    S_h_m: float,
    strip_b_m: float,
    q_kPa: float = 0.0,
    *,
    reinforcement_type: str = "ribbed_steel_strip",
    C_u: float = 4.0,
    alpha_scale: float = 1.0,
    phi_p: float = 0.90,
    claimed_CDR: Optional[float] = None,
    rel_tol: float = 0.03,
) -> Dict[str, Any]:
    """Deterministic FHWA GEC-11 Simplified Method internal pullout guard (LRFD)."""
    issues: List[str] = []
    if min(H_m, L_m, z_m, gamma_r_kNm3, phi_r_deg, S_v_m, S_h_m, strip_b_m) <= 0:
        return {"ok": False, "issues": ["invalid_nonpositive_mse_internal_input"]}

    K_ar = math.tan(math.radians(45.0 - phi_r_deg / 2.0)) ** 2
    if reinforcement_type == "ribbed_steel_strip":
        kr_ratio = max(1.2, 1.7 - 0.5 * (z_m / 6.0)) if z_m <= 6.0 else 1.2
        x_a = 0.30 * H_m if z_m <= 0.50 * H_m else 0.60 * (H_m - z_m)
        F_star_0 = min(2.0, 1.2 + math.log10(max(C_u, 1.0)))
        F_star_6 = math.tan(math.radians(phi_r_deg))
        F_star = F_star_0 - (F_star_0 - F_star_6) * min(z_m, 6.0) / 6.0
    else:
        kr_ratio = 1.0
        x_a = (H_m - z_m) * math.tan(math.radians(45.0 - phi_r_deg / 2.0))
        F_star = 0.8 * math.tan(math.radians(phi_r_deg))

    K_r = kr_ratio * K_ar
    L_e = L_m - x_a
    if L_e < 1.0 - 1e-9:
        issues.append(f"mse_min_embedment_fail: L_e={L_e:.3f} m < 1.0 m")

    # LRFD demand (EV_max=1.35, LS=1.75) vs resisting soil stress (unfactored, no live load q)
    sigma_v_f = 1.35 * (gamma_r_kNm3 * z_m) + 1.75 * q_kPa
    T_max_f = K_r * sigma_v_f * S_v_m * S_h_m

    sigma_v_soil = gamma_r_kNm3 * z_m
    C_sides = 2.0
    P_r_nom = F_star * alpha_scale * sigma_v_soil * L_e * C_sides * strip_b_m
    phi_P_r = phi_p * P_r_nom
    cdr = phi_P_r / max(T_max_f, 1e-9)

    if cdr < 1.0 - 1e-9:
        issues.append(
            f"mse_pullout_lrfd_fail: CDR={cdr:.3f} < 1.00 (phi*P_r={phi_P_r:.3f} kN < T_max_f={T_max_f:.3f} kN)"
        )

    if claimed_CDR is not None:
        if abs(claimed_CDR - cdr) / max(cdr, 1e-9) > rel_tol:
            cdr_ka_only = cdr * kr_ratio
            cdr_full_L = cdr * (L_m / max(L_e, 1e-9))
            if abs(claimed_CDR - cdr_ka_only) / max(cdr_ka_only, 1e-9) < 0.03:
                issues.append(
                    f"mse_kr_equals_ka_trap: claimed_CDR={claimed_CDR:.3f} used K_r=K_a (+{(kr_ratio-1)*100:.1f}% non-conservative) vs true CDR={cdr:.3f}"
                )
            elif abs(claimed_CDR - cdr_full_L) / max(cdr_full_L, 1e-9) < 0.03:
                issues.append(
                    f"mse_full_length_L_trap: claimed_CDR={claimed_CDR:.3f} used total L={L_m:.2f}m instead of L_e={L_e:.2f}m (+{(L_m/L_e-1)*100:.1f}% non-conservative)"
                )
            else:
                issues.append(
                    f"claimed_CDR_mismatch: claimed={claimed_CDR:.3f} vs true={cdr:.3f}"
                )

    return {
        "ok": len(issues) == 0,
        "K_r_over_K_a": round(kr_ratio, 4),
        "K_r": round(K_r, 5),
        "F_star": round(F_star, 4),
        "x_a_m": round(x_a, 3),
        "L_e_m": round(L_e, 3),
        "T_max_f_kN": round(T_max_f, 3),
        "phi_P_r_kN": round(phi_P_r, 3),
        "CDR": round(cdr, 3),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# 5. BCEA (arXiv:2606.16667v5) — Clopper-Pearson Post-Acq Risk & Compute Guard
# ---------------------------------------------------------------------------
def _binom_cdf_le(k: int, n: int, p: float) -> float:
    """Exact P(Bin(n, p) <= k) in pure-Python stdlib using math.lgamma."""
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 1.0 if k >= n else 0.0
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    log_p = math.log(p)
    log_1mp = math.log1p(-p)
    lg_n1 = math.lgamma(n + 1)
    total = 0.0
    for i in range(k + 1):
        log_pmf = lg_n1 - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * log_p + (n - i) * log_1mp
        total += math.exp(log_pmf)
    return min(1.0, total)


def _clopper_pearson_upper(k: int, n: int, delta: float) -> float:
    """One-sided upper Clopper-Pearson bound Beta^{-1}_{1-delta}(k+1, n-k)."""
    if n <= 0 or k >= n:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if _binom_cdf_le(k, n, mid) > delta:
            lo = mid
        else:
            hi = mid
    return hi


def guard_bcea_clopper_pearson_and_compute_2606_16667(
    n_acc: int,
    k_err: int,
    alpha: float = 0.10,
    delta: float = 0.10,
    grid_size_Lambda: int = 20,
    *,
    n_cal_total: Optional[int] = None,
    K_hat_extra_passes: Optional[float] = None,
    B_max_passes: Optional[int] = None,
    C_compute_budget: Optional[float] = None,
    M_policy_grid: int = 140,
    delta_c: float = 0.05,
    base_n_acc: Optional[int] = None,
    base_k_err: Optional[int] = None,
) -> Dict[str, Any]:
    """BCEA (arXiv:2606.16667v5) Prop. 1 drift, Thm. 1 CP risk, & Thm. 5 compute UCB."""
    issues: List[str] = []
    if n_acc < 0 or k_err < 0 or k_err > n_acc or not (0.0 < alpha < 1.0) or grid_size_Lambda < 1:
        return {"ok": False, "issues": ["invalid_bcea_cp_params"]}

    delta_eff = delta / grid_size_Lambda
    emp_risk = k_err / n_acc if n_acc > 0 else 1.0
    cp_upper = _clopper_pearson_upper(k_err, n_acc, delta_eff)

    if cp_upper > alpha + 1e-12:
        issues.append(
            f"bcea_thm1_risk_breach: CP_upper={cp_upper:.6f} > alpha={alpha:.4f} (emp={emp_risk:.6f})"
        )

    # Proposition 1 naive threshold-reuse drift check
    prop1_drift: Optional[float] = None
    prop1_slack: Optional[float] = None
    if base_n_acc is not None and base_k_err is not None and n_acc > base_n_acc > 0:
        r_0 = base_k_err / base_n_acc
        n_new = n_acc - base_n_acc
        k_new = k_err - base_k_err
        w = n_new / n_acc
        r_new = k_new / n_new
        prop1_drift = w * (r_new - r_0)
        prop1_slack = alpha - r_0
        if prop1_drift > prop1_slack + 1e-12:
            issues.append(
                f"bcea_prop1_naive_drift_trap: w*(r_new-r_0)={prop1_drift:.6f} > alpha-r_0={prop1_slack:.6f}"
            )

    # Theorem 5 joint Hoeffding compute certification
    eps_c: Optional[float] = None
    compute_ucb: Optional[float] = None
    if (
        n_cal_total is not None
        and K_hat_extra_passes is not None
        and B_max_passes is not None
        and C_compute_budget is not None
        and n_cal_total > 0
    ):
        eps_c = math.sqrt(math.log(M_policy_grid / delta_c) / (2.0 * n_cal_total))
        compute_ucb = K_hat_extra_passes + B_max_passes * eps_c
        if compute_ucb > C_compute_budget + 1e-12:
            issues.append(
                f"bcea_thm5_compute_breach: K_hat+B*eps_c={compute_ucb:.6f} > C={C_compute_budget:.4f}"
            )

    return {
        "ok": len(issues) == 0,
        "emp_risk": round(emp_risk, 6),
        "cp_upper": round(cp_upper, 6),
        "prop1_drift": round(prop1_drift, 6) if prop1_drift is not None else None,
        "prop1_slack": round(prop1_slack, 6) if prop1_slack is not None else None,
        "eps_c": round(eps_c, 6) if eps_c is not None else None,
        "compute_ucb": round(compute_ucb, 6) if compute_ucb is not None else None,
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# 6. BCEA (arXiv:2606.16667v5) — Second-Look Value-of-Information Gate (Thm. 2)
# ---------------------------------------------------------------------------
def guard_bcea_second_look_voi_2606_16667(
    p_posterior: float,
    verifier_TV: float,
    alpha: float = 0.10,
    lam: float = 5.0,
    mu: float = 1.0,
    cost_c: float = 0.25,
) -> Dict[str, Any]:
    """BCEA Theorem 2 Eqs. (7)-(8) necessary continuation band for a second look."""
    if not (0.0 <= p_posterior <= 1.0) or not (0.0 <= verifier_TV <= 1.0) or lam <= 0 or mu < 0 or cost_c < 0:
        return {"ok": False, "decision": "INVALID", "issues": ["invalid_bcea_voi_params"]}

    q = 1.0 - alpha - 1.0 / lam
    if not (0.0 < q < 1.0):
        return {"ok": False, "decision": "INVALID", "issues": [f"invalid_breakeven_q:{q:.4f}"]}

    mc = mu * cost_c
    delta_max = lam * verifier_TV * min(p_posterior * (1.0 - q), q * (1.0 - p_posterior))

    if verifier_TV <= 1e-12:
        band_lo, band_hi = float("inf"), float("-inf")
    else:
        band_lo = mc / (lam * (1.0 - q) * verifier_TV)
        band_hi = 1.0 - mc / (lam * q * verifier_TV)

    band_non_empty = band_lo < band_hi
    in_band = band_non_empty and (band_lo < p_posterior < band_hi)
    decision = "LOOK" if in_band else "SKIP"

    reason = "within_voi_continuation_band"
    if not band_non_empty:
        reason = "empty_band_weak_verifier_or_high_cost"
    elif not in_band:
        reason = "posterior_outside_continuation_band"

    return {
        "ok": True,
        "q_breakeven": round(q, 6),
        "mu_c": round(mc, 6),
        "delta_max_eq7": round(delta_max, 6),
        "band_lo_eq8": round(band_lo, 6) if math.isfinite(band_lo) else "inf",
        "band_hi_eq8": round(band_hi, 6) if math.isfinite(band_hi) else "-inf",
        "band_non_empty": band_non_empty,
        "decision": decision,
        "reason": reason,
        "issues": [],
    }


def run_wave134_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified Wave 134 dispatcher for APEX-HERMES v10."""
    results: Dict[str, Any] = {}
    if "nfpa20_curve" in payload:
        results["nfpa20_curve"] = guard_nfpa20_curve_churn_bhp(**payload["nfpa20_curve"])
    if "nfpa20_suction" in payload:
        results["nfpa20_suction"] = guard_nfpa20_suction_velocity(**payload["nfpa20_suction"])
    if "mse_external" in payload:
        results["mse_external"] = guard_mse_external_stability_gec11(**payload["mse_external"])
    if "mse_internal" in payload:
        results["mse_internal"] = guard_mse_internal_pullout_gec11(**payload["mse_internal"])
    if "bcea_cp" in payload:
        results["bcea_cp"] = guard_bcea_clopper_pearson_and_compute_2606_16667(**payload["bcea_cp"])
    if "bcea_voi" in payload:
        results["bcea_voi"] = guard_bcea_second_look_voi_2606_16667(**payload["bcea_voi"])
    return {
        "wave": "wave134_v10_121",
        "all_ok": all(r.get("ok", False) for r in results.values()),
        "results": results,
    }


# ---------------------------------------------------------------------------
# 12 Deterministic Selftests
# ---------------------------------------------------------------------------
def _run_selftests() -> None:
    passed = 0
    total = 12

    # 1. NFPA 20 BM(A): 1000 gpm @ 100 psi PASS (40 psi static suction, 100 HP motor)
    r1 = guard_nfpa20_curve_churn_bhp(
        Q_rated_gpm=1000.0, P_rated_psi=100.0, P_churn_pump_psi=125.0,
        P_100_psi=100.0, P_150_psi=72.0, P_suction_static_psi=40.0,
        eta_150=0.72, motor_rated_hp=100.0, claimed_total_churn_psi=165.0, claimed_whp_150=63.01
    )
    assert r1["ok"] and r1["P_total_churn_psi"] == 165.0 and abs(r1["BHP_150_hp"] - 87.51) < 0.05, r1
    passed += 1

    # 2. NFPA 20 silent trap: omitting static suction (55 psi) hides 180 psi churn failure + ft/1714 WHP trap
    r2 = guard_nfpa20_curve_churn_bhp(
        Q_rated_gpm=1000.0, P_rated_psi=100.0, P_churn_pump_psi=125.0,
        P_100_psi=100.0, P_150_psi=72.0, P_suction_static_psi=55.0,
        eta_150=0.72, motor_rated_hp=75.0, claimed_total_churn_psi=125.0, claimed_whp_150=145.55
    )
    assert not r2["ok"] and any("omitted_static_suction_churn_trap" in i for i in r2["issues"]), r2
    assert any("whp_head_ft_div_1714_trap" in i for i in r2["issues"]), r2
    passed += 1

    # 3. NFPA 20 BM(B): 8-in Sch 40 (ID=7.981 in) PASS at 1500 gpm (9.62 ft/s <= 15 ft/s)
    r3 = guard_nfpa20_suction_velocity(1000.0, 7.981, 15.0, claimed_velocity_fps=9.62)
    assert r3["ok"] and abs(r3["v_150_fps"] - 9.62) < 0.05, r3
    passed += 1

    # 4. NFPA 20 silent trap: 6-in Sch 40 checked at 100% flow (11.11 ft/s) instead of 150% (16.66 ft/s FAIL)
    r4 = guard_nfpa20_suction_velocity(1000.0, 6.065, 10.0, claimed_velocity_fps=11.11)
    assert not r4["ok"] and any("suction_velocity_100pct_trap" in i for i in r4["issues"]), r4
    passed += 1

    # 5. MSE External BM(a): 8.0 m wall ASD PASS (FS=2.204, e=0.7460 m, Meyerhof=218.11 kPa)
    r5 = guard_mse_external_stability_gec11(
        H_m=8.0, L_m=5.6, gamma_r_kNm3=20.0, gamma_b_kNm3=19.0,
        phi_b_deg=30.0, phi_f_deg=30.0, q_kPa=12.0, design_basis="ASD", claimed_sigma_v_kPa=218.11
    )
    assert r5["ok"] and abs(r5["slide_ratio"] - 2.204) < 0.01 and abs(r5["sigma_v_meyerhof_kPa"] - 218.11) < 0.1, r5
    passed += 1

    # 6. MSE External silent trap: trapezoidal stress (287.89 kPa, +31.99%) instead of Meyerhof (218.11 kPa)
    r6 = guard_mse_external_stability_gec11(
        H_m=8.0, L_m=5.6, gamma_r_kNm3=20.0, gamma_b_kNm3=19.0,
        phi_b_deg=30.0, phi_f_deg=30.0, q_kPa=12.0, design_basis="ASD", claimed_sigma_v_kPa=287.89
    )
    assert not r6["ok"] and any("trapezoidal_vs_meyerhof_trap" in i for i in r6["issues"]), r6
    passed += 1

    # 7. MSE Internal BM(b): z=2.0 m ribbed steel strips FAIL (CDR=0.898 < 1.00) & catches K_r=K_a trap (1.378)
    r7 = guard_mse_internal_pullout_gec11(
        H_m=8.0, L_m=5.6, z_m=2.0, gamma_r_kNm3=20.0, phi_r_deg=34.0,
        S_v_m=0.75, S_h_m=0.75, strip_b_m=0.050, q_kPa=12.0, claimed_CDR=1.378
    )
    assert not r7["ok"] and abs(r7["CDR"] - 0.898) < 0.01 and any("mse_kr_equals_ka_trap" in i for i in r7["issues"]), r7
    passed += 1

    # 8. MSE Internal PASS when strip widened to 60 mm (CDR=1.078 >= 1.00)
    r8 = guard_mse_internal_pullout_gec11(
        H_m=8.0, L_m=5.6, z_m=2.0, gamma_r_kNm3=20.0, phi_r_deg=34.0,
        S_v_m=0.75, S_h_m=0.75, strip_b_m=0.060, q_kPa=12.0
    )
    assert r8["ok"] and abs(r8["CDR"] - 1.078) < 0.01, r8
    passed += 1

    # 9. BCEA BM 1 PASS: re-calibrated post-acquisition (1218 acc, 80 err, CP_upper=0.0861 <= 0.10, compute UCB=1.202 <= 1.50)
    r9 = guard_bcea_clopper_pearson_and_compute_2606_16667(
        n_acc=1218, k_err=80, alpha=0.10, delta=0.10, grid_size_Lambda=20,
        n_cal_total=3000, K_hat_extra_passes=1.02, B_max_passes=5, C_compute_budget=1.50
    )
    assert r9["ok"] and abs(r9["cp_upper"] - 0.086134) < 1e-4 and abs(r9["compute_ucb"] - 1.201858) < 1e-4, r9
    passed += 1

    # 10. BCEA BM 1 FAIL silent trap: naive reuse of tau_alpha (1809 acc, 450 err, Prop. 1 drift 0.1850 > 0.0363)
    r10 = guard_bcea_clopper_pearson_and_compute_2606_16667(
        n_acc=1809, k_err=450, alpha=0.10, delta=0.10, grid_size_Lambda=20,
        base_n_acc=1020, base_k_err=65
    )
    assert not r10["ok"] and any("bcea_prop1_naive_drift_trap" in i for i in r10["issues"]), r10
    passed += 1

    # 11. BCEA BM 2 PASS: p=0.68, TV=0.60 -> LOOK (band=(0.2778, 0.8810), delta_max=0.612 > 0.25)
    r11 = guard_bcea_second_look_voi_2606_16667(p_posterior=0.68, verifier_TV=0.60)
    assert r11["ok"] and r11["decision"] == "LOOK" and abs(r11["delta_max_eq7"] - 0.612) < 1e-4, r11
    passed += 1

    # 12. BCEA BM 2 SKIP + unified dispatcher: weak verifier TV=0.15 -> empty band SKIP
    r12 = run_wave134_guards({
        "bcea_voi": {"p_posterior": 0.68, "verifier_TV": 0.15}
    })
    res12 = r12["results"]["bcea_voi"]
    assert r12["all_ok"] and res12["decision"] == "SKIP" and not res12["band_non_empty"], r12
    passed += 1

    print(f"wave134_nfpa20_mse_bcea_v10_121 selftest: {passed}/{total} PASS")


if __name__ == "__main__":
    _run_selftests()
