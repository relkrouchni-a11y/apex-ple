"""APEX-HERMES v10.122 — Wave 135 Deterministic Engineering & Verification Guards.

Pure-Python stdlib guards (zero external dependencies) covering:
1. ASME BPVC Section VIII Div. 1 Mandatory Appendix 2 — Bolted Flange
   Connections (Table 2-5.2 effective gasket seating width b, reaction
   diameter G, 2-5(c) bolt loads W_m1 = H + H_p and W_m2, 2-5(d) required
   bolt root area A_m with S_b/S_a, and 2-5(e) seating design load W).
2. ASHRAE Standard 62.1-2022 §6.2 — Multiple-Zone Recirculating Ventilation
   Rate Procedure (V_bz, V_oz with E_z=0.8 heating vs 1.0 cooling, Z_pz at
   V_pz_min, diversity D on people term only for V_ou, Simplified vs Normative
   Appendix A E_v = 1 + X_s - Z_pz_max, and V_ot = V_ou / E_v).
3. LLMs as a Jury (arXiv:2607.10139v4, Ning Liu, Dec 2026) — Beta-Binomial
   Shared-Error Floor & Conditional Silent-Wrong Ceiling (Eq. 1) and
   Consensus Accuracy + M=2->M Agreement-Gated Cascade Gate (Eq. 2, App. K).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence


# ---------------------------------------------------------------------------
# 1. ASME VIII-1 Mandatory Appendix 2 — Effective Gasket Width b & Diameter G
# ---------------------------------------------------------------------------
def guard_asme_app2_gasket_geometry(
    G_od_in: float,
    N_in: float,
    *,
    gasket_type: str = "ring_rf",
    ring_width_w_in: Optional[float] = None,
    claimed_b_in: Optional[float] = None,
    claimed_G_in: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Deterministic ASME VIII-1 Appendix 2 Table 2-5.2 & 2-3 gasket guard.

    All dimensions are strictly in US Customary inches (the empirical
    b = 0.5 * sqrt(b0) rule is dimensionally tied to inches).
    """
    issues: List[str] = []
    if G_od_in <= 0.0 or N_in <= 0.0 or N_in >= G_od_in / 2.0:
        return {"ok": False, "issues": ["invalid_asme_app2_gasket_dimensions"]}

    if gasket_type == "ring_joint":
        w = ring_width_w_in if ring_width_w_in is not None else N_in
        if w <= 0.0:
            return {"ok": False, "issues": ["invalid_ring_joint_width"]}
        b0 = w / 8.0
    else:
        b0 = N_in / 2.0

    if b0 <= 0.25:
        b = b0
        G = G_od_in - N_in
        regime = "narrow_b0_le_0.25in"
    else:
        b = 0.5 * math.sqrt(b0)
        G = G_od_in - 2.0 * b
        regime = "wide_b0_gt_0.25in"

    if claimed_b_in is not None:
        if abs(claimed_b_in - b) / max(b, 1e-9) > rel_tol:
            if b0 > 0.25 and abs(claimed_b_in - b0) / max(b0, 1e-9) < 0.02:
                issues.append(
                    f"asme_app2_omitted_sqrt_b_trap: claimed b={claimed_b_in:.4f} in used b0={b0:.4f} in instead of 0.5*sqrt(b0)={b:.4f} in"
                )
            else:
                issues.append(
                    f"asme_app2_b_mismatch: claimed={claimed_b_in:.4f} in vs true={b:.4f} in"
                )

    if claimed_G_in is not None:
        if abs(claimed_G_in - G) / max(G, 1e-9) > rel_tol:
            mean_d = G_od_in - N_in
            if b0 > 0.25 and abs(claimed_G_in - mean_d) / max(mean_d, 1e-9) < 0.005:
                issues.append(
                    f"asme_app2_mean_G_trap: claimed G={claimed_G_in:.4f} in used mean contact diameter instead of G_od - 2*b = {G:.4f} in"
                )
            else:
                issues.append(
                    f"asme_app2_G_mismatch: claimed={claimed_G_in:.4f} in vs true={G:.4f} in"
                )

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "b0_in": b0,
        "b_in": b,
        "G_in": G,
        "regime": regime,
    }


