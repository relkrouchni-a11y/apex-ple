"""APEX-HERMES v10.139 (Wave 152) — Deterministic Engineering & Verification Guards.

Pure Python stdlib guards synthesized from non-Kaggle standards & late-2026 arXiv:
1. Open-Channel Trapezoidal Manning + Froude (D_h = A/T) & Bélanger Hydraulic Jump Guard
2. USDA-NRCS SCS-CN Stormwater Runoff Guard (lambda=0.20 & Woodward 2003 lambda=0.05)
3. Shigley / ASME B106.1M Marin Endurance Limit & Neuber Notch Sensitivity (K_f, K_fs) Guard
4. Combined Bending + Torsion Shaft Fatigue (DE-Goodman, Gerber, ASME-Elliptic, Langer) Guard
5. Anytime-Valid PAC-Bayes-kl Adaptive Test-Time Scaling Certificate (arXiv:2611.21241, NeurIPS 2026)
6. Label-Aware Self-Consistency Bhattacharyya Margin Law Guard (arXiv:2611.21241, Prop. 6.1)
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# 1. Open-Channel Trapezoidal Manning + Froude (D_h) & Bélanger Jump Guard
# ---------------------------------------------------------------------------

def manning_trapezoidal_jump_guard(
    b_m: float,
    z_slope: float,
    y_m: float,
    bed_slope: float,
    manning_n: float,
    g_m_s2: float = 9.81,
    reported_q_m3_s: Optional[float] = None,
    reported_fr: Optional[float] = None,
    jump_y1_m: Optional[float] = None,
    jump_v1_m_s: Optional[float] = None,
    reported_jump_de_m: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify SI trapezoidal Manning flow, Froude (using D_h=A/T), and optional hydraulic jump."""
    if min(b_m, y_m, bed_slope, manning_n, g_m_s2) <= 0.0 or z_slope < 0.0:
        raise ValueError("Channel geometry, slope, Manning n, and g must be positive (z >= 0).")

    area = (b_m + z_slope * y_m) * y_m
    perim = b_m + 2.0 * y_m * math.sqrt(1.0 + z_slope * z_slope)
    r_h = area / perim
    top_w = b_m + 2.0 * z_slope * y_m
    d_h = area / top_w

    vel = (1.0 / manning_n) * (r_h ** (2.0 / 3.0)) * math.sqrt(bed_slope)
    q_m3_s = area * vel
    fr = vel / math.sqrt(g_m_s2 * d_h)

    q_traps = {
        "us_1486_factor_in_si_trap": 1.486 * q_m3_s,
        "missing_side_slope_in_perimeter_trap": (
            (1.0 / manning_n) * area * ((area / (b_m + 2.0 * y_m)) ** (2.0 / 3.0)) * math.sqrt(bed_slope)
        ),
        "missing_sqrt_in_perimeter_trap": (
            (1.0 / manning_n) * area * ((area / (b_m + 2.0 * y_m * (1.0 + z_slope * z_slope))) ** (2.0 / 3.0)) * math.sqrt(bed_slope)
        ),
    }
    fr_traps = {
        "rh_instead_of_dh_in_froude_trap": vel / math.sqrt(g_m_s2 * r_h),
        "raw_depth_y_in_froude_trap": vel / math.sqrt(g_m_s2 * y_m),
    }

    status = "PASS"
    detected_traps: List[str] = []

    if reported_q_m3_s is not None and abs(reported_q_m3_s - q_m3_s) / q_m3_s > rel_tol:
        status = "FAIL"
        best = min(q_traps.items(), key=lambda kv: abs(reported_q_m3_s - kv[1]) / kv[1])
        if abs(reported_q_m3_s - best[1]) / best[1] <= 0.02:
            detected_traps.append(best[0])

    if reported_fr is not None and abs(reported_fr - fr) / fr > rel_tol:
        status = "FAIL"
        best = min(fr_traps.items(), key=lambda kv: abs(reported_fr - kv[1]) / kv[1])
        if abs(reported_fr - best[1]) / best[1] <= 0.02:
            detected_traps.append(best[0])

    jump_out: Optional[Dict[str, Any]] = None
    if jump_y1_m is not None and jump_v1_m_s is not None:
        if jump_y1_m <= 0.0 or jump_v1_m_s <= 0.0:
            raise ValueError("Hydraulic jump y1 and v1 must be positive.")
        fr1 = jump_v1_m_s / math.sqrt(g_m_s2 * jump_y1_m)
        if fr1 <= 1.0:
            raise ValueError("Hydraulic jump requires supercritical Fr1 > 1.")
        y2 = 0.5 * jump_y1_m * (math.sqrt(1.0 + 8.0 * fr1 * fr1) - 1.0)
        de_jump = ((y2 - jump_y1_m) ** 3) / (4.0 * jump_y1_m * y2)
        if reported_jump_de_m is not None and abs(reported_jump_de_m - de_jump) / de_jump > rel_tol:
            status = "FAIL"
            trap_2y = ((y2 - jump_y1_m) ** 3) / (2.0 * jump_y1_m * y2)
            if abs(reported_jump_de_m - trap_2y) / trap_2y <= 0.02:
                detected_traps.append("denom_2y1y2_instead_of_4y1y2_trap")
        jump_out = {
            "fr1": round(fr1, 6),
            "y2_m": round(y2, 6),
            "de_m": round(de_jump, 6),
        }

    return {
        "status": status,
        "area_m2": round(area, 6),
        "perimeter_m": round(perim, 6),
        "r_h_m": round(r_h, 6),
        "d_h_m": round(d_h, 6),
        "v_m_s": round(vel, 6),
        "q_m3_s": round(q_m3_s, 6),
        "fr": round(fr, 6),
        "regime": "SUBCRITICAL" if fr < 1.0 else ("CRITICAL" if abs(fr - 1.0) < 1e-6 else "SUPERCRITICAL"),
        "jump": jump_out,
        "detected_traps": detected_traps,
    }


