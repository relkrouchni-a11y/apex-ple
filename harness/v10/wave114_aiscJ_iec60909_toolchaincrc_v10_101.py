"""
APEX-HERMES v10.101 — Wave 114 Deterministic Verification Guards
Pure-Python stdlib (`math` only) guards targeting 3 non-Kaggle high-leverage domains:
  1. AISC 360-22 Chapter J High-Strength Bolts & Fillet Welds:
     - Combined tension & shear in bearing-type bolts (§J3.8 Eq. J3-3a: F'_nt = min(F_nt,
       1.3*F_nt - (F_nt/(phi*F_nv))*f_rv), 30% exemption, Group 120/150 Table J3.2) +
       slip-critical resistance (§J3.9 Eq. J3-4, §J3.10 Eq. J3-5a k_sc = max(0, 1 - T_u/(D_u*T_b*n_b))).
     - Fillet weld directional strength (§J2.4 Eq. J2-5: k_ds = 1 + 0.50*sin(theta)^1.5, HSS
       end-tension restriction) & mixed longitudinal/transverse group (Eq. J2-6a/b:
       max(R_nwl + R_nwt, 0.85*R_nwl + 1.5*R_nwt), catching unconservative 1.0*R_nwl + 1.5*R_nwt trap).
  2. IEC 60909-0:2016/2026 & IEEE 551 Three-Phase Short-Circuit & Peak Asymmetric Faults:
     - Initial symmetrical fault current I''_k = c*U_n/(sqrt(3)*Z_k) with two-winding transformer
       impedance correction factor K_T = 0.95*c_max/(1 + 0.6*x_T) and grid feeder referral Z_Qt
       (catching omitted K_T and missing sqrt(3) traps).
     - Peak short-circuit current i_p = kappa*sqrt(2)*I''_k with kappa = 1.02 + 0.98*exp(-3*R/X)
       and IEC 60865-1 busbar electrodynamic force F' = 0.2*i_p^2/d (catching symmetrical-peak
       trap that underestimates F' by kappa^2 = 2.58x-3.78x).
  3. ToolChain-CRC (Opoku & Banahene, arXiv:2606.18467v1, June 2026):
     - Noisy-OR trajectory risk S_traj = 1 - prod(1 - S_j) & finite-sample split CRC threshold
       R_hat_+(lambda) = (1 + sum(Y_i * 1{S_i <= lambda})) / (n + 1) <= alpha (Theorem 1).
     - Similarity-weighted effective sample size n_eff(t) and operational drift margin
       Delta_hat_t(L_hat) = L_hat*D_hat_t + sqrt(ln(m/delta)/(2*n_eff(t))) (Theorem 2).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. AISC 360-22 §J3.7-J3.10: High-Strength Bolts (Bearing + Slip-Critical)
# ---------------------------------------------------------------------------

_AISC_BOLT_STRESS_KSI = {
    ("120", "N"): (90.0, 54.0),
    ("120", "X"): (90.0, 68.0),
    ("150", "N"): (113.0, 68.0),
    ("150", "X"): (113.0, 84.0),
}

_AISC_SLIP_PHI = {
    "standard": 1.00,
    "short_slotted_perp": 1.00,
    "oversized": 0.85,
    "short_slotted_par": 0.85,
    "long_slotted": 0.70,
}


def verify_aiscJ_bolt_interaction_slip(
    d_b_in: float,
    n_bolts: int,
    V_u_kips: float,
    T_u_kips: float,
    bolt_group: str = "120",
    thread_cond: str = "N",
    n_shear_planes: int = 1,
    slip_critical: bool = False,
    mu: float = 0.30,
    D_u: float = 1.13,
    h_f: float = 1.0,
    T_b_kips: float = 28.0,
    hole_type: str = "standard",
    claimed_F_nt_prime_ksi: Optional[float] = None,
    claimed_phi_R_nt_kips: Optional[float] = None,
    claimed_k_sc: Optional[float] = None,
    claimed_phi_R_sc_kips: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify AISC 360-22 §J3.8 bearing-type bolt tension-shear & §J3.9-J3.10 slip-critical check (LRFD)."""
    errors: List[str] = []
    warnings: List[str] = []

    if d_b_in <= 0 or n_bolts < 1 or n_shear_planes < 1 or V_u_kips < 0 or T_u_kips < 0:
        return {"passed": False, "errors": ["Invalid non-positive bolt geometry or negative loads"], "warnings": []}

    grp = str(bolt_group).upper().replace("A", "120").replace("B", "150").strip()
    tc = thread_cond.upper().strip()
    if (grp, tc) not in _AISC_BOLT_STRESS_KSI:
        return {"passed": False, "errors": [f"Unsupported bolt_group/thread_cond: ({bolt_group}, {thread_cond})"], "warnings": []}

    F_nt, F_nv = _AISC_BOLT_STRESS_KSI[(grp, tc)]
    phi_brg = 0.75
    A_b = math.pi * (d_b_in ** 2) / 4.0

    f_rv = V_u_kips / (n_bolts * n_shear_planes * A_b)
    f_rt = T_u_kips / (n_bolts * A_b)

    # 30% exemption rule (§J3.8)
    exempt_30pct = (f_rv <= 0.30 * phi_brg * F_nv) or (f_rt <= 0.30 * phi_brg * F_nt)
    F_nt_prime_raw = 1.3 * F_nt - (F_nt / (phi_brg * F_nv)) * f_rv
    if exempt_30pct:
        F_nt_prime = F_nt
    else:
        F_nt_prime = max(0.0, min(F_nt, F_nt_prime_raw))

    phi_R_nv = phi_brg * F_nv * A_b * n_bolts * n_shear_planes
    phi_R_nt = phi_brg * F_nt_prime * A_b * n_bolts

    # Trap references
    F_nt_prime_no_phi = min(F_nt, 1.3 * F_nt - (F_nt / F_nv) * f_rv)
    F_nv_old_2010 = 48.0 if (grp, tc) == ("120", "N") else (60.0 if (grp, tc) == ("120", "X") else F_nv)
    F_nt_prime_old = max(0.0, min(F_nt, 1.3 * F_nt - (F_nt / (phi_brg * F_nv_old_2010)) * f_rv))

    if claimed_F_nt_prime_ksi is not None:
        rel_err = abs(claimed_F_nt_prime_ksi - F_nt_prime) / max(F_nt_prime, 1e-9)
        if rel_err > rel_tol:
            trap_note = ""
            if claimed_F_nt_prime_ksi > F_nt + 1e-3:
                trap_note = f" [TRAP: forgot <= F_nt={F_nt:.1f} ksi cap in Eq. J3-3a]"
            elif abs(claimed_F_nt_prime_ksi - F_nt_prime_no_phi) / max(F_nt_prime_no_phi, 1e-9) <= 0.02:
                trap_note = " [TRAP: omitted phi=0.75 in denominator of Eq. J3-3a (unconservative)]"
            elif F_nv_old_2010 != F_nv and abs(claimed_F_nt_prime_ksi - F_nt_prime_old) / max(F_nt_prime_old, 1e-9) <= 0.02:
                trap_note = f" [TRAP: used outdated AISC 360-10 F_nv={F_nv_old_2010:.0f} ksi instead of 360-22 F_nv={F_nv:.0f} ksi]"
            errors.append(
                f"AISC 360-22 §J3.8 F'_nt mismatch: claimed {claimed_F_nt_prime_ksi:.3f} ksi vs exact {F_nt_prime:.3f} ksi.{trap_note}"
            )

    if claimed_phi_R_nt_kips is not None:
        rel_err_r = abs(claimed_phi_R_nt_kips - phi_R_nt) / max(phi_R_nt, 1e-9)
        if rel_err_r > rel_tol:
            errors.append(
                f"AISC 360-22 phi*R_nt mismatch: claimed {claimed_phi_R_nt_kips:.2f} kips vs exact {phi_R_nt:.2f} kips."
            )

    k_sc: Optional[float] = None
    phi_R_sc: Optional[float] = None
    if slip_critical:
        phi_sc = _AISC_SLIP_PHI.get(hole_type.lower().strip(), 1.00)
        R_n_bolt = mu * D_u * h_f * T_b_kips * n_shear_planes
        k_sc_raw = 1.0 - (T_u_kips / (D_u * T_b_kips * n_bolts))
        k_sc = max(0.0, k_sc_raw)
        phi_R_sc = k_sc * phi_sc * R_n_bolt * n_bolts

        if claimed_k_sc is not None:
            if abs(claimed_k_sc - k_sc) > 0.01:
                trap_note = " [TRAP: k_sc cannot be negative; floor at 0.0]" if claimed_k_sc < 0 else ""
                errors.append(f"AISC 360-22 §J3.10 k_sc mismatch: claimed {claimed_k_sc:.4f} vs exact {k_sc:.4f}.{trap_note}")
        if claimed_phi_R_sc_kips is not None:
            rel_err_sc = abs(claimed_phi_R_sc_kips - phi_R_sc) / max(phi_R_sc, 1e-9)
            if rel_err_sc > rel_tol:
                errors.append(
                    f"AISC 360-22 §J3.9-J3.10 slip-critical phi*R_n mismatch: claimed {claimed_phi_R_sc_kips:.2f} kips vs exact {phi_R_sc:.2f} kips."
                )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "A_b_in2": round(A_b, 6),
        "F_nt_ksi": F_nt,
        "F_nv_ksi": F_nv,
        "f_rv_ksi": round(f_rv, 4),
        "f_rt_ksi": round(f_rt, 4),
        "exempt_30pct": exempt_30pct,
        "F_nt_prime_ksi": round(F_nt_prime, 4),
        "phi_R_nv_kips": round(phi_R_nv, 4),
        "phi_R_nt_kips": round(phi_R_nt, 4),
        "k_sc": round(k_sc, 4) if k_sc is not None else None,
        "phi_R_sc_kips": round(phi_R_sc, 4) if phi_R_sc is not None else None,
    }


