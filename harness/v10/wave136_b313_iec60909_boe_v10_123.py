"""APEX-HERMES v10.123 — Wave 136 Deterministic Engineering & Verification Guards.

Pure-Python stdlib guards (zero external dependencies) covering:
1. ASME B31.3 Process Piping (§304.1.2 internal pressure wall thickness with
   Table 304.1.1 temperature-dependent Y, weld quality E, W, corrosion c,
   12.5% mill undertolerance; §302.3.5 / §319.4.4 displacement stress range
   S_A standard/liberalized with B31.3-2020 & B31.3-2022+ cycle factor f).
2. IEC 60909-0:2026 & IEEE C37.010-2016 Three-Phase Short-Circuit & Breaker
   Asymmetry (voltage factor c_max, transformer correction K_T, I''_k, peak
   factor kappa = 1.02 + 0.98*exp(-3R/X), i_p, DC decay tau_dc, I_asym(t) vs
   standard 45 ms breaker test basis).
3. Best-of-Evidence (arXiv:2607.20950v1, Zhang et al., Jul 2026) — Signed
   Factor Reuse R_eff, Logit-Kappa Discrimination Weighting & EVSI/Cost Gate
   (Eq. 10-13, 24) and Corollary A.10 Residual Capacity Ceiling + Eq. (66)
   Denominator-Integrity Guard.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence


# ---------------------------------------------------------------------------
# 1. ASME B31.3 §304.1.2 — Internal Pressure Wall Thickness & Mill Tolerance
# ---------------------------------------------------------------------------
_B313_Y_TABLE_F: Dict[str, List[tuple]] = {
    "ferritic": [(900.0, 0.4), (950.0, 0.5), (1000.0, 0.7)],
    "austenitic": [(1050.0, 0.4), (1100.0, 0.5), (1150.0, 0.7)],
    "nickel": [(1150.0, 0.4), (1200.0, 0.5), (1250.0, 0.7)],
    "other_ductile": [(900.0, 0.4), (1250.0, 0.4)],
    "cast_iron": [(900.0, 0.0), (1250.0, 0.0)],
}


def _b313_lookup_Y(material: str, temp_f: float) -> float:
    pts = _B313_Y_TABLE_F.get(material, _B313_Y_TABLE_F["ferritic"])
    if temp_f <= pts[0][0]:
        return pts[0][1]
    if temp_f >= pts[-1][0]:
        return pts[-1][1]
    for (t0, y0), (t1, y1) in zip(pts, pts[1:]):
        if t0 <= temp_f <= t1:
            return y0 + (y1 - y0) * (temp_f - t0) / (t1 - t0)
    return pts[-1][1]


def guard_asme_b313_wall_thickness(
    P_psig: float,
    D_in: float,
    S_psi: float,
    E: float,
    *,
    W: float = 1.0,
    c_in: float = 0.0,
    material: str = "ferritic",
    temp_f: float = 400.0,
    mill_tol_frac: float = 0.125,
    selected_t_nom_in: Optional[float] = None,
    claimed_t_in: Optional[float] = None,
    claimed_t_nom_req_in: Optional[float] = None,
    is_erw: bool = False,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Deterministic ASME B31.3 §304.1.2 straight-pipe thickness guard."""
    issues: List[str] = []
    if min(D_in, S_psi, E, W) <= 0.0 or P_psig < 0.0 or c_in < 0.0 or not (0.0 <= mill_tol_frac < 0.5):
        return {"ok": False, "issues": ["invalid_b313_wall_inputs"]}

    if is_erw and E > 0.85 + 1e-9:
        issues.append(
            f"b313_erw_E_omission_trap: ERW pipe requires Table A-1B/A-3 E=0.85 (got E={E:.2f})"
        )

    Y = _b313_lookup_Y(material, temp_f)
    t_design = (P_psig * D_in) / (2.0 * (S_psi * E * W + P_psig * Y))
    t_m = t_design + c_in
    t_nom_req = t_m / (1.0 - mill_tol_frac)

    thin_wall_ok = (t_design < D_in / 6.0) and (P_psig / (S_psi * E * W) <= 0.385 + 1e-12)
    if not thin_wall_ok:
        issues.append(
            f"b313_heavy_wall_limit_exceeded: t={t_design:.4f} vs D/6={D_in/6.0:.4f}, P/(SEW)={P_psig/(S_psi*E*W):.4f} > 0.385"
        )

    delivered_min = None
    if selected_t_nom_in is not None:
        delivered_min = selected_t_nom_in * (1.0 - mill_tol_frac)
        if delivered_min < t_m - 1e-9:
            if selected_t_nom_in >= t_m:
                issues.append(
                    f"b313_mill_undertolerance_trap: selected t_nom={selected_t_nom_in:.4f} in >= t_m={t_m:.4f} in, but delivered min {delivered_min:.4f} in < t_m (need t_nom >= {t_nom_req:.4f} in)"
                )
            else:
                issues.append(
                    f"b313_wall_undersized: selected t_nom={selected_t_nom_in:.4f} in < t_nom_req={t_nom_req:.4f} in"
                )

    if claimed_t_in is not None:
        if abs(claimed_t_in - t_design) / max(t_design, 1e-9) > rel_tol:
            t_no_Y = (P_psig * D_in) / (2.0 * S_psi * E * W)
            if abs(claimed_t_in - t_no_Y) / max(t_no_Y, 1e-9) < 0.015:
                issues.append(
                    f"b313_omitted_Y_trap: claimed t={claimed_t_in:.5f} in omitted Y={Y:.2f} (true t={t_design:.5f} in)"
                )
            else:
                issues.append(
                    f"b313_t_design_mismatch: claimed={claimed_t_in:.5f} vs true={t_design:.5f} in"
                )

    if claimed_t_nom_req_in is not None:
        if abs(claimed_t_nom_req_in - t_nom_req) / max(t_nom_req, 1e-9) > rel_tol:
            if abs(claimed_t_nom_req_in - t_m) / max(t_m, 1e-9) < 0.015:
                issues.append(
                    f"b313_omitted_12_5pct_mill_tol_trap: claimed t_nom_req={claimed_t_nom_req_in:.5f} in omitted /(1-{mill_tol_frac:.3f}) (true={t_nom_req:.5f} in)"
                )
            else:
                issues.append(
                    f"b313_t_nom_req_mismatch: claimed={claimed_t_nom_req_in:.5f} vs true={t_nom_req:.5f} in"
                )

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "Y": Y,
        "t_design_in": t_design,
        "t_m_in": t_m,
        "t_nom_req_in": t_nom_req,
        "delivered_min_in": delivered_min,
        "thin_wall_ok": thin_wall_ok,
    }


