"""APEX-HERMES v10.75 (Wave 88):
Closed-Loop Hydraulic/HVAC Network Balance (Hardy-Cross / Nodal Mass + Loop Energy),
ASME B31.8 / 49 CFR 192 Gas Pipeline MAOP & ASME B31.1 Power Piping Wall/Mill Tolerance,
and IEC 60909-0:2016 Short-Circuit Current (c-factor, Transformer K_T, Peak i_p / kappa).

Zero external dependencies (pure Python stdlib). Deterministic, audit-grade physics guards.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. Closed-Loop Hydraulic / HVAC Network Balance (Hardy-Cross / GGA check)
# ---------------------------------------------------------------------------

def hazen_williams_resistance_si(length_m: float, diameter_m: float, c_hw: float) -> float:
    """SI Hazen-Williams pipe resistance R_e such that h_f = R_e * Q * |Q|^(0.852)."""
    if length_m <= 0.0 or diameter_m <= 0.0 or c_hw <= 0.0:
        raise ValueError("Hazen-Williams parameters L, D, C must be strictly positive.")
    return 10.67 * length_m / ((c_hw ** 1.852) * (diameter_m ** 4.8704))


def _pipe_resistance_and_exponent(pipe: Dict[str, Any], default_n: float = 1.852) -> Tuple[float, float]:
    n = float(pipe.get("n", default_n))
    if "R" in pipe and pipe["R"] is not None:
        return float(pipe["R"]), n
    L_m = float(pipe["L_m"])
    D_m = float(pipe["D_m"])
    C = float(pipe["C"])
    return hazen_williams_resistance_si(L_m, D_m, C), n


def solve_hardy_cross(
    pipes: Sequence[Dict[str, Any]],
    loops: Sequence[Dict[str, Any]],
    default_n: float = 1.852,
    max_iter: int = 200,
    tol_q: float = 1e-10,
) -> Dict[str, Any]:
    """Run deterministic Hardy-Cross loop relaxation starting from initial mass-balanced flows."""
    flows: Dict[str, float] = {str(p["id"]): float(p["Q_m3s"]) for p in pipes}
    res_map: Dict[str, Tuple[float, float]] = {
        str(p["id"]): _pipe_resistance_and_exponent(p, default_n=default_n) for p in pipes
    }
    iters = 0
    max_dq = 0.0
    for it in range(1, max_iter + 1):
        iters = it
        max_dq = 0.0
        for lp in loops:
            num = 0.0
            den = 0.0
            for pid, sign in lp["edges"]:
                pid_s = str(pid)
                s = float(sign)
                q = flows[pid_s]
                r_e, n_e = res_map[pid_s]
                # Signed head loss along loop traversal direction:
                # If q is defined u->v and sign s = +1 (with u->v) or -1 (against u->v):
                # s * h_f(q) = s * r_e * q * |q|^(n_e - 1)
                hf_signed = s * r_e * q * (abs(q) ** (n_e - 1.0)) if q != 0.0 else 0.0
                num += hf_signed
                # Derivative wrt loop correction dQ: d(s * h_f(q + s*dQ))/d(dQ) = n_e * r_e * |q|^(n_e - 1)
                den += n_e * r_e * (max(abs(q), 1e-12) ** (n_e - 1.0))
            if den <= 0.0:
                continue
            dq = -num / den
            if abs(dq) > max_dq:
                max_dq = abs(dq)
            for pid, sign in lp["edges"]:
                flows[str(pid)] += float(sign) * dq
        if max_dq < tol_q:
            break
    return {"flows_m3s": flows, "iterations": iters, "final_max_dQ": max_dq}


def check_hydraulic_network_balance(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Verify nodal mass conservation, closed-loop energy residual, and Hardy-Cross exponent/step."""
    errors: List[Dict[str, Any]] = []
    nodes: Sequence[Dict[str, Any]] = spec.get("nodes", [])
    pipes: Sequence[Dict[str, Any]] = spec.get("pipes", [])
    loops: Sequence[Dict[str, Any]] = spec.get("loops", [])
    formula = str(spec.get("formula", "hazen_williams")).lower()
    expected_n = 1.852 if "hazen" in formula else float(spec.get("expected_n", 2.0))
    tol_mass = float(spec.get("tol_mass_m3s", 1e-4))
    tol_head = float(spec.get("tol_head_m", 1e-2))
    tol_dq_rel = float(spec.get("tol_dq_rel", 0.02))

    # Exponent trap check (e.g., using n=2.0 on Hazen-Williams under-corrects dQ by -7.4%/step)
    claimed_n = spec.get("claimed_n")
    if claimed_n is not None and abs(float(claimed_n) - expected_n) > 1e-3:
        errors.append({
            "code": "WAVE88_HYDRAULIC_NETWORK_BALANCE_FAIL",
            "detail": (
                f"Wrong head-loss exponent n={float(claimed_n):.3f} for {formula} "
                f"(expected n={expected_n:.3f}; using n=2.0 on Hazen-Williams under-corrects dQ by ~7.4%/step)."
            ),
        })

    # Nodal mass balance: sum(Q_in) - sum(Q_out) - demand = 0 for non-reservoir nodes
    inflow: Dict[str, float] = {}
    for n_obj in nodes:
        inflow[str(n_obj["id"])] = 0.0
    for p in pipes:
        u = str(p["u"])
        v = str(p["v"])
        q = float(p["Q_m3s"])
        inflow[u] = inflow.get(u, 0.0) - q
        inflow[v] = inflow.get(v, 0.0) + q

    max_mass_res = 0.0
    for n_obj in nodes:
        nid = str(n_obj["id"])
        if n_obj.get("fixed_head_m") is not None or n_obj.get("is_reservoir", False):
            continue
        demand = float(n_obj.get("demand_m3s", 0.0))
        res = inflow.get(nid, 0.0) - demand
        if abs(res) > max_mass_res:
            max_mass_res = abs(res)
        if abs(res) > tol_mass:
            errors.append({
                "code": "WAVE88_HYDRAULIC_NETWORK_BALANCE_FAIL",
                "detail": (
                    f"Nodal mass imbalance at node {nid}: sum(Q_in)-sum(Q_out)-demand = {res:+.6f} m3/s "
                    f"(tol={tol_mass:.1e})."
                ),
            })

    # Loop energy conservation: sum(s_{e,l} * h_f(Q_e)) = 0
    pipe_by_id: Dict[str, Dict[str, Any]] = {str(p["id"]): p for p in pipes}
    loop_residuals: Dict[str, float] = {}
    loop_first_dq: Dict[str, float] = {}
    claimed_loop_residuals: Dict[str, float] = spec.get("claimed_loop_residuals_m", {}) or {}
    claimed_dQ_by_loop: Dict[str, float] = spec.get("claimed_dQ_by_loop", {}) or {}
    check_converged = bool(spec.get("check_converged", True))

    for lp in loops:
        lid = str(lp["id"])
        num = 0.0
        den = 0.0
        for pid, sign in lp["edges"]:
            p = pipe_by_id[str(pid)]
            q = float(p["Q_m3s"])
            r_e, n_e = _pipe_resistance_and_exponent(p, default_n=expected_n)
            s = float(sign)
            hf_signed = s * r_e * q * (abs(q) ** (n_e - 1.0)) if q != 0.0 else 0.0
            num += hf_signed
            den += n_e * r_e * (max(abs(q), 1e-12) ** (n_e - 1.0))
        loop_residuals[lid] = num
        dq_exact = (-num / den) if den > 0.0 else 0.0
        loop_first_dq[lid] = dq_exact

        # Catch sign-reversal errors when agent reports a loop head-loss sum
        if lid in claimed_loop_residuals:
            c_res = float(claimed_loop_residuals[lid])
            if abs(c_res - num) > max(tol_head, 0.02 * abs(num)):
                errors.append({
                    "code": "WAVE88_HYDRAULIC_NETWORK_BALANCE_FAIL",
                    "detail": (
                        f"Loop {lid} signed head-loss residual mismatch: claimed={c_res:+.4f} m vs "
                        f"exact={num:+.4f} m (check flow sign reversals along loop traversal)."
                    ),
                })

        # Catch wrong Hardy-Cross first-step dQ (e.g., n=2.0 trap or omitted sign)
        if lid in claimed_dQ_by_loop:
            c_dq = float(claimed_dQ_by_loop[lid])
            if abs(c_dq - dq_exact) > max(1e-5, tol_dq_rel * abs(dq_exact)):
                errors.append({
                    "code": "WAVE88_HYDRAULIC_NETWORK_BALANCE_FAIL",
                    "detail": (
                        f"Loop {lid} Hardy-Cross dQ mismatch: claimed={c_dq:+.6f} m3/s vs "
                        f"exact={dq_exact:+.6f} m3/s (n={expected_n:.3f})."
                    ),
                })

        if check_converged and abs(num) > tol_head:
            errors.append({
                "code": "WAVE88_HYDRAULIC_NETWORK_BALANCE_FAIL",
                "detail": (
                    f"Loop {lid} energy residual not balanced: sum(s*h_f)={num:+.4f} m "
                    f"(tol={tol_head:.4f} m; next Hardy-Cross dQ={dq_exact:+.6f} m3/s)."
                ),
            })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {
            "max_mass_residual_m3s": max_mass_res,
            "loop_residuals_m": loop_residuals,
            "loop_first_dq_m3s": loop_first_dq,
        },
    }


