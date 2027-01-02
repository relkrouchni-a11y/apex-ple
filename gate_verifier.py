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

"""Zero-Token Deterministic Pre-Finish Gate Suite for APEX-HERMES v12.0.

Stdlib-only verifier module that audits deliverable integrity, Excel formula
errors, NaN/Inf/broken-numeric leaks, unresolved placeholders, IFC4 structural
entity completeness, document revision authority hierarchy, and PLE Eq. (1)
hard-gate scoring without consuming LLM tokens.
"""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
import io
import json
import math
import pathlib
import re
import zipfile
from typing import Any

AUTHORITY_RANK: dict[str, int] = {
    "Preliminary": 10,
    "Permit": 20,
    "Bid": 30,
    "IFC": 40,
    "Field_Directive": 50,
    "RFI_Response": 60,
    "Addendum": 70,
    "AHJ_Letter": 80,
}

EXCEL_ERRORS = ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!")
PLACEHOLDER_RE = re.compile(
    r"\b(?:TBD|TODO|FIXME|PLACEHOLDER)\b|\[INSERT\b|<placeholder>",
    re.IGNORECASE,
)
BAD_NUM_RE = re.compile(r"(?:^|[^A-Za-z0-9_])(?:NaN|nan|-?inf|Infinity)(?:[^A-Za-z0-9_]|$)")
STRAY_PATTERNS = ("~$", ".DS_Store", ".bak", ".swp", "__pycache__")


@dataclass(frozen=True)
class GateFinding:
  severity: str
  path: str
  code: str
  detail: str


@dataclass(frozen=True)
class ClauseSpec:
  doc_id: str
  authority: str
  revision_date: str
  value: Any
  topic: str = "default"


def resolve_authority(clauses: list[ClauseSpec]) -> ClauseSpec:
  if not clauses:
    raise ValueError("clauses must be non-empty")
  return max(
      clauses,
      key=lambda c: (AUTHORITY_RANK.get(c.authority, 0), c.revision_date),
  )


def check_xlsx(path: pathlib.Path) -> list[GateFinding]:
  findings: list[GateFinding] = []
  try:
    with zipfile.ZipFile(path, "r") as zf:
      names = set(zf.namelist())
      if "xl/workbook.xml" not in names:
        return [GateFinding("CRITICAL", str(path), "XLSX_CORRUPT", "Missing xl/workbook.xml")]
      uncached_count = 0
      for member in sorted(names):
        if member.startswith("xl/worksheets/sheet") or member == "xl/sharedStrings.xml":
          raw = zf.read(member).decode("utf-8", "replace")
          for err in EXCEL_ERRORS:
            if err in raw:
              findings.append(GateFinding(
                  "CRITICAL", str(path), "XLSX_FORMULA_ERROR",
                  f"Excel error {err!r} in {member}",
              ))
          m = PLACEHOLDER_RE.search(raw)
          if m:
            findings.append(GateFinding(
                "MAJOR", str(path), "PLACEHOLDER_LEAK",
                f"Placeholder {m.group(0)!r} in {member}",
            ))
          if member.startswith("xl/worksheets/sheet"):
            for c_match in re.finditer(r"<c\b[^>]*>(.*?)</c>", raw, re.DOTALL):
              cell_xml = c_match.group(1)
              if "<f" in cell_xml and "<v>" not in cell_xml and "<v " not in cell_xml:
                uncached_count += 1
            for v_match in re.finditer(r"<v[^>]*>([^<]+)</v>", raw):
              val = v_match.group(1).strip()
              if val.lower() in ("nan", "inf", "-inf", "infinity"):
                findings.append(GateFinding(
                    "CRITICAL", str(path), "XLSX_NAN_INF",
                    f"Non-finite cached value {val!r} in {member}",
                ))
                break
      if uncached_count > 0:
        findings.append(GateFinding(
            "CRITICAL", str(path), "XLSX_UNCACHED_FORMULA",
            f"{uncached_count} formula cell(s) lack cached <v> values (run `libreoffice --headless --convert-to xlsx` or write cached values so data_only=True readers do not get None)",
        ))
  except (zipfile.BadZipFile, OSError) as exc:
    findings.append(GateFinding("CRITICAL", str(path), "XLSX_CORRUPT", str(exc)))
  return findings


def check_docx(path: pathlib.Path) -> list[GateFinding]:
  findings: list[GateFinding] = []
  try:
    with zipfile.ZipFile(path, "r") as zf:
      if "word/document.xml" not in zf.namelist():
        return [GateFinding("CRITICAL", str(path), "DOCX_CORRUPT", "Missing word/document.xml")]
      txt = re.sub(r"<[^>]+>", " ", zf.read("word/document.xml").decode("utf-8", "replace"))
      if len(txt.strip()) < 20:
        findings.append(GateFinding("CRITICAL", str(path), "DOCX_EMPTY", "Document body text is nearly empty"))
      m = PLACEHOLDER_RE.search(txt)
      if m:
        findings.append(GateFinding("MAJOR", str(path), "PLACEHOLDER_LEAK", f"Found {m.group(0)!r}"))
  except (zipfile.BadZipFile, OSError) as exc:
    findings.append(GateFinding("CRITICAL", str(path), "DOCX_CORRUPT", str(exc)))
  return findings


def check_pdf(path: pathlib.Path) -> list[GateFinding]:
  findings: list[GateFinding] = []
  try:
    data = path.read_bytes()
    if not data.startswith(b"%PDF-"):
      findings.append(GateFinding("CRITICAL", str(path), "PDF_CORRUPT", "Missing %PDF- header"))
    if b"%%EOF" not in data[-2048:]:
      findings.append(GateFinding("CRITICAL", str(path), "PDF_TRUNCATED", "Missing %%EOF trailer"))
  except OSError as exc:
    findings.append(GateFinding("CRITICAL", str(path), "PDF_UNREADABLE", str(exc)))
  return findings


