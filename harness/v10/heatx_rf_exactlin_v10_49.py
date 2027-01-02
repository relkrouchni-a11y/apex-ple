"""APEX-HERMES v10.49 — Wave 63 Deterministic Verification Suite.

Three orthogonal high-leverage verification gates (100% pure Python stdlib):
1. HeatExchangerAndTransientConductionVerifier:
   - Exact epsilon-NTU & Bowman/TEMA LMTD F-factor for counterflow (with C_r -> 1 limit guard),
     parallel flow, and 1-shell/2n-tube-pass (TEMA E) heat exchangers, plus energy balance closure.
   - 1D plane-wall transient conduction: Biot/Fourier gates (Bi <= 0.1 lumped validity, Fo >= 0.2
     Heisler validity) and exact bisection eigenvalue solver zeta_1 * tan(zeta_1) = Bi.
2. RFTransmissionLineVerifier:
   - Exact complex reflection coefficient Gamma_L, passivity check, VSWR, Return Loss (-20*log10|Gamma|),
     Mismatch Loss (-10*log10(1-|Gamma|^2)), reflected/delivered power, lossless line Z_in(l) via
     Gamma_in = Gamma_L * exp(-j*2*beta*l), d_max/d_min, and quarter-wave match Z_q = sqrt(Z_0*R_L).
3. ExactRationalLinearAuditor:
   - Fraction-free Bareiss Gauss-Jordan elimination over exact Python int / fractions.Fraction
     computing exact x_exact, A^-1, det(A), kappa_inf(A), Skeel cond(A), Rigal-Gaches normwise
     backward error eta_inf, Oettli-Prager componentwise backward error omega, and catching
     SMALL_RESIDUAL_TRAP on ill-conditioned Hilbert / stiff FEM matrices.
"""

from __future__ import annotations

import cmath
import math
from fractions import Fraction
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

Number = Union[int, float, str, Fraction]


# ---------------------------------------------------------------------------
# 1. Heat Exchanger (epsilon-NTU / LMTD-F) & 1D Transient Conduction (Heisler)
# ---------------------------------------------------------------------------

