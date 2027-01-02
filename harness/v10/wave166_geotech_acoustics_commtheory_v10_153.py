"""APEX-HERMES v10.153 (Wave 166) — Deterministic Engineering & Agent-Control Guards.

Pure Python 3 stdlib deterministic verifiers covering:
  1. Shallow Foundation Bearing Capacity (Meyerhof / Hansen / Vesic + 4-case GWT + Gross/Net FS)
  2. 1D Terzaghi Primary Consolidation (NC / OC Case 1 & 2) & Layered Pile Axial Capacity (alpha/beta)
  3. Room Acoustics (Sabine vs Eyring RT60, Room Constant R) & HVAC Direct+Reverberant SPL / dB Sum
  4. Composite Partition Transmission Loss (ASTM E90 TL_comp) & Noise Reduction (NR)
  5. Communication-Theoretic CSI-Noise Crossover Gate (Omidvar & Akhlaghi, NeurIPS 2026, arXiv:2605.09121v2)
  6. Cost-Aware Lagrangian Router, Contraction Bound & Best-of-Sequence Monotonicity Guard

Zero external dependencies; safe for Kaggle Stage 2 offline execution.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


def _rel_err(claimed: float, exact: float) -> float:
    denom = abs(exact) if abs(exact) > 1e-12 else 1.0
    return abs(claimed - exact) / denom


def verify_shallow_foundation_bearing(
    b_m: float,
    l_m: float,
    df_m: float,
    phi_deg: float,
    c_kpa: float,
    gamma_kn_m3: float,
    gamma_sat_kn_m3: Optional[float] = None,
    dw_m: Optional[float] = None,
    gamma_w_kn_m3: float = 9.81,
    method: str = "meyerhof",
    q_applied_kpa: Optional[float] = None,
    fs_target: float = 3.0,
    claimed_qu_kpa: Optional[float] = None,
    claimed_qa_kpa: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify shallow foundation bearing capacity (Meyerhof/Hansen/Vesic) with GWT correction."""
    if b_m <= 0 or l_m <= 0 or df_m < 0 or not (0.0 <= phi_deg < 60.0) or gamma_kn_m3 <= 0:
        raise ValueError("Invalid shallow foundation parameters.")

    phi_rad = math.radians(phi_deg)
    n_phi = math.tan(math.radians(45.0 + phi_deg / 2.0)) ** 2
    if phi_deg == 0.0:
        n_q = 1.0
        n_c = math.pi + 2.0
        n_gamma = 0.0
    else:
        tan_phi = math.tan(phi_rad)
        n_q = math.exp(math.pi * tan_phi) * n_phi
        n_c = (n_q - 1.0) / tan_phi
        if method == "meyerhof":
            n_gamma = (n_q - 1.0) * math.tan(1.4 * phi_rad)
        elif method == "hansen":
            n_gamma = 1.5 * (n_q - 1.0) * tan_phi
        elif method == "vesic":
            n_gamma = 2.0 * (n_q + 1.0) * tan_phi
        else:
            raise ValueError(f"Unsupported bearing capacity method: {method}")

    # Meyerhof shape & depth factors
    b_over_l = b_m / l_m
    k_depth = df_m / b_m
    if phi_deg <= 10.0:
        s_c = 1.0 + 0.2 * b_over_l
        s_q = s_gamma = 1.0
        d_c = 1.0 + 0.2 * k_depth
        d_q = d_gamma = 1.0
    else:
        s_c = 1.0 + 0.2 * b_over_l * n_phi
        s_q = s_gamma = 1.0 + 0.1 * b_over_l * n_phi
        sqrt_n_phi = math.sqrt(n_phi)
        d_c = 1.0 + 0.2 * k_depth * sqrt_n_phi
        d_q = d_gamma = 1.0 + 0.1 * k_depth * sqrt_n_phi

    # 4-case Groundwater Table (GWT) correction
    g_sat = gamma_sat_kn_m3 if gamma_sat_kn_m3 is not None else gamma_kn_m3
    gamma_eff = g_sat - gamma_w_kn_m3
    if dw_m is None or dw_m >= df_m + b_m:
        gwt_case = 4
        q0_kpa = gamma_kn_m3 * df_m
        gamma_bar = gamma_kn_m3
    elif dw_m <= df_m:
        gwt_case = 1 if dw_m < df_m else 2
        q0_kpa = gamma_kn_m3 * dw_m + gamma_eff * (df_m - dw_m)
        gamma_bar = gamma_eff
    else:
        gwt_case = 3
        q0_kpa = gamma_kn_m3 * df_m
        gamma_bar = gamma_eff + ((dw_m - df_m) / b_m) * (gamma_kn_m3 - gamma_eff)

    term_c = c_kpa * n_c * s_c * d_c
    term_q = q0_kpa * n_q * s_q * d_q
    term_g = 0.5 * gamma_bar * b_m * n_gamma * s_gamma * d_gamma
    q_u = term_c + term_q + term_g
    q_nu = q_u - q0_kpa
    q_a_net_basis = (q_nu / fs_target) + q0_kpa

    fs_gross = (q_u / q_applied_kpa) if q_applied_kpa and q_applied_kpa > 0 else None
    fs_net = (q_nu / (q_applied_kpa - q0_kpa)) if q_applied_kpa and q_applied_kpa > q0_kpa else None

    passed = True
    traps: List[str] = []

    if claimed_qu_kpa is not None and _rel_err(claimed_qu_kpa, q_u) > rel_tol:
        passed = False
        qu_no_gwt = term_c + (gamma_kn_m3 * df_m) * n_q * s_q * d_q + 0.5 * gamma_kn_m3 * b_m * n_gamma * s_gamma * d_gamma
        if gwt_case in (1, 2, 3) and _rel_err(claimed_qu_kpa, qu_no_gwt) <= 0.02:
            traps.append("FORGOT_GWT_BUOYANCY_GAMMA_PRIME")
        elif phi_deg > 0 and claimed_qu_kpa < 0.05 * q_u:
            traps.append("RADIANS_VS_DEGREES_IN_TAN_PHI")
        else:
            traps.append("QU_MISMATCH")

    if claimed_qa_kpa is not None and _rel_err(claimed_qa_kpa, q_a_net_basis) > rel_tol:
        passed = False
        qa_gross_naive = q_u / fs_target
        if _rel_err(claimed_qa_kpa, qa_gross_naive) <= 0.02:
            traps.append("CONFUSED_GROSS_VS_NET_ALLOWABLE")
        else:
            traps.append("QA_MISMATCH")

    return {
        "pass": passed,
        "method": method,
        "gwt_case": gwt_case,
        "n_q": round(n_q, 4),
        "n_c": round(n_c, 4),
        "n_gamma": round(n_gamma, 4),
        "q0_kpa": round(q0_kpa, 4),
        "q_u_kpa": round(q_u, 4),
        "q_nu_kpa": round(q_nu, 4),
        "q_a_kpa": round(q_a_net_basis, 4),
        "fs_gross": round(fs_gross, 4) if fs_gross is not None else None,
        "fs_net": round(fs_net, 4) if fs_net is not None else None,
        "traps": traps,
    }


