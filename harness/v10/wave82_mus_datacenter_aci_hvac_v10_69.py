"""APEX-HERMES v10.69 — Wave 82 Module:
Pure-Python MUS/IIS/MCS Repair Diagnostics (QuickXplain / Sorted Greedy MCS / Greedy Hitting Set
from VERGE arXiv:2601.20055v3, Qxr arXiv:2601.13600v2, ORLoopBench arXiv:2601.21008v3, ReLoop arXiv:2602.15983v6)
+ Data Center Safety & Hydraulics (NEC 2023 Art. 110.26, ASHRAE TC 9.9 Altitude/Liquid, TIA-942-C / CISCA A/F)
+ Concrete & HVAC Deterministic Verifiers (ACI 318-19/25 §25.4.2.4 l_d, §22.6.5.2 Punching Shear lambda_s,
ASHRAE Sensible/Latent Cooling Coil & Glycol GPM).
"""

from __future__ import annotations

import math
from typing import Any, Callable, Sequence, TypeVar

C = TypeVar("C")
Oracle = Callable[[Sequence[C]], bool]


# =============================================================================
# 1. PURE-PYTHON MUS / MCS / HITTING-SET REPAIR DIAGNOSTICS
# =============================================================================

def quickxplain(
    is_consistent: Oracle[C],
    constraints: list[C],
    background: list[C] | None = None,
) -> list[C]:
    """Exact single Minimal Unsatisfiable Subset (MUS) in O(k log(N/k)) calls (Qxr Alg. 2, arXiv:2601.13600v2)."""
    bg = list(background) if background else []
    if is_consistent(bg + constraints):
        return []

    def _qx(d: list[C], b: list[C], c: list[C]) -> list[C]:
        if d and not is_consistent(b):
            return []
        if len(c) == 1:
            return c
        mid = len(c) // 2
        c1, c2 = c[:mid], c[mid:]
        x2 = _qx(c1, b + c1, c2)
        x1 = _qx(x2, b + x2, c1)
        return x1 + x2

    return _qx([], bg, constraints)


def sorted_greedy_mcs(
    is_consistent: Oracle[C],
    hard_constraints: list[C],
    soft_constraints: list[tuple[float, C]],
) -> tuple[list[C], list[C]]:
    """Returns (MSS, MCS) in O(m * check) oracle calls (VERGE Alg. 1, arXiv:2601.20055v3)."""
    ordered = sorted(soft_constraints, key=lambda pair: pair[0], reverse=True)
    mss: list[C] = []
    mcs: list[C] = []
    for _, c in ordered:
        if is_consistent(hard_constraints + mss + [c]):
            mss.append(c)
        else:
            mcs.append(c)
    return mss, mcs


def greedy_hitting_set(muses: Sequence[Sequence[C]]) -> list[C]:
    """(1 + ln m)-approximation minimum hitting set over extracted MUSes (Qxr Alg. 1)."""
    uncovered = [set(m) for m in muses if m]
    hits: list[C] = []
    while uncovered:
        counts: dict[C, int] = {}
        for m in uncovered:
            for c in m:
                counts[c] = counts.get(c, 0) + 1
        best = max(counts, key=counts.__getitem__)
        hits.append(best)
        uncovered = [m for m in uncovered if best not in m]
    return hits


def prioritize_findings_mus(findings: list[dict[str, Any]], max_roots: int = 5) -> list[str]:
    """Runtime helper for serve.py: extracts minimal root-cause defect signatures via greedy hitting set."""
    if not findings:
        return []
    muses: list[list[str]] = []
    for f in findings:
        code = str(f.get("code", "UNKNOWN"))
        path = str(f.get("path", "workspace"))
        sev = str(f.get("severity", "ERROR")).upper()
        key = f"{sev}:{code}@{path}"
        muses.append([key])
    return greedy_hitting_set(muses)[:max_roots]


# =============================================================================
# 2. DATA CENTER SAFETY & HYDRAULICS (NEC 110.26, ASHRAE TC 9.9, TIA-942-C)
# =============================================================================

_NEC_110_26_DEPTH_FT: dict[str, tuple[float, float, float]] = {
    "0-150": (3.0, 3.0, 3.0),
    "151-600": (3.0, 3.5, 4.0),
    "601-1000": (3.0, 4.0, 5.0),
}


