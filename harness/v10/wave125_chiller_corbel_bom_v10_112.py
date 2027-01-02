"""
APEX-HERMES v10.112 — Wave 125 Deterministic Verification Guards
================================================================
1. Industrial Refrigeration & Water-Cooled Chillers (AHRI 550/590-2023 / ASHRAE):
   - IPLV.IP / NPLV.IP weighted harmonic mean in kW/ton vs weighted arithmetic mean
     in COP/EER (0.01A + 0.42B + 0.45C + 0.12D), catching Jensen's inequality trap
   - Carnot COP_R in Kelvin, Second-Law efficiency eta_II, first-law condenser
     heat rejection Q_rej = Q_evap*(1 + 1/COP) and GPM_evap / GPM_cond
2. Reinforced Concrete Corbels & Shear-Friction (ACI 318-19 §16.5 & §22.9):
   - Corbel applicability (a_v/d <= 1.0, 0.2*V_u <= N_uc <= V_u), uniform phi=0.75
     across ALL limit states, M_u = V_u*a_v + N_uc*(h-d), exact quadratic A_f,
     primary tension A_sc and closed stirrups A_h >= 0.5*(A_sc - A_n)
   - Shear-friction interface V_n = mu*A_vf*f_y with Table 22.9.4.4 upper caps
     min(0.2*f'_c, 480 + 0.08*f'_c, 1600)*A_c vs min(0.2*f'_c, 800)*A_c
3. Best-of-Majority (Di et al., ICLR 2026, arXiv:2510.03199):
   - Guard 1 (Alg. 3 / Thm. 5.1): Pessimistic frequency filter alpha = 3/(4*C*(x))
     before reward-model calls, blocking reward-hacked hallucinations & empty-set traps
   - Guard 2 (Thm. 4.1, 4.2 & Table 1): Scaling-monotonicity & budget-failure guard
     catching Majority Voting Omega(1) regret trap and BoN sqrt(N*eps_RM^2/k) inflation
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple


# Exact IT-Btu refrigeration conversion constants (AHRI 550/590 / 551/591)
KW_PER_TON_IT: float = 3.51685284
BTU_PER_WH_IT: float = 3.41214163
AHRI_IPLV_WEIGHTS: Tuple[float, float, float, float] = (0.01, 0.42, 0.45, 0.12)

# ACI 318-19 Table 22.9.4.2 base friction coefficients (multiplied by lambda)
ACI318_SHEAR_FRICTION_MU: Dict[str, float] = {
    "monolithic": 1.4,
    "roughened": 1.0,
    "unroughened": 0.6,
    "steel": 0.7,
}


# ---------------------------------------------------------------------------
# Guard 1: AHRI 550/590-2023 Chiller IPLV/NPLV Harmonic-Mean vs Arithmetic-Mean
# ---------------------------------------------------------------------------
def verify_ahri550_chiller_iplv(
    *,
    part_load_values: Sequence[float],
    unit: str = "kw_per_ton",
    weights: Sequence[float] = AHRI_IPLV_WEIGHTS,
    claimed_iplv_kw_per_ton: Optional[float] = None,
    claimed_iplv_eer: Optional[float] = None,
    claimed_iplv_cop: Optional[float] = None,
    rel_tol: float = 0.005,
) -> Dict[str, Any]:
    """
    Verify AHRI 550/590-2023 IPLV.IP / NPLV.IP across 100/75/50/25% load points.
    Catches the silent LLM trap of taking the arithmetic mean of kW/ton (Jensen's
    inequality bias) instead of the mandatory weighted harmonic mean.
    """
    errors: List[str] = []
    if len(part_load_values) != 4 or len(weights) != 4:
        return {"ok": False, "errors": ["Expected exactly 4 part-load points (A, B, C, D) and 4 weights."]}
    if any(v <= 0.0 for v in part_load_values) or any(w < 0.0 for w in weights):
        return {"ok": False, "errors": ["All part-load efficiency values must be > 0 and weights >= 0."]}
    if abs(sum(weights) - 1.0) > 1e-6:
        return {"ok": False, "errors": [f"AHRI weights must sum to 1.0, got {sum(weights):.6f}."]}

    u = unit.lower().strip()
    if u == "kw_per_ton":
        kw_pts = [float(v) for v in part_load_values]
        eer_pts = [12.0 / v for v in kw_pts]
        cop_pts = [KW_PER_TON_IT / v for v in kw_pts]
    elif u == "eer":
        eer_pts = [float(v) for v in part_load_values]
        kw_pts = [12.0 / v for v in eer_pts]
        cop_pts = [v / BTU_PER_WH_IT for v in eer_pts]
    elif u == "cop":
        cop_pts = [float(v) for v in part_load_values]
        kw_pts = [KW_PER_TON_IT / v for v in cop_pts]
        eer_pts = [BTU_PER_WH_IT * v for v in cop_pts]
    else:
        return {"ok": False, "errors": [f"Unsupported unit '{unit}'; expected kw_per_ton|eer|cop."]}

    # Exact AHRI 550/590: harmonic mean for kW/ton, arithmetic mean for EER/COP
    iplv_kw_per_ton = 1.0 / sum(w / v for w, v in zip(weights, kw_pts))
    iplv_eer = sum(w * v for w, v in zip(weights, eer_pts))
    iplv_cop = sum(w * v for w, v in zip(weights, cop_pts))
    trap_arith_kw = sum(w * v for w, v in zip(weights, kw_pts))

    if claimed_iplv_kw_per_ton is not None:
        rel_err = abs(claimed_iplv_kw_per_ton - iplv_kw_per_ton) / iplv_kw_per_ton
        if rel_err > rel_tol:
            trap_note = ""
            if abs(claimed_iplv_kw_per_ton - trap_arith_kw) / trap_arith_kw < 0.002:
                trap_note = " [TRAP: arithmetic mean of kW/ton used instead of AHRI 550/590 harmonic mean!]"
            errors.append(
                f"IPLV (kW/ton) mismatch: claimed={claimed_iplv_kw_per_ton:.6f} vs exact={iplv_kw_per_ton:.6f} "
                f"(rel_err={rel_err*100:.2f}%).{trap_note}"
            )
    if claimed_iplv_eer is not None:
        rel_err = abs(claimed_iplv_eer - iplv_eer) / iplv_eer
        if rel_err > rel_tol:
            errors.append(
                f"IPLV (EER) mismatch: claimed={claimed_iplv_eer:.4f} vs exact={iplv_eer:.4f} "
                f"(rel_err={rel_err*100:.2f}%)."
            )
    if claimed_iplv_cop is not None:
        rel_err = abs(claimed_iplv_cop - iplv_cop) / iplv_cop
        if rel_err > rel_tol:
            errors.append(
                f"IPLV (COP) mismatch: claimed={claimed_iplv_cop:.4f} vs exact={iplv_cop:.4f} "
                f"(rel_err={rel_err*100:.2f}%)."
            )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "iplv_kw_per_ton": iplv_kw_per_ton,
        "iplv_eer": iplv_eer,
        "iplv_cop": iplv_cop,
        "arithmetic_trap_kw_per_ton": trap_arith_kw,
        "jensen_bias_pct": (trap_arith_kw - iplv_kw_per_ton) / iplv_kw_per_ton * 100.0,
    }


# ---------------------------------------------------------------------------
# Guard 2: Chiller Carnot COP (Kelvin) & Condenser Heat Rejection GPM
# ---------------------------------------------------------------------------
def verify_chiller_carnot_condenser_gpm(
    *,
    T_evap_C: float,
    T_cond_C: float,
    COP_actual: float,
    Q_evap_tons: float,
    dT_evap_F: float,
    dT_cond_F: float,
    claimed_COP_carnot: Optional[float] = None,
    claimed_eta_II: Optional[float] = None,
    claimed_Q_rej_tons: Optional[float] = None,
    claimed_GPM_evap: Optional[float] = None,
    claimed_GPM_cond: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify chiller Carnot COP (absolute Kelvin), Second-Law efficiency eta_II,
    first-law condenser heat rejection Q_rej = Q_evap*(1 + 1/COP), and evaporator/
    condenser water flow rates in GPM.
    """
    errors: List[str] = []
    if T_cond_C <= T_evap_C:
        return {"ok": False, "errors": ["T_cond_C must be strictly greater than T_evap_C."]}
    if any(x <= 0.0 for x in (COP_actual, Q_evap_tons, dT_evap_F, dT_cond_F)):
        return {"ok": False, "errors": ["COP_actual, Q_evap_tons, dT_evap_F, dT_cond_F must be > 0."]}

    T_evap_K = T_evap_C + 273.15
    T_cond_K = T_cond_C + 273.15
    COP_carnot = T_evap_K / (T_cond_K - T_evap_K)
    eta_II = COP_actual / COP_carnot

    if eta_II >= 1.0:
        errors.append(
            f"Second-Law violation: COP_actual={COP_actual:.4f} >= COP_carnot={COP_carnot:.4f} "
            f"(eta_II={eta_II:.4f} >= 1.0)."
        )

    Q_evap_kW = Q_evap_tons * KW_PER_TON_IT
    W_comp_tons = Q_evap_tons / COP_actual
    W_comp_kW = Q_evap_kW / COP_actual
    Q_rej_tons = Q_evap_tons * (1.0 + 1.0 / COP_actual)
    Q_rej_kW = Q_rej_tons * KW_PER_TON_IT
    GPM_evap = 24.0 * Q_evap_tons / dT_evap_F
    GPM_cond = 24.0 * Q_rej_tons / dT_cond_F

    if claimed_COP_carnot is not None:
        rel_err = abs(claimed_COP_carnot - COP_carnot) / COP_carnot
        if rel_err > rel_tol:
            c_trap = T_evap_C / (T_cond_C - T_evap_C)
            trap_note = ""
            if abs(claimed_COP_carnot - c_trap) / max(abs(c_trap), 1e-9) < 0.05:
                trap_note = " [TRAP: Celsius used instead of absolute Kelvin in Carnot COP!]"
            errors.append(
                f"COP_carnot mismatch: claimed={claimed_COP_carnot:.4f} vs exact={COP_carnot:.4f}.{trap_note}"
            )
    if claimed_eta_II is not None:
        if abs(claimed_eta_II - eta_II) / eta_II > rel_tol:
            errors.append(f"eta_II mismatch: claimed={claimed_eta_II:.4f} vs exact={eta_II:.4f}.")
    if claimed_Q_rej_tons is not None:
        if abs(claimed_Q_rej_tons - Q_rej_tons) / Q_rej_tons > rel_tol:
            errors.append(
                f"Q_rej_tons mismatch: claimed={claimed_Q_rej_tons:.3f} vs exact={Q_rej_tons:.3f} "
                f"[check Q_rej = Q_evap + W_comp]."
            )
    if claimed_GPM_evap is not None:
        if abs(claimed_GPM_evap - GPM_evap) / GPM_evap > rel_tol:
            errors.append(f"GPM_evap mismatch: claimed={claimed_GPM_evap:.2f} vs exact={GPM_evap:.2f}.")
    if claimed_GPM_cond is not None:
        rel_err = abs(claimed_GPM_cond - GPM_cond) / GPM_cond
        if rel_err > rel_tol:
            gpm_no_comp = 24.0 * Q_evap_tons / dT_cond_F
            trap_note = ""
            if abs(claimed_GPM_cond - gpm_no_comp) / gpm_no_comp < 0.02:
                trap_note = " [TRAP: compressor work W_comp omitted from condenser heat rejection GPM!]"
            errors.append(
                f"GPM_cond mismatch: claimed={claimed_GPM_cond:.2f} vs exact={GPM_cond:.2f}.{trap_note}"
            )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "COP_carnot": COP_carnot,
        "eta_II": eta_II,
        "W_comp_kW": W_comp_kW,
        "Q_rej_tons": Q_rej_tons,
        "Q_rej_kW": Q_rej_kW,
        "GPM_evap": GPM_evap,
        "GPM_cond": GPM_cond,
    }


