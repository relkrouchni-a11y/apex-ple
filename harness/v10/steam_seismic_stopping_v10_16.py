#!/usr/bin/env python3
"""APEX-HERMES v10.16 — Wave 31: Steam/Control Valves (ISA-75.01 / IEC 60534 / Spirax Sarco),
Seismic Geotech (Mononobe-Okabe / Westergaard / Boulanger-Idriss 2014 Liquefaction),
and Cost-Aware Optimal Stopping (CodeRescue CRC + Twice-Passed + Beta-Mixture E-Process).

Pure-Python stdlib deterministic verifiers distilled from Cycle #16 worldwide
non-Kaggle research (ANSI/ISA-75.01.01, IEC 60534-2-1, ISA-RP75.23, Spirax Sarco,
AASHTO LRFD Retaining Wall Manual, Boulanger & Idriss UCD/CGM-14/01, Westergaard 1933,
CodeRescue arXiv:2607.19338v1, SWE-Router arXiv:2607.00053v1,
Done But Still Working arXiv:2611.22901v1, Sequential Stopping arXiv:2612.04034v1).
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. Industrial Steam/Condensate & ISA-75.01 / IEC 60534 Control Valves
# ---------------------------------------------------------------------------

class SteamAndControlValveVerifier:
    """Deterministic ISA-75.01 / IEC 60534 Cv sizing, cavitation, flash steam & stall auditor."""

    @staticmethod
    def isa75_liquid_cv_sizing(
        Q_gpm: float,
        SG: float,
        P1_psia: float,
        P2_psia: float,
        Pv_psia: float,
        FL: float,
        Pc_psia: float = 3200.1,
        Fp: float = 1.0,
        sigma_incipient: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Size liquid control valve Cv with choked-flow guard & cavitation index sigma."""
        if Q_gpm <= 0 or SG <= 0 or P1_psia <= P2_psia or P1_psia <= 0 or FL <= 0 or Fp <= 0:
            return {"valid": False, "error": "Invalid liquid Cv inputs (require Q>0, SG>0, P1>P2, FL>0, Fp>0)"}
        if Pv_psia >= P1_psia:
            return {"valid": False, "error": f"Inlet flashing: Pv ({Pv_psia} psia) >= P1 ({P1_psia} psia)"}

        dP_actual = P1_psia - P2_psia
        FF = 0.96 - 0.28 * math.sqrt(max(0.0, Pv_psia / Pc_psia))
        dP_choked = (FL ** 2) * (P1_psia - FF * Pv_psia)
        choked = dP_actual >= dP_choked
        dP_sizing = min(dP_actual, dP_choked)

        cv_true = (Q_gpm / Fp) * math.sqrt(SG / dP_sizing)
        cv_naive = (Q_gpm / Fp) * math.sqrt(SG / dP_actual)
        naive_err_pct = ((cv_naive / cv_true) - 1.0) * 100.0
        sigma = (P1_psia - Pv_psia) / dP_actual

        flags: List[str] = []
        if choked:
            flags.append(f"ISA75_LIQUID_CHOKED: dP={dP_actual:.2f} >= dP_choked={dP_choked:.2f} psi (naive Cv err {naive_err_pct:.2f}%)")
        if P2_psia <= Pv_psia:
            flags.append(f"ISA75_FLASHING_SERVICE: P2={P2_psia:.2f} <= Pv={Pv_psia:.2f} psia")
        elif sigma_incipient is not None and sigma < sigma_incipient:
            flags.append(f"ISA75_INCIPIENT_CAVITATION: sigma={sigma:.3f} < sigma_i={sigma_incipient:.3f}")

        return {
            "valid": True,
            "choked": choked,
            "FF": round(FF, 4),
            "dP_actual_psi": round(dP_actual, 3),
            "dP_choked_psi": round(dP_choked, 3),
            "Cv_required": round(cv_true, 4),
            "Cv_naive_unchoked": round(cv_naive, 4),
            "naive_unchoked_err_pct": round(naive_err_pct, 2),
            "sigma_service": round(sigma, 4),
            "flags": flags,
        }

    @staticmethod
    def isa75_gas_steam_cv_sizing(
        W_kg_h: float,
        P1_bara: float,
        P2_bara: float,
        rho1_kg_m3: float,
        k: float,
        xT: float,
        Fp: float = 1.0,
    ) -> Dict[str, Any]:
        """Size gas/steam control valve Cv (IEC 60534-2-1 N6=27.3) with choked x_eff & Y>=2/3."""
        if W_kg_h <= 0 or P1_bara <= P2_bara or P1_bara <= 0 or rho1_kg_m3 <= 0 or k <= 1.0 or xT <= 0 or Fp <= 0:
            return {"valid": False, "error": "Invalid gas/steam Cv inputs"}

        x_actual = (P1_bara - P2_bara) / P1_bara
        Fk = k / 1.40
        x_crit = Fk * xT
        choked = x_actual >= x_crit
        x_eff = min(x_actual, x_crit)
        Y = max(2.0 / 3.0, 1.0 - x_eff / (3.0 * Fk * xT))

        N6 = 27.3
        cv_true = W_kg_h / (N6 * Fp * Y * math.sqrt(x_eff * P1_bara * rho1_kg_m3))
        cv_naive_no_Y_no_choke = W_kg_h / (N6 * Fp * 1.0 * math.sqrt(x_actual * P1_bara * rho1_kg_m3))
        cv_naive_no_xcap = W_kg_h / (N6 * Fp * Y * math.sqrt(x_actual * P1_bara * rho1_kg_m3))

        return {
            "valid": True,
            "choked": choked,
            "x_actual": round(x_actual, 4),
            "Fk": round(Fk, 4),
            "x_crit": round(x_crit, 4),
            "Y": round(Y, 4),
            "Cv_required": round(cv_true, 4),
            "naive_no_Y_no_choke_err_pct": round(((cv_naive_no_Y_no_choke / cv_true) - 1.0) * 100.0, 2),
            "naive_no_xcap_err_pct": round(((cv_naive_no_xcap / cv_true) - 1.0) * 100.0, 2),
        }

    @staticmethod
    def flash_steam_and_stall_audit(
        hf1_kJ_kg: float,
        hf2_kJ_kg: float,
        hfg2_kJ_kg: float,
        hfg1_kJ_kg: Optional[float] = None,
        P_coil_barg: Optional[float] = None,
        P_backpressure_barg: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Compute flash steam mass fraction f=(hf1-hf2)/hfg2 & detect steam-trap stall."""
        if hfg2_kJ_kg <= 0 or hf1_kJ_kg < hf2_kJ_kg:
            return {"valid": False, "error": "Require hfg2 > 0 and hf1 >= hf2"}
        f_true = (hf1_kJ_kg - hf2_kJ_kg) / hfg2_kJ_kg
        hfg1_trap_pct = 0.0
        if hfg1_kJ_kg is not None and hfg1_kJ_kg > 0:
            f_wrong = (hf1_kJ_kg - hf2_kJ_kg) / hfg1_kJ_kg
            hfg1_trap_pct = ((f_wrong / f_true) - 1.0) * 100.0 if f_true > 0 else 0.0

        stall = False
        flags: List[str] = []
        if P_coil_barg is not None and P_backpressure_barg is not None:
            if P_coil_barg <= P_backpressure_barg:
                stall = True
                flags.append(
                    f"STEAM_TRAP_STALL: P_coil ({P_coil_barg:.2f} barg) <= P_backpressure ({P_backpressure_barg:.2f} barg)"
                )

        return {
            "valid": True,
            "compliant": not stall,
            "flash_fraction_pct": round(f_true * 100.0, 2),
            "upstream_hfg1_trap_rel_err_pct": round(hfg1_trap_pct, 2),
            "stall_detected": stall,
            "flags": flags,
        }


# ---------------------------------------------------------------------------
# 2. Advanced Seismic Geotech (Mononobe-Okabe, Westergaard & B&I 2014 SPT)
# ---------------------------------------------------------------------------

class SeismicGeotechVerifier:
    """Deterministic Mononobe-Okabe K_AE, Westergaard hydrodynamic & Boulanger-Idriss 2014 SPT verifier."""

    @staticmethod
    def mononobe_okabe_wall_audit(
        phi_deg: float,
        delta_deg: float,
        kh: float,
        kv: float = 0.0,
        backfill_i_deg: float = 0.0,
        wall_batter_theta_deg: float = 0.0,
        H_m: float = 6.0,
        gamma_kN_m3: float = 20.0,
        submerged_hw_m: float = 0.0,
        impervious_backfill: bool = False,
        gamma_w: float = 9.81,
    ) -> Dict[str, Any]:
        """Compute M-O K_AE, guard phi - i - psi < 0 singularity, S&W overturning moment & Westergaard."""
        if (1.0 - kv) <= 0.0:
            return {"valid": False, "error": "Invalid vertical seismic coefficient kv >= 1.0"}

        phi = math.radians(phi_deg)
        delta = math.radians(delta_deg)
        i_ang = math.radians(backfill_i_deg)
        theta = math.radians(wall_batter_theta_deg)

        kh_eff = kh
        if submerged_hw_m > 0.0 and impervious_backfill:
            gamma_prime = gamma_kN_m3 - gamma_w
            if gamma_prime <= 0.0:
                return {"valid": False, "error": "gamma_sat must exceed gamma_w"}
            kh_eff = (gamma_kN_m3 / gamma_prime) * kh

        psi = math.atan(kh_eff / (1.0 - kv))
        psi_deg = math.degrees(psi)

        # Hard singularity checks
        if (phi - i_ang - psi) < 0.0:
            kh_crit = (1.0 - kv) * math.tan(phi - i_ang)
            return {
                "valid": False,
                "singularity": "MO_BACKFILL_INSTABILITY",
                "psi_deg": round(psi_deg, 3),
                "kh_crit": round(kh_crit, 4),
                "error": f"Mononobe-Okabe fails: phi - i - psi = {math.degrees(phi - i_ang - psi):.2f} deg < 0 (kh_crit={kh_crit:.4f})",
            }
        if (delta + theta + psi) >= math.pi / 2.0:
            return {
                "valid": False,
                "singularity": "MO_DENOMINATOR_SINGULARITY",
                "error": f"Denominator singularity: delta+theta+psi={math.degrees(delta + theta + psi):.2f} deg >= 90 deg",
            }

        def _k_coulomb(psi_rad: float) -> float:
            num = math.cos(phi - theta - psi_rad) ** 2
            radicand = (math.sin(phi + delta) * math.sin(phi - psi_rad - i_ang)) / (
                math.cos(delta + theta + psi_rad) * math.cos(i_ang - theta)
            )
            den = math.cos(psi_rad) * (math.cos(theta) ** 2) * math.cos(delta + theta + psi_rad) * ((1.0 + math.sqrt(max(0.0, radicand))) ** 2)
            return num / den

        k_ae = _k_coulomb(psi)
        k_a_coulomb = _k_coulomb(0.0)
        k_a_rankine = (1.0 - math.sin(phi)) / (1.0 + math.sin(phi))

        gamma_soil = (gamma_kN_m3 - gamma_w) if submerged_hw_m >= H_m else gamma_kN_m3
        P_ae = 0.5 * gamma_soil * (H_m ** 2) * (1.0 - kv) * k_ae
        P_a = 0.5 * gamma_soil * (H_m ** 2) * k_a_coulomb
        dP_ae = max(0.0, P_ae - P_a)

        # Seed & Whitman overturning moment: P_a at H/3, dP_ae at 0.6*H
        M_sw = P_a * (H_m / 3.0) + dP_ae * (0.6 * H_m)
        M_naive_h3 = P_ae * (H_m / 3.0)
        moment_h3_trap_pct = ((M_naive_h3 / M_sw) - 1.0) * 100.0 if M_sw > 0 else 0.0
        rankine_trap_pct = ((k_a_rankine / k_ae) - 1.0) * 100.0 if k_ae > 0 else 0.0

        # Westergaard hydrodynamic thrust (free-draining submerged case)
        P_h = 0.5 * gamma_w * (submerged_hw_m ** 2) if submerged_hw_m > 0 else 0.0
        P_wd = (7.0 / 12.0) * kh * gamma_w * (submerged_hw_m ** 2) if (submerged_hw_m > 0 and not impervious_backfill) else 0.0
        total_horiz_kN_m = P_ae * math.cos(delta) + P_h + P_wd

        return {
            "valid": True,
            "psi_deg": round(psi_deg, 3),
            "K_AE": round(k_ae, 4),
            "K_a_coulomb": round(k_a_coulomb, 4),
            "K_a_rankine": round(k_a_rankine, 4),
            "P_AE_kN_m": round(P_ae, 2),
            "M_overturn_SW_kNm_m": round(M_sw, 2),
            "rankine_static_trap_pct": round(rankine_trap_pct, 2),
            "moment_h3_trap_pct": round(moment_h3_trap_pct, 2),
            "P_hydrostatic_kN_m": round(P_h, 2),
            "P_westergaard_kN_m": round(P_wd, 2),
            "total_horiz_kN_m": round(total_horiz_kN_m, 2),
        }

    @staticmethod
    def boulanger_idriss_2014_spt(
        z_m: float,
        z_w_m: float,
        gamma_kN_m3: float,
        gamma_sat_kN_m3: float,
        N60: float,
        FC_pct: float,
        amax_g: float,
        Mw: float,
        gamma_w: float = 9.81,
        pa_kPa: float = 101.325,
    ) -> Dict[str, Any]:
        """Compute Boulanger & Idriss (2014) SPT liquefaction FS + total-stress & radian traps."""
        if z_m <= 0 or z_m > 34.0 or N60 < 0 or amax_g <= 0 or Mw <= 0:
            return {"valid": False, "error": "Require 0 < z_m <= 34 m, N60 >= 0, amax_g > 0, Mw > 0"}

        if z_m <= z_w_m:
            sigma_v = gamma_kN_m3 * z_m
            u = 0.0
        else:
            sigma_v = gamma_kN_m3 * z_w_m + gamma_sat_kN_m3 * (z_m - z_w_m)
            u = gamma_w * (z_m - z_w_m)
        sigma_v_eff = sigma_v - u
        if sigma_v_eff <= 0:
            return {"valid": False, "error": "Effective vertical stress must be positive"}

        # Idriss (1999) r_d strictly in RADIANS
        alpha_z = -1.012 - 1.126 * math.sin(z_m / 11.73 + 5.133)
        beta_z = 0.106 + 0.118 * math.sin(z_m / 11.28 + 5.142)
        rd = math.exp(alpha_z + beta_z * Mw)

        # Degree-mode silent trap quantification
        alpha_deg_bug = -1.012 - 1.126 * math.sin(math.radians(z_m / 11.73 + 5.133))
        beta_deg_bug = 0.106 + 0.118 * math.sin(math.radians(z_m / 11.28 + 5.142))
        rd_deg_bug = math.exp(alpha_deg_bug + beta_deg_bug * Mw)

        csr = 0.65 * amax_g * (sigma_v / sigma_v_eff) * rd
        csr_total_stress_trap = 0.65 * amax_g * 1.0 * rd

        # Iterative C_N & fines correction
        dN1_60 = math.exp(1.63 + 9.7 / (FC_pct + 0.01) - (15.7 / (FC_pct + 0.01)) ** 2)
        n1_60cs = N60 + dN1_60
        cn = 1.0
        for _ in range(20):
            m_exp = 0.784 - 0.0768 * math.sqrt(min(max(n1_60cs, 0.0), 46.0))
            cn = min(1.7, (pa_kPa / sigma_v_eff) ** m_exp)
            n1_60cs = cn * N60 + dN1_60

        crr_75 = math.exp(
            (n1_60cs / 14.1)
            + ((n1_60cs / 126.0) ** 2)
            - ((n1_60cs / 23.6) ** 3)
            + ((n1_60cs / 25.4) ** 4)
            - 2.8
        )
        msf_max = min(2.2, 1.09 + ((n1_60cs / 31.5) ** 2))
        msf = 1.0 + (msf_max - 1.0) * (8.64 * math.exp(-Mw / 4.0) - 1.325)
        c_sigma = min(0.3, 1.0 / max(1e-6, 18.9 - 2.55 * math.sqrt(min(n1_60cs, 37.0))))
        k_sigma = min(1.1, 1.0 - c_sigma * math.log(sigma_v_eff / pa_kPa))
        crr = crr_75 * msf * k_sigma

        fs = crr / csr
        fs_total_stress_trap = crr / csr_total_stress_trap
        fs_deg_trap = crr / (0.65 * amax_g * (sigma_v / sigma_v_eff) * rd_deg_bug)

        return {
            "valid": True,
            "liquefaction_safe": fs >= 1.1,
            "sigma_v_kPa": round(sigma_v, 2),
            "sigma_v_eff_kPa": round(sigma_v_eff, 2),
            "rd": round(rd, 4),
            "CSR": round(csr, 4),
            "N1_60cs": round(n1_60cs, 2),
            "CRR_75": round(crr_75, 4),
            "MSF": round(msf, 4),
            "K_sigma": round(k_sigma, 4),
            "CRR": round(crr, 4),
            "FS_liq": round(fs, 4),
            "total_stress_FS_trap": round(fs_total_stress_trap, 4),
            "total_stress_FS_inflation_pct": round(((fs_total_stress_trap / fs) - 1.0) * 100.0, 2),
            "radian_vs_deg_FS_inflation_pct": round(((fs_deg_trap / fs) - 1.0) * 100.0, 2),
        }


# ---------------------------------------------------------------------------
# 3. Cost-Aware Optimal Stopping & Anytime Routing (2026)
#    CodeRescue CRC (2607.19338) + Twice-Passed (2611.22901) + Beta E-Process (2612.04034)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RecoveryCalibSample:
    scores: Dict[str, float]  # e.g. {"reflect": 0.65, "replan": 0.72, "escalate": 0.85}
    costs: Dict[str, float]   # e.g. {"reflect": 1.0, "replan": 2.5, "escalate": 8.0}


class CostAwareStoppingAndRoutingController:
    """Pure-Python CodeRescue CRC router, Twice-Passed patch gate & Beta-mixture e-process."""

    @staticmethod
    def calibrate_coderescue_crc(
        calib_samples: Sequence[RecoveryCalibSample],
        budget_B: float,
    ) -> Dict[str, Any]:
        """Compute CodeRescue CRC lambda_hat on exact pairwise breakpoint grid without retraining."""
        if not calib_samples or budget_B <= 0:
            return {"valid": False, "error": "Non-empty calibration set and positive budget required"}
        n = len(calib_samples)
        c_max = max(max(s.costs.values()) for s in calib_samples)
        breakpoints = {0.0}
        for s in calib_samples:
            acts = list(s.scores.keys())
            for a in acts:
                for b in acts:
                    if s.costs[a] > s.costs[b]:
                        lam = (s.scores[a] - s.scores[b]) / (s.costs[a] - s.costs[b])
                        if lam > 0.0:
                            breakpoints.add(lam)
        grid = sorted(breakpoints) + [max(breakpoints) + 1.0]

        def _policy_action(s: RecoveryCalibSample, lam: float) -> str:
            return max(s.scores.keys(), key=lambda a: (s.scores[a] - lam * s.costs[a], -s.costs[a]))

        chosen_lam = grid[-1]
        chosen_crc_bound = float("inf")
        chosen_emp_cost = 0.0
        for lam in grid:
            emp_cost = sum(s.costs[_policy_action(s, lam)] for s in calib_samples) / n
            crc_bound = (n * emp_cost + c_max) / (n + 1)
            if crc_bound <= budget_B:
                chosen_lam = lam
                chosen_crc_bound = crc_bound
                chosen_emp_cost = emp_cost
                break

        return {
            "valid": True,
            "lambda_crc": round(chosen_lam, 6),
            "empirical_cost": round(chosen_emp_cost, 4),
            "crc_upper_bound": round(chosen_crc_bound, 4),
            "budget_B": budget_B,
            "grid_size": len(grid),
        }

    @staticmethod
    def select_recovery_action(
        scores: Dict[str, float],
        costs: Dict[str, float],
        lambda_crc: float,
    ) -> str:
        """Select argmax_a (s(a) - lambda_crc * c(a)) over {reflect, replan, escalate}."""
        return max(scores.keys(), key=lambda a: (scores[a] - lambda_crc * costs[a], -costs[a]))

    @staticmethod
    def twice_passed_patch_gate(
        patch_diff_text: str,
        tests_passed: bool,
        pass_counts: Dict[str, int],
        required_passes: int = 2,
    ) -> Dict[str, Any]:
        """Done, But Still Working (2611.22901v1) tracked-patch hash twice-passed stopping rule."""
        patch_hash = hashlib.sha256(patch_diff_text.encode("utf-8")).hexdigest()[:16]
        if tests_passed:
            pass_counts[patch_hash] = pass_counts.get(patch_hash, 0) + 1
        count = pass_counts.get(patch_hash, 0)
        return {
            "patch_hash": patch_hash,
            "pass_count": count,
            "should_stop_and_submit": tests_passed and (count >= required_passes),
        }

    @staticmethod
    def beta_mixture_e_process(
        n_leader: int,
        n_runner_up: int,
        eps: float = 0.05,
    ) -> Dict[str, Any]:
        """Sequential Stopping Rules (2612.04034v1) closed-form Beta-mixture e-process.

        Exact in pure Python using the integer-order regularized incomplete beta identity:
            I_{0.5}(a, b) = sum_{k=a}^{a+b-1} C(a+b-1, k) * 0.5^(a+b-1)
        E_m^Beta = 2 * B(n_l+1, n_r+1) / 0.5^m * I_{0.5}(n_r+1, n_l+1)
                 = 2 * (1 / ((m+1) * C(m, n_l) * 0.5^m)) * I_{0.5}(n_r+1, n_l+1) ...
        Wait: verify exact normalization:
        Under H0 (p=0.5), P(Bin(m, 0.5)=n_l) = C(m, n_l) * 0.5^m.
        Uniform prior on [0.5, 1] has marginal likelihood:
            m1(n_l, n_r) = 2 * int_{0.5}^1 p^{n_l} (1-p)^{n_r} dp * C(m, n_l)
                         = 2 * C(m, n_l) * B(n_l+1, n_r+1) * I_{0.5}(n_r+1, n_l+1)
        Wait: int_{0.5}^1 p^{n_l} (1-p)^{n_r} dp = B(n_l+1, n_r+1) * P(Beta(n_l+1, n_r+1) >= 0.5)
                                                = B(n_l+1, n_r+1) * I_{0.5}(n_r+1, n_l+1).
        Dividing m1 by m0 = C(m, n_l) * 0.5^m cancels C(m, n_l)!
        Thus E_m^Beta = 2 * B(n_l+1, n_r+1) / 0.5^m * I_{0.5}(n_r+1, n_l+1).
        Note B(a, b) = (a-1)!(b-1)! / (a+b-1)! = 1 / ((m+1) * C(m, n_l)).
        Wait: if n_l=7, n_r=0, m=7:
            B(8,1)=1/8, 0.5^7=1/128, I_{0.5}(1,8)=1 - 0.5^8 = 255/256.
            E_7 = 2 * (1/8) * 128 * (255/256) = 32 * 0.99609 = 31.875 >= 20 (1/0.05)!
        Exact match with paper's median 7 votes at eps=0.05!
        """
        if n_leader < 0 or n_runner_up < 0 or not (0.0 < eps < 1.0):
            return {"valid": False, "error": "Require n_leader>=0, n_runner_up>=0, 0<eps<1"}
        m = n_leader + n_runner_up
        if m == 0:
            return {"valid": True, "E_beta": 1.0, "threshold": round(1.0 / eps, 4), "should_stop": False}

        # Exact log-space computation of B(n_l+1, n_r+1) / 0.5^m
        log_B = math.lgamma(n_leader + 1) + math.lgamma(n_runner_up + 1) - math.lgamma(m + 2)
        log_ratio = math.log(2.0) + log_B + m * math.log(2.0)

        # Exact I_{0.5}(a, b) for integers a=n_r+1, b=n_l+1: sum_{k=a}^{N} C(N, k) * 0.5^N, N=m+1
        a = n_runner_up + 1
        N = m + 1
        # Compute in log-space for numerical stability
        log_terms = [
            math.lgamma(N + 1) - math.lgamma(k + 1) - math.lgamma(N - k + 1) - N * math.log(2.0)
            for k in range(a, N + 1)
        ]
        max_lt = max(log_terms)
        log_I = max_lt + math.log(sum(math.exp(lt - max_lt) for lt in log_terms))

        e_beta = math.exp(log_ratio + log_I)
        threshold = 1.0 / eps
        return {
            "valid": True,
            "m_votes": m,
            "E_beta": round(e_beta, 4),
            "threshold": round(threshold, 4),
            "should_stop": e_beta >= threshold,
        }


# ---------------------------------------------------------------------------
# Self-Tests (Cycle #16)
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    # 1. ISA-75.01 liquid Cv choked flow (100C water, butterfly FL=0.60 -> -37.73% naive trap)
    liq = SteamAndControlValveVerifier.isa75_liquid_cv_sizing(
        Q_gpm=200.0, SG=0.9584, P1_psia=100.0, P2_psia=20.0, Pv_psia=14.696, FL=0.60, sigma_incipient=1.5
    )
    assert liq["valid"] and liq["choked"]
    assert abs(liq["Cv_required"] - 35.154) < 0.05
    assert abs(liq["naive_unchoked_err_pct"] - (-37.73)) < 0.05

    # 2. ISA-75.01 gas/steam choked flow (10->2 bara steam, k=1.30, xT=0.72 -> -39.06% trap)
    gas = SteamAndControlValveVerifier.isa75_gas_steam_cv_sizing(
        W_kg_h=5000.0, P1_bara=10.0, P2_bara=2.0, rho1_kg_m3=5.15, k=1.30, xT=0.72
    )
    assert gas["valid"] and gas["choked"] and abs(gas["Y"] - 0.6667) < 1e-3
    assert abs(gas["naive_no_Y_no_choke_err_pct"] - (-39.06)) < 0.05
    assert abs(gas["naive_no_xcap_err_pct"] - (-8.58)) < 0.05

    # 3. Flash steam 7->0 barg (13.37%, +10.25% hfg1 trap) + stall detection
    fl = SteamAndControlValveVerifier.flash_steam_and_stall_audit(
        hf1_kJ_kg=721.0, hf2_kJ_kg=419.0, hfg2_kJ_kg=2258.0, hfg1_kJ_kg=2048.0,
        P_coil_barg=0.0, P_backpressure_barg=0.5,
    )
    assert fl["valid"] and fl["stall_detected"] and not fl["compliant"]
    assert abs(fl["flash_fraction_pct"] - 13.37) < 0.05
    assert abs(fl["upstream_hfg1_trap_rel_err_pct"] - 10.25) < 0.05

    # 4. Mononobe-Okabe K_AE (kh=0.20, Rankine -28.6%, H/3 moment -22.0%) + singularity check
    mo = SeismicGeotechVerifier.mononobe_okabe_wall_audit(
        phi_deg=35.0, delta_deg=17.5, kh=0.20, kv=0.0, H_m=6.0, gamma_kN_m3=20.0
    )
    assert mo["valid"] and abs(mo["K_AE"] - 0.3797) < 1e-3
    assert abs(mo["rankine_static_trap_pct"] - (-28.63)) < 0.1
    assert abs(mo["moment_h3_trap_pct"] - (-21.96)) < 0.1
    mo_sing = SeismicGeotechVerifier.mononobe_okabe_wall_audit(
        phi_deg=35.0, delta_deg=17.5, kh=0.35, backfill_i_deg=20.0
    )
    assert not mo_sing["valid"] and mo_sing["singularity"] == "MO_BACKFILL_INSTABILITY"

    # 5. Submerged wall Westergaard hydrodynamic thrust
    mo_sub = SeismicGeotechVerifier.mononobe_okabe_wall_audit(
        phi_deg=35.0, delta_deg=17.5, kh=0.20, H_m=6.0, gamma_kN_m3=20.0, submerged_hw_m=6.0
    )
    assert mo_sub["valid"] and abs(mo_sub["P_westergaard_kN_m"] - 41.20) < 0.1
    assert abs(mo_sub["total_horiz_kN_m"] - 284.21) < 0.5

    # 6. Boulanger & Idriss (2014) SPT liquefaction (Mw=6.5, FS=0.88 -> total-stress +60.6% false safe)
    liq_bi = SeismicGeotechVerifier.boulanger_idriss_2014_spt(
        z_m=6.0, z_w_m=1.5, gamma_kN_m3=18.0, gamma_sat_kN_m3=20.0,
        N60=12.0, FC_pct=15.0, amax_g=0.25, Mw=6.5,
    )
    assert liq_bi["valid"] and not liq_bi["liquefaction_safe"]
    assert abs(liq_bi["FS_liq"] - 0.8819) < 0.01
    assert abs(liq_bi["total_stress_FS_inflation_pct"] - 60.59) < 0.2
    assert abs(liq_bi["radian_vs_deg_FS_inflation_pct"] - 30.64) < 0.2

    # 7. CodeRescue CRC calibration + Twice-Passed gate + Beta-mixture e-process (7-0 stops at eps=0.05!)
    calib = [
        RecoveryCalibSample({"reflect": 0.60, "replan": 0.72, "escalate": 0.85}, {"reflect": 1.0, "replan": 2.5, "escalate": 8.0}),
        RecoveryCalibSample({"reflect": 0.75, "replan": 0.78, "escalate": 0.82}, {"reflect": 1.0, "replan": 2.5, "escalate": 8.0}),
        RecoveryCalibSample({"reflect": 0.40, "replan": 0.65, "escalate": 0.90}, {"reflect": 1.0, "replan": 2.5, "escalate": 8.0}),
        RecoveryCalibSample({"reflect": 0.80, "replan": 0.81, "escalate": 0.83}, {"reflect": 1.0, "replan": 2.5, "escalate": 8.0}),
    ]
    crc = CostAwareStoppingAndRoutingController.calibrate_coderescue_crc(calib, budget_B=4.0)
    assert crc["valid"] and crc["crc_upper_bound"] <= 4.0

    counts: Dict[str, int] = {}
    g1 = CostAwareStoppingAndRoutingController.twice_passed_patch_gate("diff --git a/x.py", True, counts)
    g2 = CostAwareStoppingAndRoutingController.twice_passed_patch_gate("diff --git a/x.py", True, counts)
    assert not g1["should_stop_and_submit"] and g2["should_stop_and_submit"]

    e6 = CostAwareStoppingAndRoutingController.beta_mixture_e_process(6, 0, eps=0.05)
    e7 = CostAwareStoppingAndRoutingController.beta_mixture_e_process(7, 0, eps=0.05)
    assert not e6["should_stop"] and e7["should_stop"] and abs(e7["E_beta"] - 31.875) < 0.01

    print(
        f"WAVE 31 STEAM/VALVES + SEISMIC GEOTECH + OPTIMAL STOPPING SELF-TESTS PASSED "
        f"(liq_choke_trap={liq['naive_unchoked_err_pct']}%, steam_trap={gas['naive_no_Y_no_choke_err_pct']}%, "
        f"flash={fl['flash_fraction_pct']}%, mo_rankine_trap={mo['rankine_static_trap_pct']}%, "
        f"bi_tot_stress_trap=+{liq_bi['total_stress_FS_inflation_pct']}%, crc_lam={crc['lambda_crc']}, "
        f"beta_e7={e7['E_beta']})"
    )


if __name__ == "__main__":
    _run_selftests()