# ---------------------------------------------------------------------------
# 2. USDA-NRCS SCS-CN Stormwater Runoff Guard
# ---------------------------------------------------------------------------

def scs_cn_runoff_guard(
    p_mm: float,
    cn_020: float,
    use_woodward_005: bool = False,
    reported_q_mm: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify USDA-NRCS SCS-CN runoff depth (mm) with legacy lambda=0.20 or Woodward 2003 lambda=0.05."""
    if p_mm < 0.0 or not (0.0 < cn_020 <= 100.0):
        raise ValueError("Require P >= 0 and 0 < CN <= 100.")

    s_020_in = 1000.0 / cn_020 - 10.0
    s_020_mm = 25.4 * s_020_in

    if use_woodward_005:
        s_in = 1.33 * (s_020_in ** 1.15)
        s_mm = 25.4 * s_in
        lam = 0.05
    else:
        s_in = s_020_in
        s_mm = s_020_mm
        lam = 0.20

    ia_mm = lam * s_mm
    q_mm = ((p_mm - ia_mm) ** 2) / (p_mm - ia_mm + s_mm) if p_mm > ia_mm else 0.0

    # Silent traps
    q_no_ia = (p_mm ** 2) / (p_mm + s_mm) if (p_mm + s_mm) > 0.0 else 0.0
    ia_in_trap = lam * s_in
    q_unit_mix = ((p_mm - ia_in_trap) ** 2) / (p_mm - ia_in_trap + s_in) if p_mm > ia_in_trap else 0.0
    q_no_floor = ((p_mm - ia_mm) ** 2) / (p_mm - ia_mm + s_mm) if (p_mm - ia_mm + s_mm) > 0.0 else 0.0

    status = "PASS"
    detected_trap: Optional[str] = None
    if reported_q_mm is not None:
        if q_mm == 0.0:
            if reported_q_mm > 1e-6:
                status = "FAIL"
                if q_no_floor > 0.0 and abs(reported_q_mm - q_no_floor) / q_no_floor <= 0.05:
                    detected_trap = "missing_zero_floor_spurious_runoff_trap"
        elif abs(reported_q_mm - q_mm) / q_mm > rel_tol:
            status = "FAIL"
            traps = {
                "omitted_ia_trap": q_no_ia,
                "inch_mm_S_unit_mismatch_trap": q_unit_mix,
            }
            best = min(traps.items(), key=lambda kv: abs(reported_q_mm - kv[1]) / kv[1])
            if abs(reported_q_mm - best[1]) / best[1] <= 0.02:
                detected_trap = best[0]

    return {
        "status": status,
        "lambda": lam,
        "s_mm": round(s_mm, 6),
        "ia_mm": round(ia_mm, 6),
        "q_mm": round(q_mm, 6),
        "detected_trap": detected_trap,
    }


# ---------------------------------------------------------------------------
# 3. Shigley Marin Endurance Limit & Neuber Notch Sensitivity Guard
# ---------------------------------------------------------------------------

_MARIN_SURFACE_SI = {
    "ground": (1.58, -0.085),
    "machined": (4.51, -0.265),
    "hot_rolled": (57.7, -0.718),
    "as_forged": (272.0, -0.995),
}
_MARIN_RELIABILITY = {
    50.0: 1.000,
    90.0: 0.897,
    95.0: 0.868,
    99.0: 0.814,
    99.9: 0.753,
    99.99: 0.702,
}


def shigley_marin_neuber_guard(
    sut_mpa: float,
    d_mm: float,
    r_notch_mm: float,
    kt_bend: float,
    kts_torsion: float,
    surface: str = "machined",
    reliability_pct: float = 99.0,
    rotating: bool = True,
    kc: float = 1.0,
    kd: float = 1.0,
    reported_se_mpa: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify Shigley Marin endurance limit Se and Neuber notch factors Kf / Kfs (SI)."""
    if min(sut_mpa, d_mm, r_notch_mm, kt_bend, kts_torsion, kc, kd) <= 0.0:
        raise ValueError("All strength, diameter, notch, and Marin inputs must be positive.")
    surf_key = surface.lower()
    if surf_key not in _MARIN_SURFACE_SI:
        raise ValueError(f"Unsupported surface '{surface}'.")
    if reliability_pct not in _MARIN_RELIABILITY:
        raise ValueError(f"Unsupported reliability_pct '{reliability_pct}'.")

    se_prime = 0.5 * sut_mpa if sut_mpa <= 1400.0 else 700.0
    a_surf, b_surf = _MARIN_SURFACE_SI[surf_key]
    ka = min(1.0, a_surf * (sut_mpa ** b_surf))

    d_eff = d_mm if rotating else 0.370 * d_mm
    kb = 1.24 * (d_eff ** -0.107) if d_eff <= 51.0 else 1.51 * (d_eff ** -0.157)
    ke = _MARIN_RELIABILITY[reliability_pct]
    se = ka * kb * kc * kd * ke * se_prime

    # Neuber constants via exact US cubic fit (Sut in kpsi, r in inches)
    sut_kpsi = sut_mpa / 6.894757
    r_in = r_notch_mm / 25.4
    sqrt_a_bend = 0.246 - 3.08e-3 * sut_kpsi + 1.51e-5 * (sut_kpsi ** 2) - 2.67e-8 * (sut_kpsi ** 3)
    sqrt_a_tors = 0.190 - 2.51e-3 * sut_kpsi + 1.35e-5 * (sut_kpsi ** 2) - 2.67e-8 * (sut_kpsi ** 3)
    q_bend = 1.0 / (1.0 + sqrt_a_bend / math.sqrt(r_in))
    q_tors = 1.0 / (1.0 + sqrt_a_tors / math.sqrt(r_in))
    kf = 1.0 + q_bend * (kt_bend - 1.0)
    kfs = 1.0 + q_tors * (kts_torsion - 1.0)

    status = "PASS"
    detected_trap: Optional[str] = None
    if reported_se_mpa is not None and abs(reported_se_mpa - se) / se > rel_tol:
        status = "FAIL"
        kb_nom = 1.24 * (d_mm ** -0.107) if d_mm <= 51.0 else 1.51 * (d_mm ** -0.157)
        kb_wrong_reg = 1.24 * (d_eff ** -0.107) if d_eff > 51.0 else 1.51 * (d_eff ** -0.157)
        traps = {
            "omitted_marin_factors_trap": se_prime,
            "nominal_d_instead_of_de_trap": ka * kb_nom * kc * kd * ke * se_prime,
            "wrong_kb_regime_trap": ka * kb_wrong_reg * kc * kd * ke * se_prime,
        }
        best = min(traps.items(), key=lambda kv: abs(reported_se_mpa - kv[1]) / kv[1])
        if abs(reported_se_mpa - best[1]) / best[1] <= 0.02:
            detected_trap = best[0]

    return {
        "status": status,
        "se_prime_mpa": round(se_prime, 4),
        "ka": round(ka, 4),
        "kb": round(kb, 4),
        "ke": round(ke, 4),
        "se_mpa": round(se, 4),
        "q_bend": round(q_bend, 4),
        "kf": round(kf, 4),
        "q_torsion": round(q_tors, 4),
        "kfs": round(kfs, 4),
        "detected_trap": detected_trap,
    }


# ---------------------------------------------------------------------------
# 4. Combined Bending + Torsion Shaft Fatigue Criteria Guard
# ---------------------------------------------------------------------------

def shaft_fatigue_criteria_guard(
    d_mm: float,
    ma_nm: float,
    mm_nm: float,
    ta_nm: float,
    tm_nm: float,
    kf: float,
    kfs: float,
    se_mpa: float,
    sut_mpa: float,
    sy_mpa: float,
    kt_bend: Optional[float] = None,
    kts_torsion: Optional[float] = None,
    se_prime_mpa: Optional[float] = None,
    reported_goodman_nf: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify combined shaft bending+torsion DE-Goodman, DE-Gerber, ASME-Elliptic & Langer yield."""
    if min(d_mm, kf, kfs, se_mpa, sut_mpa, sy_mpa) <= 0.0:
        raise ValueError("Diameter, notch factors, and material strengths must be positive.")

    def _vm_stresses(kf_v: float, kfs_v: float, shear_coeff: float = 3.0) -> tuple[float, float]:
        # N*m -> N*mm (*1000) divided by mm^3 yields MPa directly
        c_bend = 32.0 * 1000.0 / (math.pi * (d_mm ** 3))
        c_tors = 16.0 * 1000.0 / (math.pi * (d_mm ** 3))
        sa = kf_v * ma_nm * c_bend
        sm = kf_v * mm_nm * c_bend
        ta = kfs_v * ta_nm * c_tors
        tm = kfs_v * tm_nm * c_tors
        return math.sqrt(sa * sa + shear_coeff * ta * ta), math.sqrt(sm * sm + shear_coeff * tm * tm)

    sa_vm, sm_vm = _vm_stresses(kf, kfs, 3.0)
    nf_goodman = 1.0 / (sa_vm / se_mpa + sm_vm / sut_mpa)
    nf_soderberg = 1.0 / (sa_vm / se_mpa + sm_vm / sy_mpa)
    nf_asme = 1.0 / math.hypot(sa_vm / se_mpa, sm_vm / sy_mpa)
    ny_langer = sy_mpa / (sa_vm + sm_vm)

    # DE-Gerber: (nf * sm / Sut)^2 + nf * (sa / Se) - 1 = 0
    a_g = (sm_vm / sut_mpa) ** 2
    b_g = sa_vm / se_mpa
    nf_gerber = (1.0 / b_g) if a_g <= 1e-18 else ((-b_g + math.sqrt(b_g * b_g + 4.0 * a_g)) / (2.0 * a_g))

    status = "PASS"
    detected_trap: Optional[str] = None
    if reported_goodman_nf is not None and abs(reported_goodman_nf - nf_goodman) / nf_goodman > rel_tol:
        status = "FAIL"
        sa_no3, sm_no3 = _vm_stresses(kf, kfs, 1.0)
        traps: Dict[str, float] = {
            "omitted_sqrt3_in_von_mises_trap": 1.0 / (sa_no3 / se_mpa + sm_no3 / sut_mpa),
            "sy_instead_of_sut_soderberg_trap": nf_soderberg,
        }
        if kt_bend is not None and kts_torsion is not None:
            sa_kt, sm_kt = _vm_stresses(kt_bend, kts_torsion, 3.0)
            traps["kt_directly_instead_of_kf_trap"] = 1.0 / (sa_kt / se_mpa + sm_kt / sut_mpa)
        if se_prime_mpa is not None:
            traps["omitted_marin_se_prime_trap"] = 1.0 / (sa_vm / se_prime_mpa + sm_vm / sut_mpa)
        best = min(traps.items(), key=lambda kv: abs(reported_goodman_nf - kv[1]) / kv[1])
        if abs(reported_goodman_nf - best[1]) / best[1] <= 0.02:
            detected_trap = best[0]

    return {
        "status": status,
        "sigma_a_vm_mpa": round(sa_vm, 4),
        "sigma_m_vm_mpa": round(sm_vm, 4),
        "nf_goodman": round(nf_goodman, 4),
        "nf_gerber": round(nf_gerber, 4),
        "nf_asme_elliptic": round(nf_asme, 4),
        "nf_soderberg": round(nf_soderberg, 4),
        "ny_langer": round(ny_langer, 4),
        "governing_mode": "YIELD" if ny_langer < nf_goodman else "FATIGUE",
        "detected_trap": detected_trap,
    }


# ---------------------------------------------------------------------------
# 5. Anytime-Valid PAC-Bayes-kl Certificate Guard (arXiv:2611.21241, NeurIPS 2026)
# ---------------------------------------------------------------------------

def _binary_kl(p: float, q: float) -> float:
    """Binary relative entropy kl(p || q) for p, q in [0, 1]."""
    if p <= 0.0:
        return -math.log(1.0 - q) if q < 1.0 else math.inf
    if p >= 1.0:
        return -math.log(q) if q > 0.0 else math.inf
    if q <= 0.0 or q >= 1.0:
        return math.inf
    return p * math.log(p / q) + (1.0 - p) * math.log((1.0 - p) / (1.0 - q))


def _kl_inv_plus(p_hat: float, eps: float, tol: float = 1e-12) -> float:
    """Upper inverse kl_+^-1(p_hat, eps) = sup {q in [p_hat, 1] : kl(p_hat || q) <= eps}."""
    if eps <= 0.0:
        return p_hat
    if p_hat >= 1.0:
        return 1.0
    if p_hat <= 0.0:
        return 1.0 - math.exp(-eps)
    lo, hi = p_hat, 1.0 - 1e-15
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if _binary_kl(p_hat, mid) <= eps:
            lo = mid
        else:
            hi = mid
        if hi - lo <= tol:
            break
    return lo


def pac_bayes_anytime_audit_guard(
    n_samples: int,
    n_recipes_m: int,
    emp_loss: float,
    emp_cost: float,
    loss_cap: float,
    cost_cap: float,
    delta: float = 0.05,
) -> Dict[str, Any]:
    """Verify Corollary 4.3 (arXiv:2611.21241) anytime-valid PAC-Bayes-kl loss & cost certificates."""
    if n_samples < 1 or n_recipes_m < 1 or not (0.0 < delta < 1.0):
        raise ValueError("Require n >= 1, M >= 1, and delta in (0, 1).")
    if not (0.0 <= emp_loss <= 1.0 and 0.0 <= emp_cost <= 1.0):
        raise ValueError("Empirical loss and normalized cost must be in [0, 1].")

    eps_n = (math.log(n_recipes_m) + math.log(2.0 * math.sqrt(n_samples) * n_samples * (n_samples + 1.0) / delta)) / n_samples
    u_loss = _kl_inv_plus(emp_loss, eps_n)
    u_cost = _kl_inv_plus(emp_cost, eps_n)
    pass_loss = u_loss <= loss_cap
    pass_cost = u_cost <= cost_cap
    passed = pass_loss and pass_cost

    flags: List[str] = []
    if not pass_loss:
        flags.append("loss_certificate_exceeds_cap")
    if not pass_cost:
        flags.append("cost_certificate_exceeds_cap")
    if emp_loss == 0.0 and not pass_loss and n_recipes_m >= 1000:
        flags.append("massive_grid_zero_error_overfit_trap")

    return {
        "status": "PASS" if passed else "FAIL",
        "eps_n": round(eps_n, 6),
        "u_loss": round(u_loss, 6),
        "u_cost": round(u_cost, 6),
        "pass_loss": pass_loss,
        "pass_cost": pass_cost,
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# 6. Label-Aware Self-Consistency Bhattacharyya Margin Guard (arXiv:2611.21241, Prop. 6.1)
# ---------------------------------------------------------------------------

def pac_bayes_sc_margin_guard(
    p_true: float,
    p_best_alt: float,
    support_m: int,
    budget_b: int,
) -> Dict[str, Any]:
    """Verify Proposition 6.1 (arXiv:2611.21241) Bhattacharyya vs Hoeffding SC error bound."""
    if not (0.0 <= p_true <= 1.0 and 0.0 <= p_best_alt <= 1.0) or p_true + p_best_alt > 1.0 + 1e-9:
        raise ValueError("Require p_true, p_best_alt in [0, 1] with p_true + p_best_alt <= 1.")
    if support_m < 2 or budget_b < 1:
        raise ValueError("Require support_m >= 2 and budget_b >= 1.")

    margin = p_true - p_best_alt
    if margin <= 0.0:
        return {
            "status": "WRONG_MODE_SCALING_HURTS",
            "margin_delta": round(margin, 6),
            "bhattacharyya_s": 0.0,
            "bhattacharyya_ub": 1.0,
            "hoeffding_ub": 1.0,
            "scale_more_rollouts": False,
        }

    s_bhat = -math.log(1.0 - (math.sqrt(p_true) - math.sqrt(p_best_alt)) ** 2)
    bhat_ub = min(1.0, (support_m - 1) * math.exp(-budget_b * s_bhat))
    hoeff_ub = min(1.0, (support_m - 1) * math.exp(-0.5 * budget_b * (margin ** 2)))

    return {
        "status": "PASS",
        "margin_delta": round(margin, 6),
        "bhattacharyya_s": round(s_bhat, 6),
        "bhattacharyya_ub": round(bhat_ub, 6),
        "hoeffding_ub": round(hoeff_ub, 6),
        "scale_more_rollouts": True,
    }


def run_wave152_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified dispatcher for Wave 152 (v10.139) deterministic guards."""
    results: Dict[str, Any] = {}
    if "manning_jump" in payload:
        results["manning_jump"] = manning_trapezoidal_jump_guard(**payload["manning_jump"])
    if "scs_cn" in payload:
        results["scs_cn"] = scs_cn_runoff_guard(**payload["scs_cn"])
    if "marin_neuber" in payload:
        results["marin_neuber"] = shigley_marin_neuber_guard(**payload["marin_neuber"])
    if "shaft_fatigue" in payload:
        results["shaft_fatigue"] = shaft_fatigue_criteria_guard(**payload["shaft_fatigue"])
    if "pac_bayes_audit" in payload:
        results["pac_bayes_audit"] = pac_bayes_anytime_audit_guard(**payload["pac_bayes_audit"])
    if "pac_bayes_sc" in payload:
        results["pac_bayes_sc"] = pac_bayes_sc_margin_guard(**payload["pac_bayes_sc"])
    return results


# ---------------------------------------------------------------------------
# 12 Deterministic Unit Selftests
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    # T1: Trapezoidal Manning + Froude + Bélanger Jump PASS
    r1 = manning_trapezoidal_jump_guard(
        3.0, 1.5, 1.2, 0.0015, 0.014,
        reported_q_m3_s=13.573, reported_fr=0.8054,
        jump_y1_m=0.40, jump_v1_m_s=7.50, reported_jump_de_m=1.1954,
    )
    assert r1["status"] == "PASS"
    assert abs(r1["q_m3_s"] - 13.573265) < 1e-3
    assert abs(r1["fr"] - 0.805356) < 1e-3
    assert abs(r1["jump"]["y2_m"] - 1.951083) < 1e-3

    # T2: Trapezoidal Manning TRAP (US 1.486 factor in SI & R_h instead of D_h in Froude)
    r2 = manning_trapezoidal_jump_guard(
        3.0, 1.5, 1.2, 0.0015, 0.014,
        reported_q_m3_s=20.17, reported_fr=0.8485,
    )
    assert r2["status"] == "FAIL"
    assert "us_1486_factor_in_si_trap" in r2["detected_traps"]
    assert "rh_instead_of_dh_in_froude_trap" in r2["detected_traps"]

    # T3: SCS-CN Runoff PASS (legacy lambda=0.20 -> 46.6564 mm & Woodward 0.05 -> 43.3426 mm)
    r3a = scs_cn_runoff_guard(100.0, 78.0, False, reported_q_mm=46.66)
    r3b = scs_cn_runoff_guard(100.0, 78.0, True, reported_q_mm=43.34)
    assert r3a["status"] == "PASS" and abs(r3a["q_mm"] - 46.656442) < 1e-3
    assert r3b["status"] == "PASS" and abs(r3b["q_mm"] - 43.342619) < 1e-3

    # T4: SCS-CN TRAP (omitted Ia -> 58.26 mm & missing zero floor at P=10 mm < Ia)
    r4a = scs_cn_runoff_guard(100.0, 78.0, False, reported_q_mm=58.26)
    r4b = scs_cn_runoff_guard(10.0, 78.0, False, reported_q_mm=0.2783)
    assert r4a["status"] == "FAIL" and r4a["detected_trap"] == "omitted_ia_trap"
    assert r4b["status"] == "FAIL" and r4b["detected_trap"] == "missing_zero_floor_spurious_runoff_trap"

    # T5: Shigley Marin & Neuber PASS (AISI 1045, d=40mm -> Se=175.10 MPa, Kf=1.5397, Kfs=1.3466)
    r5 = shigley_marin_neuber_guard(630.0, 40.0, 3.0, 1.65, 1.40, "machined", 99.0, True, reported_se_mpa=175.10)
    assert r5["status"] == "PASS"
    assert abs(r5["se_mpa"] - 175.10) < 0.05
    assert abs(r5["kf"] - 1.5397) < 0.002
    assert abs(r5["kfs"] - 1.3466) < 0.002

    # T6: Shigley Marin TRAP (omitted Marin factors -> Se' = 315 MPa)
    r6 = shigley_marin_neuber_guard(630.0, 40.0, 3.0, 1.65, 1.40, "machined", 99.0, True, reported_se_mpa=315.0)
    assert r6["status"] == "FAIL"
    assert r6["detected_trap"] == "omitted_marin_factors_trap"

    # T7: Shaft Fatigue Criteria PASS (Goodman=2.580, Gerber=3.092, ASME=3.153, Langer=4.904)
    r7 = shaft_fatigue_criteria_guard(
        40.0, 200.0, 0.0, 100.0, 300.0, r5["kf"], r5["kfs"], r5["se_mpa"], 630.0, 530.0,
        kt_bend=1.65, kts_torsion=1.40, se_prime_mpa=315.0, reported_goodman_nf=2.580,
    )
    assert r7["status"] == "PASS"
    assert abs(r7["nf_goodman"] - 2.580) < 0.005
    assert abs(r7["nf_gerber"] - 3.092) < 0.005
    assert abs(r7["ny_langer"] - 4.904) < 0.005

    # T8: Shaft Fatigue TRAP (omitted sqrt(3) in von Mises -> Goodman nf = 2.963, +14.9%)
    r8 = shaft_fatigue_criteria_guard(
        40.0, 200.0, 0.0, 100.0, 300.0, r5["kf"], r5["kfs"], r5["se_mpa"], 630.0, 530.0,
        kt_bend=1.65, kts_torsion=1.40, se_prime_mpa=315.0, reported_goodman_nf=2.963,
    )
    assert r8["status"] == "FAIL"
    assert r8["detected_trap"] == "omitted_sqrt3_in_von_mises_trap"

    # T9: Anytime-Valid PAC-Bayes Audit PASS (n=200, M=16, L=0.06 -> U_loss=0.2212 <= 0.25)
    r9 = pac_bayes_anytime_audit_guard(200, 16, 0.06, 0.35, 0.25, 0.60, 0.05)
    assert r9["status"] == "PASS"
    assert abs(r9["eps_n"] - 0.098561) < 1e-4
    assert abs(r9["u_loss"] - 0.221207) < 1e-4

    # T10: PAC-Bayes TRAP 1 (premature stop n=50, same 6% error -> U_loss=0.4119 > 0.25)
    r10 = pac_bayes_anytime_audit_guard(50, 16, 0.06, 0.35, 0.25, 0.60, 0.05)
    assert r10["status"] == "FAIL"
    assert abs(r10["u_loss"] - 0.411879) < 1e-4

    # T11: PAC-Bayes TRAP 2 (massive sweep M=10000 at 0% error -> U_loss=0.1560 > 0.15)
    r11 = pac_bayes_anytime_audit_guard(150, 10000, 0.0, 0.45, 0.15, 0.60, 0.05)
    assert r11["status"] == "FAIL"
    assert "massive_grid_zero_error_overfit_trap" in r11["flags"]
    assert abs(r11["u_loss"] - 0.155955) < 1e-4

    # T12: Prop. 6.1 SC Margin Law + unified dispatcher (PASS vs wrong-mode Delta <= 0)
    r12 = run_wave152_guards({"pac_bayes_sc": {"p_true": 0.75, "p_best_alt": 0.25, "support_m": 2, "budget_b": 12}})
    assert r12["pac_bayes_sc"]["status"] == "PASS"
    assert abs(r12["pac_bayes_sc"]["bhattacharyya_ub"] - 0.177979) < 1e-4
    r12_bad = pac_bayes_sc_margin_guard(0.40, 0.60, 2, 12)
    assert r12_bad["status"] == "WRONG_MODE_SCALING_HURTS"
    assert r12_bad["scale_more_rollouts"] is False

    print("WAVE 152 (v10.139) SELFTESTS: 12/12 PASS")


if __name__ == "__main__":
    _run_selftests()
