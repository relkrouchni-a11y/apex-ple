#!/usr/bin/env python3
"""APEX-HERMES v10 (Wave 7) — OR-Tools CP-SAT / SciPy Wrappers & Pareto Rollback Guard.

Part 2 of `opt_helper.py` v10. Works seamlessly whether `ortools`/`scipy` are
installed (exact MILP/CP-SAT/SLSQP) or absent (automatic fallback to Wave 6
stdlib Feasible-First solvers).

Provides:
1. `solve_zoned_assignment_cpsat(...)`: exact discrete catalog-to-zone assignment
   (roof deck gages, cable AWG/kcmil sizes, steel W-shapes, equipment sizing)
   with relative safety margin (`1-2%`) and optional `max_distinct_types`
   constructability cap.
2. `solve_continuous_slsqp(...)`: Halton-seeded multi-start `scipy.optimize.minimize`
   (SLSQP) + strict `evaluate_constraints()` post-check so solver tolerances
   never slip into `G=0`.
3. `pareto_checkpoint_guard(...)`: zero-token `COMMIT` / `ROLLBACK` decision
   against `/tmp/memory/OPT_RESULT.json` preventing `G=1 -> G=0` or `O'` cost
   regressions (>0.1%) during Red-Team or iterative refinement.

Run self-tests locally:
    python3 wave7_opt_helper_v10_part2.py --selftest
"""
from __future__ import annotations

import dataclasses
import json
import math
import pathlib
import sys
from typing import Any, Callable, Sequence

try:
    from ortools.sat.python import cp_model  # type: ignore
    _HAS_ORTOOLS = True
except Exception:
    cp_model = None
    _HAS_ORTOOLS = False

try:
    import numpy as np  # type: ignore
    from scipy.optimize import minimize  # type: ignore
    _HAS_SCIPY = True
except Exception:
    np = None
    minimize = None
    _HAS_SCIPY = False

# Allow standalone use even if Wave 6 module is not alongside on sys.path
try:
    from wave6_opt_helper_v10_part1 import (
        ConstraintSpec,
        OptResult,
        evaluate_constraints,
        evolve_discrete_v10,
        halton_optimize_v10,
        halton_point,
        record_opt_result,
    )
except Exception:
    @dataclasses.dataclass
    class ConstraintSpec:  # type: ignore[no-redef]
        name: str
        value: float
        limit: float
        op: str = "<="
        rel_margin: float = 0.01
        abs_tol: float = 1e-9

    @dataclasses.dataclass
    class OptResult:  # type: ignore[no-redef]
        feasible: bool
        best_cost: float
        min_rel_margin: float
        worst_constraint: str
        best_params: Any
        evaluations: int
        feasible_count: int
        strategy: str = "default"

    def evaluate_constraints(constraints: Sequence[ConstraintSpec]):  # type: ignore[no-redef]
        feasible = True
        min_m = float("inf")
        worst = "none"
        vsum = 0.0
        for c in constraints:
            d = max(abs(c.limit), c.abs_tol)
            m = ((c.limit - c.value) / d) if c.op == "<=" else ((c.value - c.limit) / d)
            if m < c.rel_margin:
                feasible = False
                vsum += max(0.0, c.rel_margin - m)
            if m < min_m:
                min_m, worst = m, c.name
        return dataclasses.make_dataclass("FR", ["feasible", "min_rel_margin", "worst_constraint", "violation_sum"])(
            feasible, round(min_m if math.isfinite(min_m) else 1.0, 6), worst, round(vsum, 8)
        )

    def halton_point(index: int, dim: int) -> list[float]:  # type: ignore[no-redef]
        primes = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)
        out = []
        for d in range(dim):
            f, r, i = 1.0, 0.0, index
            while i > 0:
                f /= primes[d]
                r += f * (i % primes[d])
                i //= primes[d]
            out.append(r)
        return out

    evolve_discrete_v10 = None  # type: ignore[assignment]
    halton_optimize_v10 = None  # type: ignore[assignment]
    record_opt_result = None  # type: ignore[assignment]


@dataclasses.dataclass
class ZoneItem:
    zone_id: str
    demand: float          # Governing demand (e.g. shear plf, load A, moment kip-ft)
    quantity: float        # Multiplier for cost (e.g. area sf, length ft, count)


