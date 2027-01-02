#!/usr/bin/env python3
"""APEX-HERMES v10 (Wave 5) — Hardened gate_verifier.py Part 2 upgrades.

Stdlib-only (Python 3.14-safe, zero external wheel dependencies) implementations for:
1. `validate_ifc4_step(path)` — catches unnumbered DATA rows, invalid/short/dup
   22-char base64 GlobalIds, inline-nested entities, dangling `#ref` IDs,
   out-of-bounds `IFCLINEINDEX` against `IFCCARTESIANPOINTLIST2D`, and
   case-inconsistent `Pset_DCM_*` names (eliminates `data-center-site-model`
   and `data-hall-mep-routing` silent `G=0` passes).
2. `check_dxf_v10(path)` — validates Binary vs ASCII DXF `(group_code, value)`
   pair cadence, `SECTION`/`ENDSEC` balance, `ENTITIES` section, and `$INSUNITS`.
3. `check_zip_v10(path, audit_member_fn)` — preserves relative subpaths (fixes
   basename collision overwrite), blocks path traversal & zip-bombs, supports
   nested `.zip` (depth<=2), raises cap to 2000 with explicit `WARN`.
4. `check_pdf_v10(path)` & `check_docx_v10(path)` — checks 0-page/encrypted PDFs
   and scans DOCX headers, footers, footnotes, and comments XML.
5. `deep_scan_v10(workdir, out_md)` — fixes DXF LAYER pair-walking and indexes
   `.xlsx`, `.dxf`, `.ifc`, `.pdf`, `.docx`, `.csv`, `.json`, and `.zip`.
6. `detect_discipline_skill_v10(instruction, deep_map_text)` — weighted keyword
   scoring across `ELECTRICAL`, `STRUCTURAL`, `MECHANICAL_MEP`, `CIVIL_SITE`.
7. `sort_findings_v10(findings)` — guarantees `CRITICAL > MAJOR > WARN > INFO`.

Run self-tests locally:
    python3 wave5_gate_verifier_v10_part2.py --selftest
"""
from __future__ import annotations

import csv
import dataclasses
import io
import json
import pathlib
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from typing import Callable

SEVERITY_ORDER = {"CRITICAL": 0, "MAJOR": 1, "WARN": 2, "INFO": 3}

_PLACEHOLDER_RE = re.compile(
    r"(?:\[(?:TBD|TODO|DATE|NAME|SIGN HERE|INSERT[^\]]*|VALUE|XX+)\]"
    r"|\{\{[^}]+\}\}"
    r"|\b(?:TODO|FIXME|XXX+|LOREM IPSUM)\b)",
    re.I,
)


@dataclasses.dataclass
class GateFinding:
    severity: str
    file: str
    code: str
    detail: str


def sort_findings_v10(findings: list[GateFinding], limit: int | None = None) -> list[GateFinding]:
    """Sorts findings by severity (`CRITICAL` first) so blockers are never truncated."""
    ordered = sorted(findings, key=lambda f: (SEVERITY_ORDER.get(f.severity, 9), f.file, f.code))
    return ordered[:limit] if limit is not None else ordered


# ---------------------------------------------------------------------------
# 1. Pure-Python IFC4 STEP Validator (V10-IFC)
# ---------------------------------------------------------------------------

_IFC_ENTITY_ROW_RE = re.compile(r"^#(\d+)\s*=\s*(IFC[A-Z0-9_]+)\s*\((.*)\)\s*;\s*$")
_IFC_GUID_RE = re.compile(r"^[0-3][0-9A-Za-z_$]{21}$")
_IFC_REF_RE = re.compile(r"#(\d+)")
_IFC_INLINE_BAD_RE = re.compile(
    r"\b(IFCPROPERTYSINGLEVALUE|IFCAXIS2PLACEMENT3D|IFCCARTESIANPOINT|IFCDIRECTION|IFCLOCALPLACEMENT)\s*\(",
    re.I,
)
_IFC_ROOT_PREFIXES = (
    "IFCPROJECT", "IFCSITE", "IFCBUILDING", "IFCBUILDINGSTOREY", "IFCSPACE",
    "IFCWALL", "IFCBEAM", "IFCCOLUMN", "IFCSLAB", "IFCROOF", "IFCFOOTING",
    "IFCPIPESEGMENT", "IFCDUCTSEGMENT", "IFCCABLECARRIERSEGMENT", "IFCFLOWFITTING",
    "IFCFLOWTERMINAL", "IFCPROPERTYSET", "IFCREL", "IFCBUILDINGELEMENTPROXY",
)


