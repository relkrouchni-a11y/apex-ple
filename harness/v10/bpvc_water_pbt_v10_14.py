"""APEX-HERMES v10.14 — Wave 29:
1. ASME BPVC Sec. VIII Div. 1 (UG-27/UG-32/UG-99), Marin/Goodman/Neuber Fatigue & ISO 281 Bearings
2. Centrifugal Pump NPSHa (ANSI/HI 9.6.1), EPA CT Disinfection & Schiller-Naumann Settling
3. Decoupled PBT, LASSI-Verify Witness Chain (arXiv:2612.00686) & Conformal Consensus Gate (arXiv:2602.21368)

Zero non-stdlib dependencies; pure deterministic verification.
"""

from __future__ import annotations

import hashlib
import math
from collections import Counter
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. ASME BPVC Sec. VIII Div. 1, Marin/Goodman/Neuber Fatigue & ISO 281
# ---------------------------------------------------------------------------

MARIN_SURFACE_AB: Dict[str, Tuple[float, float]] = {
    "ground": (1.58, -0.085),
    "machined": (4.51, -0.265),
    "hot_rolled": (57.7, -0.718),
    "as_forged": (272.0, -0.995),
}

MARIN_RELIABILITY_KE: Dict[str, float] = {
    "50%": 1.000,
    "90%": 0.897,
    "95%": 0.868,
    "99%": 0.814,
    "99.9%": 0.753,
    "99.99%": 0.702,
}


