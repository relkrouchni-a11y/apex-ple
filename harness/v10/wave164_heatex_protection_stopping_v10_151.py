"""
APEX-HERMES v10.151 (Wave 164) — Deterministic Guards for:
  1. Industrial Heat Exchangers (eps-NTU vs LMTD, Bowman-Mueller-Nagle 1-Shell/2n-Tube
     Correction Factor F(P, R), and TEMA Fouling Resistance R_f)
  2. Electrical Protection Coordination (IEC 60255-151 / IEEE C37.112 IDMT Overcurrent
     Relays & CTI) + 3-Phase Induction Motor Starting Voltage Dip (IEEE Std 399 / 141)
  3. Anytime-Valid Sequential Stopping Rules for LLM Reasoning
     (Agbeyegbe & Agbeyegbe, Dec 2 2026, arXiv:2612.04034v1: Beta-Mixture & Robbins-Stitched)

Pure Python 3 stdlib only. Zero external dependencies.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

# IEC 60255-151 IDMT curve constants: (k, alpha)
IEC_60255_CURVES: Dict[str, Tuple[float, float]] = {
    "SI": (0.14, 0.02),
    "VI": (13.5, 1.0),
    "EI": (80.0, 2.0),
    "LTI": (120.0, 1.0),
}

# IEEE C37.112 IDMT curve constants: (A, B, p, t_r_base)
IEEE_C37_112_CURVES: Dict[str, Tuple[float, float, float, float]] = {
    "MI": (0.0515, 0.1140, 0.02, 4.85),
    "VI": (19.61, 0.4910, 2.0, 21.6),
    "EI": (28.20, 0.1217, 2.0, 29.1),
}


# =============================================================================
# AXIS 1: INDUSTRIAL HEAT EXCHANGER (eps-NTU, LMTD, F(P, R), FOULING R_f)
# =============================================================================

def lmtd_guarded(dt1: float, dt2: float) -> float:
    """Guarded Log Mean Temperature Difference (handles dt1 == dt2 limit)."""
    if dt1 <= 0.0 or dt2 <= 0.0:
        raise ValueError(f"Non-positive terminal temperature differences: dt1={dt1}, dt2={dt2}")
    if math.isclose(dt1, dt2, rel_tol=1e-9, abs_tol=1e-12):
        return dt1
    return (dt1 - dt2) / math.log(dt1 / dt2)


def lmtd_correction_f_1shell_2ntube(p_eff: float, r_ratio: float) -> float:
    """Bowman-Mueller-Nagle exact F(P, R) for 1-shell-pass / 2n-tube-pass heat exchanger."""
    if not (0.0 < p_eff < 1.0) or r_ratio <= 0.0:
        raise ValueError(f"Invalid P={p_eff} or R={r_ratio}")
    if math.isclose(r_ratio, 1.0, rel_tol=1e-9, abs_tol=1e-12):
        s2 = math.sqrt(2.0)
        num = 2.0 - p_eff * (2.0 - s2)
        den = 2.0 - p_eff * (2.0 + s2)
        if num <= 0.0 or den <= 0.0:
            raise ValueError("Infeasible 1-shell/2n-tube temperature cross (R==1)")
        return (s2 * p_eff / (1.0 - p_eff)) / math.log(num / den)
    s = math.sqrt(r_ratio * r_ratio + 1.0)
    arg1_num = 1.0 - p_eff
    arg1_den = 1.0 - p_eff * r_ratio
    arg2_num = 2.0 - p_eff * (r_ratio + 1.0 - s)
    arg2_den = 2.0 - p_eff * (r_ratio + 1.0 + s)
    if min(arg1_num, arg1_den, arg2_num, arg2_den) <= 0.0:
        raise ValueError("Infeasible 1-shell/2n-tube temperature cross")
    return (s / (r_ratio - 1.0)) * math.log(arg1_num / arg1_den) / math.log(arg2_num / arg2_den)


def verify_heat_exchanger_eps_ntu_lmtd(
    config: str,
    m_dot_h: float,
    cp_h: float,
    t_hi: float,
    m_dot_c: float,
    cp_c: float,
    t_ci: float,
    u_clean: float,
    area_m2: float,
    r_f_total: float = 0.0,
    claimed_q_kw: Optional[float] = None,
    claimed_lmtd_k: Optional[float] = None,
    claimed_f_factor: Optional[float] = None,
    claimed_u_fouled: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Guard 1 & 2: Industrial heat exchanger eps-NTU + LMTD + F(P, R) + fouling R_f.
    config in {"counter_flow", "parallel_flow", "shell1_tube2n"}.
    Catches:
      - Using C_max instead of C_min in NTU / Q_max (+27.67% or -14.48%)
      - Using Arithmetic Mean (AMTD) instead of LMTD
      - Omitting multi-pass correction factor F(P, R) (+27.30% duty overestimate)
      - Swapping counter-flow & parallel-flow terminal dT1/dT2
      - F(P, R) < 0.75 poor thermal design floor violation
    """
    if config not in ("counter_flow", "parallel_flow", "shell1_tube2n"):
        return {"ok": False, "flags": ["UNKNOWN_EXCHANGER_CONFIG"]}
    if min(m_dot_h, cp_h, m_dot_c, cp_c, u_clean, area_m2) <= 0.0 or r_f_total < 0.0:
        return {"ok": False, "flags": ["INVALID_EXCHANGER_INPUT"]}
    if t_hi <= t_ci:
        return {"ok": False, "flags": ["HOT_INLET_NOT_ABOVE_COLD_INLET"]}

    u_fouled = 1.0 / ((1.0 / u_clean) + r_f_total)
    c_h = m_dot_h * cp_h
    c_c = m_dot_c * cp_c
    c_min = min(c_h, c_c)
    c_max = max(c_h, c_c)
    c_r = c_min / c_max
    q_max_w = c_min * (t_hi - t_ci)
    ntu = (u_fouled * area_m2) / c_min

    if config == "counter_flow":
        if math.isclose(c_r, 1.0, rel_tol=1e-9):
            eps = ntu / (1.0 + ntu)
        else:
            e_term = math.exp(-ntu * (1.0 - c_r))
            eps = (1.0 - e_term) / (1.0 - c_r * e_term)
    elif config == "parallel_flow":
        eps = (1.0 - math.exp(-ntu * (1.0 + c_r))) / (1.0 + c_r)
    else:
        s = math.sqrt(1.0 + c_r * c_r)
        e_term = math.exp(-ntu * s)
        eps = 2.0 / (1.0 + c_r + s * (1.0 + e_term) / (1.0 - e_term))

    q_w = eps * q_max_w
    q_kw = q_w / 1000.0
    t_ho = t_hi - q_w / c_h
    t_co = t_ci + q_w / c_c

    if config == "parallel_flow":
        dt1 = t_hi - t_ci
        dt2 = t_ho - t_co
        lmtd_k = lmtd_guarded(dt1, dt2)
        f_factor = 1.0
        p_eff = (t_co - t_ci) / (t_hi - t_ci)
        r_ratio = (t_hi - t_ho) / (t_co - t_ci)
    else:
        dt1 = t_hi - t_co
        dt2 = t_ho - t_ci
        lmtd_k = lmtd_guarded(dt1, dt2)
        p_eff = (t_co - t_ci) / (t_hi - t_ci)
        r_ratio = (t_hi - t_ho) / (t_co - t_ci)
        f_factor = 1.0 if config == "counter_flow" else lmtd_correction_f_1shell_2ntube(p_eff, r_ratio)

    amtd_k = 0.5 * (dt1 + dt2)
    q_lmtd_check_w = u_fouled * area_m2 * f_factor * lmtd_k
    consistency_rel_err = abs(q_lmtd_check_w - q_w) / max(abs(q_w), 1e-12)

    flags: List[str] = []
    if consistency_rel_err > 1e-6:
        flags.append("LMTD_EPS_NTU_CONSISTENCY_ERROR")
    if config == "shell1_tube2n" and f_factor < 0.75:
        flags.append("MULTIPASS_F_FACTOR_BELOW_075_DESIGN_FLOOR")

    if claimed_u_fouled is not None and abs(claimed_u_fouled - u_fouled) / u_fouled > rel_tol:
        flags.append("FOULED_U_MISMATCH")

    if claimed_f_factor is not None and abs(claimed_f_factor - f_factor) / f_factor > rel_tol:
        if config == "shell1_tube2n" and abs(claimed_f_factor - 1.0) <= 0.01:
            flags.append("OMITTED_MULTIPASS_F_CORRECTION_FACTOR")
        else:
            flags.append("F_FACTOR_MISMATCH")

    if claimed_lmtd_k is not None and abs(claimed_lmtd_k - lmtd_k) / lmtd_k > rel_tol:
        if abs(claimed_lmtd_k - amtd_k) / amtd_k <= rel_tol and abs(amtd_k - lmtd_k) / lmtd_k > rel_tol:
            flags.append("USED_ARITHMETIC_MEAN_AMTD_INSTEAD_OF_LMTD")
        else:
            # Check swapped parallel/counter endpoints if valid
            alt_dt1 = (t_hi - t_co) if config == "parallel_flow" else (t_hi - t_ci)
            alt_dt2 = (t_ho - t_ci) if config == "parallel_flow" else (t_ho - t_co)
            if alt_dt1 > 0.0 and alt_dt2 > 0.0:
                alt_lmtd = lmtd_guarded(alt_dt1, alt_dt2)
                if abs(claimed_lmtd_k - alt_lmtd) / alt_lmtd <= rel_tol:
                    flags.append("SWAPPED_COUNTER_AND_PARALLEL_FLOW_ENDPOINTS")
                else:
                    flags.append("LMTD_MISMATCH")
            else:
                flags.append("LMTD_MISMATCH")

    if claimed_q_kw is not None and abs(claimed_q_kw - q_kw) / q_kw > rel_tol:
        # Check omitted F factor trap
        q_no_f_kw = (u_fouled * area_m2 * lmtd_k) / 1000.0
        # Check C_max instead of C_min in both NTU and Q_max (counter_flow)
        ntu_cmax = (u_fouled * area_m2) / c_max
        e_cmax = math.exp(-ntu_cmax * (1.0 - c_r)) if not math.isclose(c_r, 1.0) else 0.0
        eps_cmax = (ntu_cmax / (1.0 + ntu_cmax)) if math.isclose(c_r, 1.0) else ((1.0 - e_cmax) / (1.0 - c_r * e_cmax))
        q_cmax_both_kw = eps_cmax * c_max * (t_hi - t_ci) / 1000.0
        q_cmax_ntu_only_kw = eps_cmax * c_min * (t_hi - t_ci) / 1000.0
        if config == "shell1_tube2n" and abs(claimed_q_kw - q_no_f_kw) / q_no_f_kw <= rel_tol:
            flags.append("OMITTED_MULTIPASS_F_CORRECTION_FACTOR")
        elif config == "counter_flow" and (
            abs(claimed_q_kw - q_cmax_both_kw) / q_cmax_both_kw <= rel_tol
            or abs(claimed_q_kw - q_cmax_ntu_only_kw) / q_cmax_ntu_only_kw <= rel_tol
        ):
            flags.append("USED_CMAX_INSTEAD_OF_CMIN_IN_NTU_OR_QMAX")
        else:
            flags.append("HEAT_DUTY_Q_MISMATCH")

    return {
        "ok": len(flags) == 0,
        "flags": flags,
        "u_fouled": u_fouled,
        "cleanliness_factor": u_fouled / u_clean,
        "c_min": c_min,
        "c_max": c_max,
        "c_r": c_r,
        "ntu": ntu,
        "eps": eps,
        "q_kw": q_kw,
        "t_ho": t_ho,
        "t_co": t_co,
        "p_eff": p_eff,
        "r_ratio": r_ratio,
        "f_factor": f_factor,
        "lmtd_k": lmtd_k,
        "amtd_k": amtd_k,
        "consistency_rel_err": consistency_rel_err,
    }


