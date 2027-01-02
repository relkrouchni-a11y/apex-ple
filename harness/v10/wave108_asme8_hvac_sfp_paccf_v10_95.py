"""
APEX-HERMES v10.95 (Wave 108) — Deterministic Pressure Vessel, HVAC Fan & PAC-CF Guards.

Non-Kaggle primary sources integrated:
  1. ASME BPVC Section VIII Division 1 (UG-27, UG-32, UW-12):
     - Cylindrical shell (UG-27(c)(1) hoop t=PR/(SE-0.6P), UG-27(c)(2) long t=PR/(2SE+0.4P))
       and Spherical shell (UG-27(d) t=PR/(2SE-0.2P)) on corroded radius R_corr=R_nom+CA.
     - Formed heads: 2:1 Ellipsoidal (UG-32(c) t=PD/(2SE-0.2P)) vs. ASME Torispherical F&D
       (UG-32(d) t=0.885*PL/(SE-0.1P), exact 1.77x thickness ratio when L=D, r=0.06*L),
       corrosion allowance (D_corr=D_nom+2*CA, t_nom>=t_req+CA), and UW-12(d) seamless head E=0.85 rule.
  2. EN 16798-3:2017 Specific Fan Power (SFP), ASHRAE 90.1-2022 §6.5.3.1 Fan Power Limits &
     AMCA/ASHRAE Fan Affinity Laws with Air Density/Altitude Correction:
     - Wire-to-air SFP = Delta_P_tot / (eta_fan*eta_motor*eta_drive*eta_vfd) and verified
       EN 16798-3 classes (SFP1<500, SFP2:500-750, SFP3:750-1250, SFP4:1250-2000, SFP5>2000 W/(m^3/s)).
     - ASHRAE 90.1-2022 Option 1 (hp) vs Option 2 (bhp = CFM*dP/(6356*eta_fan), CV 0.00094 vs VAV 0.0013 + A).
     - Affinity laws: V2=V1*(N2/N1), dP2=dP1*(rho2/rho1)*(N2/N1)^2, P2=P1*(rho2/rho1)*(N2/N1)^3.
  3. PAC-CF: Calibrating Irreversible Frontier Pruning in LLM-Guided Search
     (Qian, Chen, Sun, Wang, CUHK-SZ / HKU / TikTok, arXiv:2604.14345v6, Oct 2026):
     - Biased time-uniform elimination guard (Eqs. 1-3, Lemma 1, Thm. 1, Cor. 1) with persistent bias floor L.
     - Conformal score-gap frontier admission gate (Eqs. 5-7, Prop. 2, Cor. 2) with infeasible-rank +inf floor.

100% Python stdlib — zero external dependencies.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence


# ---------------------------------------------------------------------------
# 1. ASME BPVC Sec. VIII Div. 1 UG-27 — Cylindrical & Spherical Shell Thickness
# ---------------------------------------------------------------------------

def verify_asme8_ug27_shell_thickness(
    P_psi: float,
    D_nom_in: float,
    S_psi: float,
    E_joint: float,
    CA_in: float = 0.0,
    geometry: str = "cylinder",
    claimed_t_req_in: Optional[float] = None,
    claimed_t_nom_min_in: Optional[float] = None,
    claimed_E_used: Optional[float] = None,
    tol_rel: float = 0.015,
) -> Dict[str, Any]:
    """Verify ASME VIII Div. 1 UG-27 required shell thickness and nominal minimum (t_req + CA)."""
    errors: List[str] = []
    if P_psi <= 0 or D_nom_in <= 0 or S_psi <= 0 or not (0.0 < E_joint <= 1.0) or CA_in < 0:
        return {"pass": False, "errors": ["ASME8_UG27_INVALID_INPUTS"]}

    R_corr = 0.5 * D_nom_in + CA_in
    geom = geometry.strip().lower()

    if geom == "sphere":
        if P_psi > 0.665 * S_psi * E_joint:
            return {"pass": False, "errors": ["ASME8_UG27D_EXCEEDS_THIN_WALL_LIMIT"]}
        t_req = (P_psi * R_corr) / (2.0 * S_psi * E_joint - 0.2 * P_psi)
        governing = "UG-27(d)_sphere"
    else:
        if P_psi > 0.385 * S_psi * E_joint:
            return {"pass": False, "errors": ["ASME8_UG27C1_EXCEEDS_THIN_WALL_LIMIT"]}
        t_circ = (P_psi * R_corr) / (S_psi * E_joint - 0.6 * P_psi)
        t_long = (P_psi * R_corr) / (2.0 * S_psi * E_joint + 0.4 * P_psi)
        t_req = max(t_circ, t_long)
        governing = "UG-27(c)(1)_circ" if t_circ >= t_long else "UG-27(c)(2)_long"

    t_nom_min = t_req + CA_in

    if claimed_E_used is not None and abs(claimed_E_used - E_joint) > 0.01:
        errors.append(
            f"ASME8_UG27_E_MISMATCH: claimed E={claimed_E_used:.2f} vs UW-12 exact E={E_joint:.2f}"
        )
    if (
        claimed_t_req_in is not None
        and abs(claimed_t_req_in - t_req) / max(t_req, 1e-9) > tol_rel
    ):
        errors.append(
            f"ASME8_UG27_TREQ_MISMATCH: claimed t_req={claimed_t_req_in:.6f} in vs exact "
            f"{governing} t_req={t_req:.6f} in (R_corr={R_corr:.3f} in, E={E_joint:.2f}; "
            f"rel_err={(claimed_t_req_in - t_req)/t_req:+.2%})"
        )
    if (
        claimed_t_nom_min_in is not None
        and abs(claimed_t_nom_min_in - t_nom_min) / max(t_nom_min, 1e-9) > tol_rel
    ):
        errors.append(
            f"ASME8_UG27_TNOM_MISMATCH: claimed t_nom={claimed_t_nom_min_in:.6f} in vs exact "
            f"t_req+CA={t_nom_min:.6f} in (rel_err={(claimed_t_nom_min_in - t_nom_min)/t_nom_min:+.2%})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "governing": governing,
        "R_corr_in": round(R_corr, 4),
        "t_req_in": round(t_req, 6),
        "t_nom_min_in": round(t_nom_min, 6),
    }


# ---------------------------------------------------------------------------
# 2. ASME BPVC Sec. VIII Div. 1 UG-32 — Formed Heads (2:1 Ellipsoidal vs F&D)
# ---------------------------------------------------------------------------

def verify_asme8_ug32_formed_head(
    P_psi: float,
    D_nom_in: float,
    S_psi: float,
    E_head: float,
    CA_in: float = 0.0,
    head_type: str = "torispherical_fd",
    L_nom_in: Optional[float] = None,
    claimed_t_req_in: Optional[float] = None,
    claimed_t_nom_min_in: Optional[float] = None,
    claimed_MAWP_psi: Optional[float] = None,
    t_nom_supplied_in: Optional[float] = None,
    tol_rel: float = 0.015,
) -> Dict[str, Any]:
    """Verify ASME VIII Div. 1 UG-32(c) 2:1 ellipsoidal vs UG-32(d) torispherical F&D head."""
    errors: List[str] = []
    if P_psi <= 0 or D_nom_in <= 0 or S_psi <= 0 or not (0.0 < E_head <= 1.0) or CA_in < 0:
        return {"pass": False, "errors": ["ASME8_UG32_INVALID_INPUTS"]}

    D_corr = D_nom_in + 2.0 * CA_in
    ht = head_type.strip().lower()

    if ht in ("ellipsoidal_2to1", "ellipsoidal", "2:1"):
        t_req = (P_psi * D_corr) / (2.0 * S_psi * E_head - 0.2 * P_psi)
        clause = "UG-32(c)_2to1_ellipsoidal"
        t_avail = (t_nom_supplied_in - CA_in) if t_nom_supplied_in is not None else t_req
        mawp = (2.0 * S_psi * E_head * t_avail) / (D_corr + 0.2 * t_avail)
    elif ht in ("torispherical_fd", "torispherical", "fd", "asme_fd"):
        L_corr = (L_nom_in + CA_in) if L_nom_in is not None else D_corr
        t_req = (0.885 * P_psi * L_corr) / (S_psi * E_head - 0.1 * P_psi)
        clause = "UG-32(d)_torispherical_fd"
        t_avail = (t_nom_supplied_in - CA_in) if t_nom_supplied_in is not None else t_req
        mawp = (S_psi * E_head * t_avail) / (0.885 * L_corr + 0.1 * t_avail)
    else:
        return {"pass": False, "errors": [f"ASME8_UG32_UNKNOWN_HEAD_TYPE:{head_type}"]}

    t_nom_min = t_req + CA_in

    if (
        claimed_t_req_in is not None
        and abs(claimed_t_req_in - t_req) / max(t_req, 1e-9) > tol_rel
    ):
        errors.append(
            f"ASME8_UG32_TREQ_MISMATCH: claimed t_req={claimed_t_req_in:.6f} in vs exact "
            f"{clause} t_req={t_req:.6f} in (rel_err={(claimed_t_req_in - t_req)/t_req:+.2%}; "
            f"torispherical F&D requires 1.77x thickness of 2:1 ellipsoidal)"
        )
    if (
        claimed_t_nom_min_in is not None
        and abs(claimed_t_nom_min_in - t_nom_min) / max(t_nom_min, 1e-9) > tol_rel
    ):
        errors.append(
            f"ASME8_UG32_TNOM_MISMATCH: claimed t_nom={claimed_t_nom_min_in:.6f} in vs exact "
            f"t_req+CA={t_nom_min:.6f} in"
        )
    if (
        claimed_MAWP_psi is not None
        and abs(claimed_MAWP_psi - mawp) / max(mawp, 1e-9) > tol_rel
    ):
        errors.append(
            f"ASME8_UG32_MAWP_MISMATCH: claimed MAWP={claimed_MAWP_psi:.2f} psi vs exact "
            f"{clause} MAWP={mawp:.2f} psi"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "clause": clause,
        "D_corr_in": round(D_corr, 4),
        "t_req_in": round(t_req, 6),
        "t_nom_min_in": round(t_nom_min, 6),
        "MAWP_psi": round(mawp, 4),
    }


# ---------------------------------------------------------------------------
# 3. EN 16798-3 SFP & ASHRAE 90.1-2022 §6.5.3.1 Fan Power Limitation
# ---------------------------------------------------------------------------

def _classify_en16798_sfp(sfp_w_per_m3s: float) -> str:
    if sfp_w_per_m3s < 500.0:
        return "SFP1"
    if sfp_w_per_m3s <= 750.0:
        return "SFP2"
    if sfp_w_per_m3s <= 1250.0:
        return "SFP3"
    if sfp_w_per_m3s <= 2000.0:
        return "SFP4"
    return "SFP5"


def verify_en16798_sfp_and_ashrae901_fan_limit(
    V_dot_m3s: float,
    delta_P_tot_Pa: float,
    eta_fan: float,
    eta_motor: float = 1.0,
    eta_drive: float = 1.0,
    eta_vfd: float = 1.0,
    system_type: str = "VAV",
    PD_credit_inwg: float = 0.0,
    claimed_SFP_W_m3s: Optional[float] = None,
    claimed_SFP_class: Optional[str] = None,
    claimed_opt2_bhp_limit: Optional[float] = None,
    claimed_opt2_pass: Optional[bool] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Verify EN 16798-3 wire-to-air SFP + class and ASHRAE 90.1-2022 §6.5.3.1 Option 2 BHP limit."""
    errors: List[str] = []
    if (
        V_dot_m3s <= 0
        or delta_P_tot_Pa <= 0
        or not (0.0 < eta_fan <= 1.0)
        or not (0.0 < eta_motor <= 1.0)
        or not (0.0 < eta_drive <= 1.0)
        or not (0.0 < eta_vfd <= 1.0)
    ):
        return {"pass": False, "errors": ["HVAC_SFP_INVALID_INPUTS"]}

    eta_chain = eta_fan * eta_motor * eta_drive * eta_vfd
    sfp_exact = delta_P_tot_Pa / eta_chain
    sfp_class = _classify_en16798_sfp(sfp_exact)

    cfm = V_dot_m3s * 2118.88
    dP_inwg = delta_P_tot_Pa / 248.84
    bhp_motor_shaft = (cfm * dP_inwg) / (6356.0 * eta_fan * eta_drive)

    sys_key = system_type.strip().upper()
    coeff = 0.0013 if sys_key == "VAV" else 0.00094
    A_adj = (PD_credit_inwg * cfm) / 4131.0 if PD_credit_inwg > 0 else 0.0
    bhp_limit = coeff * cfm + A_adj
    opt2_pass = bhp_motor_shaft <= bhp_limit + 1e-9

    if (
        claimed_SFP_W_m3s is not None
        and abs(claimed_SFP_W_m3s - sfp_exact) / max(sfp_exact, 1e-9) > tol_rel
    ):
        errors.append(
            f"EN16798_SFP_MISMATCH: claimed SFP={claimed_SFP_W_m3s:.2f} W/(m^3/s) vs exact "
            f"wire-to-air SFP={sfp_exact:.2f} W/(m^3/s) (eta_chain={eta_chain:.4f}; "
            f"include fan, motor, drive & VFD efficiencies)"
        )
    if (
        claimed_SFP_class is not None
        and claimed_SFP_class.strip().upper().replace(" ", "") != sfp_class
    ):
        errors.append(
            f"EN16798_SFP_CLASS_MISMATCH: claimed {claimed_SFP_class} vs exact EN 16798-3 "
            f"class {sfp_class} (SFP={sfp_exact:.1f} W/(m^3/s))"
        )
    if (
        claimed_opt2_bhp_limit is not None
        and abs(claimed_opt2_bhp_limit - bhp_limit) / max(bhp_limit, 1e-9) > tol_rel
    ):
        errors.append(
            f"ASHRAE901_OPT2_LIMIT_MISMATCH: claimed limit={claimed_opt2_bhp_limit:.3f} bhp vs "
            f"exact {sys_key} Option 2 limit={bhp_limit:.3f} bhp ({coeff}*CFM + A={A_adj:.3f})"
        )
    if claimed_opt2_pass is not None and bool(claimed_opt2_pass) != opt2_pass:
        errors.append(
            f"ASHRAE901_OPT2_COMPLIANCE_MISMATCH: claimed pass={claimed_opt2_pass} vs exact "
            f"pass={opt2_pass} (shaft BHP={bhp_motor_shaft:.3f} vs limit={bhp_limit:.3f} bhp)"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "eta_chain": round(eta_chain, 6),
        "SFP_W_m3s": round(sfp_exact, 2),
        "SFP_class": sfp_class,
        "CFM": round(cfm, 2),
        "BHP_motor_shaft": round(bhp_motor_shaft, 4),
        "opt2_bhp_limit": round(bhp_limit, 4),
        "opt2_pass": opt2_pass,
    }


