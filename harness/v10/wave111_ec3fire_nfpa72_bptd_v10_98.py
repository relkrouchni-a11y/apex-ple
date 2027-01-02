"""APEX-HERMES v10.98 (Wave 111) — Deterministic Verification Guards:
1. Eurocode 3 (EN 1993-1-2:2005 §4.2.4 Eq. 4.22 & Table 3.1) & AISC DG19 / UL / IBC §722.5.2.2 Eq. 7-17
   Steel Critical Temperature theta_a,cr, 3/4-Sided Heated Perimeter, W/D, Am/V & SFRM Thickness Scaling.
2. NFPA 72 (§10.6.7.2.1 / §10.6.7.2.14) & UL 864 / UL 1971 / NEC Ch. 9 Table 8
   Fire Alarm Secondary Battery Sizing (2019 x1.20 vs 2022/2025 x1.25, 5/15 min) & NAC Voltage Drop.
3. BP-TD (Berti-Equille, arXiv:2611.04805v1, IEEE BigData 2026)
   Truth-Free Decorrelation Weighting & Tempered Mean-Field Variational Inference for Multi-Agent Consensus.

Pure Python standard library only (math, typing). Zero external dependencies.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. Eurocode 3 (EN 1993-1-2:2005 §4.2.4 Eq. 4.22) Critical Steel Temperature
# ---------------------------------------------------------------------------

_EC3_TABLE_3_1: List[Tuple[float, float, float]] = [
    (20.0, 1.00, 1.00),
    (100.0, 1.00, 1.00),
    (200.0, 1.00, 0.90),
    (300.0, 1.00, 0.80),
    (400.0, 1.00, 0.70),
    (500.0, 0.78, 0.60),
    (600.0, 0.47, 0.31),
    (700.0, 0.23, 0.13),
    (800.0, 0.11, 0.09),
]


def _ec3_ky_interp(theta_c: float) -> float:
    if theta_c <= _EC3_TABLE_3_1[0][0]:
        return 1.0
    if theta_c >= _EC3_TABLE_3_1[-1][0]:
        return _EC3_TABLE_3_1[-1][1]
    for i in range(len(_EC3_TABLE_3_1) - 1):
        t0, k0, _ = _EC3_TABLE_3_1[i]
        t1, k1, _ = _EC3_TABLE_3_1[i + 1]
        if t0 <= theta_c <= t1:
            return k0 + (k1 - k0) * ((theta_c - t0) / (t1 - t0))
    return 0.11


def verify_ec3_steel_critical_temp(
    mu_0: float,
    section_class: int = 1,
    instability_governs: bool = False,
    claimed_theta_cr_c: Optional[float] = None,
    tol_abs_c: float = 5.0,
) -> Dict[str, Any]:
    """Verify EN 1993-1-2 §4.2.4 Eq. (4.22) critical steel temperature and applicability guards."""
    errors: List[str] = []
    if mu_0 < 0.013 or mu_0 >= 1.008:
        return {"pass": False, "errors": [f"EC3_MU0_OUT_OF_DOMAIN: mu_0={mu_0:.4f} outside [0.013, 1.008)"]}

    if section_class == 4:
        theta_cr = 350.0
        if claimed_theta_cr_c is not None and abs(claimed_theta_cr_c - 350.0) > tol_abs_c:
            errors.append(
                f"EC3_CLASS4_DEFAULT_VIOLATION: Class 4 section requires default 350.0 C "
                f"(claimed {claimed_theta_cr_c:.2f} C)"
            )
        return {"pass": len(errors) == 0, "errors": errors, "theta_cr_c": 350.0, "ky_at_cr": 1.0}

    arg = (1.0 / (0.9674 * (mu_0 ** 3.833))) - 1.0
    if arg <= 0.0:
        return {"pass": False, "errors": ["EC3_LOG_DOMAIN_ERROR"]}
    theta_eq422 = 39.19 * math.log(arg) + 482.0

    if instability_governs:
        if claimed_theta_cr_c is not None and abs(claimed_theta_cr_c - theta_eq422) <= tol_abs_c:
            errors.append(
                f"EC3_INSTABILITY_EXCLUSION_VIOLATION: Eq. (4.22) ({theta_eq422:.2f} C) is UNSAFE when "
                f"buckling/LTB governs (EN 1993-1-2 §4.2.4(2))"
            )
    elif claimed_theta_cr_c is not None and abs(claimed_theta_cr_c - theta_eq422) > tol_abs_c:
        errors.append(
            f"EC3_THETA_CR_MISMATCH: claimed theta_a,cr={claimed_theta_cr_c:.2f} C vs EN 1993-1-2 Eq. (4.22) "
            f"{theta_eq422:.2f} C at mu_0={mu_0:.4f} (do not hardcode 538 C)"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "theta_cr_c": round(theta_eq422, 2),
        "ky_at_cr": round(_ec3_ky_interp(theta_eq422), 4),
    }


# ---------------------------------------------------------------------------
# 2. AISC Design Guide 19 / UL / IBC §722.5.2.2 Eq. 7-17 SFRM Thickness
# ---------------------------------------------------------------------------

def verify_ul_ibc_sfrm_thickness(
    W1_plf: float,
    d_in: float,
    b_f_in: float,
    t_w_in: float,
    A_in2: float,
    exposure: str,
    W2_over_D2: float,
    h2_in: float,
    member_type: str = "beam",
    claimed_D_in: Optional[float] = None,
    claimed_W1_over_D1: Optional[float] = None,
    claimed_h1_in: Optional[float] = None,
    claimed_h1_ceil_16th_in: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Verify UL / IBC §722.5.2.2 Eq. 7-17 SFRM thickness adjustment, 3/4-sided D, W/D>=0.37, and h1>=3/8 in."""
    errors: List[str] = []
    if member_type != "beam":
        errors.append(f"UL_SFRM_NON_BEAM_MISUSE: Eq. 7-17 applies only to solid-web beams, not '{member_type}'")
    if W1_plf <= 0 or d_in <= 0 or b_f_in <= 0 or A_in2 <= 0 or W2_over_D2 <= 0 or h2_in <= 0:
        return {"pass": False, "errors": ["UL_SFRM_INVALID_INPUTS"]}

    if exposure == "3_sided_contour":
        D_in = 3.0 * b_f_in + 2.0 * d_in - 2.0 * t_w_in
    elif exposure == "4_sided_contour":
        D_in = 4.0 * b_f_in + 2.0 * d_in - 2.0 * t_w_in
    elif exposure == "4_sided_boxed":
        D_in = 2.0 * b_f_in + 2.0 * d_in
    else:
        return {"pass": False, "errors": [f"UL_SFRM_UNKNOWN_EXPOSURE: {exposure}"]}

    W1_over_D1 = W1_plf / D_in
    Am_over_V = D_in / (A_in2 * 0.0254)

    if W1_over_D1 < 0.37 - 1e-9:
        errors.append(f"UL_SFRM_WD_BELOW_MIN: W1/D1={W1_over_D1:.4f} < 0.37 minimum for IBC Eq. 7-17")

    h1_raw = ((W2_over_D2 + 0.60) / (W1_over_D1 + 0.60)) * h2_in
    h1_req = max(0.375, h1_raw)
    h1_ceil_16th = math.ceil(h1_req * 16.0 - 1e-9) / 16.0

    if claimed_D_in is not None and abs(claimed_D_in - D_in) > max(0.25, tol_rel * D_in):
        errors.append(
            f"UL_SFRM_PERIMETER_MISMATCH: claimed D={claimed_D_in:.2f} in vs exact {exposure} D={D_in:.2f} in"
        )
    if claimed_W1_over_D1 is not None and abs(claimed_W1_over_D1 - W1_over_D1) > tol_rel * W1_over_D1:
        errors.append(f"UL_SFRM_WD_MISMATCH: claimed W1/D1={claimed_W1_over_D1:.4f} vs exact {W1_over_D1:.4f}")
    if claimed_h1_in is not None:
        if claimed_h1_in < 0.375 - 1e-9:
            errors.append(f"UL_SFRM_MIN_THICKNESS_VIOLATION: claimed h1={claimed_h1_in:.4f} in < 3/8 in (0.375 in)")
        elif abs(claimed_h1_in - h1_req) > max(0.015, tol_rel * h1_req):
            errors.append(
                f"UL_SFRM_THICKNESS_MISMATCH: claimed h1={claimed_h1_in:.4f} in vs IBC Eq. 7-17 {h1_req:.4f} in "
                f"(check numerator=W2/D2+0.60, denominator=W1/D1+0.60)"
            )
    if claimed_h1_ceil_16th_in is not None and abs(claimed_h1_ceil_16th_in - h1_ceil_16th) > 1e-4:
        errors.append(
            f"UL_SFRM_ROUNDING_MISMATCH: claimed {claimed_h1_ceil_16th_in:.4f} in vs next 1/16 in {h1_ceil_16th:.4f} in"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "D_in": round(D_in, 2),
        "W1_over_D1": round(W1_over_D1, 4),
        "Am_over_V_m_inv": round(Am_over_V, 1),
        "h1_raw_in": round(h1_raw, 4),
        "h1_req_in": round(h1_req, 4),
        "h1_ceil_16th_in": round(h1_ceil_16th, 4),
    }


