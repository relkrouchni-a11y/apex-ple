#!/usr/bin/env python3
"""
APEX-HERMES v10.52 — Wave 66 Deterministic Engineering Verifiers & Exact Sturm/SOS Certifier
============================================================================================
Pure Python stdlib (zero eval/exec, zero external runtime dependencies).

Modules:
1. OpenChannelGVFVerifier (USACE EM 1110-2-1416, HEC-RAS v6.5/v6.6, FHWA HDS-5, Chow):
   - Trapezoidal / rectangular (z=0) channel normal depth y_n (SI Manning k=1.0) & critical depth y_c
   - Slope & GVF profile classification (M1/M2/M3, S1/S2/S3, C, H, A)
   - Direct-Step Method integration (Avg Sf, Avg Conveyance, Geometric Sf, Harmonic Sf)
   - Trap detection: US customary k=1.486/1.49 in SI, sign flip in dx, omitted velocity head, 1-step collapse

2. PEMFCElectrochemVerifier (NIST CODATA 2022, NIST WebBook, DOE 2026 PEMFC/Electrolysis):
   - Reversible Nernst potential E_nernst(T, P_H2, P_O2), Tafel activation, ohmic (ASR), concentration loss
   - Stack voltage, power, Faraday H2 consumption/supply, LHV (1.253 V) vs HHV (1.481 V) efficiency & heat rejection
   - Trap detection: ASR Ohm*cm^2 vs Ohm*m^2 (10^4x), n=2 omission in Faraday (2x), LHV/HHV mixup, log10 vs ln

3. ExactSturmSOSCertifier (arXiv:2612.38880, arXiv:2608.19240, arXiv:2612.02656):
   - Exact rational (fractions.Fraction) Sturm sequence with primitive scaling & zero floating-point error
   - Exact distinct real-root counting on (a, b] / (a, b) and certified polynomial positivity P(x) > lb on [a, b]
   - Exact rational symmetric LDL^T PD/PSD Gram-matrix certification (catching tiny negative pivots like -1e-6)
   - Exact rational Routh-Hurwitz stability certification (all roots in Re(s) < 0)
"""

from __future__ import annotations

import math
from fractions import Fraction
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union


# ---------------------------------------------------------------------------
# Constants (SI / NIST CODATA 2022)
# ---------------------------------------------------------------------------
G_STD = 9.81
R_GAS = 8.31446261815324          # J/(mol*K) exact CODATA 2022
F_FARADAY = 96485.33212331001     # C/mol exact CODATA 2022
M_H2_KG_MOL = 2.01588e-3          # kg/mol
M_O2_KG_MOL = 31.9988e-3          # kg/mol
V_TH_LHV = 1.253                  # V (vapor H2O product)
V_TH_HHV = 1.481                  # V (liquid H2O product)


def _rel_err(claimed: float, ref: float) -> float:
    return abs(claimed - ref) / max(abs(ref), 1e-12)