# ---------------------------------------------------------------------------
# 2. ASME B31.3 §302.3.5 / §319.4.4 — Displacement Stress Range S_A & Factor f
# ---------------------------------------------------------------------------
def guard_asme_b313_displacement_stress(
    S_c_psi: float,
    S_h_psi: float,
    N_cycles: float,
    S_E_psi: float,
    *,
    S_L_psi: Optional[float] = None,
    use_liberalized: bool = False,
    edition: str = "2020",
    f_max: float = 1.0,
    claimed_S_A_psi: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Deterministic ASME B31.3 §302.3.5(d) S_A and cycle-reduction f guard."""
    issues: List[str] = []
    if min(S_c_psi, S_h_psi, N_cycles) <= 0.0 or S_E_psi < 0.0 or f_max <= 0.0:
        return {"ok": False, "issues": ["invalid_b313_displacement_inputs"]}

    if edition in ("2022", "2024", "2022+"):
        f_raw = 20.0 * (N_cycles ** (-0.333))
    else:
        f_raw = 6.0 * (N_cycles ** (-0.2))
    f = max(0.15, min(f_max, f_raw))

    S_A_std = f * (1.25 * S_c_psi + 0.25 * S_h_psi)
    S_A_lib: Optional[float] = None
    if S_L_psi is not None:
        if S_L_psi > S_h_psi + 1e-9:
            issues.append(
                f"b313_sustained_stress_exceeds_Sh: S_L={S_L_psi:.1f} psi > S_h={S_h_psi:.1f} psi"
            )
        S_A_lib = f * (1.25 * (S_c_psi + S_h_psi) - S_L_psi)

    if use_liberalized:
        if S_L_psi is None or S_L_psi > S_h_psi:
            return {"ok": False, "issues": ["b313_liberalized_SA_requires_valid_SL_le_Sh"]}
        S_A = S_A_lib if S_A_lib is not None else S_A_std
    else:
        S_A = S_A_std

    utilization = S_E_psi / max(S_A, 1e-9)
    if S_E_psi > S_A + 1e-9:
        issues.append(
            f"b313_displacement_stress_exceeds_SA: S_E={S_E_psi:.1f} psi > S_A={S_A:.1f} psi (ratio={utilization:.3f}, f={f:.4f})"
        )

    if claimed_S_A_psi is not None:
        if abs(claimed_S_A_psi - S_A) / max(S_A, 1e-9) > rel_tol:
            unreduced = S_A / max(f, 1e-9)
            if f < 0.98 and abs(claimed_S_A_psi - unreduced) / max(unreduced, 1e-9) < 0.015:
                issues.append(
                    f"b313_omitted_cycle_factor_f_trap: claimed S_A={claimed_S_A_psi:.1f} psi omitted f={f:.4f} (true S_A={S_A:.1f} psi)"
                )
            else:
                issues.append(
                    f"b313_SA_mismatch: claimed={claimed_S_A_psi:.1f} vs true={S_A:.1f} psi"
                )

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "edition": edition,
        "f": f,
        "S_A_std_psi": S_A_std,
        "S_A_lib_psi": S_A_lib,
        "S_A_psi": S_A,
        "utilization": utilization,
    }


# ---------------------------------------------------------------------------
# 3. IEC 60909-0:2026 — Symmetrical Short-Circuit Current I''_k & Factor K_T
# ---------------------------------------------------------------------------
def guard_iec60909_symmetrical_fault(
    U_n_kV: float,
    U_nQ_kV: float,
    S_kQ_MVA: float,
    S_rT_MVA: float,
    u_k_pct: float,
    u_R_pct: float,
    *,
    c_max: Optional[float] = None,
    RQ_over_XQ: float = 0.1,
    breaker_Isc_kA: Optional[float] = None,
    claimed_Ik_kA: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Deterministic IEC 60909-0:2026 I''_k and transformer K_T guard."""
    issues: List[str] = []
    if min(U_n_kV, U_nQ_kV, S_kQ_MVA, S_rT_MVA, u_k_pct) <= 0.0 or u_R_pct < 0.0 or u_R_pct >= u_k_pct:
        return {"ok": False, "issues": ["invalid_iec60909_inputs"]}

    c = c_max if c_max is not None else (1.10 if U_n_kV > 1.0 else 1.05)
    t_r = U_nQ_kV / U_n_kV

    # Network equivalent Z_Q referred to secondary bus
    Z_Q_hv = (c * (U_nQ_kV ** 2)) / S_kQ_MVA
    Z_Q = Z_Q_hv / (t_r ** 2)
    X_Q = Z_Q / math.sqrt(1.0 + RQ_over_XQ ** 2)
    R_Q = RQ_over_XQ * X_Q

    # Two-winding transformer impedance & IEC 60909 K_T correction
    Z_base_T = (U_n_kV ** 2) / S_rT_MVA
    Z_T = (u_k_pct / 100.0) * Z_base_T
    R_T = (u_R_pct / 100.0) * Z_base_T
    X_T = math.sqrt(max(0.0, Z_T ** 2 - R_T ** 2))
    x_T = X_T / Z_base_T
    K_T = (0.95 * c) / (1.0 + 0.6 * x_T)

    R_TK = K_T * R_T
    X_TK = K_T * X_T
    R_k = R_Q + R_TK
    X_k = X_Q + X_TK
    Z_k = math.hypot(R_k, X_k)
    I_k_kA = (c * U_n_kV) / (math.sqrt(3.0) * Z_k)

    # Diagnostic trap values
    I_k_no_c_num = (1.0 * U_n_kV) / (math.sqrt(3.0) * Z_k)
    Z_k_no_KT = math.hypot(R_Q + R_T, X_Q + X_T)
    I_k_no_KT = (c * U_n_kV) / (math.sqrt(3.0) * Z_k_no_KT)

    if breaker_Isc_kA is not None and I_k_kA > breaker_Isc_kA + 1e-9:
        issues.append(
            f"iec60909_sym_breaker_exceeded: I''_k={I_k_kA:.4f} kA > breaker_Isc={breaker_Isc_kA:.4f} kA"
        )

    if claimed_Ik_kA is not None:
        if abs(claimed_Ik_kA - I_k_kA) / max(I_k_kA, 1e-9) > rel_tol:
            if abs(claimed_Ik_kA - I_k_no_c_num) / max(I_k_no_c_num, 1e-9) < 0.02:
                issues.append(
                    f"iec60909_omitted_cmax_trap: claimed I''_k={claimed_Ik_kA:.4f} kA omitted c_max={c:.2f} (true={I_k_kA:.4f} kA)"
                )
            elif abs(claimed_Ik_kA - I_k_no_KT) / max(I_k_no_KT, 1e-9) < 0.005:
                issues.append(
                    f"iec60909_omitted_KT_trap: claimed I''_k={claimed_Ik_kA:.4f} kA omitted K_T={K_T:.5f} (true={I_k_kA:.4f} kA)"
                )
            else:
                issues.append(
                    f"iec60909_Ik_mismatch: claimed={claimed_Ik_kA:.4f} vs true={I_k_kA:.4f} kA"
                )

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "c_max": c,
        "K_T": K_T,
        "R_k_ohm": R_k,
        "X_k_ohm": X_k,
        "Z_k_ohm": Z_k,
        "R_over_X": R_k / max(X_k, 1e-12),
        "X_over_R": X_k / max(R_k, 1e-12),
        "I_k_kA": I_k_kA,
    }