# ---------------------------------------------------------------------------
# Guard 3: ACI 318-19 §16.5 Reinforced Concrete Corbel / Bracket Design
# ---------------------------------------------------------------------------
def verify_aci318_corbel_design(
    *,
    b_in: float,
    h_in: float,
    d_in: float,
    a_v_in: float,
    fc_psi: float,
    fy_psi: float,
    V_u_kip: float,
    N_uc_kip: float,
    surface_type: str = "monolithic",
    lam: float = 1.0,
    normalweight: bool = True,
    special_tension_provisions: bool = False,
    claimed_M_u_kip_in: Optional[float] = None,
    claimed_A_vf_in2: Optional[float] = None,
    claimed_A_n_in2: Optional[float] = None,
    claimed_A_f_in2: Optional[float] = None,
    claimed_A_sc_in2: Optional[float] = None,
    claimed_A_h_in2: Optional[float] = None,
    claimed_phi_Vn_max_kip: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify ACI 318-19 §16.5 reinforced concrete corbel/bracket design.
    Enforces a_v/d <= 1.0, 0.2*V_u <= N_uc <= V_u, uniform phi = 0.75 across ALL
    limit states (catching the phi=0.90 flexure/tension underdesign trap), exact
    quadratic flexural steel A_f, primary tension steel A_sc, and stirrups A_h.
    """
    errors: List[str] = []
    if any(x <= 0.0 for x in (b_in, h_in, d_in, a_v_in, fc_psi, fy_psi, V_u_kip)) or d_in >= h_in:
        return {"ok": False, "errors": ["Invalid corbel geometry or material parameters (d must be < h and > 0)."]}
    if N_uc_kip < 0.0:
        return {"ok": False, "errors": ["N_uc_kip must be >= 0."]}
    if surface_type not in ACI318_SHEAR_FRICTION_MU:
        return {"ok": False, "errors": [f"Unknown surface_type '{surface_type}'."]}

    if a_v_in / d_in > 1.0 + 1e-9:
        errors.append(f"ACI 318-19 §16.5.1.1 violation: a_v/d = {a_v_in/d_in:.4f} > 1.0.")
    if N_uc_kip > V_u_kip + 1e-9:
        errors.append(f"ACI 318-19 §16.5.1.1 violation: N_uc = {N_uc_kip:.2f} kip > V_u = {V_u_kip:.2f} kip.")
    if not special_tension_provisions and N_uc_kip < 0.2 * V_u_kip - 1e-9:
        errors.append(
            f"ACI 318-19 §16.5.3.4 violation: N_uc = {N_uc_kip:.2f} kip < 0.2*V_u = {0.2*V_u_kip:.2f} kip "
            f"[TRAP: minimum 0.2*V_u horizontal tension omitted!]."
        )

    phi = 0.75  # Mandatory for ALL limit states in corbels (Table 21.2.1)
    lam_eff = min(lam, 1.0) if normalweight else min(lam, 0.85)
    mu = ACI318_SHEAR_FRICTION_MU[surface_type] * lam_eff
    fy_sf = min(fy_psi, 60000.0)

    A_c = b_in * d_in
    if normalweight and surface_type in ("monolithic", "roughened"):
        v_cap_psi = min(0.2 * fc_psi, 480.0 + 0.08 * fc_psi, 1600.0)
    else:
        v_cap_psi = min(0.2 * fc_psi, 800.0)
    V_n_max_kip = v_cap_psi * A_c / 1000.0
    phi_Vn_max_kip = phi * V_n_max_kip

    if V_u_kip > phi_Vn_max_kip + 1e-9:
        errors.append(
            f"Corbel shear capacity exceeded: V_u={V_u_kip:.2f} kip > phi*V_n,max={phi_Vn_max_kip:.2f} kip."
        )

    M_u_kip_in = V_u_kip * a_v_in + N_uc_kip * (h_in - d_in)
    A_vf = (V_u_kip * 1000.0) / (phi * fy_sf * mu)
    A_n = (N_uc_kip * 1000.0) / (phi * fy_psi)

    # Exact flexural quadratic: phi * A_f * fy * (d - A_f*fy/(1.7*fc*b)) = M_u * 1000
    c2 = phi * (fy_psi ** 2) / (1.7 * fc_psi * b_in)
    c1 = phi * fy_psi * d_in
    c0 = M_u_kip_in * 1000.0
    disc = c1 * c1 - 4.0 * c2 * c0
    if disc < 0.0:
        return {"ok": False, "errors": ["Section cannot resist factored moment M_u (negative discriminant)."]}
    A_f = (c1 - math.sqrt(disc)) / (2.0 * c2)

    A_sc_min = 0.04 * (fc_psi / fy_psi) * b_in * d_in
    A_sc = max(A_f + A_n, (2.0 / 3.0) * A_vf + A_n, A_sc_min)
    A_h = 0.5 * (A_sc - A_n)

    def _chk(name: str, claimed: Optional[float], exact: float, hint: str = "") -> None:
        if claimed is None:
            return
        denom = max(abs(exact), 1e-9)
        if abs(claimed - exact) / denom > rel_tol:
            errors.append(f"{name} mismatch: claimed={claimed:.4f} vs exact={exact:.4f}.{hint}")

    _chk("M_u (kip-in)", claimed_M_u_kip_in, M_u_kip_in, " [Check N_uc*(h-d) term]")
    _chk("phi*V_n,max (kip)", claimed_phi_Vn_max_kip, phi_Vn_max_kip)
    _chk("A_vf (in^2)", claimed_A_vf_in2, A_vf)
    _chk("A_n (in^2)", claimed_A_n_in2, A_n, " [TRAP: phi=0.75 required for corbels, not 0.90!]")
    _chk("A_f (in^2)", claimed_A_f_in2, A_f, " [TRAP: phi=0.75 required for corbels, not 0.90!]")
    _chk("A_sc (in^2)", claimed_A_sc_in2, A_sc)
    _chk("A_h (in^2)", claimed_A_h_in2, A_h)

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "M_u_kip_in": M_u_kip_in,
        "V_n_max_kip": V_n_max_kip,
        "phi_Vn_max_kip": phi_Vn_max_kip,
        "A_vf_in2": A_vf,
        "A_n_in2": A_n,
        "A_f_in2": A_f,
        "A_sc_in2": A_sc,
        "A_h_in2": A_h,
    }


# ---------------------------------------------------------------------------
# Guard 4: ACI 318-19 §22.9 Shear-Friction Upper Cap Verification
# ---------------------------------------------------------------------------
def verify_aci318_shear_friction(
    *,
    A_c_in2: float,
    fc_psi: float,
    fy_psi: float,
    A_vf_in2: float,
    surface_type: str = "roughened",
    lam: float = 1.0,
    normalweight: bool = True,
    phi: float = 0.75,
    claimed_Vn_kip: Optional[float] = None,
    claimed_phi_Vn_kip: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify ACI 318-19 §22.9 shear-friction nominal & design capacity, enforcing
    Table 22.9.4.4 upper caps: min(0.2*f'_c, 480+0.08*f'_c, 1600)*A_c for monolithic
    or intentionally roughened normalweight concrete, and min(0.2*f'_c, 800)*A_c
    for all other cases.
    """
    errors: List[str] = []
    if any(x <= 0.0 for x in (A_c_in2, fc_psi, fy_psi, A_vf_in2, phi)):
        return {"ok": False, "errors": ["All shear-friction inputs must be strictly positive."]}
    if surface_type not in ACI318_SHEAR_FRICTION_MU:
        return {"ok": False, "errors": [f"Unknown surface_type '{surface_type}'."]}

    lam_eff = min(lam, 1.0) if normalweight else min(lam, 0.85)
    mu = ACI318_SHEAR_FRICTION_MU[surface_type] * lam_eff
    fy_eff = min(fy_psi, 60000.0)

    Vn_uncapped_kip = mu * A_vf_in2 * fy_eff / 1000.0
    if normalweight and surface_type in ("monolithic", "roughened"):
        v_cap_psi = min(0.2 * fc_psi, 480.0 + 0.08 * fc_psi, 1600.0)
    else:
        v_cap_psi = min(0.2 * fc_psi, 800.0)
    Vn_max_kip = v_cap_psi * A_c_in2 / 1000.0
    Vn_kip = min(Vn_uncapped_kip, Vn_max_kip)
    phi_Vn_kip = phi * Vn_kip

    if claimed_Vn_kip is not None:
        if abs(claimed_Vn_kip - Vn_kip) / Vn_kip > rel_tol:
            errors.append(
                f"Shear-friction V_n mismatch: claimed={claimed_Vn_kip:.2f} kip vs exact={Vn_kip:.2f} kip "
                f"(uncapped={Vn_uncapped_kip:.2f}, Table 22.9.4.4 cap={Vn_max_kip:.2f} @ {v_cap_psi:.1f} psi)."
            )
    if claimed_phi_Vn_kip is not None:
        if abs(claimed_phi_Vn_kip - phi_Vn_kip) / phi_Vn_kip > rel_tol:
            errors.append(
                f"Shear-friction phi*V_n mismatch: claimed={claimed_phi_Vn_kip:.2f} kip vs exact={phi_Vn_kip:.2f} kip."
            )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "mu": mu,
        "v_cap_psi": v_cap_psi,
        "Vn_uncapped_kip": Vn_uncapped_kip,
        "Vn_max_kip": Vn_max_kip,
        "Vn_kip": Vn_kip,
        "phi_Vn_kip": phi_Vn_kip,
        "cap_governed": Vn_uncapped_kip > Vn_max_kip,
    }


