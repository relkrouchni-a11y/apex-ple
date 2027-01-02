"""
APEX-HERMES v10.102 — Wave 115 Deterministic Verification Guards
Pure-Python stdlib (`math` only) guards targeting 3 non-Kaggle high-leverage domains:
  1. ASCE/SEI 7-22 Chapter 12 Equivalent Lateral Force (ELF) Seismic Procedure:
     - Base shear C_s (§12.8.1.1 Eq. 12.8-3..7: S_DS/(R/I_e), upper S_D1/(T*R/I_e) or
       S_D1*T_L/(T^2*R/I_e), lower max(0.044*S_DS*I_e, 0.01) & 0.5*S_1/(R/I_e) for S_1>=0.6g)
       and vertical distribution C_vx / F_x with interpolated k(T) in [1, 2].
     - Torsional amplification A_x = (delta_max/(1.2*delta_avg))^2 clamped to [1.0, 3.0]
       (§12.8.4.3) and inelastic design story drift delta_x = (C_d*delta_xe)/I_e (§12.8.6,
       catching omitted-I_e and multiplied-by-I_e traps).
  2. NFPA 13 (2022/2025) Automatic Sprinkler Hydraulic Calculations:
     - Hazen-Williams p = 4.52*Q^1.85 / (C^1.85 * d^4.87) (psi/ft) using ASME B36.10M Schedule 40
       actual inside diameters, NFPA 13 C-values (120 wet steel vs 100 dry black/galvanized steel),
       and fitting equivalent-length adjustment (C/120)^1.85 (catching nominal-dia and wet-C traps).
     - Sprinkler K-factor discharge Q = K*sqrt(P) with 7.0 psi minimum operating pressure floor
       (§28.2.4.11.1), multi-head branch walk, and elevation head 0.433*Delta_h.
  3. EvidenceTree (Bacon, Taboga, Larouche, NeurIPS 2026 Workshop, arXiv:2612.02770v1):
     - Asynchronous e-LOND confirmation bar: gamma_i = 6/(pi^2 * i^2), alpha_i = alpha*gamma_i*(K_i+1),
       log E_i >= -ln(alpha_i) (catching illicit inflation of K_i with pending claims).
     - Terminal-factor retention ledger: log E_ledger = fsum(log E^(r)) across all replications
       (blocking retry-reset E <- 1 sabotage that raises false support from 1.70% to 53.98%).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence


# ---------------------------------------------------------------------------
# 1. ASCE 7-22 §12.8.1.1 & §12.8.3: Base Shear C_s & Vertical Distribution
# ---------------------------------------------------------------------------


def verify_asce7_elf_base_shear_cvx(
    S_DS: float,
    S_D1: float,
    S_1: float,
    T_s: float,
    T_L: float,
    R: float,
    I_e: float,
    weights_kips: Sequence[float],
    heights_ft: Sequence[float],
    claimed_C_s: Optional[float] = None,
    claimed_V_kips: Optional[float] = None,
    claimed_roof_F_kips: Optional[float] = None,
    claimed_k: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify ASCE 7-22 §12.8.1.1 Method 2 C_s bounds & §12.8.3 vertical distribution F_x."""
    errors: List[str] = []
    warnings: List[str] = []

    if S_DS <= 0 or S_D1 <= 0 or T_s <= 0 or T_L <= 0 or R <= 0 or I_e <= 0:
        return {"passed": False, "errors": ["Invalid non-positive seismic parameters"], "warnings": []}
    if not weights_kips or len(weights_kips) != len(heights_ft):
        return {"passed": False, "errors": ["weights_kips and heights_ft must be non-empty and equal length"], "warnings": []}

    r_over_ie = R / I_e
    cs_plateau = S_DS / r_over_ie  # Eq. 12.8-3 (ASCE 7-22)
    if T_s <= T_L:
        cs_upper = S_D1 / (T_s * r_over_ie)  # Eq. 12.8-4
    else:
        cs_upper = (S_D1 * T_L) / ((T_s ** 2) * r_over_ie)  # Eq. 12.8-5

    cs_min_base = max(0.044 * S_DS * I_e, 0.01)  # Eq. 12.8-6
    cs_min_s1 = (0.5 * S_1 / r_over_ie) if S_1 >= 0.6 else 0.0  # Eq. 12.8-7
    cs_lower = max(cs_min_base, cs_min_s1)

    C_s = max(cs_lower, min(cs_plateau, cs_upper))
    W_tot = sum(weights_kips)
    V_base = C_s * W_tot

    # Exponent k(T) (§12.8.3)
    if T_s <= 0.5:
        k_exp = 1.0
    elif T_s >= 2.5:
        k_exp = 2.0
    else:
        k_exp = 1.0 + 0.5 * (T_s - 0.5)

    wh_k = [w * (h ** k_exp) for w, h in zip(weights_kips, heights_ft)]
    denom = sum(wh_k)
    C_vx = [v / denom for v in wh_k]
    F_x = [c * V_base for c in C_vx]
    roof_idx = max(range(len(heights_ft)), key=lambda i: heights_ft[i])
    roof_F = F_x[roof_idx]

    # Trap reference: k = 1.0 (forgetting linear interpolation)
    wh_k1 = [w * h for w, h in zip(weights_kips, heights_ft)]
    roof_F_k1_trap = (wh_k1[roof_idx] / sum(wh_k1)) * V_base

    if claimed_k is not None and abs(claimed_k - k_exp) > 0.01:
        errors.append(f"ASCE 7-22 §12.8.3 exponent k mismatch: claimed {claimed_k:.4f} vs exact {k_exp:.4f} (T={T_s:.2f} s).")

    if claimed_C_s is not None and abs(claimed_C_s - C_s) / max(C_s, 1e-9) > rel_tol:
        errors.append(
            f"ASCE 7-22 §12.8.1.1 C_s mismatch: claimed {claimed_C_s:.6f} vs exact {C_s:.6f} "
            f"(plateau={cs_plateau:.5f}, upper={cs_upper:.5f}, lower={cs_lower:.5f})."
        )

    if claimed_V_kips is not None and abs(claimed_V_kips - V_base) / max(V_base, 1e-9) > rel_tol:
        errors.append(f"ASCE 7-22 base shear V mismatch: claimed {claimed_V_kips:.3f} kips vs exact {V_base:.3f} kips.")

    if claimed_roof_F_kips is not None:
        rel_err_rf = abs(claimed_roof_F_kips - roof_F) / max(roof_F, 1e-9)
        if rel_err_rf > rel_tol:
            trap_note = ""
            if k_exp > 1.05 and abs(claimed_roof_F_kips - roof_F_k1_trap) / max(roof_F_k1_trap, 1e-9) <= 0.02:
                trap_note = (
                    f" [TRAP: used k=1.0 instead of interpolated k={k_exp:.3f} -> "
                    f"{(roof_F_k1_trap/roof_F - 1.0)*100:.2f}% error on roof force]"
                )
            errors.append(
                f"ASCE 7-22 roof force F_roof mismatch: claimed {claimed_roof_F_kips:.3f} kips vs exact {roof_F:.3f} kips.{trap_note}"
            )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "C_s": round(C_s, 6),
        "V_base_kips": round(V_base, 4),
        "k_exp": round(k_exp, 4),
        "roof_F_kips": round(roof_F, 4),
        "F_x_kips": [round(f, 4) for f in F_x],
    }


