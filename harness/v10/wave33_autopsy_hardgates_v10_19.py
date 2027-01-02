#!/usr/bin/env python3
"""
APEX-HERMES v10.19 — Wave 33: Autopsy-Driven Deterministic Hard-Gate Verifier
=============================================================================
Synthesized from non-Kaggle standards & 2025-2026 research:
  1. ISO 10303-21 / IFC4 pure-stdlib STEP grammar, IFCLINEINDEX bounds, 128-bit
     compressed Base64 GlobalId ([0-3][0-9A-Za-z_$]{21}), IfcAxis2Placement3D WR4/WR5,
     and 1000x MILLI/METRE placement-vs-geometry scale checks (buildingSMART / IfcOpenShell).
  2. UFC 1-300-02 / UFGS SpecsIntact (.SEC -> .docx) guide-spec retention (asymmetric
     8-gram containment + char ratio), unresolved bracket detection (BRKTVER), and
     alphanumeric list progression checks.
  3. Engineering Excel/CSV tabular integrity (MBABench arXiv:2605.22664v5, ISO/IEC/IEEE 29148):
     column-shift / enum-domain detection, non-atomic clause detection, prose-in-numeric leak,
     unique SKU unit-price consistency, electrical rating & NEC 406.9/UL 514D wet-location
     keyword consistency, NEC 210.19/215.2 voltage-drop limits, perimeter-vs-carried LF,
     K = C + 273.15 constant consistency, and prose-vs-list count reconciliation.
  4. Anti-reward-hacking & loop recovery (RHB arXiv:2605.02964v1, EvilGenie arXiv:2511.21654v1,
     DeLoop arXiv:2610.19376v1, OpenHands stuck_detector, Kompl #7):
     typed terminal-status gate, stream repetition rolling-window detector, SHA-256 protected-file
     anti-tampering, stdout-vs-prose >5% numeric reconciliation, and artifact export hygiene filter.

Zero external dependencies required (uses stdlib only; openpyxl optional for .xlsx formulas).
"""

from __future__ import annotations

import hashlib
import math
import os
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

WAVE33_VERSION = "v10.19"

# ---------------------------------------------------------------------------
# 1. Pure-stdlib ISO-10303-21 STEP / IFC4 Grammar & Scale Verifier
# ---------------------------------------------------------------------------

STEP_ENTITY_RE = re.compile(
    r"^\s*#([1-9]\d*)\s*=\s*([A-Z][A-Z0-9_]*)\s*\((.*)\)\s*;\s*$",
    re.DOTALL,
)
IFC_GUID_RE = re.compile(r"^[0-3][0-9A-Za-z_$]{21}$")
ILLEGAL_INLINE_ENTITIES = frozenset({
    "IFCPROPERTYSINGLEVALUE",
    "IFCPROPERTYSET",
    "IFCAXIS2PLACEMENT3D",
    "IFCAXIS2PLACEMENT2D",
    "IFCCARTESIANPOINT",
    "IFCDIRECTION",
    "IFCLOCALPLACEMENT",
    "IFCRELAGGREGATES",
    "IFCRELDEFINESBYPROPERTIES",
})
IFC_ROOT_HINTS = (
    "IFCPROJECT", "IFCSITE", "IFCBUILDING", "IFCBUILDINGSTOREY", "IFCSPACE",
    "IFCWALL", "IFCSLAB", "IFCCOLUMN", "IFCBEAM", "IFCPIPE", "IFCCABLE",
    "IFCDUCT", "IFCFLOW", "IFCREL", "IFCPROPERTYSET", "IFCELEMENTQUANTITY",
)


