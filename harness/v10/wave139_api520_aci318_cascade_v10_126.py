"""APEX-HERMES v10.126 (Wave 139) — Deterministic Engineering & Agent-Harness Guards.

Three non-redundant axes grounded outside Kaggle:
1. API STD 520 Part I (10th Ed.) Pressure-Relieving Device (PSV) Sizing:
   - `api520_psv_critical_guard`: Critical pressure ratio r_crit = (2/(k+1))^(k/(k-1)),
     US/SI critical gas/vapor orifice area A = (W/(C*K_d*P_1*K_b*K_c))*sqrt(T*Z/M),
     API 526 orifice selection (D-T), and built-up backpressure <= 10% check for
     conventional PSVs. Catches gauge-pressure traps, omitted K_c/K_b, °F/°C traps,
     and subcritical mis-classification.
   - `api520_psv_subcritical_guard`: Subcritical gas/vapor flow (P_2 > P_cf) with exact
     F_2 = sqrt((k/(k-1)) * r^(2/k) * (1 - r^((k-1)/k)) / (1 - r)) in US (735*F_2) and
     SI (17.9/F_2) units. Catches applying critical equation in subcritical flow.
2. ACI 318-19 Chapter 17 Anchoring to Concrete:
   - `aci318_anchor_breakout_guard`: Single-anchor tensile concrete breakout N_cb =
     (A_Nc/A_Nco)*psi_ed,N*psi_c,N*psi_cp,N*N_b (f'_c <= 10,000 psi cap, k_c=24 cast-in
     vs 17 post-installed, optional deep-embedment 16*h_ef^(5/3) for 11<=h_ef<=25 in.),
     edge truncation, cracked vs uncracked psi_c,N, and Table 17.5.3(b) phi factors.
   - `aci318_tension_shear_interaction_guard`: ACI 318-19 §17.8 trilinear (<= 1.2) and
     Commentary R17.8 nonlinear (r_N^(5/3) + r_V^(5/3) <= 1.0) combined interaction.
3. Partially Correlated Verifier Cascades (arXiv:2607.13918v1, Jiangang Han, July 2026):
   - `verifier_cascade_ceiling_guard`: Estimates correlation rho_hat from R=2 repeated
     verdicts on generator errors, computes Beta(a,b) + blind-spot atom (1-pi) cascade
     reliability r_corr(k) and unreachable ceiling r_inf vs naive Odds-Law r_ind(k).
   - `verifier_cascade_trichotomy_guard`: Theorem 4.1 two-sided tail trichotomy (b_alpha
     vs b_beta), exact crossover peak k_dag = (a_alpha*b_beta - a_beta*b_alpha)/(b_alpha
     - b_beta), and FAIL_PAST_CROSSOVER_HARM even when mean likelihood ratio > 1.

Pure Python standard library only.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Axis 1: API STD 520 Part I (10th Ed.) Pressure Relief Valve (PSV) Sizing
# ---------------------------------------------------------------------------

# API STD 526 standard effective orifice areas (in^2)
_API526_ORIFICES_IN2: List[Tuple[str, float]] = [
    ("D", 0.110),
    ("E", 0.196),
    ("F", 0.307),
    ("G", 0.503),
    ("H", 0.785),
    ("J", 1.287),
    ("K", 1.838),
    ("L", 2.853),
    ("M", 3.600),
    ("N", 4.340),
    ("P", 6.380),
    ("Q", 11.050),
    ("R", 16.000),
    ("T", 26.000),
]

_IN2_TO_MM2 = 645.16


def _select_api526_orifice(area_in2: float) -> Tuple[str, float]:
    for letter, eff_in2 in _API526_ORIFICES_IN2:
        if eff_in2 >= area_in2 - 1e-9:
            return letter, eff_in2
    return "EXCEEDS_T", _API526_ORIFICES_IN2[-1][1]


def _api520_r_crit(k: float) -> float:
    return (2.0 / (k + 1.0)) ** (k / (k - 1.0))


def _api520_c_coeff(k: float, units: str) -> float:
    base = math.sqrt(k * ((2.0 / (k + 1.0)) ** ((k + 1.0) / (k - 1.0))))
    if units == "US":
        return 520.0 * base
    if units == "SI":
        return 0.03948 * base
    raise ValueError("units must be 'US' or 'SI'")


def api520_psv_critical_guard(
    w_flow: float,
    p1_abs: float,
    p2_abs: float,
    t_abs: float,
    m_mw: float,
    k_cp_cv: float,
    z_comp: float = 1.0,
    k_d: float = 0.975,
    k_b: float = 1.0,
    k_c: float = 1.0,
    units: str = "US",
    valve_type: str = "balanced_bellows",
    p_set_gauge: Optional[float] = None,
    built_up_backpressure: Optional[float] = None,
    claimed_area: Optional[float] = None,
    claimed_orifice: Optional[str] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Audit API STD 520 Part I critical gas/vapor PSV sizing (US or SI)."""
    if (
        w_flow <= 0.0
        or p1_abs <= 0.0
        or p2_abs <= 0.0
        or t_abs <= 0.0
        or m_mw <= 0.0
        or k_cp_cv <= 1.0
        or z_comp <= 0.0
        or k_d <= 0.0
        or k_b <= 0.0
        or k_c <= 0.0
        or units not in ("US", "SI")
    ):
        return {"status": "FAIL", "flags": ["INVALID_API520_INPUTS"]}

    r_crit = _api520_r_crit(k_cp_cv)
    p_cf = p1_abs * r_crit
    r_actual = p2_abs / p1_abs
    is_critical = p2_abs <= p_cf + 1e-12

    flags: List[str] = []
    if not is_critical:
        flags.append("FLOW_IS_SUBCRITICAL_USE_F2_EQUATION")

    if (
        valve_type == "conventional"
        and p_set_gauge is not None
        and built_up_backpressure is not None
        and p_set_gauge > 0.0
        and (built_up_backpressure / p_set_gauge) > 0.10 + 1e-9
    ):
        flags.append("CONVENTIONAL_PSV_EXCEEDS_10PCT_BUILT_UP_BACKPRESSURE")

    c_val = _api520_c_coeff(k_cp_cv, units)
    area = (w_flow / (c_val * k_d * p1_abs * k_b * k_c)) * math.sqrt((t_abs * z_comp) / m_mw)
    area_in2 = area if units == "US" else area / _IN2_TO_MM2
    area_mm2 = area * _IN2_TO_MM2 if units == "US" else area
    orifice_letter, orifice_eff_in2 = _select_api526_orifice(area_in2)

    if claimed_area is not None and area > 0.0:
        if claimed_area < area * (1.0 - tol_rel):
            # Diagnose classic traps
            a_no_kc = area * k_c
            a_no_kb = area * k_b
            a_no_both = area * k_c * k_b
            if k_c < 0.999 and abs(claimed_area - a_no_kc) / a_no_kc < 0.01:
                flags.append("OMITTED_RUPTURE_DISK_KC_UNDERDESIGN")
            elif k_b < 0.999 and abs(claimed_area - a_no_kb) / a_no_kb < 0.01:
                flags.append("OMITTED_BELLOWS_KB_UNDERDESIGN")
            elif (k_c < 0.999 and k_b < 0.999) and abs(claimed_area - a_no_both) / a_no_both < 0.01:
                flags.append("OMITTED_KC_AND_KB_UNDERDESIGN")
            elif claimed_area < area * 0.65:
                flags.append("CATASTROPHIC_AREA_UNDERDESIGN_CHECK_ABS_TEMP")
            else:
                flags.append("PSV_AREA_UNDERDESIGN")
        elif claimed_area > area * (1.0 + tol_rel):
            flags.append("PSV_AREA_OVERSTATED_CHECK_GAUGE_OR_Z")

    if claimed_orifice is not None:
        claimed_map = dict(_API526_ORIFICES_IN2)
        if claimed_orifice in claimed_map and claimed_map[claimed_orifice] < area_in2 - 1e-9:
            flags.append("API526_ORIFICE_UNDERSIZED")

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "regime": "CRITICAL" if is_critical else "SUBCRITICAL",
        "r_crit": round(r_crit, 6),
        "r_actual": round(r_actual, 6),
        "p_cf_abs": round(p_cf, 4),
        "c_coeff": round(c_val, 6),
        "area_in2": round(area_in2, 4),
        "area_mm2": round(area_mm2, 2),
        "api526_orifice": orifice_letter,
        "api526_eff_area_in2": orifice_eff_in2,
    }


