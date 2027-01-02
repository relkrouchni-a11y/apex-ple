"""
APEX-HERMES v10.132 — Wave 145 Deterministic Guards
Pure-Python stdlib verification guards across three orthogonal axes:
  1. Geotechnical Engineering:
     - Shallow foundation bearing capacity (Vesic/Hansen/De Beer & Eurocode 7 EN 1997-1 Annex D)
     - Cantilever retaining wall stability (Rankine / Coulomb earth pressures, WT, surcharge, middle-third)
  2. Pressure Vessel Engineering (ASME BPVC Section VIII Division 1):
     - UG-27 cylindrical & spherical shells under internal pressure (corroded R + CA, MAWP, validity limits)
     - UG-32 / Appendix 1-4 formed heads (2:1 ellipsoidal, standard F&D, general torispherical, hemispherical)
  3. Multi-Agent Delayed Verification & Corrector Placement (Itkin 2026, arXiv:2606.27409v2):
     - Exact oscillatory dose-delay stability boundary (Prop. 1-2, Thm. 1, Cor. 1 & 3)
     - Greedy Sherman-Morrison coherence-reduction corrector placement (Alg. 1, Thm. 2)
"""

from __future__ import annotations

import cmath
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# =============================================================================
# 1. GEOTECHNICAL — SHALLOW FOUNDATION BEARING CAPACITY (VESIC / EC7 ANNEX D)
# =============================================================================

