"""APEX-HERMES v10.137 (Wave 150) — Deterministic Engineering & Verification Guards.

Pure Python stdlib guards synthesized from non-Kaggle standards & late-2026 arXiv:
1. ASHRAE Fundamentals Ch. 21 Rectangular Duct Friction (Huebscher De vs Dh pairing + Colebrook-White / Altshul-Tsal)
2. AMCA 201 Fan Affinity Laws with Air-Density Correction & Drive Efficiency Chain
3. AISC 360-22 §J3.9 / §J3.10 Slip-Critical Bolts with Combined Tension Reduction (k_sc)
4. AISC Steel Construction Manual Part 9 T-Stub / Hanger Flange Prying Action
5. EviMAD (arXiv:2612.15896, Dec 2026) Dempster-Shafer Evidential Aggregation + Yager K=1 Fallback
6. EviMAD (arXiv:2612.15896, Dec 2026) Leave-One-Out Information Gain & Dissent-Preserving Trust Update
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. ASHRAE Fundamentals Ch. 21 — Rectangular Duct Friction Guard
# ---------------------------------------------------------------------------

def _colebrook_white_f(reynolds: float, rel_roughness: float, tol: float = 1e-12, max_iter: int = 100) -> float:
    """Solve Colebrook-White 1/sqrt(f) = -2*log10((eps/D)/3.7 + 2.51/(Re*sqrt(f)))."""
    if reynolds <= 0.0:
        raise ValueError("Reynolds number must be positive.")
    if reynolds < 2300.0:
        return 64.0 / reynolds
    # Initial guess via Haaland
    inv_sqrt_f = -1.8 * math.log10((rel_roughness / 3.7) ** 1.11 + 6.9 / reynolds)
    f = 1.0 / (inv_sqrt_f * inv_sqrt_f)
    for _ in range(max_iter):
        rhs = -2.0 * math.log10(rel_roughness / 3.7 + 2.51 / (reynolds * math.sqrt(f)))
        f_next = 1.0 / (rhs * rhs)
        if abs(f_next - f) <= tol:
            return f_next
        f = f_next
    return f


def _altshul_tsal_f(reynolds: float, rel_roughness: float) -> float:
    """ASHRAE Ch. 21 explicit Altshul-Tsal friction factor."""
    if reynolds <= 0.0:
        raise ValueError("Reynolds number must be positive.")
    if reynolds < 2300.0:
        return 64.0 / reynolds
    f_prime = 0.11 * (rel_roughness + 68.0 / reynolds) ** 0.25
    return f_prime if f_prime >= 0.018 else 0.85 * f_prime + 0.0028


def ashrae_duct_friction_guard(
    width_m: float,
    height_m: float,
    flow_m3_s: float,
    length_m: float,
    rho_kg_m3: float = 1.20,
    roughness_m: float = 0.00015,
    nu_m2_s: float = 1.50e-5,
    reported_dp_pa: Optional[float] = None,
    rel_tol: float = 0.05,
) -> Dict[str, Any]:
    """Audit rectangular duct friction loss and detect De/Dh velocity-pairing traps."""
    if min(width_m, height_m, flow_m3_s, length_m, rho_kg_m3, nu_m2_s) <= 0.0 or roughness_m < 0.0:
        raise ValueError("All geometric, flow, and fluid parameters must be positive (roughness >= 0).")

    area_rect = width_m * height_m
    v_rect = flow_m3_s / area_rect
    d_h = 2.0 * width_m * height_m / (width_m + height_m)
    d_e = 1.30 * ((width_m * height_m) ** 0.625) / ((width_m + height_m) ** 0.25)
    v_e = flow_m3_s / (math.pi * d_e * d_e / 4.0)

    # Consistent pair 1: Dh + V_rect (Darcy-Weisbach direct)
    re_dh = v_rect * d_h / nu_m2_s
    f_dh_cw = _colebrook_white_f(re_dh, roughness_m / d_h)
    f_dh_at = _altshul_tsal_f(re_dh, roughness_m / d_h)
    dp_dh_cw = f_dh_cw * (length_m / d_h) * (0.5 * rho_kg_m3 * v_rect * v_rect)
    dp_dh_at = f_dh_at * (length_m / d_h) * (0.5 * rho_kg_m3 * v_rect * v_rect)

    # Consistent pair 2: De + V_e (Huebscher equal-friction equivalent round duct)
    re_de = v_e * d_e / nu_m2_s
    f_de_cw = _colebrook_white_f(re_de, roughness_m / d_e)
    dp_de_cw = f_de_cw * (length_m / d_e) * (0.5 * rho_kg_m3 * v_e * v_e)

    # Classic mismatched traps
    re_trap_de_vrect = v_rect * d_e / nu_m2_s
    f_trap_de_vrect = _colebrook_white_f(re_trap_de_vrect, roughness_m / d_e)
    dp_trap_de_vrect = f_trap_de_vrect * (length_m / d_e) * (0.5 * rho_kg_m3 * v_rect * v_rect)

    re_trap_dh_ve = v_e * d_h / nu_m2_s
    f_trap_dh_ve = _colebrook_white_f(re_trap_dh_ve, roughness_m / d_h)
    dp_trap_dh_ve = f_trap_dh_ve * (length_m / d_h) * (0.5 * rho_kg_m3 * v_e * v_e)

    v_round_dh = flow_m3_s / (math.pi * d_h * d_h / 4.0)
    re_trap_round_dh = v_round_dh * d_h / nu_m2_s
    f_trap_round_dh = _colebrook_white_f(re_trap_round_dh, roughness_m / d_h)
    dp_trap_round_dh = f_trap_round_dh * (length_m / d_h) * (0.5 * rho_kg_m3 * v_round_dh * v_round_dh)

    traps = {
        "De_with_Vrect_pairing_trap": dp_trap_de_vrect,
        "Dh_with_Ve_pairing_trap": dp_trap_dh_ve,
        "Dh_as_round_duct_trap": dp_trap_round_dh,
    }

    status = "PASS"
    detected_trap: Optional[str] = None
    rel_err_dh: Optional[float] = None
    rel_err_de: Optional[float] = None
    if reported_dp_pa is not None:
        rel_err_dh = abs(reported_dp_pa - dp_dh_cw) / dp_dh_cw
        rel_err_de = abs(reported_dp_pa - dp_de_cw) / dp_de_cw
        if min(rel_err_dh, rel_err_de) > rel_tol:
            status = "FAIL"
            best_trap = min(traps.items(), key=lambda kv: abs(reported_dp_pa - kv[1]) / kv[1])
            if abs(reported_dp_pa - best_trap[1]) / best_trap[1] <= 0.03:
                detected_trap = best_trap[0]

    return {
        "status": status,
        "v_rect_m_s": round(v_rect, 6),
        "d_h_m": round(d_h, 6),
        "d_e_m": round(d_e, 6),
        "v_e_m_s": round(v_e, 6),
        "re_dh": round(re_dh, 2),
        "f_dh_colebrook": round(f_dh_cw, 6),
        "dp_dh_colebrook_pa": round(dp_dh_cw, 4),
        "dp_dh_altshul_tsal_pa": round(dp_dh_at, 4),
        "dp_de_colebrook_pa": round(dp_de_cw, 4),
        "trap_values_pa": {k: round(v, 4) for k, v in traps.items()},
        "detected_trap": detected_trap,
        "rel_err_vs_dh": None if rel_err_dh is None else round(rel_err_dh, 6),
        "rel_err_vs_de": None if rel_err_de is None else round(rel_err_de, 6),
    }


# ---------------------------------------------------------------------------
# 2. AMCA 201 — Fan Affinity Laws & Density/Efficiency Guard
# ---------------------------------------------------------------------------

def amca_fan_affinity_guard(
    q1_m3_s: float,
    dp1_pa: float,
    speed_ratio: float,
    density_ratio: float = 1.0,
    eta_fan: float = 0.72,
    eta_drive: float = 0.95,
    reported_dp2_pa: Optional[float] = None,
    reported_power2_kw: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify AMCA 201 fan affinity scaling (Q ~ N, dP ~ N^2*rho, W ~ N^3*rho) and drive chain."""
    if min(q1_m3_s, dp1_pa, speed_ratio, density_ratio, eta_fan, eta_drive) <= 0.0:
        raise ValueError("All flow, pressure, ratio, and efficiency inputs must be positive.")
    if eta_fan > 1.0 or eta_drive > 1.0:
        raise ValueError("Efficiencies must be in (0, 1].")

    q2 = q1_m3_s * speed_ratio
    dp2 = dp1_pa * (speed_ratio ** 2) * density_ratio
    w_air_1 = (q1_m3_s * dp1_pa) / 1000.0
    w_fan_1 = w_air_1 / eta_fan
    w_input_1 = w_fan_1 / eta_drive

    w_air_2 = (q2 * dp2) / 1000.0
    w_fan_2 = w_air_2 / eta_fan
    w_input_2 = w_fan_2 / eta_drive

    power_traps = {
        "omitted_density_ratio_trap": w_input_1 * (speed_ratio ** 3),
        "quadratic_power_law_trap": w_input_1 * (speed_ratio ** 2) * density_ratio,
        "linear_power_law_trap": w_input_1 * speed_ratio * density_ratio,
        "omitted_drive_efficiency_trap": w_fan_2,
    }
    dp_no_density = dp1_pa * (speed_ratio ** 2)

    status = "PASS"
    detected_traps: List[str] = []

    if reported_dp2_pa is not None:
        if abs(reported_dp2_pa - dp2) / dp2 > rel_tol:
            status = "FAIL"
            if abs(reported_dp2_pa - dp_no_density) / dp_no_density <= 0.02:
                detected_traps.append("omitted_density_ratio_on_dp_trap")

    if reported_power2_kw is not None:
        if abs(reported_power2_kw - w_input_2) / w_input_2 > rel_tol:
            status = "FAIL"
            best_trap = min(power_traps.items(), key=lambda kv: abs(reported_power2_kw - kv[1]) / kv[1])
            if abs(reported_power2_kw - best_trap[1]) / best_trap[1] <= 0.02:
                detected_traps.append(best_trap[0])

    return {
        "status": status,
        "q2_m3_s": round(q2, 4),
        "dp2_pa": round(dp2, 4),
        "w_input_1_kw": round(w_input_1, 4),
        "w_fan_2_kw": round(w_fan_2, 4),
        "w_input_2_kw": round(w_input_2, 4),
        "power_scale_factor": round((speed_ratio ** 3) * density_ratio, 6),
        "trap_values_kw": {k: round(v, 4) for k, v in power_traps.items()},
        "detected_traps": detected_traps,
    }


