"""
APEX-HERMES v10.108 — Wave 121 Deterministic Engineering & 2LLM Sequential Testing Guards
==========================================================================================
1. Solar PV Electrical Engineering (NEC Article 690 / IEC 62548 / Sandia PVPMC):
   - Cold-temperature string V_oc,max (NEC 690.7(A)) & hot-cell MPPT V_mp,min window check
     (catches wrong sign on beta_Voc, STC-only trap, and omitted mounting dT_rise).
   - NEC 690.8(A)(1)/(B)(1) 1.5625*I_sc OCPD/conductor sizing, 690.8(B)(2) ampacity derating,
     and two-way DC cable voltage drop 2*I_mp*L*R (catches 1.25x-only and 1-way cable traps).
2. Granular Media Filtration & Rapid Sand Filter Backwash (Ergun 1952 / Wen-Yu / Richardson-Zaki):
   - Ergun clean-bed head loss h_L = dP / (rho_f * g) with viscous Kozeny-Carman + inertial
     Burke-Plummer terms (catches inverted voidage, omitted sphericity phi_s, interstitial v_s/eps).
   - Minimum fluidization head loss h_L,mf, Ergun quadratic v_mf, and Richardson-Zaki bed
     expansion L_e = L_0*(1-eps_0)/(1-eps_e) (catches linear eps_e/eps_0 ratio & contraction traps).
3. Sequential Sampling for Binary Classification: Two LLMs are (Almost) All You Need
   (arXiv:2604.01086v3, Li et al., Sept 2026):
   - Guard 1 (Lemma 1 / Threshold Decision Rule): Asymmetric LLR boundaries A_alpha, B_alpha
     with prior log-odds delta (catches naive symmetric threshold ignoring prior delta).
   - Guard 2 (Proposition 4 / Definition 2): KL-efficiency specialist selection j_A*, j_B*
     and sign-based two-LLM routing (catches naive cheapest-per-query generalist routing).

Pure Python stdlib only. Zero external dependencies.
"""

from __future__ import annotations

import json
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. Solar PV String Sizing & NEC 690.7 / 690.8 / Two-Way DC Voltage Drop
# ---------------------------------------------------------------------------