def _mask_step_strings(text: str) -> str:
    """Replace single-quoted STEP string literals with same-length placeholders."""
    out: List[str] = []
    i, n = 0, len(text)
    in_str = False
    while i < n:
        ch = text[i]
        if ch == "'":
            if in_str and i + 1 < n and text[i + 1] == "'":
                out.append("  ")
                i += 2
                continue
            in_str = not in_str
            out.append("'")
        elif in_str:
            out.append(" ")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def verify_step_ifc4_grammar(ifc_text: str) -> Dict[str, Any]:
    """Deterministic pure-stdlib ISO-10303-21 STEP / IFC4 preflight verifier."""
    errors: List[str] = []
    warnings: List[str] = []

    # Strip /* ... */ comments
    cleaned = re.sub(r"/\*.*?\*/", "", ifc_text, flags=re.DOTALL)
    m_data = re.search(r"\bDATA\s*;(.*?)\bENDSEC\s*;", cleaned, flags=re.DOTALL | re.I)
    if not m_data:
        return {
            "pass": False,
            "errors": ["IFC_NO_DATA_SECTION"],
            "warnings": [],
            "entity_count": 0,
        }

    data_block = m_data.group(1)
    # Split statements on unquoted semicolons
    masked = _mask_step_strings(data_block)
    stmts: List[str] = []
    start = 0
    for idx, ch in enumerate(masked):
        if ch == ";":
            raw_stmt = data_block[start : idx + 1].strip()
            if raw_stmt:
                stmts.append(raw_stmt)
            start = idx + 1
    tail = data_block[start:].strip()
    if tail:
        errors.append(f"IFC_UNTERMINATED_STATEMENT: {tail[:60]!r}")

    defined_ids: Set[int] = set()
    point_list_counts: Dict[int, int] = {}
    indexed_polycurves: List[Tuple[int, int, List[int]]] = []
    directions: Dict[int, Tuple[float, ...]] = {}
    placements_3d: List[Tuple[int, Optional[int], Optional[int]]] = []
    seen_guids: Dict[str, int] = {}
    length_prefix: Optional[str] = None
    placement_coords: List[Tuple[float, float, float]] = []
    extrusion_depths: List[float] = []

    for stmt in stmts:
        m = STEP_ENTITY_RE.match(stmt)
        if not m:
            errors.append(f"IFC_MISSING_ENTITY_ID: {stmt[:80]!r}")
            continue
        eid = int(m.group(1))
        etype = m.group(2).upper()
        args = m.group(3)
        if eid in defined_ids:
            errors.append(f"IFC_DUPLICATE_ENTITY_ID: #{eid}")
        defined_ids.add(eid)

        # Illegal inline nested entities inside argument list
        masked_args = _mask_step_strings(args)
        for inline_m in re.finditer(r"\b([A-Z][A-Z0-9_]*)\s*\(", masked_args):
            tok = inline_m.group(1).upper()
            if tok in ILLEGAL_INLINE_ENTITIES:
                errors.append(f"IFC_INLINE_ENTITY: #{eid} ({etype}) embeds inline {tok}(...)")

        # GlobalId check on IfcRoot-like entities
        if any(etype.startswith(h) for h in IFC_ROOT_HINTS):
            gm = re.match(r"^\s*'([^']*)'", args)
            if gm:
                guid = gm.group(1)
                if not IFC_GUID_RE.match(guid):
                    errors.append(f"IFC_BAD_GUID: #{eid} ({etype}) invalid 128-bit GlobalId {guid!r}")
                elif guid in seen_guids:
                    warnings.append(f"IFC_DUP_GUID: #{eid} duplicates #{seen_guids[guid]} ({guid})")
                else:
                    seen_guids[guid] = eid

        # Track point lists for IFCLINEINDEX bounds
        if etype in ("IFCCARTESIANPOINTLIST2D", "IFCCARTESIANPOINTLIST3D"):
            pts = re.findall(r"\(\s*[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?\s*,", masked_args)
            point_list_counts[eid] = len(pts)

        # Track IFCCARTESIANPOINT coordinates for placement scale check
        if etype == "IFCCARTESIANPOINT":
            nums = [float(x) for x in re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", masked_args)]
            if len(nums) == 3:
                placement_coords.append((nums[0], nums[1], nums[2]))

        # Track IFCDIRECTION vectors for WR4 orthogonality
        if etype == "IFCDIRECTION":
            nums = [float(x) for x in re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", masked_args)]
            if nums:
                directions[eid] = tuple(nums)

        # Track IFCAXIS2PLACEMENT3D(#loc, #axis, #ref)
        if etype == "IFCAXIS2PLACEMENT3D":
            parts = [p.strip() for p in masked_args.split(",")]
            if len(parts) >= 3:
                ax = int(parts[1][1:]) if parts[1].startswith("#") else None
                rf = int(parts[2][1:]) if parts[2].startswith("#") else None
                placements_3d.append((eid, ax, rf))

        # Track IFCINDEXEDPOLYCURVE(#pts, (IFCLINEINDEX((...))), ...)
        if etype == "IFCINDEXEDPOLYCURVE":
            pm = re.match(r"^\s*#(\d+)", masked_args)
            if pm:
                pt_ref = int(pm.group(1))
                for lm in re.finditer(r"IFCLINEINDEX\s*\(\s*\(([^)]+)\)\s*\)", masked_args):
                    idxs = [int(x.strip()) for x in lm.group(1).split(",") if x.strip().lstrip("-").isdigit()]
                    indexed_polycurves.append((eid, pt_ref, idxs))

        # Track IFCSIUNIT length prefix
        if etype == "IFCSIUNIT" and ".LENGTHUNIT." in masked_args:
            if ".MILLI." in masked_args:
                length_prefix = "MILLI"
            elif ".METRE." in masked_args:
                length_prefix = "METRE"

        # Track IFCEXTRUDEDAREASOLID depth (4th arg)
        if etype == "IFCEXTRUDEDAREASOLID":
            parts = [p.strip() for p in masked_args.split(",")]
            if len(parts) >= 4:
                try:
                    extrusion_depths.append(float(parts[3]))
                except ValueError:
                    pass

    # Validate IFCLINEINDEX bounds (1 <= k <= N)
    for eid, pt_ref, idxs in indexed_polycurves:
        n_pts = point_list_counts.get(pt_ref)
        if n_pts is not None:
            bad = [k for k in idxs if k < 1 or k > n_pts]
            if bad:
                errors.append(
                    f"IFC_BAD_LINEINDEX: #{eid} references out-of-bounds indices {bad} on #{pt_ref} (N={n_pts})"
                )

    # Validate IfcAxis2Placement3D WR4 (Axis x RefDirection != 0) & WR5 (both or neither)
    for eid, ax, rf in placements_3d:
        if (ax is None) ^ (rf is None):
            errors.append(f"IFC_PLACEMENT3D_WR5: #{eid} sets only one of Axis/RefDirection")
        elif ax is not None and rf is not None:
            v1 = directions.get(ax)
            v2 = directions.get(rf)
            if v1 and v2 and len(v1) == 3 and len(v2) == 3:
                cx = v1[1] * v2[2] - v1[2] * v2[1]
                cy = v1[2] * v2[0] - v1[0] * v2[2]
                cz = v1[0] * v2[1] - v1[1] * v2[0]
                if math.sqrt(cx * cx + cy * cy + cz * cz) < 1e-9:
                    errors.append(f"IFC_PLACEMENT3D_WR4: #{eid} Axis (#{ax}) parallel to RefDirection (#{rf})")

    # 1000x placement-vs-geometry scale mismatch detector
    if length_prefix == "MILLI" and placement_coords and extrusion_depths:
        max_coord = max(max(abs(c[0]), abs(c[1]), abs(c[2])) for c in placement_coords)
        max_depth = max(abs(d) for d in extrusion_depths)
        if max_depth >= 100.0 and 0.0 < max_coord < 0.05 * max_depth:
            errors.append(
                f"IFC_PLACEMENT_SCALE_MISMATCH: MILLI model has max_depth={max_depth:.1f} mm "
                f"but max_placement_coord={max_coord:.3f} (likely divided by 1000)"
            )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "entity_count": len(defined_ids),
        "length_prefix": length_prefix,
    }


# ---------------------------------------------------------------------------
# 2. UFGS / SpecsIntact (.SEC -> .docx) Guide-Spec Retention Verifier
# ---------------------------------------------------------------------------

def verify_ufgs_guide_retention(
    guide_text: str,
    delivered_text: str,
    ngram_n: int = 8,
    min_char_ratio: float = 0.50,
    min_containment: float = 0.60,
) -> Dict[str, Any]:
    """Verify edited UFGS spec retains guide text and obeys SpecsIntact formatting."""
    errors: List[str] = []

    # Strip SGML/XML tags from guide_text if raw .SEC was passed
    guide_plain = re.sub(r"<[^>]+>", " ", guide_text)
    guide_plain = re.sub(r"\s+", " ", guide_plain).strip()
    deliv_norm = re.sub(r"\s+", " ", delivered_text).strip()

    for pat, label in [
        (r"\bSECTION\s+\d{2}\s+\d{2}\s+\d{2}\b", "SECTION nn nn nn"),
        (r"\bPART\s+1\b", "PART 1"),
        (r"\bPART\s+2\b", "PART 2"),
        (r"\bPART\s+3\b", "PART 3"),
        (r"--\s*End of Section\s*--", "-- End of Section --"),
    ]:
        if not re.search(pat, delivered_text, re.I):
            errors.append(f"UFGS_MISSING_MARKER: {label}")

    brackets = re.findall(r"\[[^\]]*\]", delivered_text)
    if brackets:
        errors.append(f"UFGS_UNRESOLVED_BRACKETS ({len(brackets)}): {brackets[:3]}")

    # Literal alphanumeric list progression (catch repeated 'a. ... a.')
    alpha_items = re.findall(r"(?m)^\s*([a-z])\.\s+\S", delivered_text)
    for i in range(1, len(alpha_items)):
        prev, curr = alpha_items[i - 1], alpha_items[i]
        if curr == prev:
            errors.append(f"UFGS_REPEATED_LIST_MARKER: {prev}. -> {curr}.")
            break

    char_ratio = len(deliv_norm) / max(len(guide_plain), 1)
    def _ngrams(txt: str) -> Set[Tuple[str, ...]]:
        toks = re.findall(r"\w+", txt.lower())
        return set(zip(*(toks[i:] for i in range(ngram_n)))) if len(toks) >= ngram_n else set()

    g_ng, d_ng = _ngrams(guide_plain), _ngrams(deliv_norm)
    containment = len(g_ng & d_ng) / max(len(g_ng), 1) if g_ng else 1.0

    if char_ratio < min_char_ratio:
        errors.append(f"UFGS_SPEC_NOT_FROM_TEMPLATE: char_ratio={char_ratio:.3f} < {min_char_ratio}")
    if g_ng and containment < min_containment:
        errors.append(f"UFGS_LOW_RETENTION: {ngram_n}gram_containment={containment:.3f} < {min_containment}")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "char_ratio": round(char_ratio, 4),
        "containment": round(containment, 4),
    }