class AsmeBpvcFatigueBearingVerifier:
    """Deterministic ASME VIII-1 pressure vessel, Marin/Goodman fatigue & ISO 281 verifier."""

    @staticmethod
    def ug27_cylindrical_shell(
        P_MPa: float,
        R_mm: float,
        CA_mm: float,
        S_MPa: float,
        E: float = 0.85,
    ) -> Dict[str, Any]:
        if P_MPa <= 0 or R_mm <= 0 or CA_mm < 0 or S_MPa <= 0 or not (0 < E <= 1.0):
            return {"valid": False, "error": "invalid_ug27_inputs"}
        R_corr = R_mm + CA_mm
        denom_hoop = S_MPa * E - 0.6 * P_MPa
        if denom_hoop <= 0:
            return {"valid": False, "error": "pressure_exceeds_material_limit"}
        t_hoop = (P_MPa * R_corr) / denom_hoop
        t_long = (P_MPa * R_corr) / (2.0 * S_MPa * E + 0.4 * P_MPa)
        thin_wall_ok = (t_hoop <= 0.5 * R_corr) and (P_MPa <= 0.385 * S_MPa * E)
        t_nom = t_hoop + CA_mm

        # Trap 1: omitting joint efficiency E (assuming E=1.0)
        t_no_E = (P_MPa * R_corr) / (S_MPa * 1.0 - 0.6 * P_MPa)
        omitting_E_pct = (t_no_E - t_hoop) / t_hoop * 100.0
        # Trap 2: omitting corrosion allowance completely from nominal thickness
        omitting_CA_nom_pct = (t_hoop - t_nom) / t_nom * 100.0

        return {
            "valid": True,
            "R_corr_mm": round(R_corr, 4),
            "t_hoop_mm": round(t_hoop, 4),
            "t_long_mm": round(t_long, 4),
            "t_nom_mm": round(t_nom, 4),
            "thin_wall_ok": thin_wall_ok,
            "omitting_E_trap_pct": round(omitting_E_pct, 2),
            "omitting_CA_nom_trap_pct": round(omitting_CA_nom_pct, 2),
        }

    @staticmethod
    def ug99_hydrotest(
        MAWP_MPa: float,
        S_test_MPa: float,
        S_design_MPa: float,
    ) -> Dict[str, Any]:
        if MAWP_MPa <= 0 or S_test_MPa <= 0 or S_design_MPa <= 0:
            return {"valid": False, "error": "invalid_ug99_inputs"}
        lsr = S_test_MPa / S_design_MPa
        p_test = 1.3 * MAWP_MPa * lsr
        p_obsolete_1_5 = 1.5 * MAWP_MPa * lsr
        p_no_lsr = 1.3 * MAWP_MPa
        return {
            "valid": True,
            "LSR": round(lsr, 6),
            "P_test_MPa": round(p_test, 4),
            "obsolete_1_5_overpressure_pct": round((p_obsolete_1_5 - p_test) / p_test * 100.0, 2),
            "omitted_lsr_underpressure_pct": round((p_no_lsr - p_test) / p_test * 100.0, 2),
        }

    @staticmethod
    def marin_goodman_neuber(
        S_ut_MPa: float,
        S_y_MPa: float,
        d_mm: float,
        finish: str = "machined",
        reliability: str = "99%",
        load_type: str = "bending",
        sigma_a_MPa: float = 90.0,
        sigma_m_MPa: float = 60.0,
        Kt: float = 1.0,
        notch_r_mm: Optional[float] = None,
    ) -> Dict[str, Any]:
        if S_ut_MPa <= 0 or S_y_MPa <= 0 or d_mm <= 0:
            return {"valid": False, "error": "invalid_fatigue_inputs"}
        Se_prime = min(0.5 * S_ut_MPa, 700.0)
        a, b = MARIN_SURFACE_AB.get(finish, MARIN_SURFACE_AB["machined"])
        ka = min(1.0, a * (S_ut_MPa ** b))
        if d_mm <= 51.0:
            kb = 1.24 * (d_mm ** (-0.107))
        else:
            kb = 1.51 * (d_mm ** (-0.157))
        kb = min(1.0, kb)
        kc = {"bending": 1.0, "axial": 0.85, "torsion": 0.59}.get(load_type, 1.0)
        ke = MARIN_RELIABILITY_KE.get(reliability, 0.814)
        Se = ka * kb * kc * ke * Se_prime

        # Neuber notch sensitivity
        Kf = Kt
        q = 1.0
        if notch_r_mm is not None and notch_r_mm > 0 and Kt > 1.0:
            sut_kpsi = S_ut_MPa / 6.894757
            sqrt_a = 0.246 - 3.08e-3 * sut_kpsi + 1.51e-5 * (sut_kpsi ** 2) - 2.67e-8 * (sut_kpsi ** 3)
            r_in = notch_r_mm / 25.4
            q = 1.0 / (1.0 + sqrt_a / math.sqrt(r_in))
            Kf = 1.0 + q * (Kt - 1.0)

        n_goodman = 1.0 / (sigma_a_MPa / Se + sigma_m_MPa / S_ut_MPa)
        n_soderberg = 1.0 / (sigma_a_MPa / Se + sigma_m_MPa / S_y_MPa)
        omitting_marin_pct = (Se_prime - Se) / Se * 100.0

        return {
            "valid": True,
            "Se_prime_MPa": round(Se_prime, 3),
            "Se_MPa": round(Se, 3),
            "omitting_marin_overpredict_pct": round(omitting_marin_pct, 2),
            "Kf": round(Kf, 4),
            "q_neuber": round(q, 4),
            "n_goodman": round(n_goodman, 4),
            "n_soderberg": round(n_soderberg, 4),
            "goodman_safe": n_goodman >= 1.0,
        }

    @staticmethod
    def iso281_bearing_life(
        C_kN: float,
        P_kN: float,
        n_rpm: float,
        bearing_type: str = "roller",
    ) -> Dict[str, Any]:
        if C_kN <= 0 or P_kN <= 0 or n_rpm <= 0:
            return {"valid": False, "error": "invalid_bearing_inputs"}
        p = 3.0 if bearing_type == "ball" else (10.0 / 3.0)
        ratio = C_kN / P_kN
        l10_mrev = ratio ** p
        l10_hours = (1e6 / (60.0 * n_rpm)) * l10_mrev
        wrong_p3_err_pct = ((ratio ** 3.0) - l10_mrev) / l10_mrev * 100.0 if bearing_type == "roller" else 0.0
        return {
            "valid": True,
            "bearing_type": bearing_type,
            "exponent_p": round(p, 4),
            "L10_Mrev": round(l10_mrev, 4),
            "L10h_hours": round(l10_hours, 2),
            "wrong_p3_on_roller_err_pct": round(wrong_p3_err_pct, 2),
        }


# ---------------------------------------------------------------------------
# 2. Water Pumping (NPSHa), EPA CT Disinfection & Discrete Settling
# ---------------------------------------------------------------------------

EPA_BAFFLING_FACTORS: Dict[str, float] = {
    "unbaffled": 0.1,
    "poor": 0.3,
    "average": 0.5,
    "superior": 0.7,
    "plug_flow": 1.0,
}


