"""APEX-HERMES v10.82 — Wave 95 Deterministic Guards:
1. FHWA HEC-22 (4th Ed.) Manning 1.486 IP vs 1.0 SI & Partially-Full Circular Pipe Geometry
2. FHWA HDS-5 Culvert Headwater (Inlet vs Outlet Control HW = max(HW_in, HW_out)) & HGL/Velocity Bounds
3. IEEE Std C37.112-2018 & IEC 60255-151:2009 Inverse-Time Overcurrent Relay Curves (B-floor, TD/7, Standard Swap)
4. IEEE Std 242 Coordination Time Interval (CTI >= 0.20s digital / 0.30s EM; M2 != M1 trap)
5. AdaCompute-GBM (arXiv:2604.14853v1) Lagrangian Dual Bisection & Cheaper-Budget Tie-Breaking
6. AdaCompute-GBM Global Budget Feasibility & Imitation-Regret Primal Bound

100% Python stdlib, zero external dependencies.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. FHWA HEC-22 Manning Equation & Partially-Full Circular Pipe Geometry
# ---------------------------------------------------------------------------
def circular_partial_geometry(D: float, y: float) -> Dict[str, float]:
    """Exact partially-full circular pipe geometry (A, P, R_h, T, theta)."""
    if D <= 0.0:
        raise ValueError("Pipe diameter D must be > 0")
    ratio = max(0.0, min(1.0, y / D))
    if ratio <= 0.0:
        return {"y_over_D": 0.0, "theta": 0.0, "A": 0.0, "P": 0.0, "R_h": 0.0, "T": 0.0}
    if ratio >= 1.0:
        A = math.pi * D * D / 4.0
        P = math.pi * D
        return {"y_over_D": 1.0, "theta": 2.0 * math.pi, "A": A, "P": P, "R_h": D / 4.0, "T": 0.0}
    arg = max(-1.0, min(1.0, 1.0 - 2.0 * ratio))
    theta = 2.0 * math.acos(arg)
    A = (D * D / 8.0) * (theta - math.sin(theta))
    P = 0.5 * D * theta
    R_h = A / P if P > 0.0 else 0.0
    T = D * math.sin(theta / 2.0)
    return {"y_over_D": ratio, "theta": theta, "A": A, "P": P, "R_h": R_h, "T": T}


def manning_circular_flow(
    D: float,
    n: float,
    S: float,
    y: Optional[float] = None,
    unit_system: str = "IP",
) -> Dict[str, float]:
    """FHWA HEC-22 Manning uniform flow in circular pipe (IP k_u=1.486, SI k_u=1.0)."""
    k_u = 1.486 if unit_system.upper() in ("IP", "US", "USC", "FT") else 1.0
    y_val = D if y is None else y
    geom = circular_partial_geometry(D, y_val)
    if geom["A"] <= 0.0 or geom["R_h"] <= 0.0 or n <= 0.0 or S <= 0.0:
        Q = 0.0
        V = 0.0
    else:
        V = (k_u / n) * (geom["R_h"] ** (2.0 / 3.0)) * math.sqrt(S)
        Q = V * geom["A"]
    full = circular_partial_geometry(D, D)
    V_full = (k_u / n) * (full["R_h"] ** (2.0 / 3.0)) * math.sqrt(S)
    Q_full = V_full * full["A"]
    # Peak gravity discharge occurs at y/D = 0.9382 (Q_max = 1.0757 * Q_full)
    peak_g = circular_partial_geometry(D, 0.9382 * D)
    Q_max_gravity = (k_u / n) * peak_g["A"] * (peak_g["R_h"] ** (2.0 / 3.0)) * math.sqrt(S)
    return {
        "k_u": k_u,
        "Q": Q,
        "V": V,
        "Q_full": Q_full,
        "V_full": V_full,
        "Q_max_gravity": Q_max_gravity,
        "Q_max_ratio": Q_max_gravity / Q_full if Q_full > 0 else 0.0,
        **geom,
    }


def verify_hec22_manning_partial_pipe(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 1: WAVE95_HEC22_MANNING_PARTIAL_PIPE_FAIL."""
    D = float(spec["D"])
    n = float(spec["n"])
    S = float(spec["S"])
    unit_system = str(spec.get("unit_system", "IP")).upper()
    y = spec.get("y", D)
    y_val = float(y) if y is not None else D
    tol = float(spec.get("rel_tol", 0.02))

    res = manning_circular_flow(D=D, n=n, S=S, y=y_val, unit_system=unit_system)
    issues: List[str] = []

    if "claimed_Q" in spec:
        cq = float(spec["claimed_Q"])
        ref_q = res["Q"]
        if ref_q > 0 and abs(cq - ref_q) / ref_q > tol:
            # Diagnose 1.486 omission explicitly
            q_no_ku = ref_q / 1.486
            if unit_system in ("IP", "US", "USC", "FT") and abs(cq - q_no_ku) / q_no_ku <= 0.02:
                issues.append(
                    f"IP Manning k_u=1.486 omitted: claimed_Q={cq:.3f} vs true Q={ref_q:.3f} (-32.71% error)"
                )
            else:
                issues.append(f"Manning Q mismatch: claimed_Q={cq:.3f} vs true Q={ref_q:.3f}")

    if "claimed_Q_max_gravity" in spec:
        cqm = float(spec["claimed_Q_max_gravity"])
        ref_qm = res["Q_max_gravity"]
        if ref_qm > 0 and abs(cqm - ref_qm) / ref_qm > tol:
            if abs(cqm - res["Q_full"]) / res["Q_full"] <= 0.015:
                issues.append(
                    f"Claimed Q_max_gravity={cqm:.3f} equals Q_full (y/D=1.0), "
                    f"under-predicting true peak gravity Q_max={ref_qm:.3f} (1.0757*Q_full at y/D=0.9382) by -7.04%"
                )
            else:
                issues.append(
                    f"Q_max_gravity mismatch: claimed={cqm:.3f} vs true={ref_qm:.3f}"
                )

    if spec.get("claimed_full_is_max_gravity") is True:
        issues.append(
            "False claim that full-bore flow (y/D=1.0) is max gravity discharge; peak occurs at y/D=0.9382 (1.0757*Q_full)"
        )

    if "claimed_S_req" in spec and "target_Q" in spec:
        tq = float(spec["target_Q"])
        geom = circular_partial_geometry(D, y_val)
        S_req_true = ((tq * n) / (res["k_u"] * geom["A"] * (geom["R_h"] ** (2.0 / 3.0)))) ** 2
        cs = float(spec["claimed_S_req"])
        if S_req_true > 0 and abs(cs - S_req_true) / S_req_true > tol:
            issues.append(
                f"Required Manning slope mismatch: claimed_S_req={cs:.6f} vs true={S_req_true:.6f}"
            )

    if issues:
        return {
            "passed": False,
            "code": "WAVE95_HEC22_MANNING_PARTIAL_PIPE_FAIL",
            "detail": "; ".join(issues),
            "computed": res,
        }
    return {"passed": True, "computed": res}