@dataclasses.dataclass
class CatalogOption:
    option_id: str
    capacity: float        # Governing capacity in same units as ZoneItem.demand
    unit_cost: float       # Cost per unit of ZoneItem.quantity


def solve_zoned_assignment_cpsat(
    zones: Sequence[ZoneItem],
    catalog: Sequence[CatalogOption],
    rel_margin: float = 0.01,
    max_distinct_types: int | None = None,
    time_limit_s: float = 10.0,
    strategy: str = "cpsat_zoned",
) -> OptResult:
    """Exact global-optimum catalog-to-zone assignment via OR-Tools CP-SAT.

    Enforces `option.capacity >= zone.demand / (1 - rel_margin)` (equivalent to
    `(capacity - demand) / capacity >= rel_margin`) and optional cardinality cap
    `sum(used_k) <= max_distinct_types`. Automatically falls back to an exact
    per-zone greedy / bounded enumeration if `ortools` is not installed.
    """
    n_z = len(zones)
    n_c = len(catalog)
    if n_z == 0 or n_c == 0:
        raise ValueError("zones and catalog must be non-empty")

    # Precompute feasible (zone, option) mask under strict relative margin
    feas_mask: list[list[bool]] = []
    for z in zones:
        row = []
        for opt in catalog:
            denom = max(abs(opt.capacity), 1e-12)
            margin = (opt.capacity - z.demand) / denom
            row.append(margin >= rel_margin)
        feas_mask.append(row)

    # Check if any zone has zero feasible options in catalog
    for i, row in enumerate(feas_mask):
        if not any(row):
            return OptResult(
                feasible=False,
                best_cost=float("inf"),
                min_rel_margin=-1.0,
                worst_constraint=f"zone:{zones[i].zone_id}_no_feasible_catalog_option",
                best_params=None,
                evaluations=n_z * n_c,
                feasible_count=0,
                strategy=strategy,
            )

    chosen_idx: list[int] | None = None

    if _HAS_ORTOOLS and cp_model is not None:
        model = cp_model.CpModel()
        x = {}
        for i in range(n_z):
            for k in range(n_c):
                if feas_mask[i][k]:
                    x[(i, k)] = model.NewBoolVar(f"x_{i}_{k}")
            model.Add(sum(x[(i, k)] for k in range(n_c) if (i, k) in x) == 1)

        if max_distinct_types is not None and max_distinct_types < n_c:
            used = [model.NewBoolVar(f"used_{k}") for k in range(n_c)]
            for i in range(n_z):
                for k in range(n_c):
                    if (i, k) in x:
                        model.Add(x[(i, k)] <= used[k])
            model.Add(sum(used) <= max_distinct_types)

        # Scale costs to exact integers (micro-units) for CP-SAT objective
        scale = 10_000
        model.Minimize(
            sum(
                int(round(zones[i].quantity * catalog[k].unit_cost * scale)) * x[(i, k)]
                for (i, k) in x
            )
        )
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = time_limit_s
        solver.parameters.num_search_workers = 4
        status = solver.Solve(model)
        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            chosen_idx = [
                next(k for k in range(n_c) if (i, k) in x and solver.Value(x[(i, k)]) == 1)
                for i in range(n_z)
            ]
    else:
        # Exact stdlib fallback:
        # - If unconstrained cardinality: each zone independently picks cheapest feasible option (provably global optimal!)
        # - If max_distinct_types <= 3 and n_c <= 25: enumerate catalog subsets of size <= max_distinct_types (provably global optimal!)
        import itertools
        if max_distinct_types is None or max_distinct_types >= n_c:
            chosen_idx = [
                min((k for k in range(n_c) if feas_mask[i][k]), key=lambda k: catalog[k].unit_cost)
                for i in range(n_z)
            ]
        else:
            best_c = float("inf")
            k_max = min(max_distinct_types, n_c)
            for sub in itertools.combinations(range(n_c), k_max):
                ok = True
                cost_sub = 0.0
                assign_sub = []
                for i in range(n_z):
                    cands = [k for k in sub if feas_mask[i][k]]
                    if not cands:
                        ok = False
                        break
                    best_k = min(cands, key=lambda k: catalog[k].unit_cost)
                    assign_sub.append(best_k)
                    cost_sub += zones[i].quantity * catalog[best_k].unit_cost
                if ok and cost_sub < best_c:
                    best_c = cost_sub
                    chosen_idx = assign_sub

    if chosen_idx is None:
        return OptResult(False, float("inf"), -1.0, "cpsat_infeasible", None, 1, 0, strategy)

    # Re-verify through ConstraintSpec to guarantee exact G=1 margin reporting
    specs = [
        ConstraintSpec(
            name=f"cap:{zones[i].zone_id}",
            value=zones[i].demand,
            limit=catalog[chosen_idx[i]].capacity,
            op="<=",
            rel_margin=rel_margin,
        )
        for i in range(n_z)
    ]
    rep = evaluate_constraints(specs)
    total_cost = sum(zones[i].quantity * catalog[chosen_idx[i]].unit_cost for i in range(n_z))
    assignment = {zones[i].zone_id: catalog[chosen_idx[i]].option_id for i in range(n_z)}
    return OptResult(
        feasible=rep.feasible,
        best_cost=round(total_cost, 6),
        min_rel_margin=rep.min_rel_margin,
        worst_constraint=rep.worst_constraint,
        best_params=assignment,
        evaluations=n_z * n_c,
        feasible_count=1 if rep.feasible else 0,
        strategy=f"{strategy}_{'ortools' if _HAS_ORTOOLS else 'stdlib_exact'}",
    )


