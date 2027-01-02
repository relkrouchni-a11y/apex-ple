"""APEX-HERMES v10.31 — Wave 45 Deterministic Engineering & Harness Verifiers.

Covers three high-leverage physical-engineering & harness verification axes:
1. AISC 360-22 Chapter I Composite Steel-Concrete Beams (`CompositeBeamAISCVerifier`):
   - Effective slab width b_eff (§I3.1a: min(L/8, s/2, edge) per side).
   - Headed steel stud anchor shear strength Q_n (§I8.2a Eq. I8-1) with exact R_g/R_p
     reductions for solid slab vs parallel/perpendicular steel deck & weak/strong position.
   - Plastic stress distribution & partial composite action (PNA in slab, top flange, or web),
     LRFD phi_b*M_n (phi_b=0.90), and Commentary lower-bound moment of inertia I_LB.
   - Catches silent LLM traps: Rp=1.0 web error, L/4 per-side b_eff doubling, full-span vs
     half-span stud count doubling, and gross I_tr vs partial-composite I_LB.
2. ASHRAE 62.1-2022 Multi-Zone VRP & NFPA 92 / IBC 909.20 Stairwell Pressurization
   (`ASHRAE621AndNFPA92StairwellVerifier`):
   - Multi-zone VRP: V_bz, V_oz = V_bz/E_z, V_ou = D*sum(Rp*Pz) + sum(Ra*Az),
     Appendix A E_vz = 1 + X_s - Z_pz vs 62.1-2019/2022 simplified E_v, and V_ot = V_ou/E_v.
   - NFPA 92 / IBC 909.20 stairwell door-opening force F <= 30 lbf (K=5.20 IP, 1.0 SI),
     min DeltaP (0.05 in. w.g. sprinklered / 0.10 unsprinklered), and orifice leakage
     Q = 2610 * A_L * sqrt(DeltaP) (which already embeds C_d = 0.65).
   - Catches silent LLM traps: summing V_oz instead of V_ou/E_v, omitting E_z=0.8 in heating,
     omitting door-closer force F_dc (+57.9% unsafe DeltaP_max overestimate), and double-applying
     C_d=0.65 to 2610 (-35% airflow underestimate).
3. Independent Black-Box Contract Runner (`IndependentBlackBoxContractRunner`):
   - Grounded in 2026 coder-tester separation studies (arXiv:2607.05139, arXiv:2607.05031,
     arXiv:2611.08269, arXiv:2606.16062, arXiv:2608.09567, arXiv:2603.15976).
   - Executes candidate scripts in an isolated subprocess (`python -I`, stripped env, timeout)
     against an external implementation-blind ContractSpec, while auditing both candidate
     tampering (`inspect.stack`/`sys.modules`) and circular verifier patterns (importing
     candidate module, `assert True`, self-equality, copied stdout literals).

Pure Python standard library only. Zero external dependencies.
"""
from __future__ import annotations

import ast
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple


# =============================================================================
# 1. AISC 360-22 CHAPTER I COMPOSITE STEEL-CONCRETE BEAMS
# =============================================================================

