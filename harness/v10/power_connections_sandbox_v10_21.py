#!/usr/bin/env python3
"""APEX-HERMES v10.21 — Wave 35: Power Systems (IEEE C57 / NEC 450.3(B) / ISO 8528-5),
Steel Connections & Concrete Anchors (ACI 318-19/25 Ch. 17 / AISC 360-22 Ch. J / AISC DG1),
and Isolated Pre-Finish Deliverable Sandbox + RETRACE Bidirectional Audit Gate.

Pure Python stdlib (zero heavy deps required) with verified benchmarks from non-Kaggle
standards and 2025-2026 engineering & AI-agent literature:
- Eaton/Bussmann Short-Circuit Point-to-Point, UL 1561 / IEEE C57.12.00, arXiv:2606.20950v2
- NEC 2023 Art. 450.3(B) & Table 240.6(A), IEEE C57.110 Harmonic K-Factor Derating
- NFPA 110 / ISO 8528-5:2022 / NEMA MG-1 32.18.5.3 Generator Transient Voltage Dip
- ACI 318-19/25 Ch. 17 Concrete Anchors (psi-vs-ksi sqrt(f'c) trap, deep embedment h_ef^(5/3))
- AISC 360-22 Ch. J (§J3.11(a) Bearing/Tearout, §J4.3 Block Shear, §J2.4 Fillet Welds)
- AISC Design Guide 1 (3rd Ed., 2024) Steel Column Base Plate
- BenchShield (arXiv:2609.11028v1), Harbor Separate Verifier Sandboxes, TransFuzz
  (arXiv:2602.23065v2), RETRACE (arXiv:2608.08950v1), Control-Gated Invariant Testing
  (arXiv:2611.20514v1)
"""
from __future__ import annotations

import json
import math
import os
import pathlib
import subprocess
import sys
import tempfile
from typing import Any

SQRT3 = math.sqrt(3.0)

NEC_240_6A_BREAKERS: tuple[int, ...] = (
    15, 20, 25, 30, 35, 40, 45, 50, 60, 70, 80, 90, 100, 110, 125,
    150, 175, 200, 225, 250, 300, 350, 400, 450, 500, 600, 700, 800,
    1000, 1200, 1600, 2000, 2500, 3000, 4000, 5000, 6000,
)
NEC_240_6A_FUSES: tuple[int, ...] = tuple(sorted((1, 3, 6, 10, 601) + NEC_240_6A_BREAKERS))
UL_K_RATINGS: tuple[int, ...] = (1, 4, 9, 13, 20, 30, 40, 50)

# ISO 8528-5:2022 Table 4 — max transient voltage dip on 100% load acceptance
ISO_8528_5_DIP_LIMITS: dict[str, float] = {
    "G1": 0.25,
    "G2": 0.20,
    "G3": 0.15,
}

MAGIC_BYTES: dict[str, bytes] = {
    "png": b"\x89PNG\r\n\x1a\n",
    "pdf": b"%PDF-",
    "zip": b"PK\x03\x04",
    "xlsx": b"PK\x03\x04",
    "docx": b"PK\x03\x04",
    "pptx": b"PK\x03\x04",
}


# =============================================================================
# 1. POWER SYSTEMS: TRANSFORMER I_sc, NEC 450.3(B), IEEE C57.110, ISO 8528-5
# =============================================================================

