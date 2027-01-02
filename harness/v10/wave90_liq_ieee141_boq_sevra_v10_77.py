"""APEX-HERMES v10.77 (Wave 90):
1. Boulanger & Idriss (2014, UCD/CGM-14/01) SPT Liquefaction Triggering
   (CSR, r_d in radians, fines-adjusted (N1)60cs, CRR_7.5, 2014 MSF, K_sigma, FS_liq).
2. IEEE 141 / IEEE 3002.2 Three-Phase Voltage Drop (R*cos(theta) + X*sin(theta), NEC 3%/5%)
   & NEMA MG 1-14.36 Voltage Unbalance Motor Derating.
3. Exact-Decimal Cross-Artifact BOQ <-> BIM/CAD Reconciliation
   (qty*rate, subtotals, control total, GUID dedup, revision-skew, unit dimension check).
4. SeVRA (arXiv:2606.19808v1) Budget-Aware Selective Verification Gate +
   Dispersion-Scaled Candidate Allocation (arXiv:2602.03975v1 Eq. 14).

Zero external dependencies (pure Python stdlib). Deterministic, audit-grade physics guards.
"""

from __future__ import annotations

import math
import statistics
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


# ---------------------------------------------------------------------------
# 1-2. Boulanger & Idriss (2014) UCD/CGM-14/01 SPT Liquefaction Triggering
# ---------------------------------------------------------------------------

def boulanger_idriss_2014_rd(z_m: float, M_w: float) -> float:
    """Eq. 2.14: depth stress reduction coefficient r_d(z, M) with sin() in RADIANS."""
    alpha = -1.012 - 1.126 * math.sin((z_m / 11.73) + 5.133)
    beta = 0.106 + 0.118 * math.sin((z_m / 11.28) + 5.142)
    return math.exp(alpha + beta * M_w)


def boulanger_idriss_2014_solve(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Compute exact Boulanger & Idriss (2014) SPT liquefaction triggering parameters."""
    z_m = float(spec["z_m"])
    gwt_m = float(spec["gwt_m"])
    gamma_t = float(spec["gamma_t_kN_m3"])
    gamma_sat = float(spec["gamma_sat_kN_m3"])
    gamma_w = float(spec.get("gamma_w_kN_m3", 9.81))
    Pa = float(spec.get("Pa_kPa", 101.325))
    amax_g = float(spec["amax_g"])
    M_w = float(spec["M_w"])
    N1_60 = float(spec["N1_60"])
    FC_pct = float(spec.get("FC_pct", 0.0))

    z_above = min(z_m, gwt_m)
    z_below = max(0.0, z_m - gwt_m)
    sigma_v0 = gamma_t * z_above + gamma_sat * z_below
    u0 = gamma_w * z_below
    sigma_vp0 = max(sigma_v0 - u0, 1e-6)

    rd = boulanger_idriss_2014_rd(z_m, M_w)
    csr = 0.65 * (sigma_v0 / sigma_vp0) * amax_g * rd

    fc_eff = FC_pct + 0.01
    d_n1_60 = math.exp(1.63 + (9.7 / fc_eff) - ((15.7 / fc_eff) ** 2))
    n1_60cs = min(46.0, N1_60 + d_n1_60)

    crr_75 = math.exp(
        (n1_60cs / 14.1)
        + ((n1_60cs / 126.0) ** 2)
        - ((n1_60cs / 23.6) ** 3)
        + ((n1_60cs / 25.4) ** 4)
        - 2.8
    )

    msf_max = min(2.2, 1.09 + ((n1_60cs / 31.5) ** 2))
    m_eff = max(5.25, M_w)
    msf_2014 = 1.0 + (msf_max - 1.0) * (8.64 * math.exp(-m_eff / 4.0) - 1.325)

    n_ks = min(37.0, n1_60cs)
    c_sigma = min(0.3, 1.0 / (18.9 - 2.55 * math.sqrt(max(n_ks, 0.0))))
    k_sigma = min(1.1, 1.0 - c_sigma * math.log(sigma_vp0 / Pa))

    crr_ms = crr_75 * msf_2014 * k_sigma
    fs_liq = crr_ms / max(csr, 1e-12)
    return {
        "sigma_v0_kPa": sigma_v0,
        "u0_kPa": u0,
        "sigma_vp0_kPa": sigma_vp0,
        "r_d": rd,
        "CSR": csr,
        "Delta_N1_60": d_n1_60,
        "N1_60cs": n1_60cs,
        "CRR_75": crr_75,
        "MSF_max": msf_max,
        "MSF_2014": msf_2014,
        "C_sigma": c_sigma,
        "K_sigma": k_sigma,
        "CRR_M_sigma": crr_ms,
        "FS_liq": fs_liq,
    }


def check_liquefaction_csr_rd(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 1: Verify CSR, stress ratio sigma_v0/sigma'_v0, 0.65 factor, and r_d (radians)."""
    errors: List[Dict[str, Any]] = []
    res = boulanger_idriss_2014_solve(spec)
    rel_tol = float(spec.get("rel_tol", 0.02))

    if spec.get("claimed_r_d") is not None:
        c_rd = float(spec["claimed_r_d"])
        if abs(c_rd - res["r_d"]) / max(res["r_d"], 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE90_LIQUEFACTION_CSR_RD_FAIL",
                "detail": (
                    f"Boulanger-Idriss r_d mismatch: claimed={c_rd:.4f} vs exact={res['r_d']:.4f} "
                    "(verify sin() arguments are in RADIANS, not degrees)."
                ),
            })

    if spec.get("claimed_CSR") is not None:
        c_csr = float(spec["claimed_CSR"])
        if abs(c_csr - res["CSR"]) / max(res["CSR"], 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE90_LIQUEFACTION_CSR_RD_FAIL",
                "detail": (
                    f"Boulanger-Idriss CSR mismatch: claimed={c_csr:.5f} vs exact={res['CSR']:.5f} "
                    f"(rel_err={100.0 * (c_csr - res['CSR']) / res['CSR']:+.2f}%; check 0.65 factor and sigma_v0/sigma'_v0)."
                ),
            })

    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": res}