# ---------------------------------------------------------------------------
# 2. FHWA HDS-5 Culvert Headwater (Inlet vs Outlet Control) & HEC-22 HGL/Vel
# ---------------------------------------------------------------------------
HDS5_CIRCULAR_CONCRETE_INLET: Dict[str, Dict[str, float]] = {
    "square_edge_headwall": {"K": 0.0098, "M": 2.0, "c": 0.0398, "Y": 0.67, "k_e": 0.5, "k_s": -0.5},
    "groove_end_headwall": {"K": 0.0018, "M": 2.0, "c": 0.0292, "Y": 0.74, "k_e": 0.2, "k_s": -0.5},
    "groove_end_projecting": {"K": 0.0045, "M": 2.0, "c": 0.0317, "Y": 0.69, "k_e": 0.2, "k_s": -0.5},
}


def circular_critical_depth(D: float, Q: float, g: float = 32.2) -> float:
    """Solve Q^2 * T / (g * A^3) = 1 for critical depth d_c in (0, D)."""
    if Q <= 0.0:
        return 0.0
    lo, hi = 1e-6 * D, 0.9999 * D
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        geom = circular_partial_geometry(D, mid)
        A, T = geom["A"], geom["T"]
        if A <= 0.0:
            lo = mid
            continue
        lhs = (Q * Q * T) / (g * (A ** 3))
        if lhs > 1.0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def compute_hds5_culvert_headwater(spec: Dict[str, Any]) -> Dict[str, float]:
    """FHWA HDS-5 circular concrete culvert inlet & outlet control headwater."""
    D = float(spec["D"])
    n = float(spec["n"])
    S_0 = float(spec["S_0"])
    L = float(spec["L"])
    Q = float(spec["Q"])
    TW = float(spec["TW"])
    unit_system = str(spec.get("unit_system", "IP")).upper()
    is_ip = unit_system in ("IP", "US", "USC", "FT")

    g = float(spec.get("g", 32.2 if is_ip else 9.81))
    C_f = 29.0 if is_ip else 19.63
    K_u = 1.0 if is_ip else 1.811

    inlet_type = str(spec.get("inlet_type", "square_edge_headwall"))
    coeffs = HDS5_CIRCULAR_CONCRETE_INLET.get(inlet_type, HDS5_CIRCULAR_CONCRETE_INLET["square_edge_headwall"])
    k_e = float(spec.get("k_e", coeffs["k_e"]))
    c_in = float(spec.get("c_in", coeffs["c"]))
    Y_in = float(spec.get("Y_in", coeffs["Y"]))
    k_s = float(spec.get("k_s", coeffs["k_s"]))

    A_full = math.pi * D * D / 4.0
    R_h = D / 4.0
    V = Q / A_full
    vh = (V * V) / (2.0 * g)

    # Submerged inlet control (Form 1, valid for K_u*Q/(A*D^0.5) >= 4.0)
    q_factor = (K_u * Q) / (A_full * math.sqrt(D))
    HW_in = D * (c_in * (q_factor ** 2) + Y_in + k_s * S_0)

    # Outlet control full-flow head loss
    friction_term = (C_f * (n ** 2) * L) / (R_h ** (4.0 / 3.0))
    H_loss = (1.0 + k_e + friction_term) * vh
    d_c = float(spec["d_c"]) if "d_c" in spec else circular_critical_depth(D, Q, g=g)
    h_o = max(TW, 0.5 * (d_c + D))
    HW_out = H_loss + h_o - L * S_0

    HW_gov = max(HW_in, HW_out)
    gov_mode = "inlet" if HW_in >= HW_out else "outlet"

    return {
        "V": V,
        "vh": vh,
        "d_c": d_c,
        "h_o": h_o,
        "H_loss": H_loss,
        "HW_in": HW_in,
        "HW_out": HW_out,
        "HW_governing": HW_gov,
        "governing_control": gov_mode,
        "q_factor": q_factor,
    }


