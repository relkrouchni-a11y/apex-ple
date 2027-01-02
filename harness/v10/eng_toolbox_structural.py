#!/usr/bin/env python3
"""APEX-HERMES v10 (Wave 9) — Structural Engineering Deterministic Toolbox (`eng_toolbox.py` Structural module).

Stdlib-only (Python 3.14-safe) solvers targeting:
- `roof-deck-design` & `roof-deck-review` (Diaphragm shear/gravity zoned optimization O')
- `building-frame-extension` & steel member sizing (AISC 360-22 LRFD/ASD + ASCE 7-22)
- `eor-review-comment-response` (100% EOR comment matrix traceability & closure)

Provides:
1. `load_aisc_shapes(csv_path)`: parses `/opt/harness/data/aisc-shapes.csv` (v15/v16
   header-normalized) with built-in standard W-shape fallback table.
2. `check_aisc_wshape_beam(...)` & `select_lightest_wshape(...)`: AISC 360-22 Ch. F/G
   flexure (LTB Lp/Lr/Cb), web shear, and L/360 & L/240 deflection with 1-2% safety margin.
3. `asce7_load_combos(...)` & `asce7_seismic_base_shear(...)`: LRFD/ASD governing
   envelopes, ELF seismic Cs/V, and diaphragm chord/collector forces.
4. `optimize_roof_deck_zoning(...)`: Uniform vs. Zoned roof deck optimizer enforcing
   both gravity and diaphragm shear gates (`G=1`) while minimizing installed cost (`O'`).
5. `verify_eor_comment_matrix(...)`: deterministic EOR comment closure & sheet-ref audit.

Run self-tests locally:
    python3 wave9_eng_toolbox_structural_v10.py --selftest
"""
from __future__ import annotations

import csv
import itertools
import math
import pathlib
import sys
from typing import Any, Sequence

# ---------------------------------------------------------------------------
# 1. AISC W-Shape Catalog Loader (v15/v16 CSV + Built-In Fallback)
# ---------------------------------------------------------------------------

