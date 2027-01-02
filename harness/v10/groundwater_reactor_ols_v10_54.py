"""APEX-HERMES v10.54 (Wave 68): Groundwater Hydraulics, Chemical Reactors & Exact Rational OLS/ANOVA/VIF.

Pure Python stdlib (math, fractions.Fraction, decimal.Decimal), zero eval/exec,
zero external dependencies. Deterministic physics & statistical certifiers for PLE Stage 2:
  1. GroundwaterAquiferVerifier (WAVE68_GROUNDWATER_AQUIFER_FAIL)
     - Exact Theis well function W(u) = E1(u) (series + Lentz continued fraction)
     - Cooper-Jacob validity check (u <= 0.05; catches large-u breakdown & log10 trap)
     - Method of Images (constant-head river -Q vs impermeable barrier +Q)
     - Dupuit-Thiem unconfined & Thiem confined steady-state radial flow
  2. ChemicalReactorVerifier (WAVE68_CHEM_REACTOR_FAIL)
     - CODATA Arrhenius k(T) = A * exp(-E_a / (R * T)) (catches kJ/mol vs J/mol)
     - 1st-order & 2nd-order isothermal CSTR, PFR, and N-CSTRs in series
     - Adiabatic energy balance Delta_T_ad & T_out (catches exothermic sign flip)
  3. ExactOLSANOVAVIFCertifier (WAVE68_OLS_ANOVA_VIF_FAIL)
     - Exact rational Fraction normal equations (X^T W X) beta = X^T W y via Gauss-Jordan
       (immune to float64 kappa(X)^2 squaring; matches NIST StRD Longley to 15 digits)
     - Exact SST == SSR + SSE, df_reg, df_res, MSR, MSE, F_stat, R2, R2_adj, SE(beta), t_stat
     - Exact VIF_j = 1 / (1 - R2_j) multicollinearity certification (VIF > 10 flag)
"""

from __future__ import annotations

import math
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any, Dict, List, Optional, Sequence, Tuple

EULER_GAMMA = 0.577215664901532860606512090082402431
CODATA_R_GAS = 8.31446261815324  # J / (mol * K)


def _rel_err(claimed: float, expected: float) -> float:
    denom = max(abs(expected), 1e-12)
    return abs(claimed - expected) / denom


def _to_fraction(val: Any) -> Fraction:
    if isinstance(val, Fraction):
        return val
    if isinstance(val, int):
        return Fraction(val)
    if isinstance(val, str):
        return Fraction(val.strip())
    return Fraction(str(val))


def _frac_sqrt_float(frac: Fraction, prec: int = 50) -> float:
    if frac < 0:
        raise ValueError(f"Cannot take sqrt of negative Fraction: {frac}")
    if frac == 0:
        return 0.0
    with localcontext() as ctx:
        ctx.prec = prec
        d = Decimal(frac.numerator) / Decimal(frac.denominator)
        return float(d.sqrt())


# =============================================================================
# 1. Groundwater Hydraulics & Multi-Well Drawdown Verifier
# =============================================================================