def api520_psv_subcritical_guard(
    w_flow: float,
    p1_abs: float,
    p2_abs: float,
    t_abs: float,
    m_mw: float,
    k_cp_cv: float,
    z_comp: float = 1.0,
    k_d: float = 0.975,
    k_c: float = 1.0,
    units: str = "SI",
    claimed_area: Optional[float] = None,
    claimed_orifice: Optional[str] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Audit API STD 520 Part I §5.6.4 subcritical gas/vapor sizing (P_2 > P_cf)."""
    if (
        w_flow <= 0.0
        or p1_abs <= 0.0
        or p2_abs <= 0.0
        or p2_abs >= p1_abs
        or t_abs <= 0.0
        or m_mw <= 0.0
        or k_cp_cv <= 1.0
        or z_comp <= 0.0
        or k_d <= 0.0
        or k_c <= 0.0
        or units not in ("US", "SI")
    ):
        return {"status": "FAIL", "flags": ["INVALID_SUBCRITICAL_INPUTS"]}

    r_crit = _api520_r_crit(k_cp_cv)
    p_cf = p1_abs * r_crit
    r = p2_abs / p1_abs

    flags: List[str] = []
    if p2_abs <= p_cf:
        flags.append("FLOW_IS_CRITICAL_NOT_SUBCRITICAL")

    f2_sq = (k_cp_cv / (k_cp_cv - 1.0)) * (r ** (2.0 / k_cp_cv)) * (1.0 - r ** ((k_cp_cv - 1.0) / k_cp_cv)) / (1.0 - r)
    if f2_sq <= 0.0:
        return {"status": "FAIL", "flags": ["INVALID_F2_DOMAIN"]}
    f2 = math.sqrt(f2_sq)

    radical = math.sqrt((t_abs * z_comp) / (m_mw * p1_abs * (p1_abs - p2_abs)))
    if units == "US":
        area = (w_flow / (735.0 * f2 * k_d * k_c)) * radical
        area_in2 = area
        area_mm2 = area * _IN2_TO_MM2
    else:
        area = (17.9 * w_flow / (f2 * k_d * k_c)) * radical
        area_mm2 = area
        area_in2 = area / _IN2_TO_MM2

    # Compute wrong-regime critical area for trap diagnosis
    c_val = _api520_c_coeff(k_cp_cv, units)
    area_crit_wrong = (w_flow / (c_val * k_d * p1_abs * k_c)) * math.sqrt((t_abs * z_comp) / m_mw)

    orifice_letter, orifice_eff_in2 = _select_api526_orifice(area_in2)

    if claimed_area is not None and area > 0.0:
        if claimed_area < area * (1.0 - tol_rel):
            if abs(claimed_area - area_crit_wrong) / area_crit_wrong < 0.015:
                flags.append("WRONG_CRITICAL_EQUATION_USED_IN_SUBCRITICAL_FLOW")
            elif claimed_area < area * 0.65:
                flags.append("CATASTROPHIC_AREA_UNDERDESIGN_CHECK_ABS_TEMP")
            else:
                flags.append("SUBCRITICAL_AREA_UNDERDESIGN")
        elif claimed_area > area * (1.0 + tol_rel):
            flags.append("SUBCRITICAL_AREA_OVERSTATED")

    if claimed_orifice is not None:
        claimed_map = dict(_API526_ORIFICES_IN2)
        if claimed_orifice in claimed_map and claimed_map[claimed_orifice] < area_in2 - 1e-9:
            flags.append("API526_ORIFICE_UNDERSIZED")

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "regime": "SUBCRITICAL" if p2_abs > p_cf else "CRITICAL",
        "r_crit": round(r_crit, 6),
        "r_actual": round(r, 6),
        "f_2": round(f2, 6),
        "area_in2": round(area_in2, 4),
        "area_mm2": round(area_mm2, 2),
        "api526_orifice": orifice_letter,
        "api526_eff_area_in2": orifice_eff_in2,
    }


# ---------------------------------------------------------------------------
# Axis 2: ACI 318-19 Chapter 17 Anchoring to Concrete
# ---------------------------------------------------------------------------

_ACI318_PHI_TENSION: Dict[Tuple[str, bool], float] = {
    ("cast_in", True): 0.75,
    ("cast_in", False): 0.70,
    ("post_cat1", True): 0.75,
    ("post_cat1", False): 0.65,
    ("post_cat2", True): 0.65,
    ("post_cat2", False): 0.55,
    ("post_cat3", True): 0.55,
    ("post_cat3", False): 0.45,
}


def aci318_anchor_breakout_guard(
    f_c_psi: float,
    h_ef_in: float,
    anchor_type: str = "cast_in",
    cracked: bool = True,
    supp_reinf: bool = False,
    c_a_min_in: Optional[float] = None,
    c_a2_in: Optional[float] = None,
    lambda_a: float = 1.0,
    psi_cp_n: float = 1.0,
    use_deep_embedment_alt: bool = False,
    claimed_phi_ncb_kips: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Audit ACI 318-19 §17.6.2 single-anchor tensile concrete breakout design strength."""
    if f_c_psi <= 0.0 or h_ef_in <= 0.0 or lambda_a <= 0.0 or psi_cp_n <= 0.0:
        return {"status": "FAIL", "flags": ["INVALID_ANCHOR_INPUTS"]}
    if (anchor_type, supp_reinf) not in _ACI318_PHI_TENSION:
        return {"status": "FAIL", "flags": ["INVALID_ANCHOR_TYPE"]}

    f_c_eff = min(f_c_psi, 10000.0)
    is_cast_in = anchor_type == "cast_in"
    k_c = 24.0 if is_cast_in else 17.0

    if is_cast_in and use_deep_embedment_alt and (11.0 <= h_ef_in <= 25.0):
        n_b_lb = 16.0 * lambda_a * math.sqrt(f_c_eff) * (h_ef_in ** (5.0 / 3.0))
        formula_used = "deep_16_hef_5_3"
    else:
        n_b_lb = k_c * lambda_a * math.sqrt(f_c_eff) * (h_ef_in ** 1.5)
        formula_used = f"standard_kc_{int(k_c)}"

    a_nco = 9.0 * (h_ef_in ** 2)
    half_proj = 1.5 * h_ef_in

    side_x = (min(c_a_min_in, half_proj) + half_proj) if c_a_min_in is not None else (3.0 * h_ef_in)
    side_y = (min(c_a2_in, half_proj) + half_proj) if c_a2_in is not None else (3.0 * h_ef_in)
    a_nc = side_x * side_y
    area_ratio = a_nc / a_nco

    c_min_eff = c_a_min_in if c_a_min_in is not None else half_proj
    if c_a2_in is not None:
        c_min_eff = min(c_min_eff, c_a2_in)

    psi_ed_n = 1.0 if c_min_eff >= half_proj else (0.7 + 0.3 * (c_min_eff / half_proj))
    if cracked:
        psi_c_n = 1.0
    else:
        psi_c_n = 1.25 if is_cast_in else 1.40

    phi = _ACI318_PHI_TENSION[(anchor_type, supp_reinf)]
    n_cb_lb = area_ratio * psi_ed_n * psi_c_n * psi_cp_n * n_b_lb
    phi_ncb_kips = (phi * n_cb_lb) / 1000.0

    flags: List[str] = []
    if claimed_phi_ncb_kips is not None and phi_ncb_kips > 0.0:
        if claimed_phi_ncb_kips > phi_ncb_kips * (1.0 + tol_rel):
            if cracked and abs(claimed_phi_ncb_kips - phi_ncb_kips * (1.25 if is_cast_in else 1.40)) / phi_ncb_kips < 0.03:
                flags.append("UNCRACKED_PSI_CN_USED_IN_CRACKED_CONCRETE")
            elif area_ratio * psi_ed_n < 0.999 and abs(claimed_phi_ncb_kips - phi_ncb_kips / (area_ratio * psi_ed_n)) / phi_ncb_kips < 0.03:
                flags.append("OMITTED_EDGE_REDUCTION_ANC_AND_PSI_EDN")
            elif (not is_cast_in) and abs(claimed_phi_ncb_kips - phi_ncb_kips * (24.0 / 17.0)) / phi_ncb_kips < 0.03:
                flags.append("CAST_IN_KC24_USED_FOR_POST_INSTALLED_ANCHOR")
            else:
                flags.append("UNCONSERVATIVE_ANCHOR_CAPACITY_OVERSTATED")
        elif claimed_phi_ncb_kips < phi_ncb_kips * (1.0 - tol_rel):
            flags.append("ANCHOR_CAPACITY_UNDERSTATED")

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "formula_used": formula_used,
        "k_c": k_c,
        "phi": phi,
        "a_nco_in2": round(a_nco, 4),
        "a_nc_in2": round(a_nc, 4),
        "area_ratio": round(area_ratio, 6),
        "psi_ed_n": round(psi_ed_n, 6),
        "psi_c_n": psi_c_n,
        "n_b_kips": round(n_b_lb / 1000.0, 4),
        "n_cb_kips": round(n_cb_lb / 1000.0, 4),
        "phi_ncb_kips": round(phi_ncb_kips, 4),
    }


