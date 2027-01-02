"""APEX-HERMES v10.56 (Wave 70): ASCE 7 Snow & ACI 318-19 Punching Shear, Corrosion/CP & Exact Hungarian/Knapsack.

Pure Python stdlib (math, fractions.Fraction), zero eval/exec, zero external dependencies.
Deterministic structural, electrochemical, and combinatorial certifiers for PLE Stage 2:
  1. SnowPunchingShearVerifier (WAVE70_SNOW_PUNCHING_FAIL)
     - ASCE 7-22 / 7-16 flat/sloped roof snow load (pf, ps), snow density gamma, leeward/windward drift (hd, pd, p_max)
     - ACI 318-19 Section 22.6 two-way slab punching shear (interior/edge/corner b0, size-effect lambda_s, Vc, phi*Vc)
  2. CorrosionCathodicVerifier (WAVE70_CORROSION_CP_FAIL)
     - ASTM G102 Faraday corrosion penetration rate CR (mm/yr) & mass-loss rate MR (g/(m^2*d))
     - Tafel mixed-potential intersection (base-10 beta_a, beta_c -> exact E_corr, i_corr)
     - DNV-RP-B401 sacrificial anode CP mass M_a, Dwight resistance R_a, current output I_a, governing count N
  3. ExactHungarianKnapsackCertifier (WAVE70_HUNGARIAN_KNAPSACK_FAIL)
     - Exact O(n^3) integer Kuhn-Munkres / Hungarian assignment with primal-dual optimality certificate (u, v)
     - Exact 0-1 Knapsack DP certifier with capacity, value, and exact Fraction LP bound verification
"""

from __future__ import annotations

import math
from fractions import Fraction
from typing import Any, Dict, List, Optional, Sequence, Tuple

FARADAY_C_MOL = 96485.33212


def _rel_err(claimed: float, expected: float) -> float:
    denom = max(abs(expected), 1e-12)
    return abs(claimed - expected) / denom


# =============================================================================
# 1. ASCE 7 Snow Load & ACI 318-19 Two-Way Slab Punching Shear Verifier
# =============================================================================