def geotech_bearing_capacity_guard(
    *,
    B_m: float,
    L_m: float,
    Df_m: float,
    c_kpa: float,
    phi_deg: float,
    gamma_kn_m3: float,
    gamma_sat_kn_m3: Optional[float] = None,
    Dw_m: Optional[float] = None,
    gamma_w_kn_m3: float = 9.81,
    eB_m: float = 0.0,
    eL_m: float = 0.0,
    V_kn: Optional[float] = None,
    H_kn: float = 0.0,
    method: str = "vesic",
    claimed_qu_kpa: Optional[float] = None,
    claimed_fs: Optional[float] = None,
    fs_basis: str = "gross",
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Deterministic guard for shallow foundation bearing capacity (Vesic/Hansen/De Beer
    or Eurocode 7 EN 1997-1 Annex D) with eccentricity B'=B-2e_B, L'=L-2e_L,
    groundwater table submergence (Case I/II/III), and shape/depth/inclination factors.
    """
    if B_m <= 0.0 or L_m <= 0.0 or Df_m < 0.0 or gamma_kn_m3 <= 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Non-positive geometry or unit weight"}
    if phi_deg < 0.0 or phi_deg >= 60.0 or c_kpa < 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Invalid shear strength parameters"}

    B_eff = B_m - 2.0 * abs(eB_m)
    L_eff = L_m - 2.0 * abs(eL_m)
    if B_eff <= 0.0 or L_eff <= 0.0:
        return {"status": "FAIL_ECCENTRICITY_OVERLOAD", "B_eff_m": B_eff, "L_eff_m": L_eff}
    A_eff = B_eff * L_eff

    # Enforce b_ratio <= 1.0 in shape factors
    b_over_l = min(B_eff, L_eff) / max(B_eff, L_eff)

    # Groundwater submergence (Case I / II / III)
    g_sat = gamma_sat_kn_m3 if gamma_sat_kn_m3 is not None else gamma_kn_m3
    gamma_sub = g_sat - gamma_w_kn_m3
    if Dw_m is None or Dw_m >= Df_m + B_eff:
        wt_case = "III"
        q_eff = gamma_kn_m3 * Df_m
        gamma_bar = gamma_kn_m3
    elif Dw_m <= Df_m:
        wt_case = "I"
        dw_clamped = max(0.0, Dw_m)
        q_eff = gamma_kn_m3 * dw_clamped + gamma_sub * (Df_m - dw_clamped)
        gamma_bar = gamma_sub
    else:
        wt_case = "II"
        q_eff = gamma_kn_m3 * Df_m
        d_below = Dw_m - Df_m
        gamma_bar = gamma_sub + (d_below / B_eff) * (gamma_kn_m3 - gamma_sub)

    phi_rad = math.radians(phi_deg)
    method_l = method.strip().lower()

    if phi_deg == 0.0:
        Nq = 1.0
        Nc = math.pi + 2.0
        Ngamma = 0.0
    else:
        tan_phi = math.tan(phi_rad)
        Nq = math.exp(math.pi * tan_phi) * (math.tan(math.radians(45.0 + 0.5 * phi_deg)) ** 2)
        Nc = (Nq - 1.0) / tan_phi
        if method_l == "ec7":
            Ngamma = 2.0 * (Nq - 1.0) * tan_phi
        elif method_l == "meyerhof":
            Ngamma = (Nq - 1.0) * math.tan(1.4 * phi_rad)
        else:
            Ngamma = 2.0 * (Nq + 1.0) * tan_phi

    if method_l == "ec7":
        # Eurocode 7 EN 1997-1 Annex D (no depth factors)
        if phi_deg == 0.0:
            sq = 1.0
            sgamma = 1.0
            sc = 1.0 + 0.2 * b_over_l
            if H_kn > 0.0 and c_kpa > 0.0:
                ratio = H_kn / (A_eff * c_kpa)
                if ratio >= 1.0:
                    return {"status": "FAIL_SLIDING_LIMIT", "H_over_Ac": ratio}
                ic = 0.5 * (1.0 + math.sqrt(1.0 - ratio))
            else:
                ic = 1.0
            iq, igamma = 1.0, 1.0
        else:
            sq = 1.0 + b_over_l * math.sin(phi_rad)
            sgamma = 1.0 - 0.3 * b_over_l
            sc = (sq * Nq - 1.0) / (Nq - 1.0)
            if H_kn > 0.0 and V_kn is not None and V_kn > 0.0:
                m_exp = (2.0 + b_over_l) / (1.0 + b_over_l)
                denom = V_kn + A_eff * c_kpa / math.tan(phi_rad)
                base = max(0.0, 1.0 - H_kn / denom)
                iq = base ** m_exp
                igamma = base ** (m_exp + 1.0)
                ic = iq - (1.0 - iq) / (Nc * math.tan(phi_rad))
            else:
                ic = iq = igamma = 1.0
        dc = dq = dgamma = 1.0
    else:
        # Vesic / De Beer / Hansen / Meyerhof general bearing capacity
        if phi_deg == 0.0:
            sc = 1.0 + 0.2 * b_over_l
            sq = 1.0
            sgamma = 1.0
            k_depth = (Df_m / B_m) if (Df_m / B_m <= 1.0) else math.atan(Df_m / B_m)
            dc = 1.0 + 0.4 * k_depth
            dq = 1.0
            dgamma = 1.0
        else:
            tan_phi = math.tan(phi_rad)
            sin_phi = math.sin(phi_rad)
            sc = 1.0 + b_over_l * (Nq / Nc)
            sq = 1.0 + b_over_l * tan_phi
            sgamma = 1.0 - 0.4 * b_over_l
            k_depth = (Df_m / B_m) if (Df_m / B_m <= 1.0) else math.atan(Df_m / B_m)
            dq = 1.0 + 2.0 * tan_phi * ((1.0 - sin_phi) ** 2) * k_depth
            dc = dq - (1.0 - dq) / (Nc * tan_phi)
            dgamma = 1.0

        if H_kn > 0.0 and V_kn is not None and V_kn > 0.0:
            beta_deg = math.degrees(math.atan2(H_kn, V_kn))
            ic = iq = (1.0 - beta_deg / 90.0) ** 2
            igamma = ((1.0 - beta_deg / phi_deg) ** 2) if (phi_deg > 0.0 and beta_deg < phi_deg) else 0.0
        else:
            ic = iq = igamma = 1.0

    term_c = c_kpa * Nc * sc * dc * ic
    term_q = q_eff * Nq * sq * dq * iq
    term_g = 0.5 * gamma_bar * B_eff * Ngamma * sgamma * dgamma * igamma
    qu_gross = term_c + term_q + term_g
    qu_net = qu_gross - q_eff

    q_eq = (V_kn / A_eff) if (V_kn is not None and V_kn > 0.0) else None
    fs_gross = (qu_gross / q_eq) if (q_eq is not None and q_eq > 0.0) else None
    fs_net = (qu_net / q_eq) if (q_eq is not None and q_eq > 0.0) else None

    flags: List[str] = []
    if claimed_qu_kpa is not None:
        rel_err_qu = abs(claimed_qu_kpa - qu_gross) / max(abs(qu_gross), 1e-12)
        if rel_err_qu > rel_tol:
            flags.append(
                f"FAIL_QU_MISMATCH: claimed={claimed_qu_kpa:.2f} vs exact={qu_gross:.2f} kPa "
                f"(rel_err={rel_err_qu:.4f})"
            )

    if claimed_fs is not None:
        ref_fs = fs_net if fs_basis.strip().lower() == "net" else fs_gross
        if ref_fs is None:
            flags.append("FAIL_FS_MISSING_LOAD: V_kn required to verify claimed_fs")
        else:
            rel_err_fs = abs(claimed_fs - ref_fs) / max(abs(ref_fs), 1e-12)
            if rel_err_fs > rel_tol:
                flags.append(
                    f"FAIL_FS_MISMATCH: claimed={claimed_fs:.3f} vs exact_{fs_basis}={ref_fs:.3f} "
                    f"(rel_err={rel_err_fs:.4f})"
                )

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "method": method_l,
        "wt_case": wt_case,
        "B_eff_m": round(B_eff, 6),
        "L_eff_m": round(L_eff, 6),
        "A_eff_m2": round(A_eff, 6),
        "q_eff_kpa": round(q_eff, 4),
        "gamma_bar_kn_m3": round(gamma_bar, 4),
        "Nq": round(Nq, 4),
        "Nc": round(Nc, 4),
        "Ngamma": round(Ngamma, 4),
        "qu_gross_kpa": round(qu_gross, 4),
        "qu_net_kpa": round(qu_net, 4),
        "q_eq_kpa": round(q_eq, 4) if q_eq is not None else None,
        "fs_gross": round(fs_gross, 4) if fs_gross is not None else None,
        "fs_net": round(fs_net, 4) if fs_net is not None else None,
        "Rk_kn": round(qu_gross * A_eff, 2),
        "Rd_ec7_r2_kn": round((qu_gross * A_eff) / 1.4, 2),
    }


# =============================================================================
# 2. GEOTECHNICAL — CANTILEVER RETAINING WALL STABILITY (RANKINE / COULOMB)
# =============================================================================

def geotech_retaining_wall_guard(
    *,
    H_m: float,
    B_m: float,
    phi_deg: float,
    gamma_kn_m3: float,
    sum_V_kn_m: float,
    sum_MR_knm_m: float,
    mu_base: float,
    gamma_sat_kn_m3: Optional[float] = None,
    zw_m: Optional[float] = None,
    gamma_w_kn_m3: float = 9.81,
    q_surcharge_kpa: float = 0.0,
    theory: str = "rankine",
    alpha_deg: float = 90.0,
    beta_deg: float = 0.0,
    delta_deg: float = 0.0,
    claimed_fs_slide: Optional[float] = None,
    claimed_fs_ot: Optional[float] = None,
    claimed_qmax_kpa: Optional[float] = None,
    claimed_qmin_kpa: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Deterministic guard for cantilever retaining wall external stability:
    Rankine / Coulomb K_a, active thrust (split at water table z_w), surcharge thrust
    P_s = K_a*q_s*H at H/2, hydrostatic water thrust P_w = 0.5*gamma_w*h_w^2 at h_w/3,
    FS_slide, FS_OT, middle-third eccentricity check, and exact triangular lift-off q_max/q_min.
    """
    if H_m <= 0.0 or B_m <= 0.0 or sum_V_kn_m <= 0.0 or mu_base <= 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Non-positive geometry, vertical load, or friction"}

    phi_r = math.radians(phi_deg)
    theory_l = theory.strip().lower()
    if theory_l == "coulomb":
        a_r = math.radians(alpha_deg)
        b_r = math.radians(beta_deg)
        d_r = math.radians(delta_deg)
        rad_num = math.sin(phi_r + d_r) * math.sin(phi_r - b_r)
        rad_den = math.sin(a_r - d_r) * math.sin(a_r + b_r)
        if rad_num < 0.0 or rad_den <= 0.0:
            return {"status": "FAIL_INVALID_COULOMB_GEOMETRY", "reason": "Invalid beta/delta/alpha vs phi"}
        denom_bracket = 1.0 + math.sqrt(rad_num / rad_den)
        Ka = (math.sin(a_r + phi_r) ** 2) / (
            (math.sin(a_r) ** 2) * math.sin(a_r - d_r) * (denom_bracket ** 2)
        )
        Kah = Ka * math.cos(d_r)
    else:
        Ka = math.tan(math.radians(45.0 - 0.5 * phi_deg)) ** 2
        Kah = Ka

    g_sat = gamma_sat_kn_m3 if gamma_sat_kn_m3 is not None else gamma_kn_m3
    gamma_sub = g_sat - gamma_w_kn_m3

    # Active soil thrust & hydrostatic water thrust
    if zw_m is None or zw_m >= H_m:
        hw = 0.0
        Pa_total = 0.5 * Kah * gamma_kn_m3 * (H_m ** 2)
        Mo_soil = Pa_total * (H_m / 3.0)
        Pw = 0.0
        Mo_water = 0.0
    elif zw_m <= 0.0:
        hw = H_m
        Pa_total = 0.5 * Kah * gamma_sub * (H_m ** 2)
        Mo_soil = Pa_total * (H_m / 3.0)
        Pw = 0.5 * gamma_w_kn_m3 * (hw ** 2)
        Mo_water = Pw * (hw / 3.0)
    else:
        hw = H_m - zw_m
        Pa1 = 0.5 * Kah * gamma_kn_m3 * (zw_m ** 2)
        y1 = hw + zw_m / 3.0
        Pa2 = Kah * gamma_kn_m3 * zw_m * hw
        y2 = 0.5 * hw
        Pa3 = 0.5 * Kah * gamma_sub * (hw ** 2)
        y3 = hw / 3.0
        Pa_total = Pa1 + Pa2 + Pa3
        Mo_soil = Pa1 * y1 + Pa2 * y2 + Pa3 * y3
        Pw = 0.5 * gamma_w_kn_m3 * (hw ** 2)
        Mo_water = Pw * (hw / 3.0)

    # Surcharge horizontal thrust at H/2
    Ps = Kah * q_surcharge_kpa * H_m
    Mo_surcharge = Ps * (0.5 * H_m)

    sum_H = Pa_total + Ps + Pw
    sum_MO = Mo_soil + Mo_surcharge + Mo_water

    fs_slide = (mu_base * sum_V_kn_m) / max(sum_H, 1e-12)
    fs_ot = sum_MR_knm_m / max(sum_MO, 1e-12)
    x_bar = (sum_MR_knm_m - sum_MO) / sum_V_kn_m
    ecc = 0.5 * B_m - x_bar
    middle_third_ok = abs(ecc) <= (B_m / 6.0) + 1e-9

    if x_bar <= 0.0:
        q_max = float("inf")
        q_min = 0.0
    elif middle_third_ok:
        q_max = (sum_V_kn_m / B_m) * (1.0 + 6.0 * abs(ecc) / B_m)
        q_min = (sum_V_kn_m / B_m) * (1.0 - 6.0 * abs(ecc) / B_m)
    else:
        # No soil tension: triangular bearing distribution over 3*x_bar
        q_max = (2.0 * sum_V_kn_m) / (3.0 * x_bar)
        q_min = 0.0

    flags: List[str] = []
    if claimed_fs_slide is not None:
        err = abs(claimed_fs_slide - fs_slide) / max(abs(fs_slide), 1e-12)
        if err > rel_tol:
            flags.append(f"FAIL_FS_SLIDE_MISMATCH: claimed={claimed_fs_slide:.3f} vs exact={fs_slide:.3f}")
    if claimed_fs_ot is not None:
        err = abs(claimed_fs_ot - fs_ot) / max(abs(fs_ot), 1e-12)
        if err > rel_tol:
            flags.append(f"FAIL_FS_OT_MISMATCH: claimed={claimed_fs_ot:.3f} vs exact={fs_ot:.3f}")
    if claimed_qmax_kpa is not None:
        err = abs(claimed_qmax_kpa - q_max) / max(abs(q_max), 1e-12)
        if err > rel_tol:
            flags.append(f"FAIL_QMAX_MISMATCH: claimed={claimed_qmax_kpa:.2f} vs exact={q_max:.2f} kPa")
    if claimed_qmin_kpa is not None:
        if claimed_qmin_kpa < -1e-6:
            flags.append(f"FAIL_NEGATIVE_SOIL_TENSION: claimed_qmin={claimed_qmin_kpa:.2f} kPa < 0")
        elif abs(claimed_qmin_kpa - q_min) > max(0.5, rel_tol * max(abs(q_min), 1.0)):
            flags.append(f"FAIL_QMIN_MISMATCH: claimed={claimed_qmin_kpa:.2f} vs exact={q_min:.2f} kPa")

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "Ka": round(Ka, 6),
        "Kah": round(Kah, 6),
        "Pa_kn_m": round(Pa_total, 4),
        "Ps_kn_m": round(Ps, 4),
        "Pw_kn_m": round(Pw, 4),
        "sum_H_kn_m": round(sum_H, 4),
        "sum_MO_knm_m": round(sum_MO, 4),
        "fs_slide": round(fs_slide, 4),
        "fs_ot": round(fs_ot, 4),
        "x_bar_m": round(x_bar, 4),
        "ecc_m": round(ecc, 4),
        "middle_third_ok": middle_third_ok,
        "q_max_kpa": round(q_max, 4) if math.isfinite(q_max) else q_max,
        "q_min_kpa": round(q_min, 4),
    }