def aci318_tension_shear_interaction_guard(
    n_ua_kips: float,
    phi_n_n_kips: float,
    v_ua_kips: float,
    phi_v_n_kips: float,
    method: str = "nonlinear",
    claimed_pass: Optional[bool] = None,
) -> Dict[str, Any]:
    """Audit ACI 318-19 §17.8 trilinear and R17.8 nonlinear (5/3) tension-shear interaction."""
    if n_ua_kips < 0.0 or v_ua_kips < 0.0 or phi_n_n_kips <= 0.0 or phi_v_n_kips <= 0.0:
        return {"status": "FAIL", "flags": ["INVALID_INTERACTION_INPUTS"]}
    if method not in ("trilinear", "nonlinear"):
        return {"status": "FAIL", "flags": ["INVALID_INTERACTION_METHOD"]}

    r_n = n_ua_kips / phi_n_n_kips
    r_v = v_ua_kips / phi_v_n_kips

    indiv_pass = (r_n <= 1.0 + 1e-12) and (r_v <= 1.0 + 1e-12)
    trilinear_sum = r_n + r_v
    trilinear_pass = indiv_pass and ((r_n <= 0.2) or (r_v <= 0.2) or (trilinear_sum <= 1.2 + 1e-12))

    nonlinear_val = (r_n ** (5.0 / 3.0)) + (r_v ** (5.0 / 3.0))
    nonlinear_pass = indiv_pass and (nonlinear_val <= 1.0 + 1e-12)

    governing_pass = nonlinear_pass if method == "nonlinear" else trilinear_pass

    flags: List[str] = []
    if not governing_pass:
        if indiv_pass:
            flags.append("COMBINED_INTERACTION_FAIL_DESPITE_INDIVIDUAL_PASS")
        else:
            flags.append("INDIVIDUAL_TENSION_OR_SHEAR_EXCEEDED")

    if claimed_pass is not None and claimed_pass and (not governing_pass):
        flags.append("FALSE_PASS_OMITTED_TENSION_SHEAR_INTERACTION")

    return {
        "status": "PASS" if (governing_pass and not flags) else "FAIL",
        "flags": flags,
        "r_n": round(r_n, 6),
        "r_v": round(r_v, 6),
        "trilinear_sum": round(trilinear_sum, 6),
        "trilinear_pass": trilinear_pass,
        "nonlinear_index": round(nonlinear_val, 6),
        "nonlinear_pass": nonlinear_pass,
        "governing_pass": governing_pass,
    }


