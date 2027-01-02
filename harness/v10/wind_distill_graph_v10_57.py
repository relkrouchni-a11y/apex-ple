"""APEX-HERMES v10.57 (Wave 71): ASCE 7-22 Wind Uplift, FUG Distillation / RO & Exact MST / Shortest Paths.

Pure Python stdlib (math, collections.deque), zero eval/exec, zero external dependencies.
Deterministic structural, process-engineering, and exact graph certifiers for PLE Stage 2:
  1. ASCE7WindUpliftVerifier (WAVE71_ASCE7_WIND_FAIL)
     - ASCE 7-22 recalibrated K_z power law (2.41 cap, Exposures B/C/D, z_min = 15 ft / 4.6 m clamp)
     - Ground elevation K_e, velocity pressure q_h (US psf / SI Pa), single K_d = 0.85, governing C&C uplift
  2. DistillationROVerifier (WAVE71_DISTILL_RO_FAIL)
     - Fenske minimum stages N_min, Underwood R_min (rejects R <= R_min pinch), Molokanov-Gilliland N
     - Reverse Osmosis van 't Hoff pi_f, pi_b, log-mean pi_lm, NDP (rejects NDP <= 0 & tail-end pinch)
  3. ExactMSTShortestPathCertifier (WAVE71_MST_SHORTEST_PATH_FAIL)
     - Exact integer Kruskal MST + independent Cycle-Property optimality certificate
     - Exact integer Bellman-Ford SSSP + Dual Feasibility / Tightness / Mehlhorn acyclicity + negative-cycle witness
"""

from __future__ import annotations

import math
from collections import deque
from typing import Any, Dict, List, Optional, Sequence, Tuple

R_GAS_L_BAR = 0.08314462618  # NIST CODATA L*bar / (mol*K)


def _rel_err(claimed: float, expected: float) -> float:
    denom = max(abs(expected), 1e-12)
    return abs(claimed - expected) / denom


# =============================================================================
# 1. ASCE 7-22 / 7-16 Wind Velocity Pressure & Roof Uplift Verifier
# =============================================================================

