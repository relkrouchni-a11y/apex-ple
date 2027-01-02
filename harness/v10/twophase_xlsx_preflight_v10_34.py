"""APEX-HERMES v10.34 (Wave 48): Two-Phase Frictional Pressure Drop (MSH 1986 &
Friedel 1979) + ASME B31.1 Power Piping, Zero-Dependency Stdlib OOXML .xlsx
Formula Auditor, and Container Preflight & Traceback Compression Auditor.

Pure Python standard library (zero external dependencies — aligned with
APEX-HERMES v12.0 zero-venv task-container architecture).

Verified Standards & 2025-2026 Non-Kaggle Research Sources:
1. Two-Phase Pressure Drop & ASME B31.1 Power Piping:
   - Müller-Steinhagen & Heck (1986), Friedel (1979) via CalebBell/fluids
     (https://fluids.readthedocs.io/fluids.two_phase.html)
   - ASME B31.1 Para. 104.1.2 (Table 104.1.2 y-factor) & Para. 102.3.2
     (https://www.nrc.gov/docs/ML0314/ML031470592.pdf)
2. Zero-Dependency OOXML SpreadsheetML (.xlsx) Auditing:
   - ECMA-376 SpreadsheetML (https://learn.microsoft.com/en-us/office/open-xml/spreadsheet/structure-of-a-spreadsheetml-document)
   - FLARE (arXiv:2506.17330), MBABench (arXiv:2605.22664v5), Spreadsheet Agent Auditing (arXiv:2604.20070v1)
3. Container Preflight, Stdout/Traceback Compression & Tri-State Failure Recovery (2025-2026):
   - IntAct (arXiv:2610.04375v1), Squeez (arXiv:2604.04979v1), Agency (arXiv:2611.12122v1),
     EnvAgent/EnvBench (arXiv:2611.23258v1), DeployBench (arXiv:2606.05238v2),
     Verification-Stopping Asymmetry (arXiv:2612.31933v1), ResearchEnvBench (arXiv:2603.06739v2).
"""

from __future__ import annotations

import importlib.util
import io
import math
import os
import posixpath
import re
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


# =============================================================================
# 1. Two-Phase Frictional Pressure Drop (MSH & Friedel) + ASME B31.1 Piping
# =============================================================================

@dataclass
class TwoPhaseResult:
    passed: bool
    mass_flux_g: float
    dp_lo_pa_m: float
    dp_go_pa_m: float
    dp_msh_pa_m: float
    dp_friedel_pa_m: float
    phi_lo_sq: float
    rho_h: float
    blocking_errors: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class ASMEB311Result:
    passed: bool
    y_coeff: float
    t_m_in: float
    t_mill_in: float
    wall_ok: bool
    s_e_psi: float
    s_a_std_psi: float
    s_a_lib_psi: float
    exp_ok: bool
    blocking_errors: List[Dict[str, Any]] = field(default_factory=list)


