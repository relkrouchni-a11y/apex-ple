"""APEX-HERMES v10.124 — Wave 137 Deterministic Engineering & Verification Guards.

Pure-Python stdlib guards (zero external dependencies) covering:
1. API 650 Welded Tanks for Oil Storage (§5.6.3 1-Foot Method shell thickness
   t_d vs hydrostatic test t_t without CA, Table 5.6.1.1 min thickness;
   §5.9.6 / §5.9.7 top wind girder Z, max unstiffened shell height
   H_1 = 600,000*t*sqrt((t/D)^3)*(120/V)^2, and transformed height W_tr
   with exponent 2.5).
2. IEEE Std 485-2020 Stationary Lead-Acid Battery Sizing (multi-section duty
   cycle F_S = sum((A_P - A_{P-1})*K_t(t_m)) + random load, K_T temperature
   correction, Design Margin, Aging Factor 1.25, and DC bus cell count window
   [N_min, N_max]).
3. E-valuator (arXiv:2512.03109v2, Sadhuka et al., May 2026) — Anytime-Valid
   Sequential Density-Ratio / Bayes-Odds Martingale Monitor (Alg. 1, Prop. 1-2,
   §8.1.4 base-rate trap) and Finite-Sample PAC Clopper-Pearson Order-Statistic
   Threshold Calibrator (Alg. 3, Prop. 3).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. API 650 §5.6.3 — 1-Foot Method Shell Thickness & Hydrostatic Test Guard
# ---------------------------------------------------------------------------
def _api650_table_min_thickness_in(D_ft: float) -> float:
    if D_ft < 50.0:
        return 0.1875  # 3/16 in
    if D_ft < 120.0:
        return 0.2500  # 1/4 in
    if D_ft <= 200.0:
        return 0.3125  # 5/16 in
    return 0.3750  # 3/8 in


def guard_api650_shell_thickness(
    D_ft: float,
    H_ft: float,
    G: float,
    S_d_psi: float,
    S_t_psi: float,
    CA_in: float = 0.0,
    *,
    selected_t_in: Optional[float] = None,
    claimed_t_req_in: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Deterministic API 650 §5.6.3 1-Foot Method shell plate thickness guard."""
    issues: List[str] = []
    if min(D_ft, H_ft, G, S_d_psi, S_t_psi) <= 0.0 or CA_in < 0.0 or H_ft <= 1.0:
        return {"ok": False, "issues": ["invalid_api650_shell_inputs"]}

    if D_ft > 200.0:
        issues.append(
            f"api650_1foot_diameter_exceeded: D={D_ft:.1f} ft > 200 ft limit (use §5.6.4 Variable-Design-Point Method)"
        )

    t_d = (2.6 * D_ft * (H_ft - 1.0) * G) / S_d_psi + CA_in
    t_t = (2.6 * D_ft * (H_ft - 1.0)) / S_t_psi  # G=1.0 water, NO CA
    t_min_table = _api650_table_min_thickness_in(D_ft)
    t_req = max(t_d, t_t, t_min_table)

    if t_req == t_t and t_t > t_d and t_t > t_min_table:
        governing = "hydrostatic_test_tt"
    elif t_req == t_d and t_d >= t_min_table:
        governing = "design_td"
    else:
        governing = "table_5_6_1_1_min"

    if selected_t_in is not None and selected_t_in < t_req - 1e-9:
        if selected_t_in >= t_d and t_t > t_d:
            issues.append(
                f"api650_omitted_hydrotest_tt_trap: selected t={selected_t_in:.4f} in satisfies t_d={t_d:.4f} in but fails hydrotest t_t={t_t:.4f} in"
            )
        else:
            issues.append(
                f"api650_shell_undersized: selected t={selected_t_in:.4f} in < t_req={t_req:.4f} in ({governing})"
            )

    if claimed_t_req_in is not None:
        if abs(claimed_t_req_in - t_req) / max(t_req, 1e-9) > rel_tol:
            t_t_plus_ca = t_t + CA_in
            t_d_no_ca = t_d - CA_in
            t_d_full_H = (2.6 * D_ft * H_ft * G) / S_d_psi + CA_in
            if t_t > t_d and abs(claimed_t_req_in - t_d) / max(t_d, 1e-9) < 0.015:
                issues.append(
                    f"api650_omitted_hydrotest_tt_trap: claimed={claimed_t_req_in:.4f} in used t_d only (hydrotest t_t={t_t:.4f} in governs)"
                )
            elif CA_in > 0.0 and abs(claimed_t_req_in - t_t_plus_ca) / max(t_t_plus_ca, 1e-9) < 0.015:
                issues.append(
                    f"api650_added_CA_to_tt_trap: claimed={claimed_t_req_in:.4f} in erroneously added CA={CA_in:.4f} in to hydrotest t_t={t_t:.4f} in"
                )
            elif CA_in > 0.0 and abs(claimed_t_req_in - t_d_no_ca) / max(t_d_no_ca, 1e-9) < 0.015:
                issues.append(
                    f"api650_omitted_CA_from_td_trap: claimed={claimed_t_req_in:.4f} in omitted CA={CA_in:.4f} in from t_d={t_d:.4f} in"
                )
            elif abs(claimed_t_req_in - t_d_full_H) / max(t_d_full_H, 1e-9) < 0.01:
                issues.append(
                    f"api650_used_H_instead_of_H_minus_1_trap: claimed={claimed_t_req_in:.4f} in used H instead of (H-1) ft (true={t_req:.4f} in)"
                )
            else:
                issues.append(
                    f"api650_t_req_mismatch: claimed={claimed_t_req_in:.4f} vs true={t_req:.4f} in"
                )

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "t_d_in": t_d,
        "t_t_in": t_t,
        "t_min_table_in": t_min_table,
        "t_req_in": t_req,
        "governing": governing,
    }


