"""
APEX-HERMES v10.26 — Wave 40: Cold-Formed Steel (AISI S100-16 DSM & Web Crippling),
Industrial Compressed Air & Pneumatics (ISO 1217 / DOE / Choked Flow / PDP),
and Pure-Stdlib DeliverableContractAndDriftGuard (XLSX XML Dual-Pass, CSV/JSON,
Checklist Coverage, & 75th-Percentile Turn/Drift Budget Control).

Pure Python stdlib only — zero external dependencies, deterministic, sub-millisecond.
Grounded in non-Kaggle sources (2025-2026):
  - AISI S100-16/24 DSM & Web Crippling Eq. G5-1 (CFSEI, AISI RP21-01, ColdCalc, CalcSteel)
  - DOE Compressed Air Challenge Sourcebook, ISO 1217, Engineering ToolBox, O'Keefe Controls
  - Context Rot (arXiv:2607.17937), MBABench-2.0 (arXiv:2610.31711), SpreadsheetBench 2 (arXiv:2606.29955),
    More with Less Turn Control (arXiv:2510.16786), TokenEconomizer (arXiv:2610.22732).
"""

from __future__ import annotations

import csv
import json
import math
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple
from xml.etree import ElementTree as ET


# =============================================================================
# 1. Cold-Formed Steel — AISI S100-16 Direct Strength Method (DSM) & Web Crippling
# =============================================================================

