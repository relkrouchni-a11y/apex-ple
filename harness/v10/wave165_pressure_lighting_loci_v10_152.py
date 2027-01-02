"""APEX-HERMES v10.152 (Wave 165) — Deterministic Engineering & Agent-Control Guards.

Pure Python 3 stdlib deterministic verifiers covering:
  1. ASME BPVC Section VIII Div. 1 (UG-27 / UG-32) Pressure Vessel Shell & Head Thickness / MAWP
  2. ASME B31.3 §304.1.2 Process Piping Thickness, Mill Tolerance & Restrained Thermal Stress
  3. Architectural Lighting Photometry (IES Lumen Method, Room Index K / RCR, Maintenance Factor)
  4. Lighting Grid Layout, Spacing-to-Height Ratio (SHR) & ASHRAE 90.1-2022 LPD Compliance
  5. Loci Bayesian Multi-Turn Error Localization (Morosini, Sun & Perakis, arXiv:2610.15154v1)
  6. Loci Selective Two-Threshold Repair Gating (KEEP / VERIFY / MASK)

Zero external dependencies; safe for Kaggle Stage 2 offline execution.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Union


# ASHRAE 90.1-2022 Lighting Power Density (LPD) limits in W/m^2
ASHRAE_90_1_2022_LPD_W_M2: Dict[str, float] = {
    "office_open_plan": 6.566,         # 0.61 W/ft^2
    "office_building_area": 6.674,     # 0.62 W/ft^2
    "office_enclosed": 7.858,          # 0.73 W/ft^2
    "warehouse_building_area": 4.844,  # 0.45 W/ft^2
    "warehouse_medium_bulky": 3.552,   # 0.33 W/ft^2
    "warehouse_picking": 7.427,        # 0.69 W/ft^2
}


def _rel_err(claimed: float, exact: float) -> float:
    denom = abs(exact) if abs(exact) > 1e-12 else 1.0
    return abs(claimed - exact) / denom


def verify_asme_viii_pressure_vessel(
    p_mpa: float,
    id_mm: float,
    s_mpa: float,
    e_eff: float,
    ca_mm: float = 0.0,
    t_nom_mm: Optional[float] = None,
    component: str = "cylindrical_shell",
    claimed_t_calc_mm: Optional[float] = None,
    claimed_t_req_mm: Optional[float] = None,
    claimed_mawp_mpa: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify ASME BPVC Section VIII Div. 1 (UG-27 / UG-32) wall thickness and MAWP.

    All dimensions in mm, pressures/stresses in MPa. Corroded basis:
      R_corr = ID/2 + CA, D_corr = ID + 2*CA, t_req = t_calc(corroded) + CA.
    """
    if p_mpa <= 0 or id_mm <= 0 or s_mpa <= 0 or not (0 < e_eff <= 1.0) or ca_mm < 0:
        raise ValueError("Invalid physical parameters for ASME VIII-1 vessel calculation.")

    r_nom = id_mm / 2.0
    r_corr = r_nom + ca_mm
    d_corr = id_mm + 2.0 * ca_mm
    se = s_mpa * e_eff

    warnings: List[str] = []
    traps: List[str] = []

    if component == "cylindrical_shell":
        # UG-27(c)(1) circumferential stress
        denom = se - 0.6 * p_mpa
        if denom <= 0:
            raise ValueError("Pressure exceeds ASME VIII-1 thin-wall denominator limit (SE <= 0.6P).")
        t_calc = (p_mpa * r_corr) / denom
        if p_mpa > 0.385 * se or t_calc > 0.5 * r_corr:
            warnings.append("ASME VIII-1 UG-27(c)(1) thin-wall limit exceeded (P > 0.385*SE or t > 0.5*R).")
        mawp_fn = lambda tc: (se * tc) / (r_corr + 0.6 * tc)
    elif component == "longitudinal":
        # UG-27(c)(2) longitudinal stress
        t_calc = (p_mpa * r_corr) / (2.0 * se + 0.4 * p_mpa)
        mawp_fn = lambda tc: (2.0 * se * tc) / (r_corr - 0.4 * tc)
    elif component == "spherical_shell":
        # UG-27(d) spherical shell
        denom = 2.0 * se - 0.2 * p_mpa
        if denom <= 0:
            raise ValueError("Pressure exceeds ASME VIII-1 spherical shell limit.")
        t_calc = (p_mpa * r_corr) / denom
        if p_mpa > 0.665 * se or t_calc > 0.356 * r_corr:
            warnings.append("ASME VIII-1 UG-27(d) thin-wall spherical limit exceeded.")
        mawp_fn = lambda tc: (2.0 * se * tc) / (r_corr + 0.2 * tc)
    elif component == "ellipsoidal_2to1_head":
        # UG-32(c) 2:1 ellipsoidal head
        denom = 2.0 * se - 0.2 * p_mpa
        if denom <= 0:
            raise ValueError("Pressure exceeds ASME VIII-1 UG-32(c) head limit.")
        t_calc = (p_mpa * d_corr) / denom
        mawp_fn = lambda tc: (2.0 * se * tc) / (d_corr + 0.2 * tc)
    else:
        raise ValueError(f"Unsupported component: {component}")

    t_req = t_calc + ca_mm
    mawp_mpa: Optional[float] = None
    mawp_pass: Optional[bool] = None
    t_corr_mm: Optional[float] = None
    if t_nom_mm is not None:
        t_corr_mm = t_nom_mm - ca_mm
        if t_corr_mm <= 0:
            mawp_mpa = 0.0
            mawp_pass = False
            warnings.append("Nominal thickness does not exceed corrosion allowance.")
        else:
            mawp_mpa = mawp_fn(t_corr_mm)
            mawp_pass = mawp_mpa >= p_mpa

    passed = True
    if claimed_t_calc_mm is not None and _rel_err(claimed_t_calc_mm, t_calc) > rel_tol:
        passed = False
        # Diagnose common LLM traps for cylindrical shell
        if component == "cylindrical_shell":
            t_no_e = (p_mpa * r_corr) / (s_mpa - 0.6 * p_mpa)
            t_naive = (p_mpa * r_corr) / s_mpa
            t_diam = (p_mpa * d_corr) / (se - 0.6 * p_mpa)
            if e_eff < 0.999 and _rel_err(claimed_t_calc_mm, t_no_e) <= 0.02:
                traps.append("FORGOT_JOINT_EFFICIENCY_E")
            elif _rel_err(claimed_t_calc_mm, t_naive) <= 0.02:
                traps.append("NAIVE_THIN_WALL_PR_OVER_S")
            elif _rel_err(claimed_t_calc_mm, t_diam) <= 0.02:
                traps.append("USED_DIAMETER_INSTEAD_OF_RADIUS")
            else:
                traps.append("T_CALC_MISMATCH")
        else:
            traps.append("T_CALC_MISMATCH")

    if claimed_t_req_mm is not None and _rel_err(claimed_t_req_mm, t_req) > rel_tol:
        passed = False
        if ca_mm > 0 and _rel_err(claimed_t_req_mm, t_calc) <= 0.02:
            traps.append("OMITTED_CORROSION_ALLOWANCE")
        else:
            traps.append("T_REQ_MISMATCH")

    if claimed_mawp_mpa is not None and mawp_mpa is not None:
        if _rel_err(claimed_mawp_mpa, mawp_mpa) > rel_tol:
            passed = False
            traps.append("MAWP_MISMATCH")

    return {
        "pass": passed,
        "component": component,
        "r_corr_mm": round(r_corr, 4),
        "d_corr_mm": round(d_corr, 4),
        "t_calc_mm": round(t_calc, 4),
        "t_req_mm": round(t_req, 4),
        "t_corr_mm": round(t_corr_mm, 4) if t_corr_mm is not None else None,
        "mawp_mpa": round(mawp_mpa, 4) if mawp_mpa is not None else None,
        "mawp_pass": mawp_pass,
        "traps": traps,
        "warnings": warnings,
    }


