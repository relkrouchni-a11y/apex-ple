"""
APEX-HERMES v10.42 — Wave 56 Deterministic Verifiers & Conformal Risk Calibration Gate
======================================================================================
Pure Python stdlib (zero external dependencies). Three orthogonal Stage-2 guards:
  1. BucklingAndPlateStabilityVerifier:
     - Euler vs Johnson parabolic column buckling (C_c = sqrt(2*pi^2*E/S_y)),
       weak-axis r_min = sqrt(I_min/A), end-condition K factors, AISC 360 E3 check.
     - Eccentric column secant formula (radians guard) + AISC Appendix 8 B1 moment
       amplification (>= 1.0 clamp).
     - Thin-plate elastic buckling (Timoshenko/Roark: k*pi^2*E/(12*(1-nu^2))*(t/b)^2).
     - Catches: I_max vs I_min trap, cantilever K=1 vs K=2 (4x) trap, Euler below C_c
       trap, omitting 1/(1-nu^2) (-9% at nu=0.3), B1 < 1.0 & degrees-in-sec() traps.
  2. PowerElectronicsConverterVerifier:
     - Ideal Buck & Boost CCM vs DCM boundary (L_crit), inductor ripple Delta_I_L,
       Boost I_L_avg = I_out/(1-D), ESR-dominated output ripple, magnetic core flux
       density B_pk = L*I_L_pk/(N*A_e) vs B_sat.
     - Coupled electro-thermal MOSFET junction iteration R_DS_on(T_j) vs cold 25C trap.
     - Catches: Boost I_L_avg=I_out trap, ignored R_ESR ripple, A_e in mm^2 (10^6x),
       CCM assumed in DCM (L < L_crit), and cold-25C R_DS_on false-PASS trap.
  3. ConformalRiskCalibrationGate:
     - Split-conformal finite-sample quantile ceil((n+1)*(1-alpha)), exact binomial
       Clopper-Pearson & Hoeffding UCB on false-acceptance rate (FAR), 3-way routing
       (FAST_ACCEPT / TARGETED_RECHECK / ESCALATE_REDTEAM_MOA), config-shift guard
       (arXiv:2608.01460), and overconfident heuristic threshold trap detection
       (Conformal Cascade 2607.25018, CIC 2607.04430, BCEA 2606.16667, CROP 2605.30085).
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# =============================================================================
# 1. Column Buckling (Euler/Johnson/Secant/B1) & Thin-Plate Stability Verifier
# =============================================================================

class BucklingAndPlateStabilityVerifier:
    """Deterministic verifier for column buckling, eccentric secant/B1, and thin-plate buckling."""

    THEORETICAL_K = {
        "fixed_fixed": 0.5,
        "fixed_pinned": 0.7,
        "pinned_pinned": 1.0,
        "fixed_free": 2.0,
        "cantilever": 2.0,
    }
    AISC_K = {
        "fixed_fixed": 0.65,
        "fixed_pinned": 0.80,
        "pinned_pinned": 1.0,
        "fixed_free": 2.1,
        "cantilever": 2.1,
    }

    @classmethod
    def verify_column_buckling(
        cls,
        length: float,
        area: float,
        i_min: float,
        e_mod: float,
        s_y: float,
        k_factor: Optional[float] = None,
        end_condition: str = "pinned_pinned",
        use_aisc_k: bool = False,
        i_max: Optional[float] = None,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[str] = []
        warnings: List[str] = []

        if length <= 0.0 or area <= 0.0 or i_min <= 0.0 or e_mod <= 0.0 or s_y <= 0.0:
            errors.append("BUCKLING_INVALID_PARAMS: length, area, i_min, e_mod, s_y must be > 0")
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        k_table = cls.AISC_K if use_aisc_k else cls.THEORETICAL_K
        k_eff = float(k_factor) if k_factor is not None else k_table.get(end_condition, 1.0)
        if k_eff <= 0.0:
            errors.append(f"BUCKLING_INVALID_K: k_eff={k_eff} must be > 0")
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        r_min = math.sqrt(i_min / area)
        sr = (k_eff * length) / r_min
        c_c = math.sqrt(2.0 * (math.pi ** 2) * e_mod / s_y)

        sigma_euler = (math.pi ** 2) * e_mod / (sr ** 2)
        p_euler = sigma_euler * area
        sigma_johnson = s_y - ((s_y / (2.0 * math.pi)) ** 2) * ((sr ** 2) / e_mod)
        p_johnson = sigma_johnson * area

        if sr >= c_c:
            regime = "euler"
            sigma_cr = sigma_euler
            p_cr = p_euler
        else:
            regime = "johnson"
            sigma_cr = sigma_johnson
            p_cr = p_johnson

        # AISC 360-22 E3 cross-check
        fy_over_fe = s_y / sigma_euler
        f_cr_aisc = ((0.658 ** fy_over_fe) * s_y) if fy_over_fe <= 2.25 else (0.877 * sigma_euler)

        computed: Dict[str, Any] = {
            "k_eff": k_eff,
            "r_min": r_min,
            "slenderness_sr": sr,
            "transition_c_c": c_c,
            "regime": regime,
            "sigma_euler": sigma_euler,
            "p_euler": p_euler,
            "sigma_cr": sigma_cr,
            "p_cr": p_cr,
            "aisc_e3_f_cr": f_cr_aisc,
            "aisc_e3_p_n": f_cr_aisc * area,
        }

        if claimed:
            if "p_cr" in claimed:
                c_p = float(claimed["p_cr"])
                if abs(c_p - p_cr) > rel_tol * max(abs(p_cr), 1e-12):
                    # Diagnose specific silent traps
                    if end_condition in ("fixed_free", "cantilever") and abs(c_p - p_cr * (k_eff ** 2)) <= 0.04 * (p_cr * (k_eff ** 2)):
                        errors.append(
                            f"BUCKLING_CANTILEVER_K_TRAP: claimed P_cr={c_p:.4g} matches K=1.0 instead of "
                            f"K={k_eff} ({k_eff**2:.2f}x non-conservative overprediction; exact P_cr={p_cr:.4g})"
                        )
                    elif i_max is not None and i_max > i_min:
                        r_max = math.sqrt(i_max / area)
                        sr_max = (k_eff * length) / r_max
                        p_imax = ((math.pi ** 2) * e_mod / (sr_max ** 2)) * area if sr_max >= c_c else (
                            (s_y - ((s_y / (2.0 * math.pi)) ** 2) * ((sr_max ** 2) / e_mod)) * area
                        )
                        if abs(c_p - p_imax) <= 0.04 * max(abs(p_imax), 1e-12):
                            errors.append(
                                f"BUCKLING_IMAX_WEAK_AXIS_TRAP: claimed P_cr={c_p:.4g} used strong-axis I_max "
                                f"instead of weak-axis I_min (exact P_cr={p_cr:.4g})"
                            )
                        elif regime == "johnson" and abs(c_p - p_euler) <= 0.03 * abs(p_euler):
                            errors.append(
                                f"BUCKLING_EULER_BELOW_CC_TRAP: SR={sr:.2f} < C_c={c_c:.2f} requires Johnson "
                                f"parabolic (P_cr={p_cr:.4g}), not Euler (P_e={p_euler:.4g})"
                            )
                        else:
                            errors.append(f"BUCKLING_PCR_MISMATCH: claimed={c_p:.4g} vs exact={p_cr:.4g}")
                    elif regime == "johnson" and abs(c_p - p_euler) <= 0.03 * abs(p_euler):
                        errors.append(
                            f"BUCKLING_EULER_BELOW_CC_TRAP: SR={sr:.2f} < C_c={c_c:.2f} requires Johnson "
                            f"parabolic (P_cr={p_cr:.4g}), not Euler (P_e={p_euler:.4g})"
                        )
                    else:
                        errors.append(f"BUCKLING_PCR_MISMATCH: claimed={c_p:.4g} vs exact={p_cr:.4g}")

            if "sigma_cr" in claimed:
                c_s = float(claimed["sigma_cr"])
                if c_s > s_y * (1.0 + 1e-6):
                    errors.append(
                        f"BUCKLING_STRESS_EXCEEDS_YIELD_TRAP: claimed sigma_cr={c_s:.4g} > S_y={s_y:.4g}"
                    )
                elif abs(c_s - sigma_cr) > rel_tol * max(abs(sigma_cr), 1e-12):
                    errors.append(f"BUCKLING_SIGMA_CR_MISMATCH: claimed={c_s:.4g} vs exact={sigma_cr:.4g}")

            if "regime" in claimed and str(claimed["regime"]).lower() != regime:
                errors.append(
                    f"BUCKLING_REGIME_MISMATCH: claimed='{claimed['regime']}' vs exact='{regime}' "
                    f"(SR={sr:.2f}, C_c={c_c:.2f})"
                )

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}

    @staticmethod
    def verify_secant_and_b1(
        p_load: float,
        area: float,
        e_mod: float,
        r_gyr: float,
        k_length: float,
        eccentricity: Optional[float] = None,
        c_fiber: Optional[float] = None,
        m1_over_m2: Optional[float] = None,
        alpha_aisc: float = 1.0,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[str] = []
        computed: Dict[str, Any] = {}

        if p_load <= 0.0 or area <= 0.0 or e_mod <= 0.0 or r_gyr <= 0.0 or k_length <= 0.0:
            errors.append("SECANT_B1_INVALID_PARAMS: inputs must be > 0")
            return {"passed": False, "errors": errors, "computed": computed}

        i_axis = area * (r_gyr ** 2)
        p_e1 = (math.pi ** 2) * e_mod * i_axis / (k_length ** 2)
        computed["p_e1"] = p_e1

        # Eccentric Secant Formula
        if eccentricity is not None and c_fiber is not None:
            arg_rad = (k_length / (2.0 * r_gyr)) * math.sqrt(p_load / (e_mod * area))
            computed["secant_arg_rad"] = arg_rad
            if arg_rad >= 0.5 * math.pi:
                errors.append(
                    f"SECANT_ARG_INSTABILITY: arg={arg_rad:.4f} rad >= pi/2 (load P >= P_e1)"
                )
            else:
                ec_r2 = (eccentricity * c_fiber) / (r_gyr ** 2)
                sigma_max = (p_load / area) * (1.0 + ec_r2 / math.cos(arg_rad))
                # Degrees trap reference
                sigma_deg_trap = (p_load / area) * (1.0 + ec_r2 / math.cos(math.radians(arg_rad)))
                computed["sigma_max_secant"] = sigma_max
                if claimed and "sigma_max_secant" in claimed:
                    c_sm = float(claimed["sigma_max_secant"])
                    if abs(c_sm - sigma_max) > rel_tol * abs(sigma_max):
                        if abs(c_sm - sigma_deg_trap) <= 0.03 * abs(sigma_deg_trap):
                            errors.append(
                                f"SECANT_DEGREES_INSTEAD_OF_RADIANS_TRAP: claimed={c_sm:.4g} used degrees "
                                f"inside sec(...) instead of radians (exact={sigma_max:.4g})"
                            )
                        else:
                            errors.append(
                                f"SECANT_SIGMA_MAX_MISMATCH: claimed={c_sm:.4g} vs exact={sigma_max:.4g}"
                            )

        # AISC 360 Appendix 8 B1 Moment Amplifier
        if m1_over_m2 is not None:
            c_m = 0.6 - 0.4 * m1_over_m2
            denom = 1.0 - (alpha_aisc * p_load / p_e1)
            computed["c_m"] = c_m
            if denom <= 0.0:
                errors.append(
                    f"B1_ELASTIC_INSTABILITY: alpha*P_r={alpha_aisc*p_load:.4g} >= P_e1={p_e1:.4g}"
                )
            else:
                b1_raw = c_m / denom
                b1 = max(1.0, b1_raw)
                computed["b1_raw"] = b1_raw
                computed["b1"] = b1
                if claimed and "b1" in claimed:
                    c_b1 = float(claimed["b1"])
                    if c_b1 < 1.0 - 1e-9:
                        errors.append(
                            f"AISC_B1_BELOW_ONE_TRAP: claimed B1={c_b1:.4f} < 1.0 (must clamp B1 >= 1.0; exact={b1:.4f})"
                        )
                    elif abs(c_b1 - b1) > rel_tol * b1:
                        errors.append(f"AISC_B1_MISMATCH: claimed={c_b1:.4f} vs exact={b1:.4f}")

        return {"passed": len(errors) == 0, "errors": errors, "computed": computed}

    @staticmethod
    def verify_thin_plate_buckling(
        e_mod: float,
        nu: float,
        width_b: float,
        thickness_t: float,
        k_plate: float = 4.0,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[str] = []
        if e_mod <= 0.0 or not (0.0 <= nu < 0.5) or width_b <= 0.0 or thickness_t <= 0.0 or k_plate <= 0.0:
            errors.append("PLATE_INVALID_PARAMS: invalid material or geometry parameter")
            return {"passed": False, "errors": errors, "computed": {}}

        sigma_cr = k_plate * ((math.pi ** 2) * e_mod / (12.0 * (1.0 - nu ** 2))) * ((thickness_t / width_b) ** 2)
        sigma_no_nu = k_plate * ((math.pi ** 2) * e_mod / 12.0) * ((thickness_t / width_b) ** 2)
        computed = {"sigma_cr": sigma_cr, "b_over_t": width_b / thickness_t, "k_plate": k_plate}

        if claimed and "sigma_cr" in claimed:
            c_sc = float(claimed["sigma_cr"])
            if abs(c_sc - sigma_cr) > rel_tol * sigma_cr:
                if nu > 0.05 and abs(c_sc - sigma_no_nu) <= 0.02 * sigma_no_nu:
                    errors.append(
                        f"PLATE_OMITTED_POISSON_FACTOR_TRAP: claimed sigma_cr={c_sc:.4g} omitted "
                        f"1/(1 - nu^2) factor (exact={sigma_cr:.4g})"
                    )
                else:
                    errors.append(f"PLATE_SIGMA_CR_MISMATCH: claimed={c_sc:.4g} vs exact={sigma_cr:.4g}")

        return {"passed": len(errors) == 0, "errors": errors, "computed": computed}


# =============================================================================
# 2. Power Electronics Converter, Core Saturation & Thermal Junction Verifier
# =============================================================================

class PowerElectronicsConverterVerifier:
    """Deterministic verifier for Buck/Boost CCM/DCM, ESR ripple, core saturation, and MOSFET hot Tj."""

    @staticmethod
    def verify_dcdc_converter(
        topology: str,  # "buck" | "boost"
        v_in: float,
        v_out: float,
        i_out: float,
        f_sw_hz: float,
        l_h: float,
        c_out_f: float,
        r_esr_ohm: float = 0.0,
        n_turns: Optional[int] = None,
        a_e_m2: Optional[float] = None,
        b_sat_t: Optional[float] = None,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.025,
    ) -> Dict[str, Any]:
        errors: List[str] = []
        warnings: List[str] = []
        topo = topology.lower()

        if topo not in ("buck", "boost"):
            errors.append(f"DCDC_UNSUPPORTED_TOPOLOGY: {topology}")
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}
        if v_in <= 0.0 or v_out <= 0.0 or i_out <= 0.0 or f_sw_hz <= 0.0 or l_h <= 0.0 or c_out_f <= 0.0:
            errors.append("DCDC_INVALID_PARAMS: electrical parameters must be > 0")
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        r_load = v_out / i_out
        if topo == "buck":
            if v_out >= v_in:
                errors.append(f"BUCK_INVALID_RATIO: V_out={v_out} >= V_in={v_in}")
                return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}
            duty = v_out / v_in
            delta_i_l = (v_in - v_out) * duty / (f_sw_hz * l_h)
            i_l_avg = i_out
            l_crit = (1.0 - duty) * r_load / (2.0 * f_sw_hz)
            i_l_pk = i_l_avg + 0.5 * delta_i_l
            delta_v_c = delta_i_l / (8.0 * f_sw_hz * c_out_f)
            delta_v_esr = delta_i_l * r_esr_ohm
        else:  # boost
            if v_out <= v_in:
                errors.append(f"BOOST_INVALID_RATIO: V_out={v_out} <= V_in={v_in}")
                return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}
            duty = 1.0 - (v_in / v_out)
            delta_i_l = v_in * duty / (f_sw_hz * l_h)
            i_l_avg = i_out / (1.0 - duty)
            l_crit = duty * ((1.0 - duty) ** 2) * r_load / (2.0 * f_sw_hz)
            i_l_pk = i_l_avg + 0.5 * delta_i_l
            delta_v_c = i_out * duty / (f_sw_hz * c_out_f)
            delta_v_esr = i_l_pk * r_esr_ohm

        is_ccm = (l_h > l_crit) and (delta_i_l < 2.0 * i_l_avg)
        delta_v_total = delta_v_c + delta_v_esr

        computed: Dict[str, Any] = {
            "topology": topo,
            "duty": duty,
            "r_load_ohm": r_load,
            "i_l_avg_a": i_l_avg,
            "delta_i_l_a": delta_i_l,
            "i_l_pk_a": i_l_pk,
            "l_crit_h": l_crit,
            "is_ccm": is_ccm,
            "delta_v_c_v": delta_v_c,
            "delta_v_esr_v": delta_v_esr,
            "delta_v_total_v": delta_v_total,
        }

        b_pk: Optional[float] = None
        if n_turns is not None and a_e_m2 is not None and n_turns > 0 and a_e_m2 > 0.0:
            b_pk = (l_h * i_l_pk) / (n_turns * a_e_m2)
            computed["b_pk_t"] = b_pk
            if b_sat_t is not None and b_pk >= b_sat_t:
                errors.append(
                    f"CORE_SATURATION_EXCEEDED: B_pk={b_pk:.4f} T >= B_sat={b_sat_t:.4f} T"
                )

        if claimed:
            if "is_ccm" in claimed and bool(claimed["is_ccm"]) != is_ccm:
                errors.append(
                    f"DCDC_CCM_DCM_MODE_TRAP: claimed is_ccm={claimed['is_ccm']} vs exact={is_ccm} "
                    f"(L={l_h*1e6:.2f} uH vs L_crit={l_crit*1e6:.2f} uH)"
                )

            if "i_l_avg_a" in claimed:
                c_il = float(claimed["i_l_avg_a"])
                if abs(c_il - i_l_avg) > rel_tol * i_l_avg:
                    if topo == "boost" and abs(c_il - i_out) <= 0.03 * i_out:
                        errors.append(
                            f"BOOST_IL_EQUALS_IOUT_TRAP: claimed I_L_avg={c_il:.4g} A equals I_out "
                            f"instead of I_out/(1-D)={i_l_avg:.4g} A"
                        )
                    else:
                        errors.append(f"DCDC_IL_AVG_MISMATCH: claimed={c_il:.4g} vs exact={i_l_avg:.4g} A")

            if "delta_v_total_v" in claimed:
                c_dv = float(claimed["delta_v_total_v"])
                if abs(c_dv - delta_v_total) > rel_tol * max(delta_v_total, 1e-9):
                    if r_esr_ohm > 0.0 and delta_v_esr > 0.2 * delta_v_total and abs(c_dv - delta_v_c) <= 0.05 * delta_v_c:
                        errors.append(
                            f"DCDC_IGNORED_ESR_RIPPLE_TRAP: claimed Delta_V={c_dv*1e3:.2f} mV matches "
                            f"capacitive-only {delta_v_c*1e3:.2f} mV and ignores ESR ripple "
                            f"{delta_v_esr*1e3:.2f} mV (total={delta_v_total*1e3:.2f} mV)"
                        )
                    else:
                        errors.append(
                            f"DCDC_RIPPLE_MISMATCH: claimed={c_dv*1e3:.2f} mV vs exact={delta_v_total*1e3:.2f} mV"
                        )

            if "b_pk_t" in claimed and b_pk is not None:
                c_b = float(claimed["b_pk_t"])
                if abs(c_b - b_pk) > rel_tol * max(b_pk, 1e-12):
                    ratio = b_pk / max(abs(c_b), 1e-18)
                    if 0.8e6 <= ratio <= 1.2e6:
                        errors.append(
                            f"MAGNETICS_AE_MM2_UNIT_TRAP: claimed B_pk={c_b:.4e} T is ~10^6x too small "
                            f"(plugged A_e in mm^2 instead of m^2; exact B_pk={b_pk:.4f} T)"
                        )
                    else:
                        errors.append(f"MAGNETICS_BPK_MISMATCH: claimed={c_b:.4g} T vs exact={b_pk:.4g} T")

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}

    @staticmethod
    def verify_mosfet_thermal(
        v_in: float,
        i_out: float,
        i_rms: float,
        f_sw_hz: float,
        t_rise_s: float,
        t_fall_s: float,
        r_ds_on_25c_ohm: float,
        t_ambient_c: float,
        r_th_ja_total_c_w: float,
        t_j_max_c: float = 150.0,
        temp_alpha: float = 1.41,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.03,
    ) -> Dict[str, Any]:
        errors: List[str] = []
        p_sw = 0.5 * v_in * i_out * (t_rise_s + t_fall_s) * f_sw_hz

        # Cold 25 C baseline (common LLM trap)
        p_cond_cold = (i_rms ** 2) * r_ds_on_25c_ohm
        t_j_cold = t_ambient_c + (p_cond_cold + p_sw) * r_th_ja_total_c_w

        # Coupled electro-thermal fixed-point iteration
        t_j = t_j_cold
        converged = False
        for _ in range(100):
            r_hot = r_ds_on_25c_ohm * (((t_j + 273.15) / 298.15) ** temp_alpha)
            p_cond = (i_rms ** 2) * r_hot
            t_j_next = t_ambient_c + (p_cond + p_sw) * r_th_ja_total_c_w
            if t_j_next > 500.0:
                break
            if abs(t_j_next - t_j) < 1e-6:
                t_j = t_j_next
                converged = True
                break
            t_j = t_j_next

        r_ds_hot = r_ds_on_25c_ohm * (((t_j + 273.15) / 298.15) ** temp_alpha)
        p_cond_hot = (i_rms ** 2) * r_ds_hot
        p_total_hot = p_cond_hot + p_sw
        thermal_pass = converged and (t_j <= t_j_max_c)

        computed = {
            "p_sw_w": p_sw,
            "t_j_cold_25c_trap_c": t_j_cold,
            "r_ds_on_hot_ohm": r_ds_hot,
            "p_cond_hot_w": p_cond_hot,
            "p_total_hot_w": p_total_hot,
            "t_j_hot_c": t_j,
            "converged": converged,
            "thermal_pass": thermal_pass,
        }

        if not converged:
            errors.append("MOSFET_THERMAL_RUNAWAY: electro-thermal loop did not converge (T_j > 500 C)")
        elif not thermal_pass:
            errors.append(
                f"MOSFET_TJ_MAX_EXCEEDED: hot converged T_j={t_j:.2f} C > T_j_max={t_j_max_c:.2f} C "
                f"(cold 25C estimate was {t_j_cold:.2f} C)"
            )

        if claimed:
            if "t_j_hot_c" in claimed:
                c_tj = float(claimed["t_j_hot_c"])
                if abs(c_tj - t_j) > rel_tol * max(abs(t_j), 1.0):
                    if abs(c_tj - t_j_cold) <= 0.03 * max(abs(t_j_cold), 1.0) and abs(t_j - t_j_cold) > 2.0:
                        errors.append(
                            f"MOSFET_COLD_RDS_ON_TRAP: claimed T_j={c_tj:.2f} C used un-derated 25C "
                            f"R_DS(on) instead of hot converged T_j={t_j:.2f} C"
                        )
                    else:
                        errors.append(f"MOSFET_TJ_MISMATCH: claimed={c_tj:.2f} C vs exact={t_j:.2f} C")
            if "thermal_pass" in claimed and bool(claimed["thermal_pass"]) != thermal_pass:
                errors.append(
                    f"MOSFET_THERMAL_VERDICT_MISMATCH: claimed={claimed['thermal_pass']} vs exact={thermal_pass}"
                )

        return {"passed": len(errors) == 0, "errors": errors, "computed": computed}


# =============================================================================
# 3. Conformal Risk Calibration Gate & Verifier-Cascade Router
# =============================================================================

@dataclass(frozen=True)
class ConformalCalibrationSummary:
    n_total: int
    n_correct: int
    alpha: float
    delta: float
    q_hat: float
    tau_fast_accept: Optional[float]
    fast_accept_n: int
    fast_accept_errors: int
    fast_accept_emp_far: float
    fast_accept_ucb_far: float
    config_version: str


class ConformalRiskCalibrationGate:
    """Distribution-free split-conformal + Clopper-Pearson UCB cascade router for Gemini 4 Neon."""

    @staticmethod
    def _log_binom_pmf(j: int, m: int, p: float) -> float:
        if p <= 0.0:
            return 0.0 if j == 0 else -math.inf
        if p >= 1.0:
            return 0.0 if j == m else -math.inf
        return (
            math.lgamma(m + 1)
            - math.lgamma(j + 1)
            - math.lgamma(m - j + 1)
            + j * math.log(p)
            + (m - j) * math.log(1.0 - p)
        )

    @classmethod
    def _binom_cdf(cls, k: int, m: int, p: float) -> float:
        if k < 0:
            return 0.0
        if k >= m:
            return 1.0
        if p <= 0.0:
            return 1.0
        if p >= 1.0:
            return 0.0
        lts = [cls._log_binom_pmf(j, m, p) for j in range(k + 1)]
        mx = max(lts)
        return min(1.0, math.exp(mx) * sum(math.exp(x - mx) for x in lts))

    @classmethod
    def clopper_pearson_ucb(cls, errors: int, n_accepted: int, delta: float) -> float:
        if n_accepted <= 0 or errors >= n_accepted:
            return 1.0
        if errors == 0:
            return 1.0 - (delta ** (1.0 / n_accepted))
        lo, hi = errors / n_accepted, 1.0
        for _ in range(80):
            mid = 0.5 * (lo + hi)
            if cls._binom_cdf(errors, n_accepted, mid) > delta:
                lo = mid
            else:
                hi = mid
        return hi

    @staticmethod
    def hoeffding_ucb(errors: int, n_accepted: int, delta: float) -> float:
        if n_accepted <= 0:
            return 1.0
        return min(1.0, (errors / n_accepted) + math.sqrt(math.log(1.0 / delta) / (2.0 * n_accepted)))

    @staticmethod
    def split_conformal_quantile(scores: Sequence[float], alpha: float) -> float:
        n = len(scores)
        if n == 0:
            return math.inf
        k = math.ceil((n + 1) * (1.0 - alpha))
        if k > n:
            return math.inf
        if k <= 0:
            return -math.inf
        return sorted(scores)[k - 1]

    @classmethod
    def calibrate(
        cls,
        calibration_records: Sequence[Tuple[float, bool]],
        alpha: float = 0.05,
        delta: float = 0.05,
        threshold_grid: Optional[Sequence[float]] = None,
        method: str = "fixed_sequence",  # "fixed_sequence" | "bonferroni"
        config_version: str = "v1",
    ) -> ConformalCalibrationSummary:
        if not (0.0 < alpha < 1.0 and 0.0 < delta < 1.0):
            raise ValueError("alpha and delta must be in (0, 1)")

        correct_scores = [float(s) for s, is_err in calibration_records if not is_err]
        q_hat = cls.split_conformal_quantile(correct_scores, alpha)

        grid = sorted(set(threshold_grid)) if threshold_grid is not None else [i / 20.0 for i in range(1, 20)]
        delta_eff = delta if method == "fixed_sequence" else (delta / max(1, len(grid)))
        m_min = math.ceil(math.log(delta_eff) / math.log(1.0 - alpha))

        best_tau: Optional[float] = None
        best_stats = (0, 0, 1.0, 1.0)
        for tau in grid:
            accepted = [bool(is_err) for s, is_err in calibration_records if float(s) <= tau]
            m = len(accepted)
            if m < m_min:
                continue
            errs = sum(1 for e in accepted if e)
            ucb = cls.clopper_pearson_ucb(errs, m, delta_eff)
            if ucb <= alpha:
                best_tau = tau
                best_stats = (m, errs, errs / m, ucb)
            elif method == "fixed_sequence":
                break

        return ConformalCalibrationSummary(
            n_total=len(calibration_records),
            n_correct=len(correct_scores),
            alpha=alpha,
            delta=delta,
            q_hat=q_hat,
            tau_fast_accept=best_tau,
            fast_accept_n=best_stats[0],
            fast_accept_errors=best_stats[1],
            fast_accept_emp_far=best_stats[2],
            fast_accept_ucb_far=best_stats[3],
            config_version=config_version,
        )

    @staticmethod
    def route_score(summary: ConformalCalibrationSummary, score: float) -> str:
        if summary.tau_fast_accept is not None and score <= summary.tau_fast_accept:
            return "FAST_ACCEPT"
        if score <= summary.q_hat:
            return "TARGETED_RECHECK"
        return "ESCALATE_REDTEAM_MOA"

    @classmethod
    def verify_conformal_spec(cls, spec: Dict[str, Any]) -> Dict[str, Any]:
        errors: List[str] = []
        records = [(float(r[0]), bool(r[1])) for r in spec.get("calibration_records", [])]
        alpha = float(spec.get("alpha", 0.05))
        delta = float(spec.get("delta", 0.05))
        grid = spec.get("threshold_grid")
        method = str(spec.get("method", "fixed_sequence"))
        cal_cfg = str(spec.get("cal_config_version", "v1"))
        live_cfg = str(spec.get("live_config_version", cal_cfg))

        if live_cfg != cal_cfg:
            errors.append(
                f"CONFORMAL_CONFIG_SHIFT_TRAP: live config '{live_cfg}' != calibration config '{cal_cfg}' "
                "(recalibration required per arXiv:2608.01460)"
            )

        summary = cls.calibrate(records, alpha=alpha, delta=delta, threshold_grid=grid, method=method, config_version=cal_cfg)

        # Audit any claimed/candidate heuristic fast-accept threshold
        candidate_tau = spec.get("candidate_tau")
        audit_info: Optional[Dict[str, Any]] = None
        if candidate_tau is not None:
            tau = float(candidate_tau)
            acc = [e for s, e in records if s <= tau]
            m = len(acc)
            errs = sum(1 for e in acc if e)
            emp_far = (errs / m) if m > 0 else 1.0
            ucb_far = cls.clopper_pearson_ucb(errs, m, delta)
            is_certified = (m > 0) and (ucb_far <= alpha)
            audit_info = {
                "candidate_tau": tau,
                "n_accepted": m,
                "errors": errs,
                "empirical_far": round(emp_far, 6),
                "ucb_far": round(ucb_far, 6),
                "is_certified": is_certified,
            }
            if not is_certified:
                errors.append(
                    f"CONFORMAL_OVERCONFIDENT_THRESHOLD_TRAP: candidate_tau={tau} has empirical_FAR={emp_far:.4f} "
                    f"but finite-sample Clopper-Pearson UCB={ucb_far:.4f} > alpha={alpha:.4f}"
                )

        routed_action: Optional[str] = None
        if "query_score" in spec:
            routed_action = cls.route_score(summary, float(spec["query_score"]))
            if "claimed_route" in spec and str(spec["claimed_route"]) != routed_action:
                errors.append(
                    f"CONFORMAL_ROUTE_MISMATCH: claimed='{spec['claimed_route']}' vs exact='{routed_action}'"
                )

        return {
            "passed": len(errors) == 0,
            "errors": errors,
            "summary": {
                "q_hat": summary.q_hat,
                "tau_fast_accept": summary.tau_fast_accept,
                "fast_accept_ucb_far": round(summary.fast_accept_ucb_far, 6),
                "routed_action": routed_action,
                "candidate_audit": audit_info,
            },
        }


# =============================================================================
# 4. Unified Wave 56 Guard Entry Point
# =============================================================================

def run_wave56_buckling_powerelec_conformal_guard(
    buckling_spec: Optional[Dict[str, Any]] = None,
    secant_b1_spec: Optional[Dict[str, Any]] = None,
    plate_spec: Optional[Dict[str, Any]] = None,
    dcdc_spec: Optional[Dict[str, Any]] = None,
    mosfet_thermal_spec: Optional[Dict[str, Any]] = None,
    conformal_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run all active Wave 56 deterministic checks and return standardized guard report."""
    blocking_errors: List[Dict[str, Any]] = []
    details: Dict[str, Any] = {}

    if buckling_spec is not None or secant_b1_spec is not None or plate_spec is not None:
        errs: List[str] = []
        if buckling_spec is not None:
            r_b = BucklingAndPlateStabilityVerifier.verify_column_buckling(**buckling_spec)
            details["column_buckling"] = r_b
            errs.extend(r_b["errors"])
        if secant_b1_spec is not None:
            r_s = BucklingAndPlateStabilityVerifier.verify_secant_and_b1(**secant_b1_spec)
            details["secant_b1"] = r_s
            errs.extend(r_s["errors"])
        if plate_spec is not None:
            r_p = BucklingAndPlateStabilityVerifier.verify_thin_plate_buckling(**plate_spec)
            details["thin_plate"] = r_p
            errs.extend(r_p["errors"])
        if errs:
            blocking_errors.append({"code": "WAVE56_BUCKLING_STABILITY_FAIL", "details": errs})

    if dcdc_spec is not None or mosfet_thermal_spec is not None:
        errs_pe: List[str] = []
        if dcdc_spec is not None:
            r_dc = PowerElectronicsConverterVerifier.verify_dcdc_converter(**dcdc_spec)
            details["dcdc_converter"] = r_dc
            errs_pe.extend(r_dc["errors"])
        if mosfet_thermal_spec is not None:
            r_th = PowerElectronicsConverterVerifier.verify_mosfet_thermal(**mosfet_thermal_spec)
            details["mosfet_thermal"] = r_th
            errs_pe.extend(r_th["errors"])
        if errs_pe:
            blocking_errors.append({"code": "WAVE56_POWER_ELECTRONICS_FAIL", "details": errs_pe})

    if conformal_spec is not None:
        r_cf = ConformalRiskCalibrationGate.verify_conformal_spec(conformal_spec)
        details["conformal_risk_gate"] = r_cf
        if not r_cf["passed"]:
            blocking_errors.append({"code": "WAVE56_CONFORMAL_RISK_GATE_FAIL", "details": r_cf["errors"]})

    return {
        "passed": len(blocking_errors) == 0,
        "blocking_errors": blocking_errors,
        "details": details,
    }


