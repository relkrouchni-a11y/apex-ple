"""
APEX-HERMES v10.41 — Wave 55 Deterministic Verifiers & Provenance Rollback Harness
===================================================================================
Pure Python stdlib (zero external dependencies). Three orthogonal Stage-2 guards:
  1. FractureAndLameCylinderVerifier:
     - LEFM Mode I (K_I = Y*sigma*sqrt(pi*a)), critical crack size a_c, ASTM E399
       plane-strain thickness B >= 2.5*(K_Ic/sigma_y)^2, Paris fatigue life N_f
       (m != 2 and m == 2). Catches mm-vs-m (31.62x), 2a-vs-a (1.414x), and
       mis-signed (1 - m/2) negative-cycle traps.
     - Thick-Wall Lame cylinder (r_i/t < 10) hoop/radial/axial stress & 3D inner-wall
       Von Mises / Tresca yield check. Catches thin-wall Pr/t under-prediction and
       omitting compressive radial stress (-p_i) in Von Mises.
  2. CompressibleGasDynamicsVerifier:
     - Isentropic stagnation ratios, critical choked flow (P*/P0, m_dot_max),
       double-valued Area-Mach branch solver (subsonic vs supersonic), and
       Rankine-Hugoniot normal shock (M1 > 1, P02/P01 < 1, Delta_s > 0).
     - Catches P02=P01 shock conservation trap, incompressible Bernoulli at M > 0.3,
       Celsius-vs-Kelvin temperature trap, wrong A/A* branch, and 2nd-Law expansion
       shock (M1 <= 1 -> M2 >= 1).
  3. ExecutionProvenanceRollbackManager:
     - Append-only causal DAG with declared dependency edges (Airlock 2611.06727,
       Grade 2606.22741, Safe to Resume? 2608.29381, ACRFence 2603.20625,
       RIR 2609.18304, State-Transfer Auditing 2611.23346).
     - Cycle/duplicate rejection, exact forward taint closure, latest clean frontier,
       non-idempotent effect fencing, and token-savings vs cold restart.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import hashlib
import json
import math
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple


# =============================================================================
# 1. Fracture Mechanics (LEFM + Paris) & Thick-Wall Lame Cylinder Verifier
# =============================================================================

class FractureAndLameCylinderVerifier:
    """Deterministic verifier for LEFM, Paris crack-growth life, and Lame thick-wall cylinders."""

    @staticmethod
    def verify_lefm_and_paris(
        sigma_max_mpa: float,
        sigma_min_mpa: float,
        k_ic_mpa_sqrt_m: float,
        a_i_m: float,
        y_factor: float = 1.0,
        paris_c_m: Optional[float] = None,
        paris_m: Optional[float] = None,
        sigma_y_mpa: Optional[float] = None,
        thickness_b_m: Optional[float] = None,
        crack_geometry: str = "center_through",  # "center_through" (2a) | "edge" (a)
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[str] = []
        warnings: List[str] = []

        if sigma_max_mpa <= 0.0:
            errors.append(f"INVALID_SIGMA_MAX: sigma_max_mpa={sigma_max_mpa} must be > 0")
        if k_ic_mpa_sqrt_m <= 0.0:
            errors.append(f"INVALID_KIC: k_ic_mpa_sqrt_m={k_ic_mpa_sqrt_m} must be > 0")
        if a_i_m <= 0.0:
            errors.append(f"INVALID_A_I: a_i_m={a_i_m} must be > 0")
        if y_factor <= 0.0:
            errors.append(f"INVALID_Y: y_factor={y_factor} must be > 0")
        if errors:
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        # Tensile range truncation if sigma_min < 0 (standard LEFM closure convention)
        delta_sigma = sigma_max_mpa - max(0.0, sigma_min_mpa)
        k_i_max_init = y_factor * sigma_max_mpa * math.sqrt(math.pi * a_i_m)
        delta_k_init = y_factor * delta_sigma * math.sqrt(math.pi * a_i_m)
        a_c_m = (1.0 / math.pi) * (k_ic_mpa_sqrt_m / (y_factor * sigma_max_mpa)) ** 2

        computed: Dict[str, Any] = {
            "a_i_m": a_i_m,
            "k_i_max_init_mpa_sqrt_m": k_i_max_init,
            "delta_k_init_mpa_sqrt_m": delta_k_init,
            "a_c_m": a_c_m,
            "total_critical_crack_m": (2.0 * a_c_m) if crack_geometry == "center_through" else a_c_m,
        }

        if a_i_m >= a_c_m:
            errors.append(
                f"IMMEDIATE_FRACTURE: initial crack a_i={a_i_m:.6g} m >= critical a_c={a_c_m:.6g} m"
            )

        # ASTM E399 plane-strain validity check
        if sigma_y_mpa is not None and sigma_y_mpa > 0.0:
            b_min_m = 2.5 * (k_ic_mpa_sqrt_m / sigma_y_mpa) ** 2
            computed["astm_e399_b_min_m"] = b_min_m
            if thickness_b_m is not None:
                plane_strain_valid = thickness_b_m >= b_min_m
                computed["plane_strain_valid"] = plane_strain_valid
                if not plane_strain_valid:
                    warnings.append(
                        f"ASTM_E399_PLANE_STRAIN_VIOLATION: B={thickness_b_m:.6g} m < B_min={b_min_m:.6g} m"
                    )

        # Paris Law fatigue life integration (constant Y)
        n_f: Optional[float] = None
        if paris_c_m is not None and paris_m is not None:
            if paris_c_m <= 0.0 or delta_sigma <= 0.0:
                errors.append("INVALID_PARIS_PARAMS: paris_c_m and delta_sigma must be > 0")
            elif a_i_m < a_c_m:
                da_dn_init = paris_c_m * (delta_k_init ** paris_m)
                computed["da_dn_init_m_per_cycle"] = da_dn_init
                denom_base = paris_c_m * ((y_factor * delta_sigma * math.sqrt(math.pi)) ** paris_m)
                if abs(paris_m - 2.0) < 1e-12:
                    n_f = math.log(a_c_m / a_i_m) / denom_base
                else:
                    exp = 1.0 - 0.5 * paris_m
                    n_f = (a_c_m ** exp - a_i_m ** exp) / (denom_base * exp)
                computed["n_f_cycles"] = n_f
                if n_f <= 0.0:
                    errors.append(f"PARIS_NONPOSITIVE_LIFE: computed N_f={n_f:.6g} <= 0")

        # Validate claimed values and diagnose silent LLM traps
        if claimed:
            if "k_i_max_init_mpa_sqrt_m" in claimed:
                c_ki = float(claimed["k_i_max_init_mpa_sqrt_m"])
                if abs(c_ki - k_i_max_init) > rel_tol * max(abs(k_i_max_init), 1e-12):
                    ratio = c_ki / max(k_i_max_init, 1e-12)
                    if abs(ratio - math.sqrt(1000.0)) < 0.5:
                        errors.append(
                            f"LEFM_MM_UNIT_TRAP: claimed K_I={c_ki:.4f} is ~31.62x exact {k_i_max_init:.4f} "
                            "(plugged crack length in mm instead of m)"
                        )
                    elif crack_geometry == "center_through" and abs(ratio - math.sqrt(2.0)) < 0.05:
                        errors.append(
                            f"LEFM_2A_HALF_CRACK_TRAP: claimed K_I={c_ki:.4f} is ~1.414x exact {k_i_max_init:.4f} "
                            "(plugged full center crack 2a instead of half-crack a)"
                        )
                    else:
                        errors.append(
                            f"LEFM_KI_MISMATCH: claimed={c_ki:.6g} vs exact={k_i_max_init:.6g} MPa*sqrt(m)"
                        )

            if "delta_k_init_mpa_sqrt_m" in claimed:
                c_dk = float(claimed["delta_k_init_mpa_sqrt_m"])
                if abs(c_dk - delta_k_init) > rel_tol * max(abs(delta_k_init), 1e-12):
                    ratio = c_dk / max(delta_k_init, 1e-12)
                    if abs(ratio - math.sqrt(1000.0)) < 0.5:
                        errors.append(
                            f"LEFM_MM_UNIT_TRAP: claimed Delta_K={c_dk:.4f} is ~31.62x exact {delta_k_init:.4f}"
                        )
                    elif crack_geometry == "center_through" and abs(ratio - math.sqrt(2.0)) < 0.05:
                        errors.append(
                            f"LEFM_2A_HALF_CRACK_TRAP: claimed Delta_K={c_dk:.4f} is ~1.414x exact {delta_k_init:.4f}"
                        )
                    else:
                        errors.append(
                            f"LEFM_DELTA_K_MISMATCH: claimed={c_dk:.6g} vs exact={delta_k_init:.6g}"
                        )

            if "a_c_m" in claimed:
                c_ac = float(claimed["a_c_m"])
                if abs(c_ac - a_c_m) > rel_tol * max(abs(a_c_m), 1e-12):
                    errors.append(
                        f"LEFM_AC_MISMATCH: claimed a_c={c_ac:.6g} m vs exact={a_c_m:.6g} m"
                    )

            if "plane_strain_valid" in claimed and "plane_strain_valid" in computed:
                if bool(claimed["plane_strain_valid"]) != bool(computed["plane_strain_valid"]):
                    errors.append(
                        f"ASTM_E399_VALIDITY_MISMATCH: claimed={claimed['plane_strain_valid']} "
                        f"vs exact={computed['plane_strain_valid']} (B_min={computed['astm_e399_b_min_m']:.6g} m)"
                    )

            if "n_f_cycles" in claimed and n_f is not None:
                c_nf = float(claimed["n_f_cycles"])
                if c_nf <= 0.0:
                    errors.append(
                        f"PARIS_NEGATIVE_CYCLES_SIGN_TRAP: claimed N_f={c_nf:.4f} <= 0 "
                        f"(likely mis-signed (1 - m/2) for m={paris_m}; exact N_f={n_f:.2f})"
                    )
                elif abs(c_nf - n_f) > rel_tol * max(abs(n_f), 1e-12):
                    errors.append(
                        f"PARIS_LIFE_MISMATCH: claimed N_f={c_nf:.6g} vs exact={n_f:.6g} cycles"
                    )

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}

    @staticmethod
    def verify_lame_cylinder(
        r_i: float,
        r_o: float,
        p_i_mpa: float,
        p_o_mpa: float = 0.0,
        end_condition: str = "closed",  # "closed" | "open"
        s_y_mpa: Optional[float] = None,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[str] = []
        warnings: List[str] = []

        if r_i <= 0.0 or r_o <= r_i:
            errors.append(f"INVALID_GEOMETRY: require 0 < r_i < r_o (got r_i={r_i}, r_o={r_o})")
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        t = r_o - r_i
        r_i_over_t = r_i / t
        is_thick_wall = r_i_over_t < 10.0

        denom = r_o * r_o - r_i * r_i
        # General Lame equations at inner wall r = r_i and outer wall r = r_o
        sigma_theta_i = (p_i_mpa * (r_o * r_o + r_i * r_i) - 2.0 * p_o_mpa * r_o * r_o) / denom
        sigma_r_i = -p_i_mpa
        sigma_theta_o = (2.0 * p_i_mpa * r_i * r_i - p_o_mpa * (r_o * r_o + r_i * r_i)) / denom
        sigma_r_o = -p_o_mpa
        sigma_z = ((p_i_mpa * r_i * r_i - p_o_mpa * r_o * r_o) / denom) if end_condition == "closed" else 0.0

        # 3D Von Mises & Tresca at inner wall
        vm_inner = math.sqrt(
            0.5 * (
                (sigma_theta_i - sigma_z) ** 2
                + (sigma_z - sigma_r_i) ** 2
                + (sigma_r_i - sigma_theta_i) ** 2
            )
        )
        # Diagnostic: Von Mises if radial stress -p_i is erroneously omitted (sigma_r = 0)
        vm_no_radial = math.sqrt(
            0.5 * (
                (sigma_theta_i - sigma_z) ** 2
                + (sigma_z - 0.0) ** 2
                + (0.0 - sigma_theta_i) ** 2
            )
        )
        tresca_tau_max = 0.5 * (
            max(sigma_theta_i, sigma_r_i, sigma_z) - min(sigma_theta_i, sigma_r_i, sigma_z)
        )
        thin_wall_hoop = (p_i_mpa - p_o_mpa) * r_i / t

        computed: Dict[str, Any] = {
            "r_i_over_t": r_i_over_t,
            "is_thick_wall": is_thick_wall,
            "sigma_theta_inner_mpa": sigma_theta_i,
            "sigma_r_inner_mpa": sigma_r_i,
            "sigma_theta_outer_mpa": sigma_theta_o,
            "sigma_r_outer_mpa": sigma_r_o,
            "sigma_z_mpa": sigma_z,
            "von_mises_inner_mpa": vm_inner,
            "tresca_tau_max_inner_mpa": tresca_tau_max,
            "thin_wall_hoop_mpa": thin_wall_hoop,
        }
        if s_y_mpa is not None and s_y_mpa > 0.0 and vm_inner > 0.0:
            computed["safety_factor_vm"] = s_y_mpa / vm_inner

        if claimed:
            if claimed.get("used_thin_wall_formula") and is_thick_wall:
                errors.append(
                    f"THIN_WALL_ON_THICK_CYLINDER_TRAP: r_i/t={r_i_over_t:.3f} < 10 requires Lame equations "
                    f"(thin-wall hoop={thin_wall_hoop:.2f} MPa vs exact={sigma_theta_i:.2f} MPa)"
                )

            if "sigma_theta_inner_mpa" in claimed:
                c_st = float(claimed["sigma_theta_inner_mpa"])
                if abs(c_st - sigma_theta_i) > rel_tol * max(abs(sigma_theta_i), 1e-12):
                    if is_thick_wall and abs(c_st - thin_wall_hoop) <= 0.03 * max(abs(thin_wall_hoop), 1e-12):
                        errors.append(
                            f"LAME_THIN_WALL_SUBSTITUTION_TRAP: claimed sigma_theta={c_st:.2f} MPa matches "
                            f"thin-wall Pr/t={thin_wall_hoop:.2f} MPa instead of Lame={sigma_theta_i:.2f} MPa "
                            f"(r_i/t={r_i_over_t:.2f} < 10)"
                        )
                    else:
                        errors.append(
                            f"LAME_HOOP_MISMATCH: claimed={c_st:.4f} vs exact={sigma_theta_i:.4f} MPa"
                        )

            if "von_mises_inner_mpa" in claimed:
                c_vm = float(claimed["von_mises_inner_mpa"])
                if abs(c_vm - vm_inner) > rel_tol * max(abs(vm_inner), 1e-12):
                    if abs(c_vm - vm_no_radial) <= 0.03 * max(abs(vm_no_radial), 1e-12):
                        errors.append(
                            f"LAME_MISSING_RADIAL_STRESS_TRAP: claimed Von Mises={c_vm:.2f} MPa omits "
                            f"compressive inner-wall sigma_r={sigma_r_i:.2f} MPa (exact={vm_inner:.2f} MPa)"
                        )
                    else:
                        errors.append(
                            f"LAME_VON_MISES_MISMATCH: claimed={c_vm:.4f} vs exact={vm_inner:.4f} MPa"
                        )

            if "sigma_r_inner_mpa" in claimed:
                c_sr = float(claimed["sigma_r_inner_mpa"])
                if abs(c_sr - sigma_r_i) > rel_tol * max(abs(sigma_r_i), 1.0):
                    errors.append(
                        f"LAME_RADIAL_INNER_MISMATCH: claimed={c_sr:.4f} vs exact={sigma_r_i:.4f} MPa"
                    )

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}


# =============================================================================
# 2. Compressible Gas Dynamics Verifier (Isentropic, Choked, Normal Shock)
# =============================================================================

class CompressibleGasDynamicsVerifier:
    """Deterministic verifier for 1D ideal-gas isentropic flow, choked nozzles, and normal shocks."""

    @staticmethod
    def area_mach_ratio(mach: float, gamma: float = 1.4) -> float:
        if mach <= 0.0:
            raise ValueError("Mach number must be > 0")
        gp1 = gamma + 1.0
        gm1 = gamma - 1.0
        term = (2.0 / gp1) * (1.0 + 0.5 * gm1 * mach * mach)
        return (1.0 / mach) * (term ** (gp1 / (2.0 * gm1)))

    @classmethod
    def solve_mach_from_area_ratio(
        cls, area_ratio: float, gamma: float = 1.4, branch: str = "supersonic"
    ) -> float:
        if area_ratio < 1.0 - 1e-12:
            raise ValueError(f"A/A*={area_ratio} cannot be < 1.0")
        if abs(area_ratio - 1.0) <= 1e-12:
            return 1.0
        if branch == "subsonic":
            lo, hi = 1e-6, 1.0
            for _ in range(100):
                mid = 0.5 * (lo + hi)
                if cls.area_mach_ratio(mid, gamma) > area_ratio:
                    lo = mid
                else:
                    hi = mid
            return 0.5 * (lo + hi)
        if branch == "supersonic":
            lo, hi = 1.0, 2.0
            while cls.area_mach_ratio(hi, gamma) < area_ratio and hi < 1e4:
                hi *= 2.0
            for _ in range(100):
                mid = 0.5 * (lo + hi)
                if cls.area_mach_ratio(mid, gamma) < area_ratio:
                    lo = mid
                else:
                    hi = mid
            return 0.5 * (lo + hi)
        raise ValueError(f"Unknown branch: {branch} (expected 'subsonic' or 'supersonic')")

    @classmethod
    def verify_isentropic_and_choked(
        cls,
        gamma: float = 1.4,
        r_gas_j_kg_k: float = 287.05,
        p0_pa: float = 500000.0,
        t0_k: float = 300.0,
        p_back_pa: Optional[float] = None,
        a_throat_m2: Optional[float] = None,
        mach: Optional[float] = None,
        area_ratio: Optional[float] = None,
        expected_branch: str = "supersonic",
        temperature_unit: str = "K",
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.015,
    ) -> Dict[str, Any]:
        errors: List[str] = []
        warnings: List[str] = []

        if temperature_unit.upper() != "K":
            errors.append(
                f"GASDYN_CELSIUS_KELVIN_TRAP: temperature_unit='{temperature_unit}' — "
                "compressible flow equations strictly require absolute Kelvin (K)"
            )
        if t0_k <= 0.0 or p0_pa <= 0.0 or gamma <= 1.0 or r_gas_j_kg_k <= 0.0:
            errors.append("GASDYN_INVALID_THERMO_PARAMS: require T0>0 K, P0>0 Pa, gamma>1, R>0")
        if errors:
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        gm1 = gamma - 1.0
        gp1 = gamma + 1.0
        t_star_over_t0 = 2.0 / gp1
        p_star_over_p0 = t_star_over_t0 ** (gamma / gm1)
        rho_star_over_rho0 = t_star_over_t0 ** (1.0 / gm1)

        computed: Dict[str, Any] = {
            "t_star_over_t0": t_star_over_t0,
            "p_star_over_p0": p_star_over_p0,
            "rho_star_over_rho0": rho_star_over_rho0,
            "p_star_pa": p0_pa * p_star_over_p0,
            "t_star_k": t0_k * t_star_over_t0,
        }
        v_star = math.sqrt(gamma * r_gas_j_kg_k * computed["t_star_k"])
        rho_star = computed["p_star_pa"] / (r_gas_j_kg_k * computed["t_star_k"])
        computed["v_star_m_s"] = v_star
        computed["rho_star_kg_m3"] = rho_star

        if p_back_pa is not None:
            is_choked = (p_back_pa / p0_pa) <= p_star_over_p0 + 1e-12
            computed["is_choked"] = is_choked

        if a_throat_m2 is not None and a_throat_m2 > 0.0:
            m_dot_max = (
                (p0_pa * a_throat_m2 / math.sqrt(t0_k))
                * math.sqrt(gamma / r_gas_j_kg_k)
                * ((2.0 / gp1) ** (gp1 / (2.0 * gm1)))
            )
            computed["m_dot_max_kg_s"] = m_dot_max

        if mach is not None and mach > 0.0:
            t0_over_t = 1.0 + 0.5 * gm1 * mach * mach
            p0_over_p = t0_over_t ** (gamma / gm1)
            rho0_over_rho = t0_over_t ** (1.0 / gm1)
            computed["t0_over_t"] = t0_over_t
            computed["p0_over_p"] = p0_over_p
            computed["rho0_over_rho"] = rho0_over_rho
            computed["area_ratio"] = cls.area_mach_ratio(mach, gamma)
            if claimed and claimed.get("used_incompressible_bernoulli") and mach > 0.3:
                rho_drop_pct = (1.0 - 1.0 / rho0_over_rho) * 100.0
                errors.append(
                    f"GASDYN_INCOMPRESSIBLE_BERNOULLI_TRAP: Mach={mach:.3f} > 0.3 "
                    f"(density drops {rho_drop_pct:.2f}%; incompressible Bernoulli invalid)"
                )

        if area_ratio is not None:
            m_sub = cls.solve_mach_from_area_ratio(area_ratio, gamma, "subsonic")
            m_sup = cls.solve_mach_from_area_ratio(area_ratio, gamma, "supersonic")
            computed["mach_subsonic_root"] = m_sub
            computed["mach_supersonic_root"] = m_sup
            target_m = m_sup if expected_branch == "supersonic" else m_sub
            alt_m = m_sub if expected_branch == "supersonic" else m_sup
            if claimed and "mach_from_area_ratio" in claimed:
                c_m = float(claimed["mach_from_area_ratio"])
                if abs(c_m - target_m) > rel_tol * max(abs(target_m), 1e-6):
                    if abs(c_m - alt_m) <= 0.03 * max(abs(alt_m), 1e-6):
                        errors.append(
                            f"GASDYN_WRONG_AREA_MACH_BRANCH_TRAP: claimed M={c_m:.5f} is the opposite branch "
                            f"(expected {expected_branch} root M={target_m:.5f} for A/A*={area_ratio:.4f})"
                        )
                    else:
                        errors.append(
                            f"GASDYN_AREA_MACH_MISMATCH: claimed M={c_m:.5f} vs exact {expected_branch} M={target_m:.5f}"
                        )

        if claimed:
            if "m_dot_max_kg_s" in claimed and "m_dot_max_kg_s" in computed:
                c_md = float(claimed["m_dot_max_kg_s"])
                if abs(c_md - computed["m_dot_max_kg_s"]) > rel_tol * computed["m_dot_max_kg_s"]:
                    errors.append(
                        f"GASDYN_MDOT_MISMATCH: claimed={c_md:.6f} vs exact={computed['m_dot_max_kg_s']:.6f} kg/s"
                    )
            if "is_choked" in claimed and "is_choked" in computed:
                if bool(claimed["is_choked"]) != bool(computed["is_choked"]):
                    errors.append(
                        f"GASDYN_CHOKING_STATE_MISMATCH: claimed={claimed['is_choked']} vs exact={computed['is_choked']}"
                    )

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}

    @staticmethod
    def verify_normal_shock(
        m1: float,
        gamma: float = 1.4,
        r_gas_j_kg_k: float = 287.05,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.015,
    ) -> Dict[str, Any]:
        errors: List[str] = []
        warnings: List[str] = []

        if m1 <= 1.0:
            errors.append(
                f"NORMAL_SHOCK_SECOND_LAW_EXPANSION_TRAP: upstream M1={m1:.4f} <= 1.0 "
                "(normal shock requires supersonic M1 > 1; expansion shock violates 2nd Law of Thermodynamics)"
            )
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        gm1 = gamma - 1.0
        gp1 = gamma + 1.0
        m1_sq = m1 * m1

        m2_sq = (1.0 + 0.5 * gm1 * m1_sq) / (gamma * m1_sq - 0.5 * gm1)
        m2 = math.sqrt(m2_sq)
        p2_over_p1 = 1.0 + (2.0 * gamma / gp1) * (m1_sq - 1.0)
        rho2_over_rho1 = (gp1 * m1_sq) / (2.0 + gm1 * m1_sq)
        t2_over_t1 = p2_over_p1 / rho2_over_rho1
        # Stagnation pressure ratio P02/P01 < 1 (irreversible entropy rise)
        p02_over_p01 = (
            ((gp1 * m1_sq) / (gm1 * m1_sq + 2.0)) ** (gamma / gm1)
            * ((gp1) / (2.0 * gamma * m1_sq - gm1)) ** (1.0 / gm1)
        )
        p02_over_p1 = p02_over_p01 * ((1.0 + 0.5 * gm1 * m1_sq) ** (gamma / gm1))
        delta_s = -r_gas_j_kg_k * math.log(p02_over_p01)

        computed = {
            "m1": m1,
            "m2": m2,
            "p2_over_p1": p2_over_p1,
            "rho2_over_rho1": rho2_over_rho1,
            "t2_over_t1": t2_over_t1,
            "p02_over_p01": p02_over_p01,
            "p02_over_p1": p02_over_p1,
            "delta_s_j_kg_k": delta_s,
            "t02_over_t01": 1.0,
        }

        if claimed:
            if "p02_over_p01" in claimed:
                c_p0 = float(claimed["p02_over_p01"])
                if abs(c_p0 - 1.0) < 0.01 and p02_over_p01 < 0.99:
                    errors.append(
                        f"NORMAL_SHOCK_P0_CONSERVATION_TRAP: claimed P02/P01={c_p0:.4f} assumes isentropic "
                        f"conservation across shock (exact P02/P01={p02_over_p01:.6f}, Delta_s={delta_s:.2f} J/kg-K)"
                    )
                elif abs(c_p0 - p02_over_p01) > rel_tol * p02_over_p01:
                    errors.append(
                        f"NORMAL_SHOCK_P0_MISMATCH: claimed={c_p0:.6f} vs exact={p02_over_p01:.6f}"
                    )
            if "m2" in claimed:
                c_m2 = float(claimed["m2"])
                if c_m2 >= 1.0:
                    errors.append(
                        f"NORMAL_SHOCK_SUBSONIC_M2_VIOLATION: claimed M2={c_m2:.4f} >= 1.0 (must be subsonic; exact={m2:.6f})"
                    )
                elif abs(c_m2 - m2) > rel_tol * m2:
                    errors.append(f"NORMAL_SHOCK_M2_MISMATCH: claimed={c_m2:.6f} vs exact={m2:.6f}")
            if "p2_over_p1" in claimed:
                c_p = float(claimed["p2_over_p1"])
                if abs(c_p - p2_over_p1) > rel_tol * p2_over_p1:
                    errors.append(f"NORMAL_SHOCK_P2P1_MISMATCH: claimed={c_p:.6f} vs exact={p2_over_p1:.6f}")
            if "delta_s_j_kg_k" in claimed:
                c_ds = float(claimed["delta_s_j_kg_k"])
                if c_ds <= 0.0:
                    errors.append(
                        f"NORMAL_SHOCK_ENTROPY_VIOLATION: claimed Delta_s={c_ds:.4f} <= 0 (exact=+{delta_s:.4f})"
                    )
                elif abs(c_ds - delta_s) > rel_tol * delta_s:
                    errors.append(f"NORMAL_SHOCK_ENTROPY_MISMATCH: claimed={c_ds:.4f} vs exact={delta_s:.4f}")

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}


# =============================================================================
# 3. Execution-Trace Provenance DAG & Minimal-Rollback Checkpoint Manager
# =============================================================================

@dataclass(frozen=True)
class StepArtifact:
    step_id: str
    parent_ids: Tuple[str, ...]
    artifact_hash: str
    verified_status: str  # "VERIFIED" | "UNVERIFIED" | "FAILED"
    token_cost: int = 0
    external_effects: Tuple[str, ...] = ()


@dataclass(frozen=True)
class RollbackPlan:
    failed_roots: Tuple[str, ...]
    tainted_blast_radius: Tuple[str, ...]
    keep_all_clean: Tuple[str, ...]
    clean_frontier: Tuple[str, ...]
    recompute_order: Tuple[str, ...]
    fenced_effects: Tuple[str, ...]
    tokens_total: int
    tokens_kept_clean: int
    tokens_recomputed: int
    tokens_saved_vs_cold_restart: int
    savings_ratio: float


class ExecutionProvenanceRollbackManager:
    """Append-only causal DAG with exact forward taint closure, clean-frontier recovery, and effect fencing."""

    VALID_STATUSES = frozenset({"VERIFIED", "UNVERIFIED", "FAILED"})

    def __init__(self) -> None:
        self._nodes: Dict[str, StepArtifact] = {}
        self._children: Dict[str, List[str]] = {}
        self._insert_order: List[str] = []

    @staticmethod
    def hash_payload(payload: object) -> str:
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def append_step(
        self,
        step_id: str,
        parent_ids: Iterable[str],
        artifact_hash: str,
        verified_status: str = "UNVERIFIED",
        token_cost: int = 0,
        external_effects: Iterable[str] = (),
    ) -> StepArtifact:
        if not step_id:
            raise ValueError("step_id must be non-empty")
        if step_id in self._nodes:
            raise ValueError(f"Duplicate step_id (append-only DAG): {step_id}")
        if verified_status not in self.VALID_STATUSES:
            raise ValueError(f"Invalid verified_status: {verified_status}")
        if token_cost < 0:
            raise ValueError("token_cost must be >= 0")

        parents = tuple(dict.fromkeys(parent_ids))
        for pid in parents:
            if pid == step_id:
                raise ValueError(f"Cycle rejected (self-loop): {step_id}")
            if pid not in self._nodes:
                raise ValueError(
                    f"Unknown parent_id '{pid}' for step '{step_id}' (causal order required)"
                )

        node = StepArtifact(
            step_id=step_id,
            parent_ids=parents,
            artifact_hash=artifact_hash,
            verified_status=verified_status,
            token_cost=token_cost,
            external_effects=tuple(dict.fromkeys(external_effects)),
        )
        self._nodes[step_id] = node
        self._children[step_id] = []
        self._insert_order.append(step_id)
        for pid in parents:
            self._children[pid].append(step_id)
        return node

    def mark_status(self, step_id: str, verified_status: str) -> None:
        if step_id not in self._nodes:
            raise KeyError(f"Unknown step_id: {step_id}")
        if verified_status not in self.VALID_STATUSES:
            raise ValueError(f"Invalid verified_status: {verified_status}")
        old = self._nodes[step_id]
        self._nodes[step_id] = StepArtifact(
            step_id=old.step_id,
            parent_ids=old.parent_ids,
            artifact_hash=old.artifact_hash,
            verified_status=verified_status,
            token_cost=old.token_cost,
            external_effects=old.external_effects,
        )

    def _toposort(self, subset: Optional[Set[str]] = None) -> List[str]:
        target = set(self._nodes) if subset is None else set(subset)
        indeg: Dict[str, int] = {nid: 0 for nid in target}
        for nid in target:
            for pid in self._nodes[nid].parent_ids:
                if pid in target:
                    indeg[nid] += 1
        order_idx = {nid: i for i, nid in enumerate(self._insert_order)}
        q = deque(sorted((nid for nid, d in indeg.items() if d == 0), key=lambda x: order_idx[x]))
        out: List[str] = []
        while q:
            u = q.popleft()
            out.append(u)
            for v in self._children[u]:
                if v in target:
                    indeg[v] -= 1
                    if indeg[v] == 0:
                        q.append(v)
        if len(out) != len(target):
            raise ValueError("Cycle detected in causal DAG")
        return out

    def compute_taint_closure(self, failed_roots: Iterable[str]) -> Set[str]:
        roots = list(failed_roots)
        for r in roots:
            if r not in self._nodes:
                raise KeyError(f"Unknown failed root step_id: {r}")
        tainted: Set[str] = set()
        q = deque(roots)
        while q:
            u = q.popleft()
            if u in tainted:
                continue
            tainted.add(u)
            for v in self._children[u]:
                if v not in tainted:
                    q.append(v)
        return tainted

    def plan_rollback(self, extra_failed_roots: Iterable[str] = ()) -> RollbackPlan:
        failed_roots_set = {
            nid for nid, n in self._nodes.items() if n.verified_status == "FAILED"
        }
        failed_roots_set.update(extra_failed_roots)
        tainted = self.compute_taint_closure(failed_roots_set)
        clean = set(self._nodes) - tainted
        clean_frontier_set = {
            nid for nid in clean if not any(c in clean for c in self._children[nid])
        }

        clean_topo = self._toposort(clean)
        tainted_topo = self._toposort(tainted)
        frontier_topo = [nid for nid in clean_topo if nid in clean_frontier_set]
        fenced_effects = tuple(
            dict.fromkeys(
                eff for nid in tainted_topo for eff in self._nodes[nid].external_effects
            )
        )

        tokens_total = sum(self._nodes[nid].token_cost for nid in self._nodes)
        tokens_kept = sum(self._nodes[nid].token_cost for nid in clean)
        tokens_recomp = sum(self._nodes[nid].token_cost for nid in tainted)
        savings_ratio = (tokens_kept / tokens_total) if tokens_total > 0 else 0.0

        return RollbackPlan(
            failed_roots=tuple(nid for nid in self._insert_order if nid in failed_roots_set),
            tainted_blast_radius=tuple(tainted_topo),
            keep_all_clean=tuple(clean_topo),
            clean_frontier=tuple(frontier_topo),
            recompute_order=tuple(tainted_topo),
            fenced_effects=fenced_effects,
            tokens_total=tokens_total,
            tokens_kept_clean=tokens_kept,
            tokens_recomputed=tokens_recomp,
            tokens_saved_vs_cold_restart=tokens_kept,
            savings_ratio=round(savings_ratio, 4),
        )

    @classmethod
    def verify_rollback_spec(cls, spec: Dict[str, Any]) -> Dict[str, Any]:
        errors: List[str] = []
        mgr = cls()
        steps = spec.get("steps", [])
        for st in steps:
            try:
                mgr.append_step(
                    step_id=st["step_id"],
                    parent_ids=st.get("parent_ids", ()),
                    artifact_hash=st.get("artifact_hash", cls.hash_payload(st["step_id"])),
                    verified_status=st.get("verified_status", "UNVERIFIED"),
                    token_cost=int(st.get("token_cost", 0)),
                    external_effects=st.get("external_effects", ()),
                )
            except (ValueError, KeyError) as exc:
                errors.append(f"PROVENANCE_DAG_INTEGRITY_ERROR: {exc}")
                return {"passed": False, "errors": errors, "plan": None}

        extra_failed = spec.get("extra_failed_roots", ())
        try:
            plan = mgr.plan_rollback(extra_failed_roots=extra_failed)
        except (ValueError, KeyError) as exc:
            errors.append(f"PROVENANCE_ROLLBACK_ERROR: {exc}")
            return {"passed": False, "errors": errors, "plan": None}

        claimed = spec.get("claimed") or {}
        if "clean_frontier" in claimed:
            c_cf = set(claimed["clean_frontier"])
            tainted_set = set(plan.tainted_blast_radius)
            leaked = c_cf & tainted_set
            if leaked:
                errors.append(
                    f"TAINTED_NODE_IN_CLEAN_FRONTIER_TRAP: contaminated step(s) {sorted(leaked)} "
                    "survived inside restored clean frontier"
                )
            elif c_cf != set(plan.clean_frontier):
                errors.append(
                    f"CLEAN_FRONTIER_MISMATCH: claimed={sorted(c_cf)} vs exact={list(plan.clean_frontier)}"
                )

        if "fenced_effects" in claimed:
            c_fe = set(claimed["fenced_effects"])
            missing_fences = set(plan.fenced_effects) - c_fe
            if missing_fences:
                errors.append(
                    f"UNFENCED_EXTERNAL_EFFECT_TRAP: tainted non-idempotent effect(s) {sorted(missing_fences)} "
                    "not fenced (ACRFence replay risk)"
                )

        if "keep_all_clean" in claimed:
            c_kc = set(claimed["keep_all_clean"])
            if c_kc & set(plan.tainted_blast_radius):
                errors.append(
                    f"TAINTED_NODE_IN_KEPT_CLEAN_TRAP: {sorted(c_kc & set(plan.tainted_blast_radius))}"
                )

        return {
            "passed": len(errors) == 0,
            "errors": errors,
            "plan": {
                "failed_roots": list(plan.failed_roots),
                "tainted_blast_radius": list(plan.tainted_blast_radius),
                "keep_all_clean": list(plan.keep_all_clean),
                "clean_frontier": list(plan.clean_frontier),
                "fenced_effects": list(plan.fenced_effects),
                "tokens_total": plan.tokens_total,
                "tokens_kept_clean": plan.tokens_kept_clean,
                "tokens_saved_vs_cold_restart": plan.tokens_saved_vs_cold_restart,
                "savings_ratio": plan.savings_ratio,
            },
        }


# =============================================================================
# 4. Unified Wave 55 Guard Entry Point (for gate_verifier.py & unified_engine.py)
# =============================================================================

def run_wave55_fracture_gasdyn_rollback_guard(
    fracture_spec: Optional[Dict[str, Any]] = None,
    lame_spec: Optional[Dict[str, Any]] = None,
    gasdyn_spec: Optional[Dict[str, Any]] = None,
    rollback_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run all active Wave 55 deterministic checks and return standardized guard report."""
    blocking_errors: List[Dict[str, Any]] = []
    details: Dict[str, Any] = {}

    if fracture_spec is not None:
        r_f = FractureAndLameCylinderVerifier.verify_lefm_and_paris(**fracture_spec)
        details["fracture_lefm_paris"] = r_f
        if not r_f["passed"]:
            blocking_errors.append({
                "code": "WAVE55_FRACTURE_LEFM_PARIS_FAIL",
                "details": r_f["errors"],
            })

    if lame_spec is not None:
        r_l = FractureAndLameCylinderVerifier.verify_lame_cylinder(**lame_spec)
        details["lame_cylinder"] = r_l
        if not r_l["passed"]:
            blocking_errors.append({
                "code": "WAVE55_LAME_CYLINDER_FAIL",
                "details": r_l["errors"],
            })

    if gasdyn_spec is not None:
        mode = gasdyn_spec.get("mode", "isentropic")
        params = {k: v for k, v in gasdyn_spec.items() if k != "mode"}
        if mode == "normal_shock":
            r_g = CompressibleGasDynamicsVerifier.verify_normal_shock(**params)
        else:
            r_g = CompressibleGasDynamicsVerifier.verify_isentropic_and_choked(**params)
        details["compressible_gasdyn"] = r_g
        if not r_g["passed"]:
            blocking_errors.append({
                "code": "WAVE55_COMPRESSIBLE_GASDYN_FAIL",
                "details": r_g["errors"],
            })

    if rollback_spec is not None:
        r_rb = ExecutionProvenanceRollbackManager.verify_rollback_spec(rollback_spec)
        details["provenance_rollback"] = r_rb
        if not r_rb["passed"]:
            blocking_errors.append({
                "code": "WAVE55_PROVENANCE_ROLLBACK_FAIL",
                "details": r_rb["errors"],
            })

    return {
        "passed": len(blocking_errors) == 0,
        "blocking_errors": blocking_errors,
        "details": details,
    }


