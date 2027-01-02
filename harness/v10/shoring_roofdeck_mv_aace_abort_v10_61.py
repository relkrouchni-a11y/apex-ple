"""Wave 74 (v10.61): Shoring / Deep Excavation (FHWA GEC-4, Terzaghi/Bjerrum-Eide),
Steel Roof Deck Diaphragm (AISI S310-20 / SDI DDM04), MV Underground Cable Ampacity
(IEC 60287 / Neher-McGrath / IEC 60949), AACE Cost Estimate Rollup Audit, and
Clopper-Pearson / StopLoss Streaming Abort Cascade.

Sources (strictly outside Kaggle):
- FHWA-SA-99-015 GEC-4, Terzaghi (1943), Bjerrum-Eide (1956), Caltrans BDP Ch. 11.2
- AISI S310-20w/S1-22 Table B1.1-1 & SDI DDM04
- IEC 60287-1-1 / Neher-McGrath / IEC 60949, GridForge (arXiv:2611.23241), ductbank-opt
- AACE International 97R-18 / 123R-22 & CEQuest (arXiv:2508.16081)
- Doomed from the Start (arXiv:2607.06503v2), StopLoss (arXiv:2610.25525v1), MSV (arXiv:2603.03417v2)
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. Shoring / Deep Excavation & Steel Roof Deck Diaphragm (AISI S310-20)
# ---------------------------------------------------------------------------

def verify_shoring_and_roofdeck(
    soil_type: Optional[str] = None,
    gamma_kpm3: float = 18.0,
    excavation_h_m: float = 10.0,
    excavation_b_m: float = 12.0,
    phi_deg: float = 30.0,
    su_kpa: float = 35.0,
    surcharge_q_kpa: float = 10.0,
    hard_stratum_t_m: Optional[float] = None,
    skempton_nc: float = 6.2,
    claimed_aep_kpa: Optional[float] = None,
    claimed_fs_heave: Optional[float] = None,
    deck_connection: Optional[str] = None,
    claimed_phi_d: Optional[float] = None,
    claimed_omega_d: Optional[float] = None,
    filled_deck_bare_share: Optional[float] = None,
    rtol: float = 0.03,
) -> Dict[str, Any]:
    """Verify FHWA GEC-4 AEP / basal heave FS and AISI S310-20 roof-deck diaphragm factors."""
    defects: List[str] = []
    aep_kpa = None
    fs_heave = None

    if soil_type is not None:
        st = soil_type.lower()
        if st == "sand":
            ka = (1.0 - math.sin(math.radians(phi_deg))) / (1.0 + math.sin(math.radians(phi_deg)))
            aep_kpa = 0.65 * ka * gamma_kpm3 * excavation_h_m
        elif st == "stiff_clay":
            # Terzaghi-Peck stiff-clay trapezoidal envelope [0.20, 0.40]*gamma*H (never negative K_A)
            aep_kpa = 0.30 * gamma_kpm3 * excavation_h_m
            if claimed_aep_kpa is not None:
                lo_p, hi_p = 0.20 * gamma_kpm3 * excavation_h_m, 0.40 * gamma_kpm3 * excavation_h_m
                if claimed_aep_kpa < lo_p * (1.0 - rtol) or claimed_aep_kpa > hi_p * (1.0 + rtol):
                    defects.append(
                        f"SHORING_STIFF_CLAY_AEP_FAIL: claimed={claimed_aep_kpa:.2f} kPa outside "
                        f"FHWA/Peck [{lo_p:.2f}, {hi_p:.2f}] kPa"
                    )
        elif st == "soft_clay":
            ns = (gamma_kpm3 * excavation_h_m) / max(su_kpa, 1e-6)
            ka_soft = 1.0 - 4.0 / ns
            if ka_soft <= 0.0:
                defects.append(
                    f"SHORING_NEGATIVE_KA_TRAP: N_s={ns:.2f} <= 4 yields K_A={ka_soft:.3f} <= 0; use stiff_clay envelope"
                )
            aep_kpa = max(0.0, ka_soft * gamma_kpm3 * excavation_h_m)
        else:
            raise ValueError(f"Unknown soil_type {soil_type!r}")

        if claimed_aep_kpa is not None and st != "stiff_clay" and aep_kpa > 0:
            rel = abs(claimed_aep_kpa - aep_kpa) / aep_kpa
            if rel > rtol:
                defects.append(f"SHORING_AEP_DRIFT: claimed={claimed_aep_kpa:.2f} vs exact={aep_kpa:.2f} kPa")

        # Basal heave FS: Bjerrum-Eide for deep cuts (H > B), Terzaghi for wide cuts (H <= B)
        if excavation_h_m > excavation_b_m:
            fs_heave = (su_kpa * skempton_nc) / (gamma_kpm3 * excavation_h_m + surcharge_q_kpa)
        else:
            b1 = excavation_b_m / math.sqrt(2.0)
            if hard_stratum_t_m is not None:
                b1 = min(b1, hard_stratum_t_m)
            denom = (gamma_kpm3 * excavation_h_m + surcharge_q_kpa) * b1 - su_kpa * excavation_h_m
            fs_heave = (5.7 * su_kpa * b1) / denom if denom > 1e-6 else 99.0

        if claimed_fs_heave is not None:
            rel_fs = abs(claimed_fs_heave - fs_heave) / max(abs(fs_heave), 1e-9)
            if rel_fs > rtol:
                defects.append(f"SHORING_BASAL_HEAVE_DRIFT: claimed_FS={claimed_fs_heave:.3f} vs exact={fs_heave:.3f}")

    # AISI S310-20w/S1-22 Table B1.1-1 diaphragm factors
    if deck_connection is not None:
        conn = deck_connection.lower()
        table = {"weld": (0.55, 3.00), "screw": (0.70, 2.30)}
        if conn not in table:
            raise ValueError(f"Unknown deck_connection {deck_connection!r}")
        exp_phi, exp_omega = table[conn]
        if claimed_phi_d is not None and abs(claimed_phi_d - exp_phi) > 0.01:
            defects.append(f"AISI_S310_PHI_MISMATCH: conn={conn} claimed_phi={claimed_phi_d} != {exp_phi}")
        if claimed_omega_d is not None and abs(claimed_omega_d - exp_omega) > 0.02:
            defects.append(f"AISI_S310_OMEGA_MISMATCH: conn={conn} claimed_omega={claimed_omega_d} != {exp_omega}")

    if filled_deck_bare_share is not None and filled_deck_bare_share > 0.25 + 1e-6:
        defects.append(
            f"SDI_FILLED_DECK_CAP_EXCEEDED: bare deck share={filled_deck_bare_share:.3f} > 0.25 max"
        )

    return {
        "ok": len(defects) == 0,
        "aep_kpa": aep_kpa,
        "fs_heave": fs_heave,
        "defects": defects,
    }


# ---------------------------------------------------------------------------
# 2. MV Underground Cable Ampacity (IEC 60287 / Neher-McGrath / IEC 60949)
# ---------------------------------------------------------------------------

IEC60949_CONST = {
    "CU": (226.0, 234.5, 0.41, 0.12, 0.00393),
    "AL": (148.0, 228.0, 0.57, 0.16, 0.00403),
}


def verify_mv_cable_iec60287(
    theta_c_c: float,
    theta_amb_c: float,
    r20_dc_ohm_per_m: float,
    t1: float,
    t2: float,
    t3: float,
    t4: float,
    n_cores: int = 1,
    y_s: float = 0.02,
    y_p: float = 0.01,
    lambda1: float = 0.05,
    lambda2: float = 0.0,
    w_d_w_per_m: float = 0.5,
    conductor: str = "CU",
    claimed_ampacity_a: Optional[float] = None,
    i_fault_a: Optional[float] = None,
    t_fault_s: Optional[float] = None,
    s_mm2: Optional[float] = None,
    theta_f_c: float = 250.0,
    rtol: float = 0.02,
) -> Dict[str, Any]:
    """IEC 60287-1-1 steady-state ampacity (hot AC R, unscaled W_d) + IEC 60949 short-circuit."""
    defects: List[str] = []
    c_key = conductor.upper()
    if c_key not in IEC60949_CONST:
        raise ValueError(f"Unsupported conductor {conductor!r}")
    k_sc, beta_sc, x_na, y_na, alpha20 = IEC60949_CONST[c_key]

    delta_theta = theta_c_c - theta_amb_c
    r_hot_ac = r20_dc_ohm_per_m * (1.0 + alpha20 * (theta_c_c - 20.0)) * (1.0 + y_s + y_p)
    num = delta_theta - w_d_w_per_m * (0.5 * t1 + n_cores * (t2 + t3 + t4))
    den = r_hot_ac * (
        t1
        + n_cores * (1.0 + lambda1) * t2
        + n_cores * (1.0 + lambda1 + lambda2) * (t3 + t4)
    )
    if num <= 0.0 or den <= 0.0:
        defects.append(f"IEC60287_INVALID_THERMAL_MARGIN: num={num:.4f}, den={den:.6g}")
        i_amp = 0.0
    else:
        i_amp = math.sqrt(num / den)

    if claimed_ampacity_a is not None and i_amp > 0:
        rel = abs(claimed_ampacity_a - i_amp) / i_amp
        if rel > rtol:
            defects.append(
                f"IEC60287_AMPACITY_DRIFT: claimed={claimed_ampacity_a:.2f} A vs exact={i_amp:.2f} A "
                f"(R_hot_ac={r_hot_ac:.6g} ohm/m)"
            )

    i_sc_max = None
    if i_fault_a is not None and t_fault_s is not None and s_mm2 is not None:
        i_ad = (k_sc * s_mm2 / math.sqrt(t_fault_s)) * math.sqrt(
            math.log((theta_f_c + beta_sc) / (theta_c_c + beta_sc))
        )
        eps_na = 1.0 + x_na * math.sqrt(t_fault_s / s_mm2) + y_na * (t_fault_s / s_mm2)
        i_sc_max = eps_na * i_ad
        if i_fault_a > i_sc_max:
            defects.append(f"IEC60949_SC_EXCEEDED: I_fault={i_fault_a:.1f} A > I_max={i_sc_max:.1f} A")

    return {
        "ok": len(defects) == 0,
        "r_hot_ac_ohm_per_m": r_hot_ac,
        "ampacity_a": i_amp,
        "i_sc_max_a": i_sc_max,
        "defects": defects,
    }


# ---------------------------------------------------------------------------
# 3. AACE Cost Estimate & CSI MasterFormat Rollup Audit
# ---------------------------------------------------------------------------

def verify_aace_estimate_rollup(
    line_items: Sequence[Dict[str, Any]],
    compounded_markups: Sequence[float] = (),
    claimed_direct_total: Optional[float] = None,
    claimed_grand_total: Optional[float] = None,
    claimed_p70_additive_sum: bool = False,
    rtol: float = 1e-4,
) -> Dict[str, Any]:
    """Reconcile CSI line items (qty * rate), multiplicative markups, and AACE 123R-22 P70 non-additivity."""
    defects: List[str] = []
    direct_sum = 0.0
    for idx, item in enumerate(line_items):
        qty = float(item["qty"])
        rate = float(item["unit_rate"])
        ext = qty * rate
        direct_sum += ext
        if "claimed_ext" in item and item["claimed_ext"] is not None:
            c_ext = float(item["claimed_ext"])
            if abs(c_ext - ext) / max(abs(ext), 1e-9) > rtol:
                defects.append(f"AACE_LINE_EXT_MISMATCH: row={idx} claimed={c_ext:.2f} != qty*rate={ext:.2f}")

    if claimed_direct_total is not None:
        if abs(claimed_direct_total - direct_sum) / max(abs(direct_sum), 1e-9) > rtol:
            defects.append(f"AACE_DIRECT_ROLLUP_MISMATCH: claimed={claimed_direct_total:.2f} != {direct_sum:.2f}")

    grand = direct_sum
    for m in compounded_markups:
        grand *= (1.0 + float(m))

    if claimed_grand_total is not None:
        if abs(claimed_grand_total - grand) / max(abs(grand), 1e-9) > rtol:
            defects.append(
                f"AACE_MARKUP_COMPOUND_DRIFT: claimed={claimed_grand_total:.2f} vs compounded={grand:.2f}"
            )

    if claimed_p70_additive_sum:
        defects.append("AACE_123R22_PERCENTILE_ADDITIVITY_VIOLATION: P70/P80 percentiles are not additive; use MCS")

    return {
        "ok": len(defects) == 0,
        "direct_total": direct_sum,
        "grand_total": grand,
        "defects": defects,
    }


# ---------------------------------------------------------------------------
# 4. Pure-Python Clopper-Pearson / StopLoss Streaming Abort Cascade
# ---------------------------------------------------------------------------

def clopper_pearson_lcb_pure(k: int, n: int, alpha: float = 0.05) -> float:
    """Exact one-sided Clopper-Pearson lower confidence bound for Binomial(n, p) without scipy."""
    if n <= 0 or k <= 0:
        return 0.0
    if k >= n:
        return alpha ** (1.0 / n)

    def upper_tail(p: float) -> float:
        # P(X >= k | n, p)
        s = 0.0
        for i in range(k, n + 1):
            s += math.comb(n, i) * (p ** i) * ((1.0 - p) ** (n - i))
        return s

    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if upper_tail(mid) < alpha:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


@dataclass(frozen=True)
class AbortGateConfig:
    checkpoints: Tuple[int, ...] = (5, 8, 11, 14, 17, 20)
    alpha: float = 0.05
    target_recall: float = 0.95
    margin: float = 0.02


def calibrate_abort_threshold(
    success_run_scores: Sequence[Sequence[float]],
    cfg: AbortGateConfig = AbortGateConfig(),
) -> Optional[float]:
    """Return smallest tau with CP-LCB(P(max_k s(k) <= tau)) >= target_recall + margin, else None."""
    maxima = sorted(max(s) for s in success_run_scores if s)
    n = len(maxima)
    req = min(1.0, cfg.target_recall + cfg.margin)
    if n == 0 or clopper_pearson_lcb_pure(n, n, cfg.alpha) < req:
        return None
    for idx, tau in enumerate(maxima):
        if clopper_pearson_lcb_pure(idx + 1, n, cfg.alpha) >= req:
            return tau + 1e-9
    return None


def should_abort_stream_event(
    step_idx: int,
    abort_score: float,
    tau: Optional[float],
    avoided_cost_frac: float,
    monitor_cost_frac: float,
    max_false_kill: float = 0.05,
    cfg: AbortGateConfig = AbortGateConfig(),
) -> bool:
    """StopLoss Eq. 2 break-even guard (g > m + r) + calibrated recall-controlled threshold."""
    if tau is None or step_idx not in cfg.checkpoints:
        return False
    if avoided_cost_frac <= (monitor_cost_frac + max_false_kill):
        return False
    return abort_score >= tau


def run_wave74_shoring_roofdeck_mv_aace_abort_guard(
    shoring_roof_spec: Optional[Dict[str, Any]] = None,
    mv_cable_spec: Optional[Dict[str, Any]] = None,
    aace_spec: Optional[Dict[str, Any]] = None,
    abort_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Wave 74 guard returning {passed, blocking_errors} for APEX-HERMES v10.61."""
    blocking: List[Dict[str, Any]] = []
    if shoring_roof_spec is not None:
        r = verify_shoring_and_roofdeck(**shoring_roof_spec)
        if not r["ok"]:
            blocking.append({"code": "WAVE74_SHORING_ROOFDECK_FAIL", "message": "; ".join(r["defects"])})
    if mv_cable_spec is not None:
        r = verify_mv_cable_iec60287(**mv_cable_spec)
        if not r["ok"]:
            blocking.append({"code": "WAVE74_MV_IEC60287_FAIL", "message": "; ".join(r["defects"])})
    if aace_spec is not None:
        r = verify_aace_estimate_rollup(**aace_spec)
        if not r["ok"]:
            blocking.append({"code": "WAVE74_AACE_ROLLUP_FAIL", "message": "; ".join(r["defects"])})
    if abort_spec is not None:
        tau = calibrate_abort_threshold(abort_spec["success_run_scores"])
        # Flag if caller tries to force abort when small sample fails CP certification (tau is None)
        if abort_spec.get("claimed_abort_allowed") and tau is None:
            blocking.append({
                "code": "WAVE74_UNCERTIFIED_ABORT_FAIL",
                "message": "Small-sample calibration failed Clopper-Pearson LCB recall certification; must abstain",
            })
    return {"passed": len(blocking) == 0, "blocking_errors": blocking}