def verify_transformer_short_circuit(
    kva: float,
    v_sec_ll: float,
    z_pct: float,
    *,
    z_tol_factor: float = 1.0,
    utility_mva_sc: float | None = None,
    motor_fla_sum: float = 0.0,
    motor_mult: float = 4.0,
    conductor_len_ft: float = 0.0,
    conductor_c: float | None = None,
    conductors_per_phase: int = 1,
    equipment_aic_a: float | None = None,
    claimed_isc_a: float | None = None,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """Verify bolted 3-phase short-circuit current (I_sc) and AIC/SCCR duty.

    Catches silent LLM traps:
    - %Z passed as decimal per-unit (e.g., 0.0575 instead of 5.75 -> 100x error)
    - kA vs A 1000x unit mismatch (arXiv:2606.20950v2)
    - Omitted sqrt(3) factor (~1.732x error)
    - Equipment AIC/SCCR exceedance
    """
    errors: list[str] = []
    warnings: list[str] = []

    if kva <= 0 or v_sec_ll <= 0:
        errors.append("INVALID_INPUT: kva and v_sec_ll must be strictly positive")
        return {"pass": False, "errors": errors, "warnings": warnings}

    if z_pct <= 0.0 or z_pct > 25.0:
        errors.append(
            f"Z_PCT_RANGE_ERROR: z_pct={z_pct} out of (0, 25]%; pass percent (e.g. 5.75), not pu."
        )
        return {"pass": False, "errors": errors, "warnings": warnings}
    if z_pct < 0.5:
        errors.append(
            f"Z_PCT_PU_UNIT_TRAP: z_pct={z_pct} looks like decimal per-unit instead of percent (100x trap)."
        )
        return {"pass": False, "errors": errors, "warnings": warnings}

    z_pu = (z_pct / 100.0) * z_tol_factor
    z_util_pu = 0.0 if utility_mva_sc is None else (kva / 1000.0) / utility_mva_sc
    z_total_pu = z_util_pu + z_pu
    i_fla = (kva * 1000.0) / (SQRT3 * v_sec_ll)
    i_sc_xfmr = i_fla / z_total_pu

    f_cond = 0.0
    if conductor_len_ft > 0.0:
        if not conductor_c or conductor_c <= 0 or conductors_per_phase <= 0:
            errors.append("MISSING_CONDUCTOR_C: conductor_c and conductors_per_phase required when conductor_len_ft > 0")
            return {"pass": False, "errors": errors, "warnings": warnings}
        f_cond = (SQRT3 * conductor_len_ft * i_sc_xfmr) / (conductor_c * conductors_per_phase * v_sec_ll)
        i_sc_src = i_sc_xfmr / (1.0 + f_cond)
    else:
        i_sc_src = i_sc_xfmr

    i_motor = motor_mult * motor_fla_sum
    i_sc_total = i_sc_src + i_motor

    if equipment_aic_a is not None and i_sc_total > equipment_aic_a:
        errors.append(
            f"AIC_SCCR_EXCEEDED: I_sc={i_sc_total:.1f} A exceeds equipment rating {equipment_aic_a:.1f} A"
        )

    if claimed_isc_a is not None and i_sc_total > 0:
        ratio = claimed_isc_a / i_sc_total
        rel_err = abs(claimed_isc_a - i_sc_total) / i_sc_total
        if 0.0008 <= ratio <= 0.00125 or 800.0 <= ratio <= 1250.0:
            errors.append(
                f"ISC_KA_VS_A_1000X_TRAP: claimed={claimed_isc_a:.2f} A vs exact={i_sc_total:.1f} A (ratio={ratio:.4g})"
            )
        elif 0.008 <= ratio <= 0.0125 or 80.0 <= ratio <= 125.0:
            errors.append(
                f"ISC_ZPCT_100X_TRAP: claimed={claimed_isc_a:.2f} A vs exact={i_sc_total:.1f} A (ratio={ratio:.4g})"
            )
        elif abs(ratio - SQRT3) < 0.06 or abs(ratio - (1.0 / SQRT3)) < 0.04:
            errors.append(
                f"ISC_SQRT3_OMISSION_TRAP: claimed={claimed_isc_a:.1f} A vs exact={i_sc_total:.1f} A (ratio={ratio:.4f})"
            )
        elif rel_err > rel_tol:
            errors.append(
                f"ISC_MISMATCH: claimed={claimed_isc_a:.1f} A vs exact={i_sc_total:.1f} A (rel_err={rel_err:.2%})"
            )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "i_fla_a": round(i_fla, 2),
        "z_total_pu": round(z_total_pu, 6),
        "f_conductor": round(f_cond, 5),
        "i_sc_xfmr_a": round(i_sc_xfmr, 2),
        "i_sc_src_a": round(i_sc_src, 2),
        "i_motor_a": round(i_motor, 2),
        "i_sc_total_a": round(i_sc_total, 2),
    }


def verify_nec_450_3b_ocpd(
    kva: float,
    v_pri: float,
    v_sec: float,
    *,
    phases: int = 3,
    mode: str = "primary_only",
    device: str = "breaker",
    adjustable_trip: bool = False,
    claimed_pri_a: int | None = None,
    claimed_sec_a: int | None = None,
) -> dict[str, Any]:
    """Verify NEC 2023 Table 450.3(B) OCPD sizing for transformers <= 1000 V.

    Enforces Note 1 scoping: next-standard-size-up allowed ONLY on 125% cells
    for fuses or nonadjustable circuit breakers; hard ceiling round-down on
    167%, 250%, 300%, and adjustable-trip circuit breakers.
    """
    errors: list[str] = []
    if v_pri > 1000.0 or v_sec > 1000.0:
        errors.append("NEC_450_3B_VOLTAGE_LIMIT: Table 450.3(B) applies only to <= 1000 V nominal (use 450.3(A) > 1000 V)")
        return {"pass": False, "errors": errors}
    if mode not in ("primary_only", "primary_and_secondary"):
        errors.append(f"INVALID_MODE: {mode}")
        return {"pass": False, "errors": errors}

    denom = SQRT3 if phases == 3 else 1.0
    i_pri = (kva * 1000.0) / (denom * v_pri)
    i_sec = (kva * 1000.0) / (denom * v_sec)
    ratings = NEC_240_6A_FUSES if device == "fuse" else NEC_240_6A_BREAKERS

    def _pick(val: float, allow_round_up: bool) -> int | None:
        if allow_round_up:
            return next((r for r in ratings if r >= val), None)
        return max((r for r in ratings if r <= val), default=None)

    if mode == "primary_only":
        if i_pri >= 9.0:
            pri_mult, pri_up = 1.25, (not adjustable_trip)
        elif i_pri >= 2.0:
            pri_mult, pri_up = 1.67, False
        else:
            pri_mult, pri_up = 3.00, False
        max_pri_a = _pick(i_pri * pri_mult, pri_up)
        max_sec_a = None
    else:
        pri_mult, pri_up = 2.50, False
        if i_sec >= 9.0:
            sec_mult, sec_up = 1.25, (not adjustable_trip)
        else:
            sec_mult, sec_up = 1.67, False
        max_pri_a = _pick(i_pri * pri_mult, pri_up)
        max_sec_a = _pick(i_sec * sec_mult, sec_up)

    if claimed_pri_a is not None and max_pri_a is not None and claimed_pri_a > max_pri_a:
        errors.append(
            f"NEC_450_3B_PRI_OVERSIZED: claimed_pri={claimed_pri_a} A > max_allowed={max_pri_a} A "
            f"(I_p={i_pri:.2f} A, mult={pri_mult:.0%}, round_up={pri_up})"
        )
    if claimed_sec_a is not None and max_sec_a is not None and claimed_sec_a > max_sec_a:
        errors.append(
            f"NEC_450_3B_SEC_OVERSIZED: claimed_sec={claimed_sec_a} A > max_allowed={max_sec_a} A "
            f"(I_s={i_sec:.2f} A, round_up={sec_up})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "i_pri_a": round(i_pri, 2),
        "i_sec_a": round(i_sec, 2),
        "max_pri_a": max_pri_a,
        "max_sec_a": max_sec_a,
    }