def check_ifc(path: pathlib.Path) -> list[GateFinding]:
  findings: list[GateFinding] = []
  try:
    data = path.read_bytes()
    head = data[:512].decode("ascii", "ignore")
    tail = data[-256:].decode("ascii", "ignore")
    if "ISO-10303-21;" not in head:
      findings.append(GateFinding("CRITICAL", str(path), "IFC_HEADER", "Missing ISO-10303-21; header"))
    if "END-ISO-10303-21;" not in tail:
      findings.append(GateFinding("CRITICAL", str(path), "IFC_TRUNCATED", "Missing END-ISO-10303-21; trailer"))
    text = data.decode("utf-8", "ignore")
    if "IFCPROJECT(" not in text.upper():
      findings.append(GateFinding("CRITICAL", str(path), "IFC_NO_PROJECT", "Missing IFCPROJECT entity in IFC model"))
    guids = re.findall(r"#[0-9]+\s*=\s*IFC[A-Z0-9_]+\(\s*'([0-9A-Za-z_$]{22})'", text)
    if guids and len(guids) != len(set(guids)):
      findings.append(GateFinding("CRITICAL", str(path), "DUP_IFC_GUID", f"Duplicate IFC GlobalIds detected ({len(guids)-len(set(guids))} dupes)"))
    if "DATA;" not in text or text.count("#") < 10:
      findings.append(GateFinding("MAJOR", str(path), "IFC_SPARSE", "IFC DATA section appears empty or incomplete"))
  except OSError as exc:
    findings.append(GateFinding("CRITICAL", str(path), "IFC_UNREADABLE", str(exc)))
  return findings


def _scan_json_nums(obj: Any, loc: str = "$") -> list[str]:
  bad: list[str] = []
  if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
    bad.append(f"{loc}={obj}")
  elif isinstance(obj, dict):
    for k, v in obj.items():
      bad.extend(_scan_json_nums(v, f"{loc}.{k}"))
      if len(bad) >= 5:
        break
  elif isinstance(obj, list):
    for i, v in enumerate(obj[:2000]):
      bad.extend(_scan_json_nums(v, f"{loc}[{i}]"))
      if len(bad) >= 5:
        break
  return bad


def check_json(path: pathlib.Path) -> list[GateFinding]:
  findings: list[GateFinding] = []
  try:
    text = path.read_text(encoding="utf-8")
    obj = json.loads(text)
    if obj in (None, {}, []):
      findings.append(GateFinding("MAJOR", str(path), "JSON_EMPTY", "JSON root object is empty"))
    bad_nums = _scan_json_nums(obj)
    if bad_nums:
      findings.append(GateFinding("CRITICAL", str(path), "JSON_NAN_INF", f"Non-finite numeric values: {', '.join(bad_nums)}"))
    m = PLACEHOLDER_RE.search(text)
    if m:
      findings.append(GateFinding("MAJOR", str(path), "PLACEHOLDER_LEAK", f"Found {m.group(0)!r}"))
  except (ValueError, OSError) as exc:
    findings.append(GateFinding("CRITICAL", str(path), "JSON_INVALID", str(exc)))
  return findings


def check_csv(path: pathlib.Path) -> list[GateFinding]:
  findings: list[GateFinding] = []
  try:
    text = path.read_text(encoding="utf-8", errors="replace")
    rows = list(csv.reader(io.StringIO(text)))
    if len(rows) < 2:
      findings.append(GateFinding("MAJOR", str(path), "CSV_TOO_SHORT", f"Only {len(rows)} row(s)"))
    for r_idx, row in enumerate(rows[:5000], start=1):
      joined = " ".join(row)
      for err in EXCEL_ERRORS:
        if err in joined:
          findings.append(GateFinding("CRITICAL", str(path), "CSV_ERROR_TOKEN", f"Row {r_idx}: {err}"))
          break
      for cell in row:
        if cell.strip().lower() in ("nan", "inf", "-inf", "infinity"):
          findings.append(GateFinding("CRITICAL", str(path), "CSV_NAN_INF", f"Row {r_idx} has {cell!r}"))
          break
      m = PLACEHOLDER_RE.search(joined)
      if m:
        findings.append(GateFinding("MAJOR", str(path), "PLACEHOLDER_LEAK", f"Row {r_idx}: {m.group(0)}"))
        break
  except OSError as exc:
    findings.append(GateFinding("CRITICAL", str(path), "CSV_UNREADABLE", str(exc)))
  return findings


def check_text(path: pathlib.Path) -> list[GateFinding]:
  findings: list[GateFinding] = []
  try:
    text = path.read_text(encoding="utf-8", errors="replace")
    if not text.strip():
      return [GateFinding("CRITICAL", str(path), "TEXT_EMPTY", "File is empty")]
    m = PLACEHOLDER_RE.search(text)
    if m:
      findings.append(GateFinding("MAJOR", str(path), "PLACEHOLDER_LEAK", f"Found {m.group(0)!r}"))
  except OSError as exc:
    findings.append(GateFinding("CRITICAL", str(path), "TEXT_UNREADABLE", str(exc)))
  return findings


def snapshot_mtimes(workdir: str | pathlib.Path) -> dict[str, float]:
  root = pathlib.Path(workdir)
  snap: dict[str, float] = {}
  if not root.exists():
    return snap
  for p in root.rglob("*"):
    if not p.is_file():
      continue
    rel = str(p.relative_to(root))
    if any(part.startswith(".") or part == "__pycache__" for part in p.relative_to(root).parts):
      continue
    snap[rel] = p.stat().st_mtime
  return snap


def check_zip(path: pathlib.Path) -> list[GateFinding]:
  findings: list[GateFinding] = []
  try:
    with zipfile.ZipFile(path, "r") as zf:
      infos = [i for i in zf.infolist() if not i.is_dir()]
      if not infos:
        return [GateFinding("CRITICAL", str(path), "ZIP_EMPTY", "ZIP archive contains no files")]
      bad = zf.testzip()
      if bad is not None:
        return [GateFinding("CRITICAL", str(path), "ZIP_CORRUPT", f"Corrupt member: {bad}")]
      import tempfile
      with tempfile.TemporaryDirectory(prefix="apex-zip-") as td:
        td_path = pathlib.Path(td)
        for info in infos[:200]:
          if info.file_size == 0:
            findings.append(GateFinding("CRITICAL", f"{path}!{info.filename}", "EMPTY_FILE", "0-byte file inside ZIP"))
            continue
          if info.file_size > 50 * 1024 * 1024:
            continue
          ext = pathlib.Path(info.filename).suffix.lower()
          if ext not in (".xlsx", ".docx", ".pdf", ".ifc", ".dxf", ".json", ".csv", ".md", ".txt", ".yaml", ".yml"):
            continue
          out_f = td_path / pathlib.Path(info.filename).name
          out_f.write_bytes(zf.read(info))
          sub: list[GateFinding] = []
          if ext == ".xlsx":
            sub = check_xlsx(out_f)
          elif ext == ".docx":
            sub = check_docx(out_f)
          elif ext == ".pdf":
            sub = check_pdf(out_f)
          elif ext == ".ifc":
            sub = check_ifc(out_f)
          elif ext == ".dxf":
            sub = check_dxf(out_f)
          elif ext == ".json":
            sub = check_json(out_f)
          elif ext == ".csv":
            sub = check_csv(out_f)
          elif ext in (".md", ".txt", ".yaml", ".yml"):
            sub = check_text(out_f)
          elif ext == ".py":
            sub = check_py_syntax(out_f)
          for f in sub:
            findings.append(GateFinding(f.severity, f"{path}!{info.filename}", f.code, f.detail))
  except (zipfile.BadZipFile, OSError) as exc:
    findings.append(GateFinding("CRITICAL", str(path), "ZIP_CORRUPT", str(exc)))
  return findings