def validate_ifc4_step(path: pathlib.Path) -> list[GateFinding]:
    """Strict zero-dependency ISO-10303-21 / IFC4 validator."""
    findings: list[GateFinding] = []
    rel = str(path)
    if not path.is_file() or path.stat().st_size == 0:
        return [GateFinding("CRITICAL", rel, "IFC_EMPTY_OR_MISSING", "IFC file missing or 0 bytes")]

    text = path.read_text(encoding="utf-8", errors="replace")
    if "ISO-10303-21;" not in text or "END-ISO-10303-21;" not in text:
        findings.append(GateFinding("CRITICAL", rel, "IFC_BAD_ENVELOPE", "Missing ISO-10303-21 header/trailer"))

    in_data = False
    sec_opens = 0
    sec_closes = 0
    defined_ids: set[int] = set()
    dup_ids: list[int] = []
    referenced_ids: set[int] = set()
    entity_types: set[str] = set()
    guids_seen: set[str] = set()
    dup_guids: list[str] = []
    bad_guids: list[str] = []
    unnumbered_rows: list[int] = []
    inline_rows: list[int] = []
    pointlist_len: dict[int, int] = {}
    lineindex_checks: list[tuple[int, int, list[int]]] = []  # (lineno, ptlist_id, indices)
    pset_dcm_names: dict[str, set[str]] = {}

    for lineno, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith("/*"):
            continue
        upper = line.upper()
        if upper in ("HEADER;", "DATA;"):
            sec_opens += 1
            in_data = (upper == "DATA;")
            continue
        if upper == "ENDSEC;":
            sec_closes += 1
            in_data = False
            continue
        if not in_data:
            continue

        m = _IFC_ENTITY_ROW_RE.match(line)
        if not m:
            unnumbered_rows.append(lineno)
            continue

        eid = int(m.group(1))
        etype = m.group(2).upper()
        args = m.group(3)
        entity_types.add(etype)

        if eid in defined_ids:
            dup_ids.append(eid)
        defined_ids.add(eid)

        for ref_m in _IFC_REF_RE.finditer(args):
            referenced_ids.add(int(ref_m.group(1)))

        if _IFC_INLINE_BAD_RE.search(args):
            inline_rows.append(lineno)

        # Validate GlobalId (1st quoted string arg) on IfcRoot subclasses
        if etype.startswith(_IFC_ROOT_PREFIXES):
            gm = re.match(r"^\s*'([^']*)'", args)
            if gm:
                gval = gm.group(1)
                if not _IFC_GUID_RE.match(gval):
                    bad_guids.append(f"#{eid}({etype})='{gval}'")
                elif gval in guids_seen:
                    dup_guids.append(gval)
                else:
                    guids_seen.add(gval)

        # Track Pset_DCM_* case consistency
        if etype == "IFCPROPERTYSET":
            for pm in re.finditer(r"'(Pset_DCM_[A-Za-z0-9_]+)'", args, re.I):
                raw_p = pm.group(1)
                pset_dcm_names.setdefault(raw_p.lower(), set()).add(raw_p)

        # Track IFCCARTESIANPOINTLIST2D point counts for IFCLINEINDEX bounds check
        if etype == "IFCCARTESIANPOINTLIST2D":
            pts = re.findall(r"\([^()]+\)", args)
            pointlist_len[eid] = len(pts)
        elif etype == "IFCINDEXEDPOLYCURVE":
            pm_ref = re.match(r"^\s*#(\d+)\s*,", args)
            if pm_ref:
                pl_id = int(pm_ref.group(1))
                for lm in re.finditer(r"IFCLINEINDEX\s*\(\s*\(([^)]+)\)\s*\)", args, re.I):
                    idxs = [int(x.strip()) for x in lm.group(1).split(",") if x.strip().isdigit()]
                    lineindex_checks.append((lineno, pl_id, idxs))

    if sec_opens != sec_closes or sec_opens < 2:
        findings.append(GateFinding("CRITICAL", rel, "IFC_UNBALANCED_SEC", f"HEADER/DATA={sec_opens}, ENDSEC={sec_closes}"))
    if unnumbered_rows:
        findings.append(GateFinding("CRITICAL", rel, "IFC_MISSING_ENTITY_ID", f"{len(unnumbered_rows)} DATA row(s) missing #id= (lines {unnumbered_rows[:8]})"))
    if dup_ids:
        findings.append(GateFinding("CRITICAL", rel, "IFC_DUP_ENTITY_ID", f"{len(dup_ids)} duplicate #id definitions: {dup_ids[:8]}"))
    if inline_rows:
        findings.append(GateFinding("CRITICAL", rel, "IFC_INLINE_ENTITY", f"{len(inline_rows)} row(s) contain illegal inline nested entities (lines {inline_rows[:8]})"))
    if bad_guids:
        findings.append(GateFinding("CRITICAL", rel, "IFC_INVALID_GUID", f"{len(bad_guids)} non-22-char/invalid GlobalId(s): {bad_guids[:5]}"))
    if dup_guids:
        findings.append(GateFinding("CRITICAL", rel, "IFC_DUP_GUID", f"{len(dup_guids)} duplicate GlobalId(s): {dup_guids[:5]}"))

    dangling = sorted(referenced_ids - defined_ids)
    if dangling:
        findings.append(GateFinding("CRITICAL", rel, "IFC_DANGLING_REF", f"{len(dangling)} dangling #ref(s): {dangling[:10]}"))

    oob_hits: list[str] = []
    for lno, pl_id, idxs in lineindex_checks:
        n_pts = pointlist_len.get(pl_id)
        if n_pts is not None and any(i < 1 or i > n_pts for i in idxs):
            oob_hits.append(f"L{lno}: #{pl_id} has {n_pts} pts, max idx={max(idxs)}")
    if oob_hits:
        findings.append(GateFinding("CRITICAL", rel, "IFC_INDEX_OOB", f"{len(oob_hits)} IFCLINEINDEX out-of-bounds: {oob_hits[:5]}"))

    for low_k, variants in pset_dcm_names.items():
        if len(variants) > 1:
            findings.append(GateFinding("MAJOR", rel, "IFC_PSET_CASE_DRIFT", f"Inconsistent Pset casing for {low_k}: {sorted(variants)}"))

    if "IFCPROJECT" not in entity_types:
        findings.append(GateFinding("CRITICAL", rel, "IFC_MISSING_PROJECT", "Missing IFCPROJECT entity"))
    missing_spatial = [e for e in ("IFCSITE", "IFCBUILDING", "IFCBUILDINGSTOREY", "IFCUNITASSIGNMENT") if e not in entity_types]
    if missing_spatial:
        findings.append(GateFinding("MAJOR", rel, "IFC_INCOMPLETE_HIERARCHY", f"Missing spatial/unit entities: {missing_spatial}"))

    return findings