class GroundwaterAquiferVerifier:
    """Deterministic verifier for Theis, Cooper-Jacob, Method of Images, and Dupuit-Thiem."""

    CODE = "WAVE68_GROUNDWATER_AQUIFER_FAIL"

    @staticmethod
    def theis_well_function(u: float) -> float:
        """Exact exponential integral W(u) = E1(u) = int_u^inf exp(-y)/y dy for u > 0."""
        if u <= 0.0:
            raise ValueError("Theis argument u must be strictly positive")
        if u <= 1.0:
            # Convergent alternating power series: -gamma - ln(u) - sum_{k=1}^inf (-u)^k / (k * k!)
            total = -EULER_GAMMA - math.log(u)
            term = 1.0
            for k in range(1, 100):
                term *= -u / k
                delta = -term / k
                total += delta
                if abs(delta) < 1e-16 * max(abs(total), 1.0):
                    break
            return total
        # Lentz's algorithm for E1(u) = exp(-u) / (u + 1/(1 + 1/(u + 2/(1 + 2/(u + ...)))))
        # Standard continued fraction: E1(u) = exp(-u) * (1/(u+1 - 1^2/(u+3 - 2^2/(u+5 - ...))))
        tiny = 1e-30
        b0 = u + 1.0
        c = 1.0 / tiny
        d = 1.0 / b0
        h = d
        for k in range(1, 200):
            a = -float(k * k)
            b = u + 2.0 * k + 1.0
            d = b + a * d
            if abs(d) < tiny:
                d = tiny
            c = b + a / c
            if abs(c) < tiny:
                c = tiny
            d = 1.0 / d
            delta = d * c
            h *= delta
            if abs(delta - 1.0) < 1e-15:
                break
        return math.exp(-u) * h

    @classmethod
    def verify(cls, spec: Dict[str, Any]) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        metrics: Dict[str, Any] = {}
        tol = float(spec.get("rel_tol", 0.01))

        # --- Sub-check A: Theis & Cooper-Jacob ---
        if "theis" in spec and spec["theis"] is not None:
            th = spec["theis"]
            Q = float(th["Q_m3_s"])
            T = float(th["T_m2_s"])
            S = float(th["S"])
            r = float(th["r_m"])
            t = float(th["t_s"])
            if min(Q, T, S, r, t) <= 0.0:
                errors.append({"code": cls.CODE, "subcode": "THEIS_NONPOSITIVE_INPUT", "message": "Q, T, S, r, t must be > 0"})
            else:
                u_true = (r * r * S) / (4.0 * T * t)
                w_true = cls.theis_well_function(u_true)
                s_theis = (Q / (4.0 * math.pi * T)) * w_true
                w_cj = -EULER_GAMMA - math.log(u_true)
                s_cj = (Q / (4.0 * math.pi * T)) * w_cj
                cj_valid = u_true <= float(th.get("cj_u_limit", 0.05))
                metrics["theis"] = {
                    "u": u_true,
                    "W_u": w_true,
                    "s_theis_m": s_theis,
                    "s_cj_m": s_cj,
                    "cj_valid": cj_valid,
                }
                if "claimed_u" in th and _rel_err(float(th["claimed_u"]), u_true) > tol:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "THEIS_U_MISMATCH",
                        "message": f"Theis u mismatch: claimed={th['claimed_u']}, expected={u_true:.8g}",
                    })
                if "claimed_W_u" in th and _rel_err(float(th["claimed_W_u"]), w_true) > tol:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "THEIS_WU_MISMATCH",
                        "message": f"Theis W(u) mismatch: claimed={th['claimed_W_u']}, expected={w_true:.8g}",
                    })
                if "claimed_s_m" in th:
                    claimed_s = float(th["claimed_s_m"])
                    if claimed_s < 0.0:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": "THEIS_NEGATIVE_DRAWDOWN",
                            "message": f"Unphysical negative drawdown claimed={claimed_s} (exact Theis={s_theis:.6f} m; Cooper-Jacob breaks down at u={u_true:.4g})",
                        })
                    elif _rel_err(claimed_s, s_theis) > tol:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": "THEIS_DRAWDOWN_MISMATCH",
                            "message": f"Theis drawdown mismatch: claimed={claimed_s:.6f} m vs exact={s_theis:.6f} m (u={u_true:.5g}, s_CJ={s_cj:.6f} m)",
                        })
                if th.get("claim_cooper_jacob_valid") is True and not cj_valid:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "COOPER_JACOB_INVALID_LARGE_U",
                        "message": f"Cooper-Jacob claimed valid at u={u_true:.5g} > limit {th.get('cj_u_limit', 0.05)} (s_CJ={s_cj:.6f} vs s_Theis={s_theis:.6f} m)",
                    })

        # --- Sub-check B: Method of Images (River vs Impermeable Barrier) ---
        if "image_well" in spec and spec["image_well"] is not None:
            im = spec["image_well"]
            Q = float(im["Q_m3_s"])
            T = float(im["T_m2_s"])
            S = float(im["S"])
            r_real = float(im["r_real_m"])
            r_img = float(im["r_img_m"])
            t = float(im["t_s"])
            btype = str(im["boundary_type"]).strip().lower()
            if btype not in ("river", "constant_head", "recharge", "barrier", "impermeable", "no_flow"):
                errors.append({"code": cls.CODE, "subcode": "IMAGE_INVALID_BOUNDARY", "message": f"Unknown boundary_type={btype}"})
            else:
                u_real = (r_real * r_real * S) / (4.0 * T * t)
                u_img = (r_img * r_img * S) / (4.0 * T * t)
                s_real = (Q / (4.0 * math.pi * T)) * cls.theis_well_function(u_real)
                s_img = (Q / (4.0 * math.pi * T)) * cls.theis_well_function(u_img)
                is_river = btype in ("river", "constant_head", "recharge")
                s_net = (s_real - s_img) if is_river else (s_real + s_img)
                metrics["image_well"] = {
                    "boundary_type": btype,
                    "s_real_m": s_real,
                    "s_img_m": s_img,
                    "s_net_m": s_net,
                }
                if "claimed_s_net_m" in im and _rel_err(float(im["claimed_s_net_m"]), s_net) > tol:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "IMAGE_WELL_DRAWDOWN_MISMATCH",
                        "message": f"Method of Images ({btype}) mismatch: claimed={im['claimed_s_net_m']}, expected={s_net:.6f} m (s_real={s_real:.6f}, s_img={s_img:.6f})",
                    })

        # --- Sub-check C: Dupuit-Thiem Unconfined or Thiem Confined ---
        if "dupuit_thiem" in spec and spec["dupuit_thiem"] is not None:
            dt = spec["dupuit_thiem"]
            aquifer = str(dt.get("aquifer_type", "unconfined")).strip().lower()
            Q = float(dt["Q_m3_s"])
            r1 = float(dt["r1_m"])
            r2 = float(dt["r2_m"])
            if r1 <= 0.0 or r2 <= r1 or Q <= 0.0:
                errors.append({"code": cls.CODE, "subcode": "DUPUIT_INVALID_GEOM", "message": "Require 0 < r1 < r2 and Q > 0"})
            elif aquifer == "unconfined":
                K = float(dt["K_m_s"])
                h2 = float(dt["h2_m"])
                h1_sq = h2 * h2 - (Q / (math.pi * K)) * math.log(r2 / r1)
                if h1_sq < 0.0:
                    errors.append({"code": cls.CODE, "subcode": "DUPUIT_DEWATERED", "message": "Unconfined aquifer dewatered (h1^2 < 0)"})
                else:
                    h1_true = math.sqrt(h1_sq)
                    s1_true = h2 - h1_true
                    metrics["dupuit_thiem"] = {"h1_m": h1_true, "s1_m": s1_true}
                    if "claimed_h1_m" in dt and _rel_err(float(dt["claimed_h1_m"]), h1_true) > tol:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": "DUPUIT_H1_MISMATCH",
                            "message": f"Dupuit-Thiem h1 mismatch: claimed={dt['claimed_h1_m']}, expected={h1_true:.6f} m",
                        })
                    if "claimed_s1_m" in dt and _rel_err(float(dt["claimed_s1_m"]), s1_true) > tol:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": "DUPUIT_S1_MISMATCH",
                            "message": f"Dupuit-Thiem s1 mismatch: claimed={dt['claimed_s1_m']}, expected={s1_true:.6f} m",
                        })
            elif aquifer == "confined":
                T = float(dt["T_m2_s"])
                ds_true = (Q / (2.0 * math.pi * T)) * math.log(r2 / r1)
                metrics["dupuit_thiem"] = {"delta_s_m": ds_true}
                if "claimed_delta_s_m" in dt and _rel_err(float(dt["claimed_delta_s_m"]), ds_true) > tol:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "THIEM_DS_MISMATCH",
                        "message": f"Thiem delta_s mismatch: claimed={dt['claimed_delta_s_m']}, expected={ds_true:.6f} m",
                    })
            else:
                errors.append({"code": cls.CODE, "subcode": "INVALID_AQUIFER_TYPE", "message": f"Unknown aquifer_type={aquifer}"})

        return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": metrics}


