"""APEX-HERMES v10.84 — Wave 97 Deterministic Guards:
1. ANSI/AISC 360-22 Chapter H §H1.1 Biaxial Flexure + Axial Compression (H1-1a vs H1-1b)
2. ANSI/AISC 360-22 Appendix 8 §8.2.1 Non-Sway Moment Amplification B_1 (C_m sign, 0.8*tau_b DAM, LRFD/ASD alpha)
3. Industrial Steam Spray Desuperheater (Attemperator) Mass-Energy Balance & Saturation Approach
4. Industrial Steam Flash Fraction x_flash=(h_f1-h_f2)/h_fg2 & Isenthalpic PRV Throttling Guard
5. CEGIS (arXiv:2606.11521v1) Monotonic Counterexample Set Accumulation & Full-Set Regression Gate
6. CEGIS Exact RepairScore(m, e, C) = 0.5*Compiles + 0.5*(1 - |e|/|C|) Argmax Selection & Clustering

100% Python stdlib, zero external dependencies.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Set


# ---------------------------------------------------------------------------
# 1 & 2. ANSI/AISC 360-22 §H1.1 Interaction & Appendix 8 B_1 Amplification
# ---------------------------------------------------------------------------
def compute_aisc_b1_amplification(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact ANSI/AISC 360-22 Appendix 8 §8.2.1 B_1 amplifier with Direct Analysis 0.8*tau_b."""
    P_r = float(spec["P_r"])
    E = float(spec.get("E", 29000.0))
    I = float(spec["I"])
    L_c1 = float(spec["L_c1"])  # in inches (K_1 * L)
    design_method = str(spec.get("design_method", "LRFD")).strip().upper()
    alpha = 1.0 if design_method == "LRFD" else 1.6
    use_dam = bool(spec.get("use_direct_analysis", True))

    # tau_b stiffness reduction (§C2.3)
    if "P_y" in spec and spec["P_y"] is not None:
        P_y = float(spec["P_y"])
    elif "F_y" in spec and "A_g" in spec:
        P_y = float(spec["F_y"]) * float(spec["A_g"])
    else:
        P_y = 1e12

    pr_py = (alpha * P_r) / P_y if P_y > 0.0 else 0.0
    if pr_py <= 0.5:
        tau_b = 1.0
    elif pr_py < 1.0:
        tau_b = 4.0 * pr_py * (1.0 - pr_py)
    else:
        tau_b = 0.0

    EI_eff = (0.8 * tau_b * E * I) if use_dam else (E * I)
    P_e1 = (math.pi ** 2) * EI_eff / (L_c1 ** 2)

    if spec.get("has_transverse_load", False):
        C_m = 1.0
    elif "C_m" in spec and spec["C_m"] is not None:
        C_m = float(spec["C_m"])
    else:
        # M1/M2 NEGATIVE for single curvature, POSITIVE for reverse (double) curvature
        m1_m2 = float(spec["M1_over_M2"])
        C_m = 0.6 - 0.4 * m1_m2

    denom = 1.0 - (alpha * P_r) / P_e1
    if denom <= 0.0:
        B_1_raw = math.inf
        B_1 = math.inf
    else:
        B_1_raw = C_m / denom
        B_1 = max(1.0, B_1_raw)

    return {
        "alpha": alpha,
        "tau_b": tau_b,
        "P_e1": P_e1,
        "C_m": C_m,
        "B_1_raw": B_1_raw,
        "B_1": B_1,
        "denom": denom,
    }


