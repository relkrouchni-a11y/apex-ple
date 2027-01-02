# Copyright 2026 Mohamed Reda Elkrouchni
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Zero-Dependency Evolutionary & Grid Optimizer Helper for APEX-HERMES v12.0.

Inspired by AlphaEvolve, FunSearch, and MoMoA Researcher's standardized
Optimizer + append-only Research Logger: evaluates discrete/zoned engineering
candidates against strict hard-gate feasibility (G=1) first, then minimizes
cost/weight (or maximizes objective O') while logging every trial to
`/tmp/memory/EXP_LOG.md`.
"""

from __future__ import annotations

import itertools
import json
import pathlib
import random
from typing import Any, Callable

EXP_LOG_DEFAULT = pathlib.Path("/tmp/memory/EXP_LOG.md")


def _append_log(log_path: pathlib.Path, line: str) -> None:
  log_path.parent.mkdir(parents=True, exist_ok=True)
  if not log_path.exists():
    log_path.write_text("# APEX-HERMES Experiment Log (Append-Only)\n\n", encoding="utf-8")
  with log_path.open("a", encoding="utf-8") as fh:
    fh.write(line.rstrip() + "\n")


def grid_search(
    space: dict[str, list[Any]],
    eval_fn: Callable[[dict[str, Any]], tuple[bool, float, str]],
    *,
    minimize: bool = True,
    max_evals: int = 500,
    log_path: str | pathlib.Path = EXP_LOG_DEFAULT,
) -> dict[str, Any]:
  """Evaluates Cartesian combinations (bounded by `max_evals`) for G=1 & O'."""
  keys = list(space.keys())
  combos = itertools.product(*(space[k] for k in keys))
  best_feasible: dict[str, Any] | None = None
  best_obj: float | None = None
  evaluated = 0
  feasible_count = 0
  lp = pathlib.Path(log_path)

  for vals in combos:
    if evaluated >= max_evals:
      break
    cand = dict(zip(keys, vals))
    ok, obj, note = eval_fn(cand)
    evaluated += 1
    if ok:
      feasible_count += 1
      better = (
          best_obj is None
          or (obj < best_obj if minimize else obj > best_obj)
      )
      if better:
        best_obj = obj
        best_feasible = {"params": cand, "obj": obj, "note": note}
        _append_log(lp, f"- [GRID BEST G=1] obj={obj:.6g} params={json.dumps(cand)} | {note}")

  _append_log(lp, f"- [GRID SUMMARY] evaluated={evaluated} feasible={feasible_count} best={best_feasible}")
  return {
      "evaluated": evaluated,
      "feasible_count": feasible_count,
      "best": best_feasible,
  }


def evolve_discrete(
    init_candidates: list[dict[str, Any]],
    space: dict[str, list[Any]],
    eval_fn: Callable[[dict[str, Any]], tuple[bool, float, str]],
    *,
    minimize: bool = True,
    generations: int = 30,
    pop_size: int = 16,
    seed: int = 42,
    log_path: str | pathlib.Path = EXP_LOG_DEFAULT,
) -> dict[str, Any]:
  """AlphaEvolve/FunSearch-style discrete evolutionary search preserving G=1."""
  rng = random.Random(seed)
  keys = list(space.keys())
  lp = pathlib.Path(log_path)
  seen: dict[str, tuple[bool, float, str, dict[str, Any]]] = {}

  def _eval_cached(c: dict[str, Any]) -> tuple[bool, float, str]:
    key = json.dumps(c, sort_keys=True)
    if key not in seen:
      ok, obj, note = eval_fn(c)
      seen[key] = (ok, float(obj), note, dict(c))
    ok, obj, note, _ = seen[key]
    return ok, obj, note

  pop = [dict(c) for c in init_candidates]
  while len(pop) < pop_size:
    pop.append({k: rng.choice(space[k]) for k in keys})

  best_feasible: dict[str, Any] | None = None
  best_obj: float | None = None

  for gen in range(generations):
    scored: list[tuple[bool, float, dict[str, Any], str]] = []
    for c in pop:
      ok, obj, note = _eval_cached(c)
      scored.append((ok, obj, c, note))
      if ok:
        better = best_obj is None or (obj < best_obj if minimize else obj > best_obj)
        if better:
          best_obj = obj
          best_feasible = {"params": dict(c), "obj": obj, "note": note, "gen": gen}
          _append_log(lp, f"- [EVOLVE gen={gen} G=1] obj={obj:.6g} params={json.dumps(c)} | {note}")

    scored.sort(key=lambda x: (0 if x[0] else 1, x[1] if minimize else -x[1]))
    elites = [s[2] for s in scored[: max(2, pop_size // 4)]]
    next_pop = [dict(e) for e in elites]
    while len(next_pop) < pop_size:
      parent = dict(rng.choice(elites))
      n_mut = rng.randint(1, max(1, len(keys) // 2))
      for k in rng.sample(keys, n_mut):
        parent[k] = rng.choice(space[k])
      next_pop.append(parent)
    pop = next_pop

  _append_log(lp, f"- [EVOLVE SUMMARY] unique_evals={len(seen)} best={best_feasible}")
  return {
      "unique_evals": len(seen),
      "best": best_feasible,
  }


def _van_der_corput(index: int, base: int) -> float:
  f = 1.0
  r = 0.0
  i = index
  while i > 0:
    f /= base
    r += f * (i % base)
    i //= base
  return r


def halton_optimize(
    bounds: dict[str, tuple[float, float]],
    eval_fn: Callable[[dict[str, float]], tuple[bool, float, float, str]],
    *,
    n_samples: int = 2000,
    safety_margin: float = 0.005,
    refine_iters: int = 4,
    minimize: bool = True,
    log_path: str | pathlib.Path = EXP_LOG_DEFAULT,
) -> dict[str, Any]:
  """Zero-dependency Halton QMC feasibility mapper + local coordinate refinement.

  `eval_fn(params)` returns `(is_valid, margin, objective, note)` where
  `margin >= safety_margin` absorbs floating-point rounding near G=1 boundaries.
  """
  primes = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53)
  keys = list(bounds.keys())
  lp = pathlib.Path(log_path)
  best: dict[str, Any] | None = None
  best_obj: float | None = None
  feasible_count = 0

  def _record(cand: dict[str, float], ok: bool, margin: float, obj: float, note: str, tag: str) -> bool:
    nonlocal best, best_obj, feasible_count
    if not ok or margin < safety_margin:
      return False
    feasible_count += 1
    better = best_obj is None or (obj < best_obj if minimize else obj > best_obj)
    if better:
      best_obj = obj
      best = {"params": dict(cand), "obj": obj, "margin": margin, "note": note}
      _append_log(lp, f"- [{tag} G=1 m={margin:.4f}] obj={obj:.6g} params={json.dumps(cand)} | {note}")
      return True
    return False

  for idx in range(1, n_samples + 1):
    cand = {
        k: bounds[k][0] + _van_der_corput(idx, primes[d % len(primes)]) * (bounds[k][1] - bounds[k][0])
        for d, k in enumerate(keys)
    }
    ok, margin, obj, note = eval_fn(cand)
    _record(cand, ok, margin, obj, note, "HALTON")

  if best is not None:
    step_frac = 0.05
    for r_i in range(refine_iters):
      cur = dict(best["params"])
      improved = False
      for k in keys:
        lo, hi = bounds[k]
        span = (hi - lo) * step_frac
        for sign in (-1.0, 1.0):
          trial = dict(cur)
          trial[k] = min(hi, max(lo, cur[k] + sign * span))
          ok, margin, obj, note = eval_fn(trial)
          if _record(trial, ok, margin, obj, note, f"REFINE{r_i}"):
            cur = trial
            improved = True
      if not improved:
        step_frac *= 0.4

  _append_log(lp, f"- [HALTON SUMMARY] samples={n_samples} feasible={feasible_count} best={best}")
  return {"samples": n_samples, "feasible_count": feasible_count, "best": best}


def evolve_priority_fn(
    candidates: list[Any],
    check_and_cost_fn: Callable[[list[Any]], tuple[bool, float, str]],
    feature_fn: Callable[[Any], list[float]],
    *,
    n_weights: int = 80,
    seed: int = 7,
    minimize: bool = True,
    log_path: str | pathlib.Path = EXP_LOG_DEFAULT,
) -> dict[str, Any]:
  """FunSearch-style linear priority-rule search over discrete engineering candidates.

  Tests weighted priority orderings on CPU (0 LLM tokens) and keeps the
  lowest-cost feasible ordering.
  """
  if not candidates:
    return {"evaluated": 0, "best": None}
  rng = random.Random(seed)
  dim = len(feature_fn(candidates[0]))
  lp = pathlib.Path(log_path)
  best: dict[str, Any] | None = None
  best_obj: float | None = None
  feats = [(c, feature_fn(c)) for c in candidates]
  evaluated = 0
  seen: set[tuple[Any, ...]] = set()

  for i in range(n_weights):
    w = [1.0 if j == i else 0.0 for j in range(dim)] if i < dim else [rng.uniform(-1.0, 1.0) for _ in range(dim)]
    ordered = [c for c, _ in sorted(feats, key=lambda cf: sum(a * b for a, b in zip(w, cf[1])))]
    key = tuple(repr(x) for x in ordered)
    if key in seen:
      continue
    seen.add(key)
    ok, obj, note = check_and_cost_fn(ordered)
    evaluated += 1
    if ok and (best_obj is None or (obj < best_obj if minimize else obj > best_obj)):
      best_obj = obj
      best = {"weights": [round(x, 4) for x in w], "obj": obj, "note": note, "order": ordered}
      _append_log(lp, f"- [FUNSEARCH G=1] obj={obj:.6g} w={best['weights']} | {note}")

  _append_log(lp, f"- [FUNSEARCH SUMMARY] evaluated={evaluated} best_obj={best_obj}")
  return {"evaluated": evaluated, "best": best}


