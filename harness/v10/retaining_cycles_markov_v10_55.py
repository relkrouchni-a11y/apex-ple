"""APEX-HERMES v10.55 (Wave 69): Retaining Wall Stability, Brayton/Rankine Power Cycles & Exact Markov/Erlang-C.

Pure Python stdlib (math, fractions.Fraction), zero eval/exec, zero external dependencies.
Deterministic physics & stochastic certifiers for PLE Stage 2:
  1. RetainingWallStabilityVerifier (WAVE69_RETAINING_WALL_FAIL)
     - Rankine & full Coulomb active/passive earth pressure coefficients K_a, K_p
     - Layered dry + buoyant (gamma' = gamma_sat - gamma_w) soil, surcharge q, and hydrostatic P_w
     - Stability factors FS_OT, FS_SL, eccentricity e, middle-third check, trapezoidal vs triangular bearing
  2. PowerCycleThermoVerifier (WAVE69_POWER_CYCLE_FAIL)
     - Air-Standard Brayton cycle with isentropic eta_c, eta_t, regenerator feasibility guard (T4 > T2), Carnot ceiling
     - Rankine steam cycle with eta_p, eta_t, First-Law closure w_net == q_in - q_out, BWR, Carnot ceiling
  3. ExactMarkovErlangCertifier (WAVE69_MARKOV_ERLANG_FAIL)
     - Exact rational Absorbing Markov Chain N = (I - Q)^-1, t = N*1, B = N*R (exact Fraction)
     - Exact rational Erlang-C (M/M/c) queueing: stability rho < 1, P0, Pw, Lq, Wq, W, L (Little's Law)
"""

from __future__ import annotations

import math
from fractions import Fraction
from typing import Any, Dict, List, Optional, Sequence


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


# =============================================================================
# 1. Retaining Wall Lateral Earth Pressure & Stability Verifier
# =============================================================================

