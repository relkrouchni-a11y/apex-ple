#!/usr/bin/env python3
"""
APEX-HERMES v10.51 — Wave 65 Deterministic Engineering Verifiers & Certified Root Guard
========================================================================================
Pure Python stdlib (zero eval/exec, zero external runtime dependencies).

Modules:
1. OgeeSpillwayHydraulicsVerifier (USACE EM 1110-2-1603, USBR Design of Small Dams, USBR EM 25):
   - Pier/abutment contracted effective crest length L_eff = L - 2*(N*Kp + Ka)*He
   - Ogee discharge Q = C * L_eff * He^(3/2) with SI vs US-customary C trap detection
   - Bracketed supercritical toe depth y1 in (0, y_c) eliminating subcritical-root trap
   - Belanger conjugate depth y2, jump head loss dE, dissipation efficiency, cavitation index sigma
   - USACE WES downstream ogee profile y = -K * Hd * (x / Hd)^n

2. DSPBandwidthADCVerifier (IEEE Std 1241-2023, Analog Devices MT-001/MT-003, MIT 2.161/6.003, NIST CODATA):
   - Butterworth minimum filter order n_min, passband-matched 3 dB cutoff fc, stopband attenuation A(fs)
   - Nyquist zone triangle-folded aliasing frequency f_alias in [0, fs/2]
   - Ideal SQNR with oversampling process gain (10*log10(OSR)) and IEEE 1241 ENOB from SINAD
   - Johnson-Nyquist thermal noise floor P_dBm = 10*log10(k_B * T * B / 1e-3)

3. IntervalNewtonRootCertifier (Outward-Rounded Interval Arithmetic + Forward-Mode AD):
   - Rigorous IEEE-754 outward rounding via math.nextafter
   - Safe AST-based DualInterval evaluator (zero eval/exec) with pole-guarded tan/log/sqrt
   - Interval Newton operator N(X) = m - F(m)/F'(X) + Krawczyk operator fallback when 0 in F'(X)
   - Mathematical proof of root existence & uniqueness when N(X) or K(X) strictly inside int(X)
"""

from __future__ import annotations

import ast
import math
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple, Union


# ---------------------------------------------------------------------------
# Constants (SI / NIST CODATA 2022)
# ---------------------------------------------------------------------------
G_STD = 9.81
KB_CODATA = 1.380649e-23
SQNR_SLOPE = 20.0 * math.log10(2.0)       # 6.020599913279624 dB/bit
SQNR_CONST = 10.0 * math.log10(1.5)       # 1.7609125905568124 dB


def _rel_err(claimed: float, ref: float) -> float:
    denom = max(abs(ref), 1e-12)
    return abs(claimed - ref) / denom


def _check_claimed(
    claimed: Optional[Dict[str, float]],
    computed: Dict[str, Any],
    code: str,
    rel_tol: float,
    abs_tol: float = 1e-9,
    trap_hints: Optional[Dict[str, Callable[[float, float], Optional[str]]]] = None,
) -> List[Dict[str, Any]]:
    errors: List[Dict[str, Any]] = []
    if not claimed:
        return errors
    for key, c_val in claimed.items():
        if key not in computed or computed[key] is None:
            continue
        r_val = computed[key]
        if isinstance(r_val, bool) or isinstance(c_val, bool):
            if bool(c_val) != bool(r_val):
                errors.append({
                    "code": code,
                    "field": key,
                    "claimed": c_val,
                    "expected": r_val,
                    "message": f"{key}: claimed={c_val} != expected={r_val}",
                })
            continue
        try:
            cf = float(c_val)
            rf = float(r_val)
        except (TypeError, ValueError):
            continue
        diff = abs(cf - rf)
        rerr = _rel_err(cf, rf)
        if diff > abs_tol and rerr > rel_tol:
            hint = ""
            if trap_hints and key in trap_hints:
                h = trap_hints[key](cf, rf)
                if h:
                    hint = f" [TRAP: {h}]"
            errors.append({
                "code": code,
                "field": key,
                "claimed": cf,
                "expected": rf,
                "rel_error": rerr,
                "message": (
                    f"{key}: claimed={cf:.6g} vs expected={rf:.6g} "
                    f"(rel_err={rerr:.4%}, tol={rel_tol:.4%}){hint}"
                ),
            })
    return errors