def verify_cfs_dsm_flexure(
    my_kip_in: float,
    mcre_kip_in: float,
    mcrl_kip_in: float,
    mcrd_kip_in: float,
    prequalified: bool = True,
    reported_mn_kip_in: Optional[float] = None,
    reported_phi_mn_kip_in: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Verify AISI S100-16 Chapter F DSM flexural strength (Mne, Mnl, Mnd).
    Catches:
      - Using My instead of Mne inside lambda_l (+12.9% unconservative trap)
      - Omitting distortional buckling Mnd on lipped C/Z purlins
      - Non-pre-qualified section failing to apply Table B4.1-1 rational phi=0.80
    """
    errors: List[str] = []
    if my_kip_in <= 0 or mcre_kip_in <= 0 or mcrl_kip_in <= 0 or mcrd_kip_in <= 0:
        return {"pass": False, "errors": ["CFS_DSM_INVALID_INPUT"], "warnings": []}

    # Global LTB (§F2.1)
    if mcre_kip_in >= 2.78 * my_kip_in:
        mne = my_kip_in
    elif mcre_kip_in > 0.56 * my_kip_in:
        mne = min(my_kip_in, (10.0 / 9.0) * my_kip_in * (1.0 - (10.0 * my_kip_in) / (36.0 * mcre_kip_in)))
    else:
        mne = mcre_kip_in

    # Local interacting with Mne (§F3.2.1)
    lam_l = math.sqrt(mne / mcrl_kip_in)
    if lam_l <= 0.776:
        mnl = mne
    else:
        r_l = (mcrl_kip_in / mne) ** 0.4
        mnl = (1.0 - 0.15 * r_l) * r_l * mne

    # Erroneous My-instead-of-Mne local trap reference
    lam_l_trap = math.sqrt(my_kip_in / mcrl_kip_in)
    if lam_l_trap <= 0.776:
        mnl_my_trap = my_kip_in
    else:
        r_lt = (mcrl_kip_in / my_kip_in) ** 0.4
        mnl_my_trap = (1.0 - 0.15 * r_lt) * r_lt * my_kip_in

    # Distortional (§F4.1 — uses My, NOT Mne)
    lam_d = math.sqrt(my_kip_in / mcrd_kip_in)
    if lam_d <= 0.673:
        mnd = my_kip_in
    else:
        r_d = (mcrd_kip_in / my_kip_in) ** 0.5
        mnd = (1.0 - 0.22 * r_d) * r_d * my_kip_in

    mn = min(mne, mnl, mnd)
    phi_b = 0.90 if prequalified else 0.80
    omega_b = 1.67 if prequalified else 2.00
    phi_mn = phi_b * mn

    if reported_mn_kip_in is not None and abs(reported_mn_kip_in - mn) / mn > 0.02:
        if abs(reported_mn_kip_in - mnl_my_trap) / max(mnl_my_trap, 1e-6) <= 0.03:
            errors.append(
                f"CFS_DSM_MY_INSTEAD_OF_MNE_TRAP: reported Mn={reported_mn_kip_in:.3f} matches "
                f"unconservative My-in-lambda_l ({mnl_my_trap:.3f}) instead of true Mn={mn:.3f} kip-in"
            )
        elif mnd < min(mne, mnl) and abs(reported_mn_kip_in - min(mne, mnl)) / min(mne, mnl) <= 0.03:
            errors.append(
                f"CFS_DSM_OMITTED_DISTORTIONAL_TRAP: reported Mn={reported_mn_kip_in:.3f} omitted "
                f"governing distortional Mnd={mnd:.3f} kip-in"
            )
        else:
            errors.append(f"CFS_DSM_MN_MISMATCH: reported={reported_mn_kip_in:.3f} vs true={mn:.3f} kip-in")

    if reported_phi_mn_kip_in is not None and abs(reported_phi_mn_kip_in - phi_mn) / phi_mn > 0.02:
        errors.append(f"CFS_DSM_PHI_MN_MISMATCH: reported={reported_phi_mn_kip_in:.3f} vs phi_b*Mn={phi_mn:.3f}")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": [],
        "mne": round(mne, 3),
        "mnl": round(mnl, 3),
        "mnd": round(mnd, 3),
        "mn": round(mn, 3),
        "phi_b_mn": round(phi_mn, 3),
        "asd_mn_over_omega": round(mn / omega_b, 3),
    }


def verify_cfs_dsm_compression(
    py_kip: float,
    pcre_kip: float,
    pcrl_kip: float,
    pcrd_kip: float,
    prequalified: bool = True,
    reported_phi_pn_kip: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Verify AISI S100-16 Chapter E DSM compression strength (Pne, Pnl, Pnd).
    Catches the silent AISC 360 phi_c=0.90 instead of AISI S100 phi_c=0.85 trap (+5.9% unconservative).
    """
    errors: List[str] = []
    if py_kip <= 0 or pcre_kip <= 0 or pcrl_kip <= 0 or pcrd_kip <= 0:
        return {"pass": False, "errors": ["CFS_DSM_COMP_INVALID_INPUT"], "warnings": []}

    lam_c = math.sqrt(py_kip / pcre_kip)
    pne = (0.658 ** (lam_c * lam_c)) * py_kip if lam_c <= 1.5 else (0.877 / (lam_c * lam_c)) * py_kip

    lam_l = math.sqrt(pne / pcrl_kip)
    if lam_l <= 0.776:
        pnl = pne
    else:
        r_l = (pcrl_kip / pne) ** 0.4
        pnl = (1.0 - 0.15 * r_l) * r_l * pne

    lam_d = math.sqrt(py_kip / pcrd_kip)
    if lam_d <= 0.561:
        pnd = py_kip
    else:
        r_d = (pcrd_kip / py_kip) ** 0.6
        pnd = (1.0 - 0.25 * r_d) * r_d * py_kip

    pn = min(pne, pnl, pnd)
    phi_c = 0.85 if prequalified else 0.80
    phi_pn = phi_c * pn
    aisc_trap = 0.90 * pn

    if reported_phi_pn_kip is not None and abs(reported_phi_pn_kip - phi_pn) / phi_pn > 0.02:
        if prequalified and abs(reported_phi_pn_kip - aisc_trap) / aisc_trap <= 0.02:
            errors.append(
                f"CFS_AISC360_PHI_090_INSTEAD_OF_085_TRAP: reported phi*Pn={reported_phi_pn_kip:.3f} "
                f"used AISC phi_c=0.90 ({aisc_trap:.3f}) instead of AISI S100 phi_c=0.85 ({phi_pn:.3f} kip)"
            )
        else:
            errors.append(f"CFS_DSM_PHI_PN_MISMATCH: reported={reported_phi_pn_kip:.3f} vs true={phi_pn:.3f} kip")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": [],
        "pne": round(pne, 3),
        "pnl": round(pnl, 3),
        "pnd": round(pnd, 3),
        "pn": round(pn, 3),
        "phi_c_pn": round(phi_pn, 3),
    }