class RetainingWallStabilityVerifier:
    """Deterministic verifier for Rankine/Coulomb earth pressure & retaining wall stability."""

    CODE = "WAVE69_RETAINING_WALL_FAIL"

    @staticmethod
    def rankine_ka_kp(phi_deg: float) -> tuple[float, float]:
        phi = math.radians(phi_deg)
        ka = math.tan(math.radians(45.0) - 0.5 * phi) ** 2
        kp = math.tan(math.radians(45.0) + 0.5 * phi) ** 2
        return ka, kp

    @staticmethod
    def coulomb_ka_kp(phi_deg: float, delta_deg: float = 0.0, beta_deg: float = 0.0, alpha_deg: float = 90.0) -> tuple[float, float]:
        phi = math.radians(phi_deg)
        delta = math.radians(delta_deg)
        beta = math.radians(beta_deg)
        alpha = math.radians(alpha_deg)
        if beta > phi:
            raise ValueError("Backfill slope beta cannot exceed soil friction angle phi'")

        num_a = math.sin(alpha + phi) ** 2
        rad_a = math.sqrt((math.sin(phi + delta) * math.sin(phi - beta)) / (math.sin(alpha - delta) * math.sin(alpha + beta)))
        ka = num_a / ((math.sin(alpha) ** 2) * math.sin(alpha - delta) * ((1.0 + rad_a) ** 2))

        num_p = math.sin(alpha - phi) ** 2
        rad_p = math.sqrt((math.sin(phi + delta) * math.sin(phi + beta)) / (math.sin(alpha + delta) * math.sin(alpha + beta)))
        if rad_p >= 1.0:
            kp = float("inf")
        else:
            kp = num_p / ((math.sin(alpha) ** 2) * math.sin(alpha + delta) * ((1.0 - rad_p) ** 2))
        return ka, kp

    @classmethod
    def verify(cls, spec: Dict[str, Any]) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        metrics: Dict[str, Any] = {}
        tol = float(spec.get("rel_tol", 0.01))

        method = str(spec.get("method", "rankine")).strip().lower()
        H = float(spec["H_m"])
        phi_deg = float(spec["phi_deg"])
        gamma_dry = float(spec["gamma_kN_m3"])
        gamma_sat = float(spec.get("gamma_sat_kN_m3", gamma_dry))
        gamma_w = float(spec.get("gamma_w_kN_m3", 9.81))
        H_w = float(spec.get("H_w_m", 0.0))
        q_surcharge = float(spec.get("q_kPa", 0.0))

        if H <= 0.0 or H_w < 0.0 or H_w > H or not (0.0 < phi_deg < 90.0):
            return {
                "passed": False,
                "blocking_errors": [{"code": cls.CODE, "subcode": "INVALID_GEOM_OR_PHI", "message": "Invalid H, H_w, or phi_deg"}],
                "metrics": {},
            }

        delta_deg = float(spec.get("delta_deg", 0.0))
        beta_deg = float(spec.get("beta_deg", 0.0))
        alpha_deg = float(spec.get("alpha_deg", 90.0))

        if method == "rankine":
            ka, kp = cls.rankine_ka_kp(phi_deg)
            theta_rad = 0.0
        elif method == "coulomb":
            ka, kp = cls.coulomb_ka_kp(phi_deg, delta_deg, beta_deg, alpha_deg)
            theta_rad = math.radians((90.0 - alpha_deg) + delta_deg)
        else:
            return {
                "passed": False,
                "blocking_errors": [{"code": cls.CODE, "subcode": "UNKNOWN_METHOD", "message": f"Unknown method={method}"}],
                "metrics": {},
            }

        h1 = H - H_w
        h2 = H_w
        gamma_eff = gamma_sat - gamma_w if H_w > 0.0 else gamma_dry

        f_q = ka * q_surcharge * H
        f_dry_tri = 0.5 * ka * gamma_dry * (h1 ** 2)
        f_dry_rect = ka * (gamma_dry * h1) * h2
        f_sub_tri = 0.5 * ka * gamma_eff * (h2 ** 2)
        p_soil = f_q + f_dry_tri + f_dry_rect + f_sub_tri

        m_soil_total = (
            f_q * (0.5 * H)
            + f_dry_tri * (h2 + h1 / 3.0)
            + f_dry_rect * (0.5 * h2)
            + f_sub_tri * (h2 / 3.0)
        )
        y_soil = (m_soil_total / p_soil) if p_soil > 0.0 else 0.0

        p_soil_h = p_soil * math.cos(theta_rad)
        p_soil_v = p_soil * math.sin(theta_rad)

        p_w = 0.5 * gamma_w * (H_w ** 2)
        y_w = H_w / 3.0

        p_h = p_soil_h + p_w
        m_o = p_soil_h * y_soil + p_w * y_w
        y_bar = (m_o / p_h) if p_h > 0.0 else 0.0

        metrics.update({
            "method": method,
            "K_a": ka,
            "K_p": kp,
            "gamma_eff_kN_m3": gamma_eff,
            "P_soil_H_kN_m": p_soil_h,
            "P_soil_V_kN_m": p_soil_v,
            "P_w_kN_m": p_w,
            "P_H_kN_m": p_h,
            "M_O_kNm_m": m_o,
            "y_bar_m": y_bar,
        })

        for key, val in [
            ("claimed_K_a", ka),
            ("claimed_K_p", kp),
            ("claimed_P_H_kN_m", p_h),
            ("claimed_M_O_kNm_m", m_o),
            ("claimed_y_bar_m", y_bar),
        ]:
            if key in spec and _rel_err(float(spec[key]), val) > tol:
                errors.append({
                    "code": cls.CODE,
                    "subcode": f"{key.upper()}_MISMATCH",
                    "message": f"{key} mismatch: claimed={spec[key]}, expected={val:.6f}",
                })

        # Optional wall stability & bearing pressure verification
        if "B_m" in spec and "sum_V_wall_kN_m" in spec and "sum_M_R_wall_kNm_m" in spec:
            B = float(spec["B_m"])
            sum_v_wall = float(spec["sum_V_wall_kN_m"])
            sum_mr_wall = float(spec["sum_M_R_wall_kNm_m"])
            delta_b_deg = float(spec.get("delta_b_deg", (2.0 / 3.0) * phi_deg))
            c_b = float(spec.get("c_b_kPa", 0.0))
            p_p = float(spec.get("P_p_kN_m", 0.0))

            # Include vertical soil thrust component acting at heel (x = B) if present
            sum_v = sum_v_wall + p_soil_v
            sum_mr = sum_mr_wall + p_soil_v * B

            fs_ot = (sum_mr / m_o) if m_o > 0.0 else float("inf")
            fs_sl = (sum_v * math.tan(math.radians(delta_b_deg)) + c_b * B + p_p) / p_h if p_h > 0.0 else float("inf")
            x_bar = (sum_mr - m_o) / sum_v
            ecc = 0.5 * B - x_bar
            abs_e = abs(ecc)
            in_middle_third = abs_e <= (B / 6.0 + 1e-12)

            if abs_e >= 0.5 * B:
                bearing_regime = "UNSTABLE_OUTSIDE_BASE"
                q_max, q_min = float("inf"), 0.0
            elif in_middle_third:
                bearing_regime = "TRAPEZOIDAL"
                q_max = (sum_v / B) * (1.0 + 6.0 * abs_e / B)
                q_min = (sum_v / B) * (1.0 - 6.0 * abs_e / B)
            else:
                bearing_regime = "TRIANGULAR"
                q_max = (2.0 * sum_v) / (3.0 * (0.5 * B - abs_e))
                q_min = 0.0

            metrics.update({
                "FS_OT": fs_ot,
                "FS_SL": fs_sl,
                "x_bar_m": x_bar,
                "e_m": ecc,
                "in_middle_third": in_middle_third,
                "bearing_regime": bearing_regime,
                "q_max_kPa": q_max,
                "q_min_kPa": q_min,
            })

            for key, val in [
                ("claimed_FS_OT", fs_ot),
                ("claimed_FS_SL", fs_sl),
                ("claimed_e_m", ecc),
                ("claimed_q_max_kPa", q_max),
                ("claimed_q_min_kPa", q_min),
            ]:
                if key in spec:
                    c_val = float(spec[key])
                    if key == "claimed_q_min_kPa" and c_val < -1e-6:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": "UNPHYSICAL_SOIL_TENSION",
                            "message": f"Claimed negative heel bearing q_min={c_val} kPa (soil cannot carry tension; use triangular distribution when |e| > B/6)",
                        })
                    elif math.isfinite(val) and _rel_err(c_val, val) > tol:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": f"{key.upper()}_MISMATCH",
                            "message": f"{key} mismatch: claimed={c_val}, expected={val:.6f} (regime={bearing_regime})",
                        })

            if spec.get("require_middle_third") and not in_middle_third:
                errors.append({
                    "code": cls.CODE,
                    "subcode": "ECCENTRICITY_EXCEEDS_MIDDLE_THIRD",
                    "message": f"|e|={abs_e:.4f} m > B/6={B/6.0:.4f} m",
                })

        return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": metrics}


