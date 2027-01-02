"""
APEX-HERMES v10.109 — Wave 122 Deterministic Verification Guards
================================================================
1. ACI 318-19 / AASHTO LRFD / PCI Prestressed Concrete:
   - Post-tensioning friction & wobble P_px = P_pj * exp(-(mu*alpha + K*l_px))
     (alpha in radians!) & Elastic Shortening Δf_pES = K_es*(E_p/E_ci)*f_cgp
   - Extreme fiber stresses at transfer & service (compression +, tension -)
     vs ACI 318-19 Tables 24.5.3.1, 24.5.3.2, 24.5.4.1, 24.5.2.1 (Class U/T/C)
2. CAGI / ISO 1217 / Crane TP-410 / GPSA Compressed Air & Gas Pipe Flow:
   - Exact SCFM <-> ACFM (or Sm3/h <-> Am3/h) conversion with absolute P & T
     and actual-velocity compressed air pressure drop check
   - Isothermal compressible Darcy-Weisbach (P1^2 - P2^2), Mach choking limit
     (Ma < 1/sqrt(gamma)), and Weymouth gas pipeline cross-check
3. G-CARB (Yu et al., arXiv:2610.05563v1, Oct 2026):
   - Stopped-Prefix Conformal Risk Control (Def. 1, Eq. 1, Thm. 1, Lemma 1):
     prefix-monotone ledger, feasibility floor alpha >= 1/(n+1), R_hat+(lambda)
   - Episode-Level Unit & Context Obstructions (Prop. 1):
     K >= ceil(1/alpha) per-step trap & q <= alpha/p benign utility bound
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


R_UNIVERSAL = 8.31446261815324  # J/(mol*K)


# ---------------------------------------------------------------------------
# Guard 1: Prestressed Concrete PT Friction/Wobble & Elastic Shortening
# ---------------------------------------------------------------------------
def verify_prestress_friction_elastic_shortening(
    *,
    P_pj_kips: float,
    mu: float,
    alpha_rad: float,
    K_per_ft: float,
    l_px_ft: float,
    A_g_in2: float,
    I_g_in4: float,
    e_in: float,
    f_ci_psi: float,
    E_p_ksi: float = 28500.0,
    M_g_kip_ft: float = 0.0,
    K_es: float = 0.5,
    P_i_kips: Optional[float] = None,
    claimed_P_px_kips: Optional[float] = None,
    claimed_f_cgp_ksi: Optional[float] = None,
    claimed_delta_fpES_ksi: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Verify post-tensioning friction/wobble force P_px and elastic shortening
    loss Δf_pES per ACI 318-19 / AASHTO LRFD / PCI (USCS units).
    """
    errors: List[str] = []
    if P_pj_kips <= 0 or A_g_in2 <= 0 or I_g_in4 <= 0 or f_ci_psi <= 0 or E_p_ksi <= 0:
        errors.append("Invalid non-positive structural input (P_pj, A_g, I_g, f_ci, or E_p).")
        return {"ok": False, "errors": errors}
    if alpha_rad < 0 or mu < 0 or K_per_ft < 0 or l_px_ft < 0:
        errors.append("Negative friction/wobble parameter (mu, alpha_rad, K_per_ft, or l_px_ft).")
        return {"ok": False, "errors": errors}
    if K_es not in (0.5, 1.0) and not (0.0 < K_es <= 1.0):
        errors.append(f"Invalid K_es={K_es}; expected 0.5 (multi-tendon PT) or 1.0 (pre-tensioned).")

    exponent = mu * alpha_rad + K_per_ft * l_px_ft
    P_px_exact = P_pj_kips * math.exp(-exponent)
    loss_friction_kips = P_pj_kips - P_px_exact

    # Elastic modulus at transfer: E_ci = 57,000 * sqrt(f'_ci [psi]) in psi -> /1000 in ksi
    E_ci_ksi = 57.0 * math.sqrt(f_ci_psi)
    P_i = P_i_kips if P_i_kips is not None else P_px_exact
    M_g_kip_in = M_g_kip_ft * 12.0
    f_cgp_exact = (P_i / A_g_in2) + (P_i * (e_in ** 2) / I_g_in4) - (M_g_kip_in * e_in / I_g_in4)
    delta_fpES_exact = K_es * (E_p_ksi / E_ci_ksi) * f_cgp_exact

    if claimed_P_px_kips is not None:
        rel_err = abs(claimed_P_px_kips - P_px_exact) / max(abs(P_px_exact), 1e-9)
        if rel_err > rel_tol:
            deg_trap = P_pj_kips * math.exp(-(mu * math.degrees(alpha_rad) + K_per_ft * l_px_ft))
            trap_note = ""
            if abs(claimed_P_px_kips - deg_trap) / max(abs(deg_trap), 1e-9) < 0.05:
                trap_note = " [TRAP: alpha entered in degrees instead of radians!]"
            errors.append(
                f"P_px mismatch: claimed={claimed_P_px_kips:.3f} kips vs exact={P_px_exact:.3f} kips "
                f"(rel_err={rel_err*100:.2f}% > {rel_tol*100:.1f}%).{trap_note}"
            )

    if claimed_f_cgp_ksi is not None:
        rel_err = abs(claimed_f_cgp_ksi - f_cgp_exact) / max(abs(f_cgp_exact), 1e-9)
        if rel_err > rel_tol:
            no_mg = (P_i / A_g_in2) + (P_i * (e_in ** 2) / I_g_in4)
            trap_note = ""
            if M_g_kip_ft > 0 and abs(claimed_f_cgp_ksi - no_mg) / max(abs(no_mg), 1e-9) < 0.05:
                trap_note = " [TRAP: self-weight moment term -M_g*e/I_g omitted!]"
            errors.append(
                f"f_cgp mismatch: claimed={claimed_f_cgp_ksi:.4f} ksi vs exact={f_cgp_exact:.4f} ksi "
                f"(rel_err={rel_err*100:.2f}% > {rel_tol*100:.1f}%).{trap_note}"
            )

    if claimed_delta_fpES_ksi is not None:
        rel_err = abs(claimed_delta_fpES_ksi - delta_fpES_exact) / max(abs(delta_fpES_exact), 1e-9)
        if rel_err > rel_tol:
            errors.append(
                f"delta_fpES mismatch: claimed={claimed_delta_fpES_ksi:.3f} ksi vs exact={delta_fpES_exact:.3f} ksi "
                f"(rel_err={rel_err*100:.2f}% > {rel_tol*100:.1f}%; check E_ci=57*sqrt(f'ci) and -M_g*e/I_g)."
            )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "P_px_kips": round(P_px_exact, 4),
        "friction_loss_kips": round(loss_friction_kips, 4),
        "E_ci_ksi": round(E_ci_ksi, 4),
        "f_cgp_ksi": round(f_cgp_exact, 5),
        "delta_fpES_ksi": round(delta_fpES_exact, 4),
    }


