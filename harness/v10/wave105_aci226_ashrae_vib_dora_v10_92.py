"""
APEX-HERMES v10.92 (Wave 105) — Out-of-the-Box Deterministic Guards:
  Axis A: Structural Concrete — ACI 318-19 §22.6 Two-Way Punching Shear & §8.4.4.2 Unbalanced Moment Transfer
          - §22.6.5.2 three-equation v_c with size-effect lambda_s = min(1, sqrt(2/(1+d/10))), alpha_s in {40,30,20}, phi=0.75
          - §8.4.4.2.2/3 & R8.4.4.2.3 eccentric shear stress v_u = V_u/(b_0*d) + gamma_v*M_sc*c_AB/J_c with b_1=c_1+d, b_2=c_2+d
  Axis B: MEP Equipment Vibration Isolation — ASHRAE Applications Ch. 49 SDOF Physics
          - Natural frequency f_n = (1/(2*pi))*sqrt(g/delta_st), damped transmissibility T, amplification guard r <= sqrt(2)
          - High-damping degradation guard in r > sqrt(2), actual loaded deflection, and floor flexibility rule delta_st >= 5*delta_floor
  Axis C: DORA — Every Rollout Counts: Optimal Resource Allocation for Test-Time Scaling (NeurIPS 2025, arXiv:2506.15707)
          - Eqs. 10-13 semantic uniqueness reweighting gamma_i = P_ii + exact largest-remainder budget conservation (blocks REBASE redundancy & overflow)
          - Prop. 1 active-set projected shifted-linear allocation + Eq. 5 joint success probability (blocks negative rollouts & greedy collapse)

100% Python stdlib — zero external dependencies.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence


# ---------------------------------------------------------------------------
# Axis A: ACI 318-19 §22.6 Two-Way Punching Shear & Moment Transfer
# ---------------------------------------------------------------------------

_ALPHA_S_MAP: Dict[str, float] = {
    "interior": 40.0,
    "edge": 30.0,
    "corner": 20.0,
}


def verify_aci318_19_punching_vc(
    c1_in: float,
    c2_in: float,
    d_in: float,
    b0_in: float,
    f_c_psi: float,
    column_location: str = "interior",
    lam: float = 1.0,
    phi: float = 0.75,
    has_min_shear_reinf: bool = False,
    claimed_lambda_s: Optional[float] = None,
    claimed_phi_vc_psi: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """
    Verify ACI 318-19 §22.6.5.2 two-way concrete punching shear capacity phi * v_c:
      v_c = min(4, 2 + 4/beta, 2 + alpha_s * d / b_0) * lambda_s * lambda * min(sqrt(f'_c), 100)
      lambda_s = 1.0 if has_min_shear_reinf else min(1.0, sqrt(2 / (1 + d/10)))
    """
    errors: List[str] = []
    loc = column_location.strip().lower()
    if loc not in _ALPHA_S_MAP:
        raise ValueError(f"column_location must be one of {sorted(_ALPHA_S_MAP)}.")

    alpha_s = _ALPHA_S_MAP[loc]
    beta = max(c1_in, c2_in) / min(c1_in, c2_in)
    lambda_s = 1.0 if has_min_shear_reinf else min(1.0, math.sqrt(2.0 / (1.0 + d_in / 10.0)))
    sqrt_fc = min(100.0, math.sqrt(f_c_psi))

    c_a = 4.0
    c_b = 2.0 + 4.0 / beta
    c_c = 2.0 + (alpha_s * d_in) / b0_in
    coeff = min(c_a, c_b, c_c)

    v_c = coeff * lambda_s * lam * sqrt_fc
    phi_vc = phi * v_c

    if abs(phi - 0.75) > 1e-6:
        errors.append(f"ACI 318-19 Table 21.2.1 requires phi=0.75 for shear, got {phi}")
    if claimed_lambda_s is not None and abs(claimed_lambda_s - lambda_s) > 0.01:
        errors.append(
            f"ACI 318-19 §22.5.5.1.3 size-effect lambda_s mismatch: claimed {claimed_lambda_s:.4f} vs true {lambda_s:.4f} "
            f"(d={d_in:.2f} in > 10 in reduces v_c without min shear reinforcement)"
        )
    if claimed_phi_vc_psi is not None and abs(claimed_phi_vc_psi - phi_vc) > max(1.0, tol_rel * phi_vc):
        errors.append(
            f"Two-way shear capacity phi*v_c mismatch: claimed {claimed_phi_vc_psi:.2f} vs true {phi_vc:.2f} psi "
            f"(lambda_s={lambda_s:.4f}, alpha_s={alpha_s:.0f} for {loc}, coeff={coeff:.3f})"
        )

    return {
        "pass": len(errors) == 0,
        "lambda_s": round(lambda_s, 6),
        "alpha_s": alpha_s,
        "beta": round(beta, 4),
        "coeff": round(coeff, 4),
        "v_c_psi": round(v_c, 4),
        "phi_vc_psi": round(phi_vc, 4),
        "errors": errors,
    }


def verify_aci318_19_punching_moment_transfer(
    c1_in: float,
    c2_in: float,
    d_in: float,
    f_c_psi: float,
    V_u_kips: float,
    M_sc_kip_ft: float,
    lam: float = 1.0,
    phi: float = 0.75,
    has_min_shear_reinf: bool = False,
    claimed_vu_psi: Optional[float] = None,
    claimed_Jc_in4: Optional[float] = None,
    claimed_passes: Optional[bool] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """
    Verify ACI 318-19 §8.4.4.2.2/3 & R8.4.4.2.3 interior rectangular column punching shear with
    unbalanced moment transfer:
      b_1 = c_1 + d, b_2 = c_2 + d, b_0 = 2*(b_1 + b_2), c_AB = b_1 / 2
      gamma_f = 1 / (1 + (2/3)*sqrt(b_1/b_2)), gamma_v = 1 - gamma_f
      J_c = d*b_1^3/6 + b_1*d^3/6 + d*b_2*b_1^2/2
      v_u = V_u*1000/(b_0*d) + gamma_v*(M_sc*12000)*c_AB/J_c <= phi*v_c
    """
    errors: List[str] = []
    b1 = c1_in + d_in
    b2 = c2_in + d_in
    b0 = 2.0 * (b1 + b2)
    c_AB = 0.5 * b1

    gamma_f = 1.0 / (1.0 + (2.0 / 3.0) * math.sqrt(b1 / b2))
    gamma_v = 1.0 - gamma_f
    J_c = (d_in * (b1 ** 3)) / 6.0 + (b1 * (d_in ** 3)) / 6.0 + (d_in * b2 * (b1 ** 2)) / 2.0

    v_direct = (V_u_kips * 1000.0) / (b0 * d_in)
    v_moment = (gamma_v * (M_sc_kip_ft * 12000.0) * c_AB) / J_c
    v_u = v_direct + v_moment

    cap = verify_aci318_19_punching_vc(
        c1_in=c1_in, c2_in=c2_in, d_in=d_in, b0_in=b0, f_c_psi=f_c_psi,
        column_location="interior", lam=lam, phi=phi, has_min_shear_reinf=has_min_shear_reinf,
    )
    phi_vc = cap["phi_vc_psi"]
    dcr = v_u / phi_vc if phi_vc > 0 else float("inf")
    true_passes = v_u <= phi_vc + 1e-6

    if claimed_Jc_in4 is not None and abs(claimed_Jc_in4 - J_c) > max(10.0, tol_rel * J_c):
        errors.append(
            f"Polar property J_c mismatch: claimed {claimed_Jc_in4:.1f} vs true {J_c:.1f} in^4 "
            f"(check b_1=c_1+d={b1:.2f}, b_2=c_2+d={b2:.2f} in)"
        )
    if claimed_vu_psi is not None and abs(claimed_vu_psi - v_u) > max(1.0, tol_rel * v_u):
        errors.append(
            f"Combined punching stress v_u mismatch: claimed {claimed_vu_psi:.2f} vs true {v_u:.2f} psi "
            f"(v_direct={v_direct:.2f} + v_moment={v_moment:.2f} psi; do not omit gamma_v*M_sc*c_AB/J_c)"
        )
    if claimed_passes is not None and bool(claimed_passes) != true_passes:
        errors.append(
            f"Punching shear pass/fail mismatch: claimed_passes={claimed_passes} vs true={true_passes} "
            f"(v_u={v_u:.2f} psi vs phi*v_c={phi_vc:.2f} psi, DCR={dcr:.4f})"
        )

    return {
        "pass": len(errors) == 0,
        "b0_in": round(b0, 4),
        "gamma_v": round(gamma_v, 6),
        "J_c_in4": round(J_c, 2),
        "v_direct_psi": round(v_direct, 4),
        "v_moment_psi": round(v_moment, 4),
        "v_u_psi": round(v_u, 4),
        "phi_vc_psi": phi_vc,
        "dcr": round(dcr, 4),
        "true_passes": true_passes,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Axis B: ASHRAE Applications Ch. 49 SDOF Vibration Isolation
# ---------------------------------------------------------------------------

_G_IN_S2 = 386.088583


def verify_ashrae_sdof_transmissibility(
    f_d_rpm: float,
    delta_st_in: float,
    zeta: float = 0.01,
    min_isolation_eff_pct: float = 80.0,
    claimed_T: Optional[float] = None,
    claimed_isolating: Optional[bool] = None,
    tol_abs: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify ASHRAE Ch. 49 SDOF vibration isolation physics:
      f_n = (1/(2*pi)) * sqrt(g / delta_st) [Hz], r = (f_d_rpm / 60) / f_n
      T = sqrt((1 + (2*zeta*r)^2) / ((1 - r^2)^2 + (2*zeta*r)^2))
      E = (1 - T) * 100% (valid only when r > sqrt(2), i.e., T < 1)
    Catches r <= sqrt(2) amplification zone and high-damping degradation in r > sqrt(2).
    """
    errors: List[str] = []
    if delta_st_in <= 0.0 or f_d_rpm <= 0.0:
        raise ValueError("delta_st_in and f_d_rpm must be strictly positive.")

    f_d_hz = f_d_rpm / 60.0
    f_n_hz = (1.0 / (2.0 * math.pi)) * math.sqrt(_G_IN_S2 / delta_st_in)
    r = f_d_hz / f_n_hz

    num = 1.0 + (2.0 * zeta * r) ** 2
    den = ((1.0 - r * r) ** 2) + (2.0 * zeta * r) ** 2
    T = math.sqrt(num / den) if den > 0 else float("inf")
    eff_pct = (1.0 - T) * 100.0
    is_isolating = (r > math.sqrt(2.0)) and (T < 1.0)

    if not is_isolating:
        errors.append(
            f"ASHRAE Ch. 49 AMPLIFICATION TRAP: r={r:.3f} <= sqrt(2)=1.414 yields T={T:.4f} >= 1.0 "
            f"(amplifies vibration instead of isolating; increase static deflection delta_st={delta_st_in:.3f} in)"
        )
    elif eff_pct < min_isolation_eff_pct - 1e-6:
        errors.append(
            f"Isolation efficiency {eff_pct:.2f}% < target {min_isolation_eff_pct:.1f}% "
            f"(T={T:.4f} at r={r:.3f}, zeta={zeta:.3f}; note high damping degrades isolation when r > sqrt(2))"
        )

    if claimed_T is not None and abs(claimed_T - T) > max(tol_abs, 0.03 * T):
        errors.append(
            f"Transmissibility T mismatch: claimed {claimed_T:.4f} vs true {T:.4f} "
            f"(f_n={f_n_hz:.3f} Hz, r={r:.3f}, zeta={zeta:.3f})"
        )
    if claimed_isolating is not None and bool(claimed_isolating) != is_isolating:
        errors.append(f"Isolation regime mismatch: claimed_isolating={claimed_isolating} vs true={is_isolating}")

    return {
        "pass": len(errors) == 0,
        "f_n_hz": round(f_n_hz, 4),
        "f_n_rpm": round(f_n_hz * 60.0, 2),
        "r": round(r, 4),
        "T": round(T, 5),
        "eff_pct": round(eff_pct, 2),
        "is_isolating": is_isolating,
        "errors": errors,
    }


def verify_ashrae_floor_deflection_and_units(
    delta_rated_in: float,
    load_actual_lb: float,
    load_rated_lb: float,
    delta_floor_in: float,
    min_floor_ratio: float = 5.0,
    claimed_fn_hz: Optional[float] = None,
    claimed_floor_ok: Optional[bool] = None,
    tol_rel: float = 0.03,
) -> Dict[str, Any]:
    """
    Verify actual loaded spring deflection, rpm/Hz consistency in f_n, and ASHRAE Ch. 49
    flexible upper-floor rule: delta_st_actual >= min_floor_ratio * delta_floor_in (5x to 10x).
    """
    errors: List[str] = []
    if load_rated_lb <= 0.0 or load_actual_lb <= 0.0 or delta_rated_in <= 0.0:
        raise ValueError("Loads and rated deflection must be strictly positive.")

    delta_actual = delta_rated_in * (load_actual_lb / load_rated_lb)
    f_n_hz = (1.0 / (2.0 * math.pi)) * math.sqrt(_G_IN_S2 / delta_actual)
    ratio = delta_actual / delta_floor_in if delta_floor_in > 0 else float("inf")
    floor_ok = ratio >= min_floor_ratio - 1e-6

    if not floor_ok:
        errors.append(
            f"ASHRAE Ch. 49 flexible floor violation: actual loaded deflection delta_st={delta_actual:.3f} in "
            f"is only {ratio:.2f}x floor deflection ({delta_floor_in:.3f} in) < required {min_floor_ratio:.1f}x"
        )
    if claimed_fn_hz is not None and abs(claimed_fn_hz - f_n_hz) > max(0.05, tol_rel * f_n_hz):
        errors.append(
            f"Natural frequency f_n (Hz) mismatch: claimed {claimed_fn_hz:.3f} vs true {f_n_hz:.3f} Hz "
            "(check rpm vs Hz factor 60x and actual loaded deflection vs nominal deflection)"
        )
    if claimed_floor_ok is not None and bool(claimed_floor_ok) != floor_ok:
        errors.append(f"Floor flexibility compliance mismatch: claimed={claimed_floor_ok} vs true={floor_ok}")

    return {
        "pass": len(errors) == 0,
        "delta_actual_in": round(delta_actual, 4),
        "f_n_hz": round(f_n_hz, 4),
        "floor_ratio": round(ratio, 3),
        "floor_ok": floor_ok,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Axis C: DORA Test-Time Rollout Allocation (NeurIPS 2025, arXiv:2506.15707)
# ---------------------------------------------------------------------------

def _largest_remainder_int(weights: Sequence[float], total_N: int) -> List[int]:
    """Exact Hamilton / largest-remainder integer rounding preserving sum == total_N."""
    raw = [w * total_N for w in weights]
    floors = [int(math.floor(x)) for x in raw]
    rem = total_N - sum(floors)
    order = sorted(range(len(raw)), key=lambda i: (raw[i] - floors[i], -i), reverse=True)
    for idx in order[:rem]:
        floors[idx] += 1
    return floors


def verify_dora_direction_allocation(
    prm_rewards: Sequence[float],
    embeddings: Sequence[Sequence[float]],
    N_budget: int,
    T_b: float = 1.0,
    T_s: float = 0.05,
    claimed_alloc: Optional[Sequence[int]] = None,
) -> Dict[str, Any]:
    """
    Verify DORA (NeurIPS 2025, arXiv:2506.15707 Eqs. 4 & 10-13) direction-oriented rollout allocation:
      w_i = softmax(R_i / T_b), S_ij = cos(e_i, e_j), gamma_i = softmax_j(S_ij / T_s)_i
      w'_i = (w_i * gamma_i) / sum_j(w_j * gamma_j), B = largest_remainder(N * w')
    Catches REBASE solution-level redundancy bias and naive round() budget overflow.
    """
    errors: List[str] = []
    k = len(prm_rewards)
    if k == 0 or len(embeddings) != k:
        raise ValueError("prm_rewards and embeddings must have identical non-zero length.")

    max_r = max(prm_rewards)
    exps_r = [math.exp((r - max_r) / T_b) for r in prm_rewards]
    sr = sum(exps_r)
    w = [x / sr for x in exps_r]

    norms = [math.sqrt(sum(v * v for v in emb)) for emb in embeddings]
    gammas: List[float] = []
    for i in range(k):
        sims = [
            sum(a * b for a, b in zip(embeddings[i], embeddings[j])) / (norms[i] * norms[j])
            if (norms[i] > 0 and norms[j] > 0) else 0.0
            for j in range(k)
        ]
        ms = max(sims)
        exps_s = [math.exp((s - ms) / T_s) for s in sims]
        gammas.append(exps_s[i] / sum(exps_s))

    unnorm = [wi * gi for wi, gi in zip(w, gammas)]
    su = sum(unnorm)
    w_prime = [u / su for u in unnorm]
    alloc = _largest_remainder_int(w_prime, N_budget)

    if claimed_alloc is not None:
        if sum(claimed_alloc) != N_budget:
            errors.append(
                f"Rollout budget conservation violated: sum(claimed_alloc)={sum(claimed_alloc)} != N={N_budget} "
                "(use largest-remainder rounding, not naive round())"
            )
        if len(claimed_alloc) != k or any(abs(a - b) > 1 for a, b in zip(claimed_alloc, alloc)):
            errors.append(
                f"DORA direction-level allocation mismatch: claimed {list(claimed_alloc)} vs optimal DORA {alloc} "
                "(solution-level REBASE over-allocates redundant duplicate directions)"
            )

    return {
        "pass": len(errors) == 0,
        "gammas": [round(g, 5) for g in gammas],
        "w_prime": [round(wp, 5) for wp in w_prime],
        "alloc": alloc,
        "errors": errors,
    }


def verify_dora_shifted_linear_projection(
    weights: Sequence[float],
    N_budget: int,
    kappa: float,
    true_probs: Optional[Sequence[float]] = None,
    claimed_alloc: Optional[Sequence[float]] = None,
) -> Dict[str, Any]:
    """
    Verify DORA Proposition 1 active-set projected shifted-linear allocation:
      O*(w)_i = (N + |A|*kappa) * (w_i / sum_{j in A} w_j) - kappa  for i in active set A, else 0
    where A drops candidates with negative unclamped allocation, and computes Eq. 5 joint success:
      P(success) = 1 - prod_i (1 - p_i)^(B_i).
    Catches unclamped negative rollouts and overconfident greedy collapse.
    """
    errors: List[str] = []
    k = len(weights)
    if k == 0 or kappa < 0.0:
        raise ValueError("weights must be non-empty and kappa >= 0.")

    sw = sum(weights)
    w_norm = [wi / sw for wi in weights]

    # Active-set projection onto simplex {b_i >= 0, sum b_i = N_budget}
    active = list(range(k))
    cont = [0.0] * k
    while active:
        w_act_sum = sum(w_norm[i] for i in active)
        m = len(active)
        trial = {i: (N_budget + m * kappa) * (w_norm[i] / w_act_sum) - kappa for i in active}
        neg = [i for i, val in trial.items() if val < -1e-12]
        if not neg:
            for i in range(k):
                cont[i] = max(0.0, trial.get(i, 0.0))
            break
        active = [i for i in active if i not in neg]

    int_alloc = _largest_remainder_int([c / N_budget for c in cont], N_budget)

    p_succ_opt = None
    p_succ_claimed = None
    if true_probs is not None:
        fail_opt = 1.0
        for p, b in zip(true_probs, int_alloc):
            fail_opt *= (1.0 - p) ** b
        p_succ_opt = 1.0 - fail_opt

    if claimed_alloc is not None:
        if any(x < -1e-9 for x in claimed_alloc):
            errors.append(
                f"Unclamped shifted-linear NEGATIVE rollout trap: claimed_alloc={list(claimed_alloc)} "
                f"(must project onto active set >= 0 -> {int_alloc})"
            )
        if abs(sum(claimed_alloc) - N_budget) > 1e-6:
            errors.append(f"Budget sum violation: sum(claimed_alloc)={sum(claimed_alloc):.2f} != {N_budget}")
        if true_probs is not None and not any(x < 0 for x in claimed_alloc):
            fail_cl = 1.0
            for p, b in zip(true_probs, claimed_alloc):
                fail_cl *= (1.0 - p) ** b
            p_succ_claimed = 1.0 - fail_cl
            if p_succ_opt is not None and p_succ_opt - p_succ_claimed > 0.15:
                errors.append(
                    f"Overconfident / suboptimal rollout collapse: claimed P(success)={p_succ_claimed:.4f} "
                    f"vs guarded DORA P(success)={p_succ_opt:.4f} (alloc={int_alloc})"
                )

    return {
        "pass": len(errors) == 0,
        "cont_alloc": [round(c, 4) for c in cont],
        "int_alloc": int_alloc,
        "p_succ_opt": round(p_succ_opt, 6) if p_succ_opt is not None else None,
        "p_succ_claimed": round(p_succ_claimed, 6) if p_succ_claimed is not None else None,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Repair Hint Builder & Deterministic Selftest
# ---------------------------------------------------------------------------

def build_w105_aci226_ashrae_vib_dora_hint(findings: Any) -> str:
    """Compact repair hint injected into serve.py post-run gatekeeper prompt."""
    return (
        "W105_ACI226_ASHRAE_VIB_DORA: "
        "(1) ACI 318-19 §22.6.5.2 two-way punching shear requires size-effect lambda_s=min(1,sqrt(2/(1+d/10))) for d>10 in, "
        "exact alpha_s in {40,30,20}, phi=0.75, and §8.4.4.2 eccentric moment transfer v_u=V_u/(b_0*d)+gamma_v*M_sc*c_AB/J_c with b_1=c_1+d, b_2=c_2+d; "
        "(2) ASHRAE Ch. 49 SDOF vibration isolation requires r=f_d/f_n>sqrt(2) (avoid T>=1 amplification), low damping in r>sqrt(2), "
        "actual loaded deflection >=5x floor deflection, and exact rpm/Hz conversion; "
        "(3) DORA (arXiv:2506.15707) reweights by uniqueness gamma_i=P_ii with largest-remainder sum=N and active-set nonnegative shifted-linear projection."
    )


def run_wave105_selftest() -> Dict[str, Any]:
    """Run all 12 deterministic pass + sabotage checks for Wave 105 (v10.92)."""
    checks: Dict[str, bool] = {}

    # 1. ACI 318-19 §22.6.5.2 punching v_c: d=16 in thick slab clean vs omitted lambda_s trap
    r1_ok = verify_aci318_19_punching_vc(
        c1_in=24.0, c2_in=24.0, d_in=16.0, b0_in=160.0, f_c_psi=4000.0,
        column_location="interior", claimed_lambda_s=0.8771, claimed_phi_vc_psi=166.41,
    )
    r1_trap = verify_aci318_19_punching_vc(
        c1_in=24.0, c2_in=24.0, d_in=16.0, b0_in=160.0, f_c_psi=4000.0,
        column_location="interior", claimed_lambda_s=1.0, claimed_phi_vc_psi=189.74,
    )
    checks["aci226_vc_clean"] = r1_ok["pass"]
    checks["aci226_vc_trap_caught"] = not r1_trap["pass"]

    # 2. ACI 318-19 §8.4.4.2 eccentric punching shear: true FAIL (178.19 > 166.41) vs direct-only FALSE PASS
    r2_ok = verify_aci318_19_punching_moment_transfer(
        c1_in=24.0, c2_in=24.0, d_in=16.0, f_c_psi=4000.0,
        V_u_kips=380.0, M_sc_kip_ft=220.0,
        claimed_vu_psi=178.19, claimed_Jc_in4=709973.3, claimed_passes=False,
    )
    r2_trap = verify_aci318_19_punching_moment_transfer(
        c1_in=24.0, c2_in=24.0, d_in=16.0, f_c_psi=4000.0,
        V_u_kips=380.0, M_sc_kip_ft=220.0,
        claimed_vu_psi=148.44, claimed_Jc_in4=163840.0, claimed_passes=True,
    )
    checks["aci226_moment_clean"] = r2_ok["pass"] and (not r2_ok["true_passes"])
    checks["aci226_moment_trap_caught"] = not r2_trap["pass"]

    # 3. ASHRAE Ch. 49 SDOF transmissibility: 1200 rpm on 1-in spring clean vs 600 rpm on 0.15-in pad amplification trap
    r3_ok = verify_ashrae_sdof_transmissibility(
        f_d_rpm=1200.0, delta_st_in=1.0, zeta=0.01, min_isolation_eff_pct=95.0,
        claimed_T=0.0253, claimed_isolating=True,
    )
    r3_trap = verify_ashrae_sdof_transmissibility(
        f_d_rpm=600.0, delta_st_in=0.15, zeta=0.05, min_isolation_eff_pct=80.0,
        claimed_T=0.35, claimed_isolating=True,
    )
    checks["ashrae_sdof_clean"] = r3_ok["pass"] and r3_ok["is_isolating"]
    checks["ashrae_sdof_trap_caught"] = not r3_trap["pass"]

    # 4. ASHRAE Ch. 49 floor deflection & units: clean vs flexible floor + rpm/Hz confusion trap
    r4_ok = verify_ashrae_floor_deflection_and_units(
        delta_rated_in=2.0, load_actual_lb=2000.0, load_rated_lb=2500.0,
        delta_floor_in=0.25, min_floor_ratio=5.0,
        claimed_fn_hz=2.472, claimed_floor_ok=True,
    )
    r4_trap = verify_ashrae_floor_deflection_and_units(
        delta_rated_in=1.0, load_actual_lb=1500.0, load_rated_lb=2500.0,
        delta_floor_in=0.25, min_floor_ratio=5.0,
        claimed_fn_hz=187.6, claimed_floor_ok=True,
    )
    checks["ashrae_floor_clean"] = r4_ok["pass"] and r4_ok["floor_ok"]
    checks["ashrae_floor_trap_caught"] = not r4_trap["pass"]

    # 5. DORA direction allocation (arXiv:2506.15707): 5 identical + 1 unique vs REBASE overflow & redundancy trap
    rewards = [0.70] * 6
    embs = [[1.0, 0.0]] * 5 + [[0.0, 1.0]]
    r5_ok = verify_dora_direction_allocation(
        prm_rewards=rewards, embeddings=embs, N_budget=64, T_b=1.0, T_s=0.05,
        claimed_alloc=[7, 7, 6, 6, 6, 32],
    )
    r5_trap = verify_dora_direction_allocation(
        prm_rewards=rewards, embeddings=embs, N_budget=64, T_b=1.0, T_s=0.05,
        claimed_alloc=[11, 11, 11, 11, 11, 11],
    )
    checks["dora_dir_clean"] = r5_ok["pass"] and sum(r5_ok["alloc"]) == 64
    checks["dora_dir_trap_caught"] = not r5_trap["pass"]

    # 6. DORA shifted-linear active-set projection: clean vs unclamped negative rollout & greedy collapse
    r6_ok = verify_dora_shifted_linear_projection(
        weights=[0.55, 0.30, 0.10, 0.05], N_budget=16, kappa=2.0,
        true_probs=[0.0, 0.25, 0.15, 0.05], claimed_alloc=[11, 5, 0, 0],
    )
    r6_trap = verify_dora_shifted_linear_projection(
        weights=[0.55, 0.30, 0.10, 0.05], N_budget=16, kappa=2.0,
        true_probs=[0.0, 0.25, 0.15, 0.05], claimed_alloc=[11.2, 5.2, 0.4, -0.8],
    )
    checks["dora_proj_clean"] = r6_ok["pass"] and r6_ok["int_alloc"] == [11, 5, 0, 0]
    checks["dora_proj_trap_caught"] = not r6_trap["pass"]

    passed = sum(1 for v in checks.values() if v)
    total = len(checks)
    return {
        "wave": 105,
        "version": "v10.92",
        "passed": passed == total,
        "score": f"{passed}/{total}",
        "checks": checks,
    }


if __name__ == "__main__":
    res = run_wave105_selftest()
    print(f"WAVE105_SELFTEST: passed={res['passed']} score={res['score']}")
    if not res["passed"]:
        for k, v in res["checks"].items():
            if not v:
                print(f"  FAILED: {k}")
        raise SystemExit(1)
