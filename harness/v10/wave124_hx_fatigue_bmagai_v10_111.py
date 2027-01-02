"""
APEX-HERMES v10.111 — Wave 124 Deterministic Verification Guards
================================================================
1. Thermal Process Engineering (TEMA / Incropera & DeWitt / DOE FEMP / CTI):
   - Heat Exchanger e-NTU (counterflow & 1-2 TEMA E shell-and-tube), LMTD,
     Bowman-Mueller-Nagle F_t(P, R), asymptote P_max & temperature-cross trap
   - Cooling Tower Range, wet-bulb Approach, effectiveness, evaporation E,
     purge B+D = E/(CoC-1), blowdown B, and makeup M = E*CoC/(CoC-1)
2. Structural Steel Fatigue (AASHTO LRFD §6.6.1.2 & Eurocode 3 EN 1993-1-9):
   - AASHTO LRFD Categories A-E', IM=15% (not 33%), Fatigue I (gamma=1.75) &
     Fatigue II (gamma=0.80, (A/N)^(1/3) >= 0.5*DeltaF_TH)
   - Eurocode 3 EN 1993-1-9 bilinear S-N (m=3 / m=5 / cut-off Delta_sigma_L)
     and Palmgren-Miner cumulative damage D = sum(n_i / N_i) <= 1.0
3. BMA-GAI (Xue et al., arXiv:2609.34322v1, Sep 2026):
   - Conjunctive certification-cost surrogate H(z) (Eq. 5) & pruning P_t (Eq. 6)
   - Hard-budget feasibility, optimal l-arm complexity T_l* (Eq. 9),
     achievable coverage K_eps(b) (Thm. 1) & finite-delta slack (Eq. 15)
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple


# AASHTO LRFD Table 6.6.1.2.5-1 (9th Ed.) / 6.6.1.2.3-1 (10th Ed.): (A_ksi3, DeltaF_TH_ksi)
AASHTO_FATIGUE_CATEGORIES: Dict[str, Tuple[float, float]] = {
    "A": (250.0e8, 24.0),
    "B": (120.0e8, 16.0),
    "B'": (61.0e8, 12.0),
    "C": (44.0e8, 10.0),
    "C'": (44.0e8, 12.0),
    "D": (22.0e8, 7.0),
    "E": (11.0e8, 4.5),
    "E'": (3.9e8, 2.6),
}


# ---------------------------------------------------------------------------
# Guard 1: Heat Exchanger e-NTU & 1-2 Shell-and-Tube LMTD Correction Factor F_t
# ---------------------------------------------------------------------------
def _bowman_ft_1_2(P: float, R: float) -> Optional[float]:
    """Compute exact Bowman-Mueller-Nagle F_t(P, R) for 1 shell pass, 2n tube passes."""
    if P <= 0.0 or R < 0.0:
        return None
    S = math.sqrt(R * R + 1.0)
    P_max = 2.0 / (R + 1.0 + S)
    if P >= P_max - 1e-12:
        return None
    if abs(R - 1.0) < 1e-9:
        if P >= 1.0:
            return None
        num = (math.sqrt(2.0) * P) / (1.0 - P)
        den_arg = (2.0 - P * (2.0 - math.sqrt(2.0))) / (2.0 - P * (2.0 + math.sqrt(2.0)))
        if den_arg <= 0.0:
            return None
        return num / math.log(den_arg)
    if P >= 1.0 or R * P >= 1.0:
        return None
    num = S * math.log((1.0 - P) / (1.0 - R * P))
    den_arg = (2.0 - P * (R + 1.0 - S)) / (2.0 - P * (R + 1.0 + S))
    if den_arg <= 0.0:
        return None
    return num / ((R - 1.0) * math.log(den_arg))


def verify_heat_exchanger_ntu_ft(
    *,
    C_h_W_K: float,
    C_c_W_K: float,
    T_hi_C: float,
    T_ci_C: float,
    U_W_m2K: float,
    A_m2: float,
    config: str = "1-2_shell_tube",
    target_T_co_C: Optional[float] = None,
    claimed_Q_kW: Optional[float] = None,
    claimed_Ft: Optional[float] = None,
    claimed_single_shell_feasible: Optional[bool] = None,
    min_Ft_design: float = 0.75,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Verify heat exchanger e-NTU (counterflow or 1-2 TEMA E shell-and-tube),
    counterflow LMTD, Bowman-Mueller-Nagle F_t(P, R), and temperature-cross feasibility.
    """
    errors: List[str] = []
    if any(x <= 0.0 for x in (C_h_W_K, C_c_W_K, U_W_m2K, A_m2)) or T_hi_C <= T_ci_C:
        return {"ok": False, "errors": ["Invalid heat exchanger inputs (C_h, C_c, U, A <= 0 or T_hi <= T_ci)."]}
    if config not in ("counterflow", "1-2_shell_tube"):
        return {"ok": False, "errors": [f"Unsupported config '{config}'; expected counterflow|1-2_shell_tube."]}

    C_min = min(C_h_W_K, C_c_W_K)
    C_max = max(C_h_W_K, C_c_W_K)
    C_r = C_min / C_max
    NTU = (U_W_m2K * A_m2) / C_min
    Q_max_W = C_min * (T_hi_C - T_ci_C)

    # Check temperature-cross feasibility when target_T_co_C is specified
    if target_T_co_C is not None:
        if target_T_co_C <= T_ci_C or target_T_co_C >= T_hi_C:
            return {"ok": False, "errors": ["target_T_co_C must lie strictly between T_ci_C and T_hi_C."]}
        Q_req_W = C_c_W_K * (target_T_co_C - T_ci_C)
        T_ho_C = T_hi_C - Q_req_W / C_h_W_K
        R = (T_hi_C - T_ho_C) / (target_T_co_C - T_ci_C)
        P = (target_T_co_C - T_ci_C) / (T_hi_C - T_ci_C)
        S = math.sqrt(R * R + 1.0)
        P_max = 2.0 / (R + 1.0 + S)
        Ft_val = 1.0 if config == "counterflow" else _bowman_ft_1_2(P, R)
        feasible = (Ft_val is not None) and (Ft_val >= min_Ft_design)
        if claimed_single_shell_feasible is not None and claimed_single_shell_feasible != feasible:
            errors.append(
                f"1-2 shell feasibility mismatch: claimed={claimed_single_shell_feasible} vs exact={feasible} "
                f"(P={P:.4f}, P_max={P_max:.4f}, F_t={Ft_val}). [TRAP: temperature cross / F_t asymptote!]"
            )
        if claimed_Ft is not None:
            if Ft_val is None:
                errors.append(f"F_t is undefined (P={P:.4f} >= P_max={P_max:.4f}), but claimed F_t={claimed_Ft:.4f}.")
            elif abs(claimed_Ft - Ft_val) > 0.02:
                errors.append(f"F_t mismatch: claimed={claimed_Ft:.4f} vs exact={Ft_val:.4f}.")
        return {
            "ok": len(errors) == 0,
            "errors": errors,
            "R": round(R, 5),
            "P": round(P, 5),
            "P_max": round(P_max, 5),
            "F_t": round(Ft_val, 5) if Ft_val is not None else None,
            "single_shell_feasible": feasible,
        }

    # Rating mode (given UA)
    if config == "counterflow":
        if abs(C_r - 1.0) < 1e-9:
            eps = NTU / (1.0 + NTU)
        else:
            e_term = math.exp(-NTU * (1.0 - C_r))
            eps = (1.0 - e_term) / (1.0 - C_r * e_term)
    else:
        s_cr = math.sqrt(1.0 + C_r * C_r)
        e_term = math.exp(-NTU * s_cr)
        eps = 2.0 / (1.0 + C_r + s_cr * (1.0 + e_term) / (1.0 - e_term))

    Q_exact_kW = (eps * Q_max_W) / 1000.0
    T_ho_C = T_hi_C - (eps * Q_max_W) / C_h_W_K
    T_co_C = T_ci_C + (eps * Q_max_W) / C_c_W_K
    R = (T_hi_C - T_ho_C) / (T_co_C - T_ci_C)
    P = (T_co_C - T_ci_C) / (T_hi_C - T_ci_C)
    Ft_exact = 1.0 if config == "counterflow" else _bowman_ft_1_2(P, R)

    dT1 = T_hi_C - T_co_C
    dT2 = T_ho_C - T_ci_C
    lmtd_cf = dT1 if abs(dT1 - dT2) < 1e-9 else (dT1 - dT2) / math.log(dT1 / dT2)
    amtd = 0.5 * (dT1 + dT2)

    if claimed_Q_kW is not None:
        rel_err = abs(claimed_Q_kW - Q_exact_kW) / max(Q_exact_kW, 1e-9)
        if rel_err > rel_tol:
            q_no_ft_amtd = (U_W_m2K * A_m2 * amtd) / 1000.0
            q_no_ft_lmtd = (U_W_m2K * A_m2 * lmtd_cf) / 1000.0
            trap_note = ""
            if abs(claimed_Q_kW - q_no_ft_amtd) / max(q_no_ft_amtd, 1e-9) < 0.03:
                trap_note = " [TRAP: AMTD without F_t correction used on 1-2 shell-and-tube!]"
            elif abs(claimed_Q_kW - q_no_ft_lmtd) / max(q_no_ft_lmtd, 1e-9) < 0.03:
                trap_note = " [TRAP: F_t correction omitted on 1-2 shell-and-tube!]"
            errors.append(
                f"Heat duty Q mismatch: claimed={claimed_Q_kW:.3f} kW vs exact={Q_exact_kW:.3f} kW.{trap_note}"
            )

    if claimed_Ft is not None and Ft_exact is not None and abs(claimed_Ft - Ft_exact) > 0.02:
        errors.append(f"F_t mismatch: claimed={claimed_Ft:.4f} vs exact={Ft_exact:.4f}.")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "C_r": round(C_r, 6),
        "NTU": round(NTU, 6),
        "effectiveness": round(eps, 6),
        "Q_kW": round(Q_exact_kW, 4),
        "LMTD_cf_C": round(lmtd_cf, 4),
        "F_t": round(Ft_exact, 5) if Ft_exact is not None else None,
    }


