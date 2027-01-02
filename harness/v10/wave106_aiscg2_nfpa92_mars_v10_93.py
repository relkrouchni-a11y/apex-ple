"""
APEX-HERMES v10.93 (Wave 106) — Deterministic Engineering & Test-Time Scaling Guards.

Non-Kaggle primary sources integrated:
  1. AISC 360-22 Chapter G (§G2.1 Web Shear & §G2.2 Interior Panel Tension Field Action
     vs. §G2.3 End Panels): exact phi_v=1.00 (stocky rolled I-shapes only) vs. 0.90
     (all built-up/slender webs), stiffened k_v=5+5/(a/h)^2 vs. 5.34, 3-branch Cv2
     including elastic Eq. G2-11 (1.37*sqrt(kv*E/Fy)), and Eq. G2-7 / G2-8 TFA gating.
  2. NFPA 92 (2021/2024) & IBC §909 Stairwell Pressurization, Door-Opening Force
     (IBC §909.6.2 Eq. 9-1, F <= 30 lbf), Minimum Delta-P (sprinklered vs. nonsprinklered),
     and High-Rise Stack Effect (Klote & Milke, Rankine temperature guard).
  3. MARS: Margin-Adversarial Risk-Controlled Stopping for Parallel LLM Test-Time Scaling
     (Chen et al., arXiv:2606.12935v1, Jun 2026): Certified Hoeffding stopping with unseen
     challenger (Eqs. 1-5, Thm. 2.4) and calibrated contraction floor gamma>=0.5 with
     finite-sample warmup UCB (Eqs. 6-8).

100% Python stdlib — zero external dependencies.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# 1. AISC 360-22 §G2.1 — Web Shear Strength (phi_v=1.00 vs 0.90, k_v, Cv1)
# ---------------------------------------------------------------------------

def verify_aisc360_22_g21_web_shear(
    h_in: float,
    t_w_in: float,
    F_y_ksi: float,
    E_ksi: float = 29000.0,
    is_rolled_i: bool = False,
    a_in: Optional[float] = None,
    d_in: Optional[float] = None,
    claimed_phi_v: Optional[float] = None,
    claimed_k_v: Optional[float] = None,
    claimed_Cv1: Optional[float] = None,
    claimed_Vn_kips: Optional[float] = None,
    claimed_phi_Vn_kips: Optional[float] = None,
    tol_rel: float = 0.015,
) -> Dict[str, Any]:
    """Verify AISC 360-22 §G2.1 web shear strength without TFA."""
    errors: List[str] = []
    if h_in <= 0 or t_w_in <= 0 or F_y_ksi <= 0 or E_ksi <= 0:
        return {"pass": False, "errors": ["G21_INVALID_POSITIVE_INPUTS"]}

    slenderness = h_in / t_w_in
    area_depth = d_in if (d_in is not None and d_in > 0) else h_in
    A_w = area_depth * t_w_in

    lim_stocky_rolled = 2.24 * math.sqrt(E_ksi / F_y_ksi)
    is_stocky_rolled_i = bool(is_rolled_i and slenderness <= lim_stocky_rolled + 1e-12)

    a_over_h = (a_in / h_in) if (a_in is not None and a_in > 0) else None
    if a_over_h is None or a_over_h > 3.0:
        k_v = 5.34
        panel_type = "unstiffened_or_a_over_h_gt_3"
    else:
        k_v = 5.0 + 5.0 / (a_over_h ** 2)
        panel_type = "stiffened"

    if is_stocky_rolled_i:
        phi_v = 1.00
        omega_v = 1.50
        Cv1 = 1.0
        lim_110 = lim_stocky_rolled
    else:
        phi_v = 0.90
        omega_v = 1.67
        lim_110 = 1.10 * math.sqrt(k_v * E_ksi / F_y_ksi)
        Cv1 = 1.0 if slenderness <= lim_110 else (lim_110 / slenderness)

    Vn = 0.6 * F_y_ksi * A_w * Cv1
    phi_Vn = phi_v * Vn

    if claimed_phi_v is not None and abs(claimed_phi_v - phi_v) > 1e-3:
        errors.append(
            f"G21_PHI_V_MISMATCH: claimed phi_v={claimed_phi_v:.2f} vs AISC 360-22 "
            f"exact phi_v={phi_v:.2f} (phi_v=1.00 applies ONLY to rolled I-shapes with "
            f"h/tw <= 2.24*sqrt(E/Fy)={lim_stocky_rolled:.2f}; got rolled={is_rolled_i}, "
            f"h/tw={slenderness:.2f})"
        )
    if claimed_k_v is not None and abs(claimed_k_v - k_v) / max(k_v, 1e-9) > tol_rel:
        errors.append(
            f"G21_KV_MISMATCH: claimed k_v={claimed_k_v:.3f} vs exact k_v={k_v:.3f} "
            f"({panel_type}, a/h={a_over_h})"
        )
    if claimed_Cv1 is not None and abs(claimed_Cv1 - Cv1) / max(Cv1, 1e-9) > tol_rel:
        errors.append(
            f"G21_CV1_MISMATCH: claimed Cv1={claimed_Cv1:.5f} vs exact Cv1={Cv1:.5f}"
        )
    if claimed_Vn_kips is not None and abs(claimed_Vn_kips - Vn) / max(Vn, 1e-9) > tol_rel:
        errors.append(
            f"G21_VN_MISMATCH: claimed Vn={claimed_Vn_kips:.2f} k vs exact Vn={Vn:.2f} k"
        )
    if (
        claimed_phi_Vn_kips is not None
        and abs(claimed_phi_Vn_kips - phi_Vn) / max(phi_Vn, 1e-9) > tol_rel
    ):
        errors.append(
            f"G21_PHI_VN_MISMATCH: claimed phi*Vn={claimed_phi_Vn_kips:.2f} k vs exact "
            f"phi*Vn={phi_Vn:.2f} k (rel_err={(claimed_phi_Vn_kips - phi_Vn) / phi_Vn:+.2%})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "A_w_in2": round(A_w, 4),
        "h_over_tw": round(slenderness, 4),
        "a_over_h": round(a_over_h, 4) if a_over_h is not None else None,
        "k_v": round(k_v, 4),
        "phi_v": phi_v,
        "omega_v": omega_v,
        "Cv1": round(Cv1, 6),
        "Vn_kips": round(Vn, 4),
        "phi_Vn_kips": round(phi_Vn, 4),
    }


# ---------------------------------------------------------------------------
# 2. AISC 360-22 §G2.2 — Interior Panel TFA (Eqs. G2-7 / G2-8, 3-branch Cv2)
# ---------------------------------------------------------------------------

def verify_aisc360_22_g22_tfa_shear(
    h_in: float,
    t_w_in: float,
    a_in: float,
    F_y_ksi: float,
    E_ksi: float = 29000.0,
    is_end_panel: bool = False,
    A_fc_in2: Optional[float] = None,
    A_ft_in2: Optional[float] = None,
    b_fc_in: Optional[float] = None,
    b_ft_in: Optional[float] = None,
    claimed_tfa_permitted: Optional[bool] = None,
    claimed_Cv2: Optional[float] = None,
    claimed_Vn_kips: Optional[float] = None,
    claimed_phi_Vn_kips: Optional[float] = None,
    tol_rel: float = 0.015,
) -> Dict[str, Any]:
    """Verify AISC 360-22 §G2.2 interior-panel TFA and block illegal end-panel/a/h>3 TFA."""
    errors: List[str] = []
    if h_in <= 0 or t_w_in <= 0 or a_in <= 0 or F_y_ksi <= 0 or E_ksi <= 0:
        return {"pass": False, "errors": ["G22_INVALID_POSITIVE_INPUTS"]}

    A_w = h_in * t_w_in
    slenderness = h_in / t_w_in
    a_over_h = a_in / h_in

    tfa_permitted = (not is_end_panel) and (a_over_h <= 3.0 + 1e-12)
    if claimed_tfa_permitted is not None and bool(claimed_tfa_permitted) != tfa_permitted:
        if is_end_panel and claimed_tfa_permitted:
            errors.append(
                "G22_TFA_FORBIDDEN_END_PANEL: full AISC 360-22 §G2.2 TFA is NOT permitted "
                "for end panels (use §G2.1 or §G2.3 partial end-panel TFA only)"
            )
        elif a_over_h > 3.0 and claimed_tfa_permitted:
            errors.append(
                f"G22_TFA_FORBIDDEN_ASPECT_RATIO: a/h={a_over_h:.3f} > 3.0 prohibits §G2.2 TFA"
            )
        else:
            errors.append(
                f"G22_TFA_ELIGIBILITY_MISMATCH: claimed={claimed_tfa_permitted} vs exact={tfa_permitted}"
            )

    k_v = 5.34 if a_over_h > 3.0 else (5.0 + 5.0 / (a_over_h ** 2))
    lim_110 = 1.10 * math.sqrt(k_v * E_ksi / F_y_ksi)
    lim_137 = 1.37 * math.sqrt(k_v * E_ksi / F_y_ksi)

    if slenderness <= lim_110:
        Cv2 = 1.0
        cv2_regime = "yielding_G2_9"
    elif slenderness <= lim_137:
        Cv2 = lim_110 / slenderness
        cv2_regime = "inelastic_G2_10"
    else:
        Cv2 = (1.51 * k_v * E_ksi) / ((slenderness ** 2) * F_y_ksi)
        cv2_regime = "elastic_G2_11"

    flange_ok = True
    if (
        A_fc_in2 is not None
        and A_ft_in2 is not None
        and b_fc_in is not None
        and b_ft_in is not None
    ):
        if (A_fc_in2 + A_ft_in2) <= 0 or b_fc_in <= 0 or b_ft_in <= 0:
            return {"pass": False, "errors": ["G22_INVALID_FLANGE_GEOMETRY"]}
        cond_area = (2.0 * A_w) / (A_fc_in2 + A_ft_in2) <= 2.5 + 1e-12
        cond_bfc = (h_in / b_fc_in) <= 6.0 + 1e-12
        cond_bft = (h_in / b_ft_in) <= 6.0 + 1e-12
        flange_ok = cond_area and cond_bfc and cond_bft

    if tfa_permitted:
        if flange_ok:
            eq_used = "G2-7"
            Vn = 0.6 * F_y_ksi * A_w * (
                Cv2 + (1.0 - Cv2) / (1.15 * math.sqrt(1.0 + a_over_h ** 2))
            )
        else:
            eq_used = "G2-8"
            Vn = 0.6 * F_y_ksi * A_w * (
                Cv2 + (1.0 - Cv2) / (1.15 * (a_over_h + math.sqrt(1.0 + a_over_h ** 2)))
            )
    else:
        eq_used = "G2-1_non_TFA_fallback"
        Cv1 = 1.0 if slenderness <= lim_110 else (lim_110 / slenderness)
        Vn = 0.6 * F_y_ksi * A_w * Cv1

    phi_v = 0.90
    phi_Vn = phi_v * Vn

    if claimed_Cv2 is not None and abs(claimed_Cv2 - Cv2) / max(Cv2, 1e-9) > tol_rel:
        errors.append(
            f"G22_CV2_MISMATCH: claimed Cv2={claimed_Cv2:.6f} vs exact Cv2={Cv2:.6f} "
            f"(regime={cv2_regime}, 1.37*sqrt(kv*E/Fy)={lim_137:.2f}, h/tw={slenderness:.2f})"
        )
    if claimed_Vn_kips is not None and abs(claimed_Vn_kips - Vn) / max(Vn, 1e-9) > tol_rel:
        errors.append(
            f"G22_VN_MISMATCH: claimed Vn={claimed_Vn_kips:.2f} k vs exact Vn={Vn:.2f} k "
            f"(eq={eq_used}, rel_err={(claimed_Vn_kips - Vn) / Vn:+.2%})"
        )
    if (
        claimed_phi_Vn_kips is not None
        and abs(claimed_phi_Vn_kips - phi_Vn) / max(phi_Vn, 1e-9) > tol_rel
    ):
        errors.append(
            f"G22_PHI_VN_MISMATCH: claimed phi*Vn={claimed_phi_Vn_kips:.2f} k vs exact "
            f"phi*Vn={phi_Vn:.2f} k (eq={eq_used}, rel_err={(claimed_phi_Vn_kips - phi_Vn) / phi_Vn:+.2%})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "tfa_permitted": tfa_permitted,
        "flange_proportioning_ok": flange_ok,
        "eq_used": eq_used,
        "k_v": round(k_v, 4),
        "lim_110": round(lim_110, 4),
        "lim_137": round(lim_137, 4),
        "cv2_regime": cv2_regime,
        "Cv2": round(Cv2, 6),
        "Vn_kips": round(Vn, 4),
        "phi_Vn_kips": round(phi_Vn, 4),
    }


# ---------------------------------------------------------------------------
# 3. NFPA 92 (2021/2024) & IBC §909.6.2 — Door-Opening Force & Min Delta-P
# ---------------------------------------------------------------------------

def verify_nfpa92_door_opening_force(
    W_ft: float,
    H_ft: float,
    d_ft: float,
    F_dc_lbf: float,
    delta_P_inwg: float,
    sprinklered: bool = True,
    ceiling_height_ft: float = 9.0,
    is_pressurized_stair_alt: bool = False,
    F_max_lbf: float = 30.0,
    claimed_F_lbf: Optional[float] = None,
    claimed_delta_P_max_inwg: Optional[float] = None,
    claimed_min_delta_P_inwg: Optional[float] = None,
    claimed_pass: Optional[bool] = None,
    tol_rel: float = 0.015,
) -> Dict[str, Any]:
    """Verify IBC §909.6.2 Eq. 9-1 door-opening force (<=30 lbf) and NFPA 92 min Delta-P."""
    errors: List[str] = []
    if W_ft <= 0 or H_ft <= 0 or d_ft < 0 or W_ft <= d_ft or F_dc_lbf < 0 or delta_P_inwg < 0:
        return {"pass": False, "errors": ["NFPA92_DOOR_INVALID_INPUTS"]}

    K = 5.20  # lbf / (ft^2 * in. wg)
    A_ft2 = W_ft * H_ft
    F_exact = F_dc_lbf + (K * W_ft * A_ft2 * delta_P_inwg) / (2.0 * (W_ft - d_ft))
    delta_P_max = (2.0 * (F_max_lbf - F_dc_lbf) * (W_ft - d_ft)) / (K * W_ft * A_ft2)

    if sprinklered:
        min_dp = 0.10 if is_pressurized_stair_alt else 0.05
    else:
        if ceiling_height_ft <= 9.0 + 1e-9:
            min_dp = 0.10
        elif ceiling_height_ft <= 15.0 + 1e-9:
            min_dp = 0.14
        else:
            min_dp = 0.18

    meets_min_dp = delta_P_inwg >= min_dp - 1e-9
    meets_max_force = F_exact <= F_max_lbf + 1e-9
    compliant = meets_min_dp and meets_max_force

    if claimed_F_lbf is not None and abs(claimed_F_lbf - F_exact) / max(F_exact, 1e-9) > tol_rel:
        errors.append(
            f"NFPA92_DOOR_FORCE_MISMATCH: claimed F={claimed_F_lbf:.3f} lbf vs exact "
            f"IBC 909.6.2 Eq. 9-1 F={F_exact:.3f} lbf (check F_dc={F_dc_lbf} lbf and lever arm W-d={W_ft - d_ft:.2f} ft)"
        )
    if (
        claimed_delta_P_max_inwg is not None
        and abs(claimed_delta_P_max_inwg - delta_P_max) / max(abs(delta_P_max), 1e-9) > tol_rel
    ):
        errors.append(
            f"NFPA92_DP_MAX_MISMATCH: claimed dP_max={claimed_delta_P_max_inwg:.4f} in.wg "
            f"vs exact dP_max={delta_P_max:.4f} in.wg"
        )
    if (
        claimed_min_delta_P_inwg is not None
        and abs(claimed_min_delta_P_inwg - min_dp) > 0.005
    ):
        errors.append(
            f"NFPA92_MIN_DP_MISMATCH: claimed min_dP={claimed_min_delta_P_inwg:.2f} in.wg vs "
            f"NFPA 92 Table 4.4.2.1.1 / IBC 909 exact min_dP={min_dp:.2f} in.wg "
            f"(sprinklered={sprinklered}, ceiling_h={ceiling_height_ft} ft)"
        )
    if claimed_pass is not None and bool(claimed_pass) != compliant:
        errors.append(
            f"NFPA92_COMPLIANCE_MISMATCH: claimed pass={claimed_pass} vs exact compliant={compliant} "
            f"(F={F_exact:.3f} lbf vs {F_max_lbf:.1f} lbf max; dP={delta_P_inwg:.3f} vs {min_dp:.2f} min)"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "A_ft2": round(A_ft2, 4),
        "F_exact_lbf": round(F_exact, 4),
        "delta_P_max_inwg": round(delta_P_max, 4),
        "delta_P_max_Pa": round(delta_P_max * 248.84, 2),
        "min_delta_P_inwg": min_dp,
        "meets_min_dp": meets_min_dp,
        "meets_max_force": meets_max_force,
        "compliant": compliant,
    }


# ---------------------------------------------------------------------------
# 4. NFPA 92 / ASHRAE — Stairwell Stack Effect (Rankine Guard & Top-Floor Lock)
# ---------------------------------------------------------------------------

def verify_nfpa92_stairwell_stack_effect(
    H_ft: float,
    T_o_F: float,
    T_s_F: float,
    bottom_margin_inwg: float = 0.10,
    W_ft: float = 3.0,
    H_door_ft: float = 7.0,
    d_ft: float = 0.25,
    F_dc_lbf: float = 12.0,
    F_max_lbf: float = 30.0,
    claimed_delta_P_stack_inwg: Optional[float] = None,
    claimed_top_F_lbf: Optional[float] = None,
    claimed_single_point_ok: Optional[bool] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Verify stairwell stack effect in Rankine and high-rise top-floor door force limit."""
    errors: List[str] = []
    if H_ft <= 0 or W_ft <= d_ft or H_door_ft <= 0:
        return {"pass": False, "errors": ["NFPA92_STACK_INVALID_INPUTS"]}

    T_o_R = T_o_F + 459.67
    T_s_R = T_s_F + 459.67
    if T_o_R <= 0 or T_s_R <= 0:
        return {"pass": False, "errors": ["NFPA92_STACK_INVALID_RANKINE_TEMP"]}

    delta_P_stack = 7.64 * (1.0 / T_o_R - 1.0 / T_s_R) * H_ft
    top_delta_P = bottom_margin_inwg + abs(delta_P_stack)
    A_ft2 = W_ft * H_door_ft
    top_F = F_dc_lbf + (5.20 * W_ft * A_ft2 * top_delta_P) / (2.0 * (W_ft - d_ft))
    single_point_ok = top_F <= F_max_lbf + 1e-9

    if (
        claimed_delta_P_stack_inwg is not None
        and abs(claimed_delta_P_stack_inwg - delta_P_stack) / max(abs(delta_P_stack), 1e-6) > tol_rel
    ):
        errors.append(
            f"NFPA92_STACK_DP_MISMATCH: claimed dP_stack={claimed_delta_P_stack_inwg:.4f} in.wg "
            f"vs exact Rankine dP_stack={delta_P_stack:.4f} in.wg "
            f"(T_o={T_o_R:.2f} R, T_s={T_s_R:.2f} R; never plug degF directly!)"
        )
    if (
        claimed_top_F_lbf is not None
        and abs(claimed_top_F_lbf - top_F) / max(top_F, 1e-9) > tol_rel
    ):
        errors.append(
            f"NFPA92_STACK_TOP_FORCE_MISMATCH: claimed top_F={claimed_top_F_lbf:.2f} lbf vs "
            f"exact top_F={top_F:.2f} lbf at top_dP={top_delta_P:.4f} in.wg"
        )
    if claimed_single_point_ok is not None and bool(claimed_single_point_ok) != single_point_ok:
        errors.append(
            f"NFPA92_STACK_SINGLE_POINT_MISMATCH: claimed single_point_ok={claimed_single_point_ok} "
            f"vs exact={single_point_ok} (top_F={top_F:.2f} lbf vs {F_max_lbf:.1f} lbf limit; "
            f"multi-point injection/relief required when exceeded)"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "T_o_R": round(T_o_R, 2),
        "T_s_R": round(T_s_R, 2),
        "delta_P_stack_inwg": round(delta_P_stack, 4),
        "top_delta_P_inwg": round(top_delta_P, 4),
        "top_F_lbf": round(top_F, 3),
        "single_point_ok": single_point_ok,
    }