# ---------------------------------------------------------------------------
# 2. API 650 §5.9.6 / §5.9.7 — Open-Top Wind Girder & Transformed Height
# ---------------------------------------------------------------------------
def guard_api650_wind_girder(
    D_ft: float,
    H_2_ft: float,
    V_mph: float,
    course_heights_ft: Sequence[float],
    course_thicknesses_in: Sequence[float],
    *,
    provided_Z_in3: Optional[float] = None,
    claimed_Z_in3: Optional[float] = None,
    claimed_H1_ft: Optional[float] = None,
    claimed_Wtr_ft: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Deterministic API 650 §5.9.6 / §5.9.7 top & intermediate wind girder guard."""
    issues: List[str] = []
    if (
        min(D_ft, H_2_ft, V_mph) <= 0.0
        or not course_heights_ft
        or len(course_heights_ft) != len(course_thicknesses_in)
        or any(h <= 0.0 for h in course_heights_ft)
        or any(t <= 0.0 for t in course_thicknesses_in)
    ):
        return {"ok": False, "issues": ["invalid_api650_wind_inputs"]}

    Z_req = 0.0001 * (D_ft ** 2) * H_2_ft * ((V_mph / 120.0) ** 2)
    t_uniform = min(course_thicknesses_in)  # top/thinnest course thickness
    H_1 = 600000.0 * t_uniform * math.sqrt((t_uniform / D_ft) ** 3) * ((120.0 / V_mph) ** 2)

    W_tr = sum(h * ((t_uniform / t_act) ** 2.5) for h, t_act in zip(course_heights_ft, course_thicknesses_in))
    W_tr_linear_trap = sum(h * (t_uniform / t_act) for h, t_act in zip(course_heights_ft, course_thicknesses_in))

    n_intermediate = max(0, math.ceil(W_tr / max(H_1, 1e-12)) - 1)

    if provided_Z_in3 is not None and provided_Z_in3 < Z_req - 1e-9:
        issues.append(
            f"api650_top_wind_girder_undersized: provided Z={provided_Z_in3:.2f} in^3 < Z_req={Z_req:.2f} in^3"
        )

    if claimed_Z_in3 is not None:
        if abs(claimed_Z_in3 - Z_req) / max(Z_req, 1e-9) > rel_tol:
            Z_no_V = 0.0001 * (D_ft ** 2) * H_2_ft
            if abs(claimed_Z_in3 - Z_no_V) / max(Z_no_V, 1e-9) < 0.015:
                issues.append(
                    f"api650_omitted_wind_velocity_ratio_trap: claimed Z={claimed_Z_in3:.2f} in^3 omitted (V/120)^2 (true Z={Z_req:.2f} in^3)"
                )
            else:
                issues.append(
                    f"api650_Z_mismatch: claimed={claimed_Z_in3:.2f} vs true={Z_req:.2f} in^3"
                )

    if claimed_H1_ft is not None:
        if abs(claimed_H1_ft - H_1) / max(H_1, 1e-9) > rel_tol:
            issues.append(
                f"api650_H1_mismatch: claimed={claimed_H1_ft:.4f} vs true={H_1:.4f} ft (exact coeff 600,000)"
            )

    if claimed_Wtr_ft is not None:
        if abs(claimed_Wtr_ft - W_tr) / max(W_tr, 1e-9) > rel_tol:
            if abs(claimed_Wtr_ft - W_tr_linear_trap) / max(W_tr_linear_trap, 1e-9) < 0.02:
                issues.append(
                    f"api650_Wtr_linear_exponent_trap: claimed W_tr={claimed_Wtr_ft:.3f} ft used exponent 1.0 instead of 2.5 (true={W_tr:.3f} ft)"
                )
            else:
                issues.append(
                    f"api650_Wtr_mismatch: claimed={claimed_Wtr_ft:.3f} vs true={W_tr:.3f} ft"
                )

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "Z_req_in3": Z_req,
        "H_1_ft": H_1,
        "W_tr_ft": W_tr,
        "n_intermediate_girders": n_intermediate,
    }


# ---------------------------------------------------------------------------
# 3. IEEE Std 485-2020 — Multi-Section Battery Sizing & Correction Factors
# ---------------------------------------------------------------------------
_IEEE485_KT_TABLE_F: List[Tuple[float, float]] = [
    (30.0, 1.52),
    (40.0, 1.30),
    (50.0, 1.19),
    (60.0, 1.11),
    (70.0, 1.04),
    (77.0, 1.00),
]


def _ieee485_lookup_KT(temp_f: float) -> float:
    if temp_f >= 77.0:
        return 1.00
    if temp_f <= 30.0:
        return 1.52
    for (t0, k0), (t1, k1) in zip(_IEEE485_KT_TABLE_F, _IEEE485_KT_TABLE_F[1:]):
        if t0 <= temp_f <= t1:
            return k0 + (k1 - k0) * (temp_f - t0) / (t1 - t0)
    return 1.00


def _interp_kt(kt_curve: Dict[float, float], t_min: float) -> float:
    pts = sorted((float(k), float(v)) for k, v in kt_curve.items())
    if t_min <= pts[0][0]:
        return pts[0][1]
    if t_min >= pts[-1][0]:
        return pts[-1][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= t_min <= x1:
            return y0 + (y1 - y0) * (t_min - x0) / (x1 - x0)
    return pts[-1][1]


def guard_ieee485_battery_sizing(
    periods: Sequence[Tuple[float, float]],
    kt_curve: Dict[float, float],
    *,
    random_load: Optional[Tuple[float, float]] = None,
    min_temp_f: float = 77.0,
    design_margin: float = 1.10,
    aging_factor: float = 1.25,
    selected_ah: Optional[float] = None,
    claimed_corrected_ah: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Deterministic IEEE Std 485-2020 multi-section duty cycle sizing guard.

    periods: list of (amps_P, duration_min_P) tuples.
    kt_curve: mapping duration_min -> K_t (Ah/A at 77 F to V_EOD).
    """
    issues: List[str] = []
    if not periods or not kt_curve or design_margin < 1.0 or aging_factor < 1.0:
        return {"ok": False, "issues": ["invalid_ieee485_sizing_inputs"]}

    section_sizes: List[float] = []
    for s_idx in range(len(periods)):
        f_s = 0.0
        for p_idx in range(s_idx + 1):
            a_p = periods[p_idx][0]
            a_prev = periods[p_idx - 1][0] if p_idx > 0 else 0.0
            t_m = sum(periods[k][1] for k in range(p_idx, s_idx + 1))
            f_s += (a_p - a_prev) * _interp_kt(kt_curve, t_m)
        section_sizes.append(f_s)

    max_section_ah = max(section_sizes)
    controlling_section = 1 + section_sizes.index(max_section_ah)
    random_ah = (
        random_load[0] * _interp_kt(kt_curve, random_load[1])
        if random_load is not None
        else 0.0
    )
    uncorrected_ah = max_section_ah + random_ah

    K_T = _ieee485_lookup_KT(min_temp_f)
    corrected_ah = uncorrected_ah * K_T * design_margin * aging_factor

    # Naive Ah sum trap diagnostics
    naive_ah = sum(a * (t / 60.0) for a, t in periods) + (
        random_load[0] * (random_load[1] / 60.0) if random_load is not None else 0.0
    )
    naive_corrected_ah = naive_ah * K_T * design_margin * aging_factor
    no_af_ah = uncorrected_ah * K_T * design_margin
    no_kt_ah = uncorrected_ah * design_margin * aging_factor

    if selected_ah is not None and selected_ah < corrected_ah - 1e-9:
        issues.append(
            f"ieee485_battery_undersized: selected={selected_ah:.2f} Ah < required={corrected_ah:.2f} Ah"
        )

    if claimed_corrected_ah is not None:
        if abs(claimed_corrected_ah - corrected_ah) / max(corrected_ah, 1e-9) > rel_tol:
            if abs(claimed_corrected_ah - naive_corrected_ah) / max(naive_corrected_ah, 1e-9) < 0.02 or abs(claimed_corrected_ah - naive_ah) / max(naive_ah, 1e-9) < 0.02:
                issues.append(
                    f"ieee485_naive_ah_sum_trap: claimed={claimed_corrected_ah:.2f} Ah summed A*t instead of worst-case section with K_t (true={corrected_ah:.2f} Ah)"
                )
            elif aging_factor > 1.05 and abs(claimed_corrected_ah - no_af_ah) / max(no_af_ah, 1e-9) < 0.02:
                issues.append(
                    f"ieee485_omitted_aging_factor_trap: claimed={claimed_corrected_ah:.2f} Ah omitted AF={aging_factor:.2f} (-20% EOL trap; true={corrected_ah:.2f} Ah)"
                )
            elif K_T > 1.02 and abs(claimed_corrected_ah - no_kt_ah) / max(no_kt_ah, 1e-9) < 0.02:
                issues.append(
                    f"ieee485_omitted_cold_KT_trap: claimed={claimed_corrected_ah:.2f} Ah omitted K_T={K_T:.3f} at {min_temp_f:.0f} F (true={corrected_ah:.2f} Ah)"
                )
            else:
                issues.append(
                    f"ieee485_capacity_mismatch: claimed={claimed_corrected_ah:.2f} vs true={corrected_ah:.2f} Ah"
                )

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "section_sizes_ah": section_sizes,
        "controlling_section": controlling_section,
        "random_ah": random_ah,
        "uncorrected_ah": uncorrected_ah,
        "K_T": K_T,
        "corrected_ah": corrected_ah,
    }


