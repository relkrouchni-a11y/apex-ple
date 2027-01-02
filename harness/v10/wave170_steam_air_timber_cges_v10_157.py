"""APEX-HERMES v10.157 (Wave 170) — Deterministic Industrial Piping, Timber EC5 & CGES Guards.

Pure Python 3 stdlib module implementing:
1. Saturated Steam Velocity & Condensate Flash Steam Piping Guard (Spirax Sarco / DOE).
2. Industrial Compressed Air FAD/Actual Velocity & Pressure Drop Guard (Atlas Copco / Darcy-Weisbach).
3. Structural Timber & Glulam Beam Design Guard (Eurocode 5 EN 1995-1-1 / EN 338 / EN 14080).
4. CGES Confidence-Guided Early Stopping Controller & Empirical Drift Gate (arXiv:2511.02603v2).
"""

from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# 1. Saturated Steam & Condensate Flash Steam Piping (SI)
# ---------------------------------------------------------------------------

def verify_saturated_steam_and_flash(
    mass_flow_kg_h: float,
    vg_m3_kg: float,
    pipe_id_mm: float,
    hf1_kj_kg: float,
    hf2_kj_kg: float,
    hfg2_kj_kg: float,
    v_limit_m_s: float = 25.0,
    condensate_flow_kg_h: Optional[float] = None,
    t_cond_c: float = 99.63,
    t_makeup_c: float = 15.0,
    cp_water_kj_kg_k: float = 4.19,
    claimed_velocity_m_s: Optional[float] = None,
    claimed_flash_fraction: Optional[float] = None,
    hg2_kj_kg: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Verify saturated steam pipe velocity and condensate flash steam recovery (SI)."""
    if mass_flow_kg_h <= 0 or vg_m3_kg <= 0 or pipe_id_mm <= 0 or hfg2_kj_kg <= 0 or v_limit_m_s <= 0:
        raise ValueError("All physical steam/pipe inputs must be strictly positive.")

    m_dot_kg_s = mass_flow_kg_h / 3600.0
    d_m = pipe_id_mm / 1000.0
    area_m2 = math.pi * (d_m ** 2) / 4.0
    v_actual_m_s = (m_dot_kg_s * vg_m3_kg) / area_m2

    area_min_m2 = (m_dot_kg_s * vg_m3_kg) / v_limit_m_s
    d_min_mm = math.sqrt(4.0 * area_min_m2 / math.pi) * 1000.0

    # Flash steam fraction across steam trap: f_flash = max(0, (h_f1 - h_f2) / h_fg2)
    f_flash = max(0.0, (hf1_kj_kg - hf2_kj_kg) / hfg2_kj_kg)
    m_cond_kg_h = mass_flow_kg_h if condensate_flow_kg_h is None else condensate_flow_kg_h
    m_flash_kg_h = f_flash * m_cond_kg_h
    m_flash_kg_s = m_flash_kg_h / 3600.0
    q_flash_kw = m_flash_kg_s * hfg2_kj_kg

    m_liq_rem_kg_h = (1.0 - f_flash) * m_cond_kg_h
    q_cond_sensible_kw = (m_liq_rem_kg_h / 3600.0) * cp_water_kj_kg_k * max(0.0, t_cond_c - t_makeup_c)

    flags: List[str] = []
    if v_actual_m_s > 40.0:
        flags.append(f"STEAM_VELOCITY_EROSION_LIMIT: {v_actual_m_s:.4f} m/s > 40.0 m/s max")
    elif v_actual_m_s > v_limit_m_s:
        flags.append(f"STEAM_VELOCITY_EXCEEDS_TARGET: {v_actual_m_s:.4f} m/s > {v_limit_m_s:.2f} m/s")

    if claimed_velocity_m_s is not None:
        rel_err = abs(claimed_velocity_m_s - v_actual_m_s) / max(v_actual_m_s, 1e-12)
        if rel_err > tol_rel:
            flags.append(
                f"CLAIMED_STEAM_VELOCITY_MISMATCH: claimed={claimed_velocity_m_s:.4f} vs exact={v_actual_m_s:.4f} m/s ({rel_err*100:.2f}%)"
            )

    if claimed_flash_fraction is not None:
        rel_err_f = abs(claimed_flash_fraction - f_flash) / max(f_flash, 1e-12)
        if rel_err_f > tol_rel:
            trap_note = ""
            if hg2_kj_kg is not None and hg2_kj_kg > 0:
                bogus_hg = max(0.0, (hf1_kj_kg - hf2_kj_kg) / hg2_kj_kg)
                if abs(claimed_flash_fraction - bogus_hg) / max(bogus_hg, 1e-12) < 0.02:
                    trap_note = " [TRAP: used total enthalpy h_g2 instead of latent heat h_fg2]"
            flags.append(
                f"CLAIMED_FLASH_FRACTION_MISMATCH: claimed={claimed_flash_fraction:.6f} vs exact={f_flash:.6f} ({rel_err_f*100:.2f}%){trap_note}"
            )

    return {
        "m_dot_kg_s": m_dot_kg_s,
        "area_m2": area_m2,
        "v_actual_m_s": v_actual_m_s,
        "d_min_mm": d_min_mm,
        "velocity_pass": v_actual_m_s <= v_limit_m_s,
        "f_flash": f_flash,
        "m_flash_kg_h": m_flash_kg_h,
        "q_flash_kw": q_flash_kw,
        "m_liq_rem_kg_h": m_liq_rem_kg_h,
        "q_cond_sensible_kw": q_cond_sensible_kw,
        "flags": flags,
        "pass": len(flags) == 0,
    }


# ---------------------------------------------------------------------------
# 2. Industrial Compressed Air Pipe Sizing & Pressure Drop (SI)
# ---------------------------------------------------------------------------

def verify_compressed_air_piping(
    q_fad_l_s: float,
    p_gauge_bar: float,
    pipe_id_mm: float,
    equiv_length_m: float,
    p_atm_bar: float = 1.01325,
    t_line_c: float = 35.0,
    t_ref_c: float = 20.0,
    roughness_mm: float = 0.045,
    mu_pa_s: float = 1.895e-5,
    dp_limit_bar: float = 0.10,
    v_header_limit_m_s: float = 7.0,
    v_max_m_s: float = 9.0,
    claimed_dp_bar: Optional[float] = None,
    claimed_velocity_m_s: Optional[float] = None,
    tol_rel: float = 0.03,
) -> Dict[str, Any]:
    """Verify compressed air FAD->actual flow, velocity, Atlas Copco dP, and Darcy-Weisbach cross-check."""
    if q_fad_l_s <= 0 or pipe_id_mm <= 0 or equiv_length_m <= 0 or p_atm_bar <= 0:
        raise ValueError("Flow, pipe ID, length, and atmospheric pressure must be positive.")

    p_abs_bar = p_gauge_bar + p_atm_bar
    if p_abs_bar <= 0:
        raise ValueError("Absolute pressure must be positive.")

    t_k = t_line_c + 273.15
    t0_k = t_ref_c + 273.15
    q_fad_m3_s = q_fad_l_s / 1000.0
    d_m = pipe_id_mm / 1000.0
    area_m2 = math.pi * (d_m ** 2) / 4.0

    # Isothermal and temperature-corrected actual flow
    q_actual_iso_m3_s = q_fad_m3_s * (p_atm_bar / p_abs_bar)
    q_actual_m3_s = q_actual_iso_m3_s * (t_k / t0_k)
    v_iso_m_s = q_actual_iso_m3_s / area_m2
    v_actual_m_s = q_actual_m3_s / area_m2

    # Atlas Copco empirical metric formula: dP [bar] = 450 * q_c[L/s]^1.85 * L[m] / (d[mm]^5 * P_abs[bar(a)])
    dp_atlas_bar = (450.0 * (q_fad_l_s ** 1.85) * equiv_length_m) / ((pipe_id_mm ** 5) * p_abs_bar)

    # Darcy-Weisbach cross-check with ideal-gas air density and Swamee-Jain friction factor
    r_air = 287.058  # J/(kg*K)
    rho_kg_m3 = (p_abs_bar * 1e5) / (r_air * t_k)
    re = (rho_kg_m3 * v_actual_m_s * d_m) / mu_pa_s
    eps_m = roughness_mm / 1000.0
    if re > 2300.0:
        f_darcy = 0.25 / (math.log10((eps_m / (3.7 * d_m)) + (5.74 / (re ** 0.9))) ** 2)
    else:
        f_darcy = 64.0 / max(re, 1e-9)
    dp_darcy_pa = f_darcy * (equiv_length_m / d_m) * (rho_kg_m3 * (v_actual_m_s ** 2) / 2.0)
    dp_darcy_bar = dp_darcy_pa / 1e5

    flags: List[str] = []
    if v_actual_m_s > v_max_m_s:
        flags.append(f"AIR_VELOCITY_EXCEEDS_MAX: {v_actual_m_s:.4f} m/s > {v_max_m_s:.2f} m/s")
    elif v_actual_m_s > v_header_limit_m_s:
        flags.append(f"AIR_VELOCITY_ABOVE_HEADER_TARGET: {v_actual_m_s:.4f} m/s > {v_header_limit_m_s:.2f} m/s")

    if dp_atlas_bar > dp_limit_bar:
        flags.append(f"AIR_DP_EXCEEDS_LIMIT: {dp_atlas_bar:.6f} bar > {dp_limit_bar:.2f} bar")

    if claimed_velocity_m_s is not None:
        rel_v = abs(claimed_velocity_m_s - v_actual_m_s) / max(v_actual_m_s, 1e-12)
        if rel_v > tol_rel:
            v_fad_trap = q_fad_m3_s / area_m2
            trap_note = ""
            if abs(claimed_velocity_m_s - v_fad_trap) / max(v_fad_trap, 1e-12) < 0.03:
                trap_note = " [TRAP: used uncompressed FAD directly without P_atm/P_abs ratio]"
            flags.append(
                f"CLAIMED_AIR_VELOCITY_MISMATCH: claimed={claimed_velocity_m_s:.4f} vs exact={v_actual_m_s:.4f} m/s ({rel_v*100:.2f}%){trap_note}"
            )

    if claimed_dp_bar is not None:
        rel_dp = abs(claimed_dp_bar - dp_atlas_bar) / max(dp_atlas_bar, 1e-12)
        if rel_dp > tol_rel:
            trap_note = ""
            if p_gauge_bar > 0:
                dp_gauge_trap = (450.0 * (q_fad_l_s ** 1.85) * equiv_length_m) / ((pipe_id_mm ** 5) * p_gauge_bar)
                if abs(claimed_dp_bar - dp_gauge_trap) / max(dp_gauge_trap, 1e-12) < 0.02:
                    trap_note = " [TRAP: used gauge pressure P_g instead of absolute P_abs = P_g + 1.01325]"
            if not trap_note and abs(claimed_dp_bar - dp_darcy_bar * 0.25) / max(dp_darcy_bar * 0.25, 1e-12) < 0.05:
                trap_note = " [TRAP: Fanning f_F used in Darcy equation (-75%)]"
            elif not trap_note and abs(claimed_dp_bar - dp_darcy_bar * 4.0) / max(dp_darcy_bar * 4.0, 1e-12) < 0.05:
                trap_note = " [TRAP: Darcy f_D used in 4*f_F Fanning equation (+300%)]"
            flags.append(
                f"CLAIMED_AIR_DP_MISMATCH: claimed={claimed_dp_bar:.6f} vs exact={dp_atlas_bar:.6f} bar ({rel_dp*100:.2f}%){trap_note}"
            )

    return {
        "p_abs_bar": p_abs_bar,
        "q_actual_iso_m3_s": q_actual_iso_m3_s,
        "q_actual_m3_s": q_actual_m3_s,
        "v_iso_m_s": v_iso_m_s,
        "v_actual_m_s": v_actual_m_s,
        "dp_atlas_bar": dp_atlas_bar,
        "dp_darcy_bar": dp_darcy_bar,
        "rho_kg_m3": rho_kg_m3,
        "reynolds": re,
        "f_darcy": f_darcy,
        "flags": flags,
        "pass": len(flags) == 0,
    }


# ---------------------------------------------------------------------------
# 3. Structural Timber & Glulam Beam Design (Eurocode 5 EN 1995-1-1)
# ---------------------------------------------------------------------------

EC5_GRADES: Dict[str, Dict[str, Any]] = {
    "C24": {
        "type": "solid",
        "fm_k": 24.0,
        "fv_k": 4.0,
        "E0_mean": 11000.0,
        "E0_05": 7400.0,
        "gamma_M": 1.30,
    },
    "GL24h": {
        "type": "glulam",
        "fm_k": 24.0,
        "fv_k": 3.5,
        "E0_mean": 11500.0,
        "E0_05": 9600.0,
        "gamma_M": 1.25,
    },
    "GL28h": {
        "type": "glulam",
        "fm_k": 28.0,
        "fv_k": 3.5,
        "E0_mean": 12600.0,
        "E0_05": 10500.0,
        "gamma_M": 1.25,
    },
}

EC5_KMOD: Dict[Tuple[int, str], float] = {
    (1, "permanent"): 0.60,
    (1, "long"): 0.70,
    (1, "medium"): 0.80,
    (1, "short"): 0.90,
    (1, "instantaneous"): 1.10,
    (2, "permanent"): 0.60,
    (2, "long"): 0.70,
    (2, "medium"): 0.80,
    (2, "short"): 0.90,
    (2, "instantaneous"): 1.10,
    (3, "permanent"): 0.50,
    (3, "long"): 0.55,
    (3, "medium"): 0.65,
    (3, "short"): 0.70,
    (3, "instantaneous"): 0.90,
}

EC5_KDEF: Dict[int, float] = {1: 0.60, 2: 0.80, 3: 2.00}


def verify_eurocode5_timber_beam(
    grade: str,
    b_mm: float,
    h_mm: float,
    span_mm: float,
    g_k_kn_m: float,
    q_k_kn_m: float,
    service_class: int = 1,
    load_duration: str = "medium",
    psi2: float = 0.30,
    laterally_braced: bool = False,
    load_at_compression_edge: bool = True,
    k_cr: float = 0.67,
    claimed_k_crit: Optional[float] = None,
    claimed_tau_d_mpa: Optional[float] = None,
    claimed_u_fin_mm: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Verify simply-supported rectangular solid timber or glulam beam per EN 1995-1-1."""
    if grade not in EC5_GRADES:
        raise ValueError(f"Unsupported EC5 grade '{grade}'. Supported: {sorted(EC5_GRADES)}")
    if (service_class, load_duration) not in EC5_KMOD:
        raise ValueError(f"Invalid (service_class={service_class}, load_duration={load_duration}).")
    if b_mm <= 0 or h_mm <= 0 or span_mm <= 0 or k_cr <= 0:
        raise ValueError("Geometry and k_cr must be strictly positive.")

    mat = EC5_GRADES[grade]
    k_mod = EC5_KMOD[(service_class, load_duration)]
    k_def = EC5_KDEF[service_class]
    gamma_m = float(mat["gamma_M"])

    # Size factor k_h (EN 1995-1-1 §3.2 / §3.3)
    if mat["type"] == "glulam" and h_mm < 600.0:
        k_h = min((600.0 / h_mm) ** 0.1, 1.1)
    elif mat["type"] == "solid" and h_mm < 150.0:
        k_h = min((150.0 / h_mm) ** 0.2, 1.3)
    else:
        k_h = 1.0

    fm_k_eff = mat["fm_k"] * k_h
    fm_d = k_mod * fm_k_eff / gamma_m
    fv_d = k_mod * mat["fv_k"] / gamma_m

    w_y = b_mm * (h_mm ** 2) / 6.0
    i_y = b_mm * (h_mm ** 3) / 12.0

    # ULS actions (1 kN/m = 1 N/mm)
    q_d = 1.35 * g_k_kn_m + 1.50 * q_k_kn_m
    m_d_n_mm = q_d * (span_mm ** 2) / 8.0
    v_d_n = q_d * span_mm / 2.0

    sigma_m_d = m_d_n_mm / w_y

    # Lateral-torsional buckling (EN 1995-1-1 §6.3.3, Table 6.1 UDL = 0.9*L + 2*h if top loaded)
    if laterally_braced:
        l_ef = 0.0
        sigma_m_crit = float("inf")
        lambda_rel_m = 0.0
        k_crit = 1.0
    else:
        l_ef = 0.9 * span_mm + (2.0 * h_mm if load_at_compression_edge else 0.0)
        sigma_m_crit = (0.78 * (b_mm ** 2) / (h_mm * l_ef)) * mat["E0_05"]
        lambda_rel_m = math.sqrt(fm_k_eff / sigma_m_crit)
        if lambda_rel_m <= 0.75:
            k_crit = 1.0
        elif lambda_rel_m <= 1.4:
            k_crit = 1.56 - 0.75 * lambda_rel_m
        else:
            k_crit = 1.0 / (lambda_rel_m ** 2)

    bending_util = sigma_m_d / (k_crit * fm_d)

    # Shear with crack factor k_cr = 0.67 (EN 1995-1-1 §6.1.7)
    tau_d = (1.5 * v_d_n) / (k_cr * b_mm * h_mm)
    shear_util = tau_d / fv_d

    # SLS bending deflection with creep (EN 1995-1-1 §2.2.3)
    u_inst_g = (5.0 * g_k_kn_m * (span_mm ** 4)) / (384.0 * mat["E0_mean"] * i_y)
    u_inst_q = (5.0 * q_k_kn_m * (span_mm ** 4)) / (384.0 * mat["E0_mean"] * i_y)
    u_inst_tot = u_inst_g + u_inst_q
    u_fin_ec5 = u_inst_g * (1.0 + k_def) + u_inst_q * (1.0 + psi2 * k_def)
    u_fin_simple = u_inst_tot * (1.0 + k_def)

    flags: List[str] = []
    if bending_util > 1.0:
        flags.append(f"EC5_BENDING_LTB_FAIL: utilization={bending_util*100:.2f}% > 100%")
    if shear_util > 1.0:
        flags.append(f"EC5_SHEAR_FAIL: utilization={shear_util*100:.2f}% > 100%")

    if claimed_k_crit is not None and not laterally_braced:
        rel_k = abs(claimed_k_crit - k_crit) / max(k_crit, 1e-12)
        if rel_k > tol_rel:
            sigma_crit_emean = (0.78 * (b_mm ** 2) / (h_mm * l_ef)) * mat["E0_mean"]
            lam_emean = math.sqrt(fm_k_eff / sigma_crit_emean)
            k_crit_emean = 1.0 if lam_emean <= 0.75 else (1.56 - 0.75 * lam_emean if lam_emean <= 1.4 else 1.0 / (lam_emean ** 2))
            trap_note = ""
            if abs(claimed_k_crit - k_crit_emean) / max(k_crit_emean, 1e-12) < 0.02:
                trap_note = " [TRAP: used E_0,mean instead of E_0.05 in sigma_m,crit]"
            flags.append(
                f"CLAIMED_K_CRIT_MISMATCH: claimed={claimed_k_crit:.6f} vs exact={k_crit:.6f} ({rel_k*100:.2f}%){trap_note}"
            )

    if claimed_tau_d_mpa is not None:
        rel_t = abs(claimed_tau_d_mpa - tau_d) / max(tau_d, 1e-12)
        if rel_t > tol_rel:
            tau_no_kcr = (1.5 * v_d_n) / (b_mm * h_mm)
            trap_note = ""
            if abs(claimed_tau_d_mpa - tau_no_kcr) / max(tau_no_kcr, 1e-12) < 0.02:
                trap_note = " [TRAP: omitted EN 1995-1-1 crack factor k_cr=0.67 (-33% unsafe)]"
            flags.append(
                f"CLAIMED_TAU_D_MISMATCH: claimed={claimed_tau_d_mpa:.6f} vs exact={tau_d:.6f} MPa ({rel_t*100:.2f}%){trap_note}"
            )

    if claimed_u_fin_mm is not None:
        rel_u_ec5 = abs(claimed_u_fin_mm - u_fin_ec5) / max(u_fin_ec5, 1e-12)
        rel_u_simple = abs(claimed_u_fin_mm - u_fin_simple) / max(u_fin_simple, 1e-12)
        if min(rel_u_ec5, rel_u_simple) > tol_rel:
            trap_note = ""
            if abs(claimed_u_fin_mm - u_inst_tot) / max(u_inst_tot, 1e-12) < 0.02:
                trap_note = " [TRAP: omitted creep factor (1 + k_def)]"
            flags.append(
                f"CLAIMED_U_FIN_MISMATCH: claimed={claimed_u_fin_mm:.4f} vs ec5={u_fin_ec5:.4f} / simple={u_fin_simple:.4f} mm{trap_note}"
            )

    return {
        "grade": grade,
        "k_mod": k_mod,
        "k_def": k_def,
        "gamma_m": gamma_m,
        "k_h": k_h,
        "fm_d_mpa": fm_d,
        "fv_d_mpa": fv_d,
        "m_d_kn_m": m_d_n_mm / 1e6,
        "v_d_kn": v_d_n / 1e3,
        "sigma_m_d_mpa": sigma_m_d,
        "l_ef_mm": l_ef,
        "sigma_m_crit_mpa": sigma_m_crit,
        "lambda_rel_m": lambda_rel_m,
        "k_crit": k_crit,
        "bending_util": bending_util,
        "tau_d_mpa": tau_d,
        "shear_util": shear_util,
        "u_inst_g_mm": u_inst_g,
        "u_inst_q_mm": u_inst_q,
        "u_inst_tot_mm": u_inst_tot,
        "u_fin_ec5_mm": u_fin_ec5,
        "u_fin_simple_mm": u_fin_simple,
        "flags": flags,
        "pass": len(flags) == 0,
    }


# ---------------------------------------------------------------------------
# 4. CGES: Confidence-Guided Early Stopping (arXiv:2511.02603v2)
# ---------------------------------------------------------------------------

def _clip_prob(c: float, eps: float = 1e-6) -> float:
    return min(max(float(c), eps), 1.0 - eps)


def cges_log_odds(c: float, k_support: int, eps: float = 1e-6) -> float:
    """Numerically stable log-odds l_K(c) = log(c * (K - 1) / (1 - c)) (Theorem 3.5)."""
    if k_support < 2:
        raise ValueError("k_support must be >= 2.")
    p = _clip_prob(c, eps=eps)
    return math.log((p * (k_support - 1)) / (1.0 - p))


def cges_score_logodds(
    samples: Sequence[Tuple[str, float]],
    candidates: Optional[Sequence[str]] = None,
    other_label: str = "OTHER",
    eps: float = 1e-6,
) -> Dict[str, Any]:
    """Compute exact normalized CGES posterior X_i^(m) via log-odds softmax."""
    if not samples:
        raise ValueError("samples must be non-empty.")

    if candidates is None:
        seen: List[str] = []
        for ans, _ in samples:
            if ans not in seen:
                seen.append(ans)
        support = seen + ([other_label] if other_label not in seen else [])
    else:
        support = list(candidates)
        for ans, _ in samples:
            if ans not in support:
                support.append(ans)

    k_support = len(support)
    if k_support < 2:
        support.append(other_label)
        k_support = len(support)

    z_scores: Dict[str, float] = {cand: 0.0 for cand in support}
    for ans, conf in samples:
        z_scores[ans] += cges_log_odds(conf, k_support, eps=eps)

    z_max = max(z_scores.values())
    unnorm = {cand: math.exp(z - z_max) for cand, z in z_scores.items()}
    denom = sum(unnorm.values())
    posteriors = {cand: val / denom for cand, val in unnorm.items()}

    best_answer = max(support, key=lambda c: posteriors[c])
    best_prob = posteriors[best_answer]
    return {
        "k_support": k_support,
        "posteriors": posteriors,
        "best_answer": best_answer,
        "best_prob": best_prob,
        "cond_error_bound": 1.0 - best_prob,
    }


def cges_early_stopping_controller(
    stream: Sequence[Tuple[str, float]],
    gamma: float = 0.90,
    max_budget: int = 16,
    min_samples: int = 1,
    fixed_candidates: Optional[Sequence[str]] = None,
    other_label: str = "OTHER",
) -> Dict[str, Any]:
    """Run sequential CGES stopping rule T = min(tau_gamma, B) on a trajectory stream."""
    if not (0.5 <= gamma < 1.0):
        raise ValueError("gamma must be in [0.5, 1.0).")
    if max_budget < 1 or min_samples < 1:
        raise ValueError("max_budget and min_samples must be >= 1.")

    observed: List[Tuple[str, float]] = []
    last_eval: Optional[Dict[str, Any]] = None
    stopped_early = False

    limit = min(len(stream), max_budget)
    for step_idx in range(1, limit + 1):
        observed.append(stream[step_idx - 1])
        last_eval = cges_score_logodds(observed, candidates=fixed_candidates, other_label=other_label)
        if step_idx >= min_samples and last_eval["best_prob"] >= gamma:
            stopped_early = True
            break

    if last_eval is None:
        raise ValueError("stream must contain at least one sample.")

    calls_used = len(observed)
    return {
        "selected_answer": last_eval["best_answer"],
        "posterior_confidence": last_eval["best_prob"],
        "cond_error_bound": last_eval["cond_error_bound"],
        "calls_used": calls_used,
        "calls_saved": max_budget - calls_used,
        "stopped_early": stopped_early,
        "posteriors": last_eval["posteriors"],
    }


def cges_empirical_drift_diagnostic(
    correct_confs: Sequence[float],
    incorrect_confs: Sequence[float],
    k_support: int = 4,
) -> Dict[str, Any]:
    """Compute Appendix J empirical drift mu_hat = E[l_K|correct] - E[l_K|incorrect]."""
    if not correct_confs or not incorrect_confs:
        raise ValueError("Both correct_confs and incorrect_confs must be non-empty.")
    mean_correct = sum(cges_log_odds(c, k_support) for c in correct_confs) / len(correct_confs)
    mean_incorrect = sum(cges_log_odds(c, k_support) for c in incorrect_confs) / len(incorrect_confs)
    mu_hat = mean_correct - mean_incorrect
    return {
        "mean_logodds_correct": mean_correct,
        "mean_logodds_incorrect": mean_incorrect,
        "mu_hat": mu_hat,
        "enable_cges": mu_hat > 0.0,
    }


# ---------------------------------------------------------------------------
# 5. Unified Dispatcher & Self-Tests
# ---------------------------------------------------------------------------

def run_wave170_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Run any combination of Wave 170 guards requested in payload."""
    results: Dict[str, Any] = {}
    if "steam" in payload:
        results["steam"] = verify_saturated_steam_and_flash(**payload["steam"])
    if "compressed_air" in payload:
        results["compressed_air"] = verify_compressed_air_piping(**payload["compressed_air"])
    if "timber_ec5" in payload:
        results["timber_ec5"] = verify_eurocode5_timber_beam(**payload["timber_ec5"])
    if "cges_stream" in payload:
        results["cges_stream"] = cges_early_stopping_controller(**payload["cges_stream"])
    if "cges_drift" in payload:
        results["cges_drift"] = cges_empirical_drift_diagnostic(**payload["cges_drift"])
    return results


def run_selftests() -> int:
    """Execute 12 deterministic unit selftests covering all Wave 170 guards and traps."""
    passed = 0

    # 1. Saturated steam BM1 + Case A flash (8 -> 1 bar(a))
    r1 = verify_saturated_steam_and_flash(
        mass_flow_kg_h=5000.0,
        vg_m3_kg=0.240,
        pipe_id_mm=154.05,
        hf1_kj_kg=720.94,
        hf2_kj_kg=417.51,
        hfg2_kj_kg=2257.92,
    )
    assert r1["pass"] and math.isclose(r1["v_actual_m_s"], 17.8840, rel_tol=1e-4)
    assert math.isclose(r1["d_min_mm"], 130.2940, rel_tol=1e-4)
    assert math.isclose(r1["f_flash"], 0.134385, rel_tol=1e-4)
    assert math.isclose(r1["m_flash_kg_h"], 671.9237, rel_tol=1e-4)
    assert math.isclose(r1["q_flash_kw"], 421.4306, rel_tol=1e-4)
    assert math.isclose(r1["q_cond_sensible_kw"], 426.3152, rel_tol=1e-4)
    passed += 1

    # 2. Flash steam trap: using h_g2 instead of h_fg2 (-15.61% error)
    r2 = verify_saturated_steam_and_flash(
        mass_flow_kg_h=5000.0,
        vg_m3_kg=0.240,
        pipe_id_mm=154.05,
        hf1_kj_kg=720.94,
        hf2_kj_kg=417.51,
        hfg2_kj_kg=2257.92,
        hg2_kj_kg=2675.43,
        claimed_flash_fraction=0.113414,
    )
    assert not r2["pass"] and any("h_g2" in f for f in r2["flags"])
    passed += 1

    # 3. Compressed air BM2: FAD -> actual -> Atlas Copco dP + Darcy-Weisbach cross-check
    r3 = verify_compressed_air_piping(
        q_fad_l_s=100.0,
        p_gauge_bar=7.0,
        pipe_id_mm=52.5,
        equiv_length_m=100.0,
    )
    assert r3["pass"] and math.isclose(r3["v_iso_m_s"], 5.8412, rel_tol=1e-4)
    assert math.isclose(r3["v_actual_m_s"], 6.1400, rel_tol=1e-4)
    assert math.isclose(r3["dp_atlas_bar"], 0.070568, rel_tol=1e-4)
    assert math.isclose(r3["dp_darcy_bar"], 0.068310, rel_tol=1e-3)
    passed += 1

    # 4. Compressed air trap: gauge pressure instead of absolute (+14.47%) & FAD without compression (+652.35%)
    r4 = verify_compressed_air_piping(
        q_fad_l_s=100.0,
        p_gauge_bar=7.0,
        pipe_id_mm=52.5,
        equiv_length_m=100.0,
        claimed_dp_bar=0.080783,
        claimed_velocity_m_s=46.1946,
    )
    assert not r4["pass"]
    assert any("gauge pressure" in f for f in r4["flags"])
    assert any("uncompressed FAD" in f for f in r4["flags"])
    passed += 1

    # 5. Compressed air trap: Fanning vs Darcy factor mismatch (-75%)
    r5 = verify_compressed_air_piping(
        q_fad_l_s=100.0,
        p_gauge_bar=7.0,
        pipe_id_mm=52.5,
        equiv_length_m=100.0,
        claimed_dp_bar=0.017078,
    )
    assert not r5["pass"] and any("Fanning" in f for f in r5["flags"])
    passed += 1

    # 6. Eurocode 5 BM1: GL28h glulam beam (unbraced LTB, SC1, medium-term)
    r6 = verify_eurocode5_timber_beam(
        grade="GL28h",
        b_mm=140.0,
        h_mm=600.0,
        span_mm=8000.0,
        g_k_kn_m=3.0,
        q_k_kn_m=4.0,
        service_class=1,
        load_duration="medium",
        psi2=0.30,
        laterally_braced=False,
    )
    assert r6["pass"]
    assert math.isclose(r6["fm_d_mpa"], 17.92, rel_tol=1e-6)
    assert math.isclose(r6["sigma_m_crit_mpa"], 31.85, rel_tol=1e-6)
    assert math.isclose(r6["lambda_rel_m"], 0.937614, rel_tol=1e-4)
    assert math.isclose(r6["k_crit"], 0.856789, rel_tol=1e-4)
    assert math.isclose(r6["tau_d_mpa"], 1.071429, rel_tol=1e-4)
    assert math.isclose(r6["u_fin_ec5_mm"], 15.990594, rel_tol=1e-4)
    assert math.isclose(r6["u_fin_simple_mm"], 18.812463, rel_tol=1e-4)
    passed += 1

    # 7. Eurocode 5 BM2: C24 solid timber floor joist (SC2, medium-term, braced)
    r7 = verify_eurocode5_timber_beam(
        grade="C24",
        b_mm=75.0,
        h_mm=225.0,
        span_mm=3600.0,
        g_k_kn_m=1.0,
        q_k_kn_m=1.8,
        service_class=2,
        load_duration="medium",
        psi2=0.30,
        laterally_braced=True,
    )
    assert r7["pass"]
    assert math.isclose(r7["fm_d_mpa"], 14.769231, rel_tol=1e-5)
    assert math.isclose(r7["tau_d_mpa"], 0.967164, rel_tol=1e-5)
    assert math.isclose(r7["u_fin_ec5_mm"], 11.260276, rel_tol=1e-5)
    passed += 1

    # 8. Eurocode 5 traps: omitting k_cr=0.67 (-33%), using E_0,mean (+7.15% on k_crit), omitting creep
    r8 = verify_eurocode5_timber_beam(
        grade="GL28h",
        b_mm=140.0,
        h_mm=600.0,
        span_mm=8000.0,
        g_k_kn_m=3.0,
        q_k_kn_m=4.0,
        service_class=1,
        load_duration="medium",
        claimed_k_crit=0.918059,
        claimed_tau_d_mpa=0.717857,
        claimed_u_fin_mm=11.757790,
    )
    assert not r8["pass"]
    assert any("E_0,mean" in f for f in r8["flags"])
    assert any("k_cr=0.67" in f for f in r8["flags"])
    assert any("creep" in f for f in r8["flags"])
    passed += 1

    # 9. CGES Test Case 1: immediate early stop at m=1 (K=4, gamma=0.90)
    r9 = cges_early_stopping_controller(
        stream=[("C", 0.95), ("C", 0.90)],
        gamma=0.90,
        max_budget=16,
        min_samples=1,
        fixed_candidates=["A", "B", "C", "D"],
    )
    assert r9["stopped_early"] and r9["calls_used"] == 1 and r9["calls_saved"] == 15
    assert r9["selected_answer"] == "C" and math.isclose(r9["posterior_confidence"], 0.95, rel_tol=1e-9)
    passed += 1

    # 10. CGES Test Case 2: minority-but-confident recovery beats majority vote
    r10 = cges_score_logodds(
        samples=[("wrong", 0.55), ("wrong", 0.55), ("correct", 0.95)],
        candidates=["wrong", "correct", "OTHER"],
    )
    assert r10["best_answer"] == "correct"
    assert math.isclose(r10["posteriors"]["correct"], 0.8449080428, rel_tol=1e-6)
    assert math.isclose(r10["posteriors"]["wrong"], 0.1328575350, rel_tol=1e-6)
    assert math.isclose(r10["posteriors"]["OTHER"], 0.0222344222, rel_tol=1e-6)
    passed += 1

    # 11. CGES Test Case 3: split disagreement prevents premature stop + empirical drift diagnostic
    r11 = cges_early_stopping_controller(
        stream=[("A", 0.60), ("B", 0.60), ("A", 0.50), ("C", 0.55)],
        gamma=0.90,
        max_budget=16,
        fixed_candidates=["A", "B", "C", "OTHER"],
    )
    assert not r11["stopped_early"] and r11["calls_used"] == 4
    assert r11["selected_answer"] == "A"
    assert math.isclose(r11["posterior_confidence"], 0.5955882353, rel_tol=1e-6)

    drift = cges_empirical_drift_diagnostic([0.90, 0.85], [0.60, 0.55], k_support=4)
    assert drift["enable_cges"] and math.isclose(drift["mu_hat"], 1.662845, rel_tol=1e-5)
    passed += 1

    # 12. Unified dispatcher smoke test
    r12 = run_wave170_guards(
        {
            "steam": {
                "mass_flow_kg_h": 5000.0,
                "vg_m3_kg": 0.240,
                "pipe_id_mm": 154.05,
                "hf1_kj_kg": 781.11,
                "hf2_kj_kg": 417.51,
                "hfg2_kj_kg": 2257.92,
            },
            "cges_drift": {"correct_confs": [0.90, 0.85], "incorrect_confs": [0.60, 0.55], "k_support": 4},
        }
    )
    assert r12["steam"]["pass"] and math.isclose(r12["steam"]["f_flash"], 0.161033, rel_tol=1e-4)
    assert r12["cges_drift"]["enable_cges"]
    passed += 1

    return passed


if __name__ == "__main__":
    n_pass = run_selftests()
    print(f"WAVE170_SELFTESTS_PASS: {n_pass}/12")