# ---------------------------------------------------------------------------
# Guard 5: BoM (arXiv:2510.03199, ICLR 2026) Pessimistic Frequency-Filter Gate
# ---------------------------------------------------------------------------
def verify_bom_frequency_filter(
    *,
    counts: Mapping[str, int],
    reward_scores: Mapping[str, float],
    C_star: float,
    k: int = 1,
    claimed_top_k: Optional[Sequence[str]] = None,
    claimed_verifier_calls_saved: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Best-of-Majority (Di et al., ICLR 2026, arXiv:2510.03199, Algorithm 3 & Thm. 5.1):
    Filters candidates by empirical frequency >= alpha = 3 / (4 * C_star) BEFORE
    querying the reward model/verifier, preventing reward-hacked low-frequency
    hallucinations while flagging empty-candidate-set traps (misspecified C_star).
    """
    errors: List[str] = []
    if not counts or C_star <= 0.0 or k < 1:
        return {"ok": False, "errors": ["Invalid BoM inputs (empty counts, C_star <= 0, or k < 1)."]}
    N = sum(int(c) for c in counts.values())
    if N <= 0 or any(int(c) < 0 for c in counts.values()):
        return {"ok": False, "errors": ["Response counts must be non-negative and sum to > 0."]}

    alpha = 3.0 / (4.0 * C_star)
    freqs = {y: int(c) / N for y, c in counts.items()}
    survivors = [y for y, f in freqs.items() if f >= alpha - 1e-12]
    pruned = [y for y, f in freqs.items() if f < alpha - 1e-12]
    verifier_calls_saved = len(pruned)

    if len(survivors) == 0:
        errors.append(
            f"FAIL_EMPTY_CANDIDATE_SET: alpha={alpha:.4f} (C_star={C_star:.2f}) pruned all "
            f"{len(counts)} candidates (max freq={max(freqs.values()):.4f}). Widen C_star!"
        )
        bom_top_k: List[str] = []
    else:
        missing_r = [y for y in survivors if y not in reward_scores]
        if missing_r:
            return {"ok": False, "errors": [f"Missing reward scores for survivors: {missing_r}."]}
        bom_top_k = sorted(survivors, key=lambda y: (-float(reward_scores[y]), y))[:k]

    if claimed_top_k is not None and list(claimed_top_k) != bom_top_k:
        errors.append(
            f"BoM Top-{k} mismatch: claimed={list(claimed_top_k)} vs exact={bom_top_k} "
            f"[TRAP: naive BoN selected pruned low-frequency hallucination!]."
        )
    if claimed_verifier_calls_saved is not None and claimed_verifier_calls_saved != verifier_calls_saved:
        errors.append(
            f"Verifier calls saved mismatch: claimed={claimed_verifier_calls_saved} vs exact={verifier_calls_saved}."
        )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "N": N,
        "alpha": alpha,
        "survivors": survivors,
        "pruned": pruned,
        "bom_top_k": bom_top_k,
        "verifier_calls_saved": verifier_calls_saved,
    }


# ---------------------------------------------------------------------------
# Guard 6: BoM (arXiv:2510.03199, ICLR 2026) Scaling-Monotonicity & Budget Guard
# ---------------------------------------------------------------------------
def verify_bom_scaling_budget(
    *,
    N: int,
    k: int,
    C_star: float,
    eps_rm: float,
    eps_opt: float = 0.02,
    w_ratio: float = 2.0,
    chosen_strategy: str = "bom",
    claimed_bon_lb: Optional[float] = None,
    claimed_bom_ub: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Best-of-Majority (Di et al., ICLR 2026, arXiv:2510.03199, Thms. 4.1, 4.2 & Table 1):
    Detects (a) Majority Voting constant-regret trap (C* >= 1 + 2k*w(1)/w(1/2) and
    N >= 9*C**ln(2k+2)), (b) BoN under-budget trap (N <= C*), and (c) BoN
    reward-hacking saturation min(1, sqrt(N*eps_RM^2/k)) vs scaling-monotonic BoM.
    """
    errors: List[str] = []
    if N < 1 or k < 1 or C_star <= 0.0 or eps_rm < 0.0 or eps_opt < 0.0 or w_ratio <= 0.0:
        return {"ok": False, "errors": ["Invalid scaling budget parameters."]}

    mv_c_thresh = 1.0 + 2.0 * k * w_ratio
    mv_c_cond = C_star >= mv_c_thresh
    mv_n_thresh = 9.0 * C_star * math.log(2.0 * k + 2.0)
    mv_constant_regret_trap = mv_c_cond and (N >= mv_n_thresh)

    bon_under_budget = N <= C_star
    bon_lb = 1.0 if bon_under_budget else min(1.0, math.sqrt(N * (eps_rm ** 2) / k))
    bom_ub = eps_opt + math.sqrt((eps_rm ** 2) * C_star / k)
    bon_inflation = math.sqrt(N / C_star) if N > C_star else 1.0

    strat = chosen_strategy.lower().strip()
    if strat in ("mv", "majority", "majority_voting") and mv_constant_regret_trap:
        errors.append(
            f"Majority Voting Omega(1) constant-regret trap triggered (Thm. 4.1): "
            f"C_star={C_star:.2f} >= {mv_c_thresh:.2f} and N={N} >= {mv_n_thresh:.2f}."
        )
    if strat in ("bon", "best_of_n"):
        if bon_under_budget:
            errors.append(f"BoN under-budget trap (Thm. 4.2): N={N} <= C_star={C_star:.2f} -> Omega(1) regret.")
        elif bon_lb >= 1.0 - 1e-12:
            errors.append(
                f"BoN reward-hacking saturation (Thm. 4.2): bon_lb=1.0000 "
                f"(inflation={bon_inflation:.2f}x vs BoM ub={bom_ub:.4f}). Switch to BoM!"
            )

    if claimed_bon_lb is not None and abs(claimed_bon_lb - bon_lb) > rel_tol:
        errors.append(f"BoN lower bound mismatch: claimed={claimed_bon_lb:.4f} vs exact={bon_lb:.4f}.")
    if claimed_bom_ub is not None and abs(claimed_bom_ub - bom_ub) > rel_tol:
        errors.append(f"BoM upper bound mismatch: claimed={claimed_bom_ub:.4f} vs exact={bom_ub:.4f}.")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "mv_c_threshold": mv_c_thresh,
        "mv_n_threshold": mv_n_thresh,
        "mv_constant_regret_trap": mv_constant_regret_trap,
        "bon_under_budget_trap": bon_under_budget,
        "bon_lb_proxy": bon_lb,
        "bom_ub_proxy": bom_ub,
        "bon_inflation_vs_bom": bon_inflation,
    }


