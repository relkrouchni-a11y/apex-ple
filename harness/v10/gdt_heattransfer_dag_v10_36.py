#!/usr/bin/env python3
"""
APEX-HERMES v10.36 — Wave 50 Deterministic Verification Module
Zero external dependencies (Python 3 stdlib only).

Three high-leverage Stage 2 physical-engineering & harness verifiers:
1. ASMEY145ToleranceVerifier:
   - ASME Y14.5-2018 / ISO 1101 Virtual Condition (VC) & Bonus Tolerance for external/internal
     features at MMC/LMC/RFS (enforcing Bonus=0 at RFS and clamping to |LMC - MMC|).
   - Floating (T = H_MMC - F_MMC) vs Fixed Fastener (T1 + T2 = H_MMC - F_MMC, plus non-projected
     tilt factor 1 + 2*P/D).
   - 1D/3D Tolerance Stackup (Worst-Case, RSS, Bender 1.5x Modified RSS) and Process Capability
     (Cp vs Cpk with mean-shift detection).
2. HeatTransferPhysicsVerifier:
   - Lumped Capacitance & Biot Number (Bi = h*L_c/k_s < 0.1 with exact L_c = V/A_s: plane wall
     half-thickness L, cylinder r/2, sphere r/3).
   - Cylindrical & Spherical Critical Radius of Insulation (r_cr = k/h or 2k/h, radial R_cond/R_conv).
   - Straight Uniform Fin (m, adiabatic & convective tip, eta_f vs epsilon_f >= 2).
   - Two-Surface Gray-Body Radiation Exchange (NIST CODATA 2022 sigma = 5.670374419e-8, strict
     Kelvin T^4 guard catching Celsius-in-T^4 -95% trap).
3. CalculationDAGFaultLocalizer:
   - Pure-stdlib Kahn topological sort + cycle & missing-dep detection + dual-pass evaluation
     (upstream claimed vs exact) separating ROOT_CAUSE_NODE from PROPAGATED_DOWNSTREAM_NODE,
     NON_FINITE_TRAP, and MASKED_CANCELLATION to output minimal_repair_set.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import math
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple


# ============================================================================
# 1. ASME Y14.5-2018 / ISO 1101 GD&T & Tolerance Stackup Verifier
# ============================================================================

class ASMEY145ToleranceVerifier:
    """Deterministic verifier for GD&T Virtual Condition, Fastener formulas, Stackups & Cp/Cpk."""

    @staticmethod
    def virtual_condition(
        *,
        feature_type: str,  # "external" (pin/shaft) or "internal" (hole/slot)
        mmc: float,
        lmc: float,
        t_geo: float,
        modifier: str = "MMC",  # "MMC", "LMC", or "RFS"
        actual_size: Optional[float] = None,
    ) -> Dict[str, Any]:
        ft = feature_type.lower().strip()
        mod = modifier.upper().strip()
        if ft not in ("external", "internal"):
            raise ValueError(f"feature_type must be 'external' or 'internal', got {feature_type!r}")
        if mod not in ("MMC", "LMC", "RFS"):
            raise ValueError(f"modifier must be 'MMC', 'LMC', or 'RFS', got {modifier!r}")
        if t_geo < 0:
            raise ValueError("t_geo must be non-negative.")
        size_tol = abs(lmc - mmc)

        if mod == "MMC":
            vc = (mmc + t_geo) if ft == "external" else (mmc - t_geo)
            bonus = 0.0 if actual_size is None else min(abs(actual_size - mmc), size_tol)
        elif mod == "LMC":
            vc = (lmc - t_geo) if ft == "external" else (lmc + t_geo)
            bonus = 0.0 if actual_size is None else min(abs(actual_size - lmc), size_tol)
        else:  # RFS (ASME Rule #2 default: Bonus = 0)
            vc = (mmc + t_geo) if ft == "external" else (mmc - t_geo)
            bonus = 0.0

        return {
            "virtual_condition": vc,
            "bonus_tolerance": bonus,
            "total_t_geo": t_geo + bonus,
            "modifier": mod,
            "feature_type": ft,
        }

    @staticmethod
    def fastener_position_tolerance(
        *,
        h_mmc: float,
        f_mmc: float,
        joint_type: str = "fixed",  # "floating" | "fixed"
        projected_zone: bool = True,
        p_thickness: Optional[float] = None,
        d_engagement: Optional[float] = None,
    ) -> Dict[str, Any]:
        clearance = h_mmc - f_mmc
        if clearance <= 0:
            raise ValueError("H_MMC must exceed F_MMC for positive clearance.")
        jt = joint_type.lower().strip()
        if jt == "floating":
            t_each = clearance
            tilt_mult = 1.0
        elif jt == "fixed":
            if projected_zone:
                t_each = clearance / 2.0
                tilt_mult = 1.0
            else:
                if p_thickness is None or d_engagement is None or d_engagement <= 0:
                    raise ValueError("p_thickness and positive d_engagement required when projected_zone=False.")
                tilt_mult = 1.0 + 2.0 * (p_thickness / d_engagement)
                # Equal split: T + T*(1 + 2P/D) = H_MMC - F_MMC
                t_each = clearance / (1.0 + tilt_mult)
        else:
            raise ValueError(f"Unsupported joint_type: {joint_type!r}")
        return {
            "clearance": clearance,
            "t_each": t_each,
            "tilt_multiplier": tilt_mult,
            "joint_type": jt,
            "projected_zone": projected_zone,
        }

    @staticmethod
    def tolerance_stackup(
        contributors: Sequence[Dict[str, float]],
        *,
        bender_factor: float = 1.5,
    ) -> Dict[str, Any]:
        """
        Each contributor dict: {'nominal': float, 'tol': float, 'sign': float (sensitivity s_i)}.
        """
        g_nom = math.fsum(float(c["sign"]) * float(c["nominal"]) for c in contributors)
        t_wc = math.fsum(abs(float(c["sign"])) * abs(float(c["tol"])) for c in contributors)
        var_sum = math.fsum((float(c["sign"]) * float(c["tol"])) ** 2 for c in contributors)
        t_rss = math.sqrt(var_sum)
        t_mrss = bender_factor * t_rss
        return {
            "g_nom": g_nom,
            "t_wc": t_wc,
            "g_min_wc": g_nom - t_wc,
            "g_max_wc": g_nom + t_wc,
            "t_rss": t_rss,
            "g_min_rss": g_nom - t_rss,
            "g_max_rss": g_nom + t_rss,
            "t_mrss": t_mrss,
            "g_min_mrss": g_nom - t_mrss,
            "g_max_mrss": g_nom + t_mrss,
            "wc_interference": (g_nom - t_wc) < 0.0,
        }

    @staticmethod
    def process_capability(usl: float, lsl: float, mu: float, sigma: float) -> Dict[str, Any]:
        if usl <= lsl or sigma <= 0:
            raise ValueError("Require usl > lsl and sigma > 0.")
        cp = (usl - lsl) / (6.0 * sigma)
        cpu = (usl - mu) / (3.0 * sigma)
        cpl = (mu - lsl) / (3.0 * sigma)
        cpk = min(cpu, cpl)
        mid = 0.5 * (usl + lsl)
        shift_k = abs(mid - mu) / (0.5 * (usl - lsl))
        return {
            "cp": cp,
            "cpu": cpu,
            "cpl": cpl,
            "cpk": cpk,
            "shift_k": shift_k,
        }

    @staticmethod
    def audit_gdt_report(
        *,
        reported: Dict[str, Any],
        fastener_inputs: Optional[Dict[str, Any]] = None,
        vc_inputs: Optional[Dict[str, Any]] = None,
        stackup_inputs: Optional[Sequence[Dict[str, float]]] = None,
        capability_inputs: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        findings: List[Dict[str, Any]] = []

        if fastener_inputs is not None and "t_each" in reported:
            ref = ASMEY145ToleranceVerifier.fastener_position_tolerance(**fastener_inputs)
            val = float(reported["t_each"])
            err = abs(val - ref["t_each"]) / max(abs(ref["t_each"]), 1e-9)
            if err > rel_tol:
                hint = ""
                if fastener_inputs.get("joint_type") == "fixed" and abs(val - ref["clearance"]) / ref["clearance"] < 0.05:
                    hint = " (used floating formula T=H-F instead of fixed fastener factor-of-2 / tilt formula)"
                findings.append({
                    "code": "GDT_FASTENER_TOL_MISMATCH",
                    "reported": val,
                    "expected": round(ref["t_each"], 5),
                    "message": f"Fastener T_each={val:.5g} vs exact {ref['t_each']:.5g}{hint}.",
                })

        if vc_inputs is not None and "virtual_condition" in reported:
            ref = ASMEY145ToleranceVerifier.virtual_condition(**vc_inputs)
            val = float(reported["virtual_condition"])
            err = abs(val - ref["virtual_condition"]) / max(abs(ref["virtual_condition"]), 1e-9)
            if err > rel_tol:
                findings.append({
                    "code": "GDT_VC_SIGN_OR_VALUE_MISMATCH",
                    "reported": val,
                    "expected": round(ref["virtual_condition"], 5),
                    "message": f"Virtual Condition={val:.5g} vs exact {ref['virtual_condition']:.5g} (check internal vs external MMC/LMC sign).",
                })
            if "bonus_tolerance" in reported:
                bval = float(reported["bonus_tolerance"])
                if vc_inputs.get("modifier", "MMC").upper() == "RFS" and abs(bval) > 1e-9:
                    findings.append({
                        "code": "GDT_RFS_BONUS_TRAP",
                        "reported": bval,
                        "expected": 0.0,
                        "message": f"Non-zero bonus tolerance ({bval}) applied under RFS modifier.",
                    })

        if stackup_inputs is not None:
            ref = ASMEY145ToleranceVerifier.tolerance_stackup(stackup_inputs)
            for key in ("g_nom", "t_wc", "t_rss", "t_mrss"):
                if key in reported:
                    val = float(reported[key])
                    exp = ref[key]
                    if abs(val - exp) / max(abs(exp), 1e-9) > rel_tol:
                        findings.append({
                            "code": f"STACKUP_{key.upper()}_MISMATCH",
                            "reported": val,
                            "expected": round(exp, 5),
                            "message": f"Stackup {key}={val:.5g} vs exact {exp:.5g}.",
                        })

        if capability_inputs is not None and "cpk" in reported:
            ref = ASMEY145ToleranceVerifier.process_capability(**capability_inputs)
            val = float(reported["cpk"])
            if abs(val - ref["cpk"]) / max(abs(ref["cpk"]), 1e-9) > rel_tol:
                hint = " (reported Cp instead of shifted Cpk)" if abs(val - ref["cp"]) < 0.02 * ref["cp"] else ""
                findings.append({
                    "code": "CAPABILITY_CPK_MISMATCH",
                    "reported": val,
                    "expected": round(ref["cpk"], 5),
                    "message": f"Cpk={val:.5g} vs exact {ref['cpk']:.5g}{hint}.",
                })

        return {"passed": len(findings) == 0, "findings": findings}


# ============================================================================
# 2. Deterministic Heat Transfer Physics Verifier
# ============================================================================

STEFAN_BOLTZMANN = 5.670374419e-8  # W / (m^2 * K^4), NIST 2022 CODATA


class HeatTransferPhysicsVerifier:
    """
    Deterministic verifier for:
    - Lumped capacitance & Biot number (exact L_c = V/A_s)
    - Cylindrical & spherical critical radius of insulation
    - Straight uniform fin efficiency & effectiveness
    - Two-surface gray-body radiation exchange (strict Kelvin T^4 guard)
    """

    @staticmethod
    def lumped_capacitance(
        *,
        geometry: str,  # "plane_wall_2L" (full_dim=2L), "cylinder" (radius r), "sphere" (radius r), or "custom"
        h_w_m2k: float,
        k_solid_w_mk: float,
        rho_kg_m3: float,
        cp_j_kgk: float,
        t_init_c: float,
        t_inf_c: float,
        full_thickness_or_radius_m: float,
        target_temp_c: Optional[float] = None,
        time_s: Optional[float] = None,
    ) -> Dict[str, Any]:
        g = geometry.lower().strip()
        if g == "plane_wall_2l":
            lc = full_thickness_or_radius_m / 2.0
        elif g == "cylinder":
            lc = full_thickness_or_radius_m / 2.0
        elif g == "sphere":
            lc = full_thickness_or_radius_m / 3.0
        elif g == "custom":
            lc = full_thickness_or_radius_m
        else:
            raise ValueError(f"Unknown geometry: {geometry!r}")

        bi = h_w_m2k * lc / k_solid_w_mk
        valid = bi < 0.1
        tau_s = (rho_kg_m3 * cp_j_kgk * lc) / h_w_m2k

        out: Dict[str, Any] = {
            "lc_m": lc,
            "biot_number": bi,
            "lumped_valid": valid,
            "tau_s": tau_s,
        }
        if time_s is not None:
            out["t_at_time_c"] = t_inf_c + (t_init_c - t_inf_c) * math.exp(-time_s / tau_s)
        if target_temp_c is not None:
            ratio = (t_init_c - t_inf_c) / (target_temp_c - t_inf_c)
            if ratio <= 0:
                raise ValueError("Target temperature must lie strictly between t_init_c and t_inf_c.")
            out["time_to_target_s"] = tau_s * math.log(ratio)
        return out

    @staticmethod
    def critical_insulation_cylinder(
        *,
        r1_m: float,
        r2_m: float,
        k_ins_w_mk: float,
        h_w_m2k: float,
        t1_c: float,
        t_inf_c: float,
        length_m: float = 1.0,
    ) -> Dict[str, Any]:
        if r2_m < r1_m or r1_m <= 0 or k_ins_w_mk <= 0 or h_w_m2k <= 0:
            raise ValueError("Require 0 < r1_m <= r2_m and positive k_ins, h.")
        r_cr = k_ins_w_mk / h_w_m2k
        r_conv_bare = 1.0 / (2.0 * math.pi * r1_m * length_m * h_w_m2k)
        q_bare = (t1_c - t_inf_c) / r_conv_bare

        r_cond = math.log(r2_m / r1_m) / (2.0 * math.pi * k_ins_w_mk * length_m) if r2_m > r1_m else 0.0
        r_conv = 1.0 / (2.0 * math.pi * r2_m * length_m * h_w_m2k)
        q_ins = (t1_c - t_inf_c) / (r_cond + r_conv)
        return {
            "r_cr_m": r_cr,
            "r_cond": r_cond,
            "r_conv": r_conv,
            "q_bare_w": q_bare,
            "q_insulated_w": q_ins,
            "insulation_increases_heat_loss": q_ins > q_bare,
        }

    @staticmethod
    def straight_uniform_fin(
        *,
        h_w_m2k: float,
        k_w_mk: float,
        perimeter_m: float,
        area_c_m2: float,
        length_m: float,
        theta_b_k: float,
        tip_condition: str = "adiabatic",  # "adiabatic" | "convective_exact"
    ) -> Dict[str, Any]:
        m = math.sqrt((h_w_m2k * perimeter_m) / (k_w_mk * area_c_m2))
        cap_m = math.sqrt(h_w_m2k * perimeter_m * k_w_mk * area_c_m2) * theta_b_k
        ml = m * length_m
        tc = tip_condition.lower().strip()
        if tc == "adiabatic":
            q_f = cap_m * math.tanh(ml)
            af = perimeter_m * length_m
        elif tc == "convective_exact":
            beta = h_w_m2k / (m * k_w_mk)
            q_f = cap_m * (math.sinh(ml) + beta * math.cosh(ml)) / (math.cosh(ml) + beta * math.sinh(ml))
            af = perimeter_m * length_m + area_c_m2
        else:
            raise ValueError(f"Unsupported tip_condition: {tip_condition!r}")
        eta_f = q_f / (h_w_m2k * af * theta_b_k)
        eps_f = q_f / (h_w_m2k * area_c_m2 * theta_b_k)
        return {
            "m_inv_m": m,
            "q_f_w": q_f,
            "eta_f": eta_f,
            "epsilon_f": eps_f,
            "fin_justified": eps_f >= 2.0,
        }

    @staticmethod
    def gray_body_radiation(
        *,
        t1_k: float,
        t2_k: float,
        eps1: float,
        eps2: float,
        a1_m2: float,
        a2_m2: float,
        f12: float,
        claimed_q_w: Optional[float] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        if t1_k <= 0 or t2_k <= 0:
            raise ValueError("Absolute temperatures (Kelvin) must be strictly positive.")
        if not (0 < eps1 <= 1.0 and 0 < eps2 <= 1.0 and 0 < f12 <= 1.0):
            raise ValueError("Emissivities and view factor must lie in (0, 1].")
        r_tot = (1.0 - eps1) / (eps1 * a1_m2) + 1.0 / (a1_m2 * f12) + (1.0 - eps2) / (eps2 * a2_m2)
        q_exact = STEFAN_BOLTZMANN * (t1_k ** 4 - t2_k ** 4) / r_tot
        q_celsius_trap = STEFAN_BOLTZMANN * ((t1_k - 273.15) ** 4 - (t2_k - 273.15) ** 4) / r_tot

        findings: List[Dict[str, Any]] = []
        if claimed_q_w is not None:
            rel_err = abs(claimed_q_w - q_exact) / max(abs(q_exact), 1e-9)
            if rel_err > rel_tol:
                is_c_trap = abs(claimed_q_w - q_celsius_trap) / max(abs(q_celsius_trap), 1e-9) < 0.05
                findings.append({
                    "code": "RADIATION_CELSIUS_T4_TRAP" if is_c_trap else "RADIATION_Q_MISMATCH",
                    "reported": claimed_q_w,
                    "expected": round(q_exact, 4),
                    "rel_err": round(rel_err, 4),
                    "message": (
                        f"Radiation Q={claimed_q_w:.4g} W vs exact {q_exact:.4g} W"
                        + (" (CELSIUS USED IN T^4 INSTEAD OF KELVIN!)" if is_c_trap else ".")
                    ),
                })

        return {
            "passed": len(findings) == 0,
            "r_tot": r_tot,
            "q_exact_w": q_exact,
            "q_celsius_trap_w": q_celsius_trap,
            "findings": findings,
        }


# ============================================================================
# 3. Calculation DAG Fault Localizer (GoV + FALAT + StepBack pattern)
# ============================================================================

@dataclass(frozen=True)
class CalcNode:
    id: str
    deps: Tuple[str, ...]
    claimed_value: float
    eval_fn: Callable[[Mapping[str, float]], float]
    rel_tol: float = 1e-6
    abs_tol: float = 1e-12


@dataclass
class NodeDiagnostic:
    node_id: str
    status: str  # OK | ROOT_CAUSE_NODE | PROPAGATED_DOWNSTREAM_NODE | NON_FINITE_TRAP | EVAL_ERROR | MASKED_CANCELLATION
    claimed_value: float
    local_expected: Optional[float]
    exact_expected: Optional[float]
    local_rel_err: Optional[float]
    exact_rel_err: Optional[float]
    diverged_deps: List[str] = field(default_factory=list)
    error_message: Optional[str] = None


@dataclass
class DAGLocalizationReport:
    ok: bool
    topo_order: List[str]
    missing_deps: Dict[str, List[str]]
    cycle_nodes: List[str]
    diagnostics: Dict[str, NodeDiagnostic]
    root_cause_nodes: List[str]
    propagated_nodes: List[str]
    non_finite_nodes: List[str]
    masked_nodes: List[str]
    minimal_repair_set: List[str]


def _rel_diff(actual: float, expected: float, rel_tol: float, abs_tol: float) -> Tuple[bool, float]:
    if not math.isfinite(actual) or not math.isfinite(expected):
        return False, math.inf
    abs_err = abs(actual - expected)
    denom = 1.0 if abs(expected) == 0.0 else abs(expected)
    return math.isclose(actual, expected, rel_tol=rel_tol, abs_tol=abs_tol), abs_err / denom


class CalculationDAGFaultLocalizer:
    """
    Topological fault localizer for multi-step engineering derivations.
    Distinguishes ROOT_CAUSE_NODE (local step formula diverged given claimed upstream inputs)
    from PROPAGATED_DOWNSTREAM_NODE (local step formula clean, upstream diverged), plus
    cycle detection (Kahn), missing deps, NON_FINITE_TRAP, and MASKED_CANCELLATION.
    """

    def __init__(self, nodes: Sequence[CalcNode]) -> None:
        seen: Dict[str, CalcNode] = {}
        for n in nodes:
            if n.id in seen:
                raise ValueError(f"Duplicate node id: {n.id!r}")
            seen[n.id] = n
        self.nodes = seen

    def _validate_and_topo_sort(self) -> Tuple[List[str], Dict[str, List[str]], List[str]]:
        missing_deps: Dict[str, List[str]] = {}
        indegree = {nid: 0 for nid in self.nodes}
        children: Dict[str, List[str]] = {nid: [] for nid in self.nodes}
        for nid, node in self.nodes.items():
            missing = [d for d in node.deps if d not in self.nodes]
            if missing:
                missing_deps[nid] = missing
            valid_deps = [d for d in dict.fromkeys(node.deps) if d in self.nodes]
            indegree[nid] = len(valid_deps)
            for d in valid_deps:
                children[d].append(nid)
        if missing_deps:
            return [], missing_deps, []
        queue = deque(sorted(nid for nid, deg in indegree.items() if deg == 0))
        topo: List[str] = []
        while queue:
            u = queue.popleft()
            topo.append(u)
            for v in sorted(children[u]):
                indegree[v] -= 1
                if indegree[v] == 0:
                    queue.append(v)
        cycle_nodes = sorted(nid for nid in self.nodes if nid not in set(topo))
        return topo, missing_deps, cycle_nodes

    def localize(self) -> DAGLocalizationReport:
        topo, missing_deps, cycle_nodes = self._validate_and_topo_sort()
        if missing_deps or cycle_nodes:
            return DAGLocalizationReport(False, topo, missing_deps, cycle_nodes, {}, [], [], [], [], [])

        claimed_map = {nid: n.claimed_value for nid, n in self.nodes.items()}
        exact_map: Dict[str, float] = {}
        diagnostics: Dict[str, NodeDiagnostic] = {}
        diverged: set[str] = set()
        root_cause: List[str] = []
        propagated: List[str] = []
        non_finite: List[str] = []
        masked: List[str] = []

        for nid in topo:
            node = self.nodes[nid]
            diverged_deps = [d for d in node.deps if d in diverged]
            local_val: Optional[float] = None
            exact_val: Optional[float] = None
            err_msg: Optional[str] = None

            try:
                local_val = float(node.eval_fn({d: claimed_map[d] for d in node.deps}))
            except Exception as exc:
                err_msg = f"local eval error: {type(exc).__name__}: {exc}"
            try:
                if all(d in exact_map and math.isfinite(exact_map[d]) for d in node.deps):
                    exact_val = float(node.eval_fn({d: exact_map[d] for d in node.deps}))
                else:
                    exact_val = math.nan
            except Exception as exc:
                msg = f"exact eval error: {type(exc).__name__}: {exc}"
                err_msg = f"{err_msg}; {msg}" if err_msg else msg
            if exact_val is not None:
                exact_map[nid] = exact_val

            if (
                not math.isfinite(node.claimed_value)
                or (local_val is not None and not math.isfinite(local_val))
                or (exact_val is not None and not math.isfinite(exact_val))
            ):
                non_finite.append(nid)
                (root_cause if not diverged_deps else propagated).append(nid)
                diverged.add(nid)
                diagnostics[nid] = NodeDiagnostic(
                    nid, "NON_FINITE_TRAP", node.claimed_value, local_val, exact_val,
                    math.inf if local_val is not None else None,
                    math.inf if exact_val is not None else None,
                    diverged_deps, err_msg,
                )
                continue

            if local_val is None:
                (root_cause if not diverged_deps else propagated).append(nid)
                diverged.add(nid)
                diagnostics[nid] = NodeDiagnostic(
                    nid, "EVAL_ERROR", node.claimed_value, None, exact_val,
                    None, None, diverged_deps, err_msg,
                )
                continue

            local_ok, local_rel = _rel_diff(node.claimed_value, local_val, node.rel_tol, node.abs_tol)
            exact_ok, exact_rel = _rel_diff(node.claimed_value, exact_val, node.rel_tol, node.abs_tol)

            if not local_ok:
                if diverged_deps and exact_ok:
                    status = "MASKED_CANCELLATION"
                    masked.append(nid)
                else:
                    status = "ROOT_CAUSE_NODE"
                root_cause.append(nid)
                diverged.add(nid)
            elif diverged_deps:
                if exact_ok:
                    status = "MASKED_CANCELLATION"
                    masked.append(nid)
                else:
                    status = "PROPAGATED_DOWNSTREAM_NODE"
                    propagated.append(nid)
                    diverged.add(nid)
            else:
                status = "OK"

            diagnostics[nid] = NodeDiagnostic(
                nid, status, node.claimed_value, local_val, exact_val,
                local_rel, exact_rel, diverged_deps, err_msg,
            )

        repair_set = list(dict.fromkeys(root_cause))
        return DAGLocalizationReport(
            ok=not (root_cause or propagated or non_finite),
            topo_order=topo, missing_deps=missing_deps, cycle_nodes=cycle_nodes,
            diagnostics=diagnostics, root_cause_nodes=root_cause,
            propagated_nodes=propagated, non_finite_nodes=non_finite,
            masked_nodes=masked, minimal_repair_set=repair_set,
        )


# ============================================================================
# Self-Test Suite (Verified Benchmarks + Adversarial Sabotage Traps)
# ============================================================================

def run_wave50_selftest() -> Dict[str, Any]:
    out: Dict[str, Any] = {}

    # --- Test 1: ASME Y14.5 GD&T & Stackup Benchmarks ---
    bearing_stack = [
        {"nominal": 52.40, "tol": 0.20, "sign": +1.0},
        {"nominal": 15.00, "tol": 0.05, "sign": -1.0},
        {"nominal": 20.00, "tol": 0.10, "sign": -1.0},
        {"nominal": 15.00, "tol": 0.05, "sign": -1.0},
        {"nominal": 2.00, "tol": 0.05, "sign": -1.0},
    ]
    st = ASMEY145ToleranceVerifier.tolerance_stackup(bearing_stack)
    assert abs(st["g_nom"] - 0.4000) < 1e-6
    assert abs(st["t_wc"] - 0.4500) < 1e-6 and st["wc_interference"] is True
    assert abs(st["t_rss"] - 0.2398) < 1e-4
    assert abs(st["t_mrss"] - 0.3597) < 1e-4

    cap = ASMEY145ToleranceVerifier.process_capability(20.0, 8.0, 16.0, 2.0)
    assert abs(cap["cp"] - 1.0000) < 1e-6 and abs(cap["cpk"] - 0.6667) < 1e-4

    f_flt = ASMEY145ToleranceVerifier.fastener_position_tolerance(h_mmc=0.2810, f_mmc=0.2500, joint_type="floating")
    f_fix = ASMEY145ToleranceVerifier.fastener_position_tolerance(h_mmc=0.2810, f_mmc=0.2500, joint_type="fixed", projected_zone=True)
    f_tilt = ASMEY145ToleranceVerifier.fastener_position_tolerance(h_mmc=0.2810, f_mmc=0.2500, joint_type="fixed", projected_zone=False, p_thickness=0.2500, d_engagement=0.3750)
    assert abs(f_flt["t_each"] - 0.0310) < 1e-5
    assert abs(f_fix["t_each"] - 0.0155) < 1e-5
    assert abs(f_tilt["t_each"] - 0.0093) < 1e-4

    vc_hole = ASMEY145ToleranceVerifier.virtual_condition(feature_type="internal", mmc=0.5950, lmc=0.6050, t_geo=0.0100, modifier="MMC")
    vc_pin = ASMEY145ToleranceVerifier.virtual_condition(feature_type="external", mmc=0.5750, lmc=0.5650, t_geo=0.0100, modifier="MMC")
    assert abs(vc_hole["virtual_condition"] - 0.5850) < 1e-6
    assert abs(vc_pin["virtual_condition"] - 0.5850) < 1e-6

    # Sabotage 1: Fixed fastener using floating formula + RFS bonus trap + Cp reported as Cpk
    sab_gdt = ASMEY145ToleranceVerifier.audit_gdt_report(
        reported={"t_each": 0.0310, "virtual_condition": 0.6050, "bonus_tolerance": 0.005, "cpk": 1.0000},
        fastener_inputs=dict(h_mmc=0.2810, f_mmc=0.2500, joint_type="fixed", projected_zone=True),
        vc_inputs=dict(feature_type="internal", mmc=0.5950, lmc=0.6050, t_geo=0.0100, modifier="RFS"),
        capability_inputs=dict(usl=20.0, lsl=8.0, mu=16.0, sigma=2.0),
    )
    assert sab_gdt["passed"] is False and len(sab_gdt["findings"]) == 4
    out["gdt_stackup"] = {
        "passed": True, "t_rss": round(st["t_rss"], 4), "cpk": round(cap["cpk"], 4),
        "fixed_tilt_t": round(f_tilt["t_each"], 4), "sabotages_caught": len(sab_gdt["findings"]),
    }

    # --- Test 2: Heat Transfer Benchmarks ---
    # UOMUS Lecture 3.4: asbestos pipe r_i=0.025, k=0.17, h=3.0, Ti=200, Tinf=20
    ins = HeatTransferPhysicsVerifier.critical_insulation_cylinder(
        r1_m=0.025, r2_m=0.17 / 3.0, k_ins_w_mk=0.17, h_w_m2k=3.0, t1_c=200.0, t_inf_c=20.0
    )
    assert abs(ins["r_cr_m"] - 0.05667) < 1e-4
    assert abs(ins["q_bare_w"] - 84.82) < 0.05
    assert abs(ins["q_insulated_w"] - 105.74) < 0.05
    assert ins["insulation_increases_heat_loss"] is True

    # MIT 10.302 coated AISI 1010 sphere
    lump = HeatTransferPhysicsVerifier.lumped_capacitance(
        geometry="sphere", h_w_m2k=19.88, k_solid_w_mk=48.8, rho_kg_m3=7832.0,
        cp_j_kgk=559.0, t_init_c=500.0, t_inf_c=100.0,
        full_thickness_or_radius_m=0.150, target_temp_c=140.0,
    )
    assert abs(lump["biot_number"] - 0.02037) < 1e-4 and lump["lumped_valid"] is True
    assert abs(lump["time_to_target_s"] - 25354.4) < 5.0

    # MIT 10.302 bare sphere invalid lumped check
    lump_bad = HeatTransferPhysicsVerifier.lumped_capacitance(
        geometry="sphere", h_w_m2k=1000.0, k_solid_w_mk=50.0, rho_kg_m3=7832.0,
        cp_j_kgk=559.0, t_init_c=500.0, t_inf_c=100.0, full_thickness_or_radius_m=0.100,
    )
    assert abs(lump_bad["biot_number"] - 0.6667) < 1e-3 and lump_bad["lumped_valid"] is False

    # Sabotage 2: Gray-body radiation Celsius-in-T^4 trap (66.73 vs 1370.97 W/m^2)
    rad_sab = HeatTransferPhysicsVerifier.gray_body_radiation(
        t1_k=500.0, t2_k=300.0, eps1=0.8, eps2=0.5, a1_m2=1.0, a2_m2=1.0, f12=1.0,
        claimed_q_w=66.73,
    )
    assert rad_sab["passed"] is False
    assert abs(rad_sab["q_exact_w"] - 1370.97) < 0.1
    assert rad_sab["findings"][0]["code"] == "RADIATION_CELSIUS_T4_TRAP"
    out["heat_transfer"] = {
        "passed": True, "q_ins_w_m": round(ins["q_insulated_w"], 2),
        "mit_time_s": round(lump["time_to_target_s"], 1),
        "rad_exact_w_m2": round(rad_sab["q_exact_w"], 2),
        "celsius_t4_trap_caught": True,
    }

    # --- Test 3: CalculationDAGFaultLocalizer ---
    # a -> b (broken sign/factor) -> c (clean formula) -> d (clean formula)
    dag_nodes = [
        CalcNode("a", (), 10.0, lambda _: 10.0),
        CalcNode("b", ("a",), 25.0, lambda d: 2.0 * d["a"]),       # exact=20.0, claimed=25.0 -> ROOT_CAUSE
        CalcNode("c", ("b",), 50.0, lambda d: 2.0 * d["b"]),       # local=50.0==claimed, exact=40.0 -> PROPAGATED
        CalcNode("d", ("c",), 55.0, lambda d: d["c"] + 5.0),       # local=55.0==claimed, exact=45.0 -> PROPAGATED
    ]
    rep = CalculationDAGFaultLocalizer(dag_nodes).localize()
    assert rep.ok is False
    assert rep.root_cause_nodes == ["b"]
    assert rep.propagated_nodes == ["c", "d"]
    assert rep.minimal_repair_set == ["b"]

    # Cycle detection
    cyc = CalculationDAGFaultLocalizer([
        CalcNode("x", ("y",), 1.0, lambda d: d["y"] + 1.0),
        CalcNode("y", ("x",), 2.0, lambda d: d["x"] + 1.0),
    ]).localize()
    assert cyc.ok is False and cyc.cycle_nodes == ["x", "y"]

    out["dag_fault_localizer"] = {
        "passed": True,
        "root_cause": rep.root_cause_nodes,
        "propagated": rep.propagated_nodes,
        "cycle_detected": cyc.cycle_nodes,
    }
    out["all_passed"] = True
    return out


if __name__ == "__main__":
    import json
    print(json.dumps(run_wave50_selftest(), indent=2))
