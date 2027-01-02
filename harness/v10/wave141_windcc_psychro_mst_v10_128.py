"""APEX-HERMES v10.128 (Wave 141) — Deterministic Physics & Agent Certification Guards.

Pure-Python stdlib guards covering three verified external domains:
1. ASCE/SEI 7-22 Chapters 26 & 30 Wind Loads (C&C vs MWFRS, K_d relocation,
   recalibrated K_z = 2.41*(z/z_g)^(2/alpha), §30.2.2 ±16.0 psf minimum,
   and Fig. 30.3-2A low-slope roof zones & log-linear GC_p).
2. ASHRAE Handbook—Fundamentals Ch. 1 Psychrometrics & Moist-Air HVAC
   (Hyland-Wexler p_ws, altitude barometric pressure, cooling coil total/sensible/SHR
   mass-energy balance, and dry-air-mass adiabatic mixing vs volumetric trap).
3. Post-Hoc Trajectory-Risk Certification (Zhenpeng Li, arXiv:2608.05199v1):
   Hunter-Worsley Kruskal MST trajectory-risk upper bound (Theorem 6),
   homogeneous L2=0 degeneracy threshold K_+(alpha, rho), and 3-stage Frechet
   triple-overlap feasibility guard (Eq. 31).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# Axis 1: ASCE/SEI 7-22 Chapters 26 & 30 — Wind Loads (C&C vs MWFRS)
# ---------------------------------------------------------------------------

_ASCE722_EXPOSURE_PARAMS: Dict[str, Tuple[float, float]] = {
    "B": (7.5, 3280.0),
    "C": (9.8, 2460.0),
    "D": (11.5, 1935.0),
}

_ASCE722_GCPI_MAG: Dict[str, float] = {
    "enclosed": 0.18,
    "partially_enclosed": 0.55,
    "partially_open": 0.18,
    "open": 0.00,
}


def asce722_kz(z_ft: float, exposure: str) -> float:
    """ASCE 7-22 Table 26.10-1 velocity pressure exposure coefficient K_z."""
    exp_key = exposure.strip().upper()
    if exp_key not in _ASCE722_EXPOSURE_PARAMS:
        raise ValueError(f"Unsupported exposure category: {exposure}")
    alpha, z_g = _ASCE722_EXPOSURE_PARAMS[exp_key]
    z_eff = max(float(z_ft), 15.0)
    z_eff = min(z_eff, z_g)
    return 2.41 * ((z_eff / z_g) ** (2.0 / alpha))


def asce722_ke(elevation_ft: float) -> float:
    """ASCE 7-22 Table 26.9-1 ground elevation factor K_e."""
    return math.exp(-0.0000362 * float(elevation_ft))


def asce722_wind_cc_guard(
    v_mph: float,
    h_ft: float,
    exposure: str,
    enclosure: str,
    gc_p: float,
    k_zt: float = 1.0,
    elevation_ft: float = 0.0,
    k_d: float = 0.85,
    claimed_p_psf: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """ASCE/SEI 7-22 Ch. 26 & 30 C&C net design wind pressure guard.

    Enforces:
    - Eq. 26.10-1: q_h = 0.00256 * K_h * K_zt * K_e * V^2 (K_d NOT inside q_h).
    - Eq. 30.3-1:  p = q_h * K_d * [GC_p - GC_pi], choosing worst-case sign of GC_pi
      matching the sign of GC_p (suction pairs with +GC_pi; positive pairs with -GC_pi).
    - §30.2.2:     |p_design| >= 16.0 psf mandatory C&C minimum.
    """
    enc_key = enclosure.strip().lower().replace(" ", "_").replace("-", "_")
    if enc_key not in _ASCE722_GCPI_MAG:
        raise ValueError(f"Unsupported enclosure classification: {enclosure}")

    k_h = asce722_kz(h_ft, exposure)
    k_e = asce722_ke(elevation_ft)
    q_h = 0.00256 * k_h * float(k_zt) * k_e * (float(v_mph) ** 2)
    gc_pi_mag = _ASCE722_GCPI_MAG[enc_key]

    # Worst-case GC_pi sign amplifies |GC_p - GC_pi|
    if gc_p < 0.0:
        gc_pi_governing = +gc_pi_mag
    else:
        gc_pi_governing = -gc_pi_mag

    p_raw = q_h * float(k_d) * (float(gc_p) - gc_pi_governing)
    min_governed = abs(p_raw) < 16.0
    if min_governed:
        p_design = -16.0 if p_raw < 0.0 else 16.0
    else:
        p_design = p_raw

    # Diagnostic trap values for error attribution
    p_no_kd = p_raw / float(k_d) if k_d > 0 else p_raw
    p_double_kd = p_raw * float(k_d)
    p_wrong_gcpi_sign = q_h * float(k_d) * (float(gc_p) + gc_pi_governing)

    flags: List[str] = []
    status = "PASS"
    rel_err: Optional[float] = None

    if min_governed:
        flags.append("MIN_16_PSF_FLOOR_ACTIVE")

    if claimed_p_psf is not None:
        rel_err = abs(float(claimed_p_psf) - p_design) / max(abs(p_design), 1e-9)
        if abs(float(claimed_p_psf)) < 16.0 - 1e-6:
            flags.append("VIOLATES_SEC_30_2_2_MIN_16_PSF")
        if abs(float(claimed_p_psf) - p_no_kd) / max(abs(p_no_kd), 1e-9) < 0.015:
            flags.append("TRAP_OMITTED_KD_722_MIGRATION")
        if abs(float(claimed_p_psf) - p_double_kd) / max(abs(p_double_kd), 1e-9) < 0.015:
            flags.append("TRAP_DOUBLE_COUNTED_KD")
        if (
            gc_pi_mag > 0
            and abs(float(claimed_p_psf) - p_wrong_gcpi_sign) / max(abs(p_wrong_gcpi_sign), 1e-9)
            < 0.015
        ):
            flags.append("TRAP_WRONG_GCPI_SIGN")
        if rel_err > rel_tol:
            status = "FAIL"

    return {
        "guard": "asce722_wind_cc_guard",
        "status": status,
        "k_h": round(k_h, 6),
        "k_e": round(k_e, 6),
        "q_h_psf": round(q_h, 4),
        "q_h_kd_psf": round(q_h * float(k_d), 4),
        "gc_pi_governing": gc_pi_governing,
        "p_raw_psf": round(p_raw, 4),
        "p_design_psf": round(p_design, 4),
        "min_16_psf_governed": min_governed,
        "rel_error": None if rel_err is None else round(rel_err, 6),
        "flags": flags,
    }


def asce722_roof_zone_gcp_guard(
    h_ft: float,
    b_least_ft: float,
    roof_slope_deg: float,
    zone: str,
    effective_wind_area_ft2: float,
    claimed_gcp: Optional[float] = None,
    abs_tol: float = 0.03,
) -> Dict[str, Any]:
    """ASCE/SEI 7-22 Fig. 30.3-2A low-slope roof zone geometry and log-linear GC_p guard."""
    h = float(h_ft)
    b_least = float(b_least_ft)
    area = float(effective_wind_area_ft2)
    z_norm = zone.strip().upper()

    if roof_slope_deg <= 7.0:
        geometry_mode = "LOW_SLOPE_FIG_30_3_2A"
        zone_geom = {
            "zone3_corner_ft": (round(0.6 * h, 4), round(0.2 * h, 4)),
            "zone2_perimeter_width_ft": round(0.6 * h, 4),
            "zone1_outer_width_ft": round(0.6 * h, 4),
            "zone1_prime_inset_ft": round(1.2 * h, 4),
        }
    else:
        geometry_mode = "SLOPED_OR_WALL_END_ZONE_A"
        a_ft = max(min(0.1 * b_least, 0.4 * h), max(0.04 * b_least, 3.0))
        zone_geom = {"end_zone_a_ft": round(a_ft, 4)}

    a_clamped = min(max(area, 10.0), 500.0)
    log_a = math.log10(a_clamped)

    # Negative (suction) GC_p for low-slope roofs (h <= 60 ft, Fig. 30.3-2A)
    if z_norm in ("1'", "1P", "1_PRIME"):
        gc_p = -0.9 if area <= 10.0 else (-0.9 if area <= 500.0 else -0.9)
    elif z_norm == "1":
        if area <= 10.0:
            gc_p = -1.7
        elif area >= 500.0:
            gc_p = -1.0
        else:
            # Log-linear interpolation between (10, -1.7) and (500, -1.0)
            gc_p = -1.7 + (0.7 / math.log10(50.0)) * (log_a - 1.0)
    elif z_norm == "2":
        if area <= 10.0:
            gc_p = -2.3
        elif area >= 500.0:
            gc_p = -1.1
        else:
            gc_p = -3.0063 + 0.7063 * log_a
    elif z_norm == "3":
        if area <= 10.0:
            gc_p = -3.2
        elif area >= 500.0:
            gc_p = -1.1
        else:
            gc_p = -4.4360 + 1.2360 * log_a
    else:
        raise ValueError(f"Unsupported roof zone: {zone}")

    status = "PASS"
    flags: List[str] = []
    abs_err: Optional[float] = None
    if claimed_gcp is not None:
        abs_err = abs(float(claimed_gcp) - gc_p)
        if abs_err > abs_tol:
            status = "FAIL"
            flags.append("GCP_LOG_LINEAR_MISMATCH")

    return {
        "guard": "asce722_roof_zone_gcp_guard",
        "status": status,
        "geometry_mode": geometry_mode,
        "zone": z_norm,
        "effective_wind_area_ft2": area,
        "gc_p": round(gc_p, 4),
        "zone_geometry": zone_geom,
        "abs_error": None if abs_err is None else round(abs_err, 5),
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# Axis 2: ASHRAE Fundamentals Ch. 1 — Psychrometrics & Moist-Air HVAC
# ---------------------------------------------------------------------------


def ashrae_barometric_pressure_kpa(altitude_m: float) -> float:
    """ASHRAE Fundamentals Ch. 1 standard atmospheric pressure [kPa] at altitude Z [m]."""
    return 101.325 * ((1.0 - 2.25577e-5 * float(altitude_m)) ** 5.2559)


def ashrae_p_ws_kpa(t_c: float) -> float:
    """Hyland-Wexler saturation vapor pressure over liquid water (0.01..200 C) [kPa]."""
    t_k = float(t_c) + 273.15
    if t_k <= 273.15:
        raise ValueError("Hyland-Wexler liquid-water correlation requires t_c > 0 C")
    ln_p_pa = (
        -5800.2206 / t_k
        + 1.3914993
        - 4.8640239e-2 * t_k
        + 4.1764768e-5 * (t_k ** 2)
        - 1.4452093e-8 * (t_k ** 3)
        + 6.5459673 * math.log(t_k)
    )
    return math.exp(ln_p_pa) / 1000.0


def ashrae_dew_point_c(p_w_kpa: float, t_init_c: float = 15.0) -> float:
    """Invert Hyland-Wexler via Newton-Raphson for dew-point temperature [C]."""
    target_ln_pa = math.log(max(float(p_w_kpa), 1e-9) * 1000.0)
    t_k = float(t_init_c) + 273.15
    for _ in range(30):
        f_val = (
            -5800.2206 / t_k
            + 1.3914993
            - 4.8640239e-2 * t_k
            + 4.1764768e-5 * (t_k ** 2)
            - 1.4452093e-8 * (t_k ** 3)
            + 6.5459673 * math.log(t_k)
            - target_ln_pa
        )
        df_dt = (
            5800.2206 / (t_k ** 2)
            - 4.8640239e-2
            + 2.0 * 4.1764768e-5 * t_k
            - 3.0 * 1.4452093e-8 * (t_k ** 2)
            + 6.5459673 / t_k
        )
        step = f_val / df_dt
        t_k -= step
        if abs(step) < 1e-9:
            break
    return t_k - 273.15


def ashrae_moist_air_state(t_c: float, rh_frac: float, p_kpa: float) -> Dict[str, float]:
    """Compute SI moist-air state (W, h, v, T_dp) per ASHRAE Fundamentals Ch. 1."""
    p_ws = ashrae_p_ws_kpa(t_c)
    p_w = float(rh_frac) * p_ws
    if p_w >= p_kpa:
        raise ValueError("Partial vapor pressure p_w must be strictly less than barometric p_kpa")
    w = 0.621945 * p_w / (p_kpa - p_w)
    h = 1.006 * float(t_c) + w * (2501.0 + 1.86 * float(t_c))
    v = 0.287042 * (float(t_c) + 273.15) * (1.0 + 1.607858 * w) / p_kpa
    t_dp = ashrae_dew_point_c(p_w, t_init_c=min(float(t_c), 20.0))
    return {
        "p_ws_kpa": p_ws,
        "p_w_kpa": p_w,
        "W": w,
        "h_kj_kgda": h,
        "v_m3_kgda": v,
        "t_dp_c": t_dp,
    }


def ashrae_psychro_coil_guard(
    altitude_m: float,
    v_dot_in_m3s: float,
    t_in_c: float,
    rh_in: float,
    t_out_c: float,
    rh_out: float,
    h_w_cond_kj_kg: Optional[float] = None,
    claimed_q_total_kw: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """ASHRAE Ch. 1 cooling/dehumidifying coil energy & condensate mass-balance guard."""
    p_kpa = ashrae_barometric_pressure_kpa(altitude_m)
    s_in = ashrae_moist_air_state(t_in_c, rh_in, p_kpa)
    s_out = ashrae_moist_air_state(t_out_c, rh_out, p_kpa)

    m_da = float(v_dot_in_m3s) / s_in["v_m3_kgda"]
    m_w = max(0.0, m_da * (s_in["W"] - s_out["W"]))
    h_cond = 4.186 * float(t_out_c) if h_w_cond_kj_kg is None else float(h_w_cond_kj_kg)

    q_total = m_da * (s_in["h_kj_kgda"] - s_out["h_kj_kgda"]) - m_w * h_cond
    q_sensible = m_da * (1.006 + 1.86 * s_in["W"]) * (float(t_in_c) - float(t_out_c))
    shr = q_sensible / q_total if abs(q_total) > 1e-9 else 0.0

    # Diagnostic trap values
    s_in_sl = ashrae_moist_air_state(t_in_c, rh_in, 101.325)
    s_out_sl = ashrae_moist_air_state(t_out_c, rh_out, 101.325)
    m_da_sl = float(v_dot_in_m3s) / s_in_sl["v_m3_kgda"]
    m_w_sl = max(0.0, m_da_sl * (s_in_sl["W"] - s_out_sl["W"]))
    q_total_sea_level = m_da_sl * (s_in_sl["h_kj_kgda"] - s_out_sl["h_kj_kgda"]) - m_w_sl * h_cond

    v_dry_only = 0.287042 * (float(t_in_c) + 273.15) / p_kpa
    m_da_dry = float(v_dot_in_m3s) / v_dry_only
    m_w_dry = max(0.0, m_da_dry * (s_in["W"] - s_out["W"]))
    q_total_dry_v = m_da_dry * (s_in["h_kj_kgda"] - s_out["h_kj_kgda"]) - m_w_dry * h_cond

    flags: List[str] = []
    status = "PASS"
    rel_err: Optional[float] = None

    if claimed_q_total_kw is not None:
        rel_err = abs(float(claimed_q_total_kw) - q_total) / max(abs(q_total), 1e-9)
        if abs(altitude_m) > 200.0 and (
            abs(float(claimed_q_total_kw) - q_total_sea_level) / max(abs(q_total_sea_level), 1e-9)
            < 0.015
        ):
            flags.append("TRAP_SEA_LEVEL_PRESSURE_USED_AT_ALTITUDE")
        if abs(float(claimed_q_total_kw) - q_sensible) / max(abs(q_sensible), 1e-9) < 0.05:
            flags.append("TRAP_LATENT_LOAD_OMITTED")
        if abs(float(claimed_q_total_kw) - q_total_dry_v) / max(abs(q_total_dry_v), 1e-9) < 0.01:
            flags.append("TRAP_OMITTED_MOISTURE_IN_SPECIFIC_VOLUME")
        if rel_err > rel_tol:
            status = "FAIL"

    return {
        "guard": "ashrae_psychro_coil_guard",
        "status": status,
        "p_kpa": round(p_kpa, 4),
        "W_in": round(s_in["W"], 6),
        "h_in_kj_kgda": round(s_in["h_kj_kgda"], 4),
        "v_in_m3_kgda": round(s_in["v_m3_kgda"], 6),
        "t_dp_in_c": round(s_in["t_dp_c"], 3),
        "m_da_kg_s": round(m_da, 5),
        "m_w_kg_s": round(m_w, 6),
        "q_total_kw": round(q_total, 4),
        "q_sensible_kw": round(q_sensible, 4),
        "shr": round(shr, 5),
        "rel_error": None if rel_err is None else round(rel_err, 6),
        "flags": flags,
    }


def ashrae_adiabatic_mixing_guard(
    p_kpa: float,
    v_dot1_m3s: float,
    t1_c: float,
    rh1: float,
    v_dot2_m3s: float,
    t2_c: float,
    rh2: float,
    claimed_t3_c: Optional[float] = None,
    claimed_h3_kj_kgda: Optional[float] = None,
    t_abs_tol_c: float = 0.15,
    h_rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """ASHRAE Ch. 1 dry-air mass-weighted adiabatic mixing guard (catches volumetric-average trap)."""
    s1 = ashrae_moist_air_state(t1_c, rh1, p_kpa)
    s2 = ashrae_moist_air_state(t2_c, rh2, p_kpa)

    m_da1 = float(v_dot1_m3s) / s1["v_m3_kgda"]
    m_da2 = float(v_dot2_m3s) / s2["v_m3_kgda"]
    m_da3 = m_da1 + m_da2

    w3 = (m_da1 * s1["W"] + m_da2 * s2["W"]) / m_da3
    h3 = (m_da1 * s1["h_kj_kgda"] + m_da2 * s2["h_kj_kgda"]) / m_da3
    t3 = (h3 - 2501.0 * w3) / (1.006 + 1.86 * w3)

    # Volumetric-weighted trap values
    v_tot = float(v_dot1_m3s) + float(v_dot2_m3s)
    f1_vol = float(v_dot1_m3s) / v_tot
    f2_vol = float(v_dot2_m3s) / v_tot
    w3_vol = f1_vol * s1["W"] + f2_vol * s2["W"]
    h3_vol = f1_vol * s1["h_kj_kgda"] + f2_vol * s2["h_kj_kgda"]
    t3_vol = (h3_vol - 2501.0 * w3_vol) / (1.006 + 1.86 * w3_vol)

    flags: List[str] = []
    status = "PASS"
    if claimed_t3_c is not None:
        if abs(float(claimed_t3_c) - t3_vol) < 0.08 and abs(t3_vol - t3) > 0.15:
            flags.append("TRAP_VOLUMETRIC_INSTEAD_OF_MASS_MIXING")
        if abs(float(claimed_t3_c) - t3) > t_abs_tol_c:
            status = "FAIL"
    if claimed_h3_kj_kgda is not None:
        if abs(float(claimed_h3_kj_kgda) - h3_vol) / max(abs(h3_vol), 1e-9) < 0.008 and (
            abs(h3_vol - h3) / max(abs(h3), 1e-9) > 0.01
        ):
            if "TRAP_VOLUMETRIC_INSTEAD_OF_MASS_MIXING" not in flags:
                flags.append("TRAP_VOLUMETRIC_INSTEAD_OF_MASS_MIXING")
        if abs(float(claimed_h3_kj_kgda) - h3) / max(abs(h3), 1e-9) > h_rel_tol:
            status = "FAIL"

    return {
        "guard": "ashrae_adiabatic_mixing_guard",
        "status": status,
        "m_da1_kg_s": round(m_da1, 5),
        "m_da2_kg_s": round(m_da2, 5),
        "m_da3_kg_s": round(m_da3, 5),
        "W3": round(w3, 6),
        "h3_kj_kgda": round(h3, 4),
        "t3_c": round(t3, 4),
        "phantom_energy_error_kw": round(m_da3 * (h3_vol - h3), 3),
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# Axis 3: Post-Hoc Trajectory-Risk Certification (arXiv:2608.05199v1)
# ---------------------------------------------------------------------------


def _pairwise_joint_failure(p_i: float, p_j: float, rho_ij: float) -> float:
    """Compute pairwise joint failure probability q_ij = p_i*p_j + rho_ij*sqrt(p_i(1-p_i)p_j(1-p_j))."""
    q_raw = p_i * p_j + rho_ij * math.sqrt(max(0.0, p_i * (1.0 - p_i) * p_j * (1.0 - p_j)))
    lo = max(0.0, p_i + p_j - 1.0)
    hi = min(p_i, p_j)
    return min(max(q_raw, lo), hi)


def mst_trajectory_risk_guard(
    marginals: Sequence[float],
    pairwise_rho: Optional[Dict[Tuple[int, int], float]] = None,
    pairwise_q: Optional[Dict[Tuple[int, int], float]] = None,
    alpha: float = 0.10,
    claimed_bound: Optional[float] = None,
) -> Dict[str, Any]:
    """Hunter-Worsley Kruskal MST trajectory-risk upper bound (arXiv:2608.05199v1, Thm. 6).

    Computes:
      S1 = sum(p_k)  (Bonferroni upper bound)
      S2 = sum_{i<j} q_ij
      naive_s1_minus_s2 = S1 - S2  (LOWER bound by Thm. 4 — NOT a valid upper bound!)
      U_MST = S1 - sum_{(i,j) in MST(q_ij)} q_ij  (tightest valid pairwise upper bound)
    """
    k = len(marginals)
    if k < 2:
        raise ValueError("Need at least 2 stages for MST trajectory-risk bound")
    probs = [float(p) for p in marginals]
    s1 = sum(probs)

    edges: List[Tuple[float, int, int]] = []
    s2 = 0.0
    for i in range(k):
        for j in range(i + 1, k):
            if pairwise_q is not None and ((i, j) in pairwise_q or (j, i) in pairwise_q):
                q_ij = float(pairwise_q.get((i, j), pairwise_q.get((j, i), 0.0)))
            elif pairwise_rho is not None and ((i, j) in pairwise_rho or (j, i) in pairwise_rho):
                rho_ij = float(pairwise_rho.get((i, j), pairwise_rho.get((j, i), 0.0)))
                q_ij = _pairwise_joint_failure(probs[i], probs[j], rho_ij)
            else:
                q_ij = probs[i] * probs[j]
            s2 += q_ij
            edges.append((q_ij, i, j))

    # Kruskal Maximum Spanning Tree on q_ij
    edges.sort(key=lambda e: e[0], reverse=True)
    parent = list(range(k))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    mst_weight = 0.0
    mst_edges: List[Tuple[int, int, float]] = []
    for q_ij, u, v in edges:
        ru, rv = find(u), find(v)
        if ru != rv:
            parent[ru] = rv
            mst_weight += q_ij
            mst_edges.append((u, v, round(q_ij, 6)))
            if len(mst_edges) == k - 1:
                break

    u_mst = max(0.0, s1 - mst_weight)
    naive_s1_minus_s2 = s1 - s2
    tightening_pct = ((s1 - u_mst) / s1 * 100.0) if s1 > 1e-12 else 0.0

    flags: List[str] = []
    certified = u_mst <= float(alpha) + 1e-12
    status = "PASS_CERTIFIED" if certified else "FAIL_ESCALATE"

    if naive_s1_minus_s2 <= float(alpha) and not certified:
        flags.append("TRAP_NAIVE_S1_MINUS_S2_FALSE_PASS")
    if claimed_bound is not None:
        if float(claimed_bound) < u_mst - 1e-4:
            flags.append("CLAIMED_BOUND_INVALID_UNDERESTIMATE")
            status = "FAIL_ESCALATE"

    return {
        "guard": "mst_trajectory_risk_guard",
        "status": status,
        "stages": k,
        "alpha": float(alpha),
        "bonferroni_s1": round(s1, 6),
        "mst_weight": round(mst_weight, 6),
        "u_mst_bound": round(u_mst, 6),
        "naive_s1_minus_s2_lower_bound": round(naive_s1_minus_s2, 6),
        "tightening_vs_bonferroni_pct": round(tightening_pct, 2),
        "mst_edges": mst_edges,
        "flags": flags,
    }


def k_plus_triple_overlap_guard(
    alpha: float,
    rho: float,
    k_stages: int,
    triple_p: Optional[Tuple[float, float, float]] = None,
    triple_q: Optional[Tuple[float, float, float]] = None,
) -> Dict[str, Any]:
    """Homogeneous L2=0 degeneracy threshold K_+(alpha, rho) & 3-stage Frechet overlap guard.

    From arXiv:2608.05199v1 Sec. IV-C & Eq. 31:
      D = rho + 2 - (1 - rho) * alpha
      K_+(alpha, rho) = (D + sqrt(D^2 + 4 * rho * (1 - rho) * alpha)) / (2 * rho)
    And for a 3-stage subset with marginals (p1, p2, p3) and pairwise overlaps (q12, q13, q23):
      t_min = max(0, q12+q13-p1, q12+q23-p2, q13+q23-p3)
      t_max = min(q12, q13, q23, 1 - (p1+p2+p3) + (q12+q13+q23))
      Feasible iff t_min <= t_max.
    """
    a = float(alpha)
    r = float(rho)
    if r <= 0.0 or r >= 1.0:
        raise ValueError("rho must be strictly inside (0, 1)")

    d_val = r + 2.0 - (1.0 - r) * a
    k_plus = (d_val + math.sqrt(d_val * d_val + 4.0 * r * (1.0 - r) * a)) / (2.0 * r)
    k_plus_ceil = math.ceil(k_plus)
    l2_degenerate = int(k_stages) >= k_plus_ceil

    flags: List[str] = []
    if l2_degenerate:
        flags.append("L2_LOWER_BOUND_DEGENERATE_AT_K")

    triple_info: Optional[Dict[str, Any]] = None
    status = "PASS_FEASIBLE"
    if triple_p is not None and triple_q is not None:
        p1, p2, p3 = (float(x) for x in triple_p)
        q12, q13, q23 = (float(x) for x in triple_q)
        s1 = p1 + p2 + p3
        s2 = q12 + q13 + q23
        t_min = max(0.0, q12 + q13 - p1, q12 + q23 - p2, q13 + q23 - p3)
        t_max = min(q12, q13, q23, 1.0 - s1 + s2)
        feasible = t_min <= t_max + 1e-12
        triple_info = {
            "t_min": round(t_min, 6),
            "t_max": round(t_max, 6),
            "feasible": feasible,
        }
        if not feasible:
            status = "FAIL_INFEASIBLE_OVERLAP"
            flags.append("DRIFTED_PAIRWISE_AUDIT_INFEASIBLE")

    return {
        "guard": "k_plus_triple_overlap_guard",
        "status": status,
        "k_plus": round(k_plus, 4),
        "k_plus_ceil": k_plus_ceil,
        "k_stages": int(k_stages),
        "l2_degenerate": l2_degenerate,
        "triple_overlap": triple_info,
        "flags": flags,
    }


def run_wave141_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified dispatcher for Wave 141 (v10.128) guards."""
    results: Dict[str, Any] = {}
    if "wind_cc" in payload:
        results["wind_cc"] = asce722_wind_cc_guard(**payload["wind_cc"])
    if "roof_zone" in payload:
        results["roof_zone"] = asce722_roof_zone_gcp_guard(**payload["roof_zone"])
    if "psychro_coil" in payload:
        results["psychro_coil"] = ashrae_psychro_coil_guard(**payload["psychro_coil"])
    if "adiabatic_mixing" in payload:
        results["adiabatic_mixing"] = ashrae_adiabatic_mixing_guard(**payload["adiabatic_mixing"])
    if "mst_risk" in payload:
        results["mst_risk"] = mst_trajectory_risk_guard(**payload["mst_risk"])
    if "k_plus_overlap" in payload:
        results["k_plus_overlap"] = k_plus_triple_overlap_guard(**payload["k_plus_overlap"])
    return results