# Compact AISC W-shape fallback (name: W_lbft, A_in2, d_in, bf_in, tw_in, tf_in, Ix_in4, Zx_in3, Sx_in3, ry_in, rts_in, J_in4, ho_in)
_FALLBACK_WSHAPES: dict[str, dict[str, float]] = {
    "W8X18":  {"W": 18,  "A": 5.26, "d": 8.14,  "bf": 5.25, "tw": 0.230, "tf": 0.330, "Ix": 61.9,   "Zx": 17.0,  "Sx": 15.2,  "ry": 1.23, "rts": 1.44, "J": 0.172, "ho": 7.81},
    "W10X22": {"W": 22,  "A": 6.49, "d": 10.2,  "bf": 5.75, "tw": 0.240, "tf": 0.360, "Ix": 118.0,  "Zx": 26.0,  "Sx": 23.2,  "ry": 1.33, "rts": 1.57, "J": 0.239, "ho": 9.81},
    "W12X26": {"W": 26,  "A": 7.65, "d": 12.2,  "bf": 6.49, "tw": 0.230, "tf": 0.380, "Ix": 204.0,  "Zx": 37.2,  "Sx": 33.4,  "ry": 1.51, "rts": 1.77, "J": 0.300, "ho": 11.8},
    "W14X30": {"W": 30,  "A": 8.85, "d": 13.8,  "bf": 6.73, "tw": 0.270, "tf": 0.385, "Ix": 291.0,  "Zx": 47.3,  "Sx": 42.0,  "ry": 1.49, "rts": 1.78, "J": 0.380, "ho": 13.5},
    "W16X31": {"W": 31,  "A": 9.13, "d": 15.9,  "bf": 5.53, "tw": 0.275, "tf": 0.440, "Ix": 375.0,  "Zx": 54.0,  "Sx": 47.2,  "ry": 1.17, "rts": 1.42, "J": 0.461, "ho": 15.4},
    "W16X40": {"W": 40,  "A": 11.8, "d": 16.0,  "bf": 7.00, "tw": 0.305, "tf": 0.505, "Ix": 518.0,  "Zx": 73.0,  "Sx": 64.7,  "ry": 1.57, "rts": 1.86, "J": 0.794, "ho": 15.5},
    "W18X35": {"W": 35,  "A": 10.3, "d": 17.7,  "bf": 6.00, "tw": 0.300, "tf": 0.425, "Ix": 510.0,  "Zx": 66.5,  "Sx": 57.6,  "ry": 1.22, "rts": 1.51, "J": 0.506, "ho": 17.3},
    "W18X50": {"W": 50,  "A": 14.7, "d": 18.0,  "bf": 7.50, "tw": 0.355, "tf": 0.570, "Ix": 800.0,  "Zx": 101.0, "Sx": 88.9,  "ry": 1.65, "rts": 1.98, "J": 1.24,  "ho": 17.4},
    "W21X44": {"W": 44,  "A": 13.0, "d": 20.7,  "bf": 6.50, "tw": 0.350, "tf": 0.450, "Ix": 843.0,  "Zx": 95.4,  "Sx": 81.6,  "ry": 1.26, "rts": 1.60, "J": 0.770, "ho": 20.2},
    "W21X62": {"W": 62,  "A": 18.3, "d": 21.0,  "bf": 8.24, "tw": 0.400, "tf": 0.615, "Ix": 1330.0, "Zx": 144.0, "Sx": 127.0, "ry": 1.77, "rts": 2.15, "J": 1.83,  "ho": 20.4},
    "W24X55": {"W": 55,  "A": 16.2, "d": 23.6,  "bf": 7.01, "tw": 0.395, "tf": 0.505, "Ix": 1350.0, "Zx": 134.0, "Sx": 114.0, "ry": 1.34, "rts": 1.73, "J": 1.18,  "ho": 23.1},
    "W24X76": {"W": 76,  "A": 22.4, "d": 23.9,  "bf": 8.99, "tw": 0.440, "tf": 0.680, "Ix": 2100.0, "Zx": 200.0, "Sx": 176.0, "ry": 1.92, "rts": 2.34, "J": 2.68,  "ho": 23.2},
    "W27X84": {"W": 84,  "A": 24.8, "d": 26.7,  "bf": 9.96, "tw": 0.460, "tf": 0.640, "Ix": 2850.0, "Zx": 244.0, "Sx": 213.0, "ry": 2.07, "rts": 2.57, "J": 2.81,  "ho": 26.1},
    "W30X99": {"W": 99,  "A": 29.1, "d": 29.7,  "bf": 10.5, "tw": 0.520, "tf": 0.670, "Ix": 3990.0, "Zx": 312.0, "Sx": 269.0, "ry": 2.10, "rts": 2.66, "J": 3.77,  "ho": 29.0},
    "W36X135":{"W": 135, "A": 39.7, "d": 35.6,  "bf": 12.0, "tw": 0.600, "tf": 0.790, "Ix": 7800.0, "Zx": 509.0, "Sx": 439.0, "ry": 2.38, "rts": 3.04, "J": 7.00,  "ho": 34.8},
}


def _f(row: dict[str, str], *keys: str, default: float = 0.0) -> float:
    for k in keys:
        v = row.get(k, "").strip()
        if v and v not in ("-", "–", "N/A"):
            try:
                return float(v)
            except ValueError:
                continue
    return default


