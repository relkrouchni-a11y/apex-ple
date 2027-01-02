"""APEX-HERMES v10.29 — Wave 43 Deterministic Engineering & Harness Verifiers.

Covers three high-leverage physical-engineering & harness verification axes:
1. Protective Relaying & CT Saturation (`ProtectiveRelayAndCTVerifier`):
   - IEEE Std C37.112-2018 inverse-time overcurrent curves (MI, VI, EI) with +B constant.
   - IEC 60255-151:2009 inverse-time overcurrent curves (SI, VI, EI, LTI).
   - Radial Coordination Time Interval (CTI, IEEE Std 242) across fault-current sweeps.
   - IEEE Std C37.110 CT steady-state & transient saturation with (1 + X/R) / (1 - Kr).
   - Catches silent LLM traps: dropped +B (-71.3% on VI @ M=10), omitted (1 + X/R)
     (5x-26x underprediction), TD/7 confusion, and missing /CTR division.
2. Industrial Cooling Towers Thermal & Water Balance (`CoolingTowerThermalAndWaterVerifier`):
   - Range R, Approach A > 0, thermal effectiveness eps = R / (R + A).
   - Heat rejection Q = 500 * GPM * R_F and 1 CT ton = 15,000 Btu/h (vs 12,000 RT trap).
   - Exact water balance: E, Drift D, Blowdown B = E/(CoC - 1) - D, Makeup M = E*CoC/(CoC - 1).
   - 4-point Chebyshev Merkel number KaV/L (0.1, 0.4, 0.6, 0.9 of Range) in IP or SI.
   - Catches silent LLM traps: 12,000 vs 15,000 Btu/h/ton (-20%), B = E/CoC instead of
     E/(CoC - 1), swapping R and A in effectiveness, and IP k_E=0.00085 applied to degC (-44.4%).
3. Metamorphic Physics Invariance & Scaling-Law Checker (`MetamorphicPhysicsInvariantChecker`):
   - Homogeneous power-law scaling: f(lambda^a * x) / f(x) ~= lambda^k.
   - Strict / non-strict monotonicity over sorted physical inputs.
   - Symmetry / argument-permutation invariance.
   - Coherent SI <-> USCS unit-conversion equivariance (catching hard-coded constants).

Pure Python standard library only. Zero external dependencies.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple


# =============================================================================
# 1. PROTECTIVE RELAYING (IEEE C37.112-2018 / IEC 60255-151) & CT SATURATION
# =============================================================================

@dataclass(frozen=True)
class IEEE_C37112_Curve:
    name: str
    A: float
    B: float
    p: float
    tr: float


@dataclass(frozen=True)
class IEC_60255_Curve:
    name: str
    k: float
    alpha: float


IEEE_C37112_CURVES: Dict[str, IEEE_C37112_Curve] = {
    "MI": IEEE_C37112_Curve("Moderately Inverse", 0.0515, 0.1140, 0.0200, 4.85),
    "VI": IEEE_C37112_Curve("Very Inverse", 19.61, 0.4910, 2.0000, 21.6),
    "EI": IEEE_C37112_Curve("Extremely Inverse", 28.2, 0.1217, 2.0000, 29.1),
}

IEC_60255_CURVES: Dict[str, IEC_60255_Curve] = {
    "SI": IEC_60255_Curve("Standard Inverse", 0.14, 0.02),
    "VI": IEC_60255_Curve("Very Inverse", 13.5, 1.0),
    "EI": IEC_60255_Curve("Extremely Inverse", 80.0, 2.0),
    "LTI": IEC_60255_Curve("Long-Time Inverse", 120.0, 1.0),
}


@dataclass
class RelayCTAuditResult:
    passed: bool
    metrics: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class ProtectiveRelayAndCTVerifier:
    """Deterministic verifier for IEEE C37.112-2018, IEC 60255-151, CTI, and IEEE C37.110 CT saturation."""

    @staticmethod
    def ieee_trip_time(
        curve_code: str,
        multiple_m: float,
        time_dial: float,
        *,
        include_b: bool = True,
    ) -> float:
        code = curve_code.upper().strip()
        if code not in IEEE_C37112_CURVES:
            raise ValueError(f"Unknown IEEE C37.112 curve: {curve_code!r}")
        if multiple_m <= 1.0:
            raise ValueError(f"Pickup multiple M must be > 1.0, got {multiple_m}")
        if time_dial <= 0.0:
            raise ValueError(f"Time dial TD must be > 0.0, got {time_dial}")
        c = IEEE_C37112_CURVES[code]
        b_term = c.B if include_b else 0.0
        return time_dial * (c.A / (multiple_m ** c.p - 1.0) + b_term)

    @staticmethod
    def iec_trip_time(curve_code: str, multiple_m: float, tms: float) -> float:
        code = curve_code.upper().strip()
        if code not in IEC_60255_CURVES:
            raise ValueError(f"Unknown IEC 60255-151 curve: {curve_code!r}")
        if multiple_m <= 1.0:
            raise ValueError(f"Pickup multiple M must be > 1.0, got {multiple_m}")
        if tms <= 0.0:
            raise ValueError(f"TMS must be > 0.0, got {tms}")
        c = IEC_60255_CURVES[code]
        return tms * (c.k / (multiple_m ** c.alpha - 1.0))

    @classmethod
    def audit_relay_coordination(
        cls,
        *,
        standard: str,
        curve_code: str,
        primary_ctr: float,
        primary_pickup_sec_a: float,
        primary_td: float,
        backup_ctr: float,
        backup_pickup_sec_a: float,
        backup_td: float,
        fault_currents_pri_a: Sequence[float],
        min_cti_s: float = 0.30,
        claimed_primary_t_s: Optional[float] = None,
        claimed_backup_t_s: Optional[float] = None,
        claimed_cti_s: Optional[float] = None,
        rtol: float = 0.02,
    ) -> RelayCTAuditResult:
        """Audit primary-backup radial overcurrent relay coordination across fault currents."""
        errors: List[str] = []
        warnings: List[str] = []
        std = standard.upper().strip()
        if std not in ("IEEE", "IEC"):
            return RelayCTAuditResult(passed=False, errors=[f"Unsupported standard: {standard!r}"])
        if primary_ctr <= 0 or backup_ctr <= 0 or primary_pickup_sec_a <= 0 or backup_pickup_sec_a <= 0:
            return RelayCTAuditResult(passed=False, errors=["CTR and secondary pickup currents must be positive."])
        if not fault_currents_pri_a:
            return RelayCTAuditResult(passed=False, errors=["fault_currents_pri_a must be non-empty."])

        i_pu_1_pri = primary_ctr * primary_pickup_sec_a
        i_pu_2_pri = backup_ctr * backup_pickup_sec_a

        sweep_rows: List[Dict[str, float]] = []
        min_observed_cti = float("inf")

        for i_fault in fault_currents_pri_a:
            m1 = i_fault / i_pu_1_pri
            m2 = i_fault / i_pu_2_pri
            if m1 <= 1.0 or m2 <= 1.0:
                errors.append(
                    f"Fault current {i_fault:.1f} A fails pickup (M1={m1:.3f}, M2={m2:.3f}; both must be > 1.0)."
                )
                continue
            if std == "IEEE":
                t1 = cls.ieee_trip_time(curve_code, m1, primary_td)
                t2 = cls.ieee_trip_time(curve_code, m2, backup_td)
            else:
                t1 = cls.iec_trip_time(curve_code, m1, primary_td)
                t2 = cls.iec_trip_time(curve_code, m2, backup_td)
            cti = t2 - t1
            min_observed_cti = min(min_observed_cti, cti)
            sweep_rows.append({"I_fault_A": i_fault, "M1": m1, "M2": m2, "t1_s": t1, "t2_s": t2, "cti_s": cti})
            if cti < min_cti_s - 1e-9:
                errors.append(
                    f"CTI_VIOLATION at I_f={i_fault:.1f} A: CTI={cti:.4f} s < min_cti={min_cti_s:.4f} s "
                    f"(t1={t1:.4f} s, t2={t2:.4f} s)."
                )

        # Evaluate claims against the highest fault current (last/max point)
        if sweep_rows:
            ref = max(sweep_rows, key=lambda r: r["I_fault_A"])
            if claimed_primary_t_s is not None:
                rel = abs(claimed_primary_t_s - ref["t1_s"]) / max(abs(ref["t1_s"]), 1e-9)
                if rel > rtol:
                    diag = ""
                    if std == "IEEE":
                        t1_no_b = cls.ieee_trip_time(curve_code, ref["M1"], primary_td, include_b=False)
                        if abs(claimed_primary_t_s - t1_no_b) / max(abs(t1_no_b), 1e-9) <= 0.03:
                            diag = " [TRAP: dropped +B constant in IEEE C37.112!]"
                        elif abs(claimed_primary_t_s - ref["t1_s"] / 7.0) / max(abs(ref["t1_s"] / 7.0), 1e-9) <= 0.03:
                            diag = " [TRAP: spurious TD/7 division!]"
                    errors.append(
                        f"PRIMARY_TRIP_TIME_MISMATCH: claimed={claimed_primary_t_s:.4f} s vs "
                        f"verified={ref['t1_s']:.4f} s (rel_err={rel*100:.2f}%){diag}"
                    )
            if claimed_backup_t_s is not None:
                rel = abs(claimed_backup_t_s - ref["t2_s"]) / max(abs(ref["t2_s"]), 1e-9)
                if rel > rtol:
                    diag = ""
                    if std == "IEEE":
                        t2_no_b = cls.ieee_trip_time(curve_code, ref["M2"], backup_td, include_b=False)
                        if abs(claimed_backup_t_s - t2_no_b) / max(abs(t2_no_b), 1e-9) <= 0.03:
                            diag = " [TRAP: dropped +B constant in IEEE C37.112!]"
                    errors.append(
                        f"BACKUP_TRIP_TIME_MISMATCH: claimed={claimed_backup_t_s:.4f} s vs "
                        f"verified={ref['t2_s']:.4f} s (rel_err={rel*100:.2f}%){diag}"
                    )
            if claimed_cti_s is not None:
                rel = abs(claimed_cti_s - ref["cti_s"]) / max(abs(ref["cti_s"]), 1e-9)
                if rel > rtol:
                    errors.append(
                        f"CTI_MISMATCH: claimed={claimed_cti_s:.4f} s vs verified={ref['cti_s']:.4f} s "
                        f"(rel_err={rel*100:.2f}%)."
                    )

        return RelayCTAuditResult(
            passed=len(errors) == 0,
            metrics={
                "standard": std,
                "curve": curve_code.upper(),
                "I_pu_1_pri_A": i_pu_1_pri,
                "I_pu_2_pri_A": i_pu_2_pri,
                "min_cti_s": min_observed_cti if sweep_rows else None,
                "sweep": sweep_rows,
            },
            errors=errors,
            warnings=warnings,
        )

    @classmethod
    def audit_ct_saturation(
        cls,
        *,
        i_fault_sym_pri_a: float,
        ctr: float,
        r_ct_ohm: float,
        z_burden_ohm: float,
        x_over_r: float,
        remanence_kr: float = 0.0,
        ct_class_v: Optional[float] = None,
        claimed_vk_required_v: Optional[float] = None,
        rtol: float = 0.02,
    ) -> RelayCTAuditResult:
        """Audit IEEE Std C37.110 steady-state & transient CT knee-point voltage requirement."""
        errors: List[str] = []
        warnings: List[str] = []
        if ctr <= 0 or i_fault_sym_pri_a <= 0:
            return RelayCTAuditResult(passed=False, errors=["CTR and fault current must be positive."])
        if not (0.0 <= remanence_kr < 1.0):
            return RelayCTAuditResult(passed=False, errors=[f"Remanence factor Kr must be in [0, 1), got {remanence_kr}."])
        if x_over_r < 0.0:
            return RelayCTAuditResult(passed=False, errors=[f"X/R ratio must be >= 0, got {x_over_r}."])

        i_sec = i_fault_sym_pri_a / ctr
        v_steady = i_sec * (r_ct_ohm + z_burden_ohm)
        v_transient_no_kr = v_steady * (1.0 + x_over_r)
        v_transient_req = v_transient_no_kr / (1.0 - remanence_kr)

        # IEEE C-class internal secondary excitation voltage capability is ~1.05 * C-rating (e.g., C800 -> 840 V)
        ct_internal_v = ct_class_v * 1.05 if ct_class_v is not None else None
        if ct_internal_v is not None and v_transient_req > ct_internal_v:
            errors.append(
                f"CT_TRANSIENT_SATURATION_FAIL: required Vk={v_transient_req:.2f} V exceeds "
                f"C{int(ct_class_v)} internal capability ({ct_internal_v:.2f} V) "
                f"[Vs={v_steady:.2f} V, 1+X/R={1.0+x_over_r:.2f}, Kr={remanence_kr:.2f}]."
            )

        if claimed_vk_required_v is not None:
            rel = abs(claimed_vk_required_v - v_transient_req) / max(abs(v_transient_req), 1e-9)
            if rel > rtol:
                diag = ""
                if abs(claimed_vk_required_v - v_steady) / max(abs(v_steady), 1e-9) <= 0.03:
                    diag = " [TRAP: omitted (1 + X/R) DC-offset transient factor!]"
                elif remanence_kr > 0 and abs(claimed_vk_required_v - v_transient_no_kr) / max(abs(v_transient_no_kr), 1e-9) <= 0.03:
                    diag = " [TRAP: omitted 1/(1 - Kr) remanence factor!]"
                elif abs(claimed_vk_required_v - v_transient_req * ctr) / max(abs(v_transient_req * ctr), 1e-9) <= 0.03:
                    diag = " [TRAP: forgot to divide primary fault current by CTR!]"
                errors.append(
                    f"CT_VK_MISMATCH: claimed={claimed_vk_required_v:.2f} V vs "
                    f"verified={v_transient_req:.2f} V (rel_err={rel*100:.2f}%){diag}"
                )

        return RelayCTAuditResult(
            passed=len(errors) == 0,
            metrics={
                "I_sec_fault_A": i_sec,
                "V_steady_V": v_steady,
                "V_transient_no_Kr_V": v_transient_no_kr,
                "V_transient_req_V": v_transient_req,
                "CT_internal_capability_V": ct_internal_v,
            },
            errors=errors,
            warnings=warnings,
        )


# =============================================================================
# 2. INDUSTRIAL COOLING TOWERS THERMAL, WATER BALANCE & MERKEL NUMBER
# =============================================================================

@dataclass
class CoolingTowerAuditResult:
    passed: bool
    metrics: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class CoolingTowerThermalAndWaterVerifier:
    """Deterministic verifier for CTI ATC-105 / EPA WaterSense / DOE FEMP cooling tower calculations."""

    # 4-point Chebyshev integration nodes per CTI ATC-105
    CHEBYSHEV_NODES: Tuple[float, ...] = (0.1, 0.4, 0.6, 0.9)

    @staticmethod
    def _sat_pressure_kpa(t_c: float) -> float:
        """Buck / Tetens-grade saturation vapor pressure of water (kPa) for T in [0, 80] degC."""
        return 0.61121 * math.exp((18.678 - t_c / 234.5) * (t_c / (257.14 + t_c)))

    @classmethod
    def sat_air_enthalpy_kj_kg(cls, t_c: float, p_atm_kpa: float = 101.325) -> float:
        """Saturated moist-air enthalpy h_sat(T) in kJ/kg dry air (ASHRAE Fundamentals)."""
        p_ws = cls._sat_pressure_kpa(t_c)
        w_s = 0.621945 * p_ws / max(p_atm_kpa - p_ws, 1e-6)
        return 1.006 * t_c + w_s * (2501.0 + 1.86 * t_c)

    @classmethod
    def sat_air_enthalpy_btu_lb(cls, t_f: float, p_atm_psia: float = 14.696) -> float:
        """Saturated moist-air enthalpy h_sat(T) in Btu/lb dry air."""
        t_c = (t_f - 32.0) * 5.0 / 9.0
        p_kpa = p_atm_psia * 6.894757293168
        h_kj_kg = cls.sat_air_enthalpy_kj_kg(t_c, p_atm_kpa=p_kpa)
        # Convert kJ/kg (0 C datum) to Btu/lb (0 F datum: +7.686 Btu/lb offset)
        return h_kj_kg * 0.429922614 + 7.686

    @classmethod
    def merkel_chebyshev_4pt(
        cls,
        *,
        t_hw: float,
        t_cw: float,
        t_wb: float,
        l_over_g: float,
        unit_system: str = "IP",
        p_atm: Optional[float] = None,
    ) -> float:
        """4-point Chebyshev numerical integration of the Merkel number Me = KaV/L."""
        us = unit_system.upper().strip()
        if us not in ("IP", "SI"):
            raise ValueError(f"unit_system must be 'IP' or 'SI', got {unit_system!r}")
        if t_hw <= t_cw:
            raise ValueError(f"Hot water T_hw ({t_hw}) must exceed cold water T_cw ({t_cw}).")
        if t_cw <= t_wb:
            raise ValueError(f"Cold water T_cw ({t_cw}) must exceed wet-bulb T_wb ({t_wb}).")
        if l_over_g <= 0:
            raise ValueError(f"L/G ratio must be > 0, got {l_over_g}.")

        r_val = t_hw - t_cw
        if us == "IP":
            cp_w = 1.0  # Btu/(lb*F)
            p = 14.696 if p_atm is None else p_atm
            h_air_in = cls.sat_air_enthalpy_btu_lb(t_wb, p_atm_psia=p)
            h_sat_fn = lambda t: cls.sat_air_enthalpy_btu_lb(t, p_atm_psia=p)
        else:
            cp_w = 4.186  # kJ/(kg*K)
            p = 101.325 if p_atm is None else p_atm
            h_air_in = cls.sat_air_enthalpy_kj_kg(t_wb, p_atm_kpa=p)
            h_sat_fn = lambda t: cls.sat_air_enthalpy_kj_kg(t, p_atm_kpa=p)

        inv_sum = 0.0
        for frac in cls.CHEBYSHEV_NODES:
            t_i = t_cw + frac * r_val
            h_w_i = h_sat_fn(t_i)
            h_a_i = h_air_in + l_over_g * cp_w * (t_i - t_cw)
            dh = h_w_i - h_a_i
            if dh <= 0.0:
                raise ValueError(
                    f"Merkel pinch violation at node {frac}: h_w({t_i:.2f})={h_w_i:.3f} <= h_a={h_a_i:.3f} "
                    "(thermodynamically infeasible L/G)."
                )
            inv_sum += 1.0 / dh

        return (cp_w * r_val / 4.0) * inv_sum

    @classmethod
    def audit_cooling_tower(
        cls,
        *,
        flow_rate: float,
        t_hw: float,
        t_cw: float,
        t_wb: float,
        coc: float,
        drift_fraction: float = 0.00005,
        unit_system: str = "IP",
        l_over_g: Optional[float] = None,
        evap_factor_ip: float = 0.00085,
        claimed_ct_tons: Optional[float] = None,
        claimed_effectiveness: Optional[float] = None,
        claimed_evap: Optional[float] = None,
        claimed_blowdown: Optional[float] = None,
        claimed_makeup: Optional[float] = None,
        claimed_merkel: Optional[float] = None,
        rtol: float = 0.02,
    ) -> CoolingTowerAuditResult:
        """Audit cooling tower thermal metrics, water balance, and optional Merkel number."""
        errors: List[str] = []
        warnings: List[str] = []
        us = unit_system.upper().strip()
        if us not in ("IP", "SI"):
            return CoolingTowerAuditResult(passed=False, errors=[f"Unsupported unit_system: {unit_system!r}"])
        if flow_rate <= 0:
            return CoolingTowerAuditResult(passed=False, errors=["flow_rate must be > 0."])
        if coc <= 1.0:
            return CoolingTowerAuditResult(passed=False, errors=[f"Cycles of Concentration (CoC) must be > 1.0, got {coc}."])

        r_val = t_hw - t_cw
        a_val = t_cw - t_wb
        if r_val <= 0:
            errors.append(f"THERMAL_RANGE_INVALID: Range R = T_hw - T_cw = {r_val:.3f} <= 0.")
        if a_val <= 0:
            errors.append(
                f"THERMAL_APPROACH_VIOLATION: Approach A = T_cw - T_wb = {a_val:.3f} <= 0 "
                "(cold water cannot cool below wet-bulb temperature)."
            )
        if errors:
            return CoolingTowerAuditResult(passed=False, errors=errors)

        effectiveness = r_val / (r_val + a_val)

        if us == "IP":
            # flow_rate in GPM, temps in degF
            q_btuh = 500.0 * flow_rate * r_val
            ct_tons = q_btuh / 15000.0
            rt_tons_trap = q_btuh / 12000.0
            k_evap = evap_factor_ip  # 0.00085 per degF
        else:
            # flow_rate in m3/h (or L/s), temps in degC -> k_evap = 1.8 * evap_factor_ip = 0.00153 per degC
            q_btuh = None
            ct_tons = None
            rt_tons_trap = None
            k_evap = evap_factor_ip * 1.8

        evap = k_evap * flow_rate * r_val
        drift = drift_fraction * flow_rate
        blowdown = evap / (coc - 1.0) - drift
        if blowdown < 0.0:
            warnings.append(
                f"Negative exact blowdown ({blowdown:.4f}): drift alone limits CoC below {coc:.2f}; clamping B=0."
            )
            blowdown = 0.0
        makeup = evap + blowdown + drift

        merkel_val: Optional[float] = None
        if l_over_g is not None:
            try:
                merkel_val = cls.merkel_chebyshev_4pt(
                    t_hw=t_hw, t_cw=t_cw, t_wb=t_wb, l_over_g=l_over_g, unit_system=us
                )
            except ValueError as exc:
                errors.append(f"MERKEL_INFEASIBLE: {exc}")

        if claimed_ct_tons is not None and ct_tons is not None:
            rel = abs(claimed_ct_tons - ct_tons) / max(abs(ct_tons), 1e-9)
            if rel > rtol:
                diag = ""
                if rt_tons_trap and abs(claimed_ct_tons - rt_tons_trap) / max(abs(rt_tons_trap), 1e-9) <= 0.03:
                    diag = " [TRAP: used 12,000 Btu/h/ton (RT) instead of 15,000 Btu/h/ton (CT ton)!]"
                errors.append(
                    f"CT_TONNAGE_MISMATCH: claimed={claimed_ct_tons:.2f} tons vs verified={ct_tons:.2f} tons "
                    f"(rel_err={rel*100:.2f}%){diag}"
                )

        if claimed_effectiveness is not None:
            rel = abs(claimed_effectiveness - effectiveness) / max(abs(effectiveness), 1e-9)
            if rel > rtol:
                swapped = a_val / (r_val + a_val)
                diag = (
                    " [TRAP: swapped Approach A and Range R in effectiveness numerator!]"
                    if abs(claimed_effectiveness - swapped) / max(abs(swapped), 1e-9) <= 0.03
                    else ""
                )
                errors.append(
                    f"EFFECTIVENESS_MISMATCH: claimed={claimed_effectiveness:.4f} vs verified={effectiveness:.4f} "
                    f"(rel_err={rel*100:.2f}%){diag}"
                )

        if claimed_evap is not None:
            rel = abs(claimed_evap - evap) / max(abs(evap), 1e-9)
            if rel > rtol:
                diag = ""
                if us == "SI":
                    ip_in_si_trap = evap_factor_ip * flow_rate * r_val
                    if abs(claimed_evap - ip_in_si_trap) / max(abs(ip_in_si_trap), 1e-9) <= 0.03:
                        diag = " [TRAP: applied IP evaporation factor 0.00085 to degC instead of 0.00153 (-44.4%)!]"
                errors.append(
                    f"EVAPORATION_MISMATCH: claimed={claimed_evap:.4f} vs verified={evap:.4f} "
                    f"(rel_err={rel*100:.2f}%){diag}"
                )

        if claimed_blowdown is not None:
            rel = abs(claimed_blowdown - blowdown) / max(abs(blowdown), 1e-9)
            if rel > rtol:
                coc_trap = evap / coc
                diag = (
                    " [TRAP: divided by CoC instead of (CoC - 1) in blowdown formula!]"
                    if abs(claimed_blowdown - coc_trap) / max(abs(coc_trap), 1e-9) <= 0.05
                    else ""
                )
                errors.append(
                    f"BLOWDOWN_MISMATCH: claimed={claimed_blowdown:.4f} vs verified={blowdown:.4f} "
                    f"(rel_err={rel*100:.2f}%){diag}"
                )

        if claimed_makeup is not None:
            rel = abs(claimed_makeup - makeup) / max(abs(makeup), 1e-9)
            if rel > rtol:
                errors.append(
                    f"MAKEUP_MISMATCH: claimed={claimed_makeup:.4f} vs verified={makeup:.4f} "
                    f"(rel_err={rel*100:.2f}%)."
                )

        if claimed_merkel is not None and merkel_val is not None:
            rel = abs(claimed_merkel - merkel_val) / max(abs(merkel_val), 1e-9)
            if rel > rtol:
                errors.append(
                    f"MERKEL_MISMATCH: claimed={claimed_merkel:.4f} vs verified={merkel_val:.4f} "
                    f"(rel_err={rel*100:.2f}%)."
                )

        return CoolingTowerAuditResult(
            passed=len(errors) == 0,
            metrics={
                "unit_system": us,
                "range": r_val,
                "approach": a_val,
                "effectiveness": effectiveness,
                "q_btuh": q_btuh,
                "ct_tons": ct_tons,
                "evaporation": evap,
                "drift": drift,
                "blowdown": blowdown,
                "makeup": makeup,
                "merkel_4pt": merkel_val,
            },
            errors=errors,
            warnings=warnings,
        )


# =============================================================================
# 3. METAMORPHIC PHYSICS INVARIANCE & SCALING-LAW CHECKER (HARNESS GUARD)
# =============================================================================

@dataclass
class MetamorphicCheckResult:
    name: str
    passed: bool
    max_rel_error: float
    details: str
    violations: List[str] = field(default_factory=list)


class MetamorphicPhysicsInvariantChecker:
    """Pure-stdlib metamorphic & physics-invariance verifier for any scalar solver fn(**kwargs).

    Grounded in 2026 metamorphic verification research (arXiv:2606.17529, arXiv:2605.17437,
    arXiv:2609.38242, arXiv:2611.33961) to catch silent wrong-physics bugs that pass
    single-point execution checks.
    """

    @staticmethod
    def _as_float(val: Any) -> float:
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            out = float(val)
        else:
            raise TypeError(f"Expected scalar numeric output, got {type(val).__name__}: {val!r}")
        if not math.isfinite(out):
            raise ValueError(f"Non-finite solver output: {out!r}")
        return out

    @staticmethod
    def _rel_err(actual: float, expected: float, atol: float = 1e-12) -> float:
        denom = max(abs(expected), abs(actual), atol)
        return abs(actual - expected) / denom

    @classmethod
    def check_scaling(
        cls,
        fn: Callable[..., Any],
        base_kwargs: Mapping[str, Any],
        scale_map: Mapping[str, float],
        lambdas: Sequence[float] = (0.5, 2.0, 3.0),
        expected_exponent: float = 1.0,
        rtol: float = 1e-6,
        atol: float = 1e-12,
        name: str = "scaling_homogeneity",
    ) -> MetamorphicCheckResult:
        """Verify homogeneous power-law scaling: f(lambda^a * x) / f(x) ~= lambda^k."""
        y0 = cls._as_float(fn(**base_kwargs))
        if abs(y0) <= atol:
            return MetamorphicCheckResult(
                name=name,
                passed=False,
                max_rel_error=float("inf"),
                details=f"Base output |y0|={abs(y0):.3e} <= atol={atol:.3e}; scaling ratio undefined.",
                violations=["degenerate_base_output"],
            )
        max_err = 0.0
        violations: List[str] = []
        for lam in lambdas:
            if lam <= 0 or math.isclose(lam, 1.0):
                continue
            kw = dict(base_kwargs)
            for k, a in scale_map.items():
                kw[k] = kw[k] * (lam ** a)
            y1 = cls._as_float(fn(**kw))
            actual_ratio = y1 / y0
            expected_ratio = lam ** expected_exponent
            err = cls._rel_err(actual_ratio, expected_ratio, atol=atol)
            max_err = max(max_err, err)
            if err > rtol:
                violations.append(
                    f"lam={lam}: actual_ratio={actual_ratio:.8g} vs expected={expected_ratio:.8g} (rel_err={err:.3e})"
                )
        return MetamorphicCheckResult(
            name=name,
            passed=len(violations) == 0,
            max_rel_error=max_err,
            details=f"Checked {len(lambdas)} scale factors on {dict(scale_map)} (k={expected_exponent}); max_rel_err={max_err:.3e}.",
            violations=violations,
        )

    @classmethod
    def check_monotonicity(
        cls,
        fn: Callable[..., Any],
        base_kwargs: Mapping[str, Any],
        param: str,
        values: Sequence[float],
        direction: str = "increasing",
        strict: bool = True,
        tol: float = 0.0,
        name: str = "monotonicity",
    ) -> MetamorphicCheckResult:
        """Verify output is monotonically increasing or decreasing across sorted values."""
        if direction not in ("increasing", "decreasing"):
            raise ValueError("direction must be 'increasing' or 'decreasing'")
        ordered = sorted(values)
        if len(ordered) < 2:
            raise ValueError("Need at least 2 values to check monotonicity")
        ys = [cls._as_float(fn(**{**base_kwargs, param: v})) for v in ordered]
        violations: List[str] = []
        max_violation = 0.0
        for (x0, y0), (x1, y1) in zip(zip(ordered, ys), zip(ordered[1:], ys[1:])):
            bad = (
                (y1 <= y0 + tol if strict else y1 < y0 - tol)
                if direction == "increasing"
                else (y1 >= y0 - tol if strict else y1 > y0 + tol)
            )
            if bad:
                max_violation = max(max_violation, abs(y1 - y0))
                violations.append(f"{param}: {x0}->{x1} gave {y0:.8g}->{y1:.8g} (expected {direction}, strict={strict})")
        return MetamorphicCheckResult(
            name=name,
            passed=len(violations) == 0,
            max_rel_error=max_violation,
            details=f"Checked {len(ordered)} values of {param} ({direction}, strict={strict}); violations={len(violations)}.",
            violations=violations,
        )

    @classmethod
    def check_symmetry(
        cls,
        fn: Callable[..., Any],
        base_kwargs: Mapping[str, Any],
        swap_pairs: Iterable[Tuple[str, str]],
        rtol: float = 1e-6,
        atol: float = 1e-12,
        name: str = "symmetry_invariance",
    ) -> MetamorphicCheckResult:
        """Verify swapping each symmetric (arg_a, arg_b) pair leaves output invariant."""
        y0 = cls._as_float(fn(**base_kwargs))
        max_err = 0.0
        violations: List[str] = []
        pairs = list(swap_pairs)
        for a, b in pairs:
            kw = dict(base_kwargs)
            kw[a], kw[b] = kw[b], kw[a]
            y1 = cls._as_float(fn(**kw))
            err = cls._rel_err(y1, y0, atol=atol)
            max_err = max(max_err, err)
            if abs(y1 - y0) > max(atol, rtol * max(abs(y0), abs(y1))):
                violations.append(f"swap({a},{b}): y0={y0:.8g} vs y1={y1:.8g} (rel_err={err:.3e})")
        return MetamorphicCheckResult(
            name=name,
            passed=len(violations) == 0,
            max_rel_error=max_err,
            details=f"Checked {len(pairs)} swap pair(s); max_rel_err={max_err:.3e}.",
            violations=violations,
        )

    @classmethod
    def check_unit_equivariance(
        cls,
        fn: Callable[..., Any],
        base_kwargs: Mapping[str, Any],
        input_factors: Mapping[str, float],
        expected_output_ratio: float,
        rtol: float = 1e-6,
        atol: float = 1e-12,
        name: str = "unit_equivariance",
    ) -> MetamorphicCheckResult:
        """Verify coherent unit-system rescaling (e.g., SI -> USCS) yields exact output ratio."""
        y_a = cls._as_float(fn(**base_kwargs))
        if abs(y_a) <= atol:
            return MetamorphicCheckResult(
                name=name,
                passed=False,
                max_rel_error=float("inf"),
                details=f"Base output |y_a|={abs(y_a):.3e} <= atol={atol:.3e}; conversion ratio undefined.",
                violations=["degenerate_base_output"],
            )
        kw_b = dict(base_kwargs)
        for k, factor in input_factors.items():
            kw_b[k] = kw_b[k] * factor
        y_b = cls._as_float(fn(**kw_b))
        actual_ratio = y_b / y_a
        err = cls._rel_err(actual_ratio, expected_output_ratio, atol=atol)
        violations = (
            [f"actual_ratio={actual_ratio:.10g} vs expected={expected_output_ratio:.10g} (rel_err={err:.3e})"]
            if err > rtol
            else []
        )
        return MetamorphicCheckResult(
            name=name,
            passed=len(violations) == 0,
            max_rel_error=err,
            details=f"Unit equivariance: actual={actual_ratio:.10g}, expected={expected_output_ratio:.10g}, rel_err={err:.3e}.",
            violations=violations,
        )

    @classmethod
    def audit_suite(
        cls,
        fn: Callable[..., Any],
        base_kwargs: Mapping[str, Any],
        *,
        scaling_specs: Sequence[Mapping[str, Any]] = (),
        monotonicity_specs: Sequence[Mapping[str, Any]] = (),
        symmetry_pairs: Sequence[Tuple[str, str]] = (),
        unit_equivariance_spec: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Run a composite metamorphic physics invariance suite on a solver callable."""
        results: List[MetamorphicCheckResult] = []
        for i, sp in enumerate(scaling_specs):
            results.append(
                cls.check_scaling(
                    fn,
                    base_kwargs,
                    scale_map=sp["scale_map"],
                    lambdas=sp.get("lambdas", (0.5, 2.0, 3.0)),
                    expected_exponent=sp["expected_exponent"],
                    rtol=sp.get("rtol", 1e-6),
                    name=sp.get("name", f"scaling_{i}"),
                )
            )
        for i, mp in enumerate(monotonicity_specs):
            results.append(
                cls.check_monotonicity(
                    fn,
                    base_kwargs,
                    param=mp["param"],
                    values=mp["values"],
                    direction=mp.get("direction", "increasing"),
                    strict=mp.get("strict", True),
                    name=mp.get("name", f"monotonicity_{i}"),
                )
            )
        if symmetry_pairs:
            results.append(cls.check_symmetry(fn, base_kwargs, swap_pairs=symmetry_pairs))
        if unit_equivariance_spec is not None:
            results.append(
                cls.check_unit_equivariance(
                    fn,
                    base_kwargs,
                    input_factors=unit_equivariance_spec["input_factors"],
                    expected_output_ratio=unit_equivariance_spec["expected_output_ratio"],
                    rtol=unit_equivariance_spec.get("rtol", 1e-6),
                    name=unit_equivariance_spec.get("name", "unit_equivariance"),
                )
            )

        errors = [f"{r.name}: {'; '.join(r.violations)}" for r in results if not r.passed]
        return {
            "passed": len(errors) == 0,
            "checks_run": len(results),
            "checks_passed": sum(1 for r in results if r.passed),
            "errors": errors,
        }


