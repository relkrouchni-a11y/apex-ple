"""
APEX-HERMES v10.72 — Wave 85 Module
====================================
Off-piste ("Sacrifice the Rook") non-Kaggle deterministic upgrades:

1. Pure-Python Stdlib OOXML (.xlsx) Formula DAG & Integrity Verifier
   (BlueFin arXiv:2605.30907v1, MBABench-2.0 arXiv:2610.31711v1,
    SpreadsheetArena arXiv:2603.10002v2, xlsx-review MIT, ECMA-376):
   - ZIP/XML security hardening (case-insensitive parts, size cap, DTD/XXE block).
   - 3-color DFS formula dependency DAG cycle detection (circular references).
   - Hardcoded numeric literal detection in summary/total rows (`Total`, `Subtotal`, `Sum`, `Average`).
   - ECMA-376 §18.17.3 error cell & literal error formula detection (`#REF!`, `#DIV/0!`, `#VALUE!`, `#NAME?`, `#N/A`, `#NUM!`, `#NULL!`, `#SPILL!`, `#CALC!`).
   - Missing cached `<v>` value detection on formula cells (silent `openpyxl`/`pandas` trap).
   - Live repair-hint helper `build_xlsx_audit_repair_hint()` wired into `serve.py`.

2. NFPA 20 Stationary Fire Pumps Deterministic Guards (§4.8, §6.2, §11.2.2, §4.26/§4.27):
   - Guard 2: Performance curve overload (150% flow >= 65% rated head), churn (<= 140% rated head),
              and total churn pressure (`P_net_churn + P_static_suction_max <= P_rating`, default 175 psi).
   - Guard 3: Diesel engine driver derating (§11.2.2: 3% per 1,000 ft > 300 ft + 1% per 10°F > 77°F).
   - Guard 4: Jockey pump pressure staging (`P_fire_start < P_jockey_start <= P_jockey_stop - 10`)
              and flow masking trap (`Q_jockey < Q_1_sprinkler = K * sqrt(P_min)`).

3. ASHRAE 62.1 Multi-Zone VRP & ASHRAE 90.1 ERV Deterministic Guards:
   - Guard 5: ASHRAE 62.1 §6.2.2 / §6.2.5 / Table 6-2 (6-4 in 2022) / Table 6-3 / Normative Appendix A
              (`E_z = 0.8` warm ceiling supply >= 15°F, `Max(Z_pz) > 0.55` invalidating Table 6-3,
              `V_ot = V_ou / E_v` catching naive `V_ot = V_ou` or `sum(V_oz)` under-ventilation).
   - Guard 6: ASHRAE 90.1 §6.5.6.1 Enthalpy Recovery Ratio (`ERR_H >= 50%` cooling / `60%` dwelling heating,
              catching sensible-only core confusion in humid cooling) + ASHRAE 62.1 Class 2 cross-leakage <= 10%.
"""

from __future__ import annotations

import io
import math
import os
import re
import zipfile
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. Pure-Python Stdlib OOXML (.xlsx) Formula DAG & Integrity Verifier
# ---------------------------------------------------------------------------

OOXML_ERROR_TOKENS = frozenset({
    "#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A",
    "#NUM!", "#NULL!", "#SPILL!", "#CALC!", "#GETTING_DATA",
})

_SUMMARY_LABEL_RE = re.compile(
    r"\b(grand\s+total|sub[\s-]*total|total|sum|average|avg)\b", re.IGNORECASE
)

_CELL_REF_RE = re.compile(
    r"(?:(?:'([^']+)'|([A-Za-z0-9_.\-]+))!)?"
    r"\$?([A-Za-z]{1,3})\$?(\d+)"
    r"(?::\$?([A-Za-z]{1,3})\$?(\d+))?"
)

_QUOTED_STR_RE = re.compile(r'"(?:""|[^"])*"')


def _col_to_idx(col: str) -> int:
    idx = 0
    for ch in col.upper():
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx


def _idx_to_col(idx: int) -> str:
    chars: List[str] = []
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        chars.append(chr(ord("A") + rem))
    return "".join(reversed(chars))


def _safe_parse_xml(raw: bytes) -> ET.Element:
    head = raw[:4096].upper()
    if b"<!DOCTYPE" in head or b"<!ENTITY" in head:
        raise ValueError("Unsafe XML DTD/ENTITY declaration rejected (ECMA-376 Part 2 §6.2.5)")
    return ET.fromstring(raw)