# ---------------------------------------------------------------------------
# 4. IEEE Std 485-2020 — Cell Count Selection from DC Bus Voltage Window
# ---------------------------------------------------------------------------
def guard_ieee485_cell_count(
    V_min_bus: float,
    V_max_bus: float,
    V_eod_cell: float,
    V_charge_max_cell: float,
    *,
    delta_V_cable: float = 0.0,
    proposed_N_cells: Optional[int] = None,
) -> Dict[str, Any]:
    """Deterministic IEEE 485 DC bus voltage window cell count guard."""
    issues: List[str] = []
    if min(V_min_bus, V_max_bus, V_eod_cell, V_charge_max_cell) <= 0.0 or V_min_bus >= V_max_bus or delta_V_cable < 0.0:
        return {"ok": False, "issues": ["invalid_ieee485_voltage_inputs"]}

    N_min = math.ceil((V_min_bus + delta_V_cable) / V_eod_cell - 1e-12)
    N_max = math.floor(V_max_bus / V_charge_max_cell + 1e-12)
    feasible = N_min <= N_max

    if not feasible:
        issues.append(
            f"ieee485_no_feasible_cell_count: N_min={N_min} > N_max={N_max} (raise V_eod or lower V_charge_max / cable drop)"
        )

    if proposed_N_cells is not None:
        v_eod_bus = proposed_N_cells * V_eod_cell - delta_V_cable
        v_chg_bus = proposed_N_cells * V_charge_max_cell
        if proposed_N_cells < N_min:
            issues.append(
                f"ieee485_cell_count_undervoltage_trap: N={proposed_N_cells} gives EOD bus {v_eod_bus:.2f} V < {V_min_bus:.2f} V min (need >= {N_min})"
            )
        if proposed_N_cells > N_max:
            issues.append(
                f"ieee485_cell_count_overvoltage_trap: N={proposed_N_cells} gives max charge bus {v_chg_bus:.2f} V > {V_max_bus:.2f} V max (need <= {N_max})"
            )

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "N_min": N_min,
        "N_max": N_max,
        "feasible": feasible,
    }


