"""APEX-HERMES v10.85 — Wave 98 Deterministic Guards:
1. ACI 318-19 §22.5 / Table 22.5.5.1 One-Way Beam Shear & Size-Effect Factor lambda_s
2. ACI 318-19 §22.5.1.2 Hard V_s <= 8*sqrt(f'c)*b_w*d Cap & Table 9.7.6.2.2 Stirrup Spacing (d/2 vs d/4)
3. IEEE Std C57.91-2011 Clause 7 Power Transformer Top-Oil & Hot-Spot Temperature Rise (K^2, n, m, >140 C gassing)
4. IEEE Std C57.91-2011 Clause 7 Arrhenius Aging Acceleration Factor F_AA, F_EQA & % Loss of Life (Kelvin +273)
5. ToolTree (arXiv:2603.12740, ICLR 2026) Dual-Feedback Prior-Augmented UCT & Running-Mean Backpropagation
6. ToolTree (arXiv:2603.12740, ICLR 2026) Bidirectional Pre-Pruning (tau_pre=0.3, Top-K) & Post-Pruning (tau_post=0.4)

100% Python stdlib, zero external dependencies.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence


# ---------------------------------------------------------------------------
# 1 & 2. ACI 318-19 §22.5 One-Way Beam Shear, Size Effect & Stirrup Spacing
# ---------------------------------------------------------------------------
def compute_aci318_oneway_shear(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact ACI 318-19 Table 22.5.5.1 V_c, §9.6.3.4 A_v,min/s, and §22.5.5.1.3 lambda_s."""
    b_w = float(spec["b_w_in"])
    d = float(spec["d_in"])
    fc = float(spec["fc_psi"])
    f_yt = float(spec.get("f_yt_psi", 60000.0))
    lam = float(spec.get("lambda_concrete", 1.0))
    rho_w = float(spec["rho_w"])
    N_u_lb = float(spec.get("N_u_lb", 0.0))
    A_g_in2 = float(spec.get("A_g_in2", b_w * d * 1.15))

    # Minimum shear reinforcement §9.6.3.4
    sqrt_fc_raw = math.sqrt(fc)
    av_min_over_s = max(0.75 * sqrt_fc_raw * b_w / f_yt, 50.0 * b_w / f_yt)

    if "av_over_s_in2_per_in" in spec and spec["av_over_s_in2_per_in"] is not None:
        av_over_s = float(spec["av_over_s_in2_per_in"])
        has_min_web_steel = av_over_s >= av_min_over_s - 1e-12
    else:
        has_min_web_steel = bool(spec.get("has_min_web_steel", False))
        av_over_s = av_min_over_s if has_min_web_steel else 0.0

    # §22.5.3.2 cap on sqrt(f'c) <= 100 psi when A_v < A_v,min
    sqrt_fc = sqrt_fc_raw if has_min_web_steel else min(sqrt_fc_raw, 100.0)

    # §22.5.5.1.3 size effect factor lambda_s = sqrt(2 / (1 + d/10)) <= 1.0
    lambda_s = min(1.0, math.sqrt(2.0 / (1.0 + d / 10.0)))

    # Axial term N_u / (6 A_g) capped at 0.05 f'c
    axial_stress = min(N_u_lb / (6.0 * A_g_in2), 0.05 * fc) if A_g_in2 > 0.0 else 0.0

    # Table 22.5.5.1
    vc_max_lb = 5.0 * lam * sqrt_fc * b_w * d
    vc_a_lb = max(0.0, min((2.0 * lam * sqrt_fc + axial_stress) * b_w * d, vc_max_lb))
    vc_b_lb = max(0.0, min((8.0 * lam * (rho_w ** (1.0 / 3.0)) * sqrt_fc + axial_stress) * b_w * d, vc_max_lb))
    vc_c_lb = max(0.0, min((8.0 * lambda_s * lam * (rho_w ** (1.0 / 3.0)) * sqrt_fc + axial_stress) * b_w * d, vc_max_lb))

    if has_min_web_steel:
        eq_choice = str(spec.get("min_steel_eq", "a")).strip().lower()
        if eq_choice == "b":
            vc_lb = vc_b_lb
            eq_used = "Table_22.5.5.1(b)"
        elif eq_choice == "max":
            vc_lb = max(vc_a_lb, vc_b_lb)
            eq_used = "Table_22.5.5.1(a/b)"
        else:
            vc_lb = vc_a_lb
            eq_used = "Table_22.5.5.1(a)"
    else:
        vc_lb = vc_c_lb
        eq_used = "Table_22.5.5.1(c)"

    return {
        "has_min_web_steel": has_min_web_steel,
        "av_over_s": av_over_s,
        "av_min_over_s": av_min_over_s,
        "lambda_s": lambda_s,
        "eq_used": eq_used,
        "V_c_kips": vc_lb / 1000.0,
        "V_c_legacy_318_14_kips": vc_a_lb / 1000.0,
        "V_c_max_kips": vc_max_lb / 1000.0,
        "phi_V_c_kips": 0.75 * (vc_lb / 1000.0),
    }


