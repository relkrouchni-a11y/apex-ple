"""APEX-HERMES v10.68 — Wave 81 Module:
Uncertainty-Driven Test-Time Compute Allocation (Beta-Mixture E-Process / Partial Routing /
Latency-Aware Adaptive Best-of-N) + BIM/CAD Cross-Artifact Geometric Consistency
(IFC4 IfcAxis2Placement3D & IfcLocalPlacement, DXF $INSUNITS + Bulge LWPOLYLINE Area,
IFC/DXF/XLSX Reconciliation) + Deterministic Verifiers (AISC 360-22 J2 Fillet Welds & Base Metal,
Joukowsky Korteweg Water Hammer & ANSI/HI 9.6.1 NPSHa, NEC 2023 Art. 310.15 Ampacity Derating).

Strictly non-Kaggle primary sources:
- Sequential Stopping Rules: arXiv:2612.04034v1 (Dec 2026) — Beta-Mixture test supermartingale
- Timeout Cascades: arXiv:2611.24324v1 (Nov 2026) — wall-clock small->large escalation
- Partial Routing: arXiv:2611.33402v1 (Nov 2026) — trace-tuned subtask delegation
- Latency-Aware Adaptive BoN: arXiv:2611.07453v1 (Nov 2026) — Predicted-Beta closed-form EI
- buildingSMART IFC4 / IFC4.3 IfcAxis2Placement3D & IfcLocalPlacement, ezdxf 1.4.5
- ANSI/AISC 360-22 Ch. J2/J4, ANSI/HI 9.6.1-2024, NFPA 70 (NEC 2023) Art. 310.15 & 110.14(C)
"""

from __future__ import annotations

import math
from typing import Any


# =============================================================================
# 1. UNCERTAINTY-DRIVEN TEST-TIME COMPUTE ALLOCATION
# =============================================================================

def log_beta_mixture_evalue(n_lead: int, n_run: int, steps: int = 128) -> float:
    """Anytime-valid log(E_m^Beta) for decisive votes (arXiv:2612.04034v1) via composite Simpson."""
    m = n_lead + n_run
    if m <= 0:
        return 0.0
    a, b = 0.5, 1.0 - 1e-12
    h = (b - a) / steps
    log_terms: list[float] = []
    for i in range(steps + 1):
        p = a + i * h
        w = 1.0 if (i == 0 or i == steps) else (4.0 if i % 2 == 1 else 2.0)
        log_terms.append(math.log(w) + n_lead * math.log(p) + n_run * math.log(1.0 - p))
    mx = max(log_terms)
    log_int = math.log(h / 3.0) + mx + math.log(sum(math.exp(t - mx) for t in log_terms))
    return math.log(2.0) + log_int + m * math.log(2.0)


class BetaMixtureStopper:
    """Anytime-valid sequential stopping with Type I <= eps (Ville's inequality)."""

    def __init__(self, eps: float = 0.05) -> None:
        self.eps = eps
        self.log_thresh = math.log(1.0 / eps)
        self.counts: dict[str, int] = {}

    def observe(self, key: str) -> tuple[bool, float]:
        self.counts[key] = self.counts.get(key, 0) + 1
        ordered = sorted(self.counts.values(), reverse=True)
        n_lead = ordered[0]
        n_run = ordered[1] if len(ordered) > 1 else 0
        log_e = log_beta_mixture_evalue(n_lead, n_run)
        return (log_e >= self.log_thresh), log_e


def compile_partial_routing_policy(
    subtask_stats: dict[str, dict[str, Any]],
    delta: float = 0.75,
    rho: float = 0.5,
    tau: float = 0.15,
) -> dict[str, str]:
    """Trace-tuned subtask delegation compiler (arXiv:2611.33402v1): D_k = delta*Sav - (1-delta)*Risk."""
    policy: dict[str, str] = {}
    for k, st in subtask_stats.items():
        if st.get("is_coordination", False):
            policy[k] = "keep"
            continue
        pairs = st.get("pairs", [])
        if st.get("low_confidence", False) or len(pairs) < 2:
            policy[k] = "conditional"
            continue
        sav = 1.0 - (st["c_worker"] / max(st["c_lead"], 1e-12))
        diffs = [ql - qw for ql, qw in pairs]
        g_bar = max(0.0, sum(diffs) / len(diffs))
        g_max = max(0.0, max(diffs))
        risk = (1.0 - rho) * g_bar + rho * g_max
        score = delta * sav - (1.0 - delta) * risk
        if score >= tau:
            policy[k] = "delegate"
        elif score <= -tau:
            policy[k] = "keep"
        else:
            policy[k] = "conditional"
    return policy


