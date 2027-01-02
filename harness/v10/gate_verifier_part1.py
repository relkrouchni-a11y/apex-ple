#!/usr/bin/env python3
"""APEX-HERMES v10 (Wave 4) — Hardened gate_verifier.py Part 1 upgrades.

Drop-in module providing hardened v10 replacements for:
1. Authority & Revision Graph (`_classify_authority`, `_REV_RE`, `_parse_date_iso`,
   `resolve_authority`, `build_revision_graph`) — fixes `\\b` snake_case bug,
   demotes generic email/memo to `Correspondence (35)`, flags `/Superseded/` and
   quarterly `CEL-YYYY-QN` series, enforces ISO date tie-breaking, and prevents
   authority-blind superseding.
2. Excel Integrity (`check_xlsx`) — replaces fragile regex with `ET.iterparse`,
   catches empty `<v></v>` formula caches, adds `#SPILL!`/`#CALC!`/`#FIELD!`,
   downgrades `#N/A` prose in `sharedStrings.xml` to `WARN`, and reports all
   `NaN`/`Inf` cells without early break.
3. Deliverable Contract (`extract_deliverable_contract`, `verify_deliverable_contract`) —
   fixes relative-path lookbehind, expands extensions, stops dropping
   `template_filled.*`, and enforces `CRITICAL DELIVERABLE_CONTRACT_MISSING`.

Run self-tests locally:
    python3 wave4_gate_verifier_v10_part1.py --selftest
"""
from __future__ import annotations

import dataclasses
import datetime
import io
import math
import pathlib
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from typing import Any

# ---------------------------------------------------------------------------
# 1. Authority & Revision Precedence (V10-REV)
# ---------------------------------------------------------------------------

AUTHORITY_RANK_V10: dict[str, int] = {
    "AHJ_Letter": 100,
    "Executed_ISA": 95,
    "Tariff": 92,
    "Utility_Standard": 90,   # DIS-01, DPS-07, SRP-3
    "Addendum": 80,
    "RFI_Response": 65,
    "Field_Directive": 55,
    "IFC": 45,
    "Correspondence": 35,     # Generic email / memo (demoted below IFC & Field_Directive)
    "Bid": 30,
    "Standard": 25,
    "Permit": 20,
    "Preliminary": 10,
}

# Underscore-safe boundaries: (?<![A-Za-z0-9]) instead of \b so snake_case matches!
_B_START = r"(?<![A-Za-z0-9])"
_B_END = r"(?![A-Za-z0-9])"

_AUTH_PATTERNS_V10: list[tuple[str, re.Pattern[str]]] = [
    ("AHJ_Letter", re.compile(rf"{_B_START}(ahj|building[_\-\s]?official|city[_\-\s]?review|plan[_\-\s]?check[_\-\s]?letter|jurisdiction){_B_END}", re.I)),
    ("Executed_ISA", re.compile(rf"{_B_START}(executed[_\-\s]?isa|interconnection[_\-\s]?agreement|signed[_\-\s]?isa){_B_END}", re.I)),
    ("Tariff", re.compile(rf"{_B_START}(tariff|rule[_\-\s]?21|ieee[_\-\s]?1547){_B_END}", re.I)),
    ("Utility_Standard", re.compile(rf"{_B_START}(dis[_\-]?\d+|dps[_\-]?\d+|srp[_\-]?\d+|cel[_\-]?\d{{4}}[_\-]?q[1-4]){_B_END}", re.I)),
    ("Addendum", re.compile(rf"{_B_START}(addendum|add[_\-\s]?\d+|asi[_\-\s]?\d+|bulletin[_\-\s]?\d*){_B_END}", re.I)),
    ("RFI_Response", re.compile(rf"{_B_START}(rfi[_\-\s]?\d*|rfi[_\-\s]?response|clarification[_\-\s]?\d*){_B_END}", re.I)),
    ("Field_Directive", re.compile(rf"{_B_START}(field[_\-\s]?directive|fcd|ccd|change[_\-\s]?order|co[_\-\s]?\d+|site[_\-\s]?instruction){_B_END}", re.I)),
    ("IFC", re.compile(rf"{_B_START}(ifc|issued[_\-\s]?for[_\-\s]?construction|for[_\-\s]?construction|conformed){_B_END}", re.I)),
    ("Bid", re.compile(rf"{_B_START}(bid|ifb|issued[_\-\s]?for[_\-\s]?bid|tender|pricing){_B_END}", re.I)),
    ("Permit", re.compile(rf"{_B_START}(permit|ifp|issued[_\-\s]?for[_\-\s]?permit|submittal){_B_END}", re.I)),
    ("Preliminary", re.compile(rf"{_B_START}(prelim|preliminary|draft|sd|dd|schematic|design[_\-\s]?dev|30%|60%|basis[_\-\s]?of[_\-\s]?design){_B_END}", re.I)),
    ("Correspondence", re.compile(rf"{_B_START}(email|memo|correspondence|letter|notes|minutes){_B_END}", re.I)),
]

