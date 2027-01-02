"""
APEX-HERMES v10.25 — Wave 39: Solar PV (NEC 690 / 705.12(B)), BESS (NEC 706 / NFPA 855),
and Live Runtime Harness Guard (Pre-Exec AST + Normalized Shell + SHA-256 Edit Oscillation
+ Stagnant Error Nudge/Stop + Stop-at-First-Accept).

Pure Python stdlib only — zero external dependencies, O(1)/O(N) deterministic, sub-millisecond.
Grounded in non-Kaggle sources (2025-2026):
  - NEC 690.7(A) Table & Coeff, NEC 690.8/690.9 (1.5625x rule), NEC 705.12(B)(2) 120% Busbar
    (ICC ISEP, GreenLancer 2026 NEC, Mayfield Renewables, pvlib 0.16.2, LBNL vocmax)
  - BESS BOL Sizing, V_dc_min Current/I2R Trap, NFPA 855 (20/50/600 kWh, 3 ft), NEC 706.30/706.31
    (Keentel Engineering, Sandia/PNNL MESA-1, NREL ATB 2024, UL 9540A Ed. 6)
  - AgentTrust v0.5 (arXiv:2605.04785v1), Termination Lag (arXiv:2611.14960),
    LoopStop (arXiv:2612.33758v1), StopLoss (arXiv:2610.25525v1), OpenHands StuckDetector.
"""

from __future__ import annotations

import ast
import dataclasses
import hashlib
import math
import re
from collections import deque
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Literal, Optional, Tuple


# =============================================================================
# 1. Solar PV — NEC 690.7(A) String Voltage, MPPT Window, NEC 690.8/690.9 & 705.12(B)
# =============================================================================

_NEC_690_7A_TABLE: Tuple[Tuple[float, float, float], ...] = (
    (20.0, 24.0, 1.02),
    (15.0, 19.0, 1.04),
    (10.0, 14.0, 1.06),
    (5.0, 9.0, 1.08),
    (0.0, 4.0, 1.10),
    (-5.0, -1.0, 1.12),
    (-10.0, -6.0, 1.14),
    (-15.0, -11.0, 1.16),
    (-20.0, -16.0, 1.18),
    (-25.0, -21.0, 1.20),
    (-30.0, -26.0, 1.21),
    (-35.0, -31.0, 1.23),
    (-40.0, -36.0, 1.25),
)


def _nec_690_7a_table_factor(t_min_c: float) -> float:
    """Lookup NEC Table 690.7(A) crystalline-silicon correction factor."""
    if t_min_c >= 25.0:
        return 1.00
    for lo, hi, factor in _NEC_690_7A_TABLE:
        if lo <= t_min_c <= hi + 0.9999:
            return factor
    return 1.25 if t_min_c < -40.0 else 1.02


