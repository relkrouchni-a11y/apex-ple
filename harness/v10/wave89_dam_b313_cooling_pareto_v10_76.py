"""APEX-HERMES v10.76 (Wave 89):
1. USACE EM 1110-2-2200 Concrete Gravity Dam Stability (sliding, uplift, drain effectiveness,
   middle-third eccentricity, and iterative cracked-base uplift redistribution).
2. ASME B31.3 §302.3.5 / §319 Thermal Expansion Displacement Stress Range (Eq. 1a/1b/1c,
   2020 vs 2022/2024 f-factor, liberalized S_L term, and guided-cantilever U-loop leg check).
3. ASHRAE Fundamentals Ch. 1 Cooling Coil & Cooling Tower Air-Water Enthalpy Balance
   (sensible-only trap, wet-bulb approach trap, tower-ton convention, L/G balance).
4. ParetoSaddler (arXiv:2611.02079v1) Bayesian Bootstrap Pareto Support Gate for harness
   candidate patch promotion across repeated runs.

Zero external dependencies (pure Python stdlib). Deterministic, audit-grade physics guards.
"""

from __future__ import annotations

import math
import random
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. USACE EM 1110-2-2200 Gravity Dam Uplift, Sliding & Cracked-Base Solver
# ---------------------------------------------------------------------------

def _bilinear_uplift(
    B_m: float,
    H_u_m: float,
    H_t_m: float,
    x_d_m: float,
    drain_eff: float,
    gamma_w: float = 9.81,
    crack_len_m: float = 0.0,
) -> Tuple[float, float, float]:
    """Return (U_kN_per_m, M_U_about_toe_kNm_per_m, p_d_kPa) for trapezoidal dam base.

    x is measured from the upstream heel (x=0) to downstream toe (x=B).
    Full reservoir head gamma_w * H_u penetrates any upstream heel crack of length crack_len_m.
    If crack extends past the drain line (crack_len_m >= x_d_m), drains become ineffective.
    """
    p_u = gamma_w * H_u_m
    p_t = gamma_w * H_t_m
    x_c = max(0.0, min(B_m, crack_len_m))

    if x_c >= B_m - 1e-12:
        u = p_u * B_m
        m_u = u * (B_m / 2.0)
        return u, m_u, p_u

    if x_c >= x_d_m or drain_eff <= 0.0:
        # Crack past drains or drain failed: full head on [0, x_c], linear to p_t on [x_c, B]
        u_crack = p_u * x_c
        m_crack = u_crack * (B_m - x_c / 2.0)
        rem = B_m - x_c
        u_rect = p_t * rem
        m_rect = u_rect * (rem / 2.0)
        u_tri = 0.5 * (p_u - p_t) * rem
        m_tri = u_tri * (2.0 * rem / 3.0)
        return u_crack + u_rect + u_tri, m_crack + m_rect + m_tri, p_u

    # Uncracked or crack shorter than x_d: drains remain active at x_d
    p_d = gamma_w * (H_t_m + (1.0 - drain_eff) * (H_u_m - H_t_m))
    # Segment 1: [0, x_c] constant p_u
    u1 = p_u * x_c
    m1 = u1 * (B_m - x_c / 2.0)
    # Segment 2: [x_c, x_d] trapezoid from p_u to p_d
    L2 = x_d_m - x_c
    u2_rect = p_d * L2
    m2_rect = u2_rect * (B_m - (x_c + L2 / 2.0))
    u2_tri = 0.5 * (p_u - p_d) * L2
    m2_tri = u2_tri * (B_m - (x_c + L2 / 3.0))
    # Segment 3: [x_d, B] trapezoid from p_d to p_t
    L3 = B_m - x_d_m
    u3_rect = p_t * L3
    m3_rect = u3_rect * (L3 / 2.0)
    u3_tri = 0.5 * (p_d - p_t) * L3
    m3_tri = u3_tri * (2.0 * L3 / 3.0)
    return u1 + u2_rect + u2_tri + u3_rect + u3_tri, m1 + m2_rect + m2_tri + m3_rect + m3_tri, p_d