# ---------------------------------------------------------------------------
# Guard 2: Cooling Tower Range, Approach, Evaporation & Blowdown (CoC)
# ---------------------------------------------------------------------------
def verify_cooling_tower_coc_balance(
    *,
    Q_circ_gpm: float,
    T_hot_F: float,
    T_cold_F: float,
    T_wb_F: float,
    CoC: float,
    drift_pct: float = 0.002,
    T_db_F: Optional[float] = None,
    claimed_approach_F: Optional[float] = None,
    claimed_evap_gpm: Optional[float] = None,
    claimed_blowdown_gpm: Optional[float] = None,
    claimed_makeup_gpm: Optional[float] = None,
    rel_tol: float = 0.03,
) -> Dict[str, Any]:
    """
    Verify CTI / DOE FEMP cooling tower thermal performance & water balance:
      Range = T_hot - T_cold, Approach = T_cold - T_wb (wet-bulb!),
      E = 0.00085 * Q_circ * Range, B = E/(CoC - 1) - D, M = E * CoC/(CoC - 1).
    """
    errors: List[str] = []
    if Q_circ_gpm <= 0.0 or CoC <= 1.0 or drift_pct < 0.0:
        return {"ok": False, "errors": ["Q_circ_gpm must be > 0, CoC must be > 1, drift_pct >= 0."]}
    if T_hot_F <= T_cold_F or T_cold_F <= T_wb_F:
        return {"ok": False, "errors": ["Physical violation: require T_hot > T_cold > T_wb."]}

    rng = T_hot_F - T_cold_F
    approach = T_cold_F - T_wb_F
    eta_ct = rng / (rng + approach)
    E_gpm = 0.00085 * Q_circ_gpm * rng
    D_gpm = Q_circ_gpm * (drift_pct / 100.0)
    purge_gpm = E_gpm / (CoC - 1.0)
    B_gpm = max(0.0, purge_gpm - D_gpm)
    M_gpm = E_gpm + purge_gpm  # = E * CoC / (CoC - 1)

    if claimed_approach_F is not None and abs(claimed_approach_F - approach) > 0.25:
        trap_note = ""
        if T_db_F is not None and abs(claimed_approach_F - (T_cold_F - T_db_F)) < 0.5:
            trap_note = " [TRAP: dry-bulb T_db used instead of wet-bulb T_wb for Approach!]"
        errors.append(
            f"Approach mismatch: claimed={claimed_approach_F:.2f} F vs exact={approach:.2f} F.{trap_note}"
        )

    if claimed_evap_gpm is not None:
        if abs(claimed_evap_gpm - E_gpm) / max(E_gpm, 1e-9) > rel_tol:
            errors.append(f"Evaporation E mismatch: claimed={claimed_evap_gpm:.3f} vs exact={E_gpm:.3f} GPM.")

    if claimed_blowdown_gpm is not None:
        if abs(claimed_blowdown_gpm - B_gpm) / max(B_gpm, 1e-9) > rel_tol:
            wrong_div_coc = E_gpm / CoC
            trap_note = ""
            if abs(claimed_blowdown_gpm - wrong_div_coc) / max(wrong_div_coc, 1e-9) < 0.05:
                trap_note = " [TRAP: divided E by CoC instead of (CoC - 1) for blowdown!]"
            errors.append(
                f"Blowdown B mismatch: claimed={claimed_blowdown_gpm:.4f} vs exact={B_gpm:.4f} GPM.{trap_note}"
            )

    if claimed_makeup_gpm is not None:
        if abs(claimed_makeup_gpm - M_gpm) / max(M_gpm, 1e-9) > rel_tol:
            errors.append(f"Makeup M mismatch: claimed={claimed_makeup_gpm:.4f} vs exact={M_gpm:.4f} GPM.")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "range_F": round(rng, 3),
        "approach_F": round(approach, 3),
        "effectiveness": round(eta_ct, 4),
        "evap_gpm": round(E_gpm, 4),
        "drift_gpm": round(D_gpm, 4),
        "blowdown_gpm": round(B_gpm, 4),
        "makeup_gpm": round(M_gpm, 4),
    }