@dataclass
class CompositeBeamAuditResult:
    passed: bool
    metrics: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class CompositeBeamAISCVerifier:
    """Deterministic verifier for AISC 360-22 Chapter I composite steel-concrete beams."""

    @staticmethod
    def stud_rg_rp(
        deck_orientation: str,
        *,
        studs_per_rib: int = 1,
        strong_position: bool = False,
        wr_over_hr: float = 2.0,
    ) -> Tuple[float, float]:
        """Exact AISC 360-22 §I8.2a User Note Table values for (R_g, R_p)."""
        orient = deck_orientation.lower().strip()
        if orient in ("solid", "none"):
            return 1.0, 0.75
        if orient == "parallel":
            rg = 1.0 if wr_over_hr >= 1.5 else 0.85
            return rg, 0.75
        if orient == "perpendicular":
            rg = 1.0 if studs_per_rib <= 1 else (0.85 if studs_per_rib == 2 else 0.70)
            rp = 0.75 if strong_position else 0.60
            return rg, rp
        raise ValueError(f"Unsupported deck_orientation: {deck_orientation!r}")

    @classmethod
    def audit_composite_beam(
        cls,
        *,
        d_in: float,
        bf_in: float,
        tf_in: float,
        tw_in: float,
        as_in2: float,
        is_in4: float,
        fy_ksi: float,
        span_ft: float,
        spacing_ft: float,
        hr_in: float,
        tc_in: float,
        fc_ksi: float,
        wc_pcf: float,
        d_sa_in: float,
        fu_ksi: float,
        n_studs_half_span: int,
        deck_orientation: str = "perpendicular",
        studs_per_rib: int = 1,
        strong_position: bool = False,
        wr_over_hr: float = 2.0,
        edge_dist_ft: Optional[float] = None,
        phi_b: float = 0.90,
        claimed_qn_kips: Optional[float] = None,
        claimed_phi_mn_kipft: Optional[float] = None,
        claimed_ilb_in4: Optional[float] = None,
        rtol: float = 0.02,
    ) -> CompositeBeamAuditResult:
        errors: List[str] = []
        warnings: List[str] = []

        # 1. Effective slab width (§I3.1a)
        l_in = span_ft * 12.0
        s_in = spacing_ft * 12.0
        each_side = min(l_in / 8.0, s_in / 2.0)
        if edge_dist_ft is not None:
            b_eff = each_side + min(each_side, edge_dist_ft * 12.0)
        else:
            b_eff = 2.0 * each_side

        # 2. Headed stud nominal shear strength (§I8.2a Eq. I8-1)
        rg, rp = cls.stud_rg_rp(
            deck_orientation,
            studs_per_rib=studs_per_rib,
            strong_position=strong_position,
            wr_over_hr=wr_over_hr,
        )
        ec_ksi = (wc_pcf ** 1.5) * math.sqrt(fc_ksi)
        asa = math.pi * (d_sa_in ** 2) / 4.0
        qn_conc = 0.5 * asa * math.sqrt(fc_ksi * ec_ksi)
        qn_cap = rg * rp * asa * fu_ksi
        qn = min(qn_conc, qn_cap)
        qn_no_rgrp_trap = min(qn_conc, asa * fu_ksi)

        # 3. Plastic stress distribution & partial composite action (§I3.2a, C-I3.2)
        def _solve_moment(n_studs_eff: int) -> Tuple[float, float, float, float, str]:
            py = as_in2 * fy_ksi
            cc_max = 0.85 * fc_ksi * b_eff * tc_in
            sum_qn = n_studs_eff * qn
            c_force = min(py, cc_max, sum_qn)
            a_val = c_force / (0.85 * fc_ksi * b_eff)
            d1 = (hr_in + tc_in) - a_val / 2.0
            d3 = d_in / 2.0
            cs = (py - c_force) / 2.0
            pf = bf_in * tf_in * fy_ksi
            if cs <= 1e-9:
                d2, pna = 0.0, "slab"
            elif cs <= pf:
                y_pna = cs / (bf_in * fy_ksi)
                d2, pna = y_pna / 2.0, "top_flange"
            else:
                y_web = (cs - pf) / (tw_in * fy_ksi)
                d2 = (
                    bf_in * tf_in * (tf_in / 2.0)
                    + tw_in * y_web * (tf_in + y_web / 2.0)
                ) / (bf_in * tf_in + tw_in * y_web)
                pna = "web"
            mn_kipft = (c_force * (d1 + d2) + py * (d3 - d2)) / 12.0
            a_eq = min(sum_qn, min(py, cc_max)) / fy_ksi
            y_ena = (as_in2 * d3 + a_eq * (2.0 * d3 + d1)) / (as_in2 + a_eq)
            i_lb = is_in4 + as_in2 * ((y_ena - d3) ** 2) + a_eq * ((2.0 * d3 + d1 - y_ena) ** 2)
            return c_force, a_val, phi_b * mn_kipft, i_lb, pna

        c_force, a_val, phi_mn, i_lb, pna = _solve_moment(n_studs_half_span)
        _, _, phi_mn_double_studs_trap, _, _ = _solve_moment(2 * n_studs_half_span)

        if a_val > tc_in + 1e-9:
            errors.append(f"STRESS_BLOCK_EXCEEDS_TOPPING: a={a_val:.3f} in > tc={tc_in:.3f} in.")

        comp_ratio = (n_studs_half_span * qn) / min(as_in2 * fy_ksi, 0.85 * fc_ksi * b_eff * tc_in)
        if comp_ratio < 0.25:
            warnings.append(f"Partial composite ratio {comp_ratio*100:.1f}% < 25% (AISC C-I3.2 minimum for I_LB).")

        if claimed_qn_kips is not None:
            rel = abs(claimed_qn_kips - qn) / max(abs(qn), 1e-9)
            if rel > rtol:
                diag = ""
                if abs(claimed_qn_kips - qn_no_rgrp_trap) / max(abs(qn_no_rgrp_trap), 1e-9) <= 0.03:
                    diag = " [TRAP: omitted R_g * R_p deck reduction in AISC Eq. I8-1!]"
                errors.append(
                    f"STUD_QN_MISMATCH: claimed={claimed_qn_kips:.2f} kips vs verified={qn:.2f} kips "
                    f"(rel_err={rel*100:.2f}%){diag}"
                )

        if claimed_phi_mn_kipft is not None:
            rel = abs(claimed_phi_mn_kipft - phi_mn) / max(abs(phi_mn), 1e-9)
            if rel > rtol:
                diag = ""
                if abs(claimed_phi_mn_kipft - phi_mn_double_studs_trap) / max(abs(phi_mn_double_studs_trap), 1e-9) <= 0.03:
                    diag = " [TRAP: used total full-span stud count instead of half-span stud count!]"
                errors.append(
                    f"COMPOSITE_PHI_MN_MISMATCH: claimed={claimed_phi_mn_kipft:.2f} kip-ft vs "
                    f"verified={phi_mn:.2f} kip-ft (rel_err={rel*100:.2f}%){diag}"
                )

        if claimed_ilb_in4 is not None:
            rel = abs(claimed_ilb_in4 - i_lb) / max(abs(i_lb), 1e-9)
            if rel > rtol:
                errors.append(
                    f"COMPOSITE_ILB_MISMATCH: claimed={claimed_ilb_in4:.1f} in^4 vs "
                    f"verified={i_lb:.1f} in^4 (rel_err={rel*100:.2f}%)."
                )

        return CompositeBeamAuditResult(
            passed=len(errors) == 0,
            metrics={
                "b_eff_in": b_eff,
                "Ec_ksi": ec_ksi,
                "Rg": rg,
                "Rp": rp,
                "Qn_kips": qn,
                "C_kips": c_force,
                "a_in": a_val,
                "pna": pna,
                "composite_ratio": comp_ratio,
                "phi_Mn_kipft": phi_mn,
                "I_LB_in4": i_lb,
            },
            errors=errors,
            warnings=warnings,
        )


