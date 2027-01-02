"""APEX-HERMES v10.13 — Wave 28:
1. API 520/521 Process Safety & Compressible Fanno Flow Verifier
2. Power Systems Safety Verifier (IEEE 1584-2018, IEEE 519-2022, IEC 60909-0)
3. Adaptive Pareto Budget Controller (DeepConf 2508.15260, EAT 2509.26522v3,
   SEVRA 2606.19808v1, Lagrangian CPO 2604.14853v1)

Zero non-stdlib dependencies; pure deterministic verification.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. API 520/521 Process Safety & Compressible Fanno Flow Verifier
# ---------------------------------------------------------------------------


class Api520521ProcessSafetyVerifier:
    """Deterministic API 520 Part I (10th ed.), API 521 pool fire, and Fanno flow."""

    @staticmethod
    def gas_c_si(k: float) -> float:
        if k <= 1.0 + 1e-9:
            return 0.0239
        return 0.03948 * math.sqrt(k * (2.0 / (k + 1.0)) ** ((k + 1.0) / (k - 1.0)))

    @staticmethod
    def critical_pressure_ratio(k: float) -> float:
        if k <= 1.0 + 1e-9:
            return math.exp(-0.5)
        return (2.0 / (k + 1.0)) ** (k / (k - 1.0))

    @classmethod
    def api520_gas_sizing_si(
        cls,
        W_kg_h: float,
        k: float,
        T_K: float,
        Z: float,
        M_kg_kmol: float,
        P_set_kPag: float,
        overpressure_frac: float = 0.10,
        P_atm_kPa: float = 101.325,
        P2_kPaa: float = 101.325,
        Kd: float = 0.975,
        Kb: float = 1.0,
        Kc: float = 1.0,
    ) -> Dict[str, Any]:
        if W_kg_h <= 0 or T_K <= 0 or Z <= 0 or M_kg_kmol <= 0 or P_set_kPag <= 0:
            return {"valid": False, "error": "non_positive_gas_sizing_input"}

        P1_gauge = P_set_kPag * (1.0 + overpressure_frac)
        P1_abs = P1_gauge + P_atm_kPa
        if P2_kPaa >= P1_abs:
            return {"valid": False, "error": "backpressure_exceeds_relieving_pressure"}

        r = P2_kPaa / P1_abs
        r_c = cls.critical_pressure_ratio(k)
        C_si = cls.gas_c_si(k)

        # Critical equation area (mm^2)
        A_crit_mm2 = (W_kg_h / (C_si * Kd * P1_abs * Kb * Kc)) * math.sqrt((T_K * Z) / M_kg_kmol)

        if r <= r_c:
            regime = "critical"
            A_req_mm2 = A_crit_mm2
            F2 = None
            subcrit_trap_err_pct = 0.0
        else:
            regime = "subcritical"
            F2 = math.sqrt((k / (k - 1.0)) * (r ** (2.0 / k)) * ((1.0 - r ** ((k - 1.0) / k)) / (1.0 - r)))
            A_req_mm2 = (17.9 * W_kg_h / (F2 * Kd * Kc)) * math.sqrt((T_K * Z) / (M_kg_kmol * P1_abs * (P1_abs - P2_kPaa)))
            subcrit_trap_err_pct = (A_crit_mm2 - A_req_mm2) / A_req_mm2 * 100.0

        # Quantify gauge-vs-absolute pressure trap on critical sizing
        A_gauge_wrong = (W_kg_h / (C_si * Kd * P1_gauge * Kb * Kc)) * math.sqrt((T_K * Z) / M_kg_kmol)
        gauge_trap_err_pct = (A_gauge_wrong - A_crit_mm2) / A_crit_mm2 * 100.0

        return {
            "valid": True,
            "regime": regime,
            "P1_kPaa": round(P1_abs, 4),
            "r": round(r, 6),
            "r_c": round(r_c, 6),
            "C_si": round(C_si, 6),
            "F2": round(F2, 6) if F2 is not None else None,
            "A_req_mm2": round(A_req_mm2, 4),
            "subcritical_choked_trap_err_pct": round(subcrit_trap_err_pct, 2),
            "gauge_pressure_trap_err_pct": round(gauge_trap_err_pct, 2),
        }

    @staticmethod
    def api520_liquid_kv_10th(Re: float) -> Dict[str, Any]:
        if Re <= 0:
            return {"valid": False, "error": "non_positive_reynolds"}
        kv = (1.0 + 170.0 / Re) ** (-0.5)
        omitting_kv_err_pct = (kv - 1.0) * 100.0  # A_wrong / A_true - 1 = kv - 1
        return {
            "valid": True,
            "Re": round(Re, 4),
            "Kv_10th": round(kv, 6),
            "below_re80_warning": Re <= 80.0,
            "omitting_kv_undersize_pct": round(omitting_kv_err_pct, 2),
        }

    @staticmethod
    def api521_pool_fire_si(
        A_w_m2: float,
        F: float = 1.0,
        adequate_drainage: bool = True,
    ) -> Dict[str, Any]:
        if A_w_m2 <= 0 or F <= 0:
            return {"valid": False, "error": "non_positive_wetted_area_or_F"}
        C_prime = 43200.0 if adequate_drainage else 70900.0
        Q_W = C_prime * F * (A_w_m2 ** 0.82)
        Q_linear_wrong = C_prime * F * A_w_m2
        linear_trap_pct = (Q_linear_wrong - Q_W) / Q_W * 100.0
        return {
            "valid": True,
            "Q_kW": round(Q_W / 1000.0, 4),
            "linear_area_trap_overdesign_pct": round(linear_trap_pct, 2),
            "inadequate_drainage_multiplier": round(70900.0 / 43200.0, 4),
        }

    @staticmethod
    def fanno_4fLstar_D(M: float, gamma: float = 1.4) -> float:
        if M <= 0 or gamma <= 1.0:
            raise ValueError("M must be > 0 and gamma > 1")
        term1 = (1.0 - M * M) / (gamma * M * M)
        term2 = ((gamma + 1.0) / (2.0 * gamma)) * math.log(
            ((gamma + 1.0) * M * M) / (2.0 + (gamma - 1.0) * M * M)
        )
        return round(term1 + term2, 6)


# ---------------------------------------------------------------------------
# 2. Power Systems Safety Verifier (IEEE 1584-2018, IEEE 519-2022, IEC 60909-0)
# ---------------------------------------------------------------------------


class PowerSystemsSafetyVerifier:
    """Deterministic industrial electrical safety & harmonic compliance checks."""

    @staticmethod
    def iec60909_short_circuit(
        Un_kV: float,
        Zk_ohm: float,
        R_over_X: float,
        lv_plus10_tol: bool = False,
        method_b: bool = False,
    ) -> Dict[str, Any]:
        if Un_kV <= 0 or Zk_ohm <= 0 or R_over_X < 0:
            return {"valid": False, "error": "invalid_short_circuit_inputs"}
        is_lv = Un_kV <= 1.0
        c_max = 1.10 if (not is_lv or lv_plus10_tol) else 1.05
        Ikss_kA = (c_max * Un_kV) / (math.sqrt(3.0) * Zk_ohm)
        kappa = 1.02 + 0.98 * math.exp(-3.0 * R_over_X)
        if method_b:
            cap = 1.8 if is_lv else 2.0
            kappa_eff = min(1.15 * kappa, cap)
        else:
            kappa_eff = kappa
        ip_kA = kappa_eff * math.sqrt(2.0) * Ikss_kA
        sym_peak_wrong_kA = math.sqrt(2.0) * Ikss_kA
        missing_kappa_err_pct = (sym_peak_wrong_kA - ip_kA) / ip_kA * 100.0
        return {
            "valid": True,
            "c_max": c_max,
            "Ikss_kA": round(Ikss_kA, 4),
            "kappa": round(kappa_eff, 4),
            "ip_kA": round(ip_kA, 4),
            "missing_kappa_underestimate_pct": round(missing_kappa_err_pct, 2),
        }

    @staticmethod
    def ieee519_2022_harmonic_audit(
        I_h_rss_A: float,
        I_1_A: float,
        I_L_max_demand_A: float,
        I_sc_A: float,
        is_generation: bool = False,
    ) -> Dict[str, Any]:
        if I_1_A <= 0 or I_L_max_demand_A <= 0 or I_sc_A <= 0 or I_h_rss_A < 0:
            return {"valid": False, "error": "invalid_harmonic_inputs"}
        ratio = I_sc_A / I_L_max_demand_A
        if is_generation or ratio < 20.0:
            tdd_limit_pct = 5.0
        elif ratio < 50.0:
            tdd_limit_pct = 8.0
        elif ratio < 100.0:
            tdd_limit_pct = 12.0
        elif ratio < 1000.0:
            tdd_limit_pct = 15.0
        else:
            tdd_limit_pct = 20.0

        tdd_pct = (I_h_rss_A / I_L_max_demand_A) * 100.0
        thd_i_pct = (I_h_rss_A / I_1_A) * 100.0
        thd_inflation_pct = (thd_i_pct - tdd_pct) / tdd_pct * 100.0 if tdd_pct > 0 else 0.0
        compliant = tdd_pct <= tdd_limit_pct
        false_fail_if_thd_used = compliant and (thd_i_pct > tdd_limit_pct)

        return {
            "valid": True,
            "Isc_IL_ratio": round(ratio, 3),
            "TDD_pct": round(tdd_pct, 3),
            "THD_I_pct": round(thd_i_pct, 3),
            "TDD_limit_pct": tdd_limit_pct,
            "compliant": compliant,
            "thd_vs_tdd_false_fail": false_fail_if_thd_used,
            "thd_inflation_pct": round(thd_inflation_pct, 2),
        }

    @staticmethod
    def ieee1584_2018_compliance_guard(
        V_oc_V: float,
        I_bf_kA: float,
        E_nom_cal_cm2: float,
        E_min_cal_cm2: float,
        T_nom_s: float,
        T_min_s: float,
        restricted_escape: bool = False,
        transformer_kVA: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Clause 4.5 governing energy max(E_nom, E_min), 2-s cutoff trap, and
        removed IEEE 1584-2002 <240V/<125kVA exemption guard.
        """
        E_gov = max(E_nom_cal_cm2, E_min_cal_cm2)
        governing_case = "reduced_Iarc_min" if E_min_cal_cm2 > E_nom_cal_cm2 else "nominal_Iarc"
        omitted_imin_err_pct = (E_nom_cal_cm2 - E_gov) / E_gov * 100.0 if E_gov > 0 else 0.0

        flags: List[str] = []
        if restricted_escape and (abs(T_nom_s - 2.0) < 1e-6 or abs(T_min_s - 2.0) < 1e-6):
            flags.append("TWO_SEC_CUTOFF_INVALID_IN_RESTRICTED_ESCAPE")
        if V_oc_V <= 240.0 and transformer_kVA is not None and transformer_kVA < 125.0 and I_bf_kA >= 2.0:
            flags.append("STALE_2002_125KVA_EXEMPTION_REMOVED_IN_2018")

        return {
            "E_governing_cal_cm2": round(E_gov, 4),
            "governing_case": governing_case,
            "omitted_imin_underestimate_pct": round(omitted_imin_err_pct, 2),
            "exceeds_afb_1_2_cal": E_gov >= 1.2,
            "flags": flags,
            "compliant_method": len(flags) == 0,
        }