class SnowPunchingShearVerifier:
    """Deterministic verifier for ASCE 7 roof snow/drift & ACI 318-19 punching shear."""

    CODE = "WAVE70_SNOW_PUNCHING_FAIL"

    @classmethod
    def verify(cls, spec: Dict[str, Any]) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        metrics: Dict[str, Any] = {}
        tol = float(spec.get("rel_tol", 0.01))

        # --- Sub-check A: ASCE 7 Roof Snow & Drift ---
        if "snow" in spec and spec["snow"] is not None:
            sn = spec["snow"]
            edition = str(sn.get("edition", "7-22")).strip()
            pg = float(sn["pg_psf"])
            ce = float(sn.get("Ce", 1.0))
            ct = float(sn.get("Ct", 1.0))
            cs = float(sn.get("Cs", 1.0))
            is_fac = 1.0 if edition == "7-22" else float(sn.get("Is", 1.0))
            if pg <= 0.0 or ce <= 0.0 or ct <= 0.0 or cs < 0.0:
                errors.append({"code": cls.CODE, "subcode": "SNOW_INVALID_INPUT", "message": "Invalid snow load inputs"})
            else:
                pf = 0.7 * ce * ct * is_fac * pg
                ps = cs * pf
                gamma = min(30.0, 0.13 * pg + 14.0)
                sm: Dict[str, Any] = {"pf_psf": pf, "ps_psf": ps, "gamma_pcf": gamma}

                if "lu_ft" in sn:
                    lu = float(sn["lu_ft"])
                    drift_type = str(sn.get("drift_type", "leeward")).strip().lower()
                    if edition == "7-22":
                        w2 = float(sn["W2"])
                        hd_base = 1.5 * math.sqrt((pg ** 0.74) * (lu ** 0.70) * (w2 ** 1.7) / gamma)
                    else:
                        hd_base = max(0.0, 0.43 * (lu ** (1.0 / 3.0)) * ((pg + 10.0) ** 0.25) - 1.5)
                    hd = 0.75 * hd_base if drift_type == "windward" else hd_base
                    if "ho_ft" in sn:
                        hb = pf / gamma
                        hc = max(0.0, float(sn["ho_ft"]) - hb)
                        hd = min(hd, hc)
                    pd = hd * gamma
                    p_max = pf + pd
                    sm.update({"hd_ft": hd, "pd_psf": pd, "p_max_psf": p_max})

                metrics["snow"] = sm
                for ckey, mkey in [
                    ("claimed_pf_psf", "pf_psf"),
                    ("claimed_ps_psf", "ps_psf"),
                    ("claimed_gamma_pcf", "gamma_pcf"),
                    ("claimed_hd_ft", "hd_ft"),
                    ("claimed_pd_psf", "pd_psf"),
                    ("claimed_p_max_psf", "p_max_psf"),
                ]:
                    if ckey in sn and mkey in sm and _rel_err(float(sn[ckey]), sm[mkey]) > tol:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": f"SNOW_{mkey.upper()}_MISMATCH",
                            "message": f"ASCE 7 {mkey} mismatch: claimed={sn[ckey]}, expected={sm[mkey]:.4f}",
                        })

        # --- Sub-check B: ACI 318-19 Two-Way Slab Punching Shear (SI: MPa, mm, kN) ---
        if "punching" in spec and spec["punching"] is not None:
            pn = spec["punching"]
            c1 = float(pn["c1_mm"])
            c2 = float(pn["c2_mm"])
            d = float(pn["d_mm"])
            fc = float(pn["fc_MPa"])
            lam = float(pn.get("lambda", 1.0))
            col_loc = str(pn.get("location", "interior")).strip().lower()
            include_lambda_s = bool(pn.get("include_lambda_s", True))
            phi = float(pn.get("phi", 0.75))

            if min(c1, c2, d, fc, lam) <= 0.0:
                errors.append({"code": cls.CODE, "subcode": "PUNCHING_INVALID_INPUT", "message": "c1, c2, d, fc, lambda must be > 0"})
            elif col_loc not in ("interior", "edge", "corner"):
                errors.append({"code": cls.CODE, "subcode": "PUNCHING_INVALID_LOC", "message": f"Unknown column location={col_loc}"})
            else:
                if col_loc == "interior":
                    b0 = 2.0 * (c1 + d) + 2.0 * (c2 + d)
                    alpha_s = 40.0
                elif col_loc == "edge":
                    b0 = 2.0 * (c1 + 0.5 * d) + (c2 + d)
                    alpha_s = 30.0
                else:
                    b0 = (c1 + 0.5 * d) + (c2 + 0.5 * d)
                    alpha_s = 20.0

                beta = max(c1, c2) / min(c1, c2)
                lambda_s = min(1.0, math.sqrt(2.0 / (1.0 + 0.004 * d))) if include_lambda_s else 1.0
                sqrt_fc = math.sqrt(fc)
                vc1 = 0.33 * lambda_s * lam * sqrt_fc
                vc2 = 0.17 * (1.0 + 2.0 / beta) * lambda_s * lam * sqrt_fc
                vc3 = 0.083 * (2.0 + alpha_s * d / b0) * lambda_s * lam * sqrt_fc
                v_gov = min(vc1, vc2, vc3)
                Vc_kN = v_gov * b0 * d / 1000.0
                phi_Vc_kN = phi * Vc_kN

                pm = {
                    "b0_mm": b0,
                    "beta": beta,
                    "lambda_s": lambda_s,
                    "v_gov_MPa": v_gov,
                    "Vc_kN": Vc_kN,
                    "phi_Vc_kN": phi_Vc_kN,
                }
                metrics["punching"] = pm

                for ckey, mkey in [
                    ("claimed_b0_mm", "b0_mm"),
                    ("claimed_lambda_s", "lambda_s"),
                    ("claimed_Vc_kN", "Vc_kN"),
                    ("claimed_phi_Vc_kN", "phi_Vc_kN"),
                ]:
                    if ckey in pn and _rel_err(float(pn[ckey]), pm[mkey]) > tol:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": f"PUNCHING_{mkey.upper()}_MISMATCH",
                            "message": f"ACI 318-19 {mkey} mismatch: claimed={pn[ckey]}, expected={pm[mkey]:.4f}",
                        })

        return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": metrics}