# =============================================================================
# 2. Brayton & Rankine Thermodynamic Power Cycles Verifier
# =============================================================================

class PowerCycleThermoVerifier:
    """Deterministic verifier for Air-Standard Brayton & Rankine steam power cycles."""

    CODE = "WAVE69_POWER_CYCLE_FAIL"

    @classmethod
    def verify(cls, spec: Dict[str, Any]) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        metrics: Dict[str, Any] = {}
        tol = float(spec.get("rel_tol", 0.01))

        # --- Sub-check A: Air-Standard Brayton Cycle ---
        if "brayton" in spec and spec["brayton"] is not None:
            br = spec["brayton"]
            T1 = float(br["T1_K"])
            T3 = float(br["T3_K"])
            rp = float(br["r_p"])
            gamma = float(br.get("gamma", 1.4))
            cp = float(br.get("cp_kJ_kgK", 1.005))
            eta_c = float(br.get("eta_c", 1.0))
            eta_t = float(br.get("eta_t", 1.0))
            eps_reg = float(br.get("eps_reg", 0.0))

            if T1 <= 0.0 or T3 <= T1 or rp <= 1.0 or gamma <= 1.0 or not (0.0 < eta_c <= 1.0) or not (0.0 < eta_t <= 1.0) or not (0.0 <= eps_reg <= 1.0):
                errors.append({"code": cls.CODE, "subcode": "BRAYTON_INVALID_INPUT", "message": "Invalid Brayton cycle parameters"})
            else:
                k_exp = (gamma - 1.0) / gamma
                T2s = T1 * (rp ** k_exp)
                T2 = T1 + (T2s - T1) / eta_c
                T4s = T3 * (rp ** (-k_exp))
                T4 = T3 - eta_t * (T3 - T4s)
                regen_feasible = T4 > T2

                if eps_reg > 0.0 and not regen_feasible:
                    if br.get("claim_regen_applied", True):
                        errors.append({
                            "code": cls.CODE,
                            "subcode": "BRAYTON_REGEN_INFEASIBLE",
                            "message": f"Regeneration infeasible: T4={T4:.2f} K <= T2={T2:.2f} K (would cool combustor inlet)",
                        })
                    T5 = T2
                    T6 = T4
                else:
                    T5 = T2 + eps_reg * (T4 - T2)
                    T6 = T4 - eps_reg * (T4 - T2)

                w_c = cp * (T2 - T1)
                w_t = cp * (T3 - T4)
                w_net = w_t - w_c
                q_in = cp * (T3 - T5)
                q_out = cp * (T6 - T1)
                bwr = w_c / w_t if w_t > 0.0 else float("inf")
                eta_th = w_net / q_in if q_in > 0.0 else 0.0
                eta_carnot = 1.0 - T1 / T3

                metrics["brayton"] = {
                    "T2s_K": T2s,
                    "T2_K": T2,
                    "T4s_K": T4s,
                    "T4_K": T4,
                    "T5_K": T5,
                    "regen_feasible": regen_feasible,
                    "w_c_kJ_kg": w_c,
                    "w_t_kJ_kg": w_t,
                    "w_net_kJ_kg": w_net,
                    "q_in_kJ_kg": q_in,
                    "q_out_kJ_kg": q_out,
                    "BWR": bwr,
                    "eta_th": eta_th,
                    "eta_carnot": eta_carnot,
                }

                if "claimed_eta_th" in br and float(br["claimed_eta_th"]) >= eta_carnot:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "CARNOT_BOUND_VIOLATION",
                        "message": f"Claimed Brayton eta_th={br['claimed_eta_th']} >= Carnot limit {eta_carnot:.6f}",
                    })

                if "claimed_T2_K" in br and float(br["claimed_T2_K"]) < T2s - 1e-6:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "COMPRESSOR_SECOND_LAW_VIOLATION",
                        "message": f"Claimed T2={br['claimed_T2_K']} K < isentropic T2s={T2s:.4f} K (eta_c inverted into numerator)",
                    })

                for key, val in [
                    ("claimed_T2s_K", T2s),
                    ("claimed_T2_K", T2),
                    ("claimed_T4_K", T4),
                    ("claimed_T5_K", T5),
                    ("claimed_w_net_kJ_kg", w_net),
                    ("claimed_BWR", bwr),
                    ("claimed_eta_th", eta_th),
                ]:
                    if key in br and _rel_err(float(br[key]), val) > tol:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": f"BRAYTON_{key.upper()}_MISMATCH",
                            "message": f"Brayton {key} mismatch: claimed={br[key]}, expected={val:.6f}",
                        })

        # --- Sub-check B: Rankine Steam Cycle ---
        if "rankine" in spec and spec["rankine"] is not None:
            rk = spec["rankine"]
            h1 = float(rk["h1_kJ_kg"])
            h3 = float(rk["h3_kJ_kg"])
            h4s = float(rk["h4s_kJ_kg"])
            eta_p = float(rk.get("eta_p", 1.0))
            eta_t = float(rk.get("eta_t", 1.0))
            if "h2s_kJ_kg" in rk:
                w_ps = float(rk["h2s_kJ_kg"]) - h1
            else:
                v1 = float(rk["v1_m3_kg"])
                dp_kPa = float(rk["P_boiler_kPa"]) - float(rk["P_cond_kPa"])
                w_ps = v1 * dp_kPa

            if w_ps <= 0.0 or h3 <= h4s or not (0.0 < eta_p <= 1.0) or not (0.0 < eta_t <= 1.0):
                errors.append({"code": cls.CODE, "subcode": "RANKINE_INVALID_INPUT", "message": "Invalid Rankine cycle parameters"})
            else:
                w_p = w_ps / eta_p
                h2 = h1 + w_p
                w_t = eta_t * (h3 - h4s)
                h4 = h3 - w_t
                w_net = w_t - w_p
                q_in = h3 - h2
                q_out = h4 - h1
                first_law_res = abs(w_net - (q_in - q_out))
                bwr = w_p / w_t
                eta_th = w_net / q_in

                rk_m: Dict[str, Any] = {
                    "w_p_kJ_kg": w_p,
                    "h2_kJ_kg": h2,
                    "w_t_kJ_kg": w_t,
                    "h4_kJ_kg": h4,
                    "w_net_kJ_kg": w_net,
                    "q_in_kJ_kg": q_in,
                    "q_out_kJ_kg": q_out,
                    "first_law_residual": first_law_res,
                    "BWR": bwr,
                    "eta_th": eta_th,
                }

                if "T_min_K" in rk and "T_max_K" in rk:
                    eta_carnot = 1.0 - float(rk["T_min_K"]) / float(rk["T_max_K"])
                    rk_m["eta_carnot"] = eta_carnot
                    if "claimed_eta_th" in rk and float(rk["claimed_eta_th"]) >= eta_carnot:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": "RANKINE_CARNOT_VIOLATION",
                            "message": f"Claimed Rankine eta_th={rk['claimed_eta_th']} >= Carnot limit {eta_carnot:.6f}",
                        })

                metrics["rankine"] = rk_m

                for key, val in [
                    ("claimed_w_p_kJ_kg", w_p),
                    ("claimed_w_t_kJ_kg", w_t),
                    ("claimed_w_net_kJ_kg", w_net),
                    ("claimed_q_in_kJ_kg", q_in),
                    ("claimed_BWR", bwr),
                    ("claimed_eta_th", eta_th),
                ]:
                    if key in rk and _rel_err(float(rk[key]), val) > tol:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": f"RANKINE_{key.upper()}_MISMATCH",
                            "message": f"Rankine {key} mismatch: claimed={rk[key]}, expected={val:.6f}",
                        })

        return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": metrics}