# ---------------------------------------------------------------------------
# 5. E-valuator (arXiv:2512.03109) — Anytime-Valid Sequential Monitor (Alg. 1)
# ---------------------------------------------------------------------------
def guard_evaluator_sequential_monitor(
    alpha: float,
    *,
    step_likelihood_ratios: Optional[Sequence[float]] = None,
    calibrated_f_t: Optional[float] = None,
    pi_1: Optional[float] = None,
    threshold_override: Optional[float] = None,
    naive_score_cutoff_checked: Optional[float] = None,
) -> Dict[str, Any]:
    """Deterministic E-valuator (arXiv:2512.03109) Alg. 1 / Prop. 1-2 guard.

    Supports either:
      (a) stepwise likelihood ratios p_0(s_k)/p_1(s_k) accumulated in log-space,
      (b) single-step or prefix Bayes-odds plug-in M_t = ((1-f_t)/f_t) * (pi_1/(1-pi_1)).
    Rejects H_N (aborts doomed trajectory) iff M_t >= c_alpha (default 1/alpha).
    """
    issues: List[str] = []
    if not (0.0 < alpha < 1.0):
        return {"ok": False, "issues": ["invalid_evaluator_alpha"]}

    c_alpha = threshold_override if (threshold_override is not None and threshold_override > 0.0) else (1.0 / alpha)
    log_c = math.log(c_alpha)

    if step_likelihood_ratios is not None:
        if not step_likelihood_ratios or any(r <= 0.0 for r in step_likelihood_ratios):
            return {"ok": False, "issues": ["invalid_likelihood_ratios"]}
        log_m = 0.0
        max_log_m = 0.0
        stop_step = len(step_likelihood_ratios)
        rejected = False
        for idx, lr in enumerate(step_likelihood_ratios, start=1):
            log_m += math.log(lr)
            if log_m > max_log_m:
                max_log_m = log_m
            if log_m >= log_c - 1e-12:
                rejected = True
                stop_step = idx
                break
        m_stop = math.exp(min(log_m, 700.0))
        decision = "REJECT_H_N_ABORT" if rejected else "ACCEPT_H_N"
        return {
            "ok": not rejected,
            "issues": [f"evaluator_abort_step_{stop_step}: M_t={m_stop:.4g} >= c_alpha={c_alpha:.4g}"] if rejected else [],
            "decision": decision,
            "stop_step": stop_step,
            "M_stop": m_stop,
            "c_alpha": c_alpha,
        }

    if calibrated_f_t is not None and pi_1 is not None:
        if not (0.0 < calibrated_f_t < 1.0) or not (0.0 < pi_1 < 1.0):
            return {"ok": False, "issues": ["invalid_bayes_odds_inputs"]}
        m_val = ((1.0 - calibrated_f_t) / calibrated_f_t) * (pi_1 / (1.0 - pi_1))
        rejected = m_val >= c_alpha - 1e-12
        if naive_score_cutoff_checked is not None and naive_score_cutoff_checked <= alpha and not rejected:
            issues.append(
                f"evaluator_sec8_1_4_base_rate_trap: naive S={naive_score_cutoff_checked:.4f} <= alpha={alpha:.4f} would false-reject, but Bayes-odds M={m_val:.4f} < c_alpha={c_alpha:.2f}"
            )
        if rejected:
            issues.append(f"evaluator_bayes_odds_reject: M={m_val:.4f} >= c_alpha={c_alpha:.4f}")
        return {
            "ok": len(issues) == 0,
            "issues": issues,
            "decision": "REJECT_H_N_ABORT" if rejected else "ACCEPT_H_N",
            "M_t": m_val,
            "c_alpha": c_alpha,
        }

    return {"ok": False, "issues": ["missing_evaluator_inputs"]}


