#!/usr/bin/env python3
"""
APEX-HERMES v10.45 — Wave 59 Deterministic Engineering Verifiers & Symbolic Formula Gate
Pure Python stdlib (zero external dependencies).

Modules:
  1. ArchitecturalAcousticsVerifier:
     - Room RT60 (ISO 3382 / Sabine vs Norris-Eyring with 4*m*V air absorption,
       high-absorption alpha_bar > 0.30 trap, SI 0.161 vs Imperial 0.049 trap).
     - Helmholtz resonator with end correction (flanged 1.7*r, unflanged 1.2266*r,
       mixed 1.4633*r) & double-wall mass-air-mass resonance (adiabatic vs
       porous-filled isothermal, mm-vs-m 31.62x trap).
     - SPL dB logarithmic addition, ISO 3744/1996-2 background noise subtraction
       (Delta_L < 3 dB unreliability guard), and point (-20*log10) vs line
       (-10*log10) free-field distance attenuation.
  2. ParaxialOpticsAndFiberVerifier:
     - Paraxial ABCD ray-transfer matrix cascade (right-to-left M_k ... M_1),
       determinant invariant det(M) = n_in / n_out, two-mirror cavity stability
       0 <= g1*g2 <= 1 (g_i = 1 - L/R_i).
     - Snell's law with TIR guard, critical angle theta_c (n1 > n2), Brewster
       angle theta_B = arctan(n2/n1), normal/oblique Fresnel reflectance.
     - Step-index optical fiber NA = sqrt(n1^2 - n2^2), V-number (single-mode
       V < 2.405, radius vs diameter 2x trap), and dBm/dB optical link budget.
  3. AsymptoticAndMonotonicityFormulaGate:
     - AST-allowlisted 1D closed-form expression evaluator with domain safety
       (NaN/Inf/Overflow), asymptotic limits (x -> 0+, x -> inf), log-log
       power-law scaling exponents, global sign, and central-difference
       monotonicity probing (inspired by PiT-PO, AI Buckingham, EO-SR, PG-SR, CMA).
"""

from __future__ import annotations

import ast
import math
from typing import Any, Callable, Dict, Iterable, List, Literal, Mapping, Optional, Sequence, Tuple, Union


# ---------------------------------------------------------------------------
# 1. Architectural Acoustics & Vibration Isolation Verifier
# ---------------------------------------------------------------------------