def check_py_syntax(path: pathlib.Path) -> list[GateFinding]:
  """Zero-token syntax audit for Python deliverables (e.g., output/solution.py)."""
  import ast
  try:
    src = path.read_text(encoding="utf-8", errors="replace")
    ast.parse(src, filename=str(path))
    return []
  except SyntaxError as exc:
    return [GateFinding("CRITICAL", str(path), "PY_SYNTAX_ERROR", f"line {exc.lineno}: {exc.msg}")]
  except Exception as exc:
    return [GateFinding("CRITICAL", str(path), "UNREADABLE_PY", str(exc))]


def audit_workspace(
    workdir: str | pathlib.Path,
    baseline_mtimes: dict[str, float] | None = None,
    require_deliverables: bool = False,
) -> dict[str, Any]:
  root = pathlib.Path(workdir)
  findings: list[GateFinding] = []
  audited: list[str] = []
  if not root.exists():
    return {
        "ok": False,
        "audited_count": 0,
        "audited": [],
        "findings": [asdict(GateFinding("CRITICAL", str(root), "NO_WORKDIR", "Workdir missing"))],
    }
  for p in sorted(root.rglob("*")):
    if not p.is_file():
      continue
    rel = str(p.relative_to(root))
    if any(part.startswith(".") or part == "__pycache__" for part in p.relative_to(root).parts):
      continue
    if baseline_mtimes is not None and rel in baseline_mtimes:
      if abs(baseline_mtimes[rel] - p.stat().st_mtime) < 1e-3:
        continue
    if any(pat in p.name for pat in STRAY_PATTERNS):
      findings.append(GateFinding("WARN", rel, "STRAY_FILE", "Temporary/lock file in workspace"))
      continue
    audited.append(rel)
    if p.stat().st_size == 0:
      findings.append(GateFinding("CRITICAL", rel, "EMPTY_FILE", "0-byte deliverable file"))
      continue
    ext = p.suffix.lower()
    if ext == ".zip":
      findings.extend(check_zip(p))
    elif ext == ".xlsx":
      findings.extend(check_xlsx(p))
    elif ext == ".docx":
      findings.extend(check_docx(p))
    elif ext == ".pdf":
      findings.extend(check_pdf(p))
    elif ext == ".ifc":
      findings.extend(check_ifc(p))
    elif ext == ".dxf":
      findings.extend(check_dxf(p))
    elif ext == ".json":
      findings.extend(check_json(p))
    elif ext == ".csv":
      findings.extend(check_csv(p))
    elif ext in (".md", ".txt", ".yaml", ".yml"):
      findings.extend(check_text(p))
    elif ext == ".py":
      findings.extend(check_py_syntax(p))

  check_template_parity_findings = check_template_parity(root, audited)
  findings.extend(check_template_parity_findings)

  if require_deliverables and not audited:
    findings.append(
        GateFinding(
            "CRITICAL",
            str(root),
            "NO_DELIVERABLES_WRITTEN",
            "No new or modified deliverable files were written in the workspace.",
        )
    )

  crit = [f for f in findings if f.severity in ("CRITICAL", "MAJOR")]
  return {
      "ok": len(crit) == 0,
      "audited_count": len(audited),
      "audited": audited[:100],
      "findings": [asdict(f) for f in findings[:50]],
  }


def _xlsx_sheet_names(path: pathlib.Path) -> set[str]:
  import xml.etree.ElementTree as ET
  try:
    with zipfile.ZipFile(path, "r") as zf:
      if "xl/workbook.xml" not in zf.namelist():
        return set()
      root = ET.fromstring(zf.read("xl/workbook.xml"))
      return {el.attrib.get("name", "") for el in root.iter() if el.tag.endswith("sheet") and el.attrib.get("name")}
  except Exception:
    return set()


def check_template_parity(root: pathlib.Path, audited: list[str]) -> list[GateFinding]:
  findings: list[GateFinding] = []
  tpl_sheets: dict[str, set[str]] = {}
  skip_dirs = {".git", "__pycache__", ".venv", "node_modules"}
  for p in root.rglob("*.xlsx"):
    if any(part in skip_dirs for part in p.parts):
      continue
    rel = str(p.relative_to(root))
    if "template" in rel.lower():
      stem = re.sub(r"[_\-\s]*template[_\-\s]*", "", p.stem, flags=re.I).lower()
      sheets = _xlsx_sheet_names(p)
      if stem and sheets:
        tpl_sheets[stem] = sheets
  if not tpl_sheets:
    return findings
  for rel in audited:
    if not rel.lower().endswith(".xlsx") or "template" in rel.lower():
      continue
    p = root / rel
    if not p.is_file():
      continue
    stem = re.sub(r"[_\-\s]*template[_\-\s]*", "", p.stem, flags=re.I).lower()
    expected = tpl_sheets.get(stem)
    if expected:
      actual = _xlsx_sheet_names(p)
      missing = sorted(expected - actual)
      if missing:
        findings.append(GateFinding(
            "MAJOR",
            rel,
            "XLSX_TEMPLATE_SHEET_MISMATCH",
            f"Deliverable missing template sheet(s): {missing}",
        ))
  return findings


def ple_eq1_score(p_frac: float, hard_gates_ok: bool, o_prime: float) -> float:
  p = max(0.0, min(1.0, p_frac))
  o = max(0.0, min(1.0, o_prime))
  g = 1.0 if hard_gates_ok else 0.0
  return 0.4 * p + 0.6 * g * o


def check_dxf(path: pathlib.Path) -> list[GateFinding]:
  findings: list[GateFinding] = []
  try:
    text = path.read_text(encoding="utf-8", errors="ignore")
    if "SECTION" not in text or "EOF" not in text:
      findings.append(GateFinding("CRITICAL", str(path), "CORRUPT_DXF", "DXF missing SECTION or EOF"))
  except Exception as exc:
    findings.append(GateFinding("CRITICAL", str(path), "UNREADABLE_DXF", f"{exc}"))
  return findings