# ---------------------------------------------------------------------------
# 2. ASME VIII-1 Mandatory Appendix 2 — Bolt Loads, Root Area & Design Load W
# ---------------------------------------------------------------------------
def guard_asme_app2_bolt_loads(
    G_in: float,
    b_in: float,
    P_psi: float,
    m: float,
    y_psi: float,
    S_a_psi: float,
    S_b_psi: float,
    A_b_in2: float,
    *,
    claimed_W_m1_lbf: Optional[float] = None,
    claimed_W_m2_lbf: Optional[float] = None,
    claimed_A_m_in2: Optional[float] = None,
    claimed_W_seat_lbf: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Deterministic ASME VIII-1 App. 2-5(c)(d)(e) bolt load & area guard."""
    issues: List[str] = []
    if min(G_in, b_in, S_a_psi, S_b_psi, A_b_in2) <= 0.0 or P_psi < 0.0 or m < 0.0 or y_psi < 0.0:
        return {"ok": False, "issues": ["invalid_asme_app2_bolt_inputs"]}

    H = 0.25 * math.pi * (G_in ** 2) * P_psi
    H_p = 2.0 * b_in * math.pi * G_in * m * P_psi
    W_m1 = H + H_p
    W_m2 = math.pi * b_in * G_in * y_psi

    A_m1 = W_m1 / S_b_psi
    A_m2 = W_m2 / S_a_psi
    A_m = max(A_m1, A_m2)
    governing = "operating_Am1" if A_m1 >= A_m2 else "seating_Am2"
    area_ratio = A_b_in2 / max(A_m, 1e-12)

    if A_b_in2 < A_m - 1e-9:
        issues.append(
            f"asme_app2_bolt_area_insufficient: A_b={A_b_in2:.4f} in^2 < A_m={A_m:.4f} in^2 ({governing}, ratio={area_ratio:.4f})"
        )

    W_seat = 0.5 * (A_m + A_b_in2) * S_a_psi

    if claimed_W_m1_lbf is not None:
        if abs(claimed_W_m1_lbf - W_m1) / max(W_m1, 1e-9) > rel_tol:
            wrong_no_2 = H + 0.5 * H_p
            if abs(claimed_W_m1_lbf - wrong_no_2) / max(wrong_no_2, 1e-9) < 0.02:
                issues.append(
                    f"asme_app2_missing_factor_2_in_Hp_trap: claimed W_m1={claimed_W_m1_lbf:.2f} lbf omitted factor 2 in H_p (true={W_m1:.2f} lbf)"
                )
            else:
                issues.append(
                    f"asme_app2_Wm1_mismatch: claimed={claimed_W_m1_lbf:.2f} vs true={W_m1:.2f} lbf"
                )

    if claimed_W_m2_lbf is not None:
        if abs(claimed_W_m2_lbf - W_m2) / max(W_m2, 1e-9) > rel_tol:
            issues.append(
                f"asme_app2_Wm2_mismatch: claimed={claimed_W_m2_lbf:.2f} vs true={W_m2:.2f} lbf"
            )

    if claimed_A_m_in2 is not None:
        if abs(claimed_A_m_in2 - A_m) / max(A_m, 1e-9) > rel_tol:
            wrong_Am2_with_Sb = W_m2 / S_b_psi
            if abs(claimed_A_m_in2 - max(A_m1, wrong_Am2_with_Sb)) / max(wrong_Am2_with_Sb, 1e-9) < 0.02:
                issues.append(
                    f"asme_app2_Sb_used_for_Am2_trap: claimed A_m={claimed_A_m_in2:.4f} in^2 used hot S_b instead of ambient S_a for A_m2 (true={A_m:.4f} in^2)"
                )
            else:
                issues.append(
                    f"asme_app2_Am_mismatch: claimed={claimed_A_m_in2:.4f} vs true={A_m:.4f} in^2"
                )

    if claimed_W_seat_lbf is not None:
        if abs(claimed_W_seat_lbf - W_seat) / max(W_seat, 1e-9) > rel_tol:
            if abs(claimed_W_seat_lbf - W_m2) / max(W_m2, 1e-9) < 0.02:
                issues.append(
                    f"asme_app2_Wm2_used_for_W_seat_trap: claimed W_seat={claimed_W_seat_lbf:.2f} lbf used W_m2 instead of 0.5*(A_m+A_b)*S_a={W_seat:.2f} lbf"
                )
            else:
                issues.append(
                    f"asme_app2_W_seat_mismatch: claimed={claimed_W_seat_lbf:.2f} vs true={W_seat:.2f} lbf"
                )

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "H_lbf": H,
        "H_p_lbf": H_p,
        "W_m1_lbf": W_m1,
        "W_m2_lbf": W_m2,
        "A_m1_in2": A_m1,
        "A_m2_in2": A_m2,
        "A_m_in2": A_m,
        "governing": governing,
        "area_ratio_Ab_over_Am": area_ratio,
        "W_op_lbf": W_m1,
        "W_seat_lbf": W_seat,
    }


# ---------------------------------------------------------------------------
# 3. ASHRAE 62.1-2022 §6.2 — Zone OA, Diversity D & Uncorrected Intake V_ou
# ---------------------------------------------------------------------------
def guard_ashrae621_zone_and_diversity(
    zones: Sequence[Dict[str, float]],
    P_s: float,
    V_ps_cfm: float,
    *,
    mode: str = "cooling",
    claimed_V_ou_cfm: Optional[float] = None,
    claimed_Z_pz_max: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Deterministic ASHRAE 62.1-2022 §6.2.2 / §6.2.4 zone & diversity guard.

    Each zone dict provides:
      - R_p (cfm/person), P_z (people), R_a (cfm/ft^2), A_z (ft^2)
      - V_pz_min (cfm) [minimum primary airflow for VAV]
      - optional E_z (defaults to 1.0 in cooling, 0.8 in ceiling heating >=15 F)
      - optional V_pz_design (cfm) to detect design-flow trap
    """
    issues: List[str] = []
    if not zones or V_ps_cfm <= 0.0 or P_s < 0.0:
        return {"ok": False, "issues": ["invalid_ashrae621_inputs"]}

    default_Ez = 0.8 if mode == "heating" else 1.0
    sum_Pz = 0.0
    sum_RpPz = 0.0
    sum_RaAz = 0.0
    zone_results: List[Dict[str, float]] = []
    Z_pz_max = 0.0
    Z_pz_design_max = 0.0
    Z_pz_cooling_max = 0.0
    has_design_flows = True

    for idx, z in enumerate(zones):
        R_p = float(z["R_p"])
        P_z = float(z["P_z"])
        R_a = float(z["R_a"])
        A_z = float(z["A_z"])
        V_pz_min = float(z["V_pz_min"])
        E_z = float(z.get("E_z", default_Ez))
        if V_pz_min <= 0.0 or E_z <= 0.0 or E_z > 1.2:
            return {"ok": False, "issues": [f"invalid_zone_{idx}_parameters"]}

        if mode == "heating" and E_z > 0.85:
            issues.append(
                f"ashrae621_heating_Ez_omission_trap: zone_{idx} uses E_z={E_z:.2f} in ceiling heating mode (Table 6-4 requires E_z=0.80)"
            )

        V_bz = R_p * P_z + R_a * A_z
        V_oz = V_bz / E_z
        Z_pz = V_oz / V_pz_min
        if Z_pz > 1.0 + 1e-9:
            issues.append(
                f"ashrae621_Zpz_exceeds_unity: zone_{idx} Z_pz={Z_pz:.4f} > 1.0 (increase V_pz_min)"
            )
        Z_pz_max = max(Z_pz_max, Z_pz)
        Z_pz_cooling_max = max(Z_pz_cooling_max, V_bz / V_pz_min)

        if "V_pz_design" in z and float(z["V_pz_design"]) > 0.0:
            Z_pz_design_max = max(Z_pz_design_max, V_oz / float(z["V_pz_design"]))
        else:
            has_design_flows = False

        sum_Pz += P_z
        sum_RpPz += R_p * P_z
        sum_RaAz += R_a * A_z
        zone_results.append({"V_bz": V_bz, "V_oz": V_oz, "E_z": E_z, "Z_pz": Z_pz})

    D = min(1.0, P_s / sum_Pz) if sum_Pz > 0.0 else 1.0
    V_ou = D * sum_RpPz + sum_RaAz
    X_s = V_ou / V_ps_cfm

    if claimed_V_ou_cfm is not None:
        if abs(claimed_V_ou_cfm - V_ou) / max(V_ou, 1e-9) > rel_tol:
            wrong_D_on_area = D * (sum_RpPz + sum_RaAz)
            if abs(claimed_V_ou_cfm - wrong_D_on_area) / max(wrong_D_on_area, 1e-9) < 0.015:
                issues.append(
                    f"ashrae621_diversity_on_area_trap: claimed V_ou={claimed_V_ou_cfm:.2f} cfm applied D={D:.3f} to R_a*A_z (true V_ou={V_ou:.2f} cfm)"
                )
            else:
                issues.append(
                    f"ashrae621_Vou_mismatch: claimed={claimed_V_ou_cfm:.2f} vs true={V_ou:.2f} cfm"
                )

    if claimed_Z_pz_max is not None:
        if abs(claimed_Z_pz_max - Z_pz_max) / max(Z_pz_max, 1e-9) > rel_tol:
            if mode == "heating" and abs(claimed_Z_pz_max - Z_pz_cooling_max) / max(Z_pz_cooling_max, 1e-9) < 0.02:
                issues.append(
                    f"ashrae621_Zpz_omitted_heating_Ez_trap: claimed Z_pz_max={claimed_Z_pz_max:.4f} omitted E_z=0.8 (true={Z_pz_max:.4f})"
                )
            elif has_design_flows and abs(claimed_Z_pz_max - Z_pz_design_max) / max(Z_pz_design_max, 1e-9) < 0.02:
                issues.append(
                    f"ashrae621_Zpz_design_flow_trap: claimed Z_pz_max={claimed_Z_pz_max:.4f} used V_pz_design instead of V_pz_min (true={Z_pz_max:.4f})"
                )
            else:
                issues.append(
                    f"ashrae621_Zpz_max_mismatch: claimed={claimed_Z_pz_max:.4f} vs true={Z_pz_max:.4f}"
                )

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "D": D,
        "V_ou_cfm": V_ou,
        "X_s": X_s,
        "Z_pz_max": Z_pz_max,
        "zones": zone_results,
    }


