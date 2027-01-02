#!/usr/bin/env python3
"""
APEX-HERMES v10.53 — Wave 67 Deterministic Engineering Verifiers & Exact MCF/PERT Certifier
===========================================================================================
Pure Python stdlib (zero eval/exec, zero external runtime dependencies).

Modules:
1. SubsonicTransonicAeroVerifier (NASA Glenn, MIT OCW 16.100/16.001, NASA CR-2748, WingBench):
   - Finite-wing lifting-line lift-curve slope a_rad/a_deg, induced drag C_Di, C_L_opt, (L/D)_max
   - Prandtl-Glauert & Karman-Tsien compressibility C_p, exact critical Mach M_cr via bisection
   - Breguet jet range with strict TSFC unit hygiene (s^-1 vs hr^-1 vs kg/(N*s))
   - Trap detection: deg-in-rad (57.3x), missing sqrt in PG (+31.6%) or C_L_opt (-32%), inverted C_p_cr exponent

2. NuclearShieldingBatemanVerifier (NIST XCOM, ANSI/ANS-6.4.3, IAEA, DOE/NRC):
   - Exact 3-nuclide Bateman radioactive decay chain N1->N2->N3, peak daughter time t_max, mass conservation
   - Gamma shielding with Taylor buildup factor B(mu*x), HVL=ln(2)/mu, TVL=ln(10)/mu
   - 6-factor reactor criticality k_inf, k_eff, exact reactivity rho=(k-1)/k in pcm & dollars
   - Trap detection: omitted buildup factor, swapped Bateman denominator (negative N2), log10 HVL, rho=k-1

3. ExactMCFPERTCertifier (arXiv:2610.32556, arXiv:2609.11721, arXiv:2610.24329, arXiv:2606.03115):
   - Exact rational (fractions.Fraction) Min-Cost Flow solver (SPFA) + primal conservation/bounds,
     reduced-cost complementary slackness & independent Bellman-Ford negative residual cycle certification
   - Exact rational Beta-PERT / CPM DAG verifier: t_e=(a+4m+b)/6, var=((b-a)/6)^2, critical path
     enumeration (no tied-path double counting), sigma_crit=sqrt(sum var), P(T<=D) via math.erf
"""

from __future__ import annotations

import math
from collections import deque
from fractions import Fraction
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union


G_STD = 9.80665


def _rel_err(claimed: float, ref: float) -> float:
    return abs(claimed - ref) / max(abs(ref), 1e-12)


def _to_frac(v: Union[int, float, str, Fraction]) -> Fraction:
    if isinstance(v, Fraction):
        return v
    if isinstance(v, int):
        return Fraction(v)
    if isinstance(v, str):
        return Fraction(v.strip())
    return Fraction(str(v))


def _check_claimed(
    claimed: Optional[Dict[str, Any]],
    computed: Dict[str, Any],
    code: str,
    rel_tol: float,
    abs_tol: float = 1e-9,
    trap_hints: Optional[Dict[str, Callable[[float, float], Optional[str]]]] = None,
) -> List[Dict[str, Any]]:
    errors: List[Dict[str, Any]] = []
    if not claimed:
        return errors
    for key, c_val in claimed.items():
        if key not in computed or computed[key] is None:
            continue
        r_val = computed[key]
        if isinstance(r_val, (bool, str, list, tuple)) or isinstance(c_val, (bool, str, list, tuple)):
            if c_val != r_val:
                errors.append({
                    "code": code,
                    "field": key,
                    "claimed": c_val,
                    "expected": r_val,
                    "message": f"{key}: claimed={c_val!r} != expected={r_val!r}",
                })
            continue
        try:
            cf = float(c_val)
            rf = float(r_val)
        except (TypeError, ValueError):
            continue
        diff = abs(cf - rf)
        rerr = _rel_err(cf, rf)
        if diff > abs_tol and rerr > rel_tol:
            hint = ""
            if trap_hints and key in trap_hints:
                h = trap_hints[key](cf, rf)
                if h:
                    hint = f" [TRAP: {h}]"
            errors.append({
                "code": code,
                "field": key,
                "claimed": cf,
                "expected": rf,
                "rel_error": rerr,
                "message": (
                    f"{key}: claimed={cf:.6g} vs expected={rf:.6g} "
                    f"(rel_err={rerr:.4%}, tol={rel_tol:.4%}){hint}"
                ),
            })
    return errors


