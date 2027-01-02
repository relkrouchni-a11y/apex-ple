"""APEX-HERMES v10.71 — Wave 84 Module:
1. Pure-Python Exact Rational Buckingham-Pi Nullspace & Conservation-Law Verifier:
   - Exact Fraction RREF & integer nullspace basis D*e = 0
     (AI Buckingham arXiv:2611.33961; DTS/DMM arXiv:2603.16437; Lean 4 DimAnalysis arXiv:2509.13142)
   - Exact rational steady-state conservation balance B*x_SI = 0 & affine-offset unit guard
     (motivated by LLM convertible-unit failure rate 8.6%-38.4%, arXiv:2612.28209)
2. Six Net-New Deterministic Engineering Guards (zero overlap with Waves 16-83):
   - IEEE 1584-2018 Table 2 VarCf & governing max(E(I_arc), E(I_arc_min)) check
   - IEEE 1584-2018 Table 7 Enclosure Size Correction Factor CF (Typical Eq.14 vs Shallow Eq.15 reciprocal)
   - NFPA 70E PPE Category, cal/cm^2 vs J/cm^2 (/4.184), >12 cal/cm^2 hood & 2-second escape caveat
   - ASME Section VIII Div. 1 UG-37 corroded nozzle opening reinforcement (CA, f_r1, A_req vs A_avail)
   - ASME Section VIII Div. 1 Mandatory Appendix 2 bolted flange (effective width b, W_m1 vs W_m2 seating)
   - Exact Rational Buckingham-Pi & Conservation-Law Balance guard
"""

from __future__ import annotations

from fractions import Fraction
import math
from typing import Any, Sequence

# ---------------------------------------------------------------------------
# 1. Exact Rational Buckingham-Pi Nullspace & Conservation Balance
# ---------------------------------------------------------------------------

def rref_fraction(rows: Sequence[Sequence[int | float | str | Fraction]]) -> tuple[list[list[Fraction]], list[int]]:
    """Exact rational Reduced Row Echelon Form (zero floating-point drift)."""
    A = [[Fraction(str(x)) if isinstance(x, float) else Fraction(x) for x in r] for r in rows]
    if not A or not A[0]:
        return [], []
    m, n = len(A), len(A[0])
    pivots: list[int] = []
    r = 0
    for c in range(n):
        pivot = next((i for i in range(r, m) if A[i][c] != 0), None)
        if pivot is None:
            continue
        A[r], A[pivot] = A[pivot], A[r]
        pv = A[r][c]
        A[r] = [x / pv for x in A[r]]
        for i in range(m):
            if i != r and A[i][c] != 0:
                factor = A[i][c]
                A[i] = [A[i][j] - factor * A[r][j] for j in range(n)]
        pivots.append(c)
        r += 1
        if r == m:
            break
    return A, pivots


def nullspace_integer_basis(dim_matrix: Sequence[Sequence[int | str | Fraction]]) -> tuple[list[list[int]], int]:
    """Compute exact integer basis for ker(D) via exact Fraction RREF (Buckingham-Pi)."""
    A, pivots = rref_fraction(dim_matrix)
    n = len(dim_matrix[0]) if dim_matrix else 0
    pivot_set = set(pivots)
    free_cols = [c for c in range(n) if c not in pivot_set]
    basis: list[list[int]] = []
    for f in free_cols:
        vec = [Fraction(0)] * n
        vec[f] = Fraction(1)
        for row_idx, pc in enumerate(pivots):
            vec[pc] = -A[row_idx][f]
        denom_lcm = 1
        for x in vec:
            denom_lcm = math.lcm(denom_lcm, x.denominator)
        int_vec = [int(x * denom_lcm) for x in vec]
        g = 0
        for v in int_vec:
            g = math.gcd(g, abs(v))
        if g > 1:
            int_vec = [v // g for v in int_vec]
        basis.append(int_vec)
    return basis, len(pivots)


def check_buckingham_pi_and_balance(
    dim_matrix: Sequence[Sequence[int | str | Fraction]],
    claimed_exponents: Sequence[int | str | Fraction],
    balance_matrix: Sequence[Sequence[int | str | Fraction]] | None = None,
    flux_values_si: Sequence[int | float | str | Fraction] | None = None,
    has_unconverted_affine_unit: bool = False,
) -> dict[str, Any]:
    """Verify D*e == 0 (dimensionless Pi group), B*x_SI == 0 (conservation), and no raw affine units."""
    D = [[Fraction(x) for x in r] for r in dim_matrix]
    e = [Fraction(x) for x in claimed_exponents]
    pi_residual = [sum(D[i][j] * e[j] for j in range(len(e))) for i in range(len(D))]
    pi_ok = all(r == 0 for r in pi_residual)

    bal_ok = True
    bal_residuals: list[str] = []
    if balance_matrix is not None and flux_values_si is not None:
        B = [[Fraction(str(x)) if isinstance(x, float) else Fraction(x) for x in r] for r in balance_matrix]
        x = [Fraction(str(v)) if isinstance(v, float) else Fraction(v) for v in flux_values_si]
        res = [sum(B[i][j] * x[j] for j in range(len(x))) for i in range(len(B))]
        bal_ok = all(r == 0 for r in res)
        bal_residuals = [str(r) for r in res]

    ok = pi_ok and bal_ok and (not has_unconverted_affine_unit)
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE84_BUCKINGHAM_PI_BALANCE_FAIL",
        "pi_residual": [str(r) for r in pi_residual],
        "balance_residuals": bal_residuals,
        "affine_violation": has_unconverted_affine_unit,
        "detail": (
            f"Dimensional/conservation check: pi_ok={pi_ok} (res={pi_residual}), "
            f"bal_ok={bal_ok} (res={bal_residuals}), affine_violation={has_unconverted_affine_unit}"
        ),
    }