def verify_cfs_web_crippling_g5(
    t_in: float,
    fy_ksi: float,
    r_bend_in: float,
    n_bearing_in: float,
    h_flat_in: float,
    load_case: Literal["EOF", "IOF"] = "EOF",
    theta_deg: float = 90.0,
    reported_pn_kip: Optional[float] = None,
) -> Dict[str, Any]:
    """Verify AISI S100-16 Eq. G5-1 web crippling for fastened single-web C-sections (Table G5-2)."""
    errors: List[str] = []
    if t_in <= 0 or fy_ksi <= 0 or n_bearing_in <= 0 or h_flat_in <= 0:
        return {"pass": False, "errors": ["CFS_G5_INVALID_INPUT"], "warnings": []}

    r_t, n_t, h_t, n_h = r_bend_in / t_in, n_bearing_in / t_in, h_flat_in / t_in, n_bearing_in / h_flat_in
    if h_t > 200.0:
        errors.append(f"CFS_G5_H_OVER_T_EXCEEDED: h/t={h_t:.1f} > 200")
    if n_t > 210.0:
        errors.append(f"CFS_G5_N_OVER_T_EXCEEDED: N/t={n_t:.1f} > 210")
    if n_h > 2.0:
        errors.append(f"CFS_G5_N_OVER_H_EXCEEDED: N/h={n_h:.2f} > 2.0")
    if r_t > 9.0:
        errors.append(f"CFS_G5_R_OVER_T_EXCEEDED: R/t={r_t:.2f} > 9.0")

    coeffs = {
        "EOF": (4.0, 0.14, 0.35, 0.02, 0.85, 1.75),
        "IOF": (13.0, 0.23, 0.14, 0.01, 0.90, 1.65),
    }[load_case]
    c_val, c_r, c_n, c_h, phi_w, omega_w = coeffs
    pn = (
        c_val
        * (t_in ** 2)
        * fy_ksi
        * math.sin(math.radians(theta_deg))
        * (1.0 - c_r * math.sqrt(r_t))
        * (1.0 + c_n * math.sqrt(n_t))
        * (1.0 - c_h * math.sqrt(h_t))
    )

    if reported_pn_kip is not None and abs(reported_pn_kip - pn) / max(pn, 1e-6) > 0.03:
        errors.append(f"CFS_G5_PN_MISMATCH: reported={reported_pn_kip:.3f} vs true={pn:.3f} kip")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": [],
        "pn_kip": round(pn, 3),
        "phi_w_pn_kip": round(phi_w * pn, 3),
        "asd_pn_over_omega_kip": round(pn / omega_w, 3),
    }


# =============================================================================
# 2. Industrial Compressed Air & Pneumatics (ISO 1217 / DOE / Choked Flow)
# =============================================================================