class TwoPhaseAndASMEB311Verifier:
    """Deterministic MSH (1986), Friedel (1979), and ASME B31.1 verifier."""

    @staticmethod
    def darcy_colebrook(re_num: float, rel_rough: float = 0.0) -> float:
        if re_num <= 0.0:
            raise ValueError("Reynolds number must be > 0.")
        if re_num < 2300.0:
            return 64.0 / re_num
        inv_sqrt_f = -2.0 * math.log10(rel_rough / 3.7 + 5.74 / (re_num ** 0.9))
        for _ in range(30):
            inv_sqrt_f = -2.0 * math.log10(rel_rough / 3.7 + 2.51 * inv_sqrt_f / re_num)
        return 1.0 / (inv_sqrt_f * inv_sqrt_f)

    @staticmethod
    def verify_two_phase_dp(
        m_dot: float,
        quality_x: float,
        rho_l: float,
        rho_g: float,
        mu_l: float,
        mu_g: float,
        sigma: float,
        diameter_d: float,
        roughness_eps: float = 0.0,
        g_accel: float = 9.80665,
        fr_exp: float = 0.0454,
        claimed_msh_pa_m: Optional[float] = None,
        claimed_friedel_pa_m: Optional[float] = None,
        rel_tol: float = 0.02,
    ) -> TwoPhaseResult:
        errors: List[Dict[str, Any]] = []
        if not (0.0 <= quality_x <= 1.0):
            raise ValueError("Vapor quality x must be in [0, 1].")
        if m_dot <= 0.0 or diameter_d <= 0.0 or rho_l <= 0.0 or rho_g <= 0.0 or sigma <= 0.0:
            raise ValueError("Physical flow/fluid properties must be > 0.")

        area = math.pi * (diameter_d ** 2) / 4.0
        g_flux = m_dot / area
        rel_rough = roughness_eps / diameter_d
        f_lo = TwoPhaseAndASMEB311Verifier.darcy_colebrook(g_flux * diameter_d / mu_l, rel_rough)
        f_go = TwoPhaseAndASMEB311Verifier.darcy_colebrook(g_flux * diameter_d / mu_g, rel_rough)
        dp_lo = f_lo * (g_flux ** 2) / (2.0 * diameter_d * rho_l)
        dp_go = f_go * (g_flux ** 2) / (2.0 * diameter_d * rho_g)

        dp_msh = (dp_lo + 2.0 * (dp_go - dp_lo) * quality_x) * ((1.0 - quality_x) ** (1.0 / 3.0)) + dp_go * (quality_x ** 3)

        rho_h = 1.0 / (quality_x / rho_g + (1.0 - quality_x) / rho_l)
        if quality_x == 0.0:
            phi_lo_sq = 1.0
            dp_friedel = dp_lo
        elif quality_x == 1.0:
            phi_lo_sq = dp_go / max(dp_lo, 1e-12)
            dp_friedel = dp_go
        else:
            e_term = ((1.0 - quality_x) ** 2) + (quality_x ** 2) * (rho_l * f_go) / (rho_g * f_lo)
            f_term = (quality_x ** 0.78) * ((1.0 - quality_x) ** 0.224)
            h_term = ((rho_l / rho_g) ** 0.91) * ((mu_g / mu_l) ** 0.19) * ((1.0 - mu_g / mu_l) ** 0.7)
            fr_h = (g_flux ** 2) / (g_accel * diameter_d * (rho_h ** 2))
            we_l = (g_flux ** 2) * diameter_d / (sigma * rho_h)
            phi_lo_sq = e_term + (3.24 * f_term * h_term) / ((fr_h ** fr_exp) * (we_l ** 0.035))
            dp_friedel = dp_lo * phi_lo_sq

        if claimed_msh_pa_m is not None:
            if not math.isfinite(claimed_msh_pa_m) or abs(claimed_msh_pa_m - dp_msh) / max(dp_msh, 1e-12) > rel_tol:
                hint = ""
                if abs(claimed_msh_pa_m - dp_msh / 4.0) / max(dp_msh / 4.0, 1e-12) < 0.05:
                    hint = "TRAP: used Fanning friction factor instead of Darcy (4x underprediction)."
                else:
                    wrong_lin = (dp_lo + 2.0 * (dp_go - dp_lo) * quality_x) * (1.0 - quality_x) + dp_go * (quality_x ** 3)
                    if abs(claimed_msh_pa_m - wrong_lin) / max(wrong_lin, 1e-12) < 0.03:
                        hint = "TRAP: used (1-x) instead of (1-x)^(1/3) in MSH."
                errors.append({"code": "TWOPHASE_FLOW_FAIL", "field": "dp_msh", "message": f"MSH dp/dz mismatch: claimed={claimed_msh_pa_m:.2f} vs ref={dp_msh:.2f} Pa/m. {hint}".strip()})

        if claimed_friedel_pa_m is not None:
            if not math.isfinite(claimed_friedel_pa_m) or abs(claimed_friedel_pa_m - dp_friedel) / max(dp_friedel, 1e-12) > rel_tol:
                hint = ""
                if abs(claimed_friedel_pa_m - dp_friedel / 4.0) / max(dp_friedel / 4.0, 1e-12) < 0.05:
                    hint = "TRAP: used Fanning friction factor instead of Darcy (4x underprediction)."
                elif claimed_friedel_pa_m > dp_friedel * 1.35:
                    hint = "TRAP: likely used arithmetic mean density instead of homogeneous density rho_H."
                errors.append({"code": "TWOPHASE_FLOW_FAIL", "field": "dp_friedel", "message": f"Friedel dp/dz mismatch: claimed={claimed_friedel_pa_m:.2f} vs ref={dp_friedel:.2f} Pa/m. {hint}".strip()})

        return TwoPhaseResult(
            passed=(len(errors) == 0),
            mass_flux_g=g_flux,
            dp_lo_pa_m=dp_lo,
            dp_go_pa_m=dp_go,
            dp_msh_pa_m=dp_msh,
            dp_friedel_pa_m=dp_friedel,
            phi_lo_sq=phi_lo_sq,
            rho_h=rho_h,
            blocking_errors=errors,
        )

    @staticmethod
    def b311_y_coefficient(temp_f: float, material_group: str = "ferritic") -> float:
        grp = material_group.lower()
        if grp == "ferritic":
            pts = [(900.0, 0.4), (950.0, 0.5), (1000.0, 0.7)]
        elif grp == "austenitic":
            pts = [(1050.0, 0.4), (1100.0, 0.5), (1150.0, 0.7)]
        elif grp == "nickel":
            pts = [(1150.0, 0.4), (1200.0, 0.5), (1250.0, 0.7)]
        else:
            raise ValueError(f"Unknown ASME B31.1 material_group: {material_group}")
        if temp_f <= pts[0][0]:
            return pts[0][1]
        if temp_f >= pts[-1][0]:
            return pts[-1][1]
        for (t0, y0), (t1, y1) in zip(pts, pts[1:]):
            if t0 <= temp_f <= t1:
                return y0 + (y1 - y0) * (temp_f - t0) / (t1 - t0)
        return pts[-1][1]

    @staticmethod
    def verify_asme_b311_pipe(
        p_psig: float,
        d_o_in: float,
        t_nom_in: float,
        temp_f: float,
        s_c_psi: float,
        s_h_psi: float,
        e_joint: float = 1.0,
        a_allowance_in: float = 0.0,
        material_group: str = "ferritic",
        mill_tolerance: float = 0.125,
        s_b_psi: float = 0.0,
        s_t_psi: float = 0.0,
        s_l_psi: float = 0.0,
        f_cycle: float = 1.0,
        claimed_tm_in: Optional[float] = None,
        claimed_wall_ok: Optional[bool] = None,
        claimed_se_psi: Optional[float] = None,
        rel_tol: float = 0.02,
    ) -> ASMEB311Result:
        errors: List[Dict[str, Any]] = []
        y = TwoPhaseAndASMEB311Verifier.b311_y_coefficient(temp_f, material_group)
        t_m = (p_psig * d_o_in) / (2.0 * (s_h_psi * e_joint + p_psig * y)) + a_allowance_in
        t_mill = t_nom_in * (1.0 - mill_tolerance)
        wall_ok = t_mill >= t_m

        s_e = math.sqrt(s_b_psi ** 2 + 4.0 * (s_t_psi ** 2))
        s_a_std = f_cycle * (1.25 * s_c_psi + 0.25 * s_h_psi)
        s_a_lib = f_cycle * (1.25 * (s_c_psi + s_h_psi) - s_l_psi) if s_l_psi < s_h_psi else s_a_std
        exp_ok = s_e <= s_a_lib

        if claimed_tm_in is not None and abs(claimed_tm_in - t_m) / max(t_m, 1e-12) > rel_tol:
            errors.append({"code": "ASME_B311_PIPING_FAIL", "field": "t_m", "message": f"t_m mismatch: claimed={claimed_tm_in:.5f} vs ASME B31.1={t_m:.5f} in (y={y})."})
        if claimed_wall_ok is not None and bool(claimed_wall_ok) != wall_ok:
            trap = "TRAP: omitted 12.5% seamless pipe mill undertolerance (0.875*t_nom < t_m)." if (claimed_wall_ok and not wall_ok and t_nom_in >= t_m) else ""
            errors.append({"code": "ASME_B311_PIPING_FAIL", "field": "wall_ok", "message": f"Wall check mismatch: claimed={claimed_wall_ok} vs actual={wall_ok}. {trap}".strip()})
        if claimed_se_psi is not None and abs(claimed_se_psi - s_e) / max(s_e, 1e-12) > rel_tol:
            errors.append({"code": "ASME_B311_PIPING_FAIL", "field": "S_E", "message": f"Thermal expansion stress S_E mismatch: claimed={claimed_se_psi:.1f} vs ref={s_e:.1f} psi."})
        if not wall_ok and claimed_wall_ok is None:
            errors.append({"code": "ASME_B311_PIPING_FAIL", "field": "wall_ok", "message": f"Pipe wall undersized after mill tolerance: t_mill={t_mill:.4f} < t_m={t_m:.4f} in."})
        if not exp_ok:
            errors.append({"code": "ASME_B311_PIPING_FAIL", "field": "exp_ok", "message": f"Thermal expansion stress S_E={s_e:.1f} > S_A={s_a_lib:.1f} psi."})

        return ASMEB311Result(
            passed=(len(errors) == 0),
            y_coeff=y,
            t_m_in=t_m,
            t_mill_in=t_mill,
            wall_ok=wall_ok,
            s_e_psi=s_e,
            s_a_std_psi=s_a_std,
            s_a_lib_psi=s_a_lib,
            exp_ok=exp_ok,
            blocking_errors=errors,
        )


