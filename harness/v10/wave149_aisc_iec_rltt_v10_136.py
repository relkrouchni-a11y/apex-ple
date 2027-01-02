"""
APEX-HERMES v10.136 (Wave 149) — Deterministic Engineering & Robust Calibration Guards
======================================================================================
Pure-Python stdlib verification guards covering 3 orthogonal non-Kaggle axes:
  1. Structural Steel (ANSI/AISC 360-22 Chapter J): Directional fillet weld strength (§J2.4,
     §J2.2b long-weld reduction beta, §J4.2 base-metal shear) & block shear rupture (§J4.3,
     U_bs non-uniform tension, §B4.3b / Table J3.3 net-area hole deductions).
  2. Electrical Power (IEC 60364-5-52 & IEC 60364-4-43 / IEC 60949): Temperature-adjusted
     AC voltage drop (3-phase/1-phase, reactive X*sin(phi), Table G.52.1 limits) & adiabatic
     short-circuit cable thermal withstand (I^2*t <= k^2*S^2).
  3. RLTT (arXiv:2612.40035, Kuipers, Farzaneh, Simeone, Dec 23, 2026): Robust Calibration
     of Interactive Verification Systems for LLM Agents — KL-robust Learn-then-Test root
     alpha_tilde* (Eq. 26), Hoeffding-Bentkus p-value (Eq. 14), worst-case KL risk q_rho,
     and strict horizon default-reject interactive stopping rule (Eq. 3).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

# IEC 60364-4-43 Table 43A adiabatic k-values (A * s^0.5 / mm^2)
IEC_60364_K_TABLE: Dict[Tuple[str, str], float] = {
    ("cu", "xlpe"): 143.0,
    ("cu", "epr"): 143.0,
    ("cu", "pvc"): 115.0,
    ("al", "xlpe"): 94.0,
    ("al", "epr"): 94.0,
    ("al", "pvc"): 76.0,
}

# IEC 60228 conductor temperature coefficients alpha_20 (1/K)
IEC_ALPHA_20: Dict[str, float] = {
    "cu": 0.00393,
    "al": 0.00403,
}


# ---------------------------------------------------------------------------
# Axis 1: AISC 360-22 Chapter J Fillet Welds & Block Shear Rupture
# ---------------------------------------------------------------------------

def aisc360_22_fillet_weld_guard(
    f_exx_ksi: float,
    leg_w_in: float,
    length_l_in: float,
    theta_deg: float = 0.0,
    num_welds: int = 1,
    end_loaded: bool = True,
    hss_tension_end: bool = False,
    plate_t_in: Optional[float] = None,
    plate_fy_ksi: Optional[float] = None,
    plate_fu_ksi: Optional[float] = None,
    claimed_phi_rn_kip: Optional[float] = None,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """Verify AISC 360-22 §J2.4 directional fillet weld strength & §J2.2b long-weld reduction."""
    if f_exx_ksi <= 0.0 or leg_w_in <= 0.0 or length_l_in <= 0.0 or num_welds < 1 or not (0.0 <= theta_deg <= 90.0):
        return {"status": "FAIL_INVALID_INPUT", "reason": "Invalid AISC fillet weld parameter."}

    t_e = 0.707 * leg_w_in
    l_over_w = length_l_in / leg_w_in
    if end_loaded and l_over_w > 100.0:
        beta = 0.60 if l_over_w > 300.0 else (1.2 - 0.002 * l_over_w)
    else:
        beta = 1.0
    l_e = beta * length_l_in

    sin_t = math.sin(math.radians(theta_deg))
    k_ds = 1.0 if hss_tension_end else (1.0 + 0.50 * (sin_t ** 1.5))
    f_nw = 0.60 * f_exx_ksi
    r_n_weld = num_welds * f_nw * t_e * l_e * k_ds
    phi_rn_weld = 0.75 * r_n_weld
    asd_rn_weld = r_n_weld / 2.00

    # Optional base metal shear check (§J4.2) on shared plate thickness
    base_metal_governs = False
    phi_rn_gov = phi_rn_weld
    phi_rn_bm_yield = None
    phi_rn_bm_rup = None
    if plate_t_in is not None and plate_fy_ksi is not None and plate_fu_ksi is not None:
        a_gv = plate_t_in * length_l_in
        phi_rn_bm_yield = 1.00 * 0.60 * plate_fy_ksi * a_gv
        phi_rn_bm_rup = 0.75 * 0.60 * plate_fu_ksi * a_gv
        bm_min = min(phi_rn_bm_yield, phi_rn_bm_rup)
        if bm_min < phi_rn_weld:
            base_metal_governs = True
            phi_rn_gov = bm_min

    # Quantified traps
    phi_rn_no_throat = 0.75 * num_welds * f_nw * leg_w_in * l_e * k_ds
    k_ds_linear_sin = 1.0 + 0.50 * sin_t
    phi_rn_linear_sin = 0.75 * num_welds * f_nw * t_e * l_e * k_ds_linear_sin
    phi_rn_no_beta = 0.75 * num_welds * f_nw * t_e * length_l_in * k_ds

    flags: List[str] = []
    status = "PASS"
    if claimed_phi_rn_kip is not None and abs(claimed_phi_rn_kip - phi_rn_weld) / phi_rn_weld > rel_tol:
        status = "FAIL_WELD_STRENGTH_MISMATCH"
        cands: List[Tuple[float, str]] = [
            (abs(claimed_phi_rn_kip - phi_rn_no_throat) / phi_rn_no_throat, "TRAP_OMITTED_0_707_THROAT_FACTOR"),
        ]
        if not hss_tension_end and 0.0 < theta_deg < 90.0:
            cands.append((abs(claimed_phi_rn_kip - phi_rn_linear_sin) / phi_rn_linear_sin, "TRAP_USED_SIN_INSTEAD_OF_SIN_1_5"))
        if beta < 1.0:
            cands.append((abs(claimed_phi_rn_kip - phi_rn_no_beta) / phi_rn_no_beta, "TRAP_OMITTED_LONG_WELD_BETA"))
        cands.sort(key=lambda x: x[0])
        if cands and cands[0][0] <= 0.01:
            flags.append(cands[0][1])
        else:
            flags.append("CLAIMED_WELD_OUT_OF_TOLERANCE")

    return {
        "status": status,
        "t_e_in": t_e,
        "l_over_w": l_over_w,
        "beta": beta,
        "k_ds": k_ds,
        "r_n_kip": r_n_weld,
        "phi_rn_kip": phi_rn_weld,
        "asd_rn_kip": asd_rn_weld,
        "phi_rn_bm_yield_kip": phi_rn_bm_yield,
        "phi_rn_bm_rup_kip": phi_rn_bm_rup,
        "base_metal_governs": base_metal_governs,
        "phi_rn_gov_kip": phi_rn_gov,
        "flags": flags,
    }


def aisc360_22_block_shear_guard(
    fy_ksi: float,
    fu_ksi: float,
    thickness_in: float,
    shear_len_in: float,
    tension_len_in: float,
    bolt_dia_in: float,
    n_holes_shear: float,
    n_holes_tension: float,
    n_shear_planes: int = 1,
    u_bs: float = 1.0,
    claimed_phi_rn_kip: Optional[float] = None,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """Verify AISC 360-22 §J4.3 block shear rupture (Eq. J4-5) & §B4.3b / Table J3.3 hole deductions."""
    if fy_ksi <= 0.0 or fu_ksi <= 0.0 or thickness_in <= 0.0 or shear_len_in <= 0.0 or tension_len_in <= 0.0 or bolt_dia_in <= 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Invalid block shear parameter."}

    # AISC 360-22 Table J3.3 + §B4.3b net-area deduction
    d_h_std = bolt_dia_in + (0.0625 if bolt_dia_in < 1.0 else 0.125)
    d_h_net = d_h_std + 0.0625  # +1/16 in damage allowance

    a_gv = n_shear_planes * thickness_in * shear_len_in
    a_nv = n_shear_planes * thickness_in * max(0.0, shear_len_in - n_holes_shear * d_h_net)
    a_nt = thickness_in * max(0.0, tension_len_in - n_holes_tension * d_h_net)

    shear_rup_term = 0.60 * fu_ksi * a_nv
    shear_yld_cap = 0.60 * fy_ksi * a_gv
    tens_rup_term = u_bs * fu_ksi * a_nt

    shear_yield_governs = shear_yld_cap < shear_rup_term
    r_n = min(shear_rup_term, shear_yld_cap) + tens_rup_term
    phi_rn = 0.75 * r_n
    asd_rn = r_n / 2.00

    # Traps
    phi_rn_no_yield_cap = 0.75 * (shear_rup_term + tens_rup_term)
    phi_rn_ubs_1 = 0.75 * (min(shear_rup_term, shear_yld_cap) + 1.0 * fu_ksi * a_nt)
    a_nv_nom = n_shear_planes * thickness_in * max(0.0, shear_len_in - n_holes_shear * bolt_dia_in)
    a_nt_nom = thickness_in * max(0.0, tension_len_in - n_holes_tension * bolt_dia_in)
    phi_rn_nom_db = 0.75 * (min(0.60 * fu_ksi * a_nv_nom, shear_yld_cap) + u_bs * fu_ksi * a_nt_nom)

    flags: List[str] = []
    status = "PASS"
    if claimed_phi_rn_kip is not None and abs(claimed_phi_rn_kip - phi_rn) / phi_rn > rel_tol:
        status = "FAIL_BLOCK_SHEAR_MISMATCH"
        cands: List[Tuple[float, str]] = []
        if shear_yield_governs:
            cands.append((abs(claimed_phi_rn_kip - phi_rn_no_yield_cap) / phi_rn_no_yield_cap, "TRAP_OMITTED_SHEAR_YIELD_CAP"))
        if u_bs < 0.99:
            cands.append((abs(claimed_phi_rn_kip - phi_rn_ubs_1) / phi_rn_ubs_1, "TRAP_USED_UBS_1_0_ON_NONUNIFORM"))
        cands.append((abs(claimed_phi_rn_kip - phi_rn_nom_db) / phi_rn_nom_db, "TRAP_USED_NOMINAL_DB_NO_HOLE_DEDUCTION"))
        cands.sort(key=lambda x: x[0])
        if cands and cands[0][0] <= 0.01:
            flags.append(cands[0][1])
        else:
            flags.append("CLAIMED_BLOCK_SHEAR_OUT_OF_TOLERANCE")

    return {
        "status": status,
        "d_h_net_in": d_h_net,
        "a_gv_in2": a_gv,
        "a_nv_in2": a_nv,
        "a_nt_in2": a_nt,
        "shear_yield_governs": shear_yield_governs,
        "r_n_kip": r_n,
        "phi_rn_kip": phi_rn,
        "asd_rn_kip": asd_rn,
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# Axis 2: IEC 60364-5-52 Voltage Drop & IEC 60364-4-43 Adiabatic Cable Sizing
# ---------------------------------------------------------------------------

def iec60364_voltage_drop_guard(
    u_n_v: float,
    i_load_a: float,
    length_m: float,
    r20_ohm_km: float,
    x_ohm_km: float,
    cos_phi: float,
    temp_c: float = 90.0,
    material: str = "cu",
    phases: int = 3,
    supply_type: str = "public_lv",
    circuit_type: str = "other",
    claimed_du_v: Optional[float] = None,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """Verify IEC 60364-5-52 steady-state AC voltage drop with temperature-adjusted R_T and X*sin(phi)."""
    mat = material.strip().lower()
    if u_n_v <= 0.0 or i_load_a <= 0.0 or length_m <= 0.0 or r20_ohm_km <= 0.0 or not (0.0 < cos_phi <= 1.0) or mat not in IEC_ALPHA_20 or phases not in (1, 3):
        return {"status": "FAIL_INVALID_INPUT", "reason": "Invalid IEC 60364 voltage drop parameter."}

    b = math.sqrt(3.0) if phases == 3 else 2.0
    l_km = length_m / 1000.0
    alpha_20 = IEC_ALPHA_20[mat]
    r_t = r20_ohm_km * (1.0 + alpha_20 * (temp_c - 20.0))
    sin_phi = math.sqrt(max(0.0, 1.0 - cos_phi * cos_phi))

    z_eff = r_t * cos_phi + x_ohm_km * sin_phi
    du_v = b * i_load_a * l_km * z_eff
    du_pct = 100.0 * du_v / u_n_v

    # Table G.52.1 base limit + Annex G >100 m allowance (+0.005%/m capped at +0.5%)
    st = supply_type.strip().lower()
    ct = circuit_type.strip().lower()
    if st == "private_mv_lv":
        base_limit = 6.0 if ct == "lighting" else 8.0
    else:
        base_limit = 3.0 if ct == "lighting" else 5.0
    extra_allowance = min(0.5, 0.005 * max(0.0, length_m - 100.0))
    limit_pct = base_limit + extra_allowance
    compliant = du_pct <= limit_pct

    # Quantified traps
    du_b2_trap = 2.0 * i_load_a * l_km * z_eff
    du_no_x_trap = b * i_load_a * l_km * (r_t * cos_phi)
    du_r20_trap = b * i_load_a * l_km * (r20_ohm_km * cos_phi + x_ohm_km * sin_phi)

    flags: List[str] = []
    status = "PASS" if compliant else "FAIL_VDROP_LIMIT_EXCEEDED"

    if claimed_du_v is not None and abs(claimed_du_v - du_v) / du_v > rel_tol:
        status = "FAIL_VDROP_MISMATCH"
        cands: List[Tuple[float, str]] = []
        if phases == 3:
            cands.append((abs(claimed_du_v - du_b2_trap) / du_b2_trap, "TRAP_USED_B2_ON_3PHASE"))
        if x_ohm_km > 0.0 and sin_phi > 0.0:
            cands.append((abs(claimed_du_v - du_no_x_trap) / du_no_x_trap, "TRAP_OMITTED_REACTIVE_X_SIN_PHI"))
        if temp_c > 25.0:
            cands.append((abs(claimed_du_v - du_r20_trap) / du_r20_trap, "TRAP_USED_R20_INSTEAD_OF_RT"))
        cands.sort(key=lambda x: x[0])
        if cands and cands[0][0] <= 0.01:
            flags.append(cands[0][1])
        else:
            flags.append("CLAIMED_VDROP_OUT_OF_TOLERANCE")

    return {
        "status": status,
        "r_t_ohm_km": r_t,
        "z_eff_ohm_km": z_eff,
        "du_v": du_v,
        "du_pct": du_pct,
        "limit_pct": limit_pct,
        "compliant": compliant,
        "flags": flags,
    }


def iec60364_adiabatic_cable_guard(
    i_sc_a: float,
    t_clear_s: float,
    material: str = "cu",
    insulation: str = "xlpe",
    selected_s_mm2: Optional[float] = None,
    claimed_s_min_mm2: Optional[float] = None,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """Verify IEC 60364-4-43 Clause 434.5.2 adiabatic short-circuit withstand I^2*t <= k^2*S^2."""
    key = (material.strip().lower(), insulation.strip().lower())
    if i_sc_a <= 0.0 or t_clear_s <= 0.0 or t_clear_s > 5.0 or key not in IEC_60364_K_TABLE:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Invalid adiabatic cable withstand parameter."}

    k = IEC_60364_K_TABLE[key]
    i2t_ma2s = (i_sc_a * i_sc_a * t_clear_s) / 1e6
    s_min = (i_sc_a * math.sqrt(t_clear_s)) / k
    s_no_sqrt_trap = (i_sc_a * t_clear_s) / k
    k_alt = 143.0 if key == ("cu", "pvc") else (115.0 if key == ("cu", "xlpe") else k)
    s_wrong_k_trap = (i_sc_a * math.sqrt(t_clear_s)) / k_alt

    size_ok = True if selected_s_mm2 is None else (selected_s_mm2 >= s_min)
    flags: List[str] = []
    status = "PASS" if size_ok else "FAIL_CABLE_THERMAL_UNDERSIZE"

    if claimed_s_min_mm2 is not None and abs(claimed_s_min_mm2 - s_min) / s_min > rel_tol:
        status = "FAIL_S_MIN_MISMATCH"
        cands: List[Tuple[float, str]] = [
            (abs(claimed_s_min_mm2 - s_no_sqrt_trap) / s_no_sqrt_trap, "TRAP_FORGOT_SQRT_T"),
        ]
        if k_alt != k:
            cands.append((abs(claimed_s_min_mm2 - s_wrong_k_trap) / s_wrong_k_trap, "TRAP_MIXED_XLPE_PVC_K_FACTOR"))
        cands.sort(key=lambda x: x[0])
        if cands and cands[0][0] <= 0.01:
            flags.append(cands[0][1])
        else:
            flags.append("CLAIMED_S_MIN_OUT_OF_TOLERANCE")

    return {
        "status": status,
        "k_factor": k,
        "i2t_ma2s": i2t_ma2s,
        "s_min_mm2": s_min,
        "size_ok": size_ok,
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# Axis 3: RLTT (arXiv:2612.40035, Kuipers, Farzaneh, Simeone, Dec 23, 2026)
# ---------------------------------------------------------------------------

def _binary_kl(u: float, v: float) -> float:
    """Binary KL divergence h_1(u, v) = u ln(u/v) + (1-u) ln((1-u)/(1-v))."""
    if u <= 0.0:
        return -math.log(max(1.0 - v, 1e-300))
    if u >= 1.0:
        return -math.log(max(v, 1e-300))
    return u * math.log(u / v) + (1.0 - u) * math.log((1.0 - u) / (1.0 - v))


def _binom_cdf(n: int, k: int, p: float) -> float:
    """Exact Pr[Bin(n, p) <= k] via log-gamma."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0
    log_p = math.log(p)
    log_q = math.log(1.0 - p)
    lg_n1 = math.lgamma(n + 1)
    total = 0.0
    for i in range(k + 1):
        log_pmf = lg_n1 - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * log_p + (n - i) * log_q
        total += math.exp(log_pmf)
    return min(1.0, total)