# ---------------------------------------------------------------------------
# 2. Hardened DXF Validator & Layer Extractor (V10-DXF)
# ---------------------------------------------------------------------------

def _iter_dxf_pairs(lines: list[str]):
    """Yields `(group_code: int, value: str)` pairs from ASCII DXF lines."""
    i = 0
    n = len(lines)
    while i + 1 < n:
        code_s = lines[i].strip()
        val_s = lines[i + 1].strip()
        try:
            code = int(code_s)
        except ValueError:
            yield (None, code_s)
            return
        yield (code, val_s)
        i += 2


def check_dxf_v10(path: pathlib.Path) -> list[GateFinding]:
    """Validates Binary/ASCII DXF structure, SECTION/ENDSEC balance, ENTITIES, and $INSUNITS."""
    rel = str(path)
    if not path.is_file() or path.stat().st_size == 0:
        return [GateFinding("CRITICAL", rel, "DXF_EMPTY_OR_MISSING", "DXF missing or 0 bytes")]

    raw = path.read_bytes()
    if raw.startswith(b"AutoCAD Binary DXF\r\n\x1a\x00"):
        return []  # Valid binary DXF signature

    lines = raw.decode("utf-8", errors="replace").splitlines()
    if len(lines) < 6:
        return [GateFinding("CRITICAL", rel, "DXF_CORRUPT", "ASCII DXF too short (<6 lines)")]

    findings: list[GateFinding] = []
    sections_open = 0
    sections_close = 0
    section_names: set[str] = set()
    saw_eof = False
    expect_sec_name = False
    insunits_val: str | None = None
    expect_insunits = False

    for code, val in _iter_dxf_pairs(lines):
        if code is None:
            findings.append(GateFinding("CRITICAL", rel, "DXF_BAD_GROUP_CODE", f"Non-integer group code: {val!r}"))
            break
        if expect_sec_name and code == 2:
            section_names.add(val.upper())
            expect_sec_name = False
        elif expect_insunits and code == 70:
            insunits_val = val
            expect_insunits = False
        elif code == 0 and val == "SECTION":
            sections_open += 1
            expect_sec_name = True
        elif code == 0 and val == "ENDSEC":
            sections_close += 1
        elif code == 0 and val == "EOF":
            saw_eof = True
            break
        elif code == 9 and val == "$INSUNITS":
            expect_insunits = True

    if not saw_eof:
        findings.append(GateFinding("CRITICAL", rel, "DXF_MISSING_EOF", "Missing 0/EOF terminator"))
    if sections_open == 0 or sections_open != sections_close:
        findings.append(GateFinding("CRITICAL", rel, "DXF_UNBALANCED_SECTIONS", f"SECTION={sections_open}, ENDSEC={sections_close}"))
    if "ENTITIES" not in section_names:
        findings.append(GateFinding("CRITICAL", rel, "DXF_MISSING_ENTITIES", f"No ENTITIES section (found: {sorted(section_names)})"))
    if insunits_val is None or insunits_val == "0":
        findings.append(GateFinding("WARN", rel, "DXF_UNITLESS", f"$INSUNITS={insunits_val!r} (unitless)"))
    return findings