# ---------------------------------------------------------------------------
# 2. ASME B31.8 §841.1.1 / 49 CFR §192.105 Gas Pipeline MAOP
# ---------------------------------------------------------------------------

_B318_CLASS_F: Dict[str, float] = {
    "1_div1": 0.80,
    "1_div2": 0.72,
    "1": 0.72,
    "2": 0.60,
    "3": 0.50,
    "4": 0.40,
}

_B318_TEMP_T_TABLE: List[Tuple[float, float]] = [
    (250.0, 1.000),
    (300.0, 0.967),
    (350.0, 0.933),
    (400.0, 0.900),
    (450.0, 0.867),
]


def asme_b318_temp_factor(temp_f: float) -> float:
    """ASME B31.8 Table 841.1.8-1 / 49 CFR §192.115 temperature derating factor T."""
    if temp_f <= 250.0:
        return 1.000
    if temp_f > 450.0:
        raise ValueError(f"Temperature {temp_f} F exceeds ASME B31.8 / 49 CFR 192.115 table limit (450 F).")
    for i in range(len(_B318_TEMP_T_TABLE) - 1):
        t0, f0 = _B318_TEMP_T_TABLE[i]
        t1, f1 = _B318_TEMP_T_TABLE[i + 1]
        if t0 <= temp_f <= t1:
            return f0 + (f1 - f0) * (temp_f - t0) / (t1 - t0)
    return 0.867


