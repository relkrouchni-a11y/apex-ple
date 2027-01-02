"""APEX-HERMES v10.3 — Runtime Liveness, Anytime Clock/Cache Guard, Edition-Locked Code Tables & Report QA.

Distills 5 newly verified 2026 non-Kaggle breakthroughs into deterministic,
pure-Python guards for Physical-Engineering's Last Exam (PLE) Stage 2 on
google-cloud/gemini-4-neon (APEX_ENABLE_REDTEAM="1"):

1. LivenessGovernor (arXiv:2612.29384v1, Dec 2026):
   Progress-gated anti-thrashing / compaction-livelock breaker (>=64 unseen chars AND
   >=10% novel ratio, or unseen write-effect key; replies/compactions NEVER reset progress).
2. AnytimeClockAndCacheGuard (On the Clock arXiv:2610.10833v1 + Gemini 4 Caching Docs):
   Clamps shell timeouts to max(0, remaining - reserve), injects [TIME REMAINING] strictly
   in the volatile tool tail (blocking cache-busting timestamps in system prompt to protect
   Gemini 4's 95% implicit KV read discount), and enforces atomic best-so-far emission.
3. EditionLockedCodeTableGuard (ForgeLM arXiv:2612.29850v1 + BESD + LEGATO 2026):
   Pins exact code editions (ASCE 7-22, AISC 360-16, ASHRAE 90.1-2022, NEC 2023), fails
   closed on missing keys (open-world != compliant), and enforces tau <= 0.90 utilization.
4. DeterministicReportAndTableAuditor (FIND ACL 2026 + DeepPresenter arXiv:2602.22839v1):
   Catches placeholder/NaN leaks, broken Figure/Table/Section cross-refs, missing units in
   physical table headers, and table column-sum contradictions.
5. S2RegressionRollbackGate (arXiv:2607.01855v1, ASE 2026):
   Snapshots artifact bytes and automatically reverts whenever an edit drops passing checks.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. LivenessGovernor (arXiv:2612.29384v1 §6 / H.7.1)
# ---------------------------------------------------------------------------
class LivenessGovernor:
    """Stops compaction/tool livelocks without false-stopping genuine progress."""

    def __init__(self, patience_k: int = 3, drop_ratio: float = 0.60) -> None:
        self.k = int(patience_k)
        self.drop_ratio = float(drop_ratio)
        self.seen_call_ids: set[str] = set()
        self.seen_lines: set[str] = set()
        self.seen_writes: set[Tuple[str, str]] = set()
        self.epoch_e = 0
        self.last_progress_e = 0
        self.consec_comp_q = 0
        self.max_prompt_z = 0

    def _has_novel_progress(
        self,
        tool_results: Sequence[Dict[str, Any]],
        write_calls: Sequence[Dict[str, Any]],
    ) -> bool:
        progressed = False
        for tr in tool_results:
            cid = tr.get("call_id")
            if not cid or cid in self.seen_call_ids:
                continue
            self.seen_call_ids.add(str(cid))
            lines = [ln.strip() for ln in str(tr.get("text", "")).splitlines() if ln.strip()]
            total_chars = sum(len(ln) for ln in lines)
            novel_chars = sum(len(ln) for ln in lines if ln not in self.seen_lines)
            self.seen_lines.update(lines)
            if novel_chars >= 64 and total_chars > 0 and (novel_chars / total_chars) >= 0.10:
                progressed = True
        for wc in write_calls:
            key = (str(wc.get("name", "")), json.dumps(wc.get("args", {}), sort_keys=True))
            if key not in self.seen_writes:
                self.seen_writes.add(key)
                progressed = True
        return progressed

    def step(
        self,
        kind: str,  # "agent" | "comp" | "aux"
        prompt_tokens: int,
        tool_results: Sequence[Dict[str, Any]] = (),
        write_calls: Sequence[Dict[str, Any]] = (),
    ) -> str:
        if kind == "aux":
            return "allow"
        if kind == "comp":
            if self.consec_comp_q == 0:
                self.epoch_e += 1
            self.consec_comp_q += 1
            return "hard_stop" if self.consec_comp_q >= 3 * self.k else "allow"

        self.consec_comp_q = 0
        if self.max_prompt_z > 0 and prompt_tokens < self.drop_ratio * self.max_prompt_z:
            self.epoch_e += 1
        self.max_prompt_z = max(self.max_prompt_z, int(prompt_tokens))

        if self._has_novel_progress(tool_results, write_calls):
            self.last_progress_e = self.epoch_e
        if self.epoch_e - self.last_progress_e >= self.k:
            return "hard_stop"
        return "allow"


# ---------------------------------------------------------------------------
# 2. AnytimeClockAndCacheGuard (On the Clock + Gemini 4 Caching)
# ---------------------------------------------------------------------------
VOLATILE_PREFIX_RE = re.compile(
    r"(\[TIME REMAINING|20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}|session_id\s*=)", re.IGNORECASE
)


class AnytimeClockAndCacheGuard:
    """Protects Gemini 4's 95% implicit KV cache prefix while pushing Auto-Clock in tail."""

    def __init__(self, budget_s: float, reserve_s: float = 90.0) -> None:
        self.budget_s = float(budget_s)
        self.reserve_s = float(reserve_s)

    def clamped_timeout(self, elapsed_s: float) -> float:
        rem = max(0.0, self.budget_s - float(elapsed_s))
        return round(max(0.0, rem - self.reserve_s), 3)

    @staticmethod
    def build_cache_stable_payload(
        static_system_prompt: str,
        pinned_turns: Sequence[Dict[str, Any]],
        latest_tool_output: str,
        remaining_s: float,
        gen_time_s: float = 0.0,
    ) -> Dict[str, Any]:
        if VOLATILE_PREFIX_RE.search(static_system_prompt):
            raise ValueError("CACHE_BUST_SYSTEM_PROMPT: volatile clock/timestamp forbidden in system prompt")
        tail = (
            f"{latest_tool_output}\n"
            f"[TIME REMAINING: {max(0.0, remaining_s):.1f}s] [GEN TIME: {gen_time_s:.1f}s]"
        )
        return {
            "system_prefix_sha256": hashlib.sha256(static_system_prompt.encode("utf-8")).hexdigest()[:16],
            "pinned_turn_count": len(pinned_turns),
            "volatile_tail": tail,
        }