def verify_consolidation_and_pile(
    # Optional 1D consolidation parameters
    h0_m: Optional[float] = None,
    e0: Optional[float] = None,
    c_c: Optional[float] = None,
    c_r: Optional[float] = None,
    sigma0_kpa: Optional[float] = None,
    sigmap_kpa: Optional[float] = None,
    delta_sigma_kpa: Optional[float] = None,
    claimed_sc_mm: Optional[float] = None,
    # Optional layered pile parameters
    pile_diameter_m: Optional[float] = None,
    pile_layers: Optional[Sequence[Dict[str, Any]]] = None,
    base_cu_kpa: Optional[float] = None,
    pile_fs: float = 2.5,
    claimed_qu_kn: Optional[float] = None,
    rel_tol: float = 0.02,
) -> Dict[str, Any]:
    """Verify 1D Terzaghi primary consolidation settlement and/or layered pile axial capacity."""
    passed = True
    traps: List[str] = []
    out: Dict[str, Any] = {}

    if h0_m is not None:
        if None in (e0, c_c, sigma0_kpa, delta_sigma_kpa):
            raise ValueError("Missing consolidation parameters.")
        sp = sigmap_kpa if sigmap_kpa is not None else sigma0_kpa
        sf = sigma0_kpa + delta_sigma_kpa
        h0_mm = h0_m * 1000.0
        if sp <= sigma0_kpa + 1e-9:
            regime = "NC"
            sc_mm = (c_c * h0_mm / (1.0 + e0)) * math.log10(sf / sigma0_kpa)
        elif sf <= sp:
            if c_r is None:
                raise ValueError("c_r required for overconsolidated clay.")
            regime = "OC_CASE_1"
            sc_mm = (c_r * h0_mm / (1.0 + e0)) * math.log10(sf / sigma0_kpa)
        else:
            if c_r is None:
                raise ValueError("c_r required for overconsolidated clay Case 2.")
            regime = "OC_CASE_2"
            sc1 = (c_r * h0_mm / (1.0 + e0)) * math.log10(sp / sigma0_kpa)
            sc2 = (c_c * h0_mm / (1.0 + e0)) * math.log10(sf / sp)
            sc_mm = sc1 + sc2

        out["consolidation_regime"] = regime
        out["sc_mm"] = round(sc_mm, 4)

        if claimed_sc_mm is not None and _rel_err(claimed_sc_mm, sc_mm) > rel_tol:
            passed = False
            sc_all_cc = (c_c * h0_mm / (1.0 + e0)) * math.log10(sf / sigma0_kpa)
            if regime.startswith("OC") and _rel_err(claimed_sc_mm, sc_all_cc) <= 0.02:
                traps.append("USED_CC_INSTEAD_OF_CR_IN_OC_CLAY")
            else:
                traps.append("CONSOLIDATION_SETTLEMENT_MISMATCH")

    if pile_diameter_m is not None and pile_layers is not None:
        perimeter = math.pi * pile_diameter_m
        area_b = math.pi * (pile_diameter_m ** 2) / 4.0
        qs_total = 0.0
        for layer in pile_layers:
            l_m = float(layer["length_m"])
            ltype = layer["type"]
            if ltype == "clay_alpha":
                fs_unit = float(layer["alpha"]) * float(layer["cu_kpa"])
            elif ltype == "sand_beta":
                fs_unit = float(layer["beta"]) * float(layer["sigma_v_mid_kpa"])
            else:
                raise ValueError(f"Unsupported pile layer type: {ltype}")
            qs_total += fs_unit * perimeter * l_m
        qb = (9.0 * base_cu_kpa * area_b) if base_cu_kpa is not None else 0.0
        qu_kn = qs_total + qb
        qa_kn = qu_kn / pile_fs
        out["pile_qs_kn"] = round(qs_total, 4)
        out["pile_qb_kn"] = round(qb, 4)
        out["pile_qu_kn"] = round(qu_kn, 4)
        out["pile_qa_kn"] = round(qa_kn, 4)

        if claimed_qu_kn is not None and _rel_err(claimed_qu_kn, qu_kn) > rel_tol:
            passed = False
            traps.append("PILE_CAPACITY_MISMATCH")

    out["pass"] = passed
    out["traps"] = traps
    return out


