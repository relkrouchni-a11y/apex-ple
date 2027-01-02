"""APEX-HERMES v10.78 (Wave 91):
1. ANSI/AISC 360-22 Chapter I (§I3.1a, §I3.2d, §I8.2a) Composite Steel-Concrete Beam
   Effective Width b_eff, Stud Strength Q_n (R_g, R_p), Concrete Cap 0.85*f'_c*A_c, and >=25% Composite Action.
2. API Std 520 Part I/II (10th Ed.) Pressure Relief Valve (PSV) Critical & Subcritical Gas/Vapor Sizing
   (P_1 absolute psia/kPa_a, P_cf/P_1, C(k), F_2(r,k), K_c=0.90 rupture disc, <=3% inlet loss, <=10% built-up BP).
3. Deterministic Absolute-vs-Gauge Pressure, Absolute-vs-Delta Temperature, and g_c=32.174 EEU Scale Audit.
4. UAA (arXiv:2610.22858v1) Uncertainty-Aware Pruning & Budgeting (UAP+UAB) with Remark 2(ii) Numeric Safety Guard.

Zero external dependencies (pure Python stdlib). Deterministic, audit-grade physics guards.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1-2. ANSI/AISC 360-22 Chapter I Composite Steel-Concrete Beam Guards
# ---------------------------------------------------------------------------

def aisc360_22_rg_rp(
    deck_orientation: str,
    studs_per_rib: int = 1,
    wr_over_hr: float = 2.0,
    e_mid_ht_in: float = 1.5,
) -> Tuple[float, float]:
    """Return (R_g, R_p) per ANSI/AISC 360-22 §I8.2a (solid slab Rp=0.75, NOT legacy 1.0)."""
    ori = deck_orientation.lower().strip()
    if ori == "solid":
        return 1.00, 0.75
    if ori == "parallel":
        return (1.00 if wr_over_hr >= 1.5 else 0.85), 0.75
    # perpendicular formed steel deck
    if studs_per_rib <= 1:
        rg = 1.00
    elif studs_per_rib == 2:
        rg = 0.85
    else:
        rg = 0.70
    rp = 0.75 if e_mid_ht_in >= 2.0 else 0.60
    return rg, rp


def check_aisc_composite_stud_qn(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 1: AISC 360-22 §I8.2a Eq. (I8-1) stud nominal shear strength Q_n."""
    errors: List[Dict[str, Any]] = []
    d_sa = float(spec["d_sa_in"])
    fc_ksi = float(spec["fc_ksi"])
    wc_pcf = float(spec.get("wc_pcf", 145.0))
    fu_ksi = float(spec.get("fu_ksi", 65.0))
    ori = str(spec.get("deck_orientation", "perpendicular"))
    studs_per_rib = int(spec.get("studs_per_rib", 2))
    wr_over_hr = float(spec.get("wr_over_hr", 2.0))
    e_mid_ht_in = float(spec.get("e_mid_ht_in", 1.5))
    rel_tol = float(spec.get("rel_tol", 0.02))

    A_sa = math.pi * (d_sa ** 2) / 4.0
    Ec_ksi = (wc_pcf ** 1.5) * math.sqrt(fc_ksi)
    rg, rp = aisc360_22_rg_rp(ori, studs_per_rib, wr_over_hr, e_mid_ht_in)
    q_conc = 0.5 * A_sa * math.sqrt(fc_ksi * Ec_ksi)
    q_steel = rg * rp * A_sa * fu_ksi
    q_n = min(q_conc, q_steel)

    if spec.get("claimed_Qn_kips") is not None:
        c_q = float(spec["claimed_Qn_kips"])
        if abs(c_q - q_n) / max(q_n, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE91_AISC_COMPOSITE_STUD_QN_FAIL",
                "detail": (
                    f"AISC 360-22 §I8.2a stud Q_n mismatch: claimed={c_q:.2f} k vs exact={q_n:.2f} k "
                    f"(rel_err={100.0 * (c_q - q_n) / q_n:+.2f}%, R_g={rg:.2f}, R_p={rp:.2f}, "
                    f"conc={q_conc:.2f} k, steel_cap={q_steel:.2f} k)."
                ),
            })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {"A_sa_in2": A_sa, "Ec_ksi": Ec_ksi, "R_g": rg, "R_p": rp, "Qn_kips": q_n},
    }