# ---------------------------------------------------------------------------
# 3. EditionLockedCodeTableGuard (ForgeLM + BESD + LEGATO)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class CodeTableEntry:
    standard: str
    edition: str
    table_id: str
    key: str
    value: float
    unit: str


class EditionLockedCodeTableGuard:
    """Prevents silent cross-edition mixing and enforces ForgeLM tau <= 0.90 utilization."""

    def __init__(self, pinned_editions: Dict[str, str], tau_margin: float = 0.90) -> None:
        self.pinned_editions = dict(pinned_editions)
        self.tau_margin = float(tau_margin)
        self._tables: Dict[Tuple[str, str, str, str], CodeTableEntry] = {}

    def register(self, entry: CodeTableEntry) -> None:
        self._tables[(entry.standard, entry.edition, entry.table_id, entry.key)] = entry

    def lookup(self, standard: str, edition: str, table_id: str, key: str) -> CodeTableEntry:
        expected_ed = self.pinned_editions.get(standard)
        if expected_ed is None:
            raise ValueError(f"UNPINNED_STANDARD:{standard}")
        if edition != expected_ed:
            raise ValueError(f"EDITION_MISMATCH:{standard} requested={edition} pinned={expected_ed}")
        k = (standard, edition, table_id, key)
        if k not in self._tables:
            raise KeyError(f"MISSING_TABLE_KEY:{k} (open-world: missing != compliant)")
        return self._tables[k]

    def check_utilization(self, dcr: float) -> Dict[str, Any]:
        dcr_f = float(dcr)
        return {
            "pass": dcr_f <= self.tau_margin,
            "dcr": round(dcr_f, 4),
            "tau_margin": self.tau_margin,
            "headroom": round(self.tau_margin - dcr_f, 4),
        }


