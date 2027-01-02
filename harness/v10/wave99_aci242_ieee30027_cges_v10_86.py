"""APEX-HERMES v10.86 — Wave 99 Deterministic Guards:
1. ACI 318-19 §24.2.3.5 Concrete Deflection: Bischoff Effective Moment of Inertia I_e (2/3*M_cr) vs Legacy Branson
2. ACI 318-19 §24.2.4.1.1 Long-Term Creep/Shrinkage Multiplier lambda_Delta=xi/(1+50*rho') & Table 24.2.2 Limits
3. IEEE Std 3002.7-2018 / NEC Table 430.7(B) Motor Starting Voltage Dip (Generator X'_d, Xfmr Z_T, RVAT alpha^2, Wye-Delta 1/3)
4. IEEE Std 3002.7-2018 Quadratic Starting Torque Collapse T_start = T_LR * V_pu^2 & Stall Margin Guard
5. CGES (arXiv:2511.02603, NeurIPS 2025 WS / v2 2026) Bayesian Posterior Calibration (K-1 Denominator & Open Interval C_t in (0,1))
6. CGES (arXiv:2511.02603) Confidence-Guided Early Stopping tau_gamma & Finite-Sample Risk Bound <= 1 - gamma

100% Python stdlib, zero external dependencies.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence


# ---------------------------------------------------------------------------
# 1 & 2. ACI 318-19 §24.2 Concrete Deflection (Bischoff I_e & Long-Term Creep)
# ---------------------------------------------------------------------------
def compute_aci318_bischoff_ie(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact ACI 318-19 Table 24.2.3.5 Bischoff I_e vs legacy ACI 318-14 Branson I_e."""
    I_g = float(spec["I_g_in4"])
    I_cr = float(spec["I_cr_in4"])
    M_a = float(spec["M_a_lb_in"])

    if "M_cr_lb_in" in spec and spec["M_cr_lb_in"] is not None:
        M_cr = float(spec["M_cr_lb_in"])
        f_r = float(spec.get("f_r_psi", 0.0))
    else:
        fc = float(spec["fc_psi"])
        lam = float(spec.get("lambda_concrete", 1.0))
        y_t = float(spec["y_t_in"])
        f_r = 7.5 * lam * math.sqrt(fc)
        M_cr = f_r * I_g / y_t

    m_cr_eff = (2.0 / 3.0) * M_cr
    if M_a <= m_cr_eff:
        I_e_bischoff = I_g
    else:
        ratio = m_cr_eff / M_a
        denom = 1.0 - (ratio * ratio) * (1.0 - I_cr / I_g)
        I_e_bischoff = min(I_g, I_cr / max(denom, 1e-12))

    # Legacy ACI 318-14 Branson for diagnostics
    if M_a <= M_cr:
        I_e_branson = I_g
    else:
        r3 = (M_cr / M_a) ** 3
        I_e_branson = min(I_g, r3 * I_g + (1.0 - r3) * I_cr)

    return {
        "f_r_psi": f_r,
        "M_cr_lb_in": M_cr,
        "two_thirds_M_cr_lb_in": m_cr_eff,
        "cracked_318_19": M_a > m_cr_eff,
        "I_e_bischoff_in4": I_e_bischoff,
        "I_e_branson_legacy_in4": I_e_branson,
    }