def verify_room_acoustics_and_hvac_spl(
    volume_m3: float,
    surfaces: Sequence[Tuple[float, float]],
    sources: Optional[Sequence[Dict[str, float]]] = None,
    claimed_rt60_s: Optional[float] = None,
    claimed_lp_total_db: Optional[float] = None,
    rel_tol: float = 0.02,
    db_tol: float = 0.5,
) -> Dict[str, Any]:
    """Verify Sabine/Eyring RT60, room constant R, and HVAC direct+reverberant SPL summation."""
    if volume_m3 <= 0 or not surfaces:
        raise ValueError("Invalid room acoustics inputs.")

    s_total = sum(s for s, _ in surfaces)
    a_total = sum(s * a for s, a in surfaces)
    if s_total <= 0 or a_total <= 0:
        raise ValueError("Surface area and absorption must be positive.")

    alpha_bar = a_total / s_total
    if not (0.0 < alpha_bar < 1.0):
        raise ValueError("Mean absorption coefficient alpha_bar must be in (0, 1).")

    r_const = (s_total * alpha_bar) / (1.0 - alpha_bar)
    rt60_sabine = 0.161 * volume_m3 / a_total
    rt60_eyring = 0.161 * volume_m3 / (-s_total * math.log(1.0 - alpha_bar))
    recommended_rt60 = rt60_eyring if alpha_bar > 0.20 else rt60_sabine

    lp_list: List[float] = []
    lp_list_wrong_a: List[float] = []
    if sources:
        for src in sources:
            if "lp_db" in src:
                lp_val = float(src["lp_db"])
                lp_list.append(lp_val)
                lp_list_wrong_a.append(lp_val)
            else:
                lw = float(src["lw_db"])
                q_dir = float(src.get("q", 2.0))
                r_m = float(src["r_m"])
                direct = q_dir / (4.0 * math.pi * (r_m ** 2))
                lp_val = lw + 10.0 * math.log10(direct + 4.0 / r_const)
                lp_bad = lw + 10.0 * math.log10(direct + 4.0 / a_total)
                lp_list.append(lp_val)
                lp_list_wrong_a.append(lp_bad)
        lp_total_db = 10.0 * math.log10(sum(10.0 ** (lp / 10.0) for lp in lp_list))
    else:
        lp_total_db = None

    passed = True
    traps: List[str] = []

    if claimed_rt60_s is not None and _rel_err(claimed_rt60_s, recommended_rt60) > rel_tol:
        passed = False
        if alpha_bar > 0.20 and _rel_err(claimed_rt60_s, rt60_sabine) <= 0.02:
            traps.append("USED_SABINE_AT_HIGH_ALPHA_INSTEAD_OF_EYRING")
        else:
            traps.append("RT60_MISMATCH")

    if claimed_lp_total_db is not None and lp_total_db is not None:
        if abs(claimed_lp_total_db - lp_total_db) > db_tol:
            passed = False
            linear_sum = sum(lp_list)
            lp_wrong_a_tot = 10.0 * math.log10(sum(10.0 ** (lp / 10.0) for lp in lp_list_wrong_a))
            if len(lp_list) >= 2 and abs(claimed_lp_total_db - linear_sum) <= 1.0:
                traps.append("LINEAR_DB_ADDITION")
            elif abs(claimed_lp_total_db - lp_wrong_a_tot) <= 0.4:
                traps.append("USED_ABSORPTION_A_INSTEAD_OF_ROOM_CONSTANT_R")
            else:
                traps.append("SPL_MISMATCH")

    return {
        "pass": passed,
        "s_total_m2": round(s_total, 4),
        "a_total_m2": round(a_total, 4),
        "alpha_bar": round(alpha_bar, 4),
        "room_constant_r_m2": round(r_const, 4),
        "rt60_sabine_s": round(rt60_sabine, 4),
        "rt60_eyring_s": round(rt60_eyring, 4),
        "recommended_rt60_s": round(recommended_rt60, 4),
        "lp_sources_db": [round(x, 4) for x in lp_list],
        "lp_total_db": round(lp_total_db, 4) if lp_total_db is not None else None,
        "traps": traps,
    }


