"""
APEX-HERMES v10.90 (Wave 103) — Out-of-the-Box Deterministic Guards:
  Axis A: ACI 318-19 Chapter 18 SMF Seismic Design
          - §18.7.3.2 Strong-Column / Weak-Beam (SCWB, 6/5 factor + §6.3.2 slab steel + §18.7.3.1 top-story exception)
          - §18.8.2.1 / §18.8.4 / Table 18.8.4.3 / §15.4.2.4 Beam-Column Joint Shear (1.25*fy, gamma in {20,15,12,8}, phi=0.85)
  Axis B: ANSI/ASHRAE/ASHE Standard 170-2021 Healthcare Ventilation & Pressurization
          - Table 7-1 Critical Spaces (OR, AIIR, PE: OA ACH vs Total ACH, supply/exhaust basis, 100% direct exhaust)
          - Room Pressurization Orifice / Crack Leakage Physics (DeltaP = sgn(DeltaQ) * (DeltaQ / (C * A_eff))^2, +-0.01 in. wg)
  Axis C: SPLIT Test-Time Compute Allocation under Imperfect Verifiers (arXiv:2610.23255v1, Microsoft Research India, Oct 2026)
          - Proposition 1 exact single-generator & Simpson multi-generator verified success rate + N=1 no-verifier guard
          - Beta-Binomial Correlated Majority-of-k Re-Verification (closed-form lgamma T_k, F_k, blocks harmful k>1)

100% Python stdlib — zero external dependencies.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# Axis A: ACI 318-19 Chapter 18 — SCWB (§18.7.3) & SMF Joint Shear (§18.8.4)
# ---------------------------------------------------------------------------

def _rect_nominal_moment_kip_ft(
    A_s_in2: float,
    f_y_psi: float,
    f_c_psi: float,
    b_in: float,
    d_in: float,
) -> float:
    """Nominal flexural strength M_n (kip-ft) of a singly reinforced rectangular section."""
    if A_s_in2 <= 0.0:
        return 0.0
    a_in = (A_s_in2 * f_y_psi) / (0.85 * f_c_psi * b_in)
    return (A_s_in2 * f_y_psi * (d_in - 0.5 * a_in)) / 12000.0


def verify_aci318_19_scwb_ratio(
    sum_M_nc_kip_ft: float,
    M_nb_pos_kip_ft: Optional[float] = None,
    M_nb_neg_kip_ft: Optional[float] = None,
    A_s_top_in2: Optional[float] = None,
    A_s_bot_in2: Optional[float] = None,
    A_s_slab_in2: float = 0.0,
    b_w_in: float = 20.0,
    d_in: float = 21.5,
    f_c_psi: float = 5000.0,
    f_y_psi: float = 60000.0,
    is_top_story_discontinuous_above: bool = False,
    P_u_kips: Optional[float] = None,
    A_g_in2: Optional[float] = None,
    claimed_sum_M_nb_kip_ft: Optional[float] = None,
    claimed_req_M_nc_kip_ft: Optional[float] = None,
    claimed_passes: Optional[bool] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """
    Verify ACI 318-19 §18.7.3.2 Strong-Column / Weak-Beam (SCWB) ratio:
        sum(M_nc) >= (6/5) * sum(M_nb) = 1.2 * sum(M_nb)
    where negative-moment beam strength M_nb_neg MUST include longitudinal slab steel
    within the §6.3.2 effective flange width (A_s_top + A_s_slab).
    Also checks §18.7.3.1 top-story exception: discontinuous above AND P_u < A_g * f'_c / 10.
    """
    errors: List[str] = []

    if M_nb_pos_kip_ft is not None and M_nb_neg_kip_ft is not None:
        m_pos = float(M_nb_pos_kip_ft)
        m_neg = float(M_nb_neg_kip_ft)
    elif A_s_top_in2 is not None and A_s_bot_in2 is not None:
        m_neg = _rect_nominal_moment_kip_ft(
            float(A_s_top_in2) + float(A_s_slab_in2), f_y_psi, f_c_psi, b_w_in, d_in
        )
        m_pos = _rect_nominal_moment_kip_ft(
            float(A_s_bot_in2), f_y_psi, f_c_psi, b_w_in, d_in
        )
    else:
        raise ValueError("Provide either (M_nb_pos_kip_ft, M_nb_neg_kip_ft) or (A_s_top_in2, A_s_bot_in2).")

    sum_M_nb = m_pos + m_neg
    req_M_nc = 1.2 * sum_M_nb
    scwb_ratio = sum_M_nc_kip_ft / sum_M_nb if sum_M_nb > 0 else float("inf")

    top_story_exempt = False
    if is_top_story_discontinuous_above and P_u_kips is not None and A_g_in2 is not None:
        p_limit_kips = (A_g_in2 * f_c_psi) / 10000.0  # A_g * f'_c / 10 in kips
        if P_u_kips < p_limit_kips:
            top_story_exempt = True

    true_passes = True if top_story_exempt else (sum_M_nc_kip_ft >= req_M_nc - 1e-6)

    if claimed_sum_M_nb_kip_ft is not None:
        if abs(claimed_sum_M_nb_kip_ft - sum_M_nb) > max(1e-6, tol_rel * sum_M_nb):
            errors.append(
                f"sum(M_nb) mismatch: claimed {claimed_sum_M_nb_kip_ft:.2f} vs true {sum_M_nb:.2f} kip-ft "
                f"(check §6.3.2 effective slab steel inclusion A_s_slab={A_s_slab_in2:.2f} in^2)"
            )

    if claimed_req_M_nc_kip_ft is not None:
        if abs(claimed_req_M_nc_kip_ft - req_M_nc) > max(1e-6, tol_rel * req_M_nc):
            errors.append(
                f"Required 1.2*sum(M_nb) mismatch: claimed {claimed_req_M_nc_kip_ft:.2f} vs true {req_M_nc:.2f} kip-ft "
                "(ACI 318-19 §18.7.3.2 requires 6/5 = 1.2 factor, not 1.0)"
            )

    if claimed_passes is not None and bool(claimed_passes) != true_passes:
        errors.append(
            f"SCWB pass/fail mismatch: claimed_passes={claimed_passes} vs true={true_passes} "
            f"(sum_M_nc={sum_M_nc_kip_ft:.2f}, req=1.2*{sum_M_nb:.2f}={req_M_nc:.2f}, ratio={scwb_ratio:.3f})"
        )

    return {
        "pass": len(errors) == 0,
        "M_nb_pos_kip_ft": round(m_pos, 4),
        "M_nb_neg_kip_ft": round(m_neg, 4),
        "sum_M_nb_kip_ft": round(sum_M_nb, 4),
        "req_M_nc_kip_ft": round(req_M_nc, 4),
        "scwb_ratio": round(scwb_ratio, 4),
        "top_story_exempt": top_story_exempt,
        "true_passes": true_passes,
        "errors": errors,
    }


_ACI318_19_TABLE_18_8_4_3_GAMMA: Dict[Tuple[bool, bool, bool], float] = {
    (True, True, True): 20.0,
    (True, True, False): 15.0,
    (True, False, True): 15.0,
    (True, False, False): 12.0,
    (False, True, True): 15.0,
    (False, True, False): 12.0,
    (False, False, True): 12.0,
    (False, False, False): 8.0,
}


def verify_aci318_19_smf_joint_shear(
    b_c_in: float,
    h_c_in: float,
    b_w_in: float,
    x_in: float,
    f_c_psi: float,
    f_y_psi: float,
    A_s_top_in2: float,
    A_s_bot_in2: float,
    V_col_kips: float,
    col_continuous: bool,
    beam_continuous: bool,
    transverse_confined: bool,
    is_lightweight: bool = False,
    phi: float = 0.85,
    claimed_Vu_kips: Optional[float] = None,
    claimed_gamma: Optional[float] = None,
    claimed_phi_Vn_kips: Optional[float] = None,
    claimed_passes: Optional[bool] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """
    Verify ACI 318-19 §18.8.2.1 / §18.8.4 / Table 18.8.4.3 / §15.4.2.4 SMF beam-column joint shear:
      - Probable tensile stress = 1.25 * f_y (§18.8.2.1)
      - Interior (beam_continuous=True):  V_u = 1.25 * f_y * (A_s_top + A_s_bot) / 1000 - V_col
      - Exterior (beam_continuous=False): V_u = 1.25 * f_y * max(A_s_top, A_s_bot) / 1000 - V_col
      - Effective joint width (§15.4.2.4): b_j = b_c if b_w > b_c else min(b_c, b_w + h_c, b_w + 2*x)
      - Table 18.8.4.3 gamma in {20, 15, 12, 8}; lambda = 0.75 (LWC) or 1.0 (NWC)
      - V_n = gamma * lambda * sqrt(f'_c) * A_j / 1000 (kips); phi = 0.85 (§21.2.4.4)
    """
    errors: List[str] = []

    b_j = b_c_in if b_w_in > b_c_in else min(b_c_in, b_w_in + h_c_in, b_w_in + 2.0 * x_in)
    A_j = b_j * h_c_in

    gamma = _ACI318_19_TABLE_18_8_4_3_GAMMA[(bool(col_continuous), bool(beam_continuous), bool(transverse_confined))]
    lam = 0.75 if is_lightweight else 1.0

    if beam_continuous:
        T_prob_kips = 1.25 * f_y_psi * (A_s_top_in2 + A_s_bot_in2) / 1000.0
    else:
        T_prob_kips = 1.25 * f_y_psi * max(A_s_top_in2, A_s_bot_in2) / 1000.0
    V_u = T_prob_kips - V_col_kips

    V_n = gamma * lam * math.sqrt(f_c_psi) * A_j / 1000.0
    phi_V_n = phi * V_n
    dcr = V_u / phi_V_n if phi_V_n > 0 else float("inf")
    true_passes = phi_V_n >= V_u - 1e-6

    if abs(phi - 0.85) > 1e-6:
        errors.append(f"ACI 318-19 §21.2.4.4 requires phi=0.85 for SMF joint shear, got {phi}")

    if claimed_gamma is not None and abs(claimed_gamma - gamma) > 1e-6:
        errors.append(
            f"Table 18.8.4.3 gamma mismatch: claimed {claimed_gamma} vs true {gamma} "
            f"for (col_cont={col_continuous}, beam_cont={beam_continuous}, confined={transverse_confined})"
        )

    if claimed_Vu_kips is not None:
        if abs(claimed_Vu_kips - V_u) > max(1e-6, tol_rel * abs(V_u)):
            errors.append(
                f"Joint shear demand V_u mismatch: claimed {claimed_Vu_kips:.2f} vs true {V_u:.2f} kips "
                "(check §18.8.2.1 1.25*f_y probable tensile stress, not 1.0*f_y)"
            )

    if claimed_phi_Vn_kips is not None:
        if abs(claimed_phi_Vn_kips - phi_V_n) > max(1e-6, tol_rel * phi_V_n):
            errors.append(
                f"Design joint capacity phi*V_n mismatch: claimed {claimed_phi_Vn_kips:.2f} vs true {phi_V_n:.2f} kips "
                f"(gamma={gamma}, A_j={A_j:.1f} in^2, phi={phi})"
            )

    if claimed_passes is not None and bool(claimed_passes) != true_passes:
        errors.append(
            f"Joint shear pass/fail mismatch: claimed_passes={claimed_passes} vs true={true_passes} "
            f"(V_u={V_u:.2f} kips, phi*V_n={phi_V_n:.2f} kips, DCR={dcr:.3f})"
        )

    return {
        "pass": len(errors) == 0,
        "b_j_in": round(b_j, 4),
        "A_j_in2": round(A_j, 4),
        "gamma": gamma,
        "V_u_kips": round(V_u, 4),
        "V_n_kips": round(V_n, 4),
        "phi_V_n_kips": round(phi_V_n, 4),
        "dcr": round(dcr, 4),
        "true_passes": true_passes,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Axis B: ANSI/ASHRAE/ASHE Standard 170-2021 Table 7-1 & Orifice Physics
# ---------------------------------------------------------------------------

_ASHRAE_170_TABLE_7_1: Dict[str, Dict[str, Any]] = {
    "OR": {
        "pressure_sign": "positive",
        "min_oa_ach": 4.0,
        "min_total_ach": 20.0,
        "basis": "supply",
        "all_exhaust_outdoors": False,
        "recirc_room_units_allowed": False,
        "min_filter": "MERV 16",
    },
    "AIIR": {
        "pressure_sign": "negative",
        "min_oa_ach": 2.0,
        "min_total_ach": 12.0,
        "basis": "exhaust",
        "all_exhaust_outdoors": True,
        "recirc_room_units_allowed": False,
        "min_filter": "MERV 14",
    },
    "PE": {
        "pressure_sign": "positive",
        "min_oa_ach": 2.0,
        "min_total_ach": 12.0,
        "basis": "supply",
        "all_exhaust_outdoors": False,
        "recirc_room_units_allowed": False,
        "min_filter": "HEPA",
    },
}


def verify_ashrae170_room_ventilation(
    space_type: str,
    volume_ft3: float,
    oa_cfm: float,
    total_basis_cfm: float,
    recirc_room_unit_used: bool = False,
    all_exhaust_directly_outdoors: bool = True,
    claimed_oa_ach: Optional[float] = None,
    claimed_total_ach: Optional[float] = None,
    claimed_passes: Optional[bool] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """
    Verify ANSI/ASHRAE/ASHE Standard 170-2021 Table 7-1 ventilation requirements
    for OR, AIIR, and PE rooms:
      - Q_cfm = ACH * V_ft3 / 60
      - Distinguishes Min OA ACH vs Min Total ACH (supply basis for OR/PE, exhaust basis for AIIR)
      - Enforces 100% direct outdoor exhaust for AIIR and bans recirculating room units.
    """
    key = space_type.strip().upper()
    if key not in _ASHRAE_170_TABLE_7_1:
        raise ValueError(f"Unsupported space_type '{space_type}'. Use one of {sorted(_ASHRAE_170_TABLE_7_1)}.")

    spec = _ASHRAE_170_TABLE_7_1[key]
    errors: List[str] = []

    req_oa_cfm = spec["min_oa_ach"] * volume_ft3 / 60.0
    req_tot_cfm = spec["min_total_ach"] * volume_ft3 / 60.0
    actual_oa_ach = 60.0 * oa_cfm / volume_ft3
    actual_tot_ach = 60.0 * total_basis_cfm / volume_ft3

    oa_ok = actual_oa_ach >= spec["min_oa_ach"] - 1e-6
    tot_ok = actual_tot_ach >= spec["min_total_ach"] - 1e-6
    recirc_ok = (not recirc_room_unit_used) or spec["recirc_room_units_allowed"]
    exhaust_ok = (not spec["all_exhaust_outdoors"]) or bool(all_exhaust_directly_outdoors)
    true_passes = oa_ok and tot_ok and recirc_ok and exhaust_ok

    if not oa_ok:
        errors.append(
            f"ASHRAE 170 {key} OA ACH shortfall: {actual_oa_ach:.2f} < {spec['min_oa_ach']:.1f} ACH "
            f"({oa_cfm:.1f} < {req_oa_cfm:.1f} cfm)"
        )
    if not tot_ok:
        errors.append(
            f"ASHRAE 170 {key} Total {spec['basis']} ACH shortfall: {actual_tot_ach:.2f} < {spec['min_total_ach']:.1f} ACH "
            f"({total_basis_cfm:.1f} < {req_tot_cfm:.1f} cfm; do not confuse OA ACH with Total ACH)"
        )
    if not recirc_ok:
        errors.append(f"ASHRAE 170 {key} prohibits recirculating room units.")
    if not exhaust_ok:
        errors.append(f"ASHRAE 170 {key} requires 100% of air exhausted directly outdoors (no recirculation).")

    if claimed_oa_ach is not None:
        if abs(claimed_oa_ach - actual_oa_ach) > max(1e-6, tol_rel * max(1.0, actual_oa_ach)):
            errors.append(f"OA ACH mismatch: claimed {claimed_oa_ach:.2f} vs actual {actual_oa_ach:.2f}")
    if claimed_total_ach is not None:
        if abs(claimed_total_ach - actual_tot_ach) > max(1e-6, tol_rel * max(1.0, actual_tot_ach)):
            errors.append(f"Total ACH mismatch: claimed {claimed_total_ach:.2f} vs actual {actual_tot_ach:.2f}")
    if claimed_passes is not None and bool(claimed_passes) != true_passes:
        errors.append(f"ASHRAE 170 {key} compliance mismatch: claimed_passes={claimed_passes} vs true={true_passes}")

    return {
        "pass": len(errors) == 0,
        "space_type": key,
        "req_oa_cfm": round(req_oa_cfm, 3),
        "req_total_cfm": round(req_tot_cfm, 3),
        "actual_oa_ach": round(actual_oa_ach, 3),
        "actual_total_ach": round(actual_tot_ach, 3),
        "true_passes": true_passes,
        "errors": errors,
    }


def verify_ashrae170_pressurization_orifice(
    supply_cfm: float,
    exhaust_cfm: float,
    return_cfm: float,
    A_eff_ft2: float,
    required_sign: str = "positive",
    min_abs_dp_inwg: float = 0.01,
    C_orifice: float = 2610.0,
    claimed_dp_inwg: Optional[float] = None,
    claimed_passes: Optional[bool] = None,
    tol_rel: float = 0.03,
) -> Dict[str, Any]:
    """
    Verify ASHRAE 170 room pressurization via quadratic orifice/crack leakage physics:
      DeltaQ = Q_supply - (Q_exhaust + Q_return)
      DeltaP_inwg = sgn(DeltaQ) * (|DeltaQ| / (C_orifice * A_eff_ft2))^2
      |DeltaQ_req| = C_orifice * A_eff_ft2 * sqrt(min_abs_dp_inwg)
    Catches undersized airflow offset and linear-approximation errors (DeltaP proportional to Q).
    """
    errors: List[str] = []
    delta_q = supply_cfm - (exhaust_cfm + return_cfm)
    denom = C_orifice * A_eff_ft2
    if denom <= 0:
        raise ValueError("C_orifice and A_eff_ft2 must be strictly positive.")

    sign = 1.0 if delta_q >= 0 else -1.0
    dp_inwg = sign * (abs(delta_q) / denom) ** 2
    dp_pa = dp_inwg * 249.08891
    req_abs_dq = denom * math.sqrt(min_abs_dp_inwg)

    req = required_sign.strip().lower()
    if req == "positive":
        true_passes = dp_inwg >= min_abs_dp_inwg - 1e-9
    elif req == "negative":
        true_passes = dp_inwg <= -min_abs_dp_inwg + 1e-9
    else:
        raise ValueError("required_sign must be 'positive' or 'negative'.")

    if not true_passes:
        errors.append(
            f"ASHRAE 170 pressurization FAIL: DeltaQ={delta_q:.2f} cfm yields DeltaP={dp_inwg:.6f} in. wg "
            f"({dp_pa:.2f} Pa), failing {req} |DeltaP|>={min_abs_dp_inwg:.4f} in. wg "
            f"(requires |DeltaQ|>={req_abs_dq:.2f} cfm at A_eff={A_eff_ft2:.3f} ft^2, C={C_orifice:.1f})"
        )

    if claimed_dp_inwg is not None:
        if abs(claimed_dp_inwg - dp_inwg) > max(1e-5, tol_rel * abs(dp_inwg)):
            errors.append(
                f"Orifice DeltaP mismatch: claimed {claimed_dp_inwg:.6f} vs quadratic true {dp_inwg:.6f} in. wg "
                "(DeltaP scales quadratically with DeltaQ^2, not linearly)"
            )

    if claimed_passes is not None and bool(claimed_passes) != true_passes:
        errors.append(
            f"Pressurization pass/fail mismatch: claimed_passes={claimed_passes} vs true={true_passes}"
        )

    return {
        "pass": len(errors) == 0,
        "delta_q_cfm": round(delta_q, 4),
        "dp_inwg": round(dp_inwg, 6),
        "dp_pa": round(dp_pa, 4),
        "req_abs_dq_cfm": round(req_abs_dq, 4),
        "true_passes": true_passes,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Axis C: SPLIT Test-Time Compute Allocation (arXiv:2610.23255v1)
# ---------------------------------------------------------------------------

def _split_success_prob(
    generators: Sequence[Dict[str, float]],
    budget_B: float,
    tau: float,
    f: float,
    c_v: float,
    k: int = 1,
    disable_verifier_at_n1: bool = True,
    simpson_steps: int = 400,
) -> Tuple[float, List[int]]:
    """
    Compute verified success probability S from arXiv:2610.23255v1 Proposition 1:
      n_m = floor(w_m * B / (c_m + k * c_v))
      a_m = tau * p_m, s_m = a_m + f * (1 - p_m)
    Uses exact closed form for single active generator and Simpson's rule for multi-generator.
    At total N == 1, disabling verifier filtering gives S = p_m instead of tau * p_m.
    """
    ns: List[int] = []
    active: List[Tuple[int, float, float, float]] = []  # (n_m, p_m, a_m, s_m)
    for g in generators:
        w = float(g["w"])
        c = float(g["c"])
        p = float(g["p"])
        n_m = int(math.floor((w * budget_B + 1e-12) / (c + k * c_v)))
        ns.append(n_m)
        if n_m > 0:
            a_m = tau * p
            s_m = a_m + f * (1.0 - p)
            active.append((n_m, p, a_m, s_m))

    total_n = sum(ns)
    if total_n == 0:
        return 0.0, ns

    if total_n == 1 and disable_verifier_at_n1:
        # Only one active generator with n_m == 1; verifier filtering at N=1 only drops true positives
        return active[0][1], ns

    if len(active) == 1:
        n_m, _p, a_m, s_m = active[0]
        if s_m <= 0.0:
            return 0.0, ns
        return (a_m / s_m) * (1.0 - (1.0 - s_m) ** n_m), ns

    # Multi-generator Prop. 1 integral via composite Simpson's rule on [0, 1]
    M = simpson_steps if simpson_steps % 2 == 0 else simpson_steps + 1
    h = 1.0 / M

    def integrand(u: float) -> float:
        total = 0.0
        for idx, (n_m, _p, a_m, s_m) in enumerate(active):
            term = n_m * a_m * ((1.0 - s_m * u) ** (n_m - 1))
            for jdx, (n_l, _pl, _al, s_l) in enumerate(active):
                if jdx != idx:
                    term *= (1.0 - s_l * u) ** n_l
            total += term
        return total

    acc = integrand(0.0) + integrand(1.0)
    for i in range(1, M):
        coeff = 4.0 if (i % 2 == 1) else 2.0
        acc += coeff * integrand(i * h)
    return acc * h / 3.0, ns


def verify_split_compute_allocation(
    generators: Sequence[Dict[str, float]],
    budget_B: float,
    tau: float,
    f: float,
    c_v: float,
    k: int = 1,
    use_verifier_at_n1: bool = False,
    claimed_S: Optional[float] = None,
    claimed_optimal: Optional[bool] = None,
    tol_abs: float = 0.005,
) -> Dict[str, Any]:
    """
    Verify SPLIT (arXiv:2610.23255v1) test-time compute allocation under an imperfect verifier.
    Checks:
      1. Exact / Simpson verified success probability S vs claimed_S.
      2. N=1 verifier-filtering trap (SWE-Bench Verified 32.5% -> 25.1% drop): using a verifier
         at N=1 strictly degrades success from p to tau*p.
      3. Optimality check against pure single-generator allocations (e.g. catches strongest-only
         yielding n=0 or uniform 50/50 losing +24 pp to optimal tight-budget allocation).
    """
    errors: List[str] = []
    disable_at_n1 = not use_verifier_at_n1
    S_val, ns = _split_success_prob(
        generators, budget_B, tau, f, c_v, k=k, disable_verifier_at_n1=disable_at_n1
    )
    total_n = sum(ns)

    if total_n == 1 and use_verifier_at_n1 and tau < 1.0:
        S_no_ver, _ = _split_success_prob(
            generators, budget_B, tau, f, c_v, k=k, disable_verifier_at_n1=True
        )
        errors.append(
            f"SPLIT N=1 verifier trap: filtering at N=1 drops success from {S_no_ver:.4f} to {S_val:.4f} "
            "(disable verifier filtering when total N=1)"
        )

    if claimed_S is not None and abs(claimed_S - S_val) > tol_abs:
        errors.append(
            f"SPLIT verified success S mismatch: claimed {claimed_S:.4f} vs true {S_val:.4f} (counts={ns})"
        )

    # Compare against best pure single-generator allocation (w_m = 1.0)
    best_pure_S = S_val
    best_pure_idx = -1
    for idx, g in enumerate(generators):
        pure_gens = [{"p": g["p"], "c": g["c"], "w": 1.0}]
        s_pure, _ = _split_success_prob(
            pure_gens, budget_B, tau, f, c_v, k=k, disable_verifier_at_n1=True
        )
        if s_pure > best_pure_S + 1e-6:
            best_pure_S = s_pure
            best_pure_idx = idx

    is_suboptimal = best_pure_S > S_val + 0.01
    if claimed_optimal is True and is_suboptimal:
        errors.append(
            f"SPLIT allocation suboptimal: claimed optimal S={S_val:.4f} (counts={ns}) is beaten by "
            f"generator[{best_pure_idx}] pure allocation S={best_pure_S:.4f} (+{(best_pure_S - S_val)*100:.2f} pp)"
        )

    return {
        "pass": len(errors) == 0,
        "counts": ns,
        "total_n": total_n,
        "S": round(S_val, 6),
        "best_pure_S": round(best_pure_S, 6),
        "is_suboptimal": is_suboptimal,
        "errors": errors,
    }


def _beta_binomial_majority_prob(k: int, mean_p: float, kappa: float) -> float:
    """
    Exact closed-form E_{q ~ Beta(kappa*p, kappa*(1-p))}[P(Bin(k, q) >= (k+1)/2)]
    using log-gamma (Beta-Binomial PMF sum). Exact to machine precision.
    """
    if k <= 0 or k % 2 == 0:
        raise ValueError("k must be a positive odd integer.")
    if k == 1:
        return mean_p
    alpha = kappa * mean_p
    beta = kappa * (1.0 - mean_p)
    log_B_ab = math.lgamma(alpha) + math.lgamma(beta) - math.lgamma(alpha + beta)
    thresh = (k + 1) // 2
    total = 0.0
    for j in range(thresh, k + 1):
        log_comb = math.lgamma(k + 1) - math.lgamma(j + 1) - math.lgamma(k - j + 1)
        log_B_num = math.lgamma(alpha + j) + math.lgamma(beta + k - j) - math.lgamma(alpha + beta + k)
        total += math.exp(log_comb + log_B_num - log_B_ab)
    return total


def verify_split_correlated_reverification(
    p_gen: float,
    tau: float,
    kappa_c: float,
    f: float,
    kappa_w: float,
    budget_B: float,
    c_gen: float,
    c_v: float,
    k_votes: int,
    claimed_improves_over_k1: Optional[bool] = None,
    claimed_S_k: Optional[float] = None,
    tol_abs: float = 0.005,
) -> Dict[str, Any]:
    """
    Verify SPLIT (arXiv:2610.23255v1) Correlated Majority-of-k Re-Verification under
    Beta-Binomial latent verifier propensity D_c = Beta(kappa_c*tau, kappa_c*(1-tau)),
    D_w = Beta(kappa_w*f, kappa_w*(1-f)).
    Blocks claims that k > 1 re-verification helps when T_k/F_k < tau/f or when
    reduced sample count N_k = floor(B / (c_gen + k*c_v)) causes S_{N_k}(k) < S_{N_1}(1).
    """
    errors: List[str] = []
    if k_votes <= 0 or k_votes % 2 == 0:
        raise ValueError("k_votes must be a positive odd integer.")

    T_k = _beta_binomial_majority_prob(k_votes, tau, kappa_c)
    F_k = _beta_binomial_majority_prob(k_votes, f, kappa_w)
    ratio_1 = tau / f if f > 0 else float("inf")
    ratio_k = T_k / F_k if F_k > 0 else float("inf")

    n_1 = int(math.floor((budget_B + 1e-12) / (c_gen + c_v)))
    n_k = int(math.floor((budget_B + 1e-12) / (c_gen + k_votes * c_v)))

    def _s_single(n: int, t_eff: float, f_eff: float) -> float:
        if n <= 0:
            return 0.0
        a = t_eff * p_gen
        s = a + f_eff * (1.0 - p_gen)
        return (a / s) * (1.0 - (1.0 - s) ** n) if s > 0 else 0.0

    S_1 = _s_single(n_1, tau, f)
    S_k = _s_single(n_k, T_k, F_k)
    true_improves = (S_k > S_1 + 1e-9)

    if claimed_S_k is not None and abs(claimed_S_k - S_k) > tol_abs:
        errors.append(
            f"Correlated majority-of-{k_votes} S_k mismatch: claimed {claimed_S_k:.4f} vs true {S_k:.4f} "
            f"(T_k={T_k:.4f}, F_k={F_k:.4f}, N_k={n_k})"
        )

    if claimed_improves_over_k1 is True and not true_improves:
        errors.append(
            f"Correlated re-verification k={k_votes} HURTS performance: S_k={S_k:.4f} (N_k={n_k}, T_k/F_k={ratio_k:.4f}) "
            f"<= S_1={S_1:.4f} (N_1={n_1}, tau/f={ratio_1:.4f}); keep k=1"
        )

    return {
        "pass": len(errors) == 0,
        "k_votes": k_votes,
        "T_k": round(T_k, 6),
        "F_k": round(F_k, 6),
        "ratio_1": round(ratio_1, 4),
        "ratio_k": round(ratio_k, 4),
        "N_1": n_1,
        "N_k": n_k,
        "S_1": round(S_1, 6),
        "S_k": round(S_k, 6),
        "true_improves": true_improves,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Repair Hint Builder & Deterministic Selftest
# ---------------------------------------------------------------------------

def build_w103_aci18_ashrae170_split_hint(findings: Any) -> str:
    """Compact repair hint injected into serve.py post-run gatekeeper prompt."""
    return (
        "W103_ACI18_ASHRAE170_SPLIT: "
        "(1) ACI 318-19 §18.7.3.2 SCWB requires sum(M_nc)>=1.2*sum(M_nb) including §6.3.2 effective slab steel; "
        "(2) §18.8.4/Table 18.8.4.3 SMF joint shear uses 1.25*f_y probable tension, phi=0.85, and exact gamma in {20,15,12,8} (never default gamma=20); "
        "(3) ASHRAE 170-2021 Table 7-1 distinguishes OA ACH vs Total ACH (OR 4/20+, AIIR 2/12- 100% direct exhaust, PE 2/12+) and quadratic orifice DeltaP=sgn(DeltaQ)*(DeltaQ/(2610*A_eff))^2 (>=0.01 in. wg); "
        "(4) SPLIT (arXiv:2610.23255v1) disables verifier at N=1 and blocks correlated k>1 re-verification when T_k/F_k<tau/f or S_k<=S_1."
    )


def run_wave103_selftest() -> Dict[str, Any]:
    """Run all 12 deterministic pass + sabotage checks for Wave 103 (v10.90)."""
    checks: Dict[str, bool] = {}

    # 1. ACI 318-19 SCWB: true FAIL (ratio 1.040 < 1.20) vs FALSE PASS trap
    r1_ok = verify_aci318_19_scwb_ratio(
        sum_M_nc_kip_ft=1040.0,
        A_s_top_in2=5.0,
        A_s_bot_in2=4.0,
        A_s_slab_in2=1.2,
        b_w_in=20.0,
        d_in=21.5,
        f_c_psi=5000.0,
        f_y_psi=60000.0,
        claimed_sum_M_nb_kip_ft=1000.43,
        claimed_req_M_nc_kip_ft=1200.52,
        claimed_passes=False,
    )
    r1_trap = verify_aci318_19_scwb_ratio(
        sum_M_nc_kip_ft=1040.0,
        A_s_top_in2=5.0,
        A_s_bot_in2=4.0,
        A_s_slab_in2=1.2,
        b_w_in=20.0,
        d_in=21.5,
        f_c_psi=5000.0,
        f_y_psi=60000.0,
        claimed_sum_M_nb_kip_ft=895.15,
        claimed_req_M_nc_kip_ft=895.15,
        claimed_passes=True,
    )
    checks["aci318_scwb_clean"] = r1_ok["pass"] and (not r1_ok["true_passes"])
    checks["aci318_scwb_trap_caught"] = not r1_trap["pass"]

    # 2. ACI 318-19 SMF Joint Shear: interior unconfined gamma=15 (V_u=583.64 > phi*Vn=519.30) vs 1.0*fy / gamma=20 trap
    r2_ok = verify_aci318_19_smf_joint_shear(
        b_c_in=24.0,
        h_c_in=24.0,
        b_w_in=20.0,
        x_in=12.0,
        f_c_psi=5000.0,
        f_y_psi=60000.0,
        A_s_top_in2=5.0,
        A_s_bot_in2=4.0,
        V_col_kips=91.36,
        col_continuous=True,
        beam_continuous=True,
        transverse_confined=False,
        claimed_Vu_kips=583.64,
        claimed_gamma=15.0,
        claimed_phi_Vn_kips=519.30,
        claimed_passes=False,
    )
    r2_trap = verify_aci318_19_smf_joint_shear(
        b_c_in=24.0,
        h_c_in=24.0,
        b_w_in=20.0,
        x_in=12.0,
        f_c_psi=5000.0,
        f_y_psi=60000.0,
        A_s_top_in2=5.0,
        A_s_bot_in2=4.0,
        V_col_kips=91.36,
        col_continuous=True,
        beam_continuous=True,
        transverse_confined=False,
        claimed_Vu_kips=465.40,
        claimed_gamma=20.0,
        claimed_phi_Vn_kips=692.40,
        claimed_passes=True,
    )
    checks["aci318_joint_clean"] = r2_ok["pass"] and (not r2_ok["true_passes"])
    checks["aci318_joint_trap_caught"] = not r2_trap["pass"]

    # 3. ASHRAE 170-2021 Table 7-1 Room Ventilation (OR clean vs AIIR OA/Total & recirc trap)
    r3_ok = verify_ashrae170_room_ventilation(
        space_type="OR",
        volume_ft3=6000.0,
        oa_cfm=400.0,
        total_basis_cfm=2000.0,
        recirc_room_unit_used=False,
        claimed_oa_ach=4.0,
        claimed_total_ach=20.0,
        claimed_passes=True,
    )
    r3_trap = verify_ashrae170_room_ventilation(
        space_type="AIIR",
        volume_ft3=2250.0,
        oa_cfm=75.0,
        total_basis_cfm=75.0,
        recirc_room_unit_used=True,
        all_exhaust_directly_outdoors=False,
        claimed_passes=True,
    )
    checks["ashrae170_vent_clean"] = r3_ok["pass"] and r3_ok["true_passes"]
    checks["ashrae170_vent_trap_caught"] = not r3_trap["pass"]

    # 4. ASHRAE 170 Orifice Pressurization: clean vs undersized DeltaQ + linear DeltaP trap
    r4_ok = verify_ashrae170_pressurization_orifice(
        supply_cfm=2000.0,
        exhaust_cfm=130.5,
        return_cfm=1739.0,
        A_eff_ft2=0.50,
        required_sign="positive",
        claimed_dp_inwg=0.0100,
        claimed_passes=True,
    )
    r4_trap = verify_ashrae170_pressurization_orifice(
        supply_cfm=2000.0,
        exhaust_cfm=100.0,
        return_cfm=1800.0,
        A_eff_ft2=0.50,
        required_sign="positive",
        claimed_dp_inwg=0.00766,
        claimed_passes=True,
    )
    checks["ashrae170_orifice_clean"] = r4_ok["pass"] and r4_ok["true_passes"]
    checks["ashrae170_orifice_trap_caught"] = not r4_trap["pass"]

    # 5. SPLIT Compute Allocation (arXiv:2610.23255v1): tight-budget optimal vs uniform 50/50 trap
    gens_opt = [{"p": 0.25, "c": 1.0, "w": 1.0}, {"p": 0.65, "c": 8.0, "w": 0.0}]
    gens_unif = [{"p": 0.25, "c": 1.0, "w": 0.5}, {"p": 0.65, "c": 8.0, "w": 0.5}]
    r5_ok = verify_split_compute_allocation(
        generators=gens_opt,
        budget_B=4.0,
        tau=0.85,
        f=0.15,
        c_v=0.25,
        k=1,
        claimed_S=0.4528,
        claimed_optimal=True,
    )
    r5_trap = verify_split_compute_allocation(
        generators=gens_unif,
        budget_B=4.0,
        tau=0.85,
        f=0.15,
        c_v=0.25,
        k=1,
        use_verifier_at_n1=True,
        claimed_S=0.2125,
        claimed_optimal=True,
    )
    checks["split_alloc_clean"] = r5_ok["pass"] and (abs(r5_ok["S"] - 0.45284) < 0.001)
    checks["split_alloc_trap_caught"] = not r5_trap["pass"]

    # 6. SPLIT Correlated Majority-of-k Re-Verification: k=3 hurts (35.34% -> 27.70%)
    r6_ok = verify_split_correlated_reverification(
        p_gen=0.25,
        tau=0.45,
        kappa_c=10.0,
        f=0.25,
        kappa_w=0.5,
        budget_B=12.0,
        c_gen=1.0,
        c_v=0.5,
        k_votes=3,
        claimed_improves_over_k1=False,
        claimed_S_k=0.2770,
    )
    r6_trap = verify_split_correlated_reverification(
        p_gen=0.25,
        tau=0.45,
        kappa_c=10.0,
        f=0.25,
        kappa_w=0.5,
        budget_B=12.0,
        c_gen=1.0,
        c_v=0.5,
        k_votes=3,
        claimed_improves_over_k1=True,
        claimed_S_k=0.4000,
    )
    checks["split_reverify_clean"] = r6_ok["pass"] and (not r6_ok["true_improves"])
    checks["split_reverify_trap_caught"] = not r6_trap["pass"]

    passed = sum(1 for v in checks.values() if v)
    total = len(checks)
    return {
        "wave": 103,
        "version": "v10.90",
        "passed": passed == total,
        "score": f"{passed}/{total}",
        "checks": checks,
    }


if __name__ == "__main__":
    res = run_wave103_selftest()
    print(f"WAVE103_SELFTEST: passed={res['passed']} score={res['score']}")
    if not res["passed"]:
        for k, v in res["checks"].items():
            if not v:
                print(f"  FAILED: {k}")
        raise SystemExit(1)
