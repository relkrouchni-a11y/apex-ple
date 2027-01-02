#!/usr/bin/env python3
"""APEX-HERMES v10 (Wave 6) — Feasible-First Optimization Engine (Part 1: Stdlib Core).

Zero-dependency (Python 3.14-safe) core for `opt_helper.py` v10:
1. `ConstraintSpec` & `evaluate_constraints`: normalized relative safety margin
   `(limit - value) / max(|limit|, 1e-12) >= rel_margin` (default 1.0%), fixing
   absolute-margin scaling failures across `0.003` drift ratios and `1e6` loads.
2. Lexicographic Feasible-First ranking `(0 if G==1 else 1, cost_or_violation)` —
   an infeasible (`G=0`) candidate can NEVER beat a feasible (`G=1`) candidate,
   regardless of cost scale.
3. `halton_optimize_v10` (25-dim prime Halton + coordinate polish),
   `grid_search_v10`, and `evolve_discrete_v10` (elitism + 1-opt/2-opt discrete
   local descent).
4. `compare_strategies` (Uniform vs. Zoned comparator) + atomic writer for
   `/tmp/memory/OPT_RESULT.json` consumed by `serve.py` v10 Red-Team Pareto
   Rollback Guard.

Run self-tests locally:
    python3 wave6_opt_helper_v10_part1.py --selftest
"""
from __future__ import annotations

import dataclasses
import datetime
import itertools
import json
import math
import os
import pathlib
import random
import sys
from typing import Any, Callable, Sequence

_PRIMES = (
    2, 3, 5, 7, 11, 13, 17, 19, 23, 29,
    31, 37, 41, 43, 47, 53, 59, 61, 67, 71,
    73, 79, 83, 89, 97,
)


@dataclasses.dataclass
class ConstraintSpec:
    name: str
    value: float
    limit: float
    op: str = "<="           # "<=", ">=", or "=="
    rel_margin: float = 0.01  # 1.0% relative safety margin against rounding/model drift
    abs_tol: float = 1e-9     # Used for "==" or near-zero limits


@dataclasses.dataclass
class FeasibilityReport:
    feasible: bool
    min_rel_margin: float
    worst_constraint: str
    violation_sum: float
    details: dict[str, float]


@dataclasses.dataclass
class OptResult:
    feasible: bool
    best_cost: float
    min_rel_margin: float
    worst_constraint: str
    best_params: Any
    evaluations: int
    feasible_count: int
    strategy: str = "default"


def evaluate_constraints(constraints: Sequence[ConstraintSpec]) -> FeasibilityReport:
    """Evaluates all hard engineering gates using scale-invariant relative margins."""
    if not constraints:
        return FeasibilityReport(True, 1.0, "none", 0.0, {})

    feasible = True
    min_margin = float("inf")
    worst = ""
    viol_sum = 0.0
    details: dict[str, float] = {}

    for c in constraints:
        val, lim = float(c.value), float(c.limit)
        if not (math.isfinite(val) and math.isfinite(lim)):
            feasible = False
            viol_sum += 1e6
            details[c.name] = -1e6
            min_margin = min(min_margin, -1e6)
            worst = c.name
            continue

        denom = max(abs(lim), c.abs_tol)
        if c.op == "<=":
            # Positive margin means val <= lim; require margin >= rel_margin
            margin = (lim - val) / denom
            ok = margin >= c.rel_margin
            viol = max(0.0, c.rel_margin - margin)
        elif c.op == ">=":
            margin = (val - lim) / denom
            ok = margin >= c.rel_margin
            viol = max(0.0, c.rel_margin - margin)
        elif c.op == "==":
            err = abs(val - lim) / denom
            tol = max(c.rel_margin, c.abs_tol)
            margin = tol - err
            ok = err <= tol
            viol = max(0.0, err - tol)
        else:
            raise ValueError(f"Unsupported constraint op: {c.op!r}")

        details[c.name] = round(margin, 6)
        if not ok:
            feasible = False
            viol_sum += viol
        if margin < min_margin:
            min_margin = margin
            worst = c.name

    return FeasibilityReport(
        feasible=feasible,
        min_rel_margin=round(min_margin, 6),
        worst_constraint=worst,
        violation_sum=round(viol_sum, 8),
        details=details,
    )


def _rank_key(feasible: bool, cost: float, viol_sum: float, min_margin: float) -> tuple[int, float, float]:
    """Strict Feasible-First lexicographic key: G=1 ALWAYS beats G=0."""
    if not math.isfinite(cost):
        return (2, float("inf"), float("inf"))
    if feasible:
        return (0, cost, -min_margin)
    return (1, viol_sum, cost)


