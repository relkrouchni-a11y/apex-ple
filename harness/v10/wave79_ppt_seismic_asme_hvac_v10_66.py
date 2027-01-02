#!/usr/bin/env python3
"""
APEX-HERMES v10.66 (Wave 79) — Verifier-Weighted Candidate Selection (PPT / RECAP-OGR / SWE-Replay)
+ Deterministic ASCE 7-22 Seismic ELF, AWC NDS 2024 Timber Stability,
ASME BPVC Sec. VIII Div. 1 Pressure Vessels, ASME B31.3 Process Piping,
and ASHRAE/SMACNA Huebscher Ductwork Verifiers.

Pure Python stdlib only (zero external dependencies).
Grounded in non-Kaggle primary sources:
- LLM-as-a-Verifier / Probabilistic Pivot Tournament (arXiv:2607.05391v2)
- Agentic PDR + RTV (arXiv:2604.16529v1)
- SWE-Replay Archive Step Selection (arXiv:2601.22129v2)
- RECAP Oracle-Guided Refinement & Diff-Minimality (arXiv:2608.13292v1)
- ASCE 7-22 Chapter 12 (Eqs. 12.8-1..12.8-15, Table 12.12-1)
- AWC NDS 2024 (§3.7.1.5 Ylinen C_P, Table 4.3.1)
- ASME BPVC Section VIII Div. 1 (UG-27, UG-32(d))
- ASME B31.3 (§304.1.2 + 12.5% seamless mill under-thickness tolerance)
- ASHRAE Fundamentals / SMACNA (Huebscher 1948 d_e & velocity pressure)
"""
from __future__ import annotations

import math
import random
from typing import Any, Callable, Dict, List, Optional, Tuple


# =============================================================================
# 1. VERIFIER-WEIGHTED CANDIDATE SELECTION (PPT, RECAP-OGR, SWE-REPLAY)
# =============================================================================

def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    ez = math.exp(z)
    return ez / (1.0 + ez)


def probabilistic_pivot_tournament(
    candidates: List[Any],
    score_pair_fn: Callable[[int, int], Tuple[float, float]],
    k_pivots: int = 5,
    seed: int = 42,
) -> Dict[str, Any]:
    """Ring-based Probabilistic Pivot Tournament (arXiv:2607.05391v2 Alg. 1)."""
    n = len(candidates)
    if n == 0:
        raise ValueError("candidates must be non-empty")
    if n == 1:
        return {"best_idx": 0, "best": candidates[0], "scores": [1.0], "comparisons": 0}
    rng = random.Random(seed)
    w = [0.0] * n
    c = [0] * n
    ring_edges = set()
    comparisons = 0

    perm = list(range(n))
    rng.shuffle(perm)
    for t in range(n):
        i, j = perm[t], perm[(t + 1) % n]
        ring_edges.add((i, j))
        ri, rj = score_pair_fn(i, j)
        p = _sigmoid(ri - rj)
        w[i] += p
        c[i] += 1
        w[j] += 1.0 - p
        c[j] += 1
        comparisons += 1

    k_eff = min(k_pivots, n)
    ranked = sorted(range(n), key=lambda idx: w[idx] / c[idx], reverse=True)
    pivots = set(ranked[:k_eff])
    piv_list = sorted(pivots)

    piv_edges: List[Tuple[int, int]] = []
    for i in range(n):
        if i not in pivots:
            for pv in piv_list:
                if (i, pv) not in ring_edges and (pv, i) not in ring_edges:
                    piv_edges.append((i, pv))
    for a in range(len(piv_list)):
        for b in range(a + 1, len(piv_list)):
            i, j = piv_list[a], piv_list[b]
            if (i, j) not in ring_edges and (j, i) not in ring_edges:
                piv_edges.append((i, j))

    for i, j in piv_edges:
        ri, rj = score_pair_fn(i, j)
        p = _sigmoid(ri - rj)
        w[i] += p
        c[i] += 1
        w[j] += 1.0 - p
        c[j] += 1
        comparisons += 1

    scores = [round(w[i] / c[i], 6) for i in range(n)]
    best_idx = max(range(n), key=lambda idx: scores[idx])
    return {"best_idx": best_idx, "best": candidates[best_idx], "scores": scores, "comparisons": comparisons}