def verify_aci318_shear_size_effect(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 1: WAVE98_ACI318_SHEAR_SIZE_EFFECT_FAIL."""
    res = compute_aci318_oneway_shear(spec)
    tol = float(spec.get("rel_tol", 0.015))
    issues: List[str] = []

    if "claimed_lambda_s" in spec:
        c_ls = float(spec["claimed_lambda_s"])
        if abs(c_ls - res["lambda_s"]) / max(res["lambda_s"], 1e-9) > tol:
            issues.append(f"claimed_lambda_s={c_ls:.6f} != exact={res['lambda_s']:.6f}")

    if "claimed_Vc_kips" in spec:
        c_vc = float(spec["claimed_Vc_kips"])
        if abs(c_vc - res["V_c_kips"]) / max(res["V_c_kips"], 1e-9) > tol:
            issues.append(
                f"claimed_Vc_kips={c_vc:.3f} != exact_318_19={res['V_c_kips']:.3f} "
                f"(eq={res['eq_used']}, lambda_s={res['lambda_s']:.6f}, legacy_2sqrt={res['V_c_legacy_318_14_kips']:.3f})"
            )

    if "claimed_phi_Vc_kips" in spec:
        c_pvc = float(spec["claimed_phi_Vc_kips"])
        if abs(c_pvc - res["phi_V_c_kips"]) / max(res["phi_V_c_kips"], 1e-9) > tol:
            issues.append(f"claimed_phi_Vc_kips={c_pvc:.3f} != exact={res['phi_V_c_kips']:.3f}")

    if "claimed_has_min_web_steel" in spec:
        if bool(spec["claimed_has_min_web_steel"]) != res["has_min_web_steel"]:
            issues.append(
                f"claimed_has_min_web_steel={spec['claimed_has_min_web_steel']} != exact={res['has_min_web_steel']} "
                f"(Av/s={res['av_over_s']:.6f} vs Av,min/s={res['av_min_over_s']:.6f})"
            )

    return {
        "passed": len(issues) == 0,
        "code": "WAVE98_ACI318_SHEAR_SIZE_EFFECT_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


def compute_aci318_vs_cap_and_spacing(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact ACI 318-19 §22.5.1.2 V_s <= 8*sqrt(f'c)*b_w*d & Table 9.7.6.2.2 spacing."""
    b_w = float(spec["b_w_in"])
    d = float(spec["d_in"])
    fc = float(spec["fc_psi"])
    phi = float(spec.get("phi", 0.75))
    sqrt_fc = math.sqrt(fc)

    vs_4_kips = 4.0 * sqrt_fc * b_w * d / 1000.0
    vs_8_cap_kips = 8.0 * sqrt_fc * b_w * d / 1000.0

    if "V_s_kips" in spec and spec["V_s_kips"] is not None:
        vs_req_kips = float(spec["V_s_kips"])
    else:
        vu_kips = float(spec["V_u_kips"])
        vc_kips = float(spec["V_c_kips"])
        vs_req_kips = max(0.0, vu_kips / phi - vc_kips)

    section_adequate = vs_req_kips <= vs_8_cap_kips + 1e-9
    high_shear_regime = vs_req_kips > vs_4_kips
    s_max_in = min(d / 4.0, 12.0) if high_shear_regime else min(d / 2.0, 24.0)

    return {
        "V_s_req_kips": vs_req_kips,
        "V_s_4_threshold_kips": vs_4_kips,
        "V_s_8_cap_kips": vs_8_cap_kips,
        "section_adequate": section_adequate,
        "high_shear_regime": high_shear_regime,
        "s_max_in": s_max_in,
    }


def verify_aci318_vs_cap_spacing(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 2: WAVE98_ACI318_VS_CAP_SPACING_FAIL."""
    res = compute_aci318_vs_cap_and_spacing(spec)
    tol = float(spec.get("rel_tol", 0.015))
    issues: List[str] = []

    if "claimed_section_adequate" in spec:
        if bool(spec["claimed_section_adequate"]) != res["section_adequate"]:
            issues.append(
                f"claimed_section_adequate={spec['claimed_section_adequate']} != exact={res['section_adequate']} "
                f"(V_s={res['V_s_req_kips']:.3f} vs 8*sqrt(f'c)b_wd={res['V_s_8_cap_kips']:.3f} kips)"
            )
    elif not res["section_adequate"]:
        issues.append(
            f"V_s_req={res['V_s_req_kips']:.3f} kips exceeds ACI 318-19 §22.5.1.2 hard cap "
            f"8*sqrt(f'c)b_wd={res['V_s_8_cap_kips']:.3f} kips (must enlarge cross-section)"
        )

    if "claimed_s_max_in" in spec:
        c_smax = float(spec["claimed_s_max_in"])
        if abs(c_smax - res["s_max_in"]) / max(res["s_max_in"], 1e-9) > tol:
            issues.append(
                f"claimed_s_max_in={c_smax:.3f} != exact={res['s_max_in']:.3f} "
                f"(high_shear={res['high_shear_regime']})"
            )

    if "provided_s_in" in spec:
        prov_s = float(spec["provided_s_in"])
        if prov_s > res["s_max_in"] + 1e-6:
            issues.append(
                f"provided_s_in={prov_s:.3f} > ACI Table 9.7.6.2.2 s_max={res['s_max_in']:.3f} in "
                f"(V_s={res['V_s_req_kips']:.3f} vs 4*sqrt(f'c)b_wd={res['V_s_4_threshold_kips']:.3f} kips)"
            )

    return {
        "passed": len(issues) == 0,
        "code": "WAVE98_ACI318_VS_CAP_SPACING_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


# ---------------------------------------------------------------------------
# 3 & 4. IEEE Std C57.91-2011 Clause 7 Power Transformer Thermal Loading
# ---------------------------------------------------------------------------
_C5791_COOLING_EXPONENTS: Dict[str, tuple[float, float]] = {
    "ONAN": (0.8, 0.8),
    "ONAF": (0.8, 0.9),
    "OFAF": (0.8, 0.9),
    "OFWF": (0.8, 0.9),
    "ODAF": (1.0, 1.0),
    "ODWF": (1.0, 1.0),
}


def compute_ieee_c5791_hotspot(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact IEEE Std C57.91-2011 Clause 7 steady-state top-oil & hot-spot temperature."""
    cooling = str(spec.get("cooling_mode", "ONAN")).strip().upper()
    m_def, n_def = _C5791_COOLING_EXPONENTS.get(cooling, (0.8, 0.8))
    m = float(spec.get("m", m_def))
    n = float(spec.get("n", n_def))

    K = float(spec["K_pu"])
    R = float(spec["R_loss_ratio"])
    dTheta_TO_R = float(spec["dTheta_TO_R_C"])
    dTheta_H_R = float(spec["dTheta_H_R_C"])
    Theta_A = float(spec["Theta_A_C"])

    dTheta_TO = dTheta_TO_R * (((K * K * R + 1.0) / (R + 1.0)) ** n)
    dTheta_H = dTheta_H_R * (K ** (2.0 * m))
    Theta_H = Theta_A + dTheta_TO + dTheta_H
    gassing_alert = Theta_H > 140.0

    return {
        "cooling_mode": cooling,
        "m": m,
        "n": n,
        "dTheta_TO_C": dTheta_TO,
        "dTheta_H_C": dTheta_H,
        "Theta_H_C": Theta_H,
        "gassing_alert": gassing_alert,
    }


def verify_ieee_c5791_hotspot_rise(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 3: WAVE98_IEEE_C5791_HOTSPOT_RISE_FAIL."""
    res = compute_ieee_c5791_hotspot(spec)
    tol = float(spec.get("rel_tol", 0.01))
    issues: List[str] = []

    for key, exact_key in (
        ("claimed_dTheta_TO_C", "dTheta_TO_C"),
        ("claimed_dTheta_H_C", "dTheta_H_C"),
        ("claimed_Theta_H_C", "Theta_H_C"),
    ):
        if key in spec:
            c_val = float(spec[key])
            e_val = float(res[exact_key])
            if abs(c_val - e_val) / max(abs(e_val), 1e-9) > tol:
                issues.append(f"{key}={c_val:.4f} != exact={e_val:.4f}")

    if "claimed_gassing_alert" in spec:
        if bool(spec["claimed_gassing_alert"]) != res["gassing_alert"]:
            issues.append(
                f"claimed_gassing_alert={spec['claimed_gassing_alert']} != exact={res['gassing_alert']} "
                f"(Theta_H={res['Theta_H_C']:.3f} C vs 140 C limit)"
            )

    return {
        "passed": len(issues) == 0,
        "code": "WAVE98_IEEE_C5791_HOTSPOT_RISE_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


def compute_ieee_c5791_aging(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact IEEE Std C57.91-2011 Clause 7 Arrhenius F_AA, F_EQA & % Loss of Life."""
    theta_ref_C = float(spec.get("Theta_H_ref_C", 110.0))
    kelvin_offset = float(spec.get("kelvin_offset", 273.0))
    normal_life_hr = float(spec.get("normal_life_hr", 180000.0))

    def _faa(theta_h_c: float) -> float:
        return math.exp(15000.0 / (theta_ref_C + kelvin_offset) - 15000.0 / (theta_h_c + kelvin_offset))

    if "intervals" in spec and spec["intervals"]:
        total_dt = 0.0
        weighted = 0.0
        faas: List[float] = []
        for item in spec["intervals"]:
            th = float(item["Theta_H_C"])
            dt = float(item["dt_hr"])
            f_i = _faa(th)
            faas.append(f_i)
            weighted += f_i * dt
            total_dt += dt
        f_eqa = weighted / max(total_dt, 1e-12)
        f_aa_single = faas[-1] if faas else f_eqa
    else:
        th = float(spec["Theta_H_C"])
        total_dt = float(spec.get("duration_hr", 24.0))
        f_aa_single = _faa(th)
        f_eqa = f_aa_single

    pct_lol = (f_eqa * total_dt * 100.0) / normal_life_hr
    return {
        "Theta_H_ref_C": theta_ref_C,
        "kelvin_offset": kelvin_offset,
        "F_AA": f_aa_single,
        "F_EQA": f_eqa,
        "total_duration_hr": total_dt,
        "pct_LOL": pct_lol,
    }


def verify_ieee_c5791_aging_faa_lol(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 4: WAVE98_IEEE_C5791_AGING_FAA_LOL_FAIL."""
    res = compute_ieee_c5791_aging(spec)
    tol = float(spec.get("rel_tol", 0.015))
    issues: List[str] = []

    for key, exact_key in (
        ("claimed_F_AA", "F_AA"),
        ("claimed_F_EQA", "F_EQA"),
        ("claimed_pct_LOL", "pct_LOL"),
    ):
        if key in spec:
            c_val = float(spec[key])
            e_val = float(res[exact_key])
            if abs(c_val - e_val) / max(abs(e_val), 1e-12) > tol:
                issues.append(f"{key}={c_val:.6g} != exact={e_val:.6g}")

    return {
        "passed": len(issues) == 0,
        "code": "WAVE98_IEEE_C5791_AGING_FAA_LOL_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


# ---------------------------------------------------------------------------
# 5 & 6. ToolTree (arXiv:2603.12740, ICLR 2026) Dual-Feedback MCTS & Pruning
# ---------------------------------------------------------------------------
def compute_tooltree_uct_and_backprop(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact ToolTree Eq. (1) Prior-Augmented UCT & Running-Mean Backpropagation."""
    N_parent = int(spec["N_parent"])
    lam = float(spec.get("lambda_uct", 1.4))
    actions: Sequence[Dict[str, Any]] = spec["actions"]

    scored: List[Dict[str, Any]] = []
    ln_parent = math.log(max(N_parent, 1))
    for act in actions:
        aid = str(act["id"])
        q = float(act["Q"])
        n_sa = int(act["N"])
        r_pre = float(act["r_pre"])
        if n_sa <= 0:
            uct = 1e9 * max(r_pre, 1e-6)
        else:
            uct = q + lam * r_pre * math.sqrt(ln_parent / n_sa)
        scored.append({"id": aid, "UCT": uct, "Q": q, "N": n_sa, "r_pre": r_pre})

    scored_sorted = sorted(scored, key=lambda x: (-x["UCT"], x["id"]))
    best_id = scored_sorted[0]["id"] if scored_sorted else ""
    best_uct = scored_sorted[0]["UCT"] if scored_sorted else 0.0

    backprop_out: Dict[str, Any] = {}
    if "backprop_update" in spec and spec["backprop_update"] is not None:
        bp = spec["backprop_update"]
        q_old = float(bp["Q_old"])
        n_old = int(bp["N_old"])
        r_post = float(bp["r_post"])
        n_new = n_old + 1
        q_new = q_old + (r_post - q_old) / n_new
        backprop_out = {"N_new": n_new, "Q_new": q_new}

    return {
        "best_id": best_id,
        "best_UCT": best_uct,
        "scores": {x["id"]: x["UCT"] for x in scored},
        "backprop": backprop_out,
    }


def verify_tooltree_uct_backprop(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 5: WAVE98_TOOLTREE_UCT_BACKPROP_FAIL."""
    res = compute_tooltree_uct_and_backprop(spec)
    tol = float(spec.get("rel_tol", 0.01))
    issues: List[str] = []

    if "claimed_best_id" in spec:
        if str(spec["claimed_best_id"]) != res["best_id"]:
            issues.append(
                f"claimed_best_id={spec['claimed_best_id']} != exact={res['best_id']} "
                f"(scores={ {k: round(v, 4) for k, v in res['scores'].items()} })"
            )

    if "claimed_best_UCT" in spec:
        c_uct = float(spec["claimed_best_UCT"])
        if abs(c_uct - res["best_UCT"]) / max(abs(res["best_UCT"]), 1e-9) > tol:
            issues.append(f"claimed_best_UCT={c_uct:.6f} != exact={res['best_UCT']:.6f}")

    if res["backprop"]:
        bp = spec["backprop_update"]
        if "claimed_N_new" in bp and int(bp["claimed_N_new"]) != res["backprop"]["N_new"]:
            issues.append(f"claimed_N_new={bp['claimed_N_new']} != exact={res['backprop']['N_new']}")
        if "claimed_Q_new" in bp:
            c_q = float(bp["claimed_Q_new"])
            e_q = float(res["backprop"]["Q_new"])
            if abs(c_q - e_q) / max(abs(e_q), 1e-9) > tol:
                issues.append(f"claimed_Q_new={c_q:.6f} != exact={e_q:.6f}")

    return {
        "passed": len(issues) == 0,
        "code": "WAVE98_TOOLTREE_UCT_BACKPROP_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


def compute_tooltree_bidir_pruning(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact ToolTree §3.2 Forward Pre-Pruning (tau_pre=0.3, Top-K) & Backward Post-Pruning (tau_post=0.4)."""
    tau_pre = float(spec.get("tau_pre", 0.3))
    tau_post = float(spec.get("tau_post", 0.4))
    top_k = int(spec.get("top_k", 20))

    pre_candidates: Sequence[Dict[str, Any]] = spec.get("pre_candidates", [])
    passing_pre = [c for c in pre_candidates if float(c["r_pre"]) >= tau_pre - 1e-12]
    passing_pre.sort(key=lambda c: (-float(c["r_pre"]), str(c["id"])))
    kept_pre_ids = [str(c["id"]) for c in passing_pre[:top_k]]

    post_edges: Sequence[Dict[str, Any]] = spec.get("post_edges", [])
    pruned_post_ids = sorted(
        str(e["id"]) for e in post_edges if float(e["r_post"]) < tau_post - 1e-12
    )
    expandable_post_ids = sorted(
        str(e["id"]) for e in post_edges if float(e["r_post"]) >= tau_post - 1e-12
    )

    return {
        "tau_pre": tau_pre,
        "tau_post": tau_post,
        "top_k": top_k,
        "kept_pre_ids": kept_pre_ids,
        "pruned_post_ids": pruned_post_ids,
        "expandable_post_ids": expandable_post_ids,
    }


def verify_tooltree_bidir_pruning(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 6: WAVE98_TOOLTREE_BIDIR_PRUNING_FAIL."""
    res = compute_tooltree_bidir_pruning(spec)
    issues: List[str] = []

    if "claimed_kept_pre_ids" in spec:
        c_kept = [str(x) for x in spec["claimed_kept_pre_ids"]]
        if c_kept != res["kept_pre_ids"]:
            issues.append(f"claimed_kept_pre_ids={c_kept} != exact={res['kept_pre_ids']}")

    if "claimed_pruned_post_ids" in spec:
        c_pruned = sorted(str(x) for x in spec["claimed_pruned_post_ids"])
        if c_pruned != res["pruned_post_ids"]:
            issues.append(f"claimed_pruned_post_ids={c_pruned} != exact={res['pruned_post_ids']}")

    if "claimed_expandable_ids" in spec:
        c_exp = {str(x) for x in spec["claimed_expandable_ids"]}
        illegal = sorted(c_exp & set(res["pruned_post_ids"]))
        if illegal:
            issues.append(f"post-pruned edges illegally kept expandable: {illegal}")

    return {
        "passed": len(issues) == 0,
        "code": "WAVE98_TOOLTREE_BIDIR_PRUNING_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


# ---------------------------------------------------------------------------
# Unified Wave 98 Runner, Prompt Hint & Selftest
# ---------------------------------------------------------------------------
def run_wave98_aci318_c5791_tooltree_guard(
    aci318_shear_spec: Optional[Dict[str, Any]] = None,
    aci318_vscap_spec: Optional[Dict[str, Any]] = None,
    c5791_hotspot_spec: Optional[Dict[str, Any]] = None,
    c5791_aging_spec: Optional[Dict[str, Any]] = None,
    tooltree_uct_spec: Optional[Dict[str, Any]] = None,
    tooltree_prune_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking_errors: List[Dict[str, str]] = []
    checks: Dict[str, Any] = {}

    dispatch = (
        ("aci318_shear", aci318_shear_spec, verify_aci318_shear_size_effect),
        ("aci318_vscap", aci318_vscap_spec, verify_aci318_vs_cap_spacing),
        ("c5791_hotspot", c5791_hotspot_spec, verify_ieee_c5791_hotspot_rise),
        ("c5791_aging", c5791_aging_spec, verify_ieee_c5791_aging_faa_lol),
        ("tooltree_uct", tooltree_uct_spec, verify_tooltree_uct_backprop),
        ("tooltree_prune", tooltree_prune_spec, verify_tooltree_bidir_pruning),
    )

    for name, spec, fn in dispatch:
        if spec is not None:
            r = fn(spec)
            checks[name] = r
            if not r["passed"]:
                blocking_errors.append({"code": r["code"], "detail": r["detail"]})

    return {
        "passed": len(blocking_errors) == 0,
        "blocking_errors": blocking_errors,
        "checks": checks,
    }


def build_w98_aci318_c5791_tooltree_hint(findings: str) -> str:
    """Emit concise, high-leverage Wave 98 repair hints when relevant keywords appear."""
    low = (findings or "").lower()
    hints: List[str] = []
    if any(k in low for k in ("aci 318", "aci318", "stirrup", "shear", "lambda_s", "22.5.5.1", "v_c", "v_s")):
        hints.append(
            "ACI318-19 §22.5: if Av<Av,min use Table 22.5.5.1(c) with size-effect lambda_s=sqrt(2/(1+d/10))<=1.0; "
            "enforce hard cap Vs<=8*sqrt(f'c)*bw*d and Table 9.7.6.2.2 spacing min(d/4,12 in) when Vs>4*sqrt(f'c)*bw*d."
        )
    if any(k in low for k in ("c57.91", "c5791", "transformer", "hot-spot", "hotspot", "top-oil", "arrhenius", "f_aa", "loss of life")):
        hints.append(
            "IEEE C57.91-2011 Cl.7: use K^2 in dTheta_TO=dTheta_TO,R*((K^2*R+1)/(R+1))^n & dTheta_H=dTheta_H,R*K^(2m); "
            "convert to Kelvin (+273) in F_AA=exp(15000/383 - 15000/(Theta_H+273)); flag gassing if Theta_H>140 C."
        )
    if any(k in low for k in ("tooltree", "mcts", "uct", "pruning", "tau_pre", "tau_post", "backprop")):
        hints.append(
            "ToolTree (arXiv:2603.12740): score via UCT=Q+1.4*r_pre*sqrt(ln(N_p)/N_sa), "
            "pre-prune r_pre<0.3 (Top-K), post-prune r_post<0.4 as non-expandable."
        )
    return " | ".join(hints)


def run_wave98_selftest() -> Dict[str, Any]:
    """Deterministic pass + sabotage selftest for all 6 Wave 98 guards."""
    clean_res = run_wave98_aci318_c5791_tooltree_guard(
        aci318_shear_spec={
            "b_w_in": 16.0, "d_in": 36.0, "fc_psi": 4000.0, "f_yt_psi": 60000.0,
            "lambda_concrete": 1.0, "rho_w": 0.012, "N_u_lb": 0.0, "has_min_web_steel": False,
            "claimed_lambda_s": 0.659380, "claimed_Vc_kips": 43.995, "claimed_has_min_web_steel": False,
        },
        aci318_vscap_spec={
            "b_w_in": 16.0, "d_in": 36.0, "fc_psi": 4000.0, "V_s_kips": 200.0,
            "claimed_section_adequate": True, "claimed_s_max_in": 9.0, "provided_s_in": 8.0,
        },
        c5791_hotspot_spec={
            "cooling_mode": "ONAN", "K_pu": 1.25, "R_loss_ratio": 5.0,
            "dTheta_TO_R_C": 55.0, "dTheta_H_R_C": 25.0, "Theta_A_C": 30.0,
            "claimed_dTheta_TO_C": 74.8033, "claimed_dTheta_H_C": 35.7270,
            "claimed_Theta_H_C": 140.5303, "claimed_gassing_alert": True,
        },
        c5791_aging_spec={
            "Theta_H_C": 140.5303, "duration_hr": 24.0,
            "claimed_F_AA": 18.0195, "claimed_pct_LOL": 0.240260,
        },
        tooltree_uct_spec={
            "N_parent": 20, "lambda_uct": 1.4,
            "actions": [
                {"id": "a1", "Q": 0.72, "N": 4, "r_pre": 0.90},
                {"id": "a2", "Q": 0.75, "N": 4, "r_pre": 0.40},
            ],
            "claimed_best_id": "a1",
            "backprop_update": {"Q_old": 0.60, "N_old": 3, "r_post": 0.80, "claimed_N_new": 4, "claimed_Q_new": 0.65},
        },
        tooltree_prune_spec={
            "tau_pre": 0.3, "tau_post": 0.4, "top_k": 2,
            "pre_candidates": [
                {"id": "t1", "r_pre": 0.85}, {"id": "t2", "r_pre": 0.55},
                {"id": "t3", "r_pre": 0.45}, {"id": "t4", "r_pre": 0.20},
            ],
            "claimed_kept_pre_ids": ["t1", "t2"],
            "post_edges": [
                {"id": "t1", "r_post": 0.75}, {"id": "t2", "r_post": 0.25},
            ],
            "claimed_pruned_post_ids": ["t2"],
            "claimed_expandable_ids": ["t1"],
        },
    )
    assert clean_res["passed"], f"Clean Wave 98 failed: {clean_res['blocking_errors']}"

    sab_res = run_wave98_aci318_c5791_tooltree_guard(
        # Trap 1: Legacy ACI 318-14 2*sqrt(f'c)b_wd (+65.61% overestimation)
        aci318_shear_spec={
            "b_w_in": 16.0, "d_in": 36.0, "fc_psi": 4000.0, "f_yt_psi": 60000.0,
            "lambda_concrete": 1.0, "rho_w": 0.012, "has_min_web_steel": False,
            "claimed_Vc_kips": 72.859,
        },
        # Trap 2: V_s > 8*sqrt(f'c)b_wd cap & high-shear spacing 16 in > 9 in
        aci318_vscap_spec={
            "b_w_in": 16.0, "d_in": 36.0, "fc_psi": 4000.0, "V_u_kips": 300.0, "V_c_kips": 72.859,
            "claimed_section_adequate": True, "provided_s_in": 16.0,
        },
        # Trap 3: Linear K instead of K^2 (129.717 C vs 140.530 C) & missed gassing alert
        c5791_hotspot_spec={
            "cooling_mode": "ONAN", "K_pu": 1.25, "R_loss_ratio": 5.0,
            "dTheta_TO_R_C": 55.0, "dTheta_H_R_C": 25.0, "Theta_A_C": 30.0,
            "claimed_Theta_H_C": 129.7170, "claimed_gassing_alert": False,
        },
        # Trap 4: Celsius instead of Kelvin or linear overload F_AA=1.25
        c5791_aging_spec={
            "Theta_H_C": 140.5303, "duration_hr": 24.0,
            "claimed_F_AA": 6.8038, "claimed_pct_LOL": 0.0907,
        },
        # Trap 5: Vanilla UCT picks a2 (ignoring r_pre prior)
        tooltree_uct_spec={
            "N_parent": 20, "lambda_uct": 1.4,
            "actions": [
                {"id": "a1", "Q": 0.72, "N": 4, "r_pre": 0.90},
                {"id": "a2", "Q": 0.75, "N": 4, "r_pre": 0.40},
            ],
            "claimed_best_id": "a2",
        },
        # Trap 6: Keeps r_pre < 0.3 candidate and leaves r_post < 0.4 expandable
        tooltree_prune_spec={
            "tau_pre": 0.3, "tau_post": 0.4, "top_k": 3,
            "pre_candidates": [
                {"id": "t1", "r_pre": 0.85}, {"id": "t4", "r_pre": 0.20},
            ],
            "claimed_kept_pre_ids": ["t1", "t4"],
            "post_edges": [{"id": "t2", "r_post": 0.25}],
            "claimed_expandable_ids": ["t2"],
        },
    )
    caught = {e["code"] for e in sab_res["blocking_errors"]}
    expected = {
        "WAVE98_ACI318_SHEAR_SIZE_EFFECT_FAIL",
        "WAVE98_ACI318_VS_CAP_SPACING_FAIL",
        "WAVE98_IEEE_C5791_HOTSPOT_RISE_FAIL",
        "WAVE98_IEEE_C5791_AGING_FAA_LOL_FAIL",
        "WAVE98_TOOLTREE_UCT_BACKPROP_FAIL",
        "WAVE98_TOOLTREE_BIDIR_PRUNING_FAIL",
    }
    assert caught == expected, f"Expected {expected}, got {caught}"
    return {"passed": True, "clean_passed": True, "sabotage_caught": len(caught), "codes": sorted(caught)}


if __name__ == "__main__":
    print(run_wave98_selftest())