# ---------------------------------------------------------------------------
# 3. NFPA 72 (§10.6.7.2.1 / §10.6.7.2.14) Secondary Battery Sizing
# ---------------------------------------------------------------------------

_STANDARD_SLA_AH: Tuple[float, ...] = (7.0, 12.0, 18.0, 26.0, 35.0, 40.0, 55.0, 75.0, 100.0)


def verify_nfpa72_battery_sizing(
    I_standby_A: float,
    I_alarm_A: float,
    T_standby_hr: float = 24.0,
    is_evacs_voice: bool = False,
    nfpa72_edition: int = 2022,
    claimed_C_ah: Optional[float] = None,
    claimed_sla_ah: Optional[float] = None,
    tol_rel: float = 0.015,
) -> Dict[str, Any]:
    """Verify NFPA 72 secondary power battery Ah (x1.20 for <=2019, x1.25 for >=2022; 5 min vs 15 min EVACS)."""
    errors: List[str] = []
    if I_standby_A < 0 or I_alarm_A < 0 or T_standby_hr <= 0:
        return {"pass": False, "errors": ["NFPA72_BAT_INVALID_INPUTS"]}

    T_alarm_hr = (15.0 / 60.0) if is_evacs_voice else (5.0 / 60.0)
    aging_factor = 1.25 if nfpa72_edition >= 2022 else 1.20
    raw_ah = I_standby_A * T_standby_hr + I_alarm_A * T_alarm_hr
    req_ah = aging_factor * raw_ah

    sla_ah = next((s for s in _STANDARD_SLA_AH if s >= req_ah - 1e-9), math.ceil(req_ah))

    if claimed_C_ah is not None and abs(claimed_C_ah - req_ah) > max(0.05, tol_rel * req_ah):
        errors.append(
            f"NFPA72_BAT_AH_MISMATCH: claimed C_Ah={claimed_C_ah:.4f} Ah vs exact {req_ah:.4f} Ah "
            f"(edition {nfpa72_edition} aging={aging_factor:.2f}, T_alarm={T_alarm_hr*60:.0f} min)"
        )
    if claimed_sla_ah is not None:
        if claimed_sla_ah < sla_ah - 1e-9:
            errors.append(
                f"NFPA72_BAT_SLA_UNDERSIZED: claimed {claimed_sla_ah:g} Ah < required standard SLA {sla_ah:g} Ah "
                f"(req_ah={req_ah:.4f} Ah)"
            )
        elif abs(claimed_sla_ah - sla_ah) > 1e-9:
            errors.append(f"NFPA72_BAT_SLA_NONMINIMAL: claimed {claimed_sla_ah:g} Ah vs standard {sla_ah:g} Ah")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "aging_factor": aging_factor,
        "T_alarm_min": round(T_alarm_hr * 60.0, 1),
        "raw_ah": round(raw_ah, 4),
        "req_ah": round(req_ah, 4),
        "sla_ah": sla_ah,
    }


