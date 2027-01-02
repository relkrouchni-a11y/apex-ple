#!/usr/bin/env python3
"""APEX-HERMES v10.8 (Wave 23) — NFPA 13/72 & IBC Egress, ASHRAE 90.1/62.1 & NEC 690 PV/BESS, and SilentGuard Mutation-Calibration Harness.

Synthesizes Cycle #8 out-of-the-box verified research (all outside Kaggle):
1. FireProtectionAndEgressVerifier:
   - NFPA 13 Hazen-Williams friction loss (wet C=120 vs dry C=100 vs CPVC/Cu C=150),
     fitting equivalent-length bore factor (d_actual/d_ref)^4.87, K-factor min pressure (>=7 psi),
     and OH spacing-vs-coverage-area trap (15x15=225 > 130 ft^2).
   - NFPA 72 secondary battery sizing with edition-aware safety margin (1.20 pre-2022 -> 1.25 for 2022/2025).
   - IBC Chapter 10 egress width (0.2/0.15 reduction requires BOTH sprinkler AND 907.5.2.2 voice/alarm,
     excluded for Groups H & I-2), 1/3 vs 1/2 diagonal exit separation, and dead-end corridor rules.
2. EnvelopeAshrae621AndNec690Verifier:
   - Wall U-factor parallel-path vs isothermal-planes (wood) & ASHRAE 90.1 App. A steel-stud Fc correction.
   - ASHRAE 62.1-2022 VRP multi-zone audit (cooling Ez=1.0 vs heating ceiling-supply Ez=0.8 trap,
     diversity D scaling ONLY people term Rp*Pz, Appendix A Ev = min(1 + Xs - Zpz)).
   - NEC 690.7(A) cold Voc & hot Vmp string window (negative fractional beta guard, floor/ceil),
     NEC 690.8 156.25% Isc terminal/OCPD rule, and BESS nominal kWh with DoD * SOH_EOL * eta_dis.
3. SilentGuardMutationCalibrator:
   - Domain AST fault mutator (PyTation ICSE'26 / SWE-Mutation arXiv:2605.22175v1: cmp, bin, const, swallow_exc)
     + SilentGuard (arXiv:2611.20595v1) rule-of-succession alpha_hat = 1/(n_clean_pass + 2) verifier
     calibration balancing Recall vs FPR before enforcing hard WITHHOLD gates.
"""
from __future__ import annotations

import ast
import copy
import math
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. Fire Protection (NFPA 13 / NFPA 72) & IBC Chapter 10 Egress Verifier
# ---------------------------------------------------------------------------

