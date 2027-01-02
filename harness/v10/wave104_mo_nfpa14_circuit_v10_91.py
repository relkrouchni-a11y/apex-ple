"""
APEX-HERMES v10.91 (Wave 104) — Out-of-the-Box Deterministic Guards:
  Axis A: Seismic Retaining Wall Engineering — Mononobe-Okabe & AASHTO LRFD §11.6.5 / Appendix A11
          - Exact K_AE, theta = arctan(k_h / (1 - k_v)), physical breakdown guard (phi - i < theta)
          - Seed & Whitman 0.6*H dynamic line of action, AASHTO non-concurrence (Case 1 / Case 2), k_v weight-side consistency
  Axis B: Fire Protection Standpipe Hydraulics — NFPA 14 (2019/2024) Class I & Hazen-Williams
          - Exact Sch 40 IDs (4.026 / 6.065 in), wet/dry C-values (120/100), p_f = 4.52*Q^1.85/(C^1.85*d^4.87)
          - Class I 100 psi residual, 500+250 gpm caps (1000/1250 gpm), 0.433*h elevation head, 175 psi PRV trigger
  Axis C: Circuit — Counterfactual Influence Routing for Budgeted Reasoning (arXiv:2612.21581v1, Dec 2026)
          - Eq. 3/4 counterfactual JS influence routing + Prop. 1 Hoeffding probe-sufficiency bound
          - Eq. 5/6 capped intervention-family vote (Prop. 2 bounded multiplicity) + Empirical Bernstein stopping LCB

100% Python stdlib — zero external dependencies.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# Axis A: Mononobe-Okabe & AASHTO LRFD §11.6.5 Seismic Retaining Walls
# ---------------------------------------------------------------------------

def _coulomb_ka(phi_deg: float, delta_deg: float, beta_w_deg: float, i_deg: float) -> float:
    """Static Coulomb active earth pressure coefficient K_A (theta = 0)."""
    phi = math.radians(phi_deg)
    delta = math.radians(delta_deg)
    bw = math.radians(beta_w_deg)
    inc = math.radians(i_deg)
    num = math.cos(phi - bw) ** 2
    rad = (math.sin(phi + delta) * math.sin(phi - inc)) / (math.cos(delta + bw) * math.cos(inc - bw))
    if rad < 0.0:
        raise ValueError("Invalid static Coulomb geometry: negative radicand.")
    den = (math.cos(bw) ** 2) * math.cos(delta + bw) * ((1.0 + math.sqrt(rad)) ** 2)
    return num / den


def verify_mononobe_okabe_kae(
    phi_deg: float,
    delta_deg: float,
    beta_w_deg: float,
    i_deg: float,
    gamma_kN_m3: float,
    H_m: float,
    k_h: float,
    k_v: float = 0.0,
    claimed_K_AE: Optional[float] = None,
    claimed_P_AE_kN_m: Optional[float] = None,
    claimed_valid: Optional[bool] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """
    Verify Mononobe-Okabe seismic active earth pressure coefficient K_AE and total thrust P_AE:
      theta = arctan(k_h / (1 - k_v))
      Breakdown if phi - i < theta (slope instability) or delta + beta_w + theta >= 90 deg.
      P_AE = 0.5 * gamma * H^2 * (1 - k_v) * K_AE
    """
    errors: List[str] = []
    if 1.0 - k_v <= 0.0:
        errors.append(f"Invalid vertical seismic coefficient k_v={k_v}: requires 1 - k_v > 0.")
        return {"pass": False, "valid": False, "errors": errors}

    theta_rad = math.atan(k_h / (1.0 - k_v))
    theta_deg = math.degrees(theta_rad)
    margin_deg = phi_deg - i_deg - theta_deg
    denom_angle_deg = delta_deg + beta_w_deg + theta_deg

    is_valid = (margin_deg >= 0.0) and (denom_angle_deg < 90.0)
    if not is_valid:
        if claimed_valid is True or claimed_K_AE is not None:
            errors.append(
                f"Mononobe-Okabe BREAKDOWN violated: phi-i-theta={margin_deg:.2f} deg, "
                f"delta+beta_w+theta={denom_angle_deg:.2f} deg — no real planar active wedge exists "
                "(do not clamp radicand to 0 or take abs)"
            )
        return {
            "pass": len(errors) == 0,
            "valid": False,
            "theta_deg": round(theta_deg, 4),
            "margin_deg": round(margin_deg, 4),
            "K_AE": None,
            "P_AE_kN_m": None,
            "errors": errors,
        }

    phi = math.radians(phi_deg)
    delta = math.radians(delta_deg)
    bw = math.radians(beta_w_deg)
    inc = math.radians(i_deg)

    num = math.cos(phi - theta_rad - bw) ** 2
    rad = (math.sin(phi + delta) * math.sin(phi - theta_rad - inc)) / (
        math.cos(delta + bw + theta_rad) * math.cos(inc - bw)
    )
    den = (
        math.cos(theta_rad)
        * (math.cos(bw) ** 2)
        * math.cos(delta + bw + theta_rad)
        * ((1.0 + math.sqrt(rad)) ** 2)
    )
    K_AE = num / den
    K_A = _coulomb_ka(phi_deg, delta_deg, beta_w_deg, i_deg)
    P_A = 0.5 * gamma_kN_m3 * (H_m ** 2) * K_A
    P_AE = 0.5 * gamma_kN_m3 * (H_m ** 2) * (1.0 - k_v) * K_AE
    delta_P_AE = P_AE - P_A

    if claimed_valid is False:
        errors.append("Claimed Mononobe-Okabe invalid, but geometry is valid.")
    if claimed_K_AE is not None and abs(claimed_K_AE - K_AE) > max(1e-4, tol_rel * K_AE):
        errors.append(
            f"K_AE mismatch: claimed {claimed_K_AE:.4f} vs true {K_AE:.4f} "
            f"(static K_A={K_A:.4f}, theta={theta_deg:.2f} deg)"
        )
    if claimed_P_AE_kN_m is not None and abs(claimed_P_AE_kN_m - P_AE) > max(1e-3, tol_rel * P_AE):
        errors.append(
            f"P_AE mismatch: claimed {claimed_P_AE_kN_m:.2f} vs true {P_AE:.2f} kN/m "
            f"(static P_A={P_A:.2f} kN/m; do not substitute static K_A)"
        )

    return {
        "pass": len(errors) == 0,
        "valid": True,
        "theta_deg": round(theta_deg, 4),
        "margin_deg": round(margin_deg, 4),
        "K_A": round(K_A, 6),
        "K_AE": round(K_AE, 6),
        "P_A_kN_m": round(P_A, 4),
        "P_AE_kN_m": round(P_AE, 4),
        "delta_P_AE_kN_m": round(delta_P_AE, 4),
        "errors": errors,
    }


def verify_retaining_wall_seismic_stability(
    H_m: float,
    B_m: float,
    W_wall_kN_m: float,
    x_w_m: float,
    y_cg_m: float,
    phi_base_deg: float,
    delta_deg: float,
    P_A_kN_m: float,
    P_AE_kN_m: float,
    k_h: float,
    k_v: float = 0.0,
    non_concurrence_case: int = 1,
    claimed_Mo_kN_m: Optional[float] = None,
    claimed_FS_slide: Optional[float] = None,
    claimed_e_m: Optional[float] = None,
    tol_rel: float = 0.03,
) -> Dict[str, Any]:
    """
    Verify seismic retaining wall stability under Seed & Whitman (0.6*H dynamic line of action),
    AASHTO LRFD non-concurrence (Case 1: 100% dP_AE + 50% P_IR; Case 2: 50% dP_AE + 100% P_IR),
    and consistent (1 - k_v) reduction on wall weight W_wall for sliding resistance.
    """
    errors: List[str] = []
    if non_concurrence_case not in (1, 2):
        raise ValueError("non_concurrence_case must be 1 or 2.")

    dP_AE = max(0.0, P_AE_kN_m - P_A_kN_m)
    P_IR = k_h * W_wall_kN_m
    if non_concurrence_case == 1:
        f_dp, f_pir = 1.0, 0.5
    else:
        f_dp, f_pir = 0.5, 1.0

    cos_d = math.cos(math.radians(delta_deg))
    sin_d = math.sin(math.radians(delta_deg))

    P_stat_h = P_A_kN_m * cos_d
    dP_eff_h = (f_dp * dP_AE) * cos_d
    P_IR_eff = f_pir * P_IR
    H_dem = P_stat_h + dP_eff_h + P_IR_eff

    # Consistent vertical load: (1 - k_v) applies to wall self-weight too!
    P_tot_v = (P_A_kN_m + f_dp * dP_AE) * sin_d
    V_eff = W_wall_kN_m * (1.0 - k_v) + P_tot_v
    R_slide = V_eff * math.tan(math.radians(phi_base_deg))
    FS_slide = R_slide / H_dem if H_dem > 0 else float("inf")

    # Overturning moment about toe: P_A at H/3, dP_AE at 0.6*H (Seed & Whitman), P_IR at y_cg
    M_o = P_stat_h * (H_m / 3.0) + dP_eff_h * (0.6 * H_m) + P_IR_eff * y_cg_m
    M_r = W_wall_kN_m * (1.0 - k_v) * x_w_m + P_tot_v * B_m
    e_m = 0.5 * B_m - (M_r - M_o) / V_eff if V_eff > 0 else float("inf")
    ecc_ok = abs(e_m) <= (B_m / 3.0) + 1e-6

    if claimed_Mo_kN_m is not None and abs(claimed_Mo_kN_m - M_o) > max(1e-3, tol_rel * M_o):
        errors.append(
            f"Seismic overturning moment M_o mismatch: claimed {claimed_Mo_kN_m:.2f} vs true {M_o:.2f} kN*m/m "
            "(dynamic increment dP_AE must act at 0.6*H per Seed & Whitman, not H/3)"
        )
    if claimed_FS_slide is not None and abs(claimed_FS_slide - FS_slide) > max(1e-3, tol_rel * FS_slide):
        errors.append(
            f"Sliding FS mismatch: claimed {claimed_FS_slide:.3f} vs true {FS_slide:.3f} "
            f"(ensure consistent (1 - k_v)={1.0 - k_v:.2f} factor on W_wall and Case {non_concurrence_case} non-concurrence)"
        )
    if claimed_e_m is not None and abs(claimed_e_m - e_m) > max(0.01, tol_rel * max(0.1, abs(e_m))):
        errors.append(f"Resultant eccentricity mismatch: claimed {claimed_e_m:.3f} vs true {e_m:.3f} m")

    return {
        "pass": len(errors) == 0,
        "H_dem_kN_m": round(H_dem, 4),
        "V_eff_kN_m": round(V_eff, 4),
        "R_slide_kN_m": round(R_slide, 4),
        "FS_slide": round(FS_slide, 4),
        "M_o_kN_m": round(M_o, 4),
        "M_r_kN_m": round(M_r, 4),
        "e_m": round(e_m, 4),
        "ecc_ok": ecc_ok,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Axis B: NFPA 14 (2019/2024) Class I Standpipe Hydraulics & Hazen-Williams
# ---------------------------------------------------------------------------

_SCH40_STEEL_ID_IN: Dict[str, float] = {
    "2.5": 2.469,
    "3": 3.068,
    "4": 4.026,
    "6": 6.065,
    "8": 7.981,
}


def verify_nfpa14_hazen_williams_friction(
    nps_in: str,
    flow_gpm: float,
    length_eq_ft: float,
    system_type: str = "wet",
    claimed_C: Optional[float] = None,
    claimed_d_in: Optional[float] = None,
    claimed_pf_total_psi: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """
    Verify NFPA 14 / NFPA 13 Hazen-Williams friction loss for Schedule 40 steel standpipes:
      p_f = 4.52 * Q^1.85 / (C^1.85 * d^4.87)  [psi/ft]
      C = 120 (wet steel) or 100 (dry steel); d = exact ASME B36.10M Sch 40 ID.
    """
    errors: List[str] = []
    nps_key = str(nps_in).strip().replace('"', "").replace("-in", "")
    if nps_key not in _SCH40_STEEL_ID_IN:
        raise ValueError(f"Unsupported NPS '{nps_in}'. Use one of {sorted(_SCH40_STEEL_ID_IN)}.")

    d_true = _SCH40_STEEL_ID_IN[nps_key]
    sys_key = system_type.strip().lower()
    if sys_key == "wet":
        C_true = 120.0
    elif sys_key == "dry":
        C_true = 100.0
    else:
        raise ValueError("system_type must be 'wet' or 'dry'.")

    pf_per_ft = (4.52 * (flow_gpm ** 1.85)) / ((C_true ** 1.85) * (d_true ** 4.87))
    pf_total = pf_per_ft * length_eq_ft

    if claimed_C is not None and abs(claimed_C - C_true) > 1e-6:
        errors.append(
            f"NFPA 14 Hazen-Williams C-value error: claimed C={claimed_C} vs required C={C_true} for {sys_key} steel pipe"
        )
    if claimed_d_in is not None and abs(claimed_d_in - d_true) > 0.005:
        errors.append(
            f"Schedule 40 ID error for {nps_key}-in pipe: claimed d={claimed_d_in:.3f} vs exact ID={d_true:.3f} in "
            "(do not use nominal pipe size)"
        )
    if claimed_pf_total_psi is not None and abs(claimed_pf_total_psi - pf_total) > max(0.05, tol_rel * pf_total):
        errors.append(
            f"Hazen-Williams friction loss mismatch: claimed {claimed_pf_total_psi:.2f} vs true {pf_total:.2f} psi "
            f"(check d^4.87 exponent, exact ID={d_true:.3f} in, C={C_true:.0f})"
        )

    return {
        "pass": len(errors) == 0,
        "d_in": d_true,
        "C_value": C_true,
        "pf_per_ft_psi": round(pf_per_ft, 6),
        "pf_total_psi": round(pf_total, 4),
        "errors": errors,
    }


def verify_nfpa14_standpipe_pressure_prv(
    n_standpipes: int,
    fully_sprinklered: bool,
    elevation_ft: float,
    friction_loss_psi: float,
    pump_churn_factor: float = 1.20,
    claimed_flow_gpm: Optional[float] = None,
    claimed_base_pressure_psi: Optional[float] = None,
    claimed_prv_required: Optional[bool] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """
    Verify NFPA 14 Class I standpipe hydraulic demand & 175 psi PRV trigger:
      - Flow: 500 + 250*(n - 1), capped at 1000 gpm (fully sprinklered) or 1250 gpm (nonsprinklered)
      - Base pressure: 100 psi (Class I residual) + 0.433 * h_ft + friction_loss_psi
      - PRV required at lower-floor hose connections whenever base or churn static pressure > 175 psi.
    """
    errors: List[str] = []
    if n_standpipes < 1:
        raise ValueError("n_standpipes must be >= 1.")

    cap_gpm = 1000.0 if fully_sprinklered else 1250.0
    req_flow_gpm = min(cap_gpm, 500.0 + 250.0 * (n_standpipes - 1))

    p_elev = 0.433 * elevation_ft
    p_base_req = 100.0 + p_elev + friction_loss_psi
    p_base_churn = p_base_req * pump_churn_factor

    prv_req_rated = p_base_req > 175.0 + 1e-6
    prv_req_churn = p_base_churn > 175.0 + 1e-6
    prv_required = prv_req_rated or prv_req_churn
    max_prv_elev_ft = max(0.0, (p_base_churn - 175.0) / 0.433) if prv_required else 0.0

    if claimed_flow_gpm is not None and abs(claimed_flow_gpm - req_flow_gpm) > 1e-3:
        errors.append(
            f"NFPA 14 Class I flow mismatch: claimed {claimed_flow_gpm:.1f} vs required {req_flow_gpm:.1f} gpm "
            f"(n={n_standpipes}, cap={cap_gpm:.0f} gpm)"
        )
    if claimed_base_pressure_psi is not None and abs(claimed_base_pressure_psi - p_base_req) > max(0.5, tol_rel * p_base_req):
        errors.append(
            f"Standpipe base pressure mismatch: claimed {claimed_base_pressure_psi:.2f} vs true {p_base_req:.2f} psi "
            f"(100 psi Class I residual + {p_elev:.2f} psi elevation + {friction_loss_psi:.2f} psi friction)"
        )
    if claimed_prv_required is not None and bool(claimed_prv_required) != prv_required:
        errors.append(
            f"NFPA 14 175 psi PRV trigger mismatch: claimed_prv_required={claimed_prv_required} vs true={prv_required} "
            f"(P_base={p_base_req:.2f} psi, P_churn={p_base_churn:.2f} psi > 175 psi up to h={max_prv_elev_ft:.1f} ft)"
        )

    return {
        "pass": len(errors) == 0,
        "req_flow_gpm": req_flow_gpm,
        "p_elev_psi": round(p_elev, 4),
        "p_base_req_psi": round(p_base_req, 4),
        "p_base_churn_psi": round(p_base_churn, 4),
        "prv_required": prv_required,
        "max_prv_elev_ft": round(max_prv_elev_ft, 2),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Axis C: Circuit Counterfactual Influence Routing (arXiv:2612.21581v1)
# ---------------------------------------------------------------------------

def _js_divergence_smoothed(p_map: Dict[str, float], q_map: Dict[str, float], eps: float = 1e-4) -> float:
    """Jensen-Shannon divergence (natural log) with additive smoothing eps."""
    keys = set(p_map.keys()) | set(q_map.keys())
    p_raw = {k: p_map.get(k, 0.0) + eps for k in keys}
    q_raw = {k: q_map.get(k, 0.0) + eps for k in keys}
    sp = sum(p_raw.values())
    sq = sum(q_raw.values())
    js = 0.0
    for k in keys:
        pk = p_raw[k] / sp
        qk = q_raw[k] / sq
        mk = 0.5 * (pk + qk)
        js += 0.5 * (pk * math.log(pk / mk) + qk * math.log(qk / mk))
    return js


def verify_circuit_counterfactual_routing(
    steps: Sequence[Dict[str, Any]],
    M_max_checkpoints: int = 12,
    K_interventions: int = 4,
    R_probes: int = 2,
    lam: float = 0.25,
    beta: float = 0.10,
    tau: float = 0.30,
    eta: float = 1e-4,
    eps: float = 1e-4,
    delta: float = 0.05,
    T_total_steps: int = 20,
    delta_gap: float = 0.60,
    claimed_top_step_id: Optional[str] = None,
    claimed_formal_certificate: Optional[bool] = None,
) -> Dict[str, Any]:
    """
    Verify Circuit (arXiv:2612.21581v1) Eq. 3 counterfactual influence score, Eq. 4 residual budget routing,
    and Proposition 1 Hoeffding probe-sufficiency bound n >= (2 / Delta^2) * log(2*T / delta).
    Each entry in `steps` has: {"id": str, "q0": Dict[str, float], "q1_list": List[Dict[str, float]]}.
    """
    errors: List[str] = []
    bonus = beta * math.sqrt(math.log(2.0 * M_max_checkpoints / delta) / (2.0 * K_interventions * R_probes))

    scores: Dict[str, float] = {}
    raw_weights: Dict[str, float] = {}
    for st in steps:
        sid = str(st["id"])
        q0 = st["q0"]
        q1_list = st["q1_list"]
        js_vals = [_js_divergence_smoothed(q0, q1, eps=eps) for q1 in q1_list]
        mean_js = sum(js_vals) / len(js_vals)
        var_js = sum((v - mean_js) ** 2 for v in js_vals) / len(js_vals)
        I_hat = mean_js + lam * var_js + bonus
        u_t = 1.0 - max(q0.values())
        scores[sid] = I_hat
        raw_weights[sid] = math.exp(I_hat / tau) * math.sqrt(max(0.0, u_t) + eta)

    w_sum = sum(raw_weights.values())
    budget_shares = {sid: (w / w_sum if w_sum > 0 else 0.0) for sid, w in raw_weights.items()}
    best_step = max(budget_shares.items(), key=lambda kv: kv[1])[0]

    n_used = K_interventions * R_probes
    n_min_formal = math.ceil((2.0 / (delta_gap ** 2)) * math.log(2.0 * T_total_steps / delta))
    formal_cert_ok = n_used >= n_min_formal

    if claimed_top_step_id is not None and claimed_top_step_id != best_step:
        errors.append(
            f"Circuit counterfactual routing mismatch: claimed top step '{claimed_top_step_id}' "
            f"vs true pivotal step '{best_step}' (shares={ {k: round(v, 4) for k, v in budget_shares.items()} })"
        )
    if claimed_formal_certificate is True and not formal_cert_ok:
        errors.append(
            f"Proposition 1 under-probing trap: n_used={n_used} < n_min={n_min_formal} probes/step "
            f"(T={T_total_steps}, Delta={delta_gap}, delta={delta}); cannot claim formal Hoeffding guarantee"
        )

    return {
        "pass": len(errors) == 0,
        "I_hat": {k: round(v, 5) for k, v in scores.items()},
        "budget_shares": {k: round(v, 5) for k, v in budget_shares.items()},
        "top_step_id": best_step,
        "n_used": n_used,
        "n_min_formal": n_min_formal,
        "formal_cert_ok": formal_cert_ok,
        "errors": errors,
    }


def verify_circuit_family_aggregation_and_bernstein_stop(
    families: Sequence[Dict[str, Any]],
    kappa: float = 2.0,
    alpha: float = 0.05,
    theta_stop: float = 0.90,
    claimed_winner: Optional[str] = None,
    claimed_stop: Optional[bool] = None,
) -> Dict[str, Any]:
    """
    Verify Circuit (arXiv:2612.21581v1) Eq. 5 capped intervention-family vote, Prop. 2 multiplicity bound,
    and Eq. 6 Empirical Bernstein stopping lower confidence bound:
      omega_f = min(1, sqrt(n_f) / kappa)
      L(y_hat) = X_bar - sqrt(2 * V_hat * log(3/alpha) / F) - 3 * log(3/alpha) / F >= theta_stop
    Each family dict: {"id": str, "votes": Dict[str, int]} (answer -> leaf count in family).
    """
    errors: List[str] = []
    if not families:
        raise ValueError("families must be non-empty.")

    answers = sorted({ans for fam in families for ans in fam["votes"].keys()})
    fam_weights: List[float] = []
    fam_dists: List[Dict[str, float]] = []

    for fam in families:
        n_f = sum(fam["votes"].values())
        if n_f <= 0:
            continue
        w_f = min(1.0, math.sqrt(n_f) / kappa)
        fam_weights.append(w_f)
        fam_dists.append({a: fam["votes"].get(a, 0) / n_f for a in answers})

    F = len(fam_weights)
    w_tot = sum(fam_weights)
    Q_bar = {
        a: sum(w * d[a] for w, d in zip(fam_weights, fam_dists)) / w_tot
        for a in answers
    }
    winner = max(Q_bar.items(), key=lambda kv: kv[1])[0]

    # Eq. 6 Empirical Bernstein LCB across F families for leading answer `winner`
    xs = [d[winner] for d in fam_dists]
    x_bar = sum(xs) / F
    v_hat = sum((x - x_bar) ** 2 for x in xs) / F
    log_term = math.log(3.0 / alpha)
    lcb = x_bar - math.sqrt(2.0 * v_hat * log_term / F) - (3.0 * log_term / F)
    true_stop = lcb >= theta_stop

    # Prop. 2 worst-case single-family drift bound 1 / (1 + W_min)
    max_drift_bound = max(1.0 / (1.0 + (w_tot - w)) for w in fam_weights)

    if claimed_winner is not None and claimed_winner != winner:
        errors.append(
            f"Capped family vote mismatch: claimed winner '{claimed_winner}' vs protected winner '{winner}' "
            f"(Q_bar={ {k: round(v, 4) for k, v in Q_bar.items()} }; unweighted majority hijacked by leaf duplication)"
        )
    if claimed_stop is not None and bool(claimed_stop) != true_stop:
        errors.append(
            f"Empirical Bernstein stopping mismatch: claimed_stop={claimed_stop} vs true_stop={true_stop} "
            f"(L({winner})={lcb:.4f}, threshold={theta_stop:.2f}, F={F})"
        )

    return {
        "pass": len(errors) == 0,
        "Q_bar": {k: round(v, 5) for k, v in Q_bar.items()},
        "winner": winner,
        "F": F,
        "lcb": round(lcb, 5),
        "true_stop": true_stop,
        "max_drift_bound": round(max_drift_bound, 5),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Repair Hint Builder & Deterministic Selftest
# ---------------------------------------------------------------------------

def build_w104_mo_nfpa14_circuit_hint(findings: Any) -> str:
    """Compact repair hint injected into serve.py post-run gatekeeper prompt."""
    return (
        "W104_MO_NFPA14_CIRCUIT: "
        "(1) Mononobe-Okabe seismic K_AE requires theta=atan(k_h/(1-k_v)), explicit breakdown check phi-i<theta (never clamp radicand), "
        "Seed & Whitman 0.6*H for dP_AE, AASHTO non-concurrence Cases 1/2, and consistent (1-k_v) on W_wall; "
        "(2) NFPA 14 Class I standpipes require 100 psi residual, 500+250 gpm (cap 1000/1250), exact Sch 40 IDs (4.026/6.065 in), "
        "C=120 wet / 100 dry in p_f=4.52*Q^1.85/(C^1.85*d^4.87), 0.433*h elevation, and PRVs whenever base/churn > 175 psi; "
        "(3) Circuit (arXiv:2612.21581v1) routes via JS counterfactual influence, caps family weights omega_f=min(1,sqrt(n_f)/kappa), and enforces Empirical Bernstein LCB>=theta."
    )


def run_wave104_selftest() -> Dict[str, Any]:
    """Run all 12 deterministic pass + sabotage checks for Wave 104 (v10.91)."""
    checks: Dict[str, bool] = {}

    # 1. Mononobe-Okabe K_AE clean benchmark vs phi-i<theta breakdown trap
    r1_ok = verify_mononobe_okabe_kae(
        phi_deg=35.0, delta_deg=17.5, beta_w_deg=0.0, i_deg=0.0,
        gamma_kN_m3=18.0, H_m=6.0, k_h=0.20, k_v=0.0,
        claimed_K_AE=0.3797, claimed_P_AE_kN_m=123.04, claimed_valid=True,
    )
    r1_trap = verify_mononobe_okabe_kae(
        phi_deg=32.0, delta_deg=16.0, beta_w_deg=0.0, i_deg=15.0,
        gamma_kN_m3=18.0, H_m=6.0, k_h=0.35, k_v=0.0,
        claimed_K_AE=0.8663, claimed_valid=True,
    )
    checks["mo_kae_clean"] = r1_ok["pass"] and r1_ok["valid"]
    checks["mo_breakdown_trap_caught"] = not r1_trap["pass"]

    # 2. Retaining wall seismic stability: Case 1 clean vs H/3 overturning + partial k_v trap
    r2_ok = verify_retaining_wall_seismic_stability(
        H_m=6.0, B_m=4.0, W_wall_kN_m=450.0, x_w_m=2.0, y_cg_m=2.4,
        phi_base_deg=30.0, delta_deg=17.5, P_A_kN_m=79.74, P_AE_kN_m=123.04,
        k_h=0.20, k_v=0.0, non_concurrence_case=1,
        claimed_Mo_kN_m=408.75, claimed_FS_slide=1.732, claimed_e_m=0.687,
    )
    r2_trap = verify_retaining_wall_seismic_stability(
        H_m=6.0, B_m=4.0, W_wall_kN_m=450.0, x_w_m=2.0, y_cg_m=2.4,
        phi_base_deg=30.0, delta_deg=17.5, P_A_kN_m=79.74, P_AE_kN_m=123.04,
        k_h=0.20, k_v=0.15, non_concurrence_case=1,
        claimed_Mo_kN_m=342.69, claimed_FS_slide=1.732,
    )
    checks["mo_stability_clean"] = r2_ok["pass"]
    checks["mo_stability_trap_caught"] = not r2_trap["pass"]

    # 3. NFPA 14 Hazen-Williams: 4-in Sch 40 wet clean vs dry C=120 / nominal ID / d^4 trap
    r3_ok = verify_nfpa14_hazen_williams_friction(
        nps_in="4", flow_gpm=500.0, length_eq_ft=120.0, system_type="wet",
        claimed_C=120.0, claimed_d_in=4.026, claimed_pf_total_psi=8.61,
    )
    r3_trap = verify_nfpa14_hazen_williams_friction(
        nps_in="4", flow_gpm=500.0, length_eq_ft=120.0, system_type="dry",
        claimed_C=120.0, claimed_d_in=4.000, claimed_pf_total_psi=28.94,
    )
    checks["nfpa14_hw_clean"] = r3_ok["pass"]
    checks["nfpa14_hw_trap_caught"] = not r3_trap["pass"]

    # 4. NFPA 14 Class I pressure & PRV: 20-story clean vs missing elevation & missed 175 psi PRV trap
    r4_ok = verify_nfpa14_standpipe_pressure_prv(
        n_standpipes=3, fully_sprinklered=True, elevation_ft=240.0, friction_loss_psi=9.85,
        claimed_flow_gpm=1000.0, claimed_base_pressure_psi=213.77, claimed_prv_required=True,
    )
    r4_trap = verify_nfpa14_standpipe_pressure_prv(
        n_standpipes=3, fully_sprinklered=True, elevation_ft=240.0, friction_loss_psi=9.85,
        claimed_flow_gpm=1000.0, claimed_base_pressure_psi=109.85, claimed_prv_required=False,
    )
    checks["nfpa14_prv_clean"] = r4_ok["pass"]
    checks["nfpa14_prv_trap_caught"] = not r4_trap["pass"]

    # 5. Circuit counterfactual routing (arXiv:2612.21581v1): pivotal step4 vs distractor step3 + under-probing trap
    steps = [
        {
            "id": "step3",
            "q0": {"A": 0.90, "B": 0.10},
            "q1_list": [{"A": 0.88, "B": 0.12}, {"A": 0.92, "B": 0.08}, {"A": 0.89, "B": 0.11}, {"A": 0.91, "B": 0.09}],
        },
        {
            "id": "step4",
            "q0": {"A": 0.85, "B": 0.15},
            "q1_list": [{"A": 0.10, "B": 0.90}, {"A": 0.25, "B": 0.75}, {"A": 0.50, "B": 0.50}, {"A": 0.15, "B": 0.85}],
        },
    ]
    r5_ok = verify_circuit_counterfactual_routing(
        steps=steps, claimed_top_step_id="step4", claimed_formal_certificate=False,
    )
    r5_trap = verify_circuit_counterfactual_routing(
        steps=steps, claimed_top_step_id="step3", claimed_formal_certificate=True,
    )
    checks["circuit_routing_clean"] = r5_ok["pass"] and r5_ok["top_step_id"] == "step4"
    checks["circuit_routing_trap_caught"] = not r5_trap["pass"]

    # 6. Circuit family aggregation & Empirical Bernstein stopping: m=100 duplication attack & premature stop
    fams = [
        {"id": "f1", "votes": {"A": 100}},
        {"id": "f2", "votes": {"B": 2}},
        {"id": "f3", "votes": {"B": 2}},
    ]
    r6_ok = verify_circuit_family_aggregation_and_bernstein_stop(
        families=fams, kappa=2.0, alpha=0.05, theta_stop=0.90,
        claimed_winner="B", claimed_stop=False,
    )
    r6_trap = verify_circuit_family_aggregation_and_bernstein_stop(
        families=fams, kappa=2.0, alpha=0.05, theta_stop=0.90,
        claimed_winner="A", claimed_stop=True,
    )
    checks["circuit_family_clean"] = r6_ok["pass"] and r6_ok["winner"] == "B" and (not r6_ok["true_stop"])
    checks["circuit_family_trap_caught"] = not r6_trap["pass"]

    passed = sum(1 for v in checks.values() if v)
    total = len(checks)
    return {
        "wave": 104,
        "version": "v10.91",
        "passed": passed == total,
        "score": f"{passed}/{total}",
        "checks": checks,
    }


if __name__ == "__main__":
    res = run_wave104_selftest()
    print(f"WAVE104_SELFTEST: passed={res['passed']} score={res['score']}")
    if not res["passed"]:
        for k, v in res["checks"].items():
            if not v:
                print(f"  FAILED: {k}")
        raise SystemExit(1)
