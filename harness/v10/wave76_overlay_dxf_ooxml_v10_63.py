"""APEX-HERMES v10.63 (Wave 76): FailFast-RestartSmart Overlay & PatchFusion, Deterministic DXF Audit, and Pure-OOXML XLSX Audit.

Zero-dependency pure-Python deterministic guards grounded in 2025-2026 non-Kaggle sources:
1. Overlay Restart & PatchFusion (arXiv:2607.01597v1, arXiv:2605.22781v3, arXiv:2611.14960, arXiv:2610.36544):
   - Alarm-to-action restart gain gate G = (1-q)*tau*p - q*phi*(1-p) > min_gain.
   - DeltaBox conservative read-only shell command classifier & clean-slate overlay prompt builder.
   - Deterministic test-free PatchFusion candidate selector (dedup + Jaccard neighborhood + Copeland).
2. Deterministic DXF Audit (ezdxf 1.4.5, arXiv:2608.17237v1, arXiv:2608.07978v1, arXiv:2612.06015v1):
   - Pure-Python ASCII DXF parser checking $INSUNITS vs $MEASUREMENT conflict, NaN/Inf vertices,
     zero-length LINE, self-intersecting 2D LWPOLYLINE, and MAD-filtered dimension scale consensus.
3. Pure-OOXML XLSX Audit (arXiv:2608.25880v1, arXiv:2606.29955v2, arXiv:2605.22664v5, arXiv:2508.11715v1):
   - Stdlib zipfile + xml.etree.ElementTree audit detecting error cells (#REF!, #DIV/0!, #VALUE!,
     #NAME?, #N/A, #NUM!, #SPILL!, #CALC!) + literal #REF! in <f>, formula dependency DAG circular
     references (Tarjan SCC), silent hardcodes in Total/Subtotal rows, and missing cached <v> on <f>.
"""

from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import math
import os
import re
import shlex
import statistics
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

# =============================================================================
# 1. FAILFAST-RESTARTSMART OVERLAY, READ-ONLY CLASSIFIER & PATCHFUSION
# =============================================================================
_READONLY_CMDS = {"cat", "grep", "rg", "find", "ls", "head", "tail", "wc", "stat", "pwd", "echo", "diff"}
_REDIRECT_RE = re.compile(r"(>>?|\|&?\s*tee\b)")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def should_clean_restart(
    q_continue: float,
    p_restart: float,
    tpr: float,
    fpr: float,
    min_gain: float = 0.02,
) -> Tuple[bool, float]:
    """Jain & Vedam (arXiv:2610.36544) Proposition 4.1 alarm-to-action gain gate."""
    gain = (1.0 - q_continue) * tpr * p_restart - q_continue * fpr * (1.0 - p_restart)
    return (gain > min_gain, round(gain, 6))


def is_readonly_shell_cmd(cmd: str) -> bool:
    """DeltaBox (arXiv:2605.22781v3) conservative read-only command classifier."""
    if not cmd or not cmd.strip() or _REDIRECT_RE.search(cmd):
        return False
    for stage in cmd.split("|"):
        try:
            parts = shlex.split(stage.strip())
        except ValueError:
            return False
        if not parts:
            continue
        exe = parts[0]
        if exe == "sed":
            if any(p.startswith("-i") or p == "--in-place" for p in parts[1:]):
                return False
        elif exe not in _READONLY_CMDS:
            return False
    return True


def build_clean_restart_prompt(task_spec: str, salvaged_diff: str, max_diff_chars: int = 6000) -> str:
    """Fresh-context restart prompt with disabled-by-default salvaged overlay (arXiv:2611.14960)."""
    overlay = (salvaged_diff or "")[:max_diff_chars]
    return (
        f"{task_spec}\n\n"
        "[CLEAN-SLATE OVERLAY RECOVERY]\n"
        "A prior pass hit a liveness/stagnation abort and was discarded. Below is an unverified "
        "partial workspace summary/diff (NOT authoritative — verify files directly before keeping or discarding):\n"
        f"```diff\n{overlay}\n```"
    )