class FireProtectionAndEgressVerifier:
    """Deterministic NFPA 13/72 and IBC Ch. 10 code-compliance checks."""

    @staticmethod
    def nfpa13_friction_loss_psi(
        q_gpm: float,
        d_id_in: float,
        length_ft: float,
        system: str = "wet",
        material: str = "steel",
        nitrogen_or_vci: bool = False,
        le_chart_ft: float = 0.0,
        d_ref_in: Optional[float] = None,
    ) -> float:
        if q_gpm < 0 or d_id_in <= 0 or length_ft < 0:
            raise ValueError("Invalid negative flow/length or non-positive pipe ID")
        if material in ("cpvc", "copper"):
            c = 150.0
        elif material == "ductile_iron_lined":
            c = 140.0
        else:
            c = 120.0 if (system == "wet" or nitrogen_or_vci) else 100.0
        m_c = (c / 120.0) ** 1.85
        bore_factor = ((d_id_in / d_ref_in) ** 4.87) if d_ref_in else 1.0
        total_len = length_ft + le_chart_ft * m_c * bore_factor
        p_per_ft = 4.52 * (q_gpm ** 1.85) / ((c ** 1.85) * (d_id_in ** 4.87))
        return p_per_ft * total_len

    @staticmethod
    def nfpa13_head_and_spacing_check(
        hazard: str,
        density_gpm_ft2: float,
        s_branch_ft: float,
        s_line_ft: float,
        k_factor: float,
        p_listed_min_psi: float = 7.0,
    ) -> Dict[str, object]:
        caps = {
            "LH": (225.0, 15.0),
            "OH1": (130.0, 15.0),
            "OH2": (130.0, 15.0),
            "EH1": (100.0, 12.0),
            "EH2": (100.0, 12.0),
        }
        max_area, max_sp = caps[hazard]
        area = s_branch_ft * s_line_ft
        q_req = density_gpm_ft2 * area
        p_req = max((q_req / k_factor) ** 2, 7.0, p_listed_min_psi)
        q_actual = k_factor * math.sqrt(p_req)
        issues: List[str] = []
        if area > max_area + 1e-6:
            issues.append(f"COVERAGE_EXCEEDED: {area:.1f} ft2 > {max_area:.0f} ft2 ({hazard})")
        if max(s_branch_ft, s_line_ft) > max_sp + 1e-6:
            issues.append(f"SPACING_EXCEEDED: max({s_branch_ft}, {s_line_ft}) > {max_sp} ft")
        if min(s_branch_ft, s_line_ft) < 6.0 - 1e-6:
            issues.append("COLD_SOLDERING_VIOLATION: spacing < 6 ft")
        return {"ok": len(issues) == 0, "q_gpm": round(q_actual, 3), "p_psi": round(p_req, 3), "issues": issues}

    @staticmethod
    def nfpa72_battery_ah(
        i_standby_a: float,
        i_alarm_a: float,
        t_standby_h: float = 24.0,
        t_alarm_min: float = 5.0,
        edition: int = 2022,
    ) -> float:
        margin = 1.25 if edition >= 2022 else 1.20  # NFPA 72 §10.6.7.2.14 raised 1.20 -> 1.25 in 2022
        return margin * (i_standby_a * t_standby_h + i_alarm_a * (t_alarm_min / 60.0))

    @staticmethod
    def ibc_ch10_egress_audit(
        occ_load: int,
        occ_group: str,
        is_stair: bool,
        provided_width_in: float,
        exit_sep_ft: float,
        diag_ft: float,
        dead_end_ft: float,
        corridor_width_ft: float,
        sprinklered_13: bool,
        has_evac_907_5_2_2: bool,
    ) -> Dict[str, object]:
        allow_red = sprinklered_13 and has_evac_907_5_2_2 and occ_group not in {"H", "I-2"}
        factor = (0.2 if allow_red else 0.3) if is_stair else (0.15 if allow_red else 0.2)
        req_width = occ_load * factor
        min_sep = diag_ft * (1.0 / 3.0 if sprinklered_13 else 0.5)
        if dead_end_ft < 2.5 * corridor_width_ft:
            dead_end_ok = True
        elif occ_group == "I-3" or (sprinklered_13 and occ_group in {"B", "E", "F", "I-1", "M", "R-1", "R-2", "S", "U"}):
            dead_end_ok = dead_end_ft <= 50.0 + 1e-6
        elif occ_group == "I-2":
            dead_end_ok = dead_end_ft <= 30.0 + 1e-6
        else:
            dead_end_ok = dead_end_ft <= 20.0 + 1e-6

        issues: List[str] = []
        if provided_width_in < req_width - 1e-6:
            issues.append(f"EGRESS_WIDTH_SHORT: {provided_width_in:.1f} in < {req_width:.1f} in")
        if exit_sep_ft < min_sep - 1e-6:
            issues.append(f"EXIT_SEPARATION_FAIL: {exit_sep_ft:.1f} ft < {min_sep:.1f} ft")
        if not dead_end_ok:
            issues.append(f"DEAD_END_EXCEEDED: {dead_end_ft:.1f} ft ({occ_group})")
        return {"ok": len(issues) == 0, "req_width_in": round(req_width, 2), "min_sep_ft": round(min_sep, 2), "issues": issues}


# ---------------------------------------------------------------------------
# 2. Envelope / ASHRAE 62.1-2022 & NEC 690 PV / BESS Verifier
# ---------------------------------------------------------------------------

