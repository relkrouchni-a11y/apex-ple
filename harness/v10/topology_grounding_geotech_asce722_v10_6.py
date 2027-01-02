#!/usr/bin/env python3
"""APEX-HERMES v10.6 (Wave 21) — MEP/SLD Topology & Conservation Auditor, Unconditional S3-Before-S1 Numeric Grounding Gate, and Geotech / ASCE 7-22 Verifier.

Synthesizes Cycle #6 out-of-the-box verified research (all outside Kaggle):
1. MepSldTopologyAndConservationAuditor:
   - Graph topology checks (pyDEXPI / arXiv:2502.18493v2 / ChatP&ID arXiv:2603.22528v1):
     orphan ports, SOURCE/SINK flow conflicts, dead-end pipes/ducts, isolated valves,
     missing pump discharge check valve, and overpressure propagation (P_design > MAWP without PRV/PSV).
   - Conservation-law matrix checks: KCL nodal flow/current balance (A @ m + s = 0),
     KVL pressure-loop closure (B @ dp = 0), steady-state HX/AHU thermal balance,
     NEMA MG-1 3-phase unbalance (vs spread), and electrical SLD radiality (arXiv:2610.12154v1).
2. UnconditionalNumericGroundingGate:
   - RetryRealistic (arXiv:2611.28341v1) & MedSci Skills (arXiv:2606.09500v4):
     runs unconditionally on deliverable emission (eliminating partial_success silent fabrication);
     S3 recomputes sum/mean/count from retrieved rows BEFORE S1 raw grounding veto;
     explicitly catches sign flips and invented constants.
3. GeotechAndAsce722Verifier:
   - Shallow footing GWT Cases I/II/III + phi=0 undrained branch + Meyerhof eccentricity.
   - Mononobe-Okabe seismic active earth pressure K_AE with domain/singularity guards.
   - ASCE 7-22 ELF base shear, strength-level story drift, P-Delta stability theta_max,
     accidental torsion Ax, and ASCE 7-22 strength-level snow/tornado LRFD load envelopes.
"""
from __future__ import annotations

import math
import re
from collections import deque
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Dict, Iterable, List, Literal, Optional, Sequence, Set, Tuple


# ---------------------------------------------------------------------------
# 1. MEP / P&ID & Electrical SLD Topology + Conservation-Law Auditor
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class NetworkNode:
    node_id: str
    kind: str  # "Pump", "CheckValve", "Valve", "PRV", "Pipe", "Vessel", "Bus", "Source"
    mawp_bar: Optional[float] = None
    design_p_bar: Optional[float] = None
    is_boundary_terminal: bool = False


@dataclass(frozen=True)
class NetworkEdge:
    src: str
    dst: str
    src_port_dir: Literal["SOURCE", "SINK", "BIDIR"] = "SOURCE"
    dst_port_dir: Literal["SOURCE", "SINK", "BIDIR"] = "SINK"


