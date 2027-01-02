"""
APEX-HERMES v10.147 (Wave 160) Deterministic Verification Guards.

Pure Python 3 stdlib deterministic guards across three non-Kaggle axes:
1. Building Acoustics & MEP Noise Control (ISO 3382 / ASHRAE Handbook Ch. 49):
   - Sabine vs Norris-Eyring reverberation time T_60 (catching Sabine overestimate on
     absorptive rooms alpha_bar > 0.25 and log10-vs-ln traps), incoherent dB addition,
     and point-source free-field divergence L_p(r).
   - Composite partition sound transmission loss TL_comp (catching the catastrophic
     area-weighted arithmetic-mean-of-dB trap).
2. Linear Elastic Fracture Mechanics & Metal Fatigue (LEFM / Paris' Law / Shigley / EN 1993-1-9):
   - Mode-I stress intensity K_I, critical crack length a_c, and analytical Paris' Law
     fatigue life N_f (m != 2 and m == 2 log special case).
   - Modified Goodman, Soderberg, Gerber, Langer static yield, and Palmgren-Miner damage.
3. Give Up to Get More: Inverted-U Test-Time Compute Allocation (Bae, Nov 2026, arXiv:2611.06372):
   - Exact Lagrange-multiplier bisection solver k*(r) = max(0, ln(r/lam)/r), Left-Branch
     Share (LBS) diagnostic catching harmful Harder-Gets-More (HGM) allocation.
   - Imperfect-verifier geometric exit race gating out false-acceptance collapse (FA > p).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


def _rel_err(claimed: float, expected: float) -> float:
    denom = max(abs(expected), 1e-12)
    return abs(claimed - expected) / denom


# ---------------------------------------------------------------------------
# Guard 1: Building Acoustics — Sabine vs Norris-Eyring T_60 & dB Addition
# ---------------------------------------------------------------------------

def verify_room_acoustics_t60_and_spl(
    volume_m3: float,
    surface_area_m2: float,
    alpha_bar: float,
    *,
    units: str = "SI",
    source_levels_db: Optional[Sequence[float]] = None,
    sound_power_lw_db: Optional[float] = None,
    distance_r: Optional[float] = None,
    directivity_q: float = 2.0,
    claimed_t60_s: Optional[float] = None,
    claimed_l_tot_db: Optional[float] = None,
    claimed_lp_db: Optional[float] = None,
    eyring_threshold: float = 0.25,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Verify Sabine vs Norris-Eyring reverberation time T_60, incoherent dB addition,
    and free-field point-source geometric divergence.
    """
    issues: List[str] = []
    if volume_m3 <= 0.0 or surface_area_m2 <= 0.0 or not (0.0 < alpha_bar < 1.0):
        return {
            "guard": "room_acoustics_t60_spl",
            "passed": False,
            "issues": ["Require V > 0, S > 0, and 0 < alpha_bar < 1."],
        }

    u = units.upper()
    if u not in ("SI", "US"):
        return {
            "guard": "room_acoustics_t60_spl",
            "passed": False,
            "issues": [f"Unsupported units '{units}'; expected 'SI' or 'US'."],
        }

    k_const = 0.161 if u == "SI" else 0.049
    A = surface_area_m2 * alpha_bar
    t60_sabine = (k_const * volume_m3) / A
    t60_eyring = (-k_const * volume_m3) / (surface_area_m2 * math.log(1.0 - alpha_bar))
    t60_log10_trap = (-k_const * volume_m3) / (surface_area_m2 * math.log10(1.0 - alpha_bar))
    recommended_model = "eyring" if alpha_bar > eyring_threshold else "sabine"
    t60_ref = t60_eyring if recommended_model == "eyring" else t60_sabine

    if claimed_t60_s is not None and _rel_err(claimed_t60_s, t60_ref) > rel_tol:
        extra = ""
        if recommended_model == "eyring" and _rel_err(claimed_t60_s, t60_sabine) <= 0.02:
            extra = f" (detected Sabine-on-absorptive-room trap at alpha_bar={alpha_bar:.2f} > {eyring_threshold:.2f})"
        elif _rel_err(claimed_t60_s, t60_log10_trap) <= 0.02:
            extra = " (detected log10-instead-of-ln trap in Eyring formula; 2.3026x error)"
        issues.append(
            f"Reverberation time T_60 mismatch ({recommended_model}): claimed {claimed_t60_s:.4f} s "
            f"vs exact {t60_ref:.4f} s{extra}."
        )

    l_tot_db: Optional[float] = None
    if source_levels_db:
        vals = [float(x) for x in source_levels_db]
        l_tot_db = 10.0 * math.log10(sum(10.0 ** (x / 10.0) for x in vals))
        if claimed_l_tot_db is not None and abs(claimed_l_tot_db - l_tot_db) > 0.25:
            arith_mean = sum(vals) / len(vals)
            lin_sum = sum(vals)
            extra = ""
            if abs(claimed_l_tot_db - arith_mean) <= 0.3:
                extra = " (detected arithmetic-mean-of-dB trap)"
            elif abs(claimed_l_tot_db - lin_sum) <= 0.5:
                extra = " (detected linear-sum-of-dB trap)"
            issues.append(
                f"Combined sound level L_tot mismatch: claimed {claimed_l_tot_db:.2f} dB vs exact {l_tot_db:.2f} dB{extra}."
            )

    lp_db: Optional[float] = None
    if sound_power_lw_db is not None and distance_r is not None:
        if distance_r <= 0.0 or directivity_q <= 0.0:
            issues.append("Distance r and directivity factor Q must be strictly positive.")
        else:
            offset_us = 10.3202 if u == "US" else 0.0
            lp_db = sound_power_lw_db + 10.0 * math.log10(directivity_q / (4.0 * math.pi * (distance_r ** 2))) + offset_us
            if claimed_lp_db is not None and abs(claimed_lp_db - lp_db) > 0.35:
                issues.append(f"Free-field SPL L_p mismatch: claimed {claimed_lp_db:.2f} dB vs exact {lp_db:.2f} dB.")

    return {
        "guard": "room_acoustics_t60_spl",
        "passed": len(issues) == 0,
        "recommended_model": recommended_model,
        "t60_sabine_s": round(t60_sabine, 6),
        "t60_eyring_s": round(t60_eyring, 6),
        "l_tot_db": round(l_tot_db, 6) if l_tot_db is not None else None,
        "lp_db": round(lp_db, 6) if lp_db is not None else None,
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Guard 2: Composite Partition Sound Transmission Loss (TL_comp)
# ---------------------------------------------------------------------------

def verify_composite_transmission_loss(
    elements: Sequence[Tuple[float, float]],
    *,
    claimed_tl_comp_db: Optional[float] = None,
    abs_tol_db: float = 0.25,
) -> Dict[str, Any]:
    """
    Verify composite wall/partition sound transmission loss:
      TL_comp = -10 * log10(sum(S_i * 10^(-TL_i / 10)) / sum(S_i))
    Each element is (area_m2, tl_db).
    """
    issues: List[str] = []
    if not elements:
        return {
            "guard": "composite_transmission_loss",
            "passed": False,
            "issues": ["At least one partition element (area, TL_dB) is required."],
        }
    s_tot = 0.0
    s_tau_tot = 0.0
    s_tl_lin = 0.0
    for idx, (area, tl) in enumerate(elements):
        if area <= 0.0 or tl < 0.0:
            return {
                "guard": "composite_transmission_loss",
                "passed": False,
                "issues": [f"Element {idx + 1} has invalid area ({area}) or TL ({tl})."],
            }
        tau_i = 10.0 ** (-tl / 10.0)
        s_tot += area
        s_tau_tot += area * tau_i
        s_tl_lin += area * tl

    tau_comp = s_tau_tot / s_tot
    tl_comp = -10.0 * math.log10(tau_comp)
    tl_arith_trap = s_tl_lin / s_tot

    if claimed_tl_comp_db is not None and abs(claimed_tl_comp_db - tl_comp) > abs_tol_db:
        extra = ""
        if abs(claimed_tl_comp_db - tl_arith_trap) <= 0.5:
            extra = " (detected catastrophic area-weighted arithmetic-mean-of-dB trap)"
        issues.append(
            f"Composite TL mismatch: claimed {claimed_tl_comp_db:.2f} dB vs exact {tl_comp:.2f} dB{extra}."
        )

    return {
        "guard": "composite_transmission_loss",
        "passed": len(issues) == 0,
        "total_area": round(s_tot, 6),
        "tau_comp": tau_comp,
        "tl_comp_db": round(tl_comp, 6),
        "tl_arith_trap_db": round(tl_arith_trap, 6),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Guard 3: LEFM Mode-I K_I, Critical Crack a_c, & Analytical Paris' Law Life
# ---------------------------------------------------------------------------

def verify_lefm_paris_crack_growth(
    a0_mm: float,
    Y: float,
    k_ic_mpa_sqrtm: float,
    sigma_max_mpa: float,
    sigma_min_mpa: float,
    paris_C: float,
    paris_m: float,
    *,
    claimed_ki0_mpa_sqrtm: Optional[float] = None,
    claimed_ac_mm: Optional[float] = None,
    claimed_nf_cycles: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify LEFM Mode-I K_I0, critical crack length a_c, and analytical Paris' Law
    fatigue life N_f (constant Y, handling both m != 2 and m == 2 log special case).
    """
    issues: List[str] = []
    if a0_mm <= 0.0 or Y <= 0.0 or k_ic_mpa_sqrtm <= 0.0 or sigma_max_mpa <= 0.0 or paris_C <= 0.0 or paris_m <= 0.0:
        return {
            "guard": "lefm_paris_crack_growth",
            "passed": False,
            "issues": ["Invalid non-positive crack length, Y, K_Ic, sigma_max, C, or m."],
        }
    delta_sigma = sigma_max_mpa - max(0.0, sigma_min_mpa)
    if delta_sigma <= 0.0:
        return {
            "guard": "lefm_paris_crack_growth",
            "passed": False,
            "issues": ["Effective tensile stress range delta_sigma must be positive."],
        }

    a0_m = a0_mm / 1000.0
    ki0 = Y * sigma_max_mpa * math.sqrt(math.pi * a0_m)
    ac_m = (1.0 / math.pi) * ((k_ic_mpa_sqrtm / (Y * sigma_max_mpa)) ** 2)
    ac_mm = ac_m * 1000.0

    if a0_m >= ac_m:
        return {
            "guard": "lefm_paris_crack_growth",
            "passed": False,
            "ki0_mpa_sqrtm": round(ki0, 6),
            "ac_mm": round(ac_mm, 6),
            "nf_cycles": 0.0,
            "issues": [f"Immediate brittle fracture: initial crack a0={a0_mm:.3f} mm >= a_c={ac_mm:.3f} mm."],
        }

    if abs(paris_m - 2.0) < 1e-9:
        nf = math.log(ac_m / a0_m) / (paris_C * (Y ** 2) * (delta_sigma ** 2) * math.pi)
    else:
        exp_p = 1.0 - 0.5 * paris_m
        nf = ((ac_m ** exp_p) - (a0_m ** exp_p)) / (paris_C * exp_p * ((Y * delta_sigma * math.sqrt(math.pi)) ** paris_m))

    ki0_mm_trap = Y * sigma_max_mpa * math.sqrt(math.pi * a0_mm)
    nf_no_sqrtpi_trap = nf * (math.pi ** (0.5 * paris_m))

    if claimed_ki0_mpa_sqrtm is not None and _rel_err(claimed_ki0_mpa_sqrtm, ki0) > rel_tol:
        extra = ""
        if _rel_err(claimed_ki0_mpa_sqrtm, ki0_mm_trap) <= 0.02:
            extra = " (detected mm-instead-of-meters trap in sqrt(pi*a); 31.62x error)"
        issues.append(f"Initial K_I0 mismatch: claimed {claimed_ki0_mpa_sqrtm:.4f} vs exact {ki0:.4f} MPa*sqrt(m){extra}.")

    if claimed_ac_mm is not None and _rel_err(claimed_ac_mm, ac_mm) > rel_tol:
        issues.append(f"Critical crack length a_c mismatch: claimed {claimed_ac_mm:.4f} mm vs exact {ac_mm:.4f} mm.")

    if claimed_nf_cycles is not None:
        if claimed_nf_cycles <= 0.0:
            issues.append(
                f"Non-physical fatigue life N_f={claimed_nf_cycles:.2f} <= 0 (likely sign flip in 1 - m/2); exact={nf:.2f}."
            )
        elif _rel_err(claimed_nf_cycles, nf) > rel_tol:
            extra = ""
            if _rel_err(claimed_nf_cycles, nf_no_sqrtpi_trap) <= 0.02:
                extra = " (detected missing sqrt(pi) in Paris denominator)"
            issues.append(f"Paris fatigue life N_f mismatch: claimed {claimed_nf_cycles:.2f} vs exact {nf:.2f} cycles{extra}.")

    return {
        "guard": "lefm_paris_crack_growth",
        "passed": len(issues) == 0,
        "ki0_mpa_sqrtm": round(ki0, 6),
        "ac_mm": round(ac_mm, 6),
        "nf_cycles": round(nf, 4),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Guard 4: High-Cycle Fatigue (Goodman/Soderberg/Gerber/Langer) & Miner's Rule
# ---------------------------------------------------------------------------

def verify_fatigue_mean_stress_and_miner(
    s_ut_mpa: float,
    s_y_mpa: float,
    s_e_mpa: float,
    sigma_max_mpa: float,
    sigma_min_mpa: float,
    *,
    miner_blocks: Optional[Sequence[Tuple[float, float]]] = None,
    miner_limit: float = 1.0,
    claimed_goodman_nf: Optional[float] = None,
    claimed_soderberg_nf: Optional[float] = None,
    claimed_gerber_nf: Optional[float] = None,
    claimed_langer_ny: Optional[float] = None,
    claimed_miner_d: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify Modified Goodman, Soderberg, Gerber, Langer static yield safety factors,
    and Palmgren-Miner linear cumulative damage D = sum(n_i / N_i) <= miner_limit.
    """
    issues: List[str] = []
    if s_ut_mpa <= 0.0 or s_y_mpa <= 0.0 or s_e_mpa <= 0.0 or sigma_max_mpa < sigma_min_mpa:
        return {
            "guard": "fatigue_mean_stress_miner",
            "passed": False,
            "issues": ["Invalid material strengths or stress bounds (require sigma_max >= sigma_min)."],
        }

    sigma_m = 0.5 * (sigma_max_mpa + sigma_min_mpa)
    sigma_a = 0.5 * (sigma_max_mpa - sigma_min_mpa)
    delta_sigma = sigma_max_mpa - sigma_min_mpa

    # Tensile mean stress standard formulas
    sm_pos = max(0.0, sigma_m)
    goodman_nf = 1.0 / ((sigma_a / s_e_mpa) + (sm_pos / s_ut_mpa))
    soderberg_nf = 1.0 / ((sigma_a / s_e_mpa) + (sm_pos / s_y_mpa))

    if sm_pos <= 1e-12:
        gerber_nf = s_e_mpa / max(sigma_a, 1e-12)
    else:
        A = (sm_pos / s_ut_mpa) ** 2
        B = sigma_a / s_e_mpa
        gerber_nf = (-B + math.sqrt(B * B + 4.0 * A)) / (2.0 * A)

    langer_ny = s_y_mpa / max(sigma_a + abs(sigma_m), 1e-12)

    # Trap references
    goodman_range_trap = 1.0 / ((delta_sigma / s_e_mpa) + (sm_pos / s_ut_mpa))

    if claimed_goodman_nf is not None and _rel_err(claimed_goodman_nf, goodman_nf) > rel_tol:
        extra = ""
        if _rel_err(claimed_goodman_nf, goodman_range_trap) <= 0.02:
            extra = " (detected stress-range delta_sigma used instead of amplitude sigma_a)"
        elif _rel_err(claimed_goodman_nf, soderberg_nf) <= 0.015:
            extra = " (detected S_y swapped for S_ut — computed Soderberg instead of Goodman)"
        issues.append(f"Modified Goodman n_f mismatch: claimed {claimed_goodman_nf:.4f} vs exact {goodman_nf:.4f}{extra}.")

    if claimed_soderberg_nf is not None and _rel_err(claimed_soderberg_nf, soderberg_nf) > rel_tol:
        issues.append(f"Soderberg n_f mismatch: claimed {claimed_soderberg_nf:.4f} vs exact {soderberg_nf:.4f}.")

    if claimed_gerber_nf is not None and _rel_err(claimed_gerber_nf, gerber_nf) > rel_tol:
        issues.append(f"Gerber n_f mismatch: claimed {claimed_gerber_nf:.4f} vs exact {gerber_nf:.4f}.")

    if claimed_langer_ny is not None and _rel_err(claimed_langer_ny, langer_ny) > rel_tol:
        issues.append(f"Langer yield n_y mismatch: claimed {claimed_langer_ny:.4f} vs exact {langer_ny:.4f}.")

    miner_d: Optional[float] = None
    miner_safe: Optional[bool] = None
    if miner_blocks is not None:
        d_acc = 0.0
        for idx, (n_i, N_i) in enumerate(miner_blocks):
            if n_i < 0.0 or N_i <= 0.0:
                return {
                    "guard": "fatigue_mean_stress_miner",
                    "passed": False,
                    "issues": [f"Miner block {idx + 1} has invalid cycles (n={n_i}, N={N_i})."],
                }
            d_acc += n_i / N_i
        miner_d = d_acc
        miner_safe = miner_d <= miner_limit
        if not miner_safe:
            issues.append(f"Palmgren-Miner cumulative damage FAIL: D={miner_d:.4f} > limit {miner_limit:.2f}.")
        if claimed_miner_d is not None and _rel_err(claimed_miner_d, miner_d) > rel_tol:
            issues.append(f"Miner damage D mismatch: claimed {claimed_miner_d:.4f} vs exact {miner_d:.4f}.")

    return {
        "guard": "fatigue_mean_stress_miner",
        "passed": len(issues) == 0,
        "sigma_m_mpa": round(sigma_m, 6),
        "sigma_a_mpa": round(sigma_a, 6),
        "goodman_nf": round(goodman_nf, 6),
        "soderberg_nf": round(soderberg_nf, 6),
        "gerber_nf": round(gerber_nf, 6),
        "langer_ny": round(langer_ny, 6),
        "miner_d": round(miner_d, 6) if miner_d is not None else None,
        "miner_safe": miner_safe,
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Guard 5 & 6: Bae (Nov 2026, arXiv:2611.06372) Inverted-U Compute & Verifier Race
# ---------------------------------------------------------------------------

def optimize_inverted_u_compute_budget(
    pass_rates: Sequence[float],
    avg_budget_u: float,
    *,
    max_lbs_for_hgm: float = 0.50,
    bisect_iters: int = 120,
) -> Dict[str, Any]:
    """
    Solve the exact unconstrained inverted-U optimal static allocation (arXiv:2611.06372):
      r_i = -ln(1 - p_i), k*(r_i) = max(0, ln(r_i / lam) / r_i), sum k*(r_i) = u * N.
    Compares OPT vs Uniform vs Harder-Gets-More (k_i proportional to 1 - p_i) and flags
    when Left-Branch Share (LBS) exceeds threshold or HGM underperforms Uniform.
    """
    if not pass_rates or avg_budget_u <= 0.0:
        return {
            "guard": "inverted_u_compute_budget",
            "passed": False,
            "issues": ["Require non-empty pass_rates and avg_budget_u > 0."],
        }
    ps = [float(p) for p in pass_rates]
    if any(p <= 0.0 or p >= 1.0 for p in ps):
        return {
            "guard": "inverted_u_compute_budget",
            "passed": False,
            "issues": ["All pass rates p_i must lie strictly in (0, 1)."],
        }

    N = len(ps)
    S = avg_budget_u * N
    rs = [-math.log(1.0 - p) for p in ps]
    r_max = max(rs)

    def _sum_k(lam: float) -> float:
        return sum(max(0.0, math.log(r / lam) / r) if r > lam else 0.0 for r in rs)

    lo = 1e-18
    hi = r_max
    for _ in range(bisect_iters):
        mid = 0.5 * (lo + hi)
        if _sum_k(mid) > S:
            lo = mid
        else:
            hi = mid
    lam = 0.5 * (lo + hi)

    k_opt = [max(0.0, math.log(r / lam) / r) if r > lam else 0.0 for r in rs]
    r_star = math.e * lam
    lbs = sum(1 for r in rs if r < r_star) / N

    def _expected_solved(ks: Sequence[float]) -> float:
        return sum(1.0 - math.exp(-r * k) for r, k in zip(rs, ks))

    k_uni = [avg_budget_u] * N
    w_hgm = [1.0 - p for p in ps]
    w_sum = sum(w_hgm)
    k_hgm = [S * w / w_sum for w in w_hgm]

    exp_opt = _expected_solved(k_opt)
    exp_uni = _expected_solved(k_uni)
    exp_hgm = _expected_solved(k_hgm)

    issues: List[str] = []
    hgm_harmful = exp_hgm < exp_uni
    if lbs > max_lbs_for_hgm:
        issues.append(
            f"High Left-Branch Share LBS={lbs:.2%} > {max_lbs_for_hgm:.0%}: "
            "monotone Harder-Gets-More (HGM) allocation is misdirected; drop hopeless inputs (r <= lambda)."
        )
    if hgm_harmful:
        issues.append(
            f"HGM underperforms Uniform ({exp_hgm:.4f} < {exp_uni:.4f}, delta={exp_hgm - exp_uni:+.4f}); "
            f"OPT achieves {exp_opt:.4f}."
        )

    return {
        "guard": "inverted_u_compute_budget",
        "passed": len(issues) == 0,
        "lambda": round(lam, 8),
        "r_star": round(r_star, 6),
        "left_branch_share": round(lbs, 6),
        "k_opt": [round(k, 4) for k in k_opt],
        "expected_solved_opt": round(exp_opt, 6),
        "expected_solved_uni": round(exp_uni, 6),
        "expected_solved_hgm": round(exp_hgm, 6),
        "hgm_harmful": hgm_harmful,
        "issues": issues,
    }


def gate_verifier_exit_race(
    pass_rate_p: float,
    attempts_k: int,
    false_accept_rate: float,
    false_reject_rate: float = 0.0,
    *,
    max_exit_fa_share: float = 0.25,
) -> Dict[str, Any]:
    """
    Operationalize arXiv:2611.06372 Appendix E.7 imperfect-verifier exit race:
      q_T = p*(1 - FR), q_F = (1 - p)*FA, q = q_T + q_F,
      exit_FA_share = q_F / (q_T + q_F).
    Gates out verifier-terminated scaling when false acceptances dominate exits.
    """
    if not (0.0 < pass_rate_p < 1.0) or attempts_k <= 0 or not (0.0 <= false_accept_rate < 1.0) or not (0.0 <= false_reject_rate < 1.0):
        return {
            "guard": "verifier_exit_race",
            "passed": False,
            "issues": ["Invalid p, k, FA, or FR parameters."],
        }

    q_t = pass_rate_p * (1.0 - false_reject_rate)
    q_f = (1.0 - pass_rate_p) * false_accept_rate
    q = q_t + q_f
    if q <= 0.0:
        return {
            "guard": "verifier_exit_race",
            "passed": False,
            "issues": ["Zero total exit probability q = q_T + q_F."],
        }

    p_true_k = (q_t / q) * (1.0 - (1.0 - q) ** attempts_k)
    p_false_k = (q_f / q) * (1.0 - (1.0 - q) ** attempts_k)
    exit_fa_share = q_f / q

    issues: List[str] = []
    if exit_fa_share > max_exit_fa_share:
        issues.append(
            f"Verifier false-acceptance collapse: exit_FA_share={exit_fa_share:.2%} > max {max_exit_fa_share:.0%} "
            f"(FA={false_accept_rate:.2%}, FR={false_reject_rate:.2%}, p={pass_rate_p:.2%}); disable early exit."
        )

    return {
        "guard": "verifier_exit_race",
        "passed": len(issues) == 0,
        "p_true_exit_k": round(p_true_k, 6),
        "p_false_exit_k": round(p_false_k, 6),
        "exit_fa_share": round(exit_fa_share, 6),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Unified Wave 160 Dispatcher
# ---------------------------------------------------------------------------

def run_wave160_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch any subset of Wave 160 guards declared in `payload`."""
    results: Dict[str, Any] = {}
    if "room_acoustics" in payload:
        results["room_acoustics"] = verify_room_acoustics_t60_and_spl(**payload["room_acoustics"])
    if "composite_tl" in payload:
        results["composite_tl"] = verify_composite_transmission_loss(**payload["composite_tl"])
    if "lefm_paris" in payload:
        results["lefm_paris"] = verify_lefm_paris_crack_growth(**payload["lefm_paris"])
    if "fatigue_miner" in payload:
        results["fatigue_miner"] = verify_fatigue_mean_stress_and_miner(**payload["fatigue_miner"])
    if "inverted_u" in payload:
        results["inverted_u"] = optimize_inverted_u_compute_budget(**payload["inverted_u"])
    if "verifier_race" in payload:
        results["verifier_race"] = gate_verifier_exit_race(**payload["verifier_race"])

    all_passed = all(r.get("passed", False) for r in results.values()) if results else True
    return {
        "wave": "160",
        "version": "v10.147",
        "all_passed": all_passed,
        "guards_run": list(results.keys()),
        "results": results,
    }


# ---------------------------------------------------------------------------
# 12 Deterministic Unit Selftests
# ---------------------------------------------------------------------------

def run_selftests() -> Tuple[int, int]:
    tests: List[Tuple[str, bool]] = []

    # T1: Acoustics BM1 — Conference room Eyring T_60 + 3 HVAC diffusers PASS
    r1 = verify_room_acoustics_t60_and_spl(
        volume_m3=300.0, surface_area_m2=270.0, alpha_bar=0.35,
        source_levels_db=[42.0, 45.0, 45.0],
        claimed_t60_s=0.4153, claimed_l_tot_db=48.98,
    )
    tests.append((
        "T1_acoustics_bm1_eyring_and_db_pass",
        r1["passed"] and abs(r1["t60_eyring_s"] - 0.415265) < 0.001 and abs(r1["l_tot_db"] - 48.9815) < 0.01,
    ))

    # T2: Acoustics BM1 Traps — Sabine on alpha_bar=0.35 (+23.08%), log10-in-Eyring (2.3026x), linear dB sum
    r2_sab = verify_room_acoustics_t60_and_spl(
        volume_m3=300.0, surface_area_m2=270.0, alpha_bar=0.35, claimed_t60_s=0.5111,
    )
    r2_log = verify_room_acoustics_t60_and_spl(
        volume_m3=300.0, surface_area_m2=270.0, alpha_bar=0.35,
        source_levels_db=[42.0, 45.0, 45.0],
        claimed_t60_s=0.9562, claimed_l_tot_db=132.0,
    )
    tests.append((
        "T2_acoustics_sabine_log10_db_traps",
        (not r2_sab["passed"]) and any("Sabine-on-absorptive-room" in s for s in r2_sab["issues"])
        and (not r2_log["passed"]) and any("log10-instead-of-ln" in s for s in r2_log["issues"])
        and any("linear-sum-of-dB" in s for s in r2_log["issues"]),
    ))

    # T3: Acoustics BM2 — Composite wall TL PASS (34.88 dB) vs arithmetic-mean trap (47.50 dB)
    r3_ok = verify_composite_transmission_loss([(18.0, 50.0), (2.0, 25.0)], claimed_tl_comp_db=34.88)
    r3_trap = verify_composite_transmission_loss([(18.0, 50.0), (2.0, 25.0)], claimed_tl_comp_db=47.50)
    tests.append((
        "T3_acoustics_bm2_composite_tl_vs_arith_trap",
        r3_ok["passed"] and abs(r3_ok["tl_comp_db"] - 34.878124) < 0.01
        and (not r3_trap["passed"]) and any("arithmetic-mean-of-dB" in s for s in r3_trap["issues"]),
    ))

    # T4: Fracture BM1 — Edge crack LEFM & Paris' Law PASS (K_I0=17.7557, a_c=22.8379 mm, N_f=50311)
    r4 = verify_lefm_paris_crack_growth(
        a0_mm=2.0, Y=1.12, k_ic_mpa_sqrtm=60.0, sigma_max_mpa=200.0, sigma_min_mpa=0.0,
        paris_C=1.0e-11, paris_m=3.0,
        claimed_ki0_mpa_sqrtm=17.7557, claimed_ac_mm=22.8379, claimed_nf_cycles=50311.0,
    )
    tests.append((
        "T4_fracture_bm1_lefm_paris_pass",
        r4["passed"] and abs(r4["ac_mm"] - 22.837922) < 0.01 and abs(r4["nf_cycles"] - 50311.0) < 2.0,
    ))

    # T5: Fracture BM1 Traps — mm-instead-of-m (31.62x K_I), negative N_f sign flip, missing sqrt(pi)
    r5_mm = verify_lefm_paris_crack_growth(
        a0_mm=2.0, Y=1.12, k_ic_mpa_sqrtm=60.0, sigma_max_mpa=200.0, sigma_min_mpa=0.0,
        paris_C=1.0e-11, paris_m=3.0, claimed_ki0_mpa_sqrtm=561.48, claimed_nf_cycles=-50311.0,
    )
    r5_pi = verify_lefm_paris_crack_growth(
        a0_mm=2.0, Y=1.12, k_ic_mpa_sqrtm=60.0, sigma_max_mpa=200.0, sigma_min_mpa=0.0,
        paris_C=1.0e-11, paris_m=3.0, claimed_nf_cycles=280148.14,
    )
    tests.append((
        "T5_fracture_mm_sign_sqrtpi_traps",
        (not r5_mm["passed"]) and any("mm-instead-of-meters" in s for s in r5_mm["issues"])
        and any("Non-physical fatigue life" in s for s in r5_mm["issues"])
        and (not r5_pi["passed"]) and any("missing sqrt(pi)" in s for s in r5_pi["issues"]),
    ))

    # T6: Fracture m == 2 log special case sanity check
    r6 = verify_lefm_paris_crack_growth(
        a0_mm=2.0, Y=1.12, k_ic_mpa_sqrtm=60.0, sigma_max_mpa=200.0, sigma_min_mpa=0.0,
        paris_C=1.0e-11, paris_m=2.0, claimed_nf_cycles=1544906.29,
    )
    tests.append((
        "T6_fracture_paris_m2_log_case_pass",
        r6["passed"] and abs(r6["nf_cycles"] - 1544906.29) < 10.0,
    ))

    # T7: Fatigue BM2 — AISI 4340 Goodman/Soderberg/Gerber/Langer PASS + Miner D=1.10 FAIL
    r7_ok = verify_fatigue_mean_stress_and_miner(
        s_ut_mpa=900.0, s_y_mpa=750.0, s_e_mpa=350.0, sigma_max_mpa=320.0, sigma_min_mpa=80.0,
        claimed_goodman_nf=1.7697, claimed_soderberg_nf=1.6406,
        claimed_gerber_nf=2.2120, claimed_langer_ny=2.3438,
    )
    r7_miner = verify_fatigue_mean_stress_and_miner(
        s_ut_mpa=900.0, s_y_mpa=750.0, s_e_mpa=350.0, sigma_max_mpa=320.0, sigma_min_mpa=80.0,
        miner_blocks=[(2e5, 1e6), (1.5e5, 5e5), (6e4, 1e5)],
    )
    tests.append((
        "T7_fatigue_bm2_criteria_pass_and_miner_fail",
        r7_ok["passed"] and (not r7_miner["passed"]) and (not r7_miner["miner_safe"])
        and abs(r7_miner["miner_d"] - 1.10) < 1e-6,
    ))

    # T8: Fatigue BM2 Traps — delta_sigma-as-sigma_a (-37.76%) & S_ut/S_y swap (-7.29%)
    r8_rng = verify_fatigue_mean_stress_and_miner(
        s_ut_mpa=900.0, s_y_mpa=750.0, s_e_mpa=350.0, sigma_max_mpa=320.0, sigma_min_mpa=80.0,
        claimed_goodman_nf=1.1014,
    )
    r8_swp = verify_fatigue_mean_stress_and_miner(
        s_ut_mpa=900.0, s_y_mpa=750.0, s_e_mpa=350.0, sigma_max_mpa=320.0, sigma_min_mpa=80.0,
        claimed_goodman_nf=1.6406,
    )
    tests.append((
        "T8_fatigue_range_and_sut_sy_swap_traps",
        (not r8_rng["passed"]) and any("delta_sigma" in s for s in r8_rng["issues"])
        and (not r8_swp["passed"]) and any("Soderberg instead of Goodman" in s for s in r8_swp["issues"]),
    ))

    # T9: Inverted-U Compute PASS — Heterogeneous workload (LBS=40%, OPT=2.9852 > UNI=2.7004)
    r9 = optimize_inverted_u_compute_budget([0.005, 0.020, 0.100, 0.300, 0.800], avg_budget_u=8.0)
    tests.append((
        "T9_inverted_u_heterogeneous_pass",
        r9["passed"] and abs(r9["left_branch_share"] - 0.40) < 1e-6
        and abs(r9["expected_solved_opt"] - 2.985211) < 0.002 and r9["k_opt"][0] == 0.0,
    ))

    # T10: Inverted-U FAIL/Trap 1 — Hard workload HGM trap (LBS=80%, HGM < UNI)
    r10 = optimize_inverted_u_compute_budget([0.005, 0.010, 0.020, 0.050, 0.150], avg_budget_u=6.0)
    tests.append((
        "T10_inverted_u_hard_hgm_trap_caught",
        (not r10["passed"]) and r10["hgm_harmful"]
        and abs(r10["left_branch_share"] - 0.80) < 1e-6
        and abs(r10["expected_solved_opt"] - 1.461345) < 0.002,
    ))

    # T11: Verifier Exit Race PASS (FA=0%) vs FAIL/Trap 2 (FA=5% > p=2% -> 71.01% false exit collapse)
    r11_ok = gate_verifier_exit_race(pass_rate_p=0.02, attempts_k=16, false_accept_rate=0.0, false_reject_rate=0.0)
    r11_trap = gate_verifier_exit_race(pass_rate_p=0.02, attempts_k=16, false_accept_rate=0.05, false_reject_rate=0.0)
    tests.append((
        "T11_verifier_exit_race_fa_collapse_caught",
        r11_ok["passed"] and (not r11_trap["passed"]) and abs(r11_trap["exit_fa_share"] - 0.710145) < 0.002,
    ))

    # T12: Unified Wave 160 dispatcher E2E
    r12 = run_wave160_guards({
        "composite_tl": {"elements": [(18.0, 50.0), (2.0, 25.0)], "claimed_tl_comp_db": 34.88},
        "lefm_paris": {
            "a0_mm": 2.0, "Y": 1.12, "k_ic_mpa_sqrtm": 60.0,
            "sigma_max_mpa": 200.0, "sigma_min_mpa": 0.0, "paris_C": 1.0e-11, "paris_m": 3.0,
        },
        "verifier_race": {"pass_rate_p": 0.02, "attempts_k": 16, "false_accept_rate": 0.0},
    })
    tests.append((
        "T12_wave160_dispatcher_e2e",
        r12["all_passed"] and len(r12["guards_run"]) == 3,
    ))

    passed = sum(1 for _, ok in tests if ok)
    for name, ok in tests:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    print(f"Wave 160 (v10.147) selftests: {passed}/{len(tests)} PASS")
    return passed, len(tests)


if __name__ == "__main__":
    p, total = run_selftests()
    if p != total:
        raise SystemExit(1)
