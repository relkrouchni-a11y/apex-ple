"""APEX-HERMES v10.87 — Wave 100 Deterministic Guards (Milestone 100):
1. ACI 350.4R / USACE EM 1110-2-2100 Hydrostatic Uplift & Buoyant Soil Weight (gamma' = gamma_sat - gamma_w, H_w to base bottom)
2. ACI 350.4R / USACE EM 1110-2-2100 Uplift Factor of Safety (1.25 / 1.30 / 1.20 / 1.10) & Hold-Down Anchor Capacity T_req
3. IEEE Std C62.22 / C62.41.2 SPD Lead Inductance V_eff = V_p + L*(di/dt) & BIL Protective Margin >= 20%
4. IEEE Std C62.22 / IEC 62305-4 Traveling-Wave Reflection Doubling & Grounding-Dependent MCOV Floor (HRG/Ungrounded vs Grounded)
5. Optimal LLM+PRM Aggregation (ICLR 2026, arXiv:2510.13918 Thm 3.2) Signed LLR Weight & Negative-Evidence Guard
6. Optimal LLM+PRM Aggregation (arXiv:2510.13918) Calibrated Weighted Voting (Defeating Low-Quality Majority Swamping)

100% Python stdlib, zero external dependencies.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence


# ---------------------------------------------------------------------------
# 1 & 2. ACI 350.4R / USACE EM 1110-2-2100 Hydrostatic Uplift & Flotation
# ---------------------------------------------------------------------------
def compute_hydrostatic_uplift(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact effective-weight hydrostatic uplift stability for empty buried tank/basin."""
    gamma_w = float(spec.get("gamma_w", 62.4))  # pcf (or 9.81 kN/m^3 if SI consistent)
    gamma_m = float(spec["gamma_m"])
    gamma_sat = float(spec["gamma_sat"])
    gamma_prime = gamma_sat - gamma_w

    A_base = float(spec["A_base"])
    A_toe = float(spec.get("A_toe", 0.0))
    A_ext = float(spec.get("A_ext", max(A_base - A_toe, 0.0)))

    H_w = float(spec["H_w_to_base_bottom"])
    h_moist_toe = float(spec.get("h_moist_toe", 0.0))
    h_sub_toe = float(spec.get("h_sub_toe", 0.0))
    h_moist_roof = float(spec.get("h_moist_roof", 0.0))
    h_sub_roof = float(spec.get("h_sub_roof", 0.0))

    W_struct = float(spec["W_struct"])  # same force unit as gamma * vol / unit_div
    unit_div = float(spec.get("force_unit_divisor", 1000.0))  # 1000.0 for lb -> kips

    W_soil_toe = (A_toe * h_moist_toe * gamma_m + A_toe * h_sub_toe * gamma_prime) / unit_div
    W_soil_roof = (A_ext * h_moist_roof * gamma_m + A_ext * h_sub_roof * gamma_prime) / unit_div
    W_soil_true = W_soil_toe + W_soil_roof
    W_stab = W_struct + W_soil_true

    U_gross = (gamma_w * H_w * A_base) / unit_div
    W_w_toe = (gamma_w * h_sub_toe * A_toe) / unit_div
    W_w_roof = (gamma_w * h_sub_roof * A_ext) / unit_div
    U_net = U_gross - W_w_toe - W_w_roof

    FS_uplift = W_stab / max(U_net, 1e-12)
    FS_req = float(spec.get("FS_req", 1.25))
    T_req = max(0.0, FS_req * U_net - W_stab)

    return {
        "gamma_prime": gamma_prime,
        "W_soil_true": W_soil_true,
        "W_stab": W_stab,
        "U_gross": U_gross,
        "U_net": U_net,
        "FS_uplift": FS_uplift,
        "FS_req": FS_req,
        "passes_uplift": FS_uplift >= FS_req - 1e-9,
        "T_req": T_req,
    }


