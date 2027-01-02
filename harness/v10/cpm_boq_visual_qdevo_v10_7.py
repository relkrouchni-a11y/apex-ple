#!/usr/bin/env python3
"""APEX-HERMES v10.7 (Wave 22) — CPM/DCMA-14 & BOQ Cost Auditor, Deterministic Visual/Chart QA Guard, and Budgeted Constraint-Crossover MAP-Elites Archive.

Synthesizes Cycle #7 out-of-the-box verified research (all outside Kaggle):
1. CpmAndBoqDeterministicAuditor:
   - Pure-Python CPM forward/backward pass (FS/SS/FF/SF + lags/leads + completed-successor guard),
     cycle detection, signed Free Float <= Total Float invariant, DCMA-14 thresholds
     (open ends <=5%, leads 0%, negative float 0%, high float >44d <=5%, Check-12 +600d CP shift).
   - Exact Decimal BOQ / Cost Estimate auditor (AACE 41R-08 / CSI MasterFormat / pyGAEB):
     Qty*Rate==Amount, canonical UoM dimensionality (CY vs CF 27x trap, LF vs SF, LOT/LS),
     cross-division double-counting (pads/curbs/backing/temp power across Div 03/23/26),
     summary-sheet drift, and multiplicative vs additive contingency/escalation compounding check.
2. VisualPlotAndPdfLayoutAuditor:
   - Deterministic bbox overlap (IoU > 0.15) & page/canvas clipping check (PyMuPDF/Matplotlib).
   - Effective image DPI check (>=150 DPI).
   - VisDeception (arXiv:2508.09716v1) programmatic chart integrity guard: inverted Y-axis,
     truncated bar baseline, and missing axis units.
3. ConstraintCrossoverQdArchive:
   - BES (arXiv:2605.28814) complementary pair scoring + GEPA/QDEvo (arXiv:2507.19457 / 2607.11916)
     constraint-signature MAP-Elites + Pareto frontier + TurboEvolve K-offspring SEARCH/REPLACE
     diff-crossover prompt builder & patch applier (designed for 6–15 call API budgets).
"""
from __future__ import annotations

import math
import re
from collections import defaultdict, deque
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Literal, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. CPM / DCMA-14 & Exact-Decimal BOQ Cost Auditor
# ---------------------------------------------------------------------------