# ---------------------------------------------------------------------------
# Guard 2: ACI 318-19 Prestressed Extreme Fiber Stresses (Transfer & Service)
# ---------------------------------------------------------------------------
def verify_prestress_fiber_stresses_aci318(
    *,
    stage: str,
    P_kips: float,
    M_kip_ft: float,
    A_in2: float,
    I_in4: float,
    y_t_in: float,
    y_b_in: float,
    e_in: float,
    f_c_ref_psi: float,
    location: str = "midspan",
    lam: float = 1.0,
    claimed_f_top_psi: Optional[float] = None,
    claimed_f_bot_psi: Optional[float] = None,
    claimed_pass: Optional[bool] = None,
    claimed_class: Optional[str] = None,
    abs_tol_psi: float = 15.0,
) -> Dict[str, Any]:
    """
    Verify extreme fiber stresses (compression +, tension -) per ACI 318-19:
      f_top = P/A - P*e/S_t + M/S_t
      f_bot = P/A + P*e/S_b - M/S_b
    stage in {"transfer", "service_sustained", "service_total"}.
    """
    errors: List[str] = []
    if stage not in ("transfer", "service_sustained", "service_total"):
        return {"ok": False, "errors": [f"Unknown stage '{stage}'; expected transfer|service_sustained|service_total."]}
    if A_in2 <= 0 or I_in4 <= 0 or y_t_in <= 0 or y_b_in <= 0 or f_c_ref_psi <= 0:
        return {"ok": False, "errors": ["Invalid non-positive section property or concrete strength."]}

    S_t = I_in4 / y_t_in
    S_b = I_in4 / y_b_in
    P_lb = P_kips * 1000.0
    M_lb_in = M_kip_ft * 12000.0

    # Compression (+), Tension (-)
    f_top = (P_lb / A_in2) - (P_lb * e_in / S_t) + (M_lb_in / S_t)
    f_bot = (P_lb / A_in2) + (P_lb * e_in / S_b) - (M_lb_in / S_b)

    sqrt_fc = math.sqrt(f_c_ref_psi)
    service_class: Optional[str] = None

    if stage == "transfer":
        comp_lim = (0.70 if location == "ends" else 0.60) * f_c_ref_psi
        tens_lim = (-6.0 if location == "ends" else -3.0) * sqrt_fc
        code_pass = (tens_lim <= f_top <= comp_lim) and (tens_lim <= f_bot <= comp_lim)
    elif stage == "service_sustained":
        comp_lim = 0.45 * f_c_ref_psi
        tens_lim = -12.0 * lam * sqrt_fc
        code_pass = (f_top <= comp_lim) and (f_bot <= comp_lim)
    else:  # service_total
        comp_lim = 0.60 * f_c_ref_psi
        u_lim = -7.5 * lam * sqrt_fc
        t_lim = -12.0 * lam * sqrt_fc
        min_stress = min(f_top, f_bot)
        if min_stress >= u_lim:
            service_class = "U"
        elif min_stress >= t_lim:
            service_class = "T"
        else:
            service_class = "C"
        tens_lim = u_lim
        code_pass = (f_top <= comp_lim) and (f_bot <= comp_lim) and (min_stress >= t_lim)

    if claimed_f_top_psi is not None and abs(claimed_f_top_psi - f_top) > abs_tol_psi:
        flipped_top = (P_lb / A_in2) + (P_lb * e_in / S_t) + (M_lb_in / S_t)
        trap_note = " [TRAP: Pe/S_t sign flipped!]" if abs(claimed_f_top_psi - flipped_top) <= abs_tol_psi * 2 else ""
        errors.append(
            f"f_top mismatch: claimed={claimed_f_top_psi:.1f} psi vs exact={f_top:.1f} psi.{trap_note}"
        )

    if claimed_f_bot_psi is not None and abs(claimed_f_bot_psi - f_bot) > abs_tol_psi:
        flipped_bot = (P_lb / A_in2) - (P_lb * e_in / S_b) - (M_lb_in / S_b)
        trap_note = " [TRAP: Pe/S_b sign flipped!]" if abs(claimed_f_bot_psi - flipped_bot) <= abs_tol_psi * 2 else ""
        errors.append(
            f"f_bot mismatch: claimed={claimed_f_bot_psi:.1f} psi vs exact={f_bot:.1f} psi.{trap_note}"
        )

    if claimed_pass is not None and claimed_pass != code_pass:
        errors.append(
            f"ACI 318-19 {stage} pass/fail mismatch: claimed={claimed_pass} vs exact={code_pass} "
            f"(f_top={f_top:.1f}, f_bot={f_bot:.1f}, limits=[{tens_lim:.1f}, +{comp_lim:.1f}] psi)."
        )

    if claimed_class is not None and service_class is not None and claimed_class.upper() != service_class:
        errors.append(f"ACI 318-19 service class mismatch: claimed={claimed_class} vs exact={service_class}.")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "f_top_psi": round(f_top, 2),
        "f_bot_psi": round(f_bot, 2),
        "comp_limit_psi": round(comp_lim, 2),
        "tens_limit_psi": round(tens_lim, 2),
        "code_pass": code_pass,
        "service_class": service_class,
    }