def verify_compressed_air_flow_and_receiver(
    q_scfm: float,
    p_gauge_psig: float,
    t_f: float,
    p_atm_psia: float = 14.696,
    t_std_f: float = 68.0,
    p_std_psia: float = 14.696,
    receiver_t_min: Optional[float] = None,
    receiver_p1_psig: Optional[float] = None,
    receiver_p2_psig: Optional[float] = None,
    reported_acfm: Optional[float] = None,
    reported_receiver_ft3: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Verify SCFM->ACFM conversion and DOE receiver tank sizing V = t*C*Pa/(P1-P2).
    Catches:
      - Gauge-pressure Pg instead of absolute P_abs (+14.7% ACFM trap at 100 psig)
      - Dropping Pa from receiver tank numerator (14.7x undersizing trap!)
    """
    errors: List[str] = []
    p_abs = p_gauge_psig + p_atm_psia
    t_abs_r = t_f + 459.67
    t_std_r = t_std_f + 459.67
    if q_scfm <= 0 or p_abs <= 0 or t_abs_r <= 0:
        return {"pass": False, "errors": ["AIR_INVALID_FLOW_INPUT"], "warnings": []}

    q_acfm = q_scfm * (p_std_psia / p_abs) * (t_abs_r / t_std_r)
    q_acfm_gauge_trap = (
        q_scfm * (p_std_psia / p_gauge_psig) * (t_abs_r / t_std_r) if p_gauge_psig > 0 else None
    )

    if reported_acfm is not None and abs(reported_acfm - q_acfm) / q_acfm > 0.02:
        if q_acfm_gauge_trap is not None and abs(reported_acfm - q_acfm_gauge_trap) / q_acfm_gauge_trap <= 0.03:
            errors.append(
                f"AIR_GAUGE_INSTEAD_OF_ABS_PRESSURE_TRAP: reported={reported_acfm:.3f} ACFM used Pg={p_gauge_psig} "
                f"instead of P_abs={p_abs:.3f} psia (true={q_acfm:.3f} ACFM)"
            )
        else:
            errors.append(f"AIR_ACFM_MISMATCH: reported={reported_acfm:.3f} vs true={q_acfm:.3f} ACFM")

    v_ft3 = None
    v_gal = None
    if receiver_t_min is not None and receiver_p1_psig is not None and receiver_p2_psig is not None:
        dp = receiver_p1_psig - receiver_p2_psig
        if dp <= 0 or receiver_t_min <= 0:
            errors.append("AIR_RECEIVER_INVALID_DP_OR_TIME")
        else:
            v_ft3 = (receiver_t_min * q_scfm * p_atm_psia) / dp
            v_gal = v_ft3 * 7.48052
            v_no_pa_trap = (receiver_t_min * q_scfm) / dp
            if reported_receiver_ft3 is not None and abs(reported_receiver_ft3 - v_ft3) / v_ft3 > 0.03:
                if abs(reported_receiver_ft3 - v_no_pa_trap) / v_no_pa_trap <= 0.05:
                    errors.append(
                        f"AIR_RECEIVER_MISSING_PA_14_7X_TRAP: reported V={reported_receiver_ft3:.2f} ft3 "
                        f"dropped Pa from numerator (true V={v_ft3:.2f} ft3)"
                    )
                else:
                    errors.append(
                        f"AIR_RECEIVER_VOLUME_MISMATCH: reported={reported_receiver_ft3:.2f} vs true={v_ft3:.2f} ft3"
                    )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": [],
        "q_acfm": round(q_acfm, 4),
        "receiver_ft3": round(v_ft3, 2) if v_ft3 is not None else None,
        "receiver_us_gal": round(v_gal, 2) if v_gal is not None else None,
    }


def verify_compressed_air_compressor_and_leak(
    p1_psia: float,
    p2_psia: float,
    q1_acfm: float,
    stages: int = 2,
    k_gamma: float = 1.4,
    reported_power_kw: Optional[float] = None,
    reported_p_int_psia: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Verify ideal 1-stage or optimal multi-stage intercooled compression power & interstage pressure.
    Catches:
      - Arithmetic mean (P1+P2)/2 instead of geometric mean sqrt(P1*P2)
      - Missing stage multiplier n in multi-stage work equation
    """
    errors: List[str] = []
    if p1_psia <= 0 or p2_psia <= p1_psia or q1_acfm <= 0 or stages < 1:
        return {"pass": False, "errors": ["AIR_COMP_INVALID_INPUT"], "warnings": []}

    p1_pa = p1_psia * 6894.757
    q1_m3_s = q1_acfm * 0.00047194745
    ratio = p2_psia / p1_psia
    exp = (k_gamma - 1.0) / (stages * k_gamma)
    w_one_stage_kw = ((k_gamma / (k_gamma - 1.0)) * p1_pa * q1_m3_s * (ratio ** exp - 1.0)) / 1000.0
    w_total_kw = stages * w_one_stage_kw
    p_int_opt = math.sqrt(p1_psia * p2_psia) if stages == 2 else None

    if reported_power_kw is not None and abs(reported_power_kw - w_total_kw) / w_total_kw > 0.03:
        if stages > 1 and abs(reported_power_kw - w_one_stage_kw) / w_one_stage_kw <= 0.03:
            errors.append(
                f"AIR_COMP_MISSING_STAGE_MULTIPLIER_TRAP: reported={reported_power_kw:.3f} kW equals "
                f"single-stage work instead of {stages}-stage total {w_total_kw:.3f} kW"
            )
        else:
            errors.append(f"AIR_COMP_POWER_MISMATCH: reported={reported_power_kw:.3f} vs true={w_total_kw:.3f} kW")

    if p_int_opt is not None and reported_p_int_psia is not None:
        p_arith = 0.5 * (p1_psia + p2_psia)
        if abs(reported_p_int_psia - p_int_opt) / p_int_opt > 0.03:
            if abs(reported_p_int_psia - p_arith) / p_arith <= 0.03:
                errors.append(
                    f"AIR_COMP_ARITHMETIC_PINT_TRAP: reported P_int={reported_p_int_psia:.2f} psia used "
                    f"arithmetic mean ({p_arith:.2f}) instead of geometric mean sqrt(P1*P2)={p_int_opt:.2f} psia"
                )
            else:
                errors.append(f"AIR_COMP_PINT_MISMATCH: reported={reported_p_int_psia:.2f} vs true={p_int_opt:.2f}")

    choked_to_atm = (14.696 / p2_psia) <= ((2.0 / (k_gamma + 1.0)) ** (k_gamma / (k_gamma - 1.0)))
    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": [],
        "ideal_power_kw": round(w_total_kw, 3),
        "p_int_opt_psia": round(p_int_opt, 3) if p_int_opt is not None else None,
        "discharge_leak_choked_sonic": choked_to_atm,
    }


