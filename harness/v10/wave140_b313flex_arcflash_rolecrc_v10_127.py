"""APEX-HERMES v10.127 (Wave 140) — Deterministic Engineering & Agent-Harness Guards.

Three non-redundant axes grounded outside Kaggle:
1. ASME B31.3 Process Piping Thermal Flexibility & Expansion Stress Analysis:
   - `b313_displacement_stress_guard`: Appendix D elbow flexibility h = T_bar*R_1/r_2^2,
     k = max(1, 1.65/h), SIFs i_i = max(1, 0.9/h^(2/3)), i_o = max(1, 0.75/h^(2/3)),
     §319.4.4 displacement stress S_E = sqrt((|S_a|+S_b)^2 + 4*S_t^2), §302.3.5 cycle
     factor f (B31.3<=2020 6*N^-0.2 vs B31.3>=2022 20*N^-0.333) and allowable S_A
     Eq. (1a) / liberalized Eq. (1b). Catches omitted SIFs, omitted 4*S_t^2, omitted f,
     and S_h-instead-of-S_A traps.
   - `b313_guided_cantilever_guard`: Guided-cantilever expansion leg check
     S_b = 3*E_c*D_o*Delta/(144*L_ft^2) and L_min, catching hot modulus E_h vs cold E_c.
2. IEEE 1584-2018 / NFPA 70E & Ralph Lee (>15 kV) Arc-Flash Analysis:
   - `ieee1584_arc_flash_guard`: Evaluates both (I_arc, T_nom) and (I_arc_min, T_min),
     computes governing E (cal/cm^2 & J/cm^2), distance-exponent AFB = D*(E/1.2)^(1/x),
     and NFPA 70E PPE Category (1-4 / >40). Catches skipping I_arc_min, assuming 1/D^2,
     and J/cm^2 vs cal/cm^2 confusion.
   - `ralph_lee_arc_flash_guard`: Exact Ralph Lee >15 kV model E_J = 2.142e6*V*I_bf*t/D^2,
     E_cal = E_J / 4.184, AFB_mm = sqrt(2.142e6*V*I_bf*t/5.0208). Catches the 4.184x unit
     trap (treating 2.142e6 as cal/cm^2) and 2.045x AFB radius overestimate.
3. Role-Stratified Conformal Risk Control for LLM Tool Calls (arXiv:2607.24343v2,
   Rahman et al., July 2026):
   - `role_stratified_crc_guard`: Proposition 1 concentration-gap audit V(r) <= alpha_agg/p_r
     and Algorithm 1 / Eq. (5) role-stratified calibration with rare-role pooling when
     1/(n_r + 1) > alpha(r).
   - `simultaneous_cp_crc_guard`: Theorem 2 / Eq. (6) high-probability simultaneous
     Clopper-Pearson certificate with Bonferroni delta_g = delta / |G| and pure-Python
     log-binomial bisection, failing closed (tau = -inf) on undersampled strata.

Pure Python standard library only.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# Axis 1: ASME B31.3 Piping Thermal Flexibility & Expansion Stress Analysis
# ---------------------------------------------------------------------------

def b313_displacement_stress_guard(
    d_o_in: float,
    t_nom_in: float,
    r1_bend_in: float,
    s_c_psi: float,
    s_h_psi: float,
    n_cycles: float,
    m_i_inlb: float,
    m_o_inlb: float,
    m_t_inlb: float,
    s_a_axial_psi: float = 0.0,
    s_l_psi: Optional[float] = None,
    edition: str = "2020",
    f_max: float = 1.0,
    claimed_s_e_psi: Optional[float] = None,
    claimed_s_a_psi: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Audit ASME B31.3 §302.3.5 / §319.4.4 / App. D elbow displacement stress range."""
    if (
        d_o_in <= 0.0
        or t_nom_in <= 0.0
        or t_nom_in >= 0.5 * d_o_in
        or r1_bend_in <= 0.0
        or s_c_psi <= 0.0
        or s_h_psi <= 0.0
        or n_cycles <= 0.0
        or edition not in ("2020", "2022")
    ):
        return {"status": "FAIL", "flags": ["INVALID_B313_FLEX_INPUTS"]}

    d_i = d_o_in - 2.0 * t_nom_in
    r2 = 0.5 * (d_o_in - t_nom_in)
    i_mom = (math.pi / 64.0) * (d_o_in ** 4 - d_i ** 4)
    z_sec = i_mom / (0.5 * d_o_in)

    h = (t_nom_in * r1_bend_in) / (r2 * r2)
    k_flex = max(1.0, 1.65 / h)
    i_i = max(1.0, 0.9 / (h ** (2.0 / 3.0)))
    i_o = max(1.0, 0.75 / (h ** (2.0 / 3.0)))

    s_b = math.sqrt((i_i * m_i_inlb) ** 2 + (i_o * m_o_inlb) ** 2) / z_sec
    s_t = m_t_inlb / (2.0 * z_sec)
    s_e = math.sqrt((abs(s_a_axial_psi) + s_b) ** 2 + 4.0 * (s_t ** 2))

    # Cycle factor f: Eq. (1c)
    f_raw = (6.0 * (n_cycles ** -0.2)) if edition == "2020" else (20.0 * (n_cycles ** -0.333))
    f_val = max(0.15, min(f_max, f_raw))

    s_a_1a = f_val * (1.25 * s_c_psi + 0.25 * s_h_psi)
    s_a_1b = None
    if s_l_psi is not None and s_h_psi > s_l_psi:
        s_a_1b = f_val * (1.25 * (s_c_psi + s_h_psi) - s_l_psi)

    # Diagnostic trap values
    s_b_no_sif = math.sqrt(m_i_inlb ** 2 + m_o_inlb ** 2) / z_sec
    s_e_no_sif = math.sqrt((abs(s_a_axial_psi) + s_b_no_sif) ** 2 + 4.0 * (s_t ** 2))
    s_e_no_torsion = abs(s_a_axial_psi) + s_b
    s_a_no_f = 1.25 * s_c_psi + 0.25 * s_h_psi

    util_1a = s_e / s_a_1a
    flags: List[str] = []
    if claimed_s_e_psi is not None and s_e > 0.0:
        if claimed_s_e_psi < s_e * (1.0 - tol_rel):
            if abs(claimed_s_e_psi - s_e_no_sif) / s_e_no_sif < 0.02:
                flags.append("OMITTED_ELBOW_SIF_UNDERDESIGN")
            elif abs(claimed_s_e_psi - s_e_no_torsion) / s_e_no_torsion < 0.02:
                flags.append("OMITTED_TORSIONAL_TERM_4ST2")
            else:
                flags.append("DISPLACEMENT_STRESS_SE_UNDERSTATED")
        elif claimed_s_e_psi > s_e * (1.0 + tol_rel):
            flags.append("DISPLACEMENT_STRESS_SE_OVERSTATED")

    if claimed_s_a_psi is not None and s_a_1a > 0.0:
        matches_1b = (s_a_1b is not None) and (abs(claimed_s_a_psi - s_a_1b) / s_a_1b <= tol_rel)
        if not matches_1b and abs(claimed_s_a_psi - s_a_1a) / s_a_1a > tol_rel:
            if f_val < 0.98 and abs(claimed_s_a_psi - s_a_no_f) / s_a_no_f < 0.02:
                flags.append("OMITTED_CYCLE_REDUCTION_FACTOR_F")
            elif abs(claimed_s_a_psi - s_h_psi) / s_h_psi < 0.02:
                flags.append("USED_SH_INSTEAD_OF_SA_ALLOWABLE")
            else:
                flags.append("ALLOWABLE_SA_MISMATCH")

    if util_1a > 1.0 + 1e-9 and (s_a_1b is None or s_e / s_a_1b > 1.0 + 1e-9):
        flags.append("SE_EXCEEDS_ALLOWABLE_SA")

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "h": round(h, 5),
        "k_flex": round(k_flex, 4),
        "i_i": round(i_i, 5),
        "i_o": round(i_o, 5),
        "z_in3": round(z_sec, 5),
        "s_b_psi": round(s_b, 2),
        "s_t_psi": round(s_t, 2),
        "s_e_psi": round(s_e, 2),
        "f_factor": round(f_val, 4),
        "s_a_1a_psi": round(s_a_1a, 2),
        "s_a_1b_psi": round(s_a_1b, 2) if s_a_1b is not None else None,
        "utilization_1a": round(util_1a, 4),
    }


