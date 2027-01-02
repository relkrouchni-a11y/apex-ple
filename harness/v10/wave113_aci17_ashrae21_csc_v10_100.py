"""
APEX-HERMES v10.100 — Wave 113 Deterministic Verification Guards
Pure-Python stdlib (`math` only) guards targeting 3 non-Kaggle high-leverage domains:
  1. ACI 318-19 Chapter 17 Anchoring to Concrete:
     - Concrete breakout strength in tension N_cb / N_cbg (Eq. 17.6.2.1a/b, k_c=24 vs 17,
       deep-embedment 16*lambda_a*sqrt(f'c)*h_ef^(5/3), psi_ec/ed/c/cp, Table 17.5.3(b) phi).
     - Concrete pryout shear V_cp = k_cp * N_cp (k_cp=1.0 for h_ef<2.5 in, 2.0 for >=2.5 in,
       fixed phi=0.70) & §17.8 tension-shear interaction (20% threshold, trilinear <= 1.2,
       5/3-power <= 1.0; catches naive linear <= 1.0 false-rejection trap).
  2. ASHRAE Fundamentals Chapter 21 Duct Design:
     - Rectangular duct Huebscher equivalent diameter d_e = 1.30*(a*b)^0.625/(a+b)^0.25 vs
       hydraulic diameter d_h = 2*a*b/(a+b) equal-Q trap (+55% to +794% friction blow-up),
       Colebrook-White + Altshul-Tsal friction factor, Sutherland viscosity, Darcy-Weisbach.
     - ASHRAE Ch. 1 barometric altitude/temperature air density correction, velocity pressure P_v
       (catches +21.2% Denver / +33.6% heated-air (V/4005)^2 standard-air trap), dynamic fitting
       loss C_0*P_v, and Borda-Carnot sudden expansion static regain.
  3. Certified Self-Consistency (Cordero-Encinar & Duncan, Imperial College London, arXiv:2510.17472v2):
     - Theorem 2.2 Hoeffding majority-vote error bound (k-1)*exp(-n*delta^2/2), minimum budget
       n_min = ceil((2/delta^2)*ln((k-1)/eps)), and MMC expected stopping time N_MMC.
     - Empirical margin SNR_hat = (N_lead - N_runner)^2 / (n*(N_lead+N_runner) - (N_lead-N_runner)^2)
       and negative Shannon entropy H_n (catches dropped residual mass in denominator & unanimous div/0).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence


# ---------------------------------------------------------------------------
# 1. ACI 318-19 Chapter 17: Concrete Breakout in Tension (§17.6.2)
# ---------------------------------------------------------------------------

_ACI17_PHI_TENSION_CAST_IN = {True: 0.75, False: 0.70}
_ACI17_PHI_TENSION_POST = {
    (1, True): 0.75,
    (1, False): 0.65,
    (2, True): 0.65,
    (2, False): 0.55,
    (3, True): 0.55,
    (3, False): 0.45,
}


def verify_aci17_concrete_breakout(
    h_ef_in: float,
    fc_psi: float,
    anchor_type: str = "cast_in",
    cracked: bool = True,
    lambda_a: float = 1.0,
    A_Nc_in2: Optional[float] = None,
    c_a_min_in: float = 999.0,
    c_ac_in: Optional[float] = None,
    e_N_x_in: float = 0.0,
    e_N_y_in: float = 0.0,
    n_anchors: int = 1,
    supp_reinf: bool = False,
    anchor_category: int = 1,
    use_deep_embedment_alt: bool = False,
    fc_verified_by_test: bool = False,
    claimed_N_cb_lb: Optional[float] = None,
    claimed_phi_N_cb_lb: Optional[float] = None,
    claimed_phi: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify ACI 318-19 §17.6.2 concrete breakout strength in tension (US customary psi/in)."""
    errors: List[str] = []
    warnings: List[str] = []

    if h_ef_in <= 0 or fc_psi <= 0 or n_anchors < 1:
        return {"passed": False, "errors": ["Invalid non-positive h_ef_in, fc_psi, or n_anchors"], "warnings": []}

    atype = anchor_type.lower().strip()
    if atype not in ("cast_in", "post_installed"):
        return {"passed": False, "errors": [f"Unknown anchor_type: {anchor_type}"], "warnings": []}

    # §17.3.1 upper limit on f'c
    fc_cap = 10000.0 if atype == "cast_in" else 8000.0
    fc_eff = fc_psi
    if not fc_verified_by_test and fc_psi > fc_cap:
        fc_eff = fc_cap
        warnings.append(f"ACI 318-19 §17.3.1 caps f'c at {fc_cap:.0f} psi for {atype} anchors (given {fc_psi:.0f} psi).")

    # Basic single-anchor breakout N_b (Eq. 17.6.2.2.1 / 17.6.2.2.3)
    k_c = 24.0 if atype == "cast_in" else 17.0
    if atype == "cast_in" and use_deep_embedment_alt and 11.0 <= h_ef_in <= 25.0:
        N_b = 16.0 * lambda_a * math.sqrt(fc_eff) * (h_ef_in ** (5.0 / 3.0))
        N_b_mode = "deep_embedment_5_3"
    else:
        N_b = k_c * lambda_a * math.sqrt(fc_eff) * (h_ef_in ** 1.5)
        N_b_mode = "standard_1_5"

    A_Nc0 = 9.0 * (h_ef_in ** 2)
    A_Nc = A_Nc0 if A_Nc_in2 is None else min(A_Nc_in2, n_anchors * A_Nc0)

    # Eccentricity factor psi_ec,N (Eq. 17.6.2.3.1, groups only)
    if n_anchors > 1:
        psi_ec_x = min(1.0, 1.0 / (1.0 + (2.0 * abs(e_N_x_in)) / (3.0 * h_ef_in)))
        psi_ec_y = min(1.0, 1.0 / (1.0 + (2.0 * abs(e_N_y_in)) / (3.0 * h_ef_in)))
        psi_ec = psi_ec_x * psi_ec_y
    else:
        psi_ec = 1.0

    # Edge effect factor psi_ed,N (Eq. 17.6.2.4.1)
    edge_crit = 1.5 * h_ef_in
    if c_a_min_in >= edge_crit:
        psi_ed = 1.0
    else:
        psi_ed = 0.7 + 0.3 * (c_a_min_in / edge_crit)

    # Cracking factor psi_c,N
    if cracked:
        psi_c = 1.0
    else:
        psi_c = 1.25 if atype == "cast_in" else 1.40

    # Splitting factor psi_cp,N (post-installed in uncracked concrete without supp. splitting reinf.)
    if atype == "post_installed" and (not cracked) and (not supp_reinf) and (c_ac_in is not None) and (c_ac_in > 0):
        if c_a_min_in >= c_ac_in:
            psi_cp = 1.0
        else:
            psi_cp = min(1.0, max(c_a_min_in / c_ac_in, edge_crit / c_ac_in))
    else:
        psi_cp = 1.0

    N_cb = (A_Nc / A_Nc0) * psi_ec * psi_ed * psi_c * psi_cp * N_b

    # Strength reduction factor phi (Table 17.5.3(b))
    if atype == "cast_in":
        phi_exact = _ACI17_PHI_TENSION_CAST_IN[bool(supp_reinf)]
    else:
        phi_exact = _ACI17_PHI_TENSION_POST.get((int(anchor_category), bool(supp_reinf)), 0.65)
    phi_N_cb = phi_exact * N_cb

    # Trap diagnostics: swapped k_c (24 vs 17), omitted psi_cp
    k_c_swapped = 17.0 if atype == "cast_in" else 24.0
    N_cb_kc_swap = N_cb * (k_c_swapped / k_c)
    N_cb_no_psicp = N_cb / psi_cp if psi_cp > 0 else N_cb

    if claimed_phi is not None and abs(claimed_phi - phi_exact) > 1e-3:
        errors.append(
            f"ACI 318-19 Table 17.5.3(b) tension phi mismatch: claimed {claimed_phi:.2f} vs exact {phi_exact:.2f} "
            f"(type={atype}, cat={anchor_category}, supp_reinf={supp_reinf})."
        )

    if claimed_N_cb_lb is not None:
        rel_err = abs(claimed_N_cb_lb - N_cb) / max(N_cb, 1e-9)
        if rel_err > rel_tol:
            trap_note = ""
            if abs(claimed_N_cb_lb - N_cb_kc_swap) / max(N_cb_kc_swap, 1e-9) <= 0.02:
                trap_note = f" [TRAP: swapped k_c={k_c_swapped:.0f} instead of {k_c:.0f}]"
            elif psi_cp < 0.999 and abs(claimed_N_cb_lb - N_cb_no_psicp) / max(N_cb_no_psicp, 1e-9) <= 0.02:
                trap_note = f" [TRAP: omitted splitting factor psi_cp,N={psi_cp:.4f}]"
            errors.append(
                f"ACI 318-19 N_cb mismatch: claimed {claimed_N_cb_lb:.2f} lb vs exact {N_cb:.2f} lb "
                f"(rel_err={rel_err*100:.2f}%).{trap_note}"
            )

    if claimed_phi_N_cb_lb is not None:
        rel_err_phi = abs(claimed_phi_N_cb_lb - phi_N_cb) / max(phi_N_cb, 1e-9)
        if rel_err_phi > rel_tol:
            errors.append(
                f"ACI 318-19 phi*N_cb mismatch: claimed {claimed_phi_N_cb_lb:.2f} lb vs exact {phi_N_cb:.2f} lb "
                f"(phi={phi_exact:.2f}, rel_err={rel_err_phi*100:.2f}%)."
            )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "k_c": k_c,
        "N_b_mode": N_b_mode,
        "N_b_lb": round(N_b, 4),
        "A_Nc0_in2": round(A_Nc0, 4),
        "A_Nc_in2": round(A_Nc, 4),
        "psi_ec_N": round(psi_ec, 6),
        "psi_ed_N": round(psi_ed, 6),
        "psi_c_N": round(psi_c, 4),
        "psi_cp_N": round(psi_cp, 6),
        "N_cb_lb": round(N_cb, 4),
        "phi_N": phi_exact,
        "phi_N_cb_lb": round(phi_N_cb, 4),
    }


