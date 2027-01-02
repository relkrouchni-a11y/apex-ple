#!/usr/bin/env python3
"""
APEX-HERMES v10.27 — Wave 41 Module:
  1. Groundwater Well Hydraulics (USGS Thiem, Dupuit-Thiem, Cooper-Jacob/Theis)
     & FHWA HEC-22 (4th Ed. 2024) Urban Gutter Spread / Sag Inlet Verifier
  2. Prestressed & Post-Tensioned Concrete Verifier (ACI 318-19 / 318-25 Ch. 24 & 20)
  3. ExecutionWeightedCandidateSelector & SurgicalRepairDiagnosticFormatter
     (TEX 2610.27290, DiffCodeGen 2605.20473, BoNIPR 2612.17271, Finding-to-Fixing 2610.25826)

Pure Python standard library only. Strict typing. Zero external dependencies.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


# =============================================================================
# 1. GROUNDWATER WELL HYDRAULICS & FHWA HEC-22 URBAN DRAINAGE VERIFIER
# =============================================================================

_EULER_GAMMA: float = 0.5772156649015329
_LN10: float = math.log(10.0)


def theis_well_function(u: float) -> float:
    """Exact Theis well function W(u) = E_1(u) via pure-stdlib series / continued fraction."""
    if not math.isfinite(u) or u <= 0.0:
        raise ValueError(f"Theis parameter u must be finite and > 0, got {u}")
    if u <= 1.0:
        # Rapidly convergent alternating power series: W(u) = -gamma - ln(u) - sum_{n=1}^inf (-u)^n / (n * n!)
        total = -_EULER_GAMMA - math.log(u)
        term = 1.0
        for n in range(1, 80):
            term *= -u / float(n)
            delta = -term / float(n)
            total += delta
            if abs(delta) <= 1e-15 * max(1.0, abs(total)):
                break
        return total
    # Lentz continued fraction for E_1(u) when u > 1.0
    tiny = 1e-30
    b = u + 1.0
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 200):
        a = -float(i * i)
        b += 2.0
        d = a * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + a / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return math.exp(-u) * h


@dataclass(frozen=True)
class GroundwaterAuditResult:
    method: str
    passed: bool
    computed_values: Dict[str, float]
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    traps_detected: List[str] = field(default_factory=list)


class GroundwaterAndHEC22Verifier:
    """Deterministic verifier for USGS well hydraulics & FHWA HEC-22 (4th Ed. 2024) drainage."""

    @staticmethod
    def verify_thiem_confined(
        k_m_per_day: float,
        b_m: float,
        r1_m: float,
        h1_m: float,
        r2_m: float,
        h2_m: float,
        claimed_q_m3_per_day: Optional[float] = None,
        rel_tol: float = 0.01,
    ) -> GroundwaterAuditResult:
        if min(k_m_per_day, b_m, r1_m, r2_m) <= 0.0 or r2_m <= r1_m:
            raise ValueError("Require K, b, r1, r2 > 0 and r2 > r1.")
        t_m2_day = k_m_per_day * b_m
        q_exact = (2.0 * math.pi * t_m2_day * (h2_m - h1_m)) / math.log(r2_m / r1_m)
        q_log10_trap = (2.0 * math.pi * t_m2_day * (h2_m - h1_m)) / math.log10(r2_m / r1_m)
        errors: List[str] = []
        traps: List[str] = []
        if claimed_q_m3_per_day is not None:
            if abs(claimed_q_m3_per_day - q_log10_trap) / max(1e-9, abs(q_log10_trap)) < 0.02:
                traps.append("THIEM_LOG10_INSTEAD_OF_LN_2P3026X_ERROR")
            if abs(claimed_q_m3_per_day - q_exact) / max(1e-9, abs(q_exact)) > rel_tol:
                errors.append(
                    f"Claimed Q={claimed_q_m3_per_day:.4f} differs from exact Thiem Q={q_exact:.4f} m3/d"
                )
        return GroundwaterAuditResult(
            method="thiem_confined",
            passed=len(errors) == 0,
            computed_values={
                "T_m2_per_day": t_m2_day,
                "Q_exact_m3_per_day": q_exact,
                "Q_log10_trap_m3_per_day": q_log10_trap,
            },
            errors=errors,
            traps_detected=traps,
        )

    @staticmethod
    def verify_dupuit_unconfined(
        k_m_per_day: float,
        r1_m: float,
        h1_m: float,
        r2_m: float,
        h2_m: float,
        claimed_q_m3_per_day: Optional[float] = None,
        rel_tol: float = 0.01,
    ) -> GroundwaterAuditResult:
        if min(k_m_per_day, r1_m, r2_m, h1_m, h2_m) <= 0.0 or r2_m <= r1_m:
            raise ValueError("Require K, r1, r2, h1, h2 > 0 and r2 > r1.")
        ln_ratio = math.log(r2_m / r1_m)
        q_exact = math.pi * k_m_per_day * (h2_m * h2_m - h1_m * h1_m) / ln_ratio
        q_linear_h2_trap = 2.0 * math.pi * (k_m_per_day * h2_m) * (h2_m - h1_m) / ln_ratio
        q_linear_h1_trap = 2.0 * math.pi * (k_m_per_day * h1_m) * (h2_m - h1_m) / ln_ratio
        errors: List[str] = []
        traps: List[str] = []
        if claimed_q_m3_per_day is not None:
            if (
                abs(claimed_q_m3_per_day - q_linear_h2_trap) / max(1e-9, abs(q_linear_h2_trap)) < 0.015
                or abs(claimed_q_m3_per_day - q_linear_h1_trap) / max(1e-9, abs(q_linear_h1_trap)) < 0.015
            ):
                traps.append("DUPUIT_LINEAR_CONFINED_HEAD_TRAP")
            if abs(claimed_q_m3_per_day - q_exact) / max(1e-9, abs(q_exact)) > rel_tol:
                errors.append(
                    f"Claimed Q={claimed_q_m3_per_day:.4f} differs from Dupuit-Thiem Q={q_exact:.4f} m3/d"
                )
        return GroundwaterAuditResult(
            method="dupuit_unconfined",
            passed=len(errors) == 0,
            computed_values={
                "Q_exact_m3_per_day": q_exact,
                "Q_linear_h2_trap_m3_per_day": q_linear_h2_trap,
                "Q_linear_h1_trap_m3_per_day": q_linear_h1_trap,
            },
            errors=errors,
            traps_detected=traps,
        )

    @staticmethod
    def verify_cooper_jacob_transient(
        q_m3_per_day: float,
        t_m2_per_day: float,
        storativity: float,
        r_m: float,
        time_days: float,
        u_limit: float = 0.05,
        claimed_s_m: Optional[float] = None,
        used_cooper_jacob: bool = True,
        rel_tol: float = 0.01,
    ) -> GroundwaterAuditResult:
        if min(q_m3_per_day, t_m2_per_day, storativity, r_m, time_days) <= 0.0:
            raise ValueError("All Cooper-Jacob parameters must be > 0.")
        u = (r_m * r_m * storativity) / (4.0 * t_m2_per_day * time_days)
        w_u = theis_well_function(u)
        s_theis = (q_m3_per_day / (4.0 * math.pi * t_m2_per_day)) * w_u
        cj_arg = (2.25 * t_m2_per_day * time_days) / (r_m * r_m * storativity)
        s_cj = (q_m3_per_day / (4.0 * math.pi * t_m2_per_day)) * math.log(cj_arg)
        rel_cj_err = abs(s_cj - s_theis) / max(1e-12, abs(s_theis))
        warnings: List[str] = []
        errors: List[str] = []
        traps: List[str] = []
        if used_cooper_jacob and u > u_limit:
            traps.append("COOPER_JACOB_U_EXCEEDS_VALIDITY_LIMIT")
            errors.append(
                f"Cooper-Jacob invalid at u={u:.4f} > {u_limit:.2f} "
                f"(exact Theis s={s_theis:.4f} m vs CJ s={s_cj:.4f} m, err={rel_cj_err*100:.2f}%)"
            )
        elif u > 0.01:
            warnings.append(f"Cooper-Jacob u={u:.4f} in [0.01, 0.05] (err={rel_cj_err*100:.2f}%).")
        if claimed_s_m is not None:
            if abs(claimed_s_m - s_theis) / max(1e-9, abs(s_theis)) > rel_tol:
                errors.append(
                    f"Claimed drawdown s={claimed_s_m:.4f} m differs from exact Theis s={s_theis:.4f} m"
                )
        return GroundwaterAuditResult(
            method="cooper_jacob_transient",
            passed=len(errors) == 0,
            computed_values={
                "u": u,
                "W_u": w_u,
                "s_theis_m": s_theis,
                "s_cooper_jacob_m": s_cj,
                "cj_relative_error": rel_cj_err,
            },
            warnings=warnings,
            errors=errors,
            traps_detected=traps,
        )

    @staticmethod
    def verify_hec22_gutter_spread(
        q_flow: float,
        manning_n: float,
        cross_slope_sx: float,
        long_slope_sl: float,
        unit_system: str = "US",
        max_allowable_spread: Optional[float] = None,
        claimed_spread: Optional[float] = None,
        rel_tol: float = 0.01,
    ) -> GroundwaterAuditResult:
        """FHWA HEC-22 (4th Ed. 2024): Q = (Ku/n) * Sx^(5/3) * SL^(1/2) * T^(8/3)."""
        if min(q_flow, manning_n, cross_slope_sx, long_slope_sl) <= 0.0:
            raise ValueError("All HEC-22 gutter parameters must be > 0.")
        sys_norm = unit_system.strip().upper()
        if sys_norm not in {"US", "SI"}:
            raise ValueError(f"unit_system must be 'US' or 'SI', got {unit_system!r}")
        ku = 0.56 if sys_norm == "US" else 0.376
        ku_wrong = 0.376 if sys_norm == "US" else 0.56

        def _spread_from_ku(k_val: float) -> float:
            rhs = (q_flow * manning_n) / (k_val * (cross_slope_sx ** (5.0 / 3.0)) * math.sqrt(long_slope_sl))
            return rhs ** (3.0 / 8.0)

        t_exact = _spread_from_ku(ku)
        t_wrong_ku = _spread_from_ku(ku_wrong)
        depth = t_exact * cross_slope_sx
        area = 0.5 * t_exact * depth
        velocity = q_flow / area

        errors: List[str] = []
        traps: List[str] = []
        if claimed_spread is not None:
            if abs(claimed_spread - t_wrong_ku) / max(1e-9, abs(t_wrong_ku)) < 0.02:
                traps.append("HEC22_KU_UNIT_CONSTANT_MISMATCH_48P9PCT")
            if abs(claimed_spread - t_exact) / max(1e-9, abs(t_exact)) > rel_tol:
                errors.append(
                    f"Claimed spread T={claimed_spread:.4f} differs from HEC-22 exact T={t_exact:.4f} ({sys_norm})"
                )
        if max_allowable_spread is not None and t_exact > max_allowable_spread:
            errors.append(
                f"Computed spread T={t_exact:.4f} exceeds max allowable {max_allowable_spread:.4f}"
            )
        return GroundwaterAuditResult(
            method="hec22_gutter_spread",
            passed=len(errors) == 0,
            computed_values={
                "Ku": ku,
                "T_exact": t_exact,
                "T_wrong_Ku_trap": t_wrong_ku,
                "depth_d": depth,
                "velocity_V": velocity,
            },
            errors=errors,
            traps_detected=traps,
        )

    @staticmethod
    def verify_hec22_sag_inlet(
        perimeter_p: float,
        clear_area_ag: float,
        ponding_depth_d: float,
        clogging_factor: float = 0.50,
        unit_system: str = "US",
        inlet_type: str = "grate",
        claimed_capacity_q: Optional[float] = None,
        rel_tol: float = 0.02,
    ) -> GroundwaterAuditResult:
        """FHWA HEC-22 Sag Inlet: Q_i = min(Q_weir, Q_orifice) with clogging factor c."""
        if min(perimeter_p, clear_area_ag, ponding_depth_d) <= 0.0 or not (0.0 <= clogging_factor < 1.0):
            raise ValueError("Invalid sag inlet geometry or clogging factor.")
        sys_norm = unit_system.strip().upper()
        if sys_norm == "US":
            cw = 3.0
            g = 32.2
        elif sys_norm == "SI":
            cw = 1.66 if inlet_type.lower() == "grate" else 1.60
            g = 9.81
        else:
            raise ValueError(f"unit_system must be 'US' or 'SI', got {unit_system!r}")
        co = 0.67

        p_eff = (1.0 - clogging_factor) * perimeter_p
        ag_eff = (1.0 - clogging_factor) * clear_area_ag

        q_weir = cw * p_eff * (ponding_depth_d ** 1.5)
        q_orifice = co * ag_eff * math.sqrt(2.0 * g * ponding_depth_d)
        q_govern = min(q_weir, q_orifice)
        q_unclogged = min(
            cw * perimeter_p * (ponding_depth_d ** 1.5),
            co * clear_area_ag * math.sqrt(2.0 * g * ponding_depth_d),
        )
        d_trans = (co * ag_eff * math.sqrt(2.0 * g)) / (cw * p_eff)

        errors: List[str] = []
        traps: List[str] = []
        if claimed_capacity_q is not None:
            if clogging_factor > 0.0 and abs(claimed_capacity_q - q_unclogged) / max(1e-9, q_unclogged) < 0.02:
                traps.append("HEC22_SAG_INLET_CLOGGING_FACTOR_OMITTED")
            if abs(claimed_capacity_q - q_govern) / max(1e-9, q_govern) > rel_tol:
                errors.append(
                    f"Claimed sag capacity Q={claimed_capacity_q:.4f} differs from governing Q={q_govern:.4f}"
                )
        return GroundwaterAuditResult(
            method="hec22_sag_inlet",
            passed=len(errors) == 0,
            computed_values={
                "Q_weir": q_weir,
                "Q_orifice": q_orifice,
                "Q_governing": q_govern,
                "Q_unclogged": q_unclogged,
                "d_transition": d_trans,
            },
            errors=errors,
            traps_detected=traps,
        )


# =============================================================================
# 2. PRESTRESSED & POST-TENSIONED CONCRETE VERIFIER (ACI 318-19 / 318-25)
# =============================================================================

_SQRT_PSI_PER_MPA: float = math.sqrt(145.03773773)  # 12.04316...


@dataclass(frozen=True)
class PrestressedAuditResult:
    check_name: str
    passed: bool
    service_class: Optional[str]
    computed_values: Dict[str, float]
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    traps_detected: List[str] = field(default_factory=list)


class PrestressedConcreteACI318Verifier:
    """Deterministic ACI 318-19 / 318-25 Ch. 24 & 20 prestressed / PT concrete verifier."""

    @staticmethod
    def sqrt_fc_limit(coeff_psi: float, fc: float, unit_system: str = "US") -> float:
        """Convert ACI 318 psi sqrt(f'c) coefficient accurately to SI MPa when needed."""
        if fc <= 0.0:
            raise ValueError("Concrete strength must be > 0.")
        sys_norm = unit_system.strip().upper()
        if sys_norm == "US":
            return coeff_psi * math.sqrt(fc)
        if sys_norm == "SI":
            return (coeff_psi / _SQRT_PSI_PER_MPA) * math.sqrt(fc)
        raise ValueError(f"unit_system must be 'US' or 'SI', got {unit_system!r}")

    @classmethod
    def verify_transfer_and_service_stresses(
        cls,
        area: float,
        s_top: float,
        s_bot: float,
        eccentricity_e: float,
        p_transfer: float,
        p_effective: float,
        m_sw: float,
        m_sustained: float,
        m_total: float,
        f_ci_prime: float,
        f_c_prime: float,
        *,
        is_end_of_simply_supported: bool = False,
        is_two_way_slab: bool = False,
        unit_system: str = "US",
        claimed_tension_limit: Optional[float] = None,
        claimed_transfer_comp_limit: Optional[float] = None,
    ) -> PrestressedAuditResult:
        """Sign convention: negative = compression, positive = tension."""
        if min(area, s_top, s_bot, f_ci_prime, f_c_prime) <= 0.0:
            raise ValueError("Section properties and concrete strengths must be > 0.")

        # Transfer stresses
        f_top_tr = -p_transfer / area + (p_transfer * eccentricity_e) / s_top - m_sw / s_top
        f_bot_tr = -p_transfer / area - (p_transfer * eccentricity_e) / s_bot + m_sw / s_bot

        # Service sustained & total stresses
        f_top_sus = -p_effective / area + (p_effective * eccentricity_e) / s_top - m_sustained / s_top
        f_bot_sus = -p_effective / area - (p_effective * eccentricity_e) / s_bot + m_sustained / s_bot
        f_top_tot = -p_effective / area + (p_effective * eccentricity_e) / s_top - m_total / s_top
        f_bot_tot = -p_effective / area - (p_effective * eccentricity_e) / s_bot + m_total / s_bot

        # ACI 318 Table 24.5.3.1 & 24.5.3.2 transfer limits
        comp_tr_lim = (0.70 if is_end_of_simply_supported else 0.60) * f_ci_prime
        comp_tr_fc_trap = (0.70 if is_end_of_simply_supported else 0.60) * f_c_prime
        tens_tr_coeff = 6.0 if is_end_of_simply_supported else 3.0
        tens_tr_lim = cls.sqrt_fc_limit(tens_tr_coeff, f_ci_prime, unit_system)

        # ACI 318 Table 24.5.4.1 & §24.5.2.1 service limits
        comp_sus_lim = 0.45 * f_c_prime
        comp_tot_lim = 0.60 * f_c_prime
        class_u_coeff = 6.0 if is_two_way_slab else 7.5
        class_u_lim = cls.sqrt_fc_limit(class_u_coeff, f_c_prime, unit_system)
        class_t_lim = cls.sqrt_fc_limit(12.0, f_c_prime, unit_system)

        max_bot_tens = max(0.0, f_bot_tot)
        if max_bot_tens <= class_u_lim:
            service_class = "Class U"
        elif (not is_two_way_slab) and max_bot_tens <= class_t_lim:
            service_class = "Class T"
        else:
            service_class = "Class C"

        errors: List[str] = []
        warnings: List[str] = []
        traps: List[str] = []

        # Trap checks
        if unit_system.strip().upper() == "SI" and claimed_tension_limit is not None:
            psi_in_mpa_wrong = class_u_coeff * math.sqrt(f_c_prime)
            if abs(claimed_tension_limit - psi_in_mpa_wrong) / max(1e-9, psi_in_mpa_wrong) < 0.05:
                traps.append("ACI318_SQRT_FC_PSI_FORMULA_APPLIED_TO_MPA_12X_ERROR")
                errors.append(
                    f"Claimed SI tension limit {claimed_tension_limit:.2f} MPa applies US psi coeff directly "
                    f"(12.04x error vs exact {class_u_lim:.3f} MPa)"
                )

        if claimed_transfer_comp_limit is not None and abs(f_c_prime - f_ci_prime) > 1e-6:
            if abs(abs(claimed_transfer_comp_limit) - comp_tr_fc_trap) / max(1e-9, comp_tr_fc_trap) < 0.02:
                traps.append("ACI318_TRANSFER_USED_FC_INSTEAD_OF_FCI")
                errors.append(
                    f"Transfer compression limit {abs(claimed_transfer_comp_limit):.1f} uses f'c instead of f'ci "
                    f"(exact limit={comp_tr_lim:.1f})"
                )

        # Code limit checks
        if -min(f_top_tr, f_bot_tr) > comp_tr_lim:
            errors.append(f"Transfer compression {-min(f_top_tr, f_bot_tr):.1f} exceeds {comp_tr_lim:.1f}")
        if max(f_top_tr, f_bot_tr) > tens_tr_lim:
            warnings.append(
                f"Transfer tension {max(f_top_tr, f_bot_tr):.1f} exceeds {tens_tr_lim:.1f} — bonded steel required"
            )
        if -min(f_top_sus, f_bot_sus) > comp_sus_lim:
            errors.append(f"Service sustained compression {-min(f_top_sus, f_bot_sus):.1f} exceeds {comp_sus_lim:.1f}")
        if -min(f_top_tot, f_bot_tot) > comp_tot_lim:
            errors.append(f"Service total compression {-min(f_top_tot, f_bot_tot):.1f} exceeds {comp_tot_lim:.1f}")
        if is_two_way_slab and max_bot_tens > class_u_lim:
            errors.append(f"Two-way PT slab tension {max_bot_tens:.2f} exceeds Class U limit {class_u_lim:.2f}")

        return PrestressedAuditResult(
            check_name="aci318_ch24_stresses",
            passed=len(errors) == 0,
            service_class=service_class,
            computed_values={
                "f_top_transfer": f_top_tr,
                "f_bot_transfer": f_bot_tr,
                "f_top_sustained": f_top_sus,
                "f_bot_sustained": f_bot_sus,
                "f_top_total": f_top_tot,
                "f_bot_total": f_bot_tot,
                "comp_transfer_limit": comp_tr_lim,
                "tens_transfer_limit": tens_tr_lim,
                "comp_sustained_limit": comp_sus_lim,
                "comp_total_limit": comp_tot_lim,
                "class_u_limit": class_u_lim,
                "class_t_limit": class_t_lim,
            },
            warnings=warnings,
            errors=errors,
            traps_detected=traps,
        )

    @staticmethod
    def verify_pt_friction_loss(
        p_jacking: float,
        wobble_k: float,
        length_lpx: float,
        curvature_mu: float,
        angle_alpha: float,
        *,
        angle_unit: str = "rad",
        claimed_p_px: Optional[float] = None,
        rel_tol: float = 0.015,
    ) -> PrestressedAuditResult:
        """PTI / ACI 318: P_px = P_pj * exp(-(K * l_px + mu_p * alpha_px)), alpha_px in radians."""
        if p_jacking <= 0.0 or wobble_k < 0.0 or length_lpx < 0.0 or curvature_mu < 0.0 or angle_alpha < 0.0:
            raise ValueError("Invalid PT friction loss inputs.")
        unit_norm = angle_unit.strip().lower()
        if unit_norm in {"deg", "degree", "degrees"}:
            alpha_rad = math.radians(angle_alpha)
            alpha_deg = angle_alpha
        elif unit_norm in {"rad", "radian", "radians"}:
            alpha_rad = angle_alpha
            alpha_deg = math.degrees(angle_alpha)
        else:
            raise ValueError(f"angle_unit must be 'rad' or 'deg', got {angle_unit!r}")

        exponent_exact = wobble_k * length_lpx + curvature_mu * alpha_rad
        p_exact = p_jacking * math.exp(-exponent_exact)
        p_approx = p_jacking / (1.0 + exponent_exact) if exponent_exact <= 0.30 else float("nan")
        exponent_deg_trap = wobble_k * length_lpx + curvature_mu * alpha_deg
        p_deg_trap = p_jacking * math.exp(-exponent_deg_trap)

        errors: List[str] = []
        traps: List[str] = []
        if claimed_p_px is not None:
            if alpha_deg > 0.5 and abs(claimed_p_px - p_deg_trap) / max(1e-9, p_deg_trap) < 0.03:
                traps.append("PT_FRICTION_DEGREES_INSTEAD_OF_RADIANS_TRAP")
            if abs(claimed_p_px - p_exact) / max(1e-9, p_exact) > rel_tol:
                errors.append(
                    f"Claimed P_px={claimed_p_px:.3f} differs from exact P_px={p_exact:.3f}"
                )
        return PrestressedAuditResult(
            check_name="pt_friction_loss",
            passed=len(errors) == 0,
            service_class=None,
            computed_values={
                "alpha_rad": alpha_rad,
                "exponent_exact": exponent_exact,
                "P_px_exact": p_exact,
                "loss_pct_exact": (1.0 - p_exact / p_jacking) * 100.0,
                "P_px_approx": p_approx,
                "P_px_deg_trap": p_deg_trap,
            },
            errors=errors,
            traps_detected=traps,
        )

    @staticmethod
    def verify_bonded_tendon_fps(
        f_pu: float,
        f_py: float,
        f_c_prime: float,
        b_width: float,
        d_p: float,
        a_ps: float,
        *,
        d_mild: Optional[float] = None,
        a_s: float = 0.0,
        a_s_prime: float = 0.0,
        f_y: float = 60000.0,
        unit_system: str = "US",
        claimed_fps: Optional[float] = None,
        rel_tol: float = 0.01,
    ) -> PrestressedAuditResult:
        """ACI 318 Eq. 20.3.2.3.1 bonded tendon stress f_ps (for f_se >= 0.5 f_pu)."""
        if min(f_pu, f_py, f_c_prime, b_width, d_p, a_ps) <= 0.0:
            raise ValueError("Positive material/section properties required for f_ps.")
        ratio_py = f_py / f_pu
        if ratio_py >= 0.90:
            gamma_p = 0.28
        elif ratio_py >= 0.85:
            gamma_p = 0.40
        else:
            gamma_p = 0.55

        # ACI 318 Table 22.2.2.4.3 beta_1
        if unit_system.strip().upper() == "US":
            if f_c_prime <= 4000.0:
                beta_1 = 0.85
            else:
                beta_1 = max(0.65, 0.85 - 0.05 * (f_c_prime - 4000.0) / 1000.0)
        else:
            if f_c_prime <= 28.0:
                beta_1 = 0.85
            else:
                beta_1 = max(0.65, 0.85 - 0.05 * (f_c_prime - 28.0) / 7.0)

        rho_p = a_ps / (b_width * d_p)
        d_eff = d_mild if (d_mild is not None and d_mild > 0.0) else d_p
        omega = (a_s / (b_width * d_eff)) * (f_y / f_c_prime) if a_s > 0.0 else 0.0
        omega_p = (a_s_prime / (b_width * d_eff)) * (f_y / f_c_prime) if a_s_prime > 0.0 else 0.0

        raw_bracket = rho_p * (f_pu / f_c_prime) + (d_eff / d_p) * (omega - omega_p)
        bracket_used = max(0.17, raw_bracket) if omega_p > 0.0 else raw_bracket
        f_ps = f_pu * (1.0 - (gamma_p / beta_1) * bracket_used)

        errors: List[str] = []
        warnings: List[str] = []
        traps: List[str] = []
        if omega_p > 0.0 and raw_bracket < 0.17:
            warnings.append("Compression-steel floor 0.17 applied per ACI 318 §20.3.2.3.1.")
            traps.append("ACI318_COMPRESSION_STEEL_FLOOR_0P17_TRIGGERED")
        if claimed_fps is not None and abs(claimed_fps - f_ps) / max(1e-9, f_ps) > rel_tol:
            errors.append(f"Claimed f_ps={claimed_fps:.2f} differs from ACI 318 Eq. 20.3.2.3.1 f_ps={f_ps:.2f}")

        return PrestressedAuditResult(
            check_name="aci318_eq_20_3_2_3_1_fps",
            passed=len(errors) == 0,
            service_class=None,
            computed_values={
                "gamma_p": gamma_p,
                "beta_1": beta_1,
                "rho_p": rho_p,
                "omega": omega,
                "omega_prime": omega_p,
                "bracket_term": bracket_used,
                "f_ps": f_ps,
            },
            warnings=warnings,
            errors=errors,
            traps_detected=traps,
        )


# =============================================================================
# 3. EXECUTION-WEIGHTED CANDIDATE SELECTOR & SURGICAL REPAIR DIAGNOSTICS
# =============================================================================

@dataclass(frozen=True)
class CandidateRun:
    candidate_id: str
    hard_gates_passed: int
    numeric_invariant_score: float
    error_count: int
    warning_count: int
    token_cost: int
    total_hard_gates: Optional[int] = None
    diff_agreement_count: int = 0
    payload_fingerprint: str = ""

    @property
    def all_hard_gates_passed(self) -> bool:
        return (
            self.total_hard_gates is not None
            and self.total_hard_gates > 0
            and self.hard_gates_passed >= self.total_hard_gates
        )


class ExecutionWeightedCandidateSelector:
    """Deterministic ranker for N single-model candidate trajectories (TEX / DiffCodeGen / BoNIPR)."""

    def __init__(
        self,
        *,
        require_all_hard_gates: bool = False,
        score_decimals: int = 9,
    ) -> None:
        self.require_all_hard_gates = require_all_hard_gates
        self.score_decimals = score_decimals

    def _safe_score(self, value: float) -> float:
        if value is None or not math.isfinite(value):
            return float("-inf")
        return round(float(value), self.score_decimals)

    def rank_key(self, c: CandidateRun) -> Tuple[Any, ...]:
        all_ok = int(c.all_hard_gates_passed) if self.require_all_hard_gates else 0
        digest = hashlib.sha256((c.payload_fingerprint or c.candidate_id).encode("utf-8")).digest()
        inverted_digest = bytes(255 - b for b in digest)
        return (
            all_ok,
            int(c.hard_gates_passed),
            self._safe_score(c.numeric_invariant_score),
            -int(c.error_count),
            -int(c.warning_count),
            -int(c.token_cost),
            int(c.diff_agreement_count),
            inverted_digest,
        )

    def rank(self, candidates: Iterable[CandidateRun]) -> List[CandidateRun]:
        pool = list(candidates)
        if not pool:
            raise ValueError("Cannot rank an empty candidate sequence.")
        return sorted(pool, key=self.rank_key, reverse=True)

    def select_best(self, candidates: Sequence[CandidateRun]) -> CandidateRun:
        return self.rank(candidates)[0]

    @staticmethod
    def compute_cross_execution_votes(matrix: Sequence[Sequence[int]]) -> List[int]:
        """TEX (arXiv:2610.27290) cross-execution column pass counts across K candidates."""
        if not matrix:
            return []
        k = len(matrix[0])
        return [sum(1 for row in matrix if int(row[j]) != 0) for j in range(k)]


@dataclass(frozen=True)
class SurgicalFailureDiagnostic:
    symbol: str
    invariant_name: str
    expected_value: str
    observed_value: str
    root_cause_brief: str
    action_directive: str

    def to_minimal_prompt_block(self) -> str:
        """Minimal localized diagnostic (Finding-to-Fixing 2610.25826 / BoNIPR 2612.17271)."""
        return (
            f"[SURGICAL_REPAIR] symbol={self.symbol} | invariant={self.invariant_name} | "
            f"expected={self.expected_value} | observed={self.observed_value} | "
            f"cause={self.root_cause_brief} | fix={self.action_directive}"
        )


def run_wave41_selftest() -> Dict[str, Any]:
    """Full benchmark + sabotage selftest for Wave 41 (v10.27)."""
    gw = GroundwaterAndHEC22Verifier()
    pc = PrestressedConcreteACI318Verifier()
    sel = ExecutionWeightedCandidateSelector(require_all_hard_gates=True)

    # 1. Groundwater benchmarks + sabotages
    thiem_ok = gw.verify_thiem_confined(15.0, 20.0, 10.0, 28.0, 50.0, 29.5, claimed_q_m3_per_day=1756.7831)
    assert thiem_ok.passed and abs(thiem_ok.computed_values["Q_exact_m3_per_day"] - 1756.7831) < 1e-3

    thiem_sab = gw.verify_thiem_confined(15.0, 20.0, 10.0, 28.0, 50.0, 29.5, claimed_q_m3_per_day=4045.1427)
    assert (not thiem_sab.passed) and ("THIEM_LOG10_INSTEAD_OF_LN_2P3026X_ERROR" in thiem_sab.traps_detected)

    dup_ok = gw.verify_dupuit_unconfined(12.0, 15.0, 18.0, 60.0, 22.0, claimed_q_m3_per_day=4351.0657)
    assert dup_ok.passed and abs(dup_ok.computed_values["Q_exact_m3_per_day"] - 4351.0657) < 1e-3

    dup_sab = gw.verify_dupuit_unconfined(12.0, 15.0, 18.0, 60.0, 22.0, claimed_q_m3_per_day=4786.1723)
    assert (not dup_sab.passed) and ("DUPUIT_LINEAR_CONFINED_HEAD_TRAP" in dup_sab.traps_detected)

    cj_ok = gw.verify_cooper_jacob_transient(1000.0, 250.0, 2e-4, 30.0, 0.5, claimed_s_m=2.3404)
    assert cj_ok.passed and abs(cj_ok.computed_values["s_theis_m"] - 2.340390) < 1e-4

    cj_sab = gw.verify_cooper_jacob_transient(1000.0, 250.0, 0.05, 50.0, 0.125, used_cooper_jacob=True)
    assert (not cj_sab.passed) and ("COOPER_JACOB_U_EXCEEDS_VALIDITY_LIMIT" in cj_sab.traps_detected)

    hec_us = gw.verify_hec22_gutter_spread(1.80, 0.016, 0.02, 0.01, "US", max_allowable_spread=10.0, claimed_spread=8.9858)
    assert hec_us.passed and abs(hec_us.computed_values["T_exact"] - 8.9858) < 1e-3

    hec_si_sab = gw.verify_hec22_gutter_spread(0.05097, 0.016, 0.02, 0.01, "SI", claimed_spread=2.3608)
    assert (not hec_si_sab.passed) and ("HEC22_KU_UNIT_CONSTANT_MISMATCH_48P9PCT" in hec_si_sab.traps_detected)

    sag_ok = gw.verify_hec22_sag_inlet(7.0, 3.0, 0.40, clogging_factor=0.50, unit_system="US", claimed_capacity_q=2.6563)
    assert sag_ok.passed and abs(sag_ok.computed_values["d_transition"] - 0.7681) < 1e-3

    # 2. Prestressed concrete ACI 318 benchmarks + sabotages
    pc_ok = pc.verify_transfer_and_service_stresses(
        area=288.0, s_top=1152.0, s_bot=1152.0, eccentricity_e=8.0,
        p_transfer=220000.0, p_effective=185000.0,
        m_sw=720000.0, m_sustained=1200000.0, m_total=2280000.0,
        f_ci_prime=4500.0, f_c_prime=6000.0, unit_system="US",
    )
    assert pc_ok.passed and pc_ok.service_class == "Class U"
    assert abs(pc_ok.computed_values["f_top_transfer"] - 138.8889) < 0.05
    assert abs(pc_ok.computed_values["f_bot_transfer"] - (-1666.6667)) < 0.05

    pc_si_sab = pc.verify_transfer_and_service_stresses(
        area=185806.0, s_top=18.88e6, s_bot=18.88e6, eccentricity_e=203.2,
        p_transfer=978600.0, p_effective=822900.0,
        m_sw=81.35e6, m_sustained=135.58e6, m_total=257.6e6,
        f_ci_prime=31.0, f_c_prime=41.4, unit_system="SI",
        claimed_tension_limit=7.5 * math.sqrt(41.4),  # 12x psi-in-MPa trap
    )
    assert (not pc_si_sab.passed) and ("ACI318_SQRT_FC_PSI_FORMULA_APPLIED_TO_MPA_12X_ERROR" in pc_si_sab.traps_detected)

    pt_ok = pc.verify_pt_friction_loss(33.0, 0.0010, 60.0, 0.07, 8.5, angle_unit="deg", claimed_p_px=30.757)
    assert pt_ok.passed and abs(pt_ok.computed_values["P_px_exact"] - 30.757) < 0.02

    pt_sab = pc.verify_pt_friction_loss(33.0, 0.0010, 60.0, 0.07, 8.5, angle_unit="deg", claimed_p_px=17.142)
    assert (not pt_sab.passed) and ("PT_FRICTION_DEGREES_INSTEAD_OF_RADIANS_TRAP" in pt_sab.traps_detected)

    fps_ok = pc.verify_bonded_tendon_fps(270000.0, 243000.0, 6000.0, 12.0, 20.0, 1.53, claimed_fps=241083.0)
    assert fps_ok.passed and abs(fps_ok.computed_values["f_ps"] - 241083.0) < 5.0

    # 3. ExecutionWeightedCandidateSelector + SurgicalFailureDiagnostic
    candidates = [
        CandidateRun("c_gate3", 3, 0.99, 0, 0, 4000, total_hard_gates=4, payload_fingerprint="g3"),
        CandidateRun("c_nan", 4, float("nan"), 0, 0, 4000, total_hard_gates=4, payload_fingerprint="nan"),
        CandidateRun("c_err", 4, 0.95, 1, 0, 3000, total_hard_gates=4, payload_fingerprint="err"),
        CandidateRun("c_costly", 4, 0.95, 0, 0, 9000, total_hard_gates=4, payload_fingerprint="costly"),
        CandidateRun("c_cheap", 4, 0.95, 0, 0, 5000, total_hard_gates=4, payload_fingerprint="cheap"),
        CandidateRun("c_warn", 4, 0.95, 0, 1, 2000, total_hard_gates=4, payload_fingerprint="warn"),
    ]
    ranked = sel.rank(candidates)
    ranked_rev = sel.rank(list(reversed(candidates)))
    assert [c.candidate_id for c in ranked] == [c.candidate_id for c in ranked_rev]
    assert ranked[0].candidate_id == "c_cheap"
    assert sel.compute_cross_execution_votes([[1, 1, 0], [1, 1, 1], [1, 0, 1]]) == [3, 2, 2]

    diag = SurgicalFailureDiagnostic(
        symbol="verify_pt_friction_loss",
        invariant_name="alpha_px_units_rad",
        expected_value="30.757 kips (0.1484 rad)",
        observed_value="17.142 kips (8.5 deg un-converted)",
        root_cause_brief="angle_alpha passed in degrees directly into exp(-(K*l + mu*alpha))",
        action_directive="Convert angle_alpha via math.radians(alpha_deg) before exponentiation.",
    ).to_minimal_prompt_block()
    assert "[SURGICAL_REPAIR]" in diag and "math.radians" in diag

    sabotage_caught = sum(
        1 for r in (thiem_sab, dup_sab, cj_sab, hec_si_sab, pc_si_sab, pt_sab) if not r.passed
    )
    return {
        "module": "wave41_groundwater_prestressed_selector_v10_27",
        "status": "PASS",
        "benchmarks_passed": 8,
        "sabotage_caught": sabotage_caught,
        "selector_winner": ranked[0].candidate_id,
    }


if __name__ == "__main__":
    import json
    print(json.dumps(run_wave41_selftest(), indent=2))
