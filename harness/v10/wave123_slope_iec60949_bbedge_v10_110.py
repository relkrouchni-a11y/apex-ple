"""
APEX-HERMES v10.110 — Wave 123 Deterministic Verification Guards
================================================================
1. Geotechnical Slope Stability & Seepage (USACE EM 1110-2-1902 / 1901, EC7):
   - Infinite Slope with parallel seepage / pore-pressure ratio r_u
     + Simplified Bishop Method of Slices fixed-point iteration & m_alpha >= 0.2
   - Terzaghi Critical Hydraulic Gradient i_c = (G_s - 1)/(1 + e),
     piping FS = i_c / i_e, Eurocode 7 HYD (1.35 / 0.90), and dam base uplift
2. Industrial Electrical Engineering (IEC 60949 / IEC 60364 & IEEE 519-2022):
   - Adiabatic short-circuit cable thermal sizing I_sc^2 * t <= k^2 * S^2,
     exact IEC 60949 k-factors & next standard IEC 60228 conductor size
   - IEEE 519-2022 PCC THD_V (Table 1) & TDD normalized to I_L (Table 2,
     I_SC/I_L brackets, 2022 even-harmonic 50% for h<=6 / 100% for h>6 rule)
3. BB-EDGE (Gao et al., arXiv:2609.32248v1, ICLR 2027):
   - Weight-proportional stake & block-factorized Empirical-Bernstein e-process
     (Eqs. 3-7, Prop. 1 / Eq. 9: eta_m / w_m = const)
   - Direct e-Holm anytime-valid FWER edge certification & DAG acyclicity
     (Eq. 8, Thm. 1 / Eq. 10)
"""

from __future__ import annotations

import math
from collections import defaultdict, deque
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple


GAMMA_W_SI = 9.81  # kN/m^3

IEC_60228_SIZES_MM2 = (
    1.5, 2.5, 4.0, 6.0, 10.0, 16.0, 25.0, 35.0, 50.0, 70.0,
    95.0, 120.0, 150.0, 185.0, 240.0, 300.0, 400.0, 500.0, 630.0, 800.0, 1000.0,
)

IEC_60949_K_TABLE = {
    ("Cu", "XLPE"): 143.0,
    ("Cu", "EPR"): 143.0,
    ("Cu", "PVC_LE300"): 115.0,
    ("Cu", "PVC_GT300"): 103.0,
    ("Al", "XLPE"): 94.0,
    ("Al", "EPR"): 94.0,
    ("Al", "PVC_LE300"): 76.0,
    ("Al", "PVC_GT300"): 68.0,
}