# ---------------------------------------------------------------------------
# 2. ACI 318-19 §17.7.3 Concrete Pryout & §17.8 Tension-Shear Interaction
# ---------------------------------------------------------------------------


def verify_aci17_pryout_interaction(
    h_ef_in: float,
    N_cp_lb: float,
    N_ua_lb: float,
    phi_N_n_lb: float,
    V_ua_lb: float,
    phi_V_n_override_lb: Optional[float] = None,
    claimed_V_cp_lb: Optional[float] = None,
    claimed_phi_V_cp_lb: Optional[float] = None,
    claimed_interaction_pass: Optional[bool] = None,
    claimed_power53_ratio: Optional[float] = None,
    claimed_trilinear_sum: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify ACI 318-19 §17.7.3 concrete pryout shear and §17.8 tension-shear interaction."""
    errors: List[str] = []
    warnings: List[str] = []

    if h_ef_in <= 0 or N_cp_lb <= 0 or phi_N_n_lb <= 0 or N_ua_lb < 0 or V_ua_lb < 0:
        return {"passed": False, "errors": ["Invalid non-positive anchor capacity/geometry or negative loads"], "warnings": []}

    k_cp = 1.0 if h_ef_in < 2.5 else 2.0
    phi_pryout = 0.70
    V_cp = k_cp * N_cp_lb
    phi_V_cp = phi_pryout * V_cp

    phi_V_n = phi_V_cp if phi_V_n_override_lb is None else phi_V_n_override_lb
    if phi_V_n <= 0:
        return {"passed": False, "errors": ["Invalid non-positive phi_V_n"], "warnings": []}

    r_N = N_ua_lb / phi_N_n_lb
    r_V = V_ua_lb / phi_V_n
    trilinear_sum = r_N + r_V
    power53_ratio = (r_N ** (5.0 / 3.0)) + (r_V ** (5.0 / 3.0))

    # §17.8 exact pass/fail logic
    if r_N > 1.0 or r_V > 1.0:
        interaction_pass = False
        regime = "EXCEEDS_UNIAXIAL_CAPACITY"
    elif r_N <= 0.2 or r_V <= 0.2:
        interaction_pass = True
        regime = "THRESHOLD_20PCT_EXEMPT"
    else:
        trilinear_ok = trilinear_sum <= 1.2 + 1e-9
        power53_ok = power53_ratio <= 1.0 + 1e-9
        interaction_pass = trilinear_ok or power53_ok
        regime = "COMBINED_INTERACTION"

    if claimed_V_cp_lb is not None:
        rel_err = abs(claimed_V_cp_lb - V_cp) / max(V_cp, 1e-9)
        if rel_err > rel_tol:
            trap_note = ""
            if h_ef_in < 2.5 and abs(claimed_V_cp_lb - 2.0 * N_cp_lb) / max(2.0 * N_cp_lb, 1e-9) <= 0.02:
                trap_note = " [TRAP: used k_cp=2.0 instead of 1.0 for shallow anchor h_ef < 2.5 in]"
            errors.append(
                f"ACI 318-19 §17.7.3 V_cp mismatch: claimed {claimed_V_cp_lb:.2f} lb vs exact {V_cp:.2f} lb "
                f"(k_cp={k_cp:.1f}).{trap_note}"
            )

    if claimed_phi_V_cp_lb is not None:
        rel_err_pv = abs(claimed_phi_V_cp_lb - phi_V_cp) / max(phi_V_cp, 1e-9)
        if rel_err_pv > rel_tol:
            errors.append(
                f"ACI 318-19 phi*V_cp mismatch: claimed {claimed_phi_V_cp_lb:.2f} lb vs exact {phi_V_cp:.2f} lb "
                f"(pryout always uses phi=0.70, not tension phi)."
            )

    if claimed_trilinear_sum is not None and abs(claimed_trilinear_sum - trilinear_sum) > 0.01:
        errors.append(
            f"ACI 318-19 §17.8.3 trilinear sum mismatch: claimed {claimed_trilinear_sum:.4f} vs exact {trilinear_sum:.4f}."
        )

    if claimed_power53_ratio is not None and abs(claimed_power53_ratio - power53_ratio) > 0.01:
        errors.append(
            f"ACI 318-19 R17.8.3 5/3-power ratio mismatch: claimed {claimed_power53_ratio:.4f} vs exact {power53_ratio:.4f}."
        )

    if claimed_interaction_pass is not None and bool(claimed_interaction_pass) != interaction_pass:
        trap_note = ""
        if interaction_pass and (not claimed_interaction_pass) and (1.0 < trilinear_sum <= 1.2):
            trap_note = " [TRAP: naive linear r_N + r_V <= 1.0 falsely rejects passing anchor; ACI §17.8 allows <= 1.2 or 5/3-power <= 1.0]"
        errors.append(
            f"ACI 318-19 §17.8 interaction verdict mismatch: claimed pass={claimed_interaction_pass} vs exact pass={interaction_pass} "
            f"(r_N={r_N:.4f}, r_V={r_V:.4f}, sum={trilinear_sum:.4f}, p53={power53_ratio:.4f}).{trap_note}"
        )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "k_cp": k_cp,
        "phi_pryout": phi_pryout,
        "V_cp_lb": round(V_cp, 4),
        "phi_V_cp_lb": round(phi_V_cp, 4),
        "r_N": round(r_N, 6),
        "r_V": round(r_V, 6),
        "trilinear_sum": round(trilinear_sum, 6),
        "power53_ratio": round(power53_ratio, 6),
        "interaction_pass": interaction_pass,
        "regime": regime,
    }


# ---------------------------------------------------------------------------
# 3. ASHRAE Fundamentals Ch. 21: Rectangular Duct Huebscher & Darcy-Weisbach
# ---------------------------------------------------------------------------

def _ashrae_air_properties(temp_c: float, altitude_m: float) -> Dict[str, float]:
    """ASHRAE Ch. 1 barometric pressure, dry-air density, and Sutherland viscosity."""
    T_K = temp_c + 273.15
    P_atm_pa = 101325.0 * ((1.0 - 2.25577e-5 * altitude_m) ** 5.2559)
    rho = P_atm_pa / (287.055 * T_K)
    mu = (1.458e-6 * (T_K ** 1.5)) / (T_K + 110.4)
    nu = mu / rho
    return {"P_atm_pa": P_atm_pa, "rho_kg_m3": rho, "mu_pa_s": mu, "nu_m2_s": nu, "T_K": T_K}


def _colebrook_white_f(eps_m: float, D_m: float, Re: float) -> float:
    """Exact Colebrook-White Darcy friction factor solved to < 1e-12 via fixed-point iteration."""
    if Re <= 2300.0:
        return 64.0 / max(Re, 1.0)
    # Initial guess via Haaland
    inv_sqrt_f = -1.8 * math.log10(((eps_m / D_m) / 3.7) ** 1.11 + 6.9 / Re)
    f = 1.0 / (inv_sqrt_f ** 2)
    for _ in range(50):
        rhs = -2.0 * math.log10((eps_m / (3.7 * D_m)) + (2.51 / (Re * math.sqrt(f))))
        f_new = 1.0 / (rhs ** 2)
        if abs(f_new - f) < 1e-13:
            return f_new
        f = f_new
    return f


def _altshul_tsal_f(eps_m: float, D_m: float, Re: float) -> float:
    """ASHRAE Ch. 21 Altshul-Tsal explicit friction factor approximation."""
    f_prime = 0.11 * ((eps_m / D_m + 68.0 / Re) ** 0.25)
    return f_prime if f_prime >= 0.018 else (0.85 * f_prime + 0.0028)


def verify_ashrae21_huebscher_friction(
    a_m: float,
    b_m: float,
    Q_m3_s: float,
    L_m: float,
    eps_m: float = 0.00009,
    temp_c: float = 20.0,
    altitude_m: float = 0.0,
    claimed_d_e_m: Optional[float] = None,
    claimed_dp_f_pa: Optional[float] = None,
    claimed_f: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify ASHRAE Ch. 21 Huebscher equivalent diameter & Darcy-Weisbach friction loss (SI)."""
    errors: List[str] = []
    warnings: List[str] = []

    if a_m <= 0 or b_m <= 0 or Q_m3_s <= 0 or L_m <= 0 or eps_m < 0:
        return {"passed": False, "errors": ["Invalid non-positive duct geometry, airflow, or length"], "warnings": []}

    aspect_ratio = max(a_m, b_m) / min(a_m, b_m)
    if aspect_ratio > 8.0:
        warnings.append(f"Aspect ratio {aspect_ratio:.2f}:1 exceeds Huebscher 8:1 validity limit (SMACNA prefers <= 4:1).")
    elif aspect_ratio > 4.0:
        warnings.append(f"Aspect ratio {aspect_ratio:.2f}:1 exceeds SMACNA recommended 4:1 limit.")

    # Exact Huebscher equivalent circular diameter vs hydraulic diameter
    d_e = 1.30 * ((a_m * b_m) ** 0.625) / ((a_m + b_m) ** 0.25)
    d_h = (2.0 * a_m * b_m) / (a_m + b_m)

    air = _ashrae_air_properties(temp_c, altitude_m)
    rho = air["rho_kg_m3"]
    nu = air["nu_m2_s"]

    V_eq = (4.0 * Q_m3_s) / (math.pi * (d_e ** 2))
    Re_eq = (V_eq * d_e) / nu
    f_cw = _colebrook_white_f(eps_m, d_e, Re_eq)
    f_at = _altshul_tsal_f(eps_m, d_e, Re_eq)
    dp_f = f_cw * (L_m / d_e) * (0.5 * rho * (V_eq ** 2))

    # Trap diagnostic: plugging d_h into round equal-Q equation
    V_h_trap = (4.0 * Q_m3_s) / (math.pi * (d_h ** 2))
    Re_h_trap = (V_h_trap * d_h) / nu
    f_h_trap = _colebrook_white_f(eps_m, d_h, Re_h_trap)
    dp_f_dh_trap = f_h_trap * (L_m / d_h) * (0.5 * rho * (V_h_trap ** 2))

    if claimed_d_e_m is not None:
        rel_err_d = abs(claimed_d_e_m - d_e) / max(d_e, 1e-9)
        if rel_err_d > rel_tol:
            trap_note = ""
            if abs(claimed_d_e_m - d_h) / max(d_h, 1e-9) <= 0.02:
                trap_note = f" [TRAP: used hydraulic diameter d_h={d_h:.4f} m instead of Huebscher d_e={d_e:.4f} m]"
            errors.append(
                f"ASHRAE Ch. 21 d_e mismatch: claimed {claimed_d_e_m:.4f} m vs exact {d_e:.4f} m "
                f"(rel_err={rel_err_d*100:.2f}%).{trap_note}"
            )

    if claimed_f is not None:
        rel_err_f = abs(claimed_f - f_cw) / max(f_cw, 1e-9)
        if rel_err_f > 0.03:
            errors.append(
                f"Colebrook-White friction factor mismatch: claimed {claimed_f:.5f} vs exact {f_cw:.5f} "
                f"(Altshul-Tsal={f_at:.5f})."
            )

    if claimed_dp_f_pa is not None:
        rel_err_dp = abs(claimed_dp_f_pa - dp_f) / max(dp_f, 1e-9)
        if rel_err_dp > rel_tol:
            trap_note = ""
            if abs(claimed_dp_f_pa - dp_f_dh_trap) / max(dp_f_dh_trap, 1e-9) <= 0.05:
                trap_note = (
                    f" [TRAP: plugged hydraulic diameter d_h into round equal-Q equation -> "
                    f"{dp_f_dh_trap:.2f} Pa (+{(dp_f_dh_trap/dp_f - 1.0)*100:.1f}% error)]"
                )
            errors.append(
                f"ASHRAE Ch. 21 duct friction loss mismatch: claimed {claimed_dp_f_pa:.2f} Pa vs exact {dp_f:.2f} Pa "
                f"(rel_err={rel_err_dp*100:.2f}%).{trap_note}"
            )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "aspect_ratio": round(aspect_ratio, 4),
        "d_e_m": round(d_e, 6),
        "d_h_m": round(d_h, 6),
        "rho_kg_m3": round(rho, 6),
        "V_eq_m_s": round(V_eq, 6),
        "Re_eq": round(Re_eq, 2),
        "f_colebrook": round(f_cw, 6),
        "f_altshul_tsal": round(f_at, 6),
        "dp_f_pa": round(dp_f, 4),
        "dp_f_dh_trap_pa": round(dp_f_dh_trap, 4),
    }


