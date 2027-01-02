# Copyright 2026 Mohamed Reda Elkrouchni
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""APEX-HERMES v10.89 — Wave 102 Deterministic Guards (Stdlib-Only).

Three non-Kaggle verified pillars:
1. Structural Steel — ANSI/AISC 360-22 §F2–F3 Lateral-Torsional Buckling (LTB),
   Quarter-Point C_b (Eq. F1-1), and Noncompact Flange Local Buckling (FLB, Eq. F3-1).
2. Process Piping — ASME B31.3 §304.1.2 Wall Thickness (Eq. 3a, Table 304.1.1 Y-factor,
   -12.5% Seamless Mill Tolerance) & §319 Thermal Expansion Stress Range (S_E, S_A, f, SIF).
3. Test-Time Compute Budget — Sequential Stopping Rules for LLM Reasoning
   (arXiv:2612.04034v1, Dec 2, 2026): Exact Beta-Mixture E-Process (Eq. 4) &
   Cost-to-Epsilon Calibration (Prop. 3.7) for Gemini 4 Neon self-consistency.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# Axis A — ANSI/AISC 360-22 §F2–F3 Structural Steel LTB & FLB
# ---------------------------------------------------------------------------

def verify_aisc360_f2_ltb_flexure(
    F_y_ksi: float,
    E_ksi: float,
    Z_x_in3: float,
    S_x_in3: float,
    I_y_in4: float,
    C_w_in6: float,
    J_in4: float,
    h_o_in: float,
    r_y_in: float,
    L_b_ft: float,
    C_b: float = 1.0,
    c_factor: float = 1.0,
    claimed_Mn_kip_ft: Optional[float] = None,
    claimed_phi_Mn_kip_ft: Optional[float] = None,
    claimed_Lr_ft: Optional[float] = None,
    claimed_Fcr_ksi: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify ANSI/AISC 360-22 §F2 doubly symmetric I-shape LTB capacity.

    Catches:
      - Missing M_n <= M_p cap when C_b > 1 in inelastic/elastic LTB (+31%..+79% error).
      - Substituting r_y instead of r_ts = sqrt(sqrt(I_y * C_w) / S_x) (-22% error).
      - Dropping St. Venant torsion J term in F_cr (-36% error).
    """
    errors: List[str] = []
    if min(F_y_ksi, E_ksi, Z_x_in3, S_x_in3, I_y_in4, C_w_in6, h_o_in, r_y_in, L_b_ft, C_b) <= 0 or J_in4 < 0:
        return {"pass": False, "errors": ["Invalid non-positive structural section or length input"]}

    r_ts_sq = math.sqrt(I_y_in4 * C_w_in6) / S_x_in3
    r_ts_in = math.sqrt(r_ts_sq)

    M_p_kip_in = F_y_ksi * Z_x_in3
    M_p_kip_ft = M_p_kip_in / 12.0

    L_p_in = 1.76 * r_y_in * math.sqrt(E_ksi / F_y_ksi)
    L_p_ft = L_p_in / 12.0

    jc_sxho = (J_in4 * c_factor) / (S_x_in3 * h_o_in)
    term_07fy_E = (0.7 * F_y_ksi) / E_ksi
    L_r_in = 1.95 * r_ts_in * (E_ksi / (0.7 * F_y_ksi)) * math.sqrt(
        jc_sxho + math.sqrt(jc_sxho * jc_sxho + 6.76 * term_07fy_E * term_07fy_E)
    )
    L_r_ft = L_r_in / 12.0

    L_b_in = L_b_ft * 12.0
    slenderness = L_b_in / r_ts_in
    F_cr_ksi = (
        (C_b * (math.pi ** 2) * E_ksi) / (slenderness ** 2)
        * math.sqrt(1.0 + 0.078 * jc_sxho * (slenderness ** 2))
    )

    if L_b_in <= L_p_in:
        zone = "ZONE_1_YIELDING"
        M_n_uncapped_kip_in = M_p_kip_in
    elif L_b_in <= L_r_in:
        zone = "ZONE_2_INELASTIC_LTB"
        M_n_uncapped_kip_in = C_b * (
            M_p_kip_in - (M_p_kip_in - 0.7 * F_y_ksi * S_x_in3) * ((L_b_in - L_p_in) / (L_r_in - L_p_in))
        )
    else:
        zone = "ZONE_3_ELASTIC_LTB"
        M_n_uncapped_kip_in = F_cr_ksi * S_x_in3

    M_n_kip_in = min(M_n_uncapped_kip_in, M_p_kip_in)
    M_n_kip_ft = M_n_kip_in / 12.0
    phi_Mn_kip_ft = 0.90 * M_n_kip_ft
    asd_Mn_kip_ft = M_n_kip_ft / 1.67
    cap_active = M_n_uncapped_kip_in > M_p_kip_in * (1.0 + 1e-9)

    if claimed_Mn_kip_ft is not None:
        if claimed_Mn_kip_ft > M_p_kip_ft * (1.0 + 1e-4):
            errors.append(
                f"AISC360_F2_MP_CAP_VIOLATION: claimed Mn={claimed_Mn_kip_ft:.2f} > Mp={M_p_kip_ft:.2f} kip-ft "
                f"(forgot Mn <= Mp cap with Cb={C_b:.3f})"
            )
        elif abs(claimed_Mn_kip_ft - M_n_kip_ft) / max(M_n_kip_ft, 1e-9) > rel_tol:
            errors.append(
                f"AISC360_F2_MN_MISMATCH: claimed Mn={claimed_Mn_kip_ft:.2f} vs exact {M_n_kip_ft:.2f} kip-ft ({zone})"
            )

    if claimed_phi_Mn_kip_ft is not None:
        if abs(claimed_phi_Mn_kip_ft - phi_Mn_kip_ft) / max(phi_Mn_kip_ft, 1e-9) > rel_tol:
            errors.append(
                f"AISC360_F2_PHI_MN_MISMATCH: claimed phi_Mn={claimed_phi_Mn_kip_ft:.2f} vs exact {phi_Mn_kip_ft:.2f} kip-ft"
            )

    if claimed_Lr_ft is not None:
        if abs(claimed_Lr_ft - L_r_ft) / max(L_r_ft, 1e-9) > rel_tol:
            errors.append(
                f"AISC360_F2_LR_MISMATCH: claimed Lr={claimed_Lr_ft:.3f} vs exact {L_r_ft:.3f} ft (check r_ts={r_ts_in:.4f} vs r_y={r_y_in:.4f})"
            )

    if claimed_Fcr_ksi is not None:
        if abs(claimed_Fcr_ksi - F_cr_ksi) / max(F_cr_ksi, 1e-9) > rel_tol:
            errors.append(
                f"AISC360_F2_FCR_MISMATCH: claimed Fcr={claimed_Fcr_ksi:.3f} vs exact {F_cr_ksi:.3f} ksi (check r_ts and torsion J)"
            )

    return {
        "pass": len(errors) == 0,
        "zone": zone,
        "r_ts_in": round(r_ts_in, 4),
        "M_p_kip_ft": round(M_p_kip_ft, 2),
        "L_p_ft": round(L_p_ft, 3),
        "L_r_ft": round(L_r_ft, 3),
        "F_cr_ksi": round(F_cr_ksi, 3),
        "M_n_uncapped_kip_ft": round(M_n_uncapped_kip_in / 12.0, 2),
        "M_n_kip_ft": round(M_n_kip_ft, 2),
        "phi_Mn_kip_ft": round(phi_Mn_kip_ft, 2),
        "asd_Mn_kip_ft": round(asd_Mn_kip_ft, 2),
        "mp_cap_active": cap_active,
        "errors": errors,
    }


def verify_aisc360_f3_flb_and_cb(
    F_y_ksi: float,
    E_ksi: float,
    b_f_in: float,
    t_f_in: float,
    Z_x_in3: float,
    S_x_in3: float,
    M_max: Optional[float] = None,
    M_A: Optional[float] = None,
    M_B: Optional[float] = None,
    M_C: Optional[float] = None,
    claimed_Cb: Optional[float] = None,
    claimed_Mn_flb_kip_ft: Optional[float] = None,
    claimed_flange_compact: Optional[bool] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify ANSI/AISC 360-22 Eq. F1-1 C_b and §F3 Noncompact Flange Local Buckling."""
    errors: List[str] = []
    if min(F_y_ksi, E_ksi, b_f_in, t_f_in, Z_x_in3, S_x_in3) <= 0:
        return {"pass": False, "errors": ["Invalid non-positive flange/section input"]}

    lambda_f = b_f_in / (2.0 * t_f_in)
    sqrt_E_Fy = math.sqrt(E_ksi / F_y_ksi)
    lambda_pf = 0.38 * sqrt_E_Fy
    lambda_rf = 1.0 * sqrt_E_Fy
    M_p_kip_ft = (F_y_ksi * Z_x_in3) / 12.0
    M_r_kip_ft = (0.7 * F_y_ksi * S_x_in3) / 12.0

    if lambda_f <= lambda_pf:
        flange_class = "COMPACT"
        M_n_flb_kip_ft = M_p_kip_ft
    elif lambda_f <= lambda_rf:
        flange_class = "NONCOMPACT"
        M_n_flb_kip_ft = M_p_kip_ft - (M_p_kip_ft - M_r_kip_ft) * (
            (lambda_f - lambda_pf) / (lambda_rf - lambda_pf)
        )
    else:
        flange_class = "SLENDER"
        # Conservative k_c = 0.35 floor if h/t_w not provided
        M_n_flb_kip_ft = (0.9 * E_ksi * 0.35 * S_x_in3 / (lambda_f ** 2)) / 12.0

    is_compact = flange_class == "COMPACT"
    if claimed_flange_compact is not None and claimed_flange_compact != is_compact:
        errors.append(
            f"AISC360_F3_FLANGE_CLASS_TRAP: lambda_f={lambda_f:.4f} vs lambda_pf={lambda_pf:.4f} "
            f"-> {flange_class} (claimed_compact={claimed_flange_compact})"
        )

    if claimed_Mn_flb_kip_ft is not None:
        if abs(claimed_Mn_flb_kip_ft - M_n_flb_kip_ft) / max(M_n_flb_kip_ft, 1e-9) > rel_tol:
            errors.append(
                f"AISC360_F3_FLB_MN_MISMATCH: claimed Mn_flb={claimed_Mn_flb_kip_ft:.2f} vs exact {M_n_flb_kip_ft:.2f} kip-ft "
                f"(Mp={M_p_kip_ft:.2f}, class={flange_class})"
            )

    C_b_exact: Optional[float] = None
    if M_max is not None and M_A is not None and M_B is not None and M_C is not None:
        denom = 2.5 * abs(M_max) + 3.0 * abs(M_A) + 4.0 * abs(M_B) + 3.0 * abs(M_C)
        if denom <= 0:
            errors.append("AISC360_F1_CB_ZERO_DENOM: all quarter-point moments are zero")
        else:
            C_b_exact = (12.5 * abs(M_max)) / denom
            if claimed_Cb is not None and abs(claimed_Cb - C_b_exact) / max(C_b_exact, 1e-9) > rel_tol:
                errors.append(
                    f"AISC360_F1_CB_MISMATCH: claimed Cb={claimed_Cb:.4f} vs exact Eq. F1-1 {C_b_exact:.4f}"
                )

    return {
        "pass": len(errors) == 0,
        "lambda_f": round(lambda_f, 4),
        "lambda_pf": round(lambda_pf, 4),
        "lambda_rf": round(lambda_rf, 4),
        "flange_class": flange_class,
        "M_p_kip_ft": round(M_p_kip_ft, 2),
        "M_n_flb_kip_ft": round(M_n_flb_kip_ft, 2),
        "phi_Mn_flb_kip_ft": round(0.90 * M_n_flb_kip_ft, 2),
        "C_b_exact": round(C_b_exact, 4) if C_b_exact is not None else None,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Axis B — ASME B31.3 §304.1.2 Wall Thickness & §319 Thermal Expansion / SIF
# ---------------------------------------------------------------------------

def _asme_b313_y_factor(temp_F: float, material_class: str = "ferritic") -> float:
    """ASME B31.3 Table 304.1.1 coefficient Y (linearly interpolated)."""
    mc = material_class.lower()
    if mc == "cast_iron":
        return 0.0
    if mc == "other_ductile":
        return 0.4
    if mc == "austenitic":
        pts = [(1050.0, 0.4), (1100.0, 0.5), (1150.0, 0.7)]
    else:  # ferritic
        pts = [(900.0, 0.4), (950.0, 0.5), (1000.0, 0.7)]
    if temp_F <= pts[0][0]:
        return pts[0][1]
    if temp_F >= pts[-1][0]:
        return pts[-1][1]
    for (t0, y0), (t1, y1) in zip(pts, pts[1:]):
        if t0 <= temp_F <= t1:
            return y0 + (y1 - y0) * ((temp_F - t0) / (t1 - t0))
    return 0.4


def verify_asme_b313_wall_thickness(
    P_psig: float,
    D_od_in: float,
    S_psi: float,
    E_quality: float = 1.0,
    W_weld: float = 1.0,
    temp_F: float = 500.0,
    material_class: str = "ferritic",
    c_allowance_in: float = 0.0,
    mill_tol_frac: float = 0.125,
    t_nom_in: Optional[float] = None,
    claimed_t_in: Optional[float] = None,
    claimed_passes: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify ASME B31.3 §304.1.2 Eq. (3a) + Table 304.1.1 Y + -12.5% mill tolerance."""
    errors: List[str] = []
    if min(D_od_in, S_psi, E_quality, W_weld) <= 0 or P_psig < 0 or c_allowance_in < 0 or not (0.0 <= mill_tol_frac < 0.5):
        return {"pass": False, "errors": ["Invalid ASME B31.3 piping input"]}

    Y = _asme_b313_y_factor(temp_F, material_class)
    t_in = (P_psig * D_od_in) / (2.0 * (S_psi * E_quality * W_weld + P_psig * Y))
    t_m_in = t_in + c_allowance_in
    t_nom_req_in = t_m_in / (1.0 - mill_tol_frac)

    thin_wall_ok = (t_in < D_od_in / 6.0) and ((P_psig / (S_psi * E_quality)) <= 0.385)
    if not thin_wall_ok:
        errors.append(
            f"ASME_B313_THICK_WALL_DOMAIN: t={t_in:.4f} vs D/6={D_od_in/6.0:.4f}, P/(SE)={P_psig/(S_psi*E_quality):.4f} > 0.385"
        )

    if claimed_t_in is not None:
        if abs(claimed_t_in - t_in) / max(t_in, 1e-9) > rel_tol:
            errors.append(
                f"ASME_B313_EQ3A_MISMATCH: claimed t={claimed_t_in:.5f} vs exact Eq.(3a) {t_in:.5f} in "
                f"(Y={Y:.3f}, W={W_weld:.3f}; check Barlow PY/W omission)"
            )

    schedule_ok: Optional[bool] = None
    t_min_provided: Optional[float] = None
    if t_nom_in is not None:
        t_min_provided = t_nom_in * (1.0 - mill_tol_frac)
        schedule_ok = t_min_provided >= t_m_in - 1e-9
        if claimed_passes is not None and claimed_passes != schedule_ok:
            errors.append(
                f"ASME_B313_MILL_TOL_TRAP: t_nom={t_nom_in:.3f} in -> t_min={t_min_provided:.5f} in "
                f"vs t_m={t_m_in:.5f} in (t_nom_req={t_nom_req_in:.5f} in); exact_pass={schedule_ok} vs claimed={claimed_passes}"
            )

    return {
        "pass": len(errors) == 0,
        "Y_factor": round(Y, 4),
        "t_in": round(t_in, 5),
        "t_m_in": round(t_m_in, 5),
        "t_nom_req_in": round(t_nom_req_in, 5),
        "t_min_provided_in": round(t_min_provided, 5) if t_min_provided is not None else None,
        "thin_wall_ok": thin_wall_ok,
        "schedule_ok": schedule_ok,
        "errors": errors,
    }


def verify_asme_b313_thermal_expansion_sif(
    S_c_psi: float,
    S_h_psi: float,
    N_cycles: float,
    F_a_lbf: float,
    M_i_in_lbf: float,
    M_o_in_lbf: float,
    M_t_in_lbf: float,
    A_p_in2: float,
    Z_in3: float,
    i_i: float = 1.0,
    i_o: float = 1.0,
    i_a: float = 1.0,
    i_t: float = 1.0,
    f_m: float = 1.0,
    S_L_psi: Optional[float] = None,
    use_liberal_1b: bool = False,
    cap_20ksi_b313_2020: bool = True,
    claimed_S_E_psi: Optional[float] = None,
    claimed_S_A_psi: Optional[float] = None,
    claimed_passes: Optional[bool] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify ASME B31.3 §302.3.5(d) S_A, cycle factor f, and §319.4.4 S_E with directional SIFs."""
    errors: List[str] = []
    if min(S_c_psi, S_h_psi, N_cycles, A_p_in2, Z_in3, f_m) <= 0 or min(i_i, i_o, i_a, i_t) < 1.0:
        return {"pass": False, "errors": ["Invalid ASME B31.3 thermal stress input (SIFs must be >= 1.0)"]}

    f_raw = 6.0 * (N_cycles ** (-0.2))
    f_val = max(0.15, min(f_raw, f_m))

    sc_eff = min(S_c_psi, 20000.0) if cap_20ksi_b313_2020 else S_c_psi
    sh_eff = min(S_h_psi, 20000.0) if cap_20ksi_b313_2020 else S_h_psi

    S_A_1a = f_val * (1.25 * sc_eff + 0.25 * sh_eff)
    if use_liberal_1b and S_L_psi is not None and S_L_psi < sh_eff:
        S_A = f_val * (1.25 * (sc_eff + sh_eff) - S_L_psi)
        eq_used = "Eq_1b_liberal"
    else:
        S_A = S_A_1a
        eq_used = "Eq_1a"

    S_a = (i_a * F_a_lbf) / A_p_in2
    S_b = math.sqrt((i_i * M_i_in_lbf) ** 2 + (i_o * M_o_in_lbf) ** 2) / Z_in3
    S_t = (i_t * M_t_in_lbf) / (2.0 * Z_in3)
    S_E = math.sqrt((abs(S_a) + S_b) ** 2 + 4.0 * (S_t ** 2))

    exact_passes = S_E <= S_A + 1e-6
    severe_cyclic = (N_cycles > 7000.0) and (S_E > 0.8 * S_A)

    if claimed_S_E_psi is not None:
        if abs(claimed_S_E_psi - S_E) / max(S_E, 1e-9) > rel_tol:
            errors.append(
                f"ASME_B313_SE_MISMATCH: claimed S_E={claimed_S_E_psi:.2f} vs exact {S_E:.2f} psi "
                f"(check elbow SIF i_i={i_i:.3f}, i_o={i_o:.3f})"
            )

    if claimed_S_A_psi is not None:
        if abs(claimed_S_A_psi - S_A) / max(S_A, 1e-9) > rel_tol:
            errors.append(
                f"ASME_B313_SA_MISMATCH: claimed S_A={claimed_S_A_psi:.2f} vs exact {S_A:.2f} psi "
                f"(f={f_val:.4f} at N={int(N_cycles)}, {eq_used})"
            )

    if claimed_passes is not None and claimed_passes != exact_passes:
        errors.append(
            f"ASME_B313_STRESS_RANGE_VERDICT_TRAP: S_E/S_A={S_E/S_A:.4f} -> exact_pass={exact_passes} vs claimed={claimed_passes}"
        )

    return {
        "pass": len(errors) == 0,
        "f_factor": round(f_val, 6),
        "eq_used": eq_used,
        "S_a_psi": round(S_a, 2),
        "S_b_psi": round(S_b, 2),
        "S_t_psi": round(S_t, 2),
        "S_E_psi": round(S_E, 2),
        "S_A_psi": round(S_A, 2),
        "ratio_SE_SA": round(S_E / S_A, 4),
        "exact_passes": exact_passes,
        "severe_cyclic": severe_cyclic,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Axis C — arXiv:2612.04034v1 Sequential Stopping Rules (Beta-Mixture E-Process)
# ---------------------------------------------------------------------------

def compute_beta_mixture_evalue(n_leader: int, n_runner: int) -> float:
    """Exact one-sided Beta-mixture e-value E_m^Beta (arXiv:2612.04034v1 Eq. 4).

    E_m^Beta = [1 / ((m + 1) * C(m, n_leader))] * sum_{j=n_runner+1}^{m+1} C(m + 1, j)
    Uses exact math.comb for m <= 1000 and log-sum-exp via math.lgamma for m > 1000.
    """
    if n_leader < 0 or n_runner < 0:
        raise ValueError("Vote counts must be non-negative integers")
    m = n_leader + n_runner
    if m == 0:
        return 1.0
    if m <= 1000:
        num = sum(math.comb(m + 1, j) for j in range(n_runner + 1, m + 2))
        den = (m + 1) * math.comb(m, n_leader)
        return float(num) / float(den)

    # Overflow-safe log-sum-exp for large m > 1000
    log_m1_fact = math.lgamma(m + 2)
    log_den = math.log(m + 1) + math.lgamma(m + 1) - math.lgamma(n_leader + 1) - math.lgamma(n_runner + 1)
    log_terms = [
        log_m1_fact - math.lgamma(j + 1) - math.lgamma(m + 2 - j)
        for j in range(n_runner + 1, m + 2)
    ]
    max_lt = max(log_terms)
    log_num = max_lt + math.log(sum(math.exp(lt - max_lt) for lt in log_terms))
    return math.exp(log_num - log_den)


def verify_beta_mixture_eprocess_stopping(
    n_leader: int,
    n_runner: int,
    epsilon: float = 0.05,
    claimed_e_value: Optional[float] = None,
    claimed_stop: Optional[bool] = None,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """Verify exact Beta-mixture e-process stopping decision (arXiv:2612.04034v1 Eq. 4 & Cor. 4.1)."""
    errors: List[str] = []
    if n_leader < 0 or n_runner < 0 or not (0.0 < epsilon < 1.0):
        return {"pass": False, "errors": ["Invalid vote counts or epsilon"]}

    m = n_leader + n_runner
    threshold = 1.0 / epsilon
    e_val = compute_beta_mixture_evalue(n_leader, n_runner)
    should_stop = (m >= 1) and (e_val >= threshold)

    if claimed_e_value is not None:
        if abs(claimed_e_value - e_val) / max(e_val, 1e-9) > rel_tol:
            errors.append(
                f"BETASTOP_EVALUE_MISMATCH: claimed E_m={claimed_e_value:.4f} vs exact {e_val:.4f} "
                f"at ({n_leader}, {n_runner}) (check half-prior factor 2 on p in (0.5, 1))"
            )

    if claimed_stop is not None and claimed_stop != should_stop:
        if claimed_stop and not should_stop:
            errors.append(
                f"BETASTOP_PREMATURE_STOP_TRAP: claimed STOP at ({n_leader}, {n_runner}) "
                f"with E_m={e_val:.4f} < 1/eps={threshold:.2f}"
            )
        else:
            errors.append(
                f"BETASTOP_MISSED_CERTIFICATION: E_m={e_val:.4f} >= 1/eps={threshold:.2f} "
                f"already certifies stopping at ({n_leader}, {n_runner})"
            )

    return {
        "pass": len(errors) == 0,
        "m_decisive": m,
        "S_m": n_leader - n_runner,
        "e_value": round(e_val, 6),
        "threshold": round(threshold, 4),
        "should_stop": should_stop,
        "errors": errors,
    }


def verify_sequential_budget_and_eps_calibration(
    vote_stream: Sequence[Tuple[int, int]],
    K_cap: int,
    epsilon: Optional[float] = None,
    c_cost: Optional[float] = None,
    sigma: float = 1.0,
    alpha_loss: float = 1.0,
    theta_1: float = 0.20,
    claimed_eps_star: Optional[float] = None,
    claimed_samples_used: Optional[int] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify Prop. 3.7 cost-to-epsilon calibration and runaway budget guard after tau."""
    errors: List[str] = []
    if K_cap <= 0 or not vote_stream:
        return {"pass": False, "errors": ["Invalid K_cap or empty vote_stream"]}

    eps_star: Optional[float] = None
    if c_cost is not None:
        if min(c_cost, sigma, alpha_loss, theta_1) <= 0:
            return {"pass": False, "errors": ["Invalid cost/sigma/alpha/theta_1 parameter"]}
        eps_star = (2.0 * c_cost * (sigma ** 2)) / (alpha_loss * (theta_1 ** 2))
        if claimed_eps_star is not None:
            if abs(claimed_eps_star - eps_star) / max(eps_star, 1e-12) > rel_tol:
                errors.append(
                    f"BETASTOP_EPS_CALIB_MISMATCH: claimed eps*={claimed_eps_star:.6f} vs exact Prop.3.7 {eps_star:.6f}"
                )

    eps_eff = epsilon if epsilon is not None else (eps_star if eps_star is not None else 0.05)
    threshold = 1.0 / eps_eff

    tau: Optional[int] = None
    tau_e: Optional[float] = None
    for idx, (nl, nr) in enumerate(vote_stream, start=1):
        ev = compute_beta_mixture_evalue(nl, nr)
        if ev >= threshold:
            tau = idx
            tau_e = ev
            break

    optimal_used = tau if tau is not None else min(len(vote_stream), K_cap)
    wasted_calls = 0
    if claimed_samples_used is not None:
        if tau is not None and claimed_samples_used > tau:
            wasted_calls = claimed_samples_used - tau
            errors.append(
                f"BETASTOP_RUNAWAY_BUDGET_TRAP: used {claimed_samples_used} samples after certification at tau={tau} "
                f"(wasted {wasted_calls}/{K_cap} = {100.0 * wasted_calls / K_cap:.2f}% API calls)"
            )
        elif tau is not None and claimed_samples_used < tau:
            errors.append(
                f"BETASTOP_PREMATURE_TERMINATION: stopped at {claimed_samples_used} < certified tau={tau}"
            )

    savings_pct = 100.0 * max(0, K_cap - optimal_used) / K_cap
    return {
        "pass": len(errors) == 0,
        "eps_eff": round(eps_eff, 6),
        "eps_star": round(eps_star, 6) if eps_star is not None else None,
        "tau": tau,
        "tau_e_value": round(tau_e, 4) if tau_e is not None else None,
        "optimal_samples_used": optimal_used,
        "wasted_calls": wasted_calls,
        "savings_vs_cap_pct": round(savings_pct, 2),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Repair Hint Builder (serve.py integration)
# ---------------------------------------------------------------------------

def build_w102_aiscf2_b313_betastop_hint(findings: Sequence[Dict[str, Any]]) -> str:
    """Emit concise, zero-token repair guidance for Wave 102 failure codes."""
    codes = {str(f.get("code", "")) for f in findings}
    hints: List[str] = []
    if any(c.startswith(("WAVE102_AISC_F2", "WAVE102_AISC_F3", "AISC360_F2", "AISC360_F3", "AISC360_F1")) for c in codes):
        hints.append(
            "AISC 360-22 §F2-F3: enforce Mn <= Mp cap when Cb>1, use r_ts=sqrt(sqrt(Iy*Cw)/Sx) (not r_y) with J torsion, "
            "exact Eq. F1-1 Cb, and check §F3 noncompact FLB when bf/(2tf) > 0.38*sqrt(E/Fy)."
        )
    if any(c.startswith(("WAVE102_ASME_B313", "ASME_B313")) for c in codes):
        hints.append(
            "ASME B31.3 §304.1.2/§319: enforce Eq.(3a) t=PD/(2(SEW+PY)) with Table 304.1.1 Y, seamless -12.5% mill tolerance "
            "(t_nom*0.875 >= t+c), cycle factor f=max(0.15, min(6*N^-0.2, fm)), and elbow SIFs i_i, i_o >= 1.0 in S_E."
        )
    if any(c.startswith(("WAVE102_BETASTOP", "BETASTOP")) for c in codes):
        hints.append(
            "arXiv:2612.04034v1 Beta-Mixture Stopping: certify only when exact E_m^Beta >= 1/eps (e.g. 7-0 -> 31.875 >= 20, "
            "25-15 -> 1.255 < 20), and halt immediately at tau to avoid runaway Gemini 4 Neon API spend."
        )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# Deterministic Selftest Suite (Clean + Sabotage Traps)
# ---------------------------------------------------------------------------

def run_wave102_selftest() -> Dict[str, Any]:
    # 1. AISC 360-22 §F2 LTB (W18x50 A992)
    r1_clean = verify_aisc360_f2_ltb_flexure(
        F_y_ksi=50.0, E_ksi=29000.0, Z_x_in3=101.0, S_x_in3=88.9,
        I_y_in4=40.1, C_w_in6=3040.0, J_in4=1.24, h_o_in=17.4, r_y_in=1.65,
        L_b_ft=12.0, C_b=1.6667, claimed_Mn_kip_ft=420.83, claimed_phi_Mn_kip_ft=378.75,
        claimed_Lr_ft=16.961,
    )
    r1_trap_cap = verify_aisc360_f2_ltb_flexure(
        F_y_ksi=50.0, E_ksi=29000.0, Z_x_in3=101.0, S_x_in3=88.9,
        I_y_in4=40.1, C_w_in6=3040.0, J_in4=1.24, h_o_in=17.4, r_y_in=1.65,
        L_b_ft=12.0, C_b=1.6667, claimed_Mn_kip_ft=552.13,  # Forgot Mn <= Mp cap (+31.20%)
    )
    r1_trap_ry = verify_aisc360_f2_ltb_flexure(
        F_y_ksi=50.0, E_ksi=29000.0, Z_x_in3=101.0, S_x_in3=88.9,
        I_y_in4=40.1, C_w_in6=3040.0, J_in4=1.24, h_o_in=17.4, r_y_in=1.65,
        L_b_ft=25.0, C_b=1.0, claimed_Mn_kip_ft=112.33, claimed_Fcr_ksi=15.163,  # Substituted r_y (-22.17%)
    )

    # 2. AISC 360-22 §F3 FLB (W14x90 noncompact flange) + Eq. F1-1 C_b
    r2_clean = verify_aisc360_f3_flb_and_cb(
        F_y_ksi=50.0, E_ksi=29000.0, b_f_in=14.5, t_f_in=0.710, Z_x_in3=157.0, S_x_in3=143.0,
        M_max=1.0, M_A=0.75, M_B=1.0, M_C=0.75,
        claimed_Cb=1.1364, claimed_Mn_flb_kip_ft=637.34, claimed_flange_compact=False,
    )
    r2_trap = verify_aisc360_f3_flb_and_cb(
        F_y_ksi=50.0, E_ksi=29000.0, b_f_in=14.5, t_f_in=0.710, Z_x_in3=157.0, S_x_in3=143.0,
        M_max=1.0, M_A=0.75, M_B=1.0, M_C=0.75,
        claimed_Cb=1.0000, claimed_Mn_flb_kip_ft=654.17, claimed_flange_compact=True,
    )

    # 3. ASME B31.3 §304.1.2 Wall Thickness (NPS 8 A106 Gr. B @ 500°F, P=1200 psig, c=0.125")
    r3_clean = verify_asme_b313_wall_thickness(
        P_psig=1200.0, D_od_in=8.625, S_psi=18900.0, E_quality=1.0, W_weld=1.0,
        temp_F=500.0, material_class="ferritic", c_allowance_in=0.125, mill_tol_frac=0.125,
        t_nom_in=0.500, claimed_t_in=0.26703, claimed_passes=True,
    )
    r3_trap_mill = verify_asme_b313_wall_thickness(
        P_psig=1200.0, D_od_in=8.625, S_psi=18900.0, E_quality=1.0, W_weld=1.0,
        temp_F=500.0, material_class="ferritic", c_allowance_in=0.125, mill_tol_frac=0.125,
        t_nom_in=0.406, claimed_passes=True,  # Sch 60 false pass ignoring -12.5% mill tol
    )
    r3_trap_barlow = verify_asme_b313_wall_thickness(
        P_psig=1200.0, D_od_in=8.625, S_psi=10000.0, E_quality=1.0, W_weld=0.85,
        temp_F=1000.0, material_class="ferritic", c_allowance_in=0.0,
        claimed_t_in=0.51750,  # Naive Barlow omitting W=0.85 & Y=0.7 (-6.60% unconservative)
    )

    # 4. ASME B31.3 §319 Thermal Expansion & Elbow SIF (NPS 8 Sch 80 LR 90° elbow, N=100,000)
    r4_clean = verify_asme_b313_thermal_expansion_sif(
        S_c_psi=20000.0, S_h_psi=18900.0, N_cycles=100000.0,
        F_a_lbf=1500.0, M_i_in_lbf=250000.0, M_o_in_lbf=160000.0, M_t_in_lbf=60000.0,
        A_p_in2=12.7627, Z_in3=24.5139, i_i=1.7668, i_o=1.4724,
        claimed_S_E_psi=20684.22, claimed_S_A_psi=17835.00, claimed_passes=False,
    )
    r4_trap_sif_f = verify_asme_b313_thermal_expansion_sif(
        S_c_psi=20000.0, S_h_psi=18900.0, N_cycles=100000.0,
        F_a_lbf=1500.0, M_i_in_lbf=250000.0, M_o_in_lbf=160000.0, M_t_in_lbf=60000.0,
        A_p_in2=12.7627, Z_in3=24.5139, i_i=1.7668, i_o=1.4724,
        claimed_S_E_psi=12468.22, claimed_S_A_psi=29725.00, claimed_passes=True,
    )

    # 5. arXiv:2612.04034v1 Beta-Mixture E-Process Exact Stopping
    r5_clean_stop = verify_beta_mixture_eprocess_stopping(
        n_leader=7, n_runner=0, epsilon=0.05, claimed_e_value=31.875, claimed_stop=True,
    )
    r5_trap_premature = verify_beta_mixture_eprocess_stopping(
        n_leader=25, n_runner=15, epsilon=0.05, claimed_stop=True,  # E_40=1.2552 < 20.0
    )
    r5_trap_6_0 = verify_beta_mixture_eprocess_stopping(
        n_leader=6, n_runner=0, epsilon=0.05, claimed_e_value=36.2857, claimed_stop=True,  # Doubled bug
    )

    # 6. arXiv:2612.04034v1 Prop. 3.7 Calibration & Runaway Budget Guard
    unanimous_40 = [(k, 0) for k in range(1, 41)]
    r6_clean = verify_sequential_budget_and_eps_calibration(
        vote_stream=unanimous_40, K_cap=40, c_cost=0.001, sigma=1.0, alpha_loss=1.0, theta_1=0.20,
        claimed_eps_star=0.05, claimed_samples_used=7,
    )
    r6_trap_runaway = verify_sequential_budget_and_eps_calibration(
        vote_stream=unanimous_40, K_cap=40, c_cost=0.001, sigma=1.0, alpha_loss=1.0, theta_1=0.20,
        claimed_eps_star=0.05, claimed_samples_used=40,  # Wasted 33/40 = 82.5% calls
    )

    checks = [
        r1_clean["pass"], not r1_trap_cap["pass"], not r1_trap_ry["pass"],
        r2_clean["pass"], not r2_trap["pass"],
        r3_clean["pass"], not r3_trap_mill["pass"], not r3_trap_barlow["pass"],
        r4_clean["pass"], not r4_trap_sif_f["pass"], r4_clean["severe_cyclic"],
        r5_clean_stop["pass"], not r5_trap_premature["pass"], not r5_trap_6_0["pass"],
        r6_clean["pass"], not r6_trap_runaway["pass"],
    ]
    assert all(checks), f"Wave 102 selftest failed: {checks}"

    hint = build_w102_aiscf2_b313_betastop_hint([
        {"code": "WAVE102_AISC_F2_LTB_FAIL"},
        {"code": "WAVE102_ASME_B313_WALL_FAIL"},
        {"code": "WAVE102_BETASTOP_EPROCESS_FAIL"},
    ])
    assert "AISC 360-22" in hint and "ASME B31.3" in hint and "2612.04034v1" in hint

    return {
        "ok": True,
        "wave": 102,
        "version": "v10.89",
        "guards_verified": 6,
        "checks_passed": sum(1 for x in checks if x),
        "checks_total": len(checks),
        "r1_Mn_kip_ft": r1_clean["M_n_kip_ft"],
        "r2_Mn_flb_kip_ft": r2_clean["M_n_flb_kip_ft"],
        "r3_t_nom_req_in": r3_clean["t_nom_req_in"],
        "r4_SE_psi": r4_clean["S_E_psi"],
        "r5_E7_0": r5_clean_stop["e_value"],
        "r6_tau": r6_clean["tau"],
        "r6_savings_pct": r6_clean["savings_vs_cap_pct"],
    }


if __name__ == "__main__":
    print(run_wave102_selftest())