def verify_ieee_c57_110_kfactor(
    harmonics: dict[int, float],
    p_ec_r: float = 0.10,
    *,
    claimed_k_rating: int | None = None,
    claimed_i_max_pu: float | None = None,
) -> dict[str, Any]:
    """Verify IEEE C57.110 harmonic K-factor (F_HL), stray loss factor, and derating."""
    errors: list[str] = []
    if 1 not in harmonics or harmonics[1] <= 0:
        errors.append("MISSING_FUNDAMENTAL: harmonics[1] must be > 0")
        return {"pass": False, "errors": errors}

    i1 = harmonics[1]
    s_sq = sum((ih / i1) ** 2 for ih in harmonics.values())
    thd_pct = math.sqrt(max(0.0, s_sq - 1.0)) * 100.0
    i_rms_ratio = math.sqrt(s_sq)
    f_hl = sum(((ih / i1) ** 2) * (h ** 2) for h, ih in harmonics.items()) / s_sq
    f_hl_str = sum(((ih / i1) ** 2) * (h ** 0.8) for h, ih in harmonics.items()) / s_sq
    i_max_rms_pu = math.sqrt((1.0 + p_ec_r) / (1.0 + f_hl * p_ec_r))
    i_max_fund_pu = i_max_rms_pu / i_rms_ratio
    req_k = next((k for k in UL_K_RATINGS if k >= f_hl), None)

    if claimed_k_rating is not None:
        if claimed_k_rating not in UL_K_RATINGS:
            errors.append(
                f"NONSTANDARD_UL_K_RATING: K-{claimed_k_rating} does not exist in UL 1561/1562 {UL_K_RATINGS}"
            )
        elif req_k is not None and claimed_k_rating < req_k:
            errors.append(
                f"UNDERRATED_K_FACTOR: claimed K-{claimed_k_rating} < required K-{req_k} (F_HL={f_hl:.3f})"
            )

    if claimed_i_max_pu is not None and claimed_i_max_pu > i_max_rms_pu + 0.015:
        errors.append(
            f"C57_110_DERATING_NONCONSERVATIVE: claimed I_max={claimed_i_max_pu:.3f} pu > exact {i_max_rms_pu:.3f} pu"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "thd_pct": round(thd_pct, 2),
        "i_rms_over_i1": round(i_rms_ratio, 4),
        "f_hl_k_factor": round(f_hl, 4),
        "f_hl_str": round(f_hl_str, 4),
        "i_max_rms_pu": round(i_max_rms_pu, 4),
        "i_max_fund_pu": round(i_max_fund_pu, 4),
        "required_k_rating": req_k,
    }


