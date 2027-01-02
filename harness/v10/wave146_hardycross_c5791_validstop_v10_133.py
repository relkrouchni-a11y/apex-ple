"""
APEX-HERMES v10.133 — Wave 146 Deterministic Guards
Pure-Python stdlib verification guards across three orthogonal axes:
  1. Hydraulic Pipe Networks:
     - Hazen-Williams (SI / US cfs / US gpm / NFPA 13) & Darcy-Weisbach (Colebrook-White / Swamee-Jain + minor losses)
     - Hardy Cross multi-loop pipe network balancing (simultaneous loop closure + nodal continuity + shared-pipe sign reversal)
  2. Electrical Power Systems:
     - IEEE Std C57.91-2011 liquid-immersed transformer hot-spot temperature, Arrhenius F_AA, F_EQA & % Loss of Life
     - IEEE 399 / IEEE 141 / NEMA MG 1 full-voltage motor starting voltage dip (exact complex phasor vs scalar divider)
  3. Adaptive Generator-Verifier Valid Stopping (Hegazy, Jordan, Dieuleveut, Oct 2026, arXiv:2610.06432v1):
     - Index-betting e-value validity, budget, permutation equivariance & Kelly-optimal E_t^idx (Prop. 1 & 2)
     - Log-optimality gap decomposition (Eq. 3: betting cost + estimation residual) & single-return e-BH stopping gate
"""

from __future__ import annotations

import cmath
import math
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple


# =============================================================================
# 1. HYDRAULICS — HAZEN-WILLIAMS & DARCY-WEISBACH HEAD-LOSS GUARD
# =============================================================================

def _colebrook_white_f(re: float, eps_over_d: float) -> float:
    """Solve Colebrook-White implicit equation for Darcy friction factor f."""
    if re < 2300.0:
        return 64.0 / max(re, 1e-12)
    # Initial guess from Swamee-Jain
    inv_sqrt_f = -2.0 * math.log10(eps_over_d / 3.7 + 5.74 / (re ** 0.9))
    f = 1.0 / (inv_sqrt_f * inv_sqrt_f)
    for _ in range(40):
        rhs = -2.0 * math.log10(eps_over_d / 3.7 + 2.51 / (re * math.sqrt(f)))
        f_new = 1.0 / (rhs * rhs)
        if abs(f_new - f) < 1e-13:
            return f_new
        f = f_new
    return f