_REV_RE = re.compile(r"(?:^|[_\-\s])rev[_\-\s]?([0-9]+|[A-Z])(?=[_\-\s.]|$)", re.IGNORECASE)
_AUTH_PATTERNS: list[tuple[str, int, re.Pattern[str]]] = [
    ("AHJ_Letter", 80, re.compile(r"(ahj|plan[_\-\s]?check|building[_\-\s]?dept|inspector)", re.I)),
    ("Addendum", 70, re.compile(r"(addend|add[_\-\s]?[0-9]|bulletin)", re.I)),
    ("RFI_Response", 60, re.compile(r"(rfi|clarif|correspond|email|memo|response)", re.I)),
    ("Field_Directive", 50, re.compile(r"(field[_\-\s]?dir|change[_\-\s]?order|asi\b)", re.I)),
    ("IFC", 40, re.compile(r"(\bifc\b|issued[_\-\s]?for[_\-\s]?const|for[_\-\s]?construction)", re.I)),
    ("Bid", 30, re.compile(r"(\bbid\b|tender|quote|pricing|catalog)", re.I)),
    ("Permit", 20, re.compile(r"(permit|submittal)", re.I)),
    ("Preliminary", 10, re.compile(r"(prelim|draft|concept|dd\b|sd\b)", re.I)),
]


def _classify_authority(rel: str) -> tuple[str, int]:
  for name, rank, pat in _AUTH_PATTERNS:
    if pat.search(rel):
      return name, rank
  return "Standard", 25


def _rev_sort_key(tag: str) -> tuple[int, str]:
  t = tag.upper()
  if t.isdigit():
    return (1, f"{int(t):05d}")
  return (0, t)


def build_revision_graph(workdir: str | pathlib.Path, out_md: str | pathlib.Path) -> str:
  root = pathlib.Path(workdir)
  all_files: list[str] = []
  if root.exists():
    for p in sorted(root.rglob("*")):
      if not p.is_file():
        continue
      rel = str(p.relative_to(root))
      if any(part.startswith(".") or part == "__pycache__" for part in p.relative_to(root).parts):
        continue
      all_files.append(rel)

  # Detect superseded sibling revisions (e.g. RevA vs RevC, Rev1 vs Rev2)
  rev_groups: dict[tuple[str, str], list[tuple[tuple[int, str], str, str]]] = {}
  for rel in all_files:
    m = _REV_RE.search(pathlib.Path(rel).stem)
    if m:
      stem_norm = _REV_RE.sub("", pathlib.Path(rel).stem).strip("_- ").lower()
      ext = pathlib.Path(rel).suffix.lower()
      rev_groups.setdefault((stem_norm, ext), []).append((_rev_sort_key(m.group(1)), m.group(1), rel))

  superseded: dict[str, str] = {}
  latest_revs: list[str] = []
  for _, items in rev_groups.items():
    if len(items) >= 2:
      items.sort(key=lambda x: x[0])
      winner_tag, winner_rel = items[-1][1], items[-1][2]
      latest_revs.append(f"- **GOVERNING (Rev {winner_tag}):** `{winner_rel}`")
      for _, old_tag, old_rel in items[:-1]:
        superseded[old_rel] = f"Superseded by Rev {winner_tag} (`{winner_rel}`)"

  ranked = []
  for rel in all_files:
    auth, score = _classify_authority(rel)
    if score >= 40 and rel not in superseded:
      ranked.append((score, auth, rel))
  ranked.sort(key=lambda x: (-x[0], x[2]))

  templates = [r for r in all_files if "template" in r.lower()]
  models = [r for r in all_files if pathlib.Path(r).suffix.lower() in (".ifc", ".dxf", ".dwg", ".step", ".stp")]

  lines = [
      "# SINGLE SOURCE OF TRUTH — Revision Authority Graph (Zero-Token Pre-Index)",
      f"- Workspace: `{root}` | Total files: `{len(all_files)}`",
      "- Hierarchy: `AHJ_Letter > Addendum > RFI_Response > Field_Directive > IFC > Bid > Permit > Preliminary`",
      "",
      "## 1. High-Authority Governing Documents (Read FIRST)",
  ]
  if ranked:
    for _, auth, rel in ranked[:35]:
      lines.append(f"- `[{auth}]` `{rel}`")
  else:
    lines.append("- *(No explicit AHJ/Addendum/RFI filenames detected; verify dates inside PDFs/emails.)*")

  lines.append("")
  lines.append("## 2. SUPERSEDED Revisions (DO NOT USE FOR CALCULATIONS)")
  if superseded:
    for old_rel, reason in sorted(superseded.items()):
      lines.append(f"- **SUPERSEDED:** `{old_rel}` -> {reason}")
  else:
    lines.append("- *(No duplicate RevA/RevB filename pairs detected; still verify internal document dates.)*")

  if latest_revs:
    lines.append("")
    lines.append("## 3. Latest Active Revisions")
    lines.extend(latest_revs[:25])

  if templates:
    lines.append("")
    lines.append("## 4. Deliverable Templates")
    lines.extend([f"- `{t}`" for t in templates[:20]])

  if models:
    lines.append("")
    lines.append("## 5. CAD / BIM Models")
    lines.extend([f"- `{m}`" for m in models[:20]])

  md = "\n".join(lines) + "\n"
  out_path = pathlib.Path(out_md)
  out_path.parent.mkdir(parents=True, exist_ok=True)
  out_path.write_text(md, encoding="utf-8")

  summary = (
      f"TOTAL_FILES={len(all_files)} | HIGH_AUTH={len(ranked)} | "
      f"SUPERSEDED={len(superseded)} | TEMPLATES={len(templates)} | CAD_BIM={len(models)}\n"
      + "GOVERNING_TOP: " + ", ".join(r[2] for r in ranked[:15]) + "\n"
      + ("SUPERSEDED_FILES: " + ", ".join(sorted(superseded.keys())[:10]) + "\n" if superseded else "")
      + ("TEMPLATES: " + ", ".join(templates[:10]) + "\n" if templates else "")
      + "FULL_GRAPH_PATH: " + str(out_path)
  )
  return summary