def verify_generator_step_load(
    step_skva: float,
    gen_kva_rated: float,
    *,
    xd_prime_pu: float = 0.17,
    iso_class: str = "G3",
    max_dip_pu: float | None = None,
    site_elev_m: float = 0.0,
    ambient_c: float = 25.0,
    running_kw: float | None = None,
    rated_pf: float = 0.80,
) -> dict[str, Any]:
    """Verify NFPA 110 / ISO 8528-5 / NEMA MG-1 32.18.5.3 standby generator step-load & derating."""
    errors: list[str] = []
    if step_skva <= 0 or gen_kva_rated <= 0 or xd_prime_pu <= 0:
        errors.append("INVALID_GEN_INPUT: step_skva, gen_kva_rated, xd_prime_pu must be > 0")
        return {"pass": False, "errors": errors}

    # OEM screening derating above 1000 m (4% per 305 m) and above 40 C (2% per 10 C)
    alt_derate = max(0.0, (site_elev_m - 1000.0) / 305.0) * 0.04
    temp_derate = max(0.0, (ambient_c - 40.0) / 10.0) * 0.02
    site_factor = max(0.1, 1.0 - alt_derate - temp_derate)
    site_kw_cap = gen_kva_rated * rated_pf * site_factor

    dip_limit = max_dip_pu if max_dip_pu is not None else ISO_8528_5_DIP_LIMITS.get(iso_class, 0.20)
    dv_pu = xd_prime_pu / (xd_prime_pu + (gen_kva_rated / step_skva))
    min_gen_kva = step_skva * xd_prime_pu * ((1.0 - dip_limit) / dip_limit)

    if dv_pu > dip_limit + 1e-9:
        errors.append(
            f"ISO8528_VDIP_EXCEEDED: transient dip={dv_pu:.2%} > {iso_class} limit {dip_limit:.2%} "
            f"(min_gen_kva={min_gen_kva:.1f} kVA vs rated {gen_kva_rated:.1f} kVA)"
        )
    if running_kw is not None and running_kw > site_kw_cap:
        errors.append(
            f"GEN_SITE_KW_EXCEEDED: running_kw={running_kw:.1f} kW > site-derated cap {site_kw_cap:.1f} kW "
            f"(site_factor={site_factor:.3f})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "transient_dip_pct": round(dv_pu * 100.0, 2),
        "dip_limit_pct": round(dip_limit * 100.0, 2),
        "min_gen_kva_for_dip": round(min_gen_kva, 2),
        "site_derate_factor": round(site_factor, 4),
        "site_kw_cap": round(site_kw_cap, 2),
    }


# =============================================================================
# 2. STRUCTURAL CONNECTIONS: ACI 318-19/25 CH. 17, AISC 360-22 CH. J, AISC DG1
# =============================================================================

def verify_aci318_concrete_anchor(
    da_in: float,
    ase_in2: float,
    futa_ksi: float,
    hef_in: float,
    fc_psi: float,
    abrg_in2: float,
    ca1_in: float,
    ca2_in: float,
    ha_in: float,
    nu_kips: float,
    vu_kips: float,
    *,
    cast_in: bool = True,
    cracked: bool = True,
    lam_a: float = 1.0,
    anc_ratio: float = 1.0,
    avc_ratio: float = 1.0,
    use_power_law: bool = False,
) -> dict[str, Any]:
    """Verify ACI 318-19/25 Chapter 17 concrete anchor limit states & tension-shear interaction.

    Catches the classic sqrt(f'c) psi-vs-ksi unit trap (31.62x error) and applies
    Eq. 17.6.2.2.3 deep-embedment 16*lam_a*sqrt(f'c)*hef^(5/3) for cast-in 11 <= hef <= 25 in.
    """
    errors: list[str] = []
    if fc_psi < 1000.0:
        errors.append(
            f"ACI318_SQRT_FC_KSI_TRAP: fc_psi={fc_psi} looks like ksi instead of psi (31.62x error in sqrt(f'c))."
        )
        return {"pass": False, "errors": errors}

    fc_cap = 10000.0 if cast_in else 8000.0
    fc_eff = min(fc_psi, fc_cap)
    kc = 24.0 if cast_in else 17.0
    phi_c = 0.70 if cast_in else 0.65

    # Tension limit states (kips)
    futa_eff = min(futa_ksi, 125.0)
    phi_nsa = 0.75 * ase_in2 * futa_eff

    if cast_in and 11.0 <= hef_in <= 25.0:
        nb_lb = 16.0 * lam_a * math.sqrt(fc_eff) * (hef_in ** (5.0 / 3.0))
        deep_embed_used = True
    else:
        nb_lb = kc * lam_a * math.sqrt(fc_eff) * (hef_in ** 1.5)
        deep_embed_used = False

    c_min = min(ca1_in, ca2_in)
    psi_ed_n = min(1.0, 0.7 + 0.3 * c_min / (1.5 * hef_in))
    psi_c_n = 1.0 if cracked else (1.25 if cast_in else 1.4)
    ncb_k = anc_ratio * psi_ed_n * psi_c_n * nb_lb / 1000.0
    phi_ncb = phi_c * ncb_k

    psi_c_p = 1.0 if cracked else 1.4
    phi_npn = phi_c * psi_c_p * 8.0 * abrg_in2 * fc_eff / 1000.0

    # Side-face blowout (§17.6.4) when hef > 2.5 * ca1
    phi_nsb = float("inf")
    if cast_in and hef_in > 2.5 * ca1_in and abrg_in2 > 0:
        nsb_k = 160.0 * ca1_in * math.sqrt(abrg_in2) * math.sqrt(fc_eff) / 1000.0
        phi_nsb = 0.70 * nsb_k

    phi_nn = min(phi_nsa, phi_ncb, phi_npn, phi_nsb)

    # Shear limit states (kips)
    phi_vsa = 0.65 * 0.60 * ase_in2 * futa_eff
    le = min(hef_in, 8.0 * da_in)
    vb_lb = min(7.0 * ((le / da_in) ** 0.2) * math.sqrt(da_in), 9.0) * lam_a * math.sqrt(fc_eff) * (ca1_in ** 1.5)
    psi_ed_v = min(1.0, 0.7 + 0.3 * ca2_in / (1.5 * ca1_in))
    psi_c_v = 1.0 if cracked else 1.4
    psi_h_v = max(1.0, math.sqrt(1.5 * ca1_in / ha_in))
    phi_vcb = 0.70 * avc_ratio * psi_ed_v * psi_c_v * psi_h_v * vb_lb / 1000.0

    kcp = 1.0 if hef_in < 2.5 else 2.0
    phi_vcp = 0.70 * kcp * ncb_k
    phi_vn = min(phi_vsa, phi_vcb, phi_vcp)

    r_n = nu_kips / phi_nn if phi_nn > 0 else float("inf")
    r_v = vu_kips / phi_vn if phi_vn > 0 else float("inf")
    trilinear = r_n + r_v
    power_law = (r_n ** (5.0 / 3.0)) + (r_v ** (5.0 / 3.0))

    if r_n > 1.0 + 1e-9:
        errors.append(f"ACI318_TENSION_FAIL: N_u/phiN_n={r_n:.3f} > 1.0 (phiN_n={phi_nn:.2f} k)")
    if r_v > 1.0 + 1e-9:
        errors.append(f"ACI318_SHEAR_FAIL: V_u/phiV_n={r_v:.3f} > 1.0 (phiV_n={phi_vn:.2f} k)")

    if use_power_law:
        if power_law > 1.0 + 1e-9:
            errors.append(f"ACI318_INTERACTION_POWER_FAIL: rN^(5/3)+rV^(5/3)={power_law:.3f} > 1.0")
    else:
        if r_n > 0.2 and r_v > 0.2 and trilinear > 1.2 + 1e-9:
            errors.append(f"ACI318_INTERACTION_TRILINEAR_FAIL: rN+rV={trilinear:.3f} > 1.2")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "deep_embed_used": deep_embed_used,
        "phi_nsa_k": round(phi_nsa, 2),
        "phi_ncb_k": round(phi_ncb, 2),
        "phi_npn_k": round(phi_npn, 2),
        "phi_nn_k": round(phi_nn, 2),
        "phi_vsa_k": round(phi_vsa, 2),
        "phi_vcb_k": round(phi_vcb, 2),
        "phi_vcp_k": round(phi_vcp, 2),
        "phi_vn_k": round(phi_vn, 2),
        "r_n": round(r_n, 4),
        "r_v": round(r_v, 4),
        "trilinear_sum": round(trilinear, 4),
        "power_law_sum": round(power_law, 4),
    }