# ---------------------------------------------------------------------------
# Guard 1: Infinite Slope (Seepage / r_u) & Simplified Bishop Method of Slices
# ---------------------------------------------------------------------------
def verify_geotech_slope_bishop(
    *,
    mode: str,
    c_prime_kPa: float,
    phi_prime_deg: float,
    # Infinite slope inputs
    beta_deg: Optional[float] = None,
    z_m: Optional[float] = None,
    gamma_kN_m3: Optional[float] = None,
    h_w_m: Optional[float] = None,
    r_u: Optional[float] = None,
    gamma_w_kN_m3: float = GAMMA_W_SI,
    # Simplified Bishop slices: list of {"b": m, "W": kN/m, "u": kPa, "alpha_deg": deg}
    slices: Optional[Sequence[Mapping[str, float]]] = None,
    claimed_FS: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Verify USACE EM 1110-2-1902 Infinite Slope (with parallel seepage / r_u)
    or Simplified Bishop Method of Slices (fixed-point iteration + m_alpha >= 0.2).
    """
    errors: List[str] = []
    if mode not in ("infinite_slope", "bishop"):
        return {"ok": False, "errors": [f"Unknown mode '{mode}'; expected infinite_slope|bishop."]}
    if c_prime_kPa < 0 or not (0.0 <= phi_prime_deg < 89.0):
        return {"ok": False, "errors": ["Invalid shear strength parameter (c' < 0 or phi' out of range)."]}

    phi_rad = math.radians(phi_prime_deg)
    tan_phi = math.tan(phi_rad)

    if mode == "infinite_slope":
        if beta_deg is None or z_m is None or gamma_kN_m3 is None:
            return {"ok": False, "errors": ["infinite_slope requires beta_deg, z_m, and gamma_kN_m3."]}
        if not (0.0 < beta_deg < 89.0) or z_m <= 0 or gamma_kN_m3 <= 0:
            return {"ok": False, "errors": ["Invalid beta_deg, z_m, or gamma_kN_m3."]}

        beta_rad = math.radians(beta_deg)
        cos_b = math.cos(beta_rad)
        sin_b = math.sin(beta_rad)
        tan_b = math.tan(beta_rad)

        if r_u is not None:
            ru_eff = float(r_u)
        elif h_w_m is not None:
            u_kPa = gamma_w_kN_m3 * h_w_m * (cos_b ** 2)
            ru_eff = u_kPa / (gamma_kN_m3 * z_m)
        else:
            ru_eff = 0.0

        cohesion_term = c_prime_kPa / (gamma_kN_m3 * z_m * sin_b * cos_b)
        friction_term = (1.0 - ru_eff / (cos_b ** 2)) * (tan_phi / tan_b)
        fs_exact = cohesion_term + friction_term

        if claimed_FS is not None:
            rel_err = abs(claimed_FS - fs_exact) / max(abs(fs_exact), 1e-9)
            if rel_err > rel_tol:
                trap_note = ""
                # Trap 1: using dry / gamma_sat instead of gamma' in saturated slope
                fs_dry = cohesion_term + (tan_phi / tan_b)
                if ru_eff > 0.05 and abs(claimed_FS - fs_dry) / max(abs(fs_dry), 1e-9) < 0.03:
                    trap_note = " [TRAP: pore pressure / submerged gamma' omitted (dry FS used for saturated slope)!]"
                # Trap 2: dropping cos^2(beta) from parallel seepage u = gamma_w * h_w
                elif h_w_m is not None and h_w_m > 0:
                    ru_no_cos2 = (gamma_w_kN_m3 * h_w_m) / (gamma_kN_m3 * z_m)
                    fs_no_cos2 = cohesion_term + (1.0 - ru_no_cos2 / (cos_b ** 2)) * (tan_phi / tan_b)
                    if abs(claimed_FS - fs_no_cos2) / max(abs(fs_no_cos2), 1e-9) < 0.03:
                        trap_note = " [TRAP: cos^2(beta) factor omitted in parallel seepage u = gamma_w*h_w*cos^2(beta)!]"
                errors.append(
                    f"Infinite slope FS mismatch: claimed={claimed_FS:.4f} vs exact={fs_exact:.4f} "
                    f"(rel_err={rel_err*100:.2f}%).{trap_note}"
                )

        return {
            "ok": len(errors) == 0,
            "errors": errors,
            "mode": mode,
            "r_u": round(ru_eff, 6),
            "FS": round(fs_exact, 6),
        }

    # Simplified Bishop Method of Slices
    if not slices:
        return {"ok": False, "errors": ["bishop mode requires a non-empty slices list."]}

    denom = sum(float(s["W"]) * math.sin(math.radians(float(s["alpha_deg"]))) for s in slices)
    if denom <= 0.0:
        return {"ok": False, "errors": [f"Non-positive driving moment sum(W*sin(alpha))={denom:.4f}."]}

    fs = 1.0
    m_alphas: List[float] = []
    converged = False
    for _ in range(100):
        num = 0.0
        cur_m: List[float] = []
        for s in slices:
            b_i = float(s["b"])
            W_i = float(s["W"])
            u_i = float(s.get("u", 0.0))
            a_rad = math.radians(float(s["alpha_deg"]))
            m_ai = math.cos(a_rad) + (math.sin(a_rad) * tan_phi) / fs
            cur_m.append(m_ai)
            if abs(m_ai) < 1e-9:
                return {"ok": False, "errors": ["Bishop denominator m_alpha vanished near zero."]}
            num += (c_prime_kPa * b_i + (W_i - u_i * b_i) * tan_phi) / m_ai
        fs_next = num / denom
        m_alphas = cur_m
        if abs(fs_next - fs) < 1e-8:
            fs = fs_next
            converged = True
            break
        fs = fs_next

    if not converged:
        errors.append("Simplified Bishop fixed-point iteration did not converge.")
    min_m_alpha = min(m_alphas)
    if min_m_alpha < 0.2:
        errors.append(
            f"Whitman & Bailey / EM 1110-2-1902 §C-10b trap: min(m_alpha)={min_m_alpha:.4f} < 0.20 (steep toe slice)."
        )

    if claimed_FS is not None:
        rel_err = abs(claimed_FS - fs) / max(abs(fs), 1e-9)
        if rel_err > rel_tol:
            errors.append(
                f"Simplified Bishop FS mismatch: claimed={claimed_FS:.4f} vs exact={fs:.4f} (rel_err={rel_err*100:.2f}%)."
            )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "mode": mode,
        "FS": round(fs, 6),
        "min_m_alpha": round(min_m_alpha, 5),
    }


# ---------------------------------------------------------------------------
# Guard 2: Terzaghi Critical Hydraulic Gradient, Piping & Dam Uplift (EC7 HYD)
# ---------------------------------------------------------------------------
def verify_terzaghi_piping_uplift(
    *,
    G_s: float,
    e_void: float,
    i_exit: float,
    gamma_w_kN_m3: float = GAMMA_W_SI,
    min_FS_piping: float = 3.0,
    # Optional EC7 HYD prism depth
    prism_D_m: Optional[float] = None,
    # Optional gravity dam uplift
    W_dam_kN_m: Optional[float] = None,
    H1_m: Optional[float] = None,
    H2_m: Optional[float] = None,
    B_base_m: Optional[float] = None,
    claimed_i_c: Optional[float] = None,
    claimed_FS_piping: Optional[float] = None,
    claimed_uplift_kN_m: Optional[float] = None,
    claimed_piping_pass: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Verify Terzaghi critical hydraulic gradient i_c = (G_s - 1)/(1 + e),
    FS_piping = i_c / i_exit, Eurocode 7 HYD (1.35 / 0.90), and gravity dam
    base uplift U = 0.5 * gamma_w * (H1 + H2) * B.
    """
    errors: List[str] = []
    if G_s <= 1.0 or e_void <= 0.0 or i_exit <= 0.0 or gamma_w_kN_m3 <= 0.0:
        return {"ok": False, "errors": ["Invalid geotechnical seepage input (G_s<=1, e<=0, or i_exit<=0)."]}

    i_c_exact = (G_s - 1.0) / (1.0 + e_void)
    fs_piping_exact = i_c_exact / i_exit
    piping_pass = fs_piping_exact >= min_FS_piping

    ec7_hyd_eta: Optional[float] = None
    if prism_D_m is not None and prism_D_m > 0:
        gamma_sat = ((G_s + e_void) / (1.0 + e_void)) * gamma_w_kN_m3
        u_dst_d = 1.35 * gamma_w_kN_m3 * prism_D_m * (1.0 + i_exit)
        sigma_stb_d = 0.90 * gamma_sat * prism_D_m
        ec7_hyd_eta = u_dst_d / sigma_stb_d

    uplift_exact: Optional[float] = None
    W_over_U: Optional[float] = None
    if H1_m is not None and H2_m is not None and B_base_m is not None:
        uplift_exact = 0.5 * gamma_w_kN_m3 * (H1_m + H2_m) * B_base_m
        if W_dam_kN_m is not None and uplift_exact > 0:
            W_over_U = W_dam_kN_m / uplift_exact

    if claimed_i_c is not None:
        rel_err = abs(claimed_i_c - i_c_exact) / max(i_c_exact, 1e-9)
        if rel_err > rel_tol:
            trap_ic = (G_s - 1.0) / e_void
            trap_note = (
                " [TRAP: divided by e instead of (1+e) in Terzaghi i_c = (G_s-1)/(1+e)!]"
                if abs(claimed_i_c - trap_ic) / max(trap_ic, 1e-9) < 0.03
                else ""
            )
            errors.append(
                f"Terzaghi i_c mismatch: claimed={claimed_i_c:.4f} vs exact={i_c_exact:.4f}.{trap_note}"
            )

    if claimed_FS_piping is not None:
        rel_err = abs(claimed_FS_piping - fs_piping_exact) / max(fs_piping_exact, 1e-9)
        if rel_err > rel_tol:
            errors.append(
                f"FS_piping mismatch: claimed={claimed_FS_piping:.4f} vs exact={fs_piping_exact:.4f}."
            )

    if claimed_uplift_kN_m is not None and uplift_exact is not None:
        rel_err = abs(claimed_uplift_kN_m - uplift_exact) / max(uplift_exact, 1e-9)
        if rel_err > rel_tol:
            errors.append(
                f"Dam uplift U mismatch: claimed={claimed_uplift_kN_m:.2f} vs exact={uplift_exact:.2f} kN/m."
            )

    if claimed_piping_pass is not None and claimed_piping_pass != piping_pass:
        errors.append(
            f"Piping pass/fail mismatch: claimed={claimed_piping_pass} vs exact={piping_pass} "
            f"(FS={fs_piping_exact:.3f}, min={min_FS_piping:.2f})."
        )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "i_c": round(i_c_exact, 5),
        "FS_piping": round(fs_piping_exact, 5),
        "piping_pass": piping_pass,
        "ec7_hyd_eta": round(ec7_hyd_eta, 4) if ec7_hyd_eta is not None else None,
        "uplift_kN_m": round(uplift_exact, 2) if uplift_exact is not None else None,
        "W_over_U": round(W_over_U, 4) if W_over_U is not None else None,
    }