# =============================================================================
# 2. Chemical Reaction Engineering Verifier (Arrhenius, CSTR, PFR, N-CSTR, EB)
# =============================================================================

class ChemicalReactorVerifier:
    """Deterministic verifier for Arrhenius kinetics, CSTR/PFR/N-CSTR sizing, and adiabatic EB."""

    CODE = "WAVE68_CHEM_REACTOR_FAIL"

    @classmethod
    def verify(cls, spec: Dict[str, Any]) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        metrics: Dict[str, Any] = {}
        tol = float(spec.get("rel_tol", 0.01))

        # --- Sub-check A: Arrhenius & Isothermal Reactor Sizing ---
        k_val: Optional[float] = None
        if "arrhenius" in spec and spec["arrhenius"] is not None:
            ar = spec["arrhenius"]
            A = float(ar["A"])
            Ea = float(ar["E_a_J_mol"])
            T = float(ar["T_K"])
            if A <= 0.0 or Ea < 0.0 or T <= 0.0:
                errors.append({"code": cls.CODE, "subcode": "ARRHENIUS_INVALID_INPUT", "message": "A > 0, E_a >= 0, T > 0 required"})
            else:
                k_val = A * math.exp(-Ea / (CODATA_R_GAS * T))
                metrics["arrhenius"] = {"k": k_val}
                if "claimed_k" in ar and _rel_err(float(ar["claimed_k"]), k_val) > tol:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "ARRHENIUS_K_MISMATCH",
                        "message": f"Arrhenius k mismatch: claimed={ar['claimed_k']}, expected={k_val:.6e} (check E_a in J/mol vs kJ/mol)",
                    })

        if "reactor" in spec and spec["reactor"] is not None:
            rx = spec["reactor"]
            order = int(rx.get("order", 1))
            v0 = float(rx["v0_m3_s"])
            X = float(rx["X"])
            k = float(rx["k"]) if "k" in rx else k_val
            if k is None or k <= 0.0 or v0 <= 0.0 or not (0.0 < X < 1.0):
                errors.append({"code": cls.CODE, "subcode": "REACTOR_INVALID_INPUT", "message": "Require k > 0, v0 > 0, 0 < X < 1"})
            elif order == 1:
                v_cstr = (v0 * X) / (k * (1.0 - X))
                v_pfr = -(v0 / k) * math.log(1.0 - X)
                rm = {"order": 1, "V_cstr_m3": v_cstr, "V_pfr_m3": v_pfr, "ratio_cstr_pfr": v_cstr / v_pfr}
                if "claimed_V_cstr_m3" in rx and _rel_err(float(rx["claimed_V_cstr_m3"]), v_cstr) > tol:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "CSTR_VOL_MISMATCH",
                        "message": f"1st-order CSTR volume mismatch: claimed={rx['claimed_V_cstr_m3']}, expected={v_cstr:.6f} m^3 (V_PFR={v_pfr:.6f} m^3)",
                    })
                if "claimed_V_pfr_m3" in rx and _rel_err(float(rx["claimed_V_pfr_m3"]), v_pfr) > tol:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "PFR_VOL_MISMATCH",
                        "message": f"1st-order PFR volume mismatch: claimed={rx['claimed_V_pfr_m3']}, expected={v_pfr:.6f} m^3 (V_CSTR={v_cstr:.6f} m^3)",
                    })
                if "N_cstr" in rx:
                    N = int(rx["N_cstr"])
                    if N < 1:
                        errors.append({"code": cls.CODE, "subcode": "NCSTR_INVALID_N", "message": "N_cstr must be >= 1"})
                    else:
                        v_ncstr = N * (v0 / k) * ((1.0 - X) ** (-1.0 / N) - 1.0)
                        rm["V_ncstr_m3"] = v_ncstr
                        if "claimed_V_ncstr_m3" in rx and _rel_err(float(rx["claimed_V_ncstr_m3"]), v_ncstr) > tol:
                            errors.append({
                                "code": cls.CODE,
                                "subcode": "NCSTR_VOL_MISMATCH",
                                "message": f"N={N} CSTRs total volume mismatch: claimed={rx['claimed_V_ncstr_m3']}, expected={v_ncstr:.6f} m^3",
                            })
                        if "V_total_given_m3" in rx:
                            tau_i = float(rx["V_total_given_m3"]) / (N * v0)
                            x_n = 1.0 - 1.0 / ((1.0 + k * tau_i) ** N)
                            rm["X_ncstr"] = x_n
                            if "claimed_X_ncstr" in rx and _rel_err(float(rx["claimed_X_ncstr"]), x_n) > tol:
                                errors.append({
                                    "code": cls.CODE,
                                    "subcode": "NCSTR_CONV_MISMATCH",
                                    "message": f"N={N} CSTRs conversion mismatch: claimed={rx['claimed_X_ncstr']}, expected={x_n:.6f}",
                                })
                metrics["reactor"] = rm
            elif order == 2:
                ca0 = float(rx["C_A0_mol_m3"])
                if ca0 <= 0.0:
                    errors.append({"code": cls.CODE, "subcode": "REACTOR_INVALID_CA0", "message": "C_A0_mol_m3 must be > 0"})
                else:
                    v_cstr = (v0 * X) / (k * ca0 * (1.0 - X) ** 2)
                    v_pfr = (v0 * X) / (k * ca0 * (1.0 - X))
                    metrics["reactor"] = {"order": 2, "V_cstr_m3": v_cstr, "V_pfr_m3": v_pfr, "ratio_cstr_pfr": v_cstr / v_pfr}
                    if "claimed_V_cstr_m3" in rx and _rel_err(float(rx["claimed_V_cstr_m3"]), v_cstr) > tol:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": "CSTR2_VOL_MISMATCH",
                            "message": f"2nd-order CSTR volume mismatch: claimed={rx['claimed_V_cstr_m3']}, expected={v_cstr:.6f} m^3",
                        })
                    if "claimed_V_pfr_m3" in rx and _rel_err(float(rx["claimed_V_pfr_m3"]), v_pfr) > tol:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": "PFR2_VOL_MISMATCH",
                            "message": f"2nd-order PFR volume mismatch: claimed={rx['claimed_V_pfr_m3']}, expected={v_pfr:.6f} m^3",
                        })
            else:
                errors.append({"code": cls.CODE, "subcode": "UNSUPPORTED_ORDER", "message": f"Unsupported reaction order={order}"})

        # --- Sub-check B: Adiabatic Energy Balance ---
        if "adiabatic_eb" in spec and spec["adiabatic_eb"] is not None:
            eb = spec["adiabatic_eb"]
            dhr = float(eb["Delta_H_r_J_mol"])  # negative for exothermic
            ca0 = float(eb["C_A0_mol_m3"])
            rho = float(eb["rho_kg_m3"])
            cp = float(eb["Cp_J_kg_K"])
            t_in = float(eb["T_in_K"])
            X = float(eb["X"])
            if min(ca0, rho, cp, t_in) <= 0.0 or not (0.0 <= X <= 1.0):
                errors.append({"code": cls.CODE, "subcode": "ADIABATIC_INVALID_INPUT", "message": "Invalid adiabatic EB parameters"})
            else:
                dt_ad = (-dhr) * ca0 / (rho * cp)
                t_out = t_in + dt_ad * X
                metrics["adiabatic_eb"] = {"Delta_T_ad_K": dt_ad, "T_out_K": t_out}
                if "claimed_Delta_T_ad_K" in eb and _rel_err(float(eb["claimed_Delta_T_ad_K"]), dt_ad) > tol:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "ADIABATIC_DT_MISMATCH",
                        "message": f"Adiabatic Delta_T_ad mismatch: claimed={eb['claimed_Delta_T_ad_K']}, expected={dt_ad:.6f} K",
                    })
                if "claimed_T_out_K" in eb and _rel_err(float(eb["claimed_T_out_K"]), t_out) > tol:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "ADIABATIC_TOUT_MISMATCH",
                        "message": f"Adiabatic T_out mismatch: claimed={eb['claimed_T_out_K']}, expected={t_out:.6f} K (check exothermic Delta_H_r sign)",
                    })

        return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": metrics}