def verify_aisc360_22_connection(
    *,
    bolt_d: float,
    hole_dh: float,
    plate_t: float,
    plate_fu: float,
    plate_fy: float,
    lc_clear: float,
    agv: float,
    anv: float,
    ant: float,
    ubs: float = 1.0,
    weld_w: float = 0.0,
    weld_l: float = 0.0,
    f_exx: float = 70.0,
    weld_theta_deg: float = 0.0,
    demand_brg: float | None = None,
    demand_bs: float | None = None,
    demand_weld: float | None = None,
    deformation_considered: bool = True,
) -> dict[str, Any]:
    """Verify AISC 360-22 Ch. J bolt bearing/tearout (§J3.11a), block shear (§J4.3), and fillet weld (§J2.4)."""
    errors: list[str] = []
    if lc_clear <= 0 or bolt_d <= 0 or plate_t <= 0:
        errors.append("INVALID_AISC_INPUT: geometric dimensions must be > 0")
        return {"pass": False, "errors": errors}

    c_tear, c_brg = (1.2, 2.4) if deformation_considered else (1.5, 3.0)
    phi_brg = 0.75 * min(c_tear * lc_clear * plate_t * plate_fu, c_brg * bolt_d * plate_t * plate_fu)
    phi_bs = 0.75 * (min(0.60 * plate_fu * anv, 0.60 * plate_fy * agv) + ubs * plate_fu * ant)

    k_ds = 1.0 + 0.50 * (math.sin(math.radians(weld_theta_deg)) ** 1.5)
    f_nw = 0.60 * f_exx * k_ds
    phi_weld = 0.75 * f_nw * (0.7071067811865476 * weld_w * weld_l) if (weld_w > 0 and weld_l > 0) else 0.0

    if demand_brg is not None and demand_brg > phi_brg + 1e-9:
        errors.append(f"AISC_J3_11_BEARING_FAIL: demand={demand_brg:.2f} > phiRn={phi_brg:.2f}")
    if demand_bs is not None and demand_bs > phi_bs + 1e-9:
        errors.append(f"AISC_J4_3_BLOCK_SHEAR_FAIL: demand={demand_bs:.2f} > phiRn={phi_bs:.2f}")
    if demand_weld is not None and demand_weld > phi_weld + 1e-9:
        errors.append(f"AISC_J2_4_WELD_FAIL: demand={demand_weld:.2f} > phiRn={phi_weld:.2f}")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "phi_brg": round(phi_brg, 3),
        "phi_bs": round(phi_bs, 3),
        "k_ds": round(k_ds, 4),
        "f_nw": round(f_nw, 3),
        "phi_weld": round(phi_weld, 3),
    }