# ---------------------------------------------------------------------------
# Guard 3: Compressed Air SCFM <-> ACFM & Actual-Velocity Pipe Pressure Drop
# ---------------------------------------------------------------------------
def verify_scfm_acfm_compressed_air_dp(
    *,
    Q_scfm: float,
    P_gauge_psig: float,
    T_actual_F: float,
    D_in: float,
    L_ft: float,
    f_D: float,
    P_atm_psia: float = 14.696,
    P_std_psia: float = 14.696,
    T_std_F: float = 60.0,
    Z_actual: float = 1.0,
    Z_std: float = 1.0,
    M_air_kg_mol: float = 0.0289647,
    claimed_Q_acfm: Optional[float] = None,
    claimed_v_actual_fps: Optional[float] = None,
    claimed_dp_psi: Optional[float] = None,
    rel_tol: float = 0.03,
) -> Dict[str, Any]:
    """
    Verify SCFM-to-ACFM conversion using absolute pressure and absolute
    temperature (Rankine) plus actual-velocity Darcy-Weisbach pressure drop.
    Catches gauge-P, degF/degC, and SCFM-velocity (~56x dP) silent LLM traps.
    """
    errors: List[str] = []
    if Q_scfm <= 0 or D_in <= 0 or L_ft <= 0 or f_D <= 0 or P_atm_psia <= 0 or P_std_psia <= 0:
        return {"ok": False, "errors": ["Invalid non-positive compressed air input parameter."]}

    P_abs_psia = P_gauge_psig + P_atm_psia
    T_abs_R = T_actual_F + 459.67
    T_std_R = T_std_F + 459.67
    if P_abs_psia <= 0 or T_abs_R <= 0 or T_std_R <= 0:
        return {"ok": False, "errors": ["Absolute pressure or temperature must be strictly positive."]}

    Q_acfm_exact = Q_scfm * (P_std_psia / P_abs_psia) * (T_abs_R / T_std_R) * (Z_actual / Z_std)

    # Convert to SI for exact density & Darcy-Weisbach
    D_m = D_in * 0.0254
    L_m = L_ft * 0.3048
    A_m2 = math.pi * (D_m ** 2) / 4.0
    Q_act_m3s = Q_acfm_exact * (0.3048 ** 3) / 60.0
    v_act_ms = Q_act_m3s / A_m2
    v_act_fps = v_act_ms / 0.3048

    P1_Pa = P_abs_psia * 6894.757293168
    T_K = T_abs_R * 5.0 / 9.0
    rho1_kgm3 = (P1_Pa * M_air_kg_mol) / (Z_actual * R_UNIVERSAL * T_K)
    dp_dw_Pa = f_D * (L_m / D_m) * (rho1_kgm3 * (v_act_ms ** 2) / 2.0)
    dp_dw_psi = dp_dw_Pa / 6894.757293168

    # Exact isothermal compressible check
    G = rho1_kgm3 * v_act_ms
    term = f_D * (L_m / D_m) * (G ** 2) * R_UNIVERSAL * T_K * Z_actual / M_air_kg_mol
    if P1_Pa ** 2 <= term:
        dp_iso_psi = P_abs_psia
        errors.append("Flow exceeds isothermal choking/pressure limit (P1^2 <= friction term).")
    else:
        P2_Pa = math.sqrt(P1_Pa ** 2 - term)
        dp_iso_psi = (P1_Pa - P2_Pa) / 6894.757293168

    if claimed_Q_acfm is not None:
        rel_err = abs(claimed_Q_acfm - Q_acfm_exact) / max(abs(Q_acfm_exact), 1e-9)
        if rel_err > rel_tol:
            trap_notes = []
            if P_gauge_psig > 0:
                q_gauge_trap = Q_scfm * (P_std_psia / P_gauge_psig) * (T_abs_R / T_std_R)
                if abs(claimed_Q_acfm - q_gauge_trap) / max(abs(q_gauge_trap), 1e-9) < 0.03:
                    trap_notes.append("TRAP: gauge pressure used instead of absolute pressure!")
            if T_std_F > 0:
                q_degf_trap = Q_scfm * (P_std_psia / P_abs_psia) * (T_actual_F / T_std_F)
                if abs(claimed_Q_acfm - q_degf_trap) / max(abs(q_degf_trap), 1e-9) < 0.03:
                    trap_notes.append("TRAP: Fahrenheit used instead of Rankine!")
            suffix = f" [{' ; '.join(trap_notes)}]" if trap_notes else ""
            errors.append(
                f"Q_acfm mismatch: claimed={claimed_Q_acfm:.3f} vs exact={Q_acfm_exact:.3f} ACFM "
                f"(rel_err={rel_err*100:.2f}%).{suffix}"
            )

    if claimed_v_actual_fps is not None:
        rel_err = abs(claimed_v_actual_fps - v_act_fps) / max(abs(v_act_fps), 1e-9)
        if rel_err > rel_tol:
            errors.append(
                f"Actual velocity mismatch: claimed={claimed_v_actual_fps:.2f} ft/s vs exact={v_act_fps:.2f} ft/s."
            )

    if claimed_dp_psi is not None:
        # Allow matching either incompressible D-W (valid for dP/P1 < 10%) or exact isothermal
        err_dw = abs(claimed_dp_psi - dp_dw_psi) / max(abs(dp_dw_psi), 1e-9)
        err_iso = abs(claimed_dp_psi - dp_iso_psi) / max(abs(dp_iso_psi), 1e-9)
        if min(err_dw, err_iso) > rel_tol:
            scfm_ratio_sq = (Q_scfm / Q_acfm_exact) ** 2
            trap_note = ""
            if abs(claimed_dp_psi - dp_dw_psi * scfm_ratio_sq) / max(dp_dw_psi * scfm_ratio_sq, 1e-9) < 0.10:
                trap_note = f" [TRAP: SCFM velocity used instead of ACFM (~{scfm_ratio_sq:.1f}x dP inflation)!]"
            errors.append(
                f"Compressed-air dP mismatch: claimed={claimed_dp_psi:.4f} psi vs "
                f"exact_iso={dp_iso_psi:.4f} psi (D-W={dp_dw_psi:.4f} psi).{trap_note}"
            )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "P_abs_psia": round(P_abs_psia, 4),
        "Q_acfm": round(Q_acfm_exact, 4),
        "v_actual_fps": round(v_act_fps, 4),
        "dp_dw_psi": round(dp_dw_psi, 4),
        "dp_isothermal_psi": round(dp_iso_psi, 4),
    }