def check_aisc_composite_beff_cap(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 2: AISC 360-22 §I3.1a effective width, §I3.2d concrete cap 0.85*f'_c*A_c, and >=25% ratio."""
    errors: List[Dict[str, Any]] = []
    L_in = float(spec["L_ft"]) * 12.0
    s_left_in = float(spec["s_left_in"])
    s_right_in = float(spec["s_right_in"])
    edge_left_in = float(spec.get("edge_left_in", 1e9))
    edge_right_in = float(spec.get("edge_right_in", 1e9))
    tc_in = float(spec["tc_in"])
    fc_ksi = float(spec["fc_ksi"])
    Fy_ksi = float(spec["Fy_ksi"])
    As_in2 = float(spec["As_in2"])
    sum_Qn_kips = float(spec["sum_Qn_kips"])
    rel_tol = float(spec.get("rel_tol", 0.02))

    b_left = min(L_in / 8.0, s_left_in / 2.0, edge_left_in)
    b_right = min(L_in / 8.0, s_right_in / 2.0, edge_right_in)
    b_eff = b_left + b_right
    C_conc = 0.85 * fc_ksi * b_eff * tc_in
    C_steel = Fy_ksi * As_in2
    C_f = min(C_conc, C_steel)
    V_prime = min(C_f, sum_Qn_kips)
    a_in = V_prime / max(0.85 * fc_ksi * b_eff, 1e-9)
    comp_ratio = sum_Qn_kips / max(C_f, 1e-9)

    if spec.get("claimed_b_eff_in") is not None:
        c_b = float(spec["claimed_b_eff_in"])
        if abs(c_b - b_eff) / max(b_eff, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE91_AISC_COMPOSITE_BEFF_CAP_FAIL",
                "detail": f"AISC §I3.1a b_eff mismatch: claimed={c_b:.2f} in vs exact={b_eff:.2f} in.",
            })

    if spec.get("claimed_V_prime_kips") is not None:
        c_v = float(spec["claimed_V_prime_kips"])
        if abs(c_v - V_prime) / max(V_prime, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE91_AISC_COMPOSITE_BEFF_CAP_FAIL",
                "detail": (
                    f"Horizontal shear transfer V' mismatch: claimed={c_v:.1f} k vs exact={V_prime:.1f} k "
                    f"(0.85*f'c*Ac={C_conc:.1f} k, Fy*As={C_steel:.1f} k, sum_Qn={sum_Qn_kips:.1f} k)."
                ),
            })

    if spec.get("claimed_a_in") is not None and float(spec["claimed_a_in"]) > tc_in + 1e-4:
        errors.append({
            "code": "WAVE91_AISC_COMPOSITE_BEFF_CAP_FAIL",
            "detail": f"Unphysical compression block depth a={float(spec['claimed_a_in']):.3f} in > topping tc={tc_in:.3f} in.",
        })

    if spec.get("claimed_use_I_equiv", False) and comp_ratio < 0.25:
        errors.append({
            "code": "WAVE91_AISC_COMPOSITE_BEFF_CAP_FAIL",
            "detail": f"Composite ratio {100.0 * comp_ratio:.1f}% < 25% minimum (AISC C-I3.2 prohibits I_equiv).",
        })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {"b_eff_in": b_eff, "C_conc_kips": C_conc, "C_steel_kips": C_steel, "V_prime_kips": V_prime, "a_in": a_in, "comp_ratio": comp_ratio},
    }


# ---------------------------------------------------------------------------
# 3 & 6. API Std 520 Part I/II (10th Ed.) PSV Gas/Vapor Sizing & Chatter Guards
# ---------------------------------------------------------------------------

def api520_c_uscs(k: float) -> float:
    return 520.0 * math.sqrt(k * ((2.0 / (k + 1.0)) ** ((k + 1.0) / (k - 1.0))))


def api520_f2(r: float, k: float) -> float:
    return math.sqrt((k / (k - 1.0)) * (r ** (2.0 / k)) * ((1.0 - (r ** ((k - 1.0) / k))) / (1.0 - r)))