def hydraulic_headloss_guard(
    *,
    mode: str,
    L: float,
    D: float,
    Q: float,
    C_hw: Optional[float] = None,
    eps_m: float = 0.0,
    rho_kg_m3: float = 998.2,
    mu_pa_s: float = 1.002e-3,
    sum_KL: float = 0.0,
    g: float = 9.80665,
    claimed_hf: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Deterministic head-loss guard supporting:
      - mode='hw_si':        L, D in m; Q in m^3/s -> hf in m (10.67 * L * Q^1.852 / (C^1.852 * D^4.8704))
      - mode='hw_us_cfs':    L, D in ft; Q in cfs -> hf in ft (4.727 * L * Q^1.852 / (C^1.852 * D^4.8704))
      - mode='hw_us_gpm_ft': L in ft, D in in, Q in gpm -> hf in ft (10.44 * L * Q^1.852 / (C^1.852 * D^4.8704))
      - mode='hw_nfpa13_psi':L in ft, D in in, Q in gpm -> dp in psi (4.52 * L * Q^1.85 / (C^1.85 * D^4.87))
      - mode='dw_si':        L, D in m; Q in m^3/s -> total hf in m (Colebrook-White + minor losses sum_KL)
    """
    if L <= 0.0 or D <= 0.0 or Q <= 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Require L>0, D>0, Q>0"}

    m = mode.strip().lower()
    details: Dict[str, Any] = {"mode": m}

    if m in ("hw_si", "hw_us_cfs", "hw_us_gpm_ft", "hw_nfpa13_psi"):
        if C_hw is None or C_hw <= 0.0:
            return {"status": "FAIL_INVALID_INPUT", "reason": "C_hw > 0 required for Hazen-Williams"}
        if m == "hw_si":
            const, n_exp, d_exp, unit = 10.67, 1.852, 4.8704, "m"
        elif m == "hw_us_cfs":
            const, n_exp, d_exp, unit = 4.727, 1.852, 4.8704, "ft"
        elif m == "hw_us_gpm_ft":
            const, n_exp, d_exp, unit = 10.44, 1.852, 4.8704, "ft"
        else:
            const, n_exp, d_exp, unit = 4.52, 1.85, 4.87, "psi"
        K = const * L / ((C_hw ** n_exp) * (D ** d_exp))
        hf = K * (Q ** n_exp)
        details.update({"K": round(K, 6), "hf": round(hf, 6), "unit": unit})
    elif m == "dw_si":
        area = 0.25 * math.pi * D * D
        vel = Q / area
        re = (rho_kg_m3 * vel * D) / mu_pa_s
        eps_over_d = eps_m / D
        f_cw = _colebrook_white_f(re, eps_over_d)
        f_sj = (
            64.0 / re
            if re < 2300.0
            else 0.25 / (math.log10(eps_over_d / 3.7 + 5.74 / (re ** 0.9)) ** 2)
        )
        vel_head = (vel * vel) / (2.0 * g)
        hf_major = f_cw * (L / D) * vel_head
        hf_minor = sum_KL * vel_head
        hf = hf_major + hf_minor
        details.update(
            {
                "velocity_m_s": round(vel, 6),
                "reynolds": round(re, 2),
                "f_colebrook": round(f_cw, 8),
                "f_swamee_jain": round(f_sj, 8),
                "hf_major_m": round(hf_major, 6),
                "hf_minor_m": round(hf_minor, 6),
                "hf": round(hf, 6),
                "unit": "m",
            }
        )
    else:
        return {"status": "FAIL_INVALID_MODE", "reason": f"Unsupported mode={mode}"}

    flags: List[str] = []
    if claimed_hf is not None:
        rel_err = abs(claimed_hf - hf) / max(abs(hf), 1e-12)
        if rel_err > rel_tol:
            flags.append(
                f"FAIL_HEADLOSS_MISMATCH: claimed={claimed_hf:.6f} vs exact={hf:.6f} {details['unit']} "
                f"(rel_err={rel_err:.4f})"
            )

    details["status"] = "PASS" if not flags else "FAIL"
    details["flags"] = flags
    return details


# =============================================================================
# 2. HYDRAULICS — HARDY CROSS MULTI-LOOP PIPE NETWORK BALANCING GUARD
# =============================================================================

def hardy_cross_network_guard(
    *,
    pipes: Dict[str, Dict[str, Any]],
    loops: Sequence[Sequence[Tuple[str, int]]],
    nodal_demands: Dict[str, float],
    n_exp: float = 1.852,
    claimed_flows: Optional[Dict[str, float]] = None,
    head_tol: float = 1e-6,
    flow_tol: float = 1e-6,
    max_iter: int = 200,
) -> Dict[str, Any]:
    """
    Deterministic Hardy Cross solver & verifier for multi-loop pipe networks.
    Each pipe entry has keys: 'u' (from_node), 'v' (to_node), 'K' (resistance), 'Q0' (initial flow u->v).
    nodal_demands[node] = external inflow (>0) or withdrawal (<0).
    Checks BOTH loop energy balance (|sum hf| < head_tol) AND nodal continuity (|sum Q_in - Q_out| < flow_tol).
    """
    if not pipes or not loops:
        return {"status": "FAIL_INVALID_INPUT", "reason": "pipes and loops must be non-empty"}

    def _nodal_residuals(q_map: Dict[str, float]) -> Dict[str, float]:
        res = {node: float(val) for node, val in nodal_demands.items()}
        for pid, p in pipes.items():
            u, v = p["u"], p["v"]
            q = q_map[pid]
            res[u] = res.get(u, 0.0) - q
            res[v] = res.get(v, 0.0) + q
        return res

    def _loop_residuals(q_map: Dict[str, float]) -> List[float]:
        out: List[float] = []
        for loop in loops:
            s_hf = 0.0
            for pid, sign in loop:
                q_dir = sign * q_map[pid]
                k_val = pipes[pid]["K"]
                s_hf += k_val * q_dir * (abs(q_dir) ** (n_exp - 1.0))
            out.append(s_hf)
        return out

    # Solve from Q0 via simultaneous Hardy Cross
    q_cur = {pid: float(p["Q0"]) for pid, p in pipes.items()}
    init_nodal = _nodal_residuals(q_cur)
    if max(abs(v) for v in init_nodal.values()) > 1e-7:
        return {
            "status": "FAIL_INITIAL_CONTINUITY",
            "max_init_nodal_err": max(abs(v) for v in init_nodal.values()),
        }

    first_iter_dq: List[float] = []
    converged_iter = -1
    for it in range(1, max_iter + 1):
        dqs: List[float] = []
        max_head_res = 0.0
        for loop in loops:
            num = 0.0
            den = 0.0
            for pid, sign in loop:
                q_dir = sign * q_cur[pid]
                k_val = pipes[pid]["K"]
                aq_pow = abs(q_dir) ** (n_exp - 1.0)
                num += k_val * q_dir * aq_pow
                den += n_exp * k_val * aq_pow
            max_head_res = max(max_head_res, abs(num))
            dqs.append(-num / max(den, 1e-18))
        if it == 1:
            first_iter_dq = [round(x, 8) for x in dqs]
        if max_head_res < 1e-12:
            converged_iter = it - 1
            break
        # Simultaneous shared-pipe update
        delta_pipe = {pid: 0.0 for pid in pipes}
        for dq, loop in zip(dqs, loops):
            for pid, sign in loop:
                delta_pipe[pid] += sign * dq
        for pid in pipes:
            q_cur[pid] += delta_pipe[pid]
    else:
        converged_iter = max_iter

    solved_loop_res = _loop_residuals(q_cur)
    solved_nodal_res = _nodal_residuals(q_cur)
    flags: List[str] = []

    if max(abs(r) for r in solved_loop_res) > head_tol:
        flags.append("FAIL_SOLVER_NOT_CONVERGED")

    claimed_max_loop_err: Optional[float] = None
    claimed_max_nodal_err: Optional[float] = None
    claimed_max_flow_diff: Optional[float] = None

    if claimed_flows is not None:
        if set(claimed_flows.keys()) != set(pipes.keys()):
            flags.append("FAIL_CLAIMED_PIPE_KEYS_MISMATCH")
        else:
            c_loop = _loop_residuals(claimed_flows)
            c_nodal = _nodal_residuals(claimed_flows)
            claimed_max_loop_err = max(abs(r) for r in c_loop)
            claimed_max_nodal_err = max(abs(v) for v in c_nodal.values())
            claimed_max_flow_diff = max(abs(claimed_flows[pid] - q_cur[pid]) for pid in pipes)
            if claimed_max_nodal_err > flow_tol:
                flags.append(
                    f"FAIL_NODAL_CONTINUITY_VIOLATED: max_nodal_err={claimed_max_nodal_err:.6f} > {flow_tol}"
                )
            if claimed_max_loop_err > head_tol:
                flags.append(
                    f"FAIL_LOOP_ENERGY_VIOLATED: max_loop_err={claimed_max_loop_err:.6f} > {head_tol}"
                )
            if claimed_max_flow_diff > max(flow_tol, 1e-4):
                flags.append(
                    f"FAIL_FLOW_SOLUTION_MISMATCH: max_flow_diff={claimed_max_flow_diff:.6f}"
                )

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "iterations": converged_iter,
        "first_iter_dq": first_iter_dq,
        "converged_flows": {pid: round(val, 8) for pid, val in q_cur.items()},
        "solved_max_loop_err": max(abs(r) for r in solved_loop_res),
        "solved_max_nodal_err": max(abs(v) for v in solved_nodal_res.values()),
        "claimed_max_loop_err": claimed_max_loop_err,
        "claimed_max_nodal_err": claimed_max_nodal_err,
        "claimed_max_flow_diff": claimed_max_flow_diff,
    }


# =============================================================================
# 3. ELECTRICAL — IEEE STD C57.91-2011 TRANSFORMER HOT-SPOT & LOSS-OF-LIFE
# =============================================================================

_C5791_COOLING_EXPONENTS: Dict[str, Tuple[float, float]] = {
    "ONAN": (0.8, 0.8),
    "OA": (0.8, 0.8),
    "ONAF": (0.9, 0.8),
    "FA": (0.9, 0.8),
    "OFAF": (0.9, 0.8),
    "OFWF": (0.9, 0.8),
    "ODAF": (1.0, 1.0),
    "ODWF": (1.0, 1.0),
}


def ieee_c5791_transformer_guard(
    *,
    K_load_pu: float,
    theta_ambient_c: float,
    dtheta_to_rated_k: float,
    dtheta_h_rated_k: float,
    R_loss_ratio: float,
    cooling_mode: str = "ONAN",
    n_exp: Optional[float] = None,
    m_exp: Optional[float] = None,
    duration_h: float = 24.0,
    normal_life_h: float = 180000.0,
    claimed_theta_h_c: Optional[float] = None,
    claimed_faa: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Deterministic IEEE Std C57.91-2011 guard for liquid-immersed transformer
    steady-state top-oil rise, hot-spot temperature (thermally upgraded 110 C ref),
    Arrhenius aging acceleration factor F_AA, and percent loss of life.
    """
    if K_load_pu < 0.0 or dtheta_to_rated_k <= 0.0 or dtheta_h_rated_k <= 0.0 or R_loss_ratio <= 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Invalid load, rated rises, or loss ratio R"}

    cm = cooling_mode.strip().upper()
    if n_exp is None or m_exp is None:
        if cm not in _C5791_COOLING_EXPONENTS:
            return {"status": "FAIL_INVALID_COOLING_MODE", "reason": f"Unknown cooling_mode={cooling_mode}"}
        def_n, def_m = _C5791_COOLING_EXPONENTS[cm]
        n = def_n if n_exp is None else n_exp
        m = def_m if m_exp is None else m_exp
    else:
        n, m = n_exp, m_exp

    dtheta_to_u = dtheta_to_rated_k * (((K_load_pu * K_load_pu * R_loss_ratio + 1.0) / (R_loss_ratio + 1.0)) ** n)
    dtheta_h_u = dtheta_h_rated_k * (K_load_pu ** (2.0 * m))
    theta_to_c = theta_ambient_c + dtheta_to_u
    theta_h_c = theta_to_c + dtheta_h_u
    faa = math.exp(15000.0 / 383.0 - 15000.0 / (theta_h_c + 273.0))
    pct_lol = (faa * duration_h * 100.0) / normal_life_h

    advisories: List[str] = []
    if theta_h_c > 140.0:
        advisories.append("ADVISORY_EXCEEDS_LTE_140C_BUBBLE_THRESHOLD")
    elif theta_h_c > 120.0:
        advisories.append("ADVISORY_EXCEEDS_NORMAL_120C")

    flags: List[str] = []
    if claimed_theta_h_c is not None:
        err = abs(claimed_theta_h_c - theta_h_c) / max(abs(theta_h_c), 1e-12)
        if err > rel_tol:
            flags.append(
                f"FAIL_HOTSPOT_MISMATCH: claimed={claimed_theta_h_c:.2f} C vs exact={theta_h_c:.2f} C "
                f"(rel_err={err:.4f})"
            )
    if claimed_faa is not None:
        err = abs(claimed_faa - faa) / max(abs(faa), 1e-12)
        if err > rel_tol:
            flags.append(
                f"FAIL_FAA_MISMATCH: claimed={claimed_faa:.4f} vs exact={faa:.4f} (rel_err={err:.4f})"
            )

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "advisories": advisories,
        "cooling_mode": cm,
        "n_exp": n,
        "m_exp": m,
        "dtheta_to_u_k": round(dtheta_to_u, 4),
        "dtheta_h_u_k": round(dtheta_h_u, 4),
        "theta_to_c": round(theta_to_c, 4),
        "theta_h_c": round(theta_h_c, 4),
        "F_AA": round(faa, 6),
        "pct_lol": round(pct_lol, 6),
    }