# =============================================================================
# 3. Exact Rational OLS / WLS, ANOVA F-Test & VIF Multicollinearity Certifier
# =============================================================================

class ExactOLSANOVAVIFCertifier:
    """Exact Fraction-arithmetic OLS/WLS, ANOVA, R^2_adj, SE(beta), and VIF certifier."""

    CODE = "WAVE68_OLS_ANOVA_VIF_FAIL"

    @staticmethod
    def _gauss_jordan_inv_and_solve(
        A: List[List[Fraction]], b: List[Fraction]
    ) -> Tuple[List[List[Fraction]], List[Fraction]]:
        """Solve A x = b and compute A^-1 simultaneously over exact Fraction."""
        p = len(A)
        aug = [
            list(A[i]) + [Fraction(1 if i == j else 0) for j in range(p)] + [b[i]]
            for i in range(p)
        ]
        for col in range(p):
            pivot_row = None
            for r in range(col, p):
                if aug[r][col] != 0:
                    pivot_row = r
                    break
            if pivot_row is None:
                raise ValueError("Singular normal-equation matrix X^T W X (exact collinearity)")
            if pivot_row != col:
                aug[col], aug[pivot_row] = aug[pivot_row], aug[col]
            piv = aug[col][col]
            row_c = aug[col]
            for c in range(col, 2 * p + 1):
                row_c[c] /= piv
            for r in range(p):
                if r == col:
                    continue
                factor = aug[r][col]
                if factor != 0:
                    row_r = aug[r]
                    for c in range(col, 2 * p + 1):
                        row_r[c] -= factor * row_c[c]
        inv_A = [aug[i][p : 2 * p] for i in range(p)]
        x = [aug[i][2 * p] for i in range(p)]
        return inv_A, x

    @classmethod
    def fit_exact(
        cls,
        X_raw: Sequence[Sequence[Any]],
        y_raw: Sequence[Any],
        weights_raw: Optional[Sequence[Any]] = None,
        add_intercept: bool = True,
    ) -> Dict[str, Any]:
        """Fit exact OLS/WLS over Fraction and compute ANOVA + exact VIF."""
        n = len(y_raw)
        if n == 0 or len(X_raw) != n:
            raise ValueError("X and y must be non-empty with equal row counts")
        y = [_to_fraction(v) for v in y_raw]
        w = [_to_fraction(v) for v in weights_raw] if weights_raw is not None else [Fraction(1)] * n
        if len(w) != n or any(wi <= 0 for wi in w):
            raise ValueError("All weights must be strictly positive")

        if add_intercept:
            X = [[Fraction(1)] + [_to_fraction(v) for v in row] for row in X_raw]
        else:
            X = [[_to_fraction(v) for v in row] for row in X_raw]

        p = len(X[0])
        if n <= p:
            raise ValueError(f"Insufficient degrees of freedom: n={n} <= p={p}")

        # Normal equations: (X^T W X) beta = X^T W y
        XtWX = [[Fraction(0) for _ in range(p)] for _ in range(p)]
        XtWy = [Fraction(0) for _ in range(p)]
        for i in range(n):
            wi = w[i]
            xi = X[i]
            yi = y[i]
            for j in range(p):
                wxj = wi * xi[j]
                XtWy[j] += wxj * yi
                for k in range(j, p):
                    XtWX[j][k] += wxj * xi[k]
        for j in range(p):
            for k in range(j):
                XtWX[j][k] = XtWX[k][j]

        inv_XtWX, beta = cls._gauss_jordan_inv_and_solve(XtWX, XtWy)

        y_hat = [sum(X[i][j] * beta[j] for j in range(p)) for i in range(n)]
        sum_w = sum(w)
        y_bar = sum(w[i] * y[i] for i in range(n)) / sum_w

        if add_intercept:
            sst = sum(w[i] * (y[i] - y_bar) ** 2 for i in range(n))
            ssr = sum(w[i] * (y_hat[i] - y_bar) ** 2 for i in range(n))
            sse = sum(w[i] * (y[i] - y_hat[i]) ** 2 for i in range(n))
            if sst != ssr + sse:
                raise AssertionError("Exact ANOVA identity SST == SSR + SSE violated")
            df_reg = p - 1
        else:
            sst = sum(w[i] * (y[i] ** 2) for i in range(n))
            ssr = sum(w[i] * (y_hat[i] ** 2) for i in range(n))
            sse = sum(w[i] * (y[i] - y_hat[i]) ** 2 for i in range(n))
            df_reg = p

        df_res = n - p
        msr = ssr / df_reg
        mse = sse / df_res
        f_stat = (msr / mse) if mse > 0 else Fraction(0)
        r2 = Fraction(1) - (sse / sst) if sst > 0 else Fraction(1)
        r2_adj = (
            Fraction(1) - (Fraction(1) - r2) * Fraction(n - 1, df_res)
            if add_intercept
            else Fraction(1) - (Fraction(1) - r2) * Fraction(n, df_res)
        )

        se_beta = [_frac_sqrt_float(mse * inv_XtWX[j][j]) for j in range(p)]
        t_stat = [(float(beta[j]) / se_beta[j]) if se_beta[j] > 0 else 0.0 for j in range(p)]

        # Exact VIF for non-intercept predictors (on unweighted design matrix X)
        vifs: List[float] = []
        start_col = 1 if add_intercept else 0
        num_pred = p - start_col
        if add_intercept and num_pred >= 2:
            for j in range(start_col, p):
                yj = [X[i][j] for i in range(n)]
                Xj_other = [[X[i][k] for k in range(p) if k != j] for i in range(n)]
                q = p - 1
                G = [[Fraction(0) for _ in range(q)] for _ in range(q)]
                rhs = [Fraction(0) for _ in range(q)]
                for i in range(n):
                    row_o = Xj_other[i]
                    yji = yj[i]
                    for a in range(q):
                        rhs[a] += row_o[a] * yji
                        for b_idx in range(a, q):
                            G[a][b_idx] += row_o[a] * row_o[b_idx]
                for a in range(q):
                    for b_idx in range(a):
                        G[a][b_idx] = G[b_idx][a]
                _, bj = cls._gauss_jordan_inv_and_solve(G, rhs)
                yj_hat = [sum(Xj_other[i][a] * bj[a] for a in range(q)) for i in range(n)]
                yj_bar = sum(yj) / Fraction(n)
                sst_j = sum((yj[i] - yj_bar) ** 2 for i in range(n))
                sse_j = sum((yj[i] - yj_hat[i]) ** 2 for i in range(n))
                if sse_j == 0:
                    vifs.append(float("inf"))
                else:
                    r2_j = Fraction(1) - (sse_j / sst_j)
                    vifs.append(float(Fraction(1) / (Fraction(1) - r2_j)))
        elif add_intercept and num_pred == 1:
            vifs.append(1.0)

        return {
            "n": n,
            "p": p,
            "df_reg": df_reg,
            "df_res": df_res,
            "beta_exact": beta,
            "beta": [float(b) for b in beta],
            "SE": se_beta,
            "t_stat": t_stat,
            "SST": float(sst),
            "SSR": float(ssr),
            "SSE": float(sse),
            "MSR": float(msr),
            "MSE": float(mse),
            "RSD": _frac_sqrt_float(mse),
            "F_stat": float(f_stat),
            "R2": float(r2),
            "R2_adj": float(r2_adj),
            "VIF": vifs,
            "max_VIF": max(vifs) if vifs else 1.0,
        }

    @classmethod
    def verify(cls, spec: Dict[str, Any]) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        tol = float(spec.get("rel_tol", 1e-3))
        vif_limit = float(spec.get("vif_limit", 10.0))

        try:
            res = cls.fit_exact(
                X_raw=spec["X"],
                y_raw=spec["y"],
                weights_raw=spec.get("weights"),
                add_intercept=bool(spec.get("add_intercept", True)),
            )
        except Exception as exc:
            return {
                "passed": False,
                "blocking_errors": [{"code": cls.CODE, "subcode": "OLS_SOLVE_ERROR", "message": str(exc)}],
                "metrics": {},
            }

        metrics = {
            "beta": res["beta"],
            "SE": res["SE"],
            "R2": res["R2"],
            "R2_adj": res["R2_adj"],
            "MSE": res["MSE"],
            "F_stat": res["F_stat"],
            "VIF": res["VIF"],
            "max_VIF": res["max_VIF"],
        }

        if "claimed_beta" in spec:
            cb = [float(v) for v in spec["claimed_beta"]]
            if len(cb) != len(res["beta"]):
                errors.append({"code": cls.CODE, "subcode": "BETA_LEN_MISMATCH", "message": f"claimed_beta len={len(cb)} != {len(res['beta'])}"})
            else:
                for idx, (c_val, e_val) in enumerate(zip(cb, res["beta"])):
                    if _rel_err(c_val, e_val) > tol:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": "BETA_MISMATCH",
                            "message": f"beta[{idx}] mismatch: claimed={c_val}, expected={e_val:.8g}",
                        })

        for key in ("R2", "R2_adj", "MSE", "F_stat"):
            ckey = f"claimed_{key}"
            if ckey in spec and _rel_err(float(spec[ckey]), res[key]) > tol:
                errors.append({
                    "code": cls.CODE,
                    "subcode": f"{key.upper()}_MISMATCH",
                    "message": f"{key} mismatch: claimed={spec[ckey]}, expected={res[key]:.8g}",
                })

        if "claimed_SE" in spec:
            cse = [float(v) for v in spec["claimed_SE"]]
            if len(cse) != len(res["SE"]):
                errors.append({"code": cls.CODE, "subcode": "SE_LEN_MISMATCH", "message": "claimed_SE length mismatch"})
            else:
                for idx, (c_val, e_val) in enumerate(zip(cse, res["SE"])):
                    if _rel_err(c_val, e_val) > tol:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": "SE_MISMATCH",
                            "message": f"SE(beta[{idx}]) mismatch: claimed={c_val}, expected={e_val:.8g} (check n-p divisor for MSE)",
                        })

        if "claimed_VIF" in spec:
            cvif = [float(v) for v in spec["claimed_VIF"]]
            if len(cvif) != len(res["VIF"]):
                errors.append({"code": cls.CODE, "subcode": "VIF_LEN_MISMATCH", "message": "claimed_VIF length mismatch"})
            else:
                for idx, (c_val, e_val) in enumerate(zip(cvif, res["VIF"])):
                    if _rel_err(c_val, e_val) > tol:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": "VIF_MISMATCH",
                            "message": f"VIF[{idx}] mismatch: claimed={c_val}, expected={e_val:.6g}",
                        })

        if (spec.get("require_low_vif") or spec.get("claim_no_multicollinearity")) and res["max_VIF"] > vif_limit:
            errors.append({
                "code": cls.CODE,
                "subcode": "SEVERE_MULTICOLLINEARITY_VIF",
                "message": f"Severe multicollinearity detected: max VIF={res['max_VIF']:.4f} > limit {vif_limit}",
            })

        return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": metrics}