def check_asme_b318_maop(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Verify ASME B31.8 §841.1.1 / 49 CFR §192.105 design pressure P = (2*S*t/D)*F*E*T."""
    errors: List[Dict[str, Any]] = []
    S_psi = float(spec["S_psi"])
    D_in = float(spec["D_in"])
    t_in = float(spec["t_in"])
    class_loc = str(spec.get("class_location", "1")).strip().lower()
    temp_f = float(spec.get("temp_f", 100.0))
    joint_type = str(spec.get("joint_type", "seamless")).strip().lower()
    cfr_strict = bool(spec.get("cfr_192_strict", False))
    rel_tol = float(spec.get("rel_tol", 0.01))

    d_over_t = D_in / t_in
    if d_over_t < 30.0 and not bool(spec.get("allow_thick_wall", False)):
        errors.append({
            "code": "WAVE88_ASME_B318_MAOP_CLASS_TEMP_FAIL",
            "detail": f"D/t={d_over_t:.2f} < 30: thin-wall Barlow formula P=(2St/D)FET does not apply without thick-wall correction.",
        })

    if class_loc not in _B318_CLASS_F:
        errors.append({
            "code": "WAVE88_ASME_B318_MAOP_CLASS_TEMP_FAIL",
            "detail": f"Unknown ASME B31.8 class_location '{class_loc}'.",
        })
        F_exact = 0.72
    else:
        F_exact = _B318_CLASS_F[class_loc]
        if cfr_strict and class_loc == "1_div1" and not bool(spec.get("cfr_192_112_qualified", False)):
            F_exact = 0.72

    try:
        T_exact = asme_b318_temp_factor(temp_f)
    except ValueError as exc:
        errors.append({"code": "WAVE88_ASME_B318_MAOP_CLASS_TEMP_FAIL", "detail": str(exc)})
        T_exact = 0.867

    if "E" in spec and spec["E"] is not None:
        E_exact = float(spec["E"])
    elif "furnace" in joint_type or "butt" in joint_type:
        E_exact = 0.60
    else:
        E_exact = 1.00

    P_exact = (2.0 * S_psi * t_in / D_in) * F_exact * E_exact * T_exact

    if spec.get("claimed_F") is not None and abs(float(spec["claimed_F"]) - F_exact) > 1e-3:
        errors.append({
            "code": "WAVE88_ASME_B318_MAOP_CLASS_TEMP_FAIL",
            "detail": f"Class {class_loc} design factor F mismatch: claimed={float(spec['claimed_F']):.3f} vs exact={F_exact:.3f}.",
        })
    if spec.get("claimed_T") is not None and abs(float(spec["claimed_T"]) - T_exact) > 2e-3:
        errors.append({
            "code": "WAVE88_ASME_B318_MAOP_CLASS_TEMP_FAIL",
            "detail": f"Temperature derating T({temp_f:.1f} F) mismatch: claimed={float(spec['claimed_T']):.3f} vs exact={T_exact:.3f}.",
        })
    if spec.get("claimed_maop_psig") is not None:
        c_p = float(spec["claimed_maop_psig"])
        rel_err = abs(c_p - P_exact) / max(P_exact, 1e-9)
        if rel_err > rel_tol:
            errors.append({
                "code": "WAVE88_ASME_B318_MAOP_CLASS_TEMP_FAIL",
                "detail": (
                    f"ASME B31.8 MAOP mismatch: claimed={c_p:.2f} psig vs exact={P_exact:.2f} psig "
                    f"(rel_err={100.0 * (c_p - P_exact) / P_exact:+.2f}%, F={F_exact:.2f}, E={E_exact:.2f}, T={T_exact:.3f})."
                ),
            })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {
            "D_over_t": d_over_t,
            "F_exact": F_exact,
            "E_exact": E_exact,
            "T_exact": T_exact,
            "P_maop_exact_psig": P_exact,
        },
    }


# ---------------------------------------------------------------------------
# 3. ASME B31.1 §104.1.2 Power Piping Minimum Wall + 12.5% Mill Tolerance
# ---------------------------------------------------------------------------

def asme_b311_y_factor(temp_f: float, material: str = "ferritic") -> float:
    """ASME B31.1 Table 104.1.2(A) coefficient y for ferritic and austenitic steels."""
    mat = material.strip().lower()
    if "austenitic" in mat:
        pts = [(1050.0, 0.4), (1100.0, 0.5), (1150.0, 0.7)]
    else:
        pts = [(900.0, 0.4), (950.0, 0.5), (1000.0, 0.7)]
    if temp_f <= pts[0][0]:
        return pts[0][1]
    if temp_f >= pts[-1][0]:
        return pts[-1][1]
    for i in range(len(pts) - 1):
        t0, y0 = pts[i]
        t1, y1 = pts[i + 1]
        if t0 <= temp_f <= t1:
            return y0 + (y1 - y0) * (temp_f - t0) / (t1 - t0)
    return 0.7


def check_asme_b311_wall_thickness(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Verify ASME B31.1 §104.1.2 t_m = P*D_o/(2*(S*E + P*y)) + A and seamless mill tolerance."""
    errors: List[Dict[str, Any]] = []
    P_psig = float(spec["P_psig"])
    Do_in = float(spec["Do_in"])
    S_psi = float(spec["S_psi"])
    E = float(spec.get("E", 1.0))
    A_in = float(spec.get("A_in", 0.0))
    temp_f = float(spec.get("temp_f", 650.0))
    material = str(spec.get("material", "ferritic"))
    mill_tol = float(spec.get("mill_tol_frac", 0.125))  # 12.5% seamless pipe standard
    rel_tol = float(spec.get("rel_tol", 0.01))

    y_exact = float(spec["y_override"]) if spec.get("y_override") is not None else asme_b311_y_factor(temp_f, material)
    t_p = (P_psig * Do_in) / (2.0 * (S_psi * E + P_psig * y_exact))
    t_m = t_p + A_in
    t_nom_req = t_m / (1.0 - mill_tol)

    if spec.get("claimed_y") is not None and abs(float(spec["claimed_y"]) - y_exact) > 1e-3:
        errors.append({
            "code": "WAVE88_ASME_B311_WALL_MILL_TOL_FAIL",
            "detail": f"ASME B31.1 Table 104.1.2(A) y mismatch: claimed={float(spec['claimed_y']):.3f} vs exact={y_exact:.3f}.",
        })

    if spec.get("claimed_tm_in") is not None:
        c_tm = float(spec["claimed_tm_in"])
        if abs(c_tm - t_m) / max(t_m, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE88_ASME_B311_WALL_MILL_TOL_FAIL",
                "detail": (
                    f"ASME B31.1 t_m mismatch: claimed={c_tm:.5f} in vs exact={t_m:.5f} in "
                    f"(t_p={t_p:.5f} + A={A_in:.5f} in; check corrosion/threading allowance A)."
                ),
            })

    if spec.get("claimed_t_nom_in") is not None:
        c_tnom = float(spec["claimed_t_nom_in"])
        if c_tnom < t_nom_req * (1.0 - rel_tol):
            errors.append({
                "code": "WAVE88_ASME_B311_WALL_MILL_TOL_FAIL",
                "detail": (
                    f"ASME B31.1 ordered nominal wall under-sized: claimed={c_tnom:.5f} in < "
                    f"required t_m/(1-{mill_tol:.3f})={t_nom_req:.5f} in "
                    f"(shortfall={100.0 * (c_tnom - t_nom_req) / t_nom_req:+.2f}%; mill under-tolerance omitted)."
                ),
            })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {
            "y_exact": y_exact,
            "t_p_in": t_p,
            "t_m_in": t_m,
            "t_nom_req_in": t_nom_req,
        },
    }