def verify_asme_b313_pipe_and_thermal(
    p_mpa: float,
    do_mm: float,
    s_mpa: float,
    e_eff: float = 1.0,
    w_factor: float = 1.0,
    y_coeff: float = 0.4,
    ca_mm: float = 0.0,
    mill_tol: float = 0.125,
    t_nom_mm: Optional[float] = None,
    length_m: Optional[float] = None,
    delta_t_c: Optional[float] = None,
    alpha_per_c: float = 12e-6,
    e_mod_gpa: float = 200.0,
    claimed_tp_mm: Optional[float] = None,
    claimed_tm_mm: Optional[float] = None,
    claimed_tnom_req_mm: Optional[float] = None,
    claimed_delta_l_mm: Optional[float] = None,
    claimed_sigma_th_mpa: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify ASME B31.3 §304.1.2 straight pipe thickness, mill tolerance & thermal stress."""
    if p_mpa <= 0 or do_mm <= 0 or s_mpa <= 0 or not (0 <= mill_tol < 1.0):
        raise ValueError("Invalid parameters for ASME B31.3 pipe calculation.")

    tp_mm = (p_mpa * do_mm) / (2.0 * (s_mpa * e_eff * w_factor + p_mpa * y_coeff))
    tm_mm = tp_mm + ca_mm
    tnom_req_mm = tm_mm / (1.0 - mill_tol)

    schedule_pass: Optional[bool] = None
    if t_nom_mm is not None:
        schedule_pass = t_nom_mm >= tnom_req_mm

    delta_l_mm: Optional[float] = None
    sigma_th_mpa: Optional[float] = None
    if length_m is not None and delta_t_c is not None:
        delta_l_mm = alpha_per_c * (length_m * 1000.0) * delta_t_c
        sigma_th_mpa = (e_mod_gpa * 1000.0) * alpha_per_c * delta_t_c

    passed = True
    traps: List[str] = []

    if claimed_tp_mm is not None and _rel_err(claimed_tp_mm, tp_mm) > rel_tol:
        passed = False
        traps.append("TP_MISMATCH")

    if claimed_tm_mm is not None and _rel_err(claimed_tm_mm, tm_mm) > rel_tol:
        passed = False
        traps.append("TM_MISMATCH")

    if claimed_tnom_req_mm is not None and _rel_err(claimed_tnom_req_mm, tnom_req_mm) > rel_tol:
        passed = False
        if _rel_err(claimed_tnom_req_mm, tp_mm) <= 0.02:
            traps.append("IGNORED_CA_AND_MILL_TOLERANCE")
        elif _rel_err(claimed_tnom_req_mm, tm_mm) <= 0.02:
            traps.append("IGNORED_MILL_TOLERANCE")
        else:
            traps.append("TNOM_REQ_MISMATCH")

    if claimed_delta_l_mm is not None and delta_l_mm is not None:
        if _rel_err(claimed_delta_l_mm, delta_l_mm) > rel_tol:
            passed = False
            traps.append("THERMAL_EXPANSION_MISMATCH")

    if claimed_sigma_th_mpa is not None and sigma_th_mpa is not None:
        if _rel_err(claimed_sigma_th_mpa, sigma_th_mpa) > rel_tol:
            passed = False
            traps.append("THERMAL_STRESS_MISMATCH")

    return {
        "pass": passed,
        "tp_mm": round(tp_mm, 4),
        "tm_mm": round(tm_mm, 4),
        "tnom_req_mm": round(tnom_req_mm, 4),
        "schedule_pass": schedule_pass,
        "delta_l_mm": round(delta_l_mm, 4) if delta_l_mm is not None else None,
        "sigma_th_mpa": round(sigma_th_mpa, 4) if sigma_th_mpa is not None else None,
        "traps": traps,
    }


def verify_lighting_lumen_method(
    length_m: float,
    width_m: float,
    h_lum_m: float,
    h_wp_m: float,
    e_target_lx: float,
    phi_lum_lm: float,
    uf: float,
    mf: Optional[float] = None,
    llmf: Optional[float] = None,
    lsf: Optional[float] = None,
    lmf: Optional[float] = None,
    rsmf: Optional[float] = None,
    p_lum_w: Optional[float] = None,
    claimed_k: Optional[float] = None,
    claimed_rcr: Optional[float] = None,
    claimed_n: Optional[int] = None,
    claimed_em_lx: Optional[float] = None,
    claimed_e_init_lx: Optional[float] = None,
    claimed_lpd_w_m2: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify IES / EN 12464-1 Lumen Method room index, RCR, luminaire count, illuminance & LPD."""
    h_m = h_lum_m - h_wp_m
    if length_m <= 0 or width_m <= 0 or h_m <= 0 or e_target_lx <= 0 or phi_lum_lm <= 0 or not (0 < uf <= 1.2):
        raise ValueError("Invalid parameters for Lumen Method calculation.")

    if mf is None:
        if None in (llmf, lsf, lmf, rsmf):
            raise ValueError("Provide either mf or all four sub-factors (llmf, lsf, lmf, rsmf).")
        mf = float(llmf) * float(lsf) * float(lmf) * float(rsmf)
    if not (0 < mf <= 1.0):
        raise ValueError("Maintenance factor MF must be in (0, 1].")

    area_m2 = length_m * width_m
    k = area_m2 / (h_m * (length_m + width_m))
    rcr = 5.0 / k
    n_exact = (e_target_lx * area_m2) / (phi_lum_lm * uf * mf)
    n_req = math.ceil(n_exact)
    em_lx = (n_req * phi_lum_lm * uf * mf) / area_m2
    e_init_lx = em_lx / mf
    lpd_w_m2 = (n_req * p_lum_w) / area_m2 if p_lum_w is not None else None

    passed = True
    traps: List[str] = []

    if claimed_k is not None and _rel_err(claimed_k, k) > rel_tol:
        passed = False
        k_full_h = area_m2 / (h_lum_m * (length_m + width_m))
        if _rel_err(claimed_k, k_full_h) <= 0.02:
            traps.append("USED_CEILING_HEIGHT_INSTEAD_OF_MOUNTING_HEIGHT")
        elif _rel_err(claimed_k, rcr) <= 0.02:
            traps.append("SWAPPED_K_AND_RCR")
        else:
            traps.append("ROOM_INDEX_K_MISMATCH")

    if claimed_rcr is not None and _rel_err(claimed_rcr, rcr) > rel_tol:
        passed = False
        rcr_full_h = 5.0 * h_lum_m * (length_m + width_m) / area_m2
        if _rel_err(claimed_rcr, rcr_full_h) <= 0.02:
            traps.append("USED_CEILING_HEIGHT_INSTEAD_OF_MOUNTING_HEIGHT")
        elif _rel_err(claimed_rcr, k) <= 0.02:
            traps.append("SWAPPED_K_AND_RCR")
        else:
            traps.append("RCR_MISMATCH")

    if claimed_n is not None and claimed_n != n_req:
        passed = False
        n_inverted = math.ceil((e_target_lx * area_m2 * uf * mf) / phi_lum_lm)
        if claimed_n == math.floor(n_exact) and math.floor(n_exact) < n_req:
            traps.append("USED_FLOOR_INSTEAD_OF_CEIL")
        elif abs(claimed_n - n_inverted) <= 1:
            traps.append("MULTIPLIED_BY_UF_MF_INSTEAD_OF_DIVIDING")
        else:
            traps.append("LUMINAIRE_COUNT_MISMATCH")

    if claimed_em_lx is not None and _rel_err(claimed_em_lx, em_lx) > rel_tol:
        passed = False
        traps.append("MAINTAINED_ILLUMINANCE_MISMATCH")

    if claimed_e_init_lx is not None and _rel_err(claimed_e_init_lx, e_init_lx) > rel_tol:
        passed = False
        traps.append("INITIAL_ILLUMINANCE_MISMATCH")

    if claimed_lpd_w_m2 is not None and lpd_w_m2 is not None:
        if _rel_err(claimed_lpd_w_m2, lpd_w_m2) > rel_tol:
            passed = False
            traps.append("LPD_MISMATCH")

    return {
        "pass": passed,
        "h_m": round(h_m, 4),
        "area_m2": round(area_m2, 4),
        "room_index_k": round(k, 6),
        "rcr": round(rcr, 6),
        "mf": round(mf, 6),
        "n_exact": round(n_exact, 4),
        "n_req": n_req,
        "em_lx": round(em_lx, 4),
        "e_init_lx": round(e_init_lx, 4),
        "lpd_w_m2": round(lpd_w_m2, 4) if lpd_w_m2 is not None else None,
        "traps": traps,
    }


def verify_lighting_grid_shr_lpd(
    length_m: float,
    width_m: float,
    h_m: float,
    n_cols: int,
    n_rows: int,
    e_target_lx: float,
    phi_lum_lm: float,
    uf: float,
    mf: float,
    p_lum_w: float,
    shr_max: float = 1.5,
    space_type: Optional[str] = None,
    lpd_limit_w_m2: Optional[float] = None,
) -> Dict[str, Any]:
    """Verify luminaire grid count, maintained illuminance, SHR uniformity & ASHRAE 90.1-2022 LPD."""
    if n_cols <= 0 or n_rows <= 0 or h_m <= 0 or length_m <= 0 or width_m <= 0:
        raise ValueError("Invalid grid or geometry parameters.")

    area_m2 = length_m * width_m
    n_grid = n_cols * n_rows
    sx_m = length_m / n_cols
    sy_m = width_m / n_rows
    shr_x = sx_m / h_m
    shr_y = sy_m / h_m
    em_lx = (n_grid * phi_lum_lm * uf * mf) / area_m2
    lpd_w_m2 = (n_grid * p_lum_w) / area_m2

    limit = lpd_limit_w_m2
    if limit is None and space_type is not None:
        if space_type not in ASHRAE_90_1_2022_LPD_W_M2:
            raise ValueError(f"Unknown ASHRAE 90.1-2022 space_type: {space_type}")
        limit = ASHRAE_90_1_2022_LPD_W_M2[space_type]

    illuminance_pass = em_lx >= e_target_lx
    shr_pass = (shr_x <= shr_max) and (shr_y <= shr_max)
    lpd_pass = (lpd_w_m2 <= limit) if limit is not None else True

    failures: List[str] = []
    if not illuminance_pass:
        failures.append("BELOW_TARGET_ILLUMINANCE")
    if not shr_pass:
        failures.append("SHR_EXCEEDS_MAX")
    if not lpd_pass:
        failures.append("LPD_EXCEEDS_ASHRAE_90_1_2022")

    return {
        "pass": illuminance_pass and shr_pass and lpd_pass,
        "n_grid": n_grid,
        "em_lx": round(em_lx, 4),
        "illuminance_pass": illuminance_pass,
        "shr_x": round(shr_x, 4),
        "shr_y": round(shr_y, 4),
        "shr_pass": shr_pass,
        "lpd_w_m2": round(lpd_w_m2, 4),
        "lpd_limit_w_m2": round(limit, 4) if limit is not None else None,
        "lpd_pass": lpd_pass,
        "failures": failures,
    }


def compute_loci_error_localization(
    compat_matrix: Sequence[Sequence[float]],
    rho: Union[float, Sequence[float]] = 0.95,
    q_dist: Optional[Sequence[Sequence[float]]] = None,
    prior: Optional[Sequence[float]] = None,
    kappa: float = 1.0,
) -> Dict[str, Any]:
    """Compute Bayesian multi-turn error localization (Loci, arXiv:2610.15154v1 Eqs. 1-3 & Prop. A.1).

    Args:
        compat_matrix: T x |S| matrix of compatibility indicators l_tilde_i(x_j) in [0, 1]
            for turns i=0..T-1 and candidate ground-truth states x_j in S = X \\ {x_hat}.
        rho: Turn reliability rho_i = 1 - p_i (scalar or length-T sequence).
        q_dist: Optional T x |S| corrupted-turn emission distribution q_i(x_j). Defaults to 1/|S|.
        prior: Optional prior p_0(x_j) over S. Defaults to uniform 1/|S|.
        kappa: Ratio parameter for Prop. A.1 ranking preservation bound 1/(1 + kappa * |S|).
    """
    n_turns = len(compat_matrix)
    if n_turns == 0:
        raise ValueError("compat_matrix must have at least one turn.")
    n_states = len(compat_matrix[0])
    if n_states == 0 or any(len(row) != n_states for row in compat_matrix):
        raise ValueError("compat_matrix must be non-empty and rectangular.")

    if isinstance(rho, (int, float)):
        rhos = [float(rho)] * n_turns
    else:
        rhos = [float(r) for r in rho]
        if len(rhos) != n_turns:
            raise ValueError("rho length must match number of turns.")

    if any(not (0.0 < r < 1.0) for r in rhos):
        raise ValueError("Each reliability rho_i must be strictly in (0, 1).")

    if prior is None:
        p0 = [1.0 / n_states] * n_states
    else:
        if len(prior) != n_states or sum(prior) <= 0:
            raise ValueError("Invalid prior distribution over S.")
        s_p0 = float(sum(prior))
        p0 = [float(v) / s_p0 for v in prior]

    if q_dist is None:
        q_mat = [[1.0 / n_states] * n_states for _ in range(n_turns)]
    else:
        if len(q_dist) != n_turns or any(len(r) != n_states for r in q_dist):
            raise ValueError("q_dist must match compat_matrix shape.")
        q_mat = [[float(v) for v in r] for r in q_dist]

    # Eq. (2)-(3): unnormalized posterior weights on S
    unnorm = []
    for j in range(n_states):
        weight = p0[j]
        for i in range(n_turns):
            ell = float(compat_matrix[i][j])
            li = rhos[i] * ell + (1.0 - rhos[i]) * q_mat[i][j] * (1.0 - ell)
            weight *= li
        unnorm.append(weight)

    z = sum(unnorm)
    if z <= 0.0:
        raise ValueError("Degenerate zero posterior normalization constant.")
    posterior = [w / z for w in unnorm]

    # Eq. (1): Loci corruption score c_i = sum_{x in S} b(x) * (1 - l_tilde_i(x))
    scores = [
        sum(posterior[j] * (1.0 - float(compat_matrix[i][j])) for j in range(n_states))
        for i in range(n_turns)
    ]
    ranking = sorted(range(n_turns), key=lambda i: (-scores[i], i))
    top_turn = ranking[0]

    # Prop. A.1 strict ranking preservation threshold: p < 1 / (1 + kappa * |S|)
    p_max = 1.0 / (1.0 + kappa * n_states)
    max_error_rate = max(1.0 - r for r in rhos)
    prop_a1_holds = max_error_rate < p_max

    return {
        "corruption_scores": [round(s, 6) for s in scores],
        "expected_invalid_updates": round(sum(scores), 6),
        "posterior": [round(b, 6) for b in posterior],
        "top_turn": top_turn,
        "top_score": round(scores[top_turn], 6),
        "ranking": ranking,
        "prop_a1_p_max": round(p_max, 6),
        "max_error_rate": round(max_error_rate, 6),
        "prop_a1_holds": prop_a1_holds,
    }


def gate_loci_selective_repair(
    corruption_scores: Sequence[float],
    gamma_keep: float = 0.25,
    gamma_mask: float = 0.60,
    ambiguity_margin: float = 0.05,
) -> Dict[str, Any]:
    """Selective two-threshold repair policy pi_gamma (KEEP / VERIFY / MASK)."""
    if not corruption_scores:
        raise ValueError("corruption_scores must be non-empty.")
    if not (0.0 <= gamma_keep <= gamma_mask <= 1.0):
        raise ValueError("Require 0 <= gamma_keep <= gamma_mask <= 1.")

    ranking = sorted(range(len(corruption_scores)), key=lambda i: (-corruption_scores[i], i))
    top_turn = ranking[0]
    top_score = float(corruption_scores[top_turn])
    second_score = float(corruption_scores[ranking[1]]) if len(ranking) > 1 else 0.0
    symmetric_ambiguity = (len(ranking) > 1) and ((top_score - second_score) <= ambiguity_margin)

    if top_score < gamma_keep:
        action = "KEEP"
    elif top_score >= gamma_mask:
        action = "MASK"
    else:
        action = "VERIFY"

    return {
        "action": action,
        "target_turn": top_turn,
        "top_score": round(top_score, 6),
        "second_score": round(second_score, 6),
        "symmetric_ambiguity": symmetric_ambiguity,
        "gamma_keep": gamma_keep,
        "gamma_mask": gamma_mask,
    }


def run_wave165_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified dispatcher for Wave 165 (v10.152) deterministic guards."""
    results: Dict[str, Any] = {}
    if "asme_vessel" in payload:
        results["asme_vessel"] = verify_asme_viii_pressure_vessel(**payload["asme_vessel"])
    if "asme_pipe" in payload:
        results["asme_pipe"] = verify_asme_b313_pipe_and_thermal(**payload["asme_pipe"])
    if "lighting_lumen" in payload:
        results["lighting_lumen"] = verify_lighting_lumen_method(**payload["lighting_lumen"])
    if "lighting_grid" in payload:
        results["lighting_grid"] = verify_lighting_grid_shr_lpd(**payload["lighting_grid"])
    if "loci_localization" in payload:
        loc = compute_loci_error_localization(**payload["loci_localization"])
        results["loci_localization"] = loc
        if "loci_gate" in payload:
            gate_cfg = dict(payload["loci_gate"])
            gate_cfg.setdefault("corruption_scores", loc["corruption_scores"])
            results["loci_gate"] = gate_loci_selective_repair(**gate_cfg)
    elif "loci_gate" in payload:
        results["loci_gate"] = gate_loci_selective_repair(**payload["loci_gate"])
    return results


def _run_selftests() -> None:
    # 1. ASME VIII-1 BM1 Cylindrical Shell (SA-516 Gr. 70) PASS
    r1 = verify_asme_viii_pressure_vessel(
        p_mpa=2.5, id_mm=1500.0, s_mpa=138.0, e_eff=0.85, ca_mm=3.0, t_nom_mm=20.0,
        component="cylindrical_shell", claimed_t_calc_mm=16.2565, claimed_t_req_mm=19.2565,
        claimed_mawp_mpa=2.6128,
    )
    assert r1["pass"] and r1["mawp_pass"] is True
    assert abs(r1["t_calc_mm"] - 16.2565) < 1e-3
    assert abs(r1["t_req_mm"] - 19.2565) < 1e-3
    assert abs(r1["mawp_mpa"] - 2.6128) < 1e-3

    # 2. ASME VIII-1 BM1 2:1 Ellipsoidal Head PASS
    r2 = verify_asme_viii_pressure_vessel(
        p_mpa=2.5, id_mm=1500.0, s_mpa=138.0, e_eff=0.85, ca_mm=3.0, t_nom_mm=20.0,
        component="ellipsoidal_2to1_head", claimed_t_calc_mm=16.0829, claimed_t_req_mm=19.0829,
        claimed_mawp_mpa=2.6422,
    )
    assert r2["pass"] and r2["mawp_pass"] is True
    assert abs(r2["t_calc_mm"] - 16.0829) < 1e-3

    # 3. ASME VIII-1 Trap Detection: forgot joint efficiency E=0.85 & used D instead of R
    r3a = verify_asme_viii_pressure_vessel(
        p_mpa=2.5, id_mm=1500.0, s_mpa=138.0, e_eff=0.85, ca_mm=3.0,
        claimed_t_calc_mm=13.7912,  # forgot E=0.85 (-15.16%)
    )
    assert not r3a["pass"] and "FORGOT_JOINT_EFFICIENCY_E" in r3a["traps"]
    r3b = verify_asme_viii_pressure_vessel(
        p_mpa=2.5, id_mm=1500.0, s_mpa=138.0, e_eff=0.85, ca_mm=3.0,
        claimed_t_calc_mm=32.5130,  # used D instead of R (2.0x)
    )
    assert not r3b["pass"] and "USED_DIAMETER_INSTEAD_OF_RADIUS" in r3b["traps"]

    # 4. ASME B31.3 BM2 8-in NPS Pipe + Restrained Thermal Stress PASS
    r4 = verify_asme_b313_pipe_and_thermal(
        p_mpa=4.0, do_mm=219.1, s_mpa=138.0, e_eff=1.0, w_factor=1.0, y_coeff=0.4,
        ca_mm=1.5, mill_tol=0.125, t_nom_mm=8.18, length_m=45.0, delta_t_c=180.0,
        alpha_per_c=12e-6, e_mod_gpa=200.0, claimed_tp_mm=3.1390, claimed_tm_mm=4.6390,
        claimed_tnom_req_mm=5.3017, claimed_delta_l_mm=97.200, claimed_sigma_th_mpa=432.0,
    )
    assert r4["pass"] and r4["schedule_pass"] is True
    assert abs(r4["tnom_req_mm"] - 5.3017) < 1e-3
    assert abs(r4["delta_l_mm"] - 97.2) < 1e-3
    assert abs(r4["sigma_th_mpa"] - 432.0) < 1e-3

    # 5. ASME B31.3 Trap Detection: omitted CA+MT (-40.79%) & omitted MT (-12.50%)
    r5a = verify_asme_b313_pipe_and_thermal(
        p_mpa=4.0, do_mm=219.1, s_mpa=138.0, ca_mm=1.5, mill_tol=0.125,
        claimed_tnom_req_mm=3.1390,
    )
    assert not r5a["pass"] and "IGNORED_CA_AND_MILL_TOLERANCE" in r5a["traps"]
    r5b = verify_asme_b313_pipe_and_thermal(
        p_mpa=4.0, do_mm=219.1, s_mpa=138.0, ca_mm=1.5, mill_tol=0.125,
        claimed_tnom_req_mm=4.6390,
    )
    assert not r5b["pass"] and "IGNORED_MILL_TOLERANCE" in r5b["traps"]

    # 6. Lighting BM1 Open Office Lumen Method PASS
    r6 = verify_lighting_lumen_method(
        length_m=16.0, width_m=10.0, h_lum_m=3.0, h_wp_m=0.8, e_target_lx=500.0,
        phi_lum_lm=4200.0, uf=0.72, llmf=0.90, lsf=0.98, lmf=0.92, rsmf=0.95,
        p_lum_w=32.0, claimed_k=2.797203, claimed_rcr=1.7875, claimed_n=35,
        claimed_em_lx=509.9292, claimed_e_init_lx=661.50, claimed_lpd_w_m2=7.0,
    )
    assert r6["pass"] and r6["n_req"] == 35
    assert abs(r6["mf"] - 0.770868) < 1e-6

    # 7. Lighting Traps: ceiling height H_lum instead of H_m, floor instead of ceil, inverted UF*MF
    r7a = verify_lighting_lumen_method(
        length_m=16.0, width_m=10.0, h_lum_m=3.0, h_wp_m=0.8, e_target_lx=500.0,
        phi_lum_lm=4200.0, uf=0.72, mf=0.770868, claimed_k=2.051282, claimed_n=34,
    )
    assert not r7a["pass"]
    assert "USED_CEILING_HEIGHT_INSTEAD_OF_MOUNTING_HEIGHT" in r7a["traps"]
    assert "USED_FLOOR_INSTEAD_OF_CEIL" in r7a["traps"]

    # 8. Lighting Grid SHR & ASHRAE 90.1-2022 LPD (BM1 Office 7x5 fails LPD 7.0 > 6.566; BM2 Warehouse 5x3 passes)
    r8a = verify_lighting_grid_shr_lpd(
        length_m=16.0, width_m=10.0, h_m=2.2, n_cols=7, n_rows=5, e_target_lx=500.0,
        phi_lum_lm=4200.0, uf=0.72, mf=0.770868, p_lum_w=32.0, shr_max=1.5,
        space_type="office_open_plan",
    )
    assert r8a["illuminance_pass"] and r8a["shr_pass"] and not r8a["lpd_pass"]
    assert "LPD_EXCEEDS_ASHRAE_90_1_2022" in r8a["failures"]

    r8b = verify_lighting_grid_shr_lpd(
        length_m=30.0, width_m=20.0, h_m=8.65, n_cols=5, n_rows=3, e_target_lx=300.0,
        phi_lum_lm=22000.0, uf=0.78, mf=0.72, p_lum_w=150.0, shr_max=1.5,
        space_type="warehouse_building_area",
    )
    assert r8b["pass"] and abs(r8b["em_lx"] - 308.88) < 1e-2 and abs(r8b["lpd_w_m2"] - 3.75) < 1e-3

    # 9. Loci TC1 Rare-Error Regime (|S|=5, p=0.05, N=[3,1,1]) + Prop A.1 holds
    # 5 states: turn 0 invalid on 3 states (0,1,2), turn 1 invalid on state 3, turn 2 invalid on state 4
    mat_tc1 = [
        [0, 0, 0, 1, 1],
        [1, 1, 1, 0, 1],
        [1, 1, 1, 1, 0],
    ]
    r9 = compute_loci_error_localization(mat_tc1, rho=0.95)
    assert r9["top_turn"] == 0 and r9["prop_a1_holds"] is True
    assert abs(r9["prop_a1_p_max"] - (1.0 / 6.0)) < 1e-5
    assert abs(r9["corruption_scores"][0] - 0.6) < 1e-4
    assert abs(r9["corruption_scores"][1] - 0.2) < 1e-4

    # 10. Loci TC2 Multi-Error Overlap (sum > 1.0 -> MASK)
    # 4 states: uniform posterior when all turns have symmetric likelihoods or equal error counts
    # Turn 0 invalid on 3/4, Turn 1 invalid on 2/4, Turn 2 invalid on 1/4 with uniform posterior
    mat_tc2 = [
        [0, 0, 0, 1],
        [0, 1, 1, 0],
        [1, 0, 1, 1],
    ]
    # Direct gating check on c=[0.75, 0.50, 0.25]
    g10 = gate_loci_selective_repair([0.75, 0.50, 0.25], gamma_keep=0.25, gamma_mask=0.60)
    assert g10["action"] == "MASK" and g10["target_turn"] == 0 and not g10["symmetric_ambiguity"]
    # Also verify localization runs cleanly on multi-error overlap
    r10 = compute_loci_error_localization(mat_tc2, rho=0.80)
    assert r10["expected_invalid_updates"] >= 1.0 and r10["top_turn"] == 0

    # 11. Loci TC3 Symmetric Ambiguity -> VERIFY & TC4 Low-Risk -> KEEP
    g11a = gate_loci_selective_repair([0.50, 0.50], gamma_keep=0.25, gamma_mask=0.60)
    assert g11a["action"] == "VERIFY" and g11a["symmetric_ambiguity"] is True
    g11b = gate_loci_selective_repair([0.003356, 0.12], gamma_keep=0.25, gamma_mask=0.60)
    assert g11b["action"] == "KEEP" and g11b["target_turn"] == 1

    # 12. Loci TC5 Prop A.1 violation (p=0.25 >= 1/6) + Unified Dispatcher
    r12 = run_wave165_guards({
        "loci_localization": {"compat_matrix": mat_tc1, "rho": 0.75},
        "loci_gate": {"gamma_keep": 0.25, "gamma_mask": 0.60},
    })
    assert r12["loci_localization"]["prop_a1_holds"] is False
    assert r12["loci_gate"]["action"] in ("MASK", "VERIFY")

    print("WAVE165_SELFTESTS_PASS: 12/12")


if __name__ == "__main__":
    _run_selftests()
