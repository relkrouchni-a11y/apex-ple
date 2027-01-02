"""APEX-HERMES v10.81 (Wave 94):
1. ASCE 7-22 §12.10.1 & §12.10.2 Diaphragm Design Forces F_px (Eq. 12.10-1, 0.2*S_DS*I_e*w_px floor,
   0.4*S_DS*I_e*w_px ceiling, F_design >= F_x), Collector Overstrength Omega_0 (with §12.10.2.1 Exception 1 cap
   and rho=1.0), and Diaphragm Chord T_u = M_u/d & Unit Shear v_u = V_u/d.
2. ASHRAE Fundamentals Ch. 1 Altitude-Adjusted Psychrometrics (p_atm(z), sigma=p(z)/p_0, 1.08*sigma / 4.5*sigma /
   4840*sigma) & Cooling Coil Dehumidification (BF_T == BF_W consistency, T_ADP < T_out <= T_in, SHR <= 1.0, condensate).
3. Marginal-Gain Policy for Budgeted Self-Consistency (arXiv:2612.10487v1, Peking Univ.): 3-feature predictor
   [n/32, (c1-c2)/n, 1{g_n=v(z)}], running cost forecast C_hat = max(1, p_bar + (n*l_bar + 8*mu)/(n+8)), n_min=4 probe.
4. buildingSMART IDS 1.0 6-State Deterministic Verifier Disposition Guard (forbids silent coercion of
   unsupported_feature/evaluator_error/indeterminate to conforming_pass; enforces SHA-256 digest & OR-pattern semantics).

Zero external dependencies (pure Python stdlib). Deterministic, audit-grade physics guards.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1-2. ASCE 7-22 §12.10.1 & §12.10.2 Diaphragms, Collectors & Chords
# ---------------------------------------------------------------------------

def asce7_22_diaphragm_fpx(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Compute exact ASCE 7-22 Eq. (12.10-1..3) F_px at level_idx (0-based from L1 to roof)."""
    S_DS = float(spec["S_DS"])
    I_e = float(spec.get("I_e", 1.0))
    weights = [float(w) for w in spec["weights_kips"]]
    forces = [float(f) for f in spec["story_forces_kips"]]
    idx = int(spec["level_idx"])  # 0 = Level 1, len-1 = Roof
    w_px = float(spec.get("w_px_kips", weights[idx]))

    sum_F = sum(forces[idx:])
    sum_w = sum(weights[idx:])
    fpx_raw = (sum_F / max(sum_w, 1e-12)) * w_px
    fpx_min = 0.2 * S_DS * I_e * w_px
    fpx_max = 0.4 * S_DS * I_e * w_px
    fpx_eq1210 = max(fpx_min, min(fpx_raw, fpx_max))
    # §12.10.1.1: diaphragm must also resist analysis force F_x itself
    f_design = max(fpx_eq1210, forces[idx])

    return {
        "fpx_raw_kips": fpx_raw,
        "fpx_min_kips": fpx_min,
        "fpx_max_kips": fpx_max,
        "fpx_eq1210_kips": fpx_eq1210,
        "f_design_kips": f_design,
    }


