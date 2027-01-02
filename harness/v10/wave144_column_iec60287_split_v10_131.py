"""APEX-HERMES v10.131 (Wave 144) — Deterministic Column, Cable Ampacity & SPLIT Compute Guards.

Pure-Python stdlib guards covering three verified external domains:
1. AISC 360-22 Chapters E & H + Appendix 8:
   - Section E3 Flexural Buckling (governing max(KxLx/rx, KyLy/ry), transition Fy/Fe=2.25,
     Eqs. E3-2/E3-3, phi_c=0.90).
   - Chapter H Eqs. H1-1a / H1-1b & Appendix 8 P-delta amplification B_1 = max(1, Cm/(1-a*Pr/Pe1))
     with Direct Analysis Method EI* = 0.8*tau_b*EI and curvature sign check.
2. IEC 60287-1-1 / Neher-McGrath Underground Cable Ampacity:
   - Full AC resistance (temperature + skin y_s + proximity y_p), dielectric loss W_d,
     cylindrical T_1/T_3, exact Kennelly soil T_4, and thermal back-substitution invariant.
   - Multi-cable flat-formation image-method mutual heating Delta_T4 (middle cable hottest).
3. SPLIT — Sample, Mix, or Verify? Allocating Test-Time Compute under Imperfect Verifiers
   (Srinivasan Iyengar, arXiv:2610.23255v1, Oct 2026):
   - Exact polynomial integration of multi-generator Eq. (1) & Prop. 5(a) ceiling saturation guard.
   - Correlated majority-vote re-verification Prop. 2(c) Eq. (2) backfire guard (Fk/F1 > Tk/T1).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# Axis 1: AISC 360-22 Chapters E & H + Appendix 8
# ---------------------------------------------------------------------------


def _aisc_e3_fn(kl_over_r: float, fy_ksi: float, e_ksi: float) -> Tuple[float, float, str]:
    f_e = (math.pi ** 2) * e_ksi / (kl_over_r ** 2)
    ratio = fy_ksi / f_e
    if ratio <= 2.25:
        return (0.658 ** ratio) * fy_ksi, f_e, "INELASTIC_E3_2"
    return 0.877 * f_e, f_e, "ELASTIC_E3_3"


def aisc360_22_column_buckling_guard(
    a_g_in2: float,
    r_x_in: float,
    r_y_in: float,
    l_x_ft: float,
    l_y_ft: float,
    k_x: float = 1.0,
    k_y: float = 1.0,
    fy_ksi: float = 50.0,
    e_ksi: float = 29000.0,
    phi_c: float = 0.90,
    claimed_phi_pn_kips: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """AISC 360-22 Section E3 nonslender column flexural buckling guard."""
    slend_x = (float(k_x) * float(l_x_ft) * 12.0) / float(r_x_in)
    slend_y = (float(k_y) * float(l_y_ft) * 12.0) / float(r_y_in)
    if slend_y >= slend_x:
        gov_axis, gov_slend = "Y", slend_y
    else:
        gov_axis, gov_slend = "X", slend_x

    f_n, f_e, regime = _aisc_e3_fn(gov_slend, float(fy_ksi), float(e_ksi))
    p_n = f_n * float(a_g_in2)
    phi_pn = float(phi_c) * p_n

    flags: List[str] = []
    status = "PASS"
    if claimed_phi_pn_kips is not None:
        cp = float(claimed_phi_pn_kips)
        other_slend = slend_x if gov_axis == "Y" else slend_y
        fn_other, _, _ = _aisc_e3_fn(other_slend, float(fy_ksi), float(e_ksi))
        phi_pn_other = float(phi_c) * fn_other * float(a_g_in2)
        if abs(other_slend - gov_slend) > 1.0 and abs(cp - phi_pn_other) / max(phi_pn_other, 1e-9) < 0.015:
            flags.append("TRAP_USED_NON_GOVERNING_AXIS_SLENDERNESS")

        phi_pn_wrong_eq = (
            float(phi_c) * (0.877 * f_e) * float(a_g_in2)
            if regime == "INELASTIC_E3_2"
            else float(phi_c) * ((0.658 ** (float(fy_ksi) / f_e)) * float(fy_ksi)) * float(a_g_in2)
        )
        if abs(cp - phi_pn_wrong_eq) / max(phi_pn_wrong_eq, 1e-9) < 0.015:
            flags.append("TRAP_WRONG_BUCKLING_REGIME_EQUATION")

        if abs(float(k_y) - 1.0) > 0.05 or abs(float(k_x) - 1.0) > 0.05:
            slend_k1 = max((float(l_x_ft) * 12.0) / float(r_x_in), (float(l_y_ft) * 12.0) / float(r_y_in))
            fn_k1, _, _ = _aisc_e3_fn(slend_k1, float(fy_ksi), float(e_ksi))
            phi_pn_k1 = float(phi_c) * fn_k1 * float(a_g_in2)
            if abs(cp - phi_pn_k1) / max(phi_pn_k1, 1e-9) < 0.015:
                flags.append("TRAP_FORGOT_EFFECTIVE_LENGTH_FACTOR_K")

        if abs(cp - phi_pn) / max(phi_pn, 1e-9) > rel_tol:
            status = "FAIL"

    return {
        "guard": "aisc360_22_column_buckling_guard",
        "status": status,
        "governing_axis": gov_axis,
        "governing_slenderness": round(gov_slend, 4),
        "regime": regime,
        "F_e_ksi": round(f_e, 4),
        "F_n_ksi": round(f_n, 4),
        "phi_P_n_kips": round(phi_pn, 2),
        "flags": flags,
    }


def aisc360_22_beam_column_guard(
    p_r_kips: float,
    p_c_kips: float,
    m_1_kipft: float,
    m_2_kipft: float,
    m_cx_kipft: float,
    i_x_in4: float,
    l_x_ft: float,
    a_g_in2: float,
    fy_ksi: float = 50.0,
    e_ksi: float = 29000.0,
    k_1: float = 1.0,
    m_ry_kipft: float = 0.0,
    m_cy_kipft: float = 1.0,
    alpha: float = 1.0,
    use_dam: bool = True,
    claimed_interaction: Optional[float] = None,
    abs_tol: float = 0.01,
) -> Dict[str, Any]:
    """AISC 360-22 Appendix 8 B_1 amplification & Chapter H Eqs. H1-1a/H1-1b guard.

    Sign convention: m_1_kipft / m_2_kipft > 0 for reverse curvature, < 0 for single curvature.
    """
    pr = float(p_r_kips)
    pc = float(p_c_kips)
    m1_over_m2 = float(m_1_kipft) / float(m_2_kipft)
    c_m = 0.6 - 0.4 * m1_over_m2

    p_y = float(fy_ksi) * float(a_g_in2)
    if use_dam:
        ratio_py = (float(alpha) * pr) / p_y
        tau_b = 1.0 if ratio_py <= 0.5 else 4.0 * ratio_py * (1.0 - ratio_py)
        ei_star = 0.8 * tau_b * float(e_ksi) * float(i_x_in4)
    else:
        tau_b = 1.0
        ei_star = float(e_ksi) * float(i_x_in4)

    l_c1_in = float(k_1) * float(l_x_ft) * 12.0
    p_e1 = (math.pi ** 2) * ei_star / (l_c1_in ** 2)
    b1_raw = c_m / (1.0 - (float(alpha) * pr) / p_e1)
    b1 = max(1.0, b1_raw)

    m_rx = b1 * abs(float(m_2_kipft))
    pr_over_pc = pr / pc
    m_term = (m_rx / float(m_cx_kipft)) + (abs(float(m_ry_kipft)) / float(m_cy_kipft))
    if pr_over_pc >= 0.20:
        eq_used = "H1-1a"
        interaction = pr_over_pc + (8.0 / 9.0) * m_term
    else:
        eq_used = "H1-1b"
        interaction = (pr_over_pc / 2.0) + m_term

    flags: List[str] = []
    status = "PASS" if interaction <= 1.0 + 1e-9 else "FAIL_CAPACITY"

    if claimed_interaction is not None:
        ci = float(claimed_interaction)
        # Check dropped B1 >= 1.0 floor
        if b1_raw < 0.98:
            m_rx_nofloor = b1_raw * abs(float(m_2_kipft))
            mt_nf = (m_rx_nofloor / float(m_cx_kipft)) + (abs(float(m_ry_kipft)) / float(m_cy_kipft))
            inter_nf = pr_over_pc + (8.0 / 9.0) * mt_nf if pr_over_pc >= 0.2 else (pr_over_pc / 2.0) + mt_nf
            if abs(ci - inter_nf) < 0.015:
                flags.append("TRAP_DROPPED_B1_GE_1_FLOOR")

        # Check wrong H1-1a/H1-1b branch
        inter_wrong_branch = (
            (pr_over_pc / 2.0) + m_term if eq_used == "H1-1a" else pr_over_pc + (8.0 / 9.0) * m_term
        )
        if abs(ci - inter_wrong_branch) < 0.015:
            flags.append("TRAP_WRONG_H1_1A_H1_1B_BRANCH")

        # Check omitted DAM 0.8 factor
        if use_dam:
            p_e1_nodam = (math.pi ** 2) * float(e_ksi) * float(i_x_in4) / (l_c1_in ** 2)
            b1_nodam = max(1.0, c_m / (1.0 - (float(alpha) * pr) / p_e1_nodam))
            mt_nd = (b1_nodam * abs(float(m_2_kipft)) / float(m_cx_kipft)) + (
                abs(float(m_ry_kipft)) / float(m_cy_kipft)
            )
            inter_nd = pr_over_pc + (8.0 / 9.0) * mt_nd if pr_over_pc >= 0.2 else (pr_over_pc / 2.0) + mt_nd
            if abs(inter_nd - interaction) > 0.008 and abs(ci - inter_nd) < 0.008:
                flags.append("TRAP_OMITTED_DAM_0_8_STIFFNESS_REDUCTION")

        if abs(ci - interaction) > abs_tol:
            status = "FAIL_AUDIT"

    return {
        "guard": "aisc360_22_beam_column_guard",
        "status": status,
        "eq_used": eq_used,
        "C_m": round(c_m, 4),
        "tau_b": round(tau_b, 4),
        "P_e1_kips": round(p_e1, 2),
        "B_1_raw": round(b1_raw, 4),
        "B_1": round(b1, 4),
        "M_rx_kipft": round(m_rx, 2),
        "interaction": round(interaction, 4),
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# Axis 2: IEC 60287-1-1 / Neher-McGrath Underground Cable Ampacity
# ---------------------------------------------------------------------------


def iec60287_ac_resistance(
    r0_ohm_m: float,
    alpha_20: float,
    theta_c: float,
    freq_hz: float,
    d_c_mm: float,
    spacing_mm: float,
    k_s: float = 1.0,
    k_p: float = 1.0,
) -> Dict[str, float]:
    """IEC 60287-1-1 §2.1 conductor AC resistance at operating temperature theta_c."""
    r_dc_theta = float(r0_ohm_m) * (1.0 + float(alpha_20) * (float(theta_c) - 20.0))
    xs2 = (8.0 * math.pi * float(freq_hz) / r_dc_theta) * 1e-7 * float(k_s)
    xs = math.sqrt(xs2)
    if xs <= 2.8:
        y_s = (xs ** 4) / (192.0 + 0.8 * (xs ** 4))
    elif xs <= 3.8:
        y_s = -0.136 - 0.0177 * xs + 0.0563 * (xs ** 2)
    else:
        y_s = 0.354 * xs + 0.733

    xp2 = (8.0 * math.pi * float(freq_hz) / r_dc_theta) * 1e-7 * float(k_p)
    xp4 = xp2 ** 2
    fp = xp4 / (192.0 + 0.8 * xp4)
    dc_s = float(d_c_mm) / float(spacing_mm)
    y_p = fp * (dc_s ** 2) * (0.312 * (dc_s ** 2) + 1.18 / (fp + 0.27))

    r_ac = r_dc_theta * (1.0 + y_s + y_p)
    return {"R_dc_theta": r_dc_theta, "y_s": y_s, "y_p": y_p, "R_ac": r_ac}


def iec60287_cable_ampacity_guard(
    delta_theta_k: float,
    r0_ohm_m: float,
    alpha_20: float,
    theta_max_c: float,
    freq_hz: float,
    d_c_mm: float,
    t1_mm: float,
    rho_t1: float,
    d_a_prime_mm: float,
    t3_mm: float,
    rho_t3: float,
    burial_depth_m: float,
    rho_soil: float,
    spacing_mm: float,
    u_ll_kv: float,
    eps_r: float = 2.5,
    tan_delta: float = 0.001,
    lambda_1: float = 0.0,
    lambda_2: float = 0.0,
    t2_kmw: float = 0.0,
    n_cores: int = 1,
    delta_t4_mutual: float = 0.0,
    claimed_ampacity_a: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """IEC 60287-1-1 / 60287-2-1 steady-state buried cable ampacity & invariant guard."""
    res = iec60287_ac_resistance(r0_ohm_m, alpha_20, theta_max_c, freq_hz, d_c_mm, spacing_mm)
    r_ac = res["R_ac"]

    d_i_mm = float(d_c_mm) + 2.0 * float(t1_mm)
    d_e_mm = float(d_a_prime_mm) + 2.0 * float(t3_mm)
    c_f_m = (float(eps_r) * 1e-9) / (18.0 * math.log(d_i_mm / float(d_c_mm)))
    u0_v = (float(u_ll_kv) * 1000.0) / math.sqrt(3.0)
    w_d = 2.0 * math.pi * float(freq_hz) * c_f_m * (u0_v ** 2) * float(tan_delta)

    t1 = (float(rho_t1) / (2.0 * math.pi)) * math.log(1.0 + 2.0 * float(t1_mm) / float(d_c_mm))
    t3 = (float(rho_t3) / (2.0 * math.pi)) * math.log(1.0 + 2.0 * float(t3_mm) / float(d_a_prime_mm))
    u_val = (2.0 * float(burial_depth_m)) / (d_e_mm / 1000.0)
    t4_self = (float(rho_soil) / (2.0 * math.pi)) * math.log(u_val + math.sqrt(u_val * u_val - 1.0))
    t4_eff = t4_self + float(delta_t4_mutual)

    n = int(n_cores)
    num = float(delta_theta_k) - w_d * (0.5 * t1 + n * (float(t2_kmw) + t3 + t4_eff))
    den = (
        r_ac * t1
        + n * r_ac * (1.0 + float(lambda_1)) * float(t2_kmw)
        + n * r_ac * (1.0 + float(lambda_1) + float(lambda_2)) * (t3 + t4_eff)
    )
    i_amp = math.sqrt(max(num, 0.0) / den)

    # Back-substitution thermal invariant check
    dtheta_check = (
        (i_amp * i_amp * r_ac + 0.5 * w_d) * t1
        + (i_amp * i_amp * r_ac * (1.0 + float(lambda_1)) + w_d) * n * float(t2_kmw)
        + (i_amp * i_amp * r_ac * (1.0 + float(lambda_1) + float(lambda_2)) + w_d) * n * (t3 + t4_eff)
    )

    flags: List[str] = []
    status = "PASS"
    if claimed_ampacity_a is not None:
        ci = float(claimed_ampacity_a)
        den_r0 = den * (float(r0_ohm_m) / r_ac)
        i_r0 = math.sqrt(max(num, 0.0) / den_r0)
        if abs(ci - i_r0) / max(i_r0, 1e-9) < 0.015:
            flags.append("TRAP_USED_20C_DC_RESISTANCE_R0")

        if float(lambda_1) > 0.05:
            den_nol1 = r_ac * t1 + n * r_ac * float(t2_kmw) + n * r_ac * (1.0 + float(lambda_2)) * (t3 + t4_eff)
            i_nol1 = math.sqrt(max(num, 0.0) / den_nol1)
            if abs(ci - i_nol1) / max(i_nol1, 1e-9) < 0.015:
                flags.append("TRAP_OMITTED_SHEATH_LOSS_LAMBDA1")

        if float(delta_t4_mutual) > 0.05:
            num_nomut = float(delta_theta_k) - w_d * (0.5 * t1 + n * (float(t2_kmw) + t3 + t4_self))
            den_nomut = (
                r_ac * t1
                + n * r_ac * (1.0 + float(lambda_1)) * float(t2_kmw)
                + n * r_ac * (1.0 + float(lambda_1) + float(lambda_2)) * (t3 + t4_self)
            )
            i_nomut = math.sqrt(max(num_nomut, 0.0) / den_nomut)
            if abs(ci - i_nomut) / max(i_nomut, 1e-9) < 0.015:
                flags.append("TRAP_OMITTED_MUTUAL_HEATING_DELTA_T4")

        if abs(ci - i_amp) / max(i_amp, 1e-9) > rel_tol:
            status = "FAIL"

    return {
        "guard": "iec60287_cable_ampacity_guard",
        "status": status,
        "R_ac_uohm_m": round(r_ac * 1e6, 4),
        "W_d_w_m": round(w_d, 6),
        "T_1": round(t1, 6),
        "T_3": round(t3, 6),
        "T_4_eff": round(t4_eff, 6),
        "ampacity_A": round(i_amp, 2),
        "thermal_invariant_err_K": round(abs(dtheta_check - float(delta_theta_k)), 8),
        "flags": flags,
    }


def iec60287_flat_mutual_heating_guard(
    burial_depth_m: float,
    phase_spacing_m: float,
    rho_soil: float,
) -> Dict[str, Any]:
    """IEC 60287-2-1 image-method mutual heating Delta_T4 for 3-cable flat formation."""
    l_m = float(burial_depth_m)
    s_m = float(phase_spacing_m)
    coeff = float(rho_soil) / (2.0 * math.pi)

    # Middle cable: two neighbors at distance s_m, image distance sqrt((2L)^2 + s^2)
    d_img_1 = math.hypot(2.0 * l_m, s_m)
    d_img_2 = math.hypot(2.0 * l_m, 2.0 * s_m)
    dt4_middle = coeff * 2.0 * math.log(d_img_1 / s_m)
    dt4_outer = coeff * (math.log(d_img_1 / s_m) + math.log(d_img_2 / (2.0 * s_m)))

    return {
        "guard": "iec60287_flat_mutual_heating_guard",
        "status": "PASS",
        "delta_T4_middle_kmw": round(dt4_middle, 6),
        "delta_T4_outer_kmw": round(dt4_outer, 6),
        "hottest_cable": "MIDDLE",
    }


# ---------------------------------------------------------------------------
# Axis 3: SPLIT — Sample, Mix, or Verify? (arXiv:2610.23255v1)
# ---------------------------------------------------------------------------


def _poly_mul(a: List[float], b: List[float]) -> List[float]:
    out = [0.0] * (len(a) + len(b) - 1)
    for i, ai in enumerate(a):
        for j, bj in enumerate(b):
            out[i + j] += ai * bj
    return out


def _poly_pow_linear(s: float, power: int) -> List[float]:
    """Exact polynomial coefficients of (1 - s*u)^power."""
    res = [1.0]
    base = [1.0, -s]
    p = int(power)
    while p > 0:
        if p & 1:
            res = _poly_mul(res, base)
        base = _poly_mul(base, base)
        p >>= 1
    return res


def split_precision_ceiling_guard(
    generators: Sequence[Tuple[int, float, float, float]],
    n_proposed_single: Optional[int] = None,
    delta_min: float = 0.01,
) -> Dict[str, Any]:
    """SPLIT Prop. 1 Eq. (1) exact multi-generator verified success & Prop. 5(a) ceiling guard.

    Each generator tuple is (n_m, p_m, tau_m, f_m).
    """
    # Exact polynomial expansion of Eq. (1) integrand on [0, 1]
    total_poly: List[float] = [0.0]
    for m_idx, (n_m, p_m, tau_m, f_m) in enumerate(generators):
        if n_m <= 0:
            continue
        a_m = float(tau_m) * float(p_m)
        s_m = a_m + float(f_m) * (1.0 - float(p_m))
        term = [float(n_m) * a_m]
        term = _poly_mul(term, _poly_pow_linear(s_m, n_m - 1))
        for l_idx, (n_l, p_l, tau_l, f_l) in enumerate(generators):
            if l_idx == m_idx or n_l <= 0:
                continue
            a_l = float(tau_l) * float(p_l)
            s_l = a_l + float(f_l) * (1.0 - float(p_l))
            term = _poly_mul(term, _poly_pow_linear(s_l, n_l))
        if len(term) > len(total_poly):
            total_poly.extend([0.0] * (len(term) - len(total_poly)))
        for idx, c in enumerate(term):
            total_poly[idx] += c

    s_exact = sum(c / (deg + 1.0) for deg, c in enumerate(total_poly))

    status = "PASS"
    flags: List[str] = []
    ceiling_single: Optional[float] = None
    s_proposed: Optional[float] = None
    marginal_gain: Optional[float] = None

    if len(generators) == 1:
        n_cur, p, tau, f_rate = generators[0]
        a = float(tau) * float(p)
        s = a + float(f_rate) * (1.0 - float(p))
        ceiling_single = a / s if s > 0 else 0.0
        if n_proposed_single is not None:
            s_proposed = ceiling_single * (1.0 - ((1.0 - s) ** int(n_proposed_single)))
            marginal_gain = s_proposed - s_exact
            if marginal_gain < float(delta_min):
                status = "FAIL_CEILING_SATURATED"
                flags.append("TRAP_WASTED_SCALING_AT_VERIFIER_CEILING")

    return {
        "guard": "split_precision_ceiling_guard",
        "status": status,
        "S_exact": round(s_exact, 10),
        "S_ceiling_single": None if ceiling_single is None else round(ceiling_single, 6),
        "S_proposed": None if s_proposed is None else round(s_proposed, 6),
        "marginal_gain": None if marginal_gain is None else round(marginal_gain, 6),
        "flags": flags,
    }


def _binomial_majority(k_odd: int, q: float) -> float:
    half = (int(k_odd) + 1) // 2
    return sum(
        math.comb(int(k_odd), j) * (q ** j) * ((1.0 - q) ** (int(k_odd) - j))
        for j in range(half, int(k_odd) + 1)
    )


def split_verifier_backfire_guard(
    d_c_law: Sequence[Tuple[float, float]],
    d_w_law: Sequence[Tuple[float, float]],
    k_odd: int,
    p_task: float = 0.25,
) -> Dict[str, Any]:
    """SPLIT Prop. 2(c) Eq. (2) correlated majority-vote re-verification backfire guard."""
    if int(k_odd) < 1 or int(k_odd) % 2 == 0:
        raise ValueError("k_odd must be a positive odd integer")

    t1 = sum(float(w) * float(q) for w, q in d_c_law)
    f1 = sum(float(w) * float(q) for w, q in d_w_law)
    tk = sum(float(w) * _binomial_majority(k_odd, float(q)) for w, q in d_c_law)
    fk = sum(float(w) * _binomial_majority(k_odd, float(q)) for w, q in d_w_law)

    ratio_f = fk / max(f1, 1e-12)
    ratio_t = tk / max(t1, 1e-12)
    backfires = ratio_f > ratio_t + 1e-12

    ceil_1 = (float(p_task) * t1) / (float(p_task) * t1 + (1.0 - float(p_task)) * f1)
    ceil_k = (float(p_task) * tk) / (float(p_task) * tk + (1.0 - float(p_task)) * fk)

    flags: List[str] = []
    if backfires:
        flags.append("TRAP_CORRELATED_REVERIFICATION_BACKFIRE")
    elif fk > f1 + 1e-9:
        flags.append("NOTE_FK_GT_F1_BUT_TK_GROWTH_COMPENSATES")

    return {
        "guard": "split_verifier_backfire_guard",
        "status": "FAIL_VERIFIER_BACKFIRE" if backfires else "PASS",
        "k_odd": int(k_odd),
        "T_1": round(t1, 4),
        "F_1": round(f1, 4),
        "T_k": round(tk, 4),
        "F_k": round(fk, 4),
        "F_k_over_F_1": round(ratio_f, 4),
        "T_k_over_T_1": round(ratio_t, 4),
        "ceiling_1": round(ceil_1, 4),
        "ceiling_k": round(ceil_k, 4),
        "flags": flags,
    }


def run_wave144_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified dispatcher for Wave 144 (v10.131) guards."""
    results: Dict[str, Any] = {}
    if "aisc_column" in payload:
        results["aisc_column"] = aisc360_22_column_buckling_guard(**payload["aisc_column"])
    if "aisc_beam_column" in payload:
        results["aisc_beam_column"] = aisc360_22_beam_column_guard(**payload["aisc_beam_column"])
    if "iec60287_ampacity" in payload:
        results["iec60287_ampacity"] = iec60287_cable_ampacity_guard(**payload["iec60287_ampacity"])
    if "iec60287_mutual" in payload:
        results["iec60287_mutual"] = iec60287_flat_mutual_heating_guard(**payload["iec60287_mutual"])
    if "split_ceiling" in payload:
        results["split_ceiling"] = split_precision_ceiling_guard(**payload["split_ceiling"])
    if "split_backfire" in payload:
        results["split_backfire"] = split_verifier_backfire_guard(**payload["split_backfire"])
    return results


