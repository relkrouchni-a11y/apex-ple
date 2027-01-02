"""
APEX-HERMES v10.107 — Wave 120 Deterministic Engineering & Agent-Calibration Guards
====================================================================================
1. Building Envelope Physics (EN ISO 10211 & EN ISO 13788):
   - Effective U-value with linear (psi) & point (chi) thermal bridges + surface
     temperature factor f_Rsi mould check (mandatory R_si = 0.25 m^2K/W vs 0.13 trap).
   - Monthly Glaser interstitial condensation flux & mass accumulation with dual-branch
     saturation vapor pressure p_sat(T >= 0 water vs T < 0 ice) and delta_0 = 2.0e-10.
2. Stormwater Detention Basin & Spillway Hydraulics (FHWA HEC-22 / USACE HEC-HMS / Villemonte):
   - Sharp-crested rectangular weir (Francis end contractions) / V-notch weir with
     Villemonte (1947) submergence reduction + sharp-edged orifice composite discharge.
   - Modified Puls (Storage-Indication) reservoir routing step + volume continuity check.
3. Robust Calibration of Interactive Verification Systems for LLM Agents (arXiv:2612.40035v1):
   - Single-run KL-divergence robust risk target alpha_tilde* (Prop. 1, Eq. 26, Remark 1)
     and worst-case adversarial risk q_rho(t).
   - Finite-sample RLTT certification via exact Hoeffding-Bentkus p-value & FWER
     (Theorem 1, Eq. 14 & Eq. 24).

Pure Python stdlib only. Zero external dependencies.
"""

from __future__ import annotations

import json
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. EN ISO 10211 Thermal Bridges & EN ISO 13788 Surface / Interstitial Glaser
# ---------------------------------------------------------------------------

def _iso13788_psat_pa(temp_c: float) -> float:
    """EN ISO 13788 saturation vapor pressure in Pa (water >= 0 C, ice < 0 C)."""
    if temp_c >= 0.0:
        return 610.5 * math.exp((17.269 * temp_c) / (237.3 + temp_c))
    return 610.5 * math.exp((21.875 * temp_c) / (265.5 + temp_c))


def _iso13788_dewpoint_c(pv_pa: float) -> float:
    """Inverse EN ISO 13788 p_sat(T) -> T in deg C."""
    if pv_pa <= 0.0:
        raise ValueError("pv_pa must be > 0")
    ln_ratio = math.log(pv_pa / 610.5)
    if pv_pa >= 610.5:
        return (237.3 * ln_ratio) / (17.269 - ln_ratio)
    return (265.5 * ln_ratio) / (21.875 - ln_ratio)


