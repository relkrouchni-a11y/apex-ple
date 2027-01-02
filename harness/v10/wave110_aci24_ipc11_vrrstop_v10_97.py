"""APEX-HERMES v10.97 (Wave 110) — Deterministic Verification Guards:
1. ACI 318-19/25 §24.2.4.1 & Eurocode 2 (EN 1992-1-1:2004 §7.4.3 / Annex B)
   Concrete Long-Term Deflection, Bischoff Ie, Creep & Shrinkage Curvature.
2. ICC IPC 2021/2024 Chapter 11 (§1106.2, §1106.3, §1106.4, §1108)
   Roof Storm Drainage Pipe/Leader Sizing, Vertical Wall Area, Francis Scupper Weir & Ponding Load.
3. VRR-Stop & VRR-Guard (Wu et al., arXiv:2607.17641v1, July 20, 2026)
   Robust Stopping, Sign-Identifiability Gate & Estimation-Free Keep-Best Margin for Noisy Verify-Repair Loops.

Pure Python standard library only (math, typing). Zero external dependencies.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. ACI 318-19 / 318-25 §24.2.4.1 Long-Term Deflection & Bischoff Ie
# ---------------------------------------------------------------------------

_ACI_XI_TABLE: Dict[int, float] = {
    3: 1.0,
    6: 1.2,
    12: 1.4,
    60: 2.0,  # >= 5 years
}

_ACI_LIMIT_DENOM: Dict[str, float] = {
    "flat_roof_immediate": 180.0,
    "floor_immediate_L": 360.0,
    "attached_likely_damaged": 480.0,
    "attached_not_likely_damaged": 240.0,
}


def _aci_xi_from_months(duration_months: float) -> float:
    if duration_months >= 60.0:
        return 2.0
    if duration_months >= 12.0:
        return 1.4
    if duration_months >= 6.0:
        return 1.2
    if duration_months >= 3.0:
        return 1.0
    return max(0.0, duration_months / 3.0)


def _bischoff_ie(I_g: float, I_cr: float, M_cr: float, M_a: float) -> float:
    if M_a <= (2.0 / 3.0) * M_cr or M_a <= 0.0:
        return I_g
    ratio = ((2.0 / 3.0) * M_cr) / M_a
    denom = 1.0 - (ratio ** 2) * (1.0 - (I_cr / I_g))
    if denom <= 0.0:
        return I_g
    return min(I_g, I_cr / denom)


def verify_aci318_19_long_term_deflection(
    L_in: float,
    b_in: float,
    d_in: float,
    As_prime_in2: float,
    I_g_in4: float,
    I_cr_in4: float,
    M_cr_kip_ft: float,
    M_D_kip_ft: float,
    M_DL_kip_ft: float,
    Ec_psi: float,
    w_D_klf: float,
    w_L_klf: float,
    duration_months: float = 60.0,
    sustained_live_fraction: float = 0.0,
    limit_case: str = "attached_likely_damaged",
    claimed_rho_prime: Optional[float] = None,
    claimed_lambda_delta: Optional[float] = None,
    claimed_Ie_D_in4: Optional[float] = None,
    claimed_delta_inc_in: Optional[float] = None,
    claimed_pass_limit: Optional[bool] = None,
    tol_rel: float = 0.025,
) -> Dict[str, Any]:
    """Verify ACI 318-19/25 §24.2.4.1 Bischoff Ie, lambda_Delta=xi/(1+50*rho'), and incremental deflection."""
    errors: List[str] = []
    if L_in <= 0 or b_in <= 0 or d_in <= 0 or I_g_in4 <= 0 or I_cr_in4 <= 0 or Ec_psi <= 0:
        return {"pass": False, "errors": ["ACI24_INVALID_GEOMETRY_OR_MODULUS"]}

    xi = _aci_xi_from_months(duration_months)
    rho_prime = As_prime_in2 / (b_in * d_in)
    lambda_delta = xi / (1.0 + 50.0 * rho_prime)

    Ie_D = _bischoff_ie(I_g_in4, I_cr_in4, M_cr_kip_ft, M_D_kip_ft)
    Ie_DL = _bischoff_ie(I_g_in4, I_cr_in4, M_cr_kip_ft, M_DL_kip_ft)

    # Simple-span uniform load deflection: 5*w*L^4 / (384*Ec*Ie), w in lb/in = klf * 1000 / 12
    w_D_pli = w_D_klf * 1000.0 / 12.0
    w_DL_pli = (w_D_klf + w_L_klf) * 1000.0 / 12.0
    delta_D = (5.0 * w_D_pli * (L_in ** 4)) / (384.0 * Ec_psi * Ie_D)
    delta_DL = (5.0 * w_DL_pli * (L_in ** 4)) / (384.0 * Ec_psi * Ie_DL)
    delta_L = max(0.0, delta_DL - delta_D)

    delta_sus = delta_D + sustained_live_fraction * delta_L
    delta_L_nonsus = (1.0 - sustained_live_fraction) * delta_L
    delta_inc = lambda_delta * delta_sus + delta_L_nonsus
    delta_lt_total = delta_DL + lambda_delta * delta_sus

    denom_lim = _ACI_LIMIT_DENOM.get(limit_case, 480.0)
    limit_in = L_in / denom_lim
    pass_limit = delta_inc <= limit_in + 1e-9

    if claimed_rho_prime is not None and abs(claimed_rho_prime - rho_prime) > max(1e-5, tol_rel * max(rho_prime, 1e-6)):
        errors.append(f"ACI24_RHO_PRIME_MISMATCH: claimed rho'={claimed_rho_prime:.6f} vs exact A's/(b*d)={rho_prime:.6f}")
    if claimed_lambda_delta is not None and abs(claimed_lambda_delta - lambda_delta) > tol_rel * lambda_delta:
        errors.append(f"ACI24_LAMBDA_DELTA_MISMATCH: claimed lambda_Delta={claimed_lambda_delta:.4f} vs exact {lambda_delta:.4f}")
    if claimed_Ie_D_in4 is not None and abs(claimed_Ie_D_in4 - Ie_D) > tol_rel * Ie_D:
        errors.append(f"ACI24_BISCHOFF_IE_MISMATCH: claimed Ie_D={claimed_Ie_D_in4:.2f} vs Bischoff {Ie_D:.2f} in^4")
    if claimed_delta_inc_in is not None and abs(claimed_delta_inc_in - delta_inc) > max(0.005, tol_rel * delta_inc):
        errors.append(
            f"ACI24_DELTA_INC_MISMATCH: claimed Delta_inc={claimed_delta_inc_in:.4f} in vs exact "
            f"lambda_Delta*Delta_sus+Delta_L_nonsus={delta_inc:.4f} in (do NOT apply lambda_Delta to total D+L)"
        )
    if claimed_pass_limit is not None and bool(claimed_pass_limit) != pass_limit:
        errors.append(
            f"ACI24_LIMIT_VERDICT_MISMATCH: claimed pass={claimed_pass_limit} vs exact {pass_limit} "
            f"(Delta_inc={delta_inc:.4f} in vs L/{int(denom_lim)}={limit_in:.4f} in)"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "rho_prime": round(rho_prime, 6),
        "lambda_delta": round(lambda_delta, 4),
        "Ie_D_in4": round(Ie_D, 2),
        "Ie_DL_in4": round(Ie_DL, 2),
        "delta_D_in": round(delta_D, 4),
        "delta_L_in": round(delta_L, 4),
        "delta_inc_in": round(delta_inc, 4),
        "delta_lt_total_in": round(delta_lt_total, 4),
        "limit_in": round(limit_in, 4),
        "pass_limit": pass_limit,
    }


# ---------------------------------------------------------------------------
# 2. Eurocode 2 (EN 1992-1-1:2004 §7.4.3 / Annex B) Creep & Shrinkage
# ---------------------------------------------------------------------------

def verify_ec2_creep_shrinkage_deflection(
    f_ck_MPa: float,
    RH_pct: float,
    h0_mm: float,
    t0_days: float,
    L_mm: float,
    M_qp_kNm: float,
    M_cr_kNm: float,
    inv_r_m_LT_per_mm: float,
    inv_r_cs_LT_per_mm: float,
    k_load: float = 5.0 / 48.0,
    k_cs: float = 1.0 / 8.0,
    claimed_phi_inf: Optional[float] = None,
    claimed_Ec_eff_MPa: Optional[float] = None,
    claimed_zeta_LT: Optional[float] = None,
    claimed_a_cs_mm: Optional[float] = None,
    claimed_a_LT_mm: Optional[float] = None,
    tol_rel: float = 0.025,
) -> Dict[str, Any]:
    """Verify EN 1992-1-1:2004 Annex B creep phi(inf,t0), Ec_eff=Ecm/(1+phi), zeta_LT, and shrinkage deflection."""
    errors: List[str] = []
    if f_ck_MPa <= 0 or h0_mm <= 0 or t0_days <= 0 or L_mm <= 0 or M_qp_kNm <= 0:
        return {"pass": False, "errors": ["EC2_INVALID_INPUTS"]}

    f_cm = f_ck_MPa + 8.0
    E_cm_MPa = 22000.0 * ((f_cm / 10.0) ** 0.3)

    if f_cm <= 35.0:
        phi_RH = 1.0 + (1.0 - RH_pct / 100.0) / (0.1 * (h0_mm ** (1.0 / 3.0)))
    else:
        alpha1 = (35.0 / f_cm) ** 0.7
        alpha2 = (35.0 / f_cm) ** 0.2
        phi_RH = (1.0 + ((1.0 - RH_pct / 100.0) / (0.1 * (h0_mm ** (1.0 / 3.0)))) * alpha1) * alpha2

    beta_fcm = 16.8 / math.sqrt(f_cm)
    beta_t0 = 1.0 / (0.1 + (t0_days ** 0.20))
    phi_inf = phi_RH * beta_fcm * beta_t0
    Ec_eff_MPa = E_cm_MPa / (1.0 + phi_inf)

    # EN 1992-1-1 §7.4.3(3) Eq. (7.19): beta = 0.5 for sustained / long-term loading
    zeta_LT = max(0.0, 1.0 - 0.5 * ((M_cr_kNm / M_qp_kNm) ** 2))
    a_m_mm = k_load * (L_mm ** 2) * inv_r_m_LT_per_mm
    a_cs_mm = k_cs * (L_mm ** 2) * inv_r_cs_LT_per_mm
    a_LT_mm = a_m_mm + a_cs_mm

    if claimed_phi_inf is not None and abs(claimed_phi_inf - phi_inf) > tol_rel * phi_inf:
        errors.append(f"EC2_PHI_INF_MISMATCH: claimed phi(inf,t0)={claimed_phi_inf:.4f} vs exact {phi_inf:.4f}")
    if claimed_Ec_eff_MPa is not None and abs(claimed_Ec_eff_MPa - Ec_eff_MPa) > tol_rel * Ec_eff_MPa:
        errors.append(f"EC2_EC_EFF_MISMATCH: claimed Ec_eff={claimed_Ec_eff_MPa:.1f} MPa vs exact {Ec_eff_MPa:.1f} MPa")
    if claimed_zeta_LT is not None and abs(claimed_zeta_LT - zeta_LT) > max(0.015, tol_rel * max(zeta_LT, 0.1)):
        errors.append(f"EC2_ZETA_LT_MISMATCH: claimed zeta_LT={claimed_zeta_LT:.4f} vs exact (beta=0.5) {zeta_LT:.4f}")
    if claimed_a_cs_mm is not None and abs(claimed_a_cs_mm - a_cs_mm) > max(0.05, tol_rel * a_cs_mm):
        errors.append(
            f"EC2_SHRINKAGE_DEFL_MISMATCH: claimed a_cs={claimed_a_cs_mm:.3f} mm vs exact "
            f"(k_cs=1/8) {a_cs_mm:.3f} mm (do not substitute k_load=5/48)"
        )
    if claimed_a_LT_mm is not None and abs(claimed_a_LT_mm - a_LT_mm) > max(0.10, tol_rel * a_LT_mm):
        errors.append(f"EC2_TOTAL_LT_DEFL_MISMATCH: claimed a_LT={claimed_a_LT_mm:.3f} mm vs exact {a_LT_mm:.3f} mm")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "E_cm_MPa": round(E_cm_MPa, 2),
        "phi_inf": round(phi_inf, 4),
        "Ec_eff_MPa": round(Ec_eff_MPa, 2),
        "zeta_LT": round(zeta_LT, 4),
        "a_m_mm": round(a_m_mm, 3),
        "a_cs_mm": round(a_cs_mm, 3),
        "a_LT_mm": round(a_LT_mm, 3),
    }


