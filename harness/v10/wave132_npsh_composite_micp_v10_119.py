"""APEX-HERMES v10.119 (Wave 132) — Deterministic Physical & Test-Time Scaling Guards.

Strictly non-Kaggle grounded guards:
1. Centrifugal Pump Cavitation, NPSH Margin (ANSI/HI 9.6.1), ISA Barometric
   Altitude Correction, and Suction Specific Speed (single vs double suction).
2. Composite Steel-Concrete Beams & Headed Steel Stud Shear Anchors
   (AISC 360-22 §I3.1a, §I3.2a, §I8.2a Eq. I8-1 & Table I8.2a).
3. MiCP: Adaptive Stopping for Multi-Turn LLM Reasoning (Zhou, Nguyen, Yu, Liu
   & Cheng, arXiv:2604.01413v3, Aug 2026) — Multi-turn error-budget conservation
   (Eq. 12-13) & Normalized-Entropy-penalized early stopping / abstention (Eq. 4-5, 17).

Pure Python stdlib only. Zero external dependencies.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


G_STD = 9.80665
NSS_SI_TO_USCS = 51.6452


def _isa_barometric_kpa(elevation_m: float) -> float:
    return 101.325 * ((1.0 - 2.25577e-5 * elevation_m) ** 5.25588)


def guard_pump_npsh_margin_hi961(
    P_v_kPa: float,
    rho_kg_m3: float,
    z_s_m: float,
    h_f_s_m: float,
    npsh_r_m: float,
    elevation_m: float = 0.0,
    P_tank_gauge_kPa: float = 0.0,
    min_margin_ratio: float = 1.10,
    min_abs_margin_m: float = 0.60,
    claimed_npsh_a_m: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """ANSI/HI 9.6.1 Centrifugal Pump NPSH_a & Cavitation Margin Guard.

    Enforces:
      - ISA altitude atmospheric pressure P_atm(h)
      - NPSH_a = (P_atm + P_tank_gauge - P_v) * 1000 / (rho * g) + z_s - h_f_s
      - z_s > 0 flooded suction, z_s < 0 suction lift
      - Catches cold-water P_v(20C)=2.34 kPa trap on hot water, flipped z_s sign,
        and omitted altitude barometric drop.
    """
    if rho_kg_m3 <= 0.0 or npsh_r_m <= 0.0 or h_f_s_m < 0.0 or P_v_kPa < 0.0:
        raise ValueError("Invalid pump NPSH inputs.")

    P_atm_kPa = _isa_barometric_kpa(elevation_m)
    P_abs_kPa = P_atm_kPa + P_tank_gauge_kPa
    npsh_a_m = ((P_abs_kPa - P_v_kPa) * 1000.0) / (rho_kg_m3 * G_STD) + z_s_m - h_f_s_m
    margin_m = npsh_a_m - npsh_r_m
    margin_ratio = npsh_a_m / npsh_r_m

    flags: List[str] = []
    if npsh_a_m <= npsh_r_m:
        flags.append(f"ACTIVE_CAVITATION_FAIL: NPSHa={npsh_a_m:.3f}m <= NPSHr={npsh_r_m:.3f}m")
    elif margin_ratio < min_margin_ratio or margin_m < min_abs_margin_m:
        flags.append(
            f"INSUFFICIENT_HI961_MARGIN: ratio={margin_ratio:.3f} (<{min_margin_ratio}), "
            f"abs={margin_m:.3f}m (<{min_abs_margin_m}m)"
        )

    claim_match = True
    if claimed_npsh_a_m is not None:
        if abs(claimed_npsh_a_m - npsh_a_m) / max(abs(npsh_a_m), 1e-9) > rel_tol:
            claim_match = False
            npsh_cold_pv = ((P_abs_kPa - 2.3393) * 1000.0) / (rho_kg_m3 * G_STD) + z_s_m - h_f_s_m
            npsh_flip_zs = ((P_abs_kPa - P_v_kPa) * 1000.0) / (rho_kg_m3 * G_STD) - z_s_m - h_f_s_m
            npsh_sea_lvl = ((101.325 + P_tank_gauge_kPa - P_v_kPa) * 1000.0) / (rho_kg_m3 * G_STD) + z_s_m - h_f_s_m
            if P_v_kPa > 10.0 and abs(claimed_npsh_a_m - npsh_cold_pv) <= 0.15:
                flags.append("TRAP_USED_COLD_WATER_PV_FOR_HOT_WATER")
            elif z_s_m < 0.0 and abs(claimed_npsh_a_m - npsh_flip_zs) <= 0.15:
                flags.append("TRAP_FLIPPED_SUCTION_LIFT_SIGN_ZS")
            elif elevation_m > 200.0 and abs(claimed_npsh_a_m - npsh_sea_lvl) <= 0.15:
                flags.append("TRAP_OMITTED_ALTITUDE_BAROMETRIC_DROP")
            else:
                flags.append(
                    f"CLAIMED_NPSHA_MISMATCH: claimed={claimed_npsh_a_m:.3f} vs exact={npsh_a_m:.3f}m"
                )

    return {
        "pass": len(flags) == 0,
        "P_atm_kPa": P_atm_kPa,
        "npsh_a_m": npsh_a_m,
        "margin_m": margin_m,
        "margin_ratio": margin_ratio,
        "claim_match": claim_match,
        "flags": flags,
    }


def guard_pump_suction_specific_speed_hi961(
    N_rpm: float,
    Q_total_m3_s: float,
    npsh_r_m: float,
    double_suction: bool = False,
    max_nss_uscs: float = 11000.0,
    claimed_nss_si: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Suction Specific Speed Guard (ANSI/HI 9.6.1 / Hallam 11,000 USCS threshold).

    Uses Q' = Q_total / 2 per impeller eye for double-suction impellers.
    Catches the +41.4% (sqrt(2)) full-Q inflation trap on double-suction pumps.
    """
    if min(N_rpm, Q_total_m3_s, npsh_r_m) <= 0.0:
        raise ValueError("Pump speed, flow, and NPSH_r must be positive.")

    Q_eye = 0.5 * Q_total_m3_s if double_suction else Q_total_m3_s
    S_si = N_rpm * math.sqrt(Q_eye) / (npsh_r_m ** 0.75)
    N_ss_uscs = S_si * NSS_SI_TO_USCS

    flags: List[str] = []
    if N_ss_uscs > max_nss_uscs:
        flags.append(f"HIGH_SUCTION_RECIRCULATION_RISK: N_ss={N_ss_uscs:.0f} > {max_nss_uscs:.0f} USCS")

    claim_match = True
    if claimed_nss_si is not None:
        if abs(claimed_nss_si - S_si) / max(S_si, 1e-12) > rel_tol:
            claim_match = False
            S_full_q = N_rpm * math.sqrt(Q_total_m3_s) / (npsh_r_m ** 0.75)
            if double_suction and abs(claimed_nss_si - S_full_q) / S_full_q <= 0.02:
                flags.append("TRAP_FULL_Q_USED_ON_DOUBLE_SUCTION_IMPELLER")
            else:
                flags.append(f"CLAIMED_NSS_MISMATCH: claimed={claimed_nss_si:.2f} vs exact={S_si:.2f} SI")

    return {
        "pass": len(flags) == 0,
        "S_si": S_si,
        "N_ss_uscs": N_ss_uscs,
        "claim_match": claim_match,
        "flags": flags,
    }