# ---------------------------------------------------------------------------
# 4-6. IEC 60909-0:2016 Short-Circuit Current Guards (c, K_T, i_p / kappa)
# ---------------------------------------------------------------------------

_IEC60909_C_TABLE: Dict[str, Tuple[float, float]] = {
    "lv_6pct": (1.05, 0.95),
    "lv_10pct": (1.10, 0.90),
    "mv_hv": (1.10, 1.00),
}


def check_iec60909_ik_voltage_factor(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Verify IEC 60909-0:2016 Eq. (33) & Table 1: I''_k = c * U_n / (sqrt(3) * |Z_k|)."""
    errors: List[Dict[str, Any]] = []
    Un_v = float(spec["Un_V"])
    Zk_ohm = float(spec["Zk_ohm"])
    regime = str(spec.get("voltage_regime", "mv_hv")).strip().lower()
    mode = str(spec.get("mode", "max")).strip().lower()
    rel_tol = float(spec.get("rel_tol", 0.01))

    if regime not in _IEC60909_C_TABLE:
        regime = "mv_hv" if Un_v > 1000.0 else "lv_10pct"
    c_max, c_min = _IEC60909_C_TABLE[regime]
    c_exact = c_max if mode == "max" else c_min
    Ik_kA_exact = (c_exact * Un_v) / (math.sqrt(3.0) * Zk_ohm) / 1000.0

    if spec.get("claimed_c") is not None and abs(float(spec["claimed_c"]) - c_exact) > 1e-3:
        errors.append({
            "code": "WAVE88_IEC60909_IK_VOLTAGE_FACTOR_FAIL",
            "detail": f"IEC 60909 Table 1 voltage factor c ({regime}, {mode}) mismatch: claimed={float(spec['claimed_c']):.3f} vs exact={c_exact:.3f}.",
        })

    if spec.get("claimed_Ik_kA") is not None:
        c_ik = float(spec["claimed_Ik_kA"])
        if abs(c_ik - Ik_kA_exact) / max(Ik_kA_exact, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE88_IEC60909_IK_VOLTAGE_FACTOR_FAIL",
                "detail": (
                    f"IEC 60909 I''_k mismatch: claimed={c_ik:.3f} kA vs exact={Ik_kA_exact:.3f} kA "
                    f"(rel_err={100.0 * (c_ik - Ik_kA_exact) / Ik_kA_exact:+.2f}%, c={c_exact:.2f})."
                ),
            })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {"c_exact": c_exact, "Ik_kA_exact": Ik_kA_exact},
    }


def check_iec60909_xfmr_kt(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Verify IEC 60909-0:2016 Clause 6.3.3 Eq. (12a): K_T = 0.95 * c_max / (1 + 0.6 * x_T)."""
    errors: List[Dict[str, Any]] = []
    c_max = float(spec.get("c_max", 1.10))
    x_T = float(spec["x_T_pu"])
    Z_T_ohm = spec.get("Z_T_ohm")
    rel_tol = float(spec.get("rel_tol", 0.01))

    KT_exact = 0.95 * c_max / (1.0 + 0.6 * x_T)
    Z_TK_exact = KT_exact * float(Z_T_ohm) if Z_T_ohm is not None else None

    if spec.get("claimed_KT") is not None:
        c_kt = float(spec["claimed_KT"])
        if abs(c_kt - KT_exact) / max(KT_exact, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE88_IEC60909_XFMR_KT_CORRECTION_FAIL",
                "detail": (
                    f"IEC 60909 Clause 6.3.3 K_T mismatch: claimed={c_kt:.4f} vs exact={KT_exact:.4f} "
                    f"(c_max={c_max:.2f}, x_T={x_T:.4f} pu)."
                ),
            })

    if Z_TK_exact is not None and spec.get("claimed_Z_TK_ohm") is not None:
        c_ztk = float(spec["claimed_Z_TK_ohm"])
        if abs(c_ztk - Z_TK_exact) / max(Z_TK_exact, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE88_IEC60909_XFMR_KT_CORRECTION_FAIL",
                "detail": (
                    f"IEC 60909 corrected transformer impedance Z_TK mismatch: claimed={c_ztk:.5f} ohm vs "
                    f"exact={Z_TK_exact:.5f} ohm (K_T={KT_exact:.4f}; omitting K_T biases I''_k)."
                ),
            })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {"KT_exact": KT_exact, "Z_TK_exact_ohm": Z_TK_exact},
    }


