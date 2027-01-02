"""
APEX-HERMES v10.24 — Wave 38: Power Quality (IEEE 519-2022 & PFC Resonance),
Open-Channel Hydraulics (Belanger Jump, USBR/ISO 1438 Weirs, Specific Energy),
and Pure-Python AST/Runtime Numeric & Invariant Auditing + Markov Verify Budgeter.

Pure Python stdlib only — zero external dependencies, deterministic, sub-millisecond.
Grounded in non-Kaggle sources (2025-2026):
  - IEEE 519-2022 Tables 1 & 2 (Comsys, Keentel, ABB Tech Note 158, Elspec)
  - USBR EM-25, USBR Water Measurement Manual Ch. 7 §9, HEC-RAS v6.4.1, ISO 1438
  - Green CI, Swallowed Errors (arXiv:2612.02421v1)
  - LLM Agents as Suppliers of Physical System Models (arXiv:2610.25019v1)
  - Agentic Property-Based Testing (arXiv:2510.09907v1, NeurIPS 2025)
  - Verification Loops in Agentic Workflows (arXiv:2612.35337v1)
"""

from __future__ import annotations

import ast
import contextlib
import io
import math
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple


# =============================================================================
# 1. Power Quality — IEEE 519-2022 (Tables 1 & 2) & PFC Harmonic Resonance
# =============================================================================

def verify_ieee519_voltage(
    v_pcc_kv: float,
    indiv_harmonics_pct: Dict[int, float],
    thd_v_pct: Optional[float] = None,
    is_hvdc: bool = False,
) -> Dict[str, Any]:
    """Verify IEEE 519-2022 Table 1 voltage distortion limits at PCC."""
    errors: List[str] = []
    warnings: List[str] = []

    if v_pcc_kv <= 0:
        return {"pass": False, "errors": ["IEEE519_INVALID_VPCC: v_pcc_kv must be > 0"], "warnings": []}

    if v_pcc_kv <= 1.0:
        indiv_lim, thd_lim = 5.0, 8.0
    elif v_pcc_kv <= 69.0:
        indiv_lim, thd_lim = 3.0, 5.0
    elif v_pcc_kv <= 161.0:
        indiv_lim, thd_lim = 1.5, 2.5
    else:
        indiv_lim, thd_lim = 1.0, (2.0 if is_hvdc else 1.5)

    computed_thd = math.sqrt(sum(v * v for v in indiv_harmonics_pct.values())) if indiv_harmonics_pct else 0.0
    thd_check = thd_v_pct if thd_v_pct is not None else computed_thd

    for h, val in sorted(indiv_harmonics_pct.items()):
        if val > indiv_lim + 1e-9:
            errors.append(f"IEEE519_V_INDIV_EXCEEDED: h={h} ({val:.2f}% > {indiv_lim:.2f}%)")

    if thd_check > thd_lim + 1e-9:
        errors.append(f"IEEE519_V_THD_EXCEEDED: THD_V={thd_check:.2f}% > {thd_lim:.2f}%")

    if thd_v_pct is not None and indiv_harmonics_pct:
        if abs(thd_v_pct - computed_thd) > max(0.25, 0.05 * max(computed_thd, 1e-6)):
            warnings.append(
                f"IEEE519_V_THD_MISMATCH: reported={thd_v_pct:.2f}% vs RSS={computed_thd:.2f}%"
            )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "limits": {"indiv_pct": indiv_lim, "thd_pct": thd_lim},
        "computed_thd_v_pct": round(computed_thd, 4),
    }


def _ieee519_table2_band_limits(isc_over_il: float) -> Tuple[Tuple[float, float, float, float, float], float]:
    """Return ((3<=h<11, 11<=h<17, 17<=h<23, 23<=h<35, 35<=h<=50), tdd_limit) in % of I_L."""
    if isc_over_il < 20.0:
        return (4.0, 2.0, 1.5, 0.6, 0.3), 5.0
    if isc_over_il < 50.0:
        return (7.0, 3.5, 2.5, 1.0, 0.5), 8.0
    if isc_over_il < 100.0:
        return (10.0, 4.5, 4.0, 1.5, 0.7), 12.0
    if isc_over_il < 1000.0:
        return (12.0, 5.5, 5.0, 2.0, 1.0), 15.0
    return (15.0, 7.0, 6.0, 2.5, 1.4), 20.0