# =============================================================================
# 3. ASME BPVC SECTION VIII DIV. 1 — UG-27 CYLINDRICAL & SPHERICAL SHELLS
# =============================================================================

def asme8_ug27_shell_guard(
    *,
    P: float,
    R_new: float,
    S: float,
    E_long: float,
    CA: float = 0.0,
    E_circ: Optional[float] = None,
    geometry: str = "cylinder",
    t_nom: Optional[float] = None,
    claimed_t_nom_min: Optional[float] = None,
    claimed_mawp: Optional[float] = None,
    rel_tol: float = 0.005,
) -> Dict[str, Any]:
    """
    Deterministic guard for ASME BPVC VIII-1 UG-27 cylindrical and spherical shells
    under internal pressure, enforcing corroded inside radius R_corr = R_new + CA,
    thin-wall validity limits, nominal thickness t_nom >= t_req + CA, and corroded MAWP.
    """
    if P <= 0.0 or R_new <= 0.0 or S <= 0.0 or not (0.0 < E_long <= 1.0) or CA < 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Invalid pressure, radius, stress, E, or CA"}

    R_corr = R_new + CA
    geom = geometry.strip().lower()
    flags: List[str] = []

    if geom == "sphere":
        if P > 0.665 * S * E_long:
            flags.append("FAIL_THICK_WALL_LIMIT_SPHERE: P > 0.665*S*E (use Mandatory Appendix 1-2)")
        t_req = (P * R_corr) / (2.0 * S * E_long - 0.2 * P)
        if t_req > 0.356 * R_corr:
            flags.append("FAIL_THICK_WALL_LIMIT_SPHERE: t > 0.356*R_corr")
        t_hoop = t_req
        t_long = t_req
        mawp = None
        if t_nom is not None:
            t_corr = t_nom - CA
            if t_corr <= 0.0:
                flags.append("FAIL_CORRODED_WALL_NONPOSITIVE")
            else:
                mawp = (2.0 * S * E_long * t_corr) / (R_corr + 0.2 * t_corr)
    else:
        e_c = E_circ if E_circ is not None else E_long
        if P > 0.385 * S * E_long:
            flags.append("FAIL_THICK_WALL_LIMIT_CYL: P > 0.385*S*E (use Mandatory Appendix 1-2)")
        t_hoop = (P * R_corr) / (S * E_long - 0.6 * P)
        t_long = (P * R_corr) / (2.0 * S * e_c + 0.4 * P)
        t_req = max(t_hoop, t_long)
        if t_req > 0.5 * R_corr:
            flags.append("FAIL_THICK_WALL_LIMIT_CYL: t > 0.5*R_corr")
        mawp = None
        if t_nom is not None:
            t_corr = t_nom - CA
            if t_corr <= 0.0:
                flags.append("FAIL_CORRODED_WALL_NONPOSITIVE")
            else:
                mawp_hoop = (S * E_long * t_corr) / (R_corr + 0.6 * t_corr)
                mawp_long = (2.0 * S * e_c * t_corr) / (R_corr - 0.4 * t_corr)
                mawp = min(mawp_hoop, mawp_long)

    t_nom_min = t_req + CA

    if claimed_t_nom_min is not None:
        err = abs(claimed_t_nom_min - t_nom_min) / max(abs(t_nom_min), 1e-12)
        if err > rel_tol:
            flags.append(
                f"FAIL_THICKNESS_MISMATCH: claimed={claimed_t_nom_min:.6f} vs exact={t_nom_min:.6f} "
                f"(rel_err={err:.4f})"
            )

    if claimed_mawp is not None:
        if mawp is None:
            flags.append("FAIL_MAWP_MISSING_TNOM: t_nom required to verify claimed_mawp")
        else:
            err = abs(claimed_mawp - mawp) / max(abs(mawp), 1e-12)
            if err > rel_tol:
                flags.append(
                    f"FAIL_MAWP_MISMATCH: claimed={claimed_mawp:.4f} vs exact={mawp:.4f} "
                    f"(rel_err={err:.4f})"
                )

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "geometry": geom,
        "R_corr": round(R_corr, 6),
        "t_hoop": round(t_hoop, 6),
        "t_long": round(t_long, 6),
        "t_req_corr": round(t_req, 6),
        "t_nom_min": round(t_nom_min, 6),
        "mawp": round(mawp, 4) if mawp is not None else None,
    }


