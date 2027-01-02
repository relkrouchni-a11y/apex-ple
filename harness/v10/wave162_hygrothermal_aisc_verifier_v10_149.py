"""
APEX-HERMES v10.149 (Wave 162) — Deterministic Guards for:
  1. Building Envelope Hygrothermal Physics (ISO 6946:2017 & ISO 13788:2012 Glaser Method)
  2. Structural Steel Bolted & Welded Connections (AISC 360 Ch. J — LRFD)
  3. Verifier-Guided Selection Auditing & Zero-Label Budget Pruning
     (Rui et al., Dec 30 2026, arXiv:2612.48338v1, Theorems 3.3, 4.2 & 4.4)

Pure Python 3 stdlib only. Zero external dependencies.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

DELTA_0_AIR = 2.0e-10  # kg / (m * s * Pa), still-air water vapor permeability (ISO 13788)


# =============================================================================
# AXIS 1: ISO 6946 / ISO 13788 HYGROTHERMAL & GLASER CONDENSATION GUARDS
# =============================================================================

def magnus_psat_iso13788(temp_c: float) -> float:
    """ISO 13788 saturation vapor pressure p_sat(T) in Pa (T in deg C)."""
    if temp_c < -100.0 or temp_c > 100.0:
        raise ValueError(f"Temperature {temp_c} C out of valid building physics range (check Kelvin-vs-Celsius trap)")
    if temp_c >= 0.0:
        return 610.5 * math.exp((17.269 * temp_c) / (237.3 + temp_c))
    return 610.5 * math.exp((21.875 * temp_c) / (265.5 + temp_c))


def inverse_magnus_iso13788(pv_pa: float) -> float:
    """Inverse ISO 13788 Magnus formula: dew/frost point temperature in deg C for p_v in Pa."""
    if pv_pa <= 0.0:
        raise ValueError("Partial vapor pressure must be positive")
    ln_r = math.log(pv_pa / 610.5)
    if pv_pa >= 610.5:
        return (237.3 * ln_r) / (17.269 - ln_r)
    return (265.5 * ln_r) / (21.875 - ln_r)


def verify_envelope_thermal_mold_iso13788(
    layers: Sequence[Dict[str, float]],
    t_i_c: float,
    rh_i: float,
    t_e_c: float,
    r_si: float = 0.13,
    r_se: float = 0.04,
    r_si_mold: float = 0.25,
    claimed_r_tot: Optional[float] = None,
    claimed_u: Optional[float] = None,
    claimed_t_si_mold: Optional[float] = None,
    claimed_f_rsi_mold: Optional[float] = None,
    claimed_mold_risk: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Guard 1: ISO 6946 steady-state multi-layer thermal resistance & ISO 13788 mold risk.
    Each layer dict requires: d_m (thickness in m), lambda_w_mk (W/(m*K)).
    Catches:
      - Omitting R_si / R_se boundary-film resistances
      - Thickness unit error (mm passed as m -> 1000x R error)
      - Using R_si = 0.13 instead of 0.25 m2*K/W for ISO 13788 mold check
      - Kelvin-vs-Celsius Magnus trap on p_sat(T)
    """
    if not layers:
        return {"ok": False, "flags": ["EMPTY_LAYERS"]}
    if r_si < 0.0 or r_se < 0.0 or r_si_mold <= 0.0:
        return {"ok": False, "flags": ["INVALID_SURFACE_RESISTANCE"]}
    if not (0.0 < rh_i <= 1.0):
        return {"ok": False, "flags": ["INVALID_RH_I"]}

    flags: List[str] = []
    r_layers = 0.0
    for idx, lyr in enumerate(layers):
        d_m = float(lyr["d_m"])
        lam = float(lyr["lambda_w_mk"])
        if d_m <= 0.0 or lam <= 0.0:
            return {"ok": False, "flags": [f"INVALID_LAYER_{idx}"]}
        if d_m > 2.0:
            flags.append(f"THICKNESS_MM_VS_M_SUSPECT_LAYER_{idx}")
        r_layers += d_m / lam

    r_tot = r_si + r_layers + r_se
    u_val = 1.0 / r_tot
    q_w_m2 = u_val * (t_i_c - t_e_c)
    t_si = t_i_c - q_w_m2 * r_si

    # ISO 13788 mold check uses conservative R_si_mold = 0.25 m2*K/W
    r_tot_mold = r_si_mold + r_layers + r_se
    u_mold = 1.0 / r_tot_mold
    t_si_mold = t_i_c - u_mold * (t_i_c - t_e_c) * r_si_mold
    dt = t_i_c - t_e_c
    f_rsi_mold = (t_si_mold - t_e_c) / dt if abs(dt) > 1e-12 else 1.0

    p_vi = rh_i * magnus_psat_iso13788(t_i_c)
    p_sat_si_mold = magnus_psat_iso13788(t_si_mold)
    rh_si_mold = p_vi / p_sat_si_mold
    t_si_min = inverse_magnus_iso13788(p_vi / 0.80)
    f_rsi_min = (t_si_min - t_e_c) / dt if abs(dt) > 1e-12 else 0.0
    mold_risk = (rh_si_mold >= 0.80) or (f_rsi_mold < f_rsi_min)

    if claimed_r_tot is not None and abs(claimed_r_tot - r_tot) / max(abs(r_tot), 1e-12) > rel_tol:
        if abs(claimed_r_tot - r_layers) / max(abs(r_layers), 1e-12) <= rel_tol:
            flags.append("OMITTED_SURFACE_RESISTANCES_RSI_RSE")
        else:
            flags.append("R_TOT_MISMATCH")

    if claimed_u is not None and abs(claimed_u - u_val) / max(abs(u_val), 1e-12) > rel_tol:
        flags.append("U_VALUE_MISMATCH")

    if claimed_t_si_mold is not None and abs(claimed_t_si_mold - t_si_mold) > max(0.3, rel_tol * abs(t_si_mold)):
        if abs(claimed_t_si_mold - t_si) <= 0.15:
            flags.append("USED_ENERGY_RSI_INSTEAD_OF_MOLD_025")
        else:
            flags.append("T_SI_MOLD_MISMATCH")

    if claimed_f_rsi_mold is not None and abs(claimed_f_rsi_mold - f_rsi_mold) > max(0.015, rel_tol * abs(f_rsi_mold)):
        flags.append("F_RSI_MOLD_MISMATCH")

    if claimed_mold_risk is not None and bool(claimed_mold_risk) != bool(mold_risk):
        flags.append("MOLD_RISK_VERDICT_MISMATCH")

    return {
        "ok": len(flags) == 0,
        "flags": flags,
        "r_layers": r_layers,
        "r_tot": r_tot,
        "u_val": u_val,
        "q_w_m2": q_w_m2,
        "t_si": t_si,
        "r_tot_mold": r_tot_mold,
        "u_mold": u_mold,
        "t_si_mold": t_si_mold,
        "f_rsi_mold": f_rsi_mold,
        "t_si_min": t_si_min,
        "f_rsi_min": f_rsi_min,
        "rh_si_mold": rh_si_mold,
        "mold_risk": mold_risk,
    }