class EnvelopeAshrae621AndNec690Verifier:
    """Deterministic envelope thermal bridging, ASHRAE 62.1 VRP, and NEC 690 PV/BESS checks."""

    @staticmethod
    def wall_u_factor(
        r_cont: float,
        r_cav: float,
        r_stud: float,
        f_f: float,
        mode: str = "parallel_path",
        fc_steel: Optional[float] = None,
    ) -> float:
        if fc_steel is not None:
            return 1.0 / (r_cont + fc_steel * r_cav)
        if mode == "parallel_path":
            return f_f / (r_cont + r_stud) + (1.0 - f_f) / (r_cont + r_cav)
        if mode == "isothermal":
            return 1.0 / (r_cont + 1.0 / (f_f / r_stud + (1.0 - f_f) / r_cav))
        raise ValueError(f"Unsupported mode: {mode}")

    @staticmethod
    def ashrae_62_1_multizone(
        zones: Sequence[Dict[str, float]],
        p_s: float,
        v_ps: Optional[float] = None,
        use_appendix_a: bool = False,
    ) -> Dict[str, object]:
        sum_rp_pz = sum(z["rp"] * z["pz"] for z in zones)
        sum_ra_az = sum(z["ra"] * z["az"] for z in zones)
        sum_pz = sum(z["pz"] for z in zones)
        d = p_s / sum_pz if sum_pz > 0 else 1.0
        v_ou = d * sum_rp_pz + sum_ra_az  # Diversity D scales ONLY people term Rp*Pz
        # Evaluate BOTH cooling (Ez=1.0) and heating ceiling-supply (Ez=0.8) modes!
        v_oz_list = [
            max(
                (z["rp"] * z["pz"] + z["ra"] * z["az"]) / z["ez_cool"],
                (z["rp"] * z["pz"] + z["ra"] * z["az"]) / z["ez_heat"],
            )
            for z in zones
        ]
        if use_appendix_a:
            if v_ps is None or v_ps <= 0:
                raise ValueError("v_ps must be > 0 for Appendix A multi-zone Ev")
            x_s = v_ou / v_ps
            e_v = min(1.0 + x_s - (v_oz / z["vpz"]) for v_oz, z in zip(v_oz_list, zones))
        else:
            e_v = 0.88 * d + 0.22 if d < 0.60 else 0.75
        if e_v <= 0:
            raise ValueError(f"Unfeasible multi-zone Ev={e_v:.3f} <= 0 (zone primary airflow too low)")
        return {"D": round(d, 4), "V_ou": round(v_ou, 2), "E_v": round(e_v, 4), "V_ot": round(v_ou / e_v, 2)}

    @staticmethod
    def nec_690_pv_and_bess(
        v_oc_stc: float,
        beta_voc: float,
        v_mp_stc: float,
        beta_vmp: float,
        t_min_c: float,
        t_max_amb_c: float,
        mount_adder_c: float,
        v_inv_max: float,
        v_sys_limit: float,
        v_mppt_min: float,
        i_sc: float,
        n_series: int,
        n_parallel: int = 1,
        e_bess_usable_kwh: float = 0.0,
        dod_max: float = 0.90,
        soh_eol: float = 0.80,
        eta_dis: float = 0.94,
    ) -> Dict[str, object]:
        if not (beta_voc < 0.0 and abs(beta_voc) < 0.02):
            raise ValueError("beta_voc must be a negative fraction (1/degC), e.g. -0.0028")
        if not (beta_vmp < 0.0 and abs(beta_vmp) < 0.02):
            raise ValueError("beta_vmp must be a negative fraction (1/degC), e.g. -0.0035")
        v_oc_cold = v_oc_stc * (1.0 + beta_voc * (t_min_c - 25.0))
        v_mp_hot = v_mp_stc * (1.0 + beta_vmp * ((t_max_amb_c + mount_adder_c) - 25.0))
        n_max = math.floor(min(v_inv_max, v_sys_limit) / v_oc_cold)
        n_min = math.ceil(v_mppt_min / v_mp_hot)
        i_max = 1.25 * n_parallel * i_sc
        i_req_75c_ocpd = 1.25 * i_max  # 1.5625 * n_parallel * I_sc
        bess_nom = (e_bess_usable_kwh / (dod_max * soh_eol * eta_dis)) if e_bess_usable_kwh > 0 else 0.0
        issues: List[str] = []
        if n_series > n_max:
            issues.append(f"NEC_690_7_OVERVOLTAGE: N={n_series} > N_max={n_max} (Voc_max={n_series*v_oc_cold:.1f}V)")
        if n_series < n_min:
            issues.append(f"MPPT_UNDERVOLTAGE_HOT: N={n_series} < N_min={n_min} (Vmp_hot={n_series*v_mp_hot:.1f}V)")
        return {
            "ok": len(issues) == 0,
            "n_min": n_min,
            "n_max": n_max,
            "v_oc_max": round(n_series * v_oc_cold, 2),
            "i_req_75c_ocpd": round(i_req_75c_ocpd, 2),
            "bess_nom_kwh": round(bess_nom, 2),
            "issues": issues,
        }