def save_checkpoint(workdir: str | pathlib.Path, audited: list[str], ckpt_dir: str | pathlib.Path) -> int:
  import hashlib
  import shutil
  root = pathlib.Path(workdir)
  dst = pathlib.Path(ckpt_dir)
  if dst.exists():
    shutil.rmtree(dst, ignore_errors=True)
  dst.mkdir(parents=True, exist_ok=True)
  saved = 0
  entries: list[dict[str, str]] = []
  for rel in audited:
    p = pathlib.Path(rel)
    src_f = p if p.is_absolute() else (root / rel)
    if src_f.is_file() and src_f.stat().st_size <= 95 * 1024 * 1024:
      if p.is_absolute():
        digest = hashlib.sha1(str(p).encode("utf-8")).hexdigest()[:12]
        slot = f"__abs__/{digest}_{p.name}"
      else:
        slot = rel
      target = dst / "files" / slot
      target.parent.mkdir(parents=True, exist_ok=True)
      shutil.copy2(src_f, target)
      entries.append({"orig": rel, "slot": slot})
      saved += 1
  (dst / "manifest.json").write_text(json.dumps(entries), encoding="utf-8")
  return saved


def restore_checkpoint(workdir: str | pathlib.Path, ckpt_dir: str | pathlib.Path) -> int:
  import shutil
  root = pathlib.Path(workdir)
  src = pathlib.Path(ckpt_dir)
  mf = src / "manifest.json"
  if not mf.is_file():
    return 0
  entries = json.loads(mf.read_text(encoding="utf-8"))
  restored = 0
  for item in entries:
    if isinstance(item, dict):
      orig = item["orig"]
      slot = item["slot"]
    else:
      orig = item
      slot = item
    f = src / "files" / slot
    if f.is_file():
      p = pathlib.Path(orig)
      target = p if p.is_absolute() else (root / orig)
      target.parent.mkdir(parents=True, exist_ok=True)
      shutil.copy2(f, target)
      restored += 1
  return restored


def _xlsx_sheet_headers(path: pathlib.Path, max_cols: int = 12) -> dict[str, list[str]]:
  """Zero-token stdlib extractor for .xlsx sheet names and first-row headers."""
  import xml.etree.ElementTree as ET
  out: dict[str, list[str]] = {}
  try:
    with zipfile.ZipFile(path, "r") as zf:
      names = set(zf.namelist())
      if "xl/workbook.xml" not in names:
        return out
      shared: list[str] = []
      if "xl/sharedStrings.xml" in names:
        ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
        for si in ss_root.iter():
          if si.tag.endswith("si"):
            txt = "".join(t.text or "" for t in si.iter() if t.tag.endswith("t"))
            shared.append(txt.strip()[:40])
      wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
      sheet_names = [
          el.attrib.get("name", "")
          for el in wb_root.iter()
          if el.tag.endswith("sheet") and el.attrib.get("name")
      ]
      for idx, sname in enumerate(sheet_names[:8], start=1):
        sf = f"xl/worksheets/sheet{idx}.xml"
        headers: list[str] = []
        if sf in names:
          sh_root = ET.fromstring(zf.read(sf))
          for row in sh_root.iter():
            if row.tag.endswith("row"):
              for cell in row:
                if not cell.tag.endswith("c"):
                  continue
                ctype = cell.attrib.get("t", "")
                val = ""
                for ch in cell:
                  if ch.tag.endswith("v") and ch.text:
                    if ctype == "s":
                      try:
                        val = shared[int(ch.text)]
                      except (ValueError, IndexError):
                        val = ""
                    else:
                      val = ch.text.strip()[:40]
                  elif ch.tag.endswith("is"):
                    val = "".join(t.text or "" for t in ch.iter() if t.tag.endswith("t")).strip()[:40]
                if val:
                  headers.append(val)
                if len(headers) >= max_cols:
                  break
              if headers:
                break
        out[sname] = headers
  except Exception:
    pass
  return out


def deep_scan(workdir: str | pathlib.Path, out_md: str | pathlib.Path) -> str:
  """Zero-token deep structural scanner for .xlsx sheets/headers, .csv headers, .dxf layers, and .ifc entities."""
  root = pathlib.Path(workdir)
  skip_dirs = {".git", "__pycache__", ".venv", "node_modules"}
  xlsx_info: list[str] = []
  csv_info: list[str] = []
  dxf_info: list[str] = []
  ifc_info: list[str] = []

  for p in sorted(root.rglob("*")):
    if not p.is_file() or any(part in skip_dirs for part in p.parts):
      continue
    rel = str(p.relative_to(root))
    ext = p.suffix.lower()
    if ext == ".xlsx" and len(xlsx_info) < 40:
      sh_map = _xlsx_sheet_headers(p)
      if sh_map:
        parts = [f"{k}{hdr[:6]}" if hdr else k for k, hdr in sh_map.items()]
        xlsx_info.append(f"- `{rel}` -> sheets: `{parts}`")
      else:
        sheets = sorted(_xlsx_sheet_names(p))
        if sheets:
          xlsx_info.append(f"- `{rel}` -> sheets: `{sheets}`")
    elif ext == ".csv" and len(csv_info) < 30 and p.stat().st_size <= 20 * 1024 * 1024:
      try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
          reader = csv.reader(fh)
          hdr = [c.strip()[:32] for c in next(reader, [])][:14]
        if hdr:
          csv_info.append(f"- `{rel}` -> cols: `{hdr}`")
      except Exception:
        pass
    elif ext == ".dxf" and len(dxf_info) < 25 and p.stat().st_size <= 25 * 1024 * 1024:
      try:
        txt = p.read_text(encoding="utf-8", errors="ignore")
        layers = sorted(set(re.findall(r"(?m)^LAYER\r?\n(?:.*\r?\n){1,8}?^\s*2\r?\n([^\r\n]+)", txt)))[:20]
        dxf_info.append(f"- `{rel}` -> layers ({len(layers)}): `{layers}`")
      except Exception:
        pass
    elif ext == ".ifc" and len(ifc_info) < 15 and p.stat().st_size <= 50 * 1024 * 1024:
      try:
        txt = p.read_text(encoding="utf-8", errors="ignore")
        counts: dict[str, int] = {}
        for m in re.finditer(r"=\s*(IFC(?:WALL|BEAM|COLUMN|SLAB|SPACE|BUILDINGSTOREY|PIPESEGMENT|DUCTSEGMENT|ROOF|FOOTING)[A-Z0-9_]*)\s*\(", txt):
          k = m.group(1)
          counts[k] = counts.get(k, 0) + 1
        top = sorted(counts.items(), key=lambda kv: -kv[1])[:10]
        ifc_info.append(f"- `{rel}` -> key entities: `{dict(top)}`")
      except Exception:
        pass

  lines = [
      "# WORKSPACE DEEP MAP (Zero-Token Pre-Scan)",
      f"- Root: `{root}` | XLSX: `{len(xlsx_info)}` | CSV: `{len(csv_info)}` | DXF: `{len(dxf_info)}` | IFC: `{len(ifc_info)}`",
      "",
      "## Spreadsheets (.xlsx sheets & headers)",
      *(xlsx_info or ["- *(none)*"]),
      "",
      "## Tabular CSV Files (headers)",
      *(csv_info or ["- *(none)*"]),
      "",
      "## CAD Drawings (.dxf layers)",
      *(dxf_info or ["- *(none)*"]),
      "",
      "## BIM Models (.ifc key entities)",
      *(ifc_info or ["- *(none)*"]),
      "",
  ]
  out_path = pathlib.Path(out_md)
  out_path.parent.mkdir(parents=True, exist_ok=True)
  out_path.write_text("\n".join(lines), encoding="utf-8")
  return f"DEEP_SCAN: XLSX={len(xlsx_info)} CSV={len(csv_info)} DXF={len(dxf_info)} IFC={len(ifc_info)} | MAP={out_path}"