def load_aisc_shapes(
    csv_path: str | pathlib.Path = "/opt/harness/data/aisc-shapes.csv",
    type_prefix: str = "W",
) -> dict[str, dict[str, float]]:
    """Loads AISC shapes CSV (v15/v16) into a normalized dict; falls back if absent."""
    p = pathlib.Path(csv_path)
    if not p.is_file() or p.stat().st_size == 0:
        return {k: dict(v) for k, v in _FALLBACK_WSHAPES.items() if k.startswith(type_prefix.upper())}

    shapes: dict[str, dict[str, float]] = {}
    with p.open("r", encoding="utf-8-sig", errors="replace") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            label = (row.get("AISC_Manual_Label") or row.get("EDI_Std_Nomenclature") or "").strip().upper()
            if not label or not label.startswith(type_prefix.upper()):
                continue
            d = _f(row, "d")
            tf = _f(row, "tf")
            shapes[label] = {
                "W": _f(row, "W"),
                "A": _f(row, "A"),
                "d": d,
                "bf": _f(row, "bf"),
                "tw": _f(row, "tw"),
                "tf": tf,
                "Ix": _f(row, "Ix"),
                "Zx": _f(row, "Zx"),
                "Sx": _f(row, "Sx"),
                "ry": _f(row, "ry"),
                "rts": _f(row, "rts", default=max(_f(row, "ry") * 1.18, 0.1)),
                "J": _f(row, "J"),
                "ho": _f(row, "ho", default=max(d - tf, 0.1)),
            }
    return shapes or {k: dict(v) for k, v in _FALLBACK_WSHAPES.items()}


# ---------------------------------------------------------------------------
# 2. AISC 360-22 Flexure (LTB), Shear & Deflection Checker
# ---------------------------------------------------------------------------

def check_aisc_wshape_beam(
    shape_props: dict[str, float],
    mu_kip_ft: float,
    vu_kip: float,
    span_ft: float,
    lb_ft: float = 0.0,
    w_ll_klf: float = 0.0,
    w_tl_klf: float = 0.0,
    fy_ksi: float = 50.0,
    e_ksi: float = 29000.0,
    cb: float = 1.0,
    method: str = "LRFD",
    ll_deflect_ratio: float = 360.0,
    tl_deflect_ratio: float = 240.0,
    rel_margin: float = 0.015,
) -> dict[str, Any]:
    """AISC 360-22 Ch. F2 (flexure + LTB), Ch. G2 (shear), and service deflection check."""
    zx, sx, ix = shape_props["Zx"], shape_props["Sx"], shape_props["Ix"]
    d, tw, ry, rts, j_val, ho = (
        shape_props["d"], shape_props["tw"], shape_props["ry"],
        shape_props["rts"], shape_props["J"], shape_props["ho"],
    )
    mp_kin = fy_ksi * zx
    lp_in = 1.76 * ry * math.sqrt(e_ksi / fy_ksi)
    jc_sxho = (j_val * 1.0) / max(sx * ho, 1e-9)
    term = math.sqrt(jc_sxho ** 2 + 6.76 * (0.7 * fy_ksi / e_ksi) ** 2)
    lr_in = 1.95 * rts * (e_ksi / (0.7 * fy_ksi)) * math.sqrt(jc_sxho + term)
    lb_in = lb_ft * 12.0

    if lb_in <= lp_in:
        mn_kin = mp_kin
        ltb_zone = "plastic"
    elif lb_in <= lr_in:
        mn_kin = min(mp_kin, cb * (mp_kin - (mp_kin - 0.7 * fy_ksi * sx) * ((lb_in - lp_in) / max(lr_in - lp_in, 1e-9))))
        ltb_zone = "inelastic_ltb"
    else:
        fcr = (cb * (math.pi ** 2) * e_ksi / ((lb_in / rts) ** 2)) * math.sqrt(
            1.0 + 0.078 * jc_sxho * ((lb_in / rts) ** 2)
        )
        mn_kin = min(mp_kin, fcr * sx)
        ltb_zone = "elastic_ltb"

    mn_kft = mn_kin / 12.0
    vn_kip = 0.6 * fy_ksi * (d * tw) * 1.0  # Cv1 = 1.0 for rolled W-shapes meeting h/tw <= 2.24*sqrt(E/Fy)

    if method.upper() == "LRFD":
        m_cap = 0.90 * mn_kft
        v_cap = 1.00 * vn_kip
    else:
        m_cap = mn_kft / 1.67
        v_cap = vn_kip / 1.50

    dcr_m = mu_kip_ft / max(m_cap, 1e-9)
    dcr_v = vu_kip / max(v_cap, 1e-9)

    span_in = span_ft * 12.0
    # Deflection for simply supported UDL: 5 * w * L^4 / (384 * E * Ix), w in kip/in
    defl_ll = (5.0 * (w_ll_klf / 12.0) * (span_in ** 4)) / (384.0 * e_ksi * max(ix, 1e-9)) if w_ll_klf > 0 else 0.0
    defl_tl = (5.0 * (w_tl_klf / 12.0) * (span_in ** 4)) / (384.0 * e_ksi * max(ix, 1e-9)) if w_tl_klf > 0 else 0.0
    lim_ll = span_in / ll_deflect_ratio
    lim_tl = span_in / tl_deflect_ratio
    dcr_ll = defl_ll / max(lim_ll, 1e-9)
    dcr_tl = defl_tl / max(lim_tl, 1e-9)

    max_dcr = max(dcr_m, dcr_v, dcr_ll, dcr_tl)
    return {
        "pass": max_dcr <= (1.0 - rel_margin),
        "max_dcr": round(max_dcr, 4),
        "dcr_flexure": round(dcr_m, 4),
        "dcr_shear": round(dcr_v, 4),
        "dcr_defl_ll": round(dcr_ll, 4),
        "dcr_defl_tl": round(dcr_tl, 4),
        "m_cap_kip_ft": round(m_cap, 2),
        "v_cap_kip": round(v_cap, 2),
        "ltb_zone": ltb_zone,
        "Lp_ft": round(lp_in / 12.0, 2),
        "Lr_ft": round(lr_in / 12.0, 2),
    }