# ---------------------------------------------------------------------------
# 3. ICC IPC 2021/2024 Chapter 11 Storm Drainage Pipe & Leader Sizing
# ---------------------------------------------------------------------------

# IPC 2024 Table 1106.2 — Storm Drain Pipe Sizing (GPM)
_IPC_TABLE_1106_2: Dict[str, List[Tuple[int, float]]] = {
    "vertical_drain": [(2, 34), (3, 87), (4, 180), (5, 311), (6, 538), (8, 1117), (10, 2050), (12, 3272), (15, 5543)],
    "horiz_1_16":     [(2, 15), (3, 39), (4, 81),  (5, 117), (6, 243), (8, 505),  (10, 927),  (12, 1480), (15, 2508)],
    "horiz_1_8":      [(2, 22), (3, 55), (4, 115), (5, 165), (6, 344), (8, 714),  (10, 1311), (12, 2093), (15, 3546)],
    "horiz_1_4":      [(2, 31), (3, 79), (4, 163), (5, 234), (6, 487), (8, 1010), (10, 1855), (12, 2960), (15, 5016)],
    "horiz_1_2":      [(2, 44), (3, 111),(4, 231), (5, 331), (6, 689), (8, 1429), (10, 2623), (12, 4187), (15, 7093)],
}

# IPC 2024 Table 1106.3 — Vertical Leader Sizing (GPM)
_IPC_TABLE_1106_3: List[Tuple[float, float]] = [
    (2.0, 30), (2.5, 54), (3.0, 92), (4.0, 192), (5.0, 360), (6.0, 563), (8.0, 1208),
]


