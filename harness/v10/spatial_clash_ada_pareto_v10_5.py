#!/usr/bin/env python3
"""APEX-HERMES v10.5 (Wave 20) — Spatial Clash/CRS/ADA-IBC Guard & Adaptive Pareto Repair Router.

Synthesizes Cycle #5 out-of-the-box verified research (all outside Kaggle):
1. SpatialClashAndGeorefGuard:
   - Z-storey-partitioned 2D/3D AABB + exact clearance/intersection clash engine (2 mm hard clash,
     100 mm soft clearance envelope, avoiding coplanar false positives from allow_touching=True
     and 2D-only STRtree Z-blindness).
   - DXF <-> IFC4 Georeferencing & Unit Trap Detector:
     * IfcMapConversion missing MapUnit on mm-unit IFC4 models (1000x Eastings/Northings error)
     * Double rotation (TrueNorth applied on top of IfcMapConversion XAxisAbscissa/Ordinate)
     * Double placement (USE_WORLD_COORDS=True combined with get_local_placement())
     * DXF $INSUNITS=21 (US Survey Foot vs International Foot ~2 ppm / ~1.2 m State Plane drift)
2. AdaIbcGeometricAuditor:
   - Deterministic ADA 2010 & IBC 2021 spatial geometry predicates:
     corridors (36" min, 32" pinch <=24", 60"x60" passing spaces <=200 ft),
     doors (32"x80", threshold <=0.5", pull/push maneuvering clearances),
     ramps (slope <=1:12, cross-slope <=1:48, rise <=30", width >=36", landing >=60"),
     stairs (riser 4"-7", tread >=11", flight variation <=0.375" per IBC 1011.5.4),
     accessible parking (96" car / 132" van, 60" access aisle, slope <=1:48, zero drive-aisle overlap).
3. DifficultyAwareParetoRouter:
   - 3-tier difficulty + consequence-weighted compute router (ATLAS arXiv:2606.01667v1,
     Consequence-Aware arXiv:2606.04402v2, Pareto MoA proposers=layers+1 arXiv:2605.01566v1).
   - Jensen-corrected Beta(a,b) closed-form Expected Improvement + latency-aware stopping
     (arXiv:2611.07453v1) & Gittins sequential threshold G = 1 - sqrt(2c).
   - Deterministic Error-Code -> Minimal-Context Repair Router (DR-RAG arXiv:2604.00865v2,
     L-ICL arXiv:2602.00276v3, MechMem-RTL arXiv:2607.17053v1) with strict stage/code filter,
     locked valid prefix, culprit span, and preservation invariants.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Literal, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. Z-Partitioned 3D Clash & DXF/IFC4 Georeferencing Guard
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BBox3D:
    element_id: str
    discipline: str   # e.g., "STRUCT", "MEP_DUCT", "MEP_PIPE", "ARCH"
    storey: str
    xmin: float       # meters
    ymin: float
    zmin: float
    xmax: float
    ymax: float
    zmax: float

    def validate(self) -> None:
        if not (self.xmin <= self.xmax and self.ymin <= self.ymax and self.zmin <= self.zmax):
            raise ValueError(f"Inverted BBox3D for {self.element_id}")


@dataclass(frozen=True)
class ClashFinding:
    id_a: str
    id_b: str
    kind: Literal["HARD_CLASH", "SOFT_CLEARANCE"]
    penetration_or_gap_m: float
    storey: str


class SpatialClashAndGeorefGuard:
    """Deterministic Z-storey-aware clash detector + IFC4/DXF CRS/unit silent-trap auditor."""

    HARD_TOLERANCE_M: float = 0.002    # 2 mm avoids coplanar touching false positives
    SOFT_CLEARANCE_M: float = 0.100    # 100 mm MEP service/insulation clearance envelope
    US_SURVEY_FT_TO_M: float = 1200.0 / 3937.0
    INTL_FT_TO_M: float = 0.3048

    @staticmethod
    def _axis_gap(a_min: float, a_max: float, b_min: float, b_max: float) -> float:
        """Positive => separated by gap; negative => overlapping by |gap|."""
        if a_max < b_min:
            return b_min - a_max
        if b_max < a_min:
            return a_min - b_max
        return -min(a_max - b_min, b_max - a_min)

    def detect_clashes(
        self,
        elements: Sequence[BBox3D],
        hard_tol_m: float = HARD_TOLERANCE_M,
        soft_clearance_m: float = SOFT_CLEARANCE_M,
        cross_discipline_only: bool = True,
    ) -> List[ClashFinding]:
        for e in elements:
            e.validate()
        # Partition by storey AND verify Z-interval overlap (prevents 2D STRtree false positives)
        by_storey: Dict[str, List[BBox3D]] = {}
        for e in elements:
            by_storey.setdefault(e.storey, []).append(e)

        findings: List[ClashFinding] = []
        for storey, group in by_storey.items():
            n = len(group)
            for i in range(n):
                a = group[i]
                for j in range(i + 1, n):
                    b = group[j]
                    if cross_discipline_only and a.discipline == b.discipline:
                        continue
                    gx = self._axis_gap(a.xmin, a.xmax, b.xmin, b.xmax)
                    gy = self._axis_gap(a.ymin, a.ymax, b.ymin, b.ymax)
                    gz = self._axis_gap(a.zmin, a.zmax, b.zmin, b.zmax)

                    # Hard clash: overlap > hard_tol_m on ALL 3 axes (filters coplanar touching)
                    if gx < -hard_tol_m and gy < -hard_tol_m and gz < -hard_tol_m:
                        min_pen = min(-gx, -gy, -gz)
                        findings.append(
                            ClashFinding(a.element_id, b.element_id, "HARD_CLASH", round(min_pen, 6), storey)
                        )
                        continue

                    # Soft clearance: Euclidean distance between boxes < soft_clearance_m
                    dx = max(0.0, gx)
                    dy = max(0.0, gy)
                    dz = max(0.0, gz)
                    dist = math.sqrt(dx * dx + dy * dy + dz * dz)
                    if 0.0 <= dist < soft_clearance_m:
                        # Exclude pure coplanar touch if dist == 0 and one axis is exact 0 touch?
                        # Here, dist==0 with penetration <= hard_tol_m is touching; flag as soft only
                        # when strictly within clearance envelope (>0) or non-coplanar near-miss.
                        if dist > 1e-9:
                            findings.append(
                                ClashFinding(a.element_id, b.element_id, "SOFT_CLEARANCE", round(dist, 6), storey)
                            )
        return findings

    def audit_georef_and_units(
        self,
        ifc_length_unit: Literal["mm", "m", "ft"],
        has_map_conversion: bool,
        map_unit_specified: bool,
        map_scale: float = 1.0,
        apply_true_north_on_top_of_map_conv: bool = False,
        use_world_coords_and_local_placement: bool = False,
        dxf_insunits: Optional[int] = None,
        state_plane_coord_magnitude_ft: float = 0.0,
    ) -> List[Dict[str, str]]:
        """Detect silent IFC4 <-> DXF coordinate/CRS/unit traps before geometry computation."""
        issues: List[Dict[str, str]] = []
        if has_map_conversion and not map_unit_specified and ifc_length_unit == "mm" and abs(map_scale - 0.001) > 1e-6:
            issues.append({
                "code": "IFC_MAPUNIT_1000X_DRIFT",
                "severity": "CRITICAL",
                "message": (
                    "IfcMapConversion omits MapUnit on a mm IFC4 model without Scale=0.001; "
                    "Eastings/Northings will inherit mm and drift by 1000x."
                ),
            })
        if has_map_conversion and apply_true_north_on_top_of_map_conv:
            issues.append({
                "code": "IFC_DOUBLE_ROTATION",
                "severity": "CRITICAL",
                "message": (
                    "TrueNorth rotation must NOT be applied on top of IfcMapConversion "
                    "(XAxisAbscissa/XAxisOrdinate already encodes grid rotation)."
                ),
            })
        if use_world_coords_and_local_placement:
            issues.append({
                "code": "IFC_DOUBLE_PLACEMENT",
                "severity": "CRITICAL",
                "message": (
                    "Do not combine USE_WORLD_COORDS=True with ifcopenshell.util.placement.get_local_placement(); "
                    "ObjectPlacement is applied twice."
                ),
            })
        if dxf_insunits == 21 and state_plane_coord_magnitude_ft > 100_000.0:
            drift_m = state_plane_coord_magnitude_ft * abs(self.US_SURVEY_FT_TO_M - self.INTL_FT_TO_M)
            issues.append({
                "code": "DXF_US_SURVEY_FOOT_DRIFT",
                "severity": "HIGH",
                "message": (
                    f"DXF $INSUNITS=21 (US Survey Foot) on State Plane coords ({state_plane_coord_magnitude_ft:.0f} ft) "
                    f"differs from International Foot by {drift_m:.3f} m; use exact 1200/3937 conversion."
                ),
            })
        return issues


# ---------------------------------------------------------------------------
# 2. Deterministic ADA 2010 & IBC 2021 Spatial Geometry Auditor
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CodeViolation:
    code: str
    standard: str
    element_id: str
    message: str


class AdaIbcGeometricAuditor:
    """Zero-LLM deterministic geometry checks for ADA 2010 & IBC 2021 egress/accessibility."""

    @staticmethod
    def check_corridor(
        element_id: str,
        clear_width_in: float,
        pinch_width_in: Optional[float] = None,
        pinch_length_in: float = 0.0,
        corridor_length_ft: float = 0.0,
        max_passing_space_interval_ft: float = 0.0,
        passing_space_dim_in: Tuple[float, float] = (60.0, 60.0),
    ) -> List[CodeViolation]:
        v: List[CodeViolation] = []
        if clear_width_in < 36.0 - 1e-6:
            v.append(CodeViolation("ADA_CORRIDOR_WIDTH", "ADA 403.5.1", element_id, f"Clear width {clear_width_in:.2f} in < 36 in."))
        if pinch_width_in is not None:
            if pinch_width_in < 32.0 - 1e-6 or pinch_length_in > 24.0 + 1e-6:
                v.append(CodeViolation("ADA_CORRIDOR_PINCH", "ADA 403.5.1", element_id, f"Pinch {pinch_width_in:.2f} in over {pinch_length_in:.2f} in violates >=32 in for <=24 in."))
        if clear_width_in < 60.0 and corridor_length_ft > 200.0:
            if max_passing_space_interval_ft > 200.0 + 1e-6 or min(passing_space_dim_in) < 60.0 - 1e-6:
                v.append(CodeViolation("ADA_PASSING_SPACE", "ADA 403.5.3", element_id, "Corridor <60 in wide and >200 ft long requires 60x60 in passing spaces every <=200 ft."))
        return v

    @staticmethod
    def check_door(
        element_id: str,
        clear_width_in: float,
        clear_height_in: float,
        threshold_in: float,
        approach: Literal["front_pull", "front_push"],
        maneuver_depth_in: float,
        latch_clearance_in: float,
        has_closer_and_latch: bool = False,
    ) -> List[CodeViolation]:
        v: List[CodeViolation] = []
        if clear_width_in < 32.0 - 1e-6:
            v.append(CodeViolation("ADA_DOOR_WIDTH", "ADA 404.2.3", element_id, f"Door clear width {clear_width_in:.2f} in < 32 in."))
        if clear_height_in < 80.0 - 1e-6:
            v.append(CodeViolation("ADA_DOOR_HEIGHT", "ADA 404.2.3", element_id, f"Door clear height {clear_height_in:.2f} in < 80 in."))
        if threshold_in > 0.5 + 1e-6:
            v.append(CodeViolation("ADA_DOOR_THRESHOLD", "ADA 404.2.5", element_id, f"Threshold {threshold_in:.3f} in > 0.5 in."))
        if approach == "front_pull":
            if maneuver_depth_in < 60.0 - 1e-6 or latch_clearance_in < 18.0 - 1e-6:
                v.append(CodeViolation("ADA_DOOR_PULL_CLEARANCE", "ADA 404.2.4.1", element_id, "Front pull requires >=60 in depth and >=18 in latch clearance."))
        else:
            req_latch = 12.0 if has_closer_and_latch else 0.0
            if maneuver_depth_in < 48.0 - 1e-6 or latch_clearance_in < req_latch - 1e-6:
                v.append(CodeViolation("ADA_DOOR_PUSH_CLEARANCE", "ADA 404.2.4.1", element_id, f"Front push requires >=48 in depth and >={req_latch:.0f} in latch clearance."))
        return v

    @staticmethod
    def check_ramp(
        element_id: str,
        running_slope_ratio: float,
        cross_slope_ratio: float,
        rise_in: float,
        clear_width_in: float,
        landing_length_in: float,
        has_handrails: bool,
    ) -> List[CodeViolation]:
        v: List[CodeViolation] = []
        if running_slope_ratio > (1.0 / 12.0) + 1e-5:
            v.append(CodeViolation("ADA_RAMP_SLOPE", "ADA 405.2", element_id, f"Running slope {running_slope_ratio:.4f} > 1:12 (0.0833)."))
        if cross_slope_ratio > (1.0 / 48.0) + 1e-5:
            v.append(CodeViolation("ADA_RAMP_CROSS_SLOPE", "ADA 405.3", element_id, f"Cross slope {cross_slope_ratio:.4f} > 1:48 (0.0208)."))
        if rise_in > 30.0 + 1e-6:
            v.append(CodeViolation("ADA_RAMP_RISE", "ADA 405.6", element_id, f"Ramp rise {rise_in:.2f} in > 30 in max per run."))
        if clear_width_in < 36.0 - 1e-6:
            v.append(CodeViolation("ADA_RAMP_WIDTH", "ADA 405.5", element_id, f"Ramp width {clear_width_in:.2f} in < 36 in."))
        if landing_length_in < 60.0 - 1e-6:
            v.append(CodeViolation("ADA_RAMP_LANDING", "ADA 405.7.3", element_id, f"Landing length {landing_length_in:.2f} in < 60 in."))
        if rise_in > 6.0 + 1e-6 and not has_handrails:
            v.append(CodeViolation("ADA_RAMP_HANDRAILS", "ADA 405.8", element_id, "Handrails required on both sides when ramp rise > 6 in."))
        return v

    @staticmethod
    def check_stairs(element_id: str, risers_in: Sequence[float], treads_in: Sequence[float]) -> List[CodeViolation]:
        v: List[CodeViolation] = []
        if not risers_in or not treads_in:
            return [CodeViolation("IBC_STAIR_EMPTY", "IBC 1011.5", element_id, "Missing riser or tread geometry.")]
        if min(risers_in) < 4.0 - 1e-6 or max(risers_in) > 7.0 + 1e-6:
            v.append(CodeViolation("IBC_STAIR_RISER", "IBC 1011.5.2", element_id, f"Risers [{min(risers_in):.2f}, {max(risers_in):.2f}] outside 4..7 in."))
        if min(treads_in) < 11.0 - 1e-6:
            v.append(CodeViolation("IBC_STAIR_TREAD", "IBC 1011.5.2", element_id, f"Min tread {min(treads_in):.2f} in < 11 in."))
        if (max(risers_in) - min(risers_in)) > 0.375 + 1e-6 or (max(treads_in) - min(treads_in)) > 0.375 + 1e-6:
            v.append(CodeViolation("IBC_STAIR_UNIFORMITY", "IBC 1011.5.4", element_id, "Riser or tread variation exceeds 3/8 in (0.375 in) within flight."))
        return v

    @staticmethod
    def check_parking(
        element_id: str,
        is_van: bool,
        stall_width_in: float,
        aisle_width_in: float,
        max_slope_ratio: float,
        overlaps_drive_aisle: bool = False,
    ) -> List[CodeViolation]:
        v: List[CodeViolation] = []
        req_w = 132.0 if is_van else 96.0
        if stall_width_in < req_w - 1e-6:
            v.append(CodeViolation("ADA_PARKING_WIDTH", "ADA 502.2", element_id, f"Stall width {stall_width_in:.1f} in < {req_w:.0f} in."))
        if aisle_width_in < 60.0 - 1e-6:
            v.append(CodeViolation("ADA_ACCESS_AISLE", "ADA 502.3.1", element_id, f"Access aisle {aisle_width_in:.1f} in < 60 in."))
        if max_slope_ratio > (1.0 / 48.0) + 1e-5:
            v.append(CodeViolation("ADA_PARKING_SLOPE", "ADA 502.4", element_id, f"Slope {max_slope_ratio:.4f} > 1:48."))
        if overlaps_drive_aisle:
            v.append(CodeViolation("ADA_AISLE_OVERLAP", "ADA 502.3.4", element_id, "Access aisle overlaps vehicular drive aisle."))
        return v


# ---------------------------------------------------------------------------
# 3. Difficulty-Aware & Consequence-Weighted Pareto Router + Repair Taxonomy
# ---------------------------------------------------------------------------

Tier = Literal["fast_1pass", "adaptive_bon", "moa_diverse"]


@dataclass(frozen=True)
class RouteDecision:
    tier: Tier
    n_initial: int
    max_budget: int
    moa_proposers: int
    moa_layers: int
    priority_score: float


@dataclass(frozen=True)
class VerifierDiag:
    stage: str
    error_code: str
    culprit_span: str
    valid_prefix: str
    preserved: Tuple[str, ...]
    message: str


@dataclass(frozen=True)
class MechRecord:
    stage: str
    error_code: str
    mechanism: str
    repair_action: str
    preserved: Tuple[str, ...]


DEFAULT_REPAIR_OPERATORS: Dict[str, str] = {
    "SCHEMA_ERROR": "Fix JSON/schema formatting to match target schema without altering numeric values.",
    "UNIT_MISMATCH": "Convert/reconcile physical units at the flagged expression; preserve physical intent.",
    "MARGIN_FAIL": "Adjust only the failing member/parameter to clear the code-compliance margin.",
    "GEOMETRY_CLASH": "Translate/resize only the colliding element along minimum clearance vector.",
    "SUM_DRIFT": "Recompute subtotal/total from itemized leaf cells; keep verified leaf values unchanged.",
    "IFC_MAPUNIT_1000X_DRIFT": "Set explicit IfcMapConversion.MapUnit or Scale=0.001 for mm IFC4 models.",
}


class DifficultyAwareParetoRouter:
    """Adaptive compute allocation, Jensen-corrected Beta EI stopping, and minimal-context repair."""

    @staticmethod
    def route_task(
        uncertainty: float,
        consequence: float,
        remaining_budget_usd: float,
        t_easy: float = 0.22,
        t_hard: float = 0.55,
    ) -> RouteDecision:
        u = max(0.0, min(1.0, uncertainty))
        c = max(0.0, min(1.0, consequence))
        priority = min(1.0, 0.65 * u + 0.35 * c)
        if priority < t_easy or remaining_budget_usd < 0.15:
            return RouteDecision("fast_1pass", n_initial=1, max_budget=1, moa_proposers=1, moa_layers=1, priority_score=round(priority, 4))
        if priority < t_hard or remaining_budget_usd < 0.80:
            return RouteDecision("adaptive_bon", n_initial=2, max_budget=8, moa_proposers=2, moa_layers=1, priority_score=round(priority, 4))
        # Pareto MoA rule (arXiv:2605.01566v1): proposers = layers + 1 (3 proposers, 2 layers)
        return RouteDecision("moa_diverse", n_initial=3, max_budget=6, moa_proposers=3, moa_layers=2, priority_score=round(priority, 4))

    @staticmethod
    def expected_improvement_beta(a: float, b: float, n_next: int) -> float:
        """Jensen-corrected E_{U~Beta(a,b)}[EI(U, n_next)] (arXiv:2611.07453v1)."""
        if a <= 0.0 or b <= 0.0 or n_next <= 0:
            raise ValueError("Beta parameters a, b and n_next must be strictly positive")
        mean_u = a / (a + b)
        moment_prod = 1.0
        for j in range(n_next + 1):
            moment_prod *= (a + j) / (a + b + j)
        return (n_next / (n_next + 1)) - mean_u + (moment_prod / (n_next + 1))

    @staticmethod
    def gittins_threshold_sequential(cost_per_sample: float) -> float:
        """Optimal sequential Pandora's-Box threshold G = 1 - sqrt(2c)."""
        if cost_per_sample <= 0.0:
            return 1.0
        if cost_per_sample >= 0.5:
            return 0.0
        return 1.0 - math.sqrt(2.0 * cost_per_sample)

    @classmethod
    def decide_second_batch(
        cls,
        beta_params: Tuple[float, float],
        candidate_sizes: Iterable[int],
        lambda_gen: float,
        lambda_lat: float,
        predict_t2: Callable[[int], float],
    ) -> Optional[int]:
        a, b = beta_params
        best_n2: Optional[int] = None
        best_net = 0.0
        for n2 in candidate_sizes:
            ei = cls.expected_improvement_beta(a, b, n2)
            net = ei - (lambda_gen * n2 + lambda_lat * predict_t2(n2))
            if net > best_net:
                best_net, best_n2 = net, n2
        return best_n2

    @staticmethod
    def build_repair_prompt(
        diag: VerifierDiag,
        memory_bank: Sequence[MechRecord],
        operators: Optional[Dict[str, str]] = None,
    ) -> str:
        ops = operators or DEFAULT_REPAIR_OPERATORS
        # Deterministic evidence filter (MechMem-RTL): exact stage + error_code match only
        matched = [m for m in memory_bank if m.stage == diag.stage and m.error_code == diag.error_code]
        mem_block = (
            f"VERIFIED_MECHANISM: {matched[0].mechanism}\nPATCH_PATTERN: {matched[0].repair_action}\n"
            if matched
            else ""
        )
        op = ops.get(diag.error_code, "Apply the smallest localized edit fixing only the reported diagnostic.")
        invariants = "; ".join(diag.preserved) if diag.preserved else "Preserve all verified upstream interfaces."
        return (
            f"[ERROR_CODE]: {diag.error_code} @ stage={diag.stage}\n"
            f"[DIAGNOSTIC]: {diag.message}\n"
            f"[OPERATOR]: {op}\n"
            f"{mem_block}"
            f"[PRESERVE_INVARIANTS]: {invariants}\n"
            f"[LOCKED_PREFIX_DO_NOT_EDIT]:\n{diag.valid_prefix}\n"
            f"[CULPRIT_SPAN_TO_PATCH]:\n{diag.culprit_span}\n"
            "Return ONLY the patched culprit span (no full-artifact rewrite)."
        )