def b313_guided_cantilever_guard(
    e_c_psi: float,
    d_o_in: float,
    delta_in: float,
    length_ft: float,
    s_a_psi: float,
    e_h_psi: Optional[float] = None,
    claimed_s_b_psi: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Audit guided-cantilever expansion leg stress S_b = 3*E_c*D_o*Delta/(144*L^2)."""
    if e_c_psi <= 0.0 or d_o_in <= 0.0 or delta_in < 0.0 or length_ft <= 0.0 or s_a_psi <= 0.0:
        return {"status": "FAIL", "flags": ["INVALID_CANTILEVER_INPUTS"]}

    s_b = (3.0 * e_c_psi * d_o_in * delta_in) / (144.0 * length_ft * length_ft)
    l_min_ft = math.sqrt((3.0 * e_c_psi * d_o_in * delta_in) / (144.0 * s_a_psi))
    util = s_b / s_a_psi

    flags: List[str] = []
    if claimed_s_b_psi is not None and s_b > 0.0:
        if claimed_s_b_psi < s_b * (1.0 - tol_rel):
            if e_h_psi is not None and e_h_psi > 0.0:
                s_b_hot = s_b * (e_h_psi / e_c_psi)
                if abs(claimed_s_b_psi - s_b_hot) / s_b_hot < 0.02:
                    flags.append("USED_HOT_MODULUS_EH_INSTEAD_OF_COLD_EC")
            if "USED_HOT_MODULUS_EH_INSTEAD_OF_COLD_EC" not in flags:
                flags.append("CANTILEVER_STRESS_UNDERSTATED")
        elif claimed_s_b_psi > s_b * (1.0 + tol_rel):
            flags.append("CANTILEVER_STRESS_OVERSTATED")

    if util > 1.0 + 1e-9:
        flags.append("EXPANSION_LEG_TOO_SHORT")

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "s_b_psi": round(s_b, 2),
        "l_min_ft": round(l_min_ft, 3),
        "utilization": round(util, 4),
    }


# ---------------------------------------------------------------------------
# Axis 2: IEEE 1584-2018 / NFPA 70E & Ralph Lee (>15 kV) Arc-Flash Analysis
# ---------------------------------------------------------------------------

_J_PER_CAL = 4.184


def _nfpa70e_ppe_category(e_cal_cm2: float) -> str:
    if e_cal_cm2 < 1.2:
        return "NONE"
    if e_cal_cm2 <= 4.0:
        return "CAT_1"
    if e_cal_cm2 <= 8.0:
        return "CAT_2"
    if e_cal_cm2 <= 25.0:
        return "CAT_3"
    if e_cal_cm2 <= 40.0:
        return "CAT_4"
    return "ABOVE_CAT_4"


def ieee1584_arc_flash_guard(
    e_nom_cal_cm2: float,
    e_min_cal_cm2: float,
    working_dist_mm: float,
    distance_exp_x: float,
    claimed_e_cal_cm2: Optional[float] = None,
    claimed_afb_mm: Optional[float] = None,
    claimed_ppe_cat: Optional[str] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Audit IEEE 1584-2018 I_arc vs I_arc_min governing energy, AFB (1/D^x), & NFPA 70E PPE."""
    if e_nom_cal_cm2 <= 0.0 or e_min_cal_cm2 <= 0.0 or working_dist_mm < 305.0 or distance_exp_x <= 0.0:
        return {"status": "FAIL", "flags": ["INVALID_ARCFLASH_INPUTS"]}

    e_gov = max(e_nom_cal_cm2, e_min_cal_cm2)
    gov_case = "I_ARC_MIN" if e_min_cal_cm2 > e_nom_cal_cm2 else "I_ARC_NOM"
    e_gov_j = e_gov * _J_PER_CAL

    afb_mm = working_dist_mm * ((e_gov / 1.2) ** (1.0 / distance_exp_x))
    afb_wrong_inv_sq_mm = working_dist_mm * math.sqrt(e_gov / 1.2)
    ppe_cat = _nfpa70e_ppe_category(e_gov)

    flags: List[str] = []
    if claimed_e_cal_cm2 is not None:
        if gov_case == "I_ARC_MIN" and abs(claimed_e_cal_cm2 - e_nom_cal_cm2) / e_nom_cal_cm2 < 0.02 and e_min_cal_cm2 > e_nom_cal_cm2 * (1.0 + tol_rel):
            flags.append("SKIPPED_I_ARC_MIN_SLOWER_CLEARING_TIME_TRAP")
        elif abs(claimed_e_cal_cm2 - e_gov_j) / e_gov_j < 0.02:
            flags.append("CONFUSED_J_CM2_WITH_CAL_CM2_FACTOR_4_184")
        elif claimed_e_cal_cm2 < e_gov * (1.0 - tol_rel):
            flags.append("INCIDENT_ENERGY_UNDERSTATED")
        elif claimed_e_cal_cm2 > e_gov * (1.0 + tol_rel):
            flags.append("INCIDENT_ENERGY_OVERSTATED")

    if claimed_afb_mm is not None:
        if abs(distance_exp_x - 2.0) > 0.05 and abs(claimed_afb_mm - afb_wrong_inv_sq_mm) / afb_wrong_inv_sq_mm < 0.02:
            flags.append("WRONG_INVERSE_SQUARE_AFB_INSTEAD_OF_EXPONENT_X")
        elif claimed_afb_mm < afb_mm * (1.0 - tol_rel):
            flags.append("ARC_FLASH_BOUNDARY_UNDERSTATED")
        elif claimed_afb_mm > afb_mm * (1.0 + tol_rel):
            flags.append("ARC_FLASH_BOUNDARY_OVERSTATED")

    if claimed_ppe_cat is not None and claimed_ppe_cat != ppe_cat:
        flags.append("NFPA70E_PPE_CATEGORY_MISMATCH")

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "governing_case": gov_case,
        "e_gov_cal_cm2": round(e_gov, 4),
        "e_gov_j_cm2": round(e_gov_j, 4),
        "afb_mm": round(afb_mm, 2),
        "ppe_category": ppe_cat,
    }