# ---------------------------------------------------------------------------
# 4. DeterministicReportAndTableAuditor (FIND ACL 2026 + DeepPresenter)
# ---------------------------------------------------------------------------
PLACEHOLDER_RE = re.compile(
    r"\b(TBD|TODO|FIXME|N/A|XXX|nan|inf|-inf)\b|\[insert[^\]]*\]|\?\?", re.IGNORECASE
)
REF_DEF_RE = re.compile(r"^(Figure|Table|Section)\s+(\d+(?:\.\d+)*)\b", re.M)
REF_USE_RE = re.compile(r"\b(?:Fig\.|Figure|Table|Sec\.|Section)\s+(\d+(?:\.\d+)*)\b")
PHYS_HDR_RE = re.compile(
    r"\b(length|width|height|depth|mass|weight|force|load|stress|pressure|temp|power|voltage|current|flow|area)\b",
    re.IGNORECASE,
)
UNIT_BRACKET_RE = re.compile(
    r"[\[\(](?:mm|cm|m|m2|m3|ft|in|kg|lb|kip|N|kN|Pa|kPa|MPa|psi|ksi|W|kW|BTU/hr|V|A|%|deg|C|K)[\]\)]"
)


class DeterministicReportAndTableAuditor:
    """Catches placeholder leaks, broken cross-refs, missing header units, and sum drift."""

    @staticmethod
    def audit_report(
        report_text: str,
        tables: Sequence[Dict[str, Any]] = (),
        sum_rel_tol: float = 0.005,
    ) -> Dict[str, Any]:
        defects: List[Dict[str, Any]] = []

        for m in PLACEHOLDER_RE.finditer(report_text):
            defects.append({"code": "PLACEHOLDER_OR_NAN", "observed": m.group(0)})

        defs = {(m.group(1), m.group(2)) for m in REF_DEF_RE.finditer(report_text)}
        for m in REF_USE_RE.finditer(report_text):
            tok = m.group(0)
            kind = "Figure" if tok.startswith("Fig") else ("Section" if tok.startswith("Sec") else "Table")
            if (kind, m.group(1)) not in defs:
                defects.append({"code": "BROKEN_CROSS_REF", "observed": f"{kind} {m.group(1)}"})

        for tbl in tables:
            tname = tbl.get("name", "unnamed_table")
            for hdr in tbl.get("headers", ()):
                if PHYS_HDR_RE.search(hdr) and not UNIT_BRACKET_RE.search(hdr):
                    defects.append({"code": "MISSING_HEADER_UNIT", "table": tname, "header": hdr})
            for col_name, spec in tbl.get("sum_checks", {}).items():
                rows = [float(x) for x in spec["rows"]]
                declared = float(spec["declared_total"])
                actual = sum(rows)
                if abs(actual - declared) > max(1e-6, sum_rel_tol * max(1.0, abs(actual))):
                    defects.append(
                        {
                            "code": "TABLE_SUM_CONTRADICTION",
                            "table": tname,
                            "column": col_name,
                            "declared": declared,
                            "actual_sum": round(actual, 6),
                        }
                    )

        return {"pass": len(defects) == 0, "defect_count": len(defects), "defects": defects}


# ---------------------------------------------------------------------------
# 5. S2RegressionRollbackGate (arXiv:2607.01855v1, ASE 2026)
# ---------------------------------------------------------------------------
class S2RegressionRollbackGate:
    """Snapshots state before an edit and reverts automatically if passing checks drop."""

    @staticmethod
    def apply_guarded(
        state: Dict[str, bytes],
        edit_fn: Callable[[Dict[str, bytes]], None],
        eval_pass_count: Callable[[Dict[str, bytes]], int],
    ) -> Dict[str, Any]:
        snapshot = dict(state)
        pre_pass = eval_pass_count(state)
        edit_fn(state)
        post_pass = eval_pass_count(state)
        if post_pass < pre_pass:
            state.clear()
            state.update(snapshot)
            return {"status": "REVERTED", "pre_pass": pre_pass, "post_pass": post_pass}
        return {"status": "KEPT", "pre_pass": pre_pass, "post_pass": post_pass}