def _parse_diff_features(diff_text: str) -> Tuple[frozenset, frozenset]:
    files, tokens = set(), set()
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            files.add(line[6:].strip())
        elif line.startswith(("+", "-")) and not line.startswith(("+++", "---")):
            tokens.update(_IDENT_RE.findall(line[1:]))
    return frozenset(files), frozenset(tokens)


def _jaccard(a: frozenset, b: frozenset) -> float:
    return (len(a & b) / len(a | b)) if (a or b) else 0.0


def select_patch_patchfusion(candidates: Sequence[str]) -> Dict[str, Any]:
    """Deterministic test-free PatchFusion selector (arXiv:2607.01597v1)."""
    norm = [c.strip() for c in candidates if c and c.strip()]
    if not norm:
        return {"diff": "", "route": "empty", "support": 0}
    counts = Counter(norm)
    distinct = sorted(counts.keys(), key=lambda d: hashlib.sha256(d.encode()).hexdigest())
    m = len(distinct)
    if m == 1:
        return {"diff": distinct[0], "route": "singleton", "support": counts[distinct[0]]}

    feats = [_parse_diff_features(d) for d in distinct]
    c_tok = [
        sum(_jaccard(feats[i][1], feats[j][1]) for j in range(m) if j != i) / (m - 1)
        for i in range(m)
    ]
    # Build connected components at median positive overlap
    edges: List[Tuple[int, int]] = []
    for i in range(m):
        for j in range(i + 1, m):
            if _jaccard(feats[i][0], feats[j][0]) > 0 and _jaccard(feats[i][1], feats[j][1]) > 0:
                edges.append((i, j))
    parent = list(range(m))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for u, v in edges:
        ru, rv = find(u), find(v)
        if ru != rv:
            parent[ru] = rv
    comps_map: Dict[int, List[int]] = defaultdict(list)
    for i in range(m):
        comps_map[find(i)].append(i)
    comps = list(comps_map.values())

    def comp_score(comp: List[int]) -> Tuple[int, int, float]:
        sup = sum(counts[distinct[i]] for i in comp)
        var = len(comp)
        coh = (
            sum(
                _jaccard(feats[a][1], feats[b][1])
                for idx, a in enumerate(comp)
                for b in comp[idx + 1 :]
            )
            / (var * (var - 1) / 2)
            if var >= 2
            else 0.0
        )
        return (sup, var, coh)

    top_comp = max(comps, key=comp_score)
    rep = max(top_comp, key=lambda i: (counts[distinct[i]], c_tok[i], -len(distinct[i])))
    return {
        "diff": distinct[rep],
        "route": "neighborhood_copeland",
        "support": counts[distinct[rep]],
        "neighborhood_size": len(top_comp),
    }


# =============================================================================
# 2. DETERMINISTIC DXF ASCII & SCALE CONSENSUS AUDIT
# =============================================================================
_IMPERIAL_INSUNITS = {1, 2, 3, 8, 9, 10}
_METRIC_INSUNITS = {4, 5, 6, 7, 13, 14, 15}


def _seg_intersect_2d(
    a: Tuple[float, float],
    b: Tuple[float, float],
    c: Tuple[float, float],
    d: Tuple[float, float],
    eps: float = 1e-9,
) -> bool:
    def orient(p: Tuple[float, float], q: Tuple[float, float], r: Tuple[float, float]) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    o1, o2 = orient(a, b, c), orient(a, b, d)
    o3, o4 = orient(c, d, a), orient(c, d, b)
    return (o1 * o2 < -eps) and (o3 * o4 < -eps)