class MepSldTopologyAndConservationAuditor:
    """Deterministic pure-Python graph & conservation-law verifier (zero external graph deps)."""

    @staticmethod
    def audit_pid_topology(
        nodes: Sequence[NetworkNode],
        edges: Sequence[NetworkEdge],
        source_ids: Set[str],
    ) -> List[Dict[str, str]]:
        issues: List[Dict[str, str]] = []
        nmap = {n.node_id: n for n in nodes}
        out_adj: Dict[str, List[str]] = {n.node_id: [] for n in nodes}
        in_adj: Dict[str, List[str]] = {n.node_id: [] for n in nodes}
        undir: Dict[str, Set[str]] = {n.node_id: set() for n in nodes}

        for e in edges:
            if e.src_port_dir in ("SOURCE", "SINK") and e.src_port_dir == e.dst_port_dir:
                issues.append({
                    "code": "FLOW_DIRECTION_CONFLICT",
                    "entity": f"{e.src}->{e.dst}",
                    "message": f"Connected ports share conflicting FlowDirection={e.src_port_dir}.",
                })
            out_adj[e.src].append(e.dst)
            in_adj[e.dst].append(e.src)
            undir[e.src].add(e.dst)
            undir[e.dst].add(e.src)

        # Dead-end pipes, isolated valves, missing pump discharge check valve, overpressure without PRV
        for n in nodes:
            deg = len(undir[n.node_id])
            if deg == 0 and not n.is_boundary_terminal:
                issues.append({"code": "ORPHAN_NODE", "entity": n.node_id, "message": f"{n.kind} has 0 connections."})
            if n.kind == "Pipe" and deg == 1 and not n.is_boundary_terminal:
                issues.append({"code": "DEAD_END_PIPE", "entity": n.node_id, "message": "Pipe segment terminates in dead-end."})
            if n.kind == "Valve" and (len(in_adj[n.node_id]) == 0 or len(out_adj[n.node_id]) == 0):
                issues.append({"code": "ISOLATED_VALVE", "entity": n.node_id, "message": "Valve lacks upstream or downstream flow path."})
            if n.kind == "Pump":
                # Rule 19 (arXiv:2502.18493v2): pump discharge must have an intervening CheckValve before vessels/headers
                discharge_kinds = {nmap[d].kind for d in out_adj[n.node_id] if d in nmap}
                if "CheckValve" not in discharge_kinds:
                    issues.append({"code": "MISSING_PUMP_CHECK_VALVE", "entity": n.node_id, "message": "Pump discharge lacks CheckValve."})

        for e in edges:
            u, v = nmap[e.src], nmap[e.dst]
            if u.design_p_bar is not None and v.mawp_bar is not None and u.design_p_bar > v.mawp_bar + 1e-6:
                if u.kind != "PRV" and v.kind != "PRV":
                    issues.append({
                        "code": "OVERPRESSURE_NO_PRV",
                        "entity": f"{u.node_id}->{v.node_id}",
                        "message": f"Upstream P_design={u.design_p_bar} bar > downstream MAWP={v.mawp_bar} bar without PRV/PSV.",
                    })

        # Unreachable components from declared sources
        visited: Set[str] = set()
        q = deque(s for s in source_ids if s in undir)
        while q:
            cur = q.popleft()
            if cur in visited:
                continue
            visited.add(cur)
            for nb in undir[cur]:
                if nb not in visited:
                    q.append(nb)
        for n in nodes:
            if n.node_id not in visited and len(undir[n.node_id]) > 0:
                issues.append({"code": "DISCONNECTED_SUBGRAPH", "entity": n.node_id, "message": "Unreachable from any plant source."})
        return issues

    @staticmethod
    def check_kcl_kvl(
        incidence_A: Sequence[Sequence[float]],
        cycle_B: Sequence[Sequence[float]],
        flows: Sequence[float],
        ext_injections: Sequence[float],
        dp_signed: Sequence[float],
        tol_flow: float = 1e-6,
        tol_dp: float = 1.0,
    ) -> Dict[str, object]:
        r_kcl = [sum(a * f for a, f in zip(row, flows)) + s for row, s in zip(incidence_A, ext_injections)]
        r_kvl = [sum(b * dp for b, dp in zip(row, dp_signed)) for row in cycle_B]
        max_kcl = max((abs(x) for x in r_kcl), default=0.0)
        max_kvl = max((abs(x) for x in r_kvl), default=0.0)
        return {"kcl_ok": max_kcl <= tol_flow, "max_kcl": max_kcl, "kvl_ok": max_kvl <= tol_dp, "max_kvl": max_kvl}

    @staticmethod
    def check_hx_thermal_balance(
        m_hot: float, cp_hot: float, t_h_in: float, t_h_out: float,
        m_cold: float, cp_cold: float, t_c_in: float, t_c_out: float,
        rel_tol: float = 0.05,
    ) -> Dict[str, object]:
        q_hot = m_hot * cp_hot * (t_h_in - t_h_out)
        q_cold = m_cold * cp_cold * (t_c_out - t_c_in)
        denom = max(abs(q_hot), abs(q_cold), 1e-6)
        rel_err = abs(q_hot - q_cold) / denom
        return {"ok": rel_err <= rel_tol, "q_hot": q_hot, "q_cold": q_cold, "rel_err": rel_err}

    @staticmethod
    def check_3ph_panel_balance(
        phase_loads_kva: Tuple[float, float, float],
        max_nema_pct: float = 10.0,
    ) -> Dict[str, object]:
        avg = sum(phase_loads_kva) / 3.0
        if avg <= 1e-12:
            return {"ok": True, "nema_unbal_pct": 0.0, "spread_pct": 0.0}
        nema_pct = 100.0 * max(abs(x - avg) for x in phase_loads_kva) / avg
        spread_pct = 100.0 * (max(phase_loads_kva) - min(phase_loads_kva)) / avg
        return {"ok": nema_pct <= max_nema_pct, "nema_unbal_pct": round(nema_pct, 3), "spread_pct": round(spread_pct, 3)}

    @staticmethod
    def check_sld_radiality(nodes: Sequence[str], closed_edges: Sequence[Tuple[str, str]], roots: Set[str]) -> Dict[str, object]:
        """Exact tree/forest radiality check (arXiv:2610.12154v1): |E|==|N|-k, 0 cycles, 1 root/component."""
        adj: Dict[str, List[str]] = {n: [] for n in nodes}
        for u, v in closed_edges:
            adj[u].append(v)
            adj[v].append(u)
        visited: Set[str] = set()
        unpowered = 0
        multi_source = 0
        has_cycle = False
        for n in nodes:
            if n in visited:
                continue
            comp: Set[str] = set()
            comp_edges = 0
            q = deque([n])
            while q:
                cur = q.popleft()
                if cur in comp:
                    continue
                comp.add(cur)
                visited.add(cur)
                comp_edges += len(adj[cur])
                for nb in adj[cur]:
                    if nb not in comp:
                        q.append(nb)
            comp_edges //= 2
            if comp_edges >= len(comp):
                has_cycle = True
            r_cnt = len(comp & roots)
            if r_cnt == 0:
                unpowered += 1
            elif r_cnt > 1:
                multi_source += 1
        card_ok = len(closed_edges) == len(nodes) - len(roots)
        return {
            "radial_ok": (not has_cycle and unpowered == 0 and multi_source == 0 and card_ok),
            "has_cycle": has_cycle,
            "unpowered_components": unpowered,
            "multi_source_components": multi_source,
            "cardinality_ok": card_ok,
        }