def verify_glaser_interstitial_condensation(
    layers: Sequence[Dict[str, float]],
    t_i_c: float,
    rh_i: float,
    t_e_c: float,
    rh_e: float,
    r_si: float = 0.13,
    r_se: float = 0.04,
    period_days: float = 30.0,
    claimed_condenses: Optional[bool] = None,
    claimed_gc_kg_m2_s: Optional[float] = None,
    claimed_g_period_kg_m2: Optional[float] = None,
    rel_tol: float = 0.03,
) -> Dict[str, Any]:
    """
    Guard 2: ISO 13788 Glaser interstitial condensation profile & single-plane rate g_c.
    Each layer dict requires: d_m (m), lambda_w_mk (W/(m*K)), and either mu (dimensionless)
    or s_d_m (equivalent air layer thickness in m; if s_d_m is given, it overrides mu * d_m
    to support thin vapor barriers with negligible thermal resistance).
    """
    if not layers:
        return {"ok": False, "flags": ["EMPTY_LAYERS"]}
    if not (0.0 < rh_i <= 1.0 and 0.0 < rh_e <= 1.0):
        return {"ok": False, "flags": ["INVALID_RH"]}

    r_list: List[float] = []
    sd_list: List[float] = []
    for idx, lyr in enumerate(layers):
        d_m = float(lyr.get("d_m", 0.0))
        lam = float(lyr.get("lambda_w_mk", 1.0))
        r_i = (d_m / lam) if d_m > 0.0 else 0.0
        if "s_d_m" in lyr and lyr["s_d_m"] is not None:
            sd_i = float(lyr["s_d_m"])
        else:
            mu_i = float(lyr["mu"])
            sd_i = mu_i * d_m
        if r_i < 0.0 or sd_i < 0.0:
            return {"ok": False, "flags": [f"NEGATIVE_LAYER_PARAM_{idx}"]}
        r_list.append(r_i)
        sd_list.append(sd_i)

    r_tot = r_si + sum(r_list) + r_se
    sd_tot = sum(sd_list)
    if sd_tot <= 0.0:
        return {"ok": False, "flags": ["ZERO_TOTAL_SD"]}

    q = (t_i_c - t_e_c) / r_tot
    p_vi = rh_i * magnus_psat_iso13788(t_i_c)
    p_ve = rh_e * magnus_psat_iso13788(t_e_c)

    # Interface planes j = 0 (internal surface) .. n (external surface)
    interfaces: List[Dict[str, float]] = []
    r_cum = r_si
    sd_cum = 0.0
    max_excess = -1e18
    crit_idx = -1

    for j in range(len(layers) + 1):
        t_j = t_i_c - q * r_cum
        psat_j = magnus_psat_iso13788(t_j)
        pv_lin_j = p_vi - (sd_cum / sd_tot) * (p_vi - p_ve)
        excess_j = pv_lin_j - psat_j
        interfaces.append({
            "plane": float(j),
            "r_cum": r_cum,
            "sd_cum": sd_cum,
            "t_c": t_j,
            "p_sat_pa": psat_j,
            "p_v_lin_pa": pv_lin_j,
            "excess_pa": excess_j,
        })
        if 0 < j < len(layers) and excess_j > max_excess:
            max_excess = excess_j
            crit_idx = j
        if j < len(layers):
            r_cum += r_list[j]
            sd_cum += sd_list[j]

    condenses = max_excess > 0.0
    g_in = 0.0
    g_out = 0.0
    g_c = 0.0
    if condenses and crit_idx > 0:
        sd_ic = interfaces[crit_idx]["sd_cum"]
        sd_ce = sd_tot - sd_ic
        psat_c = interfaces[crit_idx]["p_sat_pa"]
        if sd_ic > 0.0 and sd_ce > 0.0:
            g_in = DELTA_0_AIR * (p_vi - psat_c) / sd_ic
            g_out = DELTA_0_AIR * (psat_c - p_ve) / sd_ce
            g_c = max(0.0, g_in - g_out)
    g_period_kg_m2 = g_c * period_days * 86400.0

    flags: List[str] = []
    if claimed_condenses is not None and bool(claimed_condenses) != bool(condenses):
        flags.append("INTERSTITIAL_CONDENSATION_VERDICT_MISMATCH")
    if claimed_gc_kg_m2_s is not None:
        if g_c == 0.0:
            if abs(claimed_gc_kg_m2_s) > 1e-12:
                flags.append("CONDENSATION_RATE_NONZERO_WHEN_DRY")
        elif abs(claimed_gc_kg_m2_s - g_c) / g_c > rel_tol:
            flags.append("CONDENSATION_RATE_GC_MISMATCH")
    if claimed_g_period_kg_m2 is not None:
        if g_period_kg_m2 == 0.0:
            if abs(claimed_g_period_kg_m2) > 1e-6:
                flags.append("ACCUMULATED_CONDENSATION_NONZERO_WHEN_DRY")
        elif abs(claimed_g_period_kg_m2 - g_period_kg_m2) / g_period_kg_m2 > rel_tol:
            flags.append("ACCUMULATED_CONDENSATION_MISMATCH")

    return {
        "ok": len(flags) == 0,
        "flags": flags,
        "r_tot": r_tot,
        "sd_tot": sd_tot,
        "p_vi_pa": p_vi,
        "p_ve_pa": p_ve,
        "condenses": condenses,
        "critical_plane": crit_idx if condenses else None,
        "max_excess_pa": max_excess,
        "g_in_kg_m2_s": g_in,
        "g_out_kg_m2_s": g_out,
        "g_c_kg_m2_s": g_c,
        "g_period_kg_m2": g_period_kg_m2,
        "interfaces": interfaces,
    }