def verify_aisc_dg1_base_plate(
    pu_kips: float,
    fc_ksi: float,
    fy_ksi: float,
    col_d_in: float,
    col_bf_in: float,
    plate_b_in: float,
    plate_n_in: float,
    *,
    a2_over_a1: float = 1.0,
    provided_t_in: float | None = None,
) -> dict[str, Any]:
    """Verify AISC Design Guide 1 (3rd Ed., 2024) concentric steel column base plate."""
    errors: list[str] = []
    if fc_ksi > 25.0:
        errors.append(f"DG1_FC_PSI_INSTEAD_OF_KSI_TRAP: fc_ksi={fc_ksi} looks like psi instead of ksi.")
        return {"pass": False, "errors": errors}

    a1 = plate_b_in * plate_n_in
    confinement = min(math.sqrt(max(1.0, a2_over_a1)), 2.0)
    phi_pp = 0.65 * 0.85 * fc_ksi * a1 * confinement

    if pu_kips > phi_pp + 1e-9:
        errors.append(f"DG1_CONCRETE_BEARING_FAIL: Pu={pu_kips:.1f} k > phiPp={phi_pp:.1f} k")

    m = (plate_n_in - 0.95 * col_d_in) / 2.0
    n = (plate_b_in - 0.80 * col_bf_in) / 2.0
    n_prime = math.sqrt(col_d_in * col_bf_in) / 4.0
    x_val = (4.0 * col_d_in * col_bf_in / ((col_d_in + col_bf_in) ** 2)) * (pu_kips / max(phi_pp, 1e-9))
    lam = min(1.0, (2.0 * math.sqrt(max(0.0, x_val))) / (1.0 + math.sqrt(max(0.0, 1.0 - x_val))))
    ell = max(m, n, lam * n_prime)
    t_min = ell * math.sqrt((2.0 * pu_kips) / (0.90 * fy_ksi * a1))

    if provided_t_in is not None and provided_t_in + 1e-9 < t_min:
        errors.append(f"DG1_PLATE_THICKNESS_FAIL: provided t={provided_t_in:.3f} in < t_min={t_min:.3f} in")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "phi_pp_k": round(phi_pp, 2),
        "m_in": round(m, 3),
        "n_in": round(n, 3),
        "n_prime_in": round(n_prime, 3),
        "x_val": round(x_val, 4),
        "lambda": round(lam, 4),
        "ell_in": round(ell, 3),
        "t_min_in": round(t_min, 3),
    }


# =============================================================================
# 3. ISOLATED PRE-FINISH SANDBOX, STRICT JSON/MAGIC BYTES & RETRACE GATE
# =============================================================================

def _reject_non_finite(token: str) -> Any:
    raise ValueError(f"Non-finite JSON constant rejected: {token}")


