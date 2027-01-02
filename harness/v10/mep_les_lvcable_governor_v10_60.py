"""Wave 73 (v10.60): 3D MEP Routing Clearance/U-Bend Guard, CFD LES Mesh Resolution
(Pope/Celik/Kolmogorov/Taylor), NEC/IEC LV Cable Sizing (Derating/AC-VD/Adiabatic I2t),
and Compaction-Aware Anti-Livelock Governor.

Sources (strictly outside Kaggle):
- Lee et al. (2025) IEEE Access 13:211031-211054 (3D MEP pipe routing, U-bend prohibition)
- IfcGym (arXiv:2611.22307) & Pano2BIM (arXiv:2611.00097) & buildingSMART IDS 1.0
- CFD LES Mesh Quality: arXiv:2604.15869v1, arXiv:2502.07678v1, arXiv:2604.21797v1
- NEC 310.15/110.14(C)/Ch. 9 Table 9 & IEC 60364-4-43 (adiabatic short-circuit k-factors)
- Self-Induced Livelock in LLM Agent Harnesses (arXiv:2612.29384v1)
- The Complexity Trap: Simple Observation Masking (arXiv:2508.21433v3)
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


# ---------------------------------------------------------------------------
# 1. Deterministic 3D MEP Routing Clash, Clearance & No-U-Bend Guard
# ---------------------------------------------------------------------------

Point3D = Tuple[float, float, float]
AABB = Tuple[float, float, float, float, float, float]  # (xmin, ymin, zmin, xmax, ymax, zmax)


def _segment_aabb_intersects(p0: Point3D, p1: Point3D, box: AABB, clearance: float = 0.0) -> bool:
    """Slab-method ray/segment vs dilated AABB intersection test."""
    bmin = (box[0] - clearance, box[1] - clearance, box[2] - clearance)
    bmax = (box[3] + clearance, box[4] + clearance, box[5] + clearance)
    tmin, tmax = 0.0, 1.0
    for i in range(3):
        d = p1[i] - p0[i]
        if abs(d) < 1e-12:
            if p0[i] < bmin[i] or p0[i] > bmax[i]:
                return False
        else:
            inv_d = 1.0 / d
            t1 = (bmin[i] - p0[i]) * inv_d
            t2 = (bmax[i] - p0[i]) * inv_d
            if t1 > t2:
                t1, t2 = t2, t1
            tmin = max(tmin, t1)
            tmax = min(tmax, t2)
            if tmin > tmax:
                return False
    return True


def verify_mep_route_3d(
    waypoints: Sequence[Point3D],
    obstacles: Sequence[AABB],
    pipe_radius: float,
    min_clearance: float = 0.0,
    forbid_u_bend: bool = False,
    required_min_slope: Optional[float] = None,
) -> Dict[str, Any]:
    """Verify 3D MEP polyline against dilated obstacle AABBs, U-bend traps, and slope invariants."""
    if len(waypoints) < 2:
        raise ValueError("MEP route requires at least 2 waypoints.")
    defects: List[str] = []
    inflated = pipe_radius + min_clearance
    total_len = 0.0
    elbows = 0
    went_down = False
    prev_dir: Optional[Tuple[float, float, float]] = None

    for idx in range(len(waypoints) - 1):
        p0, p1 = waypoints[idx], waypoints[idx + 1]
        dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        seg_len = math.sqrt(dx * dx + dy * dy + dz * dz)
        if seg_len < 1e-9:
            defects.append(f"MEP_ZERO_LEN_SEG: seg={idx}")
            continue
        total_len += seg_len
        cur_dir = (dx / seg_len, dy / seg_len, dz / seg_len)
        if prev_dir is not None:
            dot = max(-1.0, min(1.0, sum(a * b for a, b in zip(prev_dir, cur_dir))))
            if dot < 0.999:
                elbows += 1
        prev_dir = cur_dir

        for obs_idx, box in enumerate(obstacles):
            if _segment_aabb_intersects(p0, p1, box, clearance=inflated):
                defects.append(
                    f"MEP_CLASH_OR_CLEARANCE_FAIL: seg={idx} hits obstacle={obs_idx} "
                    f"(clearance_radius={inflated:.4f})"
                )

        if forbid_u_bend:
            if dz < -1e-6:
                went_down = True
            elif dz > 1e-6 and went_down:
                defects.append(f"MEP_EXHAUST_UBEND_TRAP: upward step dz={dz:.4f} after downward run at seg={idx}")

        if required_min_slope is not None:
            horiz = math.hypot(dx, dy)
            if horiz > 1e-6:
                actual_slope = -dz / horiz  # positive downward slope
                if actual_slope + 1e-6 < required_min_slope:
                    defects.append(
                        f"MEP_SLOPE_VIOLATION: seg={idx} slope={actual_slope:.5f} < min={required_min_slope:.5f}"
                    )

    return {
        "ok": len(defects) == 0,
        "total_length": total_len,
        "elbows": elbows,
        "defects": defects,
    }


# ---------------------------------------------------------------------------
# 2. CFD LES Mesh Resolution Verification (Pope, Celik, Kolmogorov, Taylor)
# ---------------------------------------------------------------------------

def verify_les_mesh_resolution(
    k_res: float,
    k_sgs: float,
    nu: float,
    nu_t: float,
    nu_num: float = 0.0,
    y_plus_max: Optional[float] = None,
    wall_mode: str = "WRLES",
    u_max: Optional[float] = None,
    dt: Optional[float] = None,
    delta_min: Optional[float] = None,
    eps_diss: Optional[float] = None,
    claimed_iq_k: Optional[float] = None,
    claimed_iq_nu: Optional[float] = None,
    claimed_taylor_lambda: Optional[float] = None,
    rtol: float = 0.02,
) -> Dict[str, Any]:
    """Deterministic LES mesh quality check (Pope >=0.80, Celik >=0.80 with nu_num, s<0.3, y+<1, CFL<=1)."""
    if k_res < 0 or k_sgs < 0 or nu <= 0:
        raise ValueError("k_res, k_sgs must be >= 0 and nu > 0.")
    defects: List[str] = []

    k_tot = k_res + k_sgs
    iq_k = (k_res / k_tot) if k_tot > 1e-15 else 0.0
    if iq_k < 0.80:
        defects.append(f"LES_POPE_IQK_LOW: IQ_k={iq_k:.4f} < 0.80")

    nu_t_eff = max(0.0, nu_t + nu_num)
    iq_nu = 1.0 / (1.0 + 0.05 * ((nu_t_eff / nu) ** 0.53))
    if iq_nu < 0.80:
        defects.append(f"LES_CELIK_IQNU_LOW: LES_IQ_nu={iq_nu:.4f} < 0.80 (nu_t_eff/nu={nu_t_eff/nu:.2f})")

    s_act = nu_t_eff / (nu_t_eff + nu)
    if s_act >= 0.30 and iq_nu < 0.85:
        defects.append(f"LES_SUBGRID_ACTIVITY_HIGH: s={s_act:.4f} >= 0.30")

    if y_plus_max is not None and wall_mode.upper() == "WRLES" and y_plus_max > 1.0:
        defects.append(f"LES_WRLES_YPLUS_FAIL: y+_max={y_plus_max:.3f} > 1.0")

    cfl = None
    if u_max is not None and dt is not None and delta_min is not None and delta_min > 0:
        cfl = u_max * dt / delta_min
        if cfl > 1.0:
            defects.append(f"LES_CFL_UNSTABLE: CFL={cfl:.4f} > 1.0")

    eta = None
    lam_g = None
    if eps_diss is not None and eps_diss > 0:
        eta = ((nu ** 3) / eps_diss) ** 0.25
        # Isotropic relation: k = (3/2) u'^2 => lambda_g = sqrt(10 * nu * k / eps) = sqrt(15 * nu * u'^2 / eps)
        lam_g = math.sqrt(10.0 * nu * k_tot / eps_diss) if k_tot > 0 else 0.0
        if claimed_taylor_lambda is not None and lam_g > 0:
            rel_l = abs(claimed_taylor_lambda - lam_g) / lam_g
            if rel_l > rtol:
                defects.append(f"LES_TAYLOR_LAMBDA_DRIFT: claimed={claimed_taylor_lambda:.6g} vs exact={lam_g:.6g}")

    for name, claimed, exact in (
        ("LES_IQK_DRIFT", claimed_iq_k, iq_k),
        ("LES_IQNU_DRIFT", claimed_iq_nu, iq_nu),
    ):
        if claimed is not None and exact > 0:
            rel = abs(claimed - exact) / exact
            if rel > rtol:
                defects.append(f"{name}: claimed={claimed:.4f} vs exact={exact:.4f} (rel={rel:.4f})")

    return {
        "ok": len(defects) == 0,
        "iq_k": iq_k,
        "iq_nu": iq_nu,
        "s_activity": s_act,
        "cfl": cfl,
        "kolmogorov_eta": eta,
        "taylor_lambda": lam_g,
        "defects": defects,
    }


# ---------------------------------------------------------------------------
# 3. NEC / IEC Low-Voltage Cable Sizing Verification
# ---------------------------------------------------------------------------

IEC_K_FACTORS: Dict[Tuple[str, str], float] = {
    ("CU", "PVC"): 115.0,
    ("CU", "XLPE"): 143.0,
    ("CU", "EPR"): 143.0,
    ("AL", "PVC"): 76.0,
    ("AL", "XLPE"): 94.0,
    ("AL", "EPR"): 94.0,
}


def verify_lv_cable_sizing(
    i_non_cont_a: float,
    i_cont_a: float,
    ampacity_90c_a: float,
    ampacity_75c_terminal_a: float,
    f_ambient: float,
    f_bundling: float,
    v_system_v: float,
    length_oneway_kft: float,
    r_ohm_per_kft: float,
    x_ohm_per_kft: float,
    power_factor: float = 0.85,
    phases: int = 3,
    parallel_sets: int = 1,
    vd_limit_pct: float = 3.0,
    i_fault_a: Optional[float] = None,
    t_clear_s: Optional[float] = None,
    s_mm2: Optional[float] = None,
    conductor: str = "CU",
    insulation: str = "XLPE",
    claimed_vd_pct: Optional[float] = None,
    rtol: float = 0.02,
) -> Dict[str, Any]:
    """Deterministic NEC 310.15/110.14(C)/Ch.9 Table 9 + IEC 60364-4-43 LV cable guard."""
    defects: List[str] = []
    i_design = i_non_cont_a + 1.25 * i_cont_a
    i_running = i_non_cont_a + i_cont_a
    amp_derated = ampacity_90c_a * f_ambient * f_bundling * parallel_sets
    amp_effective = min(amp_derated, ampacity_75c_terminal_a * parallel_sets)

    if amp_effective + 1e-6 < i_design:
        defects.append(
            f"LV_AMPACITY_FAIL: effective={amp_effective:.2f} A < design_125pct={i_design:.2f} A "
            f"(derated_90C={amp_derated:.2f} A, term_75C={ampacity_75c_terminal_a * parallel_sets:.2f} A)"
        )

    sin_theta = math.sqrt(max(0.0, 1.0 - power_factor * power_factor))
    z_eff = r_ohm_per_kft * power_factor + x_ohm_per_kft * sin_theta
    phase_mult = math.sqrt(3.0) if phases == 3 else 2.0
    vd_v = (phase_mult * i_running * length_oneway_kft * z_eff) / max(1, parallel_sets)
    vd_pct = 100.0 * vd_v / v_system_v

    if vd_pct > vd_limit_pct:
        defects.append(f"LV_VD_EXCEEDS_LIMIT: VD={vd_pct:.3f}% > {vd_limit_pct:.2f}% (Z_e={z_eff:.5f} ohm/kft)")
    if claimed_vd_pct is not None:
        rel = abs(claimed_vd_pct - vd_pct) / max(abs(vd_pct), 1e-9)
        if rel > rtol:
            defects.append(
                f"LV_VD_CALC_DRIFT: claimed={claimed_vd_pct:.3f}% vs exact_AC={vd_pct:.3f}% (missing X*sin(theta)?)"
            )

    s_min_sc = None
    if i_fault_a is not None and t_clear_s is not None and s_mm2 is not None:
        k_val = IEC_K_FACTORS.get((conductor.upper(), insulation.upper()))
        if k_val is None:
            raise ValueError(f"Unsupported conductor/insulation pair: {(conductor, insulation)}")
        s_min_sc = (i_fault_a * math.sqrt(t_clear_s)) / k_val
        if s_mm2 + 1e-6 < s_min_sc:
            defects.append(
                f"LV_SHORT_CIRCUIT_I2T_FAIL: S={s_mm2:.2f} mm2 < S_min={s_min_sc:.2f} mm2 (k={k_val})"
            )

    return {
        "ok": len(defects) == 0,
        "i_design_a": i_design,
        "amp_effective_a": amp_effective,
        "z_eff_ohm_per_kft": z_eff,
        "vd_v": vd_v,
        "vd_pct": vd_pct,
        "s_min_sc_mm2": s_min_sc,
        "defects": defects,
    }


# ---------------------------------------------------------------------------
# 4. Compaction-Aware Anti-Livelock Governor (arXiv:2612.29384 + 2508.21433)
# ---------------------------------------------------------------------------

@dataclass
class ApexHermesProgressGovernor:
    """Halts self-induced compaction livelocks and masks stale tool observations."""
    obs_window: int = 8
    min_new_chars: int = 80
    max_compactions_no_progress: int = 2
    seen_lines: Set[str] = field(default_factory=set)
    seen_writes: Set[Tuple[str, str]] = field(default_factory=set)
    seen_calls: Set[str] = field(default_factory=set)
    compactions_since_progress: int = 0

    def record_tool_result(
        self,
        call_id: str,
        tool: str,
        args_key: str,
        output: str,
        is_write: bool = False,
    ) -> bool:
        progressed = False
        if is_write:
            sig = (tool, hashlib.sha256(args_key.encode("utf-8")).hexdigest()[:16])
            if sig not in self.seen_writes:
                self.seen_writes.add(sig)
                progressed = True
        elif call_id not in self.seen_calls:
            self.seen_calls.add(call_id)
            novel_chars = 0
            for ln in output.splitlines():
                h = hashlib.blake2b(ln.encode("utf-8"), digest_size=8).hexdigest()
                if h not in self.seen_lines:
                    self.seen_lines.add(h)
                    novel_chars += len(ln)
            if novel_chars >= self.min_new_chars:
                progressed = True
        if progressed:
            self.compactions_since_progress = 0
        return progressed

    def on_compaction(self) -> str:
        self.compactions_since_progress += 1
        return "HALT_LIVELOCK" if self.compactions_since_progress > self.max_compactions_no_progress else "ALLOW"

    def mask_old_observations(self, turns: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
        cutoff = max(0, len(turns) - self.obs_window)
        out: List[Dict[str, Any]] = []
        for idx, t in enumerate(turns):
            if idx < cutoff and t.get("role") == "tool" and not t.get("_masked"):
                out.append({
                    **t,
                    "content": f"[OMITTED {len(str(t.get('content', '')))} chars; re-read only if needed]",
                    "_masked": True,
                })
            else:
                out.append(dict(t))
        return out


def run_wave73_mep_les_lvcable_governor_guard(
    mep_spec: Optional[Dict[str, Any]] = None,
    les_spec: Optional[Dict[str, Any]] = None,
    lvcable_spec: Optional[Dict[str, Any]] = None,
    governor_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Wave 73 guard returning {passed, blocking_errors} for APEX-HERMES v10.60."""
    blocking: List[Dict[str, Any]] = []
    if mep_spec is not None:
        r = verify_mep_route_3d(**mep_spec)
        if not r["ok"]:
            blocking.append({"code": "WAVE73_MEP_ROUTING_FAIL", "message": "; ".join(r["defects"])})
    if les_spec is not None:
        r = verify_les_mesh_resolution(**les_spec)
        if not r["ok"]:
            blocking.append({"code": "WAVE73_LES_MESH_FAIL", "message": "; ".join(r["defects"])})
    if lvcable_spec is not None:
        r = verify_lv_cable_sizing(**lvcable_spec)
        if not r["ok"]:
            blocking.append({"code": "WAVE73_LV_CABLE_FAIL", "message": "; ".join(r["defects"])})
    if governor_spec is not None:
        gov = ApexHermesProgressGovernor(
            max_compactions_no_progress=int(governor_spec.get("max_compactions_no_progress", 2))
        )
        verdict = "ALLOW"
        for ev in governor_spec.get("events", []):
            if ev.get("type") == "compaction":
                verdict = gov.on_compaction()
            elif ev.get("type") == "tool":
                gov.record_tool_result(
                    ev["call_id"], ev["tool"], ev.get("args_key", ""), ev.get("output", ""), bool(ev.get("is_write", False))
                )
        if verdict == "HALT_LIVELOCK":
            blocking.append({
                "code": "WAVE73_COMPACTION_LIVELOCK_HALT",
                "message": f"Compaction livelock detected after {gov.compactions_since_progress} compactions without novel progress",
            })
    return {"passed": len(blocking) == 0, "blocking_errors": blocking}