# =============================================================================
# 2. Electrochemical Corrosion Kinetics & Sacrificial Anode CP Verifier
# =============================================================================

class CorrosionCathodicVerifier:
    """Deterministic verifier for ASTM G102 Faraday rates, Tafel intersection & DNV-RP-B401 CP."""

    CODE = "WAVE70_CORROSION_CP_FAIL"

    @classmethod
    def verify(cls, spec: Dict[str, Any]) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        metrics: Dict[str, Any] = {}
        tol = float(spec.get("rel_tol", 0.01))

        # --- Sub-check A: ASTM G102 Faraday Corrosion Rate ---
        if "faraday" in spec and spec["faraday"] is not None:
            fa = spec["faraday"]
            M = float(fa["M_g_mol"])
            n = float(fa["n_valence"])
            rho = float(fa["rho_g_cm3"])
            days_yr = float(fa.get("days_per_year", 365.0))
            if "i_corr_uA_cm2" in fa:
                i_A_cm2 = float(fa["i_corr_uA_cm2"]) * 1e-6
            else:
                i_A_cm2 = float(fa["i_corr_A_m2"]) * 1e-4

            if min(M, n, rho, i_A_cm2) <= 0.0:
                errors.append({"code": cls.CODE, "subcode": "FARADAY_INVALID_INPUT", "message": "M, n, rho, i_corr must be > 0"})
            else:
                ew = M / n
                m_dot_g_cm2_s = (i_A_cm2 * ew) / FARADAY_C_MOL
                mr_g_m2_d = m_dot_g_cm2_s * 1e4 * 86400.0
                cr_mm_yr = (m_dot_g_cm2_s / rho) * 10.0 * (days_yr * 86400.0)
                metrics["faraday"] = {"EW": ew, "CR_mm_yr": cr_mm_yr, "MR_g_m2_d": mr_g_m2_d}
                if "claimed_CR_mm_yr" in fa and _rel_err(float(fa["claimed_CR_mm_yr"]), cr_mm_yr) > tol:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "FARADAY_CR_MISMATCH",
                        "message": f"ASTM G102 CR mismatch: claimed={fa['claimed_CR_mm_yr']}, expected={cr_mm_yr:.6f} mm/yr",
                    })
                if "claimed_MR_g_m2_d" in fa and _rel_err(float(fa["claimed_MR_g_m2_d"]), mr_g_m2_d) > tol:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "FARADAY_MR_MISMATCH",
                        "message": f"ASTM G102 MR mismatch: claimed={fa['claimed_MR_g_m2_d']}, expected={mr_g_m2_d:.6f} g/(m^2*d)",
                    })

        # --- Sub-check B: Tafel Mixed-Potential Intersection (base-10) ---
        if "tafel" in spec and spec["tafel"] is not None:
            tf = spec["tafel"]
            e0a = float(tf["E0_a_V"])
            i0a = float(tf["i0_a_A_cm2"])
            ba = float(tf["beta_a_V_dec"])
            e0c = float(tf["E0_c_V"])
            i0c = float(tf["i0_c_A_cm2"])
            bc = float(tf["beta_c_V_dec"])
            if min(i0a, i0c, ba, bc) <= 0.0:
                errors.append({"code": cls.CODE, "subcode": "TAFEL_INVALID_INPUT", "message": "i0 and Tafel slopes beta must be > 0"})
            else:
                e_corr = (bc * e0a + ba * e0c + ba * bc * math.log10(i0c / i0a)) / (ba + bc)
                log10_icorr = (ba * math.log10(i0a) + bc * math.log10(i0c) + (e0c - e0a)) / (ba + bc)
                i_corr = 10.0 ** log10_icorr
                metrics["tafel"] = {"E_corr_V": e_corr, "i_corr_A_cm2": i_corr}
                if "claimed_E_corr_V" in tf and _rel_err(float(tf["claimed_E_corr_V"]), e_corr) > tol:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "TAFEL_ECORR_MISMATCH",
                        "message": f"Tafel E_corr mismatch: claimed={tf['claimed_E_corr_V']}, expected={e_corr:.6f} V (check log10 vs ln)",
                    })
                if "claimed_i_corr_A_cm2" in tf and _rel_err(float(tf["claimed_i_corr_A_cm2"]), i_corr) > tol:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "TAFEL_ICORR_MISMATCH",
                        "message": f"Tafel i_corr mismatch: claimed={tf['claimed_i_corr_A_cm2']}, expected={i_corr:.6e} A/cm^2",
                    })

        # --- Sub-check C: DNV-RP-B401 Sacrificial Anode CP ---
        if "cp_anode" in spec and spec["cp_anode"] is not None:
            cp = spec["cp_anode"]
            ac = float(cp["A_c_m2"])
            fcm = float(cp.get("f_cm", 1.0))
            icm = float(cp["i_cm_A_m2"])
            tf_yr = float(cp["t_f_yr"])
            u = float(cp["u_util"])
            eps = float(cp["eps_Ah_kg"])
            if min(ac, fcm, icm, tf_yr, u, eps) <= 0.0 or u > 1.0:
                errors.append({"code": cls.CODE, "subcode": "CP_INVALID_INPUT", "message": "Invalid CP anode parameters"})
            else:
                I_cm = ac * fcm * icm
                M_a = (I_cm * tf_yr * 8760.0) / (u * eps)
                cpm: Dict[str, Any] = {"I_cm_A": I_cm, "M_a_kg": M_a}

                if all(k in cp for k in ("rho_w_ohm_m", "L_m", "r_m", "delta_E_V")):
                    rho_w = float(cp["rho_w_ohm_m"])
                    L = float(cp["L_m"])
                    r = float(cp["r_m"])
                    dE = float(cp["delta_E_V"])
                    R_a = (rho_w / (2.0 * math.pi * L)) * (math.log(4.0 * L / r) - 1.0)
                    I_a = dE / R_a
                    cpm.update({"R_a_ohm": R_a, "I_a_A": I_a})
                    if "m_anode_kg" in cp:
                        n_mass = math.ceil(M_a / float(cp["m_anode_kg"]))
                        n_curr = math.ceil(I_cm / I_a)
                        cpm["N_gov"] = max(n_mass, n_curr)

                metrics["cp_anode"] = cpm
                for ckey, mkey in [
                    ("claimed_I_cm_A", "I_cm_A"),
                    ("claimed_M_a_kg", "M_a_kg"),
                    ("claimed_R_a_ohm", "R_a_ohm"),
                    ("claimed_I_a_A", "I_a_A"),
                ]:
                    if ckey in cp and mkey in cpm and _rel_err(float(cp[ckey]), cpm[mkey]) > tol:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": f"CP_{mkey.upper()}_MISMATCH",
                            "message": f"DNV-RP-B401 {mkey} mismatch: claimed={cp[ckey]}, expected={cpm[mkey]:.6f}",
                        })
                if "claimed_N_gov" in cp and "N_gov" in cpm and int(cp["claimed_N_gov"]) != cpm["N_gov"]:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "CP_ANODE_COUNT_MISMATCH",
                        "message": f"Anode count mismatch: claimed={cp['claimed_N_gov']}, expected={cpm['N_gov']}",
                    })

        return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": metrics}