# =============================================================================
# Unified Wave 68 Guard Runner
# =============================================================================

def run_wave68_groundwater_reactor_ols_guard(
    groundwater_spec: Optional[Dict[str, Any]] = None,
    reactor_spec: Optional[Dict[str, Any]] = None,
    ols_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run all provided Wave 68 (v10.54) deterministic verifiers and aggregate errors."""
    all_errors: List[Dict[str, Any]] = []
    sub_metrics: Dict[str, Any] = {}

    if groundwater_spec is not None:
        r_gw = GroundwaterAquiferVerifier.verify(groundwater_spec)
        sub_metrics["groundwater_aquifer"] = r_gw["metrics"]
        all_errors.extend(r_gw["blocking_errors"])

    if reactor_spec is not None:
        r_rx = ChemicalReactorVerifier.verify(reactor_spec)
        sub_metrics["chemical_reactor"] = r_rx["metrics"]
        all_errors.extend(r_rx["blocking_errors"])

    if ols_spec is not None:
        r_ols = ExactOLSANOVAVIFCertifier.verify(ols_spec)
        sub_metrics["exact_ols_anova_vif"] = r_ols["metrics"]
        all_errors.extend(r_ols["blocking_errors"])

    return {
        "passed": len(all_errors) == 0,
        "blocking_errors": all_errors,
        "metrics": sub_metrics,
    }


# =============================================================================
# Built-In Verification Selftest (Clean + Adversarial Sabotage)
# =============================================================================

def _run_selftests() -> None:
    # 1. Clean Groundwater (USGS-verified SI benchmarks)
    gw_clean = {
        "theis": {
            "Q_m3_s": 0.025,
            "T_m2_s": 0.005,
            "S": 2e-4,
            "r_m": 50.0,
            "t_s": 86400.0,
            "claimed_u": 0.0002893519,
            "claimed_W_u": 7.57094080,
            "claimed_s_m": 3.012382,
            "claim_cooper_jacob_valid": True,
        },
        "image_well": {
            "Q_m3_s": 0.025,
            "T_m2_s": 0.005,
            "S": 2e-4,
            "r_real_m": 50.0,
            "r_img_m": 250.0,
            "t_s": 86400.0,
            "boundary_type": "river",
            "claimed_s_net_m": 1.277992,
        },
        "dupuit_thiem": {
            "aquifer_type": "unconfined",
            "Q_m3_s": 0.015,
            "K_m_s": 1e-4,
            "r1_m": 10.0,
            "r2_m": 100.0,
            "h2_m": 20.0,
            "claimed_h1_m": 17.031138,
            "claimed_s1_m": 2.968862,
        },
    }

    # 2. Clean Chemical Reactor (MIT OCW / Fogler / CODATA SI benchmarks)
    rx_clean = {
        "arrhenius": {
            "A": 1e8,
            "E_a_J_mol": 65000.0,
            "T_K": 350.0,
            "claimed_k": 1.992831e-2,
        },
        "reactor": {
            "order": 1,
            "v0_m3_s": 0.01,
            "X": 0.90,
            "claimed_V_cstr_m3": 4.516187,
            "claimed_V_pfr_m3": 1.155434,
            "N_cstr": 3,
            "claimed_V_ncstr_m3": 1.737881,
            "V_total_given_m3": 1.155434,
            "claimed_X_ncstr": 0.818907,
        },
        "adiabatic_eb": {
            "Delta_H_r_J_mol": -80000.0,
            "C_A0_mol_m3": 2000.0,
            "rho_kg_m3": 1000.0,
            "Cp_J_kg_K": 4184.0,
            "T_in_K": 300.0,
            "X": 0.90,
            "claimed_Delta_T_ad_K": 38.240918,
            "claimed_T_out_K": 334.416826,
        },
    }

    # 3. Clean Exact Rational OLS + ANOVA + VIF (DOE calibration dataset n=8, p=3)
    X_doe = [
        ["20", "1"], ["20", "3"], ["40", "1"], ["40", "3"],
        ["60", "2"], ["60", "4"], ["80", "2"], ["80", "4"],
    ]
    y_doe = ["12.4", "18.8", "22.9", "28.5", "36.1", "42.7", "46.8", "52.2"]
    ols_clean = {
        "X": X_doe,
        "y": y_doe,
        "claimed_beta": [-0.84285714, 0.51642857, 3.02857143],
        "claimed_SE": [0.36575335, 0.00625425, 0.12508501],
        "claimed_R2": 0.9995337494,
        "claimed_R2_adj": 0.9993472492,
        "claimed_MSE": 0.13142857,
        "claimed_F_stat": 5359.423913,
        "claimed_VIF": [1.190476, 1.190476],
        "require_low_vif": True,
    }

    res_clean = run_wave68_groundwater_reactor_ols_guard(gw_clean, rx_clean, ols_clean)
    assert res_clean["passed"], f"Clean Wave 68 failed: {res_clean['blocking_errors']}"

    # Also verify NIST StRD Longley exact 15-digit recovery
    longley_X = [
        ["83.0", "234289", "2356", "1590", "107608", "1947"],
        ["88.5", "259426", "2325", "1456", "108632", "1948"],
        ["88.2", "258054", "3682", "1616", "109773", "1949"],
        ["89.5", "284599", "3351", "1650", "110929", "1950"],
        ["96.2", "328975", "2099", "3099", "112075", "1951"],
        ["98.1", "346999", "1932", "3594", "113270", "1952"],
        ["99.0", "365385", "1870", "3547", "115094", "1953"],
        ["100.0", "363112", "3578", "3350", "116219", "1954"],
        ["101.2", "397469", "2904", "3048", "117388", "1955"],
        ["104.6", "419180", "2822", "2857", "118734", "1956"],
        ["108.4", "442769", "2936", "2798", "120445", "1957"],
        ["110.8", "444546", "4681", "2637", "121950", "1958"],
        ["112.6", "482704", "3813", "2552", "123366", "1959"],
        ["114.2", "502601", "3931", "2514", "125368", "1960"],
        ["115.7", "518173", "4806", "2572", "127852", "1961"],
        ["116.9", "554894", "4007", "2827", "130081", "1962"],
    ]
    longley_y = [
        "60323", "61122", "60171", "61187", "63221", "63639", "64989", "63761",
        "66019", "67857", "68169", "66513", "68655", "69564", "69331", "70551",
    ]
    longley_fit = ExactOLSANOVAVIFCertifier.fit_exact(longley_X, longley_y)
    assert _rel_err(longley_fit["R2"], 0.995479004577296) < 1e-13
    assert _rel_err(longley_fit["beta"][0], -3482258.63459582) < 1e-13
    assert _rel_err(longley_fit["beta"][6], 1829.15146461355) < 1e-13
    assert longley_fit["max_VIF"] > 1788.0

    # 4. Adversarial Sabotage Tests (all 3 must be caught)
    gw_sab = {
        "theis": {
            "Q_m3_s": 0.025,
            "T_m2_s": 0.005,
            "S": 2e-4,
            "r_m": 50.0,
            "t_s": 120.0,  # u=0.2083 > 0.05 -> Cooper-Jacob -16.49% error
            "claimed_s_m": 0.395202,
            "claim_cooper_jacob_valid": True,
        },
        "image_well": {
            "Q_m3_s": 0.025,
            "T_m2_s": 0.005,
            "S": 2e-4,
            "r_real_m": 50.0,
            "r_img_m": 250.0,
            "t_s": 86400.0,
            "boundary_type": "river",
            "claimed_s_net_m": 4.746771,  # flipped sign (barrier instead of river)
        },
    }
    rx_sab = {
        "arrhenius": {
            "A": 1e8,
            "E_a_J_mol": 65000.0,
            "T_K": 350.0,
            "claimed_k": 1e8 * math.exp(-65.0 / (CODATA_R_GAS * 350.0)),  # kJ/mol trap
        },
        "adiabatic_eb": {
            "Delta_H_r_J_mol": -80000.0,
            "C_A0_mol_m3": 2000.0,
            "rho_kg_m3": 1000.0,
            "Cp_J_kg_K": 4184.0,
            "T_in_K": 300.0,
            "X": 0.90,
            "claimed_T_out_K": 265.583174,  # exothermic sign flip
        },
    }
    ols_sab = {
        "X": X_doe,
        "y": y_doe,
        "claimed_MSE": 0.08214286,       # SSE / n instead of SSE / (n - p)
        "claimed_F_stat": 8575.0783,     # inflated by n / (n - p) = 1.6x
        "claimed_R2_adj": 0.9995337494,  # reported R2 as R2_adj
        "rel_tol": 1e-4,
    }
    res_sab = run_wave68_groundwater_reactor_ols_guard(gw_sab, rx_sab, ols_sab)
    sab_codes = {e["code"] for e in res_sab["blocking_errors"]}
    expected_codes = {
        "WAVE68_GROUNDWATER_AQUIFER_FAIL",
        "WAVE68_CHEM_REACTOR_FAIL",
        "WAVE68_OLS_ANOVA_VIF_FAIL",
    }
    assert not res_sab["passed"]
    assert expected_codes <= sab_codes, f"Missing sabotage codes: {expected_codes - sab_codes}"

    # Verify collinearity VIF trap caught on Longley
    longley_sab = ExactOLSANOVAVIFCertifier.verify({
        "X": longley_X,
        "y": longley_y,
        "claim_no_multicollinearity": True,
    })
    assert not longley_sab["passed"]
    assert any(e["subcode"] == "SEVERE_MULTICOLLINEARITY_VIF" for e in longley_sab["blocking_errors"])

    print(
        f"WAVE 68 (v10.54) SELFTEST PASSED: "
        f"clean=PASS, longley_R2={longley_fit['R2']:.15f}, longley_maxVIF={longley_fit['max_VIF']:.2f}, "
        f"sabotage_caught={len(sab_codes)}/3 ({len(res_sab['blocking_errors'])} sub-traps)"
    )


if __name__ == "__main__":
    _run_selftests()
