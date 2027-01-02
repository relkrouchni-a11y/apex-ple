"""APEX-HERMES v10.70 — Wave 83 Module:
1. Pure-Python Numerical Soundness, Interval/Affine Widening & Calibrated IAS Engine:
   - Outward-rounded interval & Miné affine widening + summation-order perturbation audit
     (Szász et al., ICML 2025 / arXiv:2506.01054v1)
   - Error-free transforms (TwoSum, Dekker TwoProd) & Decimal shadow precision / <2% margin audit
     (NPTaylor POPL 2027 arXiv:2610.14444v1; InterFLOPBench arXiv:2606.31308v1)
   - One-sided Split Conformal Instance-Adaptive Scaling (IAS) budget estimator
     (Park et al., arXiv:2506.09338v1)
2. Six Net-New Deterministic Engineering Guards (zero overlap with Waves 16–82):
   - NFPA 13 §28.2.3.2.1 fitting equivalent length bore & C-value multiplier (m(C) = (C/120)^1.85)
   - NFPA 13 §28.2.4.12 K-factor 7 psi minimum operating pressure floor
   - ASME B31.3 ¶302.3.5 / ¶319.4.4 thermal expansion guided cantilever loop & elbow SIF check
   - ASCE 7-22 Ch. 26/27 wind Kd non-double-counting & partially enclosed GC_pi (+/-0.55) check
   - ASCE 7-22 §12.8.6/12.8.7 inelastic story drift Delta = Cd*delta_xe/Ie & P-Delta theta check
   - AISC 360-22 §J4.3 multi-row coped beam web block shear non-uniform tension factor U_bs=0.5
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, getcontext
import math
from typing import Any, Iterable, Sequence

# ---------------------------------------------------------------------------
# 1. Pure-Python Numerical Soundness & Calibrated IAS Primitives
# ---------------------------------------------------------------------------

def _down(x: float) -> float:
    return math.nextafter(float(x), -math.inf)


def _up(x: float) -> float:
    return math.nextafter(float(x), math.inf)


@dataclass(frozen=True)
class OutwardInterval:
    """Directed outward-rounded IEEE-754 interval with Miné/DeepZ widening (arXiv:2506.01054v1)."""
    lo: float
    hi: float

    def __post_init__(self) -> None:
        if self.lo > self.hi:
            raise ValueError(f"Invalid interval [{self.lo}, {self.hi}]")

    def width(self) -> float:
        return self.hi - self.lo

    def contains(self, x: float) -> bool:
        return self.lo <= x <= self.hi

    def add_widened(self, other: "OutwardInterval", p_bits: int = 52) -> "OutwardInterval":
        """Miné / DeepZ affine-interval widened addition (Eqs. 7–8 of arXiv:2506.01054v1)."""
        eps = 2.0 ** (-p_bits)
        subnormal_min = 5e-324 if p_bits >= 52 else 1.401298464324817e-45
        e_a = max(abs(self.lo), abs(self.hi)) * eps
        e_b = max(abs(other.lo), abs(other.hi)) * eps
        pad = e_a + e_b + subnormal_min
        return OutwardInterval(
            _down((self.lo + other.lo) - pad),
            _up((self.hi + other.hi) + pad),
        )


def two_sum(a: float, b: float) -> tuple[float, float]:
    """Knuth/NPTaylor Error-Free Transform (s, e) such that s + e == a + b exactly."""
    s = a + b
    v = s - a
    e = (a - (s - v)) + (b - v)
    return s, e


def dekker_split(a: float) -> tuple[float, float]:
    """Dekker split for IEEE-754 binary64."""
    c = 134217729.0 * a  # (2**27 + 1) * a
    hi = c - (c - a)
    lo = a - hi
    return hi, lo


def two_prod(a: float, b: float) -> tuple[float, float]:
    """Dekker Error-Free Transform (p, e) such that p + e == a * b exactly."""
    p = a * b
    ah, al = dekker_split(a)
    bh, bl = dekker_split(b)
    e = ((ah * bh - p) + ah * bl + al * bh) + al * bl
    return p, e


def summation_order_audit(
    values: Sequence[float],
    boundary: float | None = None,
    rel_tol: float = 1e-9,
) -> dict[str, Any]:
    """Probe summation-order sensitivity (arXiv:2506.01054v1 Order3 absorption guard)."""
    vals = [float(v) for v in values]
    if not vals:
        return {"ok": True, "exact_fsum": 0.0, "max_rel_drift": 0.0, "boundary_crossed": False}

    exact = math.fsum(vals)
    pos_desc = sorted((v for v in vals if v >= 0.0), reverse=True)
    neg_asc = sorted((v for v in vals if v < 0.0))
    orders = {
        "original": vals,
        "reversed": list(reversed(vals)),
        "abs_asc": sorted(vals, key=abs),
        "abs_desc": sorted(vals, key=abs, reverse=True),
        "pos_then_neg": pos_desc + neg_asc,
    }
    sums: dict[str, float] = {}
    for name, seq in orders.items():
        acc = 0.0
        for x in seq:
            acc += x
        sums[name] = acc

    denom = max(abs(exact), 1e-300)
    max_rel_drift = max(abs(s - exact) / denom for s in sums.values())
    boundary_crossed = False
    if boundary is not None:
        signs = {s >= boundary for s in sums.values()}
        signs.add(exact >= boundary)
        boundary_crossed = len(signs) > 1

    ok = (max_rel_drift <= rel_tol) and (not boundary_crossed)
    return {
        "ok": ok,
        "exact_fsum": exact,
        "sums": sums,
        "max_rel_drift": max_rel_drift,
        "boundary_crossed": boundary_crossed,
    }


def shadow_decimal_margin_audit(
    observed_fp64: float,
    reference_decimal_str: str,
    limit_value: float | None = None,
    margin_warn_pct: float = 2.0,
    max_err_bits: float = 20.0,
) -> dict[str, Any]:
    """Shadow Decimal precision & near-boundary (<2%) margin audit (NPTaylor + InterFLOPBench)."""
    getcontext().prec = 50
    ref_dec = Decimal(str(reference_decimal_str))
    obs_dec = Decimal(str(float(observed_fp64)))
    ref_fp64 = float(ref_dec)
    abs_err = abs(obs_dec - ref_dec)
    rel_err = float(abs_err / max(abs(ref_dec), Decimal("1e-300")))

    if observed_fp64 == ref_fp64:
        err_bits = 0.0
    else:
        ulp = abs(math.nextafter(ref_fp64, math.inf) - ref_fp64)
        ulp_dist = abs(observed_fp64 - ref_fp64) / max(ulp, 1e-324)
        err_bits = math.log2(max(ulp_dist, 1.0))

    near_boundary = False
    margin_pct: float | None = None
    if limit_value is not None and abs(limit_value) > 0:
        margin_pct = abs(ref_fp64 - limit_value) / abs(limit_value) * 100.0
        near_boundary = margin_pct < margin_warn_pct

    return {
        "ok": (err_bits <= max_err_bits) and (not near_boundary),
        "err_bits": round(err_bits, 3),
        "rel_err": rel_err,
        "margin_pct": None if margin_pct is None else round(margin_pct, 4),
        "near_boundary": near_boundary,
    }


def conformal_ias_budget(
    raw_success_prob: float,
    calibration_residuals: Sequence[float] = (),
    alpha: float = 0.10,
    target_confidence: float = 0.99,
    n_max: int = 8,
) -> dict[str, Any]:
    """One-sided Split Conformal lower bound + Instance-Adaptive Scaling N_IAS (arXiv:2506.09338v1)."""
    p_raw = min(max(float(raw_success_prob), 1e-4), 1.0 - 1e-6)
    q_conf = 0.0
    if calibration_residuals:
        res = sorted(float(r) for r in calibration_residuals)
        n = len(res)
        idx = min(n - 1, max(0, math.ceil((1.0 - alpha) * (n + 1)) - 1))
        q_conf = res[idx]
    p_lb = min(max(p_raw - q_conf, 1e-4), 1.0 - 1e-6)
    c = min(max(float(target_confidence), 0.5), 0.999999)
    n_raw = math.log(1.0 - c) / math.log(1.0 - p_lb)
    n_ias = min(max(1, math.ceil(n_raw)), int(n_max))
    return {
        "p_raw": round(p_raw, 4),
        "q_conf": round(q_conf, 4),
        "p_lb": round(p_lb, 4),
        "n_ias": n_ias,
        "n_max": int(n_max),
    }


def summarize_numerical_sensitivity_for_repair(
    findings: Sequence[dict[str, Any]],
    round_idx: int = 1,
    n_max: int = 4,
) -> str:
    """Compact live diagnostic for serve.py repair prompts (IAS budget + sensitivity hint)."""
    n_defects = len(findings)
    est_p = max(0.15, min(0.85, 1.0 / (1.0 + 0.35 * n_defects + 0.15 * max(0, round_idx - 1))))
    ias = conformal_ias_budget(est_p, calibration_residuals=[0.05, 0.08, 0.10, 0.12], alpha=0.10, target_confidence=0.95, n_max=n_max)
    return (
        f"IAS_BUDGET(n_defects={n_defects}, p_lb={ias['p_lb']}, recommended_passes={ias['n_ias']}/{ias['n_max']}); "
        "verify <2% safety margins & floating-point cancellation with high-precision Decimal/fsum"
    )


# ---------------------------------------------------------------------------
# 2. Six Net-New Deterministic Engineering Guards (Wave 83)
# ---------------------------------------------------------------------------

def check_nfpa13_fitting_eq_length(
    L_chart_ft: float,
    C_actual: float,
    d_actual_in: float,
    d_ref_in: float,
    reported_L_eq_ft: float,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """NFPA 13 §28.2.3.2.1: L_eq = L_chart * (C/120)^1.85 * (d_actual/d_ref)^4.87."""
    m_c = (C_actual / 120.0) ** 1.85
    m_bore = (d_actual_in / d_ref_in) ** 4.87
    L_true = L_chart_ft * m_c * m_bore
    rel_err = abs(reported_L_eq_ft - L_true) / max(L_true, 1e-9)
    ok = rel_err <= rel_tol
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE83_NFPA13_FITTING_BORE_C_FAIL",
        "L_true_ft": round(L_true, 4),
        "reported_L_eq_ft": round(reported_L_eq_ft, 4),
        "m_c": round(m_c, 4),
        "m_bore": round(m_bore, 4),
        "rel_err": round(rel_err, 4),
        "detail": (
            f"NFPA 13 fitting L_eq={reported_L_eq_ft:.2f} ft vs true {L_true:.2f} ft "
            f"(m_C={m_c:.3f}, bore={m_bore:.3f})"
        ),
    }


def check_nfpa13_kfactor_7psi_floor(
    density_gpm_ft2: float,
    area_per_head_ft2: float,
    K_factor: float,
    reported_P_psi: float,
    reported_Q_gpm: float,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """NFPA 13 §28.2.4.12: P = max((q/K)^2, 7.0 psi) and Q = K * sqrt(P)."""
    q_density = density_gpm_ft2 * area_per_head_ft2
    P_calc = (q_density / K_factor) ** 2
    P_true = max(P_calc, 7.0)
    Q_true = K_factor * math.sqrt(P_true)
    p_err = abs(reported_P_psi - P_true) / P_true
    q_err = abs(reported_Q_gpm - Q_true) / Q_true
    ok = (reported_P_psi >= 7.0 - 1e-6) and (p_err <= rel_tol) and (q_err <= rel_tol)
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE83_NFPA13_KFACTOR_7PSI_FLOOR_FAIL",
        "P_true_psi": round(P_true, 3),
        "Q_true_gpm": round(Q_true, 3),
        "reported_P_psi": round(reported_P_psi, 3),
        "reported_Q_gpm": round(reported_Q_gpm, 3),
        "detail": (
            f"NFPA 13 K-factor end-head P={reported_P_psi:.2f} psi / Q={reported_Q_gpm:.2f} gpm "
            f"vs required P>={P_true:.2f} psi / Q={Q_true:.2f} gpm (7 psi floor)"
        ),
    }


def check_asme_b31_3_expansion_loop_sif(
    D_in: float,
    L0_ft: float,
    delta_T_F: float,
    alpha_in_in_F: float,
    E_psi: float,
    S_c_psi: float,
    S_h_psi: float,
    leg_L_in: float,
    elbow_sif: float,
    reported_S_E_psi: float,
    f_cycle: float = 1.0,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """ASME B31.3 ¶302.3.5 / ¶319.4.4 guided cantilever expansion loop & elbow SIF check."""
    delta_L = alpha_in_in_F * (L0_ft * 12.0) * abs(delta_T_F)
    S_A = f_cycle * (1.25 * S_c_psi + 0.25 * S_h_psi)
    S_b_nom = 3.0 * E_psi * D_in * delta_L / (leg_L_in ** 2)
    S_E_true = elbow_sif * S_b_nom
    L_req_in = math.sqrt(3.0 * E_psi * D_in * delta_L * elbow_sif / S_A)
    rel_err = abs(reported_S_E_psi - S_E_true) / max(S_E_true, 1e-9)
    ok = (rel_err <= rel_tol) and (S_E_true <= S_A * (1.0 + 1e-6))
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE83_ASME_B31_3_LOOP_SIF_FAIL",
        "delta_L_in": round(delta_L, 4),
        "S_A_psi": round(S_A, 1),
        "S_E_true_psi": round(S_E_true, 1),
        "L_req_in": round(L_req_in, 2),
        "reported_S_E_psi": round(reported_S_E_psi, 1),
        "detail": (
            f"ASME B31.3 thermal loop S_E={reported_S_E_psi:.1f} psi vs true {S_E_true:.1f} psi "
            f"(SIF={elbow_sif}, S_A={S_A:.1f} psi, L_req={L_req_in:.1f} in)"
        ),
    }


def check_asce7_22_wind_kd_gcpi(
    q_h_psf: float,
    K_d: float,
    G: float,
    C_p: float,
    enclosure: str,
    sign_gcpi: int,
    reported_p_psf: float,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """ASCE 7-22 Eq. (27.3-1): p = q_h*K_d*G*C_p - q_h*K_d*(sign*GC_pi) without double-counting Kd."""
    enc_map = {
        "enclosed": 0.18,
        "partially_open": 0.18,
        "partially_enclosed": 0.55,
        "open": 0.0,
    }
    key = enclosure.strip().lower()
    if key not in enc_map:
        return {"ok": False, "code": "WAVE83_ASCE7_22_WIND_KD_GCPI_FAIL", "detail": f"Unknown enclosure={enclosure}"}
    gcpi = enc_map[key] * (1 if sign_gcpi >= 0 else -1)
    p_true = q_h_psf * K_d * G * C_p - q_h_psf * K_d * gcpi
    rel_err = abs(reported_p_psf - p_true) / max(abs(p_true), 1e-9)
    ok = rel_err <= rel_tol
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE83_ASCE7_22_WIND_KD_GCPI_FAIL",
        "p_true_psf": round(p_true, 3),
        "reported_p_psf": round(reported_p_psf, 3),
        "gcpi_used": gcpi,
        "rel_err": round(rel_err, 4),
        "detail": (
            f"ASCE 7-22 wind pressure p={reported_p_psf:.2f} psf vs true {p_true:.2f} psf "
            f"(enclosure={key}, GCpi={gcpi:+.2f}, Kd={K_d})"
        ),
    }


def check_asce7_22_drift_pdelta(
    delta_xe_in: float,
    C_d: float,
    I_e: float,
    P_x_kips: float,
    V_x_kips: float,
    h_sx_in: float,
    beta: float,
    reported_Delta_in: float,
    reported_theta: float,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """ASCE 7-22 §12.8.6 Eq. (12.8-15) Delta=Cd*delta_xe/Ie & §12.8.7 P-Delta theta."""
    Delta_true = C_d * delta_xe_in / I_e
    theta_true = (P_x_kips * Delta_true * I_e) / (V_x_kips * h_sx_in * C_d)
    theta_max = min(0.5 / (beta * C_d), 0.25)
    d_err = abs(reported_Delta_in - Delta_true) / max(Delta_true, 1e-9)
    t_err = abs(reported_theta - theta_true) / max(theta_true, 1e-9)
    ok = (d_err <= rel_tol) and (t_err <= rel_tol) and (theta_true <= theta_max)
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE83_ASCE7_22_DRIFT_PDELTA_FAIL",
        "Delta_true_in": round(Delta_true, 4),
        "theta_true": round(theta_true, 5),
        "theta_max": round(theta_max, 5),
        "detail": (
            f"ASCE 7-22 drift/P-Delta: Delta={reported_Delta_in:.3f} vs {Delta_true:.3f} in, "
            f"theta={reported_theta:.4f} vs {theta_true:.4f} (theta_max={theta_max:.4f})"
        ),
    }


def check_aisc360_block_shear_ubs(
    F_y_ksi: float,
    F_u_ksi: float,
    A_gv_in2: float,
    A_nv_in2: float,
    A_nt_in2: float,
    vertical_bolt_rows: int,
    coped_beam_web: bool,
    reported_phi_Rn_kips: float,
    phi: float = 0.75,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """AISC 360-22 §J4.3 Eq. (J4-5) with U_bs=0.5 for multi-row coped beam webs."""
    U_bs = 0.5 if (coped_beam_web and vertical_bolt_rows >= 2) else 1.0
    shear_term = min(0.60 * F_u_ksi * A_nv_in2, 0.60 * F_y_ksi * A_gv_in2)
    Rn_true = shear_term + U_bs * F_u_ksi * A_nt_in2
    phi_Rn_true = phi * Rn_true
    rel_err = abs(reported_phi_Rn_kips - phi_Rn_true) / max(phi_Rn_true, 1e-9)
    ok = rel_err <= rel_tol
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE83_AISC_BLOCK_SHEAR_UBS_FAIL",
        "U_bs": U_bs,
        "phi_Rn_true_kips": round(phi_Rn_true, 2),
        "reported_phi_Rn_kips": round(reported_phi_Rn_kips, 2),
        "rel_err": round(rel_err, 4),
        "detail": (
            f"AISC 360-22 J4.3 block shear phi*Rn={reported_phi_Rn_kips:.2f} kips vs true "
            f"{phi_Rn_true:.2f} kips (U_bs={U_bs}, rows={vertical_bolt_rows}, coped={coped_beam_web})"
        ),
    }


def run_wave83_interval_nfpa_asme_asce_guard(
    fitting_spec: dict[str, Any] | None = None,
    kfactor_spec: dict[str, Any] | None = None,
    loop_spec: dict[str, Any] | None = None,
    wind_spec: dict[str, Any] | None = None,
    drift_spec: dict[str, Any] | None = None,
    block_shear_spec: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Unified Wave 83 guard runner."""
    checks: list[dict[str, Any]] = []
    if fitting_spec is not None:
        checks.append(check_nfpa13_fitting_eq_length(**fitting_spec))
    if kfactor_spec is not None:
        checks.append(check_nfpa13_kfactor_7psi_floor(**kfactor_spec))
    if loop_spec is not None:
        checks.append(check_asme_b31_3_expansion_loop_sif(**loop_spec))
    if wind_spec is not None:
        checks.append(check_asce7_22_wind_kd_gcpi(**wind_spec))
    if drift_spec is not None:
        checks.append(check_asce7_22_drift_pdelta(**drift_spec))
    if block_shear_spec is not None:
        checks.append(check_aisc360_block_shear_ubs(**block_shear_spec))

    blocking_errors = [c for c in checks if not c.get("ok", False)]
    return {
        "passed": len(blocking_errors) == 0,
        "checks": checks,
        "blocking_errors": blocking_errors,
    }