# =============================================================================
# 5. Self-Test Suite (Verified Benchmarks + Sabotage Traps)
# =============================================================================

def _selftest() -> None:
    # --- 1A. LEFM + Paris Benchmark (DSTO-GD-0103 Ex 5.14) ---
    r1 = FractureAndLameCylinderVerifier.verify_lefm_and_paris(
        sigma_max_mpa=200.0,
        sigma_min_mpa=100.0,
        k_ic_mpa_sqrt_m=60.0,
        a_i_m=0.005,
        y_factor=1.0,
        paris_c_m=0.42e-11,
        paris_m=3.0,
        sigma_y_mpa=800.0,
        thickness_b_m=0.020,
        crack_geometry="center_through",
        claimed={
            "a_c_m": 0.028648,
            "delta_k_init_mpa_sqrt_m": 12.5331,
            "n_f_cycles": 704148.8,
            "plane_strain_valid": True,
        },
    )
    assert r1["passed"], f"DSTO-GD-0103 benchmark failed: {r1}"
    assert abs(r1["computed"]["a_c_m"] - 0.02864789) < 1e-5
    assert abs(r1["computed"]["n_f_cycles"] - 704148.8) < 5.0

    # Sabotage 1A-i: mm-vs-m unit trap (31.62x)
    r1_mm = FractureAndLameCylinderVerifier.verify_lefm_and_paris(
        sigma_max_mpa=200.0, sigma_min_mpa=100.0, k_ic_mpa_sqrt_m=60.0, a_i_m=0.005,
        claimed={"delta_k_init_mpa_sqrt_m": 396.33},
    )
    assert not r1_mm["passed"] and any("MM_UNIT_TRAP" in e for e in r1_mm["errors"])

    # Sabotage 1A-ii: 2a-vs-a half-crack trap (1.414x)
    r1_2a = FractureAndLameCylinderVerifier.verify_lefm_and_paris(
        sigma_max_mpa=200.0, sigma_min_mpa=100.0, k_ic_mpa_sqrt_m=60.0, a_i_m=0.005,
        crack_geometry="center_through",
        claimed={"delta_k_init_mpa_sqrt_m": 17.7245},
    )
    assert not r1_2a["passed"] and any("2A_HALF_CRACK_TRAP" in e for e in r1_2a["errors"])

    # Sabotage 1A-iii: Negative Paris cycles sign trap
    r1_neg = FractureAndLameCylinderVerifier.verify_lefm_and_paris(
        sigma_max_mpa=200.0, sigma_min_mpa=100.0, k_ic_mpa_sqrt_m=60.0, a_i_m=0.005,
        paris_c_m=0.42e-11, paris_m=3.0,
        claimed={"n_f_cycles": -704148.8},
    )
    assert not r1_neg["passed"] and any("NEGATIVE_CYCLES_SIGN_TRAP" in e for e in r1_neg["errors"])

    # --- 1B. Thick-Wall Lame Cylinder Benchmark (PE Mechanical Actuator) ---
    r2 = FractureAndLameCylinderVerifier.verify_lame_cylinder(
        r_i=60.0, r_o=90.0, p_i_mpa=80.0, p_o_mpa=0.0, end_condition="closed", s_y_mpa=620.0,
        claimed={
            "sigma_theta_inner_mpa": 208.0,
            "sigma_r_inner_mpa": -80.0,
            "von_mises_inner_mpa": 249.42,
        },
    )
    assert r2["passed"], f"Lame benchmark failed: {r2}"
    assert abs(r2["computed"]["von_mises_inner_mpa"] - 249.4153) < 0.05

    # Sabotage 1B-i: Thin-wall Pr/t substitution on thick cylinder
    r2_thin = FractureAndLameCylinderVerifier.verify_lame_cylinder(
        r_i=60.0, r_o=90.0, p_i_mpa=80.0,
        claimed={"sigma_theta_inner_mpa": 160.0},
    )
    assert not r2_thin["passed"] and any("THIN_WALL_SUBSTITUTION_TRAP" in e for e in r2_thin["errors"])

    # Sabotage 1B-ii: Omitting compressive radial stress -p_i in Von Mises
    r2_norad = FractureAndLameCylinderVerifier.verify_lame_cylinder(
        r_i=60.0, r_o=90.0, p_i_mpa=80.0, end_condition="closed",
        claimed={"von_mises_inner_mpa": 184.52},
    )
    assert not r2_norad["passed"] and any("MISSING_RADIAL_STRESS_TRAP" in e for e in r2_norad["errors"])

    # --- 2A. Compressible Gas Dynamics: Choked Nozzle & Area-Mach Dual-Root ---
    r3 = CompressibleGasDynamicsVerifier.verify_isentropic_and_choked(
        gamma=1.4, r_gas_j_kg_k=287.05, p0_pa=500000.0, t0_k=300.0,
        p_back_pa=200000.0, a_throat_m2=0.001, area_ratio=1.6875, expected_branch="supersonic",
        claimed={"is_choked": True, "m_dot_max_kg_s": 1.166678, "mach_from_area_ratio": 2.0},
    )
    assert r3["passed"], f"Choked nozzle benchmark failed: {r3}"
    assert abs(r3["computed"]["mach_subsonic_root"] - 0.372244) < 1e-4

    # Sabotage 2A-i: Returning subsonic root when supersonic requested
    r3_br = CompressibleGasDynamicsVerifier.verify_isentropic_and_choked(
        area_ratio=1.6875, expected_branch="supersonic",
        claimed={"mach_from_area_ratio": 0.372244},
    )
    assert not r3_br["passed"] and any("WRONG_AREA_MACH_BRANCH_TRAP" in e for e in r3_br["errors"])

    # Sabotage 2A-ii: Incompressible Bernoulli at M > 0.3
    r3_bern = CompressibleGasDynamicsVerifier.verify_isentropic_and_choked(
        mach=0.6, claimed={"used_incompressible_bernoulli": True},
    )
    assert not r3_bern["passed"] and any("INCOMPRESSIBLE_BERNOULLI_TRAP" in e for e in r3_bern["errors"])

    # Sabotage 2A-iii: Celsius instead of Kelvin
    r3_c = CompressibleGasDynamicsVerifier.verify_isentropic_and_choked(
        t0_k=27.0, temperature_unit="C",
    )
    assert not r3_c["passed"] and any("CELSIUS_KELVIN_TRAP" in e for e in r3_c["errors"])

    # --- 2B. Compressible Gas Dynamics: Normal Shock M1 = 2.0 ---
    r4 = CompressibleGasDynamicsVerifier.verify_normal_shock(
        m1=2.0, gamma=1.4, r_gas_j_kg_k=287.05,
        claimed={"m2": 0.577350, "p2_over_p1": 4.5, "p02_over_p01": 0.720874, "delta_s_j_kg_k": 93.9489},
    )
    assert r4["passed"], f"Normal shock benchmark failed: {r4}"

    # Sabotage 2B-i: P02=P01 conservation trap across normal shock
    r4_p0 = CompressibleGasDynamicsVerifier.verify_normal_shock(
        m1=2.0, claimed={"p02_over_p01": 1.0},
    )
    assert not r4_p0["passed"] and any("P0_CONSERVATION_TRAP" in e for e in r4_p0["errors"])

    # Sabotage 2B-ii: 2nd-Law expansion shock M1 < 1
    r4_exp = CompressibleGasDynamicsVerifier.verify_normal_shock(m1=0.7)
    assert not r4_exp["passed"] and any("SECOND_LAW_EXPANSION_TRAP" in e for e in r4_exp["errors"])

    # --- 3. Execution-Trace Provenance DAG & Minimal-Rollback Manager ---
    dag_steps = [
        {"step_id": "s0_spec", "parent_ids": [], "verified_status": "VERIFIED", "token_cost": 1200},
        {"step_id": "s1_clean_branch", "parent_ids": ["s0_spec"], "verified_status": "VERIFIED", "token_cost": 3000},
        {"step_id": "s5_independent_clean", "parent_ids": ["s1_clean_branch"], "verified_status": "VERIFIED", "token_cost": 2500},
        {"step_id": "s2_bad_tool", "parent_ids": ["s0_spec"], "verified_status": "FAILED", "token_cost": 1500, "external_effects": ["tx_uuid_1"]},
        {"step_id": "s3_downstream", "parent_ids": ["s2_bad_tool"], "verified_status": "VERIFIED", "token_cost": 2000},
        {"step_id": "s4_merge", "parent_ids": ["s1_clean_branch", "s3_downstream"], "verified_status": "UNVERIFIED", "token_cost": 800, "external_effects": ["deploy_1"]},
    ]
    r5 = ExecutionProvenanceRollbackManager.verify_rollback_spec({
        "steps": dag_steps,
        "claimed": {
            "clean_frontier": ["s5_independent_clean"],
            "fenced_effects": ["tx_uuid_1", "deploy_1"],
        },
    })
    assert r5["passed"], f"Provenance rollback benchmark failed: {r5}"
    assert r5["plan"]["tainted_blast_radius"] == ["s2_bad_tool", "s3_downstream", "s4_merge"]
    assert r5["plan"]["tokens_saved_vs_cold_restart"] == 6700
    assert abs(r5["plan"]["savings_ratio"] - 0.6091) < 1e-4

    # Sabotage 3-i: Contaminated node left inside clean frontier + unfenced external effect
    r5_bad = ExecutionProvenanceRollbackManager.verify_rollback_spec({
        "steps": dag_steps,
        "claimed": {
            "clean_frontier": ["s5_independent_clean", "s3_downstream"],
            "fenced_effects": ["tx_uuid_1"],
        },
    })
    assert not r5_bad["passed"]
    assert any("TAINTED_NODE_IN_CLEAN_FRONTIER_TRAP" in e for e in r5_bad["errors"])
    assert any("UNFENCED_EXTERNAL_EFFECT_TRAP" in e for e in r5_bad["errors"])

    # Unified guard pass check
    rg = run_wave55_fracture_gasdyn_rollback_guard(
        fracture_spec={
            "sigma_max_mpa": 200.0, "sigma_min_mpa": 100.0, "k_ic_mpa_sqrt_m": 60.0,
            "a_i_m": 0.005, "paris_c_m": 0.42e-11, "paris_m": 3.0,
            "claimed": {"a_c_m": 0.028648, "n_f_cycles": 704148.8},
        },
        lame_spec={
            "r_i": 60.0, "r_o": 90.0, "p_i_mpa": 80.0, "end_condition": "closed",
            "claimed": {"sigma_theta_inner_mpa": 208.0, "von_mises_inner_mpa": 249.42},
        },
        gasdyn_spec={
            "mode": "normal_shock", "m1": 2.0,
            "claimed": {"m2": 0.57735, "p02_over_p01": 0.720874},
        },
        rollback_spec={
            "steps": dag_steps,
            "claimed": {"clean_frontier": ["s5_independent_clean"], "fenced_effects": ["tx_uuid_1", "deploy_1"]},
        },
    )
    assert rg["passed"], f"Unified Wave 55 guard failed: {rg}"
    print("WAVE 55 SELFTEST PASS: LEFM/Paris + Lame Cylinder + Compressible GasDyn + Provenance Rollback (all benchmarks & sabotage traps verified)")


if __name__ == "__main__":
    _selftest()