_SUPERSEDED_PATH_RE = re.compile(r"(?:^|/)(superseded|archive|archived|obsolete|old|void|replaced)(?:/|$)", re.I)

_REV_RE_V10 = re.compile(
    rf"{_B_START}(?:rev[_\-\s]?([0-9]+[A-Z]?|[A-Z]{{1,2}})|r([0-9]+)|v(?:er)?[_\-\s]?([0-9]+(?:\.[0-9]+)?)|add[_\-\s]?([0-9]+)|(\d{{4}})[_\-]?q([1-4])){_B_END}",
    re.I,
)

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y%m%d",
    "%m/%d/%Y",
    "%m-%d-%Y",
    "%d-%b-%Y",
    "%d %b %Y",
    "%b %d, %Y",
)


@dataclasses.dataclass
class GateFinding:
    severity: str   # CRITICAL | MAJOR | WARN | INFO
    file: str
    code: str
    detail: str


@dataclasses.dataclass
class ClauseSpec:
    doc_id: str
    authority: str
    revision_date: str
    value: Any
    topic: str = "default"


def _parse_date_iso(raw: str) -> datetime.date:
    """Normalizes ISO, US MM/DD/YYYY, and DD-MMM-YYYY strings to `datetime.date`."""
    s = (raw or "").strip()
    if not s:
        return datetime.date(1900, 1, 1)
    # Strip ISO timestamp suffix if present
    s_short = s[:10] if len(s) >= 10 and s[4] == "-" and s[7] == "-" else s
    for fmt in _DATE_FORMATS:
        try:
            return datetime.datetime.strptime(s_short, fmt).date()
        except ValueError:
            continue
    return datetime.date(1900, 1, 1)


def _classify_authority_v10(rel: str) -> tuple[str, int, list[str], bool]:
    """Classifies a file path using filename first (preventing folder pollution).

    Returns:
        `(primary_class, rank, all_matched_tags, is_superseded_folder)`
    """
    norm = rel.replace("\\", "/")
    is_sup = bool(_SUPERSEDED_PATH_RE.search(norm))
    fname = pathlib.Path(norm).name
    tags: list[str] = []
    for cls, rx in _AUTH_PATTERNS_V10:
        if rx.search(fname):
            tags.append(cls)
    if not tags:
        # Fallback to parent directory hints only if filename had zero signal
        parent = str(pathlib.Path(norm).parent)
        for cls, rx in _AUTH_PATTERNS_V10:
            if rx.search(parent):
                tags.append(cls)
    if not tags:
        return ("Standard", AUTHORITY_RANK_V10["Standard"], ["Standard"], is_sup)
    primary = max(tags, key=lambda c: AUTHORITY_RANK_V10.get(c, 0))
    return (primary, AUTHORITY_RANK_V10[primary], tags, is_sup)


def _extract_rev_key(stem: str) -> tuple[str, tuple[int, int, str]] | None:
    """Extracts `(normalized_stem, sort_key)` for revision grouping."""
    m = _REV_RE_V10.search(stem)
    if not m:
        return None
    norm_stem = _REV_RE_V10.sub("", stem).strip("_- .").lower()
    if m.group(5) and m.group(6):  # Quarterly series e.g. CEL-2025-Q2
        return (norm_stem, (3, int(m.group(5)) * 10 + int(m.group(6)), m.group(0).upper()))
    token = m.group(1) or m.group(2) or m.group(3) or m.group(4) or ""
    if token.isdigit():
        return (norm_stem, (2, int(token), token))
    num_prefix = re.match(r"^(\d+)([A-Z])$", token, re.I)
    if num_prefix:
        return (norm_stem, (2, int(num_prefix.group(1)), num_prefix.group(2).upper()))
    ver_parts = re.match(r"^(\d+)\.(\d+)$", token)
    if ver_parts:
        return (norm_stem, (2, int(ver_parts.group(1)) * 1000 + int(ver_parts.group(2)), token))
    # Alpha revision (A..Z, AA..ZZ)
    return (norm_stem, (1, len(token), token.upper()))