# =============================================================================
# 2. Zero-Dependency Pure-Stdlib OOXML (.xlsx) Formula Auditor
# =============================================================================

_SS_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"

_EXCEL_ERRORS = frozenset({
    "#NULL!", "#DIV/0!", "#VALUE!", "#REF!", "#NAME?", "#NUM!", "#N/A",
    "#SPILL!", "#CALC!", "#FIELD!", "#UNKNOWN!", "#BLOCKED!",
})
_SHEET_PREFIX = r"(?:'((?:[^']|'')+)'|([A-Za-z0-9_.\u00C0-\u024F]+))!"
_CELL_ATOM = r"(\$?)([A-Z]{1,3})(\$?)([1-9][0-9]*)"
_REF_RE = re.compile(rf"(?:{_SHEET_PREFIX})?{_CELL_ATOM}(?::{_CELL_ATOM})?")
_STR_LITERAL_RE = re.compile(r'"(?:""|[^"])*"')


def _col_to_int(col: str) -> int:
    n = 0
    for ch in col:
        n = n * 26 + (ord(ch) - ord("A") + 1)
    return n


def _int_to_col(n: int) -> str:
    chars: List[str] = []
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(ord("A") + rem))
    return "".join(reversed(chars))


def _split_a1(ref: str) -> Tuple[int, int]:
    m = re.fullmatch(r"([A-Z]{1,3})([1-9][0-9]*)", ref)
    if not m:
        raise ValueError(f"Invalid A1 ref: {ref}")
    return int(m.group(2)), _col_to_int(m.group(1))