# ---------------------------------------------------------------------------
# 4. ASHRAE 62.1-2022 §6.2.4.3.1 & Appendix A — System Efficiency E_v & V_ot
# ---------------------------------------------------------------------------
def guard_ashrae621_system_efficiency_vot(
    V_ou_cfm: float,
    X_s: float,
    Z_pz_max: float,
    D: float,
    *,
    method: str = "appendix_a",
    min_vpz_over_voz_ratio: Optional[float] = None,
    claimed_V_ot_cfm: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Deterministic ASHRAE 62.1-2022 E_v and V_ot = V_ou / E_v guard."""
    issues: List[str] = []
    if V_ou_cfm <= 0.0 or not (0.0 <= X_s <= 1.0) or not (0.0 < Z_pz_max <= 1.0) or not (0.0 <= D <= 1.0):
        return {"ok": False, "issues": ["invalid_ashrae621_system_inputs"]}

    E_v_app_a = 1.0 + X_s - Z_pz_max
    E_v_simplified = (0.88 * D + 0.22) if D < 0.60 else 0.75

    if method == "simplified":
        E_v = E_v_simplified
        if min_vpz_over_voz_ratio is not None and min_vpz_over_voz_ratio < 1.5 - 1e-9:
            issues.append(
                f"ashrae621_simplified_min_flow_violation: V_pz_min/V_oz={min_vpz_over_voz_ratio:.3f} < 1.50 required for §6.2.4.3.1 Simplified Procedure"
            )
    else:
        E_v = E_v_app_a

    if E_v <= 0.0 or E_v > 1.0 + 1e-9:
        issues.append(f"ashrae621_invalid_Ev: E_v={E_v:.4f} outside (0, 1]")
        return {"ok": False, "issues": issues, "E_v": E_v}

    V_ot = V_ou_cfm / E_v

    if claimed_V_ot_cfm is not None:
        if abs(claimed_V_ot_cfm - V_ot) / max(V_ot, 1e-9) > rel_tol:
            if abs(claimed_V_ot_cfm - V_ou_cfm) / max(V_ou_cfm, 1e-9) < 0.015:
                issues.append(
                    f"ashrae621_omitted_Ev_trap: claimed V_ot={claimed_V_ot_cfm:.2f} cfm omitted dividing V_ou by E_v={E_v:.4f} (true V_ot={V_ot:.2f} cfm)"
                )
            else:
                issues.append(
                    f"ashrae621_Vot_mismatch: claimed={claimed_V_ot_cfm:.2f} vs true={V_ot:.2f} cfm"
                )

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "method": method,
        "E_v": E_v,
        "E_v_appendix_a": E_v_app_a,
        "E_v_simplified": E_v_simplified,
        "V_ot_cfm": V_ot,
    }


# ---------------------------------------------------------------------------
# Internal Beta-Binomial helpers for arXiv:2607.10139v4 (pure-Python math)
# ---------------------------------------------------------------------------
def _beta_binom_pmf(c: int, M: int, a: float, rho: float) -> float:
    if rho <= 0.0:
        return math.comb(M, c) * (a ** c) * ((1.0 - a) ** (M - c))
    k = (1.0 / rho) - 1.0
    alpha = a * k
    beta = (1.0 - a) * k
    log_comb = math.lgamma(M + 1) - math.lgamma(c + 1) - math.lgamma(M - c + 1)
    log_num = math.lgamma(c + alpha) + math.lgamma(M - c + beta) - math.lgamma(M + k)
    log_den = math.lgamma(alpha) + math.lgamma(beta) - math.lgamma(k)
    return math.exp(log_comb + log_num - log_den)


def _binom_cdf(k_max: int, n: int, p: float) -> float:
    if k_max < 0:
        return 0.0
    if k_max >= n:
        return 1.0
    total = 0.0
    for j in range(k_max + 1):
        total += math.comb(n, j) * (p ** j) * ((1.0 - p) ** (n - j))
    return min(1.0, max(0.0, total))


def _expected_power(prob_base: float, rho: float, M: int) -> float:
    if rho <= 0.0:
        return prob_base ** M
    k = (1.0 / rho) - 1.0
    val = 1.0
    for j in range(M):
        val *= (prob_base * k + j) / (k + j)
    return val


# ---------------------------------------------------------------------------
# 5. LLMs as a Jury (arXiv:2607.10139v4) — Shared-Error Floor Guard (Eq. 1)
# ---------------------------------------------------------------------------
def guard_jury_shared_error_floor(
    a: float,
    rho: float,
    s: float,
    M: int,
    *,
    tau_floor: float = 0.02,
    tau_silent: float = 0.05,
    claimed_floor: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Deterministic Eq. (1) Shared-Error Floor & Silent-Wrong Ceiling guard.

    Blocks trusting unanimous consensus (g = 1) whenever:
      Floor(a, rho, s, M) = s^M * E[(1 - p)^M] > tau_floor
      or Pr[wrong | g = 1] = Floor / (E[p^M] + Floor) > tau_silent.
    """
    issues: List[str] = []
    if not (0.0 < a < 1.0) or not (0.0 <= rho < 1.0) or not (0.0 <= s <= 1.0) or M < 2:
        return {"ok": False, "issues": ["invalid_jury_floor_inputs"]}

    e_p_m = _expected_power(a, rho, M)
    e_1mp_m = _expected_power(1.0 - a, rho, M)
    floor_val = (s ** M) * e_1mp_m
    unanimous_cov = e_p_m + floor_val
    silent_wrong_given_unanimous = floor_val / max(unanimous_cov, 1e-15)
    unanimous_precision = 1.0 - silent_wrong_given_unanimous

    if floor_val > tau_floor + 1e-12:
        issues.append(
            f"jury_shared_error_floor_exceeded: Floor={floor_val:.6f} > tau_floor={tau_floor:.4f} (REQUIRE_EXTERNAL_VERIFIER)"
        )
    if silent_wrong_given_unanimous > tau_silent + 1e-12:
        issues.append(
            f"jury_unanimous_silent_wrong_trap: Pr[wrong|g=1]={silent_wrong_given_unanimous:.6f} > tau_silent={tau_silent:.4f} (do not trust self-consistency)"
        )

    if claimed_floor is not None:
        if abs(claimed_floor - floor_val) > max(rel_tol * max(floor_val, 1e-6), 1e-5):
            issues.append(
                f"jury_floor_mismatch: claimed={claimed_floor:.6f} vs true={floor_val:.6f}"
            )

    decision = "TRUST_UNANIMOUS" if len(issues) == 0 else "REQUIRE_EXTERNAL_CHECK"
    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "decision": decision,
        "k_concentration": (1.0 / rho - 1.0) if rho > 0.0 else math.inf,
        "E_p_M": e_p_m,
        "E_1mp_M": e_1mp_m,
        "floor": floor_val,
        "unanimous_coverage": unanimous_cov,
        "unanimous_precision": unanimous_precision,
        "silent_wrong_given_unanimous": silent_wrong_given_unanimous,
    }


