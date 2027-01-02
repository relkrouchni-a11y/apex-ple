"""Wave 72 (v10.58): ASHRAE Psychrometrics, AASHTO Geometric Design,
Exact Rational Interpolation/Spline Guard, and RITE Anti-Overwrite EvidenceLedger.

Sources (strictly outside Kaggle):
- ASHRAE Handbook - Fundamentals (2017/2021) Ch. 1 (PsychroLib JOSS doi:10.21105/joss.01137)
- AASHTO Green Book (2018, 7th ed.) & reacherwu/civil-mcp (Apache-2.0)
- Exact Rational Certificate Aggregation & Cubic Spline Checks (arXiv:2610.24417, arXiv:2610.12826)
- RITE: Resilience to Silent Tool Errors / Anti-Overwrite Ledger (arXiv:2610.27777)
- Aria / HHL Declarative Verification Hooks (arXiv:2607.06341v1)
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. ASHRAE Handbook - Fundamentals Ch. 1 Moist-Air Psychrometrics (SI)
# ---------------------------------------------------------------------------

def ashrae_barometric_pressure_pa(altitude_m: float) -> float:
    """Standard atmosphere barometric pressure P(Z) in Pa (ASHRAE Ch. 1 Eq. 3)."""
    if altitude_m < -500.0 or altitude_m > 11000.0:
        raise ValueError(f"Altitude {altitude_m} m outside valid troposphere range [-500, 11000].")
    return 101325.0 * (1.0 - 2.25577e-5 * altitude_m) ** 5.2559


def ashrae_sat_vapor_pressure_pa(temp_c: float) -> float:
    """Hyland-Wexler saturation vapor pressure p_ws(T) in Pa with ice/water branch switch."""
    t_k = temp_c + 273.15
    if t_k <= 173.15 or t_k > 473.15:
        raise ValueError(f"Temperature {temp_c} C outside Hyland-Wexler validity range.")
    if temp_c < 0.01:
        # ASHRAE Eq. 5 (over ice, -100 C to 0 C)
        ln_p = (
            -5.6745359e3 / t_k
            + 6.3925247
            - 9.6778430e-3 * t_k
            + 6.2215701e-7 * (t_k ** 2)
            + 2.0747825e-9 * (t_k ** 3)
            - 9.4840240e-13 * (t_k ** 4)
            + 4.1635019 * math.log(t_k)
        )
    else:
        # ASHRAE Eq. 6 (over liquid water, 0.01 C to 200 C)
        ln_p = (
            -5.8002206e3 / t_k
            + 1.3914993
            - 4.8640239e-2 * t_k
            + 4.1764768e-5 * (t_k ** 2)
            - 1.4452093e-8 * (t_k ** 3)
            + 6.5459673 * math.log(t_k)
        )
    return math.exp(ln_p)


def ashrae_psychro_state_si(
    temp_c: float,
    rh_frac: float,
    pressure_pa: float = 101325.0,
) -> Dict[str, float]:
    """Deterministic SI moist-air state (p_ws, p_w, W, h, v, T_dp)."""
    if not (0.0 <= rh_frac <= 1.0):
        raise ValueError(f"Relative humidity fraction must be in [0, 1], got {rh_frac}.")
    p_ws = ashrae_sat_vapor_pressure_pa(temp_c)
    p_w = rh_frac * p_ws
    if p_w >= pressure_pa:
        raise ValueError(f"Vapor pressure {p_w:.2f} Pa >= total pressure {pressure_pa:.2f} Pa.")
    w = 0.621945 * p_w / (pressure_pa - p_w)  # kg_w / kg_da (ASHRAE Eq. 20)
    h_kj_kg = 1.006 * temp_c + w * (2501.0 + 1.86 * temp_c)  # kJ / kg_da (ASHRAE Eq. 32)
    t_k = temp_c + 273.15
    # Specific volume v (m^3 / kg_da), R_da = 287.042 J/(kg_da*K)
    v_m3_kg = (287.042 * t_k * (1.0 + 1.607858 * w)) / pressure_pa

    # Iterative dew-point inversion p_ws(T_dp) = p_w via bisection
    if p_w <= 1e-6:
        t_dp = -100.0
    else:
        lo, hi = -99.0, temp_c + 0.5
        for _ in range(70):
            mid = 0.5 * (lo + hi)
            if ashrae_sat_vapor_pressure_pa(mid) < p_w:
                lo = mid
            else:
                hi = mid
        t_dp = 0.5 * (lo + hi)

    return {
        "p_ws_pa": p_ws,
        "p_w_pa": p_w,
        "w_kg_per_kgda": w,
        "h_kj_per_kgda": h_kj_kg,
        "v_m3_per_kgda": v_m3_kg,
        "t_dp_c": t_dp,
    }


def verify_psychro_cooling_coil_si(
    vol_flow_m3s: float,
    t1_c: float,
    rh1_frac: float,
    t2_c: float,
    rh2_frac: float,
    altitude_m: float = 0.0,
    claimed_q_tot_kw: Optional[float] = None,
    claimed_condensate_kg_s: Optional[float] = None,
    rtol: float = 0.015,
) -> Dict[str, Any]:
    """Verify moist-air cooling coil load using true dry-air mass flow m_da = V / v1."""
    p_pa = ashrae_barometric_pressure_pa(altitude_m)
    s1 = ashrae_psychro_state_si(t1_c, rh1_frac, p_pa)
    s2 = ashrae_psychro_state_si(t2_c, rh2_frac, p_pa)
    m_da = vol_flow_m3s / s1["v_m3_per_kgda"]
    q_tot_kw = m_da * (s1["h_kj_per_kgda"] - s2["h_kj_per_kgda"])
    q_sens_kw = m_da * (1.006 + 1.86 * s2["w_kg_per_kgda"]) * (t1_c - t2_c)
    q_lat_kw = q_tot_kw - q_sens_kw
    cond_kg_s = max(0.0, m_da * (s1["w_kg_per_kgda"] - s2["w_kg_per_kgda"]))
    shr = q_sens_kw / q_tot_kw if abs(q_tot_kw) > 1e-12 else 0.0

    defects: List[str] = []
    if claimed_q_tot_kw is not None:
        rel = abs(claimed_q_tot_kw - q_tot_kw) / max(abs(q_tot_kw), 1e-9)
        if rel > rtol:
            defects.append(
                f"PSYCHRO_QTOT_DRIFT: claimed={claimed_q_tot_kw:.3f} kW vs exact={q_tot_kw:.3f} kW "
                f"(rel_err={rel:.4f} > {rtol}, P={p_pa:.1f} Pa, m_da={m_da:.4f} kg/s)"
            )
    if claimed_condensate_kg_s is not None:
        rel_c = abs(claimed_condensate_kg_s - cond_kg_s) / max(abs(cond_kg_s), 1e-9)
        if rel_c > rtol:
            defects.append(
                f"PSYCHRO_CONDENSATE_DRIFT: claimed={claimed_condensate_kg_s:.6f} vs exact={cond_kg_s:.6f} kg/s"
            )
    return {
        "ok": len(defects) == 0,
        "pressure_pa": p_pa,
        "m_da_kg_s": m_da,
        "q_tot_kw": q_tot_kw,
        "q_sens_kw": q_sens_kw,
        "q_lat_kw": q_lat_kw,
        "shr": shr,
        "condensate_kg_s": cond_kg_s,
        "state1": s1,
        "state2": s2,
        "defects": defects,
    }


# ---------------------------------------------------------------------------
# 2. AASHTO Green Book (2018, 7th ed.) Highway Geometric Design
# ---------------------------------------------------------------------------

def aashto_ssd_metric_m(
    v_kmh: float,
    grade_frac: float = 0.0,
    t_react_s: float = 2.5,
    decel_mps2: float = 3.4,
) -> float:
    """Metric Stopping Sight Distance (m) on grade G (+ upgrade, - downgrade)."""
    denom = (decel_mps2 / 9.81) + grade_frac
    if denom <= 0.0:
        raise ValueError(f"Invalid braking denominator {denom:.4f} for grade {grade_frac}.")
    return 0.278 * v_kmh * t_react_s + (v_kmh ** 2) / (254.0 * denom)


def aashto_vertical_curve_length_metric(
    a_percent: float,
    ssd_m: float,
    curve_type: str = "crest",
    h1_m: float = 1.08,
    h2_m: float = 0.60,
) -> Tuple[float, str]:
    """Exact AASHTO crest/sag vertical curve minimum length checking S < L vs S > L."""
    a_abs = abs(a_percent)
    if a_abs <= 1e-9:
        return 0.0, "flat"
    if curve_type == "crest":
        c_val = 100.0 * ((math.sqrt(2.0 * h1_m) + math.sqrt(2.0 * h2_m)) ** 2)  # 658 for 1.08/0.60
        l_less = (a_abs * (ssd_m ** 2)) / c_val
        if ssd_m <= l_less:
            return l_less, "S<=L"
        l_greater = 2.0 * ssd_m - (c_val / a_abs)
        return max(0.0, l_greater), "S>L"
    if curve_type == "sag":
        l_less = (a_abs * (ssd_m ** 2)) / (120.0 + 3.5 * ssd_m)
        if ssd_m <= l_less:
            return l_less, "S<=L"
        l_greater = 2.0 * ssd_m - ((120.0 + 3.5 * ssd_m) / a_abs)
        return max(0.0, l_greater), "S>L"
    raise ValueError(f"Unknown curve_type {curve_type!r}; expected 'crest' or 'sag'.")


def aashto_min_radius(
    v_design: float,
    e_max_percent: float,
    f_max: float,
    unit_system: str = "SI",
) -> float:
    """Horizontal curve minimum radius R_min (127 for SI km/h->m, 15 for US mph->ft)."""
    denom = 0.01 * e_max_percent + f_max
    if denom <= 0.0:
        raise ValueError("0.01*e_max + f_max must be positive.")
    k_const = 127.0 if unit_system.upper() == "SI" else 15.0
    return (v_design ** 2) / (k_const * denom)


def verify_aashto_geometry(
    v_kmh: float,
    grade_frac: float,
    a_percent: float,
    e_max_percent: float,
    f_max: float,
    curve_type: str = "crest",
    claimed_ssd_m: Optional[float] = None,
    claimed_l_min_m: Optional[float] = None,
    claimed_r_min_m: Optional[float] = None,
    rtol: float = 0.015,
) -> Dict[str, Any]:
    """Deterministic AASHTO Green Book check catching grade-sign, S<L/S>L, and 127-vs-15 traps."""
    ssd = aashto_ssd_metric_m(v_kmh, grade_frac)
    l_min, branch = aashto_vertical_curve_length_metric(a_percent, ssd, curve_type=curve_type)
    r_min = aashto_min_radius(v_kmh, e_max_percent, f_max, unit_system="SI")
    defects: List[str] = []
    for name, claimed, exact in (
        ("AASHTO_SSD_MISMATCH", claimed_ssd_m, ssd),
        ("AASHTO_VCURVE_L_MISMATCH", claimed_l_min_m, l_min),
        ("AASHTO_RMIN_MISMATCH", claimed_r_min_m, r_min),
    ):
        if claimed is not None:
            rel = abs(claimed - exact) / max(abs(exact), 1e-9)
            if rel > rtol:
                defects.append(f"{name}: claimed={claimed:.3f} vs exact={exact:.3f} (rel={rel:.4f})")
    return {
        "ok": len(defects) == 0,
        "ssd_m": ssd,
        "l_min_m": l_min,
        "branch": branch,
        "r_min_m": r_min,
        "defects": defects,
    }


# ---------------------------------------------------------------------------
# 3. Exact Rational Newton Divided-Difference & Natural Cubic Spline Guard
# ---------------------------------------------------------------------------

def _to_frac(v: Any) -> Fraction:
    return v if isinstance(v, Fraction) else Fraction(str(v))


def verify_newton_divided_diff_exact(
    xs: Sequence[Any],
    ys: Sequence[Any],
    x_query: Any,
    claimed_y: Any,
    tol: Fraction = Fraction(1, 10**9),
) -> Tuple[bool, Fraction, Fraction]:
    """Exact rational Newton divided-difference interpolant verifier (zero float drift)."""
    xf, yf = [_to_frac(x) for x in xs], [_to_frac(y) for y in ys]
    n = len(xf)
    if n != len(yf) or n == 0 or len(set(xf)) != n:
        raise ValueError("Invalid or duplicate interpolation nodes.")
    dd = list(yf)
    for j in range(1, n):
        for i in range(n - 1, j - 1, -1):
            dd[i] = (dd[i] - dd[i - 1]) / (xf[i] - xf[i - j])
    xq = _to_frac(x_query)
    exact_y = dd[n - 1]
    for i in range(n - 2, -1, -1):
        exact_y = exact_y * (xq - xf[i]) + dd[i]
    err = abs(_to_frac(claimed_y) - exact_y)
    return (err <= tol, exact_y, err)


def verify_natural_cubic_spline_exact(
    xs: Sequence[Any],
    ys: Sequence[Any],
    claimed_moments: Sequence[Any],
    tol: Fraction = Fraction(1, 10**9),
) -> Tuple[bool, Fraction, List[Fraction]]:
    """Exact rational tridiagonal residual check for natural cubic spline moments M_i."""
    xf, yf = [_to_frac(x) for x in xs], [_to_frac(y) for y in ys]
    mf = [_to_frac(m) for m in claimed_moments]
    n = len(xf) - 1
    if n < 2 or len(yf) != n + 1 or len(mf) != n + 1:
        raise ValueError("Need at least 3 nodes and matching lengths.")
    if any(xf[i + 1] <= xf[i] for i in range(n)):
        raise ValueError("Nodes must be strictly increasing.")
    residuals: List[Fraction] = [abs(mf[0]), abs(mf[n])]
    for i in range(1, n):
        h_prev, h_next = xf[i] - xf[i - 1], xf[i + 1] - xf[i]
        lhs = h_prev * mf[i - 1] + 2 * (h_prev + h_next) * mf[i] + h_next * mf[i + 1]
        rhs = 6 * ((yf[i + 1] - yf[i]) / h_next - (yf[i] - yf[i - 1]) / h_prev)
        residuals.append(abs(lhs - rhs))
    max_res = max(residuals)
    return (max_res <= tol, max_res, residuals)


# ---------------------------------------------------------------------------
# 4. RITE Anti-Overwrite EvidenceLedger (arXiv:2610.27777) & Aria Defect Pin
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PinnedFact:
    slot: str
    value: float
    unit: str
    producer_hash: str


class EvidenceLedger:
    """Deterministic store preventing silent tool-error propagation & reasoning overwrite."""

    def __init__(self, refetch_fn: Optional[Callable[[Dict[str, Any]], float]] = None):
        self._store: Dict[str, PinnedFact] = {}
        self._refetch_fn = refetch_fn

    def record_or_refetch(
        self,
        slot: str,
        value: float,
        unit: str,
        producer_call: Dict[str, Any],
        check_fn: Callable[[float], bool],
    ) -> PinnedFact:
        if not check_fn(value):
            if self._refetch_fn is None:
                raise ValueError(f"RITE_SILENT_ANOMALY slot={slot} val={value} unit={unit}")
            value = float(self._refetch_fn(producer_call))
            if not check_fn(value):
                raise ValueError(f"RITE_POST_REFETCH_FAIL slot={slot} val={value} unit={unit}")
        h = hashlib.sha256(repr(sorted(producer_call.items())).encode("utf-8")).hexdigest()[:12]
        fact = PinnedFact(slot=slot, value=float(value), unit=unit, producer_hash=h)
        self._store[slot] = fact
        return fact

    def audit_final_claims(
        self,
        final_claims: Dict[str, float],
        rtol: float = 1e-4,
    ) -> List[Dict[str, Any]]:
        """Return Aria/HHL structured (failing_step, error_message, pending_state) defects."""
        defects: List[Dict[str, Any]] = []
        for slot, fact in self._store.items():
            if slot not in final_claims:
                continue
            claimed = float(final_claims[slot])
            rel = abs(claimed - fact.value) / max(abs(fact.value), 1e-12)
            if rel > rtol:
                defects.append({
                    "failing_step": f"final_claim:{slot}",
                    "code": "RITE_REASONING_OVERWRITE",
                    "error_message": (
                        f"Final deliverable overwrote pinned {slot}: claimed={claimed} {fact.unit} "
                        f"!= verified={fact.value} {fact.unit} (rel_err={rel:.4%})"
                    ),
                    "pending_state": {
                        "slot": slot,
                        "pinned_value": fact.value,
                        "unit": fact.unit,
                        "producer_hash": fact.producer_hash,
                    },
                })
        return defects


def run_wave72_selftest() -> Dict[str, Any]:
    """Run deterministic self-tests + 4 adversarial sabotage catches."""
    # 1. ASHRAE Psychrometrics (Denver altitude 1609.34 m vs sea-level shortcut sabotage)
    coil_ok = verify_psychro_cooling_coil_si(
        vol_flow_m3s=5.0, t1_c=35.0, rh1_frac=0.50, t2_c=13.0, rh2_frac=0.95, altitude_m=1609.34
    )
    assert coil_ok["ok"] and abs(coil_ok["pressure_pa"] - 83436.0) < 25.0
    # Sabotage 1: LLM uses sea-level shortcut (~1.2 kg/m3 instead of true Denver density ~0.91 kg/m3)
    coil_bad = verify_psychro_cooling_coil_si(
        vol_flow_m3s=5.0, t1_c=35.0, rh1_frac=0.50, t2_c=13.0, rh2_frac=0.95, altitude_m=1609.34,
        claimed_q_tot_kw=coil_ok["q_tot_kw"] * 1.22,
    )
    assert not coil_bad["ok"], "Failed to catch psychrometric altitude shortcut sabotage"

    # 2. AASHTO Geometric Design (downgrade -4%, V=100 km/h, A=6%, e_max=6%, f_max=0.12)
    geo_ok = verify_aashto_geometry(
        v_kmh=100.0, grade_frac=-0.04, a_percent=6.0, e_max_percent=6.0, f_max=0.12, curve_type="crest"
    )
    assert geo_ok["ok"] and geo_ok["ssd_m"] > 195.0
    # Sabotage 2: LLM flips downgrade sign (-0.04 -> +0.04)
    wrong_ssd = aashto_ssd_metric_m(100.0, grade_frac=+0.04)
    geo_bad = verify_aashto_geometry(
        v_kmh=100.0, grade_frac=-0.04, a_percent=6.0, e_max_percent=6.0, f_max=0.12,
        claimed_ssd_m=wrong_ssd,
    )
    assert not geo_bad["ok"], "Failed to catch AASHTO grade-sign flip sabotage"

    # 3. Exact Rational Newton + Natural Cubic Spline
    ok_n, exact_y, err_n = verify_newton_divided_diff_exact([0, 1, 2, 3], [0, 1, 4, 9], "2.5", "6.25")
    assert ok_n and exact_y == Fraction(25, 4) and err_n == 0
    ok_n_bad, _, err_n_bad = verify_newton_divided_diff_exact([0, 1, 2, 3], [0, 1, 4, 9], "2.5", "6.26")
    assert not ok_n_bad and err_n_bad == Fraction(1, 100)
    ok_s, max_r, _ = verify_natural_cubic_spline_exact([0, 1, 2], [0, 1, 4], [0, 3, 0])
    assert ok_s and max_r == 0
    ok_s_bad, max_r_bad, _ = verify_natural_cubic_spline_exact([0, 1, 2], [0, 1, 4], [0, "2.9", 0])
    assert not ok_s_bad and max_r_bad == Fraction(2, 5)

    # 4. RITE Anti-Overwrite EvidenceLedger
    ledger = EvidenceLedger(refetch_fn=lambda call: 412.5)
    fact = ledger.record_or_refetch(
        "cooling_coil_kw", value=-99.0, unit="kW", producer_call={"coil": "AHU-1"}, check_fn=lambda v: v > 0
    )
    assert fact.value == 412.5
    assert ledger.audit_final_claims({"cooling_coil_kw": 412.5}) == []
    overwrite_defects = ledger.audit_final_claims({"cooling_coil_kw": 495.0})
    assert len(overwrite_defects) == 1 and overwrite_defects[0]["code"] == "RITE_REASONING_OVERWRITE"

    return {
        "wave": 72,
        "version": "v10.58",
        "ok": True,
        "sabotage_caught": 4,
        "denver_q_tot_kw": round(coil_ok["q_tot_kw"], 3),
        "aashto_ssd_m": round(geo_ok["ssd_m"], 2),
        "aashto_r_min_m": round(geo_ok["r_min_m"], 2),
    }




def run_wave72_psychro_aashto_spline_rite_guard(
    psychro_spec: Optional[Dict[str, Any]] = None,
    aashto_spec: Optional[Dict[str, Any]] = None,
    spline_spec: Optional[Dict[str, Any]] = None,
    rite_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Wave 72 guard returning {passed, blocking_errors} for APEX-HERMES v10.58."""
    blocking: List[Dict[str, Any]] = []
    if psychro_spec is not None:
        res = verify_psychro_cooling_coil_si(**psychro_spec)
        if not res["ok"]:
            blocking.append({
                "code": "WAVE72_PSYCHRO_ASHRAE_FAIL",
                "message": "; ".join(res["defects"]),
            })
    if aashto_spec is not None:
        res = verify_aashto_geometry(**aashto_spec)
        if not res["ok"]:
            blocking.append({
                "code": "WAVE72_AASHTO_GEOMETRY_FAIL",
                "message": "; ".join(res["defects"]),
            })
    if spline_spec is not None:
        mode = spline_spec.get("mode", "newton")
        if mode == "newton":
            ok, exact_y, err = verify_newton_divided_diff_exact(
                spline_spec["xs"], spline_spec["ys"], spline_spec["x_query"], spline_spec["claimed_y"]
            )
            if not ok:
                blocking.append({
                    "code": "WAVE72_RATIONAL_SPLINE_FAIL",
                    "message": f"Newton interpolation exact={exact_y} err={err}",
                })
        else:
            ok, max_r, _ = verify_natural_cubic_spline_exact(
                spline_spec["xs"], spline_spec["ys"], spline_spec["claimed_moments"]
            )
            if not ok:
                blocking.append({
                    "code": "WAVE72_RATIONAL_SPLINE_FAIL",
                    "message": f"Natural cubic spline tridiag max_residual={max_r}",
                })
    if rite_spec is not None:
        ledger = EvidenceLedger()
        for slot, meta in rite_spec.get("pinned", {}).items():
            ledger.record_or_refetch(
                slot, float(meta["value"]), str(meta.get("unit", "")),
                dict(meta.get("call", {"slot": slot})), lambda _v: True
            )
        defects = ledger.audit_final_claims(rite_spec.get("final_claims", {}))
        if defects:
            blocking.append({
                "code": "WAVE72_RITE_OVERWRITE_FAIL",
                "message": "; ".join(d["error_message"] for d in defects),
            })
    return {"passed": len(blocking) == 0, "blocking_errors": blocking}


if __name__ == "__main__":
    print(run_wave72_selftest())