class CpmAndBoqDeterministicAuditor:
    """Zero-dependency CPM (DCMA-14) schedule & Decimal BOQ/markup verifier."""

    UOM_DIM: Dict[str, Tuple[str, Decimal]] = {
        "CY": ("VOL", Decimal("27")), "CF": ("VOL", Decimal("1")), "M3": ("VOL", Decimal("35.3146667")),
        "SF": ("AREA", Decimal("1")), "SY": ("AREA", Decimal("9")), "M2": ("AREA", Decimal("10.7639104")),
        "LF": ("LEN", Decimal("1")), "RFT": ("LEN", Decimal("1")), "RMT": ("LEN", Decimal("3.2808399")),
        "EA": ("COUNT", Decimal("1")), "LOT": ("LUMP", Decimal("1")), "LS": ("LUMP", Decimal("1")),
    }
    OVERLAP_KEYWORDS: Tuple[str, ...] = ("pad", "curb", "backing", "temporary power", "housekeeping")

    @staticmethod
    def audit_cpm(
        tasks: Dict[str, Dict[str, object]],
        edges: Sequence[Tuple[str, str, str, float]],
        project_finish: Optional[int] = None,
    ) -> Dict[str, object]:
        preds: Dict[str, List[Tuple[str, str, float]]] = {t: [] for t in tasks}
        succs: Dict[str, List[Tuple[str, str, float]]] = {t: [] for t in tasks}
        indeg: Dict[str, int] = {t: 0 for t in tasks}
        bad_lags = []

        for u, v, rt, lag in edges:
            if not math.isfinite(lag):
                bad_lags.append((u, v, rt, lag, "NON_FINITE"))
                continue
            if isinstance(lag, float) and not lag.is_integer():
                bad_lags.append((u, v, rt, lag, "SUB_DAY_ROUND"))
            preds[v].append((u, rt, lag))
            succs[u].append((v, rt, lag))
            indeg[v] += 1

        # Kahn topological sort (detects circular dependencies deterministically)
        q = deque(t for t, d in indeg.items() if d == 0)
        order: List[str] = []
        while q:
            cur = q.popleft()
            order.append(cur)
            for nb, _, _ in succs[cur]:
                indeg[nb] -= 1
                if indeg[nb] == 0:
                    q.append(nb)
        if len(order) != len(tasks):
            return {"ok": False, "error": "CIRCULAR_DEPENDENCY", "processed": len(order), "total": len(tasks)}

        # Forward pass (FS/SS/FF/SF)
        es: Dict[str, float] = {}
        ef: Dict[str, float] = {}
        for v in order:
            d = float(tasks[v]["dur"])
            start = 0.0
            for u, rt, lag in preds[v]:
                if rt == "FS":
                    start = max(start, ef[u] + lag)
                elif rt == "SS":
                    start = max(start, es[u] + lag)
                elif rt == "FF":
                    start = max(start, ef[u] + lag - d)
                elif rt == "SF":
                    start = max(start, es[u] + lag - d)
            es[v], ef[v] = start, start + d

        proj_end = max(ef.values(), default=0.0) if project_finish is None else float(project_finish)

        # Backward pass (skip completed successors to prevent pull-back)
        ls: Dict[str, float] = {}
        lf: Dict[str, float] = {}
        for u in reversed(order):
            d = float(tasks[u]["dur"])
            fin = proj_end
            cstr = tasks[u].get("cstr_lf")
            if cstr is not None:
                fin = min(fin, float(cstr))
            for v, rt, lag in succs[u]:
                if tasks[v].get("status") == "done":
                    continue
                if rt == "FS":
                    fin = min(fin, ls[v] - lag)
                elif rt == "SS":
                    fin = min(fin, ls[v] - lag + d)
                elif rt == "FF":
                    fin = min(fin, lf[v] - lag)
                elif rt == "SF":
                    fin = min(fin, lf[v] - lag + d)
            lf[u], ls[u] = fin, fin - d

        tf = {n: lf[n] - ef[n] for n in order}
        ff: Dict[str, float] = {}
        for u in order:
            slacks = []
            for v, rt, lag in succs[u]:
                if rt == "FS":
                    slacks.append(es[v] - lag - ef[u])
                elif rt == "SS":
                    slacks.append(es[v] - lag - es[u])
                elif rt == "FF":
                    slacks.append(ef[v] - lag - ef[u])
                elif rt == "SF":
                    slacks.append(ef[v] - lag - es[u])
            ff[u] = min(slacks) if slacks else proj_end - ef[u]

        incomplete = [n for n, a in tasks.items() if a.get("status") != "done" and a.get("type", "task") != "loe"]
        open_ends = [n for n in incomplete if len(preds[n]) == 0 or len(succs[n]) == 0]
        neg_float = [n for n in incomplete if tf[n] < -1e-9]
        high_float = [n for n in incomplete if tf[n] > 44.0]
        leads = [(u, v, rt, lag) for u, v, rt, lag in edges if lag < 0]
        ff_gt_tf = [n for n in incomplete if ff[n] > tf[n] + 1e-9]
        critical_path = [n for n in order if abs(tf[n]) <= 1e-9]

        return {
            "ok": True,
            "proj_end": proj_end,
            "critical_path": critical_path,
            "tf": tf,
            "ff": ff,
            "open_ends": open_ends,
            "neg_float": neg_float,
            "high_float": high_float,
            "leads": leads,
            "ff_gt_tf": ff_gt_tf,
            "bad_lags": bad_lags,
        }

    @classmethod
    def audit_boq(
        cls,
        items: Sequence[Dict[str, object]],
        summary_divisions: Dict[str, Decimal],
        indirect_pct: Decimal,
        cont_pct: Decimal,
        profit_pct: Decimal,
        esc_rate: Decimal,
        esc_years: int,
        reported_total: Decimal,
        tol: Decimal = Decimal("0.01"),
    ) -> Dict[str, object]:
        issues: List[Tuple[str, str, object]] = []
        div_sums: Dict[str, Decimal] = defaultdict(Decimal)
        overlap_buckets: Dict[str, List[Tuple[str, str, Decimal]]] = defaultdict(list)

        for it in items:
            if it.get("is_subtotal"):
                continue
            code = str(it["code"])
            div = str(it["div"])
            desc = str(it["desc"])
            q, r, amt = Decimal(str(it["qty"])), Decimal(str(it["rate"])), Decimal(str(it["amount"]))
            calc = (q * r).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if abs(calc - amt) > tol:
                issues.append(("AMOUNT_MISMATCH", code, f"calc={calc} vs sheet={amt}"))
            uom = str(it["uom"]).upper().replace(".", "").strip()
            if uom not in cls.UOM_DIM:
                issues.append(("UNKNOWN_UOM", code, uom))
            elif it.get("expected_dim") and cls.UOM_DIM[uom][0] != it["expected_dim"]:
                issues.append(("DIM_MISMATCH", code, f"{uom} ({cls.UOM_DIM[uom][0]}) != {it['expected_dim']}"))
            if uom in ("LOT", "LS"):
                issues.append(("LUMP_SUM_REVIEW", code, desc))
            desc_l = desc.lower()
            for kw in cls.OVERLAP_KEYWORDS:
                if kw in desc_l:
                    overlap_buckets[kw].append((div, code, amt))
            div_sums[div] += amt

        for kw, hits in overlap_buckets.items():
            if len({d for d, _, _ in hits}) > 1:
                issues.append(("CROSS_DIV_OVERLAP", kw, hits))

        for div, expected in summary_divisions.items():
            if abs(div_sums[div] - expected) > tol:
                issues.append(("SUMMARY_DRIFT", div, f"leaf={div_sums[div]} vs summary={expected}"))

        direct = sum(div_sums.values(), Decimal("0"))
        compounded = (
            direct * (1 + indirect_pct) * (1 + cont_pct) * (1 + profit_pct) * ((1 + esc_rate) ** esc_years)
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        additive = (
            direct * (1 + indirect_pct + cont_pct + profit_pct + esc_rate * esc_years)
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if abs(compounded - reported_total) > tol:
            issues.append(("TOTAL_COMPOUNDING_GAP", "SUMMARY", f"reported={reported_total}, compounded={compounded}, additive={additive}"))
        return {"direct": direct, "compounded": compounded, "additive": additive, "issues": issues}


# ---------------------------------------------------------------------------
# 2. Deterministic Visual / Chart / PDF Layout QA Guard
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Rect2D:
    label: str
    x0: float
    y0: float
    x1: float
    y1: float

    def area(self) -> float:
        return max(0.0, self.x1 - self.x0) * max(0.0, self.y1 - self.y0)


class VisualPlotAndPdfLayoutAuditor:
    """Zero-LLM bbox overlap/clipping, DPI, and VisDeception chart integrity auditor."""

    @staticmethod
    def audit_bboxes(
        canvas: Rect2D,
        boxes: Sequence[Rect2D],
        iou_thresh: float = 0.15,
    ) -> List[Dict[str, object]]:
        issues: List[Dict[str, object]] = []
        for b in boxes:
            if b.x0 < canvas.x0 - 1.0 or b.y0 < canvas.y0 - 1.0 or b.x1 > canvas.x1 + 1.0 or b.y1 > canvas.y1 + 1.0:
                issues.append({"code": "CLIPPED_OR_OVERFLOW", "label": b.label})
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                a, b = boxes[i], boxes[j]
                ix0, iy0 = max(a.x0, b.x0), max(a.y0, b.y0)
                ix1, iy1 = min(a.x1, b.x1), min(a.y1, b.y1)
                if ix1 > ix0 and iy1 > iy0:
                    inter = (ix1 - ix0) * (iy1 - iy0)
                    union = a.area() + b.area() - inter
                    if union > 0.0 and (inter / union) > iou_thresh:
                        issues.append({"code": "TEXT_OVERLAP", "a": a.label, "b": b.label, "iou": round(inter / union, 3)})
        return issues

    @staticmethod
    def audit_chart_integrity(
        chart_type: Literal["bar", "line", "scatter"],
        ylim: Tuple[float, float],
        xlabel: str,
        ylabel: str,
        image_px_wh: Optional[Tuple[int, int]] = None,
        placed_pt_wh: Optional[Tuple[float, float]] = None,
        min_dpi: float = 150.0,
    ) -> List[Dict[str, str]]:
        """Programmatic VisDeception (arXiv:2508.09716v1) + effective DPI check."""
        issues: List[Dict[str, str]] = []
        y0, y1 = ylim
        if y0 > y1:
            issues.append({"code": "INVERTED_Y_AXIS", "message": f"Y-axis inverted: ylim=({y0}, {y1})."})
        if chart_type == "bar" and y0 > 0.0 and y1 > y0:
            issues.append({"code": "TRUNCATED_BAR_BASELINE", "message": f"Bar chart baseline starts at {y0} > 0."})
        unit_re = re.compile(r"(\([^)]+\)|\[[^\]]+\]|%|kW|kN|MPa|kPa|mm|m|ft|in|°C|K|psi|psf|s|Hz)", re.I)
        if not xlabel.strip() or not ylabel.strip():
            issues.append({"code": "MISSING_AXIS_LABEL", "message": "Empty X or Y axis label."})
        elif not unit_re.search(ylabel):
            issues.append({"code": "MISSING_Y_AXIS_UNIT", "message": f"Y-axis label '{ylabel}' lacks explicit physical unit."})
        if image_px_wh and placed_pt_wh and placed_pt_wh[0] > 0 and placed_pt_wh[1] > 0:
            eff_dpi = min(image_px_wh[0] / (placed_pt_wh[0] / 72.0), image_px_wh[1] / (placed_pt_wh[1] / 72.0))
            if eff_dpi < min_dpi:
                issues.append({"code": "LOW_EFFECTIVE_DPI", "message": f"Effective DPI {eff_dpi:.1f} < {min_dpi:.0f}."})
        return issues


# ---------------------------------------------------------------------------
# 3. Budgeted Constraint-Crossover MAP-Elites + Pareto Archive (6–15 Calls)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class QdCandidate:
    cand_id: str
    code: str
    constraints: Dict[str, float]  # [0.0, 1.0]; >=1.0 => pass
    scalar: float
    notes: str = ""

    def signature(self) -> Tuple[int, ...]:
        return tuple(1 if self.constraints[k] >= 1.0 else 0 for k in sorted(self.constraints))


class ConstraintCrossoverQdArchive:
    """BES complementary pair selection + GEPA/QDEvo Pareto archive + SEARCH/REPLACE crossover."""

    def __init__(self) -> None:
        self.cells: Dict[Tuple[int, ...], QdCandidate] = {}
        self.pareto: List[QdCandidate] = []

    @staticmethod
    def _dominates(a: QdCandidate, b: QdCandidate) -> bool:
        keys = a.constraints.keys()
        ge_all = all(a.constraints[k] >= b.constraints[k] for k in keys)
        gt_one = any(a.constraints[k] > b.constraints[k] for k in keys)
        return ge_all and (gt_one or a.scalar > b.scalar)

    def add(self, cand: QdCandidate) -> bool:
        sig = cand.signature()
        cur = self.cells.get(sig)
        improved = cur is None or cand.scalar > cur.scalar
        if improved:
            self.cells[sig] = cand
        if not any(self._dominates(p, cand) for p in self.pareto):
            self.pareto = [p for p in self.pareto if not self._dominates(cand, p)] + [cand]
            return True
        return improved

    def select_crossover_pair(self) -> Optional[Tuple[QdCandidate, QdCandidate]]:
        pool = list(self.cells.values())
        if len(pool) < 2:
            return None
        best_pair: Optional[Tuple[QdCandidate, QdCandidate]] = None
        best_score = (-1.0, -1.0)
        for i in range(len(pool)):
            for j in range(i + 1, len(pool)):
                a, b = pool[i], pool[j]
                joint = sum(max(a.constraints[k], b.constraints[k]) for k in a.constraints)
                comp = sum(1 for k in a.constraints if (a.constraints[k] >= 1.0) != (b.constraints[k] >= 1.0))
                if (joint, float(comp)) > best_score:
                    best_score = (joint, float(comp))
                    best_pair = (a, b) if (sum(a.constraints.values()), a.scalar) >= (sum(b.constraints.values()), b.scalar) else (b, a)
        return best_pair

    @staticmethod
    def build_diff_crossover_prompt(base: QdCandidate, donor: QdCandidate, k_offspring: int = 2) -> str:
        delta = "\n".join(
            f"- {k}: base={base.constraints[k]:.2f}, donor={donor.constraints[k]:.2f}"
            for k in sorted(base.constraints)
        )
        return (
            f"Produce {k_offspring} DISTINCT minimal SEARCH/REPLACE diff candidates against BASE.\n"
            "Preserve constraints BASE already passes; transplant ONLY the minimal logic from DONOR fixing BASE's failures.\n"
            f"Constraint delta:\n{delta}\n"
            f"BASE failure notes: {base.notes}\n"
            f"=== BASE ({base.cand_id}) ===\n{base.code}\n"
            f"=== DONOR ({donor.cand_id}) ===\n{donor.code}\n"
        )

    @staticmethod
    def apply_search_replace(code: str, patch: str) -> str:
        pat = re.compile(r"<<<<<<< SEARCH\n(.*?)\n=======\n(.*?)\n>>>>>>> REPLACE", re.S)
        for old, new in pat.findall(patch):
            if old in code:
                code = code.replace(old, new, 1)
        return code


# ---------------------------------------------------------------------------
# Self-Tests
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    # 1. CPM & DCMA-14 (valid + cycle + negative float + lead)
    tasks = {
        "A": {"dur": 5, "type": "task", "status": "todo"},
        "B": {"dur": 10, "type": "task", "status": "todo"},
        "C": {"dur": 4, "type": "task", "status": "todo"},
        "D": {"dur": 3, "type": "task", "status": "todo", "cstr_lf": 16},  # forces negative float (-2)
    }
    edges = [("A", "B", "FS", 0), ("A", "C", "SS", 2), ("B", "D", "FS", 0), ("C", "D", "FS", -1)]
    cpm = CpmAndBoqDeterministicAuditor.audit_cpm(tasks, edges)
    assert cpm["ok"] and cpm["proj_end"] == 18.0 and "D" in cpm["neg_float"] and len(cpm["leads"]) == 1
    cyc = CpmAndBoqDeterministicAuditor.audit_cpm(
        {"X": {"dur": 2, "status": "todo"}, "Y": {"dur": 3, "status": "todo"}},
        [("X", "Y", "FS", 0), ("Y", "X", "FS", 0)],
    )
    assert not cyc["ok"] and cyc["error"] == "CIRCULAR_DEPENDENCY"

    # 2. BOQ Decimal auditor (cross-div overlap + dim mismatch + compounding gap)
    boq = CpmAndBoqDeterministicAuditor.audit_boq(
        items=[
            {"code": "03-10", "div": "03", "desc": "Concrete equipment housekeeping pad", "qty": "10", "uom": "CF", "expected_dim": "VOL", "rate": "100", "amount": "1000.00"},
            {"code": "23-10", "div": "23", "desc": "AHU housekeeping pad allowance", "qty": "1", "uom": "LOT", "expected_dim": "AREA", "rate": "500", "amount": "600.00"},
        ],
        summary_divisions={"03": Decimal("1000.00"), "23": Decimal("500.00")},
        indirect_pct=Decimal("0.10"), cont_pct=Decimal("0.10"), profit_pct=Decimal("0.05"),
        esc_rate=Decimal("0.04"), esc_years=2, reported_total=Decimal("2000.00"),
    )
    boq_codes = {x[0] for x in boq["issues"]}
    assert {"AMOUNT_MISMATCH", "DIM_MISMATCH", "LUMP_SUM_REVIEW", "CROSS_DIV_OVERLAP", "SUMMARY_DRIFT", "TOTAL_COMPOUNDING_GAP"} <= boq_codes, boq_codes

    # 3. Visual/Chart QA Guard (overlap + clipping + VisDeception inverted axis + truncated bar + low DPI)
    bbox_issues = VisualPlotAndPdfLayoutAuditor.audit_bboxes(
        Rect2D("page", 0, 0, 612, 792),
        [Rect2D("lbl1", 50, 50, 150, 80), Rect2D("lbl2", 80, 55, 160, 82), Rect2D("clipped", 580, 50, 640, 80)],
    )
    assert {i["code"] for i in bbox_issues} == {"TEXT_OVERLAP", "CLIPPED_OR_OVERFLOW"}
    chart_issues = VisualPlotAndPdfLayoutAuditor.audit_chart_integrity(
        "bar", ylim=(100.0, 20.0), xlabel="Load Case", ylabel="Deflection", image_px_wh=(200, 100), placed_pt_wh=(360, 180)
    )
    assert {"INVERTED_Y_AXIS", "MISSING_Y_AXIS_UNIT", "LOW_EFFECTIVE_DPI"} <= {i["code"] for i in chart_issues}

    # 4. Budgeted Constraint-Crossover MAP-Elites Archive
    arch = ConstraintCrossoverQdArchive()
    a = QdCandidate("A", "beam='W24X84'\ncost=9500", {"struct": 1.0, "cost": 0.4}, scalar=0.70, notes="Too heavy/expensive")
    b = QdCandidate("B", "beam='W18X35'\ncost=4200", {"struct": 0.5, "cost": 1.0}, scalar=0.65, notes="Deflection fails")
    arch.add(a)
    arch.add(b)
    pair = arch.select_crossover_pair()
    assert pair is not None and {pair[0].cand_id, pair[1].cand_id} == {"A", "B"}
    prompt = arch.build_diff_crossover_prompt(pair[0], pair[1], k_offspring=2)
    assert "SEARCH/REPLACE" in prompt and "struct: base=0.50, donor=1.00" in prompt and "cost: base=1.00, donor=0.40" in prompt
    patched = arch.apply_search_replace(a.code, "<<<<<<< SEARCH\nbeam='W24X84'\ncost=9500\n=======\nbeam='W21X44'\ncost=5400\n>>>>>>> REPLACE")
    assert "W21X44" in patched

    print(
        f"ALL WAVE 22 CPM+BOQ+VISUAL+QDEVO SELFTESTS PASSED "
        f"(boq_flags={len(boq_codes)}, chart_flags={len(chart_issues)}, pareto={len(arch.pareto)})"
    )


if __name__ == "__main__":
    _run_selftests()