def check_api520_psv_sizing(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 3: API 520 Part I USCS critical/subcritical gas sizing (psia, °R, K_d, K_b, K_c)."""
    errors: List[Dict[str, Any]] = []
    W_lbh = float(spec["W_lb_hr"])
    P_set_psig = float(spec["P_set_psig"])
    overpressure = float(spec.get("overpressure_frac", 0.10))
    P_atm_psia = float(spec.get("P_atm_psia", 14.7))
    P2_psia = float(spec.get("P2_psia", P_atm_psia))
    T_F = float(spec["T_F"])
    M = float(spec["M_lb_lbmol"])
    k = float(spec["k"])
    Z = float(spec.get("Z", 1.0))
    Kd = float(spec.get("Kd", 0.975))
    Kb = float(spec.get("Kb", 1.0))
    has_rupture_disc = bool(spec.get("has_rupture_disc", False))
    Kc = float(spec.get("Kc", 0.90 if has_rupture_disc else 1.0))
    rel_tol = float(spec.get("rel_tol", 0.02))

    P1_psia = P_set_psig * (1.0 + overpressure) + P_atm_psia
    T_R = T_F + 459.67
    rc = (2.0 / (k + 1.0)) ** (k / (k - 1.0))
    P_cf_psia = rc * P1_psia
    is_critical = P2_psia <= P_cf_psia
    C_val = api520_c_uscs(k)

    if is_critical:
        A_req = (W_lbh / (C_val * Kd * P1_psia * Kb * Kc)) * math.sqrt((T_R * Z) / M)
    else:
        r = P2_psia / P1_psia
        F2 = api520_f2(r, k)
        A_req = (W_lbh / (735.0 * F2 * Kd * Kc)) * math.sqrt((T_R * Z) / (M * P1_psia * (P1_psia - P2_psia)))

    if has_rupture_disc and spec.get("claimed_Kc") is not None and float(spec["claimed_Kc"]) > 0.95 and not bool(spec.get("certified_combo_kc", False)):
        errors.append({
            "code": "WAVE91_API520_PSV_CRITICAL_SIZING_FAIL",
            "detail": f"Upstream rupture disc present without certified combo factor: claimed K_c={spec['claimed_Kc']} (API 520 default is 0.90).",
        })

    if spec.get("claimed_A_in2") is not None:
        c_a = float(spec["claimed_A_in2"])
        if abs(c_a - A_req) / max(A_req, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE91_API520_PSV_CRITICAL_SIZING_FAIL",
                "detail": (
                    f"API 520 required orifice area mismatch: claimed={c_a:.4f} in2 vs exact={A_req:.4f} in2 "
                    f"(rel_err={100.0 * (c_a - A_req) / A_req:+.2f}%; check psia={P1_psia:.2f}, T_R={T_R:.2f}, K_c={Kc:.2f})."
                ),
            })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {"P1_psia": P1_psia, "P_cf_psia": P_cf_psia, "is_critical": is_critical, "C_uscs": C_val, "A_req_in2": A_req},
    }


def check_api520_inlet_loss_chatter(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 6: API 520 Part II <=3% inlet loss and conventional valve <=10% built-up backpressure."""
    errors: List[Dict[str, Any]] = []
    P_set_psig = float(spec["P_set_psig"])
    dP_inlet_psi = float(spec.get("dP_inlet_psi", 0.0))
    built_up_bp_psi = float(spec.get("built_up_bp_psi", 0.0))
    valve_type = str(spec.get("valve_type", "conventional")).lower().strip()

    inlet_pct = 100.0 * dP_inlet_psi / max(P_set_psig, 1e-9)
    bp_pct = 100.0 * built_up_bp_psi / max(P_set_psig, 1e-9)

    if inlet_pct > 3.0 + 1e-6 and spec.get("claimed_inlet_pass", True):
        errors.append({
            "code": "WAVE91_API520_INLET_LOSS_CHATTER_FAIL",
            "detail": f"API 520 Part II inlet loss {inlet_pct:.2f}% > 3.0% of set pressure ({dP_inlet_psi:.2f}/{P_set_psig:.1f} psi): destructive valve chatter risk.",
        })
    if valve_type == "conventional" and bp_pct > 10.0 + 1e-6 and spec.get("claimed_bp_pass", True):
        errors.append({
            "code": "WAVE91_API520_INLET_LOSS_CHATTER_FAIL",
            "detail": f"Conventional PSV built-up backpressure {bp_pct:.2f}% > 10.0% of set pressure (switch to balanced bellows or pilot-operated).",
        })
    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": {"inlet_loss_pct": inlet_pct, "built_up_bp_pct": bp_pct}}


# ---------------------------------------------------------------------------
# 4. Deterministic Absolute-vs-Gauge Pressure, Temp Scale & g_c=32.174 Audit
# ---------------------------------------------------------------------------

def check_scale_gauge_abs_gc(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 4: Catch psig/barg in absolute equations, °C/°F in gas laws, offset on dT, or missing g_c=32.174."""
    errors: List[Dict[str, Any]] = []
    if spec.get("requires_abs_pressure", False):
        pu = str(spec.get("pressure_unit", "")).lower().strip()
        if pu in {"psig", "barg", "kpag", "psi", "bar"}:
            errors.append({
                "code": "WAVE91_SCALE_GAUGE_ABS_GC_FAIL",
                "detail": f"Gauge/ambiguous pressure unit '{pu}' used in absolute-pressure equation (convert to psia/bara/kPa_a).",
            })
    if spec.get("requires_abs_temp", False):
        tu = str(spec.get("temp_unit", "")).lower().strip()
        if tu in {"c", "°c", "degc", "f", "°f", "degf"}:
            errors.append({
                "code": "WAVE91_SCALE_GAUGE_ABS_GC_FAIL",
                "detail": f"Relative temperature unit '{tu}' used in absolute-scale law (convert to K or °R).",
            })
    if spec.get("is_temp_difference", False) and spec.get("offset_added_to_delta_T", False):
        errors.append({
            "code": "WAVE91_SCALE_GAUGE_ABS_GC_FAIL",
            "detail": "Erroneously added +273.15 or +459.67 offset to a temperature difference dT.",
        })
    if spec.get("mixes_lbm_and_lbf", False) and not bool(spec.get("divided_by_gc_32_174", False)):
        errors.append({
            "code": "WAVE91_SCALE_GAUGE_ABS_GC_FAIL",
            "detail": "EEU equation mixes lbm and lbf without dividing by g_c = 32.174 lbm*ft/(lbf*s^2) (~32.17x error).",
        })
    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": {"checked": True}}


# ---------------------------------------------------------------------------
# 5. UAA (arXiv:2610.22858v1) Uncertainty-Aware Pruning & Budgeting Gate
# ---------------------------------------------------------------------------

def uaa_allocate(
    sibling_scores_per_state: Sequence[Sequence[float]],
    base_k: int,
    base_b: int,
    lam: float = 0.5,
) -> List[Tuple[List[int], int]]:
    """Training-free black-box UAA (UAP+UAB) score-variance budget allocator (arXiv:2610.22858v1)."""
    raw_u: List[float] = []
    for scores in sibling_scores_per_state:
        n = len(scores)
        if n <= 1:
            raw_u.append(0.0)
        else:
            mu = sum(scores) / n
            raw_u.append(sum((s - mu) ** 2 for s in scores) / n)
    u_min, u_max = min(raw_u), max(raw_u)
    denom = u_max - u_min
    k_hat = max(1, base_k // 2)
    b_hat = max(1, base_b // 2)
    out: List[Tuple[List[int], int]] = []
    for scores, u in zip(sibling_scores_per_state, raw_u):
        u_norm = 0.0 if denom == 0.0 else (u - u_min) / denom
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        if u_norm < lam:
            out.append((ranked[:k_hat], b_hat))
        else:
            out.append((ranked[:base_k], base_b))
    return out


def check_uaa_tree_budget_gate(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 5: Enforce UAA Remark 2(ii) safety (no text-similarity pruning on sign/digit discrepancy)."""
    errors: List[Dict[str, Any]] = []
    alloc = uaa_allocate(
        spec["sibling_scores_per_state"],
        base_k=int(spec.get("base_k", 4)),
        base_b=int(spec.get("base_b", 4)),
        lam=float(spec.get("lam", 0.5)),
    )
    if bool(spec.get("has_numeric_sign_or_digit_diff", False)) and bool(spec.get("pruned_by_text_similarity_only", False)):
        errors.append({
            "code": "WAVE91_UAA_TREE_BUDGET_GATE_FAIL",
            "detail": (
                "UAA Remark 2(ii) violation (arXiv:2610.22858v1): cannot prune sibling branch solely on high text "
                "similarity when a deterministic sign/digit/unit discrepancy is present."
            ),
        })
    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": {"allocations": alloc}}


# ---------------------------------------------------------------------------
# Live serve.py Repair Hint Builder
# ---------------------------------------------------------------------------

def build_w91_aisc_api520_scale_hint(findings: Sequence[Dict[str, Any]]) -> str:
    codes = {str(f.get("code", "")) for f in findings if isinstance(f, dict)}
    hints: List[str] = []
    if "WAVE91_AISC_COMPOSITE_STUD_QN_FAIL" in codes or "WAVE91_AISC_COMPOSITE_BEFF_CAP_FAIL" in codes:
        hints.append(
            "AISC_COMPOSITE_REPAIR: apply AISC 360-22 §I8.2a R_g/R_p (solid slab R_p=0.75; perp deck 2/rib R_g=0.85, "
            "weak R_p=0.60), cap V'<=min(0.85*f'c*b_eff*tc, Fy*As, sum_Qn), and require >=25% composite action for I_equiv."
        )
    if "WAVE91_API520_PSV_CRITICAL_SIZING_FAIL" in codes or "WAVE91_API520_INLET_LOSS_CHATTER_FAIL" in codes:
        hints.append(
            "API520_PSV_REPAIR: use absolute P_1=P_set*(1+OP)+P_atm and T_R/K, apply K_c=0.90 for upstream rupture disc, "
            "and verify inlet loss <=3% and conventional built-up backpressure <=10% of set pressure."
        )
    if "WAVE91_SCALE_GAUGE_ABS_GC_FAIL" in codes:
        hints.append(
            "SCALE_GC_REPAIR: convert psig/barg->psia/bara and °C/°F->K/°R for absolute laws (never offset dT), "
            "and divide by g_c=32.174 when mixing lbm and lbf."
        )
    if "WAVE91_UAA_TREE_BUDGET_GATE_FAIL" in codes:
        hints.append(
            "UAA_SAFETY_REPAIR: bypass UAA text-similarity pruning whenever siblings differ in numeric sign, digit, or unit."
        )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# Unified Wave 91 Orchestrator & Self-Test
# ---------------------------------------------------------------------------

def run_wave91_aisc_api520_uaa_scale_guard(
    aisc_stud_spec: Optional[Dict[str, Any]] = None,
    aisc_beff_spec: Optional[Dict[str, Any]] = None,
    api520_sizing_spec: Optional[Dict[str, Any]] = None,
    scale_gc_spec: Optional[Dict[str, Any]] = None,
    uaa_spec: Optional[Dict[str, Any]] = None,
    api520_chatter_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking: List[Dict[str, Any]] = []
    details: Dict[str, Any] = {}
    for name, sp, fn in [
        ("aisc_stud", aisc_stud_spec, check_aisc_composite_stud_qn),
        ("aisc_beff", aisc_beff_spec, check_aisc_composite_beff_cap),
        ("api520_sizing", api520_sizing_spec, check_api520_psv_sizing),
        ("scale_gc", scale_gc_spec, check_scale_gauge_abs_gc),
        ("uaa_gate", uaa_spec, check_uaa_tree_budget_gate),
        ("api520_chatter", api520_chatter_spec, check_api520_inlet_loss_chatter),
    ]:
        if sp is not None:
            r = fn(sp)
            details[name] = r
            blocking.extend(r["blocking_errors"])
    return {
        "passed": len(blocking) == 0,
        "blocking_errors": blocking,
        "repair_hint": build_w91_aisc_api520_scale_hint(blocking),
        "details": details,
    }


def run_wave91_selftest() -> Dict[str, Any]:
    clean = run_wave91_aisc_api520_uaa_scale_guard(
        aisc_stud_spec={"d_sa_in": 0.75, "fc_ksi": 4.0, "wc_pcf": 145.0, "fu_ksi": 65.0, "deck_orientation": "perpendicular", "studs_per_rib": 2, "e_mid_ht_in": 1.5, "claimed_Qn_kips": 14.65},
        aisc_beff_spec={"L_ft": 30.0, "s_left_in": 120.0, "s_right_in": 120.0, "edge_right_in": 6.0, "tc_in": 2.5, "fc_ksi": 3.0, "Fy_ksi": 50.0, "As_in2": 10.3, "sum_Qn_kips": 515.0, "claimed_b_eff_in": 51.0, "claimed_V_prime_kips": 325.1, "claimed_a_in": 2.5},
        api520_sizing_spec={"W_lb_hr": 15000.0, "P_set_psig": 100.0, "overpressure_frac": 0.10, "T_F": 100.0, "M_lb_lbmol": 28.97, "k": 1.40, "Z": 1.0, "has_rupture_disc": True, "claimed_A_in2": 1.6922},
        scale_gc_spec={"requires_abs_pressure": True, "pressure_unit": "psia", "requires_abs_temp": True, "temp_unit": "R", "mixes_lbm_and_lbf": True, "divided_by_gc_32_174": True},
        uaa_spec={"sibling_scores_per_state": [[0.90, 0.89, 0.91, 0.88], [0.95, 0.40, 0.20, 0.85]], "has_numeric_sign_or_digit_diff": False, "pruned_by_text_similarity_only": False},
        api520_chatter_spec={"P_set_psig": 100.0, "dP_inlet_psi": 2.2, "built_up_bp_psi": 8.0, "valve_type": "conventional"},
    )
    assert clean["passed"], f"Wave 91 clean selftest failed: {clean['blocking_errors']}"

    sab = run_wave91_aisc_api520_uaa_scale_guard(
        aisc_stud_spec={"d_sa_in": 0.75, "fc_ksi": 4.0, "wc_pcf": 145.0, "fu_ksi": 65.0, "deck_orientation": "perpendicular", "studs_per_rib": 2, "e_mid_ht_in": 1.5, "claimed_Qn_kips": 26.11},  # Rg=Rp=1.0 trap (+78.3%)
        aisc_beff_spec={"L_ft": 30.0, "s_left_in": 120.0, "s_right_in": 120.0, "edge_right_in": 6.0, "tc_in": 2.5, "fc_ksi": 3.0, "Fy_ksi": 50.0, "As_in2": 10.3, "sum_Qn_kips": 515.0, "claimed_V_prime_kips": 515.0, "claimed_a_in": 3.96},  # forgot 0.85*f'c*Ac cap
        api520_sizing_spec={"W_lb_hr": 15000.0, "P_set_psig": 100.0, "overpressure_frac": 0.10, "T_F": 100.0, "M_lb_lbmol": 28.97, "k": 1.40, "Z": 1.0, "has_rupture_disc": True, "claimed_A_in2": 0.7153},  # °F instead of °R (-57.7%)
        scale_gc_spec={"requires_abs_pressure": True, "pressure_unit": "psig", "requires_abs_temp": True, "temp_unit": "F", "mixes_lbm_and_lbf": True, "divided_by_gc_32_174": False},
        uaa_spec={"sibling_scores_per_state": [[0.90, 0.89, 0.91, 0.88], [0.95, 0.40, 0.20, 0.85]], "has_numeric_sign_or_digit_diff": True, "pruned_by_text_similarity_only": True},
        api520_chatter_spec={"P_set_psig": 100.0, "dP_inlet_psi": 4.8, "built_up_bp_psi": 14.0, "valve_type": "conventional"},
    )
    caught = sorted({e["code"] for e in sab["blocking_errors"]})
    expected = sorted([
        "WAVE91_AISC_COMPOSITE_STUD_QN_FAIL",
        "WAVE91_AISC_COMPOSITE_BEFF_CAP_FAIL",
        "WAVE91_API520_PSV_CRITICAL_SIZING_FAIL",
        "WAVE91_SCALE_GAUGE_ABS_GC_FAIL",
        "WAVE91_UAA_TREE_BUDGET_GATE_FAIL",
        "WAVE91_API520_INLET_LOSS_CHATTER_FAIL",
    ])
    assert caught == expected, f"Expected {expected}, got {caught}"
    return {"passed": True, "clean_passed": True, "sabotage_caught": len(caught), "codes": caught}


if __name__ == "__main__":
    print(run_wave91_selftest())