# ---------------------------------------------------------------------------
# 6. LLMs as a Jury (arXiv:2607.10139v4) — Consensus Accuracy & Cascade Gate
# ---------------------------------------------------------------------------
def guard_jury_consensus_cascade(
    a: float,
    rho: float,
    s: float,
    M: int,
    *,
    delta_min: float = 0.05,
    tau_floor: float = 0.02,
    tau_silent: float = 0.05,
    claimed_acc: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Deterministic Eq. (2) Consensus Accuracy & App. K M=2->M Cascade Gate."""
    issues: List[str] = []
    if not (0.0 < a < 1.0) or not (0.0 <= rho < 1.0) or not (0.0 <= s <= 1.0) or M < 2:
        return {"ok": False, "issues": ["invalid_jury_cascade_inputs"]}

    floor_res = guard_jury_shared_error_floor(
        a, rho, s, M, tau_floor=tau_floor, tau_silent=tau_silent
    )
    if not floor_res["ok"]:
        issues.extend(floor_res["issues"])

    acc = 0.0
    pmf_sum = 0.0
    for c in range(M + 1):
        p_c = _beta_binom_pmf(c, M, a, rho)
        pmf_sum += p_c
        if c >= 1:
            acc += p_c * _binom_cdf(c, M - c, s)

    net_gain = acc - a
    if net_gain < delta_min - 1e-12:
        issues.append(
            f"jury_insufficient_decorrelation_gain: Acc-a={net_gain:.6f} < delta_min={delta_min:.4f} (decorrelate panel or use deterministic solver)"
        )

    # Appendix K minimal 2 -> M agreement-gated cascade
    e_p2 = _expected_power(a, rho, 2)
    floor_2 = (s ** 2) * _expected_power(1.0 - a, rho, 2)
    p_esc = max(0.0, min(1.0, 1.0 - (e_p2 + floor_2)))
    expected_calls = 2.0 + (M - 2) * p_esc
    compute_savings_frac = 1.0 - (expected_calls / float(M))

    if claimed_acc is not None:
        if abs(claimed_acc - acc) / max(acc, 1e-9) > rel_tol:
            issues.append(
                f"jury_acc_mismatch: claimed={claimed_acc:.6f} vs true={acc:.6f}"
            )

    decision = "DEPLOY_CASCADE" if len(issues) == 0 else "ROUTE_TO_DETERMINISTIC_VERIFIER"
    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "decision": decision,
        "acc": acc,
        "net_gain": net_gain,
        "pmf_sum": pmf_sum,
        "p_esc_2_to_M": p_esc,
        "expected_calls": expected_calls,
        "compute_savings_frac": compute_savings_frac,
        "floor": floor_res["floor"],
    }


# ---------------------------------------------------------------------------
# Unified Wave 135 Dispatcher
# ---------------------------------------------------------------------------
def run_wave135_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Run any subset of Wave 135 deterministic guards from a structured payload."""
    results: Dict[str, Any] = {}
    dispatch = {
        "asme_app2_gasket": guard_asme_app2_gasket_geometry,
        "asme_app2_bolts": guard_asme_app2_bolt_loads,
        "ashrae621_zones": guard_ashrae621_zone_and_diversity,
        "ashrae621_system": guard_ashrae621_system_efficiency_vot,
        "jury_floor": guard_jury_shared_error_floor,
        "jury_cascade": guard_jury_consensus_cascade,
    }
    for key, fn in dispatch.items():
        if key in payload and isinstance(payload[key], dict):
            results[key] = fn(**payload[key])
    all_ok = all(r.get("ok", False) for r in results.values()) if results else True
    return {"ok": all_ok, "guards_run": len(results), "results": results}


# ---------------------------------------------------------------------------
# 12 Deterministic Self-Tests (PASS + Silent-Trap Verification)
# ---------------------------------------------------------------------------
def _run_selftests() -> None:
    passed = 0

    # T1: ASME App. 2 gasket geometry PASS (G_od=12.75, N=0.75 -> b0=0.375, b=0.306186, G=12.137628)
    r1 = guard_asme_app2_gasket_geometry(12.75, 0.75, claimed_b_in=0.306186, claimed_G_in=12.137628)
    assert r1["ok"] and abs(r1["b_in"] - 0.3061862178) < 1e-6 and abs(r1["G_in"] - 12.137627564) < 1e-5, r1
    passed += 1

    # T2: ASME App. 2 gasket geometry FAIL (b = b0 = 0.375 trap, +22.47%)
    r2 = guard_asme_app2_gasket_geometry(12.75, 0.75, claimed_b_in=0.375)
    assert not r2["ok"] and any("omitted_sqrt_b_trap" in i for i in r2["issues"]), r2
    passed += 1

    # T3: ASME App. 2 Bench (a) P=300 psi seating-governed PASS (12 x 7/8"-9 UNC, A_b=5.0280)
    r3 = guard_asme_app2_bolt_loads(
        12.137627564, 0.3061862178, 300.0, 3.0, 10000.0, 25000.0, 20000.0, 5.0280,
        claimed_W_m1_lbf=55727.53, claimed_W_m2_lbf=116753.34,
        claimed_A_m_in2=4.6701, claimed_W_seat_lbf=121226.67,
    )
    assert r3["ok"] and r3["governing"] == "seating_Am2" and abs(r3["W_seat_lbf"] - 121226.67) < 1.0, r3
    passed += 1

    # T4: ASME App. 2 Bench (b) P=1200 psi FAIL traps (missing factor 2 in H_p + S_b for A_m2 + W_m2 for W_seat)
    r4a = guard_asme_app2_bolt_loads(
        12.137627564, 0.3061862178, 300.0, 3.0, 10000.0, 25000.0, 20000.0, 5.0280,
        claimed_W_m1_lbf=45219.73, claimed_A_m_in2=5.8377,
    )
    assert not r4a["ok"] and any("missing_factor_2_in_Hp_trap" in i for i in r4a["issues"]) and any("Sb_used_for_Am2_trap" in i for i in r4a["issues"]), r4a
    r4b = guard_asme_app2_bolt_loads(
        12.137627564, 0.3061862178, 1200.0, 3.0, 10000.0, 25000.0, 20000.0, 11.6480,
        claimed_W_seat_lbf=116753.34,
    )
    assert not r4b["ok"] and any("Wm2_used_for_W_seat_trap" in i for i in r4b["issues"]), r4b
    passed += 1

    # T5: ASHRAE 62.1-2022 3-zone VAV Cooling Bench (a) PASS (V_ou=965, Z_pz_max=0.4133)
    zones_vav = [
        {"R_p": 5.0, "P_z": 30.0, "R_a": 0.06, "A_z": 6000.0, "V_pz_min": 1500.0, "V_pz_design": 4000.0},
        {"R_p": 5.0, "P_z": 50.0, "R_a": 0.06, "A_z": 1000.0, "V_pz_min": 750.0, "V_pz_design": 2500.0},
        {"R_p": 5.0, "P_z": 20.0, "R_a": 0.06, "A_z": 2000.0, "V_pz_min": 600.0, "V_pz_design": 1500.0},
    ]
    r5 = guard_ashrae621_zone_and_diversity(
        zones_vav, P_s=85.0, V_ps_cfm=4500.0, mode="cooling",
        claimed_V_ou_cfm=965.0, claimed_Z_pz_max=310.0 / 750.0,
    )
    assert r5["ok"] and abs(r5["V_ou_cfm"] - 965.0) < 1e-6 and abs(r5["Z_pz_max"] - 0.4133333) < 1e-5, r5
    passed += 1

    # T6: ASHRAE 62.1-2022 diversity-on-area trap (884 vs 965) & heating E_z=0.8 omission trap
    r6a = guard_ashrae621_zone_and_diversity(
        zones_vav, P_s=85.0, V_ps_cfm=4500.0, mode="cooling", claimed_V_ou_cfm=884.0
    )
    assert not r6a["ok"] and any("diversity_on_area_trap" in i for i in r6a["issues"]), r6a
    r6b = guard_ashrae621_zone_and_diversity(
        zones_vav, P_s=85.0, V_ps_cfm=4500.0, mode="heating", claimed_Z_pz_max=0.4133
    )
    assert not r6b["ok"] and any("Zpz_omitted_heating_Ez_trap" in i for i in r6b["issues"]), r6b
    passed += 1

    # T7: ASHRAE 62.1-2022 System E_v & V_ot PASS (Cooling 1204.58 cfm, Heating 1382.96 cfm)
    r7_cool = guard_ashrae621_system_efficiency_vot(
        965.0, 965.0 / 4500.0, 310.0 / 750.0, 0.85, method="appendix_a", claimed_V_ot_cfm=1204.58
    )
    r7_heat = guard_ashrae621_system_efficiency_vot(
        965.0, 965.0 / 4500.0, 387.5 / 750.0, 0.85, method="appendix_a", claimed_V_ot_cfm=1382.96
    )
    assert r7_cool["ok"] and abs(r7_cool["V_ot_cfm"] - 1204.576976) < 0.05, r7_cool
    assert r7_heat["ok"] and abs(r7_heat["V_ot_cfm"] - 1382.961783) < 0.05, r7_heat
    passed += 1

    # T8: ASHRAE 62.1-2022 omitted E_v trap (V_ot = V_ou = 965 cfm) & Simplified V_pz_min < 1.5*V_oz violation
    r8a = guard_ashrae621_system_efficiency_vot(
        965.0, 965.0 / 4500.0, 310.0 / 750.0, 0.85, method="appendix_a", claimed_V_ot_cfm=965.0
    )
    assert not r8a["ok"] and any("omitted_Ev_trap" in i for i in r8a["issues"]), r8a
    r8b = guard_ashrae621_system_efficiency_vot(
        965.0, 965.0 / 4500.0, 310.0 / 750.0, 0.85, method="simplified", min_vpz_over_voz_ratio=1.20
    )
    assert not r8b["ok"] and any("simplified_min_flow_violation" in i for i in r8b["issues"]), r8b
    passed += 1

    # T9: arXiv:2607.10139v4 Bench 1 PASS (a=0.75, rho=0.15, s=0.25, M=4)
    r9 = guard_jury_shared_error_floor(0.75, 0.15, 0.25, 4, claimed_floor=0.000080)
    assert r9["ok"] and r9["decision"] == "TRUST_UNANIMOUS" and abs(r9["floor"] - 0.0000804) < 1e-6, r9
    assert abs(r9["silent_wrong_given_unanimous"] - 0.000200) < 1e-5, r9
    passed += 1

    # T10: arXiv:2607.10139v4 Bench 2 FAIL / SILENT-TRAP (a=0.45, rho=0.45, s=0.75, M=4 -> 31.14% silent wrong)
    r10 = guard_jury_shared_error_floor(0.45, 0.45, 0.75, 4)
    assert not r10["ok"] and r10["decision"] == "REQUIRE_EXTERNAL_CHECK", r10
    assert abs(r10["floor"] - 0.094454) < 1e-4 and abs(r10["silent_wrong_given_unanimous"] - 0.311419) < 1e-4, r10
    passed += 1

    # T11: arXiv:2607.10139v4 Cascade PASS (B1: Acc=0.967040, E[calls]=2.8074) vs High-rho Trap B3 BLOCK
    r11a = guard_jury_consensus_cascade(0.75, 0.15, 0.25, 4, claimed_acc=0.967040)
    assert r11a["ok"] and r11a["decision"] == "DEPLOY_CASCADE" and abs(r11a["expected_calls"] - 2.807422) < 1e-4, r11a
    r11b = guard_jury_consensus_cascade(0.75, 0.80, 0.80, 4)
    assert not r11b["ok"] and r11b["decision"] == "ROUTE_TO_DETERMINISTIC_VERIFIER", r11b
    assert any("insufficient_decorrelation_gain" in i for i in r11b["issues"]), r11b
    passed += 1

    # T12: Unified Wave 135 dispatcher PASS
    r12 = run_wave135_guards({
        "asme_app2_gasket": {"G_od_in": 12.75, "N_in": 0.75},
        "asme_app2_bolts": {
            "G_in": 12.137627564, "b_in": 0.3061862178, "P_psi": 1200.0,
            "m": 3.0, "y_psi": 10000.0, "S_a_psi": 25000.0, "S_b_psi": 20000.0, "A_b_in2": 11.6480,
        },
        "ashrae621_zones": {"zones": zones_vav, "P_s": 85.0, "V_ps_cfm": 4500.0, "mode": "cooling"},
        "ashrae621_system": {"V_ou_cfm": 965.0, "X_s": 965.0 / 4500.0, "Z_pz_max": 310.0 / 750.0, "D": 0.85},
        "jury_floor": {"a": 0.75, "rho": 0.15, "s": 0.25, "M": 4},
        "jury_cascade": {"a": 0.75, "rho": 0.15, "s": 0.25, "M": 4},
    })
    assert r12["ok"] and r12["guards_run"] == 6, r12
    passed += 1

    print(f"WAVE135_SELFTESTS_PASS: {passed}/12")


if __name__ == "__main__":
    _run_selftests()