# ---------------------------------------------------------------------------
# 4. AMCA / ASHRAE — Fan Affinity Laws with Air Density / Altitude Correction
# ---------------------------------------------------------------------------

def verify_fan_affinity_laws_altitude(
    V1: float,
    dP1: float,
    P1: float,
    N_ratio: float,
    rho1: float = 1.20,
    rho2: float = 1.20,
    claimed_V2: Optional[float] = None,
    claimed_dP2: Optional[float] = None,
    claimed_P2: Optional[float] = None,
    tol_rel: float = 0.015,
) -> Dict[str, Any]:
    """Verify exact fan affinity laws with air density/altitude scaling."""
    errors: List[str] = []
    if V1 <= 0 or dP1 <= 0 or P1 <= 0 or N_ratio <= 0 or rho1 <= 0 or rho2 <= 0:
        return {"pass": False, "errors": ["FAN_AFFINITY_INVALID_INPUTS"]}

    rho_ratio = rho2 / rho1
    V2 = V1 * N_ratio
    dP2 = dP1 * rho_ratio * (N_ratio ** 2)
    P2 = P1 * rho_ratio * (N_ratio ** 3)

    if claimed_V2 is not None and abs(claimed_V2 - V2) / max(V2, 1e-9) > tol_rel:
        errors.append(f"FAN_AFFINITY_V2_MISMATCH: claimed V2={claimed_V2:.4f} vs exact {V2:.4f}")
    if claimed_dP2 is not None and abs(claimed_dP2 - dP2) / max(dP2, 1e-9) > tol_rel:
        errors.append(
            f"FAN_AFFINITY_DP2_MISMATCH: claimed dP2={claimed_dP2:.4f} vs exact "
            f"dP1*(rho2/rho1)*(N2/N1)^2={dP2:.4f}"
        )
    if claimed_P2 is not None and abs(claimed_P2 - P2) / max(P2, 1e-9) > tol_rel:
        errors.append(
            f"FAN_AFFINITY_P2_MISMATCH: claimed P2={claimed_P2:.4f} vs exact "
            f"P1*(rho2/rho1)*(N2/N1)^3={P2:.4f} (rel_err={(claimed_P2 - P2)/P2:+.2%}; "
            f"power scales with CUBE of speed ratio AND density ratio)"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "V2": round(V2, 4),
        "dP2": round(dP2, 4),
        "P2": round(P2, 4),
    }