# ---------------------------------------------------------------------------
# Axis 3: Partially Correlated Verifier Cascades (arXiv:2607.13918v1)
# ---------------------------------------------------------------------------

def _sigmoid(x: float) -> float:
    if x >= 0.0:
        z = math.exp(-min(x, 700.0))
        return 1.0 / (1.0 + z)
    z = math.exp(max(x, -700.0))
    return z / (1.0 + z)


def _beta_moment(a: float, b: float, k: int) -> float:
    m = 1.0
    for j in range(k):
        m *= (a + j) / (a + b + j)
    return m


def verifier_cascade_ceiling_guard(
    p0: float,
    m1: float,
    m2: float,
    blind_spot_mass: float,
    r_target: float,
    k_depth: int,
    rho_max: float = 0.15,
) -> Dict[str, Any]:
    """arXiv:2607.13918v1 Guard 1: R=2 correlation rho_hat & blind-spot ceiling r_inf."""
    if (
        not (0.0 < p0 < 1.0)
        or not (0.0 < m1 < 1.0)
        or not (m1 * m1 <= m2 <= m1 + 1e-12)
        or not (0.0 <= blind_spot_mass < 1.0)
        or not (0.0 < r_target < 1.0)
        or k_depth < 1
    ):
        return {"status": "FAIL", "flags": ["INVALID_CASCADE_INPUTS"]}

    rho_hat = (m2 - m1 * m1) / (m1 * (1.0 - m1))
    rho_hat = max(0.0, min(1.0 - 1e-12, rho_hat))

    # Blind-spot ceiling (Theorem 3.6): r_inf = p0 / (p0 + (1 - p0)*(1 - pi))
    if blind_spot_mass > 0.0:
        r_inf = p0 / (p0 + (1.0 - p0) * blind_spot_mass)
        evidence_cap_nats = -math.log(blind_spot_mass)
    else:
        r_inf = 1.0
        evidence_cap_nats = float("inf")

    ell0 = math.log(p0 / (1.0 - p0))
    # Naive independence Odds Law
    r_ind = _sigmoid(ell0 - k_depth * math.log(m1))

    # Correlated Beta(a, b) + blind-spot mixture: E[alpha^k] = pi * m_k^(Beta) + (1 - pi) * 1
    pi = 1.0 - blind_spot_mass
    if rho_hat > 1e-9:
        s = (1.0 / rho_hat) - 1.0
        a = m1 * s
        b = (1.0 - m1) * s
        mk_beta = _beta_moment(a, b, k_depth)
    else:
        mk_beta = m1 ** k_depth
    mk_mix = pi * mk_beta + blind_spot_mass
    r_corr = _sigmoid(ell0 - math.log(max(mk_mix, 1e-300)))

    fail_ratio = (1.0 - r_corr) / max(1.0 - r_ind, 1e-300)

    flags: List[str] = []
    if r_target >= r_inf - 1e-12:
        flags.append("FAIL_UNREACHABLE_CEILING")
    if rho_hat > rho_max + 1e-12:
        flags.append("FAIL_HIGH_CORRELATION")

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "rho_hat": round(rho_hat, 6),
        "r_inf": round(r_inf, 6),
        "evidence_cap_nats": round(evidence_cap_nats, 4) if math.isfinite(evidence_cap_nats) else None,
        "r_corr_k": round(r_corr, 6),
        "r_ind_k": round(r_ind, 6),
        "fail_underestimate_ratio": round(fail_ratio, 2),
    }