def run_wave74_selftest() -> Dict[str, Any]:
    """Run deterministic self-tests + 4 adversarial sabotage catches."""
    # 1. Shoring & Roof Deck (clean vs weld-using-screw-phi & stiff-clay negative K_A sabotage)
    sh_ok = verify_shoring_and_roofdeck(
        soil_type="sand", gamma_kpm3=18.5, excavation_h_m=10.0, excavation_b_m=8.0,
        phi_deg=32.0, su_kpa=45.0, surcharge_q_kpa=10.0, deck_connection="weld",
        claimed_phi_d=0.55, claimed_omega_d=3.00, filled_deck_bare_share=0.22,
    )
    assert sh_ok["ok"]
    sh_bad = verify_shoring_and_roofdeck(
        soil_type="soft_clay", gamma_kpm3=18.0, excavation_h_m=6.0, su_kpa=40.0,
        deck_connection="weld", claimed_phi_d=0.70, filled_deck_bare_share=0.35,
    )
    assert not sh_bad["ok"]

    # 2. MV Cable IEC 60287 (clean vs cold 20C resistance sabotage)
    mv_ok = verify_mv_cable_iec60287(
        theta_c_c=90.0, theta_amb_c=20.0, r20_dc_ohm_per_m=0.000124,
        t1=0.45, t2=0.0, t3=0.12, t4=1.20, n_cores=1, lambda1=0.05, w_d_w_per_m=0.4,
        conductor="CU", i_fault_a=18000.0, t_fault_s=0.2, s_mm2=150.0,
    )
    assert mv_ok["ok"] and mv_ok["ampacity_a"] > 400.0
    mv_bad = verify_mv_cable_iec60287(
        theta_c_c=90.0, theta_amb_c=20.0, r20_dc_ohm_per_m=0.000124,
        t1=0.45, t2=0.0, t3=0.12, t4=1.20, n_cores=1, lambda1=0.05, w_d_w_per_m=0.4,
        claimed_ampacity_a=mv_ok["ampacity_a"] * 1.14,  # cold 20C over-rating
    )
    assert not mv_bad["ok"]

    # 3. AACE Cost Estimate Rollup (clean vs additive markup + P70 sum sabotage)
    items = [{"qty": 100, "unit_rate": 50.0, "claimed_ext": 5000.0}, {"qty": 20, "unit_rate": 250.0, "claimed_ext": 5000.0}]
    aace_ok = verify_aace_estimate_rollup(
        items, compounded_markups=[0.10, 0.15], claimed_direct_total=10000.0, claimed_grand_total=12650.0
    )
    assert aace_ok["ok"]
    aace_bad = verify_aace_estimate_rollup(
        items, compounded_markups=[0.10, 0.15], claimed_grand_total=12500.0, claimed_p70_additive_sum=True
    )
    assert not aace_bad["ok"]

    # 4. Clopper-Pearson / StopLoss Streaming Abort Cascade
    assert calibrate_abort_threshold([[0.2], [0.3], [0.4]]) is None  # small sample abstains!
    big_cal = [[0.15] for _ in range(120)]
    tau = calibrate_abort_threshold(big_cal)
    assert tau is not None and should_abort_stream_event(8, 0.25, tau, avoided_cost_frac=0.30, monitor_cost_frac=0.01)
    assert not should_abort_stream_event(8, 0.25, tau, avoided_cost_frac=0.04, monitor_cost_frac=0.01)  # fails break-even

    return {
        "wave": 74,
        "version": "v10.61",
        "ok": True,
        "sabotage_caught": 4,
        "mv_ampacity_a": round(mv_ok["ampacity_a"], 2),
        "shoring_aep_kpa": round(sh_ok["aep_kpa"], 2),
        "aace_grand_total": round(aace_ok["grand_total"], 2),
    }


if __name__ == "__main__":
    print(run_wave74_selftest())