# ---------------------------------------------------------------------------
# Sabotage Self-Test Suite
# ---------------------------------------------------------------------------
def run_selftest() -> None:
    # 1) LivenessGovernor: catches 3 consecutive compaction epochs with 0 novel progress
    gov = LivenessGovernor(patience_k=3)
    assert gov.step("agent", 10000, [{"call_id": "c1", "text": "x" * 100}]) == "allow"
    for idx in range(3):
        assert gov.step("comp", 9000) == "allow"
        verdict = gov.step("agent", 5000, [{"call_id": f"dup{idx}", "text": "x" * 100}])
    assert verdict == "hard_stop", f"Expected hard_stop on livelock, got {verdict}"

    # 2) AnytimeClockAndCacheGuard: blocks timestamp in system prompt & clamps timeout
    cg = AnytimeClockAndCacheGuard(budget_s=900.0, reserve_s=90.0)
    assert cg.clamped_timeout(750.0) == 60.0 and cg.clamped_timeout(850.0) == 0.0
    try:
        cg.build_cache_stable_payload("System [TIME REMAINING: 100s]", [], "ok", 100.0)
        raise AssertionError("Cache-busting system prompt was NOT blocked!")
    except ValueError:
        pass
    payload = cg.build_cache_stable_payload("Static immutable system prompt.", [], "ok", 120.5, 4.2)
    assert "[TIME REMAINING: 120.5s]" in payload["volatile_tail"]

    # 3) EditionLockedCodeTableGuard: catches edition mismatch + razor-thin DCR=0.96 > 0.90
    code_guard = EditionLockedCodeTableGuard({"ASCE 7": "2022", "ASHRAE 90.1": "2022"}, tau_margin=0.90)
    code_guard.register(CodeTableEntry("ASHRAE 90.1", "2022", "T9.5.1", "Office - Open Plan", 0.56, "W/ft2"))
    hit = code_guard.lookup("ASHRAE 90.1", "2022", "T9.5.1", "Office - Open Plan")
    assert hit.value == 0.56
    try:
        code_guard.lookup("ASHRAE 90.1", "2019", "T9.5.1", "Office - Open Plan")
        raise AssertionError("Edition mismatch was NOT blocked!")
    except ValueError:
        pass
    assert code_guard.check_utilization(0.84)["pass"] is True
    assert code_guard.check_utilization(0.96)["pass"] is False

    # 4) DeterministicReportAndTableAuditor: catches all 4 report defect classes
    bad_report = "Section 1 Intro\nSee Figure 2 and Table 9. Value is TBD."
    audit = DeterministicReportAndTableAuditor.audit_report(
        bad_report,
        tables=[
            {
                "name": "Load Summary",
                "headers": ["Member", "Design Load", "Area [m2]"],
                "sum_checks": {"Cost": {"rows": [1200.0, 2300.0, 1708.0], "declared_total": 5155.0}},
            }
        ],
    )
    codes = {d["code"] for d in audit["defects"]}
    assert {
        "PLACEHOLDER_OR_NAN",
        "BROKEN_CROSS_REF",
        "MISSING_HEADER_UNIT",
        "TABLE_SUM_CONTRADICTION",
    }.issubset(codes), f"Missing report catches: {codes}"

    # 5) S2RegressionRollbackGate: reverts regressing edit automatically
    ws = {"calc.py": b"valid_v1"}
    res_rev = S2RegressionRollbackGate.apply_guarded(
        ws,
        edit_fn=lambda s: s.__setitem__("calc.py", b"broken_v2"),
        eval_pass_count=lambda s: 5 if s["calc.py"] == b"valid_v1" else 3,
    )
    assert res_rev["status"] == "REVERTED" and ws["calc.py"] == b"valid_v1"

    print(
        "ALL WAVE 18 RESILIENCE+CODE+REPORT_QA SELFTESTS PASSED "
        f"(livelock=STOPPED, cache_guard=OK, edition_lock=OK, report_catches={len(codes)}/4, s2_rollback=REVERTED)."
    )


if __name__ == "__main__":
    run_selftest()
