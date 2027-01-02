"""APEX-HERMES v10.2 — SSOT Provenance, CDG Upstream Repair, Passage Coverage & BAVT Controller.

Distills 5 newly verified 2025-2026 non-Kaggle breakthroughs into deterministic,
pure-Python guards for Physical-Engineering's Last Exam (PLE) Stage 2 on
google-cloud/gemini-4-neon (APEX_ENABLE_REDTEAM="1"):

1. PassageCoverageContractExtractor (AgenTest arXiv:2610.28116v1 + REAgent arXiv:2604.06861v1):
   Splits multi-page RFPs into numbered spans, enforces verbatim quote grounding and
   strict REQ-NNN IDs, flags every uncited span, and gates on RAS == 1.0.
2. SsotDesignStateGraph (DSG arXiv:2507.08619v2 + IfcGym arXiv:2611.22307v1 + KIR arXiv:2609.14578v1):
   Single-Source-of-Truth numeric provenance graph with built-in SI/Imperial unit
   conversion guard + cross-artifact round-trip parity reconciler (XLSX/IFC4/DXF/PDF)
   using KIR tri-state verdicts (PASS / FAIL / UNWITNESSED).
3. CdgUpstreamRepairOrderer (AeroTherm-GPT arXiv:2604.01738v1 + VERGE arXiv:2601.20055v3):
   5-gate upstream-priority Constraint Dependency Graph (UNIT -> PHYSICS -> NUMERICAL ->
   EXECUTION -> AUDIT) + greedy Minimal Correction Subset (MCS) repair targeting.
4. BavtBudgetController (BAVT arXiv:2603.12634v1 + CoRefine arXiv:2602.08948v1):
   Parameter-free budget-conditioned exponent alpha_t = 1 / r_t, preemptive backstop at
   r_remaining <= 0.20, and anti-early-overconfidence guard (no pruning before 30% progress).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. PassageCoverageContractExtractor (AgenTest + REAgent)
# ---------------------------------------------------------------------------
REQ_ID_RE = re.compile(r"^REQ-\d{3}$")


@dataclass(frozen=True)
class RequirementContract:
    req_id: str
    span_id: str
    verbatim_quote: str
    category: str  # artifact | sheet_tab | unit | tolerance | code_edition | constraint
    expected_unit: Optional[str] = None
    lower_bound: Optional[float] = None
    upper_bound: Optional[float] = None


class PassageCoverageContractExtractor:
    """Enforces 100% RFP passage coverage, verbatim quote grounding, and strict REQ-NNN IDs."""

    @staticmethod
    def segment_rfp(rfp_text: str) -> Dict[str, str]:
        lines = [ln.strip() for ln in rfp_text.splitlines() if ln.strip()]
        return {f"SPAN-{i+1:03d}": ln for i, ln in enumerate(lines)}

    @staticmethod
    def audit_coverage(
        rfp_spans: Dict[str, str],
        contracts: Sequence[RequirementContract],
    ) -> Dict[str, Any]:
        errors: List[str] = []
        cited_spans = set()
        seen_ids = set()

        for c in contracts:
            if not REQ_ID_RE.match(c.req_id):
                errors.append(f"ID_DRIFT:{c.req_id}")
            if c.req_id in seen_ids:
                errors.append(f"DUPLICATE_ID:{c.req_id}")
            seen_ids.add(c.req_id)

            if c.span_id not in rfp_spans:
                errors.append(f"UNKNOWN_SPAN:{c.req_id}:{c.span_id}")
                continue
            if c.verbatim_quote not in rfp_spans[c.span_id]:
                errors.append(f"UNGROUNDED_QUOTE:{c.req_id}:{c.span_id}")
                continue
            cited_spans.add(c.span_id)

        uncited = [sid for sid in rfp_spans if sid not in cited_spans]
        coverage = len(cited_spans) / max(1, len(rfp_spans))
        ras = 1.0 if (not errors and not uncited) else round(
            max(0.0, (len(contracts) - len(errors)) / max(1, len(contracts) + len(uncited))), 4
        )
        return {
            "pass": bool(not errors and not uncited),
            "ras": ras,
            "coverage_ratio": round(coverage, 4),
            "uncited_spans": uncited,
            "errors": errors,
        }


# ---------------------------------------------------------------------------
# 2. SsotDesignStateGraph + Unit Guard + Cross-Artifact Parity (DSG + IfcGym + KIR)
# ---------------------------------------------------------------------------
# Exact conversion factors to SI base units: (si_unit, multiplier)
UNIT_TO_SI: Dict[str, Tuple[str, float]] = {
    "m": ("m", 1.0),
    "mm": ("m", 1e-3),
    "cm": ("m", 1e-2),
    "ft": ("m", 0.3048),
    "in": ("m", 0.0254),
    "m2": ("m2", 1.0),
    "ft2": ("m2", 0.09290304),
    "N": ("N", 1.0),
    "kN": ("N", 1e3),
    "lbf": ("N", 4.4482216152605),
    "kip": ("N", 4448.2216152605),
    "Pa": ("Pa", 1.0),
    "kPa": ("Pa", 1e3),
    "MPa": ("Pa", 1e6),
    "psi": ("Pa", 6894.757293168),
    "ksi": ("Pa", 6894757.293168),
    "W": ("W", 1.0),
    "kW": ("W", 1e3),
    "BTU/hr": ("W", 0.29307107),
    "W/(m*K)": ("W/(m*K)", 1.0),
    "W/(cm*K)": ("W/(m*K)", 100.0),
    "count": ("count", 1.0),
    "pct": ("pct", 1.0),
}


@dataclass(frozen=True)
class ProvenancedScalar:
    key: str
    value: float
    unit: str
    si_value: float
    si_unit: str
    formula_id: str
    req_ids: Tuple[str, ...]
    kind: str = "quantity"  # quantity (2%) | area (1%) | coord (0.02m) | count (exact)


class SsotDesignStateGraph:
    """Single-Source-of-Truth numeric provenance graph with cross-artifact parity audit."""

    def __init__(self) -> None:
        self._scalars: Dict[str, ProvenancedScalar] = {}

    def register(
        self,
        key: str,
        value: float,
        unit: str,
        formula_id: str,
        req_ids: Sequence[str],
        kind: str = "quantity",
    ) -> ProvenancedScalar:
        if unit not in UNIT_TO_SI:
            raise ValueError(f"UNSUPPORTED_UNIT:{unit}")
        if not math.isfinite(value):
            raise ValueError(f"NON_FINITE_VALUE:{key}={value}")
        si_unit, mult = UNIT_TO_SI[unit]
        scalar = ProvenancedScalar(
            key=key,
            value=float(value),
            unit=unit,
            si_value=float(value) * mult,
            si_unit=si_unit,
            formula_id=formula_id,
            req_ids=tuple(req_ids),
            kind=kind,
        )
        self._scalars[key] = scalar
        return scalar

    def digest(self) -> str:
        payload = {k: asdict(v) for k, v in sorted(self._scalars.items())}
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]

    def reconcile_artifact(
        self,
        artifact_name: str,
        observed_values: Dict[str, Tuple[float, str]],
    ) -> Dict[str, Any]:
        """KIR tri-state reconciliation (PASS / FAIL / UNWITNESSED) with IfcGym tolerances."""
        verdicts: Dict[str, Dict[str, Any]] = {}
        failed = 0
        unwitnessed = 0

        for key, expected in self._scalars.items():
            if key not in observed_values:
                verdicts[key] = {"status": "UNWITNESSED", "reason": "key_missing_in_artifact"}
                unwitnessed += 1
                continue

            obs_val, obs_unit = observed_values[key]
            if obs_unit not in UNIT_TO_SI:
                verdicts[key] = {"status": "FAIL", "reason": f"UNKNOWN_UNIT:{obs_unit}"}
                failed += 1
                continue
            obs_si_unit, mult = UNIT_TO_SI[obs_unit]
            if obs_si_unit != expected.si_unit:
                verdicts[key] = {
                    "status": "FAIL",
                    "reason": f"DIM_MISMATCH:{obs_si_unit}!=expected:{expected.si_unit}",
                }
                failed += 1
                continue

            obs_si = float(obs_val) * mult
            diff = abs(obs_si - expected.si_value)
            if expected.kind == "count":
                ok = diff == 0.0
            elif expected.kind == "coord":
                ok = diff <= 0.02  # IfcGym 0.02 m tolerance
            elif expected.kind == "area":
                ok = diff <= max(1e-6, 0.01 * abs(expected.si_value))  # 1%
            else:
                ok = diff <= max(1e-6, 0.02 * abs(expected.si_value))  # 2%

            if ok:
                verdicts[key] = {"status": "PASS", "diff_si": round(diff, 6)}
            else:
                verdicts[key] = {
                    "status": "FAIL",
                    "expected_si": round(expected.si_value, 6),
                    "observed_si": round(obs_si, 6),
                    "diff_si": round(diff, 6),
                }
                failed += 1

        return {
            "artifact": artifact_name,
            "state_digest": self.digest(),
            "pass": bool(failed == 0 and unwitnessed == 0),
            "failed": failed,
            "unwitnessed": unwitnessed,
            "verdicts": verdicts,
        }


# ---------------------------------------------------------------------------
# 3. CdgUpstreamRepairOrderer + Greedy MCS (AeroTherm-GPT + VERGE)
# ---------------------------------------------------------------------------
GATE_PRIORITY = {"UNIT": 0, "PHYSICS": 1, "NUMERICAL": 2, "EXECUTION": 3, "AUDIT": 4}


@dataclass(frozen=True)
class GateViolation:
    violation_id: str
    gate: str  # UNIT | PHYSICS | NUMERICAL | EXECUTION | AUDIT
    downstream_gain: float
    severity: float
    message: str


class CdgUpstreamRepairOrderer:
    """Orders failures by upstream CDG gate & downstream co-resolution gain, and computes
    a greedy Minimal Correction Subset (MCS) over mutable soft parameters."""

    @staticmethod
    def prioritize(violations: Sequence[GateViolation]) -> List[GateViolation]:
        return sorted(
            violations,
            key=lambda v: (GATE_PRIORITY.get(v.gate, 99), -(v.downstream_gain * v.severity), v.violation_id),
        )

    @staticmethod
    def greedy_mcs(
        soft_params: Sequence[Tuple[str, float]],  # (param_name, priority_weight_keep)
        is_feasible: Callable[[set[str]], bool],
    ) -> Dict[str, Any]:
        """Locks highest-weight parameters first; collects minimal subset to relax."""
        ordered = sorted(soft_params, key=lambda kv: -kv[1])
        locked: set[str] = set()
        mcs_to_relax: List[str] = []

        if not is_feasible(set()):
            return {"status": "HARD_INFEASIBLE", "mcs_to_relax": [], "locked": []}

        for name, _ in ordered:
            trial = locked | {name}
            if is_feasible(trial):
                locked = trial
            else:
                mcs_to_relax.append(name)

        return {
            "status": "SAT" if not mcs_to_relax else "REPAIRABLE",
            "mcs_to_relax": mcs_to_relax,
            "locked": sorted(locked),
        }


# ---------------------------------------------------------------------------
# 4. BavtBudgetController (BAVT + CoRefine Anti-Early-Overconfidence)
# ---------------------------------------------------------------------------
@dataclass
class BavtBudgetController:
    max_tools: int
    max_tokens: int
    tools_used: int = 0
    tokens_used: int = 0
    backstop_ratio: float = 0.20

    @property
    def remaining_ratio(self) -> float:
        r_tool = max(0.0, (self.max_tools - self.tools_used) / max(1, self.max_tools))
        r_tok = max(0.0, (self.max_tokens - self.tokens_used) / max(1, self.max_tokens))
        return max(1e-3, min(r_tool, r_tok))

    @property
    def progress_ratio(self) -> float:
        return 1.0 - self.remaining_ratio

    @property
    def alpha(self) -> float:
        return round(1.0 / self.remaining_ratio, 4)

    def can_prune_by_confidence(self) -> bool:
        """CoRefine paradox: wrong traces show HIGHER confidence in first 0-30% progress."""
        return self.progress_ratio >= 0.30

    def should_force_emit(self, has_verified_artifact: bool) -> bool:
        return (not has_verified_artifact) and (
            self.tools_used >= self.max_tools or self.remaining_ratio <= self.backstop_ratio
        )

    def select_branch(self, candidates: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        """Selects branch maximizing V(n)^alpha (smooth explore -> greedy exploit)."""
        a = self.alpha
        return max(candidates, key=lambda c: max(0.1, min(1.0, float(c["value"]))) ** a)


# ---------------------------------------------------------------------------
# Sabotage Self-Test Suite
# ---------------------------------------------------------------------------
def run_selftest() -> None:
    # 1) PassageCoverageContractExtractor: must catch uncited span & ID drift
    rfp = "Provide model.ifc in metres.\nInclude sheet 'Summary' in calc.xlsx.\nComply with ASCE 7-22."
    spans = PassageCoverageContractExtractor.segment_rfp(rfp)
    good_contracts = [
        RequirementContract("REQ-001", "SPAN-001", "model.ifc in metres", "artifact", "m"),
        RequirementContract("REQ-002", "SPAN-002", "sheet 'Summary'", "sheet_tab"),
        RequirementContract("REQ-003", "SPAN-003", "ASCE 7-22", "code_edition"),
    ]
    res_ok = PassageCoverageContractExtractor.audit_coverage(spans, good_contracts)
    assert res_ok["pass"] is True and res_ok["ras"] == 1.0, res_ok

    # Sabotage: drop SPAN-003 + drift ID to REQ01
    bad_contracts = [
        RequirementContract("REQ01", "SPAN-001", "model.ifc in metres", "artifact", "m"),
        RequirementContract("REQ-002", "SPAN-002", "hallucinated quote", "sheet_tab"),
    ]
    res_bad = PassageCoverageContractExtractor.audit_coverage(spans, bad_contracts)
    assert res_bad["pass"] is False and "SPAN-003" in res_bad["uncited_spans"]
    assert any("ID_DRIFT" in e for e in res_bad["errors"]) and any("UNGROUNDED_QUOTE" in e for e in res_bad["errors"])

    # 2) SsotDesignStateGraph: must reconcile mm vs m cleanly and catch 100x k-unit / missing key
    ssot = SsotDesignStateGraph()
    ssot.register("slab_area", 1800.0, "m2", "F_AREA", ["REQ-001"], kind="area")
    ssot.register("col_count", 24.0, "count", "F_CNT", ["REQ-001"], kind="count")
    ssot.register("k_wall", 21.5, "W/(m*K)", "F_THERM", ["REQ-003"], kind="quantity")

    reconciled_ok = ssot.reconcile_artifact(
        "calc.xlsx",
        {"slab_area": (1800.0, "m2"), "col_count": (24.0, "count"), "k_wall": (0.215, "W/(cm*K)")},
    )
    assert reconciled_ok["pass"] is True, reconciled_ok

    # Sabotage: omit col_count (UNWITNESSED) + 100x k_wall error (FAIL)
    reconciled_bad = ssot.reconcile_artifact(
        "model.ifc",
        {"slab_area": (1800.0, "m2"), "k_wall": (2150.0, "W/(m*K)")},
    )
    assert reconciled_bad["pass"] is False
    assert reconciled_bad["unwitnessed"] == 1 and reconciled_bad["failed"] == 1

    # 3) CdgUpstreamRepairOrderer + Greedy MCS
    ordered = CdgUpstreamRepairOrderer.prioritize(
        [
            GateViolation("V_NUM", "NUMERICAL", 1.2, 1.0, "Fourier Fo > 0.5"),
            GateViolation("V_UNIT", "UNIT", 2.9, 1.0, "W/cm*K transcribed as W/m*K"),
            GateViolation("V_AUDIT", "AUDIT", 0.5, 1.0, "Title block date"),
        ]
    )
    assert ordered[0].violation_id == "V_UNIT", ordered

    # Suppose keeping both beam_depth and slab_thick violates hard deflection; keeping beam_depth alone works
    mcs = CdgUpstreamRepairOrderer.greedy_mcs(
        [("beam_depth", 10.0), ("slab_thick", 3.0), ("paint_color", 1.0)],
        is_feasible=lambda locked: not ({"beam_depth", "slab_thick"}.issubset(locked)),
    )
    assert mcs["status"] == "REPAIRABLE" and mcs["mcs_to_relax"] == ["slab_thick"], mcs

    # 4) BavtBudgetController: early overconfidence guard + forced emit at <=20% remaining
    b = BavtBudgetController(max_tools=20, max_tokens=100_000, tools_used=2, tokens_used=10_000)
    assert b.can_prune_by_confidence() is False  # 10% progress < 30%
    b.tools_used = 17  # 15% remaining <= 20%
    assert b.can_prune_by_confidence() is True and b.should_force_emit(False) is True
    best = b.select_branch([{"id": "A", "value": 0.62}, {"id": "B", "value": 0.84}])
    assert best["id"] == "B"

    print(
        "ALL WAVE 17 SSOT+CDG+BAVT SELFTESTS PASSED "
        f"(digest={ssot.digest()}, cdg_top={ordered[0].gate}, mcs={mcs['mcs_to_relax']}, alpha={b.alpha})."
    )


if __name__ == "__main__":
    run_selftest()