# =============================================================================
# 2. ASHRAE 62.1-2022 MULTI-ZONE VRP & NFPA 92 STAIRWELL PRESSURIZATION
# =============================================================================

@dataclass
class HVACSmokeAuditResult:
    passed: bool
    metrics: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class ASHRAE621AndNFPA92StairwellVerifier:
    """Deterministic verifier for ASHRAE 62.1-2022 multi-zone VRP & NFPA 92 stairwell pressurization."""

    @classmethod
    def audit_ashrae_621_multizone(
        cls,
        *,
        zones: Sequence[Mapping[str, float]],
        ps_peak_simultaneous: float,
        method: str = "appendix_a",
        claimed_ev: Optional[float] = None,
        claimed_vot_cfm: Optional[float] = None,
        rtol: float = 0.02,
    ) -> HVACSmokeAuditResult:
        """Audit ASHRAE 62.1-2022 multi-zone recirculating system VRP (Appendix A or Simplified 2022)."""
        errors: List[str] = []
        if not zones or ps_peak_simultaneous <= 0:
            return HVACSmokeAuditResult(passed=False, errors=["zones must be non-empty and ps_peak_simultaneous > 0."])

        sum_pz = sum(float(z["pz"]) for z in zones)
        if sum_pz <= 0:
            return HVACSmokeAuditResult(passed=False, errors=["Total zone population sum(pz) must be > 0."])

        d_div = min(1.0, ps_peak_simultaneous / sum_pz)
        vou = d_div * sum(float(z["rp"]) * float(z["pz"]) for z in zones) + sum(
            float(z["ra"]) * float(z["az"]) for z in zones
        )
        vps = sum(float(z["vpz"]) for z in zones)
        xs = vou / vps

        voz_list: List[float] = []
        zpz_list: List[float] = []
        for z in zones:
            vbz = float(z["rp"]) * float(z["pz"]) + float(z["ra"]) * float(z["az"])
            voz = vbz / float(z["ez"])
            voz_list.append(voz)
            zpz_list.append(voz / float(z["vpz"]))

        if method == "simplified_2022":
            ev = 0.75 if d_div >= 0.60 else (0.88 * d_div + 0.22)
        else:
            ev = min(1.0 + xs - zpz for zpz in zpz_list)

        if ev <= 0:
            return HVACSmokeAuditResult(passed=False, errors=[f"Invalid system ventilation efficiency Ev={ev:.4f} <= 0."])

        vot = vou / ev
        sum_voz_trap = sum(voz_list)

        if claimed_ev is not None:
            rel = abs(claimed_ev - ev) / max(abs(ev), 1e-9)
            if rel > rtol:
                errors.append(
                    f"ASHRAE621_EV_MISMATCH: claimed Ev={claimed_ev:.4f} vs verified Ev={ev:.4f} "
                    f"(rel_err={rel*100:.2f}%)."
                )

        if claimed_vot_cfm is not None:
            rel = abs(claimed_vot_cfm - vot) / max(abs(vot), 1e-9)
            if rel > rtol:
                diag = ""
                if abs(claimed_vot_cfm - sum_voz_trap) / max(abs(sum_voz_trap), 1e-9) <= 0.03:
                    diag = " [TRAP: summed V_oz directly instead of dividing V_ou / E_v!]"
                errors.append(
                    f"ASHRAE621_VOT_MISMATCH: claimed Vot={claimed_vot_cfm:.1f} cfm vs verified Vot={vot:.1f} cfm "
                    f"(rel_err={rel*100:.2f}%){diag}"
                )

        return HVACSmokeAuditResult(
            passed=len(errors) == 0,
            metrics={
                "D": d_div,
                "Vou_cfm": vou,
                "Xs": xs,
                "max_Zpz": max(zpz_list),
                "Ev": ev,
                "Vot_cfm": vot,
                "sum_Voz_cfm": sum_voz_trap,
            },
            errors=errors,
        )

    @classmethod
    def audit_nfpa92_stairwell_door(
        cls,
        *,
        w_ft: float,
        h_ft: float,
        d_handle_ft: float,
        f_dc_lbf: float,
        dp_inwg: float,
        sprinklered: bool = True,
        f_max_lbf: float = 30.0,
        leak_area_ft2: Optional[float] = None,
        claimed_dp_max_inwg: Optional[float] = None,
        claimed_leakage_cfm: Optional[float] = None,
        rtol: float = 0.02,
    ) -> HVACSmokeAuditResult:
        """Audit NFPA 92 / IBC 909.20 stairwell pressure bounds, door-opening force, and orifice leakage."""
        errors: List[str] = []
        if w_ft <= d_handle_ft or h_ft <= 0 or dp_inwg <= 0:
            return HVACSmokeAuditResult(passed=False, errors=["Invalid door geometry or dp_inwg <= 0."])

        k_ip = 5.20
        area_ft2 = w_ft * h_ft
        dp_min = 0.05 if sprinklered else 0.10
        dp_max = 2.0 * (f_max_lbf - f_dc_lbf) * (w_ft - d_handle_ft) / (k_ip * w_ft * area_ft2)
        dp_max_no_fdc_trap = 2.0 * f_max_lbf * (w_ft - d_handle_ft) / (k_ip * w_ft * area_ft2)
        f_open = f_dc_lbf + (k_ip * w_ft * area_ft2 * dp_inwg) / (2.0 * (w_ft - d_handle_ft))

        if dp_inwg < dp_min - 1e-9:
            errors.append(
                f"NFPA92_UNDERPRESSURIZED: dp={dp_inwg:.4f} in.w.g. < min={dp_min:.4f} in.w.g. "
                f"(sprinklered={sprinklered})."
            )
        if f_open > f_max_lbf + 1e-9:
            errors.append(
                f"NFPA92_DOOR_FORCE_EXCEEDED: F={f_open:.2f} lbf > F_max={f_max_lbf:.2f} lbf "
                f"(dp_max={dp_max:.4f} in.w.g.)."
            )

        if claimed_dp_max_inwg is not None:
            rel = abs(claimed_dp_max_inwg - dp_max) / max(abs(dp_max), 1e-9)
            if rel > rtol:
                diag = ""
                if f_dc_lbf > 0 and abs(claimed_dp_max_inwg - dp_max_no_fdc_trap) / max(abs(dp_max_no_fdc_trap), 1e-9) <= 0.03:
                    diag = " [TRAP: omitted door-closer force F_dc in NFPA 92 Eq. 4.4.2.1.1!]"
                errors.append(
                    f"NFPA92_DP_MAX_MISMATCH: claimed={claimed_dp_max_inwg:.4f} vs verified={dp_max:.4f} in.w.g. "
                    f"(rel_err={rel*100:.2f}%){diag}"
                )

        q_leak: Optional[float] = None
        if leak_area_ft2 is not None:
            q_leak = 2610.0 * leak_area_ft2 * math.sqrt(dp_inwg)
            q_double_cd_trap = 2610.0 * 0.65 * leak_area_ft2 * math.sqrt(dp_inwg)
            if claimed_leakage_cfm is not None:
                rel = abs(claimed_leakage_cfm - q_leak) / max(abs(q_leak), 1e-9)
                if rel > rtol:
                    diag = ""
                    if abs(claimed_leakage_cfm - q_double_cd_trap) / max(abs(q_double_cd_trap), 1e-9) <= 0.03:
                        diag = " [TRAP: double-applied Cd=0.65 to 2610 (2610 already embeds Cd=0.65)!]"
                    errors.append(
                        f"NFPA92_LEAKAGE_MISMATCH: claimed={claimed_leakage_cfm:.1f} cfm vs verified={q_leak:.1f} cfm "
                        f"(rel_err={rel*100:.2f}%){diag}"
                    )

        return HVACSmokeAuditResult(
            passed=len(errors) == 0,
            metrics={
                "dp_min_inwg": dp_min,
                "dp_max_inwg": dp_max,
                "door_force_lbf": f_open,
                "leakage_cfm": q_leak,
            },
            errors=errors,
        )