def select_lightest_wshape(
    mu_kip_ft: float,
    vu_kip: float,
    span_ft: float,
    lb_ft: float = 0.0,
    w_ll_klf: float = 0.0,
    w_tl_klf: float = 0.0,
    max_depth_in: float | None = None,
    csv_path: str | pathlib.Path = "/opt/harness/data/aisc-shapes.csv",
    rel_margin: float = 0.015,
) -> dict[str, Any]:
    """Feasible-First lightest-weight (`lb/ft`) AISC W-shape selector."""
    shapes = load_aisc_shapes(csv_path, type_prefix="W")
    passing = []
    for name, props in shapes.items():
        if max_depth_in is not None and props["d"] > max_depth_in + 1e-6:
            continue
        chk = check_aisc_wshape_beam(
            props, mu_kip_ft, vu_kip, span_ft, lb_ft=lb_ft,
            w_ll_klf=w_ll_klf, w_tl_klf=w_tl_klf, rel_margin=rel_margin,
        )
        if chk["pass"]:
            passing.append({"shape": name, "weight_plf": props["W"], "depth_in": props["d"], **chk})
    if not passing:
        return {"feasible": False, "best": None}
    passing.sort(key=lambda r: (r["weight_plf"], r["depth_in"]))
    return {"feasible": True, "best": passing[0], "top_3": passing[:3]}


# ---------------------------------------------------------------------------
# 3. ASCE 7-22 Load Combinations & Seismic ELF
# ---------------------------------------------------------------------------

def asce7_load_combos(D: float, L: float = 0.0, Lr: float = 0.0, W: float = 0.0, E: float = 0.0) -> dict[str, Any]:
    """Returns governing ASCE 7-22 LRFD and ASD load combinations."""
    lrfd = {
        "LRFD_1_1.4D": 1.4 * D,
        "LRFD_2_1.2D+1.6L+0.5Lr": 1.2 * D + 1.6 * L + 0.5 * Lr,
        "LRFD_3_1.2D+1.6Lr+L": 1.2 * D + 1.6 * Lr + 1.0 * L,
        "LRFD_4_1.2D+1.0W+L+0.5Lr": 1.2 * D + 1.0 * W + 1.0 * L + 0.5 * Lr,
        "LRFD_5_1.2D+1.0E+L": 1.2 * D + 1.0 * E + 1.0 * L,
        "LRFD_6_0.9D+1.0W": 0.9 * D + 1.0 * W,
        "LRFD_7_0.9D+1.0E": 0.9 * D + 1.0 * E,
    }
    gov_k = max(lrfd, key=lambda k: abs(lrfd[k]))
    return {"governing_lrfd": gov_k, "governing_value": round(lrfd[gov_k], 4), "all_lrfd": {k: round(v, 4) for k, v in lrfd.items()}}