# ---------------------------------------------------------------------------
# 2. AISC 360-22 §J2.4: Fillet Weld Directional Strength & Mixed Weld Groups
# ---------------------------------------------------------------------------


def verify_aiscJ_fillet_weld_directional(
    F_EXX_ksi: float,
    weld_leg_in: float,
    L_long_in: float = 0.0,
    L_trans_in: float = 0.0,
    L_inclined_in: float = 0.0,
    theta_deg: float = 0.0,
    is_rect_hss_end_tension: bool = False,
    claimed_k_ds: Optional[float] = None,
    claimed_phi_R_n_kips: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify AISC 360-22 §J2.4 fillet weld directional factor (Eq. J2-5) & mixed group (Eq. J2-6a/b)."""
    errors: List[str] = []
    warnings: List[str] = []

    if F_EXX_ksi <= 0 or weld_leg_in <= 0 or L_long_in < 0 or L_trans_in < 0 or L_inclined_in < 0:
        return {"passed": False, "errors": ["Invalid non-positive weld electrode/size or negative length"], "warnings": []}

    phi = 0.75
    t_e = 0.707 * weld_leg_in
    F_nw_base = 0.60 * F_EXX_ksi
    r_n_unit = F_nw_base * t_e  # kips/in nominal without directional factor

    # Mode 1: Mixed longitudinal + transverse group (Eq. J2-6a / J2-6b)
    if L_long_in > 0 and L_trans_in > 0 and L_inclined_in == 0:
        R_nwl = r_n_unit * L_long_in
        R_nwt = r_n_unit * L_trans_in
        R_n_6a = R_nwl + R_nwt
        if is_rect_hss_end_tension:
            R_n_6b = R_n_6a
            R_n = R_n_6a
        else:
            R_n_6b = 0.85 * R_nwl + 1.50 * R_nwt
            R_n = max(R_n_6a, R_n_6b)
        phi_R_n = phi * R_n
        phi_R_n_trap_no085 = phi * (1.0 * R_nwl + 1.50 * R_nwt)
        k_ds_eff = 1.0
        mode = "mixed_group_J2_6"
    else:
        # Mode 2: Single orientation weld (Eq. J2-5)
        L_tot = L_inclined_in if L_inclined_in > 0 else (L_long_in + L_trans_in)
        if L_tot <= 0:
            return {"passed": False, "errors": ["Total weld length must be positive"], "warnings": []}
        ang = theta_deg if L_inclined_in > 0 else (90.0 if L_trans_in > 0 else 0.0)
        if is_rect_hss_end_tension:
            k_ds_eff = 1.0
        else:
            k_ds_eff = 1.0 + 0.50 * (abs(math.sin(math.radians(ang))) ** 1.5)
        R_n = r_n_unit * k_ds_eff * L_tot
        phi_R_n = phi * R_n
        phi_R_n_trap_no085 = None
        mode = "single_orientation_J2_5"

    if claimed_k_ds is not None:
        if abs(claimed_k_ds - k_ds_eff) > 0.01:
            trap_note = " [TRAP: directional increase k_ds > 1.0 prohibited for rectangular HSS end-loaded in tension]" if is_rect_hss_end_tension else ""
            errors.append(f"AISC 360-22 §J2.4 k_ds mismatch: claimed {claimed_k_ds:.4f} vs exact {k_ds_eff:.4f}.{trap_note}")

    if claimed_phi_R_n_kips is not None:
        rel_err = abs(claimed_phi_R_n_kips - phi_R_n) / max(phi_R_n, 1e-9)
        if rel_err > rel_tol:
            trap_note = ""
            if phi_R_n_trap_no085 is not None and abs(claimed_phi_R_n_kips - phi_R_n_trap_no085) / max(phi_R_n_trap_no085, 1e-9) <= 0.02:
                trap_note = (
                    f" [TRAP: applied 1.5*R_nwt without 0.85 strain-compatibility factor on R_nwl -> "
                    f"+{(phi_R_n_trap_no085/phi_R_n - 1.0)*100:.1f}% unconservative overstatement]"
                )
            errors.append(
                f"AISC 360-22 §J2.4 weld design strength mismatch: claimed {claimed_phi_R_n_kips:.2f} kips vs exact {phi_R_n:.2f} kips.{trap_note}"
            )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "mode": mode,
        "t_e_in": round(t_e, 6),
        "k_ds": round(k_ds_eff, 4),
        "R_n_kips": round(R_n, 4),
        "phi_R_n_kips": round(phi_R_n, 4),
    }


# ---------------------------------------------------------------------------
# 3. IEC 60909-0:2016/2026: Transformer K_T & Initial Symmetrical Fault I''_k
# ---------------------------------------------------------------------------


def verify_iec60909_transformer_ik(
    S_rT_kva: float,
    U_n_lv_v: float,
    u_kr_pct: float,
    P_krT_kw: float,
    c_max_lv: float = 1.05,
    S_kQ_mva: Optional[float] = None,
    c_max_grid: float = 1.10,
    R_Q_over_X_Q: float = 0.10,
    claimed_K_T: Optional[float] = None,
    claimed_Ik_pp_ka: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify IEC 60909-0 §6.3.3 transformer impedance correction K_T & initial symmetrical I''_k."""
    errors: List[str] = []
    warnings: List[str] = []

    if S_rT_kva <= 0 or U_n_lv_v <= 0 or u_kr_pct <= 0 or P_krT_kw < 0 or c_max_lv <= 0:
        return {"passed": False, "errors": ["Invalid non-positive transformer ratings or voltage factor"], "warnings": []}

    S_rT_va = S_rT_kva * 1e3
    Z_base = (U_n_lv_v ** 2) / S_rT_va
    Z_T = (u_kr_pct / 100.0) * Z_base
    R_T = (P_krT_kw * 1e3) * (U_n_lv_v ** 2) / (S_rT_va ** 2)
    if R_T >= Z_T:
        return {"passed": False, "errors": ["Invalid transformer data: R_T >= Z_T"], "warnings": []}
    X_T = math.sqrt(Z_T ** 2 - R_T ** 2)
    x_T = X_T / Z_base

    # Exact IEC 60909-0 §6.3.3 K_T
    K_T = (0.95 * c_max_lv) / (1.0 + 0.6 * x_T)
    R_TK = K_T * R_T
    X_TK = K_T * X_T

    # Optional upstream grid feeder referred to LV
    if S_kQ_mva is not None and S_kQ_mva > 0:
        Z_Qt = (c_max_grid * (U_n_lv_v ** 2)) / (S_kQ_mva * 1e6)
        X_Qt = Z_Qt / math.sqrt(1.0 + R_Q_over_X_Q ** 2)
        R_Qt = R_Q_over_X_Q * X_Qt
    else:
        R_Qt, X_Qt = 0.0, 0.0

    R_k = R_Qt + R_TK
    X_k = X_Qt + X_TK
    Z_k = math.sqrt(R_k ** 2 + X_k ** 2)
    Ik_pp_ka = (c_max_lv * U_n_lv_v) / (math.sqrt(3.0) * Z_k * 1e3)

    # Trap references: omitted K_T, omitted sqrt(3)
    Z_k_no_KT = math.sqrt((R_Qt + R_T) ** 2 + (X_Qt + X_T) ** 2)
    Ik_no_KT_ka = (c_max_lv * U_n_lv_v) / (math.sqrt(3.0) * Z_k_no_KT * 1e3)
    Ik_no_sqrt3_ka = Ik_pp_ka * math.sqrt(3.0)

    if claimed_K_T is not None and abs(claimed_K_T - K_T) > 0.005:
        errors.append(f"IEC 60909-0 K_T mismatch: claimed {claimed_K_T:.5f} vs exact {K_T:.5f} (x_T={x_T:.5f} p.u.).")

    if claimed_Ik_pp_ka is not None:
        rel_err = abs(claimed_Ik_pp_ka - Ik_pp_ka) / max(Ik_pp_ka, 1e-9)
        if rel_err > rel_tol:
            trap_note = ""
            if abs(claimed_Ik_pp_ka - Ik_no_KT_ka) / max(Ik_no_KT_ka, 1e-9) <= 0.015:
                trap_note = (
                    f" [TRAP: omitted transformer impedance correction K_T={K_T:.5f} -> "
                    f"{(Ik_no_KT_ka/Ik_pp_ka - 1.0)*100:.2f}% non-conservative error]"
                )
            elif abs(claimed_Ik_pp_ka - Ik_no_sqrt3_ka) / max(Ik_no_sqrt3_ka, 1e-9) <= 0.02:
                trap_note = " [TRAP: omitted sqrt(3) in 3-phase I''_k = c*U_n/(sqrt(3)*Z_k) -> 1.732x error]"
            errors.append(
                f"IEC 60909-0 I''_k mismatch: claimed {claimed_Ik_pp_ka:.4f} kA vs exact {Ik_pp_ka:.4f} kA.{trap_note}"
            )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "x_T_pu": round(x_T, 6),
        "K_T": round(K_T, 6),
        "R_k_mohm": round(R_k * 1e3, 4),
        "X_k_mohm": round(X_k * 1e3, 4),
        "Z_k_mohm": round(Z_k * 1e3, 4),
        "R_over_X": round(R_k / X_k, 6),
        "Ik_pp_ka": round(Ik_pp_ka, 4),
    }