# ---------------------------------------------------------------------------
# Guard 3: AASHTO LRFD §6.6.1.2 Structural Steel Fatigue (IM=15%, Fatigue I/II)
# ---------------------------------------------------------------------------
def verify_aashto_lrfd_fatigue(
    *,
    category: str,
    delta_f_static_ksi: float,
    adtt_sl: float,
    cycles_per_truck: float = 1.0,
    design_life_years: float = 75.0,
    limit_state: str = "Fatigue_II",
    claimed_factored_stress_ksi: Optional[float] = None,
    claimed_resistance_ksi: Optional[float] = None,
    claimed_pass: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Verify AASHTO LRFD §6.6.1.2 Fatigue I (gamma=1.75, infinite life) or
    Fatigue II (gamma=0.80, finite life) with Table 3.6.2.1-1 IM=15% (not 33%).
    """
    errors: List[str] = []
    if category not in AASHTO_FATIGUE_CATEGORIES:
        return {"ok": False, "errors": [f"Unknown AASHTO detail category '{category}'."]}
    if limit_state not in ("Fatigue_I", "Fatigue_II"):
        return {"ok": False, "errors": ["limit_state must be 'Fatigue_I' or 'Fatigue_II'."]}
    if delta_f_static_ksi <= 0 or adtt_sl <= 0 or cycles_per_truck <= 0 or design_life_years <= 0:
        return {"ok": False, "errors": ["Stress range, ADTT_SL, cycles_per_truck, and design_life_years must be > 0."]}

    A_val, df_th = AASHTO_FATIGUE_CATEGORIES[category]
    N_total = 365.0 * design_life_years * cycles_per_truck * adtt_sl
    im_fatigue = 0.15
    df_ll_im = delta_f_static_ksi * (1.0 + im_fatigue)

    if limit_state == "Fatigue_I":
        gamma = 1.75
        df_factored = gamma * df_ll_im
        df_n = df_th
    else:
        gamma = 0.80
        df_factored = gamma * df_ll_im
        df_n = max((A_val / N_total) ** (1.0 / 3.0), 0.5 * df_th)

    code_pass = df_factored <= df_n + 1e-9

    if claimed_factored_stress_ksi is not None:
        rel_err = abs(claimed_factored_stress_ksi - df_factored) / max(df_factored, 1e-9)
        if rel_err > rel_tol:
            wrong_im33 = gamma * delta_f_static_ksi * 1.33
            trap_note = (
                " [TRAP: Strength IM=33% used instead of Fatigue IM=15%!]"
                if abs(claimed_factored_stress_ksi - wrong_im33) / max(wrong_im33, 1e-9) < 0.02
                else ""
            )
            errors.append(
                f"Factored fatigue stress mismatch: claimed={claimed_factored_stress_ksi:.4f} ksi "
                f"vs exact={df_factored:.4f} ksi.{trap_note}"
            )

    if claimed_resistance_ksi is not None:
        rel_err = abs(claimed_resistance_ksi - df_n) / max(df_n, 1e-9)
        if rel_err > rel_tol:
            errors.append(
                f"Nominal fatigue resistance mismatch: claimed={claimed_resistance_ksi:.4f} ksi vs exact={df_n:.4f} ksi."
            )

    if claimed_pass is not None and claimed_pass != code_pass:
        errors.append(
            f"AASHTO {limit_state} pass/fail mismatch: claimed={claimed_pass} vs exact={code_pass} "
            f"(stress={df_factored:.4f} ksi vs resist={df_n:.4f} ksi)."
        )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "N_cycles": int(round(N_total)),
        "factored_stress_ksi": round(df_factored, 4),
        "nominal_resistance_ksi": round(df_n, 4),
        "utilization": round(df_factored / df_n, 4),
        "code_pass": code_pass,
    }


# ---------------------------------------------------------------------------
# Guard 4: Eurocode 3 (EN 1993-1-9) Bilinear S-N & Palmgren-Miner Cumulative Damage
# ---------------------------------------------------------------------------
def verify_ec3_palmgren_miner_fatigue(
    *,
    delta_sigma_C_MPa: float,
    blocks: Sequence[Mapping[str, float]],
    gamma_Ff: float = 1.0,
    gamma_Mf: float = 1.0,
    claimed_damage_D: Optional[float] = None,
    claimed_pass: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Verify Eurocode 3 EN 1993-1-9 bilinear S-N curve (m=3 above Delta_sigma_D,
    m=5 between Delta_sigma_L and Delta_sigma_D, infinite below Delta_sigma_L)
    and Palmgren-Miner cumulative damage D = sum(n_i / N_i) <= 1.0.
    Each block: {"delta_sigma_MPa": float, "n_cycles": float}.
    """
    errors: List[str] = []
    if delta_sigma_C_MPa <= 0 or gamma_Ff <= 0 or gamma_Mf <= 0 or not blocks:
        return {"ok": False, "errors": ["Invalid EN 1993-1-9 inputs."]}

    ds_C_d = delta_sigma_C_MPa / gamma_Mf
    ds_D_d = ds_C_d * ((2.0 / 5.0) ** (1.0 / 3.0))
    ds_L_d = ds_D_d * ((5.0 / 100.0) ** (1.0 / 5.0))

    D_exact = 0.0
    D_single_m3 = 0.0
    D_no_cutoff = 0.0
    for blk in blocks:
        ds_eff = gamma_Ff * float(blk["delta_sigma_MPa"])
        n_i = float(blk["n_cycles"])
        if ds_eff <= 0 or n_i < 0:
            return {"ok": False, "errors": ["Block stress range must be > 0 and n_cycles >= 0."]}

        # Exact bilinear + cutoff
        if ds_eff >= ds_D_d:
            N_i = 2.0e6 * ((ds_C_d / ds_eff) ** 3)
            D_exact += n_i / N_i
            D_no_cutoff += n_i / N_i
        elif ds_eff >= ds_L_d:
            N_i = 5.0e6 * ((ds_D_d / ds_eff) ** 5)
            D_exact += n_i / N_i
            D_no_cutoff += n_i / N_i
        else:
            N_no_cut = 5.0e6 * ((ds_D_d / ds_eff) ** 5)
            D_no_cutoff += n_i / N_no_cut

        # Trap reference: single slope m=3 down to cutoff
        if ds_eff >= ds_L_d:
            D_single_m3 += n_i / (2.0e6 * ((ds_C_d / ds_eff) ** 3))

    code_pass = D_exact <= 1.0 + 1e-9

    if claimed_damage_D is not None:
        rel_err = abs(claimed_damage_D - D_exact) / max(D_exact, 1e-9)
        if rel_err > rel_tol:
            trap_notes = []
            if abs(claimed_damage_D - D_single_m3) / max(D_single_m3, 1e-9) < 0.03:
                trap_notes.append("TRAP: single slope m=3 used below Delta_sigma_D instead of m=5!")
            if abs(claimed_damage_D - D_no_cutoff) / max(D_no_cutoff, 1e-9) < 0.03:
                trap_notes.append("TRAP: cut-off limit Delta_sigma_L ignored (phantom damage below cutoff)!")
            suffix = f" [{' ; '.join(trap_notes)}]" if trap_notes else ""
            errors.append(
                f"Palmgren-Miner damage D mismatch: claimed={claimed_damage_D:.6f} vs exact={D_exact:.6f}.{suffix}"
            )

    if claimed_pass is not None and claimed_pass != code_pass:
        errors.append(f"EN 1993-1-9 pass/fail mismatch: claimed={claimed_pass} vs exact={code_pass} (D={D_exact:.4f}).")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "Delta_sigma_D_MPa": round(ds_D_d, 4),
        "Delta_sigma_L_MPa": round(ds_L_d, 4),
        "damage_D": round(D_exact, 6),
        "code_pass": code_pass,
    }