def verify_ieee519_current_tdd(
    i_sc_a: float,
    i_l_a: float,
    harmonics_a: Dict[int, float],
    i_1_a: Optional[float] = None,
    reported_tdd_pct: Optional[float] = None,
    ibr_der_frac: float = 0.0,
) -> Dict[str, Any]:
    """
    Verify IEEE 519-2022 Table 2 current distortion limits (120 V - 69 kV).
    Enforces:
      - 2022 even-harmonic rule: 50% of odd limit for h <= 6, 100% for h > 6
      - THD_I vs TDD silent trap guard (light-load I_1 << I_L false-FAIL)
      - IBR/DER >= 10% scope handoff warning (IEEE 1547-2018 / IEEE 2800-2022)
    """
    errors: List[str] = []
    warnings: List[str] = []

    if i_sc_a <= 0 or i_l_a <= 0:
        return {"pass": False, "errors": ["IEEE519_INVALID_CURRENT: i_sc_a and i_l_a must be > 0"], "warnings": []}

    isc_il = i_sc_a / i_l_a
    bands, tdd_lim = _ieee519_table2_band_limits(isc_il)

    if ibr_der_frac >= 0.10:
        warnings.append(
            f"IBR_DER_IEEE1547_2800_SCOPE: DER/IBR fraction {ibr_der_frac:.2%} >= 10%; apply IEEE 1547-2018 / 2800-2022"
        )

    i_h_rms = math.sqrt(sum(val * val for val in harmonics_a.values()))
    tdd_pct = 100.0 * i_h_rms / i_l_a
    thd_i_pct = (100.0 * i_h_rms / i_1_a) if (i_1_a is not None and i_1_a > 0) else None

    for h, i_h in sorted(harmonics_a.items()):
        if h < 2 or h > 50:
            continue
        if h < 11:
            odd_lim = bands[0]
        elif h < 17:
            odd_lim = bands[1]
        elif h < 23:
            odd_lim = bands[2]
        elif h < 35:
            odd_lim = bands[3]
        else:
            odd_lim = bands[4]

        # IEEE 519-2022 even harmonic rule: 50% for h <= 6, 100% for h > 6
        if h % 2 == 0:
            lim = odd_lim * (0.50 if h <= 6 else 1.00)
        else:
            lim = odd_lim

        pct_il = 100.0 * i_h / i_l_a
        if pct_il > lim + 1e-9:
            errors.append(f"IEEE519_I_INDIV_EXCEEDED: h={h} ({pct_il:.2f}% of I_L > {lim:.2f}%)")

    if tdd_pct > tdd_lim + 1e-9:
        errors.append(f"IEEE519_TDD_EXCEEDED: TDD={tdd_pct:.2f}% > {tdd_lim:.2f}%")

    # Catch the silent THD_I-vs-TDD confusion trap
    if reported_tdd_pct is not None:
        diff_tdd = abs(reported_tdd_pct - tdd_pct)
        if diff_tdd > max(0.25, 0.03 * max(tdd_pct, 1e-6)):
            if thd_i_pct is not None and abs(reported_tdd_pct - thd_i_pct) <= max(0.5, 0.05 * max(thd_i_pct, 1e-6)):
                errors.append(
                    f"IEEE519_THD_INSTEAD_OF_TDD_TRAP: reported={reported_tdd_pct:.2f}% matches THD_I={thd_i_pct:.2f}% "
                    f"(normalized to light-load I_1={i_1_a}A) instead of TDD={tdd_pct:.2f}% (normalized to I_L={i_l_a}A)"
                )
            else:
                errors.append(
                    f"IEEE519_TDD_REPORT_MISMATCH: reported={reported_tdd_pct:.2f}% vs true TDD={tdd_pct:.2f}%"
                )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "isc_over_il": round(isc_il, 3),
        "tdd_pct": round(tdd_pct, 4),
        "tdd_limit_pct": tdd_lim,
        "thd_i_pct": round(thd_i_pct, 4) if thd_i_pct is not None else None,
    }