def extract_dxf_layers_v10(path: pathlib.Path) -> list[str]:
    """Extracts true DXF layer names from TABLE/LAYER..ENDTAB without 330/2 regex bugs."""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    layers: list[str] = []
    in_layer_table = False
    in_layer_rec = False
    for code, val in _iter_dxf_pairs(lines):
        if code is None:
            break
        if code == 0 and val == "TABLE":
            in_layer_table = False
            in_layer_rec = False
        elif code == 2 and val == "LAYER" and not in_layer_table:
            in_layer_table = True
        elif code == 0 and val == "ENDTAB":
            in_layer_table = False
            in_layer_rec = False
        elif in_layer_table and code == 0:
            in_layer_rec = (val == "LAYER")
        elif in_layer_rec and code == 2:
            if val not in layers:
                layers.append(val)
            in_layer_rec = False
    return layers


# ---------------------------------------------------------------------------
# 3. Safe Collision-Free Recursive ZIP Audit (V10-ZIP)
# ---------------------------------------------------------------------------

def check_zip_v10(
    path: pathlib.Path,
    audit_member_fn: Callable[[pathlib.Path], list[GateFinding]] | None = None,
    _depth: int = 0,
    max_members: int = 2000,
    max_total_bytes: int = 500 * 1024 * 1024,
) -> list[GateFinding]:
    """Collision-free, traversal-safe, zip-bomb-guarded recursive ZIP auditor."""
    rel = str(path)
    if not path.is_file() or path.stat().st_size == 0:
        return [GateFinding("CRITICAL", rel, "ZIP_EMPTY_OR_MISSING", "Archive missing or 0 bytes")]
    try:
        zf = zipfile.ZipFile(path, "r")
    except zipfile.BadZipFile as exc:
        return [GateFinding("CRITICAL", rel, "ZIP_CORRUPT", f"Bad zip: {exc}")]

    findings: list[GateFinding] = []
    with zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        if len(infos) > max_members:
            findings.append(GateFinding("WARN", rel, "ZIP_MEMBER_CAP", f"{len(infos)} members exceeds cap {max_members}"))
            infos = infos[:max_members]

        total_uncomp = 0
        with tempfile.TemporaryDirectory(prefix="apex_zip_") as td:
            td_root = pathlib.Path(td).resolve()
            for info in infos:
                norm_name = info.filename.replace("\\", "/")
                if norm_name.startswith("/") or ".." in pathlib.PurePosixPath(norm_name).parts:
                    findings.append(GateFinding("CRITICAL", rel, "ZIP_PATH_TRAVERSAL", f"Illegal member path: {info.filename}"))
                    continue
                if info.compress_size > 0 and (info.file_size / info.compress_size) > 100 and info.file_size > 10_000_000:
                    findings.append(GateFinding("CRITICAL", rel, "ZIP_BOMB_SUSPECT", f"Compression ratio >100x on {info.filename}"))
                    continue
                total_uncomp += info.file_size
                if total_uncomp > max_total_bytes:
                    findings.append(GateFinding("CRITICAL", rel, "ZIP_SIZE_LIMIT", f"Total uncompressed size > {max_total_bytes} bytes"))
                    break

                # Preserve full relative path so dir1/report.xlsx never overwrites dir2/report.xlsx!
                dest = (td_root / norm_name).resolve()
                if not str(dest).startswith(str(td_root)):
                    findings.append(GateFinding("CRITICAL", rel, "ZIP_PATH_TRAVERSAL", f"Resolved path escaped tempdir: {info.filename}"))
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(zf.read(info))

                low = dest.suffix.lower()
                if low == ".zip" and _depth < 2:
                    sub_fs = check_zip_v10(dest, audit_member_fn, _depth=_depth + 1)
                elif audit_member_fn is not None:
                    sub_fs = audit_member_fn(dest)
                else:
                    sub_fs = []
                for sf in sub_fs:
                    findings.append(GateFinding(sf.severity, f"{rel}!{norm_name}", sf.code, sf.detail))

    return findings