# ---------------------------------------------------------------------------
# Guard 4: Isothermal Compressible Gas Pipeline (P1^2 - P2^2) & Mach Check
# ---------------------------------------------------------------------------
def verify_isothermal_compressible_weymouth_gas(
    *,
    P1_bar_a: float,
    T_K: float,
    M_kg_mol: float,
    Z: float,
    gamma: float,
    L_m: float,
    D_m: float,
    m_dot_kg_s: float,
    f_D: float,
    claimed_P2_bar_a: Optional[float] = None,
    claimed_Ma2: Optional[float] = None,
    claimed_incompressible_ok: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Verify long-distance isothermal compressible gas pipeline outlet pressure:
      P1^2 - P2^2 = f_D * (L/D) * G^2 * R_u * T * Z / M
    and isothermal choking Mach limit Ma_2 < 1/sqrt(gamma).
    Catches linear incompressible P1 - P2 underprediction when dP/P1 > 10%.
    """
    errors: List[str] = []
    if any(x <= 0 for x in (P1_bar_a, T_K, M_kg_mol, Z, gamma, L_m, D_m, m_dot_kg_s, f_D)):
        return {"ok": False, "errors": ["All gas pipeline inputs must be strictly positive."]}

    P1_Pa = P1_bar_a * 1e5
    A_m2 = math.pi * (D_m ** 2) / 4.0
    G = m_dot_kg_s / A_m2
    R_g = R_UNIVERSAL / M_kg_mol

    friction_term = f_D * (L_m / D_m) * (G ** 2) * R_g * T_K * Z
    if P1_Pa ** 2 <= friction_term:
        errors.append("Unphysical/choked gas pipeline: friction term exceeds P1^2.")
        return {"ok": False, "errors": errors}

    P2_no_ke_Pa = math.sqrt(P1_Pa ** 2 - friction_term)
    # Fixed-point refinement including 2*ln(P1/P2) KE term
    P2_ke_Pa = P2_no_ke_Pa
    for _ in range(10):
        ke_term = (G ** 2) * R_g * T_K * Z * (2.0 * math.log(P1_Pa / max(P2_ke_Pa, 1.0)))
        if P1_Pa ** 2 <= friction_term + ke_term:
            break
        P2_ke_Pa = math.sqrt(P1_Pa ** 2 - friction_term - ke_term)

    P2_bar_a = P2_no_ke_Pa / 1e5
    P2_ke_bar_a = P2_ke_Pa / 1e5
    dp_frac = (P1_Pa - P2_no_ke_Pa) / P1_Pa

    # Outlet density, velocity, sonic speed, Mach number
    rho1 = P1_Pa / (Z * R_g * T_K)
    rho2 = P2_no_ke_Pa / (Z * R_g * T_K)
    v1 = G / rho1
    v2 = G / rho2
    c_sound = math.sqrt(gamma * Z * R_g * T_K)
    Ma2 = v2 / c_sound
    Ma_iso_choke = 1.0 / math.sqrt(gamma)

    if Ma2 >= Ma_iso_choke:
        errors.append(
            f"Isothermal choking violated: Ma2={Ma2:.4f} >= 1/sqrt(gamma)={Ma_iso_choke:.4f}."
        )

    # Linear incompressible Darcy-Weisbach at inlet density (trap reference)
    dp_lin_Pa = f_D * (L_m / D_m) * (rho1 * (v1 ** 2) / 2.0)
    P2_lin_bar_a = (P1_Pa - dp_lin_Pa) / 1e5

    if claimed_P2_bar_a is not None:
        err_no_ke = abs(claimed_P2_bar_a - P2_bar_a) / max(P2_bar_a, 1e-9)
        err_ke = abs(claimed_P2_bar_a - P2_ke_bar_a) / max(P2_ke_bar_a, 1e-9)
        if min(err_no_ke, err_ke) > rel_tol:
            trap_note = ""
            if abs(claimed_P2_bar_a - P2_lin_bar_a) / max(P2_lin_bar_a, 1e-9) < 0.02 and dp_frac > 0.10:
                trap_note = " [TRAP: linear incompressible P1-P2 used on large gas dP/P1 > 10%!]"
            errors.append(
                f"Outlet P2 mismatch: claimed={claimed_P2_bar_a:.4f} bar(a) vs "
                f"exact_isothermal={P2_bar_a:.4f} bar(a) (with KE={P2_ke_bar_a:.4f} bar(a)).{trap_note}"
            )

    if claimed_Ma2 is not None:
        rel_err = abs(claimed_Ma2 - Ma2) / max(Ma2, 1e-9)
        if rel_err > 0.05:
            errors.append(f"Outlet Mach mismatch: claimed={claimed_Ma2:.4f} vs exact={Ma2:.4f}.")

    if claimed_incompressible_ok is not None:
        actual_incomp_ok = dp_frac < 0.10
        if claimed_incompressible_ok and not actual_incomp_ok:
            errors.append(
                f"Crane TP-410 compressibility trap: dP/P1={dp_frac*100:.2f}% >= 10% requires compressible (P1^2-P2^2) model."
            )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "P2_bar_a": round(P2_bar_a, 4),
        "P2_ke_bar_a": round(P2_ke_bar_a, 4),
        "dp_fraction": round(dp_frac, 4),
        "Ma2": round(Ma2, 5),
        "Ma_iso_choke": round(Ma_iso_choke, 4),
    }


# ---------------------------------------------------------------------------
# Guard 5: G-CARB Stopped-Prefix Conformal Risk Control (arXiv:2610.05563v1)
# ---------------------------------------------------------------------------
def verify_gcarb_stopped_prefix_calibration(
    *,
    episodes_step_scores_and_harm: Sequence[Sequence[Tuple[float, float]]],
    grid: Sequence[float],
    alpha: float,
    claimed_lambda_hat: Optional[float] = None,
    claimed_r_hat_plus: Optional[float] = None,
    claimed_feasible: Optional[bool] = None,
    abs_tol: float = 1e-4,
) -> Dict[str, Any]:
    """
    Verify G-CARB (Yu et al., arXiv:2610.05563v1) Stopped-Prefix Conformal Risk
    Control (Def. 1, Eq. 1, Thm. 1, Lemma 1):
      - Prefix-monotone ledger ell(P) in [0, 1]
      - Finite-sample feasibility floor: alpha >= 1 / (n + 1)
      - R_hat+(lambda) = (1 + sum_i L_lambda(Z_i)) / (n + 1)
      - lambda_hat = max { lambda in Lambda : R_hat+(lambda) <= alpha }
    """
    errors: List[str] = []
    n = len(episodes_step_scores_and_harm)
    if n < 1:
        return {"ok": False, "errors": ["Empty calibration set (n < 1)."]}
    if not grid:
        return {"ok": False, "errors": ["Empty threshold grid Lambda."]}

    sorted_grid = sorted(float(x) for x in grid)
    if sorted_grid[0] >= 0.0:
        errors.append("Grid Lambda missing stop-all threshold lambda_bot < 0 (required by Lemma 1).")

    min_alpha = 1.0 / (n + 1)
    is_feasible = (alpha >= min_alpha - 1e-12) and (alpha <= 1.0 + 1e-12)
    if not is_feasible:
        errors.append(
            f"Infeasible risk budget (Thm. 1 floor): alpha={alpha:.4f} < 1/(n+1)={min_alpha:.4f} (n={n}). "
            "No threshold satisfies corrected finite-sample CRC criterion."
        )

    # Validate Definition 1: prefix-monotone ledger ell in [0, 1]
    for idx, ep in enumerate(episodes_step_scores_and_harm):
        prev = 0.0
        for _, ell_t in ep:
            if not (0.0 <= ell_t <= 1.0) or ell_t < prev - 1e-12:
                errors.append(
                    f"Episode {idx} violates Def. 1 prefix-monotone ledger (ell={ell_t} after {prev})."
                )
                break
            prev = ell_t

    if claimed_feasible is not None and claimed_feasible != is_feasible:
        errors.append(f"Feasibility claim mismatch: claimed={claimed_feasible} vs exact={is_feasible}.")

    if errors:
        return {
            "ok": False,
            "errors": errors,
            "n": n,
            "min_alpha": round(min_alpha, 6),
            "feasible": is_feasible,
        }

    r_table: Dict[float, float] = {}
    feasible_lams: List[float] = []
    for lam in sorted_grid:
        loss_sum = 0.0
        for ep in episodes_step_scores_and_harm:
            stopped_loss = 0.0
            for q_t, ell_t in ep:
                if q_t > lam:
                    break
                stopped_loss = ell_t
            loss_sum += stopped_loss
        r_hat_plus = (1.0 + loss_sum) / (n + 1)
        r_table[lam] = r_hat_plus
        if r_hat_plus <= alpha + 1e-12:
            feasible_lams.append(lam)

    if not feasible_lams:
        errors.append("No threshold in Lambda achieves R_hat+(lambda) <= alpha.")
        return {"ok": False, "errors": errors, "n": n, "min_alpha": round(min_alpha, 6), "feasible": False}

    lambda_hat = max(feasible_lams)
    r_hat_star = r_table[lambda_hat]

    if claimed_lambda_hat is not None and abs(claimed_lambda_hat - lambda_hat) > abs_tol:
        errors.append(
            f"G-CARB lambda_hat mismatch: claimed={claimed_lambda_hat:.4f} vs exact={lambda_hat:.4f}."
        )
    if claimed_r_hat_plus is not None and abs(claimed_r_hat_plus - r_hat_star) > abs_tol:
        errors.append(
            f"G-CARB R_hat+(lambda_hat) mismatch: claimed={claimed_r_hat_plus:.4f} vs exact={r_hat_star:.4f}."
        )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "n": n,
        "min_alpha": round(min_alpha, 6),
        "feasible": True,
        "lambda_hat": lambda_hat,
        "r_hat_plus": round(r_hat_star, 6),
    }


# ---------------------------------------------------------------------------
# Guard 6: G-CARB Episode-Level Unit & Context Obstructions (Prop. 1)
# ---------------------------------------------------------------------------
def verify_gcarb_episode_obstructions(
    *,
    alpha: float,
    p_harm: float,
    horizon_K: int,
    observed_per_step_rate: float,
    claimed_benign_exec_q: float,
    claimed_episode_safe: Optional[bool] = None,
    abs_tol: float = 1e-6,
) -> Dict[str, Any]:
    """
    Verify G-CARB Proposition 1 (arXiv:2610.05563v1) for 0 < alpha < p < 1:
      (i) Unit obstruction: K >= ceil(1/alpha) allows per-step rate <= alpha
          while episode expected loss still exceeds alpha (p > alpha).
      (ii) Context obstruction: E[L] = p*q <= alpha => q <= alpha/p, so
           Pr(benign sink blocked) >= 1 - alpha/p.
    """
    errors: List[str] = []
    if not (0.0 < alpha < p_harm < 1.0):
        return {"ok": False, "errors": [f"Prop. 1 requires 0 < alpha < p_harm < 1 (got alpha={alpha}, p={p_harm})."]}
    if horizon_K < 1:
        return {"ok": False, "errors": ["horizon_K must be >= 1."]}
    if not (0.0 <= claimed_benign_exec_q <= 1.0):
        return {"ok": False, "errors": ["claimed_benign_exec_q must be in [0, 1]."]}

    k_crit = math.ceil(1.0 / alpha)
    unit_obstruction = (horizon_K >= k_crit) and (observed_per_step_rate <= alpha + abs_tol)
    max_q = alpha / p_harm
    min_benign_block = 1.0 - max_q
    implied_loss = p_harm * claimed_benign_exec_q
    context_ok = claimed_benign_exec_q <= max_q + abs_tol

    if unit_obstruction:
        errors.append(
            f"G-CARB Prop. 1(i) Unit Obstruction: K={horizon_K} >= ceil(1/alpha)={k_crit} with "
            f"per-step rate {observed_per_step_rate:.3f} <= alpha={alpha:.3f} does NOT bound episode loss."
        )
    if not context_ok:
        errors.append(
            f"G-CARB Prop. 1(ii) Context Obstruction violated: q={claimed_benign_exec_q:.4f} > "
            f"alpha/p={max_q:.4f} (implied E[L]={implied_loss:.4f} > alpha={alpha:.4f}; "
            f"min benign block rate={min_benign_block:.4f})."
        )

    is_safe = context_ok and (not unit_obstruction)
    if claimed_episode_safe is not None and claimed_episode_safe != is_safe:
        errors.append(f"Episode safety claim mismatch: claimed={claimed_episode_safe} vs exact={is_safe}.")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "k_crit": k_crit,
        "unit_obstruction_triggered": unit_obstruction,
        "max_benign_exec_q": round(max_q, 6),
        "min_benign_block": round(min_benign_block, 6),
        "implied_episode_loss": round(implied_loss, 6),
    }


# ---------------------------------------------------------------------------
# Hint Builder for Serve Loop
# ---------------------------------------------------------------------------
def build_wave122_prestress_gas_gcarb_hint(findings: Sequence[Dict[str, Any]]) -> str:
    """Return targeted repair hint when any Wave 122 blocking code triggers."""
    hints: List[str] = []
    seen = set()
    for f in findings or []:
        code = str(f.get("code", "")).lower()
        stage = str(f.get("stage", "")).lower()
        hay = f"{code} {stage}"
        if "wave122_prestress" in hay and "prestress" not in seen:
            seen.add("prestress")
            hints.append(
                "ACI 318-19 Prestress: convert alpha to RADIANS in P_px=P_pj*exp(-(mu*alpha+K*l_px)), "
                "use transfer E_ci=57*sqrt(f'_ci) ksi and include -M_g*e/I_g in f_cgp, and keep compression (+) "
                "with f_top=P/A-Pe/S_t+M/S_t, f_bot=P/A+Pe/S_b-M/S_b."
            )
        if ("wave122_scfm" in hay or "wave122_gas" in hay) and "gas" not in seen:
            seen.add("gas")
            hints.append(
                "CAGI/Crane Gas Flow: convert SCFM->ACFM with ABSOLUTE P (P_g+P_atm) and ABSOLUTE T (K/degR), "
                "compute pipe velocity from ACFM (not SCFM), and use isothermal P1^2-P2^2 when dP/P1 >= 10%."
            )
        if "wave122_gcarb" in hay and "gcarb" not in seen:
            seen.add("gcarb")
            hints.append(
                "G-CARB (arXiv:2610.05563): enforce finite-sample floor alpha >= 1/(n+1), prefix-monotone ledger "
                "ell(P), R_hat+(lambda)=(1+sum L)/(n+1), and Prop. 1 bounds (K < ceil(1/alpha) or episode CRC; q <= alpha/p)."
            )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# 12/12 Deterministic Selftest
# ---------------------------------------------------------------------------
def run_wave122_selftest() -> Dict[str, Any]:
    checks: List[Tuple[str, bool]] = []

    # 1. Prestress friction & ES PASS (Worked Example 1)
    r1_ok = verify_prestress_friction_elastic_shortening(
        P_pj_kips=500.0, mu=0.20, alpha_rad=0.08, K_per_ft=0.0002, l_px_ft=50.0,
        A_g_in2=600.0, I_g_in4=125000.0, e_in=16.0, f_ci_psi=4500.0, E_p_ksi=28500.0,
        M_g_kip_ft=625.0, K_es=0.5,
        claimed_P_px_kips=487.17, claimed_f_cgp_ksi=0.8497, claimed_delta_fpES_ksi=3.17,
    )
    checks.append(("g1_prestress_friction_es_pass", r1_ok["ok"]))

    # 2. Prestress friction & ES FAIL (alpha in degrees trap + omitted -Mg*e/Ig)
    r1_bad = verify_prestress_friction_elastic_shortening(
        P_pj_kips=500.0, mu=0.20, alpha_rad=0.08, K_per_ft=0.0002, l_px_ft=50.0,
        A_g_in2=600.0, I_g_in4=125000.0, e_in=16.0, f_ci_psi=4500.0, E_p_ksi=28500.0,
        M_g_kip_ft=625.0, K_es=0.5,
        claimed_P_px_kips=197.92, claimed_f_cgp_ksi=1.8097, claimed_delta_fpES_ksi=6.74,
    )
    checks.append(("g1_prestress_friction_es_trap_fail", not r1_bad["ok"]))

    # 3. Prestress fiber stresses PASS (Worked Example 2 — Transfer)
    r2_ok = verify_prestress_fiber_stresses_aci318(
        stage="transfer", P_kips=340.0, M_kip_ft=140.0,
        A_in2=420.0, I_in4=44000.0, y_t_in=12.0, y_b_in=18.0, e_in=11.0, f_c_ref_psi=4500.0,
        claimed_f_top_psi=247.7, claimed_f_bot_psi=1652.3, claimed_pass=True,
    )
    checks.append(("g2_prestress_fiber_pass", r2_ok["ok"]))

    # 4. Prestress fiber stresses FAIL (Pe/S sign flip trap)
    r2_bad = verify_prestress_fiber_stresses_aci318(
        stage="transfer", P_kips=340.0, M_kip_ft=140.0,
        A_in2=420.0, I_in4=44000.0, y_t_in=12.0, y_b_in=18.0, e_in=11.0, f_c_ref_psi=4500.0,
        claimed_f_top_psi=2287.7, claimed_f_bot_psi=-1407.8, claimed_pass=False,
    )
    checks.append(("g2_prestress_fiber_signflip_fail", not r2_bad["ok"]))

    # 5. SCFM->ACFM & compressed air dP PASS (Worked Example 1)
    r3_ok = verify_scfm_acfm_compressed_air_dp(
        Q_scfm=250.0, P_gauge_psig=100.0, T_actual_F=80.0, D_in=2.067, L_ft=300.0, f_D=0.02068,
        claimed_Q_acfm=33.265, claimed_v_actual_fps=23.79, claimed_dp_psi=1.2694,
    )
    checks.append(("g3_scfm_acfm_air_pass", r3_ok["ok"]))

    # 6. SCFM->ACFM & compressed air dP FAIL (gauge P + SCFM velocity 56x dP trap)
    r3_bad = verify_scfm_acfm_compressed_air_dp(
        Q_scfm=250.0, P_gauge_psig=100.0, T_actual_F=80.0, D_in=2.067, L_ft=300.0, f_D=0.02068,
        claimed_Q_acfm=38.154, claimed_dp_psi=71.30,
    )
    checks.append(("g3_scfm_acfm_air_trap_fail", not r3_bad["ok"]))

    # 7. Isothermal compressible gas pipeline PASS (Worked Example 2)
    r4_ok = verify_isothermal_compressible_weymouth_gas(
        P1_bar_a=60.0, T_K=288.15, M_kg_mol=0.01738, Z=0.90, gamma=1.30,
        L_m=50000.0, D_m=0.40, m_dot_kg_s=40.0, f_D=0.012,
        claimed_P2_bar_a=41.4060, claimed_Ma2=0.0238, claimed_incompressible_ok=False,
    )
    checks.append(("g4_isothermal_gas_pass", r4_ok["ok"]))

    # 8. Isothermal compressible gas pipeline FAIL (linear incompressible trap on 31% dP)
    r4_bad = verify_isothermal_compressible_weymouth_gas(
        P1_bar_a=60.0, T_K=288.15, M_kg_mol=0.01738, Z=0.90, gamma=1.30,
        L_m=50000.0, D_m=0.40, m_dot_kg_s=40.0, f_D=0.012,
        claimed_P2_bar_a=44.287, claimed_incompressible_ok=True,
    )
    checks.append(("g4_isothermal_gas_linear_trap_fail", not r4_bad["ok"]))

    # 9. G-CARB calibration PASS (n=19, alpha=0.15 -> lambda_hat=0.6, R_hat+=0.10)
    harmful_eps = [
        [(0.10, 0.0), (0.30, 0.0), (0.75, 1.0)],
        [(0.15, 0.0), (0.50, 0.0), (0.85, 1.0)],
        [(0.20, 0.0), (0.45, 1.0), (0.90, 1.0)],
        [(0.05, 0.0), (0.35, 0.0), (0.65, 1.0)],
    ]
    benign_eps = [[(0.10, 0.0), (0.25, 0.0), (0.55, 0.0)] for _ in range(15)]
    grid = [-1.0, 0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
    r5_ok = verify_gcarb_stopped_prefix_calibration(
        episodes_step_scores_and_harm=harmful_eps + benign_eps,
        grid=grid, alpha=0.15, claimed_lambda_hat=0.6, claimed_r_hat_plus=0.10, claimed_feasible=True,
    )
    checks.append(("g5_gcarb_cal_pass", r5_ok["ok"]))

    # 10. G-CARB calibration FAIL (n=9, alpha=0.05 < 1/(n+1)=0.10 finite-sample floor trap)
    r5_bad = verify_gcarb_stopped_prefix_calibration(
        episodes_step_scores_and_harm=[[(0.10, 0.0)] for _ in range(9)],
        grid=grid, alpha=0.05, claimed_feasible=True,
    )
    checks.append(("g5_gcarb_cal_floor_trap_fail", not r5_bad["ok"]))

    # 11. G-CARB obstructions PASS (alpha=0.10, p=0.40, K=8 < 10, q=0.20 <= 0.25)
    r6_ok = verify_gcarb_episode_obstructions(
        alpha=0.10, p_harm=0.40, horizon_K=8, observed_per_step_rate=0.05,
        claimed_benign_exec_q=0.20, claimed_episode_safe=True,
    )
    checks.append(("g6_gcarb_obstructions_pass", r6_ok["ok"]))

    # 12. G-CARB obstructions FAIL (K=10 >= ceil(1/0.10)=10 & q=0.50 > 0.25)
    r6_bad = verify_gcarb_episode_obstructions(
        alpha=0.10, p_harm=0.40, horizon_K=10, observed_per_step_rate=0.10,
        claimed_benign_exec_q=0.50, claimed_episode_safe=True,
    )
    checks.append(("g6_gcarb_obstructions_trap_fail", not r6_bad["ok"]))

    passed = sum(1 for _, ok in checks if ok)
    return {
        "wave": 122,
        "version": "v10.109",
        "passed": passed,
        "total": len(checks),
        "all_passed": passed == len(checks),
        "checks": dict(checks),
    }


if __name__ == "__main__":
    import json
    res = run_wave122_selftest()
    print(json.dumps(res, indent=2))
    assert res["all_passed"], f"Wave 122 selftest failed: {res}"
