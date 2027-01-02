"""APEX-HERMES v10.79 (Wave 92):
1. Transient Heat Conduction: Biot Number Bi = h*L_c/k_s (L_c = V/A_s: wall L, cyl r/2, sphere r/3, cube s/6),
   Lumped Capacitance Validity (Bi < 0.1) & Exact Transient Temperature T(t).
2. Critical Radius of Insulation (Cylinder r_cr = k_ins/h, Sphere r_cr = 2*k_ins/h), Radial R_tot, Break-Even r_be,
   and Surface Condensation Dew-Point Check (Alduchov & Eskridge 1996 Magnus-Tetens, liquid & ice frost-point).
3. ANSI/AISC 360-22 Chapter F (§F2, Eq. F1-1, F2-1..F2-8a) Flexural Lateral-Torsional Buckling (LTB) of Doubly
   Symmetric Compact I-Shaped Members: L_p, L_r, C_b, Zone 1/2/3 M_n, M_n <= M_p Cap, and Zone 3 St. Venant F_cr.
4. CES (arXiv:2610.25212v1, KAIST) Calibration-Free Dual E-Process Test-Time Stopping with Causal EMA,
   aGRAPA Predictable Betting, and Deterministic Physics Gate Veto.

Zero external dependencies (pure Python stdlib). Deterministic, audit-grade physics guards.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. Transient Heat Conduction: Biot Number & Lumped Capacitance
# ---------------------------------------------------------------------------

def characteristic_length_lc(spec: Dict[str, Any]) -> float:
    """Compute exact L_c = V / A_s for standard geometries."""
    geom = str(spec.get("geometry", "")).lower().strip()
    if geom in ("plane_wall", "wall", "slab"):
        if "half_thickness_m" in spec:
            return float(spec["half_thickness_m"])
        if "total_thickness_m" in spec:
            return 0.5 * float(spec["total_thickness_m"])
    if geom in ("cylinder", "long_cylinder", "rod", "wire"):
        if "radius_m" in spec:
            return 0.5 * float(spec["radius_m"])
        if "diameter_m" in spec:
            return 0.25 * float(spec["diameter_m"])
    if geom in ("sphere", "ball"):
        if "radius_m" in spec:
            return float(spec["radius_m"]) / 3.0
        if "diameter_m" in spec:
            return float(spec["diameter_m"]) / 6.0
    if geom == "cube":
        if "side_m" in spec:
            return float(spec["side_m"]) / 6.0
    if "volume_m3" in spec and "area_m2" in spec:
        return float(spec["volume_m3"]) / max(float(spec["area_m2"]), 1e-18)
    raise ValueError(f"Unsupported or incomplete geometry spec for L_c: {spec}")


def check_biot_lumped_capacitance(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 1: Exact L_c = V/A_s, Bi = h*L_c/k_s < 0.1 validity, and transient T(t)."""
    errors: List[Dict[str, Any]] = []
    h = float(spec["h_W_m2K"])
    k_s = float(spec["k_s_W_mK"])
    rel_tol = float(spec.get("rel_tol", 0.02))

    L_c = characteristic_length_lc(spec)
    Bi = h * L_c / max(k_s, 1e-18)
    lumped_valid = Bi < 0.1

    if spec.get("claimed_Lc_m") is not None:
        c_lc = float(spec["claimed_Lc_m"])
        if abs(c_lc - L_c) / max(L_c, 1e-12) > rel_tol:
            errors.append({
                "code": "WAVE92_BIOT_LUMPED_CAPACITANCE_FAIL",
                "detail": (
                    f"Characteristic length L_c=V/A_s mismatch: claimed={c_lc:.6f} m vs exact={L_c:.6f} m "
                    f"(geometry={spec.get('geometry')}; reminder: plane_wall=L, cylinder=r/2, sphere=r/3, cube=s/6)."
                ),
            })

    if spec.get("claimed_Bi") is not None:
        c_bi = float(spec["claimed_Bi"])
        if abs(c_bi - Bi) / max(Bi, 1e-12) > rel_tol:
            errors.append({
                "code": "WAVE92_BIOT_LUMPED_CAPACITANCE_FAIL",
                "detail": (
                    f"Biot number Bi=h*L_c/k_s mismatch: claimed={c_bi:.4f} vs exact={Bi:.4f} "
                    f"(L_c={L_c:.6f} m, h={h}, k_s={k_s})."
                ),
            })

    if spec.get("claimed_lumped_valid") is not None:
        c_val = bool(spec["claimed_lumped_valid"])
        if c_val != lumped_valid:
            errors.append({
                "code": "WAVE92_BIOT_LUMPED_CAPACITANCE_FAIL",
                "detail": (
                    f"Lumped-capacitance validity misclassified: claimed={c_val} vs exact={lumped_valid} "
                    f"(exact Bi={Bi:.4f}, threshold Bi < 0.1)."
                ),
            })

    T_t: Optional[float] = None
    Fo: Optional[float] = None
    tau_s: Optional[float] = None
    if all(k in spec for k in ("rho_kg_m3", "cp_J_kgK", "T_i_C", "T_inf_C", "t_s")):
        rho = float(spec["rho_kg_m3"])
        cp = float(spec["cp_J_kgK"])
        T_i = float(spec["T_i_C"])
        T_inf = float(spec["T_inf_C"])
        t_s = float(spec["t_s"])
        alpha = k_s / max(rho * cp, 1e-18)
        Fo = alpha * t_s / max(L_c ** 2, 1e-18)
        tau_s = rho * cp * L_c / max(h, 1e-18)
        theta = math.exp(-Bi * Fo)
        T_t = T_inf + (T_i - T_inf) * theta
        if spec.get("claimed_T_t_C") is not None:
            c_T = float(spec["claimed_T_t_C"])
            if abs(c_T - T_t) > max(1.0, rel_tol * abs(T_i - T_inf)):
                errors.append({
                    "code": "WAVE92_BIOT_LUMPED_CAPACITANCE_FAIL",
                    "detail": (
                        f"Transient lumped temperature T({t_s}s) mismatch: claimed={c_T:.2f} C vs exact={T_t:.2f} C "
                        f"(Bi={Bi:.4f}, Fo={Fo:.4f}, tau={tau_s:.2f} s)."
                    ),
                })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {
            "L_c_m": L_c,
            "Bi": Bi,
            "lumped_valid": lumped_valid,
            "Fo": Fo,
            "tau_s": tau_s,
            "T_t_C": T_t,
        },
    }


