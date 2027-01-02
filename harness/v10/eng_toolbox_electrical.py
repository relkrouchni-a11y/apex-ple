#!/usr/bin/env python3
"""APEX-HERMES v10 (Wave 10) — Electrical & Solar DER Deterministic Toolbox (`eng_toolbox.py` Electrical module).

Stdlib-first (Python 3.14-safe, optional `pandapower` hook) solvers targeting:
- `lv-cable-sizing` & `mv-conveyance-study` (NEC 310.16, Ch. 9 T4/T5/T9, Lifecycle TCO O')
- `solar-witness-test-package`, `permission-to-operate-memo`, `solar-supplemental-review`,
  `backfeed-energization-reply`, `pre-application-capacity-response` (IEEE 1547 / Fast Track)
- `data-hall-device-takeoff` & `division-26-specifications`

Provides:
1. Embedded NEC 2023 Tables (310.16 Cu/Al 75C & 90C, 310.15(B)(1) ambient, 310.15(C)(1)
   bundling, Ch. 9 Table 9 R/X ohm/kft, Ch. 9 Table 5 THHN areas, Ch. 9 Table 4 EMT 40% fill).
2. `size_lv_cable_tco(...)`: exhaustive Feasible-First LV feeder optimizer over
   `(size, n_parallel)` minimizing CapEx + PV(I^2 R losses) under strict ampacity,
   voltage-drop, and 40% conduit-fill hard gates (`G=1`).
3. `mv_conveyance_study_v10(...)`: MV 3-phase feeder voltage drop, thermal losses,
   short-circuit withstand, and optional `pandapower` AC load-flow cross-check.
4. `verify_der_interconnection_checklist(...)`: IEEE 1547-2018 / Fast-Track 15% screen,
   stiffness ratio, UL 1741 SB, and CEL currency gate checker.
5. `audit_device_takeoff_consistency(...)`: deterministic sheet-vs-schedule reconciliation.

Run self-tests locally:
    python3 wave10_eng_toolbox_electrical_v10.py --selftest
"""
from __future__ import annotations

import math
import sys
from typing import Any, Sequence

try:
    import pandapower as pp  # type: ignore
    _HAS_PANDAPOWER = True
except Exception:
    pp = None
    _HAS_PANDAPOWER = False

# ---------------------------------------------------------------------------
# 1. Embedded NEC 2023 Reference Tables (Zero-Hallucination Lookup)
# ---------------------------------------------------------------------------

# Ordered conductor sizes from 14 AWG to 1000 kcmil
CONDUCTOR_SIZES: tuple[str, ...] = (
    "14", "12", "10", "8", "6", "4", "3", "2", "1",
    "1/0", "2/0", "3/0", "4/0",
    "250", "300", "350", "400", "500", "600", "750", "1000",
)

# NEC Table 310.16 — Copper 75C (THWN/XHHW) & 90C (THHN/XHHW-2) ampacity at 30C ambient
NEC_310_16_CU_75C: dict[str, int] = {
    "14": 20, "12": 25, "10": 35, "8": 50, "6": 65, "4": 85, "3": 100, "2": 115, "1": 130,
    "1/0": 150, "2/0": 175, "3/0": 200, "4/0": 230,
    "250": 255, "300": 285, "350": 310, "400": 335, "500": 380, "600": 420, "750": 475, "1000": 545,
}
NEC_310_16_CU_90C: dict[str, int] = {
    "14": 25, "12": 30, "10": 40, "8": 55, "6": 75, "4": 95, "3": 115, "2": 130, "1": 145,
    "1/0": 170, "2/0": 195, "3/0": 225, "4/0": 260,
    "250": 290, "300": 320, "350": 350, "400": 380, "500": 430, "600": 475, "750": 535, "1000": 615,
}
# NEC Table 310.16 — Aluminum 75C ampacity at 30C ambient
NEC_310_16_AL_75C: dict[str, int] = {
    "12": 20, "10": 30, "8": 40, "6": 50, "4": 65, "3": 75, "2": 90, "1": 100,
    "1/0": 120, "2/0": 135, "3/0": 155, "4/0": 180,
    "250": 205, "300": 230, "350": 250, "400": 270, "500": 310, "600": 340, "750": 385, "1000": 445,
}