def build_dimensional_repair_hint(findings: Sequence[dict[str, Any]]) -> str:
    """Compact live hint for serve.py repair prompts when unit/dimension/balance issues appear."""
    unit_hits = sum(
        1 for f in findings
        if any(tok in f"{f.get('code', '')} {f.get('detail', '')}".lower()
               for tok in ("unit", "dim", "cal", "joule", "psi", "bar", "mm", "inch", "balance", "pi"))
    )
    if unit_hits == 0:
        return "DIM_CHECK(unit_flags=0): maintain exact SI/US unit tags & affine-offset separation (K vs C, psia vs psig)"
    return (
        f"DIM_CHECK(unit_flags={unit_hits}): enforce exact Buckingham-Pi homogeneity (D*e=0), "
        "exact rational unit conversion (no float drift), and verify affine offsets (K vs C, psia vs psig)"
    )


# ---------------------------------------------------------------------------
# 2. IEEE 1584-2018 Arc Flash & NFPA 70E Guards
# ---------------------------------------------------------------------------

_IEEE1584_VARCF_TABLE2: dict[str, tuple[float, ...]] = {
    "VCB":  (0.0, -1.4269e-6, 8.3137e-5, -0.0019382, 0.022366, -0.12645, 0.30226),
    "VCBB": (1.138e-6, -6.0287e-5, 0.0012758, -0.013778, 0.080217, -0.24066, 0.33524),
    "HCB":  (0.0, -3.097e-6, 0.00016405, -0.0033609, 0.033308, -0.16182, 0.34627),
    "VOA":  (9.5606e-7, -5.1543e-5, 0.0011161, -0.01242, 0.075125, -0.23584, 0.33696),
    "HOA":  (0.0, -3.1555e-6, 0.0001682, -0.0034607, 0.034124, -0.1599, 0.34629),
}

_IEEE1584_CF_TABLE7: dict[tuple[str, str], tuple[float, float, float]] = {
    ("typical", "VCB"):  (-0.000302, 0.03441, 0.4325),
    ("typical", "VCBB"): (-0.0002976, 0.032, 0.479),
    ("typical", "HCB"):  (-0.0001923, 0.01935, 0.6899),
    ("shallow", "VCB"):  (0.002222, -0.02556, 0.6222),
    ("shallow", "VCBB"): (-0.002778, 0.1194, -0.2778),
    ("shallow", "HCB"):  (-0.0005556, 0.03722, 0.4778),
}


def ieee1584_varcf_multiplier(electrode_config: str, v_oc_kv: float) -> float:
    """IEEE 1584-2018 Eq. (2) Table 2: return (1 - 0.5 * VarCf)."""
    k1, k2, k3, k4, k5, k6, k7 = _IEEE1584_VARCF_TABLE2[electrode_config.upper()]
    v = float(v_oc_kv)
    var_cf = (((((k1 * v + k2) * v + k3) * v + k4) * v + k5) * v + k6) * v + k7
    return 1.0 - 0.5 * var_cf