def solve_continuous_slsqp(
    bounds: Sequence[tuple[float, float]],
    eval_fn: Callable[[list[float]], tuple[float, Sequence[ConstraintSpec]]],
    n_starts: int = 12,
    strategy: str = "slsqp_multistart",
) -> OptResult:
    """Halton-seeded multi-start SLSQP with strict Feasible-First post-verification."""
    if not (_HAS_SCIPY and minimize is not None and np is not None):
        if halton_optimize_v10 is not None:
            return halton_optimize_v10(bounds, eval_fn, n_samples=max(128, n_starts * 16), strategy=f"{strategy}_halton_fallback")
        raise RuntimeError("Neither scipy nor wave6_opt_helper_v10_part1 is available")

    dim = len(bounds)
    best: OptResult | None = None
    evals = 0
    feas_cnt = 0

    def _check_and_update(x_vec: list[float]) -> None:
        nonlocal best, evals, feas_cnt
        x_clamped = [min(hi, max(lo, float(v))) for v, (lo, hi) in zip(x_vec, bounds)]
        cost, specs = eval_fn(x_clamped)
        rep = evaluate_constraints(specs)
        evals += 1
        if rep.feasible:
            feas_cnt += 1
        cand = OptResult(rep.feasible, float(cost), rep.min_rel_margin, rep.worst_constraint, x_clamped, evals, feas_cnt, strategy)
        if best is None:
            best = cand
        else:
            b_key = (0 if best.feasible else 1, best.best_cost if best.feasible else 1e9, -best.min_rel_margin)
            c_key = (0 if cand.feasible else 1, cand.best_cost if cand.feasible else 1e9, -cand.min_rel_margin)
            if c_key < b_key:
                best = cand

    for idx in range(1, n_starts + 1):
        u = halton_point(idx, dim)
        x0 = [lo + u[d] * (hi - lo) for d, (lo, hi) in enumerate(bounds)]
        _check_and_update(x0)

        def _obj(xv):
            c, _ = eval_fn(list(xv))
            return float(c)

        # Single smooth aggregate inequality: min_rel_margin - required_margin >= 0
        def _ineq(xv):
            _, specs = eval_fn(list(xv))
            if not specs:
                return 1.0
            margins = []
            for c in specs:
                d = max(abs(c.limit), c.abs_tol)
                m = ((c.limit - c.value) / d) if c.op == "<=" else ((c.value - c.limit) / d)
                margins.append(m - c.rel_margin)
            return float(min(margins))

        try:
            res = minimize(
                _obj,
                x0=np.array(x0, dtype=float),
                method="SLSQP",
                bounds=list(bounds),
                constraints=[{"type": "ineq", "fun": _ineq}],
                options={"maxiter": 80, "ftol": 1e-6},
            )
            _check_and_update(list(res.x))
        except Exception:
            continue

    assert best is not None
    best.evaluations = evals
    best.feasible_count = feas_cnt
    return best