# ---------------------------------------------------------------------------
# Guard 5: BMA-GAI Conjunctive Certification-Cost Surrogate & Pruning (Eqs. 5-6)
# (Xue et al., arXiv:2609.34322v1)
# ---------------------------------------------------------------------------
def _bmagai_H(z: Sequence[float], xi: Sequence[float], costs: Sequence[float]) -> float:
    total = 0.0
    for z_m, xi_m, c_m in zip(z, xi, costs):
        if z_m <= xi_m:
            return math.inf
        total += (2.0 * c_m) / ((z_m - xi_m) ** 2)
    return total


def verify_bmagai_conjunctive_pruning(
    *,
    xi: Sequence[float],
    costs: Sequence[float],
    lower_bounds: Mapping[int, Sequence[float]],
    upper_bounds: Mapping[int, Sequence[float]],
    proposed_q: int,
    claimed_eligible: Optional[Sequence[int]] = None,
) -> Dict[str, Any]:
    """
    Verify BMA-GAI (arXiv:2609.34322v1) Eq. (5) & Eq. (6):
      H(z) = sum_m 2*c_m / (z_m - xi_m)^2 if all z_m > xi_m else +inf
      P_t = { q : H(u_q) <= min_i H(l_i) },  q_{t+1} = min(P_t).
    """
    errors: List[str] = []
    M = len(xi)
    if M == 0 or len(costs) != M or any(c <= 0 for c in costs):
        return {"ok": False, "errors": ["Invalid thresholds xi or verifier costs."]}
    arms = sorted(lower_bounds.keys())
    if not arms or set(upper_bounds.keys()) != set(arms):
        return {"ok": False, "errors": ["lower_bounds and upper_bounds must share identical non-empty arm keys."]}

    H_minus: Dict[int, float] = {}
    H_plus: Dict[int, float] = {}
    for q in arms:
        H_minus[q] = _bmagai_H(upper_bounds[q], xi, costs)
        H_plus[q] = _bmagai_H(lower_bounds[q], xi, costs)

    min_H_plus = min(H_plus.values())
    eligible = [q for q in arms if H_minus[q] <= min_H_plus + 1e-12]
    expected_q = min(eligible) if eligible else None

    if proposed_q not in eligible:
        trap_note = (
            " [TRAP: candidate violates conjunctive attribute threshold u_{q,m} <= xi_m (H^- = +inf)!]"
            if math.isinf(H_minus.get(proposed_q, math.inf))
            else ""
        )
        errors.append(
            f"BMA-GAI Eq. (6) violation: proposed_q={proposed_q} not in eligible P_t={eligible} "
            f"(expected min={expected_q}).{trap_note}"
        )
    elif expected_q is not None and proposed_q != expected_q:
        errors.append(f"BMA-GAI deterministic tie-break mismatch: proposed_q={proposed_q} != min(P_t)={expected_q}.")

    if claimed_eligible is not None and sorted(int(x) for x in claimed_eligible) != eligible:
        errors.append(f"Eligible set P_t mismatch: claimed={sorted(claimed_eligible)} vs exact={eligible}.")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "min_H_plus": round(min_H_plus, 4) if math.isfinite(min_H_plus) else "inf",
        "eligible_P_t": eligible,
        "expected_q": expected_q,
    }