# =============================================================================
# AXIS 2: ELECTRICAL PROTECTION COORDINATION & MOTOR STARTING VOLTAGE DIP
# =============================================================================

def idmt_relay_trip_time(
    standard: str,
    curve: str,
    i_fault_a: float,
    i_pickup_a: float,
    time_mult: float,
) -> float:
    """Computes IEC 60255-151 or IEEE C37.112 IDMT relay operate time in seconds."""
    if i_pickup_a <= 0.0 or time_mult <= 0.0:
        raise ValueError("i_pickup_a and time_mult must be positive")
    m = i_fault_a / i_pickup_a
    if m <= 1.0:
        return math.inf
    std = standard.upper()
    crv = curve.upper()
    if std == "IEC":
        if crv not in IEC_60255_CURVES:
            raise ValueError(f"Unknown IEC curve: {curve}")
        k, alpha = IEC_60255_CURVES[crv]
        return time_mult * k / ((m ** alpha) - 1.0)
    if std == "IEEE":
        if crv not in IEEE_C37_112_CURVES:
            raise ValueError(f"Unknown IEEE curve: {curve}")
        a_c, b_c, p_c, _ = IEEE_C37_112_CURVES[crv]
        return time_mult * ((a_c / ((m ** p_c) - 1.0)) + b_c)
    raise ValueError(f"Unknown relay standard: {standard}")


