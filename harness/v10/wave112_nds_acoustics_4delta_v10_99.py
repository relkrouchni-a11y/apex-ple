"""APEX-HERMES v10.99 (Wave 112) — Deterministic Verification Guards:
1. AWC NDS 2018/2024 (§3.7.1 Column Stability C_P Ylinen & §3.3.3 Beam Lateral Stability C_L / Glulam C_V)
   Dressed vs nominal dimensions, E'_min (never E), c in {0.8, 0.85, 0.9}, slenderness caps <= 50, min(C_L, C_V).
2. Building Acoustics (ISO 12354-3 / ASTM E90 / ASHRAE)
   Composite Wall Transmission Loss (transmittance average, never dB arithmetic mean), Log SPL Addition,
   and Sabine vs Norris-Eyring RT60 (alpha_bar > 0.20 requires Eyring) with 4mV air absorption.
3. The 4/delta Bound (Dantas et al., arXiv:2512.02080v3, June 24, 2026)
   Absorbing Markov Chain Budget/Zone Gate (Eqs. 4, 9) & Exact Binomial/NegBin P99 Timeout Certificate
   (catching Eq. 7 -67.5% discrepancy, mean-timeout premature aborts & defective Jordan-block Theorem 1 Part 3 bug).

Pure Python standard library only (math, typing). Zero external dependencies.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. AWC NDS 2018/2024 §3.7.1 Timber Column Stability (C_P, Ylinen)
# ---------------------------------------------------------------------------

_NDS_C_MATERIAL: Dict[str, float] = {
    "sawn_lumber": 0.80,
    "round_timber": 0.85,
    "glulam": 0.90,
    "scl": 0.90,
}


def verify_nds_timber_column_cp(
    b_actual_in: float,
    d_actual_in: float,
    L_in: float,
    K_e: float,
    Fc_star_psi: float,
    E_min_prime_psi: float,
    material: str = "sawn_lumber",
    claimed_C_P: Optional[float] = None,
    claimed_Fc_prime_psi: Optional[float] = None,
    claimed_P_allow_lb: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Verify AWC NDS §3.7.1 Ylinen C_P, slenderness l_e/d <= 50, dressed dims, E'_min, and material c."""
    errors: List[str] = []
    c = _NDS_C_MATERIAL.get(material)
    if c is None or b_actual_in <= 0 or d_actual_in <= 0 or L_in <= 0 or Fc_star_psi <= 0 or E_min_prime_psi <= 0:
        return {"pass": False, "errors": ["NDS_COL_INVALID_INPUTS"]}

    d_min = min(b_actual_in, d_actual_in)
    slenderness = (K_e * L_in) / d_min
    if slenderness > 50.0 + 1e-9:
        errors.append(f"NDS_COL_SLENDERNESS_EXCEEDED: l_e/d={slenderness:.2f} > 50.0 limit (NDS §3.7.1.4)")

    FcE = (0.822 * E_min_prime_psi) / (slenderness ** 2)
    r = FcE / Fc_star_psi
    term = (1.0 + r) / (2.0 * c)
    C_P = term - math.sqrt(max(0.0, term * term - r / c))
    Fc_prime = Fc_star_psi * C_P
    P_allow = Fc_prime * b_actual_in * d_actual_in

    if claimed_C_P is not None and abs(claimed_C_P - C_P) > max(0.008, tol_rel * C_P):
        errors.append(
            f"NDS_COL_CP_MISMATCH: claimed C_P={claimed_C_P:.4f} vs exact Ylinen {C_P:.4f} "
            f"(check dressed dims, E'_min not E, and c={c} for {material})"
        )
    if claimed_Fc_prime_psi is not None and abs(claimed_Fc_prime_psi - Fc_prime) > tol_rel * Fc_prime:
        errors.append(f"NDS_COL_FC_PRIME_MISMATCH: claimed F'c={claimed_Fc_prime_psi:.2f} vs exact {Fc_prime:.2f} psi")
    if claimed_P_allow_lb is not None and abs(claimed_P_allow_lb - P_allow) > tol_rel * P_allow:
        errors.append(
            f"NDS_COL_PALLOW_MISMATCH: claimed P_allow={claimed_P_allow_lb:.1f} lb vs exact {P_allow:.1f} lb"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "slenderness": round(slenderness, 4),
        "FcE_psi": round(FcE, 2),
        "C_P": round(C_P, 4),
        "Fc_prime_psi": round(Fc_prime, 2),
        "P_allow_lb": round(P_allow, 2),
    }