def check_liquefaction_crr_msf_ksigma(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 2: Verify CRR_7.5, 2014 density-dependent MSF, K_sigma, and FS_liq verdict."""
    errors: List[Dict[str, Any]] = []
    res = boulanger_idriss_2014_solve(spec)
    rel_tol = float(spec.get("rel_tol", 0.02))

    if spec.get("claimed_MSF") is not None:
        c_msf = float(spec["claimed_MSF"])
        if abs(c_msf - res["MSF_2014"]) / max(res["MSF_2014"], 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE90_LIQUEFACTION_CRR_MSF_KSIGMA_FAIL",
                "detail": (
                    f"Boulanger-Idriss 2014 MSF mismatch: claimed={c_msf:.4f} vs exact={res['MSF_2014']:.4f} "
                    "(do not substitute legacy 2008 constant-MSF_max or omit MSF when M_w != 7.5)."
                ),
            })

    if spec.get("claimed_FS_liq") is not None:
        c_fs = float(spec["claimed_FS_liq"])
        if abs(c_fs - res["FS_liq"]) / max(res["FS_liq"], 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE90_LIQUEFACTION_CRR_MSF_KSIGMA_FAIL",
                "detail": (
                    f"Liquefaction FS_liq mismatch: claimed={c_fs:.4f} vs exact={res['FS_liq']:.4f} "
                    f"(rel_err={100.0 * (c_fs - res['FS_liq']) / res['FS_liq']:+.2f}%, "
                    f"CRR_7.5={res['CRR_75']:.4f}, MSF={res['MSF_2014']:.4f}, K_sigma={res['K_sigma']:.4f})."
                ),
            })

    return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": res}


# ---------------------------------------------------------------------------
# 3-4. IEEE 141 / 3002.2 3-Phase Voltage Drop & NEMA MG 1 Unbalance Derating
# ---------------------------------------------------------------------------

def check_ieee141_3ph_vdrop(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 3: IEEE 141 / 3002.2 3-phase voltage drop with R*cos(theta)+X*sin(theta) & NEC limits."""
    errors: List[Dict[str, Any]] = []
    V_LL = float(spec["V_LL_V"])
    I_A = float(spec["I_A"])
    L_kft = float(spec["L_ft"]) / 1000.0
    R_per_kft = float(spec["R_ohm_per_kft"])
    X_per_kft = float(spec["X_ohm_per_kft"])
    pf = float(spec["pf"])
    rel_tol = float(spec.get("rel_tol", 0.02))
    nec_limit_pct = float(spec.get("nec_limit_pct", 3.0))

    sin_t = math.sqrt(max(0.0, 1.0 - pf * pf))
    R_tot = R_per_kft * L_kft
    X_tot = X_per_kft * L_kft
    Ze = R_tot * pf + X_tot * sin_t
    v_drop_approx = math.sqrt(3.0) * I_A * Ze
    pct_vd = (v_drop_approx / V_LL) * 100.0

    # Exact receiving-end phasor drop for reference
    Vr_ln = V_LL / math.sqrt(3.0)
    Vs_ln = math.hypot(Vr_ln + I_A * Ze, I_A * (X_tot * pf - R_tot * sin_t))
    v_drop_exact = math.sqrt(3.0) * (Vs_ln - Vr_ln)

    if spec.get("claimed_V_drop_V") is not None:
        c_vd = float(spec["claimed_V_drop_V"])
        if abs(c_vd - v_drop_approx) / max(v_drop_approx, 1e-9) > rel_tol:
            errors.append({
                "code": "WAVE90_IEEE141_3PH_VDROP_FAIL",
                "detail": (
                    f"IEEE 141 3-phase V_drop mismatch: claimed={c_vd:.3f} V vs exact={v_drop_approx:.3f} V "
                    f"(rel_err={100.0 * (c_vd - v_drop_approx) / v_drop_approx:+.2f}%; check sqrt(3) and X*sin(theta))."
                ),
            })

    if spec.get("claimed_nec_pass") is True and pct_vd > nec_limit_pct + 1e-6:
        errors.append({
            "code": "WAVE90_IEEE141_3PH_VDROP_FAIL",
            "detail": (
                f"NEC voltage drop violation: %VD={pct_vd:.2f}% exceeds {nec_limit_pct:.1f}% limit "
                f"(V_drop={v_drop_approx:.2f} V on {V_LL:.0f} V 3-phase)."
            ),
        })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {
            "V_drop_approx_V": v_drop_approx,
            "V_drop_exact_phasor_V": v_drop_exact,
            "pct_VD": pct_vd,
        },
    }