class ASCE7WindUpliftVerifier:
    """Deterministic verifier for ASCE 7-22 / 7-16 K_z, K_e, q_h, and net roof uplift."""

    CODE = "WAVE71_ASCE7_WIND_FAIL"

    # (alpha, zg_ft, zg_m, cap)
    _PARAMS_7_22 = {
        "B": (7.5, 3280.0, 1000.0, 2.41),
        "C": (9.8, 2460.0, 750.0, 2.41),
        "D": (11.5, 1935.0, 590.0, 2.41),
    }
    _PARAMS_7_16 = {
        "B": (7.0, 1200.0, 365.76, 2.01),
        "C": (9.5, 900.0, 274.32, 2.01),
        "D": (11.5, 700.0, 213.36, 2.01),
    }

    @classmethod
    def calc_kz(cls, z: float, exposure: str, units: str = "US", edition: str = "7-22") -> float:
        exp = exposure.strip().upper()
        table = cls._PARAMS_7_22 if edition == "7-22" else cls._PARAMS_7_16
        if exp not in table:
            raise ValueError(f"Unknown exposure category={exp}")
        alpha, zg_ft, zg_m, cap = table[exp]
        z_min = 15.0 if units == "US" else 4.6
        zg = zg_ft if units == "US" else zg_m
        z_eff = max(z, z_min)
        if z_eff >= zg:
            return cap
        return cap * ((z_eff / zg) ** (2.0 / alpha))

    @staticmethod
    def calc_ke(ze: float, units: str = "US") -> float:
        return math.exp(-0.0000362 * ze) if units == "US" else math.exp(-0.000119 * ze)

    @classmethod
    def verify(cls, spec: Dict[str, Any]) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        tol = float(spec.get("rel_tol", 0.01))
        units = str(spec.get("units", "US")).strip().upper()
        edition = str(spec.get("edition", "7-22")).strip()
        exposure = str(spec.get("exposure", "C")).strip().upper()
        V = float(spec["V"])
        h = float(spec["h"])
        kzt = float(spec.get("Kzt", 1.0))
        kd = float(spec.get("Kd", 0.85))
        ze = float(spec.get("ze", 0.0))
        gcp = float(spec["GCp"])
        gcpi_abs = abs(float(spec.get("GCpi_abs", 0.18)))

        if V <= 0.0 or h <= 0.0 or kzt <= 0.0 or kd <= 0.0 or units not in ("US", "SI"):
            return {
                "passed": False,
                "blocking_errors": [{"code": cls.CODE, "subcode": "WIND_INVALID_INPUT", "message": "Invalid wind input parameters"}],
                "metrics": {},
            }

        kz = cls.calc_kz(h, exposure, units=units, edition=edition)
        ke = cls.calc_ke(ze, units=units)
        coeff = 0.00256 if units == "US" else 0.613
        qh_no_kd = coeff * kz * kzt * ke * (V ** 2)
        qh_eff = qh_no_kd * kd  # equals 7-16 qh or 7-22 qh * Kd

        p_plus_int = qh_eff * (gcp - gcpi_abs)
        p_minus_int = qh_eff * (gcp + gcpi_abs)
        # Governing pressure: most negative for suction (GCp < 0), most positive for positive GCp
        p_gov = min(p_plus_int, p_minus_int) if gcp < 0.0 else max(p_plus_int, p_minus_int)

        metrics = {
            "units": units,
            "edition": edition,
            "Kz": kz,
            "Ke": ke,
            "qh_no_Kd": qh_no_kd,
            "qh_Kd": qh_eff,
            "p_gov": p_gov,
            "p_alt": max(p_plus_int, p_minus_int) if gcp < 0.0 else min(p_plus_int, p_minus_int),
        }

        for ckey, mkey in [
            ("claimed_Kz", "Kz"),
            ("claimed_Ke", "Ke"),
            ("claimed_qh_no_Kd", "qh_no_Kd"),
            ("claimed_qh_Kd", "qh_Kd"),
            ("claimed_p_gov", "p_gov"),
        ]:
            if ckey in spec and _rel_err(float(spec[ckey]), metrics[mkey]) > tol:
                errors.append({
                    "code": cls.CODE,
                    "subcode": f"WIND_{mkey.upper()}_MISMATCH",
                    "message": f"ASCE 7 {mkey} mismatch: claimed={spec[ckey]}, expected={metrics[mkey]:.4f}",
                })

        return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": metrics}


# =============================================================================
# 2. Binary Distillation (FUG) & Reverse Osmosis (RO) Separation Verifier
# =============================================================================