def verify_composite_tl_and_nr(
    elements: Sequence[Tuple[float, float]],
    a_receiving_m2: Optional[float] = None,
    claimed_tl_comp_db: Optional[float] = None,
    claimed_nr_db: Optional[float] = None,
    db_tol: float = 0.5,
) -> Dict[str, Any]:
    """Verify ASTM E90 composite partition TL (logarithmic tau average) and Noise Reduction NR."""
    if not elements:
        raise ValueError("elements must be non-empty list of (area_m2, tl_db).")

    s_part = sum(s for s, _ in elements)
    if s_part <= 0:
        raise ValueError("Total partition area must be positive.")

    tau_area = sum(s * (10.0 ** (-tl / 10.0)) for s, tl in elements)
    tau_comp = tau_area / s_part
    tl_comp = -10.0 * math.log10(tau_comp)
    tl_arith_trap = sum(s * tl for s, tl in elements) / s_part

    nr_db: Optional[float] = None
    if a_receiving_m2 is not None:
        if a_receiving_m2 <= 0:
            raise ValueError("Receiving room absorption must be positive.")
        nr_db = tl_comp - 10.0 * math.log10(s_part / a_receiving_m2)

    passed = True
    traps: List[str] = []

    if claimed_tl_comp_db is not None and abs(claimed_tl_comp_db - tl_comp) > db_tol:
        passed = False
        if abs(claimed_tl_comp_db - tl_arith_trap) <= 0.5:
            traps.append("ARITHMETIC_TL_AVERAGE_INSTEAD_OF_LOG_TAU")
        else:
            traps.append("TL_COMP_MISMATCH")

    if claimed_nr_db is not None and nr_db is not None:
        if abs(claimed_nr_db - nr_db) > db_tol:
            passed = False
            nr_flipped = tl_comp + 10.0 * math.log10(s_part / a_receiving_m2)
            if abs(claimed_nr_db - nr_flipped) <= 0.5:
                traps.append("NR_SIGN_FLIP_ON_LOG_S_OVER_A")
            else:
                traps.append("NR_MISMATCH")

    return {
        "pass": passed,
        "s_partition_m2": round(s_part, 4),
        "tau_comp": tau_comp,
        "tl_comp_db": round(tl_comp, 4),
        "nr_db": round(nr_db, 4) if nr_db is not None else None,
        "traps": traps,
    }