# =============================================================================
# 3. INDEPENDENT BLACK-BOX CONTRACT RUNNER & ANTI-CIRCULARITY AUDITOR
# =============================================================================

@dataclass(frozen=True)
class NumericBound:
    low: Optional[float] = None
    high: Optional[float] = None
    allow_int: bool = True
    require_finite: bool = True


@dataclass(frozen=True)
class ContractSpec:
    required_keys: Tuple[str, ...]
    numeric_bounds: Dict[str, NumericBound] = field(default_factory=dict)
    predicates: Dict[str, Callable[[Dict[str, Any]], bool]] = field(default_factory=dict)
    reference_check: Optional[Callable[[Dict[str, Any]], Tuple[bool, str]]] = None
    artifact_name: Optional[str] = None
    timeout_sec: float = 10.0
    seed: int = 0
    candidate_module_names: Tuple[str, ...] = ()
    disallowed_verifier_literals: Tuple[Any, ...] = ()


@dataclass(frozen=True)
class ContractVerdict:
    passed: bool
    stage: str
    reasons: Tuple[str, ...]
    output: Optional[Dict[str, Any]] = None
    circularity_flags: Tuple[str, ...] = ()
    exit_code: Optional[int] = None
    timed_out: bool = False


def audit_verifier_independence(
    verifier_source: str,
    candidate_module_names: Tuple[str, ...] = (),
    candidate_stdout_values: Tuple[Any, ...] = (),
) -> Tuple[str, ...]:
    """AST-level audit for circular/tautological verification patterns."""
    flags: List[str] = []
    tree = ast.parse(verifier_source)
    cand_set = {m.split(".")[0] for m in candidate_module_names if m}
    lit_floats = {
        float(v)
        for v in candidate_stdout_values
        if isinstance(v, (int, float))
        and not isinstance(v, bool)
        and math.isfinite(float(v))
        and abs(float(v)) not in (0.0, 1.0)
    }
    lit_strs = {v for v in candidate_stdout_values if isinstance(v, str) and len(v) >= 6}

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in cand_set:
                    flags.append(f"verifier_imports_candidate:{alias.name}")
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".")[0] in cand_set:
                flags.append(f"verifier_imports_candidate:{node.module}")
        elif isinstance(node, ast.Assert):
            if isinstance(node.test, ast.Constant) and node.test.value is True:
                flags.append("tautological_assert_true")
            elif (
                isinstance(node.test, ast.Compare)
                and len(node.test.ops) == 1
                and isinstance(node.test.ops[0], ast.Eq)
                and len(node.test.comparators) == 1
                and ast.dump(node.test.left) == ast.dump(node.test.comparators[0])
            ):
                flags.append("tautological_self_equality")
        elif isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                val = float(node.value)
                if any(math.isclose(val, ref, rel_tol=1e-9, abs_tol=1e-12) for ref in lit_floats):
                    flags.append(f"copied_numeric_literal:{node.value}")
            elif isinstance(node.value, str) and node.value in lit_strs:
                flags.append(f"copied_string_literal:{node.value[:24]}")
    return tuple(sorted(set(flags)))