def check_iec60909_peak_ip_kappa(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Verify IEC 60909-0:2016 Clause 8.1.1 Eqs. (56)-(57): i_p = kappa * sqrt(2) * I''_k."""
    errors: List[Dict[str, Any]] = []
    Ik_kA = float(spec["Ik_kA"])
    r_over_x = float(spec["R_over_X"])
    meshed_b = bool(spec.get("meshed_method_b", False))
    is_lv = bool(spec.get("is_lv", False))
    rel_tol = float(spec.get("rel_tol", 0.01))

    kappa_exact = 1.02 + 0.98 * math.exp(-3.0 * r_over_x)
    if meshed_b:
        cap = 1.80 if is_lv else 2.00
        kappa_exact = min(cap, 1.15 * kappa_exact)
    ip_kA_exact = kappa_exact * math.sqrt(2.0) * Ik_kA

    if spec.get("claimed_kappa") is not None:
        c_kap = float(spec["claimed_kappa"])
        if abs(c_kap - kappa_exact) / max(kappa_exact, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE88_IEC60909_PEAK_IP_KAPPA_FAIL",
                "detail": (
                    f"IEC 60909 peak factor kappa mismatch: claimed={c_kap:.4f} vs exact={kappa_exact:.4f} "
                    f"(R/X={r_over_x:.4f})."
                ),
            })

    if spec.get("claimed_ip_kA") is not None:
        c_ip = float(spec["claimed_ip_kA"])
        if abs(c_ip - ip_kA_exact) / max(ip_kA_exact, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE88_IEC60909_PEAK_IP_KAPPA_FAIL",
                "detail": (
                    f"IEC 60909 peak short-circuit current i_p mismatch: claimed={c_ip:.3f} kA vs "
                    f"exact={ip_kA_exact:.3f} kA (rel_err={100.0 * (c_ip - ip_kA_exact) / ip_kA_exact:+.2f}%, "
                    f"kappa={kappa_exact:.4f})."
                ),
            })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {"kappa_exact": kappa_exact, "ip_kA_exact": ip_kA_exact},
    }


# ---------------------------------------------------------------------------
# Live serve.py Repair Hint Builder
# ---------------------------------------------------------------------------

def build_network_balance_repair_hint(findings: Sequence[Dict[str, Any]]) -> str:
    """Build compact, actionable repair hint for Wave 88 network/piping/IEC 60909 failures."""
    codes = {str(f.get("code", "")) for f in findings if isinstance(f, dict)}
    hints: List[str] = []
    if "WAVE88_HYDRAULIC_NETWORK_BALANCE_FAIL" in codes:
        hints.append(
            "HYDRAULIC_LOOP_REPAIR: enforce nodal sum(Q_in)-sum(Q_out)-Q_demand=0 and loop sum(s*h_f)=0; "
            "use n=1.852 for Hazen-Williams Hardy-Cross dQ=-sum(s*h_f)/(n*sum(|h_f/Q|)) and preserve edge signs."
        )
    if "WAVE88_ASME_B318_MAOP_CLASS_TEMP_FAIL" in codes:
        hints.append(
            "ASME_B318_REPAIR: recompute P=(2*S*t/D)*F*E*T with exact Class Location F (0.72/0.60/0.50/0.40) "
            "and Table 841.1.8-1 temperature derating T (<=250F:1.000, 300F:0.967, 350F:0.933, 400F:0.900, 450F:0.867)."
        )
    if "WAVE88_ASME_B311_WALL_MILL_TOL_FAIL" in codes:
        hints.append(
            "ASME_B311_REPAIR: compute t_m=P*Do/(2*(S*E+P*y))+A with Table 104.1.2(A) y and divide by 0.875 "
            "(12.5% seamless mill under-tolerance) before selecting ordered nominal schedule."
        )
    if any(c.startswith("WAVE88_IEC60909_") for c in codes):
        hints.append(
            "IEC60909_REPAIR: include Table 1 voltage factor c_max (1.10 MV/HV & LV+-10%, 1.05 LV+-6%) in I''_k, "
            "apply K_T=0.95*c_max/(1+0.6*x_T) to network transformers, and compute i_p=kappa*sqrt(2)*I''_k with kappa=1.02+0.98*exp(-3*R/X)."
        )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# Unified Wave 88 Orchestrator & Self-Test
# ---------------------------------------------------------------------------

def run_wave88_hardycross_b318_iec60909_guard(
    hydraulic_spec: Optional[Dict[str, Any]] = None,
    b318_spec: Optional[Dict[str, Any]] = None,
    b311_spec: Optional[Dict[str, Any]] = None,
    iec_ik_spec: Optional[Dict[str, Any]] = None,
    iec_kt_spec: Optional[Dict[str, Any]] = None,
    iec_ip_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking: List[Dict[str, Any]] = []
    details: Dict[str, Any] = {}

    checks = [
        ("hydraulic_network", hydraulic_spec, check_hydraulic_network_balance),
        ("asme_b318_maop", b318_spec, check_asme_b318_maop),
        ("asme_b311_wall", b311_spec, check_asme_b311_wall_thickness),
        ("iec60909_ik", iec_ik_spec, check_iec60909_ik_voltage_factor),
        ("iec60909_kt", iec_kt_spec, check_iec60909_xfmr_kt),
        ("iec60909_ip", iec_ip_spec, check_iec60909_peak_ip_kappa),
    ]
    for name, sp, fn in checks:
        if sp is not None:
            res = fn(sp)
            details[name] = res
            blocking.extend(res["blocking_errors"])

    return {
        "passed": len(blocking) == 0,
        "blocking_errors": blocking,
        "repair_hint": build_network_balance_repair_hint(blocking),
        "details": details,
    }


def run_wave88_selftest() -> Dict[str, Any]:
    """Deterministic self-test: 6 clean PASS benchmarks + 6 sabotaged FAIL traps."""
    # Clean 4-node 5-pipe 2-loop Hazen-Williams SI benchmark (converged via Hardy-Cross n=1.852)
    base_pipes = [
        {"id": "AB", "u": "A", "v": "B", "L_m": 400.0, "D_m": 0.25, "C": 120.0, "Q_m3s": 0.060},
        {"id": "AD", "u": "A", "v": "D", "L_m": 500.0, "D_m": 0.20, "C": 120.0, "Q_m3s": 0.040},
        {"id": "BD", "u": "B", "v": "D", "L_m": 300.0, "D_m": 0.15, "C": 120.0, "Q_m3s": 0.010},
        {"id": "BC", "u": "B", "v": "C", "L_m": 500.0, "D_m": 0.20, "C": 120.0, "Q_m3s": 0.020},
        {"id": "DC", "u": "D", "v": "C", "L_m": 400.0, "D_m": 0.20, "C": 120.0, "Q_m3s": 0.030},
    ]
    loops = [
        {"id": "L1", "edges": [("AB", 1), ("BD", 1), ("AD", -1)]},
        {"id": "L2", "edges": [("BC", 1), ("DC", -1), ("BD", -1)]},
    ]
    nodes = [
        {"id": "A", "fixed_head_m": 50.0, "demand_m3s": -0.10},
        {"id": "B", "demand_m3s": 0.03},
        {"id": "C", "demand_m3s": 0.05},
        {"id": "D", "demand_m3s": 0.02},
    ]
    solved = solve_hardy_cross(base_pipes, loops, default_n=1.852)
    clean_pipes = [dict(p, Q_m3s=solved["flows_m3s"][p["id"]]) for p in base_pipes]

    clean_res = run_wave88_hardycross_b318_iec60909_guard(
        hydraulic_spec={"nodes": nodes, "pipes": clean_pipes, "loops": loops, "formula": "hazen_williams", "claimed_n": 1.852},
        b318_spec={"S_psi": 52000.0, "D_in": 24.0, "t_in": 0.375, "class_location": "3", "temp_f": 400.0, "claimed_F": 0.50, "claimed_T": 0.900, "claimed_maop_psig": 731.25},
        b311_spec={"P_psig": 1200.0, "Do_in": 8.625, "S_psi": 15000.0, "E": 1.0, "A_in": 0.065, "temp_f": 700.0, "material": "ferritic", "claimed_y": 0.4, "claimed_tm_in": 0.39930, "claimed_t_nom_in": 0.500},
        iec_ik_spec={"Un_V": 20000.0, "Zk_ohm": 0.5, "voltage_regime": "mv_hv", "mode": "max", "claimed_c": 1.10, "claimed_Ik_kA": 25.4034},
        iec_kt_spec={"c_max": 1.10, "x_T_pu": 0.14, "Z_T_ohm": 1.0, "claimed_KT": 0.9640, "claimed_Z_TK_ohm": 0.9640},
        iec_ip_spec={"Ik_kA": 25.0, "R_over_X": 0.10, "claimed_kappa": 1.7460, "claimed_ip_kA": 61.730},
    )
    assert clean_res["passed"], f"Wave 88 clean selftest failed: {clean_res['blocking_errors']}"

    # 6 sabotaged traps (exact worked traps from research)
    sabotage_res = run_wave88_hardycross_b318_iec60909_guard(
        hydraulic_spec={"nodes": nodes, "pipes": base_pipes, "loops": loops, "formula": "hazen_williams", "claimed_n": 2.0},
        b318_spec={"S_psi": 52000.0, "D_in": 24.0, "t_in": 0.375, "class_location": "3", "temp_f": 400.0, "claimed_maop_psig": 1170.0},
        b311_spec={"P_psig": 1200.0, "Do_in": 8.625, "S_psi": 15000.0, "E": 1.0, "A_in": 0.065, "temp_f": 700.0, "claimed_t_nom_in": 0.39930},
        iec_ik_spec={"Un_V": 20000.0, "Zk_ohm": 0.5, "voltage_regime": "mv_hv", "mode": "max", "claimed_Ik_kA": 23.094},
        iec_kt_spec={"c_max": 1.10, "x_T_pu": 0.14, "Z_T_ohm": 1.0, "claimed_Z_TK_ohm": 1.000},
        iec_ip_spec={"Ik_kA": 25.0, "R_over_X": 0.10, "claimed_ip_kA": 35.355},
    )
    caught_codes = sorted({e["code"] for e in sabotage_res["blocking_errors"]})
    expected_codes = sorted([
        "WAVE88_HYDRAULIC_NETWORK_BALANCE_FAIL",
        "WAVE88_ASME_B318_MAOP_CLASS_TEMP_FAIL",
        "WAVE88_ASME_B311_WALL_MILL_TOL_FAIL",
        "WAVE88_IEC60909_IK_VOLTAGE_FACTOR_FAIL",
        "WAVE88_IEC60909_XFMR_KT_CORRECTION_FAIL",
        "WAVE88_IEC60909_PEAK_IP_KAPPA_FAIL",
    ])
    assert caught_codes == expected_codes, f"Expected {expected_codes}, got {caught_codes}"
    assert "HYDRAULIC_LOOP_REPAIR" in sabotage_res["repair_hint"]
    assert "IEC60909_REPAIR" in sabotage_res["repair_hint"]
    return {
        "passed": True,
        "clean_passed": True,
        "sabotage_caught": len(caught_codes),
        "codes": caught_codes,
        "hardy_cross_iters": solved["iterations"],
    }


if __name__ == "__main__":
    print(run_wave88_selftest())
