"""
APEX-HERMES v10.145 (Wave 158) Deterministic Verification Guards.

Pure Python 3 stdlib deterministic guards across three non-Kaggle axes:
1. NFPA 13 Automatic Fire Sprinkler Hydraulics:
   - Hazen-Williams friction loss (US psi/ft & SI bar/m), Schedule 40 actual IDs,
     NFPA 13 C-factors (wet vs dry/preaction), and elevation head (0.433 psi/ft).
   - Sequential branch-line hydraulic walk enforcing P_min = 7.0 psi floor and
     upstream head flow recalculation Q_i = K * sqrt(P_i).
2. ASHRAE / AHRI 550/590 Vapor-Compression Refrigeration & Heat Pump Cycle:
   - First-Law energy balance (Q_H = Q_L + W_in), Kelvin Carnot bounds,
     Second-Law efficiency (eta_II <= 1.0), and RT/kW/COP/EER/kW-per-ton conversions.
   - AHRI 550/590 IPLV/NPLV weighted harmonic mean (kW/ton) vs arithmetic mean (COP/EER).
3. BayesianPRM (Qiao et al., Oct 2026, arXiv:2610.23223):
   - Reliability-aware binomial belief update (Eq. 7) + conservatism-aware KL
     calibration (Eq. 9) + single-stage unified posterior check (Eq. 10).
   - Step-level deterministic reward gate catching over-optimistic PRM outliers
     and split-head policy uncertainty.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# Axis 1: NFPA 13 Fire Sprinkler Hydraulics Constants
# ---------------------------------------------------------------------------

SCH40_ACTUAL_ID_IN: Dict[str, float] = {
    "1": 1.049,
    "1.0": 1.049,
    "1.25": 1.380,
    "1.5": 1.610,
    "2": 2.067,
    "2.0": 2.067,
    "2.5": 2.469,
    "3": 3.068,
    "3.0": 3.068,
    "4": 4.026,
    "4.0": 4.026,
}

NFPA13_C_FACTORS: Dict[Tuple[str, str], float] = {
    ("black_steel", "wet"): 120.0,
    ("black_steel", "dry"): 100.0,
    ("black_steel", "preaction"): 100.0,
    ("galvanized_steel", "wet"): 120.0,
    ("galvanized_steel", "dry"): 100.0,
    ("galvanized_steel", "preaction"): 100.0,
    ("copper", "wet"): 150.0,
    ("copper", "dry"): 150.0,
    ("cpvc", "wet"): 150.0,
    ("cpvc", "dry"): 150.0,
    ("ductile_iron", "wet"): 140.0,
    ("ductile_iron", "dry"): 140.0,
    ("cast_iron", "wet"): 100.0,
    ("cast_iron", "dry"): 100.0,
}

NFPA13_MIN_HEAD_PRESSURE_PSI: float = 7.0
NFPA13_ELEV_PSI_PER_FT: float = 0.433
NFPA13_ELEV_BAR_PER_M: float = 0.0981
NFPA13_K_US_TO_SI_EXACT: float = 3.785411784 / math.sqrt(0.06894757293168361)  # 14.4163

# ---------------------------------------------------------------------------
# Axis 2: ASHRAE / AHRI 550/590 Refrigeration Constants (BTU_IT = 1055.05585262 J)
# ---------------------------------------------------------------------------

RT_TO_KW: float = 3.5168528421
W_TO_BTU_HR: float = 3.4121416331
AHRI_IPLV_WEIGHTS: Tuple[float, float, float, float] = (0.01, 0.42, 0.45, 0.12)
KELVIN_OFFSET: float = 273.15


def _rel_err(claimed: float, expected: float) -> float:
    denom = max(abs(expected), 1e-12)
    return abs(claimed - expected) / denom


def _normalize_nominal_size(nominal_in: Any) -> str:
    s = str(nominal_in).strip().replace('"', "").replace("in", "").strip()
    if s in SCH40_ACTUAL_ID_IN:
        return s
    try:
        val = float(s)
        for key in SCH40_ACTUAL_ID_IN:
            if abs(float(key) - val) < 1e-6:
                return key
    except ValueError:
        pass
    return s


# ---------------------------------------------------------------------------
# Guard 1: NFPA 13 Hazen-Williams Pipe Friction, C-Factor & Elevation Head
# ---------------------------------------------------------------------------

def verify_nfpa13_hazen_williams_pipe(
    flow: float,
    length: float,
    c_factor: float,
    diameter: float,
    *,
    units: str = "US",
    nominal_sch40_in: Optional[Any] = None,
    pipe_material: Optional[str] = None,
    system_type: Optional[str] = None,
    elevation_dz: float = 0.0,
    claimed_loss_per_unit: Optional[float] = None,
    claimed_total_loss: Optional[float] = None,
    claimed_elev_dp: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Verify NFPA 13 Hazen-Williams pipe friction loss, C-factor, Schedule 40 actual ID,
    and elevation pressure head.

    US: flow [gpm], length [ft], diameter [in], p = 4.52 * Q^1.85 / (C^1.85 * d^4.87) [psi/ft]
        dP_elev = 0.433 * dz [psi]
    SI: flow [L/min], length [m], diameter [mm], p = 6.05e5 * Q^1.85 / (C^1.85 * d^4.87) [bar/m]
        dP_elev = 0.0981 * dz [bar]
    """
    issues: List[str] = []
    if flow < 0.0 or length < 0.0 or c_factor <= 0.0 or diameter <= 0.0:
        return {
            "guard": "nfpa13_hazen_williams_pipe",
            "passed": False,
            "issues": ["Invalid non-positive hydraulic parameter (C, d) or negative flow/length."],
        }

    u = units.upper()
    if u not in ("US", "SI"):
        return {
            "guard": "nfpa13_hazen_williams_pipe",
            "passed": False,
            "issues": [f"Unsupported units '{units}'; expected 'US' or 'SI'."],
        }

    # Check Schedule 40 actual ID trap if nominal size supplied
    expected_sch40_id: Optional[float] = None
    if nominal_sch40_in is not None and u == "US":
        key = _normalize_nominal_size(nominal_sch40_in)
        if key in SCH40_ACTUAL_ID_IN:
            expected_sch40_id = SCH40_ACTUAL_ID_IN[key]
            if abs(diameter - expected_sch40_id) > 0.005:
                issues.append(
                    f"Schedule 40 ID mismatch for {key}\" pipe: got d={diameter:.3f} in, "
                    f"expected actual ID {expected_sch40_id:.3f} in (nominal-ID trap)."
                )

    # Check NFPA 13 C-factor table if material + system type supplied
    expected_c: Optional[float] = None
    if pipe_material is not None and system_type is not None:
        mat_key = pipe_material.strip().lower().replace(" ", "_")
        sys_key = system_type.strip().lower().replace(" ", "_")
        expected_c = NFPA13_C_FACTORS.get((mat_key, sys_key))
        if expected_c is not None and abs(c_factor - expected_c) > 1e-6:
            issues.append(
                f"NFPA 13 C-factor mismatch for ({mat_key}, {sys_key}): got C={c_factor:.1f}, "
                f"expected C={expected_c:.1f}."
            )

    # Compute exact friction loss using authoritative ID and C when available, else supplied values
    d_calc = expected_sch40_id if expected_sch40_id is not None else diameter
    c_calc = expected_c if expected_c is not None else c_factor

    if u == "US":
        p_per_unit = (4.52 * (flow ** 1.85)) / ((c_calc ** 1.85) * (d_calc ** 4.87)) if flow > 0.0 else 0.0
        elev_dp = NFPA13_ELEV_PSI_PER_FT * elevation_dz
    else:
        p_per_unit = (6.05e5 * (flow ** 1.85)) / ((c_calc ** 1.85) * (d_calc ** 4.87)) if flow > 0.0 else 0.0
        elev_dp = NFPA13_ELEV_BAR_PER_M * elevation_dz

    total_friction = p_per_unit * length

    if claimed_loss_per_unit is not None and _rel_err(claimed_loss_per_unit, p_per_unit) > rel_tol:
        issues.append(
            f"Friction gradient mismatch: claimed {claimed_loss_per_unit:.6f} vs exact {p_per_unit:.6f}."
        )
    if claimed_total_loss is not None and _rel_err(claimed_total_loss, total_friction) > rel_tol:
        issues.append(
            f"Segment friction loss mismatch: claimed {claimed_total_loss:.4f} vs exact {total_friction:.4f}."
        )
    if claimed_elev_dp is not None and _rel_err(claimed_elev_dp, elev_dp) > rel_tol:
        issues.append(
            f"Elevation pressure mismatch: claimed {claimed_elev_dp:.4f} vs exact {elev_dp:.4f}."
        )

    return {
        "guard": "nfpa13_hazen_williams_pipe",
        "passed": len(issues) == 0,
        "units": u,
        "p_per_unit": round(p_per_unit, 6),
        "total_friction_loss": round(total_friction, 6),
        "elevation_dp": round(elev_dp, 6),
        "expected_sch40_id_in": expected_sch40_id,
        "expected_c_factor": expected_c,
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Guard 2: NFPA 13 Sequential Branch-Line Hydraulic Walk
# ---------------------------------------------------------------------------

def verify_nfpa13_branch_line(
    k_factor: float,
    design_density_gpm_ft2: float,
    sprinkler_area_ft2: float,
    segments: Sequence[Dict[str, Any]],
    *,
    c_factor: float = 120.0,
    min_pressure_psi: float = NFPA13_MIN_HEAD_PRESSURE_PSI,
    riser_elevation_ft: float = 0.0,
    claimed_p1_psi: Optional[float] = None,
    claimed_q1_gpm: Optional[float] = None,
    claimed_total_flow_gpm: Optional[float] = None,
    claimed_p_main_psi: Optional[float] = None,
    claimed_p_bor_psi: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    Walk sequentially from end head 1 -> head 2 -> ... -> head N -> cross main.
    Each segment dict in `segments` has:
      - `length_ft`: float
      - `id_in`: float (or `nominal_sch40_in` looked up in SCH40_ACTUAL_ID_IN)
      - optional `has_head_at_start`: bool (default True; segments[0] starts at head 1,
        and each subsequent segment adds a head at its upstream node except the last
        segment which terminates at the cross main).
      - optional `c_factor`: float (overrides branch default)
      - optional `dz_ft`: float (default 0.0)
    """
    issues: List[str] = []
    if k_factor <= 0.0 or design_density_gpm_ft2 <= 0.0 or sprinkler_area_ft2 <= 0.0 or c_factor <= 0.0:
        return {
            "guard": "nfpa13_branch_line",
            "passed": False,
            "issues": ["Invalid non-positive K-factor, density, coverage area, or C-factor."],
        }
    if not segments:
        return {
            "guard": "nfpa13_branch_line",
            "passed": False,
            "issues": ["At least one pipe segment is required."],
        }

    q_min = design_density_gpm_ft2 * sprinkler_area_ft2
    p1_raw = (q_min / k_factor) ** 2
    p1_clamped = p1_raw < min_pressure_psi
    p_curr = max(p1_raw, min_pressure_psi)
    q1 = k_factor * math.sqrt(p_curr)

    heads: List[Dict[str, float]] = [{"head": 1, "P_psi": round(p_curr, 6), "Q_gpm": round(q1, 6)}]
    q_cum = q1
    total_friction = 0.0
    seg_results: List[Dict[str, float]] = []

    n_seg = len(segments)
    for idx, seg in enumerate(segments):
        L_ft = float(seg["length_ft"])
        c_seg = float(seg.get("c_factor", c_factor))
        dz_ft = float(seg.get("dz_ft", 0.0))
        if "id_in" in seg and seg["id_in"] is not None:
            d_in = float(seg["id_in"])
            if "nominal_sch40_in" in seg and seg["nominal_sch40_in"] is not None:
                key = _normalize_nominal_size(seg["nominal_sch40_in"])
                if key in SCH40_ACTUAL_ID_IN and abs(d_in - SCH40_ACTUAL_ID_IN[key]) > 0.005:
                    issues.append(
                        f"Segment {idx + 1}: nominal ID {d_in:.3f} in used instead of "
                        f"Sch 40 ID {SCH40_ACTUAL_ID_IN[key]:.3f} in."
                    )
                    d_in = SCH40_ACTUAL_ID_IN[key]
        elif "nominal_sch40_in" in seg:
            key = _normalize_nominal_size(seg["nominal_sch40_in"])
            if key not in SCH40_ACTUAL_ID_IN:
                return {
                    "guard": "nfpa13_branch_line",
                    "passed": False,
                    "issues": [f"Unknown Schedule 40 nominal size '{seg['nominal_sch40_in']}'."],
                }
            d_in = SCH40_ACTUAL_ID_IN[key]
        else:
            return {
                "guard": "nfpa13_branch_line",
                "passed": False,
                "issues": [f"Segment {idx + 1} missing 'id_in' or 'nominal_sch40_in'."],
            }

        p_grad = (4.52 * (q_cum ** 1.85)) / ((c_seg ** 1.85) * (d_in ** 4.87))
        dp_fric = p_grad * L_ft
        dp_elev = NFPA13_ELEV_PSI_PER_FT * dz_ft
        total_friction += dp_fric
        p_next = p_curr + dp_fric + dp_elev

        seg_results.append({
            "segment": idx + 1,
            "id_in": round(d_in, 4),
            "Q_flowing_gpm": round(q_cum, 6),
            "p_psi_per_ft": round(p_grad, 6),
            "dp_fric_psi": round(dp_fric, 6),
            "P_downstream_psi": round(p_next, 6),
        })

        p_curr = p_next
        if idx < n_seg - 1:
            q_head = k_factor * math.sqrt(p_curr)
            q_cum += q_head
            heads.append({"head": idx + 2, "P_psi": round(p_curr, 6), "Q_gpm": round(q_head, 6)})

    p_main = p_curr
    p_bor = p_main + NFPA13_ELEV_PSI_PER_FT * riser_elevation_ft
    k_eq = q_cum / math.sqrt(p_main) if p_main > 0.0 else 0.0
    naive_sum_q = len(heads) * q1

    if claimed_p1_psi is not None:
        if claimed_p1_psi < min_pressure_psi - 1e-6:
            issues.append(
                f"Minimum head pressure floor violated: claimed P1={claimed_p1_psi:.4f} psi < {min_pressure_psi:.1f} psi."
            )
        elif _rel_err(claimed_p1_psi, heads[0]["P_psi"]) > rel_tol:
            issues.append(
                f"End-head P1 mismatch: claimed {claimed_p1_psi:.4f} psi vs exact {heads[0]['P_psi']:.4f} psi."
            )

    if claimed_q1_gpm is not None and _rel_err(claimed_q1_gpm, q1) > rel_tol:
        issues.append(f"End-head Q1 mismatch: claimed {claimed_q1_gpm:.4f} gpm vs exact {q1:.4f} gpm.")

    if claimed_total_flow_gpm is not None and _rel_err(claimed_total_flow_gpm, q_cum) > rel_tol:
        extra = ""
        if _rel_err(claimed_total_flow_gpm, naive_sum_q) <= 0.01:
            extra = " (detected N * Q1 constant-flow trap without upstream pressure recalculation)"
        issues.append(
            f"Total branch flow mismatch: claimed {claimed_total_flow_gpm:.4f} gpm vs exact {q_cum:.4f} gpm{extra}."
        )

    if claimed_p_main_psi is not None and _rel_err(claimed_p_main_psi, p_main) > rel_tol:
        issues.append(
            f"Cross-main pressure mismatch: claimed {claimed_p_main_psi:.4f} psi vs exact {p_main:.4f} psi."
        )

    if claimed_p_bor_psi is not None and _rel_err(claimed_p_bor_psi, p_bor) > rel_tol:
        issues.append(
            f"Base-of-riser pressure mismatch: claimed {claimed_p_bor_psi:.4f} psi vs exact {p_bor:.4f} psi."
        )

    return {
        "guard": "nfpa13_branch_line",
        "passed": len(issues) == 0,
        "p1_clamped_to_min": p1_clamped,
        "p1_raw_psi": round(p1_raw, 6),
        "heads": heads,
        "segments": seg_results,
        "total_flow_gpm": round(q_cum, 6),
        "total_friction_psi": round(total_friction, 6),
        "p_main_psi": round(p_main, 6),
        "p_bor_psi": round(p_bor, 6),
        "k_eq": round(k_eq, 6),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Guard 3: ASHRAE Vapor-Compression Refrigeration & Heat Pump Cycle
# ---------------------------------------------------------------------------

def verify_vapor_compression_cycle(
    t_evap_c: float,
    t_cond_c: float,
    w_in_kw: float,
    *,
    q_l_kw: Optional[float] = None,
    cooling_tons: Optional[float] = None,
    claimed_q_h_kw: Optional[float] = None,
    claimed_cop_c: Optional[float] = None,
    claimed_cop_h: Optional[float] = None,
    claimed_cop_c_carnot: Optional[float] = None,
    claimed_eta_ii_c: Optional[float] = None,
    claimed_eer: Optional[float] = None,
    claimed_kw_per_ton: Optional[float] = None,
    rel_tol: float = 0.01,
) -> Dict[str, Any]:
    """
    Verify First-Law energy balance, Kelvin Carnot COP bounds, Second-Law efficiency
    (eta_II <= 1.0), and ASHRAE RT/kW/EER/kW-per-ton conversions.
    """
    issues: List[str] = []
    if w_in_kw <= 0.0:
        return {
            "guard": "vapor_compression_cycle",
            "passed": False,
            "issues": ["Compressor input work W_in must be strictly positive."],
        }
    if t_cond_c <= t_evap_c:
        return {
            "guard": "vapor_compression_cycle",
            "passed": False,
            "issues": ["Condenser temperature T_cond must exceed evaporator temperature T_evap."],
        }

    t_l_k = t_evap_c + KELVIN_OFFSET
    t_h_k = t_cond_c + KELVIN_OFFSET
    if t_l_k <= 0.0 or t_h_k <= 0.0:
        return {
            "guard": "vapor_compression_cycle",
            "passed": False,
            "issues": ["Absolute temperatures must be strictly positive in Kelvin."],
        }

    if q_l_kw is None and cooling_tons is None:
        return {
            "guard": "vapor_compression_cycle",
            "passed": False,
            "issues": ["Either q_l_kw or cooling_tons must be provided."],
        }
    if q_l_kw is None and cooling_tons is not None:
        q_l_kw = cooling_tons * RT_TO_KW
    elif cooling_tons is None and q_l_kw is not None:
        cooling_tons = q_l_kw / RT_TO_KW

    assert q_l_kw is not None and cooling_tons is not None
    if q_l_kw <= 0.0:
        return {
            "guard": "vapor_compression_cycle",
            "passed": False,
            "issues": ["Cooling capacity Q_L must be strictly positive."],
        }

    q_h_kw = q_l_kw + w_in_kw
    cop_c = q_l_kw / w_in_kw
    cop_h = q_h_kw / w_in_kw
    cop_c_carnot = t_l_k / (t_h_k - t_l_k)
    cop_h_carnot = t_h_k / (t_h_k - t_l_k)
    eta_ii_c = cop_c / cop_c_carnot
    eta_ii_h = cop_h / cop_h_carnot
    eer = W_TO_BTU_HR * cop_c
    kw_per_ton = RT_TO_KW / cop_c
    w_min_carnot_kw = q_l_kw / cop_c_carnot

    if eta_ii_c > 1.0 + 1e-9 or cop_c > cop_c_carnot + 1e-9:
        issues.append(
            f"Second-Law Carnot violation: COP_c={cop_c:.4f} exceeds Carnot limit "
            f"{cop_c_carnot:.4f} (eta_II={eta_ii_c:.4f} > 1.0; min W_in={w_min_carnot_kw:.4f} kW)."
        )

    if claimed_q_h_kw is not None and _rel_err(claimed_q_h_kw, q_h_kw) > rel_tol:
        extra = ""
        if _rel_err(claimed_q_h_kw, q_l_kw) <= 0.01:
            extra = " (detected First-Law omission of compressor work W_in)"
        issues.append(
            f"Condenser heat rejection Q_H mismatch: claimed {claimed_q_h_kw:.4f} kW vs exact {q_h_kw:.4f} kW{extra}."
        )

    if claimed_cop_c is not None and _rel_err(claimed_cop_c, cop_c) > rel_tol:
        issues.append(f"COP_c mismatch: claimed {claimed_cop_c:.4f} vs exact {cop_c:.4f}.")

    if claimed_cop_h is not None and _rel_err(claimed_cop_h, cop_h) > rel_tol:
        issues.append(f"COP_h mismatch: claimed {claimed_cop_h:.4f} vs exact {cop_h:.4f}.")

    if claimed_cop_c_carnot is not None and _rel_err(claimed_cop_c_carnot, cop_c_carnot) > rel_tol:
        celsius_trap = t_evap_c / (t_cond_c - t_evap_c)
        extra = ""
        if _rel_err(claimed_cop_c_carnot, celsius_trap) <= 0.02:
            extra = " (detected Celsius-instead-of-Kelvin Carnot trap)"
        issues.append(
            f"Carnot COP_c mismatch: claimed {claimed_cop_c_carnot:.4f} vs exact {cop_c_carnot:.4f}{extra}."
        )

    if claimed_eta_ii_c is not None and _rel_err(claimed_eta_ii_c, eta_ii_c) > rel_tol:
        issues.append(f"Second-Law efficiency eta_II_c mismatch: claimed {claimed_eta_ii_c:.4f} vs exact {eta_ii_c:.4f}.")

    if claimed_eer is not None and _rel_err(claimed_eer, eer) > rel_tol:
        eer_swap_trap = RT_TO_KW * cop_c
        extra = ""
        if _rel_err(claimed_eer, eer_swap_trap) <= 0.01:
            extra = " (detected 3.517 vs 3.412 EER factor swap trap)"
        issues.append(f"EER mismatch: claimed {claimed_eer:.4f} vs exact {eer:.4f}{extra}.")

    if claimed_kw_per_ton is not None and _rel_err(claimed_kw_per_ton, kw_per_ton) > rel_tol:
        issues.append(
            f"kW/ton mismatch: claimed {claimed_kw_per_ton:.6f} vs exact {kw_per_ton:.6f}."
        )

    return {
        "guard": "vapor_compression_cycle",
        "passed": len(issues) == 0,
        "q_l_kw": round(q_l_kw, 6),
        "q_h_kw": round(q_h_kw, 6),
        "cop_c": round(cop_c, 6),
        "cop_h": round(cop_h, 6),
        "cop_c_carnot": round(cop_c_carnot, 6),
        "cop_h_carnot": round(cop_h_carnot, 6),
        "eta_ii_c": round(eta_ii_c, 6),
        "eta_ii_h": round(eta_ii_h, 6),
        "eer": round(eer, 6),
        "kw_per_ton": round(kw_per_ton, 6),
        "w_min_carnot_kw": round(w_min_carnot_kw, 6),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Guard 4: AHRI 550/590 IPLV/NPLV (Harmonic for kW/ton vs Arithmetic for COP/EER)
# ---------------------------------------------------------------------------

def verify_ahri_550_590_iplv(
    part_load_values: Sequence[float],
    metric: str = "kw_per_ton",
    *,
    claimed_iplv: Optional[float] = None,
    rel_tol: float = 0.005,
) -> Dict[str, Any]:
    """
    Verify AHRI 550/590 IPLV/NPLV at 100%, 75%, 50%, 25% load with weights (0.01, 0.42, 0.45, 0.12).
    - metric == 'kw_per_ton': weighted HARMONIC mean 1 / sum(w_i / x_i)
    - metric in ('cop', 'eer'): weighted ARITHMETIC mean sum(w_i * x_i)
    """
    issues: List[str] = []
    if len(part_load_values) != 4:
        return {
            "guard": "ahri_550_590_iplv",
            "passed": False,
            "issues": ["AHRI 550/590 IPLV requires exactly 4 load points (100%, 75%, 50%, 25%)."],
        }
    vals = [float(v) for v in part_load_values]
    if any(v <= 0.0 for v in vals):
        return {
            "guard": "ahri_550_590_iplv",
            "passed": False,
            "issues": ["All 4 part-load efficiency values must be strictly positive."],
        }

    m = metric.strip().lower()
    arith = sum(w * v for w, v in zip(AHRI_IPLV_WEIGHTS, vals))
    harm = 1.0 / sum(w / v for w, v in zip(AHRI_IPLV_WEIGHTS, vals))

    if m in ("kw_per_ton", "kw/ton", "kw_ton"):
        exact_iplv = harm
        wrong_iplv = arith
        mode = "harmonic"
        equiv_cop = RT_TO_KW / exact_iplv
        equiv_eer = W_TO_BTU_HR * equiv_cop
    elif m in ("cop", "eer"):
        exact_iplv = arith
        wrong_iplv = harm
        mode = "arithmetic"
        equiv_cop = exact_iplv if m == "cop" else exact_iplv / W_TO_BTU_HR
        equiv_eer = exact_iplv if m == "eer" else exact_iplv * W_TO_BTU_HR
    else:
        return {
            "guard": "ahri_550_590_iplv",
            "passed": False,
            "issues": [f"Unsupported metric '{metric}'; expected 'kw_per_ton', 'cop', or 'eer'."],
        }

    if claimed_iplv is not None and _rel_err(claimed_iplv, exact_iplv) > rel_tol:
        extra = ""
        if _rel_err(claimed_iplv, wrong_iplv) <= 0.003:
            if mode == "harmonic":
                extra = " (detected arithmetic-mean-on-kW/ton trap; AHRI 550/590 mandates harmonic mean)"
            else:
                extra = " (detected harmonic-mean-on-COP/EER trap; AHRI 550/590 mandates arithmetic mean)"
        issues.append(
            f"AHRI 550/590 IPLV ({m}) mismatch: claimed {claimed_iplv:.6f} vs exact {exact_iplv:.6f}{extra}."
        )

    return {
        "guard": "ahri_550_590_iplv",
        "passed": len(issues) == 0,
        "metric": m,
        "averaging_mode": mode,
        "iplv": round(exact_iplv, 6),
        "arithmetic_mean": round(arith, 6),
        "harmonic_mean": round(harm, 6),
        "equiv_cop": round(equiv_cop, 6),
        "equiv_eer": round(equiv_eer, 6),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Guard 5 & 6: BayesianPRM (Qiao et al., Oct 2026, arXiv:2610.23223)
# ---------------------------------------------------------------------------

def _log_softmax(logits: Sequence[float]) -> List[float]:
    m = max(logits)
    exps = [math.exp(x - m) for x in logits]
    z = sum(exps)
    return [e / z for e in exps]


def _binomial_log_likelihood(k: int, n: int, p: float, eps: float = 1e-12) -> float:
    pc = min(max(p, eps), 1.0 - eps)
    log_comb = math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
    return log_comb + k * math.log(pc) + (n - k) * math.log(1.0 - pc)


def compute_bayesian_prm_belief(
    head_rewards: Sequence[float],
    *,
    k_success: Optional[int] = None,
    n_trials: Optional[int] = None,
    beta1: float = 0.05,
    beta2: float = 0.05,
    prior: Optional[Sequence[float]] = None,
) -> Dict[str, Any]:
    """
    Compute BayesianPRM (Qiao et al., arXiv:2610.23223) Eq. (7) reliability-aware
    posterior, Eq. (9) conservatism-aware posterior, and Eq. (10) unified single-stage
    posterior, verifying numerical equivalence between Eq. (9) and Eq. (10).
    """
    issues: List[str] = []
    if not head_rewards:
        return {
            "guard": "bayesian_prm_belief",
            "passed": False,
            "issues": ["head_rewards must be non-empty."],
        }
    if beta1 <= 0.0 or beta2 <= 0.0:
        return {
            "guard": "bayesian_prm_belief",
            "passed": False,
            "issues": ["Temperatures beta1 and beta2 must be strictly positive."],
        }

    r = [float(x) for x in head_rewards]
    if any(x < 0.0 or x > 1.0 for x in r):
        return {
            "guard": "bayesian_prm_belief",
            "passed": False,
            "issues": ["All head rewards r_m must lie in [0, 1]."],
        }

    M = len(r)
    if prior is None:
        alpha_prior = [1.0 / M] * M
    else:
        if len(prior) != M or any(p <= 0.0 for p in prior):
            return {
                "guard": "bayesian_prm_belief",
                "passed": False,
                "issues": ["Prior must match length of head_rewards with strictly positive entries."],
            }
        s_p = sum(prior)
        alpha_prior = [float(p) / s_p for p in prior]

    log_prior = [math.log(p) for p in alpha_prior]

    # Stage 1: Reliability-aware posterior Eq. (7)
    log_liks: Optional[List[float]] = None
    if k_success is not None and n_trials is not None:
        if n_trials <= 0 or k_success < 0 or k_success > n_trials:
            return {
                "guard": "bayesian_prm_belief",
                "passed": False,
                "issues": ["Require 0 <= k_success <= n_trials and n_trials > 0."],
            }
        log_liks = [_binomial_log_likelihood(k_success, n_trials, rm) for rm in r]
        logits_rel = [lp + ll / beta1 for lp, ll in zip(log_prior, log_liks)]
        alpha_rel = _log_softmax(logits_rel)
    else:
        alpha_rel = list(alpha_prior)

    # Stage 2: Conservatism-aware calibration Eq. (9)
    logits_hyb_eq9 = [math.log(max(a, 1e-300)) - rm / beta2 for a, rm in zip(alpha_rel, r)]
    alpha_hyb_eq9 = _log_softmax(logits_hyb_eq9)

    # Unified single-stage posterior Eq. (10)
    if log_liks is not None:
        logits_hyb_eq10 = [lp + ll / beta1 - rm / beta2 for lp, ll, rm in zip(log_prior, log_liks, r)]
    else:
        logits_hyb_eq10 = [lp - rm / beta2 for lp, rm in zip(log_prior, r)]
    alpha_hyb_eq10 = _log_softmax(logits_hyb_eq10)

    eq9_eq10_linf = max(abs(a - b) for a, b in zip(alpha_hyb_eq9, alpha_hyb_eq10))
    if eq9_eq10_linf > 1e-9:
        issues.append(f"Eq. (9) vs Eq. (10) posterior divergence: L_inf={eq9_eq10_linf:.3e}.")

    r_naive = sum(r) / M
    r_rel = sum(a * rm for a, rm in zip(alpha_rel, r))
    r_hyb = sum(a * rm for a, rm in zip(alpha_hyb_eq10, r))

    return {
        "guard": "bayesian_prm_belief",
        "passed": len(issues) == 0,
        "log_likelihoods": [round(x, 6) for x in log_liks] if log_liks is not None else None,
        "alpha_rel": [round(x, 6) for x in alpha_rel],
        "alpha_hyb": [round(x, 6) for x in alpha_hyb_eq10],
        "r_naive": round(r_naive, 6),
        "r_rel": round(r_rel, 6),
        "r_hyb": round(r_hyb, 6),
        "eq9_eq10_linf": eq9_eq10_linf,
        "issues": issues,
    }


def gate_bayesian_prm_step(
    head_rewards: Sequence[float],
    *,
    tau: float = 0.55,
    k_success: Optional[int] = None,
    n_trials: Optional[int] = None,
    beta1: float = 0.05,
    beta2: float = 0.05,
    prior: Optional[Sequence[float]] = None,
) -> Dict[str, Any]:
    """
    Deterministic step-level gate using BayesianPRM conservative hybrid reward r_hyb >= tau.
    Explicitly flags when naive ensemble mean would falsely pass despite PRM/policy uncertainty.
    """
    belief = compute_bayesian_prm_belief(
        head_rewards,
        k_success=k_success,
        n_trials=n_trials,
        beta1=beta1,
        beta2=beta2,
        prior=prior,
    )
    if not belief["passed"]:
        return {
            "guard": "bayesian_prm_step_gate",
            "passed": False,
            "decision": "ERROR",
            "issues": belief["issues"],
        }

    r_naive = belief["r_naive"]
    r_rel = belief["r_rel"]
    r_hyb = belief["r_hyb"]
    step_pass = r_hyb >= tau
    naive_false_pass = (r_naive >= tau) and (not step_pass)
    issues: List[str] = []
    if not step_pass:
        msg = f"BayesianPRM abort: r_hyb={r_hyb:.6f} < tau={tau:.3f} (r_rel={r_rel:.6f}, r_naive={r_naive:.6f})"
        if naive_false_pass:
            msg += " [CAUGHT naive-mean false pass]"
        issues.append(msg)

    return {
        "guard": "bayesian_prm_step_gate",
        "passed": step_pass,
        "decision": "PASS" if step_pass else "FAIL_ABORT",
        "tau": tau,
        "r_naive": r_naive,
        "r_rel": r_rel,
        "r_hyb": r_hyb,
        "naive_false_pass_caught": naive_false_pass,
        "conservatism_delta": round(r_hyb - r_rel, 6),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Unified Wave 158 Dispatcher
# ---------------------------------------------------------------------------

def run_wave158_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch any subset of Wave 158 guards declared in `payload`."""
    results: Dict[str, Any] = {}
    if "nfpa13_pipe" in payload:
        results["nfpa13_pipe"] = verify_nfpa13_hazen_williams_pipe(**payload["nfpa13_pipe"])
    if "nfpa13_branch" in payload:
        results["nfpa13_branch"] = verify_nfpa13_branch_line(**payload["nfpa13_branch"])
    if "vapor_cycle" in payload:
        results["vapor_cycle"] = verify_vapor_compression_cycle(**payload["vapor_cycle"])
    if "ahri_iplv" in payload:
        results["ahri_iplv"] = verify_ahri_550_590_iplv(**payload["ahri_iplv"])
    if "bayesian_prm_belief" in payload:
        results["bayesian_prm_belief"] = compute_bayesian_prm_belief(**payload["bayesian_prm_belief"])
    if "bayesian_prm_gate" in payload:
        results["bayesian_prm_gate"] = gate_bayesian_prm_step(**payload["bayesian_prm_gate"])

    all_passed = all(r.get("passed", False) for r in results.values()) if results else True
    return {
        "wave": "158",
        "version": "v10.145",
        "all_passed": all_passed,
        "guards_run": list(results.keys()),
        "results": results,
    }


# ---------------------------------------------------------------------------
# 12 Deterministic Unit Selftests
# ---------------------------------------------------------------------------

def run_selftests() -> Tuple[int, int]:
    tests: List[Tuple[str, bool]] = []

    # T1: NFPA 13 BM1 — 3-head Sch 40 wet branch line PASS
    bm1_segs = [
        {"length_ft": 12.0, "nominal_sch40_in": "1", "id_in": 1.049},
        {"length_ft": 12.0, "nominal_sch40_in": "1.25", "id_in": 1.380},
        {"length_ft": 12.0, "nominal_sch40_in": "1.5", "id_in": 1.610},
    ]
    r1 = verify_nfpa13_branch_line(
        k_factor=5.6,
        design_density_gpm_ft2=0.15,
        sprinkler_area_ft2=130.0,
        segments=bm1_segs,
        c_factor=120.0,
        riser_elevation_ft=15.0,
        claimed_p1_psi=12.1253,
        claimed_q1_gpm=19.5000,
        claimed_total_flow_gpm=61.9296,
        claimed_p_main_psi=16.6762,
        claimed_p_bor_psi=23.1712,
    )
    tests.append((
        "T1_nfpa13_bm1_wet_branch_pass",
        r1["passed"]
        and abs(r1["total_flow_gpm"] - 61.9296) < 0.002
        and abs(r1["p_main_psi"] - 16.6762) < 0.002
        and abs(r1["p_bor_psi"] - 23.1712) < 0.002,
    ))

    # T2: NFPA 13 BM2 — Dry-pipe C=100 vs wet C=120 C-factor trap & Sch 40 2.5" nominal ID trap
    r2_dry = verify_nfpa13_hazen_williams_pipe(
        flow=19.5,
        length=12.0,
        c_factor=120.0,
        diameter=1.049,
        pipe_material="black_steel",
        system_type="dry",
    )
    r2_nom25 = verify_nfpa13_hazen_williams_pipe(
        flow=100.0,
        length=50.0,
        c_factor=120.0,
        diameter=2.500,
        nominal_sch40_in="2.5",
    )
    tests.append((
        "T2_nfpa13_dry_c_and_sch40_25_traps",
        (not r2_dry["passed"])
        and any("C-factor mismatch" in s for s in r2_dry["issues"])
        and (not r2_nom25["passed"])
        and any("Schedule 40 ID mismatch" in s for s in r2_nom25["issues"]),
    ))

    # T3: NFPA 13 7.0 psi minimum pressure floor trap (Light Hazard 0.10 * 130 = 13.0 gpm -> raw 5.389 psi)
    r3 = verify_nfpa13_branch_line(
        k_factor=5.6,
        design_density_gpm_ft2=0.10,
        sprinkler_area_ft2=130.0,
        segments=[{"length_ft": 12.0, "nominal_sch40_in": "1"}],
        claimed_p1_psi=5.3890,
        claimed_q1_gpm=13.0,
    )
    tests.append((
        "T3_nfpa13_min_7psi_floor_trap",
        (not r3["passed"])
        and r3["p1_clamped_to_min"]
        and abs(r3["heads"][0]["P_psi"] - 7.0) < 1e-6
        and abs(r3["heads"][0]["Q_gpm"] - 14.816207) < 0.001,
    ))

    # T4: NFPA 13 N*Q1 constant-flow trap (3 * 19.5 = 58.5 gpm vs 61.9296 gpm)
    r4 = verify_nfpa13_branch_line(
        k_factor=5.6,
        design_density_gpm_ft2=0.15,
        sprinkler_area_ft2=130.0,
        segments=bm1_segs,
        claimed_total_flow_gpm=58.5000,
    )
    tests.append((
        "T4_nfpa13_naive_3xQ1_trap",
        (not r4["passed"]) and any("constant-flow trap" in s for s in r4["issues"]),
    ))

    # T5: ASHRAE BM1 — 500 RT water-cooled chiller PASS
    r5 = verify_vapor_compression_cycle(
        t_evap_c=4.0,
        t_cond_c=35.0,
        w_in_kw=310.0,
        cooling_tons=500.0,
        claimed_q_h_kw=2068.4264,
        claimed_cop_c=5.672343,
        claimed_cop_h=6.672343,
        claimed_cop_c_carnot=8.940323,
        claimed_eta_ii_c=0.634467,
        claimed_eer=19.354838,
        claimed_kw_per_ton=0.620000,
    )
    tests.append((
        "T5_ashrae_500rt_chiller_pass",
        r5["passed"]
        and abs(r5["q_l_kw"] - 1758.426421) < 0.001
        and abs(r5["cop_c"] - 5.672343) < 1e-4
        and abs(r5["kw_per_ton"] - 0.620000) < 1e-5,
    ))

    # T6: ASHRAE Second-Law Carnot violation trap (W_in = 180 kW < 196.6849 kW min)
    r6 = verify_vapor_compression_cycle(
        t_evap_c=4.0,
        t_cond_c=35.0,
        w_in_kw=180.0,
        cooling_tons=500.0,
    )
    tests.append((
        "T6_ashrae_second_law_violation_trap",
        (not r6["passed"]) and any("Second-Law Carnot violation" in s for s in r6["issues"]),
    ))

    # T7: ASHRAE Celsius-in-Carnot + EER 3.517 swap + Q_H missing W_in traps
    r7 = verify_vapor_compression_cycle(
        t_evap_c=4.0,
        t_cond_c=35.0,
        w_in_kw=310.0,
        cooling_tons=500.0,
        claimed_q_h_kw=1758.4264,
        claimed_cop_c_carnot=0.129032,
        claimed_eer=19.9488,
    )
    tests.append((
        "T7_ashrae_celsius_eer_qh_traps",
        (not r7["passed"])
        and any("Celsius-instead-of-Kelvin" in s for s in r7["issues"])
        and any("3.517 vs 3.412" in s for s in r7["issues"])
        and any("omission of compressor work" in s for s in r7["issues"]),
    ))

    # T8: AHRI 550/590 BM2 — Harmonic IPLV PASS vs Arithmetic-mean-on-kW/ton trap FAIL
    r8_pass = verify_ahri_550_590_iplv(
        [0.58, 0.48, 0.39, 0.44],
        metric="kw_per_ton",
        claimed_iplv=0.431255,
    )
    r8_trap = verify_ahri_550_590_iplv(
        [0.58, 0.48, 0.39, 0.44],
        metric="kw_per_ton",
        claimed_iplv=0.435700,
    )
    tests.append((
        "T8_ahri_iplv_harmonic_vs_arithmetic_trap",
        r8_pass["passed"]
        and abs(r8_pass["iplv"] - 0.431255) < 1e-5
        and (not r8_trap["passed"])
        and any("arithmetic-mean-on-kW/ton trap" in s for s in r8_trap["issues"]),
    ))

    # T9: BayesianPRM PASS — high-consensus verified step & Eq. 9 == Eq. 10 equivalence
    r9_b = compute_bayesian_prm_belief(
        [0.80, 0.82, 0.78, 0.81, 0.79],
        k_success=8,
        n_trials=10,
        beta1=0.05,
        beta2=0.05,
    )
    r9_g = gate_bayesian_prm_step(
        [0.80, 0.82, 0.78, 0.81, 0.79],
        tau=0.55,
        k_success=8,
        n_trials=10,
    )
    tests.append((
        "T9_bayesian_prm_consensus_pass",
        r9_b["passed"]
        and r9_g["passed"]
        and r9_b["eq9_eq10_linf"] < 1e-12
        and abs(r9_g["r_hyb"] - 0.796306) < 1e-4,
    ))

    # T10: BayesianPRM FAIL/Trap 1 — PRM uncertainty (optimistic outlier heads, naive 0.570 false pass)
    r10 = gate_bayesian_prm_step(
        [0.95, 0.90, 0.60, 0.22, 0.18],
        tau=0.55,
        k_success=2,
        n_trials=10,
        beta1=0.05,
        beta2=0.05,
    )
    tests.append((
        "T10_bayesian_prm_outlier_trap_caught",
        (not r10["passed"])
        and r10["decision"] == "FAIL_ABORT"
        and r10["naive_false_pass_caught"]
        and abs(r10["r_hyb"] - 0.192617) < 1e-4,
    ))

    # T11: BayesianPRM FAIL/Trap 2 — Policy uncertainty (split heads, naive 0.600 false pass)
    r11a = gate_bayesian_prm_step(
        [0.88, 0.78, 0.62, 0.42, 0.30],
        tau=0.55,
        k_success=5,
        n_trials=10,
        beta1=0.05,
        beta2=0.05,
    )
    r11b = gate_bayesian_prm_step(
        [0.88, 0.78, 0.62, 0.42, 0.30],
        tau=0.55,
        k_success=5,
        n_trials=10,
        beta1=0.50,
        beta2=0.05,
    )
    tests.append((
        "T11_bayesian_prm_policy_split_trap_caught",
        (not r11a["passed"])
        and (not r11b["passed"])
        and r11a["naive_false_pass_caught"]
        and abs(r11a["r_hyb"] - 0.420129) < 1e-4
        and abs(r11b["r_hyb"] - 0.335368) < 1e-4,
    ))

    # T12: Unified dispatcher run_wave158_guards E2E
    r12 = run_wave158_guards({
        "nfpa13_pipe": {
            "flow": 20.0,
            "length": 10.0,
            "c_factor": 120.0,
            "diameter": 1.049,
            "nominal_sch40_in": "1",
            "pipe_material": "black_steel",
            "system_type": "wet",
        },
        "ahri_iplv": {
            "part_load_values": [0.58, 0.48, 0.39, 0.44],
            "metric": "kw_per_ton",
            "claimed_iplv": 0.431255,
        },
        "bayesian_prm_gate": {
            "head_rewards": [0.80, 0.82, 0.78, 0.81, 0.79],
            "tau": 0.55,
            "k_success": 8,
            "n_trials": 10,
        },
    })
    tests.append((
        "T12_wave158_dispatcher_e2e",
        r12["all_passed"] and len(r12["guards_run"]) == 3,
    ))

    passed = sum(1 for _, ok in tests if ok)
    for name, ok in tests:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    print(f"Wave 158 (v10.145) selftests: {passed}/{len(tests)} PASS")
    return passed, len(tests)


if __name__ == "__main__":
    p, total = run_selftests()
    if p != total:
        raise SystemExit(1)