def solve_gravity_dam_equilibrium(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Solve USACE EM 1110-2-2200 gravity dam equilibrium with iterative cracked-base uplift."""
    B_m = float(spec["B_m"])
    H_u_m = float(spec["H_u_m"])
    H_t_m = float(spec.get("H_t_m", 0.0))
    x_d_m = float(spec.get("x_d_m", 0.15 * B_m))
    drain_eff = float(spec.get("drain_eff", 0.0))
    gamma_w = float(spec.get("gamma_w", 9.81))
    V_dead = float(spec["V_dead_kN_m"])
    M_V = float(spec["M_V_kNm_m"])
    H_hw = 0.5 * gamma_w * (H_u_m ** 2)
    M_hw = H_hw * (H_u_m / 3.0)
    H_tw = 0.5 * gamma_w * (H_t_m ** 2)
    M_tw = H_tw * (H_t_m / 3.0)
    H_net = float(spec.get("H_net_override_kN_m", H_hw - H_tw))
    M_over_ext = float(spec.get("M_over_ext_kNm_m", 0.0))
    phi_deg = float(spec["phi_deg"])
    c_kpa = float(spec.get("c_kPa", 0.0))

    crack_len = 0.0
    iters = 0
    for it in range(1, 51):
        iters = it
        U, M_U, p_d = _bilinear_uplift(B_m, H_u_m, H_t_m, x_d_m, drain_eff, gamma_w, crack_len)
        V_eff = V_dead - U
        M_net = (M_V + M_tw) - (M_hw + M_U + M_over_ext)
        if V_eff <= 0.0:
            x_R = 0.0
            e = B_m / 2.0
            new_crack = B_m
            break
        x_R = M_net / V_eff
        e = (B_m / 2.0) - x_R
        if e > B_m / 6.0:
            B_eff = max(0.0, 3.0 * x_R)
            new_crack = max(0.0, B_m - B_eff)
        else:
            new_crack = 0.0
        if abs(new_crack - crack_len) < 1e-6:
            crack_len = new_crack
            break
        crack_len = new_crack

    U, M_U, p_d = _bilinear_uplift(B_m, H_u_m, H_t_m, x_d_m, drain_eff, gamma_w, crack_len)
    V_eff = V_dead - U
    M_net = (M_V + M_tw) - (M_hw + M_U + M_over_ext)
    x_R = (M_net / V_eff) if V_eff > 0.0 else 0.0
    e = (B_m / 2.0) - x_R
    cracked = e > (B_m / 6.0) + 1e-6
    B_eff = max(0.0, 3.0 * x_R) if cracked else B_m
    if cracked:
        q_max = (2.0 * V_eff / B_eff) if B_eff > 0.0 else float("inf")
        q_min = 0.0
    else:
        q_max = (V_eff / B_m) * (1.0 + 6.0 * e / B_m)
        q_min = (V_eff / B_m) * (1.0 - 6.0 * e / B_m)

    tan_phi = math.tan(math.radians(phi_deg))
    fs_slide_c0 = (V_eff * tan_phi) / H_net if H_net > 0.0 else float("inf")
    fs_slide = (V_eff * tan_phi + c_kpa * B_eff) / H_net if H_net > 0.0 else float("inf")
    return {
        "U_kN_m": U,
        "M_U_kNm_m": M_U,
        "p_d_kPa": p_d,
        "V_eff_kN_m": V_eff,
        "H_net_kN_m": H_net,
        "x_R_m": x_R,
        "e_m": e,
        "cracked": cracked,
        "B_eff_m": B_eff,
        "L_crack_m": crack_len,
        "q_max_kPa": q_max,
        "q_min_kPa": q_min,
        "FS_sliding_c0": fs_slide_c0,
        "FS_sliding": fs_slide,
        "iterations": iters,
    }


def check_gravity_dam_sliding_uplift(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 1: USACE EM 1110-2-2200 sliding FS & uplift/drain-efficiency verification."""
    errors: List[Dict[str, Any]] = []
    eq = solve_gravity_dam_equilibrium(spec)
    rel_tol = float(spec.get("rel_tol", 0.02))
    drain_eff = float(spec.get("drain_eff", 0.0))

    if drain_eff > 0.50 + 1e-6 and not bool(spec.get("cecw_ed_approved_67pct", False)):
        errors.append({
            "code": "WAVE89_DAM_SLIDING_UPLIFT_FAIL",
            "detail": (
                f"Drain effectiveness E={100.0 * drain_eff:.1f}% exceeds USACE EM 1110-2-2200 default cap "
                "of 50% without explicit CECW-ED approval (or instrumentation verification)."
            ),
        })

    if spec.get("claimed_U_kN_m") is not None:
        c_u = float(spec["claimed_U_kN_m"])
        if abs(c_u - eq["U_kN_m"]) / max(eq["U_kN_m"], 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE89_DAM_SLIDING_UPLIFT_FAIL",
                "detail": (
                    f"Uplift force U mismatch: claimed={c_u:.2f} vs exact={eq['U_kN_m']:.2f} kN/m "
                    f"(rel_err={100.0 * (c_u - eq['U_kN_m']) / eq['U_kN_m']:+.2f}%, L_crack={eq['L_crack_m']:.4f} m)."
                ),
            })

    if spec.get("claimed_FS_sliding") is not None:
        c_fs = float(spec["claimed_FS_sliding"])
        ref_fs = eq["FS_sliding"]
        if abs(c_fs - ref_fs) / max(ref_fs, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE89_DAM_SLIDING_UPLIFT_FAIL",
                "detail": (
                    f"USACE sliding FS mismatch: claimed={c_fs:.4f} vs exact={ref_fs:.4f} "
                    f"(rel_err={100.0 * (c_fs - ref_fs) / ref_fs:+.2f}%, V_eff={eq['V_eff_kN_m']:.2f} kN/m, "
                    f"L_c={eq['B_eff_m']:.4f} m)."
                ),
            })

    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": eq}