# ---------------------------------------------------------------------------
# 1. USACE / USBR Ogee Spillway & Stilling Basin Hydraulics Verifier
# ---------------------------------------------------------------------------
class OgeeSpillwayHydraulicsVerifier:
    """Deterministic SI verifier for USACE EM 1110-2-1603 / USBR EM 25 spillways."""

    CODE = "WAVE65_SPILLWAY_HYDRAULICS_FAIL"

    @classmethod
    def verify_spillway(
        cls,
        L_m: float,
        He_m: float,
        C_si: float = 2.18,
        N_piers: int = 0,
        Kp: float = 0.01,
        Ka: float = 0.10,
        Z_m: Optional[float] = None,
        B_basin_m: Optional[float] = None,
        hL_m: Optional[float] = None,
        head_loss_frac: float = 0.10,
        g: float = G_STD,
        rho_kg_m3: float = 998.2,
        P_atm_Pa: float = 101325.0,
        P_v_Pa: float = 2339.0,
        ogee_x_m: Optional[float] = None,
        ogee_Hd_m: Optional[float] = None,
        ogee_K: float = 0.500,
        ogee_n: float = 1.85,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 2e-3,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if L_m <= 0 or He_m <= 0 or C_si <= 0 or g <= 0:
            return {
                "passed": False,
                "computed": {},
                "errors": [{
                    "code": cls.CODE,
                    "field": "inputs",
                    "message": "Invalid non-positive spillway geometry/head/C_si/g.",
                }],
                "warnings": warnings,
            }

        if C_si > 2.6:
            warnings.append(
                f"C_si={C_si:.3f} exceeds typical SI ogee range (1.8-2.3 m^0.5/s); "
                "check for US customary C (~3.95 ft^0.5/s) unit trap."
            )

        L_eff = L_m - 2.0 * (N_piers * Kp + Ka) * He_m
        if L_eff <= 0:
            return {
                "passed": False,
                "computed": {"L_eff_m": L_eff},
                "errors": [{
                    "code": cls.CODE,
                    "field": "L_eff_m",
                    "message": f"Non-positive effective crest length L_eff={L_eff:.4f} m.",
                }],
                "warnings": warnings,
            }

        Q_m3_s = C_si * L_eff * (He_m ** 1.5)
        Q_uncontracted = C_si * L_m * (He_m ** 1.5)
        Q_wrong_exp = C_si * L_eff * (He_m ** 0.5)

        computed: Dict[str, Any] = {
            "L_eff_m": L_eff,
            "Q_m3_s": Q_m3_s,
        }

        if ogee_x_m is not None:
            Hd = ogee_Hd_m if ogee_Hd_m is not None else He_m
            if Hd > 0 and ogee_x_m >= 0:
                y_ogee = -ogee_K * Hd * ((ogee_x_m / Hd) ** ogee_n)
                computed["y_ogee_m"] = y_ogee

        if Z_m is not None and Z_m > 0:
            B = B_basin_m if (B_basin_m is not None and B_basin_m > 0) else L_m
            q = Q_m3_s / B
            H_res = Z_m + He_m
            hL = hL_m if hL_m is not None else (head_loss_frac * H_res)
            E1 = H_res - hL
            yc = (q * q / g) ** (1.0 / 3.0)
            Ec = 1.5 * yc

            if E1 <= Ec:
                errors.append({
                    "code": cls.CODE,
                    "field": "E1_m",
                    "message": (
                        f"Specific energy at toe E1={E1:.4f} m <= critical energy "
                        f"Ec={Ec:.4f} m; supercritical toe flow impossible."
                    ),
                })
            else:
                # Solve y + q^2/(2*g*y^2) = E1 strictly on supercritical branch (0, yc)
                # f(y) = y + q^2/(2*g*y^2) - E1 is strictly decreasing on (0, yc),
                # with f(0+) = +inf and f(yc) = Ec - E1 < 0.
                def f_energy(y: float) -> float:
                    return y + (q * q) / (2.0 * g * y * y) - E1

                lo = 1e-6 * yc
                while f_energy(lo) <= 0.0:
                    lo *= 0.5
                hi = yc
                for _ in range(100):
                    mid = 0.5 * (lo + hi)
                    if f_energy(mid) > 0.0:
                        lo = mid
                    else:
                        hi = mid
                y1 = 0.5 * (lo + hi)
                V1 = q / y1
                Fr1 = V1 / math.sqrt(g * y1)
                y2 = 0.5 * y1 * (math.sqrt(1.0 + 8.0 * Fr1 * Fr1) - 1.0)
                dE = ((y2 - y1) ** 3) / (4.0 * y1 * y2)
                eta_jump = dE / E1
                sigma = ((P_atm_Pa - P_v_Pa) / (rho_kg_m3 * g) + y1) / (V1 * V1 / (2.0 * g))
                cavitation_risk = sigma < 0.80
                basin_type = "USBR Type II" if (Fr1 > 4.5 and (V1 > 15.0 or cavitation_risk)) else (
                    "USBR Type III" if (Fr1 > 4.5 and V1 <= 15.0) else "USBR Type IV/I"
                )

                computed.update({
                    "q_m2_s": q,
                    "H_res_m": H_res,
                    "E1_m": E1,
                    "yc_m": yc,
                    "y1_m": y1,
                    "V1_m_s": V1,
                    "Fr1": Fr1,
                    "y2_m": y2,
                    "dE_m": dE,
                    "eta_jump": eta_jump,
                    "sigma_cav": sigma,
                    "cavitation_risk": cavitation_risk,
                    "basin_type": basin_type,
                })

        trap_hints: Dict[str, Callable[[float, float], Optional[str]]] = {
            "Q_m3_s": lambda cf, rf: (
                "US customary C (~3.95) used with SI meters"
                if abs(cf / rf - 1.81) < 0.15
                else (
                    "Pier/abutment contraction omitted (used raw L instead of L_eff)"
                    if _rel_err(cf, Q_uncontracted) < 5e-3
                    else (
                        "Used He^(1/2) instead of He^(3/2)"
                        if _rel_err(cf, Q_wrong_exp) < 5e-3
                        else None
                    )
                )
            ),
            "y1_m": lambda cf, rf: (
                "Picked subcritical conjugate root (> yc) instead of supercritical toe depth (< yc)"
                if ("yc_m" in computed and cf > computed["yc_m"])
                else None
            ),
        }

        errors.extend(
            _check_claimed(claimed, computed, cls.CODE, rel_tol=rel_tol, trap_hints=trap_hints)
        )
        return {
            "passed": len(errors) == 0,
            "computed": computed,
            "errors": errors,
            "warnings": warnings,
        }


# ---------------------------------------------------------------------------
# 2. DSP Butterworth Filter, Nyquist Aliasing, IEEE 1241 ADC & Thermal Noise
# ---------------------------------------------------------------------------
class DSPBandwidthADCVerifier:
    """Deterministic verifier for Butterworth filters, Nyquist folding, IEEE 1241 ADC & kTB noise."""

    CODE = "WAVE65_DSP_FILTER_ADC_FAIL"

    @classmethod
    def verify_butterworth(
        cls,
        fp_hz: float,
        fs_hz: float,
        Ap_dB: float,
        As_dB: float,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 2e-3,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if fp_hz <= 0 or fs_hz <= fp_hz or Ap_dB <= 0 or As_dB <= Ap_dB:
            return {
                "passed": False,
                "computed": {},
                "errors": [{
                    "code": cls.CODE,
                    "field": "butterworth_inputs",
                    "message": "Require 0 < fp_hz < fs_hz and 0 < Ap_dB < As_dB.",
                }],
                "warnings": warnings,
            }

        eps_p = math.sqrt(10.0 ** (Ap_dB / 10.0) - 1.0)
        eps_s = math.sqrt(10.0 ** (As_dB / 10.0) - 1.0)
        n_exact = math.log(eps_s / eps_p) / math.log(fs_hz / fp_hz)
        n_min = int(math.ceil(n_exact - 1e-12))
        fc_hz = fp_hz / (eps_p ** (1.0 / n_min))
        A_fs_dB = 10.0 * math.log10(1.0 + (fs_hz / fc_hz) ** (2 * n_min))

        computed: Dict[str, Any] = {
            "n_exact": n_exact,
            "n_min": n_min,
            "fc_hz": fc_hz,
            "A_fs_dB": A_fs_dB,
        }
        trap_hints: Dict[str, Callable[[float, float], Optional[str]]] = {
            "n_min": lambda cf, rf: (
                "Truncated floor(n) instead of ceil(n)"
                if int(round(cf)) == int(math.floor(n_exact))
                else None
            ),
            "fc_hz": lambda cf, rf: (
                "Assumed fc == fp (ignoring passband ripple Ap_dB)"
                if _rel_err(cf, fp_hz) < 1e-3
                else None
            ),
        }
        errors.extend(_check_claimed(claimed, computed, cls.CODE, rel_tol=rel_tol, trap_hints=trap_hints))
        return {
            "passed": len(errors) == 0,
            "computed": computed,
            "errors": errors,
            "warnings": warnings,
        }

    @classmethod
    def verify_aliasing_and_adc(
        cls,
        f_sig_hz: Optional[float] = None,
        f_sample_hz: Optional[float] = None,
        N_bits: Optional[float] = None,
        osr: float = 1.0,
        sinad_dB: Optional[float] = None,
        T_K: Optional[float] = None,
        bandwidth_hz: Optional[float] = None,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 2e-3,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        computed: Dict[str, Any] = {}
        trap_hints: Dict[str, Callable[[float, float], Optional[str]]] = {}

        if f_sig_hz is not None and f_sample_hz is not None:
            if f_sample_hz <= 0 or f_sig_hz < 0:
                errors.append({
                    "code": cls.CODE,
                    "field": "aliasing_inputs",
                    "message": "Require f_sample_hz > 0 and f_sig_hz >= 0.",
                })
            else:
                r = f_sig_hz % f_sample_hz
                f_alias = min(r, f_sample_hz - r)
                computed["f_alias_hz"] = f_alias
                computed["nyquist_zone"] = int(math.floor(f_sig_hz / (0.5 * f_sample_hz))) + 1
                raw_mod = r
                trap_hints["f_alias_hz"] = lambda cf, rf, rm=raw_mod: (
                    "Used raw (f_sig mod f_sample) instead of Nyquist folding min(r, fs - r)"
                    if abs(rm - rf) > 1e-6 and _rel_err(cf, rm) < 5e-3
                    else None
                )

        if N_bits is not None:
            if N_bits <= 0 or osr < 1.0:
                errors.append({
                    "code": cls.CODE,
                    "field": "adc_inputs",
                    "message": "Require N_bits > 0 and osr >= 1.0.",
                })
            else:
                sqnr_dB = SQNR_SLOPE * N_bits + SQNR_CONST + 10.0 * math.log10(osr)
                sqnr_wrong_20log = SQNR_SLOPE * N_bits + SQNR_CONST + 20.0 * math.log10(osr)
                computed["sqnr_dB"] = sqnr_dB
                trap_hints["sqnr_dB"] = lambda cf, rf, w20=sqnr_wrong_20log: (
                    "Used 20*log10(OSR) instead of 10*log10(OSR) power processing gain"
                    if osr > 1.0 and _rel_err(cf, w20) < 5e-3
                    else None
                )

        if sinad_dB is not None:
            enob = (sinad_dB - SQNR_CONST) / SQNR_SLOPE
            enob_no_176 = sinad_dB / SQNR_SLOPE
            computed["enob_bits"] = enob
            trap_hints["enob_bits"] = lambda cf, rf, w=enob_no_176: (
                "Omitted -1.76 dB term in IEEE 1241 ENOB = (SINAD - 1.76)/6.02"
                if _rel_err(cf, w) < 5e-3
                else None
            )

        if T_K is not None and bandwidth_hz is not None:
            if T_K <= 0 or bandwidth_hz <= 0:
                errors.append({
                    "code": cls.CODE,
                    "field": "thermal_noise_inputs",
                    "message": "Require T_K > 0 and bandwidth_hz > 0.",
                })
            else:
                p_w = KB_CODATA * T_K * bandwidth_hz
                p_dBm = 10.0 * math.log10(p_w / 1e-3)
                computed["P_noise_W"] = p_w
                computed["P_noise_dBm"] = p_dBm

        errors.extend(_check_claimed(claimed, computed, cls.CODE, rel_tol=rel_tol, trap_hints=trap_hints))
        return {
            "passed": len(errors) == 0,
            "computed": computed,
            "errors": errors,
            "warnings": warnings,
        }


# ---------------------------------------------------------------------------
# 3. Certified 1D Nonlinear Root-Finding via Interval Newton / Krawczyk
# ---------------------------------------------------------------------------
def _down(x: float) -> float:
    return math.nextafter(x, -math.inf) if math.isfinite(x) else x


def _up(x: float) -> float:
    return math.nextafter(x, math.inf) if math.isfinite(x) else x


@dataclass(frozen=True)
class Interval:
    lo: float
    hi: float

    def __post_init__(self) -> None:
        if math.isnan(self.lo) or math.isnan(self.hi) or self.lo > self.hi:
            raise ValueError(f"Invalid interval [{self.lo}, {self.hi}]")

    @classmethod
    def point(cls, x: float) -> "Interval":
        xf = float(x)
        return cls(xf, xf)

    @property
    def mid(self) -> float:
        return 0.5 * (self.lo + self.hi)

    @property
    def width(self) -> float:
        return self.hi - self.lo

    def contains(self, x: float) -> bool:
        return self.lo <= x <= self.hi

    def strictly_inside(self, other: "Interval") -> bool:
        return other.lo < self.lo and self.hi < other.hi

    def intersect(self, other: "Interval") -> Optional["Interval"]:
        lo = max(self.lo, other.lo)
        hi = min(self.hi, other.hi)
        if lo > hi:
            return None
        return Interval(lo, hi)

    def __neg__(self) -> "Interval":
        return Interval(-self.hi, -self.lo)

    def __add__(self, other: Union["Interval", float]) -> "Interval":
        o = other if isinstance(other, Interval) else Interval.point(other)
        return Interval(_down(self.lo + o.lo), _up(self.hi + o.hi))

    def __sub__(self, other: Union["Interval", float]) -> "Interval":
        o = other if isinstance(other, Interval) else Interval.point(other)
        return Interval(_down(self.lo - o.hi), _up(self.hi - o.lo))

    def __mul__(self, other: Union["Interval", float]) -> "Interval":
        o = other if isinstance(other, Interval) else Interval.point(other)
        prods = (self.lo * o.lo, self.lo * o.hi, self.hi * o.lo, self.hi * o.hi)
        return Interval(_down(min(prods)), _up(max(prods)))

    def __truediv__(self, other: Union["Interval", float]) -> "Interval":
        o = other if isinstance(other, Interval) else Interval.point(other)
        if o.lo <= 0.0 <= o.hi:
            raise ZeroDivisionError("Interval division straddling zero")
        inv = Interval(_down(1.0 / o.hi), _up(1.0 / o.lo))
        return self * inv

    def __pow__(self, p: Union[int, float]) -> "Interval":
        if isinstance(p, int) or (isinstance(p, float) and p.is_integer()):
            n = int(p)
            if n == 0:
                return Interval(1.0, 1.0)
            if n == 1:
                return self
            if n > 1:
                if n % 2 == 1:
                    return Interval(_down(self.lo ** n), _up(self.hi ** n))
                if self.lo >= 0.0:
                    return Interval(_down(self.lo ** n), _up(self.hi ** n))
                if self.hi <= 0.0:
                    return Interval(_down(self.hi ** n), _up(self.lo ** n))
                return Interval(0.0, _up(max(abs(self.lo), abs(self.hi)) ** n))
            return Interval(1.0, 1.0) / (self ** (-n))
        # General real power: requires strictly positive base
        if self.lo <= 0.0:
            raise ValueError("Real power on non-positive interval")
        a, b = self.lo ** p, self.hi ** p
        return Interval(_down(min(a, b)), _up(max(a, b)))


def _iv_exp(x: Interval) -> Interval:
    return Interval(_down(math.exp(x.lo)), _up(math.exp(x.hi)))


def _iv_log(x: Interval) -> Interval:
    if x.lo <= 0.0:
        raise ValueError("log domain violation: interval <= 0")
    return Interval(_down(math.log(x.lo)), _up(math.log(x.hi)))


def _iv_log10(x: Interval) -> Interval:
    if x.lo <= 0.0:
        raise ValueError("log10 domain violation: interval <= 0")
    return Interval(_down(math.log10(x.lo)), _up(math.log10(x.hi)))


def _iv_sqrt(x: Interval) -> Interval:
    if x.lo < 0.0:
        raise ValueError("sqrt domain violation: interval < 0")
    return Interval(_down(math.sqrt(x.lo)), _up(math.sqrt(x.hi)))


def _iv_cos(x: Interval) -> Interval:
    if x.width >= 2.0 * math.pi:
        return Interval(-1.0, 1.0)
    vals = [math.cos(x.lo), math.cos(x.hi)]
    k_min = math.ceil(x.lo / math.pi)
    k_max = math.floor(x.hi / math.pi)
    for k in range(k_min, k_max + 1):
        vals.append(1.0 if (k % 2 == 0) else -1.0)
    return Interval(max(-1.0, _down(min(vals))), min(1.0, _up(max(vals))))


def _iv_sin(x: Interval) -> Interval:
    if x.width >= 2.0 * math.pi:
        return Interval(-1.0, 1.0)
    vals = [math.sin(x.lo), math.sin(x.hi)]
    k_min = math.ceil((x.lo - 0.5 * math.pi) / math.pi)
    k_max = math.floor((x.hi - 0.5 * math.pi) / math.pi)
    for k in range(k_min, k_max + 1):
        vals.append(1.0 if (k % 2 == 0) else -1.0)
    return Interval(max(-1.0, _down(min(vals))), min(1.0, _up(max(vals))))


def _iv_tan(x: Interval) -> Interval:
    # Pole guard: tan has poles at pi/2 + k*pi
    k_min = math.ceil((x.lo - 0.5 * math.pi) / math.pi)
    k_max = math.floor((x.hi - 0.5 * math.pi) / math.pi)
    if k_min <= k_max:
        raise ValueError("tan pole inside interval")
    return Interval(_down(math.tan(x.lo)), _up(math.tan(x.hi)))


@dataclass(frozen=True)
class DualInterval:
    val: Interval
    der: Interval

    @classmethod
    def const(cls, c: float) -> "DualInterval":
        return cls(Interval.point(c), Interval.point(0.0))

    @classmethod
    def var(cls, x: Interval) -> "DualInterval":
        return cls(x, Interval.point(1.0))

    def __neg__(self) -> "DualInterval":
        return DualInterval(-self.val, -self.der)

    def __add__(self, o: "DualInterval") -> "DualInterval":
        return DualInterval(self.val + o.val, self.der + o.der)

    def __sub__(self, o: "DualInterval") -> "DualInterval":
        return DualInterval(self.val - o.val, self.der - o.der)

    def __mul__(self, o: "DualInterval") -> "DualInterval":
        return DualInterval(self.val * o.val, self.der * o.val + self.val * o.der)

    def __truediv__(self, o: "DualInterval") -> "DualInterval":
        return DualInterval(
            self.val / o.val,
            (self.der * o.val - self.val * o.der) / (o.val ** 2),
        )


def _dual_pow(base: DualInterval, exp_d: DualInterval) -> DualInterval:
    if exp_d.der.lo == 0.0 and exp_d.der.hi == 0.0 and exp_d.val.lo == exp_d.val.hi:
        p = exp_d.val.lo
        if p == 0.0:
            return DualInterval.const(1.0)
        if p == 1.0:
            return base
        val = base.val ** p
        der = (base.val ** (p - 1.0)) * Interval.point(p) * base.der
        return DualInterval(val, der)
    # General u^v = exp(v * log(u))
    lv = _iv_log(base.val)
    prod_val = exp_d.val * lv
    val = _iv_exp(prod_val)
    prod_der = exp_d.der * lv + exp_d.val * (base.der / base.val)
    return DualInterval(val, val * prod_der)


_SAFE_FUNCS: Dict[str, Callable[[DualInterval], DualInterval]] = {
    "sin": lambda u: DualInterval(_iv_sin(u.val), _iv_cos(u.val) * u.der),
    "cos": lambda u: DualInterval(_iv_cos(u.val), (-_iv_sin(u.val)) * u.der),
    "tan": lambda u: DualInterval(_iv_tan(u.val), u.der / (_iv_cos(u.val) ** 2)),
    "exp": lambda u: (lambda ev: DualInterval(ev, ev * u.der))(_iv_exp(u.val)),
    "log": lambda u: DualInterval(_iv_log(u.val), u.der / u.val),
    "ln": lambda u: DualInterval(_iv_log(u.val), u.der / u.val),
    "log10": lambda u: DualInterval(
        _iv_log10(u.val), u.der / (u.val * Interval.point(math.log(10.0)))
    ),
    "sqrt": lambda u: (
        lambda sv: DualInterval(sv, u.der / (Interval.point(2.0) * sv))
    )(_iv_sqrt(u.val)),
}


def _eval_ast_dual(
    node: ast.AST,
    var_name: str,
    x_dual: DualInterval,
    params: Dict[str, float],
) -> DualInterval:
    if isinstance(node, ast.Expression):
        return _eval_ast_dual(node.body, var_name, x_dual, params)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return DualInterval.const(float(node.value))
    if isinstance(node, ast.Name):
        if node.id == var_name:
            return x_dual
        if node.id == "pi":
            return DualInterval.const(math.pi)
        if node.id == "e":
            return DualInterval.const(math.e)
        if node.id in params:
            return DualInterval.const(float(params[node.id]))
        raise ValueError(f"Unknown symbol in expression: {node.id}")
    if isinstance(node, ast.UnaryOp):
        u = _eval_ast_dual(node.operand, var_name, x_dual, params)
        if isinstance(node.op, ast.UAdd):
            return u
        if isinstance(node.op, ast.USub):
            return -u
        raise ValueError(f"Unsupported unary op: {type(node.op).__name__}")
    if isinstance(node, ast.BinOp):
        a = _eval_ast_dual(node.left, var_name, x_dual, params)
        b = _eval_ast_dual(node.right, var_name, x_dual, params)
        if isinstance(node.op, ast.Add):
            return a + b
        if isinstance(node.op, ast.Sub):
            return a - b
        if isinstance(node.op, ast.Mult):
            return a * b
        if isinstance(node.op, ast.Div):
            return a / b
        if isinstance(node.op, ast.Pow):
            return _dual_pow(a, b)
        raise ValueError(f"Unsupported binary op: {type(node.op).__name__}")
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        fname = node.func.id
        if fname not in _SAFE_FUNCS or len(node.args) != 1 or node.keywords:
            raise ValueError(f"Unsupported function call: {fname}")
        arg = _eval_ast_dual(node.args[0], var_name, x_dual, params)
        return _SAFE_FUNCS[fname](arg)
    raise ValueError(f"Unsupported AST node: {type(node).__name__}")


class IntervalNewtonRootCertifier:
    """Certified 1D nonlinear root verifier via outward-rounded Interval Newton / Krawczyk."""

    CODE = "WAVE65_INTERVAL_NEWTON_FAIL"

    @classmethod
    def certify_root(
        cls,
        expr: str,
        var: str = "x",
        bracket: Tuple[float, float] = (0.0, 1.0),
        claimed_root: Optional[float] = None,
        params: Optional[Dict[str, float]] = None,
        rel_tol: float = 1e-6,
        abs_tol: float = 1e-9,
        max_iter: int = 64,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        p_dict = params or {}

        try:
            tree = ast.parse(expr, mode="eval")
        except SyntaxError as exc:
            return {
                "passed": False,
                "computed": {},
                "errors": [{
                    "code": cls.CODE,
                    "field": "expr",
                    "message": f"Expression parse error: {exc}",
                }],
                "warnings": warnings,
            }

        def eval_dual(iv: Interval) -> DualInterval:
            return _eval_ast_dual(tree, var, DualInterval.var(iv), p_dict)

        try:
            X = Interval(float(bracket[0]), float(bracket[1]))
        except ValueError as exc:
            return {
                "passed": False,
                "computed": {},
                "errors": [{
                    "code": cls.CODE,
                    "field": "bracket",
                    "message": str(exc),
                }],
                "warnings": warnings,
            }

        strict_certified = False
        method_used = "interval_newton"
        iterations = 0

        try:
            f_init = eval_dual(X)
            if not f_init.val.contains(0.0):
                return {
                    "passed": False,
                    "computed": {
                        "root_lo": None,
                        "root_hi": None,
                        "strict_contraction_certified": False,
                        "f_bracket_lo": f_init.val.lo,
                        "f_bracket_hi": f_init.val.hi,
                    },
                    "errors": [{
                        "code": cls.CODE,
                        "field": "bracket",
                        "message": (
                            f"0 not in F([{X.lo}, {X.hi}]) = [{f_init.val.lo:.6g}, {f_init.val.hi:.6g}]; "
                            "certified NO root in bracket."
                        ),
                    }],
                    "warnings": warnings,
                }

            for it in range(1, max_iter + 1):
                iterations = it
                m = X.mid
                fm = eval_dual(Interval.point(m)).val
                dX = eval_dual(X).der

                if not dX.contains(0.0):
                    # Interval Newton step
                    N_X = Interval.point(m) - (fm / dX)
                    if N_X.strictly_inside(X):
                        strict_certified = True
                    inter = X.intersect(N_X)
                    if inter is None:
                        errors.append({
                            "code": cls.CODE,
                            "field": "bracket",
                            "message": "Interval Newton proved NO root exists in bracket.",
                        })
                        return {
                            "passed": False,
                            "computed": {"strict_contraction_certified": False},
                            "errors": errors,
                            "warnings": warnings,
                        }
                    prev_w = X.width
                    X = inter
                    if X.width <= max(1e-15, 1e-14 * max(1.0, abs(X.mid))) or X.width >= prev_w:
                        # Final contraction check on tight interval
                        m2 = X.mid
                        fm2 = eval_dual(Interval.point(m2)).val
                        dX2 = eval_dual(X).der
                        if not dX2.contains(0.0):
                            N2 = Interval.point(m2) - (fm2 / dX2)
                            if N2.strictly_inside(X):
                                strict_certified = True
                        break
                else:
                    # Krawczyk operator fallback + sign-change bisection
                    method_used = "krawczyk_bisect"
                    d_mid = dX.mid
                    if abs(d_mid) > 1e-15:
                        Y = Interval.point(1.0 / d_mid)
                        K_X = Interval.point(m) - Y * fm + (Interval.point(1.0) - Y * dX) * (X - Interval.point(m))
                        if K_X.strictly_inside(X):
                            strict_certified = True
                        inter = X.intersect(K_X)
                        if inter is not None and inter.width < 0.75 * X.width:
                            X = inter
                            continue
                    # Bisect using sign of F(lo), F(m), F(hi)
                    flo = eval_dual(Interval.point(X.lo)).val
                    fhi = eval_dual(Interval.point(X.hi)).val
                    if (flo.hi < 0.0 and fm.lo > 0.0) or (flo.lo > 0.0 and fm.hi < 0.0):
                        X = Interval(X.lo, m)
                    elif (fm.hi < 0.0 and fhi.lo > 0.0) or (fm.lo > 0.0 and fhi.hi < 0.0):
                        X = Interval(m, X.hi)
                    else:
                        # Neither half has strict opposite signs; stop tightening
                        break
                    if X.width <= max(1e-15, 1e-14 * max(1.0, abs(X.mid))):
                        break
        except Exception as exc:
            return {
                "passed": False,
                "computed": {"strict_contraction_certified": False},
                "errors": [{
                    "code": cls.CODE,
                    "field": "evaluation",
                    "message": f"Interval evaluation failed (domain/pole error): {exc}",
                }],
                "warnings": warnings,
            }

        # Verify certified enclosure by checking tiny expanded neighborhood if not yet strict
        if not strict_certified:
            rad = max(1e-12 * max(1.0, abs(X.mid)), 4.0 * X.width)
            X_exp = Interval(max(bracket[0], X.mid - rad), min(bracket[1], X.mid + rad))
            try:
                d_exp = eval_dual(X_exp).der
                if not d_exp.contains(0.0):
                    fm_exp = eval_dual(Interval.point(X_exp.mid)).val
                    N_exp = Interval.point(X_exp.mid) - (fm_exp / d_exp)
                    if N_exp.strictly_inside(X_exp):
                        strict_certified = True
                        inter2 = X_exp.intersect(N_exp)
                        if inter2 is not None and inter2.width < X.width:
                            X = inter2
            except Exception:
                pass

        computed: Dict[str, Any] = {
            "root_mid": X.mid,
            "root_lo": X.lo,
            "root_hi": X.hi,
            "enclosure_width": X.width,
            "iterations": iterations,
            "method": method_used,
            "strict_contraction_certified": strict_certified,
        }

        if not strict_certified:
            warnings.append(
                f"Root enclosed in [{X.lo:.12g}, {X.hi:.12g}] without strict contraction proof."
            )

        if claimed_root is not None:
            cr = float(claimed_root)
            tol = max(abs_tol, rel_tol * max(1.0, abs(X.mid)))
            dist_to_enclosure = 0.0 if X.contains(cr) else min(abs(cr - X.lo), abs(cr - X.hi))
            if dist_to_enclosure > tol:
                out_of_bracket = not (bracket[0] <= cr <= bracket[1])
                hint = (
                    " [TRAP: Claimed root lies outside target physical branch/bracket]"
                    if out_of_bracket
                    else " [TRAP: Claimed root disagrees with certified interval enclosure]"
                )
                errors.append({
                    "code": cls.CODE,
                    "field": "claimed_root",
                    "claimed": cr,
                    "expected": X.mid,
                    "enclosure": [X.lo, X.hi],
                    "message": (
                        f"claimed_root={cr:.10g} outside certified enclosure "
                        f"[{X.lo:.12g}, {X.hi:.12g}] (dist={dist_to_enclosure:.3e}, tol={tol:.3e}){hint}"
                    ),
                })

        return {
            "passed": len(errors) == 0,
            "computed": computed,
            "errors": errors,
            "warnings": warnings,
        }


# ---------------------------------------------------------------------------
# 4. Unified Wave 65 Gate Runner
# ---------------------------------------------------------------------------
def run_wave65_spillway_dsp_ivnewton_guard(
    spillway_spec: Optional[Dict[str, Any]] = None,
    butterworth_spec: Optional[Dict[str, Any]] = None,
    dsp_adc_spec: Optional[Dict[str, Any]] = None,
    root_cert_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Wave 65 gate runner for APEX-HERMES v10.51."""
    blocking_errors: List[Dict[str, Any]] = []
    warnings: List[str] = []
    metrics: Dict[str, Any] = {}

    if spillway_spec:
        res = OgeeSpillwayHydraulicsVerifier.verify_spillway(**spillway_spec)
        metrics["spillway"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if butterworth_spec:
        res = DSPBandwidthADCVerifier.verify_butterworth(**butterworth_spec)
        metrics["butterworth"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if dsp_adc_spec:
        res = DSPBandwidthADCVerifier.verify_aliasing_and_adc(**dsp_adc_spec)
        metrics["dsp_adc"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if root_cert_spec:
        res = IntervalNewtonRootCertifier.certify_root(**root_cert_spec)
        metrics["interval_newton"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    return {
        "passed": len(blocking_errors) == 0,
        "blocking_errors": blocking_errors,
        "warnings": warnings,
        "metrics": metrics,
    }


# ---------------------------------------------------------------------------
# 5. Self-Tests (Verified Benchmarks + Adversarial Sabotage Traps)
# ---------------------------------------------------------------------------
def _run_selftests() -> None:
    # --- 1. Clean USACE/USBR Ogee Spillway Benchmark ---
    r_sp = OgeeSpillwayHydraulicsVerifier.verify_spillway(
        L_m=30.0, He_m=3.0, C_si=2.18, N_piers=2, Kp=0.01, Ka=0.10,
        Z_m=25.0, B_basin_m=30.0, head_loss_frac=0.10,
        ogee_x_m=3.0, ogee_Hd_m=3.0, ogee_K=0.500, ogee_n=1.85,
        claimed={
            "L_eff_m": 29.2800,
            "Q_m3_s": 331.6725,
            "q_m2_s": 11.05575,
            "E1_m": 25.20,
            "yc_m": 2.3183,
            "y1_m": 0.502238,
            "V1_m_s": 22.0130,
            "Fr1": 9.9172,
            "y2_m": 6.7973,
            "dE_m": 18.2679,
            "eta_jump": 0.724917,
            "sigma_cav": 0.4296,
            "cavitation_risk": True,
            "y_ogee_m": -1.5000,
        },
    )
    assert r_sp["passed"], f"Clean spillway failed: {r_sp['errors']}"

    # Sabotage 1a: US customary C=3.95 used in SI meters (+81.19%)
    s_sp1 = OgeeSpillwayHydraulicsVerifier.verify_spillway(
        L_m=30.0, He_m=3.0, C_si=2.18, N_piers=2, Kp=0.01, Ka=0.10,
        claimed={"Q_m3_s": 600.97},
    )
    assert not s_sp1["passed"] and s_sp1["errors"][0]["code"] == "WAVE65_SPILLWAY_HYDRAULICS_FAIL"
    assert "US customary" in s_sp1["errors"][0]["message"]

    # Sabotage 1b: Subcritical root trap (y=25.19 m instead of supercritical y1=0.5022 m)
    s_sp2 = OgeeSpillwayHydraulicsVerifier.verify_spillway(
        L_m=30.0, He_m=3.0, C_si=2.18, N_piers=2, Kp=0.01, Ka=0.10,
        Z_m=25.0, B_basin_m=30.0, head_loss_frac=0.10,
        claimed={"y1_m": 25.19},
    )
    assert not s_sp2["passed"] and "subcritical" in s_sp2["errors"][0]["message"].lower()

    # Sabotage 1c: Contraction omitted (Q=339.83) & He^(1/2) trap (Q=110.56)
    s_sp3 = OgeeSpillwayHydraulicsVerifier.verify_spillway(
        L_m=30.0, He_m=3.0, C_si=2.18, N_piers=2, Kp=0.01, Ka=0.10,
        claimed={"Q_m3_s": 339.83},
    )
    assert not s_sp3["passed"] and "contraction" in s_sp3["errors"][0]["message"].lower()

    # --- 2. Clean DSP Butterworth, Aliasing, IEEE 1241 ADC & Thermal Noise ---
    r_bw = DSPBandwidthADCVerifier.verify_butterworth(
        fp_hz=1000.0, fs_hz=2000.0, Ap_dB=1.0, As_dB=40.0,
        claimed={"n_min": 8, "fc_hz": 1088.1195, "A_fs_dB": 42.2968},
    )
    assert r_bw["passed"], f"Clean Butterworth failed: {r_bw['errors']}"

    r_adc = DSPBandwidthADCVerifier.verify_aliasing_and_adc(
        f_sig_hz=37000.0, f_sample_hz=20000.0,
        N_bits=12, osr=16.0, sinad_dB=68.0,
        T_K=290.0, bandwidth_hz=1e6,
        claimed={
            "f_alias_hz": 3000.0,
            "sqnr_dB": 86.0493,
            "enob_bits": 11.0021,
            "P_noise_dBm": -113.9752,
        },
    )
    assert r_adc["passed"], f"Clean DSP/ADC failed: {r_adc['errors']}"

    # Sabotage 2a: Raw mod aliasing (17000 Hz instead of 3000 Hz)
    s_adc1 = DSPBandwidthADCVerifier.verify_aliasing_and_adc(
        f_sig_hz=37000.0, f_sample_hz=20000.0, claimed={"f_alias_hz": 17000.0},
    )
    assert not s_adc1["passed"] and "Nyquist folding" in s_adc1["errors"][0]["message"]

    # Sabotage 2b: 20*log10(OSR) trap (98.09 dB instead of 86.05 dB) + omitted 1.76 dB in ENOB
    s_adc2 = DSPBandwidthADCVerifier.verify_aliasing_and_adc(
        N_bits=12, osr=16.0, sinad_dB=68.0,
        claimed={"sqnr_dB": 98.09, "enob_bits": 11.2946},
    )
    assert not s_adc2["passed"] and len(s_adc2["errors"]) == 2

    # --- 3. Clean Certified Interval Newton / Krawczyk Root-Finding ---
    # 3a. Kepler equation: E - e*sin(E) - M = 0 (e=0.5, M=1.0)
    r_kep = IntervalNewtonRootCertifier.certify_root(
        expr="E - ecc * sin(E) - M", var="E", bracket=(0.5, 2.5),
        params={"ecc": 0.5, "M": 1.0}, claimed_root=1.498701133518,
    )
    assert r_kep["passed"] and r_kep["computed"]["strict_contraction_certified"], f"Kepler failed: {r_kep}"

    # 3b. Heisler plane-wall eigenvalue: x*tan(x) - Bi = 0 (Bi=1.0, first root in (0, pi/2))
    r_hei = IntervalNewtonRootCertifier.certify_root(
        expr="x * tan(x) - Bi", var="x", bracket=(0.1, 1.45),
        params={"Bi": 1.0}, claimed_root=0.86033358901938,
    )
    assert r_hei["passed"] and r_hei["computed"]["strict_contraction_certified"], f"Heisler failed: {r_hei}"
    assert r_hei["computed"]["enclosure_width"] < 1e-12

    # 3c. Colebrook-White: 1/sqrt(f) + 2*log10(eps_D/3.7 + 2.51/(Re*sqrt(f))) = 0
    r_col = IntervalNewtonRootCertifier.certify_root(
        expr="1/sqrt(f) + 2*log10(eps_D/3.7 + 2.51/(Re*sqrt(f)))",
        var="f", bracket=(0.008, 0.08),
        params={"eps_D": 0.001, "Re": 1e5}, claimed_root=0.02217453594,
    )
    assert r_col["passed"] and r_col["computed"]["strict_contraction_certified"], f"Colebrook failed: {r_col}"

    # Sabotage 3a: Wrong Heisler branch (xi_2 = 3.4256 instead of xi_1 = 0.86033)
    s_hei = IntervalNewtonRootCertifier.certify_root(
        expr="x * tan(x) - Bi", var="x", bracket=(0.1, 1.45),
        params={"Bi": 1.0}, claimed_root=3.425618459,
    )
    assert not s_hei["passed"] and s_hei["errors"][0]["code"] == "WAVE65_INTERVAL_NEWTON_FAIL"

    # Sabotage 3b: Spurious Colebrook friction factor (0.025 vs 0.0221745)
    s_col = IntervalNewtonRootCertifier.certify_root(
        expr="1/sqrt(f) + 2*log10(eps_D/3.7 + 2.51/(Re*sqrt(f)))",
        var="f", bracket=(0.008, 0.08),
        params={"eps_D": 0.001, "Re": 1e5}, claimed_root=0.025,
    )
    assert not s_col["passed"]

    # --- 4. Unified Runner Clean & Sabotage ---
    clean_u = run_wave65_spillway_dsp_ivnewton_guard(
        spillway_spec=dict(L_m=30.0, He_m=3.0, C_si=2.18, N_piers=2, Kp=0.01, Ka=0.10, Z_m=25.0, B_basin_m=30.0, claimed={"Q_m3_s": 331.6725, "y1_m": 0.502238}),
        butterworth_spec=dict(fp_hz=1000.0, fs_hz=2000.0, Ap_dB=1.0, As_dB=40.0, claimed={"n_min": 8, "fc_hz": 1088.1195}),
        dsp_adc_spec=dict(f_sig_hz=37000.0, f_sample_hz=20000.0, N_bits=12, osr=16.0, sinad_dB=68.0, T_K=290.0, bandwidth_hz=1e6, claimed={"f_alias_hz": 3000.0, "sqnr_dB": 86.0493, "enob_bits": 11.0021, "P_noise_dBm": -113.9752}),
        root_cert_spec=dict(expr="x * tan(x) - Bi", var="x", bracket=(0.1, 1.45), params={"Bi": 1.0}, claimed_root=0.86033358901938),
    )
    assert clean_u["passed"], f"Unified clean failed: {clean_u['blocking_errors']}"

    sab_u = run_wave65_spillway_dsp_ivnewton_guard(
        spillway_spec=dict(L_m=30.0, He_m=3.0, C_si=2.18, N_piers=2, Kp=0.01, Ka=0.10, Z_m=25.0, B_basin_m=30.0, claimed={"Q_m3_s": 600.97, "y1_m": 25.19}),
        dsp_adc_spec=dict(f_sig_hz=37000.0, f_sample_hz=20000.0, N_bits=12, osr=16.0, claimed={"f_alias_hz": 17000.0, "sqnr_dB": 98.09}),
        root_cert_spec=dict(expr="x * tan(x) - Bi", var="x", bracket=(0.1, 1.45), params={"Bi": 1.0}, claimed_root=3.4256),
    )
    codes = {e["code"] for e in sab_u["blocking_errors"]}
    assert not sab_u["passed"] and codes == {
        "WAVE65_SPILLWAY_HYDRAULICS_FAIL",
        "WAVE65_DSP_FILTER_ADC_FAIL",
        "WAVE65_INTERVAL_NEWTON_FAIL",
    }

    print(
        "WAVE 65 SPILLWAY + DSP/ADC + INTERVAL-NEWTON SELFTESTS PASSED "
        f"(Q={r_sp['computed']['Q_m3_s']:.2f}m3/s, y1={r_sp['computed']['y1_m']:.4f}m, "
        f"bw_n={r_bw['computed']['n_min']}, f_alias={r_adc['computed']['f_alias_hz']:.0f}Hz, "
        f"heisler_w={r_hei['computed']['enclosure_width']:.2e}, strict=True, sabotage_codes={len(codes)}/3)"
    )


if __name__ == "__main__":
    _run_selftests()