# ---------------------------------------------------------------------------
# 2. Unconditional S3-Before-S1 Numeric Grounding & Sign-Flip Gate
# ---------------------------------------------------------------------------

_NUM_RE = re.compile(r"(?<![A-Za-z0-9_])([+-]?\d{1,3}(?:,\d{3})*(?:\.\d+)?|[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)")


class UnconditionalNumericGroundingGate:
    """RetryRealistic (arXiv:2611.28341v1) S3-before-S1 post-tool numeric reconciliation."""

    @staticmethod
    def extract_numbers(text: str) -> List[float]:
        out: List[float] = []
        for raw in _NUM_RE.findall(text):
            try:
                out.append(float(Decimal(raw.replace(",", ""))))
            except InvalidOperation:
                pass
        return out

    @classmethod
    def verify(
        cls,
        answer_text: str,
        tool_outputs: Sequence[str],
        rows: Optional[Sequence[float]] = None,
        agg: Optional[Literal["sum", "mean", "count"]] = None,
        rel_tol: float = 1e-3,
        abs_tol: float = 1e-4,
    ) -> Dict[str, object]:
        claimed = cls.extract_numbers(answer_text)
        if not claimed:
            return {"status": "RESTATE", "stage": "S2_SURFACE", "reason": "No checkable numeric value."}

        # S3 MUST run before S1 so valid derived aggregations are not falsely vetoed as ungrounded
        if rows is not None and agg is not None:
            if agg == "sum":
                expected = float(sum(rows))
            elif agg == "mean":
                expected = float(sum(rows) / len(rows)) if rows else 0.0
            else:
                expected = float(len(rows))
            if any(math.isclose(c, expected, rel_tol=rel_tol, abs_tol=abs_tol) for c in claimed):
                return {"status": "PASS", "stage": "S3_RECOMPUTE", "expected": expected}
            return {"status": "VETO", "stage": "S3_RECOMPUTE", "expected": expected, "claimed": claimed}

        grounded = [v for out in tool_outputs for v in cls.extract_numbers(out)]
        ungrounded = [c for c in claimed if not any(math.isclose(c, g, rel_tol=rel_tol, abs_tol=abs_tol) for g in grounded)]
        sign_flips = [c for c in ungrounded if any(math.isclose(-c, g, rel_tol=rel_tol, abs_tol=abs_tol) for g in grounded)]
        if sign_flips:
            return {"status": "VETO", "stage": "S1_SIGN_FLIP", "sign_flips": sign_flips}
        if len(ungrounded) == len(claimed):
            return {"status": "VETO", "stage": "S1_UNGROUNDED", "ungrounded": ungrounded}
        return {"status": "WARN" if ungrounded else "PASS", "stage": "S1_GROUNDING", "ungrounded": ungrounded}