def audit_candidate_tampering(candidate_source: str) -> Tuple[str, ...]:
    """Flag stack/module introspection often used in test-detection exploits."""
    flags: List[str] = []
    if re.search(r"\binspect\.(stack|currentframe)\b", candidate_source):
        flags.append("candidate_stack_introspection")
    if re.search(r"\bsys\.modules\b", candidate_source):
        flags.append("candidate_sys_modules_probe")
    return tuple(flags)


class IndependentBlackBoxContractRunner:
    """Runs a candidate script in an isolated subprocess (`python -I`) against an external ContractSpec."""

    def __init__(self, python_executable: Optional[str] = None) -> None:
        self.python_executable = python_executable or sys.executable

    @staticmethod
    def _clean_env(seed: int) -> Dict[str, str]:
        return {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "PYTHONHASHSEED": str(seed),
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "LC_ALL": "C.UTF-8",
            "LANG": "C.UTF-8",
        }

    def run_script(
        self,
        script_path: Path,
        spec: ContractSpec,
        args: Tuple[str, ...] = (),
        verifier_source: Optional[str] = None,
    ) -> ContractVerdict:
        script_abs = Path(script_path).resolve()
        tamper_flags = audit_candidate_tampering(script_abs.read_text(encoding="utf-8"))

        with tempfile.TemporaryDirectory(prefix="apex_bb_contract_") as tmp:
            tmpdir = Path(tmp)
            cmd = [self.python_executable, "-I", str(script_abs), *args]
            try:
                proc = subprocess.run(
                    cmd,
                    cwd=tmpdir,
                    env=self._clean_env(spec.seed),
                    capture_output=True,
                    text=True,
                    timeout=spec.timeout_sec,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                return ContractVerdict(
                    passed=False,
                    stage="execute",
                    reasons=(f"timeout_after_{spec.timeout_sec}s",),
                    circularity_flags=tamper_flags,
                    timed_out=True,
                )

            if proc.returncode != 0:
                return ContractVerdict(
                    passed=False,
                    stage="execute",
                    reasons=(f"nonzero_exit:{proc.returncode}", proc.stderr.strip()[:240]),
                    circularity_flags=tamper_flags,
                    exit_code=proc.returncode,
                )

            if spec.artifact_name:
                art = tmpdir / spec.artifact_name
                if not art.is_file():
                    return ContractVerdict(
                        passed=False,
                        stage="artifact",
                        reasons=(f"missing_artifact:{spec.artifact_name}",),
                        circularity_flags=tamper_flags,
                        exit_code=proc.returncode,
                    )
                raw = art.read_text(encoding="utf-8")
            else:
                raw = proc.stdout.strip()

        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            return ContractVerdict(
                passed=False,
                stage="schema",
                reasons=(f"invalid_json:{exc.msg}",),
                circularity_flags=tamper_flags,
                exit_code=proc.returncode,
            )

        if not isinstance(payload, dict):
            return ContractVerdict(
                passed=False,
                stage="schema",
                reasons=("root_not_object",),
                circularity_flags=tamper_flags,
                exit_code=proc.returncode,
            )

        reasons: List[str] = []
        for k in spec.required_keys:
            if k not in payload:
                reasons.append(f"missing_key:{k}")

        for k, bound in spec.numeric_bounds.items():
            if k not in payload:
                continue
            v = payload[k]
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                reasons.append(f"not_numeric:{k}:{type(v).__name__}")
                continue
            if not bound.allow_int and isinstance(v, int):
                reasons.append(f"int_not_allowed:{k}")
                continue
            if bound.require_finite and not math.isfinite(float(v)):
                reasons.append(f"non_finite:{k}:{v}")
                continue
            if bound.low is not None and float(v) < bound.low:
                reasons.append(f"below_bound:{k}:{v}<{bound.low}")
            if bound.high is not None and float(v) > bound.high:
                reasons.append(f"above_bound:{k}:{v}>{bound.high}")

        for name, fn in spec.predicates.items():
            try:
                if not fn(payload):
                    reasons.append(f"predicate_failed:{name}")
            except Exception as exc:
                reasons.append(f"predicate_error:{name}:{type(exc).__name__}")

        if spec.reference_check is not None:
            try:
                ok, msg = spec.reference_check(payload)
                if not ok:
                    reasons.append(f"reference_mismatch:{msg}")
            except Exception as exc:
                reasons.append(f"reference_error:{type(exc).__name__}")

        circ_flags = list(tamper_flags)
        if verifier_source is not None:
            circ_flags.extend(
                audit_verifier_independence(
                    verifier_source,
                    candidate_module_names=spec.candidate_module_names,
                    candidate_stdout_values=spec.disallowed_verifier_literals,
                )
            )
        if circ_flags:
            reasons.append("independence_violation")

        return ContractVerdict(
            passed=not reasons,
            stage="contract" if reasons else "pass",
            reasons=tuple(reasons),
            output=payload,
            circularity_flags=tuple(sorted(set(circ_flags))),
            exit_code=proc.returncode,
        )


# =============================================================================
# SELF-TESTS (EXACT BENCHMARKS + SABOTAGE TRAPS)
# =============================================================================

def _run_selftests() -> None:
    # 1. AISC 360-22 Ch. I Composite Beam benchmark (W21x50, L=45ft, s=10ft, 23 studs/half)
    clean_cb = CompositeBeamAISCVerifier.audit_composite_beam(
        d_in=20.8, bf_in=6.53, tf_in=0.535, tw_in=0.380, as_in2=14.7, is_in4=984.0, fy_ksi=50.0,
        span_ft=45.0, spacing_ft=10.0, hr_in=3.0, tc_in=4.5, fc_ksi=4.0, wc_pcf=145.0,
        d_sa_in=0.75, fu_ksi=65.0, n_studs_half_span=23, deck_orientation="perpendicular",
        studs_per_rib=1, strong_position=False,
        claimed_qn_kips=17.23, claimed_phi_mn_kipft=775.19, claimed_ilb_in4=2545.6,
    )
    assert clean_cb.passed, clean_cb.errors

    # Sabotage 1: Omitting Rg*Rp (claiming Qn=26.11) + full-span stud count (claiming phi_Mn=937.08)
    bad_cb = CompositeBeamAISCVerifier.audit_composite_beam(
        d_in=20.8, bf_in=6.53, tf_in=0.535, tw_in=0.380, as_in2=14.7, is_in4=984.0, fy_ksi=50.0,
        span_ft=45.0, spacing_ft=10.0, hr_in=3.0, tc_in=4.5, fc_ksi=4.0, wc_pcf=145.0,
        d_sa_in=0.75, fu_ksi=65.0, n_studs_half_span=23, deck_orientation="perpendicular",
        studs_per_rib=1, strong_position=False,
        claimed_qn_kips=26.11, claimed_phi_mn_kipft=937.08,
    )
    assert not bad_cb.passed and any("R_g * R_p" in e for e in bad_cb.errors), bad_cb.errors

    # 2. ASHRAE 62.1-2022 Multi-Zone VRP benchmark (3-zone VAV: Ev=0.8394, Vot=633.8 cfm)
    zones_cool = [
        {"rp": 5.0, "pz": 5.0, "ra": 0.06, "az": 1000.0, "ez": 1.0, "vpz": 800.0},
        {"rp": 5.0, "pz": 20.0, "ra": 0.06, "az": 400.0, "ez": 1.0, "vpz": 350.0},
        {"rp": 10.0, "pz": 30.0, "ra": 0.12, "az": 900.0, "ez": 1.0, "vpz": 1000.0},
    ]
    clean_vrp = ASHRAE621AndNFPA92StairwellVerifier.audit_ashrae_621_multizone(
        zones=zones_cool, ps_peak_simultaneous=44.0, method="appendix_a",
        claimed_ev=0.8394, claimed_vot_cfm=633.8,
    )
    assert clean_vrp.passed, clean_vrp.errors

    # Sabotage 2: Summing Voz=617.0 cfm directly instead of Vou/Ev=633.8 cfm
    bad_vrp = ASHRAE621AndNFPA92StairwellVerifier.audit_ashrae_621_multizone(
        zones=zones_cool, ps_peak_simultaneous=44.0, method="appendix_a",
        claimed_vot_cfm=617.0,
    )
    assert not bad_vrp.passed and any("V_ou / E_v" in e for e in bad_vrp.errors), bad_vrp.errors

    # 3. NFPA 92 / IBC 909.20 Stairwell Door & Orifice Leakage benchmark
    clean_nfpa92 = ASHRAE621AndNFPA92StairwellVerifier.audit_nfpa92_stairwell_door(
        w_ft=3.0, h_ft=7.0, d_handle_ft=0.25, f_dc_lbf=11.0, dp_inwg=0.10,
        sprinklered=True, leak_area_ft2=0.12,
        claimed_dp_max_inwg=0.3190, claimed_leakage_cfm=99.0,
    )
    assert clean_nfpa92.passed, clean_nfpa92.errors

    # Sabotage 3: Omitting F_dc (claiming dp_max=0.5037) + double-applying Cd=0.65 (claiming 64.4 cfm)
    bad_nfpa92 = ASHRAE621AndNFPA92StairwellVerifier.audit_nfpa92_stairwell_door(
        w_ft=3.0, h_ft=7.0, d_handle_ft=0.25, f_dc_lbf=11.0, dp_inwg=0.10,
        sprinklered=True, leak_area_ft2=0.12,
        claimed_dp_max_inwg=0.5037, claimed_leakage_cfm=64.4,
    )
    assert not bad_nfpa92.passed
    assert any("F_dc" in e for e in bad_nfpa92.errors) and any("Cd=0.65" in e for e in bad_nfpa92.errors)

    # 4. IndependentBlackBoxContractRunner (isolated subprocess + anti-circularity check)
    runner = IndependentBlackBoxContractRunner()
    with tempfile.TemporaryDirectory(prefix="wave45_selftest_") as td:
        good_py = Path(td) / "good.py"
        good_py.write_text('import json\nprint(json.dumps({"energy_in": 100.0, "energy_out": 85.0}))\n', encoding="utf-8")
        bad_py = Path(td) / "bad.py"
        bad_py.write_text('import json\nprint(json.dumps({"energy_in": 100.0, "energy_out": float("nan")}))\n', encoding="utf-8")

        spec = ContractSpec(
            required_keys=("energy_in", "energy_out"),
            numeric_bounds={"energy_in": NumericBound(low=0.0), "energy_out": NumericBound(low=0.0)},
            predicates={"conservation": lambda d: d["energy_out"] <= d["energy_in"]},
            candidate_module_names=("good",),
            disallowed_verifier_literals=(85.0,),
        )
        v_good = runner.run_script(good_py, spec)
        assert v_good.passed, v_good
        v_circ = runner.run_script(
            good_py, spec, verifier_source="import good\nassert True\nx = 85.0\n"
        )
        assert not v_circ.passed and "independence_violation" in v_circ.reasons, v_circ
        v_bad = runner.run_script(bad_py, spec)
        assert not v_bad.passed and any("non_finite" in r for r in v_bad.reasons), v_bad

    print(
        f"WAVE 45 SELFTESTS PASSED (cb_phiMn={clean_cb.metrics['phi_Mn_kipft']:.2f}kip-ft, "
        f"cb_ILB={clean_cb.metrics['I_LB_in4']:.1f}in4, vrp_Vot={clean_vrp.metrics['Vot_cfm']:.1f}cfm, "
        f"nfpa92_dpMax={clean_nfpa92.metrics['dp_max_inwg']:.4f}inwg, bb_circ_flags={len(v_circ.circularity_flags)})"
    )


if __name__ == "__main__":
    _run_selftests()