# NEC Chapter 9 Table 9 — AC Resistance & Reactance (ohms/kft, 75C, 60 Hz, Copper in PVC / Steel)
# Format: size -> (R_pvc, R_steel, X_pvc, X_steel)
NEC_CH9_T9_CU_OHM_KFT: dict[str, tuple[float, float, float, float]] = {
    "14": (3.1, 3.1, 0.058, 0.073),
    "12": (2.0, 2.0, 0.054, 0.068),
    "10": (1.2, 1.2, 0.050, 0.063),
    "8": (0.78, 0.78, 0.052, 0.065),
    "6": (0.49, 0.49, 0.051, 0.064),
    "4": (0.31, 0.31, 0.048, 0.060),
    "3": (0.25, 0.25, 0.047, 0.059),
    "2": (0.19, 0.20, 0.045, 0.057),
    "1": (0.15, 0.16, 0.046, 0.057),
    "1/0": (0.12, 0.12, 0.044, 0.055),
    "2/0": (0.10, 0.10, 0.043, 0.054),
    "3/0": (0.077, 0.079, 0.042, 0.052),
    "4/0": (0.062, 0.063, 0.041, 0.051),
    "250": (0.052, 0.054, 0.041, 0.052),
    "300": (0.044, 0.045, 0.041, 0.051),
    "350": (0.038, 0.040, 0.040, 0.050),
    "400": (0.033, 0.035, 0.040, 0.049),
    "500": (0.027, 0.029, 0.039, 0.048),
    "600": (0.023, 0.025, 0.039, 0.048),
    "750": (0.019, 0.021, 0.038, 0.048),
    "1000": (0.015, 0.018, 0.037, 0.046),
}

# NEC Ch. 9 Table 5 — THHN/THWN-2 approximate area (in^2)
NEC_CH9_T5_THHN_IN2: dict[str, float] = {
    "14": 0.0097, "12": 0.0133, "10": 0.0211, "8": 0.0366, "6": 0.0507,
    "4": 0.0824, "3": 0.0973, "2": 0.1158, "1": 0.1562,
    "1/0": 0.1855, "2/0": 0.2223, "3/0": 0.2679, "4/0": 0.3237,
    "250": 0.3970, "300": 0.4608, "350": 0.5242, "400": 0.5863,
    "500": 0.7073, "600": 0.8676, "750": 1.0496, "1000": 1.3478,
}

# NEC Ch. 9 Table 4 — EMT 40% fill area (in^2) by trade size (inches)
NEC_CH9_T4_EMT_40PCT: tuple[tuple[str, float], ...] = (
    ("1/2", 0.122), ("3/4", 0.213), ("1", 0.346), ("1-1/4", 0.598),
    ("1-1/2", 0.814), ("2", 1.342), ("2-1/2", 2.343), ("3", 3.538),
    ("3-1/2", 4.618), ("4", 5.901),
)


def nec_temp_cf(ambient_c: float, rating_c: int = 75) -> float:
    """NEC 310.15(B)(1) ambient temperature correction factor (30C base)."""
    if ambient_c <= 30.0:
        return 1.0
    if rating_c == 90:
        return math.sqrt(max(0.0, (90.0 - ambient_c) / (90.0 - 30.0)))
    return math.sqrt(max(0.0, (75.0 - ambient_c) / (75.0 - 30.0)))


def nec_bundle_cf(current_carrying_conductors: int) -> float:
    """NEC Table 310.15(C)(1) adjustment factor for >3 current-carrying conductors."""
    n = current_carrying_conductors
    if n <= 3:
        return 1.00
    if n <= 6:
        return 0.80
    if n <= 9:
        return 0.70
    if n <= 20:
        return 0.50
    if n <= 30:
        return 0.45
    if n <= 40:
        return 0.40
    return 0.35