def ralph_lee_arc_flash_guard(
    v_kv: float,
    i_bf_ka: float,
    t_sec: float,
    working_dist_mm: float,
    claimed_e_cal_cm2: Optional[float] = None,
    claimed_afb_mm: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Audit Ralph Lee theoretical arc-flash (>15 kV): E_J = 2.142e6*V*I_bf*t/D^2."""
    if v_kv <= 0.0 or i_bf_ka <= 0.0 or t_sec <= 0.0 or working_dist_mm <= 0.0:
        return {"status": "FAIL", "flags": ["INVALID_RALPH_LEE_INPUTS"]}

    e_j = 2.142e6 * v_kv * i_bf_ka * (t_sec / (working_dist_mm ** 2))
    e_cal = e_j / _J_PER_CAL
    # Exact 1.2 cal/cm^2 = 5.0208 J/cm^2
    afb_mm = math.sqrt((2.142e6 * v_kv * i_bf_ka * t_sec) / (1.2 * _J_PER_CAL))
    afb_buggy_mm = math.sqrt((2.142e6 * v_kv * i_bf_ka * t_sec) / 1.2)
    ppe_cat = _nfpa70e_ppe_category(e_cal)

    flags: List[str] = []
    if claimed_e_cal_cm2 is not None:
        if abs(claimed_e_cal_cm2 - e_j) / e_j < 0.02:
            flags.append("RALPH_LEE_TREATED_J_CM2_AS_CAL_CM2_4_184X_TRAP")
        elif abs(claimed_e_cal_cm2 - e_cal) / e_cal > tol_rel:
            flags.append("RALPH_LEE_ENERGY_MISMATCH")

    if claimed_afb_mm is not None:
        if abs(claimed_afb_mm - afb_buggy_mm) / afb_buggy_mm < 0.02:
            flags.append("RALPH_LEE_AFB_DIVIDED_BY_1_2_NOT_5_0208_2_045X_TRAP")
        elif abs(claimed_afb_mm - afb_mm) / afb_mm > tol_rel:
            flags.append("RALPH_LEE_AFB_MISMATCH")

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "e_j_cm2": round(e_j, 4),
        "e_cal_cm2": round(e_cal, 4),
        "afb_mm": round(afb_mm, 2),
        "ppe_category": ppe_cat,
    }


# ---------------------------------------------------------------------------
# Axis 3: Role-Stratified Conformal Risk Control (arXiv:2607.24343v2)
# ---------------------------------------------------------------------------

def _log_binom_pmf(k: int, n: int, p: float) -> float:
    if p <= 0.0:
        return 0.0 if k == 0 else -float("inf")
    if p >= 1.0:
        return 0.0 if k == n else -float("inf")
    return (
        math.lgamma(n + 1)
        - math.lgamma(k + 1)
        - math.lgamma(n - k + 1)
        + k * math.log(p)
        + (n - k) * math.log(1.0 - p)
    )


def _binom_cdf(k: int, n: int, p: float) -> float:
    total = 0.0
    for j in range(0, k + 1):
        lp = _log_binom_pmf(j, n, p)
        if lp > -700.0:
            total += math.exp(lp)
    return min(1.0, total)


def _clopper_pearson_upper(k: int, n: int, delta: float) -> float:
    """One-sided exact Clopper-Pearson upper bound U(k, n; delta)."""
    if k >= n:
        return 1.0
    if k == 0:
        return 1.0 - (delta ** (1.0 / n))
    lo, hi = k / n, 1.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if _binom_cdf(k, n, mid) > delta:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-12:
            break
    return hi


def role_stratified_crc_guard(
    role_records: Dict[str, Sequence[Tuple[float, int]]],
    role_budgets: Dict[str, float],
    claimed_agg_alpha: Optional[float] = None,
) -> Dict[str, Any]:
    """arXiv:2607.24343v2 Prop. 1 concentration-gap & Alg. 1 Eq. (5) role-stratified CRC."""
    if not role_records or not role_budgets:
        return {"status": "FAIL", "flags": ["EMPTY_ROLE_RECORDS"]}

    total_n = sum(len(v) for v in role_records.values())
    if total_n <= 0:
        return {"status": "FAIL", "flags": ["EMPTY_CALIBRATION_SET"]}

    flags: List[str] = []
    strata_out: Dict[str, Any] = {}
    pooled_roles: List[str] = []
    pooled_data: List[Tuple[float, int]] = []

    for role, recs in role_records.items():
        n_r = len(recs)
        alpha_r = role_budgets.get(role, 0.05)
        p_r = n_r / total_n
        floor_r = 1.0 / (n_r + 1)

        if claimed_agg_alpha is not None and p_r > 0.0:
            prop1_bound = claimed_agg_alpha / p_r
            if prop1_bound > alpha_r + 1e-12:
                flags.append(f"CONCENTRATION_GAP_EXCEEDS_BUDGET:{role}")

        if floor_r > alpha_r + 1e-12:
            pooled_roles.append(role)
            pooled_data.extend(recs)
            strata_out[role] = {
                "n": n_r,
                "p_r": round(p_r, 4),
                "floor": round(floor_r, 6),
                "alpha": alpha_r,
                "pooled": True,
                "tau_hat": None,
                "status": "POOLED_HIGH_RISK",
            }
            continue

        # Eq. (5): sup { tau : (k(tau) + 1) / (n_r + 1) <= alpha_r }
        sorted_recs = sorted(recs, key=lambda x: x[0])
        tau_hat = -float("inf")
        k_best = 0
        cum_viol = 0
        for score, viol in sorted_recs:
            cum_viol += 1 if viol else 0
            inflated = (cum_viol + 1.0) / (n_r + 1.0)
            if inflated <= alpha_r + 1e-12:
                tau_hat = score
                k_best = cum_viol

        strata_out[role] = {
            "n": n_r,
            "p_r": round(p_r, 4),
            "floor": round(floor_r, 6),
            "alpha": alpha_r,
            "pooled": False,
            "tau_hat": tau_hat if math.isfinite(tau_hat) else "-inf",
            "k": k_best,
            "inflated_risk": round((k_best + 1.0) / (n_r + 1.0), 6),
            "status": "PASS" if math.isfinite(tau_hat) else "FAIL_CLOSED",
        }

    if pooled_roles:
        n_pool = len(pooled_data)
        alpha_pool = min(role_budgets.get(r, 0.05) for r in pooled_roles)
        floor_pool = 1.0 / (n_pool + 1)
        if floor_pool > alpha_pool + 1e-12:
            strata_out["high_risk_pool"] = {
                "roles": pooled_roles,
                "n": n_pool,
                "floor": round(floor_pool, 6),
                "alpha": alpha_pool,
                "tau_hat": "-inf",
                "status": "FAIL_CLOSED_ESCALATE",
            }
        else:
            sorted_pool = sorted(pooled_data, key=lambda x: x[0])
            tau_p = -float("inf")
            k_p = 0
            cum_v = 0
            for score, viol in sorted_pool:
                cum_v += 1 if viol else 0
                if (cum_v + 1.0) / (n_pool + 1.0) <= alpha_pool + 1e-12:
                    tau_p = score
                    k_p = cum_v
            strata_out["high_risk_pool"] = {
                "roles": pooled_roles,
                "n": n_pool,
                "floor": round(floor_pool, 6),
                "alpha": alpha_pool,
                "tau_hat": tau_p if math.isfinite(tau_p) else "-inf",
                "k": k_p,
                "status": "PASS" if math.isfinite(tau_p) else "FAIL_CLOSED_ESCALATE",
            }

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "total_n": total_n,
        "pooled_roles": pooled_roles,
        "strata": strata_out,
    }


def simultaneous_cp_crc_guard(
    strata_counts: Dict[str, Tuple[int, int, float]],
    total_delta: float = 0.05,
    claimed_all_certifiable: Optional[bool] = None,
) -> Dict[str, Any]:
    """arXiv:2607.24343v2 Theorem 2 / Eq. (6) simultaneous Clopper-Pearson certificate.

    `strata_counts` maps stratum name -> (n_g, k_observed, alpha_g).
    """
    if not strata_counts or not (0.0 < total_delta < 1.0):
        return {"status": "FAIL", "flags": ["INVALID_CP_CRC_INPUTS"]}

    num_strata = len(strata_counts)
    delta_g = total_delta / num_strata
    results: Dict[str, Any] = {}
    all_certifiable = True
    flags: List[str] = []

    for name, (n_g, k_obs, alpha_g) in strata_counts.items():
        if n_g <= 0 or k_obs < 0 or k_obs > n_g or not (0.0 < alpha_g < 1.0):
            return {"status": "FAIL", "flags": [f"INVALID_STRATUM:{name}"]}
        u0 = _clopper_pearson_upper(0, n_g, delta_g)
        uk = _clopper_pearson_upper(k_obs, n_g, delta_g)
        certifiable = u0 <= alpha_g + 1e-12
        passes_k = uk <= alpha_g + 1e-12
        if not certifiable:
            all_certifiable = False
            flags.append(f"UNDERSAMPLED_FAIL_CLOSED:{name}")
        elif not passes_k:
            all_certifiable = False
            flags.append(f"CP_UPPER_EXCEEDS_ALPHA:{name}")

        results[name] = {
            "n_g": n_g,
            "k_obs": k_obs,
            "alpha_g": alpha_g,
            "delta_g": round(delta_g, 6),
            "u0": round(u0, 6),
            "uk": round(uk, 6),
            "certifiable": certifiable,
            "passes": passes_k,
        }

    if claimed_all_certifiable is not None and claimed_all_certifiable and (not all_certifiable):
        flags.append("FALSE_CERTIFICATION_ON_UNDERSAMPLED_STRATUM")

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "delta_g": round(delta_g, 6),
        "all_certifiable": all_certifiable,
        "strata": results,
    }


# ---------------------------------------------------------------------------
# Unified Wave 140 Dispatcher
# ---------------------------------------------------------------------------

def run_wave140_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Run all applicable Wave 140 (v10.127) guards on a structured payload."""
    results: Dict[str, Any] = {}
    if "b313_flex" in payload:
        results["b313_flex"] = b313_displacement_stress_guard(**payload["b313_flex"])
    if "b313_cantilever" in payload:
        results["b313_cantilever"] = b313_guided_cantilever_guard(**payload["b313_cantilever"])
    if "ieee1584_arc" in payload:
        results["ieee1584_arc"] = ieee1584_arc_flash_guard(**payload["ieee1584_arc"])
    if "ralph_lee_arc" in payload:
        results["ralph_lee_arc"] = ralph_lee_arc_flash_guard(**payload["ralph_lee_arc"])
    if "role_crc" in payload:
        results["role_crc"] = role_stratified_crc_guard(**payload["role_crc"])
    if "cp_crc" in payload:
        results["cp_crc"] = simultaneous_cp_crc_guard(**payload["cp_crc"])

    all_pass = all(r.get("status") == "PASS" for r in results.values())
    return {
        "wave": 140,
        "version": "v10.127",
        "overall_status": "PASS" if (results and all_pass) else "FAIL",
        "guards_run": len(results),
        "results": results,
    }


# ---------------------------------------------------------------------------
# 12 Deterministic Selftests
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    # 1. ASME B31.3 Benchmark 1 PASS (NPS 6 Sch 40 LR elbow, N=7000, S_E=19573.4, S_A=29725.0)
    r1 = b313_displacement_stress_guard(
        d_o_in=6.625, t_nom_in=0.280, r1_bend_in=9.0, s_c_psi=20000.0, s_h_psi=18900.0,
        n_cycles=7000.0, m_i_inlb=65000.0, m_o_inlb=35000.0, m_t_inlb=40000.0,
        s_l_psi=8500.0, edition="2020", claimed_s_e_psi=19573.4, claimed_s_a_psi=29725.0,
    )
    assert r1["status"] == "PASS" and abs(r1["s_e_psi"] - 19573.4) < 5.0 and abs(r1["i_i"] - 2.26557) < 1e-3, r1

    # 2. ASME B31.3 Benchmark 2 FAIL (N=100,000, omitted SIF + omitted f trap)
    r2 = b313_displacement_stress_guard(
        d_o_in=6.625, t_nom_in=0.280, r1_bend_in=9.0, s_c_psi=20000.0, s_h_psi=18900.0,
        n_cycles=100000.0, m_i_inlb=55000.0, m_o_inlb=25000.0, m_t_inlb=85000.0,
        edition="2020", claimed_s_e_psi=12274.8, claimed_s_a_psi=29725.0,
    )
    assert r2["status"] == "FAIL", r2
    assert "OMITTED_ELBOW_SIF_UNDERDESIGN" in r2["flags"], r2
    assert "OMITTED_CYCLE_REDUCTION_FACTOR_F" in r2["flags"], r2
    assert "SE_EXCEEDS_ALLOWABLE_SA" in r2["flags"], r2

    # 3. ASME B31.3 Guided Cantilever PASS vs FAIL (hot modulus E_h trap)
    r3_pass = b313_guided_cantilever_guard(
        e_c_psi=29.5e6, d_o_in=6.625, delta_in=0.65, length_ft=25.0, s_a_psi=29725.0,
        claimed_s_b_psi=4234.5,
    )
    assert r3_pass["status"] == "PASS" and abs(r3_pass["l_min_ft"] - 9.44) < 0.05, r3_pass
    r3_fail = b313_guided_cantilever_guard(
        e_c_psi=29.5e6, d_o_in=6.625, delta_in=1.0, length_ft=28.0, s_a_psi=17835.0,
        e_h_psi=24.0e6, claimed_s_b_psi=4225.1,
    )
    assert r3_fail["status"] == "FAIL" and "USED_HOT_MODULUS_EH_INSTEAD_OF_COLD_EC" in r3_fail["flags"], r3_fail

    # 4. IEEE 1584-2018 Annex D.2 PASS (I_arc_min governs: 12.705 cal/cm^2, Cat 3, AFB=2668.9 mm)
    r4 = ieee1584_arc_flash_guard(
        e_nom_cal_cm2=2.769, e_min_cal_cm2=12.705, working_dist_mm=609.6, distance_exp_x=1.598,
        claimed_e_cal_cm2=12.705, claimed_afb_mm=2668.9, claimed_ppe_cat="CAT_3",
    )
    assert r4["status"] == "PASS" and r4["governing_case"] == "I_ARC_MIN" and r4["ppe_category"] == "CAT_3", r4

    # 5. IEEE 1584-2018 FAIL (skipped I_arc_min + wrong 1/D^2 AFB trap)
    r5 = ieee1584_arc_flash_guard(
        e_nom_cal_cm2=2.769, e_min_cal_cm2=12.705, working_dist_mm=609.6, distance_exp_x=1.598,
        claimed_e_cal_cm2=2.769, claimed_afb_mm=1983.8, claimed_ppe_cat="CAT_1",
    )
    assert r5["status"] == "FAIL", r5
    assert "SKIPPED_I_ARC_MIN_SLOWER_CLEARING_TIME_TRAP" in r5["flags"], r5
    assert "WRONG_INVERSE_SQUARE_AFB_INSTEAD_OF_EXPONENT_X" in r5["flags"], r5
    assert "NFPA70E_PPE_CATEGORY_MISMATCH" in r5["flags"], r5

    # 6. Ralph Lee >15 kV PASS (34.5 kV, 20 kA, 0.25 s, 1524 mm -> 38.023 cal/cm^2, Cat 4, AFB=8578.6 mm)
    r6 = ralph_lee_arc_flash_guard(
        v_kv=34.5, i_bf_ka=20.0, t_sec=0.25, working_dist_mm=1524.0,
        claimed_e_cal_cm2=38.023, claimed_afb_mm=8578.6,
    )
    assert r6["status"] == "PASS" and r6["ppe_category"] == "CAT_4", r6

    # 7. Ralph Lee FAIL (4.184x J/cm^2-as-cal/cm^2 trap & 2.045x AFB /1.2 trap)
    r7 = ralph_lee_arc_flash_guard(
        v_kv=34.5, i_bf_ka=20.0, t_sec=0.25, working_dist_mm=1524.0,
        claimed_e_cal_cm2=159.088, claimed_afb_mm=17547.4,
    )
    assert r7["status"] == "FAIL", r7
    assert "RALPH_LEE_TREATED_J_CM2_AS_CAL_CM2_4_184X_TRAP" in r7["flags"], r7
    assert "RALPH_LEE_AFB_DIVIDED_BY_1_2_NOT_5_0208_2_045X_TRAP" in r7["flags"], r7

    # 8. Role-Stratified CRC PASS (rare credential role pooled -> FAIL_CLOSED_ESCALATE, no agg trap claimed)
    content_recs = [(0.1 + 0.001 * i, 0) for i in range(195)] + [(0.8 + 0.01 * i, 1) for i in range(5)]
    target_recs = [(0.1 + 0.001 * i, 0) for i in range(196)] + [(0.30, 1), (0.31, 1), (0.32, 1)]
    cred_recs = [(0.1 + 0.01 * i, 0) for i in range(8)] + [(0.32, 1), (0.40, 1)]
    r8 = role_stratified_crc_guard(
        {"content": content_recs, "target": target_recs, "credential": cred_recs},
        {"content": 0.05, "target": 0.02, "credential": 0.02},
    )
    assert r8["status"] == "PASS" and "credential" in r8["pooled_roles"], r8
    assert r8["strata"]["high_risk_pool"]["tau_hat"] == "-inf", r8

    # 9. Role-Stratified CRC FAIL (naive aggregate alpha=0.02 concentration-gap trap on target & credential)
    r9 = role_stratified_crc_guard(
        {"content": content_recs, "target": target_recs, "credential": cred_recs},
        {"content": 0.05, "target": 0.02, "credential": 0.02},
        claimed_agg_alpha=0.02,
    )
    assert r9["status"] == "FAIL" and "CONCENTRATION_GAP_EXCEEDS_BUDGET:credential" in r9["flags"], r9

    # 10. Simultaneous Clopper-Pearson PASS (target n=350, k=1, alpha=0.02, delta=0.05)
    r10 = simultaneous_cp_crc_guard({"target": (350, 1, 0.02)}, total_delta=0.05, claimed_all_certifiable=True)
    assert r10["status"] == "PASS" and r10["all_certifiable"], r10

    # 11. Simultaneous Clopper-Pearson FAIL (credential n=91, k=0, alpha=0.01 -> U0=0.03973 > 0.01)
    r11 = simultaneous_cp_crc_guard(
        {"target": (350, 1, 0.02), "credential": (91, 0, 0.01)},
        total_delta=0.05, claimed_all_certifiable=True,
    )
    assert r11["status"] == "FAIL", r11
    assert "UNDERSAMPLED_FAIL_CLOSED:credential" in r11["flags"], r11
    assert abs(r11["strata"]["credential"]["u0"] - 0.03973) < 1e-4, r11

    # 12. Unified Wave 140 Dispatcher PASS across all 6 guards
    r12 = run_wave140_guards({
        "b313_flex": {"d_o_in": 6.625, "t_nom_in": 0.280, "r1_bend_in": 9.0, "s_c_psi": 20000.0, "s_h_psi": 18900.0, "n_cycles": 7000.0, "m_i_inlb": 65000.0, "m_o_inlb": 35000.0, "m_t_inlb": 40000.0},
        "b313_cantilever": {"e_c_psi": 29.5e6, "d_o_in": 6.625, "delta_in": 0.65, "length_ft": 25.0, "s_a_psi": 29725.0},
        "ieee1584_arc": {"e_nom_cal_cm2": 2.769, "e_min_cal_cm2": 12.705, "working_dist_mm": 609.6, "distance_exp_x": 1.598},
        "ralph_lee_arc": {"v_kv": 34.5, "i_bf_ka": 20.0, "t_sec": 0.25, "working_dist_mm": 1524.0},
        "role_crc": {"role_records": {"content": content_recs, "target": target_recs}, "role_budgets": {"content": 0.05, "target": 0.02}},
        "cp_crc": {"strata_counts": {"target": (350, 1, 0.02)}, "total_delta": 0.05},
    })
    assert r12["overall_status"] == "PASS" and r12["guards_run"] == 6, r12
    print("WAVE140_SELFTESTS_PASS: 12/12")


if __name__ == "__main__":
    _run_selftests()