def gate_csi_noise_combiner(
    amplitudes: Sequence[float],
    sigma_w_sq: float,
    sigma_sq: float = 1.0,
) -> Dict[str, Any]:
    """Communication-Theoretic CSI-Noise Crossover Gate (Omidvar & Akhlaghi, arXiv:2605.09121v2 Eq. 5-6).

    Decides whether quality-weighted combining (MRC) beats equal-gain combining (EGC)
    given candidate reliability amplitudes a_i and judge noise variance sigma_w^2.
    """
    d = len(amplitudes)
    if d < 2 or any(a <= 0.0 for a in amplitudes) or sigma_w_sq < 0.0 or sigma_sq <= 0.0:
        raise ValueError("Invalid CSI-noise combiner inputs.")

    s1 = sum(amplitudes)
    s2 = sum(a * a for a in amplitudes)
    gamma_mrc_ideal = s2 / sigma_sq
    gamma_egc = (s1 * s1) / (d * sigma_sq)
    e_gamma_hat_mrc = (s2 * (s2 + sigma_w_sq)) / ((s2 + d * sigma_w_sq) * sigma_sq)

    denom = d * (s1 * s1 - s2)
    if denom <= 1e-12 or (d * s2 - s1 * s1) <= 1e-12:
        # Equal amplitudes -> EGC is always optimal (crossover threshold = 0)
        sigma_w_star_sq = 0.0
        decision = "EGC"
    else:
        sigma_w_star_sq = (s2 * (d * s2 - s1 * s1)) / denom
        decision = "MRC" if sigma_w_sq < sigma_w_star_sq else "EGC"

    return {
        "decision": decision,
        "d": d,
        "s1": round(s1, 6),
        "s2": round(s2, 6),
        "sigma_w_star_sq": round(sigma_w_star_sq, 6),
        "sigma_w_star": round(math.sqrt(sigma_w_star_sq), 6),
        "gamma_mrc_ideal": round(gamma_mrc_ideal, 6),
        "gamma_egc": round(gamma_egc, 6),
        "e_gamma_hat_mrc": round(e_gamma_hat_mrc, 6),
    }


