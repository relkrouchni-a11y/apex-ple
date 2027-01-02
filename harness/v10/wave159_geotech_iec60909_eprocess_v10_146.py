"""
APEX-HERMES v10.146 (Wave 159) Deterministic Verification Guards.

Pure Python 3 stdlib deterministic guards across three non-Kaggle axes:
1. Geotechnical Engineering (USACE EM 1110-1-1905 / FHWA GEC-6 / Vesic / Terzaghi):
   - Shallow foundation bearing capacity (Vesic N_c, N_q, N_gamma, shape & depth factors,
     groundwater table Cases I/II/III with gamma_w = 9.81 kN/m^3, gross vs net q_all).
   - 1D Terzaghi primary consolidation settlement (NC, OC Case 1, OC Case 2 splitting at
     sigma'_p) and consolidation time factor T_v(U) with single vs double drainage.
2. IEC 60909-0 Three-Phase Short-Circuit & IEC 60364-4-43 Adiabatic Withstand:
   - Two-winding transformer impedance (Z_T, R_T, X_T), K_T correction, upstream feeder Z_Q
     referred to LV side, I''_k3, S''_k3, kappa = 1.02 + 0.98 * exp(-3*R/X), and peak i_p.
   - Downstream LV cable fault current + adiabatic withstand I_th * sqrt(t) <= k * S.
3. Calibration-Free CoT Early Stopping via E-Processes (Lee et al., Oct 2026, arXiv:2610.25212):
   - Causal EMA + slow trend position/velocity increments (phi_t^+, phi_t^-) and predictable
     aGRAPA betting rates (lambda_t^m in [0, 0.5]) driving dual wealth e-processes (E_t^+, E_t^-).
   - Anytime-valid stopping gate (COMMIT / ABSTAIN / FULL_BUDGET) with Ville union bound.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# Axis 1: Geotechnical Constants
# ---------------------------------------------------------------------------

GAMMA_W_KN_M3: float = 9.81

# ---------------------------------------------------------------------------
# Axis 2: IEC 60364-4-43 Table 43A Adiabatic k-factors [A * s^0.5 / mm^2]
# ---------------------------------------------------------------------------

IEC60364_K_FACTORS: Dict[Tuple[str, str], float] = {
    ("cu", "xlpe"): 143.0,
    ("cu", "epr"): 143.0,
    ("cu", "pvc"): 115.0,
    ("cu", "pvc_gt300"): 103.0,
    ("al", "xlpe"): 94.0,
    ("al", "epr"): 94.0,
    ("al", "pvc"): 76.0,
}


def _rel_err(claimed: float, expected: float) -> float:
    denom = max(abs(expected), 1e-12)
    return abs(claimed - expected) / denom


# ---------------------------------------------------------------------------
# Guard 1: Vesic Shallow Foundation Bearing Capacity & GWT Correction
# ---------------------------------------------------------------------------

def verify_vesic_bearing_capacity(
    B_m: float,
    L_m: float,
    Df_m: float,
    c_kpa: float,
    phi_deg: float,
    gamma_kn_m3: float,
    *,
    gamma_sat_kn_m3: Optional[float] = None,
    z_w_m: Optional[float] = None,
    fs: float = 3.0,
    include_depth_factors: bool = False,
    claimed_nq: Optional[float] = None,
    claimed_nc: Optional[float] = None,
    claimed_ngamma: Optional[float] = None,
    claimed_qu_kpa: Optional[float] = None,
    claimed_qall_kpa: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify Vesic (1973) general bearing capacity with groundwater table correction
    (Cases I, II, III) and gross/net allowable capacity.
    """
    issues: List[str] = []
    if B_m <= 0.0 or L_m < B_m or Df_m < 0.0 or c_kpa < 0.0 or phi_deg < 0.0 or phi_deg >= 60.0:
        return {
            "guard": "vesic_bearing_capacity",
            "passed": False,
            "issues": ["Invalid footing geometry (require L >= B > 0, Df >= 0) or soil parameters (0 <= phi < 60 deg)."],
        }
    if gamma_kn_m3 <= 0.0 or fs <= 0.0:
        return {
            "guard": "vesic_bearing_capacity",
            "passed": False,
            "issues": ["Unit weight gamma and factor of safety FS must be strictly positive."],
        }

    phi = math.radians(phi_deg)
    tan_phi = math.tan(phi)
    sin_phi = math.sin(phi)
    if phi_deg < 1e-6:
        nq = 1.0
        nc = 2.0 + math.pi
        ngamma = 0.0
    else:
        nq = math.exp(math.pi * tan_phi) * (math.tan(math.radians(45.0 + 0.5 * phi_deg)) ** 2)
        nc = (nq - 1.0) / tan_phi
        ngamma = 2.0 * (nq + 1.0) * tan_phi

    b_over_l = B_m / L_m
    sc = 1.0 + b_over_l * (nq / nc)
    sq = 1.0 + b_over_l * tan_phi
    sgamma = 1.0 - 0.4 * b_over_l

    if include_depth_factors:
        k_df = (Df_m / B_m) if (Df_m / B_m) <= 1.0 else math.atan(Df_m / B_m)
        if phi_deg < 1e-6:
            dc = 1.0 + 0.4 * k_df
            dq = 1.0
            dgamma = 1.0
        else:
            dq = 1.0 + 2.0 * tan_phi * ((1.0 - sin_phi) ** 2) * k_df
            dc = dq - (1.0 - dq) / (nc * tan_phi)
            dgamma = 1.0
    else:
        dc = 1.0
        dq = 1.0
        dgamma = 1.0

    # Groundwater table correction (Cases I, II, III)
    gamma_eff_3rd = gamma_kn_m3
    q_overburden = gamma_kn_m3 * Df_m
    gwt_case = "III_deep_or_none"
    if z_w_m is not None:
        g_sat = gamma_sat_kn_m3 if gamma_sat_kn_m3 is not None else gamma_kn_m3
        gamma_prime = g_sat - GAMMA_W_KN_M3
        if gamma_prime <= 0.0:
            return {
                "guard": "vesic_bearing_capacity",
                "passed": False,
                "issues": ["Submerged unit weight gamma' = gamma_sat - 9.81 must be positive."],
            }
        if z_w_m <= Df_m:
            gwt_case = "I_above_or_at_base" if z_w_m < Df_m else "II_at_base"
            d1 = max(0.0, z_w_m)
            d2 = Df_m - d1
            q_overburden = gamma_kn_m3 * d1 + gamma_prime * d2
            gamma_eff_3rd = gamma_prime
        elif z_w_m < Df_m + B_m:
            gwt_case = "II_within_B"
            d_below = z_w_m - Df_m
            q_overburden = gamma_kn_m3 * Df_m
            gamma_eff_3rd = gamma_prime + (d_below / B_m) * (gamma_kn_m3 - gamma_prime)
        else:
            gwt_case = "III_below_influence"

    term1 = c_kpa * nc * sc * dc
    term2 = q_overburden * nq * sq * dq
    term3 = 0.5 * gamma_eff_3rd * B_m * ngamma * sgamma * dgamma
    qu = term1 + term2 + term3
    qall_gross = qu / fs
    qall_net = (qu - q_overburden) / fs

    # Trap checks
    qu_no_buoyancy = term1 + (gamma_kn_m3 * Df_m) * nq * sq * dq + 0.5 * gamma_kn_m3 * B_m * ngamma * sgamma * dgamma
    qu_no_half = term1 + term2 + 2.0 * term3

    if claimed_nq is not None and _rel_err(claimed_nq, nq) > rel_tol:
        issues.append(f"N_q mismatch: claimed {claimed_nq:.4f} vs exact {nq:.4f}.")
    if claimed_nc is not None and _rel_err(claimed_nc, nc) > rel_tol:
        issues.append(f"N_c mismatch: claimed {claimed_nc:.4f} vs exact {nc:.4f}.")
    if claimed_ngamma is not None and _rel_err(claimed_ngamma, ngamma) > rel_tol:
        issues.append(f"Vesic N_gamma mismatch: claimed {claimed_ngamma:.4f} vs exact {ngamma:.4f}.")

    if claimed_qu_kpa is not None and _rel_err(claimed_qu_kpa, qu) > rel_tol:
        extra = ""
        if z_w_m is not None and _rel_err(claimed_qu_kpa, qu_no_buoyancy) <= 0.015:
            extra = " (detected missing GWT buoyancy gamma' trap)"
        elif _rel_err(claimed_qu_kpa, qu_no_half) <= 0.015:
            extra = " (detected omitted 0.5 factor in 3rd term)"
        issues.append(f"Ultimate bearing capacity q_u mismatch: claimed {claimed_qu_kpa:.4f} vs exact {qu:.4f} kPa{extra}.")

    if claimed_qall_kpa is not None and _rel_err(claimed_qall_kpa, qall_gross) > rel_tol:
        extra = ""
        if _rel_err(claimed_qall_kpa, qall_net) <= 0.005:
            extra = " (matches net allowable q_net,all rather than gross q_u/FS)"
        issues.append(f"Allowable bearing capacity q_all mismatch: claimed {claimed_qall_kpa:.4f} vs exact {qall_gross:.4f} kPa{extra}.")

    return {
        "guard": "vesic_bearing_capacity",
        "passed": len(issues) == 0,
        "gwt_case": gwt_case,
        "N_q": round(nq, 6),
        "N_c": round(nc, 6),
        "N_gamma": round(ngamma, 6),
        "s_c": round(sc, 6),
        "s_q": round(sq, 6),
        "s_gamma": round(sgamma, 6),
        "q_overburden_kpa": round(q_overburden, 6),
        "gamma_eff_3rd_kn_m3": round(gamma_eff_3rd, 6),
        "q_u_kpa": round(qu, 6),
        "q_all_gross_kpa": round(qall_gross, 6),
        "q_all_net_kpa": round(qall_net, 6),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Guard 2: 1D Terzaghi Primary Consolidation Settlement & Time Factor
# ---------------------------------------------------------------------------

def verify_terzaghi_1d_consolidation(
    H_m: float,
    e0: float,
    Cc: float,
    Cr: float,
    sigma0_kpa: float,
    sigmap_kpa: float,
    delta_sigma_kpa: float,
    *,
    cv_m2_yr: Optional[float] = None,
    target_U: Optional[float] = None,
    double_drainage: bool = True,
    claimed_sc_mm: Optional[float] = None,
    claimed_time_yr: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify 1D Terzaghi primary consolidation settlement (NC / OC Case 1 / OC Case 2)
    and consolidation time t = T_v * H_dr^2 / c_v (H_dr = H/2 for double drainage).
    """
    issues: List[str] = []
    if H_m <= 0.0 or e0 <= 0.0 or Cc <= 0.0 or Cr <= 0.0 or sigma0_kpa <= 0.0 or sigmap_kpa <= 0.0 or delta_sigma_kpa <= 0.0:
        return {
            "guard": "terzaghi_1d_consolidation",
            "passed": False,
            "issues": ["All consolidation geometry, index, and stress parameters must be strictly positive."],
        }

    sigma_f = sigma0_kpa + delta_sigma_kpa
    ocr = sigmap_kpa / sigma0_kpa
    coeff_m = H_m / (1.0 + e0)

    if sigmap_kpa <= sigma0_kpa * (1.0 + 1e-9):
        regime = "NC"
        sc1_m = 0.0
        sc2_m = Cc * coeff_m * math.log10(sigma_f / sigma0_kpa)
    elif sigma_f <= sigmap_kpa:
        regime = "OC_case1_recompression_only"
        sc1_m = Cr * coeff_m * math.log10(sigma_f / sigma0_kpa)
        sc2_m = 0.0
    else:
        regime = "OC_case2_split_at_sigmap"
        sc1_m = Cr * coeff_m * math.log10(sigmap_kpa / sigma0_kpa)
        sc2_m = Cc * coeff_m * math.log10(sigma_f / sigmap_kpa)

    sc_mm = (sc1_m + sc2_m) * 1000.0
    sc_all_cc_mm = Cc * coeff_m * math.log10(sigma_f / sigma0_kpa) * 1000.0
    sc_ln_trap_mm = sc_mm * math.log(10.0)

    if claimed_sc_mm is not None and _rel_err(claimed_sc_mm, sc_mm) > rel_tol:
        extra = ""
        if regime == "OC_case2_split_at_sigmap" and _rel_err(claimed_sc_mm, sc_all_cc_mm) <= 0.02:
            extra = " (detected NC Cc-across-whole-interval trap; failed to split at sigma'_p)"
        elif _rel_err(claimed_sc_mm, sc_ln_trap_mm) <= 0.02:
            extra = " (detected natural-log ln instead of log10 trap; 2.3026x error)"
        issues.append(f"Consolidation settlement S_c mismatch: claimed {claimed_sc_mm:.4f} mm vs exact {sc_mm:.4f} mm{extra}.")

    tv: Optional[float] = None
    t_yr: Optional[float] = None
    h_dr = (H_m / 2.0) if double_drainage else H_m
    if target_U is not None:
        if not (0.0 < target_U < 1.0):
            return {
                "guard": "terzaghi_1d_consolidation",
                "passed": False,
                "issues": ["target_U must lie strictly in (0, 1)."],
            }
        if target_U <= 0.60:
            tv = (math.pi / 4.0) * (target_U ** 2)
        else:
            tv = 1.781 - 0.933 * math.log10(100.0 * (1.0 - target_U))
        if cv_m2_yr is not None and cv_m2_yr > 0.0:
            t_yr = tv * (h_dr ** 2) / cv_m2_yr
            t_single_trap = tv * (H_m ** 2) / cv_m2_yr
            if claimed_time_yr is not None and _rel_err(claimed_time_yr, t_yr) > rel_tol:
                extra = ""
                if double_drainage and _rel_err(claimed_time_yr, t_single_trap) <= 0.02:
                    extra = " (detected H instead of H/2 double-drainage trap; 4x time error)"
                issues.append(
                    f"Consolidation time t mismatch: claimed {claimed_time_yr:.4f} yr vs exact {t_yr:.4f} yr{extra}."
                )

    return {
        "guard": "terzaghi_1d_consolidation",
        "passed": len(issues) == 0,
        "regime": regime,
        "ocr": round(ocr, 6),
        "sc1_mm": round(sc1_m * 1000.0, 6),
        "sc2_mm": round(sc2_m * 1000.0, 6),
        "sc_mm": round(sc_mm, 6),
        "H_dr_m": round(h_dr, 6),
        "T_v": round(tv, 6) if tv is not None else None,
        "time_yr": round(t_yr, 6) if t_yr is not None else None,
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Guard 3: IEC 60909-0 Three-Phase Short-Circuit Current & Peak Current
# ---------------------------------------------------------------------------

def verify_iec60909_short_circuit(
    u_n_lv_v: float,
    u_n_hv_v: float,
    s_rt_kva: float,
    u_kr_pct: float,
    p_krt_kw: float,
    s_kq_mva: float,
    *,
    rq_over_xq: float = 0.1,
    c_max_lv: float = 1.05,
    c_max_hv: float = 1.10,
    apply_kt: bool = True,
    cable_r_mohm: float = 0.0,
    cable_x_mohm: float = 0.0,
    claimed_ik3_ka: Optional[float] = None,
    claimed_ip_ka: Optional[float] = None,
    claimed_kappa: Optional[float] = None,
    claimed_kt: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify IEC 60909-0 three-phase initial symmetrical short-circuit current I''_k3,
    transformer impedance correction K_T, peak factor kappa, and peak current i_p
    at an LV busbar or downstream cable end.
    """
    issues: List[str] = []
    if u_n_lv_v <= 0.0 or u_n_hv_v <= 0.0 or s_rt_kva <= 0.0 or u_kr_pct <= 0.0 or p_krt_kw < 0.0 or s_kq_mva <= 0.0:
        return {
            "guard": "iec60909_short_circuit",
            "passed": False,
            "issues": ["Invalid non-positive voltage, power, or impedance rating."],
        }

    s_rt_va = s_rt_kva * 1e3
    s_kq_va = s_kq_mva * 1e6
    z_base_lv = (u_n_lv_v ** 2) / s_rt_va
    u_rr_pct = (p_krt_kw / s_rt_kva) * 100.0
    if u_rr_pct >= u_kr_pct:
        return {
            "guard": "iec60909_short_circuit",
            "passed": False,
            "issues": [f"Transformer resistive drop u_Rr={u_rr_pct:.3f}% >= u_kr={u_kr_pct:.3f}%."],
        }

    z_t = (u_kr_pct / 100.0) * z_base_lv
    r_t = (u_rr_pct / 100.0) * z_base_lv
    x_t = math.sqrt(z_t ** 2 - r_t ** 2)
    x_t_pu = x_t / z_base_lv
    kt = (0.95 * c_max_lv) / (1.0 + 0.6 * x_t_pu)
    kt_eff = kt if apply_kt else 1.0

    r_tk = kt_eff * r_t
    x_tk = kt_eff * x_t

    # Upstream network impedance referred to LV side
    t_r = u_n_hv_v / u_n_lv_v
    z_q_hv = (c_max_hv * (u_n_hv_v ** 2)) / s_kq_va
    z_qt = z_q_hv / (t_r ** 2)
    x_qt = z_qt / math.sqrt(1.0 + rq_over_xq ** 2)
    r_qt = rq_over_xq * x_qt

    r_k = r_qt + r_tk + (cable_r_mohm * 1e-3)
    x_k = x_qt + x_tk + (cable_x_mohm * 1e-3)
    z_k = math.hypot(r_k, x_k)
    r_over_x = r_k / x_k

    ik3_a = (c_max_lv * u_n_lv_v) / (math.sqrt(3.0) * z_k)
    ik3_ka = ik3_a / 1e3
    sk3_mva = (math.sqrt(3.0) * u_n_lv_v * ik3_a) / 1e6
    kappa = 1.02 + 0.98 * math.exp(-3.0 * r_over_x)
    ip_ka = kappa * math.sqrt(2.0) * ik3_ka

    # Trap references
    ik3_no_sqrt3 = ik3_ka * math.sqrt(3.0)
    ik3_no_cmax = ik3_ka / c_max_lv
    z_k_no_kt = math.hypot(r_qt + r_t + cable_r_mohm * 1e-3, x_qt + x_t + cable_x_mohm * 1e-3)
    ik3_no_kt = ((c_max_lv * u_n_lv_v) / (math.sqrt(3.0) * z_k_no_kt)) / 1e3
    ip_kappa2 = 2.0 * math.sqrt(2.0) * ik3_ka

    if claimed_kt is not None and _rel_err(claimed_kt, kt) > rel_tol:
        issues.append(f"Transformer K_T mismatch: claimed {claimed_kt:.6f} vs exact {kt:.6f}.")

    if claimed_ik3_ka is not None and _rel_err(claimed_ik3_ka, ik3_ka) > rel_tol:
        extra = ""
        if _rel_err(claimed_ik3_ka, ik3_no_sqrt3) <= 0.02:
            extra = " (detected missing sqrt(3) denominator trap)"
        elif _rel_err(claimed_ik3_ka, ik3_no_cmax) <= 0.01:
            extra = " (detected omitted c_max voltage factor trap)"
        elif apply_kt and _rel_err(claimed_ik3_ka, ik3_no_kt) <= 0.01:
            extra = " (detected omitted K_T transformer correction trap)"
        issues.append(f"I''_k3 mismatch: claimed {claimed_ik3_ka:.4f} kA vs exact {ik3_ka:.4f} kA{extra}.")

    if claimed_kappa is not None and _rel_err(claimed_kappa, kappa) > rel_tol:
        issues.append(f"Peak factor kappa mismatch: claimed {claimed_kappa:.6f} vs exact {kappa:.6f}.")

    if claimed_ip_ka is not None and _rel_err(claimed_ip_ka, ip_ka) > rel_tol:
        extra = ""
        if _rel_err(claimed_ip_ka, ip_kappa2) <= 0.02:
            extra = " (detected R/X=0 -> kappa=2.0 overestimate trap)"
        issues.append(f"Peak current i_p mismatch: claimed {claimed_ip_ka:.4f} kA vs exact {ip_ka:.4f} kA{extra}.")

    return {
        "guard": "iec60909_short_circuit",
        "passed": len(issues) == 0,
        "z_qt_mohm": round(z_qt * 1e3, 6),
        "z_t_mohm": round(z_t * 1e3, 6),
        "r_t_mohm": round(r_t * 1e3, 6),
        "x_t_mohm": round(x_t * 1e3, 6),
        "K_T": round(kt, 6),
        "r_k_mohm": round(r_k * 1e3, 6),
        "x_k_mohm": round(x_k * 1e3, 6),
        "z_k_mohm": round(z_k * 1e3, 6),
        "r_over_x": round(r_over_x, 6),
        "ik3_ka": round(ik3_ka, 6),
        "sk3_mva": round(sk3_mva, 6),
        "kappa": round(kappa, 6),
        "ip_ka": round(ip_ka, 6),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Guard 4: IEC 60364-4-43 Cable Adiabatic Short-Circuit Thermal Withstand
# ---------------------------------------------------------------------------

def verify_iec60364_cable_adiabatic(
    i_th_ka: float,
    t_clear_s: float,
    section_mm2: float,
    *,
    conductor: str = "cu",
    insulation: str = "xlpe",
    k_override: Optional[float] = None,
    claimed_pass: Optional[bool] = None,
    claimed_s_min_mm2: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify IEC 60364-4-43 §434.5 adiabatic thermal withstand I_th * sqrt(t) <= k * S
    for short-circuit clearing durations t <= 5 s.
    """
    issues: List[str] = []
    if i_th_ka <= 0.0 or t_clear_s <= 0.0 or section_mm2 <= 0.0:
        return {
            "guard": "iec60364_cable_adiabatic",
            "passed": False,
            "issues": ["Fault current, clearing time, and cable cross-section must be strictly positive."],
        }
    if t_clear_s > 5.0:
        issues.append(f"Clearing time t={t_clear_s:.2f} s exceeds 5.0 s adiabatic assumption limit.")

    if k_override is not None:
        k_val = float(k_override)
    else:
        key = (conductor.strip().lower(), insulation.strip().lower())
        if key not in IEC60364_K_FACTORS:
            return {
                "guard": "iec60364_cable_adiabatic",
                "passed": False,
                "issues": [f"Unknown (conductor, insulation) pair {key} in IEC 60364-4-43 Table 43A."],
            }
        k_val = IEC60364_K_FACTORS[key]

    i_th_a = i_th_ka * 1e3
    demand_as05 = i_th_a * math.sqrt(t_clear_s)
    limit_as05 = k_val * section_mm2
    s_min_mm2 = demand_as05 / k_val
    i_max_ka = (limit_as05 / math.sqrt(t_clear_s)) / 1e3
    thermal_ok = demand_as05 <= limit_as05

    if not thermal_ok:
        issues.append(
            f"Adiabatic withstand FAIL: I*sqrt(t)={demand_as05:.1f} A*s^0.5 > k*S={limit_as05:.1f} A*s^0.5 "
            f"(requires S_min={s_min_mm2:.2f} mm^2 > {section_mm2:.1f} mm^2)."
        )
    if claimed_pass is not None and claimed_pass != thermal_ok:
        issues.append(f"Claimed withstand verdict ({claimed_pass}) contradicts exact check ({thermal_ok}).")
    if claimed_s_min_mm2 is not None and _rel_err(claimed_s_min_mm2, s_min_mm2) > rel_tol:
        issues.append(f"Minimum section S_min mismatch: claimed {claimed_s_min_mm2:.2f} vs exact {s_min_mm2:.2f} mm^2.")

    return {
        "guard": "iec60364_cable_adiabatic",
        "passed": len(issues) == 0,
        "thermal_withstand_ok": thermal_ok,
        "k_factor": k_val,
        "demand_as05": round(demand_as05, 4),
        "limit_as05": round(limit_as05, 4),
        "s_min_mm2": round(s_min_mm2, 4),
        "i_max_ka": round(i_max_ka, 4),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Guard 5 & 6: Lee et al. (Oct 2026, arXiv:2610.25212) Dual E-Process Early Stopping
# ---------------------------------------------------------------------------

def _clip(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else (hi if x > hi else x)


def compute_dual_e_process(
    raw_signals: Sequence[float],
    *,
    ema_alpha: float = 0.30,
    gamma: float = 0.05,
    lambda_max: float = 0.50,
) -> Dict[str, Any]:
    """
    Compute causal EMA smoothed signal s_bar_t, slow trend e_t, position/velocity
    increments (phi_t^+, phi_t^-), predictable aGRAPA betting rates (lambda_t^+, lambda_t^-),
    and dual nonnegative wealth e-processes (E_t^+, E_t^-) per arXiv:2610.25212.
    """
    if len(raw_signals) < 2:
        return {
            "guard": "e_process_trajectory",
            "passed": False,
            "issues": ["At least 2 signal observations (t=0, 1, ...) are required."],
        }
    if not (0.0 < ema_alpha <= 1.0) or not (0.0 < gamma < 1.0) or not (0.0 < lambda_max <= 0.5):
        return {
            "guard": "e_process_trajectory",
            "passed": False,
            "issues": ["Require ema_alpha in (0,1], gamma in (0,1), and lambda_max in (0, 0.5]."],
        }

    s_raw = [float(x) for x in raw_signals]
    if any(x < 0.0 or x > 1.0 for x in s_raw):
        return {
            "guard": "e_process_trajectory",
            "passed": False,
            "issues": ["All raw signal values s_t must lie in [0, 1]."],
        }

    s_bar = s_raw[0]
    e_slow = s_bar
    sum_phi_p = 0.0
    sum_phi_p2 = 0.0
    sum_phi_m = 0.0
    sum_phi_m2 = 0.0
    E_p = 1.0
    E_m = 1.0

    steps: List[Dict[str, float]] = []
    for t in range(1, len(s_raw)):
        prev_s_bar = s_bar
        s_bar = ema_alpha * s_raw[t] + (1.0 - ema_alpha) * prev_s_bar
        e_slow = gamma * s_bar + (1.0 - gamma) * e_slow

        lam_p = _clip(sum_phi_p / (1.0 + sum_phi_p2), 0.0, lambda_max)
        lam_m = _clip(sum_phi_m / (1.0 + sum_phi_m2), 0.0, lambda_max)

        phi_p = _clip(s_bar - e_slow, -1.0, 1.0)
        diff_m = prev_s_bar - s_bar
        phi_m = 1.0 if diff_m > 1e-12 else (-1.0 if diff_m < -1e-12 else 0.0)

        E_p *= (1.0 + lam_p * phi_p)
        E_m *= (1.0 + lam_m * phi_m)

        sum_phi_p += phi_p
        sum_phi_p2 += phi_p * phi_p
        sum_phi_m += phi_m
        sum_phi_m2 += phi_m * phi_m

        steps.append({
            "t": t,
            "s_bar": round(s_bar, 6),
            "e_slow": round(e_slow, 6),
            "phi_p": round(phi_p, 6),
            "phi_m": round(phi_m, 6),
            "lam_p": round(lam_p, 6),
            "lam_m": round(lam_m, 6),
            "E_p": round(E_p, 6),
            "E_m": round(E_m, 6),
        })

    return {
        "guard": "e_process_trajectory",
        "passed": True,
        "horizon_T": len(s_raw) - 1,
        "final_E_p": round(E_p, 6),
        "final_E_m": round(E_m, 6),
        "steps": steps,
        "issues": [],
    }


def gate_e_process_early_stop(
    raw_signals: Sequence[float],
    *,
    alpha_plus: float = 0.10,
    alpha_minus: float = 0.10,
    ema_alpha: float = 0.30,
    gamma: float = 0.05,
    lambda_max: float = 0.50,
) -> Dict[str, Any]:
    """
    Anytime-valid dual e-process early stopping gate (arXiv:2610.25212 Eqs. 4-5, 10):
    tau_+ = inf{t: E_t^+ >= 1/alpha_+}, tau_- = inf{t: E_t^- >= 1/alpha_-}, tau = min(tau_+, tau_-, T).
    """
    if not (0.0 < alpha_plus < 1.0) or not (0.0 < alpha_minus < 1.0):
        return {
            "guard": "e_process_early_stop",
            "passed": False,
            "decision": "ERROR",
            "issues": ["alpha_plus and alpha_minus must lie strictly in (0, 1)."],
        }

    traj = compute_dual_e_process(
        raw_signals,
        ema_alpha=ema_alpha,
        gamma=gamma,
        lambda_max=lambda_max,
    )
    if not traj["passed"]:
        return {
            "guard": "e_process_early_stop",
            "passed": False,
            "decision": "ERROR",
            "issues": traj["issues"],
        }

    thr_p = 1.0 / alpha_plus
    thr_m = 1.0 / alpha_minus
    tau_p: Optional[int] = None
    tau_m: Optional[int] = None

    for st in traj["steps"]:
        if tau_p is None and st["E_p"] >= thr_p:
            tau_p = int(st["t"])
        if tau_m is None and st["E_m"] >= thr_m:
            tau_m = int(st["t"])

    T = int(traj["horizon_T"])
    candidates = [x for x in (tau_p, tau_m, T) if x is not None]
    tau = min(candidates)

    if tau_m is not None and tau == tau_m and (tau_p is None or tau_m <= tau_p):
        action = "ABSTAIN"
    elif tau_p is not None and tau == tau_p:
        action = "COMMIT"
    else:
        action = "FULL_BUDGET"

    st_tau = traj["steps"][tau - 1]
    return {
        "guard": "e_process_early_stop",
        "passed": action != "ABSTAIN",
        "action": action,
        "tau": tau,
        "horizon_T": T,
        "tau_plus": tau_p,
        "tau_minus": tau_m,
        "chunks_saved": T - tau,
        "E_p_at_tau": st_tau["E_p"],
        "E_m_at_tau": st_tau["E_m"],
        "final_E_p": traj["final_E_p"],
        "final_E_m": traj["final_E_m"],
        "union_bound_alpha": round(alpha_plus + alpha_minus, 6),
        "issues": [] if action != "ABSTAIN" else [
            f"Dual e-process triggered ABSTAIN at t={tau}/{T} (E_m={st_tau['E_m']:.6f} >= {thr_m:.2f})."
        ],
    }


# ---------------------------------------------------------------------------
# Unified Wave 159 Dispatcher
# ---------------------------------------------------------------------------

def run_wave159_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch any subset of Wave 159 guards declared in `payload`."""
    results: Dict[str, Any] = {}
    if "vesic_bearing" in payload:
        results["vesic_bearing"] = verify_vesic_bearing_capacity(**payload["vesic_bearing"])
    if "consolidation_1d" in payload:
        results["consolidation_1d"] = verify_terzaghi_1d_consolidation(**payload["consolidation_1d"])
    if "iec60909" in payload:
        results["iec60909"] = verify_iec60909_short_circuit(**payload["iec60909"])
    if "cable_adiabatic" in payload:
        results["cable_adiabatic"] = verify_iec60364_cable_adiabatic(**payload["cable_adiabatic"])
    if "e_process_traj" in payload:
        results["e_process_traj"] = compute_dual_e_process(**payload["e_process_traj"])
    if "e_process_gate" in payload:
        results["e_process_gate"] = gate_e_process_early_stop(**payload["e_process_gate"])

    all_passed = all(r.get("passed", False) for r in results.values()) if results else True
    return {
        "wave": "159",
        "version": "v10.146",
        "all_passed": all_passed,
        "guards_run": list(results.keys()),
        "results": results,
    }


# ---------------------------------------------------------------------------
# 12 Deterministic Unit Selftests
# ---------------------------------------------------------------------------

def run_selftests() -> Tuple[int, int]:
    tests: List[Tuple[str, bool]] = []

    # T1: Geotech BM1 — Square footing Vesic + GWT Case II PASS
    r1 = verify_vesic_bearing_capacity(
        B_m=2.0, L_m=2.0, Df_m=1.2, c_kpa=15.0, phi_deg=30.0,
        gamma_kn_m3=18.0, gamma_sat_kn_m3=20.0, z_w_m=1.2, fs=3.0,
        claimed_nq=18.4011, claimed_nc=30.1396, claimed_ngamma=22.4025,
        claimed_qu_kpa=1492.0204, claimed_qall_kpa=497.3401,
    )
    tests.append((
        "T1_geotech_vesic_bm1_gwt_pass",
        r1["passed"] and abs(r1["q_u_kpa"] - 1492.0204) < 0.05 and abs(r1["q_all_gross_kpa"] - 497.3401) < 0.05,
    ))

    # T2: Geotech BM1 Traps — forgetting GWT buoyancy gamma' (+7.04%) & omitting 0.5 factor (+9.18%)
    r2_buoy = verify_vesic_bearing_capacity(
        B_m=2.0, L_m=2.0, Df_m=1.2, c_kpa=15.0, phi_deg=30.0,
        gamma_kn_m3=18.0, gamma_sat_kn_m3=20.0, z_w_m=1.2, fs=3.0,
        claimed_qu_kpa=1597.00,
    )
    r2_half = verify_vesic_bearing_capacity(
        B_m=2.0, L_m=2.0, Df_m=1.2, c_kpa=15.0, phi_deg=30.0,
        gamma_kn_m3=18.0, gamma_sat_kn_m3=20.0, z_w_m=1.2, fs=3.0,
        claimed_qu_kpa=1628.99,
    )
    tests.append((
        "T2_geotech_buoyancy_and_half_traps",
        (not r2_buoy["passed"]) and any("buoyancy" in s for s in r2_buoy["issues"])
        and (not r2_half["passed"]) and any("0.5 factor" in s for s in r2_half["issues"]),
    ))

    # T3: Geotech BM2 — OC Case 2 consolidation PASS (89.7536 mm, t_90 = 1.696 yr)
    r3 = verify_terzaghi_1d_consolidation(
        H_m=4.0, e0=0.85, Cc=0.30, Cr=0.06,
        sigma0_kpa=100.0, sigmap_kpa=140.0, delta_sigma_kpa=80.0,
        cv_m2_yr=2.0, target_U=0.90, double_drainage=True,
        claimed_sc_mm=89.7536, claimed_time_yr=1.6960,
    )
    tests.append((
        "T3_geotech_consolidation_bm2_pass",
        r3["passed"] and abs(r3["sc_mm"] - 89.7536) < 0.01 and abs(r3["time_yr"] - 1.6960) < 0.002,
    ))

    # T4: Geotech BM2 Traps — Cc-whole-interval (+84.5%), ln-vs-log10 (2.3026x), H-vs-H/2 (4x time)
    r4_cc = verify_terzaghi_1d_consolidation(
        H_m=4.0, e0=0.85, Cc=0.30, Cr=0.06,
        sigma0_kpa=100.0, sigmap_kpa=140.0, delta_sigma_kpa=80.0,
        claimed_sc_mm=165.58,
    )
    r4_ln = verify_terzaghi_1d_consolidation(
        H_m=4.0, e0=0.85, Cc=0.30, Cr=0.06,
        sigma0_kpa=100.0, sigmap_kpa=140.0, delta_sigma_kpa=80.0,
        claimed_sc_mm=206.67,
    )
    r4_hdr = verify_terzaghi_1d_consolidation(
        H_m=4.0, e0=0.85, Cc=0.30, Cr=0.06,
        sigma0_kpa=100.0, sigmap_kpa=140.0, delta_sigma_kpa=80.0,
        cv_m2_yr=2.0, target_U=0.90, double_drainage=True,
        claimed_time_yr=6.7840,
    )
    tests.append((
        "T4_geotech_cc_ln_hdr_traps",
        (not r4_cc["passed"]) and any("split at sigma'_p" in s for s in r4_cc["issues"])
        and (not r4_ln["passed"]) and any("natural-log" in s for s in r4_ln["issues"])
        and (not r4_hdr["passed"]) and any("double-drainage trap" in s for s in r4_hdr["issues"]),
    ))

    # T5: IEC 60909 BM1 — 20 kV / 0.4 kV 1000 kVA transformer with K_T PASS
    r5 = verify_iec60909_short_circuit(
        u_n_lv_v=400.0, u_n_hv_v=20000.0, s_rt_kva=1000.0, u_kr_pct=6.0,
        p_krt_kw=10.5, s_kq_mva=250.0, rq_over_xq=0.1, c_max_lv=1.05, c_max_hv=1.10,
        apply_kt=True, claimed_kt=0.963354, claimed_ik3_ka=24.3698,
        claimed_kappa=1.604633, claimed_ip_ka=55.3023,
    )
    tests.append((
        "T5_iec60909_bm1_busbar_pass",
        r5["passed"] and abs(r5["ik3_ka"] - 24.3698) < 0.01 and abs(r5["ip_ka"] - 55.3023) < 0.02,
    ))

    # T6: IEC 60909 BM1 Traps — missing sqrt(3), missing c_max, missing K_T, kappa=2.0
    r6_s3 = verify_iec60909_short_circuit(
        u_n_lv_v=400.0, u_n_hv_v=20000.0, s_rt_kva=1000.0, u_kr_pct=6.0,
        p_krt_kw=10.5, s_kq_mva=250.0, claimed_ik3_ka=42.2098,
    )
    r6_kt = verify_iec60909_short_circuit(
        u_n_lv_v=400.0, u_n_hv_v=20000.0, s_rt_kva=1000.0, u_kr_pct=6.0,
        p_krt_kw=10.5, s_kq_mva=250.0, claimed_ik3_ka=23.5377,
    )
    r6_k2 = verify_iec60909_short_circuit(
        u_n_lv_v=400.0, u_n_hv_v=20000.0, s_rt_kva=1000.0, u_kr_pct=6.0,
        p_krt_kw=10.5, s_kq_mva=250.0, claimed_ip_ka=68.9283,
    )
    tests.append((
        "T6_iec60909_sqrt3_kt_kappa2_traps",
        (not r6_s3["passed"]) and any("sqrt(3)" in s for s in r6_s3["issues"])
        and (not r6_kt["passed"]) and any("K_T" in s for s in r6_kt["issues"])
        and (not r6_k2["passed"]) and any("kappa=2.0" in s for s in r6_k2["issues"]),
    ))

    # T7: IEC 60909 BM2 — 50 m 3x185 mm^2 Cu cable receiving-end fault PASS
    r7 = verify_iec60909_short_circuit(
        u_n_lv_v=400.0, u_n_hv_v=20000.0, s_rt_kva=1000.0, u_kr_pct=6.0,
        p_krt_kw=10.5, s_kq_mva=250.0, cable_r_mohm=6.4, cable_x_mohm=4.0,
        claimed_ik3_ka=15.1546, claimed_kappa=1.189009, claimed_ip_ka=25.4826,
    )
    tests.append((
        "T7_iec60909_bm2_cable_end_pass",
        r7["passed"] and abs(r7["ik3_ka"] - 15.1546) < 0.01 and abs(r7["ip_ka"] - 25.4826) < 0.02,
    ))

    # T8: IEC 60364-4-43 Adiabatic withstand PASS (185 mm^2 Cu XLPE) & FAIL (95 mm^2 undersized)
    r8_ok = verify_iec60364_cable_adiabatic(
        i_th_ka=24.3698, t_clear_s=0.5, section_mm2=185.0,
        conductor="cu", insulation="xlpe", claimed_pass=True, claimed_s_min_mm2=120.50,
    )
    r8_fail = verify_iec60364_cable_adiabatic(
        i_th_ka=24.3698, t_clear_s=0.5, section_mm2=95.0,
        conductor="cu", insulation="xlpe",
    )
    tests.append((
        "T8_iec60364_adiabatic_pass_and_undersized_fail",
        r8_ok["passed"] and r8_ok["thermal_withstand_ok"] and (not r8_fail["passed"]) and (not r8_fail["thermal_withstand_ok"]),
    ))

    # T9: E-process PASS (Early Commit on rising stability signal)
    sig_rise = [0.20, 0.35, 0.50, 0.65, 0.78, 0.85, 0.90, 0.92, 0.94, 0.95, 0.96, 0.97, 0.97, 0.98, 0.98, 0.99]
    r9 = gate_e_process_early_stop(sig_rise, alpha_plus=0.10, alpha_minus=0.10)
    tests.append((
        "T9_eprocess_early_commit_pass",
        r9["passed"] and r9["action"] == "COMMIT" and r9["tau"] == 15 and abs(r9["E_p_at_tau"] - 11.747247) < 1e-4,
    ))

    # T10: E-process FAIL/Trap 1 (Early Abstain on declining signal at t=7/15, saving 8 chunks)
    sig_drop = [0.85, 0.80, 0.74, 0.68, 0.60, 0.52, 0.45, 0.38, 0.31, 0.25, 0.20, 0.16, 0.12, 0.10, 0.08, 0.06]
    r10 = gate_e_process_early_stop(sig_drop, alpha_plus=0.10, alpha_minus=0.10)
    tests.append((
        "T10_eprocess_early_abstain_trap",
        (not r10["passed"]) and r10["action"] == "ABSTAIN" and r10["tau"] == 7
        and r10["chunks_saved"] == 8 and abs(r10["E_m_at_tau"] - 11.390625) < 1e-4,
    ))

    # T11: E-process FAIL/Trap 2 (Null Oscillation — zero false exit -> FULL_BUDGET)
    sig_osc = [0.50, 0.60, 0.40, 0.60, 0.40, 0.60, 0.40, 0.60, 0.40, 0.60, 0.40, 0.60, 0.40, 0.60, 0.40, 0.60]
    r11 = gate_e_process_early_stop(sig_osc, alpha_plus=0.10, alpha_minus=0.10)
    tests.append((
        "T11_eprocess_null_oscillation_no_false_exit",
        r11["passed"] and r11["action"] == "FULL_BUDGET" and r11["tau_plus"] is None and r11["tau_minus"] is None
        and abs(r11["final_E_p"] - 0.998153) < 1e-4,
    ))

    # T12: Unified Wave 159 dispatcher E2E
    r12 = run_wave159_guards({
        "vesic_bearing": {
            "B_m": 2.0, "L_m": 2.0, "Df_m": 1.2, "c_kpa": 15.0, "phi_deg": 30.0,
            "gamma_kn_m3": 18.0, "gamma_sat_kn_m3": 20.0, "z_w_m": 1.2,
        },
        "iec60909": {
            "u_n_lv_v": 400.0, "u_n_hv_v": 20000.0, "s_rt_kva": 1000.0,
            "u_kr_pct": 6.0, "p_krt_kw": 10.5, "s_kq_mva": 250.0,
        },
        "e_process_gate": {"raw_signals": sig_rise},
    })
    tests.append((
        "T12_wave159_dispatcher_e2e",
        r12["all_passed"] and len(r12["guards_run"]) == 3,
    ))

    passed = sum(1 for _, ok in tests if ok)
    for name, ok in tests:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    print(f"Wave 159 (v10.146) selftests: {passed}/{len(tests)} PASS")
    return passed, len(tests)


if __name__ == "__main__":
    p, total = run_selftests()
    if p != total:
        raise SystemExit(1)