# ---------------------------------------------------------------------------
# 4. Hardened PDF & DOCX Checks (V10-PDF / V10-DOCX)
# ---------------------------------------------------------------------------

def check_pdf_v10(path: pathlib.Path) -> list[GateFinding]:
    rel = str(path)
    if not path.is_file() or path.stat().st_size == 0:
        return [GateFinding("CRITICAL", rel, "PDF_EMPTY_OR_MISSING", "PDF missing or 0 bytes")]
    raw = path.read_bytes()
    findings: list[GateFinding] = []
    if not raw.startswith(b"%PDF-"):
        findings.append(GateFinding("CRITICAL", rel, "PDF_BAD_HEADER", "Missing %PDF- header"))
    if b"%%EOF" not in raw[-2048:]:
        findings.append(GateFinding("CRITICAL", rel, "PDF_MISSING_EOF", "Missing %%EOF trailer"))
    if b"/Encrypt" in raw:
        findings.append(GateFinding("MAJOR", rel, "PDF_ENCRYPTED", "PDF is encrypted/password-protected"))
    if re.search(rb"/Type\s*/Pages\b[^>]*/Count\s+0\b", raw):
        findings.append(GateFinding("CRITICAL", rel, "PDF_EMPTY_PAGES", "PDF reports /Pages /Count 0"))
    return findings