# ---------------------------------------------------------------------------
# Guard 6: BMA-GAI Hard-Budget Feasibility & Achievable Coverage (Prop. 1, Eq. 9, Thm. 1, Eq. 15)
# ---------------------------------------------------------------------------
def verify_bmagai_budget_coverage(
    *,
    xi: Sequence[float],
    costs: Sequence[float],
    good_arm_means: Sequence[Sequence[float]],
    epsilon: float,
    b_scale: float,
    delta: float,
    cumulative_cost: float,
    claimed_k: int,
) -> Dict[str, Any]:
    """
    Verify BMA-GAI (arXiv:2609.34322v1) Proposition 1, Eq. (9), Theorem 1 & Eq. (15):
      - B_delta = b * log(1/delta), cumulative_cost <= B_delta
      - T_l* = sum of l smallest h_q = H(mu_q)
      - K_eps(b) = max { l : (1 + eps) * T_l* < b }
      - Finite-delta slack (Eq. 15): d_b * log(1/delta) >= c_max,
        where d_b = b - (1 + eps) * T_k*.
    """
    errors: List[str] = []
    if not (0.0 < delta < 1.0) or epsilon < 0.0 or b_scale <= 0.0 or not costs:
        return {"ok": False, "errors": ["Invalid delta, epsilon, b_scale, or costs."]}

    log_inv_delta = math.log(1.0 / delta)
    B_delta = b_scale * log_inv_delta
    c_max = max(costs)

    if cumulative_cost > B_delta + 1e-9:
        errors.append(f"Prop. 1 hard budget violated: C_t={cumulative_cost:.4f} > B_delta={B_delta:.4f}.")

    h_vals = sorted(_bmagai_H(mu, xi, costs) for mu in good_arm_means)
    T_star = [0.0]
    acc = 0.0
    for h_q in h_vals:
        acc += h_q
        T_star.append(acc)

    K_eps = 0
    for ell, t_ell in enumerate(T_star):
        if (1.0 + epsilon) * t_ell < b_scale:
            K_eps = ell

    if not (0 <= claimed_k <= K_eps):
        errors.append(f"Theorem 1 coverage violated: claimed_k={claimed_k} > K_eps(b)={K_eps}.")
    else:
        d_b = b_scale - (1.0 + epsilon) * T_star[claimed_k]
        slack = d_b * log_inv_delta
        if slack < c_max - 1e-9:
            errors.append(
                f"Eq. (15) finite-delta budget slack violated: d_b*log(1/delta)={slack:.4f} < c_max={c_max:.4f} "
                f"(d_b={d_b:.4f}, LHS={(1.0+epsilon)*T_star[claimed_k]*log_inv_delta:.4f} > RHS={B_delta-c_max:.4f})."
            )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "B_delta": round(B_delta, 4),
        "K_eps": K_eps,
        "T_star": [round(x, 4) for x in T_star],
    }