def _translate_shared_formula(formula: str, base_ref: str, target_ref: str) -> str:
    base_r, base_c = _split_a1(base_ref)
    tgt_r, tgt_c = _split_a1(target_ref)
    dr, dc = tgt_r - base_r, tgt_c - base_c
    if dr == 0 and dc == 0:
        return formula

    # Preserve string literals verbatim
    parts: List[str] = []
    pos = 0
    for sm in _STR_LITERAL_RE.finditer(formula):
        parts.append(_shift_refs_in_chunk(formula[pos:sm.start()], dr, dc))
        parts.append(sm.group(0))
        pos = sm.end()
    parts.append(_shift_refs_in_chunk(formula[pos:], dr, dc))
    return "".join(parts)


def _shift_refs_in_chunk(chunk: str, dr: int, dc: int) -> str:
    def _repl(m: re.Match) -> str:
        prefix = ""
        if m.group(1) is not None:
            prefix = f"'{m.group(1)}'!"
        elif m.group(2) is not None:
            prefix = f"{m.group(2)}!"
        c1_abs, c1, r1_abs, r1 = m.group(3), m.group(4), m.group(5), m.group(6)
        nc1 = c1 if c1_abs else _int_to_col(max(1, _col_to_int(c1) + dc))
        nr1 = r1 if r1_abs else str(max(1, int(r1) + dr))
        res = f"{prefix}{c1_abs}{nc1}{r1_abs}{nr1}"
        if m.group(8) is not None:
            c2_abs, c2, r2_abs, r2 = m.group(7), m.group(8), m.group(9), m.group(10)
            nc2 = c2 if c2_abs else _int_to_col(max(1, _col_to_int(c2) + dc))
            nr2 = r2 if r2_abs else str(max(1, int(r2) + dr))
            res += f":{c2_abs}{nc2}{r2_abs}{nr2}"
        return res

    return _REF_RE.sub(_repl, chunk)


@dataclass
class XLSXAuditReport:
    passed: bool
    error_tokens: List[Dict[str, str]] = field(default_factory=list)
    circular_references: List[str] = field(default_factory=list)
    hardcoded_overrides: List[Dict[str, Any]] = field(default_factory=list)
    missing_cached_values: List[Dict[str, str]] = field(default_factory=list)
    blocking_errors: List[Dict[str, Any]] = field(default_factory=list)


