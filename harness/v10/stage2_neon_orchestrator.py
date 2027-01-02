#!/usr/bin/env python3
"""APEX-HERMES v10 (Wave 13) — Stage 2 `gemini-4-neon` Pareto Orchestrator & Discipline Micro-Skills.

Zero-dependency (Python 3.14-safe) integration layer connecting `serve.py` v10
(Waves 2-3), `gate_verifier.py` v10 (Waves 4-5), `opt_helper.py` v10 (Waves 6-7),
the 4 domain toolboxes (Waves 8-11), and the Pareto cost/cache controller (Wave 12).

Provides:
1. `classify_ple_task(prompt_text, files)`: zero-token discipline router
   (`MEP_MECHANICAL`, `STRUCTURAL`, `ELECTRICAL_SOLAR`, `CIVIL_BIM`, `GENERAL_ENG`).
2. `build_discipline_micro_skill(discipline)`: compact (~200-token) micro-skill
   injected into the FIRST user message (never mutating static `system_prompt`,
   preserving 95%+ implicit prompt caching on `google-cloud/gemini-4-neon`).
3. `Stage2Orchestrator`: deterministic 4-phase state machine enforcing:
   - `model_api: google-cloud/gemini-4-neon` & `APEX_ENABLE_REDTEAM: "1"`
   - Red-Team execution even when `not gate_ok` (Wave 2 fix)
   - `pareto_checkpoint_guard` rollback protection on every Red-Team edit (Wave 7)
   - 75s wall-clock wrap-up guarantee (Wave 12).

Run self-tests locally:
    python3 wave13_stage2_neon_orchestrator_v10.py --selftest
"""
from __future__ import annotations

import dataclasses
import pathlib
import sys
from typing import Any, Sequence

_HERE = pathlib.Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

try:
    from wave12_pareto_gemini4_neon_controller import (
        NeonCostTracker,
        ensure_cacheable_prefix,
        select_turn_budget,
        should_wrap_up,
    )
except Exception:
    NeonCostTracker = None  # type: ignore[assignment]
    ensure_cacheable_prefix = None  # type: ignore[assignment]
    select_turn_budget = None  # type: ignore[assignment]
    should_wrap_up = None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# 1. Zero-Token Engineering Discipline Classifier
# ---------------------------------------------------------------------------

_DISCIPLINE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "MEP_MECHANICAL": (
        "chilled water", "chw", "busway", "sprinkler", "mep", "data hall", "routing",
        "clash", "clearance", "darcy", "flush", "cooling", "heat rejection", "hvac",
        "fds", "les", "fire", "gci", "mesh resolution", "nureg",
    ),
    "STRUCTURAL": (
        "aisc", "asce", "w-shape", "steel", "beam", "column", "roof deck", "diaphragm",
        "seismic", "wind", "lrfd", "asd", "deflection", "eor", "frame extension", "joist",
    ),
    "ELECTRICAL_SOLAR": (
        "nec", "310.16", "ampacity", "voltage drop", "conduit", "cable", "feeder",
        "division 26", "medium voltage", "mv ", "13.8", "solar", "der", "ieee 1547",
        "ul 1741", "witness test", "pto", "backfeed", "fast track", "takeoff", "pdu", "rpp",
    ),
    "CIVIL_BIM": (
        "ifc", "ifc4", "site model", "grading", "cut/fill", "earthwork", "footing",
        "settlement", "consolidation", "meyerhof", "shoring", "rankine", "excavation",
        "geotech", "spillway", "compaction", "engineer's estimate", "bid tab",
    ),
}


def classify_ple_task(prompt_text: str, workspace_files: Sequence[str] = ()) -> str:
    """Routes any PLE task to its governing discipline using zero LLM tokens."""
    low = prompt_text.lower()
    files_low = " ".join(str(f).lower() for f in workspace_files)
    blob = f"{low} {files_low}"

    scores: dict[str, int] = {}
    for disc, kws in _DISCIPLINE_KEYWORDS.items():
        scores[disc] = sum(1 for kw in kws if kw in blob)
    # Strong extension signals
    if ".ifc" in files_low:
        scores["CIVIL_BIM"] += 2
        if "mep" in blob or "chw" in blob or "busway" in blob:
            scores["MEP_MECHANICAL"] += 3
    if ".dxf" in files_low and ("pdu" in blob or "takeoff" in blob or "receptacle" in blob):
        scores["ELECTRICAL_SOLAR"] += 2

    best_disc, best_score = max(scores.items(), key=lambda kv: kv[1])
    return best_disc if best_score > 0 else "GENERAL_ENG"