class DistillationROVerifier:
    """Deterministic verifier for Fenske-Underwood-Gilliland distillation & van 't Hoff RO."""

    CODE = "WAVE71_DISTILL_RO_FAIL"

    @classmethod
    def verify(cls, spec: Dict[str, Any]) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        metrics: Dict[str, Any] = {}
        tol = float(spec.get("rel_tol", 0.01))

        # --- Sub-check A: Fenske-Underwood-Gilliland Binary Distillation ---
        if "distillation" in spec and spec["distillation"] is not None:
            ds = spec["distillation"]
            alpha = float(ds["alpha"])
            xf = float(ds["x_F"])
            xd = float(ds["x_D"])
            xb = float(ds["x_B"])
            if alpha <= 1.0 or not (0.0 < xb < xf < xd < 1.0):
                errors.append({"code": cls.CODE, "subcode": "FUG_INVALID_INPUT", "message": "Require alpha > 1 and 0 < x_B < x_F < x_D < 1"})
            else:
                n_min = math.log((xd / (1.0 - xd)) * ((1.0 - xb) / xb)) / math.log(alpha)
                r_min = (1.0 / (alpha - 1.0)) * (xd / xf - alpha * (1.0 - xd) / (1.0 - xf))
                r_op = float(ds["R_op"]) if "R_op" in ds else float(ds.get("R_mult", 1.3)) * r_min

                if r_op <= r_min:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "FUG_PINCH_VIOLATION",
                        "message": f"Unphysical reflux ratio R_op={r_op:.6f} <= R_min={r_min:.6f} (thermodynamic pinch)",
                    })
                    metrics["distillation"] = {"N_min": n_min, "R_min": r_min, "R_op": r_op}
                else:
                    X = (r_op - r_min) / (r_op + 1.0)
                    Y = 1.0 - math.exp(((1.0 + 54.4 * X) / (11.0 + 117.2 * X)) * ((X - 1.0) / math.sqrt(X)))
                    n_actual = (n_min + Y) / (1.0 - Y)
                    dm = {"N_min": n_min, "R_min": r_min, "R_op": r_op, "X": X, "Y": Y, "N_total": n_actual}
                    metrics["distillation"] = dm
                    for ckey, mkey in [
                        ("claimed_N_min", "N_min"),
                        ("claimed_R_min", "R_min"),
                        ("claimed_N_total", "N_total"),
                    ]:
                        if ckey in ds and _rel_err(float(ds[ckey]), dm[mkey]) > tol:
                            errors.append({
                                "code": cls.CODE,
                                "subcode": f"FUG_{mkey.upper()}_MISMATCH",
                                "message": f"FUG {mkey} mismatch: claimed={ds[ckey]}, expected={dm[mkey]:.6f}",
                            })

        # --- Sub-check B: Reverse Osmosis (van 't Hoff + Recovery + NDP) ---
        if "ro" in spec and spec["ro"] is not None:
            ro = spec["ro"]
            cf = float(ro["C_f_mol_L"])
            i_vh = float(ro["i_vant_hoff"])
            T = float(ro["T_K"])
            yr = float(ro["recovery_Yr"])
            rs = float(ro.get("salt_rejection_Rs", 0.995))
            pf = float(ro["P_f_bar"])
            dp = float(ro.get("Delta_P_bar", 0.0))
            pp = float(ro.get("P_p_bar", 0.0))
            avg_mode = str(ro.get("avg_mode", "log_mean")).strip().lower()

            if min(cf, i_vh, T, pf) <= 0.0 or not (0.0 < yr < 1.0) or not (0.0 <= rs <= 1.0):
                errors.append({"code": cls.CODE, "subcode": "RO_INVALID_INPUT", "message": "Invalid RO parameters"})
            else:
                cp = cf * (1.0 - rs)
                cb = cf * (1.0 - yr * (1.0 - rs)) / (1.0 - yr)
                pi_f = i_vh * cf * R_GAS_L_BAR * T
                pi_b = i_vh * cb * R_GAS_L_BAR * T
                pi_p = i_vh * cp * R_GAS_L_BAR * T
                pi_lm = (pi_b - pi_f) / math.log(pi_b / pi_f) if pi_b > pi_f else pi_f
                pi_arith = 0.5 * (pi_f + pi_b)
                pi_avg = pi_arith if avg_mode == "arithmetic" else pi_lm

                ndp = pf - 0.5 * dp - pp - (pi_avg - pi_p)
                ndp_outlet = (pf - dp) - pp - (pi_b - pi_p)

                rm = {
                    "C_b_mol_L": cb,
                    "pi_f_bar": pi_f,
                    "pi_b_bar": pi_b,
                    "pi_lm_bar": pi_lm,
                    "pi_arith_bar": pi_arith,
                    "NDP_bar": ndp,
                    "NDP_outlet_bar": ndp_outlet,
                }
                metrics["ro"] = rm

                if ndp <= 0.0:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "RO_NEGATIVE_NDP",
                        "message": f"Unphysical RO NDP={ndp:.4f} bar <= 0 (feed pressure below osmotic backpressure)",
                    })
                if ro.get("require_no_outlet_pinch") and ndp_outlet <= 0.0:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "RO_OUTLET_PINCH",
                        "message": f"RO tail-end outlet pinch: NDP_outlet={ndp_outlet:.4f} bar <= 0 (pi_b={pi_b:.4f} bar)",
                    })
                for ckey, mkey in [
                    ("claimed_pi_f_bar", "pi_f_bar"),
                    ("claimed_pi_b_bar", "pi_b_bar"),
                    ("claimed_pi_lm_bar", "pi_lm_bar"),
                    ("claimed_NDP_bar", "NDP_bar"),
                ]:
                    if ckey in ro and _rel_err(float(ro[ckey]), rm[mkey]) > tol:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": f"RO_{mkey.upper()}_MISMATCH",
                            "message": f"RO {mkey} mismatch: claimed={ro[ckey]}, expected={rm[mkey]:.6f} bar",
                        })

        return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": metrics}


