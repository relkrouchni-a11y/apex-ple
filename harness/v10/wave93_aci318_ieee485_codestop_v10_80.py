"""APEX-HERMES v10.80 (Wave 93):
1. ACI 318-19 §25.4 & §25.5 Straight Tension Development Length l_d (Eq. 25.4.2.4a: sqrt(f'_c)<=100 psi,
   (c_b+K_tr)/d_b<=2.5 cap, psi_t*psi_e<=1.7 cap, Grade 80/100 psi_g=1.15/1.30), Class B Lap Splice
   (1.3*l_d, no §25.5.1.4 excess-steel reduction), and Standard Hook l_dh (Eq. 25.4.3.1a: d_b^1.5, /55, psi_r, psi_o, psi_c).
2. IEEE Std 485-2020 Stationary Lead-Acid Battery Sizing: Multi-Period Duty-Cycle Controlling Section S*
   (superposition with negative steps & remaining-section duration t_{p,S}, random load addition),
   Table 1 Electrolyte Temperature Factor K_T (>=1.00), Design Margin M_d, and Mandatory 1.25 Aging Factor.
3. CoDE-Stop (arXiv:2604.04930v2) Confidence Dynamics Early Stopping & Repair-Loop Degeneration Breaker
   (ramping r_k, trend-aware instability v_i = 1[2*c_i - c_{i-1} < 0.55], unnormalized log decay w_i, D_k >= tau,
   with Deterministic Physics Gate Veto).

Zero external dependencies (pure Python stdlib). Deterministic, audit-grade physics guards.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1-2. ACI 318-19 §25.4 & §25.5 Development Length, Class B Splice & Hook
# ---------------------------------------------------------------------------

def aci318_19_psi_g(fy_psi: float) -> float:
    """ACI 318-19 Table 25.4.2.5 reinforcement grade factor psi_g."""
    if fy_psi <= 60000.0 + 1e-6:
        return 1.00
    if fy_psi <= 80000.0 + 1e-6:
        return 1.15
    return 1.30


def aci318_19_straight_ld_in(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Compute exact ACI 318-19 Eq. (25.4.2.4a) straight tension development length l_d (in.)."""
    fy = float(spec["fy_psi"])
    fc = float(spec["fc_psi"])
    db = float(spec["db_in"])
    lam = float(spec.get("lambda_c", 1.0))
    cb = float(spec["cb_in"])
    ktr = float(spec.get("K_tr_in", 0.0))

    psi_t = 1.3 if bool(spec.get("is_top_bar", False)) else float(spec.get("psi_t", 1.0))
    if "psi_e" in spec:
        psi_e = float(spec["psi_e"])
    elif bool(spec.get("is_epoxy", False)):
        small_cov_or_sp = bool(spec.get("small_cover_or_spacing", True))
        psi_e = 1.5 if small_cov_or_sp else 1.2
    else:
        psi_e = 1.0

    psi_s = float(spec.get("psi_s", 0.8 if db <= 0.75 + 1e-6 else 1.0))
    psi_g = aci318_19_psi_g(fy)

    sqrt_fc = min(math.sqrt(fc), 100.0)
    psi_te_raw = psi_t * psi_e
    psi_te = min(psi_te_raw, 1.7)
    conf_raw = (cb + ktr) / max(db, 1e-9)
    conf_capped = min(conf_raw, 2.5)

    ld_raw = (3.0 / 40.0) * (fy / (lam * sqrt_fc)) * (psi_te * psi_s * psi_g / conf_capped) * db
    ld_in = max(ld_raw, 12.0)

    return {
        "sqrt_fc_psi": sqrt_fc,
        "psi_t": psi_t,
        "psi_e": psi_e,
        "psi_te_capped": psi_te,
        "psi_s": psi_s,
        "psi_g": psi_g,
        "confinement_raw": conf_raw,
        "confinement_capped": conf_capped,
        "ld_in": ld_in,
    }