# ---------------------------------------------------------------------------
# 3. Adaptive Pareto Budget Controller (DeepConf, EAT, SEVRA, Lagrangian CPO)
# ---------------------------------------------------------------------------


class AdaptiveParetoBudgetController:
    """Pure-Python 2025-2026 test-time scaling & early-exit Pareto controller."""

    @staticmethod
    def deepconf_early_stop(
        token_confs: Sequence[float],
        warmup_scores: Sequence[float],
        eta: float = 10.0,
        group_frac: float = 0.10,
    ) -> Dict[str, Any]:
        """DeepConf (arXiv:2508.15260): Bottom-group local confidence abort."""
        if not token_confs or not warmup_scores:
            return {"abort": False, "lgc": 1.0, "threshold": 0.0}
        k = max(1, int(math.ceil(len(token_confs) * group_frac)))
        lowest_group = sorted(token_confs)[:k]
        lgc = sum(lowest_group) / len(lowest_group)

        ws = sorted(warmup_scores)
        pct = max(0.0, min(100.0, 100.0 - eta))
        idx = int(round((pct / 100.0) * (len(ws) - 1)))
        threshold = ws[idx]
        return {
            "abort": lgc < threshold,
            "lgc": round(lgc, 6),
            "threshold": round(threshold, 6),
        }

    @staticmethod
    def eat_entropy_ema_exit(
        entropies: Sequence[float],
        alpha: float = 0.2,
        delta: float = 0.01,
        min_steps: int = 3,
    ) -> Dict[str, Any]:
        """EAT (arXiv:2509.26522v3): Zero-training EMA variance early exit."""
        if not entropies:
            return {"early_exit": False, "exit_step": None, "final_var": 0.0}
        m = float(entropies[0])
        v = 0.0
        for step, h in enumerate(entropies[1:], start=2):
            diff = float(h) - m
            m = (1.0 - alpha) * m + alpha * float(h)
            v = (1.0 - alpha) * v + alpha * (diff * diff)
            if step >= min_steps and v < delta:
                return {"early_exit": True, "exit_step": step, "final_var": round(v, 6)}
        return {"early_exit": False, "exit_step": None, "final_var": round(v, 6)}

    @staticmethod
    def sevra_selective_verify_gate(
        truncated: bool,
        finalizer_used: bool,
        realized_tokens: int,
        max_tokens: int,
        base_conf: float,
        tau: float = 0.55,
    ) -> Dict[str, Any]:
        """SEVRA (arXiv:2606.19808v1): Serving-layer selective verification gate.
        Avoids harmful flips on high-confidence complete answers.
        """
        util = realized_tokens / max(1, max_tokens)
        score = (
            (0.45 if truncated else 0.0)
            + (0.20 if finalizer_used else 0.0)
            + 0.25 * max(0.0, min(1.0, util - 0.70) / 0.30)
            + 0.45 * max(0.0, 1.0 - base_conf)
        )
        return {
            "invoke_verify": score >= tau,
            "recoverability_score": round(score, 4),
            "tau": tau,
        }

    @staticmethod
    def lagrangian_budget_dispatch(
        acc_matrix: Sequence[Sequence[float]],
        cost_matrix: Sequence[Sequence[float]],
        target_avg_budget: float,
        iters: int = 40,
    ) -> Dict[str, Any]:
        """Constrained Policy Optimization (arXiv:2604.14853v1):
        Bisection over shadow price lambda >= 0 solving
        b*(x_i; lambda) = argmax_b [Acc(i, b) - lambda * Cost(i, b)].
        """
        n = len(acc_matrix)
        if n == 0:
            return {"lambda_star": 0.0, "avg_cost": 0.0, "avg_acc": 0.0, "chosen_indices": []}

        def _eval(lam: float) -> Tuple[float, float, List[int]]:
            chosen: List[int] = []
            tot_c = 0.0
            tot_a = 0.0
            for accs, costs in zip(acc_matrix, cost_matrix):
                best_idx = max(range(len(accs)), key=lambda j: accs[j] - lam * costs[j])
                chosen.append(best_idx)
                tot_c += costs[best_idx]
                tot_a += accs[best_idx]
            return tot_c / n, tot_a / n, chosen

        lo, hi = 0.0, 10.0
        for _ in range(iters):
            mid = 0.5 * (lo + hi)
            avg_c, _, _ = _eval(mid)
            if avg_c > target_avg_budget:
                lo = mid
            else:
                hi = mid
        avg_c, avg_a, chosen = _eval(hi)
        return {
            "lambda_star": round(hi, 6),
            "avg_cost": round(avg_c, 4),
            "avg_acc": round(avg_a, 4),
            "chosen_indices": chosen,
        }