def verify_hds5_culvert_headwater_hgl(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 2: WAVE95_HDS5_CULVERT_HEADWATER_HGL_FAIL."""
    res = compute_hds5_culvert_headwater(spec)
    unit_system = str(spec.get("unit_system", "IP")).upper()
    is_ip = unit_system in ("IP", "US", "USC", "FT")
    tol = float(spec.get("rel_tol", 0.02))
    issues: List[str] = []

    if "claimed_HW" in spec:
        chw = float(spec["claimed_HW"])
        gov = res["HW_governing"]
        if gov > 0 and abs(chw - gov) / gov > tol:
            issues.append(
                f"Governing culvert headwater mismatch: claimed_HW={chw:.4f} vs "
                f"HW_gov=max(HW_in={res['HW_in']:.4f}, HW_out={res['HW_out']:.4f})={gov:.4f} ({res['governing_control']} control)"
            )

    if "claimed_control" in spec:
        cc = str(spec["claimed_control"]).strip().lower()
        if cc != res["governing_control"]:
            issues.append(
                f"Wrong governing control: claimed '{cc}' but '{res['governing_control']}' governs "
                f"(HW_in={res['HW_in']:.4f}, HW_out={res['HW_out']:.4f})"
            )

    if spec.get("check_velocity_bounds", False):
        v_min = float(spec.get("v_min", 2.0 if is_ip else 0.6))
        v_max = float(spec.get("v_max", 10.0 if is_ip else 3.05))
        V_check = float(spec.get("V_check", res["V"]))
        if V_check < v_min:
            issues.append(f"HEC-22 self-cleansing velocity violation: V={V_check:.3f} < {v_min:.2f}")
        if V_check > v_max:
            issues.append(f"HEC-22 max velocity violation: V={V_check:.3f} > {v_max:.2f}")

    if "rim_elevation" in spec and "hgl_elevation" in spec:
        rim = float(spec["rim_elevation"])
        hgl = float(spec["hgl_elevation"])
        min_clr = float(spec.get("min_rim_clearance", 0.0))
        if rim - hgl < min_clr:
            issues.append(
                f"HEC-22 HGL surcharge violation: HGL={hgl:.3f} exceeds Rim={rim:.3f} (clearance={rim - hgl:.3f} < {min_clr:.3f})"
            )

    if issues:
        return {
            "passed": False,
            "code": "WAVE95_HDS5_CULVERT_HEADWATER_HGL_FAIL",
            "detail": "; ".join(issues),
            "computed": res,
        }
    return {"passed": True, "computed": res}


# ---------------------------------------------------------------------------
# 3. IEEE Std C37.112-2018 & IEC 60255-151 Inverse-Time Overcurrent Relays
# ---------------------------------------------------------------------------
IEEE_C37112_CURVES: Dict[str, Dict[str, float]] = {
    "MI": {"A": 0.0515, "B": 0.1140, "p": 0.02, "t_r": 4.85},
    "U1": {"A": 0.0515, "B": 0.1140, "p": 0.02, "t_r": 4.85},
    "VI": {"A": 19.61, "B": 0.4910, "p": 2.00, "t_r": 21.6},
    "U2": {"A": 19.61, "B": 0.4910, "p": 2.00, "t_r": 21.6},
    "EI": {"A": 28.2, "B": 0.1217, "p": 2.00, "t_r": 29.1},
    "U3": {"A": 28.2, "B": 0.1217, "p": 2.00, "t_r": 29.1},
}

IEC_60255_CURVES: Dict[str, Dict[str, float]] = {
    "SI": {"k": 0.14, "alpha": 0.02},
    "VI": {"k": 13.5, "alpha": 1.0},
    "EI": {"k": 80.0, "alpha": 2.0},
    "LTI": {"k": 120.0, "alpha": 1.0},
}


def compute_relay_trip_time(
    standard: str,
    curve: str,
    I_fault: float,
    I_pickup: float,
    dial: float,
    ieee_dial_mode: str = "direct",
) -> Dict[str, Any]:
    """Compute exact trip time for IEEE C37.112-2018 or IEC 60255-151 relay."""
    if I_pickup <= 0.0:
        raise ValueError("I_pickup must be > 0")
    M = I_fault / I_pickup
    if M <= 1.0:
        return {"trips": False, "M": M, "t_trip": math.inf}

    std = standard.strip().upper()
    crv = curve.strip().upper()
    if std.startswith("IEEE"):
        c = IEEE_C37112_CURVES[crv]
        scale = dial / 7.0 if ieee_dial_mode == "normalized_7" else dial
        t_trip = scale * (c["A"] / ((M ** c["p"]) - 1.0) + c["B"])
        t_no_B = scale * (c["A"] / ((M ** c["p"]) - 1.0))
        return {"trips": True, "M": M, "t_trip": t_trip, "t_without_B": t_no_B, "scale": scale}
    elif std.startswith("IEC"):
        c = IEC_60255_CURVES[crv]
        t_trip = dial * (c["k"] / ((M ** c["alpha"]) - 1.0))
        return {"trips": True, "M": M, "t_trip": t_trip, "scale": dial}
    else:
        raise ValueError(f"Unsupported relay standard: {standard}")


def verify_ieee_c37112_iec_curve(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 3: WAVE95_IEEE_C37112_IEC_CURVE_FAIL."""
    standard = str(spec["standard"])
    curve = str(spec["curve"])
    I_fault = float(spec["I_fault"])
    I_pickup = float(spec["I_pickup"])
    dial = float(spec["dial"])
    dial_mode = str(spec.get("ieee_dial_mode", "direct"))
    tol = float(spec.get("rel_tol", 0.02))

    res = compute_relay_trip_time(standard, curve, I_fault, I_pickup, dial, ieee_dial_mode=dial_mode)
    issues: List[str] = []

    if not res["trips"]:
        if spec.get("claimed_trips") is True or (
            "claimed_t_trip" in spec and math.isfinite(float(spec["claimed_t_trip"]))
        ):
            issues.append(
                f"Non-trip pickup violation: M={res['M']:.4f} <= 1.0 (I_fault={I_fault} <= I_pickup={I_pickup}) cannot trip"
            )
    elif "claimed_t_trip" in spec:
        ct = float(spec["claimed_t_trip"])
        ref = res["t_trip"]
        if abs(ct - ref) / ref > tol:
            diag: List[str] = []
            if standard.upper().startswith("IEEE"):
                if "t_without_B" in res and abs(ct - res["t_without_B"]) / res["t_without_B"] <= 0.02:
                    diag.append("omitted IEEE B-floor constant")
                alt_mode = "normalized_7" if dial_mode == "direct" else "direct"
                alt_res = compute_relay_trip_time(standard, curve, I_fault, I_pickup, dial, ieee_dial_mode=alt_mode)
                if abs(ct - alt_res["t_trip"]) / alt_res["t_trip"] <= 0.02:
                    diag.append(f"TD vs TD/7 7x scaling mismatch (expected {dial_mode})")
                if curve.upper() in IEC_60255_CURVES:
                    iec_res = compute_relay_trip_time("IEC", curve, I_fault, I_pickup, dial)
                    if abs(ct - iec_res["t_trip"]) / iec_res["t_trip"] <= 0.02:
                        diag.append("swapped IEEE C37.112 constants for IEC 60255-151")
            suffix = f" ({', '.join(diag)})" if diag else ""
            issues.append(f"Relay trip time mismatch: claimed={ct:.6f}s vs true={ref:.6f}s{suffix}")

    if issues:
        return {
            "passed": False,
            "code": "WAVE95_IEEE_C37112_IEC_CURVE_FAIL",
            "detail": "; ".join(issues),
            "computed": res,
        }
    return {"passed": True, "computed": res}


# ---------------------------------------------------------------------------
# 4. IEEE Std 242 Relay Coordination Time Interval (CTI)
# ---------------------------------------------------------------------------
def verify_relay_cti_coordination(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 4: WAVE95_RELAY_CTI_COORDINATION_FAIL."""
    I_fault = float(spec["I_fault"])
    p = spec["primary"]
    b = spec["backup"]
    relay_tech = str(spec.get("relay_tech", "digital")).strip().lower()
    min_cti = float(spec.get("min_cti", 0.30 if relay_tech == "electromechanical" else 0.20))
    tol = float(spec.get("rel_tol", 0.02))

    r_p = compute_relay_trip_time(
        p["standard"], p["curve"], I_fault, float(p["I_pickup"]), float(p["dial"]),
        ieee_dial_mode=str(p.get("ieee_dial_mode", "direct")),
    )
    r_b = compute_relay_trip_time(
        b["standard"], b["curve"], I_fault, float(b["I_pickup"]), float(b["dial"]),
        ieee_dial_mode=str(b.get("ieee_dial_mode", "direct")),
    )

    issues: List[str] = []
    if not r_p["trips"] or not r_b["trips"]:
        issues.append(f"Coordination invalid: non-tripping relay (M1={r_p['M']:.3f}, M2={r_b['M']:.3f})")
        return {
            "passed": False,
            "code": "WAVE95_RELAY_CTI_COORDINATION_FAIL",
            "detail": "; ".join(issues),
            "computed": {"primary": r_p, "backup": r_b},
        }

    cti_true = r_b["t_trip"] - r_p["t_trip"]
    coordinated = cti_true >= min_cti - 1e-9

    if "claimed_CTI" in spec:
        ccti = float(spec["claimed_CTI"])
        if abs(ccti - cti_true) > max(1e-3, tol * abs(cti_true)):
            # Check M1 reuse trap for backup relay
            r_b_wrong_m = compute_relay_trip_time(
                b["standard"], b["curve"], I_fault, float(p["I_pickup"]), float(b["dial"]),
                ieee_dial_mode=str(b.get("ieee_dial_mode", "direct")),
            )
            cti_wrong_m = r_b_wrong_m["t_trip"] - r_p["t_trip"]
            if abs(ccti - cti_wrong_m) <= max(2e-3, 0.02 * abs(cti_wrong_m)):
                issues.append(
                    f"Backup relay reused primary M1={r_p['M']:.2f} instead of M2={r_b['M']:.2f}: "
                    f"claimed_CTI={ccti:.4f}s vs true CTI={cti_true:.4f}s"
                )
            else:
                issues.append(f"CTI mismatch: claimed_CTI={ccti:.4f}s vs true CTI={cti_true:.4f}s")

    if "claimed_coordinated" in spec:
        if bool(spec["claimed_coordinated"]) != coordinated:
            issues.append(
                f"Coordination verdict mismatch: claimed_coordinated={spec['claimed_coordinated']} "
                f"but CTI={cti_true:.4f}s vs min_CTI={min_cti:.2f}s ({relay_tech})"
            )

    if spec.get("require_coordinated", False) and not coordinated:
        issues.append(
            f"CTI violation: CTI={cti_true:.4f}s < min_CTI={min_cti:.2f}s ({relay_tech})"
        )

    computed = {
        "t_primary": r_p["t_trip"],
        "t_backup": r_b["t_trip"],
        "M_primary": r_p["M"],
        "M_backup": r_b["M"],
        "CTI": cti_true,
        "min_CTI": min_cti,
        "coordinated": coordinated,
    }
    if issues:
        return {
            "passed": False,
            "code": "WAVE95_RELAY_CTI_COORDINATION_FAIL",
            "detail": "; ".join(issues),
            "computed": computed,
        }
    return {"passed": True, "computed": computed}


# ---------------------------------------------------------------------------
# 5 & 6. AdaCompute-GBM (arXiv:2604.14853v1) Lagrangian Dual Budget Allocation
# ---------------------------------------------------------------------------
def adacompute_oracle_policy(
    acc_matrix: Sequence[Sequence[float]],
    costs: Sequence[float],
    lam: float,
    tie_tol: float = 1e-12,
) -> Tuple[List[int], float, float]:
    """Per-query oracle b*(x; lam) = argmax_b [Acc(x, b) - lam * C(b)],
    breaking ties deterministically in favor of the cheaper budget (Theorem 1).
    """
    n = len(acc_matrix)
    k = len(costs)
    order = sorted(range(k), key=lambda idx: costs[idx])
    chosen: List[int] = []
    total_acc = 0.0
    total_cost = 0.0
    for row in acc_matrix:
        best_idx = order[0]
        best_val = row[best_idx] - lam * costs[best_idx]
        for idx in order[1:]:
            val = row[idx] - lam * costs[idx]
            # Strictly greater (> tie_tol) required to pick a more expensive tier
            if val > best_val + tie_tol:
                best_val = val
                best_idx = idx
        chosen.append(best_idx)
        total_acc += row[best_idx]
        total_cost += costs[best_idx]
    return chosen, total_acc / max(1, n), total_cost / max(1, n)


def solve_adacompute_lagrangian_dual(
    acc_matrix: Sequence[Sequence[float]],
    costs: Sequence[float],
    budget_B: float,
    lam_max: float = 5.0,
    iters: int = 50,
) -> Dict[str, Any]:
    """Binary search for dual multiplier lambda* s.t. C_bar(lambda*) <= B (Alg. 1)."""
    c_min = min(costs)
    c_max = max(costs)
    if budget_B < c_min - 1e-12:
        return {"feasible": False, "reason": f"Budget B={budget_B} < min cost {c_min}"}

    # Boundary check: lambda = 0 (non-binding constraint)
    chosen0, acc0, cost0 = adacompute_oracle_policy(acc_matrix, costs, 0.0)
    if cost0 <= budget_B + 1e-12:
        return {
            "feasible": True,
            "lambda_star": 0.0,
            "chosen_indices": chosen0,
            "avg_acc": acc0,
            "avg_cost": cost0,
            "binding": False,
        }

    lo, hi = 0.0, lam_max
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        _, _, c_mid = adacompute_oracle_policy(acc_matrix, costs, mid)
        if c_mid > budget_B:
            lo = mid
        else:
            hi = mid

    chosen, acc_hi, cost_hi = adacompute_oracle_policy(acc_matrix, costs, hi)
    return {
        "feasible": True,
        "lambda_star": hi,
        "chosen_indices": chosen,
        "avg_acc": acc_hi,
        "avg_cost": cost_hi,
        "binding": True,
        "c_min": c_min,
        "c_max": c_max,
    }


def verify_adacompute_lagrangian_dual(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 5: WAVE95_ADACOMPUTE_LAGRANGIAN_DUAL_FAIL."""
    acc_matrix = spec["acc_matrix"]
    costs = [float(c) for c in spec["costs"]]
    budget_B = float(spec["budget_B"])
    lam_max = float(spec.get("lam_max", 5.0))
    res = solve_adacompute_lagrangian_dual(acc_matrix, costs, budget_B, lam_max=lam_max)

    issues: List[str] = []
    if not res.get("feasible", False):
        issues.append(res.get("reason", "Infeasible budget"))
    else:
        if "claimed_lambda" in spec:
            clam = float(spec["claimed_lambda"])
            # Evaluate policy at claimed_lambda to check feasibility & optimality
            _, c_acc, c_cost = adacompute_oracle_policy(acc_matrix, costs, clam)
            if c_cost > budget_B + 1e-6:
                issues.append(
                    f"Claimed dual multiplier lambda={clam:.4f} violates budget: avg_cost={c_cost:.4f} > B={budget_B:.4f} "
                    f"(true lambda*={res['lambda_star']:.4f}, cost={res['avg_cost']:.4f})"
                )
            elif abs(clam - res["lambda_star"]) > float(spec.get("lam_tol", 0.05)) and c_acc < res["avg_acc"] - 1e-3:
                issues.append(
                    f"Suboptimal lambda={clam:.4f} (acc={c_acc:.4f}) vs true lambda*={res['lambda_star']:.4f} (acc={res['avg_acc']:.4f})"
                )
        if "claimed_chosen_indices" in spec:
            cidx = list(spec["claimed_chosen_indices"])
            if cidx != res["chosen_indices"]:
                issues.append(
                    f"Per-query oracle allocation mismatch: claimed={cidx} vs true={res['chosen_indices']} "
                    f"(check cheaper-budget tie-breaking at lambda*={res['lambda_star']:.4f})"
                )

    if issues:
        return {
            "passed": False,
            "code": "WAVE95_ADACOMPUTE_LAGRANGIAN_DUAL_FAIL",
            "detail": "; ".join(issues),
            "computed": res,
        }
    return {"passed": True, "computed": res}


def verify_adacompute_budget_feasibility(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 6: WAVE95_ADACOMPUTE_BUDGET_FEASIBILITY_FAIL."""
    costs = [float(c) for c in spec["costs"]]
    budget_B = float(spec["budget_B"])
    chosen_indices = [int(i) for i in spec["chosen_indices"]]
    eps_imitation = float(spec.get("imitation_error_eps", 0.0))

    c_min, c_max = min(costs), max(costs)
    n = max(1, len(chosen_indices))
    avg_cost = sum(costs[i] for i in chosen_indices) / n
    primal_bound = budget_B + eps_imitation * (c_max - c_min)

    issues: List[str] = []
    if budget_B < c_min - 1e-9:
        issues.append(f"Target budget B={budget_B:.3f} below minimum tier cost {c_min:.3f}")
    if avg_cost > primal_bound + 1e-6:
        issues.append(
            f"Budget feasibility violated: avg_cost={avg_cost:.4f} > B'={primal_bound:.4f} "
            f"(B={budget_B:.4f}, eps={eps_imitation:.4f}, span={c_max - c_min:.3f})"
        )

    # Check if any query picked a strictly dominated tier (higher cost, <= accuracy)
    if "acc_matrix" in spec:
        acc_matrix = spec["acc_matrix"]
        for q_idx, (row, pick) in enumerate(zip(acc_matrix, chosen_indices)):
            for alt_idx in range(len(costs)):
                if costs[alt_idx] < costs[pick] and row[alt_idx] >= row[pick] - 1e-12:
                    issues.append(
                        f"Query {q_idx} selected strictly dominated tier {pick} (cost={costs[pick]}, acc={row[pick]:.3f}) "
                        f"over cheaper tier {alt_idx} (cost={costs[alt_idx]}, acc={row[alt_idx]:.3f})"
                    )
                    break

    computed = {"avg_cost": avg_cost, "primal_bound": primal_bound, "c_min": c_min, "c_max": c_max}
    if issues:
        return {
            "passed": False,
            "code": "WAVE95_ADACOMPUTE_BUDGET_FEASIBILITY_FAIL",
            "detail": "; ".join(issues),
            "computed": computed,
        }
    return {"passed": True, "computed": computed}


# ---------------------------------------------------------------------------
# Unified Wave 95 Guard Runner & Repair Hint
# ---------------------------------------------------------------------------
def run_wave95_hec22_c37112_adacompute_guard(
    hec22_manning_spec: Optional[Dict[str, Any]] = None,
    hds5_culvert_spec: Optional[Dict[str, Any]] = None,
    c37112_relay_spec: Optional[Dict[str, Any]] = None,
    relay_cti_spec: Optional[Dict[str, Any]] = None,
    adacompute_dual_spec: Optional[Dict[str, Any]] = None,
    adacompute_budget_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking_errors: List[Dict[str, Any]] = []
    checks: Dict[str, Any] = {}

    dispatch = [
        ("hec22_manning", hec22_manning_spec, verify_hec22_manning_partial_pipe),
        ("hds5_culvert", hds5_culvert_spec, verify_hds5_culvert_headwater_hgl),
        ("c37112_relay", c37112_relay_spec, verify_ieee_c37112_iec_curve),
        ("relay_cti", relay_cti_spec, verify_relay_cti_coordination),
        ("adacompute_dual", adacompute_dual_spec, verify_adacompute_lagrangian_dual),
        ("adacompute_budget", adacompute_budget_spec, verify_adacompute_budget_feasibility),
    ]
    for name, sp, fn in dispatch:
        if sp is not None:
            r = fn(sp)
            checks[name] = r
            if not r["passed"]:
                blocking_errors.append({"code": r["code"], "detail": r["detail"]})

    return {"passed": len(blocking_errors) == 0, "blocking_errors": blocking_errors, "checks": checks}


def build_w95_hec22_c37112_adacompute_hint(findings: Any) -> str:
    text = str(findings)
    hints: List[str] = []
    if "WAVE95_HEC22_MANNING_PARTIAL_PIPE_FAIL" in text or "Manning" in text:
        hints.append(
            "HEC-22 Manning: include k_u=1.486 in US Customary IP (1.0 SI); peak gravity flow in circular pipes is Q_max=1.0757*Q_full at y/D=0.9382, not y/D=1.0."
        )
    if "WAVE95_HDS5_CULVERT_HEADWATER_HGL_FAIL" in text or "culvert" in text.lower():
        hints.append(
            "HDS-5 Culvert: compute both HW_in and HW_out = H + max(TW,(d_c+D)/2) - L*S_0 (C_f=29 IP / 19.63 SI) and report governing HW = max(HW_in, HW_out); keep V in [2-3, 10] ft/s and HGL <= Rim."
        )
    if "WAVE95_IEEE_C37112_IEC_CURVE_FAIL" in text or "C37.112" in text:
        hints.append(
            "IEEE C37.112-2018 vs IEC 60255-151: keep IEEE B-floor constant, verify direct TD vs normalized TD/7 (7x), never mix IEEE/IEC constants, and require M = I_fault/I_pickup > 1.0."
        )
    if "WAVE95_RELAY_CTI_COORDINATION_FAIL" in text or "CTI" in text:
        hints.append(
            "IEEE 242 CTI: compute backup M2 = I_fault/I_pickup_backup separately (never reuse M1) and verify CTI = t_backup - t_primary >= 0.20s (digital) or 0.30s (electromechanical)."
        )
    if "WAVE95_ADACOMPUTE" in text:
        hints.append(
            "AdaCompute-GBM (arXiv:2604.14853v1): solve Lagrangian dual bisection for lambda* with cheaper-budget tie-breaking so avg_cost <= B + eps*(C_max-C_min) and avoid dominated effort tiers."
        )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# Self-Test Suite (6/6 Clean PASS + 6/6 Sabotage CAUGHT)
# ---------------------------------------------------------------------------
def run_wave95_selftest() -> Dict[str, Any]:
    # --- 1. HEC-22 Manning & Partially-Full Pipe (36-in RCP benchmark) ---
    c1 = verify_hec22_manning_partial_pipe({
        "D": 3.0, "n": 0.013, "S": 0.005, "unit_system": "IP",
        "claimed_Q": 47.163, "claimed_Q_max_gravity": 50.733,
    })
    assert c1["passed"], f"Clean 1 failed: {c1}"
    s1 = verify_hec22_manning_partial_pipe({
        "D": 3.0, "n": 0.013, "S": 0.005, "unit_system": "IP",
        "claimed_Q": 31.738, "claimed_Q_max_gravity": 47.163,
    })
    assert not s1["passed"] and s1["code"] == "WAVE95_HEC22_MANNING_PARTIAL_PIPE_FAIL"

    # --- 2. HDS-5 Culvert Headwater (36-in RCP, TW=3.5 ft -> HW_out=5.1215 governs over HW_in=4.4121) ---
    c2 = verify_hds5_culvert_headwater_hgl({
        "D": 3.0, "n": 0.013, "S_0": 0.005, "L": 120.0, "Q": 55.0, "TW": 3.5,
        "inlet_type": "square_edge_headwall", "unit_system": "IP",
        "claimed_HW": 5.1215, "claimed_control": "outlet",
        "check_velocity_bounds": True, "rim_elevation": 106.0, "hgl_elevation": 105.12,
    })
    assert c2["passed"], f"Clean 2 failed: {c2}"
    s2 = verify_hds5_culvert_headwater_hgl({
        "D": 3.0, "n": 0.013, "S_0": 0.005, "L": 120.0, "Q": 55.0, "TW": 3.5,
        "inlet_type": "square_edge_headwall", "unit_system": "IP",
        "claimed_HW": 4.4121, "claimed_control": "inlet",
    })
    assert not s2["passed"] and s2["code"] == "WAVE95_HDS5_CULVERT_HEADWATER_HGL_FAIL"

    # --- 3. IEEE C37.112-2018 VI Relay (I_p=400A, TD=1.5, I_f=4800A -> t=0.942199s) ---
    c3 = verify_ieee_c37112_iec_curve({
        "standard": "IEEE", "curve": "VI", "I_fault": 4800.0, "I_pickup": 400.0,
        "dial": 1.5, "ieee_dial_mode": "direct", "claimed_t_trip": 0.942199,
    })
    assert c3["passed"], f"Clean 3 failed: {c3}"
    s3 = verify_ieee_c37112_iec_curve({
        "standard": "IEEE", "curve": "VI", "I_fault": 4800.0, "I_pickup": 400.0,
        "dial": 1.5, "ieee_dial_mode": "direct", "claimed_t_trip": 0.205699,  # dropped B
    })
    assert not s3["passed"] and s3["code"] == "WAVE95_IEEE_C37112_IEC_CURVE_FAIL"

    # --- 4. IEEE 242 CTI Coordination (I_p1=400A TD1=1.5, I_p2=600A TD2=2.5, I_f=4800A -> CTI=1.063475s) ---
    c4 = verify_relay_cti_coordination({
        "I_fault": 4800.0, "relay_tech": "digital",
        "primary": {"standard": "IEEE", "curve": "VI", "I_pickup": 400.0, "dial": 1.5},
        "backup": {"standard": "IEEE", "curve": "VI", "I_pickup": 600.0, "dial": 2.5},
        "claimed_CTI": 1.063475, "claimed_coordinated": True,
    })
    assert c4["passed"], f"Clean 4 failed: {c4}"
    s4 = verify_relay_cti_coordination({
        "I_fault": 4800.0, "relay_tech": "digital",
        "primary": {"standard": "IEEE", "curve": "VI", "I_pickup": 400.0, "dial": 1.5},
        "backup": {"standard": "IEEE", "curve": "VI", "I_pickup": 600.0, "dial": 2.5},
        "claimed_CTI": 0.628133,  # M1=12 reused for backup!
    })
    assert not s4["passed"] and s4["code"] == "WAVE95_RELAY_CTI_COORDINATION_FAIL"

    # --- 5. AdaCompute-GBM Lagrangian Dual Bisection ---
    acc_mat = [
        [0.95, 0.95, 0.95, 0.95],  # easy: tie -> cheaper tier 0
        [0.40, 0.65, 0.80, 0.82],  # medium: gains strongly at tier 1-2
        [0.30, 0.50, 0.72, 0.88],  # hard: gains up to tier 3
        [0.90, 0.90, 0.90, 0.90],  # easy: tie -> cheaper tier 0
    ]
    costs = [1.0, 2.0, 4.0, 8.0]
    sol = solve_adacompute_lagrangian_dual(acc_mat, costs, budget_B=2.5)
    c5 = verify_adacompute_lagrangian_dual({
        "acc_matrix": acc_mat, "costs": costs, "budget_B": 2.5,
        "claimed_lambda": sol["lambda_star"], "claimed_chosen_indices": sol["chosen_indices"],
    })
    assert c5["passed"], f"Clean 5 failed: {c5}"
    s5 = verify_adacompute_lagrangian_dual({
        "acc_matrix": acc_mat, "costs": costs, "budget_B": 2.5,
        "claimed_lambda": 0.0, "claimed_chosen_indices": [1, 3, 3, 1],  # violates B & tie-break
    })
    assert not s5["passed"] and s5["code"] == "WAVE95_ADACOMPUTE_LAGRANGIAN_DUAL_FAIL"

    # --- 6. AdaCompute-GBM Global Budget Feasibility & Dominated Tier Guard ---
    c6 = verify_adacompute_budget_feasibility({
        "acc_matrix": acc_mat, "costs": costs, "budget_B": 2.5,
        "chosen_indices": sol["chosen_indices"], "imitation_error_eps": 0.02,
    })
    assert c6["passed"], f"Clean 6 failed: {c6}"
    s6 = verify_adacompute_budget_feasibility({
        "acc_matrix": acc_mat, "costs": costs, "budget_B": 2.5,
        "chosen_indices": [1, 3, 3, 1], "imitation_error_eps": 0.0,
    })
    assert not s6["passed"] and s6["code"] == "WAVE95_ADACOMPUTE_BUDGET_FEASIBILITY_FAIL"

    return {
        "passed": True,
        "wave": 95,
        "version": "v10.82",
        "guards_verified": 6,
        "clean_passed": 6,
        "sabotage_caught": 6,
        "adacompute_lambda_star": round(sol["lambda_star"], 6),
        "adacompute_avg_cost": round(sol["avg_cost"], 4),
    }


if __name__ == "__main__":
    print(run_wave95_selftest())