def verifier_cascade_trichotomy_guard(
    p0: float,
    a_alpha: float,
    b_alpha: float,
    a_beta: float,
    b_beta: float,
    k_planned: int,
) -> Dict[str, Any]:
    """arXiv:2607.13918v1 Guard 2: Theorem 4.1 tail trichotomy & harmful crossover k_dag."""
    if (
        not (0.0 < p0 < 1.0)
        or a_alpha <= 0.0
        or b_alpha <= 0.0
        or a_beta <= 0.0
        or b_beta <= 0.0
        or k_planned < 1
    ):
        return {"status": "FAIL", "flags": ["INVALID_TRICHOTOMY_INPUTS"]}

    alpha_bar = a_alpha / (a_alpha + b_alpha)
    beta_bar = a_beta / (a_beta + b_beta)
    mean_lr = beta_bar / alpha_bar

    ell0 = math.log(p0 / (1.0 - p0))
    m_alpha_k = _beta_moment(a_alpha, b_alpha, k_planned)
    m_beta_k = _beta_moment(a_beta, b_beta, k_planned)
    ell_k = ell0 + math.log(m_beta_k) - math.log(m_alpha_k)
    r_corr_k = _sigmoid(ell_k)
    r_ind_k = _sigmoid(ell0 + k_planned * math.log(mean_lr))

    # Per-gate marginal increment at step k_planned (j = k_planned - 1)
    j = k_planned - 1
    delta_k = math.log(
        ((a_beta + j) / (a_beta + b_beta + j))
        / ((a_alpha + j) / (a_alpha + b_alpha + j))
    )

    flags: List[str] = []
    if abs(b_alpha - b_beta) < 1e-12:
        regime = "PLATEAU"
        k_dag: Optional[float] = None
        flags.append("WARN_PLATEAU")
    elif b_alpha > b_beta:
        regime = "HELPFUL"
        k_dag = None
    else:
        regime = "HARMFUL"
        k_dag = (a_alpha * b_beta - a_beta * b_alpha) / (b_alpha - b_beta)
        if k_planned > max(0.0, k_dag):
            flags.append("FAIL_PAST_CROSSOVER_HARM")

    return {
        "status": "PASS" if ("FAIL_PAST_CROSSOVER_HARM" not in flags) else "FAIL",
        "flags": flags,
        "regime": regime,
        "mean_lr": round(mean_lr, 4),
        "k_dag": round(k_dag, 4) if k_dag is not None else None,
        "r_corr_k": round(r_corr_k, 6),
        "r_ind_k": round(r_ind_k, 6),
        "delta_k_nats": round(delta_k, 6),
    }