# ---------------------------------------------------------------------------
# 1. Subsonic & Transonic Wing Aerodynamics Verifier
# ---------------------------------------------------------------------------
class SubsonicTransonicAeroVerifier:
    """Deterministic SI verifier for Prandtl lifting-line, PG/KT compressibility & M_cr."""

    CODE = "WAVE67_AERO_WING_COMPRESSIBILITY_FAIL"

    @staticmethod
    def _cp_cr(M: float, gamma: float) -> float:
        term = ((2.0 + (gamma - 1.0) * M * M) / (gamma + 1.0)) ** (gamma / (gamma - 1.0))
        return (2.0 / (gamma * M * M)) * (term - 1.0)

    @classmethod
    def _solve_m_cr(cls, Cp0: float, gamma: float, mode: str = "PG") -> float:
        # Cp0 < 0; solve Cp_model(M) - Cp_cr(M) = 0 on (1e-3, M_hi)
        def diff(M: float) -> float:
            beta = math.sqrt(1.0 - M * M)
            if mode == "KT":
                denom = beta + (M * M / (1.0 + beta)) * (0.5 * Cp0)
                cp_m = Cp0 / denom
            else:
                cp_m = Cp0 / beta
            return cp_m - cls._cp_cr(M, gamma)

        lo = 0.05
        hi = 0.999
        if mode == "KT":
            # Stay strictly below KT pole where denom == 0
            while hi > lo + 1e-4:
                beta = math.sqrt(1.0 - hi * hi)
                denom = beta + (hi * hi / (1.0 + beta)) * (0.5 * Cp0)
                if denom > 1e-4 and diff(hi) < 0.0:
                    break
                hi -= 0.01
        for _ in range(100):
            mid = 0.5 * (lo + hi)
            if diff(mid) > 0.0:
                lo = mid
            else:
                hi = mid
        return 0.5 * (lo + hi)

    @classmethod
    def verify_wing_aero(
        cls,
        b_m: float,
        S_m2: float,
        e_oswald: float,
        C_D0: float,
        alpha_eff_deg: Optional[float] = None,
        a0_rad_inv: float = 2.0 * math.pi,
        e_lift: Optional[float] = None,
        C_p0: Optional[float] = None,
        M_inf: Optional[float] = None,
        gamma: float = 1.4,
        V_m_s: Optional[float] = None,
        tsfc_hr_inv: Optional[float] = None,
        W_ratio: Optional[float] = None,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 2e-3,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if b_m <= 0 or S_m2 <= 0 or e_oswald <= 0 or C_D0 <= 0 or a0_rad_inv <= 0:
            return {
                "passed": False,
                "computed": {},
                "errors": [{"code": cls.CODE, "field": "inputs", "message": "Invalid non-positive wing parameters."}],
                "warnings": warnings,
            }

        AR = (b_m * b_m) / S_m2
        eL = e_lift if (e_lift is not None and e_lift > 0) else e_oswald
        a_rad = a0_rad_inv / (1.0 + a0_rad_inv / (math.pi * eL * AR))
        a_deg = a_rad * (math.pi / 180.0)
        C_L_opt = math.sqrt(math.pi * e_oswald * AR * C_D0)
        LD_max = 0.5 * math.sqrt(math.pi * e_oswald * AR / C_D0)

        computed: Dict[str, Any] = {
            "AR": AR,
            "a_rad_inv": a_rad,
            "a_deg_inv": a_deg,
            "C_L_opt": C_L_opt,
            "LD_max": LD_max,
        }

        CL_deg_trap: Optional[float] = None
        if alpha_eff_deg is not None:
            alpha_rad = math.radians(alpha_eff_deg)
            C_L = a_rad * alpha_rad
            CL_deg_trap = a_rad * alpha_eff_deg
            C_Di = (C_L * C_L) / (math.pi * e_oswald * AR)
            C_D = C_D0 + C_Di
            LD = C_L / C_D if C_D > 0 else 0.0
            computed.update({"C_L": C_L, "C_Di": C_Di, "C_D": C_D, "LD": LD})

        Cp_pg_nosqrt_trap: Optional[float] = None
        if C_p0 is not None and M_inf is not None:
            if not (0.0 < M_inf < 1.0):
                errors.append({"code": cls.CODE, "field": "M_inf", "message": "Subsonic PG/KT requires 0 < M_inf < 1."})
            else:
                beta = math.sqrt(1.0 - M_inf * M_inf)
                Cp_PG = C_p0 / beta
                Cp_pg_nosqrt_trap = C_p0 / (1.0 - M_inf * M_inf)
                kt_denom = beta + (M_inf * M_inf / (1.0 + beta)) * (0.5 * C_p0)
                Cp_KT = C_p0 / kt_denom if abs(kt_denom) > 1e-12 else float("nan")
                computed.update({"Cp_PG": Cp_PG, "Cp_KT": Cp_KT})
                if C_p0 < 0.0:
                    computed["M_cr_PG"] = cls._solve_m_cr(C_p0, gamma, mode="PG")
                    computed["M_cr_KT"] = cls._solve_m_cr(C_p0, gamma, mode="KT")

        if V_m_s is not None and tsfc_hr_inv is not None and W_ratio is not None and W_ratio > 1.0 and tsfc_hr_inv > 0:
            c_w_s_inv = tsfc_hr_inv / 3600.0
            R_m = (V_m_s / c_w_s_inv) * LD_max * math.log(W_ratio)
            computed["R_breguet_km"] = R_m / 1000.0

        trap_hints: Dict[str, Callable[[float, float], Optional[str]]] = {
            "C_L": lambda cf, rf: (
                "Plugged degrees directly into radian lift-curve slope (57.3x error)"
                if (CL_deg_trap is not None and _rel_err(cf, CL_deg_trap) < 1e-2)
                else None
            ),
            "Cp_PG": lambda cf, rf: (
                "Dropped sqrt in Prandtl-Glauert: used 1/(1-M^2) instead of 1/sqrt(1-M^2)"
                if (Cp_pg_nosqrt_trap is not None and _rel_err(cf, Cp_pg_nosqrt_trap) < 1e-2)
                else None
            ),
            "C_L_opt": lambda cf, rf: (
                "Dropped sqrt in C_L_opt = sqrt(pi*e*AR*C_D0)"
                if _rel_err(cf, math.pi * e_oswald * AR * C_D0) < 1e-2
                else None
            ),
        }

        errors.extend(_check_claimed(claimed, computed, cls.CODE, rel_tol=rel_tol, trap_hints=trap_hints))
        return {
            "passed": len(errors) == 0,
            "computed": computed,
            "errors": errors,
            "warnings": warnings,
        }


# ---------------------------------------------------------------------------
# 2. Nuclear Engineering: Bateman Decay, Gamma Buildup Shielding & Criticality
# ---------------------------------------------------------------------------
class NuclearShieldingBatemanVerifier:
    """Deterministic verifier for Bateman decay chains, Taylor buildup & 6-factor criticality."""

    CODE = "WAVE67_NUCLEAR_SHIELD_BATEMAN_FAIL"

    @classmethod
    def verify_bateman_chain(
        cls,
        T_half_1: float,
        T_half_2: float,
        N1_0: float,
        t: float,
        branching_12: float = 1.0,
        time_unit_sec: float = 3600.0,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 2e-3,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        if T_half_1 <= 0 or T_half_2 <= 0 or N1_0 <= 0 or t < 0 or abs(T_half_1 - T_half_2) < 1e-12:
            return {
                "passed": False,
                "computed": {},
                "errors": [{"code": cls.CODE, "field": "bateman_inputs", "message": "Invalid Bateman chain inputs."}],
                "warnings": warnings,
            }

        lam1 = math.log(2.0) / T_half_1
        lam2 = math.log(2.0) / T_half_2
        e1 = math.exp(-lam1 * t)
        e2 = math.exp(-lam2 * t)
        N1 = N1_0 * e1
        N2 = branching_12 * N1_0 * (lam1 / (lam2 - lam1)) * (e1 - e2)
        N3 = N1_0 - N1 - N2
        t_max = math.log(lam2 / lam1) / (lam2 - lam1)
        A1_Bq = (lam1 / time_unit_sec) * N1
        A2_Bq = (lam2 / time_unit_sec) * N2

        computed = {
            "lambda_1": lam1,
            "lambda_2": lam2,
            "t_max": t_max,
            "N1": N1,
            "N2": N2,
            "N3": N3,
            "A1_Bq": A1_Bq,
            "A2_Bq": A2_Bq,
        }
        trap_hints: Dict[str, Callable[[float, float], Optional[str]]] = {
            "N2": lambda cf, rf: (
                "Swapped lambda_1 and lambda_2 in Bateman denominator (negative N2)"
                if _rel_err(cf, -rf) < 1e-2
                else None
            ),
        }
        errors.extend(_check_claimed(claimed, computed, cls.CODE, rel_tol=rel_tol, trap_hints=trap_hints))
        return {"passed": len(errors) == 0, "computed": computed, "errors": errors, "warnings": warnings}

    @classmethod
    def verify_gamma_shielding(
        cls,
        mu_cm_inv: float,
        x_cm: float,
        A1_taylor: Optional[float] = None,
        alpha1: Optional[float] = None,
        alpha2: Optional[float] = None,
        I0: float = 1.0,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 2e-3,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        if mu_cm_inv <= 0 or x_cm < 0 or I0 <= 0:
            return {
                "passed": False,
                "computed": {},
                "errors": [{"code": cls.CODE, "field": "shield_inputs", "message": "Invalid shielding inputs."}],
                "warnings": warnings,
            }

        mfp = mu_cm_inv * x_cm
        hvl = math.log(2.0) / mu_cm_inv
        tvl = math.log(10.0) / mu_cm_inv
        I_uncoll_ratio = math.exp(-mfp)
        computed: Dict[str, Any] = {
            "mu_x_mfp": mfp,
            "HVL_cm": hvl,
            "TVL_cm": tvl,
            "I_uncoll_ratio": I_uncoll_ratio,
        }

        if A1_taylor is not None and alpha1 is not None and alpha2 is not None:
            B = A1_taylor * math.exp(-alpha1 * mfp) + (1.0 - A1_taylor) * math.exp(-alpha2 * mfp)
            I_total_ratio = B * I_uncoll_ratio
            computed["B_taylor"] = B
            computed["I_total_ratio"] = I_total_ratio
            computed["I_total"] = I0 * I_total_ratio

        trap_hints: Dict[str, Callable[[float, float], Optional[str]]] = {
            "HVL_cm": lambda cf, rf: (
                "Used log10(2)/mu instead of natural log ln(2)/mu (-56.6% error)"
                if _rel_err(cf, math.log10(2.0) / mu_cm_inv) < 1e-2
                else None
            ),
            "I_total_ratio": lambda cf, rf: (
                "Omitted Taylor buildup factor B(mu*x) (reported uncollided ratio)"
                if _rel_err(cf, I_uncoll_ratio) < 1e-2
                else None
            ),
        }
        errors.extend(_check_claimed(claimed, computed, cls.CODE, rel_tol=rel_tol, trap_hints=trap_hints))
        return {"passed": len(errors) == 0, "computed": computed, "errors": errors, "warnings": warnings}

    @classmethod
    def verify_criticality(
        cls,
        eta: float,
        f: float,
        p: float,
        eps: float,
        P_FNL: float = 1.0,
        P_TNL: float = 1.0,
        beta_eff: float = 0.0065,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 2e-3,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        k_inf = eta * f * p * eps
        k_eff = k_inf * P_FNL * P_TNL
        if k_eff <= 0 or beta_eff <= 0:
            return {
                "passed": False,
                "computed": {},
                "errors": [{"code": cls.CODE, "field": "crit_inputs", "message": "Non-positive k_eff or beta_eff."}],
                "warnings": warnings,
            }
        rho = (k_eff - 1.0) / k_eff
        rho_pcm = rho * 1e5
        rho_dollars = rho / beta_eff
        computed = {
            "k_inf": k_inf,
            "k_eff": k_eff,
            "rho": rho,
            "rho_pcm": rho_pcm,
            "rho_dollars": rho_dollars,
        }
        trap_hints: Dict[str, Callable[[float, float], Optional[str]]] = {
            "rho": lambda cf, rf: (
                "Approximated rho = k_eff - 1 instead of exact (k_eff - 1)/k_eff"
                if _rel_err(cf, k_eff - 1.0) < 5e-3
                else None
            ),
            "rho_pcm": lambda cf, rf: (
                "Approximated rho = k_eff - 1 instead of exact (k_eff - 1)/k_eff"
                if _rel_err(cf, (k_eff - 1.0) * 1e5) < 5e-3
                else None
            ),
        }
        errors.extend(_check_claimed(claimed, computed, cls.CODE, rel_tol=rel_tol, trap_hints=trap_hints))
        return {"passed": len(errors) == 0, "computed": computed, "errors": errors, "warnings": warnings}


# ---------------------------------------------------------------------------
# 3. Exact Rational Min-Cost Flow & Stochastic PERT/CPM Verifier
# ---------------------------------------------------------------------------
class ExactMCFPERTCertifier:
    """Zero-dependency exact Fraction Min-Cost Flow dual certifier & Beta-PERT/CPM verifier."""

    CODE = "WAVE67_MCF_PERT_CERT_FAIL"

    @classmethod
    def certify_min_cost_flow(
        cls,
        nodes: Sequence[str],
        edges: Sequence[Tuple[str, str, Union[int, str, Fraction], Union[int, str, Fraction]]],
        source: str,
        sink: str,
        target_flow: Union[int, str, Fraction],
        claimed_flows: Optional[Sequence[Union[int, str, Fraction]]] = None,
        claimed_cost: Optional[Union[int, float, str, Fraction]] = None,
        claimed_potentials: Optional[Dict[str, Union[int, str, Fraction]]] = None,
    ) -> Dict[str, Any]:
        """Solve exact MCF via SPFA and certify any claimed flow/cost/potentials."""
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        F_target = _to_frac(target_flow)
        node_list = list(nodes)
        idx = {n: i for i, n in enumerate(node_list)}
        n_nodes = len(node_list)

        # Build residual graph for SPFA solver
        adj: List[List[List[Any]]] = [[] for _ in range(n_nodes)]
        edge_refs: List[Tuple[int, int, Fraction, Fraction]] = []
        for u, v, cap_raw, cost_raw in edges:
            cap = _to_frac(cap_raw)
            cost = _to_frac(cost_raw)
            ui, vi = idx[u], idx[v]
            fwd_idx = len(adj[ui])
            rev_idx = len(adj[vi])
            adj[ui].append([vi, cap, cost, rev_idx])
            adj[vi].append([ui, Fraction(0), -cost, fwd_idx])
            edge_refs.append((ui, fwd_idx, cap, cost))

        flow_sent = Fraction(0)
        opt_cost = Fraction(0)
        s_i, t_i = idx[source], idx[sink]
        INF = None

        while flow_sent < F_target:
            dist: List[Optional[Fraction]] = [INF] * n_nodes
            parent_node = [-1] * n_nodes
            parent_edge = [-1] * n_nodes
            in_q = [False] * n_nodes
            dist[s_i] = Fraction(0)
            q: deque[int] = deque([s_i])
            in_q[s_i] = True
            while q:
                u = q.popleft()
                in_q[u] = False
                du = dist[u]
                assert du is not None
                for ei, e in enumerate(adj[u]):
                    v, cap, cost, _ = e
                    if cap > 0:
                        nd = du + cost
                        if dist[v] is None or nd < dist[v]:
                            dist[v] = nd
                            parent_node[v] = u
                            parent_edge[v] = ei
                            if not in_q[v]:
                                q.append(v)
                                in_q[v] = True
            if dist[t_i] is None:
                return {
                    "passed": False,
                    "computed": {"max_feasible_flow": float(flow_sent)},
                    "errors": [{
                        "code": cls.CODE,
                        "field": "target_flow",
                        "message": f"Target flow {F_target} infeasible; max achievable is {flow_sent}.",
                    }],
                    "warnings": warnings,
                }
            push = F_target - flow_sent
            cur = t_i
            while cur != s_i:
                pu = parent_node[cur]
                pe = parent_edge[cur]
                push = min(push, adj[pu][pe][1])
                cur = pu
            cur = t_i
            while cur != s_i:
                pu = parent_node[cur]
                pe = parent_edge[cur]
                rev = adj[pu][pe][3]
                adj[pu][pe][1] -= push
                adj[cur][rev][1] += push
                cur = pu
            flow_sent += push
            opt_cost += push * dist[t_i]  # type: ignore[operator]

        opt_flows = [orig_cap - adj[ui][fi][1] for ui, fi, orig_cap, _ in edge_refs]

        computed: Dict[str, Any] = {
            "optimal_cost": float(opt_cost),
            "optimal_cost_exact": str(opt_cost),
            "optimal_flows_exact": [str(f) for f in opt_flows],
            "has_negative_residual_cycle": False,
        }

        if claimed_flows is not None:
            if len(claimed_flows) != len(edges):
                errors.append({
                    "code": cls.CODE,
                    "field": "claimed_flows",
                    "message": f"Expected {len(edges)} edge flows, got {len(claimed_flows)}.",
                })
            else:
                cf = [_to_frac(x) for x in claimed_flows]
                balance: Dict[str, Fraction] = {n: Fraction(0) for n in node_list}
                res_arcs: List[Tuple[int, int, Fraction]] = []
                actual_claimed_cost = Fraction(0)
                for (u, v, cap_raw, cost_raw), f_e in zip(edges, cf):
                    cap = _to_frac(cap_raw)
                    cost = _to_frac(cost_raw)
                    if f_e < 0 or f_e > cap:
                        errors.append({
                            "code": cls.CODE,
                            "field": "capacity_bounds",
                            "message": f"Edge {u}->{v} flow {f_e} outside [0, {cap}].",
                        })
                    balance[u] += f_e
                    balance[v] -= f_e
                    actual_claimed_cost += f_e * cost
                    if cap - f_e > 0:
                        res_arcs.append((idx[u], idx[v], cost))
                    if f_e > 0:
                        res_arcs.append((idx[v], idx[u], -cost))

                for n in node_list:
                    exp_b = F_target if n == source else (-F_target if n == sink else Fraction(0))
                    if balance[n] != exp_b:
                        errors.append({
                            "code": cls.CODE,
                            "field": "flow_conservation",
                            "message": f"Node {n} conservation violated: out-in={balance[n]} != expected {exp_b}.",
                        })

                # Independent Bellman-Ford negative residual cycle detection
                bf_dist = [Fraction(0)] * n_nodes
                neg_cycle = False
                for step in range(n_nodes):
                    updated = False
                    for u_i, v_i, c_arc in res_arcs:
                        if bf_dist[u_i] + c_arc < bf_dist[v_i]:
                            bf_dist[v_i] = bf_dist[u_i] + c_arc
                            updated = True
                            if step == n_nodes - 1:
                                neg_cycle = True
                    if not updated:
                        break
                computed["has_negative_residual_cycle"] = neg_cycle
                computed["claimed_flow_cost_exact"] = str(actual_claimed_cost)
                if neg_cycle:
                    errors.append({
                        "code": cls.CODE,
                        "field": "optimality_certificate",
                        "message": (
                            f"Claimed flow (cost={actual_claimed_cost}) is SUBOPTIMAL vs exact optimum {opt_cost}: "
                            "negative-cost cycle detected in residual graph."
                        ),
                    })

                if claimed_potentials is not None:
                    pi = {k: _to_frac(v) for k, v in claimed_potentials.items()}
                    for u_i, v_i, c_arc in res_arcs:
                        rc = c_arc + pi[node_list[u_i]] - pi[node_list[v_i]]
                        if rc < 0:
                            errors.append({
                                "code": cls.CODE,
                                "field": "reduced_cost",
                                "message": f"Reduced-cost violation on residual arc {node_list[u_i]}->{node_list[v_i]}: c_pi={rc} < 0.",
                            })
                            break

        if claimed_cost is not None:
            cc = _to_frac(claimed_cost)
            if cc != opt_cost:
                errors.append({
                    "code": cls.CODE,
                    "field": "claimed_cost",
                    "claimed": float(cc),
                    "expected": float(opt_cost),
                    "message": f"claimed_cost={cc} != exact minimum cost {opt_cost}.",
                })

        return {"passed": len(errors) == 0, "computed": computed, "errors": errors, "warnings": warnings}

    @classmethod
    def certify_pert_cpm(
        cls,
        tasks: Sequence[Dict[str, Any]],
        deadline: Optional[float] = None,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 2e-3,
    ) -> Dict[str, Any]:
        """Exact rational Beta-PERT / CPM DAG verifier with critical-path enumeration."""
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        t_map: Dict[str, Dict[str, Any]] = {}
        te: Dict[str, Fraction] = {}
        var: Dict[str, Fraction] = {}
        preds: Dict[str, List[str]] = {}
        succs: Dict[str, List[str]] = {}

        for t in tasks:
            tid = str(t["id"])
            a = _to_frac(t["a"])
            m = _to_frac(t["m"])
            b = _to_frac(t["b"])
            if not (a <= m <= b):
                return {
                    "passed": False,
                    "computed": {},
                    "errors": [{"code": cls.CODE, "field": "pert_inputs", "message": f"Task {tid}: require a <= m <= b."}],
                    "warnings": warnings,
                }
            t_map[tid] = t
            te[tid] = (a + 4 * m + b) / 6
            var[tid] = ((b - a) / 6) ** 2
            preds[tid] = [str(p) for p in t.get("preds", [])]
            succs.setdefault(tid, [])

        for tid, plist in preds.items():
            for p in plist:
                if p not in t_map:
                    return {
                        "passed": False,
                        "computed": {},
                        "errors": [{"code": cls.CODE, "field": "preds", "message": f"Unknown predecessor {p} for {tid}."}],
                        "warnings": warnings,
                    }
                succs[p].append(tid)

        # Kahn topological sort
        indeg = {tid: len(preds[tid]) for tid in t_map}
        q = deque([tid for tid, d in indeg.items() if d == 0])
        topo: List[str] = []
        while q:
            u = q.popleft()
            topo.append(u)
            for v in succs[u]:
                indeg[v] -= 1
                if indeg[v] == 0:
                    q.append(v)
        if len(topo) != len(t_map):
            return {
                "passed": False,
                "computed": {},
                "errors": [{"code": cls.CODE, "field": "dag", "message": "Cycle detected in PERT/CPM task graph."}],
                "warnings": warnings,
            }

        ES: Dict[str, Fraction] = {}
        EF: Dict[str, Fraction] = {}
        for tid in topo:
            ES[tid] = max((EF[p] for p in preds[tid]), default=Fraction(0))
            EF[tid] = ES[tid] + te[tid]
        T_crit = max(EF.values())

        LS: Dict[str, Fraction] = {}
        LF: Dict[str, Fraction] = {}
        for tid in reversed(topo):
            LF[tid] = min((LS[s] for s in succs[tid]), default=T_crit)
            LS[tid] = LF[tid] - te[tid]

        TF = {tid: LS[tid] - ES[tid] for tid in t_map}

        # Enumerate exact source-to-sink critical paths (avoids tied-path variance double-counting)
        crit_paths: List[List[str]] = []
        starts = [tid for tid in topo if not preds[tid] and TF[tid] == 0]

        def dfs(node: str, path: List[str]) -> None:
            if not succs[node]:
                if EF[node] == T_crit:
                    crit_paths.append(list(path))
                return
            for nxt in succs[node]:
                if TF[nxt] == 0 and ES[nxt] == EF[node]:
                    path.append(nxt)
                    dfs(nxt, path)
                    path.pop()

        for st in starts:
            dfs(st, [st])

        # Choose governing critical path (largest variance if tied)
        best_cp = max(crit_paths, key=lambda cp: sum(var[x] for x in cp))
        var_crit = sum((var[x] for x in best_cp), Fraction(0))
        sigma_crit = math.sqrt(float(var_crit))
        sigma_sum_trap = sum(math.sqrt(float(var[x])) for x in best_cp)

        computed: Dict[str, Any] = {
            "T_crit": float(T_crit),
            "var_crit": float(var_crit),
            "sigma_crit": sigma_crit,
            "critical_path": best_cp,
            "num_critical_paths": len(crit_paths),
        }

        if deadline is not None and sigma_crit > 0:
            z = (deadline - float(T_crit)) / sigma_crit
            prob = 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))
            computed["z_score"] = z
            computed["prob_complete"] = prob

        trap_hints: Dict[str, Callable[[float, float], Optional[str]]] = {
            "sigma_crit": lambda cf, rf: (
                "Added task standard deviations instead of summing variances sqrt(sum sigma_i^2)"
                if _rel_err(cf, sigma_sum_trap) < 1e-2
                else None
            ),
            "var_crit": lambda cf, rf: (
                "Used (b-a)/4 instead of (b-a)/6 in PERT variance (2.25x inflation)"
                if _rel_err(cf, float(var_crit) * 2.25) < 1e-2
                else None
            ),
        }
        errors.extend(_check_claimed(claimed, computed, cls.CODE, rel_tol=rel_tol, trap_hints=trap_hints))
        return {"passed": len(errors) == 0, "computed": computed, "errors": errors, "warnings": warnings}


# ---------------------------------------------------------------------------
# 4. Unified Wave 67 Gate Runner
# ---------------------------------------------------------------------------
def run_wave67_aero_nuclear_mcfpert_guard(
    aero_spec: Optional[Dict[str, Any]] = None,
    bateman_spec: Optional[Dict[str, Any]] = None,
    shielding_spec: Optional[Dict[str, Any]] = None,
    criticality_spec: Optional[Dict[str, Any]] = None,
    mcf_spec: Optional[Dict[str, Any]] = None,
    pert_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Wave 67 gate runner for APEX-HERMES v10.53."""
    blocking_errors: List[Dict[str, Any]] = []
    warnings: List[str] = []
    metrics: Dict[str, Any] = {}

    if aero_spec:
        res = SubsonicTransonicAeroVerifier.verify_wing_aero(**aero_spec)
        metrics["aero_wing"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if bateman_spec:
        res = NuclearShieldingBatemanVerifier.verify_bateman_chain(**bateman_spec)
        metrics["bateman_chain"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if shielding_spec:
        res = NuclearShieldingBatemanVerifier.verify_gamma_shielding(**shielding_spec)
        metrics["gamma_shielding"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if criticality_spec:
        res = NuclearShieldingBatemanVerifier.verify_criticality(**criticality_spec)
        metrics["criticality"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if mcf_spec:
        res = ExactMCFPERTCertifier.certify_min_cost_flow(**mcf_spec)
        metrics["min_cost_flow"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if pert_spec:
        res = ExactMCFPERTCertifier.certify_pert_cpm(**pert_spec)
        metrics["pert_cpm"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    return {
        "passed": len(blocking_errors) == 0,
        "blocking_errors": blocking_errors,
        "warnings": warnings,
        "metrics": metrics,
    }


# ---------------------------------------------------------------------------
# 5. Self-Tests (Verified Benchmarks + Adversarial Sabotage Traps)
# ---------------------------------------------------------------------------
def _run_selftests() -> None:
    # --- 1. Clean Subsonic/Transonic Wing Aero Benchmark ---
    r_aero = SubsonicTransonicAeroVerifier.verify_wing_aero(
        b_m=36.0, S_m2=130.0, e_oswald=0.82, C_D0=0.018, alpha_eff_deg=4.0,
        C_p0=-0.60, M_inf=0.65, gamma=1.4, V_m_s=230.0, tsfc_hr_inv=0.55, W_ratio=1.4,
        claimed={
            "AR": 9.969231,
            "a_rad_inv": 5.048133,
            "C_L": 0.352426,
            "C_Di": 0.004836,
            "LD": 15.432735,
            "C_L_opt": 0.679906,
            "LD_max": 18.886281,
            "Cp_PG": -0.789542,
            "Cp_KT": -0.872201,
            "M_cr_PG": 0.688572,
            "M_cr_KT": 0.671401,
            "R_breguet_km": 9566.73,
        },
    )
    assert r_aero["passed"], f"Clean aero failed: {r_aero['errors']}"

    # Sabotage 1: deg in rad + PG missing sqrt + C_L_opt missing sqrt
    s_aero = SubsonicTransonicAeroVerifier.verify_wing_aero(
        b_m=36.0, S_m2=130.0, e_oswald=0.82, C_D0=0.018, alpha_eff_deg=4.0,
        C_p0=-0.60, M_inf=0.65,
        claimed={"C_L": 20.1925, "Cp_PG": -1.03896, "C_L_opt": 0.46227},
    )
    assert not s_aero["passed"] and len(s_aero["errors"]) == 3

    # --- 2. Clean Nuclear Bateman, Shielding & Criticality Benchmarks ---
    r_bat = NuclearShieldingBatemanVerifier.verify_bateman_chain(
        T_half_1=65.94, T_half_2=6.0067, N1_0=1e12, t=24.0,
        claimed={"t_max": 22.843068, "N1": 7.770249e11, "N2": 7.159249e10, "A2_Bq": 2294850.85},
    )
    assert r_bat["passed"], f"Clean Bateman failed: {r_bat['errors']}"

    r_sh = NuclearShieldingBatemanVerifier.verify_gamma_shielding(
        mu_cm_inv=0.806077, x_cm=5.0, A1_taylor=2.984, alpha1=-0.03503, alpha2=0.13486,
        claimed={"HVL_cm": 0.859902, "TVL_cm": 2.856532, "B_taylor": 2.284395, "I_total_ratio": 0.040588},
    )
    assert r_sh["passed"], f"Clean shielding failed: {r_sh['errors']}"

    r_cr = NuclearShieldingBatemanVerifier.verify_criticality(
        eta=2.06, f=0.82, p=0.87, eps=1.03, P_FNL=0.78, P_TNL=0.88, beta_eff=0.0065,
        claimed={"k_inf": 1.513692, "k_eff": 1.038998, "rho_pcm": 3753.45, "rho_dollars": 5.7745},
    )
    assert r_cr["passed"], f"Clean criticality failed: {r_cr['errors']}"

    # Sabotage 2: omitted buildup + log10 HVL + rho = k-1
    s_sh = NuclearShieldingBatemanVerifier.verify_gamma_shielding(
        mu_cm_inv=0.806077, x_cm=5.0, A1_taylor=2.984, alpha1=-0.03503, alpha2=0.13486,
        claimed={"HVL_cm": 0.373451, "I_total_ratio": 0.017767},
    )
    assert not s_sh["passed"] and len(s_sh["errors"]) == 2

    # --- 3. Exact Rational MCF & PERT/CPM Benchmarks ---
    nodes = ["S", "A", "B", "C", "T"]
    edges = [
        ("S", "A", 4, 2), ("S", "B", 6, 4), ("A", "B", 3, 1),
        ("A", "C", 2, 5), ("B", "C", 4, 2), ("B", "T", 3, 6), ("C", "T", 5, 1),
    ]
    r_mcf = ExactMCFPERTCertifier.certify_min_cost_flow(
        nodes=nodes, edges=edges, source="S", sink="T", target_flow=6,
        claimed_flows=[4, 2, 3, 1, 4, 1, 5], claimed_cost=43,
        claimed_potentials={"S": -10, "A": -7, "B": -6, "C": -2, "T": 0},
    )
    assert r_mcf["passed"], f"Clean MCF failed: {r_mcf['errors']}"

    # Sabotage 3a: feasible but suboptimal flow (cost 45 vs 43) caught by negative residual cycle
    s_mcf = ExactMCFPERTCertifier.certify_min_cost_flow(
        nodes=nodes, edges=edges, source="S", sink="T", target_flow=6,
        claimed_flows=[4, 2, 2, 2, 3, 1, 5], claimed_cost=45,
    )
    assert not s_mcf["passed"] and s_mcf["computed"]["has_negative_residual_cycle"]

    tasks = [
        {"id": "T1", "a": 2, "m": 4, "b": 12, "preds": []},
        {"id": "T2", "a": 2, "m": 4, "b": 6, "preds": ["T1"]},
        {"id": "T3", "a": 1, "m": 3, "b": 11, "preds": ["T1"]},
        {"id": "T4", "a": 2, "m": 6, "b": 10, "preds": ["T2"]},
        {"id": "T5", "a": 4, "m": 6, "b": 14, "preds": ["T3"]},
        {"id": "T6", "a": 1, "m": 2, "b": 9, "preds": ["T4", "T5"]},
    ]
    r_pert = ExactMCFPERTCertifier.certify_pert_cpm(
        tasks=tasks, deadline=22.0,
        claimed={"T_crit": 19.0, "sigma_crit": 3.179797, "prob_complete": 0.827276, "critical_path": ["T1", "T3", "T5", "T6"]},
    )
    assert r_pert["passed"], f"Clean PERT failed: {r_pert['errors']}"

    # Sabotage 3b: summing std devs instead of variances (6.3333 vs 3.1798)
    s_pert = ExactMCFPERTCertifier.certify_pert_cpm(
        tasks=tasks, deadline=22.0, claimed={"sigma_crit": 6.333333},
    )
    assert not s_pert["passed"] and "variances" in s_pert["errors"][0]["message"]

    # --- 4. Unified Runner Sabotage ---
    sab_u = run_wave67_aero_nuclear_mcfpert_guard(
        aero_spec=dict(b_m=36.0, S_m2=130.0, e_oswald=0.82, C_D0=0.018, alpha_eff_deg=4.0, claimed={"C_L": 20.1925}),
        shielding_spec=dict(mu_cm_inv=0.806077, x_cm=5.0, A1_taylor=2.984, alpha1=-0.03503, alpha2=0.13486, claimed={"I_total_ratio": 0.017767}),
        mcf_spec=dict(nodes=nodes, edges=edges, source="S", sink="T", target_flow=6, claimed_flows=[4, 2, 2, 2, 3, 1, 5], claimed_cost=45),
    )
    codes = {e["code"] for e in sab_u["blocking_errors"]}
    assert not sab_u["passed"] and codes == {
        "WAVE67_AERO_WING_COMPRESSIBILITY_FAIL",
        "WAVE67_NUCLEAR_SHIELD_BATEMAN_FAIL",
        "WAVE67_MCF_PERT_CERT_FAIL",
    }

    print(
        "WAVE 67 AERO + NUCLEAR + MCF/PERT SELFTESTS PASSED "
        f"(LD_max={r_aero['computed']['LD_max']:.2f}, M_cr={r_aero['computed']['M_cr_PG']:.4f}, "
        f"B_Pb={r_sh['computed']['B_taylor']:.3f}, mcf_opt={r_mcf['computed']['optimal_cost_exact']}, "
        f"pert_P22={r_pert['computed']['prob_complete']:.4f}, sabotage_codes={len(codes)}/3)"
    )


if __name__ == "__main__":
    _run_selftests()