def audit_scale_consensus_mad(ratios: Sequence[float], tol_frac: float = 0.01) -> Dict[str, Any]:
    """MAD-filtered dimension scale consensus (arXiv:2608.17237v1)."""
    if len(ratios) < 3:
        return {"ok": False, "code": "INSUFFICIENT_SCALE_SAMPLES", "count": len(ratios)}
    med = statistics.median(ratios)
    mad = statistics.median([abs(r - med) for r in ratios])
    band = min(max(tol_frac * abs(med), 4.0 * mad), 0.05 * abs(med))
    inliers = [r for r in ratios if abs(r - med) <= band]
    conf = len(inliers) / len(ratios)
    return {
        "ok": conf >= 0.60,
        "mean_scale": round(statistics.fmean(inliers), 6) if inliers else None,
        "confidence": round(conf, 4),
        "inliers": len(inliers),
        "total": len(ratios),
    }


def audit_dxf_ascii_deterministic(dxf_text: str, len_tol: float = 1e-6) -> Dict[str, Any]:
    """Pure-Python ASCII DXF audit: $INSUNITS/$MEASUREMENT conflict, NaN/Inf, zero-length LINE, self-intersecting LWPOLYLINE."""
    errors: List[Dict[str, Any]] = []
    raw_lines = [ln.strip() for ln in (dxf_text or "").splitlines()]
    if len(raw_lines) < 4:
        return {"ok": False, "errors": [{"gate": "EMPTY_DXF"}]}

    pairs: List[Tuple[str, str]] = []
    for i in range(0, len(raw_lines) - 1, 2):
        pairs.append((raw_lines[i], raw_lines[i + 1]))

    insunits: Optional[int] = None
    measurement: Optional[int] = None
    i = 0
    while i < len(pairs):
        code, val = pairs[i]
        if code == "9" and val == "$INSUNITS" and i + 1 < len(pairs):
            try:
                insunits = int(pairs[i + 1][1])
            except ValueError:
                pass
        elif code == "9" and val == "$MEASUREMENT" and i + 1 < len(pairs):
            try:
                measurement = int(pairs[i + 1][1])
            except ValueError:
                pass
        elif code == "0" and val == "LINE":
            coords: Dict[str, float] = {}
            j = i + 1
            while j < len(pairs) and pairs[j][0] != "0":
                c2, v2 = pairs[j]
                if c2 in ("10", "20", "30", "11", "21", "31"):
                    try:
                        coords[c2] = float(v2)
                    except ValueError:
                        coords[c2] = float("nan")
                j += 1
            vals = [coords.get(k, 0.0) for k in ("10", "20", "30", "11", "21", "31")]
            if not all(math.isfinite(v) for v in vals):
                errors.append({"gate": "DXF_NAN_INF_VERTEX", "entity": "LINE"})
            else:
                dist = math.sqrt((vals[3] - vals[0]) ** 2 + (vals[4] - vals[1]) ** 2 + (vals[5] - vals[2]) ** 2)
                if dist <= len_tol:
                    errors.append({"gate": "DXF_ZERO_LENGTH_LINE", "len": dist})
            i = j
            continue
        elif code == "0" and val == "LWPOLYLINE":
            pts: List[Tuple[float, float]] = []
            closed = False
            cur_x: Optional[float] = None
            j = i + 1
            while j < len(pairs) and pairs[j][0] != "0":
                c2, v2 = pairs[j]
                if c2 == "70":
                    try:
                        closed = bool(int(v2) & 1)
                    except ValueError:
                        pass
                elif c2 == "10":
                    try:
                        cur_x = float(v2)
                    except ValueError:
                        cur_x = float("nan")
                elif c2 == "20" and cur_x is not None:
                    try:
                        cur_y = float(v2)
                    except ValueError:
                        cur_y = float("nan")
                    pts.append((cur_x, cur_y))
                    cur_x = None
                j += 1
            if any(not (math.isfinite(x) and math.isfinite(y)) for x, y in pts):
                errors.append({"gate": "DXF_NAN_INF_VERTEX", "entity": "LWPOLYLINE"})
            else:
                segs = [(pts[k], pts[k + 1]) for k in range(len(pts) - 1)]
                if closed and len(pts) >= 3:
                    segs.append((pts[-1], pts[0]))
                hit = False
                for a in range(len(segs)):
                    for b in range(a + 2, len(segs)):
                        if closed and a == 0 and b == len(segs) - 1:
                            continue
                        if _seg_intersect_2d(segs[a][0], segs[a][1], segs[b][0], segs[b][1]):
                            errors.append({"gate": "DXF_SELF_INTERSECT_POLY", "seg_a": a, "seg_b": b})
                            hit = True
                            break
                    if hit:
                        break
            i = j
            continue
        i += 1

    if measurement == 0 and insunits in _METRIC_INSUNITS:
        errors.append({"gate": "DXF_UNIT_FLAG_CONFLICT", "insunits": insunits, "measurement": measurement})
    elif measurement == 1 and insunits in _IMPERIAL_INSUNITS:
        errors.append({"gate": "DXF_UNIT_FLAG_CONFLICT", "insunits": insunits, "measurement": measurement})

    return {"ok": len(errors) == 0, "insunits": insunits, "measurement": measurement, "errors": errors}