# =============================================================================
# 3. Exact Rational Absorbing Markov Chain & Erlang-C (M/M/c) Certifier
# =============================================================================

class ExactMarkovErlangCertifier:
    """Exact Fraction-arithmetic certifier for Absorbing Markov Chains & Erlang-C queues."""

    CODE = "WAVE69_MARKOV_ERLANG_FAIL"

    @staticmethod
    def _mat_inv_fraction(A: List[List[Fraction]]) -> List[List[Fraction]]:
        n = len(A)
        aug = [list(A[i]) + [Fraction(1 if i == j else 0) for j in range(n)] for i in range(n)]
        for col in range(n):
            piv_row = None
            for r in range(col, n):
                if aug[r][col] != 0:
                    piv_row = r
                    break
            if piv_row is None:
                raise ValueError("Matrix (I - Q) is singular (non-absorbing transient class)")
            if piv_row != col:
                aug[col], aug[piv_row] = aug[piv_row], aug[col]
            piv = aug[col][col]
            row_c = aug[col]
            for c in range(col, 2 * n):
                row_c[c] /= piv
            for r in range(n):
                if r == col:
                    continue
                fac = aug[r][col]
                if fac != 0:
                    row_r = aug[r]
                    for c in range(col, 2 * n):
                        row_r[c] -= fac * row_c[c]
        return [aug[i][n:] for i in range(n)]

    @classmethod
    def solve_absorbing_markov(cls, P_raw: Sequence[Sequence[Any]]) -> Dict[str, Any]:
        n = len(P_raw)
        if n == 0 or any(len(row) != n for row in P_raw):
            raise ValueError("Transition matrix P must be non-empty square")
        P = [[_to_fraction(v) for v in row] for row in P_raw]
        for i, row in enumerate(P):
            if any(v < 0 for v in row):
                raise ValueError(f"Negative transition probability in row {i}")
            rsum = sum(row)
            if rsum != Fraction(1):
                raise ValueError(f"Row {i} does not sum to 1 (got {rsum})")

        absorbing = [i for i in range(n) if P[i][i] == Fraction(1)]
        transient = [i for i in range(n) if i not in absorbing]
        if not absorbing or not transient:
            raise ValueError("Absorbing chain requires at least one transient and one absorbing state")

        nt = len(transient)
        na = len(absorbing)
        Q = [[P[i][j] for j in transient] for i in transient]
        R = [[P[i][j] for j in absorbing] for i in transient]
        I_minus_Q = [
            [(Fraction(1) if i == j else Fraction(0)) - Q[i][j] for j in range(nt)]
            for i in range(nt)
        ]
        N = cls._mat_inv_fraction(I_minus_Q)
        t_steps = [sum(N[i]) for i in range(nt)]
        B = [
            [sum(N[i][k] * R[k][j] for k in range(nt)) for j in range(na)]
            for i in range(nt)
        ]
        for i in range(nt):
            if sum(B[i]) != Fraction(1):
                raise AssertionError(f"Absorption probability row {i} sum != 1")

        return {
            "transient_states": transient,
            "absorbing_states": absorbing,
            "N_exact": N,
            "t_exact": t_steps,
            "t_float": [float(v) for v in t_steps],
            "B_exact": B,
            "B_float": [[float(v) for v in row] for row in B],
        }

    @staticmethod
    def solve_erlang_c(lam_raw: Any, mu_raw: Any, c: int) -> Dict[str, Any]:
        if not isinstance(c, int) or c < 1:
            raise ValueError("Server count c must be an integer >= 1")
        lam = _to_fraction(lam_raw)
        mu = _to_fraction(mu_raw)
        if lam < 0 or mu <= 0:
            raise ValueError("Require lambda >= 0 and mu > 0")
        a = lam / mu
        rho = lam / (Fraction(c) * mu)
        if rho >= Fraction(1):
            raise ValueError(f"Unstable M/M/{c} queue: rho={rho} >= 1 (no finite steady state)")

        s_part = sum((a ** k) / Fraction(math.factorial(k)) for k in range(c))
        tail = (a ** c) / (Fraction(math.factorial(c)) * (Fraction(1) - rho))
        p0 = Fraction(1) / (s_part + tail)
        pw = tail * p0
        lq = pw * rho / (Fraction(1) - rho)
        wq = (lq / lam) if lam > 0 else Fraction(0)
        w = wq + Fraction(1) / mu
        L = lam * w
        if L != lq + a:
            raise AssertionError("Little's Law exact identity L == Lq + a violated")

        return {
            "a": float(a),
            "rho": float(rho),
            "P0_exact": p0,
            "P0": float(p0),
            "Pw_exact": pw,
            "Pw": float(pw),
            "Lq_exact": lq,
            "Lq": float(lq),
            "Wq_exact": wq,
            "Wq": float(wq),
            "W_exact": w,
            "W": float(w),
            "L_exact": L,
            "L": float(L),
        }

    @classmethod
    def verify(cls, spec: Dict[str, Any]) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        metrics: Dict[str, Any] = {}
        tol = float(spec.get("rel_tol", 1e-3))

        # --- Sub-check A: Absorbing Markov Chain ---
        if "markov" in spec and spec["markov"] is not None:
            mk = spec["markov"]
            try:
                res_m = cls.solve_absorbing_markov(mk["P"])
                metrics["markov"] = {"t": res_m["t_float"], "B": res_m["B_float"]}
                if "claimed_t" in mk:
                    ct = [float(v) for v in mk["claimed_t"]]
                    if len(ct) != len(res_m["t_float"]):
                        errors.append({"code": cls.CODE, "subcode": "MARKOV_T_LEN_MISMATCH", "message": "claimed_t length mismatch"})
                    else:
                        for idx, (c_val, e_val) in enumerate(zip(ct, res_m["t_float"])):
                            if _rel_err(c_val, e_val) > tol:
                                errors.append({
                                    "code": cls.CODE,
                                    "subcode": "MARKOV_T_MISMATCH",
                                    "message": f"Expected steps t[{idx}] mismatch: claimed={c_val}, expected={e_val:.6f}",
                                })
                if "claimed_B" in mk:
                    cb = [[float(v) for v in row] for row in mk["claimed_B"]]
                    if len(cb) != len(res_m["B_float"]):
                        errors.append({"code": cls.CODE, "subcode": "MARKOV_B_LEN_MISMATCH", "message": "claimed_B row count mismatch"})
                    else:
                        for i, (crow, erow) in enumerate(zip(cb, res_m["B_float"])):
                            for j, (c_val, e_val) in enumerate(zip(crow, erow)):
                                if _rel_err(c_val, e_val) > tol:
                                    errors.append({
                                        "code": cls.CODE,
                                        "subcode": "MARKOV_B_MISMATCH",
                                        "message": f"Absorption B[{i}][{j}] mismatch: claimed={c_val}, expected={e_val:.6f}",
                                    })
            except Exception as exc:
                errors.append({"code": cls.CODE, "subcode": "MARKOV_INVALID_OR_SINGULAR", "message": str(exc)})

        # --- Sub-check B: Erlang-C (M/M/c) Queue ---
        if "erlang_c" in spec and spec["erlang_c"] is not None:
            eq = spec["erlang_c"]
            try:
                res_q = cls.solve_erlang_c(eq["lambda"], eq["mu"], int(eq["c"]))
                metrics["erlang_c"] = {k: res_q[k] for k in ("a", "rho", "P0", "Pw", "Lq", "Wq", "W", "L")}
                for key in ("P0", "Pw", "Lq", "Wq", "W", "L"):
                    ckey = f"claimed_{key}"
                    if ckey in eq and _rel_err(float(eq[ckey]), res_q[key]) > tol:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": f"ERLANG_{key.upper()}_MISMATCH",
                            "message": f"Erlang-C {key} mismatch: claimed={eq[ckey]}, expected={res_q[key]:.6f}",
                        })
            except Exception as exc:
                errors.append({"code": cls.CODE, "subcode": "ERLANG_UNSTABLE_OR_INVALID", "message": str(exc)})

        return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": metrics}


