"""APEX-HERMES v10.48 — Wave 62 Deterministic Verification Suite.

Three orthogonal high-leverage verification gates (100% pure Python stdlib):
1. ShallowFoundationAndSeismicELFVerifier:
   - Vesic & Meyerhof general bearing capacity with GWT Cases I-III (gamma' = gamma_sat - gamma_w),
     one/two-way eccentricity (B' = B - 2*e_B, L' = L - 2*e_L), gross vs net allowable pressure.
   - ASCE 7-22 Equivalent Lateral Force (ELF) base shear (C_s, C_s_max, C_s_min bounds),
     vertical distribution (k(T) interpolation, C_vx, F_x), and inelastic story drift (C_d * delta_xe / I_e <= Delta_a).
2. InductionMotorSteinmetzVerifier:
   - IEEE Std 112 / NEMA MG 1 3-phase Y-connected induction motor Steinmetz per-phase equivalent circuit
     (V_ph = V_LL/sqrt(3), optional shunt R_c), exact power-flow conservation (P_in -> P_scl + P_core -> P_ag -> P_rcl -> P_conv -> P_out),
     induced torque (P_ag/omega_s == P_conv/omega_r), and Thevenin breakdown slip/torque (s_max, T_max).
3. SchwartzZippelAlgebraicEquivVerifier:
   - AST-safe 3-layer randomized algebraic equivalence checker (zero eval/exec):
     Layer 1: Exact Schwartz-Zippel over GF(2^61 - 1) for polynomial/rational expressions.
     Layer 2: Multi-point complex evaluation with relative condition-number guard.
     Layer 3: Complex-step partial derivative verification (Im[f(x + i*h*e_v)]/h, h=1e-20).
"""

from __future__ import annotations

import ast
import cmath
import math
import random
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. Shallow Foundation Bearing Capacity (Vesic/Meyerhof) & ASCE 7-22 ELF
# ---------------------------------------------------------------------------