class StdlibXLSXFormulaAuditor:
    """Zero-dependency pure-stdlib OOXML .xlsx formula & integrity auditor."""

    def __init__(self, override_formula_ratio: float = 0.70, max_range_expand: int = 500) -> None:
        self.override_formula_ratio = override_formula_ratio
        self.max_range_expand = max_range_expand

    def audit_bytes(self, xlsx_bytes: bytes) -> XLSXAuditReport:
        with zipfile.ZipFile(io.BytesIO(xlsx_bytes), "r") as zf:
            return self._audit_zip(zf)

    def audit_file(self, path: str) -> XLSXAuditReport:
        with zipfile.ZipFile(path, "r") as zf:
            return self._audit_zip(zf)

    def _audit_zip(self, zf: zipfile.ZipFile) -> XLSXAuditReport:
        names = set(zf.namelist())
        if "xl/workbook.xml" not in names:
            return XLSXAuditReport(False, blocking_errors=[{"code": "XLSX_FORMULA_AUDIT_FAIL", "message": "Invalid .xlsx archive: missing xl/workbook.xml."}])

        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        rels_map: Dict[str, str] = {}
        if "xl/_rels/workbook.xml.rels" in names:
            rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            for rel in rels_root.findall(f"{{{_PKG_REL_NS}}}Relationship"):
                rid = rel.attrib.get("Id", "")
                tgt = rel.attrib.get("Target", "")
                if rid and tgt:
                    norm = tgt.lstrip("/") if tgt.startswith("/") else posixpath.normpath(posixpath.join("xl", tgt))
                    rels_map[rid] = norm

        sheets: List[Tuple[str, str]] = []
        for idx, sh in enumerate(wb_root.findall(f".//{{{_SS_NS}}}sheet"), start=1):
            sname = sh.attrib.get("name", f"Sheet{idx}")
            rid = sh.attrib.get(f"{{{_REL_NS}}}id", "")
            spath = rels_map.get(rid, f"xl/worksheets/sheet{idx}.xml")
            if spath in names:
                sheets.append((sname, spath))

        error_tokens: List[Dict[str, str]] = []
        missing_cached: List[Dict[str, str]] = []
        hardcoded_overrides: List[Dict[str, Any]] = []
        deps: Dict[str, List[str]] = defaultdict(list)

        for sname, spath in sheets:
            root = ET.fromstring(zf.read(spath))
            shared_masters: Dict[str, Tuple[str, str]] = {}
            col_cells: Dict[int, List[Tuple[int, str, bool, str]]] = defaultdict(list)

            for c_el in root.findall(f".//{{{_SS_NS}}}c"):
                ref = c_el.attrib.get("r", "")
                if not ref:
                    continue
                ctype = c_el.attrib.get("t", "n")
                f_el = c_el.find(f"{{{_SS_NS}}}f")
                v_el = c_el.find(f"{{{_SS_NS}}}v")
                v_txt = (v_el.text or "").strip() if v_el is not None else ""

                formula_txt = ""
                has_formula = f_el is not None
                if has_formula:
                    ftype = f_el.attrib.get("t", "normal")
                    si = f_el.attrib.get("si", "")
                    raw_f = (f_el.text or "").strip()
                    if ftype == "shared" and si:
                        if raw_f:
                            shared_masters[si] = (ref, raw_f)
                            formula_txt = raw_f
                        elif si in shared_masters:
                            m_ref, m_txt = shared_masters[si]
                            formula_txt = _translate_shared_formula(m_txt, m_ref, ref)
                    else:
                        formula_txt = raw_f

                full_id = f"{sname}!{ref}"
                if ctype == "e" or v_txt in _EXCEL_ERRORS:
                    error_tokens.append({"cell": full_id, "type": ctype, "value": v_txt, "formula": formula_txt})

                if has_formula and not v_txt:
                    missing_cached.append({"cell": full_id, "formula": formula_txt})

                if has_formula and formula_txt:
                    cleaned = _STR_LITERAL_RE.sub('""', formula_txt)
                    for m in _REF_RE.finditer(cleaned):
                        tgt_sheet = (m.group(1).replace("''", "'") if m.group(1) else m.group(2)) or sname
                        c1, r1 = _col_to_int(m.group(4)), int(m.group(6))
                        if m.group(8) is not None:
                            c2, r2 = _col_to_int(m.group(8)), int(m.group(10))
                            r_lo, r_hi = min(r1, r2), max(r1, r2)
                            c_lo, c_hi = min(c1, c2), max(c1, c2)
                            if (r_hi - r_lo + 1) * (c_hi - c_lo + 1) <= self.max_range_expand:
                                for rr in range(r_lo, r_hi + 1):
                                    for cc in range(c_lo, c_hi + 1):
                                        deps[full_id].append(f"{tgt_sheet}!{_int_to_col(cc)}{rr}")
                        else:
                            deps[full_id].append(f"{tgt_sheet}!{m.group(4)}{r1}")

                if has_formula or (ctype == "n" and v_txt != ""):
                    r_idx, c_idx = _split_a1(ref)
                    col_cells[c_idx].append((r_idx, full_id, has_formula, v_txt))

            # Column-wise contiguous-run silent hardcoded override scan
            for c_idx, entries in col_cells.items():
                entries.sort(key=lambda t: t[0])
                run: List[Tuple[int, str, bool, str]] = []
                for item in entries:
                    if not run or item[0] == run[-1][0] + 1:
                        run.append(item)
                    else:
                        self._check_override_run(sname, c_idx, run, hardcoded_overrides)
                        run = [item]
                self._check_override_run(sname, c_idx, run, hardcoded_overrides)

        # 3-color DFS cycle detection
        color: Dict[str, int] = {}
        stack: List[str] = []
        cycles_seen: Set[Tuple[str, ...]] = set()
        circular_refs: List[str] = []

        def _dfs(node: str) -> None:
            color[node] = 1
            stack.append(node)
            for nxt in deps.get(node, ()):
                c = color.get(nxt, 0)
                if c == 1:
                    cyc = stack[stack.index(nxt):]
                    min_i = min(range(len(cyc)), key=lambda i: cyc[i])
                    canon = tuple(cyc[min_i:] + cyc[:min_i])
                    if canon not in cycles_seen:
                        cycles_seen.add(canon)
                        circular_refs.append(" -> ".join(list(canon) + [canon[0]]))
                elif c == 0 and nxt in deps:
                    _dfs(nxt)
            stack.pop()
            color[node] = 2

        for node in sorted(deps.keys()):
            if color.get(node, 0) == 0:
                _dfs(node)

        blocking: List[Dict[str, Any]] = []
        if error_tokens:
            blocking.append({"code": "XLSX_FORMULA_AUDIT_FAIL", "message": f"Excel error tokens found: {[e['cell'] + '=' + e['value'] for e in error_tokens[:4]]}"})
        if circular_refs:
            blocking.append({"code": "XLSX_FORMULA_AUDIT_FAIL", "message": f"Circular formula references: {circular_refs[:3]}"})
        if hardcoded_overrides:
            blocking.append({"code": "XLSX_FORMULA_AUDIT_FAIL", "message": f"Silent hardcoded overrides in formula columns: {[h['cell'] for h in hardcoded_overrides[:4]]}"})
        if missing_cached:
            blocking.append({"code": "XLSX_FORMULA_AUDIT_FAIL", "message": f"Formula cells missing cached <v>: {[m['cell'] for m in missing_cached[:4]]}"})

        return XLSXAuditReport(
            passed=(len(blocking) == 0),
            error_tokens=error_tokens,
            circular_references=circular_refs,
            hardcoded_overrides=hardcoded_overrides,
            missing_cached_values=missing_cached,
            blocking_errors=blocking,
        )

    def _check_override_run(
        self,
        sname: str,
        c_idx: int,
        run: List[Tuple[int, str, bool, str]],
        out: List[Dict[str, Any]],
    ) -> None:
        if len(run) < 3:
            return
        f_count = sum(1 for _, _, is_f, _ in run if is_f)
        ratio = f_count / len(run)
        if self.override_formula_ratio <= ratio < 1.0:
            for _, cid, is_f, val in run:
                if not is_f:
                    out.append({
                        "axis": f"{sname}:col={_int_to_col(c_idx)}",
                        "cell": cid,
                        "value": val,
                        "block_size": len(run),
                        "formula_ratio": round(ratio, 3),
                    })