_NEMA_MG1_DERATE_CURVE: List[Tuple[float, float]] = [
    (0.0, 1.00),
    (1.0, 1.00),
    (2.0, 0.95),
    (3.0, 0.88),
    (4.0, 0.82),
    (5.0, 0.75),
]


def nema_mg1_derating_factor(pct_unbal: float) -> Optional[float]:
    """Piecewise linear NEMA MG 1-14.36 motor derating factor (None if > 5% prohibited)."""
    if pct_unbal > 5.0:
        return None
    if pct_unbal <= 1.0:
        return 1.00
    for i in range(len(_NEMA_MG1_DERATE_CURVE) - 1):
        u0, f0 = _NEMA_MG1_DERATE_CURVE[i]
        u1, f1 = _NEMA_MG1_DERATE_CURVE[i + 1]
        if u0 <= pct_unbal <= u1:
            return f0 + (f1 - f0) * (pct_unbal - u0) / (u1 - u0)
    return 0.75


def check_nema_mg1_unbalance(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 4: NEMA MG 1-14.36 voltage unbalance %, motor derating, and winding temp rise."""
    errors: List[Dict[str, Any]] = []
    voltages = [float(v) for v in spec["V_LL_phases"]]
    v_avg = sum(voltages) / len(voltages)
    max_dev = max(abs(v - v_avg) for v in voltages)
    pct_unbal = (max_dev / max(v_avg, 1e-9)) * 100.0
    derate = nema_mg1_derating_factor(pct_unbal)
    temp_rise_pct = 2.0 * (pct_unbal ** 2)
    nameplate_hp = float(spec["nameplate_hp"])
    safe_hp = (nameplate_hp * derate) if derate is not None else 0.0

    if derate is None and spec.get("claimed_safe_to_operate", False):
        errors.append({
            "code": "WAVE90_NEMA_MG1_UNBALANCE_DERATE_FAIL",
            "detail": f"Voltage unbalance {pct_unbal:.2f}% > 5.0%: NEMA MG 1 prohibits continuous motor operation.",
        })

    if spec.get("claimed_pct_unbal") is not None:
        c_u = float(spec["claimed_pct_unbal"])
        if abs(c_u - pct_unbal) > 0.15:
            errors.append({
                "code": "WAVE90_NEMA_MG1_UNBALANCE_DERATE_FAIL",
                "detail": f"NEMA MG 1 %V_unbal mismatch: claimed={c_u:.2f}% vs exact={pct_unbal:.2f}%.",
            })

    if spec.get("claimed_safe_hp") is not None and derate is not None:
        c_hp = float(spec["claimed_safe_hp"])
        if c_hp > safe_hp * 1.02:
            errors.append({
                "code": "WAVE90_NEMA_MG1_UNBALANCE_DERATE_FAIL",
                "detail": (
                    f"Motor over-rated under {pct_unbal:.2f}% unbalance: claimed={c_hp:.1f} HP > "
                    f"NEMA MG 1 derated limit={safe_hp:.1f} HP (factor={derate:.3f}, added temp rise ~+{temp_rise_pct:.1f}%)."
                ),
            })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {
            "V_avg_V": v_avg,
            "pct_unbal": pct_unbal,
            "derating_factor": derate,
            "safe_hp": safe_hp,
            "added_temp_rise_pct": temp_rise_pct,
        },
    }


# ---------------------------------------------------------------------------
# 5. Exact-Decimal Cross-Artifact BOQ <-> BIM/CAD Reconciliation
# ---------------------------------------------------------------------------

_BOQ_UNIT_TABLE: Dict[str, Tuple[str, Decimal]] = {
    "m": ("L", Decimal("1")),
    "mm": ("L", Decimal("0.001")),
    "ft": ("L", Decimal("0.3048")),
    "m2": ("L2", Decimal("1")),
    "sqft": ("L2", Decimal("0.09290304")),
    "m3": ("L3", Decimal("1")),
    "yd3": ("L3", Decimal("0.764554857984")),
    "ea": ("COUNT", Decimal("1")),
    "nr": ("COUNT", Decimal("1")),
}


def check_boq_bim_reconciliation(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 5: Deterministic Decimal BOQ <-> BIM/CAD takeoff reconciliation."""
    errors: List[Dict[str, Any]] = []
    boq_lines: Sequence[Dict[str, Any]] = spec.get("boq_lines", [])
    subtotals: Dict[str, Any] = spec.get("subtotals", {}) or {}
    control_total = Decimal(str(spec["control_total"])) if spec.get("control_total") is not None else None
    bim_elements: Sequence[Dict[str, Any]] = spec.get("bim_elements", [])
    approved_rev = str(spec.get("approved_rev", ""))
    tol = Decimal(str(spec.get("tol", "0.01")))

    sec_sums: Dict[str, Decimal] = {}
    boq_by_code: Dict[str, Tuple[Decimal, str]] = {}

    for row in boq_lines:
        code = str(row["code"])
        sec = str(row.get("section", "DEFAULT"))
        if approved_rev and str(row.get("rev", "")) != approved_rev:
            errors.append({
                "code": "WAVE90_BOQ_BIM_RECONCILIATION_FAIL",
                "detail": f"Revision skew on BOQ[{code}]: rev={row.get('rev')} != approved={approved_rev}.",
            })
        qty = Decimal(str(row["qty"]))
        rate = Decimal(str(row["unit_rate"]))
        ext = Decimal(str(row["extended_total"]))
        if abs(qty * rate - ext) > tol:
            errors.append({
                "code": "WAVE90_BOQ_BIM_RECONCILIATION_FAIL",
                "detail": f"Line extension mismatch BOQ[{code}]: qty*rate={qty * rate} != extended={ext}.",
            })
        sec_sums[sec] = sec_sums.get(sec, Decimal("0")) + ext
        u = str(row["unit"]).lower().strip()
        if u not in _BOQ_UNIT_TABLE:
            errors.append({
                "code": "WAVE90_BOQ_BIM_RECONCILIATION_FAIL",
                "detail": f"Unknown BOQ unit '{u}' on code {code}.",
            })
        else:
            dim, mult = _BOQ_UNIT_TABLE[u]
            prev_q, prev_d = boq_by_code.get(code, (Decimal("0"), dim))
            if prev_d != dim:
                errors.append({
                    "code": "WAVE90_BOQ_BIM_RECONCILIATION_FAIL",
                    "detail": f"Mixed unit dimensions inside BOQ[{code}]: {prev_d} vs {dim}.",
                })
            else:
                boq_by_code[code] = (prev_q + qty * mult, dim)

    for sec, rep in subtotals.items():
        rep_d = Decimal(str(rep))
        if abs(sec_sums.get(sec, Decimal("0")) - rep_d) > tol:
            errors.append({
                "code": "WAVE90_BOQ_BIM_RECONCILIATION_FAIL",
                "detail": f"Section subtotal mismatch [{sec}]: sum={sec_sums.get(sec, Decimal('0'))} != reported={rep_d}.",
            })

    grand = sum(sec_sums.values(), Decimal("0"))
    if control_total is not None and abs(grand - control_total) > tol:
        errors.append({
            "code": "WAVE90_BOQ_BIM_RECONCILIATION_FAIL",
            "detail": f"Control total mismatch: sum={grand} != control_total={control_total}.",
        })

    seen_guids: Set[str] = set()
    bim_by_code: Dict[str, Tuple[Decimal, str]] = {}
    for el in bim_elements:
        guid = str(el["guid"])
        code = str(el["code"])
        if guid in seen_guids:
            errors.append({
                "code": "WAVE90_BOQ_BIM_RECONCILIATION_FAIL",
                "detail": f"Duplicate BIM element GUID '{guid}' (double-counted takeoff for {code}).",
            })
            continue
        seen_guids.add(guid)
        if approved_rev and str(el.get("rev", "")) != approved_rev:
            errors.append({
                "code": "WAVE90_BOQ_BIM_RECONCILIATION_FAIL",
                "detail": f"Revision skew on BIM[{guid}]: rev={el.get('rev')} != approved={approved_rev}.",
            })
        u = str(el["unit"]).lower().strip()
        if u not in _BOQ_UNIT_TABLE:
            errors.append({
                "code": "WAVE90_BOQ_BIM_RECONCILIATION_FAIL",
                "detail": f"Unknown BIM unit '{u}' on GUID {guid}.",
            })
            continue
        dim, mult = _BOQ_UNIT_TABLE[u]
        prev_q, prev_d = bim_by_code.get(code, (Decimal("0"), dim))
        if prev_d != dim:
            errors.append({
                "code": "WAVE90_BOQ_BIM_RECONCILIATION_FAIL",
                "detail": f"Mixed unit dimensions in BIM[{code}]: {prev_d} vs {dim}.",
            })
        else:
            bim_by_code[code] = (prev_q + Decimal(str(el["qty"])) * mult, dim)

    if bim_elements:
        for code in sorted(set(boq_by_code) | set(bim_by_code)):
            if code not in bim_by_code:
                errors.append({"code": "WAVE90_BOQ_BIM_RECONCILIATION_FAIL", "detail": f"Unmapped BOQ code '{code}' missing in BIM."})
            elif code not in boq_by_code:
                errors.append({"code": "WAVE90_BOQ_BIM_RECONCILIATION_FAIL", "detail": f"Unmapped BIM code '{code}' missing in BOQ."})
            else:
                bq, bd = boq_by_code[code]
                mq, md = bim_by_code[code]
                if bd != md:
                    errors.append({
                        "code": "WAVE90_BOQ_BIM_RECONCILIATION_FAIL",
                        "detail": f"Unit dimension mismatch on '{code}': BOQ={bd} vs BIM={md}.",
                    })
                elif abs(bq - mq) > tol:
                    errors.append({
                        "code": "WAVE90_BOQ_BIM_RECONCILIATION_FAIL",
                        "detail": f"Quantity variance on '{code}': BOQ_SI={bq} != BIM_SI={mq}.",
                    })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {"grand_total": float(grand), "unique_bim_guids": len(seen_guids)},
    }


