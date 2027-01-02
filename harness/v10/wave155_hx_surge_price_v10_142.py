"""
APEX-HERMES v10.142 (Wave 155) — Deterministic Physical & Token-Budget Guards
==============================================================================
Pure Python 3 stdlib module implementing six zero-dependency deterministic
verification guards derived from verified non-Kaggle authoritative sources:

1. heat_exchanger_lmtd_tema_guard
   - Counterflow LMTD (exact equal-dT limit), TEMA 1-shell / 2n-tube-pass
     correction factor F(P, R) (Bowman-Mueller-Nagle 1940, exact R=1 limit),
     F < 0.75 thermal-cross warning, and required heat-transfer area A_req,
     catching omitted F (-7.70%) and AMTD-for-LMTD traps.

2. heat_exchanger_epsilon_ntu_guard
   - Effectiveness-NTU rating (Incropera/MIT AHTT/NPTEL) for counterflow
     (exact C_r=1 limit), parallel-flow, and 1-shell/2n-tube-pass TEMA,
     computing Q_actual, T_h_out, T_c_out, exact First-Law energy balance,
     and catching C_min/C_max swap (C_r > 1) & parallel-on-counterflow traps.

3. water_hammer_joukowsky_guard
   - Korteweg-Wylie-Streeter elastic pipe wave celerity a, critical closure
     time T_c = 2*L/a, and Joukowsky rapid-closure surge dP = rho*a*dV,
     dH = a*dV/g, catching rigid-pipe a0 (+32.50%) and missing factor-2 T_c.

4. water_hammer_slow_cavitation_guard
   - Slow valve closure (t_close > T_c) via Michaud & Allievi N-parameter
     formulas plus absolute-pressure cavitation / column-separation guard
     (clamping unphysical P_min_abs < P_vapor), catching Joukowsky-on-slow
     overestimates (2.79x-6.51x) and negative absolute pressure traps.

5. price_boltzmann_vote_guard
   - PRICE unified Boltzmann-weighted vote (Wang, Zhu & Hu 2026,
     arXiv:2612.23018, Def. 2.1 / Thm. 1): W_tau(a, n) = sum exp(tau*phi_i),
     identifiability margin delta_tau*, catching fixed-tau cross-over traps.

6. price_entropic_stopping_guard
   - PRICE online sequential stopping rule (arXiv:2612.23018, Eqs. 9, 26, 27):
     entropic-risk Markov tail bound, marginal gain vs dual-priced MGF cost,
     and overflow-safe multiplicative dual-price update lambda_{t+1} to keep
     Gemini 4 Neon token spend Pareto-optimal.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. Heat Exchanger Counterflow LMTD & TEMA 1-Shell / 2n-Tube-Pass F Guard
# ---------------------------------------------------------------------------

def heat_exchanger_lmtd_tema_guard(
    t_h_in: float,
    t_h_out: float,
    t_c_in: float,
    t_c_out: float,
    q_watts: float,
    u_w_m2k: float,
    arrangement: str = "tema_1_2n",
    claimed_area_m2: Optional[float] = None,
    claimed_f: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Exact Counterflow LMTD and TEMA 1-shell / 2n-tube-pass correction factor F(P, R).
    arrangement: 'tema_1_2n', 'counterflow', or 'parallel'.
    """
    if q_watts <= 0.0 or u_w_m2k <= 0.0:
        raise ValueError("q_watts and u_w_m2k must be > 0")
    if t_h_in <= t_h_out or t_c_out <= t_c_in:
        raise ValueError("Require t_h_in > t_h_out and t_c_out > t_c_in for sensible heat transfer")

    arr = arrangement.lower()
    if arr not in ("tema_1_2n", "counterflow", "parallel"):
        raise ValueError("arrangement must be 'tema_1_2n', 'counterflow', or 'parallel'")

    if arr == "parallel":
        dt1 = t_h_in - t_c_in
        dt2 = t_h_out - t_c_out
    else:
        dt1 = t_h_in - t_c_out
        dt2 = t_h_out - t_c_in

    if dt1 <= 0.0 or dt2 <= 0.0:
        raise ValueError(f"Second-Law violation: non-positive terminal dT (dt1={dt1}, dt2={dt2})")

    if abs(dt1 - dt2) <= 1e-12 * max(dt1, dt2):
        dt_lm = dt1
    else:
        dt_lm = (dt1 - dt2) / math.log(dt1 / dt2)

    dt_am_trap = 0.5 * (dt1 + dt2)
    p_param = (t_c_out - t_c_in) / (t_h_in - t_c_in)
    r_param = (t_h_in - t_h_out) / (t_c_out - t_c_in)

    warnings: List[str] = []
    if arr == "tema_1_2n":
        s_val = math.sqrt(r_param * r_param + 1.0)
        b_val = (2.0 / p_param) - 1.0 - r_param
        if b_val <= s_val:
            raise ValueError("Infeasible 1-shell/2n-tube-pass operating point (B <= S; severe temperature cross)")
        log_denom = math.log((b_val + s_val) / (b_val - s_val))
        if abs(r_param - 1.0) <= 1e-9:
            f_factor = (math.sqrt(2.0) * p_param) / ((1.0 - p_param) * log_denom)
        else:
            if (1.0 - p_param) <= 0.0 or (1.0 - p_param * r_param) <= 0.0:
                raise ValueError("Invalid (P, R) domain for TEMA F-factor")
            f_factor = (s_val / (r_param - 1.0)) * math.log((1.0 - p_param) / (1.0 - p_param * r_param)) / log_denom
        if f_factor < 0.75:
            warnings.append(f"TEMA_F_BELOW_0_75_IMPRACTICAL_ADD_SHELL_PASSES(F={f_factor:.4f})")
    else:
        f_factor = 1.0

    area_req = q_watts / (u_w_m2k * f_factor * dt_lm)
    area_no_f_trap = q_watts / (u_w_m2k * dt_lm)
    area_amtd_trap = q_watts / (u_w_m2k * f_factor * dt_am_trap)

    passed = True
    rel_err_area: Optional[float] = None
    if claimed_area_m2 is not None:
        rel_err_area = abs(claimed_area_m2 - area_req) / max(area_req, 1e-15)
        if rel_err_area > rel_tol:
            passed = False
            warnings.append(
                f"CLAIMED_AREA_MISMATCH(claimed={claimed_area_m2:.4f},true={area_req:.4f},rel_err={rel_err_area:.4%})"
            )
            if arr == "tema_1_2n" and abs(claimed_area_m2 - area_no_f_trap) / area_no_f_trap <= 0.015:
                warnings.append("TRAP_OMITTED_TEMA_F_FACTOR")
            if abs(claimed_area_m2 - area_amtd_trap) / area_amtd_trap <= 0.015:
                warnings.append("TRAP_USED_AMTD_INSTEAD_OF_LMTD")

    if claimed_f is not None and abs(claimed_f - f_factor) / max(f_factor, 1e-15) > rel_tol:
        passed = False
        warnings.append(f"CLAIMED_F_MISMATCH(claimed={claimed_f:.4f},true={f_factor:.4f})")

    return {
        "guard": "heat_exchanger_lmtd_tema_guard",
        "pass": passed,
        "arrangement": arr,
        "dt1_k": round(dt1, 4),
        "dt2_k": round(dt2, 4),
        "dt_lm_k": round(dt_lm, 6),
        "p_param": round(p_param, 6),
        "r_param": round(r_param, 6),
        "f_factor": round(f_factor, 6),
        "f_acceptable": f_factor >= 0.75,
        "area_req_m2": round(area_req, 6),
        "area_no_f_trap_m2": round(area_no_f_trap, 6),
        "rel_err_area": round(rel_err_area, 6) if rel_err_area is not None else None,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 2. Heat Exchanger Effectiveness-NTU (epsilon-NTU) Guard
# ---------------------------------------------------------------------------

def _epsilon_formula(ntu: float, cr: float, arrangement: str) -> float:
    if cr == 0.0:
        return 1.0 - math.exp(-ntu)
    if arrangement == "parallel":
        return (1.0 - math.exp(-ntu * (1.0 + cr))) / (1.0 + cr)
    if arrangement == "counterflow":
        if abs(cr - 1.0) <= 1e-9:
            return ntu / (1.0 + ntu)
        e_term = math.exp(-ntu * (1.0 - cr))
        return (1.0 - e_term) / (1.0 - cr * e_term)
    if arrangement == "tema_1_2n":
        s = math.sqrt(1.0 + cr * cr)
        gamma = ntu * s
        e_g = math.exp(-gamma)
        return 2.0 / (1.0 + cr + s * (1.0 + e_g) / (1.0 - e_g))
    raise ValueError(f"Unsupported arrangement: {arrangement}")


def heat_exchanger_epsilon_ntu_guard(
    c_h_w_k: float,
    c_c_w_k: float,
    t_h_in: float,
    t_c_in: float,
    u_w_m2k: float,
    area_m2: float,
    arrangement: str = "tema_1_2n",
    claimed_q_watts: Optional[float] = None,
    claimed_cr: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Exact epsilon-NTU heat exchanger rating guard with First-Law energy balance check.
    """
    if c_h_w_k <= 0.0 or c_c_w_k <= 0.0 or u_w_m2k <= 0.0 or area_m2 <= 0.0:
        raise ValueError("c_h_w_k, c_c_w_k, u_w_m2k, area_m2 must be > 0")
    if t_h_in <= t_c_in:
        raise ValueError("Require t_h_in > t_c_in")

    arr = arrangement.lower()
    if arr not in ("tema_1_2n", "counterflow", "parallel"):
        raise ValueError("arrangement must be 'tema_1_2n', 'counterflow', or 'parallel'")

    c_min = min(c_h_w_k, c_c_w_k)
    c_max = max(c_h_w_k, c_c_w_k)
    cr = c_min / c_max
    ntu = (u_w_m2k * area_m2) / c_min

    eps = _epsilon_formula(ntu, cr, arr)
    q_max = c_min * (t_h_in - t_c_in)
    q_actual = eps * q_max
    t_h_out = t_h_in - q_actual / c_h_w_k
    t_c_out = t_c_in + q_actual / c_c_w_k

    # Cross-check energy balance
    q_h = c_h_w_k * (t_h_in - t_h_out)
    q_c = c_c_w_k * (t_c_out - t_c_in)
    balance_err = max(abs(q_h - q_actual), abs(q_c - q_actual))

    q_parallel_trap = _epsilon_formula(ntu, cr, "parallel") * q_max

    warnings: List[str] = []
    passed = True
    rel_err_q: Optional[float] = None

    if claimed_cr is not None and (claimed_cr > 1.0 + 1e-6 or abs(claimed_cr - cr) > 0.02):
        passed = False
        warnings.append(f"CLAIMED_CR_INVALID(claimed={claimed_cr:.4f},true={cr:.4f})")
        if claimed_cr > 1.0:
            warnings.append("TRAP_SWAPPED_C_MIN_AND_C_MAX")

    if claimed_q_watts is not None:
        rel_err_q = abs(claimed_q_watts - q_actual) / max(q_actual, 1e-15)
        if rel_err_q > rel_tol:
            passed = False
            warnings.append(
                f"CLAIMED_Q_MISMATCH(claimed={claimed_q_watts:.2f},true={q_actual:.2f},rel_err={rel_err_q:.4%})"
            )
            if arr == "counterflow" and abs(claimed_q_watts - q_parallel_trap) / q_parallel_trap <= 0.015:
                warnings.append("TRAP_USED_PARALLEL_FORMULA_ON_COUNTERFLOW")

    return {
        "guard": "heat_exchanger_epsilon_ntu_guard",
        "pass": passed,
        "arrangement": arr,
        "c_min_w_k": round(c_min, 4),
        "c_max_w_k": round(c_max, 4),
        "c_r": round(cr, 6),
        "ntu": round(ntu, 6),
        "epsilon": round(eps, 6),
        "q_max_w": round(q_max, 4),
        "q_actual_w": round(q_actual, 4),
        "t_h_out": round(t_h_out, 6),
        "t_c_out": round(t_c_out, 6),
        "energy_balance_err_w": balance_err,
        "rel_err_q": round(rel_err_q, 6) if rel_err_q is not None else None,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 3. Water Hammer Joukowsky & Elastic Pipe Wave Speed Guard (AWWA M11 / W&S)
# ---------------------------------------------------------------------------

def water_hammer_joukowsky_guard(
    k_fluid_pa: float,
    rho_kg_m3: float,
    e_pipe_pa: float,
    diameter_m: float,
    wall_thickness_m: float,
    length_m: float,
    delta_v_m_s: float,
    p0_gauge_pa: float,
    t_close_s: float,
    nu: float = 0.30,
    restraint: str = "anchored_throughout",
    g: float = 9.80665,
    claimed_dp_pa: Optional[float] = None,
    claimed_tc_s: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Korteweg-Wylie-Streeter thin-walled elastic pipe wave speed a, critical
    closure time T_c = 2*L/a, and Joukowsky rapid-closure surge dP, dH, P_max.
    """
    if min(k_fluid_pa, rho_kg_m3, e_pipe_pa, diameter_m, wall_thickness_m, length_m, delta_v_m_s) <= 0.0:
        raise ValueError("Physical pipe/fluid parameters and delta_v_m_s must be > 0")
    if t_close_s < 0.0 or not (0.0 <= nu < 0.5):
        raise ValueError("t_close_s must be >= 0 and nu in [0, 0.5)")

    rest_map = {
        "anchored_throughout": 1.0 - nu * nu,
        "anchored_upstream": 1.0 - 0.5 * nu,
        "expansion_joints": 1.0,
    }
    if restraint not in rest_map:
        raise ValueError(f"restraint must be one of {list(rest_map.keys())}")
    c1 = rest_map[restraint]

    a0 = math.sqrt(k_fluid_pa / rho_kg_m3)
    elastic_term = (k_fluid_pa / e_pipe_pa) * (diameter_m / wall_thickness_m) * c1
    a_elastic = a0 / math.sqrt(1.0 + elastic_term)
    tc_s = (2.0 * length_m) / a_elastic
    is_rapid = t_close_s <= tc_s

    dp_jouk_pa = rho_kg_m3 * a_elastic * delta_v_m_s
    dh_jouk_m = (a_elastic * delta_v_m_s) / g
    p_max_gauge_pa = p0_gauge_pa + dp_jouk_pa
    dp_rigid_trap_pa = rho_kg_m3 * a0 * delta_v_m_s

    warnings: List[str] = []
    if not is_rapid:
        warnings.append("CLOSURE_IS_SLOW_USE_SLOW_CLOSURE_GUARD")

    passed = True
    rel_err_dp: Optional[float] = None
    if claimed_dp_pa is not None:
        rel_err_dp = abs(claimed_dp_pa - dp_jouk_pa) / max(dp_jouk_pa, 1e-15)
        if rel_err_dp > rel_tol:
            passed = False
            warnings.append(
                f"CLAIMED_DP_MISMATCH(claimed={claimed_dp_pa:.2f},true={dp_jouk_pa:.2f},rel_err={rel_err_dp:.4%})"
            )
            if abs(claimed_dp_pa - dp_rigid_trap_pa) / dp_rigid_trap_pa <= 0.02:
                warnings.append("TRAP_USED_RIGID_PIPE_WAVE_SPEED_A0")

    if claimed_tc_s is not None:
        rel_err_tc = abs(claimed_tc_s - tc_s) / max(tc_s, 1e-15)
        if rel_err_tc > rel_tol:
            passed = False
            warnings.append(f"CLAIMED_TC_MISMATCH(claimed={claimed_tc_s:.4f},true={tc_s:.4f})")
            if abs(claimed_tc_s - 0.5 * tc_s) / (0.5 * tc_s) <= 0.02:
                warnings.append("TRAP_MISSING_FACTOR_2_IN_TC_2L_OVER_A")

    return {
        "guard": "water_hammer_joukowsky_guard",
        "pass": passed,
        "restraint": restraint,
        "c1": round(c1, 4),
        "a0_rigid_m_s": round(a0, 4),
        "a_elastic_m_s": round(a_elastic, 4),
        "tc_s": round(tc_s, 4),
        "is_rapid_closure": is_rapid,
        "dp_joukowsky_pa": round(dp_jouk_pa, 2),
        "dp_joukowsky_kpa": round(dp_jouk_pa / 1e3, 3),
        "dh_joukowsky_m": round(dh_jouk_m, 3),
        "p_max_gauge_kpa": round(p_max_gauge_pa / 1e3, 3),
        "rel_err_dp": round(rel_err_dp, 6) if rel_err_dp is not None else None,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 4. Water Hammer Slow Closure (Michaud/Allievi) & Cavitation Guard
# ---------------------------------------------------------------------------

def water_hammer_slow_cavitation_guard(
    a_elastic_m_s: float,
    rho_kg_m3: float,
    length_m: float,
    delta_v_m_s: float,
    p0_gauge_pa: float,
    t_close_s: float,
    p_atm_pa: float = 101325.0,
    p_vapor_abs_pa: float = 2339.3,
    g: float = 9.81,
    claimed_dp_pa: Optional[float] = None,
    claimed_p_min_abs_pa: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Slow vs rapid closure surge evaluation (Michaud + Allievi N-parameter) and
    absolute-pressure cavitation / column-separation check.
    """
    if min(a_elastic_m_s, rho_kg_m3, length_m, delta_v_m_s, t_close_s) <= 0.0:
        raise ValueError("a_elastic_m_s, rho_kg_m3, length_m, delta_v_m_s, t_close_s must be > 0")

    tc_s = (2.0 * length_m) / a_elastic_m_s
    is_slow = t_close_s > tc_s
    dp_jouk_pa = rho_kg_m3 * a_elastic_m_s * delta_v_m_s
    dh_jouk_m = (a_elastic_m_s * delta_v_m_s) / g

    dh_michaud_m = (2.0 * length_m * delta_v_m_s) / (g * t_close_s)
    dp_michaud_pa = rho_kg_m3 * g * dh_michaud_m

    h0_gauge_m = max(p0_gauge_pa / (rho_kg_m3 * g), 1e-6)
    n_allievi = ((length_m * delta_v_m_s) / (g * h0_gauge_m * t_close_s)) ** 2
    dh_allievi_m = h0_gauge_m * (0.5 * n_allievi + math.sqrt(0.25 * n_allievi * n_allievi + n_allievi))
    dp_allievi_pa = rho_kg_m3 * g * dh_allievi_m

    dp_effective_pa = dp_michaud_pa if is_slow else dp_jouk_pa
    dh_effective_m = dh_michaud_m if is_slow else dh_jouk_m

    p0_abs_pa = p0_gauge_pa + p_atm_pa
    p_min_unclamped_abs_pa = p0_abs_pa - dp_effective_pa
    cavitation_risk = p_min_unclamped_abs_pa <= p_vapor_abs_pa
    p_min_physical_abs_pa = max(p_min_unclamped_abs_pa, p_vapor_abs_pa)

    warnings: List[str] = []
    if cavitation_risk:
        warnings.append("COLUMN_SEPARATION_CAVITATION_RISK_P_CLAMPED_AT_PVAPOR")

    passed = True
    rel_err_dp: Optional[float] = None
    if claimed_dp_pa is not None:
        rel_err_dp = abs(claimed_dp_pa - dp_effective_pa) / max(dp_effective_pa, 1e-15)
        if rel_err_dp > rel_tol:
            passed = False
            warnings.append(
                f"CLAIMED_DP_MISMATCH(claimed={claimed_dp_pa:.2f},true={dp_effective_pa:.2f},rel_err={rel_err_dp:.4%})"
            )
            if is_slow and abs(claimed_dp_pa - dp_jouk_pa) / dp_jouk_pa <= 0.02:
                warnings.append("TRAP_APPLIED_JOUKOWSKY_TO_SLOW_CLOSURE")

    if claimed_p_min_abs_pa is not None and claimed_p_min_abs_pa < 0.0:
        passed = False
        warnings.append("TRAP_UNPHYSICAL_NEGATIVE_ABSOLUTE_PRESSURE")

    return {
        "guard": "water_hammer_slow_cavitation_guard",
        "pass": passed,
        "regime": "SLOW" if is_slow else "RAPID",
        "tc_s": round(tc_s, 4),
        "dp_effective_kpa": round(dp_effective_pa / 1e3, 3),
        "dh_effective_m": round(dh_effective_m, 3),
        "dp_allievi_kpa": round(dp_allievi_pa / 1e3, 3),
        "dh_allievi_m": round(dh_allievi_m, 3),
        "n_allievi": round(n_allievi, 4),
        "p_min_unclamped_abs_kpa": round(p_min_unclamped_abs_pa / 1e3, 3),
        "p_min_physical_abs_kpa": round(p_min_physical_abs_pa / 1e3, 4),
        "cavitation_risk": cavitation_risk,
        "rel_err_dp": round(rel_err_dp, 6) if rel_err_dp is not None else None,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 5. PRICE Unified Boltzmann-Weighted Vote Guard (Wang et al., arXiv:2612.23018)
# ---------------------------------------------------------------------------

def price_boltzmann_vote_guard(
    rollouts: Sequence[Tuple[str, float]],
    tau: float,
    claimed_winner: Optional[str] = None,
) -> Dict[str, Any]:
    """
    PRICE Boltzmann-weighted vote (arXiv:2612.23018, Def. 2.1, Eqs. 1-2):
      W_tau(a, n) = sum_{i=1}^n exp(tau * phi_i) * 1{a_i == a}.
    Also evaluates tau=0 (Self-Consistency) to flag fixed-tau disagreements.
    """
    if not rollouts:
        raise ValueError("rollouts must be non-empty sequence of (answer, phi)")
    if tau < 0.0:
        raise ValueError("tau must be >= 0")

    weights: Dict[str, float] = {}
    sc_counts: Dict[str, int] = {}
    for ans, phi in rollouts:
        z = min(tau * phi, 700.0)
        weights[ans] = weights.get(ans, 0.0) + math.exp(z)
        sc_counts[ans] = sc_counts.get(ans, 0) + 1

    sorted_w = sorted(weights.items(), key=lambda kv: (-kv[1], kv[0]))
    winner, w_top = sorted_w[0]
    w_second = sorted_w[1][1] if len(sorted_w) > 1 else 0.0
    margin = w_top - w_second

    sc_winner = sorted(sc_counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    sc_disagrees = sc_winner != winner

    warnings: List[str] = []
    if sc_disagrees:
        warnings.append(f"TAU_SENSITIVE_DISAGREEMENT(sc={sc_winner},boltzmann_tau_{tau}={winner})")

    passed = True
    if claimed_winner is not None and claimed_winner != winner:
        passed = False
        warnings.append(f"CLAIMED_WINNER_MISMATCH(claimed={claimed_winner},true={winner})")
        if claimed_winner == sc_winner and tau > 0.0:
            warnings.append("TRAP_FIXED_TAU_ZERO_SC_MISSED_HIGH_CONFIDENCE_MINORITY")

    return {
        "guard": "price_boltzmann_vote_guard",
        "pass": passed,
        "tau": tau,
        "winner": winner,
        "sc_winner_tau0": sc_winner,
        "sc_disagrees": sc_disagrees,
        "margin": round(margin, 6),
        "weights": {k: round(v, 6) for k, v in weights.items()},
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 6. PRICE Entropic-Risk Sequential Stopping & Dual-Price Update Guard
#    (Wang, Zhu & Hu 2026, arXiv:2612.23018, Eqs. 9, 26, 27)
# ---------------------------------------------------------------------------

def price_entropic_stopping_guard(
    v_current: float,
    v_lookahead: Sequence[float],
    l_n_tokens: float,
    budget_b_tokens: float,
    m_hat_mgf: float,
    lambda_dual: float,
    gamma: float = math.log(20.0) / 1024.0,
    eta_t: float = 0.10,
    claimed_action: Optional[str] = None,
) -> Dict[str, Any]:
    """
    PRICE-deployed online sequential stopping rule (Eq. 26) & dual-price update
    (Eq. 27) under an entropic-risk token budget (Eq. 9).
    Uses exponent clamping (<= 700.0) to stay IEEE-754 overflow-safe.
    """
    if not v_lookahead:
        raise ValueError("v_lookahead must contain at least 1 future accuracy estimate")
    if l_n_tokens < 0.0 or budget_b_tokens <= 0.0 or m_hat_mgf <= 1.0 or lambda_dual < 0.0 or gamma <= 0.0:
        raise ValueError("Invalid budget/MGF/dual parameters")

    lhs_max_gain = max(
        (v_fut - v_current) / float(j + 1) for j, v_fut in enumerate(v_lookahead)
    )
    rhs_cost = lambda_dual * math.exp(min(gamma * l_n_tokens, 700.0)) * (m_hat_mgf - 1.0)
    should_stop = lhs_max_gain <= rhs_cost
    action = "STOP" if should_stop else "CONTINUE"

    # Eq. (9) Markov tail bound for current overshoot t = max(L_n - b, 0)
    overshoot = max(l_n_tokens - budget_b_tokens, 0.0)
    tail_bound_prob = math.exp(-gamma * overshoot) if overshoot > 0.0 else 1.0

    # Eq. (27) multiplicative dual-price update if query stops at L_n
    exp_arg = min(gamma * (l_n_tokens - budget_b_tokens), 700.0)
    grad_excess = math.exp(exp_arg) - 1.0
    lambda_next = lambda_dual * math.exp(max(min(eta_t * grad_excess, 50.0), -50.0))
    price_multiplier = lambda_next / lambda_dual if lambda_dual > 0.0 else 1.0

    warnings: List[str] = []
    if overshoot > 0.0:
        warnings.append(f"ENTROPIC_BUDGET_OVERSHOOT(excess={overshoot:.1f},tail_prob_le={tail_bound_prob:.4f})")

    passed = True
    if claimed_action is not None and claimed_action.upper() != action:
        passed = False
        warnings.append(f"CLAIMED_ACTION_MISMATCH(claimed={claimed_action.upper()},true={action})")
        if action == "STOP" and claimed_action.upper() == "CONTINUE":
            warnings.append("TRAP_RUNAWAY_TOKEN_SPEND_IGNORED_ENTROPIC_STOP")

    return {
        "guard": "price_entropic_stopping_guard",
        "pass": passed,
        "action": action,
        "should_stop": should_stop,
        "lhs_max_gain": round(lhs_max_gain, 6),
        "rhs_dual_cost": round(rhs_cost, 6),
        "overshoot_tokens": round(overshoot, 2),
        "markov_tail_bound": round(tail_bound_prob, 6),
        "lambda_next": lambda_next,
        "price_multiplier": round(price_multiplier, 4),
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Unified Wave 155 Dispatcher
# ---------------------------------------------------------------------------

def run_wave155_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch one or more Wave 155 guards by key."""
    results: Dict[str, Any] = {}
    if "hx_lmtd_tema" in payload:
        results["hx_lmtd_tema"] = heat_exchanger_lmtd_tema_guard(**payload["hx_lmtd_tema"])
    if "hx_epsilon_ntu" in payload:
        results["hx_epsilon_ntu"] = heat_exchanger_epsilon_ntu_guard(**payload["hx_epsilon_ntu"])
    if "water_hammer_joukowsky" in payload:
        results["water_hammer_joukowsky"] = water_hammer_joukowsky_guard(**payload["water_hammer_joukowsky"])
    if "water_hammer_slow_cav" in payload:
        results["water_hammer_slow_cav"] = water_hammer_slow_cavitation_guard(
            **payload["water_hammer_slow_cav"]
        )
    if "price_vote" in payload:
        results["price_vote"] = price_boltzmann_vote_guard(**payload["price_vote"])
    if "price_stop" in payload:
        results["price_stop"] = price_entropic_stopping_guard(**payload["price_stop"])
    all_pass = all(v.get("pass", False) for v in results.values()) if results else True
    return {"wave": "155", "version": "v10.142", "all_pass": all_pass, "results": results}


# ---------------------------------------------------------------------------
# Self-Test Suite (12 Deterministic Unit Tests)
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    passed = 0
    total = 12

    # T1: TEMA 1-2n oil cooler exact benchmark (LMTD + F + Area)
    r1 = heat_exchanger_lmtd_tema_guard(
        t_h_in=150.0, t_h_out=90.0, t_c_in=25.0, t_c_out=65.0,
        q_watts=252000.0, u_w_m2k=450.0, arrangement="tema_1_2n",
        claimed_area_m2=8.137730, claimed_f=0.923033,
    )
    assert r1["pass"] and r1["f_acceptable"]
    assert abs(r1["dt_lm_k"] - 74.553429) < 1e-4 and abs(r1["f_factor"] - 0.923033) < 1e-4
    passed += 1

    # T2: TEMA traps — omitted F (-7.70%) & thermal-cross F < 0.75 warning + R=1 limit
    r2_trap = heat_exchanger_lmtd_tema_guard(
        t_h_in=150.0, t_h_out=90.0, t_c_in=25.0, t_c_out=65.0,
        q_watts=252000.0, u_w_m2k=450.0, arrangement="tema_1_2n",
        claimed_area_m2=7.511392,
    )
    r2_lowf = heat_exchanger_lmtd_tema_guard(
        t_h_in=150.0, t_h_out=80.0, t_c_in=25.0, t_c_out=88.0,
        q_watts=252000.0, u_w_m2k=450.0, arrangement="tema_1_2n",
    )
    r2_r1 = heat_exchanger_lmtd_tema_guard(
        t_h_in=125.0, t_h_out=85.0, t_c_in=25.0, t_c_out=65.0,
        q_watts=100000.0, u_w_m2k=450.0, arrangement="tema_1_2n",
    )
    assert (not r2_trap["pass"]) and ("TRAP_OMITTED_TEMA_F_FACTOR" in r2_trap["warnings"])
    assert (not r2_lowf["f_acceptable"]) and abs(r2_lowf["f_factor"] - 0.724436) < 1e-4
    assert abs(r2_r1["f_factor"] - 0.920937) < 1e-4
    passed += 1

    # T3: epsilon-NTU rating exact benchmark (1-2n TEMA + exact energy balance)
    r3 = heat_exchanger_epsilon_ntu_guard(
        c_h_w_k=6285.0, c_c_w_k=8360.0, t_h_in=95.0, t_c_in=20.0,
        u_w_m2k=900.0, area_m2=10.0, arrangement="tema_1_2n",
        claimed_q_watts=269092.12,
    )
    assert r3["pass"] and abs(r3["epsilon"] - 0.570866) < 1e-4
    assert abs(r3["t_h_out"] - 52.185025) < 1e-4 and r3["energy_balance_err_w"] < 1e-8
    passed += 1

    # T4: epsilon-NTU traps — parallel formula on counterflow (-17.07%) & C_r > 1 swap + C_r=1 limit
    r4_par = heat_exchanger_epsilon_ntu_guard(
        c_h_w_k=6285.0, c_c_w_k=8360.0, t_h_in=95.0, t_c_in=20.0,
        u_w_m2k=900.0, area_m2=10.0, arrangement="counterflow",
        claimed_q_watts=247181.0,
    )
    r4_cr = heat_exchanger_epsilon_ntu_guard(
        c_h_w_k=6285.0, c_c_w_k=8360.0, t_h_in=95.0, t_c_in=20.0,
        u_w_m2k=900.0, area_m2=10.0, arrangement="counterflow",
        claimed_cr=1.330151,
    )
    r4_eq = heat_exchanger_epsilon_ntu_guard(
        c_h_w_k=6285.0, c_c_w_k=6285.0, t_h_in=95.0, t_c_in=20.0,
        u_w_m2k=900.0, area_m2=10.0, arrangement="counterflow",
    )
    assert (not r4_par["pass"]) and ("TRAP_USED_PARALLEL_FORMULA_ON_COUNTERFLOW" in r4_par["warnings"])
    assert (not r4_cr["pass"]) and ("TRAP_SWAPPED_C_MIN_AND_C_MAX" in r4_cr["warnings"])
    assert abs(r4_eq["epsilon"] - 0.588813) < 1e-4
    passed += 1

    # T5: Water hammer BM1 rapid closure in DN800 steel main (exact benchmark)
    r5 = water_hammer_joukowsky_guard(
        k_fluid_pa=2.18e9, rho_kg_m3=998.0, e_pipe_pa=210e9,
        diameter_m=0.800, wall_thickness_m=0.010, length_m=1200.0,
        delta_v_m_s=1.50, p0_gauge_pa=400000.0, t_close_s=1.50,
        claimed_dp_pa=1669765.56, claimed_tc_s=2.1517,
    )
    assert r5["pass"] and r5["is_rapid_closure"]
    assert abs(r5["a_elastic_m_s"] - 1115.41) < 0.05 and abs(r5["dh_joukowsky_m"] - 170.61) < 0.05
    passed += 1

    # T6: Water hammer traps — rigid pipe a0 (+32.50%) & missing factor 2 in Tc (-50%)
    r6 = water_hammer_joukowsky_guard(
        k_fluid_pa=2.18e9, rho_kg_m3=998.0, e_pipe_pa=210e9,
        diameter_m=0.800, wall_thickness_m=0.010, length_m=1200.0,
        delta_v_m_s=1.50, p0_gauge_pa=400000.0, t_close_s=1.50,
        claimed_dp_pa=2212510.0, claimed_tc_s=1.0758,
    )
    assert (not r6["pass"])
    assert "TRAP_USED_RIGID_PIPE_WAVE_SPEED_A0" in r6["warnings"]
    assert "TRAP_MISSING_FACTOR_2_IN_TC_2L_OVER_A" in r6["warnings"]
    passed += 1

    # T7: Water hammer BM2 slow closure (35 s, no cavitation) & Michaud exact check
    r7 = water_hammer_slow_cavitation_guard(
        a_elastic_m_s=1115.41, rho_kg_m3=998.0, length_m=3000.0,
        delta_v_m_s=2.00, p0_gauge_pa=300000.0, t_close_s=35.0,
        claimed_dp_pa=342171.43,
    )
    assert r7["pass"] and r7["regime"] == "SLOW" and (not r7["cavitation_risk"])
    assert abs(r7["p_min_physical_abs_kpa"] - 59.1536) < 0.05
    passed += 1

    # T8: Water hammer slow-closure traps — Joukowsky on slow (15 s) & negative absolute pressure
    r8 = water_hammer_slow_cavitation_guard(
        a_elastic_m_s=1115.41, rho_kg_m3=998.0, length_m=3000.0,
        delta_v_m_s=2.00, p0_gauge_pa=300000.0, t_close_s=15.0,
        claimed_dp_pa=2226350.0, claimed_p_min_abs_pa=-397070.0,
    )
    assert (not r8["pass"]) and r8["cavitation_risk"]
    assert "TRAP_APPLIED_JOUKOWSKY_TO_SLOW_CLOSURE" in r8["warnings"]
    assert "TRAP_UNPHYSICAL_NEGATIVE_ABSOLUTE_PRESSURE" in r8["warnings"]
    passed += 1

    # T9: PRICE Boltzmann vote PASS + fixed tau=0 SC failure trap (arXiv:2612.23018)
    rollouts = [("17", 0.35), ("17", 0.40), ("17", 0.30), ("42", 0.92), ("42", 0.88)]
    r9_ok = price_boltzmann_vote_guard(rollouts, tau=2.0, claimed_winner="42")
    r9_trap = price_boltzmann_vote_guard(rollouts, tau=2.0, claimed_winner="17")
    assert r9_ok["pass"] and r9_ok["winner"] == "42" and r9_ok["sc_disagrees"]
    assert (not r9_trap["pass"]) and ("TRAP_FIXED_TAU_ZERO_SC_MISSED_HIGH_CONFIDENCE_MINORITY" in r9_trap["warnings"])
    passed += 1

    # T10: PRICE sequential stopping PASS — Step A CONTINUE, Step B STOP + dual relaxation
    gamma = math.log(20.0) / 1024.0
    m_hat = math.exp(gamma * 500.0)
    r10a = price_entropic_stopping_guard(
        v_current=0.60, v_lookahead=[0.68, 0.74, 0.78, 0.80],
        l_n_tokens=1000.0, budget_b_tokens=2048.0, m_hat_mgf=m_hat,
        lambda_dual=1.2e-4, gamma=gamma, claimed_action="CONTINUE",
    )
    r10b = price_entropic_stopping_guard(
        v_current=0.78, v_lookahead=[0.79, 0.795, 0.798, 0.80],
        l_n_tokens=2000.0, budget_b_tokens=2048.0, m_hat_mgf=m_hat,
        lambda_dual=1.2e-4, gamma=gamma, claimed_action="STOP",
    )
    assert r10a["pass"] and r10a["action"] == "CONTINUE"
    assert r10b["pass"] and r10b["action"] == "STOP"
    assert abs(r10b["lambda_next"] - 1.1843812e-4) < 1e-9
    passed += 1

    # T11: PRICE Trap 2 — Entropic-risk runaway spend (+1024 over budget) & 6.69x dual-price spike
    r11 = price_entropic_stopping_guard(
        v_current=0.55, v_lookahead=[0.63, 0.68, 0.71, 0.73],
        l_n_tokens=3072.0, budget_b_tokens=2048.0, m_hat_mgf=m_hat,
        lambda_dual=1.2e-4, gamma=gamma, eta_t=0.10, claimed_action="CONTINUE",
    )
    assert (not r11["pass"]) and r11["action"] == "STOP"
    assert abs(r11["markov_tail_bound"] - 0.05) < 1e-4
    assert abs(r11["price_multiplier"] - 6.6859) < 1e-2
    assert "TRAP_RUNAWAY_TOKEN_SPEND_IGNORED_ENTROPIC_STOP" in r11["warnings"]
    passed += 1

    # T12: Unified dispatcher smoke test across all 6 guards
    r12 = run_wave155_guards({
        "hx_lmtd_tema": {
            "t_h_in": 150.0, "t_h_out": 90.0, "t_c_in": 25.0, "t_c_out": 65.0,
            "q_watts": 252000.0, "u_w_m2k": 450.0, "arrangement": "tema_1_2n",
        },
        "hx_epsilon_ntu": {
            "c_h_w_k": 6285.0, "c_c_w_k": 8360.0, "t_h_in": 95.0, "t_c_in": 20.0,
            "u_w_m2k": 900.0, "area_m2": 10.0, "arrangement": "tema_1_2n",
        },
        "water_hammer_joukowsky": {
            "k_fluid_pa": 2.18e9, "rho_kg_m3": 998.0, "e_pipe_pa": 210e9,
            "diameter_m": 0.800, "wall_thickness_m": 0.010, "length_m": 1200.0,
            "delta_v_m_s": 1.50, "p0_gauge_pa": 400000.0, "t_close_s": 1.50,
        },
        "water_hammer_slow_cav": {
            "a_elastic_m_s": 1115.41, "rho_kg_m3": 998.0, "length_m": 3000.0,
            "delta_v_m_s": 2.00, "p0_gauge_pa": 300000.0, "t_close_s": 35.0,
        },
        "price_vote": {"rollouts": rollouts, "tau": 2.0},
        "price_stop": {
            "v_current": 0.78, "v_lookahead": [0.79, 0.795, 0.798, 0.80],
            "l_n_tokens": 2000.0, "budget_b_tokens": 2048.0, "m_hat_mgf": m_hat,
            "lambda_dual": 1.2e-4, "gamma": gamma,
        },
    })
    assert r12["all_pass"] and len(r12["results"]) == 6
    passed += 1

    print(f"wave155_hx_surge_price_v10_142 selftests: {passed}/{total} PASS")


if __name__ == "__main__":
    _run_selftests()