def expected_ei_beta(a: float, b: float, n2: int) -> float:
    """Closed-form Predicted-Beta EI (arXiv:2611.07453v1) in log-space."""
    ab = a + b
    mean_u = a / ab
    log_prod = sum(math.log((a + j) / (ab + j)) for j in range(n2 + 1))
    return (n2 / (n2 + 1.0)) - mean_u + math.exp(log_prod) / (n2 + 1.0)


def stage2_adaptive_bon_n2(
    u_mean: float,
    u_var: float,
    t1: float,
    n1: int,
    candidate_n2: list[int],
    lam_gen: float,
    lam_lat: float,
) -> int:
    """Latency-aware Stage-2 Best-of-N batch selector (linear latency predictor t2 = t1 * n2 / n1)."""
    u_m = min(max(u_mean, 1e-6), 1.0 - 1e-6)
    max_v = u_m * (1.0 - u_m)
    ab = max(max_v / max(u_var, 1e-12) - 1.0, 1e-3)
    a, b = u_m * ab, (1.0 - u_m) * ab
    best_n2, best_gain = 0, 0.0
    for n2 in candidate_n2:
        t2_hat = t1 * (n2 / max(n1, 1))
        gain = expected_ei_beta(a, b, n2) - lam_gen * n2 - lam_lat * t2_hat
        if gain > best_gain:
            best_gain = gain
            best_n2 = n2
    return best_n2


# =============================================================================
# 2. BIM / CAD CROSS-ARTIFACT GEOMETRIC CONSISTENCY (IFC4, DXF, XLSX)
# =============================================================================

_INSUNITS_TO_METERS: dict[int, float] = {
    1: 0.0254,       # Inches
    2: 0.3048,       # Feet
    4: 0.001,        # Millimeters
    5: 0.01,         # Centimeters
    6: 1.0,          # Meters
    7: 1000.0,       # Kilometers
    21: 1200.0 / 3937.0,  # US Survey Feet
}

_IFC_PREFIX_SCALE: dict[str | None, float] = {
    "MILLI": 1e-3,
    "CENTI": 1e-2,
    None: 1.0,
    "KILO": 1e3,
}