# ---------------------------------------------------------------------------
# 6. SeVRA (arXiv:2606.19808v1) + Dispersion Budget Gate (arXiv:2602.03975v1)
# ---------------------------------------------------------------------------

def sevra_gate_decision(
    finish_reason: str,
    finalizer_used: bool,
    generated_tokens: int,
    budget_limit: int,
    constraint_density: float = 0.5,
    verification_need: float = 0.5,
    has_deterministic_fail: bool = False,
    tau: float = 0.50,
    near_limit_ratio: float = 0.90,
) -> Tuple[str, float]:
    """Zero-LLM SeVRA serving-visible recoverability gate (arXiv:2606.19808v1)."""
    if has_deterministic_fail:
        return "active_verify_critic", 1.0
    truncated = 1.0 if finish_reason == "length" else 0.0
    near_limit = 1.0 if (generated_tokens / max(1, budget_limit)) >= near_limit_ratio else 0.0
    fin = 1.0 if finalizer_used else 0.0
    logit = -2.2 + 2.8 * truncated + 1.4 * fin + 1.1 * near_limit + 0.9 * (
        0.5 * constraint_density + 0.5 * verification_need
    )
    p_fix = 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, logit))))
    return ("active_verify_critic" if p_fix >= tau else "accept"), p_fix


