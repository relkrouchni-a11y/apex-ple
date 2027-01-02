"""
APEX-HERMES v10.94 (Wave 107) — Deterministic Engineering & Conformal Thinking Guards.

Non-Kaggle primary sources integrated:
  1. ASCE/SEI 7-22 Chapters 26 & 30 Wind Loads:
     - Eq. 26.10-1 velocity pressure q_z = 0.00256 * K_z * K_zt * K_e * V^2 (K_d moved OUT
       of q_z into design pressure equations vs. ASCE 7-16; updated K_z = 2.41*(z/z_g)^(2/alpha)).
     - Ch. 30 Low-Rise C&C Eq. 30.3-1 p = q_h * K_d * [(GC_p) - (GC_pi)] with >=16 psf floor,
       Zone 3/2/1/1' separation, Table C30.3-2 log-linear GC_p interpolation, and GC_pi
       (+-0.18 enclosed vs +-0.55 partially enclosed).
  2. IEEE Std C57.110-2018 Harmonic Transformer Derating & UL K-Factor:
     - Exact F_HL (h^2), F_HL-STR (h^0.8), and K = F_HL * (I_rms / I_R)^2 separation.
     - Full liquid-immersed I_max(pu) with P_EC-R + P_OSL-R and dry-type simplified form,
       blocking partial-load K-for-F_HL substitution, THD-only derating, and P_EC-R confusion.
  3. Conformal Thinking: Risk Control for Reasoning on a Compute Budget
     (Wang et al., JHU & Apple, ICML 2026, arXiv:2602.03814v2):
     - Dynamic squeezed-sigmoid dual-exit schedule (Eqs. 5, 12-13) + Hoeffding UCB
       finite-sample risk gate with grid union bound (Eq. 24, App. B.3).
     - Lower-threshold FPR preservation guard (App. C, Eqs. 25-28: p_i >= p_c iff FPR_new <= FPR).

100% Python stdlib — zero external dependencies.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. ASCE 7-22 §26.10 — Velocity Pressure q_z (K_d Removed) & Updated K_z
# ---------------------------------------------------------------------------

_ASCE722_EXP_PARAMS: Dict[str, Tuple[float, float]] = {
    "B": (7.5, 3280.0),
    "C": (9.8, 2460.0),
    "D": (11.5, 1935.0),
}


def verify_asce722_velocity_pressure(
    z_ft: float,
    exposure: str,
    V_mph: float,
    z_elev_ft: float = 0.0,
    K_1: float = 0.0,
    K_2: float = 0.0,
    K_3: float = 0.0,
    K_zt_override: Optional[float] = None,
    claimed_K_z: Optional[float] = None,
    claimed_K_e: Optional[float] = None,
    claimed_K_zt: Optional[float] = None,
    claimed_q_z_psf: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Verify ASCE 7-22 Eq. 26.10-1 velocity pressure q_z (without K_d) and updated K_z."""
    errors: List[str] = []
    exp_key = exposure.strip().upper()
    if exp_key not in _ASCE722_EXP_PARAMS or z_ft <= 0 or V_mph <= 0:
        return {"pass": False, "errors": ["ASCE722_QZ_INVALID_INPUTS"]}

    alpha, z_g = _ASCE722_EXP_PARAMS[exp_key]
    z_eff = max(15.0, min(z_ft, z_g))
    K_z = 2.41 * ((z_eff / z_g) ** (2.0 / alpha))
    K_e = math.exp(-0.0000362 * z_elev_ft) if z_elev_ft >= 0.0 else 1.0
    K_zt = (
        float(K_zt_override)
        if K_zt_override is not None
        else ((1.0 + K_1 * K_2 * K_3) ** 2)
    )
    if K_zt < 1.0 - 1e-9:
        return {"pass": False, "errors": ["ASCE722_KZT_BELOW_ONE"]}

    # ASCE 7-22 Eq. 26.10-1: K_d is intentionally EXCLUDED from q_z
    q_z = 0.00256 * K_z * K_zt * K_e * (V_mph ** 2)

    if claimed_K_z is not None and abs(claimed_K_z - K_z) / max(K_z, 1e-9) > tol_rel:
        errors.append(
            f"ASCE722_KZ_MISMATCH: claimed K_z={claimed_K_z:.4f} vs ASCE 7-22 exact "
            f"K_z=2.41*(z/z_g)^(2/alpha)={K_z:.4f} (Exp {exp_key}: alpha={alpha}, z_g={z_g:.0f} ft)"
        )
    if claimed_K_e is not None and abs(claimed_K_e - K_e) / max(K_e, 1e-9) > tol_rel:
        errors.append(
            f"ASCE722_KE_MISMATCH: claimed K_e={claimed_K_e:.5f} vs exact exp(-3.62e-5*z_elev)={K_e:.5f}"
        )
    if claimed_K_zt is not None and abs(claimed_K_zt - K_zt) / max(K_zt, 1e-9) > tol_rel:
        errors.append(
            f"ASCE722_KZT_MISMATCH: claimed K_zt={claimed_K_zt:.4f} vs exact (1+K1*K2*K3)^2={K_zt:.4f}"
        )
    if claimed_q_z_psf is not None and abs(claimed_q_z_psf - q_z) / max(q_z, 1e-9) > tol_rel:
        errors.append(
            f"ASCE722_QZ_MISMATCH: claimed q_z={claimed_q_z_psf:.3f} psf vs ASCE 7-22 exact "
            f"q_z={q_z:.3f} psf (NOTE: K_d was removed from q_z in ASCE 7-22; rel_err={(claimed_q_z_psf - q_z)/q_z:+.2%})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "exposure": exp_key,
        "K_z": round(K_z, 4),
        "K_e": round(K_e, 5),
        "K_zt": round(K_zt, 4),
        "q_z_psf": round(q_z, 4),
    }