def verify_hydrostatic_uplift_buoyancy(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 1: WAVE100_HYDROSTATIC_UPLIFT_BUOYANCY_FAIL."""
    res = compute_hydrostatic_uplift(spec)
    tol = float(spec.get("rel_tol", 0.015))
    issues: List[str] = []

    for c_key, e_key in (
        ("claimed_W_soil", "W_soil_true"),
        ("claimed_W_stab", "W_stab"),
        ("claimed_U_net", "U_net"),
    ):
        if c_key in spec:
            c_v = float(spec[c_key])
            e_v = float(res[e_key])
            if abs(c_v - e_v) / max(abs(e_v), 1e-9) > tol:
                issues.append(f"{c_key}={c_v:.2f} != exact={e_v:.2f}")

    return {
        "passed": len(issues) == 0,
        "code": "WAVE100_HYDROSTATIC_UPLIFT_BUOYANCY_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


def verify_uplift_fs_anchor_req(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 2: WAVE100_UPLIFT_FS_ANCHOR_REQ_FAIL."""
    res = compute_hydrostatic_uplift(spec)
    tol = float(spec.get("rel_tol", 0.015))
    issues: List[str] = []

    if "claimed_FS_uplift" in spec:
        c_fs = float(spec["claimed_FS_uplift"])
        if abs(c_fs - res["FS_uplift"]) / max(res["FS_uplift"], 1e-9) > tol:
            issues.append(f"claimed_FS_uplift={c_fs:.4f} != exact={res['FS_uplift']:.4f}")

    if "claimed_passes_uplift" in spec:
        if bool(spec["claimed_passes_uplift"]) != res["passes_uplift"]:
            issues.append(
                f"claimed_passes_uplift={spec['claimed_passes_uplift']} != exact={res['passes_uplift']} "
                f"(FS={res['FS_uplift']:.4f} vs req={res['FS_req']:.2f})"
            )

    if "claimed_T_req" in spec:
        c_t = float(spec["claimed_T_req"])
        e_t = res["T_req"]
        if abs(c_t - e_t) / max(e_t, 1.0) > tol:
            issues.append(f"claimed_T_req={c_t:.2f} != exact={e_t:.2f}")

    return {
        "passed": len(issues) == 0,
        "code": "WAVE100_UPLIFT_FS_ANCHOR_REQ_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


# ---------------------------------------------------------------------------
# 3 & 4. IEEE Std C62.22 / C62.41.2 / IEC 62305-4 SPD Coordination & MCOV
# ---------------------------------------------------------------------------
def compute_spd_lead_bil(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact SPD effective voltage V_eff = V_p + L_lead*(di/dt) & IEEE C62.22 BIL Protective Margin."""
    V_p_kV = float(spec["V_p_kV"])
    lead_len_m = float(spec["lead_length_m"])
    L_uH_per_m = float(spec.get("L_uH_per_m", 1.0))
    di_dt_kA_per_us = float(spec["di_dt_kA_per_us"])
    BIL_kV = float(spec["BIL_kV"])
    min_PM_pct = float(spec.get("min_PM_pct", 20.0))

    # L (uH) * di/dt (kA/us) = (1e-6 H) * (1e3 A / 1e-6 s) = 1e3 V = 1 kV
    delta_V_lead_kV = lead_len_m * L_uH_per_m * di_dt_kA_per_us
    V_eff_kV = V_p_kV + delta_V_lead_kV
    PM_pct = (BIL_kV / max(V_eff_kV, 1e-9) - 1.0) * 100.0
    passes_PM = PM_pct >= min_PM_pct - 1e-9

    return {
        "delta_V_lead_kV": delta_V_lead_kV,
        "V_eff_kV": V_eff_kV,
        "PM_pct": PM_pct,
        "min_PM_pct": min_PM_pct,
        "passes_PM": passes_PM,
    }


def verify_spd_lead_inductance_bil(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 3: WAVE100_SPD_LEAD_INDUCTANCE_BIL_FAIL."""
    res = compute_spd_lead_bil(spec)
    tol = float(spec.get("rel_tol", 0.02))
    issues: List[str] = []

    if "claimed_V_eff_kV" in spec:
        c_v = float(spec["claimed_V_eff_kV"])
        if abs(c_v - res["V_eff_kV"]) / max(res["V_eff_kV"], 1e-9) > tol:
            issues.append(f"claimed_V_eff_kV={c_v:.3f} != exact={res['V_eff_kV']:.3f}")

    if "claimed_PM_pct" in spec:
        c_pm = float(spec["claimed_PM_pct"])
        if abs(c_pm - res["PM_pct"]) > max(1.5, abs(res["PM_pct"]) * tol):
            issues.append(f"claimed_PM_pct={c_pm:.2f}% != exact={res['PM_pct']:.2f}%")

    if "claimed_passes_PM" in spec:
        if bool(spec["claimed_passes_PM"]) != res["passes_PM"]:
            issues.append(
                f"claimed_passes_PM={spec['claimed_passes_PM']} != exact={res['passes_PM']} "
                f"(PM={res['PM_pct']:.2f}% vs min={res['min_PM_pct']:.1f}%)"
            )

    return {
        "passed": len(issues) == 0,
        "code": "WAVE100_SPD_LEAD_INDUCTANCE_BIL_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


def compute_spd_reflection_and_mcov(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact traveling-wave reflection doubling & grounding-dependent MCOV floor."""
    out: Dict[str, Any] = {}
    if "separation_m" in spec:
        V_p_kV = float(spec["V_p_kV"])
        d_m = float(spec["separation_m"])
        dV_dt_kV_per_us = float(spec["dV_dt_kV_per_us"])
        v_m_per_us = float(spec.get("velocity_m_per_us", 300.0))
        V_equip_kV = min(V_p_kV + 2.0 * dV_dt_kV_per_us * (d_m / v_m_per_us), 2.0 * V_p_kV)
        BIL_kV = float(spec.get("BIL_kV", 95.0))
        PM_ref_pct = (BIL_kV / max(V_equip_kV, 1e-9) - 1.0) * 100.0
        out.update({
            "V_equip_kV": V_equip_kV,
            "PM_reflection_pct": PM_ref_pct,
            "passes_reflection_PM": PM_ref_pct >= float(spec.get("min_PM_pct", 20.0)) - 1e-9,
        })

    if "V_LL_kV" in spec:
        V_LL = float(spec["V_LL_kV"])
        grounding = str(spec.get("grounding", "EFFECTIVELY_GROUNDED")).strip().upper()
        if grounding in ("UNGROUNDED", "HRG", "HIGH_RESISTANCE_GROUNDED", "DELTA"):
            min_mcov = 1.05 * V_LL
        else:
            min_mcov = 1.05 * V_LL / math.sqrt(3.0)
        selected_mcov = float(spec.get("selected_MCOV_kV", min_mcov))
        out.update({
            "grounding": grounding,
            "min_MCOV_kV": min_mcov,
            "selected_MCOV_kV": selected_mcov,
            "mcov_adequate": selected_mcov >= min_mcov - 1e-6,
        })

    return out


def verify_spd_reflection_mcov(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 4: WAVE100_SPD_REFLECTION_MCOV_FAIL."""
    res = compute_spd_reflection_and_mcov(spec)
    tol = float(spec.get("rel_tol", 0.02))
    issues: List[str] = []

    if "claimed_V_equip_kV" in spec and "V_equip_kV" in res:
        c_ve = float(spec["claimed_V_equip_kV"])
        if abs(c_ve - res["V_equip_kV"]) / max(res["V_equip_kV"], 1e-9) > tol:
            issues.append(f"claimed_V_equip_kV={c_ve:.3f} != exact={res['V_equip_kV']:.3f}")

    if "mcov_adequate" in res:
        if "claimed_mcov_adequate" in spec:
            if bool(spec["claimed_mcov_adequate"]) != res["mcov_adequate"]:
                issues.append(
                    f"claimed_mcov_adequate={spec['claimed_mcov_adequate']} != exact={res['mcov_adequate']} "
                    f"(selected={res['selected_MCOV_kV']:.3f} vs min={res['min_MCOV_kV']:.3f} kV for {res['grounding']})"
                )
        elif not res["mcov_adequate"]:
            issues.append(
                f"selected_MCOV_kV={res['selected_MCOV_kV']:.3f} < min_MCOV_kV={res['min_MCOV_kV']:.3f} "
                f"for {res['grounding']} system (thermal runaway risk)"
            )

    return {
        "passed": len(issues) == 0,
        "code": "WAVE100_SPD_REFLECTION_MCOV_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


# ---------------------------------------------------------------------------
# 5 & 6. Optimal LLM + PRM Signal Aggregation (ICLR 2026, arXiv:2510.13918)
# ---------------------------------------------------------------------------
def compute_prm_optimal_aggregation(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact arXiv:2510.13918 Theorem 3.2 (LLR + LLM prior) or Logit WV calibrated voting."""
    mode = str(spec.get("mode", "thm32")).strip().lower()
    samples: Sequence[Dict[str, Any]] = spec["samples"]
    eps = float(spec.get("eps", 1e-6))

    scores: Dict[str, float] = {}
    weights: List[float] = []

    if mode == "logit_wv":
        b = min(max(float(spec["threshold_b"]), eps), 1.0 - eps)
        logit_b = math.log(b / (1.0 - b))
        for item in samples:
            ans = str(item["answer"])
            p = min(max(float(item["p"]), eps), 1.0 - eps)
            w = math.log(p / (1.0 - p)) - logit_b
            weights.append(w)
            scores[ans] = scores.get(ans, 0.0) + w
    else:
        q_M = float(spec["q_M"])
        m = int(spec["num_unique_answers"])
        if not (0.0 < q_M < 1.0) or m < 2:
            raise ValueError("Thm 3.2 requires 0 < q_M < 1 and m >= 2")
        llm_term = math.log((q_M * (m - 1.0)) / (1.0 - q_M))
        for item in samples:
            ans = str(item["answer"])
            f1 = max(float(item["f1"]), eps)
            f0 = max(float(item["f0"]), eps)
            w = math.log(f1 / f0) + llm_term
            weights.append(w)
            scores[ans] = scores.get(ans, 0.0) + w

    best_answer = max(scores.keys(), key=lambda a: (scores[a], a)) if scores else ""
    has_negative_weight = any(w < 0.0 for w in weights)
    return {
        "mode": mode,
        "weights": weights,
        "scores": scores,
        "best_answer": best_answer,
        "has_negative_weight": has_negative_weight,
    }


def verify_prm_optimal_llr_weight(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 5: WAVE100_PRM_OPTIMAL_LLR_WEIGHT_FAIL."""
    res = compute_prm_optimal_aggregation(spec)
    tol = float(spec.get("abs_tol", 0.02))
    issues: List[str] = []

    if "claimed_weights" in spec:
        c_ws = [float(x) for x in spec["claimed_weights"]]
        if len(c_ws) != len(res["weights"]):
            issues.append(f"claimed_weights len={len(c_ws)} != {len(res['weights'])}")
        else:
            for idx, (cw, ew) in enumerate(zip(c_ws, res["weights"])):
                if abs(cw - ew) > tol:
                    issues.append(f"w[{idx}]={cw:.4f} != exact={ew:.4f}")
                    break

    if "claimed_scores" in spec:
        for ans, c_sc in spec["claimed_scores"].items():
            e_sc = res["scores"].get(str(ans), 0.0)
            if abs(float(c_sc) - e_sc) > max(tol, abs(e_sc) * 0.02):
                issues.append(f"Score({ans})={float(c_sc):.4f} != exact={e_sc:.4f}")

    return {
        "passed": len(issues) == 0,
        "code": "WAVE100_PRM_OPTIMAL_LLR_WEIGHT_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


def verify_prm_calibrated_vote(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 6: WAVE100_PRM_CALIBRATED_VOTE_FAIL."""
    res = compute_prm_optimal_aggregation(spec)
    issues: List[str] = []

    if "claimed_best_answer" in spec:
        if str(spec["claimed_best_answer"]) != res["best_answer"]:
            issues.append(
                f"claimed_best_answer={spec['claimed_best_answer']} != exact_calibrated={res['best_answer']} "
                f"(scores={ {k: round(v, 4) for k, v in res['scores'].items()} })"
            )

    if spec.get("require_negative_rejection", False) and not res["has_negative_weight"]:
        issues.append("expected negative evidence weights for low-PRM samples but none occurred")

    return {
        "passed": len(issues) == 0,
        "code": "WAVE100_PRM_CALIBRATED_VOTE_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


# ---------------------------------------------------------------------------
# Unified Wave 100 Runner, Prompt Hint & Selftest
# ---------------------------------------------------------------------------
def run_wave100_uplift_spd_prmopt_guard(
    uplift_buoyancy_spec: Optional[Dict[str, Any]] = None,
    uplift_fs_spec: Optional[Dict[str, Any]] = None,
    spd_lead_spec: Optional[Dict[str, Any]] = None,
    spd_ref_mcov_spec: Optional[Dict[str, Any]] = None,
    prm_llr_spec: Optional[Dict[str, Any]] = None,
    prm_vote_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking_errors: List[Dict[str, str]] = []
    checks: Dict[str, Any] = {}

    dispatch = (
        ("uplift_buoyancy", uplift_buoyancy_spec, verify_hydrostatic_uplift_buoyancy),
        ("uplift_fs", uplift_fs_spec, verify_uplift_fs_anchor_req),
        ("spd_lead", spd_lead_spec, verify_spd_lead_inductance_bil),
        ("spd_ref_mcov", spd_ref_mcov_spec, verify_spd_reflection_mcov),
        ("prm_llr", prm_llr_spec, verify_prm_optimal_llr_weight),
        ("prm_vote", prm_vote_spec, verify_prm_calibrated_vote),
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


def build_w100_uplift_spd_prmopt_hint(findings: str) -> str:
    """Emit concise, high-leverage Wave 100 repair hints when relevant keywords appear."""
    low = (findings or "").lower()
    hints: List[str] = []
    if any(k in low for k in ("uplift", "flotation", "buoyancy", "aci 350", "usace", "2100", "submerged")):
        hints.append(
            "ACI 350 / USACE EM 1110-2-2100: use buoyant soil weight gamma'=gamma_sat-gamma_w below WT, "
            "measure H_w to bottom of base slab, exclude interior water/LL in empty-tank check, enforce FS>=1.25/1.30."
        )
    if any(k in low for k in ("spd", "arrester", "bil", "mcov", "c62.22", "c62.41", "62305", "lead inductance")):
        hints.append(
            "IEEE C62.22 / IEC 62305-4: include lead inductance V_eff=V_p+L*(di/dt), check PM=(BIL/V_eff-1)*100%>=20%, "
            "account for 2x traveling-wave reflection, and size MCOV>=1.05*V_LL on ungrounded/HRG systems."
        )
    if any(k in low for k in ("prm", "weighted voting", "llr", "logit wv", "2510.13918")):
        hints.append(
            "Optimal LLM+PRM (arXiv:2510.13918): use signed weights w_i=log(f1/f0)+log(q_M*(m-1)/(1-q_M)) "
            "so low-PRM answers receive negative weights (never clamp max(0,w_i))."
        )
    return " | ".join(hints)


def run_wave100_selftest() -> Dict[str, Any]:
    """Deterministic pass + sabotage selftest for all 6 Wave 100 guards."""
    base_tank = {
        "gamma_w": 62.4, "gamma_m": 120.0, "gamma_sat": 132.0,
        "A_base": 1418.25, "A_toe": 292.0, "A_ext": 1126.25,
        "H_w_to_base_bottom": 20.50,
        "h_moist_toe": 0.50, "h_sub_toe": 18.50,
        "h_moist_roof": 0.50, "h_sub_roof": 1.50,
        "W_struct": 960.30, "FS_req": 1.25,
    }
    prm_samples = (
        [{"answer": "42", "p": 0.85, "f1": 0.72, "f0": 0.12}] * 2
        + [{"answer": "17", "p": 0.30, "f1": 0.06, "f0": 0.42}] * 6
    )

    clean_res = run_wave100_uplift_spd_prmopt_guard(
        uplift_buoyancy_spec={**base_tank, "claimed_W_soil": 578.65, "claimed_W_stab": 1538.95, "claimed_U_net": 1371.72},
        uplift_fs_spec={**base_tank, "claimed_FS_uplift": 1.1219, "claimed_passes_uplift": False, "claimed_T_req": 175.70},
        spd_lead_spec={
            "V_p_kV": 45.0, "lead_length_m": 2.5, "L_uH_per_m": 1.0,
            "di_dt_kA_per_us": 10.0, "BIL_kV": 95.0, "min_PM_pct": 20.0,
            "claimed_V_eff_kV": 70.0, "claimed_PM_pct": 35.71, "claimed_passes_PM": True,
        },
        spd_ref_mcov_spec={
            "V_p_kV": 45.0, "separation_m": 10.0, "dV_dt_kV_per_us": 500.0, "velocity_m_per_us": 300.0,
            "BIL_kV": 95.0, "V_LL_kV": 13.8, "grounding": "HRG", "selected_MCOV_kV": 15.3,
            "claimed_V_equip_kV": 78.333, "claimed_mcov_adequate": True,
        },
        prm_llr_spec={
            "mode": "thm32", "q_M": 0.40, "num_unique_answers": 2, "samples": prm_samples,
            "claimed_scores": {"42": 2.7726, "17": -14.1083},
        },
        prm_vote_spec={
            "mode": "thm32", "q_M": 0.40, "num_unique_answers": 2, "samples": prm_samples,
            "claimed_best_answer": "42", "require_negative_rejection": True,
        },
    )
    assert clean_res["passed"], f"Clean Wave 100 failed: {clean_res['blocking_errors']}"

    sab_res = run_wave100_uplift_spd_prmopt_guard(
        # Trap 1: Using gamma_sat=132 instead of gamma'=69.6 (+28.75% error on W_stab)
        uplift_buoyancy_spec={**base_tank, "claimed_W_soil": 1021.16, "claimed_W_stab": 1981.46},
        # Trap 2: False pass FS=1.4445 vs real 1.1219
        uplift_fs_spec={**base_tank, "claimed_FS_uplift": 1.4445, "claimed_passes_uplift": True, "claimed_T_req": 0.0},
        # Trap 3: Ignoring 2.5m lead inductance on 480V panel (claims V_eff=1.2 kV instead of 26.2 kV)
        spd_lead_spec={
            "V_p_kV": 1.2, "lead_length_m": 2.5, "L_uH_per_m": 1.0,
            "di_dt_kA_per_us": 10.0, "BIL_kV": 6.0, "min_PM_pct": 20.0,
            "claimed_V_eff_kV": 1.2, "claimed_passes_PM": True,
        },
        # Trap 4: Selecting L-G MCOV=8.4 kV on ungrounded/HRG 13.8 kV system (+73.2% overvoltage)
        spd_ref_mcov_spec={
            "V_LL_kV": 13.8, "grounding": "HRG", "selected_MCOV_kV": 8.4, "claimed_mcov_adequate": True,
        },
        # Trap 5: Clamping negative weights to 0 (destroys -14.1083 penalty on "17")
        prm_llr_spec={
            "mode": "thm32", "q_M": 0.40, "num_unique_answers": 2, "samples": prm_samples,
            "claimed_scores": {"42": 2.7726, "17": 0.0},
        },
        # Trap 6: Vanilla WV / Majority vote picks wrong "17" instead of calibrated "42"
        prm_vote_spec={
            "mode": "thm32", "q_M": 0.40, "num_unique_answers": 2, "samples": prm_samples,
            "claimed_best_answer": "17",
        },
    )
    caught = {e["code"] for e in sab_res["blocking_errors"]}
    expected = {
        "WAVE100_HYDROSTATIC_UPLIFT_BUOYANCY_FAIL",
        "WAVE100_UPLIFT_FS_ANCHOR_REQ_FAIL",
        "WAVE100_SPD_LEAD_INDUCTANCE_BIL_FAIL",
        "WAVE100_SPD_REFLECTION_MCOV_FAIL",
        "WAVE100_PRM_OPTIMAL_LLR_WEIGHT_FAIL",
        "WAVE100_PRM_CALIBRATED_VOTE_FAIL",
    }
    assert caught == expected, f"Expected {expected}, got {caught}"
    return {"passed": True, "clean_passed": True, "sabotage_caught": len(caught), "codes": sorted(caught)}


if __name__ == "__main__":
    print(run_wave100_selftest())
