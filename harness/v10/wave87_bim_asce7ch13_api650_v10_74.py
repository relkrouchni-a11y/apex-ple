"""
APEX-HERMES v10.74 — Wave 87 Module
====================================
Off-piste ("Sacrifice the Rook") non-Kaggle deterministic upgrades:

1. Pure-Python Stdlib BIM IFC4 / CAD DXF Geometric & Topological Coherence Verifiers
   (BIM-Edit arXiv:2606.20146v1, CivilCADBench arXiv:2611.28853v1, ezdxf 1.4.5, IfcOpenShell):
   - Guard 1: DXF `$INSUNITS` vs IFC4 `IfcSIUnit` scale-factor consistency (with proper
              exponentiation for `SQUARE_METRE` p^2 and `CUBIC_METRE` p^3, rejecting
              unitless `$INSUNITS=0` and cross-discipline scale mismatches).
   - Guard 2: 2D polygon closure, segment-segment self-intersection (`_orient2d`),
              signed shoelace area vs BOMA/gross-net area reconciliation, and multi-storey
              Z-elevation slab-to-wall/column continuity (floating & slab penetration).
   - Live repair-hint helper `build_bim_cad_geometry_repair_hint()` wired into `serve.py`.

2. ASCE/SEI 7-22 Chapter 13 Nonstructural Components Seismic Guards (§13.3.1, §13.4.2):
   - Guard 3: ASCE 7-22 Eq. (13.3-1)-(13.3-6): F_p = 0.4 * S_DS * I_p * W_p * (H_f / R_mu) * (C_AR / R_po)
              with bounds [0.3, 1.6] * S_DS * I_p * W_p, H_f = 1 + 2.5*(z/h) (or T_a formula),
              R_mu = sqrt(1.1*R/(I_e*Omega_0)) >= 1.3 (1.0 at grade), and I_p = 1.5 life-safety.
   - Guard 4: ASCE 7-22 §13.4.2 component overstrength factor Omega_0p for non-ductile
              concrete/masonry anchorages (catching -33.3% to -60.0% omission traps).

3. API 650 Welded Cylindrical Storage Tanks Deterministic Guards (§5.6.3, §5.6.1.1, Annex E):
   - Guard 5: API 650 §5.6.3 1-Foot Method shell thickness: max(t_d, t_t, t_min_nominal)
              catching forgotten water hydrotest t_t when G < 1.0, omitted CA, and §5.6.1.1 floor.
   - Guard 6: API 650 Annex E §E.6.2.1.1.1 seismic overturning anchorage ratio J with
              vertical seismic factor (1 - 0.4*A_v), resisting liquid weight cap
              w_a <= 1.28*H*D*G_e (US) / 201.1*H*D*G_e (SI), and J > 1.54 mandatory anchorage.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. Pure-Python Stdlib BIM IFC4 / CAD DXF Geometry & Topology Guards
# ---------------------------------------------------------------------------

DXF_INSUNITS_TO_M: Dict[int, float] = {
    1: 0.0254,            # Inches
    2: 0.3048,            # Feet
    3: 1609.344,          # Miles
    4: 0.001,             # Millimeters
    5: 0.01,              # Centimeters
    6: 1.0,               # Meters
    7: 1000.0,            # Kilometers
    10: 0.9144,           # Yards
    14: 0.1,              # Decimeters
    21: 1200.0 / 3937.0,  # US Survey Feet
}

IFC_SI_PREFIX_FACTOR: Dict[str, float] = {
    "": 1.0,
    "NONE": 1.0,
    "MILLI": 1e-3,
    "CENTI": 1e-2,
    "DECI": 1e-1,
    "KILO": 1e3,
}


def ifc_unit_scale_to_si(unit_name: str, prefix: str = "") -> float:
    """Correctly exponentiates SI prefix for METRE (p), SQUARE_METRE (p^2), CUBIC_METRE (p^3)."""
    p = IFC_SI_PREFIX_FACTOR.get((prefix or "").upper(), 1.0)
    uname = unit_name.upper()
    if uname == "SQUARE_METRE":
        return p ** 2
    if uname == "CUBIC_METRE":
        return p ** 3
    return p


def check_bim_dxf_unit_consistency(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Guard 1: DXF `$INSUNITS` vs IFC4 `IfcSIUnit` scale-factor consistency & area/vol prefix power check.
    """
    insunits = int(spec["dxf_insunits"])
    ifc_prefix = str(spec.get("ifc_length_prefix", ""))
    claimed_dxf_to_ifc = float(spec.get("claimed_dxf_to_ifc_factor", 1.0))
    claimed_area_scale = spec.get("claimed_ifc_area_scale_m2")
    raw_span = spec.get("raw_dxf_span")
    expected_span_m = spec.get("expected_span_m")

    issues: List[str] = []
    if insunits == 0 or insunits not in DXF_INSUNITS_TO_M:
        issues.append(f"DXF $INSUNITS={insunits} is unitless or unsupported (silent scale hazard)")
        return {"passed": False, "issues": issues}

    dxf_m = DXF_INSUNITS_TO_M[insunits]
    ifc_m = ifc_unit_scale_to_si("METRE", ifc_prefix)
    true_factor = dxf_m / ifc_m

    if abs(claimed_dxf_to_ifc - true_factor) / max(abs(true_factor), 1e-12) > 1e-3:
        issues.append(
            f"DXF-to-IFC length scale mismatch: claimed {claimed_dxf_to_ifc:g} vs true {true_factor:g} "
            f"($INSUNITS={insunits} [{dxf_m} m], IFC prefix='{ifc_prefix or 'NONE'}' [{ifc_m} m])"
        )

    if claimed_area_scale is not None:
        true_area_scale = ifc_unit_scale_to_si("SQUARE_METRE", ifc_prefix)
        if abs(float(claimed_area_scale) - true_area_scale) / max(true_area_scale, 1e-12) > 1e-3:
            issues.append(
                f"IFC SQUARE_METRE prefix power trap: claimed {float(claimed_area_scale):g} vs "
                f"true p^2={true_area_scale:g} (linear prefix bug)"
            )

    if raw_span is not None and expected_span_m is not None:
        implied_m = float(raw_span) * dxf_m
        exp_m = float(expected_span_m)
        if implied_m < 0.1 * exp_m or implied_m > 10.0 * exp_m:
            issues.append(
                f"DXF physical span sanity failed: implied {implied_m:.3f} m vs expected ~{exp_m:.3f} m"
            )

    return {
        "passed": len(issues) == 0,
        "true_dxf_to_ifc_factor": true_factor,
        "issues": issues,
    }