def check_asce7_diaphragm_fpx_bounds(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 1: ASCE 7-22 §12.10.1 Eq. (12.10-1..3) F_px floor/ceiling bounds & F_design >= F_x."""
    errors: List[Dict[str, Any]] = []
    rel_tol = float(spec.get("rel_tol", 0.02))
    res = asce7_22_diaphragm_fpx(spec)

    if spec.get("claimed_fpx_eq1210_kips") is not None:
        c_fpx = float(spec["claimed_fpx_eq1210_kips"])
        if c_fpx < res["fpx_min_kips"] * (1.0 - rel_tol):
            errors.append({
                "code": "WAVE94_ASCE7_DIAPHRAGM_FPX_BOUNDS_FAIL",
                "detail": (
                    f"ASCE 7-22 Eq. (12.10-2) floor violated: claimed F_px={c_fpx:.2f} k < "
                    f"0.2*S_DS*I_e*w_px={res['fpx_min_kips']:.2f} k "
                    f"(rel_err={100.0*(c_fpx-res['fpx_eq1210_kips'])/res['fpx_eq1210_kips']:+.2f}%)."
                ),
            })
        elif c_fpx > res["fpx_max_kips"] * (1.0 + rel_tol):
            errors.append({
                "code": "WAVE94_ASCE7_DIAPHRAGM_FPX_BOUNDS_FAIL",
                "detail": (
                    f"ASCE 7-22 Eq. (12.10-3) ceiling exceeded: claimed F_px={c_fpx:.2f} k > "
                    f"0.4*S_DS*I_e*w_px={res['fpx_max_kips']:.2f} k "
                    f"(rel_err={100.0*(c_fpx-res['fpx_eq1210_kips'])/res['fpx_eq1210_kips']:+.2f}%)."
                ),
            })
        elif abs(c_fpx - res["fpx_eq1210_kips"]) / max(res["fpx_eq1210_kips"], 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE94_ASCE7_DIAPHRAGM_FPX_BOUNDS_FAIL",
                "detail": f"ASCE 7-22 Eq. (12.10-1) F_px mismatch: claimed={c_fpx:.2f} k vs exact={res['fpx_eq1210_kips']:.2f} k.",
            })

    if spec.get("claimed_f_design_kips") is not None:
        c_fd = float(spec["claimed_f_design_kips"])
        if c_fd < res["f_design_kips"] * (1.0 - rel_tol):
            errors.append({
                "code": "WAVE94_ASCE7_DIAPHRAGM_FPX_BOUNDS_FAIL",
                "detail": (
                    f"ASCE 7-22 §12.10.1.1 F_design < max(F_px, F_x): claimed={c_fd:.2f} k vs exact={res['f_design_kips']:.2f} k."
                ),
            })

    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": res}


def check_asce7_collector_omega0_chord(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 2: ASCE 7-22 §12.10.2.1 collector overstrength Omega_0 (rho=1.0), chord T_u=M_u/d, & shear v_u=V_u/d."""
    errors: List[Dict[str, Any]] = []
    rel_tol = float(spec.get("rel_tol", 0.02))
    F_px = float(spec["F_px_kips"])
    L_ft = float(spec["span_L_ft"])       # perpendicular to lateral force
    d_ft = float(spec["depth_d_ft"])      # parallel to lateral force
    Omega_0 = float(spec.get("Omega_0", 2.5))
    drag_len_ft = float(spec.get("drag_len_ft", 0.0))
    sdc = str(spec.get("sdc", "D")).upper().strip()
    is_light_frame = bool(spec.get("is_light_frame", False))
    apply_exc1_cap = bool(spec.get("apply_exception1_cap", False))
    fpx_max_kips = spec.get("fpx_max_kips")

    w_u = F_px / max(L_ft, 1e-9)
    V_u = 0.5 * F_px
    v_u = V_u / max(d_ft, 1e-9)
    M_u = F_px * L_ft / 8.0
    T_u = M_u / max(d_ft, 1e-9)

    Q_E = v_u * drag_len_ft
    requires_omega0 = (sdc in ("C", "D", "E", "F")) and (not is_light_frame)
    E_mh = Omega_0 * Q_E if requires_omega0 else Q_E
    if apply_exc1_cap and fpx_max_kips is not None:
        v_max = (0.5 * float(fpx_max_kips)) / max(d_ft, 1e-9)
        E_mh = min(E_mh, v_max * drag_len_ft)

    if spec.get("claimed_T_u_kips") is not None:
        c_tu = float(spec["claimed_T_u_kips"])
        if abs(c_tu - T_u) / max(T_u, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE94_ASCE7_COLLECTOR_OMEGA0_CHORD_FAIL",
                "detail": (
                    f"Diaphragm chord force T_u=M_u/d mismatch: claimed={c_tu:.2f} k vs exact={T_u:.2f} k "
                    f"(verify L={L_ft} ft perp. vs d={d_ft} ft parallel)."
                ),
            })

    if spec.get("claimed_collector_kips") is not None and drag_len_ft > 0.0:
        c_col = float(spec["claimed_collector_kips"])
        if abs(c_col - E_mh) / max(E_mh, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE94_ASCE7_COLLECTOR_OMEGA0_CHORD_FAIL",
                "detail": (
                    f"ASCE 7-22 §12.10.2.1 collector force mismatch (SDC {sdc}, Omega_0={Omega_0}): "
                    f"claimed={c_col:.2f} k vs exact={E_mh:.2f} k (unamplified Q_E={Q_E:.2f} k, "
                    f"rel_err={100.0*(c_col-E_mh)/E_mh:+.2f}%)."
                ),
            })

    if spec.get("claimed_rho_in_omega0_combo") is not None:
        if abs(float(spec["claimed_rho_in_omega0_combo"]) - 1.0) > 1e-6:
            errors.append({
                "code": "WAVE94_ASCE7_COLLECTOR_OMEGA0_CHORD_FAIL",
                "detail": "ASCE 7-22 §12.4.3 / §12.10.2.1 requires rho=1.0 in overstrength (Omega_0) load combinations.",
            })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {"w_u_klf": w_u, "V_u_kips": V_u, "v_u_klf": v_u, "M_u_kip_ft": M_u, "T_u_kips": T_u, "Q_E_kips": Q_E, "E_mh_kips": E_mh},
    }