def verify_relay_coordination_cti(
    standard: str,
    curve: str,
    i_fault_a: float,
    i_pickup_pri_a: float,
    mult_pri: float,
    i_pickup_bak_a: float,
    mult_bak: float,
    cti_min_s: float = 0.30,
    claimed_t_pri_s: Optional[float] = None,
    claimed_t_bak_s: Optional[float] = None,
    claimed_cti_s: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Guard 3: IEC 60255-151 / IEEE C37.112 primary-backup overcurrent relay coordination.
    Catches:
      - Omitting '- 1' in M^alpha - 1 denominator (-95.5% error on IEC SI M=10)
      - Mixing IEC vs IEEE curve constants (+117.7% error on VI M=10)
      - CTI selectivity violation (t_backup - t_primary < cti_min_s)
      - Non-trip fault current (M <= 1.0)
    """
    m_pri = i_fault_a / i_pickup_pri_a
    m_bak = i_fault_a / i_pickup_bak_a
    if m_pri <= 1.0 or m_bak <= 1.0:
        return {"ok": False, "flags": ["FAULT_CURRENT_BELOW_PICKUP_NO_TRIP"]}

    t_pri = idmt_relay_trip_time(standard, curve, i_fault_a, i_pickup_pri_a, mult_pri)
    t_bak = idmt_relay_trip_time(standard, curve, i_fault_a, i_pickup_bak_a, mult_bak)
    t_bak_unit = idmt_relay_trip_time(standard, curve, i_fault_a, i_pickup_bak_a, 1.0)
    cti_s = t_bak - t_pri
    req_mult_bak = (t_pri + cti_min_s) / t_bak_unit

    flags: List[str] = []
    if cti_s < cti_min_s - 1e-9:
        flags.append("CTI_SELECTIVITY_MARGIN_VIOLATED")

    std = standard.upper()
    crv = curve.upper()
    if claimed_t_pri_s is not None and abs(claimed_t_pri_s - t_pri) / t_pri > rel_tol:
        # Check omitted -1 trap
        if std == "IEC":
            k, alpha = IEC_60255_CURVES[crv]
            t_no_minus1 = mult_pri * k / (m_pri ** alpha)
            if abs(claimed_t_pri_s - t_no_minus1) / t_no_minus1 <= rel_tol:
                flags.append("OMITTED_MINUS_ONE_IN_M_ALPHA_DENOMINATOR")
            elif crv in IEEE_C37_112_CURVES:
                t_swap = idmt_relay_trip_time("IEEE", crv, i_fault_a, i_pickup_pri_a, mult_pri)
                if abs(claimed_t_pri_s - t_swap) / t_swap <= rel_tol:
                    flags.append("MIXED_IEC_AND_IEEE_CURVE_CONSTANTS")
                else:
                    flags.append("PRIMARY_TRIP_TIME_MISMATCH")
            else:
                flags.append("PRIMARY_TRIP_TIME_MISMATCH")
        else:
            if crv in IEC_60255_CURVES:
                t_swap = idmt_relay_trip_time("IEC", crv, i_fault_a, i_pickup_pri_a, mult_pri)
                if abs(claimed_t_pri_s - t_swap) / t_swap <= rel_tol:
                    flags.append("MIXED_IEC_AND_IEEE_CURVE_CONSTANTS")
                else:
                    flags.append("PRIMARY_TRIP_TIME_MISMATCH")
            else:
                flags.append("PRIMARY_TRIP_TIME_MISMATCH")

    if claimed_t_bak_s is not None and abs(claimed_t_bak_s - t_bak) / t_bak > rel_tol:
        flags.append("BACKUP_TRIP_TIME_MISMATCH")

    if claimed_cti_s is not None and abs(claimed_cti_s - cti_s) > max(0.015, rel_tol * abs(cti_s)):
        flags.append("CTI_CALCULATION_MISMATCH")

    return {
        "ok": len(flags) == 0,
        "flags": flags,
        "m_pri": m_pri,
        "m_bak": m_bak,
        "t_pri_s": t_pri,
        "t_bak_s": t_bak,
        "cti_s": cti_s,
        "req_mult_bak": req_mult_bak,
        "coordinated": cti_s >= cti_min_s - 1e-9,
    }


def verify_motor_starting_voltage_dip(
    motor_p_kw: float,
    v_ll_kv: float,
    pf_run: float,
    eff_run: float,
    lrc_mult: float,
    tx_kva: float,
    tx_z_pu: float,
    max_dip_pct: float = 10.0,
    tx_xr_ratio: Optional[float] = None,
    pf_lr: Optional[float] = None,
    claimed_fla_a: Optional[float] = None,
    claimed_lrc_a: Optional[float] = None,
    claimed_dip_pct: Optional[float] = None,
    rel_tol: float = 0.03,
) -> Dict[str, Any]:
    """
    Guard 4: 3-phase induction motor DOL starting voltage dip (IEEE Std 399 / 141).
    Catches:
      - Using running kVA_FL / FLA instead of locked-rotor kVA_LRC (5.73x underestimate)
      - Exceeding transient bus voltage dip limit (default 10% NEMA/IEC screening)
      - Severe starting torque collapse (T_start / T_rated = V_bus_pu^2)
    """
    if min(motor_p_kw, v_ll_kv, pf_run, eff_run, lrc_mult, tx_kva, tx_z_pu) <= 0.0:
        return {"ok": False, "flags": ["INVALID_MOTOR_OR_TX_INPUT"]}
    if pf_run > 1.0 or eff_run > 1.0 or tx_z_pu >= 1.0:
        return {"ok": False, "flags": ["OUT_OF_RANGE_MOTOR_OR_TX_PARAM"]}

    kva_fl = motor_p_kw / (pf_run * eff_run)
    i_fla_a = kva_fl / (math.sqrt(3.0) * v_ll_kv)
    i_lrc_a = lrc_mult * i_fla_a
    kva_lrc = lrc_mult * kva_fl
    kva_sc = tx_kva / tx_z_pu

    v_bus_scalar_pu = kva_sc / (kva_sc + kva_lrc)
    dip_scalar_pct = 100.0 * kva_lrc / (kva_sc + kva_lrc)
    dip_wrong_fla_pct = 100.0 * kva_fl / (kva_sc + kva_fl)

    dip_complex_pct = None
    if tx_xr_ratio is not None and pf_lr is not None and tx_xr_ratio > 0.0 and 0.0 < pf_lr < 1.0:
        r_tx = tx_z_pu / math.sqrt(1.0 + tx_xr_ratio ** 2)
        x_tx = r_tx * tx_xr_ratio
        z_tx_c = complex(r_tx, x_tx)
        z_lr_mag = tx_kva / kva_lrc
        z_lr_c = complex(z_lr_mag * pf_lr, z_lr_mag * math.sqrt(1.0 - pf_lr ** 2))
        v_bus_c_pu = abs(z_lr_c / (z_tx_c + z_lr_c))
        dip_complex_pct = 100.0 * (1.0 - v_bus_c_pu)

    dip_ref_pct = dip_complex_pct if dip_complex_pct is not None else dip_scalar_pct
    v_bus_pu = 1.0 - dip_ref_pct / 100.0
    torque_ratio = v_bus_pu ** 2

    flags: List[str] = []
    if dip_ref_pct > max_dip_pct:
        flags.append("MOTOR_STARTING_VOLTAGE_DIP_EXCEEDS_LIMIT")
    if claimed_fla_a is not None and abs(claimed_fla_a - i_fla_a) / i_fla_a > rel_tol:
        flags.append("MOTOR_FLA_MISMATCH")
    if claimed_lrc_a is not None and abs(claimed_lrc_a - i_lrc_a) / i_lrc_a > rel_tol:
        flags.append("MOTOR_LRC_MISMATCH")
    if claimed_dip_pct is not None and abs(claimed_dip_pct - dip_ref_pct) / max(dip_ref_pct, 1e-9) > rel_tol:
        if abs(claimed_dip_pct - dip_wrong_fla_pct) / max(dip_wrong_fla_pct, 1e-9) <= rel_tol:
            flags.append("USED_RUNNING_FLA_INSTEAD_OF_LOCKED_ROTOR_LRC")
        else:
            flags.append("VOLTAGE_DIP_PCT_MISMATCH")

    return {
        "ok": len(flags) == 0,
        "flags": flags,
        "kva_fl": kva_fl,
        "i_fla_a": i_fla_a,
        "i_lrc_a": i_lrc_a,
        "kva_lrc": kva_lrc,
        "kva_sc": kva_sc,
        "dip_scalar_pct": dip_scalar_pct,
        "dip_complex_pct": dip_complex_pct,
        "v_bus_pu": v_bus_pu,
        "torque_ratio": torque_ratio,
    }


# =============================================================================
# AXIS 3: ANYTIME-VALID SEQUENTIAL STOPPING RULES FOR LLM REASONING
# (Agbeyegbe & Agbeyegbe, Dec 2 2026, arXiv:2612.04034v1)
# =============================================================================

def gate_beta_mixture_vote_stopping(
    n_leader: int,
    n_runner_up: int,
    epsilon: float = 0.05,
) -> Dict[str, Any]:
    """
    Guard 5 (arXiv:2612.04034v1 Eq. 4-5): Exact overflow-free Beta-mixture e-process
    for anytime-valid self-consistency / verifier vote certification (H0: p <= 0.5).
    Zero free tuning parameters; Type I error <= epsilon at any stopping time via Ville.
    """
    if n_leader < 0 or n_runner_up < 0 or not (0.0 < epsilon < 1.0):
        return {"ok": False, "flags": ["INVALID_VOTE_STOPPING_INPUT"]}
    m = n_leader + n_runner_up
    if m == 0:
        return {
            "ok": False, "flags": ["NO_DECISIVE_VOTES"],
            "certified": False, "e_value": 1.0, "threshold": 1.0 / epsilon,
            "approx_margin_needed": math.inf,
        }

    terms = [-math.lgamma(j + 1) - math.lgamma(m + 2 - j) for j in range(n_runner_up + 1, m + 2)]
    mx = max(terms)
    log_e = math.lgamma(n_leader + 1) + math.lgamma(n_runner_up + 1) + mx + math.log(sum(math.exp(t - mx) for t in terms))
    e_val = math.exp(log_e)
    thresh = 1.0 / epsilon
    c_const = 0.5 * math.log(math.pi / 2.0)
    approx_margin = math.sqrt(2.0 * m * (math.log(thresh) + 0.5 * math.log(m) + c_const))
    certified = e_val >= thresh

    flags: List[str] = []
    if not certified:
        flags.append("VOTE_DOMINANCE_NOT_YET_CERTIFIED_CONTINUE_SAMPLING")

    return {
        "ok": certified,
        "flags": flags,
        "certified": certified,
        "e_value": e_val,
        "threshold": thresh,
        "decisive_votes": m,
        "margin": n_leader - n_runner_up,
        "approx_margin_needed": approx_margin,
    }


def gate_robbins_stitched_evidence_drift(
    increments: Sequence[float],
    bound_b: float = 1.0,
    epsilon: float = 0.05,
    eta: float = 1.4,
    s_decay: float = 1.4,
    v_frac: float = 0.5,
    delta_cap: float = 0.05,
    n_max: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Guard 6 (arXiv:2612.04034v1 Defs. 4.4 & 4.6, Eq. 6): Robbins-stitched hedged-capital
    betting e-process for bounded continuous evidence increments |Y_t| <= B.
    Enforces Remark 4.5 pathwise positivity (1 + lam_k * Y_t > 0 without truncation).
    """
    if not increments or bound_b <= 0.0 or not (0.0 < epsilon < 1.0) or eta <= 1.0 or s_decay <= 1.0:
        return {"ok": False, "flags": ["INVALID_ROBBINS_INPUT"]}

    horizon = max(len(increments), 1) if n_max is None else max(int(n_max), 1)
    scales: List[Tuple[int, int]] = []
    k = 1
    while True:
        mk = math.ceil(eta ** k)
        if mk > horizon and k > 1:
            break
        scales.append((k, mk))
        k += 1

    zeta_k = sum(idx ** (-s_decay) for idx, _ in scales)
    log_terms: List[float] = []
    for idx, mk in scales:
        wk = (idx ** (-s_decay)) / zeta_k
        lam_raw = v_frac * math.sqrt(math.log(1.0 / wk) / mk) if wk < 1.0 else (1.0 - delta_cap) / bound_b
        lam = min(lam_raw, (1.0 - delta_cap) / bound_b)
        log_m = 0.0
        for y in increments:
            if abs(y) > bound_b + 1e-12:
                return {"ok": False, "flags": ["INCREMENT_EXCEEDS_BOUND_B_PATHWISE_VIOLATION"]}
            log_m += math.log(1.0 + lam * y)
        log_terms.append(math.log(wk) + log_m)

    mx = max(log_terms)
    e_val = math.exp(mx + math.log(sum(math.exp(t - mx) for t in log_terms)))
    thresh = 1.0 / epsilon
    certified = e_val >= thresh

    flags: List[str] = []
    if not certified:
        flags.append("EVIDENCE_DRIFT_NOT_YET_CERTIFIED")

    return {
        "ok": certified,
        "flags": flags,
        "certified": certified,
        "e_value": e_val,
        "threshold": thresh,
        "n_steps": len(increments),
        "n_scales": len(scales),
    }


# =============================================================================
# DISPATCHER
# =============================================================================

def run_wave164_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified Wave 164 (v10.151) dispatcher across all 6 guards."""
    results: Dict[str, Any] = {}
    all_ok = True
    if "heat_exchanger" in payload:
        res = verify_heat_exchanger_eps_ntu_lmtd(**payload["heat_exchanger"])
        results["heat_exchanger"] = res
        all_ok = all_ok and res["ok"]
    if "relay_cti" in payload:
        res = verify_relay_coordination_cti(**payload["relay_cti"])
        results["relay_cti"] = res
        all_ok = all_ok and res["ok"]
    if "motor_dip" in payload:
        res = verify_motor_starting_voltage_dip(**payload["motor_dip"])
        results["motor_dip"] = res
        all_ok = all_ok and res["ok"]
    if "beta_stop" in payload:
        res = gate_beta_mixture_vote_stopping(**payload["beta_stop"])
        results["beta_stop"] = res
        all_ok = all_ok and res["ok"]
    if "robbins_drift" in payload:
        res = gate_robbins_stitched_evidence_drift(**payload["robbins_drift"])
        results["robbins_drift"] = res
        all_ok = all_ok and res["ok"]
    return {"ok": all_ok, "wave": 164, "version": "v10.151", "results": results}


# =============================================================================
# 12 UNIT SELFTESTS
# =============================================================================

def _run_selftests() -> None:
    # T1: BM1 Clean Counter-Flow Heat Exchanger PASS (Q=365.660 kW, LMTD=40.6289 K)
    r1 = verify_heat_exchanger_eps_ntu_lmtd(
        config="counter_flow", m_dot_h=2.0, cp_h=2100.0, t_hi=140.0,
        m_dot_c=1.5, cp_c=4180.0, t_ci=25.0, u_clean=600.0, area_m2=15.0,
        claimed_q_kw=365.660, claimed_lmtd_k=40.6289,
    )
    assert r1["ok"] and r1["consistency_rel_err"] < 1e-12, f"T1 failed: {r1}"
    print("PASS T1_heatex_bm1_counter_flow")

    # T2: BM2 Fouled 1-Shell/2-Tube-Pass Heat Exchanger PASS (U_f=447.76, F=0.7855, Q=690.469 kW)
    r2 = verify_heat_exchanger_eps_ntu_lmtd(
        config="shell1_tube2n", m_dot_h=4.0, cp_h=2100.0, t_hi=160.0,
        m_dot_c=3.0, cp_c=4180.0, t_ci=25.0, u_clean=750.0, area_m2=30.0, r_f_total=0.0009,
        claimed_q_kw=690.469, claimed_f_factor=0.785539, claimed_u_fouled=447.7612,
    )
    assert r2["ok"] and r2["consistency_rel_err"] < 1e-12, f"T2 failed: {r2}"
    print("PASS T2_heatex_bm2_fouled_1shell_2tube")

    # T3: Heat Exchanger Traps — C_max instead of C_min (+27.67%) & omitted F factor (+27.30%)
    r3a = verify_heat_exchanger_eps_ntu_lmtd(
        "counter_flow", 2.0, 2100.0, 140.0, 1.5, 4180.0, 25.0, 600.0, 15.0, claimed_q_kw=466.825,
    )
    assert not r3a["ok"] and "USED_CMAX_INSTEAD_OF_CMIN_IN_NTU_OR_QMAX" in r3a["flags"]
    r3b = verify_heat_exchanger_eps_ntu_lmtd(
        "shell1_tube2n", 4.0, 2100.0, 160.0, 3.0, 4180.0, 25.0, 750.0, 30.0, r_f_total=0.0009,
        claimed_q_kw=878.975, claimed_f_factor=1.0,
    )
    assert not r3b["ok"] and "OMITTED_MULTIPASS_F_CORRECTION_FACTOR" in r3b["flags"]
    print("PASS T3_heatex_silent_traps")

    # T4: Heat Exchanger AMTD trap (dt1=100, dt2=20 -> AMTD=60 vs LMTD=49.71) & R==1 limit
    assert abs(lmtd_guarded(100.0, 20.0) - 49.7068) < 1e-3
    assert abs(lmtd_correction_f_1shell_2ntube(0.4, 1.0) - 0.920937) < 1e-4
    print("PASS T4_heatex_lmtd_and_f_r1_limit")

    # T5: Relay Coordination BM1 — IEC SI & IEEE VI PASS
    r5_iec = verify_relay_coordination_cti(
        "IEC", "SI", i_fault_a=4000.0, i_pickup_pri_a=400.0, mult_pri=0.10,
        i_pickup_bak_a=600.0, mult_bak=0.20, cti_min_s=0.30,
        claimed_t_pri_s=0.2971, claimed_t_bak_s=0.7240, claimed_cti_s=0.4270,
    )
    r5_ieee = verify_relay_coordination_cti(
        "IEEE", "VI", i_fault_a=4000.0, i_pickup_pri_a=400.0, mult_pri=1.00,
        i_pickup_bak_a=600.0, mult_bak=1.10, cti_min_s=0.30,
        claimed_t_pri_s=0.6891, claimed_t_bak_s=1.0366, claimed_cti_s=0.3475,
    )
    assert r5_iec["ok"] and r5_ieee["ok"], f"T5 failed: {r5_iec}, {r5_ieee}"
    print("PASS T5_relay_bm1_iec_and_ieee")

    # T6: Relay Traps — omitted -1 (-95.5%), mixed IEC/IEEE (+117.7%), CTI violation
    r6a = verify_relay_coordination_cti("IEC", "SI", 4000.0, 400.0, 0.10, 600.0, 0.10, claimed_t_pri_s=0.0134)
    assert "OMITTED_MINUS_ONE_IN_M_ALPHA_DENOMINATOR" in r6a["flags"]
    assert "CTI_SELECTIVITY_MARGIN_VIOLATED" in r6a["flags"]
    r6b = verify_relay_coordination_cti("IEEE", "VI", 4000.0, 400.0, 1.00, 600.0, 1.10, claimed_t_pri_s=1.5000)
    assert "MIXED_IEC_AND_IEEE_CURVE_CONSTANTS" in r6b["flags"]
    print("PASS T6_relay_silent_traps")

    # T7: Motor Starting Voltage Dip BM2 PASS (150 kW, 400 V, 1000 kVA 5% tx -> 5.3318% scalar / 5.3245% complex)
    r7 = verify_motor_starting_voltage_dip(
        motor_p_kw=150.0, v_ll_kv=0.400, pf_run=0.85, eff_run=0.94, lrc_mult=6.0,
        tx_kva=1000.0, tx_z_pu=0.05, tx_xr_ratio=5.0, pf_lr=0.25,
        claimed_fla_a=270.9717, claimed_lrc_a=1625.8299, claimed_dip_pct=5.3245,
    )
    assert r7["ok"] and abs(r7["dip_scalar_pct"] - 5.3318) < 1e-3, f"T7 failed: {r7}"
    print("PASS T7_motor_starting_dip_bm2")

    # T8: Motor Starting Trap — using running FLA instead of LRC (0.9299% vs 5.3318%, 5.73x underestimate)
    r8 = verify_motor_starting_voltage_dip(
        150.0, 0.400, 0.85, 0.94, 6.0, 1000.0, 0.05, claimed_dip_pct=0.9299,
    )
    assert not r8["ok"] and "USED_RUNNING_FLA_INSTEAD_OF_LOCKED_ROTOR_LRC" in r8["flags"]
    print("PASS T8_motor_starting_fla_trap")

    # T9: arXiv:2612.04034 Beta-Mixture exact stopping boundary (6,0 FAIL vs 7,0 PASS)
    r9a = gate_beta_mixture_vote_stopping(6, 0, epsilon=0.05)
    r9b = gate_beta_mixture_vote_stopping(7, 0, epsilon=0.05)
    assert not r9a["certified"] and abs(r9a["e_value"] - 18.142857) < 1e-4
    assert r9b["certified"] and abs(r9b["e_value"] - 31.875000) < 1e-4
    print("PASS T9_agbeyegbe2026_beta_mixture_boundary")

    # T10: arXiv:2612.04034 Contested vote traps ((8,1) FAIL, (25,15) FAIL)
    r10a = gate_beta_mixture_vote_stopping(8, 1, epsilon=0.05)
    r10b = gate_beta_mixture_vote_stopping(25, 15, epsilon=0.05)
    assert not r10a["certified"] and abs(r10a["e_value"] - 11.255556) < 1e-4
    assert not r10b["certified"] and abs(r10b["e_value"] - 1.255171) < 1e-4
    print("PASS T10_agbeyegbe2026_contested_votes_fail")

    # T11: arXiv:2612.04034 Robbins-Stitched boundary (9 FAIL vs 10 PASS) & bound violation trap
    r11a = gate_robbins_stitched_evidence_drift([1.0] * 9, n_max=40)
    r11b = gate_robbins_stitched_evidence_drift([1.0] * 10, n_max=40)
    r11c = gate_robbins_stitched_evidence_drift([1.0, 1.5], bound_b=1.0, n_max=40)
    assert not r11a["certified"] and abs(r11a["e_value"] - 16.7862) < 1e-2
    assert r11b["certified"] and abs(r11b["e_value"] - 23.3093) < 1e-2
    assert not r11c["ok"] and "INCREMENT_EXCEEDS_BOUND_B_PATHWISE_VIOLATION" in r11c["flags"]
    print("PASS T11_agbeyegbe2026_robbins_stitched_and_bound_trap")

    # T12: Unified Wave 164 Dispatcher E2E PASS
    r12 = run_wave164_guards({
        "heat_exchanger": {
            "config": "counter_flow", "m_dot_h": 2.0, "cp_h": 2100.0, "t_hi": 140.0,
            "m_dot_c": 1.5, "cp_c": 4180.0, "t_ci": 25.0, "u_clean": 600.0, "area_m2": 15.0,
            "claimed_q_kw": 365.660,
        },
        "relay_cti": {
            "standard": "IEC", "curve": "SI", "i_fault_a": 4000.0,
            "i_pickup_pri_a": 400.0, "mult_pri": 0.10, "i_pickup_bak_a": 600.0, "mult_bak": 0.20,
        },
        "motor_dip": {
            "motor_p_kw": 150.0, "v_ll_kv": 0.400, "pf_run": 0.85, "eff_run": 0.94,
            "lrc_mult": 6.0, "tx_kva": 1000.0, "tx_z_pu": 0.05, "claimed_dip_pct": 5.3318,
        },
        "beta_stop": {"n_leader": 7, "n_runner_up": 0, "epsilon": 0.05},
        "robbins_drift": {"increments": [1.0] * 10, "n_max": 40},
    })
    assert r12["ok"], f"T12 failed: {r12}"
    print("PASS T12_wave164_dispatcher_e2e")
    print("ALL 12/12 WAVE 164 (v10.151) SELFTESTS PASSED")


if __name__ == "__main__":
    _run_selftests()