# =============================================================================
# AXIS 2: AISC 360 CH. J STRUCTURAL STEEL CONNECTIONS GUARDS (LRFD, SI)
# =============================================================================

def verify_aisc_fillet_weld_lrfd(
    leg_w_mm: float,
    length_l_mm: float,
    f_exx_mpa: float,
    theta_deg: float = 0.0,
    phi: float = 0.75,
    claimed_rn_kn: Optional[float] = None,
    claimed_phi_rn_kn: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Guard 3: AISC 360 J2.4 / Table J2.5 fillet weld LRFD strength (SI: mm, MPa -> kN).
    Catches:
      - Using leg size w instead of effective throat t_e = (sqrt(2)/2) * w (+41.42% error)
      - Omitting 0.60 shear factor on F_EXX (+66.67% error)
      - Omitting LRFD resistance factor phi = 0.75 (+33.33% error)
      - End-loaded long weld L/w > 100 beta reduction warning (AISC J2.2b Eq. J2-1)
    """
    if leg_w_mm <= 0.0 or length_l_mm <= 0.0 or f_exx_mpa <= 0.0:
        return {"ok": False, "flags": ["INVALID_WELD_INPUT"]}
    if not (0.0 <= theta_deg <= 90.0):
        return {"ok": False, "flags": ["INVALID_THETA_DEG"]}

    beta_len = 1.0
    l_over_w = length_l_mm / leg_w_mm
    l_eff_mm = length_l_mm
    if l_over_w > 300.0:
        l_eff_mm = 180.0 * leg_w_mm
        beta_len = l_eff_mm / length_l_mm
    elif l_over_w > 100.0:
        beta_len = max(0.6, 1.2 - 0.002 * l_over_w)
        l_eff_mm = beta_len * length_l_mm

    t_e_mm = (math.sqrt(2.0) / 2.0) * leg_w_mm
    a_we_mm2 = t_e_mm * l_eff_mm
    theta_rad = math.radians(theta_deg)
    k_ds = 1.0 + 0.50 * (math.sin(theta_rad) ** 1.5)
    f_nw_mpa = 0.60 * f_exx_mpa * k_ds
    rn_kn = (f_nw_mpa * a_we_mm2) / 1000.0
    phi_rn_kn = phi * rn_kn

    flags: List[str] = []
    if claimed_rn_kn is not None and abs(claimed_rn_kn - rn_kn) / rn_kn > rel_tol:
        if abs(claimed_rn_kn - rn_kn * math.sqrt(2.0)) / (rn_kn * math.sqrt(2.0)) <= rel_tol:
            flags.append("USED_LEG_W_INSTEAD_OF_EFFECTIVE_THROAT_0707W")
        elif abs(claimed_rn_kn - rn_kn / 0.60) / (rn_kn / 0.60) <= rel_tol:
            flags.append("OMITTED_060_SHEAR_FACTOR_ON_FEXX")
        else:
            flags.append("WELD_RN_MISMATCH")

    if claimed_phi_rn_kn is not None and abs(claimed_phi_rn_kn - phi_rn_kn) / phi_rn_kn > rel_tol:
        if abs(claimed_phi_rn_kn - rn_kn) / rn_kn <= rel_tol:
            flags.append("OMITTED_LRFD_PHI_075")
        elif abs(claimed_phi_rn_kn - phi_rn_kn * math.sqrt(2.0)) / (phi_rn_kn * math.sqrt(2.0)) <= rel_tol:
            flags.append("USED_LEG_W_INSTEAD_OF_EFFECTIVE_THROAT_0707W")
        elif abs(claimed_phi_rn_kn - phi_rn_kn / 0.60) / (phi_rn_kn / 0.60) <= rel_tol:
            flags.append("OMITTED_060_SHEAR_FACTOR_ON_FEXX")
        else:
            flags.append("WELD_PHI_RN_MISMATCH")

    return {
        "ok": len(flags) == 0,
        "flags": flags,
        "t_e_mm": t_e_mm,
        "l_eff_mm": l_eff_mm,
        "beta_len": beta_len,
        "a_we_mm2": a_we_mm2,
        "k_ds": k_ds,
        "f_nw_mpa": f_nw_mpa,
        "rn_kn": rn_kn,
        "phi_rn_kn": phi_rn_kn,
    }


def verify_aisc_bolted_connection_lrfd(
    bolt_d_mm: float,
    hole_dh_mm: float,
    f_nv_mpa: float,
    n_planes: int,
    n_lines: int,
    n_bolts_per_line: int,
    plate_t_mm: float,
    plate_fy_mpa: float,
    plate_fu_mpa: float,
    pitch_s_mm: float,
    gauge_g_mm: float,
    end_dist_le_mm: float,
    u_bs: float = 1.0,
    dh_net_increment_mm: float = 2.0,
    phi: float = 0.75,
    claimed_bolt_shear_phi_rn_kn: Optional[float] = None,
    claimed_bearing_phi_rn_kn: Optional[float] = None,
    claimed_block_shear_phi_rn_kn: Optional[float] = None,
    claimed_governing_phi_rn_kn: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Guard 4: AISC 360 Ch. J Bolted Connection LRFD (J3.6/J3.7 shear, J3.10/J3.11a
    bearing/tearout, J4.3 Eq. J4-5 block shear rupture). SI: mm, MPa -> kN.
    Catches:
      - Omitting 0.60*Fy*Agv shear-yield cap in block shear Eq. J4-5
      - Omitting +2 mm (B4.3b) net hole increment on Anv/Ant
      - Omitting phi = 0.75 LRFD resistance factor
      - Confusing nominal bearing cap (2.4*d*t*Fu) with tearout (1.2*lc*t*Fu)
    """
    if min(bolt_d_mm, hole_dh_mm, f_nv_mpa, plate_t_mm, plate_fy_mpa, plate_fu_mpa, pitch_s_mm, gauge_g_mm, end_dist_le_mm) <= 0.0:
        return {"ok": False, "flags": ["INVALID_BOLT_CONN_INPUT"]}
    if n_planes < 1 or n_lines < 1 or n_bolts_per_line < 1:
        return {"ok": False, "flags": ["INVALID_BOLT_COUNTS"]}

    n_total_bolts = n_lines * n_bolts_per_line
    # 1. Bolt shear (J3.6 / J3.7)
    a_b_mm2 = math.pi * (bolt_d_mm ** 2) / 4.0
    single_bolt_shear_rn_kn = (f_nv_mpa * a_b_mm2 * n_planes) / 1000.0
    bolt_shear_rn_kn = n_total_bolts * single_bolt_shear_rn_kn
    bolt_shear_phi_rn_kn = phi * bolt_shear_rn_kn

    # 2. Bearing & Tearout (J3.10 / J3.11a, deformation considered)
    lc_end_mm = end_dist_le_mm - 0.5 * hole_dh_mm
    lc_int_mm = pitch_s_mm - hole_dh_mm
    if lc_end_mm <= 0.0 or (n_bolts_per_line > 1 and lc_int_mm <= 0.0):
        return {"ok": False, "flags": ["NONPOSITIVE_CLEAR_DISTANCE_LC"]}

    bearing_cap_kn = (2.4 * bolt_d_mm * plate_t_mm * plate_fu_mpa) / 1000.0
    end_tearout_kn = (1.2 * lc_end_mm * plate_t_mm * plate_fu_mpa) / 1000.0
    int_tearout_kn = (1.2 * lc_int_mm * plate_t_mm * plate_fu_mpa) / 1000.0

    rn_end_bolt_kn = min(end_tearout_kn, bearing_cap_kn)
    rn_int_bolt_kn = min(int_tearout_kn, bearing_cap_kn)
    n_end_bolts = n_lines
    n_int_bolts = n_lines * (n_bolts_per_line - 1)
    bearing_rn_kn = n_end_bolts * rn_end_bolt_kn + n_int_bolts * rn_int_bolt_kn
    bearing_phi_rn_kn = phi * bearing_rn_kn

    # Effective bolt+plate group (AISC 360-22 J3.7 User Note)
    eff_group_rn_kn = (
        n_end_bolts * min(single_bolt_shear_rn_kn, rn_end_bolt_kn)
        + n_int_bolts * min(single_bolt_shear_rn_kn, rn_int_bolt_kn)
    )
    eff_group_phi_rn_kn = phi * eff_group_rn_kn

    # 3. Block shear rupture (J4.3 Eq. J4-5, two outer shear planes for 2-line splice)
    dh_net_mm = hole_dh_mm + dh_net_increment_mm
    l_gv_mm = end_dist_le_mm + (n_bolts_per_line - 1) * pitch_s_mm
    n_shear_planes_block = 2 if n_lines >= 2 else 1
    a_gv_mm2 = n_shear_planes_block * l_gv_mm * plate_t_mm
    a_nv_mm2 = n_shear_planes_block * (l_gv_mm - (n_bolts_per_line - 0.5) * dh_net_mm) * plate_t_mm
    if n_lines >= 2:
        a_nt_mm2 = ((n_lines - 1) * gauge_g_mm - (n_lines - 1) * dh_net_mm) * plate_t_mm
    else:
        a_nt_mm2 = max(0.0, (gauge_g_mm - 0.5 * dh_net_mm) * plate_t_mm)

    if a_nv_mm2 <= 0.0 or a_nt_mm2 <= 0.0:
        return {"ok": False, "flags": ["NONPOSITIVE_BLOCK_SHEAR_NET_AREA"]}

    term_shear_rupture_kn = (0.60 * plate_fu_mpa * a_nv_mm2 + u_bs * plate_fu_mpa * a_nt_mm2) / 1000.0
    term_shear_yield_kn = (0.60 * plate_fy_mpa * a_gv_mm2 + u_bs * plate_fu_mpa * a_nt_mm2) / 1000.0
    block_shear_rn_kn = min(term_shear_rupture_kn, term_shear_yield_kn)
    block_shear_phi_rn_kn = phi * block_shear_rn_kn

    governing_phi_rn_kn = min(bolt_shear_phi_rn_kn, bearing_phi_rn_kn, eff_group_phi_rn_kn, block_shear_phi_rn_kn)

    flags: List[str] = []
    if claimed_bolt_shear_phi_rn_kn is not None and abs(claimed_bolt_shear_phi_rn_kn - bolt_shear_phi_rn_kn) / bolt_shear_phi_rn_kn > rel_tol:
        if abs(claimed_bolt_shear_phi_rn_kn - bolt_shear_rn_kn) / bolt_shear_rn_kn <= rel_tol:
            flags.append("BOLT_SHEAR_OMITTED_PHI_075")
        else:
            flags.append("BOLT_SHEAR_PHI_RN_MISMATCH")

    if claimed_bearing_phi_rn_kn is not None and abs(claimed_bearing_phi_rn_kn - bearing_phi_rn_kn) / bearing_phi_rn_kn > rel_tol:
        flags.append("BEARING_TEAROUT_PHI_RN_MISMATCH")

    if claimed_block_shear_phi_rn_kn is not None and abs(claimed_block_shear_phi_rn_kn - block_shear_phi_rn_kn) / block_shear_phi_rn_kn > rel_tol:
        uncapped_phi_rn = phi * term_shear_rupture_kn
        if term_shear_yield_kn < term_shear_rupture_kn and abs(claimed_block_shear_phi_rn_kn - uncapped_phi_rn) / uncapped_phi_rn <= rel_tol:
            flags.append("BLOCK_SHEAR_OMITTED_SHEAR_YIELD_CAP")
        elif abs(claimed_block_shear_phi_rn_kn - block_shear_rn_kn) / block_shear_rn_kn <= rel_tol:
            flags.append("BLOCK_SHEAR_OMITTED_PHI_075")
        else:
            flags.append("BLOCK_SHEAR_PHI_RN_MISMATCH")

    if claimed_governing_phi_rn_kn is not None and abs(claimed_governing_phi_rn_kn - governing_phi_rn_kn) / governing_phi_rn_kn > rel_tol:
        flags.append("GOVERNING_CONNECTION_STRENGTH_MISMATCH")

    return {
        "ok": len(flags) == 0,
        "flags": flags,
        "bolt_shear_rn_kn": bolt_shear_rn_kn,
        "bolt_shear_phi_rn_kn": bolt_shear_phi_rn_kn,
        "bearing_rn_kn": bearing_rn_kn,
        "bearing_phi_rn_kn": bearing_phi_rn_kn,
        "eff_group_phi_rn_kn": eff_group_phi_rn_kn,
        "a_gv_mm2": a_gv_mm2,
        "a_nv_mm2": a_nv_mm2,
        "a_nt_mm2": a_nt_mm2,
        "term_shear_rupture_kn": term_shear_rupture_kn,
        "term_shear_yield_kn": term_shear_yield_kn,
        "block_shear_rn_kn": block_shear_rn_kn,
        "block_shear_phi_rn_kn": block_shear_phi_rn_kn,
        "governing_phi_rn_kn": governing_phi_rn_kn,
    }


# =============================================================================
# AXIS 3: VERIFIER-GUIDED SELECTION AUDITING & ZERO-LABEL BUDGET PRUNING
# (Rui et al., Dec 30 2026, arXiv:2612.48338v1, Theorems 3.3, 4.2 & 4.4)
# =============================================================================

def _hypergeom_hit(n_pool: int, m_pos: int, k: int) -> float:
    if k <= 0 or m_pos <= 0:
        return 0.0
    if k > n_pool - m_pos:
        return 1.0
    return 1.0 - math.comb(n_pool - m_pos, k) / math.comb(n_pool, k)


def _hypergeom_tail(n_pool: int, n_w: int, k: int, j: int) -> float:
    if j <= 0:
        return 1.0
    hi = min(k, n_w)
    if j > hi:
        return 0.0
    denom = math.comb(n_pool, k)
    return sum(math.comb(n_w, x) * math.comb(n_pool - n_w, k - x) for x in range(j, hi + 1)) / denom


def _rank_weights(n_pool: int, k: int) -> List[float]:
    denom = math.comb(n_pool, k)
    return [math.comb(n_pool - i, k - 1) / denom if (n_pool - i >= k - 1) else 0.0 for i in range(1, n_pool + 1)]


def _tv_distance(w_k: Sequence[float], w_j: Sequence[float]) -> float:
    return 0.5 * sum(abs(a - b) for a, b in zip(w_k, w_j))


def gate_fixed_verifier_cascade_ceiling(
    tasks: Sequence[Tuple[int, int, int, int, float, float]],
    k_budget: int,
    lam: float = 0.0,
) -> Dict[str, Any]:
    """
    Guard 5 (Rui et al., arXiv:2612.48338v1, Theorem 3.3 Eqs. 3-5):
    Computes exact fixed-gate reranking ceiling A_best(K), three-way error decomposition
    (M_K missed opportunity, E_K false-stop blockage, D_K selection dilution),
    scaling ceiling delta_ceil(K) = A_best(K) - A_W(1), and incumbent dominance
    delta_inc_lam(K) vs Always-Slow.
    tasks: sequence of (N, n_W, n_G, n_cap, p_t, cost_diff_vs_slow).
    """
    if not tasks or k_budget < 1:
        return {"ok": False, "flags": ["INVALID_CASCADE_INPUT"]}

    t_count = len(tasks)
    m_k = e_k = d_k = a_w_1 = a_w_k = a_best_k = a_o_k = inc_lam = 0.0
    for n_pool, n_w, n_g, n_cap, p_t, cost_diff in tasks:
        if not (0 <= n_cap <= min(n_w, n_g) and max(n_w, n_g) <= n_pool and k_budget <= n_pool):
            return {"ok": False, "flags": ["INVALID_TASK_COUNTS"]}
        fw_k = _hypergeom_hit(n_pool, n_w, k_budget)
        fg_k = _hypergeom_hit(n_pool, n_g, k_budget)
        fc_k = _hypergeom_hit(n_pool, n_cap, k_budget)
        fw_1 = _hypergeom_hit(n_pool, n_w, 1)
        r_t = (n_cap / n_w) if n_w > 0 else 0.0

        m_k += (fg_k - fc_k) * (1.0 - p_t)
        e_k += (fw_k - fc_k) * p_t
        d_k += fc_k - fw_k * r_t
        a_w_1 += fw_1 * r_t + (1.0 - fw_1) * p_t
        a_w_k += fw_k * r_t + (1.0 - fw_k) * p_t
        a_best_k += fc_k + (1.0 - fw_k) * p_t
        a_o_k += fg_k + (1.0 - fg_k) * p_t
        inc_lam += fc_k - fw_k * p_t - lam * cost_diff

    m_k /= t_count
    e_k /= t_count
    d_k /= t_count
    a_w_1 /= t_count
    a_w_k /= t_count
    a_best_k /= t_count
    a_o_k /= t_count
    inc_lam /= t_count
    delta_ceil = a_best_k - a_w_1
    decomp_err = abs((a_o_k - a_w_k) - (m_k + d_k + e_k))

    flags: List[str] = []
    if decomp_err > 1e-9:
        flags.append("DECOMPOSITION_IDENTITY_VIOLATION")
    if delta_ceil < 0.0:
        flags.append("SCALING_TO_K_PROVABLY_DEGRADES_ALL_FIXED_GATE_RERANKERS")
    if inc_lam < 0.0:
        flags.append("ALWAYS_SLOW_STRICTLY_DOMINATES_CASCADE")
    if e_k > d_k and e_k > 0.0:
        flags.append("FALSE_STOP_BLOCKAGE_DOMINATES_REPAIR_GATE_BEFORE_RERANKING")

    return {
        "ok": delta_ceil >= 0.0 and inc_lam >= 0.0 and decomp_err <= 1e-9,
        "flags": flags,
        "A_W_1": a_w_1,
        "A_W_K": a_w_k,
        "A_best_K": a_best_k,
        "A_O_K": a_o_k,
        "M_K": m_k,
        "E_K": e_k,
        "D_K": d_k,
        "delta_ceil": delta_ceil,
        "delta_inc_lam": inc_lam,
        "allow_scale_K": delta_ceil >= 0.0,
        "allow_over_slow": inc_lam >= 0.0,
        "repair_gate_first": e_k > d_k and e_k > 0.0,
        "decomp_err": decomp_err,
    }


def prune_dominated_budgets_and_fhaudit(
    n_pool: int,
    budget_costs: Dict[int, float],
    lam: float,
    fh_observations: Optional[Iterable[Tuple[int, int, int, int, int, float]]] = None,
    stakes_pos: Optional[Sequence[float]] = None,
    stakes_neg: Optional[Sequence[float]] = None,
    weights: Optional[Sequence[float]] = None,
    delta: float = 0.05,
    mode: str = "scale",
) -> Dict[str, Any]:
    """
    Guard 6 (Rui et al., arXiv:2612.48338v1, Theorem 4.4(i) & Theorem 4.2):
    - Zero-label TV-Cost pruning eliminates test-time budgets k strictly dominated on
      every binary pool whenever lam * (cost(k) - cost(j)) > TV(w_k, w_j).
    - Optional First-Hit Maclaurin e-value sign certification (threshold 2/delta).
    """
    if n_pool < 1 or not budget_costs or lam < 0.0:
        return {"ok": False, "flags": ["INVALID_PRUNE_INPUT"]}
    for k in budget_costs:
        if k < 1 or k > n_pool:
            return {"ok": False, "flags": [f"INVALID_BUDGET_K_{k}"]}

    w_map = {k: _rank_weights(n_pool, k) for k in budget_costs}
    survivors: List[int] = []
    pruned: List[int] = []
    dominators: Dict[int, List[int]] = {}
    for k in sorted(budget_costs):
        doms = [
            j for j in sorted(budget_costs)
            if j != k and lam * (budget_costs[k] - budget_costs[j]) > _tv_distance(w_map[k], w_map[j])
        ]
        dominators[k] = doms
        if doms:
            pruned.append(k)
        else:
            survivors.append(k)

    cert = None
    e_pos_val = None
    e_neg_val = None
    thresh = 2.0 / delta
    flags: List[str] = []

    if fh_observations is not None:
        if not stakes_pos or not stakes_neg or not weights or not (len(stakes_pos) == len(stakes_neg) == len(weights)):
            return {"ok": False, "flags": ["INVALID_FH_AUDIT_STAKES"]}
        e_pos = [1.0] * len(weights)
        e_neg = [1.0] * len(weights)
        for n_p, k_b, n_w, l_t, p_t, d_t in fh_observations:
            if n_w == 0:
                d_mark = 0.0 if mode == "scale" else -d_t
            else:
                beta = _hypergeom_tail(n_p, n_w, k_b, l_t)
                q_t = _hypergeom_hit(n_p, n_w, k_b)
                a_t = n_w / n_p
                if mode == "scale":
                    d_mark = beta - a_t * (1.0 if l_t == 1 else 0.0) - (q_t - a_t) * p_t
                else:
                    d_mark = beta - q_t * p_t - d_t
            for idx in range(len(weights)):
                fp = 1.0 + stakes_pos[idx] * d_mark
                fn = 1.0 - stakes_neg[idx] * d_mark
                if fp < 0.0 or fn < 0.0:
                    return {"ok": False, "flags": ["FH_AUDIT_STAKE_VIOLATES_NONNEGATIVITY"]}
                e_pos[idx] *= fp
                e_neg[idx] *= fn
        e_pos_val = sum(w * v for w, v in zip(weights, e_pos))
        e_neg_val = sum(w * v for w, v in zip(weights, e_neg))
        if e_pos_val >= thresh and e_neg_val < thresh:
            cert = "+"
        elif e_neg_val >= thresh and e_pos_val < thresh:
            cert = "-"
        else:
            cert = "ABSTAIN"
        if cert == "-":
            flags.append("FH_AUDIT_CERTIFIED_NEGATIVE_GAIN")

    return {
        "ok": len(flags) == 0,
        "flags": flags,
        "survivors": survivors,
        "pruned": pruned,
        "dominators": dominators,
        "fh_cert": cert,
        "E_pos": e_pos_val,
        "E_neg": e_neg_val,
        "threshold": thresh,
    }


# =============================================================================
# DISPATCHER
# =============================================================================

def run_wave162_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified Wave 162 (v10.149) dispatcher across all 6 guards."""
    results: Dict[str, Any] = {}
    all_ok = True
    if "envelope_mold" in payload:
        res = verify_envelope_thermal_mold_iso13788(**payload["envelope_mold"])
        results["envelope_mold"] = res
        all_ok = all_ok and res["ok"]
    if "glaser" in payload:
        res = verify_glaser_interstitial_condensation(**payload["glaser"])
        results["glaser"] = res
        all_ok = all_ok and res["ok"]
    if "fillet_weld" in payload:
        res = verify_aisc_fillet_weld_lrfd(**payload["fillet_weld"])
        results["fillet_weld"] = res
        all_ok = all_ok and res["ok"]
    if "bolted_conn" in payload:
        res = verify_aisc_bolted_connection_lrfd(**payload["bolted_conn"])
        results["bolted_conn"] = res
        all_ok = all_ok and res["ok"]
    if "cascade_ceiling" in payload:
        res = gate_fixed_verifier_cascade_ceiling(**payload["cascade_ceiling"])
        results["cascade_ceiling"] = res
        all_ok = all_ok and res["ok"]
    if "tv_prune_fhaudit" in payload:
        res = prune_dominated_budgets_and_fhaudit(**payload["tv_prune_fhaudit"])
        results["tv_prune_fhaudit"] = res
        all_ok = all_ok and res["ok"]
    return {"ok": all_ok, "wave": 162, "version": "v10.149", "results": results}


# =============================================================================
# 12 UNIT SELFTESTS
# =============================================================================

def _run_selftests() -> None:
    bm1_wall = [
        {"d_m": 0.0125, "lambda_w_mk": 0.250, "mu": 8.0},
        {"d_m": 0.2000, "lambda_w_mk": 1.750, "mu": 100.0},
        {"d_m": 0.1200, "lambda_w_mk": 0.038, "mu": 1.0},
        {"d_m": 0.0150, "lambda_w_mk": 0.800, "mu": 20.0},
    ]

    # T1: BM1 Exterior-insulated wall thermal & ISO 13788 mold check PASS
    r1 = verify_envelope_thermal_mold_iso13788(
        layers=bm1_wall, t_i_c=20.0, rh_i=0.50, t_e_c=0.0,
        claimed_r_tot=3.51093, claimed_u=0.28482, claimed_t_si_mold=18.6229,
        claimed_f_rsi_mold=0.93115, claimed_mold_risk=False,
    )
    assert r1["ok"], f"T1 failed: {r1}"
    assert abs(r1["r_tot"] - 3.51093) < 1e-4
    assert abs(r1["f_rsi_min"] - 0.63123) < 1e-4
    print("PASS T1_envelope_bm1_thermal_mold")

    # T2: Trap — omitting R_si/R_se and using R_si=0.13 for mold check caught
    r2 = verify_envelope_thermal_mold_iso13788(
        layers=bm1_wall, t_i_c=20.0, rh_i=0.50, t_e_c=0.0,
        claimed_r_tot=3.34093, claimed_t_si_mold=19.2595,
    )
    assert not r2["ok"]
    assert "OMITTED_SURFACE_RESISTANCES_RSI_RSE" in r2["flags"]
    assert "USED_ENERGY_RSI_INSTEAD_OF_MOLD_025" in r2["flags"]
    print("PASS T2_envelope_surface_resistance_traps")

    # T3: BM2A Interior-insulated wall Glaser interstitial condensation PASS (2.0040 kg/m2 over 30d)
    bm2a_wall = [
        {"d_m": 0.0125, "lambda_w_mk": 0.250, "mu": 8.0},
        {"d_m": 0.0800, "lambda_w_mk": 0.038, "mu": 1.0},
        {"d_m": 0.2000, "lambda_w_mk": 1.750, "mu": 100.0},
        {"d_m": 0.0150, "lambda_w_mk": 0.800, "mu": 20.0},
    ]
    r3 = verify_glaser_interstitial_condensation(
        layers=bm2a_wall, t_i_c=20.0, rh_i=0.55, t_e_c=-2.0, rh_e=0.85,
        claimed_condenses=True, claimed_g_period_kg_m2=2.0040,
    )
    assert r3["ok"], f"T3 failed: {r3}"
    assert r3["critical_plane"] == 2
    assert abs(r3["g_period_kg_m2"] - 2.0040) < 0.01
    print("PASS T3_glaser_bm2a_interior_condensation")

    # T4: BM2B Exterior-insulated wall dry + PE vapor barrier fix on BM2A dry
    bm2b_wall = [
        {"d_m": 0.0125, "lambda_w_mk": 0.250, "mu": 8.0},
        {"d_m": 0.2000, "lambda_w_mk": 1.750, "mu": 100.0},
        {"d_m": 0.0800, "lambda_w_mk": 0.038, "mu": 1.0},
        {"d_m": 0.0150, "lambda_w_mk": 0.800, "mu": 20.0},
    ]
    r4a = verify_glaser_interstitial_condensation(
        layers=bm2b_wall, t_i_c=20.0, rh_i=0.55, t_e_c=-2.0, rh_e=0.85,
        claimed_condenses=False, claimed_g_period_kg_m2=0.0,
    )
    assert r4a["ok"] and not r4a["condenses"]
    bm2a_with_pe = [bm2a_wall[0], {"d_m": 0.0, "lambda_w_mk": 1.0, "s_d_m": 100.0}] + bm2a_wall[1:]
    r4b = verify_glaser_interstitial_condensation(
        layers=bm2a_with_pe, t_i_c=20.0, rh_i=0.55, t_e_c=-2.0, rh_e=0.85,
        claimed_condenses=False,
    )
    assert r4b["ok"] and not r4b["condenses"]
    print("PASS T4_glaser_bm2b_dry_and_pe_vapor_barrier")

    # T5: AISC Fillet Weld BM1 (longitudinal 0 deg & transverse 90 deg) PASS
    r5_long = verify_aisc_fillet_weld_lrfd(
        leg_w_mm=8.0, length_l_mm=200.0, f_exx_mpa=480.0, theta_deg=0.0,
        claimed_rn_kn=325.835, claimed_phi_rn_kn=244.376,
    )
    r5_trans = verify_aisc_fillet_weld_lrfd(
        leg_w_mm=8.0, length_l_mm=200.0, f_exx_mpa=480.0, theta_deg=90.0,
        claimed_rn_kn=488.752, claimed_phi_rn_kn=366.564,
    )
    assert r5_long["ok"] and r5_trans["ok"]
    print("PASS T5_aisc_fillet_weld_bm1_long_trans")

    # T6: AISC Fillet Weld traps caught (leg w instead of 0.707w, missing 0.60, missing phi=0.75)
    r6a = verify_aisc_fillet_weld_lrfd(8.0, 200.0, 480.0, 0.0, claimed_phi_rn_kn=244.376 * math.sqrt(2.0))
    r6b = verify_aisc_fillet_weld_lrfd(8.0, 200.0, 480.0, 0.0, claimed_phi_rn_kn=244.376 / 0.60)
    r6c = verify_aisc_fillet_weld_lrfd(8.0, 200.0, 480.0, 0.0, claimed_phi_rn_kn=325.835)
    assert "USED_LEG_W_INSTEAD_OF_EFFECTIVE_THROAT_0707W" in r6a["flags"]
    assert "OMITTED_060_SHEAR_FACTOR_ON_FEXX" in r6b["flags"]
    assert "OMITTED_LRFD_PHI_075" in r6c["flags"]
    print("PASS T6_aisc_fillet_weld_traps")

    # T7: AISC Bolted Splice BM2 (6x M22 A325M double lap, A572 Gr. 50) PASS
    r7 = verify_aisc_bolted_connection_lrfd(
        bolt_d_mm=22.0, hole_dh_mm=24.0, f_nv_mpa=370.0, n_planes=2,
        n_lines=2, n_bolts_per_line=3, plate_t_mm=16.0, plate_fy_mpa=345.0,
        plate_fu_mpa=450.0, pitch_s_mm=70.0, gauge_g_mm=110.0, end_dist_le_mm=40.0,
        claimed_bolt_shear_phi_rn_kn=1265.842, claimed_bearing_phi_rn_kn=1503.360,
        claimed_block_shear_phi_rn_kn=1198.800, claimed_governing_phi_rn_kn=1198.800,
    )
    assert r7["ok"], f"T7 failed: {r7}"
    assert abs(r7["eff_group_phi_rn_kn"] - 1206.775) < 0.05
    print("PASS T7_aisc_bolted_splice_bm2")

    # T8: AISC Block Shear Trap — omitting 0.60*Fy*Agv shear-yield cap on A36 plate (s=85, le=45)
    r8 = verify_aisc_bolted_connection_lrfd(
        bolt_d_mm=22.0, hole_dh_mm=24.0, f_nv_mpa=370.0, n_planes=2,
        n_lines=2, n_bolts_per_line=3, plate_t_mm=16.0, plate_fy_mpa=250.0,
        plate_fu_mpa=400.0, pitch_s_mm=85.0, gauge_g_mm=110.0, end_dist_le_mm=45.0,
        claimed_block_shear_phi_rn_kn=0.75 * 1689.60,
    )
    assert not r8["ok"]
    assert "BLOCK_SHEAR_OMITTED_SHEAR_YIELD_CAP" in r8["flags"]
    assert abs(r8["block_shear_rn_kn"] - 1569.60) < 0.1
    print("PASS T8_aisc_block_shear_yield_cap_trap")

    # T9: Rui et al. Theorem 3.3 FAIL Trap — unfixable cascade (delta_ceil = -0.2, E_K = 0.45)
    r9 = gate_fixed_verifier_cascade_ceiling(
        tasks=[(4, 2, 1, 0, 0.9, 1.0), (4, 1, 1, 1, 0.9, 1.0)], k_budget=3, lam=0.0,
    )
    assert not r9["ok"]
    assert abs(r9["delta_ceil"] - (-0.2)) < 1e-9
    assert abs(r9["E_K"] - 0.45) < 1e-9
    assert r9["repair_gate_first"]
    assert "SCALING_TO_K_PROVABLY_DEGRADES_ALL_FIXED_GATE_RERANKERS" in r9["flags"]
    print("PASS T9_rui2026_cascade_ceiling_fail_trap")

    # T10: Rui et al. Theorem 3.3 PASS — beneficial cascade (delta_ceil = +0.2, delta_inc_lam = +0.375)
    r10 = gate_fixed_verifier_cascade_ceiling(
        tasks=[(4, 2, 2, 2, 0.2, 0.5), (4, 0, 1, 0, 0.2, 0.5)], k_budget=3, lam=0.05,
    )
    assert r10["ok"], f"T10 failed: {r10}"
    assert abs(r10["delta_ceil"] - 0.2) < 1e-9
    assert abs(r10["delta_inc_lam"] - 0.375) < 1e-9
    print("PASS T10_rui2026_cascade_ceiling_pass")

    # T11: Rui et al. Theorem 4.4(i) Zero-Label TV-Cost Pruning + Theorem 4.2 FH-Audit
    # Repeat 10 negative miss observations (N=8, K=4, n_W=3, L_t=inf, P_t=1 -> D_scale=-0.553571)
    # With stake=1.0, (1 + 0.553571)^10 = 82.58 >= 40.0 -> certifies "-"
    obs_neg = [(8, 4, 3, 999999, 1, 0.0)] * 10
    r11 = prune_dominated_budgets_and_fhaudit(
        n_pool=32, budget_costs={1: 1.0, 8: 8.0, 16: 16.0, 32: 32.0}, lam=0.05,
        fh_observations=obs_neg, stakes_pos=[1.0], stakes_neg=[1.0], weights=[1.0], delta=0.05, mode="scale",
    )
    assert r11["survivors"] == [1, 8] and r11["pruned"] == [16, 32]
    assert r11["fh_cert"] == "-" and r11["E_neg"] >= 40.0
    assert "FH_AUDIT_CERTIFIED_NEGATIVE_GAIN" in r11["flags"]
    print("PASS T11_rui2026_tv_prune_and_fhaudit_cert")

    # T12: Unified Wave 162 Dispatcher E2E PASS
    r12 = run_wave162_guards({
        "envelope_mold": {"layers": bm1_wall, "t_i_c": 20.0, "rh_i": 0.50, "t_e_c": 0.0, "claimed_u": 0.28482},
        "glaser": {"layers": bm2b_wall, "t_i_c": 20.0, "rh_i": 0.55, "t_e_c": -2.0, "rh_e": 0.85, "claimed_condenses": False},
        "fillet_weld": {"leg_w_mm": 8.0, "length_l_mm": 200.0, "f_exx_mpa": 480.0, "theta_deg": 90.0, "claimed_phi_rn_kn": 366.564},
        "bolted_conn": {
            "bolt_d_mm": 22.0, "hole_dh_mm": 24.0, "f_nv_mpa": 370.0, "n_planes": 2,
            "n_lines": 2, "n_bolts_per_line": 3, "plate_t_mm": 16.0, "plate_fy_mpa": 345.0,
            "plate_fu_mpa": 450.0, "pitch_s_mm": 70.0, "gauge_g_mm": 110.0, "end_dist_le_mm": 40.0,
            "claimed_governing_phi_rn_kn": 1198.800,
        },
        "cascade_ceiling": {"tasks": [(4, 2, 2, 2, 0.2, 0.5), (4, 0, 1, 0, 0.2, 0.5)], "k_budget": 3, "lam": 0.05},
        "tv_prune_fhaudit": {"n_pool": 32, "budget_costs": {1: 1.0, 8: 8.0, 16: 16.0, 32: 32.0}, "lam": 0.05},
    })
    assert r12["ok"], f"T12 failed: {r12}"
    print("PASS T12_wave162_dispatcher_e2e")
    print("ALL 12/12 WAVE 162 (v10.149) SELFTESTS PASSED")


if __name__ == "__main__":
    _run_selftests()