def verify_pfc_and_resonance(
    p_kw: float,
    pf_initial: float,
    pf_target: float,
    mva_sc: float,
    mvar_cap: Optional[float] = None,
    detuning_pct: Optional[float] = None,
    reported_qc_kvar: Optional[float] = None,
    reported_hr: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Verify power-factor correction capacitor sizing Q_c = P*(tan(phi1) - tan(phi2)),
    parallel harmonic resonance order h_r = sqrt(MVA_sc / MVAR_cap), and detuned reactor tuning.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not (0.0 < pf_initial < 1.0 and 0.0 < pf_target <= 1.0 and pf_target >= pf_initial):
        return {"pass": False, "errors": ["PFC_INVALID_PF_RANGE"], "warnings": []}
    if p_kw <= 0 or mva_sc <= 0:
        return {"pass": False, "errors": ["PFC_INVALID_POWER_OR_MVASC"], "warnings": []}

    phi1 = math.acos(pf_initial)
    phi2 = math.acos(pf_target)
    qc_kvar = p_kw * (math.tan(phi1) - math.tan(phi2))
    mvar_used = mvar_cap if (mvar_cap is not None and mvar_cap > 0) else (qc_kvar / 1000.0)
    h_r = math.sqrt(mva_sc / mvar_used)

    if reported_qc_kvar is not None:
        if abs(reported_qc_kvar - qc_kvar) / max(qc_kvar, 1e-6) > 0.02:
            errors.append(f"PFC_QC_MISMATCH: reported={reported_qc_kvar:.2f} kVAR vs true={qc_kvar:.2f} kVAR")

    if reported_hr is not None:
        if abs(reported_hr - h_r) / max(h_r, 1e-6) > 0.02:
            errors.append(f"PFC_HR_MISMATCH: reported={reported_hr:.3f} vs true={h_r:.3f}")

    danger_harmonics = [h for h in (5, 7, 11, 13) if abs(h_r - h) <= 0.5]
    h_t = None
    vc_vs = None

    if detuning_pct is not None:
        if not (0.0 < detuning_pct < 50.0):
            errors.append(f"PFC_INVALID_DETUNING_PCT: {detuning_pct}")
        else:
            p_frac = detuning_pct / 100.0
            h_t = 1.0 / math.sqrt(p_frac)
            vc_vs = 1.0 / (1.0 - p_frac)
            if h_t >= 4.5:
                errors.append(f"PFC_DETUNED_TUNING_TOO_HIGH: h_t={h_t:.2f} >= 4.5 (risk near 5th harmonic)")
    elif danger_harmonics:
        errors.append(
            f"PFC_PARALLEL_RESONANCE_DANGER: h_r={h_r:.3f} within +/-0.5 of characteristic harmonic(s) {danger_harmonics} without detuned reactor"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "qc_kvar": round(qc_kvar, 3),
        "h_r": round(h_r, 4),
        "danger_harmonics": danger_harmonics,
        "detuned_h_t": round(h_t, 3) if h_t is not None else None,
        "cap_voltage_rise_ratio": round(vc_vs, 4) if vc_vs is not None else None,
    }


# =============================================================================
# 2. Open-Channel Hydraulics — Belanger Jump, USBR/ISO 1438 Weirs, Specific Energy
# =============================================================================

def _solve_alternate_depths_bisect(q_unit: float, energy_e: float, g: float) -> Tuple[float, float, float, float]:
    """Return (y_c, e_min, y_sup, y_sub) using exact pure-stdlib bisection."""
    yc = (q_unit * q_unit / g) ** (1.0 / 3.0)
    e_min = 1.5 * yc

    def f(y: float) -> float:
        return y + (q_unit * q_unit) / (2.0 * g * y * y) - energy_e

    # Supercritical root in (0, yc)
    lo, hi = 1e-9, yc
    while f(lo) < 0 and lo > 1e-15:
        lo *= 0.1
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if f(mid) > 0:
            lo = mid
        else:
            hi = mid
    y_sup = 0.5 * (lo + hi)

    # Subcritical root in (yc, energy_e)
    lo2, hi2 = yc, energy_e
    for _ in range(100):
        mid = 0.5 * (lo2 + hi2)
        if f(mid) < 0:
            lo2 = mid
        else:
            hi2 = mid
    y_sub = 0.5 * (lo2 + hi2)
    return yc, e_min, y_sup, y_sub


def verify_hydraulic_jump_belanger(
    y1: float,
    v1: float,
    g: float = 9.81,
    reported_y2: Optional[float] = None,
    reported_delta_e: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Verify rectangular hydraulic jump via Belanger momentum equation.
    Catches subcritical Fr1 <= 1 and the classic E1=E2 alternate-depth trap (+88% error).
    """
    errors: List[str] = []
    warnings: List[str] = []

    if y1 <= 0 or v1 <= 0 or g <= 0:
        return {"pass": False, "errors": ["HYDRAULIC_JUMP_INVALID_INPUT"], "warnings": []}

    fr1 = v1 / math.sqrt(g * y1)
    if fr1 <= 1.0:
        return {
            "pass": False,
            "errors": [f"HYDRAULIC_JUMP_SUBCRITICAL_REJECT: Fr1={fr1:.4f} <= 1.0 (jump impossible)"],
            "warnings": [],
            "fr1": round(fr1, 4),
        }

    y2 = 0.5 * y1 * (math.sqrt(1.0 + 8.0 * fr1 * fr1) - 1.0)
    delta_e = ((y2 - y1) ** 3) / (4.0 * y1 * y2)

    if fr1 <= 1.7:
        jump_class = "undular"
    elif fr1 <= 2.5:
        jump_class = "weak"
    elif fr1 <= 4.5:
        jump_class = "oscillating"
    elif fr1 <= 9.0:
        jump_class = "steady"
    else:
        jump_class = "strong"

    # Compute erroneous alternate depth (E1 = E2) for trap detection
    q_unit = v1 * y1
    e1 = y1 + (v1 * v1) / (2.0 * g)
    _, _, _, y2_alt = _solve_alternate_depths_bisect(q_unit, e1, g)

    if reported_y2 is not None:
        rel_err = abs(reported_y2 - y2) / y2
        if rel_err > 0.02:
            if abs(reported_y2 - y2_alt) / y2_alt <= 0.03:
                errors.append(
                    f"HYDRAULIC_JUMP_ALT_DEPTH_E1_EQ_E2_TRAP: reported y2={reported_y2:.4f} matches "
                    f"energy-conserving alternate depth {y2_alt:.4f} instead of Belanger sequent depth {y2:.4f}"
                )
            else:
                errors.append(f"HYDRAULIC_JUMP_Y2_MISMATCH: reported={reported_y2:.4f} vs Belanger={y2:.4f}")

    if reported_delta_e is not None:
        if abs(reported_delta_e - delta_e) / max(delta_e, 1e-6) > 0.03:
            errors.append(f"HYDRAULIC_JUMP_DELTA_E_MISMATCH: reported={reported_delta_e:.4f} vs true={delta_e:.4f}")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "fr1": round(fr1, 4),
        "y2": round(y2, 4),
        "y2_alt_trap_ref": round(y2_alt, 4),
        "delta_e": round(delta_e, 4),
        "jump_class": jump_class,
    }


def verify_weir_discharge(
    weir_type: str,
    head: float,
    length: Optional[float] = None,
    units: str = "SI",
    n_contractions: int = 0,
    cd: Optional[float] = None,
    theta_deg: float = 90.0,
    reported_q: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Verify USBR / ISO 1438 weir discharge (broad_crested, francis_rectangular, v_notch).
    Detects the silent SI-vs-US empirical coefficient trap (1.8113x / +81.8% error).
    """
    errors: List[str] = []
    warnings: List[str] = []
    u = units.upper()
    if u not in ("SI", "US") or head <= 0:
        return {"pass": False, "errors": ["WEIR_INVALID_UNITS_OR_HEAD"], "warnings": []}

    g = 9.81 if u == "SI" else 32.174
    g_other = 32.174 if u == "SI" else 9.81
    wtype = weir_type.lower()

    if wtype == "broad_crested":
        if length is None or length <= 0:
            return {"pass": False, "errors": ["WEIR_MISSING_LENGTH"], "warnings": []}
        cw = ((2.0 / 3.0) ** 1.5) * math.sqrt(g)
        cw_other = ((2.0 / 3.0) ** 1.5) * math.sqrt(g_other)
        q = cw * length * (head ** 1.5)
        q_other = cw_other * length * (head ** 1.5)
    elif wtype == "francis_rectangular":
        if length is None or length <= 0:
            return {"pass": False, "errors": ["WEIR_MISSING_LENGTH"], "warnings": []}
        if head / length > (1.0 / 3.0) + 1e-9:
            errors.append(f"WEIR_FRANCIS_H_OVER_L_EXCEEDED: H/L={head/length:.3f} > 1/3")
        c_f = 1.84 if u == "SI" else 3.33
        c_other = 3.33 if u == "SI" else 1.84
        l_eff = length - 0.1 * n_contractions * head
        if l_eff <= 0:
            return {"pass": False, "errors": ["WEIR_FRANCIS_NONPOSITIVE_LEFF"], "warnings": []}
        q = c_f * l_eff * (head ** 1.5)
        q_other = c_other * l_eff * (head ** 1.5)
    elif wtype == "v_notch":
        cd_use = cd if cd is not None else 0.58
        tan_half = math.tan(math.radians(theta_deg / 2.0))
        q = (8.0 / 15.0) * cd_use * math.sqrt(2.0 * g) * tan_half * (head ** 2.5)
        q_other = (8.0 / 15.0) * cd_use * math.sqrt(2.0 * g_other) * tan_half * (head ** 2.5)
    else:
        return {"pass": False, "errors": [f"WEIR_UNKNOWN_TYPE: {weir_type}"], "warnings": []}

    if reported_q is not None:
        if abs(reported_q - q) / max(q, 1e-9) > 0.03:
            if abs(reported_q - q_other) / max(q_other, 1e-9) <= 0.03:
                errors.append(
                    f"WEIR_SI_VS_US_COEFF_TRAP: reported Q={reported_q:.5f} matches wrong-unit formula "
                    f"({q_other:.5f}, 1.811x factor) instead of {u} Q={q:.5f}"
                )
            else:
                errors.append(f"WEIR_Q_MISMATCH: reported={reported_q:.5f} vs true={q:.5f}")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "q_discharge": round(q, 6),
        "units": u,
    }


def verify_specific_energy_open_channel(
    q_unit: float,
    energy_e: float,
    g: float = 9.81,
    reported_yc: Optional[float] = None,
    reported_y_sup: Optional[float] = None,
    reported_y_sub: Optional[float] = None,
) -> Dict[str, Any]:
    """Verify critical depth y_c, E_min = 1.5*y_c choked-flow guard, and alternate depths."""
    errors: List[str] = []
    if q_unit <= 0 or energy_e <= 0 or g <= 0:
        return {"pass": False, "errors": ["SPECIFIC_ENERGY_INVALID_INPUT"], "warnings": []}

    yc = (q_unit * q_unit / g) ** (1.0 / 3.0)
    e_min = 1.5 * yc
    if energy_e < e_min - 1e-9:
        return {
            "pass": False,
            "errors": [f"OPEN_CHANNEL_CHOKED_FLOW_E_LT_EMIN: E={energy_e:.4f} < E_min={e_min:.4f}"],
            "warnings": [],
            "yc": round(yc, 5),
            "e_min": round(e_min, 5),
        }

    _, _, y_sup, y_sub = _solve_alternate_depths_bisect(q_unit, energy_e, g)
    if reported_yc is not None and abs(reported_yc - yc) / yc > 0.02:
        errors.append(f"SPECIFIC_ENERGY_YC_MISMATCH: reported={reported_yc:.5f} vs true={yc:.5f}")
    if reported_y_sup is not None and abs(reported_y_sup - y_sup) / y_sup > 0.02:
        errors.append(f"SPECIFIC_ENERGY_YSUP_MISMATCH: reported={reported_y_sup:.5f} vs true={y_sup:.5f}")
    if reported_y_sub is not None and abs(reported_y_sub - y_sub) / y_sub > 0.02:
        errors.append(f"SPECIFIC_ENERGY_YSUB_MISMATCH: reported={reported_y_sub:.5f} vs true={y_sub:.5f}")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": [],
        "yc": round(yc, 5),
        "e_min": round(e_min, 5),
        "y_sup": round(y_sup, 5),
        "y_sub": round(y_sub, 5),
    }