# =============================================================================
# 3. Exact Integer MST (Kruskal + Cycle Property) & Shortest Paths Certifier
# =============================================================================

class ExactMSTShortestPathCertifier:
    """Exact integer graph certifier: Kruskal MST + Bellman-Ford SSSP & negative cycles."""

    CODE = "WAVE71_MST_SHORTEST_PATH_FAIL"

    @staticmethod
    def _kruskal_mst(n: int, edges: Sequence[Tuple[int, int, int]]) -> Tuple[List[Tuple[int, int, int]], int]:
        parent = list(range(n))
        rank = [0] * n

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: int, b: int) -> bool:
            ra, rb = find(a), find(b)
            if ra == rb:
                return False
            if rank[ra] < rank[rb]:
                ra, rb = rb, ra
            parent[rb] = ra
            if rank[ra] == rank[rb]:
                rank[ra] += 1
            return True

        sorted_edges = sorted(edges, key=lambda e: (e[2], min(e[0], e[1]), max(e[0], e[1])))
        mst: List[Tuple[int, int, int]] = []
        total = 0
        for u, v, w in sorted_edges:
            if union(u, v):
                mst.append((u, v, w))
                total += w
                if len(mst) == n - 1:
                    break
        if len(mst) != n - 1:
            raise ValueError("Graph is disconnected; no spanning tree exists")
        return mst, total

    @staticmethod
    def _certify_mst_cycle_property(
        n: int,
        edges: Sequence[Tuple[int, int, int]],
        cand_tree: Sequence[Tuple[int, int, int]],
        claimed_weight: Optional[int] = None,
    ) -> Optional[str]:
        if len(cand_tree) != n - 1:
            return f"|T|={len(cand_tree)} != |V|-1={n-1}"

        # Edge membership check (multiset)
        avail: Dict[Tuple[int, int, int], int] = {}
        for u, v, w in edges:
            key = (min(u, v), max(u, v), w)
            avail[key] = avail.get(key, 0) + 1

        adj: List[List[Tuple[int, int]]] = [[] for _ in range(n)]
        parent = list(range(n))

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        used: Dict[Tuple[int, int, int], int] = {}
        w_sum = 0
        for u, v, w in cand_tree:
            key = (min(u, v), max(u, v), w)
            used[key] = used.get(key, 0) + 1
            if used[key] > avail.get(key, 0):
                return f"Edge ({u},{v},w={w}) not in graph"
            ru, rv = find(u), find(v)
            if ru == rv:
                return f"Candidate tree contains cycle involving ({u},{v},w={w})"
            parent[rv] = ru
            adj[u].append((v, w))
            adj[v].append((u, w))
            w_sum += w

        if claimed_weight is not None and claimed_weight != w_sum:
            return f"Claimed MST weight={claimed_weight} != actual tree sum={w_sum}"

        # Cycle property: for every non-tree edge (u,v,w), w >= max weight on P_T(u,v)
        def max_on_path(src: int, dst: int) -> int:
            visited = [False] * n
            visited[src] = True
            q = deque([(src, -10**18)])
            while q:
                curr, mx = q.popleft()
                if curr == dst:
                    return mx
                for nxt, ew in adj[curr]:
                    if not visited[nxt]:
                        visited[nxt] = True
                        q.append((nxt, ew if ew > mx else mx))
            return 10**18

        for u, v, w in edges:
            key = (min(u, v), max(u, v), w)
            if used.get(key, 0) > 0:
                continue
            mx = max_on_path(u, v)
            if w < mx:
                return f"Cycle property violated: non-tree ({u},{v},w={w}) < max tree edge w={mx} on path"
        return None

    @staticmethod
    def _bellman_ford_exact(
        n: int, edges: Sequence[Tuple[int, int, int]], src: int
    ) -> Dict[str, Any]:
        dist: List[Optional[int]] = [None] * n
        pred: List[Optional[int]] = [None] * n
        dist[src] = 0

        for _ in range(n - 1):
            updated = False
            for u, v, w in edges:
                du = dist[u]
                if du is not None and (dist[v] is None or du + w < dist[v]):
                    dist[v] = du + w
                    pred[v] = u
                    updated = True
            if not updated:
                break

        # Detect reachable negative cycle on pass n
        neg_node = None
        for u, v, w in edges:
            du = dist[u]
            if du is not None and (dist[v] is None or du + w < dist[v]):
                pred[v] = u
                neg_node = v
                break

        if neg_node is not None:
            curr = neg_node
            for _ in range(n):
                curr = pred[curr]  # type: ignore[assignment]
            cycle = [curr]
            nxt = pred[curr]  # type: ignore[index]
            while nxt != curr:
                cycle.append(nxt)
                nxt = pred[nxt]  # type: ignore[index]
            cycle.append(curr)
            cycle.reverse()
            return {"status": "NEGATIVE_CYCLE", "cycle": cycle, "dist": None, "pred": None}

        return {"status": "OK", "cycle": None, "dist": dist, "pred": pred}

    @staticmethod
    def _certify_sssp(
        n: int,
        edges: Sequence[Tuple[int, int, int]],
        src: int,
        dist: Sequence[Optional[int]],
        pred: Optional[Sequence[Optional[int]]] = None,
    ) -> Optional[str]:
        if len(dist) != n or dist[src] != 0:
            return f"Invalid source distance: dist[{src}]={dist[src] if len(dist) > src else None}"

        # BFS reachability
        adj: List[List[int]] = [[] for _ in range(n)]
        for u, v, _ in edges:
            adj[u].append(v)
        reach = [False] * n
        reach[src] = True
        q = deque([src])
        while q:
            u = q.popleft()
            for v in adj[u]:
                if not reach[v]:
                    reach[v] = True
                    q.append(v)

        for v in range(n):
            if reach[v] and dist[v] is None:
                return f"Reachable node {v} has None distance"
            if not reach[v] and dist[v] is not None:
                return f"Unreachable node {v} has finite distance {dist[v]}"

        # Triangle inequality (dual feasibility)
        for u, v, w in edges:
            if dist[u] is not None:
                if dist[v] is None or dist[v] > dist[u] + w:
                    return f"Triangle inequality violated on ({u}->{v}, w={w}): dist[{v}]={dist[v]} > dist[{u}]+w={dist[u] + w}"

        # Tightness & Mehlhorn predecessor-tree acyclicity guard
        if pred is not None:
            edge_min: Dict[Tuple[int, int], int] = {}
            for u, v, w in edges:
                if (u, v) not in edge_min or w < edge_min[(u, v)]:
                    edge_min[(u, v)] = w
            for v in range(n):
                if v == src or not reach[v]:
                    continue
                pu = pred[v]
                if pu is None or (pu, v) not in edge_min:
                    return f"Invalid predecessor pred[{v}]={pu}"
                if dist[v] != dist[pu] + edge_min[(pu, v)]:  # type: ignore[operator]
                    return f"Tightness violated at {v}: dist[{v}]={dist[v]} != dist[{pu}]+w"
                # Cycle check walking up to src
                seen = {v}
                curr = pu
                while curr != src:
                    if curr is None or curr in seen:
                        return f"Predecessor cycle detected containing vertex {v} (zero-weight cycle trap)"
                    seen.add(curr)
                    curr = pred[curr]
        return None

    @classmethod
    def verify(cls, spec: Dict[str, Any]) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        metrics: Dict[str, Any] = {}

        # --- Sub-check A: Kruskal MST + Cycle Property ---
        if "mst" in spec and spec["mst"] is not None:
            ms = spec["mst"]
            n = int(ms["n"])
            edges = [(int(u), int(v), int(w)) for u, v, w in ms["edges"]]
            try:
                mst_edges, opt_w = cls._kruskal_mst(n, edges)
                metrics["mst"] = {"optimal_weight": opt_w, "mst_edges": mst_edges}
                if "claimed_weight" in ms and int(ms["claimed_weight"]) != opt_w:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "MST_WEIGHT_MISMATCH",
                        "message": f"Claimed MST weight={ms['claimed_weight']} != exact Kruskal optimum={opt_w}",
                    })
                if "claimed_tree" in ms:
                    cand = [(int(u), int(v), int(w)) for u, v, w in ms["claimed_tree"]]
                    err_msg = cls._certify_mst_cycle_property(n, edges, cand, ms.get("claimed_weight"))
                    if err_msg is not None:
                        errors.append({"code": cls.CODE, "subcode": "MST_CERTIFICATE_FAIL", "message": err_msg})
            except Exception as exc:
                errors.append({"code": cls.CODE, "subcode": "MST_ERROR", "message": str(exc)})

        # --- Sub-check B: Bellman-Ford SSSP + Dual Certificate & Negative Cycle ---
        if "sssp" in spec and spec["sssp"] is not None:
            sp = spec["sssp"]
            n = int(sp["n"])
            src = int(sp["source"])
            edges = [(int(u), int(v), int(w)) for u, v, w in sp["edges"]]
            bf = cls._bellman_ford_exact(n, edges, src)
            metrics["sssp"] = bf

            if bf["status"] == "NEGATIVE_CYCLE":
                if sp.get("claim_no_negative_cycle") or "claimed_dist" in sp:
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "SSSP_MISSED_NEGATIVE_CYCLE",
                        "message": f"Graph has reachable negative cycle {bf['cycle']} (no finite shortest paths exist)",
                    })
            else:
                if sp.get("claim_negative_cycle"):
                    errors.append({
                        "code": cls.CODE,
                        "subcode": "SSSP_FALSE_NEGATIVE_CYCLE",
                        "message": "Claimed negative cycle but exact Bellman-Ford found finite certified distances",
                    })
                if "claimed_dist" in sp:
                    cdist = [None if x is None else int(x) for x in sp["claimed_dist"]]
                    cpred = sp.get("claimed_pred")
                    cert_err = cls._certify_sssp(n, edges, src, cdist, cpred)
                    if cert_err is not None:
                        errors.append({"code": cls.CODE, "subcode": "SSSP_CERTIFICATE_FAIL", "message": cert_err})
                    elif cdist != bf["dist"]:
                        errors.append({
                            "code": cls.CODE,
                            "subcode": "SSSP_DIST_MISMATCH",
                            "message": f"Claimed dist={cdist} != exact Bellman-Ford dist={bf['dist']}",
                        })

        return {"passed": len(errors) == 0, "blocking_errors": errors, "metrics": metrics}