_DELIV_RE = re.compile(
    r"(?:/app/output/[A-Za-z0-9_.\-/]+|(?<![A-Za-z0-9_/\-])([A-Za-z0-9_\-]+\.(?:xlsx|docx|pdf|ifc|dxf|zip|csv|json|py)))",
    re.I,
)
_OUTPUT_CONTRACT_RE = re.compile(
    r"(?:(?:output|submission|save(?:d)?\s+to|write\s+to|deliver(?:able)?|produce|create|export\s+to|path[:\s]+)[^\n]{0,40}?)"
    r"((?:/(?:app|filesystem)/[A-Za-z0-9_.\-/]+|(?:output|submission)/[A-Za-z0-9_.\-/]+|[A-Za-z0-9_\-]+\.(?:xlsx|docx|pdf|ifc|dxf|zip|py)))",
    re.I,
)
_IGNORE_EXT_NAMES = {"example.xlsx", "file.pdf", "file.xlsx", "input.csv", "output.csv"}


def extract_deliverable_contract(instruction: str, out_md: str | pathlib.Path) -> list[str]:
  """Zero-token Deliverable Contract extractor (Harness-Bench anti-contract-failure)."""
  found: list[str] = []
  seen: set[str] = set()
  for m in _DELIV_RE.finditer(instruction or ""):
    tok = m.group(0).strip(".,;:)'\"`")
    low = tok.lower()
    if low in _IGNORE_EXT_NAMES or low.startswith("template"):
      continue
    if tok not in seen:
      seen.add(tok)
      found.append(tok)
  found = found[:25]
  lines = [
      "# DELIVERABLE CONTRACT (Auto-Extracted, Zero-Token)",
      "- Verify EVERY filename below exists at the exact required path before finishing:",
      *([f"- [ ] `{f}`" for f in found] if found else ["- *(No explicit file extensions detected in prompt.)*"]),
      "",
  ]
  out_path = pathlib.Path(out_md)
  out_path.parent.mkdir(parents=True, exist_ok=True)
  out_path.write_text("\n".join(lines), encoding="utf-8")
  return found


def extract_required_outputs(instruction: str) -> list[str]:
  """Extract high-confidence REQUIRED output filenames/paths (avoids flagging input reference PDFs)."""
  req: list[str] = []
  seen: set[str] = set()
  for m in _OUTPUT_CONTRACT_RE.finditer(instruction or ""):
    tok = m.group(1).strip(".,;:)'\"`")
    low = tok.lower()
    if low in _IGNORE_EXT_NAMES or low.startswith("template") or low.endswith((".pdf",)):
      continue
    if pathlib.Path(tok).name.lower() in seen:
      continue
    seen.add(pathlib.Path(tok).name.lower())
    req.append(tok)
  if "submission.zip" in (instruction or "").lower() and "submission.zip" not in seen:
    req.append("submission.zip")
  return req[:15]


def check_contract_deliverables(
    workdir: str | pathlib.Path,
    required: list[str],
    baseline_mtimes: dict[str, float] | None = None,
    extra_roots: list[str] | None = None,
) -> list[GateFinding]:
  """Verify every high-confidence output filename exists on disk or inside a deliverable .zip."""
  if not required:
    return []
  present_names: set[str] = set()
  present_rels: set[str] = set()
  roots = [pathlib.Path(workdir)] + [pathlib.Path(r) for r in (extra_roots or []) if pathlib.Path(r).is_dir()]
  for root in roots:
    if not root.exists():
      continue
    for p in root.rglob("*"):
      if not p.is_file():
        continue
      present_names.add(p.name.lower())
      present_rels.add(str(p).lower())
      if p.suffix.lower() == ".zip":
        try:
          with zipfile.ZipFile(p, "r") as zf:
            for nm in zf.namelist():
              present_names.add(pathlib.Path(nm).name.lower())
        except Exception:
          pass
  findings: list[GateFinding] = []
  base_names = {pathlib.Path(k).name.lower() for k in (baseline_mtimes or {})}
  for tok in required:
    name = pathlib.Path(tok).name.lower()
    if name in present_names:
      continue
    # Skip tokens that never looked like explicit output paths and already vanished/weren't asked explicitly
    if name not in base_names:
      findings.append(GateFinding(
          "CRITICAL",
          tok,
          "MISSING_REQUIRED_DELIVERABLE",
          f"Required output `{tok}` not found in workspace, /app/output, or deliverable ZIP.",
      ))
  return findings