def _min_ipc_pipe_size(Q_gpm: float, mode: str) -> Tuple[Optional[float], Optional[float]]:
    if mode == "vertical_leader":
        for dia, cap in _IPC_TABLE_1106_3:
            if cap >= Q_gpm - 1e-9:
                return dia, cap
        return None, None
    tbl = _IPC_TABLE_1106_2.get(mode)
    if tbl is None:
        return None, None
    for dia, cap in tbl:
        if cap >= Q_gpm - 1e-9:
            return float(dia), cap
    return None, None


def verify_ipc_ch11_storm_drain_sizing(
    roof_area_ft2: float,
    rainfall_in_per_hr: float,
    adjacent_wall_areas_ft2: Sequence[float] = (),
    piping_mode: str = "horiz_1_8",
    claimed_A_eff_ft2: Optional[float] = None,
    claimed_Q_gpm: Optional[float] = None,
    claimed_pipe_size_in: Optional[float] = None,
    tol_rel: float = 0.015,
) -> Dict[str, Any]:
    """Verify IPC 2021/2024 §1106.2.1 Eq. 11-1, §1106.4 vertical wall 50% rule, and Tables 1106.2/1106.3."""
    errors: List[str] = []
    if roof_area_ft2 <= 0 or rainfall_in_per_hr <= 0:
        return {"pass": False, "errors": ["IPC11_INVALID_AREA_OR_RAINFALL"]}

    wall_contrib = 0.5 * sum(max(0.0, float(a)) for a in adjacent_wall_areas_ft2)
    A_eff = roof_area_ft2 + wall_contrib
    Q_gpm = 0.0104 * rainfall_in_per_hr * A_eff
    min_dia, min_cap = _min_ipc_pipe_size(Q_gpm, piping_mode)

    if min_dia is None:
        return {"pass": False, "errors": [f"IPC11_UNSUPPORTED_MODE_OR_FLOW: mode={piping_mode}, Q={Q_gpm:.2f} gpm"]}

    if claimed_A_eff_ft2 is not None and abs(claimed_A_eff_ft2 - A_eff) > max(1.0, tol_rel * A_eff):
        errors.append(
            f"IPC11_WALL_AREA_MISMATCH: claimed A_eff={claimed_A_eff_ft2:.1f} ft2 vs exact "
            f"A_roof+0.5*sum(A_wall)={A_eff:.1f} ft2 (§1106.4)"
        )
    if claimed_Q_gpm is not None and abs(claimed_Q_gpm - Q_gpm) > max(0.5, tol_rel * Q_gpm):
        errors.append(f"IPC11_FLOW_GPM_MISMATCH: claimed Q={claimed_Q_gpm:.2f} gpm vs exact 0.0104*R*A_eff={Q_gpm:.2f} gpm")
    if claimed_pipe_size_in is not None:
        if claimed_pipe_size_in < min_dia - 1e-9:
            errors.append(
                f"IPC11_PIPE_UNDERSIZED: claimed {claimed_pipe_size_in:g} in < required {min_dia:g} in "
                f"for {Q_gpm:.2f} gpm in {piping_mode} (cap={min_cap:g} gpm)"
            )
        elif abs(claimed_pipe_size_in - min_dia) > 1e-9:
            errors.append(
                f"IPC11_PIPE_SIZE_NONMINIMAL: claimed {claimed_pipe_size_in:g} in vs minimum compliant {min_dia:g} in"
            )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "A_eff_ft2": round(A_eff, 2),
        "Q_gpm": round(Q_gpm, 2),
        "min_pipe_size_in": min_dia,
        "pipe_capacity_gpm": min_cap,
    }