class ShallowFoundationAndSeismicELFVerifier:
    """Deterministic civil/geotechnical bearing capacity and ASCE 7-22 ELF seismic verifier."""

    GAMMA_W_KN_M3 = 9.81

    @classmethod
    def verify_bearing_capacity(
        cls,
        B_m: float,
        L_m: float,
        Df_m: float,
        c_kPa: float,
        phi_deg: float,
        gamma_dry_kN_m3: float,
        gamma_sat_kN_m3: Optional[float] = None,
        gwt_depth_from_surface_m: Optional[float] = None,
        e_B_m: float = 0.0,
        e_L_m: float = 0.0,
        FS: float = 3.0,
        method: str = "vesic",
        claimed: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if B_m <= 0 or L_m <= 0 or Df_m < 0 or FS <= 0 or phi_deg < 0 or phi_deg >= 60:
            errors.append({
                "code": "WAVE62_GEOTECH_SEISMIC_FAIL",
                "subcode": "INVALID_FOOTING_INPUT",
                "message": "Invalid footing dimensions, FS, or friction angle.",
            })
            return {"passed": False, "computed": {}, "errors": errors, "warnings": warnings}

        B_eff = B_m - 2.0 * abs(e_B_m)
        L_eff = L_m - 2.0 * abs(e_L_m)
        if B_eff <= 0 or L_eff <= 0:
            errors.append({
                "code": "WAVE62_GEOTECH_SEISMIC_FAIL",
                "subcode": "ECCENTRICITY_EXCEEDS_FOOTING",
                "message": f"Effective dimensions non-positive: B'={B_eff:.4f}, L'={L_eff:.4f}.",
            })
            return {"passed": False, "computed": {}, "errors": errors, "warnings": warnings}

        if abs(e_B_m) > B_m / 6.0 or abs(e_L_m) > L_m / 6.0:
            warnings.append("Eccentricity outside middle-third kern (e > B/6 or L/6).")

        A_eff = B_eff * L_eff
        phi_rad = math.radians(phi_deg)
        tan_phi = math.tan(phi_rad)

        # Exact bearing capacity factors
        if phi_deg == 0.0:
            Nq = 1.0
            Nc = math.pi + 2.0  # 5.14159...
            Ngamma = 0.0
        else:
            Nq = math.exp(math.pi * tan_phi) * (math.tan(math.pi / 4.0 + phi_rad / 2.0) ** 2)
            Nc = (Nq - 1.0) / tan_phi
            if method.lower() == "meyerhof":
                Ngamma = (Nq - 1.0) * math.tan(1.4 * phi_rad)
            else:
                Ngamma = 2.0 * (Nq + 1.0) * tan_phi

        # De Beer / Vesic shape factors using B'/L'
        ratio_BL = B_eff / L_eff
        s_c = 1.0 + ratio_BL * (Nq / Nc)
        s_q = 1.0 + ratio_BL * tan_phi
        s_gamma = max(0.6, 1.0 - 0.4 * ratio_BL)

        # Hansen / Vesic depth factors using actual B (Df/B)
        k_d = (Df_m / B_m) if (Df_m / B_m) <= 1.0 else math.atan(Df_m / B_m)
        if phi_deg == 0.0:
            d_c = 1.0 + 0.4 * k_d
            d_q = 1.0
            d_gamma = 1.0
        else:
            d_q = 1.0 + 2.0 * tan_phi * ((1.0 - math.sin(phi_rad)) ** 2) * k_d
            d_c = d_q - (1.0 - d_q) / (Nc * tan_phi)
            d_gamma = 1.0

        # Groundwater table correction (Cases I, II, III)
        g_sat = gamma_sat_kN_m3 if gamma_sat_kN_m3 is not None else gamma_dry_kN_m3
        gamma_prime = max(0.1, g_sat - cls.GAMMA_W_KN_M3)

        if gwt_depth_from_surface_m is None or gwt_depth_from_surface_m >= Df_m + B_m:
            # No GWT influence
            q_eff = gamma_dry_kN_m3 * Df_m
            gamma_base = gamma_dry_kN_m3
            gwt_case = "NONE"
        elif gwt_depth_from_surface_m <= Df_m:
            # Case I (water at or above footing base) or Case II (exactly at base)
            D1 = max(0.0, gwt_depth_from_surface_m)
            q_eff = gamma_dry_kN_m3 * D1 + gamma_prime * (Df_m - D1)
            gamma_base = gamma_prime
            gwt_case = "CASE_II_AT_BASE" if abs(gwt_depth_from_surface_m - Df_m) < 1e-9 else "CASE_I_ABOVE_BASE"
        else:
            # Case III (0 < d < B below footing base)
            d = gwt_depth_from_surface_m - Df_m
            q_eff = gamma_dry_kN_m3 * Df_m
            gamma_base = gamma_prime + (d / B_m) * (gamma_dry_kN_m3 - gamma_prime)
            gwt_case = "CASE_III_BELOW_BASE"

        term_c = c_kPa * Nc * s_c * d_c
        term_q = q_eff * Nq * s_q * d_q
        term_g = 0.5 * gamma_base * B_eff * Ngamma * s_gamma * d_gamma
        q_u = term_c + term_q + term_g

        q_all_gross = q_u / FS
        q_all_net = (q_u - q_eff) / FS
        Q_all_gross = q_all_gross * A_eff

        computed = {
            "B_eff_m": round(B_eff, 6),
            "L_eff_m": round(L_eff, 6),
            "A_eff_m2": round(A_eff, 6),
            "Nq": round(Nq, 6),
            "Nc": round(Nc, 6),
            "Ngamma": round(Ngamma, 6),
            "gwt_case": gwt_case,
            "q_eff_kPa": round(q_eff, 6),
            "gamma_base_kN_m3": round(gamma_base, 6),
            "q_u_kPa": round(q_u, 4),
            "q_all_gross_kPa": round(q_all_gross, 4),
            "q_all_net_kPa": round(q_all_net, 4),
            "Q_all_gross_kN": round(Q_all_gross, 4),
        }

        if claimed:
            for key in ("q_u_kPa", "q_all_gross_kPa", "q_all_net_kPa", "Q_all_gross_kN"):
                if key in claimed:
                    c_val = float(claimed[key])
                    t_val = float(computed[key])
                    rel_err = abs(c_val - t_val) / max(abs(t_val), 1e-9)
                    if rel_err > rel_tol:
                        hint = ""
                        if gwt_case != "NONE" and c_val > t_val * 1.08:
                            hint = " (possible GWT submerged gamma' omission or B'=B-2*e_B omission)"
                        errors.append({
                            "code": "WAVE62_GEOTECH_SEISMIC_FAIL",
                            "subcode": f"BEARING_{key.upper()}_MISMATCH",
                            "message": (
                                f"Claimed {key}={c_val:.4f} vs exact {t_val:.4f} "
                                f"(rel_err={rel_err:.2%} > {rel_tol:.1%}){hint}."
                            ),
                        })

        return {"passed": len(errors) == 0, "computed": computed, "errors": errors, "warnings": warnings}

    @classmethod
    def verify_asce7_elf(
        cls,
        S_DS: float,
        S_D1: float,
        R: float,
        I_e: float,
        C_d: float,
        T_s: float,
        T_L_s: float,
        stories: Sequence[Dict[str, float]],
        S_1: float = 0.0,
        drift_limit_ratio: float = 0.020,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        """Verify ASCE 7-22 ELF base shear, vertical force distribution, and inelastic drift.

        Each story dict: {"level": int, "w": float, "h": float, "h_sx": float, "delta_xe": float (optional)}.
        """
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if R <= 0 or I_e <= 0 or C_d <= 0 or T_s <= 0 or not stories:
            errors.append({
                "code": "WAVE62_GEOTECH_SEISMIC_FAIL",
                "subcode": "INVALID_ELF_INPUT",
                "message": "Invalid ASCE 7-22 ELF parameters.",
            })
            return {"passed": False, "computed": {}, "errors": errors, "warnings": warnings}

        R_over_Ie = R / I_e
        Cs_base = S_DS / R_over_Ie
        Cs_max = (S_D1 / (T_s * R_over_Ie)) if T_s <= T_L_s else (S_D1 * T_L_s / ((T_s ** 2) * R_over_Ie))
        Cs_min = max(0.044 * S_DS * I_e, 0.01)
        if S_1 >= 0.6:
            Cs_min = max(Cs_min, 0.5 * S_1 / R_over_Ie)

        Cs = max(min(Cs_base, Cs_max), Cs_min)
        W_total = sum(float(st["w"]) for st in stories)
        V_base = Cs * W_total

        if T_s <= 0.5:
            k_exp = 1.0
        elif T_s >= 2.5:
            k_exp = 2.0
        else:
            k_exp = 1.0 + (T_s - 0.5) / 2.0

        denom = sum(float(st["w"]) * (float(st["h"]) ** k_exp) for st in stories)
        story_results: List[Dict[str, Any]] = []
        any_drift_fail = False
        max_drift_ratio = 0.0

        for st in stories:
            w_x = float(st["w"])
            h_x = float(st["h"])
            C_vx = (w_x * (h_x ** k_exp)) / denom if denom > 0 else 0.0
            F_x = C_vx * V_base
            row: Dict[str, Any] = {
                "level": int(st.get("level", 0)),
                "C_vx": round(C_vx, 6),
                "F_x": round(F_x, 4),
            }
            if "delta_xe" in st and "h_sx" in st:
                d_xe = float(st["delta_xe"])
                h_sx = float(st["h_sx"])
                d_x = C_d * d_xe / I_e
                d_allow = drift_limit_ratio * h_sx
                drift_ok = d_x <= d_allow + 1e-9
                if not drift_ok:
                    any_drift_fail = True
                max_drift_ratio = max(max_drift_ratio, d_x / max(d_allow, 1e-9))
                row.update({
                    "delta_x": round(d_x, 4),
                    "Delta_a": round(d_allow, 4),
                    "drift_pass": drift_ok,
                })
            story_results.append(row)

        computed = {
            "Cs_base": round(Cs_base, 6),
            "Cs_max": round(Cs_max, 6),
            "Cs_min": round(Cs_min, 6),
            "Cs": round(Cs, 6),
            "W_total": round(W_total, 4),
            "V_base": round(V_base, 4),
            "k_exp": round(k_exp, 6),
            "all_drifts_pass": not any_drift_fail,
            "max_drift_utilization": round(max_drift_ratio, 4),
            "stories": story_results,
        }

        if claimed:
            for key in ("Cs", "V_base", "k_exp"):
                if key in claimed:
                    c_val = float(claimed[key])
                    t_val = float(computed[key])
                    rel_err = abs(c_val - t_val) / max(abs(t_val), 1e-9)
                    if rel_err > rel_tol:
                        errors.append({
                            "code": "WAVE62_GEOTECH_SEISMIC_FAIL",
                            "subcode": f"ELF_{key.upper()}_MISMATCH",
                            "message": (
                                f"ASCE 7-22 {key}={c_val:.5f} vs exact {t_val:.5f} "
                                f"(rel_err={rel_err:.2%}; check Cs_max/Cs_min bounds)."
                            ),
                        })
            if "claimed_drift_pass" in claimed:
                c_pass = bool(claimed["claimed_drift_pass"])
                if c_pass and any_drift_fail:
                    errors.append({
                        "code": "WAVE62_GEOTECH_SEISMIC_FAIL",
                        "subcode": "INELASTIC_DRIFT_UNAMPLIFIED_TRAP",
                        "message": (
                            f"Claimed drift PASS, but amplified inelastic drift C_d*delta_xe/I_e "
                            f"exceeds Delta_a (max utilization={max_drift_ratio:.2f} > 1.00)."
                        ),
                    })

        return {"passed": len(errors) == 0, "computed": computed, "errors": errors, "warnings": warnings}


# ---------------------------------------------------------------------------
# 2. IEEE Std 112 3-Phase Induction Motor Steinmetz Equivalent Circuit Verifier
# ---------------------------------------------------------------------------

class InductionMotorSteinmetzVerifier:
    """Deterministic 3-phase Y-connected induction motor Steinmetz & power-flow verifier."""

    @classmethod
    def verify_motor_power_flow(
        cls,
        V_LL_V: float,
        f_Hz: float,
        poles: int,
        R1_ohm: float,
        X1_ohm: float,
        R2_ohm: float,
        X2_ohm: float,
        Xm_ohm: float,
        slip: float,
        Rc_ohm: Optional[float] = None,
        P_rot_W: float = 0.0,
        claimed: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if V_LL_V <= 0 or f_Hz <= 0 or poles < 2 or poles % 2 != 0 or not (0.0 < slip <= 1.0):
            errors.append({
                "code": "WAVE62_INDUCTION_MOTOR_FAIL",
                "subcode": "INVALID_MOTOR_PARAMS",
                "message": "Invalid motor voltage, frequency, pole count, or slip.",
            })
            return {"passed": False, "computed": {}, "errors": errors, "warnings": warnings}

        V_ph = V_LL_V / math.sqrt(3.0)
        n_s_rpm = 120.0 * f_Hz / poles
        omega_s = 2.0 * math.pi * n_s_rpm / 60.0
        n_r_rpm = (1.0 - slip) * n_s_rpm
        omega_r = (1.0 - slip) * omega_s

        Z1 = complex(R1_ohm, X1_ohm)
        Z2 = complex(R2_ohm / slip, X2_ohm)
        if Rc_ohm is not None and Rc_ohm > 0:
            Zm = (Rc_ohm * complex(0.0, Xm_ohm)) / (Rc_ohm + complex(0.0, Xm_ohm))
        else:
            Zm = complex(0.0, Xm_ohm)

        Z_ag = (Zm * Z2) / (Zm + Z2)
        Z_in = Z1 + Z_ag

        I1 = V_ph / Z_in
        V_ag = V_ph - I1 * Z1
        I2 = V_ag / Z2

        S_in = 3.0 * V_ph * I1.conjugate()
        P_in = S_in.real
        Q_in = S_in.imag
        PF = P_in / max(abs(S_in), 1e-12)

        P_scl = 3.0 * (abs(I1) ** 2) * R1_ohm
        P_core = (3.0 * (abs(V_ag) ** 2) / Rc_ohm) if (Rc_ohm is not None and Rc_ohm > 0) else 0.0
        P_ag = 3.0 * (abs(I2) ** 2) * (R2_ohm / slip)
        P_rcl = slip * P_ag
        P_conv = (1.0 - slip) * P_ag
        P_out = P_conv - P_rot_W
        eta = P_out / max(P_in, 1e-12)

        # Induced torque & Thevenin breakdown
        T_ind = P_ag / omega_s
        T_load = (P_out / omega_r) if omega_r > 1e-12 else 0.0

        Z_th = (Z1 * Zm) / (Z1 + Zm)
        R_th, X_th = Z_th.real, Z_th.imag
        V_th = abs(V_ph * (Zm / (Z1 + Zm)))
        denom_bd = math.hypot(R_th, X_th + X2_ohm)
        s_max = R2_ohm / denom_bd
        T_max = (3.0 * (V_th ** 2)) / (2.0 * omega_s * (R_th + denom_bd))

        # Power conservation sanity residual
        balance_err = abs(P_in - (P_scl + P_core + P_rcl + P_rot_W + P_out))
        if balance_err > 1e-4 * max(abs(P_in), 1.0):
            warnings.append(f"Internal power balance residual={balance_err:.6f} W")

        computed = {
            "V_ph_V": round(V_ph, 6),
            "n_s_rpm": round(n_s_rpm, 4),
            "n_r_rpm": round(n_r_rpm, 4),
            "I1_A": round(abs(I1), 6),
            "I2_A": round(abs(I2), 6),
            "PF": round(PF, 6),
            "P_in_W": round(P_in, 4),
            "P_scl_W": round(P_scl, 4),
            "P_core_W": round(P_core, 4),
            "P_ag_W": round(P_ag, 4),
            "P_rcl_W": round(P_rcl, 4),
            "P_conv_W": round(P_conv, 4),
            "P_out_W": round(P_out, 4),
            "eta": round(eta, 6),
            "T_ind_Nm": round(T_ind, 6),
            "T_load_Nm": round(T_load, 6),
            "s_max": round(s_max, 6),
            "T_max_Nm": round(T_max, 6),
        }

        if claimed:
            for key in ("I1_A", "PF", "P_in_W", "P_ag_W", "P_conv_W", "P_out_W", "eta", "T_ind_Nm", "s_max", "T_max_Nm"):
                if key in claimed:
                    c_val = float(claimed[key])
                    t_val = float(computed[key])
                    rel_err = abs(c_val - t_val) / max(abs(t_val), 1e-9)
                    if rel_err > rel_tol:
                        hint = ""
                        if key in ("P_in_W", "P_ag_W", "T_ind_Nm") and abs(c_val / max(t_val, 1e-9) - 3.0) < 0.05:
                            hint = " (3x error: used V_LL instead of V_ph=V_LL/sqrt(3)!)"
                        elif key == "T_max_Nm" and c_val > t_val * 1.15:
                            hint = " (possible omission of R_th in Thevenin breakdown torque!)"
                        elif key == "eta" and c_val > t_val + 0.015:
                            hint = " (possible P_ag vs P_conv confusion dropping rotor copper loss s*P_ag!)"
                        errors.append({
                            "code": "WAVE62_INDUCTION_MOTOR_FAIL",
                            "subcode": f"MOTOR_{key.upper()}_MISMATCH",
                            "message": (
                                f"Claimed {key}={c_val:.5f} vs exact {t_val:.5f} "
                                f"(rel_err={rel_err:.2%} > {rel_tol:.1%}){hint}."
                            ),
                        })

        return {"passed": len(errors) == 0, "computed": computed, "errors": errors, "warnings": warnings}


# ---------------------------------------------------------------------------
# 3. AST-Safe Schwartz-Zippel + Complex-Step Algebraic Equivalence Verifier
# ---------------------------------------------------------------------------

class SchwartzZippelAlgebraicEquivVerifier:
    """AST-safe 3-layer randomized algebraic equivalence checker (zero eval/exec)."""

    PRIME_P = (1 << 61) - 1  # Mersenne prime 2^61 - 1

    ALLOWED_CONSTS = {
        "pi": math.pi,
        "e": math.e,
        "tau": math.tau,
    }
    ALLOWED_FUNCS = {
        "sin": cmath.sin,
        "cos": cmath.cos,
        "tan": cmath.tan,
        "asin": cmath.asin,
        "acos": cmath.acos,
        "atan": cmath.atan,
        "sinh": cmath.sinh,
        "cosh": cmath.cosh,
        "tanh": cmath.tanh,
        "exp": cmath.exp,
        "log": cmath.log,
        "sqrt": cmath.sqrt,
    }

    @classmethod
    def _parse_safe(cls, expr: str) -> Tuple[ast.AST, List[str], bool]:
        """Parse expression with strict AST allowlist. Returns (tree, vars, is_gfp_eligible)."""
        tree = ast.parse(expr.strip(), mode="eval")
        free_vars: set[str] = set()
        gfp_ok = True

        def walk(node: ast.AST) -> None:
            nonlocal gfp_ok
            if isinstance(node, ast.Expression):
                walk(node.body)
            elif isinstance(node, ast.Constant):
                if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                    raise ValueError(f"Disallowed constant: {node.value!r}")
                if isinstance(node.value, float):
                    gfp_ok = False
            elif isinstance(node, ast.Name):
                if node.id.startswith("_"):
                    raise ValueError(f"Disallowed identifier: {node.id}")
                if node.id in cls.ALLOWED_CONSTS:
                    gfp_ok = False
                else:
                    free_vars.add(node.id)
            elif isinstance(node, ast.UnaryOp):
                if not isinstance(node.op, (ast.UAdd, ast.USub)):
                    raise ValueError(f"Disallowed unary op: {type(node.op).__name__}")
                walk(node.operand)
            elif isinstance(node, ast.BinOp):
                if not isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)):
                    raise ValueError(f"Disallowed binary op: {type(node.op).__name__}")
                if isinstance(node.op, ast.Pow):
                    if not (isinstance(node.right, ast.Constant) and isinstance(node.right.value, int) and 0 <= node.right.value <= 20):
                        gfp_ok = False
                walk(node.left)
                walk(node.right)
            elif isinstance(node, ast.Call):
                if not isinstance(node.func, ast.Name) or node.func.id not in cls.ALLOWED_FUNCS or node.keywords or len(node.args) != 1:
                    raise ValueError(f"Disallowed call: {ast.dump(node.func)}")
                gfp_ok = False
                walk(node.args[0])
            else:
                raise ValueError(f"Disallowed AST node: {type(node).__name__}")

        walk(tree)
        return tree, sorted(free_vars), gfp_ok

    @classmethod
    def _eval_mod_p(cls, node: ast.AST, env: Dict[str, int]) -> int:
        p = cls.PRIME_P
        if isinstance(node, ast.Expression):
            return cls._eval_mod_p(node.body, env)
        if isinstance(node, ast.Constant):
            return int(node.value) % p
        if isinstance(node, ast.Name):
            return env[node.id] % p
        if isinstance(node, ast.UnaryOp):
            v = cls._eval_mod_p(node.operand, env)
            return v if isinstance(node.op, ast.UAdd) else (-v) % p
        if isinstance(node, ast.BinOp):
            l = cls._eval_mod_p(node.left, env)
            r = cls._eval_mod_p(node.right, env)
            if isinstance(node.op, ast.Add):
                return (l + r) % p
            if isinstance(node.op, ast.Sub):
                return (l - r) % p
            if isinstance(node.op, ast.Mult):
                return (l * r) % p
            if isinstance(node.op, ast.Div):
                if r == 0:
                    raise ZeroDivisionError("GF(p) pole")
                return (l * pow(r, p - 2, p)) % p
            if isinstance(node.op, ast.Pow):
                return pow(l, int(node.right.value), p)
        raise ValueError("Unsupported GF(p) node")

    @classmethod
    def _eval_complex(cls, node: ast.AST, env: Dict[str, complex]) -> complex:
        if isinstance(node, ast.Expression):
            return cls._eval_complex(node.body, env)
        if isinstance(node, ast.Constant):
            return complex(node.value)
        if isinstance(node, ast.Name):
            if node.id in cls.ALLOWED_CONSTS:
                return complex(cls.ALLOWED_CONSTS[node.id])
            return env[node.id]
        if isinstance(node, ast.UnaryOp):
            v = cls._eval_complex(node.operand, env)
            return v if isinstance(node.op, ast.UAdd) else -v
        if isinstance(node, ast.BinOp):
            l = cls._eval_complex(node.left, env)
            r = cls._eval_complex(node.right, env)
            if isinstance(node.op, ast.Add):
                return l + r
            if isinstance(node.op, ast.Sub):
                return l - r
            if isinstance(node.op, ast.Mult):
                return l * r
            if isinstance(node.op, ast.Div):
                return l / r
            if isinstance(node.op, ast.Pow):
                return l ** r
        if isinstance(node, ast.Call):
            fn = cls.ALLOWED_FUNCS[node.func.id]
            return fn(cls._eval_complex(node.args[0], env))
        raise ValueError("Unsupported complex AST node")

    @classmethod
    def verify_equivalence(
        cls,
        expr_a: str,
        expr_b: str,
        n_samples: int = 24,
        seed: int = 20261226,
        domain: Optional[Dict[str, Tuple[float, float]]] = None,
        rel_tol: float = 1e-8,
        deriv_rel_tol: float = 1e-6,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        try:
            tree_a, vars_a, gfp_a = cls._parse_safe(expr_a)
            tree_b, vars_b, gfp_b = cls._parse_safe(expr_b)
        except Exception as exc:
            errors.append({
                "code": "WAVE62_ALGEBRAIC_EQUIV_FAIL",
                "subcode": "UNSAFE_OR_INVALID_EXPR",
                "message": f"AST parse/safety check failed: {exc}",
            })
            return {"passed": False, "computed": {}, "errors": errors, "warnings": warnings}

        all_vars = sorted(set(vars_a) | set(vars_b))
        rng = random.Random(seed)

        # Layer 1: Exact Schwartz-Zippel over GF(2^61 - 1) for pure polynomial/rational expressions
        if gfp_a and gfp_b:
            tested = 0
            for _ in range(n_samples * 2):
                if tested >= n_samples:
                    break
                env_p = {v: rng.randrange(1, cls.PRIME_P) for v in all_vars}
                try:
                    va = cls._eval_mod_p(tree_a, env_p)
                    vb = cls._eval_mod_p(tree_b, env_p)
                except ZeroDivisionError:
                    continue
                tested += 1
                if va != vb:
                    errors.append({
                        "code": "WAVE62_ALGEBRAIC_EQUIV_FAIL",
                        "subcode": "SCHWARTZ_ZIPPEL_GFP_MISMATCH",
                        "message": f"GF(p) mismatch at sample #{tested}: {va} != {vb} (mod 2^61-1).",
                    })
                    return {
                        "passed": False,
                        "computed": {"method": "GF_P_EXACT", "samples_tested": tested},
                        "errors": errors,
                        "warnings": warnings,
                    }
            if tested >= max(4, n_samples // 4):
                return {
                    "passed": True,
                    "computed": {"method": "GF_P_EXACT", "samples_tested": tested},
                    "errors": errors,
                    "warnings": warnings,
                }

        # Layer 2 & 3: Multi-point evaluation + condition-number guard + complex-step derivatives
        h_step = 1e-20
        good_pts = 0
        skipped_ill = 0
        max_rel_err = 0.0
        max_deriv_err = 0.0

        for _ in range(n_samples * 3):
            if good_pts >= n_samples:
                break
            env_c: Dict[str, complex] = {}
            for v in all_vars:
                lo, hi = (domain[v] if (domain and v in domain) else (0.37, 2.71))
                env_c[v] = complex(rng.uniform(lo, hi), 0.0)
            try:
                fa = cls._eval_complex(tree_a, env_c)
                fb = cls._eval_complex(tree_b, env_c)
                if not (math.isfinite(fa.real) and math.isfinite(fa.imag) and math.isfinite(fb.real) and math.isfinite(fb.imag)):
                    skipped_ill += 1
                    continue
            except Exception:
                skipped_ill += 1
                continue

            scale = max(abs(fa), abs(fb), 1e-12)
            # Estimate local condition number & complex-step partial derivatives on real outputs
            kappa = 1.0
            deriv_mismatch: Optional[str] = None
            if abs(fa.imag) < 1e-12 and abs(fb.imag) < 1e-12 and all_vars:
                for v in all_vars:
                    env_p = dict(env_c)
                    env_p[v] = complex(env_c[v].real, h_step)
                    try:
                        da = cls._eval_complex(tree_a, env_p).imag / h_step
                        db = cls._eval_complex(tree_b, env_p).imag / h_step
                    except Exception:
                        continue
                    if math.isfinite(da) and math.isfinite(db):
                        kappa = max(kappa, abs(da) * abs(env_c[v].real) / max(scale, 1.0))
                        d_err = abs(da - db) / max(abs(da), abs(db), 1e-9)
                        max_deriv_err = max(max_deriv_err, d_err)
                        if d_err > deriv_rel_tol and kappa < 1e6:
                            deriv_mismatch = f"d/d{v}: {da:.6g} vs {db:.6g} (rel_err={d_err:.2e})"
                            break

            if kappa > 1e6:
                skipped_ill += 1
                continue

            good_pts += 1
            val_err = abs(fa - fb) / scale
            max_rel_err = max(max_rel_err, val_err)
            eff_tol = max(1e-12, rel_tol * max(1.0, kappa))

            if val_err > eff_tol:
                errors.append({
                    "code": "WAVE62_ALGEBRAIC_EQUIV_FAIL",
                    "subcode": "NUMERIC_VALUE_MISMATCH",
                    "message": f"Value mismatch at sample #{good_pts}: {fa.real:.6g} vs {fb.real:.6g} (rel_err={val_err:.2e}).",
                })
                break
            if deriv_mismatch:
                errors.append({
                    "code": "WAVE62_ALGEBRAIC_EQUIV_FAIL",
                    "subcode": "COMPLEX_STEP_DERIV_MISMATCH",
                    "message": f"Complex-step derivative mismatch ({deriv_mismatch}).",
                })
                break

        if not errors and good_pts < max(4, n_samples // 4):
            errors.append({
                "code": "WAVE62_ALGEBRAIC_EQUIV_FAIL",
                "subcode": "INCONCLUSIVE_ILL_CONDITIONED",
                "message": f"Only {good_pts} well-conditioned samples evaluated (skipped={skipped_ill}).",
            })

        return {
            "passed": len(errors) == 0,
            "computed": {
                "method": "COMPLEX_STEP_NUMERIC",
                "samples_tested": good_pts,
                "skipped_ill_conditioned": skipped_ill,
                "max_rel_err": max_rel_err,
                "max_deriv_err": max_deriv_err,
            },
            "errors": errors,
            "warnings": warnings,
        }


# ---------------------------------------------------------------------------
# 4. Unified Wave 62 Guard Runner
# ---------------------------------------------------------------------------

def run_wave62_geotech_motor_schwartzzippel_guard(
    bearing_spec: Optional[Dict[str, Any]] = None,
    elf_seismic_spec: Optional[Dict[str, Any]] = None,
    motor_spec: Optional[Dict[str, Any]] = None,
    alg_equiv_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Wave 62 gate runner for APEX-HERMES v10.48."""
    blocking_errors: List[Dict[str, Any]] = []
    warnings: List[str] = []
    metrics: Dict[str, Any] = {}

    if bearing_spec:
        res = ShallowFoundationAndSeismicELFVerifier.verify_bearing_capacity(**bearing_spec)
        metrics["bearing_capacity"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if elf_seismic_spec:
        res = ShallowFoundationAndSeismicELFVerifier.verify_asce7_elf(**elf_seismic_spec)
        metrics["asce7_elf"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if motor_spec:
        res = InductionMotorSteinmetzVerifier.verify_motor_power_flow(**motor_spec)
        metrics["induction_motor"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if alg_equiv_spec:
        res = SchwartzZippelAlgebraicEquivVerifier.verify_equivalence(**alg_equiv_spec)
        metrics["algebraic_equiv"] = res["computed"]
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
    # 1. Vesic Bearing Capacity (GWT Case II + Eccentricity) — clean vs GWT/eccentricity traps
    r_bc_ok = ShallowFoundationAndSeismicELFVerifier.verify_bearing_capacity(
        B_m=2.40, L_m=3.60, Df_m=1.50, c_kPa=5.0, phi_deg=32.0,
        gamma_dry_kN_m3=17.50, gamma_sat_kN_m3=19.80, gwt_depth_from_surface_m=1.50,
        e_B_m=0.20, FS=3.0, method="vesic",
        claimed={"q_u_kPa": 1481.28, "q_all_gross_kPa": 493.76, "q_all_net_kPa": 485.01, "Q_all_gross_kN": 3555.07},
    )
    assert r_bc_ok["passed"], f"Clean bearing failed: {r_bc_ok}"

    r_bc_sab = ShallowFoundationAndSeismicELFVerifier.verify_bearing_capacity(
        B_m=2.40, L_m=3.60, Df_m=1.50, c_kPa=5.0, phi_deg=32.0,
        gamma_dry_kN_m3=17.50, gamma_sat_kN_m3=19.80, gwt_depth_from_surface_m=1.50,
        e_B_m=0.20, FS=3.0, method="vesic",
        claimed={"q_u_kPa": 1711.82, "Q_all_gross_kN": 4541.36},  # forgot gamma' & 2*e_B
    )
    assert not r_bc_sab["passed"] and len(r_bc_sab["errors"]) == 2

    # 2. ASCE 7-22 ELF Base Shear & Drift — clean vs Cs_max omission & unamplified drift traps
    stories = [
        {"level": 4, "w": 900.0, "h": 48.0, "h_sx": 144.0, "delta_xe": 0.34},
        {"level": 3, "w": 1200.0, "h": 36.0, "h_sx": 144.0, "delta_xe": 0.48},
        {"level": 2, "w": 1200.0, "h": 24.0, "h_sx": 144.0, "delta_xe": 0.56},
        {"level": 1, "w": 1200.0, "h": 12.0, "h_sx": 144.0, "delta_xe": 0.42},
    ]
    r_elf_ok = ShallowFoundationAndSeismicELFVerifier.verify_asce7_elf(
        S_DS=1.00, S_D1=0.60, R=8.0, I_e=1.0, C_d=5.5, T_s=1.00, T_L_s=8.0,
        stories=stories, S_1=0.55, drift_limit_ratio=0.020,
        claimed={"Cs": 0.0750, "V_base": 337.50, "k_exp": 1.25, "claimed_drift_pass": False},
    )
    assert r_elf_ok["passed"], f"Clean ELF failed: {r_elf_ok}"

    r_elf_sab = ShallowFoundationAndSeismicELFVerifier.verify_asce7_elf(
        S_DS=1.00, S_D1=0.60, R=8.0, I_e=1.0, C_d=5.5, T_s=1.00, T_L_s=8.0,
        stories=stories, S_1=0.55, drift_limit_ratio=0.020,
        claimed={"Cs": 0.1250, "V_base": 562.50, "claimed_drift_pass": True},  # skipped Cs_max & C_d
    )
    assert not r_elf_sab["passed"] and len(r_elf_sab["errors"]) == 3

    # 3. IEEE 112 3-Phase Induction Motor (460V, 60Hz, 4-pole, Y) — clean vs V_LL / R_th traps
    r_mot_ok = InductionMotorSteinmetzVerifier.verify_motor_power_flow(
        V_LL_V=460.0, f_Hz=60.0, poles=4,
        R1_ohm=0.641, X1_ohm=1.106, R2_ohm=0.332, X2_ohm=0.464, Xm_ohm=26.3,
        slip=0.022, P_rot_W=1100.0,
        claimed={
            "I1_A": 18.8919, "PF": 0.8321, "P_in_W": 12525.14, "P_ag_W": 11838.81,
            "P_conv_W": 11578.35, "P_out_W": 10478.35, "eta": 0.8366,
            "T_ind_Nm": 62.8068, "s_max": 0.2014, "T_max_Nm": 230.8017,
        },
    )
    assert r_mot_ok["passed"], f"Clean motor failed: {r_mot_ok}"

    r_mot_sab = InductionMotorSteinmetzVerifier.verify_motor_power_flow(
        V_LL_V=460.0, f_Hz=60.0, poles=4,
        R1_ohm=0.641, X1_ohm=1.106, R2_ohm=0.332, X2_ohm=0.464, Xm_ohm=26.3,
        slip=0.022, P_rot_W=1100.0,
        claimed={"P_in_W": 37575.41, "eta": 0.8574, "T_max_Nm": 335.65},  # 3x V_LL, dropped (1-s), dropped R_th
    )
    assert not r_mot_sab["passed"] and len(r_mot_sab["errors"]) == 3

    # 4. Schwartz-Zippel GF(p) + Complex-Step Algebraic Equivalence — clean vs sabotage & exploit block
    r_eq_gfp = SchwartzZippelAlgebraicEquivVerifier.verify_equivalence(
        "(x + y)**3 - (x - y)**3", "2*y*(3*x**2 + y**2)"
    )
    assert r_eq_gfp["passed"] and r_eq_gfp["computed"]["method"] == "GF_P_EXACT"

    r_eq_trig = SchwartzZippelAlgebraicEquivVerifier.verify_equivalence(
        "sin(2*x)", "2*sin(x)*cos(x)"
    )
    assert r_eq_trig["passed"] and r_eq_trig["computed"]["method"] == "COMPLEX_STEP_NUMERIC"

    r_eq_sab1 = SchwartzZippelAlgebraicEquivVerifier.verify_equivalence("2*pi*f*L", "2*f*L")  # dropped pi
    assert not r_eq_sab1["passed"]

    r_eq_sab2 = SchwartzZippelAlgebraicEquivVerifier.verify_equivalence("0.5*m*v**2", "0.5*m*v**3")  # wrong exponent
    assert not r_eq_sab2["passed"]

    r_eq_sec = SchwartzZippelAlgebraicEquivVerifier.verify_equivalence("__import__('os').system('id')", "1")
    assert not r_eq_sec["passed"] and r_eq_sec["errors"][0]["subcode"] == "UNSAFE_OR_INVALID_EXPR"

    print("WAVE 62 (v10.48) GEOTECH_SEISMIC + INDUCTION_MOTOR + SCHWARTZ_ZIPPEL SELFTEST PASSED")


if __name__ == "__main__":
    _run_selftests()
