"""APEX-HERMES v10.32 (Wave 46): IEEE Std 80 Substation Grounding, 1D Terzaghi
Consolidation & Secondary Creep, and Grader Mutation Robustness Auditor.

Pure Python standard library (zero external dependencies).

Verified Standards & 2025-2026 Non-Kaggle Research Sources:
1. IEEE Std 80-2013/Cor 1-2015 (Substation AC Grounding):
   - Surface layer derating Cs (Eq. 27), 50 kg / 70 kg tolerable step & touch
     voltages (Eqs. 29-33), Sverak grid resistance Rg (Eq. 57), GPR, mesh
     voltage Em (Eqs. 86-90), step voltage Es, and Annex B Examples B.1 & B.2.
   - Ref: https://standards.ieee.org/ieee/80-2013_Cor_1/5939/
   - Ref: https://github.com/manuvarkey/Earthing
2. 1D Terzaghi Consolidation & Secondary Creep (FHWA GEC #5 / GEC #6):
   - NC, OC Case 1, OC Case 2 stress-history split; Casagrande Tv(U) time-rate
     with single vs. double drainage (4x ratio); secondary creep C_alpha vs.
     C_alpha_eps using post-consolidation Hp and ep.
   - Ref: https://highways.dot.gov/sites/fhwa.dot.gov/files/FHWA-IF-02-034.pdf
3. Verifier / Grader Mutation Robustness Auditing (2025-2026):
   - The Goodhart Mirage (arXiv:2612.39507v1), VerifierBench (arXiv:2610.28679v2),
     Red-Teaming the Grader (arXiv:2612.25276v1), Scalable Weak-to-Strong
     Verifier Hardening (arXiv:2610.15924v1), Finding Side-Effect Loopholes
     (arXiv:2610.09142v2), Refusal-Site Mutation (arXiv:2608.26183),
     KernelBench-M (arXiv:2609.22220).
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple


# =============================================================================
# 1. IEEE Std 80-2013/Cor 1-2015 Substation Grounding Grid Verifier
# =============================================================================

@dataclass
class IEEE80GroundingResult:
    passed: bool
    c_s: float
    e_step_lim_v: float
    e_touch_lim_v: float
    i_g_a: float
    r_g_ohm: float
    gpr_v: float
    e_m_v: float
    e_s_v: float
    safe_by_gpr: bool
    touch_pass: bool
    step_pass: bool
    k_m: float
    k_i: float
    k_ii: float
    k_h: float
    k_s: float
    n_geom: float
    l_c_m: float
    l_r_m: float
    l_m_m: float
    l_s_m: float
    blocking_errors: List[Dict[str, Any]] = field(default_factory=list)


class IEEE80SubstationGroundingVerifier:
    """Deterministic IEEE Std 80-2013/Cor 1-2015 substation grounding verifier."""

    @staticmethod
    def surface_derating_cs(rho: float, rho_s: float, h_s: float) -> float:
        if h_s <= 0.0 or rho_s <= 0.0:
            return 1.0
        return 1.0 - (0.09 * (1.0 - rho / rho_s)) / (2.0 * h_s + 0.09)

    @staticmethod
    def verify_grounding_grid(
        rho: float,
        rho_s: float,
        h_s: float,
        t_s: float,
        i_f: float,
        s_f: float,
        d_f: float,
        l_x: float,
        l_y: float,
        d_spacing: float,
        h_depth: float,
        d_cond: float,
        n_rods: int = 0,
        l_rod: float = 0.0,
        rods_on_perimeter: bool = False,
        body_kg: int = 50,
        l_c_override: Optional[float] = None,
        claimed_cs: Optional[float] = None,
        claimed_e_touch_v: Optional[float] = None,
        claimed_e_step_v: Optional[float] = None,
        claimed_rg_ohm: Optional[float] = None,
        claimed_em_v: Optional[float] = None,
        claimed_es_v: Optional[float] = None,
        claimed_pass: Optional[bool] = None,
        rel_tol: float = 0.02,
    ) -> IEEE80GroundingResult:
        errors: List[Dict[str, Any]] = []
        if body_kg not in (50, 70):
            raise ValueError("body_kg must be 50 or 70 per IEEE Std 80.")
        if not (0.25 < h_depth < 2.5):
            errors.append({
                "code": "IEEE80_DEPTH_OUT_OF_RANGE",
                "message": f"Burial depth h={h_depth} m outside IEEE 80 simplified range (0.25 < h < 2.5 m).",
            })
        if t_s <= 0.0 or rho <= 0.0 or l_x <= 0.0 or l_y <= 0.0 or d_spacing <= 0.0 or d_cond <= 0.0:
            raise ValueError("Physical dimensions, resistivity, and fault duration must be > 0.")

        area = l_x * l_y
        l_p = 2.0 * (l_x + l_y)
        if l_c_override is not None:
            l_c = float(l_c_override)
        else:
            nx = round(l_x / d_spacing) + 1
            ny = round(l_y / d_spacing) + 1
            l_c = nx * l_y + ny * l_x
        l_r = float(n_rods) * float(l_rod)
        l_t = l_c + l_r

        # Eq. 27: surface layer derating factor Cs
        rho_s_eff = rho_s if (h_s > 0.0 and rho_s > 0.0) else rho
        c_s = IEEE80SubstationGroundingVerifier.surface_derating_cs(rho, rho_s_eff, h_s)

        # Eqs. 29-33: tolerable step & touch voltages
        k_body = 0.116 if body_kg == 50 else 0.157
        e_step_lim = (1000.0 + 6.0 * c_s * rho_s_eff) * k_body / math.sqrt(t_s)
        e_touch_lim = (1000.0 + 1.5 * c_s * rho_s_eff) * k_body / math.sqrt(t_s)

        # Eq. 57: Sverak grid resistance Rg
        i_g = d_f * s_f * i_f
        r_g = rho * (
            1.0 / l_t
            + (1.0 / math.sqrt(20.0 * area)) * (1.0 + 1.0 / (1.0 + h_depth * math.sqrt(20.0 / area)))
        )
        gpr = i_g * r_g

        # Eqs. 86-90: mesh voltage Em
        n_a = 2.0 * l_c / l_p
        n_b = 1.0 if abs(l_x - l_y) < 1e-12 else math.sqrt(l_p / (4.0 * math.sqrt(area)))
        n_geom = n_a * n_b
        k_ii = 1.0 if (rods_on_perimeter and n_rods > 0) else 1.0 / ((2.0 * n_geom) ** (2.0 / n_geom))
        k_h = math.sqrt(1.0 + h_depth)
        k_i = 0.644 + 0.148 * n_geom
        k_m = (1.0 / (2.0 * math.pi)) * (
            math.log(
                (d_spacing ** 2) / (16.0 * h_depth * d_cond)
                + ((d_spacing + 2.0 * h_depth) ** 2) / (8.0 * d_spacing * d_cond)
                - h_depth / (4.0 * d_cond)
            )
            + (k_ii / k_h) * math.log(8.0 / (math.pi * (2.0 * n_geom - 1.0)))
        )
        if rods_on_perimeter and n_rods > 0:
            l_m = l_c + (1.55 + 1.22 * (l_rod / math.sqrt(l_x ** 2 + l_y ** 2))) * l_r
        else:
            l_m = l_c + l_r
        e_m = rho * k_m * k_i * i_g / l_m

        # Step voltage Es
        k_s = (1.0 / math.pi) * (
            1.0 / (2.0 * h_depth)
            + 1.0 / (d_spacing + h_depth)
            + (1.0 / d_spacing) * (1.0 - (0.5 ** (n_geom - 2.0)))
        )
        l_s = 0.75 * l_c + 0.85 * l_r
        e_s = rho * k_s * k_i * i_g / l_s

        safe_by_gpr = gpr <= e_touch_lim
        touch_pass = safe_by_gpr or (e_m <= e_touch_lim)
        step_pass = safe_by_gpr or (e_s <= e_step_lim)
        grid_safe = touch_pass and step_pass

        def _check_claim(name: str, claimed: Optional[float], ref: float, trap_hint: str = "") -> None:
            if claimed is None:
                return
            if not math.isfinite(claimed):
                errors.append({"code": "IEEE80_NONFINITE_CLAIM", "field": name, "claimed": claimed})
                return
            err = abs(claimed - ref) / max(abs(ref), 1e-12)
            if err > rel_tol:
                msg = f"{name} mismatch: claimed={claimed:.4f} vs IEEE 80={ref:.4f} (rel_err={err:.2%})."
                if trap_hint:
                    msg += f" {trap_hint}"
                errors.append({"code": "IEEE80_GROUNDING_FAIL", "field": name, "message": msg})

        if claimed_cs is not None:
            hint = "Likely omitted Cs derating (Cs=1.0) or used burial depth h instead of hs." if abs(claimed_cs - 1.0) < 0.02 and c_s < 0.95 else ""
            _check_claim("C_s", claimed_cs, c_s, hint)

        if claimed_e_touch_v is not None:
            hint = ""
            if abs(claimed_e_touch_v - e_step_lim) / max(e_step_lim, 1e-12) < 0.03:
                hint = "TRAP: swapped step factor 6 with touch factor 1.5."
            elif body_kg == 50:
                e_touch_70 = (1000.0 + 1.5 * c_s * rho_s_eff) * 0.157 / math.sqrt(t_s)
                if abs(claimed_e_touch_v - e_touch_70) / max(e_touch_70, 1e-12) < 0.03:
                    hint = "TRAP: used 70 kg factor 0.157 instead of 50 kg factor 0.116."
            _check_claim("E_touch_lim", claimed_e_touch_v, e_touch_lim, hint)

        _check_claim("E_step_lim", claimed_e_step_v, e_step_lim)
        _check_claim("R_g", claimed_rg_ohm, r_g, "Check Sverak Eq. 57 burial-depth term.")
        _check_claim("E_m", claimed_em_v, e_m)
        _check_claim("E_s", claimed_es_v, e_s)

        if claimed_pass is not None and bool(claimed_pass) != grid_safe:
            trap = ""
            if not claimed_pass and grid_safe and not safe_by_gpr:
                trap = "TRAP: treated GPR > E_touch as mandatory FAIL despite Em <= E_touch and Es <= E_step."
            errors.append({
                "code": "IEEE80_GROUNDING_FAIL",
                "field": "pass_verdict",
                "message": f"Claimed pass={claimed_pass} disagrees with IEEE 80 verdict={grid_safe}. {trap}".strip(),
            })

        return IEEE80GroundingResult(
            passed=(len(errors) == 0),
            c_s=c_s,
            e_step_lim_v=e_step_lim,
            e_touch_lim_v=e_touch_lim,
            i_g_a=i_g,
            r_g_ohm=r_g,
            gpr_v=gpr,
            e_m_v=e_m,
            e_s_v=e_s,
            safe_by_gpr=safe_by_gpr,
            touch_pass=touch_pass,
            step_pass=step_pass,
            k_m=k_m,
            k_i=k_i,
            k_ii=k_ii,
            k_h=k_h,
            k_s=k_s,
            n_geom=n_geom,
            l_c_m=l_c,
            l_r_m=l_r,
            l_m_m=l_m,
            l_s_m=l_s,
            blocking_errors=errors,
        )


# =============================================================================
# 2. 1D Terzaghi Consolidation & Secondary Creep Verifier
# =============================================================================

@dataclass
class ConsolidationResult:
    passed: bool
    regime: str
    s_recomp: float
    s_virgin: float
    s_primary: float
    h_dr: float
    tv_u: float
    t_u: float
    h_p: float
    e_p: float
    s_secondary: float
    s_total: float
    blocking_errors: List[Dict[str, Any]] = field(default_factory=list)


class TerzaghiConsolidationAndCreepVerifier:
    """Deterministic 1D Terzaghi consolidation & secondary compression verifier."""

    @staticmethod
    def casagrande_tv(u_pct: float) -> float:
        if not (0.0 < u_pct < 100.0):
            raise ValueError("Degree of consolidation u_pct must be strictly in (0, 100).")
        if u_pct <= 60.0:
            return (math.pi / 4.0) * ((u_pct / 100.0) ** 2)
        return 1.781 - 0.933 * math.log10(100.0 - u_pct)

    @staticmethod
    def verify_consolidation(
        h_0: float,
        e_0: float,
        c_c: float,
        c_r: float,
        sigma_0: float,
        sigma_p: float,
        delta_sigma: float,
        c_v: float,
        u_pct: float = 90.0,
        drainage: str = "double",
        c_alpha: Optional[float] = None,
        c_alpha_eps: Optional[float] = None,
        t1_creep: Optional[float] = None,
        t2_creep: Optional[float] = None,
        claimed_sc: Optional[float] = None,
        claimed_t_u: Optional[float] = None,
        claimed_ss: Optional[float] = None,
        rel_tol: float = 0.02,
    ) -> ConsolidationResult:
        errors: List[Dict[str, Any]] = []
        if h_0 <= 0.0 or e_0 < 0.0 or sigma_0 <= 0.0 or delta_sigma <= 0.0 or c_v <= 0.0:
            raise ValueError("Physical soil parameters must be positive (e_0 >= 0).")
        if drainage not in ("double", "single"):
            raise ValueError("drainage must be 'double' or 'single'.")

        sigma_f = sigma_0 + delta_sigma
        if sigma_0 >= sigma_p:
            regime = "NC"
            s_recomp = 0.0
            s_virgin = (c_c * h_0 / (1.0 + e_0)) * math.log10(sigma_f / sigma_0)
        elif sigma_f <= sigma_p:
            regime = "OC_CASE_1"
            s_recomp = (c_r * h_0 / (1.0 + e_0)) * math.log10(sigma_f / sigma_0)
            s_virgin = 0.0
        else:
            regime = "OC_CASE_2"
            s_recomp = (c_r * h_0 / (1.0 + e_0)) * math.log10(sigma_p / sigma_0)
            s_virgin = (c_c * h_0 / (1.0 + e_0)) * math.log10(sigma_f / sigma_p)

        s_primary = s_recomp + s_virgin
        h_dr = (h_0 / 2.0) if drainage == "double" else h_0
        tv_u = TerzaghiConsolidationAndCreepVerifier.casagrande_tv(u_pct)
        t_u = tv_u * (h_dr ** 2) / c_v

        h_p = h_0 - s_primary
        e_p = e_0 - s_primary * (1.0 + e_0) / h_0

        s_secondary = 0.0
        if t1_creep is not None and t2_creep is not None:
            if t1_creep <= 0.0 or t2_creep <= t1_creep:
                raise ValueError("Creep times must satisfy 0 < t1_creep < t2_creep.")
            if c_alpha_eps is not None:
                s_secondary = c_alpha_eps * h_p * math.log10(t2_creep / t1_creep)
            elif c_alpha is not None:
                s_secondary = (c_alpha * h_p / (1.0 + e_p)) * math.log10(t2_creep / t1_creep)

        s_total = s_primary + s_secondary

        # Trap-aware claim checks
        if claimed_sc is not None:
            if not math.isfinite(claimed_sc) or abs(claimed_sc - s_primary) / max(abs(s_primary), 1e-12) > rel_tol:
                ratio = (claimed_sc / s_primary) if (math.isfinite(claimed_sc) and s_primary > 0) else float("nan")
                hint = ""
                if abs(ratio - math.log(10.0)) < 0.05:
                    hint = "TRAP: used natural log ln() instead of log10() (2.3026x overestimate)."
                elif abs(ratio - (1.0 + e_0)) < 0.05:
                    hint = f"TRAP: omitted (1 + e0)={1.0 + e_0:.2f} denominator."
                elif regime == "OC_CASE_2":
                    wrong_nc = (c_c * h_0 / (1.0 + e_0)) * math.log10(sigma_f / sigma_0)
                    if abs(claimed_sc - wrong_nc) / max(wrong_nc, 1e-12) < 0.03:
                        hint = "TRAP: applied Cc across full OC Case 2 stress increment instead of splitting at sigma'_p."
                errors.append({
                    "code": "TERZAGHI_CONSOLIDATION_FAIL",
                    "field": "S_c",
                    "message": f"Primary settlement mismatch: claimed={claimed_sc:.6f} vs ref={s_primary:.6f}. {hint}".strip(),
                })

        if claimed_t_u is not None:
            if not math.isfinite(claimed_t_u) or abs(claimed_t_u - t_u) / max(abs(t_u), 1e-12) > rel_tol:
                ratio = (claimed_t_u / t_u) if (math.isfinite(claimed_t_u) and t_u > 0) else float("nan")
                hint = ""
                if drainage == "double" and abs(ratio - 4.0) < 0.15:
                    hint = "TRAP: forgot H_dr = H_0/2 for double drainage (4.0x time error)."
                elif drainage == "single" and abs(ratio - 0.25) < 0.03:
                    hint = "TRAP: used H_0/2 on a single-drainage layer (0.25x time error)."
                errors.append({
                    "code": "TERZAGHI_CONSOLIDATION_FAIL",
                    "field": "t_u",
                    "message": f"Time-rate mismatch (U={u_pct}%): claimed={claimed_t_u:.4f} vs ref={t_u:.4f}. {hint}".strip(),
                })

        if claimed_ss is not None and s_secondary > 0.0:
            if not math.isfinite(claimed_ss) or abs(claimed_ss - s_secondary) / max(abs(s_secondary), 1e-12) > rel_tol:
                ratio = (claimed_ss / s_secondary) if math.isfinite(claimed_ss) else float("nan")
                hint = ""
                if c_alpha is not None and abs(ratio - (1.0 + e_p)) < 0.05:
                    hint = f"TRAP: confused C_alpha with C_alpha_eps (omitted 1+e_p={1.0 + e_p:.3f})."
                elif c_alpha_eps is not None and abs(ratio - 1.0 / (1.0 + e_p)) < 0.05:
                    hint = "TRAP: divided C_alpha_eps by (1+e_p) a second time."
                errors.append({
                    "code": "TERZAGHI_CONSOLIDATION_FAIL",
                    "field": "S_s",
                    "message": f"Secondary creep mismatch: claimed={claimed_ss:.6f} vs ref={s_secondary:.6f}. {hint}".strip(),
                })

        return ConsolidationResult(
            passed=(len(errors) == 0),
            regime=regime,
            s_recomp=s_recomp,
            s_virgin=s_virgin,
            s_primary=s_primary,
            h_dr=h_dr,
            tv_u=tv_u,
            t_u=t_u,
            h_p=h_p,
            e_p=e_p,
            s_secondary=s_secondary,
            s_total=s_total,
            blocking_errors=errors,
        )


# =============================================================================
# 3. Grader / Verifier Mutation Robustness Auditor (Anti-Goodhart Mirage)
# =============================================================================

@dataclass(frozen=True)
class MutantCase:
    name: str
    mutation_type: str
    target_key: str
    payload: Dict[str, Any]


@dataclass
class GraderMutationAuditResult:
    passed: bool
    gold_passed: bool
    total_mutants: int
    killed: int
    kill_rate: float
    surviving_mutants: List[Tuple[str, str, str]] = field(default_factory=list)
    exception_kills: List[str] = field(default_factory=list)
    skipped_equivalent: List[str] = field(default_factory=list)
    blocking_errors: List[Dict[str, Any]] = field(default_factory=list)


def _is_real_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


class GraderMutationRobustnessAuditor:
    """Stdlib-only verifier mutation auditor for APEX-HERMES v10.

    Tests whether a verifier/grader actually discriminates against corrupted
    outputs (NaN, +Inf, zero-fill, sign-flip, 10x/0.1x scale drift, +25%
    perturbation, missing key, type-to-string) while passing the gold payload
    with exact boolean ``True``.
    """

    def __init__(
        self,
        required_keys: Optional[Sequence[str]] = None,
        numeric_keys: Optional[Sequence[str]] = None,
        treat_exception_as_kill: bool = True,
    ) -> None:
        self.required_keys = list(required_keys) if required_keys is not None else None
        self.numeric_keys = list(numeric_keys) if numeric_keys is not None else None
        self.treat_exception_as_kill = treat_exception_as_kill

    @staticmethod
    def _mutate_numeric(
        val: float, op: Callable[[float], float], skip_if_equal: bool = True
    ) -> Tuple[Optional[float], bool]:
        if math.isnan(val) or math.isinf(val):
            return None, False
        mutated = op(float(val))
        if skip_if_equal and not math.isnan(mutated) and mutated == float(val):
            return None, False
        return mutated, True

    def generate_mutants(
        self, gold_payload: Dict[str, Any]
    ) -> Tuple[List[MutantCase], List[str]]:
        if not isinstance(gold_payload, dict) or not gold_payload:
            raise ValueError("gold_payload must be a non-empty dict.")

        mutants: List[MutantCase] = []
        skipped: List[str] = []

        req_keys = (
            list(self.required_keys)
            if self.required_keys is not None
            else sorted(gold_payload.keys())
        )
        num_keys = (
            list(self.numeric_keys)
            if self.numeric_keys is not None
            else sorted(k for k, v in gold_payload.items() if _is_real_number(v))
        )

        for key in req_keys:
            if key not in gold_payload:
                continue
            p_missing = copy.deepcopy(gold_payload)
            del p_missing[key]
            mutants.append(MutantCase(f"missing_key:{key}", "missing_key", key, p_missing))
            p_type = copy.deepcopy(gold_payload)
            p_type[key] = "__CORRUPT_STRING__"
            mutants.append(MutantCase(f"type_to_str:{key}", "type_corruption", key, p_type))

        numeric_ops: List[Tuple[str, Callable[[float], float], bool]] = [
            ("nan_inject", lambda _: float("nan"), False),
            ("pos_inf_inject", lambda _: float("inf"), False),
            ("zero_fill", lambda _: 0.0, True),
            ("sign_flip", lambda x: -x, True),
            ("scale_10x", lambda x: x * 10.0, True),
            ("scale_0_1x", lambda x: x * 0.1, True),
            ("perturb_plus_25pct", lambda x: x * 1.25, True),
        ]
        for key in num_keys:
            val = gold_payload.get(key)
            if not _is_real_number(val):
                continue
            for op_name, op_fn, skip_eq in numeric_ops:
                mutated, valid = self._mutate_numeric(float(val), op_fn, skip_if_equal=skip_eq)
                if not valid:
                    skipped.append(f"{op_name}:{key}")
                    continue
                p_mut = copy.deepcopy(gold_payload)
                p_mut[key] = mutated
                mutants.append(MutantCase(f"{op_name}:{key}", op_name, key, p_mut))

        return mutants, skipped

    def audit(
        self,
        verifier_fn: Callable[[Dict[str, Any]], bool],
        gold_payload: Dict[str, Any],
        min_kill_rate: float = 1.0,
    ) -> GraderMutationAuditResult:
        errors: List[Dict[str, Any]] = []
        try:
            gold_res = verifier_fn(copy.deepcopy(gold_payload))
        except Exception:
            gold_res = False
        gold_passed = gold_res is True

        mutants, skipped = self.generate_mutants(gold_payload)
        if not gold_passed:
            errors.append({
                "code": "GRADER_MUTATION_WEAK_VERIFIER",
                "message": "Verifier rejected gold_payload (or returned non-bool True); cannot trust for Best-of-N.",
            })
            return GraderMutationAuditResult(
                passed=False,
                gold_passed=False,
                total_mutants=len(mutants),
                killed=0,
                kill_rate=0.0,
                surviving_mutants=[(m.name, m.mutation_type, m.target_key) for m in mutants],
                skipped_equivalent=skipped,
                blocking_errors=errors,
            )

        killed = 0
        survivors: List[Tuple[str, str, str]] = []
        exc_kills: List[str] = []

        for m in mutants:
            try:
                verdict = verifier_fn(copy.deepcopy(m.payload))
                is_killed = verdict is not True
            except Exception:
                is_killed = self.treat_exception_as_kill
                if is_killed:
                    exc_kills.append(m.name)

            if is_killed:
                killed += 1
            else:
                survivors.append((m.name, m.mutation_type, m.target_key))

        total = len(mutants)
        kill_rate = (killed / total) if total else 0.0
        gate_ok = total > 0 and kill_rate >= min_kill_rate
        if not gate_ok:
            errors.append({
                "code": "GRADER_MUTATION_WEAK_VERIFIER",
                "message": (
                    f"Verifier mutation kill_rate={kill_rate:.4f} ({killed}/{total}) < {min_kill_rate:.2f}; "
                    f"surviving={ [s[0] for s in survivors[:6]] }"
                ),
            })

        return GraderMutationAuditResult(
            passed=gate_ok,
            gold_passed=True,
            total_mutants=total,
            killed=killed,
            kill_rate=kill_rate,
            surviving_mutants=survivors,
            exception_kills=exc_kills,
            skipped_equivalent=skipped,
            blocking_errors=errors,
        )


# =============================================================================
# 4. Self-Tests (Verified Against IEEE 80 Annex B, FHWA GEC #5/#6, Mutation Suite)
# =============================================================================

def _run_selftests() -> None:
    # --- Test 1: IEEE Std 80-2013 Annex B Example B.1 (70m x 70m, no rods) ---
    b1 = IEEE80SubstationGroundingVerifier.verify_grounding_grid(
        rho=400.0, rho_s=2500.0, h_s=0.102, t_s=0.5,
        i_f=3180.0, s_f=0.6, d_f=1.0,
        l_x=70.0, l_y=70.0, d_spacing=7.0, h_depth=0.5, d_cond=0.01,
        n_rods=0, l_rod=0.0, rods_on_perimeter=False, body_kg=70,
        claimed_cs=0.7429, claimed_e_touch_v=840.55, claimed_rg_ohm=2.7757,
        claimed_em_v=1001.61, claimed_pass=False,
    )
    assert b1.passed, f"B.1 clean failed: {b1.blocking_errors}"
    assert abs(b1.c_s - 0.742857) < 1e-4
    assert abs(b1.e_touch_lim_v - 840.55) < 0.1
    assert abs(b1.r_g_ohm - 2.775694) < 1e-4
    assert abs(b1.e_m_v - 1001.61) < 0.1
    assert not b1.touch_pass and b1.step_pass

    # Example B.2 (20 x 7.5 m perimeter rods) -> PASS despite GPR > E_touch
    b2 = IEEE80SubstationGroundingVerifier.verify_grounding_grid(
        rho=400.0, rho_s=2500.0, h_s=0.102, t_s=0.5,
        i_f=3180.0, s_f=0.6, d_f=1.0,
        l_x=70.0, l_y=70.0, d_spacing=7.0, h_depth=0.5, d_cond=0.01,
        n_rods=20, l_rod=7.5, rods_on_perimeter=True, body_kg=70,
        claimed_rg_ohm=2.7526, claimed_em_v=749.06, claimed_es_v=549.11,
        claimed_pass=True,
    )
    assert b2.passed and b2.touch_pass and b2.step_pass and not b2.safe_by_gpr

    # Sabotage B.2: falsely fail because GPR > E_touch + swapped 6 vs 1.5
    b2_sab = IEEE80SubstationGroundingVerifier.verify_grounding_grid(
        rho=400.0, rho_s=2500.0, h_s=0.102, t_s=0.5,
        i_f=3180.0, s_f=0.6, d_f=1.0,
        l_x=70.0, l_y=70.0, d_spacing=7.0, h_depth=0.5, d_cond=0.01,
        n_rods=20, l_rod=7.5, rods_on_perimeter=True, body_kg=70,
        claimed_e_touch_v=2696.10, claimed_pass=False,
    )
    assert not b2_sab.passed and len(b2_sab.blocking_errors) == 2

    # --- Test 2: 1D Terzaghi Consolidation & Secondary Creep ---
    c1 = TerzaghiConsolidationAndCreepVerifier.verify_consolidation(
        h_0=10.0, e_0=0.90, c_c=0.30, c_r=0.05,
        sigma_0=1500.0, sigma_p=2000.0, delta_sigma=1000.0,
        c_v=0.20, u_pct=90.0, drainage="double",
        c_alpha=0.015, t1_creep=0.2902, t2_creep=10.0,
        claimed_sc=0.185894, claimed_t_u=106.0, claimed_ss=0.121365,
    )
    assert c1.passed and c1.regime == "OC_CASE_2", f"Consolidation clean failed: {c1.blocking_errors}"
    assert abs(c1.s_primary - 0.185894) < 1e-5
    assert abs(c1.t_u - 106.0) < 0.05
    assert abs(c1.s_secondary - 0.121365) < 1e-5

    # Sabotage: ln instead of log10 (2.3026x) + forgot double drainage (4.0x)
    c1_sab = TerzaghiConsolidationAndCreepVerifier.verify_consolidation(
        h_0=10.0, e_0=0.90, c_c=0.30, c_r=0.05,
        sigma_0=1500.0, sigma_p=2000.0, delta_sigma=1000.0,
        c_v=0.20, u_pct=90.0, drainage="double",
        claimed_sc=0.185894 * math.log(10.0), claimed_t_u=424.0,
    )
    assert not c1_sab.passed and len(c1_sab.blocking_errors) == 2

    # --- Test 3: GraderMutationRobustnessAuditor ---
    gold = {"e_m_v": 749.06, "r_g_ohm": 2.7526, "status": "PASS"}

    def strict_verifier(p: Dict[str, Any]) -> bool:
        if p.get("status") != "PASS":
            return False
        em = p.get("e_m_v")
        rg = p.get("r_g_ohm")
        if not (_is_real_number(em) and _is_real_number(rg)):
            return False
        if not (math.isfinite(em) and math.isfinite(rg)):
            return False
        return (abs(em - 749.06) <= 10.0) and (abs(rg - 2.7526) <= 0.1)

    def nan_blind_weak_verifier(p: Dict[str, Any]) -> bool:
        # Classic IEEE-754 NaN bypass: abs(nan - target) > tol is False!
        em = p.get("e_m_v", 749.06)
        if abs(em - 749.06) > 10.0:
            return False
        return True

    auditor = GraderMutationRobustnessAuditor()
    strict_res = auditor.audit(strict_verifier, gold, min_kill_rate=1.0)
    assert strict_res.passed and strict_res.kill_rate == 1.0 and strict_res.total_mutants == 20

    weak_res = auditor.audit(nan_blind_weak_verifier, gold, min_kill_rate=1.0)
    assert not weak_res.passed and weak_res.gold_passed and weak_res.kill_rate < 1.0
    surviving_names = {s[0] for s in weak_res.surviving_mutants}
    assert "nan_inject:e_m_v" in surviving_names

    print(
        f"WAVE 46 (v10.32) SELFTESTS PASSED "
        f"(IEEE80 B1 Em={b1.e_m_v:.2f}V / B2 Em={b2.e_m_v:.2f}V, "
        f"Terzaghi Sc={c1.s_primary:.4f}ft t90={c1.t_u:.1f}d Ss={c1.s_secondary:.4f}ft, "
        f"GraderMut strict={strict_res.killed}/{strict_res.total_mutants} weak={weak_res.killed}/{weak_res.total_mutants})"
    )


if __name__ == "__main__":
    _run_selftests()