class ArchitecturalAcousticsVerifier:
    """Deterministic verifier for ISO 3382 RT60, Helmholtz/Double-Wall, and SPL dB math."""

    @staticmethod
    def verify_room_rt60(
        volume: float,
        surface_area: float,
        alpha_bar: float,
        air_m: float = 0.0,
        units: Literal["SI", "Imperial"] = "SI",
        model: Literal["eyring", "sabine"] = "eyring",
        claimed: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.025,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if volume <= 0 or surface_area <= 0 or not (0.0 < alpha_bar <= 1.0) or air_m < 0:
            errors.append({
                "code": "WAVE59_ACOUSTICS_VIBRATION_FAIL",
                "subcode": "INVALID_RT60_INPUTS",
                "message": f"Invalid RT60 inputs: V={volume}, S={surface_area}, alpha_bar={alpha_bar}, m={air_m}.",
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        K = 0.161 if units == "SI" else 0.049
        K_other = 0.049 if units == "SI" else 0.161
        A_sabine = surface_area * alpha_bar
        air_term = 4.0 * air_m * volume
        rt60_sabine = (K * volume) / (A_sabine + air_term)
        rt60_eyring = 0.0 if alpha_bar >= 1.0 else (K * volume) / (-surface_area * math.log(1.0 - alpha_bar) + air_term)
        rt60_ref = rt60_eyring if model == "eyring" else rt60_sabine

        if model == "sabine" and alpha_bar > 0.30:
            errors.append({
                "code": "WAVE59_ACOUSTICS_VIBRATION_FAIL",
                "subcode": "SABINE_HIGH_ABSORPTION_TRAP",
                "message": (
                    f"Sabine formula invalid at alpha_bar={alpha_bar:.2f} > 0.30 "
                    f"(Sabine={rt60_sabine:.4f}s vs Norris-Eyring={rt60_eyring:.4f}s)."
                ),
            })

        computed = {
            "K": K,
            "A_sabine": A_sabine,
            "air_term_4mV": air_term,
            "rt60_sabine_s": rt60_sabine,
            "rt60_eyring_s": rt60_eyring,
            "rt60_ref_s": rt60_ref,
        }

        if claimed and "rt60_s" in claimed:
            c_rt = float(claimed["rt60_s"])
            rt_wrong_unit = rt60_ref * (K_other / K)
            if rt_wrong_unit > 0 and abs(c_rt - rt_wrong_unit) / rt_wrong_unit < 0.03:
                errors.append({
                    "code": "WAVE59_ACOUSTICS_VIBRATION_FAIL",
                    "subcode": "RT60_SI_IMPERIAL_CONSTANT_TRAP",
                    "message": (
                        f"Claimed RT60={c_rt:.4f}s matches wrong unit constant K={K_other} "
                        f"({rt_wrong_unit:.4f}s) instead of {units} K={K} ({rt60_ref:.4f}s)."
                    ),
                })
            elif alpha_bar > 0.30 and model == "eyring" and abs(c_rt - rt60_sabine) / max(rt60_sabine, 1e-9) < 0.02:
                errors.append({
                    "code": "WAVE59_ACOUSTICS_VIBRATION_FAIL",
                    "subcode": "SABINE_USED_INSTEAD_OF_EYRING",
                    "message": (
                        f"Claimed RT60={c_rt:.4f}s matches Sabine ({rt60_sabine:.4f}s) instead of "
                        f"Norris-Eyring ({rt60_eyring:.4f}s) at high alpha_bar={alpha_bar:.2f}."
                    ),
                })
            elif rt60_ref == 0.0 and c_rt > 1e-4:
                errors.append({
                    "code": "WAVE59_ACOUSTICS_VIBRATION_FAIL",
                    "subcode": "RT60_NONZERO_AT_ALPHA_1",
                    "message": f"At alpha_bar=1.0, RT60 must be 0.0s (got {c_rt:.4f}s).",
                })
            elif rt60_ref > 0 and abs(c_rt - rt60_ref) / rt60_ref > rel_tol:
                errors.append({
                    "code": "WAVE59_ACOUSTICS_VIBRATION_FAIL",
                    "subcode": "RT60_MISMATCH",
                    "message": f"RT60 mismatch: claimed={c_rt:.4f}s, exact={rt60_ref:.4f}s (tol={rel_tol:.1%}).",
                })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}

    @staticmethod
    def verify_helmholtz_and_doublewall(
        helmholtz: Optional[Dict[str, Any]] = None,
        double_wall: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.025,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        computed: Dict[str, Any] = {}

        if helmholtz:
            c = float(helmholtz.get("c_m_s", 343.0))
            V = float(helmholtz["V_m3"])
            r = float(helmholtz["neck_radius_m"])
            L = float(helmholtz["neck_length_m"])
            end_type = helmholtz.get("end_type", "flanged")  # flanged | unflanged | mixed
            mult = {"flanged": 1.7, "unflanged": 1.2266, "mixed": 1.4633}.get(end_type, 1.7)
            S = math.pi * (r ** 2)
            L_eff = L + mult * r
            f0 = (c / (2.0 * math.pi)) * math.sqrt(S / (V * L_eff))
            f0_bare = (c / (2.0 * math.pi)) * math.sqrt(S / (V * L))
            computed["helmholtz"] = {"S_m2": S, "L_eff_m": L_eff, "f0_Hz": f0, "f0_bare_no_endcorr_Hz": f0_bare}
            c_f0 = helmholtz.get("claimed_f0_Hz")
            if c_f0 is not None:
                c_f0 = float(c_f0)
                if abs(c_f0 - f0_bare) / max(f0_bare, 1e-9) < 0.025 and abs(f0_bare - f0) / f0 > 0.05:
                    errors.append({
                        "code": "WAVE59_ACOUSTICS_VIBRATION_FAIL",
                        "subcode": "HELMHOLTZ_MISSING_END_CORRECTION_TRAP",
                        "message": (
                            f"Claimed Helmholtz f0={c_f0:.2f} Hz omits neck end correction "
                            f"(bare L gives {f0_bare:.2f} Hz vs exact L_eff gives {f0:.2f} Hz)."
                        ),
                    })
                elif abs(c_f0 - f0) / max(f0, 1e-9) > rel_tol:
                    errors.append({
                        "code": "WAVE59_ACOUSTICS_VIBRATION_FAIL",
                        "subcode": "HELMHOLTZ_F0_MISMATCH",
                        "message": f"Helmholtz f0 mismatch: claimed={c_f0:.2f} Hz, exact={f0:.2f} Hz.",
                    })

        if double_wall:
            m1 = float(double_wall["m1_kg_m2"])
            m2 = float(double_wall["m2_kg_m2"])
            d_m = float(double_wall["cavity_d_m"])
            porous_filled = bool(double_wall.get("porous_filled", False))
            rho = float(double_wall.get("rho_kg_m3", 1.204))
            c = float(double_wall.get("c_m_s", 343.0))
            P0 = float(double_wall.get("P0_Pa", 101325.0))
            mu = (m1 * m2) / (m1 + m2)
            s_prime = (P0 / d_m) if porous_filled else (rho * (c ** 2) / d_m)
            f0_dw = (1.0 / (2.0 * math.pi)) * math.sqrt(s_prime / mu)
            f0_mm_trap = f0_dw / math.sqrt(1000.0)
            computed["double_wall"] = {"mu_kg_m2": mu, "f0_Hz": f0_dw, "porous_filled": porous_filled}
            c_dw = double_wall.get("claimed_f0_Hz")
            if c_dw is not None:
                c_dw = float(c_dw)
                if abs(c_dw - f0_mm_trap) / max(f0_mm_trap, 1e-9) < 0.05:
                    errors.append({
                        "code": "WAVE59_ACOUSTICS_VIBRATION_FAIL",
                        "subcode": "DOUBLE_WALL_MM_VS_M_TRAP",
                        "message": (
                            f"Claimed double-wall f0={c_dw:.2f} Hz is off by sqrt(1000)=31.62x "
                            f"(cavity depth d entered in mm instead of m; exact={f0_dw:.2f} Hz)."
                        ),
                    })
                elif abs(c_dw - f0_dw) / max(f0_dw, 1e-9) > rel_tol:
                    errors.append({
                        "code": "WAVE59_ACOUSTICS_VIBRATION_FAIL",
                        "subcode": "DOUBLE_WALL_F0_MISMATCH",
                        "message": f"Double-wall f0 mismatch: claimed={c_dw:.2f} Hz, exact={f0_dw:.2f} Hz.",
                    })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}

    @staticmethod
    def verify_spl_db_operations(
        add_levels_dB: Optional[Sequence[float]] = None,
        claimed_sum_dB: Optional[float] = None,
        bg_total_dB: Optional[float] = None,
        bg_noise_dB: Optional[float] = None,
        claimed_source_dB: Optional[float] = None,
        atten_L1_dB: Optional[float] = None,
        atten_r1_m: Optional[float] = None,
        atten_r2_m: Optional[float] = None,
        source_type: Literal["point", "line"] = "point",
        claimed_L2_dB: Optional[float] = None,
        abs_tol_dB: float = 0.25,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        computed: Dict[str, Any] = {}

        if add_levels_dB:
            L_tot = 10.0 * math.log10(sum(10.0 ** (L / 10.0) for L in add_levels_dB))
            computed["sum_dB"] = L_tot
            if claimed_sum_dB is not None:
                if abs(claimed_sum_dB - sum(add_levels_dB)) < 0.5:
                    errors.append({
                        "code": "WAVE59_ACOUSTICS_VIBRATION_FAIL",
                        "subcode": "LINEAR_DB_ADDITION_TRAP",
                        "message": f"Claimed sum {claimed_sum_dB:.2f} dB used linear arithmetic instead of logarithmic ({L_tot:.2f} dB).",
                    })
                elif abs(claimed_sum_dB - L_tot) > abs_tol_dB:
                    errors.append({
                        "code": "WAVE59_ACOUSTICS_VIBRATION_FAIL",
                        "subcode": "SPL_SUM_MISMATCH",
                        "message": f"SPL sum mismatch: claimed={claimed_sum_dB:.2f} dB, exact={L_tot:.2f} dB.",
                    })

        if bg_total_dB is not None and bg_noise_dB is not None:
            delta_L = bg_total_dB - bg_noise_dB
            computed["bg_delta_L_dB"] = delta_L
            if delta_L < 3.0:
                errors.append({
                    "code": "WAVE59_ACOUSTICS_VIBRATION_FAIL",
                    "subcode": "ISO3744_BG_DELTA_LT_3DB_UNRELIABLE",
                    "message": (
                        f"Background noise difference Delta_L={delta_L:.2f} dB < 3.0 dB: "
                        "source level cannot be reliably determined per ISO 3744 / ISO 1996-2."
                    ),
                })
            else:
                L_s = 10.0 * math.log10(10.0 ** (bg_total_dB / 10.0) - 10.0 ** (bg_noise_dB / 10.0))
                computed["source_dB"] = L_s
                if claimed_source_dB is not None and abs(claimed_source_dB - L_s) > abs_tol_dB:
                    errors.append({
                        "code": "WAVE59_ACOUSTICS_VIBRATION_FAIL",
                        "subcode": "BG_SUBTRACTION_MISMATCH",
                        "message": f"Background subtraction mismatch: claimed={claimed_source_dB:.2f} dB, exact={L_s:.2f} dB.",
                    })

        if atten_L1_dB is not None and atten_r1_m is not None and atten_r2_m is not None:
            coeff = 20.0 if source_type == "point" else 10.0
            other_coeff = 10.0 if source_type == "point" else 20.0
            L2 = atten_L1_dB - coeff * math.log10(atten_r2_m / atten_r1_m)
            L2_other = atten_L1_dB - other_coeff * math.log10(atten_r2_m / atten_r1_m)
            computed["L2_dB"] = L2
            if claimed_L2_dB is not None:
                if abs(claimed_L2_dB - L2_other) < 0.25 and abs(L2 - L2_other) > 0.5:
                    errors.append({
                        "code": "WAVE59_ACOUSTICS_VIBRATION_FAIL",
                        "subcode": "POINT_VS_LINE_ATTENUATION_TRAP",
                        "message": (
                            f"Claimed L2={claimed_L2_dB:.2f} dB used {other_coeff:.0f}*log10 instead of "
                            f"{source_type}-source {coeff:.0f}*log10 (exact={L2:.2f} dB)."
                        ),
                    })
                elif abs(claimed_L2_dB - L2) > abs_tol_dB:
                    errors.append({
                        "code": "WAVE59_ACOUSTICS_VIBRATION_FAIL",
                        "subcode": "ATTENUATION_MISMATCH",
                        "message": f"Distance attenuation mismatch: claimed={claimed_L2_dB:.2f} dB, exact={L2:.2f} dB.",
                    })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}


# ---------------------------------------------------------------------------
# 2. Paraxial ABCD Optics, Snell/Fresnel/TIR & Optical Fiber Link Verifier
# ---------------------------------------------------------------------------

class ParaxialOpticsAndFiberVerifier:
    """Deterministic verifier for ABCD matrices, cavity stability, Snell/TIR, and fiber links."""

    @staticmethod
    def _mat2_mul(X: Tuple[Tuple[float, float], Tuple[float, float]], Y: Tuple[Tuple[float, float], Tuple[float, float]]) -> Tuple[Tuple[float, float], Tuple[float, float]]:
        return (
            (X[0][0] * Y[0][0] + X[0][1] * Y[1][0], X[0][0] * Y[0][1] + X[0][1] * Y[1][1]),
            (X[1][0] * Y[0][0] + X[1][1] * Y[1][0], X[1][0] * Y[0][1] + X[1][1] * Y[1][1]),
        )

    @classmethod
    def verify_abcd_and_cavity(
        cls,
        elements: Optional[Sequence[Dict[str, Any]]] = None,
        n_in: float = 1.0,
        n_out: float = 1.0,
        cavity: Optional[Dict[str, float]] = None,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.015,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        computed: Dict[str, Any] = {}

        if elements:
            M_tot = ((1.0, 0.0), (0.0, 1.0))
            M_rev = ((1.0, 0.0), (0.0, 1.0))
            for el in elements:
                kind = el["type"]
                if kind == "free_space":
                    M = ((1.0, float(el["d"])), (0.0, 1.0))
                elif kind == "thin_lens":
                    M = ((1.0, 0.0), (-1.0 / float(el["f"]), 1.0))
                elif kind == "spherical_interface":
                    n1, n2, R = float(el["n1"]), float(el["n2"]), float(el["R"])
                    M = ((1.0, 0.0), ((n1 - n2) / (n2 * R), n1 / n2))
                elif kind == "curved_mirror":
                    M = ((1.0, 0.0), (-2.0 / float(el["R"]), 1.0))
                else:
                    errors.append({
                        "code": "WAVE59_OPTICS_FIBER_FAIL",
                        "subcode": "UNKNOWN_ABCD_ELEMENT",
                        "message": f"Unknown ABCD element type: {kind!r}.",
                    })
                    return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}
                # Ray encounters elements[0] first -> left-multiply: M_tot = M_k ... M_2 M_1
                M_tot = cls._mat2_mul(M, M_tot)
                M_rev = cls._mat2_mul(M_rev, M)

            A, B = M_tot[0]
            C, D = M_tot[1]
            det_M = A * D - B * C
            expected_det = n_in / n_out
            if abs(det_M - expected_det) > 1e-6:
                errors.append({
                    "code": "WAVE59_OPTICS_FIBER_FAIL",
                    "subcode": "ABCD_DETERMINANT_INVARIANT_FAIL",
                    "message": f"det(M)={det_M:.6f} != n_in/n_out={expected_det:.6f}.",
                })
            f_eff = (-1.0 / C) if abs(C) > 1e-12 else float("inf")
            computed["abcd"] = {"A": A, "B": B, "C": C, "D": D, "det": det_M, "f_eff": f_eff}

            if claimed:
                # Detect reversed matrix multiplication order trap
                if all(k in claimed for k in ("A", "D")):
                    cA, cD = float(claimed["A"]), float(claimed["D"])
                    if (
                        abs(cA - M_rev[0][0]) < 1e-3
                        and abs(cD - M_rev[1][1]) < 1e-3
                        and (abs(cA - A) > 0.02 or abs(cD - D) > 0.02)
                    ):
                        errors.append({
                            "code": "WAVE59_OPTICS_FIBER_FAIL",
                            "subcode": "ABCD_REVERSED_ORDER_TRAP",
                            "message": (
                                f"Claimed ABCD (A={cA:.4f}, D={cD:.4f}) matches reversed multiplication "
                                f"M_1*...*M_k instead of M_k*...*M_1 (exact A={A:.4f}, D={D:.4f})."
                            ),
                        })
                for key in ("A", "B", "C", "D", "f_eff"):
                    if key in claimed and math.isfinite(computed["abcd"][key]):
                        ref = float(computed["abcd"][key])
                        c_f = float(claimed[key])
                        if abs(c_f - ref) / max(abs(ref), 1e-6) > rel_tol:
                            errors.append({
                                "code": "WAVE59_OPTICS_FIBER_FAIL",
                                "subcode": f"ABCD_MISMATCH_{key.upper()}",
                                "message": f"ABCD {key} mismatch: claimed={c_f:.6g}, exact={ref:.6g}.",
                            })

        if cavity:
            L = float(cavity["L"])
            R1 = float(cavity["R1"])
            R2 = float(cavity["R2"])
            g1 = 1.0 if math.isinf(R1) else (1.0 - L / R1)
            g2 = 1.0 if math.isinf(R2) else (1.0 - L / R2)
            g1g2 = g1 * g2
            stable = (0.0 <= g1g2 <= 1.0)
            computed["cavity"] = {"g1": g1, "g2": g2, "g1g2": g1g2, "stable": stable}
            if cavity.get("require_stable", True) and not stable:
                errors.append({
                    "code": "WAVE59_OPTICS_FIBER_FAIL",
                    "subcode": "CAVITY_UNSTABLE",
                    "message": f"Two-mirror cavity unstable: g1*g2={g1g2:.4f} outside [0, 1] (g1={g1:.4f}, g2={g2:.4f}).",
                })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}

    @staticmethod
    def verify_snell_fresnel_tir(
        n1: float,
        n2: float,
        theta1_deg: float = 0.0,
        claimed: Optional[Dict[str, Any]] = None,
        abs_tol_deg: float = 0.25,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if n1 <= 0 or n2 <= 0 or not (0.0 <= theta1_deg < 90.0):
            errors.append({
                "code": "WAVE59_OPTICS_FIBER_FAIL",
                "subcode": "INVALID_OPTICS_INPUTS",
                "message": f"Invalid refractive indices or angle: n1={n1}, n2={n2}, theta1={theta1_deg}.",
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        theta1_rad = math.radians(theta1_deg)
        sin_t2 = (n1 / n2) * math.sin(theta1_rad)
        tir = sin_t2 > 1.0
        theta_c_deg = math.degrees(math.asin(n2 / n1)) if n1 > n2 else None
        theta_B_deg = math.degrees(math.atan(n2 / n1))
        R0 = ((n1 - n2) / (n1 + n2)) ** 2

        if tir:
            theta2_deg = None
            Rs = Rp = R_unpol = 1.0
        else:
            theta2_rad = math.asin(sin_t2)
            theta2_deg = math.degrees(theta2_rad)
            c1, c2 = math.cos(theta1_rad), math.cos(theta2_rad)
            rs = (n1 * c1 - n2 * c2) / (n1 * c1 + n2 * c2)
            rp = (n2 * c1 - n1 * c2) / (n1 * c2 + n2 * c1)
            Rs, Rp = rs * rs, rp * rp
            R_unpol = 0.5 * (Rs + Rp)

        computed = {
            "tir": tir,
            "theta2_deg": theta2_deg,
            "theta_c_deg": theta_c_deg,
            "theta_B_deg": theta_B_deg,
            "R0": R0,
            "Rs": Rs,
            "Rp": Rp,
            "R_unpol": R_unpol,
        }

        if claimed:
            if "theta2_deg" in claimed and tir:
                errors.append({
                    "code": "WAVE59_OPTICS_FIBER_FAIL",
                    "subcode": "TIR_UNGUARDED_REFRACTION_TRAP",
                    "message": (
                        f"Total internal reflection occurs (n1*sin(theta1)/n2={sin_t2:.4f} > 1, "
                        f"theta_c={theta_c_deg:.2f} deg); no real refracted angle theta2 exists."
                    ),
                })
            if "theta_B_deg" in claimed:
                c_tb = float(claimed["theta_B_deg"])
                tb_inv = math.degrees(math.atan(n1 / n2))
                if abs(c_tb - tb_inv) < 0.5 and abs(tb_inv - theta_B_deg) > 1.0:
                    errors.append({
                        "code": "WAVE59_OPTICS_FIBER_FAIL",
                        "subcode": "BREWSTER_INVERTED_RATIO_TRAP",
                        "message": (
                            f"Claimed Brewster angle {c_tb:.2f} deg uses arctan(n1/n2)={tb_inv:.2f} deg "
                            f"instead of arctan(n2/n1)={theta_B_deg:.2f} deg."
                        ),
                    })
                elif abs(c_tb - theta_B_deg) > abs_tol_deg:
                    errors.append({
                        "code": "WAVE59_OPTICS_FIBER_FAIL",
                        "subcode": "BREWSTER_MISMATCH",
                        "message": f"Brewster angle mismatch: claimed={c_tb:.2f}, exact={theta_B_deg:.2f} deg.",
                    })
            if "R0" in claimed and abs(float(claimed["R0"]) - R0) > 0.002:
                errors.append({
                    "code": "WAVE59_OPTICS_FIBER_FAIL",
                    "subcode": "FRESNEL_R0_MISMATCH",
                    "message": f"Fresnel R0 mismatch: claimed={claimed['R0']}, exact={R0:.6f}.",
                })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}

    @staticmethod
    def verify_fiber_and_link_budget(
        n1: float,
        n2: float,
        core_radius_um: float,
        wavelength_nm: float,
        link: Optional[Dict[str, float]] = None,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if n1 <= n2 or core_radius_um <= 0 or wavelength_nm <= 0:
            errors.append({
                "code": "WAVE59_OPTICS_FIBER_FAIL",
                "subcode": "INVALID_FIBER_INPUTS",
                "message": f"Invalid fiber inputs: n1={n1} <= n2={n2}, a={core_radius_um}, lambda={wavelength_nm}.",
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        NA = math.sqrt(n1 * n1 - n2 * n2)
        lambda_um = wavelength_nm / 1000.0
        V = (2.0 * math.pi * core_radius_um / lambda_um) * NA
        single_mode = V < 2.405
        lambda_c_nm = (2.0 * math.pi * core_radius_um * NA / 2.405) * 1000.0

        computed: Dict[str, Any] = {
            "NA": NA,
            "V_number": V,
            "single_mode": single_mode,
            "lambda_c_nm": lambda_c_nm,
        }

        if link:
            P_tx_dBm = float(link["P_tx_dBm"]) if "P_tx_dBm" in link else 10.0 * math.log10(float(link["P_tx_mW"]))
            alpha_dB_km = float(link["alpha_dB_km"])
            L_km = float(link["L_km"])
            N_conn = float(link.get("N_conn", 0.0))
            L_conn = float(link.get("L_conn_dB", 0.0))
            N_splice = float(link.get("N_splice", 0.0))
            L_splice = float(link.get("L_splice_dB", 0.0))
            margin_dB = float(link.get("margin_dB", 0.0))
            S_rx_dBm = float(link["S_rx_dBm"])

            total_loss_dB = alpha_dB_km * L_km + N_conn * L_conn + N_splice * L_splice + margin_dB
            P_rx_dBm = P_tx_dBm - total_loss_dB
            excess_margin_dB = P_rx_dBm - S_rx_dBm
            computed["link"] = {
                "P_tx_dBm": P_tx_dBm,
                "total_loss_dB": total_loss_dB,
                "P_rx_dBm": P_rx_dBm,
                "P_rx_mW": 10.0 ** (P_rx_dBm / 10.0),
                "excess_margin_dB": excess_margin_dB,
                "link_pass": excess_margin_dB >= 0.0,
            }
            if excess_margin_dB < 0.0:
                errors.append({
                    "code": "WAVE59_OPTICS_FIBER_FAIL",
                    "subcode": "OPTICAL_LINK_BUDGET_INSUFFICIENT",
                    "message": f"Optical link fails budget: P_rx={P_rx_dBm:.2f} dBm < S_rx={S_rx_dBm:.2f} dBm.",
                })

        if claimed:
            if "V_number" in claimed:
                c_v = float(claimed["V_number"])
                if abs(c_v - 2.0 * V) / max(2.0 * V, 1e-9) < 0.025:
                    errors.append({
                        "code": "WAVE59_OPTICS_FIBER_FAIL",
                        "subcode": "FIBER_DIAMETER_INSTEAD_OF_RADIUS_TRAP",
                        "message": (
                            f"Claimed V={c_v:.4f} is 2x exact V={V:.4f} "
                            "(core diameter 2a plugged into V=(2*pi*a/lambda)*NA instead of radius a)."
                        ),
                    })
                elif abs(c_v - V) / max(V, 1e-9) > rel_tol:
                    errors.append({
                        "code": "WAVE59_OPTICS_FIBER_FAIL",
                        "subcode": "FIBER_V_MISMATCH",
                        "message": f"Fiber V-number mismatch: claimed={c_v:.4f}, exact={V:.4f}.",
                    })
            if "NA" in claimed and abs(float(claimed["NA"]) - NA) / NA > rel_tol:
                errors.append({
                    "code": "WAVE59_OPTICS_FIBER_FAIL",
                    "subcode": "FIBER_NA_MISMATCH",
                    "message": f"Fiber NA mismatch: claimed={claimed['NA']}, exact={NA:.6f}.",
                })
            if "P_rx_dBm" in claimed and "link" in computed:
                c_prx = float(claimed["P_rx_dBm"])
                if abs(c_prx - computed["link"]["P_rx_dBm"]) > 0.25:
                    errors.append({
                        "code": "WAVE59_OPTICS_FIBER_FAIL",
                        "subcode": "FIBER_PRX_MISMATCH",
                        "message": f"P_rx mismatch: claimed={c_prx:.2f} dBm, exact={computed['link']['P_rx_dBm']:.2f} dBm.",
                    })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}


# ---------------------------------------------------------------------------
# 3. Asymptotic Limits, Scaling-Exponent & Monotonicity Formula Gate
# ---------------------------------------------------------------------------

_SAFE_FUNCS: Mapping[str, Callable[..., float]] = {
    "exp": math.exp, "log": math.log, "log10": math.log10, "sqrt": math.sqrt,
    "sin": math.sin, "cos": math.cos, "tan": math.tan, "tanh": math.tanh,
    "sinh": math.sinh, "cosh": math.cosh, "erf": math.erf, "erfc": math.erfc,
    "abs": abs, "min": min, "max": max, "pow": pow,
}
_SAFE_CONSTS: Mapping[str, float] = {"pi": math.pi, "e": math.e}
_ALLOWED_AST = (
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Call, ast.Name, ast.Load,
    ast.Constant, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.USub, ast.UAdd,
)


def compile_safe_expression(expr: str, var_name: str = "x") -> Callable[[float], float]:
    """Compile a 1D closed-form expression string into a safe callable via AST allowlisting."""
    tree = ast.parse(expr, mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_AST):
            raise ValueError(f"Disallowed AST node: {type(node).__name__}")
        if isinstance(node, ast.Name) and node.id not in _SAFE_FUNCS and node.id not in _SAFE_CONSTS and node.id != var_name:
            raise ValueError(f"Disallowed identifier: {node.id!r}")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in _SAFE_FUNCS:
                raise ValueError("Only allowlisted scalar math calls are permitted.")
    code = compile(tree, "<formula>", "eval")
    env: Dict[str, Any] = {**_SAFE_FUNCS, **_SAFE_CONSTS}

    def _fn(x: float) -> float:
        return float(eval(code, {"__builtins__": {}}, {**env, var_name: float(x)}))

    return _fn


class AsymptoticAndMonotonicityFormulaGate:
    """Zero-dependency pure-stdlib verifier for 1D closed-form engineering formulas."""

    @staticmethod
    def _safe_eval(fn: Callable[[float], float], x: float) -> Tuple[bool, Optional[float], Optional[str]]:
        try:
            y = float(fn(x))
        except (ValueError, ZeroDivisionError, OverflowError) as exc:
            return False, None, f"{type(exc).__name__} at x={x:g}"
        if not math.isfinite(y):
            return False, y, f"non-finite {y} at x={x:g}"
        return True, y, None

    @staticmethod
    def _log_log_slope(x1: float, y1: float, x2: float, y2: float) -> Optional[float]:
        if x1 <= 0 or x2 <= 0 or x1 == x2:
            return None
        ay1, ay2 = abs(y1), abs(y2)
        if ay1 <= 0 or ay2 <= 0 or not (math.isfinite(ay1) and math.isfinite(ay2)):
            return None
        return (math.log(ay2) - math.log(ay1)) / (math.log(x2) - math.log(x1))

    @classmethod
    def verify_formula(
        cls,
        candidate: Union[str, Callable[[float], float]],
        var_name: str = "x",
        domain_grid: Optional[Sequence[float]] = None,
        limit_zero_target: Optional[float] = None,
        limit_zero_tol: float = 1e-3,
        limit_zero_points: Sequence[float] = (1e-6, 1e-8, 1e-10),
        limit_inf_target: Optional[float] = None,
        limit_inf_tol: float = 1e-3,
        limit_inf_points: Sequence[float] = (1e4, 1e6, 1e8),
        scaling_zero_exponent: Optional[float] = None,
        scaling_zero_tol: float = 0.05,
        scaling_inf_exponent: Optional[float] = None,
        scaling_inf_tol: float = 0.05,
        expected_sign: Optional[Literal["positive", "non_negative", "negative", "non_positive"]] = None,
        monotonicity: Optional[Literal["increasing", "non_decreasing", "decreasing", "non_increasing"]] = None,
        deriv_tol: float = 1e-9,
        fd_rel_step: float = 1e-6,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        computed: Dict[str, Any] = {}

        if isinstance(candidate, str):
            try:
                fn = compile_safe_expression(candidate, var_name=var_name)
            except (SyntaxError, ValueError) as exc:
                errors.append({
                    "code": "WAVE59_ASYMPTOTIC_FORMULA_FAIL",
                    "subcode": "FORMULA_COMPILE_FAIL",
                    "message": f"Formula rejected by AST allowlist: {exc}",
                })
                return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}
        else:
            fn = candidate

        grid = tuple(domain_grid) if domain_grid is not None else tuple(10.0 ** (-4.0 + 0.25 * i) for i in range(33))
        vals: List[Tuple[float, float]] = []
        domain_ok = True
        for x in grid:
            ok, y, err = cls._safe_eval(fn, x)
            if not ok or y is None:
                domain_ok = False
                errors.append({
                    "code": "WAVE59_ASYMPTOTIC_FORMULA_FAIL",
                    "subcode": "DOMAIN_SAFETY_FAIL",
                    "message": f"Domain safety failure: {err}",
                })
                break
            vals.append((x, y))
        computed["domain_ok"] = domain_ok

        if limit_zero_target is not None:
            ok, y0, err = cls._safe_eval(fn, limit_zero_points[-1])
            computed["limit_zero_val"] = y0
            if not ok or y0 is None or abs(y0 - limit_zero_target) > limit_zero_tol * max(1.0, abs(limit_zero_target)):
                errors.append({
                    "code": "WAVE59_ASYMPTOTIC_FORMULA_FAIL",
                    "subcode": "LIMIT_ZERO_FAIL",
                    "message": f"x->0+ limit failed: f({limit_zero_points[-1]:g})={y0} vs target={limit_zero_target} ({err or 'tol exceeded'}).",
                })

        if limit_inf_target is not None:
            ok, yinf, err = cls._safe_eval(fn, limit_inf_points[-1])
            computed["limit_inf_val"] = yinf
            if not ok or yinf is None or abs(yinf - limit_inf_target) > limit_inf_tol * max(1.0, abs(limit_inf_target)):
                errors.append({
                    "code": "WAVE59_ASYMPTOTIC_FORMULA_FAIL",
                    "subcode": "LIMIT_INF_FAIL",
                    "message": f"x->inf limit failed: f({limit_inf_points[-1]:g})={yinf} vs target={limit_inf_target} ({err or 'tol exceeded'}).",
                })

        if scaling_zero_exponent is not None:
            ok1, y1, _ = cls._safe_eval(fn, limit_zero_points[0])
            ok2, y2, _ = cls._safe_eval(fn, limit_zero_points[-1])
            slope0 = cls._log_log_slope(limit_zero_points[0], y1, limit_zero_points[-1], y2) if (ok1 and ok2 and y1 is not None and y2 is not None) else None
            computed["scaling_zero_exp"] = slope0
            if slope0 is None or abs(slope0 - scaling_zero_exponent) > scaling_zero_tol:
                errors.append({
                    "code": "WAVE59_ASYMPTOTIC_FORMULA_FAIL",
                    "subcode": "SCALING_ZERO_EXPONENT_FAIL",
                    "message": f"x->0+ scaling exponent mismatch: slope={slope0}, expected={scaling_zero_exponent}.",
                })

        if scaling_inf_exponent is not None:
            ok1, y1, _ = cls._safe_eval(fn, limit_inf_points[0])
            ok2, y2, _ = cls._safe_eval(fn, limit_inf_points[-1])
            slope_inf = cls._log_log_slope(limit_inf_points[0], y1, limit_inf_points[-1], y2) if (ok1 and ok2 and y1 is not None and y2 is not None) else None
            computed["scaling_inf_exp"] = slope_inf
            if slope_inf is None or abs(slope_inf - scaling_inf_exponent) > scaling_inf_tol:
                errors.append({
                    "code": "WAVE59_ASYMPTOTIC_FORMULA_FAIL",
                    "subcode": "SCALING_INF_EXPONENT_FAIL",
                    "message": f"x->inf scaling exponent mismatch: slope={slope_inf}, expected={scaling_inf_exponent}.",
                })

        if expected_sign is not None and domain_ok:
            ys = [y for _, y in vals]
            ok_sign = (
                all(y > 0.0 for y in ys) if expected_sign == "positive"
                else all(y >= -deriv_tol for y in ys) if expected_sign == "non_negative"
                else all(y < 0.0 for y in ys) if expected_sign == "negative"
                else all(y <= deriv_tol for y in ys)
            )
            if not ok_sign:
                errors.append({
                    "code": "WAVE59_ASYMPTOTIC_FORMULA_FAIL",
                    "subcode": "SIGN_INVARIANT_FAIL",
                    "message": f"Sign constraint {expected_sign} failed: range=[{min(ys):.4g}, {max(ys):.4g}].",
                })

        if monotonicity is not None and domain_ok:
            for x, _ in vals:
                h = max(1e-12, abs(x) * fd_rel_step)
                if x - h <= 0:
                    continue
                ok_p, yp, _ = cls._safe_eval(fn, x + h)
                ok_m, ym, _ = cls._safe_eval(fn, x - h)
                if not (ok_p and ok_m and yp is not None and ym is not None):
                    errors.append({
                        "code": "WAVE59_ASYMPTOTIC_FORMULA_FAIL",
                        "subcode": "MONOTONICITY_FD_EVAL_FAIL",
                        "message": f"Finite-difference evaluation failed near x={x:g}.",
                    })
                    break
                d = (yp - ym) / (2.0 * h)
                viol = (
                    (monotonicity == "increasing" and d <= deriv_tol)
                    or (monotonicity == "non_decreasing" and d < -deriv_tol)
                    or (monotonicity == "decreasing" and d >= -deriv_tol)
                    or (monotonicity == "non_increasing" and d > deriv_tol)
                )
                if viol:
                    errors.append({
                        "code": "WAVE59_ASYMPTOTIC_FORMULA_FAIL",
                        "subcode": "MONOTONICITY_VIOLATION",
                        "message": f"Monotonicity ({monotonicity}) violated at x={x:g}: df/dx={d:.4g}.",
                    })
                    break

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}


# ---------------------------------------------------------------------------
# 4. Unified Wave 59 Entry Point
# ---------------------------------------------------------------------------

def run_wave59_acoustics_optics_asymptotic_guard(
    rt60_spec: Optional[Dict[str, Any]] = None,
    helmholtz_dw_spec: Optional[Dict[str, Any]] = None,
    spl_db_spec: Optional[Dict[str, Any]] = None,
    abcd_cavity_spec: Optional[Dict[str, Any]] = None,
    snell_fresnel_spec: Optional[Dict[str, Any]] = None,
    fiber_link_spec: Optional[Dict[str, Any]] = None,
    asymptotic_formula_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Wave 59 gate runner for APEX-HERMES v10.45."""
    blocking_errors: List[Dict[str, Any]] = []
    warnings: List[str] = []
    metrics: Dict[str, Any] = {}

    if rt60_spec:
        res = ArchitecturalAcousticsVerifier.verify_room_rt60(**rt60_spec)
        metrics["rt60"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if helmholtz_dw_spec:
        res = ArchitecturalAcousticsVerifier.verify_helmholtz_and_doublewall(**helmholtz_dw_spec)
        metrics["helmholtz_doublewall"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if spl_db_spec:
        res = ArchitecturalAcousticsVerifier.verify_spl_db_operations(**spl_db_spec)
        metrics["spl_db"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if abcd_cavity_spec:
        res = ParaxialOpticsAndFiberVerifier.verify_abcd_and_cavity(**abcd_cavity_spec)
        metrics["abcd_cavity"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if snell_fresnel_spec:
        res = ParaxialOpticsAndFiberVerifier.verify_snell_fresnel_tir(**snell_fresnel_spec)
        metrics["snell_fresnel"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if fiber_link_spec:
        res = ParaxialOpticsAndFiberVerifier.verify_fiber_and_link_budget(**fiber_link_spec)
        metrics["fiber_link"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if asymptotic_formula_spec:
        res = AsymptoticAndMonotonicityFormulaGate.verify_formula(**asymptotic_formula_spec)
        metrics["asymptotic_formula"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    return {
        "passed": len(blocking_errors) == 0,
        "blocking_errors": blocking_errors,
        "warnings": warnings,
        "metrics": metrics,
    }


# ---------------------------------------------------------------------------
# 5. Self-Tests (Clean Benchmarks + Adversarial Sabotage Traps)
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    # 1. Acoustics RT60 (clean treated studio Norris-Eyring vs sabotaged Sabine at alpha_bar=0.45)
    r_rt_ok = ArchitecturalAcousticsVerifier.verify_room_rt60(
        volume=200.0, surface_area=220.0, alpha_bar=0.45, air_m=0.005,
        units="SI", model="eyring", claimed={"rt60_s": 0.2376},
    )
    assert r_rt_ok["passed"], f"Clean RT60 failed: {r_rt_ok}"

    r_rt_sab = ArchitecturalAcousticsVerifier.verify_room_rt60(
        volume=200.0, surface_area=220.0, alpha_bar=0.45, air_m=0.005,
        units="SI", model="eyring", claimed={"rt60_s": 0.3126},
    )
    assert not r_rt_sab["passed"]
    assert any(e["subcode"] == "SABINE_USED_INSTEAD_OF_EYRING" for e in r_rt_sab["errors"])

    # 2. Helmholtz & Double-Wall (clean vs missing end correction & mm-vs-m trap)
    r_hd_ok = ArchitecturalAcousticsVerifier.verify_helmholtz_and_doublewall(
        helmholtz=dict(V_m3=0.010, neck_radius_m=0.025, neck_length_m=0.040, end_type="flanged", claimed_f0_Hz=84.22),
        double_wall=dict(m1_kg_m2=10.0, m2_kg_m2=15.0, cavity_d_m=0.100, porous_filled=False, claimed_f0_Hz=77.33),
    )
    assert r_hd_ok["passed"], f"Clean Helmholtz/DW failed: {r_hd_ok}"

    r_hd_sab = ArchitecturalAcousticsVerifier.verify_helmholtz_and_doublewall(
        helmholtz=dict(V_m3=0.010, neck_radius_m=0.025, neck_length_m=0.040, end_type="flanged", claimed_f0_Hz=120.95),
        double_wall=dict(m1_kg_m2=10.0, m2_kg_m2=15.0, cavity_d_m=0.100, porous_filled=False, claimed_f0_Hz=2.45),
    )
    assert not r_hd_sab["passed"]
    sub_hd = {e["subcode"] for e in r_hd_sab["errors"]}
    assert "HELMHOLTZ_MISSING_END_CORRECTION_TRAP" in sub_hd
    assert "DOUBLE_WALL_MM_VS_M_TRAP" in sub_hd

    # 3. SPL dB addition, ISO 3744 bg subtraction, point vs line attenuation
    r_spl_ok = ArchitecturalAcousticsVerifier.verify_spl_db_operations(
        add_levels_dB=[72.0, 75.0, 68.0], claimed_sum_dB=77.31,
        bg_total_dB=70.0, bg_noise_dB=64.0, claimed_source_dB=68.74,
        atten_L1_dB=90.0, atten_r1_m=2.0, atten_r2_m=4.0, source_type="point", claimed_L2_dB=83.98,
    )
    assert r_spl_ok["passed"], f"Clean SPL failed: {r_spl_ok}"

    r_spl_sab = ArchitecturalAcousticsVerifier.verify_spl_db_operations(
        add_levels_dB=[72.0, 75.0, 68.0], claimed_sum_dB=215.0,
        bg_total_dB=70.0, bg_noise_dB=68.0,
        atten_L1_dB=90.0, atten_r1_m=2.0, atten_r2_m=4.0, source_type="point", claimed_L2_dB=86.99,
    )
    assert not r_spl_sab["passed"]
    sub_spl = {e["subcode"] for e in r_spl_sab["errors"]}
    assert {"LINEAR_DB_ADDITION_TRAP", "ISO3744_BG_DELTA_LT_3DB_UNRELIABLE", "POINT_VS_LINE_ATTENUATION_TRAP"} <= sub_spl

    # 4. Paraxial ABCD thick lens + cavity stability
    thick_lens_els = [
        {"type": "free_space", "d": 0.05},
        {"type": "spherical_interface", "n1": 1.0, "n2": 1.5, "R": 0.10},
        {"type": "free_space", "d": 0.02},
        {"type": "spherical_interface", "n1": 1.5, "n2": 1.0, "R": -0.10},
    ]
    r_ab_ok = ParaxialOpticsAndFiberVerifier.verify_abcd_and_cavity(
        elements=thick_lens_els, n_in=1.0, n_out=1.0,
        cavity={"L": 0.40, "R1": 0.50, "R2": 1.00},
        claimed={"A": 0.933333, "B": 0.06, "C": -9.666667, "D": 0.45, "f_eff": 0.103448},
    )
    assert r_ab_ok["passed"], f"Clean ABCD failed: {r_ab_ok}"

    r_ab_sab = ParaxialOpticsAndFiberVerifier.verify_abcd_and_cavity(
        elements=thick_lens_els, n_in=1.0, n_out=1.0,
        cavity={"L": 0.70, "R1": 0.50, "R2": 1.00},
    )
    assert not r_ab_sab["passed"]
    assert any(e["subcode"] == "CAVITY_UNSTABLE" for e in r_ab_sab["errors"])

    # 5. Snell/Fresnel/TIR + Brewster inverted ratio trap
    r_sn_ok = ParaxialOpticsAndFiberVerifier.verify_snell_fresnel_tir(
        n1=1.0, n2=1.52, theta1_deg=30.0, claimed={"theta_B_deg": 56.66, "R0": 0.04258},
    )
    assert r_sn_ok["passed"], f"Clean Snell failed: {r_sn_ok}"

    r_sn_sab = ParaxialOpticsAndFiberVerifier.verify_snell_fresnel_tir(
        n1=1.52, n2=1.0, theta1_deg=45.0, claimed={"theta2_deg": 70.0, "theta_B_deg": 56.66},
    )
    assert not r_sn_sab["passed"]
    sub_sn = {e["subcode"] for e in r_sn_sab["errors"]}
    assert "TIR_UNGUARDED_REFRACTION_TRAP" in sub_sn
    assert "BREWSTER_INVERTED_RATIO_TRAP" in sub_sn

    # 6. Fiber NA, V-number (diameter vs radius trap), and 40 km link budget
    r_fb_ok = ParaxialOpticsAndFiberVerifier.verify_fiber_and_link_budget(
        n1=1.468, n2=1.462, core_radius_um=4.1, wavelength_nm=1550.0,
        link={"P_tx_mW": 2.0, "alpha_dB_km": 0.22, "L_km": 40.0, "N_conn": 4, "L_conn_dB": 0.35, "N_splice": 10, "L_splice_dB": 0.08, "margin_dB": 3.0, "S_rx_dBm": -17.0},
        claimed={"NA": 0.13259, "V_number": 2.2036, "P_rx_dBm": -10.99},
    )
    assert r_fb_ok["passed"], f"Clean Fiber failed: {r_fb_ok}"

    r_fb_sab = ParaxialOpticsAndFiberVerifier.verify_fiber_and_link_budget(
        n1=1.468, n2=1.462, core_radius_um=4.1, wavelength_nm=1550.0,
        claimed={"V_number": 4.4072},
    )
    assert not r_fb_sab["passed"]
    assert any(e["subcode"] == "FIBER_DIAMETER_INSTEAD_OF_RADIUS_TRAP" for e in r_fb_sab["errors"])

    # 7. Asymptotic & Monotonicity Formula Gate (Michaelis-Menten clean vs wrong Hill2 scaling)
    r_fm_ok = AsymptoticAndMonotonicityFormulaGate.verify_formula(
        candidate="x / (1.0 + x)",
        limit_zero_target=0.0, limit_inf_target=1.0,
        scaling_zero_exponent=1.0, scaling_inf_exponent=0.0,
        expected_sign="positive", monotonicity="increasing",
    )
    assert r_fm_ok["passed"], f"Clean formula gate failed: {r_fm_ok}"

    r_fm_sab = AsymptoticAndMonotonicityFormulaGate.verify_formula(
        candidate="x**2 / (1.0 + x**2)",
        limit_zero_target=0.0, limit_inf_target=1.0,
        scaling_zero_exponent=1.0, scaling_inf_exponent=0.0,
        expected_sign="positive", monotonicity="increasing",
    )
    assert not r_fm_sab["passed"]
    assert any(e["subcode"] == "SCALING_ZERO_EXPONENT_FAIL" for e in r_fm_sab["errors"])

    # 8. Unified E2E clean
    r_u = run_wave59_acoustics_optics_asymptotic_guard(
        rt60_spec=dict(volume=200.0, surface_area=220.0, alpha_bar=0.45, air_m=0.005, model="eyring", claimed={"rt60_s": 0.2376}),
        abcd_cavity_spec=dict(elements=thick_lens_els, cavity={"L": 0.40, "R1": 0.50, "R2": 1.00}),
        asymptotic_formula_spec=dict(candidate="x / (1.0 + x)", limit_zero_target=0.0, limit_inf_target=1.0, scaling_zero_exponent=1.0, monotonicity="increasing"),
    )
    assert r_u["passed"], f"Unified clean failed: {r_u}"

    print("WAVE 59 (v10.45) ACOUSTICS_VIBRATION + PARAXIAL_OPTICS_FIBER + ASYMPTOTIC_FORMULA SELFTEST PASSED")


if __name__ == "__main__":
    _run_selftests()