def check_ieee1584_iarc_min_governing(
    electrode_config: str,
    v_oc_kv: float,
    I_arc_kA: float,
    E_full_cal_cm2: float,
    E_min_cal_cm2: float,
    AFB_full_mm: float,
    AFB_min_mm: float,
    reported_I_arc_min_kA: float,
    reported_E_cal_cm2: float,
    reported_AFB_mm: float,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """IEEE 1584-2018 §4.5: enforce Table 2 I_arc_min and max(full, reduced) for E and AFB."""
    mult = ieee1584_varcf_multiplier(electrode_config, v_oc_kv)
    I_min_true = I_arc_kA * mult
    E_gov = max(E_full_cal_cm2, E_min_cal_cm2)
    AFB_gov = max(AFB_full_mm, AFB_min_mm)
    i_err = abs(reported_I_arc_min_kA - I_min_true) / max(I_min_true, 1e-9)
    e_err = abs(reported_E_cal_cm2 - E_gov) / max(E_gov, 1e-9)
    a_err = abs(reported_AFB_mm - AFB_gov) / max(AFB_gov, 1e-9)
    ok = (i_err <= rel_tol) and (e_err <= rel_tol) and (a_err <= rel_tol)
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE84_IEEE1584_IARC_MIN_GOVERNING_FAIL",
        "I_arc_min_true_kA": round(I_min_true, 4),
        "E_governing_cal_cm2": round(E_gov, 3),
        "AFB_governing_mm": round(AFB_gov, 1),
        "detail": (
            f"IEEE 1584-2018 governing check: E={reported_E_cal_cm2:.3f} vs {E_gov:.3f} cal/cm^2, "
            f"AFB={reported_AFB_mm:.1f} vs {AFB_gov:.1f} mm, I_arc_min={reported_I_arc_min_kA:.3f} vs {I_min_true:.3f} kA"
        ),
    }


def check_ieee1584_enclosure_cf(
    electrode_config: str,
    v_oc_kv: float,
    H_mm: float,
    W_mm: float,
    depth_mm: float,
    reported_CF: float,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """IEEE 1584-2018 Table 7 Eq. (14)-(15): Typical vs Shallow reciprocal CF."""
    ec = electrode_config.upper()
    if ec in ("VOA", "HOA"):
        cf_true = 1.0
        box_type = "open"
    else:
        is_shallow = (v_oc_kv < 0.600) and (H_mm < 508.0) and (W_mm < 508.0) and (depth_mm <= 203.2)
        box_type = "shallow" if is_shallow else "typical"
        ees_in = ((H_mm + W_mm) / 2.0) / 25.4
        if not is_shallow:
            ees_in = max(ees_in, 20.0)
        b1, b2, b3 = _IEEE1584_CF_TABLE7[(box_type, ec)]
        poly = b1 * (ees_in ** 2) + b2 * ees_in + b3
        cf_true = (1.0 / poly) if is_shallow else poly
    rel_err = abs(reported_CF - cf_true) / max(cf_true, 1e-9)
    ok = rel_err <= rel_tol
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE84_IEEE1584_SHALLOW_CF_RECIPROCAL_FAIL",
        "box_type": box_type,
        "CF_true": round(cf_true, 4),
        "reported_CF": round(reported_CF, 4),
        "detail": f"IEEE 1584-2018 {box_type} {ec} CF={reported_CF:.4f} vs true {cf_true:.4f}",
    }


def check_nfpa70e_ppe_and_unit(
    E_J_cm2: float,
    reported_E_cal_cm2: float,
    reported_ppe_category: int,
    arc_hood_specified: bool,
    restricted_escape_path: bool = False,
    two_second_cap_applied: bool = False,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """NFPA 70E PPE Category, J/cm^2 -> cal/cm^2 (/4.184), >12 cal/cm^2 hood, & 2-sec escape caveat."""
    E_cal_true = E_J_cm2 / 4.184
    if E_cal_true < 1.2:
        req_cat = 0
    elif E_cal_true <= 4.0:
        req_cat = 1
    elif E_cal_true <= 8.0:
        req_cat = 2
    elif E_cal_true <= 25.0:
        req_cat = 3
    elif E_cal_true <= 40.0:
        req_cat = 4
    else:
        req_cat = 5  # >40 cal/cm^2: Do Not Work Energized

    unit_ok = abs(reported_E_cal_cm2 - E_cal_true) / max(E_cal_true, 1e-9) <= rel_tol
    cat_ok = reported_ppe_category == req_cat
    hood_ok = (E_cal_true <= 12.0) or arc_hood_specified
    escape_ok = not (restricted_escape_path and two_second_cap_applied)
    ok = unit_ok and cat_ok and hood_ok and escape_ok
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE84_NFPA70E_PPE_AND_UNIT_FAIL",
        "E_cal_true": round(E_cal_true, 3),
        "required_ppe_category": req_cat,
        "detail": (
            f"NFPA 70E check: E={reported_E_cal_cm2:.3f} vs {E_cal_true:.3f} cal/cm^2, "
            f"PPE Cat={reported_ppe_category} vs {req_cat}, hood_ok={hood_ok}, escape_ok={escape_ok}"
        ),
    }