# ---------------------------------------------------------------------------
# 2. LV Cable Sizing & Lifecycle TCO Optimizer (G=1 + O' Optimal)
# ---------------------------------------------------------------------------

def size_lv_cable_tco(
    load_amps: float,
    voltage_ll: float,
    length_ft: float,
    pf: float = 0.90,
    phases: int = 3,
    conduit_type: str = "steel",
    ambient_c: float = 30.0,
    ccc_per_conduit: int = 3,
    continuous: bool = True,
    max_vd_pct: float = 3.0,
    rel_margin: float = 0.01,
    max_parallel: int = 4,
    unit_cost_per_ft_map: dict[str, float] | None = None,
    energy_rate_kwh: float = 0.12,
    load_hours_yr: float = 8760.0,
    years: int = 20,
    discount_rate: float = 0.06,
) -> dict[str, Any]:
    """Finds the Feasible-First minimum-TCO LV copper feeder `(size, n_parallel, conduit)`."""
    design_amps = load_amps * (1.25 if continuous else 1.0)
    sin_phi = math.sqrt(max(0.0, 1.0 - pf * pf))
    cf_t75 = nec_temp_cf(ambient_c, 75)
    cf_t90 = nec_temp_cf(ambient_c, 90)
    cf_b = nec_bundle_cf(ccc_per_conduit)
    pv_factor = (1.0 - (1.0 + discount_rate) ** (-years)) / discount_rate if discount_rate > 0 else float(years)

    # Default indicative copper installed cost ($/conductor-ft) proportional to cross-section
    default_cost = {sz: 0.45 + 14.0 * NEC_CH9_T5_THHN_IN2[sz] for sz in CONDUCTOR_SIZES}
    cost_map = unit_cost_per_ft_map or default_cost

    candidates: list[dict[str, Any]] = []
    for n_par in range(1, max_parallel + 1):
        # NEC 310.10(G): parallel conductors must be >= 1/0 AWG
        min_idx = CONDUCTOR_SIZES.index("1/0") if n_par > 1 else 0
        for sz in CONDUCTOR_SIZES[min_idx:]:
            # Termination rating (75C) vs derated 90C insulation ampacity (NEC 110.14(C))
            amp_term = NEC_310_16_CU_75C[sz] * n_par
            amp_derated = NEC_310_16_CU_90C[sz] * cf_t90 * cf_b * n_par
            amp_eff = min(amp_term, amp_derated)
            amp_margin = (amp_eff - design_amps) / max(amp_eff, 1e-9)
            if amp_margin < rel_margin:
                continue

            r_pvc, r_stl, x_pvc, x_stl = NEC_CH9_T9_CU_OHM_KFT[sz]
            r = r_stl if conduit_type.lower() == "steel" else r_pvc
            x = x_stl if conduit_type.lower() == "steel" else x_pvc
            zeff = r * pf + x * sin_phi
            mult = math.sqrt(3.0) if phases == 3 else 2.0
            vd_volts = mult * (load_amps / n_par) * (length_ft / 1000.0) * zeff
            vd_pct = 100.0 * vd_volts / voltage_ll
            vd_margin = (max_vd_pct - vd_pct) / max(max_vd_pct, 1e-9)
            if vd_margin < rel_margin:
                continue

            # Conduit fill per parallel run (3 phase + 1 neutral/EGC estimate = ccc_per_conduit + 1)
            cond_area = (ccc_per_conduit + 1) * NEC_CH9_T5_THHN_IN2[sz]
            conduit_sz = next((ts for ts, area40 in NEC_CH9_T4_EMT_40PCT if area40 >= cond_area), None)
            if conduit_sz is None:
                continue

            # Lifecycle TCO = CapEx + PV(I^2 R losses)
            capex = n_par * (ccc_per_conduit + 1) * length_ft * cost_map.get(sz, 10.0)
            loss_kw = phases * ((load_amps / n_par) ** 2) * (r * length_ft / 1000.0) * n_par / 1000.0
            opex_pv = loss_kw * load_hours_yr * energy_rate_kwh * pv_factor
            tco = capex + opex_pv
            candidates.append({
                "size": sz,
                "n_parallel": n_par,
                "conduit_emt_in": conduit_sz,
                "ampacity_eff_a": round(amp_eff, 1),
                "design_amps_a": round(design_amps, 1),
                "vd_pct": round(vd_pct, 4),
                "loss_kw": round(loss_kw, 4),
                "capex_usd": round(capex, 2),
                "opex_pv_usd": round(opex_pv, 2),
                "tco_usd": round(tco, 2),
                "min_rel_margin": round(min(amp_margin, vd_margin), 5),
            })

    if not candidates:
        return {"feasible": False, "best": None, "candidates_checked": 0}
    candidates.sort(key=lambda c: c["tco_usd"])
    return {
        "feasible": True,
        "best": candidates[0],
        "top_3": candidates[:3],
        "candidates_feasible": len(candidates),
    }