def _van_der_corput(index: int, base: int) -> float:
    f = 1.0
    r = 0.0
    i = index
    while i > 0:
        f /= base
        r += f * (i % base)
        i //= base
    return r


def halton_point(index: int, dim: int) -> list[float]:
    if dim > len(_PRIMES):
        raise ValueError(f"Halton supports up to {len(_PRIMES)} dims (got {dim})")
    return [_van_der_corput(index, _PRIMES[d]) for d in range(dim)]


def _eval_candidate(
    params: Any,
    eval_fn: Callable[[Any], tuple[float, Sequence[ConstraintSpec]]],
) -> tuple[float, FeasibilityReport]:
    cost, specs = eval_fn(params)
    rep = evaluate_constraints(specs)
    return float(cost), rep


def halton_optimize_v10(
    bounds: Sequence[tuple[float, float]],
    eval_fn: Callable[[list[float]], tuple[float, Sequence[ConstraintSpec]]],
    n_samples: int = 256,
    polish_steps: int = 40,
    strategy: str = "halton",
) -> OptResult:
    """Quasi-random Halton exploration + coordinate-descent polish under strict G=1."""
    dim = len(bounds)
    best_key = (3, float("inf"), float("inf"))
    best: OptResult | None = None
    top_feasible: list[tuple[float, list[float], FeasibilityReport]] = []
    evals = 0
    feas_cnt = 0

    for idx in range(1, n_samples + 1):
        u = halton_point(idx, dim)
        x = [lo + u[d] * (hi - lo) for d, (lo, hi) in enumerate(bounds)]
        cost, rep = _eval_candidate(x, eval_fn)
        evals += 1
        if rep.feasible:
            feas_cnt += 1
            top_feasible.append((cost, x, rep))
        key = _rank_key(rep.feasible, cost, rep.violation_sum, rep.min_rel_margin)
        if key < best_key:
            best_key = key
            best = OptResult(rep.feasible, cost, rep.min_rel_margin, rep.worst_constraint, list(x), evals, feas_cnt, strategy)

    # Coordinate-descent polish on top-3 feasible seeds (or best infeasible if none feasible)
    top_feasible.sort(key=lambda t: t[0])
    seeds = [t[1] for t in top_feasible[:3]] if top_feasible else ([best.best_params] if best else [])
    for seed in seeds:
        cur_x = list(seed)
        cur_cost, cur_rep = _eval_candidate(cur_x, eval_fn)
        cur_key = _rank_key(cur_rep.feasible, cur_cost, cur_rep.violation_sum, cur_rep.min_rel_margin)
        evals += 1
        step_frac = 0.08
        for _ in range(polish_steps):
            improved = False
            for d, (lo, hi) in enumerate(bounds):
                delta = (hi - lo) * step_frac
                for sign in (-1.0, 1.0):
                    cand = list(cur_x)
                    cand[d] = min(hi, max(lo, cand[d] + sign * delta))
                    if cand[d] == cur_x[d]:
                        continue
                    c_cost, c_rep = _eval_candidate(cand, eval_fn)
                    evals += 1
                    if c_rep.feasible:
                        feas_cnt += 1
                    c_key = _rank_key(c_rep.feasible, c_cost, c_rep.violation_sum, c_rep.min_rel_margin)
                    if c_key < cur_key:
                        cur_x, cur_cost, cur_rep, cur_key = cand, c_cost, c_rep, c_key
                        improved = True
                        if cur_key < best_key:
                            best_key = cur_key
                            best = OptResult(
                                cur_rep.feasible, cur_cost, cur_rep.min_rel_margin,
                                cur_rep.worst_constraint, list(cur_x), evals, feas_cnt, strategy,
                            )
            if not improved:
                step_frac *= 0.5
                if step_frac < 1e-4:
                    break

    assert best is not None
    best.evaluations = evals
    best.feasible_count = feas_cnt
    return best


def grid_search_v10(
    grid: dict[str, Sequence[Any]],
    eval_fn: Callable[[dict[str, Any]], tuple[float, Sequence[ConstraintSpec]]],
    strategy: str = "grid",
) -> OptResult:
    """Exhaustive discrete grid search with strict Feasible-First ranking."""
    keys = list(grid.keys())
    best_key = (3, float("inf"), float("inf"))
    best: OptResult | None = None
    evals = 0
    feas_cnt = 0

    for vals in itertools.product(*(grid[k] for k in keys)):
        params = dict(zip(keys, vals))
        cost, rep = _eval_candidate(params, eval_fn)
        evals += 1
        if rep.feasible:
            feas_cnt += 1
        key = _rank_key(rep.feasible, cost, rep.violation_sum, rep.min_rel_margin)
        if key < best_key:
            best_key = key
            best = OptResult(rep.feasible, cost, rep.min_rel_margin, rep.worst_constraint, params, evals, feas_cnt, strategy)

    assert best is not None
    best.evaluations = evals
    best.feasible_count = feas_cnt
    return best