def verify_nec_110_26_clearance(
    voltage_to_ground_v: float,
    condition: int,
    equip_width_in: float,
    equip_height_ft: float,
    amps: float,
    claimed_depth_ft: float,
    claimed_dual_entrance: bool,
    claimed_panic_hardware: bool,
) -> dict[str, Any]:
    """NEC 2023 Table 110.26(A)(1), 110.26(C)(2) dual entrance (>=1200A & >6ft), 110.26(C)(3) panic (>=800A)."""
    if voltage_to_ground_v <= 150.0:
        band = "0-150"
    elif voltage_to_ground_v <= 600.0:
        band = "151-600"
    elif voltage_to_ground_v <= 1000.0:
        band = "601-1000"
    else:
        return {"ok": False, "code": "WAVE82_NEC110_26_OVERVOLTAGE_FAIL", "detail": "Use NEC Part III Table 110.34(A)"}
    if condition not in (1, 2, 3):
        return {"ok": False, "code": "WAVE82_NEC110_26_COND_FAIL", "detail": f"Invalid condition={condition}"}
    req_depth = _NEC_110_26_DEPTH_FT[band][condition - 1]
    req_dual = (amps >= 1200.0) and ((equip_width_in / 12.0) > 6.0)
    req_panic = amps >= 800.0
    ok = (
        claimed_depth_ft >= req_depth - 1e-6
        and claimed_dual_entrance == req_dual
        and claimed_panic_hardware == req_panic
    )
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE82_NEC110_26_CLEARANCE_FAIL",
        "req_depth_ft": req_depth,
        "req_width_in": max(30.0, equip_width_in),
        "req_headroom_ft": max(6.5, equip_height_ft),
        "req_dual_entrance": req_dual,
        "req_panic_hardware": req_panic,
    }


def verify_datacenter_cooling_altitude(
    q_kw: float,
    delta_t_f: float,
    altitude_ft: float,
    claimed_cfm: float,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """ASHRAE TC 9.9 air-side CFM with barometric altitude correction on 1.08 factor."""
    p_ratio = (1.0 - 6.87535e-6 * altitude_ft) ** 5.25588
    f_cfm = 1.08 * p_ratio
    cfm_true = (q_kw * 3412.14163) / (f_cfm * delta_t_f)
    ok = abs(claimed_cfm - cfm_true) <= max(1.0, rel_tol * cfm_true)
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE82_DC_ALTITUDE_CFM_FAIL",
        "f_cfm_alt": round(f_cfm, 4),
        "cfm_true": round(cfm_true, 2),
        "cfm_claimed": claimed_cfm,
    }


def verify_datahall_floor_loading(
    rack_weight_lb: float,
    rack_w_in: float,
    rack_d_in: float,
    aisle_front_in: float,
    aisle_back_in: float,
    n_feet: int,
    max_uniform_psf: float,
    max_point_lb: float,
    claimed_pass: bool,
) -> dict[str, Any]:
    """TIA-942-C / CISCA A/F tributary uniform live load & 4-point caster concentrated load check."""
    trib_area_ft2 = (rack_w_in * (rack_d_in + 0.5 * aisle_front_in + 0.5 * aisle_back_in)) / 144.0
    trib_psf = rack_weight_lb / trib_area_ft2
    point_lb = rack_weight_lb / max(n_feet, 1)
    true_pass = (trib_psf <= max_uniform_psf) and (point_lb <= max_point_lb)
    ok = claimed_pass == true_pass
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE82_DATAHALL_FLOOR_LOAD_FAIL",
        "tributary_psf": round(trib_psf, 2),
        "point_load_lb": round(point_lb, 2),
        "true_pass": true_pass,
    }


# =============================================================================
# 3. ACI 318-19/25 CONCRETE & ASHRAE COOLING COIL / GLYCOL VERIFIERS
# =============================================================================

