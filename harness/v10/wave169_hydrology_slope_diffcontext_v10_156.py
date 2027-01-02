"""APEX-HERMES v10.156 (Wave 169) — Deterministic Engineering & Agent-Control Guards.

Pure Python 3 stdlib deterministic verifiers covering:
  1. Urban Hydrology: Rational Method (HEC-22 SI), Kirpich t_c & NRCS/SCS TR-55 Curve Number Runoff
  2. Geotechnical Slope Stability: Drained/Undrained Infinite Slope with Parallel Seepage
  3. Geotechnical Slope Stability: Bishop's Simplified Iterative Method of Slices & Fellenius OMS
  4. DiffContext Risk-Cost Adaptive Context Compression Selector (Tang, Hao & Wang, arXiv:2612.28907v1)
  5. DiffContext Fixed-Sequence Clopper-Pearson Certification & Full-Context Fallback (Prop. 1)

Zero external dependencies; safe for Kaggle Stage 2 offline execution.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence


def _rel_err(claimed: float, exact: float) -> float:
    denom = abs(exact) if abs(exact) > 1e-12 else 1.0
    return abs(claimed - exact) / denom


def verify_urban_hydrology_stormwater(
    area_ha: float,
    c_runoff: Optional[float] = None,
    intensity_mm_h: Optional[float] = None,
    length_m: Optional[float] = None,
    slope_m_m: Optional[float] = None,
    cn: Optional[float] = None,
    precip_mm: Optional[float] = None,
    ia_lambda: float = 0.20,
    claimed_q_m3_s: Optional[float] = None,
    claimed_tc_min: Optional[float] = None,
    claimed_runoff_mm: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify SI Rational Method, Kirpich t_c, and NRCS/SCS TR-55 Curve Number runoff & volume."""
    if area_ha <= 0:
        raise ValueError("Catchment area_ha must be positive.")

    passed = True
    traps: List[str] = []
    out: Dict[str, Any] = {}

    if c_runoff is not None and intensity_mm_h is not None:
        q_m3_s = (c_runoff * intensity_mm_h * area_ha) / 360.0
        out["q_rational_m3_s"] = round(q_m3_s, 4)
        if claimed_q_m3_s is not None and _rel_err(claimed_q_m3_s, q_m3_s) > rel_tol:
            passed = False
            q_no_360 = c_runoff * intensity_mm_h * area_ha
            q_us_1008 = q_no_360 * (121.0 / 120.0)
            if _rel_err(claimed_q_m3_s, q_no_360) <= 0.02 or _rel_err(claimed_q_m3_s, q_us_1008) <= 0.02:
                traps.append("OMITTED_DIV_360_IN_SI_RATIONAL_METHOD")
            else:
                traps.append("RATIONAL_Q_MISMATCH")

    if length_m is not None and slope_m_m is not None:
        if length_m <= 0 or slope_m_m <= 0:
            raise ValueError("Kirpich L and S must be positive.")
        tc_min = 0.01947 * (length_m ** 0.77) * (slope_m_m ** -0.385)
        out["tc_kirpich_min"] = round(tc_min, 4)
        if claimed_tc_min is not None and _rel_err(claimed_tc_min, tc_min) > rel_tol:
            passed = False
            tc_pct_bug = 0.01947 * (length_m ** 0.77) * ((slope_m_m * 100.0) ** -0.385)
            if _rel_err(claimed_tc_min, tc_pct_bug) <= 0.02:
                traps.append("PLUGGED_PERCENT_SLOPE_INTO_KIRPICH")
            else:
                traps.append("KIRPICH_TC_MISMATCH")

    if cn is not None and precip_mm is not None:
        if not (1.0 <= cn <= 100.0) or precip_mm < 0:
            raise ValueError("Invalid CN or precipitation.")
        s_mm = (25400.0 / cn) - 254.0
        ia_mm = ia_lambda * s_mm
        if precip_mm > ia_mm:
            q_mm = ((precip_mm - ia_mm) ** 2) / (precip_mm - ia_mm + s_mm)
        else:
            q_mm = 0.0
        v_m3 = q_mm * area_ha * 10.0
        out["s_mm"] = round(s_mm, 4)
        out["ia_mm"] = round(ia_mm, 4)
        out["runoff_mm"] = round(q_mm, 4)
        out["runoff_volume_m3"] = round(v_m3, 4)

        if claimed_runoff_mm is not None:
            if q_mm == 0.0:
                if claimed_runoff_mm > 1e-4:
                    passed = False
                    bogus = ((precip_mm - ia_mm) ** 2) / (precip_mm - ia_mm + s_mm)
                    if _rel_err(claimed_runoff_mm, bogus) <= 0.05:
                        traps.append("MISSING_P_GT_IA_GUARD_BOGUS_RUNOFF")
                    else:
                        traps.append("SCS_RUNOFF_MISMATCH")
            elif _rel_err(claimed_runoff_mm, q_mm) > rel_tol:
                passed = False
                s_in = (1000.0 / cn) - 10.0
                ia_in = ia_lambda * s_in
                q_us_bug = ((precip_mm - ia_in) ** 2) / (precip_mm - ia_in + s_in) if precip_mm > ia_in else 0.0
                if _rel_err(claimed_runoff_mm, q_us_bug) <= 0.02:
                    traps.append("USED_US_S_INCHES_ON_MM_RAINFALL")
                else:
                    traps.append("SCS_RUNOFF_MISMATCH")

    out["pass"] = passed
    out["traps"] = traps
    return out


