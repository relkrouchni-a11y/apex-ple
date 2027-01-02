#!/usr/bin/env python3
"""
APEX-HERMES v10.39 — Wave 53: Structural Dynamics & CQC/SRSS Modal Analysis,
Three-Phase Per-Unit / Symmetrical Components / Feeder Voltage Drop, and
Adaptive Test-Time Budget Controller (Wald-SPRT + VoI Branching for Gemini 4 Neon).

Pure Python standard library (zero external dependencies).

Verified Non-Kaggle Sources (Wave 53 — 2026-12-26):
1. Structural Dynamics & Modal Analysis (SDOF Transmissibility, MDOF 90% Mass Rule, Der Kiureghian 1981 CQC vs SRSS):
   - ASCE 7-22 §12.9.1.1 / Eurocode 8 (EN 1998-1 §4.3.3.3.1-2); Wilson, Der Kiureghian & Bayo (1981)
   - MIT OCW 2.003; Purdue/ERAU Vibrations; Oasys GSA RSA Theory; Dlubal RFEM 6 Dynamic Manual; Vibromera
2. Three-Phase Per-Unit Systems, Symmetrical Components & Feeder Voltage Drop / Motor Starting Dip:
   - IEEE Std 141 Red Book / NEC Ch. 9 Table 9; OpenExamPrep 13.2 Unsymmetrical Fault Analysis
   - ComputeVerse.ai Per-Unit Conversion; WireSizes Three-Phase Voltage Drop; Voltfield Transformer Impedance
3. Adaptive Test-Time Compute Allocation & Sequential Stopping (2025-2026 arXiv):
   - Self-Calibration (2503.00031), ConSol SPRT (2503.17587), REFRAIN (2510.10103), BEACON (2510.15945),
     CGES (2511.02603), Optimal Bayesian Stopping (2602.05395), Overthinking (2604.10739),
     Constrained Policy Allocation (2604.14853), Evolving In-Context Allocation (2604.21018),
     Wald-SPRT Debate Governor (2605.19193), Refining Over Resampling (2608.05643),
     SWE-Verifier (2610.30284), Rethinking Verification in Agent Harnesses (2610.34577).
"""
from __future__ import annotations

import cmath
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple


# ============================================================================
# 1. Structural Dynamics & Modal Analysis Verifier (ASCE 7-22 / EC8 / CQC)
# ============================================================================


@dataclass
class StructuralDynamicsAuditResult:
    passed: bool
    violations: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)