# =============================================================================
# 5. Self-Test Suite (Verified Benchmarks + Sabotage Traps)
# =============================================================================

def _selftest() -> None:
    # --- 1A. W8x31 Weak-Axis Johnson Column Benchmark ---
    r1 = BucklingAndPlateStabilityVerifier.verify_column_buckling(
        length=168.0, area=9.13, i_min=37.1, i_max=110.0, e_mod=29000.0, s_y=50.0,
        end_condition="pinned_pinned",
        claimed={"regime": "johnson", "p_cr": 318.03, "sigma_cr": 34.833},
    )
    assert r1["passed"], f"W8x31 Johnson benchmark failed: {r1}"
    assert abs(r1["computed"]["aisc_e3_p_n"] - 274.72) < 0.2

    # Sabotage 1A-i: Applying Euler below C_c
    r1_eul = BucklingAndPlateStabilityVerifier.verify_column_buckling(
        length=168.0, area=9.13, i_min=37.1, e_mod=29000.0, s_y=50.0,
        claimed={"p_cr": 376.23},
    )
    assert not r1_eul["passed"] and any("EULER_BELOW_CC_TRAP" in e for e in r1_eul["errors"])

    # --- 1B. Cantilever Hydraulic Rod (K=2.0) + Secant Degrees Trap + B1 Clamp ---
    d = 0.025
    area_rod = math.pi * (d ** 2) / 4.0
    i_rod = math.pi * (d ** 4) / 64.0
    r1b = BucklingAndPlateStabilityVerifier.verify_column_buckling(
        length=0.750, area=area_rod, i_min=i_rod, e_mod=200e9, s_y=250e6,
        end_condition="fixed_free",
        claimed={"regime": "euler", "p_cr": 16822.0},
    )
    assert r1b["passed"], f"Cantilever rod benchmark failed: {r1b}"

    # Sabotage 1B-i: Forgetting K=2.0 (4x error -> 67.288 kN)
    r1b_k = BucklingAndPlateStabilityVerifier.verify_column_buckling(
        length=0.750, area=area_rod, i_min=i_rod, e_mod=200e9, s_y=250e6,
        end_condition="fixed_free",
        claimed={"p_cr": 67288.0},
    )
    assert not r1b_k["passed"] and any("CANTILEVER_K_TRAP" in e for e in r1b_k["errors"])

    # Sabotage 1B-ii: Secant degrees trap (26.73 MPa vs 38.56 MPa) & B1 < 1.0 trap
    r1c_bad = BucklingAndPlateStabilityVerifier.verify_secant_and_b1(
        p_load=8000.0, area=area_rod, e_mod=200e9, r_gyr=0.00625, k_length=1.5,
        eccentricity=0.002, c_fiber=0.0125, m1_over_m2=1.0,
        claimed={"sigma_max_secant": 26.73e6, "b1": 0.2937},
    )
    assert not r1c_bad["passed"]
    assert any("DEGREES_INSTEAD_OF_RADIANS_TRAP" in e for e in r1c_bad["errors"])
    assert any("B1_BELOW_ONE_TRAP" in e for e in r1c_bad["errors"])

    # --- 1C. Thin-Plate Buckling Benchmark + Omitted Poisson Factor Trap ---
    r1p = BucklingAndPlateStabilityVerifier.verify_thin_plate_buckling(
        e_mod=200e3, nu=0.3, width_b=200.0, thickness_t=4.0, k_plate=4.0,
        claimed={"sigma_cr": 289.219},
    )
    assert r1p["passed"], f"Thin plate benchmark failed: {r1p}"
    r1p_bad = BucklingAndPlateStabilityVerifier.verify_thin_plate_buckling(
        e_mod=200e3, nu=0.3, width_b=200.0, thickness_t=4.0, k_plate=4.0,
        claimed={"sigma_cr": 263.189},
    )
    assert not r1p_bad["passed"] and any("OMITTED_POISSON_FACTOR_TRAP" in e for e in r1p_bad["errors"])

    # --- 2A. Boost Converter Benchmark (CCM, ESR Ripple, Core Saturation) ---
    r2 = PowerElectronicsConverterVerifier.verify_dcdc_converter(
        topology="boost", v_in=12.0, v_out=24.0, i_out=2.5, f_sw_hz=200e3,
        l_h=22e-6, c_out_f=47e-6, r_esr_ohm=0.080,
        n_turns=18, a_e_m2=1.25e-4, b_sat_t=0.410,
        claimed={"is_ccm": True, "i_l_avg_a": 5.0, "delta_v_total_v": 0.58752, "b_pk_t": 0.05556},
    )
    assert r2["passed"], f"Boost benchmark failed: {r2}"

    # Sabotage 2A: Boost I_L_avg=I_out + Ignored ESR + A_e in mm^2
    r2_bad = PowerElectronicsConverterVerifier.verify_dcdc_converter(
        topology="boost", v_in=12.0, v_out=24.0, i_out=2.5, f_sw_hz=200e3,
        l_h=22e-6, c_out_f=47e-6, r_esr_ohm=0.080,
        n_turns=18, a_e_m2=1.25e-4, b_sat_t=0.410,
        claimed={"i_l_avg_a": 2.5, "delta_v_total_v": 0.13298, "b_pk_t": 5.556e-8},
    )
    assert not r2_bad["passed"]
    assert any("BOOST_IL_EQUALS_IOUT_TRAP" in e for e in r2_bad["errors"])
    assert any("IGNORED_ESR_RIPPLE_TRAP" in e for e in r2_bad["errors"])
    assert any("AE_MM2_UNIT_TRAP" in e for e in r2_bad["errors"])

    # --- 2B. MOSFET Electro-Thermal Junction Derating Benchmark + Cold-25C Trap ---
    r2t = PowerElectronicsConverterVerifier.verify_mosfet_thermal(
        v_in=48.0, i_out=10.0, i_rms=5.0, f_sw_hz=100e3, t_rise_s=25e-9, t_fall_s=25e-9,
        r_ds_on_25c_ohm=0.045, t_ambient_c=50.0, r_th_ja_total_c_w=12.0, t_j_max_c=150.0,
        claimed={"t_j_hot_c": 81.65, "thermal_pass": True},
    )
    assert r2t["passed"], f"MOSFET thermal benchmark failed: {r2t}"

    # Under-heatsunk trap: cold 25C says 143.0 C (false PASS), hot converged is 178.93 C (FAIL)
    r2t_trap = PowerElectronicsConverterVerifier.verify_mosfet_thermal(
        v_in=48.0, i_out=10.0, i_rms=5.0, f_sw_hz=100e3, t_rise_s=25e-9, t_fall_s=25e-9,
        r_ds_on_25c_ohm=0.045, t_ambient_c=50.0, r_th_ja_total_c_w=40.0, t_j_max_c=150.0,
        claimed={"t_j_hot_c": 143.0, "thermal_pass": True},
    )
    assert not r2t_trap["passed"]
    assert any("COLD_RDS_ON_TRAP" in e for e in r2t_trap["errors"])
    assert any("TJ_MAX_EXCEEDED" in e for e in r2t_trap["errors"])

    # --- 3. Conformal Risk Calibration Gate + Overconfident Threshold Trap ---
    assert ConformalRiskCalibrationGate.split_conformal_quantile(list(range(1, 11)), 0.10) == 10.0
    assert math.isinf(ConformalRiskCalibrationGate.split_conformal_quantile(list(range(1, 11)), 0.05))
    assert ConformalRiskCalibrationGate.clopper_pearson_ucb(0, 80, 0.05) <= ConformalRiskCalibrationGate.hoeffding_ucb(0, 80, 0.05)

    cal_recs = (
        [(0.10 + 0.003 * i, False) for i in range(80)]
        + [(0.45, False)] * 9
        + [(0.48, True)] * 3
        + [(0.60, False)] * 20
        + [(0.65, False)] * 10
        + [(0.80, True)] * 13
    )
    r3 = ConformalRiskCalibrationGate.verify_conformal_spec({
        "calibration_records": cal_recs,
        "alpha": 0.05, "delta": 0.05,
        "threshold_grid": [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8],
        "candidate_tau": 0.4,
        "query_score": 0.25, "claimed_route": "FAST_ACCEPT",
    })
    assert r3["passed"], f"Conformal gate benchmark failed: {r3}"
    assert abs(r3["summary"]["q_hat"] - 0.65) < 1e-9
    assert r3["summary"]["tau_fast_accept"] == 0.4

    # Sabotage 3: Overconfident heuristic tau=0.50 (emp FAR 0.0326 < 0.05, but UCB 0.0821 > 0.05) + config shift
    r3_bad = ConformalRiskCalibrationGate.verify_conformal_spec({
        "calibration_records": cal_recs,
        "alpha": 0.05, "delta": 0.05,
        "cal_config_version": "v10.41", "live_config_version": "v10.42",
        "candidate_tau": 0.50,
    })
    assert not r3_bad["passed"]
    assert any("OVERCONFIDENT_THRESHOLD_TRAP" in e for e in r3_bad["errors"])
    assert any("CONFIG_SHIFT_TRAP" in e for e in r3_bad["errors"])

    # Unified guard pass check
    rg = run_wave56_buckling_powerelec_conformal_guard(
        buckling_spec={
            "length": 168.0, "area": 9.13, "i_min": 37.1, "e_mod": 29000.0, "s_y": 50.0,
            "claimed": {"p_cr": 318.03},
        },
        plate_spec={
            "e_mod": 200e3, "nu": 0.3, "width_b": 200.0, "thickness_t": 4.0, "k_plate": 4.0,
            "claimed": {"sigma_cr": 289.219},
        },
        dcdc_spec={
            "topology": "boost", "v_in": 12.0, "v_out": 24.0, "i_out": 2.5, "f_sw_hz": 200e3,
            "l_h": 22e-6, "c_out_f": 47e-6, "r_esr_ohm": 0.080,
            "claimed": {"i_l_avg_a": 5.0, "delta_v_total_v": 0.58752},
        },
        conformal_spec={
            "calibration_records": cal_recs, "alpha": 0.05, "delta": 0.05,
            "threshold_grid": [0.2, 0.3, 0.4, 0.5, 0.6], "candidate_tau": 0.4,
        },
    )
    assert rg["passed"], f"Unified Wave 56 guard failed: {rg}"
    print("WAVE 56 SELFTEST PASS: Buckling/Plate + Power Electronics/Thermal + Conformal Risk Gate (all benchmarks & sabotage traps verified)")


if __name__ == "__main__":
    _selftest()