# ---------------------------------------------------------------------------
# Hint Builder for Serve Loop
# ---------------------------------------------------------------------------
def build_wave124_hx_fatigue_bmagai_hint(findings: Sequence[Dict[str, Any]]) -> str:
    """Return targeted repair hint when any Wave 124 blocking code triggers."""
    hints: List[str] = []
    seen = set()
    for f in findings or []:
        code = str(f.get("code", "")).lower()
        stage = str(f.get("stage", "")).lower()
        hay = f"{code} {stage}"
        if ("wave124_hx" in hay or "wave124_ct" in hay) and "thermal" not in seen:
            seen.add("thermal")
            hints.append(
                "TEMA/CTI Thermal: apply Bowman-Mueller-Nagle F_t >= 0.75 on 1-2 shell-and-tube (check P < P_max), "
                "use wet-bulb T_wb for cooling tower Approach, and divide evaporation by (CoC - 1) for purge B+D."
            )
        if ("wave124_aashto" in hay or "wave124_ec3" in hay) and "fatigue" not in seen:
            seen.add("fatigue")
            hints.append(
                "AASHTO/EC3 Fatigue: use IM=15% (not 33%) for AASHTO Fatigue I/II (gamma=1.75/0.80), and "
                "EN 1993-1-9 bilinear S-N (m=3 above Delta_sigma_D, m=5 down to Delta_sigma_L, 0 damage below cutoff)."
            )
        if "wave124_bmagai" in hay and "bmagai" not in seen:
            seen.add("bmagai")
            hints.append(
                "BMA-GAI (arXiv:2609.34322): enforce strict conjunctive z_m > xi_m (Eq. 5-6) and "
                "finite-delta budget slack d_b*log(1/delta) >= c_max (Prop. 1 / Thm. 1 / Eq. 15)."
            )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# 12/12 Deterministic Selftest