# =============================================================================
# 4. ASME BPVC SECTION VIII DIV. 1 — UG-32 / APPENDIX 1-4 FORMED HEADS
# =============================================================================

def asme8_ug32_head_guard(
    *,
    head_type: str,
    P: float,
    S: float,
    E: float,
    D_new: Optional[float] = None,
    L_new: Optional[float] = None,
    r_knuckle: Optional[float] = None,
    CA: float = 0.0,
    t_nom: Optional[float] = None,
    claimed_t_corr: Optional[float] = None,
    claimed_t_nom_min: Optional[float] = None,
    claimed_mawp: Optional[float] = None,
    rel_tol: float = 0.005,
) -> Dict[str, Any]:
    """
    Deterministic guard for ASME BPVC VIII-1 UG-32 & Appendix 1-4 formed heads:
      - ellipsoidal_2to1 (UG-32(d)): D_corr = D_new + 2*CA, t = P*D / (2*S*E - 0.2*P)
      - torispherical_fd (UG-32(e)): L_corr = L_new + CA,   t = 0.885*P*L / (S*E - 0.1*P)
      - torispherical_gen (App 1-4(d)): M = 0.25*(3 + sqrt(L/r)), t = P*L*M / (2*S*E - 0.2*P)
      - hemispherical (UG-32(f)): L_corr = R_new + CA,      t = P*L / (2*S*E - 0.2*P)
    """
    if P <= 0.0 or S <= 0.0 or not (0.0 < E <= 1.0) or CA < 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Invalid pressure, stress, E, or CA"}

    ht = head_type.strip().lower()
    flags: List[str] = []
    M_factor: Optional[float] = None
    mawp: Optional[float] = None
    t_corr_avail = (t_nom - CA) if t_nom is not None else None

    if ht == "ellipsoidal_2to1":
        if D_new is None or D_new <= 0.0:
            return {"status": "FAIL_INVALID_INPUT", "reason": "D_new required for 2:1 ellipsoidal head"}
        D_corr = D_new + 2.0 * CA
        t_req = (P * D_corr) / (2.0 * S * E - 0.2 * P)
        if t_corr_avail is not None and t_corr_avail > 0.0:
            mawp = (2.0 * S * E * t_corr_avail) / (D_corr + 0.2 * t_corr_avail)
        dim_corr = D_corr
    elif ht == "torispherical_fd":
        base_L = L_new if L_new is not None else D_new
        if base_L is None or base_L <= 0.0:
            return {"status": "FAIL_INVALID_INPUT", "reason": "L_new or D_new required for F&D head"}
        L_corr = base_L + CA
        t_req = (0.885 * P * L_corr) / (S * E - 0.1 * P)
        if t_corr_avail is not None and t_corr_avail > 0.0:
            mawp = (S * E * t_corr_avail) / (0.885 * L_corr + 0.1 * t_corr_avail)
        dim_corr = L_corr
    elif ht == "torispherical_gen":
        if L_new is None or L_new <= 0.0 or r_knuckle is None or r_knuckle <= 0.0:
            return {"status": "FAIL_INVALID_INPUT", "reason": "L_new and r_knuckle required for App 1-4(d)"}
        L_corr = L_new + CA
        r_corr = r_knuckle + CA
        M_factor = 0.25 * (3.0 + math.sqrt(L_corr / r_corr))
        t_req = (P * L_corr * M_factor) / (2.0 * S * E - 0.2 * P)
        if t_corr_avail is not None and t_corr_avail > 0.0:
            mawp = (2.0 * S * E * t_corr_avail) / (L_corr * M_factor + 0.2 * t_corr_avail)
        dim_corr = L_corr
    elif ht == "hemispherical":
        base_R = L_new if L_new is not None else (0.5 * D_new if D_new is not None else None)
        if base_R is None or base_R <= 0.0:
            return {"status": "FAIL_INVALID_INPUT", "reason": "L_new (radius) or D_new required for hemi head"}
        L_corr = base_R + CA
        if P > 0.665 * S * E:
            flags.append("FAIL_THICK_WALL_LIMIT_HEMI: P > 0.665*S*E")
        t_req = (P * L_corr) / (2.0 * S * E - 0.2 * P)
        if t_req > 0.356 * L_corr:
            flags.append("FAIL_THICK_WALL_LIMIT_HEMI: t > 0.356*L_corr")
        if t_corr_avail is not None and t_corr_avail > 0.0:
            mawp = (2.0 * S * E * t_corr_avail) / (L_corr + 0.2 * t_corr_avail)
        dim_corr = L_corr
    else:
        return {"status": "FAIL_INVALID_HEAD_TYPE", "reason": f"Unsupported head_type={head_type}"}

    t_nom_min = t_req + CA

    if claimed_t_corr is not None:
        err = abs(claimed_t_corr - t_req) / max(abs(t_req), 1e-12)
        if err > rel_tol:
            flags.append(
                f"FAIL_TCORR_MISMATCH: claimed={claimed_t_corr:.6f} vs exact={t_req:.6f} "
                f"(rel_err={err:.4f})"
            )

    if claimed_t_nom_min is not None:
        err = abs(claimed_t_nom_min - t_nom_min) / max(abs(t_nom_min), 1e-12)
        if err > rel_tol:
            flags.append(
                f"FAIL_TNOM_MISMATCH: claimed={claimed_t_nom_min:.6f} vs exact={t_nom_min:.6f} "
                f"(rel_err={err:.4f})"
            )

    if claimed_mawp is not None:
        if mawp is None:
            flags.append("FAIL_MAWP_MISSING_TNOM")
        else:
            err = abs(claimed_mawp - mawp) / max(abs(mawp), 1e-12)
            if err > rel_tol:
                flags.append(
                    f"FAIL_MAWP_MISMATCH: claimed={claimed_mawp:.4f} vs exact={mawp:.4f} "
                    f"(rel_err={err:.4f})"
                )

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "head_type": ht,
        "dim_corr": round(dim_corr, 6),
        "M_factor": round(M_factor, 6) if M_factor is not None else None,
        "t_req_corr": round(t_req, 6),
        "t_nom_min": round(t_nom_min, 6),
        "mawp": round(mawp, 4) if mawp is not None else None,
    }