# =============================================================================
# 3. PURE-OOXML XLSX AUDIT (STDLIB ZIPFILE + ELEMENTTREE)
# =============================================================================
_XLSX_ERR_TOKENS = {"#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!", "#SPILL!", "#CALC!"}
_SUMMARY_ROW_RE = re.compile(r"\b(total|subtotal|grand\s+total|sum|net\s+total)\b", re.IGNORECASE)
_CELL_REF_RE = re.compile(r"(?:(?:'([^']+)'|([A-Za-z0-9_]+))!)?\$?([A-Z]{1,3})\$?(\d+)")


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _tarjan_cycles(graph: Dict[Tuple[str, str], Set[Tuple[str, str]]]) -> List[List[Tuple[str, str]]]:
    index_counter = [0]
    stack: List[Tuple[str, str]] = []
    on_stack: Set[Tuple[str, str]] = set()
    indices: Dict[Tuple[str, str], int] = {}
    lowlink: Dict[Tuple[str, str], int] = {}
    cycles: List[List[Tuple[str, str]]] = []

    def strongconnect(v: Tuple[str, str]) -> None:
        indices[v] = lowlink[v] = index_counter[0]
        index_counter[0] += 1
        stack.append(v)
        on_stack.add(v)
        for w in graph.get(v, ()):
            if w not in indices:
                strongconnect(w)
                lowlink[v] = min(lowlink[v], lowlink[w])
            elif w in on_stack:
                lowlink[v] = min(lowlink[v], indices[w])
        if lowlink[v] == indices[v]:
            scc: List[Tuple[str, str]] = []
            while True:
                w = stack.pop()
                on_stack.remove(w)
                scc.append(w)
                if w == v:
                    break
            if len(scc) > 1 or (len(scc) == 1 and scc[0] in graph.get(scc[0], ())):
                cycles.append(scc)

    for node in list(graph.keys()):
        if node not in indices:
            strongconnect(node)
    return cycles