# ---------------------------------------------------------------------------
# Unified Wave 139 Dispatcher
# ---------------------------------------------------------------------------

def run_wave139_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Run all applicable Wave 139 (v10.126) guards on a structured payload."""
    results: Dict[str, Any] = {}
    if "api520_critical" in payload:
        results["api520_critical"] = api520_psv_critical_guard(**payload["api520_critical"])
    if "api520_subcritical" in payload:
        results["api520_subcritical"] = api520_psv_subcritical_guard(**payload["api520_subcritical"])
    if "aci318_breakout" in payload:
        results["aci318_breakout"] = aci318_anchor_breakout_guard(**payload["aci318_breakout"])
    if "aci318_interaction" in payload:
        results["aci318_interaction"] = aci318_tension_shear_interaction_guard(**payload["aci318_interaction"])
    if "cascade_ceiling" in payload:
        results["cascade_ceiling"] = verifier_cascade_ceiling_guard(**payload["cascade_ceiling"])
    if "cascade_trichotomy" in payload:
        results["cascade_trichotomy"] = verifier_cascade_trichotomy_guard(**payload["cascade_trichotomy"])

    all_pass = all(r.get("status") == "PASS" for r in results.values())
    return {
        "wave": 139,
        "version": "v10.126",
        "overall_status": "PASS" if (results and all_pass) else "FAIL",
        "guards_run": len(results),
        "results": results,
    }


# ---------------------------------------------------------------------------
# 12 Deterministic Selftests
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    # 1. API 520 Critical Benchmark 1 PASS (A=1.9045 in^2, Orifice L)
    r1 = api520_psv_critical_guard(
        w_flow=25000.0, p1_abs=179.696, p2_abs=74.696, t_abs=609.67,
        m_mw=44.097, k_cp_cv=1.13, z_comp=0.88, k_d=0.975, k_b=0.88, k_c=0.90,
        units="US", claimed_area=1.9045, claimed_orifice="L",
    )
    assert r1["status"] == "PASS" and r1["api526_orifice"] == "L" and abs(r1["area_in2"] - 1.9045) < 0.005, r1

    # 2. API 520 Critical Benchmark 1 FAIL (omit K_c & K_b -> 1.5083 in^2, Orifice K undersized)
    r2 = api520_psv_critical_guard(
        w_flow=25000.0, p1_abs=179.696, p2_abs=74.696, t_abs=609.67,
        m_mw=44.097, k_cp_cv=1.13, z_comp=0.88, k_d=0.975, k_b=0.88, k_c=0.90,
        units="US", claimed_area=1.5083, claimed_orifice="K",
    )
    assert r2["status"] == "FAIL", r2
    assert "OMITTED_KC_AND_KB_UNDERDESIGN" in r2["flags"], r2
    assert "API526_ORIFICE_UNDERSIZED" in r2["flags"], r2

    # 3. API 520 Subcritical Benchmark 2 PASS (SI, 4248.36 mm^2, Orifice Q)
    r3 = api520_psv_subcritical_guard(
        w_flow=24270.0, p1_abs=670.0, p2_abs=532.0, t_abs=348.0,
        m_mw=51.0, k_cp_cv=1.11, z_comp=0.90, k_d=0.975, k_c=1.0,
        units="SI", claimed_area=4248.36, claimed_orifice="Q",
    )
    assert r3["status"] == "PASS" and r3["api526_orifice"] == "Q" and abs(r3["area_mm2"] - 4248.36) < 2.0, r3

    # 4. API 520 Subcritical Benchmark 2 FAIL (wrong critical eq -> 3699.05 mm^2, Orifice P)
    r4 = api520_psv_subcritical_guard(
        w_flow=24270.0, p1_abs=670.0, p2_abs=532.0, t_abs=348.0,
        m_mw=51.0, k_cp_cv=1.11, z_comp=0.90, k_d=0.975, k_c=1.0,
        units="SI", claimed_area=3699.05, claimed_orifice="P",
    )
    assert r4["status"] == "FAIL", r4
    assert "WRONG_CRITICAL_EQUATION_USED_IN_SUBCRITICAL_FLOW" in r4["flags"], r4
    assert "API526_ORIFICE_UNDERSIZED" in r4["flags"], r4

    # 5. ACI 318-19 Benchmark 1 PASS (cast-in deep embedment h_ef=12 in., c_a=12 in., phi*N_cb=33.415 kips)
    r5 = aci318_anchor_breakout_guard(
        f_c_psi=4000.0, h_ef_in=12.0, anchor_type="cast_in", cracked=True,
        supp_reinf=False, c_a_min_in=12.0, use_deep_embedment_alt=True,
        claimed_phi_ncb_kips=33.415,
    )
    assert r5["status"] == "PASS" and abs(r5["phi_ncb_kips"] - 33.415) < 0.05, r5

    # 6. ACI 318-19 Benchmark 2 FAIL (post-installed Cat.2 true=5.540 vs uncracked/no-edge/cast-in traps)
    r6_uncracked = aci318_anchor_breakout_guard(
        f_c_psi=4000.0, h_ef_in=6.0, anchor_type="post_cat2", cracked=True,
        supp_reinf=False, c_a_min_in=4.5, claimed_phi_ncb_kips=7.757,
    )
    assert r6_uncracked["status"] == "FAIL" and "UNCRACKED_PSI_CN_USED_IN_CRACKED_CONCRETE" in r6_uncracked["flags"], r6_uncracked
    r6_all = aci318_anchor_breakout_guard(
        f_c_psi=4000.0, h_ef_in=6.0, anchor_type="post_cat2", cracked=True,
        supp_reinf=False, c_a_min_in=4.5, claimed_phi_ncb_kips=19.520,
    )
    assert r6_all["status"] == "FAIL" and abs(r6_all["phi_ncb_kips"] - 5.540) < 0.05, r6_all

    # 7. ACI 318-19 §17.8 Interaction PASS (nonlinear 0.9619 <= 1.0) vs FAIL (false pass at r_N=r_V=0.75)
    r7_pass = aci318_tension_shear_interaction_guard(
        n_ua_kips=28.0, phi_n_n_kips=33.415, v_ua_kips=8.0, phi_v_n_kips=20.0,
        method="nonlinear", claimed_pass=True,
    )
    assert r7_pass["status"] == "PASS" and abs(r7_pass["nonlinear_index"] - 0.9619) < 0.005, r7_pass
    r7_fail = aci318_tension_shear_interaction_guard(
        n_ua_kips=7.5, phi_n_n_kips=10.0, v_ua_kips=7.5, phi_v_n_kips=10.0,
        method="nonlinear", claimed_pass=True,
    )
    assert r7_fail["status"] == "FAIL" and "COMBINED_INTERACTION_FAIL_DESPITE_INDIVIDUAL_PASS" in r7_fail["flags"], r7_fail

    # 8. Cascade Ceiling Guard PASS (G1-1A: rho_hat=0.04, r_inf=0.99914 >= 0.99)
    r8 = verifier_cascade_ceiling_guard(
        p0=0.70, m1=0.30, m2=0.0984, blind_spot_mass=0.002, r_target=0.99, k_depth=5, rho_max=0.15,
    )
    assert r8["status"] == "PASS" and abs(r8["rho_hat"] - 0.04) < 1e-4 and abs(r8["r_inf"] - 0.99914) < 1e-4, r8

    # 9. Cascade Ceiling Guard FAIL (G1-1B: rho_hat=0.30, r_inf=0.97902 < 0.99)
    r9 = verifier_cascade_ceiling_guard(
        p0=0.70, m1=0.30, m2=0.153, blind_spot_mass=0.05, r_target=0.99, k_depth=10, rho_max=0.15,
    )
    assert r9["status"] == "FAIL", r9
    assert "FAIL_UNREACHABLE_CEILING" in r9["flags"] and "FAIL_HIGH_CORRELATION" in r9["flags"], r9
    assert r9["fail_underestimate_ratio"] > 5000.0, r9

    # 10. Cascade Trichotomy Guard PASS (G2-2A: b_alpha=3.0 > b_beta=1.0 -> HELPFUL)
    r10 = verifier_cascade_trichotomy_guard(
        p0=0.50, a_alpha=1.2, b_alpha=3.0, a_beta=4.0, b_beta=1.0, k_planned=8,
    )
    assert r10["status"] == "PASS" and r10["regime"] == "HELPFUL" and r10["delta_k_nats"] > 0.0, r10

    # 11. Cascade Trichotomy Guard FAIL (G2-2B: b_alpha=1.5 < b_beta=3.0, k_dag=2.0, k=12 -> HARMFUL despite mean_lr=2.0)
    r11 = verifier_cascade_trichotomy_guard(
        p0=0.50, a_alpha=0.5, b_alpha=1.5, a_beta=3.0, b_beta=3.0, k_planned=12,
    )
    assert r11["status"] == "FAIL" and r11["regime"] == "HARMFUL", r11
    assert abs(r11["k_dag"] - 2.0) < 1e-6 and "FAIL_PAST_CROSSOVER_HARM" in r11["flags"], r11
    assert r11["delta_k_nats"] < 0.0 and abs(r11["r_corr_k"] - 0.542565) < 1e-4, r11

    # 12. Unified Wave 139 Dispatcher PASS across all 6 guards
    r12 = run_wave139_guards({
        "api520_critical": {"w_flow": 25000.0, "p1_abs": 179.696, "p2_abs": 74.696, "t_abs": 609.67, "m_mw": 44.097, "k_cp_cv": 1.13, "z_comp": 0.88, "k_b": 0.88, "k_c": 0.90},
        "api520_subcritical": {"w_flow": 24270.0, "p1_abs": 670.0, "p2_abs": 532.0, "t_abs": 348.0, "m_mw": 51.0, "k_cp_cv": 1.11, "z_comp": 0.90},
        "aci318_breakout": {"f_c_psi": 4000.0, "h_ef_in": 12.0, "c_a_min_in": 12.0, "use_deep_embedment_alt": True},
        "aci318_interaction": {"n_ua_kips": 28.0, "phi_n_n_kips": 33.415, "v_ua_kips": 8.0, "phi_v_n_kips": 20.0},
        "cascade_ceiling": {"p0": 0.70, "m1": 0.30, "m2": 0.0984, "blind_spot_mass": 0.002, "r_target": 0.99, "k_depth": 5},
        "cascade_trichotomy": {"p0": 0.50, "a_alpha": 1.2, "b_alpha": 3.0, "a_beta": 4.0, "b_beta": 1.0, "k_planned": 8},
    })
    assert r12["overall_status"] == "PASS" and r12["guards_run"] == 6, r12
    print("WAVE139_SELFTESTS_PASS: 12/12")


if __name__ == "__main__":
    _run_selftests()