# ---------------------------------------------------------------------------
# 6. E-valuator (arXiv:2512.03109) — PAC Clopper-Pearson Threshold Calibrator
# ---------------------------------------------------------------------------
def _binom_sf_ge(k: int, n: int, p: float) -> float:
    """Exact Pr[Binom(n, p) >= k] in log-space (pure-Python stdlib)."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    log_p = math.log(p)
    log_1mp = math.log(1.0 - p)
    lg_n1 = math.lgamma(n + 1)
    log_terms: List[float] = []
    for j in range(k, n + 1):
        lt = lg_n1 - math.lgamma(j + 1) - math.lgamma(n - j + 1) + j * log_p + (n - j) * log_1mp
        log_terms.append(lt)
    m_max = max(log_terms)
    return min(1.0, math.exp(m_max) * sum(math.exp(lt - m_max) for lt in log_terms))


def guard_evaluator_pac_threshold(
    null_maxima: Sequence[float],
    alpha: float,
    delta: float,
    *,
    min_cal_n: int = 100,
    claimed_k_star: Optional[int] = None,
) -> Dict[str, Any]:
    """Deterministic E-valuator Alg. 3 / Prop. 3 PAC order-statistic calibrator."""
    issues: List[str] = []
    n = len(null_maxima)
    if n == 0 or not (0.0 < alpha < 1.0) or not (0.0 < delta < 1.0):
        return {"ok": False, "issues": ["invalid_pac_calibrator_inputs"]}

    if n < min_cal_n:
        issues.append(
            f"evaluator_small_calibration_set: n={n} < min_cal_n={min_cal_n} (fallback to distribution-free Ville 1/alpha={1.0/alpha:.2f})"
        )

    sorted_m = sorted(float(x) for x in null_maxima)
    p = 1.0 - alpha
    k_star: Optional[int] = None
    tail_prob = 1.0
    for k in range(1, n + 1):
        sf = _binom_sf_ge(k, n, p)
        if sf <= delta + 1e-12:
            k_star = k
            tail_prob = sf
            break

    if k_star is None:
        c_pac = 1.0 / alpha
        issues.append(
            f"evaluator_pac_infeasible_at_n: no k <= {n} satisfies Pr[Binom(n,1-alpha)>=k] <= {delta} (fallback to 1/alpha={c_pac:.2f})"
        )
    else:
        c_pac = sorted_m[k_star - 1]

    k_naive = max(1, min(n, math.ceil((1.0 - alpha) * n)))
    if claimed_k_star is not None and k_star is not None and claimed_k_star != k_star:
        if claimed_k_star == k_naive and k_naive < k_star:
            issues.append(
                f"evaluator_naive_empirical_quantile_trap: claimed k={claimed_k_star} ignores finite-sample PAC margin (true k*={k_star}, tail={tail_prob:.5f})"
            )
        else:
            issues.append(
                f"evaluator_k_star_mismatch: claimed={claimed_k_star} vs true k*={k_star}"
            )

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "n": n,
        "k_star": k_star,
        "k_naive": k_naive,
        "tail_prob": tail_prob,
        "c_alpha_pac": c_pac,
        "c_alpha_ville": 1.0 / alpha,
    }


# ---------------------------------------------------------------------------
# Unified Wave 137 Dispatcher
# ---------------------------------------------------------------------------
def run_wave137_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Run any subset of Wave 137 deterministic guards from a structured payload."""
    results: Dict[str, Any] = {}
    dispatch = {
        "api650_shell": guard_api650_shell_thickness,
        "api650_wind": guard_api650_wind_girder,
        "ieee485_sizing": guard_ieee485_battery_sizing,
        "ieee485_cells": guard_ieee485_cell_count,
        "evaluator_monitor": guard_evaluator_sequential_monitor,
        "evaluator_pac": guard_evaluator_pac_threshold,
    }
    for key, fn in dispatch.items():
        if key in payload and isinstance(payload[key], dict):
            results[key] = fn(**payload[key])
    all_ok = all(r.get("ok", False) for r in results.values()) if results else True
    return {"ok": all_ok, "guards_run": len(results), "results": results}