def resolve_authority_v10(
    clauses: list[ClauseSpec], topic: str | None = None
) -> tuple[ClauseSpec, list[str]]:
    """Resolves governing clause by `(authority_rank, iso_date)` within a single topic.

    Returns `(winner, warnings)`. Never lets an unknown authority silently fall
    below `Preliminary` without emitting `AUTH_UNKNOWN`, and warns on exact ties.
    """
    pool = [c for c in clauses if topic is None or c.topic == topic]
    if not pool:
        raise ValueError(f"No clauses available for topic={topic!r}")
    warnings: list[str] = []

    def _key(c: ClauseSpec) -> tuple[int, datetime.date]:
        rank = AUTHORITY_RANK_V10.get(c.authority)
        if rank is None:
            warnings.append(f"AUTH_UNKNOWN: {c.doc_id} has unrecognized authority={c.authority!r}")
            rank = 15  # Above Preliminary (10), below Permit (20)
        return (rank, _parse_date_iso(c.revision_date))

    ranked = sorted(pool, key=_key, reverse=True)
    winner = ranked[0]
    w_key = _key(winner)
    for other in ranked[1:]:
        if _key(other) == w_key and other.value != winner.value:
            warnings.append(
                f"CONFLICT_TIE: {winner.doc_id} ({winner.value}) vs {other.doc_id} ({other.value}) "
                f"share rank={w_key[0]} date={w_key[1]}"
            )
    return winner, warnings


# ---------------------------------------------------------------------------
# 2. Excel Integrity via ET.iterparse (V10-XLSX)
# ---------------------------------------------------------------------------