def allocate_k_candidates(
    scores: Sequence[float],
    k_base: int = 2,
    k_min: int = 1,
    k_max: int = 6,
    beta: float = 0.5,
    sigma_bar: float = 0.25,
) -> int:
    """State-conditional dispersion verifier budget (Qu 2026, arXiv:2602.03975v1 Eq. 14)."""
    if len(scores) <= k_min:
        return len(scores)
    sigma = statistics.pstdev(scores)
    raw = round(k_base * (1.0 + beta * (sigma / max(sigma_bar, 1e-6) - 1.0)))
    return max(k_min, min(k_max, min(len(scores), raw)))


def check_sevra_budget_gate(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 6: Enforce SeVRA selective verification escalation & prevent silent accept on risk."""
    errors: List[Dict[str, Any]] = []
    action, p_fix = sevra_gate_decision(
        finish_reason=str(spec.get("finish_reason", "stop")),
        finalizer_used=bool(spec.get("finalizer_used", False)),
        generated_tokens=int(spec.get("generated_tokens", 1000)),
        budget_limit=int(spec.get("budget_limit", 4096)),
        constraint_density=float(spec.get("constraint_density", 0.5)),
        verification_need=float(spec.get("verification_need", 0.5)),
        has_deterministic_fail=bool(spec.get("has_deterministic_fail", False)),
        tau=float(spec.get("tau", 0.50)),
    )
    k_alloc = None
    if spec.get("candidate_scores"):
        k_alloc = allocate_k_candidates([float(x) for x in spec["candidate_scores"]])

    claimed_action = str(spec.get("claimed_action", "")).strip()
    if claimed_action and claimed_action == "accept" and action == "active_verify_critic":
        errors.append({
            "code": "WAVE90_SEVRA_BUDGET_GATE_FAIL",
            "detail": (
                f"Premature accept blocked by SeVRA gate (arXiv:2606.19808v1): "
                f"p_fix={p_fix:.3f} >= tau={float(spec.get('tau', 0.50)):.2f} requires active_verify_critic."
            ),
        })

    return {
        "passed": len(errors) == 0,
        "blocking_errors": errors,
        "metrics": {"recommended_action": action, "p_fix": p_fix, "k_allocated": k_alloc},
    }


# ---------------------------------------------------------------------------
# Live serve.py Repair Hint Builder
# ---------------------------------------------------------------------------

def build_w90_geotech_elec_boq_hint(findings: Sequence[Dict[str, Any]]) -> str:
    codes = {str(f.get("code", "")) for f in findings if isinstance(f, dict)}
    hints: List[str] = []
    if "WAVE90_LIQUEFACTION_CSR_RD_FAIL" in codes or "WAVE90_LIQUEFACTION_CRR_MSF_KSIGMA_FAIL" in codes:
        hints.append(
            "LIQUEFACTION_B&I2014_REPAIR: use CSR=0.65*(sigma_v0/sigma'_v0)*(amax/g)*r_d with sin() in RADIANS, "
            "fines-corrected (N1)60cs, 2014 density-dependent MSF, and K_sigma<=1.1."
        )
    if "WAVE90_IEEE141_3PH_VDROP_FAIL" in codes or "WAVE90_NEMA_MG1_UNBALANCE_DERATE_FAIL" in codes:
        hints.append(
            "IEEE141_NEMA_REPAIR: compute 3-phase V_drop=sqrt(3)*I*L*(R*cos(theta)+X*sin(theta)) (NEC <=3%/5%), "
            "and apply NEMA MG 1 motor derating for %V_unbal > 1% (prohibit >5%)."
        )
    if "WAVE90_BOQ_BIM_RECONCILIATION_FAIL" in codes:
        hints.append(
            "BOQ_BIM_REPAIR: verify exact Decimal qty*unit_rate=extended_total, subtotals/control total, "
            "unique BIM GUIDs, matching approved_rev, and compatible SI unit dimensions."
        )
    if "WAVE90_SEVRA_BUDGET_GATE_FAIL" in codes:
        hints.append(
            "SEVRA_GATE_REPAIR: escalate to independent active_verify_critic whenever deterministic checks fail "
            "or SeVRA recoverability p_fix >= tau."
        )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# Unified Wave 90 Orchestrator & Self-Test
# ---------------------------------------------------------------------------

def run_wave90_liq_ieee141_boq_sevra_guard(
    liq_csr_spec: Optional[Dict[str, Any]] = None,
    liq_crr_spec: Optional[Dict[str, Any]] = None,
    ieee141_spec: Optional[Dict[str, Any]] = None,
    nema_spec: Optional[Dict[str, Any]] = None,
    boq_spec: Optional[Dict[str, Any]] = None,
    sevra_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking: List[Dict[str, Any]] = []
    details: Dict[str, Any] = {}
    for name, sp, fn in [
        ("liq_csr", liq_csr_spec, check_liquefaction_csr_rd),
        ("liq_crr", liq_crr_spec, check_liquefaction_crr_msf_ksigma),
        ("ieee141_vdrop", ieee141_spec, check_ieee141_3ph_vdrop),
        ("nema_unbalance", nema_spec, check_nema_mg1_unbalance),
        ("boq_bim", boq_spec, check_boq_bim_reconciliation),
        ("sevra_gate", sevra_spec, check_sevra_budget_gate),
    ]:
        if sp is not None:
            r = fn(sp)
            details[name] = r
            blocking.extend(r["blocking_errors"])
    return {
        "passed": len(blocking) == 0,
        "blocking_errors": blocking,
        "repair_hint": build_w90_geotech_elec_boq_hint(blocking),
        "details": details,
    }


def run_wave90_selftest() -> Dict[str, Any]:
    liq_base = {
        "z_m": 12.0, "gwt_m": 2.0, "gamma_t_kN_m3": 17.5, "gamma_sat_kN_m3": 19.5,
        "amax_g": 0.25, "M_w": 6.5, "N1_60": 15.0, "FC_pct": 15.0,
    }
    boq_clean = {
        "approved_rev": "REV-D",
        "boq_lines": [
            {"code": "CONC-01", "section": "STRUCT", "qty": "100.00", "unit": "m3", "unit_rate": "185.00", "extended_total": "18500.00", "rev": "REV-D"},
            {"code": "PIPE-01", "section": "MEP", "qty": "50.00", "unit": "m", "unit_rate": "42.00", "extended_total": "2100.00", "rev": "REV-D"},
        ],
        "subtotals": {"STRUCT": "18500.00", "MEP": "2100.00"},
        "control_total": "20600.00",
        "bim_elements": [
            {"guid": "G-001", "code": "CONC-01", "qty": "60.00", "unit": "m3", "rev": "REV-D"},
            {"guid": "G-002", "code": "CONC-01", "qty": "40.00", "unit": "m3", "rev": "REV-D"},
            {"guid": "G-003", "code": "PIPE-01", "qty": "50.00", "unit": "m", "rev": "REV-D"},
        ],
    }
    clean = run_wave90_liq_ieee141_boq_sevra_guard(
        liq_csr_spec={**liq_base, "claimed_r_d": 0.7870, "claimed_CSR": 0.2230},
        liq_crr_spec={**liq_base, "claimed_MSF": 1.1603, "claimed_FS_liq": 0.9378},
        ieee141_spec={"V_LL_V": 480.0, "I_A": 300.0, "L_ft": 600.0, "R_ohm_per_kft": 0.029, "X_ohm_per_kft": 0.048, "pf": 0.85, "claimed_V_drop_V": 15.568, "claimed_nec_pass": False},
        nema_spec={"V_LL_phases": [485.0, 484.0, 456.0], "nameplate_hp": 100.0, "claimed_pct_unbal": 4.00, "claimed_safe_hp": 82.0},
        boq_spec=boq_clean,
        sevra_spec={"finish_reason": "stop", "finalizer_used": False, "generated_tokens": 1200, "budget_limit": 4096, "claimed_action": "accept", "candidate_scores": [0.91, 0.90, 0.92]},
    )
    assert clean["passed"], f"Wave 90 clean selftest failed: {clean['blocking_errors']}"

    # 6 sabotaged traps
    boq_sab = {
        "approved_rev": "REV-D",
        "boq_lines": [
            {"code": "CONC-01", "section": "STRUCT", "qty": "100.00", "unit": "m3", "unit_rate": "185.00", "extended_total": "18000.00", "rev": "REV-C"},
        ],
        "subtotals": {"STRUCT": "18500.00"},
        "control_total": "18500.00",
        "bim_elements": [
            {"guid": "G-001", "code": "CONC-01", "qty": "100.00", "unit": "m2", "rev": "REV-D"},
            {"guid": "G-001", "code": "CONC-01", "qty": "100.00", "unit": "m2", "rev": "REV-D"},
        ],
    }
    sab = run_wave90_liq_ieee141_boq_sevra_guard(
        liq_csr_spec={**liq_base, "claimed_CSR": 0.1279},  # omitted sigma_v0/sigma'_v0 trap
        liq_crr_spec={**liq_base, "claimed_MSF": 1.3007, "claimed_FS_liq": 1.0512},  # legacy 2008 MSF trap
        ieee141_spec={"V_LL_V": 480.0, "I_A": 300.0, "L_ft": 600.0, "R_ohm_per_kft": 0.029, "X_ohm_per_kft": 0.048, "pf": 0.85, "claimed_V_drop_V": 7.685, "claimed_nec_pass": True},  # dropped X*sin(theta)
        nema_spec={"V_LL_phases": [485.0, 484.0, 456.0], "nameplate_hp": 100.0, "claimed_safe_hp": 100.0},  # ignored NEMA derating
        boq_spec=boq_sab,
        sevra_spec={"finish_reason": "length", "finalizer_used": True, "generated_tokens": 4096, "budget_limit": 4096, "claimed_action": "accept"},
    )
    caught = sorted({e["code"] for e in sab["blocking_errors"]})
    expected = sorted([
        "WAVE90_LIQUEFACTION_CSR_RD_FAIL",
        "WAVE90_LIQUEFACTION_CRR_MSF_KSIGMA_FAIL",
        "WAVE90_IEEE141_3PH_VDROP_FAIL",
        "WAVE90_NEMA_MG1_UNBALANCE_DERATE_FAIL",
        "WAVE90_BOQ_BIM_RECONCILIATION_FAIL",
        "WAVE90_SEVRA_BUDGET_GATE_FAIL",
    ])
    assert caught == expected, f"Expected {expected}, got {caught}"
    return {"passed": True, "clean_passed": True, "sabotage_caught": len(caught), "codes": caught}


if __name__ == "__main__":
    print(run_wave90_selftest())