# =============================================================================
# Unified Wave 69 Guard Runner
# =============================================================================

def run_wave69_retaining_cycles_markov_guard(
    retaining_spec: Optional[Dict[str, Any]] = None,
    cycle_spec: Optional[Dict[str, Any]] = None,
    markov_erlang_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run all provided Wave 69 (v10.55) deterministic verifiers and aggregate errors."""
    all_errors: List[Dict[str, Any]] = []
    sub_metrics: Dict[str, Any] = {}

    if retaining_spec is not None:
        r_rw = RetainingWallStabilityVerifier.verify(retaining_spec)
        sub_metrics["retaining_wall"] = r_rw["metrics"]
        all_errors.extend(r_rw["blocking_errors"])

    if cycle_spec is not None:
        r_cy = PowerCycleThermoVerifier.verify(cycle_spec)
        sub_metrics["power_cycle"] = r_cy["metrics"]
        all_errors.extend(r_cy["blocking_errors"])

    if markov_erlang_spec is not None:
        r_me = ExactMarkovErlangCertifier.verify(markov_erlang_spec)
        sub_metrics["markov_erlang"] = r_me["metrics"]
        all_errors.extend(r_me["blocking_errors"])

    return {
        "passed": len(all_errors) == 0,
        "blocking_errors": all_errors,
        "metrics": sub_metrics,
    }


# =============================================================================
# Built-In Verification Selftest (Clean + Adversarial Sabotage)
# =============================================================================

def _run_selftests() -> None:
    # 1. Clean Retaining Wall (USACE / FHWA SI benchmark)
    rw_clean = {
        "method": "rankine",
        "H_m": 6.0,
        "B_m": 4.0,
        "phi_deg": 32.0,
        "gamma_kN_m3": 18.5,
        "gamma_sat_kN_m3": 20.5,
        "H_w_m": 2.5,
        "q_kPa": 15.0,
        "sum_V_wall_kN_m": 420.240,
        "sum_M_R_wall_kNm_m": 1013.952,
        "claimed_K_a": 0.3073,
        "claimed_P_H_kN_m": 153.1276,
        "claimed_M_O_kNm_m": 306.8917,
        "claimed_FS_OT": 3.3039,
        "claimed_FS_SL": 1.0718,
        "claimed_e_m": 0.3175,
        "claimed_q_max_kPa": 155.0924,
        "claimed_q_min_kPa": 55.0276,
        "require_middle_third": True,
    }

    # 2. Clean Power Cycles (Brayton regen + Rankine actual)
    cy_clean = {
        "brayton": {
            "T1_K": 300.0,
            "T3_K": 1400.0,
            "r_p": 10.0,
            "gamma": 1.4,
            "cp_kJ_kgK": 1.005,
            "eta_c": 0.85,
            "eta_t": 0.88,
            "eps_reg": 0.80,
            "claimed_T2s_K": 579.2093,
            "claimed_T2_K": 628.4816,
            "claimed_T4_K": 806.1113,
            "claimed_T5_K": 770.5853,
            "claimed_w_net_kJ_kg": 266.7342,
            "claimed_BWR": 0.5531,
            "claimed_eta_th": 0.4217,
        },
        "rankine": {
            "h1_kJ_kg": 191.83,
            "v1_m3_kg": 0.001010,
            "P_cond_kPa": 10.0,
            "P_boiler_kPa": 8000.0,
            "h3_kJ_kg": 3399.50,
            "h4s_kJ_kg": 2130.50,
            "eta_p": 0.80,
            "eta_t": 0.85,
            "T_min_K": 318.96,
            "T_max_K": 773.15,
            "claimed_w_p_kJ_kg": 10.0874,
            "claimed_w_t_kJ_kg": 1078.6507,
            "claimed_w_net_kJ_kg": 1068.5633,
            "claimed_BWR": 0.00935,
            "claimed_eta_th": 0.3342,
        },
    }

    # 3. Clean Exact Absorbing Markov + Erlang-C (M/M/3)
    P_mfg = [
        ["1/10", "7/10", "1/10", "0", "1/10"],
        ["0", "1/5", "1/5", "1/2", "1/10"],
        ["0", "1/2", "1/4", "0", "1/4"],
        ["0", "0", "0", "1", "0"],
        ["0", "0", "0", "0", "1"],
    ]
    me_clean = {
        "markov": {
            "P": P_mfg,
            "claimed_t": [259 / 90, 19 / 10, 13 / 5],
            "claimed_B": [[23 / 36, 13 / 36], [3 / 4, 1 / 4], [1 / 2, 1 / 2]],
        },
        "erlang_c": {
            "lambda": "12",
            "mu": "5",
            "c": 3,
            "claimed_P0": 5 / 89,
            "claimed_Pw": 288 / 445,
            "claimed_Lq": 1152 / 445,
            "claimed_Wq": 96 / 445,
            "claimed_W": 37 / 89,
            "claimed_L": 444 / 89,
        },
    }

    res_clean = run_wave69_retaining_cycles_markov_guard(rw_clean, cy_clean, me_clean)
    assert res_clean["passed"], f"Clean Wave 69 failed: {res_clean['blocking_errors']}"

    # Verify exact Coulomb -> Rankine convergence
    ka_c, kp_c = RetainingWallStabilityVerifier.coulomb_ka_kp(32.0, 0.0, 0.0, 90.0)
    ka_r, kp_r = RetainingWallStabilityVerifier.rankine_ka_kp(32.0)
    assert abs(ka_c - ka_r) < 1e-14 and abs(kp_c - kp_r) < 1e-14

    # 4. Adversarial Sabotage Tests (all 3 must be caught)
    rw_sab = {
        "method": "rankine",
        "H_m": 6.0,
        "B_m": 4.0,
        "phi_deg": 32.0,
        "gamma_kN_m3": 18.5,
        "gamma_sat_kN_m3": 20.5,
        "H_w_m": 2.5,
        "q_kPa": 15.0,
        "sum_V_wall_kN_m": 420.240,
        "sum_M_R_wall_kNm_m": 1013.952,
        "claimed_P_H_kN_m": 122.4713,   # omitted hydrostatic P_w (-20%)
        "claimed_q_min_kPa": -52.53,    # unphysical soil tension
    }
    cy_sab = {
        "brayton": {
            "T1_K": 300.0,
            "T3_K": 1400.0,
            "r_p": 25.0,
            "eta_c": 0.85,
            "eta_t": 0.88,
            "eps_reg": 0.80,
            "claim_regen_applied": True,  # T4=659.13 < T2=832.41 -> infeasible
            "claimed_T2_K": 537.33,       # inverted eta_c (< T2s)
            "claimed_eta_th": 0.9436,     # violates Carnot bound 0.7857
        },
    }
    me_sab = {
        "markov": {
            "P": [["1/10", "8/10", "1/10", "0", "1/10"]] + P_mfg[1:],  # row sum = 11/10
        },
        "erlang_c": {
            "lambda": "15",  # rho = 15/(3*5) = 1.0 -> unstable!
            "mu": "5",
            "c": 3,
            "claimed_Wq": 0.25,
        },
    }
    res_sab = run_wave69_retaining_cycles_markov_guard(rw_sab, cy_sab, me_sab)
    sab_codes = {e["code"] for e in res_sab["blocking_errors"]}
    expected_codes = {
        "WAVE69_RETAINING_WALL_FAIL",
        "WAVE69_POWER_CYCLE_FAIL",
        "WAVE69_MARKOV_ERLANG_FAIL",
    }
    assert not res_sab["passed"]
    assert expected_codes <= sab_codes, f"Missing sabotage codes: {expected_codes - sab_codes}"

    print(
        f"WAVE 69 (v10.55) SELFTEST PASSED: "
        f"clean=PASS, coulomb_rankine_err={abs(ka_c - ka_r):.2e}, "
        f"sabotage_caught={len(sab_codes)}/3 ({len(res_sab['blocking_errors'])} sub-traps)"
    )


if __name__ == "__main__":
    _run_selftests()
