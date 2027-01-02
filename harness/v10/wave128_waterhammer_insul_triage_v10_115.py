"""APEX-HERMES v10.115 — Wave 128 Deterministic Verification Guards.

Pure-Python stdlib guards covering three non-Kaggle axes:
1. Hydraulic Transients & Water Hammer (AWWA M11, Korteweg-Moens, Joukowsky, Michaud)
2. Industrial Pipe Insulation & Cold-Pipe Condensation (ASTM C680, ISO 12241, Magnus-Tetens)
3. Triage Multiple-Fault Verifier-Guided Repair (Wang et al., arXiv:2612.38362v1, Dec 2026)
"""

from __future__ import annotations

import math
from itertools import combinations, product
from typing import Any, Dict, List, Optional, Sequence, Tuple


G_STD = 9.80665  # m/s^2
SIGMA_ASTM_C680 = 5.6697e-8  # W / (m^2 * K^4)


def _rel_err(reported: Optional[float], exact: float) -> Optional[float]:
    if reported is None:
        return None
    if exact == 0.0:
        return abs(reported)
    return abs(reported - exact) / abs(exact)


# ---------------------------------------------------------------------------
# Guard 1: AWWA M11 / Korteweg-Moens Wave Celerity & Joukowsky Water Hammer
# ---------------------------------------------------------------------------
def check_awwa_m11_joukowsky_water_hammer(
    bulk_modulus_k_pa: float,
    density_rho_kg_m3: float,
    pipe_modulus_e_pa: float,
    diameter_d_m: float,
    wall_thickness_e_m: float,
    restraint_psi: float,
    pipe_length_l_m: float,
    velocity_change_dv_m_s: float,
    closure_time_tc_s: float,
    reported_celerity_a_m_s: Optional[float] = None,
    reported_dh_m: Optional[float] = None,
    reported_is_rapid: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify elastic-pipe wave celerity, critical closure time 2L/a, and Joukowsky/Michaud surge."""
    if any(v <= 0.0 for v in (
        bulk_modulus_k_pa, density_rho_kg_m3, pipe_modulus_e_pa,
        diameter_d_m, wall_thickness_e_m, restraint_psi,
        pipe_length_l_m, velocity_change_dv_m_s, closure_time_tc_s,
    )):
        return {"ok": False, "guard": "awwa_m11_joukowsky_water_hammer", "violations": ["invalid_nonpositive_input"]}

    a0_m_s = math.sqrt(bulk_modulus_k_pa / density_rho_kg_m3)
    denom = 1.0 + (bulk_modulus_k_pa / pipe_modulus_e_pa) * (diameter_d_m / wall_thickness_e_m) * restraint_psi
    a_m_s = a0_m_s / math.sqrt(denom)
    tc_crit_s = (2.0 * pipe_length_l_m) / a_m_s
    is_rapid = closure_time_tc_s <= tc_crit_s

    dh_joukowsky_m = (a_m_s * velocity_change_dv_m_s) / G_STD
    dh_exact_m = dh_joukowsky_m if is_rapid else (2.0 * pipe_length_l_m * velocity_change_dv_m_s) / (G_STD * closure_time_tc_s)
    dp_exact_pa = density_rho_kg_m3 * G_STD * dh_exact_m

    violations: List[str] = []
    if reported_celerity_a_m_s is not None and _rel_err(reported_celerity_a_m_s, a_m_s) > rel_tol:
        tag = "celerity_mismatch"
        if _rel_err(reported_celerity_a_m_s, a0_m_s) <= 0.03:
            tag = "rigid_pipe_acoustic_speed_a0_trap"
        violations.append(f"{tag}: reported={reported_celerity_a_m_s:.2f} exact={a_m_s:.2f}")

    if reported_dh_m is not None and _rel_err(reported_dh_m, dh_exact_m) > rel_tol:
        dh_rigid_m = (a0_m_s * velocity_change_dv_m_s) / G_STD
        dh_michaud_m = (2.0 * pipe_length_l_m * velocity_change_dv_m_s) / (G_STD * closure_time_tc_s)
        tag = "surge_head_mismatch"
        if _rel_err(reported_dh_m, dh_rigid_m) <= 0.03:
            tag = "rigid_pipe_joukowsky_overestimate_trap"
        elif is_rapid and _rel_err(reported_dh_m, dh_michaud_m) <= 0.03:
            tag = "michaud_applied_in_rapid_closure_overshoot_trap"
        violations.append(f"{tag}: reported={reported_dh_m:.2f} exact={dh_exact_m:.2f}")

    if reported_is_rapid is not None and reported_is_rapid != is_rapid:
        tag = "closure_regime_mismatch"
        if (pipe_length_l_m / a_m_s) < closure_time_tc_s <= tc_crit_s and not reported_is_rapid:
            tag = "confused_tc_l_over_a_instead_of_2l_over_a_trap"
        violations.append(f"{tag}: reported={reported_is_rapid} exact={is_rapid} (Tc={tc_crit_s:.2f}s)")

    return {
        "ok": len(violations) == 0,
        "guard": "awwa_m11_joukowsky_water_hammer",
        "a0_m_s": a0_m_s,
        "a_m_s": a_m_s,
        "tc_crit_s": tc_crit_s,
        "is_rapid": is_rapid,
        "dh_exact_m": dh_exact_m,
        "dp_exact_pa": dp_exact_pa,
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Guard 2: Water Hammer Envelope (H_max, H_min) & Column Separation Check
# ---------------------------------------------------------------------------
def check_water_hammer_envelope_column_sep(
    steady_head_h0_m: float,
    surge_head_dh_m: float,
    vapor_head_limit_m: float = -10.0,
    reported_h_max_m: Optional[float] = None,
    reported_column_sep: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify combined transient head envelope H_max = H0 + dH and vapor column separation."""
    if surge_head_dh_m < 0.0:
        return {"ok": False, "guard": "water_hammer_envelope_column_sep", "violations": ["negative_surge_head"]}

    h_max_m = steady_head_h0_m + surge_head_dh_m
    h_min_m = steady_head_h0_m - surge_head_dh_m
    exact_column_sep = h_min_m < vapor_head_limit_m

    violations: List[str] = []
    if reported_h_max_m is not None and _rel_err(reported_h_max_m, h_max_m) > rel_tol:
        tag = "h_max_mismatch"
        if steady_head_h0_m > 0.0 and _rel_err(reported_h_max_m, surge_head_dh_m) <= 0.03:
            tag = "omitted_steady_state_head_h0_trap"
        violations.append(f"{tag}: reported={reported_h_max_m:.2f} exact={h_max_m:.2f}")

    if reported_column_sep is not None and reported_column_sep != exact_column_sep:
        violations.append(f"column_separation_verdict_mismatch: reported={reported_column_sep} exact={exact_column_sep} (Hmin={h_min_m:.2f}m)")

    return {
        "ok": len(violations) == 0,
        "guard": "water_hammer_envelope_column_sep",
        "h_max_m": h_max_m,
        "h_min_m": h_min_m,
        "exact_column_sep": exact_column_sep,
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Guard 3: ASTM C680 Cylindrical Pipe Heat Loss & Critical Radius r_cr = k/h
# ---------------------------------------------------------------------------
def check_astm_c680_cylindrical_critical_radius(
    r_inner_m: float,
    r_outer_m: float,
    k_w_m_k: float,
    h_tot_w_m2_k: float,
    t_pipe_c: float,
    t_amb_c: float,
    reported_r_cr_m: Optional[float] = None,
    reported_q_prime_w_m: Optional[float] = None,
    reported_increases_loss: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify cylindrical radial pipe heat transfer and critical radius r_cr = k / h_tot."""
    if any(v <= 0.0 for v in (r_inner_m, r_outer_m, k_w_m_k, h_tot_w_m2_k)) or r_outer_m < r_inner_m:
        return {"ok": False, "guard": "astm_c680_cylindrical_critical_radius", "violations": ["invalid_geometry_or_thermal_input"]}

    r_cr_m = k_w_m_k / h_tot_w_m2_k
    r_ins = math.log(r_outer_m / r_inner_m) / (2.0 * math.pi * k_w_m_k) if r_outer_m > r_inner_m else 0.0
    r_ext = 1.0 / (2.0 * math.pi * r_outer_m * h_tot_w_m2_k)
    q_prime_w_m = (t_pipe_c - t_amb_c) / (r_ins + r_ext)
    q_bare_w_m = (t_pipe_c - t_amb_c) * (2.0 * math.pi * r_inner_m * h_tot_w_m2_k)
    increases_loss = abs(q_prime_w_m) > abs(q_bare_w_m)

    violations: List[str] = []
    if reported_r_cr_m is not None and _rel_err(reported_r_cr_m, r_cr_m) > rel_tol:
        tag = "r_cr_mismatch"
        if _rel_err(reported_r_cr_m, 0.5 * r_cr_m) <= 0.03:
            tag = "diameter_vs_radius_confusion_in_r_cr_trap"
        violations.append(f"{tag}: reported={reported_r_cr_m:.5f} exact={r_cr_m:.5f}")

    if reported_q_prime_w_m is not None and _rel_err(reported_q_prime_w_m, q_prime_w_m) > rel_tol:
        t_ins = r_outer_m - r_inner_m
        q_flat_ai = (t_pipe_c - t_amb_c) / ((t_ins / (2.0 * math.pi * r_inner_m * k_w_m_k)) + (1.0 / (2.0 * math.pi * r_inner_m * h_tot_w_m2_k)))
        tag = "q_prime_mismatch"
        if _rel_err(reported_q_prime_w_m, q_flat_ai) <= 0.03:
            tag = "flat_slab_instead_of_cylindrical_resistance_trap"
        violations.append(f"{tag}: reported={reported_q_prime_w_m:.4f} exact={q_prime_w_m:.4f}")

    if reported_increases_loss is not None and reported_increases_loss != increases_loss:
        violations.append(f"critical_radius_loss_direction_mismatch: reported={reported_increases_loss} exact={increases_loss}")

    return {
        "ok": len(violations) == 0,
        "guard": "astm_c680_cylindrical_critical_radius",
        "r_cr_m": r_cr_m,
        "r_ins_k_m_w": r_ins,
        "r_ext_k_m_w": r_ext,
        "q_prime_w_m": q_prime_w_m,
        "q_bare_w_m": q_bare_w_m,
        "increases_loss": increases_loss,
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Guard 4: ISO 12241 / ASTM C680 Cold-Pipe Surface Temp & Magnus-Tetens Dew Point
# ---------------------------------------------------------------------------
def check_iso12241_cold_pipe_condensation(
    r_inner_m: float,
    insulation_thickness_m: float,
    k_w_m_k: float,
    h_conv_w_m2_k: float,
    emissivity_eps: float,
    t_pipe_c: float,
    t_amb_c: float,
    rh_pct: float,
    reported_t_dp_c: Optional[float] = None,
    reported_t_s_c: Optional[float] = None,
    reported_condensation_free: Optional[bool] = None,
    abs_tol_c: float = 0.25,
) -> Dict[str, Any]:
    """Verify cold-pipe outer surface temperature with linearized radiation vs Magnus-Tetens T_dp."""
    if any(v <= 0.0 for v in (r_inner_m, k_w_m_k, h_conv_w_m2_k)) or insulation_thickness_m < 0.0 or not (0.0 <= emissivity_eps <= 1.0) or not (0.0 < rh_pct <= 100.0):
        return {"ok": False, "guard": "iso12241_cold_pipe_condensation", "violations": ["invalid_condensation_input"]}

    # Alduchov & Eskridge (1996) Magnus-Tetens dew point
    a_m, b_m = 17.625, 243.04
    gamma = math.log(rh_pct / 100.0) + (a_m * t_amb_c) / (b_m + t_amb_c)
    t_dp_c = (b_m * gamma) / (a_m - gamma)

    r_outer_m = r_inner_m + insulation_thickness_m
    r_ins = math.log(r_outer_m / r_inner_m) / (2.0 * math.pi * k_w_m_k) if insulation_thickness_m > 0.0 else 0.0

    # Fixed-point solve for coupled surface temperature T_s and linearized radiation h_rad
    t_s_c = 0.5 * (t_amb_c + t_pipe_c)
    t_amb_k = t_amb_c + 273.15
    h_rad = 0.0
    for _ in range(40):
        t_s_k = t_s_c + 273.15
        h_rad = emissivity_eps * SIGMA_ASTM_C680 * (t_s_k + t_amb_k) * (t_s_k ** 2 + t_amb_k ** 2)
        h_tot = h_conv_w_m2_k + h_rad
        r_ext = 1.0 / (2.0 * math.pi * r_outer_m * h_tot)
        t_s_next = t_amb_c + (t_pipe_c - t_amb_c) * (r_ext / (r_ins + r_ext))
        if abs(t_s_next - t_s_c) < 1e-9:
            t_s_c = t_s_next
            break
        t_s_c = t_s_next

    exact_condensation_free = t_s_c > t_dp_c

    violations: List[str] = []
    if reported_t_dp_c is not None and abs(reported_t_dp_c - t_dp_c) > abs_tol_c:
        violations.append(f"dew_point_mismatch: reported={reported_t_dp_c:.3f} exact={t_dp_c:.3f}")
    if reported_t_s_c is not None and abs(reported_t_s_c - t_s_c) > abs_tol_c:
        r_ext_norad = 1.0 / (2.0 * math.pi * r_outer_m * h_conv_w_m2_k)
        t_s_norad = t_amb_c + (t_pipe_c - t_amb_c) * (r_ext_norad / (r_ins + r_ext_norad))
        tag = "surface_temp_mismatch"
        if emissivity_eps > 0.1 and abs(reported_t_s_c - t_s_norad) <= 0.35:
            tag = "omitted_radiative_heat_transfer_h_rad_trap"
        violations.append(f"{tag}: reported={reported_t_s_c:.3f} exact={t_s_c:.3f}")
    if reported_condensation_free is not None and reported_condensation_free != exact_condensation_free:
        violations.append(f"condensation_verdict_mismatch: reported={reported_condensation_free} exact={exact_condensation_free} (Ts={t_s_c:.2f}C vs Tdp={t_dp_c:.2f}C)")

    return {
        "ok": len(violations) == 0,
        "guard": "iso12241_cold_pipe_condensation",
        "t_dp_c": t_dp_c,
        "t_s_c": t_s_c,
        "h_rad_w_m2_k": h_rad,
        "exact_condensation_free": exact_condensation_free,
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Guard 5: Triage Exact Noisy-OR Joint-Posterior Repair Ratio (arXiv:2612.38362)
# ---------------------------------------------------------------------------
def check_triage_noisy_or_joint_repair(
    keys: Sequence[str],
    p_post_pass: Dict[str, float],
    failed_checks: Sequence[Tuple[Sequence[str], float]],
    reads: Dict[str, Sequence[str]],
    tokens: Dict[str, float],
    suspects: Sequence[str],
    c0: float = 25.0,
    max_repair_size: int = 3,
    clause_cores: Sequence[Sequence[str]] = (),
    reported_repair_set: Optional[Sequence[str]] = None,
    max_suboptimality_ratio: float = 1.05,
) -> Dict[str, Any]:
    """Verify Wang et al. (arXiv:2612.38362v1) exact Noisy-OR joint posterior and min c(S)/gamma(S)."""
    if not keys or not suspects or c0 < 0.0:
        return {"ok": False, "guard": "triage_noisy_or_joint_repair", "violations": ["invalid_triage_input"]}

    def dep_closure(s_set: Sequence[str]) -> frozenset:
        clos = set(s_set)
        changed = True
        while changed:
            changed = False
            for d, rs in reads.items():
                if d not in clos and any(x in clos for x in rs):
                    clos.add(d)
                    changed = True
        return frozenset(clos)

    dist: Dict[frozenset, float] = {}
    for bits in product((0, 1), repeat=len(keys)):
        f = dict(zip(keys, bits))
        if any(not any(f[k] for k in core) for core in clause_cores):
            continue
        w = 1.0
        for k in keys:
            pk = p_post_pass[k]
            w *= pk if f[k] else (1.0 - pk)
        for a_set, eta in failed_checks:
            w *= 1.0 - (1.0 - eta) ** sum(f[j] for j in a_set)
        grp = frozenset(s for s in suspects if f[s] == 1)
        dist[grp] = dist.get(grp, 0.0) + w

    z_norm = sum(dist.values())
    if z_norm <= 0.0:
        return {"ok": False, "guard": "triage_noisy_or_joint_repair", "violations": ["zero_posterior_partition"]}
    dist = {g: w / z_norm for g, w in dist.items()}

    def eval_repair(s_set: Sequence[str]) -> Tuple[float, frozenset, float, float, bool]:
        clos = dep_closure(s_set)
        admissible = not any(not (set(core) & clos) for core in clause_cores)
        rem = [m for m in suspects if m not in clos]
        gamma = sum(prob for g, prob in dist.items() if all(m not in g for m in rem))
        cost = c0 + sum(tokens[d] for d in clos)
        ratio = (cost / gamma) if (admissible and gamma > 0.0) else math.inf
        return ratio, clos, cost, gamma, admissible

    best: Optional[Tuple[float, Tuple[str, ...], frozenset, float, float]] = None
    seen_clos = set()
    for sz in range(min(max_repair_size, len(suspects)) + 1):
        for s_comb in combinations(suspects, sz):
            clos = dep_closure(s_comb)
            if clos in seen_clos:
                continue
            seen_clos.add(clos)
            ratio, _, cost, gamma, admissible = eval_repair(s_comb)
            if not admissible:
                continue
            if best is None or ratio < best[0]:
                best = (ratio, s_comb, clos, cost, gamma)

    if best is None:
        return {"ok": False, "guard": "triage_noisy_or_joint_repair", "violations": ["no_admissible_repair"]}

    opt_ratio, opt_set, opt_clos, opt_cost, opt_gamma = best
    violations: List[str] = []
    if reported_repair_set is not None:
        rep_ratio, rep_clos, rep_cost, rep_gamma, rep_adm = eval_repair(reported_repair_set)
        if not rep_adm:
            violations.append(f"inadmissible_repair_leaves_clause_core_intact: {sorted(rep_clos)}")
        elif rep_ratio > opt_ratio * max_suboptimality_ratio:
            violations.append(
                f"suboptimal_single_or_latest_conflict_repair_trap: reported={sorted(rep_clos)} "
                f"(ratio={rep_ratio:.2f}, gamma={rep_gamma:.4f}) vs optimal={sorted(opt_clos)} (ratio={opt_ratio:.2f})"
            )

    return {
        "ok": len(violations) == 0,
        "guard": "triage_noisy_or_joint_repair",
        "partition_z": z_norm,
        "optimal_repair": sorted(opt_set),
        "optimal_closure": sorted(opt_clos),
        "optimal_cost": opt_cost,
        "optimal_gamma": opt_gamma,
        "optimal_ratio": opt_ratio,
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Guard 6: Triage Fallible-Critic Log-Odds & Leaky-Conflict Gate (arXiv:2612.38362)
# ---------------------------------------------------------------------------
def check_triage_fallible_critic_leaky_gate(
    p_in: float,
    flagged: bool,
    lambda1: float,
    lambda0: float,
    mu0: float,
    reported_p_out: Optional[float] = None,
    reported_cache_as_core: Optional[bool] = None,
    reported_trust_flag_upward: Optional[bool] = None,
    abs_tol: float = 1e-3,
) -> Dict[str, Any]:
    """Verify Sec. 3.4 critic log-odds discounting and Theorem 1 leaky-conflict non-pruning gate."""
    if not (0.0 < p_in < 1.0) or not (0.0 < lambda1 < 1.0) or not (0.0 < lambda0 < 1.0) or not (0.0 <= mu0 <= 1.0):
        return {"ok": False, "guard": "triage_fallible_critic_leaky_gate", "violations": ["invalid_critic_params"]}

    o_in = p_in / (1.0 - p_in)
    lr = (lambda1 / lambda0) if flagged else ((1.0 - lambda1) / (1.0 - lambda0))
    o_out = o_in * lr
    exact_p_out = o_out / (1.0 + o_out)
    exact_informative = lambda1 > lambda0
    exact_cache_as_core = (mu0 == 0.0)

    violations: List[str] = []
    if reported_p_out is not None and abs(reported_p_out - exact_p_out) > abs_tol:
        violations.append(f"critic_posterior_mismatch: reported={reported_p_out:.4f} exact={exact_p_out:.4f}")
    if reported_cache_as_core is not None and reported_cache_as_core != exact_cache_as_core:
        tag = "leaky_conflict_cached_as_hard_pruning_core_trap" if (reported_cache_as_core and mu0 > 0.0) else "cache_core_mismatch"
        violations.append(f"{tag}: reported={reported_cache_as_core} exact={exact_cache_as_core} (mu0={mu0:.3f})")
    if reported_trust_flag_upward is not None and reported_trust_flag_upward != exact_informative:
        tag = "uninformative_or_inverted_critic_trusted_trap" if (reported_trust_flag_upward and not exact_informative) else "critic_informativeness_mismatch"
        violations.append(f"{tag}: reported={reported_trust_flag_upward} exact={exact_informative} (LR={lr:.3f})")

    return {
        "ok": len(violations) == 0,
        "guard": "triage_fallible_critic_leaky_gate",
        "lr": lr,
        "exact_p_out": exact_p_out,
        "exact_informative": exact_informative,
        "exact_cache_as_core": exact_cache_as_core,
        "violations": violations,
    }


def run_wave128_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch any Wave 128 guard payloads present in a verification bundle."""
    results: List[Dict[str, Any]] = []
    dispatch = [
        ("water_hammer", check_awwa_m11_joukowsky_water_hammer),
        ("water_hammer_envelope", check_water_hammer_envelope_column_sep),
        ("pipe_critical_radius", check_astm_c680_cylindrical_critical_radius),
        ("cold_pipe_condensation", check_iso12241_cold_pipe_condensation),
        ("triage_joint_repair", check_triage_noisy_or_joint_repair),
        ("triage_critic_leaky", check_triage_fallible_critic_leaky_gate),
    ]
    for key, fn in dispatch:
        if key in payload and isinstance(payload[key], dict):
            results.append(fn(**payload[key]))
    all_ok = all(r["ok"] for r in results)
    return {"wave": 128, "version": "v10.115", "ok": all_ok, "checked": len(results), "results": results}


def selftest() -> Tuple[int, int]:
    """Run 12 deterministic checks (6 PASS + 6 sabotage FAIL)."""
    checks: List[Tuple[str, bool]] = []

    # 1. Water Hammer PASS (GRP DN800: a=605.59 m/s, Tc=39.63s, tc=30s rapid -> dH=123.51 m)
    r1 = check_awwa_m11_joukowsky_water_hammer(
        bulk_modulus_k_pa=2.19e9, density_rho_kg_m3=998.2, pipe_modulus_e_pa=20.0e9,
        diameter_d_m=0.800, wall_thickness_e_m=0.016, restraint_psi=0.91,
        pipe_length_l_m=12_000.0, velocity_change_dv_m_s=2.0, closure_time_tc_s=30.0,
        reported_celerity_a_m_s=605.59, reported_dh_m=123.51, reported_is_rapid=True,
    )
    checks.append(("G1_PASS_water_hammer_grp", r1["ok"]))

    # 2. Water Hammer FAIL (rigid speed a0=1481.20 & Michaud overshoot 163.15 m in rapid zone)
    r2 = check_awwa_m11_joukowsky_water_hammer(
        bulk_modulus_k_pa=2.19e9, density_rho_kg_m3=998.2, pipe_modulus_e_pa=20.0e9,
        diameter_d_m=0.800, wall_thickness_e_m=0.016, restraint_psi=0.91,
        pipe_length_l_m=12_000.0, velocity_change_dv_m_s=2.0, closure_time_tc_s=30.0,
        reported_celerity_a_m_s=1481.20, reported_dh_m=163.15, reported_is_rapid=False,
    )
    checks.append(("G1_FAIL_rigid_and_michaud_trap", (not r2["ok"]) and len(r2["violations"]) == 3))

    # 3. Water Hammer Envelope PASS (H0=55m, dH=123.51m -> Hmax=178.51m, Hmin=-68.51m -> column sep True)
    r3 = check_water_hammer_envelope_column_sep(
        steady_head_h0_m=55.0, surge_head_dh_m=123.51,
        reported_h_max_m=178.51, reported_column_sep=True,
    )
    checks.append(("G2_PASS_envelope", r3["ok"]))

    # 4. Water Hammer Envelope FAIL (omitted H0 -> 123.51m & missed column separation False)
    r4 = check_water_hammer_envelope_column_sep(
        steady_head_h0_m=55.0, surge_head_dh_m=123.51,
        reported_h_max_m=123.51, reported_column_sep=False,
    )
    checks.append(("G2_FAIL_omit_h0_colsep_trap", (not r4["ok"]) and len(r4["violations"]) == 2))

    # 5. ASTM C680 Critical Radius PASS (r_i=5mm, r_o=15mm=r_cr, k=0.15, h=10 -> q'=31.4367 W/m > bare 21.9911)
    r5 = check_astm_c680_cylindrical_critical_radius(
        r_inner_m=0.005, r_outer_m=0.015, k_w_m_k=0.15, h_tot_w_m2_k=10.0,
        t_pipe_c=90.0, t_amb_c=20.0,
        reported_r_cr_m=0.015, reported_q_prime_w_m=31.4367, reported_increases_loss=True,
    )
    checks.append(("G3_PASS_critical_radius", r5["ok"]))

    # 6. ASTM C680 Critical Radius FAIL (flat-slab q'=13.1947 W/m & diameter/radius confusion r_cr=0.0075m)
    r6 = check_astm_c680_cylindrical_critical_radius(
        r_inner_m=0.005, r_outer_m=0.015, k_w_m_k=0.15, h_tot_w_m2_k=10.0,
        t_pipe_c=90.0, t_amb_c=20.0,
        reported_r_cr_m=0.0075, reported_q_prime_w_m=13.1947, reported_increases_loss=False,
    )
    checks.append(("G3_FAIL_flat_slab_and_diam_trap", (not r6["ok"]) and len(r6["violations"]) == 3))

    # 7. ISO 12241 Cold Pipe PASS (DN100, t=22mm, matte eps=0.90 -> Ts > Tdp=24.226C)
    r7 = check_iso12241_cold_pipe_condensation(
        r_inner_m=0.05715, insulation_thickness_m=0.022, k_w_m_k=0.038,
        h_conv_w_m2_k=3.50, emissivity_eps=0.90, t_pipe_c=2.0, t_amb_c=28.0, rh_pct=80.0,
        reported_t_dp_c=24.226, reported_condensation_free=True,
    )
    checks.append(("G4_PASS_cold_pipe_matte", r7["ok"]))

    # 8. ISO 12241 Cold Pipe FAIL (bright Al eps=0.05 with matte thickness 21.375mm -> Ts=20.559C < Tdp=24.226C!)
    r8 = check_iso12241_cold_pipe_condensation(
        r_inner_m=0.05715, insulation_thickness_m=0.021375, k_w_m_k=0.038,
        h_conv_w_m2_k=3.50, emissivity_eps=0.05, t_pipe_c=2.0, t_amb_c=28.0, rh_pct=80.0,
        reported_condensation_free=True,
    )
    checks.append(("G4_FAIL_bright_al_condensation_trap", (not r8["ok"]) and r8["t_s_c"] < r8["t_dp_c"]))

    # 9. Triage Joint Repair PASS (Appendix B exact reproduction: optimal {d5, d6}, ratio=143.91)
    triage_kwargs = dict(
        keys=["d2", "d5", "d6", "c7", "c8"],
        p_post_pass={"d2": 0.15, "d5": 0.25, "d6": 0.35, "c7": 0.20, "c8": 0.20},
        failed_checks=[(["c7", "d2", "d5"], 0.60), (["c8", "d5", "d6"], 0.60)],
        reads={"d2": ["d1"], "d3": ["d1"], "d4": ["d2"], "d5": ["d3"], "d6": ["d4"]},
        tokens={"d1": 40.0, "d2": 30.0, "d3": 50.0, "d4": 60.0, "d5": 45.0, "d6": 35.0},
        suspects=["d2", "d5", "d6"],
        c0=25.0,
    )
    r9 = check_triage_noisy_or_joint_repair(**triage_kwargs, reported_repair_set=["d5", "d6"])
    checks.append(("G5_PASS_triage_joint", r9["ok"] and abs(r9["optimal_ratio"] - 143.91) < 0.05))

    # 10. Triage Joint Repair FAIL (naive latest-conflict {d6} has ratio 432.83 = 3.01x worse)
    r10 = check_triage_noisy_or_joint_repair(**triage_kwargs, reported_repair_set=["d6"])
    checks.append(("G5_FAIL_latest_conflict_trap", (not r10["ok"]) and any("suboptimal_single_or_latest_conflict_repair_trap" in v for v in r10["violations"])))

    # 11. Triage Critic & Leaky Gate PASS (MATH calibrated lam1=0.69, lam0=0.21, mu0=0.07 -> p_out=0.5227, cache=False)
    r11 = check_triage_fallible_critic_leaky_gate(
        p_in=0.25, flagged=True, lambda1=0.69, lambda0=0.21, mu0=0.07,
        reported_p_out=0.5227, reported_cache_as_core=False, reported_trust_flag_upward=True,
    )
    checks.append(("G6_PASS_triage_critic", r11["ok"]))

    # 12. Triage Critic & Leaky Gate FAIL (inverted critic lam1=0.30 < lam0=0.60 trusted & leaky mu0=0.07 cached as core)
    r12 = check_triage_fallible_critic_leaky_gate(
        p_in=0.25, flagged=True, lambda1=0.30, lambda0=0.60, mu0=0.07,
        reported_cache_as_core=True, reported_trust_flag_upward=True,
    )
    checks.append(("G6_FAIL_inverted_critic_leaky_core_trap", (not r12["ok"]) and len(r12["violations"]) == 2))

    passed = sum(1 for _, ok in checks if ok)
    total = len(checks)
    for name, ok in checks:
        if not ok:
            print(f"FAIL: {name}")
    print(f"WAVE 128 (v10.115) SELFTEST {'PASSED' if passed == total else 'FAILED'}: {passed}/{total} checks OK")
    return passed, total


if __name__ == "__main__":
    p, t = selftest()
    raise SystemExit(0 if p == t else 1)