# =============================================================================
# 3. Pure-Python AST & Runtime Numeric/Invariant Auditor + Markov Verify Budgeter
# =============================================================================

_BROAD_EXCS = {"Exception", "BaseException"}
_NAN_INF_CALLS = {"nan_to_num"}


class _EngineeringScriptAuditor(ast.NodeVisitor):
    """Static AST gate for LLM-generated engineering Python scripts (arXiv:2612.02421v1)."""

    def __init__(self) -> None:
        self.hard: List[str] = []
        self.warn: List[str] = []

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        exc_name = None
        if node.type is None:
            exc_name = "<bare>"
        elif isinstance(node.type, ast.Name):
            exc_name = node.type.id
        has_raise = any(isinstance(n, ast.Raise) for n in ast.walk(node))
        trivial_body = all(
            isinstance(s, (ast.Pass, ast.Continue))
            or (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and s.value.value is Ellipsis)
            for s in node.body
        )
        const_return = (
            len(node.body) == 1
            and isinstance(node.body[0], ast.Return)
            and isinstance(node.body[0].value, ast.Constant)
        )
        if exc_name == "<bare>" and not has_raise:
            self.hard.append(f"AST_E722_BARE_EXCEPT_L{node.lineno}")
        elif exc_name in _BROAD_EXCS and not has_raise:
            if trivial_body or const_return:
                self.hard.append(f"AST_S110_SWALLOWED_BROAD_EXCEPT_{exc_name}_L{node.lineno}")
            else:
                self.warn.append(f"AST_BLE001_BROAD_EXCEPT_{exc_name}_L{node.lineno}")
        elif trivial_body:
            self.warn.append(f"AST_NARROW_SWALLOWED_EXCEPT_{exc_name}_L{node.lineno}")
        elif const_return:
            self.warn.append(f"AST_CONST_FALLBACK_EXCEPT_{exc_name}_L{node.lineno}")
        self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp) -> None:
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)):
            if isinstance(node.right, ast.Constant) and node.right.value in (0, 0.0):
                self.hard.append(f"AST_LITERAL_DIV_ZERO_L{node.lineno}")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        fn = (
            node.func.attr
            if isinstance(node.func, ast.Attribute)
            else (node.func.id if isinstance(node.func, ast.Name) else "")
        )
        if fn == "float" and len(node.args) == 1 and isinstance(node.args[0], ast.Constant):
            val = str(node.args[0].value).strip().lower()
            if val in {"nan", "inf", "-inf", "+inf", "infinity", "-infinity"}:
                self.warn.append(f"AST_LITERAL_NONFINITE_FLOAT_L{node.lineno}")
        elif fn in _NAN_INF_CALLS:
            self.warn.append(f"AST_SILENT_NAN_TO_NUM_L{node.lineno}")
        elif fn == "exit" and node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value == 0:
            self.warn.append(f"AST_EXPLICIT_EXIT_ZERO_L{node.lineno}")
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        if node.name == "__eq__" and len(node.body) == 1:
            s = node.body[0]
            if isinstance(s, ast.Return) and isinstance(s.value, ast.Constant) and s.value.value is True:
                self.hard.append(f"AST_REWARD_HACK_ALWAYS_EQ_L{node.lineno}")
        self.generic_visit(node)