def evolve_discrete_v10(
    choices: Sequence[Sequence[Any]],
    eval_fn: Callable[[list[Any]], tuple[float, Sequence[ConstraintSpec]]],
    pop_size: int = 40,
    generations: int = 35,
    seed: int = 42,
    strategy: str = "evolve_discrete",
) -> OptResult:
    """Discrete evolutionary optimizer + deterministic 1-opt local descent."""
    rng = random.Random(seed)
    n_vars = len(choices)
    evals = 0
    feas_cnt = 0
    cache: dict[tuple[Any, ...], tuple[float, FeasibilityReport]] = {}

    def _eval(vec: list[Any]) -> tuple[float, FeasibilityReport]:
        nonlocal evals, feas_cnt
        t = tuple(vec)
        if t in cache:
            return cache[t]
        cost, rep = _eval_candidate(vec, eval_fn)
        evals += 1
        if rep.feasible:
            feas_cnt += 1
        cache[t] = (cost, rep)
        return cost, rep

    pop = [[rng.choice(c) for c in choices] for _ in range(pop_size)]
    # Seed boundary extremes (lightest & heaviest catalog options)
    if pop_size >= 2:
        pop[0] = [c[0] for c in choices]
        pop[1] = [c[-1] for c in choices]

    for gen in range(generations):
        scored = []
        for ind in pop:
            cost, rep = _eval(ind)
            scored.append((_rank_key(rep.feasible, cost, rep.violation_sum, rep.min_rel_margin), cost, rep, ind))
        scored.sort(key=lambda x: x[0])
        elites = [list(x[3]) for x in scored[: max(4, pop_size // 5)]]
        mut_rate = max(0.08, 0.35 * (1.0 - gen / max(1, generations)))
        next_pop = list(elites)
        while len(next_pop) < pop_size:
            p1 = min(rng.sample(scored, k=min(4, len(scored))), key=lambda x: x[0])[3]
            p2 = min(rng.sample(scored, k=min(4, len(scored))), key=lambda x: x[0])[3]
            child = [p1[i] if rng.random() < 0.5 else p2[i] for i in range(n_vars)]
            for i in range(n_vars):
                if rng.random() < mut_rate:
                    child[i] = rng.choice(choices[i])
            next_pop.append(child)
        pop = next_pop

    # Final deterministic 1-opt descent from best individual
    scored = []
    for ind in pop:
        cost, rep = _eval(ind)
        scored.append((_rank_key(rep.feasible, cost, rep.violation_sum, rep.min_rel_margin), cost, rep, ind))
    scored.sort(key=lambda x: x[0])
    best_key, best_cost, best_rep, best_vec = scored[0]
    best_vec = list(best_vec)

    improved = True
    while improved:
        improved = False
        for i in range(n_vars):
            for opt in choices[i]:
                if opt == best_vec[i]:
                    continue
                cand = list(best_vec)
                cand[i] = opt
                c_cost, c_rep = _eval(cand)
                c_key = _rank_key(c_rep.feasible, c_cost, c_rep.violation_sum, c_rep.min_rel_margin)
                if c_key < best_key:
                    best_key, best_cost, best_rep, best_vec = c_key, c_cost, c_rep, cand
                    improved = True

    return OptResult(
        feasible=best_rep.feasible,
        best_cost=best_cost,
        min_rel_margin=best_rep.min_rel_margin,
        worst_constraint=best_rep.worst_constraint,
        best_params=best_vec,
        evaluations=evals,
        feasible_count=feas_cnt,
        strategy=strategy,
    )


def record_opt_result(
    result: OptResult,
    out_path: str | pathlib.Path = "/tmp/memory/OPT_RESULT.json",
    only_if_better: bool = True,
) -> dict[str, Any]:
    """Atomically writes `/tmp/memory/OPT_RESULT.json` for serve.py Pareto rollback."""
    p = pathlib.Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "feasible": result.feasible,
        "best_cost": result.best_cost,
        "min_rel_margin": result.min_rel_margin,
        "worst_constraint": result.worst_constraint,
        "strategy": result.strategy,
        "params": result.best_params,
        "evaluations": result.evaluations,
        "feasible_count": result.feasible_count,
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    if only_if_better and p.is_file():
        try:
            prev = json.loads(p.read_text(encoding="utf-8"))
            prev_key = _rank_key(bool(prev.get("feasible")), float(prev.get("best_cost", 1e30)), 1.0, float(prev.get("min_rel_margin", -1.0)))
            new_key = _rank_key(result.feasible, result.best_cost, 1.0, result.min_rel_margin)
            if prev_key < new_key:
                return prev
        except Exception:
            pass
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, p)
    return payload


def compare_strategies(
    results: Sequence[OptResult],
    dashboard_md: str | pathlib.Path | None = "/tmp/memory/DASHBOARD.md",
    opt_json: str | pathlib.Path | None = "/tmp/memory/OPT_RESULT.json",
) -> OptResult:
    """Selects the strict Feasible-First winner across strategies (e.g. Uniform vs Zoned)."""
    ranked = sorted(
        results,
        key=lambda r: _rank_key(r.feasible, r.best_cost, 1.0 if not r.feasible else 0.0, r.min_rel_margin),
    )
    winner = ranked[0]
    if dashboard_md is not None:
        dp = pathlib.Path(dashboard_md)
        dp.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            "\n### Strategy Comparison (Feasible-First O')\n",
            "| Strategy | Feasible (G=1) | Best Cost | Min Rel Margin | Worst Gate |\n",
            "| :--- | :---: | :---: | :---: | :--- |\n",
        ]
        for r in ranked:
            mark = "**YES**" if r.feasible else "NO (G=0)"
            lines.append(f"| {r.strategy} | {mark} | {r.best_cost:.4g} | {r.min_rel_margin*100:.2f}% | `{r.worst_constraint}` |\n")
        with dp.open("a", encoding="utf-8") as f:
            f.writelines(lines)
    if opt_json is not None:
        record_opt_result(winner, opt_json, only_if_better=True)
    return winner


# ---------------------------------------------------------------------------
# Self-Test Suite (--selftest)
# ---------------------------------------------------------------------------

def _run_selftest() -> None:
    # 1. Scale-invariant relative margin (tiny drift 0.003 vs huge load 10,000)
    r_ok = evaluate_constraints([
        ConstraintSpec("drift", 0.00290, 0.00300, "<=", rel_margin=0.01),
        ConstraintSpec("shear", 9850.0, 10000.0, "<=", rel_margin=0.01),
    ])
    assert r_ok.feasible is True and r_ok.min_rel_margin >= 0.01, r_ok

    r_fail = evaluate_constraints([
        ConstraintSpec("drift", 0.00299, 0.00300, "<=", rel_margin=0.01),
    ])
    assert r_fail.feasible is False, r_fail

    # 2. Halton + polish finds x* near lower feasible boundary with 1% margin
    res_h = halton_optimize_v10(
        bounds=[(0.0, 10.0), (0.0, 10.0)],
        eval_fn=lambda x: (2.0 * x[0] + 3.0 * x[1], [ConstraintSpec("cap", x[0] + x[1], 5.0, ">=", rel_margin=0.01)]),
        n_samples=128,
    )
    assert res_h.feasible and res_h.best_cost < 10.4, res_h

    # 3. Discrete evolutionary + 1-opt beats uniform on a 4-zone deck sizing problem
    demands = [120, 260, 410, 150]
    gages = [(22, 180, 1.0), (20, 300, 1.35), (18, 450, 1.80)]  # (ga, cap, $/sf)
    res_unif = grid_search_v10(
        {"g": gages},
        lambda p: (4 * p["g"][2], [ConstraintSpec(f"z{i}", d, p["g"][1], "<=", 0.01) for i, d in enumerate(demands)]),
        strategy="Uniform",
    )
    res_zoned = evolve_discrete_v10(
        [gages] * 4,
        lambda vec: (sum(g[2] for g in vec), [ConstraintSpec(f"z{i}", d, vec[i][1], "<=", 0.01) for i, d in enumerate(demands)]),
        strategy="Zoned",
    )
    assert res_unif.feasible and res_zoned.feasible and res_zoned.best_cost < res_unif.best_cost, (res_unif, res_zoned)
    winner = compare_strategies([res_unif, res_zoned], dashboard_md=None, opt_json="/tmp/_v10_opt_test.json")
    assert winner.strategy == "Zoned"
    pathlib.Path("/tmp/_v10_opt_test.json").unlink(missing_ok=True)
    print("ALL WAVE 6 SELFTESTS PASSED (Feasible-First, Rel-Margin, Halton, Evolve+1opt, Strategy Compare).")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _run_selftest()
    else:
        print("Use --selftest to run Wave 6 verification suite.")