# ---------------------------------------------------------------------------
# 3-4. ASHRAE Fundamentals Altitude Psychrometrics & Cooling Coil Guards
# ---------------------------------------------------------------------------

def ashrae_altitude_sigma(altitude_m: float) -> Tuple[float, float]:
    """Return (p_atm_kPa, sigma=p(z)/101.325) per ASHRAE Fundamentals Ch. 1."""
    p_kpa = 101.325 * ((1.0 - 2.25577e-5 * float(altitude_m)) ** 5.2559)
    return p_kpa, p_kpa / 101.325


def check_ashrae_altitude_density(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 3: ASHRAE Fundamentals Ch. 1 altitude air-density ratio sigma & corrected 1.08/4.5/4840 factors."""
    errors: List[Dict[str, Any]] = []
    rel_tol = float(spec.get("rel_tol", 0.02))
    alt_m = float(spec["altitude_m"]) if "altitude_m" in spec else float(spec["altitude_ft"]) * 0.3048
    p_kpa, sigma = ashrae_altitude_sigma(alt_m)
    cfm = float(spec["cfm"])
    dT_F = float(spec["dT_F"])
    dh_btu_lb = float(spec["dh_btu_lb"])

    Q_s = (1.08 * sigma) * cfm * dT_F
    Q_t = (4.5 * sigma) * cfm * dh_btu_lb

    if spec.get("claimed_sigma") is not None:
        c_sig = float(spec["claimed_sigma"])
        if abs(c_sig - sigma) / max(sigma, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE94_ASHRAE_ALTITUDE_DENSITY_FAIL",
                "detail": f"ASHRAE altitude density ratio sigma mismatch at z={alt_m:.1f} m: claimed={c_sig:.4f} vs exact={sigma:.4f}.",
            })

    if spec.get("claimed_Q_t_btuh") is not None:
        c_qt = float(spec["claimed_Q_t_btuh"])
        if abs(c_qt - Q_t) / max(Q_t, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE94_ASHRAE_ALTITUDE_DENSITY_FAIL",
                "detail": (
                    f"Altitude-adjusted Q_t=(4.5*sigma)*CFM*dh mismatch at z={alt_m:.1f} m (sigma={sigma:.4f}): "
                    f"claimed={c_qt:.0f} BTU/h vs exact={Q_t:.0f} BTU/h "
                    f"(rel_err={100.0*(c_qt-Q_t)/Q_t:+.2f}%; sea-level 4.5 overstates by +{100.0*(1.0/sigma - 1.0):.2f}%)."
                ),
            })

    if spec.get("claimed_Q_s_btuh") is not None:
        c_qs = float(spec["claimed_Q_s_btuh"])
        if abs(c_qs - Q_s) / max(Q_s, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE94_ASHRAE_ALTITUDE_DENSITY_FAIL",
                "detail": (
                    f"Altitude-adjusted Q_s=(1.08*sigma)*CFM*dT mismatch at z={alt_m:.1f} m (sigma={sigma:.4f}): "
                    f"claimed={c_qs:.0f} BTU/h vs exact={Q_s:.0f} BTU/h."
                ),
            })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {"p_atm_kPa": p_kpa, "sigma": sigma, "Q_s_btuh": Q_s, "Q_t_btuh": Q_t},
    }


def check_ashrae_coil_bf_shr_condensate(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 4: Cooling coil Bypass Factor consistency (BF_T vs BF_W), T_ADP bounds, SHR <= 1.0, & condensate."""
    errors: List[Dict[str, Any]] = []
    alt_m = float(spec.get("altitude_m", 0.0))
    _, sigma = ashrae_altitude_sigma(alt_m)
    cfm = float(spec["cfm"])
    T_in = float(spec["T_db_in_F"])
    T_out = float(spec["T_db_out_F"])
    T_adp = float(spec["T_adp_F"])
    W_in = float(spec["W_in_lb_lb"])
    W_out = float(spec["W_out_lb_lb"])
    W_adp = float(spec["W_adp_lb_lb"])
    dh = float(spec["dh_btu_lb"])

    if not (T_adp < T_out <= T_in):
        errors.append({
            "code": "WAVE94_ASHRAE_COIL_BF_SHR_CONDENSATE_FAIL",
            "detail": f"Physical coil temperature bound violated: require T_ADP ({T_adp}) < T_out ({T_out}) <= T_in ({T_in}).",
        })

    bf_T = (T_out - T_adp) / max(T_in - T_adp, 1e-9)
    bf_W = (W_out - W_adp) / max(W_in - W_adp, 1e-9)
    if abs(bf_T - bf_W) > float(spec.get("bf_tol", 0.08)):
        errors.append({
            "code": "WAVE94_ASHRAE_COIL_BF_SHR_CONDENSATE_FAIL",
            "detail": (
                f"Inconsistent cooling coil Bypass Factor: BF_T={bf_T:.3f} vs BF_W={bf_W:.3f} "
                "(sensible-only moisture line or broken ADP intersection)."
            ),
        })

    Q_s = (1.08 * sigma) * cfm * (T_in - T_out)
    Q_t = (4.5 * sigma) * cfm * dh
    shr = Q_s / max(Q_t, 1e-9)
    m_dot_da = 4.5 * sigma * cfm
    cond_lb_hr = m_dot_da * max(0.0, W_in - W_out)
    cond_gpm = cond_lb_hr / 500.4

    if spec.get("claimed_SHR") is not None:
        c_shr = float(spec["claimed_SHR"])
        if c_shr > 1.0 + 1e-6 or abs(c_shr - shr) > 0.05:
            errors.append({
                "code": "WAVE94_ASHRAE_COIL_BF_SHR_CONDENSATE_FAIL",
                "detail": f"Cooling coil SHR mismatch or >1.0: claimed={c_shr:.4f} vs exact={shr:.4f}.",
            })

    if spec.get("claimed_condensate_lb_hr") is not None:
        c_cond = float(spec["claimed_condensate_lb_hr"])
        if abs(c_cond - cond_lb_hr) / max(cond_lb_hr, 1e-9) > 0.05:
            errors.append({
                "code": "WAVE94_ASHRAE_COIL_BF_SHR_CONDENSATE_FAIL",
                "detail": (
                    f"Condensate mass flow mismatch: claimed={c_cond:.2f} lb/hr vs exact={cond_lb_hr:.2f} lb/hr "
                    f"({cond_gpm:.4f} GPM)."
                ),
            })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {"BF_T": bf_T, "BF_W": bf_W, "SHR": shr, "condensate_lb_hr": cond_lb_hr, "condensate_gpm": cond_gpm},
    }


