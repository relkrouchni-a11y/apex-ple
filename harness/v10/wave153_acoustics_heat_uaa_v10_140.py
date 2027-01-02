"""APEX-HERMES v10.140 (Wave 153) — Deterministic Engineering & Verification Guards.

Pure Python stdlib guards synthesized from non-Kaggle standards & late-2026 arXiv:
1. Architectural Acoustics Sabine vs Norris-Eyring RT60 + ISO 9613-1 Air Absorption Guard
2. HVAC Room Constant R, Indoor SPL (Lw -> Lp) & Incoherent Decibel Summation Guard
3. Heat Transfer Lumped Capacitance (Biot Number Bi = h*Lc/k_s < 0.1) Transient Guard
4. Internal Turbulent Pipe Convection Gnielinski (1976) / Petukhov vs Dittus-Boelter Guard
5. UAA (arXiv:2610.22858, Oct 2026) Pairwise Dispersion Uncertainty-Aware Pruning & Budgeting Guard
6. UAA (arXiv:2610.22858, Oct 2026) Corollary 1 Bernstein Sample-Budget & Variance-Cap Guard
"""

from __future__ import annotations

import itertools
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. Architectural Acoustics — Sabine vs Norris-Eyring RT60 Guard
# ---------------------------------------------------------------------------