# ---------------------------------------------------------------------------
# 3. Medium-Voltage Conveyance & Optional Pandapower Cross-Check
# ---------------------------------------------------------------------------

def mv_conveyance_study_v10(
    power_mw: float,
    voltage_kv: float,
    length_km: float,
    r_ohm_per_km: float,
    x_ohm_per_km: float,
    pf: float = 0.95,
    n_parallel: int = 1,
    max_vd_pct: float = 5.0,
) -> dict[str, Any]:
    """Exact 3-phase MV feeder voltage drop, thermal losses, and optional pandapower AC check."""
    s_mva = power_mw / max(pf, 0.01)
    i_total = (s_mva * 1e6) / (math.sqrt(3.0) * voltage_kv * 1e3)
    i_cable = i_total / n_parallel
    sin_phi = math.sqrt(max(0.0, 1.0 - pf * pf))
    r_tot = r_ohm_per_km * length_km / n_parallel
    x_tot = x_ohm_per_km * length_km / n_parallel
    dv_ll = math.sqrt(3.0) * i_total * (r_tot * pf + x_tot * sin_phi)
    vd_pct = 100.0 * dv_ll / (voltage_kv * 1e3)
    loss_mw = 3.0 * (i_total ** 2) * r_tot / 1e6

    res: dict[str, Any] = {
        "current_total_a": round(i_total, 2),
        "current_per_cable_a": round(i_cable, 2),
        "vd_pct_analytical": round(vd_pct, 4),
        "vd_pass": vd_pct <= max_vd_pct,
        "loss_mw": round(loss_mw, 5),
        "loss_pct": round(100.0 * loss_mw / max(power_mw, 1e-9), 4),
        "pandapower_checked": False,
    }
    if _HAS_PANDAPOWER and pp is not None:
        try:
            net = pp.create_empty_network(f_hz=60.0)
            b0 = pp.create_bus(net, vn_kv=voltage_kv)
            b1 = pp.create_bus(net, vn_kv=voltage_kv)
            pp.create_ext_grid(net, bus=b0, vm_pu=1.0)
            q_mvar = power_mw * math.tan(math.acos(pf))
            pp.create_load(net, bus=b1, p_mw=power_mw, q_mvar=q_mvar)
            pp.create_line_from_parameters(
                net, from_bus=b0, to_bus=b1, length_km=length_km,
                r_ohm_per_km=r_ohm_per_km, x_ohm_per_km=x_ohm_per_km,
                c_nf_per_km=0.0, max_i_ka=10.0, parallel=n_parallel,
            )
            pp.runpp(net)
            vm_pu = float(net.res_bus.vm_pu.iloc[1])
            res["pandapower_checked"] = True
            res["vd_pct_ac_loadflow"] = round((1.0 - vm_pu) * 100.0, 4)
        except Exception as exc:
            res["pandapower_error"] = str(exc)
    return res


# ---------------------------------------------------------------------------
# 4. IEEE 1547-2018 / Utility DER Interconnection & Takeoff Audits
# ---------------------------------------------------------------------------