# ---------------------------------------------------------------------------
# Self-Test Suite (12 assertions: 6 PASS + 6 Silent-Trap FAIL)
# ---------------------------------------------------------------------------
def run_wave125_selftest() -> Dict[str, Any]:
    # 1. AHRI 550/590 Chiller IPLV (500-ton centrifugal)
    r1_pass = verify_ahri550_chiller_iplv(
        part_load_values=(0.580, 0.480, 0.410, 0.520),
        unit="kw_per_ton",
        claimed_iplv_kw_per_ton=0.450335,
        claimed_iplv_eer=26.6469,
        claimed_iplv_cop=7.8094,
    )
    assert r1_pass["ok"], f"G1 PASS failed: {r1_pass}"
    r1_fail = verify_ahri550_chiller_iplv(
        part_load_values=(0.580, 0.480, 0.410, 0.520),
        unit="kw_per_ton",
        claimed_iplv_kw_per_ton=0.454300,  # Jensen arithmetic-mean trap (+0.8806%)
    )
    assert not r1_fail["ok"] and "harmonic mean" in " ".join(r1_fail["errors"]), f"G1 FAIL missed: {r1_fail}"

    # 2. Chiller Carnot COP & Condenser Heat Rejection GPM
    r2_pass = verify_chiller_carnot_condenser_gpm(
        T_evap_C=4.0, T_cond_C=35.0, COP_actual=5.5,
        Q_evap_tons=400.0, dT_evap_F=10.0, dT_cond_F=10.0,
        claimed_COP_carnot=8.9403, claimed_eta_II=0.6152,
        claimed_Q_rej_tons=472.727, claimed_GPM_evap=960.0, claimed_GPM_cond=1134.55,
    )
    assert r2_pass["ok"], f"G2 PASS failed: {r2_pass}"
    r2_fail = verify_chiller_carnot_condenser_gpm(
        T_evap_C=4.0, T_cond_C=35.0, COP_actual=5.5,
        Q_evap_tons=400.0, dT_evap_F=10.0, dT_cond_F=10.0,
        claimed_COP_carnot=0.1290,  # Celsius trap (-98.56%)
        claimed_GPM_cond=960.0,     # Omitted W_comp trap (-15.38%)
    )
    assert not r2_fail["ok"] and len(r2_fail["errors"]) >= 2, f"G2 FAIL missed: {r2_fail}"

    # 3. ACI 318-19 §16.5 Monolithic Normalweight Corbel
    r3_pass = verify_aci318_corbel_design(
        b_in=14.0, h_in=20.0, d_in=18.0, a_v_in=6.0,
        fc_psi=5000.0, fy_psi=60000.0, V_u_kip=110.0, N_uc_kip=25.0,
        surface_type="monolithic",
        claimed_M_u_kip_in=710.0, claimed_phi_Vn_max_kip=166.32,
        claimed_A_vf_in2=1.7460, claimed_A_n_in2=0.5556,
        claimed_A_f_in2=0.8992, claimed_A_sc_in2=1.7196, claimed_A_h_in2=0.5820,
    )
    assert r3_pass["ok"], f"G3 PASS failed: {r3_pass}"
    r3_fail = verify_aci318_corbel_design(
        b_in=14.0, h_in=20.0, d_in=18.0, a_v_in=6.0,
        fc_psi=5000.0, fy_psi=60000.0, V_u_kip=110.0, N_uc_kip=25.0,
        surface_type="monolithic",
        claimed_A_n_in2=0.4630,  # phi=0.90 trap (-16.67%)
        claimed_A_f_in2=0.7460,  # phi=0.90 trap (-17.03%)
    )
    assert not r3_fail["ok"] and len(r3_fail["errors"]) >= 2, f"G3 FAIL missed: {r3_fail}"

    # 4. ACI 318-19 §22.9 Shear-Friction Upper Cap
    r4_pass = verify_aci318_shear_friction(
        A_c_in2=180.0, fc_psi=6000.0, fy_psi=60000.0, A_vf_in2=4.0,
        surface_type="roughened", claimed_Vn_kip=172.80, claimed_phi_Vn_kip=129.60,
    )
    assert r4_pass["ok"] and r4_pass["cap_governed"], f"G4 PASS failed: {r4_pass}"
    r4_fail = verify_aci318_shear_friction(
        A_c_in2=180.0, fc_psi=6000.0, fy_psi=60000.0, A_vf_in2=4.0,
        surface_type="roughened", claimed_Vn_kip=216.00,  # Ignored (480+0.08*f'c) cap (+25%)
    )
    assert not r4_fail["ok"], f"G4 FAIL missed: {r4_fail}"

    # 5. BoM (arXiv:2510.03199) Pessimistic Frequency-Filter Gate
    r5_pass = verify_bom_frequency_filter(
        counts={"y_star": 10, "y_common_wrong": 14, "y_alt": 6, "y_halluc_1": 1, "y_halluc_2": 1},
        reward_scores={"y_star": 0.92, "y_common_wrong": 0.78, "y_alt": 0.65, "y_halluc_1": 0.99, "y_halluc_2": 0.97},
        C_star=4.0, k=2,
        claimed_top_k=["y_star", "y_common_wrong"], claimed_verifier_calls_saved=2,
    )
    assert r5_pass["ok"], f"G5 PASS failed: {r5_pass}"
    r5_fail = verify_bom_frequency_filter(
        counts={"y_a": 3, "y_b": 3, "y_c": 3, "y_d": 3, "y_e": 4},
        reward_scores={"y_a": 0.8, "y_b": 0.7, "y_c": 0.6, "y_d": 0.5, "y_e": 0.9},
        C_star=2.0, k=1,  # Underestimated C_star -> empty candidate set
    )
    assert not r5_fail["ok"] and "FAIL_EMPTY_CANDIDATE_SET" in " ".join(r5_fail["errors"]), f"G5 FAIL missed: {r5_fail}"

    # 6. BoM (arXiv:2510.03199) Scaling-Monotonicity & Budget-Failure Guard
    r6_pass = verify_bom_scaling_budget(
        N=16, k=2, C_star=10.0, eps_rm=0.10, eps_opt=0.02, w_ratio=2.0,
        chosen_strategy="bom", claimed_bon_lb=0.2828, claimed_bom_ub=0.2436,
    )
    assert r6_pass["ok"] and not r6_pass["mv_constant_regret_trap"], f"G6 PASS failed: {r6_pass}"
    r6_fail = verify_bom_scaling_budget(
        N=256, k=2, C_star=10.0, eps_rm=0.10, eps_opt=0.02, w_ratio=2.0,
        chosen_strategy="bon",  # Saturated reward-hacking (5.06x inflation vs BoM)
    )
    assert not r6_fail["ok"] and r6_fail["mv_constant_regret_trap"], f"G6 FAIL missed: {r6_fail}"

    return {
        "wave": 125,
        "version": "v10.112",
        "passed": True,
        "tests": 12,
        "guards": [
            "verify_ahri550_chiller_iplv",
            "verify_chiller_carnot_condenser_gpm",
            "verify_aci318_corbel_design",
            "verify_aci318_shear_friction",
            "verify_bom_frequency_filter",
            "verify_bom_scaling_budget",
        ],
    }


if __name__ == "__main__":
    res = run_wave125_selftest()
    print(f"WAVE 125 (v10.112) SELFTEST PASSED: {res['tests']}/12 checks OK")
