"""APEX-HERMES v10.130 (Wave 143) — Deterministic Concrete, Process & Hedge Repair Guards.

Pure-Python stdlib guards covering three verified external domains:
1. ACI 318-19 Chapter 22 (§22.6 & §8.4.4.2.2) Two-Way Punching Shear:
   - Concentric punching shear with §22.5.5.1.3 size effect lambda_s, §22.6.3.1
     sqrt(f'_c) <= 100 psi cap, Table 22.6.5.2 (v_c1, v_c2, v_c3), alpha_s (40/30/20),
     and §13.2.6.2 foundation exemption awareness.
   - Interior column eccentric moment transfer gamma_v, exact polar moment J_c
     (including b_1*d^3/6), and combined shear stress v_u vs phi*v_c.
2. ISO 5167-2:2022 Orifice Plate & ASME PTC 19.3 TW-2016 Thermowell Wake Frequency:
   - Iterative Reader-Harris/Gallagher (RHG) discharge coefficient C, expansibility
     factor epsilon, velocity-of-approach E_v, mass flow q_m, and exact §5.4 PPL.
   - Reynolds-dependent Strouhal N_S(Re_B), tip-diameter shedding f_s, and in-line
     lock-in resonance band (0.4 <= f_s/f_n^c <= 0.6) gate.
3. Hedge — Verifying and Repairing LLM Reasoning When Step Dependencies Are Uncertain
   (Zekai Wu et al., arXiv:2612.10817, Dec 2026):
   - Reach-probability upper bound Eq. (1) & expected influence Eq. (2) (Prop. 1).
   - Delta-bounded minimum-cost rollback 0/1 knapsack Eq. (3) (Prop. 3).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# Axis 1: ACI 318-19 Chapter 22 — Two-Way Punching Shear
# ---------------------------------------------------------------------------

_ACI_ALPHA_S: Dict[str, float] = {
    "interior": 40.0,
    "edge": 30.0,
    "corner": 20.0,
}


def aci318_19_concentric_punching_guard(
    c1_in: float,
    c2_in: float,
    d_in: float,
    fc_psi: float,
    v_u_kips: float,
    column_location: str = "interior",
    lam: float = 1.0,
    phi: float = 0.75,
    is_foundation: bool = False,
    has_min_shear_reinf: bool = False,
    claimed_phi_vc_kips: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """ACI 318-19 §22.6.5.2 concentric two-way punching shear guard (US customary)."""
    loc = column_location.strip().lower()
    if loc not in _ACI_ALPHA_S:
        raise ValueError(f"Unsupported column_location: {column_location}")
    alpha_s = _ACI_ALPHA_S[loc]

    c1 = float(c1_in)
    c2 = float(c2_in)
    d = float(d_in)
    if loc == "interior":
        b_0 = 2.0 * (c1 + d) + 2.0 * (c2 + d)
    elif loc == "edge":
        b_0 = 2.0 * (c1 + 0.5 * d) + (c2 + d)
    else:
        b_0 = (c1 + 0.5 * d) + (c2 + 0.5 * d)

    beta = max(c1, c2) / max(min(c1, c2), 1e-9)
    sqrt_fc_raw = math.sqrt(float(fc_psi))
    sqrt_fc = min(sqrt_fc_raw, 100.0)  # §22.6.3.1 cap

    lam_s_formula = min(1.0, math.sqrt(2.0 / (1.0 + d / 10.0)))
    lam_s = 1.0 if (is_foundation or has_min_shear_reinf) else lam_s_formula

    v_c1 = 4.0 * lam_s * float(lam) * sqrt_fc
    v_c2 = (2.0 + 4.0 / beta) * lam_s * float(lam) * sqrt_fc
    v_c3 = (2.0 + (alpha_s * d) / b_0) * lam_s * float(lam) * sqrt_fc
    v_c = min(v_c1, v_c2, v_c3)

    phi_vc_psi = float(phi) * v_c
    phi_vc_kips = (phi_vc_psi * b_0 * d) / 1000.0
    dc_ratio = float(v_u_kips) / max(phi_vc_kips, 1e-9)

    flags: List[str] = []
    status = "PASS" if dc_ratio <= 1.0 + 1e-9 else "FAIL_CAPACITY"
    if sqrt_fc_raw > 100.0:
        flags.append("SEC_22_6_3_1_SQRT_FC_CAPPED_AT_100_PSI")

    if claimed_phi_vc_kips is not None:
        c_val = float(claimed_phi_vc_kips)
        if not is_foundation and not has_min_shear_reinf and lam_s < 0.99:
            no_lams_kips = phi_vc_kips / lam_s
            if abs(c_val - no_lams_kips) / max(no_lams_kips, 1e-9) < 0.015:
                flags.append("TRAP_OMITTED_LAMBDA_S_ACI318_14_LEGACY")
        if sqrt_fc_raw > 100.0:
            no_cap_kips = phi_vc_kips * (sqrt_fc_raw / 100.0)
            if abs(c_val - no_cap_kips) / max(no_cap_kips, 1e-9) < 0.015:
                flags.append("TRAP_OMITTED_SQRT_FC_100_PSI_CAP")
        if abs(c_val - phi_vc_kips) / max(phi_vc_kips, 1e-9) > rel_tol:
            status = "FAIL_AUDIT"

    return {
        "guard": "aci318_19_concentric_punching_guard",
        "status": status,
        "b_0_in": round(b_0, 4),
        "beta": round(beta, 4),
        "lambda_s": round(lam_s, 6),
        "v_c_psi": round(v_c, 4),
        "phi_v_c_psi": round(phi_vc_psi, 4),
        "phi_V_c_kips": round(phi_vc_kips, 3),
        "dc_ratio": round(dc_ratio, 4),
        "flags": flags,
    }


def aci318_19_eccentric_punching_guard(
    c1_in: float,
    c2_in: float,
    d_in: float,
    fc_psi: float,
    v_u_kips: float,
    m_u_kipft: float,
    lam: float = 1.0,
    phi: float = 0.75,
    claimed_vu_psi: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """ACI 318-19 §8.4.4.2.2 interior column-slab eccentric moment transfer punching guard."""
    c1 = float(c1_in)
    c2 = float(c2_in)
    d = float(d_in)
    b1 = c1 + d
    b2 = c2 + d
    b0 = 2.0 * (b1 + b2)

    gamma_f = 1.0 / (1.0 + (2.0 / 3.0) * math.sqrt(b1 / b2))
    gamma_v = 1.0 - gamma_f
    j_c = (d * (b1 ** 3)) / 6.0 + (b1 * (d ** 3)) / 6.0 + (d * b2 * (b1 ** 2)) / 2.0

    m_u_lb_in = float(m_u_kipft) * 12000.0
    v_uv_psi = (float(v_u_kips) * 1000.0) / (b0 * d)
    v_mom_psi = (gamma_v * m_u_lb_in * (0.5 * b1)) / j_c
    v_u_max_psi = v_uv_psi + v_mom_psi

    base = aci318_19_concentric_punching_guard(
        c1_in=c1, c2_in=c2, d_in=d, fc_psi=fc_psi, v_u_kips=v_u_kips,
        column_location="interior", lam=lam, phi=phi,
    )
    phi_vc_psi = base["phi_v_c_psi"]
    dc_ratio = v_u_max_psi / max(phi_vc_psi, 1e-9)

    flags: List[str] = []
    status = "PASS" if dc_ratio <= 1.0 + 1e-9 else "FAIL_CAPACITY"

    if claimed_vu_psi is not None:
        cv = float(claimed_vu_psi)
        gamma_v_swapped = 1.0 - 1.0 / (1.0 + (2.0 / 3.0) * math.sqrt(b2 / b1))
        vu_swapped = v_uv_psi + (gamma_v_swapped * m_u_lb_in * (0.5 * b1)) / j_c
        vu_no_gammav = v_uv_psi + (m_u_lb_in * (0.5 * b1)) / j_c
        if abs(b1 - b2) > 1e-3 and abs(cv - vu_swapped) / max(vu_swapped, 1e-9) < 0.015:
            flags.append("TRAP_SWAPPED_B1_B2_IN_GAMMA_V")
        if abs(cv - vu_no_gammav) / max(vu_no_gammav, 1e-9) < 0.015:
            flags.append("TRAP_OMITTED_GAMMA_V_FULL_MOMENT")
        if abs(cv - v_uv_psi) / max(v_uv_psi, 1e-9) < 0.015 and v_mom_psi > 5.0:
            flags.append("TRAP_IGNORED_MOMENT_TRANSFER")
        if abs(cv - v_u_max_psi) / max(v_u_max_psi, 1e-9) > rel_tol:
            status = "FAIL_AUDIT"

    return {
        "guard": "aci318_19_eccentric_punching_guard",
        "status": status,
        "b_1_in": round(b1, 4),
        "b_2_in": round(b2, 4),
        "gamma_v": round(gamma_v, 6),
        "J_c_in4": round(j_c, 2),
        "v_uv_psi": round(v_uv_psi, 4),
        "v_mom_psi": round(v_mom_psi, 4),
        "v_u_max_psi": round(v_u_max_psi, 4),
        "phi_v_c_psi": phi_vc_psi,
        "dc_ratio": round(dc_ratio, 4),
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# Axis 2: ISO 5167-2:2022 Orifice Plate & ASME PTC 19.3 TW-2016 Thermowell
# ---------------------------------------------------------------------------


def iso5167_rhg_c(beta: float, re_d: float, d_pipe_mm: float, tap_type: str = "flange") -> float:
    """ISO 5167-2:2022 Reader-Harris/Gallagher (RHG) discharge coefficient C."""
    t = tap_type.strip().lower()
    if t == "corner":
        l1 = l2p = 0.0
    elif t == "flange":
        l1 = l2p = 25.4 / float(d_pipe_mm)
    elif t in ("d_d2", "d-d/2", "radius"):
        l1, l2p = 1.0, 0.47
    else:
        raise ValueError(f"Unsupported tap_type: {tap_type}")

    a_val = ((19000.0 * beta) / re_d) ** 0.8
    m2p = (2.0 * l2p) / (1.0 - beta)
    c_val = (
        0.5961
        + 0.0261 * (beta ** 2)
        - 0.216 * (beta ** 8)
        + 0.000521 * (((1e6 * beta) / re_d) ** 0.7)
        + (0.0188 + 0.0063 * a_val) * (beta ** 3.5) * ((1e6 / re_d) ** 0.3)
        + (0.043 + 0.080 * math.exp(-10.0 * l1) - 0.123 * math.exp(-7.0 * l1))
        * (1.0 - 0.11 * a_val)
        * ((beta ** 4) / (1.0 - beta ** 4))
        - 0.031 * (m2p - 0.8 * (m2p ** 1.1)) * (beta ** 1.3)
    )
    if d_pipe_mm < 71.12:
        c_val += 0.011 * (0.75 - beta) * (2.8 - d_pipe_mm / 25.4)
    return c_val


def iso5167_2_orifice_flow_guard(
    d_pipe_mm: float,
    d_orifice_mm: float,
    p1_pa: float,
    delta_p_pa: float,
    rho1_kgm3: float,
    mu_pas: float,
    kappa_isentropic: Optional[float] = 1.30,
    tap_type: str = "flange",
    claimed_qm_kgs: Optional[float] = None,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """ISO 5167-2:2022 square-edged orifice plate mass flow & permanent pressure loss guard."""
    d_m = float(d_pipe_mm) / 1000.0
    d_orif_m = float(d_orifice_mm) / 1000.0
    beta = d_orif_m / d_m
    if not (0.10 <= beta <= 0.75):
        raise ValueError(f"beta={beta:.4f} outside ISO 5167-2 validity [0.10, 0.75]")

    p2_over_p1 = (float(p1_pa) - float(delta_p_pa)) / float(p1_pa)
    if kappa_isentropic is None:
        eps = 1.0
    else:
        if p2_over_p1 < 0.75:
            raise ValueError(f"p2/p1={p2_over_p1:.4f} < 0.75 violates ISO 5167-2 expansibility limit")
        eps = 1.0 - (0.351 + 0.256 * (beta ** 4) + 0.93 * (beta ** 8)) * (
            1.0 - (p2_over_p1 ** (1.0 / float(kappa_isentropic)))
        )

    e_v = 1.0 / math.sqrt(1.0 - beta ** 4)
    area_orif = 0.25 * math.pi * (d_orif_m ** 2)
    geom_factor = e_v * eps * area_orif * math.sqrt(2.0 * float(delta_p_pa) * float(rho1_kgm3))

    c_val = 0.60
    q_m = 0.0
    re_d = 1e6
    for _ in range(25):
        q_m_new = c_val * geom_factor
        re_d = (4.0 * q_m_new) / (math.pi * float(mu_pas) * d_m)
        c_new = iso5167_rhg_c(beta, re_d, d_pipe_mm, tap_type=tap_type)
        if abs(q_m_new - q_m) / max(q_m_new, 1e-12) < 1e-10:
            q_m = q_m_new
            c_val = c_new
            break
        q_m, c_val = q_m_new, c_new

    rad_ppl = math.sqrt(1.0 - (beta ** 4) * (1.0 - c_val ** 2))
    ppl_pa = ((rad_ppl - c_val * (beta ** 2)) / (rad_ppl + c_val * (beta ** 2))) * float(delta_p_pa)

    flags: List[str] = []
    status = "PASS"
    if claimed_qm_kgs is not None:
        cq = float(claimed_qm_kgs)
        q_no_ev = q_m / e_v
        q_no_eps = q_m / eps
        if abs(cq - q_no_ev) / max(q_no_ev, 1e-9) < 0.01:
            flags.append("TRAP_OMITTED_VELOCITY_OF_APPROACH_EV")
        if kappa_isentropic is not None and abs(cq - q_no_eps) / max(q_no_eps, 1e-9) < 0.01:
            flags.append("TRAP_OMITTED_COMPRESSIBLE_EXPANSIBILITY_EPS")
        if abs(cq - q_m) / max(q_m, 1e-9) > rel_tol:
            status = "FAIL"

    return {
        "guard": "iso5167_2_orifice_flow_guard",
        "status": status,
        "beta": round(beta, 5),
        "E_v": round(e_v, 6),
        "epsilon": round(eps, 6),
        "C_rhg": round(c_val, 6),
        "Re_D": round(re_d, 1),
        "q_m_kg_s": round(q_m, 6),
        "ppl_kpa": round(ppl_pa / 1000.0, 3),
        "flags": flags,
    }


def asme_ptc19_3_tw_strouhal(re_b: float) -> float:
    """ASME PTC 19.3 TW-2016 Reynolds-dependent Strouhal number N_S(Re_B)."""
    re = float(re_b)
    if re < 1300.0:
        return 0.22 * (1.0 - 22.0 / max(re, 22.0))
    if re <= 5e5:
        lg = math.log10(re / 1300.0)
        return 0.213 - 0.0248 * (lg ** 2) + 0.0095 * (lg ** 3)
    return 0.22


def asme_ptc19_3_tw_wake_guard(
    tip_diam_mm: float,
    root_diam_mm: float,
    velocity_m_s: float,
    rho_kgm3: float,
    mu_pas: float,
    f_n_installed_hz: float,
    low_density_gas_nsc_gt_2p5: bool = False,
    cyclic_stress_passes: bool = False,
    claimed_fs_hz: Optional[float] = None,
    claimed_pass: Optional[bool] = None,
) -> Dict[str, Any]:
    """ASME PTC 19.3 TW-2016 thermowell wake frequency & in-line resonance guard."""
    b_m = float(tip_diam_mm) / 1000.0
    a_m = float(root_diam_mm) / 1000.0
    re_b = (float(rho_kgm3) * float(velocity_m_s) * b_m) / float(mu_pas)
    n_s = asme_ptc19_3_tw_strouhal(re_b)
    f_s = n_s * float(velocity_m_s) / b_m
    ratio = f_s / float(f_n_installed_hz)

    if low_density_gas_nsc_gt_2p5 and re_b < 1e5:
        passes_resonance = ratio <= 0.80
        regime = "LOW_DENSITY_GAS_LIMIT_0_8"
    else:
        if ratio < 0.40:
            passes_resonance = True
            regime = "BELOW_INLINE_LOCKIN_0_4"
        elif ratio <= 0.60:
            passes_resonance = False
            regime = "FAIL_INLINE_RESONANCE_BAND_0_4_TO_0_6"
        elif ratio < 0.80 and cyclic_stress_passes:
            passes_resonance = True
            regime = "ABOVE_INLINE_WITH_CYCLIC_STRESS_PASS"
        else:
            passes_resonance = False
            regime = "FAIL_TRANSVERSE_OR_UNVERIFIED_INLINE"

    flags: List[str] = []
    status = "PASS" if passes_resonance else "FAIL_RESONANCE"

    if claimed_pass is True and not passes_resonance:
        if ratio <= 0.80:
            flags.append("TRAP_TRANSVERSE_ONLY_MISSED_INLINE_RESONANCE")
        status = "FAIL_AUDIT"
    if claimed_fs_hz is not None:
        cfs = float(claimed_fs_hz)
        fs_legacy_022 = 0.22 * float(velocity_m_s) / b_m
        fs_wrong_root_a = asme_ptc19_3_tw_strouhal(
            (float(rho_kgm3) * float(velocity_m_s) * a_m) / float(mu_pas)
        ) * float(velocity_m_s) / a_m
        if abs(cfs - fs_legacy_022) / max(fs_legacy_022, 1e-9) < 0.015 and abs(n_s - 0.22) > 0.01:
            flags.append("TRAP_LEGACY_1974_FIXED_STROUHAL_0_22")
        if abs(cfs - fs_wrong_root_a) / max(fs_wrong_root_a, 1e-9) < 0.02 and abs(a_m - b_m) > 1e-4:
            flags.append("TRAP_USED_ROOT_DIAMETER_A_INSTEAD_OF_TIP_B")
        if abs(cfs - f_s) / max(f_s, 1e-9) > 0.02:
            status = "FAIL_AUDIT"

    return {
        "guard": "asme_ptc19_3_tw_wake_guard",
        "status": status,
        "Re_B": round(re_b, 1),
        "N_S": round(n_s, 6),
        "f_s_hz": round(f_s, 4),
        "freq_ratio": round(ratio, 4),
        "passes_resonance": passes_resonance,
        "regime": regime,
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# Axis 3: Hedge — Uncertain Step Dependencies & Rollback Knapsack (arXiv:2612.10817)
# ---------------------------------------------------------------------------


def hedge_reach_influence_guard(
    n_claims: int,
    edge_probs: Dict[Tuple[int, int], float],
    output_weights: Dict[int, float],
    prior_err_probs: Optional[Sequence[float]] = None,
    sensitivity: Optional[Sequence[float]] = None,
    probe_costs: Optional[Sequence[float]] = None,
) -> Dict[str, Any]:
    """Hedge Eq. (1)-(2) reach-probability upper bound & expected influence (arXiv:2612.10817)."""
    # rho_bar[j][i] = upper bound on P(j reaches i) for j <= i
    rho_bar: List[List[float]] = [[0.0] * n_claims for _ in range(n_claims)]
    for j in range(n_claims):
        rho_bar[j][j] = 1.0
        for i in range(j + 1, n_claims):
            prod_no_reach = 1.0
            for k in range(j, i):
                pi_ki = float(edge_probs.get((k, i), 0.0))
                if pi_ki > 0.0 and rho_bar[j][k] > 0.0:
                    prod_no_reach *= 1.0 - pi_ki * rho_bar[j][k]
            rho_bar[j][i] = 1.0 - prod_no_reach

    expected_influence = [
        sum(float(w) * rho_bar[i][o] for o, w in output_weights.items() if i <= o < n_claims)
        for i in range(n_claims)
    ]

    scores: Optional[List[float]] = None
    if prior_err_probs is not None and sensitivity is not None and probe_costs is not None:
        scores = [
            (float(prior_err_probs[i]) * float(sensitivity[i]) / max(float(probe_costs[i]), 1e-9))
            * expected_influence[i]
            for i in range(n_claims)
        ]

    return {
        "guard": "hedge_reach_influence_guard",
        "status": "PASS",
        "rho_bar": [[round(v, 6) for v in row] for row in rho_bar],
        "expected_influence": [round(v, 6) for v in expected_influence],
        "probe_scores": None if scores is None else [round(v, 6) for v in scores],
    }


def hedge_rollback_knapsack_guard(
    refuted_idx: int,
    reach_from_refuted: Sequence[float],
    token_costs: Sequence[float],
    delta: float = 0.10,
    claimed_regen_indices: Optional[Sequence[int]] = None,
) -> Dict[str, Any]:
    """Hedge Eq. (3) / Prop. 3 delta-bounded minimum-cost rollback 0/1 knapsack guard."""
    n = len(reach_from_refuted)
    downstream = list(range(refuted_idx + 1, n))

    keep_free = [j for j in downstream if float(reach_from_refuted[j]) <= 0.0]
    candidates = [j for j in downstream if float(reach_from_refuted[j]) > 0.0]
    candidates.sort(
        key=lambda j: float(token_costs[j]) / float(reach_from_refuted[j]),
        reverse=True,
    )

    kept = list(keep_free)
    cum_miss = 0.0
    for j in candidates:
        r_j = float(reach_from_refuted[j])
        if cum_miss + r_j <= float(delta) + 1e-12:
            kept.append(j)
            cum_miss += r_j
    kept.sort()
    kept_set = set(kept)
    regen = [j for j in downstream if j not in kept_set]
    regen_tokens = sum(float(token_costs[j]) for j in regen)

    flags: List[str] = []
    status = "PASS_CERTIFIED"
    claimed_miss_bound: Optional[float] = None
    if claimed_regen_indices is not None:
        c_regen_set = set(int(x) for x in claimed_regen_indices)
        claimed_miss_bound = sum(
            float(reach_from_refuted[j]) for j in downstream if j not in c_regen_set
        )
        if claimed_miss_bound > float(delta) + 1e-12:
            status = "FAIL_CONTAMINATION_EXCEEDS_DELTA"
            flags.append("TRAP_NAIVE_COMPILED_ROLLBACK_MISSES_DEPENDENTS")

    return {
        "guard": "hedge_rollback_knapsack_guard",
        "status": status,
        "delta": float(delta),
        "keep_indices": kept,
        "regen_indices": regen,
        "miss_bound": round(cum_miss, 6),
        "regen_tokens": round(regen_tokens, 2),
        "claimed_miss_bound": None if claimed_miss_bound is None else round(claimed_miss_bound, 6),
        "flags": flags,
    }


def run_wave143_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified dispatcher for Wave 143 (v10.130) guards."""
    results: Dict[str, Any] = {}
    if "aci_concentric" in payload:
        results["aci_concentric"] = aci318_19_concentric_punching_guard(**payload["aci_concentric"])
    if "aci_eccentric" in payload:
        results["aci_eccentric"] = aci318_19_eccentric_punching_guard(**payload["aci_eccentric"])
    if "iso_orifice" in payload:
        results["iso_orifice"] = iso5167_2_orifice_flow_guard(**payload["iso_orifice"])
    if "asme_thermowell" in payload:
        results["asme_thermowell"] = asme_ptc19_3_tw_wake_guard(**payload["asme_thermowell"])
    if "hedge_reach" in payload:
        results["hedge_reach"] = hedge_reach_influence_guard(**payload["hedge_reach"])
    if "hedge_rollback" in payload:
        results["hedge_rollback"] = hedge_rollback_knapsack_guard(**payload["hedge_rollback"])
    return results