# ---------------------------------------------------------------------------
# 5. Marginal-Gain Policy for Budgeted Self-Consistency (arXiv:2612.10487v1)
# ---------------------------------------------------------------------------

def marginal_gain_score(
    n: int,
    c1: int,
    c2: int,
    latest_is_leader: bool,
    p_bar: float,
    l_bar: float,
    mu_completion: float,
    theta: Tuple[float, float, float, float] = (0.08, -0.04, -0.10, -0.02),
) -> Tuple[float, float, float]:
    """Compute (pred_gain, C_hat, priority=pred_gain/C_hat) per arXiv:2612.10487v1 Eq. (7),(10),(12)."""
    f1 = n / 32.0
    f2 = (c1 - c2) / max(n, 1)
    f3 = 1.0 if latest_is_leader else 0.0
    pred_gain = theta[0] + theta[1] * f1 + theta[2] * f2 + theta[3] * f3
    c_hat = max(1.0, p_bar + (n * l_bar + 8.0 * mu_completion) / (n + 8.0))
    return pred_gain, c_hat, pred_gain / c_hat


def check_marginal_gain_scheduler(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 5: arXiv:2612.10487v1 3-feature marginal-gain argmax scheduler & n_min=4 / budget feasibility."""
    errors: List[Dict[str, Any]] = []
    queries: Sequence[Dict[str, Any]] = spec["queries"]
    rem_budget = float(spec["remaining_budget_tokens"])
    mu = float(spec.get("mu_completion", 500.0))
    theta = tuple(float(x) for x in spec.get("theta", (0.08, -0.04, -0.10, -0.02)))
    claimed_qid = spec.get("claimed_next_qid")

    under_probed = [q["qid"] for q in queries if int(q["n"]) < 4]
    if under_probed and claimed_qid not in under_probed:
        errors.append({
            "code": "WAVE94_MARGINAL_GAIN_SCHEDULER_FAIL",
            "detail": f"arXiv:2612.10487v1 requires n_min=4 probe answers before greedy allocation; under-probed={under_probed}.",
        })

    scored: List[Tuple[float, str, float, float]] = []
    feasible_qids = set()
    for q in queries:
        qid = str(q["qid"])
        n = int(q["n"])
        m_q = int(q.get("max_samples", 32))
        pg, c_hat, prio = marginal_gain_score(
            n=n, c1=int(q["c1"]), c2=int(q["c2"]),
            latest_is_leader=bool(q["latest_is_leader"]),
            p_bar=float(q["p_bar"]), l_bar=float(q["l_bar"]),
            mu_completion=mu, theta=theta,  # type: ignore[arg-type]
        )
        if n < m_q and c_hat <= rem_budget:
            feasible_qids.add(qid)
            scored.append((prio, qid, pg, c_hat))

    best_qid = max(scored, key=lambda t: t[0])[1] if scored else None
    if claimed_qid is not None and not under_probed:
        if str(claimed_qid) not in feasible_qids:
            errors.append({
                "code": "WAVE94_MARGINAL_GAIN_SCHEDULER_FAIL",
                "detail": f"Selected qid={claimed_qid!r} is infeasible (exceeds max_samples or remaining budget {rem_budget:.0f}).",
            })
        elif best_qid is not None and str(claimed_qid) != best_qid:
            errors.append({
                "code": "WAVE94_MARGINAL_GAIN_SCHEDULER_FAIL",
                "detail": (
                    f"Suboptimal marginal-gain allocation: selected {claimed_qid!r} instead of argmax {best_qid!r} "
                    f"(scores={[(q, round(p, 7)) for p, q, _, _ in scored]})."
                ),
            })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {"best_qid": best_qid, "feasible_count": len(feasible_qids)},
    }


# ---------------------------------------------------------------------------
# 6. buildingSMART IDS 1.0 6-State Deterministic Verifier Disposition Guard
# ---------------------------------------------------------------------------

VALID_IDS_DISPOSITIONS = {
    "schema_invalid",
    "unsupported_feature",
    "nonconforming",
    "conforming_pass",
    "evaluator_error",
    "indeterminate",
}


def check_ids_six_state_disposition(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 6: buildingSMART IDS 1.0 6-state disposition, digest binding, & OR-pattern semantics."""
    errors: List[Dict[str, Any]] = []
    disp = str(spec.get("disposition", "")).strip().lower()
    claimed_pass = bool(spec.get("claimed_pass", False))
    digest = str(spec.get("input_sha256", "")).strip()
    pattern_eval_mode = str(spec.get("multi_pattern_mode", "OR")).strip().upper()

    if disp not in VALID_IDS_DISPOSITIONS:
        errors.append({
            "code": "WAVE94_IDS_SIX_STATE_DISPOSITION_FAIL",
            "detail": f"Invalid verifier disposition {disp!r}; must be one of {sorted(VALID_IDS_DISPOSITIONS)}.",
        })
    elif claimed_pass and disp != "conforming_pass":
        errors.append({
            "code": "WAVE94_IDS_SIX_STATE_DISPOSITION_FAIL",
            "detail": (
                f"Silent pass coercion blocked: disposition={disp!r} cannot be coerced to pass=True "
                "(only 'conforming_pass' may pass)."
            ),
        })

    if len(digest) != 64 or any(c not in "0123456789abcdefABCDEF" for c in digest):
        errors.append({
            "code": "WAVE94_IDS_SIX_STATE_DISPOSITION_FAIL",
            "detail": "Verifier verdict lacks valid 64-hex SHA-256 input byte digest binding.",
        })

    if pattern_eval_mode != "OR":
        errors.append({
            "code": "WAVE94_IDS_SIX_STATE_DISPOSITION_FAIL",
            "detail": f"buildingSMART IDS 1.0 multiple <xs:pattern> elements must use logical OR (got {pattern_eval_mode!r}).",
        })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {"disposition": disp, "claimed_pass": claimed_pass, "pattern_mode": pattern_eval_mode},
    }