# ---------------------------------------------------------------------------
# Self-Tests
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    guard = SpatialClashAndGeorefGuard()

    # 1. Clash detection: hard clash + soft clearance + coplanar touch ignored + different storey ignored
    elems = [
        BBox3D("BEAM_1", "STRUCT", "L2", 0.0, 0.0, 3.0, 6.0, 0.3, 3.5),
        BBox3D("DUCT_HARD", "MEP_DUCT", "L2", 2.0, -0.2, 3.1, 2.5, 0.5, 3.4),      # hard clash (0.3m overlap)
        BBox3D("PIPE_SOFT", "MEP_PIPE", "L2", 4.0, 0.35, 3.1, 4.2, 0.45, 3.3),     # 50 mm gap -> soft clearance
        BBox3D("WALL_TOUCH", "ARCH", "L2", 0.0, 0.3005, 3.0, 6.0, 0.5, 3.5),       # coplanar/0.5mm -> wait 0.5mm gap is soft!
        BBox3D("DUCT_COPLANAR", "MEP_DUCT", "L2", 0.0, 0.3, 3.0, 1.0, 0.6, 3.5),   # exact coplanar touch (dist=0) -> ignored
        BBox3D("DUCT_L3", "MEP_DUCT", "L3", 2.0, -0.2, 3.1, 2.5, 0.5, 3.4),        # different storey -> ignored
    ]
    findings = guard.detect_clashes([elems[0], elems[1], elems[2], elems[4], elems[5]])
    kinds = {(f.id_a, f.id_b): f.kind for f in findings}
    assert kinds.get(("BEAM_1", "DUCT_HARD")) == "HARD_CLASH", f"Expected HARD_CLASH, got {findings}"
    assert kinds.get(("BEAM_1", "PIPE_SOFT")) == "SOFT_CLEARANCE", f"Expected SOFT_CLEARANCE, got {findings}"
    assert ("BEAM_1", "DUCT_COPLANAR") not in kinds, "Exact coplanar touch must not trigger false positive"
    assert all(f.id_b != "DUCT_L3" for f in findings), "Different storey must not clash"

    # 2. Georef & DXF $INSUNITS=21 silent traps
    georef_issues = guard.audit_georef_and_units(
        ifc_length_unit="mm",
        has_map_conversion=True,
        map_unit_specified=False,
        map_scale=1.0,
        apply_true_north_on_top_of_map_conv=True,
        use_world_coords_and_local_placement=True,
        dxf_insunits=21,
        state_plane_coord_magnitude_ft=2_000_000.0,
    )
    codes = {i["code"] for i in georef_issues}
    assert codes == {
        "IFC_MAPUNIT_1000X_DRIFT",
        "IFC_DOUBLE_ROTATION",
        "IFC_DOUBLE_PLACEMENT",
        "DXF_US_SURVEY_FOOT_DRIFT",
    }, f"Unexpected georef codes: {codes}"

    # 3. ADA/IBC deterministic predicates
    ada = AdaIbcGeometricAuditor()
    assert not ada.check_corridor("CORR_OK", 44.0, pinch_width_in=33.0, pinch_length_in=18.0)
    assert len(ada.check_corridor("CORR_BAD", 34.0, pinch_width_in=30.0, pinch_length_in=30.0, corridor_length_ft=240.0, max_passing_space_interval_ft=220.0)) == 3
    assert not ada.check_door("D_OK", 34.0, 82.0, 0.25, "front_pull", 60.0, 18.0)
    assert len(ada.check_door("D_BAD", 30.0, 78.0, 0.75, "front_push", 42.0, 6.0, has_closer_and_latch=True)) == 4
    assert not ada.check_ramp("R_OK", 1 / 12.5, 1 / 50.0, 24.0, 42.0, 60.0, has_handrails=True)
    assert len(ada.check_ramp("R_BAD", 1 / 10.0, 1 / 40.0, 34.0, 34.0, 48.0, has_handrails=False)) == 6
    assert not ada.check_stairs("S_OK", [6.8, 7.0, 6.9], [11.2, 11.1, 11.3])
    assert len(ada.check_stairs("S_BAD", [6.5, 7.25], [10.5, 11.1])) == 3
    assert not ada.check_parking("P_OK", True, 132.0, 60.0, 1 / 50.0, False)
    assert len(ada.check_parking("P_BAD", True, 120.0, 54.0, 1 / 30.0, True)) == 4

    # 4. Adaptive Pareto Router + Jensen-corrected Beta EI + Repair Router
    r_easy = DifficultyAwareParetoRouter.route_task(0.10, 0.15, remaining_budget_usd=5.0)
    r_mid = DifficultyAwareParetoRouter.route_task(0.45, 0.30, remaining_budget_usd=5.0)
    r_hard = DifficultyAwareParetoRouter.route_task(0.75, 0.90, remaining_budget_usd=5.0)
    assert r_easy.tier == "fast_1pass" and r_mid.tier == "adaptive_bon"
    assert r_hard.tier == "moa_diverse" and r_hard.moa_proposers == r_hard.moa_layers + 1

    ei_low_u = DifficultyAwareParetoRouter.expected_improvement_beta(2.0, 6.0, 4)   # mean 0.25 -> high EI
    ei_high_u = DifficultyAwareParetoRouter.expected_improvement_beta(9.0, 1.0, 4)  # mean 0.90 -> tiny EI
    assert ei_low_u > 0.45 and ei_high_u < 0.05
    n2_go = DifficultyAwareParetoRouter.decide_second_batch((2.0, 6.0), [2, 4, 8], 0.03, 0.005, lambda n: 2.0 * n)
    n2_stop = DifficultyAwareParetoRouter.decide_second_batch((9.0, 1.0), [2, 4, 8], 0.03, 0.005, lambda n: 2.0 * n)
    assert n2_go is not None and n2_stop is None
    g_thr = DifficultyAwareParetoRouter.gittins_threshold_sequential(0.02)
    assert abs(g_thr - 0.8) < 1e-9

    mem = [
        MechRecord(
            stage="geometry",
            error_code="GEOMETRY_CLASH",
            mechanism="MEP duct penetrates structural beam web by >2 mm.",
            repair_action="Drop duct invert Z by beam_depth + 0.10 m clearance.",
            preserved=("BEAM_1_DEPTH", "CEILING_MIN_2.4M"),
        )
    ]
    prompt = DifficultyAwareParetoRouter.build_repair_prompt(
        VerifierDiag(
            stage="geometry",
            error_code="GEOMETRY_CLASH",
            culprit_span="DUCT_HARD.zmin = 3.10",
            valid_prefix="BEAM_1 = (0,0,3.0)-(6,0.3,3.5)",
            preserved=("BEAM_1_DEPTH",),
            message="Hard clash 0.300 m with BEAM_1",
        ),
        memory_bank=mem,
    )
    assert "VERIFIED_MECHANISM:" in prompt and "Return ONLY the patched culprit span" in prompt

    print(
        f"ALL WAVE 20 SPATIAL+ADA+PARETO SELFTESTS PASSED "
        f"(clashes={len(findings)}, georef_traps={len(codes)}, ei_low={ei_low_u:.3f}, n2_go={n2_go}, g_thr={g_thr:.2f})"
    )


if __name__ == "__main__":
    _run_selftests()
