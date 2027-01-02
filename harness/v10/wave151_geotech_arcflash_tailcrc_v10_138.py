"""APEX-HERMES v10.138 (Wave 151) — Deterministic Engineering & Verification Guards.

Pure Python stdlib guards synthesized from non-Kaggle standards & late-2026 arXiv:
1. Vesic/Hansen Shallow Foundation Bearing Capacity with 3 Groundwater Table Regimes
2. Terzaghi 1D Consolidation Settlement (NC / OC Case A / OC Case B) & Time-Rate
3. IEC 60909 / IEEE 3002.3 3-Phase Transformer Bolted Short-Circuit & Asymmetrical Peak Current
4. IEEE 1584-2002 / NFPA 70E Annex D (Ralph Lee) Arc-Flash Incident Energy & Boundary
5. Tail-CRC (arXiv:2611.31065, Nov 2026) Single-Rollout Conformal Risk Control (Tail NLL & CVaR Dual)
6. Tail-CRC (arXiv:2611.31065, Nov 2026) Theorem 1 Penalty-RL Starvation-Recovery Dichotomy Guard
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence


# ---------------------------------------------------------------------------
# 1. Vesic / Hansen Shallow Foundation Bearing Capacity + GWT Regimes Guard
# ---------------------------------------------------------------------------

def vesic_bearing_capacity_gwt_guard(
    b_m: float,
    l_m: float,
    df_m: float,
    dw_m: float,
    c_kpa: float,
    phi_deg: float,
    gamma_kn_m3: float,
    gamma_sat_kn_m3: float,
    gamma_w_kn_m3: float = 9.81,
    fs: float = 3.0,
    reported_qu_kpa: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify Vesic/Hansen bearing capacity across GWT regimes (Cases 1, 2, 3) and catch traps."""
    if min(b_m, l_m, gamma_kn_m3, gamma_sat_kn_m3, gamma_w_kn_m3, fs) <= 0.0 or min(df_m, dw_m, c_kpa, phi_deg) < 0.0:
        raise ValueError("Invalid negative or zero geotechnical parameter.")
    if b_m > l_m + 1e-12:
        raise ValueError("Require footing width B <= length L.")
    if phi_deg >= 89.0:
        raise ValueError("Friction angle phi_deg must be < 89 deg.")

    phi = math.radians(phi_deg)
    tan_phi = math.tan(phi)
    sin_phi = math.sin(phi)
    gamma_sub = gamma_sat_kn_m3 - gamma_w_kn_m3

    if phi_deg == 0.0:
        nq = 1.0
        nc = math.pi + 2.0
        ng_vesic = 0.0
        ng_meyerhof = 0.0
        ng_ec7 = 0.0
    else:
        nq = math.exp(math.pi * tan_phi) * (math.tan(math.pi / 4.0 + phi / 2.0) ** 2)
        nc = (nq - 1.0) / tan_phi
        ng_vesic = 2.0 * (nq + 1.0) * tan_phi
        ng_meyerhof = (nq - 1.0) * math.tan(1.4 * phi)
        ng_ec7 = 2.0 * (nq - 1.0) * tan_phi

    # De Beer / Vesic shape factors
    sc = 1.0 + (b_m / l_m) * (nq / nc)
    sq = 1.0 + (b_m / l_m) * tan_phi
    sg = max(1.0 - 0.4 * (b_m / l_m), 0.6)

    # Hansen / Vesic depth factors
    ratio_df_b = df_m / b_m
    k_depth = ratio_df_b if ratio_df_b <= 1.0 else math.atan(ratio_df_b)
    dq = 1.0 + 2.0 * tan_phi * ((1.0 - sin_phi) ** 2) * k_depth
    dg = 1.0
    dc = (1.0 + 0.4 * k_depth) if phi_deg == 0.0 else (dq - (1.0 - dq) / (nc * tan_phi))
    dc_simplified = 1.0 + 0.4 * k_depth

    # Groundwater table 3 regimes
    if dw_m <= df_m:
        gwt_case = "CASE_1_ABOVE_BASE"
        q_eff = gamma_kn_m3 * dw_m + gamma_sub * (df_m - dw_m)
        gamma_eff = gamma_sub
    elif dw_m < df_m + b_m:
        gwt_case = "CASE_2_WITHIN_B_BELOW_BASE"
        q_eff = gamma_kn_m3 * df_m
        d_below = dw_m - df_m
        gamma_eff = gamma_sub + (d_below / b_m) * (gamma_kn_m3 - gamma_sub)
    else:
        gwt_case = "CASE_3_DEEP_NO_EFFECT"
        q_eff = gamma_kn_m3 * df_m
        gamma_eff = gamma_kn_m3

    def _calc_qu(ng_val: float, g_eff: float, dc_val: float) -> float:
        return c_kpa * nc * sc * dc_val + q_eff * nq * sq * dq + 0.5 * g_eff * b_m * ng_val * sg * dg

    qu = _calc_qu(ng_vesic, gamma_eff, dc)
    q_all_gross = qu / fs
    q_all_net = (qu - q_eff) / fs

    traps = {
        "ignored_gwt_submergence_trap": _calc_qu(ng_vesic, gamma_kn_m3, dc),
        "used_gamma_sat_below_gwt_trap": _calc_qu(ng_vesic, gamma_sat_kn_m3, dc),
        "meyerhof_ngamma_substituted_trap": _calc_qu(ng_meyerhof, gamma_eff, dc),
        "ec7_ngamma_substituted_trap": _calc_qu(ng_ec7, gamma_eff, dc),
        "simplified_dc_trap": _calc_qu(ng_vesic, gamma_eff, dc_simplified),
    }

    status = "PASS"
    detected_trap: Optional[str] = None
    if reported_qu_kpa is not None:
        if abs(reported_qu_kpa - qu) / qu > rel_tol:
            status = "FAIL"
            best_trap = min(traps.items(), key=lambda kv: abs(reported_qu_kpa - kv[1]) / kv[1])
            if abs(reported_qu_kpa - best_trap[1]) / best_trap[1] <= 0.015:
                detected_trap = best_trap[0]

    return {
        "status": status,
        "gwt_case": gwt_case,
        "q_eff_kpa": round(q_eff, 4),
        "gamma_eff_kn_m3": round(gamma_eff, 4),
        "nq": round(nq, 4),
        "nc": round(nc, 4),
        "ngamma_vesic": round(ng_vesic, 4),
        "qu_kpa": round(qu, 4),
        "q_all_gross_kpa": round(q_all_gross, 4),
        "q_all_net_kpa": round(q_all_net, 4),
        "trap_values_kpa": {k: round(v, 4) for k, v in traps.items()},
        "detected_trap": detected_trap,
    }