# =============================================================================
# 3. DeliverableContractAndDriftGuard (Pure-Stdlib XLSX/CSV/JSON + Drift/Budget)
# =============================================================================

ERROR_TOKENS = ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!")
PLACEHOLDER_RE = re.compile(r"\b(TBD|TODO|FIXME|PLACEHOLDER|XXX)\b|^NaN$|^nan$", re.IGNORECASE)
HARDCODED_FORMULA_NUM_RE = re.compile(r"[*/+\-]\s*(\d+(?:\.\d+)?)")
NS_MAIN = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


@dataclass
class AuditFinding:
    severity: str
    category: str
    target: str
    message: str


@dataclass
class GuardReport:
    ok: bool
    findings: List[AuditFinding] = field(default_factory=list)
    checklist_coverage: float = 1.0
    formula_stats: Dict[str, int] = field(default_factory=dict)
    injected_warning: Optional[str] = None


class DeliverableContractAndDriftGuard:
    """
    Pure-stdlib auditor for deliverables, checklists, XLSX/CSV/JSON error tokens,
    empty cached formula values, and 75th-percentile turn-budget / goal-drift warnings.
    """

    def __init__(
        self,
        required_files: Sequence[str] = (),
        checklist_items: Sequence[str] = (),
        turn_budget_soft: int = 24,
        turn_budget_hard: int = 32,
        repeat_window: int = 6,
    ) -> None:
        self.required_files = list(required_files)
        self.checklist_items = [c.strip() for c in checklist_items if c.strip()]
        self.turn_budget_soft = turn_budget_soft
        self.turn_budget_hard = turn_budget_hard
        self.repeat_window = repeat_window
        self._recent_actions: List[str] = []

    def audit_deliverables(self, root_dir: Path) -> List[AuditFinding]:
        findings: List[AuditFinding] = []
        for rel in self.required_files:
            p = root_dir / rel
            if not p.exists():
                findings.append(AuditFinding("error", "deliverable", rel, "Missing required deliverable"))
            elif p.is_file() and p.stat().st_size == 0:
                findings.append(AuditFinding("error", "deliverable", rel, "Deliverable file is empty (0 bytes)"))
        return findings

    def audit_checklist(
        self, final_text: str, evidence_map: Optional[Dict[str, str]] = None
    ) -> Tuple[float, List[AuditFinding]]:
        if not self.checklist_items:
            return 1.0, []
        evidence_map = evidence_map or {}
        low_text = final_text.lower()
        covered = 0
        findings: List[AuditFinding] = []
        for item in self.checklist_items:
            ev = (evidence_map.get(item) or "").strip()
            if ev or item.lower() in low_text:
                covered += 1
            else:
                findings.append(AuditFinding("error", "checklist", item, "Unaddressed contract checklist obligation"))
        return covered / len(self.checklist_items), findings

    def audit_csv(self, path: Path) -> List[AuditFinding]:
        findings: List[AuditFinding] = []
        with path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
            for r_idx, row in enumerate(csv.reader(fh), start=1):
                for c_idx, val in enumerate(row, start=1):
                    s = val.strip()
                    if any(tok in s for tok in ERROR_TOKENS):
                        findings.append(AuditFinding("error", "tabular", f"{path.name}:R{r_idx}C{c_idx}", f"Error token: {s[:40]}"))
                    elif PLACEHOLDER_RE.search(s):
                        findings.append(AuditFinding("warn", "tabular", f"{path.name}:R{r_idx}C{c_idx}", f"Placeholder/NaN: {s[:40]}"))
        return findings

    def audit_json(self, path: Path) -> List[AuditFinding]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            return [AuditFinding("error", "tabular", path.name, f"Invalid JSON: {exc}")]
        findings: List[AuditFinding] = []

        def walk(obj: Any, loc: str) -> None:
            if isinstance(obj, dict):
                for k, v in obj.items():
                    walk(v, f"{loc}.{k}")
            elif isinstance(obj, list):
                for i, v in enumerate(obj):
                    walk(v, f"{loc}[{i}]")
            elif isinstance(obj, str):
                s = obj.strip()
                if any(tok in s for tok in ERROR_TOKENS):
                    findings.append(AuditFinding("error", "tabular", loc, f"Error token: {s[:40]}"))
                elif PLACEHOLDER_RE.search(s):
                    findings.append(AuditFinding("warn", "tabular", loc, f"Placeholder/NaN: {s[:40]}"))
            elif isinstance(obj, float) and obj != obj:
                findings.append(AuditFinding("error", "tabular", loc, "JSON float NaN"))

        walk(data, path.name)
        return findings

    def audit_xlsx(self, path: Path) -> Tuple[Dict[str, int], List[AuditFinding]]:
        findings: List[AuditFinding] = []
        stats = {"formulas": 0, "stale_empty_cache": 0, "hardcoded_formula_literals": 0, "numeric_cells": 0}
        try:
            with zipfile.ZipFile(path, "r") as zf:
                shared: List[str] = []
                if "xl/sharedStrings.xml" in zf.namelist():
                    ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                    for si in ss_root.findall("m:si", NS_MAIN):
                        shared.append("".join(t.text or "" for t in si.findall(".//m:t", NS_MAIN)))
                sheet_files = sorted(
                    n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
                )
                for sf in sheet_files:
                    root = ET.fromstring(zf.read(sf))
                    sheet_label = Path(sf).stem
                    for c in root.findall(".//m:sheetData/m:row/m:c", NS_MAIN):
                        ref = c.attrib.get("r", "?")
                        t_attr = c.attrib.get("t", "")
                        f_el = c.find("m:f", NS_MAIN)
                        v_el = c.find("m:v", NS_MAIN)
                        raw_v = v_el.text if v_el is not None and v_el.text is not None else ""
                        val_str = (
                            shared[int(raw_v)].strip()
                            if (t_attr == "s" and raw_v.isdigit() and int(raw_v) < len(shared))
                            else raw_v.strip()
                        )
                        if t_attr == "e" or any(tok in val_str for tok in ERROR_TOKENS):
                            findings.append(AuditFinding("error", "tabular", f"{path.name}!{sheet_label}!{ref}", f"Cached error value: {val_str[:40]}"))
                        elif val_str and PLACEHOLDER_RE.search(val_str):
                            findings.append(AuditFinding("warn", "tabular", f"{path.name}!{sheet_label}!{ref}", f"Placeholder/NaN: {val_str[:40]}"))
                        if f_el is not None:
                            ftxt = (f_el.text or "").strip()
                            stats["formulas"] += 1
                            if any(tok in ftxt for tok in ERROR_TOKENS):
                                findings.append(AuditFinding("error", "tabular", f"{path.name}!{sheet_label}!{ref}", f"Formula error token: {ftxt[:50]}"))
                            if v_el is None or val_str == "":
                                stats["stale_empty_cache"] += 1
                            lits = [m for m in HARDCODED_FORMULA_NUM_RE.findall(ftxt) if m not in {"0", "1", "2", "100", "1000"}]
                            if lits:
                                stats["hardcoded_formula_literals"] += 1
                                findings.append(AuditFinding("warn", "tabular", f"{path.name}!{sheet_label}!{ref}", f"Hardcoded constant(s) {lits[:3]}: ={ftxt[:40]}"))
                        elif t_attr in ("", "n") and val_str != "":
                            stats["numeric_cells"] += 1
        except Exception as exc:
            findings.append(AuditFinding("error", "tabular", path.name, f"Failed to parse XLSX zip/XML: {exc}"))
        if stats["stale_empty_cache"] > 0:
            findings.append(AuditFinding("warn", "tabular", path.name, f"{stats['stale_empty_cache']} formula cell(s) have empty cached <v>"))
        return stats, findings

    def check_turn_and_drift(
        self, turn_idx: int, action_sig: str, uncovered_items: Sequence[str] = ()
    ) -> Tuple[List[AuditFinding], Optional[str]]:
        findings: List[AuditFinding] = []
        msgs: List[str] = []
        if action_sig and action_sig in self._recent_actions[-self.repeat_window:]:
            findings.append(AuditFinding("warn", "drift", f"turn:{turn_idx}", f"Repeated action within {self.repeat_window} turns: {action_sig[:60]}"))
            msgs.append(f"DRIFT_WARN: Repeated action `{action_sig[:50]}`. Pivot and advance.")
        if action_sig:
            self._recent_actions.append(action_sig)
        if turn_idx >= self.turn_budget_hard:
            findings.append(AuditFinding("error", "budget", f"turn:{turn_idx}", f"Hard turn budget reached ({turn_idx}/{self.turn_budget_hard})"))
            msgs.append(f"BUDGET_HARD: Turn {turn_idx}/{self.turn_budget_hard}. Finalize deliverables now.")
        elif turn_idx >= self.turn_budget_soft:
            findings.append(AuditFinding("warn", "budget", f"turn:{turn_idx}", f"Soft turn budget reached ({turn_idx}/{self.turn_budget_soft})"))
            msgs.append(f"BUDGET_SOFT: Turn {turn_idx}/{self.turn_budget_soft}. Close remaining obligations.")
        if uncovered_items and (turn_idx >= self.turn_budget_soft or turn_idx % 8 == 0):
            msgs.append("CONTRACT_REMINDER (uncovered): " + "; ".join(uncovered_items[:6]))
        return findings, ("\n".join(msgs) if msgs else None)

    def run(
        self,
        root_dir: Path,
        final_text: str = "",
        turn_idx: int = 0,
        action_sig: str = "",
        evidence_map: Optional[Dict[str, str]] = None,
    ) -> GuardReport:
        findings: List[AuditFinding] = []
        findings.extend(self.audit_deliverables(root_dir))
        cov, cl_findings = self.audit_checklist(final_text, evidence_map)
        findings.extend(cl_findings)
        stats: Dict[str, int] = {}
        for rel in self.required_files:
            p = root_dir / rel
            if not p.is_file():
                continue
            ext = p.suffix.lower()
            if ext == ".csv":
                findings.extend(self.audit_csv(p))
            elif ext == ".json":
                findings.extend(self.audit_json(p))
            elif ext == ".xlsx":
                s, xf = self.audit_xlsx(p)
                for k, v in s.items():
                    stats[k] = stats.get(k, 0) + v
                findings.extend(xf)
        uncovered = [f.target for f in cl_findings]
        td_findings, warn = self.check_turn_and_drift(turn_idx, action_sig, uncovered)
        findings.extend(td_findings)
        return GuardReport(
            ok=not any(f.severity == "error" for f in findings),
            findings=findings,
            checklist_coverage=cov,
            formula_stats=stats,
            injected_warning=warn,
        )