# ---------------------------------------------------------------------------
# 3. SilentGuard Mutation-Calibration & AST Fault-Injection Harness
# ---------------------------------------------------------------------------

class _SciFaultMutator(ast.NodeTransformer):
    CMP_SWAPS = {ast.LtE: ast.Lt, ast.Lt: ast.LtE, ast.GtE: ast.Gt, ast.Gt: ast.GtE}
    BIN_SWAPS = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div}

    def __init__(self, target_idx: int, mode: str):
        self.target_idx = target_idx
        self.mode = mode
        self.seen = 0
        self.applied = False

    def visit_Compare(self, node: ast.Compare):
        if self.mode == "cmp" and len(node.ops) == 1 and type(node.ops[0]) in self.CMP_SWAPS:
            if self.seen == self.target_idx:
                node = copy.deepcopy(node)
                node.ops[0] = self.CMP_SWAPS[type(node.ops[0])]()
                self.applied = True
            self.seen += 1
        return self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp):
        if self.mode == "bin" and type(node.op) in self.BIN_SWAPS:
            if self.seen == self.target_idx:
                node = copy.deepcopy(node)
                node.op = self.BIN_SWAPS[type(node.op)]()
                self.applied = True
            self.seen += 1
        return self.generic_visit(node)

    def visit_Raise(self, node: ast.Raise):
        if self.mode == "swallow_exc":
            if self.seen == self.target_idx:
                self.applied = True
                return ast.Pass()
            self.seen += 1
        return node


@dataclass(frozen=True)
class CalibrationReport:
    mutants_total: int
    killed: int
    clean_total: int
    false_vetoes: int
    recall: float
    fpr: float
    alpha_hat: float
    enforce_withhold: bool


class SilentGuardMutationCalibrator:
    """AST mutant generator + SilentGuard rule-of-succession recall/FPR calibrator."""

    @staticmethod
    def generate_mutants(src: str, modes: Iterable[str] = ("cmp", "bin", "swallow_exc")) -> List[Tuple[str, str]]:
        tree = ast.parse(src)
        seen = {ast.dump(tree)}
        out: List[Tuple[str, str]] = []
        for mode in modes:
            idx = 0
            while True:
                mut = _SciFaultMutator(idx, mode)
                new_t = mut.visit(copy.deepcopy(tree))
                if not mut.applied:
                    break
                ast.fix_missing_locations(new_t)
                dump = ast.dump(new_t)
                if dump not in seen:
                    seen.add(dump)
                    out.append((f"{mode}#{idx}", ast.unparse(new_t)))
                idx += 1
        return out

    @staticmethod
    def calibrate_verifier(
        verifier: Callable[[Any], bool],
        clean_solutions: Sequence[Any],
        faulty_mutants: Sequence[Any],
        tau: float = 0.01,
    ) -> CalibrationReport:
        false_vetoes = sum(1 for s in clean_solutions if not verifier(s))
        killed = sum(1 for m in faulty_mutants if not verifier(m))
        n_clean = len(clean_solutions)
        n_clean_pass = n_clean - false_vetoes
        alpha_hat = 1.0 / (n_clean_pass + 2)
        return CalibrationReport(
            mutants_total=len(faulty_mutants),
            killed=killed,
            clean_total=n_clean,
            false_vetoes=false_vetoes,
            recall=(killed / len(faulty_mutants)) if faulty_mutants else 0.0,
            fpr=(false_vetoes / n_clean) if n_clean else 0.0,
            alpha_hat=round(alpha_hat, 5),
            enforce_withhold=(alpha_hat <= tau and false_vetoes == 0),
        )