# ---------------------------------------------------------------------------
# 2. Compact Cache-Friendly Discipline Micro-Skills (Injected in User Turn 1)
# ---------------------------------------------------------------------------

_MICRO_SKILLS: dict[str, str] = {
    "MEP_MECHANICAL": (
        "[APEX v10 MICRO-SKILL: MEP/MECHANICAL]\n"
        "- 3D Routing: ALWAYS use `route_mep_3d_hanan()` + `check_3d_clearance_v2()` (0 clashes by construction); NEVER hand-craft voxel paths.\n"
        "- Hydronics/Fire: use `hydronic_darcy_weisbach_v10()`, `flush_velocity_check()`, and `les_fire_convergence_audit()` (D*/dx + Roache GCI).\n"
        "- IFC4 export: use `Ifc4Writer` with consistent `Pset_DCM_*` casing; run `gate_verifier.py` before finishing."
    ),
    "STRUCTURAL": (
        "[APEX v10 MICRO-SKILL: STRUCTURAL]\n"
        "- Steel sizing: load `/opt/harness/data/aisc-shapes.csv` via `load_aisc_shapes()` + `select_lightest_wshape()` (1.5% safety margin, DCR <= 0.985).\n"
        "- Roof deck / zoning: compare Uniform vs. Zoned via `optimize_roof_deck_zoning()` + `solve_zoned_assignment_cpsat()` to maximize O'.\n"
        "- EOR comments: verify 100% ID closure & non-empty sheet/calc refs via `verify_eor_comment_matrix()`."
    ),
    "ELECTRICAL_SOLAR": (
        "[APEX v10 MICRO-SKILL: ELECTRICAL/SOLAR]\n"
        "- LV/MV feeders: NEVER guess NEC tables; use `size_lv_cable_tco()` (NEC 310.16, Ch.9 T4/T5/T9, 1.25x continuous, <=3% VD, <=40% fill, min TCO) & `mv_conveyance_study_v10()`.\n"
        "- DER/Solar: verify Fast Track 15%, stiffness >= 20, UL 1741 SB, and REJECT any `/Superseded/` CEL via `verify_der_interconnection_checklist()`.\n"
        "- Device takeoff: reconcile drawing sums vs. Excel schedule via `audit_device_takeoff_consistency()`."
    ),
    "CIVIL_BIM": (
        "[APEX v10 MICRO-SKILL: CIVIL/GEOTECH/IFC4]\n"
        "- IFC4 STEP: ALWAYS emit `.ifc` via pure-Python `Ifc4Writer` (valid 22-char base64 GlobalIds, monotonic `#id=`, SI units); verify 0 findings in `validate_ifc4_step()`.\n"
        "- Geotech/Civil: use `footing_bearing_and_settlement()`, `shoring_rankine_stability()`, `earthwork_cut_fill_balance()`, and `audit_engineers_estimate()`.\n"
        "- Optimization: log best feasible candidate in `/tmp/memory/OPT_RESULT.json` (1-2% safety margin)."
    ),
    "GENERAL_ENG": (
        "[APEX v10 MICRO-SKILL: GENERAL ENGINEERING]\n"
        "- Authority: read `revgraph` first; reject `/Superseded/` or older revisions.\n"
        "- Feasible-First O': run `opt_helper` v10 with 1-2% relative safety margin and save `/tmp/memory/OPT_RESULT.json`.\n"
        "- Verification: run `gate_verifier.py` (0 CRITICAL/MAJOR, cached XLSX values, non-empty ZIP/PDF/DXF/IFC)."
    ),
}


def build_discipline_micro_skill(discipline: str) -> str:
    """Returns compact micro-skill text to append to User Turn 1 (keeps system_prompt 100% static)."""
    return _MICRO_SKILLS.get(discipline, _MICRO_SKILLS["GENERAL_ENG"])


# ---------------------------------------------------------------------------
# 3. Stage 2 Pareto 4-Phase State Machine
# ---------------------------------------------------------------------------

@dataclasses.dataclass
class OrchestratorState:
    discipline: str
    phase: str = "discovery"
    repair_rounds: int = 0
    max_repair_rounds: int = 2
    redteam_done: bool = False
    gate_ok: bool = False
    has_opt_result: bool = False