def asce7_seismic_base_shear(
    W_kips: float, Sds: float, Sd1: float, T_sec: float, R: float, Ie: float = 1.0, TL_sec: float = 8.0
) -> dict[str, float]:
    """ASCE 7-22 Section 12.8.1 Equivalent Lateral Force (ELF) base shear V = Cs * W."""
    cs_raw = Sds / (R / Ie)
    cs_max = (Sd1 / (max(T_sec, 1e-6) * (R / Ie))) if T_sec <= TL_sec else (Sd1 * TL_sec / ((T_sec ** 2) * (R / Ie)))
    cs_min = max(0.044 * Sds * Ie, 0.01)
    cs = max(cs_min, min(cs_raw, cs_max))
    return {"Cs": round(cs, 5), "V_kips": round(cs * W_kips, 3), "Cs_max": round(cs_max, 5), "Cs_min": round(cs_min, 5)}


# ---------------------------------------------------------------------------
# 4. Roof Deck Diaphragm Zoned Optimizer (Uniform vs. Zoned O')
# ---------------------------------------------------------------------------

def optimize_roof_deck_zoning(
    zones: Sequence[dict[str, float]],
    deck_catalog: Sequence[dict[str, Any]],
    max_types: int = 2,
    rel_margin: float = 0.015,
) -> dict[str, Any]:
    """Exact global optimizer for zoned roof deck schedules (gravity + diaphragm shear).

    Each zone: `{"id": str, "area_sf": float, "shear_plf": float, "gravity_psf": float}`.
    Each catalog item: `{"id": str, "shear_cap_plf": float, "grav_cap_psf": float, "cost_psf": float}`.
    """
    n_z, n_c = len(zones), len(deck_catalog)
    feas: list[list[bool]] = []
    for z in zones:
        row = []
        for c in deck_catalog:
            ms = (c["shear_cap_plf"] - z["shear_plf"]) / max(c["shear_cap_plf"], 1e-9)
            mg = (c["grav_cap_psf"] - z["gravity_psf"]) / max(c["grav_cap_psf"], 1e-9)
            row.append(ms >= rel_margin and mg >= rel_margin)
        feas.append(row)

    def _solve_k(k_lim: int) -> dict[str, Any] | None:
        best_cost = float("inf")
        best_assign: list[int] | None = None
        for sub in itertools.combinations(range(n_c), min(k_lim, n_c)):
            cost = 0.0
            assign = []
            ok = True
            for i in range(n_z):
                cands = [k for k in sub if feas[i][k]]
                if not cands:
                    ok = False
                    break
                bk = min(cands, key=lambda k: deck_catalog[k]["cost_psf"])
                assign.append(bk)
                cost += zones[i]["area_sf"] * deck_catalog[bk]["cost_psf"]
            if ok and cost < best_cost:
                best_cost = cost
                best_assign = assign
        if best_assign is None:
            return None
        return {
            "total_cost_usd": round(best_cost, 2),
            "assignment": {zones[i]["id"]: deck_catalog[best_assign[i]]["id"] for i in range(n_z)},
            "distinct_types": len({deck_catalog[k]["id"] for k in best_assign}),
        }

    unif = _solve_k(1)
    zoned = _solve_k(max_types)
    savings_pct = (
        round(100.0 * (unif["total_cost_usd"] - zoned["total_cost_usd"]) / unif["total_cost_usd"], 2)
        if unif and zoned and unif["total_cost_usd"] > 0
        else 0.0
    )
    return {"uniform": unif, "zoned": zoned, "savings_pct": savings_pct}


