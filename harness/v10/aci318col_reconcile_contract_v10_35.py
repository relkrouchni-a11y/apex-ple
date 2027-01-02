#!/usr/bin/env python3
"""
APEX-HERMES v10.35 — Wave 49 Deterministic Verification Module
Zero external dependencies (Python 3 stdlib only).

Three high-leverage Stage 2 physical-engineering & harness verifiers:
1. ACI318ColumnBiaxialVerifier:
   - ACI 318-19 / 318-25 RC column axial capacity (Table 22.4.2.1: P0, Pn,max, phi*Pn,max),
     non-sway/sway slenderness (§6.2.5.1 with exact ACI 318-19/25 sign convention:
     M1/M2 < 0 single curvature, M1/M2 > 0 double curvature),
     effective flexural stiffness (EI)_eff (§6.6.4.4.4 Opt. a & b), Euler critical load Pc,
     Cm, moment magnification delta_ns with mandatory 0.75 stiffness reduction factor and
     hard instability guard (Pu >= 0.75*Pc -> UNSTABLE, never clamped to 1.0),
     §6.2.5.3 delta_ns <= 1.4 limit, minimum moment M2,min, and Bresler biaxial bending
     (Reciprocal Load & Load Contour methods).
2. CrossDeliverableReconciler:
   - Pure-stdlib cross-artifact auditor across ASCII DXF (TEXT, MTEXT with 3-chunks before 1
     & formatting-code stripping, INSERT+ATTRIB/SEQEND), OOXML .xlsx (zipfile + ElementTree),
     and Markdown/plain-text engineering reports.
   - Exact NIST SP 811 SI unit normalization (BTU/h, RT, hp -> kW; ksi, psi -> MPa; ft, in -> m;
     kip, lbf -> kN; etc.) to detect ORPHAN_TAG, UNIT_MISMATCH_SAME_RAW, VALUE_DRIFT, and
     SUMMARY_TOTAL_MISMATCH.
3. SpecificationContractGate + MonotonicRepairTracker:
   - Pre-generation declarative engineering contract evaluator (required_keys, bound, equals,
     ratio_bound, sum_conservation via math.fsum, monotonic) enforcing strict math.isfinite()
     and non-bool numeric checks (blocking IEEE-754 NaN/Inf/bool bypasses and symbolic-solver
     silent errors), plus CIT-CAD / Mnemosyne-ATP monotonic constraint-locking repair tracker.
"""

from __future__ import annotations

import io
import math
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


# ============================================================================
# 1. ACI 318-19 / 318-25 RC Column Slenderness & Biaxial Bending Verifier
# ============================================================================

@dataclass
class ColumnSlendernessResult:
    p0_kip: float
    pn_max_kip: float
    phi_pn_max_kip: float
    r_in: float
    slenderness_ratio: float
    slenderness_limit: float
    is_slender: bool
    m1_over_m2: float
    ec_ksi: float
    ig_in4: float
    ei_eff_kip_in2: float
    pc_kip: float
    cm: float
    m2_min_kip_ft: float
    delta_ns: float
    mc_kip_ft: float
    is_unstable: bool
    exceeds_1_4_limit: bool
    warnings: List[str] = field(default_factory=list)