# ---------------------------------------------------------------------------
# 3. AISC 360-22 §J3.9 / §J3.10 — Slip-Critical Bolts & Combined Tension Guard
# ---------------------------------------------------------------------------

_SLIP_MU = {"A": 0.30, "B": 0.50}
_SLIP_PHI = {"STD": 1.00, "SSLT": 1.00, "OVS": 0.85, "SSLP": 0.85, "LSL": 0.70}


def aisc360_22_slip_critical_guard(
    n_bolts: int,
    tb_kips: float,
    n_slip_planes: int = 1,
    faying_class: str = "A",
    hole_type: str = "STD",
    n_fillers: int = 0,
    tu_total_kips: float = 0.0,
    du: float = 1.13,
    reported_phi_rn_group_kips: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify AISC 360-22 §J3.9 Eq. J3-4 & §J3.10 Eq. J3-5a combined tension-slip reduction."""
    if n_bolts <= 0 or tb_kips <= 0.0 or n_slip_planes <= 0 or tu_total_kips < 0.0:
        raise ValueError("Bolt count, Tb, and slip planes must be positive; Tu >= 0.")
    faying_key = faying_class.upper()
    hole_key = hole_type.upper()
    if faying_key not in _SLIP_MU:
        raise ValueError(f"Unsupported faying_class '{faying_class}'; expected 'A' or 'B'.")
    if hole_key not in _SLIP_PHI:
        raise ValueError(f"Unsupported hole_type '{hole_type}'; expected one of {sorted(_SLIP_PHI)}.")

    mu = _SLIP_MU[faying_key]
    phi = _SLIP_PHI[hole_key]
    hf = 1.00 if n_fillers <= 1 else 0.85

    rn_bolt = mu * du * hf * tb_kips * n_slip_planes
    phi_rn_no_tension_group = phi * rn_bolt * n_bolts

    denom = du * tb_kips * n_bolts
    k_sc = max(0.0, 1.0 - tu_total_kips / denom) if tu_total_kips > 0.0 else 1.0
    phi_rn_group = phi_rn_no_tension_group * k_sc
    phi_rn_per_bolt = phi_rn_group / n_bolts

    traps = {
        "omitted_ksc_tension_reduction_trap": phi_rn_no_tension_group,
        "wrong_class_B_mu_on_class_A_trap": (
            phi * (_SLIP_MU["B"] * du * hf * tb_kips * n_slip_planes) * n_bolts * k_sc
            if faying_key == "A"
            else phi * (_SLIP_MU["A"] * du * hf * tb_kips * n_slip_planes) * n_bolts * k_sc
        ),
        "wrong_phi_075_bearing_instead_of_slip_trap": 0.75 * rn_bolt * n_bolts * k_sc,
    }

    status = "PASS"
    detected_trap: Optional[str] = None
    if reported_phi_rn_group_kips is not None:
        if phi_rn_group == 0.0:
            if abs(reported_phi_rn_group_kips) > 1e-6:
                status = "FAIL"
        elif abs(reported_phi_rn_group_kips - phi_rn_group) / phi_rn_group > rel_tol:
            status = "FAIL"
            valid_traps = [(k, v) for k, v in traps.items() if v > 0.0]
            best_trap = min(valid_traps, key=lambda kv: abs(reported_phi_rn_group_kips - kv[1]) / kv[1])
            if abs(reported_phi_rn_group_kips - best_trap[1]) / best_trap[1] <= 0.02:
                detected_trap = best_trap[0]

    return {
        "status": status,
        "mu": mu,
        "phi": phi,
        "h_f": hf,
        "k_sc": round(k_sc, 6),
        "phi_rn_no_tension_group_kips": round(phi_rn_no_tension_group, 4),
        "phi_rn_group_kips": round(phi_rn_group, 4),
        "phi_rn_per_bolt_kips": round(phi_rn_per_bolt, 4),
        "trap_values_kips": {k: round(v, 4) for k, v in traps.items()},
        "detected_trap": detected_trap,
    }


# ---------------------------------------------------------------------------
# 4. AISC Steel Construction Manual Part 9 — T-Stub Prying Action Guard
# ---------------------------------------------------------------------------

def aisc_part9_prying_action_guard(
    bf_in: float,
    tw_in: float,
    g_in: float,
    p_in: float,
    t_flange_in: float,
    db_in: float,
    d_hole_in: float,
    fnt_ksi: float,
    fu_flange_ksi: float,
    fy_flange_ksi: float = 50.0,
    phi_t: float = 0.75,
    phi_b: float = 0.90,
    reported_ta_kips: Optional[float] = None,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """Verify AISC Manual Part 9 prying action (1.25b cap, b'=b-db/2, a'=a+db/2, Fu)."""
    if min(bf_in, tw_in, g_in, p_in, t_flange_in, db_in, d_hole_in, fnt_ksi, fu_flange_ksi) <= 0.0:
        raise ValueError("All geometric and strength inputs must be positive.")
    if g_in <= tw_in or bf_in <= g_in or d_hole_in >= p_in:
        raise ValueError("Invalid T-stub geometry: require tw < g < bf and d_hole < p.")

    ab = math.pi * (db_in ** 2) / 4.0
    b_bolt = phi_t * fnt_ksi * ab

    def _solve_prying(a_val: float, b_val: float, use_prime: bool, f_mat: float) -> Tuple[float, float, float, float]:
        b_eff = (b_val - db_in / 2.0) if use_prime else b_val
        a_eff = (a_val + db_in / 2.0) if use_prime else a_val
        rho = b_eff / a_eff
        delta = 1.0 - d_hole_in / p_in
        tc = math.sqrt((4.0 * b_bolt * b_eff) / (phi_b * p_in * f_mat))
        if t_flange_in >= tc:
            return b_bolt, 0.0, tc, 0.0
        alpha_raw = ((tc / t_flange_in) ** 2 - 1.0) / (delta * (1.0 + rho))
        alpha_p = max(0.0, min(1.0, alpha_raw))
        ta = b_bolt * ((t_flange_in / tc) ** 2) * (1.0 + delta * alpha_p)
        q_pry = b_bolt - ta
        return ta, q_pry, tc, alpha_p

    b = (g_in - tw_in) / 2.0
    a_raw = (bf_in - g_in) / 2.0
    a_cap = min(a_raw, 1.25 * b)
    cap_active = a_raw > 1.25 * b + 1e-12

    ta, q_pry, tc, alpha_p = _solve_prying(a_cap, b, True, fu_flange_ksi)
    ta_no_cap, _, _, _ = _solve_prying(a_raw, b, True, fu_flange_ksi)
    ta_unreduced, _, _, _ = _solve_prying(a_cap, b, False, fu_flange_ksi)
    ta_fy_trap, _, _, _ = _solve_prying(a_cap, b, True, fy_flange_ksi)

    traps = {
        "ignored_prying_action_trap": b_bolt,
        "omitted_125b_cap_trap": ta_no_cap,
        "unreduced_b_a_without_db_half_trap": ta_unreduced,
        "fy_instead_of_fu_trap": ta_fy_trap,
    }

    status = "PASS"
    detected_trap: Optional[str] = None
    if reported_ta_kips is not None:
        if abs(reported_ta_kips - ta) / ta > rel_tol:
            status = "FAIL"
            best_trap = min(traps.items(), key=lambda kv: abs(reported_ta_kips - kv[1]) / kv[1])
            if abs(reported_ta_kips - best_trap[1]) / best_trap[1] <= 0.015:
                detected_trap = best_trap[0]

    return {
        "status": status,
        "b_bolt_kips": round(b_bolt, 4),
        "b_in": round(b, 6),
        "a_raw_in": round(a_raw, 6),
        "a_capped_in": round(a_cap, 6),
        "cap_125b_active": cap_active,
        "t_c_in": round(tc, 4),
        "alpha_prime": round(alpha_p, 4),
        "t_a_kips": round(ta, 4),
        "prying_force_q_kips": round(q_pry, 4),
        "prying_pct_of_ta": round(100.0 * q_pry / ta, 2) if ta > 0.0 else 0.0,
        "trap_values_kips": {k: round(v, 4) for k, v in traps.items()},
        "detected_trap": detected_trap,
    }


# ---------------------------------------------------------------------------
# 5. EviMAD (arXiv:2612.15896) — Dempster-Shafer Evidential Aggregation Guard
# ---------------------------------------------------------------------------

def _discount_bpa(confidences: Sequence[float], weight: float, quality: float) -> Tuple[List[float], float]:
    """Eqs. (3)-(6): Build restricted BPA and apply discounting d_i = w_i * q_i."""
    if not confidences:
        raise ValueError("Confidence vector must be non-empty.")
    if any(c < -1e-12 or c > 1.0 + 1e-12 for c in confidences):
        raise ValueError("Each confidence must be in [0, 1].")
    total_c = sum(confidences)
    if total_c > 1.0 + 1e-9:
        raise ValueError(f"BPA violation: sum(c) = {total_c:.6f} > 1.0.")
    if not (0.0 <= weight <= 1.0 and 0.0 <= quality <= 1.0):
        raise ValueError("Weight and referee quality must be in [0, 1].")

    d = weight * quality
    singletons = [d * max(0.0, c) for c in confidences]
    theta_mass = 1.0 - sum(singletons)
    return singletons, max(0.0, theta_mass)


def _dempster_combine_pair(
    m1: Tuple[List[float], float],
    m2: Tuple[List[float], float],
    eps: float = 1e-12,
) -> Tuple[Tuple[List[float], float], float, bool]:
    """Eqs. (8)-(9) & Eq. (17) Yager complete-conflict fallback for restricted BPAs."""
    s1, t1 = m1
    s2, t2 = m2
    k_len = len(s1)
    conflict = 0.0
    for i in range(k_len):
        for j in range(k_len):
            if i != j:
                conflict += s1[i] * s2[j]

    denom = 1.0 - conflict
    if abs(denom) <= eps:
        return ([0.0] * k_len, 1.0), conflict, True

    combined_s = [(s1[i] * s2[i] + s1[i] * t2 + t1 * s2[i]) / denom for i in range(k_len)]
    combined_t = (t1 * t2) / denom
    return (combined_s, combined_t), conflict, False


def _pignistic_and_entropy(bpa: Tuple[List[float], float]) -> Tuple[List[float], float]:
    """Eq. (10) Pignistic transformation BetP and Shannon entropy (natural log)."""
    singletons, theta_mass = bpa
    k_len = len(singletons)
    betp = [s + theta_mass / k_len for s in singletons]
    entropy = -sum(p * math.log(p) for p in betp if p > 0.0)
    return betp, entropy


def evimad_dempster_aggregation_guard(
    hypotheses: Sequence[str],
    agents: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Run EviMAD (arXiv:2612.15896) evidential discounting, Dempster fusion, Yager fallback & BetP."""
    k_len = len(hypotheses)
    if k_len < 2 or not agents:
        raise ValueError("Require at least 2 hypotheses and 1 agent.")

    discounted: List[Tuple[List[float], float]] = []
    naive_votes: Dict[str, int] = {h: 0 for h in hypotheses}

    for ag in agents:
        confs = ag["confidences"]
        if len(confs) != k_len:
            raise ValueError("Agent confidence vector length must match hypotheses.")
        w = float(ag.get("weight", 0.5))
        q = float(ag["quality"])
        discounted.append(_discount_bpa(confs, w, q))
        top_idx = max(range(k_len), key=lambda idx: confs[idx])
        naive_votes[hypotheses[top_idx]] += 1

    acc = discounted[0]
    step_conflicts: List[float] = []
    yager_triggered = False
    for nxt in discounted[1:]:
        acc, k_val, yager = _dempster_combine_pair(acc, nxt)
        step_conflicts.append(round(k_val, 6))
        if yager:
            yager_triggered = True

    betp, entropy = _pignistic_and_entropy(acc)
    max_p = max(betp)
    top_indices = [i for i, p in enumerate(betp) if abs(p - max_p) <= 1e-12]
    decision = hypotheses[top_indices[0]] if len(top_indices) == 1 else "UNDECIDED"

    max_votes = max(naive_votes.values())
    maj_leaders = [h for h, v in naive_votes.items() if v == max_votes]
    naive_majority = maj_leaders[0] if len(maj_leaders) == 1 else "UNDECIDED"
    majority_overturned = (
        decision != "UNDECIDED" and naive_majority != "UNDECIDED" and decision != naive_majority
    )

    return {
        "status": "YAGER_FALLBACK" if yager_triggered else ("UNDECIDED" if decision == "UNDECIDED" else "PASS"),
        "decision": decision,
        "naive_majority": naive_majority,
        "majority_overturned": majority_overturned,
        "yager_conflict_triggered": yager_triggered,
        "step_conflicts": step_conflicts,
        "m_global_singletons": {hypotheses[i]: round(acc[0][i], 6) for i in range(k_len)},
        "m_global_theta": round(acc[1], 6),
        "betp": {hypotheses[i]: round(betp[i], 6) for i in range(k_len)},
        "entropy_nats": round(entropy, 6),
    }


# ---------------------------------------------------------------------------
# 6. EviMAD (arXiv:2612.15896) — Leave-One-Out Trust Evolution Guard
# ---------------------------------------------------------------------------

def evimad_loo_trust_update_guard(
    hypotheses: Sequence[str],
    agents: Sequence[Dict[str, Any]],
    eta_c: float = 0.05,
    eta_w: float = 0.40,
    eta_d: float = 0.05,
    tau: float = 0.80,
) -> Dict[str, Any]:
    """Compute EviMAD Eqs. (12)-(16) LOO information gain and dissent-preserving trust weights."""
    if len(agents) < 2:
        raise ValueError("LOO trust evolution requires at least 2 agents.")
    global_res = evimad_dempster_aggregation_guard(hypotheses, agents)
    k_len = len(hypotheses)
    discounted = [
        _discount_bpa(ag["confidences"], float(ag.get("weight", 0.5)), float(ag["quality"]))
        for ag in agents
    ]

    # Exact global entropy (unrounded)
    acc_all = discounted[0]
    for nxt in discounted[1:]:
        acc_all, _, _ = _dempster_combine_pair(acc_all, nxt)
    _, h_global = _pignistic_and_entropy(acc_all)

    updates: List[Dict[str, Any]] = []
    dissent_preserved: List[str] = []

    for idx, ag in enumerate(agents):
        ag_id = str(ag.get("id", f"agent_{idx + 1}"))
        w_prev = float(ag.get("weight", 0.5))
        q_i = float(ag["quality"])

        others = [discounted[j] for j in range(len(agents)) if j != idx]
        acc_loo = others[0]
        for nxt in others[1:]:
            acc_loo, _, _ = _dempster_combine_pair(acc_loo, nxt)
        _, h_loo = _pignistic_and_entropy(acc_loo)

        delta_i = h_loo - h_global
        if delta_i > 0.0:
            delta_w = eta_c
            branch = "CONVERGENT_GAIN"
        elif delta_i < 0.0 and q_i >= tau:
            delta_w = eta_w
            branch = "HIGH_QUALITY_DISSENT_PRESERVED"
            dissent_preserved.append(ag_id)
        else:
            delta_w = -eta_d
            branch = "LOW_QUALITY_PENALIZED"

        w_next = max(0.0, min(1.0, w_prev + delta_w))
        updates.append({
            "id": ag_id,
            "w_prev": round(w_prev, 6),
            "quality": round(q_i, 6),
            "delta_info_nats": round(delta_i, 6),
            "delta_w": round(delta_w, 6),
            "w_next": round(w_next, 6),
            "branch": branch,
        })

    return {
        "status": "PASS",
        "global_decision": global_res["decision"],
        "h_global_nats": round(h_global, 6),
        "dissent_preserved_agents": dissent_preserved,
        "agent_updates": updates,
    }


def run_wave150_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified dispatcher for Wave 150 (v10.137) deterministic guards."""
    results: Dict[str, Any] = {}
    if "ashrae_duct" in payload:
        results["ashrae_duct"] = ashrae_duct_friction_guard(**payload["ashrae_duct"])
    if "amca_fan" in payload:
        results["amca_fan"] = amca_fan_affinity_guard(**payload["amca_fan"])
    if "aisc_slip" in payload:
        results["aisc_slip"] = aisc360_22_slip_critical_guard(**payload["aisc_slip"])
    if "aisc_prying" in payload:
        results["aisc_prying"] = aisc_part9_prying_action_guard(**payload["aisc_prying"])
    if "evimad_agg" in payload:
        results["evimad_agg"] = evimad_dempster_aggregation_guard(**payload["evimad_agg"])
    if "evimad_loo" in payload:
        results["evimad_loo"] = evimad_loo_trust_update_guard(**payload["evimad_loo"])
    return results


# ---------------------------------------------------------------------------
# 12 Deterministic Unit Selftests
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    # T1: ASHRAE BM1 PASS (1200x300 mm 4:1 galvanized duct, Dh+V_rect = 129.6528 Pa)
    r1 = ashrae_duct_friction_guard(1.2, 0.3, 4.0, 50.0, reported_dp_pa=129.65)
    assert r1["status"] == "PASS"
    assert abs(r1["dp_dh_colebrook_pa"] - 129.6528) < 0.05
    assert abs(r1["dp_de_colebrook_pa"] - 132.9441) < 0.05

    # T2: ASHRAE BM1 TRAP (De + V_rect mismatch = 94.9984 Pa, -26.73%)
    r2 = ashrae_duct_friction_guard(1.2, 0.3, 4.0, 50.0, reported_dp_pa=95.0)
    assert r2["status"] == "FAIL"
    assert r2["detected_trap"] == "De_with_Vrect_pairing_trap"

    # T3: AMCA 201 BM2 PASS (speed +20%, 1500m altitude rho=0.836 -> 1203.84 Pa, 8.4480 kW)
    r3 = amca_fan_affinity_guard(4.0, 1000.0, 1.20, 0.836, 0.72, 0.95, 1203.84, 8.4480)
    assert r3["status"] == "PASS"
    assert abs(r3["dp2_pa"] - 1203.84) < 1e-3
    assert abs(r3["w_input_2_kw"] - 8.4480) < 1e-3

    # T4: AMCA 201 BM2 TRAP (omitted density ratio -> 1440 Pa & 10.1053 kW, +19.62%)
    r4 = amca_fan_affinity_guard(4.0, 1000.0, 1.20, 0.836, 0.72, 0.95, 1440.0, 10.1053)
    assert r4["status"] == "FAIL"
    assert "omitted_density_ratio_on_dp_trap" in r4["detected_traps"]
    assert "omitted_density_ratio_trap" in r4["detected_traps"]

    # T5: AISC 360-22 §J3.9/J3.10 BM1 PASS (4 x 7/8" A325, Class A, ns=2, Tu=60 -> 69.7680 kips)
    r5 = aisc360_22_slip_critical_guard(4, 39.0, 2, "A", "STD", 0, 60.0, reported_phi_rn_group_kips=69.77)
    assert r5["status"] == "PASS"
    assert abs(r5["k_sc"] - 0.659632) < 1e-4
    assert abs(r5["phi_rn_group_kips"] - 69.7680) < 0.01

    # T6: AISC 360-22 §J3.10 BM1 TRAP (omitted k_sc -> 105.7680 kips, +51.60%)
    r6 = aisc360_22_slip_critical_guard(4, 39.0, 2, "A", "STD", 0, 60.0, reported_phi_rn_group_kips=105.77)
    assert r6["status"] == "FAIL"
    assert r6["detected_trap"] == "omitted_ksc_tension_reduction_trap"

    # T7: AISC Part 9 Prying BM2 PASS (WT-stub, 1.25b cap active -> Ta=34.6206 kips, Q=5.9685)
    r7 = aisc_part9_prying_action_guard(8.0, 0.375, 3.5, 3.0, 0.75, 0.875, 0.9375, 90.0, 65.0, reported_ta_kips=34.62)
    assert r7["status"] == "PASS"
    assert r7["cap_125b_active"] is True
    assert abs(r7["t_a_kips"] - 34.6206) < 0.01
    assert abs(r7["prying_force_q_kips"] - 5.9685) < 0.01

    # T8: AISC Part 9 Prying BM2 TRAP (ignored prying -> 40.5891 kips, +17.24%)
    r8 = aisc_part9_prying_action_guard(8.0, 0.375, 3.5, 3.0, 0.75, 0.875, 0.9375, 90.0, 65.0, reported_ta_kips=40.59)
    assert r8["status"] == "FAIL"
    assert r8["detected_trap"] == "ignored_prying_action_trap"

    # T9: EviMAD Case 1 PASS (Majority-incorrect 2-vs-1 recovery -> overturns B to A)
    agents_c1 = [
        {"id": "a1", "weight": 0.5, "quality": 0.25, "confidences": [0.05, 0.80]},
        {"id": "a2", "weight": 0.5, "quality": 0.30, "confidences": [0.05, 0.80]},
        {"id": "a3", "weight": 0.5, "quality": 0.95, "confidences": [0.85, 0.05]},
    ]
    r9 = evimad_dempster_aggregation_guard(["A", "B"], agents_c1)
    assert r9["status"] == "PASS"
    assert r9["decision"] == "A"
    assert r9["majority_overturned"] is True
    assert abs(r9["betp"]["A"] - 0.601171) < 1e-4

    # T10: EviMAD Case 2 TRAP (Complete conflict K=1 -> Yager fallback m(Theta)=1.0, UNDECIDED)
    agents_c2 = [
        {"id": "a1", "weight": 1.0, "quality": 1.0, "confidences": [1.0, 0.0]},
        {"id": "a2", "weight": 1.0, "quality": 1.0, "confidences": [0.0, 1.0]},
    ]
    r10 = evimad_dempster_aggregation_guard(["A", "B"], agents_c2)
    assert r10["status"] == "YAGER_FALLBACK"
    assert r10["yager_conflict_triggered"] is True
    assert r10["m_global_theta"] == 1.0
    assert r10["decision"] == "UNDECIDED"

    # T11: EviMAD Case 3a (High-quality dissent preservation -> a3 boosted 0.50 -> 0.90)
    agents_c3a = [
        {"id": "a1", "weight": 0.5, "quality": 0.70, "confidences": [0.0, 0.90]},
        {"id": "a2", "weight": 0.5, "quality": 0.70, "confidences": [0.0, 0.90]},
        {"id": "a3", "weight": 0.5, "quality": 0.85, "confidences": [0.90, 0.0]},
    ]
    r11 = evimad_loo_trust_update_guard(["A", "B"], agents_c3a)
    assert r11["dissent_preserved_agents"] == ["a3"]
    assert abs(r11["agent_updates"][2]["w_next"] - 0.90) < 1e-6

    # T12: EviMAD Case 3b + unified dispatcher (Low-quality dissent penalized -> a3 dropped 0.50 -> 0.45)
    agents_c3b = [
        {"id": "a1", "weight": 0.5, "quality": 0.70, "confidences": [0.0, 0.90]},
        {"id": "a2", "weight": 0.5, "quality": 0.70, "confidences": [0.0, 0.90]},
        {"id": "a3", "weight": 0.5, "quality": 0.40, "confidences": [0.90, 0.0]},
    ]
    r12 = run_wave150_guards({"evimad_loo": {"hypotheses": ["A", "B"], "agents": agents_c3b}})
    assert r12["evimad_loo"]["dissent_preserved_agents"] == []
    assert abs(r12["evimad_loo"]["agent_updates"][2]["w_next"] - 0.45) < 1e-6

    print("WAVE 150 (v10.137) SELFTESTS: 12/12 PASS")


if __name__ == "__main__":
    _run_selftests()