# ---------------------------------------------------------------------------
# Unified Wave 94 Orchestrator & Repair Hint Builder
# ---------------------------------------------------------------------------

def run_wave94_diaphragm_psychro_mgb_ids_guard(
    diaphragm_fpx_spec: Optional[Dict[str, Any]] = None,
    collector_chord_spec: Optional[Dict[str, Any]] = None,
    altitude_psychro_spec: Optional[Dict[str, Any]] = None,
    coil_bf_shr_spec: Optional[Dict[str, Any]] = None,
    mgb_scheduler_spec: Optional[Dict[str, Any]] = None,
    ids_disposition_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking: List[Dict[str, Any]] = []
    metrics: Dict[str, Any] = {}

    for key, fn, spec in [
        ("diaphragm_fpx", check_asce7_diaphragm_fpx_bounds, diaphragm_fpx_spec),
        ("collector_chord", check_asce7_collector_omega0_chord, collector_chord_spec),
        ("altitude_psychro", check_ashrae_altitude_density, altitude_psychro_spec),
        ("coil_bf_shr", check_ashrae_coil_bf_shr_condensate, coil_bf_shr_spec),
        ("mgb_scheduler", check_marginal_gain_scheduler, mgb_scheduler_spec),
        ("ids_disposition", check_ids_six_state_disposition, ids_disposition_spec),
    ]:
        if spec is not None:
            out = fn(spec)
            metrics[key] = out["metrics"]
            blocking.extend(out["blocking_errors"])

    return {"passed": len(blocking) == 0, "blocking_errors": blocking, "metrics": metrics}


def build_w94_diaphragm_psychro_mgb_ids_hint(findings: Sequence[Any]) -> str:
    txt = " ".join(str(f) for f in findings)
    hints: List[str] = []
    if any(k in txt for k in ("DIAPHRAGM", "COLLECTOR", "OMEGA0", "CHORD")):
        hints.append(
            "ASCE 7-22 §12.10: clamp F_px in [0.2, 0.4]*S_DS*I_e*w_px, ensure F_design >= F_x, apply Omega_0 "
            "to SDC C-F collectors with rho=1.0, and divide M_u & V_u by depth d parallel to load."
        )
    if any(k in txt for k in ("ALTITUDE_DENSITY", "COIL_BF", "SHR", "CONDENSATE")):
        hints.append(
            "ASHRAE Ch. 1 Altitude Psychro: scale 1.08/4.5/4840 by sigma=p_atm(z)/101.325, enforce BF_T==BF_W, "
            "T_ADP < T_out <= T_in, SHR <= 1.0, and compute condensate m_dot_w = 4.5*sigma*CFM*(W_in - W_out)."
        )
    if any(k in txt for k in ("MARGINAL_GAIN", "IDS_SIX_STATE")):
        hints.append(
            "Harness Control: probe n_min=4 then allocate by argmax(Delta_hat/C_hat) (arXiv:2612.10487v1); "
            "emit explicit 6-state IDS disposition bound to SHA-256 (never coerce unsupported/error to pass)."
        )
    return " | ".join(hints)


def run_wave94_selftest() -> Dict[str, Any]:
    sha = "a" * 64
    clean = run_wave94_diaphragm_psychro_mgb_ids_guard(
        diaphragm_fpx_spec={
            "S_DS": 1.0, "I_e": 1.0, "weights_kips": [1200.0, 1200.0, 1200.0, 400.0],
            "story_forces_kips": [34.48, 137.93, 310.34, 183.91], "level_idx": 0,
            "claimed_fpx_eq1210_kips": 240.0, "claimed_f_design_kips": 240.0,
        },
        collector_chord_spec={
            "F_px_kips": 240.0, "span_L_ft": 120.0, "depth_d_ft": 60.0, "Omega_0": 2.5,
            "drag_len_ft": 40.0, "sdc": "D", "claimed_T_u_kips": 60.0, "claimed_collector_kips": 200.0,
            "claimed_rho_in_omega0_combo": 1.0,
        },
        altitude_psychro_spec={
            "altitude_m": 1609.0, "cfm": 10000.0, "dT_F": 24.0, "dh_btu_lb": 9.40,
            "claimed_sigma": 0.8234, "claimed_Q_s_btuh": 213425.0, "claimed_Q_t_btuh": 348291.0,
        },
        coil_bf_shr_spec={
            "altitude_m": 1609.0, "cfm": 10000.0, "T_db_in_F": 80.0, "T_db_out_F": 56.0, "T_adp_F": 50.0,
            "W_in_lb_lb": 0.01332, "W_out_lb_lb": 0.01010, "W_adp_lb_lb": 0.00929, "dh_btu_lb": 9.40,
            "claimed_SHR": 0.6128, "claimed_condensate_lb_hr": 119.36,
        },
        mgb_scheduler_spec={
            "remaining_budget_tokens": 5000.0, "mu_completion": 500.0,
            "queries": [
                {"qid": "q_easy", "n": 4, "c1": 4, "c2": 0, "latest_is_leader": True, "p_bar": 300.0, "l_bar": 400.0},
                {"qid": "q_tied", "n": 4, "c1": 2, "c2": 2, "latest_is_leader": False, "p_bar": 300.0, "l_bar": 400.0},
            ],
            "claimed_next_qid": "q_tied",
        },
        ids_disposition_spec={
            "disposition": "conforming_pass", "claimed_pass": True,
            "input_sha256": sha, "multi_pattern_mode": "OR",
        },
    )
    assert clean["passed"], f"Clean Wave 94 failed: {clean['blocking_errors']}"

    sabotaged = run_wave94_diaphragm_psychro_mgb_ids_guard(
        diaphragm_fpx_spec={
            "S_DS": 1.0, "I_e": 1.0, "weights_kips": [1200.0, 1200.0, 1200.0, 400.0],
            "story_forces_kips": [34.48, 137.93, 310.34, 183.91], "level_idx": 0,
            "claimed_fpx_eq1210_kips": 200.0,  # omitted 0.2*S_DS*I_e*w_px floor (-16.67%)
        },
        collector_chord_spec={
            "F_px_kips": 240.0, "span_L_ft": 120.0, "depth_d_ft": 60.0, "Omega_0": 2.5,
            "drag_len_ft": 40.0, "sdc": "D", "claimed_T_u_kips": 30.0, "claimed_collector_kips": 80.0,
            "claimed_rho_in_omega0_combo": 1.3,
        },
        altitude_psychro_spec={
            "altitude_m": 1609.0, "cfm": 10000.0, "dT_F": 24.0, "dh_btu_lb": 9.40,
            "claimed_sigma": 1.000, "claimed_Q_t_btuh": 422992.0,  # sea-level trap (+21.45%)
        },
        coil_bf_shr_spec={
            "altitude_m": 1609.0, "cfm": 10000.0, "T_db_in_F": 80.0, "T_db_out_F": 56.0, "T_adp_F": 50.0,
            "W_in_lb_lb": 0.01332, "W_out_lb_lb": 0.01332, "W_adp_lb_lb": 0.00929, "dh_btu_lb": 9.40,
            "claimed_SHR": 1.000, "claimed_condensate_lb_hr": 0.0,
        },
        mgb_scheduler_spec={
            "remaining_budget_tokens": 5000.0, "mu_completion": 500.0,
            "queries": [
                {"qid": "q_easy", "n": 4, "c1": 4, "c2": 0, "latest_is_leader": True, "p_bar": 300.0, "l_bar": 400.0},
                {"qid": "q_tied", "n": 4, "c1": 2, "c2": 2, "latest_is_leader": False, "p_bar": 300.0, "l_bar": 400.0},
            ],
            "claimed_next_qid": "q_easy",  # wastes tokens on unanimous query
        },
        ids_disposition_spec={
            "disposition": "unsupported_feature", "claimed_pass": True,
            "input_sha256": "bad", "multi_pattern_mode": "AND",
        },
    )
    codes = {e["code"] for e in sabotaged["blocking_errors"]}
    expected = {
        "WAVE94_ASCE7_DIAPHRAGM_FPX_BOUNDS_FAIL",
        "WAVE94_ASCE7_COLLECTOR_OMEGA0_CHORD_FAIL",
        "WAVE94_ASHRAE_ALTITUDE_DENSITY_FAIL",
        "WAVE94_ASHRAE_COIL_BF_SHR_CONDENSATE_FAIL",
        "WAVE94_MARGINAL_GAIN_SCHEDULER_FAIL",
        "WAVE94_IDS_SIX_STATE_DISPOSITION_FAIL",
    }
    assert expected <= codes, f"Missing sabotaged Wave 94 codes: {expected - codes}"
    return {
        "ok": True,
        "clean_passed": clean["passed"],
        "sabotaged_caught": len(codes),
        "expected_codes": sorted(expected),
    }


if __name__ == "__main__":
    print(run_wave94_selftest())
