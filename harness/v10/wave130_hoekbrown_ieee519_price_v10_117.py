"""APEX-HERMES v10.117 (Wave 130) — Deterministic Physical & Test-Time Scaling Guards.

Strictly non-Kaggle grounded guards:
1. Generalized Hoek-Brown Failure Criterion (Hoek, Carranza-Torres & Corkum 2002;
   Hoek & Diederichs 2006; Hoek & Brown 2019) — rock mass strength, modulus, and
   application-specific equivalent Mohr-Coulomb (tunnel vs slope).
2. IEEE Std 519-2022 Harmonic Control & Capacitor Bank Parallel Resonance /
   Detuned Reactor Sizing (TDD vs THD_I, Table 2 bands, h_r, V_cap = V_sys/(1-p)).
3. PRICE: Pareto Frontier of LLM Test-Time Compute (Wang, Zhu & Hu, arXiv:2612.23018,
   Oct 2026) — Entropic-risk rollout cap (Lemma 9(iii)) & look-ahead stopping +
   Boltzmann voting (Eqs. 1-2, 23, 26).

Pure Python stdlib only. Zero external dependencies.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


def _hoek_brown_constants(
    m_i: float, gsi: float, D: float
) -> Tuple[float, float, float]:
    m_b = m_i * math.exp((gsi - 100.0) / (28.0 - 14.0 * D))
    s = math.exp((gsi - 100.0) / (9.0 - 3.0 * D))
    a = 0.5 + (1.0 / 6.0) * (math.exp(-gsi / 15.0) - math.exp(-20.0 / 3.0))
    return m_b, s, a


def guard_hoek_brown_rockmass_2002_2018(
    sigma_ci_MPa: float,
    m_i: float,
    gsi: float,
    D: float,
    E_i_MPa: Optional[float] = None,
    sigma_3_MPa: float = 0.0,
    claimed_sigma_c_MPa: Optional[float] = None,
    claimed_E_rm_MPa: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Generalized Hoek-Brown (2002/2018) & Hoek-Diederichs (2006) Rock Mass Guard.

    Catches silent LLM traps:
      - Setting D=0 on a blasted rock slope (D=0.7 -> +157% sigma_c, +186% E_rm)
      - Omitting exp(-20/3) in `a` (breaks intact rock boundary GSI=100)
      - Confusing intact sigma_ci with rock mass sigma_c = sigma_ci * s^a.
    """
    if sigma_ci_MPa <= 0.0 or m_i <= 0.0 or not (0.0 <= gsi <= 100.0) or not (0.0 <= D <= 1.0):
        raise ValueError("Invalid Hoek-Brown rock mass parameters.")

    m_b, s, a = _hoek_brown_constants(m_i, gsi, D)
    sigma_c = sigma_ci_MPa * (s ** a)
    sigma_t = -(s * sigma_ci_MPa) / m_b

    # Hoek & Diederichs (2006) Eq. 4 (or simplified Eq. 2 when E_i is None)
    if E_i_MPa is not None:
        E_rm = E_i_MPa * (0.02 + (1.0 - D / 2.0) / (1.0 + math.exp((60.0 + 15.0 * D - gsi) / 11.0)))
    else:
        E_rm = 100000.0 * ((1.0 - D / 2.0) / (1.0 + math.exp((75.0 + 25.0 * D - gsi) / 11.0)))

    inner = m_b * (sigma_3_MPa / sigma_ci_MPa) + s
    sigma_1 = sigma_3_MPa + sigma_ci_MPa * (max(inner, 0.0) ** a)

    flags: List[str] = []
    if sigma_3_MPa < 0.0:
        flags.append("TENSION_CUTOFF_REQUIRED_HB2018")

    claim_match = True
    if claimed_sigma_c_MPa is not None:
        if abs(claimed_sigma_c_MPa - sigma_c) / max(sigma_c, 1e-12) > rel_tol:
            claim_match = False
            _, s0, a0 = _hoek_brown_constants(m_i, gsi, 0.0)
            sigma_c_d0 = sigma_ci_MPa * (s0 ** a0)
            if D > 0.0 and abs(claimed_sigma_c_MPa - sigma_c_d0) / max(sigma_c_d0, 1e-12) <= 0.02:
                flags.append("TRAP_DISTURBANCE_FACTOR_D0_USED_INSTEAD_OF_BLASTED_D")
            elif abs(claimed_sigma_c_MPa - sigma_ci_MPa) / sigma_ci_MPa <= 0.02:
                flags.append("TRAP_INTACT_SIGMA_CI_CONFUSED_WITH_ROCKMASS_SIGMA_C")
            else:
                flags.append(
                    f"CLAIMED_SIGMA_C_MISMATCH: claimed={claimed_sigma_c_MPa:.4f} vs exact={sigma_c:.4f}"
                )

    if claimed_E_rm_MPa is not None:
        if abs(claimed_E_rm_MPa - E_rm) / max(E_rm, 1e-12) > rel_tol:
            claim_match = False
            flags.append(f"CLAIMED_E_RM_MISMATCH: claimed={claimed_E_rm_MPa:.2f} vs exact={E_rm:.2f}")

    return {
        "pass": len(flags) == 0,
        "m_b": m_b,
        "s": s,
        "a": a,
        "sigma_c_MPa": sigma_c,
        "sigma_t_MPa": sigma_t,
        "E_rm_MPa": E_rm,
        "sigma_1_MPa": sigma_1,
        "claim_match": claim_match,
        "flags": flags,
    }