def route_lagrangian_and_refinement_guard(
    candidates: Optional[Sequence[Tuple[str, float, float]]] = None,
    lam: float = 0.025,
    c_baseline: float = 1.0,
    q_history: Optional[Sequence[float]] = None,
    q0: Optional[float] = None,
    q_inf: Optional[float] = None,
    kappa: Optional[float] = None,
    k_steps: Optional[int] = None,
    logprobs: Optional[Sequence[float]] = None,
    stop_threshold: float = 0.90,
) -> Dict[str, Any]:
    """Cost-aware Lagrangian router (Eq. 3), Prop. 2 contraction bound, Remark 5 monotonicity & LLR confidence."""
    out: Dict[str, Any] = {}

    if candidates:
        if c_baseline <= 0 or lam < 0:
            raise ValueError("Invalid Lagrangian router parameters.")
        scores: Dict[str, float] = {}
        best_name = ""
        best_score = -1e18
        for name, q_bar, c_bar in candidates:
            val = float(q_bar) - lam * (float(c_bar) / c_baseline)
            scores[name] = round(val, 6)
            if val > best_score:
                best_score = val
                best_name = name
        out["selected_strategy"] = best_name
        out["lagrangian_scores"] = scores

    if None not in (q0, q_inf, kappa, k_steps):
        err_bound = (float(kappa) ** int(k_steps)) * abs(float(q0) - float(q_inf))
        out["contraction_err_bound"] = round(err_bound, 6)
        out["q_k_lower_bound"] = round(float(q_inf) - err_bound, 6)

    if q_history:
        best_q = max(q_history)
        best_idx = max(range(len(q_history)), key=lambda i: q_history[i])
        out["best_of_sequence_q"] = round(best_q, 6)
        out["best_of_sequence_idx"] = best_idx
        out["stop_refinement"] = best_q >= stop_threshold
        out["regressed_at_last_step"] = q_history[-1] < best_q

    if logprobs:
        mean_logp = sum(logprobs) / len(logprobs)
        out["mean_logp"] = round(mean_logp, 6)
        out["intrinsic_confidence"] = round(math.exp(mean_logp), 6)

    return out