# ---------------------------------------------------------------------------
# 4. NFPA 72 / UL 864 / UL 1971 NAC Voltage Drop (NEC Ch. 9 Table 8 Cu 75°C)
# ---------------------------------------------------------------------------

_NEC_T8_CU_75C_OHM_KFT: Dict[Tuple[int, str], float] = {
    (18, "solid"): 7.77,
    (18, "stranded"): 7.95,
    (16, "solid"): 4.89,
    (16, "stranded"): 4.99,
    (14, "solid"): 3.07,
    (14, "stranded"): 3.14,
    (12, "solid"): 1.93,
    (12, "stranded"): 1.98,
}


def verify_nfpa72_nac_voltage_drop(
    I_total_A: float,
    L_one_way_ft: float,
    awg: int,
    stranding: str = "solid",
    V_start_vdc: float = 20.4,
    V_min_vdc: float = 16.0,
    method: str = "lumped",
    n_uniform_devices: int = 1,
    claimed_V_drop: Optional[float] = None,
    claimed_V_end: Optional[float] = None,
    claimed_pass_eol: Optional[bool] = None,
    tol_abs_v: float = 0.05,
) -> Dict[str, Any]:
    """Verify UL 864/1971 NAC voltage drop with 2x round-trip resistance and 20.4 VDC battery-EOD start."""
    errors: List[str] = []
    R_kft = _NEC_T8_CU_75C_OHM_KFT.get((awg, stranding))
    if R_kft is None or I_total_A <= 0 or L_one_way_ft <= 0:
        return {"pass": False, "errors": [f"NFPA72_NAC_INVALID_INPUTS: awg={awg}, stranding={stranding}"]}

    if V_start_vdc > 20.5:
        errors.append(
            f"NFPA72_NAC_EOD_START_VIOLATION: V_start={V_start_vdc:.2f} VDC exceeds UL 864 battery EOD 20.4 VDC "
            f"(do not use nominal 24.0 VDC)"
        )

    R_rt_ohm = 2.0 * L_one_way_ft * (R_kft / 1000.0)
    V_drop_lumped = I_total_A * R_rt_ohm
    if method == "p2p_uniform" and n_uniform_devices >= 1:
        V_drop = V_drop_lumped * ((n_uniform_devices + 1.0) / (2.0 * n_uniform_devices))
    else:
        V_drop = V_drop_lumped

    V_start_ref = min(V_start_vdc, 20.4)
    V_end = V_start_ref - V_drop
    pass_eol = V_end >= V_min_vdc - 1e-9

    if claimed_V_drop is not None and abs(claimed_V_drop - V_drop) > tol_abs_v:
        errors.append(
            f"NFPA72_NAC_VDROP_MISMATCH: claimed V_drop={claimed_V_drop:.4f} V vs exact 2*I*L*R={V_drop:.4f} V "
            f"(check 2x round-trip conductor factor)"
        )
    if claimed_V_end is not None and abs(claimed_V_end - V_end) > tol_abs_v:
        errors.append(
            f"NFPA72_NAC_VEND_MISMATCH: claimed V_end={claimed_V_end:.4f} V vs exact {V_end:.4f} V (from 20.4 VDC EOD)"
        )
    if claimed_pass_eol is not None and bool(claimed_pass_eol) != pass_eol:
        errors.append(
            f"NFPA72_NAC_EOL_VERDICT_MISMATCH: claimed pass={claimed_pass_eol} vs exact {pass_eol} "
            f"(V_end={V_end:.4f} V vs V_min={V_min_vdc:.2f} V)"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "R_rt_ohm": round(R_rt_ohm, 4),
        "V_drop": round(V_drop, 4),
        "V_end": round(V_end, 4),
        "pass_eol": pass_eol,
    }