# =============================================================================
# 3. Container Preflight & Traceback Compression Auditor (Tri-State Contract)
# =============================================================================

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_NORM_NUM_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_MISSING_MOD_RE = re.compile(r"(?:ModuleNotFoundError|ImportError):\s*No module named ['\"]([^'\"]+)['\"]")
_CMD_NOT_FOUND_RE = re.compile(r"(?:^|\n)(?:bash:|sh:|/bin/sh:)?\s*([^\s:]+):\s*(?:command )?not found")
_TRACEBACK_START_RE = re.compile(r"^Traceback \(most recent call last\):")
_ERROR_LINE_RE = re.compile(
    r"(Error|Exception|FAILED|AssertionError|Killed|Out of memory|OOM|"
    r"Permission denied|EPERM|EACCES|command not found|not found|NaN|inf\b)",
    re.IGNORECASE,
)


@dataclass
class PreflightTracebackResult:
    taxonomy: str
    recommended_exit_contract: int  # 0=clean, 1=code/assertion fail, 3=fail-closed env stop
    compressed_log: str
    raw_lines: int
    kept_lines: int
    remediation_hint: str
    extracted_entity: Optional[str] = None


class ContainerPreflightAndTracebackAuditor:
    """Zero-dependency preflight prober, stdout/traceback compressor, and
    Tri-State Exit Contract failure classifier for APEX-HERMES v10/v12."""

    def __init__(self, head_lines: int = 12, tail_lines: int = 16, max_total_lines: int = 64) -> None:
        self.head_lines = head_lines
        self.tail_lines = tail_lines
        self.max_total_lines = max_total_lines

    def probe_environment(
        self,
        required_binaries: Sequence[str] = ("python3", "bash"),
        required_modules: Sequence[str] = (),
        writable_dirs: Sequence[str] = (".", "/tmp"),
    ) -> Dict[str, Any]:
        binaries = {b: shutil.which(b) for b in required_binaries}
        missing_bins = [b for b, p in binaries.items() if p is None]

        modules: Dict[str, bool] = {}
        for mod in required_modules:
            try:
                modules[mod] = importlib.util.find_spec(mod) is not None
            except (ImportError, ValueError, ModuleNotFoundError):
                modules[mod] = False
        missing_mods = [m for m, ok in modules.items() if not ok]

        dir_status: Dict[str, bool] = {}
        for d in writable_dirs:
            ok = False
            if os.path.isdir(d) and os.access(d, os.W_OK):
                try:
                    fd, tmp = tempfile.mkstemp(prefix=".probe_", dir=d)
                    os.close(fd)
                    os.unlink(tmp)
                    ok = True
                except OSError:
                    ok = False
            dir_status[d] = ok
        unwritable_dirs = [d for d, ok in dir_status.items() if not ok]

        return {
            "python_executable": sys.executable,
            "python_version": sys.version.split()[0],
            "binaries": binaries,
            "missing_binaries": missing_bins,
            "modules": modules,
            "missing_modules": missing_mods,
            "writable_dirs": dir_status,
            "unwritable_dirs": unwritable_dirs,
            "ready": not (missing_bins or missing_mods or unwritable_dirs),
        }

    def compress_output(self, text: str) -> Tuple[str, int, int]:
        if not text:
            return "", 0, 0
        cleaned = [
            (raw.rsplit("\r", 1)[-1] if "\r" in raw else raw).rstrip()
            for raw in _ANSI_RE.sub("", text).replace("\r\n", "\n").split("\n")
        ]
        raw_n = len(cleaned)

        deduped: List[str] = []
        prev_norm: Optional[str] = None
        prev_line = ""
        count = 0
        for line in cleaned:
            norm = _NORM_NUM_RE.sub("<N>", line) if line else ""
            is_prog = any(tok in line for tok in ("%", "it/s", "s/it", "ETA", "step "))
            if line == prev_line or (is_prog and norm == prev_norm):
                count += 1
            else:
                if count == 1:
                    deduped.append(prev_line)
                elif count > 1:
                    deduped.append(f"{prev_line} [x{count}]")
                prev_line, prev_norm, count = line, norm, 1
        if count == 1:
            deduped.append(prev_line)
        elif count > 1:
            deduped.append(f"{prev_line} [x{count}]")

        n = len(deduped)
        if n <= self.max_total_lines:
            return "\n".join(deduped), raw_n, n

        keep: Set[int] = set(range(min(self.head_lines, n)))
        keep.update(range(max(0, n - self.tail_lines), n))
        i = 0
        while i < n:
            if _TRACEBACK_START_RE.match(deduped[i]):
                start = i
                i += 1
                while i < n and (deduped[i].startswith((" ", "\t", "File ", "During handling")) or deduped[i] == ""):
                    i += 1
                if i < n:
                    i += 1
                keep.update(range(start, min(i, n)))
                continue
            if _ERROR_LINE_RE.search(deduped[i]):
                keep.update(range(max(0, i - 1), min(n, i + 2)))
            i += 1

        sorted_idx = sorted(keep)
        if len(sorted_idx) > self.max_total_lines:
            head_s = sorted_idx[: self.head_lines]
            tail_s = sorted_idx[-self.tail_lines :]
            mid_b = max(0, self.max_total_lines - len(head_s) - len(tail_s))
            mid_s = sorted_idx[self.head_lines : len(sorted_idx) - self.tail_lines]
            sorted_idx = sorted(set(head_s + mid_s[-mid_b:] + tail_s))

        out: List[str] = []
        last = -1
        for idx in sorted_idx:
            if last != -1 and idx > last + 1:
                out.append(f"... [omitted {idx - last - 1} lines] ...")
            out.append(deduped[idx])
            last = idx
        return "\n".join(out), raw_n, len(sorted_idx)

    def classify(
        self,
        exit_code: int,
        stdout: str = "",
        stderr: str = "",
        timed_out: bool = False,
    ) -> PreflightTracebackResult:
        combined = f"{stderr}\n{stdout}" if stderr else stdout
        compressed, raw_n, kept_n = self.compress_output(combined)

        if exit_code == 0 and not timed_out:
            return PreflightTracebackResult("CLEAN_SUCCESS", 0, compressed, raw_n, kept_n, "None; execution succeeded.")

        if timed_out or exit_code in (-1, 124, 137) or re.search(r"\b(TimeoutExpired|MemoryError|Killed|Out of memory|OOM)\b", combined, re.IGNORECASE):
            return PreflightTracebackResult("TIMEOUT_OR_OOM", 1, compressed, raw_n, kept_n, "Reduce batch/grid size or enforce explicit timeout; do not retry unchanged.")

        if exit_code == 127 or _CMD_NOT_FOUND_RE.search(stderr or stdout):
            m = _CMD_NOT_FOUND_RE.search(stderr or stdout)
            missing_bin = m.group(1) if m else None
            return PreflightTracebackResult("ENV_MISSING_BINARY_127", 3, compressed, raw_n, kept_n, f"Binary '{missing_bin or 'unknown'}' missing on PATH (exit=127); use sys.executable -m or stdlib fallback.", missing_bin)

        mod_m = _MISSING_MOD_RE.search(combined)
        if mod_m:
            mod_name = mod_m.group(1).split(".")[0]
            return PreflightTracebackResult("ENV_MISSING_MODULE", 3, compressed, raw_n, kept_n, f"Missing module '{mod_name}' under {sys.executable}; switch to stdlib fallback.", mod_name)

        if re.search(r"\b(SyntaxError|IndentationError|TabError)\b", combined):
            return PreflightTracebackResult("SYNTAX_OR_INDENT_ERROR", 1, compressed, raw_n, kept_n, "Fix syntax/indentation at reported file:line and verify with py_compile.")

        if re.search(r"\b(AssertionError|ZeroDivisionError|FloatingPointError|OverflowError|ValueError|FAILED|assert |NaN|tolerance|mismatch)\b", combined):
            return PreflightTracebackResult("NUMERICAL_OR_ASSERTION_FAIL", 1, compressed, raw_n, kept_n, "Inspect failing assertion/tolerance in preserved traceback frame.")

        return PreflightTracebackResult("OTHER_ERROR", 1, compressed, raw_n, kept_n, "Inspect preserved exception frame and tail lines.")