# ---------------------------------------------------------------------------
# Self-Test Suite
# ---------------------------------------------------------------------------


def run_selftest() -> Dict[str, Any]:
    psv = Api520521ProcessSafetyVerifier()
    # Critical propane benchmark (ChemCapital)
    crit = psv.api520_gas_sizing_si(
        W_kg_h=12000.0, k=1.13, T_K=330.0, Z=0.85, M_kg_kmol=44.0,
        P_set_kPag=1000.0, overpressure_frac=0.10, P2_kPaa=150.0,
    )
    assert crit["valid"] and crit["regime"] == "critical" and abs(crit["A_req_mm2"] - 1032.54) < 1.0, crit

    # Subcritical air benchmark (r=0.85 > r_c=0.52828)
    sub = psv.api520_gas_sizing_si(
        W_kg_h=1000.0, k=1.40, T_K=300.0, Z=1.0, M_kg_kmol=28.97,
        P_set_kPag=816.977, overpressure_frac=0.10, P2_kPaa=850.0,
    )
    assert sub["valid"] and sub["regime"] == "subcritical" and abs(sub["subcritical_choked_trap_err_pct"] - (-26.67)) < 0.2, sub

    kv100 = psv.api520_liquid_kv_10th(100.0)
    assert kv100["valid"] and abs(kv100["omitting_kv_undersize_pct"] - (-39.14)) < 0.1, kv100

    fire = psv.api521_pool_fire_si(A_w_m2=37.1612, F=1.0, adequate_drainage=True)
    assert fire["valid"] and abs(fire["Q_kW"] - 837.45) < 0.1 and abs(fire["linear_area_trap_overdesign_pct"] - 91.7) < 0.2, fire

    fanno05 = psv.fanno_4fLstar_D(0.5, 1.4)
    assert abs(fanno05 - 1.0691) < 1e-3, fanno05

    # Power Systems
    pwr = PowerSystemsSafetyVerifier()
    sc = pwr.iec60909_short_circuit(Un_kV=11.0, Zk_ohm=0.4919, R_over_X=0.099, method_b=True)
    assert sc["valid"] and abs(sc["missing_kappa_underestimate_pct"] - (-50.0)) < 0.1, sc

    harm = pwr.ieee519_2022_harmonic_audit(I_h_rss_A=14.97, I_1_A=40.0, I_L_max_demand_A=100.0, I_sc_A=15000.0)
    assert harm["valid"] and harm["compliant"] and harm["thd_vs_tdd_false_fail"] and abs(harm["thd_inflation_pct"] - 150.0) < 0.1, harm

    arc = pwr.ieee1584_2018_compliance_guard(
        V_oc_V=480.0, I_bf_kA=45.0, E_nom_cal_cm2=2.769, E_min_cal_cm2=12.705,
        T_nom_s=0.0613, T_min_s=0.319, restricted_escape=False,
    )
    assert arc["governing_case"] == "reduced_Iarc_min" and abs(arc["omitted_imin_underestimate_pct"] - (-78.21)) < 0.1, arc
    arc_bad = pwr.ieee1584_2018_compliance_guard(
        V_oc_V=208.0, I_bf_kA=5.0, E_nom_cal_cm2=1.5, E_min_cal_cm2=1.8,
        T_nom_s=2.0, T_min_s=2.0, restricted_escape=True, transformer_kVA=75.0,
    )
    assert not arc_bad["compliant_method"] and len(arc_bad["flags"]) == 2, arc_bad

    # Adaptive Pareto Budget Controller
    ctrl = AdaptiveParetoBudgetController()
    dc = ctrl.deepconf_early_stop([0.92, 0.90, 0.41, 0.88, 0.91], warmup_scores=[0.70, 0.75, 0.80, 0.85, 0.90], eta=20.0)
    assert dc["abort"], dc
    eat = ctrl.eat_entropy_ema_exit([0.85, 0.30, 0.28, 0.27, 0.27, 0.27, 0.27, 0.27, 0.27, 0.27, 0.27], alpha=0.3, delta=0.02)
    assert eat["early_exit"] and eat["exit_step"] is not None, eat
    sev_skip = ctrl.sevra_selective_verify_gate(False, False, 1200, 8192, 0.92)
    sev_run = ctrl.sevra_selective_verify_gate(True, True, 8000, 8192, 0.45)
    assert (not sev_skip["invoke_verify"]) and sev_run["invoke_verify"]
    cpo = ctrl.lagrangian_budget_dispatch(
        acc_matrix=[[0.95, 0.96, 0.96], [0.40, 0.78, 0.88]],
        cost_matrix=[[1.0, 2.0, 4.0], [1.0, 2.0, 4.0]],
        target_avg_budget=2.5,
    )
    assert cpo["avg_cost"] <= 2.5 + 1e-6 and cpo["chosen_indices"] == [0, 2], cpo

    return {
        "wave": "wave28_psv_arcflash_pareto_v10_13",
        "status": "PASS",
        "api520_crit_mm2": crit["A_req_mm2"],
        "api520_sub_trap_pct": sub["subcritical_choked_trap_err_pct"],
        "api521_linear_trap_pct": fire["linear_area_trap_overdesign_pct"],
        "iec60909_kappa_trap_pct": sc["missing_kappa_underestimate_pct"],
        "ieee519_thd_inflation_pct": harm["thd_inflation_pct"],
        "ieee1584_imin_trap_pct": arc["omitted_imin_underestimate_pct"],
        "eat_exit_step": eat["exit_step"],
        "cpo_dispatch": cpo["chosen_indices"],
    }


if __name__ == "__main__":
    print("WAVE28_SELFTEST:", run_selftest())