# ---------------------------------------------------------------------------
# 12 Deterministic Selftests
# ---------------------------------------------------------------------------


def _run_selftests() -> None:
    passed = 0
    total = 12

    # 1. ACI 318-19 Thick transfer slab (d=30 in): phi*Vc=972.00 kips vs Vu=1100 -> FAIL_CAPACITY
    r1 = aci318_19_concentric_punching_guard(
        c1_in=24.0, c2_in=24.0, d_in=30.0, fc_psi=5000.0, v_u_kips=1100.0,
    )
    assert (
        r1["status"] == "FAIL_CAPACITY"
        and abs(r1["phi_V_c_kips"] - 972.0) < 0.1
        and abs(r1["lambda_s"] - 0.707107) < 1e-4
    ), r1
    passed += 1

    # 2. ACI 318-19 Trap: omitting lambda_s on d=30 in slab (1374.62 kips -> FAIL_AUDIT + flag)
    r2 = aci318_19_concentric_punching_guard(
        c1_in=24.0, c2_in=24.0, d_in=30.0, fc_psi=5000.0, v_u_kips=1100.0,
        claimed_phi_vc_kips=1374.62,
    )
    assert r2["status"] == "FAIL_AUDIT" and "TRAP_OMITTED_LAMBDA_S_ACI318_14_LEGACY" in r2["flags"], r2
    passed += 1

    # 3. ACI 318-19 Eccentric moment transfer PASS (18x30 col, d=7.5 in, vu=186.25 vs 189.74 psi)
    r3 = aci318_19_eccentric_punching_guard(
        c1_in=18.0, c2_in=30.0, d_in=7.5, fc_psi=4000.0, v_u_kips=95.0, m_u_kipft=180.0,
        claimed_vu_psi=186.2545,
    )
    assert r3["status"] == "PASS" and abs(r3["J_c_in4"] - 113961.09) < 1.0, r3
    passed += 1

    # 4. ACI 318-19 Eccentric Traps: swapped b1/b2 (208.56 psi) & omitted gamma_v (342.19 psi)
    r4a = aci318_19_eccentric_punching_guard(
        c1_in=18.0, c2_in=30.0, d_in=7.5, fc_psi=4000.0, v_u_kips=95.0, m_u_kipft=180.0,
        claimed_vu_psi=208.56,
    )
    r4b = aci318_19_eccentric_punching_guard(
        c1_in=18.0, c2_in=30.0, d_in=7.5, fc_psi=4000.0, v_u_kips=95.0, m_u_kipft=180.0,
        claimed_vu_psi=342.19,
    )
    assert (
        "TRAP_SWAPPED_B1_B2_IN_GAMMA_V" in r4a["flags"]
        and "TRAP_OMITTED_GAMMA_V_FULL_MOMENT" in r4b["flags"]
    ), (r4a, r4b)
    passed += 1

    # 5. ISO 5167-2:2022 Gas Orifice PASS (NPS 4 Sch 40, beta=0.60, q_m=3.089405 kg/s, PPL=125.932 kPa)
    r5 = iso5167_2_orifice_flow_guard(
        d_pipe_mm=102.26, d_orifice_mm=61.356, p1_pa=1.0e6, delta_p_pa=200e3,
        rho1_kgm3=7.40, mu_pas=1.1e-5, kappa_isentropic=1.30, tap_type="flange",
        claimed_qm_kgs=3.089405,
    )
    assert (
        r5["status"] == "PASS"
        and abs(r5["q_m_kg_s"] - 3.089405) < 1e-4
        and abs(r5["ppl_kpa"] - 125.932) < 0.05
    ), r5
    passed += 1

    # 6. ISO 5167-2 Traps: omitted E_v (2.8823) & omitted epsilon (3.2973)
    r6a = iso5167_2_orifice_flow_guard(
        d_pipe_mm=102.26, d_orifice_mm=61.356, p1_pa=1.0e6, delta_p_pa=200e3,
        rho1_kgm3=7.40, mu_pas=1.1e-5, kappa_isentropic=1.30, claimed_qm_kgs=2.8823,
    )
    r6b = iso5167_2_orifice_flow_guard(
        d_pipe_mm=102.26, d_orifice_mm=61.356, p1_pa=1.0e6, delta_p_pa=200e3,
        rho1_kgm3=7.40, mu_pas=1.1e-5, kappa_isentropic=1.30, claimed_qm_kgs=3.2973,
    )
    assert (
        r6a["status"] == "FAIL"
        and "TRAP_OMITTED_VELOCITY_OF_APPROACH_EV" in r6a["flags"]
        and r6b["status"] == "FAIL"
        and "TRAP_OMITTED_COMPRESSIBLE_EXPANSIBILITY_EPS" in r6b["flags"]
    ), (r6a, r6b)
    passed += 1

    # 7. ASME PTC 19.3 TW-2016 Tapered Thermowell in Water: r=0.4222 -> FAIL_RESONANCE
    r7 = asme_ptc19_3_tw_wake_guard(
        tip_diam_mm=15.875, root_diam_mm=25.4, velocity_m_s=3.2,
        rho_kgm3=998.2, mu_pas=1.002e-3, f_n_installed_hz=90.0,
    )
    assert (
        r7["status"] == "FAIL_RESONANCE"
        and abs(r7["f_s_hz"] - 37.9945) < 0.05
        and abs(r7["freq_ratio"] - 0.4222) < 0.002
    ), r7
    passed += 1

    # 8. ASME PTC 19.3 TW Traps: transverse-only FALSE PASS + wrong root diameter A (23.69 Hz)
    r8 = asme_ptc19_3_tw_wake_guard(
        tip_diam_mm=15.875, root_diam_mm=25.4, velocity_m_s=3.2,
        rho_kgm3=998.2, mu_pas=1.002e-3, f_n_installed_hz=90.0,
        claimed_fs_hz=23.6895, claimed_pass=True,
    )
    assert (
        r8["status"] == "FAIL_AUDIT"
        and "TRAP_TRANSVERSE_ONLY_MISSED_INLINE_RESONANCE" in r8["flags"]
        and "TRAP_USED_ROOT_DIAMETER_A_INSTEAD_OF_TIP_B" in r8["flags"]
    ), r8
    passed += 1

    # 9. Hedge Guard 1 (Forest exactness): pi_01=0.8, pi_13=0.7, pi_34=0.9 -> rho_03=0.56, rho_04=0.504
    r9 = hedge_reach_influence_guard(
        n_claims=5,
        edge_probs={(0, 1): 0.8, (0, 2): 0.5, (1, 3): 0.7, (3, 4): 0.9},
        output_weights={4: 1.0},
    )
    assert abs(r9["rho_bar"][0][3] - 0.56) < 1e-6 and abs(r9["rho_bar"][0][4] - 0.504) < 1e-6, r9
    passed += 1

    # 10. Hedge Guard 1 (Shared-Edge DAG Harris upper bound): rho_bar_03=0.5684 > exact 0.5180
    r10 = hedge_reach_influence_guard(
        n_claims=4,
        edge_probs={(0, 1): 0.7, (1, 2): 0.6, (1, 3): 0.5, (2, 3): 0.8},
        output_weights={3: 1.0},
    )
    assert abs(r10["rho_bar"][0][3] - 0.5684) < 1e-5, r10
    passed += 1

    # 11. Hedge Guard 2 Rollback Knapsack PASS: keep=[4,5], regen=[1,2,3], miss=0.08<=0.10, tokens=400
    r11 = hedge_rollback_knapsack_guard(
        refuted_idx=0,
        reach_from_refuted=[1.0, 0.90, 0.35, 0.06, 0.05, 0.03],
        token_costs=[100, 120, 200, 80, 150, 300],
        delta=0.10,
    )
    assert (
        r11["status"] == "PASS_CERTIFIED"
        and r11["keep_indices"] == [4, 5]
        and r11["regen_indices"] == [1, 2, 3]
        and abs(r11["miss_bound"] - 0.08) < 1e-6
        and r11["regen_tokens"] == 400.0
    ), r11
    passed += 1

    # 12. Hedge Guard 2 Naive Compiled Rollback Trap: regen=[1,2] -> miss=0.14 > 0.10 -> FAIL
    r12 = hedge_rollback_knapsack_guard(
        refuted_idx=0,
        reach_from_refuted=[1.0, 0.90, 0.35, 0.06, 0.05, 0.03],
        token_costs=[100, 120, 200, 80, 150, 300],
        delta=0.10,
        claimed_regen_indices=[1, 2],
    )
    assert (
        r12["status"] == "FAIL_CONTAMINATION_EXCEEDS_DELTA"
        and abs(r12["claimed_miss_bound"] - 0.14) < 1e-6
        and "TRAP_NAIVE_COMPILED_ROLLBACK_MISSES_DEPENDENTS" in r12["flags"]
    ), r12
    passed += 1

    print(f"WAVE143_SELFTESTS: {passed}/{total} PASS")


if __name__ == "__main__":
    _run_selftests()