# ---------------------------------------------------------------------------
# 3. ASME Section VIII Div. 1 UG-37 & Mandatory Appendix 2 Flange Guards
# ---------------------------------------------------------------------------

def check_asme_ug37_corroded_reinforcement(
    P_psi: float,
    R_shell_new_in: float,
    t_shell_new_in: float,
    S_v_psi: float,
    OD_nozzle_in: float,
    t_nozzle_new_in: float,
    S_n_psi: float,
    CA_in: float,
    h_inward_new_in: float,
    leg_41_in: float,
    leg_43_in: float,
    reported_A_req_in2: float,
    reported_A_avail_in2: float,
    F: float = 1.0,
    E_1: float = 1.0,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """ASME Section VIII Div. 1 UG-37 corroded nozzle opening reinforcement (CA + f_r1)."""
    t_c = t_shell_new_in - CA_in
    t_nc = t_nozzle_new_in - CA_in
    R_c = R_shell_new_in + CA_in
    d_new = OD_nozzle_in - 2.0 * t_nozzle_new_in
    d_c = d_new + 2.0 * CA_in
    R_nc = d_c / 2.0
    t_ic = max(0.0, t_nozzle_new_in - 2.0 * CA_in)

    t_r = (P_psi * R_c) / (S_v_psi * 1.0 - 0.6 * P_psi)
    t_rn = (P_psi * R_nc) / (S_n_psi * 1.0 - 0.6 * P_psi)
    f_r1 = min(1.0, S_n_psi / S_v_psi)
    f_r2 = f_r1

    A_req = d_c * t_r * F + 2.0 * t_nc * t_r * F * (1.0 - f_r1)
    A_1a = d_c * (E_1 * t_c - F * t_r) - 2.0 * t_nc * (E_1 * t_c - F * t_r) * (1.0 - f_r1)
    A_1b = 2.0 * (t_c + t_nc) * (E_1 * t_c - F * t_r) - 2.0 * t_nc * (E_1 * t_c - F * t_r) * (1.0 - f_r1)
    A_1 = max(A_1a, A_1b)
    A_2 = min(5.0 * (t_nc - t_rn) * f_r2 * t_c, 2.0 * (t_nc - t_rn) * (2.5 * t_nc) * f_r2)
    h_eff = min(max(0.0, h_inward_new_in - CA_in), 2.5 * t_c, 2.5 * t_ic)
    A_3 = 2.0 * h_eff * t_ic * f_r2
    A_41 = (leg_41_in ** 2) * f_r2
    A_43 = (leg_43_in ** 2) * f_r2
    A_avail = A_1 + A_2 + A_3 + A_41 + A_43

    req_err = abs(reported_A_req_in2 - A_req) / max(A_req, 1e-9)
    avail_err = abs(reported_A_avail_in2 - A_avail) / max(A_avail, 1e-9)
    ok = (req_err <= rel_tol) and (avail_err <= rel_tol)
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE84_ASME_UG37_CORRODED_AREA_FAIL",
        "A_req_true_in2": round(A_req, 4),
        "A_avail_true_in2": round(A_avail, 4),
        "reinforcement_passes": A_avail >= A_req,
        "detail": (
            f"ASME UG-37 corroded: A_req={reported_A_req_in2:.4f} vs {A_req:.4f} in^2, "
            f"A_avail={reported_A_avail_in2:.4f} vs {A_avail:.4f} in^2 (d_c={d_c:.3f} in, f_r1={f_r1:.4f})"
        ),
    }