def verify_deliverable_isolated(
    *,
    script_source: str | None = None,
    expected_files: dict[str, str] | None = None,
    strict_json_paths: list[str] | None = None,
    metrics: dict[str, float] | None = None,
    baseline_metrics: dict[str, tuple[float, str, float]] | None = None,
    retrace_contract: dict[str, Any] | None = None,
    timeout_s: float = 10.0,
) -> dict[str, Any]:
    """Isolated pre-finish deliverable runner & regression/RETRACE audit gate.

    - Executes optional `script_source` inside a clean temp dir via `python3 -I` (no cwd/user-site bleed).
    - Validates binary magic bytes (`png`, `pdf`, `xlsx`, `docx`, `pptx`, `zip`).
    - Strictly parses JSON artifacts rejecting `NaN`/`Infinity`/`-Infinity`.
    - Enforces baseline metric regression gates: `{metric: (baseline, 'higher'|'lower', tol)}`.
    - Validates Control-Gated Invariant + RETRACE bidirectional reconstruction verdict:
      requires `positive_control_passed=True` and `backward_match=True` (rejects fail-open I5).
    """
    errors: list[str] = []
    stdout_tail = ""

    with tempfile.TemporaryDirectory(prefix="apex_w35_iso_") as tmpdir:
        work = pathlib.Path(tmpdir)
        if script_source is not None:
            script_path = work / "deliverable_entry.py"
            script_path.write_text(script_source, encoding="utf-8")
            env = {
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "HOME": tmpdir,
                "TMPDIR": tmpdir,
                "PYTHONDONTWRITEBYTECODE": "1",
            }
            try:
                proc = subprocess.run(
                    [sys.executable, "-I", str(script_path)],
                    cwd=tmpdir,
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=timeout_s,
                )
                stdout_tail = proc.stdout[-400:]
                if proc.returncode != 0:
                    errors.append(f"ISOLATED_RUN_FAILED: rc={proc.returncode} stderr={proc.stderr.strip()[:200]}")
            except subprocess.TimeoutExpired:
                errors.append(f"ISOLATED_RUN_TIMEOUT: exceeded {timeout_s}s")

        if expected_files:
            for rel_path, kind in expected_files.items():
                p = pathlib.Path(rel_path) if pathlib.Path(rel_path).is_absolute() else (work / rel_path)
                if not p.is_file() or p.stat().st_size == 0:
                    errors.append(f"MISSING_OR_EMPTY_ARTIFACT: {rel_path}")
                    continue
                sig = MAGIC_BYTES.get(kind.lower())
                if sig is not None:
                    head = p.read_bytes()[: len(sig)]
                    if head != sig:
                        errors.append(f"MAGIC_BYTES_MISMATCH: {rel_path} expected {kind} signature {sig!r}, got {head!r}")

        if strict_json_paths:
            for rel_path in strict_json_paths:
                p = pathlib.Path(rel_path) if pathlib.Path(rel_path).is_absolute() else (work / rel_path)
                if not p.is_file():
                    errors.append(f"MISSING_JSON_ARTIFACT: {rel_path}")
                    continue
                try:
                    json.loads(p.read_text(encoding="utf-8"), parse_constant=_reject_non_finite)
                except ValueError as exc:
                    errors.append(f"STRICT_JSON_REJECTED: {rel_path}: {exc}")

    if metrics is not None and baseline_metrics is not None:
        for key, (base_val, direction, tol) in baseline_metrics.items():
            if key not in metrics:
                errors.append(f"MISSING_REGRESSION_METRIC: {key}")
                continue
            cur = metrics[key]
            if not math.isfinite(cur):
                errors.append(f"NONFINITE_METRIC: {key}={cur}")
                continue
            if direction == "higher" and cur < base_val - tol:
                errors.append(f"METRIC_REGRESSION_LOWER: {key}={cur:.4f} < baseline {base_val:.4f} - {tol}")
            elif direction == "lower" and cur > base_val + tol:
                errors.append(f"METRIC_REGRESSION_HIGHER: {key}={cur:.4f} > baseline {base_val:.4f} + {tol}")

    if retrace_contract is not None:
        if not retrace_contract.get("positive_control_passed", False):
            errors.append("CONTROL_GATE_INCONCLUSIVE: positive control did not fire (BenchShield I5 fail-open blocked)")
        if not retrace_contract.get("backward_match", False):
            errors.append("RETRACE_BACKWARD_DIVERGENCE: independent backward reconstruction contradicted deliverable")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "stdout_tail": stdout_tail.strip(),
    }


# =============================================================================
# SELFTEST SUITE
# =============================================================================