# =============================================================================
# 4. Self-Tests (Verified Against Fluids Benchmarks, ASME B31.1, OOXML, Logs)
# =============================================================================

def _build_seeded_xlsx_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "xl/workbook.xml",
            f'<?xml version="1.0"?><workbook xmlns="{_SS_NS}" xmlns:r="{_REL_NS}">'
            '<sheets><sheet name="Model" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            f'<?xml version="1.0"?><Relationships xmlns="{_PKG_REL_NS}">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            "</Relationships>",
        )
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            f'<?xml version="1.0"?><worksheet xmlns="{_SS_NS}"><sheetData>'
            '<row r="2">'
            '<c r="A2" t="n"><v>10</v></c>'
            '<c r="B2" t="n"><f>C2+1</f><v>1</v></c>'
            '<c r="C2" t="n"><f>B2+1</f><v>2</v></c>'
            '<c r="D2" t="n"><f t="shared" ref="D2:D5" si="0">A2*2</f><v>20</v></c>'
            '<c r="E2" t="e"><f>A2/0</f><v>#DIV/0!</v></c>'
            '<c r="F2" t="n"><f>SUM(A2:A5)</f></c>'
            "</row>"
            '<row r="3"><c r="A3" t="n"><v>20</v></c><c r="D3" t="n"><f t="shared" si="0"/><v>40</v></c></row>'
            '<row r="4"><c r="A4" t="n"><v>30</v></c><c r="D4" t="n"><v>999</v></c></row>'
            '<row r="5"><c r="A5" t="n"><v>40</v></c><c r="D5" t="n"><f t="shared" si="0"/><v>80</v></c></row>'
            "</sheetData></worksheet>",
        )
    return buf.getvalue()