# ---------------------------------------------------------------------------
# 12 Deterministic Selftests
# ---------------------------------------------------------------------------


def _run_selftests() -> None:
    passed = 0
    total = 12

    # 1. AISC 360-22 W14x90 Inelastic Column PASS (K=1.0, L=20 ft, phi*Pn=876.70 kips)
    r1 = aisc360_22_column_buckling_guard(
        a_g_in2=26.5, r_x_in=6.14, r_y_in=3.70, l_x_ft=20.0, l_y_ft=20.0,
        claimed_phi_pn_kips=876.70,
    )
    assert r1["status"] == "PASS" and abs(r1["phi_P_n_kips"] - 876.70) < 0.1, r1
    passed += 1

    # 2. AISC 360-22 W14x90 Elastic Column Trap (K=2.0, forgetting K -> 876.70 vs 355.72 kips)
    r2 = aisc360_22_column_buckling_guard(
        a_g_in2=26.5, r_x_in=6.14, r_y_in=3.70, l_x_ft=20.0, l_y_ft=20.0,
        k_x=2.0, k_y=2.0, claimed_phi_pn_kips=876.70,
    )
    assert (
        r2["status"] == "FAIL"
        and abs(r2["phi_P_n_kips"] - 355.72) < 0.1
        and "TRAP_FORGOT_EFFECTIVE_LENGTH_FACTOR_K" in r2["flags"]
    ), r2
    passed += 1

    # 3. AISC 360-22 Beam-Column H1-1a PASS (DAM 0.8*EI, single curvature -> 0.7839)
    r3 = aisc360_22_beam_column_guard(
        p_r_kips=450.0, p_c_kips=1015.30, m_1_kipft=-160.0, m_2_kipft=200.0,
        m_cx_kipft=573.77, i_x_in4=999.0, l_x_ft=24.0, a_g_in2=26.5,
        claimed_interaction=0.7839,
    )
    assert r3["status"] == "PASS" and r3["eq_used"] == "H1-1a" and abs(r3["B_1"] - 1.0994) < 0.002, r3
    passed += 1

    # 4. AISC 360-22 Beam-Column Traps: H1-1b dropped B1>=1 floor (0.2950 vs 0.5967)
    r4 = aisc360_22_beam_column_guard(
        p_r_kips=150.0, p_c_kips=1015.30, m_1_kipft=150.0, m_2_kipft=300.0,
        m_cx_kipft=573.77, i_x_in4=999.0, l_x_ft=24.0, a_g_in2=26.5,
        claimed_interaction=0.2950,
    )
    assert (
        r4["status"] == "FAIL_AUDIT"
        and r4["eq_used"] == "H1-1b"
        and "TRAP_DROPPED_B1_GE_1_FLOOR" in r4["flags"]
    ), r4
    passed += 1

    # 5. IEC 60287 132 kV XLPE Single-Core Cable PASS (1216.39 A, thermal invariant < 1e-6 K)
    cable_base = dict(
        delta_theta_k=70.0, r0_ohm_m=28.3e-6, alpha_20=0.00393, theta_max_c=90.0,
        freq_hz=50.0, d_c_mm=30.3, t1_mm=16.0, rho_t1=3.5, d_a_prime_mm=67.3,
        t3_mm=4.0, rho_t3=3.5, burial_depth_m=1.0, rho_soil=1.0,
        u_ll_kv=132.0, eps_r=2.5, tan_delta=0.001,
    )
    r5 = iec60287_cable_ampacity_guard(
        **cable_base, spacing_mm=75.3, lambda_1=0.137000, claimed_ampacity_a=1216.39,
    )
    assert (
        r5["status"] == "PASS"
        and abs(r5["ampacity_A"] - 1216.39) < 0.2
        and r5["thermal_invariant_err_K"] < 1e-6
    ), r5
    passed += 1

    # 6. IEC 60287 Trap: using 20 C DC resistance R0 (1437.59 A -> FAIL + flag)
    r6 = iec60287_cable_ampacity_guard(
        **cable_base, spacing_mm=75.3, lambda_1=0.137000, claimed_ampacity_a=1437.59,
    )
    assert r6["status"] == "FAIL" and "TRAP_USED_20C_DC_RESISTANCE_R0" in r6["flags"], r6
    passed += 1

    # 7. IEC 60287 3-Cable Flat Formation Mutual Heating (Delta_T4_mid=0.664374 -> 767.95 A)
    mut = iec60287_flat_mutual_heating_guard(burial_depth_m=1.0, phase_spacing_m=0.25, rho_soil=1.0)
    r7 = iec60287_cable_ampacity_guard(
        **cable_base, spacing_mm=250.0, lambda_1=0.962783,
        delta_t4_mutual=mut["delta_T4_middle_kmw"], claimed_ampacity_a=767.95,
    )
    assert (
        r7["status"] == "PASS"
        and abs(mut["delta_T4_middle_kmw"] - 0.664374) < 1e-4
        and abs(r7["ampacity_A"] - 767.95) < 0.2
    ), (mut, r7)
    passed += 1

    # 8. IEC 60287 Flat Formation Trap: omitting mutual heating (1014.34 A -> FAIL + flag)
    r8 = iec60287_cable_ampacity_guard(
        **cable_base, spacing_mm=250.0, lambda_1=0.962783,
        delta_t4_mutual=mut["delta_T4_middle_kmw"], claimed_ampacity_a=1014.34,
    )
    assert r8["status"] == "FAIL" and "TRAP_OMITTED_MUTUAL_HEATING_DELTA_T4" in r8["flags"], r8
    passed += 1

    # 9. SPLIT Guard 1 PASS (N: 1->8, gain=+0.5571) & FAIL_CEILING_SATURATED (N: 12->40, gain=+0.00325)
    r9a = split_precision_ceiling_guard([(1, 0.25, 0.90, 0.05)], n_proposed_single=8, delta_min=0.05)
    r9b = split_precision_ceiling_guard([(12, 0.25, 0.80, 0.20)], n_proposed_single=40, delta_min=0.01)
    assert (
        r9a["status"] == "PASS"
        and abs(r9a["marginal_gain"] - 0.557128) < 1e-4
        and r9b["status"] == "FAIL_CEILING_SATURATED"
        and "TRAP_WASTED_SCALING_AT_VERIFIER_CEILING" in r9b["flags"]
    ), (r9a, r9b)
    passed += 1

    # 10. SPLIT Guard 1 Exact Multi-Generator Polynomial Eq. (1): 0.7143424067
    r10 = split_precision_ceiling_guard([(4, 0.25, 0.80, 0.20), (4, 0.40, 0.85, 0.08)])
    assert abs(r10["S_exact"] - 0.7143424067) < 1e-8, r10
    passed += 1

    # 11. SPLIT Guard 2 Backfire FAIL (2B: F5/F1=1.0903 > T5/T1=1.0432)
    r11 = split_verifier_backfire_guard(
        d_c_law=[(0.60, 0.85), (0.40, 0.35)],
        d_w_law=[(0.65, 0.70), (0.35, 0.15)],
        k_odd=5, p_task=0.25,
    )
    assert (
        r11["status"] == "FAIL_VERIFIER_BACKFIRE"
        and r11["ceiling_k"] < r11["ceiling_1"]
        and "TRAP_CORRELATED_REVERIFICATION_BACKFIRE" in r11["flags"]
    ), r11
    passed += 1

    # 12. SPLIT Guard 2 Subtle PASS (2C: F5 > F1 yet F5/F1=1.0991 < T5/T1=1.1405 -> ceiling rises)
    r12 = split_verifier_backfire_guard(
        d_c_law=[(0.70, 0.60), (0.30, 0.85)],
        d_w_law=[(0.60, 0.70), (0.40, 0.10)],
        k_odd=5, p_task=0.25,
    )
    assert (
        r12["status"] == "PASS"
        and r12["ceiling_k"] > r12["ceiling_1"]
        and "NOTE_FK_GT_F1_BUT_TK_GROWTH_COMPENSATES" in r12["flags"]
    ), r12
    passed += 1

    print(f"WAVE144_SELFTESTS: {passed}/{total} PASS")


if __name__ == "__main__":
    _run_selftests()