# ---------------------------------------------------------------------------
# 4. IEC 60909-0 / IEEE C37.010 — Peak i_p, DC Decay & Asymmetrical Breaking
# ---------------------------------------------------------------------------
def guard_iec60909_peak_and_asymmetry(
    I_k_kA: float,
    X_over_R: float,
    freq_hz: float,
    t_break_s: float,
    *,
    breaker_Isc_kA: Optional[float] = None,
    breaker_ip_kA: Optional[float] = None,
    tau_dc_std_s: float = 0.045,
    claimed_ip_kA: Optional[float] = None,
    claimed_Iasym_kA: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Deterministic IEC 60909-0 peak factor kappa & IEEE C37.010 asymmetry guard."""
    issues: List[str] = []
    if min(I_k_kA, X_over_R, freq_hz, t_break_s, tau_dc_std_s) <= 0.0:
        return {"ok": False, "issues": ["invalid_iec60909_peak_inputs"]}

    R_over_X = 1.0 / X_over_R
    kappa = 1.02 + 0.98 * math.exp(-3.0 * R_over_X)
    i_p_kA = kappa * math.sqrt(2.0) * I_k_kA

    tau_dc_s = X_over_R / (2.0 * math.pi * freq_hz)
    dc_frac = math.exp(-t_break_s / tau_dc_s)
    i_dc_kA = math.sqrt(2.0) * I_k_kA * dc_frac
    I_asym_kA = I_k_kA * math.sqrt(1.0 + 2.0 * (dc_frac ** 2))

    I_asym_cap_kA: Optional[float] = None
    if breaker_ip_kA is not None and i_p_kA > breaker_ip_kA + 1e-9:
        issues.append(
            f"iec60909_peak_making_exceeded: i_p={i_p_kA:.4f} kA > breaker_ip={breaker_ip_kA:.4f} kA (kappa={kappa:.5f})"
        )
    if breaker_Isc_kA is not None:
        std_dc_frac = math.exp(-t_break_s / tau_dc_std_s)
        I_asym_cap_kA = breaker_Isc_kA * math.sqrt(1.0 + 2.0 * (std_dc_frac ** 2))
        if I_asym_kA > I_asym_cap_kA + 1e-9:
            issues.append(
                f"ieee_c37010_asym_breaking_exceeded: I_asym={I_asym_kA:.4f} kA > cap={I_asym_cap_kA:.4f} kA (tau_dc={tau_dc_s*1e3:.2f} ms vs std {tau_dc_std_s*1e3:.1f} ms)"
            )

    if claimed_ip_kA is not None:
        if abs(claimed_ip_kA - i_p_kA) / max(i_p_kA, 1e-9) > rel_tol:
            no_kappa_ip = math.sqrt(2.0) * I_k_kA
            if abs(claimed_ip_kA - no_kappa_ip) / max(no_kappa_ip, 1e-9) < 0.02:
                issues.append(
                    f"iec60909_omitted_kappa_trap: claimed i_p={claimed_ip_kA:.4f} kA omitted kappa={kappa:.5f} (true i_p={i_p_kA:.4f} kA, -45%+ error)"
                )
            else:
                issues.append(
                    f"iec60909_ip_mismatch: claimed={claimed_ip_kA:.4f} vs true={i_p_kA:.4f} kA"
                )

    if claimed_Iasym_kA is not None:
        if abs(claimed_Iasym_kA - I_asym_kA) / max(I_asym_kA, 1e-9) > rel_tol:
            alt_f = 60.0 if abs(freq_hz - 50.0) < 1.0 else 50.0
            alt_tau = X_over_R / (2.0 * math.pi * alt_f)
            alt_Iasym = I_k_kA * math.sqrt(1.0 + 2.0 * math.exp(-2.0 * t_break_s / alt_tau))
            if abs(claimed_Iasym_kA - alt_Iasym) / max(alt_Iasym, 1e-9) < 0.015:
                issues.append(
                    f"iec60909_50hz_60hz_swap_trap: claimed I_asym={claimed_Iasym_kA:.4f} kA used {alt_f:.0f} Hz instead of {freq_hz:.0f} Hz (true={I_asym_kA:.4f} kA)"
                )
            elif abs(claimed_Iasym_kA - I_k_kA) / max(I_k_kA, 1e-9) < 0.015:
                issues.append(
                    f"iec60909_omitted_dc_asymmetry_trap: claimed I_asym={claimed_Iasym_kA:.4f} kA used symmetrical I''_k (true I_asym={I_asym_kA:.4f} kA)"
                )
            else:
                issues.append(
                    f"iec60909_Iasym_mismatch: claimed={claimed_Iasym_kA:.4f} vs true={I_asym_kA:.4f} kA"
                )

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "kappa": kappa,
        "i_p_kA": i_p_kA,
        "tau_dc_ms": tau_dc_s * 1e3,
        "dc_pct": dc_frac * 100.0,
        "i_dc_kA": i_dc_kA,
        "I_asym_kA": I_asym_kA,
        "I_asym_cap_kA": I_asym_cap_kA,
    }


# ---------------------------------------------------------------------------
# 5. Best-of-Evidence (arXiv:2607.20950v1) — Signed Reuse & EVSI/Cost Gate
# ---------------------------------------------------------------------------
def _logit(p: float) -> float:
    p_c = min(1.0 - 1e-12, max(1e-12, p))
    return math.log(p_c / (1.0 - p_c))


def _sigmoid(x: float) -> float:
    if x >= 0.0:
        e = math.exp(-x)
        return 1.0 / (1.0 + e)
    e = math.exp(x)
    return e / (1.0 + e)


def guard_boe_evsi_selector(
    prior_scores: Sequence[float],
    factor_b: Sequence[int],
    kappa: float,
    cost: float,
    *,
    eta: float = 0.01,
    weights_diag: Optional[Sequence[float]] = None,
    p_confirm: float = 0.5,
    observed_outcome: Optional[int] = None,
) -> Dict[str, Any]:
    """Deterministic BoE (arXiv:2607.20950v1) Eq. 10-13, 24 selector guard.

    - Computes signed logit weight wt = logit(kappa) (auto-reverses kappa < 0.5).
    - Computes mean-centered decision-effective signed reuse R_eff(j; h) = b^T W_h b
      blocking zero-contrast common-mode factors (b = [+1, ..., +1]).
    - Computes plug-in EVSI_sel(e)/c(e) vs stopping threshold eta.
    """
    issues: List[str] = []
    K = len(prior_scores)
    if K < 2 or len(factor_b) != K or not (0.0 < kappa < 1.0) or cost <= 0.0 or not (0.0 <= p_confirm <= 1.0):
        return {"ok": False, "issues": ["invalid_boe_selector_inputs"]}

    wt = _logit(kappa)
    if weights_diag is None:
        w = [1.0 / K] * K
    else:
        s_w = sum(weights_diag)
        if len(weights_diag) != K or s_w <= 0.0:
            return {"ok": False, "issues": ["invalid_boe_weights"]}
        w = [float(x) / s_w for x in weights_diag]

    # Mean-centered W_h = diag(w) - w w^T => b^T W_h b = sum(w_i b_i^2) - (sum(w_i b_i))^2
    mean_b = sum(wi * bi for wi, bi in zip(w, factor_b))
    r_eff = sum(wi * (bi ** 2) for wi, bi in zip(w, factor_b)) - (mean_b ** 2)
    r_eff = max(0.0, r_eff)

    if r_eff <= 1e-12:
        issues.append(
            "boe_common_mode_zero_contrast_trap: R_eff=0.0 (factor does not separate candidates; do not spend verification budget)"
        )

    def _updated_scores(sign_o: int) -> List[float]:
        out: List[float] = []
        for s_i, b_i in zip(prior_scores, factor_b):
            if b_i == 0:
                out.append(float(s_i))
            else:
                out.append(_sigmoid(_logit(float(s_i)) + (sign_o * b_i) * wt))
        return out

    s_pos = _updated_scores(+1)
    s_neg = _updated_scores(-1)
    base_max = max(prior_scores)
    evsi_sel = (p_confirm * max(s_pos) + (1.0 - p_confirm) * max(s_neg)) - base_max
    evsi_per_cost = evsi_sel / cost

    if evsi_per_cost <= eta + 1e-12:
        issues.append(
            f"boe_evsi_below_stop_threshold: EVSI/c={evsi_per_cost:.5f} <= eta={eta:.4f} (STOP)"
        )

    auto_reversed = kappa < 0.5
    post_scores = None
    winner_idx = None
    if observed_outcome in (+1, -1):
        post_scores = _updated_scores(int(observed_outcome))
        winner_idx = max(range(K), key=lambda i: post_scores[i])

    decision = "BUY_FACTOR_CHECK" if len(issues) == 0 else "STOP_OR_BLOCK"
    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "decision": decision,
        "wt_logit_kappa": wt,
        "auto_reversed": auto_reversed,
        "R_eff": r_eff,
        "evsi_sel": evsi_sel,
        "evsi_per_cost": evsi_per_cost,
        "post_scores": post_scores,
        "winner_idx": winner_idx,
    }


# ---------------------------------------------------------------------------
# 6. Best-of-Evidence (arXiv:2607.20950v1) — Capacity Ceiling & Eq. (66) Audit
# ---------------------------------------------------------------------------
def _binary_entropy_bits(p: float) -> float:
    if p <= 0.0 or p >= 1.0:
        return 0.0
    return -(p * math.log2(p) + (1.0 - p) * math.log2(1.0 - p))


def guard_boe_capacity_and_denominator(
    K: int,
    M: int,
    rho: float,
    *,
    m_top: int = 1,
    eps_sep: float = 0.05,
    claimed_gain: Optional[float] = None,
    N_total: Optional[int] = None,
    N_corrections: Optional[int] = None,
    N_harms: Optional[int] = None,
    claimed_delta_acc_pp: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Deterministic BoE Theorem A.5, Cor. A.10 ceiling & Eq. (66) audit guard."""
    issues: List[str] = []
    if K < 2 or M < 1 or not (0.5 <= rho <= 1.0) or m_top < 1 or not (0.0 < eps_sep < 1.0):
        return {"ok": False, "issues": ["invalid_boe_capacity_inputs"]}

    Q_factor = math.log2(K)
    Q_candidate_lb = math.ceil((1.0 - eps_sep) * K) - 1

    I_bits = M * (1.0 - _binary_entropy_bits(rho))
    I_nats = I_bits * math.log(2.0)
    delta_mode = (rho ** M) - (1.0 / K)
    cor_a10_ceiling = math.sqrt(0.5 * m_top * I_nats)

    if claimed_gain is not None and claimed_gain > cor_a10_ceiling + 1e-9:
        issues.append(
            f"boe_cor_a10_ceiling_violated: claimed_gain={claimed_gain:.4f} > ceiling={cor_a10_ceiling:.4f} (I_bits={I_bits:.4f}; escalate to stronger oracle)"
        )

    delta_acc_pp: Optional[float] = None
    if N_total is not None and N_corrections is not None and N_harms is not None:
        if N_total <= 0:
            return {"ok": False, "issues": ["invalid_N_total"]}
        delta_acc_pp = 100.0 * (N_corrections - N_harms) / float(N_total)
        if claimed_delta_acc_pp is not None:
            if abs(claimed_delta_acc_pp - delta_acc_pp) > max(rel_tol * abs(delta_acc_pp), 0.02):
                issues.append(
                    f"boe_eq66_denominator_integrity_trap: claimed dAcc={claimed_delta_acc_pp:+.4f} pp != exact Eq.(66) {delta_acc_pp:+.4f} pp"
                )

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "Q_factor": Q_factor,
        "Q_candidate_lb": Q_candidate_lb,
        "I_bits": I_bits,
        "I_nats": I_nats,
        "delta_mode": delta_mode,
        "cor_a10_ceiling": cor_a10_ceiling,
        "delta_acc_pp": delta_acc_pp,
    }