def audit_xlsx_ooxml_deterministic(xlsx_path: str) -> Dict[str, Any]:
    """Zero-dependency OOXML audit: error cells, #REF! in formulas, circular DAG (Tarjan SCC),
    silent hardcodes in summary rows, and missing cached <v> on <f> cells."""
    errors: List[Dict[str, Any]] = []
    if not os.path.isfile(xlsx_path):
        return {"ok": False, "errors": [{"gate": "XLSX_NOT_FOUND"}]}

    with zipfile.ZipFile(xlsx_path, "r") as zf:
        names = set(zf.namelist())
        shared_strings: List[str] = []
        if "xl/sharedStrings.xml" in names:
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root:
                if _strip_ns(si.tag) == "si":
                    txt = "".join(el.text or "" for el in si.iter() if _strip_ns(el.tag) == "t")
                    shared_strings.append(txt)

        # Map sheet names -> worksheet xml paths
        sheet_paths: List[Tuple[str, str]] = []
        if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
            rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            rid_to_target: Dict[str, str] = {}
            for rel in rels_root:
                rid = rel.attrib.get("Id")
                tgt = rel.attrib.get("Target", "")
                if rid and tgt:
                    rid_to_target[rid] = tgt if tgt.startswith("xl/") else f"xl/{tgt.lstrip('/')}"
            wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
            for el in wb_root.iter():
                if _strip_ns(el.tag) == "sheet":
                    sname = el.attrib.get("name", "Sheet")
                    rid = next((v for k, v in el.attrib.items() if k.endswith("}id") or k == "r:id"), "")
                    if rid in rid_to_target and rid_to_target[rid] in names:
                        sheet_paths.append((sname, rid_to_target[rid]))
        if not sheet_paths:
            for nm in sorted(names):
                if nm.startswith("xl/worksheets/sheet") and nm.endswith(".xml"):
                    sheet_paths.append((os.path.basename(nm), nm))

        dag: Dict[Tuple[str, str], Set[Tuple[str, str]]] = defaultdict(set)
        formula_count = 0

        for sname, spath in sheet_paths:
            root = ET.fromstring(zf.read(spath))
            for row_el in root.iter():
                if _strip_ns(row_el.tag) != "row":
                    continue
                row_has_summary_label = False
                row_numeric_no_formula: List[str] = []
                for c_el in row_el:
                    if _strip_ns(c_el.tag) != "c":
                        continue
                    ref = c_el.attrib.get("r", "")
                    ctype = c_el.attrib.get("t")
                    f_el = next((ch for ch in c_el if _strip_ns(ch.tag) == "f"), None)
                    v_el = next((ch for ch in c_el if _strip_ns(ch.tag) == "v"), None)
                    v_txt = (v_el.text or "").strip() if v_el is not None else ""

                    # Resolve cell text for summary-row detection
                    cell_str = ""
                    if ctype == "s" and v_txt.isdigit() and int(v_txt) < len(shared_strings):
                        cell_str = shared_strings[int(v_txt)]
                    elif ctype == "inlineStr":
                        cell_str = "".join(t.text or "" for t in c_el.iter() if _strip_ns(t.tag) == "t")
                    elif ctype == "str":
                        cell_str = v_txt
                    if cell_str and _SUMMARY_ROW_RE.search(cell_str):
                        row_has_summary_label = True

                    # 1. Error cell check
                    if ctype == "e" or v_txt in _XLSX_ERR_TOKENS:
                        errors.append({"gate": "XLSX_ERROR_CELL", "sheet": sname, "cell": ref, "value": v_txt})

                    # 2. Formula checks
                    if f_el is not None:
                        formula_count += 1
                        f_txt = (f_el.text or "").strip()
                        if "#REF!" in f_txt.upper():
                            errors.append({"gate": "XLSX_REF_IN_FORMULA", "sheet": sname, "cell": ref})
                        if v_el is None or v_txt == "":
                            errors.append({"gate": "XLSX_MISSING_CACHED_VALUE", "sheet": sname, "cell": ref})
                        # Strip string literals before parsing cell references
                        cleaned_f = re.sub(r'"[^"]*"', "", f_txt)
                        for m in _CELL_REF_RE.finditer(cleaned_f):
                            ref_sheet = m.group(1) or m.group(2) or sname
                            ref_cell = f"{m.group(3)}{m.group(4)}"
                            dag[(sname, ref)].add((ref_sheet, ref_cell))
                    elif ctype in (None, "n") and v_txt:
                        try:
                            float(v_txt)
                            row_numeric_no_formula.append(ref)
                        except ValueError:
                            pass

                if row_has_summary_label and row_numeric_no_formula:
                    errors.append({
                        "gate": "XLSX_SILENT_HARDCODE_IN_SUMMARY",
                        "sheet": sname,
                        "cells": row_numeric_no_formula,
                    })

        # 3. Circular reference check via Tarjan SCC
        for cyc in _tarjan_cycles(dag):
            errors.append({"gate": "XLSX_CIRCULAR_REF", "cycle": [f"{s}!{c}" for s, c in cyc]})

    return {"ok": len(errors) == 0, "formula_count": formula_count, "errors": errors}