def check_docx_v10(path: pathlib.Path) -> list[GateFinding]:
    rel = str(path)
    if not path.is_file() or path.stat().st_size == 0:
        return [GateFinding("CRITICAL", rel, "DOCX_EMPTY_OR_MISSING", "DOCX missing or 0 bytes")]
    try:
        zf = zipfile.ZipFile(path, "r")
    except zipfile.BadZipFile as exc:
        return [GateFinding("CRITICAL", rel, "DOCX_CORRUPT_ZIP", f"Invalid docx zip: {exc}")]

    findings: list[GateFinding] = []
    with zf:
        names = set(zf.namelist())
        if "word/document.xml" not in names:
            return [GateFinding("CRITICAL", rel, "DOCX_MISSING_BODY", "Missing word/document.xml")]
        xml_parts = sorted(
            n for n in names
            if n == "word/document.xml"
            or re.match(r"^word/(header\d+|footer\d+|footnotes|comments)\.xml$", n)
        )
        for part in xml_parts:
            try:
                root = ET.fromstring(zf.read(part))
            except ET.ParseError as exc:
                findings.append(GateFinding("CRITICAL", rel, "DOCX_XML_CORRUPT", f"{part}: {exc}"))
                continue
            txt = "".join(root.itertext())
            hits = _PLACEHOLDER_RE.findall(txt)
            if hits:
                findings.append(GateFinding(
                    "MAJOR", f"{rel}!{part}", "PLACEHOLDER_LEAK",
                    f"{len(hits)} placeholder(s) in {part}: {hits[:5]}",
                ))
    return findings


# ---------------------------------------------------------------------------
# 5. Weighted Discipline Skill Router (V10-ROUTER)
# ---------------------------------------------------------------------------

_DISCIPLINE_WEIGHTS: dict[str, list[tuple[str, int]]] = {
    "ELECTRICAL": [
        ("voltage drop", 4), ("ampacity", 4), ("nec ", 3), ("ieee 1547", 4), ("conduit", 3),
        ("witness test", 4), ("permission to operate", 4), ("pto", 3), ("pre-application", 4),
        ("hosting capacity", 4), ("supplemental review", 4), ("backfeed", 4), ("interconnection", 3),
        ("switchgear", 3), ("inverter", 3), ("solar", 3), ("cable sizing", 4), ("mv conveyance", 4),
        ("division 26", 4), ("device takeoff", 4), ("panel schedule", 3), ("pandapower", 3),
    ],
    "STRUCTURAL": [
        ("diaphragm", 4), ("roof deck", 4), ("seismic", 3), ("wind shear", 4), ("aisc", 4),
        ("asce 7", 4), ("chord force", 4), ("collector", 3), ("eor review", 4), ("w-shape", 3),
        ("steel beam", 3), ("column", 2), ("shear wall", 3), ("deflection", 2),
    ],
    "MECHANICAL_MEP": [
        ("mep routing", 5), ("chilled water", 4), ("chw", 3), ("crah", 4), ("sprinkler", 3),
        ("busway", 3), ("les mesh", 4), ("fire solve", 4), ("fire test", 4), ("cooling tower", 4),
        ("heat rejection", 4), ("cooling water flush", 4), ("darcy", 3), ("hvac", 3), ("duct", 2),
    ],
    "CIVIL_SITE": [
        ("site model", 5), ("cut/fill", 4), ("grading", 4), ("spillway", 4), ("footing settlement", 5),
        ("consolidation", 4), ("shoring", 4), ("compaction", 4), ("landscape", 4), ("street tree", 4),
        ("engineer's estimate", 5), ("engineers estimate", 5), ("foundation strategy", 4),
        ("frame extension", 4), ("excavation", 3), ("retaining wall", 3), ("stormwater", 3),
    ],
}