# ---------------------------------------------------------------------------
# Guard 3: IEC 60949 / IEC 60364 Adiabatic Short-Circuit Cable Sizing
# ---------------------------------------------------------------------------
def verify_iec60949_adiabatic_cable(
    *,
    I_sc_A: float,
    t_s: float,
    conductor: str,
    insulation: str,
    selected_S_mm2: Optional[float] = None,
    claimed_k: Optional[float] = None,
    claimed_S_min_mm2: Optional[float] = None,
    claimed_pass: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Verify IEC 60949 / IEC 60364-4-43 adiabatic short-circuit thermal sizing:
      I_sc^2 * t <= k^2 * S^2  ==>  S_min = I_sc * sqrt(t) / k
    conductor in {"Cu", "Al"}; insulation in {"XLPE", "EPR", "PVC_LE300", "PVC_GT300"}.
    """
    errors: List[str] = []
    if I_sc_A <= 0 or t_s <= 0:
        return {"ok": False, "errors": ["I_sc_A and t_s must be strictly positive."]}
    if t_s > 5.0:
        errors.append(f"Clearing time t={t_s}s > 5.0s exceeds IEC 60949 adiabatic validity range.")

    key = (conductor, insulation)
    if key not in IEC_60949_K_TABLE:
        return {"ok": False, "errors": [f"Unsupported (conductor, insulation)={key}."]}

    k_exact = IEC_60949_K_TABLE[key]
    S_min_exact = I_sc_A * math.sqrt(t_s) / k_exact
    next_std_S = next((s for s in IEC_60228_SIZES_MM2 if s >= S_min_exact - 1e-9), IEC_60228_SIZES_MM2[-1])

    if claimed_k is not None and abs(claimed_k - k_exact) > 1.5:
        trap_note = ""
        if conductor == "Al" and insulation in ("XLPE", "EPR") and abs(claimed_k - 143.0) < 2.0:
            trap_note = " [TRAP: Copper k=143 used for Aluminium XLPE/EPR (k=94)!]"
        errors.append(f"IEC 60949 k mismatch: claimed={claimed_k} vs exact={k_exact}.{trap_note}")

    if claimed_S_min_mm2 is not None:
        rel_err = abs(claimed_S_min_mm2 - S_min_exact) / max(S_min_exact, 1e-9)
        if rel_err > rel_tol:
            trap_notes = []
            s_t_trap = I_sc_A * t_s / k_exact
            if abs(claimed_S_min_mm2 - s_t_trap) / max(s_t_trap, 1e-9) < 0.03:
                trap_notes.append("TRAP: used t instead of sqrt(t)!")
            if conductor == "Al" and insulation in ("XLPE", "EPR"):
                s_cu_trap = I_sc_A * math.sqrt(t_s) / 143.0
                if abs(claimed_S_min_mm2 - s_cu_trap) / max(s_cu_trap, 1e-9) < 0.03:
                    trap_notes.append("TRAP: used Cu k=143 for Al cable (-34.3% undersize)!")
            suffix = f" [{' ; '.join(trap_notes)}]" if trap_notes else ""
            errors.append(
                f"S_min mismatch: claimed={claimed_S_min_mm2:.2f} mm2 vs exact={S_min_exact:.2f} mm2.{suffix}"
            )

    withstand_pass = True
    if selected_S_mm2 is not None:
        I2t_fault = (I_sc_A ** 2) * t_s
        k2S2_cap = (k_exact ** 2) * (selected_S_mm2 ** 2)
        withstand_pass = k2S2_cap >= I2t_fault
        if not withstand_pass:
            errors.append(
                f"Selected S={selected_S_mm2} mm2 fails adiabatic withstand: "
                f"k^2*S^2={k2S2_cap:.3e} < I^2*t={I2t_fault:.3e} A^2*s (min={S_min_exact:.2f} mm2, next std={next_std_S} mm2)."
            )

    if claimed_pass is not None and claimed_pass != withstand_pass:
        errors.append(f"Cable withstand pass/fail mismatch: claimed={claimed_pass} vs exact={withstand_pass}.")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "k_factor": k_exact,
        "S_min_mm2": round(S_min_exact, 3),
        "next_iec60228_mm2": next_std_S,
        "withstand_pass": withstand_pass,
    }


# ---------------------------------------------------------------------------
# Guard 4: IEEE 519-2022 PCC Voltage (THD_V) & Current (TDD) Harmonic Limits
# ---------------------------------------------------------------------------
def _ieee519_voltage_limits(V_LL_kV: float) -> Tuple[float, float]:
    """Return (max_indiv_pct, max_thd_v_pct) per IEEE 519-2022 Table 1."""
    if V_LL_kV <= 1.0:
        return (5.0, 8.0)
    if V_LL_kV <= 69.0:
        return (3.0, 5.0)
    if V_LL_kV <= 161.0:
        return (1.5, 2.5)
    return (1.0, 1.5)


def _ieee519_tdd_row(isc_il: float) -> Tuple[float, float, float, float, float, float]:
    """Return (h<11, 11<=h<17, 17<=h<23, 23<=h<35, 35<=h<=50, TDD) % of I_L (Table 2)."""
    if isc_il < 20.0:
        return (4.0, 2.0, 1.5, 0.6, 0.3, 5.0)
    if isc_il < 50.0:
        return (7.0, 3.5, 2.5, 1.0, 0.5, 8.0)
    if isc_il < 100.0:
        return (10.0, 4.5, 4.0, 1.5, 0.7, 12.0)
    if isc_il < 1000.0:
        return (12.0, 5.5, 5.0, 2.0, 1.0, 15.0)
    return (15.0, 7.0, 6.0, 2.5, 1.4, 20.0)


def verify_ieee519_2022_harmonics(
    *,
    V_LL_kV: float,
    I_SC_A: float,
    I_L_A: float,
    I_1_A: Optional[float] = None,
    voltage_harmonics_pct: Optional[Mapping[int, float]] = None,
    current_harmonics_A: Optional[Mapping[int, float]] = None,
    claimed_THD_V_pct: Optional[float] = None,
    claimed_TDD_pct: Optional[float] = None,
    claimed_compliant: Optional[bool] = None,
    abs_tol_pct: float = 0.15,
) -> Dict[str, Any]:
    """
    Verify IEEE 519-2022 Table 1 (THD_V) and Table 2 (TDD normalized by I_L,
    with 2022 even-harmonic rule: 50% for h<=6, 100% for h>6).
    Catches light-load THD_I-as-TDD trap and linear-sum-vs-RSS trap.
    """
    errors: List[str] = []
    if V_LL_kV <= 0 or I_SC_A <= 0 or I_L_A <= 0:
        return {"ok": False, "errors": ["V_LL_kV, I_SC_A, and I_L_A must be strictly positive."]}

    v_ind_lim, v_thd_lim = _ieee519_voltage_limits(V_LL_kV)
    isc_il = I_SC_A / I_L_A
    b1, b2, b3, b4, b5, tdd_lim = _ieee519_tdd_row(isc_il)

    thd_v_exact: Optional[float] = None
    v_ok = True
    if voltage_harmonics_pct:
        thd_v_exact = math.sqrt(sum(float(v) ** 2 for v in voltage_harmonics_pct.values()))
        max_v_ind = max(float(v) for v in voltage_harmonics_pct.values())
        v_ok = (thd_v_exact <= v_thd_lim + 1e-9) and (max_v_ind <= v_ind_lim + 1e-9)
        if claimed_THD_V_pct is not None and abs(claimed_THD_V_pct - thd_v_exact) > abs_tol_pct:
            v_lin = sum(float(v) for v in voltage_harmonics_pct.values())
            trap_note = (
                " [TRAP: linear sum of voltage harmonics used instead of RSS!]"
                if abs(claimed_THD_V_pct - v_lin) < 0.3
                else ""
            )
            errors.append(
                f"THD_V mismatch: claimed={claimed_THD_V_pct:.2f}% vs exact={thd_v_exact:.2f}%.{trap_note}"
            )

    tdd_exact: Optional[float] = None
    thd_i_exact: Optional[float] = None
    i_ok = True
    if current_harmonics_A:
        i_rss = math.sqrt(sum(float(v) ** 2 for v in current_harmonics_A.values()))
        tdd_exact = (i_rss / I_L_A) * 100.0
        if I_1_A is not None and I_1_A > 0:
            thd_i_exact = (i_rss / I_1_A) * 100.0

        if tdd_exact > tdd_lim + 1e-9:
            i_ok = False
        for h_raw, i_h in current_harmonics_A.items():
            h = int(h_raw)
            if h < 2 or h > 50:
                continue
            pct_il = (float(i_h) / I_L_A) * 100.0
            if h < 11:
                lim = b1
            elif h < 17:
                lim = b2
            elif h < 23:
                lim = b3
            elif h < 35:
                lim = b4
            else:
                lim = b5
            # IEEE 519-2022 Footnote a: even harmonics <= 6 limited to 50%, > 6 limited to 100%
            if h % 2 == 0 and h <= 6:
                lim = 0.50 * lim
            if pct_il > lim + 1e-9:
                i_ok = False

        if claimed_TDD_pct is not None and abs(claimed_TDD_pct - tdd_exact) > abs_tol_pct:
            trap_notes = []
            if thd_i_exact is not None and abs(claimed_TDD_pct - thd_i_exact) < 0.5:
                trap_notes.append("TRAP: light-load THD_I (normalized by I_1) reported as TDD (must normalize by I_L)!")
            i_lin_pct = (sum(float(v) for v in current_harmonics_A.values()) / I_L_A) * 100.0
            if abs(claimed_TDD_pct - i_lin_pct) < 0.5:
                trap_notes.append("TRAP: linear sum of harmonic currents used instead of RSS!")
            suffix = f" [{' ; '.join(trap_notes)}]" if trap_notes else ""
            errors.append(
                f"TDD mismatch: claimed={claimed_TDD_pct:.2f}% vs exact={tdd_exact:.2f}%.{suffix}"
            )

    overall_compliant = v_ok and i_ok
    if claimed_compliant is not None and claimed_compliant != overall_compliant:
        errors.append(
            f"IEEE 519-2022 compliance mismatch: claimed={claimed_compliant} vs exact={overall_compliant} "
            f"(ISC/IL={isc_il:.2f}, TDD_lim={tdd_lim:.1f}%, THD_V_lim={v_thd_lim:.1f}%)."
        )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "I_SC_over_I_L": round(isc_il, 3),
        "THD_V_pct": round(thd_v_exact, 3) if thd_v_exact is not None else None,
        "TDD_pct": round(tdd_exact, 3) if tdd_exact is not None else None,
        "THD_I_pct": round(thd_i_exact, 3) if thd_i_exact is not None else None,
        "TDD_limit_pct": tdd_lim,
        "THD_V_limit_pct": v_thd_lim,
        "compliant": overall_compliant,
    }


# ---------------------------------------------------------------------------
# Guard 5: BB-EDGE Weight-Proportional Stake & Block-Factorized e-Process
# (Gao et al., arXiv:2609.32248v1, Eqs. 3-7 & Prop. 1 / Eq. 9)
# ---------------------------------------------------------------------------
def verify_bbedge_block_eprocess(
    *,
    weights: Sequence[float],
    stakes: Sequence[float],
    y_obs: Sequence[float],
    y_hat: Sequence[float],
    tau: float = 0.0,
    claimed_F: Optional[float] = None,
    prop_tol: float = 1e-6,
    rel_tol: float = 1e-3,
) -> Dict[str, Any]:
    """
    Verify BB-EDGE (arXiv:2609.32248v1) Proposition 1 & Eq. (6):
      - w_m > 0, sum(w_m) = 1
      - 0 <= eta_m < 1 and eta_m / w_m = const (necessary & sufficient for supermartingale)
      - F = exp(sum_m [eta_m*(Y_m - mu_0) - psi_E(eta_m)*(Y_m - Y_hat_m)^2]),
        where mu_0 = (1 + tau)/2 and psi_E(lam) = -log(1 - lam) - lam.
    """
    errors: List[str] = []
    M = len(weights)
    if M == 0 or not (len(stakes) == len(y_obs) == len(y_hat) == M):
        return {"ok": False, "errors": ["Dimension mismatch across weights, stakes, y_obs, y_hat."]}
    if any(w <= 0.0 for w in weights) or abs(sum(weights) - 1.0) > 1e-6:
        errors.append(f"Invalid block weights (must be >0 and sum to 1, got sum={sum(weights):.6f}).")
    if any(not (0.0 <= s < 1.0) for s in stakes):
        errors.append("Stakes eta_m must satisfy 0 <= eta_m < 1.")
    if any(not (0.0 <= y <= 1.0) for y in y_obs) or any(not (0.0 <= yh <= 1.0) for yh in y_hat):
        errors.append("Block observations y_obs and predictable y_hat must lie in [0, 1].")
    if errors:
        return {"ok": False, "errors": errors}

    # Proposition 1 (Eq. 9): constant proportionality eta_m / w_m = c
    ratios = [s / w for s, w in zip(stakes, weights)]
    c_min, c_max = min(ratios), max(ratios)
    if (c_max - c_min) > prop_tol:
        errors.append(
            f"BB-EDGE Prop. 1 (Eq. 9) violated: non-proportional block stakes eta_m/w_m in "
            f"[{c_min:.4f}, {c_max:.4f}] (creates positive drift under heterogeneous null!)."
        )

    mu_0 = 0.5 * (1.0 + tau)
    log_F = 0.0
    for eta_m, y_m, yh_m in zip(stakes, y_obs, y_hat):
        psi_e = -math.log(1.0 - eta_m) - eta_m
        log_F += eta_m * (y_m - mu_0) - psi_e * ((y_m - yh_m) ** 2)
    F_exact = math.exp(log_F)

    if claimed_F is not None:
        rel_err = abs(claimed_F - F_exact) / max(F_exact, 1e-9)
        if rel_err > rel_tol:
            errors.append(f"BB-EDGE factor F mismatch: claimed={claimed_F:.6f} vs exact={F_exact:.6f}.")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "log_F": round(log_F, 6),
        "F": round(F_exact, 6),
        "ratio_spread": round(c_max - c_min, 6),
    }


# ---------------------------------------------------------------------------
# Guard 6: BB-EDGE Direct e-Holm Anytime-Valid FWER Certification & Acyclicity
# (Gao et al., arXiv:2609.32248v1, Eq. 8 & Theorem 1 / Eq. 10)
# ---------------------------------------------------------------------------
def verify_bbedge_eholm_dag(
    *,
    edge_evalues: Mapping[str, float],
    alpha: float,
    claimed_certified_edges: Optional[Sequence[str]] = None,
    claimed_c_r: Optional[float] = None,
    abs_tol: float = 1e-4,
) -> Dict[str, Any]:
    """
    Verify BB-EDGE direct e-Holm FWER certification (Eq. 8 & Thm. 1):
      J_r = { e : E_e < 1/alpha }
      c_r = 1/alpha + sum_{e in J_r} (1/alpha - E_e)
      E_r = { e : E_e >= c_r }
    Edge keys formatted as "A->B". Checks exact c_r, exact certified set,
    and directed acyclicity (DAG) of certified graph G_r.
    """
    errors: List[str] = []
    if not (0.0 < alpha < 1.0):
        return {"ok": False, "errors": [f"alpha must lie in (0, 1), got {alpha}."]}
    if not edge_evalues:
        return {"ok": False, "errors": ["edge_evalues cannot be empty."]}

    inv_alpha = 1.0 / alpha
    j_r = [e for e, val in edge_evalues.items() if float(val) < inv_alpha]
    c_r = inv_alpha + sum(inv_alpha - float(edge_evalues[e]) for e in j_r)
    certified = sorted(e for e, val in edge_evalues.items() if float(val) >= c_r - 1e-12)

    # Check DAG acyclicity via Kahn's algorithm
    adj: Dict[str, List[str]] = defaultdict(list)
    indeg: Dict[str, int] = defaultdict(int)
    nodes = set()
    for e in certified:
        if "->" in e:
            u, v = [p.strip() for p in e.split("->", 1)]
            nodes.add(u)
            nodes.add(v)
            adj[u].append(v)
            indeg[v] += 1
            indeg.setdefault(u, 0)
    q = deque(n for n in nodes if indeg[n] == 0)
    visited = 0
    while q:
        u = q.popleft()
        visited += 1
        for v in adj[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    is_acyclic = visited == len(nodes)
    if not is_acyclic:
        errors.append("Certified e-Holm graph G_r contains a directed cycle (violates Thm. 1 acyclicity).")

    if claimed_c_r is not None and abs(claimed_c_r - c_r) > abs_tol:
        errors.append(f"e-Holm threshold c_r mismatch: claimed={claimed_c_r:.4f} vs exact={c_r:.4f}.")

    if claimed_certified_edges is not None:
        claimed_set = sorted(str(e) for e in claimed_certified_edges)
        if claimed_set != certified:
            extra = sorted(set(claimed_set) - set(certified))
            trap_note = ""
            if extra and all(float(edge_evalues.get(e, 0.0)) >= inv_alpha for e in extra):
                trap_note = f" [TRAP: unadjusted E >= 1/alpha={inv_alpha:.1f} used instead of e-Holm c_r={c_r:.2f}!]"
            errors.append(
                f"Certified edge set mismatch: claimed={claimed_set} vs exact={certified}.{trap_note}"
            )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "c_r": round(c_r, 6),
        "certified_edges": certified,
        "acyclic": is_acyclic,
    }


# ---------------------------------------------------------------------------
# Hint Builder for Serve Loop
# ---------------------------------------------------------------------------
def build_wave123_slope_iec60949_bbedge_hint(findings: Sequence[Dict[str, Any]]) -> str:
    """Return targeted repair hint when any Wave 123 blocking code triggers."""
    hints: List[str] = []
    seen = set()
    for f in findings or []:
        code = str(f.get("code", "")).lower()
        stage = str(f.get("stage", "")).lower()
        hay = f"{code} {stage}"
        if ("wave123_slope" in hay or "wave123_piping" in hay) and "geotech" not in seen:
            seen.add("geotech")
            hints.append(
                "USACE/EC7 Geotech: use submerged gamma'=gamma_sat-gamma_w (and u=gamma_w*h_w*cos^2(beta)) in "
                "saturated infinite slope, iterate Simplified Bishop m_alpha>=0.2, and compute Terzaghi i_c=(G_s-1)/(1+e)."
            )
        if ("wave123_iec60949" in hay or "wave123_ieee519" in hay) and "elec" not in seen:
            seen.add("elec")
            hints.append(
                "IEC 60949 & IEEE 519-2022: use S_min=I_sc*sqrt(t)/k with exact conductor k (Cu XLPE=143, Al XLPE=94), "
                "normalize TDD by max demand I_L (not light-load I_1), use RSS sqrt(sum x_h^2), and apply 2022 even-harmonic rule."
            )
        if "wave123_bbedge" in hay and "bbedge" not in seen:
            seen.add("bbedge")
            hints.append(
                "BB-EDGE (arXiv:2609.32248): enforce weight-proportional stakes eta_m/w_m=const (Prop. 1) and "
                "direct e-Holm threshold c_r=1/alpha+sum_{E<1/alpha}(1/alpha-E_e) with DAG acyclicity (Eq. 8)."
            )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# 12/12 Deterministic Selftest
# ---------------------------------------------------------------------------
def run_wave123_selftest() -> Dict[str, Any]:
    checks: List[Tuple[str, bool]] = []

    # 1. Slope stability PASS (3-slice Simplified Bishop -> FS = 1.4343)
    bishop_slices = [
        {"b": 3.0, "W": 180.0, "u": 20.0, "alpha_deg": -8.0},
        {"b": 3.0, "W": 420.0, "u": 45.0, "alpha_deg": 18.0},
        {"b": 3.0, "W": 260.0, "u": 15.0, "alpha_deg": 42.0},
    ]
    r1_ok = verify_geotech_slope_bishop(
        mode="bishop", c_prime_kPa=12.0, phi_prime_deg=25.0, slices=bishop_slices, claimed_FS=1.4343,
    )
    checks.append(("g1_slope_bishop_pass", r1_ok["ok"]))

    # 2. Infinite slope FAIL (gamma_sat instead of gamma' trap on saturated c'=0 slope: 1.5863 vs 0.8082)
    r1_bad = verify_geotech_slope_bishop(
        mode="infinite_slope", c_prime_kPa=0.0, phi_prime_deg=30.0, beta_deg=20.0,
        z_m=3.0, gamma_kN_m3=20.0, h_w_m=3.0, claimed_FS=1.5863,
    )
    checks.append(("g1_slope_saturated_trap_fail", not r1_bad["ok"]))

    # 3. Terzaghi piping & dam uplift PASS (Gs=2.65, e=0.65 -> ic=1.0, ie=0.25 -> FS=4.0, U=2295.54)
    r2_ok = verify_terzaghi_piping_uplift(
        G_s=2.65, e_void=0.65, i_exit=0.25, prism_D_m=3.0,
        W_dam_kN_m=7392.0, H1_m=24.0, H2_m=2.0, B_base_m=18.0,
        claimed_i_c=1.0, claimed_FS_piping=4.0, claimed_uplift_kN_m=2295.54, claimed_piping_pass=True,
    )
    checks.append(("g2_terzaghi_piping_pass", r2_ok["ok"]))

    # 4. Terzaghi piping FAIL (i_c = (Gs-1)/e = 2.5385 trap)
    r2_bad = verify_terzaghi_piping_uplift(
        G_s=2.65, e_void=0.65, i_exit=0.25, claimed_i_c=2.5385,
    )
    checks.append(("g2_terzaghi_ic_trap_fail", not r2_bad["ok"]))

    # 5. IEC 60949 Al XLPE PASS (25 kA, 0.4s, k=94 -> S_min=168.21 mm2, select 185 mm2)
    r3_ok = verify_iec60949_adiabatic_cable(
        I_sc_A=25000.0, t_s=0.4, conductor="Al", insulation="XLPE",
        selected_S_mm2=185.0, claimed_k=94.0, claimed_S_min_mm2=168.21, claimed_pass=True,
    )
    checks.append(("g3_iec60949_al_xlpe_pass", r3_ok["ok"]))

    # 6. IEC 60949 Al XLPE FAIL (Cu k=143 trap -> 110.57 mm2, 120 mm2 fails withstand)
    r3_bad = verify_iec60949_adiabatic_cable(
        I_sc_A=25000.0, t_s=0.4, conductor="Al", insulation="XLPE",
        selected_S_mm2=120.0, claimed_k=143.0, claimed_S_min_mm2=110.57, claimed_pass=True,
    )
    checks.append(("g3_iec60949_cu_for_al_trap_fail", not r3_bad["ok"]))

    # 7. IEEE 519-2022 PASS (13.8 kV, ISC=12500, IL=400, I1=150 -> THD_V=2.87%, TDD=6.77% <= 8.0%)
    v_harms = {2: 0.4, 5: 2.1, 7: 1.5, 11: 0.9, 13: 0.6, 17: 0.4, 19: 0.3}
    i_harms = {2: 5.0, 5: 20.0, 7: 14.0, 11: 8.0, 13: 5.5, 17: 3.5, 19: 2.5}
    r4_ok = verify_ieee519_2022_harmonics(
        V_LL_kV=13.8, I_SC_A=12500.0, I_L_A=400.0, I_1_A=150.0,
        voltage_harmonics_pct=v_harms, current_harmonics_A=i_harms,
        claimed_THD_V_pct=2.87, claimed_TDD_pct=6.77, claimed_compliant=True,
    )
    checks.append(("g4_ieee519_2022_pass", r4_ok["ok"]))

    # 8. IEEE 519-2022 FAIL (reporting light-load THD_I=18.06% as TDD & false FAIL)
    r4_bad = verify_ieee519_2022_harmonics(
        V_LL_kV=13.8, I_SC_A=12500.0, I_L_A=400.0, I_1_A=150.0,
        voltage_harmonics_pct=v_harms, current_harmonics_A=i_harms,
        claimed_TDD_pct=18.06, claimed_compliant=False,
    )
    checks.append(("g4_ieee519_thdi_trap_fail", not r4_bad["ok"]))

    # 9. BB-EDGE Guard 1 PASS (proportional stakes [0.5, 0.3, 0.2] -> F=0.999318)
    r5_ok = verify_bbedge_block_eprocess(
        weights=[0.5, 0.3, 0.2], stakes=[0.5, 0.3, 0.2],
        y_obs=[0.30, 0.60, 0.85], y_hat=[0.35, 0.55, 0.80], tau=0.0, claimed_F=0.999318,
    )
    checks.append(("g5_bbedge_prop_stake_pass", r5_ok["ok"]))

    # 10. BB-EDGE Guard 1 FAIL (naive equal stakes [0.5, 0.5, 0.5] violate Prop. 1)
    r5_bad = verify_bbedge_block_eprocess(
        weights=[0.5, 0.3, 0.2], stakes=[0.5, 0.5, 0.5],
        y_obs=[0.30, 0.60, 0.85], y_hat=[0.35, 0.55, 0.80], tau=0.0, claimed_F=1.131508,
    )
    checks.append(("g5_bbedge_equal_stake_trap_fail", not r5_bad["ok"]))

    # 11. BB-EDGE Guard 2 PASS (e-Holm c_r=41.5 -> certifies A->B, B->C, acyclic)
    r6_ok = verify_bbedge_eholm_dag(
        edge_evalues={"A->B": 52.0, "B->C": 48.0, "A->C": 18.0, "C->A": 0.5},
        alpha=0.05, claimed_c_r=41.5, claimed_certified_edges=["A->B", "B->C"],
    )
    checks.append(("g6_bbedge_eholm_pass", r6_ok["ok"]))

    # 12. BB-EDGE Guard 2 FAIL (unadjusted E>=20 falsely certifies A->C=25.0 < c_r=39.5)
    r6_bad = verify_bbedge_eholm_dag(
        edge_evalues={"A->B": 45.0, "B->C": 42.0, "A->C": 25.0, "C->A": 0.5},
        alpha=0.05, claimed_certified_edges=["A->B", "B->C", "A->C"],
    )
    checks.append(("g6_bbedge_unadjusted_trap_fail", not r6_bad["ok"]))

    passed = sum(1 for _, ok in checks if ok)
    return {
        "wave": 123,
        "version": "v10.110",
        "passed": passed,
        "total": len(checks),
        "all_passed": passed == len(checks),
        "checks": dict(checks),
    }


if __name__ == "__main__":
    import json
    res = run_wave123_selftest()
    print(json.dumps(res, indent=2))
    assert res["all_passed"], f"Wave 123 selftest failed: {res}"