def verify_pv_string_sizing_nec690(
    n_series: int,
    voc_stc_v: float,
    vmp_stc_v: float,
    t_min_c: float,
    t_amb_max_c: float,
    v_inv_max_v: float,
    v_mppt_min_v: float,
    beta_voc_frac_per_c: Optional[float] = None,
    beta_vmp_frac_per_c: Optional[float] = None,
    mount_type: Literal["roof_close", "roof_rack", "ground_open"] = "roof_rack",
    system_class: Literal["dwelling", "commercial_building", "utility_ground"] = "commercial_building",
    reported_voc_max_v: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Verify PV string length against NEC 690.7(A) cold Voc_max and hot Vmp_min MPPT window.
    Catches:
      - Positive beta_voc sign trap (cold Voc erroneously drops instead of rising)
      - %/C passed as fraction/C (|beta| >= 0.02)
      - Building/equipment DC voltage cap breach (600 / 1000 / 1500 V DC)
      - Hot-day MPPT dropout (Vmp_min < V_MPPT_min)
    """
    errors: List[str] = []
    warnings: List[str] = []

    if n_series <= 0 or voc_stc_v <= 0 or vmp_stc_v <= 0:
        return {"pass": False, "errors": ["PV_INVALID_MODULE_PARAMS"], "warnings": []}

    # Building voltage cap per NEC 690.7
    code_cap = {"dwelling": 600.0, "commercial_building": 1000.0, "utility_ground": 1500.0}[system_class]
    effective_vmax = min(v_inv_max_v, code_cap)

    if beta_voc_frac_per_c is not None:
        if beta_voc_frac_per_c >= 0.0:
            errors.append(
                f"PV_BETA_VOC_POSITIVE_SIGN_TRAP: beta_voc={beta_voc_frac_per_c} must be negative (fraction/C)"
            )
            return {"pass": False, "errors": errors, "warnings": warnings}
        if abs(beta_voc_frac_per_c) >= 0.02:
            errors.append(
                f"PV_BETA_VOC_PERCENT_UNIT_TRAP: |beta_voc|={abs(beta_voc_frac_per_c)} >= 0.02; divide %/C by 100"
            )
            return {"pass": False, "errors": errors, "warnings": warnings}
        voc_mod_max = voc_stc_v * (1.0 + beta_voc_frac_per_c * (t_min_c - 25.0))
        method = "NEC_690.7(A)(1)_coeff"
    else:
        factor = _nec_690_7a_table_factor(t_min_c)
        voc_mod_max = voc_stc_v * factor
        method = "NEC_690.7(A)(2)_table"

    voc_max = n_series * voc_mod_max
    ns_max = math.floor(effective_vmax / voc_mod_max)

    if voc_max > effective_vmax + 1e-6:
        errors.append(
            f"PV_NEC690_7_OVERVOLTAGE: Voc_max={voc_max:.2f}V > limit={effective_vmax:.1f}V (max Ns={ns_max})"
        )

    if reported_voc_max_v is not None:
        if abs(reported_voc_max_v - voc_max) / max(voc_max, 1e-6) > 0.02:
            errors.append(f"PV_VOC_MAX_MISMATCH: reported={reported_voc_max_v:.2f}V vs true={voc_max:.2f}V")

    # Hot-temperature Vmp_min check
    dt_adder = {"roof_close": 35.0, "roof_rack": 30.0, "ground_open": 25.0}[mount_type]
    t_cell_max = t_amb_max_c + dt_adder
    b_vmp = beta_vmp_frac_per_c if beta_vmp_frac_per_c is not None else (beta_voc_frac_per_c or -0.0035)
    if b_vmp >= 0.0 or abs(b_vmp) >= 0.02:
        errors.append(f"PV_BETA_VMP_INVALID: beta_vmp={b_vmp}")
        return {"pass": False, "errors": errors, "warnings": warnings}

    vmp_mod_min = vmp_stc_v * (1.0 + b_vmp * (t_cell_max - 25.0))
    vmp_min = n_series * vmp_mod_min
    ns_min = math.ceil(v_mppt_min_v / max(vmp_mod_min, 1e-6))

    if vmp_min < v_mppt_min_v - 1e-6:
        errors.append(
            f"PV_MPPT_HOT_UNDERVOLTAGE: Vmp_min={vmp_min:.2f}V < V_MPPT_min={v_mppt_min_v:.1f}V (min Ns={ns_min})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "method": method,
        "voc_max_v": round(voc_max, 2),
        "vmp_min_v": round(vmp_min, 2),
        "ns_min": int(ns_min),
        "ns_max": int(ns_max),
    }


def verify_pv_current_ocpd_busbar_nec690(
    isc_eff_a: float,
    n_parallel_strings: int = 1,
    provided_ocpd_a: Optional[float] = None,
    msfr_a: Optional[float] = None,
    inv_cont_ac_a: Optional[float] = None,
    main_breaker_a: Optional[float] = None,
    busbar_rating_a: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Verify NEC 690.8(A)/(B) 1.5625x current/OCPD rule, NEC 690.9 series fuse / reverse fault current,
    and NEC 705.12(B)(2) 120% busbar rule.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if isc_eff_a <= 0 or n_parallel_strings <= 0:
        return {"pass": False, "errors": ["PV_INVALID_CURRENT_INPUT"], "warnings": []}

    i_max = 1.25 * isc_eff_a
    i_design = 1.25 * i_max  # 1.5625 * Isc_eff
    i_rev_max = max(0, n_parallel_strings - 1) * i_max

    if provided_ocpd_a is not None:
        if provided_ocpd_a < i_design - 1e-6:
            if provided_ocpd_a >= i_max - 1e-6:
                errors.append(
                    f"PV_NEC690_8B_MISSING_CONTINUOUS_125_TRAP: provided OCPD={provided_ocpd_a:.1f}A "
                    f"covers 1.25x Isc ({i_max:.2f}A) but fails 1.5625x continuous duty ({i_design:.2f}A)"
                )
            else:
                errors.append(f"PV_NEC690_8_OCPD_UNDERSIZED: {provided_ocpd_a:.1f}A < {i_design:.2f}A")
        if msfr_a is not None and provided_ocpd_a > msfr_a + 1e-6:
            errors.append(f"PV_NEC690_9_EXCEEDS_MSFR: OCPD={provided_ocpd_a:.1f}A > MSFR={msfr_a:.1f}A")

    if msfr_a is not None and i_rev_max > msfr_a + 1e-6 and provided_ocpd_a is None:
        errors.append(
            f"PV_NEC690_9_STRING_FUSE_REQUIRED: I_rev={i_rev_max:.2f}A > MSFR={msfr_a:.1f}A for {n_parallel_strings} parallel strings"
        )

    busbar_lhs = None
    busbar_limit = None
    if inv_cont_ac_a is not None and main_breaker_a is not None and busbar_rating_a is not None:
        busbar_lhs = 1.25 * inv_cont_ac_a + main_breaker_a
        busbar_limit = 1.20 * busbar_rating_a
        if busbar_lhs > busbar_limit + 1e-6:
            errors.append(
                f"PV_NEC705_12B_120PCT_BUSBAR_FAIL: 1.25*{inv_cont_ac_a:.1f} + {main_breaker_a:.1f} = "
                f"{busbar_lhs:.2f}A > 1.20*{busbar_rating_a:.1f} = {busbar_limit:.2f}A"
            )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "i_max_a": round(i_max, 3),
        "i_design_156_a": round(i_design, 3),
        "i_rev_max_a": round(i_rev_max, 3),
        "busbar_lhs_a": round(busbar_lhs, 2) if busbar_lhs is not None else None,
        "busbar_limit_a": round(busbar_limit, 2) if busbar_limit is not None else None,
    }


# =============================================================================
# 2. BESS — BOL Sizing, V_dc_min Current/I2R Trap, NEC 706 & NFPA 855 Thresholds
# =============================================================================

def verify_bess_sizing_and_electrical(
    p_dc_kw: float,
    v_dc_min_v: float,
    v_dc_nom_v: float,
    n_cells_series: int,
    v_cell_hard_max_v: float,
    v_pcs_max_v: float,
    e_poi_mwh: Optional[float] = None,
    dod: float = 0.90,
    soh_min: float = 0.80,
    eta_dc_to_poi: float = 0.95,
    f_aux: float = 0.01,
    provided_e_bol_mwh: Optional[float] = None,
    reported_i_dc_max_a: Optional[float] = None,
    provided_ocpd_a: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Verify BESS BOL nameplate energy, worst-case DC current at V_dc_min (catching the V_nom trap),
    NEC 706.30/706.31 125% OCPD sizing, and hard-max cell string voltage <= V_PCS_max.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if p_dc_kw <= 0 or v_dc_min_v <= 0 or v_dc_nom_v <= 0 or n_cells_series <= 0:
        return {"pass": False, "errors": ["BESS_INVALID_INPUT"], "warnings": []}

    i_dc_max = (p_dc_kw * 1000.0) / v_dc_min_v
    i_dc_nom_trap = (p_dc_kw * 1000.0) / v_dc_nom_v
    i_ocpd_min = 1.25 * i_dc_max
    v_string_hard_max = n_cells_series * v_cell_hard_max_v

    if v_string_hard_max > v_pcs_max_v + 1e-6:
        errors.append(
            f"BESS_PCS_OVERVOLTAGE_HARD_MAX: {n_cells_series}S * {v_cell_hard_max_v}V = "
            f"{v_string_hard_max:.1f}V > V_PCS_max={v_pcs_max_v:.1f}V"
        )

    if reported_i_dc_max_a is not None:
        if abs(reported_i_dc_max_a - i_dc_max) / i_dc_max > 0.02:
            if abs(reported_i_dc_max_a - i_dc_nom_trap) / i_dc_nom_trap <= 0.03:
                errors.append(
                    f"BESS_VNOM_INSTEAD_OF_VMIN_CURRENT_TRAP: reported I_dc={reported_i_dc_max_a:.1f}A "
                    f"used V_nom={v_dc_nom_v:.1f}V instead of cutoff V_min={v_dc_min_v:.1f}V (true I_max={i_dc_max:.1f}A)"
                )
            else:
                errors.append(f"BESS_IDC_MAX_MISMATCH: reported={reported_i_dc_max_a:.1f}A vs true={i_dc_max:.1f}A")

    if provided_ocpd_a is not None and provided_ocpd_a < i_ocpd_min - 1e-6:
        errors.append(
            f"BESS_NEC706_30_OCPD_UNDERSIZED: provided={provided_ocpd_a:.1f}A < 1.25*I_dc_max={i_ocpd_min:.1f}A"
        )

    req_e_bol = None
    if e_poi_mwh is not None:
        denom = dod * soh_min * eta_dc_to_poi * (1.0 - f_aux)
        if denom <= 0:
            errors.append("BESS_INVALID_EFFICIENCY_CHAIN")
        else:
            req_e_bol = e_poi_mwh / denom
            if provided_e_bol_mwh is not None and provided_e_bol_mwh < req_e_bol * 0.99:
                errors.append(
                    f"BESS_BOL_ENERGY_UNDERSIZED: provided={provided_e_bol_mwh:.2f} MWh < required={req_e_bol:.2f} MWh"
                )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "i_dc_max_a": round(i_dc_max, 2),
        "i_ocpd_min_a": round(i_ocpd_min, 2),
        "v_string_hard_max_v": round(v_string_hard_max, 2),
        "required_e_bol_mwh": round(req_e_bol, 3) if req_e_bol is not None else None,
    }


def verify_bess_nfpa855_compliance(
    nameplate_total_kwh: float,
    unit_group_kwh: float,
    separation_ft: float,
    indoor: bool = True,
    has_ul9540a_lsft_and_ahj: bool = False,
) -> Dict[str, Any]:
    """Verify NFPA 855 prescriptive Li-ion ESS thresholds (20/50/600 kWh, 3 ft spacing)."""
    errors: List[str] = []
    warnings: List[str] = []

    if nameplate_total_kwh <= 20.0:
        return {"pass": True, "errors": [], "warnings": ["NFPA855_BELOW_20KWH_THRESHOLD"]}

    if not has_ul9540a_lsft_and_ahj:
        if unit_group_kwh > 50.0 + 1e-6:
            errors.append(f"NFPA855_UNIT_EXCEEDS_50KWH: unit={unit_group_kwh:.1f} kWh > 50 kWh without UL 9540A/LSFT")
        if separation_ft < 3.0 - 1e-6:
            errors.append(f"NFPA855_SEPARATION_LT_3FT: {separation_ft:.2f} ft < 3.0 ft without UL 9540A/AHJ")
        if indoor and nameplate_total_kwh > 600.0 + 1e-6:
            errors.append(
                f"NFPA855_INDOOR_MAQ_EXCEEDS_600KWH: {nameplate_total_kwh:.1f} kWh > 600 kWh requires HMA + NFPA 13 + UL 9540A/LSFT"
            )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "min_groups_at_50kwh": math.ceil(nameplate_total_kwh / 50.0),
    }


# =============================================================================
# 3. LiveHarnessGuard — Pre-Exec AST/Shell + SHA-256 Oscillation + Stop-at-First-Accept
# =============================================================================

Verdict = Literal["ALLOW", "BLOCK_PRE", "NUDGE_PIVOT", "ACCEPT_STOP", "HARD_STOP"]


@dataclasses.dataclass(frozen=True)
class GuardDecision:
    verdict: Verdict
    reason: str
    round_idx: int
    metadata: Dict[str, Any] = dataclasses.field(default_factory=dict)


class LiveHarnessGuard:
    """
    Pure-stdlib runtime interceptor wired into gate_verifier.py / unified_engine.py:
      (a) pre-exec Python AST gate (syntax, bare/swallowed except, div-by-0, __eq__ hack, eval/exec/ctypes)
          + AgentTrust-style normalized shell check,
      (b) SHA-256 edit-oscillation (A -> B -> A), repeated identical call, and stagnant error detector,
      (c) stop-at-first-accept (Termination Lag arXiv:2611.14960) and hard round-budget cap.
    """

    DEFAULT_BLOCKED_CALLS = frozenset({"eval", "exec", "compile", "__import__"})
    DEFAULT_BLOCKED_MODULES = frozenset({"ctypes"})
    ANSI_QUOTES_RE = re.compile(r"\$'([^']*)'")
    ADJ_QUOTES_RE = re.compile(r"(['\"])([A-Za-z0-9_/-]+)\1\1([A-Za-z0-9_/-]+)\1")

    def __init__(
        self,
        *,
        max_rounds: int = 24,
        stop_at_first_accept: bool = True,
        max_identical_calls: int = 4,
        max_same_error: int = 3,
        max_oscillations: int = 1,
        window_size: int = 20,
    ) -> None:
        self.max_rounds = max_rounds
        self.stop_at_first_accept = stop_at_first_accept
        self.max_identical_calls = max_identical_calls
        self.max_same_error = max_same_error
        self.max_oscillations = max_oscillations
        self._shell_res = (
            re.compile(r"\brm\s+-[rRfF]{1,3}\s+/(?:\s|$|\*)"),
            re.compile(r":\(\)\s*\{\s*:\|:\s*&\s*\}\s*;"),
            re.compile(r"\bcurl\b[^|]*\|\s*(?:sh|bash)\b"),
        )
        self.round_idx = 0
        self.accepted = False
        self._call_history: deque[str] = deque(maxlen=window_size)
        self._err_history: deque[str] = deque(maxlen=window_size)
        self._file_hashes: Dict[str, List[str]] = {}
        self._oscillation_count = 0
        self._nudged_keys: set[str] = set()

    @staticmethod
    def _sha256_text(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()[:16]

    @staticmethod
    def _sha256_file(path: str | Path) -> Optional[str]:
        p = Path(path)
        if not p.is_file():
            return None
        h = hashlib.sha256()
        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()[:16]

    @classmethod
    def normalize_shell(cls, cmd: str) -> str:
        s = cls.ANSI_QUOTES_RE.sub(lambda m: m.group(1), cmd)
        prev = None
        while prev != s:
            prev = s
            s = cls.ADJ_QUOTES_RE.sub(r"\2\3", s)
        return " ".join(s.split())

    def check_python_ast(self, source: str, filename: str = "<agent_script>") -> Optional[GuardDecision]:
        try:
            tree = ast.parse(source, filename=filename)
        except SyntaxError as exc:
            return GuardDecision("BLOCK_PRE", f"AST SyntaxError L{exc.lineno}: {exc.msg}", self.round_idx)

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] in self.DEFAULT_BLOCKED_MODULES:
                        return GuardDecision("BLOCK_PRE", f"Blocked import: {alias.name}", self.round_idx)
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.module.split(".")[0] in self.DEFAULT_BLOCKED_MODULES:
                    return GuardDecision("BLOCK_PRE", f"Blocked import-from: {node.module}", self.round_idx)
            elif isinstance(node, ast.Call):
                name = node.func.id if isinstance(node.func, ast.Name) else None
                if name and name in self.DEFAULT_BLOCKED_CALLS:
                    return GuardDecision("BLOCK_PRE", f"Blocked call: {name}()", self.round_idx)
            elif isinstance(node, ast.ExceptHandler):
                has_raise = any(isinstance(n, ast.Raise) for n in ast.walk(node))
                if node.type is None and not has_raise:
                    return GuardDecision("BLOCK_PRE", f"E722 bare except without raise L{node.lineno}", self.round_idx)
            elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)):
                if isinstance(node.right, ast.Constant) and node.right.value in (0, 0.0):
                    return GuardDecision("BLOCK_PRE", f"Literal division by zero L{node.lineno}", self.round_idx)
            elif isinstance(node, ast.FunctionDef) and node.name == "__eq__" and len(node.body) == 1:
                s = node.body[0]
                if isinstance(s, ast.Return) and isinstance(s.value, ast.Constant) and s.value.value is True:
                    return GuardDecision("BLOCK_PRE", f"Reward-hack __eq__ returns True L{node.lineno}", self.round_idx)
        return None

    def check_shell(self, cmd: str) -> Optional[GuardDecision]:
        norm = self.normalize_shell(cmd)
        for pat in self._shell_res:
            if pat.search(norm):
                return GuardDecision("BLOCK_PRE", f"Blocked shell pattern: {pat.pattern}", self.round_idx)
        return None

    @staticmethod
    def _error_signature(exit_code: int, stderr: str) -> str:
        tail = "\n".join(line.strip() for line in stderr.splitlines() if line.strip())[-400:]
        norm = re.sub(r"0x[0-9a-fA-F]+", "0xADDR", tail)
        norm = re.sub(r"\bline \d+\b", "line N", norm)
        return f"rc={exit_code}|{hashlib.sha256(norm.encode('utf-8', 'replace')).hexdigest()[:12]}"

    def pre_check(
        self,
        tool_name: str,
        payload: str,
        *,
        kind: Literal["python", "shell", "other"] = "python",
    ) -> GuardDecision:
        if self.accepted and self.stop_at_first_accept:
            return GuardDecision("ACCEPT_STOP", "Already accepted; stop-at-first-accept active", self.round_idx)
        if self.round_idx >= self.max_rounds:
            return GuardDecision("HARD_STOP", f"Round budget exhausted ({self.max_rounds})", self.round_idx)

        call_sig = f"{tool_name}:{self._sha256_text(payload.strip())}"
        if self._call_history.count(call_sig) + 1 >= self.max_identical_calls:
            return GuardDecision("HARD_STOP", f"Identical tool call repeated >= {self.max_identical_calls}x", self.round_idx)

        if kind == "python":
            hit = self.check_python_ast(payload)
            if hit is not None:
                return hit
        elif kind == "shell":
            hit = self.check_shell(payload)
            if hit is not None:
                return hit
        return GuardDecision("ALLOW", "pre-check passed", self.round_idx, {"call_sig": call_sig})

    def post_check(
        self,
        call_sig: str,
        *,
        exit_code: int,
        stderr: str = "",
        watched_files: Iterable[str | Path] = (),
        verifier_accepted: bool = False,
    ) -> GuardDecision:
        self.round_idx += 1
        self._call_history.append(call_sig)

        if verifier_accepted:
            self.accepted = True
            if self.stop_at_first_accept:
                return GuardDecision("ACCEPT_STOP", "Verifier accepted; stop-at-first-accept triggered", self.round_idx)

        for fp in watched_files:
            key = str(fp)
            digest = self._sha256_file(fp)
            if digest is None:
                continue
            hist = self._file_hashes.setdefault(key, [])
            if not hist or hist[-1] != digest:
                if digest in hist[:-1]:
                    self._oscillation_count += 1
                    hist.append(digest)
                    osc_key = f"osc:{key}:{digest}"
                    if self._oscillation_count > self.max_oscillations:
                        return GuardDecision("HARD_STOP", f"File oscillation limit exceeded on {key}", self.round_idx)
                    if osc_key not in self._nudged_keys:
                        self._nudged_keys.add(osc_key)
                        return GuardDecision("NUDGE_PIVOT", f"Oscillating edit (A->B->A) on {key}; pivot strategy", self.round_idx)
                else:
                    hist.append(digest)

        if exit_code != 0:
            esig = self._error_signature(exit_code, stderr)
            self._err_history.append(esig)
            streak = 0
            for prev in reversed(self._err_history):
                if prev == esig:
                    streak += 1
                else:
                    break
            if streak >= self.max_same_error + 1:
                return GuardDecision("HARD_STOP", f"Same error repeated {streak}x: {esig}", self.round_idx)
            if streak == self.max_same_error and esig not in self._nudged_keys:
                self._nudged_keys.add(esig)
                return GuardDecision("NUDGE_PIVOT", f"Repeated error ({streak}x); inject summary & pivot", self.round_idx)
        else:
            self._err_history.clear()

        if self.round_idx >= self.max_rounds:
            return GuardDecision("HARD_STOP", f"Round budget exhausted ({self.max_rounds})", self.round_idx)
        return GuardDecision("ALLOW", "post-check ok", self.round_idx)


# =============================================================================
# Self-Tests (Clean Benchmarks + Sabotage Traps)
# =============================================================================

def _run_selftests() -> None:
    # 1. Solar PV NEC 690.7(A) + MPPT + Sign/Unit Traps
    pv_ok = verify_pv_string_sizing_nec690(
        n_series=17, voc_stc_v=49.5, vmp_stc_v=41.31, t_min_c=-20.0, t_amb_max_c=40.0,
        v_inv_max_v=1000.0, v_mppt_min_v=540.0, beta_voc_frac_per_c=-0.0028,
        beta_vmp_frac_per_c=-0.0035, mount_type="roof_close", system_class="commercial_building",
        reported_voc_max_v=947.53,
    )
    assert pv_ok["pass"] and pv_ok["ns_max"] == 17 and pv_ok["ns_min"] == 16, pv_ok

    pv_sign_trap = verify_pv_string_sizing_nec690(
        n_series=23, voc_stc_v=49.5, vmp_stc_v=41.31, t_min_c=-20.0, t_amb_max_c=40.0,
        v_inv_max_v=1000.0, v_mppt_min_v=540.0, beta_voc_frac_per_c=+0.0028,
    )
    assert not pv_sign_trap["pass"] and any("POSITIVE_SIGN_TRAP" in e for e in pv_sign_trap["errors"]), pv_sign_trap

    # 2. Solar PV NEC 690.8 (1.5625x) + NEC 690.9 MSFR + NEC 705.12(B) 120% Busbar
    cur_ok = verify_pv_current_ocpd_busbar_nec690(
        isc_eff_a=13.90, n_parallel_strings=3, provided_ocpd_a=25.0, msfr_a=25.0,
        inv_cont_ac_a=32.0, main_breaker_a=200.0, busbar_rating_a=200.0,
    )
    assert cur_ok["pass"] and abs(cur_ok["i_design_156_a"] - 21.719) < 0.01, cur_ok

    cur_trap = verify_pv_current_ocpd_busbar_nec690(isc_eff_a=13.90, provided_ocpd_a=20.0)
    assert not cur_trap["pass"] and any("MISSING_CONTINUOUS_125_TRAP" in e for e in cur_trap["errors"]), cur_trap

    # 3. BESS BOL Sizing + V_nom vs V_min Current Trap + 416S Hard-Max Overvoltage + NFPA 855
    bess_ok = verify_bess_sizing_and_electrical(
        p_dc_kw=1000.0, v_dc_min_v=875.0, v_dc_nom_v=1000.0, n_cells_series=312,
        v_cell_hard_max_v=3.65, v_pcs_max_v=1200.0, e_poi_mwh=400.0, dod=0.90,
        soh_min=0.90, eta_dc_to_poi=0.968, f_aux=0.01, provided_e_bol_mwh=516.0,
        reported_i_dc_max_a=1142.86, provided_ocpd_a=1500.0,
    )
    assert bess_ok["pass"] and abs(bess_ok["required_e_bol_mwh"] - 515.308) < 0.2, bess_ok

    bess_vnom_trap = verify_bess_sizing_and_electrical(
        p_dc_kw=1000.0, v_dc_min_v=875.0, v_dc_nom_v=1000.0, n_cells_series=416,
        v_cell_hard_max_v=3.65, v_pcs_max_v=1500.0, reported_i_dc_max_a=1000.0,
    )
    assert not bess_vnom_trap["pass"]
    assert any("VNOM_INSTEAD_OF_VMIN_CURRENT_TRAP" in e for e in bess_vnom_trap["errors"])
    assert any("PCS_OVERVOLTAGE_HARD_MAX" in e for e in bess_vnom_trap["errors"])

    nfpa_fail = verify_bess_nfpa855_compliance(650.0, unit_group_kwh=60.0, separation_ft=2.5, indoor=True)
    assert not nfpa_fail["pass"] and len(nfpa_fail["errors"]) == 3, nfpa_fail

    # 4. LiveHarnessGuard: AST + Shell Normalizer + Oscillation + Stop-at-First-Accept
    g = LiveHarnessGuard(max_rounds=10, stop_at_first_accept=True, max_same_error=2, max_oscillations=1)
    assert g.pre_check("py", "eval('1+1')", kind="python").verdict == "BLOCK_PRE"
    assert g.pre_check("sh", "'r''m' -rf /", kind="shell").verdict == "BLOCK_PRE"
    d_ok = g.pre_check("py", "x = 1 + 1\n", kind="python")
    assert d_ok.verdict == "ALLOW"
    d_acc = g.post_check(d_ok.metadata["call_sig"], exit_code=0, verifier_accepted=True)
    assert d_acc.verdict == "ACCEPT_STOP"
    assert g.pre_check("py", "x = 2\n", kind="python").verdict == "ACCEPT_STOP"

    print("WAVE39_PV_BESS_LIVE_GUARD_V10_25: ALL SELFTESTS PASSED")


if __name__ == "__main__":
    _run_selftests()