# ---------------------------------------------------------------------------
# 5 & 6. BP-TD (arXiv:2611.04805v1) — Decorrelation & Tempered Mean-Field VI
# ---------------------------------------------------------------------------

def _digamma(x: float) -> float:
    """Pure-Python stdlib digamma psi(x) for x > 0 (asymptotic series + recurrence shift, <1e-11 err)."""
    res = 0.0
    while x < 8.0:
        res -= 1.0 / x
        x += 1.0
    inv = 1.0 / x
    inv2 = inv * inv
    res += math.log(x) - 0.5 * inv - inv2 * (
        (1.0 / 12.0) - inv2 * ((1.0 / 120.0) - inv2 * ((1.0 / 252.0) - inv2 * (1.0 / 240.0)))
    )
    return res


def _compute_bptd_weights(
    votes_matrix: Sequence[Sequence[int]],
    mode: str = "family",
    families: Optional[Sequence[str]] = None,
    theta: float = 0.70,
) -> List[float]:
    m = len(votes_matrix)
    if mode == "none":
        return [1.0] * m
    if mode == "family" and families is not None and len(families) == m:
        counts: Dict[str, int] = {}
        for f in families:
            counts[f] = counts.get(f, 0) + 1
        return [1.0 / counts[f] for f in families]
    # cooccur mode: truth-free pairwise agreement >= theta
    n = len(votes_matrix[0]) if m > 0 else 0
    weights: List[float] = []
    for a in range(m):
        deg = 0
        for b in range(m):
            if a == b or n == 0:
                continue
            agree = sum(1 for q in range(n) if votes_matrix[a][q] == votes_matrix[b][q]) / n
            if agree >= theta - 1e-12:
                deg += 1
        weights.append(1.0 / (1.0 + deg))
    return weights