def verify_aci318_development_length(
    f_y_psi: float,
    f_c_psi: float,
    d_b_in: float,
    c_b_in: float,
    k_tr_in: float,
    psi_t: float,
    psi_e: float,
    psi_s: float,
    psi_g: float,
    lam: float,
    claimed_ld_in: float,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """ACI 318-19/25 §25.4.2.4 tension bar l_d with (c_b+K_tr)/d_b <= 2.5, psi_t*psi_e <= 1.7, l_d >= 12 in."""
    conf_ratio = min((c_b_in + k_tr_in) / d_b_in, 2.5)
    psi_te = min(psi_t * psi_e, 1.7)
    ld_raw = (3.0 / 40.0) * (f_y_psi / (lam * math.sqrt(f_c_psi))) * ((psi_te * psi_s * psi_g) / conf_ratio) * d_b_in
    ld_true = max(ld_raw, 12.0)
    ok = abs(claimed_ld_in - ld_true) <= max(0.2, rel_tol * ld_true)
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE82_ACI318_LD_CAP_FAIL",
        "ld_true_in": round(ld_true, 2),
        "ld_claimed_in": claimed_ld_in,
    }


def verify_aci318_punching_shear(
    c1_in: float,
    c2_in: float,
    d_in: float,
    f_c_psi: float,
    alpha_s: float,
    claimed_phi_vc_kips: float,
    lam: float = 1.0,
    phi: float = 0.75,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """ACI 318-19/25 §22.6.5.2 interior column two-way punching shear including size-effect lambda_s."""
    b0 = 2.0 * (c1_in + d_in) + 2.0 * (c2_in + d_in)
    beta = max(c1_in, c2_in) / min(c1_in, c2_in)
    lambda_s = min(1.0, math.sqrt(2.0 / (1.0 + d_in / 10.0)))
    v_c_psi = min(4.0, 2.0 + 4.0 / beta, (alpha_s * d_in) / b0 + 2.0) * lambda_s * lam * math.sqrt(f_c_psi)
    phi_vc_kips = (phi * v_c_psi * b0 * d_in) / 1000.0
    ok = abs(claimed_phi_vc_kips - phi_vc_kips) <= max(1.0, rel_tol * phi_vc_kips)
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE82_ACI318_PUNCHING_LAMBDAS_FAIL",
        "lambda_s": round(lambda_s, 4),
        "phi_Vc_true_kips": round(phi_vc_kips, 2),
        "phi_Vc_claimed_kips": claimed_phi_vc_kips,
    }


def verify_ashrae_cooling_coil_glycol(
    cfm: float,
    delta_t_air_f: float,
    delta_h_btu_lb: float,
    delta_t_w_f: float,
    sg: float,
    cp_btu_lb_f: float,
    claimed_q_tot_btuh: float,
    claimed_gpm: float,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """ASHRAE cooling coil total load (4.5*CFM*dh >= sensible 1.08*CFM*dT) & glycol-corrected GPM."""
    q_sens = 1.08 * cfm * delta_t_air_f
    q_tot = 4.5 * cfm * delta_h_btu_lb
    gpm_true = q_tot / (500.0 * sg * cp_btu_lb_f * delta_t_w_f)
    ok_q = (q_sens <= q_tot + 1e-6) and (abs(claimed_q_tot_btuh - q_tot) <= max(100.0, rel_tol * q_tot))
    ok_gpm = abs(claimed_gpm - gpm_true) <= max(0.2, rel_tol * gpm_true)
    ok = ok_q and ok_gpm
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE82_ASHRAE_COIL_LATENT_GLYCOL_FAIL",
        "Q_sens_btuh": round(q_sens, 1),
        "Q_tot_true_btuh": round(q_tot, 1),
        "SHR": round(q_sens / max(q_tot, 1e-9), 4),
        "GPM_true": round(gpm_true, 2),
    }


# =============================================================================
# 4. UNIFIED ENGINE GUARD & WAVE 82 SELFTEST
# =============================================================================

def run_wave82_mus_datacenter_aci_hvac_guard(
    nec110_spec: dict[str, Any] | None = None,
    dc_alt_spec: dict[str, Any] | None = None,
    floor_spec: dict[str, Any] | None = None,
    ld_spec: dict[str, Any] | None = None,
    punch_spec: dict[str, Any] | None = None,
    coil_spec: dict[str, Any] | None = None,
) -> dict[str, Any]:
    blocking: list[dict[str, Any]] = []
    checks = [
        ("nec110_26", verify_nec_110_26_clearance, nec110_spec),
        ("dc_altitude_cfm", verify_datacenter_cooling_altitude, dc_alt_spec),
        ("datahall_floor", verify_datahall_floor_loading, floor_spec),
        ("aci318_ld", verify_aci318_development_length, ld_spec),
        ("aci318_punching", verify_aci318_punching_shear, punch_spec),
        ("ashrae_coil", verify_ashrae_cooling_coil_glycol, coil_spec),
    ]
    for name, fn, spec in checks:
        if spec is None:
            continue
        res = fn(**spec)
        if not res.get("ok"):
            blocking.append({
                "code": res["code"],
                "detail": f"Wave 82 {name} check failed: {res}",
                "mechanism": f"VERIFIED_MECHANISM: Wave 82 deterministic {name} guard",
            })
    return {"passed": len(blocking) == 0, "blocking_errors": blocking}


