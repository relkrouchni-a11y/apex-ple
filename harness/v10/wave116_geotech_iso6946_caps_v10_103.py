"""APEX-HERMES v10.103 — Wave 116: Geotechnical Bearing Capacity & 1D Consolidation +
EN ISO 6946/13788 Building Physics + CAPS Cascaded Adaptive Pairwise Selection (arXiv:2605.15513v2).

Pure-Python stdlib (`math` only) deterministic verification guards:
1. Shallow Foundation Bearing Capacity (Meyerhof 1963 / Vesic 1973 / Hansen 1970 / Eurocode 7 Annex D + 3-case GWT).
2. 1D Primary Consolidation Settlement (Terzaghi NC / OC Case 1 / OC Case 2; log10 vs ln & pure-Cc traps).
3. Multilayer Thermal Resistance & U-Value (EN ISO 6946:2017 Table 7 + NIST SP 811 SI<->IP 5.678263).
4. Interior Surface Condensation, f_Rsi & 80% RH Mold Risk (EN ISO 13788:2012 split Magnus + R_si=0.25 vs 0.13).
5. CAPS Verifier Cost Budget, Telescoping & Parity Cross-Check (arXiv:2605.15513v2 Eq. 6, 10, 13, App. C.3).
6. CAPS Confidence-Weighted Stage-C Scoring & CAPS-R Rescue Gate (arXiv:2605.15513v2 Eq. 2-5).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

GAMMA_WATER_KN_M3 = 9.81
NIST_U_IP_TO_SI = 5.678263  # 1 Btu_IT/(h*ft^2*F) = 5.678263 W/(m^2*K)

ISO6946_TABLE7_SURFACE_R: Dict[str, Tuple[float, float]] = {
    "horizontal": (0.13, 0.04),  # walls
    "upward": (0.10, 0.04),      # roofs / ceilings
    "downward": (0.17, 0.04),    # floors
}


# ---------------------------------------------------------------------------
# Guard 1: Shallow Foundation Bearing Capacity (Meyerhof / Vesic / Hansen / EC7 + GWT)
# ---------------------------------------------------------------------------
def verify_shallow_foundation_bearing_capacity(
    B_m: float,
    L_m: float,
    D_f_m: float,
    c_kpa: float,
    phi_deg: float,
    gamma_kn_m3: float,
    gamma_sat_kn_m3: float,
    D_w_m: float,
    method: str = "vesic",
    inclination_deg: float = 0.0,
    factor_of_safety: float = 3.0,
    claimed_qu_kpa: Optional[float] = None,
    claimed_qa_kpa: Optional[float] = None,
    claimed_N_gamma: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify general 3-term shallow foundation bearing capacity with exact N_gamma & 3-case GWT."""
    errors: List[str] = []
    if B_m <= 0 or L_m <= 0 or D_f_m < 0 or gamma_kn_m3 <= 0 or gamma_sat_kn_m3 <= GAMMA_WATER_KN_M3:
        return {"passed": False, "errors": ["Invalid foundation geometry or soil unit weights."]}
    if not (0.0 <= phi_deg < 60.0):
        return {"passed": False, "errors": [f"Friction angle phi_deg={phi_deg} out of valid range [0, 60)."]}
    method_key = method.strip().lower()
    if method_key not in ("vesic", "meyerhof", "hansen", "ec7"):
        return {"passed": False, "errors": [f"Unsupported bearing capacity method '{method}'."]}

    phi_rad = math.radians(phi_deg)
    tan_phi = math.tan(phi_rad)
    sin_phi = math.sin(phi_rad)

    if phi_deg == 0.0:
        N_q = 1.0
        N_c = math.pi + 2.0  # 5.14159265...
        N_gamma = 0.0
    else:
        N_q = math.exp(math.pi * tan_phi) * (math.tan(math.radians(45.0 + 0.5 * phi_deg)) ** 2)
        N_c = (N_q - 1.0) / tan_phi
        if method_key == "vesic":
            N_gamma = 2.0 * (N_q + 1.0) * tan_phi
        elif method_key == "meyerhof":
            N_gamma = (N_q - 1.0) * math.tan(1.4 * phi_rad)
        elif method_key == "hansen":
            N_gamma = 1.5 * (N_q - 1.0) * tan_phi
        else:  # ec7 (EN 1997-1 Annex D)
            N_gamma = 2.0 * (N_q - 1.0) * tan_phi

    # Shape factors (De Beer / Vesic)
    ratio_BL = B_m / L_m
    if phi_deg == 0.0:
        s_c = 1.0 + 0.2 * ratio_BL
        s_q = 1.0
        s_gamma = 1.0
    else:
        s_c = 1.0 + ratio_BL * (N_q / N_c)
        s_q = 1.0 + ratio_BL * tan_phi
        s_gamma = max(0.6, 1.0 - 0.4 * ratio_BL)

    # Depth factors (Hansen 1970)
    k_depth = (D_f_m / B_m) if (D_f_m / B_m) <= 1.0 else math.atan(D_f_m / B_m)
    if phi_deg == 0.0:
        d_c = 1.0 + 0.4 * k_depth
        d_q = 1.0
        d_gamma = 1.0
    else:
        d_q = 1.0 + 2.0 * tan_phi * ((1.0 - sin_phi) ** 2) * k_depth
        d_c = d_q - (1.0 - d_q) / (N_c * tan_phi)
        d_gamma = 1.0

    # Inclination factors (Meyerhof 1963)
    beta = abs(inclination_deg)
    i_c = (1.0 - beta / 90.0) ** 2 if beta < 90.0 else 0.0
    i_q = i_c
    if phi_deg == 0.0:
        i_gamma = 1.0
    else:
        i_gamma = ((1.0 - beta / phi_deg) ** 2) if beta < phi_deg else 0.0

    # 3-Case Groundwater Table (GWT) correction
    gamma_prime = gamma_sat_kn_m3 - GAMMA_WATER_KN_M3
    if D_w_m <= D_f_m:
        gwt_case = 1
        q_eff = gamma_kn_m3 * D_w_m + gamma_prime * (D_f_m - D_w_m)
        gamma_eff = gamma_prime
    elif D_w_m < D_f_m + B_m:
        gwt_case = 2
        d_w = D_w_m - D_f_m
        q_eff = gamma_kn_m3 * D_f_m
        gamma_eff = gamma_prime + (d_w / B_m) * (gamma_kn_m3 - gamma_prime)
    else:
        gwt_case = 3
        q_eff = gamma_kn_m3 * D_f_m
        gamma_eff = gamma_kn_m3

    term_c = c_kpa * N_c * s_c * d_c * i_c
    term_q = q_eff * N_q * s_q * d_q * i_q
    term_gamma = 0.5 * gamma_eff * B_m * N_gamma * s_gamma * d_gamma * i_gamma
    qu_exact = term_c + term_q + term_gamma
    qa_exact = qu_exact / factor_of_safety

    # Silent trap references
    qu_dry_trap = term_c + (gamma_kn_m3 * D_f_m) * N_q * s_q * d_q * i_q + 0.5 * gamma_kn_m3 * B_m * N_gamma * s_gamma * d_gamma * i_gamma
    qu_sat_nobuoy_trap = term_c + (gamma_sat_kn_m3 * D_f_m) * N_q * s_q * d_q * i_q + 0.5 * gamma_sat_kn_m3 * B_m * N_gamma * s_gamma * d_gamma * i_gamma

    if claimed_N_gamma is not None:
        denom_ng = max(abs(N_gamma), 1e-6)
        if abs(claimed_N_gamma - N_gamma) / denom_ng > rel_tol:
            errors.append(
                f"N_gamma mismatch for method={method_key}: claimed={claimed_N_gamma:.4f} vs exact={N_gamma:.4f} "
                "(check Vesic/Meyerhof/Hansen/EC7 formula divergence)."
            )

    if claimed_qu_kpa is not None:
        rel_err = abs(claimed_qu_kpa - qu_exact) / max(abs(qu_exact), 1e-6)
        if rel_err > rel_tol:
            trap_note = ""
            if gwt_case in (1, 2) and abs(claimed_qu_kpa - qu_dry_trap) / max(abs(qu_dry_trap), 1e-6) <= 0.015:
                trap_note = " [DRY-SOIL GWT TRAP: omitted groundwater buoyancy correction!]"
            elif gwt_case in (1, 2) and abs(claimed_qu_kpa - qu_sat_nobuoy_trap) / max(abs(qu_sat_nobuoy_trap), 1e-6) <= 0.015:
                trap_note = " [SAT-NO-BUOYANCY TRAP: used gamma_sat instead of gamma'=gamma_sat-9.81!]"
            errors.append(
                f"Ultimate bearing capacity q_u mismatch: claimed={claimed_qu_kpa:.2f} kPa vs exact={qu_exact:.2f} kPa "
                f"(rel_err={rel_err*100:.2f}%).{trap_note}"
            )

    if claimed_qa_kpa is not None:
        rel_err_qa = abs(claimed_qa_kpa - qa_exact) / max(abs(qa_exact), 1e-6)
        if rel_err_qa > rel_tol:
            errors.append(
                f"Allowable bearing capacity q_a mismatch: claimed={claimed_qa_kpa:.2f} kPa vs exact={qa_exact:.2f} kPa (FS={factor_of_safety})."
            )

    return {
        "passed": len(errors) == 0,
        "method": method_key,
        "gwt_case": gwt_case,
        "N_c": round(N_c, 4),
        "N_q": round(N_q, 4),
        "N_gamma": round(N_gamma, 4),
        "q_eff_kpa": round(q_eff, 4),
        "gamma_eff_kn_m3": round(gamma_eff, 4),
        "qu_exact_kpa": round(qu_exact, 4),
        "qa_exact_kpa": round(qa_exact, 4),
        "qu_dry_trap_kpa": round(qu_dry_trap, 4),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 2: 1D Primary Consolidation Settlement (Terzaghi NC / OC Case 1 / OC Case 2)
# ---------------------------------------------------------------------------
def verify_consolidation_settlement(
    H0_m: float,
    e0: float,
    C_c: float,
    C_r: float,
    sigma0_eff_kpa: float,
    sigma_p_eff_kpa: float,
    delta_sigma_kpa: float,
    claimed_Sc_mm: Optional[float] = None,
    claimed_regime: Optional[str] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify Terzaghi 1D primary consolidation settlement (log10) and catch ln / pure-Cc traps."""
    errors: List[str] = []
    if H0_m <= 0 or e0 < 0 or C_c <= 0 or C_r <= 0 or sigma0_eff_kpa <= 0 or sigma_p_eff_kpa <= 0 or delta_sigma_kpa <= 0:
        return {"passed": False, "errors": ["Invalid consolidation parameters (must be positive)."]}

    sigma_f = sigma0_eff_kpa + delta_sigma_kpa
    ocr = sigma_p_eff_kpa / sigma0_eff_kpa
    prefactor_mm = (H0_m * 1000.0) / (1.0 + e0)

    if sigma0_eff_kpa >= sigma_p_eff_kpa - 1e-9:
        regime = "NC"
        Sc_exact_mm = prefactor_mm * C_c * math.log10(sigma_f / sigma0_eff_kpa)
    elif sigma_f <= sigma_p_eff_kpa + 1e-9:
        regime = "OC_CASE_1"
        Sc_exact_mm = prefactor_mm * C_r * math.log10(sigma_f / sigma0_eff_kpa)
    else:
        regime = "OC_CASE_2"
        Sc_recomp = prefactor_mm * C_r * math.log10(sigma_p_eff_kpa / sigma0_eff_kpa)
        Sc_virgin = prefactor_mm * C_c * math.log10(sigma_f / sigma_p_eff_kpa)
        Sc_exact_mm = Sc_recomp + Sc_virgin

    Sc_ln_trap_mm = Sc_exact_mm * math.log(10.0)
    Sc_pure_cc_trap_mm = prefactor_mm * C_c * math.log10(sigma_f / sigma0_eff_kpa)
    Sc_both_traps_mm = Sc_pure_cc_trap_mm * math.log(10.0)

    if claimed_regime is not None and claimed_regime.strip().upper() != regime:
        errors.append(f"Consolidation regime mismatch: claimed='{claimed_regime}' vs exact='{regime}' (OCR={ocr:.3f}).")

    if claimed_Sc_mm is not None:
        rel_err = abs(claimed_Sc_mm - Sc_exact_mm) / max(abs(Sc_exact_mm), 1e-6)
        if rel_err > rel_tol:
            trap_note = ""
            if abs(claimed_Sc_mm - Sc_ln_trap_mm) / max(abs(Sc_ln_trap_mm), 1e-6) <= 0.02:
                trap_note = " [LN-VS-LOG10 TRAP: used natural log ln instead of log10 (2.3026x overstatement)!]"
            elif regime != "NC" and abs(claimed_Sc_mm - Sc_pure_cc_trap_mm) / max(abs(Sc_pure_cc_trap_mm), 1e-6) <= 0.02:
                trap_note = " [PURE-Cc OC TRAP: ignored preconsolidation pressure sigma'_p and C_r branch!]"
            elif regime != "NC" and abs(claimed_Sc_mm - Sc_both_traps_mm) / max(abs(Sc_both_traps_mm), 1e-6) <= 0.02:
                trap_note = " [COMBINED LN + PURE-Cc TRAP: both natural log and omitted C_r branch!]"
            errors.append(
                f"Primary consolidation settlement S_c mismatch: claimed={claimed_Sc_mm:.2f} mm vs exact={Sc_exact_mm:.2f} mm "
                f"(rel_err={rel_err*100:.2f}%).{trap_note}"
            )

    return {
        "passed": len(errors) == 0,
        "regime": regime,
        "ocr": round(ocr, 4),
        "Sc_exact_mm": round(Sc_exact_mm, 4),
        "Sc_ln_trap_mm": round(Sc_ln_trap_mm, 4),
        "Sc_pure_cc_trap_mm": round(Sc_pure_cc_trap_mm, 4),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 3: EN ISO 6946:2017 Multilayer Thermal Resistance & U-Value + SI<->IP
# ---------------------------------------------------------------------------
def verify_iso6946_thermal_uvalue(
    layers: Sequence[Tuple[float, float]],
    heat_flow: str = "horizontal",
    R_air_m2k_w: float = 0.0,
    claimed_R_T_si: Optional[float] = None,
    claimed_U_si: Optional[float] = None,
    claimed_U_ip: Optional[float] = None,
    claimed_R_ip: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify EN ISO 6946:2017 multilayer R_T, U_SI, and NIST SP 811 SI<->IP conversions."""
    errors: List[str] = []
    flow_key = heat_flow.strip().lower()
    if flow_key not in ISO6946_TABLE7_SURFACE_R:
        return {"passed": False, "errors": [f"Unsupported heat_flow='{heat_flow}' (use horizontal/upward/downward)."]}
    if not layers:
        return {"passed": False, "errors": ["At least one homogeneous layer (d_m, lambda_w_mk) is required."]}

    R_layers = 0.0
    sum_layer_U = 0.0
    for idx, (d_m, lam) in enumerate(layers):
        if d_m <= 0 or lam <= 0:
            return {"passed": False, "errors": [f"Layer {idx} has non-positive thickness or conductivity."]}
        r_i = d_m / lam
        R_layers += r_i
        sum_layer_U += 1.0 / r_i

    R_si, R_se = ISO6946_TABLE7_SURFACE_R[flow_key]
    R_T_si = R_si + R_layers + R_air_m2k_w + R_se
    U_si = 1.0 / R_T_si
    U_ip = U_si / NIST_U_IP_TO_SI
    R_ip = R_T_si * NIST_U_IP_TO_SI

    U_omit_surf_trap = 1.0 / (R_layers + R_air_m2k_w)
    U_ip_inverted_trap = U_si * NIST_U_IP_TO_SI

    if claimed_R_T_si is not None:
        if abs(claimed_R_T_si - R_T_si) / R_T_si > rel_tol:
            trap_note = ""
            if abs(claimed_R_T_si - (R_layers + R_air_m2k_w)) / max(R_layers + R_air_m2k_w, 1e-6) <= 0.015:
                trap_note = f" [OMITTED-SURFACE-R TRAP: excluded Table 7 R_si={R_si} and R_se={R_se}!]"
            errors.append(f"R_T (SI) mismatch: claimed={claimed_R_T_si:.4f} vs exact={R_T_si:.4f} m^2*K/W.{trap_note}")

    if claimed_U_si is not None:
        if abs(claimed_U_si - U_si) / U_si > rel_tol:
            trap_note = ""
            if abs(claimed_U_si - U_omit_surf_trap) / U_omit_surf_trap <= 0.015:
                trap_note = f" [OMITTED-SURFACE-R TRAP: excluded Table 7 R_si={R_si} and R_se={R_se}!]"
            elif abs(claimed_U_si - sum_layer_U) / sum_layer_U <= 0.02:
                trap_note = " [SUM-U-IN-SERIES TRAP: summed layer U-values instead of R-values!]"
            errors.append(f"U_SI mismatch: claimed={claimed_U_si:.5f} vs exact={U_si:.5f} W/(m^2*K).{trap_note}")

    if claimed_U_ip is not None:
        if abs(claimed_U_ip - U_ip) / U_ip > rel_tol:
            trap_note = ""
            if abs(claimed_U_ip - U_ip_inverted_trap) / U_ip_inverted_trap <= 0.015:
                trap_note = " [SI-IP-INVERSION TRAP: multiplied U_SI by 5.678263 instead of dividing (32.24x error)!]"
            errors.append(f"U_IP mismatch: claimed={claimed_U_ip:.6f} vs exact={U_ip:.6f} Btu/(h*ft^2*F).{trap_note}")

    if claimed_R_ip is not None:
        if abs(claimed_R_ip - R_ip) / R_ip > rel_tol:
            errors.append(f"R_IP mismatch: claimed={claimed_R_ip:.4f} vs exact={R_ip:.4f} h*ft^2*F/Btu.")

    return {
        "passed": len(errors) == 0,
        "heat_flow": flow_key,
        "R_si": R_si,
        "R_se": R_se,
        "R_layers_si": round(R_layers, 6),
        "R_T_si": round(R_T_si, 6),
        "U_si": round(U_si, 6),
        "U_ip": round(U_ip, 6),
        "R_ip": round(R_ip, 6),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 4: EN ISO 13788:2012 Interior Surface Temp, f_Rsi, Dew Point & 80% Mold Risk
# ---------------------------------------------------------------------------
def _iso13788_p_sat_pa(T_c: float) -> float:
    if T_c >= 0.0:
        return 610.5 * math.exp(17.269 * T_c / (237.3 + T_c))
    return 610.5 * math.exp(21.875 * T_c / (265.5 + T_c))


def _iso13788_inv_p_sat_c(p_pa: float) -> float:
    L = math.log(p_pa / 610.5)
    if p_pa >= 610.5:
        return 237.3 * L / (17.269 - L)
    return 265.5 * L / (21.875 - L)


def verify_iso13788_condensation_mold(
    T_i_c: float,
    RH_i_pct: float,
    T_e_c: float,
    R_layers_si: float,
    R_se_si: float = 0.04,
    is_opaque_surface: bool = True,
    mold_rh_limit: float = 0.80,
    claimed_T_si_c: Optional[float] = None,
    claimed_f_Rsi: Optional[float] = None,
    claimed_T_dp_c: Optional[float] = None,
    claimed_condensation_risk: Optional[bool] = None,
    claimed_mold_pass: Optional[bool] = None,
    abs_tol_c: float = 0.15,
    abs_tol_f: float = 0.01,
) -> Dict[str, Any]:
    """Verify EN ISO 13788:2012 surface condensation & 80% RH mold risk with strict R_si=0.25."""
    errors: List[str] = []
    if not (0.0 < RH_i_pct <= 100.0) or R_layers_si <= 0 or abs(T_i_c - T_e_c) < 1e-6:
        return {"passed": False, "errors": ["Invalid hygrothermal inputs."]}

    R_si_req = 0.25 if is_opaque_surface else 0.13
    R_T = R_si_req + R_layers_si + R_se_si
    T_si = T_i_c - (R_si_req / R_T) * (T_i_c - T_e_c)
    f_Rsi = 1.0 - (R_si_req / R_T)

    # Trap reference using EN ISO 6946 R_si = 0.13 on an opaque surface
    R_T_trap = 0.13 + R_layers_si + R_se_si
    T_si_trap = T_i_c - (0.13 / R_T_trap) * (T_i_c - T_e_c)
    f_Rsi_trap = 1.0 - (0.13 / R_T_trap)

    p_sat_i = _iso13788_p_sat_pa(T_i_c)
    p_i = (RH_i_pct / 100.0) * p_sat_i
    T_dp = _iso13788_inv_p_sat_c(p_i)
    p_sat_mold = p_i / mold_rh_limit
    T_si_min = _iso13788_inv_p_sat_c(p_sat_mold)
    f_Rsi_min = (T_si_min - T_e_c) / (T_i_c - T_e_c)

    condensation_risk = T_si < T_dp
    mold_pass = f_Rsi >= f_Rsi_min

    if claimed_T_si_c is not None and abs(claimed_T_si_c - T_si) > abs_tol_c:
        trap_note = ""
        if is_opaque_surface and abs(claimed_T_si_c - T_si_trap) <= 0.20:
            trap_note = " [R_si=0.13 TRAP: EN ISO 13788 §4.4.1 requires R_si=0.25 m^2*K/W for opaque mold/condensation checks!]"
        errors.append(f"T_si mismatch: claimed={claimed_T_si_c:.2f} C vs exact={T_si:.2f} C.{trap_note}")

    if claimed_f_Rsi is not None and abs(claimed_f_Rsi - f_Rsi) > abs_tol_f:
        trap_note = ""
        if is_opaque_surface and abs(claimed_f_Rsi - f_Rsi_trap) <= 0.015:
            trap_note = " [R_si=0.13 TRAP: used R_si=0.13 instead of 0.25 m^2*K/W!]"
        errors.append(f"f_Rsi mismatch: claimed={claimed_f_Rsi:.4f} vs exact={f_Rsi:.4f}.{trap_note}")

    if claimed_T_dp_c is not None and abs(claimed_T_dp_c - T_dp) > abs_tol_c:
        errors.append(f"Dew point T_dp mismatch: claimed={claimed_T_dp_c:.2f} C vs exact={T_dp:.2f} C.")

    if claimed_condensation_risk is not None and bool(claimed_condensation_risk) != condensation_risk:
        errors.append(
            f"Condensation verdict mismatch: claimed={claimed_condensation_risk} vs exact={condensation_risk} "
            f"(T_si={T_si:.2f} C vs T_dp={T_dp:.2f} C)."
        )

    if claimed_mold_pass is not None and bool(claimed_mold_pass) != mold_pass:
        errors.append(
            f"80% RH mold verdict mismatch: claimed={claimed_mold_pass} vs exact={mold_pass} "
            f"(f_Rsi={f_Rsi:.4f} vs f_Rsi_min={f_Rsi_min:.4f})."
        )

    return {
        "passed": len(errors) == 0,
        "R_si_used": R_si_req,
        "R_T_si": round(R_T, 4),
        "T_si_c": round(T_si, 4),
        "f_Rsi": round(f_Rsi, 4),
        "p_i_pa": round(p_i, 2),
        "T_dp_c": round(T_dp, 4),
        "T_si_min_c": round(T_si_min, 4),
        "f_Rsi_min": round(f_Rsi_min, 4),
        "condensation_risk": condensation_risk,
        "mold_pass": mold_pass,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 5: CAPS Verifier Cost Budget, Telescoping & Parity (arXiv:2605.15513v2)
# ---------------------------------------------------------------------------
def verify_caps_cost_budget(
    N_prime: int,
    f_finalist: int,
    T1_cost: float,
    T2_cost: float,
    rescue_flag: int = 0,
    claimed_total_cost: Optional[float] = None,
    rel_tol: float = 1e-4,
) -> Dict[str, Any]:
    """Verify CAPS closed-form verifier cost Eq. (6), telescoping Eq. (10), parity Eq. (13), and rho<1."""
    errors: List[str] = []
    if N_prime < 2 or f_finalist < 1 or T1_cost <= 0 or T2_cost <= 0 or rescue_flag not in (0, 1):
        return {"passed": False, "errors": ["Invalid CAPS budget parameters."]}

    rho = T1_cost / T2_cost
    if rho >= 1.0:
        errors.append(f"CAPS savings condition violated: rho=T1/T2={rho:.4f} >= 1.0 (partial evidence must cost less than full).")

    m0 = math.ceil(N_prime / 2)
    r_B = 0 if m0 <= f_finalist else math.ceil(math.log2(m0 / f_finalist))
    m = m0
    stage_b_comparisons = 0
    for _ in range(r_B):
        stage_b_comparisons += m // 2
        m = math.ceil(m / 2)
    F = m

    # Eq. (10) telescoping check
    if stage_b_comparisons != (m0 - F):
        errors.append(f"CAPS Eq. (10) telescoping mismatch: sum={stage_b_comparisons} vs m0-F={m0 - F}.")

    # Eq. (6) + Appendix C.3 rescue cost
    comb_F_2 = F * (F - 1) // 2
    cost_eq6 = (N_prime // 2) * T1_cost + (m0 - F + comb_F_2 + rescue_flag * F) * T2_cost

    # Eq. (13) odd/even parity cross-check
    eps_parity = N_prime % 2
    cost_eq13 = (
        0.5 * N_prime * (T1_cost + T2_cost)
        + (comb_F_2 - F + rescue_flag * F) * T2_cost
        + 0.5 * eps_parity * (T2_cost - T1_cost)
    )
    if abs(cost_eq6 - cost_eq13) > 1e-6 * max(1.0, abs(cost_eq6)):
        errors.append(f"CAPS Eq. (6) vs Eq. (13) parity discrepancy: {cost_eq6:.4f} vs {cost_eq13:.4f}.")

    if claimed_total_cost is not None:
        rel_err = abs(claimed_total_cost - cost_eq6) / max(abs(cost_eq6), 1e-9)
        if rel_err > rel_tol:
            cost_no_rescue = (N_prime // 2) * T1_cost + (m0 - F + comb_F_2) * T2_cost
            trap_note = ""
            if rescue_flag == 1 and abs(claimed_total_cost - cost_no_rescue) / max(abs(cost_no_rescue), 1e-9) <= 1e-3:
                trap_note = f" [OMITTED-RESCUE-COST TRAP: omitted R*F*T2={F*T2_cost:.2f} for CAPS-R!]"
            errors.append(
                f"CAPS total verifier cost mismatch: claimed={claimed_total_cost:.2f} vs exact={cost_eq6:.2f}.{trap_note}"
            )

    return {
        "passed": len(errors) == 0,
        "N_prime": N_prime,
        "m0": m0,
        "r_B": r_B,
        "F": F,
        "rho": round(rho, 6),
        "exact_cost": round(cost_eq6, 4),
        "cost_in_T2": round(cost_eq6 / T2_cost, 6),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 6: CAPS Stage-C Confidence-Weighted Scoring & CAPS-R Rescue Gate (arXiv:2605.15513v2)
# ---------------------------------------------------------------------------
def verify_caps_stage_c_and_rescue(
    comparisons: Sequence[Tuple[str, str, float, float]],
    S_c_plus: float,
    nu_c_plus: int,
    S_c_min: float,
    tau_w: float = 0.05,
    delta: float = 0.15,
    claimed_winner: Optional[str] = None,
    claimed_rescue_triggered: Optional[bool] = None,
) -> Dict[str, Any]:
    """Verify CAPS Eq. (2)-(4) Stage-C confidence-weighted score and Eq. (5) CAPS-R rescue trigger."""
    errors: List[str] = []
    if not comparisons:
        return {"passed": False, "errors": ["At least one pairwise comparison is required."]}

    num: Dict[str, float] = {}
    den: Dict[str, float] = {}
    for idx, (ci, cj, v_ij, w_ij) in enumerate(comparisons):
        if v_ij not in (0.0, 0.5, 1.0):
            errors.append(f"Comparison {idx} ({ci},{cj}) invalid outcome v_ij={v_ij} (must be in {{0, 0.5, 1}}).")
            continue
        if not (tau_w - 1e-12 <= w_ij <= 1.0 + 1e-12):
            errors.append(f"Comparison {idx} ({ci},{cj}) weight out of bounds: w_ij={w_ij} not in [{tau_w}, 1.0].")
        d_i = w_ij * v_ij
        d_j = w_ij * (1.0 - v_ij)
        if abs((d_i + d_j) - w_ij) > 1e-12:
            errors.append(f"Comparison {idx} ({ci},{cj}) conservation violated.")
        num[ci] = num.get(ci, 0.0) + d_i
        den[ci] = den.get(ci, 0.0) + w_ij
        num[cj] = num.get(cj, 0.0) + d_j
        den[cj] = den.get(cj, 0.0) + w_ij

    scores = {c: (num[c] / den[c]) for c in sorted(den) if den[c] > 0.0}
    if not scores:
        return {"passed": False, "errors": errors or ["No valid scored candidates."]}

    expected_winner = max(sorted(scores.keys()), key=lambda c: scores[c])
    if claimed_winner is not None and claimed_winner != expected_winner:
        errors.append(f"Stage-C winner mismatch: claimed='{claimed_winner}' vs exact='{expected_winner}' (scores={scores}).")

    gap = abs(S_c_plus - S_c_min)
    expected_rescue = (gap <= delta + 1e-12) or (nu_c_plus == 1 and gap <= 2.0 * delta + 1e-12)
    if claimed_rescue_triggered is not None and bool(claimed_rescue_triggered) != expected_rescue:
        trap_note = ""
        if nu_c_plus != 1 and claimed_rescue_triggered and (delta < gap <= 2.0 * delta + 1e-12):
            trap_note = f" [NON-SINGLETON-2DELTA TRAP: nu(c+)={nu_c_plus} != 1 cannot use 2*delta={2*delta:.2f} rescue threshold!]"
        errors.append(
            f"CAPS-R rescue gate mismatch: claimed={claimed_rescue_triggered} vs exact={expected_rescue} "
            f"(gap={gap:.4f}, nu={nu_c_plus}, delta={delta}).{trap_note}"
        )

    return {
        "passed": len(errors) == 0,
        "scores": {k: round(v, 6) for k, v in scores.items()},
        "expected_winner": expected_winner,
        "rescue_gap": round(gap, 6),
        "expected_rescue": expected_rescue,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Repair Hint Builder for serve.py
# ---------------------------------------------------------------------------
def build_wave116_geotech_iso6946_caps_hint(findings: Any) -> str:
    txt = str(findings).lower()
    hints: List[str] = []
    if any(k in txt for k in ("bearing", "vesic", "meyerhof", "hansen", "gwt", "buoyancy", "n_gamma")):
        hints.append(
            "GEOTECH-BEARING: Verify N_gamma formula (Vesic 2(Nq+1)tan(phi) vs Meyerhof (Nq-1)tan(1.4*phi) vs EC7 2(Nq-1)tan(phi)) "
            "and apply 3-case GWT effective unit weight gamma'=gamma_sat-9.81 kN/m^3."
        )
    if any(k in txt for k in ("consolid", "settlement", "ocr", "sigma_p", "log10", "preconsolid")):
        hints.append(
            "GEOTECH-CONSOL: Strictly use base-10 log10 (NOT ln -> 2.3026x trap!) and split OC Case 2 across sigma'_p with C_r then C_c."
        )
    if any(k in txt for k in ("6946", "u-value", "u_value", "thermal", "r_si", "r_se", "5.678")):
        hints.append(
            "ISO-6946: Include Table 7 R_si/R_se (0.13/0.04 walls, 0.10/0.04 roofs, 0.17/0.04 floors), sum R in series, and use U_IP = U_SI / 5.678263."
        )
    if any(k in txt for k in ("13788", "glaser", "f_rsi", "mold", "dew", "condens")):
        hints.append(
            "ISO-13788: Use R_si=0.25 m^2*K/W (NOT 0.13!) for opaque surface condensation/mold f_Rsi checks and split Magnus p_sat at 0 C."
        )
    if any(k in txt for k in ("caps", "pairwise", "rescue", "2605.15513")):
        hints.append(
            "CAPS-2605.15513: Verify Eq. (6)/(13) cost with R*F*T2 rescue term and rho=T1/T2<1; restrict 2*delta rescue threshold strictly to nu(c+)=1."
        )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# 12/12 Self-Test Suite (6 Nominal PASS + 6 Realistic Sabotage FAIL)
# ---------------------------------------------------------------------------
def run_wave116_selftest() -> Dict[str, Any]:
    checks: Dict[str, bool] = {}

    # 1. Shallow foundation bearing capacity (Vesic, GWT Case 2: Dw = Df + 0.5B) PASS
    r1 = verify_shallow_foundation_bearing_capacity(
        B_m=2.0, L_m=2.0, D_f_m=1.5, c_kpa=10.0, phi_deg=32.0,
        gamma_kn_m3=18.0, gamma_sat_kn_m3=20.5, D_w_m=2.5, method="vesic",
        claimed_N_gamma=30.2147, claimed_qu_kpa=2201.12, claimed_qa_kpa=733.71,
    )
    checks["T01_geotech_bearing_vesic_gwt_pass"] = r1["passed"]

    # 2. Shallow foundation sabotage: dry-soil GWT trap + Meyerhof N_gamma swapped into Vesic FAIL
    r2 = verify_shallow_foundation_bearing_capacity(
        B_m=2.0, L_m=2.0, D_f_m=1.5, c_kpa=10.0, phi_deg=32.0,
        gamma_kn_m3=18.0, gamma_sat_kn_m3=20.5, D_w_m=2.5, method="vesic",
        claimed_N_gamma=22.0225, claimed_qu_kpa=2267.38,
    )
    checks["T02_geotech_bearing_gwt_trap_caught"] = (not r2["passed"]) and any("DRY-SOIL GWT TRAP" in e for e in r2["errors"])

    # 3. 1D Consolidation OC Case 2 PASS (137.36 mm)
    r3 = verify_consolidation_settlement(
        H0_m=4.0, e0=0.85, C_c=0.36, C_r=0.06,
        sigma0_eff_kpa=80.0, sigma_p_eff_kpa=130.0, delta_sigma_kpa=100.0,
        claimed_Sc_mm=137.36, claimed_regime="OC_CASE_2",
    )
    checks["T03_geotech_consol_oc2_pass"] = r3["passed"]

    # 4. 1D Consolidation sabotage: ln instead of log10 trap (316.29 mm = 2.3026x) FAIL
    r4 = verify_consolidation_settlement(
        H0_m=4.0, e0=0.85, C_c=0.36, C_r=0.06,
        sigma0_eff_kpa=80.0, sigma_p_eff_kpa=130.0, delta_sigma_kpa=100.0,
        claimed_Sc_mm=316.29,
    )
    checks["T04_geotech_consol_ln_trap_caught"] = (not r4["passed"]) and any("LN-VS-LOG10 TRAP" in e for e in r4["errors"])

    # 5. EN ISO 6946 3-layer wall U-value + SI/IP conversion PASS
    r5 = verify_iso6946_thermal_uvalue(
        layers=[(0.015, 0.50), (0.100, 0.035), (0.200, 0.80)],
        heat_flow="horizontal",
        claimed_R_T_si=3.3071, claimed_U_si=0.30238, claimed_U_ip=0.053251, claimed_R_ip=18.7788,
    )
    checks["T05_iso6946_uvalue_pass"] = r5["passed"]

    # 6. EN ISO 6946 sabotage: omitted R_si/R_se + inverted SI->IP conversion FAIL
    r6 = verify_iso6946_thermal_uvalue(
        layers=[(0.015, 0.50), (0.100, 0.035), (0.200, 0.80)],
        heat_flow="horizontal",
        claimed_U_si=0.31876, claimed_U_ip=1.71697,
    )
    checks["T06_iso6946_traps_caught"] = (
        (not r6["passed"])
        and any("OMITTED-SURFACE-R TRAP" in e for e in r6["errors"])
        and any("SI-IP-INVERSION TRAP" in e for e in r6["errors"])
    )

    # 7. EN ISO 13788 bare brick condensation & 80% RH mold check (R_si=0.25) PASS
    r7 = verify_iso13788_condensation_mold(
        T_i_c=20.0, RH_i_pct=60.0, T_e_c=-5.0, R_layers_si=0.330,
        claimed_T_si_c=9.92, claimed_f_Rsi=0.5968, claimed_T_dp_c=12.00,
        claimed_condensation_risk=True, claimed_mold_pass=False,
    )
    checks["T07_iso13788_mold_pass"] = r7["passed"]

    # 8. EN ISO 13788 sabotage: using R_si=0.13 flips condensation check to false PASS FAIL
    r8 = verify_iso13788_condensation_mold(
        T_i_c=20.0, RH_i_pct=60.0, T_e_c=-5.0, R_layers_si=0.330,
        claimed_T_si_c=13.50, claimed_f_Rsi=0.7400, claimed_condensation_risk=False,
    )
    checks["T08_iso13788_rsi013_trap_caught"] = (not r8["passed"]) and any("R_si=0.13 TRAP" in e for e in r8["errors"])

    # 9. CAPS cost budget with rescue (N'=16, f=4, T1=120, T2=1000, R=1 -> 14960) PASS
    r9 = verify_caps_cost_budget(
        N_prime=16, f_finalist=4, T1_cost=120.0, T2_cost=1000.0, rescue_flag=1,
        claimed_total_cost=14960.0,
    )
    checks["T09_caps_cost_budget_pass"] = r9["passed"]

    # 10. CAPS cost sabotage: omitted F*T2 rescue cost (10960 instead of 14960) FAIL
    r10 = verify_caps_cost_budget(
        N_prime=16, f_finalist=4, T1_cost=120.0, T2_cost=1000.0, rescue_flag=1,
        claimed_total_cost=10960.0,
    )
    checks["T10_caps_rescue_cost_trap_caught"] = (not r10["passed"]) and any("OMITTED-RESCUE-COST TRAP" in e for e in r10["errors"])

    # 11. CAPS Stage-C weighted scoring & singleton rescue gate PASS
    r11 = verify_caps_stage_c_and_rescue(
        comparisons=[("A", "B", 1.0, 2.0 / 9.0), ("A", "C", 0.0, 2.0 / 3.0), ("B", "C", 1.0, 2.0 / 3.0)],
        S_c_plus=2.0 / 9.0, nu_c_plus=1, S_c_min=4.0 / 9.0,
        claimed_winner="B", claimed_rescue_triggered=True,
    )
    checks["T11_caps_stagec_rescue_pass"] = r11["passed"]

    # 12. CAPS sabotage: non-singleton (nu=2) given 2*delta rescue + weight < tau_w FAIL
    r12 = verify_caps_stage_c_and_rescue(
        comparisons=[("A", "B", 1.0, 0.01), ("A", "C", 0.0, 2.0 / 3.0), ("B", "C", 1.0, 2.0 / 3.0)],
        S_c_plus=2.0 / 9.0, nu_c_plus=2, S_c_min=4.0 / 9.0,
        claimed_winner="A", claimed_rescue_triggered=True,
    )
    checks["T12_caps_nonsingleton_weight_trap_caught"] = (
        (not r12["passed"])
        and any("NON-SINGLETON-2DELTA TRAP" in e for e in r12["errors"])
        and any("weight out of bounds" in e for e in r12["errors"])
    )

    passed_count = sum(1 for v in checks.values() if v)
    return {
        "wave": 116,
        "version": "v10.103",
        "passed": passed_count == len(checks),
        "passed_count": passed_count,
        "total": len(checks),
        "checks": checks,
    }


if __name__ == "__main__":
    import json
    res = run_wave116_selftest()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["passed"] else 1)