# ---------------------------------------------------------------------------
# 2. ASCE 7-22 §12.8.4.3 Torsional Amplification A_x & §12.8.6 Drift delta_x
# ---------------------------------------------------------------------------

_ASCE7_DRIFT_LIMIT_RATIO = {1: 0.020, 2: 0.020, 3: 0.015, 4: 0.010}


def verify_asce7_torsion_ax_drift(
    delta_max_in: float,
    delta_min_in: float,
    C_d: float,
    I_e: float,
    delta_xe_lower_in: float,
    delta_xe_upper_in: float,
    story_height_in: float,
    risk_category: int = 2,
    claimed_A_x: Optional[float] = None,
    claimed_story_drift_in: Optional[float] = None,
    claimed_drift_pass: Optional[bool] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify ASCE 7-22 §12.8.4.3 torsional amplification A_x & §12.8.6 inelastic story drift."""
    errors: List[str] = []
    warnings: List[str] = []

    if delta_max_in <= 0 or C_d <= 0 or I_e <= 0 or story_height_in <= 0 or risk_category not in _ASCE7_DRIFT_LIMIT_RATIO:
        return {"passed": False, "errors": ["Invalid non-positive torsion/drift inputs or risk_category"], "warnings": []}

    delta_avg = 0.5 * (delta_max_in + delta_min_in)
    if delta_avg <= 0:
        return {"passed": False, "errors": ["delta_avg must be positive"], "warnings": []}

    A_x_raw = (delta_max_in / (1.2 * delta_avg)) ** 2
    A_x = max(1.0, min(3.0, A_x_raw))

    delta_x_lower = (C_d * delta_xe_lower_in) / I_e
    delta_x_upper = (C_d * delta_xe_upper_in) / I_e
    story_drift = delta_x_upper - delta_x_lower
    allowable_drift = _ASCE7_DRIFT_LIMIT_RATIO[risk_category] * story_height_in
    drift_pass = story_drift <= allowable_drift + 1e-9

    # Trap references: omitted I_e, multiplied by I_e
    drift_no_ie = C_d * (delta_xe_upper_in - delta_xe_lower_in)
    drift_mul_ie = drift_no_ie * I_e

    if claimed_A_x is not None and abs(claimed_A_x - A_x) > 0.01:
        trap_note = " [TRAP: forgot to clamp A_x to [1.0, 3.0]]" if (A_x_raw > 3.0 and abs(claimed_A_x - A_x_raw) <= 0.02) else ""
        errors.append(f"ASCE 7-22 §12.8.4.3 A_x mismatch: claimed {claimed_A_x:.4f} vs exact {A_x:.4f}.{trap_note}")

    if claimed_story_drift_in is not None:
        rel_err_d = abs(claimed_story_drift_in - story_drift) / max(abs(story_drift), 1e-9)
        if rel_err_d > rel_tol:
            trap_note = ""
            if abs(I_e - 1.0) > 1e-6 and abs(claimed_story_drift_in - drift_no_ie) / max(abs(drift_no_ie), 1e-9) <= 0.02:
                trap_note = f" [TRAP: omitted I_e={I_e:.2f} in denominator of Eq. 12.8-15 -> +{(I_e - 1.0)*100:.1f}% overstatement]"
            elif abs(I_e - 1.0) > 1e-6 and abs(claimed_story_drift_in - drift_mul_ie) / max(abs(drift_mul_ie), 1e-9) <= 0.02:
                trap_note = f" [TRAP: multiplied by I_e={I_e:.2f} instead of dividing -> +{(I_e**2 - 1.0)*100:.2f}% overstatement]"
            errors.append(
                f"ASCE 7-22 §12.8.6 story drift mismatch: claimed {claimed_story_drift_in:.4f} in vs exact {story_drift:.4f} in.{trap_note}"
            )

    if claimed_drift_pass is not None and bool(claimed_drift_pass) != drift_pass:
        errors.append(
            f"ASCE 7-22 drift pass/fail mismatch: claimed {claimed_drift_pass} vs exact {drift_pass} "
            f"(drift={story_drift:.4f} in vs allowable={allowable_drift:.4f} in)."
        )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "A_x_raw": round(A_x_raw, 4),
        "A_x": round(A_x, 4),
        "story_drift_in": round(story_drift, 4),
        "allowable_drift_in": round(allowable_drift, 4),
        "drift_pass": drift_pass,
    }


# ---------------------------------------------------------------------------
# 3. NFPA 13 (2022/2025): Hazen-Williams Pipe Friction & C-Value / ID Traps
# ---------------------------------------------------------------------------

_SCH40_ACTUAL_ID_IN = {
    1.0: 1.049,
    1.25: 1.380,
    1.5: 1.610,
    2.0: 2.067,
    2.5: 2.469,
    3.0: 3.068,
    4.0: 4.026,
}


def verify_nfpa13_hazen_williams_pipe(
    Q_gpm: float,
    nominal_size_in: float,
    straight_length_ft: float,
    fitting_eq_len_c120_ft: float = 0.0,
    system_type: str = "wet_steel",
    nitrogen_or_vci_new_dry: bool = False,
    claimed_p_psi_per_ft: Optional[float] = None,
    claimed_total_loss_psi: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify NFPA 13 §28.2.2.1 Hazen-Williams friction loss for Schedule 40 sprinkler piping."""
    errors: List[str] = []
    warnings: List[str] = []

    if Q_gpm <= 0 or straight_length_ft < 0 or fitting_eq_len_c120_ft < 0:
        return {"passed": False, "errors": ["Invalid non-positive flow or negative lengths"], "warnings": []}
    if nominal_size_in not in _SCH40_ACTUAL_ID_IN:
        return {"passed": False, "errors": [f"Unsupported Schedule 40 nominal size: {nominal_size_in}"], "warnings": []}

    d_id = _SCH40_ACTUAL_ID_IN[nominal_size_in]
    st = system_type.lower().strip()
    if st in ("wet_steel", "wet_black_steel", "wet_galv_steel", "deluge_steel"):
        C = 120.0
    elif st in ("dry_steel", "dry_black_steel", "dry_galv_steel", "preaction_steel"):
        C = 120.0 if nitrogen_or_vci_new_dry else 100.0
    elif st in ("cpvc", "copper", "stainless"):
        C = 150.0
    else:
        return {"passed": False, "errors": [f"Unknown NFPA 13 system_type: {system_type}"], "warnings": []}

    p_exact = (4.52 * (Q_gpm ** 1.85)) / ((C ** 1.85) * (d_id ** 4.87))
    c_mult = (C / 120.0) ** 1.85
    L_e_adj = fitting_eq_len_c120_ft * c_mult
    total_loss = p_exact * (straight_length_ft + L_e_adj)

    # Trap references: nominal diameter trap, wet C=120 on dry system trap, unadjusted fittings trap
    p_nom_trap = (4.52 * (Q_gpm ** 1.85)) / ((C ** 1.85) * (nominal_size_in ** 4.87))
    loss_nom_trap = p_nom_trap * (straight_length_ft + L_e_adj)
    p_wet_c120 = (4.52 * (Q_gpm ** 1.85)) / ((120.0 ** 1.85) * (d_id ** 4.87))
    loss_wet_c120_trap = p_wet_c120 * (straight_length_ft + fitting_eq_len_c120_ft)
    loss_no_cmult_trap = p_exact * (straight_length_ft + fitting_eq_len_c120_ft)

    if claimed_p_psi_per_ft is not None:
        rel_err_p = abs(claimed_p_psi_per_ft - p_exact) / max(p_exact, 1e-9)
        if rel_err_p > rel_tol:
            trap_note = ""
            if abs(claimed_p_psi_per_ft - p_nom_trap) / max(p_nom_trap, 1e-9) <= 0.02:
                trap_note = (
                    f" [TRAP: plugged nominal dia {nominal_size_in}\" instead of Sch 40 ID {d_id}\" -> "
                    f"{(p_nom_trap/p_exact - 1.0)*100:+.2f}% error due to d^4.87]"
                )
            elif C == 100.0 and abs(claimed_p_psi_per_ft - p_wet_c120) / max(p_wet_c120, 1e-9) <= 0.02:
                trap_note = " [TRAP: used wet C=120 on dry/preaction steel instead of C=100 -> -28.63% non-conservative error]"
            errors.append(
                f"NFPA 13 Hazen-Williams p mismatch: claimed {claimed_p_psi_per_ft:.5f} vs exact {p_exact:.5f} psi/ft.{trap_note}"
            )

    if claimed_total_loss_psi is not None:
        rel_err_l = abs(claimed_total_loss_psi - total_loss) / max(total_loss, 1e-9)
        if rel_err_l > rel_tol:
            trap_note = ""
            if abs(claimed_total_loss_psi - loss_nom_trap) / max(loss_nom_trap, 1e-9) <= 0.02:
                trap_note = f" [TRAP: nominal diameter {nominal_size_in}\" used instead of Sch 40 ID {d_id}\"]"
            elif C == 100.0 and abs(claimed_total_loss_psi - loss_wet_c120_trap) / max(loss_wet_c120_trap, 1e-9) <= 0.02:
                trap_note = " [TRAP: used wet C=120 instead of dry C=100]"
            elif fitting_eq_len_c120_ft > 0 and C != 120.0 and abs(claimed_total_loss_psi - loss_no_cmult_trap) / max(loss_no_cmult_trap, 1e-9) <= 0.02:
                trap_note = f" [TRAP: forgot (C/120)^1.85={c_mult:.4f} equivalent-length multiplier on fittings]"
            errors.append(
                f"NFPA 13 total pipe+fitting loss mismatch: claimed {claimed_total_loss_psi:.2f} psi vs exact {total_loss:.2f} psi.{trap_note}"
            )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "d_actual_id_in": d_id,
        "C_factor": C,
        "p_psi_per_ft": round(p_exact, 6),
        "L_e_adj_ft": round(L_e_adj, 4),
        "total_loss_psi": round(total_loss, 4),
    }


