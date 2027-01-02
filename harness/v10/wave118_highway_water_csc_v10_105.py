"""APEX-HERMES v10.105 — Wave 118: AASHTO Green Book Highway Geometric Design +
Water/Wastewater Settling & US EPA Disinfection CT + Conformal Social Choice (arXiv:2604.07667v2).

Pure-Python stdlib (`math` only) deterministic verification guards:
1. AASHTO SSD on Grade, Horizontal Curve Superelevation & Horizontal Sightline Offset (HSO).
2. AASHTO Crest & Sag Parabolic Vertical Curves (S <= L vs S > L branch enforcement & K=L/A).
3. Discrete Settling (Stokes laminar Re<1 vs Fair & Geyer transition drag) & Clarifier SOR.
4. US EPA Disinfection CT (T10 = BF*T0 baffling factor) & Chick-Watson log10 Inactivation.
5. Conformal Social Choice Theorem 1 Linear Opinion Pool Margin Robustness (arXiv:2604.07667v2).
6. Conformal Social Choice Theorem 2 / Prop. 3 Finite-Sample Split Conformal Action Gate (arXiv:2604.07667v2).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence

G_SI = 9.81
EPA_BAFFLING_FACTORS: Dict[str, float] = {
    "unbaffled": 0.1,
    "poor": 0.3,
    "average": 0.5,
    "superior": 0.7,
    "perfect": 1.0,
}


# ---------------------------------------------------------------------------
# Guard 1: AASHTO Green Book SSD on Grade, Horizontal Curve R_min & HSO
# ---------------------------------------------------------------------------
def verify_aashto_ssd_horizontal_curve(
    V_design: float,
    G_decimal: float,
    e_decimal: float,
    f_side: float,
    R_design: float,
    units: str = "us",
    t_react_s: float = 2.5,
    S_for_hso: Optional[float] = None,
    claimed_ssd: Optional[float] = None,
    claimed_R_min: Optional[float] = None,
    claimed_hso: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify AASHTO Green Book SSD on grade, horizontal curve R_min, and HSO."""
    errors: List[str] = []
    unit_key = units.strip().lower()
    if unit_key not in ("us", "si"):
        return {"passed": False, "errors": [f"Unsupported units='{units}' (use 'us' or 'si')."]}
    if V_design <= 0 or R_design <= 0 or f_side <= 0 or e_decimal < 0:
        return {"passed": False, "errors": ["Invalid design speed, radius, or superelevation parameters."]}
    if abs(G_decimal) >= 0.30:
        return {"passed": False, "errors": [f"Grade G_decimal={G_decimal} looks like percent instead of decimal."]}
    if e_decimal >= 0.25:
        return {"passed": False, "errors": [f"Superelevation e_decimal={e_decimal} looks like percent instead of decimal."]}

    if unit_key == "us":
        a_decel, g_val, c_r, c_b, c_h = 11.2, 32.2, 1.47, 30.0, 15.0
        other_ch = 127.0
    else:
        a_decel, g_val, c_r, c_b, c_h = 3.4, 9.81, 0.278, 254.0, 127.0
        other_ch = 15.0

    denom_ssd = (a_decel / g_val) + G_decimal
    if denom_ssd <= 0:
        return {"passed": False, "errors": ["Downgrade exceeds deceleration capability."]}
    d_r = c_r * V_design * t_react_s
    d_b = (V_design ** 2) / (c_b * denom_ssd)
    ssd_exact = d_r + d_b

    R_min_exact = (V_design ** 2) / (c_h * (e_decimal + f_side))
    S_use = S_for_hso if S_for_hso is not None else ssd_exact
    hso_exact = R_design * (1.0 - math.cos(S_use / (2.0 * R_design)))

    # Silent trap references
    ssd_G_pct_trap = d_r + (V_design ** 2) / (c_b * ((a_decel / g_val) + G_decimal * 100.0))
    R_min_e_pct_trap = (V_design ** 2) / (c_h * (e_decimal * 100.0 + f_side))
    R_min_factor_swap_trap = (V_design ** 2) / (other_ch * (e_decimal + f_side))
    hso_deg_in_cos_trap = R_design * (1.0 - math.cos(28.65 * S_use / R_design))

    if claimed_ssd is not None:
        if abs(claimed_ssd - ssd_exact) / max(abs(ssd_exact), 1e-6) > rel_tol:
            trap_note = ""
            if abs(claimed_ssd - ssd_G_pct_trap) / max(abs(ssd_G_pct_trap), 1e-6) <= 0.02:
                trap_note = " [G-AS-PERCENT TRAP: entered grade G as percent instead of decimal in SSD denominator!]"
            errors.append(f"SSD mismatch: claimed={claimed_ssd:.2f} vs exact={ssd_exact:.2f}.{trap_note}")

    if claimed_R_min is not None:
        if abs(claimed_R_min - R_min_exact) / max(abs(R_min_exact), 1e-6) > rel_tol:
            trap_note = ""
            if abs(claimed_R_min - R_min_e_pct_trap) / max(abs(R_min_e_pct_trap), 1e-6) <= 0.02:
                trap_note = " [E-AS-PERCENT TRAP: entered superelevation e as percent instead of decimal!]"
            elif abs(claimed_R_min - R_min_factor_swap_trap) / max(abs(R_min_factor_swap_trap), 1e-6) <= 0.02:
                trap_note = " [15-VS-127 FACTOR SWAP TRAP: mixed US (15) and SI (127) horizontal curve factors!]"
            errors.append(f"Horizontal R_min mismatch: claimed={claimed_R_min:.2f} vs exact={R_min_exact:.2f}.{trap_note}")

    if claimed_hso is not None:
        if abs(claimed_hso - hso_exact) / max(abs(hso_exact), 1e-6) > rel_tol:
            trap_note = ""
            if abs(claimed_hso - hso_deg_in_cos_trap) <= max(0.5, 0.05 * abs(hso_deg_in_cos_trap)):
                trap_note = " [DEGREES-IN-COS TRAP: passed 28.65*S/R degrees directly into radian math.cos()!]"
            errors.append(f"Horizontal Sightline Offset (HSO) mismatch: claimed={claimed_hso:.4f} vs exact={hso_exact:.4f}.{trap_note}")

    return {
        "passed": len(errors) == 0,
        "units": unit_key,
        "ssd_exact": round(ssd_exact, 4),
        "R_min_exact": round(R_min_exact, 4),
        "hso_exact": round(hso_exact, 4),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 2: AASHTO Parabolic Vertical Curves (Crest & Sag, S <= L vs S > L)
# ---------------------------------------------------------------------------
def verify_aashto_vertical_curve(
    curve_type: str,
    S_sight: float,
    G1_pct: float,
    G2_pct: float,
    units: str = "us",
    claimed_L: Optional[float] = None,
    claimed_K: Optional[float] = None,
    claimed_branch: Optional[str] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify AASHTO Crest/Sag vertical curve minimum length L, branch (S<=L vs S>L), and K=L/A."""
    errors: List[str] = []
    ctype = curve_type.strip().lower()
    unit_key = units.strip().lower()
    if ctype not in ("crest", "sag") or unit_key not in ("us", "si"):
        return {"passed": False, "errors": ["curve_type must be crest/sag and units must be us/si."]}
    A_pct = abs(G2_pct - G1_pct)
    if S_sight <= 0 or A_pct <= 0:
        return {"passed": False, "errors": ["Sight distance S and algebraic grade difference A must be positive."]}

    if ctype == "crest":
        denom = 2158.0 if unit_key == "us" else 658.0
    else:
        denom = (400.0 + 3.5 * S_sight) if unit_key == "us" else (120.0 + 3.5 * S_sight)

    L_le = (A_pct * (S_sight ** 2)) / denom
    if S_sight <= L_le + 1e-9:
        branch = "S<=L"
        L_exact = L_le
        L_wrong_branch = 2.0 * S_sight - denom / A_pct
    else:
        branch = "S>L"
        L_exact = 2.0 * S_sight - denom / A_pct
        L_wrong_branch = L_le

    K_exact = L_exact / A_pct

    if claimed_branch is not None and claimed_branch.strip().replace(" ", "") != branch:
        errors.append(f"Vertical curve branch mismatch: claimed='{claimed_branch}' vs exact='{branch}' (S={S_sight}, L={L_exact:.2f}).")

    if claimed_L is not None:
        if abs(claimed_L - L_exact) / max(abs(L_exact), 1e-6) > rel_tol:
            trap_note = ""
            if abs(claimed_L - L_wrong_branch) / max(abs(L_wrong_branch), 1e-6) <= 0.015:
                trap_note = f" [S>L-BRANCH TRAP: applied wrong vertical curve branch (exact branch is {branch})!]"
            errors.append(f"Vertical curve length L mismatch: claimed={claimed_L:.2f} vs exact={L_exact:.2f}.{trap_note}")

    if claimed_K is not None and abs(claimed_K - K_exact) / max(abs(K_exact), 1e-6) > rel_tol:
        errors.append(f"Vertical curvature K=L/A mismatch: claimed={claimed_K:.2f} vs exact={K_exact:.2f}.")

    return {
        "passed": len(errors) == 0,
        "curve_type": ctype,
        "A_pct": round(A_pct, 4),
        "branch": branch,
        "L_exact": round(L_exact, 4),
        "K_exact": round(K_exact, 4),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 3: Discrete Settling (Stokes vs Fair & Geyer Transition) & Clarifier SOR
# ---------------------------------------------------------------------------
def verify_stokes_clarifier_settling(
    d_m: float,
    rho_p_kg_m3: float,
    rho_w_kg_m3: float,
    mu_pa_s: float,
    Q_m3_s: float,
    A_s_m2: float,
    claimed_vs_m_s: Optional[float] = None,
    claimed_eta: Optional[float] = None,
    claimed_laminar_valid: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify discrete particle settling (laminar Stokes vs iterative transition drag) and ideal clarifier removal."""
    errors: List[str] = []
    if d_m <= 0 or rho_p_kg_m3 <= rho_w_kg_m3 or rho_w_kg_m3 <= 0 or mu_pa_s <= 0 or Q_m3_s <= 0 or A_s_m2 <= 0:
        return {"passed": False, "errors": ["Invalid settling or clarifier parameters."]}

    vs_stokes = G_SI * (rho_p_kg_m3 - rho_w_kg_m3) * (d_m ** 2) / (18.0 * mu_pa_s)
    re_stokes = rho_w_kg_m3 * vs_stokes * d_m / mu_pa_s
    laminar_valid = re_stokes < 1.0

    if laminar_valid:
        vs_true = vs_stokes
        re_true = re_stokes
        cd_true = 24.0 / max(re_true, 1e-12)
    else:
        vs_cur = vs_stokes
        for _ in range(120):
            re_cur = max(rho_w_kg_m3 * vs_cur * d_m / mu_pa_s, 1e-9)
            cd_cur = 24.0 / re_cur + 3.0 / math.sqrt(re_cur) + 0.34 if re_cur <= 1000.0 else 0.40
            vs_next = math.sqrt((4.0 * G_SI * (rho_p_kg_m3 - rho_w_kg_m3) * d_m) / (3.0 * cd_cur * rho_w_kg_m3))
            vs_new = 0.5 * vs_cur + 0.5 * vs_next
            if abs(vs_new - vs_cur) / max(vs_new, 1e-12) < 1e-10:
                vs_cur = vs_new
                break
            vs_cur = vs_new
        vs_true = vs_cur
        re_true = rho_w_kg_m3 * vs_true * d_m / mu_pa_s
        cd_true = 24.0 / re_true + 3.0 / math.sqrt(re_true) + 0.34 if re_true <= 1000.0 else 0.40

    v0_sor = Q_m3_s / A_s_m2
    eta_exact = min(1.0, vs_true / v0_sor)
    eta_stokes_trap = min(1.0, vs_stokes / v0_sor)

    if claimed_laminar_valid is not None and bool(claimed_laminar_valid) != laminar_valid:
        errors.append(f"Stokes laminar validity mismatch: claimed={claimed_laminar_valid} vs exact={laminar_valid} (Re_stokes={re_stokes:.3f}).")

    if claimed_vs_m_s is not None:
        if abs(claimed_vs_m_s - vs_true) / max(vs_true, 1e-12) > rel_tol:
            trap_note = ""
            if (not laminar_valid) and abs(claimed_vs_m_s - vs_stokes) / max(vs_stokes, 1e-12) <= 0.02:
                trap_note = f" [BLIND-STOKES-RE>1 TRAP: applied Stokes Law at Re={re_stokes:.2f}>1 instead of transition drag C_D!]"
            errors.append(f"Settling velocity v_s mismatch: claimed={claimed_vs_m_s:.6f} vs exact={vs_true:.6f} m/s.{trap_note}")

    if claimed_eta is not None:
        if abs(claimed_eta - eta_exact) > 0.015:
            trap_note = ""
            if (not laminar_valid) and abs(claimed_eta - eta_stokes_trap) <= 0.015 and abs(eta_stokes_trap - eta_exact) > 0.03:
                trap_note = " [STOKES-FALSE-CAPTURE TRAP: blind Stokes overstated clarifier removal efficiency!]"
            errors.append(f"Clarifier removal efficiency eta mismatch: claimed={claimed_eta:.4f} vs exact={eta_exact:.4f}.{trap_note}")

    return {
        "passed": len(errors) == 0,
        "laminar_valid": laminar_valid,
        "re_stokes": round(re_stokes, 4),
        "re_true": round(re_true, 4),
        "cd_true": round(cd_true, 4),
        "vs_true_m_s": round(vs_true, 6),
        "v0_sor_m_s": round(v0_sor, 6),
        "eta_exact": round(eta_exact, 4),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 4: US EPA Disinfection CT (T10 Baffling Factor) & Chick-Watson log10
# ---------------------------------------------------------------------------
def verify_epa_disinfection_ct_chick_watson(
    V_m3: float,
    Q_m3_min: float,
    C_mg_L: float,
    CT_req: float,
    baffling_condition: str = "average",
    k_prime_ln: Optional[float] = None,
    n_order: float = 1.0,
    claimed_CT_calc: Optional[float] = None,
    claimed_compliant: Optional[bool] = None,
    claimed_log10_inact: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify US EPA CT=C*T10 (T10=BF*T0) compliance and Chick-Watson log10 inactivation."""
    errors: List[str] = []
    bf_key = baffling_condition.strip().lower()
    if bf_key not in EPA_BAFFLING_FACTORS:
        return {"passed": False, "errors": [f"Unknown baffling_condition='{baffling_condition}'."]}
    if V_m3 <= 0 or Q_m3_min <= 0 or C_mg_L <= 0 or CT_req <= 0:
        return {"passed": False, "errors": ["V_m3, Q_m3_min, C_mg_L, and CT_req must be positive."]}

    BF = EPA_BAFFLING_FACTORS[bf_key]
    T0_min = V_m3 / Q_m3_min
    T10_min = BF * T0_min
    CT_calc = C_mg_L * T10_min
    CT_T0_trap = C_mg_L * T0_min
    ratio = CT_calc / CT_req
    compliant = ratio >= 1.0 - 1e-9

    log10_exact: Optional[float] = None
    log10_no_ln10_trap: Optional[float] = None
    if k_prime_ln is not None:
        log10_no_ln10_trap = k_prime_ln * (C_mg_L ** n_order) * T10_min
        log10_exact = log10_no_ln10_trap / math.log(10.0)

    if claimed_CT_calc is not None:
        if abs(claimed_CT_calc - CT_calc) / max(CT_calc, 1e-6) > rel_tol:
            trap_note = ""
            if BF < 1.0 and abs(claimed_CT_calc - CT_T0_trap) / max(CT_T0_trap, 1e-6) <= 0.015:
                trap_note = f" [T0-VS-T10 BAFFLING TRAP: used theoretical T0 instead of T10=BF*T0 (BF={BF}, {1.0/BF:.2f}x overstatement)!]"
            errors.append(f"Disinfection CT_calc mismatch: claimed={claimed_CT_calc:.2f} vs exact={CT_calc:.2f} mg*min/L.{trap_note}")

    if claimed_compliant is not None and bool(claimed_compliant) != compliant:
        errors.append(
            f"EPA CT compliance verdict mismatch: claimed={claimed_compliant} vs exact={compliant} "
            f"(CT_calc={CT_calc:.2f} vs CT_req={CT_req:.2f}, ratio={ratio:.4f})."
        )

    if claimed_log10_inact is not None and log10_exact is not None:
        if abs(claimed_log10_inact - log10_exact) / max(log10_exact, 1e-6) > rel_tol:
            trap_note = ""
            if log10_no_ln10_trap is not None and abs(claimed_log10_inact - log10_no_ln10_trap) / max(log10_no_ln10_trap, 1e-6) <= 0.015:
                trap_note = " [LN10-CHICK-WATSON TRAP: forgot to divide natural-log k'*C^n*t by ln(10)=2.3026!]"
            errors.append(f"Chick-Watson log10 inactivation mismatch: claimed={claimed_log10_inact:.4f} vs exact={log10_exact:.4f}.{trap_note}")

    return {
        "passed": len(errors) == 0,
        "BF": BF,
        "T0_min": round(T0_min, 4),
        "T10_min": round(T10_min, 4),
        "CT_calc": round(CT_calc, 4),
        "ratio": round(ratio, 4),
        "compliant": compliant,
        "log10_inact": round(log10_exact, 4) if log10_exact is not None else None,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 5: Conformal Social Choice Theorem 1 Margin Robustness (arXiv:2604.07667v2)
# ---------------------------------------------------------------------------
def verify_csc_margin_robustness(
    agent_probs: Sequence[Dict[str, float]],
    weights: Sequence[float],
    epsilons: Sequence[float],
    claimed_top1: Optional[str] = None,
    claimed_certified: Optional[bool] = None,
) -> Dict[str, Any]:
    """Verify Conformal Social Choice Theorem 1: top-1 invariance iff Delta(x) > 2*sum(w_i*eps_i)."""
    errors: List[str] = []
    n = len(agent_probs)
    if n == 0 or len(weights) != n or len(epsilons) != n:
        return {"passed": False, "errors": ["agent_probs, weights, and epsilons must have equal non-empty length."]}
    if any(w < 0 for w in weights) or abs(sum(weights) - 1.0) > 1e-6:
        return {"passed": False, "errors": ["Weights must be non-negative and sum to 1.0."]}
    if any(e < 0 for e in epsilons):
        return {"passed": False, "errors": ["Perturbation bounds epsilons must be non-negative."]}

    labels = sorted({lbl for dist in agent_probs for lbl in dist})
    if len(labels) < 2:
        return {"passed": False, "errors": ["At least 2 candidate labels are required."]}

    pooled: Dict[str, float] = {lbl: 0.0 for lbl in labels}
    for w, dist in zip(weights, agent_probs):
        for lbl in labels:
            pooled[lbl] += w * dist.get(lbl, 0.0)

    ranked = sorted(pooled.items(), key=lambda kv: (-kv[1], kv[0]))
    top1_lbl, p1 = ranked[0]
    top2_lbl, p2 = ranked[1]
    delta_margin = p1 - p2
    linf_bound = sum(w * e for w, e in zip(weights, epsilons))
    two_linf = 2.0 * linf_bound
    certified = delta_margin > two_linf + 1e-12

    if claimed_top1 is not None and claimed_top1 != top1_lbl:
        errors.append(f"Linear opinion pool top-1 mismatch: claimed='{claimed_top1}' vs exact='{top1_lbl}'.")
    if claimed_certified is not None and bool(claimed_certified) != certified:
        errors.append(
            f"CSC Theorem 1 invariance certificate mismatch: claimed={claimed_certified} vs exact={certified} "
            f"(Delta={delta_margin:.4f} vs 2*sum(w*eps)={two_linf:.4f})."
        )

    return {
        "passed": len(errors) == 0,
        "top1": top1_lbl,
        "top2": top2_lbl,
        "delta_margin": round(delta_margin, 6),
        "two_linf_bound": round(two_linf, 6),
        "certified_invariant": certified,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 6: Conformal Social Choice Theorem 2 / Prop. 3 Action Gate (arXiv:2604.07667v2)
# ---------------------------------------------------------------------------
def verify_csc_conformal_action_policy(
    cal_scores: Sequence[float],
    alpha: float,
    pooled_probs: Dict[str, float],
    claimed_q_hat: Optional[float] = None,
    claimed_action: Optional[str] = None,
) -> Dict[str, Any]:
    """Verify exact finite-sample split conformal quantile k=ceil((n+1)(1-alpha)) and Prop. 3 action gate."""
    errors: List[str] = []
    n_cal = len(cal_scores)
    if n_cal == 0 or not (0.0 < alpha < 1.0) or not pooled_probs:
        return {"passed": False, "errors": ["Invalid calibration scores, alpha, or pooled_probs."]}

    sorted_s = sorted(cal_scores)
    k_rank = math.ceil((n_cal + 1) * (1.0 - alpha))
    q_hat = sorted_s[k_rank - 1] if k_rank <= n_cal else 1.0
    tau = 1.0 - q_hat

    # Naive bug reference (omitting +1 finite-sample correction)
    k_naive = max(1, min(n_cal, math.ceil(n_cal * (1.0 - alpha))))
    q_naive = sorted_s[k_naive - 1]

    pred_set = sorted([lbl for lbl, p in pooled_probs.items() if p >= tau - 1e-12])
    if len(pred_set) == 1:
        action = "AUTOMATE"
    elif len(pred_set) >= 2:
        action = "ESCALATE"
    else:
        action = "ANOMALY"

    if claimed_q_hat is not None and abs(claimed_q_hat - q_hat) > 1e-4:
        trap_note = ""
        if abs(q_naive - q_hat) > 1e-4 and abs(claimed_q_hat - q_naive) <= 1e-4:
            trap_note = " [MISSING-+1-QUANTILE TRAP: omitted (n_cal+1) finite-sample split-conformal correction!]"
        errors.append(f"Conformal quantile q_hat mismatch: claimed={claimed_q_hat:.4f} vs exact={q_hat:.4f} (k={k_rank}/{n_cal}).{trap_note}")

    if claimed_action is not None and claimed_action.strip().upper() != action:
        errors.append(f"CSC Prop. 3 action mismatch: claimed='{claimed_action}' vs exact='{action}' (set={pred_set}, tau={tau:.4f}).")

    return {
        "passed": len(errors) == 0,
        "k_rank": k_rank,
        "q_hat": round(q_hat, 6),
        "tau": round(tau, 6),
        "pred_set": pred_set,
        "action": action,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Repair Hint Builder for serve.py
# ---------------------------------------------------------------------------
def build_wave118_highway_water_csc_hint(findings: Any) -> str:
    txt = str(findings).lower()
    hints: List[str] = []
    if any(k in txt for k in ("ssd", "aashto", "superelevation", "hso", "sightline")):
        hints.append(
            "AASHTO-SSD-HORIZ: Enter grade G and superelevation e as DECIMALS (not percent), use 15 (US) vs 127 (SI), "
            "and compute HSO = R*(1 - cos(S/(2R))) in radians."
        )
    if any(k in txt for k in ("crest", "sag", "vertical curve", "s>l")):
        hints.append(
            "AASHTO-VERTICAL: Check S<=L vs S>L boundary after computing L; use 2*S - denom/A when S > L."
        )
    if any(k in txt for k in ("stokes", "clarifier", "settling", "overflow", "sor")):
        hints.append(
            "WATER-STOKES-SOR: Check Re<1 before Stokes Law (else iterate C_D=24/Re+3/sqrt(Re)+0.34); ideal discrete removal depends only on A_s, not depth H."
        )
    if any(k in txt for k in ("baffling", "t10", "disinfection", "chick-watson", "epa ct")):
        hints.append(
            "EPA-CT-CHICKWATSON: Always multiply theoretical T0 by US EPA baffling factor BF (T10=BF*T0) and divide natural-log Chick-Watson by ln(10)."
        )
    if any(k in txt for k in ("conformal", "2604.07667", "opinion pool", "automate", "escalate")):
        hints.append(
            "CSC-2604.07667: Certify top-1 invariance only if Delta > 2*sum(w_i*eps_i); use k=ceil((n_cal+1)*(1-alpha)) and AUTOMATE strictly on |C(x)|=1."
        )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# 12/12 Self-Test Suite (6 Nominal PASS + 6 Realistic Sabotage FAIL)
# ---------------------------------------------------------------------------
def run_wave118_selftest() -> Dict[str, Any]:
    checks: Dict[str, bool] = {}

    # 1. AASHTO Downgrade SSD + Horizontal R_min & HSO PASS
    r1 = verify_aashto_ssd_horizontal_curve(
        V_design=60.0, G_decimal=-0.04, e_decimal=0.06, f_side=0.12, R_design=1400.0,
        units="us", S_for_hso=615.0,
        claimed_ssd=610.33, claimed_R_min=1333.33, claimed_hso=33.6345,
    )
    checks["T01_aashto_ssd_horiz_pass"] = r1["passed"]

    # 2. AASHTO Sabotage: G-as-percent SSD + 127-vs-15 swap + degrees-in-cos HSO FAIL
    r2 = verify_aashto_ssd_horizontal_curve(
        V_design=60.0, G_decimal=-0.04, e_decimal=0.06, f_side=0.12, R_design=1400.0,
        units="us", S_for_hso=615.0,
        claimed_ssd=187.64, claimed_R_min=157.48, claimed_hso=0.2571,
    )
    checks["T02_aashto_ssd_horiz_traps_caught"] = (
        (not r2["passed"])
        and any("G-AS-PERCENT TRAP" in e for e in r2["errors"])
        and any("15-VS-127 FACTOR SWAP TRAP" in e for e in r2["errors"])
        and any("DEGREES-IN-COS TRAP" in e for e in r2["errors"])
    )

    # 3. AASHTO Crest vertical curve S > L PASS (L=233.43 ft, K=66.69)
    r3 = verify_aashto_vertical_curve(
        curve_type="crest", S_sight=425.0, G1_pct=1.5, G2_pct=-2.0, units="us",
        claimed_L=233.43, claimed_K=66.69, claimed_branch="S>L",
    )
    checks["T03_aashto_vert_crest_pass"] = r3["passed"]

    # 4. AASHTO Sabotage: applied S<=L formula (292.95 ft) when S>L FAIL
    r4 = verify_aashto_vertical_curve(
        curve_type="crest", S_sight=425.0, G1_pct=1.5, G2_pct=-2.0, units="us",
        claimed_L=292.95, claimed_branch="S<=L",
    )
    checks["T04_aashto_vert_branch_trap_caught"] = (not r4["passed"]) and any("S>L-BRANCH TRAP" in e for e in r4["errors"])

    # 5. Transition-regime quartz sand settling (Re=5.26, vs=0.0264 m/s, eta=0.7920) PASS
    r5 = verify_stokes_clarifier_settling(
        d_m=2.0e-4, rho_p_kg_m3=2650.0, rho_w_kg_m3=998.2, mu_pa_s=1.002e-3,
        Q_m3_s=0.08, A_s_m2=2.40,
        claimed_vs_m_s=0.026401, claimed_eta=0.7920, claimed_laminar_valid=False,
    )
    checks["T05_water_transition_settling_pass"] = r5["passed"]

    # 6. Settling Sabotage: blind Stokes at Re=7.16>1 -> false 100% capture FAIL
    r6 = verify_stokes_clarifier_settling(
        d_m=2.0e-4, rho_p_kg_m3=2650.0, rho_w_kg_m3=998.2, mu_pa_s=1.002e-3,
        Q_m3_s=0.08, A_s_m2=2.40,
        claimed_vs_m_s=0.035937, claimed_eta=1.00, claimed_laminar_valid=True,
    )
    checks["T06_water_blind_stokes_trap_caught"] = (
        (not r6["passed"])
        and any("BLIND-STOKES-RE>1 TRAP" in e for e in r6["errors"])
        and any("STOKES-FALSE-CAPTURE TRAP" in e for e in r6["errors"])
    )

    # 7. US EPA CT Average baffling (BF=0.5 -> CT=75 < 112 FAIL, Chick-Watson=2.0089-log) PASS
    r7 = verify_epa_disinfection_ct_chick_watson(
        V_m3=1200.0, Q_m3_min=8.0, C_mg_L=1.0, CT_req=112.0, baffling_condition="average",
        k_prime_ln=0.061676, claimed_CT_calc=75.0, claimed_compliant=False, claimed_log10_inact=2.0089,
    )
    checks["T07_epa_ct_chick_watson_pass"] = r7["passed"]

    # 8. EPA CT Sabotage: used T0=150 min (false PASS) + forgot ln(10) in Chick-Watson (4.6257-log) FAIL
    r8 = verify_epa_disinfection_ct_chick_watson(
        V_m3=1200.0, Q_m3_min=8.0, C_mg_L=1.0, CT_req=112.0, baffling_condition="average",
        k_prime_ln=0.061676, claimed_CT_calc=150.0, claimed_compliant=True, claimed_log10_inact=4.6257,
    )
    checks["T08_epa_ct_t0_ln10_traps_caught"] = (
        (not r8["passed"])
        and any("T0-VS-T10 BAFFLING TRAP" in e for e in r8["errors"])
        and any("LN10-CHICK-WATSON TRAP" in e for e in r8["errors"])
    )

    # 9. CSC Theorem 1 Margin Robustness PASS (Delta=0.502 > 2*0.05=0.10)
    r9 = verify_csc_margin_robustness(
        agent_probs=[{"A": 0.72, "B": 0.20, "C": 0.08}, {"A": 0.68, "B": 0.22, "C": 0.10}, {"A": 0.70, "B": 0.18, "C": 0.12}],
        weights=[0.5, 0.3, 0.2], epsilons=[0.05, 0.05, 0.05],
        claimed_top1="A", claimed_certified=True,
    )
    checks["T09_csc_margin_robust_pass"] = r9["passed"]

    # 10. CSC Theorem 1 Sabotage: claiming certified=True when 2*sum(w*eps)=0.53 >= Delta=0.502 FAIL
    r10 = verify_csc_margin_robustness(
        agent_probs=[{"A": 0.72, "B": 0.20, "C": 0.08}, {"A": 0.68, "B": 0.22, "C": 0.10}, {"A": 0.70, "B": 0.18, "C": 0.12}],
        weights=[0.5, 0.3, 0.2], epsilons=[0.30, 0.25, 0.20],
        claimed_top1="A", claimed_certified=True,
    )
    checks["T10_csc_margin_sabotage_caught"] = (not r10["passed"]) and any("invariance certificate mismatch" in e for e in r10["errors"])

    # 11. CSC Theorem 2 / Prop. 3 Action Gate PASS (n_cal=19, alpha=0.05 -> q_hat=0.62, AUTOMATE)
    cal19 = [0.05, 0.08, 0.10, 0.12, 0.15, 0.18, 0.20, 0.22, 0.25, 0.28, 0.30, 0.33, 0.36, 0.40, 0.44, 0.48, 0.52, 0.58, 0.62]
    r11 = verify_csc_conformal_action_policy(
        cal_scores=cal19, alpha=0.05, pooled_probs={"A": 0.72, "B": 0.20, "C": 0.08},
        claimed_q_hat=0.62, claimed_action="AUTOMATE",
    )
    checks["T11_csc_conformal_automate_pass"] = r11["passed"]

    # 12. CSC Sabotage: missing +1 quantile correction at n_cal=18 (0.58 vs 1.0) + false AUTOMATE on non-singleton FAIL
    r12 = verify_csc_conformal_action_policy(
        cal_scores=cal19[:18], alpha=0.05, pooled_probs={"A": 0.54, "B": 0.40, "C": 0.06},
        claimed_q_hat=0.58, claimed_action="AUTOMATE",
    )
    checks["T12_csc_quantile_action_traps_caught"] = (
        (not r12["passed"])
        and any("MISSING-+1-QUANTILE TRAP" in e for e in r12["errors"])
        and any("Prop. 3 action mismatch" in e for e in r12["errors"])
    )

    passed_count = sum(1 for v in checks.values() if v)
    return {
        "wave": 118,
        "version": "v10.105",
        "passed": passed_count == len(checks),
        "passed_count": passed_count,
        "total": len(checks),
        "checks": checks,
    }


if __name__ == "__main__":
    import json
    res = run_wave118_selftest()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["passed"] else 1)