# ---------------------------------------------------------------------------
# 4. IPC §1108 Secondary Overflow Scupper (Francis Weir) & Ponding Load
# ---------------------------------------------------------------------------

_CFS_TO_GPM = (1728.0 / 231.0) * 60.0  # 448.831168831...


def _francis_scupper_gpm(L_in: float, H_in: float) -> float:
    L_ft = L_in / 12.0
    H_ft = H_in / 12.0
    eff_L = max(0.0, L_ft - 0.2 * H_ft)
    return 3.33 * eff_L * (H_ft ** 1.5) * _CFS_TO_GPM


def _solve_francis_head_in(Q_gpm: float, L_in: float) -> float:
    lo, hi = 0.0, max(1.0, L_in * 4.0)
    while _francis_scupper_gpm(L_in, hi) < Q_gpm and hi < 120.0:
        hi *= 2.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if _francis_scupper_gpm(L_in, mid) < Q_gpm:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def verify_ipc_1108_scupper_ponding(
    roof_area_ft2: float,
    rainfall_in_per_hr: float,
    scupper_width_in: float,
    scupper_height_in: float,
    d_s_in: float,
    primary_flow_credit_gpm: float = 0.0,
    claimed_Q_gpm: Optional[float] = None,
    claimed_d_h_in: Optional[float] = None,
    claimed_rain_load_psf: Optional[float] = None,
    claimed_width_compliant: Optional[bool] = None,
    tol_rel: float = 0.03,
) -> Dict[str, Any]:
    """Verify IPC §1108.3 independent secondary overflow scupper (Francis weir), width >= pi*D_drain, and 5.2*(ds+dh)."""
    errors: List[str] = []
    if roof_area_ft2 <= 0 or rainfall_in_per_hr <= 0 or scupper_width_in <= 0:
        return {"pass": False, "errors": ["IPC1108_INVALID_INPUTS"]}

    if primary_flow_credit_gpm > 1e-9:
        errors.append(
            f"IPC1108_PRIMARY_FLOW_CREDIT_FORBIDDEN: secondary sizing credited {primary_flow_credit_gpm:.1f} gpm "
            f"from primary drains (violates IPC §1108.3 / §1101.7)"
        )

    Q_req = 0.0104 * rainfall_in_per_hr * roof_area_ft2
    eq_drain_in, _ = _min_ipc_pipe_size(Q_req, "vertical_drain")
    min_width_in = math.pi * (eq_drain_in if eq_drain_in is not None else 15.0)
    width_compliant = (scupper_width_in >= min_width_in - 1e-9) and (scupper_height_in >= 4.0 - 1e-9)

    d_h_francis = _solve_francis_head_in(Q_req, scupper_width_in)
    rain_load_psf = 5.2 * (d_s_in + d_h_francis)

    if scupper_height_in < 4.0 - 1e-9:
        errors.append(f"IPC1108_SCUPPER_HEIGHT_BELOW_4IN: height={scupper_height_in:.2f} in < 4.0 in (§1106.5)")
    if claimed_Q_gpm is not None and abs(claimed_Q_gpm - Q_req) > max(0.5, tol_rel * Q_req):
        errors.append(f"IPC1108_FLOW_MISMATCH: claimed Q={claimed_Q_gpm:.2f} gpm vs exact {Q_req:.2f} gpm")
    if claimed_d_h_in is not None and abs(claimed_d_h_in - d_h_francis) > max(0.08, tol_rel * d_h_francis):
        errors.append(
            f"IPC1108_FRANCIS_HEAD_MISMATCH: claimed d_h={claimed_d_h_in:.3f} in vs Francis weir {d_h_francis:.3f} in "
            f"(weir flow scales as H^1.5 with -0.2*H end contractions, not linear in H)"
        )
    if claimed_rain_load_psf is not None and abs(claimed_rain_load_psf - rain_load_psf) > max(0.5, tol_rel * rain_load_psf):
        errors.append(
            f"IPC1108_PONDING_LOAD_MISMATCH: claimed R={claimed_rain_load_psf:.2f} psf vs exact "
            f"5.2*(d_s+d_h)={rain_load_psf:.2f} psf"
        )
    if claimed_width_compliant is not None and bool(claimed_width_compliant) != width_compliant:
        errors.append(
            f"IPC1108_WIDTH_COMPLIANCE_MISMATCH: claimed compliant={claimed_width_compliant} vs exact {width_compliant} "
            f"(L={scupper_width_in:.2f} in vs pi*D_drain={min_width_in:.2f} in)"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "Q_req_gpm": round(Q_req, 2),
        "eq_vertical_drain_in": eq_drain_in,
        "min_scupper_width_in": round(min_width_in, 2),
        "width_compliant": width_compliant,
        "d_h_francis_in": round(d_h_francis, 3),
        "rain_load_psf": round(rain_load_psf, 2),
    }