# ---------------------------------------------------------------------------
# 5. MARS (arXiv:2606.12935v1) — Certified Hoeffding Stopping (Eqs. 1-5, Thm. 2.4)
# ---------------------------------------------------------------------------

def verify_mars_certified_stopping(
    N_total: int,
    delta: float,
    active_samples: List[Dict[str, Any]],
    completed_votes: Optional[Dict[str, float]] = None,
    claimed_stop: Optional[bool] = None,
    claimed_epsilon: Optional[float] = None,
    claimed_min_slack: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Verify MARS certified margin-adversarial stopping with unseen challenger & Hoeffding eps."""
    errors: List[str] = []
    if N_total <= 0 or not (0.0 < delta < 1.0):
        return {"pass": False, "errors": ["MARS_CERT_INVALID_N_OR_DELTA"]}

    votes: Dict[str, float] = {}
    for ans, w in (completed_votes or {}).items():
        if w < 0:
            return {"pass": False, "errors": ["MARS_CERT_NEGATIVE_COMPLETED_WEIGHT"]}
        votes[ans] = votes.get(ans, 0.0) + float(w)

    w_max = 0.0
    for s in active_samples:
        ans = str(s["answer"])
        w = float(s["w"])
        q = float(s["q"])
        if w < 0 or not (0.0 <= q <= 1.0):
            return {"pass": False, "errors": ["MARS_CERT_INVALID_SAMPLE_W_OR_Q"]}
        votes[ans] = votes.get(ans, 0.0) + w
        if w > w_max:
            w_max = w

    if not votes:
        return {"pass": False, "errors": ["MARS_CERT_NO_VOTES"]}

    leader = max(votes.keys(), key=lambda a: (votes[a], a))
    V_L = votes[leader]
    N_active = len(active_samples)

    epsilon = (
        w_max * math.sqrt(2.0 * N_active * math.log(N_total / delta))
        if (N_active > 0 and w_max > 0)
        else 0.0
    )

    challengers = [k for k, v in votes.items() if k != leader and v > 0.0] + ["__unseen__"]
    slacks: Dict[str, float] = {}
    gammas: Dict[str, float] = {}
    margins: Dict[str, float] = {}
    p_fail_bounds: Dict[str, float] = {}

    for k in challengers:
        V_k = 0.0 if k == "__unseen__" else votes[k]
        M_k = V_L - V_k
        Gamma_k = 0.0
        for s in active_samples:
            ans = str(s["answer"])
            w = float(s["w"])
            q = float(s["q"])
            if ans == leader:
                c_jk = 2.0 * w
            elif ans == k:
                c_jk = -w
            else:
                c_jk = w
            Gamma_k += q * c_jk
        slack_k = M_k - Gamma_k - epsilon
        slacks[k] = slack_k
        gammas[k] = Gamma_k
        margins[k] = M_k
        if N_active > 0 and w_max > 0:
            excess = max(M_k - Gamma_k, 0.0)
            p_fail_bounds[k] = math.exp(-(excess ** 2) / (2.0 * (w_max ** 2) * N_active))
        else:
            p_fail_bounds[k] = 0.0 if M_k > 0 else 1.0

    worst_k = min(slacks.keys(), key=lambda k: slacks[k])
    min_slack = slacks[worst_k]
    can_stop = min_slack >= -1e-9

    if (
        claimed_epsilon is not None
        and abs(claimed_epsilon - epsilon) / max(epsilon, 1e-9) > tol_rel
    ):
        errors.append(
            f"MARS_CERT_EPSILON_MISMATCH: claimed eps={claimed_epsilon:.4f} vs exact "
            f"w_max*sqrt(2*N_active*ln(N/delta))={epsilon:.4f}"
        )
    if (
        claimed_min_slack is not None
        and abs(claimed_min_slack - min_slack) > max(0.5, tol_rel * max(abs(min_slack), 1.0))
    ):
        errors.append(
            f"MARS_CERT_SLACK_MISMATCH: claimed min_slack={claimed_min_slack:.4f} vs exact "
            f"min_slack={min_slack:.4f} (worst challenger={worst_k})"
        )
    if claimed_stop is not None and bool(claimed_stop) != can_stop:
        errors.append(
            f"MARS_CERT_STOP_MISMATCH: claimed stop={claimed_stop} vs certified stop={can_stop} "
            f"(worst={worst_k}, M={margins[worst_k]:.2f}, Gamma={gammas[worst_k]:.2f}, "
            f"eps={epsilon:.2f}, slack={min_slack:.2f}, p_fail={p_fail_bounds[worst_k]:.3e} "
            f"vs delta/N={delta / N_total:.3e})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "leader": leader,
        "N_active": N_active,
        "epsilon": round(epsilon, 4),
        "worst_challenger": worst_k,
        "min_slack": round(min_slack, 4),
        "worst_p_fail_bound": p_fail_bounds[worst_k],
        "target_delta_over_N": delta / N_total,
        "can_stop": can_stop,
    }


# ---------------------------------------------------------------------------
# 6. MARS (arXiv:2606.12935v1) — Calibrated Contraction Floor & Warmup UCB (Eqs. 6-8)
# ---------------------------------------------------------------------------

def verify_mars_calibrated_contraction_ucb(
    gamma_warmup: float,
    n_elig: int,
    active_samples: List[Dict[str, Any]],
    completed_votes: Optional[Dict[str, float]] = None,
    z_ucb: float = 1.0,
    claimed_gamma_used: Optional[float] = None,
    claimed_stop: Optional[bool] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Verify MARS calibrated contraction gamma>=0.5 floor and warmup UCB (Eqs. 6-8)."""
    errors: List[str] = []
    if n_elig < 0 or z_ucb < 0:
        return {"pass": False, "errors": ["MARS_CAL_INVALID_WARMUP_PARAMS"]}
    if gamma_warmup < 0.5 - 1e-9 or gamma_warmup > 1.0 + 1e-9:
        errors.append(
            f"MARS_CAL_GAMMA_WARMUP_OUT_OF_RANGE: gamma_warmup={gamma_warmup:.4f} must lie in [0.5, 1.0] (Eq. 6)"
        )
    if claimed_gamma_used is not None and claimed_gamma_used < 0.5 - 1e-9:
        errors.append(
            f"MARS_CAL_GAMMA_BELOW_HALF_FLOOR: claimed gamma={claimed_gamma_used:.4f} < 0.5 violates "
            f"MARS Eq. 6 hard contraction floor (risks severe accuracy collapse)"
        )

    gamma_clamped = max(0.5, min(1.0, gamma_warmup))
    gamma_out = min(1.0, gamma_clamped + z_ucb / math.sqrt(n_elig)) if n_elig > 0 else 1.0

    votes: Dict[str, float] = {}
    for ans, w in (completed_votes or {}).items():
        votes[ans] = votes.get(ans, 0.0) + float(w)
    for s in active_samples:
        ans = str(s["answer"])
        votes[ans] = votes.get(ans, 0.0) + float(s["w"])

    if not votes:
        return {"pass": False, "errors": ["MARS_CAL_NO_VOTES"]}

    leader = max(votes.keys(), key=lambda a: (votes[a], a))
    V_L = votes[leader]
    challengers = [k for k, v in votes.items() if k != leader and v > 0.0] + ["__unseen__"]

    slacks: Dict[str, float] = {}
    gammas_cal: Dict[str, float] = {}
    for k in challengers:
        V_k = 0.0 if k == "__unseen__" else votes[k]
        M_k = V_L - V_k
        Gamma_k = 0.0
        for s in active_samples:
            ans = str(s["answer"])
            w = float(s["w"])
            q = float(s["q"])
            if ans == leader:
                c_jk = 2.0 * gamma_out * w
            elif ans == k:
                c_jk = -w
            else:
                c_jk = gamma_out * w
            Gamma_k += q * c_jk
        gammas_cal[k] = Gamma_k
        slacks[k] = M_k - Gamma_k

    worst_k = min(slacks.keys(), key=lambda k: slacks[k])
    min_slack = slacks[worst_k]
    can_stop = min_slack >= -1e-9

    if (
        claimed_gamma_used is not None
        and claimed_gamma_used >= 0.5 - 1e-9
        and abs(claimed_gamma_used - gamma_out) > max(0.01, tol_rel * gamma_out)
    ):
        errors.append(
            f"MARS_CAL_UCB_MISMATCH: claimed gamma={claimed_gamma_used:.4f} vs exact warmup UCB "
            f"gamma_out=min(1, {gamma_clamped:.3f} + {z_ucb:.2f}/sqrt({n_elig}))={gamma_out:.4f}"
        )
    if claimed_stop is not None and bool(claimed_stop) != can_stop:
        errors.append(
            f"MARS_CAL_STOP_MISMATCH: claimed stop={claimed_stop} vs calibrated stop={can_stop} "
            f"(gamma_out={gamma_out:.4f}, worst={worst_k}, Gamma_cal={gammas_cal[worst_k]:.2f}, "
            f"slack={min_slack:.2f})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "leader": leader,
        "gamma_out": round(gamma_out, 4),
        "worst_challenger": worst_k,
        "worst_gamma_cal": round(gammas_cal[worst_k], 4),
        "min_slack": round(min_slack, 4),
        "can_stop": can_stop,
    }


# ---------------------------------------------------------------------------
# 7. Repair-Prompt Hint Builder (serve.py integration)
# ---------------------------------------------------------------------------

def build_w106_aiscg2_nfpa92_mars_hint(findings: Any) -> str:
    """Emit concise, domain-specific repair guidance when Wave 106 findings trigger."""
    blob = str(findings).lower()
    hints: List[str] = []
    if any(k in blob for k in ("g21_", "g22_", "aisc", "plate girder", "tfa", "cv1", "cv2", "phi_v", "web shear")):
        hints.append(
            "AISC 360-22 Ch.G: phi_v=1.00 applies ONLY to stocky rolled I-shapes "
            "(h/tw<=2.24*sqrt(E/Fy)), else phi_v=0.90; full §G2.2 TFA is forbidden on end panels "
            "or a/h>3.0; use 3-branch Cv2 incl. elastic 1.51*kv*E/((h/tw)^2*Fy) for h/tw>1.37*sqrt(kv*E/Fy)."
        )
    if any(k in blob for k in ("nfpa92", "stairwell", "pressurization", "door_force", "stack", "909.6", "rankine")):
        hints.append(
            "NFPA 92/IBC §909: Door force F=F_dc+5.20*W*A*dP/(2*(W-d))<=30 lbf (keep F_dc & lever arm); "
            "stack dP=7.64*(1/To_R-1/Ts_R)*H in Rankine (degF+459.67); min dP=0.05 in.wg sprinklered "
            "vs 0.10/0.14/0.18 nonsprinklered."
        )
    if any(k in blob for k in ("mars_", "hoeffding", "contraction", "gamma_out", "unseen", "stopping")):
        hints.append(
            "MARS (arXiv:2606.12935v1): Include unseen challenger and Hoeffding eps=w_max*sqrt(2*N_active*ln(N/delta)); "
            "enforce calibrated contraction floor gamma>=0.5 with warmup UCB gamma_out=min(1, gamma_w+z/sqrt(n_elig))."
        )
    return " | ".join(hints) if hints else "OK"


# ---------------------------------------------------------------------------
# 8. Deterministic 12/12 Selftest Suite (6 PASS + 6 Sabotage Traps)
# ---------------------------------------------------------------------------

def run_wave106_selftest() -> Dict[str, Any]:
    """Run 12 deterministic unit tests (6 valid PASS + 6 sabotage FAIL catches)."""
    checks: Dict[str, bool] = {}

    # 1. AISC 360-22 §G2.1 PASS (built-up plate girder h=60, tw=0.375, Fy=50, a=90 -> phi*Vn=270.31 k)
    r1 = verify_aisc360_22_g21_web_shear(
        h_in=60.0, t_w_in=0.375, F_y_ksi=50.0, E_ksi=29000.0,
        is_rolled_i=False, a_in=90.0,
        claimed_phi_v=0.90, claimed_k_v=7.2222, claimed_Cv1=0.444961,
        claimed_Vn_kips=300.35, claimed_phi_Vn_kips=270.31,
    )
    checks["T01_aisc_g21_builtup_pass"] = r1["pass"]

    # 2. AISC 360-22 §G2.1 SABOTAGE (phi_v=1.00 on built-up plate girder -> +11.11% unconservative)
    r2 = verify_aisc360_22_g21_web_shear(
        h_in=60.0, t_w_in=0.375, F_y_ksi=50.0, E_ksi=29000.0,
        is_rolled_i=False, a_in=90.0,
        claimed_phi_v=1.00, claimed_phi_Vn_kips=300.35,
    )
    checks["T02_aisc_g21_phi1_sabotage_caught"] = (not r2["pass"]) and any("G21_PHI_V_MISMATCH" in e for e in r2["errors"])

    # 3. AISC 360-22 §G2.2 PASS (interior panel TFA Eq. G2-7 -> Cv2=0.247079, phi*Vn=370.73 k)
    r3 = verify_aisc360_22_g22_tfa_shear(
        h_in=60.0, t_w_in=0.375, a_in=90.0, F_y_ksi=50.0, E_ksi=29000.0,
        is_end_panel=False, A_fc_in2=16.0, A_ft_in2=16.0, b_fc_in=16.0, b_ft_in=16.0,
        claimed_tfa_permitted=True, claimed_Cv2=0.247079,
        claimed_Vn_kips=411.92, claimed_phi_Vn_kips=370.73,
    )
    checks["T03_aisc_g22_interior_tfa_pass"] = r3["pass"]

    # 4. AISC 360-22 §G2.2 SABOTAGE (end panel claiming full §G2.2 TFA + omitting 1.37 elastic Cv2)
    r4 = verify_aisc360_22_g22_tfa_shear(
        h_in=60.0, t_w_in=0.375, a_in=90.0, F_y_ksi=50.0, E_ksi=29000.0,
        is_end_panel=True, A_fc_in2=16.0, A_ft_in2=16.0, b_fc_in=16.0, b_ft_in=16.0,
        claimed_tfa_permitted=True, claimed_Cv2=0.444961, claimed_phi_Vn_kips=370.73,
    )
    checks["T04_aisc_g22_endpanel_cv2_sabotage_caught"] = (
        (not r4["pass"])
        and any("G22_TFA_FORBIDDEN_END_PANEL" in e for e in r4["errors"])
        and any("G22_CV2_MISMATCH" in e for e in r4["errors"])
    )

    # 5. NFPA 92 / IBC §909.6.2 PASS (3x7 door, d=0.25, F_dc=12, dP=0.25 -> F=26.89 lbf <= 30, dP_max=0.3022)
    r5 = verify_nfpa92_door_opening_force(
        W_ft=3.0, H_ft=7.0, d_ft=0.25, F_dc_lbf=12.0, delta_P_inwg=0.25,
        sprinklered=True, is_pressurized_stair_alt=True,
        claimed_F_lbf=26.8909, claimed_delta_P_max_inwg=0.3022,
        claimed_min_delta_P_inwg=0.10, claimed_pass=True,
    )
    checks["T05_nfpa92_door_force_pass"] = r5["pass"]

    # 6. NFPA 92 / IBC §909.6.2 SABOTAGE (omitting F_dc & lever arm at dP=0.35 -> 19.11 lbf FALSE PASS vs 32.85 lbf)
    r6 = verify_nfpa92_door_opening_force(
        W_ft=3.0, H_ft=7.0, d_ft=0.25, F_dc_lbf=12.0, delta_P_inwg=0.35,
        sprinklered=False, ceiling_height_ft=15.0,
        claimed_F_lbf=19.11, claimed_min_delta_P_inwg=0.05, claimed_pass=True,
    )
    checks["T06_nfpa92_door_fdc_sabotage_caught"] = (
        (not r6["pass"])
        and any("NFPA92_DOOR_FORCE_MISMATCH" in e for e in r6["errors"])
        and any("NFPA92_MIN_DP_MISMATCH" in e for e in r6["errors"])
        and any("NFPA92_COMPLIANCE_MISMATCH" in e for e in r6["errors"])
    )

    # 7. NFPA 92 Stack Effect PASS (20-story H=240 ft, To=10 F, Ts=70 F -> dP_stack=0.4422, top_F=44.30 lbf, single_point_ok=False)
    r7 = verify_nfpa92_stairwell_stack_effect(
        H_ft=240.0, T_o_F=10.0, T_s_F=70.0, bottom_margin_inwg=0.10,
        claimed_delta_P_stack_inwg=0.4422, claimed_top_F_lbf=44.30,
        claimed_single_point_ok=False,
    )
    checks["T07_nfpa92_stack_rankine_pass"] = r7["pass"]

    # 8. NFPA 92 Stack Effect SABOTAGE (using degF instead of Rankine -> 157.17 in.wg & claiming single_point_ok=True)
    r8 = verify_nfpa92_stairwell_stack_effect(
        H_ft=240.0, T_o_F=10.0, T_s_F=70.0, bottom_margin_inwg=0.10,
        claimed_delta_P_stack_inwg=157.17, claimed_single_point_ok=True,
    )
    checks["T08_nfpa92_stack_degf_sabotage_caught"] = (
        (not r8["pass"])
        and any("NFPA92_STACK_DP_MISMATCH" in e for e in r8["errors"])
        and any("NFPA92_STACK_SINGLE_POINT_MISMATCH" in e for e in r8["errors"])
    )

    # Shared MARS synthetic active trace state:
    # N=512, completed A=160, B=60, C=10, D=10 (240 completed); 272 active (q=0.15, w=1.0):
    # A has 120 active (total 280), B has 120 active (total 180), C has 16 (total 26), D has 16 (total 26).
    # Wait: let's match exact benchmark from MARS analysis:
    # M_{A vs B}=100, M_{A vs C}=100? Let's construct exact:
    # Completed: A=220, B=120, C=120 (wait sum=460>240). Better:
    # Completed: A=140, B=40, C=40, D=20 (sum=240).
    # Active (272, w=1.0, q=0.15): A=120, B=120, C=16, D=16 -> totals: A=260, B=160, C=56, D=36.
    # For B: M_B=100, Gamma_B=0.15*(2*120 - 120 + 32) = 0.15*152 = 22.8.
    # For C: M_C=204, Gamma_C=0.15*(2*120 - 16 + 136) = 0.15*360 = 54.0.
    # For unseen: M_bot=260, Gamma_bot=0.15*(2*120 + 152) = 0.15*392 = 58.8.
    # With N=512, N_active=272, delta=0.05 -> eps = sqrt(2*272*ln(512/0.05)) = 70.8754.
    # If we want M - Gamma = 59.20 < 70.8754 (exact Trap 1!), set completed A=120, B=20, C=60, D=40 ->
    # Or simpler: active (272, w=1.0, q=0.15): A=136, B=136 (total active=272), completed A=120, B=20 ->
    # Wait: A=256, B=156 -> M_B=100, Gamma_B = 0.15*(2*136 - 136) = 20.4.
    # If q=0.30: Gamma_B = 0.30*136 = 40.80! M_B - Gamma_B = 59.20 > 0, but slack = 59.20 - 70.8754 = -11.6754!
    # And p_fail = exp(-59.20^2 / (2*272)) = 1.591e-3 (16.3x above delta/N = 9.766e-5)! Exact match!
    active_mars = (
        [{"answer": "A", "w": 1.0, "q": 0.30} for _ in range(136)]
        + [{"answer": "B", "w": 1.0, "q": 0.30} for _ in range(136)]
    )
    completed_mars = {"A": 120.0, "B": 20.0}

    # 9. MARS Certified Stopping PASS (correctly refuses premature stop when slack=-11.68 < 0)
    r9 = verify_mars_certified_stopping(
        N_total=512, delta=0.05,
        active_samples=active_mars, completed_votes=completed_mars,
        claimed_stop=False, claimed_epsilon=70.8754, claimed_min_slack=-11.6754,
    )
    checks["T09_mars_certified_stopping_pass"] = r9["pass"]

    # 10. MARS Certified Stopping SABOTAGE (omitting Hoeffding eps -> falsely claims stop=True)
    r10 = verify_mars_certified_stopping(
        N_total=512, delta=0.05,
        active_samples=active_mars, completed_votes=completed_mars,
        claimed_stop=True, claimed_epsilon=0.0,
    )
    checks["T10_mars_no_eps_sabotage_caught"] = (
        (not r10["pass"])
        and any("MARS_CERT_STOP_MISMATCH" in e for e in r10["errors"])
        and any("MARS_CERT_EPSILON_MISMATCH" in e for e in r10["errors"])
    )

    # 11. MARS Calibrated Contraction UCB PASS (gamma_warmup=0.55, n_elig=16, z=1.0 -> gamma_out=0.80)
    # With active_mars_cal (q=0.50, A=136, B=136 -> Gamma_B(0.80) = 0.50*(2*0.80*136 - 136) = 40.8 vs M_B=100;
    # let's use A=200, B=72 active at q=0.50, completed A=0, B=28 -> V_A=200, V_B=100, M_B=100.
    # At raw gamma=0.55: Gamma_B = 0.50*(2*0.55*200 - 72) = 74.0 <= 100 (false stop!).
    # At UCB gamma_out=0.80: Gamma_B = 0.50*(2*0.80*200 - 72) = 124.0 > 100 (stop=False!).)
    active_cal = (
        [{"answer": "A", "w": 1.0, "q": 0.50} for _ in range(200)]
        + [{"answer": "B", "w": 1.0, "q": 0.50} for _ in range(72)]
    )
    completed_cal = {"A": 0.0, "B": 28.0}
    r11 = verify_mars_calibrated_contraction_ucb(
        gamma_warmup=0.55, n_elig=16,
        active_samples=active_cal, completed_votes=completed_cal,
        z_ucb=1.0, claimed_gamma_used=0.80, claimed_stop=False,
    )
    checks["T11_mars_calibrated_ucb_pass"] = r11["pass"]

    # 12. MARS Calibrated Contraction SABOTAGE (illegal gamma=0.40 < 0.5 & premature stop=True)
    r12 = verify_mars_calibrated_contraction_ucb(
        gamma_warmup=0.55, n_elig=16,
        active_samples=active_cal, completed_votes=completed_cal,
        z_ucb=1.0, claimed_gamma_used=0.40, claimed_stop=True,
    )
    checks["T12_mars_gamma_floor_sabotage_caught"] = (
        (not r12["pass"])
        and any("MARS_CAL_GAMMA_BELOW_HALF_FLOOR" in e for e in r12["errors"])
        and any("MARS_CAL_STOP_MISMATCH" in e for e in r12["errors"])
    )

    passed = sum(1 for v in checks.values() if v)
    return {
        "wave": "Wave106_v10.93",
        "pass": passed == len(checks),
        "passed": passed,
        "total": len(checks),
        "checks": checks,
    }


if __name__ == "__main__":
    import json
    res = run_wave106_selftest()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["pass"] else 1)
