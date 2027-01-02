"""APEX-HERMES v10.129 (Wave 142) — Deterministic Structural, Electrical & Sequential Guards.

Pure-Python stdlib guards covering three verified external domains:
1. AISC 360-22 Chapters F & J:
   - Section F2 Lateral-Torsional Buckling (L_p, L_r, r_ts, C_b, inelastic/elastic LTB,
     phi_b = 0.90, catching omitted M_p cap, C_b=1 default, Z_x/S_x swap, omitted J term).
   - Sections J3.7/J3.8 & Table J3.2 Eccentrically Loaded Bolt Groups (exact Crawford-Kulak
     ICR bisection solver vs conservative elastic vector method) & combined tension-shear
     interaction Eq. J3-3a for Group 120 (A325) / Group 150 (A490).
2. IEC 60909-0:2026 (Ed. 3.0) & IEEE 551 Comparison:
   - Three-phase short-circuit I''_k = c*U_n/(sqrt(3)*Z_k), transformer factor K_T,
     peak factor kappa = 1.02 + 0.98*exp(-3*R/X), i_p, i_dc(t).
   - Thermal equivalent short-circuit current I_th = I''_k*sqrt(m+n) with exact DC
     heat-effect factor m and IEC 60364-4-43 / 60949 adiabatic S_min = I_th*sqrt(T_k)/k.
3. Anytime-Valid LLM Evaluation with Cost-Aware Adaptive Generation Depth
   (Tatiana Bielakova, ETH Zurich, arXiv:2612.17256, Dec 2026):
   - Task-level cluster aGRAPA e-process & Ville stopping guard (Eqs. 2-3, Prop. 2).
   - Cost-aware optimal generation depth J_general* / J_EA* & efficiency-loss guard (Eqs. 4-6).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# Axis 1: AISC 360-22 Chapters F & J — LTB & Eccentric Bolt Groups
# ---------------------------------------------------------------------------

_AISC_BOLT_TABLE_J32: Dict[str, Tuple[float, float]] = {
    "A325-N": (90.0, 54.0),
    "A325-X": (90.0, 68.0),
    "GROUP120-N": (90.0, 54.0),
    "GROUP120-X": (90.0, 68.0),
    "A490-N": (113.0, 68.0),
    "A490-X": (113.0, 84.0),
    "GROUP150-N": (113.0, 68.0),
    "GROUP150-X": (113.0, 84.0),
}


def aisc360_22_cb(m_max: float, m_a: float, m_b: float, m_c: float) -> float:
    """AISC 360-22 Eq. F1-1 moment-gradient factor C_b."""
    mm = abs(float(m_max))
    denom = 2.5 * mm + 3.0 * abs(float(m_a)) + 4.0 * abs(float(m_b)) + 3.0 * abs(float(m_c))
    if denom <= 0.0:
        return 1.0
    return (12.5 * mm) / denom


def aisc360_22_ltb_guard(
    fy_ksi: float,
    e_ksi: float,
    z_x_in3: float,
    s_x_in3: float,
    r_y_in: float,
    r_ts_in: float,
    j_in4: float,
    h_o_in: float,
    l_b_ft: float,
    c_b: float = 1.0,
    c_torsion: float = 1.0,
    phi_b: float = 0.90,
    claimed_mn_kipft: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """AISC 360-22 Section F2 LTB flexural capacity guard for doubly symmetric compact I-shapes."""
    fy = float(fy_ksi)
    e_mod = float(e_ksi)
    zx = float(z_x_in3)
    sx = float(s_x_in3)
    ry = float(r_y_in)
    rts = float(r_ts_in)
    j_val = float(j_in4)
    ho = float(h_o_in)
    lb_in = float(l_b_ft) * 12.0
    cb = float(c_b)
    c_val = float(c_torsion)

    m_p_kipin = fy * zx
    m_r_kipin = 0.7 * fy * sx
    l_p_in = 1.76 * ry * math.sqrt(e_mod / fy)
    jc_sxho = (j_val * c_val) / (sx * ho)
    l_r_in = (
        1.95
        * rts
        * (e_mod / (0.7 * fy))
        * math.sqrt(jc_sxho + math.sqrt(jc_sxho * jc_sxho + 6.76 * ((0.7 * fy / e_mod) ** 2)))
    )

    if lb_in <= l_p_in:
        regime = "PLASTIC_YIELDING"
        mn_uncapped_kipin = m_p_kipin
    elif lb_in <= l_r_in:
        regime = "INELASTIC_LTB"
        mn_uncapped_kipin = cb * (
            m_p_kipin - (m_p_kipin - m_r_kipin) * ((lb_in - l_p_in) / (l_r_in - l_p_in))
        )
    else:
        regime = "ELASTIC_LTB"
        slender = lb_in / rts
        f_cr = (
            (cb * (math.pi ** 2) * e_mod)
            / (slender ** 2)
            * math.sqrt(1.0 + 0.078 * jc_sxho * (slender ** 2))
        )
        mn_uncapped_kipin = f_cr * sx

    mn_kipin = min(mn_uncapped_kipin, m_p_kipin)
    mn_kipft = mn_kipin / 12.0
    phi_mn_kipft = float(phi_b) * mn_kipft
    capped_at_mp = mn_uncapped_kipin > m_p_kipin + 1e-6

    # Trap diagnostics
    flags: List[str] = []
    status = "PASS"
    rel_err: Optional[float] = None
    if claimed_mn_kipft is not None:
        c_val_ft = float(claimed_mn_kipft)
        rel_err = abs(c_val_ft - mn_kipft) / max(mn_kipft, 1e-9)
        if capped_at_mp and abs(c_val_ft - (mn_uncapped_kipin / 12.0)) / (mn_uncapped_kipin / 12.0) < 0.02:
            flags.append("TRAP_FORGOT_CB_CAP_AT_MP")
        if regime == "INELASTIC_LTB" and cb > 1.02:
            mn_cb1 = min(
                m_p_kipin - (m_p_kipin - m_r_kipin) * ((lb_in - l_p_in) / (l_r_in - l_p_in)),
                m_p_kipin,
            ) / 12.0
            if abs(c_val_ft - mn_cb1) / max(mn_cb1, 1e-9) < 0.015:
                flags.append("TRAP_ASSUMED_CB_EQ_1")
            mn_zx_mr = min(
                cb * (m_p_kipin - (m_p_kipin - 0.7 * fy * zx) * ((lb_in - l_p_in) / (l_r_in - l_p_in))),
                m_p_kipin,
            ) / 12.0
            if abs(c_val_ft - mn_zx_mr) / max(mn_zx_mr, 1e-9) < 0.015:
                flags.append("TRAP_USED_ZX_INSTEAD_OF_SX_IN_MR")
        if regime == "ELASTIC_LTB":
            slender = lb_in / rts
            mn_no_j = min(((cb * (math.pi ** 2) * e_mod) / (slender ** 2)) * sx, m_p_kipin) / 12.0
            if abs(c_val_ft - mn_no_j) / max(mn_no_j, 1e-9) < 0.015:
                flags.append("TRAP_OMITTED_TORSIONAL_J_TERM")
        if rel_err > rel_tol:
            status = "FAIL"

    return {
        "guard": "aisc360_22_ltb_guard",
        "status": status,
        "regime": regime,
        "l_p_ft": round(l_p_in / 12.0, 4),
        "l_r_ft": round(l_r_in / 12.0, 4),
        "m_p_kipft": round(m_p_kipin / 12.0, 4),
        "m_r_kipft": round(m_r_kipin / 12.0, 4),
        "m_n_kipft": round(mn_kipft, 4),
        "phi_m_n_kipft": round(phi_mn_kipft, 4),
        "capped_at_mp": capped_at_mp,
        "rel_error": None if rel_err is None else round(rel_err, 6),
        "flags": flags,
    }


def aisc360_22_bolt_icr_interaction_guard(
    bolt_coords_in: Sequence[Tuple[float, float]],
    eccentricity_x_in: float,
    bolt_diameter_in: float,
    bolt_grade: str,
    f_rv_ksi: Optional[float] = None,
    phi: float = 0.75,
    claimed_c_icr: Optional[float] = None,
    claimed_fnt_prime_ksi: Optional[float] = None,
) -> Dict[str, Any]:
    """AISC 360-22 Ch. J eccentric bolt group ICR solver + Eq. J3-3a combined tension-shear."""
    grade_key = bolt_grade.strip().upper().replace(" ", "")
    if grade_key not in _AISC_BOLT_TABLE_J32:
        raise ValueError(f"Unsupported bolt grade: {bolt_grade}")
    f_nt, f_nv = _AISC_BOLT_TABLE_J32[grade_key]
    a_b = 0.25 * math.pi * (float(bolt_diameter_in) ** 2)
    phi_rn_shear = float(phi) * f_nv * a_b

    # Center coordinates around bolt group centroid
    n_bolts = len(bolt_coords_in)
    cx = sum(x for x, _ in bolt_coords_in) / n_bolts
    cy = sum(y for _, y in bolt_coords_in) / n_bolts
    pts = [(float(x) - cx, float(y) - cy) for x, y in bolt_coords_in]
    e_x = float(eccentricity_x_in)

    # Elastic vector method
    i_p = sum(x * x + y * y for x, y in pts)
    max_r_el = 0.0
    for x, y in pts:
        # Unit vertical load P=1 -> Fy_i = 1/n + e_x * x / Ip, Fx_i = -e_x * y / Ip
        fy_i = (1.0 / n_bolts) + (e_x * x) / i_p
        fx_i = -(e_x * y) / i_p
        max_r_el = max(max_r_el, math.hypot(fx_i, fy_i))
    c_elastic = 1.0 / max_r_el if max_r_el > 0 else float(n_bolts)

    # Exact Crawford-Kulak ICR bisection for pure vertical load (IC lies on x-axis at x_ic < 0)
    delta_max = 0.34
    r_at_dmax = (1.0 - math.exp(-10.0 * delta_max)) ** 0.55

    def icr_eval(r_o: float) -> Tuple[float, float, float]:
        # IC at (-r_o, 0), vertical load at (+e_x, 0) => lever arm (r_o + e_x)
        dists = [math.hypot(x + r_o, y) for x, y in pts]
        d_max = max(dists)
        sum_fy = 0.0
        sum_m = 0.0
        for (x, _y), d_i in zip(pts, dists):
            if d_i <= 1e-12:
                continue
            delta_i = delta_max * (d_i / d_max)
            r_norm = ((1.0 - math.exp(-10.0 * delta_i)) ** 0.55) / r_at_dmax
            sum_fy += r_norm * ((x + r_o) / d_i)
            sum_m += r_norm * d_i
        # Equilibrium: P_from_fy = sum_fy, P_from_m = sum_m / (r_o + e_x)
        p_fy = sum_fy
        p_m = sum_m / (r_o + e_x)
        return p_fy - p_m, p_fy, p_m

    lo, hi = 1e-6, 100.0 * max(1.0, e_x)
    f_lo, _, _ = icr_eval(lo)
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        f_mid, _, _ = icr_eval(mid)
        if abs(f_mid) < 1e-13:
            lo = hi = mid
            break
        if (f_lo <= 0.0 and f_mid <= 0.0) or (f_lo >= 0.0 and f_mid >= 0.0):
            lo, f_lo = mid, f_mid
        else:
            hi = mid
    r_o_sol = 0.5 * (lo + hi)
    _, c_icr, _ = icr_eval(r_o_sol)
    phi_pn_icr_kip = c_icr * phi_rn_shear
    phi_pn_elastic_kip = c_elastic * phi_rn_shear

    # Combined tension-shear Eq. J3-3a
    fnt_prime_raw: Optional[float] = None
    fnt_prime_ksi: Optional[float] = None
    phi_rn_tension_kip: Optional[float] = None
    if f_rv_ksi is not None:
        frv = float(f_rv_ksi)
        fnt_prime_raw = 1.3 * f_nt - (f_nt / (float(phi) * f_nv)) * frv
        fnt_prime_ksi = min(max(fnt_prime_raw, 0.0), f_nt)
        phi_rn_tension_kip = float(phi) * fnt_prime_ksi * a_b

    flags: List[str] = []
    status = "PASS"
    if claimed_c_icr is not None:
        rel_c = abs(float(claimed_c_icr) - c_icr) / max(c_icr, 1e-9)
        if abs(float(claimed_c_icr) - n_bolts) / n_bolts < 0.02:
            flags.append("TRAP_IGNORED_ECCENTRICITY")
        if abs(float(claimed_c_icr) - (c_icr * r_at_dmax)) / (c_icr * r_at_dmax) < 0.005:
            flags.append("TRAP_NORMALIZED_TO_RULT_NOT_R034")
        if rel_c > 0.015:
            status = "FAIL"

    if claimed_fnt_prime_ksi is not None and fnt_prime_ksi is not None and f_rv_ksi is not None:
        c_fnt = float(claimed_fnt_prime_ksi)
        if fnt_prime_raw is not None and fnt_prime_raw > f_nt and abs(c_fnt - fnt_prime_raw) < 0.2:
            flags.append("TRAP_FORGOT_FNT_CAP_J3_3A")
        fnt_no_phi = min(1.3 * f_nt - (f_nt / f_nv) * float(f_rv_ksi), f_nt)
        if abs(fnt_no_phi - fnt_prime_ksi) > 1.0 and abs(c_fnt - fnt_no_phi) / max(fnt_no_phi, 1e-9) < 0.015:
            flags.append("TRAP_OMITTED_PHI_IN_J3_3A_DENOM")
        if abs(c_fnt - fnt_prime_ksi) / max(fnt_prime_ksi, 1e-9) > 0.015:
            status = "FAIL"

    return {
        "guard": "aisc360_22_bolt_icr_interaction_guard",
        "status": status,
        "r_o_in": round(r_o_sol, 5),
        "c_icr": round(c_icr, 4),
        "c_elastic": round(c_elastic, 4),
        "phi_pn_icr_kip": round(phi_pn_icr_kip, 3),
        "phi_pn_elastic_kip": round(phi_pn_elastic_kip, 3),
        "f_nt_prime_ksi": None if fnt_prime_ksi is None else round(fnt_prime_ksi, 3),
        "phi_rn_tension_kip": None if phi_rn_tension_kip is None else round(phi_rn_tension_kip, 3),
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# Axis 2: IEC 60909-0:2026 & IEEE 551 — Short-Circuit & Busbar Thermal Withstand
# ---------------------------------------------------------------------------

_IEC_K_FACTORS: Dict[str, float] = {
    "CU_PVC_LE300": 115.0,
    "CU_PVC_GT300": 103.0,
    "CU_XLPE": 143.0,
    "AL_PVC_LE300": 76.0,
    "AL_PVC_GT300": 68.0,
    "AL_XLPE": 94.0,
}


def iec60909_kappa(r_ohm: float, x_ohm: float) -> float:
    """IEC 60909-0 Eq. (55) peak asymmetrical short-circuit factor kappa."""
    ratio = float(r_ohm) / max(float(x_ohm), 1e-12)
    return 1.02 + 0.98 * math.exp(-3.0 * ratio)


def iec60909_short_circuit_guard(
    u_n_v: float,
    r_k_ohm: float,
    x_k_ohm: float,
    c_factor: float = 1.10,
    freq_hz: float = 50.0,
    t_dc_s: float = 0.010,
    claimed_ik_ka: Optional[float] = None,
    claimed_ip_ka: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """IEC 60909-0:2026 three-phase short-circuit I''_k, kappa, peak i_p, and i_dc(t) guard."""
    z_k = math.hypot(float(r_k_ohm), float(x_k_ohm))
    ik_ka = (float(c_factor) * float(u_n_v)) / (math.sqrt(3.0) * z_k) / 1000.0
    kappa = iec60909_kappa(r_k_ohm, x_k_ohm)
    ip_ka = kappa * math.sqrt(2.0) * ik_ka
    r_over_x = float(r_k_ohm) / max(float(x_k_ohm), 1e-12)
    idc_ka = math.sqrt(2.0) * ik_ka * math.exp(-2.0 * math.pi * float(freq_hz) * float(t_dc_s) * r_over_x)

    # Diagnostic traps
    ik_no_c = (1.0 * float(u_n_v)) / (math.sqrt(3.0) * z_k) / 1000.0
    ik_no_sqrt3 = (float(c_factor) * float(u_n_v)) / z_k / 1000.0
    ip_no_sqrt2 = kappa * ik_ka
    xr = 1.0 / max(r_over_x, 1e-12)
    ip_ieee_halfcycle = (1.0 + math.exp(-math.pi / xr)) * math.sqrt(2.0) * ik_ka

    flags: List[str] = []
    status = "PASS"
    if claimed_ik_ka is not None:
        cik = float(claimed_ik_ka)
        if abs(c_factor - 1.0) > 0.02 and abs(cik - ik_no_c) / max(ik_no_c, 1e-9) < 0.01:
            flags.append("TRAP_OMITTED_IEC_C_FACTOR")
        if abs(cik - ik_no_sqrt3) / max(ik_no_sqrt3, 1e-9) < 0.01:
            flags.append("TRAP_OMITTED_SQRT3_3PHASE")
        if abs(cik - ik_ka) / max(ik_ka, 1e-9) > rel_tol:
            status = "FAIL"

    if claimed_ip_ka is not None:
        cip = float(claimed_ip_ka)
        if abs(cip - ip_no_sqrt2) / max(ip_no_sqrt2, 1e-9) < 0.01:
            flags.append("TRAP_OMITTED_SQRT2_IN_IP")
        if abs(cip - ip_ieee_halfcycle) / max(ip_ieee_halfcycle, 1e-9) < 0.005 and (
            abs(ip_ieee_halfcycle - ip_ka) / max(ip_ka, 1e-9) > 0.01
        ):
            flags.append("TRAP_NON_CONSERVATIVE_IEEE_HALFCYCLE")
        if abs(cip - ip_ka) / max(ip_ka, 1e-9) > rel_tol:
            status = "FAIL"

    return {
        "guard": "iec60909_short_circuit_guard",
        "status": status,
        "z_k_ohm": round(z_k, 6),
        "x_over_r": round(xr, 4),
        "ik_double_prime_ka": round(ik_ka, 4),
        "kappa": round(kappa, 5),
        "i_p_ka": round(ip_ka, 4),
        "i_dc_t_ka": round(idc_ka, 4),
        "flags": flags,
    }


def iec60909_thermal_busbar_guard(
    ik_double_prime_ka: float,
    kappa: float,
    t_k_s: float,
    material_insulation: str,
    freq_hz: float = 50.0,
    n_factor: float = 1.0,
    claimed_ith_ka: Optional[float] = None,
    claimed_s_min_mm2: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """IEC 60909-0 thermal equivalent current I_th and IEC 60364-4-43 adiabatic S_min guard."""
    mat_key = material_insulation.strip().upper()
    if mat_key not in _IEC_K_FACTORS:
        raise ValueError(f"Unsupported material/insulation key: {material_insulation}")
    k_val = _IEC_K_FACTORS[mat_key]

    kap = float(kappa)
    if kap <= 1.0001 or kap >= 2.0:
        raise ValueError("kappa must lie in (1.0, 2.0)")
    ln_k_minus_1 = math.log(kap - 1.0)
    m_factor = (math.exp(4.0 * float(freq_hz) * float(t_k_s) * ln_k_minus_1) - 1.0) / (
        2.0 * float(freq_hz) * float(t_k_s) * ln_k_minus_1
    )
    ith_ka = float(ik_double_prime_ka) * math.sqrt(m_factor + float(n_factor))
    s_min_mm2 = (ith_ka * 1000.0) * math.sqrt(float(t_k_s)) / k_val

    flags: List[str] = []
    status = "PASS"
    if mat_key.endswith("_PVC_LE300") and s_min_mm2 > 300.0:
        flags.append("PVC_EXCEEDS_300MM2_REDUCE_K_FACTOR")

    if claimed_ith_ka is not None:
        cith = float(claimed_ith_ka)
        if m_factor > 0.03 and abs(cith - float(ik_double_prime_ka)) / max(float(ik_double_prime_ka), 1e-9) < 0.005:
            flags.append("TRAP_OMITTED_DC_HEAT_FACTOR_M")
        if abs(cith - ith_ka) / max(ith_ka, 1e-9) > rel_tol:
            status = "FAIL"

    if claimed_s_min_mm2 is not None:
        cs = float(claimed_s_min_mm2)
        if mat_key == "CU_PVC_LE300":
            s_xlpe = (ith_ka * 1000.0) * math.sqrt(float(t_k_s)) / _IEC_K_FACTORS["CU_XLPE"]
            if abs(cs - s_xlpe) / max(s_xlpe, 1e-9) < 0.015:
                flags.append("TRAP_USED_XLPE_K_FOR_PVC")
        if abs(cs - s_min_mm2) / max(s_min_mm2, 1e-9) > rel_tol:
            status = "FAIL"

    return {
        "guard": "iec60909_thermal_busbar_guard",
        "status": status,
        "m_factor": round(m_factor, 6),
        "n_factor": float(n_factor),
        "i_th_ka": round(ith_ka, 5),
        "k_factor": k_val,
        "s_min_mm2": round(s_min_mm2, 2),
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# Axis 3: Anytime-Valid Cost-Aware Adaptive Generation Depth (arXiv:2612.17256)
# ---------------------------------------------------------------------------


def cluster_agrapa_eprocess_guard(
    task_rollout_diffs: Sequence[Sequence[float]],
    delta_0: float = 0.0,
    alpha: float = 0.05,
    eps: float = 0.001,
    gamma_num: float = 0.05,
) -> Dict[str, Any]:
    """Task-level cluster aGRAPA e-process & Ville stopping guard (arXiv:2612.17256, Eqs. 2-3).

    Performs strictly ONE multiplicative update per task using predictable estimates
    (from tasks 1..g-1 only) to prevent Type-I inflation under within-task correlation.
    """
    threshold = 1.0 / float(alpha)
    e_val = 1.0
    stopped_task: Optional[int] = None
    lambda_cap = (1.0 - float(eps)) / (1.0 + float(delta_0))

    prev_means: List[float] = []
    prev_j: List[int] = []
    ss_within = 0.0
    df_within = 0
    total_rollouts_used = 0
    min_mult_factor = 1.0

    for idx, diffs in enumerate(task_rollout_diffs, start=1):
        j_g = len(diffs)
        if j_g < 1:
            raise ValueError("Each task must have at least 1 rollout difference")
        y_g = sum(float(x) for x in diffs) / j_g

        # Predictable parameters from strictly prior tasks (n = idx - 1)
        n_prev = len(prev_means)
        if n_prev < 2:
            lam_g = 0.0
        else:
            y_bar = sum(prev_means) / n_prev
            delta_hat_pos = max(y_bar - float(delta_0), 0.0)
            sigma2_hat = max(1e-10, ss_within / df_within) if df_within > 0 else 1e-10
            s_y2 = sum((m - y_bar) ** 2 for m in prev_means) / (n_prev - 1)
            inv_j_bar = sum(1.0 / j for j in prev_j) / n_prev
            tau2_hat = max(1e-10, s_y2 - sigma2_hat * inv_j_bar)
            gamma_g = float(gamma_num) / math.sqrt(n_prev + 1.0)
            denom = tau2_hat + (sigma2_hat / j_g) + (delta_hat_pos ** 2) + gamma_g
            lam_g = min(max(delta_hat_pos / denom, 0.0), lambda_cap)

        mult_factor = 1.0 + lam_g * (y_g - float(delta_0))
        min_mult_factor = min(min_mult_factor, mult_factor)
        e_val *= mult_factor
        total_rollouts_used += j_g

        # Update history AFTER observing task g
        prev_means.append(y_g)
        prev_j.append(j_g)
        if j_g > 1:
            ss_within += sum((float(x) - y_g) ** 2 for x in diffs)
            df_within += j_g - 1

        if e_val >= threshold and stopped_task is None:
            stopped_task = idx
            break

    total_rollouts_all = sum(len(d) for d in task_rollout_diffs)
    savings_pct = (
        (1.0 - total_rollouts_used / max(total_rollouts_all, 1)) * 100.0
        if stopped_task is not None
        else 0.0
    )

    return {
        "guard": "cluster_agrapa_eprocess_guard",
        "status": "STOP_ACCEPT_H1" if stopped_task is not None else "CONTINUE_OR_FAIL_TO_REJECT",
        "tasks_evaluated": len(prev_means),
        "tasks_total": len(task_rollout_diffs),
        "stopped_task": stopped_task,
        "e_value": round(e_val, 4),
        "ville_threshold": round(threshold, 4),
        "min_mult_factor": round(min_mult_factor, 6),
        "nonnegative_invariant_ok": min_mult_factor >= float(eps) - 1e-9,
        "rollout_savings_pct": round(savings_pct, 2),
    }


def adaptive_depth_cost_guard(
    tau2: float,
    sigma2: float,
    delta: float,
    c0_over_c1: float,
    j_max: int = 40,
    claimed_j: Optional[int] = None,
) -> Dict[str, Any]:
    """Cost-aware optimal generation depth J_general* & J_EA* guard (arXiv:2612.17256, Eqs. 4-6)."""
    t2 = max(float(tau2), 1e-10)
    s2 = max(float(sigma2), 1e-10)
    d_pos = max(float(delta), 0.0)
    r_cost = float(c0_over_c1)

    j_gen_cont = math.sqrt(r_cost * (s2 / t2))
    j_ea_cont = math.sqrt(r_cost * (s2 / (t2 + d_pos * d_pos)))
    ratio_gen_ea = j_gen_cont / max(j_ea_cont, 1e-12)

    def obj_ea(j_int: int) -> float:
        return (r_cost + j_int) * (t2 + d_pos * d_pos + s2 / j_int)

    def obj_gen(j_int: int) -> float:
        return (r_cost + j_int) * (t2 + s2 / j_int)

    j_ea_opt = min(range(1, int(j_max) + 1), key=obj_ea)
    j_gen_opt = min(range(1, int(j_max) + 1), key=obj_gen)

    # Exact efficiency-loss bound (Appendix A.2)
    s_ratio = d_pos / math.sqrt(t2)
    d_rad = math.sqrt(1.0 + s_ratio * s_ratio)
    u_val = math.sqrt(1.0 / r_cost) * math.sqrt(s2 / t2)
    exact_loss = (u_val * ((d_rad - 1.0) ** 2)) / ((1.0 + u_val) * (d_rad * d_rad + u_val))
    upper_bound_loss = ((d_rad - 1.0) / (d_rad + 1.0)) ** 2

    flags: List[str] = []
    status = "PASS"
    waste_ratio: Optional[float] = None
    if claimed_j is not None:
        cj = int(claimed_j)
        f_opt = obj_ea(j_ea_opt)
        f_claimed = obj_ea(cj)
        waste_ratio = f_claimed / max(f_opt, 1e-12)
        if waste_ratio > 1.25:
            status = "FAIL_OVER_DEPTH_WASTE"
            flags.append("TRAP_SUBOPTIMAL_FIXED_GENERATION_DEPTH")

    return {
        "guard": "adaptive_depth_cost_guard",
        "status": status,
        "j_general_cont": round(j_gen_cont, 4),
        "j_ea_cont": round(j_ea_cont, 4),
        "j_general_opt": j_gen_opt,
        "j_ea_opt": j_ea_opt,
        "ratio_gen_over_ea": round(ratio_gen_ea, 4),
        "exact_efficiency_loss_pct": round(exact_loss * 100.0, 4),
        "loss_upper_bound_pct": round(upper_bound_loss * 100.0, 4),
        "waste_ratio_vs_opt": None if waste_ratio is None else round(waste_ratio, 3),
        "flags": flags,
    }


def run_wave142_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified dispatcher for Wave 142 (v10.129) guards."""
    results: Dict[str, Any] = {}
    if "aisc_ltb" in payload:
        results["aisc_ltb"] = aisc360_22_ltb_guard(**payload["aisc_ltb"])
    if "aisc_bolts" in payload:
        results["aisc_bolts"] = aisc360_22_bolt_icr_interaction_guard(**payload["aisc_bolts"])
    if "iec_sc" in payload:
        results["iec_sc"] = iec60909_short_circuit_guard(**payload["iec_sc"])
    if "iec_thermal" in payload:
        results["iec_thermal"] = iec60909_thermal_busbar_guard(**payload["iec_thermal"])
    if "agrapa_eprocess" in payload:
        results["agrapa_eprocess"] = cluster_agrapa_eprocess_guard(**payload["agrapa_eprocess"])
    if "adaptive_depth" in payload:
        results["adaptive_depth"] = adaptive_depth_cost_guard(**payload["adaptive_depth"])
    return results