# ---------------------------------------------------------------------------
# 5. VRR-Stop (arXiv:2607.17641v1) — Belief Filter & Sign-Identifiability Gate
# ---------------------------------------------------------------------------

def verify_vrr_stop_belief_gate(
    b_prior: float,
    S_k: int,
    M: int,
    rho_0: float,
    rho_1: float,
    alpha: float,
    beta: float,
    tau: float = 0.0,
    B_k: float = 0.02,
    J_min: float = 0.15,
    heldout_J: Optional[float] = None,
    claimed_b_k: Optional[float] = None,
    claimed_G_k: Optional[float] = None,
    claimed_action: Optional[str] = None,
    tol_abs: float = 0.015,
) -> Dict[str, Any]:
    """Verify Wu et al. (arXiv:2607.17641v1) Eqs. (5)-(8) VRR-Stop belief update, marginal gain & J_min guard."""
    errors: List[str] = []
    if M <= 0 or not (0 <= S_k <= M) or not (0.0 < b_prior < 1.0):
        return {"pass": False, "errors": ["VRR_STOP_INVALID_INPUTS"]}

    eps = 1e-15
    p1 = min(max(1.0 - rho_1, eps), 1.0 - eps)
    q1 = min(max(rho_1, eps), 1.0 - eps)
    p0 = min(max(rho_0, eps), 1.0 - eps)
    q0 = min(max(1.0 - rho_0, eps), 1.0 - eps)

    log_num = math.log(b_prior) + S_k * math.log(p1) + (M - S_k) * math.log(q1)
    log_den = math.log(1.0 - b_prior) + S_k * math.log(p0) + (M - S_k) * math.log(q0)
    m_max = max(log_num, log_den)
    num = math.exp(log_num - m_max)
    den = num + math.exp(log_den - m_max)
    b_k = num / den

    G_k = (1.0 - b_k) * alpha - b_k * beta
    b_star = max(0.0, (alpha - tau) / (alpha + beta)) if (alpha + beta) > 0.0 else 0.0
    J_est = 1.0 - rho_0 - rho_1
    J_eff = heldout_J if heldout_J is not None else J_est

    if J_eff < J_min:
        action = "FALLBACK_TO_GUARD2"
    elif (G_k - B_k) > tau:
        action = "REPAIR"
    elif (G_k + B_k) <= tau:
        action = "COMMIT"
    else:
        action = "FALLBACK_TO_GUARD2"

    if claimed_b_k is not None and abs(claimed_b_k - b_k) > tol_abs:
        errors.append(f"VRR_STOP_BELIEF_MISMATCH: claimed b_k={claimed_b_k:.4f} vs exact {b_k:.4f}")
    if claimed_G_k is not None and abs(claimed_G_k - G_k) > tol_abs:
        errors.append(f"VRR_STOP_GAIN_MISMATCH: claimed G_k={claimed_G_k:.4f} vs exact {G_k:.4f}")
    if claimed_action is not None and claimed_action.upper() != action:
        errors.append(
            f"VRR_STOP_ACTION_MISMATCH: claimed '{claimed_action}' vs safe '{action}' "
            f"(J_eff={J_eff:.3f}, J_min={J_min:.3f}, G_k={G_k:.4f}, B_k={B_k:.4f}, tau={tau:.4f})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "b_k": round(b_k, 4),
        "G_k": round(G_k, 4),
        "b_star": round(b_star, 4),
        "J_eff": round(J_eff, 4),
        "action": action,
    }


# ---------------------------------------------------------------------------
# 6. VRR-Guard (arXiv:2607.17641v1) — Keep-Best Margin & Exact/Hoeffding Bound
# ---------------------------------------------------------------------------