# ---------------------------------------------------------------------------
# 2. ASCE 7-22 Ch. 30 — Low-Rise C&C Roof Uplift (Eq. 30.3-1, Log-Linear GC_p)
# ---------------------------------------------------------------------------

_GCPI_BY_ENCLOSURE: Dict[str, float] = {
    "enclosed": 0.18,
    "partially_open": 0.18,
    "partially_enclosed": 0.55,
    "open": 0.00,
}


def verify_asce722_cc_roof_uplift(
    q_h_psf: float,
    zone: str,
    A_e_ft2: float,
    enclosure: str = "enclosed",
    K_d: float = 0.85,
    parapet_ge_3ft: bool = False,
    claimed_GC_p: Optional[float] = None,
    claimed_GC_pi: Optional[float] = None,
    claimed_p_psf: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Verify ASCE 7-22 Ch. 30 Eq. 30.3-1 flat/low-slope (<=7 deg) C&C roof uplift."""
    errors: List[str] = []
    enc_key = enclosure.strip().lower().replace(" ", "_").replace("-", "_")
    zone_key = zone.strip().lower().replace("′", "'")
    if q_h_psf <= 0 or A_e_ft2 <= 0 or K_d <= 0 or enc_key not in _GCPI_BY_ENCLOSURE:
        return {"pass": False, "errors": ["ASCE722_CC_INVALID_INPUTS"]}

    eff_zone = "2" if (zone_key == "3" and parapet_ge_3ft) else zone_key
    A_clamped = max(10.0, min(500.0, A_e_ft2))

    if eff_zone == "3":
        GC_p = -4.4360 + 1.2360 * math.log10(A_clamped)
    elif eff_zone == "2":
        GC_p = -3.0063 + 0.7063 * math.log10(A_clamped)
    elif eff_zone == "1":
        if A_e_ft2 > 10.0 + 1e-9:
            return {"pass": False, "errors": ["ASCE722_CC_ZONE1_ONLY_VALIDATED_AT_LE_10FT2"]}
        GC_p = -1.70
    elif eff_zone in ("1'", "1p"):
        if A_e_ft2 > 10.0 + 1e-9:
            return {"pass": False, "errors": ["ASCE722_CC_ZONE1P_ONLY_VALIDATED_AT_LE_10FT2"]}
        GC_p = -0.90
    else:
        return {"pass": False, "errors": [f"ASCE722_CC_UNKNOWN_ZONE:{zone}"]}

    GC_pi = _GCPI_BY_ENCLOSURE[enc_key]
    p_raw = q_h_psf * K_d * (GC_p - GC_pi)
    p_design = min(p_raw, -16.0) if p_raw < 0 else max(p_raw, 16.0)

    if claimed_GC_p is not None and abs(claimed_GC_p - GC_p) / max(abs(GC_p), 1e-9) > tol_rel:
        errors.append(
            f"ASCE722_CC_GCP_MISMATCH: claimed GC_p={claimed_GC_p:.4f} vs exact ASCE 7-22 "
            f"Fig. 30.3-2A Zone {eff_zone} log-linear GC_p={GC_p:.4f} at A_e={A_e_ft2:.1f} ft^2"
        )
    if claimed_GC_pi is not None and abs(abs(claimed_GC_pi) - GC_pi) > 0.01:
        errors.append(
            f"ASCE722_CC_GCPI_MISMATCH: claimed |GC_pi|={abs(claimed_GC_pi):.2f} vs Table 26.13-1 "
            f"exact |GC_pi|={GC_pi:.2f} for enclosure={enc_key}"
        )
    if claimed_p_psf is not None and abs(claimed_p_psf - p_design) / max(abs(p_design), 1e-9) > tol_rel:
        errors.append(
            f"ASCE722_CC_PRESSURE_MISMATCH: claimed p={claimed_p_psf:.2f} psf vs exact "
            f"Eq. 30.3-1 p={p_design:.2f} psf (rel_err={(claimed_p_psf - p_design)/p_design:+.2%}; "
            f"check single K_d, Zone {eff_zone} GC_p, and {enc_key} GC_pi)"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "effective_zone": eff_zone,
        "GC_p": round(GC_p, 4),
        "GC_pi_uplift": GC_pi,
        "p_design_psf": round(p_design, 4),
    }


# ---------------------------------------------------------------------------
# 3. IEEE Std C57.110-2018 — Harmonic Loss Factors (F_HL, F_HL-STR, UL K-Factor)
# ---------------------------------------------------------------------------

def verify_ieee_c57110_harmonic_factors(
    harmonics: Dict[int, float],
    I_rms_over_I_R: float = 1.0,
    claimed_F_HL: Optional[float] = None,
    claimed_F_HL_STR: Optional[float] = None,
    claimed_K_factor: Optional[float] = None,
    claimed_THD_pct: Optional[float] = None,
    tol_rel: float = 0.015,
) -> Dict[str, Any]:
    """Verify IEEE C57.110-2018 F_HL (h^2), F_HL-STR (h^0.8), THD, and UL K-factor."""
    errors: List[str] = []
    if not harmonics or 1 not in harmonics or harmonics[1] <= 0 or I_rms_over_I_R <= 0:
        return {"pass": False, "errors": ["C57110_FACTORS_INVALID_INPUTS"]}

    I1 = float(harmonics[1])
    sum_sq = 0.0
    sum_h2 = 0.0
    sum_h08 = 0.0
    for h, I_h in harmonics.items():
        if h < 1 or I_h < 0:
            return {"pass": False, "errors": ["C57110_INVALID_HARMONIC_ENTRY"]}
        r2 = (float(I_h) / I1) ** 2
        sum_sq += r2
        sum_h2 += r2 * (h ** 2)
        sum_h08 += r2 * (h ** 0.8)

    F_HL = sum_h2 / sum_sq
    F_HL_STR = sum_h08 / sum_sq
    K_factor = F_HL * (I_rms_over_I_R ** 2)
    THD_pct = 100.0 * math.sqrt(max(sum_sq - 1.0, 0.0))

    if claimed_F_HL is not None and abs(claimed_F_HL - F_HL) / max(F_HL, 1e-9) > tol_rel:
        errors.append(
            f"C57110_FHL_MISMATCH: claimed F_HL={claimed_F_HL:.4f} vs exact F_HL={F_HL:.4f} "
            f"(note: K={K_factor:.4f} equals F_HL ONLY at I_rms=I_R)"
        )
    if (
        claimed_F_HL_STR is not None
        and abs(claimed_F_HL_STR - F_HL_STR) / max(F_HL_STR, 1e-9) > tol_rel
    ):
        errors.append(
            f"C57110_FHL_STR_MISMATCH: claimed F_HL-STR={claimed_F_HL_STR:.4f} vs exact "
            f"h^0.8 weighted F_HL-STR={F_HL_STR:.4f}"
        )
    if (
        claimed_K_factor is not None
        and abs(claimed_K_factor - K_factor) / max(K_factor, 1e-9) > tol_rel
    ):
        errors.append(
            f"C57110_KFACTOR_MISMATCH: claimed K={claimed_K_factor:.4f} vs exact "
            f"K=F_HL*(I_rms/I_R)^2={K_factor:.4f}"
        )
    if (
        claimed_THD_pct is not None
        and abs(claimed_THD_pct - THD_pct) / max(THD_pct, 1e-6) > tol_rel
    ):
        errors.append(
            f"C57110_THD_MISMATCH: claimed THD={claimed_THD_pct:.2f}% vs exact THD={THD_pct:.2f}%"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "I_rms_over_I1": round(math.sqrt(sum_sq), 6),
        "THD_pct": round(THD_pct, 4),
        "F_HL": round(F_HL, 6),
        "F_HL_STR": round(F_HL_STR, 6),
        "K_factor": round(K_factor, 6),
    }


# ---------------------------------------------------------------------------
# 4. IEEE Std C57.110-2018 — Transformer Derating (I_max pu & Derated kVA)
# ---------------------------------------------------------------------------

def verify_ieee_c57110_transformer_derating(
    kVA_rated: float,
    F_HL: float,
    P_EC_R_pu: float,
    F_HL_STR: float = 1.0,
    P_OSL_R_pu: float = 0.0,
    transformer_type: str = "liquid_immersed",
    claimed_I_max_pu: Optional[float] = None,
    claimed_kVA_derated: Optional[float] = None,
    tol_rel: float = 0.015,
) -> Dict[str, Any]:
    """Verify IEEE C57.110-2018 I_max(pu) and derated kVA (blocking K-for-F_HL & THD-only traps)."""
    errors: List[str] = []
    if kVA_rated <= 0 or F_HL < 1.0 - 1e-9 or F_HL_STR < 1.0 - 1e-9 or P_EC_R_pu < 0 or P_OSL_R_pu < 0:
        return {"pass": False, "errors": ["C57110_DERATING_INVALID_INPUTS"]}

    t_type = transformer_type.strip().lower()
    if t_type == "dry_type":
        # Standard simplified C57.110 dry-type form (P_OSL-R omitted or 0)
        num = 1.0 + P_EC_R_pu
        den = 1.0 + F_HL * P_EC_R_pu
    else:
        num = 1.0 + P_EC_R_pu + P_OSL_R_pu
        den = 1.0 + F_HL * P_EC_R_pu + F_HL_STR * P_OSL_R_pu

    I_max_pu = math.sqrt(num / den)
    kVA_derated = I_max_pu * kVA_rated

    if (
        claimed_I_max_pu is not None
        and abs(claimed_I_max_pu - I_max_pu) / max(I_max_pu, 1e-9) > tol_rel
    ):
        errors.append(
            f"C57110_IMAX_MISMATCH: claimed I_max={claimed_I_max_pu:.6f} pu vs exact "
            f"C57.110 I_max={I_max_pu:.6f} pu (rel_err={(claimed_I_max_pu - I_max_pu)/I_max_pu:+.2%}; "
            f"do NOT substitute partial-load K for F_HL or use THD-only 1/sqrt(1+THD^2))"
        )
    if (
        claimed_kVA_derated is not None
        and abs(claimed_kVA_derated - kVA_derated) / max(kVA_derated, 1e-9) > tol_rel
    ):
        errors.append(
            f"C57110_KVA_MISMATCH: claimed derated={claimed_kVA_derated:.2f} kVA vs exact "
            f"{kVA_derated:.2f} kVA (rel_err={(claimed_kVA_derated - kVA_derated)/kVA_derated:+.2%})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "transformer_type": t_type,
        "I_max_pu": round(I_max_pu, 6),
        "kVA_derated": round(kVA_derated, 2),
    }


# ---------------------------------------------------------------------------
# 5. Conformal Thinking (arXiv:2602.03814v2) — Dual-Exit + Hoeffding UCB Gate
# ---------------------------------------------------------------------------

def verify_conformal_thinking_ucb_schedule(
    hat_risk: float,
    epsilon: float,
    delta: float,
    n_cal: int,
    grid_size: int = 1,
    budget_B: float = 8000.0,
    lambda_plus: float = 0.85,
    c_slope: float = 0.001,
    s_center: float = 0.5,
    l_floor: float = 0.05,
    omega_t_eval: Optional[float] = None,
    claimed_lambda_minus: Optional[float] = None,
    claimed_ucb_risk: Optional[float] = None,
    claimed_certified: Optional[bool] = None,
    tol_abs: float = 0.005,
) -> Dict[str, Any]:
    """Verify Conformal Thinking (ICML 2026) squeezed-sigmoid schedule & Hoeffding UCB risk gate."""
    errors: List[str] = []
    if not (0.0 <= hat_risk <= 1.0) or not (0.0 < epsilon <= 1.0) or not (0.0 < delta < 1.0):
        return {"pass": False, "errors": ["CT_UCB_INVALID_RISK_PARAMS"]}
    if n_cal <= 0 or grid_size <= 0 or budget_B <= 0 or c_slope <= 0:
        return {"pass": False, "errors": ["CT_UCB_INVALID_SAMPLE_OR_SCHEDULE"]}
    if not (0.0 <= l_floor < lambda_plus <= 1.0):
        return {"pass": False, "errors": ["CT_UCB_INVALID_EXCLUSIVE_BOUNDS"]}

    ucb_corr = math.sqrt(math.log(grid_size / delta) / (2.0 * n_cal))
    risk_ucb = hat_risk + ucb_corr
    certified = risk_ucb <= epsilon + 1e-12

    u_cap = lambda_plus
    lam_minus = None
    if omega_t_eval is not None:
        z = c_slope * (omega_t_eval - s_center * budget_B)
        # Numerically stable sigmoid
        if z >= 0:
            sig = 1.0 / (1.0 + math.exp(-z))
        else:
            ez = math.exp(z)
            sig = ez / (1.0 + ez)
        lam_minus = (u_cap - l_floor) * sig + l_floor

    if claimed_lambda_minus is not None and lam_minus is not None:
        if abs(claimed_lambda_minus - lam_minus) > tol_abs:
            errors.append(
                f"CT_LAMBDA_MINUS_MISMATCH: claimed lambda_minus={claimed_lambda_minus:.6f} vs exact "
                f"Eqs. 12-13 squeezed-sigmoid={lam_minus:.6f} at omega_t={omega_t_eval}"
            )
    if claimed_ucb_risk is not None and abs(claimed_ucb_risk - risk_ucb) > tol_abs:
        errors.append(
            f"CT_UCB_RISK_MISMATCH: claimed risk_ucb={claimed_ucb_risk:.6f} vs exact "
            f"Eq. 24 Hoeffding UCB={risk_ucb:.6f} (hat_risk={hat_risk:.4f} + corr={ucb_corr:.6f})"
        )
    if claimed_certified is not None and bool(claimed_certified) != certified:
        errors.append(
            f"CT_UCB_CERTIFICATION_MISMATCH: claimed certified={claimed_certified} vs exact "
            f"certified={certified} (risk_ucb={risk_ucb:.6f} vs eps={epsilon:.4f}, n={n_cal}, |G|={grid_size})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "ucb_correction": round(ucb_corr, 6),
        "risk_ucb": round(risk_ucb, 6),
        "certified": certified,
        "lambda_minus": round(lam_minus, 6) if lam_minus is not None else None,
    }


# ---------------------------------------------------------------------------
# 6. Conformal Thinking (arXiv:2602.03814v2) — Lower-Threshold FPR Preservation
# ---------------------------------------------------------------------------

def verify_conformal_thinking_fpr_preservation(
    I_incorrect: float,
    C_correct: float,
    p_i: float,
    p_c: float,
    claimed_FPR_new: Optional[float] = None,
    claimed_preserved: Optional[bool] = None,
    tol_abs: float = 0.005,
) -> Dict[str, Any]:
    """Verify Conformal Thinking App. C Eqs. 25-28: p_i >= p_c iff FPR_new <= FPR."""
    errors: List[str] = []
    if I_incorrect < 0 or C_correct < 0 or (I_incorrect + C_correct) <= 0:
        return {"pass": False, "errors": ["CT_FPR_INVALID_COUNTS"]}
    if not (0.0 <= p_i <= 1.0) or not (0.0 <= p_c <= 1.0):
        return {"pass": False, "errors": ["CT_FPR_INVALID_STOP_RATES"]}

    rem_I = (1.0 - p_i) * I_incorrect
    rem_C = (1.0 - p_c) * C_correct
    if (rem_I + rem_C) <= 0:
        return {"pass": False, "errors": ["CT_FPR_ZERO_REMAINING_MASS"]}

    fpr_base = I_incorrect / (I_incorrect + C_correct)
    fpr_new = rem_I / (rem_I + rem_C)
    preserved = (p_i >= p_c - 1e-12) and (fpr_new <= fpr_base + 1e-12)

    if claimed_FPR_new is not None and abs(claimed_FPR_new - fpr_new) > tol_abs:
        errors.append(
            f"CT_FPR_NEW_MISMATCH: claimed FPR_new={claimed_FPR_new:.6f} vs exact "
            f"App. C Eq. 26 FPR_new={fpr_new:.6f} (base FPR={fpr_base:.6f})"
        )
    if claimed_preserved is not None and bool(claimed_preserved) != preserved:
        errors.append(
            f"CT_FPR_PRESERVATION_VIOLATION: claimed preserved={claimed_preserved} vs exact "
            f"preserved={preserved} (p_i={p_i:.3f} vs p_c={p_c:.3f}; FPR {fpr_base:.4f} -> {fpr_new:.4f})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "FPR_base": round(fpr_base, 6),
        "FPR_new": round(fpr_new, 6),
        "delta_FPR_pp": round(100.0 * (fpr_new - fpr_base), 4),
        "guarantee_preserved": preserved,
    }


# ---------------------------------------------------------------------------
# 7. Repair-Prompt Hint Builder (serve.py integration)
# ---------------------------------------------------------------------------

def build_w107_asce722_c57110_conformal_hint(findings: Any) -> str:
    """Emit concise domain-specific repair guidance when Wave 107 findings trigger."""
    blob = str(findings).lower()
    hints: List[str] = []
    if any(k in blob for k in ("asce722", "q_z", "gc_p", "gc_pi", "k_d", "uplift", "cladding")):
        hints.append(
            "ASCE 7-22 Ch.26/30: K_d is REMOVED from q_z=0.00256*K_z*K_zt*K_e*V^2 and applied ONCE in "
            "p=q_h*K_d*(GC_p-GC_pi) (|p|>=16 psf); use updated K_z=2.41*(z/z_g)^(2/alpha), log-linear Zone 2/3 GC_p, "
            "and GC_pi=+-0.55 for partially enclosed buildings."
        )
    if any(k in blob for k in ("c57110", "f_hl", "kfactor", "k_factor", "harmonic", "derating", "p_ec")):
        hints.append(
            "IEEE C57.110-2018: Use F_HL (h^2) and F_HL-STR (h^0.8) in I_max=sqrt((1+P_EC-R+P_OSL-R)/(1+F_HL*P_EC-R+F_HL-STR*P_OSL-R)); "
            "never substitute partial-load UL K-factor for F_HL or use THD-only 1/sqrt(1+THD^2)."
        )
    if any(k in blob for k in ("ct_ucb", "ct_fpr", "conformal", "lambda_minus", "fpr_new")):
        hints.append(
            "Conformal Thinking (arXiv:2602.03814v2): Require Hoeffding UCB hat_risk+sqrt(ln(|G|/delta)/(2n))<=eps "
            "(not naive CV) and enforce p_i>=p_c so lower-threshold abstention never inflates upper FPR."
        )
    return " | ".join(hints) if hints else "OK"


# ---------------------------------------------------------------------------
# 8. Deterministic 12/12 Selftest Suite (6 PASS + 6 Sabotage Traps)
# ---------------------------------------------------------------------------

def run_wave107_selftest() -> Dict[str, Any]:
    """Run 12 deterministic unit tests (6 valid PASS + 6 sabotage FAIL catches)."""
    checks: Dict[str, bool] = {}

    # 1. ASCE 7-22 q_z PASS (h=25 ft, Exp C, V=120 mph, elev=500 ft -> K_h=0.9447, K_e=0.98206, q_h=34.1999 psf)
    r1 = verify_asce722_velocity_pressure(
        z_ft=25.0, exposure="C", V_mph=120.0, z_elev_ft=500.0,
        claimed_K_z=0.9447, claimed_K_e=0.98206, claimed_K_zt=1.0, claimed_q_z_psf=34.1999,
    )
    checks["T01_asce722_qz_pass"] = r1["pass"]

    # 2. ASCE 7-22 q_z SABOTAGE (legacy ASCE 7-16 K_d=0.85 left inside q_h -> 29.0699 psf, -15%)
    r2 = verify_asce722_velocity_pressure(
        z_ft=25.0, exposure="C", V_mph=120.0, z_elev_ft=500.0,
        claimed_q_z_psf=29.0699,
    )
    checks["T02_asce722_qz_kd_sabotage_caught"] = (not r2["pass"]) and any("ASCE722_QZ_MISMATCH" in e for e in r2["errors"])

    # 3. ASCE 7-22 Ch. 30 C&C PASS (Zone 3 corner, A_e=10 ft^2, enclosed -> GC_p=-3.20, p=-98.26 psf)
    r3 = verify_asce722_cc_roof_uplift(
        q_h_psf=34.1999, zone="3", A_e_ft2=10.0, enclosure="enclosed", K_d=0.85,
        claimed_GC_p=-3.20, claimed_GC_pi=0.18, claimed_p_psf=-98.26,
    )
    checks["T03_asce722_cc_zone3_pass"] = r3["pass"]

    # 4. ASCE 7-22 Ch. 30 C&C SABOTAGE (MWFRS/Zone 1 GC_p + enclosed GC_pi on partially enclosed + wrong linear A_e=50)
    r4 = verify_asce722_cc_roof_uplift(
        q_h_psf=34.1999, zone="3", A_e_ft2=50.0, enclosure="partially_enclosed", K_d=0.85,
        claimed_GC_p=-3.0286, claimed_GC_pi=0.18, claimed_p_psf=-54.65,
    )
    checks["T04_asce722_cc_zone3_sabotage_caught"] = (
        (not r4["pass"])
        and any("ASCE722_CC_GCP_MISMATCH" in e for e in r4["errors"])
        and any("ASCE722_CC_GCPI_MISMATCH" in e for e in r4["errors"])
        and any("ASCE722_CC_PRESSURE_MISMATCH" in e for e in r4["errors"])
    )

    # 5. IEEE C57.110 Factors PASS (6-pulse VFD spectrum at 0.70 pu load -> F_HL=4.2451, F_HL-STR=1.2236, K=2.0801)
    vfd_spectrum = {1: 1.0, 5: 0.22, 7: 0.11, 11: 0.07, 13: 0.055, 17: 0.035, 19: 0.028}
    r5 = verify_ieee_c57110_harmonic_factors(
        harmonics=vfd_spectrum, I_rms_over_I_R=0.70,
        claimed_F_HL=4.245076, claimed_F_HL_STR=1.223601,
        claimed_K_factor=2.080087, claimed_THD_pct=26.5394,
    )
    checks["T05_c57110_factors_pass"] = r5["pass"]

    # 6. IEEE C57.110 Factors SABOTAGE (confusing partial-load K=2.0801 with F_HL=4.2451)
    r6 = verify_ieee_c57110_harmonic_factors(
        harmonics=vfd_spectrum, I_rms_over_I_R=0.70,
        claimed_F_HL=2.080087, claimed_F_HL_STR=4.245076,
    )
    checks["T06_c57110_k_for_fhl_sabotage_caught"] = (
        (not r6["pass"])
        and any("C57110_FHL_MISMATCH" in e for e in r6["errors"])
        and any("C57110_FHL_STR_MISMATCH" in e for e in r6["errors"])
    )

    # 7. IEEE C57.110 Derating PASS (1000 kVA liquid-immersed -> I_max=0.928789 pu, 928.79 kVA)
    r7 = verify_ieee_c57110_transformer_derating(
        kVA_rated=1000.0, F_HL=4.245076, P_EC_R_pu=0.0495,
        F_HL_STR=1.223601, P_OSL_R_pu=0.1005, transformer_type="liquid_immersed",
        claimed_I_max_pu=0.928789, claimed_kVA_derated=928.79,
    )
    checks["T07_c57110_derating_pass"] = r7["pass"]

    # 8. IEEE C57.110 Derating SABOTAGE (THD-only 0.96654 pu / 966.54 kVA overestimate on dry-type 878.29 kVA)
    r8 = verify_ieee_c57110_transformer_derating(
        kVA_rated=1000.0, F_HL=4.245076, P_EC_R_pu=0.1005,
        transformer_type="dry_type",
        claimed_I_max_pu=0.966540, claimed_kVA_derated=966.54,
    )
    checks["T08_c57110_thd_only_sabotage_caught"] = (
        (not r8["pass"])
        and any("C57110_IMAX_MISMATCH" in e for e in r8["errors"])
        and any("C57110_KVA_MISMATCH" in e for e in r8["errors"])
    )

    # 9. Conformal Thinking UCB + Schedule PASS (n=600 certifies hat_risk=0.10 <= 0.15; midpoint lambda_minus=0.45)
    r9 = verify_conformal_thinking_ucb_schedule(
        hat_risk=0.10, epsilon=0.15, delta=0.05, n_cal=600, grid_size=1,
        budget_B=8000.0, lambda_plus=0.85, c_slope=0.001, s_center=0.5, l_floor=0.05,
        omega_t_eval=4000.0, claimed_lambda_minus=0.45, claimed_ucb_risk=0.149964, claimed_certified=True,
    )
    checks["T09_ct_ucb_schedule_pass"] = r9["pass"]

    # 10. Conformal Thinking UCB SABOTAGE (Naive CV mirage at n=40, |G|=10 -> UCB=0.35735 > 0.15, falsely certified)
    r10 = verify_conformal_thinking_ucb_schedule(
        hat_risk=0.10, epsilon=0.15, delta=0.05, n_cal=40, grid_size=10,
        claimed_ucb_risk=0.10, claimed_certified=True,
    )
    checks["T10_ct_naive_cv_sabotage_caught"] = (
        (not r10["pass"])
        and any("CT_UCB_RISK_MISMATCH" in e for e in r10["errors"])
        and any("CT_UCB_CERTIFICATION_MISMATCH" in e for e in r10["errors"])
    )

    # 11. Conformal Thinking FPR Preservation PASS (I=20, C=80, p_i=0.70 >= p_c=0.10 -> FPR_new=0.076923, preserved=True)
    r11 = verify_conformal_thinking_fpr_preservation(
        I_incorrect=20.0, C_correct=80.0, p_i=0.70, p_c=0.10,
        claimed_FPR_new=0.076923, claimed_preserved=True,
    )
    checks["T11_ct_fpr_preservation_pass"] = r11["pass"]

    # 12. Conformal Thinking FPR Preservation SABOTAGE (p_i=0.10 < p_c=0.40 -> FPR inflates 0.20->0.2727, falsely preserved)
    r12 = verify_conformal_thinking_fpr_preservation(
        I_incorrect=20.0, C_correct=80.0, p_i=0.10, p_c=0.40,
        claimed_FPR_new=0.20, claimed_preserved=True,
    )
    checks["T12_ct_fpr_inflation_sabotage_caught"] = (
        (not r12["pass"])
        and any("CT_FPR_NEW_MISMATCH" in e for e in r12["errors"])
        and any("CT_FPR_PRESERVATION_VIOLATION" in e for e in r12["errors"])
    )

    passed = sum(1 for v in checks.values() if v)
    return {
        "wave": "Wave107_v10.94",
        "pass": passed == len(checks),
        "passed": passed,
        "total": len(checks),
        "checks": checks,
    }


if __name__ == "__main__":
    import json
    res = run_wave107_selftest()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["pass"] else 1)