class ACI318ColumnBiaxialVerifier:
    """
    Deterministic ACI 318-19 / 318-25 reinforced concrete column verifier:
    - Table 22.4.2.1 axial limits (tied & spiral)
    - §6.2.5.1 slenderness check (exact sign convention: M1/M2 < 0 single curvature)
    - §6.6.4.4.4 / §6.6.4.5 non-sway moment magnification (Opt. a & Opt. b)
    - Bresler Reciprocal Load & Bresler Load Contour biaxial interaction checks
    """

    @staticmethod
    def axial_capacity(
        ag_in2: float,
        ast_in2: float,
        fc_psi: float,
        fy_ksi: float,
        transverse: str = "tied",
    ) -> Dict[str, float]:
        if ag_in2 <= 0 or ast_in2 < 0 or ast_in2 >= ag_in2:
            raise ValueError("Invalid Ag or Ast (must satisfy 0 <= Ast < Ag).")
        if fc_psi <= 0 or fy_ksi <= 0:
            raise ValueError("fc_psi and fy_ksi must be positive.")
        fc_ksi = fc_psi / 1000.0
        # ACI 318 Table 22.4.2.1: P0 = 0.85 f'c (Ag - Ast) + fy Ast
        p0 = 0.85 * fc_ksi * (ag_in2 - ast_in2) + fy_ksi * ast_in2
        t = transverse.lower().strip()
        if t == "tied":
            alpha_max, phi = 0.80, 0.65
        elif t == "spiral":
            alpha_max, phi = 0.85, 0.75
        else:
            raise ValueError(f"Unsupported transverse reinforcement type: {transverse!r}")
        pn_max = alpha_max * p0
        phi_pn_max = phi * pn_max
        return {
            "P0_kip": p0,
            "Pn_max_kip": pn_max,
            "phi": phi,
            "phi_Pn_max_kip": phi_pn_max,
            "rho_g": ast_in2 / ag_in2,
        }

    @staticmethod
    def analyze_nonsway_column(
        *,
        b_in: float,
        h_in: float,
        ast_in2: float,
        fc_psi: float,
        fy_ksi: float,
        lu_in: float,
        k: float,
        beta_dns: float,
        pu_kip: float,
        m1_kip_ft: float,
        m2_kip_ft: float,
        curvature: str = "single",
        transverse: str = "tied",
        ei_option: str = "a",
        ise_in4: Optional[float] = None,
        es_ksi: float = 29000.0,
        has_transverse_loads: bool = False,
        circular_diameter_in: Optional[float] = None,
    ) -> ColumnSlendernessResult:
        """
        Evaluate ACI 318-19 / 318-25 non-sway column slenderness & moment magnification.
        curvature: 'single' -> M1/M2 <= 0; 'double' -> M1/M2 >= 0 (ACI 318-19/25 sign convention).
        """
        warnings: List[str] = []
        if circular_diameter_in is not None:
            d = float(circular_diameter_in)
            ag = math.pi * d * d / 4.0
            ig = math.pi * (d ** 4) / 64.0
            r = 0.25 * d
            h_eff = d
        else:
            ag = b_in * h_in
            ig = b_in * (h_in ** 3) / 12.0
            r = 0.30 * h_in
            h_eff = h_in

        ax = ACI318ColumnBiaxialVerifier.axial_capacity(ag, ast_in2, fc_psi, fy_ksi, transverse)
        if not (0.01 <= ax["rho_g"] <= 0.08):
            warnings.append(f"Reinforcement ratio rho_g={ax['rho_g']:.4f} outside ACI 318 §10.6.1.1 [0.01, 0.08].")

        m1_abs = abs(m1_kip_ft)
        m2_abs = abs(m2_kip_ft)
        if m1_abs > m2_abs:
            m1_abs, m2_abs = m2_abs, m1_abs
            warnings.append("Swapped |M1| and |M2| to enforce |M1| <= |M2|.")

        curv = curvature.lower().strip()
        if curv not in ("single", "double"):
            raise ValueError("curvature must be 'single' or 'double'.")
        if m2_abs == 0.0:
            ratio = -0.5  # conservative default when moments vanish
        else:
            raw_ratio = m1_abs / m2_abs
            ratio = -raw_ratio if curv == "single" else raw_ratio

        # §6.2.5.1 non-sway slenderness limit
        klu_over_r = (k * lu_in) / r
        slenderness_limit = min(34.0 + 12.0 * ratio, 40.0)
        is_slender = klu_over_r > slenderness_limit

        # §19.2.2.1.b normalweight Ec = 57000*sqrt(f'c [psi]) psi = 57*sqrt(f'c [psi]) ksi
        ec_ksi = 57.0 * math.sqrt(fc_psi)
        opt = ei_option.lower().strip()
        if opt == "a":
            ei_eff = (0.4 * ec_ksi * ig) / (1.0 + beta_dns)
        elif opt == "b":
            if ise_in4 is None:
                raise ValueError("ise_in4 is required for EI Option (b).")
            ei_eff = (0.2 * ec_ksi * ig + es_ksi * ise_in4) / (1.0 + beta_dns)
        else:
            raise ValueError(f"Unsupported ei_option: {ei_option!r} (expected 'a' or 'b').")

        pc_kip = (math.pi ** 2) * ei_eff / ((k * lu_in) ** 2)

        # §6.6.4.5.4 minimum moment M2,min = Pu * (0.6 + 0.03*h) [kip-in] -> /12 for kip-ft
        m2_min_kip_ft = (pu_kip * (0.6 + 0.03 * h_eff)) / 12.0

        # §6.6.4.5.3a Cm
        if has_transverse_loads or m2_min_kip_ft > m2_abs:
            cm = 1.0
        else:
            cm = 0.6 - 0.4 * ratio

        # §6.6.4.5.2 delta_ns = Cm / (1 - Pu / (0.75 * Pc)) >= 1.0
        denom = 1.0 - pu_kip / (0.75 * pc_kip)
        is_unstable = denom <= 0.0
        if is_unstable:
            delta_ns = float("inf")
            mc_kip_ft = float("inf")
            exceeds_1_4 = True
            warnings.append(
                f"BUCKLING INSTABILITY: Pu={pu_kip:.2f} kip >= 0.75*Pc={0.75 * pc_kip:.2f} kip (denominator={denom:.4f})."
            )
        else:
            delta_ns = max(cm / denom, 1.0)
            exceeds_1_4 = delta_ns > 1.4
            if exceeds_1_4:
                warnings.append(f"ACI 318 §6.2.5.3 violation: delta_ns={delta_ns:.4f} > 1.40.")
            m_design = max(m2_abs, m2_min_kip_ft)
            mc_kip_ft = delta_ns * m_design if is_slender else m_design

        return ColumnSlendernessResult(
            p0_kip=ax["P0_kip"],
            pn_max_kip=ax["Pn_max_kip"],
            phi_pn_max_kip=ax["phi_Pn_max_kip"],
            r_in=r,
            slenderness_ratio=klu_over_r,
            slenderness_limit=slenderness_limit,
            is_slender=is_slender,
            m1_over_m2=ratio,
            ec_ksi=ec_ksi,
            ig_in4=ig,
            ei_eff_kip_in2=ei_eff,
            pc_kip=pc_kip,
            cm=cm,
            m2_min_kip_ft=m2_min_kip_ft,
            delta_ns=delta_ns,
            mc_kip_ft=mc_kip_ft,
            is_unstable=is_unstable,
            exceeds_1_4_limit=exceeds_1_4,
            warnings=warnings,
        )

    @staticmethod
    def bresler_reciprocal_load(pnx_kip: float, pny_kip: float, p0_kip: float) -> float:
        """Bresler Reciprocal Load Method: 1/Pn = 1/Pnx + 1/Pny - 1/P0."""
        if min(pnx_kip, pny_kip, p0_kip) <= 0:
            raise ValueError("Pnx, Pny, and P0 must be strictly positive.")
        inv_pn = (1.0 / pnx_kip) + (1.0 / pny_kip) - (1.0 / p0_kip)
        if inv_pn <= 0:
            raise ValueError("Non-physical Bresler reciprocal denominator (<= 0).")
        return 1.0 / inv_pn

    @staticmethod
    def bresler_load_contour(
        mux: float,
        muy: float,
        phi_mnx: float,
        phi_mny: float,
        alpha: float = 1.5,
    ) -> Dict[str, Any]:
        """Bresler Load Contour Method: (Mux/phiMnx)^alpha + (Muy/phiMny)^alpha <= 1.0."""
        if phi_mnx <= 0 or phi_mny <= 0 or alpha <= 0:
            raise ValueError("phi_mnx, phi_mny, and alpha must be strictly positive.")
        util = (abs(mux) / phi_mnx) ** alpha + (abs(muy) / phi_mny) ** alpha
        return {
            "utilization": util,
            "passed": util <= 1.0,
            "margin": 1.0 - util,
        }

    @staticmethod
    def audit_reported_column_calc(
        reported: Dict[str, Any],
        inputs: Dict[str, Any],
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        """
        Cross-check an LLM-reported ACI 318 column calculation against exact formulas,
        flagging the top silent LLM traps (flipped M1/M2 sign, missing 0.75 factor,
        missing 1+beta_dns, M2,min unit error, instability clamping).
        """
        ref = ACI318ColumnBiaxialVerifier.analyze_nonsway_column(**inputs)
        findings: List[Dict[str, Any]] = []

        if ref.is_unstable:
            rep_delta = reported.get("delta_ns")
            if rep_delta is not None and math.isfinite(float(rep_delta)):
                findings.append({
                    "code": "ACI318_BUCKLING_CLAMP_TRAP",
                    "severity": "CRITICAL",
                    "message": (
                        f"Column is unstable (Pu >= 0.75*Pc={0.75 * ref.pc_kip:.2f} kip) "
                        f"but reported finite delta_ns={rep_delta}."
                    ),
                })

        checks = [
            ("P0_kip", ref.p0_kip),
            ("phi_Pn_max_kip", ref.phi_pn_max_kip),
            ("slenderness_limit", ref.slenderness_limit),
            ("Cm", ref.cm),
            ("Pc_kip", ref.pc_kip),
            ("delta_ns", ref.delta_ns),
            ("Mc_kip_ft", ref.mc_kip_ft),
            ("M2_min_kip_ft", ref.m2_min_kip_ft),
        ]
        for key, expected in checks:
            if key not in reported or not math.isfinite(expected):
                continue
            val = float(reported[key])
            rel_err = abs(val - expected) / max(abs(expected), 1e-9)
            if rel_err > rel_tol:
                trap_hint = ""
                if key in ("slenderness_limit", "Cm", "delta_ns") and inputs.get("curvature", "single") == "single":
                    trap_hint = " (check ACI 318-19/25 sign convention: M1/M2 < 0 for single curvature)"
                elif key == "Pc_kip" and inputs.get("beta_dns", 0.0) > 0:
                    trap_hint = " (check 1 + beta_dns sustained-load divisor)"
                elif key == "M2_min_kip_ft" and abs(val / max(expected, 1e-9) - 12.0) < 0.5:
                    trap_hint = " (12x kip-in vs kip-ft unit error)"
                findings.append({
                    "code": f"ACI318_MISMATCH_{key.upper()}",
                    "severity": "HIGH",
                    "reported": val,
                    "expected": round(expected, 4),
                    "rel_err": round(rel_err, 4),
                    "message": f"{key}: reported {val:.4g} vs exact {expected:.4g} (rel_err={rel_err:.2%}){trap_hint}.",
                })

        return {
            "passed": len(findings) == 0 and not ref.is_unstable and not ref.exceeds_1_4_limit,
            "reference": ref,
            "findings": findings,
        }


# ============================================================================
# 2. Zero-Dependency Stdlib Cross-Deliverable Reconciler (DXF + XLSX + Report)
# ============================================================================

# Exact NIST SP 811 Appendix B.8 SI conversion multipliers -> (canonical_unit, factor)
NIST_SI_UNIT_MAP: Dict[str, Tuple[str, float]] = {
    # Power
    "w": ("kW", 1e-3),
    "kw": ("kW", 1.0),
    "mw": ("kW", 1e3),
    "btu/h": ("kW", 2.930711e-4),
    "btuh": ("kW", 2.930711e-4),
    "mbh": ("kW", 0.2930711),
    "rt": ("kW", 3.516853),
    "tr": ("kW", 3.516853),
    "ton": ("kW", 3.516853),
    "tons": ("kW", 3.516853),
    "hp": ("kW", 0.7456999),
    # Force
    "n": ("kN", 1e-3),
    "kn": ("kN", 1.0),
    "mn": ("kN", 1e3),
    "kip": ("kN", 4.448222),
    "kips": ("kN", 4.448222),
    "lbf": ("kN", 4.448222e-3),
    "lb": ("kN", 4.448222e-3),
    # Stress / Pressure
    "pa": ("MPa", 1e-6),
    "kpa": ("MPa", 1e-3),
    "mpa": ("MPa", 1.0),
    "gpa": ("MPa", 1e3),
    "psi": ("MPa", 6.894757e-3),
    "ksi": ("MPa", 6.894757),
    "bar": ("MPa", 0.1),
    # Length
    "mm": ("m", 1e-3),
    "cm": ("m", 1e-2),
    "m": ("m", 1.0),
    "km": ("m", 1e3),
    "in": ("m", 0.0254),
    "ft": ("m", 0.3048),
    # Volumetric Flow
    "m3/s": ("L/s", 1e3),
    "l/s": ("L/s", 1.0),
    "cfm": ("L/s", 0.4719474),
    "gpm": ("L/s", 0.06309020),
    # Electrical
    "a": ("A", 1.0),
    "ka": ("A", 1e3),
    "v": ("V", 1.0),
    "kv": ("V", 1e3),
    "kva": ("kVA", 1.0),
    "va": ("kVA", 1e-3),
}

_MTEXT_CTRL_RE = re.compile(r"\\[fFHWCQTApo][^;]*;|\\[LlkO~]|[{}]")
_TAG_VAL_UNIT_RE = re.compile(
    r"\b([A-Z]{1,5}[-_]\d{1,4}[A-Z]?)\b[^\n\r0-9+-]{0,24}([+-]?\d+(?:,\d{3})*(?:\.\d+)?)\s*"
    r"(kW|MW|W|BTU/h|BTUh|MBH|RT|TR|tons?|hp|kN|MN|N|kips?|lbf|MPa|GPa|kPa|Pa|ksi|psi|bar|mm|cm|km|m|in|ft|m3/s|L/s|CFM|GPM|kVA|VA|kV|V|kA|A)\b",
    re.IGNORECASE,
)


def normalize_si(value: float, unit: str) -> Tuple[float, str]:
    u = unit.strip().lower()
    if u in NIST_SI_UNIT_MAP:
        canon_unit, mult = NIST_SI_UNIT_MAP[u]
        return float(value) * mult, canon_unit
    return float(value), unit.strip()


def clean_dxf_mtext(raw: str) -> str:
    """Strip Autodesk MTEXT formatting codes & legacy %%c/%%d/%%p symbols."""
    s = raw.replace("\\P", "\n").replace("\\p", "\n")
    s = _MTEXT_CTRL_RE.sub("", s)
    s = re.sub(r"%%c", "Ø", s, flags=re.IGNORECASE)
    s = re.sub(r"%%d", "°", s, flags=re.IGNORECASE)
    s = re.sub(r"%%p", "±", s, flags=re.IGNORECASE)
    return re.sub(r"[ \t]+", " ", s).strip()


class CrossDeliverableReconciler:
    """
    Zero-dependency stdlib reconciler across ASCII DXF, OOXML .xlsx, and Markdown/text reports.
    Detects:
      - ORPHAN_TAG: engineering tag present in a strict subset of deliverables
      - UNIT_MISMATCH_SAME_RAW: identical numeric value with incompatible units (e.g., 150 kN vs 150 kips)
      - VALUE_DRIFT: normalized SI value differs beyond rel_tol
      - SUMMARY_TOTAL_MISMATCH: schedule item sum disagrees with executive summary aggregate total
    """

    @staticmethod
    def extract_dxf_texts(dxf_content: str) -> List[str]:
        """
        Pure-stdlib ASCII DXF ENTITIES parser for TEXT, MTEXT (concatenating all group 3
        chunks before group 1 per Autodesk spec), and INSERT (group 66=1 -> ATTRIB until SEQEND).
        """
        lines = dxf_content.splitlines()
        pairs: List[Tuple[int, str]] = []
        i = 0
        while i + 1 < len(lines):
            code_str = lines[i].strip()
            val_str = lines[i + 1].rstrip("\r\n")
            i += 2
            try:
                pairs.append((int(code_str), val_str))
            except ValueError:
                continue

        in_entities = False
        texts: List[str] = []
        idx = 0
        n = len(pairs)
        while idx < n:
            code, val = pairs[idx]
            v_strip = val.strip()
            if code == 0 and v_strip == "SECTION":
                if idx + 1 < n and pairs[idx + 1][0] == 2 and pairs[idx + 1][1].strip() == "ENTITIES":
                    in_entities = True
                    idx += 2
                    continue
            elif code == 0 and v_strip == "ENDSEC":
                in_entities = False
                idx += 1
                continue

            if not in_entities:
                idx += 1
                continue

            if code == 0 and v_strip in ("TEXT", "MTEXT"):
                etype = v_strip
                chunks_3: List[str] = []
                text_1 = ""
                idx += 1
                while idx < n and pairs[idx][0] != 0:
                    c, v = pairs[idx]
                    if c == 3:
                        chunks_3.append(v)
                    elif c == 1:
                        text_1 = v
                    idx += 1
                combined = "".join(chunks_3) + text_1
                cleaned = clean_dxf_mtext(combined) if etype == "MTEXT" else clean_dxf_mtext(text_1)
                if cleaned:
                    texts.append(cleaned)
                continue

            if code == 0 and v_strip == "INSERT":
                has_attrib = False
                idx += 1
                while idx < n and pairs[idx][0] != 0:
                    if pairs[idx][0] == 66 and pairs[idx][1].strip() == "1":
                        has_attrib = True
                    idx += 1
                if has_attrib:
                    attrib_map: Dict[str, str] = {}
                    while idx < n:
                        c0, v0 = pairs[idx]
                        if c0 == 0 and v0.strip() == "SEQEND":
                            idx += 1
                            break
                        if c0 == 0 and v0.strip() == "ATTRIB":
                            tag_name, tag_val = "", ""
                            idx += 1
                            while idx < n and pairs[idx][0] != 0:
                                ca, va = pairs[idx]
                                if ca == 2:
                                    tag_name = va.strip()
                                elif ca == 1:
                                    tag_val = va
                                idx += 1
                            if tag_name and tag_val:
                                attrib_map[tag_name] = clean_dxf_mtext(tag_val)
                                texts.append(f"{tag_name} {clean_dxf_mtext(tag_val)}")
                            continue
                        idx += 1
                    if len(attrib_map) >= 2:
                        texts.append(" ".join(attrib_map.values()))
                continue

            idx += 1
        return texts

    @staticmethod
    def extract_xlsx_rows(xlsx_bytes: bytes) -> List[List[str]]:
        """Minimal pure-stdlib OOXML .xlsx reader (sharedStrings + inlineStr + cell values)."""
        rows_out: List[List[str]] = []
        with zipfile.ZipFile(io.BytesIO(xlsx_bytes), "r") as zf:
            names = set(zf.namelist())
            shared: List[str] = []
            if "xl/sharedStrings.xml" in names:
                root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in root.iter():
                    if si.tag.endswith("}si") or si.tag == "si":
                        parts = [t.text or "" for t in si.iter() if t.tag.endswith("}t") or t.tag == "t"]
                        shared.append("".join(parts))

            sheet_paths = sorted(p for p in names if p.startswith("xl/worksheets/sheet") and p.endswith(".xml"))
            for sp in sheet_paths:
                sroot = ET.fromstring(zf.read(sp))
                for row_el in sroot.iter():
                    if not (row_el.tag.endswith("}row") or row_el.tag == "row"):
                        continue
                    row_vals: List[str] = []
                    for c_el in row_el:
                        if not (c_el.tag.endswith("}c") or c_el.tag == "c"):
                            continue
                        ctype = c_el.attrib.get("t", "")
                        val_text = ""
                        if ctype == "inlineStr":
                            parts = [t.text or "" for t in c_el.iter() if t.tag.endswith("}t") or t.tag == "t"]
                            val_text = "".join(parts)
                        else:
                            for child in c_el:
                                if child.tag.endswith("}v") or child.tag == "v":
                                    raw = child.text or ""
                                    if ctype == "s":
                                        try:
                                            val_text = shared[int(raw)]
                                        except (ValueError, IndexError):
                                            val_text = raw
                                    else:
                                        val_text = raw
                        if val_text != "":
                            row_vals.append(val_text.strip())
                    if row_vals:
                        rows_out.append(row_vals)
        return rows_out

    @staticmethod
    def extract_tag_records_from_text(text: str) -> Dict[str, Dict[str, Any]]:
        """Extract engineering tag -> {raw_value, raw_unit, si_value, si_unit} from text."""
        records: Dict[str, Dict[str, Any]] = {}
        for m in _TAG_VAL_UNIT_RE.finditer(text):
            tag = m.group(1).upper()
            raw_val = float(m.group(2).replace(",", ""))
            raw_unit = m.group(3)
            si_val, si_unit = normalize_si(raw_val, raw_unit)
            records[tag] = {
                "raw_value": raw_val,
                "raw_unit": raw_unit,
                "si_value": si_val,
                "si_unit": si_unit,
            }
        return records

    @staticmethod
    def extract_tag_records_from_xlsx(xlsx_bytes: bytes) -> Dict[str, Dict[str, Any]]:
        rows = CrossDeliverableReconciler.extract_xlsx_rows(xlsx_bytes)
        joined = "\n".join(" ".join(r) for r in rows)
        return CrossDeliverableReconciler.extract_tag_records_from_text(joined)

    @staticmethod
    def extract_tag_records_from_dxf(dxf_content: str) -> Dict[str, Dict[str, Any]]:
        texts = CrossDeliverableReconciler.extract_dxf_texts(dxf_content)
        return CrossDeliverableReconciler.extract_tag_records_from_text("\n".join(texts))

    @staticmethod
    def reconcile(
        sources: Dict[str, Dict[str, Dict[str, Any]]],
        *,
        rel_tol: float = 0.01,
        reported_summary_total: Optional[Tuple[float, str]] = None,
        summary_si_unit: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Reconcile tag->value records across named sources (e.g., {'report': ..., 'xlsx': ..., 'dxf': ...}).
        """
        source_names = sorted(sources.keys())
        all_tags: Set[str] = set()
        for rec_map in sources.values():
            all_tags.update(rec_map.keys())

        findings: List[Dict[str, Any]] = []
        for tag in sorted(all_tags):
            present = [s for s in source_names if tag in sources[s]]
            missing = [s for s in source_names if tag not in sources[s]]
            if missing and len(source_names) > 1:
                findings.append({
                    "code": "ORPHAN_TAG",
                    "tag": tag,
                    "present_in": present,
                    "missing_in": missing,
                    "message": f"Tag '{tag}' present in {present} but missing in {missing}.",
                })
            if len(present) >= 2:
                base_src = present[0]
                base = sources[base_src][tag]
                for other_src in present[1:]:
                    other = sources[other_src][tag]
                    if base["si_unit"] != other["si_unit"]:
                        findings.append({
                            "code": "UNIT_MISMATCH_SAME_RAW"
                            if abs(base["raw_value"] - other["raw_value"]) <= 1e-6
                            else "DIMENSION_MISMATCH",
                            "tag": tag,
                            "sources": [base_src, other_src],
                            "message": (
                                f"Tag '{tag}' unit dimension conflict: "
                                f"{base_src}={base['raw_value']} {base['raw_unit']} ({base['si_unit']}) vs "
                                f"{other_src}={other['raw_value']} {other['raw_unit']} ({other['si_unit']})."
                            ),
                        })
                        continue
                    rel_diff = abs(base["si_value"] - other["si_value"]) / max(
                        abs(base["si_value"]), abs(other["si_value"]), 1e-9
                    )
                    if rel_diff > rel_tol:
                        same_raw = (
                            abs(base["raw_value"] - other["raw_value"]) <= 1e-6
                            and base["raw_unit"].lower() != other["raw_unit"].lower()
                        )
                        findings.append({
                            "code": "UNIT_MISMATCH_SAME_RAW" if same_raw else "VALUE_DRIFT",
                            "tag": tag,
                            "sources": [base_src, other_src],
                            "rel_diff": round(rel_diff, 4),
                            "message": (
                                f"Tag '{tag}' {'same raw number with different units' if same_raw else 'value drift'}: "
                                f"{base_src}={base['raw_value']} {base['raw_unit']} ({base['si_value']:.4g} {base['si_unit']}) vs "
                                f"{other_src}={other['raw_value']} {other['raw_unit']} ({other['si_value']:.4g} {other['si_unit']})."
                            ),
                        })

        # Optional summary total conservation check
        if reported_summary_total is not None and source_names:
            rep_val, rep_unit = reported_summary_total
            rep_si, rep_si_unit = normalize_si(rep_val, rep_unit)
            target_unit = summary_si_unit or rep_si_unit
            # Sum unique tags from the first source that has matching canonical unit
            primary_src = "xlsx" if "xlsx" in sources else source_names[0]
            matching_vals = [
                rec["si_value"]
                for rec in sources[primary_src].values()
                if rec["si_unit"] == target_unit
            ]
            if matching_vals:
                sched_sum = math.fsum(matching_vals)
                rel_diff = abs(sched_sum - rep_si) / max(abs(sched_sum), abs(rep_si), 1e-9)
                if rel_diff > rel_tol:
                    findings.append({
                        "code": "SUMMARY_TOTAL_MISMATCH",
                        "source": primary_src,
                        "schedule_sum_si": round(sched_sum, 4),
                        "reported_total_si": round(rep_si, 4),
                        "si_unit": target_unit,
                        "rel_diff": round(rel_diff, 4),
                        "message": (
                            f"Schedule sum ({sched_sum:.4g} {target_unit}) disagrees with reported summary total "
                            f"({rep_si:.4g} {target_unit}, rel_diff={rel_diff:.2%})."
                        ),
                    })

        return {
            "passed": len(findings) == 0,
            "tag_count": len(all_tags),
            "violation_count": len(findings),
            "findings": findings,
        }


# ============================================================================
# 3. Declarative SpecificationContractGate & MonotonicRepairTracker
# ============================================================================

class SpecificationContractGate:
    """
    Deterministic, zero-dependency (stdlib-only) pre-generation engineering contract verifier.
    Evaluates: required_keys, bound, equals, ratio_bound, sum_conservation, monotonic.
    Enforces strict math.isfinite() and rejects bool-as-int bypasses (True == 1).
    """

    def __init__(self, contract: Dict[str, Any]):
        self.contract = contract

    @staticmethod
    def _is_finite_real(val: Any) -> bool:
        return (
            isinstance(val, (int, float))
            and not isinstance(val, bool)
            and math.isfinite(float(val))
        )

    @staticmethod
    def _get_nested(obj: Dict[str, Any], path: str) -> Tuple[bool, Any]:
        cur: Any = obj
        for part in path.split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                return False, None
        return True, cur

    @staticmethod
    def _viol(
        rule_id: str,
        rule_type: str,
        target: str,
        actual: Any,
        limit: Any,
        slack: Optional[float],
        message: str,
    ) -> Dict[str, Any]:
        return {
            "rule_id": rule_id,
            "type": rule_type,
            "target": target,
            "actual": actual,
            "limit": limit,
            "slack": slack,
            "message": message,
        }

    def check(self, candidate: Dict[str, Any]) -> Dict[str, Any]:
        violations: List[Dict[str, Any]] = []
        passed_ids: List[str] = []
        checks_total = 0

        # 1. required_keys
        for key in self.contract.get("required_keys", []):
            rid = f"req:{key}"
            checks_total += 1
            ok, val = self._get_nested(candidate, key)
            if not ok or val is None:
                violations.append(self._viol(
                    rid, "required_keys", key, None, "present_non_null", None,
                    f"Missing or null required key '{key}'."
                ))
            else:
                passed_ids.append(rid)

        # 2. bound
        for i, spec in enumerate(self.contract.get("bound", [])):
            key = spec["key"]
            rid = spec.get("id", f"bound:{i}:{key}")
            ok, val = self._get_nested(candidate, key)
            if not ok or not self._is_finite_real(val):
                checks_total += 1
                violations.append(self._viol(
                    rid, "bound", key, val, {"min": spec.get("min"), "max": spec.get("max")}, None,
                    f"Value for '{key}' is missing or non-finite ({val!r})."
                ))
                continue
            x = float(val)
            if "min" in spec and spec["min"] is not None:
                sub_id = f"{rid}:min"
                checks_total += 1
                lo = float(spec["min"])
                slack = x - lo
                if slack < 0.0:
                    violations.append(self._viol(
                        sub_id, "bound", key, x, lo, slack,
                        f"'{key}'={x} violates min={lo} (slack={slack:.6g})."
                    ))
                else:
                    passed_ids.append(sub_id)
            if "max" in spec and spec["max"] is not None:
                sub_id = f"{rid}:max"
                checks_total += 1
                hi = float(spec["max"])
                slack = hi - x
                if slack < 0.0:
                    violations.append(self._viol(
                        sub_id, "bound", key, x, hi, slack,
                        f"'{key}'={x} violates max={hi} (slack={slack:.6g})."
                    ))
                else:
                    passed_ids.append(sub_id)

        # 3. equals
        for i, spec in enumerate(self.contract.get("equals", [])):
            checks_total += 1
            key = spec["key"]
            rid = spec.get("id", f"equals:{i}:{key}")
            ok, val = self._get_nested(candidate, key)
            tgt = spec["target"]
            if not ok or not self._is_finite_real(val) or not self._is_finite_real(tgt):
                violations.append(self._viol(
                    rid, "equals", key, val, tgt, None,
                    f"'{key}' or target is missing/non-finite ({val!r} vs {tgt!r})."
                ))
                continue
            x, t = float(val), float(tgt)
            abs_tol = float(spec.get("abs_tol", 1e-9))
            rel_tol = float(spec.get("rel_tol", 0.0))
            allowed = max(abs_tol, rel_tol * max(abs(x), abs(t)))
            err = abs(x - t)
            slack = allowed - err
            if slack < 0.0:
                violations.append(self._viol(
                    rid, "equals", key, x, t, slack,
                    f"'{key}'={x} != {t} (|diff|={err:.6g} > tol={allowed:.6g}, slack={slack:.6g})."
                ))
            else:
                passed_ids.append(rid)

        # 4. ratio_bound
        for i, spec in enumerate(self.contract.get("ratio_bound", [])):
            num_k, den_k = spec["num"], spec["den"]
            rid = spec.get("id", f"ratio:{i}:{num_k}/{den_k}")
            ok_n, vn = self._get_nested(candidate, num_k)
            ok_d, vd = self._get_nested(candidate, den_k)
            if not (ok_n and ok_d and self._is_finite_real(vn) and self._is_finite_real(vd)):
                checks_total += 1
                violations.append(self._viol(
                    rid, "ratio_bound", f"{num_k}/{den_k}", (vn, vd),
                    {"min": spec.get("min"), "max": spec.get("max")}, None,
                    f"Ratio operands missing or non-finite: {num_k}={vn!r}, {den_k}={vd!r}."
                ))
                continue
            n, d = float(vn), float(vd)
            if d == 0.0:
                checks_total += 1
                violations.append(self._viol(
                    rid, "ratio_bound", f"{num_k}/{den_k}", "div_by_zero",
                    {"min": spec.get("min"), "max": spec.get("max")}, None,
                    f"Zero denominator for ratio '{num_k}/{den_k}'."
                ))
                continue
            r = n / d
            if not math.isfinite(r):
                checks_total += 1
                violations.append(self._viol(
                    rid, "ratio_bound", f"{num_k}/{den_k}", r,
                    {"min": spec.get("min"), "max": spec.get("max")}, None,
                    f"Ratio '{num_k}/{den_k}' overflowed to non-finite ({r!r})."
                ))
                continue
            if "min" in spec and spec["min"] is not None:
                sub_id = f"{rid}:min"
                checks_total += 1
                lo = float(spec["min"])
                slack = r - lo
                if slack < 0.0:
                    violations.append(self._viol(
                        sub_id, "ratio_bound", f"{num_k}/{den_k}", r, lo, slack,
                        f"Ratio {num_k}/{den_k}={r:.6g} < min={lo} (slack={slack:.6g})."
                    ))
                else:
                    passed_ids.append(sub_id)
            if "max" in spec and spec["max"] is not None:
                sub_id = f"{rid}:max"
                checks_total += 1
                hi = float(spec["max"])
                slack = hi - r
                if slack < 0.0:
                    violations.append(self._viol(
                        sub_id, "ratio_bound", f"{num_k}/{den_k}", r, hi, slack,
                        f"Ratio {num_k}/{den_k}={r:.6g} > max={hi} (slack={slack:.6g})."
                    ))
                else:
                    passed_ids.append(sub_id)

        # 5. sum_conservation
        for i, spec in enumerate(self.contract.get("sum_conservation", [])):
            checks_total += 1
            rid = spec.get("id", f"sum:{i}")
            if "array_key" in spec:
                ok_a, arr = self._get_nested(candidate, spec["array_key"])
                if not ok_a or not isinstance(arr, (list, tuple)) or not arr or not all(self._is_finite_real(v) for v in arr):
                    violations.append(self._viol(
                        rid, "sum_conservation", spec["array_key"], arr,
                        spec.get("total", spec.get("total_key")), None,
                        f"Array '{spec['array_key']}' missing, empty, or contains non-finite values."
                    ))
                    continue
                s = math.fsum(float(v) for v in arr)
                target_label = spec["array_key"]
            else:
                part_keys = spec["parts"]
                vals: List[float] = []
                bad = False
                for pk in part_keys:
                    ok_p, vp = self._get_nested(candidate, pk)
                    if not ok_p or not self._is_finite_real(vp):
                        bad = True
                        break
                    vals.append(float(vp))
                if bad:
                    violations.append(self._viol(
                        rid, "sum_conservation", "+".join(part_keys), None,
                        spec.get("total", spec.get("total_key")), None,
                        f"One or more part keys missing/non-finite in {part_keys}."
                    ))
                    continue
                s = math.fsum(vals)
                target_label = "+".join(part_keys)

            if "total_key" in spec:
                ok_t, vt = self._get_nested(candidate, spec["total_key"])
                if not ok_t or not self._is_finite_real(vt):
                    violations.append(self._viol(
                        rid, "sum_conservation", target_label, s, vt, None,
                        f"Total key '{spec['total_key']}' missing or non-finite ({vt!r})."
                    ))
                    continue
                t = float(vt)
            else:
                t = float(spec["total"])

            if not (math.isfinite(s) and math.isfinite(t)):
                violations.append(self._viol(
                    rid, "sum_conservation", target_label, s, t, None,
                    f"Sum or total overflowed to non-finite (sum={s!r}, total={t!r})."
                ))
                continue
            abs_tol = float(spec.get("abs_tol", 1e-6))
            rel_tol = float(spec.get("rel_tol", 0.0))
            allowed = max(abs_tol, rel_tol * max(abs(s), abs(t)))
            err = abs(s - t)
            slack = allowed - err
            if slack < 0.0:
                violations.append(self._viol(
                    rid, "sum_conservation", target_label, s, t, slack,
                    f"Sum conservation failed: {s:.6g} vs total {t:.6g} (|diff|={err:.6g} > tol={allowed:.6g}, slack={slack:.6g})."
                ))
            else:
                passed_ids.append(rid)

        # 6. monotonic
        for i, spec in enumerate(self.contract.get("monotonic", [])):
            checks_total += 1
            key = spec["key"]
            order = spec.get("order", "nondecreasing")
            rid = spec.get("id", f"mono:{i}:{key}")
            ok, seq = self._get_nested(candidate, key)
            if not ok or not isinstance(seq, (list, tuple)) or len(seq) < 2 or not all(self._is_finite_real(v) for v in seq):
                violations.append(self._viol(
                    rid, "monotonic", key, seq, order, None,
                    f"Sequence '{key}' missing, length < 2, or contains non-finite values."
                ))
                continue
            nums = [float(v) for v in seq]
            worst_slack = float("inf")
            bad_idx = -1
            for j in range(len(nums) - 1):
                a, b = nums[j], nums[j + 1]
                if order == "nondecreasing":
                    sl, failed = b - a, (b - a) < 0.0
                elif order == "strict_inc":
                    sl, failed = b - a, (b - a) <= 0.0
                elif order == "nonincreasing":
                    sl, failed = a - b, (a - b) < 0.0
                elif order == "strict_dec":
                    sl, failed = a - b, (a - b) <= 0.0
                else:
                    raise ValueError(f"Unknown monotonic order: {order}")
                if sl < worst_slack:
                    worst_slack = sl
                    if failed:
                        bad_idx = j
            if bad_idx >= 0:
                violations.append(self._viol(
                    rid, "monotonic", f"{key}[{bad_idx}:{bad_idx+2}]",
                    [nums[bad_idx], nums[bad_idx + 1]], order, worst_slack,
                    f"Monotonicity '{order}' violated at index {bad_idx}: {nums[bad_idx]} -> {nums[bad_idx+1]} (slack={worst_slack:.6g})."
                ))
            else:
                passed_ids.append(rid)

        return {
            "passed": len(violations) == 0,
            "checks_passed": len(passed_ids),
            "checks_total": checks_total,
            "violation_count": len(violations),
            "passed_ids": passed_ids,
            "violations": violations,
        }


class MonotonicRepairTracker:
    """
    CIT-CAD (2609.07434) + Mnemosyne/ATP (2607.00269) monotonic constraint-locking gate:
    Accepts a repair proposal ONLY if zero previously-locked rules regress
    (locked_ids <= new_passed_ids) and violation_count strictly decreases.
    """

    def __init__(self, gate: SpecificationContractGate):
        self.gate = gate
        self.locked_ids: Set[str] = set()
        self.best_violation_count: Optional[int] = None

    def propose(self, candidate: Dict[str, Any]) -> Dict[str, Any]:
        res = self.gate.check(candidate)
        passed_set = set(res["passed_ids"])
        if self.best_violation_count is None:
            self.locked_ids = passed_set
            self.best_violation_count = res["violation_count"]
            return {
                "accepted": True,
                "reason": "initial_baseline",
                "regressed_ids": [],
                "result": res,
            }
        regressed = sorted(self.locked_ids - passed_set)
        if regressed:
            return {
                "accepted": False,
                "reason": "locked_constraint_regression",
                "regressed_ids": regressed,
                "result": res,
            }
        if res["violation_count"] >= self.best_violation_count:
            return {
                "accepted": False,
                "reason": "no_strict_violation_reduction",
                "regressed_ids": [],
                "result": res,
            }
        self.locked_ids |= passed_set
        self.best_violation_count = res["violation_count"]
        return {
            "accepted": True,
            "reason": "monotonic_improvement",
            "regressed_ids": [],
            "result": res,
        }


# ============================================================================
# Helper to build minimal valid .xlsx bytes for selftest
# ============================================================================

def _build_minimal_xlsx(rows: Sequence[Sequence[str]]) -> bytes:
    buf = io.BytesIO()
    row_xml_parts: List[str] = []
    for r_idx, row in enumerate(rows, start=1):
        cells: List[str] = []
        for c_idx, val in enumerate(row, start=1):
            col = chr(ord("A") + c_idx - 1)
            safe = val.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            cells.append(f'<c r="{col}{r_idx}" t="inlineStr"><is><t>{safe}</t></is></c>')
        row_xml_parts.append(f'<row r="{r_idx}">{"".join(cells)}</row>')
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(row_xml_parts)}</sheetData></worksheet>'
    )
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return buf.getvalue()


# ============================================================================
# Self-Test Suite (Verified Benchmarks + Adversarial Sabotage Traps)
# ============================================================================

def run_wave49_selftest() -> Dict[str, Any]:
    results: Dict[str, Any] = {}

    # --- Test 1: ACI 318-19/25 Wight Ex. 12-2 benchmark (Opt. a & Opt. b + Bresler) ---
    wight_inputs = dict(
        b_in=14.0, h_in=14.0, ast_in2=2.40, fc_psi=4000.0, fy_ksi=60.0,
        lu_in=264.0, k=0.86, beta_dns=0.728, pu_kip=82.4,
        m1_kip_ft=51.2, m2_kip_ft=68.5, curvature="single",
        transverse="tied", ei_option="a",
    )
    res_a = ACI318ColumnBiaxialVerifier.analyze_nonsway_column(**wight_inputs)
    assert abs(res_a.p0_kip - 802.24) < 0.05, f"P0={res_a.p0_kip}"
    assert abs(res_a.phi_pn_max_kip - 417.16) < 0.05, f"phiPnmax={res_a.phi_pn_max_kip}"
    assert abs(res_a.r_in - 4.20) < 1e-6
    assert abs(res_a.slenderness_ratio - 54.057) < 0.05
    assert abs(res_a.slenderness_limit - 25.03) < 0.05
    assert res_a.is_slender is True
    assert abs(res_a.cm - 0.8990) < 0.002
    assert abs(res_a.m2_min_kip_ft - 7.004) < 0.02
    assert abs(res_a.pc_kip - 511.50) < 0.25, f"Pc_a={res_a.pc_kip}"
    assert abs(res_a.delta_ns - 1.1449) < 0.002, f"delta_a={res_a.delta_ns}"
    assert abs(res_a.mc_kip_ft - 78.43) < 0.15, f"Mc_a={res_a.mc_kip_ft}"

    wight_b = dict(wight_inputs, ei_option="b", ise_in4=48.6)
    res_b = ACI318ColumnBiaxialVerifier.analyze_nonsway_column(**wight_b)
    assert abs(res_b.pc_kip - 411.92) < 0.25, f"Pc_b={res_b.pc_kip}"
    assert abs(res_b.delta_ns - 1.2260) < 0.002, f"delta_b={res_b.delta_ns}"
    assert abs(res_b.mc_kip_ft - 83.98) < 0.15, f"Mc_b={res_b.mc_kip_ft}"

    pn_bresler = ACI318ColumnBiaxialVerifier.bresler_reciprocal_load(520.0, 580.0, res_a.p0_kip)
    assert abs(pn_bresler - 416.54) < 0.10, f"Bresler Pn={pn_bresler}"
    contour_ok = ACI318ColumnBiaxialVerifier.bresler_load_contour(60.0, 45.0, 110.0, 100.0, alpha=1.5)
    assert contour_ok["passed"] is True

    # Sabotage 1: Flipped M1/M2 sign convention (claiming Cm=0.301, delta_ns=1.000, limit=40.0)
    sab_sign = ACI318ColumnBiaxialVerifier.audit_reported_column_calc(
        {"slenderness_limit": 40.0, "Cm": 0.301, "delta_ns": 1.000, "Mc_kip_ft": 68.5},
        wight_inputs,
    )
    assert sab_sign["passed"] is False and len(sab_sign["findings"]) >= 3

    # Sabotage 2: Buckling instability clamped to delta_ns=1.0 when Pu >= 0.75*Pc
    unstable_inputs = dict(wight_inputs, pu_kip=400.0)  # 0.75*511.50 = 383.6 < 400
    sab_buckle = ACI318ColumnBiaxialVerifier.audit_reported_column_calc(
        {"delta_ns": 1.0}, unstable_inputs
    )
    assert sab_buckle["passed"] is False
    assert any(f["code"] == "ACI318_BUCKLING_CLAMP_TRAP" for f in sab_buckle["findings"])
    results["aci318_column"] = {
        "passed": True,
        "wight_mc_opt_a": round(res_a.mc_kip_ft, 2),
        "wight_mc_opt_b": round(res_b.mc_kip_ft, 2),
        "bresler_pn": round(pn_bresler, 2),
        "sabotages_caught": 2,
    }

    # --- Test 2: CrossDeliverableReconciler (DXF + XLSX + Report) ---
    dxf_clean = "\n".join([
        "0", "SECTION", "2", "ENTITIES",
        "0", "MTEXT", "3", "{\\fArial|b1;CH-01 ", "1", "100 RT\\P}",
        "0", "TEXT", "1", "P-01 25 kW",
        "0", "INSERT", "2", "EQUIP_TAG", "66", "1",
        "0", "ATTRIB", "2", "TAG", "1", "B-01",
        "0", "ATTRIB", "2", "LOAD", "1", "150 kN",
        "0", "SEQEND",
        "0", "ENDSEC", "0", "EOF",
    ])
    xlsx_clean = _build_minimal_xlsx([
        ["Tag", "Capacity"],
        ["CH-01", "351.685 kW"],
        ["P-01", "25.0 kW"],
        ["B-01", "150.0 kN"],
    ])
    report_clean = "Equipment schedule: CH-01 = 351.69 kW, P-01 = 25 kW, B-01 = 150 kN. Total HVAC power = 376.69 kW."

    rec_dxf = CrossDeliverableReconciler.extract_tag_records_from_dxf(dxf_clean)
    rec_xlsx = CrossDeliverableReconciler.extract_tag_records_from_xlsx(xlsx_clean)
    rec_rep = CrossDeliverableReconciler.extract_tag_records_from_text(report_clean)
    reconcile_ok = CrossDeliverableReconciler.reconcile(
        {"dxf": rec_dxf, "xlsx": rec_xlsx, "report": rec_rep},
        reported_summary_total=(376.69, "kW"),
    )
    assert reconcile_ok["passed"] is True, f"Clean reconcile failed: {reconcile_ok}"

    # Sabotage 3: Unit mismatch same raw (B-01 = 150 kips in report vs 150 kN in DXF/XLSX) + orphan tag + wrong summary total
    report_sab = "Equipment schedule: CH-01 = 351.69 kW, B-01 = 150 kips. Total HVAC power = 500 kW."
    reconcile_bad = CrossDeliverableReconciler.reconcile(
        {
            "dxf": rec_dxf,
            "xlsx": rec_xlsx,
            "report": CrossDeliverableReconciler.extract_tag_records_from_text(report_sab),
        },
        reported_summary_total=(500.0, "kW"),
    )
    codes = {f["code"] for f in reconcile_bad["findings"]}
    assert reconcile_bad["passed"] is False
    assert {"ORPHAN_TAG", "UNIT_MISMATCH_SAME_RAW", "SUMMARY_TOTAL_MISMATCH"}.issubset(codes), f"Got {codes}"
    results["cross_deliverable_reconciler"] = {
        "passed": True,
        "clean_tags": reconcile_ok["tag_count"],
        "sabotage_codes_caught": sorted(codes),
    }

    # --- Test 3: SpecificationContractGate + MonotonicRepairTracker ---
    contract = {
        "required_keys": ["efficiency", "load", "capacity", "parts.a", "parts.b", "temps"],
        "bound": [
            {"id": "eff", "key": "efficiency", "min": 0.0, "max": 1.0},
            {"id": "cap", "key": "capacity", "min": 1.0},
        ],
        "equals": [{"id": "status", "key": "status_code", "target": 200.0, "abs_tol": 1e-6}],
        "ratio_bound": [{"id": "util", "num": "load", "den": "capacity", "max": 0.85}],
        "sum_conservation": [{"id": "mass", "parts": ["parts.a", "parts.b"], "total_key": "total_mass", "abs_tol": 1e-6}],
        "monotonic": [{"id": "temp_mono", "key": "temps", "order": "nondecreasing"}],
    }
    gate = SpecificationContractGate(contract)
    good_cand = {
        "efficiency": 0.88, "load": 80.0, "capacity": 100.0, "status_code": 200,
        "parts": {"a": 4.0, "b": 6.0}, "total_mass": 10.0, "temps": [300.0, 315.0, 330.0],
    }
    g_res = gate.check(good_cand)
    assert g_res["passed"] is True and g_res["checks_passed"] == g_res["checks_total"]

    # Sabotage 4: NaN, bool-as-int, ratio overflow, sum conservation drift, non-monotonic temps
    bad_cand = {
        "efficiency": float("nan"), "load": 90.0, "capacity": True, "status_code": 201,
        "parts": {"a": 4.0, "b": 5.0}, "total_mass": 10.0, "temps": [300.0, 320.0, 315.0],
    }
    b_res = gate.check(bad_cand)
    assert b_res["passed"] is False and b_res["violation_count"] == 6, f"Got {b_res}"

    # Monotonic repair tracker: reject regression on previously-passing rule, accept strict improvement
    tracker = MonotonicRepairTracker(gate)
    p0 = tracker.propose(bad_cand)
    assert p0["accepted"] is True
    # Try repairing status_code while breaking a required_key (regression!)
    reg_cand = dict(bad_cand, status_code=200, temps=None)
    p_reg = tracker.propose(reg_cand)
    assert p_reg["accepted"] is False and p_reg["reason"] == "locked_constraint_regression"
    # Accept full valid repair
    p_good = tracker.propose(good_cand)
    assert p_good["accepted"] is True and p_good["result"]["passed"] is True

    results["specification_contract_gate"] = {
        "passed": True,
        "good_checks": f"{g_res['checks_passed']}/{g_res['checks_total']}",
        "bad_violations_caught": b_res["violation_count"],
        "monotonic_regression_blocked": True,
    }
    results["all_passed"] = True
    return results


if __name__ == "__main__":
    import json
    out = run_wave49_selftest()
    print(json.dumps(out, indent=2))