# ---------------------------------------------------------------------------
# 2. AWC NDS 2018/2024 §3.3.3 Timber Beam Lateral Stability (C_L & Glulam C_V)
# ---------------------------------------------------------------------------

def _nds_conservative_le(lu_in: float, d_in: float, is_cantilever: bool = False) -> float:
    ratio = lu_in / d_in
    if is_cantilever:
        return 1.87 * lu_in if ratio < 7.0 else (1.44 * lu_in + 3.0 * d_in)
    if ratio < 7.0:
        return 2.06 * lu_in
    if ratio <= 14.3:
        return 1.63 * lu_in + 3.0 * d_in
    return 1.84 * lu_in


def verify_nds_timber_beam_cl(
    b_actual_in: float,
    d_actual_in: float,
    lu_in: float,
    Fb_star_psi: float,
    E_min_prime_psi: float,
    is_cantilever: bool = False,
    le_override_in: Optional[float] = None,
    glulam_Cv: Optional[float] = None,
    claimed_R_B: Optional[float] = None,
    claimed_C_L: Optional[float] = None,
    claimed_Fb_prime_psi: Optional[float] = None,
    claimed_M_allow_lb_ft: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Verify AWC NDS §3.3.3 R_B <= 50, F_bE = 1.20*E'_min/R_B^2, C_L (c=0.95), and glulam min(C_L, C_V)."""
    errors: List[str] = []
    if b_actual_in <= 0 or d_actual_in <= 0 or lu_in < 0 or Fb_star_psi <= 0 or E_min_prime_psi <= 0:
        return {"pass": False, "errors": ["NDS_BEAM_INVALID_INPUTS"]}

    le_in = le_override_in if le_override_in is not None else _nds_conservative_le(lu_in, d_actual_in, is_cantilever)
    if d_actual_in <= b_actual_in or le_in <= 0.0:
        R_B = 0.0
        FbE = float("inf")
        C_L = 1.0
    else:
        R_B = math.sqrt((le_in * d_actual_in) / (b_actual_in ** 2))
        if R_B > 50.0 + 1e-9:
            errors.append(f"NDS_BEAM_RB_EXCEEDED: R_B={R_B:.2f} > 50.0 limit (NDS §3.3.3.7)")
        FbE = (1.20 * E_min_prime_psi) / (R_B ** 2)
        r = FbE / Fb_star_psi
        term = (1.0 + r) / 1.9
        C_L = term - math.sqrt(max(0.0, term * term - r / 0.95))

    gov_factor = min(C_L, glulam_Cv) if glulam_Cv is not None else C_L
    Fb_prime = Fb_star_psi * gov_factor
    S_x = (b_actual_in * (d_actual_in ** 2)) / 6.0
    M_allow_lb_ft = (Fb_prime * S_x) / 12.0

    if claimed_R_B is not None and abs(claimed_R_B - R_B) > max(0.2, tol_rel * max(R_B, 1.0)):
        errors.append(f"NDS_BEAM_RB_MISMATCH: claimed R_B={claimed_R_B:.3f} vs exact {R_B:.3f} (check l_e and dressed b,d)")
    if claimed_C_L is not None and abs(claimed_C_L - C_L) > max(0.008, tol_rel * C_L):
        errors.append(f"NDS_BEAM_CL_MISMATCH: claimed C_L={claimed_C_L:.4f} vs exact {C_L:.4f}")
    if claimed_Fb_prime_psi is not None and abs(claimed_Fb_prime_psi - Fb_prime) > tol_rel * Fb_prime:
        errors.append(
            f"NDS_BEAM_FB_PRIME_MISMATCH: claimed F'b={claimed_Fb_prime_psi:.2f} vs exact {Fb_prime:.2f} psi "
            f"(for glulam use min(C_L, C_V), never C_L*C_V)"
        )
    if claimed_M_allow_lb_ft is not None and abs(claimed_M_allow_lb_ft - M_allow_lb_ft) > tol_rel * M_allow_lb_ft:
        errors.append(
            f"NDS_BEAM_MALLOW_MISMATCH: claimed M_allow={claimed_M_allow_lb_ft:.2f} vs exact {M_allow_lb_ft:.2f} lb-ft"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "le_in": round(le_in, 2),
        "R_B": round(R_B, 4),
        "C_L": round(C_L, 4),
        "Fb_prime_psi": round(Fb_prime, 2),
        "M_allow_lb_ft": round(M_allow_lb_ft, 2),
    }


# ---------------------------------------------------------------------------
# 3. Building Acoustics — Composite Wall TL (ISO 12354-3 / ASTM E90) & Log SPL
# ---------------------------------------------------------------------------

def verify_composite_wall_tl_and_spl(
    elements: Sequence[Tuple[float, float]],
    spl_levels_db: Optional[Sequence[float]] = None,
    claimed_TL_comp_db: Optional[float] = None,
    claimed_L_tot_db: Optional[float] = None,
    tol_db: float = 0.25,
) -> Dict[str, Any]:
    """Verify composite TL = -10*log10(sum(S_i*10^(-TL_i/10))/sum(S_i)) and log SPL addition."""
    errors: List[str] = []
    if not elements or sum(s for s, _ in elements) <= 0:
        return {"pass": False, "errors": ["ACOUSTICS_INVALID_ELEMENTS"]}

    S_tot = sum(float(s) for s, _ in elements)
    tau_bar = sum(float(s) * (10.0 ** (-float(tl) / 10.0)) for s, tl in elements) / S_tot
    TL_comp = -10.0 * math.log10(tau_bar)

    L_tot: Optional[float] = None
    if spl_levels_db:
        L_tot = 10.0 * math.log10(sum(10.0 ** (float(l) / 10.0) for l in spl_levels_db))

    if claimed_TL_comp_db is not None and abs(claimed_TL_comp_db - TL_comp) > tol_db:
        errors.append(
            f"ACOUSTICS_TL_COMP_MISMATCH: claimed TL_comp={claimed_TL_comp_db:.2f} dB vs exact "
            f"transmittance-averaged {TL_comp:.2f} dB (do NOT arithmetic-average dB)"
        )
    if claimed_L_tot_db is not None and L_tot is not None and abs(claimed_L_tot_db - L_tot) > tol_db:
        errors.append(
            f"ACOUSTICS_SPL_SUM_MISMATCH: claimed L_tot={claimed_L_tot_db:.2f} dB vs exact "
            f"logarithmic sum {L_tot:.2f} dB (do NOT add dB linearly)"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "tau_bar": tau_bar,
        "TL_comp_db": round(TL_comp, 4),
        "L_tot_db": round(L_tot, 4) if L_tot is not None else None,
    }


# ---------------------------------------------------------------------------
# 4. Building Acoustics — Sabine vs Norris-Eyring RT60 + Air Absorption 4mV
# ---------------------------------------------------------------------------

def verify_sabine_eyring_rt60(
    volume: float,
    total_surface_area: float,
    alpha_bar: float,
    units: str = "SI",
    air_m_np_per_m: float = 0.0,
    claimed_rt60_s: Optional[float] = None,
    claimed_formula_used: Optional[str] = None,
    tol_rel: float = 0.03,
) -> Dict[str, Any]:
    """Verify RT60 requiring Norris-Eyring when alpha_bar > 0.20, plus 4*m*V air absorption."""
    errors: List[str] = []
    if volume <= 0 or total_surface_area <= 0 or not (0.0 < alpha_bar < 1.0):
        return {"pass": False, "errors": ["ACOUSTICS_RT60_INVALID_INPUTS"]}

    k_const = 0.161 if units.upper() == "SI" else 0.049
    air_term = 4.0 * air_m_np_per_m * volume
    A_sab = total_surface_area * alpha_bar + air_term
    A_eyr = -total_surface_area * math.log(1.0 - alpha_bar) + air_term
    T_sab = (k_const * volume) / A_sab
    T_eyr = (k_const * volume) / A_eyr

    requires_eyring = alpha_bar > 0.20
    expected_rt60 = T_eyr if requires_eyring else T_sab

    if claimed_formula_used is not None and requires_eyring and claimed_formula_used.lower() == "sabine":
        over_pct = (T_sab / T_eyr - 1.0) * 100.0
        errors.append(
            f"ACOUSTICS_SABINE_HIGH_ALPHA_VIOLATION: Sabine invalid for alpha_bar={alpha_bar:.2f} > 0.20 "
            f"(overpredicts RT60 by +{over_pct:.1f}% vs Eyring)"
        )
    if claimed_rt60_s is not None and abs(claimed_rt60_s - expected_rt60) > max(0.015, tol_rel * expected_rt60):
        errors.append(
            f"ACOUSTICS_RT60_MISMATCH: claimed RT60={claimed_rt60_s:.4f} s vs required "
            f"{'Eyring' if requires_eyring else 'Sabine'} {expected_rt60:.4f} s (air 4mV={air_term:.3f})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "requires_eyring": requires_eyring,
        "T60_sabine_s": round(T_sab, 4),
        "T60_eyring_s": round(T_eyr, 4),
        "expected_rt60_s": round(expected_rt60, 4),
    }


# ---------------------------------------------------------------------------
# 5 & 6. The 4/delta Bound (arXiv:2512.02080v3) — Budget/Zone & Exact NegBin Tail
# ---------------------------------------------------------------------------

def verify_4delta_stage_budget_guard(
    delta_hat: float,
    m_stages: int = 4,
    empirical_mean: Optional[float] = None,
    budget_iters: Optional[int] = None,
    cf_min_tol: float = 0.95,
    claimed_expected_iters: Optional[float] = None,
    claimed_zone: Optional[str] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Verify Dantas et al. (arXiv:2512.02080v3) Eq. (4) m/delta bound, Eq. (9) C_f stalling & zone classification."""
    errors: List[str] = []
    if not math.isfinite(delta_hat) or delta_hat <= 0.0 or delta_hat > 1.0 or m_stages < 1:
        return {"pass": False, "errors": [f"FOURDELTA_INVALID_DELTA_OR_STAGES: delta={delta_hat}, m={m_stages}"]}

    exp_tau = m_stages / delta_hat
    sigma_tau = math.sqrt(m_stages * (1.0 - delta_hat)) / delta_hat
    if delta_hat < 0.30:
        zone = "MARGINAL"
    elif delta_hat <= 0.60:
        zone = "PRACTICAL"
    else:
        zone = "HIGH_PERFORMANCE"

    C_f: Optional[float] = None
    if empirical_mean is not None and empirical_mean > 0.0:
        C_f = exp_tau / empirical_mean
        if C_f < cf_min_tol:
            errors.append(
                f"FOURDELTA_STALLING_DRIFT: C_f=(m/delta)/mu_emp={C_f:.4f} < {cf_min_tol:.2f} "
                f"(trigger dynamic calibration / context reset)"
            )

    if budget_iters is not None and budget_iters < math.ceil(exp_tau):
        errors.append(
            f"FOURDELTA_UNDERBUDGET: budget_iters={budget_iters} < ceil(m/delta)={math.ceil(exp_tau)} "
            f"(do NOT use discrepant Eq. 7 4/delta - 3)"
        )
    if claimed_expected_iters is not None and abs(claimed_expected_iters - exp_tau) > max(0.05, tol_rel * exp_tau):
        errors.append(
            f"FOURDELTA_MEAN_MISMATCH: claimed E[tau]={claimed_expected_iters:.3f} vs Eq. (4) m/delta={exp_tau:.3f}"
        )
    if claimed_zone is not None and claimed_zone.upper() != zone:
        errors.append(f"FOURDELTA_ZONE_MISMATCH: claimed zone='{claimed_zone}' vs exact '{zone}'")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "expected_iters": round(exp_tau, 4),
        "sigma_iters": round(sigma_tau, 4),
        "zone": zone,
        "C_f": round(C_f, 4) if C_f is not None else None,
    }


def _exact_negbin_survival(k: int, m_stages: int, delta: float) -> float:
    if k < m_stages:
        return 1.0
    if delta >= 1.0:
        return 0.0
    q = 1.0 - delta
    return sum(math.comb(k, j) * (delta ** j) * (q ** (k - j)) for j in range(m_stages))


def verify_4delta_exact_negbin_timeout(
    delta_hat: float,
    epsilon: float = 0.01,
    m_stages: int = 4,
    claimed_k_max: Optional[int] = None,
) -> Dict[str, Any]:
    """Verify exact NegBin/Binomial P(tau > k) <= epsilon timeout (catching mean timeout & Jordan-block bug)."""
    errors: List[str] = []
    if not math.isfinite(delta_hat) or delta_hat <= 0.0 or delta_hat > 1.0 or not (0.0 < epsilon < 1.0) or m_stages < 1:
        return {"pass": False, "errors": ["FOURDELTA_TIMEOUT_INVALID_INPUTS"]}

    if delta_hat >= 1.0:
        k_exact = m_stages
    else:
        k_exact = m_stages
        while _exact_negbin_survival(k_exact, m_stages, delta_hat) > epsilon and k_exact < 50000:
            k_exact += 1

    tail_at_exact = _exact_negbin_survival(k_exact, m_stages, delta_hat)

    if claimed_k_max is not None:
        tail_at_claimed = _exact_negbin_survival(claimed_k_max, m_stages, delta_hat)
        if claimed_k_max < k_exact:
            errors.append(
                f"FOURDELTA_TIMEOUT_UNDERCOVERAGE: claimed k_max={claimed_k_max} has true tail "
                f"P(tau>k)={tail_at_claimed:.4f} > eps={epsilon:.4f} (exact k_max={k_exact}; "
                f"do NOT use naive spectral Jordan-block plug-in or mean 4/delta)"
            )
        elif claimed_k_max != k_exact:
            errors.append(f"FOURDELTA_TIMEOUT_NONMINIMAL: claimed k_max={claimed_k_max} vs exact minimal {k_exact}")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "k_exact": k_exact,
        "tail_at_k_exact": round(tail_at_exact, 6),
    }


# ---------------------------------------------------------------------------
# Repair Hint Builder (wired into serve.py)
# ---------------------------------------------------------------------------

def build_w112_nds_acoustics_4delta_hint(findings: Sequence[Dict[str, Any]]) -> str:
    """Return targeted repair hints for Wave 112 NDS timber, building acoustics, or 4/delta timeout defects."""
    text = " ".join(
        str(f.get("code", "")) + " " + str(f.get("detail", "")) + " " + str(f.get("message", ""))
        for f in (findings or [])
    ).lower()
    hints: List[str] = []
    if any(k in text for k in ("nds_col", "nds_beam", "ylinen", "timber", "glulam")):
        hints.append(
            "AWC NDS §3.7.1 / §3.3.3: Use dressed lumber dimensions (5.5x5.5, 1.5x9.25 in), E'_min (never E), "
            "c=0.8 (sawn)/0.85 (round)/0.9 (glulam), enforce l_e/d<=50 & R_B<=50, and for glulam use min(C_L, C_V)."
        )
    if any(k in text for k in ("acoustics", "tl_comp", "sabine", "eyring", "rt60", "spl")):
        hints.append(
            "Building Acoustics (ISO 12354 / ASTM E90): Average sound power transmittance tau_i=10^(-TL_i/10) (never dB mean), "
            "add SPL logarithmically, and switch from Sabine to Norris-Eyring whenever alpha_bar > 0.20 (including 4mV air absorption)."
        )
    if any(k in text for k in ("fourdelta", "negbin", "stalling", "undercoverage")):
        hints.append(
            "4/delta Bound (arXiv:2512.02080v3): Budget E[tau]=m/delta (not 4/delta-3), monitor C_f>=0.95 & delta>=0.30, "
            "and size P99 timeouts with exact binomial/NegBin tail sum(C(k,j)*delta^j*(1-delta)^(k-j)) <= eps."
        )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# 12-Test Deterministic Self-Test (6 PASS + 6 SABOTAGE CATCHES)
# ---------------------------------------------------------------------------

def run_wave112_selftest() -> Dict[str, Any]:
    """Run 12 deterministic unit tests (6 valid PASS + 6 sabotage FAIL catches)."""
    checks: Dict[str, bool] = {}

    # 1. NDS Column PASS (6x6 DF-L No.1 dressed 5.5x5.5, L=144 in, Fc*=1000, Emin'=580k -> C_P=0.5561, P=16,823.2 lb)
    r1 = verify_nds_timber_column_cp(
        b_actual_in=5.5, d_actual_in=5.5, L_in=144.0, K_e=1.0, Fc_star_psi=1000.0, E_min_prime_psi=580000.0,
        material="sawn_lumber", claimed_C_P=0.5561, claimed_Fc_prime_psi=556.14, claimed_P_allow_lb=16823.24,
    )
    checks["T01_nds_column_cp_pass"] = r1["pass"]

    # 2. NDS Column SABOTAGE (using E=1.6M instead of E'_min=580k -> C_P=0.8602, +54.67% unsafe)
    r2 = verify_nds_timber_column_cp(
        b_actual_in=5.5, d_actual_in=5.5, L_in=144.0, K_e=1.0, Fc_star_psi=1000.0, E_min_prime_psi=580000.0,
        material="sawn_lumber", claimed_C_P=0.8602, claimed_P_allow_lb=26020.7,
    )
    checks["T02_nds_column_E_instead_Emin_sabotage_caught"] = (
        (not r2["pass"])
        and any("NDS_COL_CP_MISMATCH" in e for e in r2["errors"])
        and any("NDS_COL_PALLOW_MISMATCH" in e for e in r2["errors"])
    )

    # 3. NDS Beam PASS (2x10 DF-L No.2 dressed 1.5x9.25, lu=144 in, Fb*=990, Emin'=580k -> R_B=33.004, C_L=0.6003, M=1059.41 lb-ft)
    r3 = verify_nds_timber_beam_cl(
        b_actual_in=1.5, d_actual_in=9.25, lu_in=144.0, Fb_star_psi=990.0, E_min_prime_psi=580000.0,
        claimed_R_B=33.0042, claimed_C_L=0.6003, claimed_Fb_prime_psi=594.32, claimed_M_allow_lb_ft=1059.41,
    )
    checks["T03_nds_beam_cl_pass"] = r3["pass"]

    # 4. NDS Beam SABOTAGE (nominal 2x10 dims -> C_L=0.8403, M=2310.8 lb-ft, +118.12% unsafe)
    r4 = verify_nds_timber_beam_cl(
        b_actual_in=1.5, d_actual_in=9.25, lu_in=144.0, Fb_star_psi=990.0, E_min_prime_psi=580000.0,
        claimed_C_L=0.8403, claimed_M_allow_lb_ft=2310.8,
    )
    checks["T04_nds_beam_nominal_dims_sabotage_caught"] = (
        (not r4["pass"])
        and any("NDS_BEAM_CL_MISMATCH" in e for e in r4["errors"])
        and any("NDS_BEAM_MALLOW_MISMATCH" in e for e in r4["errors"])
    )

    # 5. Composite Wall TL & SPL PASS (AcousPlan facade bay -> TL_comp=35.49 dB; 70+70 dB -> 73.01 dB)
    r5 = verify_composite_wall_tl_and_spl(
        elements=[(6.50, 56.0), (2.52, 32.0), (0.03, 15.0)],
        spl_levels_db=[70.0, 70.0], claimed_TL_comp_db=35.49, claimed_L_tot_db=73.01,
    )
    checks["T05_acoustics_tl_spl_pass"] = r5["pass"]

    # 6. Composite Wall TL & SPL SABOTAGE (dB arithmetic mean 49.18 dB + linear SPL sum 140 dB)
    r6 = verify_composite_wall_tl_and_spl(
        elements=[(6.50, 56.0), (2.52, 32.0), (0.03, 15.0)],
        spl_levels_db=[70.0, 70.0], claimed_TL_comp_db=49.18, claimed_L_tot_db=140.0,
    )
    checks["T06_acoustics_arith_mean_sabotage_caught"] = (
        (not r6["pass"])
        and any("ACOUSTICS_TL_COMP_MISMATCH" in e for e in r6["errors"])
        and any("ACOUSTICS_SPL_SUM_MISMATCH" in e for e in r6["errors"])
    )

    # 7. Norris-Eyring RT60 PASS (V=144 m3, S=180 m2, alpha=0.50 -> Eyring 0.1858 s)
    r7 = verify_sabine_eyring_rt60(
        volume=144.0, total_surface_area=180.0, alpha_bar=0.50, units="SI",
        claimed_rt60_s=0.1858, claimed_formula_used="eyring",
    )
    checks["T07_acoustics_eyring_rt60_pass"] = r7["pass"]

    # 8. Sabine-at-high-alpha SABOTAGE (using Sabine 0.2576 s at alpha=0.50 -> +38.63% overprediction)
    r8 = verify_sabine_eyring_rt60(
        volume=144.0, total_surface_area=180.0, alpha_bar=0.50, units="SI",
        claimed_rt60_s=0.2576, claimed_formula_used="sabine",
    )
    checks["T08_acoustics_sabine_high_alpha_sabotage_caught"] = (
        (not r8["pass"])
        and any("ACOUSTICS_SABINE_HIGH_ALPHA_VIOLATION" in e for e in r8["errors"])
        and any("ACOUSTICS_RT60_MISMATCH" in e for e in r8["errors"])
    )

    # 9. 4/delta Stage Budget PASS (delta=0.5 -> E[tau]=8.0, mu_emp=8.012 -> C_f=0.9985, PRACTICAL)
    r9 = verify_4delta_stage_budget_guard(
        delta_hat=0.50, m_stages=4, empirical_mean=8.012, budget_iters=17,
        claimed_expected_iters=8.0, claimed_zone="PRACTICAL",
    )
    checks["T09_4delta_budget_pass"] = r9["pass"]

    # 10. 4/delta Stage Budget SABOTAGE (discrepant Eq. 7 4/delta-3 = 1.444 at delta=0.9 + stalling C_f=0.909 at delta=0.2)
    r10 = verify_4delta_stage_budget_guard(
        delta_hat=0.20, m_stages=4, empirical_mean=22.0, budget_iters=17,
        claimed_expected_iters=17.0, claimed_zone="PRACTICAL",
    )
    checks["T10_4delta_eq7_stalling_sabotage_caught"] = (
        (not r10["pass"])
        and any("FOURDELTA_STALLING_DRIFT" in e for e in r10["errors"])
        and any("FOURDELTA_UNDERBUDGET" in e for e in r10["errors"])
        and any("FOURDELTA_ZONE_MISMATCH" in e for e in r10["errors"])
    )

    # 11. 4/delta Exact NegBin Timeout PASS (delta=0.5, eps=0.01 -> exact P99 = 17 matching Table 8)
    r11 = verify_4delta_exact_negbin_timeout(delta_hat=0.50, epsilon=0.01, m_stages=4, claimed_k_max=17)
    checks["T11_4delta_exact_p99_pass"] = r11["pass"]

    # 12. 4/delta Jordan-Block Spectral Plug-in SABOTAGE (naive k_spec=10 at delta=0.5 has 17.19% true tail vs 1%)
    r12 = verify_4delta_exact_negbin_timeout(delta_hat=0.50, epsilon=0.01, m_stages=4, claimed_k_max=10)
    checks["T12_4delta_jordan_block_sabotage_caught"] = (
        (not r12["pass"]) and any("FOURDELTA_TIMEOUT_UNDERCOVERAGE" in e for e in r12["errors"])
    )

    passed = sum(1 for v in checks.values() if v)
    return {
        "wave": "Wave112_v10.99",
        "pass": passed == len(checks),
        "passed": passed,
        "total": len(checks),
        "checks": checks,
    }


if __name__ == "__main__":
    import json
    res = run_wave112_selftest()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["pass"] else 1)