def verify_bptd_decorrelation_weights(
    votes_matrix: Sequence[Sequence[int]],
    mode: str = "cooccur",
    families: Optional[Sequence[str]] = None,
    theta: float = 0.70,
    claimed_N_eff: Optional[float] = None,
    claimed_q0_winner: Optional[int] = None,
    tol_abs: float = 0.05,
) -> Dict[str, Any]:
    """Verify BP-TD (arXiv:2611.04805v1 Sec. IV-B) truth-free decorrelation weights w_a, N_eff & T=1 plurality vote."""
    errors: List[str] = []
    m = len(votes_matrix)
    if m < 2 or len(votes_matrix[0]) == 0:
        return {"pass": False, "errors": ["BPTD_INVALID_MATRIX"]}

    weights = _compute_bptd_weights(votes_matrix, mode=mode, families=families, theta=theta)
    N_eff = sum(weights)

    # One-pass (T=1) exact weighted plurality on item 0
    scores: Dict[int, float] = {}
    for a in range(m):
        v = int(votes_matrix[a][0])
        scores[v] = scores.get(v, 0.0) + weights[a]
    q0_winner = max(sorted(scores.keys()), key=lambda k: scores[k])

    if mode == "cooccur" and theta < 0.60 and N_eff <= 2.0 + 1e-9 and m >= 6:
        errors.append(
            f"BPTD_LOW_THETA_COLLAPSE: cooccur theta={theta:.2f} collapsed {m} agents to N_eff={N_eff:.2f} "
            f"(raise theta >= 0.70 when strong independent agents agree on truth)"
        )
    if claimed_N_eff is not None and abs(claimed_N_eff - N_eff) > tol_abs:
        errors.append(
            f"BPTD_NEFF_MISMATCH: claimed N_eff={claimed_N_eff:.2f} vs exact {N_eff:.2f} "
            f"(do not use unweighted w_a=1 on correlated agent blocs)"
        )
    if claimed_q0_winner is not None and int(claimed_q0_winner) != q0_winner:
        errors.append(
            f"BPTD_VOTE_WINNER_MISMATCH: claimed winner={claimed_q0_winner} vs decorrelated winner={q0_winner}"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "weights": [round(w, 4) for w in weights],
        "N_eff": round(N_eff, 4),
        "q0_winner": q0_winner,
    }