class WaterPumpAndTreatmentVerifier:
    """Deterministic ANSI/HI 9.6.1 NPSHa, EPA CT disinfection, and Schiller-Naumann settling."""

    @staticmethod
    def _water_pv_kpa(T_C: float) -> float:
        # Antoine equation for water (1-100 C), mmHg -> kPa
        mmhg = 10.0 ** (8.07131 - 1730.63 / (233.426 + T_C))
        return mmhg * 0.13332237

    @staticmethod
    def _water_rho(T_C: float) -> float:
        # Accurate water density approximation 0-100 C (kg/m^3)
        return 999.84 + 0.0679 * T_C - 0.0091 * (T_C ** 2) + 0.0001001 * (T_C ** 3) - 1.12e-6 * (T_C ** 4) + 6.53e-9 * (T_C ** 5)

    @classmethod
    def npsha_cavitation_check(
        cls,
        T_C: float,
        elev_m: float,
        z_suction_m: float,
        hf_suction_m: float,
        npshr_m: float = 0.0,
        high_suction_energy: bool = False,
    ) -> Dict[str, Any]:
        g = 9.80665
        p_atm_kpa = 101.325 * ((1.0 - 2.25577e-5 * elev_m) ** 5.25588)
        pv_kpa = cls._water_pv_kpa(T_C)
        rho = cls._water_rho(T_C)
        npsha = ((p_atm_kpa - pv_kpa) * 1000.0) / (rho * g) + z_suction_m - hf_suction_m

        # Trap: omitting both vapor pressure Pv(T) and elevation (using 101.325 kPa & 1000 kg/m^3)
        npsha_naive = (101.325 * 1000.0) / (1000.0 * g) + z_suction_m - hf_suction_m
        naive_err_pct = (npsha_naive - npsha) / npsha * 100.0 if npsha > 0 else 999.0

        req_margin = max(0.30 * npshr_m, 1.5) if high_suction_energy else 0.0
        cavitation_safe = npsha >= (npshr_m + req_margin)

        return {
            "P_atm_kPa": round(p_atm_kpa, 3),
            "P_v_kPa": round(pv_kpa, 3),
            "rho_kg_m3": round(rho, 2),
            "NPSHa_m": round(npsha, 4),
            "NPSHa_naive_m": round(npsha_naive, 4),
            "naive_trap_overestimate_pct": round(naive_err_pct, 2),
            "cavitation_safe": cavitation_safe,
        }

    @staticmethod
    def epa_ct_disinfection(
        V_m3: float,
        Q_m3_h: float,
        C_out_mg_L: float,
        baffling_class: str = "poor",
        CT_required: float = 10.0,
    ) -> Dict[str, Any]:
        if V_m3 <= 0 or Q_m3_h <= 0 or C_out_mg_L < 0:
            return {"valid": False, "error": "invalid_ct_inputs"}
        bf = EPA_BAFFLING_FACTORS.get(baffling_class, 0.3)
        t_dt_min = V_m3 / (Q_m3_h / 60.0)
        t10_min = bf * t_dt_min
        ct_ach = C_out_mg_L * t10_min
        ct_plug_wrong = C_out_mg_L * t_dt_min
        plug_over_pct = (ct_plug_wrong - ct_ach) / ct_ach * 100.0 if ct_ach > 0 else 0.0
        return {
            "valid": True,
            "BF": bf,
            "T_DT_min": round(t_dt_min, 3),
            "T10_min": round(t10_min, 3),
            "CT_achieved": round(ct_ach, 3),
            "CT_required": CT_required,
            "compliant": ct_ach >= CT_required,
            "plug_flow_trap_overestimate_pct": round(plug_over_pct, 2),
        }

    @staticmethod
    def discrete_settling_stokes_vs_sn(
        d_mm: float,
        rho_s: float = 2650.0,
        rho_w: float = 998.2,
        mu_Pa_s: float = 1.002e-3,
    ) -> Dict[str, Any]:
        g = 9.80665
        d_m = d_mm / 1000.0
        v_stokes = (g * (rho_s - rho_w) * (d_m ** 2)) / (18.0 * mu_Pa_s)

        # Iterative Schiller-Naumann
        v = v_stokes
        re_p = 0.0
        for _ in range(60):
            re_p = max(1e-9, (rho_w * v * d_m) / mu_Pa_s)
            cd = (24.0 / re_p) * (1.0 + 0.15 * (re_p ** 0.687))
            v_next = math.sqrt((4.0 * g * d_m * (rho_s - rho_w)) / (3.0 * rho_w * cd))
            if abs(v_next - v) / max(v_next, 1e-12) < 1e-9:
                v = v_next
                break
            v = 0.5 * v + 0.5 * v_next
        re_p = (rho_w * v * d_m) / mu_Pa_s
        err_pct = (v_stokes - v) / v * 100.0
        return {
            "v_stokes_mm_s": round(v_stokes * 1000.0, 4),
            "v_sn_mm_s": round(v * 1000.0, 4),
            "Re_p": round(re_p, 3),
            "stokes_valid_laminar": re_p < 1.0,
            "stokes_overpredict_pct": round(err_pct, 2),
        }