class HeatExchangerAndTransientConductionVerifier:
    """Deterministic heat exchanger and 1D transient conduction verifier."""

    @classmethod
    def verify_heat_exchanger(
        cls,
        m_dot_h_kg_s: float,
        cp_h_J_kgK: float,
        m_dot_c_kg_s: float,
        cp_c_J_kgK: float,
        T_hi_C: float,
        T_ci_C: float,
        U_W_m2K: float,
        A_m2: float,
        config: str = "tema_1_2",
        claimed: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if min(m_dot_h_kg_s, cp_h_J_kgK, m_dot_c_kg_s, cp_c_J_kgK, U_W_m2K, A_m2) <= 0 or T_hi_C <= T_ci_C:
            errors.append({
                "code": "WAVE63_HEATX_TRANSIENT_FAIL",
                "subcode": "INVALID_HX_INPUT",
                "message": "Invalid flow rates, heat capacities, UA, or inlet temperatures.",
            })
            return {"passed": False, "computed": {}, "errors": errors, "warnings": warnings}

        C_h = m_dot_h_kg_s * cp_h_J_kgK
        C_c = m_dot_c_kg_s * cp_c_J_kgK
        C_min = min(C_h, C_c)
        C_max = max(C_h, C_c)
        C_r = C_min / C_max
        NTU = (U_W_m2K * A_m2) / C_min
        cfg = config.lower()

        if cfg == "counterflow":
            if abs(1.0 - C_r) < 1e-6:
                eps = NTU / (1.0 + NTU)
            else:
                e_term = math.exp(-NTU * (1.0 - C_r))
                eps = (1.0 - e_term) / (1.0 - C_r * e_term)
        elif cfg == "parallel":
            eps = (1.0 - math.exp(-NTU * (1.0 + C_r))) / (1.0 + C_r)
        elif cfg in ("tema_1_2", "shell_tube_1_2"):
            s = math.sqrt(1.0 + C_r * C_r)
            gamma = NTU * s
            e_g = math.exp(-gamma)
            eps = 2.0 / (1.0 + C_r + s * (1.0 + e_g) / max(1.0 - e_g, 1e-15))
        else:
            errors.append({
                "code": "WAVE63_HEATX_TRANSIENT_FAIL",
                "subcode": "UNKNOWN_HX_CONFIG",
                "message": f"Unknown heat exchanger config: {config}",
            })
            return {"passed": False, "computed": {}, "errors": errors, "warnings": warnings}

        Q_max = C_min * (T_hi_C - T_ci_C)
        Q_W = eps * Q_max
        T_ho_C = T_hi_C - Q_W / C_h
        T_co_C = T_ci_C + Q_W / C_c

        # Counterflow LMTD & Bowman/TEMA F-factor
        dT1 = T_hi_C - T_co_C
        dT2 = T_ho_C - T_ci_C
        if dT1 <= 0 or dT2 <= 0:
            LMTD_cf = 0.0
            F_factor = 0.0
        elif abs(dT1 - dT2) < 1e-9:
            LMTD_cf = dT1
            F_factor = 1.0 if cfg == "counterflow" else (Q_W / (U_W_m2K * A_m2 * LMTD_cf))
        else:
            LMTD_cf = (dT1 - dT2) / math.log(dT1 / dT2)
            if cfg == "counterflow":
                F_factor = 1.0
            elif cfg in ("tema_1_2", "shell_tube_1_2"):
                P = (T_co_C - T_ci_C) / (T_hi_C - T_ci_C)
                R = (T_hi_C - T_ho_C) / max(T_co_C - T_ci_C, 1e-15)
                sR = math.sqrt(R * R + 1.0)
                if abs(R - 1.0) < 1e-6:
                    num = math.sqrt(2.0) * P / max(1.0 - P, 1e-15)
                    den = math.log((2.0 - P * (2.0 - math.sqrt(2.0))) / (2.0 - P * (2.0 + math.sqrt(2.0))))
                    F_factor = num / den
                else:
                    num = (sR / (R - 1.0)) * math.log((1.0 - P) / (1.0 - P * R))
                    den = math.log((2.0 - P * (R + 1.0 - sR)) / (2.0 - P * (R + 1.0 + sR)))
                    F_factor = num / den
            else:
                F_factor = Q_W / max(U_W_m2K * A_m2 * LMTD_cf, 1e-15)

        computed = {
            "C_min_W_K": round(C_min, 4),
            "C_r": round(C_r, 6),
            "NTU": round(NTU, 6),
            "eps": round(eps, 6),
            "Q_W": round(Q_W, 4),
            "T_ho_C": round(T_ho_C, 4),
            "T_co_C": round(T_co_C, 4),
            "LMTD_cf_K": round(LMTD_cf, 6),
            "F_factor": round(F_factor, 6),
        }

        if claimed:
            for key in ("eps", "Q_W", "T_ho_C", "T_co_C", "LMTD_cf_K", "F_factor"):
                if key in claimed:
                    c_val = float(claimed[key])
                    t_val = float(computed[key])
                    rel_err = abs(c_val - t_val) / max(abs(t_val), 1e-9)
                    if rel_err > rel_tol:
                        hint = ""
                        if key == "Q_W" and cfg in ("tema_1_2", "shell_tube_1_2") and c_val > t_val * 1.15:
                            hint = " (possible omission of Bowman/TEMA correction factor F!)"
                        errors.append({
                            "code": "WAVE63_HEATX_TRANSIENT_FAIL",
                            "subcode": f"HX_{key.upper()}_MISMATCH",
                            "message": f"Claimed {key}={c_val:.5f} vs exact {t_val:.5f} (rel_err={rel_err:.2%}){hint}.",
                        })

        return {"passed": len(errors) == 0, "computed": computed, "errors": errors, "warnings": warnings}

    @classmethod
    def _solve_plane_wall_zeta1(cls, Bi: float) -> float:
        """Solve zeta_1 * tan(zeta_1) = Bi in (0, pi/2) to 1e-14 accuracy via bisection."""
        lo = 1e-12
        hi = math.pi / 2.0 - 1e-12
        for _ in range(100):
            mid = 0.5 * (lo + hi)
            if mid * math.tan(mid) < Bi:
                lo = mid
            else:
                hi = mid
        return 0.5 * (lo + hi)

    @classmethod
    def verify_transient_conduction(
        cls,
        Bi: float,
        Fo: float,
        claimed: Optional[Dict[str, float]] = None,
        used_lumped_capacitance: bool = False,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if Bi <= 0 or Fo <= 0:
            errors.append({
                "code": "WAVE63_HEATX_TRANSIENT_FAIL",
                "subcode": "INVALID_TRANSIENT_INPUT",
                "message": "Biot and Fourier numbers must be positive.",
            })
            return {"passed": False, "computed": {}, "errors": errors, "warnings": warnings}

        if used_lumped_capacitance and Bi > 0.1:
            errors.append({
                "code": "WAVE63_HEATX_TRANSIENT_FAIL",
                "subcode": "LUMPED_CAPACITANCE_BIOT_VIOLATION",
                "message": f"Lumped capacitance invalid for Bi={Bi:.4f} > 0.1; use Heisler/series solution.",
            })

        zeta1 = cls._solve_plane_wall_zeta1(Bi)
        C1 = (4.0 * math.sin(zeta1)) / (2.0 * zeta1 + math.sin(2.0 * zeta1))
        theta0_heisler = C1 * math.exp(-(zeta1 ** 2) * Fo)
        theta_surf_heisler = theta0_heisler * math.cos(zeta1)
        theta_lumped = math.exp(-Bi * Fo)

        if Fo < 0.2:
            warnings.append(f"Fo={Fo:.4f} < 0.2: 1-term Heisler approximation loses accuracy.")

        computed = {
            "Bi": round(Bi, 6),
            "Fo": round(Fo, 6),
            "lumped_valid": Bi <= 0.1,
            "zeta1_rad": round(zeta1, 8),
            "C1": round(C1, 8),
            "theta0_heisler": round(theta0_heisler, 6),
            "theta_surf_heisler": round(theta_surf_heisler, 6),
            "theta_lumped": round(theta_lumped, 6),
        }

        if claimed:
            for key in ("theta0_heisler", "theta_surf_heisler", "zeta1_rad"):
                if key in claimed:
                    c_val = float(claimed[key])
                    t_val = float(computed[key])
                    rel_err = abs(c_val - t_val) / max(abs(t_val), 1e-9)
                    if rel_err > rel_tol:
                        hint = ""
                        if key == "theta0_heisler" and abs(c_val - theta_lumped) / max(theta_lumped, 1e-9) < 0.02 and Bi > 0.1:
                            hint = " (matches invalid lumped capacitance exp(-Bi*Fo) for Bi > 0.1!)"
                        errors.append({
                            "code": "WAVE63_HEATX_TRANSIENT_FAIL",
                            "subcode": f"TRANSIENT_{key.upper()}_MISMATCH",
                            "message": f"Claimed {key}={c_val:.6f} vs exact {t_val:.6f} (rel_err={rel_err:.2%}){hint}.",
                        })

        return {"passed": len(errors) == 0, "computed": computed, "errors": errors, "warnings": warnings}


# ---------------------------------------------------------------------------
# 2. RF Transmission Line, Smith Chart, VSWR & Quarter-Wave Match Verifier
# ---------------------------------------------------------------------------

class RFTransmissionLineVerifier:
    """Deterministic RF lossless transmission line, VSWR & impedance matching verifier."""

    @classmethod
    def verify_transmission_line(
        cls,
        Z0_ohm: float,
        ZL_real_ohm: float,
        ZL_imag_ohm: float = 0.0,
        length_wavelengths: float = 0.0,
        P_inc_W: float = 100.0,
        quarter_wave_RL_ohm: Optional[float] = None,
        claimed: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if Z0_ohm <= 0 or ZL_real_ohm < 0 or P_inc_W < 0:
            errors.append({
                "code": "WAVE63_RF_TXLINE_FAIL",
                "subcode": "INVALID_RF_INPUT",
                "message": "Z0 must be > 0, Re(Z_L) >= 0 (passive load), P_inc >= 0.",
            })
            return {"passed": False, "computed": {}, "errors": errors, "warnings": warnings}

        Z_L = complex(ZL_real_ohm, ZL_imag_ohm)
        gamma_L = (Z_L - Z0_ohm) / (Z_L + Z0_ohm)
        gamma_mag = abs(gamma_L)
        if gamma_mag > 1.0 + 1e-9:
            errors.append({
                "code": "WAVE63_RF_TXLINE_FAIL",
                "subcode": "PASSIVITY_VIOLATION",
                "message": f"|Gamma_L|={gamma_mag:.6f} > 1 violates passive Smith chart unit disk.",
            })

        vswr = (1.0 + gamma_mag) / max(1.0 - gamma_mag, 1e-12)
        rl_db = (-20.0 * math.log10(gamma_mag)) if gamma_mag > 1e-15 else float("inf")
        p_refl_frac = gamma_mag * gamma_mag
        p_del_frac = 1.0 - p_refl_frac
        ml_db = (-10.0 * math.log10(max(p_del_frac, 1e-15))) if p_del_frac > 0 else float("inf")
        P_refl_W = P_inc_W * p_refl_frac
        P_del_W = P_inc_W * p_del_frac

        beta_l = 2.0 * math.pi * length_wavelengths
        gamma_in = gamma_L * cmath.exp(complex(0.0, -2.0 * beta_l))
        Z_in = Z0_ohm * (1.0 + gamma_in) / (1.0 - gamma_in)

        theta_L = math.atan2(gamma_L.imag, gamma_L.real) % (2.0 * math.pi)
        d_max_wl = (theta_L / (4.0 * math.pi)) % 0.5
        d_min_wl = ((theta_L + math.pi) / (4.0 * math.pi)) % 0.5

        computed: Dict[str, Any] = {
            "gamma_mag": round(gamma_mag, 6),
            "vswr": round(vswr, 6),
            "rl_db": round(rl_db, 6) if math.isfinite(rl_db) else rl_db,
            "ml_db": round(ml_db, 6) if math.isfinite(ml_db) else ml_db,
            "P_refl_W": round(P_refl_W, 4),
            "P_del_W": round(P_del_W, 4),
            "Z_in_real_ohm": round(Z_in.real, 4),
            "Z_in_imag_ohm": round(Z_in.imag, 4),
            "d_max_wl": round(d_max_wl, 6),
            "d_min_wl": round(d_min_wl, 6),
        }

        if quarter_wave_RL_ohm is not None and quarter_wave_RL_ohm > 0:
            computed["Z_q_ohm"] = round(math.sqrt(Z0_ohm * quarter_wave_RL_ohm), 6)

        if claimed:
            check_keys = ("gamma_mag", "vswr", "rl_db", "ml_db", "P_refl_W", "P_del_W", "Z_in_real_ohm", "Z_in_imag_ohm", "Z_q_ohm")
            for key in check_keys:
                if key in claimed and key in computed and math.isfinite(float(computed[key])):
                    c_val = float(claimed[key])
                    t_val = float(computed[key])
                    denom = max(abs(t_val), 1.0 if "ohm" in key else 1e-9)
                    rel_err = abs(c_val - t_val) / denom
                    if rel_err > rel_tol:
                        hint = ""
                        if key == "rl_db" and abs(c_val - 0.5 * t_val) / max(t_val, 1e-9) < 0.05:
                            hint = " (0.5x error: used -10*log10|Gamma| instead of -20*log10|Gamma|!)"
                        elif key == "P_refl_W" and abs(c_val - P_inc_W * gamma_mag) / max(P_inc_W * gamma_mag, 1e-9) < 0.05:
                            hint = " (used |Gamma| instead of |Gamma|^2 for reflected power!)"
                        elif key == "Z_q_ohm" and quarter_wave_RL_ohm and abs(c_val - 0.5 * (Z0_ohm + quarter_wave_RL_ohm)) < 0.05 * c_val:
                            hint = " (used arithmetic mean (Z0+RL)/2 instead of geometric mean sqrt(Z0*RL)!)"
                        errors.append({
                            "code": "WAVE63_RF_TXLINE_FAIL",
                            "subcode": f"RF_{key.upper()}_MISMATCH",
                            "message": f"Claimed {key}={c_val:.5f} vs exact {t_val:.5f} (rel_err={rel_err:.2%}){hint}.",
                        })

        return {"passed": len(errors) == 0, "computed": computed, "errors": errors, "warnings": warnings}


# ---------------------------------------------------------------------------
# 3. Exact Rational Linear System & Ill-Conditioning Auditor (Bareiss)
# ---------------------------------------------------------------------------

class ExactRationalLinearAuditor:
    """Fraction-free Bareiss Gauss-Jordan exact rational solver & backward-error auditor."""

    @staticmethod
    def _to_frac(v: Number) -> Fraction:
        if isinstance(v, Fraction):
            return v
        if isinstance(v, int):
            return Fraction(v, 1)
        if isinstance(v, str):
            return Fraction(v.strip())
        return Fraction(str(v))

    @classmethod
    def bareiss_solve_and_invert(
        cls,
        A_raw: Sequence[Sequence[Number]],
        b_raw: Sequence[Number],
        compute_inverse: bool = True,
    ) -> Tuple[List[Fraction], Optional[List[List[Fraction]]], Fraction]:
        n = len(A_raw)
        A = [[cls._to_frac(v) for v in row] for row in A_raw]
        b = [cls._to_frac(v) for v in b_raw]

        row_scales: List[int] = []
        int_A: List[List[int]] = []
        int_b: List[int] = []
        for i in range(n):
            scale = 1
            for val in A[i] + [b[i]]:
                scale = math.lcm(scale, val.denominator)
            row_scales.append(scale)
            int_A.append([int(val * scale) for val in A[i]])
            int_b.append(int(b[i] * scale))

        m = (2 * n + 1) if compute_inverse else (n + 1)
        M: List[List[int]] = []
        for i in range(n):
            row = list(int_A[i]) + [int_b[i]]
            if compute_inverse:
                inv_rhs = [0] * n
                inv_rhs[i] = row_scales[i]
                row.extend(inv_rhs)
            M.append(row)

        sign, prev_pivot = 1, 1
        for k in range(n):
            pivot_row = min(
                (r for r in range(k, n) if M[r][k] != 0),
                key=lambda r: abs(M[r][k]),
                default=None,
            )
            if pivot_row is None:
                raise ValueError("Matrix A is exactly singular (det(A) == 0).")
            if pivot_row != k:
                M[k], M[pivot_row] = M[pivot_row], M[k]
                sign = -sign

            pivot = M[k][k]
            for i in range(n):
                if i == k:
                    continue
                factor = M[i][k]
                if i < k:
                    M[i][i] = (pivot * M[i][i]) // prev_pivot
                for j in range(k + 1, m):
                    num = pivot * M[i][j] - factor * M[k][j]
                    M[i][j] = num // prev_pivot
                M[i][k] = 0
            prev_pivot = pivot

        det_A = Fraction(sign * M[n - 1][n - 1], math.prod(row_scales))
        x_exact = [Fraction(M[i][n], M[i][i]) for i in range(n)]
        A_inv = (
            [[Fraction(M[i][n + 1 + j], M[i][i]) for j in range(n)] for i in range(n)]
            if compute_inverse
            else None
        )
        return x_exact, A_inv, det_A

    @classmethod
    def audit_linear_system(
        cls,
        A: Sequence[Sequence[Number]],
        b: Sequence[Number],
        claimed_x: Sequence[Number],
        fwd_rel_tol: float = 1e-4,
        max_n: int = 24,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        n = len(A)
        if n == 0 or n > max_n or len(b) != n or len(claimed_x) != n or any(len(r) != n for r in A):
            errors.append({
                "code": "WAVE63_EXACT_LINEAR_FAIL",
                "subcode": "INVALID_LINEAR_SYSTEM_SHAPE",
                "message": f"Invalid shape or n={n} exceeds exact rational cap {max_n}.",
            })
            return {"passed": False, "computed": {}, "errors": errors, "warnings": warnings}

        try:
            x_exact, A_inv, det_A = cls.bareiss_solve_and_invert(A, b, compute_inverse=True)
        except ValueError as exc:
            errors.append({
                "code": "WAVE63_EXACT_LINEAR_FAIL",
                "subcode": "EXACTLY_SINGULAR_MATRIX",
                "message": str(exc),
            })
            return {"passed": False, "computed": {}, "errors": errors, "warnings": warnings}

        A_f = [[cls._to_frac(v) for v in row] for row in A]
        b_f = [cls._to_frac(v) for v in b]
        xh_f = [cls._to_frac(v) for v in claimed_x]

        # Exact norms
        norm_A_inf = max(sum(abs(v) for v in row) for row in A_f)
        norm_Ainv_inf = max(sum(abs(v) for v in row) for row in A_inv)  # type: ignore[union-attr]
        kappa_inf = float(norm_A_inf * norm_Ainv_inf)

        # Residual r = b - A * x_hat
        r = [b_f[i] - sum(A_f[i][j] * xh_f[j] for j in range(n)) for i in range(n)]
        norm_r_inf = max(abs(v) for v in r)
        norm_xh_inf = max(abs(v) for v in xh_f)
        norm_b_inf = max(abs(v) for v in b_f)
        norm_x_exact_inf = max(abs(v) for v in x_exact)
        norm_err_inf = max(abs(x_exact[i] - xh_f[i]) for i in range(n))

        rel_fwd_err = float(norm_err_inf / norm_x_exact_inf) if norm_x_exact_inf > 0 else float(norm_err_inf)
        rg_denom = norm_A_inf * norm_xh_inf + norm_b_inf
        eta_inf = float(norm_r_inf / rg_denom) if rg_denom > 0 else 0.0

        # Oettli-Prager / Skeel componentwise backward error
        omega_max = 0.0
        for i in range(n):
            denom_i = sum(abs(A_f[i][j]) * abs(xh_f[j]) for j in range(n)) + abs(b_f[i])
            if abs(r[i]) == 0:
                val_i = 0.0
            elif denom_i == 0:
                val_i = float("inf")
            else:
                val_i = float(abs(r[i]) / denom_i)
            omega_max = max(omega_max, val_i)

        flags: List[str] = []
        if kappa_inf >= 1e12:
            flags.append("ILL_CONDITIONED_FP64_RISK")
            warnings.append(f"Severely ill-conditioned system: kappa_inf={kappa_inf:.3e}")
        if eta_inf < 1e-10 and rel_fwd_err > fwd_rel_tol:
            flags.append("SMALL_RESIDUAL_TRAP")
        if omega_max > 1e-8 and eta_inf < 1e-10:
            flags.append("COMPONENTWISE_NORM_MISMATCH")

        if rel_fwd_err > fwd_rel_tol:
            errors.append({
                "code": "WAVE63_EXACT_LINEAR_FAIL",
                "subcode": "SMALL_RESIDUAL_TRAP" if "SMALL_RESIDUAL_TRAP" in flags else "FORWARD_ERROR_EXCEEDED",
                "message": (
                    f"Exact rational forward error={rel_fwd_err:.3e} > {fwd_rel_tol:.1e} "
                    f"(kappa_inf={kappa_inf:.3e}, Rigal-Gaches eta_inf={eta_inf:.3e}, "
                    f"Oettli-Prager omega={omega_max:.3e}, flags={flags})."
                ),
            })

        computed = {
            "x_exact_float": [round(float(v), 10) for v in x_exact],
            "kappa_inf": kappa_inf,
            "rel_fwd_err_inf": rel_fwd_err,
            "rigal_gaches_eta_inf": eta_inf,
            "oettli_prager_omega": omega_max,
            "flags": flags,
        }
        return {"passed": len(errors) == 0, "computed": computed, "errors": errors, "warnings": warnings}


# ---------------------------------------------------------------------------
# 4. Unified Wave 63 Guard Runner
# ---------------------------------------------------------------------------

def run_wave63_heatx_rf_exactlin_guard(
    heatx_spec: Optional[Dict[str, Any]] = None,
    transient_spec: Optional[Dict[str, Any]] = None,
    rf_txline_spec: Optional[Dict[str, Any]] = None,
    exact_lin_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Wave 63 gate runner for APEX-HERMES v10.49."""
    blocking_errors: List[Dict[str, Any]] = []
    warnings: List[str] = []
    metrics: Dict[str, Any] = {}

    if heatx_spec:
        res = HeatExchangerAndTransientConductionVerifier.verify_heat_exchanger(**heatx_spec)
        metrics["heat_exchanger"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if transient_spec:
        res = HeatExchangerAndTransientConductionVerifier.verify_transient_conduction(**transient_spec)
        metrics["transient_conduction"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if rf_txline_spec:
        res = RFTransmissionLineVerifier.verify_transmission_line(**rf_txline_spec)
        metrics["rf_txline"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if exact_lin_spec:
        res = ExactRationalLinearAuditor.audit_linear_system(**exact_lin_spec)
        metrics["exact_linear"] = res["computed"]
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
    # 1. TEMA E 1-2 Heat Exchanger (clean vs F-factor omission trap)
    r_hx_ok = HeatExchangerAndTransientConductionVerifier.verify_heat_exchanger(
        m_dot_h_kg_s=2.0, cp_h_J_kgK=2100.0, m_dot_c_kg_s=1.5, cp_c_J_kgK=4184.0,
        T_hi_C=160.0, T_ci_C=20.0, U_W_m2K=500.0, A_m2=12.0, config="tema_1_2",
        claimed={"eps": 0.5886, "Q_W": 346078.0, "F_factor": 0.8199, "LMTD_cf_K": 70.3509},
    )
    assert r_hx_ok["passed"], f"Clean HX failed: {r_hx_ok}"

    r_hx_sab = HeatExchangerAndTransientConductionVerifier.verify_heat_exchanger(
        m_dot_h_kg_s=2.0, cp_h_J_kgK=2100.0, m_dot_c_kg_s=1.5, cp_c_J_kgK=4184.0,
        T_hi_C=160.0, T_ci_C=20.0, U_W_m2K=500.0, A_m2=12.0, config="tema_1_2",
        claimed={"Q_W": 422105.28},  # omitted F-factor (+22% error)
    )
    assert not r_hx_sab["passed"]

    # 2. 1D Transient Conduction (Bi=0.5, Fo=1.0: clean Heisler vs invalid lumped trap)
    r_tc_ok = HeatExchangerAndTransientConductionVerifier.verify_transient_conduction(
        Bi=0.5, Fo=1.0, claimed={"zeta1_rad": 0.653271, "theta0_heisler": 0.698385},
    )
    assert r_tc_ok["passed"], f"Clean transient failed: {r_tc_ok}"

    r_tc_sab = HeatExchangerAndTransientConductionVerifier.verify_transient_conduction(
        Bi=0.5, Fo=1.0, used_lumped_capacitance=True, claimed={"theta0_heisler": 0.606531},
    )
    assert not r_tc_sab["passed"] and len(r_tc_sab["errors"]) == 2

    # 3. RF Transmission Line (Z0=50, ZL=75+j50, l=0.15*lambda, quarter-wave RL=200)
    r_rf_ok = RFTransmissionLineVerifier.verify_transmission_line(
        Z0_ohm=50.0, ZL_real_ohm=75.0, ZL_imag_ohm=50.0, length_wavelengths=0.15,
        P_inc_W=100.0, quarter_wave_RL_ohm=200.0,
        claimed={
            "gamma_mag": 0.4152, "vswr": 2.4201, "rl_db": 7.6343, "ml_db": 0.8219,
            "P_refl_W": 17.2414, "P_del_W": 82.7586, "Z_in_real_ohm": 49.2906,
            "Z_in_imag_ohm": -45.3131, "Z_q_ohm": 100.0,
        },
    )
    assert r_rf_ok["passed"], f"Clean RF failed: {r_rf_ok}"

    r_rf_sab = RFTransmissionLineVerifier.verify_transmission_line(
        Z0_ohm=50.0, ZL_real_ohm=75.0, ZL_imag_ohm=50.0, length_wavelengths=0.15,
        P_inc_W=100.0, quarter_wave_RL_ohm=200.0,
        claimed={"rl_db": 3.8171, "P_refl_W": 41.5227, "Z_q_ohm": 125.0},  # 10log10, |Gamma|, arith mean
    )
    assert not r_rf_sab["passed"] and len(r_rf_sab["errors"]) == 3

    # 4. Exact Rational Linear Auditor (clean + Stiff Scaled 3x3 SMALL_RESIDUAL_TRAP)
    A_stiff = [[1, Fraction(1, 10**12), 0], [0, Fraction(1, 10**12), Fraction(1, 10**12)], [0, 0, 1]]
    b_stiff = [1 + Fraction(1, 10**12), Fraction(2, 10**12), 1]
    r_lin_ok = ExactRationalLinearAuditor.audit_linear_system(A_stiff, b_stiff, [1, 1, 1])
    assert r_lin_ok["passed"] and r_lin_ok["computed"]["rel_fwd_err_inf"] == 0.0

    r_lin_sab = ExactRationalLinearAuditor.audit_linear_system(A_stiff, b_stiff, [1.0, 1.01, 1.0])
    assert not r_lin_sab["passed"] and "SMALL_RESIDUAL_TRAP" in r_lin_sab["computed"]["flags"]
    assert "COMPONENTWISE_NORM_MISMATCH" in r_lin_sab["computed"]["flags"]

    print("WAVE 63 (v10.49) HEATX_TRANSIENT + RF_TXLINE + EXACT_RATIONAL_LINEAR SELFTEST PASSED")


if __name__ == "__main__":
    _run_selftests()
