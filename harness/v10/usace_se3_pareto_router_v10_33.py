"""APEX-HERMES v10.33 (Wave 47): USACE Hydraulic Uplift / Seepage / Cracked-Base
Gravity Dam Verifier, 3D SE(3) & Watertight BIM/CAD Mesh Topology Verifier, and
Pareto Verifier-Gated Test-Time Compute Budget Router.

Pure Python standard library (zero external dependencies).

Verified Standards & 2025-2026 Non-Kaggle Research Sources:
1. USACE EM 1110-2-2200, EM 1110-2-1901, FERC Ch. III, Lane's Weighted Creep,
   Khosla Exit Gradient, Terzaghi Cofferdam Heave:
   - https://www.publications.usace.army.mil/portals/76/publications/engineermanuals/em_1110-2-2200.pdf
   - https://www.ferc.gov/sites/default/files/2020-04/chap3.pdf
   - https://www.publications.usace.army.mil/portals/76/publications/engineermanuals/em_1110-2-1901.pdf
2. 3D SE(3)/SO(3) Frame Invariance, Autodesk DXF Arbitrary Axis Algorithm (1/64),
   and Closed-Mesh Watertightness / Signed Volume (Zhang & Chen, CGAL, Trimesh, IfcOpenShell):
   - https://ezdxf.readthedocs.io/en/stable/concepts/ocs.html
   - https://www.steptools.com/stds/ifc/html/t_ifcaxis2placement3d.html
   - https://github.com/IfcOpenShell/benchmark
3. Pareto Test-Time Compute Allocation & Verifier-Gated Stopping (2025-2026):
   - PRICE (arXiv:2612.23018), AdaCompute-LLM (arXiv:2604.14853),
     UAB (arXiv:2605.26849), When Does Feedback Help? (arXiv:2612.02313),
     SHP (arXiv:2606.27009), MIST-RL (arXiv:2603.01409),
     BEST-Route (arXiv:2506.22716), Inference-Time Reward Hacking (NeurIPS 2025).
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple


# =============================================================================
# 1. USACE Hydraulic Uplift, Seepage (Lane/Khosla/Terzaghi) & Gravity Dam
# =============================================================================

LANE_MIN_CREEP_RATIO: Dict[str, float] = {
    "very_fine_sand_silt": 8.5,
    "fine_sand": 7.0,
    "medium_sand": 6.0,
    "coarse_sand": 5.0,
    "fine_gravel": 4.0,
    "medium_gravel": 3.5,
    "coarse_gravel": 3.0,
    "soft_clay": 3.0,
    "boulders_cobbles": 2.5,
    "medium_clay": 2.0,
    "hard_clay": 1.8,
    "very_hard_clay": 1.6,
}


@dataclass
class GravityDamResult:
    passed: bool
    uplift_force: float
    uplift_moment_toe: float
    v_net: float
    h_net: float
    x_r: float
    eccentricity: float
    cracked_base: bool
    l_eff: float
    sigma_max: float
    sigma_heel: float
    fs_sliding: float
    fs_overturning: float
    u_drain: Optional[float]
    blocking_errors: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class SeepagePipingResult:
    passed: bool
    l_weighted: float
    c_w: float
    c_w_required: float
    i_critical: float
    i_exit: float
    fs_piping: float
    fs_heave: Optional[float]
    blocking_errors: List[Dict[str, Any]] = field(default_factory=list)


class USACEHydraulicUpliftAndDamVerifier:
    """Deterministic USACE EM 1110-2-2200 / EM 1110-2-1901 verifier."""

    @staticmethod
    def verify_gravity_dam(
        base_width_b: float,
        w_total: float,
        m_res_no_u: float,
        h1: float,
        h2: float,
        phi_deg: float,
        c_kpa: float = 0.0,
        x_d: Optional[float] = None,
        drain_effectiveness: float = 2.0 / 3.0,
        gamma_w: float = 9.81,
        claimed_uplift: Optional[float] = None,
        claimed_sigma_max: Optional[float] = None,
        claimed_fs_sliding: Optional[float] = None,
        claimed_u_drain: Optional[float] = None,
        rel_tol: float = 0.02,
    ) -> GravityDamResult:
        errors: List[Dict[str, Any]] = []
        if base_width_b <= 0.0 or w_total <= 0.0 or h1 < h2 or h2 < 0.0:
            raise ValueError("Invalid dam geometry or water heads.")
        if x_d is not None and not (0.0 < x_d < base_width_b):
            raise ValueError("Drain distance x_d must lie strictly within (0, B).")

        p1 = 0.5 * gamma_w * (h1 ** 2)
        p2 = 0.5 * gamma_w * (h2 ** 2)
        h_net = p1 - p2
        m_ot_h = p1 * (h1 / 3.0)

        u1 = gamma_w * h1
        u2 = gamma_w * h2
        u_drain: Optional[float] = None
        if x_d is None:
            u_force = 0.5 * (u1 + u2) * base_width_b
            m_u = (u2 * base_width_b) * (base_width_b / 2.0) + 0.5 * (u1 - u2) * base_width_b * (2.0 * base_width_b / 3.0)
        else:
            u_drain = gamma_w * (h2 + (1.0 - drain_effectiveness) * (h1 - h2))
            u_seg1 = 0.5 * (u1 + u_drain) * x_d
            x1_toe = base_width_b - (x_d / 3.0) * (u1 + 2.0 * u_drain) / max(u1 + u_drain, 1e-12)
            l2 = base_width_b - x_d
            u_seg2 = 0.5 * (u_drain + u2) * l2
            x2_toe = (l2 / 3.0) * (2.0 * u_drain + u2) / max(u_drain + u2, 1e-12)
            u_force = u_seg1 + u_seg2
            m_u = u_seg1 * x1_toe + u_seg2 * x2_toe

        v_net = w_total - u_force
        if v_net <= 0.0:
            errors.append({"code": "USACE_UPLIFT_DAM_FAIL", "message": f"Net vertical force <= 0 (V_net={v_net:.2f})."})
            return GravityDamResult(False, u_force, m_u, v_net, h_net, 0.0, base_width_b / 2.0, True, 0.0, float("inf"), 0.0, 0.0, 0.0, u_drain, errors)

        x_r = (m_res_no_u - m_ot_h - m_u) / v_net
        ecc = base_width_b / 2.0 - x_r
        cracked = abs(ecc) > (base_width_b / 6.0)
        if not cracked:
            l_eff = base_width_b
            sigma_max = (v_net / base_width_b) * (1.0 + 6.0 * abs(ecc) / base_width_b)
            sigma_heel = (v_net / base_width_b) * (1.0 - 6.0 * abs(ecc) / base_width_b)
        else:
            l_eff = max(0.0, 3.0 * (base_width_b / 2.0 - ecc))
            sigma_max = (2.0 * v_net / l_eff) if l_eff > 0.0 else float("inf")
            sigma_heel = 0.0

        fs_sliding = (v_net * math.tan(math.radians(phi_deg)) + c_kpa * l_eff) / max(h_net, 1e-12)
        fs_overturning = m_res_no_u / max(m_ot_h + m_u, 1e-12)

        def _chk(name: str, claimed: Optional[float], ref: float, hint: str = "") -> None:
            if claimed is None:
                return
            if not math.isfinite(claimed) or abs(claimed - ref) / max(abs(ref), 1e-12) > rel_tol:
                errors.append({
                    "code": "USACE_UPLIFT_DAM_FAIL",
                    "field": name,
                    "message": f"{name} mismatch: claimed={claimed:.4f} vs USACE={ref:.4f}. {hint}".strip(),
                })

        _chk("U", claimed_uplift, u_force)
        if claimed_u_drain is not None and u_drain is not None:
            wrong_no_h2 = (1.0 - drain_effectiveness) * gamma_w * h1
            hint = "TRAP: omitted tailwater H2 in drain uplift u_D." if abs(claimed_u_drain - wrong_no_h2) / max(wrong_no_h2, 1e-12) < 0.03 else ""
            _chk("u_D", claimed_u_drain, u_drain, hint)
        if claimed_sigma_max is not None:
            uncracked_wrong = (v_net / base_width_b) * (1.0 + 6.0 * abs(ecc) / base_width_b)
            hint = "TRAP: applied uncracked base stress formula when e > B/6." if cracked and abs(claimed_sigma_max - uncracked_wrong) / max(uncracked_wrong, 1e-12) < 0.02 else ""
            _chk("sigma_max", claimed_sigma_max, sigma_max, hint)
        if claimed_fs_sliding is not None:
            wrong_no_u = (w_total * math.tan(math.radians(phi_deg)) + c_kpa * base_width_b) / max(h_net, 1e-12)
            hint = "TRAP: forgot uplift U subtracts from normal force W in sliding FS." if abs(claimed_fs_sliding - wrong_no_u) / max(wrong_no_u, 1e-12) < 0.03 else ""
            _chk("FS_sliding", claimed_fs_sliding, fs_sliding, hint)

        return GravityDamResult(
            passed=(len(errors) == 0),
            uplift_force=u_force,
            uplift_moment_toe=m_u,
            v_net=v_net,
            h_net=h_net,
            x_r=x_r,
            eccentricity=ecc,
            cracked_base=cracked,
            l_eff=l_eff,
            sigma_max=sigma_max,
            sigma_heel=sigma_heel,
            fs_sliding=fs_sliding,
            fs_overturning=fs_overturning,
            u_drain=u_drain,
            blocking_errors=errors,
        )

    @staticmethod
    def verify_weir_seepage_and_heave(
        delta_h: float,
        l_vertical: float,
        l_horizontal: float,
        soil_class: str,
        g_s: float = 2.65,
        void_ratio_e: float = 0.65,
        d_downstream_cutoff: Optional[float] = None,
        i_exit_override: Optional[float] = None,
        cofferdam_depth_d: Optional[float] = None,
        gamma_sat: Optional[float] = None,
        h_a_tip: Optional[float] = None,
        gamma_w: float = 9.81,
        claimed_cw: Optional[float] = None,
        claimed_fs_piping: Optional[float] = None,
        claimed_fs_heave: Optional[float] = None,
        rel_tol: float = 0.02,
    ) -> SeepagePipingResult:
        errors: List[Dict[str, Any]] = []
        if delta_h <= 0.0 or soil_class not in LANE_MIN_CREEP_RATIO:
            raise ValueError("Invalid delta_h or unknown Lane soil_class.")

        l_w = l_vertical + (l_horizontal / 3.0)
        c_w = l_w / delta_h
        c_w_req = LANE_MIN_CREEP_RATIO[soil_class]
        i_c = (g_s - 1.0) / (1.0 + void_ratio_e)

        if i_exit_override is not None:
            i_exit = float(i_exit_override)
        elif d_downstream_cutoff is not None and d_downstream_cutoff > 0.0:
            alpha = l_horizontal / d_downstream_cutoff
            lam = 0.5 * (1.0 + math.sqrt(1.0 + alpha ** 2))
            i_exit = (delta_h / d_downstream_cutoff) / (math.pi * math.sqrt(lam))
        else:
            i_exit = 1.0 / max(c_w, 1e-12)

        fs_piping = i_c / max(i_exit, 1e-12)

        fs_heave: Optional[float] = None
        if cofferdam_depth_d is not None and gamma_sat is not None:
            gamma_prime = gamma_sat - gamma_w
            h_a = h_a_tip if h_a_tip is not None else (0.5 * delta_h)
            fs_heave = (gamma_prime * cofferdam_depth_d) / max(gamma_w * h_a, 1e-12)

        if claimed_cw is not None and abs(claimed_cw - c_w) / max(c_w, 1e-12) > rel_tol:
            bligh_cw = (l_vertical + l_horizontal) / delta_h
            hint = "TRAP: omitted 1/3 horizontal weight in Lane's Lw (used Bligh's unweighted creep)." if abs(claimed_cw - bligh_cw) / max(bligh_cw, 1e-12) < 0.03 else ""
            errors.append({"code": "USACE_SEEPAGE_PIPING_FAIL", "field": "C_w", "message": f"C_w mismatch: claimed={claimed_cw:.3f} vs Lane={c_w:.3f}. {hint}".strip()})

        if claimed_fs_piping is not None and abs(claimed_fs_piping - fs_piping) / max(fs_piping, 1e-12) > rel_tol:
            errors.append({"code": "USACE_SEEPAGE_PIPING_FAIL", "field": "FS_piping", "message": f"FS_piping mismatch: claimed={claimed_fs_piping:.3f} vs ref={fs_piping:.3f}."})

        if claimed_fs_heave is not None and fs_heave is not None and abs(claimed_fs_heave - fs_heave) / max(fs_heave, 1e-12) > rel_tol:
            wrong_sat = (gamma_sat * cofferdam_depth_d) / max(gamma_w * (h_a_tip if h_a_tip is not None else 0.5 * delta_h), 1e-12)
            hint = "TRAP: used total gamma_sat instead of buoyant gamma' in Terzaghi heave." if abs(claimed_fs_heave - wrong_sat) / max(wrong_sat, 1e-12) < 0.03 else ""
            errors.append({"code": "USACE_SEEPAGE_PIPING_FAIL", "field": "FS_heave", "message": f"FS_heave mismatch: claimed={claimed_fs_heave:.3f} vs ref={fs_heave:.3f}. {hint}".strip()})

        if c_w < c_w_req:
            errors.append({"code": "USACE_SEEPAGE_PIPING_FAIL", "field": "C_w_code", "message": f"Lane C_w={c_w:.2f} < required {c_w_req:.2f} for {soil_class}."})

        return SeepagePipingResult(
            passed=(len(errors) == 0),
            l_weighted=l_w,
            c_w=c_w,
            c_w_required=c_w_req,
            i_critical=i_c,
            i_exit=i_exit,
            fs_piping=fs_piping,
            fs_heave=fs_heave,
            blocking_errors=errors,
        )


# =============================================================================
# 2. 3D SE(3) Frame Invariance, DXF OCS (1/64) & Watertight Mesh Topology
# =============================================================================

Vec3 = Tuple[float, float, float]
Mat3 = Sequence[Sequence[float]]


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _norm(a: Vec3) -> float:
    return math.sqrt(_dot(a, a))


def _normalize(a: Vec3) -> Vec3:
    n = _norm(a)
    if n <= 0.0:
        raise ValueError("Cannot normalize zero vector.")
    return (a[0] / n, a[1] / n, a[2] / n)


@dataclass
class MeshTopologyResult:
    passed: bool
    is_watertight: bool
    is_oriented_manifold: bool
    signed_volume: float
    surface_area: float
    chi: int
    genus: Optional[int]
    min_triangle_area: float
    blocking_errors: List[Dict[str, Any]] = field(default_factory=list)


class SE3GeometryAndMeshTopologyVerifier:
    """Deterministic 3D SO(3)/SE(3), DXF OCS (1/64), and closed-mesh verifier."""

    DXF_THRESHOLD: float = 1.0 / 64.0

    @staticmethod
    def verify_so3_rotation(r_mat: Mat3, eps: float = 1e-7) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        rtr = [
            [sum(r_mat[k][i] * r_mat[k][j] for k in range(3)) for j in range(3)]
            for i in range(3)
        ]
        ortho_err = math.sqrt(
            sum((rtr[i][j] - (1.0 if i == j else 0.0)) ** 2 for i in range(3) for j in range(3))
        )
        det = (
            r_mat[0][0] * (r_mat[1][1] * r_mat[2][2] - r_mat[1][2] * r_mat[2][1])
            - r_mat[0][1] * (r_mat[1][0] * r_mat[2][2] - r_mat[1][2] * r_mat[2][0])
            + r_mat[0][2] * (r_mat[1][0] * r_mat[2][1] - r_mat[1][1] * r_mat[2][0])
        )
        if ortho_err > eps:
            errors.append({"code": "SE3_FRAME_INVARIANCE_FAIL", "message": f"Non-orthonormal rotation: ||R^T R - I||_F={ortho_err:.3e} > {eps:.1e}."})
        if abs(det - 1.0) > eps:
            trap = "TRAP: improper reflection det(R)=-1 flips normals and signed volume." if abs(det + 1.0) <= 1e-3 else ""
            errors.append({"code": "SE3_FRAME_INVARIANCE_FAIL", "message": f"Invalid handedness det(R)={det:.6f} != +1. {trap}".strip()})
        return {
            "passed": len(errors) == 0,
            "ortho_err": ortho_err,
            "det": det,
            "blocking_errors": errors,
        }

    @classmethod
    def dxf_ocs_basis(cls, normal: Vec3) -> Tuple[Vec3, Vec3, Vec3]:
        """Autodesk DXF Arbitrary Axis Algorithm (strict < 1/64 threshold)."""
        az = _normalize(normal)
        w = (0.0, 1.0, 0.0) if (abs(az[0]) < cls.DXF_THRESHOLD and abs(az[1]) < cls.DXF_THRESHOLD) else (0.0, 0.0, 1.0)
        ax = _normalize(_cross(w, az))
        ay = _normalize(_cross(az, ax))
        return ax, ay, az

    @staticmethod
    def verify_closed_mesh(
        verts: Sequence[Vec3],
        faces: Sequence[Tuple[int, int, int]],
        area_eps: float = 1e-12,
        require_positive_volume: bool = True,
        transform_r: Optional[Mat3] = None,
        transform_t: Optional[Vec3] = None,
    ) -> MeshTopologyResult:
        errors: List[Dict[str, Any]] = []
        if not verts or not faces:
            raise ValueError("Mesh must have non-empty vertices and triangular faces.")

        if transform_r is not None:
            so3 = SE3GeometryAndMeshTopologyVerifier.verify_so3_rotation(transform_r)
            if not so3["passed"]:
                errors.extend(so3["blocking_errors"])
            t = transform_t if transform_t is not None else (0.0, 0.0, 0.0)
            verts_eval = [
                (
                    transform_r[0][0] * v[0] + transform_r[0][1] * v[1] + transform_r[0][2] * v[2] + t[0],
                    transform_r[1][0] * v[0] + transform_r[1][1] * v[1] + transform_r[1][2] * v[2] + t[1],
                    transform_r[2][0] * v[0] + transform_r[2][1] * v[1] + transform_r[2][2] * v[2] + t[2],
                )
                for v in verts
            ]
        else:
            verts_eval = list(verts)

        directed: Counter = Counter()
        undirected: Counter = Counter()
        ref = verts_eval[0]  # Shift to v0 to eliminate float64 UTM cancellation
        vol = 0.0
        area = 0.0
        min_area = float("inf")
        used_verts = set()

        for i, j, k in faces:
            used_verts.update((i, j, k))
            for u, v in ((i, j), (j, k), (k, i)):
                directed[(u, v)] += 1
                undirected[(min(u, v), max(u, v))] += 1
            v0, v1, v2 = verts_eval[i], verts_eval[j], verts_eval[k]
            a_f = 0.5 * _norm(_cross(_sub(v1, v0), _sub(v2, v0)))
            area += a_f
            min_area = min(min_area, a_f)
            r0, r1, r2 = _sub(v0, ref), _sub(v1, ref), _sub(v2, ref)
            vol += _dot(r0, _cross(r1, r2)) / 6.0

        is_watertight = all(c == 2 for c in undirected.values())
        is_oriented = is_watertight and all(
            directed[(u, v)] == 1 and directed[(v, u)] == 1 for u, v in undirected
        )
        chi = len(used_verts) - len(undirected) + len(faces)
        genus = (2 - chi) // 2 if (is_oriented and chi % 2 == 0) else None

        if not is_watertight:
            errors.append({"code": "MESH_TOPOLOGY_OR_VOLUME_FAIL", "message": "Mesh is not watertight (boundary or non-manifold edges detected)."})
        elif not is_oriented:
            errors.append({"code": "MESH_TOPOLOGY_OR_VOLUME_FAIL", "message": "Inconsistent face winding (half-edges not opposite)."})
        if min_area <= area_eps:
            errors.append({"code": "MESH_TOPOLOGY_OR_VOLUME_FAIL", "message": f"Degenerate zero-area triangle detected (min_area={min_area:.3e})."})
        if require_positive_volume and vol <= 0.0:
            errors.append({"code": "MESH_TOPOLOGY_OR_VOLUME_FAIL", "message": f"Non-positive signed volume V={vol:.6f} (inverted winding or reflection)."})

        return MeshTopologyResult(
            passed=(len(errors) == 0),
            is_watertight=is_watertight,
            is_oriented_manifold=is_oriented,
            signed_volume=vol,
            surface_area=area,
            chi=chi,
            genus=genus,
            min_triangle_area=min_area,
            blocking_errors=errors,
        )


# =============================================================================
# 3. Pareto Verifier-Gated Test-Time Compute Budget Router
# =============================================================================

@dataclass(frozen=True)
class RouterDecision:
    action: str
    recommended_n: int
    expected_accuracy_at_1: float
    expected_accuracy_at_n: float
    expected_proxy_pass_at_n: float
    goodhart_gap_at_n: float
    marginal_gain_next: float
    marginal_roi_next: float
    single_shot_precision: float
    reason: str


class ParetoVerifierGatedBudgetRouter:
    """Pure-stdlib Pareto & verifier-precision-gated test-time compute router."""

    def __init__(
        self,
        min_kill_rate: float = 0.50,
        min_single_shot_precision: float = 0.55,
        high_confidence_base_p: float = 0.90,
        max_bon_n: int = 16,
        repair_cost_multiplier: float = 1.0,
        overopt_alpha: float = 0.0,
    ) -> None:
        self.min_kill_rate = min_kill_rate
        self.min_single_shot_precision = min_single_shot_precision
        self.high_confidence_base_p = high_confidence_base_p
        self.max_bon_n = max_bon_n
        self.repair_cost_multiplier = repair_cost_multiplier
        self.overopt_alpha = overopt_alpha

    @staticmethod
    def _validate_prob(val: float, name: str) -> float:
        if not (0.0 <= val <= 1.0):
            raise ValueError(f"{name} must be in [0, 1], got {val}")
        return val

    def expected_outcomes(
        self,
        n: int,
        base_p: float,
        kill_rate: float,
        verifier_recall: float = 1.0,
        return_rejected_fallback: bool = True,
    ) -> Tuple[float, float, float, float]:
        if n <= 0:
            return 0.0, 0.0, 0.0, 0.0
        p = self._validate_prob(base_p, "base_p")
        k_m = self._validate_prob(kill_rate, "kill_rate")
        r_v = self._validate_prob(verifier_recall, "verifier_recall")

        f_v = 1.0 - k_m
        a = p * r_v
        b = (1.0 - p) * f_v
        s = a + b
        q = max(0.0, 1.0 - s)

        precision = (a / s) if s > 0.0 else 0.0
        p_all_reject = q ** n
        proxy_pass = 1.0 - p_all_reject
        p_true_given_reject = (p * (1.0 - r_v)) / q if (return_rejected_fallback and q > 0.0) else 0.0
        true_acc = proxy_pass * precision + p_all_reject * p_true_given_reject

        if self.overopt_alpha > 0.0 and n > 1 and f_v > 0.0:
            true_acc = max(0.0, true_acc - self.overopt_alpha * f_v * math.log(n))

        goodhart_gap = max(0.0, proxy_pass - true_acc)
        return true_acc, proxy_pass, goodhart_gap, precision

    def route(
        self,
        base_p: float,
        kill_rate: float,
        remaining_budget: float,
        unit_cost: float,
        lambda_pareto: float,
        verifier_recall: float = 1.0,
        has_actionable_error_trace: bool = False,
        repair_success_prob: float = 0.35,
        difficulty_tier: str = "medium",
        max_allowed_n: Optional[int] = None,
    ) -> RouterDecision:
        p = self._validate_prob(base_p, "base_p")
        k_m = self._validate_prob(kill_rate, "kill_rate")
        r_v = self._validate_prob(verifier_recall, "verifier_recall")
        if unit_cost <= 0.0:
            raise ValueError(f"unit_cost must be > 0, got {unit_cost}")
        if lambda_pareto < 0.0:
            raise ValueError(f"lambda_pareto must be >= 0, got {lambda_pareto}")

        acc1, proxy1, gap1, prec1 = self.expected_outcomes(1, p, k_m, r_v)

        if remaining_budget < unit_cost:
            return RouterDecision(
                "BUDGET_EXHAUSTED_FALLBACK", 0, acc1, 0.0, 0.0, 0.0, 0.0, 0.0, prec1,
                f"remaining_budget={remaining_budget:.4f} < unit_cost={unit_cost:.4f}",
            )

        if k_m < self.min_kill_rate or (p > 0.0 and prec1 < self.min_single_shot_precision):
            return RouterDecision(
                "HALT_UNTRUSTED_VERIFIER", 1, acc1, acc1, proxy1, gap1, 0.0, 0.0, prec1,
                f"Verifier untrusted (kill_rate={k_m:.3f}, precision={prec1:.3f}); scaling N amplifies Goodhart false passes.",
            )

        n_cap = min(
            self.max_bon_n if max_allowed_n is None else max_allowed_n,
            int(remaining_budget // unit_cost),
        )
        if p >= self.high_confidence_base_p or n_cap == 1:
            return RouterDecision(
                "SINGLE_SHOT_SUFFICIENT", 1, acc1, acc1, proxy1, gap1, 0.0, 0.0, prec1,
                f"base_p={p:.3f} >= {self.high_confidence_base_p:.3f}" if p >= self.high_confidence_base_p else "Budget allows only 1 rollout.",
            )

        best_n, prev_acc = 1, acc1
        for k in range(1, n_cap):
            next_acc, _, _, _ = self.expected_outcomes(k + 1, p, k_m, r_v)
            delta = next_acc - prev_acc
            if delta > 0.0 and (delta / unit_cost) >= lambda_pareto:
                best_n, prev_acc = k + 1, next_acc
            else:
                break

        best_acc, best_proxy, best_gap, _ = self.expected_outcomes(best_n, p, k_m, r_v)
        next_delta = next_roi = 0.0
        if best_n < n_cap:
            nxt_acc, _, _, _ = self.expected_outcomes(best_n + 1, p, k_m, r_v)
            next_delta = nxt_acc - best_acc
            next_roi = next_delta / unit_cost

        repair_cost = unit_cost * self.repair_cost_multiplier
        if (
            has_actionable_error_trace
            and difficulty_tier.lower() in ("easy", "medium")
            and remaining_budget >= unit_cost + repair_cost
        ):
            repair_gain = (1.0 - p) * repair_success_prob * k_m
            repair_roi = repair_gain / repair_cost
            bon2_acc, _, _, _ = self.expected_outcomes(2, p, k_m, r_v)
            bon2_roi = (bon2_acc - acc1) / unit_cost
            if repair_roi >= lambda_pareto and repair_roi > bon2_roi:
                return RouterDecision(
                    "TARGETED_SELF_REPAIR", 2, acc1, min(1.0, acc1 + repair_gain),
                    proxy1 + (1.0 - proxy1) * repair_success_prob, gap1,
                    repair_gain, repair_roi, prec1,
                    f"Easy/medium with error trace: repair ROI ({repair_roi:.3f}) > BoN 1->2 ROI ({bon2_roi:.3f}).",
                )

        if best_n == 1:
            return RouterDecision(
                "SINGLE_SHOT_SUFFICIENT", 1, acc1, acc1, proxy1, gap1, next_delta, next_roi, prec1,
                f"Marginal ROI 1->2 ({next_roi:.4f}) < lambda_pareto={lambda_pareto:.4f}.",
            )

        return RouterDecision(
            f"ESCALATE_BEST_OF_N(n={best_n})", best_n, acc1, best_acc, best_proxy, best_gap,
            next_delta, next_roi, prec1,
            f"Optimal N*={best_n} (E[acc]={best_acc:.4f}, proxy={best_proxy:.4f}, Goodhart gap={best_gap:.4f}).",
        )


# =============================================================================
# 4. Self-Tests (Verified Against USACE Benchmarks, SE(3) & Pareto Router)
# =============================================================================

def _unit_cube() -> Tuple[List[Vec3], List[Tuple[int, int, int]]]:
    verts = [
        (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0),
        (0.0, 0.0, 1.0), (1.0, 0.0, 1.0), (1.0, 1.0, 1.0), (0.0, 1.0, 1.0),
    ]
    faces = [
        (0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7),
        (0, 1, 5), (0, 5, 4), (2, 3, 7), (2, 7, 6),
        (1, 2, 6), (1, 6, 5), (0, 4, 7), (0, 7, 3),
    ]
    return verts, faces


def _run_selftests() -> None:
    # 1. USACE Gravity Dam (Benchmark A with drains E=2/3 + Benchmark B cracked base)
    dam_b = USACEHydraulicUpliftAndDamVerifier.verify_gravity_dam(
        base_width_b=16.0, w_total=4572.75, m_res_no_u=47938.61,
        h1=18.0, h2=2.0, phi_deg=35.0, c_kpa=100.0, x_d=3.0, drain_effectiveness=2.0 / 3.0,
        claimed_uplift=967.92, claimed_u_drain=71.94, claimed_fs_sliding=2.6275,
    )
    assert dam_b.passed and not dam_b.cracked_base and abs(dam_b.uplift_force - 967.92) < 0.05

    dam_cracked = USACEHydraulicUpliftAndDamVerifier.verify_gravity_dam(
        base_width_b=12.0, w_total=3360.0, m_res_no_u=26560.0,
        h1=18.0, h2=0.0, phi_deg=35.0, c_kpa=0.0, x_d=None,
        claimed_sigma_max=412.72,
    )
    assert dam_cracked.passed and dam_cracked.cracked_base and abs(dam_cracked.sigma_max - 412.72) < 0.5

    # Sabotage: omit uplift in sliding FS + omit tailwater H2 in drain uplift
    dam_sab = USACEHydraulicUpliftAndDamVerifier.verify_gravity_dam(
        base_width_b=16.0, w_total=4572.75, m_res_no_u=47938.61,
        h1=18.0, h2=2.0, phi_deg=35.0, c_kpa=100.0, x_d=3.0, drain_effectiveness=2.0 / 3.0,
        claimed_u_drain=58.86, claimed_fs_sliding=3.059,
    )
    assert not dam_sab.passed and len(dam_sab.blocking_errors) == 2

    # Weir seepage (Lane + Khosla + Terzaghi heave)
    seep = USACEHydraulicUpliftAndDamVerifier.verify_weir_seepage_and_heave(
        delta_h=4.0, l_vertical=14.0, l_horizontal=30.0, soil_class="medium_sand",
        g_s=2.65, void_ratio_e=0.65, d_downstream_cutoff=4.0,
        cofferdam_depth_d=6.0, gamma_sat=19.5, h_a_tip=2.0,
        claimed_cw=6.0, claimed_fs_piping=6.502, claimed_fs_heave=2.963,
    )
    assert seep.passed and abs(seep.c_w - 6.0) < 1e-6 and abs(seep.fs_heave - 2.9633) < 0.01

    # 2. 3D SE(3) Geometry, DXF OCS 1/64 Boundary & Watertight Mesh
    verts, faces = _unit_cube()
    # Large UTM translation (1e6, -2e6, 3e6) + proper 90-deg Z rotation
    r_z90 = ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
    m_ok = SE3GeometryAndMeshTopologyVerifier.verify_closed_mesh(
        verts, faces, transform_r=r_z90, transform_t=(1e6, -2e6, 3e6)
    )
    assert m_ok.passed and abs(m_ok.signed_volume - 1.0) < 1e-9 and m_ok.chi == 2 and m_ok.genus == 0

    # Improper reflection trap (det=-1) flips V -> -1.0 and fails SO(3)
    r_refl = ((-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    m_refl = SE3GeometryAndMeshTopologyVerifier.verify_closed_mesh(verts, faces, transform_r=r_refl)
    assert not m_refl.passed and m_refl.signed_volume < 0.0

    # DXF Arbitrary Axis 1/64 boundary check
    ax_lo, _, _ = SE3GeometryAndMeshTopologyVerifier.dxf_ocs_basis((0.015624, 0.0, math.sqrt(1.0 - 0.015624 ** 2)))
    ax_eq, _, _ = SE3GeometryAndMeshTopologyVerifier.dxf_ocs_basis((0.015625, 0.0, math.sqrt(1.0 - 0.015625 ** 2)))
    assert abs(ax_lo[0]) > 0.99 and abs(ax_eq[1]) > 0.99

    # 3. ParetoVerifierGatedBudgetRouter
    router = ParetoVerifierGatedBudgetRouter()
    d_halt = router.route(base_p=0.25, kill_rate=0.35, remaining_budget=1.0, unit_cost=0.10, lambda_pareto=0.5)
    d_rep = router.route(base_p=0.45, kill_rate=0.95, remaining_budget=1.0, unit_cost=0.10, lambda_pareto=0.5, has_actionable_error_trace=True, repair_success_prob=0.55, difficulty_tier="medium")
    d_bon = router.route(base_p=0.30, kill_rate=0.95, remaining_budget=1.0, unit_cost=0.10, lambda_pareto=0.5, difficulty_tier="hard")
    assert d_halt.action == "HALT_UNTRUSTED_VERIFIER"
    assert d_rep.action == "TARGETED_SELF_REPAIR"
    assert d_bon.action.startswith("ESCALATE_BEST_OF_N(n=") and d_bon.recommended_n >= 4

    print(
        f"WAVE 47 (v10.33) SELFTESTS PASSED "
        f"(USACE U={dam_b.uplift_force:.2f}kN/m cracked_smax={dam_cracked.sigma_max:.2f}kPa Cw={seep.c_w:.2f}, "
        f"SE3 V_utm={m_ok.signed_volume:.6f} refl_caught=True, "
        f"ParetoRouter halt={d_halt.action} rep={d_rep.action} bon={d_bon.action})"
    )


if __name__ == "__main__":
    _run_selftests()