# =============================================================================
# 3. Exact Integer Hungarian (Kuhn-Munkres) & 0-1 Knapsack DP Certifier
# =============================================================================

class ExactHungarianKnapsackCertifier:
    """Exact integer combinatorial certifier for Linear Assignment & 0-1 Knapsack."""

    CODE = "WAVE70_HUNGARIAN_KNAPSACK_FAIL"

    @staticmethod
    def solve_hungarian_exact(cost_matrix: Sequence[Sequence[int]], maximize: bool = False) -> Dict[str, Any]:
        """Exact O(n^3) integer Kuhn-Munkres / Jonker-Volgenant returning primal match + dual (u, v)."""
        n = len(cost_matrix)
        if n == 0 or any(len(row) != n for row in cost_matrix):
            raise ValueError("Cost matrix must be non-empty square")
        for row in cost_matrix:
            for v in row:
                if isinstance(v, bool) or not isinstance(v, int):
                    raise ValueError("Hungarian cost matrix requires exact integer entries")

        sign = -1 if maximize else 1
        c = [[sign * cost_matrix[i][j] for j in range(n)] for i in range(n)]
        max_abs = max(abs(val) for row in c for val in row)
        INF = (max_abs + 1) * (n + 2) * 4 + 1000

        # 1-indexed arrays
        u = [0] * (n + 1)
        v = [0] * (n + 1)
        p = [0] * (n + 1)
        way = [0] * (n + 1)

        for i in range(1, n + 1):
            p[0] = i
            j0 = 0
            minv = [INF] * (n + 1)
            used = [False] * (n + 1)
            while True:
                used[j0] = True
                i0 = p[j0]
                delta = INF
                j1 = 0
                for j in range(1, n + 1):
                    if not used[j]:
                        cur = c[i0 - 1][j - 1] - u[i0] - v[j]
                        if cur < minv[j]:
                            minv[j] = cur
                            way[j] = j0
                        if minv[j] < delta:
                            delta = minv[j]
                            j1 = j
                for j in range(n + 1):
                    if used[j]:
                        u[p[j]] += delta
                        v[j] -= delta
                    else:
                        minv[j] -= delta
                j0 = j1
                if p[j0] == 0:
                    break
            while True:
                j1 = way[j0]
                p[j0] = p[j1]
                j0 = j1
                if j0 == 0:
                    break

        match = [-1] * n
        for j in range(1, n + 1):
            match[p[j] - 1] = j - 1

        u_out = [sign * u[i] for i in range(1, n + 1)]
        v_out = [sign * v[j] for j in range(1, n + 1)]
        total_cost = sum(cost_matrix[i][match[i]] for i in range(n))
        dual_obj = sum(u_out) + sum(v_out)

        # Self-verify primal-dual certificate
        assert sorted(match) == list(range(n)), "Non-bijective match"
        assert total_cost == dual_obj, f"Non-zero duality gap: {total_cost} != {dual_obj}"
        for i in range(n):
            for j in range(n):
                if not maximize:
                    assert u_out[i] + v_out[j] <= cost_matrix[i][j]
                else:
                    assert u_out[i] + v_out[j] >= cost_matrix[i][j]

        return {"match": match, "total_cost": total_cost, "u": u_out, "v": v_out, "dual_obj": dual_obj}

    @staticmethod
    def solve_knapsack_01_exact(weights: Sequence[int], values: Sequence[int], capacity: int) -> Dict[str, Any]:
        """Exact O(nW) integer 0-1 Knapsack DP + exact Fraction Dantzig LP upper bound."""
        n = len(weights)
        if n != len(values) or n == 0 or capacity < 0 or isinstance(capacity, bool):
            raise ValueError("Invalid knapsack inputs")
        for w, v in zip(weights, values):
            if isinstance(w, bool) or isinstance(v, bool) or not isinstance(w, int) or not isinstance(v, int) or w <= 0 or v < 0:
                raise ValueError("Knapsack weights must be positive ints and values non-negative ints")

        dp = [[0] * (capacity + 1) for _ in range(n + 1)]
        for i in range(1, n + 1):
            wi = weights[i - 1]
            vi = values[i - 1]
            prev = dp[i - 1]
            curr = dp[i]
            for cap in range(capacity + 1):
                best = prev[cap]
                if wi <= cap:
                    cand = prev[cap - wi] + vi
                    if cand > best:
                        best = cand
                curr[cap] = best

        selected: List[int] = []
        rem = capacity
        for i in range(n, 0, -1):
            if dp[i][rem] != dp[i - 1][rem]:
                selected.append(i - 1)
                rem -= weights[i - 1]
        selected.reverse()

        opt_val = dp[n][capacity]
        opt_wt = sum(weights[i] for i in selected)
        assert opt_wt <= capacity and sum(values[i] for i in selected) == opt_val

        # Exact rational fractional LP bound
        order = sorted(range(n), key=lambda idx: Fraction(values[idx], weights[idx]), reverse=True)
        lp_rem = Fraction(capacity)
        lp_val = Fraction(0)
        for idx in order:
            w_f = Fraction(weights[idx])
            v_f = Fraction(values[idx])
            if w_f <= lp_rem:
                lp_val += v_f
                lp_rem -= w_f
            else:
                lp_val += v_f * (lp_rem / w_f)
                break

        return {
            "optimal_value": opt_val,
            "selected": selected,
            "total_weight": opt_wt,
            "lp_upper_bound_exact": lp_val,
            "lp_upper_bound_float": float(lp_val),
        }

    @classmethod
    def verify(cls, spec: Dict[str, Any]) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        metrics: Dict[str, Any] = {}

        # --- Sub-check A: Hungarian Assignment ---
        if "hungarian" in spec and spec["hungarian"] is not None:
            hg = spec["hungarian"]
            try:
                C = hg["cost_matrix"]
                maximize = bool(hg.get("maximize", False))
                sol = cls.solve_hungarian_exact(C, maximize=maximize)
                metrics["hungarian"] = sol
                n = len(C)

                if "claimed_match" in hg:
                    cm = [int(x) for x in hg["claimed_match"]]
                    if len(cm) != n or sorted(cm) != list(range(n)):
                        errors.append({
                            "code": cls.CODE,
                            "subcode": "HUNGARIAN_NOT_BIJECTION",
                            "message": f"Claimed match {cm} is not a valid bijection on 0..{n-1}",
                        })
                    else:
                        c_cost = sum(C[i][cm[i]] for i in range(n))
                        if c_cost != sol["total_cost"]:
                            errors.append({
                                "code": cls.CODE,
                                "subcode": "HUNGARIAN_SUBOPTIMAL_MATCH",
                                "message": f"Claimed match cost={c_cost} is suboptimal vs exact dual-certified optimum={sol['total_cost']}",
                            })
                if "claimed_cost" in hg and int(hg["claimed_cost"]) != sol["total_cost"]:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "HUNGARIAN_COST_MISMATCH",
                        "message": f"Claimed cost={hg['claimed_cost']} != exact optimum={sol['total_cost']}",
                    })
            except Exception as exc:
                errors.append({"code": cls.CODE, "subcode": "HUNGARIAN_ERROR", "message": str(exc)})

        # --- Sub-check B: 0-1 Knapsack ---
        if "knapsack" in spec and spec["knapsack"] is not None:
            ks = spec["knapsack"]
            try:
                weights = ks["weights"]
                values = ks["values"]
                cap = int(ks["capacity"])
                sol_k = cls.solve_knapsack_01_exact(weights, values, cap)
                metrics["knapsack"] = {
                    "optimal_value": sol_k["optimal_value"],
                    "selected": sol_k["selected"],
                    "total_weight": sol_k["total_weight"],
                    "lp_upper_bound": sol_k["lp_upper_bound_float"],
                }

                if "claimed_selected" in ks:
                    csel = [int(x) for x in ks["claimed_selected"]]
                    if len(csel) != len(set(csel)) or any(x < 0 or x >= len(weights) for x in csel):
                        errors.append({"code": cls.CODE, "subcode": "KNAPSACK_INVALID_SELECTION", "message": f"Invalid or duplicate indices in {csel}"})
                    else:
                        wt = sum(weights[i] for i in csel)
                        val = sum(values[i] for i in csel)
                        if wt > cap:
                            errors.append({
                                "code": cls.CODE,
                                "subcode": "KNAPSACK_CAPACITY_EXCEEDED",
                                "message": f"Claimed selection weight={wt} exceeds capacity={cap}",
                            })
                        elif val != sol_k["optimal_value"]:
                            errors.append({
                                "code": cls.CODE,
                                "subcode": "KNAPSACK_SUBOPTIMAL_SELECTION",
                                "message": f"Claimed selection value={val} < exact 0-1 optimum={sol_k['optimal_value']}",
                            })
                if "claimed_value" in ks and int(ks["claimed_value"]) != sol_k["optimal_value"]:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "KNAPSACK_VALUE_MISMATCH",
                        "message": f"Claimed 0-1 value={ks['claimed_value']} != exact optimum={sol_k['optimal_value']} (LP bound={sol_k['lp_upper_bound_float']:.4f})",
                    })
            except Exception as exc:
                errors.append({"code": cls.CODE, "subcode": "KNAPSACK_ERROR", "message": str(exc)})

        return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": metrics}


