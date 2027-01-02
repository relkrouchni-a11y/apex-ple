"""
APEX-HERMES v10.96 (Wave 109) — Deterministic ACI 318-19 Ch. 25, NEC 2023 Art. 250 & aGRAPA Guards.

Non-Kaggle primary sources integrated:
  1. ACI 318-19 Chapter 25 Rebar Development & Lap Splice Lengths:
     - Eq. 25.4.2.4a straight bar tension development length l_d with confinement cap <= 2.5,
       psi_t*psi_e <= 1.7, sqrt(f'_c) <= 100 psi, NEW ACI 318-19 grade factor psi_g (1.0/1.15/1.3),
       12 in. floor, and Table 25.5.2.1 Class A (1.0*l_d) vs Class B (1.3*l_d) lap splices.
     - Eq. 25.4.3.1a standard hooked bar development length l_dh = [f_y*psi_e*psi_r*psi_o*psi_c /
       (55*lambda*sqrt(f'_c))] * d_b^1.5 >= max(8*d_b, 6 in.) (catching legacy ACI 318-14 linear d_b trap).
  2. NFPA 70 / NEC 2023 Article 250.66 & 250.122 Grounding & Bonding:
     - Table 250.122 EGC sizing, Chapter 9 Table 8 exact circular mil (cmil) areas, §250.122(B)
       proportional EGC upsizing for voltage drop (exempting §310.15(B)/(C) derating), §250.122(A) cap,
       and §250.122(F)(1)(b) full-size EGC in EACH parallel raceway.
     - Table 250.66 GEC sizing from largest ungrounded conductor (or parallel sum) with §250.66(A)/(B) caps.
  3. Anytime-Valid LLM Evaluation with Cost-Aware Adaptive Generation Depth
     (Tatiana Bielakova, ETH Zurich, arXiv:2612.17256v1, Dec 2026):
     - Cluster-level bounded aGRAPA e-process bet clipping (Eqs. 1-3, Prop. 2) ensuring factor >= eps > 0
       and blocking unclustered rollout pseudo-replication.
     - Predictable ANOVA variance decomposition & optimal rollout depth J_general* vs J_EA* with
       closed-form relative efficiency-loss bound (Eqs. 4-6, App. A.2 & C.1).

100% Python stdlib — zero external dependencies.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. ACI 318-19 Eq. 25.4.2.4a — Straight Bar Tension l_d & Lap Splices
# ---------------------------------------------------------------------------

def verify_aci318_19_straight_bar_ld_lap(
    d_b_in: float,
    f_y_psi: float,
    f_c_psi: float,
    cb_plus_ktr_over_db: float,
    bar_size_num: int = 8,
    is_top_bar: bool = False,
    psi_e: float = 1.0,
    lambda_conc: float = 1.0,
    splice_class: str = "B",
    claimed_ld_in: Optional[float] = None,
    claimed_lap_in: Optional[float] = None,
    tol_rel: float = 0.015,
) -> Dict[str, Any]:
    """Verify ACI 318-19 Eq. 25.4.2.4a tension development length and Class A/B lap splice."""
    errors: List[str] = []
    if d_b_in <= 0 or f_y_psi <= 0 or f_c_psi <= 0 or cb_plus_ktr_over_db <= 0 or lambda_conc <= 0:
        return {"pass": False, "errors": ["ACI25_LD_INVALID_INPUTS"]}

    sqrt_fc = min(math.sqrt(f_c_psi), 100.0)  # §25.4.1.4 cap
    conf = min(cb_plus_ktr_over_db, 2.5)      # §25.4.2.4 cap

    psi_t = 1.3 if is_top_bar else 1.0
    psi_te = min(psi_t * psi_e, 1.7)          # Table 25.4.2.5 cap
    psi_s = 0.8 if bar_size_num <= 6 else 1.0

    # ACI 318-19 Table 25.4.2.5 NEW grade factor psi_g
    if f_y_psi <= 60000.0 + 1e-6:
        psi_g = 1.0
    elif f_y_psi <= 80000.0 + 1e-6:
        psi_g = 1.15
    else:
        psi_g = 1.30

    ld_raw = ((3.0 / 40.0) * (f_y_psi / (lambda_conc * sqrt_fc)) * (psi_te * psi_s * psi_g / conf)) * d_b_in
    ld = max(ld_raw, 12.0)

    sc = splice_class.strip().upper()
    lap_mult = 1.0 if sc == "A" else 1.3
    lap_len = max(lap_mult * ld, 12.0)

    if claimed_ld_in is not None and abs(claimed_ld_in - ld) / max(ld, 1e-9) > tol_rel:
        errors.append(
            f"ACI25_LD_MISMATCH: claimed l_d={claimed_ld_in:.3f} in vs exact ACI 318-19 "
            f"l_d={ld:.3f} in (psi_g={psi_g}, psi_t={psi_t}, conf_capped={conf:.2f}; "
            f"rel_err={(claimed_ld_in - ld)/ld:+.2%})"
        )
    if claimed_lap_in is not None and abs(claimed_lap_in - lap_len) / max(lap_len, 1e-9) > tol_rel:
        errors.append(
            f"ACI25_LAP_MISMATCH: claimed Class {sc} lap={claimed_lap_in:.3f} in vs exact "
            f"{lap_len:.3f} in (rel_err={(claimed_lap_in - lap_len)/lap_len:+.2%})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "psi_g": psi_g,
        "psi_te": round(psi_te, 4),
        "conf_capped": round(conf, 4),
        "ld_in": round(ld, 6),
        "lap_in": round(lap_len, 6),
    }


# ---------------------------------------------------------------------------
# 2. ACI 318-19 Eq. 25.4.3.1a — Standard Hooked Bar l_dh (d_b^1.5 Rewrite)
# ---------------------------------------------------------------------------

def verify_aci318_19_hooked_bar_ldh(
    d_b_in: float,
    f_y_psi: float,
    f_c_psi: float,
    psi_e: float = 1.0,
    psi_r: float = 1.0,
    psi_o: float = 1.0,
    lambda_conc: float = 1.0,
    claimed_ldh_in: Optional[float] = None,
    tol_rel: float = 0.015,
) -> Dict[str, Any]:
    """Verify ACI 318-19 Eq. 25.4.3.1a hooked bar development length l_dh (d_b^1.5 scaling)."""
    errors: List[str] = []
    if d_b_in <= 0 or f_y_psi <= 0 or f_c_psi <= 0 or lambda_conc <= 0:
        return {"pass": False, "errors": ["ACI25_LDH_INVALID_INPUTS"]}

    sqrt_fc = min(math.sqrt(f_c_psi), 100.0)
    psi_c = (f_c_psi / 15000.0 + 0.6) if f_c_psi < 6000.0 else 1.0
    ldh_raw = ((f_y_psi * psi_e * psi_r * psi_o * psi_c) / (55.0 * lambda_conc * sqrt_fc)) * (d_b_in ** 1.5)
    ldh = max(ldh_raw, 8.0 * d_b_in, 6.0)

    if claimed_ldh_in is not None and abs(claimed_ldh_in - ldh) / max(ldh, 1e-9) > tol_rel:
        errors.append(
            f"ACI25_LDH_MISMATCH: claimed l_dh={claimed_ldh_in:.3f} in vs exact ACI 318-19 "
            f"Eq. 25.4.3.1a l_dh={ldh:.3f} in (d_b^1.5 scaling, psi_c={psi_c:.4f}, psi_r={psi_r}, "
            f"psi_o={psi_o}; rel_err={(claimed_ldh_in - ldh)/ldh:+.2%})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "psi_c": round(psi_c, 6),
        "ldh_in": round(ldh, 6),
    }


# ---------------------------------------------------------------------------
# 3. NEC 2023 Table 250.122 & §250.122(B)/(F) — Proportional EGC Upsizing
# ---------------------------------------------------------------------------

_NEC_TABLE8_CMIL: List[Tuple[str, int]] = [
    ("14", 4110),
    ("12", 6530),
    ("10", 10380),
    ("8", 16510),
    ("6", 26240),
    ("4", 41740),
    ("3", 52620),
    ("2", 66360),
    ("1", 83690),
    ("1/0", 105600),
    ("2/0", 133100),
    ("3/0", 167800),
    ("4/0", 211600),
    ("250", 250000),
    ("300", 300000),
    ("350", 350000),
    ("400", 400000),
    ("500", 500000),
]
_CMIL_BY_SIZE: Dict[str, int] = dict(_NEC_TABLE8_CMIL)

_NEC_250_122_CU: List[Tuple[int, str]] = [
    (15, "14"), (20, "12"), (60, "10"), (100, "8"), (200, "6"),
    (300, "4"), (400, "3"), (500, "2"), (600, "1"), (800, "1/0"),
    (1000, "2/0"), (1200, "3/0"), (1600, "4/0"), (2000, "250"),
    (2500, "350"), (3000, "400"), (4000, "500"),
]


def _norm_wire_size(s: str) -> str:
    return s.strip().upper().replace("#", "").replace("AWG", "").replace("KCMIL", "").strip()


def _lookup_250_122_cu(ocpd_a: float) -> str:
    for limit, size in _NEC_250_122_CU:
        if ocpd_a <= limit + 1e-9:
            return size
    return "500"


def _next_std_size(req_cmil: float) -> Tuple[str, int]:
    for sz, cmil in _NEC_TABLE8_CMIL:
        if cmil >= req_cmil - 1e-6:
            return sz, cmil
    return _NEC_TABLE8_CMIL[-1]


def verify_nec2023_egc_proportional_upsizing(
    ocpd_amps: float,
    phase_min_size: str,
    phase_actual_size: str,
    upsize_reason: str = "voltage_drop",
    num_parallel_raceways: int = 1,
    claimed_egc_per_raceway: Optional[str] = None,
    claimed_req_cmil: Optional[float] = None,
    tol_rel: float = 0.015,
) -> Dict[str, Any]:
    """Verify NEC 2023 Table 250.122, §250.122(B) proportional upsizing & §250.122(F) parallel runs."""
    errors: List[str] = []
    p_min = _norm_wire_size(phase_min_size)
    p_act = _norm_wire_size(phase_actual_size)
    if ocpd_amps <= 0 or num_parallel_raceways < 1 or p_min not in _CMIL_BY_SIZE or p_act not in _CMIL_BY_SIZE:
        return {"pass": False, "errors": ["NEC250_122_INVALID_INPUTS"]}

    base_egc_sz = _lookup_250_122_cu(ocpd_amps)
    base_egc_cmil = _CMIL_BY_SIZE[base_egc_sz]
    cmil_min = _CMIL_BY_SIZE[p_min]
    cmil_act = _CMIL_BY_SIZE[p_act]

    reason_key = upsize_reason.strip().lower()
    exempt_310_15 = reason_key in ("ambient_temp", "conduit_fill", "310.15b", "310.15c")

    if cmil_act > cmil_min and not exempt_310_15:
        req_cmil = base_egc_cmil * (cmil_act / cmil_min)
        req_cmil = min(req_cmil, float(cmil_act))  # §250.122(A) cap
    else:
        req_cmil = float(base_egc_cmil)

    # §250.122(F)(1)(b): full-size EGC required in EACH parallel raceway (never divide by num_parallel_raceways)
    egc_sz, egc_cmil = _next_std_size(req_cmil)

    if (
        claimed_req_cmil is not None
        and abs(claimed_req_cmil - req_cmil) / max(req_cmil, 1e-9) > tol_rel
    ):
        errors.append(
            f"NEC250_122B_CMIL_MISMATCH: claimed req={claimed_req_cmil:.2f} cmil vs exact "
            f"§250.122(B) req={req_cmil:.2f} cmil (base #{base_egc_sz}={base_egc_cmil} * {cmil_act}/{cmil_min})"
        )
    if claimed_egc_per_raceway is not None:
        c_norm = _norm_wire_size(claimed_egc_per_raceway)
        if c_norm != egc_sz:
            c_cmil = _CMIL_BY_SIZE.get(c_norm, 0)
            errors.append(
                f"NEC250_122_EGC_SIZE_MISMATCH: claimed #{c_norm} Cu ({c_cmil} cmil) per raceway vs "
                f"exact NEC 2023 #{egc_sz} Cu ({egc_cmil} cmil) per raceway across {num_parallel_raceways} raceway(s)"
            )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "base_egc_cu": base_egc_sz,
        "req_cmil_per_raceway": round(req_cmil, 2),
        "egc_cu_per_raceway": egc_sz,
        "egc_cmil_per_raceway": egc_cmil,
        "num_parallel_raceways": num_parallel_raceways,
    }


# ---------------------------------------------------------------------------
# 4. NEC 2023 Table 250.66 — Grounding Electrode Conductor (GEC) & Caps
# ---------------------------------------------------------------------------

_NEC_250_66_CU: List[Tuple[int, str]] = [
    (66360, "8"),       # 2 AWG or smaller
    (105600, "6"),      # 1 or 1/0
    (167800, "4"),      # 2/0 or 3/0
    (350000, "2"),      # Over 3/0 through 350 kcmil
    (600000, "1/0"),    # Over 350 through 600 kcmil
    (1100000, "2/0"),   # Over 600 through 1100 kcmil
]


def verify_nec2023_gec_sizing(
    phase_size_per_set: str,
    parallel_sets: int = 1,
    electrode_type: str = "general",
    claimed_gec_cu: Optional[str] = None,
) -> Dict[str, Any]:
    """Verify NEC 2023 Table 250.66 GEC sizing with parallel-sum Note 1 & §250.66(A)/(B) caps."""
    errors: List[str] = []
    p_sz = _norm_wire_size(phase_size_per_set)
    if parallel_sets < 1 or p_sz not in _CMIL_BY_SIZE:
        return {"pass": False, "errors": ["NEC250_66_INVALID_INPUTS"]}

    total_phase_cmil = _CMIL_BY_SIZE[p_sz] * parallel_sets
    table_gec = "3/0"
    for max_cmil, gec_sz in _NEC_250_66_CU:
        if total_phase_cmil <= max_cmil:
            table_gec = gec_sz
            break

    el_key = electrode_type.strip().lower()
    if el_key in ("sole_rod", "rod", "pipe", "plate", "250.66a"):
        cap_sz = "6"
    elif el_key in ("sole_ufer", "ufer", "concrete_encased", "250.66b"):
        cap_sz = "4"
    else:
        cap_sz = None

    if cap_sz is not None and _CMIL_BY_SIZE[table_gec] > _CMIL_BY_SIZE[cap_sz]:
        req_gec = cap_sz
    else:
        req_gec = table_gec

    if claimed_gec_cu is not None and _norm_wire_size(claimed_gec_cu) != req_gec:
        errors.append(
            f"NEC250_66_GEC_MISMATCH: claimed #{_norm_wire_size(claimed_gec_cu)} Cu vs exact "
            f"Table 250.66 #{req_gec} Cu (total phase={total_phase_cmil} cmil, electrode={el_key})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "total_phase_cmil": total_phase_cmil,
        "table_gec_cu": table_gec,
        "required_gec_cu": req_gec,
    }


# ---------------------------------------------------------------------------
# 5. aGRAPA E-Process (arXiv:2612.17256v1) — Positivity Clipping & Clustering
# ---------------------------------------------------------------------------

def verify_agrapa_eprocess_positivity_guard(
    delta_hat_plus: float,
    tau2_hat: float,
    sigma2_hat: float,
    J_g: int,
    gamma_g: float,
    Y_g: float,
    delta_0: float = 0.0,
    eps: float = 0.001,
    updates_per_task: int = 1,
    claimed_lambda_g: Optional[float] = None,
    claimed_factor: Optional[float] = None,
    tol_abs: float = 1e-3,
) -> Dict[str, Any]:
    """Verify Bielakova (arXiv:2612.17256v1) cluster-level aGRAPA bet clipping & positivity."""
    errors: List[str] = []
    if J_g < 1 or tau2_hat < 0 or sigma2_hat < 0 or gamma_g <= 0 or not (0.0 < eps < 1.0):
        return {"pass": False, "errors": ["AGRAPA_INVALID_INPUTS"]}
    if not (-1.0 <= Y_g <= 1.0) or not (-1.0 < delta_0 < 1.0):
        return {"pass": False, "errors": ["AGRAPA_OUT_OF_BOUNDS_Y_OR_DELTA0"]}

    if updates_per_task != 1:
        errors.append(
            f"AGRAPA_UNCLUSTERED_PSEUDOREPLICATION: updates_per_task={updates_per_task} != 1 "
            f"violates Prop. 2 cluster-level supermartingale (inflates null false-reject rate)"
        )

    lam_max = (1.0 - eps) / (1.0 + delta_0)
    lam_raw = max(delta_hat_plus, 0.0) / (tau2_hat + sigma2_hat / J_g + (max(delta_hat_plus, 0.0) ** 2) + gamma_g)
    lam_clip = max(0.0, min(lam_raw, lam_max))
    factor = 1.0 + lam_clip * (Y_g - delta_0)

    if claimed_lambda_g is not None:
        if claimed_lambda_g > lam_max + 1e-9:
            errors.append(
                f"AGRAPA_UNCLIPPED_BET_VIOLATION: claimed lambda_g={claimed_lambda_g:.6f} > "
                f"lam_max=(1-eps)/(1+delta_0)={lam_max:.6f} (breaks positivity invariant on Y_g=-1)"
            )
        elif abs(claimed_lambda_g - lam_clip) > tol_abs:
            errors.append(
                f"AGRAPA_LAMBDA_MISMATCH: claimed lambda_g={claimed_lambda_g:.6f} vs exact {lam_clip:.6f}"
            )
    if claimed_factor is not None:
        if claimed_factor <= 0.0:
            errors.append(
                f"AGRAPA_NONPOSITIVE_FACTOR: claimed factor={claimed_factor:.6f} <= 0 invalidates e-process "
                f"(exact clipped factor={factor:.6f} >= eps={eps})"
            )
        elif abs(claimed_factor - factor) > tol_abs:
            errors.append(
                f"AGRAPA_FACTOR_MISMATCH: claimed factor={claimed_factor:.6f} vs exact {factor:.6f}"
            )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "lam_raw": round(lam_raw, 6),
        "lam_max": round(lam_max, 6),
        "lam_clip": round(lam_clip, 6),
        "factor": round(factor, 6),
        "positivity_ok": factor >= eps - 1e-12,
    }


# ---------------------------------------------------------------------------
# 6. Cost-Aware Adaptive Depth (arXiv:2612.17256v1) — J_general* vs J_EA*
# ---------------------------------------------------------------------------

def verify_cost_aware_rollout_depth_allocation(
    task_rollouts: Sequence[Sequence[float]],
    c0_over_c1: float,
    delta_0: float = 0.0,
    claimed_J_general: Optional[float] = None,
    claimed_J_ea: Optional[float] = None,
    claimed_loss_bound_pct: Optional[float] = None,
    tol_rel: float = 0.02,
) -> Dict[str, Any]:
    """Verify Bielakova (arXiv:2612.17256v1) ANOVA variance components, J_general*, J_EA* & loss bound."""
    errors: List[str] = []
    n = len(task_rollouts)
    if n < 2 or c0_over_c1 <= 0:
        return {"pass": False, "errors": ["DEPTH_ALLOC_INVALID_INPUTS"]}

    Y_means: List[float] = []
    ss_within = 0.0
    df_within = 0
    inv_J_sum = 0.0
    for r in task_rollouts:
        J_h = len(r)
        if J_h < 2:
            return {"pass": False, "errors": ["DEPTH_ALLOC_NEED_GE2_ROLLOUTS_PER_TASK"]}
        m = sum(r) / J_h
        Y_means.append(m)
        ss_within += sum((x - m) ** 2 for x in r)
        df_within += (J_h - 1)
        inv_J_sum += 1.0 / J_h

    y_bar = sum(Y_means) / n
    sigma2 = max(1e-10, ss_within / df_within)
    var_Y = sum((y - y_bar) ** 2 for y in Y_means) / (n - 1)
    tau2 = max(1e-10, var_Y - sigma2 * (inv_J_sum / n))

    delta_hat = y_bar - delta_0
    J_gen = math.sqrt(c0_over_c1 * (sigma2 / tau2))
    J_ea = math.sqrt(c0_over_c1 * (sigma2 / (tau2 + delta_hat ** 2)))

    s_ratio = abs(delta_hat) / math.sqrt(tau2)
    rt = math.sqrt(1.0 + s_ratio ** 2)
    loss_bound_pct = 100.0 * (((rt - 1.0) / (rt + 1.0)) ** 2)

    if claimed_J_general is not None and abs(claimed_J_general - J_gen) / max(J_gen, 1e-9) > tol_rel:
        errors.append(
            f"DEPTH_ALLOC_JGEN_MISMATCH: claimed J_gen={claimed_J_general:.4f} vs exact "
            f"Eq. 5 J_gen*={J_gen:.4f} (sigma2={sigma2:.6f}, tau2={tau2:.6f})"
        )
    if claimed_J_ea is not None and abs(claimed_J_ea - J_ea) / max(J_ea, 1e-9) > tol_rel:
        errors.append(
            f"DEPTH_ALLOC_JEA_MISMATCH: claimed J_ea={claimed_J_ea:.4f} vs exact "
            f"Eq. 5 J_EA*={J_ea:.4f} (delta/tau={s_ratio:.4f})"
        )
    if (
        claimed_loss_bound_pct is not None
        and abs(claimed_loss_bound_pct - loss_bound_pct) > max(0.5, tol_rel * loss_bound_pct)
    ):
        errors.append(
            f"DEPTH_ALLOC_LOSS_BOUND_MISMATCH: claimed loss_bound={claimed_loss_bound_pct:.4f}% vs exact "
            f"Eq. 6 bound={loss_bound_pct:.4f}%"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "sigma2_hat": round(sigma2, 6),
        "tau2_hat": round(tau2, 6),
        "y_bar": round(y_bar, 6),
        "J_general_star": round(J_gen, 4),
        "J_ea_star": round(J_ea, 4),
        "loss_bound_pct": round(loss_bound_pct, 4),
    }


# ---------------------------------------------------------------------------
# 7. Repair-Prompt Hint Builder (serve.py integration)
# ---------------------------------------------------------------------------

def build_w109_aci25_nec250_agrapa_hint(findings: Any) -> str:
    """Emit concise domain-specific repair guidance when Wave 109 findings trigger."""
    blob = str(findings).lower()
    hints: List[str] = []
    if any(k in blob for k in ("aci25_", "l_d", "l_dh", "psi_g", "lap", "hook", "rebar")):
        hints.append(
            "ACI 318-19 Ch.25: Include psi_g (1.15 Gr80, 1.3 Gr100), cap (c_b+K_tr)/d_b<=2.5 & psi_t*psi_e<=1.7; "
            "use ACI 318-19 hooked bar d_b^1.5 formula with /55 and psi_c, psi_r, psi_o (not legacy 318-14 0.02*d_b)."
        )
    if any(k in blob for k in ("nec250_", "egc", "gec", "250.122", "250.66", "cmil")):
        hints.append(
            "NEC 2023 Art. 250: Upsize EGC proportionally by circular mil ratio (§250.122(B)) for voltage drop "
            "(not gauge step count), install full-size EGC in EACH parallel raceway (§250.122(F)), and size GEC from Table 250.66."
        )
    if any(k in blob for k in ("agrapa_", "depth_alloc", "eprocess", "j_ea", "rollout")):
        hints.append(
            "aGRAPA/Depth (arXiv:2612.17256v1): Enforce 1 clustered update/task and clip lambda_g<=(1-eps)/(1+delta_0); "
            "size rollouts with J_EA*=sqrt((c0/c1)*sigma2/(tau2+delta^2)) when delta/tau is large."
        )
    return " | ".join(hints) if hints else "OK"


# ---------------------------------------------------------------------------
# 8. Deterministic 12/12 Selftest Suite (6 PASS + 6 Sabotage Traps)
# ---------------------------------------------------------------------------

def run_wave109_selftest() -> Dict[str, Any]:
    """Run 12 deterministic unit tests (6 valid PASS + 6 sabotage FAIL catches)."""
    checks: Dict[str, bool] = {}

    # 1. ACI 318-19 Straight Bar PASS (#8 Grade 80 top bar, f'c=4000, conf=2.0 -> l_d=70.914 in, Class B=92.188 in)
    r1 = verify_aci318_19_straight_bar_ld_lap(
        d_b_in=1.0, f_y_psi=80000.0, f_c_psi=4000.0, cb_plus_ktr_over_db=2.0,
        bar_size_num=8, is_top_bar=True, psi_e=1.0, lambda_conc=1.0, splice_class="B",
        claimed_ld_in=70.9141, claimed_lap_in=92.1883,
    )
    checks["T01_aci25_straight_ld_pass"] = r1["pass"]

    # 2. ACI 318-19 Straight Bar SABOTAGE (leaving confinement uncapped at 3.5 -> 40.52 in vs 56.73 in, -28.57%)
    r2 = verify_aci318_19_straight_bar_ld_lap(
        d_b_in=1.0, f_y_psi=80000.0, f_c_psi=4000.0, cb_plus_ktr_over_db=3.5,
        bar_size_num=8, is_top_bar=True, psi_e=1.0, lambda_conc=1.0, splice_class="B",
        claimed_ld_in=40.5223, claimed_lap_in=52.6790,
    )
    checks["T02_aci25_conf_cap_sabotage_caught"] = (
        (not r2["pass"])
        and any("ACI25_LD_MISMATCH" in e for e in r2["errors"])
        and any("ACI25_LAP_MISMATCH" in e for e in r2["errors"])
    )

    # 3. ACI 318-19 Hooked Bar PASS (#8 Grade 60, f'c=4000, unconfined & edge psi_r=1.6, psi_o=1.25 -> l_dh=29.898 in)
    r3 = verify_aci318_19_hooked_bar_ldh(
        d_b_in=1.0, f_y_psi=60000.0, f_c_psi=4000.0, psi_e=1.0, psi_r=1.6, psi_o=1.25,
        claimed_ldh_in=29.8979,
    )
    checks["T03_aci25_hook_ldh_pass"] = r3["pass"]

    # 4. ACI 318-19 Hooked Bar SABOTAGE (legacy ACI 318-14 linear d_b 0.02 formula -> 18.974 in vs 29.898 in, -36.54%)
    r4 = verify_aci318_19_hooked_bar_ldh(
        d_b_in=1.0, f_y_psi=60000.0, f_c_psi=4000.0, psi_e=1.0, psi_r=1.6, psi_o=1.25,
        claimed_ldh_in=18.9737,
    )
    checks["T04_aci25_legacy_hook_sabotage_caught"] = (not r4["pass"]) and any("ACI25_LDH_MISMATCH" in e for e in r4["errors"])

    # 5. NEC 2023 §250.122(B) EGC Upsizing PASS (200A, 3/0->300 kcmil VD -> 46,912.99 cmil -> #3 Cu)
    r5 = verify_nec2023_egc_proportional_upsizing(
        ocpd_amps=200.0, phase_min_size="3/0", phase_actual_size="300",
        upsize_reason="voltage_drop", num_parallel_raceways=1,
        claimed_egc_per_raceway="3", claimed_req_cmil=46912.99,
    )
    checks["T05_nec250_122b_egc_pass"] = r5["pass"]

    # 6. NEC 2023 §250.122(B)/(F) SABOTAGE (forgetting proportional upsize -> #6 Cu or dividing 800A across 3 conduits -> #4 Cu)
    r6 = verify_nec2023_egc_proportional_upsizing(
        ocpd_amps=800.0, phase_min_size="350", phase_actual_size="350",
        upsize_reason="none", num_parallel_raceways=3,
        claimed_egc_per_raceway="4", claimed_req_cmil=35200.0,
    )
    checks["T06_nec250_122f_parallel_sabotage_caught"] = (
        (not r6["pass"])
        and any("NEC250_122B_CMIL_MISMATCH" in e for e in r6["errors"])
        and any("NEC250_122_EGC_SIZE_MISMATCH" in e for e in r6["errors"])
    )

    # 7. NEC 2023 Table 250.66 GEC PASS (3 parallel sets of 350 kcmil = 1050 kcmil -> #2/0 Cu general; #6 Cu sole rod)
    r7 = verify_nec2023_gec_sizing(
        phase_size_per_set="350", parallel_sets=3, electrode_type="general",
        claimed_gec_cu="2/0",
    )
    checks["T07_nec250_66_gec_pass"] = r7["pass"]

    # 8. NEC 2023 Table 250.66 GEC SABOTAGE (confusing Table 250.122 1/0 EGC with Table 250.66 2/0 GEC)
    r8 = verify_nec2023_gec_sizing(
        phase_size_per_set="350", parallel_sets=3, electrode_type="general",
        claimed_gec_cu="1/0",
    )
    checks["T08_nec250_66_table_swap_sabotage_caught"] = (not r8["pass"]) and any("NEC250_66_GEC_MISMATCH" in e for e in r8["errors"])

    # 9. aGRAPA E-Process Positivity PASS (clipped lambda=0.999 -> factor=0.001 >= eps on worst-case Y_g=-1.0)
    r9 = verify_agrapa_eprocess_positivity_guard(
        delta_hat_plus=0.50, tau2_hat=0.01, sigma2_hat=0.05, J_g=10, gamma_g=0.01,
        Y_g=-1.0, delta_0=0.0, eps=0.001, updates_per_task=1,
        claimed_lambda_g=0.999, claimed_factor=0.001,
    )
    checks["T09_agrapa_positivity_pass"] = r9["pass"]

    # 10. aGRAPA E-Process SABOTAGE (unclipped lambda=1.818 -> negative factor -0.818 + unclustered updates=10)
    r10 = verify_agrapa_eprocess_positivity_guard(
        delta_hat_plus=0.50, tau2_hat=0.01, sigma2_hat=0.05, J_g=10, gamma_g=0.01,
        Y_g=-1.0, delta_0=0.0, eps=0.001, updates_per_task=10,
        claimed_lambda_g=1.818182, claimed_factor=-0.818182,
    )
    checks["T10_agrapa_unclipped_unclustered_sabotage_caught"] = (
        (not r10["pass"])
        and any("AGRAPA_UNCLUSTERED_PSEUDOREPLICATION" in e for e in r10["errors"])
        and any("AGRAPA_UNCLIPPED_BET_VIOLATION" in e for e in r10["errors"])
        and any("AGRAPA_NONPOSITIVE_FACTOR" in e for e in r10["errors"])
    )

    # 11. Cost-Aware Depth Allocation PASS (4-task ANOVA -> J_gen*=10.9545, J_EA*=3.0382, loss_bound=32.0063%)
    rollouts4 = [[1, 1, 0, 1], [0, 0, 1, 0], [1, 0, 0, 0], [1, 1, 1, 0]]
    r11 = verify_cost_aware_rollout_depth_allocation(
        task_rollouts=rollouts4, c0_over_c1=10.0, delta_0=0.0,
        claimed_J_general=10.9545, claimed_J_ea=3.0382, claimed_loss_bound_pct=32.0063,
    )
    checks["T11_cost_aware_depth_pass"] = r11["pass"]

    # 12. Cost-Aware Depth Allocation SABOTAGE (over-depth J=40 & claiming 0% loss bound when signal/noise is large)
    r12 = verify_cost_aware_rollout_depth_allocation(
        task_rollouts=rollouts4, c0_over_c1=10.0, delta_0=0.0,
        claimed_J_general=40.0, claimed_J_ea=10.9545, claimed_loss_bound_pct=0.1,
    )
    checks["T12_cost_aware_overdepth_sabotage_caught"] = (
        (not r12["pass"])
        and any("DEPTH_ALLOC_JGEN_MISMATCH" in e for e in r12["errors"])
        and any("DEPTH_ALLOC_JEA_MISMATCH" in e for e in r12["errors"])
        and any("DEPTH_ALLOC_LOSS_BOUND_MISMATCH" in e for e in r12["errors"])
    )

    passed = sum(1 for v in checks.values() if v)
    return {
        "wave": "Wave109_v10.96",
        "pass": passed == len(checks),
        "passed": passed,
        "total": len(checks),
        "checks": checks,
    }


if __name__ == "__main__":
    import json
    res = run_wave109_selftest()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["pass"] else 1)