def compute_aisc_h1_interaction(
    P_r: float,
    P_c: float,
    M_rx: float,
    M_cx: float,
    M_ry: float = 0.0,
    M_cy: float = 1.0,
) -> Dict[str, Any]:
    """Exact ANSI/AISC 360-22 §H1.1 Eq. (H1-1a) / (H1-1b)."""
    pr_pc = P_r / P_c
    m_sum = (abs(M_rx) / M_cx) + (abs(M_ry) / M_cy if M_ry != 0.0 else 0.0)
    ir_h1_1a = pr_pc + (8.0 / 9.0) * m_sum
    ir_h1_1b = 0.5 * pr_pc + m_sum
    if pr_pc >= 0.2:
        eq_used = "H1-1a"
        ir = ir_h1_1a
    else:
        eq_used = "H1-1b"
        ir = ir_h1_1b
    return {
        "P_r_over_P_c": pr_pc,
        "M_sum": m_sum,
        "equation": eq_used,
        "IR": ir,
        "IR_H1_1a": ir_h1_1a,
        "IR_H1_1b": ir_h1_1b,
        "passes_unity": ir <= 1.0 + 1e-9,
    }


def verify_aisc_h1_interaction(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 1: WAVE97_AISC_H1_INTERACTION_FAIL."""
    res = compute_aisc_h1_interaction(
        P_r=float(spec["P_r"]),
        P_c=float(spec["P_c"]),
        M_rx=float(spec["M_rx"]),
        M_cx=float(spec["M_cx"]),
        M_ry=float(spec.get("M_ry", 0.0)),
        M_cy=float(spec.get("M_cy", 1.0)),
    )
    tol = float(spec.get("rel_tol", 0.015))
    issues: List[str] = []

    if "claimed_equation" in spec:
        ceq = str(spec["claimed_equation"]).strip()
        if ceq.upper() != res["equation"].upper():
            issues.append(
                f"Wrong AISC §H1.1 branch: claimed '{ceq}' for P_r/P_c={res['P_r_over_P_c']:.4f} "
                f"(must use {res['equation']})"
            )

    if "claimed_IR" in spec:
        cir = float(spec["claimed_IR"])
        if res["IR"] > 0 and abs(cir - res["IR"]) / res["IR"] > tol:
            other_ir = res["IR_H1_1b"] if res["equation"] == "H1-1a" else res["IR_H1_1a"]
            other_eq = "H1-1b" if res["equation"] == "H1-1a" else "H1-1a"
            if abs(cir - other_ir) / other_ir <= 0.01:
                issues.append(
                    f"Applied {other_eq} instead of {res['equation']} at P_r/P_c={res['P_r_over_P_c']:.4f}: "
                    f"claimed IR={cir:.4f} vs true IR={res['IR']:.4f}"
                )
            else:
                issues.append(f"AISC H1 interaction ratio mismatch: claimed IR={cir:.4f} vs true={res['IR']:.4f}")

    if "claimed_pass" in spec and bool(spec["claimed_pass"]) != res["passes_unity"]:
        issues.append(
            f"AISC H1 unity verdict mismatch: claimed_pass={spec['claimed_pass']} but IR={res['IR']:.4f}"
        )

    if issues:
        return {
            "passed": False,
            "code": "WAVE97_AISC_H1_INTERACTION_FAIL",
            "detail": "; ".join(issues),
            "computed": res,
        }
    return {"passed": True, "computed": res}


def verify_aisc_app8_b1_cm_dam(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 2: WAVE97_AISC_APP8_B1_CM_DAM_FAIL."""
    res = compute_aisc_b1_amplification(spec)
    tol = float(spec.get("rel_tol", 0.015))
    issues: List[str] = []

    if "claimed_B1" in spec:
        cb1 = float(spec["claimed_B1"])
        if math.isfinite(res["B_1"]) and abs(cb1 - res["B_1"]) / res["B_1"] > tol:
            diag: List[str] = []
            # Check M1/M2 sign flip
            if "M1_over_M2" in spec:
                flipped = compute_aisc_b1_amplification({**spec, "M1_over_M2": -float(spec["M1_over_M2"])})
                if abs(cb1 - flipped["B_1"]) / flipped["B_1"] <= 0.015:
                    diag.append("flipped M1/M2 curvature sign in C_m")
            # Check omitted 0.8 DAM reduction
            if spec.get("use_direct_analysis", True):
                nodam = compute_aisc_b1_amplification({**spec, "use_direct_analysis": False})
                if abs(cb1 - nodam["B_1"]) / nodam["B_1"] <= 0.015:
                    diag.append("omitted 0.8 Direct Analysis stiffness reduction in P_e1")
            if abs(cb1 - 1.0) <= 1e-3 and res["B_1"] > 1.02:
                diag.append("omitted B_1 second-order amplification")
            suffix = f" ({'; '.join(diag)})" if diag else ""
            issues.append(f"AISC App.8 B_1 mismatch: claimed={cb1:.4f} vs true={res['B_1']:.4f}{suffix}")

    if "claimed_C_m" in spec:
        ccm = float(spec["claimed_C_m"])
        if abs(ccm - res["C_m"]) > 0.015:
            issues.append(f"C_m mismatch: claimed={ccm:.4f} vs true={res['C_m']:.4f}")

    if "claimed_P_e1" in spec:
        cpe = float(spec["claimed_P_e1"])
        if abs(cpe - res["P_e1"]) / res["P_e1"] > tol:
            issues.append(f"P_e1 mismatch: claimed={cpe:.2f} vs true={res['P_e1']:.2f} (0.8*tau_b DAM)")

    if issues:
        return {
            "passed": False,
            "code": "WAVE97_AISC_APP8_B1_CM_DAM_FAIL",
            "detail": "; ".join(issues),
            "computed": res,
        }
    return {"passed": True, "computed": res}


# ---------------------------------------------------------------------------
# 3 & 4. Industrial Steam Desuperheater, Flash Steam & Isenthalpic Throttling
# ---------------------------------------------------------------------------
def verify_steam_desuperheater_balance(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 3: WAVE97_STEAM_DESUPERHEATER_BALANCE_FAIL."""
    m_s = float(spec["m_s"])
    h_in = float(spec["h_in"])
    h_out = float(spec["h_out"])
    h_w = float(spec["h_w"])
    tol = float(spec.get("rel_tol", 0.02))

    if h_out <= h_w or h_in < h_out:
        return {
            "passed": False,
            "code": "WAVE97_STEAM_DESUPERHEATER_BALANCE_FAIL",
            "detail": f"Invalid desuperheater enthalpy ordering: h_in={h_in}, h_out={h_out}, h_w={h_w}",
        }

    m_w_true = m_s * (h_in - h_out) / (h_out - h_w)
    m_out_true = m_s + m_w_true
    issues: List[str] = []

    if "claimed_m_w" in spec:
        cmw = float(spec["claimed_m_w"])
        if abs(cmw - m_w_true) / m_w_true > tol:
            wrong_denom = m_s * (h_in - h_out) / (h_in - h_w)
            if abs(cmw - wrong_denom) / wrong_denom <= 0.02:
                issues.append(
                    f"Desuperheater denominator bug (divided by h_in-h_w instead of h_out-h_w): "
                    f"claimed m_w={cmw:.2f} vs true m_w={m_w_true:.2f}"
                )
            elif cmw > 2.5 * m_w_true:
                issues.append(
                    f"Desuperheater likely omitted latent heat h_fg (used sensible c_p*dT): "
                    f"claimed m_w={cmw:.2f} vs true m_w={m_w_true:.2f}"
                )
            else:
                issues.append(f"Desuperheater spray water m_w mismatch: claimed={cmw:.2f} vs true={m_w_true:.2f}")

    if "claimed_m_out" in spec:
        cmout = float(spec["claimed_m_out"])
        if abs(cmout - m_out_true) / m_out_true > tol:
            issues.append(f"Outlet steam flow mismatch: claimed={cmout:.2f} vs true m_s+m_w={m_out_true:.2f}")

    if "T_out_C" in spec and "T_sat_C" in spec:
        min_app = float(spec.get("min_approach_C", 3.0))
        approach = float(spec["T_out_C"]) - float(spec["T_sat_C"])
        if approach < min_app - 1e-9:
            issues.append(
                f"Desuperheater saturation approach too small: T_out-T_sat={approach:.2f}C < {min_app:.1f}C (carryover risk)"
            )

    computed = {"m_w": m_w_true, "m_out": m_out_true}
    if issues:
        return {
            "passed": False,
            "code": "WAVE97_STEAM_DESUPERHEATER_BALANCE_FAIL",
            "detail": "; ".join(issues),
            "computed": computed,
        }
    return {"passed": True, "computed": computed}


def verify_steam_flash_throttle(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 4: WAVE97_STEAM_FLASH_THROTTLE_FAIL."""
    tol = float(spec.get("rel_tol", 0.02))
    issues: List[str] = []
    computed: Dict[str, Any] = {}

    if all(k in spec for k in ("h_f1", "h_f2", "h_fg2")):
        h_f1 = float(spec["h_f1"])
        h_f2 = float(spec["h_f2"])
        h_fg2 = float(spec["h_fg2"])
        x_flash = max(0.0, min(1.0, (h_f1 - h_f2) / h_fg2))
        computed["x_flash"] = x_flash
        if "claimed_x_flash" in spec:
            cxf = float(spec["claimed_x_flash"])
            if x_flash > 0 and abs(cxf - x_flash) / x_flash > tol:
                if "h_fg1" in spec:
                    wrong_up = (h_f1 - h_f2) / float(spec["h_fg1"])
                    if abs(cxf - wrong_up) / wrong_up <= 0.02:
                        issues.append(
                            f"Flash steam divided by upstream h_fg1 instead of downstream h_fg2: "
                            f"claimed x_flash={cxf:.4f} vs true={x_flash:.4f}"
                        )
                    else:
                        issues.append(f"Flash steam fraction mismatch: claimed={cxf:.4f} vs true={x_flash:.4f}")
                else:
                    issues.append(f"Flash steam fraction mismatch: claimed={cxf:.4f} vs true={x_flash:.4f}")

    if "T1_C" in spec and "T2_C" in spec and "P1_bar" in spec and "P2_bar" in spec:
        T1, T2 = float(spec["T1_C"]), float(spec["T2_C"])
        P1, P2 = float(spec["P1_bar"]), float(spec["P2_bar"])
        if P2 < P1 and abs(T2 - T1) < 1e-6 and spec.get("isenthalpic_prv", True):
            issues.append(
                f"Isothermal PRV fallacy: claimed T2={T2:.2f}C == T1={T1:.2f}C across P1={P1}->P2={P2} bar "
                f"(real-gas Joule-Thomson throttling cools steam at constant h)"
            )

    if issues:
        return {
            "passed": False,
            "code": "WAVE97_STEAM_FLASH_THROTTLE_FAIL",
            "detail": "; ".join(issues),
            "computed": computed,
        }
    return {"passed": True, "computed": computed}


# ---------------------------------------------------------------------------
# 5 & 6. CEGIS (arXiv:2606.11521v1) Monotonic Accumulation & RepairScore Gate
# ---------------------------------------------------------------------------
def verify_cegis_monotonic_regression(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 5: WAVE97_CEGIS_MONOTONIC_REGRESSION_FAIL."""
    prev_C: Set[str] = set(str(x) for x in spec["prev_counterexamples"])
    new_cex: Set[str] = set(str(x) for x in spec["new_counterexamples"])
    next_C: Set[str] = set(str(x) for x in spec["claimed_next_counterexamples"])
    expected_C = prev_C | new_cex
    issues: List[str] = []

    dropped = expected_C - next_C
    if dropped:
        issues.append(
            f"Non-monotonic CEGIS witness set: dropped {len(dropped)} prior counterexample(s) {sorted(dropped)[:3]}"
        )

    if "candidate_failed_set" in spec and spec.get("claimed_regression_free") is True:
        failed = set(str(x) for x in spec["candidate_failed_set"]) & expected_C
        if failed:
            issues.append(
                f"Candidate claimed regression-free but fails {len(failed)} accumulated counterexample(s) in C"
            )

    computed = {"expected_size": len(expected_C), "claimed_size": len(next_C), "dropped_count": len(dropped)}
    if issues:
        return {
            "passed": False,
            "code": "WAVE97_CEGIS_MONOTONIC_REGRESSION_FAIL",
            "detail": "; ".join(issues),
            "computed": computed,
        }
    return {"passed": True, "computed": computed}


def compute_cegis_repair_score(compiles: bool, failed_count: int, total_ce: int) -> float:
    """Exact arXiv:2606.11521v1 §4 RepairScore(m, e, C) = 0.5*Compiles + 0.5*(1 - |e|/|C|)."""
    c_val = 1.0 if compiles else 0.0
    sat_ratio = 1.0 if total_ce <= 0 else max(0.0, 1.0 - (failed_count / float(total_ce)))
    return 0.5 * c_val + 0.5 * sat_ratio


def verify_cegis_repair_score_selection(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 6: WAVE97_CEGIS_REPAIR_SCORE_SELECTION_FAIL."""
    total_ce = int(spec["total_counterexamples"])
    candidates: Sequence[Dict[str, Any]] = spec["candidates"]
    issues: List[str] = []

    best_id = None
    best_score = -1.0
    scores: Dict[str, float] = {}
    for cand in candidates:
        cid = str(cand["id"])
        sc = compute_cegis_repair_score(bool(cand["compiles"]), int(cand["failed_count"]), total_ce)
        scores[cid] = sc
        if sc > best_score + 1e-12:
            best_score = sc
            best_id = cid

    if "claimed_best_id" in spec and str(spec["claimed_best_id"]) != str(best_id):
        issues.append(
            f"CEGIS RepairScore argmax mismatch: claimed '{spec['claimed_best_id']}' "
            f"(score={scores.get(str(spec['claimed_best_id']), -1.0):.4f}) vs optimal '{best_id}' (score={best_score:.4f})"
        )

    if "claimed_best_score" in spec:
        cbs = float(spec["claimed_best_score"])
        if abs(cbs - best_score) > 1e-3:
            issues.append(f"CEGIS RepairScore value mismatch: claimed={cbs:.4f} vs true={best_score:.4f}")

    computed = {"best_id": best_id, "best_score": best_score, "scores": scores}
    if issues:
        return {
            "passed": False,
            "code": "WAVE97_CEGIS_REPAIR_SCORE_SELECTION_FAIL",
            "detail": "; ".join(issues),
            "computed": computed,
        }
    return {"passed": True, "computed": computed}


# ---------------------------------------------------------------------------
# Unified Wave 97 Guard Runner & Repair Hint
# ---------------------------------------------------------------------------
def run_wave97_aisch1_steam_cegis_guard(
    aisc_h1_spec: Optional[Dict[str, Any]] = None,
    aisc_b1_spec: Optional[Dict[str, Any]] = None,
    steam_desup_spec: Optional[Dict[str, Any]] = None,
    steam_flash_spec: Optional[Dict[str, Any]] = None,
    cegis_mono_spec: Optional[Dict[str, Any]] = None,
    cegis_score_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking_errors: List[Dict[str, Any]] = []
    checks: Dict[str, Any] = {}

    dispatch = [
        ("aisc_h1", aisc_h1_spec, verify_aisc_h1_interaction),
        ("aisc_b1", aisc_b1_spec, verify_aisc_app8_b1_cm_dam),
        ("steam_desup", steam_desup_spec, verify_steam_desuperheater_balance),
        ("steam_flash", steam_flash_spec, verify_steam_flash_throttle),
        ("cegis_mono", cegis_mono_spec, verify_cegis_monotonic_regression),
        ("cegis_score", cegis_score_spec, verify_cegis_repair_score_selection),
    ]
    for name, sp, fn in dispatch:
        if sp is not None:
            r = fn(sp)
            checks[name] = r
            if not r["passed"]:
                blocking_errors.append({"code": r["code"], "detail": r["detail"]})

    return {"passed": len(blocking_errors) == 0, "blocking_errors": blocking_errors, "checks": checks}


def build_w97_aisch1_steam_cegis_hint(findings: Any) -> str:
    text = str(findings)
    hints: List[str] = []
    if "WAVE97_AISC_H1_INTERACTION_FAIL" in text:
        hints.append(
            "AISC 360-22 §H1.1: use Eq.(H1-1a) when P_r/P_c>=0.2 and Eq.(H1-1b) P_r/(2P_c)+(M_rx/M_cx+M_ry/M_cy)<=1.0 when P_r/P_c<0.2."
        )
    if "WAVE97_AISC_APP8_B1_CM_DAM_FAIL" in text:
        hints.append(
            "AISC App.8 B_1: M1/M2 is NEGATIVE for single curvature (POSITIVE for double), apply 0.8*tau_b DAM stiffness reduction in P_e1, alpha=1.0 LRFD / 1.6 ASD, and floor B_1>=1.0."
        )
    if "WAVE97_STEAM_DESUPERHEATER_BALANCE_FAIL" in text:
        hints.append(
            "Desuperheater balance: m_w = m_s*(h_in - h_out)/(h_out - h_w) (never divide by h_in - h_w or drop h_fg), and maintain T_out - T_sat >= 3-5C."
        )
    if "WAVE97_STEAM_FLASH_THROTTLE_FAIL" in text:
        hints.append(
            "Flash steam & PRV: x_flash = (h_f1 - h_f2)/h_fg2 using downstream h_fg2; isenthalpic throttling cools steam (T2 < T1 at constant h)."
        )
    if "WAVE97_CEGIS" in text:
        hints.append(
            "CEGIS (arXiv:2606.11521v1): monotonically accumulate C_{t+1}=C_t U c_t, gate against all prior counterexamples, and pick argmax RepairScore=0.5*Compiles+0.5*(1-|e|/|C|)."
        )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# Self-Test Suite (6/6 Clean PASS + 6/6 Sabotage CAUGHT)
# ---------------------------------------------------------------------------
def run_wave97_selftest() -> Dict[str, Any]:
    # --- 1. AISC 360-22 §H1.1 (P_r/P_c = 0.15 -> H1-1b IR=0.6598 vs H1-1a 0.6698) ---
    c1 = verify_aisc_h1_interaction({
        "P_r": 142.5, "P_c": 950.0, "M_rx": 220.0, "M_cx": 589.0, "M_ry": 60.0, "M_cy": 284.0,
        "claimed_equation": "H1-1b", "claimed_IR": 0.6598, "claimed_pass": True,
    })
    assert c1["passed"], f"Clean 1 failed: {c1}"
    s1 = verify_aisc_h1_interaction({
        "P_r": 142.5, "P_c": 950.0, "M_rx": 220.0, "M_cx": 589.0, "M_ry": 60.0, "M_cy": 284.0,
        "claimed_equation": "H1-1a", "claimed_IR": 0.6698,
    })
    assert not s1["passed"] and s1["code"] == "WAVE97_AISC_H1_INTERACTION_FAIL"

    # --- 2. AISC 360-22 App.8 B_1 (W14x90, L=24ft=288in, M1/M2=-1.0, P_u=450 -> B1=1.1950) ---
    b1_base = {
        "P_r": 450.0, "E": 29000.0, "I": 999.0, "L_c1": 288.0, "F_y": 50.0, "A_g": 26.5,
        "M1_over_M2": -1.0, "design_method": "LRFD", "use_direct_analysis": True,
    }
    c2 = verify_aisc_app8_b1_cm_dam({**b1_base, "claimed_B1": 1.1950, "claimed_C_m": 1.0, "claimed_P_e1": 2757.83})
    assert c2["passed"], f"Clean 2 failed: {c2}"
    s2 = verify_aisc_app8_b1_cm_dam({**b1_base, "claimed_B1": 1.1501})  # omitted 0.8 DAM reduction
    assert not s2["passed"] and s2["code"] == "WAVE97_AISC_APP8_B1_CM_DAM_FAIL"

    # --- 3. Spray Desuperheater (10 bar(a) 300C->200C, 80C spray, m_s=10000 -> m_w=894.11 kg/h) ---
    c3 = verify_steam_desuperheater_balance({
        "m_s": 10000.0, "h_in": 3052.0, "h_out": 2829.0, "h_w": 334.9,
        "T_out_C": 200.0, "T_sat_C": 179.88, "claimed_m_w": 894.11, "claimed_m_out": 10894.11,
    })
    assert c3["passed"], f"Clean 3 failed: {c3}"
    s3 = verify_steam_desuperheater_balance({
        "m_s": 10000.0, "h_in": 3052.0, "h_out": 2829.0, "h_w": 334.9,
        "claimed_m_w": 820.73,  # divided by h_in - h_w (-8.21%)
    })
    assert not s3["passed"] and s3["code"] == "WAVE97_STEAM_DESUPERHEATER_BALANCE_FAIL"

    # --- 4. Flash Steam (10 bar(a) -> 1.013 bar(a) -> x_flash=0.152227) & PRV ---
    c4 = verify_steam_flash_throttle({
        "h_f1": 762.6, "h_f2": 419.1, "h_fg1": 2014.5, "h_fg2": 2256.5,
        "claimed_x_flash": 0.1522, "P1_bar": 40.0, "P2_bar": 10.0, "T1_C": 400.0, "T2_C": 380.0,
    })
    assert c4["passed"], f"Clean 4 failed: {c4}"
    s4 = verify_steam_flash_throttle({
        "h_f1": 762.6, "h_f2": 419.1, "h_fg1": 2014.5, "h_fg2": 2256.5,
        "claimed_x_flash": 0.1705,  # divided by upstream h_fg1 (+12.01%)
    })
    assert not s4["passed"] and s4["code"] == "WAVE97_STEAM_FLASH_THROTTLE_FAIL"

    # --- 5. CEGIS Monotonic Witness Accumulation ---
    c5 = verify_cegis_monotonic_regression({
        "prev_counterexamples": ["ce1", "ce2"], "new_counterexamples": ["ce3"],
        "claimed_next_counterexamples": ["ce1", "ce2", "ce3"],
        "candidate_failed_set": [], "claimed_regression_free": True,
    })
    assert c5["passed"], f"Clean 5 failed: {c5}"
    s5 = verify_cegis_monotonic_regression({
        "prev_counterexamples": ["ce1", "ce2"], "new_counterexamples": ["ce3"],
        "claimed_next_counterexamples": ["ce3"],  # dropped ce1, ce2!
        "candidate_failed_set": ["ce1"], "claimed_regression_free": True,
    })
    assert not s5["passed"] and s5["code"] == "WAVE97_CEGIS_MONOTONIC_REGRESSION_FAIL"

    # --- 6. CEGIS Exact RepairScore Argmax Selection ---
    cands = [
        {"id": "r1", "compiles": False, "failed_count": 0},  # 0.5
        {"id": "r2", "compiles": True, "failed_count": 4},   # 0.5 + 0.5*(6/10) = 0.80
        {"id": "r3", "compiles": True, "failed_count": 1},   # 0.5 + 0.5*(9/10) = 0.95
    ]
    c6 = verify_cegis_repair_score_selection({
        "total_counterexamples": 10, "candidates": cands,
        "claimed_best_id": "r3", "claimed_best_score": 0.95,
    })
    assert c6["passed"], f"Clean 6 failed: {c6}"
    s6 = verify_cegis_repair_score_selection({
        "total_counterexamples": 10, "candidates": cands,
        "claimed_best_id": "r2", "claimed_best_score": 0.80,
    })
    assert not s6["passed"] and s6["code"] == "WAVE97_CEGIS_REPAIR_SCORE_SELECTION_FAIL"

    return {
        "passed": True,
        "wave": 97,
        "version": "v10.84",
        "guards_verified": 6,
        "clean_passed": 6,
        "sabotage_caught": 6,
        "aisc_b1": round(c2["computed"]["B_1"], 4),
        "steam_mw_kgh": round(c3["computed"]["m_w"], 2),
        "steam_x_flash": round(c4["computed"]["x_flash"], 4),
    }


if __name__ == "__main__":
    print(run_wave97_selftest())
