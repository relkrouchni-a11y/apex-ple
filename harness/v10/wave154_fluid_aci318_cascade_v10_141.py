"""
APEX-HERMES v10.141 (Wave 154) — Deterministic Physical & Verification Guards
==============================================================================
Pure Python 3 stdlib module implementing six zero-dependency deterministic
verification guards derived from verified non-Kaggle authoritative sources:

1. isentropic_choked_nozzle_guard
   - Compressible isentropic choked/unchoked converging nozzle mass flow rate
     (NASA GRC / Engineering ToolBox): critical pressure ratio P*/P0,
     absolute pressure & Kelvin checks, choked mass flow vs. Saint-Venant
     unchoked equation, catching gauge/Celsius/incompressible-orifice traps.

2. iec60534_liquid_valve_cv_guard
   - IEC 60534-2-1:2011 / ISA-75.01 liquid control valve sizing (Cv and Kv):
     liquid critical pressure ratio factor F_F, choked pressure drop ceiling
     dP_max = F_L^2 * (P1 - F_F * Pv), flashing & cavitation regime detection,
     catching unchoked-dP undersizing, omitted F_L^2, and Kv/Cv unit swaps.

3. aci318_torsion_threshold_guard
   - ACI 318-19 Chapter 22.7 (§22.7.2.1, §22.7.4.1, §22.7.5.1, §9.5.4.1):
     threshold torsion T_th, design threshold phi*T_th (phi=0.75), cracking
     torsion T_cr = 4*T_th with sqrt(f'_c) cap (8.3 MPa^0.5 SI / 100 psi^0.5 US).

4. aci318_torsion_crushing_stirrups_guard
   - ACI 318-19 Eq. (22.7.7.1a) solid-section SRSS shear-torsion web crushing
     interaction check + Eq. (22.7.6.1a) closed stirrup reinforcement A_t/s
     (A_o = 0.85*A_oh, 1-leg A_t vs 2-leg 2*A_t), catching A_cp-for-A_oh,
     hollow linear-sum, omitted 0.85, and 1-leg/2-leg confusion traps.

5. correlated_cascade_ceiling_guard
   - Partially Correlated Verifier Cascades (Han 2026, arXiv:2607.13918):
     one-sided Beta(a,b) + blind-spot atom (1-pi) at alpha=1, exact moment m_k,
     concave posterior reliability r_k, blind-spot ceiling r_inf, and Odds-Law
     independence failure underestimation ratio.

6. two_sided_cascade_crossover_guard
   - Two-sided correlated verifier cascade (Han 2026, arXiv:2607.13918,
     Prop. 4.3): incremental log-odds gain delta_k, closed-form crossover depth
     k_dagger = (a_a*b_b - a_b*b_a)/(b_a - b_b), and deterministic stopping
     verdict (ALLOW_GATE / STOP_CEILING_UNREACHABLE / STOP_HARMFUL_CROSSOVER /
     STOP_DIMINISHING_RETURNS) to protect Gemini 4 Neon test-time budget.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# 1. Compressible Isentropic Choked Nozzle Flow Guard (NASA GRC)
# ---------------------------------------------------------------------------

def isentropic_choked_nozzle_guard(
    gamma: float,
    r_specific_j_kgk: float,
    p0_pa: float,
    t0_k: float,
    pb_pa: float,
    throat_area_m2: Optional[float] = None,
    throat_diameter_m: Optional[float] = None,
    cd: float = 1.0,
    claimed_mdot_kg_s: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Exact compressible isentropic converging nozzle mass flow rate (SI).
    Automatically detects choked vs. unchoked regime via P*/P0 = (2/(g+1))^(g/(g-1)).
    """
    if gamma <= 1.0:
        raise ValueError("gamma must be > 1.0")
    if r_specific_j_kgk <= 0.0:
        raise ValueError("r_specific_j_kgk must be > 0")
    if p0_pa <= 0.0 or pb_pa < 0.0 or pb_pa > p0_pa:
        raise ValueError("Require 0 <= pb_pa <= p0_pa and p0_pa > 0 (absolute pressures)")
    if t0_k <= 0.0:
        raise ValueError("t0_k must be > 0 K (absolute temperature)")
    if not (0.0 < cd <= 1.0):
        raise ValueError("cd must be in (0, 1]")

    if throat_area_m2 is None:
        if throat_diameter_m is None or throat_diameter_m <= 0.0:
            raise ValueError("Provide positive throat_area_m2 or throat_diameter_m")
        area = 0.25 * math.pi * (throat_diameter_m ** 2)
    else:
        if throat_area_m2 <= 0.0:
            raise ValueError("throat_area_m2 must be > 0")
        area = throat_area_m2

    crit_ratio = (2.0 / (gamma + 1.0)) ** (gamma / (gamma - 1.0))
    p_star_pa = p0_pa * crit_ratio
    pressure_ratio = pb_pa / p0_pa
    is_choked = pressure_ratio <= crit_ratio

    gamma_factor = math.sqrt(gamma) * ((2.0 / (gamma + 1.0)) ** ((gamma + 1.0) / (2.0 * (gamma - 1.0))))
    mdot_choked = cd * area * p0_pa * gamma_factor / math.sqrt(r_specific_j_kgk * t0_k)

    if is_choked:
        mdot_true = mdot_choked
        regime = "CHOKED"
    else:
        pr = pressure_ratio
        term = (pr ** (2.0 / gamma)) - (pr ** ((gamma + 1.0) / gamma))
        mdot_true = cd * area * p0_pa * math.sqrt(
            (2.0 * gamma) / (r_specific_j_kgk * t0_k * (gamma - 1.0)) * max(term, 0.0)
        )
        regime = "UNCHOKED"

    # Diagnostic trap reference values
    rho0 = p0_pa / (r_specific_j_kgk * t0_k)
    mdot_incompressible_trap = cd * area * math.sqrt(2.0 * rho0 * max(p0_pa - pb_pa, 0.0))

    warnings: List[str] = []
    if t0_k < 150.0:
        warnings.append("T0_LOW_POSSIBLE_CELSIUS_NOT_KELVIN")

    passed = True
    rel_err: Optional[float] = None
    if claimed_mdot_kg_s is not None:
        rel_err = abs(claimed_mdot_kg_s - mdot_true) / max(mdot_true, 1e-15)
        passed = rel_err <= rel_tol
        if not passed:
            warnings.append(
                f"CLAIMED_MDOT_MISMATCH(claimed={claimed_mdot_kg_s:.6f},true={mdot_true:.6f},rel_err={rel_err:.4%})"
            )

    return {
        "guard": "isentropic_choked_nozzle_guard",
        "pass": passed,
        "regime": regime,
        "is_choked": is_choked,
        "critical_pressure_ratio": round(crit_ratio, 6),
        "p_star_pa": round(p_star_pa, 3),
        "pressure_ratio_pb_p0": round(pressure_ratio, 6),
        "throat_area_m2": area,
        "mdot_kg_s": round(mdot_true, 6),
        "mdot_incompressible_trap_kg_s": round(mdot_incompressible_trap, 6),
        "rel_err": round(rel_err, 6) if rel_err is not None else None,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 2. IEC 60534-2-1 / ISA-75.01 Liquid Control Valve Cv / Kv Guard
# ---------------------------------------------------------------------------

def iec60534_liquid_valve_cv_guard(
    q_m3_h: float,
    p1_bar_a: float,
    p2_bar_a: float,
    pv_bar_a: float,
    pc_bar_a: float,
    gf: float,
    fl: float,
    fp: float = 1.0,
    n1_cv_si: float = 0.865,
    claimed_cv: Optional[float] = None,
    claimed_kv: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    IEC 60534-2-1:2011 / ISA-75.01 liquid control valve sizing in SI (m3/h, bar abs).
    Computes F_F, dP_max = F_L^2*(P1 - F_F*Pv), effective dP, Kv, Cv, and
    detects choked, flashing, and cavitating regimes.
    """
    if q_m3_h <= 0.0 or gf <= 0.0 or fp <= 0.0 or n1_cv_si <= 0.0:
        raise ValueError("q_m3_h, gf, fp, n1_cv_si must be > 0")
    if not (0.0 < fl <= 1.0):
        raise ValueError("fl must be in (0, 1]")
    if p1_bar_a <= p2_bar_a or p2_bar_a < 0.0:
        raise ValueError("Require 0 <= p2_bar_a < p1_bar_a (bar absolute)")
    if pv_bar_a < 0.0 or pc_bar_a <= 0.0 or pv_bar_a >= pc_bar_a:
        raise ValueError("Require 0 <= pv_bar_a < pc_bar_a")

    ff = 0.96 - 0.28 * math.sqrt(pv_bar_a / pc_bar_a)
    dp_actual = p1_bar_a - p2_bar_a
    dp_max = (fl ** 2) * (p1_bar_a - ff * pv_bar_a)
    if dp_max <= 0.0:
        raise ValueError("Upstream pressure P1 <= F_F * Pv (already vaporized upstream)")

    is_choked = dp_actual >= dp_max
    is_flashing = p2_bar_a <= pv_bar_a
    is_cavitating = is_choked and (p2_bar_a > pv_bar_a)
    dp_eff = min(dp_actual, dp_max)

    kv_true = q_m3_h / (fp * math.sqrt(dp_eff / gf))
    cv_true = q_m3_h / (n1_cv_si * fp * math.sqrt(dp_eff / gf))
    cv_unchoked_trap = q_m3_h / (n1_cv_si * fp * math.sqrt(dp_actual / gf))

    if is_choked and is_flashing:
        regime = "CHOKED_FLASHING"
    elif is_cavitating:
        regime = "CHOKED_CAVITATING"
    elif is_flashing:
        regime = "FLASHING"
    else:
        regime = "SUBCRITICAL_LIQUID"

    warnings: List[str] = []
    passed = True
    rel_err_cv: Optional[float] = None
    rel_err_kv: Optional[float] = None

    if claimed_cv is not None:
        rel_err_cv = abs(claimed_cv - cv_true) / max(cv_true, 1e-15)
        if rel_err_cv > rel_tol:
            passed = False
            warnings.append(
                f"CLAIMED_CV_MISMATCH(claimed={claimed_cv:.6f},true={cv_true:.6f},rel_err={rel_err_cv:.4%})"
            )
            if abs(claimed_cv - kv_true) / kv_true <= 0.02:
                warnings.append("TRAP_KV_REPORTED_AS_CV")
            if is_choked and abs(claimed_cv - cv_unchoked_trap) / cv_unchoked_trap <= 0.02:
                warnings.append("TRAP_IGNORED_CHOKING_DP_MAX")

    if claimed_kv is not None:
        rel_err_kv = abs(claimed_kv - kv_true) / max(kv_true, 1e-15)
        if rel_err_kv > rel_tol:
            passed = False
            warnings.append(
                f"CLAIMED_KV_MISMATCH(claimed={claimed_kv:.6f},true={kv_true:.6f},rel_err={rel_err_kv:.4%})"
            )

    return {
        "guard": "iec60534_liquid_valve_cv_guard",
        "pass": passed,
        "regime": regime,
        "is_choked": is_choked,
        "is_flashing": is_flashing,
        "is_cavitating": is_cavitating,
        "ff": round(ff, 6),
        "dp_actual_bar": round(dp_actual, 6),
        "dp_max_bar": round(dp_max, 6),
        "dp_eff_bar": round(dp_eff, 6),
        "kv": round(kv_true, 6),
        "cv": round(cv_true, 6),
        "cv_unchoked_trap": round(cv_unchoked_trap, 6),
        "rel_err_cv": round(rel_err_cv, 6) if rel_err_cv is not None else None,
        "rel_err_kv": round(rel_err_kv, 6) if rel_err_kv is not None else None,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 3. ACI 318-19 Chapter 22.7 Threshold & Cracking Torsion Guard
# ---------------------------------------------------------------------------

def aci318_torsion_threshold_guard(
    bw: float,
    h: float,
    fc: float,
    tu: float,
    units: str = "SI",
    lam: float = 1.0,
    phi: float = 0.75,
    claimed_phi_t_th: Optional[float] = None,
    claimed_torsion_required: Optional[bool] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    ACI 318-19 §22.7.4.1 / §22.7.5.1 / §9.5.4.1 solid nonprestressed RC beam
    threshold torsion T_th, design threshold phi*T_th, and cracking torsion T_cr.
      - SI: bw, h in mm; fc in MPa; tu & outputs in kN*m (sqrt(fc) <= 8.3 MPa^0.5)
      - US: bw, h in in; fc in psi; tu & outputs in kip*ft (sqrt(fc) <= 100 psi^0.5)
    """
    if bw <= 0.0 or h <= 0.0 or fc <= 0.0 or tu < 0.0:
        raise ValueError("bw, h, fc must be > 0 and tu >= 0")
    if not (0.75 <= lam <= 1.0) or not (0.0 < phi <= 1.0):
        raise ValueError("lam must be in [0.75, 1.0] and phi in (0, 1]")

    u = units.upper()
    if u not in ("SI", "US"):
        raise ValueError("units must be 'SI' or 'US'")

    a_cp = bw * h
    p_cp = 2.0 * (bw + h)
    raw_sqrt_fc = math.sqrt(fc)
    warnings: List[str] = []

    if u == "SI":
        sqrt_fc = min(raw_sqrt_fc, 8.3)
        if raw_sqrt_fc > 8.3:
            warnings.append("SQRT_FC_CAPPED_AT_8_3_MPA_PER_ACI_22_7_2_1")
        t_th = (0.083 * lam * sqrt_fc * (a_cp ** 2) / p_cp) / 1e6  # kN*m
        t_cr_table = (0.33 * lam * sqrt_fc * (a_cp ** 2) / p_cp) / 1e6  # kN*m
        torque_unit = "kN*m"
    else:
        sqrt_fc = min(raw_sqrt_fc, 100.0)
        if raw_sqrt_fc > 100.0:
            warnings.append("SQRT_FC_CAPPED_AT_100_PSI_PER_ACI_22_7_2_1")
        t_th = (1.0 * lam * sqrt_fc * (a_cp ** 2) / p_cp) / 12000.0  # kip*ft
        t_cr_table = 4.0 * t_th
        torque_unit = "kip*ft"

    phi_t_th = phi * t_th
    t_cr = 4.0 * t_th
    phi_t_cr = phi * t_cr
    torsion_required = tu >= phi_t_th

    passed = True
    rel_err: Optional[float] = None
    if claimed_phi_t_th is not None:
        rel_err = abs(claimed_phi_t_th - phi_t_th) / max(phi_t_th, 1e-15)
        if rel_err > rel_tol:
            passed = False
            warnings.append(
                f"CLAIMED_PHI_T_TH_MISMATCH(claimed={claimed_phi_t_th:.4f},true={phi_t_th:.4f},rel_err={rel_err:.4%})"
            )
            if abs(claimed_phi_t_th - t_th) / t_th <= 0.02:
                warnings.append("TRAP_OMITTED_PHI_0_75_ON_T_TH")

    if claimed_torsion_required is not None and claimed_torsion_required != torsion_required:
        passed = False
        warnings.append(
            f"TORSION_REQUIRED_MISMATCH(claimed={claimed_torsion_required},true={torsion_required})"
        )

    return {
        "guard": "aci318_torsion_threshold_guard",
        "pass": passed,
        "units": u,
        "torque_unit": torque_unit,
        "a_cp": round(a_cp, 3),
        "p_cp": round(p_cp, 3),
        "sqrt_fc_eff": round(sqrt_fc, 6),
        "t_th": round(t_th, 4),
        "phi_t_th": round(phi_t_th, 4),
        "t_cr": round(t_cr, 4),
        "t_cr_si_033": round(t_cr_table, 4),
        "phi_t_cr": round(phi_t_cr, 4),
        "torsion_required": torsion_required,
        "rel_err": round(rel_err, 6) if rel_err is not None else None,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 4. ACI 318-19 Eq. 22.7.7.1a Web Crushing & Eq. 22.7.6.1a Stirrups Guard
# ---------------------------------------------------------------------------

def aci318_torsion_crushing_stirrups_guard(
    bw: float,
    h: float,
    cover: float,
    ds: float,
    d: float,
    fc: float,
    fyt: float,
    vu: float,
    tu: float,
    units: str = "SI",
    lam: float = 1.0,
    phi: float = 0.75,
    theta_deg: float = 45.0,
    claimed_lhs_stress: Optional[float] = None,
    claimed_at_over_s: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    ACI 318-19 solid rectangular RC section:
      - Eq. (22.7.7.1a) SRSS shear-torsion web crushing interaction check
      - Eq. (22.7.6.1a) transverse torsion stirrup area per unit length A_t/s (1 leg)
        and 2*A_t/s (2 legs of closed stirrup), with A_o = 0.85 * A_oh.
      - SI: bw, h, cover, ds, d [mm]; fc, fyt [MPa]; vu [kN]; tu [kN*m]; A_t/s [mm^2/mm]
      - US: bw, h, cover, ds, d [in]; fc, fyt [psi]; vu [kips]; tu [kip*ft]; A_t/s [in^2/in]
    """
    if bw <= 0.0 or h <= 0.0 or d <= 0.0 or fc <= 0.0 or fyt <= 0.0:
        raise ValueError("bw, h, d, fc, fyt must be > 0")
    if cover < 0.0 or ds <= 0.0 or vu < 0.0 or tu < 0.0:
        raise ValueError("Invalid cover, ds, vu, or tu")
    if not (30.0 <= theta_deg <= 60.0):
        raise ValueError("ACI 318-19 §22.7.6.1 requires 30 deg <= theta <= 60 deg")

    u = units.upper()
    if u not in ("SI", "US"):
        raise ValueError("units must be 'SI' or 'US'")

    x0 = bw - 2.0 * (cover + 0.5 * ds)
    y0 = h - 2.0 * (cover + 0.5 * ds)
    if x0 <= 0.0 or y0 <= 0.0:
        raise ValueError("Closed stirrup centerline dimensions x0, y0 must be > 0")

    a_oh = x0 * y0
    p_h = 2.0 * (x0 + y0)
    a_o = 0.85 * a_oh
    cot_theta = 1.0 / math.tan(math.radians(theta_deg))

    if u == "SI":
        sqrt_fc = min(math.sqrt(fc), 8.3)
        vu_force = vu * 1e3  # N
        tu_moment = tu * 1e6  # N*mm
        vc_stress = 0.17 * lam * sqrt_fc  # MPa
        rhs_limit = phi * (vc_stress + 0.66 * sqrt_fc)  # MPa
        stress_unit = "MPa"
        steel_unit = "mm^2/mm"
    else:
        sqrt_fc = min(math.sqrt(fc), 100.0)
        vu_force = vu * 1e3  # lb
        tu_moment = tu * 12000.0  # lb*in
        vc_stress = 2.0 * lam * sqrt_fc  # psi
        rhs_limit = phi * (vc_stress + 8.0 * sqrt_fc)  # psi
        stress_unit = "psi"
        steel_unit = "in^2/in"

    v_u_stress = vu_force / (bw * d)
    t_u_stress = (tu_moment * p_h) / (1.7 * (a_oh ** 2))
    lhs_srss = math.hypot(v_u_stress, t_u_stress)
    lhs_linear_trap = v_u_stress + t_u_stress

    a_cp = bw * h
    t_u_acp_trap = (tu_moment * p_h) / (1.7 * (a_cp ** 2))
    lhs_acp_trap = math.hypot(v_u_stress, t_u_acp_trap)

    crushing_ok = lhs_srss <= rhs_limit
    utilization = lhs_srss / rhs_limit

    at_over_s = tu_moment / (phi * 2.0 * a_o * fyt * cot_theta)
    two_at_over_s = 2.0 * at_over_s
    at_over_s_no_085_trap = tu_moment / (phi * 2.0 * a_oh * fyt * cot_theta)

    warnings: List[str] = []
    passed = True
    rel_err_lhs: Optional[float] = None
    rel_err_at: Optional[float] = None

    if not crushing_ok:
        warnings.append("WEB_CRUSHING_EXCEEDED_ENLARGE_SECTION")

    if claimed_lhs_stress is not None:
        rel_err_lhs = abs(claimed_lhs_stress - lhs_srss) / max(lhs_srss, 1e-15)
        if rel_err_lhs > rel_tol:
            passed = False
            warnings.append(
                f"CLAIMED_LHS_MISMATCH(claimed={claimed_lhs_stress:.4f},true={lhs_srss:.4f},rel_err={rel_err_lhs:.4%})"
            )
            if abs(claimed_lhs_stress - lhs_linear_trap) / lhs_linear_trap <= 0.02:
                warnings.append("TRAP_HOLLOW_LINEAR_SUM_ON_SOLID_SECTION")
            if abs(claimed_lhs_stress - lhs_acp_trap) / lhs_acp_trap <= 0.02:
                warnings.append("TRAP_USED_A_CP_INSTEAD_OF_A_OH")

    if claimed_at_over_s is not None:
        rel_err_at = abs(claimed_at_over_s - at_over_s) / max(at_over_s, 1e-15)
        if rel_err_at > rel_tol:
            passed = False
            warnings.append(
                f"CLAIMED_AT_S_MISMATCH(claimed={claimed_at_over_s:.5f},true={at_over_s:.5f},rel_err={rel_err_at:.4%})"
            )
            if abs(claimed_at_over_s - at_over_s_no_085_trap) / at_over_s_no_085_trap <= 0.02:
                warnings.append("TRAP_FORGOT_0_85_IN_A_O")
            if abs(claimed_at_over_s - two_at_over_s) / two_at_over_s <= 0.02:
                warnings.append("TRAP_REPORTED_2AT_INSTEAD_OF_1LEG_AT")

    return {
        "guard": "aci318_torsion_crushing_stirrups_guard",
        "pass": passed,
        "units": u,
        "stress_unit": stress_unit,
        "steel_unit": steel_unit,
        "x0": round(x0, 3),
        "y0": round(y0, 3),
        "a_oh": round(a_oh, 3),
        "a_o": round(a_o, 3),
        "p_h": round(p_h, 3),
        "v_u_stress": round(v_u_stress, 4),
        "t_u_stress": round(t_u_stress, 4),
        "lhs_srss": round(lhs_srss, 4),
        "rhs_limit": round(rhs_limit, 4),
        "utilization": round(utilization, 4),
        "crushing_ok": crushing_ok,
        "at_over_s_1leg": round(at_over_s, 5),
        "two_at_over_s_2leg": round(two_at_over_s, 5),
        "rel_err_lhs": round(rel_err_lhs, 6) if rel_err_lhs is not None else None,
        "rel_err_at": round(rel_err_at, 6) if rel_err_at is not None else None,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 5. Partially Correlated Verifier Cascade — One-Sided & Blind-Spot Ceiling
#    (Han 2026, arXiv:2607.13918)
# ---------------------------------------------------------------------------

def _beta_moment(a: float, b: float, k: int) -> float:
    """Exact k-th moment E[X^k] for X ~ Beta(a, b) via Pochhammer ratio."""
    m = 1.0
    for j in range(k):
        m *= (a + j) / (a + b + j)
    return m


def correlated_cascade_ceiling_guard(
    p0: float,
    a_alpha: float,
    b_alpha: float,
    k_gates: int,
    r_target: float,
    pi_non_blind: float = 1.0,
    claimed_r_k: Optional[float] = None,
    abs_tol: float = 0.01,
) -> Dict[str, Any]:
    """
    One-sided correlated verifier cascade (beta=1, alpha ~ pi*Beta(a,b) + (1-pi)*delta_1).
    Implements Prop. 3.1 / Thm. 3.3 / Blind-Spot Ceiling from Han (2026, arXiv:2607.13918).
    """
    if not (0.0 < p0 < 1.0) or not (0.0 < r_target < 1.0):
        raise ValueError("p0 and r_target must be in (0, 1)")
    if a_alpha <= 0.0 or b_alpha <= 0.0 or k_gates < 1:
        raise ValueError("a_alpha, b_alpha > 0 and k_gates >= 1 required")
    if not (0.0 <= pi_non_blind <= 1.0):
        raise ValueError("pi_non_blind must be in [0, 1]")

    blind_mass = 1.0 - pi_non_blind
    m_k = pi_non_blind * _beta_moment(a_alpha, b_alpha, k_gates) + blind_mass
    r_k_corr = p0 / (p0 + (1.0 - p0) * m_k)

    alpha_mean = pi_non_blind * (a_alpha / (a_alpha + b_alpha)) + blind_mass
    r_k_ind = p0 / (p0 + (1.0 - p0) * (alpha_mean ** k_gates))

    if blind_mass > 0.0:
        r_inf = p0 / (p0 + (1.0 - p0) * blind_mass)
        max_evidence_nats: Optional[float] = -math.log(blind_mass)
    else:
        r_inf = 1.0
        max_evidence_nats = None

    fail_corr = 1.0 - r_k_corr
    fail_ind = max(1.0 - r_k_ind, 1e-15)
    underestimation_factor = fail_corr / fail_ind
    rho_v_beta = 1.0 / (a_alpha + b_alpha + 1.0)

    if r_inf < r_target:
        verdict = "STOP_CEILING_UNREACHABLE"
    elif r_k_corr >= r_target:
        verdict = "TARGET_MET"
    else:
        verdict = "ALLOW_GATE"

    warnings: List[str] = []
    passed = True
    if verdict == "STOP_CEILING_UNREACHABLE":
        warnings.append("BLIND_SPOT_CEILING_BELOW_TARGET_DECORRELATE_VERIFIERS")

    abs_err: Optional[float] = None
    if claimed_r_k is not None:
        abs_err = abs(claimed_r_k - r_k_corr)
        if abs_err > abs_tol:
            passed = False
            warnings.append(
                f"CLAIMED_RELIABILITY_MISMATCH(claimed={claimed_r_k:.4f},true={r_k_corr:.4f})"
            )
            if abs(claimed_r_k - r_k_ind) <= 0.01:
                warnings.append("TRAP_INDEPENDENCE_ODDS_LAW_OVERCONFIDENCE")

    return {
        "guard": "correlated_cascade_ceiling_guard",
        "pass": passed,
        "verdict": verdict,
        "k_gates": k_gates,
        "m_k": round(m_k, 6),
        "r_k_corr": round(r_k_corr, 6),
        "r_k_ind_trap": round(r_k_ind, 6),
        "r_inf_ceiling": round(r_inf, 6),
        "max_evidence_nats": round(max_evidence_nats, 4) if max_evidence_nats is not None else None,
        "failure_underestimation_x": round(underestimation_factor, 2),
        "rho_v_beta": round(rho_v_beta, 4),
        "abs_err": round(abs_err, 6) if abs_err is not None else None,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 6. Two-Sided Correlated Verifier Cascade & Closed-Form Crossover Guard
#    (Han 2026, arXiv:2607.13918, Prop. 4.3)
# ---------------------------------------------------------------------------

def two_sided_cascade_crossover_guard(
    p0: float,
    a_alpha: float,
    b_alpha: float,
    a_beta: float,
    b_beta: float,
    k_next: int,
    r_target: float = 0.90,
    delta_min: float = 0.05,
    pi_alpha: float = 1.0,
    pi_beta: float = 1.0,
    claimed_r_k: Optional[float] = None,
    abs_tol: float = 0.01,
) -> Dict[str, Any]:
    """
    Two-sided correlated verifier cascade: alpha ~ Beta(a_alpha, b_alpha),
    beta ~ Beta(a_beta, b_beta) (with optional blind-spot atoms 1-pi_alpha, 1-pi_beta).
    Computes incremental log-odds gain delta_k, closed-form crossover depth k_dagger,
    and deterministic stopping decision for Gemini 4 Neon test-time budget control.
    """
    if not (0.0 < p0 < 1.0) or not (0.0 < r_target < 1.0):
        raise ValueError("p0 and r_target must be in (0, 1)")
    if min(a_alpha, b_alpha, a_beta, b_beta) <= 0.0 or k_next < 1:
        raise ValueError("Beta parameters must be > 0 and k_next >= 1")
    if not (0.0 <= pi_alpha <= 1.0) or not (0.0 <= pi_beta <= 1.0):
        raise ValueError("pi_alpha and pi_beta must be in [0, 1]")

    blind_a = 1.0 - pi_alpha
    blind_b = 1.0 - pi_beta

    m_a_k = pi_alpha * _beta_moment(a_alpha, b_alpha, k_next) + blind_a
    m_b_k = pi_beta * _beta_moment(a_beta, b_beta, k_next) + blind_b
    m_a_prev = pi_alpha * _beta_moment(a_alpha, b_alpha, k_next - 1) + blind_a
    m_b_prev = pi_beta * _beta_moment(a_beta, b_beta, k_next - 1) + blind_b

    ell_0 = math.log(p0 / (1.0 - p0))
    ell_k = ell_0 + math.log(m_b_k) - math.log(m_a_k)
    r_k_corr = 1.0 / (1.0 + math.exp(-ell_k))

    delta_k = (math.log(m_b_k) - math.log(m_b_prev)) - (math.log(m_a_k) - math.log(m_a_prev))

    alpha_bar = pi_alpha * (a_alpha / (a_alpha + b_alpha)) + blind_a
    beta_bar = pi_beta * (a_beta / (a_beta + b_beta)) + blind_b
    lambda_bar = beta_bar / alpha_bar
    ell_k_ind = ell_0 + k_next * math.log(lambda_bar)
    r_k_ind = 1.0 / (1.0 + math.exp(-ell_k_ind))

    tail_diff = b_alpha - b_beta
    if abs(tail_diff) > 1e-12:
        k_dagger: Optional[float] = (a_alpha * b_beta - a_beta * b_alpha) / tail_diff
    else:
        k_dagger = None

    if blind_a > 0.0 and blind_b > 0.0:
        r_inf = (p0 * blind_b) / (p0 * blind_b + (1.0 - p0) * blind_a)
    elif blind_a > 0.0:
        r_inf = 0.0
    elif blind_b > 0.0:
        r_inf = 1.0
    else:
        # Pure Beta asymptotic trichotomy
        r_inf = 1.0 if tail_diff > 0.0 else (0.0 if tail_diff < 0.0 else r_k_corr)

    if (blind_a > 0.0) and (r_inf < r_target):
        verdict = "STOP_CEILING_UNREACHABLE"
    elif delta_k <= 0.0:
        verdict = "STOP_HARMFUL_CROSSOVER"
    elif delta_k < delta_min:
        verdict = "STOP_DIMINISHING_RETURNS"
    else:
        verdict = "ALLOW_GATE"

    warnings: List[str] = []
    passed = True
    if verdict == "STOP_HARMFUL_CROSSOVER":
        warnings.append("SURVIVORSHIP_CROSSOVER_ADDITIONAL_GATE_LOWERS_RELIABILITY")
    elif verdict == "STOP_CEILING_UNREACHABLE":
        warnings.append("TWO_SIDED_CEILING_BELOW_TARGET")
    elif verdict == "STOP_DIMINISHING_RETURNS":
        warnings.append("MARGINAL_LOG_ODDS_BELOW_DELTA_MIN")

    abs_err: Optional[float] = None
    if claimed_r_k is not None:
        abs_err = abs(claimed_r_k - r_k_corr)
        if abs_err > abs_tol:
            passed = False
            warnings.append(
                f"CLAIMED_R_K_MISMATCH(claimed={claimed_r_k:.4f},true={r_k_corr:.4f})"
            )
            if abs(claimed_r_k - r_k_ind) <= 0.01:
                warnings.append("TRAP_INDEPENDENCE_ODDS_LAW_OVERCONFIDENCE")

    return {
        "guard": "two_sided_cascade_crossover_guard",
        "pass": passed,
        "verdict": verdict,
        "k_next": k_next,
        "delta_k_nats": round(delta_k, 4),
        "r_k_corr": round(r_k_corr, 4),
        "r_k_ind_trap": round(r_k_ind, 6),
        "lambda_bar": round(lambda_bar, 4),
        "tail_diff_ba_minus_bb": round(tail_diff, 4),
        "k_dagger": round(k_dagger, 4) if k_dagger is not None else None,
        "r_inf": round(r_inf, 4),
        "abs_err": round(abs_err, 6) if abs_err is not None else None,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Unified Wave 154 Dispatcher
# ---------------------------------------------------------------------------

def run_wave154_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch one or more Wave 154 guards by key."""
    results: Dict[str, Any] = {}
    if "choked_nozzle" in payload:
        results["choked_nozzle"] = isentropic_choked_nozzle_guard(**payload["choked_nozzle"])
    if "control_valve_cv" in payload:
        results["control_valve_cv"] = iec60534_liquid_valve_cv_guard(**payload["control_valve_cv"])
    if "aci318_threshold" in payload:
        results["aci318_threshold"] = aci318_torsion_threshold_guard(**payload["aci318_threshold"])
    if "aci318_crushing_stirrups" in payload:
        results["aci318_crushing_stirrups"] = aci318_torsion_crushing_stirrups_guard(
            **payload["aci318_crushing_stirrups"]
        )
    if "cascade_ceiling" in payload:
        results["cascade_ceiling"] = correlated_cascade_ceiling_guard(**payload["cascade_ceiling"])
    if "cascade_crossover" in payload:
        results["cascade_crossover"] = two_sided_cascade_crossover_guard(
            **payload["cascade_crossover"]
        )
    all_pass = all(v.get("pass", False) for v in results.values()) if results else True
    return {"wave": "154", "version": "v10.141", "all_pass": all_pass, "results": results}


# ---------------------------------------------------------------------------
# Self-Test Suite (12 Deterministic Unit Tests)
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    passed = 0
    total = 12

    # T1: Choked air nozzle exact benchmark (NASA GRC)
    r1 = isentropic_choked_nozzle_guard(
        gamma=1.4, r_specific_j_kgk=287.05, p0_pa=500000.0, t0_k=300.0,
        pb_pa=150000.0, throat_diameter_m=0.020, cd=0.98, claimed_mdot_kg_s=0.359192,
    )
    assert r1["pass"] and r1["is_choked"] and abs(r1["mdot_kg_s"] - 0.359192) < 1e-5
    assert abs(r1["critical_pressure_ratio"] - 0.528282) < 1e-5
    passed += 1

    # T2: Choked nozzle trap — incompressible orifice (+72.80%) & blind Saint-Venant (-11.79%)
    r2 = isentropic_choked_nozzle_guard(
        gamma=1.4, r_specific_j_kgk=287.05, p0_pa=500000.0, t0_k=300.0,
        pb_pa=150000.0, throat_diameter_m=0.020, cd=0.98, claimed_mdot_kg_s=0.620684,
    )
    assert not r2["pass"] and r2["rel_err"] > 0.70
    passed += 1

    # T3: IEC 60534-2-1 hot-water flashing/choked control valve exact benchmark
    r3 = iec60534_liquid_valve_cv_guard(
        q_m3_h=20.0, p1_bar_a=8.0, p2_bar_a=0.5, pv_bar_a=1.014, pc_bar_a=220.64,
        gf=958.4 / 999.1, fl=0.90, claimed_cv=9.479271, claimed_kv=8.199569,
    )
    assert r3["pass"] and r3["regime"] == "CHOKED_FLASHING"
    assert abs(r3["ff"] - 0.941018) < 1e-5 and abs(r3["dp_max_bar"] - 5.707104) < 1e-4
    passed += 1

    # T4: Control valve traps — ignoring choking (-12.77%) & Kv-as-Cv swap (-13.50%)
    r4a = iec60534_liquid_valve_cv_guard(
        q_m3_h=20.0, p1_bar_a=8.0, p2_bar_a=0.5, pv_bar_a=1.014, pc_bar_a=220.64,
        gf=958.4 / 999.1, fl=0.90, claimed_cv=8.268985,
    )
    r4b = iec60534_liquid_valve_cv_guard(
        q_m3_h=20.0, p1_bar_a=8.0, p2_bar_a=0.5, pv_bar_a=1.014, pc_bar_a=220.64,
        gf=958.4 / 999.1, fl=0.90, claimed_cv=8.199569,
    )
    assert (not r4a["pass"]) and ("TRAP_IGNORED_CHOKING_DP_MAX" in r4a["warnings"])
    assert (not r4b["pass"]) and ("TRAP_KV_REPORTED_AS_CV" in r4b["warnings"])
    passed += 1

    # T5: ACI 318-19 SI threshold & cracking torsion exact benchmark
    r5 = aci318_torsion_threshold_guard(
        bw=350.0, h=600.0, fc=30.0, tu=35.0, units="SI",
        claimed_phi_t_th=7.9138, claimed_torsion_required=True,
    )
    assert r5["pass"] and abs(r5["t_th"] - 10.5517) < 1e-3 and abs(r5["t_cr"] - 42.2069) < 1e-3
    passed += 1

    # T6: ACI 318-19 US threshold torsion + omitted phi=0.75 trap (+33.3%)
    r6_ok = aci318_torsion_threshold_guard(
        bw=14.0, h=24.0, fc=4000.0, tu=30.0, units="US",
        claimed_phi_t_th=5.8719, claimed_torsion_required=True,
    )
    r6_trap = aci318_torsion_threshold_guard(
        bw=14.0, h=24.0, fc=4000.0, tu=30.0, units="US", claimed_phi_t_th=7.8291,
    )
    assert r6_ok["pass"] and (not r6_trap["pass"])
    assert "TRAP_OMITTED_PHI_0_75_ON_T_TH" in r6_trap["warnings"]
    passed += 1

    # T7: ACI 318-19 SI web crushing & closed stirrups exact benchmark
    r7 = aci318_torsion_crushing_stirrups_guard(
        bw=350.0, h=600.0, cover=40.0, ds=12.0, d=530.0, fc=30.0, fyt=420.0,
        vu=180.0, tu=35.0, units="SI", claimed_lhs_stress=2.0768, claimed_at_over_s=0.49868,
    )
    assert r7["pass"] and r7["crushing_ok"]
    assert abs(r7["rhs_limit"] - 3.4096) < 1e-3 and abs(r7["two_at_over_s_2leg"] - 0.99737) < 1e-4
    passed += 1

    # T8: ACI 318-19 US crushing/stirrups + traps (linear sum, A_cp, forgot 0.85, 2*At)
    r8_ok = aci318_torsion_crushing_stirrups_guard(
        bw=14.0, h=24.0, cover=1.5, ds=0.5, d=21.5, fc=4000.0, fyt=60000.0,
        vu=45.0, tu=30.0, units="US", claimed_lhs_stress=320.39, claimed_at_over_s=0.02186,
    )
    r8_lin = aci318_torsion_crushing_stirrups_guard(
        bw=14.0, h=24.0, cover=1.5, ds=0.5, d=21.5, fc=4000.0, fyt=60000.0,
        vu=45.0, tu=30.0, units="US", claimed_lhs_stress=432.87,
    )
    r8_acp = aci318_torsion_crushing_stirrups_guard(
        bw=14.0, h=24.0, cover=1.5, ds=0.5, d=21.5, fc=4000.0, fyt=60000.0,
        vu=45.0, tu=30.0, units="US", claimed_lhs_stress=189.41,
    )
    r8_no85 = aci318_torsion_crushing_stirrups_guard(
        bw=14.0, h=24.0, cover=1.5, ds=0.5, d=21.5, fc=4000.0, fyt=60000.0,
        vu=45.0, tu=30.0, units="US", claimed_at_over_s=0.01858,
    )
    assert r8_ok["pass"] and abs(r8_ok["rhs_limit"] - 474.34) < 0.05
    assert (not r8_lin["pass"]) and ("TRAP_HOLLOW_LINEAR_SUM_ON_SOLID_SECTION" in r8_lin["warnings"])
    assert (not r8_acp["pass"]) and ("TRAP_USED_A_CP_INSTEAD_OF_A_OH" in r8_acp["warnings"])
    assert (not r8_no85["pass"]) and ("TRAP_FORGOT_0_85_IN_A_O" in r8_no85["warnings"])
    passed += 1

    # T9: arXiv:2607.13918 Blind-spot ceiling trap (k=5 & k=10, r_inf=0.9524 < 0.98)
    r9 = correlated_cascade_ceiling_guard(
        p0=0.50, a_alpha=2.0, b_alpha=3.0, k_gates=10, r_target=0.98,
        pi_non_blind=0.95, claimed_r_k=0.9998,
    )
    assert (not r9["pass"]) and r9["verdict"] == "STOP_CEILING_UNREACHABLE"
    assert abs(r9["r_inf_ceiling"] - 0.952381) < 1e-4
    assert r9["failure_underestimation_x"] > 250.0
    assert "TRAP_INDEPENDENCE_ODDS_LAW_OVERCONFIDENCE" in r9["warnings"]
    passed += 1

    # T10: arXiv:2607.13918 Helpful two-sided cascade PASS (b_alpha=6 > b_beta=2)
    r10 = two_sided_cascade_crossover_guard(
        p0=0.50, a_alpha=2.0, b_alpha=6.0, a_beta=8.0, b_beta=2.0,
        k_next=3, r_target=0.90, claimed_r_k=0.9424,
    )
    assert r10["pass"] and r10["verdict"] == "ALLOW_GATE"
    assert abs(r10["delta_k_nats"] - 0.7340) < 1e-3 and abs(r10["k_dagger"] - (-11.0)) < 1e-3
    passed += 1

    # T11: arXiv:2607.13918 Two-sided harmful crossover trap (lambda_bar=1.748 > 1, k_dagger=1.625)
    r11 = two_sided_cascade_crossover_guard(
        p0=0.50, a_alpha=0.4, b_alpha=0.5, a_beta=10.0, b_beta=2.87,
        k_next=3, r_target=0.95, claimed_r_k=0.8424,
    )
    assert (not r11["pass"]) and r11["verdict"] == "STOP_HARMFUL_CROSSOVER"
    assert r11["delta_k_nats"] < 0.0 and abs(r11["k_dagger"] - 1.6253) < 1e-3
    assert "TRAP_INDEPENDENCE_ODDS_LAW_OVERCONFIDENCE" in r11["warnings"]
    passed += 1

    # T12: Unified dispatcher smoke test across all 6 guards
    r12 = run_wave154_guards({
        "choked_nozzle": {
            "gamma": 1.4, "r_specific_j_kgk": 287.05, "p0_pa": 500000.0,
            "t0_k": 300.0, "pb_pa": 150000.0, "throat_diameter_m": 0.020, "cd": 0.98,
        },
        "control_valve_cv": {
            "q_m3_h": 20.0, "p1_bar_a": 8.0, "p2_bar_a": 0.5,
            "pv_bar_a": 1.014, "pc_bar_a": 220.64, "gf": 958.4 / 999.1, "fl": 0.90,
        },
        "aci318_threshold": {"bw": 350.0, "h": 600.0, "fc": 30.0, "tu": 35.0, "units": "SI"},
        "aci318_crushing_stirrups": {
            "bw": 350.0, "h": 600.0, "cover": 40.0, "ds": 12.0, "d": 530.0,
            "fc": 30.0, "fyt": 420.0, "vu": 180.0, "tu": 35.0, "units": "SI",
        },
        "cascade_ceiling": {
            "p0": 0.50, "a_alpha": 2.0, "b_alpha": 6.0, "k_gates": 3, "r_target": 0.90,
        },
        "cascade_crossover": {
            "p0": 0.50, "a_alpha": 2.0, "b_alpha": 6.0, "a_beta": 8.0, "b_beta": 2.0, "k_next": 3,
        },
    })
    assert r12["all_pass"] and len(r12["results"]) == 6
    passed += 1

    print(f"wave154_fluid_aci318_cascade_v10_141 selftests: {passed}/{total} PASS")


if __name__ == "__main__":
    _run_selftests()