# ---------------------------------------------------------------------------
# 4. IEC 60909-0 §4.3.1.1: Peak Asymmetric Current i_p & Busbar Force F'
# ---------------------------------------------------------------------------


def verify_iec60909_peak_ip_force(
    Ik_pp_ka: float,
    R_over_X: float,
    busbar_spacing_m: float = 0.20,
    claimed_kappa: Optional[float] = None,
    claimed_ip_ka: Optional[float] = None,
    claimed_force_n_per_m: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify IEC 60909-0 peak asymmetric current i_p = kappa*sqrt(2)*I''_k & IEC 60865-1 force."""
    errors: List[str] = []
    warnings: List[str] = []

    if Ik_pp_ka <= 0 or R_over_X < 0 or busbar_spacing_m <= 0:
        return {"passed": False, "errors": ["Invalid non-positive I''_k, busbar spacing, or negative R/X"], "warnings": []}

    kappa = 1.02 + 0.98 * math.exp(-3.0 * R_over_X)
    ip_ka = kappa * math.sqrt(2.0) * Ik_pp_ka
    ip_sym_trap_ka = math.sqrt(2.0) * Ik_pp_ka

    force_n_per_m = 0.2 * (ip_ka ** 2) / busbar_spacing_m
    force_sym_trap = 0.2 * (ip_sym_trap_ka ** 2) / busbar_spacing_m
    force_ratio = kappa ** 2

    if claimed_kappa is not None and abs(claimed_kappa - kappa) > 0.01:
        errors.append(f"IEC 60909-0 kappa mismatch: claimed {claimed_kappa:.5f} vs exact {kappa:.5f} (R/X={R_over_X:.4f}).")

    if claimed_ip_ka is not None:
        rel_err_ip = abs(claimed_ip_ka - ip_ka) / max(ip_ka, 1e-9)
        if rel_err_ip > rel_tol:
            trap_note = ""
            if abs(claimed_ip_ka - ip_sym_trap_ka) / max(ip_sym_trap_ka, 1e-9) <= 0.02:
                trap_note = (
                    f" [TRAP: used symmetrical peak sqrt(2)*I''_k without DC-offset factor kappa={kappa:.4f} -> "
                    f"understates i_p by {kappa:.2f}x and electrodynamic force by {force_ratio:.2f}x]"
                )
            errors.append(
                f"IEC 60909-0 peak current i_p mismatch: claimed {claimed_ip_ka:.3f} kA vs exact {ip_ka:.3f} kA.{trap_note}"
            )

    if claimed_force_n_per_m is not None:
        rel_err_f = abs(claimed_force_n_per_m - force_n_per_m) / max(force_n_per_m, 1e-9)
        if rel_err_f > rel_tol:
            trap_note = ""
            if abs(claimed_force_n_per_m - force_sym_trap) / max(force_sym_trap, 1e-9) <= 0.02:
                trap_note = f" [TRAP: busbar force computed from symmetrical peak instead of i_p -> {force_ratio:.2f}x too low]"
            errors.append(
                f"IEC 60865-1 busbar force mismatch: claimed {claimed_force_n_per_m:.1f} N/m vs exact {force_n_per_m:.1f} N/m.{trap_note}"
            )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "kappa": round(kappa, 5),
        "ip_ka": round(ip_ka, 4),
        "ip_sym_trap_ka": round(ip_sym_trap_ka, 4),
        "force_n_per_m": round(force_n_per_m, 2),
        "force_ratio_kappa_sq": round(force_ratio, 4),
    }


# ---------------------------------------------------------------------------
# 5. ToolChain-CRC (arXiv:2606.18467v1): Noisy-OR Trajectory Risk & Split CRC
# ---------------------------------------------------------------------------


def verify_toolchain_crc_noisy_or(
    step_risks: Sequence[float],
    cal_scores: Sequence[float],
    cal_failures: Sequence[int],
    alpha: float,
    lambda_grid: Sequence[float],
    claimed_S_traj: Optional[float] = None,
    claimed_lambda_hat: Optional[float] = None,
    claimed_accept: Optional[bool] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify ToolChain-CRC Noisy-OR trajectory score & Theorem 1 finite-sample split CRC threshold."""
    errors: List[str] = []
    warnings: List[str] = []

    if not step_risks or any(not (0.0 <= s <= 1.0) for s in step_risks):
        return {"passed": False, "errors": ["step_risks must be non-empty with values in [0, 1]"], "warnings": []}
    if len(cal_scores) != len(cal_failures) or len(cal_scores) == 0 or not (0.0 < alpha < 1.0) or not lambda_grid:
        return {"passed": False, "errors": ["Invalid calibration data, alpha, or lambda_grid"], "warnings": []}

    # Noisy-OR trajectory score
    prod_safe = 1.0
    for s in step_risks:
        prod_safe *= (1.0 - s)
    S_traj = 1.0 - prod_safe

    # Theorem 1 finite-sample split CRC: R_hat_+(lambda) = (1 + sum(Y_i * 1{S_i <= lambda})) / (n + 1) <= alpha
    n = len(cal_scores)
    feasible: List[Tuple[float, float]] = []
    for lam in sorted(lambda_grid):
        r_plus = (1.0 + sum(int(y) for s, y in zip(cal_scores, cal_failures) if s <= lam)) / (n + 1.0)
        if r_plus <= alpha + 1e-12:
            feasible.append((lam, r_plus))

    if feasible:
        lambda_hat, r_plus_hat = feasible[-1]
    else:
        lambda_hat, r_plus_hat = -1.0, 1.0

    accept = (lambda_hat >= 0.0) and (S_traj <= lambda_hat + 1e-12)

    # Trap references: final-step-only score, per-step max score
    final_step = step_risks[-1]
    max_step = max(step_risks)

    if claimed_S_traj is not None:
        if abs(claimed_S_traj - S_traj) > max(1e-3, rel_tol * S_traj):
            trap_note = ""
            if abs(claimed_S_traj - final_step) <= 1e-3 and S_traj - final_step > 0.1:
                trap_note = " [TRAP: final-answer-only score masked upstream retrieval/tool failure E[A(1-V)U]]"
            elif abs(claimed_S_traj - max_step) <= 1e-3 and S_traj - max_step > 0.1:
                trap_note = " [TRAP: per-step max score missed Noisy-OR compounding across trajectory steps]"
            errors.append(
                f"ToolChain-CRC Noisy-OR S_traj mismatch: claimed {claimed_S_traj:.6f} vs exact {S_traj:.6f}.{trap_note}"
            )

    if claimed_lambda_hat is not None and abs(claimed_lambda_hat - lambda_hat) > 1e-6:
        errors.append(
            f"ToolChain-CRC Theorem 1 lambda_hat mismatch: claimed {claimed_lambda_hat:.4f} vs exact {lambda_hat:.4f} "
            f"(R_hat_+={r_plus_hat:.4f} <= alpha={alpha:.4f})."
        )

    if claimed_accept is not None and bool(claimed_accept) != accept:
        errors.append(
            f"ToolChain-CRC accept verdict mismatch: claimed {claimed_accept} vs exact {accept} "
            f"(S_traj={S_traj:.6f}, lambda_hat={lambda_hat:.4f})."
        )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "S_traj": round(S_traj, 6),
        "lambda_hat": round(lambda_hat, 6),
        "R_hat_plus": round(r_plus_hat, 6),
        "accept": accept,
    }