def _strip_ns(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _expand_formula_refs(formula: str, default_sheet: str, max_range_cells: int = 500) -> List[str]:
    cleaned = _QUOTED_STR_RE.sub("", formula)
    refs: List[str] = []
    for m in _CELL_REF_RE.finditer(cleaned):
        sheet = m.group(1) or m.group(2) or default_sheet
        c1, r1 = m.group(3).upper(), int(m.group(4))
        c2, r2 = m.group(5), m.group(6)
        if c2 is None or r2 is None:
            refs.append(f"{sheet}!{c1}{r1}")
        else:
            ci1, ci2 = _col_to_idx(c1), _col_to_idx(c2.upper())
            ri1, ri2 = r1, int(r2)
            if ci1 > ci2:
                ci1, ci2 = ci2, ci1
            if ri1 > ri2:
                ri1, ri2 = ri2, ri1
            area = (ci2 - ci1 + 1) * (ri2 - ri1 + 1)
            if area <= max_range_cells:
                for rr in range(ri1, ri2 + 1):
                    for cc in range(ci1, ci2 + 1):
                        refs.append(f"{sheet}!{_idx_to_col(cc)}{rr}")
            else:
                # Sample endpoints to keep graph bounded
                refs.append(f"{sheet}!{_idx_to_col(ci1)}{ri1}")
                refs.append(f"{sheet}!{_idx_to_col(ci2)}{ri2}")
    return refs


def _find_dag_cycles(adj: Dict[str, List[str]]) -> List[List[str]]:
    # 3-color DFS: 0=WHITE, 1=GRAY, 2=BLACK
    color: Dict[str, int] = {}
    stack: List[str] = []
    pos: Dict[str, int] = {}
    cycles: List[List[str]] = []
    seen_sig = set()

    def dfs(node: str) -> None:
        color[node] = 1
        pos[node] = len(stack)
        stack.append(node)
        for nxt in adj.get(node, ()):
            c = color.get(nxt, 0)
            if c == 1:
                cyc = stack[pos[nxt]:] + [nxt]
                sig = tuple(sorted(cyc[:-1]))
                if sig not in seen_sig:
                    seen_sig.add(sig)
                    cycles.append(cyc)
            elif c == 0 and nxt in adj:
                dfs(nxt)
        stack.pop()
        pos.pop(node, None)
        color[node] = 2

    for n in list(adj.keys()):
        if color.get(n, 0) == 0:
            dfs(n)
    return cycles


def audit_xlsx_formula_dag(
    xlsx_source: Any,
    max_part_bytes: int = 200 * 1024 * 1024,
) -> Dict[str, Any]:
    """
    Pure-Python stdlib verifier for `.xlsx` files (path string or bytes/BytesIO).
    Detects circular formula references, ECMA-376 error cells, missing cached `<v>`,
    and hardcoded numeric literals on summary/total rows.
    """
    if isinstance(xlsx_source, (bytes, bytearray)):
        zf_ctx = zipfile.ZipFile(io.BytesIO(xlsx_source), "r")
    elif isinstance(xlsx_source, io.BytesIO):
        zf_ctx = zipfile.ZipFile(xlsx_source, "r")
    else:
        zf_ctx = zipfile.ZipFile(str(xlsx_source), "r")

    cycles: List[List[str]] = []
    error_cells: List[Dict[str, str]] = []
    literal_ref_in_formula: List[Dict[str, str]] = []
    missing_cached_values: List[Dict[str, str]] = []
    hardcoded_in_summary: List[Dict[str, Any]] = []
    formula_count = 0

    with zf_ctx as zf:
        part_map = {info.filename.lower(): info for info in zf.infolist()}

        def read_part(path_lower: str) -> Optional[bytes]:
            info = part_map.get(path_lower)
            if info is None:
                return None
            if info.file_size > max_part_bytes:
                raise ValueError(f"OOXML part exceeds size cap: {info.filename} ({info.file_size} B)")
            return zf.read(info.filename)

        # Shared strings
        shared_strings: List[str] = []
        ss_raw = read_part("xl/sharedstrings.xml")
        if ss_raw:
            ss_root = _safe_parse_xml(ss_raw)
            for si in ss_root:
                if _strip_ns(si.tag) == "si":
                    texts = [el.text or "" for el in si.iter() if _strip_ns(el.tag) == "t"]
                    shared_strings.append("".join(texts))

        # Sheet names -> target paths
        sheet_entries: List[Tuple[str, str]] = []
        wb_raw = read_part("xl/workbook.xml")
        rels_raw = read_part("xl/_rels/workbook.xml.rels")
        rid_to_target: Dict[str, str] = {}
        if rels_raw:
            rels_root = _safe_parse_xml(rels_raw)
            for rel in rels_root:
                if _strip_ns(rel.tag) == "Relationship":
                    rid = rel.attrib.get("Id", "")
                    tgt = rel.attrib.get("Target", "").lstrip("/")
                    if not tgt.lower().startswith("xl/"):
                        tgt = "xl/" + tgt
                    rid_to_target[rid] = tgt.lower()

        if wb_raw:
            wb_root = _safe_parse_xml(wb_raw)
            for el in wb_root.iter():
                if _strip_ns(el.tag) == "sheet":
                    name = el.attrib.get("name", "Sheet1")
                    rid = ""
                    for k, v in el.attrib.items():
                        if k.endswith("}id") or k == "r:id":
                            rid = v
                            break
                    tgt = rid_to_target.get(rid)
                    if tgt:
                        sheet_entries.append((name, tgt))

        if not sheet_entries:
            # Fallback: scan xl/worksheets/sheet*.xml
            for pl in sorted(part_map.keys()):
                if pl.startswith("xl/worksheets/sheet") and pl.endswith(".xml"):
                    sheet_entries.append((os.path.splitext(os.path.basename(pl))[0], pl))

        adj: Dict[str, List[str]] = {}
        for sheet_name, part_path in sheet_entries:
            sh_raw = read_part(part_path)
            if not sh_raw:
                continue
            sh_root = _safe_parse_xml(sh_raw)
            for row_el in sh_root.iter():
                if _strip_ns(row_el.tag) != "row":
                    continue
                row_is_summary = False
                row_summary_label = ""
                row_numeric_literals: List[Tuple[str, str]] = []
                row_formula_cells: List[str] = []

                for c_el in row_el:
                    if _strip_ns(c_el.tag) != "c":
                        continue
                    coord = c_el.attrib.get("r", "")
                    ctype = c_el.attrib.get("t", "n")
                    full_coord = f"{sheet_name}!{coord}"

                    f_el = None
                    v_el = None
                    is_el = None
                    for child in c_el:
                        ctag = _strip_ns(child.tag)
                        if ctag == "f":
                            f_el = child
                        elif ctag == "v":
                            v_el = child
                        elif ctag == "is":
                            is_el = child

                    v_text = (v_el.text or "").strip() if (v_el is not None and v_el.text) else None

                    # Resolve string value for summary-row detection
                    cell_str = ""
                    if ctype == "s" and v_text is not None and v_text.isdigit():
                        idx = int(v_text)
                        if 0 <= idx < len(shared_strings):
                            cell_str = shared_strings[idx]
                    elif ctype == "inlineStr" and is_el is not None:
                        cell_str = "".join(t.text or "" for t in is_el.iter() if _strip_ns(t.tag) == "t")
                    elif ctype == "str" and v_text is not None:
                        cell_str = v_text

                    if cell_str and _SUMMARY_LABEL_RE.search(cell_str):
                        row_is_summary = True
                        row_summary_label = cell_str.strip()

                    # Error cell check
                    if ctype == "e" or (v_text is not None and v_text.upper() in OOXML_ERROR_TOKENS):
                        error_cells.append({
                            "cell": full_coord,
                            "type": ctype,
                            "cached": v_text or "",
                        })

                    # Formula check
                    if f_el is not None:
                        formula_count += 1
                        row_formula_cells.append(full_coord)
                        ftext = (f_el.text or "").strip()
                        if ftext:
                            upper_f = ftext.upper()
                            for tok in OOXML_ERROR_TOKENS:
                                if tok in upper_f:
                                    literal_ref_in_formula.append({
                                        "cell": full_coord,
                                        "formula": ftext,
                                        "token": tok,
                                    })
                            adj[full_coord] = _expand_formula_refs(ftext, sheet_name)
                        if v_text is None:
                            missing_cached_values.append({
                                "cell": full_coord,
                                "formula": ftext,
                                "reason": "missing_<v>",
                            })
                    else:
                        # Plain numeric literal (no formula)
                        if ctype in ("n", "") and v_text is not None:
                            try:
                                float(v_text)
                                row_numeric_literals.append((full_coord, v_text))
                            except ValueError:
                                pass

                if row_is_summary and row_numeric_literals:
                    for coord_lit, val_lit in row_numeric_literals:
                        hardcoded_in_summary.append({
                            "cell": coord_lit,
                            "value": val_lit,
                            "summary_label": row_summary_label,
                            "row_formulas": row_formula_cells,
                        })

        cycles = _find_dag_cycles(adj)

    passed = (
        len(cycles) == 0
        and len(error_cells) == 0
        and len(literal_ref_in_formula) == 0
        and len(hardcoded_in_summary) == 0
    )
    return {
        "passed": passed,
        "formula_count": formula_count,
        "cycles": cycles,
        "error_cells": error_cells,
        "literal_ref_in_formula": literal_ref_in_formula,
        "missing_cached_values": missing_cached_values,
        "hardcoded_in_summary": hardcoded_in_summary,
    }


def build_xlsx_audit_repair_hint(findings: Sequence[Dict[str, Any]]) -> str:
    """
    Live helper wired into `serve.py` repair prompts: inspects findings for
    XLSX/spreadsheet defects (hardcoded totals, circular refs, `#REF!`/`#NAME?`,
    missing `<v>` cached values) and emits a compact deterministic repair directive.
    """
    if not findings:
        return ""
    xlsx_hits = []
    for f in findings:
        blob = f"{f.get('code', '')} {f.get('path', '')} {f.get('detail', '')}".lower()
        if any(k in blob for k in (".xlsx", "xlsx", "formula", "hardcode", "#ref!", "#div/0!", "#name?", "#value!", "circular")):
            xlsx_hits.append(f)
    if not xlsx_hits:
        return ""
    return (
        f"XLSX_DAG_GUARD({len(xlsx_hits)} hits): Replace every hardcoded numeric literal in Total/Subtotal/Summary rows "
        "with live Excel formulas (`=SUM(...)`/`=AVERAGE(...)`), eliminate circular references and OOXML error tokens "
        "(`#REF!`, `#DIV/0!`, `#NAME?`, `#VALUE!`), and run LibreOffice headless recalculation so every `<f>` cell has a fresh `<v>` cache."
    )


def _build_test_xlsx_bytes(sabotage: bool = False) -> bytes:
    """Builds a minimal valid OOXML `.xlsx` archive in memory for deterministic selftests."""
    buf = io.BytesIO()
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
        '</Types>'
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )
    workbook = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Model" sheetId="1" r:id="rId1"/></sheets>'
        '</workbook>'
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/>'
        '</Relationships>'
    )
    shared_strings = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="2" uniqueCount="2">'
        '<si><t>Load kW</t></si>'
        '<si><t>Total</t></si>'
        '</sst>'
    )
    if not sabotage:
        sheet1 = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
            '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1"><v>120</v></c><c r="C1"><v>80</v></c></row>'
            '<row r="2"><c r="A2" t="s"><v>1</v></c>'
            '<c r="B2"><f>SUM(B1:C1)</f><v>200</v></c></row>'
            '</sheetData></worksheet>'
        )
    else:
        # Sabotaged: circular ref B1<->C1, hardcoded Total in B2, missing <v> in C2, #DIV/0! in D2
        sheet1 = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
            '<row r="1"><c r="A1" t="s"><v>0</v></c>'
            '<c r="B1"><f>C1+10</f><v>10</v></c>'
            '<c r="C1"><f>B1+5</f><v>15</v></c></row>'
            '<row r="2"><c r="A2" t="s"><v>1</v></c>'
            '<c r="B2"><v>999</v></c>'
            '<c r="C2"><f>SUM(B1:B1)</f></c>'
            '<c r="D2" t="e"><f>B1/0</f><v>#DIV/0!</v></c></row>'
            '</sheetData></worksheet>'
        )
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/sharedStrings.xml", shared_strings)
        zf.writestr("xl/worksheets/sheet1.xml", sheet1)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 2. NFPA 20 Stationary Fire Pumps Guards (§4.8, §6.2, §11.2.2, §4.26/§4.27)