def _check_claimed(
    claimed: Optional[Dict[str, Any]],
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
        if isinstance(r_val, (bool, str)) or isinstance(c_val, (bool, str)):
            if str(c_val).strip().upper() != str(r_val).strip().upper():
                errors.append({
                    "code": code,
                    "field": key,
                    "claimed": c_val,
                    "expected": r_val,
                    "message": f"{key}: claimed={c_val!r} != expected={r_val!r}",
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
# 1. Open-Channel Gradually Varied Flow (GVF) Backwater Verifier
# ---------------------------------------------------------------------------
class OpenChannelGVFVerifier:
    """Deterministic SI verifier for HEC-RAS / USACE EM 1110-2-1416 GVF profiles."""

    CODE = "WAVE66_GVF_BACKWATER_FAIL"

    @staticmethod
    def _section_props(y: float, b: float, z: float, Q: float, n: float, g: float) -> Dict[str, float]:
        A = (b + z * y) * y
        P = b + 2.0 * y * math.sqrt(1.0 + z * z)
        R = A / P
        T = b + 2.0 * z * y
        D = A / T
        V = Q / A
        K = (1.0 / n) * A * (R ** (2.0 / 3.0))
        Sf = (Q / K) ** 2
        E = y + (V * V) / (2.0 * g)
        Fr = V / math.sqrt(g * D)
        return {"A": A, "P": P, "R": R, "T": T, "D": D, "V": V, "K": K, "Sf": Sf, "E": E, "Fr": Fr}

    @classmethod
    def _solve_normal_depth(cls, b: float, z: float, n: float, S0: float, Q: float, k_manning: float = 1.0) -> float:
        target = n * Q / (k_manning * math.sqrt(S0))

        def f(y: float) -> float:
            A = (b + z * y) * y
            P = b + 2.0 * y * math.sqrt(1.0 + z * z)
            return A * ((A / P) ** (2.0 / 3.0)) - target

        lo, hi = 1e-6, 1.0
        while f(hi) < 0.0:
            hi *= 2.0
        for _ in range(100):
            mid = 0.5 * (lo + hi)
            if f(mid) < 0.0:
                lo = mid
            else:
                hi = mid
        return 0.5 * (lo + hi)

    @classmethod
    def _solve_critical_depth(cls, b: float, z: float, Q: float, g: float) -> float:
        def f(y: float) -> float:
            A = (b + z * y) * y
            T = b + 2.0 * z * y
            return (Q * Q * T) / (g * A * A * A) - 1.0

        lo, hi = 1e-6, 1.0
        while f(hi) > 0.0:
            hi *= 2.0
        for _ in range(100):
            mid = 0.5 * (lo + hi)
            if f(mid) > 0.0:
                lo = mid
            else:
                hi = mid
        return 0.5 * (lo + hi)

    @classmethod
    def verify_gvf(
        cls,
        b_m: float,
        z_side: float,
        n_manning: float,
        S0: float,
        Q_m3_s: float,
        y_start_m: Optional[float] = None,
        y_end_m: Optional[float] = None,
        n_steps: int = 7,
        friction_mode: str = "avg_sf",
        g: float = G_STD,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 2e-3,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if b_m <= 0 or z_side < 0 or n_manning <= 0 or Q_m3_s <= 0 or g <= 0:
            return {
                "passed": False,
                "computed": {},
                "errors": [{
                    "code": cls.CODE,
                    "field": "inputs",
                    "message": "Invalid non-positive channel geometry/n/Q/g.",
                }],
                "warnings": warnings,
            }

        yc = cls._solve_critical_depth(b_m, z_side, Q_m3_s, g)
        pc = cls._section_props(yc, b_m, z_side, Q_m3_s, n_manning, g)
        Sc = pc["Sf"]

        yn: Optional[float] = None
        yn_us_trap: Optional[float] = None
        if S0 > 0:
            yn = cls._solve_normal_depth(b_m, z_side, n_manning, S0, Q_m3_s, k_manning=1.0)
            yn_us_trap = cls._solve_normal_depth(b_m, z_side, n_manning, S0, Q_m3_s, k_manning=1.486)
            if abs(S0 - Sc) / max(Sc, 1e-12) < 1e-6:
                slope_class = "C"
            elif S0 < Sc:
                slope_class = "M"
            else:
                slope_class = "S"
        elif S0 == 0:
            slope_class = "H"
        else:
            slope_class = "A"

        computed: Dict[str, Any] = {
            "yc_m": yc,
            "Sc": Sc,
            "slope_class": slope_class,
        }
        if yn is not None:
            computed["yn_m"] = yn

        L_us_trap: Optional[float] = None
        L_no_vel_trap: Optional[float] = None

        if y_start_m is not None:
            if y_start_m <= 0:
                errors.append({"code": cls.CODE, "field": "y_start_m", "message": "y_start_m must be > 0."})
            else:
                # Classify GVF profile
                if slope_class == "M" and yn is not None:
                    zone = "1" if y_start_m > yn else ("2" if y_start_m > yc else "3")
                elif slope_class == "S" and yn is not None:
                    zone = "1" if y_start_m > yc else ("2" if y_start_m > yn else "3")
                elif slope_class in ("H", "A"):
                    zone = "2" if y_start_m > yc else "3"
                else:
                    zone = "1" if y_start_m > yc else "3"
                computed["profile_type"] = f"{slope_class}{zone}"

                p1 = cls._section_props(y_start_m, b_m, z_side, Q_m3_s, n_manning, g)
                computed.update({
                    "E_start_m": p1["E"],
                    "Sf_start": p1["Sf"],
                    "Fr_start": p1["Fr"],
                })

                if y_end_m is not None and n_steps >= 1:
                    if y_end_m <= 0:
                        errors.append({"code": cls.CODE, "field": "y_end_m", "message": "y_end_m must be > 0."})
                    else:
                        dy = (y_end_m - y_start_m) / n_steps
                        dx_total = 0.0
                        dx_no_vel = 0.0
                        dx_us_k = 0.0
                        for i in range(n_steps):
                            ya = y_start_m + i * dy
                            yb = y_start_m + (i + 1) * dy
                            pa = cls._section_props(ya, b_m, z_side, Q_m3_s, n_manning, g)
                            pb = cls._section_props(yb, b_m, z_side, Q_m3_s, n_manning, g)
                            if friction_mode == "avg_conveyance":
                                sf_bar = ((2.0 * Q_m3_s) / (pa["K"] + pb["K"])) ** 2
                            elif friction_mode == "geom_sf":
                                sf_bar = math.sqrt(pa["Sf"] * pb["Sf"])
                            elif friction_mode == "harm_sf":
                                sf_bar = 2.0 * pa["Sf"] * pb["Sf"] / (pa["Sf"] + pb["Sf"])
                            else:
                                sf_bar = 0.5 * (pa["Sf"] + pb["Sf"])
                            denom = S0 - sf_bar
                            if abs(denom) < 1e-12:
                                errors.append({
                                    "code": cls.CODE,
                                    "field": "direct_step",
                                    "message": "S0 == Sf_bar singularity encountered during Direct-Step integration.",
                                })
                                break
                            dx_total += (pb["E"] - pa["E"]) / denom
                            dx_no_vel += (yb - ya) / denom
                            sf_us = sf_bar / (1.486 ** 2)
                            if abs(S0 - sf_us) > 1e-12:
                                dx_us_k += (pb["E"] - pa["E"]) / (S0 - sf_us)

                        p2 = cls._section_props(y_end_m, b_m, z_side, Q_m3_s, n_manning, g)
                        L_us_trap = abs(dx_us_k)
                        L_no_vel_trap = abs(dx_no_vel)
                        computed.update({
                            "E_end_m": p2["E"],
                            "Sf_end": p2["Sf"],
                            "Fr_end": p2["Fr"],
                            "delta_x_m": dx_total,
                            "L_backwater_m": abs(dx_total),
                        })

        trap_hints: Dict[str, Callable[[float, float], Optional[str]]] = {
            "yn_m": lambda cf, rf: (
                "Used US customary Manning k=1.486/1.49 in SI units"
                if (yn_us_trap is not None and _rel_err(cf, yn_us_trap) < 1e-2)
                else None
            ),
            "delta_x_m": lambda cf, rf: (
                "Sign flip in Direct-Step (E2-E1)/(S0-Sf_bar): placed backwater curve downstream"
                if _rel_err(cf, -rf) < 5e-3
                else None
            ),
            "L_backwater_m": lambda cf, rf: (
                "Used US customary Manning k=1.486/1.49 in SI units"
                if (L_us_trap is not None and _rel_err(cf, L_us_trap) < 1.5e-2)
                else (
                    "Omitted velocity head V^2/(2g) in specific energy E"
                    if (L_no_vel_trap is not None and _rel_err(cf, L_no_vel_trap) < 5e-3)
                    else None
                )
            ),
        }

        errors.extend(_check_claimed(claimed, computed, cls.CODE, rel_tol=rel_tol, trap_hints=trap_hints))
        return {
            "passed": len(errors) == 0,
            "computed": computed,
            "errors": errors,
            "warnings": warnings,
        }


# ---------------------------------------------------------------------------
# 2. PEM Fuel Cell (PEMFC) & Electrolyzer Electrochemistry Verifier
# ---------------------------------------------------------------------------
class PEMFCElectrochemVerifier:
    """Deterministic SI verifier for PEMFC Nernst/Tafel/Ohmic/Conc losses & Faraday balance."""

    CODE = "WAVE66_PEMFC_ELECTROCHEM_FAIL"

    @classmethod
    def verify_pemfc(
        cls,
        T_K: float,
        P_H2_atm: float,
        P_O2_atm: float,
        A_cell_cm2: float,
        j_A_cm2: float,
        j0_A_cm2: float,
        alpha: float = 0.5,
        n_e: int = 2,
        asr_ohm_cm2: float = 0.15,
        j_lim_A_cm2: float = 1.5,
        N_cell: int = 1,
        P_H2O_ref: float = 1.0,
        lambda_H2: float = 1.0,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 2e-3,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if (
            T_K <= 0 or P_H2_atm <= 0 or P_O2_atm <= 0 or P_H2O_ref <= 0
            or A_cell_cm2 <= 0 or j_A_cm2 <= 0 or j0_A_cm2 <= 0
            or alpha <= 0 or n_e <= 0 or asr_ohm_cm2 < 0 or N_cell < 1
        ):
            return {
                "passed": False,
                "computed": {},
                "errors": [{
                    "code": cls.CODE,
                    "field": "inputs",
                    "message": "Invalid non-positive PEMFC operating parameters.",
                }],
                "warnings": warnings,
            }

        if j_A_cm2 >= j_lim_A_cm2:
            return {
                "passed": False,
                "computed": {},
                "errors": [{
                    "code": cls.CODE,
                    "field": "j_A_cm2",
                    "message": f"Current density j={j_A_cm2} >= limiting current density j_lim={j_lim_A_cm2}.",
                }],
                "warnings": warnings,
            }

        E0_T = 1.229 - 8.5e-4 * (T_K - 298.15)
        nernst_term = (R_GAS * T_K / (2.0 * F_FARADAY)) * math.log((P_H2_atm * math.sqrt(P_O2_atm)) / P_H2O_ref)
        E_nernst = E0_T + nernst_term

        eta_act = (R_GAS * T_K / (alpha * n_e * F_FARADAY)) * math.log(j_A_cm2 / j0_A_cm2) if j_A_cm2 > j0_A_cm2 else 0.0
        eta_ohm = j_A_cm2 * asr_ohm_cm2
        eta_conc = -(R_GAS * T_K / (n_e * F_FARADAY)) * math.log(1.0 - j_A_cm2 / j_lim_A_cm2)

        V_cell = E_nernst - eta_act - eta_ohm - eta_conc
        I_A = j_A_cm2 * A_cell_cm2
        V_stack = N_cell * V_cell
        P_stack_W = V_stack * I_A

        n_dot_H2 = (N_cell * I_A) / (2.0 * F_FARADAY)
        m_dot_H2_cons_kg_s = n_dot_H2 * M_H2_KG_MOL
        m_dot_H2_cons_g_s = m_dot_H2_cons_kg_s * 1e3
        m_dot_H2_sup_g_s = lambda_H2 * m_dot_H2_cons_g_s

        eta_LHV = V_cell / V_TH_LHV
        eta_HHV = V_cell / V_TH_HHV
        Q_rej_HHV_W = N_cell * I_A * (V_TH_HHV - V_cell)
        Q_rej_LHV_W = N_cell * I_A * (V_TH_LHV - V_cell)

        computed: Dict[str, Any] = {
            "E0_T_V": E0_T,
            "E_nernst_V": E_nernst,
            "eta_act_V": eta_act,
            "eta_ohm_V": eta_ohm,
            "eta_conc_V": eta_conc,
            "V_cell_V": V_cell,
            "I_A": I_A,
            "V_stack_V": V_stack,
            "P_stack_W": P_stack_W,
            "m_dot_H2_cons_kg_s": m_dot_H2_cons_kg_s,
            "m_dot_H2_cons_g_s": m_dot_H2_cons_g_s,
            "m_dot_H2_sup_g_s": m_dot_H2_sup_g_s,
            "eta_LHV": eta_LHV,
            "eta_HHV": eta_HHV,
            "Q_rej_HHV_W": Q_rej_HHV_W,
            "Q_rej_LHV_W": Q_rej_LHV_W,
        }

        trap_hints: Dict[str, Callable[[float, float], Optional[str]]] = {
            "eta_ohm_V": lambda cf, rf: (
                "ASR unit mismatch (Ohm*cm^2 vs Ohm*m^2: factor 10^4 error)"
                if (rf > 0 and (abs(cf / rf - 1e4) < 500 or abs(cf / rf - 1e-4) < 5e-5))
                else None
            ),
            "eta_act_V": lambda cf, rf: (
                "Used log10 instead of natural log ln (factor 1/ln(10) = 0.4343 error)"
                if (rf > 0 and abs(cf / rf - (1.0 / math.log(10.0))) < 0.02)
                else None
            ),
            "m_dot_H2_cons_g_s": lambda cf, rf: (
                "Omitted n=2 electrons per H2 in Faraday's law (2x overestimate)"
                if (rf > 0 and abs(cf / rf - 2.0) < 0.03)
                else None
            ),
            "eta_LHV": lambda cf, rf: (
                "Confused HHV (1.481 V) with LHV (1.253 V) thermoneutral voltage"
                if _rel_err(cf, eta_HHV) < 5e-3
                else None
            ),
            "eta_HHV": lambda cf, rf: (
                "Confused LHV (1.253 V) with HHV (1.481 V) thermoneutral voltage"
                if _rel_err(cf, eta_LHV) < 5e-3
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


# ---------------------------------------------------------------------------
# 3. Exact Rational Sturm Sequence, Positivity & LDL^T / Routh-Hurwitz Certifier
# ---------------------------------------------------------------------------
def _to_frac(v: Union[int, float, str, Fraction]) -> Fraction:
    if isinstance(v, Fraction):
        return v
    if isinstance(v, int):
        return Fraction(v)
    if isinstance(v, str):
        return Fraction(v.strip())
    # Convert float via str() to avoid binary float noise on textbook decimals like 0.1
    return Fraction(str(v))


def _poly_trim(p: List[Fraction]) -> List[Fraction]:
    out = list(p)
    while len(out) > 1 and out[-1] == 0:
        out.pop()
    return out


def _poly_primitive(p: List[Fraction]) -> List[Fraction]:
    """Scale polynomial by a positive rational to prevent coefficient bloat while preserving signs."""
    p = _poly_trim(p)
    if len(p) == 1 and p[0] == 0:
        return p
    lcm_d = 1
    for c in p:
        lcm_d = math.lcm(lcm_d, c.denominator)
    ints = [int(c * lcm_d) for c in p]
    g = 0
    for iv in ints:
        g = math.gcd(g, abs(iv))
    if g <= 0:
        return p
    return [Fraction(iv // g, 1) for iv in ints]


def _poly_deriv(p: List[Fraction]) -> List[Fraction]:
    if len(p) <= 1:
        return [Fraction(0)]
    return _poly_trim([p[i] * i for i in range(1, len(p))])


def _poly_divmod(a: List[Fraction], b: List[Fraction]) -> Tuple[List[Fraction], List[Fraction]]:
    a = _poly_trim(a)
    b = _poly_trim(b)
    if len(b) == 1 and b[0] == 0:
        raise ZeroDivisionError("Polynomial division by zero")
    deg_a = len(a) - 1
    deg_b = len(b) - 1
    if deg_a < deg_b:
        return [Fraction(0)], a
    rem = list(a)
    q = [Fraction(0)] * (deg_a - deg_b + 1)
    lead_b = b[-1]
    for i in range(deg_a - deg_b, -1, -1):
        coeff = rem[i + deg_b] / lead_b
        q[i] = coeff
        if coeff != 0:
            for j in range(deg_b + 1):
                rem[i + j] -= coeff * b[j]
    return _poly_trim(q), _poly_trim(rem)


def _poly_gcd(a: List[Fraction], b: List[Fraction]) -> List[Fraction]:
    a = _poly_primitive(a)
    b = _poly_primitive(b)
    while not (len(b) == 1 and b[0] == 0):
        _, r = _poly_divmod(a, b)
        a, b = b, _poly_primitive(r)
    if a[-1] < 0:
        a = [-c for c in a]
    return a


def _poly_eval(p: List[Fraction], x: Fraction) -> Fraction:
    acc = Fraction(0)
    for c in reversed(p):
        acc = acc * x + c
    return acc


def _sign_variations(vals: Sequence[int]) -> int:
    nz = [s for s in vals if s != 0]
    return sum(1 for i in range(len(nz) - 1) if nz[i] * nz[i + 1] < 0)


def _sturm_chain(coeffs: Sequence[Union[int, float, str, Fraction]]) -> List[List[Fraction]]:
    p = _poly_trim([_to_frac(c) for c in coeffs])
    if len(p) <= 1:
        return [p]
    dp = _poly_deriv(p)
    g = _poly_gcd(p, dp)
    p0, _ = _poly_divmod(p, g)
    # Preserve original leading sign so positivity checks remain faithful
    if p0[-1] * p[-1] < 0:
        p0 = [-c for c in p0]
    p0 = _poly_primitive(p0)
    p1 = _poly_primitive(_poly_deriv(p0))
    chain = [p0, p1]
    while len(chain[-1]) > 1:
        _, r = _poly_divmod(chain[-2], chain[-1])
        if len(r) == 1 and r[0] == 0:
            break
        chain.append(_poly_primitive([-c for c in r]))
    return chain


def _sturm_count_half_open(chain: List[List[Fraction]], a: Fraction, b: Fraction) -> int:
    """Exact number of distinct real roots in (a, b]."""
    sa = [1 if v > 0 else (-1 if v < 0 else 0) for v in (_poly_eval(p, a) for p in chain)]
    sb = [1 if v > 0 else (-1 if v < 0 else 0) for v in (_poly_eval(p, b) for p in chain)]
    return _sign_variations(sa) - _sign_variations(sb)


class ExactSturmSOSCertifier:
    """Zero-dependency exact rational Sturm, polynomial positivity, LDL^T & Routh-Hurwitz certifier."""

    CODE = "WAVE66_STURM_SOS_CERT_FAIL"

    @classmethod
    def certify_sturm_and_positivity(
        cls,
        coeffs: Sequence[Union[int, float, str, Fraction]],
        interval: Tuple[Union[int, float, str, Fraction], Union[int, float, str, Fraction]],
        claimed_root_count_half_open: Optional[int] = None,
        require_strict_positive: bool = False,
        require_nonneg: bool = False,
        lower_bound: Optional[Union[int, float, str, Fraction]] = None,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        p = _poly_trim([_to_frac(c) for c in coeffs])
        if lower_bound is not None:
            p = list(p)
            p[0] = p[0] - _to_frac(lower_bound)
            p = _poly_trim(p)

        a = _to_frac(interval[0])
        b = _to_frac(interval[1])
        if a >= b:
            return {
                "passed": False,
                "computed": {},
                "errors": [{"code": cls.CODE, "field": "interval", "message": f"Invalid interval [{a}, {b}]."}],
                "warnings": warnings,
            }

        chain = _sturm_chain(p)
        val_a = _poly_eval(p, a)
        val_b = _poly_eval(p, b)
        count_half_open = _sturm_count_half_open(chain, a, b)
        b_is_root = (val_b == 0)
        count_open = count_half_open - (1 if b_is_root else 0)

        strict_pos = (val_a > 0) and (val_b > 0) and (count_open == 0)
        if strict_pos:
            nonneg = True
        elif val_a >= 0 and val_b >= 0 and count_open == 0:
            mid_val = _poly_eval(p, (a + b) / 2)
            nonneg = mid_val > 0
        else:
            nonneg = False

        computed: Dict[str, Any] = {
            "degree": len(p) - 1,
            "roots_in_half_open": count_half_open,
            "roots_in_open": count_open,
            "val_a": float(val_a),
            "val_b": float(val_b),
            "strict_positive_on_closed": strict_pos,
            "nonneg_on_closed": nonneg,
        }

        if claimed_root_count_half_open is not None and count_half_open != int(claimed_root_count_half_open):
            errors.append({
                "code": cls.CODE,
                "field": "roots_in_half_open",
                "claimed": int(claimed_root_count_half_open),
                "expected": count_half_open,
                "message": (
                    f"Exact Sturm count on ({float(a)}, {float(b)}] is {count_half_open}, "
                    f"claimed {claimed_root_count_half_open}."
                ),
            })

        if require_strict_positive and not strict_pos:
            errors.append({
                "code": cls.CODE,
                "field": "strict_positive_on_closed",
                "message": (
                    f"Polynomial NOT strictly positive on [{float(a)}, {float(b)}]: "
                    f"P(a)={float(val_a):.6g}, P(b)={float(val_b):.6g}, open_roots={count_open}."
                ),
            })

        if require_nonneg and not nonneg:
            errors.append({
                "code": cls.CODE,
                "field": "nonneg_on_closed",
                "message": (
                    f"Polynomial NOT certified non-negative on [{float(a)}, {float(b)}]: "
                    f"P(a)={float(val_a):.6g}, P(b)={float(val_b):.6g}, open_roots={count_open}."
                ),
            })

        return {
            "passed": len(errors) == 0,
            "computed": computed,
            "errors": errors,
            "warnings": warnings,
        }

    @classmethod
    def certify_symmetric_ldlt(
        cls,
        matrix: Sequence[Sequence[Union[int, float, str, Fraction]]],
        require_pd: bool = True,
        require_psd: bool = False,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        n = len(matrix)
        if n == 0 or any(len(row) != n for row in matrix):
            return {
                "passed": False,
                "computed": {},
                "errors": [{"code": cls.CODE, "field": "matrix", "message": "Matrix must be non-empty square."}],
                "warnings": warnings,
            }

        A = [[_to_frac(matrix[i][j]) for j in range(n)] for i in range(n)]
        for i in range(n):
            for j in range(i + 1, n):
                if A[i][j] != A[j][i]:
                    return {
                        "passed": False,
                        "computed": {"status": "NON_SYMMETRIC"},
                        "errors": [{
                            "code": cls.CODE,
                            "field": "matrix",
                            "message": f"Matrix not symmetric at ({i},{j}): {A[i][j]} != {A[j][i]}.",
                        }],
                        "warnings": warnings,
                    }

        pivots: List[Fraction] = []
        status = "PD"
        for i in range(n):
            d = A[i][i]
            pivots.append(d)
            if d < 0:
                status = "INDEFINITE"
                break
            if d == 0:
                if any(A[i][j] != 0 for j in range(i + 1, n)):
                    status = "INDEFINITE"
                    break
                status = "PSD"
                continue
            for j in range(i + 1, n):
                factor = A[j][i] / d
                if factor != 0:
                    for k in range(j, n):
                        A[j][k] -= factor * A[i][k]
                        A[k][j] = A[j][k]

        computed = {
            "status": status,
            "pivots_exact": [str(p) for p in pivots],
            "pivots_float": [float(p) for p in pivots],
            "is_pd": status == "PD",
            "is_psd": status in ("PD", "PSD"),
        }

        if require_pd and status != "PD":
            errors.append({
                "code": cls.CODE,
                "field": "ldlt_pd",
                "message": f"Exact rational LDL^T failed PD certification: status={status}, pivots={computed['pivots_exact']}.",
            })
        elif require_psd and status not in ("PD", "PSD"):
            errors.append({
                "code": cls.CODE,
                "field": "ldlt_psd",
                "message": f"Exact rational LDL^T failed PSD certification: status={status}, pivots={computed['pivots_exact']}.",
            })

        return {
            "passed": len(errors) == 0,
            "computed": computed,
            "errors": errors,
            "warnings": warnings,
        }

    @classmethod
    def certify_routh_hurwitz(
        cls,
        coeffs: Sequence[Union[int, float, str, Fraction]],
        require_hurwitz: bool = True,
    ) -> Dict[str, Any]:
        """Exact rational Routh-Hurwitz stability check (coeffs ascending [c0, c1, ..., cn])."""
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        p = _poly_trim([_to_frac(c) for c in coeffs])
        deg = len(p) - 1
        if deg < 1:
            return {
                "passed": False,
                "computed": {"is_hurwitz": False},
                "errors": [{"code": cls.CODE, "field": "routh", "message": "Degree must be >= 1."}],
                "warnings": warnings,
            }
        # Normalize leading coefficient positive
        if p[-1] < 0:
            p = [-c for c in p]
        desc = list(reversed(p))  # [a_n, a_{n-1}, ..., a_0]

        first_col: List[Fraction] = []
        is_hurwitz = True
        if any(c <= 0 for c in desc):
            is_hurwitz = False
            first_col = [desc[0]]
        else:
            row0 = desc[0::2]
            row1 = desc[1::2]
            if len(row1) < len(row0):
                row1.append(Fraction(0))
            first_col = [row0[0], row1[0]]
            for _ in range(deg - 1):
                piv = row1[0]
                if piv <= 0:
                    is_hurwitz = False
                    break
                nxt: List[Fraction] = []
                for k in range(len(row0) - 1):
                    r0_next = row0[k + 1] if (k + 1) < len(row0) else Fraction(0)
                    r1_next = row1[k + 1] if (k + 1) < len(row1) else Fraction(0)
                    nxt.append((piv * r0_next - row0[0] * r1_next) / piv)
                nxt.append(Fraction(0))
                first_col.append(nxt[0])
                if nxt[0] <= 0:
                    is_hurwitz = False
                    break
                row0, row1 = row1, nxt

        computed = {
            "is_hurwitz": is_hurwitz,
            "first_col_exact": [str(x) for x in first_col],
        }
        if require_hurwitz and not is_hurwitz:
            errors.append({
                "code": cls.CODE,
                "field": "routh_hurwitz",
                "message": f"Characteristic polynomial NOT Hurwitz stable (first_col={computed['first_col_exact']}).",
            })
        return {
            "passed": len(errors) == 0,
            "computed": computed,
            "errors": errors,
            "warnings": warnings,
        }


# ---------------------------------------------------------------------------
# 4. Unified Wave 66 Gate Runner
# ---------------------------------------------------------------------------
def run_wave66_gvf_pemfc_sturm_guard(
    gvf_spec: Optional[Dict[str, Any]] = None,
    pemfc_spec: Optional[Dict[str, Any]] = None,
    sturm_spec: Optional[Dict[str, Any]] = None,
    ldlt_spec: Optional[Dict[str, Any]] = None,
    routh_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Wave 66 gate runner for APEX-HERMES v10.52."""
    blocking_errors: List[Dict[str, Any]] = []
    warnings: List[str] = []
    metrics: Dict[str, Any] = {}

    if gvf_spec:
        res = OpenChannelGVFVerifier.verify_gvf(**gvf_spec)
        metrics["gvf_backwater"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if pemfc_spec:
        res = PEMFCElectrochemVerifier.verify_pemfc(**pemfc_spec)
        metrics["pemfc"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if sturm_spec:
        res = ExactSturmSOSCertifier.certify_sturm_and_positivity(**sturm_spec)
        metrics["sturm_positivity"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if ldlt_spec:
        res = ExactSturmSOSCertifier.certify_symmetric_ldlt(**ldlt_spec)
        metrics["ldlt_psd"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if routh_spec:
        res = ExactSturmSOSCertifier.certify_routh_hurwitz(**routh_spec)
        metrics["routh_hurwitz"] = res["computed"]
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
    # --- 1. Clean GVF Backwater M1 Benchmark ---
    r_gvf = OpenChannelGVFVerifier.verify_gvf(
        b_m=10.0, z_side=2.0, n_manning=0.025, S0=0.0004, Q_m3_s=40.0,
        y_start_m=4.0, y_end_m=2.60, n_steps=7, friction_mode="avg_sf",
        claimed={
            "yn_m": 2.378202,
            "yc_m": 1.090298,
            "slope_class": "M",
            "profile_type": "M1",
            "delta_x_m": -5496.273,
            "L_backwater_m": 5496.273,
        },
    )
    assert r_gvf["passed"], f"Clean GVF failed: {r_gvf['errors']}"

    # Sabotage 1a: US customary k=1.486 in SI Manning + sign flip on delta_x
    s_gvf = OpenChannelGVFVerifier.verify_gvf(
        b_m=10.0, z_side=2.0, n_manning=0.025, S0=0.0004, Q_m3_s=40.0,
        y_start_m=4.0, y_end_m=2.60, n_steps=7,
        claimed={"yn_m": 1.9176, "delta_x_m": 5496.273},
    )
    assert not s_gvf["passed"] and len(s_gvf["errors"]) == 2
    assert "1.486" in s_gvf["errors"][0]["message"]
    assert "Sign flip" in s_gvf["errors"][1]["message"]

    # --- 2. Clean PEMFC 50-Cell Stack Benchmark ---
    r_fc = PEMFCElectrochemVerifier.verify_pemfc(
        T_K=353.15, P_H2_atm=1.5, P_O2_atm=0.315, A_cell_cm2=100.0,
        j_A_cm2=0.8, j0_A_cm2=1e-4, alpha=0.5, n_e=2, asr_ohm_cm2=0.15,
        j_lim_A_cm2=1.5, N_cell=50, lambda_H2=1.2,
        claimed={
            "E_nernst_V": 1.179631,
            "eta_act_V": 0.273499,
            "eta_ohm_V": 0.120000,
            "eta_conc_V": 0.011597,
            "V_cell_V": 0.774535,
            "P_stack_W": 3098.1391,
            "m_dot_H2_cons_g_s": 0.041786,
            "eta_LHV": 0.618144,
            "eta_HHV": 0.522981,
            "Q_rej_HHV_W": 2825.8609,
        },
    )
    assert r_fc["passed"], f"Clean PEMFC failed: {r_fc['errors']}"

    # Sabotage 2a: ASR 10^4x unit mismatch + Faraday n=2 omitted + log10 vs ln trap
    s_fc = PEMFCElectrochemVerifier.verify_pemfc(
        T_K=353.15, P_H2_atm=1.5, P_O2_atm=0.315, A_cell_cm2=100.0,
        j_A_cm2=0.8, j0_A_cm2=1e-4, alpha=0.5, n_e=2, asr_ohm_cm2=0.15,
        j_lim_A_cm2=1.5, N_cell=50,
        claimed={"eta_ohm_V": 1200.0, "m_dot_H2_cons_g_s": 0.083572, "eta_act_V": 0.118779},
    )
    assert not s_fc["passed"] and len(s_fc["errors"]) == 3

    # --- 3. Exact Rational Sturm, Positivity, LDL^T & Routh-Hurwitz ---
    # 3a. Clustered cubic (x-1)(x-(1+1e-9))(x-(1+2e-9)) where float64 np.roots fails
    r1 = Fraction(1)
    r2 = Fraction(1) + Fraction(1, 10**9)
    r3 = Fraction(1) + Fraction(2, 10**9)
    # Expand (x-r1)(x-r2)(x-r3)
    c0 = -r1 * r2 * r3
    c1 = r1 * r2 + r2 * r3 + r1 * r3
    c2 = -(r1 + r2 + r3)
    c3 = Fraction(1)
    r_clust = ExactSturmSOSCertifier.certify_sturm_and_positivity(
        coeffs=[c0, c1, c2, c3], interval=(0, 2), claimed_root_count_half_open=3,
    )
    assert r_clust["passed"] and r_clust["computed"]["roots_in_half_open"] == 3

    # 3b. Clean strictly positive polynomial (x-5)^2 + 0.001 on [0, 10]
    r_pos = ExactSturmSOSCertifier.certify_sturm_and_positivity(
        coeffs=["25.001", "-10", "1"], interval=(0, 10), require_strict_positive=True,
    )
    assert r_pos["passed"]

    # Sabotage 3a: (x-5)^2 - 1e-6 dips negative inside (0, 10) even though endpoints are +24.999999
    s_pos = ExactSturmSOSCertifier.certify_sturm_and_positivity(
        coeffs=["24.999999", "-10", "1"], interval=(0, 10), require_strict_positive=True,
    )
    assert not s_pos["passed"] and s_pos["computed"]["roots_in_open"] == 2

    # 3c. Exact rational LDL^T PD matrix vs tiny negative pivot -1e-6
    r_pd = ExactSturmSOSCertifier.certify_symmetric_ldlt(
        [[4, 2, 1], [2, 3, 1], [1, 1, 2]], require_pd=True,
    )
    assert r_pd["passed"] and r_pd["computed"]["status"] == "PD"

    s_pd = ExactSturmSOSCertifier.certify_symmetric_ldlt(
        [[4, 2, 1], [2, 3, 1], [1, 1, Fraction(3, 8) - Fraction(1, 10**6)]], require_pd=True,
    )
    assert not s_pd["passed"] and s_pd["computed"]["status"] == "INDEFINITE"

    # 3d. Routh-Hurwitz clean vs unstable
    r_rh = ExactSturmSOSCertifier.certify_routh_hurwitz([6, 11, 6, 1], require_hurwitz=True)
    assert r_rh["passed"]
    s_rh = ExactSturmSOSCertifier.certify_routh_hurwitz([6, 3, 2, 1], require_hurwitz=True)
    assert not s_rh["passed"]

    # --- 4. Unified Runner Clean & Sabotage ---
    sab_u = run_wave66_gvf_pemfc_sturm_guard(
        gvf_spec=dict(b_m=10.0, z_side=2.0, n_manning=0.025, S0=0.0004, Q_m3_s=40.0, y_start_m=4.0, y_end_m=2.60, claimed={"yn_m": 1.9176}),
        pemfc_spec=dict(T_K=353.15, P_H2_atm=1.5, P_O2_atm=0.315, A_cell_cm2=100.0, j_A_cm2=0.8, j0_A_cm2=1e-4, N_cell=50, claimed={"eta_ohm_V": 1200.0}),
        sturm_spec=dict(coeffs=["24.999999", "-10", "1"], interval=(0, 10), require_strict_positive=True),
    )
    codes = {e["code"] for e in sab_u["blocking_errors"]}
    assert not sab_u["passed"] and codes == {
        "WAVE66_GVF_BACKWATER_FAIL",
        "WAVE66_PEMFC_ELECTROCHEM_FAIL",
        "WAVE66_STURM_SOS_CERT_FAIL",
    }

    print(
        "WAVE 66 GVF + PEMFC + STURM/SOS SELFTESTS PASSED "
        f"(yn={r_gvf['computed']['yn_m']:.4f}m, L_M1={r_gvf['computed']['L_backwater_m']:.2f}m, "
        f"P_stack={r_fc['computed']['P_stack_W']:.1f}W, clust_roots={r_clust['computed']['roots_in_half_open']}, "
        f"ldlt_bad={s_pd['computed']['status']}, sabotage_codes={len(codes)}/3)"
    )


if __name__ == "__main__":
    _run_selftests()