def guard_composite_stud_shear_aisc360_i8(
    d_sa_in: float,
    f_c_ksi: float,
    w_c_pcf: float,
    F_u_ksi: float = 65.0,
    deck_orientation: str = "perpendicular",
    studs_per_rib: int = 2,
    e_mid_ht_in: float = 1.5,
    claimed_Q_n_kips: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """AISC 360-22 §I8.2a Eq. I8-1 & Table I8.2a Headed Steel Stud Shear Anchor Guard.

    deck_orientation in {"solid", "parallel", "perpendicular"}.
    Catches setting R_g=R_p=1.0 on metal deck or omitting the R_g*R_p*A_sa*F_u cap.
    """
    if deck_orientation not in ("solid", "parallel", "perpendicular"):
        raise ValueError("deck_orientation must be 'solid', 'parallel', or 'perpendicular'.")
    if min(d_sa_in, f_c_ksi, w_c_pcf, F_u_ksi) <= 0.0 or studs_per_rib < 1:
        raise ValueError("Invalid headed stud parameters.")

    A_sa = 0.25 * math.pi * d_sa_in * d_sa_in
    E_c = (w_c_pcf ** 1.5) * math.sqrt(f_c_ksi) / 1000.0  # ksi (w_c^1.5*sqrt(f'_c ksi) -> wait: check units!)
    # Exact AISC 360-22 §I2.1b USCS: E_c (ksi) = w_c^1.5 * sqrt(f'_c in ksi), e.g., 145^1.5 * sqrt(4) = 3492.1 ksi
    E_c = (w_c_pcf ** 1.5) * math.sqrt(f_c_ksi)

    if deck_orientation in ("solid", "parallel"):
        R_g = 1.0
        R_p = 0.75
    else:
        R_g = 1.0 if studs_per_rib == 1 else (0.85 if studs_per_rib == 2 else 0.70)
        R_p = 0.75 if e_mid_ht_in >= 2.0 else 0.60

    Q_conc = 0.5 * A_sa * math.sqrt(f_c_ksi * E_c)
    Q_steel_cap = R_g * R_p * A_sa * F_u_ksi
    Q_n = min(Q_conc, Q_steel_cap)

    flags: List[str] = []
    claim_match = True
    if claimed_Q_n_kips is not None:
        if abs(claimed_Q_n_kips - Q_n) / max(Q_n, 1e-12) > rel_tol:
            claim_match = False
            if abs(claimed_Q_n_kips - Q_conc) / max(Q_conc, 1e-12) <= 0.02:
                flags.append("TRAP_OMITTED_RG_RP_STEEL_CAP_OR_SET_RG_RP_1")
            else:
                flags.append(
                    f"CLAIMED_QN_MISMATCH: claimed={claimed_Q_n_kips:.3f} vs exact={Q_n:.3f} kips"
                )

    return {
        "pass": len(flags) == 0,
        "A_sa_in2": A_sa,
        "E_c_ksi": E_c,
        "R_g": R_g,
        "R_p": R_p,
        "Q_conc_kips": Q_conc,
        "Q_steel_cap_kips": Q_steel_cap,
        "Q_n_kips": Q_n,
        "governing": "steel_cap" if Q_steel_cap <= Q_conc else "concrete_breakout",
        "claim_match": claim_match,
        "flags": flags,
    }


def guard_composite_beam_flexure_aisc360_i3(
    L_ft: float,
    s_beam_ft: float,
    t_c_in: float,
    h_r_in: float,
    f_c_ksi: float,
    A_s_in2: float,
    d_in: float,
    b_f_in: float,
    t_f_in: float,
    t_w_in: float,
    F_y_ksi: float,
    sum_Q_n_kips: float,
    phi_b: float = 0.90,
    claimed_phi_Mn_kip_ft: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """AISC 360-22 §I3.1a–I3.2a Full & Partial Composite W-Beam Flexural Guard.

    Computes b_eff, C = min(0.85*f'_c*b_eff*t_c, A_s*F_y, sum_Q_n), a, Y_2,
    steel compression force C_s = (A_s*F_y - C)/2, PNA depth, and phi_b * M_n.
    Catches using full-composite M_n when sum_Q_n governs partial composite action.
    """
    if min(L_ft, s_beam_ft, t_c_in, f_c_ksi, A_s_in2, d_in, b_f_in, t_f_in, t_w_in, F_y_ksi, sum_Q_n_kips) <= 0.0:
        raise ValueError("Invalid composite beam parameters.")

    b_eff = 2.0 * min(L_ft * 12.0 / 8.0, s_beam_ft * 12.0 / 2.0)
    Y_con = h_r_in + t_c_in
    C_conc_max = 0.85 * f_c_ksi * b_eff * t_c_in
    T_steel_max = A_s_in2 * F_y_ksi
    C = min(C_conc_max, T_steel_max, sum_Q_n_kips)

    a = C / (0.85 * f_c_ksi * b_eff)
    Y_2 = Y_con - 0.5 * a
    C_s = max(0.0, 0.5 * (T_steel_max - C))

    # Centroid of steel compression zone C_s from top of steel flange
    C_flange = b_f_in * t_f_in * F_y_ksi
    if C_s <= 1e-12:
        y_pna = 0.0
        y_cs = 0.0
    elif C_s <= C_flange:
        y_pna = C_s / (b_f_in * F_y_ksi)
        y_cs = 0.5 * y_pna
    else:
        C_web = C_s - C_flange
        y_web = C_web / (t_w_in * F_y_ksi)
        y_pna = t_f_in + y_web
        y_cs = (C_flange * (0.5 * t_f_in) + C_web * (t_f_in + 0.5 * y_web)) / C_s

    # Superposition plastic moment about steel section centroid
    M_n_kip_in = C * (0.5 * d_in + Y_2) + 2.0 * C_s * (0.5 * d_in - y_cs)
    M_n_kip_ft = M_n_kip_in / 12.0
    phi_Mn_kip_ft = phi_b * M_n_kip_ft

    # Reference full-composite (ignoring sum_Q_n) for trap detection
    C_full = min(C_conc_max, T_steel_max)
    a_full = C_full / (0.85 * f_c_ksi * b_eff)
    phi_Mn_full = phi_b * (C_full * (0.5 * d_in + Y_con - 0.5 * a_full)) / 12.0

    flags: List[str] = []
    claim_match = True
    if claimed_phi_Mn_kip_ft is not None:
        if abs(claimed_phi_Mn_kip_ft - phi_Mn_kip_ft) / max(phi_Mn_kip_ft, 1e-12) > rel_tol:
            claim_match = False
            if sum_Q_n_kips < C_full and abs(claimed_phi_Mn_kip_ft - phi_Mn_full) / phi_Mn_full <= 0.02:
                flags.append("TRAP_FULL_COMPOSITE_MN_USED_ON_PARTIAL_COMPOSITE_BEAM")
            else:
                flags.append(
                    f"CLAIMED_PHI_MN_MISMATCH: claimed={claimed_phi_Mn_kip_ft:.2f} vs exact={phi_Mn_kip_ft:.2f} kip-ft"
                )

    return {
        "pass": len(flags) == 0,
        "b_eff_in": b_eff,
        "C_kips": C,
        "a_in": a,
        "Y_2_in": Y_2,
        "C_s_kips": C_s,
        "y_pna_in": y_pna,
        "M_n_kip_ft": M_n_kip_ft,
        "phi_Mn_kip_ft": phi_Mn_kip_ft,
        "is_partial_composite": sum_Q_n_kips < C_full,
        "claim_match": claim_match,
        "flags": flags,
    }


def guard_micp_multiturn_budget_2604_01413(
    alpha: float,
    c_ans_turns: Sequence[float],
    c_ans_final: float,
    alpha_turns: Sequence[float],
    n_cal: int = 300,
) -> Dict[str, Any]:
    """MiCP Multi-Turn Error-Budget Conservation Guard (arXiv:2604.01413v3, Eqs. 12-13, Thm. 3).

    Enforces:
      sum_{t=0}^T (1 - c_ans^t) * alpha_t <= (1 - c_ans^final) * alpha
    and computes per-turn Eq. (13) quantile levels (n_cal - 1) * alpha_t / n_cal.
    Catches naive flat alpha_t = alpha schedules that blow the unanswerable error budget.
    """
    if len(c_ans_turns) != len(alpha_turns) or not c_ans_turns or n_cal < 2:
        raise ValueError("Invalid MiCP multi-turn budget inputs.")
    if not (0.0 < alpha < 1.0) or not (0.0 <= c_ans_final < 1.0):
        raise ValueError("alpha must be in (0, 1) and c_ans_final in [0, 1).")

    lhs = sum((1.0 - c) * a for c, a in zip(c_ans_turns, alpha_turns))
    rhs = (1.0 - c_ans_final) * alpha
    margin = rhs - lhs

    prev_spend = sum((1.0 - c) * a for c, a in zip(c_ans_turns[:-1], alpha_turns[:-1]))
    denom_last = 1.0 - c_ans_turns[-1]
    max_alpha_T = (rhs - prev_spend) / denom_last if denom_last > 0.0 else float("inf")
    quantile_levels = [((n_cal - 1) * a) / n_cal for a in alpha_turns]

    passed = lhs <= rhs + 1e-12 and all(0.0 <= a <= 1.0 for a in alpha_turns)
    flags: List[str] = []
    if not passed:
        ratio = lhs / max(rhs, 1e-12)
        flags.append(f"MICP_ERROR_BUDGET_OVERRUN: LHS={lhs:.5f} > RHS={rhs:.5f} ({ratio:.2f}x)")

    return {
        "pass": passed,
        "lhs": lhs,
        "rhs": rhs,
        "margin": margin,
        "max_alpha_T": max_alpha_T,
        "quantile_levels": quantile_levels,
        "flags": flags,
    }


def guard_micp_ne_penalized_stop_2604_01413(
    cluster_counts: Sequence[int],
    q_hat_freq: float,
    turn_idx: int,
    max_turn: int,
    eta: float = 0.10,
) -> Dict[str, Any]:
    """MiCP Normalized-Entropy-Penalized Early Stopping & Abstention Guard (arXiv:2604.01413v3, Eqs. 4-5, 17).

    Computes NE = -1/log(M) * sum f_j * log(f_j) and f_pen = f_j - eta * NE.
    Stops early iff max(f_pen) >= q_hat_freq; appends 'Can't Answer' if turn_idx == max_turn
    without crossing q_hat_freq. Catches fragmented high-entropy sets where raw majority passes.
    """
    M = sum(cluster_counts)
    if M < 2 or any(c <= 0 for c in cluster_counts) or not (0.0 <= q_hat_freq <= 1.0):
        raise ValueError("Invalid cluster counts or threshold.")

    raw_freqs = [c / M for c in cluster_counts]
    ne = -sum(f * math.log(f) for f in raw_freqs) / math.log(M)
    pen_freqs = [f - eta * ne for f in raw_freqs]

    f_max_raw = max(raw_freqs)
    f_max_pen = max(pen_freqs)
    raw_triggers_stop = f_max_raw >= q_hat_freq
    pen_triggers_stop = f_max_pen >= q_hat_freq
    silent_trap_caught = raw_triggers_stop and not pen_triggers_stop
    abstain_appended = (not pen_triggers_stop) and (turn_idx >= max_turn)

    flags: List[str] = []
    if silent_trap_caught:
        flags.append(
            f"TRAP_HIGH_ENTROPY_RAW_MAJORITY_REJECTED: raw={f_max_raw:.4f} >= {q_hat_freq:.4f}, "
            f"pen={f_max_pen:.4f} < {q_hat_freq:.4f}"
        )
    elif not pen_triggers_stop:
        flags.append("MICP_CONTINUE_OR_ABSTAIN_BELOW_Q_HAT")

    return {
        "pass": pen_triggers_stop,
        "NE": ne,
        "f_max_raw": f_max_raw,
        "f_max_pen": f_max_pen,
        "raw_triggers_stop": raw_triggers_stop,
        "pen_triggers_stop": pen_triggers_stop,
        "silent_trap_caught": silent_trap_caught,
        "abstain_appended": abstain_appended,
        "flags": flags,
    }


def run_wave132_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified dispatcher for Wave 132 (v10.119) deterministic guards."""
    results: Dict[str, Any] = {}
    if "pump_npsh" in payload:
        results["pump_npsh"] = guard_pump_npsh_margin_hi961(**payload["pump_npsh"])
    if "pump_nss" in payload:
        results["pump_nss"] = guard_pump_suction_specific_speed_hi961(**payload["pump_nss"])
    if "stud_shear" in payload:
        results["stud_shear"] = guard_composite_stud_shear_aisc360_i8(**payload["stud_shear"])
    if "composite_beam" in payload:
        results["composite_beam"] = guard_composite_beam_flexure_aisc360_i3(
            **payload["composite_beam"]
        )
    if "micp_budget" in payload:
        results["micp_budget"] = guard_micp_multiturn_budget_2604_01413(**payload["micp_budget"])
    if "micp_stop" in payload:
        results["micp_stop"] = guard_micp_ne_penalized_stop_2604_01413(**payload["micp_stop"])
    results["all_pass"] = all(v["pass"] for v in results.values())
    return results


def _run_selftests() -> Tuple[int, int]:
    passed = 0
    total = 12

    # 1. Pump NPSH PASS (Benchmark 1: 85C boiler feed, flooded z_s=+2.5m, ratio=1.626 >= 1.30)
    r1 = guard_pump_npsh_margin_hi961(
        P_v_kPa=57.8154, rho_kg_m3=968.61, z_s_m=2.5, h_f_s_m=0.9, npsh_r_m=3.80,
        elevation_m=0.0, min_margin_ratio=1.30, claimed_npsh_a_m=6.181,
    )
    assert r1["pass"] and abs(r1["npsh_a_m"] - 6.181) < 0.01, r1
    passed += 1

    # 2. Pump NPSH FAIL (Benchmark 2: 1500m altitude suction lift + cold-water / flipped sign trap)
    r2 = guard_pump_npsh_margin_hi961(
        P_v_kPa=2.3393, rho_kg_m3=998.21, z_s_m=-4.2, h_f_s_m=1.1, npsh_r_m=3.60,
        elevation_m=1500.0, claimed_npsh_a_m=11.499,
    )
    assert (
        not r2["pass"]
        and any("ACTIVE_CAVITATION_FAIL" in f for f in r2["flags"])
        and "TRAP_FLIPPED_SUCTION_LIFT_SIGN_ZS" in r2["flags"]
    ), r2
    passed += 1

    # 3. Suction Specific Speed PASS (Benchmark 2 double suction: Q'=Q/2 -> 113.26 SI / 5849 USCS)
    r3 = guard_pump_suction_specific_speed_hi961(
        N_rpm=1480.0, Q_total_m3_s=0.080, npsh_r_m=3.60, double_suction=True,
        claimed_nss_si=113.26,
    )
    assert r3["pass"] and abs(r3["S_si"] - 113.26) < 0.1, r3
    passed += 1

    # 4. Suction Specific Speed FAIL (Trap: full Q used on double-suction impeller -> 160.17 SI)
    r4 = guard_pump_suction_specific_speed_hi961(
        N_rpm=1480.0, Q_total_m3_s=0.080, npsh_r_m=3.60, double_suction=True,
        claimed_nss_si=160.17,
    )
    assert not r4["pass"] and "TRAP_FULL_Q_USED_ON_DOUBLE_SUCTION_IMPELLER" in r4["flags"], r4
    passed += 1

    # 5. Composite stud shear PASS (Benchmark 1: 3/4" stud, 2/rib perp deck weak Rp=0.60 -> 14.645 kips)
    r5 = guard_composite_stud_shear_aisc360_i8(
        d_sa_in=0.75, f_c_ksi=4.0, w_c_pcf=145.0, F_u_ksi=65.0,
        deck_orientation="perpendicular", studs_per_rib=2, e_mid_ht_in=1.5,
        claimed_Q_n_kips=14.645,
    )
    assert r5["pass"] and abs(r5["Q_n_kips"] - 14.645) < 0.01, r5
    passed += 1

    # 6. Composite stud shear FAIL (Trap: omitted Rg*Rp steel cap -> 26.107 kips, +78.3%)
    r6 = guard_composite_stud_shear_aisc360_i8(
        d_sa_in=0.75, f_c_ksi=4.0, w_c_pcf=145.0, F_u_ksi=65.0,
        deck_orientation="perpendicular", studs_per_rib=2, e_mid_ht_in=1.5,
        claimed_Q_n_kips=26.107,
    )
    assert not r6["pass"] and "TRAP_OMITTED_RG_RP_STEEL_CAP_OR_SET_RG_RP_1" in r6["flags"], r6
    passed += 1

    # 7. Composite beam flexure PASS (Benchmark 2: W18x35 50% partial composite -> 435.77 kip-ft)
    r7 = guard_composite_beam_flexure_aisc360_i3(
        L_ft=30.0, s_beam_ft=10.0, t_c_in=2.5, h_r_in=3.0, f_c_ksi=4.0,
        A_s_in2=10.3, d_in=17.7, b_f_in=6.00, t_f_in=0.425, t_w_in=0.300,
        F_y_ksi=50.0, sum_Q_n_kips=257.5, claimed_phi_Mn_kip_ft=435.77,
    )
    assert r7["pass"] and abs(r7["phi_Mn_kip_ft"] - 435.77) < 0.1, r7
    passed += 1

    # 8. Composite beam flexure FAIL (Trap: full-composite 521.77 kip-ft claimed on 50% partial)
    r8 = guard_composite_beam_flexure_aisc360_i3(
        L_ft=30.0, s_beam_ft=10.0, t_c_in=2.5, h_r_in=3.0, f_c_ksi=4.0,
        A_s_in2=10.3, d_in=17.7, b_f_in=6.00, t_f_in=0.425, t_w_in=0.300,
        F_y_ksi=50.0, sum_Q_n_kips=257.5, claimed_phi_Mn_kip_ft=521.77,
    )
    assert not r8["pass"] and "TRAP_FULL_COMPOSITE_MN_USED_ON_PARTIAL_COMPOSITE_BEAM" in r8["flags"], r8
    passed += 1

    # 9. MiCP budget PASS (Guard 1: LHS=0.02782 <= RHS=0.028)
    r9 = guard_micp_multiturn_budget_2604_01413(
        alpha=0.10, c_ans_turns=[0.35, 0.50, 0.65, 0.72], c_ans_final=0.72,
        alpha_turns=[0.015, 0.015, 0.015, 0.019], n_cal=300,
    )
    assert r9["pass"] and abs(r9["lhs"] - 0.02782) < 1e-5, r9
    passed += 1

    # 10. MiCP budget FAIL (Trap: flat alpha_t=0.10 -> LHS=0.178, 6.36x overrun)
    r10 = guard_micp_multiturn_budget_2604_01413(
        alpha=0.10, c_ans_turns=[0.35, 0.50, 0.65, 0.72], c_ans_final=0.72,
        alpha_turns=[0.10, 0.10, 0.10, 0.10], n_cal=300,
    )
    assert not r10["pass"] and abs(r10["lhs"] - 0.178) < 1e-5, r10
    passed += 1

    # 11. MiCP NE-penalized stop PASS ([11,2,1,1] -> f_pen=0.7017 >= 0.36)
    r11 = guard_micp_ne_penalized_stop_2604_01413(
        cluster_counts=[11, 2, 1, 1], q_hat_freq=0.36, turn_idx=1, max_turn=3, eta=0.10
    )
    assert r11["pass"] and not r11["silent_trap_caught"] and abs(r11["f_max_pen"] - 0.701681) < 1e-4, r11
    passed += 1

    # 12. MiCP NE-penalized stop FAIL (Trap: [6,2,2,1,1,1,1,1] raw=0.40>=0.36, pen=0.3333<0.36)
    r12 = guard_micp_ne_penalized_stop_2604_01413(
        cluster_counts=[6, 2, 2, 1, 1, 1, 1, 1], q_hat_freq=0.36, turn_idx=3, max_turn=3, eta=0.10
    )
    assert (
        not r12["pass"]
        and r12["silent_trap_caught"]
        and r12["abstain_appended"]
        and abs(r12["f_max_pen"] - 0.333291) < 1e-4
    ), r12
    passed += 1

    return passed, total


if __name__ == "__main__":
    p, t = _run_selftests()
    print(f"wave132_npsh_composite_micp_v10_119 selftest: {p}/{t} PASS")