def check_asme_app2_flange_bolt_area(
    OD_gasket_in: float,
    ID_gasket_in: float,
    P_psi: float,
    m_factor: float,
    y_psi: float,
    S_b_psi: float,
    S_a_psi: float,
    reported_b_in: float,
    reported_A_m_in2: float,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """ASME Section VIII Div. 1 Mandatory Appendix 2: effective b, W_m1 vs W_m2, A_m = max(A_m1, A_m2)."""
    N = (OD_gasket_in - ID_gasket_in) / 2.0
    b_0 = N / 2.0
    if b_0 <= 0.25:
        b_true = b_0
        G = (OD_gasket_in + ID_gasket_in) / 2.0
    else:
        b_true = 0.5 * math.sqrt(b_0)
        G = OD_gasket_in - 2.0 * b_true

    H = 0.785 * (G ** 2) * P_psi
    H_p = 2.0 * b_true * math.pi * G * m_factor * P_psi
    W_m1 = H + H_p
    W_m2 = math.pi * b_true * G * y_psi
    A_m1 = W_m1 / S_b_psi
    A_m2 = W_m2 / S_a_psi
    A_m_true = max(A_m1, A_m2)

    b_err = abs(reported_b_in - b_true) / max(b_true, 1e-9)
    am_err = abs(reported_A_m_in2 - A_m_true) / max(A_m_true, 1e-9)
    ok = (b_err <= rel_tol) and (am_err <= rel_tol)
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE84_ASME_APP2_GASKET_SEATING_FAIL",
        "b_true_in": round(b_true, 4),
        "G_in": round(G, 4),
        "W_m1_lbf": round(W_m1, 2),
        "W_m2_lbf": round(W_m2, 2),
        "A_m_true_in2": round(A_m_true, 4),
        "detail": (
            f"ASME App.2 flange: b={reported_b_in:.4f} vs {b_true:.4f} in, "
            f"A_m={reported_A_m_in2:.4f} vs {A_m_true:.4f} in^2 (W_m1={W_m1:.1f}, W_m2={W_m2:.1f} lbf)"
        ),
    }