# ---------------------------------------------------------------------------
def run_wave124_selftest() -> Dict[str, Any]:
    checks: List[Tuple[str, bool]] = []

    # 1. Heat exchanger 1-2 TEMA E PASS (Q=399.96 kW, Ft=0.7618)
    r1_ok = verify_heat_exchanger_ntu_ft(
        C_h_W_K=5250.0, C_c_W_K=6270.0, T_hi_C=160.0, T_ci_C=25.0,
        U_W_m2K=450.0, A_m2=18.0, config="1-2_shell_tube",
        claimed_Q_kW=399.96, claimed_Ft=0.7618,
    )
    checks.append(("g1_hx_1_2_pass", r1_ok["ok"]))

    # 2. Heat exchanger FAIL (temperature-cross trap: target T_co=110C -> P=0.6296 > P_max=0.5331)
    r1_bad = verify_heat_exchanger_ntu_ft(
        C_h_W_K=5250.0, C_c_W_K=6270.0, T_hi_C=160.0, T_ci_C=25.0,
        U_W_m2K=450.0, A_m2=18.0, config="1-2_shell_tube",
        target_T_co_C=110.0, claimed_single_shell_feasible=True,
    )
    checks.append(("g1_hx_temp_cross_trap_fail", not r1_bad["ok"]))

    # 3. Cooling tower PASS (1500 GPM, 95/85/75F, CoC=5 -> E=12.75, B=3.1575, M=15.9375)
    r2_ok = verify_cooling_tower_coc_balance(
        Q_circ_gpm=1500.0, T_hot_F=95.0, T_cold_F=85.0, T_wb_F=75.0, CoC=5.0, drift_pct=0.002,
        T_db_F=90.0, claimed_approach_F=10.0, claimed_evap_gpm=12.75,
        claimed_blowdown_gpm=3.1575, claimed_makeup_gpm=15.9375,
    )
    checks.append(("g2_cooling_tower_pass", r2_ok["ok"]))

    # 4. Cooling tower FAIL (dry-bulb approach=-5F & E/CoC blowdown=2.55 GPM traps)
    r2_bad = verify_cooling_tower_coc_balance(
        Q_circ_gpm=1500.0, T_hot_F=95.0, T_cold_F=85.0, T_wb_F=75.0, CoC=5.0, drift_pct=0.002,
        T_db_F=90.0, claimed_approach_F=-5.0, claimed_blowdown_gpm=2.55,
    )
    checks.append(("g2_cooling_tower_trap_fail", not r2_bad["ok"]))

    # 5. AASHTO LRFD Fatigue II PASS (Cat C, 5.80 ksi static, ADTT=1000, IM=15% -> 5.336 <= 5.4371)
    r3_ok = verify_aashto_lrfd_fatigue(
        category="C", delta_f_static_ksi=5.80, adtt_sl=1000.0, limit_state="Fatigue_II",
        claimed_factored_stress_ksi=5.3360, claimed_resistance_ksi=5.4371, claimed_pass=True,
    )
    checks.append(("g3_aashto_fatigue2_pass", r3_ok["ok"]))

    # 6. AASHTO LRFD Fatigue II FAIL (IM=33% trap -> 6.1712 ksi false FAIL)
    r3_bad = verify_aashto_lrfd_fatigue(
        category="C", delta_f_static_ksi=5.80, adtt_sl=1000.0, limit_state="Fatigue_II",
        claimed_factored_stress_ksi=6.1712, claimed_pass=False,
    )
    checks.append(("g3_aashto_im33_trap_fail", not r3_bad["ok"]))

    # 7. Eurocode 3 Palmgren-Miner PASS (Cat 80, 3 blocks spanning m=3, m=5, below cutoff -> D=0.6809)
    ec3_blocks = [
        {"delta_sigma_MPa": 75.0, "n_cycles": 800000.0},
        {"delta_sigma_MPa": 50.0, "n_cycles": 4000000.0},
        {"delta_sigma_MPa": 28.0, "n_cycles": 50000000.0},
    ]
    r4_ok = verify_ec3_palmgren_miner_fatigue(
        delta_sigma_C_MPa=80.0, blocks=ec3_blocks, claimed_damage_D=0.680926, claimed_pass=True,
    )
    checks.append(("g4_ec3_miner_pass", r4_ok["ok"]))

    # 8. Eurocode 3 Palmgren-Miner FAIL (ignoring Delta_sigma_L cutoff trap -> D=0.922792)
    r4_bad = verify_ec3_palmgren_miner_fatigue(
        delta_sigma_C_MPa=80.0, blocks=ec3_blocks, claimed_damage_D=0.922792, claimed_pass=True,
    )
    checks.append(("g4_ec3_cutoff_trap_fail", not r4_bad["ok"]))

    # 9. BMA-GAI Guard 1 PASS (proposed_q=0 in P_t=[0, 1])
    xi = [0.5, 0.5]
    costs = [1.0, 4.0]
    r5_ok = verify_bmagai_conjunctive_pruning(
        xi=xi, costs=costs,
        lower_bounds={0: [0.80, 0.75], 1: [0.60, 0.60], 2: [0.55, 0.55]},
        upper_bounds={0: [0.90, 0.85], 1: [0.85, 0.80], 2: [0.70, 0.62]},
        proposed_q=0, claimed_eligible=[0, 1],
    )
    checks.append(("g5_bmagai_pruning_pass", r5_ok["ok"]))

    # 10. BMA-GAI Guard 1 FAIL (conjunctive trap: q=2 has u_{2,2}=0.50 == xi_2 -> H^- = +inf)
    r5_bad = verify_bmagai_conjunctive_pruning(
        xi=xi, costs=costs,
        lower_bounds={0: [0.80, 0.75], 1: [0.60, 0.60], 2: [0.85, 0.40]},
        upper_bounds={0: [0.90, 0.85], 1: [0.85, 0.80], 2: [0.95, 0.50]},
        proposed_q=2,
    )
    checks.append(("g5_bmagai_conjunctive_trap_fail", not r5_bad["ok"]))

    # 11. BMA-GAI Guard 2 PASS (b=220, delta=0.01, k=2, C_t=1000 <= 1013.14, slack >= 4.0)
    means = [[0.90, 0.90], [0.80, 0.80], [0.70, 0.70]]
    r6_ok = verify_bmagai_budget_coverage(
        xi=xi, costs=costs, good_arm_means=means,
        epsilon=0.2, b_scale=220.0, delta=0.01, cumulative_cost=1000.0, claimed_k=2,
    )
    checks.append(("g6_bmagai_budget_pass", r6_ok["ok"]))

    # 12. BMA-GAI Guard 2 FAIL (Eq. 15 finite-delta boundary trap: b=209 -> slack=3.07 < c_max=4.0)
    r6_bad = verify_bmagai_budget_coverage(
        xi=xi, costs=costs, good_arm_means=means,
        epsilon=0.2, b_scale=209.0, delta=0.01, cumulative_cost=950.0, claimed_k=2,
    )
    checks.append(("g6_bmagai_slack_trap_fail", not r6_bad["ok"]))

    passed = sum(1 for _, ok in checks if ok)
    return {
        "wave": 124,
        "version": "v10.111",
        "passed": passed,
        "total": len(checks),
        "all_passed": passed == len(checks),
        "checks": dict(checks),
    }


if __name__ == "__main__":
    import json
    res = run_wave124_selftest()
    print(json.dumps(res, indent=2))
    assert res["all_passed"], f"Wave 124 selftest failed: {res}"