def hoeffding_bentkus_pvalue(r_hat: float, n: int, v: float) -> float:
    """Eq. (14) Hoeffding-Bentkus p-value p^HB(r_hat; v) in [0, 1]."""
    if r_hat >= v:
        return 1.0
    p_hoeff = math.exp(-n * _binary_kl(r_hat, v))
    p_bentkus = min(1.0, math.e * _binom_cdf(n, math.ceil(n * r_hat), v))
    return min(1.0, p_hoeff, p_bentkus)


def _solve_alpha_tilde_kl(alpha: float, rho: float) -> float:
    """Eq. (26) unique scalar root t in (0, alpha) solving kl(alpha || t) = rho."""
    if rho <= 0.0:
        return alpha
    lo, hi = 1e-12, alpha
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if _binary_kl(alpha, mid) > rho:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _worst_case_kl_risk(s_x: float, rho: float) -> float:
    """Section 4.1 worst-case shifted risk q_rho(s_x) = max{q in [s_x, 1] : kl(q || s_x) <= rho}."""
    if rho <= 0.0 or s_x >= 1.0:
        return s_x
    lo, hi = s_x, 1.0 - 1e-12
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if _binary_kl(mid, s_x) <= rho:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def rltt_kl_calibration_guard(
    n_cal: int,
    k_errors: int,
    alpha: float = 0.15,
    delta: float = 0.10,
    rho: float = 0.02,
    num_hypotheses: int = 1,
) -> Dict[str, Any]:
    """RLTT KL-robust Learn-then-Test certification guard (arXiv:2612.40035, Eq. 14 & Eq. 26)."""
    if n_cal < 1 or k_errors < 0 or k_errors > n_cal or not (0.0 < alpha < 1.0) or not (0.0 < delta < 1.0) or rho < 0.0 or num_hypotheses < 1:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Invalid RLTT calibration parameter."}

    r_hat = k_errors / n_cal
    alpha_tilde = _solve_alpha_tilde_kl(alpha, rho)
    delta_adj = delta / num_hypotheses

    p_ltt = hoeffding_bentkus_pvalue(r_hat, n_cal, alpha)
    p_rltt = hoeffding_bentkus_pvalue(r_hat, n_cal, alpha_tilde)
    q_worst = _worst_case_kl_risk(r_hat, rho)

    ltt_certifies = p_ltt <= delta_adj
    rltt_certifies = p_rltt <= delta_adj

    flags: List[str] = []
    if rltt_certifies:
        status = "PASS_RLTT_CERTIFIED"
    elif ltt_certifies and not rltt_certifies:
        status = "FAIL_NAIVE_LTT_BLINDNESS_REJECTED"
        flags.append("TRAP_LTT_FALSE_CERTIFY_UNDER_KL_SHIFT")
    else:
        status = "FAIL_REJECT_INSUFFICIENT_EVIDENCE"

    return {
        "status": status,
        "r_hat": r_hat,
        "alpha_tilde": alpha_tilde,
        "p_ltt": p_ltt,
        "p_rltt": p_rltt,
        "delta_adj": delta_adj,
        "q_worst_case": q_worst,
        "ltt_certifies": ltt_certifies,
        "rltt_certifies": rltt_certifies,
        "flags": flags,
    }