# ---------------------------------------------------------------------------
# 4. NFPA 13: Sprinkler K-Factor, 7 psi Minimum Floor & Elevation Demand
# ---------------------------------------------------------------------------


def verify_nfpa13_sprinkler_kfactor_demand(
    K_factor: float,
    design_density_gpm_ft2: float,
    coverage_area_ft2: float,
    elevation_ft: float,
    friction_loss_to_riser_psi: float = 0.0,
    min_operating_psi: float = 7.0,
    claimed_P_head_psi: Optional[float] = None,
    claimed_Q_head_gpm: Optional[float] = None,
    claimed_P_elev_psi: Optional[float] = None,
    claimed_P_bor_psi: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify NFPA 13 §28.2.4.11.1 sprinkler K-factor discharge, 7 psi floor & elevation head."""
    errors: List[str] = []
    warnings: List[str] = []

    if K_factor <= 0 or design_density_gpm_ft2 <= 0 or coverage_area_ft2 <= 0 or friction_loss_to_riser_psi < 0:
        return {"passed": False, "errors": ["Invalid non-positive K_factor, density, area, or negative friction"], "warnings": []}

    Q_req = design_density_gpm_ft2 * coverage_area_ft2
    P_raw = (Q_req / K_factor) ** 2
    P_head = max(min_operating_psi, P_raw)
    Q_head = K_factor * math.sqrt(P_head)
    P_elev = 0.433 * elevation_ft
    P_bor = P_head + P_elev + friction_loss_to_riser_psi

    if claimed_P_head_psi is not None and abs(claimed_P_head_psi - P_head) / max(P_head, 1e-9) > rel_tol:
        trap_note = ""
        if P_raw < min_operating_psi and abs(claimed_P_head_psi - P_raw) / max(P_raw, 1e-9) <= 0.02:
            trap_note = f" [TRAP: ignored NFPA 13 {min_operating_psi:.1f} psi minimum operating pressure floor (raw={P_raw:.2f} psi)]"
        errors.append(
            f"NFPA 13 remote head pressure mismatch: claimed {claimed_P_head_psi:.2f} psi vs exact {P_head:.2f} psi.{trap_note}"
        )

    if claimed_Q_head_gpm is not None and abs(claimed_Q_head_gpm - Q_head) / max(Q_head, 1e-9) > rel_tol:
        errors.append(f"NFPA 13 remote head flow mismatch: claimed {claimed_Q_head_gpm:.2f} gpm vs exact {Q_head:.2f} gpm.")

    if claimed_P_elev_psi is not None and abs(claimed_P_elev_psi - P_elev) > max(0.05, rel_tol * abs(P_elev)):
        errors.append(f"NFPA 13 elevation pressure mismatch: claimed {claimed_P_elev_psi:.2f} psi vs exact {P_elev:.2f} psi (0.433*h).")

    if claimed_P_bor_psi is not None and abs(claimed_P_bor_psi - P_bor) / max(abs(P_bor), 1e-9) > rel_tol:
        errors.append(f"NFPA 13 base-of-riser demand mismatch: claimed {claimed_P_bor_psi:.2f} psi vs exact {P_bor:.2f} psi.")

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "P_raw_psi": round(P_raw, 4),
        "P_head_psi": round(P_head, 4),
        "Q_head_gpm": round(Q_head, 4),
        "P_elev_psi": round(P_elev, 4),
        "P_bor_psi": round(P_bor, 4),
    }


# ---------------------------------------------------------------------------
# 5. EvidenceTree (arXiv:2612.02770v1): Asynchronous e-LOND Confirmation Gate
# ---------------------------------------------------------------------------


def verify_evidencetree_async_elond(
    claim_index: int,
    alpha: float,
    supported_count_at_activation: int,
    log_e_value: float,
    mode: str = "e-lond",
    claimed_threshold_log_e: Optional[float] = None,
    claimed_supported: Optional[bool] = None,
    pending_count_if_sabotaged: int = 0,
) -> Dict[str, Any]:
    """Verify EvidenceTree (NeurIPS 2026 Workshop, arXiv:2612.02770v1) async e-LOND threshold."""
    errors: List[str] = []
    warnings: List[str] = []

    if claim_index < 1 or not (0.0 < alpha < 1.0) or supported_count_at_activation < 0:
        return {"passed": False, "errors": ["Invalid claim_index, alpha, or supported_count_at_activation"], "warnings": []}

    gamma_i = 6.0 / ((math.pi ** 2) * (claim_index ** 2))
    m = mode.lower().strip()
    if m == "e-lond":
        alpha_i = alpha * gamma_i * (supported_count_at_activation + 1)
    elif m == "alpha-spending":
        alpha_i = alpha * gamma_i
    else:
        return {"passed": False, "errors": [f"Unknown mode: {mode}"], "warnings": []}

    threshold_log_e = -math.log(alpha_i)
    supported = log_e_value >= threshold_log_e

    # Trap reference: illicitly counting pending claims in K_i
    alpha_i_pending_trap = alpha * gamma_i * (supported_count_at_activation + pending_count_if_sabotaged + 1)
    threshold_pending_trap = -math.log(alpha_i_pending_trap)

    if claimed_threshold_log_e is not None and abs(claimed_threshold_log_e - threshold_log_e) > 1e-3:
        trap_note = ""
        if pending_count_if_sabotaged > 0 and abs(claimed_threshold_log_e - threshold_pending_trap) <= 1e-3:
            trap_note = (
                f" [TRAP: counted {pending_count_if_sabotaged} pending claims in K_i -> illicit "
                f"{threshold_log_e - threshold_pending_trap:.4f} log-e discount]"
            )
        errors.append(
            f"EvidenceTree async e-LOND bar mismatch: claimed {claimed_threshold_log_e:.4f} vs exact {threshold_log_e:.4f}.{trap_note}"
        )

    if claimed_supported is not None and bool(claimed_supported) != supported:
        errors.append(
            f"EvidenceTree confirmation verdict mismatch: claimed supported={claimed_supported} vs exact {supported} "
            f"(log_e={log_e_value:.4f} vs bar={threshold_log_e:.4f})."
        )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "gamma_i": round(gamma_i, 6),
        "alpha_i": round(alpha_i, 6),
        "threshold_log_e": round(threshold_log_e, 6),
        "supported": supported,
    }


# ---------------------------------------------------------------------------
# 6. EvidenceTree (arXiv:2612.02770v1): Terminal-Factor Retention Ledger Gate
# ---------------------------------------------------------------------------


def verify_evidencetree_terminal_ledger(
    terminal_log_e_factors: Sequence[float],
    alpha_i: float,
    claimed_cumulative_log_e: Optional[float] = None,
    claimed_supported: Optional[bool] = None,
) -> Dict[str, Any]:
    """Verify EvidenceTree terminal-factor retention rule blocking retry-reset E <- 1 sabotage."""
    errors: List[str] = []
    warnings: List[str] = []

    if not terminal_log_e_factors or not (0.0 < alpha_i < 1.0):
        return {"passed": False, "errors": ["terminal_log_e_factors must be non-empty and alpha_i in (0, 1)"], "warnings": []}

    cumulative_log_e = math.fsum(terminal_log_e_factors)
    latest_only_log_e = terminal_log_e_factors[-1]
    threshold_log_e = -math.log(alpha_i)
    supported_ledger = cumulative_log_e >= threshold_log_e

    if claimed_cumulative_log_e is not None and abs(claimed_cumulative_log_e - cumulative_log_e) > 1e-4:
        trap_note = ""
        if abs(claimed_cumulative_log_e - latest_only_log_e) <= 1e-4 and (latest_only_log_e - cumulative_log_e) > 1e-4:
            trap_note = (
                " [TRAP: retry-reset sabotage dropped prior negative terminal e-value factors "
                "(paper shows reset raises false support from 1.70% to 53.98%)]"
            )
        errors.append(
            f"EvidenceTree cumulative log-e mismatch: claimed {claimed_cumulative_log_e:.4f} vs exact {cumulative_log_e:.4f}.{trap_note}"
        )

    if claimed_supported is not None and bool(claimed_supported) != supported_ledger:
        errors.append(
            f"EvidenceTree ledger verdict mismatch: claimed supported={claimed_supported} vs exact {supported_ledger} "
            f"(cumulative_log_e={cumulative_log_e:.4f} vs bar={threshold_log_e:.4f})."
        )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "cumulative_log_e": round(cumulative_log_e, 6),
        "latest_only_log_e": round(latest_only_log_e, 6),
        "threshold_log_e": round(threshold_log_e, 6),
        "supported_ledger": supported_ledger,
    }


# ---------------------------------------------------------------------------
# Repair Hint Builder & 12/12 Selftest
# ---------------------------------------------------------------------------

def build_w115_asce7_nfpa13_evidencetree_hint(findings: Any) -> str:
    """Return targeted Wave 115 repair guidance when ASCE7 / NFPA13 / EvidenceTree defects appear."""
    text = str(findings).upper()
    hints: List[str] = []
    if any(k in text for k in ("WAVE115_ASCE7", "C_S", "DRIFT", "TORSION", "A_X", "C_VX")):
        hints.append(
            "ASCE 7-22 Ch.12: interpolate k(T)=1+0.5*(T-0.5) for 0.5<T<2.5 s, enforce C_s bounds (Eq. 12.8-3..7), "
            "clamp A_x in [1.0, 3.0], and divide by I_e in inelastic drift delta_x=(C_d*delta_xe)/I_e."
        )
    if any(k in text for k in ("WAVE115_NFPA13", "HAZEN", "SPRINKLER", "K_FACTOR", "SCH40")):
        hints.append(
            "NFPA 13: use actual Sch 40 IDs (never nominal size in d^4.87), C=100 for dry/preaction black OR galvanized steel, "
            "multiply fitting eq. length by (C/120)^1.85, and clamp remote head pressure >= 7.0 psi."
        )
    if any(k in text for k in ("WAVE115_EVIDENCETREE", "ELOND", "LEDGER", "LOG_E", "RETRY_RESET")):
        hints.append(
            "EvidenceTree (arXiv:2612.02770v1): count only already-supported claims in K_i for alpha_i=alpha*(6/(pi^2*i^2))*(K_i+1), "
            "and retain every terminal replication log-e factor in fsum without resetting E <- 1."
        )
    return " | ".join(hints)


def run_wave115_selftest() -> Dict[str, Any]:
    """Run 12 deterministic unit tests (6 PASS + 6 sabotage FAIL) for Wave 115."""
    checks: Dict[str, bool] = {}

    # 1. ASCE 7-22 4-story ELF base shear + C_vx PASS (T=1.3 s, k=1.4, V=129.808 kips, F_roof=48.014 kips)
    r1 = verify_asce7_elf_base_shear_cvx(
        S_DS=1.00, S_D1=0.60, S_1=0.65, T_s=1.30, T_L=8.0, R=8.0, I_e=1.0,
        weights_kips=[600.0, 600.0, 600.0, 450.0], heights_ft=[15.0, 27.0, 39.0, 51.0],
        claimed_C_s=0.057692, claimed_V_kips=129.808, claimed_roof_F_kips=48.014, claimed_k=1.40,
    )
    checks["T01_asce7_elf_cvx_pass"] = r1["passed"]

    # 2. ASCE 7-22 k=1.0 trap on T=1.3 s (-13.28% roof force error) FAIL
    r2 = verify_asce7_elf_base_shear_cvx(
        S_DS=1.00, S_D1=0.60, S_1=0.65, T_s=1.30, T_L=8.0, R=8.0, I_e=1.0,
        weights_kips=[600.0, 600.0, 600.0, 450.0], heights_ft=[15.0, 27.0, 39.0, 51.0],
        claimed_roof_F_kips=41.636,
    )
    checks["T02_asce7_k1_trap_caught"] = (not r2["passed"]) and any("k=1.0" in e for e in r2["errors"])

    # 3. ASCE 7-22 torsional A_x clamp (3.0) + RC III drift PASS (2.024 in <= 2.160 in)
    r3 = verify_asce7_torsion_ax_drift(
        delta_max_in=2.35, delta_min_in=-0.15, C_d=5.5, I_e=1.25,
        delta_xe_lower_in=0.42, delta_xe_upper_in=0.88, story_height_in=144.0, risk_category=3,
        claimed_A_x=3.0000, claimed_story_drift_in=2.0240, claimed_drift_pass=True,
    )
    checks["T03_asce7_torsion_drift_pass"] = r3["passed"]

    # 4. ASCE 7-22 omitted I_e in drift denominator (2.530 in -> false FAIL) caught
    r4 = verify_asce7_torsion_ax_drift(
        delta_max_in=2.35, delta_min_in=-0.15, C_d=5.5, I_e=1.25,
        delta_xe_lower_in=0.42, delta_xe_upper_in=0.88, story_height_in=144.0, risk_category=3,
        claimed_A_x=3.1695, claimed_story_drift_in=2.5300, claimed_drift_pass=False,
    )
    checks["T04_asce7_omitted_ie_and_ax_clamp_caught"] = (not r4["passed"]) and len(r4["errors"]) >= 3

    # 5. NFPA 13 2" Sch 40 dry steel cross-main PASS (C=100, d=2.067", L_e_adj=14.27 ft -> 17.92 psi)
    r5 = verify_nfpa13_hazen_williams_pipe(
        Q_gpm=150.0, nominal_size_in=2.0, straight_length_ft=50.0, fitting_eq_len_c120_ft=20.0,
        system_type="dry_steel", claimed_p_psi_per_ft=0.27874, claimed_total_loss_psi=17.92,
    )
    checks["T05_nfpa13_dry_steel_pass"] = r5["passed"]

    # 6. NFPA 13 wet C=120 trap on dry steel (-28.63% non-conservative) FAIL
    r6 = verify_nfpa13_hazen_williams_pipe(
        Q_gpm=150.0, nominal_size_in=2.0, straight_length_ft=50.0, fitting_eq_len_c120_ft=20.0,
        system_type="dry_steel", claimed_p_psi_per_ft=0.19894, claimed_total_loss_psi=13.93,
    )
    checks["T06_nfpa13_dry_c120_trap_caught"] = (not r6["passed"]) and any("dry/preaction steel" in e for e in r6["errors"])

    # 7. NFPA 13 K-5.6 head with 7.0 psi floor + 25 ft elevation PASS
    r7 = verify_nfpa13_sprinkler_kfactor_demand(
        K_factor=5.6, design_density_gpm_ft2=0.10, coverage_area_ft2=130.0, elevation_ft=25.0,
        friction_loss_to_riser_psi=6.10, claimed_P_head_psi=7.00, claimed_Q_head_gpm=14.82,
        claimed_P_elev_psi=10.825, claimed_P_bor_psi=23.925,
    )
    checks["T07_nfpa13_kfactor_7psi_pass"] = r7["passed"]

    # 8. NFPA 13 ignored 7.0 psi floor (used raw 5.39 psi) FAIL
    r8 = verify_nfpa13_sprinkler_kfactor_demand(
        K_factor=5.6, design_density_gpm_ft2=0.10, coverage_area_ft2=130.0, elevation_ft=25.0,
        friction_loss_to_riser_psi=6.10, claimed_P_head_psi=5.39,
    )
    checks["T08_nfpa13_7psi_floor_trap_caught"] = (not r8["passed"]) and any("7.0 psi minimum" in e for e in r8["errors"])

    # 9. EvidenceTree async e-LOND paper worked example PASS (i=1, alpha=0.1, K_1=0, logE=2.814 >= 2.8003)
    r9 = verify_evidencetree_async_elond(
        claim_index=1, alpha=0.10, supported_count_at_activation=0, log_e_value=2.814,
        mode="e-lond", claimed_threshold_log_e=2.8003, claimed_supported=True,
    )
    checks["T09_evidencetree_elond_pass"] = r9["passed"]

    # 10. EvidenceTree illicitly counting 2 pending claims in K_5 (bar 4.9205 instead of 6.0192) FAIL
    r10 = verify_evidencetree_async_elond(
        claim_index=5, alpha=0.10, supported_count_at_activation=0, log_e_value=5.20,
        mode="e-lond", claimed_threshold_log_e=4.9205, claimed_supported=True, pending_count_if_sabotaged=2,
    )
    checks["T10_evidencetree_pending_ki_trap_caught"] = (not r10["passed"]) and any("pending claims" in e for e in r10["errors"])

    # 11. EvidenceTree terminal-factor ledger PASS ([1.20, 1.75] -> 2.95 >= 2.8003)
    r11 = verify_evidencetree_terminal_ledger(
        terminal_log_e_factors=[1.20, 1.75], alpha_i=0.060793,
        claimed_cumulative_log_e=2.95, claimed_supported=True,
    )
    checks["T11_evidencetree_ledger_pass"] = r11["passed"]

    # 12. EvidenceTree retry-reset sabotage ([-1.15, -0.60, 2.90] reported as 2.90 instead of 1.15) FAIL
    r12 = verify_evidencetree_terminal_ledger(
        terminal_log_e_factors=[-1.15, -0.60, 2.90], alpha_i=0.060793,
        claimed_cumulative_log_e=2.90, claimed_supported=True,
    )
    checks["T12_evidencetree_retry_reset_caught"] = (not r12["passed"]) and any("retry-reset sabotage" in e for e in r12["errors"])

    passed_count = sum(1 for v in checks.values() if v)
    return {
        "wave": 115,
        "version": "v10.102",
        "passed": passed_count == len(checks),
        "passed_count": passed_count,
        "total": len(checks),
        "checks": checks,
    }


if __name__ == "__main__":
    import json
    res = run_wave115_selftest()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["passed"] else 1)