# ---------------------------------------------------------------------------
# 4. ASHRAE Ch. 1/21: Altitude Air Density, Dynamic Fitting Loss & Static Regain
# ---------------------------------------------------------------------------


def verify_ashrae21_altitude_fitting_regain(
    altitude_m: float,
    temp_c: float,
    V1_m_s: float,
    C0_fitting: float = 0.0,
    A1_over_A2: Optional[float] = None,
    claimed_rho_kg_m3: Optional[float] = None,
    claimed_Pv1_pa: Optional[float] = None,
    claimed_dp_fitting_pa: Optional[float] = None,
    claimed_dp_s_regain_pa: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify ASHRAE Ch. 1/21 altitude/temperature air density, P_v, fitting loss & Borda-Carnot regain."""
    errors: List[str] = []
    warnings: List[str] = []

    if V1_m_s <= 0 or C0_fitting < 0 or temp_c <= -200.0 or altitude_m < -500.0 or altitude_m > 11000.0:
        return {"passed": False, "errors": ["Invalid physical input for altitude/temperature/velocity"], "warnings": []}

    air = _ashrae_air_properties(temp_c, altitude_m)
    rho = air["rho_kg_m3"]
    Pv1 = 0.5 * rho * (V1_m_s ** 2)
    dp_fitting = C0_fitting * Pv1

    # Standard-air trap reference (rho_std = 1.2041 kg/m^3 at 20 C, sea level)
    rho_std = 1.204097
    Pv1_std_trap = 0.5 * rho_std * (V1_m_s ** 2)

    dp_t_exp: Optional[float] = None
    dp_s_regain: Optional[float] = None
    Pv2: Optional[float] = None
    if A1_over_A2 is not None:
        if not (0.0 < A1_over_A2 < 1.0):
            return {"passed": False, "errors": ["A1_over_A2 must be strictly in (0, 1) for a duct expansion"], "warnings": []}
        V2 = V1_m_s * A1_over_A2
        Pv2 = 0.5 * rho * (V2 ** 2)
        C0_borda = (1.0 - A1_over_A2) ** 2
        dp_t_exp = C0_borda * Pv1
        dp_s_regain = (Pv1 - Pv2) - dp_t_exp

    if claimed_rho_kg_m3 is not None:
        rel_err_rho = abs(claimed_rho_kg_m3 - rho) / max(rho, 1e-9)
        if rel_err_rho > rel_tol:
            errors.append(
                f"ASHRAE Ch. 1 air density mismatch: claimed {claimed_rho_kg_m3:.4f} kg/m^3 vs exact {rho:.4f} kg/m^3 "
                f"(z={altitude_m:.1f} m, T={temp_c:.1f} C)."
            )

    if claimed_Pv1_pa is not None:
        rel_err_pv = abs(claimed_Pv1_pa - Pv1) / max(Pv1, 1e-9)
        if rel_err_pv > rel_tol:
            trap_note = ""
            if abs(claimed_Pv1_pa - Pv1_std_trap) / max(Pv1_std_trap, 1e-9) <= 0.02 and abs(rho - rho_std) / rho_std > 0.05:
                trap_note = (
                    f" [TRAP: used standard sea-level air (V/4005)^2 without altitude/temp density scaling -> "
                    f"+{(Pv1_std_trap/Pv1 - 1.0)*100:.1f}% overstatement]"
                )
            errors.append(
                f"ASHRAE Ch. 21 velocity pressure P_v1 mismatch: claimed {claimed_Pv1_pa:.2f} Pa vs exact {Pv1:.2f} Pa.{trap_note}"
            )

    if claimed_dp_fitting_pa is not None:
        rel_err_fit = abs(claimed_dp_fitting_pa - dp_fitting) / max(dp_fitting, 1e-9)
        if rel_err_fit > rel_tol:
            errors.append(
                f"ASHRAE Ch. 21 fitting loss mismatch: claimed {claimed_dp_fitting_pa:.2f} Pa vs exact {dp_fitting:.2f} Pa."
            )

    if claimed_dp_s_regain_pa is not None and dp_s_regain is not None:
        rel_err_reg = abs(claimed_dp_s_regain_pa - dp_s_regain) / max(abs(dp_s_regain), 1e-9)
        if rel_err_reg > rel_tol:
            trap_note = ""
            if dp_t_exp is not None and abs(claimed_dp_s_regain_pa + dp_t_exp) / max(dp_t_exp, 1e-9) <= 0.03:
                trap_note = " [TRAP: conflated total pressure loss (-Delta_P_t) with static regain (P_v1 - P_v2 - Delta_P_t)]"
            errors.append(
                f"Borda-Carnot static regain mismatch: claimed {claimed_dp_s_regain_pa:.2f} Pa vs exact {dp_s_regain:.2f} Pa.{trap_note}"
            )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "P_atm_kpa": round(air["P_atm_pa"] / 1000.0, 4),
        "rho_kg_m3": round(rho, 6),
        "Pv1_pa": round(Pv1, 4),
        "Pv1_inwg": round(Pv1 / 248.84, 5),
        "dp_fitting_pa": round(dp_fitting, 4),
        "Pv2_pa": round(Pv2, 4) if Pv2 is not None else None,
        "dp_t_expansion_pa": round(dp_t_exp, 4) if dp_t_exp is not None else None,
        "dp_s_regain_pa": round(dp_s_regain, 4) if dp_s_regain is not None else None,
    }


# ---------------------------------------------------------------------------
# 5. Certified Self-Consistency (arXiv:2510.17472v2): Majority-Vote Budget
# ---------------------------------------------------------------------------


def verify_csc_majority_budget(
    k_classes: int,
    delta_margin: float,
    epsilon: float,
    claimed_n_min: Optional[int] = None,
    claimed_error_bound: Optional[float] = None,
    p_lead: Optional[float] = None,
    p_runner: Optional[float] = None,
    claimed_n_mmc: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify Theorem 2.2 Hoeffding majority-vote budget & MMC stopping time (arXiv:2510.17472v2)."""
    errors: List[str] = []
    warnings: List[str] = []

    if k_classes < 2 or not (0.0 < delta_margin <= 1.0) or not (0.0 < epsilon < 1.0):
        return {"passed": False, "errors": ["Invalid k_classes (>=2), delta_margin in (0,1], or epsilon in (0,1)"], "warnings": []}

    raw_n = (2.0 / (delta_margin ** 2)) * math.log((k_classes - 1.0) / epsilon)
    n_min = max(1, math.ceil(raw_n))
    err_at_n_min = (k_classes - 1.0) * math.exp(-n_min * (delta_margin ** 2) / 2.0)

    # Trap diagnostics: dropped union factor (k-1), floor truncation, missing /2 in exponent
    n_no_union = max(1, math.ceil((2.0 / (delta_margin ** 2)) * math.log(1.0 / epsilon)))
    n_floor = max(1, math.floor(raw_n))
    n_no_half = max(1, math.ceil((1.0 / (delta_margin ** 2)) * math.log((k_classes - 1.0) / epsilon)))

    if claimed_n_min is not None:
        if claimed_n_min != n_min:
            actual_err = (k_classes - 1.0) * math.exp(-claimed_n_min * (delta_margin ** 2) / 2.0)
            trap_note = ""
            if k_classes > 2 and claimed_n_min == n_no_union:
                trap_note = f" [TRAP: dropped union-bound factor (k-1)={k_classes-1}; actual error={actual_err:.4f} > eps={epsilon}]"
            elif claimed_n_min == n_floor and n_floor < n_min:
                trap_note = f" [TRAP: floor/truncation off-by-one; actual error={actual_err:.6f} > eps={epsilon}]"
            elif claimed_n_min == n_no_half:
                trap_note = " [TRAP: missing /2 factor in Hoeffding exponent -n*delta^2/2]"
            errors.append(
                f"CSC Theorem 2.2 n_min mismatch: claimed {claimed_n_min} vs exact {n_min} "
                f"(bound at claimed={actual_err:.6f}, target eps={epsilon}).{trap_note}"
            )

    if claimed_error_bound is not None:
        check_n = claimed_n_min if claimed_n_min is not None else n_min
        exact_bound = (k_classes - 1.0) * math.exp(-check_n * (delta_margin ** 2) / 2.0)
        if abs(claimed_error_bound - exact_bound) > max(1e-4, rel_tol * exact_bound):
            errors.append(
                f"CSC Theorem 2.2 error bound mismatch at n={check_n}: claimed {claimed_error_bound:.6f} vs exact {exact_bound:.6f}."
            )

    n_mmc: Optional[float] = None
    if p_lead is not None and p_runner is not None:
        if p_lead <= p_runner or p_lead <= 0 or p_runner < 0 or (p_lead + p_runner) > 1.0 + 1e-9:
            errors.append("Invalid p_lead / p_runner for MMC estimator (require p_lead > p_runner >= 0, sum <= 1).")
        else:
            n_mmc = (2.0 * (p_lead + p_runner) / ((p_lead - p_runner) ** 2)) * math.log(1.0 / epsilon)
            if claimed_n_mmc is not None:
                rel_err_mmc = abs(claimed_n_mmc - n_mmc) / max(n_mmc, 1e-9)
                if rel_err_mmc > rel_tol:
                    errors.append(
                        f"CSC MMC expected stopping time mismatch: claimed {claimed_n_mmc:.4f} vs exact {n_mmc:.4f}."
                    )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "n_min": n_min,
        "error_bound_at_n_min": round(err_at_n_min, 6),
        "n_mmc": round(n_mmc, 4) if n_mmc is not None else None,
    }