def _orient2d(a: Tuple[float, float], b: Tuple[float, float], c: Tuple[float, float]) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on_segment(a: Tuple[float, float], b: Tuple[float, float], p: Tuple[float, float], eps: float = 1e-9) -> bool:
    return (
        min(a[0], b[0]) - eps <= p[0] <= max(a[0], b[0]) + eps
        and min(a[1], b[1]) - eps <= p[1] <= max(a[1], b[1]) + eps
    )


def _segments_intersect(
    a: Tuple[float, float],
    b: Tuple[float, float],
    c: Tuple[float, float],
    d: Tuple[float, float],
    eps: float = 1e-9,
) -> bool:
    o1 = _orient2d(a, b, c)
    o2 = _orient2d(a, b, d)
    o3 = _orient2d(c, d, a)
    o4 = _orient2d(c, d, b)
    if (o1 > eps and o2 < -eps or o1 < -eps and o2 > eps) and (o3 > eps and o4 < -eps or o3 < -eps and o4 > eps):
        return True
    if abs(o1) <= eps and _on_segment(a, b, c, eps):
        return True
    if abs(o2) <= eps and _on_segment(a, b, d, eps):
        return True
    if abs(o3) <= eps and _on_segment(c, d, a, eps):
        return True
    if abs(o4) <= eps and _on_segment(c, d, b, eps):
        return True
    return False