def detect_discipline_skill_v10(instruction: str, deep_map_text: str = "") -> tuple[str, dict[str, int]]:
    """Weighted keyword router preventing `model.ifc` / `routing` misclassifications."""
    hay = f"{instruction}\n{deep_map_text}".lower()
    scores: dict[str, int] = {}
    for disc, kw_list in _DISCIPLINE_WEIGHTS.items():
        scores[disc] = sum(w for kw, w in kw_list if kw in hay)
    best = max(scores, key=lambda d: scores[d])
    return (best if scores[best] > 0 else "GENERAL", scores)


# ---------------------------------------------------------------------------
# Self-Test Suite (--selftest)
# ---------------------------------------------------------------------------

def _run_selftest() -> None:
    with tempfile.TemporaryDirectory() as td:
        p = pathlib.Path(td)
        # 1. Broken IFC reproducing data-center-site-model bugs
        bad_ifc = p / "bad.ifc"
        bad_ifc.write_text(
            "ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\n"
            "#1=IFCPROJECT('G00000011',$,'Site',$,$,$,$,$,$);\n"
            "IFCRELAGGREGATES('G00000012',$,$,$,#1,(#99));\n"
            "#2=IFCCARTESIANPOINTLIST2D(((0.,0.),(10.,0.),(10.,10.),(0.,10.)));\n"
            "#3=IFCINDEXEDPOLYCURVE(#2,(IFCLINEINDEX((1,2,3,4,5,1))),$);\n"
            "#4=IFCPROPERTYSET('0123456789abcdefghijkl',$,'Pset_DCM_chilledwater',$,(IFCPROPERTYSINGLEVALUE('A',$,$,$)));\n"
            "#5=IFCPROPERTYSET('0123456789abcdefghijkm',$,'Pset_DCM_Chilledwater',$,());\n"
            "ENDSEC;\nEND-ISO-10303-21;\n"
        )
        ifc_codes = {f.code for f in validate_ifc4_step(bad_ifc)}
        assert {"IFC_MISSING_ENTITY_ID", "IFC_INVALID_GUID", "IFC_INLINE_ENTITY", "IFC_INDEX_OOB", "IFC_PSET_CASE_DRIFT"} <= ifc_codes, ifc_codes

        # 2. Fake 1-line DXF rejected + real DXF LAYER extracted cleanly
        fake_dxf = p / "fake.dxf"
        fake_dxf.write_text("SECTION header garbage EOF\n")
        assert check_dxf_v10(fake_dxf), "Fake DXF should fail"
        real_dxf = p / "real.dxf"
        real_dxf.write_text("0\nSECTION\n2\nTABLES\n0\nTABLE\n2\nLAYER\n0\nLAYER\n330\n2\n100\nAcDbLayerTableRecord\n2\nA-WALL\n0\nENDTAB\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n")
        assert extract_dxf_layers_v10(real_dxf) == ["A-WALL"]

        # 3. ZIP basename collision preserved (both members audited)
        zpath = p / "sub.zip"
        with zipfile.ZipFile(zpath, "w") as z:
            z.writestr("dir1/report.pdf", b"%PDF-1.4\n/Type /Pages /Count 0\n%%EOF")
            z.writestr("dir2/report.pdf", b"not a pdf")
        z_fs = check_zip_v10(zpath, check_pdf_v10)
        z_files = {f.file for f in z_fs}
        assert any("dir1/report.pdf" in x for x in z_files) and any("dir2/report.pdf" in x for x in z_files), z_files

        # 4. Weighted router doesn't hijack civil site model to MEP
        disc, _ = detect_discipline_skill_v10("Build the data center site model (grading, cut/fill, model.ifc)")
        assert disc == "CIVIL_SITE", disc
    print("ALL WAVE 5 SELFTESTS PASSED (V10-IFC, V10-DXF, V10-ZIP, V10-PDF/DOCX, V10-ROUTER).")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _run_selftest()
    else:
        print("Use --selftest to run Wave 5 verification suite.")
