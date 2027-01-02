#!/usr/bin/env python3
"""
APEX-HERMES v10.47 — Wave 61 Deterministic Engineering Verifiers & LP Primal-Dual Certificate Gate
Pure Python stdlib (zero external dependencies).

Modules:
  1. OrbitalMechanicsAndPropulsionVerifier:
     - Vis-viva & coplanar Hohmann transfer (WGS-84 mu_E=398600.4418 km^3/s^2,
       R_E=6378.137 km): catches altitude-instead-of-radius (omitting R_E),
       full-period 2*pi transfer time doubling, and |v_c2 - v_c1| error.
     - Single/multi-stage Tsiolkovsky rocket equation with exact g_0=9.80665 m/s^2:
       catches local g(h) substitution and log10-vs-ln (-56.6%) traps.
  2. ReliabilityWeibullAvailabilityVerifier:
     - Series, parallel, and identical k-out-of-n voting RBDs (with optional
       series voter R_v and TMR R < 0.5 crossover warning).
     - 2-parameter Weibull R(t), h(t), MTTF=eta*Gamma(1+1/beta), B10 life, and
       inherent availability A=MTBF/(MTBF+MTTR): catches exponential substitution
       (beta != 1), Gamma off-by-one Gamma(1/beta), and wrong availability denominator.
  3. LPPrimalDualCertificateVerifier:
     - Independent pure-Python Simplex solver (Bland's rule) for max c^T x s.t.
       A x <= b, x >= 0 (b >= 0), extracting exact primal x* and dual y* shadow
       prices, and certifying/refuting LLM-claimed LP solutions via primal
       feasibility, dual feasibility, strong duality gap, and complementary slackness.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


MU_EARTH_KM3_S2 = 398600.4418
R_EARTH_KM = 6378.137
G0_M_S2 = 9.80665


# ---------------------------------------------------------------------------
# 1. Orbital Mechanics & Aerospace Propulsion Verifier
# ---------------------------------------------------------------------------

class OrbitalMechanicsAndPropulsionVerifier:
    """Deterministic verifier for Vis-Viva, Hohmann transfer, and Tsiolkovsky staging."""

    @staticmethod
    def verify_hohmann_transfer(
        h1_km: float,
        h2_km: float,
        mu_km3_s2: float = MU_EARTH_KM3_S2,
        R_body_km: float = R_EARTH_KM,
        claimed: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.015,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if h1_km < 0 or h2_km < 0 or mu_km3_s2 <= 0 or R_body_km <= 0:
            errors.append({
                "code": "WAVE61_ORBITAL_PROPULSION_FAIL",
                "subcode": "INVALID_ORBITAL_INPUTS",
                "message": f"Invalid orbital inputs: h1={h1_km}, h2={h2_km}, mu={mu_km3_s2}, R={R_body_km}.",
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        r1 = R_body_km + h1_km
        r2 = R_body_km + h2_km
        a_t = 0.5 * (r1 + r2)
        v_c1 = math.sqrt(mu_km3_s2 / r1)
        v_c2 = math.sqrt(mu_km3_s2 / r2)
        dv1 = v_c1 * (math.sqrt(2.0 * r2 / (r1 + r2)) - 1.0)
        dv2 = v_c2 * (1.0 - math.sqrt(2.0 * r1 / (r1 + r2)))
        dv_tot = abs(dv1) + abs(dv2)
        t_trans_s = math.pi * math.sqrt((a_t ** 3) / mu_km3_s2)
        t_trans_hr = t_trans_s / 3600.0

        ratio = max(r1, r2) / min(r1, r2)
        if ratio > 11.94:
            warnings.append(f"r_max/r_min={ratio:.2f} > 11.94: bi-elliptic transfer can beat Hohmann delta-v.")

        computed = {
            "r1_km": r1,
            "r2_km": r2,
            "a_t_km": a_t,
            "v_c1_km_s": v_c1,
            "v_c2_km_s": v_c2,
            "dv1_km_s": dv1,
            "dv2_km_s": dv2,
            "dv_tot_km_s": dv_tot,
            "t_trans_s": t_trans_s,
            "t_trans_hr": t_trans_hr,
        }

        if claimed:
            # Trap 1: omitting R_body (plugging altitude h directly as r)
            if h1_km > 0 and h2_km > 0 and "dv1_km_s" in claimed:
                dv1_no_R = math.sqrt(mu_km3_s2 / h1_km) * (math.sqrt(2.0 * h2_km / (h1_km + h2_km)) - 1.0)
                c_dv1 = float(claimed["dv1_km_s"])
                if abs(c_dv1 - dv1_no_R) / max(abs(dv1_no_R), 1e-9) < 0.03 and abs(dv1_no_R - dv1) / max(abs(dv1), 1e-9) > 0.10:
                    errors.append({
                        "code": "WAVE61_ORBITAL_PROPULSION_FAIL",
                        "subcode": "ORBITAL_ALTITUDE_INSTEAD_OF_RADIUS_TRAP",
                        "message": (
                            f"Claimed dv1={c_dv1:.4f} km/s used altitude h={h1_km} km instead of "
                            f"geocentric radius r=R_E+h={r1:.3f} km (exact dv1={dv1:.4f} km/s)."
                        ),
                    })
            # Trap 2: full orbital period 2*pi instead of half-period pi
            if "t_trans_hr" in claimed:
                c_hr = float(claimed["t_trans_hr"])
                if abs(c_hr - 2.0 * t_trans_hr) / max(2.0 * t_trans_hr, 1e-9) < 0.02:
                    errors.append({
                        "code": "WAVE61_ORBITAL_PROPULSION_FAIL",
                        "subcode": "HOHMANN_FULL_PERIOD_2PI_TRAP",
                        "message": (
                            f"Claimed t_trans={c_hr:.4f} hr is 2x exact {t_trans_hr:.4f} hr "
                            "(used full ellipse period 2*pi instead of half-orbit pi)."
                        ),
                    })
            for key, c_val in claimed.items():
                if key in computed:
                    ref = float(computed[key])
                    c_f = float(c_val)
                    if abs(c_f - ref) / max(abs(ref), 1e-9) > rel_tol:
                        errors.append({
                            "code": "WAVE61_ORBITAL_PROPULSION_FAIL",
                            "subcode": f"HOHMANN_MISMATCH_{key.upper()}",
                            "message": f"Hohmann {key} mismatch: claimed={c_f:.6g}, exact={ref:.6g}.",
                        })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}

    @staticmethod
    def verify_tsiolkovsky_multistage(
        stages: Sequence[Dict[str, float]],
        payload_kg: float,
        claimed_dv_tot_m_s: Optional[float] = None,
        rel_tol: float = 0.015,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if not stages or payload_kg < 0:
            errors.append({
                "code": "WAVE61_ORBITAL_PROPULSION_FAIL",
                "subcode": "INVALID_STAGE_INPUTS",
                "message": "At least one stage and non-negative payload mass required.",
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        # stages[0] = bottom booster, stages[-1] = upper stage
        stage_results: List[Dict[str, float]] = []
        dv_tot = 0.0
        dv_tot_log10 = 0.0
        for idx in range(len(stages)):
            m_above = payload_kg + sum(
                float(stages[j]["m_dry_kg"]) + float(stages[j]["m_prop_kg"])
                for j in range(idx + 1, len(stages))
            )
            m_dry = float(stages[idx]["m_dry_kg"])
            m_prop = float(stages[idx]["m_prop_kg"])
            isp = float(stages[idx]["isp_s"])
            m0 = m_dry + m_prop + m_above
            mf = m_dry + m_above
            if mf <= 0 or m0 <= mf or isp <= 0:
                errors.append({
                    "code": "WAVE61_ORBITAL_PROPULSION_FAIL",
                    "subcode": "INVALID_STAGE_MASS_OR_ISP",
                    "message": f"Stage {idx+1} invalid: m0={m0}, mf={mf}, Isp={isp}.",
                })
                return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}
            dv_i = isp * G0_M_S2 * math.log(m0 / mf)
            dv_i_log10 = isp * G0_M_S2 * math.log10(m0 / mf)
            dv_tot += dv_i
            dv_tot_log10 += dv_i_log10
            stage_results.append({"stage": idx + 1, "m0_kg": m0, "mf_kg": mf, "mass_ratio": m0 / mf, "dv_m_s": dv_i})

        computed = {"stages": stage_results, "dv_tot_m_s": dv_tot, "dv_tot_km_s": dv_tot / 1000.0}

        if claimed_dv_tot_m_s is not None:
            c_dv = float(claimed_dv_tot_m_s)
            if abs(c_dv - dv_tot_log10) / max(dv_tot_log10, 1e-9) < 0.02:
                errors.append({
                    "code": "WAVE61_ORBITAL_PROPULSION_FAIL",
                    "subcode": "TSIOLKOVSKY_LOG10_INSTEAD_OF_LN_TRAP",
                    "message": (
                        f"Claimed dv={c_dv:.2f} m/s used log10 instead of natural log ln "
                        f"(-56.6% error; exact dv={dv_tot:.2f} m/s)."
                    ),
                })
            elif abs(c_dv - dv_tot) / max(dv_tot, 1e-9) > rel_tol:
                errors.append({
                    "code": "WAVE61_ORBITAL_PROPULSION_FAIL",
                    "subcode": "TSIOLKOVSKY_DV_MISMATCH",
                    "message": f"Tsiolkovsky total dv mismatch: claimed={c_dv:.2f} m/s, exact={dv_tot:.2f} m/s.",
                })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}


# ---------------------------------------------------------------------------
# 2. System Reliability, Weibull & Availability Verifier
# ---------------------------------------------------------------------------

class ReliabilityWeibullAvailabilityVerifier:
    """Deterministic verifier for RBDs, k-out-of-n voting, 2-param Weibull, and availability."""

    @staticmethod
    def verify_rbd(
        topology: str,  # "series" | "parallel" | "k_out_of_n"
        reliabilities: Optional[Sequence[float]] = None,
        k: Optional[int] = None,
        n: Optional[int] = None,
        R_unit: Optional[float] = None,
        voter_R: float = 1.0,
        claimed_R_sys: Optional[float] = None,
        abs_tol: float = 0.005,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if topology == "series":
            if not reliabilities or any(not (0.0 <= r <= 1.0) for r in reliabilities):
                errors.append({"code": "WAVE61_RELIABILITY_WEIBULL_FAIL", "subcode": "INVALID_RBD", "message": "Invalid series reliabilities."})
                return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}
            R_sys = 1.0
            for r in reliabilities:
                R_sys *= r
        elif topology == "parallel":
            if not reliabilities or any(not (0.0 <= r <= 1.0) for r in reliabilities):
                errors.append({"code": "WAVE61_RELIABILITY_WEIBULL_FAIL", "subcode": "INVALID_RBD", "message": "Invalid parallel reliabilities."})
                return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}
            q_prod = 1.0
            for r in reliabilities:
                q_prod *= (1.0 - r)
            R_sys = 1.0 - q_prod
        elif topology == "k_out_of_n":
            if k is None or n is None or R_unit is None or not (1 <= k <= n) or not (0.0 <= R_unit <= 1.0):
                errors.append({"code": "WAVE61_RELIABILITY_WEIBULL_FAIL", "subcode": "INVALID_KOON", "message": "Invalid k-out-of-n inputs."})
                return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}
            R_vote = sum(math.comb(n, j) * (R_unit ** j) * ((1.0 - R_unit) ** (n - j)) for j in range(k, n + 1))
            R_sys = voter_R * R_vote
            if k == 2 and n == 3 and R_unit < 0.5:
                warnings.append(f"TMR crossover warning: R_unit={R_unit:.3f} < 0.5 makes 2oo3 worse than a single unit.")
        else:
            errors.append({"code": "WAVE61_RELIABILITY_WEIBULL_FAIL", "subcode": "UNKNOWN_TOPOLOGY", "message": f"Unknown topology: {topology}"})
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        computed = {"R_sys": R_sys, "F_sys": 1.0 - R_sys}
        if claimed_R_sys is not None and abs(float(claimed_R_sys) - R_sys) > abs_tol:
            errors.append({
                "code": "WAVE61_RELIABILITY_WEIBULL_FAIL",
                "subcode": "RBD_RELIABILITY_MISMATCH",
                "message": f"RBD ({topology}) mismatch: claimed={claimed_R_sys:.6f}, exact={R_sys:.6f}.",
            })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}

    @staticmethod
    def verify_weibull_and_availability(
        weibull: Optional[Dict[str, float]] = None,
        availability: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        computed: Dict[str, Any] = {}

        if weibull:
            beta = float(weibull["beta"])
            eta = float(weibull["eta_h"])
            t = float(weibull["t_h"])
            if beta <= 0 or eta <= 0 or t < 0:
                errors.append({"code": "WAVE61_RELIABILITY_WEIBULL_FAIL", "subcode": "INVALID_WEIBULL", "message": "Invalid Weibull parameters."})
                return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}
            R_t = math.exp(-((t / eta) ** beta))
            h_t = (beta / eta) * ((t / eta) ** (beta - 1.0)) if t > 0 else (0.0 if beta > 1.0 else (1.0 / eta if beta == 1.0 else float("inf")))
            mttf = eta * math.gamma(1.0 + 1.0 / beta)
            b10 = eta * ((-math.log(0.9)) ** (1.0 / beta))
            computed["weibull"] = {"R_t": R_t, "h_t": h_t, "MTTF_h": mttf, "B10_h": b10}

            R_exp_trap = math.exp(-t / eta)
            mttf_gamma_trap = eta * math.gamma(1.0 / beta)
            if "claimed_R_t" in weibull:
                c_r = float(weibull["claimed_R_t"])
                if abs(beta - 1.0) > 0.1 and abs(c_r - R_exp_trap) < 0.015 and abs(R_exp_trap - R_t) > 0.03:
                    errors.append({
                        "code": "WAVE61_RELIABILITY_WEIBULL_FAIL",
                        "subcode": "WEIBULL_EXPONENTIAL_SUBSTITUTION_TRAP",
                        "message": f"Claimed R(t)={c_r:.4f} used exponential exp(-t/eta)={R_exp_trap:.4f} despite beta={beta} != 1 (exact={R_t:.4f}).",
                    })
                elif abs(c_r - R_t) > 0.015:
                    errors.append({
                        "code": "WAVE61_RELIABILITY_WEIBULL_FAIL",
                        "subcode": "WEIBULL_R_MISMATCH",
                        "message": f"Weibull R(t) mismatch: claimed={c_r:.4f}, exact={R_t:.4f}.",
                    })
            if "claimed_MTTF_h" in weibull:
                c_m = float(weibull["claimed_MTTF_h"])
                if abs(c_m - mttf_gamma_trap) / max(mttf_gamma_trap, 1e-9) < 0.03 and abs(mttf_gamma_trap - mttf) / mttf > 0.05:
                    errors.append({
                        "code": "WAVE61_RELIABILITY_WEIBULL_FAIL",
                        "subcode": "WEIBULL_GAMMA_OFF_BY_ONE_TRAP",
                        "message": f"Claimed MTTF={c_m:.2f} h used eta*Gamma(1/beta)={mttf_gamma_trap:.2f} h instead of eta*Gamma(1+1/beta)={mttf:.2f} h.",
                    })
                elif abs(c_m - mttf) / max(mttf, 1e-9) > rel_tol:
                    errors.append({
                        "code": "WAVE61_RELIABILITY_WEIBULL_FAIL",
                        "subcode": "WEIBULL_MTTF_MISMATCH",
                        "message": f"Weibull MTTF mismatch: claimed={c_m:.2f} h, exact={mttf:.2f} h.",
                    })

        if availability:
            mtbf = float(availability["MTBF_h"])
            mttr = float(availability["MTTR_h"])
            A_exact = mtbf / (mtbf + mttr)
            downtime_h = (1.0 - A_exact) * 8760.0
            computed["availability"] = {"A_inherent": A_exact, "downtime_h_yr": downtime_h}
            if "claimed_A" in availability:
                c_a = float(availability["claimed_A"])
                A_wrong = (mtbf - mttr) / mtbf if mtbf > 0 else 0.0
                if abs(c_a - A_wrong) < 0.005 and abs(A_wrong - A_exact) > 0.01:
                    errors.append({
                        "code": "WAVE61_RELIABILITY_WEIBULL_FAIL",
                        "subcode": "AVAILABILITY_WRONG_DENOMINATOR_TRAP",
                        "message": f"Claimed A={c_a:.4f} used (MTBF-MTTR)/MTBF instead of MTBF/(MTBF+MTTR)={A_exact:.4f}.",
                    })
                elif abs(c_a - A_exact) > 0.005:
                    errors.append({
                        "code": "WAVE61_RELIABILITY_WEIBULL_FAIL",
                        "subcode": "AVAILABILITY_MISMATCH",
                        "message": f"Availability mismatch: claimed={c_a:.6f}, exact={A_exact:.6f}.",
                    })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}


# ---------------------------------------------------------------------------
# 3. LP Primal-Dual KKT Certificate Verifier & Pure-Python Simplex Solver
# ---------------------------------------------------------------------------

class LPPrimalDualCertificateVerifier:
    """Certifies max c^T x s.t. A x <= b, x >= 0 via KKT / Strong Duality + pure-Python Simplex."""

    @staticmethod
    def solve_simplex_max(
        c: Sequence[float],
        A: Sequence[Sequence[float]],
        b: Sequence[float],
        max_iter: int = 500,
        eps: float = 1e-9,
    ) -> Dict[str, Any]:
        """Standard-form Simplex with Bland's anti-cycling rule for max c^T x s.t. Ax <= b, x >= 0, b >= 0."""
        m = len(b)
        n = len(c)
        if any(bi < -eps for bi in b):
            return {"status": "REQUIRES_PHASE1", "x": None, "y": None, "obj": None}

        # Tableau: m constraint rows + 1 objective row; cols: n vars + m slacks + 1 RHS
        width = n + m + 1
        tab = [[0.0] * width for _ in range(m + 1)]
        for i in range(m):
            for j in range(n):
                tab[i][j] = float(A[i][j])
            tab[i][n + i] = 1.0
            tab[i][-1] = float(b[i])
        for j in range(n):
            tab[m][j] = -float(c[j])

        basis = [n + i for i in range(m)]

        for _ in range(max_iter):
            # Bland's rule: smallest index with negative reduced cost
            entering = None
            for j in range(n + m):
                if tab[m][j] < -eps:
                    entering = j
                    break
            if entering is None:
                break

            leaving = None
            best_ratio = float("inf")
            for i in range(m):
                a_ie = tab[i][entering]
                if a_ie > eps:
                    ratio = tab[i][-1] / a_ie
                    if ratio < best_ratio - eps or (abs(ratio - best_ratio) <= eps and (leaving is None or basis[i] < basis[leaving])):
                        best_ratio = ratio
                        leaving = i
            if leaving is None:
                return {"status": "UNBOUNDED", "x": None, "y": None, "obj": float("inf")}

            piv = tab[leaving][entering]
            tab[leaving] = [v / piv for v in tab[leaving]]
            for i in range(m + 1):
                if i != leaving:
                    factor = tab[i][entering]
                    if abs(factor) > 0.0:
                        tab[i] = [tab[i][j] - factor * tab[leaving][j] for j in range(width)]
            basis[leaving] = entering

        x = [0.0] * n
        for i in range(m):
            if basis[i] < n:
                x[basis[i]] = tab[i][-1]
        y = [tab[m][n + i] for i in range(m)]
        obj = tab[m][-1]
        return {"status": "OPTIMAL", "x": x, "y": y, "obj": obj}

    @classmethod
    def verify_lp_solution(
        cls,
        c: Sequence[float],
        A: Sequence[Sequence[float]],
        b: Sequence[float],
        claimed_x: Sequence[float],
        claimed_y: Optional[Sequence[float]] = None,
        claimed_obj: Optional[float] = None,
        tol: float = 1e-4,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        n = len(c)
        m = len(b)
        x = [float(v) for v in claimed_x]

        # 1. Primal feasibility: x >= 0 and A x <= b
        if len(x) != n:
            errors.append({"code": "WAVE61_LP_PRIMAL_DUAL_FAIL", "subcode": "DIM_MISMATCH", "message": "len(claimed_x) != len(c)."})
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        if any(xj < -tol for xj in x):
            errors.append({
                "code": "WAVE61_LP_PRIMAL_DUAL_FAIL",
                "subcode": "PRIMAL_NONNEGATIVITY_VIOLATION",
                "message": f"Primal x has negative entries: {x}",
            })
        slacks = []
        for i in range(m):
            lhs = sum(float(A[i][j]) * x[j] for j in range(n))
            slack = float(b[i]) - lhs
            slacks.append(slack)
            if slack < -tol:
                errors.append({
                    "code": "WAVE61_LP_PRIMAL_DUAL_FAIL",
                    "subcode": "PRIMAL_CONSTRAINT_VIOLATION",
                    "message": f"Constraint {i} violated: (Ax)_{i}={lhs:.6g} > b_{i}={b[i]:.6g}.",
                })

        primal_obj = sum(float(c[j]) * x[j] for j in range(n))
        if claimed_obj is not None and abs(float(claimed_obj) - primal_obj) > tol * max(1.0, abs(primal_obj)):
            errors.append({
                "code": "WAVE61_LP_PRIMAL_DUAL_FAIL",
                "subcode": "CLAIMED_OBJ_MISMATCH",
                "message": f"Claimed obj={claimed_obj:.6g} != c^T x={primal_obj:.6g}.",
            })

        # 2. Dual KKT certificate check (if claimed_y provided)
        dual_obj = None
        if claimed_y is not None:
            y = [float(v) for v in claimed_y]
            if any(yi < -tol for yi in y):
                errors.append({"code": "WAVE61_LP_PRIMAL_DUAL_FAIL", "subcode": "DUAL_NONNEGATIVITY_VIOLATION", "message": f"Dual y < 0: {y}"})
            for j in range(n):
                aty_j = sum(float(A[i][j]) * y[i] for i in range(m))
                if aty_j < float(c[j]) - tol:
                    errors.append({
                        "code": "WAVE61_LP_PRIMAL_DUAL_FAIL",
                        "subcode": "DUAL_FEASIBILITY_VIOLATION",
                        "message": f"Dual constraint {j} violated: (A^T y)_{j}={aty_j:.6g} < c_{j}={c[j]:.6g}.",
                    })
            dual_obj = sum(float(b[i]) * y[i] for i in range(m))
            if abs(primal_obj - dual_obj) > tol * max(1.0, abs(primal_obj)):
                errors.append({
                    "code": "WAVE61_LP_PRIMAL_DUAL_FAIL",
                    "subcode": "STRONG_DUALITY_GAP_NONZERO",
                    "message": f"Strong duality gap nonzero: c^T x={primal_obj:.6g} vs b^T y={dual_obj:.6g}.",
                })
            for i in range(m):
                if abs(y[i] * slacks[i]) > tol * max(1.0, abs(primal_obj)):
                    errors.append({
                        "code": "WAVE61_LP_PRIMAL_DUAL_FAIL",
                        "subcode": "COMPLEMENTARY_SLACKNESS_VIOLATION",
                        "message": f"Complementary slackness failed at constraint {i}: y_i*s_i={y[i]*slacks[i]:.4e}.",
                    })

        # 3. Independent Simplex cross-check (when b >= 0)
        simplex_res = cls.solve_simplex_max(c, A, b)
        if simplex_res["status"] == "OPTIMAL" and simplex_res["obj"] is not None:
            opt_obj = float(simplex_res["obj"])
            if primal_obj < opt_obj - tol * max(1.0, abs(opt_obj)):
                errors.append({
                    "code": "WAVE61_LP_PRIMAL_DUAL_FAIL",
                    "subcode": "SUBOPTIMAL_PRIMAL_SOLUTION",
                    "message": (
                        f"Claimed feasible x is suboptimal: c^T x={primal_obj:.6g} < "
                        f"Simplex optimum z*={opt_obj:.6g} (x*={[round(v, 4) for v in simplex_res['x']]})."
                    ),
                })

        computed = {
            "primal_obj": primal_obj,
            "dual_obj": dual_obj,
            "simplex_status": simplex_res["status"],
            "simplex_opt_obj": simplex_res["obj"],
            "simplex_opt_x": simplex_res["x"],
            "simplex_opt_y": simplex_res["y"],
        }
        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}