def check_bim_polygon_and_z_topology(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Guard 2: 2D polygon closure, self-intersection, signed shoelace area vs declared BOMA/gross area,
    and multi-storey Z-elevation slab-to-wall/column continuity (floating & slab penetration).
    """
    issues: List[str] = []

    poly = spec.get("polygon")
    signed_area = None
    if poly is not None:
        pts = [(float(p[0]), float(p[1])) for p in poly["points"]]
        closed_flag = bool(poly.get("closed_flag", False))
        closure_tol = float(poly.get("closure_tol", 1e-3))

        if len(pts) < 3:
            issues.append("Polygon has fewer than 3 vertices")
        else:
            gap = 0.0 if closed_flag else math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1])
            if not closed_flag and gap > closure_tol:
                issues.append(f"Unclosed DXF/BIM polyline: closure gap={gap:.4f} > tol={closure_tol}")

            ring = pts[:-1] if (len(pts) > 3 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) <= closure_tol) else pts
            n = len(ring)
            # Signed shoelace area
            s = 0.0
            for i in range(n):
                x1, y1 = ring[i]
                x2, y2 = ring[(i + 1) % n]
                s += x1 * y2 - x2 * y1
            signed_area = 0.5 * s

            # Non-adjacent edge self-intersection check
            intersections: List[Tuple[int, int]] = []
            for i in range(n):
                a, b = ring[i], ring[(i + 1) % n]
                for j in range(i + 2, n):
                    if i == 0 and j == n - 1:
                        continue
                    c, d = ring[j], ring[(j + 1) % n]
                    if _segments_intersect(a, b, c, d):
                        intersections.append((i, j))
            if intersections:
                issues.append(f"Self-intersecting polygon detected at edge pairs {intersections[:3]}")

            declared_area = poly.get("declared_area")
            area_rel_tol = float(poly.get("area_rel_tol", 0.02))
            if declared_area is not None:
                da = float(declared_area)
                true_a = abs(signed_area)
                rel_err = abs(da - true_a) / max(true_a, 1e-9)
                if rel_err > area_rel_tol:
                    issues.append(
                        f"BOMA/shoelace area mismatch: declared={da:.3f} vs shoelace={true_a:.3f} "
                        f"({rel_err*100:.2f}% > {area_rel_tol*100:.1f}%)"
                    )

    z_spec = spec.get("z_continuity")
    if z_spec is not None:
        slabs = z_spec.get("slabs", [])
        verts = z_spec.get("verticals", [])
        tol_m = float(z_spec.get("tol_m", 0.02))

        for v in verts:
            vid = str(v["id"])
            vz_min = float(v["z_min"])
            vz_max = float(v["z_max"])
            if slabs:
                min_support_gap = min(abs(vz_min - float(s["z_max"])) for s in slabs)
                # Check if base sits above nearest slab top without support
                below_slabs = [float(s["z_max"]) for s in slabs if float(s["z_max"]) <= vz_min + tol_m]
                if below_slabs:
                    gap_above = vz_min - max(below_slabs)
                    if gap_above > tol_m:
                        issues.append(f"Floating BIM element {vid}: gap={gap_above:.3f} m above nearest slab top")
                elif min_support_gap > tol_m:
                    issues.append(f"Floating BIM element {vid}: no supporting slab within {tol_m:.3f} m")

                # Unconditional slab-body penetration check across all slabs
                pen_slabs = []
                for s in slabs:
                    sz_min, sz_max = float(s["z_min"]), float(s["z_max"])
                    overlap = min(vz_max, sz_max) - max(vz_min, sz_min)
                    if overlap > tol_m:
                        pen_slabs.append(str(s["id"]))
                if pen_slabs:
                    issues.append(f"BIM element {vid} penetrates slab body {pen_slabs}")

    return {"passed": len(issues) == 0, "signed_area": signed_area, "issues": issues}


def build_bim_cad_geometry_repair_hint(findings: Sequence[Dict[str, Any]]) -> str:
    """Live repair-prompt helper wired into `serve.py` for BIM IFC4 / CAD DXF geometry defects."""
    if not findings:
        return ""
    hits = [
        f for f in findings
        if any(
            k in f"{f.get('code', '')} {f.get('path', '')} {f.get('detail', '')}".lower()
            for k in (".ifc", ".dxf", "insunits", "polygon", "floating", "penetrat", "shoelace", "boma", "storey")
        )
    ]
    if not hits:
        return ""
    return (
        f"BIM_CAD_TOPOLOGY_GUARD({len(hits)} hits): Verify DXF `$INSUNITS` vs IFC4 `IfcSIUnit` scale factors "
        "(squaring prefixes for `SQUARE_METRE`), close all area polylines with zero self-intersections matching "
        "shoelace area, and snap vertical walls/columns to exact slab Z-elevations without floating gaps or slab penetration."
    )


# ---------------------------------------------------------------------------
# 2. ASCE/SEI 7-22 Chapter 13 Nonstructural Components Seismic Guards
# ---------------------------------------------------------------------------

def check_asce7_22_ch13_fp(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Guard 3: ASCE/SEI 7-22 §13.3.1 Eq. (13.3-1)-(13.3-6) Horizontal Seismic Force F_p.
    - H_f = 1.0 at/below grade; else 1 + a_1*(z/h) + a_2*(z/h)^10 (if T_a known) or 1 + 2.5*(z/h).
    - R_mu = 1.0 at/below grade; else max(1.3, sqrt(1.1*R/(I_e*Omega_0))) (or 1.3 if SFRS unknown).
    - F_p = clamp(0.4*S_DS*I_p*W_p*(H_f/R_mu)*(C_AR/R_po), 0.3*S_DS*I_p*W_p, 1.6*S_DS*I_p*W_p).
    """
    s_ds = float(spec["S_DS"])
    w_p = float(spec["W_p_lb"])
    z_over_h = min(1.0, max(0.0, float(spec.get("z_over_h", 0.0))))
    c_ar = float(spec["C_AR"])
    r_po = float(spec["R_po"])
    is_life_safety = bool(spec.get("life_safety_or_rc4", False))
    i_p_claimed = float(spec.get("I_p_claimed", 1.0))
    i_p_true = 1.5 if is_life_safety else i_p_claimed

    # Height factor H_f (§13.3.1.1)
    t_a = spec.get("T_a_s")
    if z_over_h <= 1e-9:
        h_f = 1.0
    elif t_a is not None:
        ta_f = float(t_a)
        a1 = min(2.5, 1.0 / max(1e-6, ta_f))
        a2 = max(0.0, 1.0 - (0.4 / max(1e-6, ta_f)) ** 2)
        h_f = 1.0 + a1 * z_over_h + a2 * (z_over_h ** 10)
    else:
        h_f = 1.0 + 2.5 * z_over_h

    # Structure ductility reduction factor R_mu (§13.3.1.2)
    if z_over_h <= 1e-9:
        r_mu = 1.0
    elif spec.get("R_sfrs") is not None and spec.get("Omega_0_sfrs") is not None:
        r_sfrs = float(spec["R_sfrs"])
        om0 = float(spec["Omega_0_sfrs"])
        i_e = float(spec.get("I_e", 1.0))
        r_mu = max(1.3, math.sqrt((1.1 * r_sfrs) / max(1e-6, i_e * om0)))
    else:
        r_mu = 1.3

    fp_raw = 0.4 * s_ds * i_p_true * w_p * (h_f / r_mu) * (c_ar / r_po)
    fp_min = 0.3 * s_ds * i_p_true * w_p
    fp_max = 1.6 * s_ds * i_p_true * w_p
    fp_true = min(fp_max, max(fp_min, fp_raw))

    claimed_fp = float(spec["claimed_Fp_lb"])
    issues: List[str] = []

    if is_life_safety and i_p_claimed < 1.5 - 1e-6:
        issues.append(f"ASCE 7-22 §13.1.3 I_p trap: life-safety/RC-IV component requires I_p=1.5 (claimed {i_p_claimed})")

    if claimed_fp < fp_true * 0.98:
        err_pct = (claimed_fp - fp_true) / max(1e-6, fp_true) * 100.0
        issues.append(
            f"ASCE 7-22 §13.3.1 F_p underdesigned (obsolete 7-16 1+2z/h, violated 0.3*S_DS*I_p*W_p floor, "
            f"or omitted I_p=1.5?): claimed {claimed_fp:.2f} lb < true {fp_true:.2f} lb ({err_pct:+.2f}%)"
        )

    return {
        "passed": len(issues) == 0,
        "H_f": round(h_f, 4),
        "R_mu": round(r_mu, 4),
        "Fp_min_lb": round(fp_min, 2),
        "Fp_max_lb": round(fp_max, 2),
        "Fp_true_lb": round(fp_true, 2),
        "issues": issues,
    }


def check_asce7_22_ch13_omega0p_anchor(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Guard 4: ASCE/SEI 7-22 §13.4.2 component overstrength factor Omega_0p for non-ductile
    concrete/masonry anchorages (catching -33.3% to -60.0% omission trap).
    """
    fp_lb = float(spec["Fp_lb"])
    omega_0p = float(spec["Omega_0p"])
    non_ductile_concrete = bool(spec.get("non_ductile_concrete_anchor", True))
    claimed_anchor_force = float(spec["claimed_anchor_design_force_lb"])

    req_force = fp_lb * omega_0p if non_ductile_concrete else fp_lb
    issues: List[str] = []
    if claimed_anchor_force < req_force * 0.98:
        err_pct = (claimed_anchor_force - req_force) / max(1e-6, req_force) * 100.0
        issues.append(
            f"ASCE 7-22 §13.4.2 Omega_0p omitted on non-ductile concrete anchor: "
            f"claimed {claimed_anchor_force:.2f} lb < required {req_force:.2f} lb "
            f"(Omega_0p={omega_0p:g}, {err_pct:+.2f}%)"
        )
    return {
        "passed": len(issues) == 0,
        "req_anchor_force_lb": round(req_force, 2),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# 3. API 650 Welded Cylindrical Storage Tanks Guards (§5.6.3 & Annex E)
# ---------------------------------------------------------------------------

def check_api650_shell_thickness(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Guard 5: API 650 §5.6.3 1-Foot Method shell thickness & §5.6.1.1 minimum nominal plate.
    US Customary: D, H in ft; S_d, S_t in psi; CA, t in inches.
    Catches forgotten water hydrotest t_t when G < 1.0, omitted CA, and §5.6.1.1 minimum thickness.
    """
    d_ft = float(spec["D_ft"])
    h_ft = float(spec["H_ft"])
    g = float(spec["G"])
    s_d = float(spec["S_d_psi"])
    s_t = float(spec["S_t_psi"])
    ca_in = float(spec.get("CA_in", 0.0))
    claimed_t_in = float(spec["claimed_t_in"])

    issues: List[str] = []
    if d_ft > 200.0 + 1e-6:
        issues.append(f"API 650 §5.6.3.1 applicability violated: D={d_ft:.1f} ft > 200 ft (use §5.6.4 Variable-Design-Point)")

    t_d = (2.6 * d_ft * max(0.0, h_ft - 1.0) * g) / max(1e-6, s_d) + ca_in
    t_t = (2.6 * d_ft * max(0.0, h_ft - 1.0)) / max(1e-6, s_t)  # G=1.0, NO CA!

    if d_ft < 50.0:
        t_min = 3.0 / 16.0
    elif d_ft < 120.0:
        t_min = 0.25
    elif d_ft <= 200.0:
        t_min = 5.0 / 16.0
    else:
        t_min = 0.375

    t_gov = max(t_d, t_t, t_min)
    if claimed_t_in < t_gov * 0.99:
        err_pct = (claimed_t_in - t_gov) / max(1e-6, t_gov) * 100.0
        issues.append(
            f"API 650 §5.6.3/§5.6.1.1 shell plate underdesigned (forgot water hydrotest t_t={t_t:.4f} in, "
            f"CA, or t_min={t_min:.4f} in?): claimed {claimed_t_in:.4f} in < governing {t_gov:.4f} in ({err_pct:+.2f}%)"
        )

    return {
        "passed": len(issues) == 0,
        "t_d_in": round(t_d, 5),
        "t_t_in": round(t_t, 5),
        "t_min_in": round(t_min, 5),
        "t_gov_in": round(t_gov, 5),
        "issues": issues,
    }


def check_api650_annex_e_anchorage_j(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Guard 6: API 650 Annex E §E.6.2.1.1.1 Seismic Overturning Anchorage Ratio J (US Customary).
    - G_e = G * (1 - 0.4 * A_v)
    - w_a = min(7.9 * t_a * sqrt(F_y * H * G_e),  1.28 * H * D * G_e)
    - J = M_rw / (D^2 * (w_t * (1 - 0.4 * A_v) + w_a))
    - J > 1.54 => UNSTABLE, mechanical anchorage REQUIRED.
    """
    d_ft = float(spec["D_ft"])
    h_ft = float(spec["H_ft"])
    g = float(spec["G"])
    a_v = float(spec.get("A_v", 0.0))
    t_a_in = float(spec["t_a_in"])
    fy_psi = float(spec["Fy_psi"])
    w_t = float(spec["w_t_lb_ft"])
    m_rw = float(spec["M_rw_ft_lb"])
    claimed_j = float(spec["claimed_J"])
    claimed_unanchored_ok = bool(spec.get("claimed_unanchored_stable", False))

    g_e = g * max(0.0, 1.0 - 0.4 * a_v)
    w_a_uncapped = 7.9 * t_a_in * math.sqrt(max(0.0, fy_psi * h_ft * g_e))
    w_a_cap = 1.28 * h_ft * d_ft * g_e
    w_a = min(w_a_uncapped, w_a_cap)

    denom = (d_ft ** 2) * (w_t * max(0.0, 1.0 - 0.4 * a_v) + w_a)
    j_true = m_rw / max(1e-6, denom)

    issues: List[str] = []
    if claimed_j < j_true * 0.95:
        err_pct = (claimed_j - j_true) / max(1e-6, j_true) * 100.0
        issues.append(
            f"API 650 Annex E J underestimated (forgot w_a <= 1.28*H*D*G_e cap or 1-0.4*A_v?): "
            f"claimed J={claimed_j:.4f} vs true J={j_true:.4f} ({err_pct:+.2f}%)"
        )
    if j_true > 1.54 + 1e-6 and claimed_unanchored_ok:
        issues.append(
            f"API 650 Annex E §E.6.2.1.1.1 stability violation: J={j_true:.4f} > 1.54 -> "
            "tank is UNSTABLE unanchored; mechanical anchorage REQUIRED"
        )

    return {
        "passed": len(issues) == 0,
        "w_a_lb_ft": round(w_a, 2),
        "w_a_cap_lb_ft": round(w_a_cap, 2),
        "J_true": round(j_true, 4),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# 4. Unified Wave 87 Guard Entrypoint & Selftest
# ---------------------------------------------------------------------------

def run_wave87_bim_asce7ch13_api650_guard(
    bim_units_spec: Optional[Dict[str, Any]] = None,
    bim_topo_spec: Optional[Dict[str, Any]] = None,
    asce7_fp_spec: Optional[Dict[str, Any]] = None,
    asce7_omega_spec: Optional[Dict[str, Any]] = None,
    api650_shell_spec: Optional[Dict[str, Any]] = None,
    api650_j_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking_errors: List[Dict[str, str]] = []
    details: Dict[str, Any] = {}

    if bim_units_spec is not None:
        r = check_bim_dxf_unit_consistency(bim_units_spec)
        details["bim_units"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "WAVE87_BIM_DXF_UNIT_SCALE_FAIL",
                "detail": "; ".join(r["issues"]),
            })

    if bim_topo_spec is not None:
        r = check_bim_polygon_and_z_topology(bim_topo_spec)
        details["bim_topology"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "WAVE87_BIM_POLYGON_OR_Z_TOPOLOGY_FAIL",
                "detail": "; ".join(r["issues"]),
            })

    if asce7_fp_spec is not None:
        r = check_asce7_22_ch13_fp(asce7_fp_spec)
        details["asce7_ch13_fp"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "WAVE87_ASCE7_22_CH13_FP_FAIL",
                "detail": "; ".join(r["issues"]),
            })

    if asce7_omega_spec is not None:
        r = check_asce7_22_ch13_omega0p_anchor(asce7_omega_spec)
        details["asce7_ch13_omega"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "WAVE87_ASCE7_22_OMEGA0P_ANCHOR_FAIL",
                "detail": "; ".join(r["issues"]),
            })

    if api650_shell_spec is not None:
        r = check_api650_shell_thickness(api650_shell_spec)
        details["api650_shell"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "WAVE87_API650_SHELL_THICKNESS_FAIL",
                "detail": "; ".join(r["issues"]),
            })

    if api650_j_spec is not None:
        r = check_api650_annex_e_anchorage_j(api650_j_spec)
        details["api650_j"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "WAVE87_API650_ANNEX_E_ANCHORAGE_J_FAIL",
                "detail": "; ".join(r["issues"]),
            })

    return {
        "passed": len(blocking_errors) == 0,
        "blocking_errors": blocking_errors,
        "details": details,
    }


def run_wave87_selftest() -> Dict[str, Any]:
    clean = run_wave87_bim_asce7ch13_api650_guard(
        bim_units_spec={
            "dxf_insunits": 4, "ifc_length_prefix": "MILLI",
            "claimed_dxf_to_ifc_factor": 1.0, "claimed_ifc_area_scale_m2": 1e-6,
            "raw_dxf_span": 10000.0, "expected_span_m": 10.0,
        },
        bim_topo_spec={
            "polygon": {"points": [(0, 0), (10, 0), (10, 5), (0, 5)], "closed_flag": True, "declared_area": 50.0},
            "z_continuity": {
                "slabs": [{"id": "SLB-0", "z_min": -0.2, "z_max": 0.0}, {"id": "SLB-1", "z_min": 3.0, "z_max": 3.2}],
                "verticals": [{"id": "WAL-1", "z_min": 0.0, "z_max": 3.0}],
            },
        },
        asce7_fp_spec={
            "S_DS": 1.0, "W_p_lb": 10000.0, "z_over_h": 1.0,
            "C_AR": 1.0, "R_po": 1.5, "life_safety_or_rc4": True,
            "I_p_claimed": 1.5, "claimed_Fp_lb": 10770.0,
        },
        asce7_omega_spec={
            "Fp_lb": 10769.23, "Omega_0p": 2.0,
            "non_ductile_concrete_anchor": True, "claimed_anchor_design_force_lb": 21540.0,
        },
        api650_shell_spec={
            "D_ft": 100.0, "H_ft": 40.0, "G": 0.72, "S_d_psi": 23200.0,
            "S_t_psi": 24900.0, "CA_in": 0.0625, "claimed_t_in": 0.4375,
        },
        api650_j_spec={
            "D_ft": 60.0, "H_ft": 48.0, "G": 1.0, "A_v": 0.14,
            "t_a_in": 0.50, "Fy_psi": 36000.0, "w_t_lb_ft": 900.0,
            "M_rw_ft_lb": 25000000.0, "claimed_J": 1.6040, "claimed_unanchored_stable": False,
        },
    )
    assert clean["passed"], f"Wave 87 clean selftest failed: {clean['blocking_errors']}"

    sabotaged = run_wave87_bim_asce7ch13_api650_guard(
        bim_units_spec={
            "dxf_insunits": 4, "ifc_length_prefix": "",
            "claimed_dxf_to_ifc_factor": 1.0,  # should be 0.001
            "claimed_ifc_area_scale_m2": 1e-3,
        },
        bim_topo_spec={
            "polygon": {"points": [(0, 0), (10, 5), (10, 0), (0, 5)], "closed_flag": True, "declared_area": 50.0},
            "z_continuity": {
                "slabs": [{"id": "SLB-0", "z_min": -0.2, "z_max": 0.0}, {"id": "SLB-1", "z_min": 3.0, "z_max": 3.2}],
                "verticals": [
                    {"id": "WAL-FLOAT", "z_min": 0.15, "z_max": 3.0},
                    {"id": "COL-PEN", "z_min": 0.0, "z_max": 3.15},
                ],
            },
        },
        asce7_fp_spec={
            "S_DS": 1.0, "W_p_lb": 10000.0, "z_over_h": 1.0,
            "C_AR": 1.0, "R_po": 1.5, "life_safety_or_rc4": True,
            "I_p_claimed": 1.0, "claimed_Fp_lb": 7179.5,  # -33.33% omitted I_p=1.5
        },
        asce7_omega_spec={
            "Fp_lb": 10769.23, "Omega_0p": 2.0,
            "non_ductile_concrete_anchor": True, "claimed_anchor_design_force_lb": 10769.23,  # -50% omitted Omega_0p
        },
        api650_shell_spec={
            "D_ft": 100.0, "H_ft": 40.0, "G": 0.72, "S_d_psi": 23200.0,
            "S_t_psi": 24900.0, "CA_in": 0.0625, "claimed_t_in": 0.3772,  # -7.38% ignored hydrotest t_t=0.4072
        },
        api650_j_spec={
            "D_ft": 60.0, "H_ft": 48.0, "G": 1.0, "A_v": 0.14,
            "t_a_in": 0.50, "Fy_psi": 36000.0, "w_t_lb_ft": 900.0,
            "M_rw_ft_lb": 25000000.0, "claimed_J": 1.1781, "claimed_unanchored_stable": True,  # -26.55% uncapped w_a
        },
    )
    caught = {e["code"] for e in sabotaged["blocking_errors"]}
    expected = {
        "WAVE87_BIM_DXF_UNIT_SCALE_FAIL",
        "WAVE87_BIM_POLYGON_OR_Z_TOPOLOGY_FAIL",
        "WAVE87_ASCE7_22_CH13_FP_FAIL",
        "WAVE87_ASCE7_22_OMEGA0P_ANCHOR_FAIL",
        "WAVE87_API650_SHELL_THICKNESS_FAIL",
        "WAVE87_API650_ANNEX_E_ANCHORAGE_J_FAIL",
    }
    assert expected == caught, f"Wave 87 sabotage mismatch: expected={expected}, got={caught}"

    hint = build_bim_cad_geometry_repair_hint([{"code": "WAVE87_BIM_DXF_UNIT_SCALE_FAIL", "path": "plan.dxf"}])
    assert "BIM_CAD_TOPOLOGY_GUARD" in hint

    return {
        "passed": True,
        "wave": 87,
        "version": "v10.74",
        "sabotage_caught": len(caught),
        "codes": sorted(caught),
    }


if __name__ == "__main__":
    res = run_wave87_selftest()
    print(f"WAVE 87 SELFTEST PASSED: {res}")