# =============================================================================
# Unified Wave 71 Guard Runner
# =============================================================================

def run_wave71_wind_distill_graph_guard(
    wind_spec: Optional[Dict[str, Any]] = None,
    distill_ro_spec: Optional[Dict[str, Any]] = None,
    graph_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run all provided Wave 71 (v10.57) deterministic verifiers and aggregate errors."""
    all_errors: List[Dict[str, Any]] = []
    sub_metrics: Dict[str, Any] = {}

    if wind_spec is not None:
        r_w = ASCE7WindUpliftVerifier.verify(wind_spec)
        sub_metrics["asce7_wind"] = r_w["metrics"]
        all_errors.extend(r_w["blocking_errors"])

    if distill_ro_spec is not None:
        r_d = DistillationROVerifier.verify(distill_ro_spec)
        sub_metrics["distill_ro"] = r_d["metrics"]
        all_errors.extend(r_d["blocking_errors"])

    if graph_spec is not None:
        r_g = ExactMSTShortestPathCertifier.verify(graph_spec)
        sub_metrics["mst_sssp"] = r_g["metrics"]
        all_errors.extend(r_g["blocking_errors"])

    return {
        "passed": len(all_errors) == 0,
        "blocking_errors": all_errors,
        "metrics": sub_metrics,
    }


# =============================================================================
# Built-In Verification Selftest (Clean + Adversarial Sabotage)
# =============================================================================

def _run_selftests() -> None:
    # 1. Clean ASCE 7-22 Wind Uplift (V=115 mph, Exp C, h=30 ft, Zone 3 GCp=-2.8, enclosed)
    w_clean = {
        "units": "US",
        "edition": "7-22",
        "exposure": "C",
        "V": 115.0,
        "h": 30.0,
        "Kzt": 1.0,
        "Kd": 0.85,
        "ze": 0.0,
        "GCp": -2.8,
        "GCpi_abs": 0.18,
        "claimed_Kz": 0.9805,
        "claimed_qh_no_Kd": 33.1954,
        "claimed_qh_Kd": 28.2161,
        "claimed_p_gov": -84.0840,
    }

    # 2. Clean FUG Distillation + Seawater RO
    d_clean = {
        "distillation": {
            "alpha": 2.45,
            "x_F": 0.45,
            "x_D": 0.96,
            "x_B": 0.04,
            "R_mult": 1.3,
            "claimed_N_min": 7.093173,
            "claimed_R_min": 1.348380,
            "claimed_N_total": 15.448055,
        },
        "ro": {
            "C_f_mol_L": 0.5989,
            "i_vant_hoff": 2.0,
            "T_K": 298.15,
            "recovery_Yr": 0.45,
            "salt_rejection_Rs": 0.995,
            "P_f_bar": 65.0,
            "Delta_P_bar": 2.0,
            "P_p_bar": 1.0,
            "require_no_outlet_pinch": True,
            "claimed_pi_f_bar": 29.692947,
            "claimed_pi_b_bar": 53.865706,
            "claimed_pi_lm_bar": 40.586617,
            "claimed_NDP_bar": 22.561848,
        },
    }

    # 3. Clean MST (7-node utility network, W*=39) + Bellman-Ford SSSP (negative edge)
    mst_edges_7 = [
        (0, 1, 7), (0, 3, 5), (1, 2, 8), (1, 3, 9), (1, 4, 7),
        (2, 4, 5), (3, 4, 15), (3, 5, 6), (4, 5, 8), (4, 6, 9), (5, 6, 11),
    ]
    sssp_edges_6 = [
        (0, 1, 10), (0, 2, 4), (1, 2, -8), (2, 3, 3),
        (3, 4, 2), (4, 5, 1), (1, 3, 6), (2, 4, 9), (3, 5, 10),
    ]
    g_clean = {
        "mst": {
            "n": 7,
            "edges": mst_edges_7,
            "claimed_weight": 39,
            "claimed_tree": [(0, 3, 5), (2, 4, 5), (3, 5, 6), (0, 1, 7), (1, 4, 7), (4, 6, 9)],
        },
        "sssp": {
            "n": 6,
            "source": 0,
            "edges": sssp_edges_6,
            "claimed_dist": [0, 10, 2, 5, 7, 8],
            "claimed_pred": [None, 0, 1, 2, 3, 4],
        },
    }

    res_clean = run_wave71_wind_distill_graph_guard(w_clean, d_clean, g_clean)
    assert res_clean["passed"], f"Clean Wave 71 failed: {res_clean['blocking_errors']}"

    # 4. Adversarial Sabotage Tests (all 3 must be caught)
    w_sab = {
        "units": "US",
        "edition": "7-22",
        "exposure": "C",
        "V": 115.0,
        "h": 30.0,
        "GCp": -2.8,
        "GCpi_abs": 0.18,
        "claimed_p_gov": -73.93,  # wrong GCpi sign (-12.08% unconservative)
    }
    d_sab = {
        "distillation": {
            "alpha": 2.45,
            "x_F": 0.45,
            "x_D": 0.96,
            "x_B": 0.04,
            "R_op": 1.0,  # R < R_min = 1.3484 pinch!
        },
        "ro": {
            "C_f_mol_L": 0.5989,
            "i_vant_hoff": 2.0,
            "T_K": 298.15,
            "recovery_Yr": 0.45,
            "salt_rejection_Rs": 0.995,
            "P_f_bar": 50.0,  # tail-end outlet pinch (NDP_outlet = -6.72 bar)
            "Delta_P_bar": 2.0,
            "P_p_bar": 1.0,
            "require_no_outlet_pinch": True,
            "claimed_pi_f_bar": 14.8465,  # omitted i=2
        },
    }
    g_sab = {
        "mst": {
            "n": 7,
            "edges": mst_edges_7,
            "claimed_weight": 41,  # suboptimal tree swapping (3,5,6)->(4,5,8)
            "claimed_tree": [(0, 3, 5), (2, 4, 5), (4, 5, 8), (0, 1, 7), (1, 4, 7), (4, 6, 9)],
        },
        "sssp": {
            "n": 6,
            "source": 0,
            "edges": sssp_edges_6,
            "claimed_dist": [0, 10, 4, 7, 9, 10],  # Dijkstra failure on negative edge
        },
    }
    res_sab = run_wave71_wind_distill_graph_guard(w_sab, d_sab, g_sab)
    sab_codes = {e["code"] for e in res_sab["blocking_errors"]}
    expected_codes = {
        "WAVE71_ASCE7_WIND_FAIL",
        "WAVE71_DISTILL_RO_FAIL",
        "WAVE71_MST_SHORTEST_PATH_FAIL",
    }
    assert not res_sab["passed"]
    assert expected_codes <= sab_codes, f"Missing sabotage codes: {expected_codes - sab_codes}"

    # Verify Mehlhorn zero-weight predecessor cycle trap caught
    mehlhorn_sab = ExactMSTShortestPathCertifier.verify({
        "sssp": {
            "n": 3,
            "source": 0,
            "edges": [(0, 1, 1), (1, 2, 0), (2, 1, 0)],
            "claimed_dist": [0, 0, 0],
            "claimed_pred": [None, 2, 1],
        },
    })
    assert not mehlhorn_sab["passed"]
    assert any(e["subcode"] == "SSSP_CERTIFICATE_FAIL" for e in mehlhorn_sab["blocking_errors"])

    print(
        f"WAVE 71 (v10.57) SELFTEST PASSED: "
        f"clean=PASS, mst_opt=39, sssp_neg=PASS, mehlhorn_trap=CAUGHT, "
        f"sabotage_caught={len(sab_codes)}/3 ({len(res_sab['blocking_errors'])} sub-traps)"
    )


if __name__ == "__main__":
    _run_selftests()