def verify_iso10211_ueff_and_frsi(
    clear_field_R_layers: float,
    area_m2: float,
    linear_bridges: Sequence[Tuple[float, float]] = (),
    point_bridges_wk: Sequence[float] = (),
    R_se: float = 0.04,
    R_si_heatloss: float = 0.13,
    R_si_mould: float = 0.25,
    theta_i_c: float = 20.0,
    RH_i_pct: float = 60.0,
    theta_e_c: float = 0.0,
    mould_rh_crit_pct: float = 80.0,
    claimed_U_eff: Optional[float] = None,
    claimed_f_Rsi: Optional[float] = None,
    claimed_mould_pass: Optional[bool] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify EN ISO 10211 U_eff and EN ISO 13788 f_Rsi mould check.
    Catches:
      - Dropping negative external-dimension psi_e corners.
      - Using EN ISO 6946 R_si=0.13 instead of EN ISO 13788 R_si=0.25 for f_Rsi mould check.
    """
    errors: List[str] = []
    if area_m2 <= 0.0 or clear_field_R_layers <= 0.0:
        return {"passed": False, "errors": ["INVALID_GEOMETRY_OR_R"]}
    if abs(R_si_mould - 0.25) > 1e-6:
        errors.append(
            f"ISO13788_RSI_MOULD_TRAP: R_si_mould={R_si_mould:.3f} != 0.25 m2K/W (EN ISO 13788 mandatory for mould)"
        )

    R_T_heatloss = R_si_heatloss + clear_field_R_layers + R_se
    U_0 = 1.0 / R_T_heatloss
    sum_psi_L = sum(psi * length for psi, length in linear_bridges)
    sum_chi = sum(point_bridges_wk)
    U_eff = U_0 + sum_psi_L / area_m2 + sum_chi / area_m2

    # Mould check with mandatory R_si = 0.25 m^2K/W
    R_T_mould = 0.25 + clear_field_R_layers + R_se
    f_Rsi_exact = 1.0 - (0.25 / R_T_mould)
    theta_si = theta_e_c + f_Rsi_exact * (theta_i_c - theta_e_c)

    p_sat_i = _iso13788_psat_pa(theta_i_c)
    p_i = p_sat_i * (RH_i_pct / 100.0)
    p_sat_si_min = p_i / (mould_rh_crit_pct / 100.0)
    theta_si_min = _iso13788_dewpoint_c(p_sat_si_min)
    f_Rsi_min = (theta_si_min - theta_e_c) / (theta_i_c - theta_e_c)
    mould_pass_exact = f_Rsi_exact >= f_Rsi_min - 1e-9

    # Diagnostic comparison with wrong R_si = 0.13
    f_Rsi_wrong_013 = 1.0 - (0.13 / (0.13 + clear_field_R_layers + R_se))

    if claimed_U_eff is not None:
        rel_err = abs(claimed_U_eff - U_eff) / max(abs(U_eff), 1e-9)
        if rel_err > rel_tol:
            errors.append(
                f"ISO10211_UEFF_MISMATCH: claimed={claimed_U_eff:.4f} vs exact={U_eff:.4f} W/m2K (rel_err={rel_err:.2%})"
            )

    if claimed_f_Rsi is not None:
        if abs(claimed_f_Rsi - f_Rsi_exact) > 0.01:
            trap_hint = (
                " [likely EN ISO 6946 R_si=0.13 trap]"
                if abs(claimed_f_Rsi - f_Rsi_wrong_013) < 0.015
                else ""
            )
            errors.append(
                f"ISO13788_FRSI_MISMATCH: claimed={claimed_f_Rsi:.4f} vs exact(R_si=0.25)={f_Rsi_exact:.4f}{trap_hint}"
            )

    if claimed_mould_pass is not None and claimed_mould_pass != mould_pass_exact:
        errors.append(
            f"ISO13788_MOULD_VERDICT_FLIP: claimed_pass={claimed_mould_pass} vs exact_pass={mould_pass_exact} "
            f"(f_Rsi={f_Rsi_exact:.4f} vs f_Rsi_min={f_Rsi_min:.4f})"
        )

    return {
        "passed": len(errors) == 0,
        "U_0": round(U_0, 6),
        "U_eff": round(U_eff, 6),
        "f_Rsi": round(f_Rsi_exact, 6),
        "f_Rsi_min": round(f_Rsi_min, 6),
        "theta_si_c": round(theta_si, 4),
        "mould_pass": mould_pass_exact,
        "errors": errors,
    }


def verify_iso13788_glaser_monthly(
    R_cum_to_interface: float,
    R_total: float,
    sd_1_m: float,
    sd_2_m: float,
    theta_i_c: float,
    RH_i_pct: float,
    theta_e_c: float,
    RH_e_pct: float,
    days_in_month: int = 31,
    delta_0: float = 2.0e-10,
    claimed_theta_c: Optional[float] = None,
    claimed_gc_kg_m2_s: Optional[float] = None,
    claimed_M_month_kg_m2: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify EN ISO 13788 monthly Glaser interstitial condensation flux & mass accumulation.
    Catches:
      - Entering s_d in mm instead of m (1000x flux error).
      - Using T >= 0 water Magnus constants below freezing (ice branch omitted).
      - Omitting delta_0 = 2.0e-10 kg/(m*s*Pa).
    """
    errors: List[str] = []
    if R_total <= 0.0 or sd_1_m <= 0.0 or sd_2_m <= 0.0 or days_in_month <= 0:
        return {"passed": False, "errors": ["INVALID_GLASER_INPUTS"]}

    theta_c = theta_i_c - (R_cum_to_interface / R_total) * (theta_i_c - theta_e_c)
    p_i = _iso13788_psat_pa(theta_i_c) * (RH_i_pct / 100.0)
    p_e = _iso13788_psat_pa(theta_e_c) * (RH_e_pct / 100.0)
    p_sat_c = _iso13788_psat_pa(theta_c)

    p_lin_c = p_i - (sd_1_m / (sd_1_m + sd_2_m)) * (p_i - p_e)
    condensation_occurs = p_lin_c > p_sat_c

    g_in = delta_0 * (p_i - p_sat_c) / sd_1_m
    g_out = delta_0 * (p_sat_c - p_e) / sd_2_m
    g_c = g_in - g_out
    M_month = g_c * (days_in_month * 86400.0)

    if claimed_theta_c is not None and abs(claimed_theta_c - theta_c) > 0.15:
        errors.append(
            f"GLASER_TEMP_MISMATCH: claimed={claimed_theta_c:.3f} C vs exact={theta_c:.3f} C"
        )

    if claimed_gc_kg_m2_s is not None:
        rel_err = abs(claimed_gc_kg_m2_s - g_c) / max(abs(g_c), 1e-15)
        if rel_err > rel_tol:
            errors.append(
                f"GLASER_FLUX_MISMATCH: claimed={claimed_gc_kg_m2_s:.4e} vs exact={g_c:.4e} kg/(m2*s) (rel_err={rel_err:.2%})"
            )

    if claimed_M_month_kg_m2 is not None:
        rel_err = abs(claimed_M_month_kg_m2 - M_month) / max(abs(M_month), 1e-12)
        if rel_err > rel_tol:
            trap_hint = (
                " [likely s_d mm-vs-m 1000x unit trap]"
                if abs(claimed_M_month_kg_m2 * 1000.0 - M_month) / max(abs(M_month), 1e-12) < 0.05
                else ""
            )
            errors.append(
                f"GLASER_MASS_MISMATCH: claimed={claimed_M_month_kg_m2:.5f} vs exact={M_month:.5f} kg/m2 (rel_err={rel_err:.2%}){trap_hint}"
            )

    return {
        "passed": len(errors) == 0,
        "theta_c": round(theta_c, 4),
        "p_sat_c_pa": round(p_sat_c, 3),
        "p_lin_c_pa": round(p_lin_c, 3),
        "condensation_occurs": condensation_occurs,
        "g_c_kg_m2_s": g_c,
        "M_month_kg_m2": round(M_month, 6),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# 2. Stormwater Spillway Weirs (Francis + Villemonte) & Modified Puls Routing
# ---------------------------------------------------------------------------

def verify_weir_francis_villemonte(
    weir_type: str,
    H1_m: float,
    H2_m: float = 0.0,
    L_m: float = 2.0,
    n_contractions: int = 2,
    C_w_si: float = 1.838,
    theta_deg: float = 90.0,
    C_v_si: float = 1.365218,
    orifice_D_m: Optional[float] = None,
    orifice_Cd: float = 0.60,
    orifice_h_m: float = 0.0,
    claimed_Q_weir_m3s: Optional[float] = None,
    claimed_Q_total_m3s: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify rectangular sharp-crested weir (Francis end contractions) or V-notch weir
    with Villemonte (1947) submergence reduction and optional sharp-edged orifice.
    Catches:
      - Omitting Villemonte submergence factor [1 - (H2/H1)^n]^0.385 (+27.2% at H2/H1=0.60).
      - Forgetting 0.1*n*H1 Francis end contractions (+5.3%).
      - Using USCS C_w=3.33 with SI meters (+81.2%).
    """
    errors: List[str] = []
    if H1_m <= 0.0 or H2_m < 0.0 or H2_m >= H1_m:
        return {"passed": False, "errors": ["INVALID_WEIR_HEADS"]}

    wtype = weir_type.lower()
    if wtype == "rectangular":
        if C_w_si > 2.5:
            errors.append(
                f"WEIR_USCS_CW_IN_SI_TRAP: C_w_si={C_w_si:.3f} looks like USCS (~3.33) instead of SI (~1.838)"
            )
        L_eff = L_m - 0.1 * n_contractions * H1_m
        if L_eff <= 0.0:
            return {"passed": False, "errors": ["NONPOSITIVE_EFFECTIVE_CREST"]}
        Q_free = C_w_si * L_eff * (H1_m ** 1.5)
        n_exp = 1.5
    elif wtype == "v_notch":
        Q_free = C_v_si * math.tan(math.radians(theta_deg / 2.0)) * (H1_m ** 2.5)
        n_exp = 2.5
    else:
        return {"passed": False, "errors": [f"UNSUPPORTED_WEIR_TYPE:{weir_type}"]}

    if H2_m > 0.0:
        villemonte_factor = (1.0 - (H2_m / H1_m) ** n_exp) ** 0.385
    else:
        villemonte_factor = 1.0
    Q_weir = Q_free * villemonte_factor

    Q_orifice = 0.0
    if orifice_D_m is not None and orifice_D_m > 0.0 and orifice_h_m > 0.0:
        area_orif = math.pi * (orifice_D_m ** 2) / 4.0
        Q_orifice = orifice_Cd * area_orif * math.sqrt(2.0 * 9.80665 * orifice_h_m)

    Q_total = Q_weir + Q_orifice

    if claimed_Q_weir_m3s is not None:
        rel_err = abs(claimed_Q_weir_m3s - Q_weir) / max(Q_weir, 1e-9)
        if rel_err > rel_tol:
            trap_hint = ""
            if H2_m > 0.0 and abs(claimed_Q_weir_m3s - Q_free) / max(Q_free, 1e-9) < 0.02:
                trap_hint = " [likely omitted Villemonte submergence factor]"
            errors.append(
                f"WEIR_DISCHARGE_MISMATCH: claimed={claimed_Q_weir_m3s:.6f} vs exact={Q_weir:.6f} m3/s (rel_err={rel_err:.2%}){trap_hint}"
            )

    if claimed_Q_total_m3s is not None:
        rel_err = abs(claimed_Q_total_m3s - Q_total) / max(Q_total, 1e-9)
        if rel_err > rel_tol:
            errors.append(
                f"COMPOSITE_OUTFLOW_MISMATCH: claimed={claimed_Q_total_m3s:.6f} vs exact={Q_total:.6f} m3/s (rel_err={rel_err:.2%})"
            )

    return {
        "passed": len(errors) == 0,
        "Q_free_m3s": round(Q_free, 6),
        "villemonte_factor": round(villemonte_factor, 6),
        "Q_weir_m3s": round(Q_weir, 6),
        "Q_orifice_m3s": round(Q_orifice, 6),
        "Q_total_m3s": round(Q_total, 6),
        "errors": errors,
    }


def verify_modified_puls_routing(
    dt_s: float,
    I_t_m3s: float,
    I_next_m3s: float,
    S_t_m3: float,
    O_t_m3s: float,
    storage_outflow_table: Sequence[Tuple[float, float]],
    claimed_SI_next_m3s: Optional[float] = None,
    claimed_O_next_m3s: Optional[float] = None,
    claimed_S_next_m3: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify one Modified Puls (Storage-Indication) reservoir routing step and volume conservation.
    Catches:
      - Sign error (+O_t instead of -O_t) on RHS (+28.9% outflow error).
      - Mixing dt in minutes instead of seconds (60x storage term error).
    """
    errors: List[str] = []
    if dt_s <= 0.0 or len(storage_outflow_table) < 2:
        return {"passed": False, "errors": ["INVALID_PULS_INPUTS"]}

    # Build storage-indication curve: (SI = 2*S/dt + O, O, S)
    curve = sorted(
        [(2.0 * S / dt_s + O, O, S) for S, O in storage_outflow_table],
        key=lambda x: x[0],
    )
    SI_rhs = (I_t_m3s + I_next_m3s) + (2.0 * S_t_m3 / dt_s - O_t_m3s)
    SI_wrong_plus_Ot = (I_t_m3s + I_next_m3s) + (2.0 * S_t_m3 / dt_s + O_t_m3s)

    if SI_rhs < curve[0][0] - 1e-9 or SI_rhs > curve[-1][0] + 1e-9:
        return {
            "passed": False,
            "SI_next_m3s": round(SI_rhs, 6),
            "errors": [f"PULS_OUT_OF_TABLE_BOUNDS: SI_next={SI_rhs:.4f} outside [{curve[0][0]:.4f}, {curve[-1][0]:.4f}]"],
        }

    # Linear interpolation
    O_next = curve[-1][1]
    S_next = curve[-1][2]
    for i in range(len(curve) - 1):
        si0, o0, s0 = curve[i]
        si1, o1, s1 = curve[i + 1]
        if si0 <= SI_rhs <= si1:
            frac = 0.0 if si1 == si0 else (SI_rhs - si0) / (si1 - si0)
            O_next = o0 + frac * (o1 - o0)
            S_next = s0 + frac * (s1 - s0)
            break

    dS_table = S_next - S_t_m3
    dS_cont = 0.5 * (I_t_m3s + I_next_m3s - O_t_m3s - O_next) * dt_s
    cont_residual_m3 = abs(dS_table - dS_cont)

    if claimed_SI_next_m3s is not None:
        rel_err = abs(claimed_SI_next_m3s - SI_rhs) / max(abs(SI_rhs), 1e-9)
        if rel_err > rel_tol:
            trap_hint = (
                " [likely +O_t sign-flip trap instead of -O_t]"
                if abs(claimed_SI_next_m3s - SI_wrong_plus_Ot) / max(abs(SI_wrong_plus_Ot), 1e-9) < 0.02
                else ""
            )
            errors.append(
                f"PULS_SI_MISMATCH: claimed={claimed_SI_next_m3s:.4f} vs exact={SI_rhs:.4f} m3/s (rel_err={rel_err:.2%}){trap_hint}"
            )

    if claimed_O_next_m3s is not None:
        rel_err = abs(claimed_O_next_m3s - O_next) / max(abs(O_next), 1e-9)
        if rel_err > rel_tol:
            errors.append(
                f"PULS_OUTFLOW_MISMATCH: claimed={claimed_O_next_m3s:.4f} vs exact={O_next:.4f} m3/s (rel_err={rel_err:.2%})"
            )

    if claimed_S_next_m3 is not None:
        rel_err = abs(claimed_S_next_m3 - S_next) / max(abs(S_next), 1e-9)
        if rel_err > rel_tol:
            errors.append(
                f"PULS_STORAGE_MISMATCH: claimed={claimed_S_next_m3:.2f} vs exact={S_next:.2f} m3 (rel_err={rel_err:.2%})"
            )

    return {
        "passed": len(errors) == 0,
        "SI_next_m3s": round(SI_rhs, 6),
        "O_next_m3s": round(O_next, 6),
        "S_next_m3": round(S_next, 4),
        "dS_continuity_m3": round(dS_cont, 4),
        "continuity_residual_m3": round(cont_residual_m3, 6),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# 3. Robust Calibration of Interactive Verification (arXiv:2612.40035v1)
# ---------------------------------------------------------------------------

def _bernoulli_kl(u: float, v: float) -> float:
    """Binary KL divergence kl(u || v) = u*ln(u/v) + (1-u)*ln((1-u)/(1-v))."""
    if u < 0.0 or u > 1.0 or v <= 0.0 or v >= 1.0:
        if u == 0.0 and v == 0.0:
            return 0.0
        if u == 1.0 and v == 1.0:
            return 0.0
        return float("inf")
    t1 = 0.0 if u == 0.0 else u * math.log(u / v)
    t2 = 0.0 if u == 1.0 else (1.0 - u) * math.log((1.0 - u) / (1.0 - v))
    return t1 + t2


def _solve_alpha_tilde_star_kl(alpha: float, rho: float) -> float:
    """Unique root alpha_tilde* in (0, alpha) of kl(alpha || alpha_tilde*) = rho (Remark 1)."""
    if rho <= 0.0:
        return alpha
    lo, hi = 1e-12, alpha
    if _bernoulli_kl(alpha, lo) < rho:
        return 0.0
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if _bernoulli_kl(alpha, mid) > rho:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _worst_case_risk_kl(t_nom: float, rho: float) -> float:
    """q_rho(t) = sup { q in [t, 1] : kl(q || t) <= rho }."""
    if rho <= 0.0:
        return t_nom
    if t_nom >= 1.0:
        return 1.0
    if _bernoulli_kl(1.0, t_nom) <= rho:
        return 1.0
    lo, hi = t_nom, 1.0 - 1e-12
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if _bernoulli_kl(mid, t_nom) <= rho:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def verify_rltt_kl_robust_target(
    alpha_target: float,
    rho_kl: float,
    nominal_risk_t: float,
    claimed_alpha_tilde_star: Optional[float] = None,
    claimed_worst_case_q: Optional[float] = None,
    claimed_certified: Optional[bool] = None,
    tol: float = 0.005,
) -> Dict[str, Any]:
    """
    Guard 1 from arXiv:2612.40035v1 (Prop. 1, Eq. 26, Remark 1, Eq. 45):
    Verifies robust KL risk target alpha_tilde* and worst-case adversarial risk q_rho(t) <= alpha.
    Catches the naive-LTT trap where nominal_risk_t < alpha_target yet q_rho(t) > alpha_target.
    """
    errors: List[str] = []
    if not (0.0 < alpha_target < 1.0) or rho_kl < 0.0 or not (0.0 < nominal_risk_t < 1.0):
        return {"passed": False, "errors": ["INVALID_RLTT_KL_INPUTS"]}

    alpha_tilde_star = _solve_alpha_tilde_star_kl(alpha_target, rho_kl)
    q_rho = _worst_case_risk_kl(nominal_risk_t, rho_kl)
    certified_exact = (nominal_risk_t <= alpha_tilde_star + 1e-12) and (q_rho <= alpha_target + 1e-9)

    if not certified_exact:
        errors.append(
            f"RLTT_KL_ADVERSARIAL_RISK_EXCEEDED: nominal t={nominal_risk_t:.4f} > alpha_tilde*={alpha_tilde_star:.6f} "
            f"(worst-case q_rho={q_rho:.6f} > alpha={alpha_target:.4f})"
        )

    if claimed_alpha_tilde_star is not None and abs(claimed_alpha_tilde_star - alpha_tilde_star) > tol:
        errors.append(
            f"RLTT_ALPHA_TILDE_MISMATCH: claimed={claimed_alpha_tilde_star:.6f} vs exact={alpha_tilde_star:.6f}"
        )

    if claimed_worst_case_q is not None and abs(claimed_worst_case_q - q_rho) > tol:
        errors.append(
            f"RLTT_WORST_CASE_Q_MISMATCH: claimed={claimed_worst_case_q:.6f} vs exact={q_rho:.6f}"
        )

    if claimed_certified is not None and claimed_certified != certified_exact:
        errors.append(
            f"RLTT_KL_CERT_MISMATCH: claimed={claimed_certified} vs exact={certified_exact}"
        )

    return {
        "passed": len(errors) == 0,
        "alpha_tilde_star": round(alpha_tilde_star, 6),
        "worst_case_q_rho": round(q_rho, 6),
        "certified": certified_exact,
        "errors": errors,
    }


def _binom_cdf(k: int, n: int, p: float) -> float:
    """Exact Pr[Bin(n, p) <= k] using log-gamma to avoid overflow."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    log_p = math.log(p)
    log_1mp = math.log(1.0 - p)
    total = 0.0
    for i in range(k + 1):
        log_pmf = (
            math.lgamma(n + 1)
            - math.lgamma(i + 1)
            - math.lgamma(n - i + 1)
            + i * log_p
            + (n - i) * log_1mp
        )
        total += math.exp(log_pmf)
    return min(1.0, total)


def verify_rltt_hoeffding_bentkus_fwer(
    n_cal: int,
    k_errors: int,
    alpha_tilde_star: float,
    delta_fwer: float,
    num_candidates: int = 1,
    method: str = "bonferroni",
    claimed_p_hb: Optional[float] = None,
    claimed_certified: Optional[bool] = None,
    tol: float = 0.002,
) -> Dict[str, Any]:
    """
    Guard 2 from arXiv:2612.40035v1 (Eq. 14 & Theorem 1 Eq. 24):
    Exact Hoeffding-Bentkus p-value and FWER-controlled certification.
    Catches finite-sample traps where k/n < alpha_tilde* yet p_HB > delta_eff.
    """
    errors: List[str] = []
    if n_cal <= 0 or k_errors < 0 or k_errors > n_cal or not (0.0 < alpha_tilde_star < 1.0) or not (0.0 < delta_fwer < 1.0) or num_candidates < 1:
        return {"passed": False, "errors": ["INVALID_RLTT_HB_INPUTS"]}

    r_hat = k_errors / float(n_cal)
    hoeffding_term = math.exp(-n_cal * _bernoulli_kl(min(r_hat, alpha_tilde_star), alpha_tilde_star))
    bentkus_term = min(1.0, math.e * _binom_cdf(math.ceil(n_cal * r_hat), n_cal, alpha_tilde_star))
    p_hb = min(hoeffding_term, bentkus_term)

    if method.lower() == "bonferroni":
        delta_eff = delta_fwer / float(num_candidates)
    elif method.lower() == "fst":
        delta_eff = delta_fwer
    else:
        return {"passed": False, "errors": [f"UNSUPPORTED_FWER_METHOD:{method}"]}

    certified_exact = p_hb <= delta_eff + 1e-12
    if not certified_exact:
        errors.append(
            f"RLTT_HB_FINITE_SAMPLE_FAIL: p_HB={p_hb:.6f} > delta_eff={delta_eff:.6f} "
            f"(R_hat={r_hat:.4f}, alpha_tilde*={alpha_tilde_star:.6f}, n={n_cal})"
        )

    if claimed_p_hb is not None and abs(claimed_p_hb - p_hb) > tol:
        errors.append(
            f"RLTT_PHB_MISMATCH: claimed={claimed_p_hb:.6f} vs exact={p_hb:.6f}"
        )

    if claimed_certified is not None and claimed_certified != certified_exact:
        errors.append(
            f"RLTT_HB_CERT_MISMATCH: claimed={claimed_certified} vs exact={certified_exact}"
        )

    return {
        "passed": len(errors) == 0,
        "R_hat": round(r_hat, 6),
        "hoeffding_term": round(hoeffding_term, 6),
        "bentkus_term": round(bentkus_term, 6),
        "p_HB": round(p_hb, 6),
        "delta_eff": round(delta_eff, 6),
        "certified": certified_exact,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Repair Hint Builder for serve.py
# ---------------------------------------------------------------------------

def build_wave120_glaser_villemonte_rltt_hint(findings: Any) -> str:
    txt = str(findings).lower()
    hints: List[str] = []
    if any(k in txt for k in ("iso10211", "iso13788", "frsi", "glaser", "mould", "mold", "psi_e", "thermal bridge")):
        hints.append(
            "ISO10211-13788: Use R_si=0.25 m2K/W (NOT 0.13) for f_Rsi mould check, keep negative external psi_e corners, "
            "use ice branch p_sat(T<0) and s_d in meters with delta_0=2.0e-10 in Glaser."
        )
    if any(k in txt for k in ("weir", "villemonte", "francis", "puls", "storage_indication", "wave120_weir", "wave120_puls")):
        hints.append(
            "WEIR-PULS-HYDRAULICS: Apply Francis L_eff=L-0.1*n*H1, Villemonte factor [1-(H2/H1)^n]^0.385, SI C_w=1.838 (NOT 3.33), "
            "and Modified Puls RHS = (I_t+I_next) + (2*S_t/dt - O_t) with dt in seconds."
        )
    if any(k in txt for k in ("rltt", "2612.40035", "hoeffding", "bentkus", "alpha_tilde", "fwer")):
        hints.append(
            "RLTT-2612.40035: Certify nominal risk t <= alpha_tilde* (solving kl(alpha||alpha_tilde*)=rho) AND finite-sample "
            "p_HB(R_hat; alpha_tilde*) <= delta_eff (Bonferroni delta/|Lambda| or FST delta)."
        )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# 12/12 Self-Test Suite (6 Nominal PASS + 6 Realistic Sabotage FAIL)
# ---------------------------------------------------------------------------

def run_wave120_selftest() -> Dict[str, Any]:
    results: Dict[str, bool] = {}

    # T01: ISO 10211 U_eff + ISO 13788 f_Rsi PASS (with negative psi_e & R_si=0.25)
    r1 = verify_iso10211_ueff_and_frsi(
        clear_field_R_layers=3.586397,
        area_m2=20.0,
        linear_bridges=[(-0.05, 8.0), (0.20, 5.0), (0.04, 6.0)],
        point_bridges_wk=[0.004] * 10,
        theta_i_c=20.0,
        RH_i_pct=60.0,
        theta_e_c=0.0,
        claimed_U_eff=0.3102,
        claimed_f_Rsi=0.9355,
        claimed_mould_pass=True,
    )
    results["T01_iso10211_ueff_frsi_pass"] = r1["passed"]

    # T02: ISO 13788 R_si=0.13 FALSE PASS trap FAIL (R_layers=0.45 -> f_Rsi=0.6622 FAIL vs wrong 0.7903 PASS)
    r2 = verify_iso10211_ueff_and_frsi(
        clear_field_R_layers=0.45,
        area_m2=10.0,
        theta_i_c=20.0,
        RH_i_pct=60.0,
        theta_e_c=0.0,
        claimed_f_Rsi=0.7903,
        claimed_mould_pass=True,
    )
    results["T02_iso13788_rsi013_trap_fail"] = (not r2["passed"]) and any("R_si=0.13" in e for e in r2["errors"])

    # T03: ISO 13788 Monthly Glaser PASS (January condensation M=1.8886 kg/m^2)
    r3 = verify_iso13788_glaser_monthly(
        R_cum_to_interface=3.037143,
        R_total=3.342143,
        sd_1_m=0.2250,
        sd_2_m=6.3000,
        theta_i_c=20.0,
        RH_i_pct=55.0,
        theta_e_c=-5.0,
        RH_e_pct=85.0,
        days_in_month=31,
        claimed_theta_c=-2.719,
        claimed_M_month_kg_m2=1.8886,
    )
    results["T03_iso13788_glaser_pass"] = r3["passed"]

    # T04: ISO 13788 Glaser s_d in mm (1000x trap) FAIL
    r4 = verify_iso13788_glaser_monthly(
        R_cum_to_interface=3.037143,
        R_total=3.342143,
        sd_1_m=0.2250,
        sd_2_m=6.3000,
        theta_i_c=20.0,
        RH_i_pct=55.0,
        theta_e_c=-5.0,
        RH_e_pct=85.0,
        days_in_month=31,
        claimed_M_month_kg_m2=0.001889,
    )
    results["T04_iso13788_glaser_mm_trap_fail"] = (not r4["passed"]) and any("1000x" in e for e in r4["errors"])

    # T05: Composite submerged rectangular weir (Francis + Villemonte) + orifice PASS
    r5 = verify_weir_francis_villemonte(
        weir_type="rectangular",
        H1_m=0.50,
        H2_m=0.30,
        L_m=2.00,
        n_contractions=2,
        C_w_si=1.838,
        orifice_D_m=0.30,
        orifice_Cd=0.60,
        orifice_h_m=1.50,
        claimed_Q_weir_m3s=0.970613,
        claimed_Q_total_m3s=1.200653,
    )
    results["T05_weir_villemonte_pass"] = r5["passed"]

    # T06: Weir omitting Villemonte submergence factor (+27.2% trap) FAIL
    r6 = verify_weir_francis_villemonte(
        weir_type="rectangular",
        H1_m=0.50,
        H2_m=0.30,
        L_m=2.00,
        n_contractions=2,
        C_w_si=1.838,
        claimed_Q_weir_m3s=1.234679,
    )
    results["T06_weir_villemonte_omitted_fail"] = (not r6["passed"]) and any("Villemonte" in e for e in r6["errors"])

    # T07: Modified Puls storage-indication routing PASS
    puls_table = [(0.0, 0.0), (1800.0, 2.0), (3600.0, 4.5), (5400.0, 7.5), (7200.0, 11.0)]
    r7 = verify_modified_puls_routing(
        dt_s=900.0,
        I_t_m3s=4.0,
        I_next_m3s=10.0,
        S_t_m3=1800.0,
        O_t_m3s=2.0,
        storage_outflow_table=puls_table,
        claimed_SI_next_m3s=16.0,
        claimed_O_next_m3s=6.0,
        claimed_S_next_m3=4500.0,
    )
    results["T07_modified_puls_pass"] = r7["passed"] and r7["continuity_residual_m3"] < 1e-6

    # T08: Modified Puls +O_t sign-flip trap (+28.9% outflow) FAIL
    r8 = verify_modified_puls_routing(
        dt_s=900.0,
        I_t_m3s=4.0,
        I_next_m3s=10.0,
        S_t_m3=1800.0,
        O_t_m3s=2.0,
        storage_outflow_table=puls_table,
        claimed_SI_next_m3s=20.0,
        claimed_O_next_m3s=7.7333,
    )
    results["T08_modified_puls_signflip_fail"] = (not r8["passed"]) and any("+O_t" in e for e in r8["errors"])

    # T09: RLTT KL robust target PASS (alpha=0.275, rho=0.02, t=0.180 <= 0.192408)
    r9 = verify_rltt_kl_robust_target(
        alpha_target=0.275,
        rho_kl=0.02,
        nominal_risk_t=0.180,
        claimed_alpha_tilde_star=0.192408,
        claimed_worst_case_q=0.260753,
        claimed_certified=True,
    )
    results["T09_rltt_kl_pass"] = r9["passed"]

    # T10: RLTT KL naive-LTT trap FAIL (t=0.220 < 0.275 yet q_rho=0.306240 > 0.275)
    r10 = verify_rltt_kl_robust_target(
        alpha_target=0.275,
        rho_kl=0.02,
        nominal_risk_t=0.220,
        claimed_certified=True,
    )
    results["T10_rltt_kl_naive_trap_fail"] = (not r10["passed"]) and any("RLTT_KL_ADVERSARIAL_RISK_EXCEEDED" in e for e in r10["errors"])

    # T11: RLTT Hoeffding-Bentkus FWER PASS (22/200, p_HB=0.003261 <= 0.01)
    r11 = verify_rltt_hoeffding_bentkus_fwer(
        n_cal=200,
        k_errors=22,
        alpha_tilde_star=0.192408,
        delta_fwer=0.05,
        num_candidates=5,
        method="bonferroni",
        claimed_p_hb=0.003261,
        claimed_certified=True,
    )
    results["T11_rltt_hb_fwer_pass"] = r11["passed"]

    # T12: RLTT Hoeffding-Bentkus finite-sample trap FAIL (30/200=0.150 < 0.1924 yet p_HB=0.198365 > 0.01)
    r12 = verify_rltt_hoeffding_bentkus_fwer(
        n_cal=200,
        k_errors=30,
        alpha_tilde_star=0.192408,
        delta_fwer=0.05,
        num_candidates=5,
        method="bonferroni",
        claimed_certified=True,
    )
    results["T12_rltt_hb_finite_sample_fail"] = (not r12["passed"]) and any("RLTT_HB_FINITE_SAMPLE_FAIL" in e for e in r12["errors"])

    passed_count = sum(1 for v in results.values() if v)
    return {
        "passed": passed_count == len(results),
        "passed_count": passed_count,
        "total": len(results),
        "tests": results,
    }


if __name__ == "__main__":
    out = run_wave120_selftest()
    print(json.dumps(out, indent=2))
    if not out["passed"]:
        raise SystemExit(1)
