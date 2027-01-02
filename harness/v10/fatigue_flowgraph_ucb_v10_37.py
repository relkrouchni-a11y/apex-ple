#!/usr/bin/env python3
"""
APEX-HERMES v10.37 — Wave 51 Deterministic Verification Module
Zero external dependencies (Python 3 stdlib only).

Three high-leverage Stage 2 physical-engineering & harness verifiers:
1. ShaftFatigueAndISO281Verifier:
   - Shigley combined bending + torsion solid-shaft fatigue (DE-Goodman, DE-Gerber,
     DE-ASME Elliptic, DE-Soderberg) with exact 0.75=(sqrt(3)/2)^2 von Mises torsion factor,
     Marin endurance limit derating, and mandatory Langer first-cycle static yield check.
   - ISO 281:2007 rolling-element bearing rating life (L10 = (C/P)^p with p=3 ball vs p=10/3
     roller, L10h = (10^6/(60*n_rpm))*L10, equivalent load P = X*Fr + Y*Fa, Weibull a_1).
2. FlowConservationGraphVerifier:
   - Signed incidence KCL / mass balance (A*F + s = 0) + global closure (sum(s) = 0).
   - Directed fundamental cycle KVL / hydraulic head-loss balance using sign-preserving
     r_e * |Q_e|^(n-1) * Q_e - H_pump_e (catching Q^2 reversal trap & KCL-only bypass).
   - Steady-flow First Law enthalpy balance (sum(m_in*h_in) + Q_dot - W_dot = sum(m_out*h_out))
     catching compressor/pump work sign reversal and recycle tear-stream mismatch.
3. UCBRepairStrategyRouter:
   - Deterministic Cost-Normalized Discounted UCB1 repair operator router (CostAda/Ballad/
     WISERouter/BAVT synthesis) with conservative hard remaining-budget gate, cold-start
     round-robin, and dual stagnation + low-ROI early-stop.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple


# ============================================================================
# 1. Shigley Shaft Fatigue & ISO 281:2007 Bearing Life Verifier
# ============================================================================

ISO281_A1_TABLE: Dict[float, float] = {
    90.0: 1.00,
    95.0: 0.64,
    96.0: 0.55,
    97.0: 0.47,
    98.0: 0.37,
    99.0: 0.25,
    99.9: 0.093,
}


class ShaftFatigueAndISO281Verifier:
    """Deterministic mechanical verifier for combined-loading shaft fatigue and ISO 281 bearings."""

    @staticmethod
    def shaft_fatigue_analysis(
        *,
        d_mm: float,
        ma_nm: float,
        ta_nm: float,
        mm_nm: float,
        tm_nm: float,
        sut_mpa: float,
        sy_mpa: float,
        se_mpa: float,
        kf: float = 1.0,
        kfs: float = 1.0,
    ) -> Dict[str, Any]:
        if d_mm <= 0 or sut_mpa <= 0 or sy_mpa <= 0 or se_mpa <= 0:
            raise ValueError("Diameter and strengths must be strictly positive.")
        d_m = d_mm / 1000.0
        # A = sqrt(4*(Kf*Ma)^2 + 3*(Kfs*Ta)^2), sigma_a' = 16*A / (pi*d^3) [Pa -> MPa]
        cap_a = math.sqrt(4.0 * (kf * ma_nm) ** 2 + 3.0 * (kfs * ta_nm) ** 2)
        cap_b = math.sqrt(4.0 * (kf * mm_nm) ** 2 + 3.0 * (kfs * tm_nm) ** 2)
        sigma_a_mpa = (16.0 * cap_a / (math.pi * (d_m ** 3))) / 1e6
        sigma_m_mpa = (16.0 * cap_b / (math.pi * (d_m ** 3))) / 1e6

        inv_goodman = (sigma_a_mpa / se_mpa) + (sigma_m_mpa / sut_mpa)
        nf_goodman = 1.0 / inv_goodman if inv_goodman > 0 else float("inf")

        inv_elliptic = math.hypot(sigma_a_mpa / se_mpa, sigma_m_mpa / sy_mpa)
        nf_elliptic = 1.0 / inv_elliptic if inv_elliptic > 0 else float("inf")

        inv_soderberg = (sigma_a_mpa / se_mpa) + (sigma_m_mpa / sy_mpa)
        nf_soderberg = 1.0 / inv_soderberg if inv_soderberg > 0 else float("inf")

        # DE-Gerber: nf*(sa/Se) + (nf*sm/Sut)^2 = 1
        if sigma_m_mpa == 0.0:
            nf_gerber = se_mpa / sigma_a_mpa if sigma_a_mpa > 0 else float("inf")
        else:
            a_q = (sigma_m_mpa / sut_mpa) ** 2
            b_q = sigma_a_mpa / se_mpa
            nf_gerber = (-b_q + math.sqrt(b_q * b_q + 4.0 * a_q)) / (2.0 * a_q)

        ny_langer = sy_mpa / (sigma_a_mpa + sigma_m_mpa) if (sigma_a_mpa + sigma_m_mpa) > 0 else float("inf")
        return {
            "A_nm": cap_a,
            "B_nm": cap_b,
            "sigma_a_mpa": sigma_a_mpa,
            "sigma_m_mpa": sigma_m_mpa,
            "nf_goodman": nf_goodman,
            "nf_asme_elliptic": nf_elliptic,
            "nf_gerber": nf_gerber,
            "nf_soderberg": nf_soderberg,
            "ny_langer": ny_langer,
            "static_yield_fail": ny_langer < 1.0,
        }

    @staticmethod
    def required_shaft_diameter_mm(
        *,
        ma_nm: float,
        ta_nm: float,
        mm_nm: float,
        tm_nm: float,
        sut_mpa: float,
        sy_mpa: float,
        se_mpa: float,
        nf_target: float,
        kf: float = 1.0,
        kfs: float = 1.0,
        criterion: str = "goodman",
    ) -> float:
        cap_a = math.sqrt(4.0 * (kf * ma_nm) ** 2 + 3.0 * (kfs * ta_nm) ** 2)
        cap_b = math.sqrt(4.0 * (kf * mm_nm) ** 2 + 3.0 * (kfs * tm_nm) ** 2)
        se_pa = se_mpa * 1e6
        sut_pa = sut_mpa * 1e6
        sy_pa = sy_mpa * 1e6
        crit = criterion.lower().strip()
        if crit == "goodman":
            d_m = ((16.0 * nf_target / math.pi) * (cap_a / se_pa + cap_b / sut_pa)) ** (1.0 / 3.0)
        elif crit == "asme_elliptic":
            d_m = ((16.0 * nf_target / math.pi) * math.hypot(cap_a / se_pa, cap_b / sy_pa)) ** (1.0 / 3.0)
        elif crit == "soderberg":
            d_m = ((16.0 * nf_target / math.pi) * (cap_a / se_pa + cap_b / sy_pa)) ** (1.0 / 3.0)
        elif crit == "gerber":
            term = 1.0 + math.sqrt(1.0 + (2.0 * cap_b * se_pa / max(cap_a * sut_pa, 1e-12)) ** 2)
            d_m = ((8.0 * nf_target * cap_a / (math.pi * se_pa)) * term) ** (1.0 / 3.0)
        else:
            raise ValueError(f"Unsupported fatigue criterion: {criterion!r}")
        return d_m * 1000.0

    @staticmethod
    def iso281_bearing_life(
        *,
        c_n: float,
        p_n: float,
        n_rpm: float,
        bearing_type: str = "ball",  # "ball" (p=3) or "roller" (p=10/3)
        reliability_pct: float = 90.0,
        a_iso: float = 1.0,
    ) -> Dict[str, Any]:
        if c_n <= 0 or p_n <= 0 or n_rpm <= 0:
            raise ValueError("C, P, and n_rpm must be strictly positive.")
        bt = bearing_type.lower().strip()
        if bt == "ball":
            p_exp = 3.0
        elif bt == "roller":
            p_exp = 10.0 / 3.0
        else:
            raise ValueError(f"bearing_type must be 'ball' or 'roller', got {bearing_type!r}")

        l10_mrev = (c_n / p_n) ** p_exp
        l10h = (1e6 / (60.0 * n_rpm)) * l10_mrev

        if reliability_pct in ISO281_A1_TABLE:
            a1 = ISO281_A1_TABLE[reliability_pct]
        else:
            a1 = 0.95 * (math.log(100.0 / reliability_pct) / math.log(100.0 / 90.0)) ** (2.0 / 3.0) + 0.05

        l_nm_mrev = a1 * a_iso * l10_mrev
        l_nmh = a1 * a_iso * l10h
        return {
            "p_exponent": p_exp,
            "l10_mrev": l10_mrev,
            "l10h_hours": l10h,
            "a1": a1,
            "l_nm_mrev": l_nm_mrev,
            "l_nmh_hours": l_nmh,
        }

    @staticmethod
    def audit_mechanical_design(
        *,
        reported: Dict[str, Any],
        shaft_inputs: Optional[Dict[str, Any]] = None,
        bearing_inputs: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        findings: List[Dict[str, Any]] = []
        if shaft_inputs is not None:
            ref = ShaftFatigueAndISO281Verifier.shaft_fatigue_analysis(**shaft_inputs)
            if ref["static_yield_fail"] and reported.get("safe", False):
                findings.append({
                    "code": "LANGER_STATIC_YIELD_BYPASS",
                    "message": (
                        f"Reported shaft safe (nf_goodman={ref['nf_goodman']:.3f}) "
                        f"but Langer first-cycle yield fails (ny={ref['ny_langer']:.3f} < 1.0)."
                    ),
                })
            for k in ("nf_goodman", "ny_langer", "sigma_a_mpa", "sigma_m_mpa"):
                if k in reported:
                    v = float(reported[k])
                    exp = ref[k]
                    if abs(v - exp) / max(abs(exp), 1e-9) > rel_tol:
                        findings.append({
                            "code": f"SHAFT_{k.upper()}_MISMATCH",
                            "reported": v,
                            "expected": round(exp, 4),
                            "message": f"Shaft {k}={v:.4g} vs exact {exp:.4g}.",
                        })

        if bearing_inputs is not None:
            ref_b = ShaftFatigueAndISO281Verifier.iso281_bearing_life(**bearing_inputs)
            if "l10h_hours" in reported:
                v = float(reported["l10h_hours"])
                exp = ref_b["l10h_hours"]
                if abs(v - exp) / max(abs(exp), 1e-9) > rel_tol:
                    hint = ""
                    if bearing_inputs.get("bearing_type") == "roller":
                        wrong_p3 = (1e6 / (60.0 * bearing_inputs["n_rpm"])) * ((bearing_inputs["c_n"] / bearing_inputs["p_n"]) ** 3.0)
                        if abs(v - wrong_p3) / max(wrong_p3, 1e-9) < 0.03:
                            hint = " (used ball exponent p=3 instead of roller p=10/3)"
                    findings.append({
                        "code": "ISO281_L10H_MISMATCH",
                        "reported": v,
                        "expected": round(exp, 2),
                        "message": f"Bearing L10h={v:.2f} h vs exact {exp:.2f} h{hint}.",
                    })
        return {"passed": len(findings) == 0, "findings": findings}


# ============================================================================
# 2. Flow Network Conservation & Kirchhoff KCL/KVL Graph Verifier
# ============================================================================

class FlowConservationGraphVerifier:
    """
    Deterministic conservation-law verifier for directed engineering flow networks:
    - Nodal KCL / mass balance: sum(inflows) - sum(outflows) + net_source_i = 0
    - Global boundary closure: sum(net_source_i) = 0
    - Directed cycle KVL / hydraulic head-loss balance using sign-preserving r*|Q|^(n-1)*Q - H_pump
    - Steady-flow First Law thermal enthalpy balance: sum(m_in*h_in) + Q_dot - W_dot = sum(m_out*h_out)
    """

    @staticmethod
    def verify_hydraulic_network(
        *,
        nodes: Sequence[str],
        external_sources: Mapping[str, float],
        edges: Sequence[Dict[str, Any]],
        loops: Sequence[Sequence[Tuple[str, int]]],
        exponent_n: float = 2.0,
        abs_tol: float = 1e-4,
        rel_tol: float = 1e-3,
    ) -> Dict[str, Any]:
        """
        edges: [{'id': str, 'u': str, 'v': str, 'r': float, 'q': float, 'h_pump': float (opt)}]
        loops: list of cycles, each a list of (edge_id, sign in {+1, -1})
        """
        findings: List[Dict[str, Any]] = []
        edge_map = {e["id"]: e for e in edges}

        # Global closure check
        global_sum = math.fsum(float(external_sources.get(n, 0.0)) for n in nodes)
        scale_src = max((abs(float(external_sources.get(n, 0.0))) for n in nodes), default=1.0)
        if abs(global_sum) > max(abs_tol, rel_tol * scale_src):
            findings.append({
                "code": "FLOW_GLOBAL_CLOSURE_FAIL",
                "residual": round(global_sum, 6),
                "message": f"Global boundary sources do not close: sum(s)={global_sum:.6g}.",
            })

        # Nodal KCL balance: inflows - outflows + s_i = 0
        node_in = {n: 0.0 for n in nodes}
        node_out = {n: 0.0 for n in nodes}
        for e in edges:
            q = float(e["q"])
            if not math.isfinite(q):
                findings.append({"code": "FLOW_NON_FINITE", "edge": e["id"], "message": f"Non-finite flow on edge {e['id']}."})
                continue
            node_out[e["u"]] += q
            node_in[e["v"]] += q

        nodal_residuals: Dict[str, float] = {}
        for n in nodes:
            s_i = float(external_sources.get(n, 0.0))
            res = node_in[n] - node_out[n] + s_i
            nodal_residuals[n] = res
            scale = max(abs(node_in[n]), abs(node_out[n]), abs(s_i), 1.0)
            if abs(res) > max(abs_tol, rel_tol * scale):
                findings.append({
                    "code": "FLOW_KCL_NODAL_IMBALANCE",
                    "node": n,
                    "residual": round(res, 6),
                    "message": f"Node '{n}' KCL residual={res:.6g} exceeds tolerance.",
                })

        # Loop KVL head-loss balance: sum(sign * (r * |Q|^(n-1) * Q - H_pump)) = 0
        loop_residuals: List[float] = []
        for idx, cycle in enumerate(loops):
            terms: List[float] = []
            max_term = 0.0
            for eid, sign in cycle:
                e = edge_map[eid]
                q = float(e["q"])
                r = float(e["r"])
                hp = float(e.get("h_pump", 0.0))
                hl = r * (abs(q) ** (exponent_n - 1.0)) * q - hp
                t = sign * hl
                terms.append(t)
                max_term = max(max_term, abs(t))
            lres = math.fsum(terms)
            loop_residuals.append(lres)
            if abs(lres) > max(abs_tol, rel_tol * max(max_term, 1.0)):
                findings.append({
                    "code": "FLOW_KVL_LOOP_IMBALANCE",
                    "loop_index": idx,
                    "residual": round(lres, 6),
                    "message": f"Loop {idx} KVL head-loss residual={lres:.6g} exceeds tolerance.",
                })

        return {
            "passed": len(findings) == 0,
            "nodal_residuals": nodal_residuals,
            "loop_residuals": loop_residuals,
            "findings": findings,
        }

    @staticmethod
    def verify_control_volume_energy(
        *,
        inlets: Sequence[Tuple[float, float]],   # (m_dot_kg_s, h_kj_kg)
        outlets: Sequence[Tuple[float, float]],  # (m_dot_kg_s, h_kj_kg)
        q_in_kw: float = 0.0,
        w_out_kw: float = 0.0,  # positive = turbine work out; negative = pump/compressor work in
        rel_tol: float = 1e-3,
        abs_tol: float = 1e-3,
    ) -> Dict[str, Any]:
        findings: List[Dict[str, Any]] = []
        m_in = math.fsum(m for m, _ in inlets)
        m_out = math.fsum(m for m, _ in outlets)
        m_res = m_in - m_out
        if abs(m_res) > max(abs_tol, rel_tol * max(abs(m_in), abs(m_out), 1.0)):
            findings.append({
                "code": "CV_MASS_IMBALANCE",
                "residual_kg_s": round(m_res, 6),
                "message": f"Control-volume mass imbalance: m_in={m_in:.4g} vs m_out={m_out:.4g} kg/s.",
            })

        h_in = math.fsum(m * h for m, h in inlets)
        h_out = math.fsum(m * h for m, h in outlets)
        e_res = (h_in + q_in_kw - w_out_kw) - h_out
        scale = max(abs(h_in), abs(h_out), abs(q_in_kw), abs(w_out_kw), 1.0)
        if abs(e_res) > max(abs_tol, rel_tol * scale):
            # Check if flipping W_out sign resolves the balance (classic compressor/pump work sign trap)
            e_res_flipped = (h_in + q_in_kw + w_out_kw) - h_out
            is_work_flip = abs(w_out_kw) > abs_tol and abs(e_res_flipped) <= max(abs_tol, rel_tol * scale)
            findings.append({
                "code": "CV_WORK_SIGN_REVERSAL_TRAP" if is_work_flip else "CV_ENERGY_IMBALANCE",
                "residual_kw": round(e_res, 6),
                "message": (
                    f"Control-volume First Law residual={e_res:.4g} kW"
                    + (" (REVERSED PUMP/TURBINE WORK SIGN IN Q - W!)" if is_work_flip else ".")
                ),
            })

        return {"passed": len(findings) == 0, "mass_residual": m_res, "energy_residual_kw": e_res, "findings": findings}


# ============================================================================
# 3. Cost-Normalized Discounted UCB1 Repair Operator Router
# ============================================================================

@dataclass
class OperatorStats:
    name: str
    prior_cost_usd: float
    min_cost_usd: float = 1e-6
    eff_pulls: float = 0.0
    disc_gain_sum: float = 0.0
    disc_cost_sum: float = 0.0
    raw_pulls: int = 0
    last_gain: float = 0.0
    last_cost_usd: float = 0.0

    def mean_gain(self) -> float:
        return self.disc_gain_sum / self.eff_pulls if self.eff_pulls > 0.0 else 0.0

    def mean_cost_usd(self) -> float:
        if self.eff_pulls > 0.0:
            return max(self.disc_cost_sum / self.eff_pulls, self.min_cost_usd)
        return max(self.prior_cost_usd, self.min_cost_usd)

    def estimated_cost_usd(self) -> float:
        if self.raw_pulls == 0:
            return max(self.prior_cost_usd, self.min_cost_usd)
        return max(self.mean_cost_usd(), self.last_cost_usd, self.min_cost_usd)

    def gain_per_usd(self) -> float:
        return self.mean_gain() / self.mean_cost_usd()


@dataclass
class RouterDecision:
    operator: Optional[str]
    reason: str
    score: float
    estimated_cost_usd: float
    remaining_budget_usd: float
    expected_gain_per_usd: float


class UCBRepairStrategyRouter:
    """Deterministic Cost-Normalized Discounted UCB1 Repair Operator Router (stdlib only)."""

    def __init__(
        self,
        operator_prior_costs: Dict[str, float],
        total_budget_usd: float,
        exploration_c: float = 0.5,
        discount_gamma: float = 0.90,
        min_gain_per_usd: float = 0.0,
        max_stagnation_steps: int = 3,
        gain_epsilon: float = 1e-6,
        min_cost_usd: float = 1e-6,
        anneal_exploration_by_budget: bool = True,
    ) -> None:
        if not operator_prior_costs:
            raise ValueError("operator_prior_costs must be non-empty")
        if total_budget_usd < 0.0:
            raise ValueError("total_budget_usd must be >= 0")
        if not (0.0 < discount_gamma <= 1.0):
            raise ValueError("discount_gamma must be in (0, 1]")

        self.order: List[str] = list(operator_prior_costs.keys())
        self.stats: Dict[str, OperatorStats] = {
            name: OperatorStats(name=name, prior_cost_usd=float(cost), min_cost_usd=min_cost_usd)
            for name, cost in operator_prior_costs.items()
        }
        self.total_budget_usd = float(total_budget_usd)
        self.spent_usd = 0.0
        self.exploration_c = float(exploration_c)
        self.discount_gamma = float(discount_gamma)
        self.min_gain_per_usd = float(min_gain_per_usd)
        self.max_stagnation_steps = int(max_stagnation_steps)
        self.gain_epsilon = float(gain_epsilon)
        self.anneal_exploration_by_budget = anneal_exploration_by_budget
        self.total_steps = 0
        self.consecutive_no_gain = 0
        self.history: List[Tuple[int, str, float, float]] = []

    @property
    def remaining_budget_usd(self) -> float:
        return max(0.0, self.total_budget_usd - self.spent_usd)

    @property
    def budget_ratio_remaining(self) -> float:
        return self.remaining_budget_usd / self.total_budget_usd if self.total_budget_usd > 0.0 else 0.0

    def _affordable_operators(self) -> List[OperatorStats]:
        rem = self.remaining_budget_usd
        return [
            self.stats[name]
            for name in self.order
            if self.stats[name].estimated_cost_usd() <= rem + 1e-12
        ]

    def select(self) -> RouterDecision:
        rem = self.remaining_budget_usd
        if self.consecutive_no_gain >= self.max_stagnation_steps:
            return RouterDecision(
                None,
                f"early_stop_stagnation({self.consecutive_no_gain}>={self.max_stagnation_steps})",
                0.0, 0.0, rem, 0.0,
            )

        affordable = self._affordable_operators()
        if not affordable:
            return RouterDecision(None, "early_stop_budget_exhausted", 0.0, 0.0, rem, 0.0)

        for op in affordable:
            if op.raw_pulls == 0:
                return RouterDecision(op.name, "cold_start_round_robin", math.inf, op.estimated_cost_usd(), rem, 0.0)

        best_gpu = max(op.gain_per_usd() for op in affordable)
        if best_gpu < self.min_gain_per_usd:
            return RouterDecision(
                None,
                f"early_stop_low_gain_per_usd({best_gpu:.4f}<{self.min_gain_per_usd:.4f})",
                best_gpu, 0.0, rem, best_gpu,
            )

        n_total_eff = sum(op.eff_pulls for op in self.stats.values())
        log_n = math.log(max(n_total_eff, 1.0))
        c_eff = self.exploration_c * self.budget_ratio_remaining if self.anneal_exploration_by_budget else self.exploration_c

        best_op: Optional[OperatorStats] = None
        best_score = -math.inf
        for op in affordable:
            score = op.gain_per_usd() + c_eff * math.sqrt(max(log_n, 0.0) / op.eff_pulls)
            if score > best_score:
                best_score = score
                best_op = op

        assert best_op is not None
        return RouterDecision(
            best_op.name,
            "discounted_ucb1_cost_normalized",
            best_score,
            best_op.estimated_cost_usd(),
            rem,
            best_op.gain_per_usd(),
        )

    def update(self, operator_name: str, verifier_gain: float, cost_usd: float) -> None:
        if operator_name not in self.stats:
            raise KeyError(f"Unknown operator: {operator_name}")
        cost = max(0.0, float(cost_usd))
        gain = max(0.0, float(verifier_gain))
        g = self.discount_gamma
        for op in self.stats.values():
            op.eff_pulls *= g
            op.disc_gain_sum *= g
            op.disc_cost_sum *= g
        target = self.stats[operator_name]
        target.eff_pulls += 1.0
        target.disc_gain_sum += gain
        target.disc_cost_sum += cost
        target.raw_pulls += 1
        target.last_gain = gain
        target.last_cost_usd = cost
        self.spent_usd += cost
        self.total_steps += 1
        self.history.append((self.total_steps, operator_name, gain, cost))
        self.consecutive_no_gain = 0 if gain > self.gain_epsilon else self.consecutive_no_gain + 1


# ============================================================================
# Self-Test Suite (Verified Benchmarks + Adversarial Sabotage Traps)
# ============================================================================

def run_wave51_selftest() -> Dict[str, Any]:
    out: Dict[str, Any] = {}

    # --- Test 1: Shigley Prob. 7-1 SI + ISO 281 Ball & Roller Benchmarks ---
    d_good = ShaftFatigueAndISO281Verifier.required_shaft_diameter_mm(
        ma_nm=70.0, ta_nm=45.0, mm_nm=55.0, tm_nm=35.0,
        sut_mpa=700.0, sy_mpa=560.0, se_mpa=210.0, nf_target=2.0, kf=2.2, kfs=1.8, criterion="goodman",
    )
    assert abs(d_good - 27.270) < 0.01, f"d_good={d_good}"
    sh = ShaftFatigueAndISO281Verifier.shaft_fatigue_analysis(
        d_mm=d_good, ma_nm=70.0, ta_nm=45.0, mm_nm=55.0, tm_nm=35.0,
        sut_mpa=700.0, sy_mpa=560.0, se_mpa=210.0, kf=2.2, kfs=1.8,
    )
    assert abs(sh["nf_goodman"] - 2.000) < 1e-3 and abs(sh["ny_langer"] - 3.692) < 0.01

    br_ball = ShaftFatigueAndISO281Verifier.iso281_bearing_life(c_n=14000.0, p_n=2000.0, n_rpm=1500.0, bearing_type="ball", reliability_pct=99.0)
    assert abs(br_ball["l10_mrev"] - 343.00) < 0.01 and abs(br_ball["l10h_hours"] - 3811.11) < 0.05
    assert abs(br_ball["l_nmh_hours"] - 952.78) < 0.05

    br_roll = ShaftFatigueAndISO281Verifier.iso281_bearing_life(c_n=50000.0, p_n=5000.0, n_rpm=1000.0, bearing_type="roller")
    assert abs(br_roll["l10_mrev"] - 2154.43) < 0.05 and abs(br_roll["l10h_hours"] - 35907.24) < 0.1

    # Sabotage 1: Roller bearing evaluated with ball p=3 (16666.67 vs 35907.24 h)
    sab_mech = ShaftFatigueAndISO281Verifier.audit_mechanical_design(
        reported={"l10h_hours": 16666.67},
        bearing_inputs=dict(c_n=50000.0, p_n=5000.0, n_rpm=1000.0, bearing_type="roller"),
    )
    assert sab_mech["passed"] is False and "roller p=10/3" in sab_mech["findings"][0]["message"]
    out["shaft_and_iso281"] = {
        "passed": True, "shigley_d_mm": round(d_good, 3), "roller_l10h": round(br_roll["l10h_hours"], 2),
        "roller_p3_trap_caught": True,
    }

    # --- Test 2: FlowConservationGraphVerifier (Hardy Cross 2-loop + First Law) ---
    nodes = ["1", "2", "3", "4"]
    src = {"1": 10.0, "2": 0.0, "3": 0.0, "4": -10.0}
    loops = [[("e1", +1), ("e3", +1), ("e2", -1)], [("e4", +1), ("e5", -1), ("e3", -1)]]
    edges_exact = [
        {"id": "e1", "u": "1", "v": "2", "r": 1.0, "q": 20.0 / 3.0},
        {"id": "e2", "u": "1", "v": "3", "r": 5.0, "q": 10.0 / 3.0},
        {"id": "e3", "u": "2", "v": "3", "r": 1.0, "q": 10.0 / 3.0},
        {"id": "e4", "u": "2", "v": "4", "r": 5.0, "q": 10.0 / 3.0},
        {"id": "e5", "u": "3", "v": "4", "r": 1.0, "q": 20.0 / 3.0},
    ]
    hc_ok = FlowConservationGraphVerifier.verify_hydraulic_network(nodes=nodes, external_sources=src, edges=edges_exact, loops=loops)
    assert hc_ok["passed"] is True

    # Sabotage 2: Initial Q0 passes KCL identically but fails KVL by +-100
    edges_q0 = [
        {"id": "e1", "u": "1", "v": "2", "r": 1.0, "q": 5.0},
        {"id": "e2", "u": "1", "v": "3", "r": 5.0, "q": 5.0},
        {"id": "e3", "u": "2", "v": "3", "r": 1.0, "q": 0.0},
        {"id": "e4", "u": "2", "v": "4", "r": 5.0, "q": 5.0},
        {"id": "e5", "u": "3", "v": "4", "r": 1.0, "q": 5.0},
    ]
    hc_bad = FlowConservationGraphVerifier.verify_hydraulic_network(nodes=nodes, external_sources=src, edges=edges_q0, loops=loops)
    assert hc_bad["passed"] is False and any(f["code"] == "FLOW_KVL_LOOP_IMBALANCE" for f in hc_bad["findings"])

    # LibreTexts Ex. 5 HVAC Mixing Chamber (0.5 kg/s @ -10C + 3.0 kg/s @ 22C -> 3.5 kg/s @ 17.4286C)
    cp = 1.005
    cv_ok = FlowConservationGraphVerifier.verify_control_volume_energy(
        inlets=[(0.5, cp * (-10.0)), (3.0, cp * 22.0)],
        outlets=[(3.5, cp * (122.0 / 7.0))],
    )
    assert cv_ok["passed"] is True

    # Sabotage 3: Compressor work sign reversed (+50 kW passed as w_out instead of -50 kW)
    cv_flip = FlowConservationGraphVerifier.verify_control_volume_energy(
        inlets=[(1.0, 300.0)], outlets=[(1.0, 350.0)], q_in_kw=0.0, w_out_kw=+50.0,
    )
    assert cv_flip["passed"] is False and cv_flip["findings"][0]["code"] == "CV_WORK_SIGN_REVERSAL_TRAP"
    out["flow_conservation"] = {
        "passed": True, "hardy_cross_kvl_trap_caught": True, "work_sign_trap_caught": True,
    }

    # --- Test 3: UCBRepairStrategyRouter ---
    router = UCBRepairStrategyRouter(
        operator_prior_costs={"unit_renormalize": 0.005, "dag_local_patch": 0.010, "moa_resample": 0.050},
        total_budget_usd=0.075,
        max_stagnation_steps=2,
    )
    d1 = router.select()
    assert d1.operator == "unit_renormalize" and d1.reason == "cold_start_round_robin"
    router.update("unit_renormalize", verifier_gain=0.10, cost_usd=0.005)
    d2 = router.select()
    assert d2.operator == "dag_local_patch"
    router.update("dag_local_patch", verifier_gain=0.08, cost_usd=0.010)
    d3 = router.select()
    assert d3.operator == "moa_resample"
    router.update("moa_resample", verifier_gain=0.15, cost_usd=0.050)  # remaining = 0.010 -> moa_resample unaffordable!
    d4 = router.select()
    assert d4.operator in ("unit_renormalize", "dag_local_patch") and d4.operator != "moa_resample"
    # Trigger stagnation early stop
    router.update(d4.operator, verifier_gain=0.0, cost_usd=0.005)
    d5 = router.select()
    router.update(d5.operator, verifier_gain=0.0, cost_usd=0.005)
    d6 = router.select()
    assert d6.operator is None and "early_stop" in d6.reason
    out["ucb_router"] = {
        "passed": True, "budget_gate_blocked_moa": True, "early_stop_reason": d6.reason,
    }
    out["all_passed"] = True
    return out


if __name__ == "__main__":
    import json
    print(json.dumps(run_wave51_selftest(), indent=2))