def _exact_vrr_guard_tail(M: int, rho_0: float, rho_1: float, delta: int) -> float:
    p_inv = [math.comb(M, i) * (rho_0 ** i) * ((1.0 - rho_0) ** (M - i)) for i in range(M + 1)]
    p_val = [math.comb(M, j) * ((1.0 - rho_1) ** j) * (rho_1 ** (M - j)) for j in range(M + 1)]
    total = 0.0
    for i in range(M + 1):
        for j in range(M + 1):
            if (i - j) >= delta:
                total += p_inv[i] * p_val[j]
    return total


def verify_vrr_guard_keep_best_margin(
    M: int,
    delta: int,
    K_max: int,
    rho_0: float,
    rho_1: float,
    S_incumbent: int,
    S_candidate: int,
    claimed_replace: Optional[bool] = None,
    claimed_hoeffding_1rd: Optional[float] = None,
    claimed_exact_1rd_tail: Optional[float] = None,
    max_allowed_1rd_tail: float = 0.05,
    tol_rel: float = 0.05,
) -> Dict[str, Any]:
    """Verify Wu et al. (arXiv:2607.17641v1) Eq. (9) keep-best margin, Lemma 1 Hoeffding bound & Appendix A.3 tail."""
    errors: List[str] = []
    if M <= 0 or K_max <= 0 or delta < 0:
        return {"pass": False, "errors": ["VRR_GUARD_INVALID_INPUTS"]}

    J = 1.0 - rho_0 - rho_1
    if J < 0.0:
        errors.append(f"VRR_GUARD_NEGATIVE_J_VIOLATION: Lemma 1 requires J=1-rho0-rho1>=0, got J={J:.4f}")
        return {"pass": False, "errors": errors, "J": round(J, 4)}

    replace = S_candidate >= (S_incumbent + delta)
    hoeff_1rd = math.exp(-((M * J + delta) ** 2) / (2.0 * M))
    hoeff_union = min(1.0, K_max * hoeff_1rd)
    exact_1rd = _exact_vrr_guard_tail(M, rho_0, rho_1, delta)

    if exact_1rd > max_allowed_1rd_tail:
        errors.append(
            f"VRR_GUARD_MARGIN_TOO_SMALL: exact 1-rd erroneous-replacement prob={exact_1rd:.4f} > "
            f"{max_allowed_1rd_tail:.4f} (increase margin delta={delta} for M={M}, J={J:.3f})"
        )
    if claimed_replace is not None and bool(claimed_replace) != replace:
        errors.append(
            f"VRR_GUARD_REPLACE_MISMATCH: claimed replace={claimed_replace} vs exact {replace} "
            f"(S_cand={S_candidate}, S_inc={S_incumbent}, delta={delta})"
        )
    if claimed_hoeffding_1rd is not None and abs(claimed_hoeffding_1rd - hoeff_1rd) > max(1e-4, tol_rel * hoeff_1rd):
        errors.append(
            f"VRR_GUARD_HOEFFDING_MISMATCH: claimed {claimed_hoeffding_1rd:.6f} vs Lemma 1 {hoeff_1rd:.6f}"
        )
    if claimed_exact_1rd_tail is not None and abs(claimed_exact_1rd_tail - exact_1rd) > max(1e-5, tol_rel * exact_1rd):
        errors.append(
            f"VRR_GUARD_EXACT_TAIL_MISMATCH: claimed {claimed_exact_1rd_tail:.6e} vs exact {exact_1rd:.6e}"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "J": round(J, 4),
        "replace": replace,
        "hoeffding_1rd": round(hoeff_1rd, 6),
        "hoeffding_union": round(hoeff_union, 6),
        "exact_1rd_tail": exact_1rd,
    }


# ---------------------------------------------------------------------------
# Repair Hint Builder (wired into serve.py)
# ---------------------------------------------------------------------------

def build_w110_aci24_ipc11_vrrstop_hint(findings: Sequence[Dict[str, Any]]) -> str:
    """Return targeted repair hints for Wave 110 concrete deflection, IPC Ch.11 storm drainage, or VRR-Stop/Guard defects."""
    text = " ".join(
        str(f.get("code", "")) + " " + str(f.get("detail", "")) + " " + str(f.get("message", ""))
        for f in (findings or [])
    ).lower()
    hints: List[str] = []
    if any(k in text for k in ("aci24", "ec2", "bischoff", "lambda_delta", "creep", "shrinkage", "deflection")):
        hints.append(
            "ACI 318-19 §24.2.4.1 / EC2: Compute Bischoff Ie separately at M_D and M_D+L; apply lambda_Delta=xi/(1+50*rho') "
            "with rho'=A's/(b*d) ONLY to sustained deflection (never total D+L); in EC2 use Ec_eff=Ecm/(1+phi), beta=0.5, k_cs=1/8."
        )
    if any(k in text for k in ("ipc11", "ipc1108", "storm", "scupper", "francis", "ponding", "drain")):
        hints.append(
            "IPC Ch.11 / §1108: Use Q=0.0104*R*(A_roof+0.5*sum(A_wall)), verify exact slope column in Table 1106.2, "
            "exclude primary flow in secondary sizing, enforce L>=pi*D_drain & H>=4 in, and use Francis weir Q~H^1.5 with -0.2*H contractions."
        )
    if any(k in text for k in ("vrr_stop", "vrr_guard", "hoeffding", "keep_best", "verify_repair")):
        hints.append(
            "VRR-Stop/Guard (arXiv:2607.17641v1): Gate VRR-Stop on held-out J=1-rho0-rho1>=J_min and sign-identifiability |G_k-tau|>B_k; "
            "fall back to keep-best margin S(p_k)>=S(c_{k-1})+delta (delta=5 at M=8) to block erroneous-replacement collapse."
        )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# 12-Test Deterministic Self-Test (6 PASS + 6 SABOTAGE CATCHES)