def verify_bptd_tempered_vi_consensus(
    votes_matrix: Sequence[Sequence[int]],
    num_options: int = 4,
    mode: str = "family",
    families: Optional[Sequence[str]] = None,
    theta: float = 0.70,
    alpha_0: float = 2.0,
    beta_0: float = 1.0,
    damping: float = 0.7,
    max_iters: int = 100,
    claimed_top_agent_idx: Optional[int] = None,
    claimed_q0_truth: Optional[int] = None,
) -> Dict[str, Any]:
    """Verify BP-TD (arXiv:2611.04805v1 Eqs. 1-3, Alg. 1) tempered mean-field VI consensus & reliability ranking."""
    errors: List[str] = []
    m = len(votes_matrix)
    if m < 2 or num_options < 2 or len(votes_matrix[0]) == 0:
        return {"pass": False, "errors": ["BPTD_VI_INVALID_INPUTS"]}
    n = len(votes_matrix[0])
    weights = _compute_bptd_weights(votes_matrix, mode=mode, families=families, theta=theta)

    # Initialize uniform beliefs
    b: List[List[float]] = [[1.0 / num_options] * num_options for _ in range(n)]
    alpha = [alpha_0] * m
    beta = [beta_0] * m
    log_vm1 = math.log(num_options - 1.0)

    iters = 0
    for it in range(1, max_iters + 1):
        iters = it
        e_log_r = [_digamma(alpha[a]) - _digamma(alpha[a] + beta[a]) for a in range(m)]
        e_log_1mr = [_digamma(beta[a]) - _digamma(alpha[a] + beta[a]) for a in range(m)]

        max_diff = 0.0
        for q in range(n):
            log_p = [0.0] * num_options
            for v in range(num_options):
                acc = 0.0
                for a in range(m):
                    if votes_matrix[a][q] == v:
                        acc += weights[a] * e_log_r[a]
                    else:
                        acc += weights[a] * (e_log_1mr[a] - log_vm1)
                log_p[v] = acc
            mx = max(log_p)
            exps = [math.exp(lp - mx) for lp in log_p]
            z = sum(exps)
            b_new = [e / z for e in exps]
            for v in range(num_options):
                updated = damping * b_new[v] + (1.0 - damping) * b[q][v]
                diff = abs(updated - b[q][v])
                if diff > max_diff:
                    max_diff = diff
                b[q][v] = updated

        for a in range(m):
            s_match = sum(b[q][votes_matrix[a][q]] for q in range(n))
            alpha[a] = alpha_0 + s_match
            beta[a] = beta_0 + (n - s_match)

        if max_diff < 1e-4:
            break

    r_bar = [alpha[a] / (alpha[a] + beta[a]) for a in range(m)]
    top_agent = max(range(m), key=lambda a: r_bar[a])
    q0_truth = max(range(num_options), key=lambda v: b[0][v])

    if claimed_top_agent_idx is not None and int(claimed_top_agent_idx) != top_agent:
        errors.append(
            f"BPTD_VI_RANK_INVERSION: claimed top_agent={claimed_top_agent_idx} vs tempered VI top_agent={top_agent} "
            f"(r_bar={[round(x, 3) for x in r_bar]})"
        )
    if claimed_q0_truth is not None and int(claimed_q0_truth) != q0_truth:
        errors.append(
            f"BPTD_VI_TRUTH_MISMATCH: claimed q0_truth={claimed_q0_truth} vs tempered VI truth={q0_truth}"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "iters": iters,
        "r_bar": [round(x, 4) for x in r_bar],
        "top_agent_idx": top_agent,
        "q0_truth": q0_truth,
    }


# ---------------------------------------------------------------------------
# Repair Hint Builder (wired into serve.py)
# ---------------------------------------------------------------------------

def build_w111_ec3fire_nfpa72_bptd_hint(findings: Sequence[Dict[str, Any]]) -> str:
    """Return targeted repair hints for Wave 111 EC3/UL fire, NFPA 72 battery/NAC, or BP-TD consensus defects."""
    text = " ".join(
        str(f.get("code", "")) + " " + str(f.get("detail", "")) + " " + str(f.get("message", ""))
        for f in (findings or [])
    ).lower()
    hints: List[str] = []
    if any(k in text for k in ("ec3", "sfrm", "theta_cr", "fire", "perimeter")):
        hints.append(
            "EC3 / UL SFRM: Use EN 1993-1-2 Eq. 4.22 theta_a,cr=39.19*ln(1/(0.9674*mu0^3.833)-1)+482 (never hardcode 538 C, "
            "exclude Class 4/buckling); use IBC Eq. 7-17 h1=((W2/D2+0.60)/(W1/D1+0.60))*h2>=3/8 in with 3-sided D for deck beams."
        )
    if any(k in text for k in ("nfpa72", "battery", "nac", "vdrop", "sla")):
        hints.append(
            "NFPA 72: Size batteries with aging x1.25 (2022/2025) or x1.20 (<=2019) and 15 min alarm for EVACS; "
            "compute NAC voltage drop with 2x round-trip conductor length from 20.4 VDC battery EOD (not 24.0 VDC) >= 16.0 VDC."
        )
    if any(k in text for k in ("bptd", "neff", "consensus", "decorrel")):
        hints.append(
            "BP-TD (arXiv:2611.04805v1): Weight correlated agent blocs by w_a=1/|family| or cooccur (theta>=0.70) "
            "inside tempered mean-field VI to prevent weak correlated blocs from inverting reliability rankings."
        )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# 12-Test Deterministic Self-Test (6 PASS + 6 SABOTAGE CATCHES)
# ---------------------------------------------------------------------------