# ---------------------------------------------------------------------------
# 12 Deterministic Self-Tests (PASS + Silent-Trap Verification)
# ---------------------------------------------------------------------------
def _run_selftests() -> None:
    passed = 0

    # T1: API 650 Bench 1A Gasoline Course 1 PASS (hydrotest t_t=0.4908 governs over t_d=0.4417)
    r1 = guard_api650_shell_thickness(
        100.0, 48.0, 0.72, 23200.0, 24900.0, 0.0625, selected_t_in=0.5000, claimed_t_req_in=0.4908
    )
    assert r1["ok"] and r1["governing"] == "hydrostatic_test_tt" and abs(r1["t_req_in"] - 0.490763) < 1e-4, r1
    passed += 1

    # T2: API 650 Silent Traps — omitted hydrotest t_t (claimed 0.4417) & added CA to t_t (claimed 0.6158)
    r2a = guard_api650_shell_thickness(100.0, 48.0, 0.72, 23200.0, 24900.0, 0.0625, claimed_t_req_in=0.4417)
    assert not r2a["ok"] and any("omitted_hydrotest_tt_trap" in i for i in r2a["issues"]), r2a
    r2b = guard_api650_shell_thickness(100.0, 48.0, 0.72, 23200.0, 24900.0, 0.125, claimed_t_req_in=0.6158)
    assert not r2b["ok"] and any("added_CA_to_tt_trap" in i for i in r2b["issues"]), r2b
    passed += 1

    # T3: API 650 Bench 2 Open-Top Wind Girder PASS (120 mph: Z=48.0, H1=18.75, Wtr=25.022 -> 1 intermed)
    h_crs = [8.0] * 6
    t_crs = [0.5625, 0.5000, 0.4375, 0.3125, 0.2500, 0.2500]
    r3 = guard_api650_wind_girder(
        100.0, 48.0, 120.0, h_crs, t_crs, provided_Z_in3=50.0,
        claimed_Z_in3=48.0, claimed_H1_ft=18.75, claimed_Wtr_ft=25.022,
    )
    assert r3["ok"] and r3["n_intermediate_girders"] == 1 and abs(r3["H_1_ft"] - 18.75) < 1e-3, r3
    passed += 1

    # T4: API 650 Wind Girder Traps — 150 mph omitted (V/120)^2 (48 vs 75) & linear W_tr exponent (34.527 vs 25.022)
    r4 = guard_api650_wind_girder(
        100.0, 48.0, 150.0, h_crs, t_crs, claimed_Z_in3=48.0, claimed_Wtr_ft=34.527
    )
    assert not r4["ok"] and r4["n_intermediate_girders"] == 2, r4
    assert any("omitted_wind_velocity_ratio_trap" in i for i in r4["issues"]) and any("Wtr_linear_exponent_trap" in i for i in r4["issues"]), r4
    passed += 1

    # T5: IEEE 485 Bench 1 125V DC Substation PASS (50 F -> 503.97 Ah, 600 Ah selected)
    kt_vla = {1: 0.77, 9: 1.02, 10: 1.05, 50: 1.72, 59: 1.86, 60: 1.88, 120: 2.86, 170: 3.65, 179: 3.79, 180: 3.80}
    duty = [(280.0, 1.0), (100.0, 9.0), (60.0, 50.0), (40.0, 120.0)]
    r5 = guard_ieee485_battery_sizing(
        duty, kt_vla, random_load=(120.0, 1.0), min_temp_f=50.0,
        design_margin=1.10, aging_factor=1.25, selected_ah=600.0, claimed_corrected_ah=503.97,
    )
    assert r5["ok"] and r5["controlling_section"] == 1 and abs(r5["corrected_ah"] - 503.965) < 0.1, r5
    passed += 1

    # T6: IEEE 485 Sizing Silent Traps — naive Ah sum (248.16), omitted AF (403.17), omitted K_T (423.50)
    r6a = guard_ieee485_battery_sizing(duty, kt_vla, random_load=(120.0, 1.0), min_temp_f=50.0, claimed_corrected_ah=248.16)
    r6b = guard_ieee485_battery_sizing(duty, kt_vla, random_load=(120.0, 1.0), min_temp_f=50.0, claimed_corrected_ah=403.17)
    r6c = guard_ieee485_battery_sizing(duty, kt_vla, random_load=(120.0, 1.0), min_temp_f=50.0, claimed_corrected_ah=423.50)
    assert not r6a["ok"] and any("naive_ah_sum_trap" in i for i in r6a["issues"]), r6a
    assert not r6b["ok"] and any("omitted_aging_factor_trap" in i for i in r6b["issues"]), r6b
    assert not r6c["ok"] and any("omitted_cold_KT_trap" in i for i in r6c["issues"]), r6c
    passed += 1

    # T7: IEEE 485 Cell Count PASS (105..140 V, 1.75 V EOD, 2.33 V Eq -> unique N=60)
    r7 = guard_ieee485_cell_count(105.0, 140.0, 1.75, 2.33, proposed_N_cells=60)
    assert r7["ok"] and r7["N_min"] == 60 and r7["N_max"] == 60, r7
    passed += 1

    # T8: IEEE 485 Cell Count Traps — N=62 overvoltage (144.46 > 140 V) & N=58 undervoltage (101.5 < 105 V)
    r8a = guard_ieee485_cell_count(105.0, 140.0, 1.75, 2.33, proposed_N_cells=62)
    r8b = guard_ieee485_cell_count(105.0, 140.0, 1.75, 2.33, proposed_N_cells=58)
    assert not r8a["ok"] and any("overvoltage_trap" in i for i in r8a["issues"]), r8a
    assert not r8b["ok"] and any("undervoltage_trap" in i for i in r8b["issues"]), r8b
    passed += 1

    # T9: E-valuator (arXiv:2512.03109) Bench 1A Sequential PASS vs Early Abort at step 2
    def _beta_lr(s: float) -> float:
        # p0 = Beta(2,4), p1 = Beta(5,2) -> p0/p1 = (20 * s * (1-s)^3) / (30 * s^4 * (1-s)) = (2/3) * (1-s)^2 / s^3
        return (2.0 / 3.0) * ((1.0 - s) ** 2) / (s ** 3)

    r9_pass = guard_evaluator_sequential_monitor(0.05, step_likelihood_ratios=[_beta_lr(s) for s in [0.78, 0.72, 0.81, 0.69, 0.74]])
    r9_fail = guard_evaluator_sequential_monitor(0.05, step_likelihood_ratios=[_beta_lr(s) for s in [0.32, 0.28, 0.25, 0.30, 0.22]])
    assert r9_pass["ok"] and r9_pass["decision"] == "ACCEPT_H_N" and r9_pass["stop_step"] == 5, r9_pass
    assert not r9_fail["ok"] and r9_fail["decision"] == "REJECT_H_N_ABORT" and r9_fail["stop_step"] == 2 and abs(r9_fail["M_stop"] - 148.11) < 0.2, r9_fail
    passed += 1

    # T10: E-valuator §8.1.4 Silent Base-Rate Trap (S=0.005, pi_1=0.00995, alpha=0.01 -> M=1.9999 < 100)
    r10 = guard_evaluator_sequential_monitor(0.01, calibrated_f_t=0.005, pi_1=0.00995, naive_score_cutoff_checked=0.005)
    assert not r10["ok"] and any("base_rate_trap" in i for i in r10["issues"]) and abs(r10["M_t"] - 1.99995) < 1e-3, r10
    passed += 1

    # T11: E-valuator Alg. 3 PAC Order-Statistic Calibrator (n=100, alpha=0.10, delta=0.05 -> k*=96 vs naive 90)
    cal_vals = [float(i) / 10.0 for i in range(1, 101)]
    r11_pass = guard_evaluator_pac_threshold(cal_vals, 0.10, 0.05, claimed_k_star=96)
    r11_trap = guard_evaluator_pac_threshold(cal_vals, 0.10, 0.05, claimed_k_star=90)
    assert r11_pass["ok"] and r11_pass["k_star"] == 96 and abs(r11_pass["tail_prob"] - 0.02371) < 1e-4, r11_pass
    assert not r11_trap["ok"] and any("naive_empirical_quantile_trap" in i for i in r11_trap["issues"]), r11_trap
    passed += 1

    # T12: Unified Wave 137 Dispatcher PASS
    r12 = run_wave137_guards({
        "api650_shell": {"D_ft": 100.0, "H_ft": 48.0, "G": 1.0, "S_d_psi": 23200.0, "S_t_psi": 24900.0, "CA_in": 0.125, "selected_t_in": 0.6875},
        "api650_wind": {"D_ft": 100.0, "H_2_ft": 48.0, "V_mph": 120.0, "course_heights_ft": h_crs, "course_thicknesses_in": t_crs, "provided_Z_in3": 50.0},
        "ieee485_sizing": {"periods": duty, "kt_curve": kt_vla, "random_load": (120.0, 1.0), "min_temp_f": 50.0, "selected_ah": 600.0},
        "ieee485_cells": {"V_min_bus": 105.0, "V_max_bus": 140.0, "V_eod_cell": 1.75, "V_charge_max_cell": 2.33, "proposed_N_cells": 60},
        "evaluator_monitor": {"alpha": 0.05, "step_likelihood_ratios": [0.2, 0.3, 0.25]},
        "evaluator_pac": {"null_maxima": cal_vals, "alpha": 0.10, "delta": 0.05},
    })
    assert r12["ok"] and r12["guards_run"] == 6, r12
    passed += 1

    print(f"WAVE137_SELFTESTS_PASS: {passed}/12")


if __name__ == "__main__":
    _run_selftests()