def rltt_interactive_stopping_guard(
    scores: Sequence[float],
    lam_plus: float,
    lam_minus: float,
    t_max: int,
    claimed_decision: Optional[str] = None,
) -> Dict[str, Any]:
    """Eq. (3) interactive verification stopping rule with strict t < T_max for ACCEPT."""
    if not scores or lam_plus <= lam_minus or t_max < 1:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Invalid stopping rule parameter."}

    stop_t = min(len(scores), t_max)
    decision = "CONTINUE"
    naive_decision = "CONTINUE"

    for idx in range(min(len(scores), t_max)):
        t = idx + 1
        v_t = scores[idx]
        if naive_decision == "CONTINUE":
            if v_t >= lam_plus:
                naive_decision = "ACCEPT"
            elif v_t <= lam_minus or t == t_max:
                naive_decision = "REJECT"
        if v_t >= lam_plus and t < t_max:
            decision = "ACCEPT"
            stop_t = t
            break
        if v_t <= lam_minus or t == t_max:
            decision = "REJECT"
            stop_t = t
            break

    flags: List[str] = []
    status = "PASS"
    if claimed_decision is not None and claimed_decision.strip().upper() != decision:
        status = "FAIL_STOPPING_DECISION_MISMATCH"
        if stop_t == t_max and decision == "REJECT" and naive_decision == "ACCEPT":
            flags.append("TRAP_HORIZON_ACCEPT_VIOLATES_STRICT_T_LT_TMAX")
        else:
            flags.append("CLAIMED_DECISION_WRONG")

    return {
        "status": status,
        "stop_round": stop_t,
        "decision": decision,
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# Unified Wave 149 Dispatcher
# ---------------------------------------------------------------------------

def run_wave149_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch any subset of Wave 149 guards from a structured dict payload."""
    results: Dict[str, Any] = {}
    if "fillet_weld" in payload:
        results["fillet_weld"] = aisc360_22_fillet_weld_guard(**payload["fillet_weld"])
    if "block_shear" in payload:
        results["block_shear"] = aisc360_22_block_shear_guard(**payload["block_shear"])
    if "voltage_drop" in payload:
        results["voltage_drop"] = iec60364_voltage_drop_guard(**payload["voltage_drop"])
    if "adiabatic_cable" in payload:
        results["adiabatic_cable"] = iec60364_adiabatic_cable_guard(**payload["adiabatic_cable"])
    if "rltt_cal" in payload:
        results["rltt_cal"] = rltt_kl_calibration_guard(**payload["rltt_cal"])
    if "rltt_stop" in payload:
        results["rltt_stop"] = rltt_interactive_stopping_guard(**payload["rltt_stop"])
    return results


# ---------------------------------------------------------------------------
# 12 Deterministic Unit Selftests
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    passed = 0
    total = 12

    # Test 1: AISC 360-22 E70XX 5/16" fillet weld (0 deg, 45 deg, 90 deg) + 0.707 & sin^1.5 traps
    t1_0 = aisc360_22_fillet_weld_guard(70.0, 0.3125, 1.0, theta_deg=0.0, claimed_phi_rn_kip=6.9595)
    assert t1_0["status"] == "PASS" and abs(t1_0["phi_rn_kip"] - 6.9595) < 1e-3
    t1_90 = aisc360_22_fillet_weld_guard(70.0, 0.3125, 1.0, theta_deg=90.0, claimed_phi_rn_kip=10.4393)
    assert t1_90["status"] == "PASS" and abs(t1_90["k_ds"] - 1.5000) < 1e-6
    t1_throat = aisc360_22_fillet_weld_guard(70.0, 0.3125, 1.0, theta_deg=0.0, claimed_phi_rn_kip=9.8438)
    assert "TRAP_OMITTED_0_707_THROAT_FACTOR" in t1_throat["flags"]
    t1_sin = aisc360_22_fillet_weld_guard(70.0, 0.3125, 1.0, theta_deg=45.0, claimed_phi_rn_kip=9.4201)
    assert "TRAP_USED_SIN_INSTEAD_OF_SIN_1_5" in t1_sin["flags"]
    passed += 1

    # Test 2: AISC 360-22 long-weld beta reduction (l/w=160 & 320) + base metal governing check
    t2_160 = aisc360_22_fillet_weld_guard(70.0, 0.3125, 50.0, claimed_phi_rn_kip=306.2194)
    assert t2_160["status"] == "PASS" and abs(t2_160["beta"] - 0.8800) < 1e-6
    t2_trap = aisc360_22_fillet_weld_guard(70.0, 0.3125, 50.0, claimed_phi_rn_kip=347.9766)
    assert "TRAP_OMITTED_LONG_WELD_BETA" in t2_trap["flags"]
    t2_bm = aisc360_22_fillet_weld_guard(70.0, 0.3125, 1.0, num_welds=2, plate_t_in=0.375, plate_fy_ksi=36.0, plate_fu_ksi=58.0)
    assert t2_bm["base_metal_governs"] and abs(t2_bm["phi_rn_gov_kip"] - 8.1000) < 1e-4
    passed += 1

    # Test 3: AISC 360-22 Block Shear Case 2A (shear rupture governs, A992) + nominal d_b trap
    t3 = aisc360_22_block_shear_guard(
        fy_ksi=50.0, fu_ksi=65.0, thickness_in=0.300, shear_len_in=10.5, tension_len_in=1.5,
        bolt_dia_in=0.75, n_holes_shear=3.5, n_holes_tension=0.5, u_bs=1.0, claimed_phi_rn_kip=80.8031,
    )
    assert t3["status"] == "PASS" and not t3["shear_yield_governs"] and abs(t3["phi_rn_kip"] - 80.8031) < 1e-3
    t3_trap = aisc360_22_block_shear_guard(
        fy_ksi=50.0, fu_ksi=65.0, thickness_in=0.300, shear_len_in=10.5, tension_len_in=1.5,
        bolt_dia_in=0.75, n_holes_shear=3.5, n_holes_tension=0.5, u_bs=1.0, claimed_phi_rn_kip=85.5562,
    )
    assert "TRAP_USED_NOMINAL_DB_NO_HOLE_DEDUCTION" in t3_trap["flags"]
    passed += 1

    # Test 4: AISC 360-22 Block Shear Case 2B (shear yield cap governs, A36) + Case 3 (U_bs=0.5)
    t4_cap = aisc360_22_block_shear_guard(
        fy_ksi=36.0, fu_ksi=58.0, thickness_in=0.375, shear_len_in=9.5, tension_len_in=3.0,
        bolt_dia_in=0.75, n_holes_shear=2.5, n_holes_tension=1.0, n_shear_planes=2, u_bs=1.0,
        claimed_phi_rn_kip=150.0891,
    )
    assert t4_cap["status"] == "PASS" and t4_cap["shear_yield_governs"]
    t4_cap_trap = aisc360_22_block_shear_guard(
        fy_ksi=36.0, fu_ksi=58.0, thickness_in=0.375, shear_len_in=9.5, tension_len_in=3.0,
        bolt_dia_in=0.75, n_holes_shear=2.5, n_holes_tension=1.0, n_shear_planes=2, u_bs=1.0,
        claimed_phi_rn_kip=177.8062,
    )
    assert "TRAP_OMITTED_SHEAR_YIELD_CAP" in t4_cap_trap["flags"]
    t4_ubs = aisc360_22_block_shear_guard(
        fy_ksi=50.0, fu_ksi=65.0, thickness_in=0.300, shear_len_in=4.5, tension_len_in=4.5,
        bolt_dia_in=0.75, n_holes_shear=1.5, n_holes_tension=1.5, u_bs=0.5, claimed_phi_rn_kip=74.5875,
    )
    assert "TRAP_USED_UBS_1_0_ON_NONUNIFORM" in t4_ubs["flags"] and abs(t4_ubs["phi_rn_kip"] - 51.2789) < 1e-3
    passed += 1

    # Test 5: IEC 60364-5-52 BM1 (400V 3-phase 250A 120m 95mm^2 Cu XLPE) PASS power / FAIL lighting
    t5_pwr = iec60364_voltage_drop_guard(
        u_n_v=400.0, i_load_a=250.0, length_m=120.0, r20_ohm_km=0.193, x_ohm_km=0.080,
        cos_phi=0.85, temp_c=90.0, circuit_type="other", claimed_du_v=13.0591,
    )
    assert t5_pwr["status"] == "PASS" and abs(t5_pwr["du_pct"] - 3.2648) < 1e-3
    t5_lgt = iec60364_voltage_drop_guard(
        u_n_v=400.0, i_load_a=250.0, length_m=120.0, r20_ohm_km=0.193, x_ohm_km=0.080,
        cos_phi=0.85, temp_c=90.0, circuit_type="lighting",
    )
    assert t5_lgt["status"] == "FAIL_VDROP_LIMIT_EXCEEDED" and abs(t5_lgt["limit_pct"] - 3.10) < 1e-6
    passed += 1

    # Test 6: IEC 60364-5-52 voltage drop traps (b=2 on 3-phase, omitted X*sin(phi), R_20)
    t6_b2 = iec60364_voltage_drop_guard(400.0, 250.0, 120.0, 0.193, 0.080, 0.85, 90.0, claimed_du_v=15.0794)
    assert "TRAP_USED_B2_ON_3PHASE" in t6_b2["flags"]
    t6_nox = iec60364_voltage_drop_guard(400.0, 250.0, 120.0, 0.193, 0.080, 0.85, 90.0, claimed_du_v=10.8693)
    assert "TRAP_OMITTED_REACTIVE_X_SIN_PHI" in t6_nox["flags"]
    t6_r20 = iec60364_voltage_drop_guard(400.0, 250.0, 120.0, 0.193, 0.080, 0.85, 90.0, claimed_du_v=10.7141)
    assert "TRAP_USED_R20_INSTEAD_OF_RT" in t6_r20["flags"]
    passed += 1

    # Test 7: IEC 60364-4-43 BM2 adiabatic cable withstand (25 kA, 0.25 s: Cu XLPE 95mm^2 PASS vs Cu PVC 95mm^2 FAIL)
    t7_xlpe = iec60364_adiabatic_cable_guard(25000.0, 0.25, "cu", "xlpe", selected_s_mm2=95.0, claimed_s_min_mm2=87.4126)
    assert t7_xlpe["status"] == "PASS" and abs(t7_xlpe["s_min_mm2"] - 87.4126) < 1e-3
    t7_pvc_fail = iec60364_adiabatic_cable_guard(25000.0, 0.25, "cu", "pvc", selected_s_mm2=95.0)
    assert t7_pvc_fail["status"] == "FAIL_CABLE_THERMAL_UNDERSIZE" and abs(t7_pvc_fail["s_min_mm2"] - 108.6957) < 1e-3
    passed += 1

    # Test 8: IEC 60364-4-43 adiabatic traps (forgot sqrt(t) & mixed k=143 on Cu PVC)
    t8_sqrt = iec60364_adiabatic_cable_guard(25000.0, 0.25, "cu", "xlpe", claimed_s_min_mm2=43.7063)
    assert "TRAP_FORGOT_SQRT_T" in t8_sqrt["flags"]
    t8_k = iec60364_adiabatic_cable_guard(25000.0, 0.25, "cu", "pvc", claimed_s_min_mm2=87.4126)
    assert "TRAP_MIXED_XLPE_PVC_K_FACTOR" in t8_k["flags"]
    passed += 1

    # Test 9: RLTT (arXiv:2612.40035) Table 1 alpha_tilde* roots + PASS case (n=400, k=20)
    t9 = rltt_kl_calibration_guard(n_cal=400, k_errors=20, alpha=0.15, delta=0.10, rho=0.02)
    assert t9["status"] == "PASS_RLTT_CERTIFIED"
    assert abs(t9["alpha_tilde"] - 0.088197) < 1e-5
    assert abs(t9["p_rltt"] - 7.337859e-3) < 1e-5 and abs(t9["q_worst_case"] - 0.099119) < 1e-4
    passed += 1

    # Test 10: RLTT Trap 1 — Naive LTT blindness (n=400, k=44: LTT certifies, RLTT rejects)
    t10 = rltt_kl_calibration_guard(n_cal=400, k_errors=44, alpha=0.15, delta=0.10, rho=0.02)
    assert t10["status"] == "FAIL_NAIVE_LTT_BLINDNESS_REJECTED" and t10["ltt_certifies"] and not t10["rltt_certifies"]
    assert abs(t10["q_worst_case"] - 0.177394) < 1e-4 and "TRAP_LTT_FALSE_CERTIFY_UNDER_KL_SHIFT" in t10["flags"]
    passed += 1

    # Test 11: RLTT finite-sample boundary (n=400, k=28: q_worst<=0.15 but p_rltt=0.4145 > 0.10 -> REJECT)
    t11 = rltt_kl_calibration_guard(n_cal=400, k_errors=28, alpha=0.15, delta=0.10, rho=0.02)
    assert t11["status"] == "FAIL_NAIVE_LTT_BLINDNESS_REJECTED" and t11["q_worst_case"] < 0.15
    assert abs(t11["p_rltt"] - 0.414466) < 1e-4
    passed += 1

    # Test 12: RLTT Eq. (3) interactive stopping horizon trap (t=4 ACCEPT vs t=5 REJECT) + dispatcher smoke test
    t12_ok = rltt_interactive_stopping_guard([0.50, 0.55, 0.60, 0.92, 0.92], 0.85, 0.25, t_max=5, claimed_decision="ACCEPT")
    assert t12_ok["status"] == "PASS" and t12_ok["stop_round"] == 4
    t12_trap = rltt_interactive_stopping_guard([0.50, 0.55, 0.60, 0.70, 0.92], 0.85, 0.25, t_max=5, claimed_decision="ACCEPT")
    assert t12_trap["status"] == "FAIL_STOPPING_DECISION_MISMATCH" and "TRAP_HORIZON_ACCEPT_VIOLATES_STRICT_T_LT_TMAX" in t12_trap["flags"]
    disp = run_wave149_guards({
        "fillet_weld": {"f_exx_ksi": 70.0, "leg_w_in": 0.3125, "length_l_in": 1.0},
        "adiabatic_cable": {"i_sc_a": 25000.0, "t_clear_s": 0.25, "selected_s_mm2": 95.0},
        "rltt_cal": {"n_cal": 400, "k_errors": 20, "alpha": 0.15, "delta": 0.10, "rho": 0.02},
    })
    assert len(disp) == 3 and disp["rltt_cal"]["status"] == "PASS_RLTT_CERTIFIED"
    passed += 1

    print(f"wave149_aisc_iec_rltt_v10_136 selftests: {passed}/{total} PASS")


if __name__ == "__main__":
    _run_selftests()