def guard_hoek_brown_mohr_coulomb_equiv(
    sigma_ci_MPa: float,
    m_i: float,
    gsi: float,
    D: float,
    application: str,
    gamma_MN_m3: float = 0.027,
    H_m: float = 100.0,
    claimed_phi_deg: Optional[float] = None,
    claimed_c_MPa: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Hoek et al. (2002) Equivalent Mohr-Coulomb (phi', c') & sigma_3max' Guard.

    application in {"tunnel", "slope", "general"}.
    Catches the severe silent trap of using general sigma_3max' = sigma_ci/4 on a slope
    (inflates c' by +216% and drops phi' by -14 deg).
    """
    if application not in ("tunnel", "slope", "general"):
        raise ValueError("application must be 'tunnel', 'slope', or 'general'.")
    if sigma_ci_MPa <= 0.0 or gamma_MN_m3 <= 0.0 or H_m <= 0.0:
        raise ValueError("Invalid Mohr-Coulomb equivalence inputs.")

    m_b, s, a = _hoek_brown_constants(m_i, gsi, D)
    sigma_cm = sigma_ci_MPa * (
        (m_b + 4.0 * s - a * (m_b - 8.0 * s)) * ((m_b / 4.0 + s) ** (a - 1.0))
    ) / (2.0 * (1.0 + a) * (2.0 + a))

    def _fit_mc(sigma_3max: float) -> Tuple[float, float]:
        s3n = sigma_3max / sigma_ci_MPa
        base = (s + m_b * s3n) ** (a - 1.0)
        num_phi = 6.0 * a * m_b * base
        den_phi = 2.0 * (1.0 + a) * (2.0 + a) + num_phi
        phi_deg = math.degrees(math.asin(num_phi / den_phi))
        c_num = sigma_ci_MPa * ((1.0 + 2.0 * a) * s + (1.0 - a) * m_b * s3n) * base
        c_den = (1.0 + a) * (2.0 + a) * math.sqrt(
            1.0 + (6.0 * a * m_b * base) / ((1.0 + a) * (2.0 + a))
        )
        return phi_deg, c_num / c_den

    if application == "tunnel":
        sigma_3max = sigma_cm * 0.47 * ((sigma_cm / (gamma_MN_m3 * H_m)) ** (-0.94))
    elif application == "slope":
        sigma_3max = sigma_cm * 0.72 * ((sigma_cm / (gamma_MN_m3 * H_m)) ** (-0.91))
    else:
        sigma_3max = sigma_ci_MPa / 4.0

    phi_deg, c_MPa = _fit_mc(sigma_3max)
    phi_gen, c_gen = _fit_mc(sigma_ci_MPa / 4.0)

    flags: List[str] = []
    claim_match = True
    if claimed_c_MPa is not None:
        if abs(claimed_c_MPa - c_MPa) / max(c_MPa, 1e-12) > rel_tol:
            claim_match = False
            if application != "general" and abs(claimed_c_MPa - c_gen) / max(c_gen, 1e-12) <= 0.03:
                flags.append("TRAP_GENERAL_SIGMA3MAX_USED_FOR_SLOPE_OR_TUNNEL")
            else:
                flags.append(f"CLAIMED_C_MISMATCH: claimed={claimed_c_MPa:.4f} vs exact={c_MPa:.4f}")
    if claimed_phi_deg is not None:
        if abs(claimed_phi_deg - phi_deg) > max(0.5, rel_tol * phi_deg):
            claim_match = False
            if application != "general" and abs(claimed_phi_deg - phi_gen) <= 0.6:
                if "TRAP_GENERAL_SIGMA3MAX_USED_FOR_SLOPE_OR_TUNNEL" not in flags:
                    flags.append("TRAP_GENERAL_SIGMA3MAX_USED_FOR_SLOPE_OR_TUNNEL")
            else:
                flags.append(f"CLAIMED_PHI_MISMATCH: claimed={claimed_phi_deg:.2f} vs exact={phi_deg:.2f}")

    return {
        "pass": len(flags) == 0,
        "sigma_cm_MPa": sigma_cm,
        "sigma_3max_MPa": sigma_3max,
        "sigma_3n": sigma_3max / sigma_ci_MPa,
        "phi_deg": phi_deg,
        "c_MPa": c_MPa,
        "claim_match": claim_match,
        "flags": flags,
    }


# IEEE 519-2022 Table 2 (120 V through 69 kV):
# (max_ratio_exclusive, b_2_11, b_11_17, b_17_23, b_23_35, b_35_50, tdd_limit)
_IEEE519_TABLE2: Tuple[Tuple[float, float, float, float, float, float, float], ...] = (
    (20.0, 4.0, 2.0, 1.5, 0.6, 0.3, 5.0),
    (50.0, 7.0, 3.5, 2.5, 1.0, 0.5, 8.0),
    (100.0, 10.0, 4.5, 4.0, 1.5, 0.7, 12.0),
    (1000.0, 12.0, 5.5, 5.0, 2.0, 1.0, 15.0),
    (float("inf"), 15.0, 7.0, 6.0, 2.5, 1.4, 20.0),
)


def guard_ieee519_2022_tdd_vs_thd(
    I_sc_A: float,
    I_L_A: float,
    I_1_A: float,
    harmonics_A: Dict[int, float],
    is_generation_facility: bool = False,
    claimed_tdd_pct: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """IEEE Std 519-2022 Table 2 Current Distortion (TDD vs THD_I) Compliance Guard.

    Enforces:
      - TDD = sqrt(sum_{h>=2} I_h^2) / I_L * 100% (max demand load current, NOT I_1)
      - 2022 even-harmonic rule: h <= 6 limited to 50% of Table 2 band; h > 6 at 100%
      - Generation facilities pinned to I_sc/I_L < 20 row
      - Catches silent LLM trap of comparing partial-load THD_I against TDD limits.
    """
    if min(I_sc_A, I_L_A, I_1_A) <= 0.0:
        raise ValueError("Currents must be strictly positive.")

    ratio = 1.0 if is_generation_facility else (I_sc_A / I_L_A)
    row = next(r for r in _IEEE519_TABLE2 if ratio < r[0])
    _, b2_11, b11_17, b17_23, b23_35, b35_50, tdd_limit = row

    I_h_rss = math.sqrt(sum(val * val for h, val in harmonics_A.items() if h >= 2))
    tdd_pct = 100.0 * I_h_rss / I_L_A
    thd_i_pct = 100.0 * I_h_rss / I_1_A

    flags: List[str] = []
    if tdd_pct > tdd_limit:
        flags.append(f"TDD_EXCEEDS_IEEE519_LIMIT: {tdd_pct:.2f}% > {tdd_limit:.2f}%")

    for h, i_h in harmonics_A.items():
        if h < 2 or h > 50:
            continue
        if h < 11:
            lim = b2_11
        elif h < 17:
            lim = b11_17
        elif h < 23:
            lim = b17_23
        elif h < 35:
            lim = b23_35
        else:
            lim = b35_50
        # IEEE 519-2022 footnote a: even harmonics <= 6 limited to 50%
        if h % 2 == 0 and h <= 6:
            lim *= 0.5
        pct = 100.0 * abs(i_h) / I_L_A
        if pct > lim:
            flags.append(f"HARMONIC_H{h}_EXCEEDS_LIMIT: {pct:.2f}% > {lim:.2f}%")

    claim_match = True
    if claimed_tdd_pct is not None:
        if abs(claimed_tdd_pct - tdd_pct) / max(tdd_pct, 1e-12) > rel_tol:
            claim_match = False
            if abs(claimed_tdd_pct - thd_i_pct) / max(thd_i_pct, 1e-12) <= 0.02:
                flags.append("TRAP_THD_I_USED_INSTEAD_OF_TDD_AT_PARTIAL_LOAD")
            else:
                flags.append(
                    f"CLAIMED_TDD_MISMATCH: claimed={claimed_tdd_pct:.2f}% vs exact={tdd_pct:.2f}%"
                )

    return {
        "pass": len(flags) == 0,
        "I_sc_over_I_L": I_sc_A / I_L_A,
        "tdd_limit_pct": tdd_limit,
        "tdd_pct": tdd_pct,
        "thd_i_pct": thd_i_pct,
        "I_h_rss_A": I_h_rss,
        "claim_match": claim_match,
        "flags": flags,
    }


def guard_capacitor_resonance_detuned_ieee519(
    V_sys_V: float,
    f1_Hz: float,
    S_sc_kVA: float,
    Q_c_kvar: float,
    detune_p: float = 0.0,
    cap_rated_V: Optional[float] = None,
    dangerous_harmonics: Sequence[int] = (5, 7, 11, 13),
    resonance_margin: float = 0.35,
    claimed_h_r: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Capacitor Bank Parallel Resonance & Detuned Reactor Voltage Rise Guard.

    Enforces:
      - Untuned h_r = sqrt(S_sc / Q_c) (catches missing sqrt trap!)
      - Detuned series tuning h_t = 1 / sqrt(p), parallel h_r_det = 1 / sqrt(Q_c/S_sc + p)
      - Continuous capacitor voltage rise V_cap = V_sys / (1 - p) <= cap_rated_V.
    """
    if min(V_sys_V, f1_Hz, S_sc_kVA, Q_c_kvar) <= 0.0 or not (0.0 <= detune_p < 0.5):
        raise ValueError("Invalid capacitor resonance inputs.")

    h_r_untuned = math.sqrt(S_sc_kVA / Q_c_kvar)
    if detune_p > 0.0:
        h_t = 1.0 / math.sqrt(detune_p)
        h_r_eff = 1.0 / math.sqrt((Q_c_kvar / S_sc_kVA) + detune_p)
    else:
        h_t = None
        h_r_eff = h_r_untuned

    V_cap_V = V_sys_V / (1.0 - detune_p)
    flags: List[str] = []

    for h in dangerous_harmonics:
        if abs(h_r_eff - h) <= resonance_margin:
            flags.append(f"PARALLEL_RESONANCE_HAZARD_NEAR_H{h}: h_r={h_r_eff:.2f}")

    if cap_rated_V is not None and V_cap_V > cap_rated_V:
        flags.append(
            f"CAPACITOR_OVERVOLTAGE_UNDERRATED: V_cap={V_cap_V:.2f}V > V_rated={cap_rated_V:.2f}V"
        )

    claim_match = True
    if claimed_h_r is not None:
        if abs(claimed_h_r - h_r_eff) / max(h_r_eff, 1e-12) > rel_tol:
            claim_match = False
            no_sqrt = S_sc_kVA / Q_c_kvar
            if detune_p == 0.0 and abs(claimed_h_r - no_sqrt) / no_sqrt <= 0.02:
                flags.append("TRAP_OMITTED_SQRT_IN_RESONANCE_ORDER")
            else:
                flags.append(
                    f"CLAIMED_H_R_MISMATCH: claimed={claimed_h_r:.2f} vs exact={h_r_eff:.2f}"
                )

    return {
        "pass": len(flags) == 0,
        "h_r_untuned": h_r_untuned,
        "h_r_eff": h_r_eff,
        "f_r_eff_Hz": f1_Hz * h_r_eff,
        "h_t": h_t,
        "V_cap_V": V_cap_V,
        "voltage_rise_pct": 100.0 * (V_cap_V / V_sys_V - 1.0),
        "claim_match": claim_match,
        "flags": flags,
    }


def guard_price_entropic_rollout_cap_2612_23018(
    sample_lengths: Sequence[float],
    n_planned: int,
    gamma: float,
    lam: float,
) -> Dict[str, Any]:
    """PRICE Entropic-Risk Rollout Cap Guard (arXiv:2612.23018, Lemma 9(iii) & Eq. 23).

    Computes empirical single-rollout cost MGF M_hat = mean(exp(gamma * l_i)) and
    rejects n_planned whenever M_hat^n > M_hat + 1/lam (strictly dominated by n = 1).
    Catches heavy-tailed rollout distributions that share the same mean length.
    """
    if not sample_lengths or n_planned < 1 or gamma <= 0.0 or lam <= 0.0:
        raise ValueError("Invalid PRICE entropic rollout cap parameters.")

    M_hat = sum(math.exp(gamma * l) for l in sample_lengths) / len(sample_lengths)
    if M_hat <= 1.0:
        raise ValueError("M_hat must exceed 1.0 for positive rollout lengths.")

    rhs = M_hat + (1.0 / lam)
    n_cap = math.floor(math.log(rhs) / math.log(M_hat))
    lhs = M_hat ** n_planned
    passed = lhs <= rhs
    flags = [] if passed else [f"ROLLOUT_DOMINATED_BY_N1: n={n_planned} > n_cap={n_cap}"]

    return {
        "pass": passed,
        "M_hat": M_hat,
        "mean_length": sum(sample_lengths) / len(sample_lengths),
        "eff_tokens": math.log(M_hat) / gamma,
        "n_cap": n_cap,
        "lhs": lhs,
        "rhs": rhs,
        "flags": flags,
    }


def guard_price_lookahead_stop_and_boltzmann_2612_23018(
    v_star_cur: float,
    v_star_future: Sequence[float],
    L_n: float,
    M_hat: float,
    gamma: float,
    lam: float,
    rollouts: Optional[Sequence[Tuple[float, str]]] = None,
    tau: float = 0.0,
) -> Dict[str, Any]:
    """PRICE Sequential Look-Ahead Stopping & Boltzmann Aggregator (arXiv:2612.23018, Eqs. 1-2, 26).

    Returns pass=True when continuation is Pareto-justified (should_stop=False),
    and pass=False (should_stop=True) when marginal look-ahead value <= exponential
    entropic price lam * exp(gamma * L_n) * (M_hat - 1).
    """
    if not v_star_future or L_n < 0.0 or M_hat <= 1.0 or gamma <= 0.0 or lam <= 0.0 or tau < 0.0:
        raise ValueError("Invalid PRICE look-ahead stopping parameters.")

    gains = [(v - v_star_cur) / (idx + 1) for idx, v in enumerate(v_star_future)]
    best_idx = max(range(len(gains)), key=lambda i: gains[i])
    max_gain = gains[best_idx]
    rhs = lam * math.exp(gamma * L_n) * (M_hat - 1.0)
    should_stop = max_gain <= rhs

    winner: Optional[str] = None
    weights: Dict[str, float] = {}
    if rollouts:
        for phi, ans in rollouts:
            weights[ans] = weights.get(ans, 0.0) + math.exp(tau * phi)
        winner = max(weights.items(), key=lambda kv: kv[1])[0]

    flags = ["PRICE_STOP_TRIGGERED_OVERSPEND_RISK"] if should_stop else []
    return {
        "pass": not should_stop,
        "should_stop": should_stop,
        "max_gain": max_gain,
        "best_j": best_idx + 1,
        "rhs": rhs,
        "boltzmann_winner": winner,
        "boltzmann_weights": weights,
        "flags": flags,
    }


def run_wave130_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified dispatcher for Wave 130 (v10.117) deterministic guards."""
    results: Dict[str, Any] = {}
    if "hoek_brown_rockmass" in payload:
        results["hoek_brown_rockmass"] = guard_hoek_brown_rockmass_2002_2018(
            **payload["hoek_brown_rockmass"]
        )
    if "hoek_brown_mc" in payload:
        results["hoek_brown_mc"] = guard_hoek_brown_mohr_coulomb_equiv(
            **payload["hoek_brown_mc"]
        )
    if "ieee519_tdd" in payload:
        results["ieee519_tdd"] = guard_ieee519_2022_tdd_vs_thd(**payload["ieee519_tdd"])
    if "cap_resonance" in payload:
        results["cap_resonance"] = guard_capacitor_resonance_detuned_ieee519(
            **payload["cap_resonance"]
        )
    if "price_rollout_cap" in payload:
        results["price_rollout_cap"] = guard_price_entropic_rollout_cap_2612_23018(
            **payload["price_rollout_cap"]
        )
    if "price_stop" in payload:
        results["price_stop"] = guard_price_lookahead_stop_and_boltzmann_2612_23018(
            **payload["price_stop"]
        )
    results["all_pass"] = all(v["pass"] for v in results.values())
    return results


def _run_selftests() -> Tuple[int, int]:
    passed = 0
    total = 12

    # 1. Hoek-Brown rock mass PASS (Benchmark 1: Tunnel D=0)
    r1 = guard_hoek_brown_rockmass_2002_2018(
        sigma_ci_MPa=75.0, m_i=17.0, gsi=55.0, D=0.0, E_i_MPa=25000.0,
        sigma_3_MPa=2.0, claimed_sigma_c_MPa=6.0330, claimed_E_rm_MPa=10207.01,
    )
    assert r1["pass"] and abs(r1["sigma_1_MPa"] - 25.2126) < 1e-2, r1
    passed += 1

    # 2. Hoek-Brown rock mass FAIL (Trap: D=0 used on blasted slope D=0.7)
    r2 = guard_hoek_brown_rockmass_2002_2018(
        sigma_ci_MPa=50.0, m_i=10.0, gsi=45.0, D=0.7, E_i_MPa=20000.0,
        claimed_sigma_c_MPa=2.2413,
    )
    assert not r2["pass"] and "TRAP_DISTURBANCE_FACTOR_D0_USED_INSTEAD_OF_BLASTED_D" in r2["flags"], r2
    passed += 1

    # 3. Hoek-Brown M-C equiv PASS (Benchmark 2: Blasted slope D=0.7)
    r3 = guard_hoek_brown_mohr_coulomb_equiv(
        sigma_ci_MPa=50.0, m_i=10.0, gsi=45.0, D=0.7, application="slope",
        gamma_MN_m3=0.027, H_m=100.0, claimed_phi_deg=34.92, claimed_c_MPa=0.4914,
    )
    assert r3["pass"] and abs(r3["phi_deg"] - 34.92) < 0.05 and abs(r3["c_MPa"] - 0.4914) < 1e-3, r3
    passed += 1

    # 4. Hoek-Brown M-C equiv FAIL (Trap: general sigma_3max'=sigma_ci/4 on slope)
    r4 = guard_hoek_brown_mohr_coulomb_equiv(
        sigma_ci_MPa=50.0, m_i=10.0, gsi=45.0, D=0.7, application="slope",
        gamma_MN_m3=0.027, H_m=100.0, claimed_phi_deg=20.84, claimed_c_MPa=1.5535,
    )
    assert not r4["pass"] and "TRAP_GENERAL_SIGMA3MAX_USED_FOR_SLOPE_OR_TUNNEL" in r4["flags"], r4
    passed += 1

    # 5. IEEE 519-2022 TDD PASS (Benchmark 1: 30% load, TDD=5.91% <= 8.0%)
    r5 = guard_ieee519_2022_tdd_vs_thd(
        I_sc_A=18000.0, I_L_A=500.0, I_1_A=150.0,
        harmonics_A={5: 25.0, 7: 14.0, 11: 6.0, 13: 4.0},
        claimed_tdd_pct=5.91,
    )
    assert r5["pass"] and abs(r5["tdd_pct"] - 5.9093) < 0.05, r5
    passed += 1

    # 6. IEEE 519-2022 TDD FAIL (Trap: THD_I=19.70% compared against TDD limit)
    r6 = guard_ieee519_2022_tdd_vs_thd(
        I_sc_A=18000.0, I_L_A=500.0, I_1_A=150.0,
        harmonics_A={5: 25.0, 7: 14.0, 11: 6.0, 13: 4.0},
        claimed_tdd_pct=19.70,
    )
    assert not r6["pass"] and "TRAP_THD_I_USED_INSTEAD_OF_TDD_AT_PARTIAL_LOAD" in r6["flags"], r6
    passed += 1

    # 7. Capacitor detuned reactor PASS (Benchmark 2: 7% reactor + 440V cap)
    r7 = guard_capacitor_resonance_detuned_ieee519(
        V_sys_V=400.0, f1_Hz=50.0, S_sc_kVA=15000.0, Q_c_kvar=600.0,
        detune_p=0.07, cap_rated_V=440.0, claimed_h_r=3.02,
    )
    assert r7["pass"] and abs(r7["V_cap_V"] - 430.11) < 0.05, r7
    passed += 1

    # 8. Capacitor resonance FAIL (Trap: untuned 5th resonance + missing sqrt + 400V cap)
    r8 = guard_capacitor_resonance_detuned_ieee519(
        V_sys_V=400.0, f1_Hz=50.0, S_sc_kVA=15000.0, Q_c_kvar=600.0,
        detune_p=0.0, claimed_h_r=25.0,
    )
    assert (
        not r8["pass"]
        and "PARALLEL_RESONANCE_HAZARD_NEAR_H5: h_r=5.00" in r8["flags"]
        and "TRAP_OMITTED_SQRT_IN_RESONANCE_ORDER" in r8["flags"]
    ), r8
    passed += 1

    gamma = math.log(20.0) / 1024.0

    # 9. PRICE rollout cap PASS (low variance lengths, n_cap=7 >= n=5)
    r9 = guard_price_entropic_rollout_cap_2612_23018(
        sample_lengths=[200.0, 220.0, 210.0, 190.0], n_planned=5, gamma=gamma, lam=0.01
    )
    assert r9["pass"] and r9["n_cap"] == 7, r9
    passed += 1

    # 10. PRICE rollout cap FAIL (Trap: heavy tail with identical mean 205 -> n_cap=4 < 5)
    r10 = guard_price_entropic_rollout_cap_2612_23018(
        sample_lengths=[50.0, 50.0, 50.0, 670.0], n_planned=5, gamma=gamma, lam=0.01
    )
    assert not r10["pass"] and r10["n_cap"] == 4, r10
    passed += 1

    # 11. PRICE look-ahead CONTINUE + Boltzmann PASS (L_n=250, tau=1.5 picks "correct")
    r11 = guard_price_lookahead_stop_and_boltzmann_2612_23018(
        v_star_cur=0.55, v_star_future=[0.56, 0.58, 0.65, 0.66],
        L_n=250.0, M_hat=1.5, gamma=gamma, lam=0.015,
        rollouts=[(0.35, "wrong"), (0.35, "wrong"), (0.95, "correct")], tau=1.5,
    )
    assert r11["pass"] and not r11["should_stop"] and r11["boltzmann_winner"] == "correct", r11
    passed += 1

    # 12. PRICE look-ahead STOP (Trap: L_n=700 spikes exp(gamma*L_n), must stop)
    r12 = guard_price_lookahead_stop_and_boltzmann_2612_23018(
        v_star_cur=0.55, v_star_future=[0.56, 0.58, 0.65, 0.66],
        L_n=700.0, M_hat=1.5, gamma=gamma, lam=0.015,
    )
    assert not r12["pass"] and r12["should_stop"] and r12["best_j"] == 3, r12
    passed += 1

    return passed, total


if __name__ == "__main__":
    p, t = _run_selftests()
    print(f"wave130_hoekbrown_ieee519_price_v10_117 selftest: {p}/{t} PASS")
