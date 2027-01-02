"""APEX-HERMES v10.50 — Wave 64 Deterministic Verification Suite.

Three orthogonal high-leverage verification gates (100% pure Python stdlib, zero eval/exec):
1. StressTensor3DFailureVerifier:
   - Exact 3x3 symmetric Cauchy stress tensor invariants (I1, I2, I3, J2, J3), clipped Lode angle,
     Cardano analytical principal stresses (sigma_1 >= sigma_2 >= sigma_3), von Mises sqrt(3*J2),
     absolute 3D max shear (sigma_1 - sigma_3)/2 (catching the 2D-vs-3D Mohr shear trap!),
     Tresca, safety factors, and Mohr-Coulomb criterion.
2. RadiationOpticsCODATAVerifier:
   - Exact CODATA 2022 constants (h, c, k_B, sigma_SB, Wien b).
   - Two-surface diffuse gray enclosure radiative exchange (catching Celsius-in-T^4 and omitted
     surface resistance traps), Wien peak, Beer-Lambert decadic vs Napierian (ln(10) trap),
     Rayleigh circular aperture limit 1.22*lambda/D, and diffraction grating equation.
3. AdaptiveGaussKronrodG7K15Verifier:
   - AST-safe adaptive 7-point Gauss / 15-point Kronrod (G7-K15) quadrature verifier with exact
     IEEE-754 nodes/weights (exact to 1.11e-16 on degree <= 23), priority-queue subdivision,
     oscillatory aliasing detection, and open-interval endpoint singularity handling.
"""

from __future__ import annotations

import ast
import heapq
import math
import operator
from typing import Any, Callable, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# 1. 3D Cauchy Stress Tensor, Invariants & Failure Criteria Verifier
# ---------------------------------------------------------------------------