def detect_discipline_skill(instruction: str, deep_map_text: str = "") -> tuple[str, str]:
  """SkillsBench-style Micro-Skill router with word-boundary weighted scoring.

  Prevents substring false positives observed in CI run 51824890048 (e.g.,
  'product'/'conductor' matching 'duct' -> MEP_ROUTING on roof-deck-design,
  or 'execute' matching 'cut' -> CIVIL_SITE).
  """
  instr_l = (instruction or "").lower()
  meta_l = (deep_map_text or "").lower()

  def _score(patterns: tuple[tuple[str, int], ...]) -> int:
    pts = 0
    for pat, w in patterns:
      if re.search(pat, instr_l):
        pts += w * 2
      elif re.search(pat, meta_l):
        pts += w
    return pts

  scores = {
      "MEP_ROUTING": _score((
          (r"\bmep\b", 4), (r"\brouting\b", 4), (r"\bmodel\.ifc\b", 4),
          (r"\bclash(?:es)?\b", 3), (r"\bducts?\b", 3), (r"\bpip(?:e|es|ing)\b", 3),
          (r"\bbusway\b", 3), (r"\bcrah\b", 3), (r"\bsprinkler\b", 2),
      )),
      "STRUCTURAL": _score((
          (r"\broof[\s\-]?deck\b", 5), (r"\bdiaphragm\b", 5), (r"\baisc\b", 4),
          (r"\bseismic\b", 4), (r"\bwind\b", 2), (r"\bshear\b", 3),
          (r"\bbeams?\b", 2), (r"\bcolumns?\b", 2), (r"\bjoist\b", 3),
          (r"\beor\b", 3), (r"\bstructural\b", 3),
      )),
      "ELECTRICAL": _score((
          (r"\bpandapower\b", 4), (r"\bcables?\b", 3), (r"\bvoltage\b", 3),
          (r"\bbackfeed\b", 4), (r"\bsolar\b", 4), (r"\binterconnect\b", 4),
          (r"\bdivision\s*26\b", 5), (r"\bswitchboard\b", 3), (r"\bfeeder\b", 3),
          (r"\bampacity\b", 3), (r"\b(?:mv|lv)\b", 2), (r"\btransformer\b", 3),
      )),
      "CIVIL_SITE": _score((
          (r"\bgrading\b", 4), (r"\bcut[\s\-/]*(?:and[\s\-/]*)?fill\b", 5),
          (r"\bspillway\b", 5), (r"\bfooting\b", 4), (r"\bsettlement\b", 4),
          (r"\bshoring\b", 4), (r"\bcompaction\b", 4), (r"\bearthwork\b", 4),
          (r"\bparcel\b", 3), (r"\bsite[\s\-]?model\b", 4), (r"\blandscape\b", 3),
          (r"\bestimate\b", 2), (r"\.dxf\b", 1),
      )),
      "MECHANICAL_THERMAL": _score((
          (r"\bles\b", 4), (r"\bcfd\b", 4), (r"\bmesh\b", 3), (r"\bfire\b", 3),
          (r"\bcooling\b", 3), (r"\bheat[\s\-]?rejection\b", 4), (r"\bflush\b", 3),
          (r"\blife[\s\-]?cycle\b", 3), (r"\bhvac\b", 3), (r"\bchiller\b", 3),
      )),
  }
  best_disc, best_pts = max(scores.items(), key=lambda kv: kv[1])
  if best_pts < 3:
    best_disc = "GENERAL"

  templates = {
      "MEP_ROUTING": (
          "[MICRO-SKILL: MEP / 3D ROUTING]\n"
          "- Never guess 3D (x,y,z) coordinates in prose. Use `route_mep_3d_grid()`, `check_3d_clearance()`, and `aabb_overlap_mm()` from `/tmp/_apex_toolbox.py`.\n"
          "- IFC4 API safety: pass tuples/lists of entity instances to `RelatedObjects` (never a single instance); never assign derived attributes; verify `audit_ifc_inventory()` GlobalId uniqueness.\n"
          "- Check `DELIVERABLE_CONTRACT.md` for exact output filename (`solution.py`, `model.ifc`, or `submission.zip`) and test `python3 output/solution.py` headlessly.\n"
      ),
      "STRUCTURAL": (
          "[MICRO-SKILL: STRUCTURAL / AISC]\n"
          "- Enforce G=1 hard gates FIRST (D/C <= 0.9985 to absorb floating-point rounding), then optimize weight/cost (O').\n"
          "- If `/tmp/aisc-shapes.csv` is present, use `steel_aisc_query()` from `/tmp/_apex_toolbox.py` sorted by ascending weight W.\n"
          "- Verify 2D coverage with `check_rect_coverage()`, units via `convert_unit()`, and recalculate `.xlsx` via LibreOffice headless.\n"
      ),
      "ELECTRICAL": (
          "[MICRO-SKILL: ELECTRICAL / POWER]\n"
          "- Verify unit homogeneity (`kW` vs `kVA`, `A`, `V`, `ohm/km`) with `convert_unit()` (stdlib) or `pint` if listed in `TASK_ENV`.\n"
          "- Use `voltage_drop_3ph()` from `/tmp/_apex_toolbox.py` (or `pandapower` if in `TASK_ENV`) to check VD, ampacity & source balance.\n"
          "- Cross-check all numbers between `.xlsx`/`.docx` deliverables and `final_message.md` before finishing.\n"
      ),
      "CIVIL_SITE": (
          "[MICRO-SKILL: CIVIL / GEOTECH / SITE]\n"
          "- Use `cut_fill_balance()`, `polygon_area_2d()`, and `point_in_polygon_2d()` from `/tmp/_apex_toolbox.py` (stdlib, works even without `shapely`).\n"
          "- Verify governing revision overrides (`AHJ_Letter > Addendum > RFI`) and avoid superseded drawings.\n"
          "- Ensure IFC4/DXF deliverables pass `gate_verifier.py` with zero corrupt headers or duplicate GlobalIds.\n"
      ),
      "MECHANICAL_THERMAL": (
          "[MICRO-SKILL: MECHANICAL / THERMAL / CFD]\n"
          "- Verify unit homogeneity (`BTU/hr` vs `kW`, `gpm` vs `m3/s`, `psi` vs `kPa`, `C` vs `K`) with `convert_unit()` from `/tmp/_apex_toolbox.py`.\n"
          "- Check `verify_conservation_balance()` (mass/energy/flow) and `mc_sensitivity_check()` (±1% ambient/boundary shift).\n"
          "- For memos/reports, cite governing criteria & QA bands numerically matching the computed script output.\n"
      ),
      "GENERAL": (
          "[MICRO-SKILL: GENERAL ENGINEERING]\n"
          "- Follow `SINGLE_SOURCE_OF_TRUTH.md`, `WORKSPACE_MAP.md`, and `DELIVERABLE_CONTRACT.md`.\n"
          "- Run all calculations in Python (`TASK_ENV` lists installed libs), cache `.xlsx` formulas via LibreOffice headless, and verify zero TBD/NaN leaks.\n"
      ),
  }
  return best_disc, templates[best_disc]


