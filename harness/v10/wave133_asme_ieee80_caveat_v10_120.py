"""APEX-HERMES v10.120 — Wave 133 Deterministic Engineering & Verification Guards.

Pure-Python stdlib guards (zero external dependencies) covering:
1. ASME BPVC Section VIII Division 1 UG-28 & UG-29 (External Pressure / Vacuum
   Cylindrical Shell Buckling & Stiffening Ring Sizing).
2. IEEE Std 80-2013 (AC Substation Grounding — Surface Layer Derating C_s,
   Tolerable Touch/Step Voltage, Sverak R_g, Decrement Factor D_f, GPR Screen).
3. CAVEAT (arXiv:2612.32544v1, Hu et al., Dec 2026 / ICLR 2027) — Dual-Null
   Conformal Verification & Triage under Hypothesis-Space Inadequacy, plus
   Best-of-M Threshold-Reuse Inflation & Partial-Label Conservative Guards.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. ASME BPVC Section VIII Div. 1 — UG-28 External Pressure Buckling
# ---------------------------------------------------------------------------
def guard_asme_ug28_external_pressure(
    D_o_in: float,
    L_in: float,
    t_nom_in: float,
    corrosion_allowance_in: float,
    E_psi: float,
    P_ext_psi: float,
    *,
    factor_A_override: Optional[float] = None,
    factor_B_override_psi: Optional[float] = None,
    S_allow_psi: Optional[float] = None,
    claimed_Pa_psi: Optional[float] = None,
    rel_tol: float = 0.05,
) -> Dict[str, Any]:
    """Deterministic ASME VIII-1 UG-28 cylindrical shell external pressure check.

    Uses corroded thickness t = t_nom - CA, Windenburg-Trilling closed-form
    geometric factor A (unless Table G factor_A_override is supplied), elastic
    B = A*E/2 (or chart factor_B_override_psi in inelastic regime), and UG-28
    allowable external pressure P_a with safety factor 3.0.
    """
    issues: List[str] = []
    t_corr = t_nom_in - corrosion_allowance_in
    if D_o_in <= 0 or L_in <= 0 or t_corr <= 0 or E_psi <= 0 or P_ext_psi < 0:
        return {"ok": False, "issues": ["invalid_nonpositive_geometry_or_modulus"]}

    L_over_Do = L_in / D_o_in
    Do_over_t = D_o_in / t_corr

    if factor_A_override is not None:
        factor_A = factor_A_override
        a_source = "table_G_override"
    else:
        denom = L_over_Do * (Do_over_t ** 1.5) - 0.45 * Do_over_t
        a_long = 1.10 / (Do_over_t ** 2)
        if denom > 0:
            a_inter = 1.30 / denom
            factor_A = max(a_inter, a_long)
        else:
            factor_A = 0.10
        if Do_over_t < 10.0 and factor_A > 0.10:
            factor_A = 0.10
        a_source = "windenburg_trilling_1934"

    if factor_B_override_psi is not None:
        factor_B = factor_B_override_psi
        regime = "inelastic_chart"
    else:
        factor_B = factor_A * E_psi / 2.0
        regime = "elastic"

    if Do_over_t >= 10.0:
        P_a = (4.0 * factor_B) / (3.0 * Do_over_t)
        ug28_clause = "UG-28(c)(1)"
    else:
        P_a1 = (2.167 / Do_over_t - 0.0833) * factor_B
        if S_allow_psi is not None and S_allow_psi > 0:
            P_a2 = (2.0 * S_allow_psi / Do_over_t) * (1.0 - 1.0 / Do_over_t)
            P_a = min(P_a1, P_a2)
        else:
            P_a = P_a1
        ug28_clause = "UG-28(c)(2)"

    P_cr_elastic = 3.0 * ((2.0 * factor_A * E_psi) / (3.0 * Do_over_t))
    margin_ratio = P_a / P_ext_psi if P_ext_psi > 0 else float("inf")
    passes_vacuum = P_a >= P_ext_psi
    if not passes_vacuum:
        issues.append(
            f"external_buckling_fail: P_a={P_a:.3f} psi < P_ext={P_ext_psi:.3f} psi"
        )

    if claimed_Pa_psi is not None:
        rel_err = abs(claimed_Pa_psi - P_a) / max(P_a, 1e-12)
        if rel_err > rel_tol:
            if abs(claimed_Pa_psi - P_cr_elastic) / max(P_cr_elastic, 1e-12) < 0.08:
                issues.append(
                    f"missing_ug28_fs3_trap: claimed={claimed_Pa_psi:.2f} psi ~ P_cr={P_cr_elastic:.2f} psi (3x overprediction)"
                )
            elif claimed_Pa_psi > 2.5 * P_a:
                issues.append(
                    f"ug27_hoop_or_uncorroded_overprediction: claimed={claimed_Pa_psi:.2f} psi vs UG-28 P_a={P_a:.2f} psi ({claimed_Pa_psi/P_a:.2f}x)"
                )
            else:
                issues.append(
                    f"claimed_Pa_mismatch: claimed={claimed_Pa_psi:.3f} psi vs UG-28 P_a={P_a:.3f} psi (rel_err={rel_err*100:.1f}%)"
                )

    return {
        "ok": len(issues) == 0,
        "clause": ug28_clause,
        "a_source": a_source,
        "regime": regime,
        "t_corr_in": round(t_corr, 6),
        "L_over_Do": round(L_over_Do, 6),
        "Do_over_t": round(Do_over_t, 6),
        "factor_A": round(factor_A, 8),
        "factor_B_psi": round(factor_B, 4),
        "P_cr_elastic_psi": round(P_cr_elastic, 4),
        "P_a_psi": round(P_a, 4),
        "margin_ratio": round(margin_ratio, 4),
        "passes_vacuum": passes_vacuum,
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# 2. ASME BPVC Section VIII Div. 1 — UG-29 Stiffening Ring Sizing
# ---------------------------------------------------------------------------
def guard_asme_ug29_stiffening_ring(
    D_o_in: float,
    L_s_in: float,
    t_corr_in: float,
    P_ext_psi: float,
    E_psi: float,
    ring_h_in: float,
    ring_b_in: float,
    *,
    use_combined_shell: bool = True,
    factor_A_override: Optional[float] = None,
    claimed_I_req_in4: Optional[float] = None,
    rel_tol: float = 0.03,
) -> Dict[str, Any]:
    """Deterministic ASME VIII-1 UG-29 stiffening ring inertia guard (flat bar)."""
    issues: List[str] = []
    if min(D_o_in, L_s_in, t_corr_in, P_ext_psi, E_psi, ring_h_in, ring_b_in) <= 0:
        return {"ok": False, "issues": ["invalid_nonpositive_ug29_input"]}

    A_s = ring_h_in * ring_b_in
    t_eq = t_corr_in + A_s / L_s_in
    B_ring = 0.75 * P_ext_psi * D_o_in / t_eq
    factor_A = factor_A_override if factor_A_override is not None else (2.0 * B_ring / E_psi)

    I_s_req = (D_o_in ** 2) * L_s_in * t_eq * factor_A / 14.0
    I_prime_s_req = (D_o_in ** 2) * L_s_in * t_eq * factor_A / 10.9

    I_ring = ring_b_in * (ring_h_in ** 3) / 12.0

    # Combined ring + effective shell strip w_e = min(L_s, 1.10 * sqrt(D_o * t))
    w_e = min(L_s_in, 1.10 * math.sqrt(D_o_in * t_corr_in))
    A_sh = w_e * t_corr_in
    I_sh = w_e * (t_corr_in ** 3) / 12.0
    y_sh = t_corr_in / 2.0
    y_r = t_corr_in + ring_h_in / 2.0
    y_bar = (A_sh * y_sh + A_s * y_r) / (A_sh + A_s)
    I_combined = (
        I_sh + A_sh * ((y_sh - y_bar) ** 2) + I_ring + A_s * ((y_r - y_bar) ** 2)
    )

    if use_combined_shell:
        I_avail = I_combined
        I_req = I_prime_s_req
    else:
        I_avail = I_ring
        I_req = I_s_req

    passes = I_avail >= I_req
    if not passes:
        issues.append(
            f"ug29_inertia_fail: available={I_avail:.4f} in^4 < required={I_req:.4f} in^4"
        )

    if claimed_I_req_in4 is not None:
        rel_err = abs(claimed_I_req_in4 - I_req) / max(I_req, 1e-12)
        if rel_err > rel_tol:
            if use_combined_shell and abs(claimed_I_req_in4 - I_s_req) / max(I_s_req, 1e-12) < 0.03:
                issues.append(
                    f"ug29_divisor_mixup_trap: used /14 (I_s={I_s_req:.4f}) instead of /10.9 (I'_s={I_prime_s_req:.4f}, -22.1% non-conservative)"
                )
            else:
                issues.append(
                    f"claimed_I_req_mismatch: claimed={claimed_I_req_in4:.4f} vs required={I_req:.4f} in^4"
                )

    return {
        "ok": len(issues) == 0,
        "A_s_in2": round(A_s, 6),
        "t_eq_in": round(t_eq, 6),
        "B_ring_psi": round(B_ring, 4),
        "factor_A": round(factor_A, 8),
        "I_s_req_in4": round(I_s_req, 4),
        "I_prime_s_req_in4": round(I_prime_s_req, 4),
        "I_ring_in4": round(I_ring, 4),
        "w_e_in": round(w_e, 4),
        "y_bar_in": round(y_bar, 4),
        "I_combined_in4": round(I_combined, 4),
        "utilization_ratio": round(I_avail / I_req, 4),
        "passes": passes,
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# 3. IEEE Std 80-2013 — Surface Layer Derating C_s & Tolerable Touch/Step
# ---------------------------------------------------------------------------
def guard_ieee80_tolerable_touch_step(
    rho_ohm_m: float,
    rho_s_ohm_m: float,
    h_s_m: float,
    t_s_s: float,
    *,
    body_weight_kg: int = 50,
    claimed_E_touch_V: Optional[float] = None,
    claimed_E_step_V: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Deterministic IEEE Std 80-2013 Eq. (27) C_s and tolerable touch/step voltages."""
    issues: List[str] = []
    if rho_ohm_m <= 0 or rho_s_ohm_m <= 0 or h_s_m < 0 or t_s_s <= 0:
        return {"ok": False, "issues": ["invalid_nonpositive_ieee80_input"]}
    if not (0.03 <= t_s_s <= 3.0):
        issues.append(f"dalziel_duration_out_of_range: t_s={t_s_s} s outside [0.03, 3.0] s")
    if body_weight_kg not in (50, 70):
        return {"ok": False, "issues": [f"unsupported_body_weight_kg:{body_weight_kg}"]}

    C_s = 1.0 - (0.09 * (1.0 - rho_ohm_m / rho_s_ohm_m)) / (2.0 * h_s_m + 0.09)
    k_50, k_70 = 0.116, 0.157
    inv_sqrt_t = 1.0 / math.sqrt(t_s_s)

    E_touch_50 = (1000.0 + 1.5 * C_s * rho_s_ohm_m) * k_50 * inv_sqrt_t
    E_touch_70 = (1000.0 + 1.5 * C_s * rho_s_ohm_m) * k_70 * inv_sqrt_t
    E_step_50 = (1000.0 + 6.0 * C_s * rho_s_ohm_m) * k_50 * inv_sqrt_t
    E_step_70 = (1000.0 + 6.0 * C_s * rho_s_ohm_m) * k_70 * inv_sqrt_t

    E_touch_ref = E_touch_50 if body_weight_kg == 50 else E_touch_70
    E_step_ref = E_step_50 if body_weight_kg == 50 else E_step_70
    E_touch_no_Cs = (1000.0 + 1.5 * rho_s_ohm_m) * (k_50 if body_weight_kg == 50 else k_70) * inv_sqrt_t
    E_step_no_Cs = (1000.0 + 6.0 * rho_s_ohm_m) * (k_50 if body_weight_kg == 50 else k_70) * inv_sqrt_t

    if claimed_E_touch_V is not None:
        rel_err = abs(claimed_E_touch_V - E_touch_ref) / max(E_touch_ref, 1e-12)
        if rel_err > rel_tol:
            if abs(claimed_E_touch_V - E_touch_no_Cs) / max(E_touch_no_Cs, 1e-12) < 0.02:
                issues.append(
                    f"omitted_Cs_derating_trap: claimed_E_touch={claimed_E_touch_V:.2f} V vs {E_touch_ref:.2f} V (+{(claimed_E_touch_V/E_touch_ref-1)*100:.2f}% non-conservative)"
                )
            elif body_weight_kg == 50 and abs(claimed_E_touch_V - E_touch_70) / max(E_touch_70, 1e-12) < 0.02:
                issues.append(
                    f"wrong_body_weight_70kg_trap: claimed_E_touch={claimed_E_touch_V:.2f} V (70kg) vs {E_touch_50:.2f} V (50kg, +35.34% non-conservative)"
                )
            else:
                issues.append(
                    f"claimed_E_touch_mismatch: claimed={claimed_E_touch_V:.2f} V vs ref={E_touch_ref:.2f} V"
                )

    if claimed_E_step_V is not None:
        rel_err = abs(claimed_E_step_V - E_step_ref) / max(E_step_ref, 1e-12)
        if rel_err > rel_tol:
            if abs(claimed_E_step_V - E_step_no_Cs) / max(E_step_no_Cs, 1e-12) < 0.02:
                issues.append(
                    f"omitted_Cs_derating_step_trap: claimed_E_step={claimed_E_step_V:.2f} V vs {E_step_ref:.2f} V (+{(claimed_E_step_V/E_step_ref-1)*100:.2f}% non-conservative)"
                )
            else:
                issues.append(
                    f"claimed_E_step_mismatch: claimed={claimed_E_step_V:.2f} V vs ref={E_step_ref:.2f} V"
                )

    return {
        "ok": len(issues) == 0,
        "C_s": round(C_s, 6),
        "E_touch_50_V": round(E_touch_50, 2),
        "E_touch_70_V": round(E_touch_70, 2),
        "E_step_50_V": round(E_step_50, 2),
        "E_step_70_V": round(E_step_70, 2),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# 4. IEEE Std 80-2013 — Sverak R_g, Decrement Factor D_f & GPR Screening
# ---------------------------------------------------------------------------
def guard_ieee80_sverak_gpr_screening(
    rho_ohm_m: float,
    area_m2: float,
    L_T_m: float,
    depth_h_m: float,
    I_f_A: float,
    S_f: float,
    X_over_R: float,
    t_f_s: float,
    freq_Hz: float,
    E_touch_tolerable_V: float,
    *,
    claimed_GPR_V: Optional[float] = None,
    claimed_auto_safe: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Deterministic IEEE Std 80-2013 Sverak R_g (Eq. 52), D_f, I_G, and GPR screen."""
    issues: List[str] = []
    if min(rho_ohm_m, area_m2, L_T_m, I_f_A, S_f, t_f_s, freq_Hz, E_touch_tolerable_V) <= 0:
        return {"ok": False, "issues": ["invalid_nonpositive_sverak_input"]}
    if not (0.25 <= depth_h_m <= 2.5):
        issues.append(f"sverak_depth_out_of_range: h={depth_h_m} m outside [0.25, 2.5] m")

    R_g = rho_ohm_m * (
        1.0 / L_T_m
        + (1.0 / math.sqrt(20.0 * area_m2))
        * (1.0 + 1.0 / (1.0 + depth_h_m * math.sqrt(20.0 / area_m2)))
    )
    T_a = X_over_R / (2.0 * math.pi * freq_Hz)
    if T_a > 0:
        D_f = math.sqrt(1.0 + (T_a / t_f_s) * (1.0 - math.exp(-2.0 * t_f_s / T_a)))
    else:
        D_f = 1.0

    I_G = S_f * D_f * I_f_A
    GPR = I_G * R_g
    auto_safe = GPR <= E_touch_tolerable_V
    screening_status = "AUTO_SAFE" if auto_safe else "DETAILED_MESH_STEP_CHECK_REQUIRED"

    if claimed_GPR_V is not None:
        rel_err = abs(claimed_GPR_V - GPR) / max(GPR, 1e-12)
        if rel_err > rel_tol:
            gpr_no_Df = S_f * I_f_A * R_g
            gpr_no_Sf = D_f * I_f_A * R_g
            if abs(claimed_GPR_V - gpr_no_Df) / max(gpr_no_Df, 1e-12) < 0.02:
                issues.append(
                    f"omitted_decrement_factor_Df_trap: claimed_GPR={claimed_GPR_V:.2f} V vs {GPR:.2f} V ({(claimed_GPR_V/GPR-1)*100:.2f}% non-conservative)"
                )
            elif abs(claimed_GPR_V - gpr_no_Sf) / max(gpr_no_Sf, 1e-12) < 0.02:
                issues.append(
                    f"omitted_split_factor_Sf_trap: claimed_GPR={claimed_GPR_V:.2f} V vs {GPR:.2f} V (+{(claimed_GPR_V/GPR-1)*100:.2f}% over-conservative)"
                )
            else:
                issues.append(
                    f"claimed_GPR_mismatch: claimed={claimed_GPR_V:.2f} V vs ref={GPR:.2f} V"
                )

    if claimed_auto_safe is not None and claimed_auto_safe != auto_safe:
        issues.append(
            f"gpr_screening_verdict_error: claimed_auto_safe={claimed_auto_safe} but GPR={GPR:.2f} V vs E_touch={E_touch_tolerable_V:.2f} V ({screening_status})"
        )

    return {
        "ok": len(issues) == 0,
        "R_g_ohm": round(R_g, 4),
        "T_a_s": round(T_a, 6),
        "D_f": round(D_f, 6),
        "I_G_A": round(I_G, 2),
        "GPR_V": round(GPR, 2),
        "gpr_to_etouch_ratio": round(GPR / E_touch_tolerable_V, 4),
        "auto_safe": auto_safe,
        "screening_status": screening_status,
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# 5. CAVEAT (arXiv:2612.32544v1) — Dual-Null Conformal Triage & Action Guard
# ---------------------------------------------------------------------------
def guard_caveat_dual_gate_triage_2612_32544(
    candidate_discrepancies: Dict[str, float],
    proposed_h: str,
    bank_V: Sequence[float],
    bank_S: Sequence[float],
    alpha_V: float = 0.10,
    alpha_S: float = 0.10,
    tau_set: float = 0.06,
    *,
    separating_query_available: bool = True,
    action_costs: Optional[Dict[str, Dict[str, float]]] = None,
    regret_rho: Optional[float] = None,
) -> Dict[str, Any]:
    """CAVEAT dual-null conformal verification & triage (arXiv:2612.32544v1 Eqs. 2-5, 21)."""
    issues: List[str] = []
    if not candidate_discrepancies or proposed_h not in candidate_discrepancies:
        return {"ok": False, "issues": ["invalid_candidates_or_proposed_h"]}

    n_V = len(bank_V)
    n_S = len(bank_S)
    m_V = math.ceil(1.0 / alpha_V) - 1
    m_S = math.ceil(1.0 / alpha_S) - 1
    if n_V < m_V:
        issues.append(f"insufficient_bank_V_support: n_V={n_V} < m_V={m_V}")
    if n_S < m_S:
        issues.append(f"insufficient_bank_S_support: n_S={n_S} < m_S={m_S}")

    # Stage I dual scores (Eqs. 2-3)
    A_V = min(candidate_discrepancies.values())
    others = [v for k, v in candidate_discrepancies.items() if k != proposed_h]
    A_S = (
        candidate_discrepancies[proposed_h] - min(others)
        if others
        else float("-inf")
    )

    # Stage II dual-null conformal p-values (Eq. 4)
    p_V = (1 + sum(1 for x in bank_V if x <= A_V)) / (n_V + 1)
    p_S = (1 + sum(1 for x in bank_S if x <= A_S)) / (n_S + 1)
    beta_V = math.floor(alpha_V * (n_V + 1)) / (n_V + 1)
    beta_S = math.floor(alpha_S * (n_S + 1)) / (n_S + 1)

    # Uncertainty set S(O) (Eq. 5)
    S_set = [h for h, d in candidate_discrepancies.items() if (d - A_V) <= tau_set + 1e-12]

    # Stage III triage
    silent_inadequacy_trap = (p_S <= alpha_S) and (p_V > alpha_V)
    if p_V > alpha_V:
        decision = "REJECT_REVISE"
    elif p_S <= alpha_S and S_set == [proposed_h]:
        decision = "COMMIT"
    elif len(S_set) > 1 and separating_query_available:
        decision = "QUERY"
    else:
        decision = "UNCERTAINTY"

    # Optional Action Regret Guard (Eq. 21)
    authorized_actions: List[str] = []
    blocked_actions: List[str] = []
    if action_costs is not None and regret_rho is not None:
        all_actions = list(action_costs.keys())
        for u in all_actions:
            worst_regret = 0.0
            for h in S_set:
                min_cost_h = min(action_costs[v][h] for v in all_actions)
                worst_regret = max(worst_regret, action_costs[u][h] - min_cost_h)
            if worst_regret <= regret_rho + 1e-12:
                authorized_actions.append(u)
            else:
                blocked_actions.append(u)

    return {
        "ok": len(issues) == 0,
        "A_V": round(A_V, 6),
        "A_S": round(A_S, 6) if math.isfinite(A_S) else "-inf",
        "p_V": round(p_V, 6),
        "p_S": round(p_S, 6),
        "beta_V": round(beta_V, 6),
        "beta_S": round(beta_S, 6),
        "S_set": S_set,
        "decision": decision,
        "silent_inadequacy_trap_caught": silent_inadequacy_trap,
        "authorized_actions": authorized_actions,
        "blocked_actions": blocked_actions,
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# 6. CAVEAT (arXiv:2612.32544v1) — Best-of-M Inflation & Partial-Label Guard
# ---------------------------------------------------------------------------
def guard_caveat_transfer_and_partial_label_2612_32544(
    n_cal: int,
    alpha: float,
    M_candidates: int,
    *,
    definite_bank_size: Optional[int] = None,
    definite_le_count: Optional[int] = None,
    unresolved_le_count: int = 0,
    max_allowed_inflation_ratio: float = 1.50,
) -> Dict[str, Any]:
    """CAVEAT Lemma 1 Eq. (13) Best-of-M threshold-reuse inflation & Prop. 7 partial-label guard."""
    issues: List[str] = []
    if n_cal <= 0 or not (0.0 < alpha < 1.0) or M_candidates < 1:
        return {"ok": False, "issues": ["invalid_caveat_transfer_params"]}

    m_min = math.ceil(1.0 / alpha) - 1
    k = math.floor(alpha * (n_cal + 1))
    beta_n = k / (n_cal + 1)

    if n_cal < m_min:
        issues.append(f"bank_below_prop6_support: n_cal={n_cal} < m_min={m_min}")

    # Exact Beta-order Best-of-M inflation (Eq. 13)
    prod_term = 1.0
    for j in range(M_candidates):
        prod_term *= (n_cal + 1 - k + j) / (n_cal + 1 + j)
    prob_min_lt_T = 1.0 - prod_term
    union_bound = min(1.0, M_candidates * beta_n)
    inflation_ratio = prob_min_lt_T / max(beta_n, 1e-12)

    if M_candidates > 1 and inflation_ratio > max_allowed_inflation_ratio:
        issues.append(
            f"best_of_M_threshold_reuse_inflation: M={M_candidates} inflates false-accept from {beta_n:.4f} to {prob_min_lt_T:.4f} ({inflation_ratio:.2f}x)"
        )

    # Prop. 7 partial-label conservative completion
    p_naive: Optional[float] = None
    p_robust: Optional[float] = None
    partial_label_false_pass = False
    if definite_bank_size is not None and definite_le_count is not None:
        p_naive = (1 + definite_le_count) / (1 + definite_bank_size)
        p_robust = (1 + definite_le_count + unresolved_le_count) / (
            1 + definite_bank_size + unresolved_le_count
        )
        if p_naive <= alpha < p_robust:
            partial_label_false_pass = True
            issues.append(
                f"prop7_partial_label_trap: dropping {unresolved_le_count} unresolved gives false PASS p_naive={p_naive:.4f} <= {alpha}, whereas conservative p_rob={p_robust:.4f} > {alpha}"
            )

    return {
        "ok": len(issues) == 0,
        "m_min": m_min,
        "k_order": k,
        "beta_n": round(beta_n, 6),
        "prob_min_lt_T_eq13": round(prob_min_lt_T, 6),
        "union_bound_eq12": round(union_bound, 6),
        "inflation_ratio": round(inflation_ratio, 4),
        "p_naive": round(p_naive, 6) if p_naive is not None else None,
        "p_robust_prop7": round(p_robust, 6) if p_robust is not None else None,
        "partial_label_false_pass": partial_label_false_pass,
        "issues": issues,
    }


def run_wave133_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified Wave 133 dispatcher for APEX-HERMES v10."""
    results: Dict[str, Any] = {}
    if "asme_ug28" in payload:
        results["asme_ug28"] = guard_asme_ug28_external_pressure(**payload["asme_ug28"])
    if "asme_ug29" in payload:
        results["asme_ug29"] = guard_asme_ug29_stiffening_ring(**payload["asme_ug29"])
    if "ieee80_touch_step" in payload:
        results["ieee80_touch_step"] = guard_ieee80_tolerable_touch_step(
            **payload["ieee80_touch_step"]
        )
    if "ieee80_gpr" in payload:
        results["ieee80_gpr"] = guard_ieee80_sverak_gpr_screening(**payload["ieee80_gpr"])
    if "caveat_triage" in payload:
        results["caveat_triage"] = guard_caveat_dual_gate_triage_2612_32544(
            **payload["caveat_triage"]
        )
    if "caveat_transfer" in payload:
        results["caveat_transfer"] = guard_caveat_transfer_and_partial_label_2612_32544(
            **payload["caveat_transfer"]
        )
    return {
        "wave": "wave133_v10_120",
        "all_ok": all(r.get("ok", False) for r in results.values()),
        "results": results,
    }


# ---------------------------------------------------------------------------
# 12 Deterministic Selftests
# ---------------------------------------------------------------------------
def _run_selftests() -> None:
    passed = 0
    total = 12

    # 1. ASME UG-28 BM(a): SA-516 Gr.70 full vacuum PASS (P_a = 19.62 psi >= 15.0 psi)
    r1 = guard_asme_ug28_external_pressure(
        D_o_in=96.0, L_in=120.0, t_nom_in=0.500, corrosion_allowance_in=0.125,
        E_psi=29_000_000.0, P_ext_psi=15.0, claimed_Pa_psi=19.62
    )
    assert r1["ok"] and abs(r1["P_a_psi"] - 19.6166) < 0.02 and r1["passes_vacuum"], r1
    passed += 1

    # 2. ASME UG-28 silent trap: misapplied UG-27 hoop stress (133.23 psi = 6.79x overprediction)
    r2 = guard_asme_ug28_external_pressure(
        D_o_in=96.0, L_in=120.0, t_nom_in=0.500, corrosion_allowance_in=0.125,
        E_psi=29_000_000.0, P_ext_psi=15.0, claimed_Pa_psi=133.23
    )
    assert not r2["ok"] and any("overprediction" in i for i in r2["issues"]), r2
    passed += 1

    # 3. ASME UG-29 BM(b): 4x0.50 in flat bar PASS combined (I' = 7.9887 >= I'_s = 7.5571)
    r3 = guard_asme_ug29_stiffening_ring(
        D_o_in=96.0, L_s_in=120.0, t_corr_in=0.375, P_ext_psi=15.0,
        E_psi=29_000_000.0, ring_h_in=4.0, ring_b_in=0.50, use_combined_shell=True
    )
    assert r3["ok"] and abs(r3["I_combined_in4"] - 7.9887) < 0.01 and abs(r3["I_prime_s_req_in4"] - 7.5571) < 0.01, r3
    passed += 1

    # 4. ASME UG-29 silent trap: mixing /14 (5.8837) instead of /10.9 (7.5571)
    r4 = guard_asme_ug29_stiffening_ring(
        D_o_in=96.0, L_s_in=120.0, t_corr_in=0.375, P_ext_psi=15.0,
        E_psi=29_000_000.0, ring_h_in=4.0, ring_b_in=0.50,
        use_combined_shell=True, claimed_I_req_in4=5.8837
    )
    assert not r4["ok"] and any("ug29_divisor_mixup_trap" in i for i in r4["issues"]), r4
    passed += 1

    # 5. IEEE 80 BM(a): crushed rock C_s = 0.7021, E_touch,50 = 595.95 V, E_step,50 = 1891.65 V
    r5 = guard_ieee80_tolerable_touch_step(
        rho_ohm_m=100.0, rho_s_ohm_m=2500.0, h_s_m=0.10, t_s_s=0.5,
        body_weight_kg=50, claimed_E_touch_V=595.95, claimed_E_step_V=1891.65
    )
    assert r5["ok"] and abs(r5["C_s"] - 0.702069) < 1e-4 and abs(r5["E_touch_50_V"] - 595.95) < 0.1, r5
    passed += 1

    # 6. IEEE 80 silent trap: omitting C_s (+30.75% non-conservative)
    r6 = guard_ieee80_tolerable_touch_step(
        rho_ohm_m=100.0, rho_s_ohm_m=2500.0, h_s_m=0.10, t_s_s=0.5,
        body_weight_kg=50, claimed_E_touch_V=779.23
    )
    assert not r6["ok"] and any("omitted_Cs_derating_trap" in i for i in r6["issues"]), r6
    passed += 1

    # 7. IEEE 80 BM(b): Sverak R_g = 0.6939 ohm, 60 Hz D_f = 1.0390, GPR = 1375.68 V > 595.95 V
    r7 = guard_ieee80_sverak_gpr_screening(
        rho_ohm_m=100.0, area_m2=4900.0, L_T_m=1540.0, depth_h_m=0.5,
        I_f_A=3180.0, S_f=0.60, X_over_R=15.0, t_f_s=0.5, freq_Hz=60.0,
        E_touch_tolerable_V=595.95, claimed_GPR_V=1375.68, claimed_auto_safe=False
    )
    assert r7["ok"] and abs(r7["R_g_ohm"] - 0.6939) < 0.002 and not r7["auto_safe"], r7
    passed += 1

    # 8. IEEE 80 silent trap: omitting D_f + false auto-safe verdict
    r8 = guard_ieee80_sverak_gpr_screening(
        rho_ohm_m=100.0, area_m2=4900.0, L_T_m=1540.0, depth_h_m=0.5,
        I_f_A=3180.0, S_f=0.60, X_over_R=15.0, t_f_s=0.5, freq_Hz=60.0,
        E_touch_tolerable_V=595.95, claimed_GPR_V=1324.01, claimed_auto_safe=True
    )
    assert not r8["ok"] and any("omitted_decrement_factor_Df_trap" in i for i in r8["issues"]), r8
    passed += 1

    # 9. CAVEAT BM 1A: COMMIT when both p_V <= 0.10 and p_S <= 0.10 and |S(O)| == 1
    bank_v = [0.10, 0.14, 0.18, 0.21, 0.25, 0.28, 0.30, 0.33, 0.36, 0.39,
              0.42, 0.45, 0.48, 0.52, 0.55, 0.59, 0.63, 0.68, 0.75]
    bank_s = [-0.08, -0.02, 0.01, 0.03, 0.05, 0.08, 0.10, 0.12, 0.15, 0.18,
              0.20, 0.23, 0.26, 0.29, 0.32, 0.36, 0.40, 0.45, 0.51]
    r9 = guard_caveat_dual_gate_triage_2612_32544(
        {"h1": 0.08, "h2": 0.28, "h3": 0.35}, "h1", bank_v, bank_s
    )
    assert r9["ok"] and r9["decision"] == "COMMIT" and r9["p_V"] == 0.05, r9
    passed += 1

    # 10. CAVEAT BM 1B silent trap: huge negative margin A_S=-0.40 but p_V=0.25 > 0.10 -> REJECT_REVISE
    r10 = guard_caveat_dual_gate_triage_2612_32544(
        {"h1": 0.22, "h2": 0.62, "h3": 0.70}, "h1", bank_v, bank_s
    )
    assert r10["ok"] and r10["decision"] == "REJECT_REVISE" and r10["silent_inadequacy_trap_caught"], r10
    passed += 1

    # 11. CAVEAT BM 2a: Best-of-M=8 threshold-reuse inflation (0.10 -> 0.5128, 5.13x)
    r11 = guard_caveat_transfer_and_partial_label_2612_32544(n_cal=19, alpha=0.10, M_candidates=8)
    assert not r11["ok"] and abs(r11["prob_min_lt_T_eq13"] - 0.5128) < 0.001, r11
    passed += 1

    # 12. CAVEAT BM 2b + unified dispatcher: Prop. 7 partial-label trap (0.05 false PASS vs 0.1739 REJECT)
    r12 = run_wave133_guards({
        "caveat_transfer": {
            "n_cal": 19, "alpha": 0.10, "M_candidates": 1,
            "definite_bank_size": 19, "definite_le_count": 0, "unresolved_le_count": 3
        }
    })
    res12 = r12["results"]["caveat_transfer"]
    assert (not r12["all_ok"]) and res12["partial_label_false_pass"] and abs(res12["p_robust_prop7"] - 0.173913) < 1e-4, r12
    passed += 1

    print(f"wave133_asme_ieee80_caveat_v10_120 selftest: {passed}/{total} PASS")


if __name__ == "__main__":
    _run_selftests()