def verify_aci318_bischoff_ie(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 1: WAVE99_ACI318_BISCHOFF_IE_FAIL."""
    res = compute_aci318_bischoff_ie(spec)
    tol = float(spec.get("rel_tol", 0.015))
    issues: List[str] = []

    if "claimed_M_cr_lb_in" in spec:
        c_mcr = float(spec["claimed_M_cr_lb_in"])
        if abs(c_mcr - res["M_cr_lb_in"]) / max(res["M_cr_lb_in"], 1e-9) > tol:
            issues.append(f"claimed_M_cr={c_mcr:.2f} != exact={res['M_cr_lb_in']:.2f}")

    if "claimed_I_e_in4" in spec:
        c_ie = float(spec["claimed_I_e_in4"])
        e_ie = res["I_e_bischoff_in4"]
        if abs(c_ie - e_ie) / max(e_ie, 1e-9) > tol:
            issues.append(
                f"claimed_I_e={c_ie:.3f} != exact_Bischoff={e_ie:.3f} in^4 "
                f"(legacy_Branson={res['I_e_branson_legacy_in4']:.3f}, 2/3*Mcr={res['two_thirds_M_cr_lb_in']:.1f})"
            )

    if "claimed_cracked" in spec:
        if bool(spec["claimed_cracked"]) != res["cracked_318_19"]:
            issues.append(f"claimed_cracked={spec['claimed_cracked']} != exact={res['cracked_318_19']}")

    return {
        "passed": len(issues) == 0,
        "code": "WAVE99_ACI318_BISCHOFF_IE_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


def _interp_aci_xi(months: float) -> float:
    """ACI 318-19 Table 24.2.4.1.3 time-dependent factor xi with linear interpolation."""
    pts = ((3.0, 1.0), (6.0, 1.2), (12.0, 1.4), (60.0, 2.0))
    if months <= pts[0][0]:
        return pts[0][1]
    if months >= pts[-1][0]:
        return pts[-1][1]
    for (m0, x0), (m1, x1) in zip(pts[:-1], pts[1:]):
        if m0 <= months <= m1:
            return x0 + (x1 - x0) * (months - m0) / (m1 - m0)
    return 2.0


def compute_aci318_longterm_deflection(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact ACI 318-19 §24.2.4.1.1 lambda_Delta & Table 24.2.2 deflection check."""
    if "xi" in spec and spec["xi"] is not None:
        xi = float(spec["xi"])
    else:
        xi = _interp_aci_xi(float(spec.get("duration_months", 60.0)))

    rho_prime = float(spec.get("rho_prime", 0.0))
    lambda_delta = xi / (1.0 + 50.0 * rho_prime)

    delta_sus = float(spec["delta_sustained_in"])
    delta_ll = float(spec.get("delta_live_in", 0.0))
    delta_inc = delta_ll + lambda_delta * delta_sus

    L_in = float(spec["L_in"])
    limit_denom = float(spec.get("limit_denom", 480.0))  # 180, 240, 360, 480
    delta_limit = L_in / limit_denom
    passes_limit = delta_inc <= delta_limit + 1e-9

    return {
        "xi": xi,
        "rho_prime": rho_prime,
        "lambda_delta": lambda_delta,
        "delta_inc_in": delta_inc,
        "delta_limit_in": delta_limit,
        "passes_limit": passes_limit,
    }


def verify_aci318_creep_limit(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 2: WAVE99_ACI318_CREEP_LIMIT_FAIL."""
    res = compute_aci318_longterm_deflection(spec)
    tol = float(spec.get("rel_tol", 0.015))
    issues: List[str] = []

    if "claimed_lambda_delta" in spec:
        c_ld = float(spec["claimed_lambda_delta"])
        if abs(c_ld - res["lambda_delta"]) / max(res["lambda_delta"], 1e-9) > tol:
            issues.append(f"claimed_lambda_delta={c_ld:.4f} != exact={res['lambda_delta']:.4f}")

    if "claimed_delta_inc_in" in spec:
        c_di = float(spec["claimed_delta_inc_in"])
        if abs(c_di - res["delta_inc_in"]) / max(res["delta_inc_in"], 1e-9) > tol:
            issues.append(f"claimed_delta_inc_in={c_di:.4f} != exact={res['delta_inc_in']:.4f}")

    if "claimed_passes_limit" in spec:
        if bool(spec["claimed_passes_limit"]) != res["passes_limit"]:
            issues.append(
                f"claimed_passes_limit={spec['claimed_passes_limit']} != exact={res['passes_limit']} "
                f"(delta_inc={res['delta_inc_in']:.4f} vs limit={res['delta_limit_in']:.4f} in)"
            )

    return {
        "passed": len(issues) == 0,
        "code": "WAVE99_ACI318_CREEP_LIMIT_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


# ---------------------------------------------------------------------------
# 3 & 4. IEEE Std 3002.7-2018 Motor Starting Voltage Dip & Torque Collapse
# ---------------------------------------------------------------------------
_NEMA_CODE_KVA_PER_HP_MAX: Dict[str, float] = {
    "F": 5.59,
    "G": 6.29,
    "H": 7.09,
    "J": 7.99,
    "K": 8.99,
}


def compute_ieee30027_motor_dip(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact IEEE 3002.7-2018 motor starting voltage dip (generator X'_d or transformer Z_T + starter scaling)."""
    if "kVA_LR" in spec and spec["kVA_LR"] is not None:
        kva_lr_base = float(spec["kVA_LR"])
    else:
        hp = float(spec["motor_hp"])
        if "kva_per_hp" in spec and spec["kva_per_hp"] is not None:
            kva_per_hp = float(spec["kva_per_hp"])
        else:
            code = str(spec.get("nema_code", "G")).strip().upper()
            kva_per_hp = _NEMA_CODE_KVA_PER_HP_MAX.get(code, 6.29)
        kva_lr_base = hp * kva_per_hp

    starter = str(spec.get("starter_type", "DOL")).strip().upper()
    if starter == "WYE_DELTA":
        scale_factor = 1.0 / 3.0
    elif starter == "RVAT":
        tap = float(spec.get("rvat_tap", 0.65))
        scale_factor = tap * tap
    else:
        scale_factor = 1.0

    kva_lr_eff = kva_lr_base * scale_factor
    source_kva = float(spec["source_kVA"])
    source_z_pu = float(spec["source_Z_pu"])  # X'_d for generator or Z_T for transformer

    dip_pct = 100.0 * (kva_lr_eff * source_z_pu) / (source_kva + kva_lr_eff * source_z_pu)
    v_motor_pu = 1.0 - dip_pct / 100.0
    max_dip_limit_pct = float(spec.get("max_dip_limit_pct", 20.0))
    within_limit = dip_pct <= max_dip_limit_pct + 1e-9

    return {
        "kVA_LR_base": kva_lr_base,
        "starter_type": starter,
        "starter_scale_factor": scale_factor,
        "kVA_LR_eff": kva_lr_eff,
        "voltage_dip_pct": dip_pct,
        "V_motor_pu": v_motor_pu,
        "within_limit": within_limit,
    }


def verify_ieee30027_motor_dip(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 3: WAVE99_IEEE3002_7_MOTOR_DIP_FAIL."""
    res = compute_ieee30027_motor_dip(spec)
    tol = float(spec.get("rel_tol", 0.02))
    issues: List[str] = []

    if "claimed_voltage_dip_pct" in spec:
        c_dip = float(spec["claimed_voltage_dip_pct"])
        e_dip = res["voltage_dip_pct"]
        if abs(c_dip - e_dip) / max(e_dip, 1e-9) > tol:
            issues.append(
                f"claimed_voltage_dip_pct={c_dip:.2f}% != exact={e_dip:.2f}% "
                f"(starter={res['starter_type']}, kVA_LR_eff={res['kVA_LR_eff']:.2f})"
            )

    if "claimed_within_limit" in spec:
        if bool(spec["claimed_within_limit"]) != res["within_limit"]:
            issues.append(
                f"claimed_within_limit={spec['claimed_within_limit']} != exact={res['within_limit']} "
                f"(dip={res['voltage_dip_pct']:.2f}%)"
            )

    return {
        "passed": len(issues) == 0,
        "code": "WAVE99_IEEE3002_7_MOTOR_DIP_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


def compute_ieee30027_torque_stall(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact quadratic motor starting torque T_start = T_LR_rated * V_motor_pu^2 & stall guard."""
    if "V_motor_pu" in spec and spec["V_motor_pu"] is not None:
        v_pu = float(spec["V_motor_pu"])
    else:
        v_pu = 1.0 - float(spec["voltage_dip_pct"]) / 100.0

    t_lr_rated = float(spec["T_LR_rated_pu"])
    t_load = float(spec["T_load_breakaway_pu"])
    min_margin = float(spec.get("min_accel_margin_pu", 0.0))

    t_start_actual = t_lr_rated * (v_pu * v_pu)
    t_start_linear_bug = t_lr_rated * v_pu
    accel_margin = t_start_actual - t_load
    starts_without_stall = accel_margin >= min_margin - 1e-9

    return {
        "V_motor_pu": v_pu,
        "T_start_actual_pu": t_start_actual,
        "T_start_linear_bug_pu": t_start_linear_bug,
        "accel_margin_pu": accel_margin,
        "starts_without_stall": starts_without_stall,
    }


def verify_ieee30027_torque_stall(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 4: WAVE99_IEEE3002_7_TORQUE_STALL_FAIL."""
    res = compute_ieee30027_torque_stall(spec)
    tol = float(spec.get("rel_tol", 0.015))
    issues: List[str] = []

    if "claimed_T_start_pu" in spec:
        c_t = float(spec["claimed_T_start_pu"])
        e_t = res["T_start_actual_pu"]
        if abs(c_t - e_t) / max(e_t, 1e-9) > tol:
            issues.append(
                f"claimed_T_start_pu={c_t:.4f} != exact_V2={e_t:.4f} "
                f"(linear_V_trap={res['T_start_linear_bug_pu']:.4f})"
            )

    if "claimed_starts_without_stall" in spec:
        if bool(spec["claimed_starts_without_stall"]) != res["starts_without_stall"]:
            issues.append(
                f"claimed_starts_without_stall={spec['claimed_starts_without_stall']} != exact={res['starts_without_stall']} "
                f"(accel_margin={res['accel_margin_pu']:.4f} pu)"
            )

    return {
        "passed": len(issues) == 0,
        "code": "WAVE99_IEEE3002_7_TORQUE_STALL_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


# ---------------------------------------------------------------------------
# 5 & 6. CGES (arXiv:2511.02603) Bayesian Posterior & Early Stopping Risk
# ---------------------------------------------------------------------------
def compute_cges_stream(
    candidates: Sequence[str],
    samples: Sequence[Sequence[Any]],
    gamma: float = 0.90,
    budget: int = 16,
) -> Dict[str, Any]:
    """Exact CGES (arXiv:2511.02603 Alg. 1) log-sum-exp posterior, tau_gamma, and risk bound."""
    cand_list = [str(c) for c in candidates]
    K = len(cand_list)
    if K < 2 or len(set(cand_list)) != K:
        raise ValueError("CGES requires K >= 2 distinct candidates in U")

    log_s = {a: 0.0 for a in cand_list}
    stop_step: Optional[int] = None
    stop_posteriors: Optional[Dict[str, float]] = None
    stop_answer: Optional[str] = None
    final_posteriors = {a: 1.0 / K for a in cand_list}

    for idx, pair in enumerate(samples[:budget], start=1):
        r_t = str(pair[0])
        c_t = float(pair[1])
        if r_t not in log_s:
            raise ValueError(f"sample t={idx}: R_t={r_t!r} not in candidate set U")
        if not (0.0 < c_t < 1.0) or math.isnan(c_t) or math.isinf(c_t):
            raise ValueError(f"sample t={idx}: C_t={c_t} violates open interval (0, 1)")
        if abs(c_t - 1.0 / K) < 1e-12:
            raise ValueError(f"sample t={idx}: C_t={c_t} equals uninformative 1/K")

        for a in cand_list:
            p = c_t if r_t == a else (1.0 - c_t) / (K - 1.0)
            log_s[a] += math.log(p)

        m_max = max(log_s.values())
        exps = {a: math.exp(v - m_max) for a, v in log_s.items()}
        Z = sum(exps.values())
        final_posteriors = {a: exps[a] / Z for a in cand_list}

        best_a = max(cand_list, key=lambda a: (final_posteriors[a], a))
        if stop_step is None and final_posteriors[best_a] >= gamma - 1e-12:
            stop_step = idx
            stop_answer = best_a
            stop_posteriors = dict(final_posteriors)

    if stop_step is None:
        used_step = min(len(samples), budget)
        used_post = final_posteriors
        used_ans = max(cand_list, key=lambda a: (used_post[a], a))
        stopped_early = False
    else:
        used_step = stop_step
        used_post = stop_posteriors or final_posteriors
        used_ans = stop_answer or max(cand_list, key=lambda a: (used_post[a], a))
        stopped_early = True

    max_post = used_post[used_ans]
    risk_bound = 1.0 - max_post
    return {
        "K": K,
        "tau_gamma": used_step,
        "stopped_early": stopped_early,
        "selected_answer": used_ans,
        "max_posterior": max_post,
        "risk_bound": risk_bound,
        "posteriors_at_stop": used_post,
        "final_posteriors": final_posteriors,
    }


def verify_cges_posterior_calib(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 5: WAVE99_CGES_POSTERIOR_CALIB_FAIL."""
    issues: List[str] = []
    try:
        res = compute_cges_stream(
            candidates=spec["candidates"],
            samples=spec["samples"],
            gamma=float(spec.get("gamma", 0.90)),
            budget=int(spec.get("budget", 16)),
        )
    except ValueError as exc:
        return {
            "passed": False,
            "code": "WAVE99_CGES_POSTERIOR_CALIB_FAIL",
            "metrics": {},
            "detail": str(exc),
        }

    tol = float(spec.get("abs_tol", 0.01))
    if "claimed_posteriors" in spec:
        for k, c_val in spec["claimed_posteriors"].items():
            e_val = res["final_posteriors"].get(str(k), 0.0)
            if abs(float(c_val) - e_val) > tol:
                issues.append(f"claimed_X({k})={float(c_val):.6f} != exact={e_val:.6f}")

    return {
        "passed": len(issues) == 0,
        "code": "WAVE99_CGES_POSTERIOR_CALIB_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


def verify_cges_early_stop_risk(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 6: WAVE99_CGES_EARLY_STOP_RISK_FAIL."""
    issues: List[str] = []
    gamma = float(spec.get("gamma", 0.90))
    try:
        res = compute_cges_stream(
            candidates=spec["candidates"],
            samples=spec["samples"],
            gamma=gamma,
            budget=int(spec.get("budget", 16)),
        )
    except ValueError as exc:
        return {
            "passed": False,
            "code": "WAVE99_CGES_EARLY_STOP_RISK_FAIL",
            "metrics": {},
            "detail": str(exc),
        }

    if "claimed_tau_gamma" in spec:
        if int(spec["claimed_tau_gamma"]) != res["tau_gamma"]:
            issues.append(f"claimed_tau_gamma={spec['claimed_tau_gamma']} != exact={res['tau_gamma']}")

    if "claimed_answer" in spec:
        if str(spec["claimed_answer"]) != res["selected_answer"]:
            issues.append(
                f"claimed_answer={spec['claimed_answer']} != exact_CGES={res['selected_answer']} "
                f"(posteriors={ {k: round(v, 4) for k, v in res['posteriors_at_stop'].items()} })"
            )

    if "claimed_risk_bound" in spec:
        c_rb = float(spec["claimed_risk_bound"])
        if abs(c_rb - res["risk_bound"]) > float(spec.get("abs_tol", 0.01)):
            issues.append(f"claimed_risk_bound={c_rb:.6f} != exact={res['risk_bound']:.6f}")

    return {
        "passed": len(issues) == 0,
        "code": "WAVE99_CGES_EARLY_STOP_RISK_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


# ---------------------------------------------------------------------------
# Unified Wave 99 Runner, Prompt Hint & Selftest
# ---------------------------------------------------------------------------
def run_wave99_aci242_ieee30027_cges_guard(
    aci_bischoff_spec: Optional[Dict[str, Any]] = None,
    aci_creep_spec: Optional[Dict[str, Any]] = None,
    motor_dip_spec: Optional[Dict[str, Any]] = None,
    motor_torque_spec: Optional[Dict[str, Any]] = None,
    cges_calib_spec: Optional[Dict[str, Any]] = None,
    cges_stop_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking_errors: List[Dict[str, str]] = []
    checks: Dict[str, Any] = {}

    dispatch = (
        ("aci_bischoff", aci_bischoff_spec, verify_aci318_bischoff_ie),
        ("aci_creep", aci_creep_spec, verify_aci318_creep_limit),
        ("motor_dip", motor_dip_spec, verify_ieee30027_motor_dip),
        ("motor_torque", motor_torque_spec, verify_ieee30027_torque_stall),
        ("cges_calib", cges_calib_spec, verify_cges_posterior_calib),
        ("cges_stop", cges_stop_spec, verify_cges_early_stop_risk),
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


def build_w99_aci242_ieee30027_cges_hint(findings: str) -> str:
    """Emit concise, high-leverage Wave 99 repair hints when relevant keywords appear."""
    low = (findings or "").lower()
    hints: List[str] = []
    if any(k in low for k in ("bischoff", "branson", "deflection", "24.2", "creep", "lambda_delta", "m_cr", "i_e")):
        hints.append(
            "ACI318-19 §24.2: use Bischoff I_e=I_cr/[1-((2/3)*M_cr/M_a)^2*(1-I_cr/I_g)] for M_a>(2/3)*M_cr (never legacy Branson); "
            "apply lambda_Delta=xi/(1+50*rho') ONLY to sustained deflection, not live load."
        )
    if any(k in low for k in ("3002.7", "motor start", "locked rotor", "lra", "wye-delta", "rvat", "voltage dip", "stall", "x'_d")):
        hints.append(
            "IEEE 3002.7: compute dip with kVA_LR (never FLA) and generator X'_d (never X_d); "
            "scale starting torque quadratically T_start=T_LR*V_pu^2; Wye-Delta line kVA scales by 1/3 (not 1/sqrt(3))."
        )
    if any(k in low for k in ("cges", "early stop", "self-consistency", "tau_gamma", "posterior")):
        hints.append(
            "CGES (arXiv:2511.02603): divide non-matching likelihood by (K-1), enforce C_t in (0,1), "
            "and stop at tau_gamma=inf{m: max_i X_i(m)>=gamma} with risk<=1-gamma."
        )
    return " | ".join(hints)


def run_wave99_selftest() -> Dict[str, Any]:
    """Deterministic pass + sabotage selftest for all 6 Wave 99 guards."""
    clean_res = run_wave99_aci242_ieee30027_cges_guard(
        aci_bischoff_spec={
            "I_g_in4": 343.0, "I_cr_in4": 56.56, "fc_psi": 4000.0, "y_t_in": 3.5, "M_a_lb_in": 60480.0,
            "claimed_M_cr_lb_in": 46485.5, "claimed_I_e_in4": 72.44, "claimed_cracked": True,
        },
        aci_creep_spec={
            "duration_months": 60.0, "rho_prime": 0.004, "delta_sustained_in": 0.4115,
            "delta_live_in": 0.4778, "L_in": 192.0, "limit_denom": 240.0,
            "claimed_lambda_delta": 1.6667, "claimed_delta_inc_in": 1.1636, "claimed_passes_limit": False,
        },
        motor_dip_spec={
            "motor_hp": 500.0, "nema_code": "G", "starter_type": "DOL",
            "source_kVA": 1500.0, "source_Z_pu": 0.22, "max_dip_limit_pct": 20.0,
            "claimed_voltage_dip_pct": 31.57, "claimed_within_limit": False,
        },
        motor_torque_spec={
            "voltage_dip_pct": 31.57, "T_LR_rated_pu": 1.50, "T_load_breakaway_pu": 0.85,
            "claimed_T_start_pu": 0.7025, "claimed_starts_without_stall": False,
        },
        cges_calib_spec={
            "candidates": ["A", "B", "C", "OTHER"],
            "samples": [("A", 0.80)],
            "claimed_posteriors": {"A": 0.800000},
        },
        cges_stop_spec={
            "candidates": ["A", "B", "C", "OTHER"],
            "samples": [("B", 0.40), ("B", 0.40), ("B", 0.40), ("A", 0.92), ("A", 0.92)],
            "gamma": 0.90, "budget": 16,
            "claimed_tau_gamma": 5, "claimed_answer": "A", "claimed_risk_bound": 0.008332,
        },
    )
    assert clean_res["passed"], f"Clean Wave 99 failed: {clean_res['blocking_errors']}"

    sab_res = run_wave99_aci242_ieee30027_cges_guard(
        # Trap 1: Legacy ACI 318-14 Branson I_e (+157.6% overestimation)
        aci_bischoff_spec={
            "I_g_in4": 343.0, "I_cr_in4": 56.56, "fc_psi": 4000.0, "y_t_in": 3.5, "M_a_lb_in": 60480.0,
            "claimed_I_e_in4": 186.62,
        },
        # Trap 2: Applying lambda_Delta to D+L & omitting (1+50*rho')
        aci_creep_spec={
            "duration_months": 60.0, "rho_prime": 0.004, "delta_sustained_in": 0.4115,
            "delta_live_in": 0.4778, "L_in": 192.0, "limit_denom": 240.0,
            "claimed_lambda_delta": 2.0, "claimed_delta_inc_in": 1.7786, "claimed_passes_limit": True,
        },
        # Trap 3: Using FLA instead of LRA (6.18% vs 31.57% dip)
        motor_dip_spec={
            "motor_hp": 500.0, "nema_code": "G", "starter_type": "DOL",
            "source_kVA": 1500.0, "source_Z_pu": 0.22, "max_dip_limit_pct": 20.0,
            "claimed_voltage_dip_pct": 6.18, "claimed_within_limit": True,
        },
        # Trap 4: Linear V torque scaling (1.0265 pu falsely passes vs real stall 0.7025 pu)
        motor_torque_spec={
            "voltage_dip_pct": 31.57, "T_LR_rated_pu": 1.50, "T_load_breakaway_pu": 0.85,
            "claimed_T_start_pu": 1.0265, "claimed_starts_without_stall": True,
        },
        # Trap 5: Missing (K-1) denominator (0.571429 vs 0.800000)
        cges_calib_spec={
            "candidates": ["A", "B", "C", "OTHER"],
            "samples": [("A", 0.80)],
            "claimed_posteriors": {"A": 0.571429},
        },
        # Trap 6: Majority vote picks wrong plurality "B" instead of CGES minority-but-confident "A"
        cges_stop_spec={
            "candidates": ["A", "B", "C", "OTHER"],
            "samples": [("B", 0.40), ("B", 0.40), ("B", 0.40), ("A", 0.92), ("A", 0.92)],
            "gamma": 0.90, "budget": 16,
            "claimed_answer": "B",
        },
    )
    caught = {e["code"] for e in sab_res["blocking_errors"]}
    expected = {
        "WAVE99_ACI318_BISCHOFF_IE_FAIL",
        "WAVE99_ACI318_CREEP_LIMIT_FAIL",
        "WAVE99_IEEE3002_7_MOTOR_DIP_FAIL",
        "WAVE99_IEEE3002_7_TORQUE_STALL_FAIL",
        "WAVE99_CGES_POSTERIOR_CALIB_FAIL",
        "WAVE99_CGES_EARLY_STOP_RISK_FAIL",
    }
    assert caught == expected, f"Expected {expected}, got {caught}"
    return {"passed": True, "clean_passed": True, "sabotage_caught": len(caught), "codes": sorted(caught)}


if __name__ == "__main__":
    print(run_wave99_selftest())