# ---------------------------------------------------------------------------
# Unified Wave 136 Dispatcher
# ---------------------------------------------------------------------------
def run_wave136_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Run any subset of Wave 136 deterministic guards from a structured payload."""
    results: Dict[str, Any] = {}
    dispatch = {
        "b313_wall": guard_asme_b313_wall_thickness,
        "b313_displacement": guard_asme_b313_displacement_stress,
        "iec60909_sym": guard_iec60909_symmetrical_fault,
        "iec60909_peak": guard_iec60909_peak_and_asymmetry,
        "boe_selector": guard_boe_evsi_selector,
        "boe_capacity": guard_boe_capacity_and_denominator,
    }
    for key, fn in dispatch.items():
        if key in payload and isinstance(payload[key], dict):
            results[key] = fn(**payload[key])
    all_ok = all(r.get("ok", False) for r in results.values()) if results else True
    return {"ok": all_ok, "guards_run": len(results), "results": results}


# ---------------------------------------------------------------------------
# 12 Deterministic Self-Tests (PASS + Silent-Trap Verification)
# ---------------------------------------------------------------------------
def _run_selftests() -> None:
    passed = 0

    # T1: ASME B31.3 Bench 1A PASS (NPS 6, 2000 psig, S=20000, E=1.0, Sch 120 = 0.562 in)
    r1 = guard_asme_b313_wall_thickness(
        2000.0, 6.625, 20000.0, 1.0, c_in=0.0625, selected_t_nom_in=0.562,
        claimed_t_in=0.31851, claimed_t_nom_req_in=0.43544,
    )
    assert r1["ok"] and abs(r1["t_design_in"] - 0.31851) < 1e-4 and abs(r1["t_nom_req_in"] - 0.43544) < 1e-4, r1
    passed += 1

    # T2: ASME B31.3 Silent Traps — Sch 80 (0.432 in) mill-tolerance FAIL + ERW E=1.00 omission trap
    r2a = guard_asme_b313_wall_thickness(2000.0, 6.625, 20000.0, 1.0, c_in=0.0625, selected_t_nom_in=0.432)
    assert not r2a["ok"] and any("mill_undertolerance_trap" in i for i in r2a["issues"]), r2a
    r2b = guard_asme_b313_wall_thickness(900.0, 6.625, 11400.0, 1.0, c_in=0.0625, is_erw=True)
    assert not r2b["ok"] and any("erw_E_omission_trap" in i for i in r2b["issues"]), r2b
    passed += 1

    # T3: ASME B31.3 Bench 2 Displacement Stress PASS (Liberalized Eq. 1b at N=100,000 -> S_A=23,625 >= 22,000)
    r3 = guard_asme_b313_displacement_stress(
        20000.0, 17900.0, 100000.0, 22000.0, S_L_psi=8000.0, use_liberalized=True,
        edition="2020", claimed_S_A_psi=23625.0,
    )
    assert r3["ok"] and abs(r3["f"] - 0.6000) < 1e-4 and abs(r3["S_A_psi"] - 23625.0) < 1.0, r3
    passed += 1

    # T4: ASME B31.3 Displacement Stress FAIL — omitted f trap (claimed 29,475 vs true 17,685) & 2022 f=0.4325
    r4a = guard_asme_b313_displacement_stress(
        20000.0, 17900.0, 100000.0, 22000.0, edition="2020", claimed_S_A_psi=29475.0
    )
    assert not r4a["ok"] and any("omitted_cycle_factor_f_trap" in i for i in r4a["issues"]), r4a
    r4b = guard_asme_b313_displacement_stress(20000.0, 17900.0, 100000.0, 22000.0, edition="2022")
    assert not r4b["ok"] and abs(r4b["f"] - 0.4325) < 1e-3, r4b
    passed += 1

    # T5: IEC 60909-0 Bench 2 (13.8 kV, 60 Hz) Symmetrical PASS (I''_k=14.4553 kA <= 16.0 kA, K_T=0.99436)
    r5 = guard_iec60909_symmetrical_fault(
        13.8, 115.0, 3000.0, 30.0, 8.5, 0.45, breaker_Isc_kA=16.0, claimed_Ik_kA=14.4553
    )
    assert r5["ok"] and abs(r5["I_k_kA"] - 14.4553) < 1e-3 and abs(r5["K_T"] - 0.99436) < 1e-4, r5
    passed += 1

    # T6: IEC 60909-0 Bench 1 (11 kV, 50 Hz) omitted c_max=1.10 trap (18.0717 vs 19.8789 kA)
    r6 = guard_iec60909_symmetrical_fault(
        11.0, 132.0, 2500.0, 40.0, 10.0, 0.5, breaker_Isc_kA=20.0, claimed_Ik_kA=18.0717
    )
    assert not r6["ok"] and any("omitted_cmax_trap" in i for i in r6["issues"]), r6
    passed += 1

    # T7: IEC 60909-0 Bench 2 (13.8 kV, 60 Hz) Peak & Asymmetrical PASS (i_p=37.6655 <= 41.6, I_asym=15.9740 <= 17.6489)
    r7 = guard_iec60909_peak_and_asymmetry(
        14.4553, 17.121, 60.0, 0.050, breaker_Isc_kA=16.0, breaker_ip_kA=41.6,
        claimed_ip_kA=37.6655, claimed_Iasym_kA=15.9740,
    )
    assert r7["ok"] and abs(r7["kappa"] - 1.84248) < 1e-4, r7
    passed += 1

    # T8: IEC 60909-0 Bench 1 (11 kV, 50 Hz) Peak FAIL + omitted kappa trap + 50/60 Hz swap trap
    r8 = guard_iec60909_peak_and_asymmetry(
        19.8789, 17.360, 50.0, 0.050, breaker_Isc_kA=20.0, breaker_ip_kA=50.0,
        claimed_ip_kA=28.1130, claimed_Iasym_kA=22.0288,
    )
    assert not r8["ok"] and any("peak_making_exceeded" in i for i in r8["issues"]), r8
    assert any("omitted_kappa_trap" in i for i in r8["issues"]) and any("50hz_60hz_swap_trap" in i for i in r8["issues"]), r8
    passed += 1

    # T9: BoE (arXiv:2607.20950v1) G1 PASS — Contrastive claim BUY (EVSI/c=0.08711, R_eff=0.9056)
    r9 = guard_boe_evsi_selector(
        [0.60, 0.54, 0.30, 0.25], [-1, 1, -1, 0], 0.624, 1.0,
        eta=0.01, weights_diag=[0.40, 0.40, 0.12, 0.08],
    )
    assert r9["ok"] and r9["decision"] == "BUY_FACTOR_CHECK" and abs(r9["evsi_per_cost"] - 0.08711) < 1e-4 and abs(r9["R_eff"] - 0.9056) < 1e-4, r9
    passed += 1

    # T10: BoE G1 Silent Traps — Common-mode zero-contrast BLOCK & anti-correlated kappa=0.275 auto-reverse
    r10a = guard_boe_evsi_selector(
        [0.60, 0.54, 0.30, 0.25], [1, 1, 1, 1], 0.624, 1.0,
        eta=0.01, weights_diag=[0.40, 0.40, 0.12, 0.08],
    )
    assert not r10a["ok"] and any("common_mode_zero_contrast_trap" in i for i in r10a["issues"]), r10a
    r10b = guard_boe_evsi_selector(
        [0.60, 0.54, 0.30, 0.25], [-1, 1, -1, 0], 0.275, 1.0,
        eta=0.01, observed_outcome=+1,
    )
    assert r10b["auto_reversed"] and r10b["winner_idx"] == 0 and abs(r10b["post_scores"][0] - 0.7982) < 1e-3, r10b
    passed += 1

    # T11: BoE G2 Cor. A.10 Ceiling PASS (rho=0.85) vs REJECT (rho=0.52 claiming +0.15) + Eq.(66) audit
    r11a = guard_boe_capacity_and_denominator(
        16, 4, 0.85, claimed_gain=0.4595, N_total=9903, N_corrections=208, N_harms=165, claimed_delta_acc_pp=0.4342
    )
    assert r11a["ok"] and abs(r11a["cor_a10_ceiling"] - 0.7354) < 1e-3, r11a
    r11b = guard_boe_capacity_and_denominator(
        16, 4, 0.52, claimed_gain=0.15, N_total=9903, N_corrections=208, N_harms=165, claimed_delta_acc_pp=-2.7195
    )
    assert not r11b["ok"] and any("cor_a10_ceiling_violated" in i for i in r11b["issues"]) and any("denominator_integrity_trap" in i for i in r11b["issues"]), r11b
    passed += 1

    # T12: Unified Wave 136 Dispatcher PASS
    r12 = run_wave136_guards({
        "b313_wall": {"P_psig": 900.0, "D_in": 6.625, "S_psi": 11400.0, "E": 0.85, "c_in": 0.0625, "selected_t_nom_in": 0.432, "is_erw": True},
        "b313_displacement": {"S_c_psi": 20000.0, "S_h_psi": 17900.0, "N_cycles": 100000.0, "S_E_psi": 22000.0, "S_L_psi": 8000.0, "use_liberalized": True},
        "iec60909_sym": {"U_n_kV": 13.8, "U_nQ_kV": 115.0, "S_kQ_MVA": 3000.0, "S_rT_MVA": 30.0, "u_k_pct": 8.5, "u_R_pct": 0.45, "breaker_Isc_kA": 16.0},
        "iec60909_peak": {"I_k_kA": 14.4553, "X_over_R": 17.121, "freq_hz": 60.0, "t_break_s": 0.050, "breaker_Isc_kA": 16.0, "breaker_ip_kA": 41.6},
        "boe_selector": {"prior_scores": [0.60, 0.54, 0.30, 0.25], "factor_b": [-1, 1, -1, 0], "kappa": 0.624, "cost": 1.0},
        "boe_capacity": {"K": 64, "M": 6, "rho": 0.85, "eps_sep": 0.05},
    })
    assert r12["ok"] and r12["guards_run"] == 6, r12
    passed += 1

    print(f"WAVE136_SELFTESTS_PASS: {passed}/12")


if __name__ == "__main__":
    _run_selftests()