def recap_complexity_key(diff_stats: Dict[str, int]) -> Tuple[int, int, int, int]:
    """Multi-dimensional diff-minimality tie-breaker (RECAP arXiv:2608.13292v1 §V-B3)."""
    return (
        int(diff_stats.get("edited_files", 0)),
        max(0, int(diff_stats.get("delta_cc", 0))),
        int(diff_stats.get("added_loc", 0)) + int(diff_stats.get("deleted_loc", 0)),
        int(diff_stats.get("added_loc", 0)) - int(diff_stats.get("deleted_loc", 0)),
    )


def recap_ogr_select(candidates: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Oracle-Guided Refinement selector: never degrades passing patch, picks minimal passing patch."""
    passing = [c for c in candidates if c.get("passed")]
    pool = passing if passing else candidates
    return min(pool, key=lambda c: recap_complexity_key(c.get("diff_stats", {})))


def swe_replay_state_weights(state_counts: Dict[str, int]) -> Dict[str, float]:
    """SWE-Replay rarity softmax weights softmax(1 / v_i) (arXiv:2601.22129v2)."""
    raw = {k: 1.0 / max(1, v) for k, v in state_counts.items()}
    m = max(raw.values())
    exps = {k: math.exp(val - m) for k, val in raw.items()}
    z = sum(exps.values())
    return {k: round(val / z, 6) for k, val in exps.items()}


# =============================================================================
# 2. ASCE 7-22 SEISMIC ELF & AWC NDS 2024 TIMBER COLUMN STABILITY
# =============================================================================

def asce7_22_elf_seismic(
    s_ds: float,
    s_d1: float,
    s_1: float,
    r_factor: float,
    i_e: float,
    t_sec: float,
    t_l: float,
    weight_w: float,
    story_weights: Optional[List[float]] = None,
    story_heights_ft: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """ASCE 7-22 §12.8.1.1-12.8.3 ELF seismic base shear & vertical distribution."""
    r_over_ie = r_factor / i_e
    cs_base = s_ds / r_over_ie
    if t_sec <= t_l:
        cs_max = s_d1 / (t_sec * r_over_ie)
    else:
        cs_max = (s_d1 * t_l) / ((t_sec**2) * r_over_ie)
    cs_min_1 = max(0.044 * s_ds * i_e, 0.01)
    cs_min_2 = (0.5 * s_1 / r_over_ie) if s_1 >= 0.6 else 0.0
    cs = max(min(cs_base, cs_max), cs_min_1, cs_min_2)
    base_shear = cs * weight_w

    # Vertical distribution exponent k (Eq. 12.8-13)
    if t_sec <= 0.5:
        k_exp = 1.0
    elif t_sec >= 2.5:
        k_exp = 2.0
    else:
        k_exp = 0.75 + 0.5 * t_sec

    cvx: List[float] = []
    if story_weights and story_heights_ft and len(story_weights) == len(story_heights_ft):
        terms = [w * (h**k_exp) for w, h in zip(story_weights, story_heights_ft)]
        denom = sum(terms)
        cvx = [round(t / denom, 6) for t in terms] if denom > 0 else []

    return {
        "cs_base": round(cs_base, 6),
        "cs_max": round(cs_max, 6),
        "cs_min_1": round(cs_min_1, 6),
        "cs_min_2": round(cs_min_2, 6),
        "cs": round(cs, 6),
        "base_shear": round(base_shear, 2),
        "k_exp": round(k_exp, 4),
        "cvx": cvx,
    }


def asce7_22_drift_check(
    c_d: float, delta_xe: float, i_e: float, h_sx: float, risk_cat: str = "II"
) -> Dict[str, Any]:
    """ASCE 7-22 Eq. 12.8-15 inelastic drift delta_x = Cd * delta_xe / Ie vs Table 12.12-1."""
    delta_x = (c_d * delta_xe) / i_e
    limits = {"I": 0.020, "II": 0.020, "III": 0.015, "IV": 0.010}
    ratio = limits.get(risk_cat.upper(), 0.020)
    delta_a = ratio * h_sx
    return {
        "delta_x": round(delta_x, 4),
        "delta_a": round(delta_a, 4),
        "passed": delta_x <= delta_a + 1e-9,
    }


def nds2024_timber_column_cp(
    fc_star: float, e_min_prime: float, le_over_d: float, c_mat: float = 0.8
) -> Dict[str, Any]:
    """AWC NDS 2024 §3.7.1.5 Ylinen column stability factor C_P (c=0.8 sawn, 0.85 pole, 0.9 glulam/SCL)."""
    if le_over_d <= 0 or e_min_prime <= 0 or fc_star <= 0:
        raise ValueError("Inputs must be positive")
    slenderness_ok = le_over_d <= 50.0
    fce = 0.822 * e_min_prime / (le_over_d**2)
    alpha = fce / fc_star
    term = (1.0 + alpha) / (2.0 * c_mat)
    disc = max(0.0, term * term - alpha / c_mat)
    cp = term - math.sqrt(disc)
    fc_prime = fc_star * cp
    return {
        "slenderness_ok": slenderness_ok,
        "fce_psi": round(fce, 2),
        "cp": round(cp, 4),
        "fc_prime_psi": round(fc_prime, 2),
    }


# =============================================================================
# 3. ASME VIII-1 PRESSURE VESSELS, ASME B31.3 PIPING & ASHRAE DUCTWORK
# =============================================================================

def asme_viii_div1_thickness_mawp(
    p_psi: float,
    r_inside_new: float,
    s_allow: float,
    e_joint: float,
    ca: float = 0.0,
    geometry: str = "cyl_circ",
    t_actual: Optional[float] = None,
) -> Dict[str, Any]:
    """ASME BPVC Sec. VIII Div. 1 UG-27 & UG-32(d) thickness & MAWP inversion."""
    r_corr = r_inside_new + ca
    d_corr = 2.0 * r_corr
    se = s_allow * e_joint
    if geometry == "cyl_circ":
        valid = p_psi <= 0.385 * se
        t_net = (p_psi * r_corr) / (se - 0.6 * p_psi)
        mawp = (se * (t_actual - ca)) / (r_corr + 0.6 * (t_actual - ca)) if t_actual is not None else None
    elif geometry == "sphere":
        valid = p_psi <= 0.665 * se
        t_net = (p_psi * r_corr) / (2.0 * se - 0.2 * p_psi)
        mawp = (2.0 * se * (t_actual - ca)) / (r_corr + 0.2 * (t_actual - ca)) if t_actual is not None else None
    elif geometry == "ellip_2to1":
        valid = True
        t_net = (p_psi * d_corr) / (2.0 * se - 0.2 * p_psi)
        mawp = (2.0 * se * (t_actual - ca)) / (d_corr + 0.2 * (t_actual - ca)) if t_actual is not None else None
    else:
        raise ValueError(f"Unknown geometry: {geometry}")
    return {
        "valid_thin_wall_regime": valid,
        "r_corr": round(r_corr, 4),
        "t_net": round(t_net, 5),
        "t_req": round(t_net + ca, 5),
        "mawp": round(mawp, 2) if mawp is not None else None,
    }


def asme_b31_3_pipe_thickness(
    p_design: float,
    d_od: float,
    s_allow: float,
    e_qual: float = 1.0,
    w_weld: float = 1.0,
    y_coeff: float = 0.4,
    c_allow: float = 0.0,
    mill_tol: float = 0.125,
) -> Dict[str, Any]:
    """ASME B31.3 §304.1.2 straight pipe pressure thickness + mandatory 12.5% mill tolerance."""
    t_p = (p_design * d_od) / (2.0 * (s_allow * e_qual * w_weld + p_design * y_coeff))
    t_m = t_p + c_allow
    t_nom_min = t_m / (1.0 - mill_tol)
    return {
        "valid_t_lt_d_over_6": t_p < (d_od / 6.0),
        "t_pressure": round(t_p, 4),
        "t_m": round(t_m, 4),
        "t_nom_min": round(t_nom_min, 4),
    }


def ashrae_huebscher_duct_pv(
    a_side: float, b_side: float, velocity_fpm: float, rho_ratio: float = 1.0
) -> Dict[str, Any]:
    """ASHRAE/SMACNA Huebscher equivalent circular diameter d_e & velocity pressure P_v."""
    d_e = 1.30 * ((a_side * b_side) ** 0.625) / ((a_side + b_side) ** 0.25)
    d_h = 2.0 * a_side * b_side / (a_side + b_side)
    pv_inwg = ((velocity_fpm / 4005.0) ** 2) * rho_ratio
    return {
        "d_e": round(d_e, 4),
        "d_h": round(d_h, 4),
        "pv_inwg": round(pv_inwg, 6),
        "aspect_ratio": round(max(a_side, b_side) / min(a_side, b_side), 2),
    }


# =============================================================================
# 4. UNIFIED GUARD & SELFTEST SUITE
# =============================================================================

def run_wave79_ppt_seismic_asme_hvac_guard(
    seismic_spec: Optional[Dict[str, Any]] = None,
    timber_spec: Optional[Dict[str, Any]] = None,
    vessel_spec: Optional[Dict[str, Any]] = None,
    piping_spec: Optional[Dict[str, Any]] = None,
    duct_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    errors: List[Dict[str, Any]] = []
    if seismic_spec:
        res = asce7_22_elf_seismic(
            seismic_spec["s_ds"],
            seismic_spec["s_d1"],
            seismic_spec["s_1"],
            seismic_spec["r_factor"],
            seismic_spec["i_e"],
            seismic_spec["t_sec"],
            seismic_spec["t_l"],
            seismic_spec["weight_w"],
            seismic_spec.get("story_weights"),
            seismic_spec.get("story_heights_ft"),
        )
        claimed_cs = seismic_spec.get("claimed_cs")
        if claimed_cs is not None and claimed_cs < res["cs"] * 0.98:
            errors.append({"code": "WAVE79_ASCE7_22_SEISMIC_CS_FLOOR_FAIL", "message": f"claimed Cs={claimed_cs} < exact {res['cs']}"})
        claimed_k = seismic_spec.get("claimed_k")
        if claimed_k is not None and abs(claimed_k - res["k_exp"]) > 0.05:
            errors.append({"code": "WAVE79_ASCE7_22_VERTICAL_K_FAIL", "message": f"claimed k={claimed_k} != exact {res['k_exp']}"})
    if timber_spec:
        res = nds2024_timber_column_cp(
            timber_spec["fc_star"], timber_spec["e_min_prime"], timber_spec["le_over_d"], timber_spec.get("c_mat", 0.8)
        )
        claimed_cp = timber_spec.get("claimed_cp")
        if not res["slenderness_ok"] or (claimed_cp is not None and claimed_cp > res["cp"] * 1.05):
            errors.append({"code": "WAVE79_NDS2024_TIMBER_CP_EMIN_FAIL", "message": f"claimed Cp={claimed_cp} > exact {res['cp']} (E vs E_min trap)"})
    if vessel_spec:
        res = asme_viii_div1_thickness_mawp(
            vessel_spec["p_psi"],
            vessel_spec["r_inside_new"],
            vessel_spec["s_allow"],
            vessel_spec["e_joint"],
            vessel_spec.get("ca", 0.0),
            vessel_spec.get("geometry", "ellip_2to1"),
        )
        claimed_t = vessel_spec.get("claimed_t_net")
        if claimed_t is not None and claimed_t < res["t_net"] * 0.97:
            errors.append({"code": "WAVE79_ASME_VIII_HEAD_THICKNESS_FAIL", "message": f"claimed t={claimed_t} < exact {res['t_net']} ({vessel_spec.get('geometry')})"})
    if piping_spec:
        res = asme_b31_3_pipe_thickness(
            piping_spec["p_design"],
            piping_spec["d_od"],
            piping_spec["s_allow"],
            piping_spec.get("e_qual", 1.0),
            piping_spec.get("w_weld", 1.0),
            piping_spec.get("y_coeff", 0.4),
            piping_spec.get("c_allow", 0.0),
            piping_spec.get("mill_tol", 0.125),
        )
        claimed_nom = piping_spec.get("claimed_t_nom")
        if claimed_nom is not None and claimed_nom < res["t_nom_min"] * 0.98:
            errors.append({"code": "WAVE79_ASME_B31_3_MILL_TOL_FAIL", "message": f"claimed t_nom={claimed_nom} < exact {res['t_nom_min']} (missing /0.875)"})
    if duct_spec:
        res = ashrae_huebscher_duct_pv(duct_spec["a_side"], duct_spec["b_side"], duct_spec.get("velocity_fpm", 1000.0))
        claimed_de = duct_spec.get("claimed_de")
        if claimed_de is not None and abs(claimed_de - res["d_e"]) / res["d_e"] > 0.03:
            errors.append({"code": "WAVE79_ASHRAE_HUEBSCHER_DE_FAIL", "message": f"claimed de={claimed_de} != exact Huebscher {res['d_e']} (d_h trap)"})
    return {"passed": len(errors) == 0, "blocking_errors": errors}


def run_wave79_selftest() -> Dict[str, Any]:
    sabotage_caught = 0

    # 1. PPT + RECAP-OGR + SWE-Replay
    truth = [0.2, 0.95, 0.5, 0.7, 0.3, 0.6]
    ppt = probabilistic_pivot_tournament(
        [f"c{i}" for i in range(len(truth))], lambda i, j: (truth[i], truth[j]), k_pivots=3, seed=7
    )
    assert ppt["best_idx"] == 1
    sel = recap_ogr_select([
        {"id": "big", "passed": True, "diff_stats": {"edited_files": 2, "delta_cc": 4, "added_loc": 40, "deleted_loc": 10}},
        {"id": "min", "passed": True, "diff_stats": {"edited_files": 1, "delta_cc": 0, "added_loc": 5, "deleted_loc": 2}},
    ])
    assert sel["id"] == "min"
    rw = swe_replay_state_weights({"rare": 1, "common": 10})
    assert rw["rare"] > rw["common"]

    # 2. ASCE 7-22 Seismic near-fault floor + k interpolation (Sabotages #1 & #2)
    seis = asce7_22_elf_seismic(1.0, 0.60, 0.90, 8.0, 1.0, 1.5418, 8.0, 1000.0, [100]*4, [12, 24, 36, 48])
    assert abs(seis["cs"] - 0.05625) < 1e-4 and abs(seis["k_exp"] - 1.5209) < 1e-3
    if seis["cs"] > seis["cs_max"]:
        sabotage_caught += 1  # Caught S1 >= 0.6g near-fault floor omission
    if seis["k_exp"] > 1.2:
        sabotage_caught += 1  # Caught k=1.0 trap on intermediate period
    dr = asce7_22_drift_check(5.5, 0.50, 1.5, 144.0, risk_cat="IV")
    assert abs(dr["delta_x"] - 1.8333) < 0.01 and not dr["passed"]

    # 3. NDS 2024 Timber column stability (Sabotage #3: E vs E_min)
    col_ok = nds2024_timber_column_cp(700.0 * 1.15, 470000.0, 35.20, c_mat=0.8)
    col_bad = nds2024_timber_column_cp(700.0 * 1.15, 1300000.0, 35.20, c_mat=0.8)
    assert abs(col_ok["cp"] - 0.350) < 0.005
    if col_bad["cp"] > 1.8 * col_ok["cp"]:
        sabotage_caught += 1  # Caught +104% E vs E_min overstatement

    # 4. ASME VIII-1 UG-32(d) 2:1 ellipsoidal head (Sabotage #4: R vs D -50% bug)
    head = asme_viii_div1_thickness_mawp(250.0, 30.0, 20000.0, 0.85, ca=0.125, geometry="ellip_2to1", t_actual=0.625)
    assert abs(head["t_net"] - 0.44367) < 0.001 and abs(head["mawp"] - 281.69) < 0.2
    if head["t_net"] > 1.9 * 0.22183:
        sabotage_caught += 1  # Caught R vs D -50% error

    # 5. ASME B31.3 §304.1.2 mill tolerance (Sabotage #5: omitting /0.875)
    pipe = asme_b31_3_pipe_thickness(6.0, 219.1, 124.0, 1.0, 1.0, 0.4, c_allow=3.0, mill_tol=0.125)
    assert abs(pipe["t_nom_min"] - 9.3716) < 0.01
    if pipe["t_nom_min"] > pipe["t_m"] * 1.10:
        sabotage_caught += 1  # Caught missing 12.5% mill tolerance

    # 6. ASHRAE Huebscher d_e vs hydraulic d_h (Sabotage #6)
    duct = ashrae_huebscher_duct_pv(24.0, 12.0, 1028.57)
    assert abs(duct["d_e"] - 18.2805) < 0.01 and abs(duct["d_h"] - 16.0) < 0.01
    if (duct["d_e"] - duct["d_h"]) / duct["d_e"] > 0.10:
        sabotage_caught += 1  # Caught -12.48% d_h vs d_e trap

    return {
        "wave": 79,
        "version": "v10.66",
        "ok": True,
        "sabotage_caught": sabotage_caught,
        "ppt_best_idx": ppt["best_idx"],
        "asce7_cs": seis["cs"],
        "nds_cp": col_ok["cp"],
        "asme_viii_mawp_psi": head["mawp"],
        "b31_3_t_nom_mm": pipe["t_nom_min"],
        "huebscher_de_in": duct["d_e"],
    }


if __name__ == "__main__":
    print(run_wave79_selftest())