def _run_selftests() -> None:
    # 1. Transformer I_sc benchmarks (Eaton + Dreiym + silent traps)
    r1 = verify_transformer_short_circuit(1500, 480, 3.5, z_tol_factor=0.90, motor_fla_sum=1804.3, claimed_isc_a=64494.0)
    assert r1["pass"] and abs(r1["i_sc_total_a"] - 64494.0) < 2.0, r1

    r1_fin = verify_transformer_short_circuit(1500, 480, 5.75, utility_mva_sc=500.0, claimed_isc_a=29821.8)
    assert r1_fin["pass"] and abs(r1_fin["i_sc_total_a"] - 29821.8) < 1.0, r1_fin

    r1_trap_pu = verify_transformer_short_circuit(1500, 480, 0.0575)
    assert not r1_trap_pu["pass"] and any("Z_PCT_PU_UNIT_TRAP" in e for e in r1_trap_pu["errors"]), r1_trap_pu

    r1_trap_ka = verify_transformer_short_circuit(1500, 480, 5.75, utility_mva_sc=500.0, claimed_isc_a=29.82)
    assert not r1_trap_ka["pass"] and any("ISC_KA_VS_A_1000X_TRAP" in e for e in r1_trap_ka["errors"]), r1_trap_ka

    # 2. NEC 450.3(B) benchmarks
    n1 = verify_nec_450_3b_ocpd(45, 480, 208, mode="primary_and_secondary", claimed_pri_a=125, claimed_sec_a=175)
    assert n1["pass"] and n1["max_pri_a"] == 125 and n1["max_sec_a"] == 175, n1
    n1_bad = verify_nec_450_3b_ocpd(45, 480, 208, mode="primary_and_secondary", claimed_pri_a=150, claimed_sec_a=175)
    assert not n1_bad["pass"] and any("NEC_450_3B_PRI_OVERSIZED" in e for e in n1_bad["errors"]), n1_bad

    # 3. IEEE C57.110 K-factor benchmark
    k1 = verify_ieee_c57_110_kfactor({1: 100, 5: 30, 7: 15, 11: 8, 13: 5}, p_ec_r=0.10, claimed_k_rating=9, claimed_i_max_pu=0.858)
    assert k1["pass"] and abs(k1["f_hl_k_factor"] - 4.949) < 0.01 and k1["required_k_rating"] == 9, k1
    k1_bad = verify_ieee_c57_110_kfactor({1: 100, 5: 30, 7: 15, 11: 8, 13: 5}, p_ec_r=0.10, claimed_k_rating=5)
    assert not k1_bad["pass"] and any("NONSTANDARD_UL_K_RATING" in e for e in k1_bad["errors"]), k1_bad

    # 4. Generator step-load benchmark (Multiquip 100 hp Code G = 629 skVA)
    g1 = verify_generator_step_load(629.0, 500.0, xd_prime_pu=0.17, iso_class="G2")
    assert g1["pass"] and abs(g1["transient_dip_pct"] - 17.62) < 0.05, g1
    g1_g3_fail = verify_generator_step_load(629.0, 500.0, xd_prime_pu=0.17, iso_class="G3")
    assert not g1_g3_fail["pass"] and any("ISO8528_VDIP_EXCEEDED" in e for e in g1_g3_fail["errors"]), g1_g3_fail

    # 5. ACI 318-19/25 concrete anchor benchmark (single 3/4" F1554 Gr.36 + psi-vs-ksi trap)
    a1 = verify_aci318_concrete_anchor(0.75, 0.334, 58.0, 6.0, 4000.0, 0.911, 12.0, 12.0, 12.0, 9.0, 4.0)
    assert a1["pass"] and abs(a1["phi_nn_k"] - 14.53) < 0.05 and abs(a1["phi_vn_k"] - 7.56) < 0.05, a1
    a1_trap = verify_aci318_concrete_anchor(0.75, 0.334, 58.0, 6.0, 4.0, 0.911, 12.0, 12.0, 12.0, 9.0, 4.0)
    assert not a1_trap["pass"] and any("ACI318_SQRT_FC_KSI_TRAP" in e for e in a1_trap["errors"]), a1_trap

    # 6. AISC 360-22 Ch. J benchmark (M20 bearing/tearout + 5/16" E70XX transverse fillet weld)
    c1 = verify_aisc360_22_connection(
        bolt_d=20.0, hole_dh=22.0, plate_t=10.0, plate_fu=0.400, plate_fy=0.250,
        lc_clear=24.0, agv=1000.0, anv=780.0, ant=300.0,
        weld_w=0.3125, weld_l=4.0, f_exx=70.0, weld_theta_deg=90.0,
    )
    assert c1["pass"] and abs(c1["phi_brg"] - 86.4) < 0.1 and abs(c1["phi_weld"] - 41.76) < 0.05, c1

    # 7. AISC DG1 base plate benchmark (Pu=300k, f'c=4ksi, Fy=36ksi, 10x10 col, 14x14 plate -> t_min=0.922 in)
    b1 = verify_aisc_dg1_base_plate(300.0, 4.0, 36.0, 10.0, 10.0, 14.0, 14.0, provided_t_in=1.0)
    assert b1["pass"] and abs(b1["t_min_in"] - 0.922) < 0.005, b1
    b1_fail = verify_aisc_dg1_base_plate(300.0, 4.0, 36.0, 10.0, 10.0, 14.0, 14.0, provided_t_in=0.75)
    assert not b1_fail["pass"] and any("DG1_PLATE_THICKNESS_FAIL" in e for e in b1_fail["errors"]), b1_fail

    # 8. Isolated sandbox + strict JSON + PNG magic bytes + regression + RETRACE contract
    ok_script = (
        "import json, pathlib\n"
        "pathlib.Path('out.json').write_text(json.dumps({'score': 0.72}))\n"
        "pathlib.Path('plot.png').write_bytes(b'\\x89PNG\\r\\n\\x1a\\n' + b'0'*16)\n"
    )
    s_ok = verify_deliverable_isolated(
        script_source=ok_script,
        expected_files={"plot.png": "png", "out.json": "json"},
        strict_json_paths=["out.json"],
        metrics={"score": 0.72},
        baseline_metrics={"score": (0.70, "higher", 0.005)},
        retrace_contract={"positive_control_passed": True, "backward_match": True},
    )
    assert s_ok["pass"], s_ok

    bad_script = "import pathlib\npathlib.Path('out.json').write_text('{\"score\": NaN}')\npathlib.Path('plot.png').write_bytes(b'NOT_A_PNG')\n"
    s_bad = verify_deliverable_isolated(
        script_source=bad_script,
        expected_files={"plot.png": "png"},
        strict_json_paths=["out.json"],
        retrace_contract={"positive_control_passed": False, "backward_match": True},
    )
    assert not s_bad["pass"] and len(s_bad["errors"]) == 3, s_bad

    print(
        f"WAVE35_SELFTEST PASS: isc_total_a={r1['i_sc_total_a']}, nec450_pri_sec=({n1['max_pri_a']},{n1['max_sec_a']}), "
        f"k_factor={k1['f_hl_k_factor']}, gen_dip_pct={g1['transient_dip_pct']}, "
        f"aci_phiNn_k={a1['phi_nn_k']}, aisc_weld_90_k={c1['phi_weld']}, dg1_tmin_in={b1['t_min_in']}, "
        f"iso_sandbox_caught={len(s_bad['errors'])}"
    )


if __name__ == "__main__":
    _run_selftests()
