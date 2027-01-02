"""
APEX-HERMES v10.148 (Wave 161) Deterministic Verification Guards.

Pure Python 3 stdlib deterministic guards across three non-Kaggle axes:
1. Rotating Shafts & Critical Speed (Shigley Ch. 7 / Engineering ToolBox):
   - Solid/hollow circular shaft combined bending-torsion stress (von Mises, Tresca,
     static safety factors), catching solid-for-hollow (-19.75%), dropped factor 3 in
     von Mises (-20.47%), and 32*T-for-16*T (2x shear) traps.
   - Rayleigh upper bound vs Dunkerley lower bound critical speed (rad/s & rpm),
     catching mm-to-m omission (31.62x), rad/s-vs-rpm confusion (9.55x), and bound reversal.
2. Open-Channel Hydraulics & Urban Hydrology (FHWA HEC-22 / USBR / Chow):
   - Manning's equation for trapezoidal and partially filled circular channels + Froude
     number + Rational Method, catching k_u=1.486 in SI (+48.6%), R_h-for-D_h in Froude,
     and degrees-for-radians in (theta - sin(theta)).
   - Horizontal rectangular hydraulic jump (Belanger sequent depth, head loss, power
     dissipated, specific-force conservation), catching E_1=E_2 alternate-depth trap (+73.85%)
     and missing factor 8 in sqrt(1 + 8*Fr_1^2) (-69.77%).
3. Consensus Without Verification: Multi-Agent Debate Gating (Zhang et al., Dec 2026,
   AAAI 2027, arXiv:2612.20577):
   - Exact DCM one-round expected belief drift (Theorem 1 Eq. 1) & Remark 1 gating rule,
     catching sycophantic false-consensus collapse and over-skeptical evidence-loss traps.
   - Controlled 3C1W/2C2W/1C3W social-vs-verification decomposition & conservation check.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

G_STD: float = 9.80665
RAD_S_TO_RPM: float = 30.0 / math.pi


def _rel_err(claimed: float, expected: float) -> float:
    denom = max(abs(expected), 1e-12)
    return abs(claimed - expected) / denom


# ---------------------------------------------------------------------------
# Guard 1: Solid / Hollow Rotating Shaft Combined Bending & Torsion
# ---------------------------------------------------------------------------

def verify_hollow_shaft_combined_stress(
    d_o_mm: float,
    moment_knm: float,
    torque_knm: float,
    sy_mpa: float,
    *,
    d_i_mm: float = 0.0,
    claimed_sigma_mpa: Optional[float] = None,
    claimed_tau_mpa: Optional[float] = None,
    claimed_sigma_vm_mpa: Optional[float] = None,
    claimed_tau_max_mpa: Optional[float] = None,
    claimed_n_vm: Optional[float] = None,
    claimed_n_tresca: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify solid or hollow circular shaft outer-surface bending & torsional stresses,
    von Mises & Tresca equivalents, and static yield safety factors.
    """
    issues: List[str] = []
    if d_o_mm <= 0.0 or d_i_mm < 0.0 or d_i_mm >= d_o_mm or sy_mpa <= 0.0:
        return {
            "guard": "hollow_shaft_combined_stress",
            "passed": False,
            "issues": ["Require d_o > d_i >= 0 and S_y > 0."],
        }

    d_o_m = d_o_mm / 1000.0
    k = d_i_mm / d_o_mm
    k4_fac = 1.0 - (k ** 4)
    M_nm = abs(moment_knm) * 1e3
    T_nm = abs(torque_knm) * 1e3

    sigma_mpa = (32.0 * M_nm) / (math.pi * (d_o_m ** 3) * k4_fac) / 1e6
    tau_mpa = (16.0 * T_nm) / (math.pi * (d_o_m ** 3) * k4_fac) / 1e6
    sigma_vm_mpa = math.sqrt(sigma_mpa ** 2 + 3.0 * (tau_mpa ** 2))
    tau_max_mpa = math.sqrt((0.5 * sigma_mpa) ** 2 + (tau_mpa ** 2))
    n_vm = sy_mpa / sigma_vm_mpa if sigma_vm_mpa > 0.0 else float("inf")
    n_tresca = (0.5 * sy_mpa) / tau_max_mpa if tau_max_mpa > 0.0 else float("inf")

    # Trap references
    sigma_solid_trap = sigma_mpa * k4_fac
    tau_32t_trap = 2.0 * tau_mpa
    sigma_vm_no3_trap = math.hypot(sigma_mpa, tau_mpa)
    sigma_vm_solid_trap = sigma_vm_mpa * k4_fac

    if claimed_sigma_mpa is not None and _rel_err(claimed_sigma_mpa, sigma_mpa) > rel_tol:
        extra = ""
        if k > 0.0 and _rel_err(claimed_sigma_mpa, sigma_solid_trap) <= 0.015:
            extra = " (detected solid-shaft formula used without (1 - k^4) hollow factor)"
        issues.append(f"Bending stress sigma mismatch: claimed {claimed_sigma_mpa:.4f} vs exact {sigma_mpa:.4f} MPa{extra}.")

    if claimed_tau_mpa is not None and _rel_err(claimed_tau_mpa, tau_mpa) > rel_tol:
        extra = ""
        if _rel_err(claimed_tau_mpa, tau_32t_trap) <= 0.015:
            extra = " (detected 32*T used instead of 16*T; 2x shear error)"
        issues.append(f"Torsional shear tau mismatch: claimed {claimed_tau_mpa:.4f} vs exact {tau_mpa:.4f} MPa{extra}.")

    if claimed_sigma_vm_mpa is not None and _rel_err(claimed_sigma_vm_mpa, sigma_vm_mpa) > rel_tol:
        extra = ""
        if _rel_err(claimed_sigma_vm_mpa, sigma_vm_no3_trap) <= 0.015:
            extra = " (detected missing factor 3 in von Mises sqrt(sigma^2 + 3*tau^2))"
        elif k > 0.0 and _rel_err(claimed_sigma_vm_mpa, sigma_vm_solid_trap) <= 0.015:
            extra = " (detected missing (1 - k^4) hollow factor)"
        issues.append(
            f"von Mises stress mismatch: claimed {claimed_sigma_vm_mpa:.4f} vs exact {sigma_vm_mpa:.4f} MPa{extra}."
        )

    if claimed_tau_max_mpa is not None and _rel_err(claimed_tau_max_mpa, tau_max_mpa) > rel_tol:
        issues.append(f"Tresca tau_max mismatch: claimed {claimed_tau_max_mpa:.4f} vs exact {tau_max_mpa:.4f} MPa.")

    if claimed_n_vm is not None and _rel_err(claimed_n_vm, n_vm) > rel_tol:
        issues.append(f"von Mises safety factor n_vm mismatch: claimed {claimed_n_vm:.4f} vs exact {n_vm:.4f}.")

    if claimed_n_tresca is not None and _rel_err(claimed_n_tresca, n_tresca) > rel_tol:
        issues.append(f"Tresca safety factor n_tresca mismatch: claimed {claimed_n_tresca:.4f} vs exact {n_tresca:.4f}.")

    return {
        "guard": "hollow_shaft_combined_stress",
        "passed": len(issues) == 0,
        "k_ratio": round(k, 6),
        "sigma_mpa": round(sigma_mpa, 6),
        "tau_mpa": round(tau_mpa, 6),
        "sigma_vm_mpa": round(sigma_vm_mpa, 6),
        "tau_max_mpa": round(tau_max_mpa, 6),
        "n_vm": round(n_vm, 6),
        "n_tresca": round(n_tresca, 6),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Guard 2: Rotating Shaft Critical Speed (Rayleigh Upper vs Dunkerley Lower)
# ---------------------------------------------------------------------------

def verify_shaft_critical_speed_bounds(
    masses_kg: Sequence[float],
    combined_deflections_mm: Sequence[float],
    self_deflections_mm: Sequence[float],
    *,
    g: float = G_STD,
    claimed_omega_r_rad_s: Optional[float] = None,
    claimed_n_r_rpm: Optional[float] = None,
    claimed_omega_d_rad_s: Optional[float] = None,
    claimed_n_d_rpm: Optional[float] = None,
    claimed_omega_1_rad_s: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify Rayleigh upper bound omega_R and Dunkerley lower bound omega_D for a
    multi-mass rotating shaft, enforcing omega_D <= omega_1 <= omega_R.
    """
    issues: List[str] = []
    n = len(masses_kg)
    if n == 0 or len(combined_deflections_mm) != n or len(self_deflections_mm) != n:
        return {
            "guard": "shaft_critical_speed_bounds",
            "passed": False,
            "issues": ["masses_kg, combined_deflections_mm, and self_deflections_mm must be non-empty of equal length."],
        }
    if any(m <= 0.0 for m in masses_kg) or any(y <= 0.0 for y in combined_deflections_mm) or any(y <= 0.0 for y in self_deflections_mm):
        return {
            "guard": "shaft_critical_speed_bounds",
            "passed": False,
            "issues": ["All masses and static deflections must be strictly positive."],
        }

    y_m = [y / 1000.0 for y in combined_deflections_mm]
    yii_m = [y / 1000.0 for y in self_deflections_mm]

    num_r = sum(m * y for m, y in zip(masses_kg, y_m))
    den_r = sum(m * (y ** 2) for m, y in zip(masses_kg, y_m))
    omega_r = math.sqrt(g * num_r / den_r)
    n_r = omega_r * RAD_S_TO_RPM

    omega_d = math.sqrt(g / sum(yii_m))
    n_d = omega_d * RAD_S_TO_RPM

    if omega_d > omega_r * (1.0 + 1e-6):
        issues.append(f"Inconsistent deflection inputs: Dunkerley omega_D={omega_d:.2f} > Rayleigh omega_R={omega_r:.2f}.")

    omega_r_mm_trap = omega_r / math.sqrt(1000.0)
    omega_d_mm_trap = omega_d / math.sqrt(1000.0)

    if claimed_omega_r_rad_s is not None and _rel_err(claimed_omega_r_rad_s, omega_r) > rel_tol:
        extra = ""
        if _rel_err(claimed_omega_r_rad_s, omega_r_mm_trap) <= 0.02:
            extra = " (detected missing mm -> m conversion; 31.62x error)"
        elif _rel_err(claimed_omega_r_rad_s, n_r) <= 0.02:
            extra = " (detected rpm value reported as rad/s; 9.55x error)"
        issues.append(f"Rayleigh omega_R mismatch: claimed {claimed_omega_r_rad_s:.4f} vs exact {omega_r:.4f} rad/s{extra}.")

    if claimed_n_r_rpm is not None and _rel_err(claimed_n_r_rpm, n_r) > rel_tol:
        extra = ""
        if _rel_err(claimed_n_r_rpm, omega_r) <= 0.02:
            extra = " (detected rad/s reported as rpm; missing 30/pi factor)"
        issues.append(f"Rayleigh N_R mismatch: claimed {claimed_n_r_rpm:.2f} vs exact {n_r:.2f} rpm{extra}.")

    if claimed_omega_d_rad_s is not None and _rel_err(claimed_omega_d_rad_s, omega_d) > rel_tol:
        extra = ""
        if _rel_err(claimed_omega_d_rad_s, omega_d_mm_trap) <= 0.02:
            extra = " (detected missing mm -> m conversion; 31.62x error)"
        issues.append(f"Dunkerley omega_D mismatch: claimed {claimed_omega_d_rad_s:.4f} vs exact {omega_d:.4f} rad/s{extra}.")

    if claimed_n_d_rpm is not None and _rel_err(claimed_n_d_rpm, n_d) > rel_tol:
        issues.append(f"Dunkerley N_D mismatch: claimed {claimed_n_d_rpm:.2f} vs exact {n_d:.2f} rpm.")

    if claimed_omega_1_rad_s is not None:
        if claimed_omega_1_rad_s < omega_d * (1.0 - 1e-4) or claimed_omega_1_rad_s > omega_r * (1.0 + 1e-4):
            issues.append(
                f"Critical speed bound violation: claimed omega_1={claimed_omega_1_rad_s:.2f} rad/s "
                f"outside [omega_D={omega_d:.2f}, omega_R={omega_r:.2f}]."
            )

    return {
        "guard": "shaft_critical_speed_bounds",
        "passed": len(issues) == 0,
        "omega_r_rad_s": round(omega_r, 6),
        "n_r_rpm": round(n_r, 4),
        "omega_d_rad_s": round(omega_d, 6),
        "n_d_rpm": round(n_d, 4),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Guard 3: Open-Channel Manning's Equation (Trapezoidal / Circular) & Froude
# ---------------------------------------------------------------------------

def verify_manning_open_channel(
    shape: str,
    depth_y: float,
    manning_n: float,
    slope_s: float,
    *,
    bottom_width_b: Optional[float] = None,
    side_slope_z: float = 0.0,
    diameter_d: Optional[float] = None,
    units: str = "SI",
    g: float = G_STD,
    claimed_area: Optional[float] = None,
    claimed_q: Optional[float] = None,
    claimed_froude: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify Manning's open-channel flow Q = (k_u/n) * A * R_h^(2/3) * S^(1/2) and Froude
    number Fr = V / sqrt(g * D_h) for trapezoidal or partially filled circular sections.
    """
    issues: List[str] = []
    if depth_y <= 0.0 or manning_n <= 0.0 or slope_s <= 0.0:
        return {
            "guard": "manning_open_channel",
            "passed": False,
            "issues": ["Require depth y > 0, Manning n > 0, and slope S > 0."],
        }

    u = units.upper()
    if u not in ("SI", "US"):
        return {
            "guard": "manning_open_channel",
            "passed": False,
            "issues": [f"Unsupported units '{units}'; expected 'SI' or 'US'."],
        }
    k_u = 1.0 if u == "SI" else 1.4859185775
    g_eff = g if u == "SI" else 32.17405

    sh = shape.strip().lower()
    theta_rad: Optional[float] = None
    area_deg_trap: Optional[float] = None

    if sh == "trapezoidal":
        if bottom_width_b is None or bottom_width_b < 0.0 or side_slope_z < 0.0:
            return {
                "guard": "manning_open_channel",
                "passed": False,
                "issues": ["Trapezoidal channel requires bottom_width_b >= 0 and side_slope_z >= 0."],
            }
        A = (bottom_width_b + side_slope_z * depth_y) * depth_y
        P = bottom_width_b + 2.0 * depth_y * math.sqrt(1.0 + side_slope_z ** 2)
        T = bottom_width_b + 2.0 * side_slope_z * depth_y
    elif sh == "circular":
        if diameter_d is None or diameter_d <= 0.0 or depth_y >= diameter_d:
            return {
                "guard": "manning_open_channel",
                "passed": False,
                "issues": ["Partially filled circular pipe requires 0 < depth_y < diameter_d."],
            }
        arg = max(-1.0, min(1.0, 1.0 - 2.0 * depth_y / diameter_d))
        theta_rad = 2.0 * math.acos(arg)
        A = ((diameter_d ** 2) / 8.0) * (theta_rad - math.sin(theta_rad))
        P = 0.5 * diameter_d * theta_rad
        T = diameter_d * math.sin(0.5 * theta_rad)
        theta_deg = math.degrees(theta_rad)
        area_deg_trap = ((diameter_d ** 2) / 8.0) * (theta_deg - math.sin(theta_rad))
    else:
        return {
            "guard": "manning_open_channel",
            "passed": False,
            "issues": [f"Unsupported channel shape '{shape}'; expected 'trapezoidal' or 'circular'."],
        }

    R_h = A / P
    D_h = A / T
    V = (k_u / manning_n) * (R_h ** (2.0 / 3.0)) * math.sqrt(slope_s)
    Q = A * V
    Fr = V / math.sqrt(g_eff * D_h)
    regime = "subcritical" if Fr < 1.0 else ("critical" if abs(Fr - 1.0) < 1e-3 else "supercritical")

    Q_ku_trap = Q * 1.486 if u == "SI" else Q / 1.486
    Fr_rh_trap = V / math.sqrt(g_eff * R_h)

    if claimed_area is not None and _rel_err(claimed_area, A) > rel_tol:
        extra = ""
        if area_deg_trap is not None and _rel_err(claimed_area, area_deg_trap) <= 0.03:
            extra = " (detected degrees used instead of radians in theta - sin(theta))"
        issues.append(f"Flow area A mismatch: claimed {claimed_area:.4f} vs exact {A:.4f}{extra}.")

    if claimed_q is not None and _rel_err(claimed_q, Q) > rel_tol:
        extra = ""
        if u == "SI" and _rel_err(claimed_q, Q_ku_trap) <= 0.02:
            extra = " (detected US k_u=1.486 applied to SI meters; +48.6% error)"
        issues.append(f"Manning discharge Q mismatch: claimed {claimed_q:.4f} vs exact {Q:.4f}{extra}.")

    if claimed_froude is not None and _rel_err(claimed_froude, Fr) > rel_tol:
        extra = ""
        if _rel_err(claimed_froude, Fr_rh_trap) <= 0.015:
            extra = " (detected hydraulic radius R_h used instead of hydraulic depth D_h = A/T)"
        issues.append(f"Froude number Fr mismatch: claimed {claimed_froude:.4f} vs exact {Fr:.4f}{extra}.")

    return {
        "guard": "manning_open_channel",
        "passed": len(issues) == 0,
        "shape": sh,
        "theta_rad": round(theta_rad, 6) if theta_rad is not None else None,
        "area": round(A, 6),
        "wetted_perimeter": round(P, 6),
        "R_h": round(R_h, 6),
        "D_h": round(D_h, 6),
        "velocity": round(V, 6),
        "Q": round(Q, 6),
        "froude": round(Fr, 6),
        "regime": regime,
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Guard 4: Horizontal Rectangular Hydraulic Jump (Belanger Momentum)
# ---------------------------------------------------------------------------

def verify_hydraulic_jump_belanger(
    width_b_m: float,
    discharge_q_m3s: float,
    y1_m: float,
    *,
    g: float = G_STD,
    rho_kg_m3: float = 1000.0,
    claimed_fr1: Optional[float] = None,
    claimed_y2_m: Optional[float] = None,
    claimed_de_m: Optional[float] = None,
    claimed_p_loss_kw: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify horizontal rectangular hydraulic jump via Belanger momentum equation,
    energy head loss dE = (y2 - y1)^3 / (4*y1*y2), and power dissipation.
    """
    issues: List[str] = []
    if width_b_m <= 0.0 or discharge_q_m3s <= 0.0 or y1_m <= 0.0:
        return {
            "guard": "hydraulic_jump_belanger",
            "passed": False,
            "issues": ["Require width b > 0, discharge Q > 0, and upstream depth y1 > 0."],
        }

    q_unit = discharge_q_m3s / width_b_m
    v1 = q_unit / y1_m
    fr1 = v1 / math.sqrt(g * y1_m)
    if fr1 <= 1.0:
        return {
            "guard": "hydraulic_jump_belanger",
            "passed": False,
            "fr1": round(fr1, 6),
            "issues": [f"Hydraulic jump impossible: upstream flow is not supercritical (Fr_1={fr1:.4f} <= 1.0)."],
        }

    y2 = 0.5 * y1_m * (math.sqrt(1.0 + 8.0 * (fr1 ** 2)) - 1.0)
    v2 = q_unit / y2
    fr2 = v2 / math.sqrt(g * y2)
    e1 = y1_m + (v1 ** 2) / (2.0 * g)
    de = ((y2 - y1_m) ** 3) / (4.0 * y1_m * y2)
    p_loss_kw = (rho_kg_m3 * g * discharge_q_m3s * de) / 1000.0

    # Trap references: (1) missing factor 8 in sqrt(1 + 8*Fr1^2); (2) E1 = E2 alternate depth
    y2_no8_trap = 0.5 * y1_m * (math.sqrt(1.0 + (fr1 ** 2)) - 1.0)
    # Solve subcritical alternate depth where y + q^2/(2*g*y^2) = E1 via bisection
    yc = (q_unit ** 2 / g) ** (1.0 / 3.0)
    lo, hi = yc, e1
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if mid + (q_unit ** 2) / (2.0 * g * mid * mid) < e1:
            lo = mid
        else:
            hi = mid
    y_alt_trap = 0.5 * (lo + hi)

    if claimed_fr1 is not None and _rel_err(claimed_fr1, fr1) > rel_tol:
        issues.append(f"Upstream Froude Fr_1 mismatch: claimed {claimed_fr1:.4f} vs exact {fr1:.4f}.")

    if claimed_y2_m is not None and _rel_err(claimed_y2_m, y2) > rel_tol:
        extra = ""
        if _rel_err(claimed_y2_m, y_alt_trap) <= 0.02:
            extra = " (detected E_1=E_2 specific-energy alternate-depth trap; violates momentum & 2nd Law)"
        elif _rel_err(claimed_y2_m, y2_no8_trap) <= 0.02:
            extra = " (detected missing factor 8 in sqrt(1 + 8*Fr_1^2))"
        issues.append(f"Sequent depth y_2 mismatch: claimed {claimed_y2_m:.4f} m vs exact {y2:.4f} m{extra}.")

    if claimed_de_m is not None and _rel_err(claimed_de_m, de) > rel_tol:
        issues.append(f"Jump head loss dE mismatch: claimed {claimed_de_m:.4f} m vs exact {de:.4f} m.")

    if claimed_p_loss_kw is not None and _rel_err(claimed_p_loss_kw, p_loss_kw) > rel_tol:
        issues.append(f"Dissipated power P_loss mismatch: claimed {claimed_p_loss_kw:.2f} kW vs exact {p_loss_kw:.2f} kW.")

    return {
        "guard": "hydraulic_jump_belanger",
        "passed": len(issues) == 0,
        "v1_m_s": round(v1, 6),
        "fr1": round(fr1, 6),
        "y2_m": round(y2, 6),
        "v2_m_s": round(v2, 6),
        "fr2": round(fr2, 6),
        "de_m": round(de, 6),
        "p_loss_kw": round(p_loss_kw, 4),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Guard 5 & 6: Zhang et al. (Dec 2026, arXiv:2612.20577) Multi-Agent Debate Gating
# ---------------------------------------------------------------------------

def gate_multi_agent_debate_drift(
    p_self: float,
    p_peers_mean: float,
    r_recover: float,
    h_loss: float,
    *,
    s_evidence: float = 10.0,
    w_update: float = 1.0,
    degree_d: int = 4,
) -> Dict[str, Any]:
    """
    Exact one-round DCM expected belief drift (Theorem 1 Eq. 1) and Remark 1
    necessary & sufficient debate-gating condition from arXiv:2612.20577:
      r * (1 - p_peers) - h * p_peers > p_self - p_peers
    """
    if not (0.0 <= p_self <= 1.0 and 0.0 <= p_peers_mean <= 1.0 and 0.0 <= r_recover <= 1.0 and 0.0 <= h_loss <= 1.0):
        return {
            "guard": "multi_agent_debate_drift",
            "passed": False,
            "issues": ["Probabilities p_self, p_peers_mean, r_recover, and h_loss must lie in [0, 1]."],
        }
    if s_evidence <= 0.0 or w_update <= 0.0 or degree_d <= 0:
        return {
            "guard": "multi_agent_debate_drift",
            "passed": False,
            "issues": ["Require s_evidence > 0, w_update > 0, and degree_d > 0."],
        }

    gain = (w_update * degree_d) / (s_evidence + w_update * degree_d)
    social_agg = p_peers_mean - p_self
    corr_inflow = r_recover * (1.0 - p_peers_mean)
    evid_loss = h_loss * p_peers_mean

    lhs = corr_inflow - evid_loss
    rhs = p_self - p_peers_mean
    margin = lhs - rhs
    expected_dp = gain * (social_agg + corr_inflow - evid_loss)
    expected_p_next = p_self + expected_dp
    allow_debate = margin > 0.0

    issues: List[str] = []
    if not allow_debate:
        if social_agg < 0.0 and r_recover > h_loss:
            cause = "sycophantic false-consensus collapse (adverse peer majority swamps weak verification)"
        elif social_agg > 0.0 and evid_loss > corr_inflow:
            cause = "over-skeptical evidence-loss trap (high h destroys correct peers)"
        else:
            cause = "non-positive truth-directed belief drift"
        issues.append(
            f"Debate BLOCKED ({cause}): E[dp]={expected_dp:+.6f}, Remark 1 margin={margin:+.6f} <= 0."
        )

    return {
        "guard": "multi_agent_debate_drift",
        "passed": allow_debate,
        "allow_debate": allow_debate,
        "gain": round(gain, 6),
        "social_agg": round(social_agg, 6),
        "correction_inflow": round(corr_inflow, 6),
        "evidence_loss": round(evid_loss, 6),
        "remark1_margin": round(margin, 6),
        "expected_dp": round(expected_dp, 6),
        "expected_p_next": round(expected_p_next, 6),
        "issues": issues,
    }


def verify_debate_social_ver_conservation(
    acc_3c1w: float,
    acc_2c2w: float,
    acc_1c3w: float,
    *,
    max_conservation_dev: float = 0.03,
    require_ver_gt_social: bool = False,
) -> Dict[str, Any]:
    """
    Controlled binary calibration & conservation check (arXiv:2612.20577 Table 2):
      S = (Acc(3C1W) - Acc(1C3W)) / 2
      V = (Acc(3C1W) + Acc(1C3W)) / 2 - 0.5
      Predicted Acc(2C2W) = 0.5 + V
    """
    if not (0.0 <= acc_3c1w <= 1.0 and 0.0 <= acc_2c2w <= 1.0 and 0.0 <= acc_1c3w <= 1.0):
        return {
            "guard": "debate_social_ver_conservation",
            "passed": False,
            "issues": ["Accuracies acc_3c1w, acc_2c2w, acc_1c3w must be fractions in [0, 1]."],
        }

    social_s = 0.5 * (acc_3c1w - acc_1c3w)
    ver_v = 0.5 * (acc_3c1w + acc_1c3w) - 0.5
    pred_2c2w = 0.5 + ver_v
    deviation = acc_2c2w - pred_2c2w

    issues: List[str] = []
    if abs(deviation) > max_conservation_dev:
        issues.append(
            f"Conservation check failed: |Acc(2C2W) - (0.5 + V)| = {abs(deviation):.4f} > {max_conservation_dev:.4f}."
        )
    if require_ver_gt_social and ver_v <= social_s:
        issues.append(
            f"Social conformity dominates verification (V={ver_v:.4f} <= S={social_s:.4f}); prefer majority voting over debate."
        )

    return {
        "guard": "debate_social_ver_conservation",
        "passed": len(issues) == 0,
        "social_S": round(social_s, 6),
        "verification_V": round(ver_v, 6),
        "predicted_2c2w": round(pred_2c2w, 6),
        "deviation": round(deviation, 6),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Unified Wave 161 Dispatcher
# ---------------------------------------------------------------------------

def run_wave161_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch any subset of Wave 161 guards declared in `payload`."""
    results: Dict[str, Any] = {}
    if "hollow_shaft" in payload:
        results["hollow_shaft"] = verify_hollow_shaft_combined_stress(**payload["hollow_shaft"])
    if "critical_speed" in payload:
        results["critical_speed"] = verify_shaft_critical_speed_bounds(**payload["critical_speed"])
    if "manning" in payload:
        results["manning"] = verify_manning_open_channel(**payload["manning"])
    if "hydraulic_jump" in payload:
        results["hydraulic_jump"] = verify_hydraulic_jump_belanger(**payload["hydraulic_jump"])
    if "debate_drift" in payload:
        results["debate_drift"] = gate_multi_agent_debate_drift(**payload["debate_drift"])
    if "debate_conservation" in payload:
        results["debate_conservation"] = verify_debate_social_ver_conservation(**payload["debate_conservation"])

    all_passed = all(r.get("passed", False) for r in results.values()) if results else True
    return {
        "wave": "161",
        "version": "v10.148",
        "all_passed": all_passed,
        "guards_run": list(results.keys()),
        "results": results,
    }


# ---------------------------------------------------------------------------
# 12 Deterministic Unit Selftests
# ---------------------------------------------------------------------------

def run_selftests() -> Tuple[int, int]:
    tests: List[Tuple[str, bool]] = []

    # T1: Hollow shaft BM1 PASS
    r1 = verify_hollow_shaft_combined_stress(
        d_o_mm=60.0, d_i_mm=40.0, moment_knm=2.5, torque_knm=3.2, sy_mpa=450.0,
        claimed_sigma_mpa=146.9123, claimed_tau_mpa=94.0238,
        claimed_sigma_vm_mpa=219.3277, claimed_tau_max_mpa=119.3159,
        claimed_n_vm=2.0517, claimed_n_tresca=1.8858,
    )
    tests.append((
        "T1_shaft_bm1_hollow_combined_pass",
        r1["passed"] and abs(r1["sigma_vm_mpa"] - 219.3277) < 0.01 and abs(r1["n_tresca"] - 1.88575) < 0.002,
    ))

    # T2: Hollow shaft BM1 Traps — solid-for-hollow (-19.75%), dropped 3 in von Mises, 32*T shear
    r2_sol = verify_hollow_shaft_combined_stress(
        d_o_mm=60.0, d_i_mm=40.0, moment_knm=2.5, torque_knm=3.2, sy_mpa=450.0,
        claimed_sigma_mpa=117.8926, claimed_tau_mpa=188.0477, claimed_sigma_vm_mpa=174.4239,
    )
    tests.append((
        "T2_shaft_solid_no3_32t_traps",
        (not r2_sol["passed"])
        and any("(1 - k^4)" in s for s in r2_sol["issues"])
        and any("32*T" in s for s in r2_sol["issues"])
        and any("missing factor 3" in s for s in r2_sol["issues"]),
    ))

    # T3: Critical speed BM2 PASS (Rayleigh 175.68 rad/s / 1677.62 rpm; Dunkerley 146.01 rad/s / 1394.29 rpm)
    r3 = verify_shaft_critical_speed_bounds(
        masses_kg=[20.0, 30.0], combined_deflections_mm=[0.25, 0.35], self_deflections_mm=[0.18, 0.28],
        claimed_omega_r_rad_s=175.6803, claimed_n_r_rpm=1677.62,
        claimed_omega_d_rad_s=146.0096, claimed_n_d_rpm=1394.29,
        claimed_omega_1_rad_s=160.0,
    )
    tests.append((
        "T3_shaft_bm2_rayleigh_dunkerley_pass",
        r3["passed"] and abs(r3["omega_r_rad_s"] - 175.6803) < 0.01 and abs(r3["omega_d_rad_s"] - 146.0096) < 0.01,
    ))

    # T4: Critical speed BM2 Traps — missing mm->m (31.62x) & rad/s-vs-rpm (9.55x)
    r4 = verify_shaft_critical_speed_bounds(
        masses_kg=[20.0, 30.0], combined_deflections_mm=[0.25, 0.35], self_deflections_mm=[0.18, 0.28],
        claimed_omega_r_rad_s=5.5555, claimed_n_r_rpm=175.68,
    )
    tests.append((
        "T4_shaft_mm_and_rpm_traps",
        (not r4["passed"])
        and any("mm -> m" in s for s in r4["issues"])
        and any("30/pi" in s for s in r4["issues"]),
    ))

    # T5: Open-channel BM1a Trapezoidal PASS + BM1b Circular PASS
    r5a = verify_manning_open_channel(
        shape="trapezoidal", depth_y=1.2, manning_n=0.015, slope_s=0.001,
        bottom_width_b=3.0, side_slope_z=1.5,
        claimed_area=5.76, claimed_q=10.3437, claimed_froude=0.6138,
    )
    r5b = verify_manning_open_channel(
        shape="circular", depth_y=0.60, manning_n=0.013, slope_s=0.005,
        diameter_d=0.80, claimed_area=0.4044, claimed_q=0.8526, claimed_froude=0.8813,
    )
    tests.append((
        "T5_hydraulics_bm1_trap_and_circ_pass",
        r5a["passed"] and r5b["passed"] and abs(r5a["Q"] - 10.343689) < 0.005 and abs(r5b["Q"] - 0.852645) < 0.002,
    ))

    # T6: Open-channel BM1 Traps — US k_u=1.486 in SI, R_h-for-D_h in Froude, degrees-in-circular
    r6a = verify_manning_open_channel(
        shape="trapezoidal", depth_y=1.2, manning_n=0.015, slope_s=0.001,
        bottom_width_b=3.0, side_slope_z=1.5, claimed_q=15.3707, claimed_froude=0.6467,
    )
    r6b = verify_manning_open_channel(
        shape="circular", depth_y=0.60, manning_n=0.013, slope_s=0.005,
        diameter_d=0.80, claimed_area=19.2693,
    )
    tests.append((
        "T6_hydraulics_ku_rh_deg_traps",
        (not r6a["passed"]) and any("k_u=1.486" in s for s in r6a["issues"])
        and any("R_h used instead of hydraulic depth" in s for s in r6a["issues"])
        and (not r6b["passed"]) and any("degrees used instead of radians" in s for s in r6b["issues"]),
    ))

    # T7: Hydraulic jump BM2 PASS (Fr_1=4.0644, y_2=2.6348 m, dE=1.8463 m, P_loss=325.91 kW)
    r7 = verify_hydraulic_jump_belanger(
        width_b_m=4.0, discharge_q_m3s=18.0, y1_m=0.50,
        claimed_fr1=4.0644, claimed_y2_m=2.6348, claimed_de_m=1.8463, claimed_p_loss_kw=325.91,
    )
    tests.append((
        "T7_hydraulics_bm2_belanger_jump_pass",
        r7["passed"] and abs(r7["y2_m"] - 2.634823) < 0.002 and abs(r7["p_loss_kw"] - 325.9096) < 0.1,
    ))

    # T8: Hydraulic jump BM2 Traps — E_1=E_2 alternate depth (4.5806 m) & missing factor 8 (0.7964 m)
    r8_alt = verify_hydraulic_jump_belanger(width_b_m=4.0, discharge_q_m3s=18.0, y1_m=0.50, claimed_y2_m=4.5806)
    r8_no8 = verify_hydraulic_jump_belanger(width_b_m=4.0, discharge_q_m3s=18.0, y1_m=0.50, claimed_y2_m=0.7964)
    tests.append((
        "T8_hydraulics_energy_alt_and_no8_traps",
        (not r8_alt["passed"]) and any("alternate-depth trap" in s for s in r8_alt["issues"])
        and (not r8_no8["passed"]) and any("missing factor 8" in s for s in r8_no8["issues"]),
    ))

    # T9: Debate Drift PASS — Reasoning verifier beats adverse majority (E[dp]=+0.042857)
    r9 = gate_multi_agent_debate_drift(p_self=0.60, p_peers_mean=0.25, r_recover=0.70, h_loss=0.10)
    tests.append((
        "T9_mad_reasoning_verifier_pass",
        r9["passed"] and abs(r9["expected_dp"] - 0.042857) < 1e-4 and abs(r9["remark1_margin"] - 0.15) < 1e-6,
    ))

    # T10: Debate Drift FAIL/Trap 1 & 2 — Sycophantic collapse (-0.08) & Over-skeptical evidence loss (-0.0457)
    r10a = gate_multi_agent_debate_drift(p_self=0.60, p_peers_mean=0.25, r_recover=0.12, h_loss=0.08)
    r10b = gate_multi_agent_debate_drift(p_self=0.70, p_peers_mean=0.80, r_recover=0.10, h_loss=0.35)
    tests.append((
        "T10_mad_sycophancy_and_overskeptical_traps",
        (not r10a["passed"]) and any("sycophantic" in s for s in r10a["issues"]) and abs(r10a["expected_dp"] + 0.08) < 1e-4
        and (not r10b["passed"]) and any("over-skeptical" in s for s in r10b["issues"]) and abs(r10b["expected_dp"] + 0.045714) < 1e-4,
    ))

    # T11: Debate Conservation Check — Reasoning avg PASS (V=23.08% > S=5.70%) vs Instruct avg FAIL (V=2.88% < S=14.76%)
    r11_ok = verify_debate_social_ver_conservation(
        acc_3c1w=0.7878, acc_2c2w=0.7287, acc_1c3w=0.6738, require_ver_gt_social=True,
    )
    r11_fail = verify_debate_social_ver_conservation(
        acc_3c1w=0.6763, acc_2c2w=0.5402, acc_1c3w=0.3812, require_ver_gt_social=True,
    )
    tests.append((
        "T11_mad_table2_conservation_and_ver_vs_social",
        r11_ok["passed"] and abs(r11_ok["deviation"] + 0.0021) < 0.001
        and (not r11_fail["passed"]) and any("Social conformity dominates" in s for s in r11_fail["issues"]),
    ))

    # T12: Unified Wave 161 dispatcher E2E
    r12 = run_wave161_guards({
        "hollow_shaft": {"d_o_mm": 60.0, "d_i_mm": 40.0, "moment_knm": 2.5, "torque_knm": 3.2, "sy_mpa": 450.0},
        "hydraulic_jump": {"width_b_m": 4.0, "discharge_q_m3s": 18.0, "y1_m": 0.50},
        "debate_drift": {"p_self": 0.60, "p_peers_mean": 0.25, "r_recover": 0.70, "h_loss": 0.10},
    })
    tests.append((
        "T12_wave161_dispatcher_e2e",
        r12["all_passed"] and len(r12["guards_run"]) == 3,
    ))

    passed = sum(1 for _, ok in tests if ok)
    for name, ok in tests:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    print(f"Wave 161 (v10.148) selftests: {passed}/{len(tests)} PASS")
    return passed, len(tests)


if __name__ == "__main__":
    p, total = run_selftests()
    if p != total:
        raise SystemExit(1)