# ---------------------------------------------------------------------------
# 12 Deterministic Selftests
# ---------------------------------------------------------------------------


def _run_selftests() -> None:
    passed = 0
    total = 12

    # 1. ASCE 7-22 Coastal Partially Enclosed Zone 3 PASS (-130.27 psf)
    r1 = asce722_wind_cc_guard(
        v_mph=130.0, h_ft=25.0, exposure="C", enclosure="partially_enclosed",
        gc_p=-3.2, k_zt=1.0, elevation_ft=0.0, k_d=0.85, claimed_p_psf=-130.27,
    )
    assert r1["status"] == "PASS" and abs(r1["p_design_psf"] - (-130.27)) < 0.15, r1
    passed += 1

    # 2. ASCE 7-22 Omitted K_d migration trap (-153.26 psf -> FAIL + flag)
    r2 = asce722_wind_cc_guard(
        v_mph=130.0, h_ft=25.0, exposure="C", enclosure="partially_enclosed",
        gc_p=-3.2, k_zt=1.0, elevation_ft=0.0, k_d=0.85, claimed_p_psf=-153.26,
    )
    assert r2["status"] == "FAIL" and "TRAP_OMITTED_KD_722_MIGRATION" in r2["flags"], r2
    passed += 1

    # 3. ASCE 7-22 Double-counted K_d trap (-110.73 psf -> FAIL + flag)
    r3 = asce722_wind_cc_guard(
        v_mph=130.0, h_ft=25.0, exposure="C", enclosure="partially_enclosed",
        gc_p=-3.2, k_zt=1.0, elevation_ft=0.0, k_d=0.85, claimed_p_psf=-110.73,
    )
    assert r3["status"] == "FAIL" and "TRAP_DOUBLE_COUNTED_KD" in r3["flags"], r3
    passed += 1

    # 4. ASCE 7-22 §30.2.2 ±16.0 psf floor (Inland Exp B, z_g=2500 ft, raw -11.98 -> -16.00)
    r4 = asce722_wind_cc_guard(
        v_mph=95.0, h_ft=20.0, exposure="B", enclosure="enclosed",
        gc_p=-0.9, k_zt=1.0, elevation_ft=2500.0, k_d=0.85, claimed_p_psf=-11.98,
    )
    assert (
        r4["status"] == "FAIL"
        and r4["min_16_psf_governed"] is True
        and r4["p_design_psf"] == -16.0
        and "VIOLATES_SEC_30_2_2_MIN_16_PSF" in r4["flags"]
    ), r4
    passed += 1

    # 5. ASCE 7-22 Fig. 30.3-2A log-linear GC_p Zone 2 at A=100 ft2 (-1.594)
    r5 = asce722_roof_zone_gcp_guard(
        h_ft=25.0, b_least_ft=80.0, roof_slope_deg=2.0, zone="2",
        effective_wind_area_ft2=100.0, claimed_gcp=-1.594,
    )
    assert r5["status"] == "PASS" and abs(r5["gc_p"] - (-1.5937)) < 0.01, r5
    passed += 1

    # 6. ASHRAE Ch. 1 Denver cooling coil PASS (Z=1609 m, Q_total=189.635 kW, SHR=0.50746)
    r6 = ashrae_psychro_coil_guard(
        altitude_m=1609.0, v_dot_in_m3s=5.0, t_in_c=32.0, rh_in=0.50,
        t_out_c=12.0, rh_out=0.95, h_w_cond_kj_kg=50.232, claimed_q_total_kw=189.635,
    )
    assert (
        r6["status"] == "PASS"
        and abs(r6["q_total_kw"] - 189.635) < 0.1
        and abs(r6["shr"] - 0.50746) < 0.001
    ), r6
    passed += 1

    # 7. ASHRAE Ch. 1 Denver sea-level pressure trap (209.92 kW -> FAIL + flag)
    r7 = ashrae_psychro_coil_guard(
        altitude_m=1609.0, v_dot_in_m3s=5.0, t_in_c=32.0, rh_in=0.50,
        t_out_c=12.0, rh_out=0.95, h_w_cond_kj_kg=50.232, claimed_q_total_kw=209.92,
    )
    assert r7["status"] == "FAIL" and "TRAP_SEA_LEVEL_PRESSURE_USED_AT_ALTITUDE" in r7["flags"], r7
    passed += 1

    # 8. ASHRAE Ch. 1 Adiabatic mixing PASS (29.6959 C, 72.1596 kJ/kg_da)
    r8 = ashrae_adiabatic_mixing_guard(
        p_kpa=101.325, v_dot1_m3s=2.0, t1_c=20.0, rh1=0.40,
        v_dot2_m3s=2.0, t2_c=40.0, rh2=0.60,
        claimed_t3_c=29.70, claimed_h3_kj_kgda=72.16,
    )
    assert r8["status"] == "PASS" and abs(r8["t3_c"] - 29.6959) < 0.02, r8
    passed += 1

    # 9. ASHRAE Ch. 1 Adiabatic mixing volumetric trap (30.20 C, 74.15 kJ/kg_da -> FAIL + flag)
    r9 = ashrae_adiabatic_mixing_guard(
        p_kpa=101.325, v_dot1_m3s=2.0, t1_c=20.0, rh1=0.40,
        v_dot2_m3s=2.0, t2_c=40.0, rh2=0.60,
        claimed_t3_c=30.20, claimed_h3_kj_kgda=74.15,
    )
    assert r9["status"] == "FAIL" and "TRAP_VOLUMETRIC_INSTEAD_OF_MASS_MIXING" in r9["flags"], r9
    passed += 1

    # 10. Hunter-Worsley MST Trajectory-Risk Bound PASS (K=4, U_MST=0.070464 <= 0.10)
    rho_4 = {
        (0, 1): 0.65, (0, 2): 0.55, (0, 3): 0.50,
        (1, 2): 0.65, (1, 3): 0.55, (2, 3): 0.65,
    }
    r10 = mst_trajectory_risk_guard(
        marginals=[0.035, 0.035, 0.035, 0.035], pairwise_rho=rho_4, alpha=0.10,
    )
    assert (
        r10["status"] == "PASS_CERTIFIED"
        and abs(r10["u_mst_bound"] - 0.070464) < 1e-4
        and r10["bonferroni_s1"] == 0.14
    ), r10
    passed += 1

    # 11. Hunter-Worsley MST FAIL + naive S1-S2 false pass trap (K=5, p=0.04, rho=0.45)
    rho_5 = {(i, j): 0.45 for i in range(5) for j in range(i + 1, 5)}
    r11 = mst_trajectory_risk_guard(
        marginals=[0.04] * 5, pairwise_rho=rho_5, alpha=0.10,
    )
    assert (
        r11["status"] == "FAIL_ESCALATE"
        and abs(r11["u_mst_bound"] - 0.12448) < 1e-4
        and "TRAP_NAIVE_S1_MINUS_S2_FALSE_PASS" in r11["flags"]
    ), r11
    passed += 1

    # 12. K_+(0.10, 0.50)=4.9203 (ceil=5) & 3-stage Frechet triple-overlap PASS vs FAIL
    r12_pass = k_plus_triple_overlap_guard(
        alpha=0.10, rho=0.50, k_stages=5,
        triple_p=(0.04, 0.04, 0.04), triple_q=(0.024, 0.020, 0.024),
    )
    r12_fail = k_plus_triple_overlap_guard(
        alpha=0.10, rho=0.50, k_stages=5,
        triple_p=(0.04, 0.04, 0.04), triple_q=(0.032, 0.032, 0.002),
    )
    assert (
        r12_pass["status"] == "PASS_FEASIBLE"
        and abs(r12_pass["k_plus"] - 4.9203) < 1e-3
        and r12_pass["k_plus_ceil"] == 5
        and r12_fail["status"] == "FAIL_INFEASIBLE_OVERLAP"
        and "DRIFTED_PAIRWISE_AUDIT_INFEASIBLE" in r12_fail["flags"]
    ), (r12_pass, r12_fail)
    passed += 1

    print(f"WAVE141_SELFTESTS: {passed}/{total} PASS")


if __name__ == "__main__":
    _run_selftests()