# ---------------------------------------------------------------------------
# 4. Unified Wave 61 Entry Point
# ---------------------------------------------------------------------------

def run_wave61_orbital_reliability_lpcert_guard(
    hohmann_spec: Optional[Dict[str, Any]] = None,
    tsiolkovsky_spec: Optional[Dict[str, Any]] = None,
    rbd_spec: Optional[Dict[str, Any]] = None,
    weibull_avail_spec: Optional[Dict[str, Any]] = None,
    lp_cert_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Wave 61 gate runner for APEX-HERMES v10.47."""
    blocking_errors: List[Dict[str, Any]] = []
    warnings: List[str] = []
    metrics: Dict[str, Any] = {}

    if hohmann_spec:
        res = OrbitalMechanicsAndPropulsionVerifier.verify_hohmann_transfer(**hohmann_spec)
        metrics["hohmann"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if tsiolkovsky_spec:
        res = OrbitalMechanicsAndPropulsionVerifier.verify_tsiolkovsky_multistage(**tsiolkovsky_spec)
        metrics["tsiolkovsky"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if rbd_spec:
        res = ReliabilityWeibullAvailabilityVerifier.verify_rbd(**rbd_spec)
        metrics["rbd"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if weibull_avail_spec:
        res = ReliabilityWeibullAvailabilityVerifier.verify_weibull_and_availability(**weibull_avail_spec)
        metrics["weibull_avail"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if lp_cert_spec:
        res = LPPrimalDualCertificateVerifier.verify_lp_solution(**lp_cert_spec)
        metrics["lp_cert"] = res["computed"]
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
    # 1. LEO 400 km -> GEO 35,786 km Hohmann transfer (clean vs altitude-only & 2*pi period traps)
    r_h_ok = OrbitalMechanicsAndPropulsionVerifier.verify_hohmann_transfer(
        h1_km=400.0, h2_km=35786.0,
        claimed={"dv1_km_s": 2.3975, "dv2_km_s": 1.4565, "dv_tot_km_s": 3.8540, "t_trans_hr": 5.2913},
    )
    assert r_h_ok["passed"], f"Clean Hohmann failed: {r_h_ok}"

    r_h_sab = OrbitalMechanicsAndPropulsionVerifier.verify_hohmann_transfer(
        h1_km=400.0, h2_km=35786.0,
        claimed={"dv1_km_s": 12.8282, "t_trans_hr": 10.5825},
    )
    assert not r_h_sab["passed"]
    sub_h = {e["subcode"] for e in r_h_sab["errors"]}
    assert "ORBITAL_ALTITUDE_INSTEAD_OF_RADIUS_TRAP" in sub_h
    assert "HOHMANN_FULL_PERIOD_2PI_TRAP" in sub_h

    # 2. 2-stage Tsiolkovsky rocket (clean vs log10 trap)
    stages_2 = [
        {"isp_s": 310.0, "m_dry_kg": 25000.0, "m_prop_kg": 350000.0},
        {"isp_s": 450.0, "m_dry_kg": 6000.0, "m_prop_kg": 64000.0},
    ]
    r_t_ok = OrbitalMechanicsAndPropulsionVerifier.verify_tsiolkovsky_multistage(
        stages=stages_2, payload_kg=5000.0, claimed_dv_tot_m_s=13043.64,
    )
    assert r_t_ok["passed"], f"Clean Tsiolkovsky failed: {r_t_ok}"

    r_t_sab = OrbitalMechanicsAndPropulsionVerifier.verify_tsiolkovsky_multistage(
        stages=stages_2, payload_kg=5000.0, claimed_dv_tot_m_s=5664.78,
    )
    assert not r_t_sab["passed"]
    assert any(e["subcode"] == "TSIOLKOVSKY_LOG10_INSTEAD_OF_LN_TRAP" for e in r_t_sab["errors"])

    # 3. Reliability 2oo3 TMR & Weibull/Availability (clean vs exp-sub, gamma off-by-1, avail denom traps)
    r_rbd_ok = ReliabilityWeibullAvailabilityVerifier.verify_rbd(
        topology="k_out_of_n", k=2, n=3, R_unit=0.95, claimed_R_sys=0.99275,
    )
    assert r_rbd_ok["passed"], f"Clean TMR failed: {r_rbd_ok}"

    r_wa_ok = ReliabilityWeibullAvailabilityVerifier.verify_weibull_and_availability(
        weibull={"beta": 2.5, "eta_h": 10000.0, "t_h": 4000.0, "claimed_R_t": 0.9038, "claimed_MTTF_h": 8872.64},
        availability={"MTBF_h": 2000.0, "MTTR_h": 4.0, "claimed_A": 0.9980},
    )
    assert r_wa_ok["passed"], f"Clean Weibull/Avail failed: {r_wa_ok}"

    r_wa_sab = ReliabilityWeibullAvailabilityVerifier.verify_weibull_and_availability(
        weibull={"beta": 2.5, "eta_h": 10000.0, "t_h": 4000.0, "claimed_R_t": 0.6703, "claimed_MTTF_h": 22181.60},
        availability={"MTBF_h": 100.0, "MTTR_h": 20.0, "claimed_A": 0.8000},
    )
    assert not r_wa_sab["passed"]
    sub_wa = {e["subcode"] for e in r_wa_sab["errors"]}
    assert {"WEIBULL_EXPONENTIAL_SUBSTITUTION_TRAP", "WEIBULL_GAMMA_OFF_BY_ONE_TRAP", "AVAILABILITY_WRONG_DENOMINATOR_TRAP"} <= sub_wa

    # 4. LP Primal-Dual Certificate & Simplex cross-check
    # max 3*x1 + 5*x2 s.t. x1 <= 4, 2*x2 <= 12, 3*x1 + 2*x2 <= 18, x >= 0
    # Optimum: x* = [2, 6], y* = [0, 1.5, 1.0], z* = 36
    c = [3.0, 5.0]
    A = [[1.0, 0.0], [0.0, 2.0], [3.0, 2.0]]
    b = [4.0, 12.0, 18.0]
    r_lp_ok = LPPrimalDualCertificateVerifier.verify_lp_solution(
        c=c, A=A, b=b, claimed_x=[2.0, 6.0], claimed_y=[0.0, 1.5, 1.0], claimed_obj=36.0,
    )
    assert r_lp_ok["passed"], f"Clean LP cert failed: {r_lp_ok}"

    # Sabotaged: feasible but suboptimal x=[4, 3] (obj=27 < 36)
    r_lp_sub = LPPrimalDualCertificateVerifier.verify_lp_solution(
        c=c, A=A, b=b, claimed_x=[4.0, 3.0], claimed_obj=27.0,
    )
    assert not r_lp_sub["passed"]
    assert any(e["subcode"] == "SUBOPTIMAL_PRIMAL_SOLUTION" for e in r_lp_sub["errors"])

    # 5. Unified E2E clean
    r_u = run_wave61_orbital_reliability_lpcert_guard(
        hohmann_spec=dict(h1_km=400.0, h2_km=35786.0, claimed={"dv_tot_km_s": 3.8540}),
        tsiolkovsky_spec=dict(stages=stages_2, payload_kg=5000.0, claimed_dv_tot_m_s=13043.64),
        rbd_spec=dict(topology="k_out_of_n", k=2, n=3, R_unit=0.95, claimed_R_sys=0.99275),
        lp_cert_spec=dict(c=c, A=A, b=b, claimed_x=[2.0, 6.0], claimed_y=[0.0, 1.5, 1.0], claimed_obj=36.0),
    )
    assert r_u["passed"], f"Unified clean failed: {r_u}"

    print("WAVE 61 (v10.47) ORBITAL_PROPULSION + RELIABILITY_WEIBULL + LP_PRIMAL_DUAL SELFTEST PASSED")


if __name__ == "__main__":
    _run_selftests()