class StressTensor3DFailureVerifier:
    """Deterministic 3D Cauchy stress invariants, Cardano principals, von Mises, Tresca & Mohr-Coulomb."""

    @classmethod
    def verify_stress_3d(
        cls,
        s_xx: float,
        s_yy: float,
        s_zz: float,
        t_xy: float = 0.0,
        t_yz: float = 0.0,
        t_zx: float = 0.0,
        S_y: Optional[float] = None,
        mc_cohesion: Optional[float] = None,
        mc_phi_deg: Optional[float] = None,
        claimed: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        I1 = s_xx + s_yy + s_zz
        I2 = s_xx * s_yy + s_yy * s_zz + s_zz * s_xx - t_xy * t_xy - t_yz * t_yz - t_zx * t_zx
        I3 = (
            s_xx * (s_yy * s_zz - t_yz * t_yz)
            - t_xy * (t_xy * s_zz - t_yz * t_zx)
            + t_zx * (t_xy * t_yz - s_yy * t_zx)
        )

        s_m = I1 / 3.0
        d_xx, d_yy, d_zz = s_xx - s_m, s_yy - s_m, s_zz - s_m
        J2 = 0.5 * (d_xx * d_xx + d_yy * d_yy + d_zz * d_zz) + (t_xy * t_xy + t_yz * t_yz + t_zx * t_zx)
        J3 = (
            d_xx * (d_yy * d_zz - t_yz * t_yz)
            - t_xy * (t_xy * d_zz - t_yz * t_zx)
            + t_zx * (t_xy * t_yz - d_yy * t_zx)
        )

        if J2 <= 1e-24:
            s1 = s2 = s3 = s_m
            lode_deg = 0.0
        else:
            cos3t = (1.5 * math.sqrt(3.0)) * J3 / (J2 ** 1.5)
            cos3t = max(-1.0, min(1.0, cos3t))  # strict clamp prevents NaN on uniaxial states
            theta = math.acos(cos3t) / 3.0
            lode_deg = math.degrees(theta)
            r = (2.0 / math.sqrt(3.0)) * math.sqrt(J2)
            s1 = s_m + r * math.cos(theta)
            s2 = s_m + r * math.cos(theta - 2.0 * math.pi / 3.0)
            s3 = s_m + r * math.cos(theta + 2.0 * math.pi / 3.0)
            s1, s2, s3 = sorted((s1, s2, s3), reverse=True)

        sigma_vM = math.sqrt(max(0.0, 3.0 * J2))
        tau_max_3D = 0.5 * (s1 - s3)
        sigma_tresca = s1 - s3
        tau_max_2D_xy = math.hypot(0.5 * (s_xx - s_yy), t_xy)

        computed: Dict[str, Any] = {
            "I1": round(I1, 6),
            "I2": round(I2, 6),
            "I3": round(I3, 6),
            "J2": round(J2, 6),
            "J3": round(J3, 6),
            "lode_deg": round(lode_deg, 6),
            "sigma_1": round(s1, 6),
            "sigma_2": round(s2, 6),
            "sigma_3": round(s3, 6),
            "sigma_vM": round(sigma_vM, 6),
            "tau_max_3D": round(tau_max_3D, 6),
            "sigma_tresca": round(sigma_tresca, 6),
        }

        if S_y is not None and S_y > 0:
            computed["SF_vM"] = round(S_y / max(sigma_vM, 1e-12), 6)
            computed["SF_tresca"] = round(S_y / max(sigma_tresca, 1e-12), 6)

        if mc_cohesion is not None and mc_phi_deg is not None and mc_cohesion > 0:
            phi = math.radians(mc_phi_deg)
            s_t = 2.0 * mc_cohesion * math.cos(phi) / (1.0 + math.sin(phi))
            s_c = 2.0 * mc_cohesion * math.cos(phi) / (1.0 - math.sin(phi))
            mc_idx = s1 / s_t - s3 / s_c
            computed["MC_index"] = round(mc_idx, 6)
            computed["SF_MC"] = round(1.0 / mc_idx, 6) if mc_idx > 1e-12 else float("inf")

        if claimed:
            for key in ("sigma_1", "sigma_2", "sigma_3", "sigma_vM", "tau_max_3D", "sigma_tresca", "SF_vM", "SF_tresca", "SF_MC"):
                if key in claimed and key in computed and math.isfinite(float(computed[key])):
                    c_val = float(claimed[key])
                    t_val = float(computed[key])
                    denom = max(abs(t_val), 1.0 if key.startswith("sigma") or key.startswith("tau") else 1e-9)
                    rel_err = abs(c_val - t_val) / denom
                    if rel_err > rel_tol:
                        hint = ""
                        if key == "tau_max_3D" and abs(c_val - tau_max_2D_xy) / max(tau_max_3D, 1e-9) < 0.05 and tau_max_3D > tau_max_2D_xy * 1.1:
                            hint = " (2D-vs-3D Mohr shear trap: omitted sigma_3=0 / out-of-plane principal!)"
                        elif key == "sigma_vM" and abs(c_val - math.sqrt(max(0.0, 2.0 * J2))) / max(sigma_vM, 1e-9) < 0.03:
                            hint = " (used sqrt(2*J2) instead of sqrt(3*J2), -18.35% error!)"
                        errors.append({
                            "code": "WAVE64_STRESS3D_FAILURE_FAIL",
                            "subcode": f"STRESS3D_{key.upper()}_MISMATCH",
                            "message": f"Claimed {key}={c_val:.5f} vs exact {t_val:.5f} (rel_err={rel_err:.2%}){hint}.",
                        })

        return {"passed": len(errors) == 0, "computed": computed, "errors": errors, "warnings": warnings}


# ---------------------------------------------------------------------------
# 2. Thermal Radiation (CODATA 2022) & Optical Radiometry/Diffraction Verifier
# ---------------------------------------------------------------------------

class RadiationOpticsCODATAVerifier:
    """Deterministic CODATA 2022 Planck/Wien/Gray-Body, Beer-Lambert & Rayleigh verifier."""

    H_PLANCK = 6.62607015e-34
    C_LIGHT = 299792458.0
    K_BOLTZ = 1.380649e-23
    SIGMA_SB = 5.670374419e-8
    B_WIEN = 2.897771955e-3

    @classmethod
    def verify_gray_radiation(
        cls,
        T1_K: float,
        T2_K: float,
        A1_m2: float,
        A2_m2: float,
        eps1: float,
        eps2: float,
        F12: float,
        claimed: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if T1_K <= 0 or T2_K <= 0 or A1_m2 <= 0 or A2_m2 <= 0 or not (0 < eps1 <= 1) or not (0 < eps2 <= 1) or not (0 < F12 <= 1):
            errors.append({
                "code": "WAVE64_RADIATION_OPTICS_FAIL",
                "subcode": "INVALID_RADIATION_INPUT",
                "message": "Invalid Kelvin temperatures, areas, emissivities, or view factor.",
            })
            return {"passed": False, "computed": {}, "errors": errors, "warnings": warnings}

        R_s1 = (1.0 - eps1) / (eps1 * A1_m2)
        R_sp = 1.0 / (A1_m2 * F12)
        R_s2 = (1.0 - eps2) / (eps2 * A2_m2)
        R_tot = R_s1 + R_sp + R_s2
        Q12_W = cls.SIGMA_SB * (T1_K ** 4 - T2_K ** 4) / R_tot
        Q_bb_W = cls.SIGMA_SB * A1_m2 * F12 * (T1_K ** 4 - T2_K ** 4)
        Q_c_trap = cls.SIGMA_SB * (((T1_K - 273.15) ** 4) - ((T2_K - 273.15) ** 4)) / R_tot
        lambda_max_1_um = (cls.B_WIEN / T1_K) * 1e6

        computed = {
            "R_total_inv_m2": round(R_tot, 6),
            "Q12_W": round(Q12_W, 4),
            "q1_flux_W_m2": round(Q12_W / A1_m2, 4),
            "lambda_max_1_um": round(lambda_max_1_um, 6),
        }

        if claimed:
            for key in ("Q12_W", "q1_flux_W_m2", "lambda_max_1_um"):
                if key in claimed:
                    c_val = float(claimed[key])
                    t_val = float(computed[key])
                    rel_err = abs(c_val - t_val) / max(abs(t_val), 1e-9)
                    if rel_err > rel_tol:
                        hint = ""
                        if key == "Q12_W" and abs(c_val - Q_c_trap) / max(abs(Q_c_trap), 1e-9) < 0.05:
                            hint = " (Celsius-in-T^4 trap: forgot +273.15 Kelvin conversion!)"
                        elif key == "Q12_W" and abs(c_val - Q_bb_W) / max(abs(Q_bb_W), 1e-9) < 0.05:
                            hint = " (omitted gray surface resistances (1-eps)/(eps*A)!)"
                        errors.append({
                            "code": "WAVE64_RADIATION_OPTICS_FAIL",
                            "subcode": f"RAD_{key.upper()}_MISMATCH",
                            "message": f"Claimed {key}={c_val:.5f} vs exact {t_val:.5f} (rel_err={rel_err:.2%}){hint}.",
                        })

        return {"passed": len(errors) == 0, "computed": computed, "errors": errors, "warnings": warnings}

    @classmethod
    def verify_beer_lambert_and_rayleigh(
        cls,
        beer_lambert: Optional[Dict[str, float]] = None,
        rayleigh: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        computed: Dict[str, Any] = {}

        if beer_lambert:
            eps_m = float(beer_lambert["eps_molar"])
            path_cm = float(beer_lambert["path_cm"])
            conc_M = float(beer_lambert["conc_M"])
            A10 = eps_m * path_cm * conc_M
            T_trans = 10.0 ** (-A10)
            tau_nap = math.log(10.0) * A10
            computed["beer_lambert"] = {
                "A10": round(A10, 6),
                "T_trans": round(T_trans, 6),
                "tau_napierian": round(tau_nap, 6),
            }
            if "claimed_T_trans" in beer_lambert:
                c_T = float(beer_lambert["claimed_T_trans"])
                rel_err = abs(c_T - T_trans) / max(T_trans, 1e-9)
                if rel_err > rel_tol:
                    hint = " (ln vs log10 trap: used exp(-A10) instead of 10^(-A10)!)" if abs(c_T - math.exp(-A10)) / max(math.exp(-A10), 1e-9) < 0.03 else ""
                    errors.append({
                        "code": "WAVE64_RADIATION_OPTICS_FAIL",
                        "subcode": "BEER_LAMBERT_TRANSMITTANCE_MISMATCH",
                        "message": f"Claimed T={c_T:.6f} vs exact {T_trans:.6f} (rel_err={rel_err:.2%}){hint}.",
                    })

        if rayleigh:
            lam_m = float(rayleigh["lambda_m"])
            D_m = float(rayleigh["aperture_D_m"])
            theta_min = 1.22 * lam_m / D_m
            computed["rayleigh"] = {"theta_min_rad": theta_min}
            if "claimed_theta_min_rad" in rayleigh:
                c_th = float(rayleigh["claimed_theta_min_rad"])
                rel_err = abs(c_th - theta_min) / max(theta_min, 1e-15)
                if rel_err > rel_tol:
                    hint = " (omitted 1.22 Airy disk Bessel factor!)" if abs(c_th - lam_m / D_m) / max(lam_m / D_m, 1e-15) < 0.03 else ""
                    errors.append({
                        "code": "WAVE64_RADIATION_OPTICS_FAIL",
                        "subcode": "RAYLEIGH_RESOLUTION_MISMATCH",
                        "message": f"Claimed theta_min={c_th:.6e} vs exact {theta_min:.6e} (rel_err={rel_err:.2%}){hint}.",
                    })

        return {"passed": len(errors) == 0, "computed": computed, "errors": errors, "warnings": warnings}


# ---------------------------------------------------------------------------
# 3. AST-Safe Adaptive Gauss-Kronrod (G7-K15) Quadrature Verifier
# ---------------------------------------------------------------------------

class AdaptiveGaussKronrodG7K15Verifier:
    """Pure-Python AST-safe adaptive G7-K15 quadrature verifier with aliasing/singularity flags."""

    XGK = (
        0.9914553711208126,
        0.9491079123427585,
        0.8648644233597691,
        0.7415311855993945,
        0.5860872354676911,
        0.4058451513773972,
        0.20778495500789848,
        0.0,
    )
    WGK = (
        0.022935322010529224,
        0.06309209262997856,
        0.10479001032225019,
        0.14065325971552592,
        0.1690047266392679,
        0.19035057806478542,
        0.20443294007529889,
        0.20948214108472782,
    )
    WG = (
        0.1294849661688697,
        0.27970539148927664,
        0.3818300505051189,
        0.4179591836734694,
    )

    _BINOPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow}
    _UNARYOPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
    _FUNCS = {
        "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan,
        "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh, "exp": math.exp, "expm1": math.expm1,
        "log": math.log, "log10": math.log10, "sqrt": math.sqrt, "abs": abs, "erf": math.erf, "erfc": math.erfc,
    }
    _CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau}

    @classmethod
    def _compile_safe(cls, expr: str, var_name: str = "x", params: Optional[Dict[str, float]] = None) -> Callable[[float], float]:
        tree = ast.parse(expr.strip(), mode="eval")
        consts = dict(cls._CONSTS, **(params or {}))

        def _eval(node: ast.AST, x_val: float) -> float:
            if isinstance(node, ast.Expression):
                return _eval(node.body, x_val)
            if isinstance(node, ast.Constant) and not isinstance(node.value, bool) and isinstance(node.value, (int, float)):
                return float(node.value)
            if isinstance(node, ast.Name):
                if node.id == var_name:
                    return x_val
                if node.id in consts:
                    return float(consts[node.id])
                raise ValueError(f"Disallowed symbol: {node.id}")
            if isinstance(node, ast.BinOp) and type(node.op) in cls._BINOPS:
                return float(cls._BINOPS[type(node.op)](_eval(node.left, x_val), _eval(node.right, x_val)))
            if isinstance(node, ast.UnaryOp) and type(node.op) in cls._UNARYOPS:
                return float(cls._UNARYOPS[type(node.op)](_eval(node.operand, x_val)))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in cls._FUNCS and not node.keywords:
                return float(cls._FUNCS[node.func.id](*(_eval(arg, x_val) for arg in node.args)))
            raise ValueError(f"Disallowed AST node: {type(node).__name__}")

        # Dry-run AST structure validation at x=0.5 (allows domain errors, rejects unsafe AST)
        try:
            _eval(tree, 0.5)
        except ValueError as exc:
            if "Disallowed" in str(exc):
                raise
        except Exception:
            pass
        return lambda x_val: _eval(tree, x_val)

    @classmethod
    def _panel(cls, f: Callable[[float], float], a: float, b: float) -> Dict[str, Any]:
        c = 0.5 * (a + b)
        h = 0.5 * (b - a)
        try:
            fc = f(c)
            if not math.isfinite(fc):
                return {"ok": False}
        except Exception:
            return {"ok": False}

        fv_neg, fv_pos = [0.0] * 7, [0.0] * 7
        res_g = cls.WG[3] * fc
        res_k = cls.WGK[7] * fc
        for j in range(7):
            dx = h * cls.XGK[j]
            try:
                f1 = f(c - dx)
                f2 = f(c + dx)
                if not (math.isfinite(f1) and math.isfinite(f2)):
                    return {"ok": False}
            except Exception:
                return {"ok": False}
            fv_neg[j], fv_pos[j] = f1, f2
            fsum = f1 + f2
            res_k += cls.WGK[j] * fsum
            if j % 2 == 1:
                res_g += cls.WG[j // 2] * fsum

        i_k, i_g = res_k * h, res_g * h
        ordered = [fv_neg[j] for j in range(7)] + [fc] + [fv_pos[j] for j in range(6, -1, -1)]
        sign_changes = sum(1 for i in range(14) if (ordered[i] < 0 < ordered[i + 1]) or (ordered[i] > 0 > ordered[i + 1]))
        tv = sum(abs(ordered[i + 1] - ordered[i]) for i in range(14))
        osc_ratio = tv / max(max(abs(v) for v in ordered), 1e-30)
        ep_ratio = max(abs(ordered[0]), abs(ordered[-1])) / max(abs(ordered[7]), abs(ordered[6]), abs(ordered[8]), 1e-30)
        return {
            "ok": True, "a": a, "b": b, "i_k": i_k, "err": abs(i_k - i_g),
            "sign_changes": sign_changes, "osc_ratio": osc_ratio, "endpoint_ratio": ep_ratio,
        }

    @classmethod
    def verify_integral(
        cls,
        expr: str,
        a: float,
        b: float,
        claimed_value: Optional[float] = None,
        var_name: str = "x",
        params: Optional[Dict[str, float]] = None,
        abs_tol: float = 1e-7,
        rel_tol: float = 1e-6,
        claim_rel_tol: float = 0.02,
        max_panels: int = 128,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        try:
            f = cls._compile_safe(expr, var_name=var_name, params=params)
        except Exception as exc:
            errors.append({
                "code": "WAVE64_QUADRATURE_G7K15_FAIL",
                "subcode": "UNSAFE_OR_INVALID_EXPR",
                "message": f"AST safety/parse failed: {exc}",
            })
            return {"passed": False, "computed": {}, "errors": errors, "warnings": warnings}

        sign = 1.0
        lo, hi = float(a), float(b)
        if lo == hi:
            total, err_est, panels, aliasing, singular = 0.0, 0.0, 0, False, False
        else:
            if lo > hi:
                lo, hi, sign = hi, lo, -1.0
            p0 = cls._panel(f, lo, hi)
            if not p0["ok"]:
                errors.append({
                    "code": "WAVE64_QUADRATURE_G7K15_FAIL",
                    "subcode": "NONFINITE_INTEGRAND",
                    "message": "Integrand evaluated non-finite on initial G7-K15 panel.",
                })
                return {"passed": False, "computed": {}, "errors": errors, "warnings": warnings}

            heap: List[Tuple[float, int, Dict[str, Any]]] = [(-p0["err"], 0, p0)]
            total = p0["i_k"]
            err_est = p0["err"]
            seq = 1
            aliasing = p0["sign_changes"] >= 5 or p0["osc_ratio"] >= 8.0
            def _ep_bad(x_pt: float) -> bool:
                try:
                    return not math.isfinite(f(x_pt))
                except Exception:
                    return True
            singular = (p0["endpoint_ratio"] >= 8.0) or _ep_bad(lo) or _ep_bad(hi)

            # Force at least one split if aliasing or endpoint singularity suspected
            forced = aliasing or singular
            while len(heap) < max_panels:
                target = max(abs_tol, rel_tol * abs(total))
                if not forced and err_est <= target:
                    break
                forced = False
                _, _, cur = heapq.heappop(heap)
                mid = 0.5 * (cur["a"] + cur["b"])
                if mid <= cur["a"] or mid >= cur["b"]:
                    heapq.heappush(heap, (-cur["err"], seq, cur))
                    break
                pl = cls._panel(f, cur["a"], mid)
                pr = cls._panel(f, mid, cur["b"])
                if not (pl["ok"] and pr["ok"]):
                    heapq.heappush(heap, (-cur["err"], seq, cur))
                    singular = True
                    break
                total += (pl["i_k"] + pr["i_k"]) - cur["i_k"]
                err_est += (pl["err"] + pr["err"]) - cur["err"]
                if pl["sign_changes"] >= 5 or pr["sign_changes"] >= 5 or pl["osc_ratio"] >= 8.0 or pr["osc_ratio"] >= 8.0:
                    aliasing = True
                if pl["endpoint_ratio"] >= 8.0 or pr["endpoint_ratio"] >= 8.0:
                    singular = True
                heapq.heappush(heap, (-pl["err"], seq, pl))
                seq += 1
                heapq.heappush(heap, (-pr["err"], seq, pr))
                seq += 1
            panels = len(heap)
            total *= sign

        computed = {
            "integral_K15": round(total, 10),
            "error_est": err_est,
            "panels": panels,
            "aliasing_suspect": aliasing,
            "singularity_suspect": singular,
        }

        if claimed_value is not None:
            c_val = float(claimed_value)
            denom = max(abs(total), 1e-9)
            rel_err = abs(c_val - total) / denom
            if rel_err > claim_rel_tol:
                errors.append({
                    "code": "WAVE64_QUADRATURE_G7K15_FAIL",
                    "subcode": "INTEGRAL_VALUE_MISMATCH",
                    "message": (
                        f"Claimed integral={c_val:.6g} vs G7-K15={total:.6g} "
                        f"(rel_err={rel_err:.2%}, est_err={err_est:.2e}, panels={panels})."
                    ),
                })

        return {"passed": len(errors) == 0, "computed": computed, "errors": errors, "warnings": warnings}


# ---------------------------------------------------------------------------
# 4. Unified Wave 64 Guard Runner
# ---------------------------------------------------------------------------

def run_wave64_stress3d_radopt_g7k15_guard(
    stress3d_spec: Optional[Dict[str, Any]] = None,
    gray_rad_spec: Optional[Dict[str, Any]] = None,
    optics_spec: Optional[Dict[str, Any]] = None,
    quadrature_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Wave 64 gate runner for APEX-HERMES v10.50."""
    blocking_errors: List[Dict[str, Any]] = []
    warnings: List[str] = []
    metrics: Dict[str, Any] = {}

    if stress3d_spec:
        res = StressTensor3DFailureVerifier.verify_stress_3d(**stress3d_spec)
        metrics["stress3d"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if gray_rad_spec:
        res = RadiationOpticsCODATAVerifier.verify_gray_radiation(**gray_rad_spec)
        metrics["gray_radiation"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if optics_spec:
        res = RadiationOpticsCODATAVerifier.verify_beer_lambert_and_rayleigh(**optics_spec)
        metrics["optics"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if quadrature_spec:
        res = AdaptiveGaussKronrodG7K15Verifier.verify_integral(**quadrature_spec)
        metrics["quadrature_g7k15"] = res["computed"]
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
    # 1. 3D Stress Tensor (general 3D + biaxial 2D-vs-3D Mohr shear trap)
    r_s3_ok = StressTensor3DFailureVerifier.verify_stress_3d(
        s_xx=120.0, s_yy=60.0, s_zz=-30.0, t_xy=40.0, t_yz=-20.0, t_zx=25.0,
        S_y=250.0, mc_cohesion=50.0, mc_phi_deg=30.0,
        claimed={"sigma_1": 141.106, "sigma_3": -41.376, "sigma_vM": 158.035, "tau_max_3D": 91.241, "SF_vM": 1.582, "SF_MC": 0.3727},
    )
    assert r_s3_ok["passed"], f"Clean 3D stress failed: {r_s3_ok}"

    r_s3_sab = StressTensor3DFailureVerifier.verify_stress_3d(
        s_xx=100.0, s_yy=80.0, s_zz=0.0, S_y=250.0,
        claimed={"tau_max_3D": 10.0, "sigma_vM": 74.833},  # 2D Mohr trap (-80%) + sqrt(2*J2) trap (-18.35%)
    )
    assert not r_s3_sab["passed"] and len(r_s3_sab["errors"]) == 2

    # 2. Thermal Radiation (CODATA 2022) + Beer-Lambert & Rayleigh
    r_rad_ok = RadiationOpticsCODATAVerifier.verify_gray_radiation(
        T1_K=800.0, T2_K=300.0, A1_m2=2.0, A2_m2=4.0, eps1=0.80, eps2=0.50, F12=0.60,
        claimed={"Q12_W": 18841.29, "lambda_max_1_um": 3.6222},
    )
    assert r_rad_ok["passed"], f"Clean gray radiation failed: {r_rad_ok}"

    r_rad_sab = RadiationOpticsCODATAVerifier.verify_gray_radiation(
        T1_K=800.0, T2_K=300.0, A1_m2=2.0, A2_m2=4.0, eps1=0.80, eps2=0.50, F12=0.60,
        claimed={"Q12_W": 3615.51},  # Celsius-in-T^4 trap (-80.8%)
    )
    assert not r_rad_sab["passed"]

    r_opt_ok = RadiationOpticsCODATAVerifier.verify_beer_lambert_and_rayleigh(
        beer_lambert={"eps_molar": 15000.0, "path_cm": 1.0, "conc_M": 3e-5, "claimed_T_trans": 0.3548},
        rayleigh={"lambda_m": 550e-9, "aperture_D_m": 2.4, "claimed_theta_min_rad": 2.7958e-7},
    )
    assert r_opt_ok["passed"], f"Clean optics failed: {r_opt_ok}"

    r_opt_sab = RadiationOpticsCODATAVerifier.verify_beer_lambert_and_rayleigh(
        beer_lambert={"eps_molar": 15000.0, "path_cm": 1.0, "conc_M": 3e-5, "claimed_T_trans": 0.6376},  # exp(-A10) trap
        rayleigh={"lambda_m": 550e-9, "aperture_D_m": 2.4, "claimed_theta_min_rad": 2.2917e-7},  # omitted 1.22 trap
    )
    assert not r_opt_sab["passed"] and len(r_opt_sab["errors"]) == 2

    # 3. Adaptive Gauss-Kronrod G7-K15 (oscillatory + endpoint singularity + sabotage + AST security)
    r_q_osc = AdaptiveGaussKronrodG7K15Verifier.verify_integral(
        "sin(80*x)", 0.0, 1.0, claimed_value=(1.0 - math.cos(80.0)) / 80.0
    )
    assert r_q_osc["passed"] and r_q_osc["computed"]["aliasing_suspect"]

    r_q_sing = AdaptiveGaussKronrodG7K15Verifier.verify_integral("1/sqrt(x)", 0.0, 1.0, claimed_value=2.0)
    assert r_q_sing["passed"] and r_q_sing["computed"]["singularity_suspect"]

    r_q_sab = AdaptiveGaussKronrodG7K15Verifier.verify_integral("x**3 / expm1(x)", 0.1, 5.0, claimed_value=4.10)
    assert not r_q_sab["passed"]

    r_q_sec = AdaptiveGaussKronrodG7K15Verifier.verify_integral("__import__('os').system('id')", 0.0, 1.0)
    assert not r_q_sec["passed"] and r_q_sec["errors"][0]["subcode"] == "UNSAFE_OR_INVALID_EXPR"

    print("WAVE 64 (v10.50) STRESS3D + RADIATION_OPTICS + G7K15_QUADRATURE SELFTEST PASSED")


if __name__ == "__main__":
    _run_selftests()