# ---------------------------------------------------------------------------
# 3. Geotechnical & ASCE 7-22 Deterministic Verifier
# ---------------------------------------------------------------------------

class GeotechAndAsce722Verifier:
    """Headless deterministic formulas & silent-trap checks for geotech + ASCE 7-22."""

    @staticmethod
    def bearing_capacity_meyerhof_gwt(
        c_kpa: float,
        phi_deg: float,
        gamma_kn_m3: float,
        gamma_sat_kn_m3: float,
        df_m: float,
        b_m: float,
        l_m: float,
        dw_m: float,
        e_b_m: float = 0.0,
        e_l_m: float = 0.0,
        gamma_w: float = 9.81,
    ) -> Dict[str, float]:
        b_eff = b_m - 2.0 * abs(e_b_m)
        l_eff = l_m - 2.0 * abs(e_l_m)
        if b_eff <= 0.0 or l_eff <= 0.0:
            raise ValueError("Eccentricity exceeds B/2 or L/2 (zero/negative effective footing width).")

        gamma_prime = gamma_sat_kn_m3 - gamma_w
        if dw_m <= df_m:
            q_eff = gamma_kn_m3 * max(0.0, dw_m) + gamma_prime * (df_m - max(0.0, dw_m))
            gamma_wedge = gamma_prime
        elif dw_m <= df_m + b_eff:
            q_eff = gamma_kn_m3 * df_m
            gamma_wedge = gamma_prime + ((dw_m - df_m) / b_eff) * (gamma_kn_m3 - gamma_prime)
        else:
            q_eff = gamma_kn_m3 * df_m
            gamma_wedge = gamma_kn_m3

        # Explicit phi=0 undrained clay branch prevents division-by-zero in Nc=(Nq-1)/tan(phi)
        if abs(phi_deg) < 1e-9:
            nc, nq, ng = 5.14, 1.0, 0.0
        else:
            phi = math.radians(phi_deg)
            nq = math.exp(math.pi * math.tan(phi)) * (math.tan(math.radians(45.0 + phi_deg / 2.0)) ** 2)
            nc = (nq - 1.0) / math.tan(phi)
            ng = (nq - 1.0) * math.tan(1.4 * phi)

        q_ult = c_kpa * nc + q_eff * nq + 0.5 * gamma_wedge * b_eff * ng
        return {"q_ult_kpa": round(q_ult, 3), "b_eff_m": round(b_eff, 4), "q_eff_kpa": round(q_eff, 3), "nc": round(nc, 3)}

    @staticmethod
    def mononobe_okabe_active(
        phi_deg: float, delta_deg: float, beta_deg: float, i_deg: float, kh: float, kv: float = 0.0
    ) -> float:
        if 1.0 - kv <= 0.0:
            raise ValueError("Invalid vertical seismic coefficient kv >= 1.0.")
        theta = math.atan(kh / (1.0 - kv))
        phi, delta, beta, i = map(math.radians, (phi_deg, delta_deg, beta_deg, i_deg))
        if phi - theta - i < 0.0:
            raise ValueError("M-O domain error: phi - theta - i < 0 (backfill unstable under kh).")
        if delta + beta + theta >= math.pi / 2.0 - 1e-6:
            raise ValueError("M-O singularity: delta + beta + theta >= 90 deg.")
        rad = (math.sin(phi + delta) * math.sin(phi - theta - i)) / (
            math.cos(delta + beta + theta) * math.cos(i - beta)
        )
        if rad < 0.0:
            raise ValueError("M-O negative sqrt argument.")
        denom = math.cos(theta) * (math.cos(beta) ** 2) * math.cos(delta + beta + theta) * ((1.0 + math.sqrt(rad)) ** 2)
        return (math.cos(phi - theta - beta) ** 2) / denom

    @staticmethod
    def verify_asce7_22_elf_drift_pdelta(
        sds: float, sd1: float, s1: float, r_factor: float, ie: float, cd: float,
        t_sec: float, w_kip: float, hsx_in: float, delta_xe_in: float,
        px_kip: float, vx_kip: float, delta_max_in: float, delta_avg_in: float,
        beta_shear: float = 1.0, risk_cat: int = 2,
    ) -> Dict[str, object]:
        cs_base = sds / (r_factor / ie)
        cs_max = sd1 / (t_sec * (r_factor / ie))
        cs_min = max(0.044 * sds * ie, 0.01)
        if s1 >= 0.6:
            cs_min = max(cs_min, 0.5 * s1 / (r_factor / ie))
        cs = max(min(cs_base, cs_max), cs_min)
        v_base = cs * w_kip

        delta_x = cd * delta_xe_in / ie
        delta_a = {1: 0.020, 2: 0.020, 3: 0.015, 4: 0.010}[risk_cat] * hsx_in
        theta = (px_kip * delta_x * ie) / (vx_kip * hsx_in * cd)
        theta_max = min(0.5 / (beta_shear * cd), 0.25)
        ax = min(3.0, max(1.0, (delta_max_in / (1.2 * delta_avg_in)) ** 2))
        return {
            "cs": round(cs, 5),
            "v_kip": round(v_base, 2),
            "delta_x_in": round(delta_x, 4),
            "delta_a_in": round(delta_a, 4),
            "drift_ok": delta_x <= delta_a,
            "theta": round(theta, 5),
            "theta_max": round(theta_max, 5),
            "p_delta_required": theta > 0.10,
            "theta_ok": theta <= theta_max,
            "ax_torsion": round(ax, 4),
        }

    @staticmethod
    def asce7_22_lrfd_envelope(
        d: float, l: float, lr: float = 0.0, s_strength: float = 0.0,
        r_rain: float = 0.0, w_or_wt: float = 0.0, eh: float = 0.0, ev: float = 0.0,
    ) -> Dict[str, float]:
        """ASCE 7-22 Section 2.3.1/2.3.6 LRFD combos (strength-level snow S: 0.3S, 1.0S, 0.15S)."""
        combos = {
            "1a_dead": 1.4 * d,
            "2a_live": 1.2 * d + 1.6 * l + max(0.5 * lr, 0.3 * s_strength, 0.5 * r_rain),
            "3a_roof_snow": 1.2 * d + max(1.6 * lr, 1.0 * s_strength, 1.6 * r_rain) + max(l, 0.5 * abs(w_or_wt)),
            "4a_wind_grav": 1.2 * d + 1.0 * w_or_wt + l + max(0.5 * lr, 0.3 * s_strength, 0.5 * r_rain),
            "5a_wind_uplift": 0.9 * d + 1.0 * w_or_wt,
            "6_seismic_grav": 1.2 * d + ev + eh + l + 0.15 * s_strength,
            "7_seismic_uplift": 0.9 * d - ev + eh,
        }
        return {k: round(v, 3) for k, v in combos.items()}