# ---------------------------------------------------------------------------
# 2. Critical Radius of Insulation & Radial Heat Transfer
# ---------------------------------------------------------------------------

def check_critical_insulation_radius(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 2: Critical radius r_cr (cyl k_ins/h, sph 2*k_ins/h) & heat-loss increase trap."""
    errors: List[Dict[str, Any]] = []
    geom = str(spec.get("geometry", "cylinder")).lower().strip()
    k_ins = float(spec["k_ins_W_mK"])
    h = float(spec["h_W_m2K"])
    r1 = float(spec["r1_m"])
    r2 = float(spec.get("r2_m", r1))
    T1 = float(spec.get("T1_C", 5.0))
    T_inf = float(spec.get("T_inf_C", 25.0))
    rel_tol = float(spec.get("rel_tol", 0.02))

    if geom in ("cylinder", "pipe", "wire"):
        r_cr = k_ins / max(h, 1e-18)
        R_bare = 1.0 / (2.0 * math.pi * r1 * h)
        R_cond = math.log(r2 / r1) / (2.0 * math.pi * k_ins) if r2 > r1 else 0.0
        R_conv = 1.0 / (2.0 * math.pi * r2 * h)
    elif geom == "sphere":
        r_cr = 2.0 * k_ins / max(h, 1e-18)
        R_bare = 1.0 / (4.0 * math.pi * (r1 ** 2) * h)
        R_cond = (1.0 / r1 - 1.0 / r2) / (4.0 * math.pi * k_ins) if r2 > r1 else 0.0
        R_conv = 1.0 / (4.0 * math.pi * (r2 ** 2) * h)
    else:
        raise ValueError(f"Unsupported geometry for critical radius: {geom}")

    R_tot = R_cond + R_conv
    dT = abs(T1 - T_inf)
    Q_bare = dT / R_bare
    Q_ins = dT / R_tot
    pct_change = 100.0 * (Q_ins - Q_bare) / max(Q_bare, 1e-18)
    heat_increased = Q_ins > Q_bare + 1e-9
    # Outer surface temperature (signed direction from T_inf toward T1)
    T_surf = T_inf + (T1 - T_inf) * (R_conv / R_tot)

    if spec.get("claimed_r_cr_m") is not None:
        c_rcr = float(spec["claimed_r_cr_m"])
        if abs(c_rcr - r_cr) / max(r_cr, 1e-12) > rel_tol:
            errors.append({
                "code": "WAVE92_CRITICAL_INSULATION_RADIUS_FAIL",
                "detail": (
                    f"Critical radius r_cr mismatch ({geom}): claimed={c_rcr:.6f} m vs exact={r_cr:.6f} m "
                    f"(cylinder=k_ins/h, sphere=2*k_ins/h)."
                ),
            })

    if spec.get("claimed_Q_ins") is not None:
        c_q = float(spec["claimed_Q_ins"])
        if abs(c_q - Q_ins) / max(Q_ins, 1e-12) > rel_tol:
            errors.append({
                "code": "WAVE92_CRITICAL_INSULATION_RADIUS_FAIL",
                "detail": (
                    f"Insulated heat transfer rate mismatch: claimed={c_q:.4f} vs exact={Q_ins:.4f} "
                    f"(bare={Q_bare:.4f}, delta={pct_change:+.2f}%)."
                ),
            })

    if spec.get("claimed_insulation_reduces_heat_transfer") is not None:
        c_red = bool(spec["claimed_insulation_reduces_heat_transfer"])
        if c_red and heat_increased:
            errors.append({
                "code": "WAVE92_CRITICAL_INSULATION_RADIUS_FAIL",
                "detail": (
                    f"Critical-radius trap: claimed insulation reduces heat transfer, but r1={r1*1000:.2f} mm "
                    f"< r_cr={r_cr*1000:.2f} mm and r2={r2*1000:.2f} mm INCREASES heat transfer by {pct_change:+.2f}% "
                    f"({Q_bare:.3f} -> {Q_ins:.3f})."
                ),
            })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {
            "r_cr_m": r_cr,
            "R_bare": R_bare,
            "R_cond": R_cond,
            "R_conv": R_conv,
            "R_tot": R_tot,
            "Q_bare": Q_bare,
            "Q_ins": Q_ins,
            "pct_change_vs_bare": pct_change,
            "T_surf_C": T_surf,
        },
    }


# ---------------------------------------------------------------------------
# 3. Surface Condensation & Alduchov-Eskridge (1996) Dew-Point Check
# ---------------------------------------------------------------------------

def magnus_dewpoint_c(T_air_C: float, RH_pct: float) -> float:
    """Alduchov & Eskridge (1996) Magnus-Tetens dew point (liquid >=0 C, ice frost-point <0 C)."""
    if RH_pct <= 0.0 or RH_pct > 100.0:
        raise ValueError(f"RH_pct must be in (0, 100], got {RH_pct}")
    if T_air_C >= 0.0:
        a, b = 17.625, 243.04
    else:
        a, b = 22.587, 273.86
    gamma = (a * T_air_C) / (b + T_air_C) + math.log(RH_pct / 100.0)
    return (b * gamma) / (a - gamma)


def check_dewpoint_condensation(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 3: Magnus-Tetens dew point T_dp & surface condensation gate (T_surf <= T_dp)."""
    errors: List[Dict[str, Any]] = []
    T_air = float(spec["T_air_C"])
    RH_pct = float(spec["RH_pct"])
    T_surf = float(spec["T_surf_C"])
    tol_C = float(spec.get("tol_C", 0.5))

    if RH_pct <= 1.0 and spec.get("rh_unit_ambiguous_guard", True):
        errors.append({
            "code": "WAVE92_DEWPOINT_CONDENSATION_FAIL",
            "detail": (
                f"Fractional RH={RH_pct} passed where percentage (0..100%) is required for ln(RH/100)."
            ),
        })
        return {"passed": False, "blocking_errors": errors, "metrics": {}}

    T_dp = magnus_dewpoint_c(T_air, RH_pct)
    condensation = T_surf <= T_dp

    if spec.get("claimed_T_dp_C") is not None:
        c_dp = float(spec["claimed_T_dp_C"])
        if abs(c_dp - T_dp) > tol_C:
            errors.append({
                "code": "WAVE92_DEWPOINT_CONDENSATION_FAIL",
                "detail": (
                    f"Dew-point T_dp mismatch: claimed={c_dp:.2f} C vs exact={T_dp:.2f} C "
                    f"(T_air={T_air:.2f} C, RH={RH_pct:.1f}%)."
                ),
            })

    if spec.get("claimed_condensation") is not None:
        c_cond = bool(spec["claimed_condensation"])
        if c_cond != condensation:
            errors.append({
                "code": "WAVE92_DEWPOINT_CONDENSATION_FAIL",
                "detail": (
                    f"Surface condensation misclassified: claimed={c_cond} vs exact={condensation} "
                    f"(T_surf={T_surf:.2f} C vs T_dp={T_dp:.2f} C)."
                ),
            })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {"T_dp_C": T_dp, "T_surf_C": T_surf, "condensation": condensation},
    }