def run_wave83_selftest() -> dict[str, Any]:
    """Deterministic self-test proving numerical soundness primitives & 6/6 sabotage catches."""
    # 1. Outward interval + Miné affine widening + EFT TwoSum/TwoProd + Order3 trap
    iv = OutwardInterval(1.0, 1.0).add_widened(OutwardInterval(2.0, 2.0))
    assert iv.lo < 3.0 < iv.hi
    s, e = two_sum(1e16, 1.0)
    assert s == 1e16 and e == 1.0
    p, ep = two_prod(1.0 + 2**-26, 1.0 + 2**-26)
    assert abs((p + ep) - (1.0 + 2**-25 + 2**-52)) <= 1e-30
    omega = float(2**53)
    order3 = summation_order_audit([1.0] * 512 + [omega, -omega], boundary=256.0)
    assert not order3["ok"] and order3["exact_fsum"] == 512.0 and order3["boundary_crossed"]

    # 2. Shadow Decimal margin audit + Split Conformal IAS
    sm = shadow_decimal_margin_audit(0.995, "0.995", limit_value=1.0, margin_warn_pct=2.0)
    assert not sm["ok"] and sm["near_boundary"] and sm["margin_pct"] == 0.5
    ias = conformal_ias_budget(0.60, calibration_residuals=[0.05, 0.10, 0.12, 0.15], alpha=0.10, target_confidence=0.99, n_max=16)
    assert 1 <= ias["n_ias"] <= 16 and ias["p_lb"] < 0.60

    # 3. Clean engineering cases (all 6 PASS)
    clean = run_wave83_interval_nfpa_asme_asce_guard(
        fitting_spec={"L_chart_ft": 5.0, "C_actual": 150.0, "d_actual_in": 1.101, "d_ref_in": 1.049, "reported_L_eq_ft": 9.56},
        kfactor_spec={"density_gpm_ft2": 0.10, "area_per_head_ft2": 100.0, "K_factor": 5.6, "reported_P_psi": 7.0, "reported_Q_gpm": 14.816},
        loop_spec={"D_in": 4.5, "L0_ft": 100.0, "delta_T_F": 300.0, "alpha_in_in_F": 6.7e-6, "E_psi": 29e6, "S_c_psi": 20000.0, "S_h_psi": 20000.0, "leg_L_in": 300.0, "elbow_sif": 2.8, "reported_S_E_psi": 29380.8},
        wind_spec={"q_h_psf": 36.13, "K_d": 0.85, "G": 0.85, "C_p": -0.9, "enclosure": "partially_enclosed", "sign_gcpi": 1, "reported_p_psf": -40.38},
        drift_spec={"delta_xe_in": 0.45, "C_d": 5.5, "I_e": 1.0, "P_x_kips": 4500.0, "V_x_kips": 300.0, "h_sx_in": 144.0, "beta": 1.0, "reported_Delta_in": 2.475, "reported_theta": 0.046875},
        block_shear_spec={"F_y_ksi": 50.0, "F_u_ksi": 65.0, "A_gv_in2": 1.350, "A_nv_in2": 0.95625, "A_nt_in2": 0.95625, "vertical_bolt_rows": 2, "coped_beam_web": True, "reported_phi_Rn_kips": 51.28},
    )
    assert clean["passed"], f"Wave 83 clean failed: {clean['blocking_errors']}"

    # 4. Sabotaged engineering cases (all 6 CAUGHT)
    sabotaged = run_wave83_interval_nfpa_asme_asce_guard(
        fitting_spec={"L_chart_ft": 5.0, "C_actual": 150.0, "d_actual_in": 1.101, "d_ref_in": 1.049, "reported_L_eq_ft": 4.51},
        kfactor_spec={"density_gpm_ft2": 0.10, "area_per_head_ft2": 100.0, "K_factor": 5.6, "reported_P_psi": 3.19, "reported_Q_gpm": 10.0},
        loop_spec={"D_in": 4.5, "L0_ft": 100.0, "delta_T_F": 300.0, "alpha_in_in_F": 6.7e-6, "E_psi": 29e6, "S_c_psi": 20000.0, "S_h_psi": 20000.0, "leg_L_in": 177.42, "elbow_sif": 2.8, "reported_S_E_psi": 30000.0},
        wind_spec={"q_h_psf": 36.13, "K_d": 0.85, "G": 0.85, "C_p": -0.9, "enclosure": "partially_enclosed", "sign_gcpi": 1, "reported_p_psf": -29.02},
        drift_spec={"delta_xe_in": 0.45, "C_d": 5.5, "I_e": 1.0, "P_x_kips": 4500.0, "V_x_kips": 300.0, "h_sx_in": 144.0, "beta": 1.0, "reported_Delta_in": 0.45, "reported_theta": 0.0085},
        block_shear_spec={"F_y_ksi": 50.0, "F_u_ksi": 65.0, "A_gv_in2": 1.350, "A_nv_in2": 0.95625, "A_nt_in2": 0.95625, "vertical_bolt_rows": 2, "coped_beam_web": True, "reported_phi_Rn_kips": 74.59},
    )
    caught = [e["code"] for e in sabotaged["blocking_errors"]]
    assert len(caught) == 6, f"Expected 6 catches, got {caught}"
    return {
        "ok": True,
        "wave": 83,
        "version": "v10.70",
        "sabotage_caught": len(caught),
        "caught_codes": caught,
    }


if __name__ == "__main__":
    print(run_wave83_selftest())