def check_aci318_ld_confinement_psig(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 1: ACI 318-19 Eq. (25.4.2.4a) l_d with 2.5 confinement cap, 1.7 psi_t*psi_e cap, & psi_g."""
    errors: List[Dict[str, Any]] = []
    rel_tol = float(spec.get("rel_tol", 0.02))
    res = aci318_19_straight_ld_in(spec)

    if spec.get("claimed_psi_g") is not None:
        c_pg = float(spec["claimed_psi_g"])
        if abs(c_pg - res["psi_g"]) > 0.01:
            errors.append({
                "code": "WAVE93_ACI318_LD_CONFINEMENT_PSIG_FAIL",
                "detail": (
                    f"ACI 318-19 Table 25.4.2.5 psi_g mismatch for f_y={float(spec['fy_psi']):.0f} psi: "
                    f"claimed={c_pg:.2f} vs exact={res['psi_g']:.2f} (Gr60=1.0, Gr80=1.15, Gr100=1.30)."
                ),
            })

    if spec.get("claimed_ld_in") is not None:
        c_ld = float(spec["claimed_ld_in"])
        if abs(c_ld - res["ld_in"]) / max(res["ld_in"], 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE93_ACI318_LD_CONFINEMENT_PSIG_FAIL",
                "detail": (
                    f"ACI 318-19 §25.4.2.4 straight l_d mismatch: claimed={c_ld:.2f} in vs exact={res['ld_in']:.2f} in "
                    f"(rel_err={100.0*(c_ld-res['ld_in'])/res['ld_in']:+.2f}%, conf_cap={res['confinement_capped']:.2f} "
                    f"from raw {res['confinement_raw']:.2f}, psi_t*psi_e={res['psi_te_capped']:.2f}, psi_g={res['psi_g']:.2f})."
                ),
            })

    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": res}


def check_aci318_classb_splice_hook(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 2: ACI 318-19 §25.5.2.1 Class B lap splice (1.3*l_d, no excess-As reduction) & §25.4.3.1 hook l_dh (d_b^1.5)."""
    errors: List[Dict[str, Any]] = []
    rel_tol = float(spec.get("rel_tol", 0.02))
    metrics: Dict[str, Any] = {}

    if "ld_in" in spec or ("fy_psi" in spec and "cb_in" in spec):
        ld_in = float(spec["ld_in"]) if "ld_in" in spec else aci318_19_straight_ld_in(spec)["ld_in"]
        pct_spliced = float(spec.get("pct_spliced", 100.0))
        as_prov_over_req = float(spec.get("as_prov_over_req", 1.0))
        is_class_b = (pct_spliced > 50.0) or (as_prov_over_req < 2.0)
        mult = 1.3 if is_class_b else 1.0
        lst_in = max(mult * ld_in, 12.0)
        metrics["is_class_b"] = is_class_b
        metrics["lst_in"] = lst_in

        if bool(spec.get("applied_excess_steel_reduction_to_splice", False)):
            errors.append({
                "code": "WAVE93_ACI318_CLASSB_SPLICE_HOOK_FAIL",
                "detail": "ACI 318-19 §25.5.1.4 prohibits applying the A_s,req/A_s,prov excess-steel reduction to tension lap splices.",
            })

        if spec.get("claimed_lst_in") is not None:
            c_lst = float(spec["claimed_lst_in"])
            if abs(c_lst - lst_in) / max(lst_in, 1e-9) > rel_tol:
                errors.append({
                    "code": "WAVE93_ACI318_CLASSB_SPLICE_HOOK_FAIL",
                    "detail": (
                        f"ACI 318-19 §25.5.2.1 lap splice mismatch ({'Class B 1.3x' if is_class_b else 'Class A 1.0x'}): "
                        f"claimed={c_lst:.2f} in vs exact={lst_in:.2f} in "
                        f"(rel_err={100.0*(c_lst-lst_in)/lst_in:+.2f}%)."
                    ),
                })

    if spec.get("check_hook", False):
        fy = float(spec["fy_psi"])
        fc = float(spec["fc_psi"])
        db = float(spec["db_in"])
        lam = float(spec.get("lambda_c", 1.0))
        psi_e = float(spec.get("hook_psi_e", 1.2 if bool(spec.get("is_epoxy", False)) else 1.0))
        psi_r = float(spec.get("hook_psi_r", 1.0 if bool(spec.get("hook_confined", False)) else 1.6))
        psi_o = float(spec.get("hook_psi_o", 1.0 if bool(spec.get("hook_in_core", False)) else 1.25))
        psi_c = min(1.0, fc / 15000.0 + 0.6)
        sqrt_fc = min(math.sqrt(fc), 100.0)
        ldh_raw = (fy * psi_e * psi_r * psi_o * psi_c / (55.0 * lam * sqrt_fc)) * (db ** 1.5)
        ldh_in = max(ldh_raw, 8.0 * db, 6.0)
        metrics["ldh_in"] = ldh_in
        if spec.get("claimed_ldh_in") is not None:
            c_ldh = float(spec["claimed_ldh_in"])
            if abs(c_ldh - ldh_in) / max(ldh_in, 1e-9) > rel_tol:
                errors.append({
                    "code": "WAVE93_ACI318_CLASSB_SPLICE_HOOK_FAIL",
                    "detail": (
                        f"ACI 318-19 Eq. (25.4.3.1a) hook l_dh mismatch: claimed={c_ldh:.2f} in vs exact={ldh_in:.2f} in "
                        f"(uses d_b^1.5, /55, psi_r={psi_r}, psi_o={psi_o}, psi_c={psi_c:.4f})."
                    ),
                })

    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": metrics}


# ---------------------------------------------------------------------------
# 3-4. IEEE Std 485-2020 Stationary Lead-Acid Battery Sizing
# ---------------------------------------------------------------------------

def ieee485_kt_from_curve(duration_min: float, c_nom_ah: float, curve_min_to_amp: Sequence[Tuple[float, float]]) -> float:
    """Linearly interpolate discharge current I(t) from (min, A) curve and return K_t = C_nom / I(t) [Ah/A]."""
    pts = sorted((float(t), float(a)) for t, a in curve_min_to_amp)
    t_eff = max(float(duration_min), 1.0)  # IEEE 485 conservative 1-minute minimum segment convention
    if t_eff <= pts[0][0]:
        i_t = pts[0][1]
    elif t_eff >= pts[-1][0]:
        i_t = pts[-1][1]
    else:
        i_t = pts[-1][1]
        for (t0, a0), (t1, a1) in zip(pts, pts[1:]):
            if t0 <= t_eff <= t1:
                frac = (t_eff - t0) / max(t1 - t0, 1e-12)
                i_t = a0 + frac * (a1 - a0)
                break
    return c_nom_ah / max(i_t, 1e-12)


def ieee485_duty_cycle_exact(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Compute exact IEEE 485-2020 multi-period controlling section F_max, F_rand, and C_corr."""
    periods: Sequence[Dict[str, Any]] = spec["periods"]  # [{"A": float, "min": float}, ...]
    c_nom_ah = float(spec["c_nom_ah"])
    curve = spec["curve_min_to_amp"]

    n = len(periods)
    amps = [0.0] + [float(p["A"]) for p in periods]
    durs = [0.0] + [max(float(p["min"]), 1.0) for p in periods]

    section_vals: List[float] = []
    for S in range(1, n + 1):
        f_s = 0.0
        for p in range(1, S + 1):
            t_p_S = sum(durs[p:S + 1])
            kt = ieee485_kt_from_curve(t_p_S, c_nom_ah, curve)
            f_s += (amps[p] - amps[p - 1]) * kt
        section_vals.append(f_s)

    f_max = max(section_vals)
    ctrl_section = section_vals.index(f_max) + 1

    f_rand = 0.0
    if spec.get("random_load_A") is not None and spec.get("random_load_min") is not None:
        kt_r = ieee485_kt_from_curve(float(spec["random_load_min"]), c_nom_ah, curve)
        f_rand = float(spec["random_load_A"]) * kt_r

    K_T = max(1.0, float(spec.get("K_T", 1.0)))  # IEEE 485: no credit below 1.00 above 25 C
    M_d = float(spec.get("design_margin", 1.10))
    F_a = float(spec.get("aging_factor", 1.25))
    c_corr = (f_max + f_rand) * K_T * M_d * F_a

    naive_ah = sum(float(p["A"]) * (float(p["min"]) / 60.0) for p in periods)
    return {
        "section_F_Ah": section_vals,
        "controlling_section": ctrl_section,
        "F_max_Ah": f_max,
        "F_rand_Ah": f_rand,
        "K_T": K_T,
        "M_d": M_d,
        "F_a": F_a,
        "C_corr_Ah": c_corr,
        "naive_total_Ah": naive_ah,
    }


def check_ieee485_duty_section(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 3: IEEE 485-2020 multi-period controlling section S* superposition (catches naive Ah sum)."""
    errors: List[Dict[str, Any]] = []
    rel_tol = float(spec.get("rel_tol", 0.02))
    res = ieee485_duty_cycle_exact(spec)

    if spec.get("claimed_F_max_Ah") is not None:
        c_f = float(spec["claimed_F_max_Ah"])
        if abs(c_f - res["F_max_Ah"]) / max(res["F_max_Ah"], 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE93_IEEE485_DUTY_SECTION_FAIL",
                "detail": (
                    f"IEEE 485-2020 uncorrected controlling-section F_max mismatch: claimed={c_f:.2f} Ah vs "
                    f"exact={res['F_max_Ah']:.2f} Ah (S*={res['controlling_section']}, naive Ah sum={res['naive_total_Ah']:.2f} Ah)."
                ),
            })

    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": res}


def check_ieee485_kt_aging_margin(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 4: IEEE 485-2020 K_T (>=1.00), design margin M_d, and mandatory 1.25 aging factor."""
    errors: List[Dict[str, Any]] = []
    rel_tol = float(spec.get("rel_tol", 0.02))
    res = ieee485_duty_cycle_exact(spec)

    if spec.get("claimed_K_T") is not None and float(spec["claimed_K_T"]) < 1.0 - 1e-6:
        errors.append({
            "code": "WAVE93_IEEE485_KT_AGING_MARGIN_FAIL",
            "detail": f"IEEE 485 forbids warm-temperature credit K_T < 1.00 (claimed K_T={float(spec['claimed_K_T']):.3f}).",
        })

    if spec.get("claimed_aging_factor") is not None:
        c_fa = float(spec["claimed_aging_factor"])
        if not bool(spec.get("is_plante_100pct_eol", False)) and abs(c_fa - 1.25) > 0.01:
            errors.append({
                "code": "WAVE93_IEEE485_KT_AGING_MARGIN_FAIL",
                "detail": f"IEEE 485 requires aging factor F_a=1.25 (1/0.80 EoL) for standard lead-acid cells (claimed={c_fa:.2f}).",
            })

    if spec.get("claimed_C_corr_Ah") is not None:
        c_corr = float(spec["claimed_C_corr_Ah"])
        if abs(c_corr - res["C_corr_Ah"]) / max(res["C_corr_Ah"], 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE93_IEEE485_KT_AGING_MARGIN_FAIL",
                "detail": (
                    f"IEEE 485 corrected battery size C_corr mismatch: claimed={c_corr:.2f} Ah vs exact={res['C_corr_Ah']:.2f} Ah "
                    f"(rel_err={100.0*(c_corr-res['C_corr_Ah'])/res['C_corr_Ah']:+.2f}%, K_T={res['K_T']}, M_d={res['M_d']}, F_a={res['F_a']})."
                ),
            })

    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": res}


# ---------------------------------------------------------------------------
# 5-6. CoDE-Stop (arXiv:2604.04930v2) Confidence Dynamics Stopping & Loop Guard
# ---------------------------------------------------------------------------

def evaluate_codestop(
    confidences: Sequence[float],
    token_positions: Sequence[int],
    r_min: float = 0.90,
    r_max: float = 0.95,
    steps: int = 2,
    delta: float = 0.55,
    tau: float = 3.5,
    deterministic_gates_passed: bool = True,
) -> Dict[str, Any]:
    """Evaluate exact CoDE-Stop (arXiv:2604.04930v2) Eq. (1)-(4) with physics-gate veto."""
    if len(confidences) != len(token_positions) or len(confidences) == 0:
        raise ValueError("confidences and token_positions must have the same non-empty length")

    k = len(confidences)
    T_k = max(int(token_positions[-1]), 1)
    r_k = min(r_max, r_min + ((r_max - r_min) / max(steps, 1)) * k)

    v_flags: List[int] = []
    D_k = 0.0
    for idx in range(k):
        c_i = float(confidences[idx])
        c_prev = float(confidences[idx - 1]) if idx > 0 else c_i
        v_i = 1 if (2.0 * c_i - c_prev) < delta else 0
        v_flags.append(v_i)
        T_i = max(int(token_positions[idx]), 1)
        w_i = math.log(T_k / T_i) + 1.0
        D_k += w_i * v_i

    c_k = float(confidences[-1])
    degenerated = D_k >= tau
    high_conf = c_k >= r_k

    if degenerated:
        action = "abort_or_reroute_loop"
    elif high_conf and deterministic_gates_passed:
        action = "commit"
    elif high_conf and not deterministic_gates_passed:
        action = "repair_blocked_by_physics"
    else:
        action = "continue"

    return {
        "k": k,
        "c_k": c_k,
        "r_k": r_k,
        "D_k": D_k,
        "tau": tau,
        "v_flags": v_flags,
        "degenerated": degenerated,
        "high_conf": high_conf,
        "recommended_action": action,
    }


def check_codestop_degeneration_loop(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 5: CoDE-Stop D_k >= tau unproductive repair-loop breaker."""
    errors: List[Dict[str, Any]] = []
    res = evaluate_codestop(
        confidences=spec["confidences"],
        token_positions=spec["token_positions"],
        r_min=float(spec.get("r_min", 0.90)),
        r_max=float(spec.get("r_max", 0.95)),
        steps=int(spec.get("steps", 2)),
        delta=float(spec.get("delta", 0.55)),
        tau=float(spec.get("tau", 3.5)),
        deterministic_gates_passed=bool(spec.get("deterministic_gates_passed", True)),
    )
    claimed = str(spec.get("claimed_action", "")).lower().strip()
    if claimed == "continue" and res["degenerated"]:
        errors.append({
            "code": "WAVE93_CODESTOP_DEGENERATION_LOOP_FAIL",
            "detail": (
                f"CoDE-Stop degeneration loop ignored: D_k={res['D_k']:.3f} >= tau={res['tau']:.2f} "
                f"(v_flags={res['v_flags']}); must abort/reroute instead of burning Gemini 4 Neon tokens."
            ),
        })
    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": res}


def check_codestop_premature_commit(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 6: CoDE-Stop premature commit / failed-physics veto."""
    errors: List[Dict[str, Any]] = []
    det_ok = bool(spec.get("deterministic_gates_passed", True))
    res = evaluate_codestop(
        confidences=spec["confidences"],
        token_positions=spec["token_positions"],
        r_min=float(spec.get("r_min", 0.90)),
        r_max=float(spec.get("r_max", 0.95)),
        steps=int(spec.get("steps", 2)),
        delta=float(spec.get("delta", 0.55)),
        tau=float(spec.get("tau", 3.5)),
        deterministic_gates_passed=det_ok,
    )
    claimed = str(spec.get("claimed_action", "")).lower().strip()
    if claimed == "commit":
        if not det_ok:
            errors.append({
                "code": "WAVE93_CODESTOP_PREMATURE_COMMIT_FAIL",
                "detail": "CoDE-Stop commit vetoed: deterministic physics gates failed (cannot stop early on broken physics).",
            })
        elif not res["high_conf"] or res["degenerated"]:
            errors.append({
                "code": "WAVE93_CODESTOP_PREMATURE_COMMIT_FAIL",
                "detail": (
                    f"CoDE-Stop premature commit: c_k={res['c_k']:.3f} < r_k={res['r_k']:.3f} "
                    f"or degenerated={res['degenerated']} (D_k={res['D_k']:.3f})."
                ),
            })
    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": res}


# ---------------------------------------------------------------------------
# Unified Wave 93 Orchestrator & Repair Hint Builder
# ---------------------------------------------------------------------------

def run_wave93_aci318_ieee485_codestop_guard(
    aci_ld_spec: Optional[Dict[str, Any]] = None,
    aci_splice_hook_spec: Optional[Dict[str, Any]] = None,
    ieee485_duty_spec: Optional[Dict[str, Any]] = None,
    ieee485_factors_spec: Optional[Dict[str, Any]] = None,
    codestop_loop_spec: Optional[Dict[str, Any]] = None,
    codestop_commit_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking: List[Dict[str, Any]] = []
    metrics: Dict[str, Any] = {}

    for key, fn, spec in [
        ("aci_ld", check_aci318_ld_confinement_psig, aci_ld_spec),
        ("aci_splice_hook", check_aci318_classb_splice_hook, aci_splice_hook_spec),
        ("ieee485_duty", check_ieee485_duty_section, ieee485_duty_spec),
        ("ieee485_factors", check_ieee485_kt_aging_margin, ieee485_factors_spec),
        ("codestop_loop", check_codestop_degeneration_loop, codestop_loop_spec),
        ("codestop_commit", check_codestop_premature_commit, codestop_commit_spec),
    ]:
        if spec is not None:
            out = fn(spec)
            metrics[key] = out["metrics"]
            blocking.extend(out["blocking_errors"])

    return {"passed": len(blocking) == 0, "blocking_errors": blocking, "metrics": metrics}


def build_w93_aci318_ieee485_codestop_hint(findings: Sequence[Any]) -> str:
    txt = " ".join(str(f) for f in findings)
    hints: List[str] = []
    if any(k in txt for k in ("ACI318_LD", "CLASSB_SPLICE", "HOOK")):
        hints.append(
            "ACI 318-19 §25.4/§25.5: cap (c_b+K_tr)/d_b <= 2.5 and psi_t*psi_e <= 1.7, apply Grade 80/100 psi_g=1.15/1.30, "
            "use 1.3*l_d for Class B splices (no §25.5.1.4 excess-As reduction), and d_b^1.5 / 55 for standard hooks."
        )
    if "IEEE485" in txt:
        hints.append(
            "IEEE 485-2020: evaluate every duty-cycle section S with negative steps and remaining duration t_{p,S} "
            "(never naive Ah sum), keep K_T >= 1.00, and apply mandatory 1.25 aging factor (1/0.80 EoL) * M_d."
        )
    if "CODESTOP" in txt:
        hints.append(
            "CoDE-Stop (arXiv:2604.04930v2): abort/reroute when D_k >= tau (instability v_i=1[2c_i-c_{i-1}<0.55]); "
            "commit only when c_k >= r_k AND all deterministic physics gates pass."
        )
    return " | ".join(hints)


def run_wave93_selftest() -> Dict[str, Any]:
    ref_curve = [(1, 189), (15, 133), (30, 94), (60, 58), (120, 37)]
    ref_periods = [{"A": 150.0, "min": 1.0}, {"A": 60.0, "min": 59.0}, {"A": 100.0, "min": 60.0}]

    clean = run_wave93_aci318_ieee485_codestop_guard(
        aci_ld_spec={
            "fy_psi": 80000.0, "fc_psi": 4000.0, "db_in": 1.0, "cb_in": 2.0, "K_tr_in": 1.5,
            "is_top_bar": True, "is_epoxy": True, "small_cover_or_spacing": True,
            "claimed_psi_g": 1.15, "claimed_ld_in": 74.1870,
        },
        aci_splice_hook_spec={
            "fy_psi": 80000.0, "fc_psi": 4000.0, "db_in": 1.0, "ld_in": 74.1870,
            "pct_spliced": 100.0, "as_prov_over_req": 1.0, "claimed_lst_in": 96.4431,
            "check_hook": True, "is_epoxy": True, "hook_psi_e": 1.5, "hook_confined": False,
            "hook_in_core": False, "claimed_ldh_in": 59.7958,
        },
        ieee485_duty_spec={
            "c_nom_ah": 104.0, "curve_min_to_amp": ref_curve, "periods": ref_periods,
            "K_T": 1.19, "design_margin": 1.10, "aging_factor": 1.25, "claimed_F_max_Ah": 242.743,
        },
        ieee485_factors_spec={
            "c_nom_ah": 104.0, "curve_min_to_amp": ref_curve, "periods": ref_periods,
            "K_T": 1.19, "design_margin": 1.10, "aging_factor": 1.25,
            "claimed_K_T": 1.19, "claimed_aging_factor": 1.25, "claimed_C_corr_Ah": 397.189,
        },
        codestop_loop_spec={
            "confidences": [0.40, 0.35, 0.30, 0.25], "token_positions": [500, 1500, 3000, 6000],
            "tau": 3.5, "claimed_action": "abort_or_reroute_loop",
        },
        codestop_commit_spec={
            "confidences": [0.92, 0.96], "token_positions": [1000, 2200],
            "deterministic_gates_passed": True, "claimed_action": "commit",
        },
    )
    assert clean["passed"], f"Clean Wave 93 failed: {clean['blocking_errors']}"

    sabotaged = run_wave93_aci318_ieee485_codestop_guard(
        aci_ld_spec={
            "fy_psi": 80000.0, "fc_psi": 4000.0, "db_in": 1.0, "cb_in": 2.0, "K_tr_in": 1.5,
            "is_top_bar": True, "is_epoxy": True, "small_cover_or_spacing": True,
            "claimed_psi_g": 1.00, "claimed_ld_in": 52.9907,  # omitted 2.5 cap & psi_g
        },
        aci_splice_hook_spec={
            "fy_psi": 80000.0, "fc_psi": 4000.0, "db_in": 1.0, "ld_in": 74.1870,
            "pct_spliced": 100.0, "as_prov_over_req": 1.0, "claimed_lst_in": 74.1870,
            "applied_excess_steel_reduction_to_splice": True,
            "check_hook": True, "is_epoxy": True, "hook_psi_e": 1.5, "hook_confined": False,
            "hook_in_core": False, "claimed_ldh_in": 41.0,
        },
        ieee485_duty_spec={
            "c_nom_ah": 104.0, "curve_min_to_amp": ref_curve, "periods": ref_periods,
            "K_T": 1.19, "design_margin": 1.10, "aging_factor": 1.25, "claimed_F_max_Ah": 161.50,
        },
        ieee485_factors_spec={
            "c_nom_ah": 104.0, "curve_min_to_amp": ref_curve, "periods": ref_periods,
            "K_T": 1.19, "design_margin": 1.10, "aging_factor": 1.25,
            "claimed_K_T": 0.95, "claimed_aging_factor": 1.00, "claimed_C_corr_Ah": 317.751,
        },
        codestop_loop_spec={
            "confidences": [0.40, 0.35, 0.30, 0.25], "token_positions": [500, 1500, 3000, 6000],
            "tau": 3.5, "claimed_action": "continue",
        },
        codestop_commit_spec={
            "confidences": [0.92, 0.96], "token_positions": [1000, 2200],
            "deterministic_gates_passed": False, "claimed_action": "commit",
        },
    )
    codes = {e["code"] for e in sabotaged["blocking_errors"]}
    expected = {
        "WAVE93_ACI318_LD_CONFINEMENT_PSIG_FAIL",
        "WAVE93_ACI318_CLASSB_SPLICE_HOOK_FAIL",
        "WAVE93_IEEE485_DUTY_SECTION_FAIL",
        "WAVE93_IEEE485_KT_AGING_MARGIN_FAIL",
        "WAVE93_CODESTOP_DEGENERATION_LOOP_FAIL",
        "WAVE93_CODESTOP_PREMATURE_COMMIT_FAIL",
    }
    assert expected <= codes, f"Missing sabotaged Wave 93 codes: {expected - codes}"
    return {
        "ok": True,
        "clean_passed": clean["passed"],
        "sabotaged_caught": len(codes),
        "expected_codes": sorted(expected),
    }


if __name__ == "__main__":
    print(run_wave93_selftest())