# ---------------------------------------------------------------------------
# 3. Decoupled PBT, LASSI-Verify Witness Chain & Conformal Consensus Gate
# ---------------------------------------------------------------------------


class PbtWitnessAndConformalGate:
    """2025-2026 verification harness: PGS (2506.18315), LASSI-Verify (2612.00686),
    and Conformal Black-Box Reliability Certification (2602.21368).
    """

    @staticmethod
    def verify_witness_chain(
        ref_iter_states: Sequence[float],
        cand_iter_states: Sequence[float],
        rtol: float = 1e-6,
    ) -> Dict[str, Any]:
        """LASSI-Verify Tier-2 witness chain: catches convergence-only cheating
        where final output matches but intermediate iterations diverge.
        """
        if len(ref_iter_states) != len(cand_iter_states) or not ref_iter_states:
            return {"passed": False, "reason": "iteration_count_mismatch", "first_div_step": 0}
        for idx, (r, c) in enumerate(zip(ref_iter_states, cand_iter_states)):
            tol = rtol * max(abs(r), abs(c), 1.0)
            if abs(r - c) > tol:
                return {
                    "passed": False,
                    "reason": "intermediate_witness_divergence",
                    "first_div_step": idx,
                    "final_matched_only": abs(ref_iter_states[-1] - cand_iter_states[-1]) <= rtol * max(abs(ref_iter_states[-1]), 1.0),
                }
        digest = hashlib.sha256(",".join(f"{x:.6g}" for x in cand_iter_states).encode()).hexdigest()[:16]
        return {"passed": True, "reason": "ok", "witness_digest": digest}

    @staticmethod
    def run_decoupled_pbt_gate(
        solver_fn: Callable[[Any], Any],
        inputs: Sequence[Any],
        predicates: Sequence[Tuple[str, Callable[[Any, Any], bool]]],
    ) -> Dict[str, Any]:
        """PGS (arXiv:2506.18315): execute spec-derived predicates independent of solver."""
        failures: List[Dict[str, Any]] = []
        for x in inputs:
            y = solver_fn(x)
            for name, pred in predicates:
                if not pred(x, y):
                    failures.append({"predicate": name, "input": x, "output": y})
        return {"passed": len(failures) == 0, "tests_run": len(inputs) * len(predicates), "failures": failures}

    @staticmethod
    def conformal_consensus_gate(
        candidate_outputs: Sequence[Any],
        cal_ranks: Sequence[int],
        alpha: float = 0.10,
    ) -> Dict[str, Any]:
        """Mouzouni (arXiv:2602.21368): deterministic canonicalization + conformal rank gate."""
        if not candidate_outputs or not cal_ranks:
            return {"accept": False, "M_star": None, "top_answer": None}
        canon = [str(round(x, 4)) if isinstance(x, float) else str(x).strip() for x in candidate_outputs]
        counts = Counter(canon).most_common()
        top_ans, top_cnt = counts[0]
        consensus_frac = top_cnt / len(canon)

        n = len(cal_ranks)
        sorted_ranks = sorted(cal_ranks)
        k_idx = min(n, math.ceil((n + 1) * (1.0 - alpha))) - 1
        m_star = sorted_ranks[k_idx]
        # Accept top-1 consensus only when calibrated threshold is finite and top-1 is within M_star
        accept = (m_star >= 1) and (consensus_frac >= 1.0 / (m_star + 1))
        return {
            "accept": accept,
            "top_answer": top_ans,
            "consensus_frac": round(consensus_frac, 4),
            "M_star": m_star,
            "coverage_guarantee": round(1.0 - alpha, 4),
        }