# ---------------------------------------------------------------------------
# 12 Deterministic Selftests
# ---------------------------------------------------------------------------


def _run_selftests() -> None:
    passed = 0
    total = 12

    # W18x50 A992 common kwargs
    w18x50 = dict(
        fy_ksi=50.0, e_ksi=29000.0, z_x_in3=101.0, s_x_in3=88.9,
        r_y_in=1.65, r_ts_in=1.98, j_in4=1.24, h_o_in=17.4,
    )

    # 1. AISC 360-22 LTB Benchmark 1A: reverse curvature Cb=2.2727 capped at Mp=420.83 kip-ft
    r1 = aisc360_22_ltb_guard(**w18x50, l_b_ft=10.0, c_b=2.2727, claimed_mn_kipft=420.83)
    assert r1["status"] == "PASS" and r1["capped_at_mp"] is True and abs(r1["phi_m_n_kipft"] - 378.75) < 0.2, r1
    passed += 1

    # 2. AISC 360-22 LTB Trap 1A: forgetting Cb cap at Mp (818.67 kip-ft -> FAIL + flag)
    r2 = aisc360_22_ltb_guard(**w18x50, l_b_ft=10.0, c_b=2.2727, claimed_mn_kipft=818.67)
    assert r2["status"] == "FAIL" and "TRAP_FORGOT_CB_CAP_AT_MP" in r2["flags"], r2
    passed += 1

    # 3. AISC 360-22 LTB Trap 1C: elastic LTB Lb=25 ft omitting torsional J term (92.36 vs 144.14)
    r3 = aisc360_22_ltb_guard(**w18x50, l_b_ft=25.0, c_b=1.0, claimed_mn_kipft=92.36)
    assert (
        r3["status"] == "FAIL"
        and abs(r3["m_n_kipft"] - 144.14) < 0.5
        and "TRAP_OMITTED_TORSIONAL_J_TERM" in r3["flags"]
    ), r3
    passed += 1

    # 4. AISC 360-22 Eccentric 6-bolt group ICR PASS (C=1.2652, phi*Pn=22.64 kip) & Elastic=1.1110
    bolts_6 = [(-1.5, -3.0), (-1.5, 0.0), (-1.5, 3.0), (1.5, -3.0), (1.5, 0.0), (1.5, 3.0)]
    r4 = aisc360_22_bolt_icr_interaction_guard(
        bolt_coords_in=bolts_6, eccentricity_x_in=12.0, bolt_diameter_in=0.75,
        bolt_grade="A325-N", f_rv_ksi=36.0, claimed_c_icr=1.2652, claimed_fnt_prime_ksi=37.0,
    )
    assert (
        r4["status"] == "PASS"
        and abs(r4["c_icr"] - 1.2652) < 0.002
        and abs(r4["c_elastic"] - 1.1110) < 0.002
        and abs(r4["f_nt_prime_ksi"] - 37.0) < 0.1
    ), r4
    passed += 1

    # 5. AISC 360-22 Eq. J3-3a Trap: omitting phi=0.75 in denominator (57.0 vs 37.0 ksi)
    r5 = aisc360_22_bolt_icr_interaction_guard(
        bolt_coords_in=bolts_6, eccentricity_x_in=12.0, bolt_diameter_in=0.75,
        bolt_grade="A325-N", f_rv_ksi=36.0, claimed_fnt_prime_ksi=57.0,
    )
    assert r5["status"] == "FAIL" and "TRAP_OMITTED_PHI_IN_J3_3A_DENOM" in r5["flags"], r5
    passed += 1

    # 6. IEC 60909-0:2026 MV/LV 400V Busbar PASS (I''_k=25.3032 kA, kappa=1.59974, i_p=57.2454 kA)
    r6 = iec60909_short_circuit_guard(
        u_n_v=400.0, r_k_ohm=0.0017305, x_k_ohm=0.0098893, c_factor=1.10,
        claimed_ik_ka=25.3032, claimed_ip_ka=57.2454,
    )
    assert (
        r6["status"] == "PASS"
        and abs(r6["ik_double_prime_ka"] - 25.3032) < 0.02
        and abs(r6["i_p_ka"] - 57.2454) < 0.05
    ), r6
    passed += 1

    # 7. IEC 60909-0 Trap: omitted c=1.10 (23.0029 kA) & omitted sqrt(2) in i_p (40.4786 kA)
    r7 = iec60909_short_circuit_guard(
        u_n_v=400.0, r_k_ohm=0.0017305, x_k_ohm=0.0098893, c_factor=1.10,
        claimed_ik_ka=23.0029, claimed_ip_ka=40.4786,
    )
    assert (
        r7["status"] == "FAIL"
        and "TRAP_OMITTED_IEC_C_FACTOR" in r7["flags"]
        and "TRAP_OMITTED_SQRT2_IN_IP" in r7["flags"]
    ), r7
    passed += 1

    # 8. IEC 60909-0 Thermal Withstand BM2 (20 kV, X/R=15, Tk=0.1s: m=0.50107, Ith=9.7262 kA)
    r8 = iec60909_thermal_busbar_guard(
        ik_double_prime_ka=7.9386, kappa=1.82236, t_k_s=0.1,
        material_insulation="CU_XLPE", claimed_ith_ka=9.7262, claimed_s_min_mm2=21.51,
    )
    assert r8["status"] == "PASS" and abs(r8["m_factor"] - 0.50107) < 0.001, r8
    passed += 1

    # 9. IEC 60909-0 Thermal Trap: omitting DC factor m at Tk=0.1s & using XLPE k for PVC
    r9 = iec60909_thermal_busbar_guard(
        ik_double_prime_ka=25.3032, kappa=1.59974, t_k_s=0.5,
        material_insulation="CU_PVC_LE300", claimed_ith_ka=25.3032, claimed_s_min_mm2=127.54,
    )
    assert (
        r9["status"] == "FAIL"
        and "TRAP_OMITTED_DC_HEAT_FACTOR_M" in r9["flags"]
        and "TRAP_USED_XLPE_K_FOR_PVC" in r9["flags"]
    ), r9
    passed += 1

    # 10. arXiv:2612.17256 Cluster aGRAPA Early Stop PASS on clear H1 (delta=+0.35, stops early)
    h1_tasks = [[0.35 + 0.05 * ((i % 2) * 2 - 1) for i in range(10)] for _ in range(40)]
    r10 = cluster_agrapa_eprocess_guard(h1_tasks, delta_0=0.0, alpha=0.05)
    assert (
        r10["status"] == "STOP_ACCEPT_H1"
        and r10["stopped_task"] is not None
        and r10["stopped_task"] < 20
        and r10["nonnegative_invariant_ok"] is True
        and r10["rollout_savings_pct"] > 50.0
    ), r10
    passed += 1

    # 11. arXiv:2612.17256 Cluster aGRAPA Null H0 Safety (oscillating zero-mean tasks -> no false stop)
    h0_tasks = [[0.20 if (g % 2 == 0) else -0.20 for _ in range(10)] for g in range(30)]
    r11 = cluster_agrapa_eprocess_guard(h0_tasks, delta_0=0.0, alpha=0.05)
    assert r11["status"] == "CONTINUE_OR_FAIL_TO_REJECT" and r11["e_value"] < 20.0, r11
    passed += 1

    # 12. arXiv:2612.17256 Adaptive Depth Cost Guard (Strong signal PASS & Weak signal 3x waste FAIL)
    r12a = adaptive_depth_cost_guard(tau2=0.044, sigma2=0.176, delta=2.0 * math.sqrt(0.044), c0_over_c1=1.0)
    r12b = adaptive_depth_cost_guard(
        tau2=0.11, sigma2=0.11, delta=0.25 * math.sqrt(0.11), c0_over_c1=10.0, claimed_j=40,
    )
    assert (
        r12a["j_general_opt"] == 2
        and r12a["j_ea_opt"] == 1
        and abs(r12a["ratio_gen_over_ea"] - math.sqrt(5.0)) < 0.002
        and r12b["j_ea_opt"] == 3
        and r12b["status"] == "FAIL_OVER_DEPTH_WASTE"
        and r12b["waste_ratio_vs_opt"] is not None
        and r12b["waste_ratio_vs_opt"] > 2.95
    ), (r12a, r12b)
    passed += 1

    print(f"WAVE142_SELFTESTS: {passed}/{total} PASS")


if __name__ == "__main__":
    _run_selftests()