# =============================================================================
# 5. MULTI-AGENT DELAYED VERIFICATION STABILITY (ITKIN 2026, arXiv:2606.27409v2)
# =============================================================================

def delayed_verification_dose_guard(
    *,
    eta: float,
    kappa: float,
    delta: int,
    mu_min: float,
    mu_max: Optional[float] = None,
    equal_delay: bool = False,
) -> Dict[str, Any]:
    """
    Exact closed-form oscillatory stability guard for delayed multi-agent LLM verification
    (Itkin 2026, arXiv:2606.27409v2 — Prop. 1-2, Thm. 1, Cor. 1 & 3).
    Prevents verification-induced oscillation / limit-cycle churn under latency delta >= 1.
    """
    if eta <= 0.0 or kappa <= 0.0 or delta < 1 or mu_min < 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Require eta>0, kappa>0, delta>=1, mu_min>=0"}

    universal_floor = 2.0 * math.sin(math.pi / (4.0 * delta + 2.0))

    if equal_delay:
        if mu_max is None or mu_max < mu_min:
            return {"status": "FAIL_INVALID_INPUT", "reason": "mu_max >= mu_min required for equal_delay"}
        combined = eta * (mu_max + kappa)
        margin = universal_floor - combined
        stable = combined < universal_floor
        return {
            "status": "PASS" if stable else "FAIL_EQUAL_DELAY_INSTABILITY",
            "mode": "equal_delay_cor3",
            "combined_dose": round(combined, 6),
            "beta_c": round(universal_floor, 6),
            "margin": round(margin, 6),
            "kappa_max": round(universal_floor / eta - mu_max, 6),
        }

    beta = eta * kappa
    if delta == 1:
        beta_c = 1.0
        cond_beta = beta < 1.0
        cond_mu = True
        if mu_max is not None:
            cond_mu = mu_max < (2.0 / eta + kappa)
        stable = cond_beta and cond_mu
        return {
            "status": "PASS" if stable else "FAIL_DELAY1_INSTABILITY",
            "mode": "delta1_thm1",
            "beta": round(beta, 6),
            "beta_c": beta_c,
            "margin": round(beta_c - beta, 6),
            "mu_max_ceiling": round(2.0 / eta + kappa, 6),
        }

    # delta >= 2: exact oscillatory boundary for binding mode a = 1 - eta * mu_min
    a = 1.0 - eta * mu_min
    if a <= 0.0:
        beta_c = 1.0
        period = None
        residual = 0.0
    elif a >= 1.0:
        beta_c = universal_floor
        theta_star = math.pi / (2.0 * delta + 1.0)
        period = 2.0 * math.pi / theta_star
        z = cmath.exp(1j * theta_star)
        residual = abs(z ** (delta + 1) - a * (z ** delta) + beta_c)
    else:
        lo = math.pi / (2.0 * delta + 1.0)
        hi = math.pi / (delta + 1.0)
        # f(theta) = sin((delta+1)*theta)/sin(delta*theta) strictly decreasing from 1 to 0
        for _ in range(100):
            mid = 0.5 * (lo + hi)
            val = math.sin((delta + 1) * mid) / math.sin(delta * mid)
            if val > a:
                lo = mid
            else:
                hi = mid
        theta_star = 0.5 * (lo + hi)
        beta_c = math.sin(theta_star) / math.sin(delta * theta_star)
        period = 2.0 * math.pi / theta_star
        z = cmath.exp(1j * theta_star)
        residual = abs(z ** (delta + 1) - a * (z ** delta) + beta_c)

    margin = beta_c - beta
    stable = (beta < beta_c) and (residual < 1e-9)
    return {
        "status": "PASS" if stable else "FAIL_OSCILLATORY_INSTABILITY",
        "mode": "delta_ge2_prop2",
        "a_mode": round(a, 6),
        "beta": round(beta, 6),
        "beta_c": round(beta_c, 6),
        "universal_floor": round(universal_floor, 6),
        "margin": round(margin, 6),
        "kappa_max": round(beta_c / eta, 6),
        "oscillation_period_rounds": round(period, 4) if period is not None else None,
        "char_residual": residual,
    }