# ---------------------------------------------------------------------------
# Self-Test Suite
# ---------------------------------------------------------------------------


def run_selftest() -> Dict[str, Any]:
    bpvc = AsmeBpvcFatigueBearingVerifier()
    ug = bpvc.ug27_cylindrical_shell(P_MPa=1.5, R_mm=750.0, CA_mm=3.0, S_MPa=138.0, E=0.85)
    assert ug["valid"] and abs(ug["t_hoop_mm"] - 9.7036) < 0.01 and abs(ug["omitting_E_trap_pct"] - (-15.10)) < 0.1, ug

    ht = bpvc.ug99_hydrotest(MAWP_MPa=1.0, S_test_MPa=138.0, S_design_MPa=118.0)
    assert ht["valid"] and abs(ht["P_test_MPa"] - 1.5203) < 0.01 and abs(ht["obsolete_1_5_overpressure_pct"] - 15.38) < 0.1, ht

    fat = bpvc.marin_goodman_neuber(630.0, 450.0, 50.0, "machined", "99%", "bending", 90.0, 60.0, Kt=1.65, notch_r_mm=3.0)
    assert fat["valid"] and abs(fat["Se_MPa"] - 170.97) < 0.5 and fat["omitting_marin_overpredict_pct"] > 80.0, fat

    brg = bpvc.iso281_bearing_life(C_kN=50.0, P_kN=10.0, n_rpm=1500.0, bearing_type="roller")
    assert brg["valid"] and abs(brg["L10_Mrev"] - 213.75) < 0.2 and abs(brg["wrong_p3_on_roller_err_pct"] - (-41.52)) < 0.1, brg

    wtr = WaterPumpAndTreatmentVerifier()
    npsh = wtr.npsha_cavitation_check(T_C=80.0, elev_m=1000.0, z_suction_m=-2.0, hf_suction_m=0.8, npshr_m=2.0)
    assert abs(npsh["NPSHa_m"] - 1.655) < 0.05 and (not npsh["cavitation_safe"]) and npsh["naive_trap_overestimate_pct"] > 340.0, npsh

    ct = wtr.epa_ct_disinfection(V_m3=1000.0, Q_m3_h=2500.0, C_out_mg_L=1.2, baffling_class="poor", CT_required=10.0)
    assert ct["valid"] and (not ct["compliant"]) and abs(ct["plug_flow_trap_overestimate_pct"] - 233.33) < 0.1, ct

    st = wtr.discrete_settling_stokes_vs_sn(d_mm=0.50)
    assert (not st["stokes_valid_laminar"]) and abs(st["stokes_overpredict_pct"] - 186.1) < 1.0, st

    gate = PbtWitnessAndConformalGate()
    wc = gate.verify_witness_chain([1.0, 0.5, 0.25, 0.125], [1.0, 0.9, 0.8, 0.125])
    assert (not wc["passed"]) and wc["final_matched_only"], wc
    pbt = gate.run_decoupled_pbt_gate(lambda x: x * x, [2.0, -3.0], [("non_negative", lambda x, y: y >= 0.0)])
    assert pbt["passed"] and pbt["tests_run"] == 2
    conf = gate.conformal_consensus_gate([42.0001, 42.0001, 42.0001, 41.5], cal_ranks=[1, 1, 1, 1, 2, 1, 1, 1, 1, 1], alpha=0.10)
    assert conf["accept"] and conf["M_star"] == 2, conf

    return {
        "wave": "wave29_bpvc_water_pbt_v10_14",
        "status": "PASS",
        "ug27_t_hoop_mm": ug["t_hoop_mm"],
        "ug99_1_5_trap_pct": ht["obsolete_1_5_overpressure_pct"],
        "iso281_p3_trap_pct": brg["wrong_p3_on_roller_err_pct"],
        "npsha_naive_trap_pct": npsh["naive_trap_overestimate_pct"],
        "epa_ct_plug_trap_pct": ct["plug_flow_trap_overestimate_pct"],
        "stokes_05mm_trap_pct": st["stokes_overpredict_pct"],
        "witness_cheating_caught": wc["final_matched_only"],
        "conformal_M_star": conf["M_star"],
    }


if __name__ == "__main__":
    print("WAVE29_SELFTEST:", run_selftest())