# ---------------------------------------------------------------------------
# 6. ToolChain-CRC (arXiv:2606.18467v1): Operational Drift Margin (Theorem 2)
# ---------------------------------------------------------------------------


def verify_toolchain_crc_drift_margin(
    cal_embeddings: Sequence[Sequence[float]],
    query_mean: Sequence[float],
    bandwidth_h: float,
    L_hat: float,
    m_grid: int,
    delta: float,
    alpha: float = 0.10,
    claimed_n_eff: Optional[float] = None,
    claimed_D_hat: Optional[float] = None,
    claimed_Delta_hat: Optional[float] = None,
    claimed_drift_invalidated: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify ToolChain-CRC Theorem 2 similarity-weighted n_eff(t) and operational drift margin Delta_hat_t."""
    errors: List[str] = []
    warnings: List[str] = []

    if not cal_embeddings or bandwidth_h <= 0 or L_hat < 0 or m_grid < 1 or not (0.0 < delta < 1.0):
        return {"passed": False, "errors": ["Invalid embeddings, bandwidth, L_hat, m_grid, or delta"], "warnings": []}

    dim = len(query_mean)
    if dim == 0 or any(len(z) != dim for z in cal_embeddings):
        return {"passed": False, "errors": ["Embedding dimensionality mismatch"], "warnings": []}

    # Unnormalized kernel weights exp(-||z_i - z_t||_2 / h)
    dists = [math.sqrt(sum((zi[d] - query_mean[d]) ** 2 for d in range(dim))) for zi in cal_embeddings]
    min_d = min(dists)
    raw_w = [math.exp(-(dist - min_d) / bandwidth_h) for dist in dists]
    sum_w = sum(raw_w)
    w = [rw / sum_w for rw in raw_w]

    n_eff = 1.0 / sum(wi ** 2 for wi in w)  # since sum(w) == 1
    weighted_mean = [sum(w[i] * cal_embeddings[i][d] for i in range(len(cal_embeddings))) for d in range(dim)]
    D_hat = math.sqrt(sum((query_mean[d] - weighted_mean[d]) ** 2 for d in range(dim)))
    eps_t = math.sqrt(math.log(m_grid / delta) / (2.0 * n_eff))
    Delta_hat = L_hat * D_hat + eps_t
    drift_invalidated = Delta_hat >= alpha

    # Trap references: ignoring centroid shift (eps_t only)
    if claimed_n_eff is not None and abs(claimed_n_eff - n_eff) / max(n_eff, 1e-9) > rel_tol:
        errors.append(f"ToolChain-CRC n_eff mismatch: claimed {claimed_n_eff:.4f} vs exact {n_eff:.4f}.")

    if claimed_D_hat is not None and abs(claimed_D_hat - D_hat) > max(1e-3, rel_tol * D_hat):
        errors.append(f"ToolChain-CRC centroid shift D_hat mismatch: claimed {claimed_D_hat:.4f} vs exact {D_hat:.4f}.")

    if claimed_Delta_hat is not None:
        rel_err_del = abs(claimed_Delta_hat - Delta_hat) / max(Delta_hat, 1e-9)
        if rel_err_del > rel_tol:
            trap_note = ""
            if abs(claimed_Delta_hat - eps_t) / max(eps_t, 1e-9) <= 0.03 and L_hat * D_hat > 0.1:
                trap_note = " [TRAP: omitted Lipschitz centroid-shift penalty L_hat*D_hat_t from operational drift margin]"
            errors.append(
                f"ToolChain-CRC Theorem 2 Delta_hat mismatch: claimed {claimed_Delta_hat:.4f} vs exact {Delta_hat:.4f}.{trap_note}"
            )

    if claimed_drift_invalidated is not None and bool(claimed_drift_invalidated) != drift_invalidated:
        errors.append(
            f"ToolChain-CRC drift invalidation verdict mismatch: claimed {claimed_drift_invalidated} vs exact {drift_invalidated} "
            f"(Delta_hat={Delta_hat:.4f} vs alpha={alpha:.4f})."
        )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "n_eff": round(n_eff, 4),
        "D_hat": round(D_hat, 6),
        "eps_t": round(eps_t, 6),
        "Delta_hat": round(Delta_hat, 6),
        "drift_invalidated": drift_invalidated,
    }


# ---------------------------------------------------------------------------
# Repair Hint Builder & 12/12 Selftest
# ---------------------------------------------------------------------------

def build_w114_aiscJ_iec60909_toolchaincrc_hint(findings: Any) -> str:
    """Return targeted Wave 114 repair guidance when AISC-J / IEC-60909 / ToolChain-CRC defects appear."""
    text = str(findings).upper()
    hints: List[str] = []
    if any(k in text for k in ("WAVE114_AISCJ", "F_NT", "BOLT", "SLIP", "FILLET", "WELD", "K_DS")):
        hints.append(
            "AISC 360-22 Ch.J: enforce phi=0.75 in Eq. J3-3a denominator and cap F'_nt<=F_nt (Group 120: 90/54/68 ksi); "
            "for mixed fillet welds use max(R_nwl+R_nwt, 0.85*R_nwl+1.5*R_nwt) and forbid k_ds>1 on HSS end-tension."
        )
    if any(k in text for k in ("WAVE114_IEC60909", "K_T", "IK_PP", "KAPPA", "BUSBAR", "SHORT_CIRCUIT")):
        hints.append(
            "IEC 60909-0: apply K_T=0.95*c_max/(1+0.6*x_T) to transformer Z_T, include sqrt(3) in I''_k=c*U_n/(sqrt(3)*Z_k), "
            "and multiply peak current by kappa=1.02+0.98*exp(-3*R/X) before computing F'=0.2*i_p^2/d."
        )
    if any(k in text for k in ("WAVE114_TOOLCHAIN", "NOISY_OR", "DRIFT", "N_EFF", "DELTA_HAT", "CRC")):
        hints.append(
            "ToolChain-CRC (arXiv:2606.18467v1): aggregate trajectory risk via Noisy-OR 1-prod(1-S_j), include +1/(n+1) in split CRC, "
            "and include both L_hat*D_hat_t and sqrt(ln(m/delta)/(2*n_eff)) in operational drift margin."
        )
    return " | ".join(hints)


def run_wave114_selftest() -> Dict[str, Any]:
    """Run 12 deterministic unit tests (6 PASS + 6 sabotage FAIL) for Wave 114."""
    checks: Dict[str, bool] = {}

    # 1. AISC 360-22 §J3.8-J3.10 4x 3/4" Gr 120-N bolts PASS
    r1 = verify_aiscJ_bolt_interaction_slip(
        d_b_in=0.75, n_bolts=4, V_u_kips=60.0, T_u_kips=72.0, bolt_group="120", thread_cond="N",
        slip_critical=True, mu=0.30, D_u=1.13, h_f=1.0, T_b_kips=28.0, hole_type="standard",
        claimed_F_nt_prime_ksi=41.549, claimed_phi_R_nt_kips=55.07, claimed_k_sc=0.4311, claimed_phi_R_sc_kips=16.37,
    )
    checks["T01_aiscJ_bolt_pass"] = r1["passed"]

    # 2. AISC 360-22 omitted phi=0.75 in Eq. J3-3a denominator FAIL
    r2 = verify_aiscJ_bolt_interaction_slip(
        d_b_in=0.75, n_bolts=4, V_u_kips=60.0, T_u_kips=72.0, bolt_group="120", thread_cond="N",
        claimed_F_nt_prime_ksi=60.412, claimed_phi_R_nt_kips=80.07,
    )
    checks["T02_aiscJ_omitted_phi_trap_caught"] = (not r2["passed"]) and any("omitted phi=0.75" in e for e in r2["errors"])

    # 3. AISC 360-22 §J2.4 mixed fillet weld group PASS (Eq. J2-6b governs: 154.50 kips)
    r3 = verify_aiscJ_fillet_weld_directional(
        F_EXX_ksi=70.0, weld_leg_in=5.0 / 16.0, L_long_in=12.0, L_trans_in=8.0,
        claimed_phi_R_n_kips=154.50,
    )
    checks["T03_aiscJ_mixed_weld_pass"] = r3["passed"]

    # 4. AISC 360-22 unconservative 1.0*R_nwl + 1.5*R_nwt trap (167.03 kips) FAIL
    r4 = verify_aiscJ_fillet_weld_directional(
        F_EXX_ksi=70.0, weld_leg_in=5.0 / 16.0, L_long_in=12.0, L_trans_in=8.0,
        claimed_phi_R_n_kips=167.03,
    )
    checks["T04_aiscJ_weld_no085_trap_caught"] = (not r4["passed"]) and any("0.85 strain-compatibility" in e for e in r4["errors"])

    # 5. IEC 60909-0 1000 kVA 11/0.4 kV transformer + 250 MVA grid PASS (K_T=0.96335, I''_k=24.37 kA)
    r5 = verify_iec60909_transformer_ik(
        S_rT_kva=1000.0, U_n_lv_v=400.0, u_kr_pct=6.0, P_krT_kw=10.5, c_max_lv=1.05,
        S_kQ_mva=250.0, c_max_grid=1.10, R_Q_over_X_Q=0.10,
        claimed_K_T=0.96335, claimed_Ik_pp_ka=24.3698,
    )
    checks["T05_iec60909_tx_ik_pass"] = r5["passed"]

    # 6. IEC 60909-0 omitted K_T trap (23.5377 kA instead of 24.3698 kA) FAIL
    r6 = verify_iec60909_transformer_ik(
        S_rT_kva=1000.0, U_n_lv_v=400.0, u_kr_pct=6.0, P_krT_kw=10.5, c_max_lv=1.05,
        S_kQ_mva=250.0, c_max_grid=1.10, R_Q_over_X_Q=0.10,
        claimed_Ik_pp_ka=23.5377,
    )
    checks["T06_iec60909_omitted_kt_trap_caught"] = (not r6["passed"]) and any("omitted transformer impedance correction K_T" in e for e in r6["errors"])

    # 7. IEC 60909-0 peak asymmetric current i_p & busbar force PASS (X/R=10, I''_k=25 kA)
    r7 = verify_iec60909_peak_ip_force(
        Ik_pp_ka=25.0, R_over_X=0.10, busbar_spacing_m=0.20,
        claimed_kappa=1.74600, claimed_ip_ka=61.730, claimed_force_n_per_m=3810.7,
    )
    checks["T07_iec60909_peak_force_pass"] = r7["passed"]

    # 8. IEC 60909-0 symmetrical-peak trap (35.355 kA, 1250 N/m -> 3.05x too low) FAIL
    r8 = verify_iec60909_peak_ip_force(
        Ik_pp_ka=25.0, R_over_X=0.10, busbar_spacing_m=0.20,
        claimed_ip_ka=35.355, claimed_force_n_per_m=1250.0,
    )
    checks["T08_iec60909_sym_peak_trap_caught"] = (not r8["passed"]) and len(r8["errors"]) >= 2

    # 9. ToolChain-CRC Noisy-OR & Split CRC calibration PASS
    cal_s = [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50,
             0.52, 0.55, 0.58, 0.60, 0.65, 0.68, 0.72, 0.78, 0.85, 0.90]
    cal_y = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
             0, 0, 0, 1, 1, 1, 1, 1, 1, 1]
    grid = [0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90]
    r9 = verify_toolchain_crc_noisy_or(
        step_risks=[0.02, 0.03, 0.02, 0.01, 0.02], cal_scores=cal_s, cal_failures=cal_y,
        alpha=0.10, lambda_grid=grid, claimed_S_traj=0.096173, claimed_lambda_hat=0.60, claimed_accept=True,
    )
    checks["T09_toolchain_crc_noisy_or_pass"] = r9["passed"]

    # 10. ToolChain-CRC masked upstream failure (final step 0.02 hides step 1 = 0.85) FAIL
    r10 = verify_toolchain_crc_noisy_or(
        step_risks=[0.85, 0.05, 0.03, 0.02, 0.02], cal_scores=cal_s, cal_failures=cal_y,
        alpha=0.10, lambda_grid=grid, claimed_S_traj=0.02, claimed_accept=True,
    )
    checks["T10_toolchain_crc_upstream_mask_caught"] = (not r10["passed"]) and any("masked upstream" in e for e in r10["errors"])

    # 11. ToolChain-CRC Theorem 2 operational drift margin PASS (drifted window -> invalidated)
    cal_emb = [
        [0.05, 0.04], [0.10, 0.08], [0.12, 0.10], [0.15, 0.12], [0.18, 0.14],
        [0.20, 0.15], [0.22, 0.18], [0.25, 0.20], [0.27, 0.22], [0.30, 0.25],
    ]
    r11 = verify_toolchain_crc_drift_margin(
        cal_embeddings=cal_emb, query_mean=[1.8, 1.5], bandwidth_h=0.25, L_hat=4.4721,
        m_grid=10, delta=0.05, alpha=0.10, claimed_drift_invalidated=True,
    )
    checks["T11_toolchain_crc_drift_pass"] = r11["passed"] and r11["D_hat"] > 2.0 and r11["Delta_hat"] > 9.0

    # 12. ToolChain-CRC omitted L_hat*D_hat centroid-shift penalty FAIL
    r12 = verify_toolchain_crc_drift_margin(
        cal_embeddings=cal_emb, query_mean=[1.8, 1.5], bandwidth_h=0.25, L_hat=4.4721,
        m_grid=10, delta=0.05, alpha=0.10, claimed_Delta_hat=r11["eps_t"],
    )
    checks["T12_toolchain_crc_omitted_shift_caught"] = (not r12["passed"]) and any("centroid-shift penalty" in e for e in r12["errors"])

    passed_count = sum(1 for v in checks.values() if v)
    return {
        "wave": 114,
        "version": "v10.101",
        "passed": passed_count == len(checks),
        "passed_count": passed_count,
        "total": len(checks),
        "checks": checks,
    }


if __name__ == "__main__":
    import json
    res = run_wave114_selftest()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["passed"] else 1)