# ---------------------------------------------------------------------------

def run_wave110_selftest() -> Dict[str, Any]:
    """Run 12 deterministic unit tests (6 valid PASS + 6 sabotage FAIL catches)."""
    checks: Dict[str, bool] = {}

    # 1. ACI 318-19 Long-Term Deflection PASS (WebStructural 14x32 in, L=24 ft, 4#8 bot, 2#4 top -> Delta_inc=0.5133 in <= L/480=0.600 in)
    r1 = verify_aci318_19_long_term_deflection(
        L_in=288.0, b_in=14.0, d_in=29.625, As_prime_in2=0.40,
        I_g_in4=38229.33, I_cr_in4=14203.4, M_cr_kip_ft=94.45, M_D_kip_ft=105.60, M_DL_kip_ft=192.00,
        Ec_psi=3604996.5, w_D_klf=1.4667, w_L_klf=1.20, duration_months=60.0,
        limit_case="attached_likely_damaged",
        claimed_rho_prime=0.000964, claimed_lambda_delta=1.9080,
        claimed_Ie_D_in4=18290.0, claimed_delta_inc_in=0.5133, claimed_pass_limit=True,
    )
    checks["T01_aci24_long_term_defl_pass"] = r1["pass"]

    # 2. ACI 318-19 SABOTAGE (applying lambda_Delta to full D+L -> 0.8881 in FAIL + Branson Ie=31392.3 in^4)
    r2 = verify_aci318_19_long_term_deflection(
        L_in=288.0, b_in=14.0, d_in=29.625, As_prime_in2=0.40,
        I_g_in4=38229.33, I_cr_in4=14203.4, M_cr_kip_ft=94.45, M_D_kip_ft=105.60, M_DL_kip_ft=192.00,
        Ec_psi=3604996.5, w_D_klf=1.4667, w_L_klf=1.20, duration_months=60.0,
        limit_case="attached_likely_damaged",
        claimed_Ie_D_in4=31392.3, claimed_delta_inc_in=0.8881, claimed_pass_limit=False,
    )
    checks["T02_aci24_full_dl_branson_sabotage_caught"] = (
        (not r2["pass"])
        and any("ACI24_BISCHOFF_IE_MISMATCH" in e for e in r2["errors"])
        and any("ACI24_DELTA_INC_MISMATCH" in e for e in r2["errors"])
        and any("ACI24_LIMIT_VERDICT_MISMATCH" in e for e in r2["errors"])
    )

    # 3. EC2 Creep & Shrinkage PASS (C30/37, RH=80%, h0=225mm, t0=28d, L=5000mm -> phi=1.7160, Ec_eff=12090.2 MPa, a_cs=1.979mm, a_LT=10.390mm)
    r3 = verify_ec2_creep_shrinkage_deflection(
        f_ck_MPa=30.0, RH_pct=80.0, h0_mm=225.0, t0_days=28.0, L_mm=5000.0,
        M_qp_kNm=38.42, M_cr_kNm=21.995, inv_r_m_LT_per_mm=3.2295e-6, inv_r_cs_LT_per_mm=6.3337e-7,
        claimed_phi_inf=1.7160, claimed_Ec_eff_MPa=12090.19, claimed_zeta_LT=0.8361,
        claimed_a_cs_mm=1.979, claimed_a_LT_mm=10.390,
    )
    checks["T03_ec2_creep_shrinkage_pass"] = r3["pass"]

    # 4. EC2 SABOTAGE (forgetting 1/(1+phi) using Ecm=32836.6 MPa & using k_load=0.104 for shrinkage -> 1.646 mm)
    r4 = verify_ec2_creep_shrinkage_deflection(
        f_ck_MPa=30.0, RH_pct=80.0, h0_mm=225.0, t0_days=28.0, L_mm=5000.0,
        M_qp_kNm=38.42, M_cr_kNm=21.995, inv_r_m_LT_per_mm=3.2295e-6, inv_r_cs_LT_per_mm=6.3337e-7,
        claimed_Ec_eff_MPa=32836.57, claimed_a_cs_mm=1.646,
    )
    checks["T04_ec2_modulus_kcs_sabotage_caught"] = (
        (not r4["pass"])
        and any("EC2_EC_EFF_MISMATCH" in e for e in r4["errors"])
        and any("EC2_SHRINKAGE_DEFL_MISMATCH" in e for e in r4["errors"])
    )

    # 5. IPC Ch.11 Storm Drain PASS (Bay 1: 3000 ft2 + 0.5*2000 ft2 wall = 4000 ft2 at 4 in/hr -> 166.40 gpm -> 5 in @ 1/4 in/ft)
    r5 = verify_ipc_ch11_storm_drain_sizing(
        roof_area_ft2=3000.0, rainfall_in_per_hr=4.0, adjacent_wall_areas_ft2=[2000.0],
        piping_mode="horiz_1_4", claimed_A_eff_ft2=4000.0, claimed_Q_gpm=166.40, claimed_pipe_size_in=5.0,
    )
    checks["T05_ipc11_storm_drain_pass"] = r5["pass"]

    # 6. IPC Ch.11 SABOTAGE (omitting 50% wall area -> 124.80 gpm & undersizing branch to 4 in @ 1/4 in/ft)
    r6 = verify_ipc_ch11_storm_drain_sizing(
        roof_area_ft2=3000.0, rainfall_in_per_hr=4.0, adjacent_wall_areas_ft2=[2000.0],
        piping_mode="horiz_1_4", claimed_A_eff_ft2=3000.0, claimed_Q_gpm=124.80, claimed_pipe_size_in=4.0,
    )
    checks["T06_ipc11_wall_omit_sabotage_caught"] = (
        (not r6["pass"])
        and any("IPC11_WALL_AREA_MISMATCH" in e for e in r6["errors"])
        and any("IPC11_PIPE_UNDERSIZED" in e for e in r6["errors"])
    )

    # 7. IPC §1108 Scupper & Ponding PASS (6000 ft2 @ 4 in/hr -> 249.60 gpm, L=16 in >= 15.71 in, d_h=3.084 in, R=26.44 psf)
    r7 = verify_ipc_1108_scupper_ponding(
        roof_area_ft2=6000.0, rainfall_in_per_hr=4.0, scupper_width_in=16.0, scupper_height_in=6.0, d_s_in=2.0,
        primary_flow_credit_gpm=0.0, claimed_Q_gpm=249.60, claimed_d_h_in=3.084,
        claimed_rain_load_psf=26.44, claimed_width_compliant=True,
    )
    checks["T07_ipc1108_scupper_ponding_pass"] = r7["pass"]

    # 8. IPC §1108 SABOTAGE (linear-in-H head 6.933 in on L=12 in + claiming width compliant + crediting primary flow)
    r8 = verify_ipc_1108_scupper_ponding(
        roof_area_ft2=6000.0, rainfall_in_per_hr=4.0, scupper_width_in=12.0, scupper_height_in=6.0, d_s_in=2.0,
        primary_flow_credit_gpm=100.0, claimed_d_h_in=6.933, claimed_rain_load_psf=46.45, claimed_width_compliant=True,
    )
    checks["T08_ipc1108_linear_head_sabotage_caught"] = (
        (not r8["pass"])
        and any("IPC1108_PRIMARY_FLOW_CREDIT_FORBIDDEN" in e for e in r8["errors"])
        and any("IPC1108_FRANCIS_HEAD_MISMATCH" in e for e in r8["errors"])
        and any("IPC1108_WIDTH_COMPLIANCE_MISMATCH" in e for e in r8["errors"])
    )

    # 9. VRR-Stop PASS (Qwen-3B PM-stress, S_0=6/8 -> b_0=0.9602, G_0=-0.7420 -> COMMIT)
    r9 = verify_vrr_stop_belief_gate(
        b_prior=0.700, S_k=6, M=8, rho_0=0.364, rho_1=0.177, alpha=0.320, beta=0.786,
        tau=0.0, B_k=0.02, J_min=0.15, claimed_b_k=0.9602, claimed_G_k=-0.7420, claimed_action="COMMIT",
    )
    checks["T09_vrr_stop_commit_pass"] = r9["pass"]

    # 10. VRR-Stop SABOTAGE (Llama-3 low-J=0.033 calibration collapse claiming REPAIR instead of FALLBACK_TO_GUARD2)
    r10 = verify_vrr_stop_belief_gate(
        b_prior=0.803, S_k=2, M=8, rho_0=0.358, rho_1=0.077, alpha=0.051, beta=0.949,
        tau=0.0, B_k=0.02, J_min=0.15, heldout_J=0.033, claimed_action="REPAIR",
    )
    checks["T10_vrr_stop_lowj_collapse_sabotage_caught"] = (
        (not r10["pass"]) and any("VRR_STOP_ACTION_MISMATCH" in e for e in r10["errors"])
    )

    # 11. VRR-Guard PASS (Qwen-3B PM-stress, M=8, delta=5, K_max=5 -> Hoeffding=9.09e-3, Exact=5.59e-6)
    r11 = verify_vrr_guard_keep_best_margin(
        M=8, delta=5, K_max=5, rho_0=0.364, rho_1=0.177, S_incumbent=6, S_candidate=7,
        claimed_replace=False, claimed_hoeffding_1rd=0.00909, claimed_exact_1rd_tail=5.59e-6,
    )
    checks["T11_vrr_guard_margin_pass"] = r11["pass"]

    # 12. VRR-Guard SABOTAGE (Llama-3 J=0.033 with margin-free delta=0 -> P_err=0.5474 > 0.05 + replacing incumbent)
    r12 = verify_vrr_guard_keep_best_margin(
        M=8, delta=0, K_max=5, rho_0=0.358, rho_1=0.609, S_incumbent=6, S_candidate=6,
        claimed_replace=True, max_allowed_1rd_tail=0.05,
    )
    checks["T12_vrr_guard_zero_margin_sabotage_caught"] = (
        (not r12["pass"]) and any("VRR_GUARD_MARGIN_TOO_SMALL" in e for e in r12["errors"])
    )

    passed = sum(1 for v in checks.values() if v)
    return {
        "wave": "Wave110_v10.97",
        "pass": passed == len(checks),
        "passed": passed,
        "total": len(checks),
        "checks": checks,
    }


if __name__ == "__main__":
    import json
    res = run_wave110_selftest()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["pass"] else 1)