# ---------------------------------------------------------------------------
# 5. PAC-CF (arXiv:2604.14345v6) — Biased Time-Uniform Elimination Guard
# ---------------------------------------------------------------------------

def verify_paccf_biased_elimination_guard(
    b_m: float,
    n_m: int,
    b_j: float,
    n_j: int,
    sigma: float,
    L_bias: float,
    num_arms: int,
    delta: float = 0.05,
    epsilon: float = 0.0,
    claimed_can_prune: Optional[bool] = None,
    claimed_u_dist_m: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Verify PAC-CF Eqs. 1-3 & Cor. 1 biased elimination guard with persistent bias floor L."""
    errors: List[str] = []
    if n_m <= 0 or n_j <= 0 or sigma < 0 or L_bias < 0 or num_arms <= 0 or not (0.0 < delta < 1.0):
        return {"pass": False, "errors": ["PACCF_ELIM_INVALID_INPUTS"]}

    u_stat_m = math.sqrt((2.0 * (sigma ** 2) * math.log((math.pi ** 2) * (n_m ** 2) * num_arms / (3.0 * delta))) / n_m)
    u_stat_j = math.sqrt((2.0 * (sigma ** 2) * math.log((math.pi ** 2) * (n_j ** 2) * num_arms / (3.0 * delta))) / n_j)
    u_dist_m = u_stat_m + L_bias
    u_dist_j = u_stat_j + L_bias

    empirical_gap = b_j - b_m
    required_gap = u_dist_m + u_dist_j + epsilon
    can_prune = empirical_gap > required_gap + 1e-12

    if (
        claimed_u_dist_m is not None
        and abs(claimed_u_dist_m - u_dist_m) / max(u_dist_m, 1e-9) > tol_rel
    ):
        errors.append(
            f"PACCF_UDIST_MISMATCH: claimed u_dist={claimed_u_dist_m:.6f} vs exact "
            f"Eq. 1 u_stat+L={u_dist_m:.6f} (L_bias={L_bias:.3f} does NOT vanish with n)"
        )
    if claimed_can_prune is not None and bool(claimed_can_prune) != can_prune:
        errors.append(
            f"PACCF_PRUNE_VIOLATION: claimed can_prune={claimed_can_prune} vs certified "
            f"Cor. 1 can_prune={can_prune} (gap={empirical_gap:.4f} vs req={required_gap:.4f}, "
            f"asymptotic floor 2L+eps={2.0*L_bias + epsilon:.4f})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "u_stat_m": round(u_stat_m, 6),
        "u_dist_m": round(u_dist_m, 6),
        "empirical_gap": round(empirical_gap, 6),
        "required_gap": round(required_gap, 6),
        "can_prune": can_prune,
    }


# ---------------------------------------------------------------------------
# 6. PAC-CF (arXiv:2604.14345v6) — Conformal Score-Gap Frontier Admission Gate
# ---------------------------------------------------------------------------

def verify_paccf_conformal_frontier_gate(
    cal_scores: Sequence[float],
    Q: float,
    candidate_scores: Dict[str, float],
    epsilon: float = 0.0,
    claimed_tau_q: Optional[float] = None,
    claimed_kept_keys: Optional[Sequence[str]] = None,
    tol_abs: float = 1e-3,
) -> Dict[str, Any]:
    """Verify PAC-CF Eqs. 6-7 conformal quantile freeze & score-gap frontier admission."""
    errors: List[str] = []
    if not (0.0 < Q < 1.0) or not candidate_scores:
        return {"pass": False, "errors": ["PACCF_FRONTIER_INVALID_INPUTS"]}

    n = len(cal_scores)
    k_q = math.ceil((n + 1) * Q)
    if k_q > n:
        tau_q = math.inf
    else:
        sorted_c = sorted(float(c) for c in cal_scores)
        tau_q = sorted_c[k_q - 1]

    s_star = max(candidate_scores.values())
    kept = sorted([k for k, s in candidate_scores.items() if (s_star - s) <= tau_q + epsilon + 1e-12])

    if claimed_tau_q is not None:
        if math.isinf(tau_q):
            if not math.isinf(claimed_tau_q):
                errors.append(
                    f"PACCF_INFEASIBLE_RANK_VIOLATION: k_Q=ceil(({n}+1)*{Q})={k_q} > n={n} requires "
                    f"tau_Q=+inf (claimed finite tau_Q={claimed_tau_q}; need n>=19 for Q=0.95)"
                )
        elif math.isinf(claimed_tau_q) or abs(claimed_tau_q - tau_q) > tol_abs:
            errors.append(
                f"PACCF_TAU_MISMATCH: claimed tau_Q={claimed_tau_q} vs exact Eq. 6 tau_Q={tau_q:.4f} (k_Q={k_q}/{n})"
            )

    if claimed_kept_keys is not None:
        claimed_sorted = sorted(str(k) for k in claimed_kept_keys)
        if claimed_sorted != kept:
            errors.append(
                f"PACCF_FRONTIER_ADMIT_MISMATCH: claimed kept={claimed_sorted} vs certified "
                f"Eq. 7 score-gap kept={kept} (tau_Q={tau_q}, s*={s_star})"
            )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "n_cal": n,
        "k_q": k_q,
        "tau_q": None if math.isinf(tau_q) else round(tau_q, 6),
        "tau_q_is_inf": math.isinf(tau_q),
        "kept_keys": kept,
    }


# ---------------------------------------------------------------------------
# 7. Repair-Prompt Hint Builder (serve.py integration)
# ---------------------------------------------------------------------------

def build_w108_asme8_hvac_sfp_paccf_hint(findings: Any) -> str:
    """Emit concise domain-specific repair guidance when Wave 108 findings trigger."""
    blob = str(findings).lower()
    hints: List[str] = []
    if any(k in blob for k in ("asme8_", "ug27", "ug32", "torispherical", "ellipsoidal", "corrosion", "uw-12")):
        hints.append(
            "ASME VIII Div.1 UG-27/32: Use corroded R_corr=R_nom+CA & D_corr=D_nom+2*CA, add +CA to t_nom, "
            "keep -0.6P in cylinder hoop formula & UW-12 E=0.85 for spot-RT/default seamless head; "
            "torispherical F&D (0.885*PL/(SE-0.1P)) needs 1.77x thickness of 2:1 ellipsoidal."
        )
    if any(k in blob for k in ("en16798", "ashrae901", "fan_affinity", "sfp", "bhp", "altitude")):
        hints.append(
            "HVAC SFP/ASHRAE 90.1: Include fan*motor*drive*VFD efficiencies in SFP (EN 16798-3: SFP3<=1250, SFP4<=2000); "
            "use VAV 0.0013 vs CV 0.00094 bhp/CFM (+A); affinity power scales with (rho2/rho1)*(N2/N1)^3."
        )
    if any(k in blob for k in ("paccf_", "tau_q", "u_dist", "frontier", "prune")):
        hints.append(
            "PAC-CF (arXiv:2604.14345v6): Never drop persistent bias L in u_dist=u_stat+L (gap must exceed 2L+eps); "
            "use conformal score-gap admission with tau_Q=+inf whenever ceil((n+1)*Q)>n."
        )
    return " | ".join(hints) if hints else "OK"


# ---------------------------------------------------------------------------
# 8. Deterministic 12/12 Selftest Suite (6 PASS + 6 Sabotage Traps)
# ---------------------------------------------------------------------------

def run_wave108_selftest() -> Dict[str, Any]:
    """Run 12 deterministic unit tests (6 valid PASS + 6 sabotage FAIL catches)."""
    checks: Dict[str, bool] = {}

    # 1. ASME VIII UG-27 PASS (SA-516 Gr 70, P=250, D_nom=72, S=20000, E=0.85, CA=0.125 -> t_req=0.535979, t_nom=0.660979)
    r1 = verify_asme8_ug27_shell_thickness(
        P_psi=250.0, D_nom_in=72.0, S_psi=20000.0, E_joint=0.85, CA_in=0.125,
        geometry="cylinder", claimed_t_req_in=0.535979, claimed_t_nom_min_in=0.660979, claimed_E_used=0.85,
    )
    checks["T01_asme8_ug27_shell_pass"] = r1["pass"]

    # 2. ASME VIII UG-27 SABOTAGE (omitting CA + assuming E=1.00 on spot-RT shell -> t_req=0.451562, t_nom=0.534125)
    r2 = verify_asme8_ug27_shell_thickness(
        P_psi=250.0, D_nom_in=72.0, S_psi=20000.0, E_joint=0.85, CA_in=0.125,
        geometry="cylinder", claimed_t_req_in=0.451562, claimed_t_nom_min_in=0.534125, claimed_E_used=1.00,
    )
    checks["T02_asme8_ug27_ca_e_sabotage_caught"] = (
        (not r2["pass"])
        and any("ASME8_UG27_E_MISMATCH" in e for e in r2["errors"])
        and any("ASME8_UG27_TREQ_MISMATCH" in e for e in r2["errors"])
        and any("ASME8_UG27_TNOM_MISMATCH" in e for e in r2["errors"])
    )

    # 3. ASME VIII UG-32 PASS (Torispherical F&D head -> t_req=0.941697, t_nom=1.066697, MAWP=250 psi)
    r3 = verify_asme8_ug32_formed_head(
        P_psi=250.0, D_nom_in=72.0, S_psi=20000.0, E_head=0.85, CA_in=0.125,
        head_type="torispherical_fd", claimed_t_req_in=0.941697, claimed_t_nom_min_in=1.066697,
        claimed_MAWP_psi=250.0,
    )
    checks["T03_asme8_ug32_fd_head_pass"] = r3["pass"]

    # 4. ASME VIII UG-32 SABOTAGE (2:1 ellipsoidal formula applied to torispherical F&D -> -43.50% underestimate)
    r4 = verify_asme8_ug32_formed_head(
        P_psi=250.0, D_nom_in=72.0, S_psi=20000.0, E_head=0.85, CA_in=0.125,
        head_type="torispherical_fd", t_nom_supplied_in=0.657032,
        claimed_t_req_in=0.532032, claimed_MAWP_psi=250.0,
    )
    checks["T04_asme8_ug32_ellip_on_fd_sabotage_caught"] = (
        (not r4["pass"])
        and any("ASME8_UG32_TREQ_MISMATCH" in e for e in r4["errors"])
        and any("ASME8_UG32_MAWP_MISMATCH" in e for e in r4["errors"])
    )

    # 5. EN 16798-3 SFP + ASHRAE 90.1 PASS (V=10 m3/s, dP=1200 Pa, eta=0.72*0.92*0.95*0.96 -> SFP=1986.40 SFP4, VAV limit=32.16 bhp)
    r5 = verify_en16798_sfp_and_ashrae901_fan_limit(
        V_dot_m3s=10.0, delta_P_tot_Pa=1200.0, eta_fan=0.72, eta_motor=0.92,
        eta_drive=0.95, eta_vfd=0.96, system_type="VAV", PD_credit_inwg=0.90,
        claimed_SFP_W_m3s=1986.40, claimed_SFP_class="SFP4",
        claimed_opt2_bhp_limit=32.1617, claimed_opt2_pass=True,
    )
    checks["T05_en16798_ashrae901_pass"] = r5["pass"]

    # 6. EN 16798-3 SFP + ASHRAE 90.1 SABOTAGE (omitting drive-train efficiencies -> 1200 SFP3 + applying CV 0.00094 limit to VAV)
    r6 = verify_en16798_sfp_and_ashrae901_fan_limit(
        V_dot_m3s=10.0, delta_P_tot_Pa=1200.0, eta_fan=0.72, eta_motor=0.92,
        eta_drive=0.95, eta_vfd=0.96, system_type="VAV", PD_credit_inwg=0.0,
        claimed_SFP_W_m3s=1200.0, claimed_SFP_class="SFP3",
        claimed_opt2_bhp_limit=19.9175, claimed_opt2_pass=False,
    )
    checks["T06_en16798_ashrae901_sabotage_caught"] = (
        (not r6["pass"])
        and any("EN16798_SFP_MISMATCH" in e for e in r6["errors"])
        and any("EN16798_SFP_CLASS_MISMATCH" in e for e in r6["errors"])
        and any("ASHRAE901_OPT2_LIMIT_MISMATCH" in e for e in r6["errors"])
    )

    # 7. Fan Affinity Laws Altitude PASS (N_ratio=0.80, rho2/rho1=1.00/1.20 -> V2=8.0, dP2=640 Pa, P2=7111.11 W)
    r7 = verify_fan_affinity_laws_altitude(
        V1=10.0, dP1=1200.0, P1=16666.6667, N_ratio=0.80, rho1=1.20, rho2=1.00,
        claimed_V2=8.0, claimed_dP2=640.0, claimed_P2=7111.1111,
    )
    checks["T07_fan_affinity_altitude_pass"] = r7["pass"]

    # 8. Fan Affinity Laws Altitude SABOTAGE (squared N_ratio^2 & ignoring altitude density -> P2=10666.67 W, +50% error)
    r8 = verify_fan_affinity_laws_altitude(
        V1=10.0, dP1=1200.0, P1=16666.6667, N_ratio=0.80, rho1=1.20, rho2=1.00,
        claimed_dP2=768.0, claimed_P2=10666.67,
    )
    checks["T08_fan_affinity_sabotage_caught"] = (
        (not r8["pass"])
        and any("FAN_AFFINITY_DP2_MISMATCH" in e for e in r8["errors"])
        and any("FAN_AFFINITY_P2_MISMATCH" in e for e in r8["errors"])
    )

    # 9. PAC-CF Biased Elimination Guard PASS (gap=6.0 <= 2L+eps=6.5 -> blocks pruning even at n=1000)
    r9 = verify_paccf_biased_elimination_guard(
        b_m=70.0, n_m=1000, b_j=76.0, n_j=1000, sigma=2.0, L_bias=3.0,
        num_arms=6, delta=0.05, epsilon=0.5,
        claimed_can_prune=False, claimed_u_dist_m=3.397933,
    )
    checks["T09_paccf_biased_elim_pass"] = r9["pass"]

    # 10. PAC-CF Biased Elimination Guard SABOTAGE (naive L=0 falsely prunes at n=1000)
    r10 = verify_paccf_biased_elimination_guard(
        b_m=70.0, n_m=1000, b_j=76.0, n_j=1000, sigma=2.0, L_bias=3.0,
        num_arms=6, delta=0.05, epsilon=0.5,
        claimed_can_prune=True, claimed_u_dist_m=0.397933,
    )
    checks["T10_paccf_naive_l0_sabotage_caught"] = (
        (not r10["pass"])
        and any("PACCF_UDIST_MISMATCH" in e for e in r10["errors"])
        and any("PACCF_PRUNE_VIOLATION" in e for e in r10["errors"])
    )

    # 11. PAC-CF Conformal Frontier Gate PASS (n=20, Q=0.95 -> k_Q=20, tau_Q=8.0, keeps valid cand_C_valid at gap=6.0)
    cal20 = [0.0] * 10 + [2.0] * 5 + [5.0] * 4 + [8.0]
    frontier = {"cand_A_bad1": 82.0, "cand_B_bad2": 80.0, "cand_C_valid": 76.0, "cand_D_far": 70.0}
    r11 = verify_paccf_conformal_frontier_gate(
        cal_scores=cal20, Q=0.95, candidate_scores=frontier, epsilon=0.0,
        claimed_tau_q=8.0, claimed_kept_keys=["cand_A_bad1", "cand_B_bad2", "cand_C_valid"],
    )
    checks["T11_paccf_conformal_frontier_pass"] = r11["pass"]

    # 12. PAC-CF Conformal Frontier Gate SABOTAGE (infeasible rank n=15, Q=0.95 -> k_Q=16>15 claims finite tau=8 & fixed top-2)
    r12 = verify_paccf_conformal_frontier_gate(
        cal_scores=cal20[:15], Q=0.95, candidate_scores=frontier, epsilon=0.0,
        claimed_tau_q=8.0, claimed_kept_keys=["cand_A_bad1", "cand_B_bad2"],
    )
    checks["T12_paccf_infeasible_rank_top2_sabotage_caught"] = (
        (not r12["pass"])
        and any("PACCF_INFEASIBLE_RANK_VIOLATION" in e for e in r12["errors"])
        and any("PACCF_FRONTIER_ADMIT_MISMATCH" in e for e in r12["errors"])
    )

    passed = sum(1 for v in checks.values() if v)
    return {
        "wave": "Wave108_v10.95",
        "pass": passed == len(checks),
        "passed": passed,
        "total": len(checks),
        "checks": checks,
    }


if __name__ == "__main__":
    import json
    res = run_wave108_selftest()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["pass"] else 1)