def acoustics_rt60_sabine_eyring_guard(
    volume_m3: float,
    surfaces: Sequence[Tuple[float, float]],
    air_m_np_m: float = 0.0,
    reported_rt60_s: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify Sabine vs Norris-Eyring RT60 (SI) and flag Sabine misuse when alpha_bar >= 0.20."""
    if volume_m3 <= 0.0 or air_m_np_m < 0.0 or not surfaces:
        raise ValueError("Require V > 0, m >= 0, and non-empty surfaces [(area_m2, alpha)].")

    total_s = 0.0
    a_surf = 0.0
    for s_i, alpha_i in surfaces:
        if s_i <= 0.0 or not (0.0 <= alpha_i < 1.0):
            raise ValueError("Each surface must have area > 0 and 0 <= alpha < 1.")
        total_s += s_i
        a_surf += s_i * alpha_i

    alpha_bar = a_surf / total_s
    air_term = 4.0 * air_m_np_m * volume_m3
    rt_sabine = 0.161 * volume_m3 / (a_surf + air_term)
    rt_eyring = 0.161 * volume_m3 / (-total_s * math.log(1.0 - alpha_bar) + air_term)
    rt_eyring_log10_trap = 0.161 * volume_m3 / (-total_s * math.log10(1.0 - alpha_bar) + air_term)

    use_eyring = alpha_bar >= 0.20
    rt_auth = rt_eyring if use_eyring else rt_sabine

    status = "PASS"
    detected_trap: Optional[str] = None
    if reported_rt60_s is not None and abs(reported_rt60_s - rt_auth) / rt_auth > rel_tol:
        status = "FAIL"
        traps: Dict[str, float] = {"log10_instead_of_ln_in_eyring_trap": rt_eyring_log10_trap}
        if use_eyring:
            traps["sabine_in_absorptive_room_trap"] = rt_sabine
        best = min(traps.items(), key=lambda kv: abs(reported_rt60_s - kv[1]) / kv[1])
        if abs(reported_rt60_s - best[1]) / best[1] <= 0.025:
            detected_trap = best[0]

    return {
        "status": status,
        "total_area_m2": round(total_s, 4),
        "a_surf_m2_sab": round(a_surf, 4),
        "alpha_bar": round(alpha_bar, 6),
        "air_4mv": round(air_term, 4),
        "authoritative_model": "NORRIS_EYRING" if use_eyring else "SABINE",
        "rt60_sabine_s": round(rt_sabine, 4),
        "rt60_eyring_s": round(rt_eyring, 4),
        "rt60_auth_s": round(rt_auth, 4),
        "detected_trap": detected_trap,
    }


# ---------------------------------------------------------------------------
# 2. HVAC Acoustics — Room Constant R, Indoor SPL & Incoherent dB Sum Guard
# ---------------------------------------------------------------------------

def hvac_room_spl_db_sum_guard(
    lw_db: float,
    q_directivity: float,
    r_dist_m: float,
    total_area_m2: float,
    alpha_bar: float,
    extra_spl_sources_db: Optional[Sequence[float]] = None,
    reported_lp_db: Optional[float] = None,
    reported_ltot_db: Optional[float] = None,
    abs_tol_db: float = 0.25,
) -> Dict[str, Any]:
    """Verify SI room constant R, indoor Lp from Lw, and incoherent multi-source dB summation."""
    if min(q_directivity, r_dist_m, total_area_m2) <= 0.0 or not (0.0 < alpha_bar < 1.0):
        raise ValueError("Require Q > 0, r > 0, S > 0, and 0 < alpha_bar < 1.")

    a_surf = total_area_m2 * alpha_bar
    r_const = a_surf / (1.0 - alpha_bar)
    rc_m = math.sqrt(q_directivity * r_const / (16.0 * math.pi))

    direct_term = q_directivity / (4.0 * math.pi * r_dist_m * r_dist_m)
    reverb_term = 4.0 / r_const
    lp_db = lw_db + 10.0 * math.log10(direct_term + reverb_term)

    lp_traps = {
        "used_A_instead_of_R_trap": lw_db + 10.0 * math.log10(direct_term + 4.0 / a_surf),
        "free_field_only_dropped_4_over_R_trap": lw_db + 10.0 * math.log10(direct_term),
    }

    all_levels = [lp_db] + (list(extra_spl_sources_db) if extra_spl_sources_db else [])
    l_tot = 10.0 * math.log10(sum(10.0 ** (lvl / 10.0) for lvl in all_levels))
    ltot_traps = {
        "arithmetic_avg_db_trap": sum(all_levels) / len(all_levels),
        "arithmetic_sum_db_trap": sum(all_levels),
        "coherent_20log10_db_sum_trap": 20.0 * math.log10(sum(10.0 ** (lvl / 20.0) for lvl in all_levels)),
    }

    status = "PASS"
    detected_traps: List[str] = []
    if reported_lp_db is not None and abs(reported_lp_db - lp_db) > abs_tol_db:
        status = "FAIL"
        best = min(lp_traps.items(), key=lambda kv: abs(reported_lp_db - kv[1]))
        if abs(reported_lp_db - best[1]) <= 0.35:
            detected_traps.append(best[0])

    if reported_ltot_db is not None and abs(reported_ltot_db - l_tot) > abs_tol_db:
        status = "FAIL"
        best = min(ltot_traps.items(), key=lambda kv: abs(reported_ltot_db - kv[1]))
        if abs(reported_ltot_db - best[1]) <= 0.35:
            detected_traps.append(best[0])

    return {
        "status": status,
        "room_constant_r_m2": round(r_const, 4),
        "critical_distance_rc_m": round(rc_m, 4),
        "lp_db": round(lp_db, 4),
        "l_tot_db": round(l_tot, 4),
        "detected_traps": detected_traps,
    }


# ---------------------------------------------------------------------------
# 3. Heat Transfer — Lumped Capacitance (Biot Number Bi < 0.1) Guard
# ---------------------------------------------------------------------------

def heat_lumped_capacitance_biot_guard(
    geometry: str,
    dim_m: float,
    h_w_m2k: float,
    k_solid_w_mk: float,
    rho_kg_m3: float,
    cp_j_kgk: float,
    t_init_c: float,
    t_inf_c: float,
    time_s: float,
    reported_t_final_c: Optional[float] = None,
    abs_tol_c: float = 1.0,
) -> Dict[str, Any]:
    """Verify Biot number (Bi < 0.1) and lumped-capacitance cooling/heating temperature."""
    if min(dim_m, h_w_m2k, k_solid_w_mk, rho_kg_m3, cp_j_kgk) <= 0.0 or time_s < 0.0:
        raise ValueError("All physical dimensions/properties must be positive and time >= 0.")

    geom_key = geometry.lower()
    if geom_key == "sphere":
        # dim_m is diameter D -> Lc = R/3 = D/6
        lc = dim_m / 6.0
    elif geom_key == "cylinder":
        # dim_m is diameter D -> Lc = R/2 = D/4
        lc = dim_m / 4.0
    elif geom_key == "plane_wall":
        # dim_m is total thickness 2L (both faces exposed) -> Lc = L = dim_m/2
        lc = dim_m / 2.0
    else:
        raise ValueError(f"Unsupported geometry '{geometry}'.")

    bi = h_w_m2k * lc / k_solid_w_mk
    valid_lumped = bi < 0.1
    tau_s = rho_kg_m3 * cp_j_kgk * lc / h_w_m2k
    t_final = t_inf_c + (t_init_c - t_inf_c) * math.exp(-time_s / tau_s)

    status = "PASS" if valid_lumped else "INVALID_BIOT_GE_0_1"
    detected_trap: Optional[str] = None

    if not valid_lumped and reported_t_final_c is not None:
        detected_trap = "lumped_applied_above_bi_0_1_trap"
    elif valid_lumped and reported_t_final_c is not None and abs(reported_t_final_c - t_final) > abs_tol_c:
        status = "FAIL"
        traps: Dict[str, float] = {}
        if geom_key == "sphere":
            tau_d = rho_kg_m3 * cp_j_kgk * dim_m / h_w_m2k
            tau_r = rho_kg_m3 * cp_j_kgk * (dim_m / 2.0) / h_w_m2k
            traps["used_diameter_D_instead_of_D_over_6_trap"] = t_inf_c + (t_init_c - t_inf_c) * math.exp(-time_s / tau_d)
            traps["used_radius_R_instead_of_R_over_3_trap"] = t_inf_c + (t_init_c - t_inf_c) * math.exp(-time_s / tau_r)
        if traps:
            best = min(traps.items(), key=lambda kv: abs(reported_t_final_c - kv[1]))
            if abs(reported_t_final_c - best[1]) <= 1.5:
                detected_trap = best[0]

    return {
        "status": status,
        "lc_m": round(lc, 6),
        "biot_number": round(bi, 6),
        "valid_lumped": valid_lumped,
        "tau_s": round(tau_s, 4),
        "t_final_c": round(t_final, 4),
        "detected_trap": detected_trap,
    }


# ---------------------------------------------------------------------------
# 4. Internal Turbulent Pipe Convection — Gnielinski (1976) vs Dittus-Boelter
# ---------------------------------------------------------------------------

def heat_pipe_gnielinski_db_guard(
    re_d: float,
    pr: float,
    k_fluid_w_mk: float,
    d_m: float,
    heating: bool = True,
    reported_nu: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify Gnielinski (1976) + Petukhov Darcy f vs Dittus-Boelter and catch silent traps."""
    if min(re_d, pr, k_fluid_w_mk, d_m) <= 0.0:
        raise ValueError("Re, Pr, k_fluid, and D must be positive.")
    if not (3000.0 <= re_d <= 5e6) or not (0.5 <= pr <= 2000.0):
        raise ValueError("Gnielinski valid range: 3000 <= Re <= 5e6 and 0.5 <= Pr <= 2000.")

    f_petukhov = (0.790 * math.log(re_d) - 1.64) ** -2
    nu_gniel = ((f_petukhov / 8.0) * (re_d - 1000.0) * pr) / (
        1.0 + 12.7 * math.sqrt(f_petukhov / 8.0) * (pr ** (2.0 / 3.0) - 1.0)
    )
    h_gniel = nu_gniel * k_fluid_w_mk / d_m

    n_db = 0.4 if heating else 0.3
    n_db_wrong = 0.3 if heating else 0.4
    nu_db = 0.023 * (re_d ** 0.8) * (pr ** n_db)
    nu_db_swapped = 0.023 * (re_d ** 0.8) * (pr ** n_db_wrong)
    db_valid = (re_d >= 10000.0) and (0.6 <= pr <= 160.0)

    f_log10 = (0.790 * math.log10(re_d) - 1.64) ** -2
    nu_log10 = ((f_log10 / 8.0) * (re_d - 1000.0) * pr) / (
        1.0 + 12.7 * math.sqrt(f_log10 / 8.0) * (pr ** (2.0 / 3.0) - 1.0)
    )
    nu_no_1000 = ((f_petukhov / 8.0) * re_d * pr) / (
        1.0 + 12.7 * math.sqrt(f_petukhov / 8.0) * (pr ** (2.0 / 3.0) - 1.0)
    )
    f_fanning = f_petukhov / 4.0
    nu_fanning = ((f_fanning / 8.0) * (re_d - 1000.0) * pr) / (
        1.0 + 12.7 * math.sqrt(f_fanning / 8.0) * (pr ** (2.0 / 3.0) - 1.0)
    )

    traps = {
        "dittus_boelter_below_re_10000_trap": nu_db,
        "dittus_boelter_swapped_n_trap": nu_db_swapped,
        "log10_instead_of_ln_in_petukhov_trap": nu_log10,
        "omitted_minus_1000_in_gnielinski_trap": nu_no_1000,
        "fanning_instead_of_darcy_f_trap": nu_fanning,
    }

    status = "PASS"
    detected_trap: Optional[str] = None
    if reported_nu is not None and abs(reported_nu - nu_gniel) / nu_gniel > rel_tol:
        status = "FAIL"
        best = min(traps.items(), key=lambda kv: abs(reported_nu - kv[1]) / kv[1])
        if abs(reported_nu - best[1]) / best[1] <= 0.025:
            detected_trap = best[0]

    return {
        "status": status,
        "f_petukhov_darcy": round(f_petukhov, 6),
        "nu_gnielinski": round(nu_gniel, 4),
        "h_gnielinski_w_m2k": round(h_gniel, 2),
        "nu_dittus_boelter": round(nu_db, 4),
        "dittus_boelter_valid": db_valid,
        "detected_trap": detected_trap,
    }


# ---------------------------------------------------------------------------
# 5. UAA (arXiv:2610.22858) — Pairwise Dispersion Pruning & Budgeting Guard
# ---------------------------------------------------------------------------

def uaa_dispersion_pruning_guard(
    candidates: Sequence[Tuple[str, float, Sequence[float]]],
    sibling_raw_u: Sequence[float],
    lam: float = 0.5,
    b_full: int = 4,
    b_hat: int = 2,
    k_hat: int = 2,
    norm_tol: float = 1e-4,
) -> Dict[str, Any]:
    """Verify UAA (arXiv:2610.22858) Eq. (6) pairwise cosine dispersion, UAP, and Eq. (5) UAB."""
    n = len(candidates)
    if n < 2 or not (0 < b_hat < b_full) or not (0 < k_hat < n):
        raise ValueError("Require >= 2 candidates, 0 < b_hat < b_full, and 0 < k_hat < len(candidates).")

    norms = [math.sqrt(sum(x * x for x in emb)) for _, _, emb in candidates]
    unnorm_flag = any(abs(nm - 1.0) > norm_tol for nm in norms)
    if any(nm <= 1e-12 for nm in norms):
        raise ValueError("Zero-norm embedding detected.")

    # Eq. (6) unbiased pairwise cosine distance (unit-normalized for numerical safety)
    pair_sum = 0.0
    n_pairs = 0
    for (i, (_, _, e1)), (j, (_, _, e2)) in itertools.combinations(enumerate(candidates), 2):
        dot = sum(a * b for a, b in zip(e1, e2))
        cos_sim = dot / (norms[i] * norms[j])
        pair_sum += 1.0 - cos_sim
        n_pairs += 1
    u_raw = pair_sum / n_pairs

    all_u = list(sibling_raw_u) + [u_raw]
    u_min, u_max = min(all_u), max(all_u)
    span = u_max - u_min

    ranked = sorted([(cid, val) for cid, val, _ in candidates], key=lambda x: x[1], reverse=True)

    if span <= 1e-12:
        return {
            "status": "TRAP_ZERO_SPAN",
            "u_raw": round(u_raw, 6),
            "u_norm": None,
            "next_budget_b": b_full,
            "kept_candidates": [cid for cid, _ in ranked],
            "unnormalized_embeddings_trap": unnorm_flag,
        }

    u_norm = (u_raw - u_min) / span
    if u_norm < lam:
        decision = "LOW_U_PRUNED"
        next_b = b_hat
        kept = [cid for cid, _ in ranked[:k_hat]]
    else:
        decision = "HIGH_U_PRESERVED"
        next_b = b_full
        kept = [cid for cid, _ in ranked]

    return {
        "status": decision,
        "u_raw": round(u_raw, 6),
        "u_norm": round(u_norm, 6),
        "next_budget_b": next_b,
        "kept_candidates": kept,
        "unnormalized_embeddings_trap": unnorm_flag,
    }


# ---------------------------------------------------------------------------
# 6. UAA (arXiv:2610.22858) — Corollary 1 Bernstein Sample-Budget Guard
# ---------------------------------------------------------------------------

def uaa_bernstein_budget_guard(
    u_t: float,
    r_log_y: float,
    lipschitz_l: float = 1.0,
    eps: float = 0.5,
    delta: float = 0.05,
    proposed_b_hat: Optional[int] = None,
) -> Dict[str, Any]:
    """Verify UAA Corollary 1 (Eq. 4) Bernstein sufficient sample count & variance cap."""
    if u_t < 0.0 or min(r_log_y, lipschitz_l, eps) <= 0.0 or not (0.0 < delta < 1.0):
        raise ValueError("Invalid UAA Corollary 1 parameters.")

    var_lip = (lipschitz_l ** 2) * u_t
    var_cap = (r_log_y ** 2) / 4.0
    sigma2_bound = min(var_lip, var_cap)
    cap_active = var_lip > var_cap

    log_term = math.log(2.0 / delta)
    n_floor = (2.0 * r_log_y / (3.0 * eps)) * log_term
    n_exact = ((2.0 * sigma2_bound / (eps ** 2)) + (2.0 * r_log_y / (3.0 * eps))) * log_term
    n_ceil = math.ceil(n_exact)

    below_floor = (proposed_b_hat is not None) and (proposed_b_hat < n_floor)
    return {
        "status": "BELOW_BERNSTEIN_FLOOR" if below_floor else "PASS",
        "sigma2_bound": round(sigma2_bound, 6),
        "variance_cap_active": cap_active,
        "n_floor": round(n_floor, 4),
        "n_exact": round(n_exact, 4),
        "n_ceil": n_ceil,
        "below_floor": below_floor,
    }


def run_wave153_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified dispatcher for Wave 153 (v10.140) deterministic guards."""
    results: Dict[str, Any] = {}
    if "rt60" in payload:
        results["rt60"] = acoustics_rt60_sabine_eyring_guard(**payload["rt60"])
    if "room_spl" in payload:
        results["room_spl"] = hvac_room_spl_db_sum_guard(**payload["room_spl"])
    if "lumped_biot" in payload:
        results["lumped_biot"] = heat_lumped_capacitance_biot_guard(**payload["lumped_biot"])
    if "pipe_conv" in payload:
        results["pipe_conv"] = heat_pipe_gnielinski_db_guard(**payload["pipe_conv"])
    if "uaa_prune" in payload:
        results["uaa_prune"] = uaa_dispersion_pruning_guard(**payload["uaa_prune"])
    if "uaa_bernstein" in payload:
        results["uaa_bernstein"] = uaa_bernstein_budget_guard(**payload["uaa_bernstein"])
    return results


# ---------------------------------------------------------------------------
# 12 Deterministic Unit Selftests
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    # T1: Absorptive Room RT60 PASS (Norris-Eyring with 2000 Hz air = 0.1994 s)
    surfs = [(48.0, 0.45), (48.0, 0.85), (89.6, 0.30)]
    r1 = acoustics_rt60_sabine_eyring_guard(153.6, surfs, air_m_np_m=0.00371, reported_rt60_s=0.1994)
    assert r1["status"] == "PASS"
    assert r1["authoritative_model"] == "NORRIS_EYRING"
    assert abs(r1["rt60_eyring_s"] - 0.1994) < 0.002

    # T2: Absorptive Room RT60 TRAP (Sabine instead of Eyring -> 0.2701 s, +35.45%)
    r2 = acoustics_rt60_sabine_eyring_guard(153.6, surfs, air_m_np_m=0.00371, reported_rt60_s=0.2701)
    assert r2["status"] == "FAIL"
    assert r2["detected_trap"] == "sabine_in_absorptive_room_trap"

    # T3: HVAC Room SPL & Multi-Source dB Sum PASS (Lp=80.72 dB, Ltot=86.25 dB)
    r3 = hvac_room_spl_db_sum_guard(92.0, 2.0, 3.0, 304.0, 57.12 / 304.0, [83.5, 79.0], 80.72, 86.25)
    assert r3["status"] == "PASS"
    assert abs(r3["lp_db"] - 80.7247) < 0.02
    assert abs(r3["l_tot_db"] - 86.2476) < 0.02

    # T4: HVAC Room SPL TRAP (free-field only -6.25 dB & arithmetic avg dB -5.17 dB)
    r4 = hvac_room_spl_db_sum_guard(92.0, 2.0, 3.0, 304.0, 57.12 / 304.0, [83.5, 79.0], 74.48, 81.07)
    assert r4["status"] == "FAIL"
    assert "free_field_only_dropped_4_over_R_trap" in r4["detected_traps"]
    assert "arithmetic_avg_db_trap" in r4["detected_traps"]

    # T5: Lumped Capacitance Sphere PASS (Al sphere D=0.06m -> Bi=0.002439, T(300)=119.40 C)
    r5 = heat_lumped_capacitance_biot_guard("sphere", 0.06, 50.0, 205.0, 2700.0, 900.0, 200.0, 25.0, 300.0, 119.40)
    assert r5["status"] == "PASS"
    assert abs(r5["biot_number"] - 0.002439) < 1e-5
    assert abs(r5["t_final_c"] - 119.40) < 0.05

    # T6: Lumped Capacitance TRAP (diameter D instead of D/6 -> 182.89 C; SS304 Bi=0.617 > 0.1)
    r6a = heat_lumped_capacitance_biot_guard("sphere", 0.06, 50.0, 205.0, 2700.0, 900.0, 200.0, 25.0, 300.0, 182.89)
    r6b = heat_lumped_capacitance_biot_guard("sphere", 0.06, 1000.0, 16.2, 7900.0, 500.0, 200.0, 25.0, 30.0, 106.88)
    assert r6a["status"] == "FAIL" and r6a["detected_trap"] == "used_diameter_D_instead_of_D_over_6_trap"
    assert r6b["status"] == "INVALID_BIOT_GE_0_1" and r6b["detected_trap"] == "lumped_applied_above_bi_0_1_trap"

    # T7: Pipe Convection Gnielinski PASS (Re=6000, Pr=4.32 -> Nu=40.7818, h=1029.33 W/m2K)
    r7 = heat_pipe_gnielinski_db_guard(6000.0, 4.32, 0.631, 0.025, True, reported_nu=40.78)
    assert r7["status"] == "PASS"
    assert r7["dittus_boelter_valid"] is False
    assert abs(r7["nu_gnielinski"] - 40.7818) < 0.02

    # T8: Pipe Convection TRAP (Dittus-Boelter at Re=6000 -> 43.4953 & Petukhov log10 -> 229.08)
    r8a = heat_pipe_gnielinski_db_guard(6000.0, 4.32, 0.631, 0.025, True, reported_nu=43.50)
    r8b = heat_pipe_gnielinski_db_guard(6000.0, 4.32, 0.631, 0.025, True, reported_nu=229.08)
    assert r8a["status"] == "FAIL" and r8a["detected_trap"] == "dittus_boelter_below_re_10000_trap"
    assert r8b["status"] == "FAIL" and r8b["detected_trap"] == "log10_instead_of_ln_in_petukhov_trap"

    # T9: UAA Dispersion PASS (tightly clustered -> LOW_U_PRUNED, top-2 kept, B_{t+1}=2)
    thetas = [0.05, 0.08, 0.02, 0.06]
    cands_low = [(f"a{i+1}", v, (math.cos(th), math.sin(th), 0.0)) for i, (v, th) in enumerate(zip([0.91, 0.88, 0.72, 0.65], thetas))]
    r9 = uaa_dispersion_pruning_guard(cands_low, [0.40, 1.20], lam=0.5, b_full=4, b_hat=2, k_hat=2)
    assert r9["status"] == "LOW_U_PRUNED"
    assert r9["kept_candidates"] == ["a1", "a2"]
    assert r9["next_budget_b"] == 2
    assert abs(r9["u_raw"] - 0.000625) < 1e-4

    # T10: UAA Dispersion TRAP 1 (orthogonal/opposite -> HIGH_U_PRESERVED, U_raw = 4/3 = 1.333333)
    cands_high = [
        ("a1", 0.55, (1.0, 0.0, 0.0)),
        ("a2", 0.53, (0.0, 1.0, 0.0)),
        ("a3", 0.52, (-1.0, 0.0, 0.0)),
        ("a4", 0.50, (0.0, -1.0, 0.0)),
    ]
    r10 = uaa_dispersion_pruning_guard(cands_high, [0.01, 0.50], lam=0.5, b_full=4, b_hat=2, k_hat=2)
    assert r10["status"] == "HIGH_U_PRESERVED"
    assert r10["next_budget_b"] == 4
    assert abs(r10["u_raw"] - 1.333333) < 1e-5

    # T11: UAA Dispersion TRAP 2 (zero-span failsafe + unnormalized embeddings flag)
    cands_unnorm = [(cid, val, tuple(3.0 * x for x in emb)) for cid, val, emb in cands_low]
    r11 = uaa_dispersion_pruning_guard(cands_unnorm, [], lam=0.5, b_full=4, b_hat=2, k_hat=2)
    assert r11["status"] == "TRAP_ZERO_SPAN"
    assert r11["next_budget_b"] == 4
    assert r11["unnormalized_embeddings_trap"] is True

    # T12: UAA Corollary 1 Bernstein Guard + unified dispatcher (variance cap active & below-floor trap)
    r12 = run_wave153_guards({
        "uaa_bernstein": {"u_t": 4.0 / 3.0, "r_log_y": math.log(10.0), "lipschitz_l": 1.0, "eps": 0.5, "delta": 0.05, "proposed_b_hat": 2},
    })
    b12 = r12["uaa_bernstein"]
    assert b12["variance_cap_active"] is True
    assert b12["n_ceil"] == 51
    assert b12["status"] == "BELOW_BERNSTEIN_FLOOR"

    print("WAVE 153 (v10.140) SELFTESTS: 12/12 PASS")


if __name__ == "__main__":
    _run_selftests()