def run_wave82_selftest() -> dict[str, Any]:
    # --- A. QuickXplain MUS, Sorted Greedy MCS, Greedy Hitting Set ---
    # Toy monotone oracle: constraint set is consistent iff sum(weights) <= 10
    weights = {"c1": 2, "c2": 6, "c3": 5, "c4": 1, "c5": 2}
    oracle = lambda subset: sum(weights[c] for c in subset) <= 10
    mus = quickxplain(oracle, ["c1", "c2", "c3", "c4", "c5"])
    assert not oracle(mus) and all(oracle([x for x in mus if x != y]) for y in mus), f"Invalid MUS: {mus}"

    mss, mcs = sorted_greedy_mcs(oracle, [], [(0.9, "c2"), (0.8, "c1"), (0.7, "c3"), (0.6, "c4")])
    assert oracle(mss) and "c3" in mcs

    hits = greedy_hitting_set([["A", "B"], ["B", "C"], ["B", "D"]])
    assert hits == ["B"], f"Expected hitting set ['B'], got {hits}"

    # --- B. Clean engineering ground-truth checks ---
    assert verify_nec_110_26_clearance(277.0, 2, 84.0, 7.5, 1200.0, 3.5, True, True)["ok"]
    assert verify_datacenter_cooling_altitude(100.0, 20.0, 5280.0, 19186.0)["ok"]
    assert verify_datahall_floor_loading(3000.0, 24.0, 48.0, 48.0, 36.0, 4, 250.0, 1000.0, True)["ok"]
    assert verify_aci318_development_length(60000.0, 4000.0, 0.625, 2.5, 0.0, 1.0, 1.0, 0.8, 1.0, 1.0, 14.23)["ok"]
    assert verify_aci318_punching_shear(24.0, 24.0, 24.0, 4000.0, 40.0, 670.56)["ok"]
    assert verify_ashrae_cooling_coil_glycol(10000.0, 25.0, 9.0, 10.0, 1.045, 0.875, 405000.0, 88.59)["ok"]

    # --- C. 6 Deterministic Sabotage Catches ---
    sabotages = [
        verify_nec_110_26_clearance(277.0, 3, 96.0, 7.5, 1600.0, 3.0, False, True),           # Cond 1 default + missed dual entrance
        verify_datacenter_cooling_altitude(100.0, 20.0, 5280.0, 15797.0),                     # sea-level 1.08 at 5280 ft (-21.5%)
        verify_datahall_floor_loading(4200.0, 24.0, 48.0, 48.0, 36.0, 4, 250.0, 1000.0, True),# 1050 lb/foot > 1000 lb panel!
        verify_aci318_development_length(60000.0, 4000.0, 0.625, 2.5, 0.0, 1.0, 1.0, 0.8, 1.0, 1.0, 8.89),  # omitted <=2.5 cap (-37.5% UNSAFE)
        verify_aci318_punching_shear(24.0, 24.0, 24.0, 4000.0, 40.0, 874.31),                 # omitted ACI 318-19 lambda_s (+30.4% UNSAFE)
        verify_ashrae_cooling_coil_glycol(10000.0, 25.0, 9.0, 10.0, 1.045, 0.875, 270000.0, 81.00), # sensible-only (-33.3%) + water GPM
    ]
    caught = [s["code"] for s in sabotages if not s["ok"]]
    assert len(caught) == 6, f"Expected 6 Wave 82 sabotage catches, got {caught}"
    return {
        "ok": True,
        "wave": 82,
        "version": "v10.69",
        "sabotage_caught": len(caught),
        "caught_codes": caught,
    }


if __name__ == "__main__":
    print(run_wave82_selftest())