# =============================================================================
# 6. GREEDY COHERENCE-REDUCTION CORRECTOR PLACEMENT (ITKIN 2026, ALG. 1 & THM. 2)
# =============================================================================

def _invert_matrix_gj(mat: Sequence[Sequence[float]]) -> List[List[float]]:
    """Pure-Python Gauss-Jordan matrix inversion with partial pivoting."""
    n = len(mat)
    aug = [list(map(float, mat[i])) + [1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-14:
            raise ValueError("Singular matrix in Gauss-Jordan inversion")
        if pivot != col:
            aug[col], aug[pivot] = aug[pivot], aug[col]
        piv_val = aug[col][col]
        inv_piv = 1.0 / piv_val
        aug[col] = [x * inv_piv for x in aug[col]]
        for r in range(n):
            if r != col:
                factor = aug[r][col]
                if factor != 0.0:
                    aug[r] = [aug[r][c] - factor * aug[col][c] for c in range(2 * n)]
    return [row[n:] for row in aug]


def _sherman_morrison_pin(inv_m: List[List[float]], idx: int, w: float) -> Tuple[List[List[float]], float]:
    """Exact rank-1 update for adding w * e_idx e_idx^T to M, returning (new_inv, delta_trace)."""
    n = len(inv_m)
    col_vec = [inv_m[r][idx] for r in range(n)]
    diag = inv_m[idx][idx]
    denom = 1.0 + w * diag
    norm_sq = sum(v * v for v in col_vec)
    delta_trace = (w * norm_sq) / denom
    scale = w / denom
    new_inv = [
        [inv_m[r][c] - scale * col_vec[r] * col_vec[c] for c in range(n)]
        for r in range(n)
    ]
    return new_inv, delta_trace


def greedy_corrector_placement_guard(
    *,
    L_g: Sequence[Sequence[float]],
    kappa: float,
    w: float,
    k: int,
    proposed_nodes: Optional[Sequence[int]] = None,
    min_efficiency: float = 0.85,
) -> Dict[str, Any]:
    """
    Deterministic guard for optimal verifier/corrector placement on an agent consensus graph
    (Itkin 2026, arXiv:2606.27409v2 — Eq. 8, Alg. 1, Thm. 2).
    Uses exact Sherman-Morrison marginal coherence reduction Delta_i(R) = w||M(R)^-1 e_i||^2 / (1 + w M^-1_ii)
    and flags suboptimal proposed node allocations.
    """
    n = len(L_g)
    if n == 0 or any(len(row) != n for row in L_g) or kappa < 0.0 or w <= 0.0 or not (1 <= k <= n):
        return {"status": "FAIL_INVALID_INPUT", "reason": "Invalid L_g, kappa, w, or k"}

    M0 = [[float(L_g[r][c]) + (kappa if r == c else 0.0) for c in range(n)] for r in range(n)]
    inv0 = _invert_matrix_gj(M0)
    H0 = sum(inv0[i][i] for i in range(n))

    # Greedy selection
    inv_cur = [row[:] for row in inv0]
    selected: List[int] = []
    step_gains: List[float] = []
    remaining = set(range(n))

    for _ in range(k):
        best_i = -1
        best_delta = -1.0
        for i in sorted(remaining):
            col_vec = [inv_cur[r][i] for r in range(n)]
            delta_i = (w * sum(v * v for v in col_vec)) / (1.0 + w * inv_cur[i][i])
            if delta_i > best_delta:
                best_delta = delta_i
                best_i = i
        inv_cur, actual_delta = _sherman_morrison_pin(inv_cur, best_i, w)
        selected.append(best_i)
        step_gains.append(round(actual_delta, 6))
        remaining.remove(best_i)

    H_greedy = sum(inv_cur[i][i] for i in range(n))
    rho_greedy = H0 - H_greedy
    thm2_factor = 1.0 - ((1.0 - 1.0 / k) ** k)

    flags: List[str] = []
    rho_proposed: Optional[float] = None
    H_proposed: Optional[float] = None
    efficiency: Optional[float] = None

    if proposed_nodes is not None:
        if len(proposed_nodes) != k or len(set(proposed_nodes)) != k or any(
            not (0 <= idx < n) for idx in proposed_nodes
        ):
            flags.append("FAIL_INVALID_PROPOSED_NODES")
        else:
            inv_p = [row[:] for row in inv0]
            for idx in proposed_nodes:
                inv_p, _ = _sherman_morrison_pin(inv_p, idx, w)
            H_proposed = sum(inv_p[i][i] for i in range(n))
            rho_proposed = H0 - H_proposed
            efficiency = rho_proposed / max(rho_greedy, 1e-12)
            if efficiency < min_efficiency:
                flags.append(
                    f"FAIL_SUBOPTIMAL_PLACEMENT: proposed={list(proposed_nodes)} achieves "
                    f"rho={rho_proposed:.6f} ({efficiency*100:.1f}% of greedy {rho_greedy:.6f} on {selected})"
                )

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "H0": round(H0, 6),
        "greedy_nodes": selected,
        "step_gains": step_gains,
        "H_greedy": round(H_greedy, 6),
        "rho_greedy": round(rho_greedy, 6),
        "thm2_guarantee_factor": round(thm2_factor, 6),
        "H_proposed": round(H_proposed, 6) if H_proposed is not None else None,
        "rho_proposed": round(rho_proposed, 6) if rho_proposed is not None else None,
        "efficiency_vs_greedy": round(efficiency, 6) if efficiency is not None else None,
    }


# =============================================================================
# UNIFIED WAVE 145 ENTRYPOINT
# =============================================================================

def run_wave145_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Run all requested Wave 145 guards from a structured task payload."""
    results: Dict[str, Any] = {}
    if "bearing_capacity" in payload:
        results["bearing_capacity"] = geotech_bearing_capacity_guard(**payload["bearing_capacity"])
    if "retaining_wall" in payload:
        results["retaining_wall"] = geotech_retaining_wall_guard(**payload["retaining_wall"])
    if "asme8_ug27" in payload:
        results["asme8_ug27"] = asme8_ug27_shell_guard(**payload["asme8_ug27"])
    if "asme8_ug32" in payload:
        results["asme8_ug32"] = asme8_ug32_head_guard(**payload["asme8_ug32"])
    if "delayed_verification" in payload:
        results["delayed_verification"] = delayed_verification_dose_guard(**payload["delayed_verification"])
    if "corrector_placement" in payload:
        results["corrector_placement"] = greedy_corrector_placement_guard(**payload["corrector_placement"])

    all_pass = all(r.get("status") == "PASS" for r in results.values()) if results else True
    return {"wave": "145_v10.132", "status": "PASS" if all_pass else "FAIL", "results": results}


# =============================================================================
# 12 VERIFIED UNIT SELFTESTS
# =============================================================================

def _run_selftests() -> None:
    passed = 0
    total = 12

    # Test 1: Bearing capacity Benchmark 1B (Vesic eccentric + high WT) PASS
    r1 = geotech_bearing_capacity_guard(
        B_m=2.4, L_m=3.6, Df_m=1.5, c_kpa=10.0, phi_deg=30.0,
        gamma_kn_m3=18.0, gamma_sat_kn_m3=20.0, Dw_m=0.6,
        eB_m=0.2, V_kn=2400.0, method="vesic",
        claimed_qu_kpa=1231.12, claimed_fs=3.693,
    )
    assert r1["status"] == "PASS" and abs(r1["qu_gross_kpa"] - 1231.12) < 0.05, r1
    passed += 1

    # Test 2: Bearing capacity TRAP (forgetting B'=B-2e or using gamma_sat below WT) + EC7 check
    r2_trap = geotech_bearing_capacity_guard(
        B_m=2.4, L_m=3.6, Df_m=1.5, c_kpa=10.0, phi_deg=30.0,
        gamma_kn_m3=18.0, gamma_sat_kn_m3=20.0, Dw_m=0.6,
        eB_m=0.2, V_kn=2400.0, method="vesic",
        claimed_qu_kpa=1655.33, claimed_fs=4.704,
    )
    r2_ec7 = geotech_bearing_capacity_guard(
        B_m=2.4, L_m=3.6, Df_m=1.5, c_kpa=10.0, phi_deg=30.0,
        gamma_kn_m3=18.0, gamma_sat_kn_m3=20.0, Dw_m=0.6,
        eB_m=0.2, V_kn=2400.0, method="ec7",
        claimed_qu_kpa=1030.12,
    )
    assert r2_trap["status"] == "FAIL" and len(r2_trap["flags"]) == 2, r2_trap
    assert r2_ec7["status"] == "PASS" and abs(r2_ec7["Rd_ec7_r2_kn"] - 5297.8) < 0.5, r2_ec7
    passed += 1

    # Test 3: Retaining wall Case A (Drained + surcharge) PASS
    r3 = geotech_retaining_wall_guard(
        H_m=5.0, B_m=3.4, phi_deg=30.0, gamma_kn_m3=18.0,
        sum_V_kn_m=254.10, sum_MR_knm_m=516.62, mu_base=0.50,
        q_surcharge_kpa=15.0,
        claimed_fs_slide=1.271, claimed_fs_ot=2.755,
        claimed_qmax_kpa=128.12, claimed_qmin_kpa=21.35,
    )
    assert r3["status"] == "PASS" and r3["middle_third_ok"] is True, r3
    passed += 1

    # Test 4: Retaining wall TRAP (omitting hydrostatic P_w on Case B + negative tension on Case C)
    r4_b = geotech_retaining_wall_guard(
        H_m=5.0, B_m=3.4, phi_deg=30.0, gamma_kn_m3=18.0, gamma_sat_kn_m3=20.0,
        zw_m=2.0, sum_V_kn_m=264.60, sum_MR_knm_m=541.29, mu_base=0.50,
        q_surcharge_kpa=15.0, claimed_fs_slide=1.499,
    )
    r4_c = geotech_retaining_wall_guard(
        H_m=5.0, B_m=3.4, phi_deg=30.0, gamma_kn_m3=18.0, gamma_sat_kn_m3=20.0,
        zw_m=0.0, sum_V_kn_m=273.00, sum_MR_knm_m=561.03, mu_base=0.50,
        q_surcharge_kpa=15.0, claimed_qmax_kpa=205.23, claimed_qmin_kpa=-44.64,
    )
    assert r4_b["status"] == "FAIL" and abs(r4_b["fs_slide"] - 0.999) < 0.005, r4_b
    assert r4_c["status"] == "FAIL" and r4_c["middle_third_ok"] is False and abs(r4_c["q_max_kpa"] - 222.42) < 0.1, r4_c
    passed += 1

    # Test 5: ASME VIII-1 UG-27 Benchmark 1A (US Customary) & 1B (Metric SI) PASS
    r5a = asme8_ug27_shell_guard(
        P=150.0, R_new=24.0, S=20000.0, E_long=0.85, CA=0.125,
        t_nom=0.375, claimed_t_nom_min=0.339001, claimed_mawp=175.0772,
    )
    r5b = asme8_ug27_shell_guard(
        P=1.03, R_new=610.0, S=138.0, E_long=0.85, CA=3.0,
        t_nom=10.0, claimed_t_nom_min=8.4112, claimed_mawp=1.3304,
    )
    assert r5a["status"] == "PASS" and r5b["status"] == "PASS", (r5a, r5b)
    passed += 1

    # Test 6: ASME VIII-1 UG-27 TRAP (omitting E=0.85 -> -9.51%, or thin-wall without -0.6P near limit -> -21.18%)
    r6_e = asme8_ug27_shell_guard(
        P=150.0, R_new=24.0, S=20000.0, E_long=0.85, CA=0.125,
        claimed_t_nom_min=0.306755,
    )
    r6_thin = asme8_ug27_shell_guard(
        P=6000.0, R_new=24.0, S=20000.0, E_long=0.85, CA=0.125,
        claimed_t_nom_min=8.5147 + 0.125,
    )
    assert r6_e["status"] == "FAIL" and r6_thin["status"] == "FAIL", (r6_e, r6_thin)
    passed += 1

    # Test 7: ASME VIII-1 UG-32 Benchmark 2A (2:1 Ellipsoidal) & 2B (F&D + 80:10 App 1-4(d)) PASS
    r7_ell = asme8_ug32_head_guard(
        head_type="ellipsoidal_2to1", P=150.0, S=20000.0, E=1.0,
        D_new=48.0, CA=0.125, t_nom=0.375,
        claimed_t_corr=0.181073, claimed_t_nom_min=0.306073, claimed_mawp=207.0393,
    )
    r7_fd = asme8_ug32_head_guard(
        head_type="torispherical_fd", P=150.0, S=20000.0, E=1.0,
        L_new=48.0, CA=0.125, claimed_t_corr=0.319669, claimed_t_nom_min=0.444669,
    )
    r7_gen = asme8_ug32_head_guard(
        head_type="torispherical_gen", P=150.0, S=20000.0, E=1.0,
        L_new=38.4, r_knuckle=4.8, CA=0.0, claimed_t_corr=0.209981,
    )
    assert r7_ell["status"] == "PASS" and r7_fd["status"] == "PASS" and r7_gen["status"] == "PASS", (r7_ell, r7_fd, r7_gen)
    passed += 1

    # Test 8: ASME VIII-1 UG-32 TRAP (using R instead of D in 2:1 ellipsoidal -> -50%, omitting 0.885 in F&D -> -43.5%)
    r8_r = asme8_ug32_head_guard(
        head_type="ellipsoidal_2to1", P=150.0, S=20000.0, E=1.0,
        D_new=48.0, CA=0.125, claimed_t_corr=0.090537,
    )
    r8_fd = asme8_ug32_head_guard(
        head_type="torispherical_fd", P=150.0, S=20000.0, E=1.0,
        L_new=48.0, CA=0.125, claimed_t_corr=0.180604,
    )
    assert r8_r["status"] == "FAIL" and r8_fd["status"] == "FAIL", (r8_r, r8_fd)
    passed += 1

    # Test 9: Delayed verification stability PASS (delta=2 & equal_delay tau=2)
    r9a = delayed_verification_dose_guard(eta=0.25, kappa=1.8, delta=2, mu_min=0.4)
    r9b = delayed_verification_dose_guard(eta=0.15, kappa=1.0, delta=2, mu_min=0.2, mu_max=2.5, equal_delay=True)
    assert r9a["status"] == "PASS" and abs(r9a["beta_c"] - 0.646586) < 1e-5, r9a
    assert r9b["status"] == "PASS" and abs(r9b["beta_c"] - 0.618034) < 1e-5, r9b
    passed += 1

    # Test 10: Delayed verification stability FAIL traps (kappa=2.8 at delta=2, latency drift delta=6, equal_delay eta=0.20)
    r10a = delayed_verification_dose_guard(eta=0.25, kappa=2.8, delta=2, mu_min=0.4)
    r10b = delayed_verification_dose_guard(eta=0.50, kappa=1.0, delta=6, mu_min=0.05)
    r10c = delayed_verification_dose_guard(eta=0.20, kappa=1.0, delta=2, mu_min=0.2, mu_max=2.5, equal_delay=True)
    assert r10a["status"] == "FAIL_OSCILLATORY_INSTABILITY", r10a
    assert r10b["status"] == "FAIL_OSCILLATORY_INSTABILITY" and abs(r10b["beta_c"] - 0.254011) < 1e-5, r10b
    assert r10c["status"] == "FAIL_EQUAL_DELAY_INSTABILITY", r10c
    passed += 1

    # Test 11: Greedy corrector placement PASS (4-node chain, k=1 picks [3], k=2 picks [3, 1])
    L_chain = [
        [2.0, -1.0, 0.0, 0.0],
        [-1.0, 2.0, -1.0, 0.0],
        [0.0, -1.0, 2.0, -1.0],
        [0.0, 0.0, -1.0, 1.0],
    ]
    r11a = greedy_corrector_placement_guard(L_g=L_chain, kappa=0.5, w=2.0, k=1, proposed_nodes=[3])
    r11b = greedy_corrector_placement_guard(L_g=L_chain, kappa=0.5, w=2.0, k=2, proposed_nodes=[3, 1])
    assert r11a["status"] == "PASS" and r11a["greedy_nodes"] == [3] and abs(r11a["rho_greedy"] - 0.865451) < 1e-5, r11a
    assert r11b["status"] == "PASS" and r11b["greedy_nodes"] == [3, 1] and abs(r11b["rho_greedy"] - 1.324585) < 1e-5, r11b
    passed += 1

    # Test 12: Greedy corrector placement FAIL trap (naive pin [0] wastes 60% of gain) + unified wrapper
    r12 = run_wave145_guards({
        "corrector_placement": {"L_g": L_chain, "kappa": 0.5, "w": 2.0, "k": 1, "proposed_nodes": [0]},
    })
    assert r12["status"] == "FAIL" and r12["results"]["corrector_placement"]["efficiency_vs_greedy"] < 0.45, r12
    passed += 1

    print(f"WAVE145_SELFTESTS: {passed}/{total} PASS")


if __name__ == "__main__":
    _run_selftests()