class StructuralDynamicsModalVerifier:
    """Deterministic verifier for SDOF vibration isolation, MDOF modal mass >= 90%, and CQC vs SRSS."""

    @staticmethod
    def der_kiureghian_rho(omega_i: float, omega_j: float, zeta_i: float, zeta_j: float) -> float:
        """Exact Der Kiureghian (1981) cross-modal correlation coefficient rho_ij."""
        if omega_i <= 0.0 or omega_j <= 0.0:
            raise ValueError("Modal frequencies must be positive")
        beta = omega_j / omega_i
        num = 8.0 * math.sqrt(zeta_i * zeta_j) * (zeta_i + beta * zeta_j) * (beta ** 1.5)
        den = (
            (1.0 - beta * beta) ** 2
            + 4.0 * zeta_i * zeta_j * beta * (1.0 + beta * beta)
            + 4.0 * (zeta_i * zeta_i + zeta_j * zeta_j) * (beta * beta)
        )
        return num / den if den > 0.0 else 1.0

    def verify_sdof_isolation(
        self,
        *,
        m_kg: float,
        k_n_m: float,
        f_op_hz: float,
        zeta: float,
        reported: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.03,
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        rep = reported or {}
        if m_kg <= 0.0 or k_n_m <= 0.0 or f_op_hz <= 0.0 or zeta < 0.0:
            return ["SDOF_INVALID_INPUTS: m, k, f_op must be > 0 and zeta >= 0"], {}

        omega_n = math.sqrt(k_n_m / m_kg)
        f_n = omega_n / (2.0 * math.pi)
        r = f_op_hz / f_n
        denom = math.sqrt((1.0 - r * r) ** 2 + (2.0 * zeta * r) ** 2)
        tr_exact = math.sqrt(1.0 + (2.0 * zeta * r) ** 2) / denom
        mag_only = 1.0 / denom  # Trap: dropped numerator sqrt(1 + (2*zeta*r)^2)
        is_isolated = r > math.sqrt(2.0)

        metrics = {
            "omega_n_rad_s": omega_n,
            "f_n_hz": f_n,
            "freq_ratio_r": r,
            "transmissibility": tr_exact,
            "isolation_efficiency": 1.0 - tr_exact,
            "is_isolated": is_isolated,
        }

        if rep.get("claimed_isolated") is True and not is_isolated:
            violations.append(
                f"ISOLATION_SQRT2_THRESHOLD_TRAP: claimed isolation at r={r:.4f} <= sqrt(2)=1.4142 "
                f"(TR={tr_exact:.4f} >= 1.0, system is amplifying)"
            )
        if "f_n_hz" in rep:
            r_fn = float(rep["f_n_hz"])
            if abs(r_fn - f_n) / max(f_n, 1e-12) > rel_tol:
                if abs(r_fn - omega_n) / max(omega_n, 1e-12) < 0.05:
                    violations.append(
                        f"OMEGA_VS_FN_2PI_TRAP: reported f_n={r_fn:.4g} Hz equals omega_n={omega_n:.4g} rad/s "
                        f"(forgot 1/(2*pi); exact f_n={f_n:.4g} Hz)"
                    )
                else:
                    violations.append(f"SDOF_FN_MISMATCH: reported {r_fn:.4g} Hz vs exact {f_n:.4g} Hz")

        if "transmissibility" in rep:
            r_tr = float(rep["transmissibility"])
            if abs(r_tr - tr_exact) / max(tr_exact, 1e-12) > rel_tol:
                if abs(r_tr - mag_only) / max(mag_only, 1e-12) < 0.05 and abs(mag_only - tr_exact) / tr_exact > 0.05:
                    violations.append(
                        f"TRANSMISSIBILITY_NUMERATOR_DROPPED_TRAP: reported TR={r_tr:.4f} matches "
                        f"1/sqrt((1-r^2)^2+(2zr)^2)={mag_only:.4f} instead of exact TR={tr_exact:.4f}"
                    )
                else:
                    violations.append(
                        f"SDOF_TR_MISMATCH: reported TR={r_tr:.4f} vs exact {tr_exact:.4f}"
                    )
        return violations, metrics

    def verify_modal_mass_participation(
        self,
        *,
        masses: Sequence[float],
        modes: Sequence[Sequence[float]],
        min_ratio: float = 0.90,
        influence: Optional[Sequence[float]] = None,
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        n_dof = len(masses)
        if n_dof == 0 or not modes:
            return ["MODAL_MASS_INVALID_INPUTS: non-empty masses and modes required"], {}
        iota = [1.0] * n_dof if influence is None else [float(x) for x in influence]
        m_total = sum(float(m) for m in masses)
        if m_total <= 0.0:
            return ["MODAL_MASS_INVALID_TOTAL: total mass must be > 0"], {}

        gammas: List[float] = []
        eff_masses: List[float] = []
        for phi in modes:
            if len(phi) != n_dof:
                return ["MODAL_MASS_SHAPE_MISMATCH: mode vector length != len(masses)"], {}
            l_n = sum(float(phi[i]) * float(masses[i]) * iota[i] for i in range(n_dof))
            m_n = sum((float(phi[i]) ** 2) * float(masses[i]) for i in range(n_dof))
            if m_n <= 0.0:
                return ["MODAL_MASS_ZERO_MODE: zero generalized modal mass"], {}
            gamma_n = l_n / m_n
            m_eff = (l_n * l_n) / m_n
            gammas.append(gamma_n)
            eff_masses.append(m_eff)

        cum_mass = sum(eff_masses)
        cum_ratio = cum_mass / m_total
        if cum_ratio < min_ratio - 1e-9:
            violations.append(
                f"MODAL_MASS_PARTICIPATION_BELOW_90PCT: cumulative M*/M_total={100.0*cum_ratio:.2f}% "
                f"< {100.0*min_ratio:.1f}% (ASCE 7-22 §12.9.1.1 / Eurocode 8 §4.3.3.3.1)"
            )
        return violations, {
            "m_total": m_total,
            "gammas": gammas,
            "effective_masses": eff_masses,
            "cumulative_ratio": cum_ratio,
        }

    def verify_modal_combination(
        self,
        *,
        omegas: Sequence[float],
        zetas: Sequence[float],
        modal_responses: Sequence[float],
        reported_response: Optional[float] = None,
        method_used: str = "cqc",
        rel_tol: float = 0.05,
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        n = len(modal_responses)
        if not (len(omegas) == len(zetas) == n) or n == 0:
            return ["MODAL_COMB_INVALID_INPUTS: omegas, zetas, and modal_responses must match"], {}

        r_srss = math.sqrt(sum(float(r) ** 2 for r in modal_responses))
        cqc_sum = 0.0
        max_off_diag_rho = 0.0
        for i in range(n):
            for j in range(n):
                rho = 1.0 if i == j else self.der_kiureghian_rho(
                    float(omegas[i]), float(omegas[j]), float(zetas[i]), float(zetas[j])
                )
                if i != j:
                    max_off_diag_rho = max(max_off_diag_rho, rho)
                cqc_sum += rho * float(modal_responses[i]) * float(modal_responses[j])
        r_cqc = math.sqrt(max(0.0, cqc_sum))

        metrics = {
            "r_srss": r_srss,
            "r_cqc": r_cqc,
            "max_off_diag_rho": max_off_diag_rho,
            "srss_vs_cqc_rel_err": abs(r_srss - r_cqc) / max(r_cqc, 1e-12),
        }

        if method_used.lower() == "srss" and max_off_diag_rho > 0.25 and metrics["srss_vs_cqc_rel_err"] > rel_tol:
            violations.append(
                f"SRSS_CLOSELY_SPACED_MODES_TRAP: SRSS={r_srss:.3f} deviates {100.0*metrics['srss_vs_cqc_rel_err']:.1f}% "
                f"from CQC={r_cqc:.3f} (max rho_ij={max_off_diag_rho:.3f}; CQC mandatory)"
            )
        if reported_response is not None:
            rep_v = float(reported_response)
            if abs(rep_v - r_cqc) / max(r_cqc, 1e-12) > rel_tol:
                if abs(rep_v - r_srss) / max(r_srss, 1e-12) < 0.03 and metrics["srss_vs_cqc_rel_err"] > rel_tol:
                    violations.append(
                        f"SRSS_USED_INSTEAD_OF_CQC_TRAP: reported={rep_v:.3f} matches SRSS={r_srss:.3f} "
                        f"instead of exact CQC={r_cqc:.3f} (max rho_ij={max_off_diag_rho:.3f})"
                    )
                else:
                    violations.append(
                        f"MODAL_COMBINATION_MISMATCH: reported={rep_v:.3f} vs exact CQC={r_cqc:.3f}"
                    )
        return violations, metrics

    def audit(self, spec: Dict[str, Any]) -> StructuralDynamicsAuditResult:
        violations: List[str] = []
        metrics: Dict[str, Any] = {}
        if "sdof_isolation" in spec:
            v, m = self.verify_sdof_isolation(**spec["sdof_isolation"])
            violations.extend(v)
            metrics["sdof_isolation"] = m
        if "modal_mass" in spec:
            v, m = self.verify_modal_mass_participation(**spec["modal_mass"])
            violations.extend(v)
            metrics["modal_mass"] = m
        if "modal_combination" in spec:
            v, m = self.verify_modal_combination(**spec["modal_combination"])
            violations.extend(v)
            metrics["modal_combination"] = m
        return StructuralDynamicsAuditResult(passed=not violations, violations=violations, metrics=metrics)


# ============================================================================
# 2. Three-Phase Per-Unit, Symmetrical Components & Feeder Voltage Drop Verifier
# ============================================================================


@dataclass
class PowerPerUnitAuditResult:
    passed: bool
    violations: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)


class ThreePhasePerUnitFaultVerifier:
    """Deterministic verifier for 3-phase per-unit base change, Fortescue faults, and feeder voltage drop."""

    def verify_per_unit_base_change(
        self,
        *,
        z_pu_old: complex,
        v_old_kv: float,
        s_old_mva: float,
        v_new_kv: float,
        s_new_mva: float,
        reported_z_pu_new: Optional[complex] = None,
        rel_tol: float = 0.02,
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        z_old = complex(z_pu_old)
        z_exact = z_old * ((v_old_kv / v_new_kv) ** 2) * (s_new_mva / s_old_mva)
        z_inv_s = z_old * ((v_old_kv / v_new_kv) ** 2) * (s_old_mva / s_new_mva)
        z_inv_v = z_old * ((v_new_kv / v_old_kv) ** 2) * (s_new_mva / s_old_mva)
        z_base_new = (v_new_kv ** 2) / s_new_mva
        i_base_new_a = (s_new_mva * 1e6) / (math.sqrt(3.0) * v_new_kv * 1e3)

        metrics = {
            "z_pu_new_exact": z_exact,
            "z_pu_new_mag": abs(z_exact),
            "z_base_new_ohm": z_base_new,
            "i_base_new_a": i_base_new_a,
        }
        if reported_z_pu_new is not None:
            rep = complex(reported_z_pu_new)
            if abs(rep - z_exact) / max(abs(z_exact), 1e-12) > rel_tol:
                if abs(rep - z_inv_s) / max(abs(z_inv_s), 1e-12) < 0.05:
                    violations.append(
                        f"PER_UNIT_SBASE_INVERTED_TRAP: reported |Z_pu_new|={abs(rep):.4f} used S_old/S_new "
                        f"instead of S_new/S_old (exact={abs(z_exact):.4f})"
                    )
                elif abs(rep - z_inv_v) / max(abs(z_inv_v), 1e-12) < 0.05:
                    violations.append(
                        f"PER_UNIT_VBASE_INVERTED_TRAP: reported |Z_pu_new|={abs(rep):.4f} used (V_new/V_old)^2 "
                        f"instead of (V_old/V_new)^2 (exact={abs(z_exact):.4f})"
                    )
                else:
                    violations.append(
                        f"PER_UNIT_BASE_CHANGE_MISMATCH: reported {rep} vs exact {z_exact}"
                    )
        return violations, metrics

    def verify_unbalanced_faults(
        self,
        *,
        z1: complex,
        z2: complex,
        z0: complex,
        v_f: complex = 1.0 + 0j,
        z_f: complex = 0.0 + 0j,
        reported: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.03,
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        rep = reported or {}
        z1c, z2c, z0c, vfc, zfc = complex(z1), complex(z2), complex(z0), complex(v_f), complex(z_f)

        i_3ph = abs(vfc / (z1c + zfc))
        i_a1_slg = vfc / (z1c + z2c + z0c + 3.0 * zfc)
        i_slg = abs(3.0 * i_a1_slg)
        i_slg_no_3zf = abs(3.0 * vfc / (z1c + z2c + z0c + zfc))
        i_ll = abs(math.sqrt(3.0) * vfc / (z1c + z2c + zfc))

        z_par = (z2c * (z0c + 3.0 * zfc)) / (z2c + z0c + 3.0 * zfc)
        i_a1_dlg = vfc / (z1c + z_par)
        i_a0_dlg = -i_a1_dlg * z2c / (z2c + z0c + 3.0 * zfc)
        i_g_dlg = abs(3.0 * i_a0_dlg)

        metrics = {
            "i_3ph_pu": i_3ph,
            "i_slg_pu": i_slg,
            "i_ll_pu": i_ll,
            "i_g_dlg_pu": i_g_dlg,
            "slg_exceeds_3ph": i_slg > i_3ph,
        }

        if "i_slg_pu" in rep:
            r_slg = float(rep["i_slg_pu"])
            if abs(r_slg - i_slg) / max(i_slg, 1e-12) > rel_tol:
                if abs(r_slg - abs(i_a1_slg)) / max(abs(i_a1_slg), 1e-12) < 0.05:
                    violations.append(
                        f"SLG_MISSING_FACTOR_3_TRAP: reported I_SLG={r_slg:.4f} pu equals I_a1 "
                        f"(forgot factor 3: exact I_SLG={i_slg:.4f} pu)"
                    )
                elif abs(zfc) > 1e-9 and abs(r_slg - i_slg_no_3zf) / max(i_slg_no_3zf, 1e-12) < 0.03:
                    violations.append(
                        f"SLG_MISSING_3ZF_TRAP: reported I_SLG={r_slg:.4f} pu omitted 3*Z_f in zero-sequence "
                        f"network (exact I_SLG={i_slg:.4f} pu)"
                    )
                else:
                    violations.append(
                        f"SLG_FAULT_MISMATCH: reported {r_slg:.4f} pu vs exact {i_slg:.4f} pu"
                    )
        if rep.get("assumed_3ph_governing") is True and i_slg > i_3ph * 1.01:
            violations.append(
                f"SLG_EXCEEDS_3PH_FAULT_TRAP: Z_0 < Z_1 gives I_SLG={i_slg:.4f} pu > I_3ph={i_3ph:.4f} pu "
                f"(3-phase fault is NOT governing)"
            )
        return violations, metrics

    def verify_three_phase_voltage_drop(
        self,
        *,
        current_a: float,
        length_ft: float,
        r_ohm_per_1000ft: float,
        x_ohm_per_1000ft: float,
        power_factor: float,
        v_ll_rated: float,
        reported_v_drop_ll: Optional[float] = None,
        max_pct_vd: float = 5.0,
        rel_tol: float = 0.03,
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        cos_t = max(0.0, min(1.0, float(power_factor)))
        sin_t = math.sqrt(max(0.0, 1.0 - cos_t * cos_t))
        z_eff = r_ohm_per_1000ft * cos_t + x_ohm_per_1000ft * sin_t
        v_drop_ll = math.sqrt(3.0) * current_a * (length_ft / 1000.0) * z_eff
        v_drop_1ph_trap = 2.0 * current_a * (length_ft / 1000.0) * z_eff
        v_drop_ln_trap = 1.0 * current_a * (length_ft / 1000.0) * z_eff
        pct_vd = 100.0 * v_drop_ll / v_ll_rated

        metrics = {
            "z_eff_ohm_per_1000ft": z_eff,
            "v_drop_ll_v": v_drop_ll,
            "pct_vd": pct_vd,
            "v_load_ll_v": v_ll_rated - v_drop_ll,
        }

        if pct_vd > max_pct_vd + 1e-9:
            violations.append(f"FEEDER_VOLTAGE_DROP_EXCEEDED: {pct_vd:.2f}% > {max_pct_vd:.2f}% limit")

        if reported_v_drop_ll is not None:
            r_vd = float(reported_v_drop_ll)
            if abs(r_vd - v_drop_ll) / max(v_drop_ll, 1e-12) > rel_tol:
                if abs(r_vd - v_drop_1ph_trap) / max(v_drop_1ph_trap, 1e-12) < 0.03:
                    violations.append(
                        f"THREE_PHASE_VD_FACTOR2_TRAP: reported V_drop={r_vd:.2f} V used single-phase factor 2 "
                        f"instead of sqrt(3) (exact={v_drop_ll:.2f} V)"
                    )
                elif abs(r_vd - v_drop_ln_trap) / max(v_drop_ln_trap, 1e-12) < 0.03:
                    violations.append(
                        f"THREE_PHASE_VD_FACTOR1_LN_TRAP: reported V_drop={r_vd:.2f} V omitted sqrt(3) (L-N drop); "
                        f"exact L-L drop={v_drop_ll:.2f} V"
                    )
                else:
                    violations.append(
                        f"THREE_PHASE_VD_MISMATCH: reported {r_vd:.2f} V vs exact {v_drop_ll:.2f} V"
                    )
        return violations, metrics

    def verify_motor_starting_dip(
        self,
        *,
        tx_kva: float,
        tx_pct_z: float,
        motor_lr_kva: float,
        max_dip_pct: float = 15.0,
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        kva_sc = tx_kva / (tx_pct_z / 100.0)
        dip_pct = (motor_lr_kva / (kva_sc + motor_lr_kva)) * 100.0
        if dip_pct > max_dip_pct + 1e-9:
            violations.append(
                f"MOTOR_STARTING_DIP_EXCEEDED: {dip_pct:.2f}% > {max_dip_pct:.1f}% limit (kVA_sc={kva_sc:.1f})"
            )
        return violations, {"kva_sc": kva_sc, "dip_pct": dip_pct, "v_bus_pct": 100.0 - dip_pct}

    def audit(self, spec: Dict[str, Any]) -> PowerPerUnitAuditResult:
        violations: List[str] = []
        metrics: Dict[str, Any] = {}
        if "per_unit" in spec:
            v, m = self.verify_per_unit_base_change(**spec["per_unit"])
            violations.extend(v)
            metrics["per_unit"] = m
        if "faults" in spec:
            v, m = self.verify_unbalanced_faults(**spec["faults"])
            violations.extend(v)
            metrics["faults"] = m
        if "voltage_drop" in spec:
            v, m = self.verify_three_phase_voltage_drop(**spec["voltage_drop"])
            violations.extend(v)
            metrics["voltage_drop"] = m
        if "motor_start" in spec:
            v, m = self.verify_motor_starting_dip(**spec["motor_start"])
            violations.extend(v)
            metrics["motor_start"] = m
        return PowerPerUnitAuditResult(passed=not violations, violations=violations, metrics=metrics)


# ============================================================================
# 3. Adaptive Test-Time Budget Controller (Wald-SPRT + Beta-Binomial + VoI)
# ============================================================================


Action = Literal[
    "ACCEPT_EARLY",
    "REPAIR_IN_PLACE",
    "FORK_DIVERSE_BRANCH",
    "ESCALATE_REDTEAM",
    "STOP_BUDGET",
    "STOP_STAGNANT",
]


@dataclass
class BranchState:
    branch_id: int
    scores: List[float] = field(default_factory=list)
    verdicts: List[int] = field(default_factory=list)
    tokens_used: int = 0
    calls_used: int = 0
    oscillations: int = 0
    last_answer_hash: Optional[str] = None
    redteamed: bool = False


class AdaptiveTestTimeBudgetController:
    """Anytime sequential stopping & Value-of-Information branching controller for Gemini 4 Neon.

    Combines:
      - Wald SPRT log-likelihood ratio stopping (ConSol 2503.17587, Wald-SPRT Governor 2605.19193)
      - Beta-Binomial posterior mean & variance for pass-rate estimation
      - Marginal Expected Gain per 1k Tokens (E[Delta_score] / cost_tokens)
      - Overthinking / stagnation & answer-oscillation guard (2604.10739, 2510.10103, 2610.34577)
    """

    def __init__(
        self,
        max_tokens: int,
        max_calls: int,
        *,
        alpha: float = 0.05,
        beta: float = 0.05,
        p0: float = 0.50,
        p1: float = 0.85,
        prior_alpha: float = 1.0,
        prior_beta: float = 1.0,
        min_voi_per_1k: float = 0.005,
        est_repair_tokens: int = 2000,
        est_fork_tokens: int = 3500,
        est_redteam_tokens: int = 2500,
        stagnation_window: int = 3,
        max_oscillations: int = 2,
    ) -> None:
        if max_tokens <= 0 or max_calls <= 0:
            raise ValueError("max_tokens and max_calls must be positive")
        if not (0.0 < p0 < p1 < 1.0):
            raise ValueError("Must satisfy 0 < p0 < p1 < 1")
        if not (0.0 < alpha < 0.5 and 0.0 < beta < 0.5):
            raise ValueError("alpha and beta must be in (0, 0.5)")

        self.max_tokens = max_tokens
        self.max_calls = max_calls
        self.p0, self.p1 = p0, p1
        self.sprt_a = math.log((1.0 - beta) / alpha)
        self.sprt_b = math.log(beta / (1.0 - alpha))
        self.prior_alpha, self.prior_beta = prior_alpha, prior_beta
        self.min_voi_per_1k = min_voi_per_1k
        self.est_repair_tokens = est_repair_tokens
        self.est_fork_tokens = est_fork_tokens
        self.est_redteam_tokens = est_redteam_tokens
        self.stagnation_window = stagnation_window
        self.max_oscillations = max_oscillations

        self.tokens_used = 0
        self.calls_used = 0
        self.global_llr = 0.0
        self.successes = 0
        self.trials = 0
        self.best_score = 0.0
        self.branches: Dict[int, BranchState] = {}

    @property
    def remaining_tokens(self) -> int:
        return max(0, self.max_tokens - self.tokens_used)

    @property
    def remaining_calls(self) -> int:
        return max(0, self.max_calls - self.calls_used)

    def _llr_step(self, passed: int) -> float:
        return math.log(self.p1 / self.p0) if passed else math.log((1.0 - self.p1) / (1.0 - self.p0))

    def posterior_stats(self) -> Tuple[float, float]:
        a = self.prior_alpha + self.successes
        b = self.prior_beta + (self.trials - self.successes)
        s = a + b
        return a / s, (a * b) / (s * s * (s + 1.0))

    def record_step(
        self,
        branch_id: int,
        score: float,
        verified_pass: bool,
        tokens: int,
        *,
        calls: int = 1,
        answer_hash: Optional[str] = None,
    ) -> None:
        if tokens < 0 or calls < 0:
            raise ValueError("tokens and calls must be non-negative")
        b = self.branches.setdefault(branch_id, BranchState(branch_id=branch_id))
        clamped = max(0.0, min(1.0, float(score)))
        v = 1 if verified_pass else 0
        b.scores.append(clamped)
        b.verdicts.append(v)
        b.tokens_used += tokens
        b.calls_used += calls
        if answer_hash is not None:
            if b.last_answer_hash is not None and answer_hash != b.last_answer_hash:
                b.oscillations += 1
            b.last_answer_hash = answer_hash
        self.tokens_used += tokens
        self.calls_used += calls
        self.trials += 1
        self.successes += v
        self.global_llr += self._llr_step(v)
        if clamped > self.best_score:
            self.best_score = clamped

    def _is_stagnant(self, branch: BranchState) -> bool:
        if len(branch.scores) < self.stagnation_window:
            return False
        recent = branch.scores[-self.stagnation_window:]
        return (max(recent) - min(recent)) < 0.01

    def decide(self, active_branch_id: int) -> Tuple[Action, Dict[str, Any]]:
        mean_p, var_p = self.posterior_stats()
        branch = self.branches.get(active_branch_id)
        diag: Dict[str, Any] = {
            "remaining_tokens": self.remaining_tokens,
            "remaining_calls": self.remaining_calls,
            "global_llr": round(self.global_llr, 4),
            "sprt_a": round(self.sprt_a, 4),
            "sprt_b": round(self.sprt_b, 4),
            "posterior_mean": round(mean_p, 4),
            "posterior_std": round(math.sqrt(var_p), 4),
            "best_score": round(self.best_score, 4),
        }

        if self.remaining_calls <= 0 or self.remaining_tokens < min(
            self.est_repair_tokens, self.est_fork_tokens, self.est_redteam_tokens
        ):
            return ("ACCEPT_EARLY" if (self.best_score >= 1.0 and self.successes >= 1) else "STOP_BUDGET"), diag

        if (self.trials >= 2 and self.global_llr >= self.sprt_a and self.best_score >= 0.99) or (
            self.successes >= 1 and mean_p >= 0.80 and self.best_score >= 1.0
        ):
            return "ACCEPT_EARLY", diag

        if branch is None or not branch.scores:
            return "FORK_DIVERSE_BRANCH", diag

        cur_score = branch.scores[-1]
        stagnant = self._is_stagnant(branch)
        oscillating = branch.oscillations >= self.max_oscillations
        headroom = max(0.0, 1.0 - self.best_score)

        p_repair = headroom * (0.45 if cur_score >= 0.5 and not stagnant and not oscillating else 0.10)
        voi_repair = (p_repair / self.est_repair_tokens) * 1000.0 if self.remaining_tokens >= self.est_repair_tokens else 0.0

        div_bonus = 1.0 / (1.0 + 0.35 * max(0, len(self.branches) - 1))
        p_fork = headroom * min(0.8, 0.25 + 1.8 * math.sqrt(var_p)) * div_bonus
        voi_fork = (p_fork / self.est_fork_tokens) * 1000.0 if self.remaining_tokens >= self.est_fork_tokens else 0.0

        p_redteam = headroom * (0.55 if (oscillating or cur_score >= 0.7) and not branch.redteamed else 0.08)
        voi_redteam = (
            (p_redteam / self.est_redteam_tokens) * 1000.0
            if (not branch.redteamed and self.remaining_tokens >= self.est_redteam_tokens)
            else 0.0
        )

        diag.update(
            voi_repair_1k=round(voi_repair, 4),
            voi_fork_1k=round(voi_fork, 4),
            voi_redteam_1k=round(voi_redteam, 4),
        )

        best_voi = max(voi_repair, voi_fork, voi_redteam)
        if (stagnant and self.global_llr <= self.sprt_b) or (best_voi < self.min_voi_per_1k):
            return "STOP_STAGNANT", diag

        if voi_redteam >= voi_repair and voi_redteam >= voi_fork and (oscillating or cur_score >= 0.7):
            branch.redteamed = True
            return "ESCALATE_REDTEAM", diag
        if voi_repair >= voi_fork and not stagnant and not oscillating:
            return "REPAIR_IN_PLACE", diag
        return ("FORK_DIVERSE_BRANCH" if self.remaining_tokens >= self.est_fork_tokens else "STOP_BUDGET"), diag


# ============================================================================
# 4. Live Guard Hook for APEX-HERMES v10 / v12 gate_verifier & unified_engine
# ============================================================================


def run_wave53_dynamics_powerpu_sprt_guard(
    *,
    dynamics_spec: Optional[Dict[str, Any]] = None,
    power_pu_spec: Optional[Dict[str, Any]] = None,
    budget_trace_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Wave 53 deterministic guard for structural dynamics, 3-phase per-unit/faults, and SPRT budget."""
    blocking_errors: List[Dict[str, Any]] = []
    repair_hints: List[str] = []
    metrics: Dict[str, Any] = {}

    if dynamics_spec is not None:
        d_res = StructuralDynamicsModalVerifier().audit(dynamics_spec)
        metrics["dynamics"] = d_res.metrics
        if not d_res.passed:
            blocking_errors.append({
                "code": "STRUCTURAL_DYNAMICS_MODAL_FAIL",
                "details": d_res.violations,
            })
            repair_hints.append(
                "VERIFIED_MECHANISM: Enforce r > sqrt(2) for vibration isolation with full TR numerator "
                "sqrt(1+(2*zeta*r)^2), sum(M*)/M_total >= 90% (ASCE 7-22 §12.9.1.1), and Der Kiureghian CQC for closely-spaced modes."
            )

    if power_pu_spec is not None:
        p_res = ThreePhasePerUnitFaultVerifier().audit(power_pu_spec)
        metrics["power_pu"] = p_res.metrics
        if not p_res.passed:
            blocking_errors.append({
                "code": "POWER_PERUNIT_FAULT_VD_FAIL",
                "details": p_res.violations,
            })
            repair_hints.append(
                "VERIFIED_MECHANISM: Use Z_pu_new = Z_pu_old*(V_old/V_new)^2*(S_new/S_old), include 3*Z_f and "
                "I_SLG = 3*I_a1 (check Z_0 < Z_1), and use sqrt(3) (not 2) for 3-phase L-L voltage drop."
            )

    if budget_trace_spec is not None:
        ctrl = AdaptiveTestTimeBudgetController(
            max_tokens=int(budget_trace_spec["max_tokens"]),
            max_calls=int(budget_trace_spec["max_calls"]),
        )
        for st in budget_trace_spec.get("steps", []):
            ctrl.record_step(
                branch_id=int(st.get("branch_id", 0)),
                score=float(st["score"]),
                verified_pass=bool(st["verified_pass"]),
                tokens=int(st["tokens"]),
                calls=int(st.get("calls", 1)),
                answer_hash=st.get("answer_hash"),
            )
        action, diag = ctrl.decide(int(budget_trace_spec.get("active_branch_id", 0)))
        metrics["sprt_budget"] = {"action": action, **diag}
        if action in ("STOP_BUDGET", "STOP_STAGNANT") and budget_trace_spec.get("require_active", False):
            blocking_errors.append({
                "code": "ADAPTIVE_BUDGET_SPRT_HALT",
                "details": [f"Controller halted with {action} (best_score={diag['best_score']}, llr={diag['global_llr']})"],
            })
            repair_hints.append(
                "VERIFIED_MECHANISM: Sunk-cost or budget halt triggered by Wald-SPRT/VoI controller; "
                "escalate to independent critic or pivot strategy instead of blind resampling."
            )

    return {
        "passed": not blocking_errors,
        "blocking_errors": blocking_errors,
        "repair_hints": repair_hints,
        "metrics": metrics,
    }


# ============================================================================
# 5. Self-Tests (Textbook Benchmarks + Sabotage Traps)
# ============================================================================


def _run_selftests() -> None:
    # 1. Structural Dynamics Benchmarks
    dyn = StructuralDynamicsModalVerifier()
    # 1A. SDOF Vibration Isolation (m=100 kg, f_n=15 Hz -> k=888264.396 N/m, f_op=50 Hz, r=3.3333, zeta=0.05)
    k_iso = 100.0 * ((2.0 * math.pi * 15.0) ** 2)
    v_iso_ok, m_iso_ok = dyn.verify_sdof_isolation(
        m_kg=100.0, k_n_m=k_iso, f_op_hz=50.0, zeta=0.05,
        reported={"f_n_hz": 15.0, "transmissibility": 0.1042, "claimed_isolated": True},
    )
    assert not v_iso_ok and abs(m_iso_ok["transmissibility"] - 0.1042) < 0.001
    # Sabotage: claiming isolation at r=1.25 < sqrt(2) AND dropping numerator at r=3.3333, zeta=0.50
    v_iso_bad1, _ = dyn.verify_sdof_isolation(
        m_kg=100.0, k_n_m=k_iso, f_op_hz=18.75, zeta=0.05, reported={"claimed_isolated": True}
    )
    assert any("ISOLATION_SQRT2_THRESHOLD_TRAP" in x for x in v_iso_bad1)
    v_iso_bad2, _ = dyn.verify_sdof_isolation(
        m_kg=100.0, k_n_m=k_iso, f_op_hz=50.0, zeta=0.50, reported={"transmissibility": 0.0942}
    )
    assert any("TRANSMISSIBILITY_NUMERATOR_DROPPED_TRAP" in x for x in v_iso_bad2)

    # 1B. 2-DOF Shear Building Modal Mass Participation (m1=200, m2=100): Mode 1 alone = 88.89% < 90%
    v_mm_bad, m_mm_bad = dyn.verify_modal_mass_participation(masses=[200.0, 100.0], modes=[[0.5, 1.0]])
    assert any("MODAL_MASS_PARTICIPATION_BELOW_90PCT" in x for x in v_mm_bad)
    assert abs(m_mm_bad["cumulative_ratio"] - (266.6667 / 300.0)) < 1e-4
    v_mm_ok, m_mm_ok = dyn.verify_modal_mass_participation(masses=[200.0, 100.0], modes=[[0.5, 1.0], [-1.0, 1.0]])
    assert not v_mm_ok and abs(m_mm_ok["cumulative_ratio"] - 1.0) < 1e-6

    # 1C. Closely-Spaced 2-DOF CQC vs SRSS (w1=10.0, w2=10.198039, zeta=0.05, R=[+100, -100])
    v_cqc_ok, m_cqc_ok = dyn.verify_modal_combination(
        omegas=[10.0, math.sqrt(104.0)], zetas=[0.05, 0.05], modal_responses=[100.0, -100.0],
        reported_response=27.232, method_used="cqc",
    )
    assert not v_cqc_ok and abs(m_cqc_ok["r_cqc"] - 27.232) < 0.05 and abs(m_cqc_ok["max_off_diag_rho"] - 0.9629) < 0.002
    v_cqc_bad, _ = dyn.verify_modal_combination(
        omegas=[10.0, math.sqrt(104.0)], zetas=[0.05, 0.05], modal_responses=[100.0, -100.0],
        reported_response=141.421, method_used="srss",
    )
    assert any("SRSS_CLOSELY_SPACED_MODES_TRAP" in x for x in v_cqc_bad)

    # 2. Three-Phase Per-Unit, Symmetrical Components & Voltage Drop Benchmarks
    pwr = ThreePhasePerUnitFaultVerifier()
    # 2A. Per-Unit base change: Z_old = j0.06 at 10 MVA/13.8 kV -> 25 MVA/13.8 kV => j0.15
    v_pu_ok, m_pu_ok = pwr.verify_per_unit_base_change(
        z_pu_old=0.06j, v_old_kv=13.8, s_old_mva=10.0, v_new_kv=13.8, s_new_mva=25.0, reported_z_pu_new=0.15j
    )
    assert not v_pu_ok and abs(m_pu_ok["z_pu_new_mag"] - 0.15) < 1e-6
    v_pu_bad, _ = pwr.verify_per_unit_base_change(
        z_pu_old=0.06j, v_old_kv=13.8, s_old_mva=10.0, v_new_kv=13.8, s_new_mva=25.0, reported_z_pu_new=0.024j
    )
    assert any("PER_UNIT_SBASE_INVERTED_TRAP" in x for x in v_pu_bad)

    # 2B. Unbalanced SLG vs 3-Phase Fault (Z1=Z2=j0.15, Z0=j0.05 -> I_3ph=6.6667, I_SLG=8.5714 > I_3ph)
    v_flt_ok, m_flt_ok = pwr.verify_unbalanced_faults(
        z1=0.15j, z2=0.15j, z0=0.05j, reported={"i_slg_pu": 8.5714}
    )
    assert not v_flt_ok and m_flt_ok["slg_exceeds_3ph"] and abs(m_flt_ok["i_3ph_pu"] - 6.6667) < 0.001
    v_flt_bad, _ = pwr.verify_unbalanced_faults(
        z1=0.15j, z2=0.15j, z0=0.05j, z_f=0.05, reported={"i_slg_pu": 8.4853, "assumed_3ph_governing": True}
    )
    assert any("SLG_MISSING_3ZF_TRAP" in x for x in v_flt_bad)
    assert any("SLG_EXCEEDS_3PH_FAULT_TRAP" in x for x in v_flt_bad)

    # 2C. 3-Phase Feeder Voltage Drop (34 A, 300 ft, 8 AWG Cu R=0.78, X=0.065, PF=0.85, 480 V -> 12.32 V)
    v_vd_ok, m_vd_ok = pwr.verify_three_phase_voltage_drop(
        current_a=34.0, length_ft=300.0, r_ohm_per_1000ft=0.78, x_ohm_per_1000ft=0.065,
        power_factor=0.85, v_ll_rated=480.0, reported_v_drop_ll=12.32,
    )
    assert not v_vd_ok and abs(m_vd_ok["v_drop_ll_v"] - 12.32) < 0.05
    v_vd_bad, _ = pwr.verify_three_phase_voltage_drop(
        current_a=34.0, length_ft=300.0, r_ohm_per_1000ft=0.78, x_ohm_per_1000ft=0.065,
        power_factor=0.85, v_ll_rated=480.0, reported_v_drop_ll=14.22,
    )
    assert any("THREE_PHASE_VD_FACTOR2_TRAP" in x for x in v_vd_bad)

    # 2D. Motor Starting Dip (1000 kVA tx, 5.75% Z, 1000 kVA LR -> 5.44%)
    v_ms_ok, m_ms_ok = pwr.verify_motor_starting_dip(tx_kva=1000.0, tx_pct_z=5.75, motor_lr_kva=1000.0)
    assert not v_ms_ok and abs(m_ms_ok["dip_pct"] - 5.4374) < 0.05

    # 3. Adaptive Test-Time Budget Controller (Wald-SPRT + VoI)
    c1 = AdaptiveTestTimeBudgetController(max_tokens=30000, max_calls=10)
    c1.record_step(0, 1.0, True, 2000)
    c1.record_step(0, 1.0, True, 2000)
    c1.record_step(0, 1.0, True, 2000)
    act1, _ = c1.decide(0)
    assert act1 == "ACCEPT_EARLY", act1

    c2 = AdaptiveTestTimeBudgetController(max_tokens=30000, max_calls=10)
    c2.record_step(0, 0.80, False, 2000, answer_hash="h1")
    c2.record_step(0, 0.82, False, 2000, answer_hash="h2")
    c2.record_step(0, 0.79, False, 2000, answer_hash="h1")
    act2, _ = c2.decide(0)
    assert act2 == "ESCALATE_REDTEAM", act2

    c3 = AdaptiveTestTimeBudgetController(max_tokens=30000, max_calls=10)
    for _ in range(4):
        c3.record_step(0, 0.20, False, 2000)
    act3, _ = c3.decide(0)
    assert act3 == "STOP_STAGNANT", act3

    # 4. Unified Wave 53 Guard E2E
    sab = run_wave53_dynamics_powerpu_sprt_guard(
        dynamics_spec={
            "modal_mass": {"masses": [200.0, 100.0], "modes": [[0.5, 1.0]]},
            "modal_combination": {
                "omegas": [10.0, math.sqrt(104.0)], "zetas": [0.05, 0.05],
                "modal_responses": [100.0, -100.0], "reported_response": 141.421, "method_used": "srss",
            },
        },
        power_pu_spec={
            "per_unit": {
                "z_pu_old": 0.06j, "v_old_kv": 13.8, "s_old_mva": 10.0,
                "v_new_kv": 13.8, "s_new_mva": 25.0, "reported_z_pu_new": 0.024j,
            },
            "voltage_drop": {
                "current_a": 34.0, "length_ft": 300.0, "r_ohm_per_1000ft": 0.78, "x_ohm_per_1000ft": 0.065,
                "power_factor": 0.85, "v_ll_rated": 480.0, "reported_v_drop_ll": 14.22,
            },
        },
        budget_trace_spec={
            "max_tokens": 30000, "max_calls": 10, "require_active": True,
            "steps": [{"score": 0.2, "verified_pass": False, "tokens": 2000} for _ in range(4)],
        },
    )
    codes = {e["code"] for e in sab["blocking_errors"]}
    assert not sab["passed"] and codes == {
        "STRUCTURAL_DYNAMICS_MODAL_FAIL",
        "POWER_PERUNIT_FAULT_VD_FAIL",
        "ADAPTIVE_BUDGET_SPRT_HALT",
    }
    print("WAVE 53 SELFTESTS PASSED (Structural Dynamics CQC/SRSS/Isolation + 3-Ph Per-Unit/Faults/VD + SPRT Budget)")


if __name__ == "__main__":
    _run_selftests()