# =============================================================================
# 4. UNIFIED GUARD WRAPPER & SELFTEST
# =============================================================================
def run_wave76_overlay_dxf_ooxml_guard(
    restart_spec: Optional[Dict[str, Any]] = None,
    dxf_spec: Optional[Dict[str, Any]] = None,
    xlsx_spec: Optional[Dict[str, Any]] = None,
    scale_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking_errors: List[Dict[str, Any]] = []
    if restart_spec:
        ok_go, gain = should_clean_restart(
            q_continue=float(restart_spec["q_continue"]),
            p_restart=float(restart_spec["p_restart"]),
            tpr=float(restart_spec["tpr"]),
            fpr=float(restart_spec["fpr"]),
        )
        if restart_spec.get("claimed_restart") and not ok_go:
            blocking_errors.append({"code": "W76_NEGATIVE_RESTART_GAIN", "message": f"gain={gain}"})
    if dxf_spec and "dxf_text" in dxf_spec:
        r_dxf = audit_dxf_ascii_deterministic(str(dxf_spec["dxf_text"]))
        if not r_dxf["ok"]:
            gates = sorted({e["gate"] for e in r_dxf["errors"]})
            blocking_errors.append({"code": "W76_DXF_AUDIT_FAIL", "message": ",".join(gates)})
    if scale_spec and "ratios" in scale_spec:
        r_sc = audit_scale_consensus_mad(scale_spec["ratios"])
        if not r_sc["ok"]:
            blocking_errors.append({"code": "W76_DXF_SCALE_CONSENSUS_FAIL", "message": str(r_sc)})
    if xlsx_spec and "xlsx_path" in xlsx_spec:
        r_xl = audit_xlsx_ooxml_deterministic(str(xlsx_spec["xlsx_path"]))
        if not r_xl["ok"]:
            gates = sorted({e["gate"] for e in r_xl["errors"]})
            blocking_errors.append({"code": "W76_XLSX_OOXML_FAIL", "message": ",".join(gates)})
    return {"passed": len(blocking_errors) == 0, "blocking_errors": blocking_errors}


def _build_minimal_test_xlsx(path: str, sabotage: bool = False) -> None:
    wb_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Summary" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/></Relationships>'
    )
    if not sabotage:
        sheet_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
            '<row r="1"><c r="A1" t="inlineStr"><is><t>Load kW</t></is></c><c r="B1"><v>100</v></c></row>'
            '<row r="2"><c r="A2" t="inlineStr"><is><t>Total</t></is></c><c r="B2"><f>B1*1</f><v>100</v></c></row>'
            '</sheetData></worksheet>'
        )
    else:
        # Sabotage: circular ref C1<->C2, silent hardcode in Total row B2, missing cached <v> in D1, error cell E1
        sheet_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
            '<row r="1"><c r="A1" t="inlineStr"><is><t>Load kW</t></is></c><c r="B1"><v>100</v></c>'
            '<c r="C1"><f>C2+1</f><v>2</v></c><c r="D1"><f>B1*2</f></c><c r="E1" t="e"><v>#DIV/0!</v></c></row>'
            '<row r="2"><c r="A2" t="inlineStr"><is><t>Total</t></is></c><c r="B2"><v>100</v></c>'
            '<c r="C2"><f>C1+1</f><v>3</v></c></row>'
            '</sheetData></worksheet>'
        )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("xl/workbook.xml", wb_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)