def pareto_checkpoint_guard(
    candidate: OptResult,
    opt_json: str | pathlib.Path = "/tmp/memory/OPT_RESULT.json",
    rel_tol: float = 0.001,
) -> tuple[str, str]:
    """Zero-token Pareto rollback guard comparing candidate against saved OPT_RESULT.json.

    Returns `("COMMIT", reason)` or `("ROLLBACK", reason)`.
    """
    p = pathlib.Path(opt_json)
    if not p.is_file():
        return ("COMMIT", "no_prior_checkpoint")
    try:
        prev = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return ("COMMIT", "corrupt_prior_checkpoint")

    prev_feas = bool(prev.get("feasible", False))
    prev_cost = float(prev.get("best_cost", 1e30))

    if prev_feas and not candidate.feasible:
        return ("ROLLBACK", f"G_regression: candidate infeasible ({candidate.worst_constraint}) vs prior G=1")
    if prev_feas and candidate.feasible and candidate.best_cost > prev_cost * (1.0 + rel_tol):
        pct = (candidate.best_cost - prev_cost) / max(abs(prev_cost), 1e-12) * 100.0
        return ("ROLLBACK", f"Oprime_regression: cost +{pct:.2f}% ({candidate.best_cost:.4g} > {prev_cost:.4g})")
    return ("COMMIT", f"improved_or_equal ({candidate.best_cost:.4g} vs {prev_cost:.4g})")


# ---------------------------------------------------------------------------
# Self-Test Suite (--selftest)
# ---------------------------------------------------------------------------

def _run_selftest() -> None:
    # 1. Zoned roof deck / cable sizing with max_distinct_types=2
    zones = [
        ZoneItem("Z1", 110.0, 2000.0),
        ZoneItem("Z2", 145.0, 3000.0),
        ZoneItem("Z3", 250.0, 1500.0),
        ZoneItem("Z4", 390.0, 1000.0),
    ]
    cat = [
        CatalogOption("22ga_36/4", 160.0, 2.10),
        CatalogOption("20ga_36/4", 270.0, 2.65),
        CatalogOption("18ga_36/7", 420.0, 3.40),
    ]
    res_unif = solve_zoned_assignment_cpsat(zones, cat, rel_margin=0.01, max_distinct_types=1, strategy="Uniform")
    res_2z = solve_zoned_assignment_cpsat(zones, cat, rel_margin=0.01, max_distinct_types=2, strategy="Zoned2")
    res_free = solve_zoned_assignment_cpsat(zones, cat, rel_margin=0.01, max_distinct_types=None, strategy="ZonedFree")
    assert res_unif.feasible and res_2z.feasible and res_free.feasible
    assert res_free.best_cost < res_2z.best_cost < res_unif.best_cost, (res_free.best_cost, res_2z.best_cost, res_unif.best_cost)
    assert len(set(res_2z.best_params.values())) <= 2

    # 2. Pareto rollback guard rejects cost regression & G=0 regression
    tmp = pathlib.Path("/tmp/_v10_pareto_guard_test.json")
    tmp.write_text(json.dumps({"feasible": True, "best_cost": res_2z.best_cost}))
    dec1, _ = pareto_checkpoint_guard(res_unif, tmp)
    dec2, _ = pareto_checkpoint_guard(res_free, tmp)
    tmp.unlink(missing_ok=True)
    assert dec1 == "ROLLBACK" and dec2 == "COMMIT", (dec1, dec2)
    print(f"ALL WAVE 7 SELFTESTS PASSED (ortools={_HAS_ORTOOLS}, scipy={_HAS_SCIPY}, free={res_free.best_cost:.1f} < 2z={res_2z.best_cost:.1f} < unif={res_unif.best_cost:.1f}).")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _run_selftest()
    else:
        print("Use --selftest to run Wave 7 verification suite.")