# ---------------------------------------------------------------------------
# 2. Terzaghi 1D Consolidation Settlement (NC / OC Case A / OC Case B) Guard
# ---------------------------------------------------------------------------

def terzaghi_1d_consolidation_guard(
    h_m: float,
    e0: float,
    cc: float,
    cr: float,
    sigma0_kpa: float,
    sigma_p_kpa: float,
    delta_sigma_kpa: float,
    cv_m2_s: Optional[float] = None,
    double_drainage: bool = True,
    tv_target: float = 0.848,
    reported_sc_mm: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify 1D consolidation settlement across NC / OC Case A / OC Case B regimes."""
    if min(h_m, e0, cc, cr, sigma0_kpa, sigma_p_kpa) <= 0.0 or delta_sigma_kpa <= 0.0:
        raise ValueError("All layer, index, and stress inputs must be positive.")

    sigma_f = sigma0_kpa + delta_sigma_kpa
    ocr = sigma_p_kpa / sigma0_kpa

    if ocr <= 1.0 + 1e-9:
        regime = "NC_CLAY"
        de_total = cc * math.log10(sigma_f / sigma0_kpa)
    elif sigma_f <= sigma_p_kpa + 1e-9:
        regime = "OC_CASE_A_BELOW_YIELD"
        de_total = cr * math.log10(sigma_f / sigma0_kpa)
    else:
        regime = "OC_CASE_B_CROSSES_YIELD"
        de_total = cr * math.log10(sigma_p_kpa / sigma0_kpa) + cc * math.log10(sigma_f / sigma_p_kpa)

    sc_m = (h_m / (1.0 + e0)) * de_total
    sc_mm = sc_m * 1000.0

    traps = {
        "cc_over_entire_range_trap": (h_m / (1.0 + e0)) * cc * math.log10(sigma_f / sigma0_kpa) * 1000.0,
        "cr_over_entire_range_trap": (h_m / (1.0 + e0)) * cr * math.log10(sigma_f / sigma0_kpa) * 1000.0,
        "e0_instead_of_1_plus_e0_trap": (h_m / e0) * de_total * 1000.0,
        "natural_log_instead_of_log10_trap": sc_mm * math.log(10.0),
    }

    t_years: Optional[float] = None
    if cv_m2_s is not None and cv_m2_s > 0.0:
        hdr = (h_m / 2.0) if double_drainage else h_m
        t_sec = tv_target * (hdr ** 2) / cv_m2_s
        t_years = round(t_sec / (365.25 * 86400.0), 4)

    status = "PASS"
    detected_trap: Optional[str] = None
    if reported_sc_mm is not None:
        if abs(reported_sc_mm - sc_mm) / sc_mm > rel_tol:
            status = "FAIL"
            best_trap = min(traps.items(), key=lambda kv: abs(reported_sc_mm - kv[1]) / kv[1])
            if abs(reported_sc_mm - best_trap[1]) / best_trap[1] <= 0.02:
                detected_trap = best_trap[0]

    return {
        "status": status,
        "regime": regime,
        "ocr": round(ocr, 4),
        "sigma_f_kpa": round(sigma_f, 4),
        "delta_e": round(de_total, 6),
        "sc_mm": round(sc_mm, 4),
        "t_target_years": t_years,
        "trap_values_mm": {k: round(v, 4) for k, v in traps.items()},
        "detected_trap": detected_trap,
    }


# ---------------------------------------------------------------------------
# 3. IEC 60909 / IEEE 3002.3 — Transformer Bolted Fault & Asymmetrical Peak
# ---------------------------------------------------------------------------

def iec60909_transformer_fault_guard(
    s_kva: float,
    v_ll_kv: float,
    z_xfmr_pct: float,
    xr_xfmr: float,
    s_sc_source_mva: Optional[float] = None,
    xr_source: float = 10.0,
    c_voltage_factor: float = 1.0,
    reported_ibf_ka: Optional[float] = None,
    reported_ip_ka: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify 3-phase transformer bolted fault current I_bf and IEC 60909 peak current I_p."""
    if min(s_kva, v_ll_kv, z_xfmr_pct, xr_xfmr, c_voltage_factor) <= 0.0:
        raise ValueError("Transformer rating, voltage, impedance, and X/R must be positive.")

    i_base_a = s_kva / (math.sqrt(3.0) * v_ll_kv)
    z_xfmr_pu = z_xfmr_pct / 100.0
    r_xfmr = z_xfmr_pu / math.sqrt(1.0 + xr_xfmr * xr_xfmr)
    x_xfmr = r_xfmr * xr_xfmr

    if s_sc_source_mva is not None and s_sc_source_mva > 0.0:
        z_src_pu = (s_kva / 1000.0) / s_sc_source_mva
        r_src = z_src_pu / math.sqrt(1.0 + xr_source * xr_source)
        x_src = r_src * xr_source
    else:
        z_src_pu = 0.0
        r_src = 0.0
        x_src = 0.0

    r_tot = r_src + r_xfmr
    x_tot = x_src + x_xfmr
    z_tot_pu = math.hypot(r_tot, x_tot)
    xr_tot = x_tot / r_tot

    ibf_ka = (c_voltage_factor * i_base_a / z_tot_pu) / 1000.0
    kappa = 1.02 + 0.98 * math.exp(-3.0 / xr_tot)
    ip_ka = kappa * math.sqrt(2.0) * ibf_ka

    ibf_traps = {
        "omitted_sqrt3_trap": ibf_ka * math.sqrt(3.0),
        "ignored_source_impedance_trap": (c_voltage_factor * i_base_a / z_xfmr_pu) / 1000.0,
        "z_percent_as_pu_100x_trap": ibf_ka / 100.0,
    }
    ip_traps = {
        "omitted_kappa_trap": math.sqrt(2.0) * ibf_ka,
        "rms_reported_as_peak_trap": ibf_ka,
    }

    status = "PASS"
    detected_traps: List[str] = []
    if reported_ibf_ka is not None and abs(reported_ibf_ka - ibf_ka) / ibf_ka > rel_tol:
        status = "FAIL"
        best = min(ibf_traps.items(), key=lambda kv: abs(reported_ibf_ka - kv[1]) / kv[1])
        if abs(reported_ibf_ka - best[1]) / best[1] <= 0.02:
            detected_traps.append(best[0])

    if reported_ip_ka is not None and abs(reported_ip_ka - ip_ka) / ip_ka > rel_tol:
        status = "FAIL"
        best = min(ip_traps.items(), key=lambda kv: abs(reported_ip_ka - kv[1]) / kv[1])
        if abs(reported_ip_ka - best[1]) / best[1] <= 0.02:
            detected_traps.append(best[0])

    return {
        "status": status,
        "i_base_a": round(i_base_a, 4),
        "z_source_pu": round(z_src_pu, 6),
        "z_total_pu": round(z_tot_pu, 6),
        "xr_total": round(xr_tot, 4),
        "ibf_ka": round(ibf_ka, 4),
        "kappa": round(kappa, 4),
        "ip_ka": round(ip_ka, 4),
        "detected_traps": detected_traps,
    }


# ---------------------------------------------------------------------------
# 4. IEEE 1584-2002 & Ralph Lee (NFPA 70E Annex D) — Arc-Flash Guard
# ---------------------------------------------------------------------------

def ieee1584_arc_flash_guard(
    v_kv: float,
    ibf_ka: float,
    gap_mm: float,
    t_sec: float,
    d_mm: float,
    x_dist_exp: float,
    enclosure: str = "box",
    grounded: bool = True,
    eb_j_cm2: float = 5.0,
    reported_e_cal_cm2: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify IEEE 1584-2002 empirical arc-flash incident energy & boundary + Ralph Lee cross-check."""
    if min(v_kv, ibf_ka, gap_mm, t_sec, d_mm, x_dist_exp, eb_j_cm2) <= 0.0:
        raise ValueError("All arc-flash parameters must be positive.")
    enc_key = enclosure.lower()
    if enc_key not in ("box", "open"):
        raise ValueError("enclosure must be 'box' or 'open'.")

    k_arc = -0.097 if enc_key == "box" else -0.153
    k1 = -0.555 if enc_key == "box" else -0.792
    k2 = -0.113 if grounded else 0.0
    cf = 1.5 if v_kv <= 1.0 else 1.0

    log_ibf = math.log10(ibf_ka)
    if v_kv <= 1.0:
        log_ia = (
            k_arc
            + 0.662 * log_ibf
            + 0.0966 * v_kv
            + 0.000526 * gap_mm
            + 0.5588 * v_kv * log_ibf
            - 0.00304 * gap_mm * log_ibf
        )
    else:
        log_ia = 0.00402 + 0.983 * log_ibf
    ia_ka = 10.0 ** log_ia

    def _en_from_i(curr_ka: float, k1_val: float) -> float:
        return 10.0 ** (k1_val + k2 + 1.081 * math.log10(curr_ka) + 0.0011 * gap_mm)

    en = _en_from_i(ia_ka, k1)
    e_j_cm2 = 4.184 * cf * en * (t_sec / 0.2) * ((610.0 / d_mm) ** x_dist_exp)
    e_cal_cm2 = e_j_cm2 / 4.184
    db_mm = (4.184 * cf * en * (t_sec / 0.2) * (610.0 ** x_dist_exp) / eb_j_cm2) ** (1.0 / x_dist_exp)

    # Ralph Lee open-air cross-check (NFPA 70E Annex D)
    e_lee_cal_cm2 = 5.12e5 * v_kv * ibf_ka * (t_sec / (d_mm ** 2))
    db_lee_mm = math.sqrt((5.12e5 * v_kv * ibf_ka * t_sec) / 1.2)

    traps = {
        "linear_distance_exponent_trap": cf * en * (t_sec / 0.2) * (610.0 / d_mm),
        "joules_reported_as_cal_trap": e_j_cm2,
        "bolted_ibf_used_instead_of_ia_trap": cf * _en_from_i(ibf_ka, k1) * (t_sec / 0.2) * ((610.0 / d_mm) ** x_dist_exp),
        "cf_1_instead_of_1_5_lv_trap": 1.0 * en * (t_sec / 0.2) * ((610.0 / d_mm) ** x_dist_exp),
        "open_air_k1_in_box_trap": cf * _en_from_i(ia_ka, -0.792) * (t_sec / 0.2) * ((610.0 / d_mm) ** x_dist_exp),
    }

    status = "PASS"
    detected_trap: Optional[str] = None
    if reported_e_cal_cm2 is not None and abs(reported_e_cal_cm2 - e_cal_cm2) / e_cal_cm2 > rel_tol:
        status = "FAIL"
        best = min(traps.items(), key=lambda kv: abs(reported_e_cal_cm2 - kv[1]) / kv[1])
        if abs(reported_e_cal_cm2 - best[1]) / best[1] <= 0.02:
            detected_trap = best[0]

    return {
        "status": status,
        "ia_ka": round(ia_ka, 4),
        "en_normalized": round(en, 4),
        "e_j_cm2": round(e_j_cm2, 4),
        "e_cal_cm2": round(e_cal_cm2, 4),
        "db_mm": round(db_mm, 2),
        "lee_e_cal_cm2": round(e_lee_cal_cm2, 4),
        "lee_db_mm": round(db_lee_mm, 2),
        "detected_trap": detected_trap,
    }


# ---------------------------------------------------------------------------
# 5. Tail-CRC (arXiv:2611.31065) — Single-Rollout Conformal Abstention Guard
# ---------------------------------------------------------------------------

def tail_crc_abstention_guard(
    token_nlls: Sequence[float],
    tau: float,
    valid_eos_boxed: bool = True,
    tail_frac: float = 0.10,
) -> Dict[str, Any]:
    """Verify Tail-CRC (arXiv:2611.31065) Eq. 1, Eq. 4 (Tail NLL), and Prop. 3 (CVaR dual)."""
    if tau <= 0.0 or not (0.0 < tail_frac <= 1.0):
        raise ValueError("Require tau > 0 and tail_frac in (0, 1].")

    if not valid_eos_boxed or not token_nlls:
        return {
            "status": "ABSTAIN_INVALID_FORMAT",
            "submit": False,
            "v_valid": 0,
            "tail_nll": math.inf,
            "cvar_dual": math.inf,
            "mean_nll": None if not token_nlls else round(sum(token_nlls) / len(token_nlls), 6),
            "max_nll": None if not token_nlls else round(max(token_nlls), 6),
            "k_tail": 0,
            "traps_flagged": ["invalid_or_truncated_span_override"],
        }

    if any(x < 0.0 for x in token_nlls):
        raise ValueError("Token NLLs must be non-negative.")

    length = len(token_nlls)
    k = max(1, math.ceil(tail_frac * length))
    desc = sorted(token_nlls, reverse=True)
    tail_nll = sum(desc[:k]) / k

    # CVaR dual identity check: min_eta (eta + (1/k)*sum((z_t - eta)_+)) attained at eta = z_(k)
    eta_star = desc[k - 1]
    cvar_dual = eta_star + sum(max(0.0, z - eta_star) for z in desc) / k
    mean_nll = sum(desc) / length
    max_nll = desc[0]

    submit = tail_nll < tau
    traps_flagged: List[str] = []
    if not submit and mean_nll < tau:
        traps_flagged.append("mean_nll_false_accept_trap")
    if submit and max_nll >= tau:
        traps_flagged.append("max_nll_false_reject_trap")

    return {
        "status": "SUBMIT" if submit else "ABSTAIN_HIGH_TAIL_RISK",
        "submit": submit,
        "v_valid": 1,
        "k_tail": k,
        "tail_nll": round(tail_nll, 6),
        "cvar_dual": round(cvar_dual, 6),
        "cvar_dual_gap": round(abs(tail_nll - cvar_dual), 12),
        "mean_nll": round(mean_nll, 6),
        "max_nll": round(max_nll, 6),
        "traps_flagged": traps_flagged,
    }


# ---------------------------------------------------------------------------
# 6. Tail-CRC (arXiv:2611.31065) — Theorem 1 Penalty-RL Starvation Guard
# ---------------------------------------------------------------------------

def tail_crc_penalty_rl_starvation_guard(
    lam: float,
    kappa: float,
    q0: float,
    a0: float,
) -> Dict[str, Any]:
    """Verify Tail-CRC Theorem 1 (Eqs. 8-9): Penalty-RL starvation vs recovery boundary."""
    if lam < 0.0 or kappa <= 0.0 or not (0.0 < q0 < 1.0) or not (0.0 < a0 < 1.0):
        raise ValueError("Require lam >= 0, kappa > 0, and q0, a0 in (0, 1).")

    qc = lam / (1.0 + lam)
    if qc == 0.0:
        return {
            "status": "RECOVER",
            "starves": False,
            "q_c": 0.0,
            "d_ber": 0.0,
            "rhs_threshold": round(-kappa * math.log(1.0 - a0), 6),
            "a0_crit": 0.0,
        }

    d_ber = qc * math.log(qc / q0) + (1.0 - qc) * math.log((1.0 - qc) / (1.0 - q0))
    rhs = -kappa * math.log(1.0 - a0)
    a0_crit = 1.0 - math.exp(-d_ber / kappa)
    starves = (q0 < qc) and (d_ber >= rhs)

    return {
        "status": "STARVATION_COLLAPSE" if starves else "RECOVER",
        "starves": starves,
        "q_c": round(qc, 6),
        "d_ber": round(d_ber, 6),
        "rhs_threshold": round(rhs, 6),
        "a0_crit": round(a0_crit, 6),
    }


def run_wave151_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified dispatcher for Wave 151 (v10.138) deterministic guards."""
    results: Dict[str, Any] = {}
    if "vesic_bearing" in payload:
        results["vesic_bearing"] = vesic_bearing_capacity_gwt_guard(**payload["vesic_bearing"])
    if "consolidation_1d" in payload:
        results["consolidation_1d"] = terzaghi_1d_consolidation_guard(**payload["consolidation_1d"])
    if "iec60909_fault" in payload:
        results["iec60909_fault"] = iec60909_transformer_fault_guard(**payload["iec60909_fault"])
    if "ieee1584_arc" in payload:
        results["ieee1584_arc"] = ieee1584_arc_flash_guard(**payload["ieee1584_arc"])
    if "tail_crc" in payload:
        results["tail_crc"] = tail_crc_abstention_guard(**payload["tail_crc"])
    if "tail_crc_starvation" in payload:
        results["tail_crc_starvation"] = tail_crc_penalty_rl_starvation_guard(**payload["tail_crc_starvation"])
    return results


# ---------------------------------------------------------------------------
# 12 Deterministic Unit Selftests
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    # T1: Vesic Bearing Capacity Case 2 GWT PASS (qu = 1668.3209 kPa)
    r1 = vesic_bearing_capacity_gwt_guard(2.0, 3.0, 1.5, 2.1, 12.0, 30.0, 18.0, 20.0, reported_qu_kpa=1668.32)
    assert r1["status"] == "PASS"
    assert r1["gwt_case"] == "CASE_2_WITHIN_B_BELOW_BASE"
    assert abs(r1["qu_kpa"] - 1668.3209) < 0.05

    # T2: Vesic Bearing Capacity TRAP (ignored GWT submergence -> 1758.1355 kPa, +5.38%)
    r2 = vesic_bearing_capacity_gwt_guard(2.0, 3.0, 1.5, 2.1, 12.0, 30.0, 18.0, 20.0, reported_qu_kpa=1758.14)
    assert r2["status"] == "FAIL"
    assert r2["detected_trap"] == "ignored_gwt_submergence_trap"

    # T3: Terzaghi 1D Consolidation OC Case B PASS (Sc = 73.5522 mm, t90 = 4.2994 yr)
    r3 = terzaghi_1d_consolidation_guard(4.0, 0.95, 0.32, 0.05, 80.0, 100.0, 45.0, cv_m2_s=2.5e-8, reported_sc_mm=73.55)
    assert r3["status"] == "PASS"
    assert r3["regime"] == "OC_CASE_B_CROSSES_YIELD"
    assert abs(r3["sc_mm"] - 73.5522) < 0.02
    assert abs(r3["t_target_years"] - 4.2994) < 0.01

    # T4: Terzaghi 1D Consolidation TRAP (e0 instead of 1+e0 -> 150.9756 mm, +105.26%)
    r4 = terzaghi_1d_consolidation_guard(4.0, 0.95, 0.32, 0.05, 80.0, 100.0, 45.0, reported_sc_mm=150.98)
    assert r4["status"] == "FAIL"
    assert r4["detected_trap"] == "e0_instead_of_1_plus_e0_trap"

    # T5: IEC 60909 Transformer Fault PASS (I_bf = 29.8248 kA, kappa = 1.6204, I_p = 68.3452 kA)
    r5 = iec60909_transformer_fault_guard(1500.0, 0.480, 5.75, 6.0, 500.0, 10.0, reported_ibf_ka=29.82, reported_ip_ka=68.35)
    assert r5["status"] == "PASS"
    assert abs(r5["ibf_ka"] - 29.8248) < 0.01
    assert abs(r5["ip_ka"] - 68.3452) < 0.02

    # T6: IEC 60909 Transformer Fault TRAP (omitted sqrt(3) & omitted kappa)
    r6 = iec60909_transformer_fault_guard(1500.0, 0.480, 5.75, 6.0, 500.0, 10.0, reported_ibf_ka=51.66, reported_ip_ka=42.18)
    assert r6["status"] == "FAIL"
    assert "omitted_sqrt3_trap" in r6["detected_traps"]
    assert "omitted_kappa_trap" in r6["detected_traps"]

    # T7: IEEE 1584-2002 Arc-Flash PASS (Ia=16.6778 kA, E=11.5402 cal/cm2, DB=1820.75 mm)
    r7 = ieee1584_arc_flash_guard(0.480, 29.8248, 25.0, 0.20, 457.2, 1.641, "box", True, reported_e_cal_cm2=11.54)
    assert r7["status"] == "PASS"
    assert abs(r7["e_cal_cm2"] - 11.5402) < 0.02
    assert abs(r7["db_mm"] - 1820.75) < 1.0

    # T8: IEEE 1584-2002 Arc-Flash TRAP (linear distance exponent -> 9.5928 cal/cm2, -16.87%)
    r8 = ieee1584_arc_flash_guard(0.480, 29.8248, 25.0, 0.20, 457.2, 1.641, "box", True, reported_e_cal_cm2=9.59)
    assert r8["status"] == "FAIL"
    assert r8["detected_trap"] == "linear_distance_exponent_trap"

    # T9: Tail-CRC PASS (T_k = 0.400 < 0.45 -> SUBMIT; CVaR dual exact; max NLL would false-reject)
    r9 = tail_crc_abstention_guard([0.05] * 18 + [0.22, 0.58], tau=0.45, valid_eos_boxed=True)
    assert r9["submit"] is True
    assert abs(r9["tail_nll"] - 0.400) < 1e-6
    assert r9["cvar_dual_gap"] < 1e-9
    assert "max_nll_false_reject_trap" in r9["traps_flagged"]

    # T10: Tail-CRC TRAP A (Mean NLL = 0.123 < 0.45, but Tail NLL = 1.050 >= 0.45 -> ABSTAIN)
    r10 = tail_crc_abstention_guard([0.02] * 18 + [0.95, 1.15], tau=0.45, valid_eos_boxed=True)
    assert r10["submit"] is False
    assert abs(r10["tail_nll"] - 1.050) < 1e-6
    assert "mean_nll_false_accept_trap" in r10["traps_flagged"]

    # T11: Tail-CRC TRAP B (Low NLL = 0.01 but invalid/truncated format -> S = +inf -> ABSTAIN)
    r11 = tail_crc_abstention_guard([0.01] * 20, tau=0.45, valid_eos_boxed=False)
    assert r11["submit"] is False
    assert math.isinf(r11["tail_nll"])

    # T12: Tail-CRC Theorem 1 Starvation boundary + unified dispatcher (a0_crit = 0.36 exact)
    r12 = run_wave151_guards({
        "tail_crc_starvation": {"lam": 1.0, "kappa": 0.5, "q0": 0.2, "a0": 0.25},
    })
    assert r12["tail_crc_starvation"]["starves"] is True
    assert abs(r12["tail_crc_starvation"]["a0_crit"] - 0.36) < 1e-6
    r12_rec = tail_crc_penalty_rl_starvation_guard(1.0, 0.5, 0.2, 0.50)
    assert r12_rec["starves"] is False

    print("WAVE 151 (v10.138) SELFTESTS: 12/12 PASS")


if __name__ == "__main__":
    _run_selftests()