class Stage2Orchestrator:
    """Deterministic Stage 2 phase transition controller for `google-cloud/gemini-4-neon`."""

    def __init__(self, prompt_text: str, workspace_files: Sequence[str] = (), system_prompt: str = ""):
        self.discipline = classify_ple_task(prompt_text, workspace_files)
        self.micro_skill = build_discipline_micro_skill(self.discipline)
        self.static_system_prompt = (
            ensure_cacheable_prefix(system_prompt)[0] if ensure_cacheable_prefix else system_prompt
        )
        self.state = OrchestratorState(discipline=self.discipline)
        self.tracker = NeonCostTracker() if NeonCostTracker else None

    def next_action(self, remaining_wall_s: float) -> dict[str, Any]:
        """Computes the next phase + `gemini-4-neon` effort/token budget."""
        if should_wrap_up and should_wrap_up(remaining_wall_s):
            self.state.phase = "wrap_up"
        elif self.state.phase == "discovery":
            pass  # caller advances to "main" after Turn 1
        elif self.state.phase == "main":
            pass  # caller runs gate_verifier.py when agent signals completion
        elif self.state.phase == "repair" and (self.state.gate_ok or self.state.repair_rounds >= self.state.max_repair_rounds):
            self.state.phase = "redteam" if not self.state.redteam_done else "done"
        elif self.state.phase == "redteam" and self.state.redteam_done:
            self.state.phase = "done"

        if select_turn_budget is not None and self.state.phase != "done":
            tb = select_turn_budget(
                self.state.phase,
                gate_ok=self.state.gate_ok,
                remaining_wall_s=remaining_wall_s,
                tracker=self.tracker,
                has_opt_result=self.state.has_opt_result,
            )
            return {
                "phase": tb.phase,
                "reasoning_effort": tb.reasoning_effort,
                "max_output_tokens": tb.max_output_tokens,
                "allow_redteam": tb.allow_redteam,
                "discipline": self.discipline,
                "note": tb.note,
            }
        return {"phase": self.state.phase, "discipline": self.discipline}

    def on_gate_result(self, gate_ok: bool, has_opt_result: bool) -> str:
        """Handles `gate_verifier.py` outcome and guarantees Red-Team runs even if `not gate_ok`."""
        self.state.gate_ok = gate_ok
        self.state.has_opt_result = has_opt_result
        if not gate_ok and self.state.repair_rounds < self.state.max_repair_rounds:
            self.state.repair_rounds += 1
            self.state.phase = "repair"
            return "repair"
        if not self.state.redteam_done:
            self.state.phase = "redteam"
            return "redteam"
        self.state.phase = "done"
        return "done"


# ---------------------------------------------------------------------------
# Self-Test Suite (--selftest)
# ---------------------------------------------------------------------------

def _run_selftest() -> None:
    assert classify_ple_task("Route chilled water and busway in data hall", ["hall.ifc"]) == "MEP_MECHANICAL"
    assert classify_ple_task("Size AISC W-shape steel roof deck diaphragm", ["roof.xlsx"]) == "STRUCTURAL"
    assert classify_ple_task("NEC 310.16 LV cable sizing and solar IEEE 1547 PTO", []) == "ELECTRICAL_SOLAR"
    assert classify_ple_task("Create IFC4 site model with cut/fill grading and footing settlement", ["site.ifc"]) == "CIVIL_BIM"

    orch = Stage2Orchestrator("Create IFC4 site model", ["site.ifc"], "APEX-HERMES 2026-12-24T02:53:18-05:00")
    assert "2026-12-24" not in orch.static_system_prompt
    assert "Ifc4Writer" in orch.micro_skill

    # Simulate: gate fails twice -> repair rounds 1 & 2 -> STILL transitions to redteam (Wave 2 fix!)
    assert orch.on_gate_result(False, False) == "repair"
    assert orch.on_gate_result(False, False) == "repair"
    assert orch.on_gate_result(False, True) == "redteam"
    act = orch.next_action(remaining_wall_s=240.0)
    assert act["phase"] == "redteam" and act.get("allow_redteam", True) is True, act
    print(f"ALL WAVE 13 SELFTESTS PASSED (discipline={orch.discipline}, redteam_on_fail=VERIFIED).")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _run_selftest()
    else:
        print("Use --selftest to run Wave 13 verification suite.")