# ---------------------------------------------------------------------------
# Self-Tests
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    aud = MepSldTopologyAndConservationAuditor()

    # 1. P&ID topology traps
    nodes = [
        NetworkNode("P1", "Pump", design_p_bar=10.0),
        NetworkNode("T_LOW", "Vessel", mawp_bar=2.0),       # overpressure + missing check valve
        NetworkNode("PIPE_DEAD", "Pipe"),                   # dead-end pipe
        NetworkNode("V_ISO", "Valve"),                      # isolated valve
        NetworkNode("PIPE_ORPH", "Pipe"),                   # disconnected from P1
    ]
    edges = [
        NetworkEdge("P1", "T_LOW", "SOURCE", "SINK"),
        NetworkEdge("T_LOW", "PIPE_DEAD", "SOURCE", "SOURCE"),  # flow conflict!
        NetworkEdge("V_ISO", "PIPE_ORPH", "SOURCE", "SINK"),    # disconnected & V_ISO has in_degree=0
    ]
    pid_issues = aud.audit_pid_topology(nodes, edges, source_ids={"P1"})
    pid_codes = {i["code"] for i in pid_issues}
    assert {"FLOW_DIRECTION_CONFLICT", "DEAD_END_PIPE", "ISOLATED_VALVE", "MISSING_PUMP_CHECK_VALVE", "OVERPRESSURE_NO_PRV", "DISCONNECTED_SUBGRAPH"} <= pid_codes, pid_codes

    # 2. KCL/KVL, HX balance, 3-phase NEMA, SLD radiality
    res_kk = aud.check_kcl_kvl([[1, -1, 0], [0, 1, -1]], [[1, 1, -1]], [5.0, 5.0, 5.0], [0.0, 0.0], [10.0, 15.0, 25.0])
    assert res_kk["kcl_ok"] and res_kk["kvl_ok"]
    res_kk_bad = aud.check_kcl_kvl([[1, -1, 0], [0, 1, -1]], [[1, 1, -1]], [5.0, 5.0, 5.0], [-5.0, 0.0], [10.0, 15.0, 20.0])
    assert not res_kk_bad["kcl_ok"] and not res_kk_bad["kvl_ok"]
    assert aud.check_hx_thermal_balance(2.0, 4.18, 80.0, 60.0, 4.0, 4.18, 20.0, 30.0)["ok"]
    assert not aud.check_hx_thermal_balance(2.0, 4.18, 80.0, 60.0, 2.0, 4.18, 20.0, 30.0)["ok"]
    bal_ok = aud.check_3ph_panel_balance((100.0, 104.0, 96.0))
    bal_bad = aud.check_3ph_panel_balance((100.0, 140.0, 60.0))
    assert bal_ok["ok"] and not bal_bad["ok"] and bal_bad["nema_unbal_pct"] == 40.0
    assert aud.check_sld_radiality(["S1", "B1", "B2"], [("S1", "B1"), ("B1", "B2")], {"S1"})["radial_ok"]
    assert not aud.check_sld_radiality(["S1", "B1", "B2"], [("S1", "B1"), ("B1", "B2"), ("B2", "S1")], {"S1"})["radial_ok"]

    # 3. Unconditional S3-before-S1 Numeric Grounding Gate
    assert UnconditionalNumericGroundingGate.verify("Total load is 150.5 kW", ["row1=50.5", "row2=100.0"], rows=[50.5, 100.0], agg="sum")["status"] == "PASS"
    assert UnconditionalNumericGroundingGate.verify("Total load is 199.0 kW", ["row1=50.5", "row2=100.0"], rows=[50.5, 100.0], agg="sum")["status"] == "VETO"
    assert UnconditionalNumericGroundingGate.verify("Moment is -42.5 kN*m", ["M_max = 42.5 kN*m"])["stage"] == "S1_SIGN_FLIP"
    assert UnconditionalNumericGroundingGate.verify("Safety factor is 9.99", ["FS = 1.85"])["stage"] == "S1_UNGROUNDED"

    # 4. Geotech + ASCE 7-22
    clay = GeotechAndAsce722Verifier.bearing_capacity_meyerhof_gwt(50.0, 0.0, 18.0, 19.5, 1.5, 2.0, 2.0, dw_m=0.5)
    assert clay["nc"] == 5.14 and clay["q_ult_kpa"] > 250.0
    kae = GeotechAndAsce722Verifier.mononobe_okabe_active(35.0, 15.0, 0.0, 0.0, kh=0.15)
    assert 0.30 < kae < 0.50
    try:
        GeotechAndAsce722Verifier.mononobe_okabe_active(20.0, 10.0, 0.0, 15.0, kh=0.30)
        raise AssertionError("Expected M-O domain error")
    except ValueError:
        pass
    elf = GeotechAndAsce722Verifier.verify_asce7_22_elf_drift_pdelta(
        sds=0.80, sd1=0.45, s1=0.40, r_factor=6.0, ie=1.0, cd=5.0,
        t_sec=0.75, w_kip=2000.0, hsx_in=144.0, delta_xe_in=0.45,
        px_kip=2000.0, vx_kip=200.0, delta_max_in=0.60, delta_avg_in=0.45, risk_cat=2,
    )
    assert elf["drift_ok"] and elf["theta_ok"] and elf["ax_torsion"] > 1.0
    env = GeotechAndAsce722Verifier.asce7_22_lrfd_envelope(d=100.0, l=50.0, s_strength=60.0, w_or_wt=40.0, eh=35.0, ev=10.0)
    assert env["2a_live"] == 218.0 and env["6_seismic_grav"] == 224.0

    print(
        f"ALL WAVE 21 TOPOLOGY+GROUNDING+GEOTECH+ASCE722 SELFTESTS PASSED "
        f"(pid_bugs={len(pid_codes)}, kae={kae:.3f}, Cs={elf['cs']}, Ax={elf['ax_torsion']}, env_6={env['6_seismic_grav']})"
    )


if __name__ == "__main__":
    _run_selftests()