# =============================================================================
# Unified Wave 70 Guard Runner
# =============================================================================

def run_wave70_snow_corrosion_hungarian_guard(
    snow_punching_spec: Optional[Dict[str, Any]] = None,
    corrosion_cp_spec: Optional[Dict[str, Any]] = None,
    hungarian_knapsack_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run all provided Wave 70 (v10.56) deterministic verifiers and aggregate errors."""
    all_errors: List[Dict[str, Any]] = []
    sub_metrics: Dict[str, Any] = {}

    if snow_punching_spec is not None:
        r_sp = SnowPunchingShearVerifier.verify(snow_punching_spec)
        sub_metrics["snow_punching"] = r_sp["metrics"]
        all_errors.extend(r_sp["blocking_errors"])

    if corrosion_cp_spec is not None:
        r_cp = CorrosionCathodicVerifier.verify(corrosion_cp_spec)
        sub_metrics["corrosion_cp"] = r_cp["metrics"]
        all_errors.extend(r_cp["blocking_errors"])

    if hungarian_knapsack_spec is not None:
        r_hk = ExactHungarianKnapsackCertifier.verify(hungarian_knapsack_spec)
        sub_metrics["hungarian_knapsack"] = r_hk["metrics"]
        all_errors.extend(r_hk["blocking_errors"])

    return {
        "passed": len(all_errors) == 0,
        "blocking_errors": all_errors,
        "metrics": sub_metrics,
    }


# =============================================================================
# Built-In Verification Selftest (Clean + Adversarial Sabotage)
# =============================================================================

def _run_selftests() -> None:
    # 1. Clean Snow + ACI 318-19 Punching Shear
    sp_clean = {
        "snow": {
            "edition": "7-22",
            "pg_psf": 30.0,
            "Ce": 1.0,
            "Ct": 1.14,
            "W2": 0.55,
            "lu_ft": 100.0,
            "ho_ft": 10.0,
            "drift_type": "leeward",
            "claimed_pf_psf": 23.94,
            "claimed_gamma_pcf": 17.90,
            "claimed_hd_ft": 3.7628,
            "claimed_pd_psf": 67.35,
            "claimed_p_max_psf": 91.29,
        },
        "punching": {
            "c1_mm": 400.0,
            "c2_mm": 600.0,
            "d_mm": 320.0,
            "fc_MPa": 35.0,
            "lambda": 1.0,
            "location": "interior",
            "claimed_b0_mm": 3280.0,
            "claimed_lambda_s": 0.936586,
            "claimed_Vc_kN": 1919.20,
            "claimed_phi_Vc_kN": 1439.40,
        },
    }

    # 2. Clean Corrosion (ASTM G102 + Tafel + DNV-RP-B401)
    cp_clean = {
        "faraday": {
            "M_g_mol": 55.845,
            "n_valence": 2,
            "rho_g_cm3": 7.874,
            "i_corr_uA_cm2": 10.0,
            "claimed_CR_mm_yr": 0.115906,
            "claimed_MR_g_m2_d": 2.500384,
        },
        "tafel": {
            "E0_a_V": -0.440,
            "i0_a_A_cm2": 1e-6,
            "beta_a_V_dec": 0.060,
            "E0_c_V": 0.000,
            "i0_c_A_cm2": 1e-5,
            "beta_c_V_dec": 0.120,
            "claimed_E_corr_V": -0.253333,
            "claimed_i_corr_A_cm2": 1.291550e-3,
        },
        "cp_anode": {
            "A_c_m2": 500.0,
            "f_cm": 1.0,
            "i_cm_A_m2": 0.070,
            "t_f_yr": 25.0,
            "u_util": 0.90,
            "eps_Ah_kg": 2000.0,
            "rho_w_ohm_m": 0.25,
            "L_m": 1.5,
            "r_m": 0.08,
            "delta_E_V": 0.25,
            "m_anode_kg": 40.0,
            "claimed_I_cm_A": 35.0,
            "claimed_M_a_kg": 4258.3333,
            "claimed_R_a_ohm": 0.087999,
            "claimed_I_a_A": 2.8409,
            "claimed_N_gov": 107,
        },
    }

    # 3. Clean Exact Hungarian (5x5) + 0-1 Knapsack (8 items, W=50)
    C_5x5 = [
        [9, 10, 12, 18, 25],
        [8, 9, 11, 16, 22],
        [7, 10, 10, 14, 20],
        [6, 11, 13, 12, 18],
        [1, 20, 22, 24, 30],
    ]
    w_ks = [10, 18, 15, 22, 12, 25, 16, 20]
    v_ks = [30, 52, 42, 60, 32, 66, 40, 48]
    hk_clean = {
        "hungarian": {
            "cost_matrix": C_5x5,
            "claimed_match": [2, 1, 4, 3, 0],
            "claimed_cost": 54,
        },
        "knapsack": {
            "weights": w_ks,
            "values": v_ks,
            "capacity": 50,
            "claimed_selected": [0, 1, 3],
            "claimed_value": 142,
        },
    }

    res_clean = run_wave70_snow_corrosion_hungarian_guard(sp_clean, cp_clean, hk_clean)
    assert res_clean["passed"], f"Clean Wave 70 failed: {res_clean['blocking_errors']}"

    # 4. Adversarial Sabotage Tests (all 3 must be caught)
    sp_sab = {
        "snow": {
            "edition": "7-22",
            "pg_psf": 30.0,
            "Ce": 1.0,
            "Ct": 1.14,
            "claimed_pf_psf": 34.20,  # omitted 0.7 factor (+42.86%)
        },
        "punching": {
            "c1_mm": 400.0,
            "c2_mm": 600.0,
            "d_mm": 320.0,
            "fc_MPa": 35.0,
            "claimed_b0_mm": 2000.0,      # forgot +4d
            "claimed_phi_Vc_kN": 1536.86, # omitted ACI 318-19 lambda_s
        },
    }
    cp_sab = {
        "faraday": {
            "M_g_mol": 55.845,
            "n_valence": 2,
            "rho_g_cm3": 7.874,
            "i_corr_uA_cm2": 10.0,
            "claimed_CR_mm_yr": 0.077270,  # wrong valence n=3 (-33.33%)
        },
        "cp_anode": {
            "A_c_m2": 500.0,
            "f_cm": 1.0,
            "i_cm_A_m2": 0.070,
            "t_f_yr": 25.0,
            "u_util": 0.90,
            "eps_Ah_kg": 2000.0,
            "claimed_M_a_kg": 3832.50,  # omitted utilization u (-10%)
        },
    }
    hk_sab = {
        "hungarian": {
            "cost_matrix": C_5x5,
            "claimed_match": [0, 1, 2, 3, 4],  # greedy suboptimal (cost=70 vs 54)
            "claimed_cost": 70,
        },
        "knapsack": {
            "weights": w_ks,
            "values": v_ks,
            "capacity": 50,
            "claimed_selected": [0, 1, 3, 4],  # weight=62 > 50
            "claimed_value": 143,              # fractional LP floor instead of 142
        },
    }
    res_sab = run_wave70_snow_corrosion_hungarian_guard(sp_sab, cp_sab, hk_sab)
    sab_codes = {e["code"] for e in res_sab["blocking_errors"]}
    expected_codes = {
        "WAVE70_SNOW_PUNCHING_FAIL",
        "WAVE70_CORROSION_CP_FAIL",
        "WAVE70_HUNGARIAN_KNAPSACK_FAIL",
    }
    assert not res_sab["passed"]
    assert expected_codes <= sab_codes, f"Missing sabotage codes: {expected_codes - sab_codes}"

    print(
        f"WAVE 70 (v10.56) SELFTEST PASSED: "
        f"clean=PASS, hungarian_opt=54(gap=0), knapsack_opt=142(LP=143.09), "
        f"sabotage_caught={len(sab_codes)}/3 ({len(res_sab['blocking_errors'])} sub-traps)"
    )


if __name__ == "__main__":
    _run_selftests()