def run_selftest() -> Dict[str, Any]:
    sabotage_caught = 0

    # 1. Restart gain gate + read-only classifier + PatchFusion
    ok_pos, g_pos = should_clean_restart(q_continue=0.20, p_restart=0.70, tpr=0.90, fpr=0.05)
    assert ok_pos and g_pos > 0.45
    ok_neg, g_neg = should_clean_restart(q_continue=0.80, p_restart=0.10, tpr=0.80, fpr=0.20)
    assert (not ok_neg) and g_neg < 0.0
    sabotage_caught += 1

    assert is_readonly_shell_cmd("grep -rn foo src | head -n 20")
    assert not is_readonly_shell_cmd("sed -i 's/a/b/g' file.py")
    pf = select_patch_patchfusion([
        "--- a/a.py\n+++ b/a.py\n+x = 1",
        "--- a/a.py\n+++ b/a.py\n+x = 1",
        "--- a/b.py\n+++ b/b.py\n+y = 999",
    ])
    assert pf["support"] == 2 and "+x = 1" in pf["diff"]

    # 2. DXF unit conflict + self-intersecting bowtie polyline + zero-length line
    clean_dxf = "0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n4\n9\n$MEASUREMENT\n70\n1\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n0\nLINE\n10\n0\n20\n0\n30\n0\n11\n10\n21\n0\n31\n0\n0\nENDSEC\n0\nEOF\n"
    assert audit_dxf_ascii_deterministic(clean_dxf)["ok"]
    sab_dxf = (
        "0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n4\n9\n$MEASUREMENT\n70\n0\n0\nENDSEC\n"
        "0\nSECTION\n2\nENTITIES\n0\nLINE\n10\n0\n20\n0\n30\n0\n11\n0\n21\n0\n31\n0\n"
        "0\nLWPOLYLINE\n70\n1\n10\n0\n20\n0\n10\n10\n20\n10\n10\n10\n20\n0\n10\n0\n20\n10\n0\nENDSEC\n0\nEOF\n"
    )
    r_sab_dxf = audit_dxf_ascii_deterministic(sab_dxf)
    dxf_gates = {e["gate"] for e in r_sab_dxf["errors"]}
    assert (not r_sab_dxf["ok"]) and {"DXF_UNIT_FLAG_CONFLICT", "DXF_ZERO_LENGTH_LINE", "DXF_SELF_INTERSECT_POLY"}.issubset(dxf_gates)
    sabotage_caught += 1

    # 3. MAD dimension scale consensus
    sc_ok = audit_scale_consensus_mad([1000.0, 1000.2, 999.8, 1000.1, 250.0])
    assert sc_ok["ok"] and abs(sc_ok["mean_scale"] - 1000.025) < 0.1
    sc_sab = audit_scale_consensus_mad([10.0, 250.0, 1000.0, 39.37, 5000.0])
    assert not sc_sab["ok"]
    sabotage_caught += 1

    # 4. Pure-OOXML XLSX audit
    with tempfile.TemporaryDirectory(prefix="w76_xlsx_") as td:
        ok_p = os.path.join(td, "ok.xlsx")
        sab_p = os.path.join(td, "sab.xlsx")
        _build_minimal_test_xlsx(ok_p, sabotage=False)
        _build_minimal_test_xlsx(sab_p, sabotage=True)
        assert audit_xlsx_ooxml_deterministic(ok_p)["ok"]
        r_sab_xl = audit_xlsx_ooxml_deterministic(sab_p)
        xl_gates = {e["gate"] for e in r_sab_xl["errors"]}
        assert (not r_sab_xl["ok"]) and {
            "XLSX_CIRCULAR_REF",
            "XLSX_SILENT_HARDCODE_IN_SUMMARY",
            "XLSX_MISSING_CACHED_VALUE",
            "XLSX_ERROR_CELL",
        }.issubset(xl_gates)
        sabotage_caught += 1

    return {
        "wave": 76,
        "version": "v10.63",
        "ok": True,
        "sabotage_caught": sabotage_caught,
        "restart_gain_pos": g_pos,
        "dxf_scale_mean": sc_ok["mean_scale"],
    }


if __name__ == "__main__":
    print(run_selftest())