# =============================================================================
# Self-Tests (Clean Benchmarks + Sabotage Traps)
# =============================================================================

def _run_selftests() -> None:
    # 1. AISI S100-16 DSM Flexure, Compression & Web Crippling
    flx_ok = verify_cfs_dsm_flexure(126.0, 140.0, 100.0, 110.0, reported_mn_kip_in=87.824, reported_phi_mn_kip_in=79.041)
    assert flx_ok["pass"] and abs(flx_ok["mn"] - 87.824) < 0.01, flx_ok
    flx_trap = verify_cfs_dsm_flexure(126.0, 140.0, 100.0, 110.0, reported_mn_kip_in=99.165)
    assert not flx_trap["pass"] and any("MY_INSTEAD_OF_MNE_TRAP" in e for e in flx_trap["errors"]), flx_trap

    cmp_ok = verify_cfs_dsm_compression(27.82, 1e9, 7.81, 12.72, reported_phi_pn_kip=12.475)
    assert cmp_ok["pass"], cmp_ok
    cmp_trap = verify_cfs_dsm_compression(27.82, 1e9, 7.81, 12.72, reported_phi_pn_kip=13.209)
    assert not cmp_trap["pass"] and any("PHI_090_INSTEAD_OF_085_TRAP" in e for e in cmp_trap["errors"]), cmp_trap

    wc_eof = verify_cfs_web_crippling_g5(0.0566, 50.0, 0.0849, 3.0, 5.717, load_case="EOF", reported_pn_kip=1.505)
    assert wc_eof["pass"], wc_eof

    # 2. Compressed Air SCFM->ACFM, Receiver Tank & 2-Stage Compressor
    air_ok = verify_compressed_air_flow_and_receiver(
        100.0, 100.0, 100.0, p_atm_psia=14.696, t_std_f=68.0,
        receiver_t_min=2.0, receiver_p1_psig=110.0, receiver_p2_psig=95.0,
        reported_acfm=13.59, reported_receiver_ft3=196.0,
    )
    assert air_ok["pass"], air_ok

    air_trap = verify_compressed_air_flow_and_receiver(
        100.0, 100.0, 100.0, receiver_t_min=2.0, receiver_p1_psig=110.0, receiver_p2_psig=95.0,
        reported_acfm=15.587, reported_receiver_ft3=13.33,
    )
    assert not air_trap["pass"]
    assert any("GAUGE_INSTEAD_OF_ABS_PRESSURE_TRAP" in e for e in air_trap["errors"])
    assert any("MISSING_PA_14_7X_TRAP" in e for e in air_trap["errors"])

    comp_ok = verify_compressed_air_compressor_and_leak(14.696, 114.696, 100.0, stages=2, reported_power_kw=11.42, reported_p_int_psia=41.06)
    assert comp_ok["pass"] and comp_ok["discharge_leak_choked_sonic"], comp_ok
    comp_trap = verify_compressed_air_compressor_and_leak(14.696, 114.696, 100.0, stages=2, reported_power_kw=5.71, reported_p_int_psia=64.70)
    assert not comp_trap["pass"] and len(comp_trap["errors"]) == 2, comp_trap

    # 3. DeliverableContractAndDriftGuard (CSV + JSON + XLSX + Checklist + Budget)
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "report.csv").write_text("item,val\nA,#DIV/0!\n", encoding="utf-8")
        (root / "out.json").write_text(json.dumps({"note": "TBD", "err": "#REF!"}), encoding="utf-8")
        with zipfile.ZipFile(root / "model.xlsx", "w") as zf:
            zf.writestr(
                "xl/worksheets/sheet1.xml",
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
                '<row r="1"><c r="A1"><f>B1*1.05</f></c><c r="A2" t="e"><v>#NAME?</v></c></row>'
                "</sheetData></worksheet>",
            )
        guard = DeliverableContractAndDriftGuard(
            required_files=["report.csv", "out.json", "model.xlsx", "missing.txt"],
            checklist_items=["load_summary", "seismic_check"],
            turn_budget_soft=20,
            turn_budget_hard=30,
        )
        rep = guard.run(root, final_text="Completed load_summary.", turn_idx=22, action_sig="run:test")
        assert not rep.ok and rep.checklist_coverage == 0.5
        assert rep.formula_stats["stale_empty_cache"] == 1
        assert rep.injected_warning is not None and "BUDGET_SOFT" in rep.injected_warning

    print("WAVE40_CFS_AIR_TABULAR_DRIFT_V10_26: ALL SELFTESTS PASSED")


if __name__ == "__main__":
    _run_selftests()