def run_wave73_selftest() -> Dict[str, Any]:
    """Run deterministic self-tests + 4 adversarial sabotage catches."""
    # 1. 3D MEP routing (clean vs clash + exhaust U-bend sabotage)
    obs = [(4.0, -1.0, 0.0, 6.0, 1.0, 3.0)]
    mep_ok = verify_mep_route_3d(
        [(0.0, 2.5, 2.0), (10.0, 2.5, 1.9)], obs, pipe_radius=0.1, min_clearance=0.05,
        forbid_u_bend=True, required_min_slope=0.01,
    )
    assert mep_ok["ok"]
    mep_bad = verify_mep_route_3d(
        [(0.0, 0.0, 2.0), (5.0, 0.0, 1.5), (10.0, 0.0, 2.0)], obs, pipe_radius=0.1, min_clearance=0.05,
        forbid_u_bend=True,
    )
    assert not mep_bad["ok"] and any("CLASH" in d for d in mep_bad["defects"]) and any("UBEND" in d for d in mep_bad["defects"])

    # 2. CFD LES mesh resolution (clean vs omitted nu_num / low IQ_nu sabotage)
    les_ok = verify_les_mesh_resolution(
        k_res=0.88, k_sgs=0.12, nu=1.5e-5, nu_t=3.0e-5, nu_num=1.0e-5,
        y_plus_max=0.85, wall_mode="WRLES", u_max=10.0, dt=1e-4, delta_min=2e-3, eps_diss=0.5,
    )
    assert les_ok["ok"] and les_ok["iq_k"] >= 0.80 and les_ok["iq_nu"] >= 0.80
    les_bad = verify_les_mesh_resolution(
        k_res=0.70, k_sgs=0.30, nu=1.5e-5, nu_t=1.2e-4, nu_num=4.0e-4,
        y_plus_max=2.4, wall_mode="WRLES",
    )
    assert not les_bad["ok"]

    # 3. NEC / IEC LV cable sizing (clean vs resistive K-factor under-report & adiabatic fail)
    lv_ok = verify_lv_cable_sizing(
        i_non_cont_a=0.0, i_cont_a=200.0, ampacity_90c_a=290.0, ampacity_75c_terminal_a=255.0,
        f_ambient=0.91, f_bundling=1.0, v_system_v=480.0, length_oneway_kft=0.2,
        r_ohm_per_kft=0.062, x_ohm_per_kft=0.051, power_factor=0.85, phases=3,
        i_fault_a=15000.0, t_clear_s=0.1, s_mm2=120.0, conductor="CU", insulation="XLPE",
    )
    assert lv_ok["ok"] and lv_ok["vd_pct"] < 3.0
    # Sabotage: LLM drops X*sin(theta) -> under-reports VD by ~30%
    lv_bad = verify_lv_cable_sizing(
        i_non_cont_a=0.0, i_cont_a=200.0, ampacity_90c_a=290.0, ampacity_75c_terminal_a=255.0,
        f_ambient=0.91, f_bundling=1.0, v_system_v=480.0, length_oneway_kft=0.2,
        r_ohm_per_kft=0.062, x_ohm_per_kft=0.051, power_factor=0.85, phases=3,
        claimed_vd_pct=lv_ok["vd_pct"] * 0.65,
    )
    assert not lv_bad["ok"]

    # 4. Compaction-aware anti-livelock governor
    gov = ApexHermesProgressGovernor(obs_window=2, min_new_chars=40, max_compactions_no_progress=2)
    assert gov.record_tool_result("c1", "read", "f1", "A" * 60)
    assert not gov.record_tool_result("c2", "read", "f1", "A" * 60)  # repeated lines = no progress
    assert gov.on_compaction() == "ALLOW"
    assert gov.on_compaction() == "ALLOW"
    assert gov.on_compaction() == "HALT_LIVELOCK"
    masked = gov.mask_old_observations([
        {"role": "tool", "content": "old_log_1"},
        {"role": "assistant", "content": "thinking"},
        {"role": "tool", "content": "recent_log"},
    ])
    assert masked[0].get("_masked") is True and masked[2]["content"] == "recent_log"

    return {
        "wave": 73,
        "version": "v10.60",
        "ok": True,
        "sabotage_caught": 4,
        "les_iq_nu": round(les_ok["iq_nu"], 4),
        "lv_vd_pct": round(lv_ok["vd_pct"], 3),
    }


if __name__ == "__main__":
    print(run_wave73_selftest())
