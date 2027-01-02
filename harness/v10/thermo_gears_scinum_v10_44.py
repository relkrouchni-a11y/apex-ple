#!/usr/bin/env python3
"""
APEX-HERMES v10.44 — Wave 58 Deterministic Engineering Verifiers & Scientific Numeracy Gate
Pure Python stdlib (zero external dependencies).

Modules:
  1. ThermodynamicCycleExergyVerifier:
     - Actual regenerative Brayton cycle (isentropic efficiencies eta_c/eta_t,
       regeneration crossover guard T_4a > T_2a, Carnot bound, Gouy-Stodola
       exergy destruction x_dest = T0 * s_gen >= 0).
     - Actual simple Rankine cycle (pump work Pa-vs-kPa 1000x trap guard,
       turbine eta_t, Carnot bound).
  2. GearAGMAAndPlanetaryVerifier:
     - ANSI/AGMA 2101-D04 (SI) spur gear bending stress (sigma_b), contact stress
       (sigma_c), bending safety factor S_F, contact stress factor S_H vs pitting
       power/load safety factor S_H^2 trap, module vs diametral pitch check.
     - Epicyclic / planetary gearset Willis kinematics, fixed-ring ratio (1 + N_R/N_S),
       coaxial condition (N_R = N_S + 2*N_P), assembly condition ((N_S+N_R)%K == 0),
       and adjacent planet tip clearance ((N_S+N_P)*sin(pi/K) > N_P + 2).
  3. ScientificNumericCanonicalizerAndFermiGate:
     - Exact Decimal (prec=50) parser for mixed scientific notation (1.25e-4,
       1.25 x 10^-4, 1.25×10^{-4}, Unicode superscripts) and SI prefixes with
       base-unit disambiguation (m/s vs mm).
     - Failure-mode diagnosis (EXPONENT_SIGN_FLIP, SI_PREFIX_POWER10_SHIFT,
       MAGNITUDE_SHIFT_10K, SIGN_FLIP), REALFP log-order score, and Fermi
       physical bounds verification.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation, getcontext
import math
import re
from typing import Any, Dict, List, Optional, Tuple, Union

getcontext().prec = 50


# ---------------------------------------------------------------------------
# 1. Thermodynamic Cycles (Brayton / Rankine) & Gouy-Stodola Exergy Verifier
# ---------------------------------------------------------------------------

class ThermodynamicCycleExergyVerifier:
    """Deterministic verifier for Brayton/Rankine cycles and Gouy-Stodola exergy."""

    @staticmethod
    def verify_brayton_cycle(
        T1_K: float,
        T3_K: float,
        r_p: float,
        eta_c: float = 1.0,
        eta_t: float = 1.0,
        gamma: float = 1.4,
        cp_kJ_kgK: float = 1.005,
        R_kJ_kgK: float = 0.287,
        T0_K: Optional[float] = None,
        use_regen: bool = False,
        regen_eff: float = 0.0,
        claimed: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        t0 = T1_K if T0_K is None else T0_K

        if T1_K < 150.0 or T3_K < 150.0 or t0 <= 0.0:
            errors.append({
                "code": "WAVE58_THERMO_EXERGY_FAIL",
                "subcode": "CELSIUS_OR_NONPOSITIVE_TEMP",
                "message": (
                    f"Temperatures must be absolute Kelvin (got T1={T1_K}, T3={T3_K}, T0={t0}); "
                    "possible Celsius-instead-of-Kelvin trap."
                ),
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        if T3_K <= T1_K or r_p <= 1.0 or gamma <= 1.0:
            errors.append({
                "code": "WAVE58_THERMO_EXERGY_FAIL",
                "subcode": "INVALID_CYCLE_INPUTS",
                "message": f"Invalid Brayton parameters: T3={T3_K} <= T1={T1_K}, r_p={r_p}, gamma={gamma}.",
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        if not (0.0 < eta_c <= 1.0) or not (0.0 < eta_t <= 1.0) or not (0.0 <= regen_eff <= 1.0):
            errors.append({
                "code": "WAVE58_THERMO_EXERGY_FAIL",
                "subcode": "INVALID_EFFICIENCY_BOUNDS",
                "message": f"Component efficiencies out of (0,1]: eta_c={eta_c}, eta_t={eta_t}, regen_eff={regen_eff}.",
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        k = (gamma - 1.0) / gamma
        rp_k = r_p ** k
        T2s = T1_K * rp_k
        T2a = T1_K + (T2s - T1_K) / eta_c
        T4s = T3_K / rp_k
        T4a = T3_K - eta_t * (T3_K - T4s)

        w_c = cp_kJ_kgK * (T2a - T1_K)
        w_t = cp_kJ_kgK * (T3_K - T4a)
        w_net = w_t - w_c
        bwr = w_c / w_t if w_t > 0 else float("inf")
        eta_carnot = 1.0 - (T1_K / T3_K)

        q_in_noregen = cp_kJ_kgK * (T3_K - T2a)
        eta_th_noregen = w_net / q_in_noregen if q_in_noregen > 0 else 0.0

        regen_feasible = T4a > T2a
        T5_K = T2a
        T6_K = T4a
        s_gen_regen = 0.0
        x_dest_regen = 0.0

        if use_regen:
            if not regen_feasible:
                errors.append({
                    "code": "WAVE58_THERMO_EXERGY_FAIL",
                    "subcode": "REGEN_CROSSOVER_INFEASIBLE",
                    "message": (
                        f"Regeneration infeasible: compressor exit T2a={T2a:.2f} K >= "
                        f"turbine exit T4a={T4a:.2f} K (regen would cool compressed air)."
                    ),
                })
                q_in = q_in_noregen
            else:
                T5_K = T2a + regen_eff * (T4a - T2a)
                T6_K = T4a - (T5_K - T2a)
                q_in = cp_kJ_kgK * (T3_K - T5_K)
                s_gen_regen = cp_kJ_kgK * math.log(T5_K / T2a) + cp_kJ_kgK * math.log(T6_K / T4a)
                x_dest_regen = t0 * s_gen_regen
        else:
            q_in = q_in_noregen

        eta_th = w_net / q_in if q_in > 0 else 0.0

        s_gen_comp = cp_kJ_kgK * math.log(T2a / T1_K) - R_kJ_kgK * math.log(r_p)
        s_gen_turb = cp_kJ_kgK * math.log(T4a / T3_K) + R_kJ_kgK * math.log(r_p)
        x_dest_comp = t0 * s_gen_comp
        x_dest_turb = t0 * s_gen_turb

        if w_net <= 0.0:
            errors.append({
                "code": "WAVE58_THERMO_EXERGY_FAIL",
                "subcode": "NONPOSITIVE_NET_WORK",
                "message": f"Brayton net work <= 0 (w_net={w_net:.4f} kJ/kg, BWR={bwr:.4f}).",
            })
        if eta_th > eta_carnot + 1e-9:
            errors.append({
                "code": "WAVE58_THERMO_EXERGY_FAIL",
                "subcode": "CARNOT_VIOLATION",
                "message": f"Thermal efficiency {eta_th:.4f} exceeds Carnot limit {eta_carnot:.4f}.",
            })
        if s_gen_comp < -1e-9 or s_gen_turb < -1e-9 or s_gen_regen < -1e-9:
            errors.append({
                "code": "WAVE58_THERMO_EXERGY_FAIL",
                "subcode": "SECOND_LAW_NEGATIVE_SGEN",
                "message": (
                    f"Second-law violation: negative entropy generation "
                    f"(comp={s_gen_comp:.6f}, turb={s_gen_turb:.6f}, regen={s_gen_regen:.6f})."
                ),
            })

        computed = {
            "T2s_K": T2s,
            "T2a_K": T2a,
            "T4s_K": T4s,
            "T4a_K": T4a,
            "T5_K": T5_K,
            "T6_K": T6_K,
            "regen_feasible": regen_feasible,
            "w_c_kJ_kg": w_c,
            "w_t_kJ_kg": w_t,
            "w_net_kJ_kg": w_net,
            "bwr": bwr,
            "q_in_kJ_kg": q_in,
            "eta_th_noregen": eta_th_noregen,
            "eta_th": eta_th,
            "eta_carnot": eta_carnot,
            "s_gen_comp_kJ_kgK": s_gen_comp,
            "x_dest_comp_kJ_kg": x_dest_comp,
            "s_gen_turb_kJ_kgK": s_gen_turb,
            "x_dest_turb_kJ_kg": x_dest_turb,
            "s_gen_regen_kJ_kgK": s_gen_regen,
            "x_dest_regen_kJ_kg": x_dest_regen,
        }

        if claimed:
            # Specific trap diagnostics
            T2a_wrong_mul = T1_K + eta_c * (T2s - T1_K)
            T4a_wrong_div = T3_K - (T3_K - T4s) / eta_t
            if "T2a_K" in claimed and eta_c < 0.999:
                c_t2 = float(claimed["T2a_K"])
                if abs(c_t2 - T2a_wrong_mul) / max(abs(T2a_wrong_mul), 1e-9) < 0.015:
                    errors.append({
                        "code": "WAVE58_THERMO_EXERGY_FAIL",
                        "subcode": "COMPRESSOR_ETA_MULTIPLIED_TRAP",
                        "message": (
                            f"Claimed T2a={c_t2:.2f} K matches T1 + eta_c*(T2s-T1)={T2a_wrong_mul:.2f} K "
                            f"instead of dividing by eta_c (exact T2a={T2a:.2f} K)."
                        ),
                    })
            if "T4a_K" in claimed and eta_t < 0.999:
                c_t4 = float(claimed["T4a_K"])
                if abs(c_t4 - T4a_wrong_div) / max(abs(T4a_wrong_div), 1e-9) < 0.015:
                    errors.append({
                        "code": "WAVE58_THERMO_EXERGY_FAIL",
                        "subcode": "TURBINE_ETA_DIVIDED_TRAP",
                        "message": (
                            f"Claimed T4a={c_t4:.2f} K matches T3 - (T3-T4s)/eta_t={T4a_wrong_div:.2f} K "
                            f"instead of multiplying by eta_t (exact T4a={T4a:.2f} K)."
                        ),
                    })
            if "eta_th" in claimed and float(claimed["eta_th"]) > eta_carnot + 1e-6:
                errors.append({
                    "code": "WAVE58_THERMO_EXERGY_FAIL",
                    "subcode": "CLAIMED_CARNOT_VIOLATION",
                    "message": (
                        f"Claimed eta_th={claimed['eta_th']} exceeds Carnot bound {eta_carnot:.4f}."
                    ),
                })

            for key, c_val in claimed.items():
                if key in computed and isinstance(computed[key], (int, float)):
                    ref = float(computed[key])
                    c_f = float(c_val)
                    denom = max(abs(ref), 1e-9)
                    if abs(c_f - ref) / denom > rel_tol:
                        errors.append({
                            "code": "WAVE58_THERMO_EXERGY_FAIL",
                            "subcode": f"CLAIMED_MISMATCH_{key.upper()}",
                            "message": f"Brayton {key} mismatch: claimed={c_f:.6g}, exact={ref:.6g} (tol={rel_tol:.1%}).",
                        })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}

    @staticmethod
    def verify_rankine_cycle(
        P1_kPa: float,
        P2_kPa: float,
        v1_m3_kg: float,
        h1_kJ_kg: float,
        h3_kJ_kg: float,
        h4s_kJ_kg: float,
        eta_p: float = 1.0,
        eta_t: float = 1.0,
        T_cond_K: Optional[float] = None,
        T_max_K: Optional[float] = None,
        claimed: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if P2_kPa <= P1_kPa or v1_m3_kg <= 0 or not (0.0 < eta_p <= 1.0) or not (0.0 < eta_t <= 1.0):
            errors.append({
                "code": "WAVE58_THERMO_EXERGY_FAIL",
                "subcode": "INVALID_RANKINE_INPUTS",
                "message": f"Invalid Rankine inputs: P1={P1_kPa}, P2={P2_kPa}, v1={v1_m3_kg}, eta_p={eta_p}, eta_t={eta_t}.",
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        w_p_s = v1_m3_kg * (P2_kPa - P1_kPa)  # m^3/kg * kPa = kJ/kg
        w_p_a = w_p_s / eta_p
        h2a = h1_kJ_kg + w_p_a
        w_t_a = eta_t * (h3_kJ_kg - h4s_kJ_kg)
        h4a = h3_kJ_kg - w_t_a
        w_net = w_t_a - w_p_a
        q_in = h3_kJ_kg - h2a
        eta_th = w_net / q_in if q_in > 0 else 0.0
        eta_carnot = None
        if T_cond_K is not None and T_max_K is not None:
            if T_cond_K < 150.0 or T_max_K <= T_cond_K:
                errors.append({
                    "code": "WAVE58_THERMO_EXERGY_FAIL",
                    "subcode": "RANKINE_TEMP_INVALID",
                    "message": f"Invalid Kelvin bounds: T_cond={T_cond_K}, T_max={T_max_K}.",
                })
            else:
                eta_carnot = 1.0 - (T_cond_K / T_max_K)
                if eta_th > eta_carnot + 1e-9:
                    errors.append({
                        "code": "WAVE58_THERMO_EXERGY_FAIL",
                        "subcode": "RANKINE_CARNOT_VIOLATION",
                        "message": f"Rankine eta_th={eta_th:.4f} exceeds Carnot={eta_carnot:.4f}.",
                    })

        computed = {
            "w_p_s_kJ_kg": w_p_s,
            "w_p_a_kJ_kg": w_p_a,
            "h2a_kJ_kg": h2a,
            "w_t_a_kJ_kg": w_t_a,
            "h4a_kJ_kg": h4a,
            "w_net_kJ_kg": w_net,
            "q_in_kJ_kg": q_in,
            "eta_th": eta_th,
            "eta_carnot": eta_carnot,
        }

        if claimed:
            if "w_p_a_kJ_kg" in claimed:
                c_wp = float(claimed["w_p_a_kJ_kg"])
                if abs(c_wp - 1000.0 * w_p_a) / max(1000.0 * w_p_a, 1e-9) < 0.03:
                    errors.append({
                        "code": "WAVE58_THERMO_EXERGY_FAIL",
                        "subcode": "RANKINE_PA_VS_KPA_1000X_TRAP",
                        "message": (
                            f"Claimed pump work {c_wp:.3f} kJ/kg is 1000x exact {w_p_a:.4f} kJ/kg "
                            "(Pa used instead of kPa in v*(P2-P1))."
                        ),
                    })
            for key, c_val in claimed.items():
                if key in computed and computed[key] is not None:
                    ref = float(computed[key])
                    c_f = float(c_val)
                    if abs(c_f - ref) / max(abs(ref), 1e-9) > rel_tol:
                        errors.append({
                            "code": "WAVE58_THERMO_EXERGY_FAIL",
                            "subcode": f"RANKINE_MISMATCH_{key.upper()}",
                            "message": f"Rankine {key} mismatch: claimed={c_f:.6g}, exact={ref:.6g}.",
                        })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}


# ---------------------------------------------------------------------------
# 2. ANSI/AGMA 2101-D04 Spur Gears & Planetary Willis Kinematics Verifier
# ---------------------------------------------------------------------------

class GearAGMAAndPlanetaryVerifier:
    """Deterministic verifier for AGMA 2101-D04 SI spur gears & planetary kinematics."""

    @staticmethod
    def verify_agma_spur_gear(
        N1: int,
        N2: int,
        m_t_mm: float,
        b_mm: float,
        phi_deg: float = 20.0,
        n1_rpm: float = 1800.0,
        power_kW: float = 3.0,
        Ko: float = 1.0,
        Kv: float = 1.0,
        Ks: float = 1.0,
        KH: float = 1.0,
        KB: float = 1.0,
        ZR: float = 1.0,
        YJ1: float = 0.30,
        ZE_sqrtMPa: float = 189.78,
        ZI: Optional[float] = None,
        sigma_FP_MPa: Optional[float] = None,
        sigma_HP_MPa: Optional[float] = None,
        claimed: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if N1 <= 0 or N2 <= 0 or m_t_mm <= 0 or b_mm <= 0 or n1_rpm <= 0 or power_kW <= 0:
            errors.append({
                "code": "WAVE58_GEAR_PLANETARY_FAIL",
                "subcode": "INVALID_GEAR_INPUTS",
                "message": "Gear tooth counts, module, face width, speed, and power must be positive.",
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        phi_rad = math.radians(phi_deg)
        m_G = float(N2) / float(N1)
        d_w1_mm = m_t_mm * N1
        d_w2_mm = m_t_mm * N2
        V_m_s = math.pi * (d_w1_mm / 1000.0) * n1_rpm / 60.0
        W_t_N = (1000.0 * power_kW) / V_m_s
        W_r_N = W_t_N * math.tan(phi_rad)

        sigma_b_MPa = W_t_N * Ko * Kv * Ks * (1.0 / (b_mm * m_t_mm)) * (KH * KB / YJ1)
        z_i = (
            ZI
            if ZI is not None
            else (math.cos(phi_rad) * math.sin(phi_rad) / 2.0) * (m_G / (m_G + 1.0))
        )
        sigma_c_MPa = ZE_sqrtMPa * math.sqrt(
            W_t_N * Ko * Kv * Ks * (KH / (d_w1_mm * b_mm)) * (ZR / z_i)
        )

        S_F = (sigma_FP_MPa / sigma_b_MPa) if sigma_FP_MPa is not None else None
        S_H = (sigma_HP_MPa / sigma_c_MPa) if sigma_HP_MPa is not None else None
        S_H_power = (S_H ** 2) if S_H is not None else None
        P_max_bend_kW = (S_F * power_kW) if S_F is not None else None
        P_max_pit_kW = (S_H_power * power_kW) if S_H_power is not None else None

        computed: Dict[str, Any] = {
            "m_G": m_G,
            "d_w1_mm": d_w1_mm,
            "d_w2_mm": d_w2_mm,
            "V_m_s": V_m_s,
            "W_t_N": W_t_N,
            "W_r_N": W_r_N,
            "Z_I": z_i,
            "sigma_b_MPa": sigma_b_MPa,
            "sigma_c_MPa": sigma_c_MPa,
            "S_F": S_F,
            "S_H": S_H,
            "S_H_power": S_H_power,
            "P_max_bend_kW": P_max_bend_kW,
            "P_max_pit_kW": P_max_pit_kW,
        }

        if claimed:
            # Explicit trap: confusing linear contact stress factor S_H with pitting power/load factor S_H^2
            if S_H is not None and S_H_power is not None:
                if "S_H_power" in claimed:
                    c_shp = float(claimed["S_H_power"])
                    if abs(c_shp - S_H) / max(S_H, 1e-9) < 0.03 and abs(S_H - S_H_power) / max(S_H_power, 1e-9) > 0.05:
                        errors.append({
                            "code": "WAVE58_GEAR_PLANETARY_FAIL",
                            "subcode": "SH_VS_SH_SQUARED_PITTING_TRAP",
                            "message": (
                                f"Claimed pitting power safety factor S_H_power={c_shp:.4f} equals linear "
                                f"stress factor S_H={S_H:.4f} instead of S_H^2={S_H_power:.4f} "
                                "(contact stress scales as sqrt(W_t))."
                            ),
                        })
                if "P_max_pit_kW" in claimed:
                    c_pm = float(claimed["P_max_pit_kW"])
                    linear_wrong = S_H * power_kW
                    if abs(c_pm - linear_wrong) / max(linear_wrong, 1e-9) < 0.03 and abs(linear_wrong - P_max_pit_kW) / max(P_max_pit_kW, 1e-9) > 0.05:
                        errors.append({
                            "code": "WAVE58_GEAR_PLANETARY_FAIL",
                            "subcode": "P_MAX_PITTING_LINEAR_SH_TRAP",
                            "message": (
                                f"Claimed P_max_pit={c_pm:.3f} kW uses S_H*P={linear_wrong:.3f} kW "
                                f"instead of S_H^2*P={P_max_pit_kW:.3f} kW."
                            ),
                        })

            for key, c_val in claimed.items():
                if key in computed and computed[key] is not None:
                    ref = float(computed[key])
                    c_f = float(c_val)
                    if abs(c_f - ref) / max(abs(ref), 1e-9) > rel_tol:
                        errors.append({
                            "code": "WAVE58_GEAR_PLANETARY_FAIL",
                            "subcode": f"AGMA_MISMATCH_{key.upper()}",
                            "message": f"AGMA {key} mismatch: claimed={c_f:.6g}, exact={ref:.6g} (tol={rel_tol:.1%}).",
                        })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}

    @staticmethod
    def verify_planetary_gearset(
        N_S: int,
        N_P: int,
        N_R: int,
        K_planets: int = 3,
        omega_S: Optional[float] = None,
        omega_R: Optional[float] = 0.0,
        omega_C: Optional[float] = None,
        claimed: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.015,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        coaxial_ok = (N_R == N_S + 2 * N_P)
        if not coaxial_ok:
            errors.append({
                "code": "WAVE58_GEAR_PLANETARY_FAIL",
                "subcode": "PLANETARY_COAXIAL_VIOLATION",
                "message": f"Coaxial condition failed: N_R={N_R} != N_S + 2*N_P = {N_S + 2 * N_P}.",
            })

        assembly_ok = ((N_S + N_R) % K_planets == 0) if K_planets > 0 else False
        if not assembly_ok:
            errors.append({
                "code": "WAVE58_GEAR_PLANETARY_FAIL",
                "subcode": "PLANETARY_ASSEMBLY_VIOLATION",
                "message": (
                    f"Equal-spacing assembly condition failed: (N_S + N_R) % K = "
                    f"({N_S} + {N_R}) % {K_planets} = {(N_S + N_R) % K_planets} != 0."
                ),
            })

        room_lhs = (N_S + N_P) * math.sin(math.pi / K_planets) if K_planets >= 2 else float("inf")
        room_rhs = float(N_P + 2)
        room_ok = room_lhs > room_rhs
        if not room_ok:
            errors.append({
                "code": "WAVE58_GEAR_PLANETARY_FAIL",
                "subcode": "PLANETARY_TIP_CLEARANCE_VIOLATION",
                "message": (
                    f"Adjacent planet tip interference: (N_S+N_P)*sin(pi/K)={room_lhs:.4f} <= "
                    f"N_P+2={room_rhs:.4f} for K={K_planets}."
                ),
            })

        fixed_ring_ratio = 1.0 + (float(N_R) / float(N_S))
        # Willis: (omega_R - omega_C) / (omega_S - omega_C) = -N_S / N_R
        # => N_R*omega_R + N_S*omega_S = (N_S + N_R)*omega_C
        solved_omega_C = omega_C
        if omega_S is not None and omega_R is not None:
            exact_omega_C = (N_S * omega_S + N_R * omega_R) / float(N_S + N_R)
            if omega_C is not None:
                if abs(omega_C - exact_omega_C) / max(abs(exact_omega_C), 1e-9) > rel_tol:
                    errors.append({
                        "code": "WAVE58_GEAR_PLANETARY_FAIL",
                        "subcode": "WILLIS_EQUATION_VIOLATION",
                        "message": (
                            f"Willis kinematics violated: given omega_C={omega_C:.4f}, "
                            f"exact=(N_S*w_S + N_R*w_R)/(N_S+N_R)={exact_omega_C:.4f}."
                        ),
                    })
            solved_omega_C = exact_omega_C

        computed = {
            "coaxial_ok": coaxial_ok,
            "assembly_ok": assembly_ok,
            "room_ok": room_ok,
            "room_lhs": room_lhs,
            "room_rhs": room_rhs,
            "fixed_ring_ratio": fixed_ring_ratio,
            "omega_C": solved_omega_C,
        }

        if claimed:
            if "fixed_ring_ratio" in claimed:
                c_r = float(claimed["fixed_ring_ratio"])
                dropped_one = float(N_R) / float(N_S)
                if abs(c_r - dropped_one) / max(dropped_one, 1e-9) < 0.02:
                    errors.append({
                        "code": "WAVE58_GEAR_PLANETARY_FAIL",
                        "subcode": "PLANETARY_DROPPED_PLUS_ONE_TRAP",
                        "message": (
                            f"Claimed fixed-ring ratio {c_r:.4f} equals N_R/N_S={dropped_one:.4f} "
                            f"(dropped +1 from Willis equation; exact 1 + N_R/N_S = {fixed_ring_ratio:.4f})."
                        ),
                    })
                elif abs(c_r - fixed_ring_ratio) / max(fixed_ring_ratio, 1e-9) > rel_tol:
                    errors.append({
                        "code": "WAVE58_GEAR_PLANETARY_FAIL",
                        "subcode": "PLANETARY_RATIO_MISMATCH",
                        "message": f"Planetary ratio mismatch: claimed={c_r:.4f}, exact={fixed_ring_ratio:.4f}.",
                    })
            if "omega_C" in claimed and solved_omega_C is not None:
                c_wc = float(claimed["omega_C"])
                if abs(c_wc - solved_omega_C) / max(abs(solved_omega_C), 1e-9) > rel_tol:
                    errors.append({
                        "code": "WAVE58_GEAR_PLANETARY_FAIL",
                        "subcode": "PLANETARY_OMEGA_C_MISMATCH",
                        "message": f"Carrier speed omega_C mismatch: claimed={c_wc:.4f}, exact={solved_omega_C:.4f}.",
                    })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}


# ---------------------------------------------------------------------------
# 3. Scientific-Notation Canonicalizer & Fermi Physical Bounds Gate
# ---------------------------------------------------------------------------

_SUPERSCRIPT_MAP = str.maketrans({
    "⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4",
    "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9",
    "⁺": "+", "⁻": "-", "−": "-",
})

_SI_PREFIX_EXP: Dict[str, int] = {
    "p": -12, "n": -9, "u": -6, "µ": -6, "μ": -6,
    "m": -3, "c": -2, "k": 3, "M": 6, "G": 9, "T": 12,
}

# Base SI units whose leading letter collides with an SI prefix (e.g., 'm' in 'm/s', 'm', 'mol', 'min')
_NON_PREFIX_LEADING_UNITS = (
    "mol", "min", "m/s", "m/s2", "m/s^2", "m^2", "m^3", "m2", "m3", "m",
)

_FERMI_BOUNDS: Dict[str, Tuple[Optional[float], Optional[float], str]] = {
    "probability": (0.0, 1.0, "Probability must lie in [0, 1]."),
    "efficiency": (0.0, 1.0, "Thermal/mechanical efficiency must lie in (0, 1]."),
    "kelvin": (0.0, None, "Absolute temperature (K) must be > 0."),
    "speed_m_s": (0.0, 299792458.0, "Speed (m/s) must lie in [0, c]."),
    "positive": (0.0, None, "Physical magnitude must be > 0."),
}


class ScientificNumericCanonicalizerAndFermiGate:
    """Exact Decimal scientific-notation & SI-prefix canonicalizer + Fermi bounds gate."""

    _SCI_RE = re.compile(
        r"^\s*([+-]?\d+(?:\.\d+)?)"
        r"(?:\s*(?:[eE]\s*([+-]?\d+)|(?:[xX×*]\s*10\s*(?:\*\*|\^)?\s*\{?\s*([+-]?\d+)\s*\}?)))?"
        r"\s*([A-Za-zµμ/%°^0-9·\-\.]*)\s*$"
    )

    @classmethod
    def parse_scientific_quantity(cls, raw: Union[str, int, float, Decimal]) -> Dict[str, Any]:
        if isinstance(raw, (int, float, Decimal)):
            d = Decimal(str(raw))
            return {"ok": True, "value": d, "si_value": d, "si_exp": 0, "unit": "", "raw": str(raw)}

        s = str(raw).strip().replace(",", "")
        s = s.translate(_SUPERSCRIPT_MAP)
        # Handle LaTeX \times and \cdot
        s = re.sub(r"\\times\b|\\cdot\b", "x", s)
        s = s.replace("$", "").strip()
        m = cls._SCI_RE.match(s)
        if not m:
            return {"ok": False, "error": f"Unparseable scientific quantity: {raw!r}", "raw": str(raw)}

        mantissa_str, exp_e, exp_10, unit_str = m.groups()
        exp_str = exp_e if exp_e is not None else (exp_10 if exp_10 is not None else "0")
        try:
            val = Decimal(mantissa_str) * (Decimal(10) ** int(exp_str))
        except (InvalidOperation, ValueError) as exc:
            return {"ok": False, "error": f"Decimal conversion failed for {raw!r}: {exc}", "raw": str(raw)}

        unit_clean = unit_str.strip()
        si_exp = 0
        base_unit = unit_clean
        if unit_clean:
            # Check numerator before '/'
            num_part = unit_clean.split("/", 1)[0]
            if num_part not in _NON_PREFIX_LEADING_UNITS and len(num_part) >= 2:
                first_ch = num_part[0]
                if first_ch in _SI_PREFIX_EXP:
                    # Avoid treating 'Pa' as pico-ampere (p vs P is case-sensitive, so Pa is safe)
                    # Avoid treating 'mol'/'min' as milli-ol/milli-in (already in _NON_PREFIX_LEADING_UNITS)
                    si_exp = _SI_PREFIX_EXP[first_ch]
                    base_unit = unit_clean[1:]

        si_val = val * (Decimal(10) ** si_exp)
        return {
            "ok": True,
            "value": val,
            "si_value": si_val,
            "si_exp": si_exp,
            "unit": unit_clean,
            "base_unit": base_unit,
            "raw": str(raw),
        }

    @classmethod
    def verify_numeric_claim(
        cls,
        claimed_raw: Union[str, int, float, Decimal],
        expected_raw: Optional[Union[str, int, float, Decimal]] = None,
        rel_tol: float = 0.02,
        domain_bound: Optional[Union[str, Tuple[Optional[float], Optional[float]]]] = None,
        use_si_normalized: bool = True,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        p_claim = cls.parse_scientific_quantity(claimed_raw)
        if not p_claim["ok"]:
            errors.append({
                "code": "WAVE58_SCINUM_FERMI_FAIL",
                "subcode": "UNPARSEABLE_SCI_NOTATION",
                "message": p_claim["error"],
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        c_val = p_claim["si_value"] if use_si_normalized else p_claim["value"]
        c_float = float(c_val)
        computed: Dict[str, Any] = {
            "claimed_raw": str(claimed_raw),
            "claimed_value": float(p_claim["value"]),
            "claimed_si_value": c_float,
            "claimed_unit": p_claim["unit"],
            "claimed_si_exp": p_claim["si_exp"],
            "fp_score": None,
            "diagnosis": "OK",
        }

        # Fermi physical bounds check
        if domain_bound is not None:
            if isinstance(domain_bound, str):
                if domain_bound in _FERMI_BOUNDS:
                    lo, hi, desc = _FERMI_BOUNDS[domain_bound]
                else:
                    lo, hi, desc = (None, None, "")
            else:
                lo, hi = domain_bound
                desc = f"Value must lie within [{lo}, {hi}]."
            strict_pos = domain_bound in ("kelvin", "positive", "efficiency")
            if lo is not None and (c_float <= lo if strict_pos else c_float < lo):
                errors.append({
                    "code": "WAVE58_SCINUM_FERMI_FAIL",
                    "subcode": "FERMI_LOWER_BOUND_VIOLATION",
                    "message": f"Fermi bound failed ({c_float}): {desc}",
                })
                computed["diagnosis"] = "FERMI_BOUND_VIOLATION"
            if hi is not None and c_float > hi:
                errors.append({
                    "code": "WAVE58_SCINUM_FERMI_FAIL",
                    "subcode": "FERMI_UPPER_BOUND_VIOLATION",
                    "message": f"Fermi bound failed ({c_float}): {desc}",
                })
                computed["diagnosis"] = "FERMI_BOUND_VIOLATION"

        # Comparison against expected reference
        if expected_raw is not None:
            p_exp = cls.parse_scientific_quantity(expected_raw)
            if not p_exp["ok"]:
                errors.append({
                    "code": "WAVE58_SCINUM_FERMI_FAIL",
                    "subcode": "UNPARSEABLE_EXPECTED",
                    "message": p_exp["error"],
                })
                return {"passed": False, "errors": errors, "warnings": warnings, "computed": computed}

            e_val = p_exp["si_value"] if use_si_normalized else p_exp["value"]
            e_float = float(e_val)
            computed["expected_si_value"] = e_float

            if e_float == 0.0:
                rel_err = abs(c_float)
                fp_score = 1.0 if rel_err <= rel_tol else 0.0
            else:
                rel_err = abs(c_float - e_float) / abs(e_float)
                if c_float == 0.0:
                    fp_score = 0.0
                else:
                    ratio_abs = abs(c_float / e_float)
                    fp_score = max(0.0, 1.0 - abs(math.log10(ratio_abs)) / 3.0)

            computed["rel_err"] = rel_err
            computed["fp_score"] = fp_score

            if rel_err > rel_tol:
                diag = "NUMERIC_MISMATCH"
                if e_float != 0.0 and c_float != 0.0:
                    if (c_float * e_float) < 0 and abs(abs(c_float) - abs(e_float)) / abs(e_float) <= max(rel_tol, 0.03):
                        diag = "SIGN_FLIP"
                    else:
                        log_r = math.log10(abs(c_float / e_float))
                        nearest_k = round(log_r)
                        if nearest_k != 0 and abs(log_r - nearest_k) < 0.02:
                            # Check if exponent sign flip: same mantissa m in [1,10) with exp_c == -exp_e
                            exp_c = math.floor(math.log10(abs(c_float)))
                            exp_e = math.floor(math.log10(abs(e_float)))
                            mant_c = abs(c_float) / (10.0 ** exp_c)
                            mant_e = abs(e_float) / (10.0 ** exp_e)
                            if exp_c == -exp_e and abs(exp_e) >= 1 and abs(mant_c - mant_e) / max(mant_e, 1e-12) < 0.02:
                                diag = "EXPONENT_SIGN_FLIP"
                            elif abs(nearest_k) in (3, 6, 9, 12):
                                diag = f"SI_PREFIX_10^{nearest_k:+d}_SHIFT"
                            else:
                                diag = f"MAGNITUDE_SHIFT_10^{nearest_k:+d}"
                computed["diagnosis"] = diag
                errors.append({
                    "code": "WAVE58_SCINUM_FERMI_FAIL",
                    "subcode": diag,
                    "message": (
                        f"Scientific numeric mismatch ({diag}): claimed={c_float:.6g} "
                        f"vs expected={e_float:.6g} (rel_err={rel_err:.3%}, fp_score={fp_score:.3f})."
                    ),
                })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}


# ---------------------------------------------------------------------------
# 4. Unified Wave 58 Entry Point
# ---------------------------------------------------------------------------

def run_wave58_thermo_gears_scinum_guard(
    brayton_spec: Optional[Dict[str, Any]] = None,
    rankine_spec: Optional[Dict[str, Any]] = None,
    agma_gear_spec: Optional[Dict[str, Any]] = None,
    planetary_spec: Optional[Dict[str, Any]] = None,
    scinum_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Wave 58 gate runner for APEX-HERMES v10.44."""
    blocking_errors: List[Dict[str, Any]] = []
    warnings: List[str] = []
    metrics: Dict[str, Any] = {}

    if brayton_spec:
        res = ThermodynamicCycleExergyVerifier.verify_brayton_cycle(**brayton_spec)
        metrics["brayton"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if rankine_spec:
        res = ThermodynamicCycleExergyVerifier.verify_rankine_cycle(**rankine_spec)
        metrics["rankine"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if agma_gear_spec:
        res = GearAGMAAndPlanetaryVerifier.verify_agma_spur_gear(**agma_gear_spec)
        metrics["agma_gear"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if planetary_spec:
        res = GearAGMAAndPlanetaryVerifier.verify_planetary_gearset(**planetary_spec)
        metrics["planetary"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if scinum_spec:
        res = ScientificNumericCanonicalizerAndFermiGate.verify_numeric_claim(**scinum_spec)
        metrics["scinum"] = res["computed"]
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
    # 1. Clean Brayton (actual regenerative, MIT 16.unified benchmark)
    r_b_clean = ThermodynamicCycleExergyVerifier.verify_brayton_cycle(
        T1_K=300.0, T3_K=1300.0, r_p=8.0, eta_c=0.80, eta_t=0.85,
        use_regen=True, regen_eff=0.80,
        claimed={
            "T2a_K": 604.2927, "T4a_K": 805.0095, "T5_K": 764.8661,
            "w_net_kJ_kg": 191.6513, "eta_th": 0.356355,
            "x_dest_comp_kJ_kg": 32.0934, "x_dest_turb_kJ_kg": 34.5414,
        },
    )
    assert r_b_clean["passed"], f"Clean Brayton failed: {r_b_clean}"

    # 1b. Sabotaged Brayton: compressor eta multiplied + regen crossover at r_p=16
    r_b_sab = ThermodynamicCycleExergyVerifier.verify_brayton_cycle(
        T1_K=300.0, T3_K=1300.0, r_p=16.0, eta_c=0.80, eta_t=0.85,
        use_regen=True, regen_eff=0.80,
    )
    assert not r_b_sab["passed"]
    assert any(e["subcode"] == "REGEN_CROSSOVER_INFEASIBLE" for e in r_b_sab["errors"])

    r_b_eta = ThermodynamicCycleExergyVerifier.verify_brayton_cycle(
        T1_K=300.0, T3_K=1300.0, r_p=8.0, eta_c=0.80, eta_t=0.85,
        claimed={"T2a_K": 494.75},
    )
    assert not r_b_eta["passed"]
    assert any(e["subcode"] == "COMPRESSOR_ETA_MULTIPLIED_TRAP" for e in r_b_eta["errors"])

    # 2. Clean Rankine + 1000x Pa-vs-kPa pump trap
    r_r_clean = ThermodynamicCycleExergyVerifier.verify_rankine_cycle(
        P1_kPa=10.0, P2_kPa=3000.0, v1_m3_kg=0.001010,
        h1_kJ_kg=191.81, h3_kJ_kg=3116.1, h4s_kJ_kg=2136.1488,
        eta_p=0.85, eta_t=0.87, T_cond_K=318.96, T_max_K=623.15,
        claimed={"w_p_a_kJ_kg": 3.5528, "w_net_kJ_kg": 849.0047, "eta_th": 0.290682},
    )
    assert r_r_clean["passed"], f"Clean Rankine failed: {r_r_clean}"

    r_r_sab = ThermodynamicCycleExergyVerifier.verify_rankine_cycle(
        P1_kPa=10.0, P2_kPa=3000.0, v1_m3_kg=0.001010,
        h1_kJ_kg=191.81, h3_kJ_kg=3116.1, h4s_kJ_kg=2136.1488,
        eta_p=0.85, eta_t=0.87,
        claimed={"w_p_a_kJ_kg": 3552.82},
    )
    assert not r_r_sab["passed"]
    assert any(e["subcode"] == "RANKINE_PA_VS_KPA_1000X_TRAP" for e in r_r_sab["errors"])

    # 3. Clean AGMA 2101-D04 spur gear + S_H vs S_H^2 pitting power trap
    r_g_clean = GearAGMAAndPlanetaryVerifier.verify_agma_spur_gear(
        N1=17, N2=52, m_t_mm=2.5, b_mm=38.0, phi_deg=20.0, n1_rpm=1800.0,
        power_kW=3.0, Ko=1.0, Kv=1.25, Ks=1.0, KH=1.22, KB=1.0, ZR=1.0,
        YJ1=0.30, ZE_sqrtMPa=189.78, ZI=0.12110, sigma_FP_MPa=216.16, sigma_HP_MPa=733.46,
        claimed={"sigma_b_MPa": 40.08, "S_F": 5.394, "sigma_c_MPa": 458.61, "S_H": 1.599, "S_H_power": 2.558, "P_max_pit_kW": 7.673},
    )
    assert r_g_clean["passed"], f"Clean AGMA failed: {r_g_clean}"

    r_g_sab = GearAGMAAndPlanetaryVerifier.verify_agma_spur_gear(
        N1=17, N2=52, m_t_mm=2.5, b_mm=38.0, phi_deg=20.0, n1_rpm=1800.0,
        power_kW=3.0, Ko=1.0, Kv=1.25, Ks=1.0, KH=1.22, KB=1.0, ZR=1.0,
        YJ1=0.30, ZE_sqrtMPa=189.78, ZI=0.12110, sigma_FP_MPa=216.16, sigma_HP_MPa=733.46,
        claimed={"S_H_power": 1.599, "P_max_pit_kW": 4.798},
    )
    assert not r_g_sab["passed"]
    subcodes_g = {e["subcode"] for e in r_g_sab["errors"]}
    assert "SH_VS_SH_SQUARED_PITTING_TRAP" in subcodes_g
    assert "P_MAX_PITTING_LINEAR_SH_TRAP" in subcodes_g

    # 4. Planetary gearset (clean 15/15/45 K=3, sabotaged K=6 tip interference + dropped +1)
    r_p_clean = GearAGMAAndPlanetaryVerifier.verify_planetary_gearset(
        N_S=15, N_P=15, N_R=45, K_planets=3, omega_S=1200.0, omega_R=0.0,
        claimed={"fixed_ring_ratio": 4.0, "omega_C": 300.0},
    )
    assert r_p_clean["passed"], f"Clean planetary failed: {r_p_clean}"

    r_p_sab = GearAGMAAndPlanetaryVerifier.verify_planetary_gearset(
        N_S=15, N_P=15, N_R=45, K_planets=6, omega_S=1200.0, omega_R=0.0,
        claimed={"fixed_ring_ratio": 3.0},
    )
    assert not r_p_sab["passed"]
    subcodes_p = {e["subcode"] for e in r_p_sab["errors"]}
    assert "PLANETARY_TIP_CLEARANCE_VIOLATION" in subcodes_p
    assert "PLANETARY_DROPPED_PLUS_ONE_TRAP" in subcodes_p

    # 5. Scientific notation canonicalizer & Fermi gate
    r_s_clean = ScientificNumericCanonicalizerAndFermiGate.verify_numeric_claim(
        claimed_raw="1.25 × 10⁻⁴ kPa", expected_raw="0.125 Pa", rel_tol=0.01, domain_bound="positive"
    )
    assert r_s_clean["passed"], f"Clean scinum failed: {r_s_clean}"

    r_s_ms = ScientificNumericCanonicalizerAndFermiGate.verify_numeric_claim(
        claimed_raw="12.5 m/s", expected_raw="12.5 m/s", domain_bound="speed_m_s"
    )
    assert r_s_ms["passed"] and r_s_ms["computed"]["claimed_si_exp"] == 0

    r_s_expflip = ScientificNumericCanonicalizerAndFermiGate.verify_numeric_claim(
        claimed_raw="1.25×10^{4}", expected_raw="1.25e-4", rel_tol=0.02
    )
    assert not r_s_expflip["passed"]
    assert r_s_expflip["computed"]["diagnosis"] == "EXPONENT_SIGN_FLIP"

    r_s_prefix = ScientificNumericCanonicalizerAndFermiGate.verify_numeric_claim(
        claimed_raw="3552.82", expected_raw="3.55282", rel_tol=0.02
    )
    assert not r_s_prefix["passed"]
    assert r_s_prefix["computed"]["diagnosis"] == "SI_PREFIX_10^+3_SHIFT"

    # 6. Unified entry point E2E
    r_u = run_wave58_thermo_gears_scinum_guard(
        brayton_spec=dict(T1_K=300.0, T3_K=1300.0, r_p=8.0, eta_c=0.80, eta_t=0.85, use_regen=True, regen_eff=0.80),
        rankine_spec=dict(P1_kPa=10.0, P2_kPa=3000.0, v1_m3_kg=0.001010, h1_kJ_kg=191.81, h3_kJ_kg=3116.1, h4s_kJ_kg=2136.1488, eta_p=0.85, eta_t=0.87),
        agma_gear_spec=dict(N1=17, N2=52, m_t_mm=2.5, b_mm=38.0, n1_rpm=1800.0, power_kW=3.0, Kv=1.25, KH=1.22, YJ1=0.30, sigma_FP_MPa=216.16, sigma_HP_MPa=733.46),
        planetary_spec=dict(N_S=15, N_P=15, N_R=45, K_planets=3, omega_S=1200.0, omega_R=0.0),
        scinum_spec=dict(claimed_raw="1.25×10⁻⁴ kPa", expected_raw="0.125 Pa", domain_bound="positive"),
    )
    assert r_u["passed"], f"Unified clean failed: {r_u}"

    print("WAVE 58 (v10.44) THERMO_EXERGY + AGMA_GEARS_PLANETARY + SCINUM_FERMI SELFTEST PASSED")


if __name__ == "__main__":
    _run_selftests()