# ---------------------------------------------------------------------------
# 6. Certified Self-Consistency (arXiv:2510.17472v2): Empirical Margin SNR & Entropy
# ---------------------------------------------------------------------------


def verify_csc_margin_snr_consensus(
    vote_counts: Sequence[int],
    snr_accept_threshold: float = 0.25,
    claimed_snr: Optional[float] = None,
    claimed_neg_entropy: Optional[float] = None,
    claimed_accept: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify empirical margin SNR_hat and negative Shannon entropy sharpness (arXiv:2510.17472v2)."""
    errors: List[str] = []
    warnings: List[str] = []

    if len(vote_counts) < 2 or any(c < 0 for c in vote_counts) or sum(vote_counts) <= 0:
        return {"passed": False, "errors": ["vote_counts must have >=2 non-negative entries with positive sum"], "warnings": []}

    n = sum(vote_counts)
    ordered = sorted(vote_counts, reverse=True)
    n_lead = ordered[0]
    n_runner = ordered[1]

    num = float((n_lead - n_runner) ** 2)
    den = float(n * (n_lead + n_runner) - (n_lead - n_runner) ** 2)
    if den == 0.0:
        snr = math.inf if num > 0.0 else 0.0
    else:
        snr = num / den

    neg_entropy = sum((c / n) * math.log(c / n) for c in vote_counts if c > 0)
    accept = snr >= snr_accept_threshold

    # Trap diagnostic: dropping residual ("other") mass by replacing n with (n_lead + n_runner)
    den_no_other = float((n_lead + n_runner) * (n_lead + n_runner) - (n_lead - n_runner) ** 2)
    snr_no_other = math.inf if (den_no_other == 0.0 and num > 0.0) else (0.0 if den_no_other == 0.0 else num / den_no_other)

    if claimed_snr is not None:
        if math.isinf(snr):
            if not (math.isinf(claimed_snr) and claimed_snr > 0):
                errors.append(
                    f"CSC unanimous SNR mismatch: claimed {claimed_snr} vs exact +inf "
                    f"[TRAP: unanimous vote has den=0, num>0 -> must map to +inf, not 0 or crash]."
                )
        else:
            rel_err_snr = abs(claimed_snr - snr) / max(snr, 1e-9)
            if rel_err_snr > rel_tol:
                trap_note = ""
                if (not math.isinf(snr_no_other)) and abs(claimed_snr - snr_no_other) / max(snr_no_other, 1e-9) <= 0.02:
                    trap_note = (
                        f" [TRAP: dropped residual 'other' mass by using (n_lead+n_runner)={n_lead+n_runner} "
                        f"instead of total n={n} -> inflated SNR to {snr_no_other:.6f}]"
                    )
                errors.append(
                    f"CSC empirical margin SNR mismatch: claimed {claimed_snr:.6f} vs exact {snr:.6f}.{trap_note}"
                )

    if claimed_neg_entropy is not None:
        if abs(claimed_neg_entropy - neg_entropy) > 1e-3:
            errors.append(
                f"CSC negative Shannon entropy mismatch: claimed {claimed_neg_entropy:.6f} vs exact {neg_entropy:.6f}."
            )

    if claimed_accept is not None and bool(claimed_accept) != accept:
        errors.append(
            f"CSC consensus accept decision mismatch: claimed {claimed_accept} vs exact {accept} "
            f"(snr={snr}, threshold={snr_accept_threshold})."
        )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "n_total": n,
        "n_lead": n_lead,
        "n_runner": n_runner,
        "snr_hat": snr if math.isinf(snr) else round(snr, 6),
        "neg_entropy_nats": round(neg_entropy, 6),
        "accept": accept,
    }


# ---------------------------------------------------------------------------
# Repair Hint Builder & 12/12 Selftest
# ---------------------------------------------------------------------------

def build_w113_aci17_ashrae21_csc_hint(findings: Any) -> str:
    """Return targeted Wave 113 repair guidance when ACI17/ASHRAE21/CSC defects appear."""
    text = str(findings).upper()
    hints: List[str] = []
    if any(k in text for k in ("WAVE113_ACI17", "N_CB", "PRYOUT", "ANCHOR", "K_C", "PSI_CP")):
        hints.append(
            "ACI 318-19 Ch.17: enforce k_c=24 (cast-in) vs 17 (post-installed), psi_cp,N for uncracked post-installed, "
            "pryout k_cp=1.0 (h_ef<2.5 in)/2.0 (>=2.5 in) with fixed phi=0.70, and §17.8 20% threshold + trilinear<=1.2 / 5/3-power<=1.0."
        )
    if any(k in text for k in ("WAVE113_ASHRAE21", "HUEBSCHER", "DUCT", "COLEBROOK", "REGAIN", "ALTITUDE")):
        hints.append(
            "ASHRAE Ch.21: use Huebscher d_e=1.30*(ab)^0.625/(a+b)^0.25 (NOT hydraulic d_h in round equal-Q eq), "
            "scale rho=P_atm(z)/(287.055*T) before P_v=0.5*rho*V^2, and compute static regain = (P_v1-P_v2)-Delta_P_t."
        )
    if any(k in text for k in ("WAVE113_CSC", "SELF_CONSISTENCY", "MARGIN_SNR", "N_MIN", "HOEFFDING", "MMC")):
        hints.append(
            "CSC (arXiv:2510.17472v2): keep union factor (k-1) and math.ceil in n_min=ceil((2/delta^2)*ln((k-1)/eps)); "
            "keep full n in margin SNR denominator n*(N_lead+N_runner)-(N_lead-N_runner)^2 and map unanimous den=0 to +inf."
        )
    return " | ".join(hints)


def run_wave113_selftest() -> Dict[str, Any]:
    """Run 12 deterministic unit tests (6 PASS + 6 sabotage FAIL) for Wave 113."""
    checks: Dict[str, bool] = {}

    # 1. ACI17 Cast-in 2-anchor group PASS (Example 1)
    r1 = verify_aci17_concrete_breakout(
        h_ef_in=6.0, fc_psi=4000.0, anchor_type="cast_in", cracked=True,
        A_Nc_in2=336.0, c_a_min_in=5.0, e_N_x_in=1.5, n_anchors=2, supp_reinf=False,
        claimed_N_cb_lb=17185.72, claimed_phi_N_cb_lb=12030.00, claimed_phi=0.70,
    )
    checks["T01_aci17_castin_group_pass"] = r1["passed"]

    # 2. ACI17 Post-installed k_c swap trap + omitted psi_cp FAIL (Example 2 sabotaged)
    r2 = verify_aci17_concrete_breakout(
        h_ef_in=2.25, fc_psi=4000.0, anchor_type="post_installed", cracked=False,
        A_Nc_in2=43.03125, c_a_min_in=3.0, c_ac_in=5.0, n_anchors=1, supp_reinf=False,
        anchor_category=1, claimed_N_cb_lb=4638.03,  # omitted psi_cp=0.675
    )
    checks["T02_aci17_omitted_psicp_caught"] = (not r2["passed"]) and any("psi_cp,N" in e for e in r2["errors"])

    # 3. ACI17 Pryout & 5/3-power interaction PASS (Example 1: sum=1.1471 <= 1.2, p53=0.7927 <= 1.0)
    r3 = verify_aci17_pryout_interaction(
        h_ef_in=6.0, N_cp_lb=17185.72, N_ua_lb=6600.0, phi_N_n_lb=12030.00, V_ua_lb=14400.0,
        claimed_V_cp_lb=34371.44, claimed_phi_V_cp_lb=24060.01,
        claimed_interaction_pass=True, claimed_trilinear_sum=1.1471, claimed_power53_ratio=0.7927,
    )
    checks["T03_aci17_pryout_interaction_pass"] = r3["passed"]

    # 4. ACI17 Shallow k_cp=2.0 + naive linear <= 1.0 false-rejection FAIL (Example 2 sabotaged)
    r4 = verify_aci17_pryout_interaction(
        h_ef_in=2.25, N_cp_lb=3130.67, N_ua_lb=1000.0, phi_N_n_lb=2034.94, V_ua_lb=1300.0,
        claimed_V_cp_lb=6261.34, claimed_interaction_pass=False,
    )
    checks["T04_aci17_shallow_kcp_and_linear_trap_caught"] = (not r4["passed"]) and len(r4["errors"]) >= 2

    # 5. ASHRAE Ch.21 800x200 mm rectangular duct Huebscher friction PASS
    r5 = verify_ashrae21_huebscher_friction(
        a_m=0.80, b_m=0.20, Q_m3_s=1.0, L_m=30.0, eps_m=0.00009, temp_c=20.0, altitude_m=0.0,
        claimed_d_e_m=0.413541, claimed_f=0.01716, claimed_dp_f_pa=41.55,
    )
    checks["T05_ashrae21_huebscher_pass"] = r5["passed"]

    # 6. ASHRAE Ch.21 hydraulic diameter d_h equal-Q trap (+258.4% blow-up) FAIL
    r6 = verify_ashrae21_huebscher_friction(
        a_m=0.80, b_m=0.20, Q_m3_s=1.0, L_m=30.0, eps_m=0.00009, temp_c=20.0, altitude_m=0.0,
        claimed_d_e_m=0.3200, claimed_dp_f_pa=148.91,
    )
    checks["T06_ashrae21_dh_trap_caught"] = (not r6["passed"]) and any("hydraulic diameter d_h" in e for e in r6["errors"])

    # 7. ASHRAE Ch.1/21 Denver 1609.344 m altitude + fitting + Borda-Carnot static regain PASS
    r7 = verify_ashrae21_altitude_fitting_regain(
        altitude_m=1609.344, temp_c=20.0, V1_m_s=9.94718, C0_fitting=0.25, A1_over_A2=4.0 / 9.0,
        claimed_rho_kg_m3=0.9914, claimed_Pv1_pa=49.05, claimed_dp_fitting_pa=12.26, claimed_dp_s_regain_pa=24.22,
    )
    checks["T07_ashrae21_denver_regain_pass"] = r7["passed"]

    # 8. ASHRAE Ch.1/21 Denver standard-air (V/4005)^2 trap (+21.2%) + static-total conflation FAIL
    r8 = verify_ashrae21_altitude_fitting_regain(
        altitude_m=1609.344, temp_c=20.0, V1_m_s=9.94718, C0_fitting=0.25, A1_over_A2=4.0 / 9.0,
        claimed_Pv1_pa=59.57, claimed_dp_s_regain_pa=-15.14,
    )
    checks["T08_ashrae21_stdair_and_regain_trap_caught"] = (not r8["passed"]) and len(r8["errors"]) >= 2

    # 9. CSC Theorem 2.2 Hoeffding n_min=132 & MMC=91.07 PASS
    r9 = verify_csc_majority_budget(
        k_classes=4, delta_margin=0.25, epsilon=0.05,
        claimed_n_min=132, claimed_error_bound=0.048490,
        p_lead=0.60, p_runner=0.35, claimed_n_mmc=91.0703,
    )
    checks["T09_csc_budget_pass"] = r9["passed"]

    # 10. CSC dropped (k-1) union-bound trap (n=96 instead of 132) FAIL
    r10 = verify_csc_majority_budget(
        k_classes=4, delta_margin=0.25, epsilon=0.05, claimed_n_min=96,
    )
    checks["T10_csc_union_bound_trap_caught"] = (not r10["passed"]) and any("union-bound" in e for e in r10["errors"])

    # 11. CSC Empirical Margin SNR [14, 4, 2] + unanimous [20, 0] PASS
    r11a = verify_csc_margin_snr_consensus(
        vote_counts=[14, 4, 2], snr_accept_threshold=0.25,
        claimed_snr=0.384615, claimed_neg_entropy=-0.801819, claimed_accept=True,
    )
    r11b = verify_csc_margin_snr_consensus(
        vote_counts=[20, 0], snr_accept_threshold=0.25,
        claimed_snr=math.inf, claimed_neg_entropy=0.0, claimed_accept=True,
    )
    checks["T11_csc_margin_snr_and_unanimous_pass"] = r11a["passed"] and r11b["passed"]

    # 12. CSC dropped residual 'other' mass in SNR denominator (0.446429 vs 0.384615) FAIL
    r12 = verify_csc_margin_snr_consensus(
        vote_counts=[14, 4, 2], snr_accept_threshold=0.25, claimed_snr=0.446429,
    )
    checks["T12_csc_dropped_other_mass_trap_caught"] = (not r12["passed"]) and any("residual 'other' mass" in e for e in r12["errors"])

    passed_count = sum(1 for v in checks.values() if v)
    return {
        "wave": 113,
        "version": "v10.100",
        "passed": passed_count == len(checks),
        "passed_count": passed_count,
        "total": len(checks),
        "checks": checks,
    }


if __name__ == "__main__":
    import json
    res = run_wave113_selftest()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["passed"] else 1)