# ---------------------------------------------------------------------------

def check_nfpa20_fire_pump_curve_and_churn(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Verifies NFPA 20 §6.2.1 (150% overload net head >= 0.65 * H_rated),
    §6.2.2 (net churn <= 1.40 * H_rated), and §4.8 (total churn pressure
    P_net_churn + P_static_suction_max <= P_system_rating, default 175 psi).
    """
    h_rated = float(spec["h_rated_psi"])
    h_overload = float(spec["h_overload_150_psi"])
    h_churn_net = float(spec["h_churn_net_psi"])
    p_suction_max = float(spec.get("p_static_suction_max_psi", 0.0))
    p_rating = float(spec.get("p_system_rating_psi", 175.0))

    min_overload = 0.65 * h_rated
    max_churn_net = 1.40 * h_rated
    p_total_churn = h_churn_net + p_suction_max

    issues: List[str] = []
    if h_overload < min_overload - 1e-6:
        shortfall_pct = (h_overload - min_overload) / min_overload * 100.0
        issues.append(
            f"NFPA 20 §6.2.1 overload shortfall: {h_overload:.2f} psi < 65% rated ({min_overload:.2f} psi, {shortfall_pct:+.2f}%)"
        )
    if h_churn_net > max_churn_net + 1e-6:
        issues.append(
            f"NFPA 20 §6.2.2 net churn excess: {h_churn_net:.2f} psi > 140% rated ({max_churn_net:.2f} psi)"
        )
    if p_total_churn > p_rating + 1e-6:
        over_pct = (p_total_churn - p_rating) / p_rating * 100.0
        issues.append(
            f"NFPA 20 §4.8 total churn overpressure: {h_churn_net:.1f} + {p_suction_max:.1f} = "
            f"{p_total_churn:.1f} psi > {p_rating:.1f} psi rating ({over_pct:+.2f}%)"
        )

    return {
        "passed": len(issues) == 0,
        "min_overload_psi": round(min_overload, 3),
        "max_churn_net_psi": round(max_churn_net, 3),
        "p_total_churn_psi": round(p_total_churn, 3),
        "issues": issues,
    }


def check_nfpa20_diesel_driver_derating(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Verifies NFPA 20 §11.2.2 diesel engine driver altitude & temperature derating:
    - 3% per 1,000 ft above 300 ft (§11.2.2.4)
    - 1% per 10°F above 77°F (§11.2.2.5)
    - HP_derated = HP_nameplate * (1 - (d_alt + d_temp)) >= HP_peak_overload
    """
    hp_nameplate = float(spec["hp_nameplate"])
    hp_peak_req = float(spec["hp_peak_overload_req"])
    elev_ft = float(spec.get("elevation_ft", 300.0))
    temp_f = float(spec.get("ambient_temp_f", 77.0))

    d_alt = max(0.0, (elev_ft - 300.0) / 1000.0) * 0.03
    d_temp = max(0.0, (temp_f - 77.0) / 10.0) * 0.01
    total_derate = d_alt + d_temp
    hp_derated = hp_nameplate * max(0.0, 1.0 - total_derate)
    min_nameplate_req = hp_peak_req / max(1e-6, 1.0 - total_derate)

    issues: List[str] = []
    if hp_derated < hp_peak_req - 1e-6:
        margin_pct = (hp_derated - hp_peak_req) / hp_peak_req * 100.0
        issues.append(
            f"NFPA 20 §11.2.2 diesel driver undersized after {total_derate*100:.2f}% derating "
            f"(alt={d_alt*100:.2f}%, temp={d_temp*100:.2f}%): {hp_derated:.2f} HP < {hp_peak_req:.2f} HP "
            f"({margin_pct:+.2f}%; min nameplate={min_nameplate_req:.2f} HP)"
        )

    return {
        "passed": len(issues) == 0,
        "derating_fraction": round(total_derate, 6),
        "hp_derated": round(hp_derated, 3),
        "min_nameplate_req": round(min_nameplate_req, 3),
        "issues": issues,
    }


def check_nfpa20_jockey_pump_staging(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Verifies NFPA 20 §4.26 (2025 §4.27) & Annex A.14.2.1 jockey pump pressure staging
    and flow-masking trap:
    - P_jockey_stop = P_churn_net + P_suction_min (or user-supplied target)
    - P_jockey_start <= P_jockey_stop - 10 psi
    - P_fire_start <= P_jockey_start - 5 psi (strictly below P_jockey_start)
    - Q_jockey_gpm < Q_1_sprinkler = K_factor * sqrt(P_min_psi)
    """
    p_jockey_stop = float(spec["p_jockey_stop_psi"])
    p_jockey_start = float(spec["p_jockey_start_psi"])
    p_fire_start = float(spec["p_fire_start_psi"])
    q_jockey_gpm = float(spec["q_jockey_gpm"])
    k_factor = float(spec.get("sprinkler_k_factor", 5.6))
    p_min_sprinkler = float(spec.get("sprinkler_p_min_psi", 7.0))

    q_one_sprinkler = k_factor * math.sqrt(max(0.0, p_min_sprinkler))
    issues: List[str] = []

    if p_jockey_stop - p_jockey_start < 10.0 - 1e-6:
        issues.append(
            f"NFPA 20 Annex A.14.2.1 jockey band too narrow: stop-start = "
            f"{p_jockey_stop - p_jockey_start:.1f} psi < 10.0 psi"
        )
    if p_fire_start >= p_jockey_start - 1e-6:
        issues.append(
            f"NFPA 20 jockey staging inverted: P_fire_start ({p_fire_start:.1f} psi) >= "
            f"P_jockey_start ({p_jockey_start:.1f} psi) -> short-cycling fire pump"
        )
    elif p_jockey_start - p_fire_start < 5.0 - 1e-6:
        issues.append(
            f"NFPA 20 fire/jockey start differential too small: "
            f"{p_jockey_start - p_fire_start:.1f} psi < 5.0 psi minimum"
        )
    if q_jockey_gpm >= q_one_sprinkler - 1e-6:
        issues.append(
            f"NFPA 20 §4.26 jockey flow-masking trap: Q_jockey ({q_jockey_gpm:.2f} gpm) >= "
            f"1-sprinkler flow ({q_one_sprinkler:.2f} gpm for K={k_factor} @ {p_min_sprinkler} psi)"
        )

    return {
        "passed": len(issues) == 0,
        "q_one_sprinkler_gpm": round(q_one_sprinkler, 3),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# 3. ASHRAE 62.1 Multi-Zone VRP & ASHRAE 90.1 ERV Guards
# ---------------------------------------------------------------------------

def check_ashrae621_multizone_vrp(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Verifies ASHRAE 62.1 Multi-Zone Recirculating System VRP (§6.2.2, §6.2.5,
    Table 6-2 / 6-4, Table 6-3, Normative Appendix A):
    - Checks E_z = 0.8 for warm ceiling supply (>=15°F above space temp, ceiling return).
    - Computes V_bz, V_oz = V_bz / E_z, Z_pz = V_oz / V_pz for every zone.
    - Flags Table 6-3 invalidation if max(Z_pz) > 0.55.
    - Computes V_ou = D * sum(R_p*P_z) + sum(R_a*A_z), X_s = V_ou / V_ps,
      E_v_appA = 1 + X_s - max(Z_pz), and V_ot_req = V_ou / E_v_appA.
    - Flags claimed V_ot_cfm if below V_ot_req (catches naive V_ot=V_ou or sum(V_oz)).
    """
    zones = spec["zones"]
    diversity = float(spec.get("occupant_diversity_D", 1.0))
    claimed_v_ot = float(spec["claimed_v_ot_cfm"])
    used_table_6_3 = bool(spec.get("used_table_6_3", False))

    sum_rp_pz = 0.0
    sum_ra_az = 0.0
    sum_v_ps = 0.0
    max_z_pz = 0.0
    issues: List[str] = []

    for z in zones:
        zname = str(z.get("name", "zone"))
        rp = float(z["r_p"])
        pz = float(z["p_z"])
        ra = float(z["r_a"])
        az = float(z["a_z"])
        vpz = float(z["v_pz_cfm"])
        ez_claimed = float(z.get("e_z_claimed", 1.0))
        warm_ceil_15f = bool(z.get("warm_ceiling_supply_ge_15f_ceiling_return", False))

        ez_true = 0.8 if warm_ceil_15f else ez_claimed
        if warm_ceil_15f and ez_claimed > 0.8 + 1e-6:
            issues.append(
                f"ASHRAE 62.1 Table 6-2/6-4 E_z trap in {zname}: claimed E_z={ez_claimed:.2f} "
                f"for warm ceiling supply >=15°F (must be 0.80 -> -20.0% under-ventilation)"
            )

        v_bz = rp * pz + ra * az
        v_oz = v_bz / max(1e-6, ez_true)
        z_pz = v_oz / max(1e-6, vpz)
        max_z_pz = max(max_z_pz, z_pz)
        sum_rp_pz += rp * pz
        sum_ra_az += ra * az
        sum_v_ps += vpz

    v_ou = diversity * sum_rp_pz + sum_ra_az
    x_s = v_ou / max(1e-6, sum_v_ps)

    if used_table_6_3 and max_z_pz > 0.55 + 1e-6:
        issues.append(
            f"ASHRAE 62.1 Table 6-3 invalid: max(Z_pz)={max_z_pz:.4f} > 0.55 (must use Normative Appendix A)"
        )

    e_v_app_a = max(0.05, 1.0 + x_s - max_z_pz)
    v_ot_req = v_ou / e_v_app_a

    if claimed_v_ot < v_ot_req * (1.0 - 0.01):
        err_pct = (claimed_v_ot - v_ot_req) / v_ot_req * 100.0
        issues.append(
            f"ASHRAE 62.1 §6.2.5.4 V_ot under-ventilation: claimed {claimed_v_ot:.1f} cfm < "
            f"required {v_ot_req:.1f} cfm (V_ou={v_ou:.1f}, E_v={e_v_app_a:.4f}, {err_pct:+.2f}%)"
        )

    return {
        "passed": len(issues) == 0,
        "v_ou_cfm": round(v_ou, 2),
        "x_s": round(x_s, 4),
        "max_z_pz": round(max_z_pz, 4),
        "e_v_appendix_a": round(e_v_app_a, 4),
        "v_ot_req_cfm": round(v_ot_req, 2),
        "issues": issues,
    }


def check_ashrae901_erv_effectiveness(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Verifies ASHRAE 90.1 §6.5.6.1 ERV Enthalpy Recovery Ratio (ERR_H):
    - ERR_H = (h_OA - h_SA) / (h_OA - h_EA) >= min_err (default 0.50 cooling; 0.60 dwelling heating).
    - Catches sensible-only core confusion in humid cooling design (eps_latent = 0).
    - Checks ASHRAE 62.1 Class 2 exhaust cross-leakage (EATR) <= 10%.
    """
    h_oa = float(spec["h_oa_btu_lb"])
    h_sa = float(spec["h_sa_btu_lb"])
    h_ea = float(spec["h_ea_btu_lb"])
    min_err = float(spec.get("min_err_required", 0.50))
    eatr_frac = float(spec.get("class2_eatr_fraction", 0.0))

    denom = h_oa - h_ea
    if abs(denom) < 1e-6:
        return {
            "passed": False,
            "err_h": 0.0,
            "issues": ["ASHRAE 90.1 ERV mild-day/zero-delta-h trap: |h_OA - h_EA| ~ 0"],
        }

    err_h = (h_oa - h_sa) / denom
    issues: List[str] = []

    if err_h < min_err - 1e-6:
        shortfall_pp = (err_h - min_err) * 100.0
        issues.append(
            f"ASHRAE 90.1 §6.5.6.1 ERR_H non-compliant: {err_h*100:.2f}% < {min_err*100:.1f}% "
            f"({shortfall_pp:+.2f} pp; sensible-only core trap in humid cooling?)"
        )
    if eatr_frac > 0.10 + 1e-6:
        issues.append(
            f"ASHRAE 62.1 Class 2 exhaust cross-leakage (EATR) violation: "
            f"{eatr_frac*100:.2f}% > 10.0% cap"
        )

    return {
        "passed": len(issues) == 0,
        "err_h": round(err_h, 4),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# 4. Unified Wave 85 Guard Entrypoint & Selftest
# ---------------------------------------------------------------------------

def run_wave85_xlsx_nfpa20_ashrae621_guard(
    xlsx_spec: Optional[Any] = None,
    nfpa20_curve_spec: Optional[Dict[str, Any]] = None,
    nfpa20_diesel_spec: Optional[Dict[str, Any]] = None,
    nfpa20_jockey_spec: Optional[Dict[str, Any]] = None,
    ashrae621_spec: Optional[Dict[str, Any]] = None,
    ashrae901_erv_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking_errors: List[Dict[str, str]] = []
    details: Dict[str, Any] = {}

    if xlsx_spec is not None:
        r = audit_xlsx_formula_dag(xlsx_spec)
        details["xlsx_dag"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "XLSX_FORMULA_DAG_OR_HARDCODE_ERROR",
                "detail": (
                    f"cycles={len(r['cycles'])}, errors={len(r['error_cells'])}, "
                    f"hardcoded_summary={len(r['hardcoded_in_summary'])}, "
                    f"missing_cache={len(r['missing_cached_values'])}"
                ),
            })

    if nfpa20_curve_spec is not None:
        r = check_nfpa20_fire_pump_curve_and_churn(nfpa20_curve_spec)
        details["nfpa20_curve"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "NFPA20_CURVE_OR_CHURN_OVERPRESSURE",
                "detail": "; ".join(r["issues"]),
            })

    if nfpa20_diesel_spec is not None:
        r = check_nfpa20_diesel_driver_derating(nfpa20_diesel_spec)
        details["nfpa20_diesel"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "NFPA20_DIESEL_DERATING_UNDERSIZED",
                "detail": "; ".join(r["issues"]),
            })

    if nfpa20_jockey_spec is not None:
        r = check_nfpa20_jockey_pump_staging(nfpa20_jockey_spec)
        details["nfpa20_jockey"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "NFPA20_JOCKEY_STAGING_OR_MASKING_TRAP",
                "detail": "; ".join(r["issues"]),
            })

    if ashrae621_spec is not None:
        r = check_ashrae621_multizone_vrp(ashrae621_spec)
        details["ashrae621_vrp"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "ASHRAE621_MULTIZONE_VRP_UNDERVENTILATION",
                "detail": "; ".join(r["issues"]),
            })

    if ashrae901_erv_spec is not None:
        r = check_ashrae901_erv_effectiveness(ashrae901_erv_spec)
        details["ashrae901_erv"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "ASHRAE901_ERV_ERR_OR_LEAKAGE_VIOLATION",
                "detail": "; ".join(r["issues"]),
            })

    return {
        "passed": len(blocking_errors) == 0,
        "blocking_errors": blocking_errors,
        "details": details,
    }


def run_wave85_selftest() -> Dict[str, Any]:
    clean_xlsx = _build_test_xlsx_bytes(sabotage=False)
    bad_xlsx = _build_test_xlsx_bytes(sabotage=True)

    clean_res = run_wave85_xlsx_nfpa20_ashrae621_guard(
        xlsx_spec=clean_xlsx,
        nfpa20_curve_spec={
            "h_rated_psi": 100.0,
            "h_overload_150_psi": 68.0,
            "h_churn_net_psi": 118.0,
            "p_static_suction_max_psi": 50.0,
            "p_system_rating_psi": 175.0,
        },
        nfpa20_diesel_spec={
            "hp_nameplate": 230.0,
            "hp_peak_overload_req": 185.0,
            "elevation_ft": 5300.0,
            "ambient_temp_f": 107.0,
        },
        nfpa20_jockey_spec={
            "p_jockey_stop_psi": 165.0,
            "p_jockey_start_psi": 155.0,
            "p_fire_start_psi": 148.0,
            "q_jockey_gpm": 10.0,
            "sprinkler_k_factor": 5.6,
            "sprinkler_p_min_psi": 7.0,
        },
        ashrae621_spec={
            "occupant_diversity_D": 0.70,
            "claimed_v_ot_cfm": 1950.0,
            "used_table_6_3": True,
            "zones": [
                {"name": "OpenOffice", "r_p": 5.0, "p_z": 50, "r_a": 0.06, "a_z": 10000, "v_pz_cfm": 8000, "e_z_claimed": 1.0},
                {"name": "PrivOffice", "r_p": 5.0, "p_z": 10, "r_a": 0.06, "a_z": 2000, "v_pz_cfm": 1600, "e_z_claimed": 1.0},
                {"name": "ConfRoom", "r_p": 5.0, "p_z": 50, "r_a": 0.06, "a_z": 1000, "v_pz_cfm": 620, "e_z_claimed": 1.0},
            ],
        },
        ashrae901_erv_spec={
            "h_oa_btu_lb": 41.3,
            "h_sa_btu_lb": 33.8,
            "h_ea_btu_lb": 28.1,
            "min_err_required": 0.50,
            "class2_eatr_fraction": 0.04,
        },
    )
    assert clean_res["passed"], f"Wave 85 clean selftest failed: {clean_res['blocking_errors']}"

    bad_res = run_wave85_xlsx_nfpa20_ashrae621_guard(
        xlsx_spec=bad_xlsx,
        nfpa20_curve_spec={
            "h_rated_psi": 100.0,
            "h_overload_150_psi": 58.0,   # -10.77% shortfall
            "h_churn_net_psi": 122.0,
            "p_static_suction_max_psi": 65.0,  # 187 > 175 psi
            "p_system_rating_psi": 175.0,
        },
        nfpa20_diesel_spec={
            "hp_nameplate": 200.0,        # derates to 164.0 < 185.0 (-11.35%)
            "hp_peak_overload_req": 185.0,
            "elevation_ft": 5300.0,
            "ambient_temp_f": 107.0,
        },
        nfpa20_jockey_spec={
            "p_jockey_stop_psi": 165.0,
            "p_jockey_start_psi": 155.0,
            "p_fire_start_psi": 156.0,    # inverted staging
            "q_jockey_gpm": 16.0,         # >= 14.82 gpm 1-sprinkler flow
            "sprinkler_k_factor": 5.6,
            "sprinkler_p_min_psi": 7.0,
        },
        ashrae621_spec={
            "occupant_diversity_D": 0.70,
            "claimed_v_ot_cfm": 1165.0,   # naive V_ou instead of V_ou / E_v
            "used_table_6_3": True,
            "zones": [
                {"name": "OpenOffice", "r_p": 5.0, "p_z": 50, "r_a": 0.06, "a_z": 10000, "v_pz_cfm": 8000, "e_z_claimed": 1.0},
                {"name": "PrivOffice", "r_p": 5.0, "p_z": 10, "r_a": 0.06, "a_z": 2000, "v_pz_cfm": 1600, "e_z_claimed": 1.0},
                {"name": "ConfRoom", "r_p": 5.0, "p_z": 50, "r_a": 0.06, "a_z": 1000, "v_pz_cfm": 689, "e_z_claimed": 1.0, "warm_ceiling_supply_ge_15f_ceiling_return": True},
            ],
        },
        ashrae901_erv_spec={
            "h_oa_btu_lb": 41.3,
            "h_sa_btu_lb": 38.33,         # sensible-only 60% -> ERR_H = 22.50% < 50%
            "h_ea_btu_lb": 28.1,
            "min_err_required": 0.50,
            "class2_eatr_fraction": 0.14, # > 10% cap
        },
    )
    caught = {e["code"] for e in bad_res["blocking_errors"]}
    expected = {
        "XLSX_FORMULA_DAG_OR_HARDCODE_ERROR",
        "NFPA20_CURVE_OR_CHURN_OVERPRESSURE",
        "NFPA20_DIESEL_DERATING_UNDERSIZED",
        "NFPA20_JOCKEY_STAGING_OR_MASKING_TRAP",
        "ASHRAE621_MULTIZONE_VRP_UNDERVENTILATION",
        "ASHRAE901_ERV_ERR_OR_LEAKAGE_VIOLATION",
    }
    assert expected == caught, f"Wave 85 sabotage mismatch: expected={expected}, got={caught}"

    hint = build_xlsx_audit_repair_hint([{"code": "XLSX_FORMULA_DAG_OR_HARDCODE_ERROR", "path": "boq.xlsx"}])
    assert "XLSX_DAG_GUARD" in hint

    return {
        "passed": True,
        "wave": 85,
        "version": "v10.72",
        "sabotage_caught": len(caught),
        "codes": sorted(caught),
    }


if __name__ == "__main__":
    res = run_wave85_selftest()
    print(f"WAVE 85 SELFTEST PASSED: {res}")