def _vec_norm(v: tuple[float, float, float]) -> float:
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _vec_cross(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _vec_dot(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def build_ifc_axis2placement3d_matrix(
    location: tuple[float, float, float],
    axis: tuple[float, float, float] | None = None,
    ref_direction: tuple[float, float, float] | None = None,
    eps: float = 1e-12,
) -> list[list[float]]:
    """IFC4/4.3 IfcBuildAxes orthonormal right-handed 4x4 transform with WHERE rules."""
    if (axis is None) ^ (ref_direction is None):
        raise ValueError("AxisAndRefDirProvision violated: Axis and RefDirection must both be provided or both omitted")
    if axis is None and ref_direction is None:
        x_hat, y_hat, z_hat = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
    else:
        assert axis is not None and ref_direction is not None
        nz, nr = _vec_norm(axis), _vec_norm(ref_direction)
        if nz <= eps or nr <= eps:
            raise ValueError("Zero-length Axis or RefDirection")
        z_hat = (axis[0] / nz, axis[1] / nz, axis[2] / nz)
        r_hat = (ref_direction[0] / nr, ref_direction[1] / nr, ref_direction[2] / nr)
        if _vec_norm(_vec_cross(z_hat, r_hat)) <= eps:
            raise ValueError("AxisToRefDirPosition violated: Axis and RefDirection are collinear")
        dot_rz = _vec_dot(r_hat, z_hat)
        x_raw = (r_hat[0] - dot_rz * z_hat[0], r_hat[1] - dot_rz * z_hat[1], r_hat[2] - dot_rz * z_hat[2])
        nx = _vec_norm(x_raw)
        x_hat = (x_raw[0] / nx, x_raw[1] / nx, x_raw[2] / nx)
        y_raw = _vec_cross(z_hat, x_hat)
        ny = _vec_norm(y_raw)
        y_hat = (y_raw[0] / ny, y_raw[1] / ny, y_raw[2] / ny)
    return [
        [x_hat[0], y_hat[0], z_hat[0], location[0]],
        [x_hat[1], y_hat[1], z_hat[1], location[1]],
        [x_hat[2], y_hat[2], z_hat[2], location[2]],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _mat4_mul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def verify_ifc_local_placement_chain(
    nodes: dict[str, dict[str, Any]],
    leaf_id: str,
    claimed_world_xyz_m: tuple[float, float, float],
    si_prefix: str | None = "MILLI",
    abs_tol_m: float = 0.002,
) -> dict[str, Any]:
    """Resolves parent->child IfcLocalPlacement chain with cycle detection and SI scale conversion."""
    chain: list[str] = []
    seen: set[str] = set()
    cur: str | None = leaf_id
    while cur is not None:
        if cur in seen:
            return {"ok": False, "code": "WAVE81_IFC_PLACEMENT_CYCLE_FAIL", "detail": f"Cycle at {cur}"}
        seen.add(cur)
        chain.append(cur)
        cur = nodes[cur].get("parent")
    chain.reverse()

    mat = [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
    for nid in chain:
        nd = nodes[nid]
        local_m = build_ifc_axis2placement3d_matrix(
            tuple(nd["location"]),
            tuple(nd["axis"]) if nd.get("axis") is not None else None,
            tuple(nd["ref_dir"]) if nd.get("ref_dir") is not None else None,
        )
        mat = _mat4_mul(mat, local_m)

    scale = _IFC_PREFIX_SCALE.get(si_prefix, 1.0)
    world_xyz_m = (mat[0][3] * scale, mat[1][3] * scale, mat[2][3] * scale)
    max_err = max(abs(world_xyz_m[i] - claimed_world_xyz_m[i]) for i in range(3))
    ok = max_err <= abs_tol_m
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE81_IFC_LOCAL_PLACEMENT_SCALE_FAIL",
        "world_xyz_m": tuple(round(v, 6) for v in world_xyz_m),
        "claimed_world_xyz_m": claimed_world_xyz_m,
        "max_err_m": round(max_err, 6),
    }


def verify_dxf_lwpolyline_area(
    vertices_xyb: list[tuple[float, float, float]],
    insunits: int,
    claimed_area_m2: float,
    rel_tol: float = 0.005,
    abs_tol_m2: float = 0.01,
) -> dict[str, Any]:
    """Exact closed LWPOLYLINE area (shoelace + bulge circular segments) normalized via $INSUNITS."""
    if insunits == 0 or insunits not in _INSUNITS_TO_METERS:
        return {"ok": False, "code": "WAVE81_DXF_INSUNITS_UNITLESS_FAIL", "detail": f"Invalid $INSUNITS={insunits}"}
    n = len(vertices_xyb)
    if n < 3:
        return {"ok": False, "code": "WAVE81_DXF_POLYLINE_DEGENERATE_FAIL", "detail": "Need >= 3 vertices"}
    shoelace = 0.0
    arc_sum = 0.0
    for i in range(n):
        x1, y1, b = vertices_xyb[i]
        x2, y2, _ = vertices_xyb[(i + 1) % n]
        shoelace += (x1 * y2 - x2 * y1)
        if abs(b) > 1e-12:
            chord = math.hypot(x2 - x1, y2 - y1)
            theta = 4.0 * math.atan(b)
            r = chord / (2.0 * math.sin(abs(theta) / 2.0))
            arc_sum += 0.5 * (r * r) * (theta - math.sin(theta))
    area_raw = abs(0.5 * shoelace + arc_sum)
    scale = _INSUNITS_TO_METERS[insunits]
    area_m2 = area_raw * (scale * scale)
    tol = max(abs_tol_m2, rel_tol * max(abs(area_m2), abs(claimed_area_m2)))
    ok = abs(area_m2 - claimed_area_m2) <= tol
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE81_DXF_BULGE_AREA_FAIL",
        "area_m2_true": round(area_m2, 6),
        "area_m2_claimed": claimed_area_m2,
    }


def reconcile_cross_artifact_metric(
    ifc_val: float,
    dxf_or_xlsx_val: float,
    abs_tol: float = 0.01,
    rel_tol: float = 0.01,
) -> dict[str, Any]:
    """Detects cross-artifact drift & diagnoses canonical unit-conversion ratios (mm/m, ft/m, ft2/m2)."""
    tol = max(abs_tol, rel_tol * max(abs(ifc_val), abs(dxf_or_xlsx_val)))
    diff = abs(ifc_val - dxf_or_xlsx_val)
    if diff <= tol:
        return {"ok": True, "code": "OK", "diff": round(diff, 6)}
    ratio = dxf_or_xlsx_val / ifc_val if abs(ifc_val) > 1e-12 else float("inf")
    unit_hints = {1000.0: "mm/m", 0.001: "m/mm", 3.28084: "ft/m", 0.3048: "m/ft", 10.7639: "ft2/m2"}
    detected_hint = next((lbl for r0, lbl in unit_hints.items() if abs(ratio - r0) / r0 <= 0.02), None)
    return {
        "ok": False,
        "code": "WAVE81_CROSS_ARTIFACT_RECONCILE_FAIL",
        "diff": round(diff, 6),
        "ratio": round(ratio, 5),
        "unit_hint": detected_hint,
    }


# =============================================================================
# 3. AISC 360-22 J2 WELDS, JOUKOWSKY/NPSHa, NEC 2023 ART. 310.15 DERATING
# =============================================================================

def verify_aisc_fillet_weld_j2(
    leg_w_in: float,
    f_exx_ksi: float,
    theta_deg: float,
    length_in: float,
    n_lines: int,
    base_t_in: float,
    base_fy_ksi: float,
    base_fu_ksi: float,
    claimed_phi_rn_kip: float,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """AISC 360-22 §J2.4 fillet weld (0.707*w, directional factor) + §J4.2 base metal yield/rupture."""
    t_e = 0.707 * leg_w_in
    k_dir = 1.0 + 0.50 * (math.sin(math.radians(theta_deg)) ** 1.5)
    f_nw = 0.60 * f_exx_ksi * k_dir
    phi_rn_weld = 0.75 * f_nw * t_e * length_in * n_lines
    a_gv = base_t_in * length_in
    phi_rn_yield = 1.00 * 0.60 * base_fy_ksi * a_gv
    phi_rn_rupture = 0.75 * 0.60 * base_fu_ksi * a_gv
    governing = min(phi_rn_weld, phi_rn_yield, phi_rn_rupture)
    ok = abs(claimed_phi_rn_kip - governing) <= max(0.05, rel_tol * governing)
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE81_AISC_J2_FILLET_WELD_FAIL",
        "phi_Rn_weld": round(phi_rn_weld, 4),
        "phi_Rn_yield": round(phi_rn_yield, 4),
        "phi_Rn_rupture": round(phi_rn_rupture, 4),
        "governing_kip": round(governing, 4),
        "claimed_kip": claimed_phi_rn_kip,
    }


def verify_joukowsky_korteweg_surge(
    rho: float,
    k_bulk_pa: float,
    e_pipe_pa: float,
    diameter_m: float,
    thickness_m: float,
    delta_v_ms: float,
    claimed_delta_p_kpa: float,
    c1_restraint: float = 1.0,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """Joukowsky surge with Korteweg elastic-pipe wave speed a = sqrt(K/rho)/sqrt(1 + c1*(K/E)*(D/t))."""
    a_rigid = math.sqrt(k_bulk_pa / rho)
    a_elastic = a_rigid / math.sqrt(1.0 + c1_restraint * (k_bulk_pa / e_pipe_pa) * (diameter_m / thickness_m))
    delta_p_kpa = (rho * a_elastic * delta_v_ms) / 1000.0
    ok = abs(claimed_delta_p_kpa - delta_p_kpa) <= max(1.0, rel_tol * delta_p_kpa)
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE81_JOUKOWSKY_ELASTIC_WAVE_FAIL",
        "a_elastic_ms": round(a_elastic, 2),
        "delta_P_kPa_true": round(delta_p_kpa, 2),
        "delta_P_kPa_claimed": claimed_delta_p_kpa,
    }


def verify_pump_npsha(
    p_surface_abs_pa: float,
    p_vapor_abs_pa: float,
    rho: float,
    z_s_m: float,
    h_f_m: float,
    claimed_npsha_m: float,
    g: float = 9.80665,
    abs_tol_m: float = 0.05,
) -> dict[str, Any]:
    """ANSI/HI 9.6.1-2024 NPSHa = (P_abs - P_v)/(rho*g) + z_s - h_f (z_s < 0 for suction lift)."""
    gamma = rho * g
    npsha_true = (p_surface_abs_pa - p_vapor_abs_pa) / gamma + z_s_m - h_f_m
    ok = abs(claimed_npsha_m - npsha_true) <= abs_tol_m
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE81_PUMP_NPSHA_SUCTION_SIGN_FAIL",
        "NPSHa_true_m": round(npsha_true, 4),
        "NPSHa_claimed_m": claimed_npsha_m,
    }


def verify_nec310_ampacity_derating(
    i_90c_a: float,
    i_term_cap_a: float,
    f_temp_90c: float,
    f_ccc: float,
    claimed_i_final_a: float,
    abs_tol_a: float = 0.5,
) -> dict[str, Any]:
    """NEC 2023 Art. 310.15 + 110.14(C): derate from 90C column, then cap at 75C/60C terminal rating."""
    i_derated = i_90c_a * f_temp_90c * f_ccc
    i_final = min(i_derated, i_term_cap_a)
    ok = abs(claimed_i_final_a - i_final) <= abs_tol_a
    return {
        "ok": ok,
        "code": "OK" if ok else "WAVE81_NEC310_DERATING_OR_CAP_FAIL",
        "I_derated_A": round(i_derated, 2),
        "I_final_true_A": round(i_final, 2),
        "I_final_claimed_A": claimed_i_final_a,
    }


# =============================================================================
# 4. UNIFIED ENGINE GUARD & WAVE 81 SELFTEST
# =============================================================================

def run_wave81_stopping_bim_welds_hyd_nec_guard(
    ifc_spec: dict[str, Any] | None = None,
    dxf_spec: dict[str, Any] | None = None,
    weld_spec: dict[str, Any] | None = None,
    surge_spec: dict[str, Any] | None = None,
    npsha_spec: dict[str, Any] | None = None,
    nec_spec: dict[str, Any] | None = None,
) -> dict[str, Any]:
    blocking: list[dict[str, Any]] = []
    checks = [
        ("ifc_placement", verify_ifc_local_placement_chain, ifc_spec),
        ("dxf_bulge_area", verify_dxf_lwpolyline_area, dxf_spec),
        ("aisc_weld", verify_aisc_fillet_weld_j2, weld_spec),
        ("joukowsky", verify_joukowsky_korteweg_surge, surge_spec),
        ("npsha", verify_pump_npsha, npsha_spec),
        ("nec310", verify_nec310_ampacity_derating, nec_spec),
    ]
    for name, fn, spec in checks:
        if spec is None:
            continue
        res = fn(**spec)
        if not res.get("ok"):
            blocking.append({
                "code": res["code"],
                "detail": f"Wave 81 {name} check failed: {res}",
                "mechanism": f"VERIFIED_MECHANISM: Wave 81 deterministic {name} guard",
            })
    return {"passed": len(blocking) == 0, "blocking_errors": blocking}


def run_wave81_selftest() -> dict[str, Any]:
    # --- A. Test-time compute allocation math ---
    stopper = BetaMixtureStopper(eps=0.05)
    certified = False
    for step in range(1, 15):
        certified, _ = stopper.observe("PASS_SIG_A")
        if certified:
            break
    assert certified and step <= 8, f"BetaMixtureStopper expected cert <=8 unanimous votes, got step={step}"

    pol = compile_partial_routing_policy({
        "boilerplate": {"c_lead": 1.0, "c_worker": 0.2, "pairs": [(0.9, 0.88), (0.92, 0.90)]},
        "coord": {"c_lead": 1.0, "c_worker": 0.2, "pairs": [(0.9, 0.9), (0.9, 0.9)], "is_coordination": True},
        "hard_math": {"c_lead": 1.0, "c_worker": 0.98, "pairs": [(0.95, 0.20), (0.90, 0.15)]},
    })
    assert pol["boilerplate"] == "delegate" and pol["coord"] == "keep" and pol["hard_math"] == "keep"
    assert stage2_adaptive_bon_n2(0.4, 0.04, t1=1.0, n1=4, candidate_n2=[2, 4, 8], lam_gen=0.01, lam_lat=0.01) > 0
    assert stage2_adaptive_bon_n2(0.99, 1e-4, t1=1.0, n1=4, candidate_n2=[2, 4, 8], lam_gen=0.01, lam_lat=0.01) == 0

    # --- B. Clean BIM/CAD & Physical checks ---
    ifc_nodes = {
        "site": {"parent": None, "location": (10000.0, 20000.0, 0.0)},
        "bldg": {"parent": "site", "location": (1000.0, 0.0, 0.0), "axis": (0.0, 0.0, 1.0), "ref_dir": (0.0, 1.0, 0.0)},
        "storey": {"parent": "bldg", "location": (0.0, 0.0, 3500.0)},
        "col": {"parent": "storey", "location": (2000.0, 500.0, 0.0)},
    }
    assert verify_ifc_local_placement_chain(ifc_nodes, "col", (10.5, 22.0, 3.5), si_prefix="MILLI")["ok"]
    # 4x4m square + semicircle (r=2m, bulge=+1.0) in meters ($INSUNITS=6): exact = 16 + 2*pi = 22.283185 m2
    poly_bulge = [(0.0, 0.0, 0.0), (4.0, 0.0, 0.0), (4.0, 4.0, 1.0), (0.0, 4.0, 0.0)]
    assert verify_dxf_lwpolyline_area(poly_bulge, insunits=6, claimed_area_m2=22.2832)["ok"]
    assert reconcile_cross_artifact_metric(45.20, 148.29)["unit_hint"] == "ft/m"

    assert verify_aisc_fillet_weld_j2(0.3125, 70.0, 0.0, 1.0, 2, 0.3125, 50.0, 65.0, 9.1406)["ok"]
    assert verify_joukowsky_korteweg_surge(1000.0, 2.1e9, 210e9, 0.3, 0.008, 1.8, 2224.5)["ok"]
    assert verify_pump_npsha(101325.0, 2339.0, 998.2, -3.0, 0.5, 6.612)["ok"]
    assert verify_nec310_ampacity_derating(75.0, 65.0, 0.91, 0.80, 54.60)["ok"]
    assert verify_nec310_ampacity_derating(95.0, 85.0, 1.00, 1.00, 85.00)["ok"]

    # --- C. 6 Deterministic Sabotage Catches ---
    sabotages = [
        verify_ifc_local_placement_chain(ifc_nodes, "col", (10500.0, 22000.0, 3500.0), si_prefix="MILLI"),  # forgot MILLI scale
        verify_dxf_lwpolyline_area(poly_bulge, insunits=6, claimed_area_m2=16.0000),                           # dropped bulge arc (-28.2%)
        verify_aisc_fillet_weld_j2(0.3125, 70.0, 0.0, 1.0, 2, 0.3125, 50.0, 65.0, 13.9191),                   # omitted base metal rupture (+52.3%)
        verify_joukowsky_korteweg_surge(1000.0, 2.1e9, 210e9, 0.3, 0.008, 1.8, 2608.4),                       # rigid pipe wave speed (+17.3%)
        verify_pump_npsha(101325.0, 2339.0, 998.2, -3.0, 0.5, 12.612),                                        # flipped suction lift sign (+6.0 m)
        verify_nec310_ampacity_derating(75.0, 65.0, 0.91, 0.80, 45.76),                                       # derated from 75C col (-16.2%)
    ]
    caught = [s["code"] for s in sabotages if not s["ok"]]
    assert len(caught) == 6, f"Expected 6 Wave 81 sabotage catches, got {caught}"
    return {
        "ok": True,
        "wave": 81,
        "version": "v10.68",
        "sabotage_caught": len(caught),
        "caught_codes": caught,
    }


if __name__ == "__main__":
    print(run_wave81_selftest())