def run_wave166_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Unified dispatcher for Wave 166 (v10.153) deterministic guards."""
    results: Dict[str, Any] = {}
    if "shallow_foundation" in payload:
        results["shallow_foundation"] = verify_shallow_foundation_bearing(**payload["shallow_foundation"])
    if "consolidation_pile" in payload:
        results["consolidation_pile"] = verify_consolidation_and_pile(**payload["consolidation_pile"])
    if "room_acoustics" in payload:
        results["room_acoustics"] = verify_room_acoustics_and_hvac_spl(**payload["room_acoustics"])
    if "composite_tl" in payload:
        results["composite_tl"] = verify_composite_tl_and_nr(**payload["composite_tl"])
    if "csi_combiner" in payload:
        results["csi_combiner"] = gate_csi_noise_combiner(**payload["csi_combiner"])
    if "lagrangian_router" in payload:
        results["lagrangian_router"] = route_lagrangian_and_refinement_guard(**payload["lagrangian_router"])
    return results


def _run_selftests() -> None:
    # 1. Shallow Foundation BM1 (Meyerhof, GWT Case 2 at base) PASS
    r1 = verify_shallow_foundation_bearing(
        b_m=2.0, l_m=2.0, df_m=1.5, phi_deg=30.0, c_kpa=0.0,
        gamma_kn_m3=18.0, gamma_sat_kn_m3=19.5, dw_m=1.5, method="meyerhof",
        q_applied_kpa=350.0, fs_target=3.0, claimed_qu_kpa=952.7910, claimed_qa_kpa=335.5970,
    )
    assert r1["pass"] and r1["gwt_case"] == 2
    assert abs(r1["q_u_kpa"] - 952.7910) < 1e-2
    assert abs(r1["fs_gross"] - 2.7223) < 1e-3 and abs(r1["fs_net"] - 2.8662) < 1e-3

    # 2. Shallow Foundation Traps: forgot GWT buoyancy (+20.07%) & confused gross/net allowable (-5.36%)
    r2 = verify_shallow_foundation_bearing(
        b_m=2.0, l_m=2.0, df_m=1.5, phi_deg=30.0, c_kpa=0.0,
        gamma_kn_m3=18.0, gamma_sat_kn_m3=19.5, dw_m=1.5, method="meyerhof",
        fs_target=3.0, claimed_qu_kpa=1144.0407, claimed_qa_kpa=317.5970,
    )
    assert not r2["pass"]
    assert "FORGOT_GWT_BUOYANCY_GAMMA_PRIME" in r2["traps"]
    assert "CONFUSED_GROSS_VS_NET_ALLOWABLE" in r2["traps"]

    # 3. 1D Terzaghi Consolidation BM2A (OC Case 2) + Layered Pile BM2B PASS
    r3 = verify_consolidation_and_pile(
        h0_m=4.0, e0=0.85, c_c=0.32, c_r=0.04, sigma0_kpa=75.0, sigmap_kpa=110.0,
        delta_sigma_kpa=60.0, claimed_sc_mm=75.9230,
        pile_diameter_m=0.50,
        pile_layers=[
            {"type": "sand_beta", "length_m": 6.0, "beta": 0.35, "sigma_v_mid_kpa": 27.57},
            {"type": "clay_alpha", "length_m": 12.0, "alpha": 0.55, "cu_kpa": 80.0},
        ],
        base_cu_kpa=80.0, pile_fs=2.5, claimed_qu_kn=1061.6965,
    )
    assert r3["pass"] and r3["consolidation_regime"] == "OC_CASE_2"
    assert abs(r3["sc_mm"] - 75.9230) < 1e-3 and abs(r3["pile_qu_kn"] - 1061.6965) < 1e-2

    # 4. Consolidation Trap: used C_c instead of C_r in OC clay (+132.63%)
    r4 = verify_consolidation_and_pile(
        h0_m=4.0, e0=0.85, c_c=0.32, c_r=0.04, sigma0_kpa=75.0, sigmap_kpa=110.0,
        delta_sigma_kpa=60.0, claimed_sc_mm=176.6210,
    )
    assert not r4["pass"] and "USED_CC_INSTEAD_OF_CR_IN_OC_CLAY" in r4["traps"]

    # 5. Room Acoustics BM1 (Conference Room Eyring + 3 HVAC Sources) PASS
    surfaces_bm1 = [(80.0, 0.25), (80.0, 0.80), (12.0, 0.05), (8.0, 0.85), (95.2, 0.06)]
    sources_bm1 = [
        {"lw_db": 62.0, "q": 2.0, "r_m": 3.0},
        {"lw_db": 59.0, "q": 2.0, "r_m": 5.0},
        {"lp_db": 42.0},
    ]
    r5 = verify_room_acoustics_and_hvac_spl(
        volume_m3=256.0, surfaces=surfaces_bm1, sources=sources_bm1,
        claimed_rt60_s=0.3441, claimed_lp_total_db=50.5057,
    )
    assert r5["pass"] and abs(r5["room_constant_r_m2"] - 150.0675) < 1e-2
    assert abs(r5["lp_total_db"] - 50.5057) < 1e-3

    # 6. Room Acoustics Traps: Sabine at alpha_bar=0.3529 (+23.33%) & linear dB addition
    r6 = verify_room_acoustics_and_hvac_spl(
        volume_m3=256.0, surfaces=surfaces_bm1, sources=sources_bm1,
        claimed_rt60_s=0.4244, claimed_lp_total_db=134.6557,
    )
    assert not r6["pass"]
    assert "USED_SABINE_AT_HIGH_ALPHA_INSTEAD_OF_EYRING" in r6["traps"]
    assert "LINEAR_DB_ADDITION" in r6["traps"]

    # 7. Composite Partition TL BM2 (Brick + Glass + Door) & NR PASS
    elems_bm2 = [(26.0, 55.0), (4.0, 29.0), (2.0, 32.0)]
    r7 = verify_composite_tl_and_nr(
        elements=elems_bm2, a_receiving_m2=97.1120,
        claimed_tl_comp_db=37.0034, claimed_nr_db=41.8246,
    )
    assert r7["pass"] and abs(r7["tl_comp_db"] - 37.0034) < 1e-3

    # 8. Composite TL Traps: arithmetic TL average (+13.31 dB) & NR sign flip (+6.02 dB)
    r8 = verify_composite_tl_and_nr(
        elements=elems_bm2, a_receiving_m2=16.0,
        claimed_tl_comp_db=50.3125, claimed_nr_db=40.0137,
    )
    assert not r8["pass"]
    assert "ARITHMETIC_TL_AVERAGE_INSTEAD_OF_LOG_TAU" in r8["traps"]
    assert "NR_SIGN_FLIP_ON_LOG_S_OVER_A" in r8["traps"]

    # 9. Comm-Theory TC1: CSI-Noise Crossover (d=3) MRC vs EGC
    r9a = gate_csi_noise_combiner([0.90, 0.50, 0.40], sigma_w_sq=0.05)
    r9b = gate_csi_noise_combiner([0.90, 0.50, 0.40], sigma_w_sq=0.25)
    assert r9a["decision"] == "MRC" and r9b["decision"] == "EGC"
    assert abs(r9a["sigma_w_star_sq"] - 0.084554) < 1e-5
    assert abs(r9a["e_gamma_hat_mrc"] - 1.130949) < 1e-5

    # 10. Comm-Theory TC2: High-spread CSI-Noise Crossover (d=4)
    r10a = gate_csi_noise_combiner([0.95, 0.85, 0.30, 0.20], sigma_w_sq=0.15)
    r10b = gate_csi_noise_combiner([0.95, 0.85, 0.30, 0.20], sigma_w_sq=0.30)
    assert r10a["decision"] == "MRC" and r10b["decision"] == "EGC"
    assert abs(r10a["sigma_w_star_sq"] - 0.214721) < 1e-5

    # 11. Comm-Theory TC3: Contraction Bound, Monotonicity Guard & Intrinsic LLR Confidence
    r11 = route_lagrangian_and_refinement_guard(
        q0=0.50, q_inf=0.92, kappa=0.60, k_steps=4,
        q_history=[0.91, 0.88], logprobs=[-0.10, -0.25, -0.05, -0.40, -0.20],
    )
    assert abs(r11["contraction_err_bound"] - 0.054432) < 1e-6
    assert abs(r11["intrinsic_confidence"] - 0.818731) < 1e-5
    assert r11["stop_refinement"] is True and r11["regressed_at_last_step"] is True
    assert r11["best_of_sequence_idx"] == 0

    # 12. Comm-Theory TC4: Lagrangian Router Pareto Sweep + Unified Dispatcher
    cands = [("single_shot", 0.58, 1.0), ("egc_3", 0.72, 3.2), ("mrc_5", 0.80, 6.0), ("turbo_ir", 0.85, 8.5)]
    assert route_lagrangian_and_refinement_guard(candidates=cands, lam=0.015)["selected_strategy"] == "turbo_ir"
    assert route_lagrangian_and_refinement_guard(candidates=cands, lam=0.025)["selected_strategy"] == "mrc_5"
    assert route_lagrangian_and_refinement_guard(candidates=cands, lam=0.050)["selected_strategy"] == "egc_3"
    r12 = run_wave166_guards({"lagrangian_router": {"candidates": cands, "lam": 0.100}})
    assert r12["lagrangian_router"]["selected_strategy"] == "single_shot"

    print("WAVE166_SELFTESTS_PASS: 12/12")


if __name__ == "__main__":
    _run_selftests()