def verify_nec690_pv_string_sizing(
    V_oc_stc: float,
    V_mp_stc: float,
    beta_Voc_per_C: float,
    beta_Vmp_per_C: float,
    T_min_C: float,
    T_amb_max_C: float,
    dT_rise_C: float,
    V_sys_max: float,
    V_mppt_min: float,
    N_s_design: int,
    claimed_V_oc_max: Optional[float] = None,
    claimed_V_mp_min: Optional[float] = None,
    claimed_N_s_max: Optional[int] = None,
    claimed_N_s_min: Optional[int] = None,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """
    Verify NEC 690.7(A) cold-temperature V_oc,max and hot-cell MPPT V_mp,min string sizing.
    Catches:
      - Wrong sign on beta_Voc (> 0 instead of < 0 for c-Si).
      - Using STC V_oc without cold-temperature correction.
      - Omitting mounting dT_rise on hot-cell V_mp,min.
    """
    errors: List[str] = []
    if V_oc_stc <= 0.0 or V_mp_stc <= 0.0 or V_sys_max <= 0.0 or N_s_design <= 0:
        return {"passed": False, "errors": ["INVALID_PV_STRING_INPUTS"]}
    if beta_Voc_per_C >= 0.0:
        errors.append(
            f"PV_BETA_VOC_SIGN_TRAP: beta_Voc={beta_Voc_per_C:+.5f}/C must be negative for crystalline Si PV"
        )
    if beta_Vmp_per_C >= 0.0:
        errors.append(
            f"PV_BETA_VMP_SIGN_TRAP: beta_Vmp={beta_Vmp_per_C:+.5f}/C must be negative for crystalline Si PV"
        )

    V_oc_cold_mod = V_oc_stc * (1.0 + beta_Voc_per_C * (T_min_C - 25.0))
    V_oc_max_exact = N_s_design * V_oc_cold_mod
    N_s_max_exact = math.floor(V_sys_max / V_oc_cold_mod)

    T_cell_max_C = T_amb_max_C + dT_rise_C
    V_mp_hot_mod = V_mp_stc * (1.0 + beta_Vmp_per_C * (T_cell_max_C - 25.0))
    V_mp_min_exact = N_s_design * V_mp_hot_mod
    N_s_min_exact = math.ceil(V_mppt_min / V_mp_hot_mod)

    if V_oc_max_exact > V_sys_max + 1e-9:
        errors.append(
            f"NEC690_7_OVERVOLTAGE: N_s={N_s_design} yields V_oc,max={V_oc_max_exact:.2f} V > V_sys,max={V_sys_max:.1f} V (max N_s={N_s_max_exact})"
        )
    if V_mp_min_exact < V_mppt_min - 1e-9:
        errors.append(
            f"PV_MPPT_UNDERVOLTAGE: N_s={N_s_design} yields hot V_mp,min={V_mp_min_exact:.2f} V < V_mppt,min={V_mppt_min:.1f} V (min N_s={N_s_min_exact})"
        )

    if claimed_V_oc_max is not None:
        rel_err = abs(claimed_V_oc_max - V_oc_max_exact) / max(V_oc_max_exact, 1e-9)
        if rel_err > rel_tol:
            V_oc_wrong_sign = N_s_design * V_oc_stc * (1.0 - beta_Voc_per_C * (T_min_C - 25.0))
            hint = " [likely wrong sign on beta_Voc]" if abs(claimed_V_oc_max - V_oc_wrong_sign) / max(V_oc_wrong_sign, 1e-9) < 0.02 else ""
            errors.append(
                f"PV_VOC_MAX_MISMATCH: claimed={claimed_V_oc_max:.2f} V vs exact={V_oc_max_exact:.2f} V (rel_err={rel_err:.2%}){hint}"
            )

    if claimed_V_mp_min is not None:
        rel_err = abs(claimed_V_mp_min - V_mp_min_exact) / max(V_mp_min_exact, 1e-9)
        if rel_err > rel_tol:
            errors.append(
                f"PV_VMP_MIN_MISMATCH: claimed={claimed_V_mp_min:.2f} V vs exact={V_mp_min_exact:.2f} V (rel_err={rel_err:.2%})"
            )

    if claimed_N_s_max is not None and claimed_N_s_max != N_s_max_exact:
        errors.append(
            f"PV_NS_MAX_MISMATCH: claimed={claimed_N_s_max} vs exact={N_s_max_exact}"
        )

    if claimed_N_s_min is not None and claimed_N_s_min != N_s_min_exact:
        errors.append(
            f"PV_NS_MIN_MISMATCH: claimed={claimed_N_s_min} vs exact={N_s_min_exact}"
        )

    return {
        "passed": len(errors) == 0,
        "V_oc_cold_mod": round(V_oc_cold_mod, 4),
        "V_oc_max": round(V_oc_max_exact, 4),
        "N_s_max": N_s_max_exact,
        "V_mp_hot_mod": round(V_mp_hot_mod, 4),
        "V_mp_min": round(V_mp_min_exact, 4),
        "N_s_min": N_s_min_exact,
        "errors": errors,
    }


def verify_nec690_current_ocpd_and_dc_vdrop(
    I_sc_A: float,
    I_mp_A: float,
    V_mp_string_V: float,
    L_oneway_m: float,
    R_ohm_per_m: float,
    cond_ampacity_90C_A: float,
    CF_temp: float,
    AF_fill: float,
    cond_ampacity_75C_A: float,
    max_vdrop_pct: float = 2.0,
    claimed_I_ocpd_A: Optional[float] = None,
    claimed_dV_DC_V: Optional[float] = None,
    claimed_vdrop_pct: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify NEC 690.8(A)(1)/(B)(1) 1.5625*I_sc sizing, 690.8(B)(2) derated ampacity,
    and two-way DC string voltage drop (factor 2 * L).
    Catches:
      - Applying only 1.25x instead of 1.5625x (-20% deficit).
      - Omitting factor 2 in two-way DC cable voltage drop (halves true drop).
      - Undersized conductor after temperature + conduit-fill derating.
    """
    errors: List[str] = []
    if I_sc_A <= 0.0 or I_mp_A <= 0.0 or V_mp_string_V <= 0.0 or L_oneway_m <= 0.0 or R_ohm_per_m <= 0.0:
        return {"passed": False, "errors": ["INVALID_NEC690_8_INPUTS"]}

    I_max_A = 1.25 * I_sc_A
    I_ocpd_exact = 1.5625 * I_sc_A
    derated_ampacity_A = cond_ampacity_90C_A * CF_temp * AF_fill

    if cond_ampacity_75C_A < I_ocpd_exact - 1e-9:
        errors.append(
            f"NEC690_8_B1_TERMINAL_UNDERSIZED: 75C ampacity {cond_ampacity_75C_A:.2f} A < 1.5625*I_sc={I_ocpd_exact:.2f} A"
        )
    if derated_ampacity_A < I_max_A - 1e-9:
        errors.append(
            f"NEC690_8_B2_DERATED_UNDERSIZED: derated ampacity {derated_ampacity_A:.2f} A < I_max={I_max_A:.2f} A"
        )

    dV_exact = 2.0 * I_mp_A * L_oneway_m * R_ohm_per_m
    vdrop_pct_exact = 100.0 * dV_exact / V_mp_string_V
    if vdrop_pct_exact > max_vdrop_pct + 1e-9:
        errors.append(
            f"PV_DC_VDROP_EXCEEDED: {vdrop_pct_exact:.3f}% > limit {max_vdrop_pct:.2f}% (dV={dV_exact:.3f} V)"
        )

    if claimed_I_ocpd_A is not None:
        rel_err = abs(claimed_I_ocpd_A - I_ocpd_exact) / max(I_ocpd_exact, 1e-9)
        if rel_err > rel_tol:
            hint = " [likely 1.25x-only trap instead of 1.5625x]" if abs(claimed_I_ocpd_A - I_max_A) / max(I_max_A, 1e-9) < 0.02 else ""
            errors.append(
                f"NEC690_8_IOCPD_MISMATCH: claimed={claimed_I_ocpd_A:.3f} A vs exact={I_ocpd_exact:.3f} A (rel_err={rel_err:.2%}){hint}"
            )

    if claimed_dV_DC_V is not None:
        rel_err = abs(claimed_dV_DC_V - dV_exact) / max(dV_exact, 1e-9)
        if rel_err > rel_tol:
            hint = " [likely 1-way cable trap missing factor 2]" if abs(claimed_dV_DC_V - 0.5 * dV_exact) / max(0.5 * dV_exact, 1e-9) < 0.02 else ""
            errors.append(
                f"PV_DC_DV_MISMATCH: claimed={claimed_dV_DC_V:.3f} V vs exact={dV_exact:.3f} V (rel_err={rel_err:.2%}){hint}"
            )

    if claimed_vdrop_pct is not None:
        rel_err = abs(claimed_vdrop_pct - vdrop_pct_exact) / max(vdrop_pct_exact, 1e-9)
        if rel_err > rel_tol:
            errors.append(
                f"PV_DC_VDROP_PCT_MISMATCH: claimed={claimed_vdrop_pct:.3f}% vs exact={vdrop_pct_exact:.3f}%"
            )

    return {
        "passed": len(errors) == 0,
        "I_max_A": round(I_max_A, 4),
        "I_ocpd_A": round(I_ocpd_exact, 4),
        "derated_ampacity_A": round(derated_ampacity_A, 4),
        "dV_DC_V": round(dV_exact, 4),
        "vdrop_pct": round(vdrop_pct_exact, 4),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# 2. Granular Media Filter Head Loss (Ergun) & Backwash Fluidization (R-Z)
# ---------------------------------------------------------------------------

def verify_ergun_clean_bed_headloss(
    L_m: float,
    eps: float,
    d_p_m: float,
    phi_s: float,
    v_s_m_s: float,
    rho_f_kg_m3: float = 998.2,
    mu_Pa_s: float = 1.002e-3,
    g_m_s2: float = 9.81,
    claimed_dP_Pa: Optional[float] = None,
    claimed_hL_m: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify Ergun (1952) packed-bed pressure drop & clean-bed head loss h_L = dP/(rho_f*g).
    Catches:
      - Inverted voidage eps^3/(1-eps)^2 (-95.2% error).
      - Omitted sphericity phi_s in (phi_s * d_p)^2 (-35.6% error).
      - Substituting interstitial velocity v_s/eps instead of superficial v_s (+146.7% error).
    """
    errors: List[str] = []
    if L_m <= 0.0 or not (0.0 < eps < 1.0) or d_p_m <= 0.0 or not (0.0 < phi_s <= 1.0) or v_s_m_s <= 0.0:
        return {"passed": False, "errors": ["INVALID_ERGUN_INPUTS"]}

    d_eff = phi_s * d_p_m
    dP_L_visc = 150.0 * ((1.0 - eps) ** 2 / (eps ** 3)) * (mu_Pa_s * v_s_m_s) / (d_eff ** 2)
    dP_L_iner = 1.75 * ((1.0 - eps) / (eps ** 3)) * (rho_f_kg_m3 * (v_s_m_s ** 2)) / d_eff
    dP_Pa = (dP_L_visc + dP_L_iner) * L_m
    h_L_m = dP_Pa / (rho_f_kg_m3 * g_m_s2)

    # Diagnostic traps
    hL_no_phi = (
        (150.0 * ((1.0 - eps) ** 2 / (eps ** 3)) * (mu_Pa_s * v_s_m_s) / (d_p_m ** 2)
         + 1.75 * ((1.0 - eps) / (eps ** 3)) * (rho_f_kg_m3 * (v_s_m_s ** 2)) / d_p_m)
        * L_m / (rho_f_kg_m3 * g_m_s2)
    )
    v_int = v_s_m_s / eps
    hL_interstitial = (
        (150.0 * ((1.0 - eps) ** 2 / (eps ** 3)) * (mu_Pa_s * v_int) / (d_eff ** 2)
         + 1.75 * ((1.0 - eps) / (eps ** 3)) * (rho_f_kg_m3 * (v_int ** 2)) / d_eff)
        * L_m / (rho_f_kg_m3 * g_m_s2)
    )

    if claimed_dP_Pa is not None:
        rel_err = abs(claimed_dP_Pa - dP_Pa) / max(dP_Pa, 1e-9)
        if rel_err > rel_tol:
            errors.append(
                f"ERGUN_DP_MISMATCH: claimed={claimed_dP_Pa:.2f} Pa vs exact={dP_Pa:.2f} Pa (rel_err={rel_err:.2%})"
            )

    if claimed_hL_m is not None:
        rel_err = abs(claimed_hL_m - h_L_m) / max(h_L_m, 1e-9)
        if rel_err > rel_tol:
            hint = ""
            if abs(claimed_hL_m - hL_no_phi) / max(hL_no_phi, 1e-9) < 0.02:
                hint = " [likely omitted sphericity phi_s]"
            elif abs(claimed_hL_m - hL_interstitial) / max(hL_interstitial, 1e-9) < 0.02:
                hint = " [likely interstitial velocity v_s/eps trap]"
            errors.append(
                f"ERGUN_HL_MISMATCH: claimed={claimed_hL_m:.6f} m vs exact={h_L_m:.6f} m (rel_err={rel_err:.2%}){hint}"
            )

    return {
        "passed": len(errors) == 0,
        "dP_Pa": round(dP_Pa, 4),
        "h_L_m": round(h_L_m, 6),
        "viscous_share_pct": round(100.0 * dP_L_visc / (dP_L_visc + dP_L_iner), 2),
        "errors": errors,
    }


def _richardson_zaki_n(Re_t: float) -> float:
    if Re_t < 0.2:
        return 4.65
    if Re_t < 1.0:
        return 4.4 * (Re_t ** -0.03)
    if Re_t < 500.0:
        return 4.4 * (Re_t ** -0.1)
    return 2.4


def verify_filter_backwash_fluidization_rz(
    L0_m: float,
    eps0: float,
    d_p_m: float,
    phi_s: float,
    rho_p_kg_m3: float,
    v_b_m_s: float,
    v_t_m_s: float,
    rho_f_kg_m3: float = 998.2,
    mu_Pa_s: float = 1.002e-3,
    g_m_s2: float = 9.81,
    claimed_hL_mf_m: Optional[float] = None,
    claimed_eps_e: Optional[float] = None,
    claimed_Le_m: Optional[float] = None,
    claimed_exp_pct: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify rapid sand filter backwash minimum fluidization head loss h_L,mf,
    Ergun quadratic v_mf, and Richardson-Zaki expanded bed depth L_e = L_0*(1-eps0)/(1-eps_e).
    Catches:
      - Linear porosity ratio L_e = L_0*(eps_e/eps_0) instead of (1-eps_0)/(1-eps_e).
      - Unphysical bed contraction (eps_e <= eps_0, e.g. from invalid Stokes v_t at Re_t >> 1).
    """
    errors: List[str] = []
    if L0_m <= 0.0 or not (0.0 < eps0 < 1.0) or rho_p_kg_m3 <= rho_f_kg_m3 or v_b_m_s <= 0.0 or v_t_m_s <= 0.0:
        return {"passed": False, "errors": ["INVALID_BACKWASH_INPUTS"]}

    h_L_mf = L0_m * (1.0 - eps0) * (rho_p_kg_m3 - rho_f_kg_m3) / rho_f_kg_m3

    # Exact Ergun quadratic for Re_mf
    Ar = rho_f_kg_m3 * (rho_p_kg_m3 - rho_f_kg_m3) * g_m_s2 * (d_p_m ** 3) / (mu_Pa_s ** 2)
    a_q = 1.75 / (phi_s * (eps0 ** 3))
    b_q = 150.0 * (1.0 - eps0) / ((phi_s ** 2) * (eps0 ** 3))
    Re_mf = (-b_q + math.sqrt(b_q * b_q + 4.0 * a_q * Ar)) / (2.0 * a_q)
    v_mf = Re_mf * mu_Pa_s / (rho_f_kg_m3 * d_p_m)

    if v_b_m_s < v_mf:
        errors.append(
            f"BACKWASH_NOT_FLUIDIZED: v_b={v_b_m_s:.6f} m/s < v_mf={v_mf:.6f} m/s"
        )

    Re_t = rho_f_kg_m3 * d_p_m * v_t_m_s / mu_Pa_s
    n_rz = _richardson_zaki_n(Re_t)
    if v_b_m_s >= v_t_m_s:
        return {"passed": False, "errors": ["BACKWASH_WASHOUT: v_b >= v_t"]}
    eps_e = (v_b_m_s / v_t_m_s) ** (1.0 / n_rz)
    if eps_e <= eps0:
        errors.append(
            f"BACKWASH_UNPHYSICAL_CONTRACTION: eps_e={eps_e:.4f} <= eps0={eps0:.4f} (likely invalid Stokes v_t at Re_t={Re_t:.1f})"
        )
    L_e = L0_m * (1.0 - eps0) / (1.0 - eps_e)
    exp_pct = 100.0 * (L_e - L0_m) / L0_m

    L_e_linear_trap = L0_m * (eps_e / eps0)

    if claimed_hL_mf_m is not None:
        rel_err = abs(claimed_hL_mf_m - h_L_mf) / max(h_L_mf, 1e-9)
        if rel_err > rel_tol:
            errors.append(
                f"BACKWASH_HLMF_MISMATCH: claimed={claimed_hL_mf_m:.6f} m vs exact={h_L_mf:.6f} m"
            )

    if claimed_eps_e is not None:
        rel_err = abs(claimed_eps_e - eps_e) / max(eps_e, 1e-9)
        if rel_err > rel_tol:
            errors.append(
                f"BACKWASH_EPSE_MISMATCH: claimed={claimed_eps_e:.6f} vs exact={eps_e:.6f}"
            )

    if claimed_Le_m is not None:
        rel_err = abs(claimed_Le_m - L_e) / max(L_e, 1e-9)
        if rel_err > rel_tol:
            hint = " [likely linear eps_e/eps_0 ratio trap]" if abs(claimed_Le_m - L_e_linear_trap) / max(L_e_linear_trap, 1e-9) < 0.005 else ""
            errors.append(
                f"BACKWASH_LE_MISMATCH: claimed={claimed_Le_m:.6f} m vs exact={L_e:.6f} m (rel_err={rel_err:.2%}){hint}"
            )

    if claimed_exp_pct is not None:
        if abs(claimed_exp_pct - exp_pct) > 1.0:
            errors.append(
                f"BACKWASH_EXP_PCT_MISMATCH: claimed={claimed_exp_pct:.2f}% vs exact={exp_pct:.2f}%"
            )

    return {
        "passed": len(errors) == 0,
        "h_L_mf_m": round(h_L_mf, 6),
        "v_mf_m_s": round(v_mf, 6),
        "n_rz": round(n_rz, 4),
        "eps_e": round(eps_e, 6),
        "L_e_m": round(L_e, 6),
        "expansion_pct": round(exp_pct, 2),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# 3. Sequential Sampling for Binary Classification: 2LLM (arXiv:2604.01086v3)
# ---------------------------------------------------------------------------

def verify_2llm_asymmetric_llr_stopping(
    xi_A: float,
    alpha: float,
    models: Dict[str, Tuple[float, float]],
    trace: Sequence[Tuple[str, str]],
    claimed_tau: Optional[int] = None,
    claimed_decision: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Guard 1 from arXiv:2604.01086v3 (Section 2.1, Lemma 1, Eqs. 1-4):
    Verifies asymmetric LLR stopping boundaries A_alpha = ln((1-alpha)/alpha) - delta,
    B_alpha = ln((1-alpha)/alpha) + delta, exact stopping time tau, and terminal decision.
    Catches naive symmetric threshold ignoring prior log-odds delta.
    """
    errors: List[str] = []
    if not (0.0 < xi_A < 1.0) or not (0.0 < alpha < min(xi_A, 1.0 - xi_A)):
        return {"passed": False, "errors": ["INVALID_2LLM_PRIOR_OR_ALPHA"]}

    delta = math.log(xi_A / (1.0 - xi_A))
    log_odds_thr = math.log((1.0 - alpha) / alpha)
    A_alpha = log_odds_thr - delta
    B_alpha = log_odds_thr + delta

    L_t = 0.0
    exact_tau: Optional[int] = None
    exact_decision: Optional[str] = None
    for idx, (m_name, y_obs) in enumerate(trace, start=1):
        if m_name not in models:
            return {"passed": False, "errors": [f"UNKNOWN_MODEL:{m_name}"]}
        gA, gB = models[m_name]
        if y_obs == "A":
            ell = math.log(gA / (1.0 - gB))
        elif y_obs == "B":
            ell = math.log((1.0 - gA) / gB)
        else:
            return {"passed": False, "errors": [f"INVALID_OBS:{y_obs}"]}
        L_t += ell
        if exact_tau is None:
            if L_t >= A_alpha - 1e-12:
                exact_tau = idx
                exact_decision = "A"
            elif L_t <= -B_alpha + 1e-12:
                exact_tau = idx
                exact_decision = "B"

    post_A = math.exp(delta + L_t) / (1.0 + math.exp(delta + L_t))
    post_B = 1.0 - post_A

    if claimed_tau != exact_tau:
        hint = ""
        if claimed_tau is not None and exact_tau is None and abs(L_t) >= log_odds_thr:
            hint = " [likely naive symmetric threshold ignoring prior log-odds delta]"
        errors.append(
            f"2LLM_STOPPING_TAU_MISMATCH: claimed_tau={claimed_tau} vs exact_tau={exact_tau} "
            f"(L_t={L_t:.6f}, A_alpha={A_alpha:.6f}, -B_alpha={-B_alpha:.6f}){hint}"
        )
    if claimed_decision != exact_decision:
        errors.append(
            f"2LLM_DECISION_MISMATCH: claimed={claimed_decision} vs exact={exact_decision} "
            f"(P(A)={post_A:.6f}, P(B)={post_B:.6f})"
        )

    return {
        "passed": len(errors) == 0,
        "delta": round(delta, 6),
        "A_alpha": round(A_alpha, 6),
        "B_alpha": round(B_alpha, 6),
        "L_final": round(L_t, 6),
        "post_A": round(post_A, 6),
        "post_B": round(post_B, 6),
        "exact_tau": exact_tau,
        "exact_decision": exact_decision,
        "errors": errors,
    }


def verify_2llm_specialist_routing(
    xi_A: float,
    alpha: float,
    models: Dict[str, Tuple[float, float, float, float]],
    c_wait: float,
    rho_wait: float,
    trace_with_actions: Sequence[Tuple[str, Optional[str]]],
    C0_budget: float = 0.0,
) -> Dict[str, Any]:
    """
    Guard 2 from arXiv:2604.01086v3 (Section 2.1, Proposition 4, Definition 2, Theorem 2):
    models maps name -> (gamma_A, gamma_B, cost_c, latency_mu).
    Verifies optimal specialists j_A*, j_B* and sign-based routing j_t = j_A* if delta + L_{t-1} >= 0 else j_B*.
    Catches naive cheapest/fastest-per-query generalist routing.
    """
    errors: List[str] = []
    if not models or not (0.0 < xi_A < 1.0) or not (0.0 < alpha < min(xi_A, 1.0 - xi_A)) or rho_wait < 1.0:
        return {"passed": False, "errors": ["INVALID_2LLM_ROUTING_INPUTS"]}

    delta = math.log(xi_A / (1.0 - xi_A))
    log_odds_thr = math.log((1.0 - alpha) / alpha)
    S_A = max(log_odds_thr - delta - C0_budget, 1e-9)
    S_B = max(log_odds_thr + delta - C0_budget, 1e-9)

    obj_A: Dict[str, float] = {}
    obj_B: Dict[str, float] = {}
    for name, (gA, gB, c_j, mu_j) in models.items():
        I_A = gA * math.log(gA / (1.0 - gB)) + (1.0 - gA) * math.log((1.0 - gA) / gB)
        I_B = gB * math.log(gB / (1.0 - gA)) + (1.0 - gB) * math.log((1.0 - gB) / gA)
        kap_A, eta_A = c_j / I_A, mu_j / I_A
        kap_B, eta_B = c_j / I_B, mu_j / I_B
        obj_A[name] = S_A * kap_A + c_wait * ((S_A * eta_A) ** rho_wait)
        obj_B[name] = S_B * kap_B + c_wait * ((S_B * eta_B) ** rho_wait)

    j_A_star = min(obj_A, key=lambda k: obj_A[k])
    j_B_star = min(obj_B, key=lambda k: obj_B[k])

    L_prev = 0.0
    for step_idx, (claimed_j, y_obs) in enumerate(trace_with_actions, start=1):
        expected_j = j_A_star if (delta + L_prev) >= 0.0 else j_B_star
        if claimed_j != expected_j:
            errors.append(
                f"2LLM_ROUTING_SUBOPTIMAL_STEP_{step_idx}: claimed={claimed_j} vs optimal={expected_j} "
                f"(delta+L={delta + L_prev:+.6f})"
            )
        if y_obs is not None:
            if claimed_j not in models:
                return {"passed": False, "errors": [f"UNKNOWN_MODEL:{claimed_j}"]}
            gA, gB, _, _ = models[claimed_j]
            L_prev += math.log(gA / (1.0 - gB)) if y_obs == "A" else math.log((1.0 - gA) / gB)

    return {
        "passed": len(errors) == 0,
        "j_A_star": j_A_star,
        "j_B_star": j_B_star,
        "obj_A": {k: round(v, 6) for k, v in obj_A.items()},
        "obj_B": {k: round(v, 6) for k, v in obj_B.items()},
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Repair Hint Builder for serve.py
# ---------------------------------------------------------------------------

def build_wave121_solarpv_ergun_2llm_hint(findings: Any) -> str:
    txt = str(findings).lower()
    hints: List[str] = []
    if any(k in txt for k in ("nec690", "pv_", "solarpv", "voc", "vdrop", "ocpd", "wave121_pv")):
        hints.append(
            "NEC690-PV: Keep beta_Voc<0 so cold T_min INCREASES V_oc, include mounting dT_rise in hot V_mp,min, "
            "size OCPD/conductor at 1.5625*I_sc (NOT 1.25x), and use factor 2*L in DC cable voltage drop."
        )
    if any(k in txt for k in ("ergun", "backwash", "fluidiz", "richardson", "wave121_ergun", "wave121_backwash")):
        hints.append(
            "ERGUN-BACKWASH: Use superficial velocity v_s (NOT v_s/eps), include sphericity phi_s in (phi_s*d_p)^2, "
            "keep (1-eps)^2/eps^3, and compute expanded depth L_e = L_0*(1-eps0)/(1-eps_e)."
        )
    if any(k in txt for k in ("2llm", "2604.01086", "llr", "specialist", "wave121_2llm")):
        hints.append(
            "2LLM-2604.01086: Use asymmetric boundaries A_alpha=ln((1-a)/a)-delta and B_alpha=ln((1-a)/a)+delta, "
            "and route via sign(delta+L_{t-1}) between KL-optimal specialists j_A* and j_B* (Prop. 4)."
        )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# 12/12 Self-Test Suite (6 Nominal PASS + 6 Realistic Sabotage FAIL)
# ---------------------------------------------------------------------------

def run_wave121_selftest() -> Dict[str, Any]:
    results: Dict[str, bool] = {}

    # T01: NEC 690.7 PV string sizing PASS (N_s=17 in [16, 17] for 1000 V commercial)
    r1 = verify_nec690_pv_string_sizing(
        V_oc_stc=49.8, V_mp_stc=41.9, beta_Voc_per_C=-0.0029, beta_Vmp_per_C=-0.0035,
        T_min_C=-15.0, T_amb_max_C=40.0, dT_rise_C=30.0, V_sys_max=1000.0, V_mppt_min=540.0,
        N_s_design=17, claimed_V_oc_max=944.81, claimed_V_mp_min=600.11, claimed_N_s_max=17, claimed_N_s_min=16,
    )
    results["T01_nec690_string_pass"] = r1["passed"]

    # T02: NEC 690.7 wrong sign on beta_Voc (+22.27% overvoltage with N_s=22) FAIL
    r2 = verify_nec690_pv_string_sizing(
        V_oc_stc=49.8, V_mp_stc=41.9, beta_Voc_per_C=-0.0029, beta_Vmp_per_C=-0.0035,
        T_min_C=-15.0, T_amb_max_C=40.0, dT_rise_C=30.0, V_sys_max=1000.0, V_mppt_min=540.0,
        N_s_design=22, claimed_V_oc_max=968.51, claimed_N_s_max=22,
    )
    results["T02_nec690_voc_overvolt_fail"] = (not r2["passed"]) and any("NEC690_7_OVERVOLTAGE" in e for e in r2["errors"])

    # T03: NEC 690.8 1.5625*I_sc + derating (#8 AWG Cu) + two-way DC vdrop PASS
    r3 = verify_nec690_current_ocpd_and_dc_vdrop(
        I_sc_A=13.90, I_mp_A=13.13, V_mp_string_V=670.40, L_oneway_m=45.0, R_ohm_per_m=0.005242,
        cond_ampacity_90C_A=55.0, CF_temp=0.58, AF_fill=0.70, cond_ampacity_75C_A=50.0,
        max_vdrop_pct=2.0, claimed_I_ocpd_A=21.7188, claimed_dV_DC_V=6.194, claimed_vdrop_pct=0.924,
    )
    results["T03_nec690_8_vdrop_pass"] = r3["passed"]

    # T04: NEC 690.8 1.25x-only + 1-way cable drop trap FAIL
    r4 = verify_nec690_current_ocpd_and_dc_vdrop(
        I_sc_A=13.90, I_mp_A=13.13, V_mp_string_V=335.20, L_oneway_m=75.0, R_ohm_per_m=0.005242,
        cond_ampacity_90C_A=55.0, CF_temp=0.58, AF_fill=0.70, cond_ampacity_75C_A=50.0,
        max_vdrop_pct=2.0, claimed_I_ocpd_A=17.375, claimed_dV_DC_V=5.162,
    )
    results["T04_nec690_8_traps_fail"] = (
        (not r4["passed"])
        and any("1.25x-only" in e for e in r4["errors"])
        and any("1-way cable" in e for e in r4["errors"])
    )

    # T05: Ergun clean-bed head loss PASS (h_L = 0.603872 m)
    r5 = verify_ergun_clean_bed_headloss(
        L_m=0.70, eps=0.42, d_p_m=6.0e-4, phi_s=0.80, v_s_m_s=10.0 / 3600.0,
        claimed_dP_Pa=5913.32, claimed_hL_m=0.603872,
    )
    results["T05_ergun_clean_bed_pass"] = r5["passed"]

    # T06: Ergun omitted sphericity phi_s (-35.58% trap) FAIL
    r6 = verify_ergun_clean_bed_headloss(
        L_m=0.70, eps=0.42, d_p_m=6.0e-4, phi_s=0.80, v_s_m_s=10.0 / 3600.0,
        claimed_hL_m=0.388992,
    )
    results["T06_ergun_no_phi_fail"] = (not r6["passed"]) and any("sphericity" in e for e in r6["errors"])

    # T07: Rapid sand backwash fluidization + Richardson-Zaki expansion PASS (+29.76%)
    r7 = verify_filter_backwash_fluidization_rz(
        L0_m=0.70, eps0=0.42, d_p_m=6.0e-4, phi_s=0.80, rho_p_kg_m3=2650.0,
        v_b_m_s=60.0 / 3600.0, v_t_m_s=0.094979,
        claimed_hL_mf_m=0.671840, claimed_eps_e=0.553032, claimed_Le_m=0.908343, claimed_exp_pct=29.76,
    )
    results["T07_backwash_rz_pass"] = r7["passed"]

    # T08: Backwash linear porosity ratio trap + Stokes contraction trap FAIL
    r8 = verify_filter_backwash_fluidization_rz(
        L0_m=0.70, eps0=0.42, d_p_m=6.0e-4, phi_s=0.80, rho_p_kg_m3=2650.0,
        v_b_m_s=60.0 / 3600.0, v_t_m_s=0.3234,
        claimed_Le_m=0.921720,
    )
    results["T08_backwash_contraction_fail"] = (not r8["passed"]) and any("BACKWASH_UNPHYSICAL_CONTRACTION" in e for e in r8["errors"])

    # T09: 2LLM asymmetric LLR stopping PASS (tau=3, D=B)
    models_llr = {"M1": (0.90, 0.65), "M2": (0.65, 0.92), "M3": (0.78, 0.78)}
    r9 = verify_2llm_asymmetric_llr_stopping(
        xi_A=0.70, alpha=0.05, models=models_llr,
        trace=[("M2", "B"), ("M1", "B"), ("M1", "B")],
        claimed_tau=3, claimed_decision="B",
    )
    results["T09_2llm_llr_stop_pass"] = r9["passed"]

    # T10: 2LLM naive symmetric threshold trap FAIL (premature stop at tau=2, P(B)=0.9477 < 0.95)
    r10 = verify_2llm_asymmetric_llr_stopping(
        xi_A=0.70, alpha=0.05, models=models_llr,
        trace=[("M1", "B"), ("M1", "B")],
        claimed_tau=2, claimed_decision="B",
    )
    results["T10_2llm_symmetric_trap_fail"] = (not r10["passed"]) and any("prior log-odds delta" in e for e in r10["errors"])

    # T11: 2LLM specialist routing PASS (M2 when delta+L>=0, then switch to M1 after M2->B)
    models_rt = {
        "M1": (0.90, 0.65, 0.020, 1.0),
        "M2": (0.65, 0.92, 0.020, 1.0),
        "M3": (0.78, 0.78, 0.018, 0.9),
    }
    r11 = verify_2llm_specialist_routing(
        xi_A=0.70, alpha=0.05, models=models_rt, c_wait=0.005, rho_wait=1.5,
        trace_with_actions=[("M2", "B"), ("M1", None)],
    )
    results["T11_2llm_routing_pass"] = r11["passed"] and r11["j_A_star"] == "M2" and r11["j_B_star"] == "M1"

    # T12: 2LLM naive cheapest/fastest generalist M3 trap FAIL
    r12 = verify_2llm_specialist_routing(
        xi_A=0.70, alpha=0.05, models=models_rt, c_wait=0.005, rho_wait=1.5,
        trace_with_actions=[("M3", "B"), ("M3", None)],
    )
    results["T12_2llm_generalist_trap_fail"] = (not r12["passed"]) and len(r12["errors"]) >= 2

    passed_count = sum(1 for v in results.values() if v)
    return {
        "passed": passed_count == len(results),
        "passed_count": passed_count,
        "total": len(results),
        "tests": results,
    }


if __name__ == "__main__":
    out = run_wave121_selftest()
    print(json.dumps(out, indent=2))
    if not out["passed"]:
        raise SystemExit(1)
