"""APEX-HERMES v10.104 — Wave 117: Open-Channel Hydraulics & Muskingum Flood Routing +
EN 12464-1 / IES Architectural Lighting & Point Photometry + PETS Optimal Test-Time Allocation (arXiv:2602.16745v2).

Pure-Python stdlib (`math` only) deterministic verification guards:
1. Open-Channel Manning's Equation (SI vs US 1.486) + Froude + Belanger Hydraulic Jump & Delta_E.
2. Muskingum Hydrologic Flood Routing (C0+C1+C2=1, stability 2KX <= dt <= 2K(1-X), C0<->C1 swap trap).
3. Interior Lighting Lumen Method (EN 12464-1 / CIE 97 MF / Room Index K & RCR / ASHRAE 90.1 LPD).
4. Point-by-Point Horizontal Illuminance (Inverse-Square Cosine-Cubed Law & fc/lux conversion).
5. PETS Parity-Waste & KKT Greedy Trajectory Allocation (arXiv:2602.16745v2 Lemma C.1 & Thm 4.1).
6. PETS Beta-Binomial Step Gain & Asymptotic Inverse-Rate Allocation Drift (arXiv:2602.16745v2 Lemma D.4, Prop D.2/D.6).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

MANNING_US_FACTOR = 1.486
G_SI = 9.80665
G_US = 32.174
LUX_PER_FC = 10.7639104167  # 1 / 0.3048^2


# ---------------------------------------------------------------------------
# Guard 1: Open-Channel Hydraulics (Manning's SI/US + Froude + Belanger Jump)
# ---------------------------------------------------------------------------
def verify_open_channel_manning_jump(
    b_width: float,
    y1_depth: float,
    n_manning: float,
    slope_S: float,
    units: str = "us",
    claimed_Q: Optional[float] = None,
    claimed_Fr1: Optional[float] = None,
    claimed_y2: Optional[float] = None,
    claimed_delta_E: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify rectangular open-channel Manning's discharge, Froude number, Belanger jump y2, and Delta_E."""
    errors: List[str] = []
    unit_key = units.strip().lower()
    if unit_key not in ("si", "us"):
        return {"passed": False, "errors": [f"Unsupported units='{units}' (use 'si' or 'us')."]}
    if b_width <= 0 or y1_depth <= 0 or n_manning <= 0 or slope_S <= 0:
        return {"passed": False, "errors": ["Channel dimensions, Manning n, and slope S must be positive."]}

    k_unit = 1.0 if unit_key == "si" else MANNING_US_FACTOR
    g_val = G_SI if unit_key == "si" else G_US

    A = b_width * y1_depth
    P = b_width + 2.0 * y1_depth
    T = b_width
    R_h = A / P
    D_h = A / T  # equals y1_depth for rectangular channel

    V1 = (k_unit / n_manning) * (R_h ** (2.0 / 3.0)) * math.sqrt(slope_S)
    Q_exact = V1 * A
    Fr1 = V1 / math.sqrt(g_val * D_h)

    # Trap references
    Q_omit_1486 = ((1.0 / n_manning) * (R_h ** (2.0 / 3.0)) * math.sqrt(slope_S)) * A
    Q_dh_in_manning = ((k_unit / n_manning) * (D_h ** (2.0 / 3.0)) * math.sqrt(slope_S)) * A
    Fr1_rh_trap = V1 / math.sqrt(g_val * R_h)

    y2_exact: Optional[float] = None
    delta_E_exact: Optional[float] = None
    delta_E_no4_trap: Optional[float] = None
    if Fr1 > 1.0:
        y2_exact = 0.5 * y1_depth * (-1.0 + math.sqrt(1.0 + 8.0 * (Fr1 ** 2)))
        delta_E_exact = ((y2_exact - y1_depth) ** 3) / (4.0 * y1_depth * y2_exact)
        delta_E_no4_trap = ((y2_exact - y1_depth) ** 3) / (y1_depth * y2_exact)

    if claimed_Q is not None:
        rel_err = abs(claimed_Q - Q_exact) / max(abs(Q_exact), 1e-9)
        if rel_err > rel_tol:
            trap_note = ""
            if unit_key == "us" and abs(claimed_Q - Q_omit_1486) / max(abs(Q_omit_1486), 1e-9) <= 0.015:
                trap_note = " [OMITTED-1.486 TRAP: missing US Customary Manning factor 1.486 (-32.7% error)!]"
            elif abs(claimed_Q - Q_dh_in_manning) / max(abs(Q_dh_in_manning), 1e-9) <= 0.015:
                trap_note = " [DH-VS-RH TRAP: used hydraulic depth D_h=A/T instead of hydraulic radius R_h=A/P!]"
            errors.append(f"Manning discharge Q mismatch: claimed={claimed_Q:.4f} vs exact={Q_exact:.4f}.{trap_note}")

    if claimed_Fr1 is not None:
        rel_err = abs(claimed_Fr1 - Fr1) / max(abs(Fr1), 1e-9)
        if rel_err > rel_tol:
            trap_note = ""
            if abs(claimed_Fr1 - Fr1_rh_trap) / max(abs(Fr1_rh_trap), 1e-9) <= 0.015:
                trap_note = " [RH-IN-FROUDE TRAP: used R_h=A/P instead of hydraulic depth D_h=A/T!]"
            errors.append(f"Froude number Fr1 mismatch: claimed={claimed_Fr1:.4f} vs exact={Fr1:.4f}.{trap_note}")

    if claimed_y2 is not None:
        if y2_exact is None:
            errors.append(f"Hydraulic jump impossible: inflow is not supercritical (Fr1={Fr1:.4f} <= 1.0).")
        elif abs(claimed_y2 - y2_exact) / max(abs(y2_exact), 1e-9) > rel_tol:
            errors.append(f"Belanger sequent depth y2 mismatch: claimed={claimed_y2:.4f} vs exact={y2_exact:.4f}.")

    if claimed_delta_E is not None:
        if delta_E_exact is None:
            errors.append(f"Hydraulic jump head loss undefined for Fr1={Fr1:.4f} <= 1.0.")
        elif abs(claimed_delta_E - delta_E_exact) / max(abs(delta_E_exact), 1e-9) > rel_tol:
            trap_note = ""
            if delta_E_no4_trap is not None and abs(claimed_delta_E - delta_E_no4_trap) / max(abs(delta_E_no4_trap), 1e-9) <= 0.015:
                trap_note = " [MISSING-FACTOR-4 TRAP: omitted denominator 4 in Delta_E=(y2-y1)^3/(4*y1*y2) (4x overstatement)!]"
            errors.append(f"Jump energy loss Delta_E mismatch: claimed={claimed_delta_E:.4f} vs exact={delta_E_exact:.4f}.{trap_note}")

    return {
        "passed": len(errors) == 0,
        "units": unit_key,
        "R_h": round(R_h, 6),
        "D_h": round(D_h, 6),
        "V1": round(V1, 6),
        "Q_exact": round(Q_exact, 6),
        "Fr1": round(Fr1, 6),
        "y2_exact": round(y2_exact, 6) if y2_exact is not None else None,
        "delta_E_exact": round(delta_E_exact, 6) if delta_E_exact is not None else None,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 2: Muskingum Hydrologic Flood Routing
# ---------------------------------------------------------------------------
def verify_muskingum_flood_routing(
    K_hr: float,
    X_weight: float,
    dt_hr: float,
    I_curr: float,
    I_next: float,
    O_curr: float,
    claimed_O_next: Optional[float] = None,
    claimed_C0: Optional[float] = None,
    enforce_stability: bool = True,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """Verify Muskingum routing coefficients, stability window 2KX <= dt <= 2K(1-X), and outflow step."""
    errors: List[str] = []
    if K_hr <= 0 or dt_hr <= 0:
        return {"passed": False, "errors": ["K_hr and dt_hr must be positive."]}
    if not (0.0 <= X_weight <= 0.5):
        errors.append(f"Muskingum weighting factor X={X_weight} out of physical bounds [0.0, 0.5].")

    D = 2.0 * K_hr * (1.0 - X_weight) + dt_hr
    C0 = (dt_hr - 2.0 * K_hr * X_weight) / D
    C1 = (dt_hr + 2.0 * K_hr * X_weight) / D
    C2 = (2.0 * K_hr * (1.0 - X_weight) - dt_hr) / D
    coeff_sum = C0 + C1 + C2
    if abs(coeff_sum - 1.0) > 1e-9:
        errors.append(f"Muskingum mass conservation violated: C0+C1+C2={coeff_sum:.6f} != 1.0.")

    dt_min = 2.0 * K_hr * X_weight
    dt_max = 2.0 * K_hr * (1.0 - X_weight)
    is_stable = (dt_min - 1e-9 <= dt_hr <= dt_max + 1e-9)
    if enforce_stability and not is_stable:
        if C0 < -1e-9:
            errors.append(
                f"Muskingum stability violated (NEGATIVE-C0 TRAP): dt={dt_hr:.3f} < 2KX={dt_min:.3f} -> C0={C0:.6f} < 0 (unphysical outflow dip)."
            )
        elif C2 < -1e-9:
            errors.append(
                f"Muskingum stability violated (NEGATIVE-C2 TRAP): dt={dt_hr:.3f} > 2K(1-X)={dt_max:.3f} -> C2={C2:.6f} < 0 (oscillation)."
            )

    O_next_exact = C0 * I_next + C1 * I_curr + C2 * O_curr
    O_next_swapped_trap = C1 * I_next + C0 * I_curr + C2 * O_curr

    if claimed_C0 is not None and abs(claimed_C0 - C0) > 0.005:
        errors.append(f"Muskingum C0 mismatch: claimed={claimed_C0:.6f} vs exact={C0:.6f}.")

    if claimed_O_next is not None:
        rel_err = abs(claimed_O_next - O_next_exact) / max(abs(O_next_exact), 1e-6)
        if rel_err > rel_tol:
            trap_note = ""
            if abs(claimed_O_next - O_next_swapped_trap) / max(abs(O_next_swapped_trap), 1e-6) <= 0.015:
                trap_note = " [C0-C1-SWAP TRAP: swapped C0 and C1 on I_{j+1} vs I_j!]"
            errors.append(f"Muskingum O_{{j+1}} mismatch: claimed={claimed_O_next:.4f} vs exact={O_next_exact:.4f}.{trap_note}")

    return {
        "passed": len(errors) == 0,
        "D": round(D, 6),
        "C0": round(C0, 6),
        "C1": round(C1, 6),
        "C2": round(C2, 6),
        "is_stable": is_stable,
        "dt_window_hr": (round(dt_min, 4), round(dt_max, 4)),
        "O_next_exact": round(O_next_exact, 4),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 3: Interior Lighting Lumen Method (EN 12464-1 / CIE 97 / ASHRAE 90.1 LPD)
# ---------------------------------------------------------------------------
def verify_lighting_lumen_method_lpd(
    L_m: float,
    W_m: float,
    H_ceil_m: float,
    H_wp_m: float,
    E_req_lux: float,
    Phi_lum_lm: float,
    UF: float,
    LLMF: float,
    LSF: float,
    LMF: float,
    RSMF: float,
    P_lum_W: float,
    lpd_limit_w_ft2: Optional[float] = None,
    claimed_K: Optional[float] = None,
    claimed_N_int: Optional[int] = None,
    claimed_Em_lux: Optional[float] = None,
    claimed_lpd_w_ft2: Optional[float] = None,
    claimed_lpd_pass: Optional[bool] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify EN 12464-1 / IES Lumen Method (Room Index K, CIE 97 MF, N_int, E_m, ASHRAE 90.1 LPD)."""
    errors: List[str] = []
    H_m = H_ceil_m - H_wp_m
    if L_m <= 0 or W_m <= 0 or H_m <= 0 or E_req_lux <= 0 or Phi_lum_lm <= 0 or UF <= 0 or P_lum_W <= 0:
        return {"passed": False, "errors": ["Invalid room geometry or luminaire parameters."]}
    if not all(0.0 < f <= 1.0 for f in (LLMF, LSF, LMF, RSMF)):
        return {"passed": False, "errors": ["Maintenance factors (LLMF, LSF, LMF, RSMF) must lie in (0, 1]."]}

    A_m2 = L_m * W_m
    K_exact = A_m2 / (H_m * (L_m + W_m))
    RCR_exact = 5.0 / K_exact
    K_ceil_trap = A_m2 / (H_ceil_m * (L_m + W_m))

    MF_exact = LLMF * LSF * LMF * RSMF
    N_exact = (E_req_lux * A_m2) / (Phi_lum_lm * UF * MF_exact)
    N_int_exact = math.ceil(N_exact)
    N_no_mf_trap = math.ceil((E_req_lux * A_m2) / (Phi_lum_lm * UF))

    Em_exact = (N_int_exact * Phi_lum_lm * UF * MF_exact) / A_m2
    lpd_w_m2 = (N_int_exact * P_lum_W) / A_m2
    lpd_w_ft2 = lpd_w_m2 / LUX_PER_FC
    efficacy_lm_w = Phi_lum_lm / P_lum_W
    lpd_pass = (lpd_w_ft2 <= lpd_limit_w_ft2 + 1e-6) if lpd_limit_w_ft2 is not None else None

    if claimed_K is not None:
        if abs(claimed_K - K_exact) / K_exact > rel_tol:
            trap_note = ""
            if abs(claimed_K - K_ceil_trap) / K_ceil_trap <= 0.015:
                trap_note = " [FULL-CEILING-HEIGHT TRAP: used H_ceil instead of H_m=H_ceil-H_wp!]"
            errors.append(f"Room Index K mismatch: claimed={claimed_K:.4f} vs exact={K_exact:.4f}.{trap_note}")

    if claimed_N_int is not None and claimed_N_int < N_int_exact:
        trap_note = ""
        if abs(claimed_N_int - N_no_mf_trap) <= 1:
            trap_note = f" [OMITTED-MF TRAP: ignored CIE 97 MF={MF_exact:.4f}, causing end-of-life illuminance failure!]"
        errors.append(f"Under-sized luminaire count N_int={claimed_N_int} < required {N_int_exact}.{trap_note}")

    if claimed_Em_lux is not None:
        n_for_em = claimed_N_int if claimed_N_int is not None else N_int_exact
        em_actual = (n_for_em * Phi_lum_lm * UF * MF_exact) / A_m2
        if abs(claimed_Em_lux - em_actual) / max(em_actual, 1e-6) > rel_tol:
            errors.append(f"Maintained illuminance E_m mismatch: claimed={claimed_Em_lux:.2f} lux vs exact={em_actual:.2f} lux.")

    if claimed_lpd_w_ft2 is not None:
        if abs(claimed_lpd_w_ft2 - lpd_w_ft2) / max(lpd_w_ft2, 1e-6) > rel_tol:
            trap_note = ""
            if abs(claimed_lpd_w_ft2 - lpd_w_m2) / max(lpd_w_m2, 1e-6) <= 0.02:
                trap_note = " [W/M2-VS-W/FT2 TRAP: forgot 10.76391 conversion factor!]"
            errors.append(f"LPD mismatch: claimed={claimed_lpd_w_ft2:.4f} vs exact={lpd_w_ft2:.4f} W/ft^2.{trap_note}")

    if claimed_lpd_pass is not None and lpd_pass is not None and bool(claimed_lpd_pass) != lpd_pass:
        errors.append(f"ASHRAE 90.1 LPD compliance mismatch: claimed={claimed_lpd_pass} vs exact={lpd_pass} ({lpd_w_ft2:.4f} vs {lpd_limit_w_ft2:.4f} W/ft^2).")

    return {
        "passed": len(errors) == 0,
        "H_m": round(H_m, 4),
        "K": round(K_exact, 4),
        "RCR": round(RCR_exact, 4),
        "MF": round(MF_exact, 5),
        "N_exact": round(N_exact, 4),
        "N_int": N_int_exact,
        "Em_lux": round(Em_exact, 2),
        "lpd_w_m2": round(lpd_w_m2, 4),
        "lpd_w_ft2": round(lpd_w_ft2, 4),
        "efficacy_lm_w": round(efficacy_lm_w, 2),
        "lpd_pass": lpd_pass,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 4: Point-by-Point Horizontal Illuminance (Inverse-Square Cosine-Cubed Law)
# ---------------------------------------------------------------------------
def verify_point_illuminance_cos3(
    I_cd: float,
    h_m: float,
    r_m: float,
    claimed_Eh_lux: Optional[float] = None,
    claimed_Eh_fc: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """Verify inverse-square cosine-cubed horizontal illuminance E_h = I*cos^3(theta)/h^2."""
    errors: List[str] = []
    if I_cd <= 0 or h_m <= 0 or r_m < 0:
        return {"passed": False, "errors": ["Intensity I_cd and height h_m must be positive, r_m >= 0."]}

    d_m = math.hypot(h_m, r_m)
    cos_t = h_m / d_m
    sin_t = r_m / d_m
    Eh_lux = I_cd * (cos_t ** 3) / (h_m ** 2)
    Ev_lux = I_cd * (cos_t ** 2) * sin_t / (h_m ** 2)
    Eh_fc = Eh_lux / LUX_PER_FC

    # Silent cosine-exponent traps
    trap_cos1 = I_cd * cos_t / (h_m ** 2)
    trap_cos2 = I_cd * (cos_t ** 2) / (h_m ** 2)
    trap_cos3_d2 = I_cd * (cos_t ** 3) / (d_m ** 2)

    if claimed_Eh_lux is not None:
        if abs(claimed_Eh_lux - Eh_lux) / max(Eh_lux, 1e-9) > rel_tol:
            trap_note = ""
            if abs(claimed_Eh_lux - trap_cos1) / trap_cos1 <= 0.015:
                trap_note = " [COS1-EXPONENT TRAP: used I*cos(theta)/h^2 instead of cos^3(theta)/h^2!]"
            elif abs(claimed_Eh_lux - trap_cos2) / trap_cos2 <= 0.015:
                trap_note = " [COS2-EXPONENT TRAP: used I*cos^2(theta)/h^2 instead of cos^3(theta)/h^2!]"
            elif abs(claimed_Eh_lux - trap_cos3_d2) / trap_cos3_d2 <= 0.015:
                trap_note = " [COS3/D2 DOUBLE-COUNT TRAP: divided by d^2 instead of h^2!]"
            errors.append(f"Horizontal point illuminance E_h mismatch: claimed={claimed_Eh_lux:.4f} vs exact={Eh_lux:.4f} lux.{trap_note}")

    if claimed_Eh_fc is not None:
        if abs(claimed_Eh_fc - Eh_fc) / max(Eh_fc, 1e-9) > rel_tol:
            errors.append(f"Horizontal illuminance (fc) mismatch: claimed={claimed_Eh_fc:.4f} vs exact={Eh_fc:.4f} fc.")

    return {
        "passed": len(errors) == 0,
        "d_m": round(d_m, 6),
        "cos_theta": round(cos_t, 6),
        "Eh_lux": round(Eh_lux, 4),
        "Ev_lux": round(Ev_lux, 4),
        "Eh_fc": round(Eh_fc, 4),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 5: PETS Parity-Waste & KKT Greedy Allocation (arXiv:2602.16745v2)
# ---------------------------------------------------------------------------
def _pets_marginal_gain_even(theta: float, even_n: int) -> float:
    t = max(theta, 1.0 - theta)
    m = even_n // 2
    return (t - 0.5) * math.comb(2 * m, m) * ((t * (1.0 - t)) ** m)


def verify_pets_parity_greedy_allocation(
    thetas: Dict[str, float],
    probs: Dict[str, float],
    budgets: Dict[str, int],
    max_avg_budget: float,
    tol: float = 1e-9,
) -> Dict[str, Any]:
    """Verify PETS Lemma C.1 parity-waste law (odd budgets only) and Theorem 4.1 greedy KKT optimality."""
    errors: List[str] = []
    if not thetas or set(thetas.keys()) != set(probs.keys()) or set(thetas.keys()) != set(budgets.keys()):
        return {"passed": False, "errors": ["thetas, probs, and budgets must share identical non-empty keys."]}

    total_avg = 0.0
    for q in sorted(thetas):
        b = budgets[q]
        p = probs[q]
        if b < 0:
            errors.append(f"Negative budget for tier '{q}': {b}.")
            continue
        if b > 0 and b % 2 == 0:
            errors.append(f"PARITY_WASTE on tier '{q}': even rollout count b={b} wastes last rollout (R(theta,2m-1)=0).")
        total_avg += p * b

    if total_avg > max_avg_budget + 1e-6:
        errors.append(f"BUDGET_EXCEEDED: average budget {total_avg:.4f} > limit {max_avg_budget:.4f}.")

    # KKT greedy marginal gain check (only meaningful when budgets are non-negative)
    taken_gains: List[Tuple[float, str, int]] = []
    next_gains: List[Tuple[float, str, int]] = []
    for q in sorted(thetas):
        th = thetas[q]
        b = budgets[q]
        if b >= 1 and b % 2 == 1:
            taken_gains.append((_pets_marginal_gain_even(th, b - 1), q, b))
        next_even = 0 if b == 0 else (b + 1 if b % 2 == 1 else b)
        next_gains.append((_pets_marginal_gain_even(th, next_even), q, b))

    min_taken = min(taken_gains, key=lambda x: x[0]) if taken_gains else None
    max_next = max(next_gains, key=lambda x: x[0]) if next_gains else None
    if min_taken is not None and max_next is not None:
        if max_next[0] > min_taken[0] + tol:
            errors.append(
                f"SUBOPTIMAL_ALLOCATION: next_R={max_next[0]:.6f} ({max_next[1]}@{max_next[2]}) > "
                f"min_taken_R={min_taken[0]:.6f} ({min_taken[1]}@{min_taken[2]})."
            )

    return {
        "passed": len(errors) == 0,
        "avg_budget": round(total_avg, 6),
        "min_taken_R": round(min_taken[0], 8) if min_taken else None,
        "max_next_R": round(max_next[0], 8) if max_next else None,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Guard 6: PETS Beta-Binomial Step Gain & Asymptotic Allocation Drift (arXiv:2602.16745v2)
# ---------------------------------------------------------------------------
def verify_pets_betabinom_kl_ratio(
    thetas: Dict[str, float],
    observed_shares: Dict[str, float],
    mode: str = "online",
    l1_tol: float = 0.08,
    beta_pair: Optional[Tuple[int, int]] = None,
    claimed_delta_ab: Optional[float] = None,
) -> Dict[str, Any]:
    """Verify PETS Lemma D.4 Beta-Binomial step gain and Prop. D.2/D.6 asymptotic inverse-rate shares."""
    errors: List[str] = []
    mode_key = mode.strip().lower()
    if mode_key not in ("online", "offline"):
        return {"passed": False, "errors": [f"Unsupported mode='{mode}' (use 'online' or 'offline')."]}

    delta_ab_exact: Optional[float] = None
    if beta_pair is not None:
        a, b = beta_pair
        if a < 1 or b < 1:
            return {"passed": False, "errors": ["Beta parameters (a, b) must be >= 1."]}
        delta_ab_exact = math.ldexp(float(math.comb(a + b - 1, b - 1)), -(a + b))
        if claimed_delta_ab is not None and abs(claimed_delta_ab - delta_ab_exact) > 1e-5:
            errors.append(f"Beta-Binomial step gain Delta_({a},{b}) mismatch: claimed={claimed_delta_ab:.6f} vs exact={delta_ab_exact:.6f}.")

    inv_rates: Dict[str, float] = {}
    for q, th in thetas.items():
        if not (0.0 < th < 1.0) or abs(th - 0.5) < 1e-9:
            return {"passed": False, "errors": [f"Theta for '{q}' must lie in (0,1) \\ {{0.5}}."]}
        if mode_key == "online":
            rate = -math.log(4.0 * th * (1.0 - th))
        else:
            rate = th * math.log(2.0 * th) + (1.0 - th) * math.log(2.0 * (1.0 - th))
        inv_rates[q] = 1.0 / rate

    inv_sum = sum(inv_rates.values())
    target_shares = {q: inv_rates[q] / inv_sum for q in sorted(inv_rates)}

    obs_sum = sum(observed_shares.values())
    if obs_sum <= 0 or set(observed_shares.keys()) != set(target_shares.keys()):
        return {"passed": False, "errors": ["observed_shares must match thetas keys with positive sum."]}
    norm_obs = {q: observed_shares[q] / obs_sum for q in sorted(target_shares)}
    l1_drift = sum(abs(norm_obs[q] - target_shares[q]) for q in target_shares)

    if l1_drift > l1_tol + 1e-12:
        errors.append(f"ALLOCATION_DRIFT ({mode_key}): L1={l1_drift:.6f} > tol={l1_tol:.4f}.")

    return {
        "passed": len(errors) == 0,
        "mode": mode_key,
        "delta_ab_exact": round(delta_ab_exact, 8) if delta_ab_exact is not None else None,
        "target_shares": {q: round(v, 6) for q, v in target_shares.items()},
        "l1_drift": round(l1_drift, 6),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Repair Hint Builder for serve.py
# ---------------------------------------------------------------------------
def build_wave117_hydraulics_lighting_pets_hint(findings: Any) -> str:
    txt = str(findings).lower()
    hints: List[str] = []
    if any(k in txt for k in ("manning", "belanger", "froude", "jump", "1.486", "delta_e")):
        hints.append(
            "HYDRAULICS-MANNING-JUMP: Include k=1.486 in US Customary Manning, use R_h=A/P in Manning vs D_h=A/T in Fr, "
            "and divide jump head loss by 4*y1*y2."
        )
    if any(k in txt for k in ("muskingum", "routing", "c0", "c1", "c2", "2kx")):
        hints.append(
            "HYDRAULICS-MUSKINGUM: Enforce 2KX <= dt <= 2K(1-X) so C0,C2 >= 0, verify C0+C1+C2=1, and apply C0 to I_{j+1} (not C1)."
        )
    if any(k in txt for k in ("lumen", "room index", "rcr", "12464", "lpd", "maintenance factor", "cie 97")):
        hints.append(
            "LIGHTING-LUMEN-LPD: Use H_m=H_ceil-H_wp (not H_ceil), include CIE 97 MF=LLMF*LSF*LMF*RSMF, and convert 1 W/ft^2 = 10.76391 W/m^2."
        )
    if any(k in txt for k in ("cos^3", "cos3", "illuminance", "candela", "foot-candle")):
        hints.append(
            "LIGHTING-POINT-COS3: Use E_h = I(theta)*cos^3(theta)/h^2 = I*h/(h^2+r^2)^(3/2) (NOT cos/h^2, cos^2/h^2, or cos^3/d^2)."
        )
    if any(k in txt for k in ("pets", "2602.16745", "parity_waste", "allocation_drift", "suboptimal_allocation")):
        hints.append(
            "PETS-2602.16745: Allocate strictly odd rollout counts (avoid even parity waste), satisfy KKT greedy marginal gain, "
            "and match Prop. D.2/D.6 inverse-rate shares."
        )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# 12/12 Self-Test Suite (6 Nominal PASS + 6 Realistic Sabotage FAIL)
# ---------------------------------------------------------------------------
def run_wave117_selftest() -> Dict[str, Any]:
    checks: Dict[str, bool] = {}

    # 1. US Customary Manning + Belanger Hydraulic Jump PASS
    r1 = verify_open_channel_manning_jump(
        b_width=10.0, y1_depth=1.0, n_manning=0.013, slope_S=0.02, units="us",
        claimed_Q=143.1538, claimed_Fr1=2.5238, claimed_y2=3.1040, claimed_delta_E=0.7502,
    )
    checks["T01_hydraulics_manning_jump_pass"] = r1["passed"]

    # 2. Sabotage: omitted 1.486 + omitted factor of 4 in Delta_E FAIL
    r2 = verify_open_channel_manning_jump(
        b_width=10.0, y1_depth=1.0, n_manning=0.013, slope_S=0.02, units="us",
        claimed_Q=96.3350, claimed_delta_E=3.0007,
    )
    checks["T02_hydraulics_traps_caught"] = (
        (not r2["passed"])
        and any("OMITTED-1.486 TRAP" in e for e in r2["errors"])
        and any("MISSING-FACTOR-4 TRAP" in e for e in r2["errors"])
    )

    # 3. Muskingum valid interior step (K=12, X=0.25, dt=10 -> O_next=157.1429) PASS
    r3 = verify_muskingum_flood_routing(
        K_hr=12.0, X_weight=0.25, dt_hr=10.0, I_curr=100.0, I_next=500.0, O_curr=100.0,
        claimed_O_next=157.1429, claimed_C0=0.142857,
    )
    checks["T03_muskingum_valid_pass"] = r3["passed"]

    # 4. Muskingum sabotage: dt=4 < 2KX=6 (negative C0) + C0<->C1 swap on dt=10 FAIL
    r4a = verify_muskingum_flood_routing(
        K_hr=12.0, X_weight=0.25, dt_hr=4.0, I_curr=100.0, I_next=500.0, O_curr=100.0,
        claimed_O_next=63.6364,
    )
    r4b = verify_muskingum_flood_routing(
        K_hr=12.0, X_weight=0.25, dt_hr=10.0, I_curr=100.0, I_next=500.0, O_curr=100.0,
        claimed_O_next=328.5714,
    )
    checks["T04_muskingum_traps_caught"] = (
        (not r4a["passed"]) and any("NEGATIVE-C0 TRAP" in e for e in r4a["errors"])
        and (not r4b["passed"]) and any("C0-C1-SWAP TRAP" in e for e in r4b["errors"])
    )

    # 5. Office Lumen Method + ASHRAE 90.1 LPD PASS
    r5 = verify_lighting_lumen_method_lpd(
        L_m=12.0, W_m=8.0, H_ceil_m=3.0, H_wp_m=0.85, E_req_lux=500.0,
        Phi_lum_lm=4000.0, UF=0.76, LLMF=0.80, LSF=1.00, LMF=0.89, RSMF=0.95,
        P_lum_W=32.0, lpd_limit_w_ft2=0.61,
        claimed_K=2.2326, claimed_N_int=24, claimed_Em_lux=514.06,
        claimed_lpd_w_ft2=0.7432, claimed_lpd_pass=False,
    )
    checks["T05_lighting_lumen_lpd_pass"] = r5["passed"]

    # 6. Lighting sabotage: full ceiling height K=1.60 + omitted MF N=16 + W/m^2 as W/ft^2 FAIL
    r6 = verify_lighting_lumen_method_lpd(
        L_m=12.0, W_m=8.0, H_ceil_m=3.0, H_wp_m=0.85, E_req_lux=500.0,
        Phi_lum_lm=4000.0, UF=0.76, LLMF=0.80, LSF=1.00, LMF=0.89, RSMF=0.95,
        P_lum_W=32.0, lpd_limit_w_ft2=0.61,
        claimed_K=1.6000, claimed_N_int=16, claimed_lpd_w_ft2=8.000,
    )
    checks["T06_lighting_lumen_traps_caught"] = (
        (not r6["passed"])
        and any("FULL-CEILING-HEIGHT TRAP" in e for e in r6["errors"])
        and any("OMITTED-MF TRAP" in e for e in r6["errors"])
        and any("W/M2-VS-W/FT2 TRAP" in e for e in r6["errors"])
    )

    # 7. Point-by-point cosine-cubed illuminance PASS (114.2735 lux / 10.6164 fc)
    r7 = verify_point_illuminance_cos3(
        I_cd=1500.0, h_m=2.5, r_m=2.0, claimed_Eh_lux=114.2735, claimed_Eh_fc=10.6164,
    )
    checks["T07_point_cos3_pass"] = r7["passed"]

    # 8. Point illuminance sabotage: cos^1 trap (187.4085 lux) FAIL
    r8 = verify_point_illuminance_cos3(
        I_cd=1500.0, h_m=2.5, r_m=2.0, claimed_Eh_lux=187.4085,
    )
    checks["T08_point_cos1_trap_caught"] = (not r8["passed"]) and any("COS1-EXPONENT TRAP" in e for e in r8["errors"])

    # 9. PETS greedy KKT optimal allocation {easy:3, medium:7, hard:5} PASS
    r9 = verify_pets_parity_greedy_allocation(
        thetas={"easy": 0.90, "medium": 0.70, "hard": 0.60},
        probs={"easy": 1.0 / 3.0, "medium": 1.0 / 3.0, "hard": 1.0 / 3.0},
        budgets={"easy": 3, "medium": 7, "hard": 5},
        max_avg_budget=5.0,
    )
    checks["T09_pets_greedy_kkt_pass"] = r9["passed"]

    # 10. PETS sabotage: even parity waste + non-greedy easy-heavy allocation FAIL
    r10a = verify_pets_parity_greedy_allocation(
        thetas={"easy": 0.90, "medium": 0.70, "hard": 0.60},
        probs={"easy": 1.0 / 3.0, "medium": 1.0 / 3.0, "hard": 1.0 / 3.0},
        budgets={"easy": 4, "medium": 6, "hard": 4},
        max_avg_budget=5.0,
    )
    r10b = verify_pets_parity_greedy_allocation(
        thetas={"easy": 0.90, "medium": 0.70, "hard": 0.60},
        probs={"easy": 1.0 / 3.0, "medium": 1.0 / 3.0, "hard": 1.0 / 3.0},
        budgets={"easy": 7, "medium": 5, "hard": 3},
        max_avg_budget=5.0,
    )
    checks["T10_pets_parity_kkt_traps_caught"] = (
        (not r10a["passed"]) and any("PARITY_WASTE" in e for e in r10a["errors"])
        and (not r10b["passed"]) and any("SUBOPTIMAL_ALLOCATION" in e for e in r10b["errors"])
    )

    # 11. PETS Beta-Binomial Delta_(5,3)=0.08203125 & online asymptotic shares PASS
    r11 = verify_pets_betabinom_kl_ratio(
        thetas={"easy": 0.90, "medium": 0.70, "hard": 0.60},
        observed_shares={"easy": 0.0384, "medium": 0.2020, "hard": 0.7596},
        mode="online", l1_tol=0.08, beta_pair=(5, 3), claimed_delta_ab=0.08203125,
    )
    checks["T11_pets_betabinom_kl_pass"] = r11["passed"]

    # 12. PETS sabotage: uniform allocation drift (L1=0.903 > 0.08) FAIL
    r12 = verify_pets_betabinom_kl_ratio(
        thetas={"easy": 0.90, "medium": 0.70, "hard": 0.60},
        observed_shares={"easy": 1.0 / 3.0, "medium": 1.0 / 3.0, "hard": 1.0 / 3.0},
        mode="online", l1_tol=0.08,
    )
    checks["T12_pets_drift_trap_caught"] = (not r12["passed"]) and any("ALLOCATION_DRIFT" in e for e in r12["errors"])

    passed_count = sum(1 for v in checks.values() if v)
    return {
        "wave": 117,
        "version": "v10.104",
        "passed": passed_count == len(checks),
        "passed_count": passed_count,
        "total": len(checks),
        "checks": checks,
    }


if __name__ == "__main__":
    import json
    res = run_wave117_selftest()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["passed"] else 1)