def build_metadata_db(
    workdir: str | pathlib.Path,
    db_path: str | pathlib.Path = "/tmp/memory/WORKSPACE_INDEX.sqlite",
) -> str:
  """Build a zero-token SQLite metadata index of project files and key structures.

  Implements metadata-assisted search (arXiv:2611.12122v1 Sec 4.2.2) so agents
  replace 10-30 ls/find/grep turns with a single SQL lookup.
  """
  import sqlite3
  root = pathlib.Path(workdir)
  db_p = pathlib.Path(db_path)
  db_p.parent.mkdir(parents=True, exist_ok=True)
  if db_p.exists():
    db_p.unlink()
  conn = sqlite3.connect(str(db_p))
  cur = conn.cursor()
  cur.execute(
      "CREATE TABLE files (path TEXT PRIMARY KEY, name TEXT, ext TEXT, dir TEXT,"
      " size_bytes INTEGER, authority_tier TEXT, auth_rank INTEGER)"
  )
  cur.execute(
      "CREATE TABLE entries (path TEXT, kind TEXT, locator TEXT, preview TEXT)"
  )
  skip_dirs = {".git", "__pycache__", ".venv", "node_modules"}
  file_count = 0
  entry_count = 0
  for p in sorted(root.rglob("*")):
    if not p.is_file() or any(part in skip_dirs or part.startswith(".") for part in p.parts):
      continue
    if file_count >= 1500:
      break
    rel = str(p.relative_to(root))
    ext = p.suffix.lower()
    size = p.stat().st_size
    tier, rank = _classify_authority(rel)
    cur.execute(
        "INSERT OR REPLACE INTO files VALUES (?,?,?,?,?,?,?)",
        (rel, p.name, ext, str(p.parent.relative_to(root)), size, tier, rank),
    )
    file_count += 1
    if ext == ".xlsx" and size <= 30 * 1024 * 1024:
      for sname, hdr in _xlsx_sheet_headers(p, max_cols=10).items():
        cur.execute("INSERT INTO entries VALUES (?,?,?,?)", (rel, "xlsx_sheet", sname, " | ".join(hdr)))
        entry_count += 1
    elif ext == ".csv" and size <= 20 * 1024 * 1024:
      try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
          hdr = [c.strip()[:36] for c in next(csv.reader(fh), [])][:16]
        if hdr:
          cur.execute("INSERT INTO entries VALUES (?,?,?,?)", (rel, "csv_cols", "row1", " | ".join(hdr)))
          entry_count += 1
      except Exception:
        pass
    elif ext == ".dxf" and size <= 25 * 1024 * 1024:
      try:
        txt = p.read_text(encoding="utf-8", errors="ignore")
        layers = sorted(set(re.findall(r"\nLAYER\s*\n(?:.*?\n)*?\s*2\s*\n([^\n\r]+)", txt)))[:30]
        if layers:
          cur.execute("INSERT INTO entries VALUES (?,?,?,?)", (rel, "dxf_layers", f"n={len(layers)}", " | ".join(layers)))
          entry_count += 1
      except Exception:
        pass
    elif ext == ".ifc" and size <= 40 * 1024 * 1024:
      try:
        txt = p.read_text(encoding="utf-8", errors="ignore")
        cnts: dict[str, int] = {}
        for m in re.finditer(r"=\s*(IFC[A-Z0-9]+)\(", txt):
          et = m.group(1)
          if et in ("IFCWALL", "IFCSLAB", "IFCBEAM", "IFCCOLUMN", "IFCFLOWSEGMENT", "IFCFLOWFITTING", "IFCDISTRIBUTIONELEMENT", "IFCBUILDINGSTOREY", "IFCSPACE"):
            cnts[et] = cnts.get(et, 0) + 1
        if cnts:
          cur.execute("INSERT INTO entries VALUES (?,?,?,?)", (rel, "ifc_entities", "summary", ", ".join(f"{k}={v}" for k, v in sorted(cnts.items()))))
          entry_count += 1
      except Exception:
        pass
    elif ext in (".md", ".txt") and size <= 2 * 1024 * 1024:
      try:
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()[:300]
        for idx, ln in enumerate(lines, start=1):
          s = ln.strip()
          if s.startswith("#") or re.match(r"^(?:Section|SECTION|Article|TABLE|APPENDIX|NOTE)\b", s):
            cur.execute("INSERT INTO entries VALUES (?,?,?,?)", (rel, "heading", f"L{idx}", s[:140]))
            entry_count += 1
            if entry_count >= 5000:
              break
      except Exception:
        pass
    elif ext == ".py" and size <= 512 * 1024:
      try:
        import ast as _ast
        tree = _ast.parse(p.read_text(encoding="utf-8", errors="replace"))
        for node in tree.body:
          if isinstance(node, (_ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef)):
            cur.execute("INSERT INTO entries VALUES (?,?,?,?)", (rel, "py_symbol", f"L{node.lineno}", f"{type(node).__name__}:{node.name}"))
            entry_count += 1
      except Exception:
        pass
  cur.execute("CREATE INDEX idx_entries_path ON entries(path)")
  cur.execute("CREATE INDEX idx_entries_kind ON entries(kind)")
  conn.commit()
  conn.close()
  return f"METADB: FILES={file_count} ENTRIES={entry_count} | DB={db_p}"


if __name__ == "__main__":
  import sys
  mode = sys.argv[1] if len(sys.argv) > 1 else "audit"
  target = sys.argv[2] if len(sys.argv) > 2 else "."
  if mode == "snapshot":
    print(json.dumps(snapshot_mtimes(target)))
  elif mode == "revgraph":
    out_md = sys.argv[3] if len(sys.argv) > 3 else "/tmp/memory/SINGLE_SOURCE_OF_TRUTH.md"
    print(build_revision_graph(target, out_md))
  elif mode == "deepscan":
    out_md = sys.argv[3] if len(sys.argv) > 3 else "/tmp/memory/WORKSPACE_MAP.md"
    print(deep_scan(target, out_md))
  elif mode == "metadb":
    out_db = sys.argv[3] if len(sys.argv) > 3 else "/tmp/memory/WORKSPACE_INDEX.sqlite"
    print(build_metadata_db(target, out_db))
  elif mode == "save_ckpt":
    ckpt = sys.argv[3] if len(sys.argv) > 3 else "/tmp/_apex_checkpoint"
    rels = json.loads(sys.argv[4]) if len(sys.argv) > 4 else []
    print(save_checkpoint(target, rels, ckpt))
  elif mode == "restore_ckpt":
    ckpt = sys.argv[3] if len(sys.argv) > 3 else "/tmp/_apex_checkpoint"
    print(restore_checkpoint(target, ckpt))
  else:
    base = json.loads(sys.argv[3]) if len(sys.argv) > 3 else None
    req = (sys.argv[4].lower() == "true") if len(sys.argv) > 4 else False
    print(json.dumps(audit_workspace(target, base, require_deliverables=req)))