def verify_infinite_slope_stability(
    beta_deg: float,
    z_m: float,
    gamma_kn_m3: float,
    c_prime_kpa: float = 0.0,
    phi_prime_deg: float = 0.0,
    hw_m: float = 0.0,
    gamma_w_kn_m3: float = 9.81,
    undrained_cu_kpa: Optional[float] = None,
    claimed_fs: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify drained infinite slope with parallel seepage or undrained cohesive slope (USACE EM 1110-2-1902)."""
    if not (0.0 < beta_deg < 90.0) or z_m <= 0 or gamma_kn_m3 <= 0 or hw_m < 0 or hw_m > z_m + 1e-9:
        raise ValueError("Invalid infinite slope parameters.")

    beta_rad = math.radians(beta_deg)
    sin_b = math.sin(beta_rad)
    cos_b = math.cos(beta_rad)
    tau_d = gamma_kn_m3 * z_m * sin_b * cos_b

    if undrained_cu_kpa is not None:
        fs = undrained_cu_kpa / tau_d
        u_kpa = 0.0
        mode = "UNDRAINED"
    else:
        phi_rad = math.radians(phi_prime_deg)
        u_kpa = gamma_w_kn_m3 * hw_m * (cos_b ** 2)
        fs = (c_prime_kpa / tau_d) + (1.0 - (gamma_w_kn_m3 * hw_m) / (gamma_kn_m3 * z_m)) * (
            math.tan(phi_rad) / math.tan(beta_rad)
        )
        mode = "DRAINED_PARALLEL_SEEPAGE"

    passed = True
    traps: List[str] = []
    if claimed_fs is not None and _rel_err(claimed_fs, fs) > rel_tol:
        passed = False
        if mode == "DRAINED_PARALLEL_SEEPAGE":
            phi_rad = math.radians(phi_prime_deg)
            # Trap: omitting cos^2(beta) in u -> u_bad = gamma_w * hw
            sigma_n = gamma_kn_m3 * z_m * (cos_b ** 2)
            fs_no_cos2 = (c_prime_kpa + (sigma_n - gamma_w_kn_m3 * hw_m) * math.tan(phi_rad)) / tau_d
            # Trap: double-counting cos^2(beta) in closed form
            fs_double_cos2 = (c_prime_kpa / tau_d) + (
                1.0 - (gamma_w_kn_m3 * hw_m * (cos_b ** 2)) / (gamma_kn_m3 * z_m)
            ) * (math.tan(phi_rad) / math.tan(beta_rad))
            if _rel_err(claimed_fs, fs_no_cos2) <= 0.02:
                traps.append("OMITTED_COS2_BETA_IN_PARALLEL_SEEPAGE_U")
            elif _rel_err(claimed_fs, fs_double_cos2) <= 0.02:
                traps.append("DOUBLE_COUNTED_COS2_BETA_IN_CLOSED_FORM")
            else:
                traps.append("INFINITE_SLOPE_FS_MISMATCH")
        else:
            traps.append("UNDRAINED_SLOPE_FS_MISMATCH")

    return {
        "pass": passed,
        "mode": mode,
        "u_kpa": round(u_kpa, 4),
        "tau_d_kpa": round(tau_d, 4),
        "fs": round(fs, 4),
        "stable": fs >= 1.0,
        "traps": traps,
    }


def verify_bishop_simplified_slices(
    slices: Sequence[Dict[str, float]],
    fs_init: float = 1.0,
    tol: float = 1e-6,
    max_iter: int = 100,
    claimed_fs_bishop: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Solve Bishop's Simplified Method of Slices via fixed-point iteration + Fellenius OMS comparison."""
    if not slices:
        raise ValueError("slices must be non-empty.")

    driving = 0.0
    oms_num = 0.0
    for sl in slices:
        b = float(sl["b_m"])
        w = float(sl["w_kn_m"])
        a_rad = math.radians(float(sl["alpha_deg"]))
        c = float(sl["c_prime_kpa"])
        tan_phi = math.tan(math.radians(float(sl["phi_prime_deg"])))
        u = float(sl.get("u_kpa", 0.0))
        l_i = b / math.cos(a_rad)
        driving += w * math.sin(a_rad)
        oms_num += c * l_i + (w * math.cos(a_rad) - u * l_i) * tan_phi

    if driving <= 0:
        raise ValueError("Net driving moment sum(W*sin(alpha)) must be positive.")
    fs_oms = oms_num / driving

    def _bishop_step(fs_cur: float, ignore_u: bool = False) -> tuple[float, List[float]]:
        num = 0.0
        m_alphas: List[float] = []
        for sl in slices:
            b = float(sl["b_m"])
            w = float(sl["w_kn_m"])
            a_rad = math.radians(float(sl["alpha_deg"]))
            c = float(sl["c_prime_kpa"])
            tan_phi = math.tan(math.radians(float(sl["phi_prime_deg"])))
            u = 0.0 if ignore_u else float(sl.get("u_kpa", 0.0))
            m_a = math.cos(a_rad) + (math.sin(a_rad) * tan_phi) / fs_cur
            m_alphas.append(m_a)
            num += (c * b + (w - u * b) * tan_phi) / m_a
        return num / driving, m_alphas

    fs_cur = fs_init
    fs_iter1 = 0.0
    m_alphas_final: List[float] = []
    iters = 0
    for it in range(1, max_iter + 1):
        fs_next, m_alphas_final = _bishop_step(fs_cur)
        if it == 1:
            fs_iter1 = fs_next
        iters = it
        if abs(fs_next - fs_cur) < tol:
            fs_cur = fs_next
            break
        fs_cur = fs_next

    # Also compute no-pore-pressure Bishop for trap detection
    fs_no_u = fs_init
    for _ in range(max_iter):
        nxt, _ = _bishop_step(fs_no_u, ignore_u=True)
        if abs(nxt - fs_no_u) < tol:
            fs_no_u = nxt
            break
        fs_no_u = nxt

    warnings: List[str] = []
    if any(m < 0.2 for m in m_alphas_final):
        warnings.append("MIN_M_ALPHA_BELOW_0_2_NUMERICAL_GUARD")

    passed = True
    traps: List[str] = []
    if claimed_fs_bishop is not None and _rel_err(claimed_fs_bishop, fs_cur) > rel_tol:
        passed = False
        if _rel_err(claimed_fs_bishop, fs_iter1) <= 0.015:
            traps.append("STOPPED_BISHOP_AFTER_ONE_ITERATION")
        elif _rel_err(claimed_fs_bishop, fs_no_u) <= 0.02:
            traps.append("FORGOT_PORE_PRESSURE_EFFECTIVE_WEIGHT")
        elif _rel_err(claimed_fs_bishop, fs_oms) <= 0.02:
            traps.append("USED_FELLENIUS_OMS_INSTEAD_OF_BISHOP")
        else:
            traps.append("BISHOP_FS_MISMATCH")

    return {
        "pass": passed,
        "fs_bishop": round(fs_cur, 6),
        "fs_oms": round(fs_oms, 6),
        "fs_iter1": round(fs_iter1, 6),
        "iterations": iters,
        "min_m_alpha": round(min(m_alphas_final), 4),
        "warnings": warnings,
        "traps": traps,
    }


def _binom_cdf(k: int, n: int, p: float) -> float:
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 1.0 if k >= n else 0.0
    log_p = math.log(p)
    log_1mp = math.log1p(-p)
    lg_n1 = math.lgamma(n + 1)
    total = 0.0
    for i in range(0, k + 1):
        total += math.exp(lg_n1 - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * log_p + (n - i) * log_1mp)
    return min(1.0, max(0.0, total))


def diffcontext_clopper_pearson_upper(k: int, n: int, delta: float) -> float:
    """Exact one-sided (1 - delta) Clopper-Pearson upper bound U_CP(k, n; delta)."""
    if n <= 0 or k < 0 or k > n or not (0.0 < delta < 1.0):
        raise ValueError("Invalid Clopper-Pearson inputs.")
    if k == n:
        return 1.0
    if k == 0:
        return 1.0 - (delta ** (1.0 / n))
    lo, hi = k / n, 1.0
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if _binom_cdf(k, n, mid) >= delta:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def select_diffcontext_budget(
    c_hat: Mapping[float, float],
    p_hat: Mapping[float, float],
    lam: float,
) -> Dict[str, Any]:
    """DiffContext risk-cost adaptive budget selector pi_lambda(x) = argmin_b [c_hat(b) + lam * p_hat(b)]."""
    if not c_hat or set(c_hat.keys()) != set(p_hat.keys()) or lam < 0:
        raise ValueError("Invalid DiffContext budget selector inputs.")

    scores: Dict[float, float] = {}
    best_b: Optional[float] = None
    best_score = float("inf")
    for b in sorted(c_hat.keys()):
        sc = float(c_hat[b]) + lam * float(p_hat[b])
        scores[b] = round(sc, 6)
        if sc < best_score - 1e-12:
            best_score = sc
            best_b = float(b)

    return {
        "selected_budget": best_b,
        "best_score": round(best_score, 6),
        "scores": scores,
        "lam": lam,
    }


def certify_diffcontext_fixed_sequence(
    k_seq: Sequence[int],
    n: int,
    alpha: float = 0.10,
    delta: float = 0.01,
) -> Dict[str, Any]:
    """DiffContext Prop. 1 fixed-sequence Clopper-Pearson certification with full-context fallback (arXiv:2612.28907v1)."""
    if not k_seq or n <= 0 or not (0.0 < alpha < 1.0) or not (0.0 < delta < 1.0):
        raise ValueError("Invalid fixed-sequence certification inputs.")

    trace: List[Dict[str, Any]] = []
    selected_idx: Optional[int] = None
    for idx, k in enumerate(k_seq):
        u_cp = diffcontext_clopper_pearson_upper(int(k), n, delta)
        ok = u_cp <= alpha
        trace.append({"idx": idx, "k": int(k), "u_cp": round(u_cp, 6), "pass": ok})
        if ok:
            selected_idx = idx
        else:
            break  # Strict fixed-sequence stopping: never inspect later candidates after first failure

    return {
        "selected_idx": selected_idx,
        "fallback_full_context": selected_idx is None,
        "steps_checked": len(trace),
        "trace": trace,
    }


def run_wave169_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified dispatcher for Wave 169 (v10.156) deterministic guards."""
    results: Dict[str, Any] = {}
    if "hydrology" in payload:
        results["hydrology"] = verify_urban_hydrology_stormwater(**payload["hydrology"])
    if "infinite_slope" in payload:
        results["infinite_slope"] = verify_infinite_slope_stability(**payload["infinite_slope"])
    if "bishop_slices" in payload:
        results["bishop_slices"] = verify_bishop_simplified_slices(**payload["bishop_slices"])
    if "diffcontext_budget" in payload:
        results["diffcontext_budget"] = select_diffcontext_budget(**payload["diffcontext_budget"])
    if "diffcontext_certify" in payload:
        results["diffcontext_certify"] = certify_diffcontext_fixed_sequence(**payload["diffcontext_certify"])
    return results


def _run_selftests() -> None:
    # 1. Urban Hydrology BM1 (12.5 ha urban catchment: Rational + Kirpich + SCS CN=85) PASS
    r1 = verify_urban_hydrology_stormwater(
        area_ha=12.5, c_runoff=0.72, intensity_mm_h=85.0, length_m=650.0, slope_m_m=0.02,
        cn=85.0, precip_mm=75.0, ia_lambda=0.20,
        claimed_q_m3_s=2.1250, claimed_tc_min=12.8651, claimed_runoff_mm=39.3353,
    )
    assert r1["pass"] and abs(r1["runoff_volume_m3"] - 4916.9068) < 1e-2

    # 2. Urban Hydrology BM2b Sub-threshold storm (P=15 < Ia=19.7556 -> Q=0) + Trap detection
    r2a = verify_urban_hydrology_stormwater(
        area_ha=4.2, cn=72.0, precip_mm=15.0, ia_lambda=0.20, claimed_runoff_mm=0.0,
    )
    assert r2a["pass"] and r2a["runoff_mm"] == 0.0
    r2b = verify_urban_hydrology_stormwater(
        area_ha=4.2, cn=72.0, precip_mm=15.0, ia_lambda=0.20, claimed_runoff_mm=0.2405,
    )
    assert not r2b["pass"] and "MISSING_P_GT_IA_GUARD_BOGUS_RUNOFF" in r2b["traps"]

    # 3. Urban Hydrology Traps: omitted /360, percent slope in Kirpich, US S_in on mm rainfall
    r3 = verify_urban_hydrology_stormwater(
        area_ha=12.5, c_runoff=0.72, intensity_mm_h=85.0, length_m=650.0, slope_m_m=0.02,
        cn=85.0, precip_mm=75.0, ia_lambda=0.20,
        claimed_q_m3_s=765.0, claimed_tc_min=2.1848, claimed_runoff_mm=72.9231,
    )
    assert not r3["pass"]
    assert "OMITTED_DIV_360_IN_SI_RATIONAL_METHOD" in r3["traps"]
    assert "PLUGGED_PERCENT_SLOPE_INTO_KIRPICH" in r3["traps"]
    assert "USED_US_S_INCHES_ON_MM_RAINFALL" in r3["traps"]

    # 4. Infinite Slope BM1 (parallel seepage) PASS + Undrained companion
    r4a = verify_infinite_slope_stability(
        beta_deg=25.0, z_m=4.0, gamma_kn_m3=19.5, c_prime_kpa=8.0, phi_prime_deg=28.0,
        hw_m=2.5, claimed_fs=1.0495,
    )
    assert r4a["pass"] and abs(r4a["u_kpa"] - 20.1447) < 1e-3
    r4b = verify_infinite_slope_stability(
        beta_deg=25.0, z_m=4.0, gamma_kn_m3=19.5, undrained_cu_kpa=45.0, claimed_fs=1.5062,
    )
    assert r4b["pass"] and r4b["mode"] == "UNDRAINED"

    # 5. Infinite Slope Traps: omitted cos^2(beta) (-7.43%) & double-counted cos^2(beta) (+6.10%)
    r5a = verify_infinite_slope_stability(
        beta_deg=25.0, z_m=4.0, gamma_kn_m3=19.5, c_prime_kpa=8.0, phi_prime_deg=28.0,
        hw_m=2.5, claimed_fs=0.9715,
    )
    assert not r5a["pass"] and "OMITTED_COS2_BETA_IN_PARALLEL_SEEPAGE_U" in r5a["traps"]
    r5b = verify_infinite_slope_stability(
        beta_deg=25.0, z_m=4.0, gamma_kn_m3=19.5, c_prime_kpa=8.0, phi_prime_deg=28.0,
        hw_m=2.5, claimed_fs=1.1135,
    )
    assert not r5b["pass"] and "DOUBLE_COUNTED_COS2_BETA_IN_CLOSED_FORM" in r5b["traps"]

    # 6. Bishop's Simplified 3-Slice BM2 PASS (FS=1.386950 in 8 iters, OMS=1.221746)
    slices_bm2 = [
        {"b_m": 4.0, "w_kn_m": 380.0, "alpha_deg": 42.0, "c_prime_kpa": 12.0, "phi_prime_deg": 26.0, "u_kpa": 22.0},
        {"b_m": 4.0, "w_kn_m": 460.0, "alpha_deg": 18.0, "c_prime_kpa": 12.0, "phi_prime_deg": 26.0, "u_kpa": 34.0},
        {"b_m": 4.0, "w_kn_m": 180.0, "alpha_deg": -10.0, "c_prime_kpa": 12.0, "phi_prime_deg": 26.0, "u_kpa": 14.0},
    ]
    r6 = verify_bishop_simplified_slices(slices_bm2, claimed_fs_bishop=1.3870)
    assert r6["pass"] and abs(r6["fs_bishop"] - 1.386950) < 1e-5
    assert abs(r6["fs_oms"] - 1.221746) < 1e-5 and r6["iterations"] == 8

    # 7. Bishop Traps: stopped after 1 iter (-4.13%) & forgot pore pressure (+30.46%)
    r7a = verify_bishop_simplified_slices(slices_bm2, claimed_fs_bishop=1.3297)
    assert not r7a["pass"] and "STOPPED_BISHOP_AFTER_ONE_ITERATION" in r7a["traps"]
    r7b = verify_bishop_simplified_slices(slices_bm2, claimed_fs_bishop=1.8095)
    assert not r7b["pass"] and "FORGOT_PORE_PRESSURE_EFFECTIVE_WEIGHT" in r7b["traps"]

    # 8. DiffContext TC1: Zero-harm Clopper-Pearson boundary (n=180, delta=0.01 -> 0.025260)
    u0 = diffcontext_clopper_pearson_upper(0, 180, 0.01)
    assert abs(u0 - 0.025260) < 1e-5

    # 9. DiffContext TC2: Exact integer pass/fail threshold k=8 PASS (0.094174) vs k=9 FAIL (0.101533)
    u8 = diffcontext_clopper_pearson_upper(8, 180, 0.01)
    u9 = diffcontext_clopper_pearson_upper(9, 180, 0.01)
    assert abs(u8 - 0.094174) < 1e-5 and u8 <= 0.10
    assert abs(u9 - 0.101533) < 1e-5 and u9 > 0.10

    # 10. DiffContext TC3: Risk-cost budget selector across lambda sweep
    c_hat = {0.25: 0.32, 0.50: 0.56, 0.75: 0.79, 1.00: 1.00}
    p_hat = {0.25: 0.24, 0.50: 0.11, 0.75: 0.04, 1.00: 0.00}
    assert select_diffcontext_budget(c_hat, p_hat, 1.5)["selected_budget"] == 0.25
    assert select_diffcontext_budget(c_hat, p_hat, 2.5)["selected_budget"] == 0.50
    assert select_diffcontext_budget(c_hat, p_hat, 4.0)["selected_budget"] == 0.75

    # 11. DiffContext TC4a: Fixed-sequence non-monotone stopping [7, 8, 9, 4] -> stops at 3, selects idx=1
    r11 = certify_diffcontext_fixed_sequence([7, 8, 9, 4], n=180, alpha=0.10, delta=0.01)
    assert r11["selected_idx"] == 1 and r11["steps_checked"] == 3 and not r11["fallback_full_context"]

    # 12. DiffContext TC4b: Immediate failure fallback [10, 5] -> full context + Unified Dispatcher
    r12 = run_wave169_guards({
        "diffcontext_certify": {"k_seq": [10, 5], "n": 180, "alpha": 0.10, "delta": 0.01}
    })["diffcontext_certify"]
    assert r12["selected_idx"] is None and r12["fallback_full_context"] is True and r12["steps_checked"] == 1

    print("WAVE169_SELFTESTS_PASS: 12/12")


if __name__ == "__main__":
    _run_selftests()