# ---------------------------------------------------------------------------
# 4-5. ANSI/AISC 360-22 Chapter F (§F2) Flexural LTB Guards
# ---------------------------------------------------------------------------

def aisc360_22_cb(M_max: float, M_A: float, M_B: float, M_C: float, is_cantilever: bool = False) -> float:
    """ANSI/AISC 360-22 Eq. (F1-1) moment gradient factor C_b (1.0 for unbraced cantilevers)."""
    if is_cantilever:
        return 1.0
    denom = 2.5 * abs(M_max) + 3.0 * abs(M_A) + 4.0 * abs(M_B) + 3.0 * abs(M_C)
    return 12.5 * abs(M_max) / max(denom, 1e-18)


def aisc360_22_f2_exact(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Compute exact ANSI/AISC 360-22 §F2 L_p, L_r, C_b, Zone, F_cr, M_n (kip-ft), phi*M_n."""
    Fy = float(spec["Fy_ksi"])
    E = float(spec.get("E_ksi", 29000.0))
    Zx = float(spec["Zx_in3"])
    Sx = float(spec["Sx_in3"])
    ry = float(spec["ry_in"])
    rts = float(spec["rts_in"])
    J = float(spec["J_in4"])
    ho = float(spec["ho_in"])
    c = float(spec.get("c", 1.0))
    Lb_in = float(spec["Lb_ft"]) * 12.0 if "Lb_ft" in spec else float(spec["Lb_in"])
    is_cantilever = bool(spec.get("is_cantilever", False))

    if is_cantilever:
        Cb = 1.0
    elif all(k in spec for k in ("M_max", "M_A", "M_B", "M_C")):
        Cb = aisc360_22_cb(float(spec["M_max"]), float(spec["M_A"]), float(spec["M_B"]), float(spec["M_C"]))
    else:
        Cb = float(spec.get("Cb", 1.0))

    Mp_kip_in = Fy * Zx
    Lp_in = 1.76 * ry * math.sqrt(E / Fy)
    jc_sxh = (J * c) / (Sx * ho)
    Lr_in = 1.95 * rts * (E / (0.7 * Fy)) * math.sqrt(
        jc_sxh + math.sqrt(jc_sxh ** 2 + 6.76 * ((0.7 * Fy / E) ** 2))
    )

    Fcr_ksi: Optional[float] = None
    if Lb_in <= Lp_in:
        zone = 1
        Mn_uncapped_kip_in = Mp_kip_in
        Mn_kip_in = Mp_kip_in
    elif Lb_in <= Lr_in:
        zone = 2
        Mn_base = Mp_kip_in - (Mp_kip_in - 0.7 * Fy * Sx) * ((Lb_in - Lp_in) / (Lr_in - Lp_in))
        Mn_uncapped_kip_in = Cb * Mn_base
        Mn_kip_in = min(Mp_kip_in, Mn_uncapped_kip_in)
    else:
        zone = 3
        slend = Lb_in / rts
        Fcr_ksi = (Cb * (math.pi ** 2) * E / (slend ** 2)) * math.sqrt(1.0 + 0.078 * jc_sxh * (slend ** 2))
        Mn_uncapped_kip_in = Fcr_ksi * Sx
        Mn_kip_in = min(Mp_kip_in, Mn_uncapped_kip_in)

    return {
        "zone": zone,
        "Cb": Cb,
        "Lp_ft": Lp_in / 12.0,
        "Lr_ft": Lr_in / 12.0,
        "Mp_kip_ft": Mp_kip_in / 12.0,
        "Mn_uncapped_kip_ft": Mn_uncapped_kip_in / 12.0,
        "Mn_kip_ft": Mn_kip_in / 12.0,
        "phi_Mn_kip_ft": 0.90 * Mn_kip_in / 12.0,
        "Fcr_ksi": Fcr_ksi,
    }


def check_aisc_f2_ltb_zone2_cb_cap(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 4: AISC 360-22 §F2 LTB Zone 1/2 M_n <= M_p cap, F_y*Z_x plastic moment, & Eq. F1-1 C_b."""
    errors: List[Dict[str, Any]] = []
    rel_tol = float(spec.get("rel_tol", 0.02))
    res = aisc360_22_f2_exact(spec)

    if spec.get("claimed_Mn_kip_ft") is not None:
        c_mn = float(spec["claimed_Mn_kip_ft"])
        if c_mn > res["Mp_kip_ft"] * (1.0 + 1e-4):
            errors.append({
                "code": "WAVE92_AISC_F2_LTB_CB_MP_CAP_FAIL",
                "detail": (
                    f"AISC 360-22 §F2.2 M_n <= M_p cap violated: claimed M_n={c_mn:.2f} kip-ft > "
                    f"M_p=F_y*Z_x={res['Mp_kip_ft']:.2f} kip-ft (unconservative +{100.0*(c_mn-res['Mp_kip_ft'])/res['Mp_kip_ft']:.2f}%)."
                ),
            })
        elif abs(c_mn - res["Mn_kip_ft"]) / max(res["Mn_kip_ft"], 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE92_AISC_F2_LTB_CB_MP_CAP_FAIL",
                "detail": (
                    f"AISC 360-22 §F2 M_n mismatch (Zone {res['zone']}, C_b={res['Cb']:.3f}): "
                    f"claimed={c_mn:.2f} kip-ft vs exact={res['Mn_kip_ft']:.2f} kip-ft "
                    f"(rel_err={100.0*(c_mn-res['Mn_kip_ft'])/res['Mn_kip_ft']:+.2f}%, L_p={res['Lp_ft']:.2f} ft, L_r={res['Lr_ft']:.2f} ft)."
                ),
            })

    if spec.get("claimed_Cb") is not None:
        c_cb = float(spec["claimed_Cb"])
        if abs(c_cb - res["Cb"]) / max(res["Cb"], 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE92_AISC_F2_LTB_CB_MP_CAP_FAIL",
                "detail": f"AISC Eq. F1-1 C_b mismatch: claimed={c_cb:.3f} vs exact={res['Cb']:.3f}.",
            })

    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": res}