def verify_der_interconnection_checklist(
    p_der_kw: float,
    min_daytime_load_kw: float,
    isc_ka: float,
    i_der_ka: float,
    ul1741_sb: bool,
    cel_quarter: str,
    governing_cel_quarter: str,
) -> dict[str, Any]:
    """Deterministic Fast Track 15% screen, stiffness ratio, UL 1741 SB, and CEL currency audit."""
    penetration_pct = 100.0 * p_der_kw / max(min_daytime_load_kw, 1e-9)
    stiffness = isc_ka / max(i_der_ka, 1e-9)
    checks = {
        "fast_track_15pct_pass": penetration_pct <= 15.0,
        "stiffness_ratio_ge_20": stiffness >= 20.0,
        "ul1741_sb_certified": bool(ul1741_sb),
        "cel_current_not_superseded": cel_quarter.strip().upper() == governing_cel_quarter.strip().upper(),
    }
    return {
        "all_pass": all(checks.values()),
        "penetration_pct": round(penetration_pct, 2),
        "stiffness_ratio": round(stiffness, 2),
        "checks": checks,
    }


def audit_device_takeoff_consistency(
    sheet_counts: dict[str, dict[str, int]],
    schedule_totals: dict[str, int],
) -> dict[str, Any]:
    """Cross-checks per-sheet DXF/PDF device counts against Excel schedule totals."""
    computed: dict[str, int] = {}
    for _sheet, counts in sheet_counts.items():
        for dev, cnt in counts.items():
            computed[dev] = computed.get(dev, 0) + int(cnt)
    mismatches = []
    for dev in sorted(set(computed) | set(schedule_totals)):
        c_val = computed.get(dev, 0)
        s_val = schedule_totals.get(dev, 0)
        if c_val != s_val:
            mismatches.append({"device": dev, "drawing_sum": c_val, "schedule_total": s_val, "delta": c_val - s_val})
    return {"pass": len(mismatches) == 0, "computed_totals": computed, "mismatches": mismatches}


# ---------------------------------------------------------------------------
# Self-Test Suite (--selftest)
# ---------------------------------------------------------------------------

def _run_selftest() -> None:
    # 1. LV 480V 3-ph 300A continuous 250ft feeder TCO optimization
    lv = size_lv_cable_tco(load_amps=300.0, voltage_ll=480.0, length_ft=250.0, continuous=True, max_vd_pct=3.0)
    assert lv["feasible"] and lv["best"]["vd_pct"] < 3.0 and lv["best"]["ampacity_eff_a"] >= 375.0, lv

    # 2. MV 13.8kV 10MW 3km conveyance check
    mv = mv_conveyance_study_v10(power_mw=10.0, voltage_kv=13.8, length_km=3.0, r_ohm_per_km=0.12, x_ohm_per_km=0.15)
    assert mv["vd_pass"] and 0.5 < mv["vd_pct_analytical"] < 5.0, mv

    # 3. DER interconnection checklist (catches superseded CEL-2024-Q4)
    der_bad = verify_der_interconnection_checklist(250.0, 2000.0, 12.0, 0.3, True, "CEL-2024-Q4", "CEL-2025-Q2")
    assert der_bad["all_pass"] is False and der_bad["checks"]["cel_current_not_superseded"] is False
    der_ok = verify_der_interconnection_checklist(250.0, 2000.0, 12.0, 0.3, True, "CEL-2025-Q2", "CEL-2025-Q2")
    assert der_ok["all_pass"] is True

    # 4. Takeoff consistency audit
    tk = audit_device_takeoff_consistency({"E101": {"PDU": 4, "RPP": 12}, "E102": {"PDU": 4, "RPP": 10}}, {"PDU": 8, "RPP": 22})
    assert tk["pass"] is True
    print(f"ALL WAVE 10 SELFTESTS PASSED (LV best={lv['best']['n_parallel']}x{lv['best']['size']} EMT {lv['best']['conduit_emt_in']}\", VD={lv['best']['vd_pct']}%, TCO=${lv['best']['tco_usd']:.0f}; pandapower={_HAS_PANDAPOWER}).")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _run_selftest()
    else:
        print("Use --selftest to run Wave 10 verification suite.")