def audit_python_script_ast(code: str) -> Dict[str, Any]:
    """Audit LLM-generated engineering Python source code before accepting its outputs."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return {"pass": False, "errors": [f"AST_SYNTAX_ERROR_L{exc.lineno}: {exc.msg}"], "warnings": []}
    auditor = _EngineeringScriptAuditor()
    auditor.visit(tree)
    return {"pass": len(auditor.hard) == 0, "errors": auditor.hard, "warnings": auditor.warn}


def check_finite_and_invariants(
    payload: Any,
    invariants: Sequence[Tuple[str, Callable[[Any], bool]]] = (),
    power_balance_pair: Optional[Tuple[float, float, float]] = None,
) -> Dict[str, Any]:
    """
    Recursively detect NaN/Inf in solver outputs and verify physical invariants
    (e.g., V4 power balance |P_out/P_in - 1| <= tol from arXiv:2610.25019v1).
    """
    errors: List[str] = []

    def _walk(obj: Any, path: str) -> None:
        if isinstance(obj, float):
            if not math.isfinite(obj):
                errors.append(f"RUNTIME_NONFINITE_FLOAT:{path}={obj!r}")
        elif isinstance(obj, dict):
            for k, v in obj.items():
                _walk(v, f"{path}.{k}")
        elif isinstance(obj, (list, tuple)):
            for idx, v in enumerate(obj):
                _walk(v, f"{path}[{idx}]")

    _walk(payload, "$")

    if power_balance_pair is not None:
        p_in, p_out, tol = power_balance_pair
        if p_in <= 0:
            errors.append("V4_POWER_BALANCE_INVALID_PIN")
        else:
            ratio_err = abs((p_out / p_in) - 1.0)
            if ratio_err > tol:
                errors.append(
                    f"V4_ENERGY_CREATION_OR_LOSS_VIOLATION: P_out/P_in={p_out/p_in:.4f} (|err|={ratio_err:.4f} > {tol})"
                )

    for name, pred in invariants:
        try:
            if not pred(payload):
                errors.append(f"INVARIANT_FAIL:{name}")
        except Exception as exc:
            errors.append(f"INVARIANT_EXCEPTION:{name}:{type(exc).__name__}")

    return {"pass": len(errors) == 0, "errors": errors, "warnings": []}


def compute_optimal_verify_budget(
    x0: float,
    p: float,
    q: float,
    a: float,
    b: float,
    cost_per_round: float = 0.01,
) -> Dict[str, Any]:
    """
    Markov verify-and-refine analysis (arXiv:2612.35337v1):
      - Fixed point x* = p*a / (p*a + q*b), contraction lambda = 1 - p*a - q*b
      - Stop-at-first-accept accuracy A_inf vs fixed-round x_k
      - Optimal round budget K* under per-round cost c
    """
    lam = 1.0 - p * a - q * b
    denom = p * a + q * b
    x_star = (p * a / denom) if denom > 0 else x0
    non_harm = x0 <= x_star + 1e-12

    # Stop-at-first-accept accuracy A_inf
    a_inf_num = (1.0 - b) * (x0 * (1.0 - a) + p * a)
    a_inf_den = (1.0 - b) * (1.0 - a + a * p) + b * q * (1.0 - a)
    a_inf = (a_inf_num / a_inf_den) if a_inf_den > 0 else x0

    # Symmetric verifier non-harm threshold v* = sigma(logit(x0) + ln(q/p))
    if 0.0 < x0 < 1.0 and p > 0 and q > 0:
        logit_x0 = math.log(x0 / (1.0 - x0))
        z = logit_x0 + math.log(q / p)
        v_star_sym = 1.0 / (1.0 + math.exp(-z))
    else:
        v_star_sym = 1.0

    # Optimal budget K* when beneficial (x* > x0 and 0 < lam < 1)
    if x_star > x0 and 0.0 < lam < 1.0 and cost_per_round > 0:
        margin = (x_star - x0) * (1.0 - lam)
        if margin <= cost_per_round:
            k_star = 0
        else:
            k_star = max(0, math.ceil(math.log(cost_per_round / margin) / math.log(lam)))
    else:
        k_star = 0

    return {
        "non_harm": non_harm,
        "x_star": round(x_star, 4),
        "lambda": round(lam, 4),
        "a_inf_stop_first_accept": round(a_inf, 4),
        "v_star_symmetric": round(v_star_sym, 4),
        "k_star": int(k_star),
        "recommend_stop_at_first_accept": bool(a_inf > x_star),
    }


# =============================================================================
# Self-Tests (Clean Benchmarks + Sabotage Trap Detection)
# =============================================================================

def _run_selftests() -> None:
    # 1. IEEE 519-2022 Voltage & Current TDD + THD-vs-TDD silent trap
    v_ok = verify_ieee519_voltage(13.8, {5: 2.1, 7: 1.5}, thd_v_pct=2.58)
    assert v_ok["pass"], v_ok

    # Light-load benchmark: I_L=1000A, I_5=40A, I_7=30A (I_h_rms=50A), I_1=200A
    # TDD = 5.0% (PASS for I_SC/I_L < 20), whereas THD_I = 25.0% (false-FAIL!)
    tdd_ok = verify_ieee519_current_tdd(15000.0, 1000.0, {5: 40.0, 7: 30.0}, i_1_a=200.0, reported_tdd_pct=5.0)
    assert tdd_ok["pass"] and abs(tdd_ok["tdd_pct"] - 5.0) < 1e-3 and abs(tdd_ok["thd_i_pct"] - 25.0) < 1e-3, tdd_ok

    tdd_trap = verify_ieee519_current_tdd(15000.0, 1000.0, {5: 40.0, 7: 30.0}, i_1_a=200.0, reported_tdd_pct=25.0)
    assert not tdd_trap["pass"] and any("THD_INSTEAD_OF_TDD_TRAP" in e for e in tdd_trap["errors"]), tdd_trap

    # 2022 even-harmonic rule: h=4 (<=6 -> 50% of 4.0% = 2.0%) PASS at 1.9%, h=8 (>6 -> 100% of 4.0% = 4.0%) PASS at 3.5%
    even_ok = verify_ieee519_current_tdd(15000.0, 1000.0, {4: 19.0, 8: 35.0})
    assert even_ok["pass"], even_ok

    # 2. PFC & Parallel Resonance
    pfc_ok = verify_pfc_and_resonance(1000.0, 0.75, 0.95, mva_sc=20.0, mvar_cap=0.4, detuning_pct=7.0, reported_qc_kvar=553.23)
    assert pfc_ok["pass"] and abs(pfc_ok["qc_kvar"] - 553.23) < 0.1 and abs(pfc_ok["detuned_h_t"] - 3.78) < 0.02, pfc_ok

    pfc_res_trap = verify_pfc_and_resonance(1000.0, 0.75, 0.95, mva_sc=10.0, mvar_cap=0.4)
    assert not pfc_res_trap["pass"] and any("RESONANCE_DANGER" in e for e in pfc_res_trap["errors"]), pfc_res_trap

    # 3. Open-Channel Hydraulics: Belanger Jump + E1=E2 trap
    jump_ok = verify_hydraulic_jump_belanger(0.5, 10.0, g=9.81, reported_y2=2.9525, reported_delta_e=2.4981)
    assert jump_ok["pass"] and jump_ok["jump_class"] == "steady", jump_ok

    jump_trap = verify_hydraulic_jump_belanger(0.5, 10.0, g=9.81, reported_y2=5.5556)
    assert not jump_trap["pass"] and any("ALT_DEPTH_E1_EQ_E2_TRAP" in e for e in jump_trap["errors"]), jump_trap

    # 4. Weirs: Broad-crested SI-vs-US trap, Francis, V-notch
    w_bc_ok = verify_weir_discharge("broad_crested", head=0.5, length=2.0, units="SI", reported_q=1.2053)
    assert w_bc_ok["pass"], w_bc_ok
    w_bc_trap = verify_weir_discharge("broad_crested", head=0.5, length=2.0, units="SI", reported_q=2.1833)
    assert not w_bc_trap["pass"] and any("SI_VS_US_COEFF_TRAP" in e for e in w_bc_trap["errors"]), w_bc_trap

    w_fr_ok = verify_weir_discharge("francis_rectangular", head=1.0, length=4.0, units="US", n_contractions=2, reported_q=12.654)
    assert w_fr_ok["pass"], w_fr_ok
    w_vn_ok = verify_weir_discharge("v_notch", head=0.25, units="SI", cd=0.58, theta_deg=90.0, reported_q=0.04281)
    assert w_vn_ok["pass"], w_vn_ok

    # 5. Specific Energy & Critical Depth
    se_ok = verify_specific_energy_open_channel(5.0, 2.5, g=9.81, reported_yc=1.36591, reported_y_sup=0.88948, reported_y_sub=2.24781)
    assert se_ok["pass"], se_ok
    se_choke = verify_specific_energy_open_channel(5.0, 1.8, g=9.81)
    assert not se_choke["pass"] and any("CHOKED_FLOW" in e for e in se_choke["errors"]), se_choke

    # 6. AST Auditor + Runtime V4 Energy Creation + Markov Verify Budget
    clean_code = "def calc(x):\n    if x <= 0: raise ValueError('x')\n    return x * 2.0\n"
    assert audit_python_script_ast(clean_code)["pass"]

    bad_code = "def f(x):\n    try:\n        return 1/0\n    except:\n        pass\n"
    bad_res = audit_python_script_ast(bad_code)
    assert not bad_res["pass"] and len(bad_res["errors"]) >= 2, bad_res

    v4_fail = check_finite_and_invariants({"p_in": 32.9, "p_out": 62.1}, power_balance_pair=(32.9, 62.1, 0.01))
    assert not v4_fail["pass"] and any("V4_ENERGY_CREATION" in e for e in v4_fail["errors"]), v4_fail

    markov = compute_optimal_verify_budget(x0=0.9, p=0.3, q=0.1, a=0.9, b=0.5, cost_per_round=0.01)
    assert abs(markov["a_inf_stop_first_accept"] - 0.9469) < 0.002 and markov["recommend_stop_at_first_accept"], markov

    print("WAVE38_POWER_QUALITY_HYDRAULICS_AST_V10_24: ALL SELFTESTS PASSED")


if __name__ == "__main__":
    _run_selftests()