def check_aisc_f2_ltb_zone3_fcr(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 5: AISC 360-22 §F2.2 Zone 3 elastic LTB F_cr (Eq. F2-4 St. Venant torsion) & cantilever C_b=1.0."""
    errors: List[Dict[str, Any]] = []
    rel_tol = float(spec.get("rel_tol", 0.02))
    res = aisc360_22_f2_exact(spec)

    if bool(spec.get("is_cantilever", False)) and spec.get("claimed_Cb") is not None:
        if float(spec["claimed_Cb"]) > 1.0 + 1e-6:
            errors.append({
                "code": "WAVE92_AISC_F2_LTB_ZONE3_FCR_FAIL",
                "detail": f"Unbraced cantilever must use C_b=1.0 (claimed C_b={float(spec['claimed_Cb']):.3f}).",
            })

    if spec.get("claimed_Fcr_ksi") is not None and res["Fcr_ksi"] is not None:
        c_fcr = float(spec["claimed_Fcr_ksi"])
        if abs(c_fcr - res["Fcr_ksi"]) / max(res["Fcr_ksi"], 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE92_AISC_F2_LTB_ZONE3_FCR_FAIL",
                "detail": (
                    f"AISC Eq. F2-4 Zone 3 F_cr mismatch: claimed={c_fcr:.3f} ksi vs exact={res['Fcr_ksi']:.3f} ksi "
                    f"(verify 0.078*(J*c/(S_x*h_o))*(L_b/r_ts)^2 St. Venant term)."
                ),
            })

    if spec.get("claimed_Mn_kip_ft") is not None:
        c_mn = float(spec["claimed_Mn_kip_ft"])
        if abs(c_mn - res["Mn_kip_ft"]) / max(res["Mn_kip_ft"], 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE92_AISC_F2_LTB_ZONE3_FCR_FAIL",
                "detail": (
                    f"AISC Zone 3 M_n=min(M_p, F_cr*S_x) mismatch: claimed={c_mn:.2f} kip-ft vs exact={res['Mn_kip_ft']:.2f} kip-ft."
                ),
            })

    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": res}


# ---------------------------------------------------------------------------
# 6. CES (arXiv:2610.25212v1, KAIST) Calibration-Free Dual E-Process Stopping
# ---------------------------------------------------------------------------

def evaluate_ces_dual_eprocess(
    scores: Sequence[float],
    alpha_pos: float = 0.05,
    alpha_neg: float = 0.05,
    tau_pos: float = 0.72,
    tau_neg: float = 0.45,
    sigma_pos: float = 0.25,
    sigma_neg: float = 0.25,
    beta_fast: float = 0.30,
    beta_slow: float = 0.05,
    lambda_max: float = 0.50,
    eps: float = 1e-3,
    deterministic_gates_passed: bool = True,
) -> Dict[str, Any]:
    """Run causal dual e-process (commit E^+ vs abstain E^-) with predictable aGRAPA betting."""
    E_pos = 1.0
    E_neg = 1.0
    s_bar = 0.5
    e_slow = 0.5
    sum_phi_pos = 0.0
    sum_phi2_pos = 0.0
    sum_phi_neg = 0.0
    sum_phi2_neg = 0.0
    stop_step: Optional[int] = None
    recommended_action = "continue"

    thresh_pos = 1.0 / max(alpha_pos, 1e-9)
    thresh_neg = 1.0 / max(alpha_neg, 1e-9)

    for idx, raw_s in enumerate(scores, start=1):
        s_t = max(0.0, min(1.0, float(raw_s)))
        s_bar = s_t if idx == 1 else (beta_fast * s_t + (1.0 - beta_fast) * s_bar)
        e_slow = s_t if idx == 1 else (beta_slow * s_t + (1.0 - beta_slow) * e_slow)

        # Predictable aGRAPA bets computed strictly from history < idx
        lam_pos = max(0.0, min(lambda_max, sum_phi_pos / (sum_phi2_pos + eps)))
        lam_neg = max(0.0, min(lambda_max, sum_phi_neg / (sum_phi2_neg + eps)))

        phi_pos = max(-1.0, min(1.0, (s_bar - tau_pos) / max(sigma_pos, 1e-6)))
        phi_neg = max(-1.0, min(1.0, (tau_neg - s_bar) / max(sigma_neg, 1e-6)))

        E_pos *= max(1e-9, 1.0 + lam_pos * phi_pos)
        E_neg *= max(1e-9, 1.0 + lam_neg * phi_neg)

        sum_phi_pos += phi_pos
        sum_phi2_pos += phi_pos * phi_pos
        sum_phi_neg += phi_neg
        sum_phi2_neg += phi_neg * phi_neg

        if stop_step is None:
            if E_neg >= thresh_neg:
                stop_step = idx
                recommended_action = "abstain_or_reroute"
            elif E_pos >= thresh_pos and deterministic_gates_passed:
                stop_step = idx
                recommended_action = "commit"

    if not deterministic_gates_passed and recommended_action == "commit":
        recommended_action = "repair_blocked_by_physics"

    return {
        "E_pos": E_pos,
        "E_neg": E_neg,
        "thresh_pos": thresh_pos,
        "thresh_neg": thresh_neg,
        "s_bar": s_bar,
        "e_slow": e_slow,
        "stop_step": stop_step,
        "recommended_action": recommended_action,
        "deterministic_gates_passed": deterministic_gates_passed,
    }


def check_ces_eprocess_stopping(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 6: CES Dual E-Process stopping audit (blocks premature commit or ignored abstention)."""
    errors: List[Dict[str, Any]] = []
    det_ok = bool(spec.get("deterministic_gates_passed", True))
    res = evaluate_ces_dual_eprocess(
        scores=spec["scores"],
        alpha_pos=float(spec.get("alpha_pos", 0.05)),
        alpha_neg=float(spec.get("alpha_neg", 0.05)),
        tau_pos=float(spec.get("tau_pos", 0.72)),
        tau_neg=float(spec.get("tau_neg", 0.45)),
        deterministic_gates_passed=det_ok,
    )
    claimed_action = str(spec.get("claimed_action", "")).lower().strip()

    if claimed_action == "commit":
        if not det_ok:
            errors.append({
                "code": "WAVE92_CES_EPROCESS_STOP_FAIL",
                "detail": "CES commit vetoed: deterministic physics gates did NOT pass (cannot early-stop on failed physics).",
            })
        elif res["E_pos"] < res["thresh_pos"]:
            errors.append({
                "code": "WAVE92_CES_EPROCESS_STOP_FAIL",
                "detail": (
                    f"Premature CES commit: E_pos={res['E_pos']:.3f} < 1/alpha_pos={res['thresh_pos']:.1f} "
                    f"(recommended={res['recommended_action']})."
                ),
            })
    elif claimed_action == "continue" and res["E_neg"] >= res["thresh_neg"]:
        errors.append({
            "code": "WAVE92_CES_EPROCESS_STOP_FAIL",
            "detail": (
                f"CES abstention ignored: E_neg={res['E_neg']:.3f} >= 1/alpha_neg={res['thresh_neg']:.1f}; "
                "must abstain or reroute to diverse solver instead of burning tokens."
            ),
        })

    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": res}


# ---------------------------------------------------------------------------
# Unified Wave 92 Orchestrator & Repair Hint Builder
# ---------------------------------------------------------------------------

def run_wave92_biot_aiscf2_ces_guard(
    biot_spec: Optional[Dict[str, Any]] = None,
    r_cr_spec: Optional[Dict[str, Any]] = None,
    dewpoint_spec: Optional[Dict[str, Any]] = None,
    aisc_f2_zone2_spec: Optional[Dict[str, Any]] = None,
    aisc_f2_zone3_spec: Optional[Dict[str, Any]] = None,
    ces_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking: List[Dict[str, Any]] = []
    metrics: Dict[str, Any] = {}

    for key, fn, spec in [
        ("biot", check_biot_lumped_capacitance, biot_spec),
        ("r_cr", check_critical_insulation_radius, r_cr_spec),
        ("dewpoint", check_dewpoint_condensation, dewpoint_spec),
        ("aisc_f2_zone2", check_aisc_f2_ltb_zone2_cb_cap, aisc_f2_zone2_spec),
        ("aisc_f2_zone3", check_aisc_f2_ltb_zone3_fcr, aisc_f2_zone3_spec),
        ("ces", check_ces_eprocess_stopping, ces_spec),
    ]:
        if spec is not None:
            out = fn(spec)
            metrics[key] = out["metrics"]
            blocking.extend(out["blocking_errors"])

    return {"passed": len(blocking) == 0, "blocking_errors": blocking, "metrics": metrics}


def build_w92_biot_aiscf2_ces_hint(findings: Sequence[Any]) -> str:
    txt = " ".join(str(f) for f in findings)
    hints: List[str] = []
    if any(k in txt for k in ("BIOT", "LUMPED", "CRITICAL_INSULATION", "DEWPOINT", "CONDENSATION")):
        hints.append(
            "Heat Transfer: use exact L_c=V/A_s (wall=L, cyl=r/2, sphere=r/3) for Bi=h*L_c/k_s<0.1; "
            "r_cr=k_ins/h (cyl) or 2*k_ins/h (sphere); check Alduchov-Eskridge T_dp (C, RH in 0..100%) vs T_surf."
        )
    if any(k in txt for k in ("AISC_F2", "LTB", "CB_MP_CAP", "FCR")):
        hints.append(
            "AISC 360-22 §F2 LTB: M_p=F_y*Z_x (not S_x), enforce M_n <= M_p after C_b scaling, "
            "include 0.078*(J*c/(S_x*h_o))*(L_b/r_ts)^2 in Zone 3 F_cr, and set C_b=1.0 for unbraced cantilevers."
        )
    if "CES_EPROCESS" in txt:
        hints.append(
            "CES Stopping (arXiv:2610.25212v1): commit only when E_pos >= 1/alpha_pos AND all deterministic physics "
            "gates pass; reroute immediately when E_neg >= 1/alpha_neg."
        )
    return " | ".join(hints)


def run_wave92_selftest() -> Dict[str, Any]:
    # Clean benchmarks (all Python-verified against MIT OCW / AMS / AISC 360-22 / KAIST CES)
    clean = run_wave92_biot_aiscf2_ces_guard(
        biot_spec={
            "geometry": "cylinder", "diameter_m": 0.040, "h_W_m2K": 120.0, "k_s_W_mK": 15.0,
            "rho_kg_m3": 7900.0, "cp_J_kgK": 500.0, "T_i_C": 200.0, "T_inf_C": 25.0, "t_s": 180.0,
            "claimed_Lc_m": 0.010, "claimed_Bi": 0.0800, "claimed_lumped_valid": True, "claimed_T_t_C": 126.29,
        },
        r_cr_spec={
            "geometry": "cylinder", "k_ins_W_mK": 0.15, "h_W_m2K": 10.0,
            "r1_m": 0.003, "r2_m": 0.015, "T1_C": 5.0, "T_inf_C": 25.0,
            "claimed_r_cr_m": 0.015, "claimed_Q_ins": 7.224, "claimed_insulation_reduces_heat_transfer": False,
        },
        dewpoint_spec={
            "T_air_C": 25.0, "RH_pct": 65.0, "T_surf_C": 17.34,
            "claimed_T_dp_C": 17.96, "claimed_condensation": True,
        },
        aisc_f2_zone2_spec={
            "Fy_ksi": 50.0, "E_ksi": 29000.0, "Zx_in3": 144.0, "Sx_in3": 127.0,
            "ry_in": 1.77, "rts_in": 2.15, "J_in4": 1.83, "ho_in": 20.4, "Lb_ft": 10.0,
            "M_max": 100.0, "M_A": 25.0, "M_B": 50.0, "M_C": 75.0,
            "claimed_Cb": 1.667, "claimed_Mn_kip_ft": 600.00,
        },
        aisc_f2_zone3_spec={
            "Fy_ksi": 50.0, "E_ksi": 29000.0, "Zx_in3": 144.0, "Sx_in3": 127.0,
            "ry_in": 1.77, "rts_in": 2.15, "J_in4": 1.83, "ho_in": 20.4, "Lb_ft": 25.0,
            "Cb": 1.0, "claimed_Fcr_ksi": 21.164, "claimed_Mn_kip_ft": 223.99,
        },
        ces_spec={
            "scores": [0.96, 0.97, 0.98, 0.97, 0.98, 0.99, 0.98, 0.99, 0.98, 0.99],
            "deterministic_gates_passed": True, "claimed_action": "commit",
        },
    )
    assert clean["passed"], f"Clean Wave 92 failed: {clean['blocking_errors']}"

    # Sabotaged benchmarks (all 6 silent traps must be caught)
    sabotaged = run_wave92_biot_aiscf2_ces_guard(
        biot_spec={
            "geometry": "cylinder", "diameter_m": 0.040, "h_W_m2K": 120.0, "k_s_W_mK": 15.0,
            "claimed_Lc_m": 0.020, "claimed_Bi": 0.1600, "claimed_lumped_valid": False,
        },
        r_cr_spec={
            "geometry": "cylinder", "k_ins_W_mK": 0.15, "h_W_m2K": 10.0,
            "r1_m": 0.003, "r2_m": 0.015, "T1_C": 5.0, "T_inf_C": 25.0,
            "claimed_r_cr_m": 0.030, "claimed_insulation_reduces_heat_transfer": True,
        },
        dewpoint_spec={
            "T_air_C": 25.0, "RH_pct": 65.0, "T_surf_C": 17.34,
            "claimed_T_dp_C": 14.00, "claimed_condensation": False,
        },
        aisc_f2_zone2_spec={
            "Fy_ksi": 50.0, "E_ksi": 29000.0, "Zx_in3": 144.0, "Sx_in3": 127.0,
            "ry_in": 1.77, "rts_in": 2.15, "J_in4": 1.83, "ho_in": 20.4, "Lb_ft": 10.0,
            "M_max": 100.0, "M_A": 25.0, "M_B": 50.0, "M_C": 75.0,
            "claimed_Mn_kip_ft": 879.27,  # +46.55% uncapped trap!
        },
        aisc_f2_zone3_spec={
            "Fy_ksi": 50.0, "E_ksi": 29000.0, "Zx_in3": 144.0, "Sx_in3": 127.0,
            "ry_in": 1.77, "rts_in": 2.15, "J_in4": 1.83, "ho_in": 20.4, "Lb_ft": 25.0,
            "is_cantilever": True, "claimed_Cb": 1.67, "claimed_Fcr_ksi": 14.69,  # omits St. Venant torsion
        },
        ces_spec={
            "scores": [0.75, 0.74, 0.76],
            "deterministic_gates_passed": False, "claimed_action": "commit",
        },
    )
    codes = {e["code"] for e in sabotaged["blocking_errors"]}
    expected = {
        "WAVE92_BIOT_LUMPED_CAPACITANCE_FAIL",
        "WAVE92_CRITICAL_INSULATION_RADIUS_FAIL",
        "WAVE92_DEWPOINT_CONDENSATION_FAIL",
        "WAVE92_AISC_F2_LTB_CB_MP_CAP_FAIL",
        "WAVE92_AISC_F2_LTB_ZONE3_FCR_FAIL",
        "WAVE92_CES_EPROCESS_STOP_FAIL",
    }
    assert expected <= codes, f"Missing sabotaged Wave 92 codes: {expected - codes}"
    return {
        "ok": True,
        "clean_passed": clean["passed"],
        "sabotaged_caught": len(codes),
        "expected_codes": sorted(expected),
    }


if __name__ == "__main__":
    print(run_wave92_selftest())