def _run_selftests() -> None:
    # 1. Two-phase MSH & Friedel (CalebBell/fluids reference case)
    tp = TwoPhaseAndASMEB311Verifier.verify_two_phase_dp(
        m_dot=0.6, quality_x=0.1, rho_l=915.0, rho_g=2.67,
        mu_l=180e-6, mu_g=14e-6, sigma=0.0487, diameter_d=0.05,
        claimed_msh_pa_m=793.45, claimed_friedel_pa_m=738.65,
    )
    assert tp.passed and abs(tp.dp_msh_pa_m - 793.4465) < 0.05 and abs(tp.dp_friedel_pa_m - 738.6501) < 0.05

    # Sabotage: Fanning 4x trap + arithmetic density trap
    tp_sab = TwoPhaseAndASMEB311Verifier.verify_two_phase_dp(
        m_dot=0.6, quality_x=0.1, rho_l=915.0, rho_g=2.67,
        mu_l=180e-6, mu_g=14e-6, sigma=0.0487, diameter_d=0.05,
        claimed_msh_pa_m=198.36, claimed_friedel_pa_m=1110.57,
    )
    assert not tp_sab.passed and len(tp_sab.blocking_errors) == 2

    # ASME B31.1 NPS 10 Sch 80 at 950F (y=0.5)
    b311 = TwoPhaseAndASMEB311Verifier.verify_asme_b311_pipe(
        p_psig=750.0, d_o_in=10.750, t_nom_in=0.594, temp_f=950.0,
        s_c_psi=15000.0, s_h_psi=9300.0, e_joint=1.0, a_allowance_in=0.0625,
        material_group="ferritic", s_b_psi=18500.0, s_t_psi=3200.0, s_l_psi=6200.0,
        claimed_tm_in=0.47917, claimed_wall_ok=True, claimed_se_psi=19575.75,
    )
    assert b311.passed and abs(b311.y_coeff - 0.5) < 1e-9 and b311.wall_ok and b311.exp_ok

    # 2. Zero-dependency OOXML .xlsx auditor
    xlsx_rep = StdlibXLSXFormulaAuditor().audit_bytes(_build_seeded_xlsx_bytes())
    assert not xlsx_rep.passed
    assert any(e["cell"] == "Model!E2" and e["value"] == "#DIV/0!" for e in xlsx_rep.error_tokens)
    assert any("Model!B2" in c and "Model!C2" in c for c in xlsx_rep.circular_references)
    assert any(h["cell"] == "Model!D4" for h in xlsx_rep.hardcoded_overrides)
    assert any(m["cell"] == "Model!F2" for m in xlsx_rep.missing_cached_values)

    # 3. ContainerPreflightAndTracebackAuditor
    aud = ContainerPreflightAndTracebackAuditor()
    probe = aud.probe_environment(required_binaries=("python3",), required_modules=("math", "json"))
    assert probe["ready"] is True
    r127 = aud.classify(127, stderr="bash: /opt/venv/bin/python: command not found")
    rmod = aud.classify(1, stderr="Traceback (most recent call last):\n  File 'a.py', line 1\nModuleNotFoundError: No module named 'openpyxl'")
    assert r127.taxonomy == "ENV_MISSING_BINARY_127" and r127.recommended_exit_contract == 3
    assert rmod.taxonomy == "ENV_MISSING_MODULE" and rmod.extracted_entity == "openpyxl" and rmod.recommended_exit_contract == 3

    # Mid-log traceback preservation under heavy progress spam
    spam = "\n".join([f"step {i} 50% 10it/s" for i in range(200)])
    mid_err = "Traceback (most recent call last):\n  File 'sim.py', line 42\nAssertionError: residual > 1e-6"
    big_log = f"{spam}\n{mid_err}\n{spam}"
    r_num = aud.classify(1, stdout=big_log)
    assert r_num.taxonomy == "NUMERICAL_OR_ASSERTION_FAIL" and "AssertionError: residual > 1e-6" in r_num.compressed_log and r_num.kept_lines < 64

    print(
        f"WAVE 48 (v10.34) SELFTESTS PASSED "
        f"(MSH={tp.dp_msh_pa_m:.2f}Pa/m Friedel={tp.dp_friedel_pa_m:.2f}Pa/m B31.1_y={b311.y_coeff}, "
        f"XLSX_defects=4/4, Preflight={probe['ready']} mid_tb_kept={r_num.kept_lines}/{r_num.raw_lines})"
    )


if __name__ == "__main__":
    _run_selftests()