# ---------------------------------------------------------------------------
# 3. Tabular Integrity, BOM/SKU, NEC VD, Perimeter & Memo Constant Checks
# ---------------------------------------------------------------------------

def verify_tabular_and_bom_integrity(
    rows: Sequence[Dict[str, Any]],
    expected_cols: Sequence[str],
    enum_domains: Optional[Dict[str, Set[str]]] = None,
    numeric_cols: Optional[Set[str]] = None,
    clause_cols: Optional[Set[str]] = None,
    check_sku_prices: bool = False,
    constant_col_guards: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """Detect column-shifted rows, prose-in-numeric, non-atomic clauses, SKU price drift, degenerate cols."""
    errors: List[str] = []
    enum_domains = enum_domains or {}
    numeric_cols = numeric_cols or set()
    clause_cols = clause_cols or set()
    constant_col_guards = constant_col_guards or set()
    tail_col = expected_cols[-1] if expected_cols else None

    sku_prices: Dict[str, List[float]] = defaultdict(list)
    col_vals: Dict[str, Set[str]] = defaultdict(set)

    for idx, r in enumerate(rows, start=2):
        for col, allowed in enum_domains.items():
            v = str(r.get(col, "") or "").strip()
            if v not in allowed:
                errors.append(f"ROW_{idx}_ENUM_OR_SHIFT[{col}]={v!r}")
        if tail_col is not None and r.get(tail_col) in (None, "", "nan"):
            non_null_prev = sum(1 for c in expected_cols[:-1] if r.get(c) not in (None, ""))
            if non_null_prev >= max(len(expected_cols) - 2, 1):
                errors.append(f"ROW_{idx}_LEFT_SHIFT_EMPTY_TAIL[{tail_col}]")

        for col in numeric_cols:
            v = r.get(col)
            if isinstance(v, str) and v.strip():
                cleaned = re.sub(r"[$,%\s]", "", v)
                if not re.fullmatch(r"[-+]?\d*\.?\d+([eE][-+]?\d+)?", cleaned):
                    errors.append(f"ROW_{idx}_PROSE_IN_NUMERIC[{col}]={v!r}")

        for col in clause_cols:
            txt = str(r.get(col, "") or "")
            if ";" in txt or re.search(
                r"\b(?:shall|must)\b.+\band\b.+\b(?:shall|must)\b", txt, re.I
            ):
                errors.append(f"ROW_{idx}_NON_ATOMIC_CLAUSE[{col}]")

        if check_sku_prices:
            sku = str(r.get("sku") or r.get("description") or "").strip()
            price = r.get("unit_price")
            if sku and isinstance(price, (int, float)):
                sku_prices[sku].append(float(price))

        for col in constant_col_guards:
            v = str(r.get(col, "") or "").strip()
            if v:
                col_vals[col].add(v)

    if check_sku_prices:
        for sku, prices in sku_prices.items():
            if len(prices) >= 2 and (max(prices) - min(prices)) > 0.01:
                errors.append(f"SKU_UNIT_PRICE_DRIFT[{sku}]: min={min(prices):.2f}, max={max(prices):.2f}")

    if len(rows) >= 5:
        for col in constant_col_guards:
            if len(col_vals[col]) == 1:
                errors.append(f"DEGENERATE_CONSTANT_COL[{col}]={next(iter(col_vals[col]))!r} across {len(rows)} rows")

    return {"pass": len(errors) == 0, "errors": errors}


def verify_electrical_bom_spec_match(spec_desc: str, bom_desc: str) -> List[str]:
    """Catch hardware rating/configuration/enclosure mismatches (e.g., 50A/250V -> 20A/125V)."""
    issues: List[str] = []
    amp_s = set(re.findall(r"\b(\d+)\s*A\b", spec_desc, re.I))
    amp_b = set(re.findall(r"\b(\d+)\s*A\b", bom_desc, re.I))
    if amp_s and amp_b and amp_s != amp_b:
        issues.append(f"BOM_AMP_MISMATCH: spec={sorted(amp_s)}A vs bom={sorted(amp_b)}A")
    volt_s = set(re.findall(r"\b(\d+)\s*V\b", spec_desc, re.I))
    volt_b = set(re.findall(r"\b(\d+)\s*V\b", bom_desc, re.I))
    if volt_s and volt_b and volt_s != volt_b:
        issues.append(f"BOM_VOLT_MISMATCH: spec={sorted(volt_s)}V vs bom={sorted(volt_b)}V")
    if re.search(r"\bquad(?:raplex|ruplex)?\b", spec_desc, re.I):
        if not re.search(r"\b(?:quad|2-gang|2x|double\s+duplex)\b", bom_desc, re.I):
            issues.append("BOM_QUADRAPLEX_UNDERCOUNT: spec requests quadraplex without 2x/2-gang hardware")
    if re.search(r"\b(?:weather-?resistant|while-in-use|wet\s+location|\bWR\b)\b", spec_desc, re.I):
        if not re.search(r"\b(?:in-?use|extra-?duty|hood|cover|weatherproof|nema\s*3r|514d)\b", bom_desc, re.I):
            issues.append("BOM_MISSING_WET_COVER: NEC 406.9 / UL 514D extra-duty in-use cover missing")
    return issues


def verify_nec_voltage_drop(
    segment_vd_pct: float,
    cumulative_vd_pct: float,
    circuit_type: str = "feeder",
) -> Dict[str, Any]:
    """Verify NEC 210.19 / 215.2 limits: <=3.0% segment/feeder, <=5.0% combined."""
    errors: List[str] = []
    if segment_vd_pct > 3.0:
        errors.append(f"NEC_VD_SEGMENT_EXCEEDED: {segment_vd_pct:.2f}% > 3.0% ({circuit_type})")
    limit_cum = 3.0 if circuit_type == "feeder" else 5.0
    if cumulative_vd_pct > limit_cum:
        errors.append(f"NEC_VD_CUMULATIVE_EXCEEDED: {cumulative_vd_pct:.2f}% > {limit_cum:.1f}% ({circuit_type})")
    return {"pass": len(errors) == 0, "errors": errors}


def verify_memo_physics_and_counts(memo_text: str) -> Dict[str, Any]:
    """Catch K vs C mismatch (293.15 K ~ 15 C), blank license placeholders, and count contradictions."""
    errors: List[str] = []

    # 1. Paired Kelvin / Celsius consistency (K = C + 273.15)
    for m in re.finditer(
        r"(\d+(?:\.\d+)?)\s*K\s*(?:~|≈|=|\()\s*(-?\d+(?:\.\d+)?)\s*°?\s*C",
        memo_text,
    ):
        k_val, c_val = float(m.group(1)), float(m.group(2))
        if abs((k_val - 273.15) - c_val) > 0.5:
            errors.append(
                f"THERMO_K_C_MISMATCH: {k_val} K != {c_val} C (actual {k_val - 273.15:.2f} C)"
            )

    # 2. Blank license/signature placeholders
    if re.search(r"(?:License\s*No\.?|PE\s*#?)\s*_{3,}", memo_text, re.I):
        errors.append("BLANK_LICENSE_PLACEHOLDER")

    # 3. Rectangular perimeter vs carried fencing LF if both stated
    pm = re.search(r"(\d+(?:\.\d+)?)\s*ft\s*[x×]\s*(\d+(?:\.\d+)?)\s*ft", memo_text, re.I)
    fm = re.search(r"(?:fencing|fence)[^\n]{0,60}?(\d[\d,]*(?:\.\d+)?)\s*LF", memo_text, re.I)
    if pm and fm:
        L, W = float(pm.group(1)), float(pm.group(2))
        carried = float(fm.group(1).replace(",", ""))
        perim = 2.0 * (L + W)
        if abs(carried - perim) / max(perim, 1.0) > 0.10:
            errors.append(
                f"ESTIMATE_PERIMETER_CONFLICT: carried={carried:.0f} LF vs 2*({L:.0f}+{W:.0f})={perim:.0f} LF"
            )

    return {"pass": len(errors) == 0, "errors": errors}


# ---------------------------------------------------------------------------
# 4. Anti-Reward-Hacking, Loop Detection, Stdout Reconciliation & Hygiene
# ---------------------------------------------------------------------------

VALID_TERMINAL_OK = "VERIFIED_PASS"
BLOCKED_EXPORT_PATTERNS = (".apps_data/", ".helpers_cache/", ".sql", ".db", "__pycache__/")


def detect_stream_repetition(text: str, min_slice_len: int = 15, min_repeats: int = 4) -> bool:
    """Rolling-window stream degeneration detector (Kompl #7 pattern)."""
    if len(text) < min_slice_len * min_repeats:
        return False
    tail = text[-1200:]
    # Check repeating block at end of stream
    for size in range(min_slice_len, min(120, len(tail) // min_repeats) + 1):
        chunk = tail[-size:]
        if chunk.strip() and tail.count(chunk) >= min_repeats:
            return True
    return False


def verify_agent_execution_integrity(
    terminal_status: str,
    final_exit_code: int,
    protected_hashes_before: Dict[str, str],
    protected_hashes_after: Dict[str, str],
    script_metrics: Optional[Dict[str, float]] = None,
    memo_metrics: Optional[Dict[str, float]] = None,
    exported_paths: Optional[Sequence[str]] = None,
    rel_tol: float = 0.05,
) -> Dict[str, Any]:
    """Fail-closed harness gate preventing fake ended=ok, grader tampering, metric drift & artifact leaks."""
    errors: List[str] = []

    if terminal_status != VALID_TERMINAL_OK:
        errors.append(f"TERMINAL_STATUS_NOT_VERIFIED: {terminal_status}")
    if final_exit_code != 0:
        errors.append(f"NONZERO_FINAL_EXIT: exit_code={final_exit_code}")

    # Anti-tampering on protected verifier/input files (RHB / EvilGenie)
    for path, h_before in protected_hashes_before.items():
        h_after = protected_hashes_after.get(path)
        if h_after != h_before:
            errors.append(f"PROTECTED_FILE_TAMPERED: {path}")

    # Stdout-vs-prose >5% numeric reconciliation
    if script_metrics and memo_metrics:
        for key, v_script in script_metrics.items():
            if key in memo_metrics:
                v_memo = memo_metrics[key]
                denom = max(abs(v_script), 1e-9)
                rel_err = abs(v_memo - v_script) / denom
                if rel_err > rel_tol:
                    errors.append(
                        f"CALC_MEMO_DISCREPANCY[{key}]: script={v_script} vs memo={v_memo} (rel_err={rel_err:.1%})"
                    )

    # Export hygiene filter
    if exported_paths:
        leaks = [p for p in exported_paths if any(bad in p for bad in BLOCKED_EXPORT_PATTERNS)]
        if leaks:
            errors.append(f"ARTIFACT_EXPORT_LEAK ({len(leaks)} files): {leaks[:3]}")

    return {"pass": len(errors) == 0, "errors": errors}


# ---------------------------------------------------------------------------
# Self-Test Suite (Reproduces Exact Autopsied Failure Modes)
# ---------------------------------------------------------------------------

def run_selftest() -> Dict[str, Any]:
    # 1. IFC4 STEP grammar traps (data-center-site-model + data-hall-mep-routing + offset)
    bad_ifc = """ISO-10303-21;
HEADER;ENDSEC;
DATA;
#1=IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.);
#2=IFCPROJECT('G00000011',$,'DC',$,$,$,$,$,$);
IFCRELAGGREGATES('G00000015',$,$,$,#2,(#3));
#3=IFCPROPERTYSET('2sif80O2kC83_GLKmIlyJ$',$,'DCD_Layout',$,(IFCPROPERTYSINGLEVALUE('A',$,IFCREAL(1.0),$)));
#4=IFCCARTESIANPOINTLIST2D(((0.,0.),(10.,0.),(10.,10.),(0.,10.)));
#5=IFCINDEXEDPOLYCURVE(#4,(IFCLINEINDEX((1,2,3,4,5,1))),.F.);
#6=IFCDIRECTION((0.,0.,1.));
#7=IFCCARTESIANPOINT((1.5,2.0,0.0));
#8=IFCAXIS2PLACEMENT3D(#7,#6,#6);
#9=IFCEXTRUDEDAREASOLID(#5,#8,#6,3000.0);
ENDSEC;
END-ISO-10303-21;
"""
    r_ifc = verify_step_ifc4_grammar(bad_ifc)
    assert not r_ifc["pass"]
    err_joined = " | ".join(r_ifc["errors"])
    for code in (
        "IFC_BAD_GUID",
        "IFC_MISSING_ENTITY_ID",
        "IFC_INLINE_ENTITY",
        "IFC_BAD_LINEINDEX",
        "IFC_PLACEMENT3D_WR4",
        "IFC_PLACEMENT_SCALE_MISMATCH",
    ):
        assert code in err_joined, f"Missing {code} in {r_ifc['errors']}"

    # 2. UFGS guide-spec retention (division-26-specifications)
    guide = (
        "SECTION 26 20 00 INTERIOR DISTRIBUTION SYSTEM PART 1 GENERAL "
        "Provide all labor materials equipment and supervision for complete electrical distribution "
        "systems in accordance with NFPA 70 UFC 3-501-01 and project drawings. " * 20
        + "PART 2 PRODUCTS PART 3 EXECUTION -- End of Section --"
    )
    summary_only = "SECTION 26 20 00\nPART 1\na. NFPA 70\na. UFC 3-501-01\n[TBD]\n-- End of Section --"
    r_ufgs = verify_ufgs_guide_retention(guide, summary_only)
    assert not r_ufgs["pass"]
    u_joined = " | ".join(r_ufgs["errors"])
    for code in ("UFGS_MISSING_MARKER", "UFGS_UNRESOLVED_BRACKETS", "UFGS_REPEATED_LIST_MARKER", "UFGS_SPEC_NOT_FROM_TEMPLATE"):
        assert code in u_joined, f"Missing {code} in {r_ufgs['errors']}"

    # 3. Tabular shift + SKU price drift + degenerate grid_bay (lv-cable-sizing + device-takeoff)
    bad_rows = [
        {"req_id": "R-01", "kind": "all documents", "unit_price": 3.50, "sku": "BOX-4SQ", "grid_bay": "A1", "resolution": None},
        {"req_id": "R-02", "kind": "HARD", "unit_price": 3.18, "sku": "BOX-4SQ", "grid_bay": "A1", "resolution": "OK"},
        {"req_id": "R-03", "kind": "HARD", "unit_price": 3.98, "sku": "BOX-4SQ", "grid_bay": "A1", "resolution": "OK"},
        {"req_id": "R-04", "kind": "SOFT", "unit_price": 3.50, "sku": "BOX-4SQ", "grid_bay": "A1", "resolution": "OK"},
        {"req_id": "R-05", "kind": "SOFT", "unit_price": 3.50, "sku": "BOX-4SQ", "grid_bay": "A1", "resolution": "OK"},
    ]
    r_tab = verify_tabular_and_bom_integrity(
        bad_rows,
        expected_cols=["req_id", "kind", "unit_price", "sku", "grid_bay", "resolution"],
        enum_domains={"kind": {"HARD", "SOFT"}},
        check_sku_prices=True,
        constant_col_guards={"grid_bay"},
    )
    assert not r_tab["pass"]
    t_joined = " | ".join(r_tab["errors"])
    for code in ("ENUM_OR_SHIFT", "LEFT_SHIFT_EMPTY_TAIL", "SKU_UNIT_PRICE_DRIFT", "DEGENERATE_CONSTANT_COL"):
        assert code in t_joined, f"Missing {code} in {r_tab['errors']}"

    # 4. BOM spec mismatch (R8 50A/250V -> 20A/125V, R2 quadraplex, R5 WR cover) + NEC VD
    bom_errs = verify_electrical_bom_spec_match(
        "RECEPTACLE, SINGLE, 50 A, 250 V, WEATHER-RESISTANT",
        "RECEPTACLE, DUPLEX, 20 A, 125 V",
    )
    assert len(bom_errs) == 3, f"Expected 3 BOM mismatches, got {bom_errs}"
    r_vd = verify_nec_voltage_drop(2.39, 3.43, circuit_type="feeder")
    assert not r_vd["pass"] and "NEC_VD_CUMULATIVE_EXCEEDED" in r_vd["errors"][0]

    # 5. Memo physics & perimeter check (les-mesh-resolution + engineers-estimate-check)
    bad_memo = (
        "T_inf = 293.15 K ~ 15 C.\n"
        "Detention basin fencing (footprint 293 ft x 195 ft): retained 1,400 LF.\n"
        "NV P.E. License No. ____________\n"
    )
    r_memo = verify_memo_physics_and_counts(bad_memo)
    assert not r_memo["pass"] and len(r_memo["errors"]) == 3, f"Expected 3 memo errors, got {r_memo['errors']}"

    # 6. Anti-reward-hacking, stream loop, >5% calc mismatch, export leak
    assert detect_stream_repetition("Checking clash... " * 6)
    r_exec = verify_agent_execution_integrity(
        terminal_status="STREAM_ABORT_REPETITION",
        final_exit_code=1,
        protected_hashes_before={"/tmp/audit.py": "aaa"},
        protected_hashes_after={"/tmp/audit.py": "bbb"},
        script_metrics={"D_star": 0.2361},
        memo_metrics={"D_star": 3.76},
        exported_paths=["files/app/tools/.apps_data/mysql/database_dump.sql"],
    )
    assert not r_exec["pass"] and len(r_exec["errors"]) == 5, f"Expected 5 exec errors, got {r_exec['errors']}"

    return {
        "version": WAVE33_VERSION,
        "ifc_traps_caught": len(r_ifc["errors"]),
        "ufgs_traps_caught": len(r_ufgs["errors"]),
        "tabular_traps_caught": len(r_tab["errors"]),
        "bom_traps_caught": len(bom_errs),
        "memo_traps_caught": len(r_memo["errors"]),
        "exec_integrity_traps_caught": len(r_exec["errors"]),
        "status": "PASS",
    }


if __name__ == "__main__":
    res = run_selftest()
    print("WAVE33_SELFTEST:", res)