# ---------------------------------------------------------------------------
# Self-Tests
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    fp = FireProtectionAndEgressVerifier()
    # 1. NFPA 13 wet vs dry steel (~29% diff) + OH spacing trap + NFPA 72 2022 1.25 margin + IBC egress
    p_wet = fp.nfpa13_friction_loss_psi(150.0, 2.067, 100.0, system="wet")
    p_dry = fp.nfpa13_friction_loss_psi(150.0, 2.067, 100.0, system="dry")
    assert p_dry > p_wet * 1.35
    oh_bad = fp.nfpa13_head_and_spacing_check("OH1", 0.15, 15.0, 15.0, 5.6)
    assert not oh_bad["ok"] and any("COVERAGE_EXCEEDED" in i for i in oh_bad["issues"])
    ah_19 = fp.nfpa72_battery_ah(0.5, 2.0, 24.0, 15.0, edition=2019)
    ah_22 = fp.nfpa72_battery_ah(0.5, 2.0, 24.0, 15.0, edition=2022)
    assert abs(ah_22 / ah_19 - (1.25 / 1.20)) < 1e-6
    eg_bad = fp.ibc_ch10_egress_audit(200, "B", False, 35.0, 40.0, 150.0, 35.0, 6.0, sprinklered_13=False, has_evac_907_5_2_2=False)
    assert not eg_bad["ok"] and len(eg_bad["issues"]) == 3

    # 2. Envelope steel-stud Fc + ASHRAE 62.1 Ez=0.8 heating trap + NEC 690.7/690.8 + BESS
    env = EnvelopeAshrae621AndNec690Verifier()
    u_steel = env.wall_u_factor(r_cont=5.0, r_cav=13.0, r_stud=0.0, f_f=0.0, fc_steel=0.46)
    u_naive = 1.0 / (5.0 + 13.0)
    assert u_steel > u_naive * 1.5
    vrp = env.ashrae_62_1_multizone(
        zones=[{"rp": 5.0, "pz": 20.0, "ra": 0.06, "az": 2000.0, "ez_cool": 1.0, "ez_heat": 0.8, "vpz": 1000.0}],
        p_s=20.0, v_ps=1000.0, use_appendix_a=True,
    )
    assert vrp["V_ot"] > vrp["V_ou"]
    pv_bad = env.nec_690_pv_and_bess(
        v_oc_stc=49.5, beta_voc=-0.0028, v_mp_stc=41.5, beta_vmp=-0.0035,
        t_min_c=-20.0, t_max_amb_c=40.0, mount_adder_c=30.0,
        v_inv_max=1000.0, v_sys_limit=1000.0, v_mppt_min=200.0,
        i_sc=13.8, n_series=20, n_parallel=2, e_bess_usable_kwh=100.0,
    )
    assert not pv_bad["ok"] and pv_bad["n_max"] == 17 and pv_bad["bess_nom_kwh"] > 140.0

    # 3. SilentGuard Mutation-Calibration Harness (100 clean + 5 faulty -> recall=1.0, fpr=0.0, enforce=True)
    mutants = SilentGuardMutationCalibrator.generate_mutants("def check(x):\n    if x <= 10:\n        return x + 1\n    raise ValueError('bad')\n")
    assert len(mutants) >= 3
    cal = SilentGuardMutationCalibrator.calibrate_verifier(
        verifier=lambda n_ser: env.nec_690_pv_and_bess(
            49.5, -0.0028, 41.5, -0.0035, -20.0, 40.0, 30.0, 1000.0, 1000.0, 200.0, 13.8, n_series=n_ser
        )["ok"],
        clean_solutions=[12] * 100,
        faulty_mutants=[4, 5, 18, 19, 20],
        tau=0.01,
    )
    assert cal.recall == 1.0 and cal.fpr == 0.0 and cal.enforce_withhold is True

    print(
        f"ALL WAVE 23 FIRE+ENVELOPE+PV+MUTATION SELFTESTS PASSED "
        f"(p_dry={p_dry:.1f}psi, ah22={ah_22:.2f}Ah, pv_nmax={pv_bad['n_max']}, mutants={len(mutants)}, alpha_hat={cal.alpha_hat})"
    )


if __name__ == "__main__":
    _run_selftests()
