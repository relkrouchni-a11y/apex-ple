"""APEX-HERMES v10.106 — Wave 119: CIBSE Guide D / ISO 8100-32 Elevator Up-Peak Traffic +
NFPA 54 / IFGC Fuel Gas Piping Sizing + RCPAC LLM Routing Bounds (arXiv:2512.03057v3).

Pure-Python stdlib (`math` only) deterministic verification guards:
1. Elevator Up-Peak Traffic (CIBSE Guide D / ISO 8100-32: P=0.80*CC, S, H, RTT, INT, HC5%).
2. Elevator Probabilistic Stops (S) & Highest Reversal Floor (H) vs Naive P / N Traps.
3. NFPA 54 / IFGC Eq. 4-1 Low-Pressure Gas Piping (<1.5 psi) + HV & Cr vs SG Traps.
4. NFPA 54 / IFGC Eq. 4-2 High-Pressure Gas Piping (>=1.5 psi) + psia vs psig Trap.
5. RCPAC Finite-Family Calibration Sample Floor & Margin eta_n (arXiv:2512.03057v3 Eq. 6).
6. RCPAC Calibrated Threshold & Near-Oracle Expert-Usage Bound (arXiv:2512.03057v3 Eq. 3 & Thm 2).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

NFPA54_GAS_PROPS: Dict[str, Dict[str, float]] = {
    "natural_gas": {"Cr": 0.6094, "Y": 0.9992, "SG": 0.60, "HV_default": 1000.0},
    "propane": {"Cr": 1.2462, "Y": 0.9910, "SG": 1.50, "HV_default": 2500.0},
}


# ---------------------------------------------------------------------------
# Guard 1: Elevator Up-Peak Traffic Design (CIBSE Guide D / ISO 8100-32)
# ---------------------------------------------------------------------------
def verify_elevator_uppeak_traffic(
    N_floors: int,
    CC_rated: float,
    L_lifts: int,
    U_pop: float,
    d_f_m: float,
    v_m_s: float,
    t_f1_s: float,
    t_o_s: float,
    t_c_s: float,
    t_sd_s: float,
    t_p_s: float = 1.2,
    load_factor: float = 0.80,
    claimed_RTT_s: Optional[float] = None,
    claimed_INT_s: Optional[float] = None,
    claimed_HC5_pct: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify CIBSE Guide D / ISO 8100-32 up-peak RTT, INT, and HC5% with 80% car loading."""
    errors: List[str] = []
    if N_floors < 2 or CC_rated <= 0 or L_lifts < 1 or U_pop <= 0 or d_f_m <= 0 or v_m_s <= 0:
        return {"passed": False, "errors": ["Invalid elevator group or building parameters."]}

    P = load_factor * CC_rated
    t_v = d_f_m / v_m_s
    t_s = t_f1_s - t_v + t_o_s + t_c_s + t_sd_s

    S = N_floors * (1.0 - ((1.0 - 1.0 / N_floors) ** P))
    H = N_floors - sum(((i / N_floors) ** P) for i in range(1, N_floors))
    RTT = 2.0 * H * t_v + (S + 1.0) * t_s + 2.0 * P * t_p_s
    INT = RTT / L_lifts
    HC5 = (300.0 * P * L_lifts) / RTT
    HC5_pct = 100.0 * HC5 / U_pop

    # Silent trap references
    P_100 = CC_rated
    S_100 = N_floors * (1.0 - ((1.0 - 1.0 / N_floors) ** P_100))
    H_100 = N_floors - sum(((i / N_floors) ** P_100) for i in range(1, N_floors))
    RTT_100 = 2.0 * H_100 * t_v + (S_100 + 1.0) * t_s + 2.0 * P_100 * t_p_s
    HC5_pct_100 = 100.0 * (300.0 * P_100 * L_lifts) / (RTT_100 * U_pop)

    RTT_no_lobby = 2.0 * H * t_v + S * t_s + 2.0 * P * t_p_s
    RTT_no_return = H * t_v + (S + 1.0) * t_s + 2.0 * P * t_p_s
    RTT_no_alight = 2.0 * H * t_v + (S + 1.0) * t_s + P * t_p_s

    if claimed_RTT_s is not None:
        if abs(claimed_RTT_s - RTT) / max(RTT, 1e-6) > rel_tol:
            trap_note = ""
            if abs(claimed_RTT_s - RTT_100) / RTT_100 <= 0.015:
                trap_note = " [100%-CC-LOAD TRAP: used P=1.00*CC instead of 0.80*CC!]"
            elif abs(claimed_RTT_s - RTT_no_lobby) / RTT_no_lobby <= 0.015:
                trap_note = " [OMITTED-LOBBY-STOP TRAP: used S*t_s instead of (S+1)*t_s!]"
            elif abs(claimed_RTT_s - RTT_no_return) / RTT_no_return <= 0.015:
                trap_note = " [OMITTED-RETURN-TRIP TRAP: used H*t_v instead of 2*H*t_v!]"
            elif abs(claimed_RTT_s - RTT_no_alight) / RTT_no_alight <= 0.015:
                trap_note = " [OMITTED-ALIGHTING TRAP: used P*t_p instead of 2*P*t_p!]"
            errors.append(f"Elevator RTT mismatch: claimed={claimed_RTT_s:.2f} s vs exact={RTT:.2f} s.{trap_note}")

    if claimed_INT_s is not None:
        if abs(claimed_INT_s - INT) / max(INT, 1e-6) > rel_tol:
            errors.append(f"Up-peak Interval INT mismatch: claimed={claimed_INT_s:.2f} s vs exact={INT:.2f} s.")

    if claimed_HC5_pct is not None:
        if abs(claimed_HC5_pct - HC5_pct) / max(HC5_pct, 1e-6) > rel_tol:
            trap_note = ""
            if abs(claimed_HC5_pct - HC5_pct_100) / HC5_pct_100 <= 0.015:
                trap_note = " [100%-CC-LOAD TRAP: overstates HC5% by using P=CC instead of 0.80*CC!]"
            errors.append(f"Up-peak HC5% mismatch: claimed={claimed_HC5_pct:.2f}% vs exact={HC5_pct:.2f}%.{trap_note}")

    return {
        "passed": len(errors) == 0,
        "P": round(P, 4),
        "S": round(S, 4),
        "H": round(H, 4),
        "t_v": round(t_v, 4),
        "t_s": round(t_s, 4),
        "RTT_s": round(RTT, 4),
        "INT_s": round(INT, 4),
        "HC5_persons": round(HC5, 4),
        "HC5_pct": round(HC5_pct, 4),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 2: Elevator Probabilistic Stops S & Reversal Floor H Sensitivity Check
# ---------------------------------------------------------------------------
def verify_elevator_stops_reversal_sensitivity(
    N_floors: int,
    P_passengers: float,
    claimed_S: float,
    claimed_H: float,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """Verify exact Barney-Dos Santos S and H, catching naive S=P and H=N traps."""
    errors: List[str] = []
    if N_floors < 2 or P_passengers <= 0:
        return {"passed": False, "errors": ["N_floors must be >= 2 and P_passengers > 0."]}

    S_exact = N_floors * (1.0 - ((1.0 - 1.0 / N_floors) ** P_passengers))
    H_exact = N_floors - sum(((i / N_floors) ** P_passengers) for i in range(1, N_floors))

    if abs(claimed_S - S_exact) / max(S_exact, 1e-6) > rel_tol:
        trap_note = ""
        if abs(claimed_S - P_passengers) / max(P_passengers, 1e-6) <= 0.015:
            trap_note = " [NAIVE-S=P TRAP: ignored shared destination floors!]"
        errors.append(f"Expected stops S mismatch: claimed={claimed_S:.3f} vs exact={S_exact:.3f}.{trap_note}")

    if abs(claimed_H - H_exact) / max(H_exact, 1e-6) > rel_tol:
        trap_note = ""
        if abs(claimed_H - N_floors) / N_floors <= 0.01:
            trap_note = " [NAIVE-H=N TRAP: assumed elevator always travels to top floor N!]"
        errors.append(f"Highest reversal floor H mismatch: claimed={claimed_H:.3f} vs exact={H_exact:.3f}.{trap_note}")

    return {
        "passed": len(errors) == 0,
        "S_exact": round(S_exact, 4),
        "H_exact": round(H_exact, 4),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 3: NFPA 54 / IFGC Eq. 4-1 Low-Pressure Gas Piping Sizing (<1.5 psi)
# ---------------------------------------------------------------------------
def verify_nfpa54_low_pressure_gas(
    load_btuh: float,
    L_eq_ft: float,
    delta_H_inwc: float,
    gas_type: str = "natural_gas",
    HV_btu_cf: Optional[float] = None,
    pipe_ID_in: Optional[float] = None,
    claimed_D_req_in: Optional[float] = None,
    claimed_Q_cap_cfh: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify NFPA 54 / IFGC Eq. 4-1 low-pressure gas sizing, catching HV, Cr=SG, and 19.17 traps."""
    errors: List[str] = []
    gkey = gas_type.strip().lower()
    if gkey not in NFPA54_GAS_PROPS:
        return {"passed": False, "errors": [f"Unsupported gas_type='{gas_type}' (use natural_gas/propane)."]}
    if load_btuh <= 0 or L_eq_ft <= 0 or delta_H_inwc <= 0:
        return {"passed": False, "errors": ["load_btuh, L_eq_ft, and delta_H_inwc must be positive."]}

    props = NFPA54_GAS_PROPS[gkey]
    Cr = props["Cr"]
    SG = props["SG"]
    HV = HV_btu_cf if HV_btu_cf is not None else props["HV_default"]
    Q_cfh = load_btuh / HV

    D_req = (Q_cfh ** 0.381) / (19.17 * ((delta_H_inwc / (Cr * L_eq_ft)) ** 0.206))
    D_no_hv_trap = (load_btuh ** 0.381) / (19.17 * ((delta_H_inwc / (Cr * L_eq_ft)) ** 0.206))
    D_ng_hv_for_lp_trap = ((load_btuh / 1000.0) ** 0.381) / (19.17 * ((delta_H_inwc / (Cr * L_eq_ft)) ** 0.206))

    Q_cap_exact: Optional[float] = None
    Q_cap_sg_trap: Optional[float] = None
    Q_cap_no_pow_trap: Optional[float] = None
    if pipe_ID_in is not None and pipe_ID_in > 0:
        Q_cap_exact = (19.17 * pipe_ID_in * ((delta_H_inwc / (Cr * L_eq_ft)) ** 0.206)) ** (1.0 / 0.381)
        Q_cap_sg_trap = (19.17 * pipe_ID_in * ((delta_H_inwc / (SG * L_eq_ft)) ** 0.206)) ** (1.0 / 0.381)
        Q_cap_no_pow_trap = 19.17 * (pipe_ID_in ** (1.0 / 0.381)) * ((delta_H_inwc / (Cr * L_eq_ft)) ** (0.206 / 0.381))

    if claimed_D_req_in is not None:
        if abs(claimed_D_req_in - D_req) / max(D_req, 1e-6) > rel_tol:
            trap_note = ""
            if abs(claimed_D_req_in - D_no_hv_trap) / max(D_no_hv_trap, 1e-6) <= 0.02:
                trap_note = " [OMITTED-HV TRAP: passed raw BTU/h as Q without dividing by heating value!]"
            elif gkey == "propane" and abs(claimed_D_req_in - D_ng_hv_for_lp_trap) / max(D_ng_hv_for_lp_trap, 1e-6) <= 0.02:
                trap_note = " [NG-HV-FOR-PROPANE TRAP: divided propane BTU/h by 1000 instead of 2500 (2.5x Q error)!]"
            errors.append(f"Low-pressure required ID D_req mismatch: claimed={claimed_D_req_in:.4f} vs exact={D_req:.4f} in.{trap_note}")

    if claimed_Q_cap_cfh is not None and Q_cap_exact is not None:
        if abs(claimed_Q_cap_cfh - Q_cap_exact) / max(Q_cap_exact, 1e-6) > rel_tol:
            trap_note = ""
            if Q_cap_sg_trap is not None and abs(claimed_Q_cap_cfh - Q_cap_sg_trap) / max(Q_cap_sg_trap, 1e-6) <= 0.015:
                trap_note = f" [CR-VS-SG TRAP: used SG={SG} instead of NFPA 54 Cr={Cr}!]"
            elif Q_cap_no_pow_trap is not None and abs(claimed_Q_cap_cfh - Q_cap_no_pow_trap) / max(Q_cap_no_pow_trap, 1e-6) <= 0.02:
                trap_note = " [UNEXPONENTIATED-19.17 TRAP: forgot to raise 19.17 to ^(1/0.381) (121.3x error)!]"
            errors.append(f"Low-pressure flow capacity Q_cap mismatch: claimed={claimed_Q_cap_cfh:.2f} vs exact={Q_cap_exact:.2f} cfh.{trap_note}")

    return {
        "passed": len(errors) == 0,
        "gas_type": gkey,
        "Q_cfh": round(Q_cfh, 4),
        "D_req_in": round(D_req, 4),
        "Q_cap_cfh": round(Q_cap_exact, 4) if Q_cap_exact is not None else None,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 4: NFPA 54 / IFGC Eq. 4-2 High-Pressure Gas Piping (>=1.5 psi)
# ---------------------------------------------------------------------------
def verify_nfpa54_high_pressure_gas(
    Q_cfh: float,
    L_eq_ft: float,
    P1_psig: float,
    P2_psig: float,
    gas_type: str = "natural_gas",
    pipe_ID_in: Optional[float] = None,
    claimed_D_req_in: Optional[float] = None,
    claimed_Q_cap_cfh: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify NFPA 54 / IFGC Eq. 4-2 high-pressure gas sizing with strict absolute psia = psig + 14.7."""
    errors: List[str] = []
    gkey = gas_type.strip().lower()
    if gkey not in NFPA54_GAS_PROPS:
        return {"passed": False, "errors": [f"Unsupported gas_type='{gas_type}'."]}
    if Q_cfh <= 0 or L_eq_ft <= 0 or P1_psig < 1.5 or P2_psig < 0 or P1_psig <= P2_psig:
        return {"passed": False, "errors": ["Invalid high-pressure gas parameters (require P1 >= 1.5 psig and P1 > P2 >= 0)."]}

    props = NFPA54_GAS_PROPS[gkey]
    Cr, Y = props["Cr"], props["Y"]

    P1_psia = P1_psig + 14.7
    P2_psia = P2_psig + 14.7
    dp2_abs = P1_psia ** 2 - P2_psia ** 2
    dp2_gauge = P1_psig ** 2 - P2_psig ** 2

    D_req = (Q_cfh ** 0.381) / (18.93 * (((dp2_abs * Y) / (Cr * L_eq_ft)) ** 0.206))
    D_psig_trap = (Q_cfh ** 0.381) / (18.93 * (((dp2_gauge * Y) / (Cr * L_eq_ft)) ** 0.206))

    Q_cap_exact: Optional[float] = None
    Q_cap_psig_trap: Optional[float] = None
    if pipe_ID_in is not None and pipe_ID_in > 0:
        Q_cap_exact = (18.93 * pipe_ID_in * (((dp2_abs * Y) / (Cr * L_eq_ft)) ** 0.206)) ** (1.0 / 0.381)
        Q_cap_psig_trap = (18.93 * pipe_ID_in * (((dp2_gauge * Y) / (Cr * L_eq_ft)) ** 0.206)) ** (1.0 / 0.381)

    if claimed_D_req_in is not None:
        if abs(claimed_D_req_in - D_req) / max(D_req, 1e-6) > rel_tol:
            trap_note = ""
            if abs(claimed_D_req_in - D_psig_trap) / max(D_psig_trap, 1e-6) <= 0.02:
                trap_note = " [PSIG-VS-PSIA TRAP: used gauge pressure psig instead of absolute psia=psig+14.7 in P1^2-P2^2!]"
            errors.append(f"High-pressure required ID D_req mismatch: claimed={claimed_D_req_in:.4f} vs exact={D_req:.4f} in.{trap_note}")

    if claimed_Q_cap_cfh is not None and Q_cap_exact is not None:
        if abs(claimed_Q_cap_cfh - Q_cap_exact) / max(Q_cap_exact, 1e-6) > rel_tol:
            trap_note = ""
            if Q_cap_psig_trap is not None and abs(claimed_Q_cap_cfh - Q_cap_psig_trap) / max(Q_cap_psig_trap, 1e-6) <= 0.02:
                trap_note = " [PSIG-VS-PSIA TRAP: gauge pressure understated high-pressure flow capacity!]"
            errors.append(f"High-pressure flow capacity Q_cap mismatch: claimed={claimed_Q_cap_cfh:.2f} vs exact={Q_cap_exact:.2f} cfh.{trap_note}")

    return {
        "passed": len(errors) == 0,
        "P1_psia": round(P1_psia, 3),
        "P2_psia": round(P2_psia, 3),
        "dp2_abs": round(dp2_abs, 4),
        "D_req_in": round(D_req, 4),
        "Q_cap_cfh": round(Q_cap_exact, 4) if Q_cap_exact is not None else None,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 5: RCPAC Finite-Family Sample Floor & Calibration Margin (arXiv:2512.03057v3 Eq. 6)
# ---------------------------------------------------------------------------
def verify_rcpac_sample_and_margin(
    n_cal: int,
    delta_mass: float,
    K_sets: int,
    alpha: float,
    a_L: int = 0,
    epsilon_tol: Optional[float] = None,
    claimed_eta_n: Optional[float] = None,
) -> Dict[str, Any]:
    """Verify RCPAC Eq. (6) sample floor n*delta >= 8*ln(2K/alpha) and uniform calibration margin eta_n."""
    errors: List[str] = []
    if n_cal < 1 or not (0.0 < delta_mass <= 1.0) or K_sets < 1 or not (0.0 < alpha < 1.0) or a_L not in (0, 1):
        return {"passed": False, "errors": ["Invalid RCPAC Eq. (6) parameters."]}

    lhs = n_cal * delta_mass
    rhs = 8.0 * math.log((2.0 * K_sets) / alpha)
    sample_valid = lhs >= rhs - 1e-12
    min_n_req = math.ceil(rhs / delta_mass)
    eta_n = math.sqrt(math.log((4.0 * K_sets * n_cal) / alpha) / lhs) + (a_L / n_cal)

    if not sample_valid:
        errors.append(
            f"UNDERPOWERED_SUBGROUP_CALIBRATION: n*delta={lhs:.2f} < 8*ln(2K/alpha)={rhs:.4f} (need n >= {min_n_req})."
        )
    if epsilon_tol is not None and eta_n >= epsilon_tol:
        errors.append(
            f"VACUOUS_RCPAC_MARGIN: eta_n={eta_n:.6f} >= epsilon={epsilon_tol:.4f} (forces all-expert deferral tau_hat=-inf)."
        )
    if claimed_eta_n is not None and abs(claimed_eta_n - eta_n) > 1e-3:
        errors.append(f"RCPAC margin eta_n mismatch: claimed={claimed_eta_n:.6f} vs exact={eta_n:.6f}.")

    return {
        "passed": len(errors) == 0,
        "sample_valid": sample_valid,
        "min_n_req": min_n_req,
        "eta_n": round(eta_n, 6),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 6: RCPAC Calibrated Threshold & Near-Oracle Usage Bound (arXiv:2512.03057v3 Eq. 3 & Thm 2)
# ---------------------------------------------------------------------------
def verify_rcpac_threshold_and_usage_gap(
    emp_losses_sorted: Sequence[Tuple[float, float]],
    eta_n: float,
    epsilon_tol: float,
    lam_slope: float,
    t0_range: float,
    C0_margin: float,
    beta_exp: float,
    tau_star: float,
    b_n_small: float,
    exp_g_star: float,
    claimed_tau_hat: Optional[float] = None,
    claimed_total_usage_ub: Optional[float] = None,
) -> Dict[str, Any]:
    """Verify RCPAC Eq. (3) calibrated threshold tau_hat and Theorem 2 regularity + usage upper bound."""
    errors: List[str] = []
    if not emp_losses_sorted or eta_n < 0 or epsilon_tol <= 0 or lam_slope <= 0 or t0_range <= 0:
        return {"passed": False, "errors": ["Invalid RCPAC Theorem 2 parameters."]}

    feasible = [tau for tau, r_hat in emp_losses_sorted if r_hat + eta_n <= epsilon_tol + 1e-12]
    tau_hat = max(feasible) if feasible else float("-inf")

    prereq_lhs = 2.0 * eta_n
    prereq_rhs = min(epsilon_tol, lam_slope * t0_range)
    prereq_ok = prereq_lhs <= prereq_rhs + 1e-12
    if not prereq_ok:
        errors.append(
            f"THEOREM2_PREREQ_VIOLATED: 2*eta_n={prereq_lhs:.6f} > min(eps, lam*t0)={prereq_rhs:.6f}."
        )

    max_gap = (2.0 * eta_n) / lam_slope
    if math.isinf(tau_hat):
        errors.append("ALL_EXPERT_COLLAPSE: feasible set empty -> tau_hat = -inf (no safe fast-model routing).")
        observed_gap = float("inf")
    else:
        observed_gap = tau_star - tau_hat
        if observed_gap > max_gap + 1e-9:
            errors.append(f"THRESHOLD_GAP_VIOLATED: tau_star - tau_hat={observed_gap:.6f} > 2*eta_n/lam={max_gap:.6f}.")

    excess_ub = C0_margin * (max_gap ** beta_exp) + b_n_small
    total_usage_ub = exp_g_star + excess_ub

    if claimed_tau_hat is not None:
        if math.isinf(tau_hat) and not math.isinf(claimed_tau_hat):
            errors.append(f"tau_hat mismatch: claimed finite {claimed_tau_hat} when exact tau_hat=-inf.")
        elif (not math.isinf(tau_hat)) and abs(claimed_tau_hat - tau_hat) > 1e-4:
            errors.append(f"tau_hat mismatch: claimed={claimed_tau_hat:.4f} vs exact={tau_hat:.4f}.")

    if claimed_total_usage_ub is not None and abs(claimed_total_usage_ub - total_usage_ub) > 1e-3:
        errors.append(f"Theorem 2 total expert-usage UB mismatch: claimed={claimed_total_usage_ub:.4f} vs exact={total_usage_ub:.4f}.")

    return {
        "passed": len(errors) == 0,
        "tau_hat": tau_hat,
        "prereq_ok": prereq_ok,
        "max_gap": round(max_gap, 6),
        "excess_usage_bound": round(excess_ub, 6),
        "total_usage_ub": round(total_usage_ub, 6),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Repair Hint Builder for serve.py
# ---------------------------------------------------------------------------
def build_wave119_elevator_nfpa54_rcpac_hint(findings: Any) -> str:
    txt = str(findings).lower()
    hints: List[str] = []
    if any(k in txt for k in ("elevator", "rtt", "hc5", "cibse", "8100-32", "lobby stop")):
        hints.append(
            "ELEVATOR-CIBSE-ISO8100: Use P=0.80*CC (NOT 100%), exact S=N*(1-(1-1/N)^P), H=N-sum((i/N)^P), "
            "and RTT=2*H*t_v + (S+1)*t_s + 2*P*t_p."
        )
    if any(k in txt for k in ("nfpa54", "nfpa 54", "ifgc", "gas", "psia", "psig", "propane", "cr")):
        hints.append(
            "NFPA54-GAS: Convert psig to ABSOLUTE psia=psig+14.7 in Eq. 4-2, use Cr (0.6094 NG / 1.2462 LP) not SG, "
            "divide BTU/h by HV (1000 NG / 2500 LP), and raise 19.17/18.93 to ^(1/0.381)."
        )
    if any(k in txt for k in ("rcpac", "2512.03057", "eta_n", "tau_hat", "underpowered")):
        hints.append(
            "RCPAC-2512.03057: Enforce n*delta >= 8*ln(2K/alpha), check 2*eta_n <= min(eps, lam*t0), and return tau_hat=-inf when feasible set is empty."
        )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# 12/12 Self-Test Suite (6 Nominal PASS + 6 Realistic Sabotage FAIL)
# ---------------------------------------------------------------------------
def run_wave119_selftest() -> Dict[str, Any]:
    checks: Dict[str, bool] = {}

    # 1. 12-floor office up-peak elevator traffic (P=0.80*17=13.6, RTT=146.76s, INT=36.69s, HC5%=11.58%) PASS
    r1 = verify_elevator_uppeak_traffic(
        N_floors=12, CC_rated=17.0, L_lifts=4, U_pop=960.0, d_f_m=3.6, v_m_s=2.5,
        t_f1_s=5.2, t_o_s=1.8, t_c_s=2.6, t_sd_s=0.5, t_p_s=1.2,
        claimed_RTT_s=146.76, claimed_INT_s=36.69, claimed_HC5_pct=11.58,
    )
    checks["T01_elevator_uppeak_pass"] = r1["passed"]

    # 2. Elevator sabotage: 100% CC loading (HC5%=13.00%) + omitted +1 lobby stop (RTT=138.10s) FAIL
    r2a = verify_elevator_uppeak_traffic(
        N_floors=12, CC_rated=17.0, L_lifts=4, U_pop=960.0, d_f_m=3.6, v_m_s=2.5,
        t_f1_s=5.2, t_o_s=1.8, t_c_s=2.6, t_sd_s=0.5, t_p_s=1.2,
        claimed_RTT_s=163.45, claimed_HC5_pct=13.00,
    )
    r2b = verify_elevator_uppeak_traffic(
        N_floors=12, CC_rated=17.0, L_lifts=4, U_pop=960.0, d_f_m=3.6, v_m_s=2.5,
        t_f1_s=5.2, t_o_s=1.8, t_c_s=2.6, t_sd_s=0.5, t_p_s=1.2,
        claimed_RTT_s=138.10,
    )
    checks["T02_elevator_traps_caught"] = (
        (not r2a["passed"]) and any("100%-CC-LOAD TRAP" in e for e in r2a["errors"])
        and (not r2b["passed"]) and any("OMITTED-LOBBY-STOP TRAP" in e for e in r2b["errors"])
    )

    # 3. Elevator probabilistic S & H sensitivity PASS (N=19, P=14 -> S=10.087, H=18.172)
    r3 = verify_elevator_stops_reversal_sensitivity(N_floors=19, P_passengers=14.0, claimed_S=10.087, claimed_H=18.172)
    checks["T03_elevator_sh_pass"] = r3["passed"]

    # 4. Elevator S & H sabotage: naive S=P=14.0 and H=N=19.0 FAIL
    r4 = verify_elevator_stops_reversal_sensitivity(N_floors=19, P_passengers=14.0, claimed_S=14.0, claimed_H=19.0)
    checks["T04_elevator_sh_traps_caught"] = (
        (not r4["passed"])
        and any("NAIVE-S=P TRAP" in e for e in r4["errors"])
        and any("NAIVE-H=N TRAP" in e for e in r4["errors"])
    )

    # 5. NFPA 54 low-pressure natural gas (250k BTU/h -> D_req=1.1500 in., 1-1/4" Sch40=403.43 cfh) PASS
    r5 = verify_nfpa54_low_pressure_gas(
        load_btuh=250000.0, L_eq_ft=100.0, delta_H_inwc=0.5, gas_type="natural_gas",
        pipe_ID_in=1.380, claimed_D_req_in=1.1500, claimed_Q_cap_cfh=403.43,
    )
    checks["T05_nfpa54_lp_pass"] = r5["passed"]

    # 6. NFPA 54 low-pressure sabotage: propane divided by NG HV 1000 (D=1.3326") + Cr=SG=1.50 (Q=120.69 cfh) FAIL
    r6 = verify_nfpa54_low_pressure_gas(
        load_btuh=250000.0, L_eq_ft=100.0, delta_H_inwc=0.5, gas_type="propane",
        pipe_ID_in=1.049, claimed_D_req_in=1.3326, claimed_Q_cap_cfh=120.69,
    )
    checks["T06_nfpa54_lp_traps_caught"] = (
        (not r6["passed"])
        and any("NG-HV-FOR-PROPANE TRAP" in e for e in r6["errors"])
        and any("CR-VS-SG TRAP" in e for e in r6["errors"])
    )

    # 7. NFPA 54 high-pressure 5 psig -> 3.5 psig (D_req=1.0029 in., 1" Sch40=1688.0 cfh) PASS
    r7 = verify_nfpa54_high_pressure_gas(
        Q_cfh=1500.0, L_eq_ft=200.0, P1_psig=5.0, P2_psig=3.5, gas_type="natural_gas",
        pipe_ID_in=1.049, claimed_D_req_in=1.0029, claimed_Q_cap_cfh=1688.0,
    )
    checks["T07_nfpa54_hp_pass"] = r7["passed"]

    # 8. NFPA 54 high-pressure sabotage: psig instead of psia (D=1.3645 in., Q=752.2 cfh) FAIL
    r8 = verify_nfpa54_high_pressure_gas(
        Q_cfh=1500.0, L_eq_ft=200.0, P1_psig=5.0, P2_psig=3.5, gas_type="natural_gas",
        pipe_ID_in=1.049, claimed_D_req_in=1.3645, claimed_Q_cap_cfh=752.2,
    )
    checks["T08_nfpa54_psia_trap_caught"] = (not r8["passed"]) and any("PSIG-VS-PSIA TRAP" in e for e in r8["errors"])

    # 9. RCPAC Eq. (6) sample floor & margin PASS (n=18000, delta=0.10, K=5, alpha=0.05 -> eta_n=0.093659 < 0.10)
    r9 = verify_rcpac_sample_and_margin(
        n_cal=18000, delta_mass=0.10, K_sets=5, alpha=0.05, a_L=0, epsilon_tol=0.10, claimed_eta_n=0.093659,
    )
    checks["T09_rcpac_eq6_pass"] = r9["passed"]

    # 10. RCPAC Eq. (6) sabotage: under-powered subgroup calibration (n=400, K=7 -> 40 < 45.08) FAIL
    r10 = verify_rcpac_sample_and_margin(
        n_cal=400, delta_mass=0.10, K_sets=7, alpha=0.05, a_L=0, epsilon_tol=0.10,
    )
    checks["T10_rcpac_underpowered_caught"] = (not r10["passed"]) and any("UNDERPOWERED_SUBGROUP_CALIBRATION" in e for e in r10["errors"])

    # 11. RCPAC Eq. (3) & Theorem 2 PASS (tau_hat=0.7, total_usage_ub=0.392)
    r11 = verify_rcpac_threshold_and_usage_gap(
        emp_losses_sorted=[(0.3, 0.01), (0.5, 0.03), (0.7, 0.08), (0.9, 0.14)],
        eta_n=0.015, epsilon_tol=0.10, lam_slope=0.50, t0_range=0.20,
        C0_margin=1.2, beta_exp=1.0, tau_star=0.72, b_n_small=0.02, exp_g_star=0.30,
        claimed_tau_hat=0.7, claimed_total_usage_ub=0.392,
    )
    checks["T11_rcpac_thm2_pass"] = r11["passed"]

    # 12. RCPAC Theorem 2 sabotage: 2*eta_n=0.12 > min(eps, lam*t0)=0.10 FAIL
    r12 = verify_rcpac_threshold_and_usage_gap(
        emp_losses_sorted=[(0.3, 0.01), (0.5, 0.03), (0.7, 0.08), (0.9, 0.14)],
        eta_n=0.06, epsilon_tol=0.10, lam_slope=0.50, t0_range=0.20,
        C0_margin=1.2, beta_exp=1.0, tau_star=0.72, b_n_small=0.02, exp_g_star=0.30,
        claimed_tau_hat=0.5,
    )
    checks["T12_rcpac_thm2_prereq_caught"] = (not r12["passed"]) and any("THEOREM2_PREREQ_VIOLATED" in e for e in r12["errors"])

    passed_count = sum(1 for v in checks.values() if v)
    return {
        "wave": 119,
        "version": "v10.106",
        "passed": passed_count == len(checks),
        "passed_count": passed_count,
        "total": len(checks),
        "checks": checks,
    }


if __name__ == "__main__":
    import json
    res = run_wave119_selftest()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["passed"] else 1)