def run_wave111_selftest() -> Dict[str, Any]:
    """Run 12 deterministic unit tests (6 valid PASS + 6 sabotage FAIL catches)."""
    checks: Dict[str, bool] = {}

    # 1. EC3 Critical Temp PASS (mu_0=0.40 -> 619.79 C)
    r1 = verify_ec3_steel_critical_temp(mu_0=0.40, section_class=1, instability_governs=False, claimed_theta_cr_c=619.79)
    checks["T01_ec3_theta_cr_pass"] = r1["pass"]

    # 2. EC3 Critical Temp SABOTAGE (hardcoding 538 C at mu_0=0.80 -> +41.95 C unsafe vs 496.05 C)
    r2 = verify_ec3_steel_critical_temp(mu_0=0.80, section_class=1, instability_governs=False, claimed_theta_cr_c=538.0)
    checks["T02_ec3_fixed_538c_sabotage_caught"] = (not r2["pass"]) and any("EC3_THETA_CR_MISMATCH" in e for e in r2["errors"])

    # 3. UL/IBC SFRM Thickness PASS (W12x26 3-sided: d=12.22, bf=6.49, tw=0.23, A=7.65 -> D=43.45, W/D=0.5984, h1=1.1682 in -> 1-3/16")
    r3 = verify_ul_ibc_sfrm_thickness(
        W1_plf=26.0, d_in=12.22, b_f_in=6.49, t_w_in=0.23, A_in2=7.65, exposure="3_sided_contour",
        W2_over_D2=0.80, h2_in=1.00, claimed_D_in=43.45, claimed_W1_over_D1=0.5984,
        claimed_h1_in=1.1682, claimed_h1_ceil_16th_in=1.1875,
    )
    checks["T03_ul_sfrm_thickness_pass"] = r3["pass"]

    # 4. UL/IBC SFRM SABOTAGE (inverting (W/D+0.60) ratio -> 0.856 in unsafe -26.7% + 4-sided D=49.94 in)
    r4 = verify_ul_ibc_sfrm_thickness(
        W1_plf=26.0, d_in=12.22, b_f_in=6.49, t_w_in=0.23, A_in2=7.65, exposure="3_sided_contour",
        W2_over_D2=0.80, h2_in=1.00, claimed_D_in=49.94, claimed_h1_in=0.8564,
    )
    checks["T04_ul_sfrm_inverted_ratio_sabotage_caught"] = (
        (not r4["pass"])
        and any("UL_SFRM_PERIMETER_MISMATCH" in e for e in r4["errors"])
        and any("UL_SFRM_THICKNESS_MISMATCH" in e for e in r4["errors"])
    )

    # 5. NFPA 72 Battery PASS (2022 edition x1.25: 0.22A standby 24h + 5.64A 5min -> 7.1875 Ah -> 12 Ah SLA)
    r5 = verify_nfpa72_battery_sizing(
        I_standby_A=0.22, I_alarm_A=5.64, T_standby_hr=24.0, is_evacs_voice=False, nfpa72_edition=2022,
        claimed_C_ah=7.1875, claimed_sla_ah=12.0,
    )
    checks["T05_nfpa72_battery_2022_pass"] = r5["pass"]

    # 6. NFPA 72 Battery SABOTAGE (using legacy x1.20 / omitting aging -> 6.90 Ah -> undersized 7 Ah SLA)
    r6 = verify_nfpa72_battery_sizing(
        I_standby_A=0.22, I_alarm_A=5.64, T_standby_hr=24.0, is_evacs_voice=False, nfpa72_edition=2022,
        claimed_C_ah=6.9000, claimed_sla_ah=7.0,
    )
    checks["T06_nfpa72_battery_aging_sabotage_caught"] = (
        (not r6["pass"])
        and any("NFPA72_BAT_AH_MISMATCH" in e for e in r6["errors"])
        and any("NFPA72_BAT_SLA_UNDERSIZED" in e for e in r6["errors"])
    )

    # 7. NFPA 72 NAC Voltage Drop PASS (1.76A, 400 ft 14 AWG solid -> V_drop=4.3226 V, V_end=16.0774 V PASS)
    r7 = verify_nfpa72_nac_voltage_drop(
        I_total_A=1.76, L_one_way_ft=400.0, awg=14, stranding="solid",
        V_start_vdc=20.4, V_min_vdc=16.0, method="lumped",
        claimed_V_drop=4.3226, claimed_V_end=16.0774, claimed_pass_eol=True,
    )
    checks["T07_nfpa72_nac_vdrop_pass"] = r7["pass"]

    # 8. NFPA 72 NAC SABOTAGE (16 AWG 400 ft omitting 2x round-trip -> 3.4426 V & starting at 24.0 VDC -> FALSE PASS)
    r8 = verify_nfpa72_nac_voltage_drop(
        I_total_A=1.76, L_one_way_ft=400.0, awg=16, stranding="solid",
        V_start_vdc=24.0, V_min_vdc=16.0, method="lumped",
        claimed_V_drop=3.4426, claimed_V_end=17.1149, claimed_pass_eol=True,
    )
    checks["T08_nfpa72_nac_2x_eod_sabotage_caught"] = (
        (not r8["pass"])
        and any("NFPA72_NAC_EOD_START_VIOLATION" in e for e in r8["errors"])
        and any("NFPA72_NAC_VDROP_MISMATCH" in e for e in r8["errors"])
        and any("NFPA72_NAC_EOL_VERDICT_MISMATCH" in e for e in r8["errors"])
    )

    # Shared multi-agent vote matrix: 7 correlated wrong agents (vote=1 on all 10 items) vs 5 independent good agents (vote=0 on 9/10 items)
    votes_bloc = [[1] * 10 for _ in range(7)] + [
        [0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
        [0, 0, 0, 0, 0, 0, 0, 0, 1, 0],
        [0, 0, 0, 0, 0, 0, 0, 1, 0, 0],
        [0, 0, 0, 0, 0, 0, 1, 0, 0, 0],
        [0, 0, 0, 0, 0, 1, 0, 0, 0, 0],
    ]
    fams = ["bloc"] * 7 + ["ind1", "ind2", "ind3", "ind4", "ind5"]

    # 9. BP-TD Decorrelation PASS (family mode: N_eff=6.0, q0_winner=0 beats 7-agent correlated bloc)
    r9 = verify_bptd_decorrelation_weights(
        votes_matrix=votes_bloc, mode="family", families=fams,
        claimed_N_eff=6.0, claimed_q0_winner=0,
    )
    checks["T09_bptd_decorrelation_pass"] = r9["pass"]

    # 10. BP-TD Decorrelation SABOTAGE (unweighted MV claiming N_eff=12.0 & wrong-bloc winner=1)
    r10 = verify_bptd_decorrelation_weights(
        votes_matrix=votes_bloc, mode="family", families=fams,
        claimed_N_eff=12.0, claimed_q0_winner=1,
    )
    checks["T10_bptd_unweighted_bloc_sabotage_caught"] = (
        (not r10["pass"])
        and any("BPTD_NEFF_MISMATCH" in e for e in r10["errors"])
        and any("BPTD_VOTE_WINNER_MISMATCH" in e for e in r10["errors"])
    )

    # 11. BP-TD Tempered VI PASS (recovers truth=0 & independent agent top rank despite 7-agent correlated wrong bloc)
    r11 = verify_bptd_tempered_vi_consensus(
        votes_matrix=votes_bloc, num_options=4, mode="family", families=fams,
        claimed_q0_truth=0,
    )
    checks["T11_bptd_tempered_vi_pass"] = r11["pass"] and (r11["top_agent_idx"] >= 7)

    # 12. BP-TD Tempered VI SABOTAGE (untempered DS-VI rank inversion claiming wrong-bloc agent 0 & wrong truth=1)
    r12 = verify_bptd_tempered_vi_consensus(
        votes_matrix=votes_bloc, num_options=4, mode="family", families=fams,
        claimed_top_agent_idx=0, claimed_q0_truth=1,
    )
    checks["T12_bptd_vi_rank_inversion_sabotage_caught"] = (
        (not r12["pass"])
        and any("BPTD_VI_RANK_INVERSION" in e for e in r12["errors"])
        and any("BPTD_VI_TRUTH_MISMATCH" in e for e in r12["errors"])
    )

    passed = sum(1 for v in checks.values() if v)
    return {
        "wave": "Wave111_v10.98",
        "pass": passed == len(checks),
        "passed": passed,
        "total": len(checks),
        "checks": checks,
    }


if __name__ == "__main__":
    import json
    res = run_wave111_selftest()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["pass"] else 1)