# ---------------------------------------------------------------------------
# 5. EOR Review Comment Matrix Closure Audit
# ---------------------------------------------------------------------------

def verify_eor_comment_matrix(
    required_ids: Sequence[str], responses: Sequence[dict[str, str]]
) -> dict[str, Any]:
    """Verifies 100% EOR comment closure, valid disposition status, and non-empty sheet/calc refs."""
    valid_statuses = {"resolved", "incorporated", "clarified", "closed", "accepted"}
    by_id = {str(r.get("id", "")).strip(): r for r in responses}
    missing = [cid for cid in required_ids if cid not in by_id]
    incomplete = []
    for cid in required_ids:
        r = by_id.get(cid)
        if not r:
            continue
        st = str(r.get("status", "")).strip().lower()
        ref = str(r.get("ref", "")).strip()
        txt = str(r.get("response", "")).strip()
        if st not in valid_statuses or not ref or len(txt) < 10 or "tbd" in txt.lower():
            incomplete.append(cid)
    return {"pass": not missing and not incomplete, "missing_ids": missing, "incomplete_ids": incomplete}


# ---------------------------------------------------------------------------
# Self-Test Suite (--selftest)
# ---------------------------------------------------------------------------

def _run_selftest() -> None:
    # 1. Select lightest W-shape for 30ft beam, Mu=220 kip-ft, Vu=32 kip, Lb=6ft, wLL=0.8 klf, wTL=1.4 klf
    sel = select_lightest_wshape(mu_kip_ft=220.0, vu_kip=32.0, span_ft=30.0, lb_ft=6.0, w_ll_klf=0.8, w_tl_klf=1.4)
    assert sel["feasible"] and sel["best"]["max_dcr"] <= 0.985, sel

    # 2. ASCE 7-22 ELF seismic base shear
    seis = asce7_seismic_base_shear(W_kips=2000.0, Sds=0.85, Sd1=0.45, T_sec=0.6, R=6.0, Ie=1.25)
    assert 200.0 < seis["V_kips"] < 400.0, seis

    # 3. Roof deck zoning saves cost vs uniform while meeting gravity + diaphragm shear
    zones = [
        {"id": "Perimeter_N", "area_sf": 4000, "shear_plf": 420, "gravity_psf": 45},
        {"id": "Interior",    "area_sf": 12000, "shear_plf": 160, "gravity_psf": 45},
        {"id": "Perimeter_S", "area_sf": 4000, "shear_plf": 410, "gravity_psf": 45},
    ]
    cat = [
        {"id": "22ga_36/4", "shear_cap_plf": 200, "grav_cap_psf": 55, "cost_psf": 2.15},
        {"id": "20ga_36/7", "shear_cap_plf": 460, "grav_cap_psf": 75, "cost_psf": 3.10},
    ]
    opt = optimize_roof_deck_zoning(zones, cat, max_types=2)
    assert opt["zoned"] and opt["uniform"] and opt["savings_pct"] > 15.0, opt

    # 4. EOR matrix closure
    eor = verify_eor_comment_matrix(["EOR-1", "EOR-2"], [
        {"id": "EOR-1", "status": "Incorporated", "ref": "S201", "response": "Updated diaphragm fastener schedule to 36/7 at perimeter."},
        {"id": "EOR-2", "status": "Clarified", "ref": "Calc p.4", "response": "Confirmed drift ratio 0.008 < 0.015 per ASCE 7 Table 12.12-1."},
    ])
    assert eor["pass"] is True, eor
    print(f"ALL WAVE 9 SELFTESTS PASSED (W-shape={sel['best']['shape']} DCR={sel['best']['max_dcr']}, Deck savings={opt['savings_pct']}%).")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _run_selftest()
    else:
        print("Use --selftest to run Wave 9 verification suite.")