EXCEL_ERRORS_V10: set[str] = {
    "#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!",
    "#SPILL!", "#CALC!", "#GETTING_DATA", "#BUSY!", "#CONNECT!", "#FIELD!", "#UNKNOWN!",
}
_BAD_NUM_RE_V10 = re.compile(r"^(?:[+-]?(?:nan|inf|infinity)|[+-]?[1-9]\d*(?:\.\d+)?e\+?3\d{2})$", re.I)
_PLACEHOLDER_RE_V10 = re.compile(
    r"(?:\[(?:TBD|TODO|DATE|NAME|SIGN HERE|INSERT[^\]]*|VALUE|XX+)\]"
    r"|\{\{[^}]+\}\}"
    r"|\b(?:TODO|FIXME|XXX+|LOREM IPSUM)\b)",
    re.I,
)


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def check_xlsx_v10(path: pathlib.Path) -> list[GateFinding]:
    """Deterministic zero-token Excel audit using `ET.iterparse` (no regex cell bugs)."""
    findings: list[GateFinding] = []
    rel = str(path)
    if not path.is_file() or path.stat().st_size == 0:
        return [GateFinding("CRITICAL", rel, "XLSX_EMPTY_OR_MISSING", "Workbook missing or 0 bytes")]

    try:
        zf = zipfile.ZipFile(path, "r")
    except zipfile.BadZipFile as exc:
        return [GateFinding("CRITICAL", rel, "XLSX_CORRUPT_ZIP", f"Invalid xlsx archive: {exc}")]

    with zf:
        names = set(zf.namelist())
        for req_xml in ("xl/workbook.xml",):
            if req_xml not in names:
                findings.append(GateFinding("CRITICAL", rel, "XLSX_MISSING_PART", f"Missing {req_xml}"))
            else:
                try:
                    ET.fromstring(zf.read(req_xml))
                except ET.ParseError as exc:
                    findings.append(GateFinding("CRITICAL", rel, "XLSX_XML_CORRUPT", f"{req_xml}: {exc}"))

        # Check sharedStrings.xml: downgrade #N/A prose to WARN, flag placeholders on text only
        if "xl/sharedStrings.xml" in names:
            try:
                ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                err_strings: list[str] = []
                ph_strings: list[str] = []
                for si in ss_root:
                    txt = "".join(si.itertext()).strip()
                    if not txt:
                        continue
                    if txt in EXCEL_ERRORS_V10:
                        err_strings.append(txt)
                    if _PLACEHOLDER_RE_V10.search(txt):
                        ph_strings.append(txt[:60])
                if err_strings:
                    findings.append(GateFinding(
                        "WARN", rel, "XLSX_SHARED_STRING_ERROR_TOKEN",
                        f"{len(err_strings)} shared string(s) equal Excel error tokens (e.g. {err_strings[:3]})",
                    ))
                if ph_strings:
                    findings.append(GateFinding(
                        "MAJOR", rel, "PLACEHOLDER_LEAK",
                        f"{len(ph_strings)} placeholder string(s) in workbook text: {ph_strings[:5]}",
                    ))
            except ET.ParseError as exc:
                findings.append(GateFinding("CRITICAL", rel, "XLSX_XML_CORRUPT", f"sharedStrings.xml: {exc}"))

        # Stream each worksheet with ET.iterparse
        sheet_xmls = sorted(n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
        uncached_refs: list[str] = []
        formula_err_refs: list[str] = []
        nan_inf_refs: list[str] = []

        for sname in sheet_xmls:
            try:
                raw = zf.read(sname)
                for _ev, elem in ET.iterparse(io.BytesIO(raw), events=("end",)):
                    if _local_tag(elem.tag) != "c":
                        continue
                    cell_ref = f"{pathlib.Path(sname).stem}!{elem.attrib.get('r', '?')}"
                    cell_type = elem.attrib.get("t", "")
                    has_f = False
                    v_elem = None
                    for child in elem:
                        ct = _local_tag(child.tag)
                        if ct == "f":
                            has_f = True
                        elif ct == "v":
                            v_elem = child
                    v_txt = (v_elem.text or "").strip() if v_elem is not None else ""

                    if has_f and (v_elem is None or (v_txt == "" and cell_type != "str")):
                        uncached_refs.append(cell_ref)
                    if cell_type == "e" or v_txt in EXCEL_ERRORS_V10:
                        formula_err_refs.append(f"{cell_ref}={v_txt or 'ERR'}")
                    elif v_txt and cell_type in ("", "n") and _BAD_NUM_RE_V10.match(v_txt):
                        nan_inf_refs.append(f"{cell_ref}={v_txt}")
                    elem.clear()
            except ET.ParseError as exc:
                findings.append(GateFinding("CRITICAL", rel, "XLSX_XML_CORRUPT", f"{sname}: {exc}"))

        if uncached_refs:
            findings.append(GateFinding(
                "CRITICAL", rel, "XLSX_UNCACHED_FORMULA",
                f"{len(uncached_refs)} uncached/empty formula cell(s): {uncached_refs[:10]}",
            ))
        if formula_err_refs:
            findings.append(GateFinding(
                "CRITICAL", rel, "XLSX_FORMULA_ERROR",
                f"{len(formula_err_refs)} formula error cell(s): {formula_err_refs[:10]}",
            ))
        if nan_inf_refs:
            findings.append(GateFinding(
                "CRITICAL", rel, "XLSX_NAN_INF",
                f"{len(nan_inf_refs)} NaN/Inf/overflow cell(s): {nan_inf_refs[:10]}",
            ))

    return findings


# ---------------------------------------------------------------------------
# 3. Deliverable Contract Extraction & Enforcement (V10-CONTRACT)
# ---------------------------------------------------------------------------

_DELIV_EXTS = (
    r"xlsx|docx|pdf|ifc|dxf|dwg|step|stp|zip|csv|tsv|json|yaml|yml|md|txt|py|parquet|geojson|xml|svg|png"
)
_DELIV_RE_V10 = re.compile(
    rf"(?<![A-Za-z0-9_\-])(?:\./|/)?(?:[A-Za-z0-9_.\-]+/)*[A-Za-z0-9_.\-]+\.(?:{_DELIV_EXTS})(?![A-Za-z0-9_\-])",
    re.I,
)
_INPUT_CONTEXT_RE = re.compile(r"\b(?:given|provided|reference|sample|example|input|existing)\s+$", re.I)


def extract_deliverable_contract_v10(instruction: str, out_md: str | pathlib.Path | None = None) -> list[str]:
    """Extracts expected deliverable paths (including relative subdirs & template_filled.*)."""
    found: list[str] = []
    seen: set[str] = set()
    text = instruction or ""
    for m in _DELIV_RE_V10.finditer(text):
        cand = m.group(0).lstrip("./")
        prefix = text[max(0, m.start() - 28): m.start()]
        # Skip only when explicitly referenced as an immutable input/reference template
        if "template" in cand.lower() and _INPUT_CONTEXT_RE.search(prefix):
            continue
        if cand not in seen:
            seen.add(cand)
            found.append(cand)
    if out_md is not None:
        p = pathlib.Path(out_md)
        p.parent.mkdir(parents=True, exist_ok=True)
        lines = ["# Deliverable Contract (v10)\n"] + [f"- `{c}`\n" for c in found]
        p.write_text("".join(lines), encoding="utf-8")
    return found


def verify_deliverable_contract(
    workdir: str | pathlib.Path, contract_paths: list[str], extra_roots: list[str | pathlib.Path] | None = None
) -> list[GateFinding]:
    """Emits `CRITICAL DELIVERABLE_CONTRACT_MISSING` for any missing or 0-byte contracted file."""
    roots = [pathlib.Path(workdir)] + [pathlib.Path(r) for r in (extra_roots or [])]
    findings: list[GateFinding] = []
    for rel in contract_paths:
        matched = False
        for root in roots:
            cand = pathlib.Path(rel) if rel.startswith("/") else (root / rel)
            if cand.is_file() and cand.stat().st_size > 0:
                matched = True
                break
            # Fallback basename match inside root/output or root/submission
            bname = pathlib.Path(rel).name
            for sub in ("output", "submission", ""):
                c2 = (root / sub / bname) if sub else (root / bname)
                if c2.is_file() and c2.stat().st_size > 0:
                    matched = True
                    break
            if matched:
                break
        if not matched:
            findings.append(GateFinding(
                "CRITICAL", rel, "DELIVERABLE_CONTRACT_MISSING",
                f"Required deliverable `{rel}` not found (or 0 bytes) in workspace/output.",
            ))
    return findings


# ---------------------------------------------------------------------------
# Self-Test Suite (--selftest)
# ---------------------------------------------------------------------------

def _run_selftest() -> None:
    # 1. snake_case authority classification & /Superseded/
    cls, rank, _, sup = _classify_authority_v10("drawings/ifc_plan.pdf")
    assert cls == "IFC" and rank == 45 and not sup, (cls, rank, sup)
    cls2, _, _, _ = _classify_authority_v10("asi_01.pdf")
    assert cls2 == "Addendum", cls2
    cls3, _, _, _ = _classify_authority_v10("emails/re_bid_pricing_memo.pdf")
    assert cls3 in ("Bid", "Correspondence") and cls3 != "RFI_Response", cls3
    _, _, _, sup2 = _classify_authority_v10("Standards/Superseded/CEL-2024-Q4_Certified_Equipment_List.xlsx")
    assert sup2 is True

    # 2. ISO date tie-break (01/05/2027 > 10/02/2026)
    w, warns = resolve_authority_v10([
        ClauseSpec("a", "Addendum", "10/02/2026", 100),
        ClauseSpec("b", "Addendum", "01/05/2027", 200),
    ])
    assert w.doc_id == "b" and not warns, (w, warns)

    # 3. ET.iterparse Excel checks (self-closing <c/>, empty <v></v>, #SPILL!, sharedStrings WARN)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/workbook.xml", "<workbook/>")
        z.writestr("xl/sharedStrings.xml", "<sst><si><t>#N/A</t></si><si><t>[SIGN HERE]</t></si></sst>")
        z.writestr(
            "xl/worksheets/sheet1.xml",
            '<worksheet><sheetData><row r="1">'
            '<c r="A1" s="1"/><c r="A2"><f>1+1</f><v></v></c>'
            '<c r="B1" t="e"><v>#SPILL!</v></c>'
            '<c r="C1"><v>NaN</v></c>'
            "</row></sheetData></worksheet>",
        )
    tmp = pathlib.Path("/tmp/_v10_selftest.xlsx")
    tmp.write_bytes(buf.getvalue())
    fs = check_xlsx_v10(tmp)
    tmp.unlink(missing_ok=True)
    codes = {f.code for f in fs}
    assert {"XLSX_UNCACHED_FORMULA", "XLSX_FORMULA_ERROR", "XLSX_NAN_INF", "PLACEHOLDER_LEAK", "XLSX_SHARED_STRING_ERROR_TOKEN"} <= codes, codes

    # 4. Deliverable contract extraction (relative paths + template_filled.xlsx)
    prompt = "Save output_dir/summary.docx, template_filled.xlsx, and config.yaml (using reference template_raw.xlsx)."
    delivs = extract_deliverable_contract_v10(prompt)
    assert "output_dir/summary.docx" in delivs and "template_filled.xlsx" in delivs and "config.yaml" in delivs, delivs
    assert "template_raw.xlsx" not in delivs, delivs
    print("ALL WAVE 4 SELFTESTS PASSED (V10-REV, V10-XLSX, V10-CONTRACT).")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _run_selftest()
    else:
        print("Use --selftest to run Wave 4 verification suite.")