# =============================================================================
# SELF-TESTS (EXACT BENCHMARKS + SABOTAGE TRAPS)
# =============================================================================

def _run_selftests() -> None:
    # 1. Protective Relaying IEEE C37.112-2018 & IEC 60255-151 benchmarks
    assert abs(ProtectiveRelayAndCTVerifier.ieee_trip_time("MI", 10.0, 1.0) - 1.2068) < 1e-3
    assert abs(ProtectiveRelayAndCTVerifier.ieee_trip_time("VI", 10.0, 1.0) - 0.6891) < 1e-3
    assert abs(ProtectiveRelayAndCTVerifier.ieee_trip_time("EI", 10.0, 1.0) - 0.4065) < 1e-3
    assert abs(ProtectiveRelayAndCTVerifier.iec_trip_time("SI", 10.0, 1.0) - 2.9706) < 1e-3
    assert abs(ProtectiveRelayAndCTVerifier.iec_trip_time("VI", 10.0, 1.0) - 1.5000) < 1e-4
    assert abs(ProtectiveRelayAndCTVerifier.iec_trip_time("EI", 10.0, 1.0) - 0.8081) < 1e-3
    assert abs(ProtectiveRelayAndCTVerifier.iec_trip_time("LTI", 10.0, 1.0) - 13.3333) < 1e-3

    # Clean radial VI coordination benchmark (8000 A: t1=0.5401 s, t2=1.3782 s, CTI=0.8380 s)
    clean_relay = ProtectiveRelayAndCTVerifier.audit_relay_coordination(
        standard="IEEE", curve_code="VI",
        primary_ctr=80.0, primary_pickup_sec_a=5.0, primary_td=1.0,
        backup_ctr=160.0, backup_pickup_sec_a=5.0, backup_td=2.0,
        fault_currents_pri_a=[2000.0, 5000.0, 8000.0], min_cti_s=0.30,
        claimed_primary_t_s=0.5401, claimed_backup_t_s=1.3782, claimed_cti_s=0.8380,
    )
    assert clean_relay.passed, f"Clean relay failed: {clean_relay.errors}"

    # Sabotage 1: Dropped +B constant on IEEE VI (-71.3% error on backup relay at M=10 -> 0.3962 s vs 1.3782 s)
    bad_relay = ProtectiveRelayAndCTVerifier.audit_relay_coordination(
        standard="IEEE", curve_code="VI",
        primary_ctr=80.0, primary_pickup_sec_a=5.0, primary_td=1.0,
        backup_ctr=160.0, backup_pickup_sec_a=5.0, backup_td=2.0,
        fault_currents_pri_a=[8000.0], min_cti_s=0.30,
        claimed_backup_t_s=0.3962,
    )
    assert not bad_relay.passed and any("dropped +B" in e for e in bad_relay.errors), bad_relay.errors

    # Clean CT saturation benchmark (1200:5, CTR=240, If=18000 A, Rct=0.40, Zb=0.85, X/R=12, Kr=0.50 -> 2437.50 V)
    clean_ct = ProtectiveRelayAndCTVerifier.audit_ct_saturation(
        i_fault_sym_pri_a=18000.0, ctr=240.0, r_ct_ohm=0.40, z_burden_ohm=0.85,
        x_over_r=12.0, remanence_kr=0.50, claimed_vk_required_v=2437.50,
    )
    assert clean_ct.passed and abs(clean_ct.metrics["V_steady_V"] - 93.75) < 1e-6

    # Sabotage 2: Omitting (1 + X/R) & Kr and claiming C800 passes (93.75 V vs 2437.50 V)
    bad_ct = ProtectiveRelayAndCTVerifier.audit_ct_saturation(
        i_fault_sym_pri_a=18000.0, ctr=240.0, r_ct_ohm=0.40, z_burden_ohm=0.85,
        x_over_r=12.0, remanence_kr=0.50, ct_class_v=800.0, claimed_vk_required_v=93.75,
    )
    assert not bad_ct.passed and any("CT_TRANSIENT_SATURATION_FAIL" in e for e in bad_ct.errors)
    assert any("omitted (1 + X/R)" in e for e in bad_ct.errors), bad_ct.errors

    # 2. Industrial Cooling Tower benchmarks (IP & SI)
    clean_ct_ip = CoolingTowerThermalAndWaterVerifier.audit_cooling_tower(
        flow_rate=3000.0, t_hw=95.0, t_cw=85.0, t_wb=78.0, coc=4.0,
        drift_fraction=0.00005, unit_system="IP", l_over_g=1.2,
        claimed_ct_tons=1000.0, claimed_effectiveness=0.5882,
        claimed_evap=25.50, claimed_blowdown=8.35, claimed_makeup=34.00,
        claimed_merkel=1.1872,
    )
    assert clean_ct_ip.passed, f"Clean IP cooling tower failed: {clean_ct_ip.errors}"

    # SI Merkel benchmark (40/30/24 C, L/G=1.2 -> Me ~= 1.2917)
    me_si = CoolingTowerThermalAndWaterVerifier.merkel_chebyshev_4pt(
        t_hw=40.0, t_cw=30.0, t_wb=24.0, l_over_g=1.2, unit_system="SI"
    )
    assert abs(me_si - 1.2917) < 0.015, f"Unexpected SI Merkel: {me_si}"

    # Sabotage 3: 12,000 Btu/h/ton RT trap + B=E/CoC trap + swapped effectiveness
    bad_ct_ip = CoolingTowerThermalAndWaterVerifier.audit_cooling_tower(
        flow_rate=3000.0, t_hw=95.0, t_cw=85.0, t_wb=78.0, coc=4.0,
        drift_fraction=0.00005, unit_system="IP",
        claimed_ct_tons=1250.0, claimed_effectiveness=0.4118, claimed_blowdown=6.375,
    )
    assert not bad_ct_ip.passed
    assert any("12,000 Btu/h/ton" in e for e in bad_ct_ip.errors)
    assert any("swapped Approach" in e for e in bad_ct_ip.errors)
    assert any("CoC - 1" in e for e in bad_ct_ip.errors)

    # Sabotage 4: IP evaporation factor 0.00085 applied to SI degC (-44.4% error)
    bad_ct_si = CoolingTowerThermalAndWaterVerifier.audit_cooling_tower(
        flow_rate=680.0, t_hw=40.0, t_cw=30.0, t_wb=24.0, coc=4.0,
        unit_system="SI", claimed_evap=0.00085 * 680.0 * 10.0,
    )
    assert not bad_ct_si.passed and any("0.00153" in e for e in bad_ct_si.errors)

    # 3. Metamorphic Physics Invariant Checker (clean & sabotaged)
    def beam_deflection_ok(P: float, L: float, E: float, I: float) -> float:
        return (P * (L ** 3)) / (3.0 * E * I)

    def beam_deflection_bug(P: float, L: float, E: float, I: float) -> float:
        return (P * (L ** 2)) / (3.0 * E * I)  # wrong exponent L^2

    base_beam = {"P": 1000.0, "L": 2.0, "E": 200e9, "I": 1e-5}
    ok_meta = MetamorphicPhysicsInvariantChecker.audit_suite(
        beam_deflection_ok,
        base_beam,
        scaling_specs=[{"scale_map": {"L": 1.0}, "expected_exponent": 3.0, "name": "beam_L3"}],
        monotonicity_specs=[{"param": "L", "values": [1.0, 2.0, 4.0], "direction": "increasing"}],
        unit_equivariance_spec={
            "input_factors": {
                "P": 0.2248089431,      # N -> lbf
                "L": 39.37007874015748, # m -> in
                "E": 0.00014503773773,  # Pa -> psi
                "I": 39.37007874015748 ** 4,  # m^4 -> in^4
            },
            "expected_output_ratio": 39.37007874015748,  # m -> in
        },
    )
    assert ok_meta["passed"] and ok_meta["checks_passed"] == 3, ok_meta

    bad_meta = MetamorphicPhysicsInvariantChecker.audit_suite(
        beam_deflection_bug,
        base_beam,
        scaling_specs=[{"scale_map": {"L": 1.0}, "expected_exponent": 3.0, "name": "beam_L3"}],
    )
    assert not bad_meta["passed"] and bad_meta["checks_passed"] == 0

    # Symmetry check on parallel thermal conductance
    def heat_ok(k1: float, k2: float, dT: float) -> float:
        return (k1 + k2) * dT

    def heat_bug(k1: float, k2: float, dT: float) -> float:
        return (2.0 * k1 + k2) * dT

    assert MetamorphicPhysicsInvariantChecker.check_symmetry(
        heat_ok, {"k1": 10.0, "k2": 25.0, "dT": 5.0}, [("k1", "k2")]
    ).passed
    assert not MetamorphicPhysicsInvariantChecker.check_symmetry(
        heat_bug, {"k1": 10.0, "k2": 25.0, "dT": 5.0}, [("k1", "k2")]
    ).passed

    print(
        f"WAVE 43 SELFTESTS PASSED (relay_cti={clean_relay.metrics['min_cti_s']:.4f}s, "
        f"ct_vk={clean_ct.metrics['V_transient_req_V']:.2f}V, "
        f"merkel_ip={clean_ct_ip.metrics['merkel_4pt']:.4f}, merkel_si={me_si:.4f}, "
        f"metamorphic_checks={ok_meta['checks_passed']}/3)"
    )


if __name__ == "__main__":
    _run_selftests()