def check_gravity_dam_cracked_base(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 2: USACE EM 1110-2-2200 middle-third eccentricity & cracked-base redistribution."""
    errors: List[Dict[str, Any]] = []
    eq = solve_gravity_dam_equilibrium(spec)
    rel_tol = float(spec.get("rel_tol", 0.02))

    if spec.get("claimed_cracked") is not None and bool(spec["claimed_cracked"]) != eq["cracked"]:
        errors.append({
            "code": "WAVE89_DAM_CRACKED_BASE_FAIL",
            "detail": (
                f"Base crack state mismatch: claimed_cracked={bool(spec['claimed_cracked'])} vs "
                f"exact={eq['cracked']} (e={eq['e_m']:.4f} m vs B/6={float(spec['B_m']) / 6.0:.4f} m)."
            ),
        })

    if spec.get("claimed_B_eff_m") is not None:
        c_b = float(spec["claimed_B_eff_m"])
        if abs(c_b - eq["B_eff_m"]) / max(eq["B_eff_m"], 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE89_DAM_CRACKED_BASE_FAIL",
                "detail": (
                    f"Effective compressed base B_eff mismatch: claimed={c_b:.4f} m vs "
                    f"exact={eq['B_eff_m']:.4f} m (converged L_crack={eq['L_crack_m']:.4f} m)."
                ),
            })

    if spec.get("claimed_q_max_kPa") is not None:
        c_q = float(spec["claimed_q_max_kPa"])
        if abs(c_q - eq["q_max_kPa"]) / max(eq["q_max_kPa"], 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE89_DAM_CRACKED_BASE_FAIL",
                "detail": (
                    f"Base toe pressure q_max mismatch: claimed={c_q:.2f} kPa vs exact={eq['q_max_kPa']:.2f} kPa "
                    "(use 2*V_eff/(3*x_R) with iterated uplift when e > B/6)."
                ),
            })

    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": eq}


# ---------------------------------------------------------------------------
# 2. ASME B31.3 §302.3.5 / §319 Thermal Expansion Displacement Stress Range
# ---------------------------------------------------------------------------

def asme_b313_stress_range_factor(
    N_eq: float,
    edition: str = "2020",
    allow_fm_1_2: bool = True,
) -> float:
    """ASME B31.3 Eq. (1c) stress range factor f for 2004-2020 vs 2022/2024 editions."""
    if N_eq <= 0.0:
        raise ValueError("N_eq must be strictly positive.")
    f_max = 1.2 if allow_fm_1_2 else 1.0
    ed = str(edition).strip()
    if ed in {"2022", "2024"}:
        f_raw = 20.0 * (N_eq ** (-0.333))
    else:
        f_raw = 6.0 * (N_eq ** (-0.2))
    return max(0.15, min(f_max, f_raw))


def check_asme_b313_sa(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 3: ASME B31.3 §302.3.5(d) Eq. (1a)/(1b)/(1c) allowable displacement stress range."""
    errors: List[Dict[str, Any]] = []
    S_c = float(spec["S_c_MPa"])
    S_h = float(spec["S_h_MPa"])
    S_L = spec.get("S_L_MPa")
    N_eq = float(spec["N_eq"])
    edition = str(spec.get("edition", "2020"))
    allow_fm_1_2 = bool(spec.get("allow_fm_1_2", True))
    liberalized = bool(spec.get("use_liberalized", False))
    rel_tol = float(spec.get("rel_tol", 0.01))

    f_exact = asme_b313_stress_range_factor(N_eq, edition=edition, allow_fm_1_2=allow_fm_1_2)
    sc_eff = min(S_c, 138.0) if f_exact > 1.0 else S_c
    sh_eff = min(S_h, 138.0) if f_exact > 1.0 else S_h

    if liberalized and S_L is not None and S_h > float(S_L):
        sa_exact = f_exact * (1.25 * (sc_eff + sh_eff) - float(S_L))
    else:
        sa_exact = f_exact * (1.25 * sc_eff + 0.25 * sh_eff)

    if spec.get("claimed_f") is not None:
        c_f = float(spec["claimed_f"])
        if abs(c_f - f_exact) > 0.005:
            errors.append({
                "code": "WAVE89_ASME_B313_SA_FACTOR_FAIL",
                "detail": (
                    f"ASME B31.3 ({edition}) stress range factor f mismatch: claimed={c_f:.4f} vs "
                    f"exact={f_exact:.4f} at N_eq={N_eq:.1f}."
                ),
            })

    if spec.get("claimed_SA_MPa") is not None:
        c_sa = float(spec["claimed_SA_MPa"])
        if abs(c_sa - sa_exact) / max(sa_exact, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE89_ASME_B313_SA_FACTOR_FAIL",
                "detail": (
                    f"ASME B31.3 S_A mismatch: claimed={c_sa:.3f} MPa vs exact={sa_exact:.3f} MPa "
                    f"(rel_err={100.0 * (c_sa - sa_exact) / sa_exact:+.2f}%, f={f_exact:.4f}, liberalized={liberalized})."
                ),
            })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {"f_exact": f_exact, "SA_exact_MPa": sa_exact},
    }