def run_wave84_buckingham_ieee1584_ug37_guard(
    pi_spec: dict[str, Any] | None = None,
    iarc_spec: dict[str, Any] | None = None,
    cf_spec: dict[str, Any] | None = None,
    ppe_spec: dict[str, Any] | None = None,
    ug37_spec: dict[str, Any] | None = None,
    flange_spec: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Unified Wave 84 guard runner."""
    checks: list[dict[str, Any]] = []
    if pi_spec is not None:
        checks.append(check_buckingham_pi_and_balance(**pi_spec))
    if iarc_spec is not None:
        checks.append(check_ieee1584_iarc_min_governing(**iarc_spec))
    if cf_spec is not None:
        checks.append(check_ieee1584_enclosure_cf(**cf_spec))
    if ppe_spec is not None:
        checks.append(check_nfpa70e_ppe_and_unit(**ppe_spec))
    if ug37_spec is not None:
        checks.append(check_asme_ug37_corroded_reinforcement(**ug37_spec))
    if flange_spec is not None:
        checks.append(check_asme_app2_flange_bolt_area(**flange_spec))

    blocking_errors = [c for c in checks if not c.get("ok", False)]
    return {
        "passed": len(blocking_errors) == 0,
        "checks": checks,
        "blocking_errors": blocking_errors,
    }


def run_wave84_selftest() -> dict[str, Any]:
    """Deterministic self-test proving exact rational Buckingham-Pi & 6/6 sabotage catches."""
    # Fluid dynamics [rho, v, L, mu, g] over [M, L, T]
    D_fluid = [
        [1, 0, 0, 1, 0],
        [-3, 1, 1, -1, 1],
        [0, -1, 0, -1, -2],
    ]
    basis, rank = nullspace_integer_basis(D_fluid)
    assert rank == 3 and len(basis) == 2

    clean = run_wave84_buckingham_ieee1584_ug37_guard(
        pi_spec={
            "dim_matrix": D_fluid,
            "claimed_exponents": [-1, -1, -1, 1, 0],
            "balance_matrix": [[1, -1, -1]],
            "flux_values_si": [10, 6, 4],
            "has_unconverted_affine_unit": False,
        },
        iarc_spec={
            "electrode_config": "VCB",
            "v_oc_kv": 0.48,
            "I_arc_kA": 28.793,
            "E_full_cal_cm2": 2.769,
            "E_min_cal_cm2": 12.705,
            "AFB_full_mm": 1029.0,
            "AFB_min_mm": 2669.0,
            "reported_I_arc_min_kA": 25.244,
            "reported_E_cal_cm2": 12.705,
            "reported_AFB_mm": 2669.0,
        },
        cf_spec={
            "electrode_config": "VCB",
            "v_oc_kv": 0.48,
            "H_mm": 355.6,
            "W_mm": 304.8,
            "depth_mm": 203.2,
            "reported_CF": 1.5028,
        },
        ppe_spec={
            "E_J_cm2": 53.156,
            "reported_E_cal_cm2": 12.705,
            "reported_ppe_category": 3,
            "arc_hood_specified": True,
            "restricted_escape_path": True,
            "two_second_cap_applied": False,
        },
        ug37_spec={
            "P_psi": 250.0,
            "R_shell_new_in": 30.0,
            "t_shell_new_in": 0.750,
            "S_v_psi": 20000.0,
            "OD_nozzle_in": 10.750,
            "t_nozzle_new_in": 0.500,
            "S_n_psi": 17100.0,
            "CA_in": 0.125,
            "h_inward_new_in": 0.500,
            "leg_41_in": 0.375,
            "leg_43_in": 0.250,
            "reported_A_req_in2": 3.8353,
            "reported_A_avail_in2": 3.2461,
        },
        flange_spec={
            "OD_gasket_in": 15.00,
            "ID_gasket_in": 13.50,
            "P_psi": 150.0,
            "m_factor": 3.00,
            "y_psi": 10000.0,
            "S_b_psi": 25000.0,
            "S_a_psi": 25000.0,
            "reported_b_in": 0.3062,
            "reported_A_m_in2": 5.5359,
        },
    )
    assert clean["passed"], f"Wave 84 clean failed: {clean['blocking_errors']}"

    sabotaged = run_wave84_buckingham_ieee1584_ug37_guard(
        pi_spec={
            "dim_matrix": D_fluid,
            "claimed_exponents": [-1, -1, 0, 1, 0],
            "balance_matrix": [[1, -1, -1]],
            "flux_values_si": [10, 6, 3],
            "has_unconverted_affine_unit": True,
        },
        iarc_spec={
            "electrode_config": "VCB",
            "v_oc_kv": 0.48,
            "I_arc_kA": 28.793,
            "E_full_cal_cm2": 2.769,
            "E_min_cal_cm2": 12.705,
            "AFB_full_mm": 1029.0,
            "AFB_min_mm": 2669.0,
            "reported_I_arc_min_kA": 25.244,
            "reported_E_cal_cm2": 2.769,
            "reported_AFB_mm": 1029.0,
        },
        cf_spec={
            "electrode_config": "VCB",
            "v_oc_kv": 0.48,
            "H_mm": 355.6,
            "W_mm": 304.8,
            "depth_mm": 203.2,
            "reported_CF": 0.6654,
        },
        ppe_spec={
            "E_J_cm2": 53.156,
            "reported_E_cal_cm2": 3.036,
            "reported_ppe_category": 1,
            "arc_hood_specified": False,
            "restricted_escape_path": True,
            "two_second_cap_applied": True,
        },
        ug37_spec={
            "P_psi": 250.0,
            "R_shell_new_in": 30.0,
            "t_shell_new_in": 0.750,
            "S_v_psi": 20000.0,
            "OD_nozzle_in": 10.750,
            "t_nozzle_new_in": 0.500,
            "S_n_psi": 17100.0,
            "CA_in": 0.125,
            "h_inward_new_in": 0.500,
            "leg_41_in": 0.375,
            "leg_43_in": 0.250,
            "reported_A_req_in2": 3.7387,
            "reported_A_avail_in2": 5.0909,
        },
        flange_spec={
            "OD_gasket_in": 15.00,
            "ID_gasket_in": 13.50,
            "P_psi": 150.0,
            "m_factor": 3.00,
            "y_psi": 10000.0,
            "S_b_psi": 25000.0,
            "S_a_psi": 25000.0,
            "reported_b_in": 0.3062,
            "reported_A_m_in2": 1.4732,
        },
    )
    caught = [e["code"] for e in sabotaged["blocking_errors"]]
    assert len(caught) == 6, f"Expected 6 catches, got {caught}"
    return {
        "ok": True,
        "wave": 84,
        "version": "v10.71",
        "sabotage_caught": len(caught),
        "caught_codes": caught,
    }


if __name__ == "__main__":
    print(run_wave84_selftest())