# =============================================================================
# 4. ELECTRICAL — IEEE 399 / NEMA MG 1 MOTOR STARTING VOLTAGE DIP GUARD
# =============================================================================

_NEMA_KVA_PER_HP_MIDPOINT: Dict[str, float] = {
    "A": 1.57, "B": 3.35, "C": 3.77, "D": 4.25, "E": 4.75, "F": 5.30,
    "G": 5.95, "H": 6.70, "J": 7.55, "K": 8.50, "L": 9.50, "M": 10.60,
    "N": 11.85, "P": 13.25, "R": 15.00, "S": 17.00, "T": 19.00, "U": 21.20, "V": 22.40,
}


def nema_motor_starting_dip_guard(
    *,
    hp: float,
    v_ll_v: float,
    nema_code: str,
    kva_sc_util: float,
    xr_util: float,
    kva_tx: float,
    z_tx_pct: float,
    xr_tx: float,
    r_feeder_ohm: float = 0.0,
    x_feeder_ohm: float = 0.0,
    pf_lr: float = 0.20,
    kva_per_hp_override: Optional[float] = None,
    tap_pu: float = 1.0,
    max_motor_dip_pct: float = 15.0,
    claimed_dip_pct: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """
    Deterministic IEEE 399 / NEMA MG 1 motor starting voltage dip guard using exact
    complex phasor impedance divider Z_LR / (Z_util + Z_tx + Z_feeder + Z_LR)
    with NEMA locked-rotor kVA/HP code letter and starting power factor PF_LR.
    """
    if hp <= 0.0 or v_ll_v <= 0.0 or kva_sc_util <= 0.0 or kva_tx <= 0.0 or z_tx_pct <= 0.0:
        return {"status": "FAIL_INVALID_INPUT", "reason": "Invalid motor, voltage, utility, or transformer params"}
    if not (0.0 < pf_lr < 1.0) or not (0.0 < tap_pu <= 1.0):
        return {"status": "FAIL_INVALID_INPUT", "reason": "Invalid pf_lr or tap_pu"}

    code = nema_code.strip().upper()
    if kva_per_hp_override is not None:
        kva_per_hp = kva_per_hp_override
    elif code in _NEMA_KVA_PER_HP_MIDPOINT:
        kva_per_hp = _NEMA_KVA_PER_HP_MIDPOINT[code]
    else:
        return {"status": "FAIL_INVALID_NEMA_CODE", "reason": f"Unknown NEMA code={nema_code}"}

    kva_lr = hp * kva_per_hp * (tap_pu * tap_pu)
    i_lr_a = (kva_lr * 1000.0) / (math.sqrt(3.0) * v_ll_v)

    z_util_mag = (v_ll_v * v_ll_v) / (kva_sc_util * 1000.0)
    z_util = cmath.rect(z_util_mag, math.atan(xr_util))

    z_tx_mag = (z_tx_pct / 100.0) * (v_ll_v * v_ll_v) / (kva_tx * 1000.0)
    z_tx = cmath.rect(z_tx_mag, math.atan(xr_tx))

    z_feeder = complex(r_feeder_ohm, x_feeder_ohm)
    z_sys = z_util + z_tx + z_feeder
    kva_sc_total = (v_ll_v * v_ll_v) / (abs(z_sys) * 1000.0)

    z_lr_mag = (v_ll_v * v_ll_v) / (kva_lr * 1000.0)
    z_lr = cmath.rect(z_lr_mag, math.acos(pf_lr))

    dip_exact_pct = (1.0 - abs(z_lr / (z_sys + z_lr))) * 100.0
    dip_scalar_pct = (kva_lr / (kva_sc_total + kva_lr)) * 100.0
    v_motor_v = v_ll_v * (1.0 - dip_exact_pct / 100.0)

    flags: List[str] = []
    if dip_exact_pct > max_motor_dip_pct:
        flags.append(
            f"FAIL_EXCESSIVE_VOLTAGE_DIP: exact_dip={dip_exact_pct:.2f}% > limit={max_motor_dip_pct:.2f}%"
        )
    if claimed_dip_pct is not None:
        rel_err = abs(claimed_dip_pct - dip_exact_pct) / max(abs(dip_exact_pct), 1e-12)
        if rel_err > rel_tol:
            flags.append(
                f"FAIL_DIP_MISMATCH: claimed={claimed_dip_pct:.4f}% vs exact={dip_exact_pct:.4f}% "
                f"(rel_err={rel_err:.4f})"
            )

    return {
        "status": "PASS" if not flags else "FAIL",
        "flags": flags,
        "nema_code": code,
        "kva_lr": round(kva_lr, 4),
        "i_lr_a": round(i_lr_a, 2),
        "kva_sc_total": round(kva_sc_total, 2),
        "dip_exact_pct": round(dip_exact_pct, 4),
        "dip_scalar_pct": round(dip_scalar_pct, 4),
        "v_motor_v": round(v_motor_v, 2),
    }


# =============================================================================
# 5. ADAPTIVE GENERATOR-VERIFIER VALID STOPPING (HEGAZY ET AL. 2026, arXiv:2610.06432v1)
# =============================================================================

def index_betting_evalue_guard(
    *,
    candidate_lr: float,
    null_lrs: Sequence[float],
    bet_fn: Optional[Callable[[Sequence[float]], Sequence[float]]] = None,
    claimed_e_value: Optional[float] = None,
    tol: float = 1e-9,
) -> Dict[str, Any]:
    """
    Proposition 1 & 2 guard (arXiv:2610.06432v1):
    Verifies strictly positive finite LRs, non-negative budgeted stakes (sum beta <= 1),
    batch symmetry (permutation equivariance under cyclic shift), Kelly-optimal E_t^idx,
    and hard finite-batch ceiling E_t^beta <= n_{0,t} = |N_t| + 1.
    """
    batch = [candidate_lr, *null_lrs]
    n0 = len(batch)
    if n0 < 2:
        return {"status": "FAIL_EMPTY_NULL_POOL", "n0": n0}

    for idx, val in enumerate(batch):
        if not (isinstance(val, (int, float)) and math.isfinite(val) and val > 0.0):
            return {"status": f"FAIL_INVALID_LR_AT_{idx}", "value": val}

    if bet_fn is None:
        def _kelly(xs: Sequence[float]) -> List[float]:
            s = sum(xs)
            return [x / s for x in xs]
        bet_fn = _kelly

    bets = list(bet_fn(batch))
    if len(bets) != n0 or any((not math.isfinite(b)) or b < -tol for b in bets):
        return {"status": "FAIL_INVALID_BETS", "bets": bets}

    budget = sum(bets)
    if budget > 1.0 + tol:
        return {"status": "FAIL_BUDGET_EXCEEDED", "budget": budget, "n0": n0}

    # Check permutation equivariance under cyclic shift i -> (i + 1) mod n0
    shifted_batch = [batch[-1], *batch[:-1]]
    shifted_bets = list(bet_fn(shifted_batch))
    expected_shifted = [bets[-1], *bets[:-1]]
    max_perm_err = max(abs(a - b) for a, b in zip(shifted_bets, expected_shifted))
    if max_perm_err > 1e-8:
        return {
            "status": "FAIL_PERMUTATION_EQUIVARIANCE_VIOLATED",
            "max_perm_err": max_perm_err,
        }

    e_value = n0 * bets[0]
    if claimed_e_value is not None:
        if claimed_e_value > n0 + tol:
            return {
                "status": "FAIL_CLAIMED_EXCEEDS_BATCH_CEILING",
                "claimed": claimed_e_value,
                "ceiling": n0,
                "exact_e_value": e_value,
            }
        if abs(claimed_e_value - e_value) > max(1e-6, 1e-4 * abs(e_value)):
            return {
                "status": "FAIL_EVALUE_MISMATCH",
                "claimed": claimed_e_value,
                "exact_e_value": e_value,
            }

    return {
        "status": "PASS",
        "n0": n0,
        "budget": round(budget, 9),
        "e_value": round(e_value, 9),
        "max_perm_err": max_perm_err,
    }


def valid_stopping_log_gap_guard(
    *,
    true_candidate_lr: float,
    est_candidate_lr: float,
    true_null_lrs: Sequence[float],
    est_null_lrs: Sequence[float],
    alpha: float = 0.05,
    max_betting_cost_nats: float = 1.0,
) -> Dict[str, Any]:
    """
    Equation (3) log-optimality decomposition & single-return online e-BH (kappa=1)
    stopping gate (arXiv:2610.06432v1):
      log L_t - log E_hat_idx = (log L_t - log E_true_idx) + (log E_true_idx - log E_hat_idx)
    Blocks premature raw-LR stopping when E_hat_idx < 1/alpha or n0 < 1/alpha.
    """
    if not (0.0 < alpha < 1.0):
        return {"status": "FAIL_INVALID_ALPHA", "alpha": alpha}
    if len(true_null_lrs) != len(est_null_lrs) or len(true_null_lrs) < 1:
        return {"status": "FAIL_INVALID_NULL_POOLS"}

    n0 = len(true_null_lrs) + 1
    threshold = 1.0 / alpha

    g_true = index_betting_evalue_guard(candidate_lr=true_candidate_lr, null_lrs=true_null_lrs)
    g_est = index_betting_evalue_guard(candidate_lr=est_candidate_lr, null_lrs=est_null_lrs)
    if g_true["status"] != "PASS" or g_est["status"] != "PASS":
        return {"status": "FAIL_INVALID_INPUT_EVALUE", "true_check": g_true, "est_check": g_est}

    e_true_idx = n0 * true_candidate_lr / (true_candidate_lr + sum(true_null_lrs))
    e_est_idx = n0 * est_candidate_lr / (est_candidate_lr + sum(est_null_lrs))

    total_gap = math.log(true_candidate_lr) - math.log(e_est_idx)
    betting_cost = math.log(true_candidate_lr) - math.log(e_true_idx)
    est_residual = math.log(e_true_idx) - math.log(e_est_idx)
    identity_err = abs((betting_cost + est_residual) - total_gap)

    flags: List[str] = []
    if identity_err > 1e-12:
        flags.append(f"FAIL_LOG_DECOMPOSITION_IDENTITY: err={identity_err}")
    if n0 < threshold:
        flags.append(f"FAIL_BATCH_CEILING_BELOW_THRESHOLD: n0={n0} < 1/alpha={threshold:.2f}")
    if betting_cost > max_betting_cost_nats:
        flags.append(f"FAIL_BETTING_COST_EXCEEDED: {betting_cost:.4f} > {max_betting_cost_nats:.4f} nats")
    if e_est_idx < threshold:
        flags.append(
            f"FAIL_STOP_NOT_CERTIFIED: e_est_idx={e_est_idx:.4f} < threshold={threshold:.2f} "
            f"(raw_est_lr={est_candidate_lr:.2f})"
        )

    stop_allowed = not flags
    return {
        "status": "PASS" if stop_allowed else "FAIL",
        "stop_allowed": stop_allowed,
        "flags": flags,
        "n0": n0,
        "threshold": round(threshold, 6),
        "e_true_idx": round(e_true_idx, 6),
        "e_est_idx": round(e_est_idx, 6),
        "total_gap_nats": round(total_gap, 6),
        "betting_cost_nats": round(betting_cost, 6),
        "estimation_residual_nats": round(est_residual, 6),
        "identity_err": identity_err,
    }


# =============================================================================
# UNIFIED WAVE 146 ENTRYPOINT
# =============================================================================

def run_wave146_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Run all requested Wave 146 guards from a structured task payload."""
    results: Dict[str, Any] = {}
    if "headloss" in payload:
        results["headloss"] = hydraulic_headloss_guard(**payload["headloss"])
    if "hardy_cross" in payload:
        results["hardy_cross"] = hardy_cross_network_guard(**payload["hardy_cross"])
    if "transformer_c5791" in payload:
        results["transformer_c5791"] = ieee_c5791_transformer_guard(**payload["transformer_c5791"])
    if "motor_dip" in payload:
        results["motor_dip"] = nema_motor_starting_dip_guard(**payload["motor_dip"])
    if "index_betting" in payload:
        results["index_betting"] = index_betting_evalue_guard(**payload["index_betting"])
    if "valid_stopping" in payload:
        results["valid_stopping"] = valid_stopping_log_gap_guard(**payload["valid_stopping"])

    all_pass = all(r.get("status") == "PASS" for r in results.values()) if results else True
    return {"wave": "146_v10.133", "status": "PASS" if all_pass else "FAIL", "results": results}


# =============================================================================
# 12 VERIFIED UNIT SELFTESTS
# =============================================================================

def _run_selftests() -> None:
    passed = 0
    total = 12

    # Test 1: Hazen-Williams SI & Darcy-Weisbach Colebrook-White PASS
    r1_hw = hydraulic_headloss_guard(
        mode="hw_si", L=152.4, D=0.10226, Q=0.015773, C_hw=120.0, claimed_hf=7.01683,
    )
    r1_dw = hydraulic_headloss_guard(
        mode="dw_si", L=50.0, D=0.050, Q=0.002, eps_m=0.000045, sum_KL=2.9, claimed_hf=1.406823,
    )
    assert r1_hw["status"] == "PASS" and r1_dw["status"] == "PASS", (r1_hw, r1_dw)
    passed += 1

    # Test 2: Head-loss TRAPs (n=2.0 instead of 1.852 -> -73.36%; Fanning f/4 -> 4x low)
    r2_hw = hydraulic_headloss_guard(
        mode="hw_si", L=152.4, D=0.10226, Q=0.015773, C_hw=120.0, claimed_hf=1.86944,
    )
    r2_dw = hydraulic_headloss_guard(
        mode="dw_si", L=50.0, D=0.050, Q=0.002, eps_m=0.000045, sum_KL=2.9, claimed_hf=0.46676,
    )
    assert r2_hw["status"] == "FAIL" and r2_dw["status"] == "FAIL", (r2_hw, r2_dw)
    passed += 1

    # Test 3: Hardy Cross 2-loop benchmark PASS (both loop closure & nodal continuity)
    def _k_hw(L: float, D: float, C: float = 130.0) -> float:
        return 10.67 * L / ((C ** 1.852) * (D ** 4.8704))

    pipes_2loop = {
        "AB": {"u": "A", "v": "B", "K": _k_hw(500, 0.300), "Q0": 0.060},
        "BE": {"u": "B", "v": "E", "K": _k_hw(300, 0.200), "Q0": 0.010},
        "EF": {"u": "E", "v": "F", "K": _k_hw(400, 0.200), "Q0": -0.010},
        "FA": {"u": "F", "v": "A", "K": _k_hw(500, 0.250), "Q0": -0.040},
        "BC": {"u": "B", "v": "C", "K": _k_hw(400, 0.250), "Q0": 0.050},
        "CD": {"u": "C", "v": "D", "K": _k_hw(300, 0.200), "Q0": 0.010},
        "DE": {"u": "D", "v": "E", "K": _k_hw(400, 0.250), "Q0": -0.020},
    }
    loops_2loop = [
        [("AB", 1), ("BE", 1), ("EF", 1), ("FA", 1)],
        [("BC", 1), ("CD", 1), ("DE", 1), ("BE", -1)],
    ]
    demands_2loop = {"A": 0.100, "B": 0.0, "C": -0.040, "D": -0.030, "E": 0.0, "F": -0.030}
    r3 = hardy_cross_network_guard(
        pipes=pipes_2loop, loops=loops_2loop, nodal_demands=demands_2loop,
    )
    assert r3["status"] == "PASS" and abs(r3["converged_flows"]["BE"] - 0.01800998) < 1e-6, r3
    assert abs(r3["first_iter_dq"][0] - 0.00131302) < 1e-6 and abs(r3["first_iter_dq"][1] + 0.00852454) < 1e-6, r3
    passed += 1

    # Test 4: Hardy Cross TRAP 2 (omitting -dQ2 on shared pipe BE breaks nodal continuity!)
    bad_flows = dict(r3["converged_flows"])
    bad_flows["BE"] = 0.01132199  # omits adjacent loop correction on shared pipe BE
    r4 = hardy_cross_network_guard(
        pipes=pipes_2loop, loops=loops_2loop, nodal_demands=demands_2loop,
        claimed_flows=bad_flows,
    )
    assert r4["status"] == "FAIL" and any("FAIL_NODAL_CONTINUITY_VIOLATED" in f for f in r4["flags"]), r4
    passed += 1

    # Test 5: IEEE C57.91 Transformer Benchmark 1A (rated 110C) & 1B (K=1.25 overload 145.53C) PASS
    r5a = ieee_c5791_transformer_guard(
        K_load_pu=1.0, theta_ambient_c=30.0, dtheta_to_rated_k=55.0,
        dtheta_h_rated_k=25.0, R_loss_ratio=5.0, cooling_mode="ONAN",
        claimed_theta_h_c=110.0, claimed_faa=1.0,
    )
    r5b = ieee_c5791_transformer_guard(
        K_load_pu=1.25, theta_ambient_c=35.0, dtheta_to_rated_k=55.0,
        dtheta_h_rated_k=25.0, R_loss_ratio=5.0, cooling_mode="ONAN",
        claimed_theta_h_c=145.5303, claimed_faa=27.7932,
    )
    assert r5a["status"] == "PASS" and r5b["status"] == "PASS", (r5a, r5b)
    assert "ADVISORY_EXCEEDS_LTE_140C_BUBBLE_THRESHOLD" in r5b["advisories"], r5b
    passed += 1

    # Test 6: IEEE C57.91 TRAPs (linear K -> 4.42x low F_AA; IEC 98C non-upgraded -> 8.72x high F_AA)
    r6_lin = ieee_c5791_transformer_guard(
        K_load_pu=1.25, theta_ambient_c=35.0, dtheta_to_rated_k=55.0,
        dtheta_h_rated_k=25.0, R_loss_ratio=5.0, cooling_mode="ONAN",
        claimed_theta_h_c=128.8760, claimed_faa=6.2937,
    )
    r6_iec = ieee_c5791_transformer_guard(
        K_load_pu=1.25, theta_ambient_c=35.0, dtheta_to_rated_k=55.0,
        dtheta_h_rated_k=25.0, R_loss_ratio=5.0, cooling_mode="ONAN",
        claimed_faa=242.4791,
    )
    assert r6_lin["status"] == "FAIL" and r6_iec["status"] == "FAIL", (r6_lin, r6_iec)
    passed += 1

    # Test 7: NEMA Motor Starting Dip Benchmark 2A (DOL 7.7325% + 65% autotransformer 3.4193%) PASS
    r7_dol = nema_motor_starting_dip_guard(
        hp=250.0, v_ll_v=480.0, nema_code="G",
        kva_sc_util=100000.0, xr_util=10.0, kva_tx=1500.0, z_tx_pct=5.75, xr_tx=7.0,
        r_feeder_ohm=0.0020, x_feeder_ohm=0.0015, pf_lr=0.20, claimed_dip_pct=7.7325,
    )
    r7_auto = nema_motor_starting_dip_guard(
        hp=250.0, v_ll_v=480.0, nema_code="G",
        kva_sc_util=100000.0, xr_util=10.0, kva_tx=1500.0, z_tx_pct=5.75, xr_tx=7.0,
        r_feeder_ohm=0.0020, x_feeder_ohm=0.0015, pf_lr=0.20, tap_pu=0.65, claimed_dip_pct=3.4193,
    )
    assert r7_dol["status"] == "PASS" and r7_auto["status"] == "PASS", (r7_dol, r7_auto)
    passed += 1

    # Test 8: NEMA Motor Dip TRAPs (using FLA -> 0.953%, running PF=0.85 -> 5.949%, omitting Z_T -> 2.621%)
    r8_fla = nema_motor_starting_dip_guard(
        hp=250.0, v_ll_v=480.0, nema_code="G",
        kva_sc_util=100000.0, xr_util=10.0, kva_tx=1500.0, z_tx_pct=5.75, xr_tx=7.0,
        r_feeder_ohm=0.0020, x_feeder_ohm=0.0015, pf_lr=0.20, claimed_dip_pct=0.9530,
    )
    r8_pf = nema_motor_starting_dip_guard(
        hp=250.0, v_ll_v=480.0, nema_code="G",
        kva_sc_util=100000.0, xr_util=10.0, kva_tx=1500.0, z_tx_pct=5.75, xr_tx=7.0,
        r_feeder_ohm=0.0020, x_feeder_ohm=0.0015, pf_lr=0.20, claimed_dip_pct=5.9487,
    )
    assert r8_fla["status"] == "FAIL" and r8_pf["status"] == "FAIL", (r8_fla, r8_pf)
    passed += 1

    # Test 9: arXiv:2610.06432 Guard 1 (Index-betting e-value PASS)
    null_9 = [0.5, 0.8, 1.0, 0.4, 0.6, 0.9, 0.7, 0.5, 0.6]
    r9 = index_betting_evalue_guard(candidate_lr=6.0, null_lrs=null_9, claimed_e_value=5.0)
    assert r9["status"] == "PASS" and r9["e_value"] == 5.0 and r9["max_perm_err"] < 1e-12, r9
    passed += 1

    # Test 10: arXiv:2610.06432 Guard 1 TRAPs (raw LR > n0, over-budget, non-equivariant order bias)
    r10_ceil = index_betting_evalue_guard(candidate_lr=12.0, null_lrs=null_9, claimed_e_value=12.0)
    r10_bud = index_betting_evalue_guard(
        candidate_lr=6.0, null_lrs=null_9, bet_fn=lambda xs: [1.5 * x / sum(xs) for x in xs],
    )
    r10_perm = index_betting_evalue_guard(
        candidate_lr=6.0, null_lrs=null_9,
        bet_fn=lambda xs: [(x + (1.0 if i == 0 else 0.0)) / (sum(xs) + 1.0) for i, x in enumerate(xs)],
    )
    assert r10_ceil["status"] == "FAIL_CLAIMED_EXCEEDS_BATCH_CEILING", r10_ceil
    assert r10_bud["status"] == "FAIL_BUDGET_EXCEEDED", r10_bud
    assert r10_perm["status"] == "FAIL_PERMUTATION_EQUIVARIANCE_VIOLATED", r10_perm
    passed += 1

    # Test 11: arXiv:2610.06432 Guard 2 (Log-gap decomposition & valid stopping PASS)
    r11 = valid_stopping_log_gap_guard(
        true_candidate_lr=30.0, est_candidate_lr=28.0,
        true_null_lrs=[90.0 / 99.0] * 99, est_null_lrs=[90.0 / 99.0] * 99,
        alpha=0.05, max_betting_cost_nats=1.0,
    )
    assert r11["status"] == "PASS" and r11["stop_allowed"] is True and r11["identity_err"] < 1e-12, r11
    assert abs(r11["e_est_idx"] - 23.728814) < 1e-4, r11
    passed += 1

    # Test 12: arXiv:2610.06432 Guard 2 TRAPs (under-powered null pool n0=5 & raw LR >= 20 false stop) + wrapper
    r12_small = valid_stopping_log_gap_guard(
        true_candidate_lr=25.0, est_candidate_lr=25.0,
        true_null_lrs=[1.0, 1.0, 1.0, 1.0], est_null_lrs=[1.0, 1.0, 1.0, 1.0],
        alpha=0.05, max_betting_cost_nats=1.0,
    )
    r12_raw = run_wave146_guards({
        "valid_stopping": {
            "true_candidate_lr": 25.0, "est_candidate_lr": 25.0,
            "true_null_lrs": [115.0 / 99.0] * 99, "est_null_lrs": [115.0 / 99.0] * 99,
            "alpha": 0.05, "max_betting_cost_nats": 1.0,
        }
    })
    assert r12_small["status"] == "FAIL" and any("BATCH_CEILING_BELOW_THRESHOLD" in f for f in r12_small["flags"]), r12_small
    assert r12_raw["status"] == "FAIL" and abs(r12_raw["results"]["valid_stopping"]["e_est_idx"] - 17.857143) < 1e-4, r12_raw
    passed += 1

    print(f"WAVE146_SELFTESTS: {passed}/{total} PASS")


if __name__ == "__main__":
    _run_selftests()