def check_asme_b313_loop_expansion(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 4: ASME B31.3 free thermal growth & guided-cantilever U-loop bending check."""
    errors: List[Dict[str, Any]] = []
    alpha_per_c = float(spec["alpha_per_C"])
    L_m = float(spec["L_m"])
    T_min_c = float(spec["T_min_C"])
    T_max_c = float(spec["T_max_C"])
    E_a_mpa = float(spec["E_a_MPa"])
    D_mm = float(spec["D_mm"])
    H_mm = float(spec["H_mm"])
    SA_mpa = float(spec["SA_MPa"])
    rel_tol = float(spec.get("rel_tol", 0.015))

    dL_mm = alpha_per_c * (L_m * 1000.0) * (T_max_c - T_min_c)
    delta_mm = 0.5 * dL_mm
    S_bend_mpa = (3.0 * E_a_mpa * D_mm * delta_mm) / (H_mm ** 2)
    H_min_mm = math.sqrt((3.0 * E_a_mpa * D_mm * delta_mm) / SA_mpa)

    if spec.get("claimed_dL_mm") is not None:
        c_dl = float(spec["claimed_dL_mm"])
        if abs(c_dl - dL_mm) / max(dL_mm, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE89_ASME_B313_LOOP_EXPANSION_FAIL",
                "detail": f"Thermal expansion dL mismatch: claimed={c_dl:.3f} mm vs exact={dL_mm:.3f} mm.",
            })

    if spec.get("claimed_S_bend_MPa") is not None:
        c_sb = float(spec["claimed_S_bend_MPa"])
        if abs(c_sb - S_bend_mpa) / max(S_bend_mpa, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE89_ASME_B313_LOOP_EXPANSION_FAIL",
                "detail": f"Guided-cantilever stress mismatch: claimed={c_sb:.2f} vs exact={S_bend_mpa:.2f} MPa.",
            })

    if spec.get("claimed_pass") is True and S_bend_mpa > SA_mpa:
        errors.append({
            "code": "WAVE89_ASME_B313_LOOP_EXPANSION_FAIL",
            "detail": (
                f"U-loop leg H={H_mm:.1f} mm overstressed: S={S_bend_mpa:.2f} MPa > S_A={SA_mpa:.2f} MPa "
                f"(required H_min={H_min_mm:.1f} mm)."
            ),
        })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {"dL_mm": dL_mm, "delta_mm": delta_mm, "S_bend_MPa": S_bend_mpa, "H_min_mm": H_min_mm},
    }


# ---------------------------------------------------------------------------
# 3. ASHRAE Fundamentals Ch. 1 Cooling Coil & Cooling Tower Enthalpy Balance
# ---------------------------------------------------------------------------

def moist_air_enthalpy_ip(T_db_f: float, W_lb_lb: float) -> float:
    """ASHRAE Fundamentals Ch. 1 moist-air enthalpy h [Btu/lbm_da]."""
    return 0.240 * T_db_f + W_lb_lb * (1061.0 + 0.444 * T_db_f)


def check_cooling_enthalpy_balance(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 5: Catch sensible-only coil trap, dry-bulb approach trap, and tower-ton trap."""
    errors: List[Dict[str, Any]] = []
    rel_tol = float(spec.get("rel_tol", 0.02))
    metrics: Dict[str, Any] = {}

    if "cfm" in spec:
        cfm = float(spec["cfm"])
        T_in = float(spec["T_db_in_F"])
        T_out = float(spec["T_db_out_F"])
        W_in = float(spec["W_in"])
        W_out = float(spec["W_out"])
        h_in = moist_air_enthalpy_ip(T_in, W_in)
        h_out = moist_air_enthalpy_ip(T_out, W_out)
        Q_t = 4.5 * cfm * (h_in - h_out)
        Q_s = 1.08 * cfm * (T_in - T_out)
        shr = Q_s / Q_t if Q_t > 0.0 else 1.0
        metrics.update({"h_in": h_in, "h_out": h_out, "Q_total_btuh": Q_t, "Q_sensible_btuh": Q_s, "SHR": shr})
        if spec.get("claimed_Q_total_btuh") is not None:
            c_q = float(spec["claimed_Q_total_btuh"])
            if abs(c_q - Q_t) / max(abs(Q_t), 1e-9) > rel_tol:
                errors.append({
                    "code": "WAVE89_COOLING_ENTHALPY_BALANCE_FAIL",
                    "detail": (
                        f"Dehumidifying coil total heat mismatch: claimed={c_q:.1f} vs exact={Q_t:.1f} Btu/hr "
                        f"(rel_err={100.0 * (c_q - Q_t) / Q_t:+.2f}%; sensible-only Q_s={Q_s:.1f} Btu/hr, SHR={shr:.4f})."
                    ),
                })

    if "T_w_in_F" in spec and "T_w_out_F" in spec and "T_wb_in_F" in spec:
        tw_in = float(spec["T_w_in_F"])
        tw_out = float(spec["T_w_out_F"])
        twb_in = float(spec["T_wb_in_F"])
        rng = tw_in - tw_out
        app = tw_out - twb_in
        eff = rng / (rng + app) if (rng + app) > 0.0 else 0.0
        metrics.update({"range_F": rng, "approach_F": app, "effectiveness": eff})
        if spec.get("claimed_approach_F") is not None:
            c_app = float(spec["claimed_approach_F"])
            if abs(c_app - app) > 0.25:
                errors.append({
                    "code": "WAVE89_COOLING_ENTHALPY_BALANCE_FAIL",
                    "detail": (
                        f"Cooling tower approach mismatch: claimed={c_app:.2f} F vs exact wet-bulb approach={app:.2f} F "
                        "(do not use entering dry-bulb temperature)."
                    ),
                })
        if spec.get("gpm") is not None and spec.get("claimed_tower_tons") is not None:
            q_w = 500.0 * float(spec["gpm"]) * rng
            tower_tons_exact = q_w / 15000.0
            c_tons = float(spec["claimed_tower_tons"])
            if abs(c_tons - tower_tons_exact) / max(tower_tons_exact, 1e-9) > rel_tol:
                errors.append({
                    "code": "WAVE89_COOLING_ENTHALPY_BALANCE_FAIL",
                    "detail": (
                        f"Cooling tower capacity mismatch: claimed={c_tons:.2f} tons vs exact={tower_tons_exact:.2f} "
                        "tower tons (use 15,000 Btu/hr per tower ton, not 12,000 Btu/hr refrigeration ton)."
                    ),
                })

    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": metrics}


# ---------------------------------------------------------------------------
# 4. ParetoSaddler (arXiv:2611.02079v1) Bayesian Bootstrap Pareto Support Gate
# ---------------------------------------------------------------------------

def bayesian_pareto_support(
    delta_q: Sequence[float],
    delta_c_rel: Sequence[float],
    eps_q: float = 0.10,
    n_draws: int = 2000,
    seed: int = 42,
) -> float:
    """Dirichlet Bayesian bootstrap P(mean dQ > 0 OR (mean dC_rel < 0 AND mean dQ >= -eps_q))."""
    m = len(delta_q)
    if m == 0 or m != len(delta_c_rel):
        raise ValueError("delta_q and delta_c_rel must be non-empty and equal length.")
    rng = random.Random(seed)
    hits = 0
    for _ in range(n_draws):
        ws = [rng.gammavariate(1.0, 1.0) for _ in range(m)]
        s = sum(ws)
        mq = sum(w * q for w, q in zip(ws, delta_q)) / s
        mc = sum(w * c for w, c in zip(ws, delta_c_rel)) / s
        if (mq > 0.0) or (mc < 0.0 and mq >= -eps_q):
            hits += 1
    return hits / float(n_draws)


def check_paretosaddler_promotion(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 6: Block uncertified harness candidate promotion lacking Pareto bootstrap support."""
    errors: List[Dict[str, Any]] = []
    dq = [float(x) for x in spec["delta_q"]]
    dc = [float(x) for x in spec["delta_c_rel"]]
    gamma = float(spec.get("gamma", 0.70))
    eps_q = float(spec.get("eps_q", 0.10))
    n_draws = int(spec.get("n_draws", 2000))
    support = bayesian_pareto_support(dq, dc, eps_q=eps_q, n_draws=n_draws, seed=int(spec.get("seed", 42)))
    promoted = bool(spec.get("claimed_promote", True))
    if promoted and support < gamma:
        errors.append({
            "code": "WAVE89_PARETOSADDLER_PROMOTION_FAIL",
            "detail": (
                f"Candidate patch promoted without Bayesian Pareto support: support={support:.4f} < "
                f"gamma={gamma:.2f} (arXiv:2611.02079v1; eps_q={eps_q:.2f})."
            ),
        })
    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {"pareto_support": support, "gamma": gamma, "mean_dq": sum(dq) / len(dq), "mean_dc_rel": sum(dc) / len(dc)},
    }


# ---------------------------------------------------------------------------
# Live serve.py Repair Hint Builder
# ---------------------------------------------------------------------------

def build_w89_coupled_repair_hint(findings: Sequence[Dict[str, Any]]) -> str:
    codes = {str(f.get("code", "")) for f in findings if isinstance(f, dict)}
    hints: List[str] = []
    if "WAVE89_DAM_SLIDING_UPLIFT_FAIL" in codes or "WAVE89_DAM_CRACKED_BASE_FAIL" in codes:
        hints.append(
            "USACE_DAM_REPAIR: apply full bilinear uplift U (USACE default drain cap E<=0.50; E=0 when failed), "
            "iterate cracked-base length L_crack=B-3*x_R with full gamma_w*H_u in crack, and apply cohesion c only on L_c=B_eff."
        )
    if "WAVE89_ASME_B313_SA_FACTOR_FAIL" in codes or "WAVE89_ASME_B313_LOOP_EXPANSION_FAIL" in codes:
        hints.append(
            "ASME_B313_REPAIR: compute f=6.0*N^(-0.2) (2020) or 20*N^(-0.333) (2022/2024) capped at 1.0/1.2 (floor 0.15), "
            "evaluate S_A=f*(1.25*S_c+0.25*S_h) or liberalized f*(1.25*(S_c+S_h)-S_L), and size U-loop H>=sqrt(3*E_a*D*dL/(2*S_A))."
        )
    if "WAVE89_COOLING_ENTHALPY_BALANCE_FAIL" in codes:
        hints.append(
            "PSYCHRO_ENTHALPY_REPAIR: use Q_t=4.5*CFM*dh_a with h=0.240*T+W*(1061+0.444*T) (not sensible-only 1.08*CFM*dT), "
            "wet-bulb approach T_w_out-T_wb_in, and 15,000 Btu/hr per tower ton."
        )
    if "WAVE89_PARETOSADDLER_PROMOTION_FAIL" in codes:
        hints.append(
            "PARETOSADDLER_GATE: require Bayesian bootstrap Pareto support >= 0.70 over paired runs before promoting candidate patch."
        )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# Unified Wave 89 Orchestrator & Self-Test
# ---------------------------------------------------------------------------

def run_wave89_dam_b313_cooling_pareto_guard(
    dam_sliding_spec: Optional[Dict[str, Any]] = None,
    dam_crack_spec: Optional[Dict[str, Any]] = None,
    b313_sa_spec: Optional[Dict[str, Any]] = None,
    b313_loop_spec: Optional[Dict[str, Any]] = None,
    cooling_spec: Optional[Dict[str, Any]] = None,
    pareto_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking: List[Dict[str, Any]] = []
    details: Dict[str, Any] = {}
    for name, sp, fn in [
        ("dam_sliding", dam_sliding_spec, check_gravity_dam_sliding_uplift),
        ("dam_crack", dam_crack_spec, check_gravity_dam_cracked_base),
        ("b313_sa", b313_sa_spec, check_asme_b313_sa),
        ("b313_loop", b313_loop_spec, check_asme_b313_loop_expansion),
        ("cooling", cooling_spec, check_cooling_enthalpy_balance),
        ("pareto", pareto_spec, check_paretosaddler_promotion),
    ]:
        if sp is not None:
            r = fn(sp)
            details[name] = r
            blocking.extend(r["blocking_errors"])
    return {
        "passed": len(blocking) == 0,
        "blocking_errors": blocking,
        "repair_hint": build_w89_coupled_repair_hint(blocking),
        "details": details,
    }


def run_wave89_selftest() -> Dict[str, Any]:
    dam_base = {
        "B_m": 26.0, "H_u_m": 38.0, "H_t_m": 4.0, "x_d_m": 3.9,
        "drain_eff": 0.0, "gamma_w": 9.81, "V_dead_kN_m": 14880.0,
        "M_V_kNm_m": 253920.0, "phi_deg": 35.0, "c_kPa": 150.0,
    }
    clean = run_wave89_dam_b313_cooling_pareto_guard(
        dam_sliding_spec={**dam_base, "claimed_U_kN_m": 5997.67, "claimed_FS_sliding": 1.3624},
        dam_crack_spec={**dam_base, "claimed_cracked": True, "claimed_B_eff_m": 22.1539, "claimed_q_max_kPa": 801.88},
        b313_sa_spec={"S_c_MPa": 137.9, "S_h_MPa": 130.3, "S_L_MPa": 41.4, "N_eq": 22584.375, "edition": "2020", "use_liberalized": True, "claimed_f": 0.8080, "claimed_SA_MPa": 237.419},
        b313_loop_spec={"alpha_per_C": 12.6e-6, "L_m": 60.0, "T_min_C": 21.0, "T_max_C": 260.0, "E_a_MPa": 203400.0, "D_mm": 219.1, "H_mm": 8600.0, "SA_MPa": 165.591, "claimed_dL_mm": 180.684, "claimed_pass": True},
        cooling_spec={"cfm": 10000.0, "T_db_in_F": 80.0, "T_db_out_F": 55.0, "W_in": 0.01120, "W_out": 0.00857, "claimed_Q_total_btuh": 404053.9, "T_w_in_F": 95.0, "T_w_out_F": 85.0, "T_wb_in_F": 78.0, "claimed_approach_F": 7.0, "gpm": 300.0, "claimed_tower_tons": 100.0},
        pareto_spec={"delta_q": [0.08, 0.05, 0.11, 0.02], "delta_c_rel": [-0.04, -0.01, -0.08, 0.01], "claimed_promote": True},
    )
    assert clean["passed"], f"Wave 89 clean selftest failed: {clean['blocking_errors']}"

    sab = run_wave89_dam_b313_cooling_pareto_guard(
        dam_sliding_spec={**dam_base, "c_kPa": 0.0, "claimed_FS_sliding": 1.4875},  # omitted uplift trap (+67.5%)
        dam_crack_spec={**dam_base, "claimed_cracked": False, "claimed_B_eff_m": 26.0, "claimed_q_max_kPa": 784.33},
        b313_sa_spec={"S_c_MPa": 137.9, "S_h_MPa": 130.3, "N_eq": 100000.0, "edition": "2020", "claimed_SA_MPa": 204.95},  # omitted f trap (+66.7%)
        b313_loop_spec={"alpha_per_C": 12.6e-6, "L_m": 60.0, "T_min_C": 21.0, "T_max_C": 260.0, "E_a_MPa": 203400.0, "D_mm": 219.1, "H_mm": 8500.0, "SA_MPa": 165.591, "claimed_pass": True},
        cooling_spec={"cfm": 10000.0, "T_db_in_F": 80.0, "T_db_out_F": 55.0, "W_in": 0.01120, "W_out": 0.00857, "claimed_Q_total_btuh": 270000.0},  # sensible-only trap (-33.2%)
        pareto_spec={"delta_q": [-0.06, -0.05, -0.04, -0.07], "delta_c_rel": [-0.05, -0.02, 0.01, -0.04], "eps_q": 0.03, "claimed_promote": True},
    )
    caught = sorted({e["code"] for e in sab["blocking_errors"]})
    expected = sorted([
        "WAVE89_DAM_SLIDING_UPLIFT_FAIL",
        "WAVE89_DAM_CRACKED_BASE_FAIL",
        "WAVE89_ASME_B313_SA_FACTOR_FAIL",
        "WAVE89_ASME_B313_LOOP_EXPANSION_FAIL",
        "WAVE89_COOLING_ENTHALPY_BALANCE_FAIL",
        "WAVE89_PARETOSADDLER_PROMOTION_FAIL",
    ])
    assert caught == expected, f"Expected {expected}, got {caught}"
    return {
        "passed": True,
        "clean_passed": True,
        "sabotage_caught": len(caught),
        "codes": caught,
        "dam_crack_iters": clean["details"]["dam_crack"]["metrics"]["iterations"],
    }


if __name__ == "__main__":
    print(run_wave89_selftest())
