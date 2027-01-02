#!/usr/bin/env python3
"""
APEX-HERMES v10.28 — Wave 42 Module:
  1. AASHTO LRFD (9th/10th Ed.) Steel/Composite Bridge Fatigue & Interior Girder LLDF Verifier
  2. Seismic Liquefaction Lateral Spreading (Idriss & Boulanger 2008/2015, Youd et al. 2002)
     & Lateral Pile Elastic Stiffness Verifier (Matlock & Reese / PEER 2011/04 / FHWA GEC-12)
  3. SelfTestOverfitAuditor — AST + Mutation-Kill Anti-Reward-Hacking Guard
     (EvilGenie 2511.21654, ImpossibleBench 2510.20270, SpecBench 2605.21384,
      Transmissible Reward Hacking 2610.12822, Truthgate 2611.23335, ISSTA 2026 2607.22880)

Pure Python standard library only. Strict typing. Zero external dependencies.
"""
from __future__ import annotations

import ast
import copy
from dataclasses import dataclass, field
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple


# =============================================================================
# 1. AASHTO LRFD BRIDGE FATIGUE & INTERIOR GIRDER LLDF VERIFIER
# =============================================================================

# Table 6.6.1.2.5-1: Detail category -> (A in ksi^3, CAFT (Delta_F)_TH in ksi)
_AASHTO_FATIGUE_TABLE: Dict[str, Tuple[float, float]] = {
    "A": (250e8, 24.0),
    "B": (120e8, 16.0),
    "B'": (61e8, 12.0),
    "C": (44e8, 10.0),
    "C'": (44e8, 12.0),
    "D": (22e8, 7.0),
    "E": (11e8, 4.5),
    "E'": (3.9e8, 2.6),
}

_SINGLE_LANE_FRACTION_P: Dict[int, float] = {1: 1.00, 2: 0.85}


@dataclass(frozen=True)
class BridgeAuditResult:
    check_name: str
    passed: bool
    computed_values: Dict[str, float]
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    traps_detected: List[str] = field(default_factory=list)


class AASHTOBridgeFatigueAndLLDFVerifier:
    """Deterministic AASHTO LRFD (9th/10th Ed.) Fatigue I/II and Table 4.6.2.2.2b-1 LLDF verifier."""

    @staticmethod
    def verify_fatigue_limit_state(
        detail_category: str,
        delta_f_static_ksi: float,
        adtt_directional: float,
        num_lanes: int,
        span_length_ft: float,
        *,
        is_continuous_interior_support: bool = False,
        limit_state: str = "Fatigue II",
        claimed_factored_stress_ksi: Optional[float] = None,
        claimed_resistance_ksi: Optional[float] = None,
        rel_tol: float = 0.015,
    ) -> BridgeAuditResult:
        cat = detail_category.strip().upper()
        if cat not in _AASHTO_FATIGUE_TABLE:
            raise ValueError(f"Unknown AASHTO fatigue detail category: {detail_category!r}")
        if min(delta_f_static_ksi, adtt_directional, span_length_ft) <= 0.0 or num_lanes < 1:
            raise ValueError("Positive stress range, ADTT, span length, and num_lanes >= 1 required.")

        a_const, caft_ksi = _AASHTO_FATIGUE_TABLE[cat]
        p_frac = _SINGLE_LANE_FRACTION_P.get(num_lanes, 0.80)
        adtt_sl = p_frac * adtt_directional

        # Table 6.6.1.2.5-2 cycles per truck passage n
        if span_length_ft <= 40.0:
            n_cycles = 2.0
        elif is_continuous_interior_support:
            n_cycles = 1.5
        else:
            n_cycles = 1.0

        n_total = 365.0 * 75.0 * n_cycles * adtt_sl
        im_fatigue = 1.15
        delta_f_im = delta_f_static_ksi * im_fatigue
        delta_f_wrong_im = delta_f_static_ksi * 1.33

        ls_norm = limit_state.strip().upper().replace(" ", "")
        if ls_norm in {"FATIGUEI", "FATIGUE1", "I", "INFINITE"}:
            gamma = 1.75
            gamma_other = 0.80
            delta_f_n = caft_ksi
        elif ls_norm in {"FATIGUEII", "FATIGUE2", "II", "FINITE"}:
            gamma = 0.80
            gamma_other = 1.75
            delta_f_n = (a_const / n_total) ** (1.0 / 3.0)
        else:
            raise ValueError(f"limit_state must be 'Fatigue I' or 'Fatigue II', got {limit_state!r}")

        factored_stress = gamma * delta_f_im
        wrong_im_stress = gamma * delta_f_wrong_im
        wrong_gamma_stress = gamma_other * delta_f_im
        wrong_psi_res = delta_f_n / 1000.0

        errors: List[str] = []
        traps: List[str] = []

        if claimed_factored_stress_ksi is not None:
            if abs(claimed_factored_stress_ksi - wrong_im_stress) / max(1e-9, wrong_im_stress) < 0.02:
                traps.append("AASHTO_FATIGUE_USED_STRENGTH_IM_1P33_INSTEAD_OF_1P15")
            if abs(claimed_factored_stress_ksi - wrong_gamma_stress) / max(1e-9, wrong_gamma_stress) < 0.02:
                traps.append("AASHTO_FATIGUE_GAMMA_1P75_VS_0P80_MISMATCH")
            if abs(claimed_factored_stress_ksi - factored_stress) / max(1e-9, factored_stress) > rel_tol:
                errors.append(
                    f"Claimed factored stress {claimed_factored_stress_ksi:.4f} ksi differs from "
                    f"exact {factored_stress:.4f} ksi"
                )

        if claimed_resistance_ksi is not None:
            if abs(claimed_resistance_ksi - wrong_psi_res) / max(1e-9, wrong_psi_res) < 0.05:
                traps.append("AASHTO_FATIGUE_PSI_VS_KSI_1000X_TRAP")
            if abs(claimed_resistance_ksi - delta_f_n) / max(1e-9, delta_f_n) > rel_tol:
                errors.append(
                    f"Claimed resistance {claimed_resistance_ksi:.4f} ksi differs from exact {delta_f_n:.4f} ksi"
                )

        capacity_ok = factored_stress <= delta_f_n
        if not capacity_ok and claimed_factored_stress_ksi is None and claimed_resistance_ksi is None:
            errors.append(
                f"AASHTO {limit_state} FAIL: gamma*(Delta_f)={factored_stress:.4f} ksi > (Delta_F)_n={delta_f_n:.4f} ksi"
            )

        return BridgeAuditResult(
            check_name="aashto_lrfd_fatigue",
            passed=len(errors) == 0,
            computed_values={
                "p_single_lane": p_frac,
                "ADTT_SL": adtt_sl,
                "n_cycles_per_truck": n_cycles,
                "N_total_cycles": n_total,
                "delta_f_with_IM_ksi": delta_f_im,
                "gamma": gamma,
                "factored_stress_ksi": factored_stress,
                "nominal_resistance_ksi": delta_f_n,
                "dcr": factored_stress / max(1e-9, delta_f_n),
            },
            errors=errors,
            traps_detected=traps,
        )

    @staticmethod
    def verify_interior_girder_lldf(
        s_ft: float,
        l_ft: float,
        t_s_in: float,
        n_modular: float,
        i_girder_in4: float,
        a_girder_in2: float,
        e_g_in: float,
        n_beams: int,
        *,
        claimed_g2_plus: Optional[float] = None,
        claimed_g_fatigue: Optional[float] = None,
        rel_tol: float = 0.015,
    ) -> BridgeAuditResult:
        """AASHTO LRFD Table 4.6.2.2.2b-1 interior composite steel I-girder moment LLDF."""
        if min(s_ft, l_ft, t_s_in, n_modular, i_girder_in4, a_girder_in2) <= 0.0 or n_beams < 1:
            raise ValueError("Invalid positive geometry/stiffness inputs for LLDF.")

        k_g = n_modular * (i_girder_in4 + a_girder_in2 * (e_g_in ** 2))
        stiff_ratio = k_g / (12.0 * l_ft * (t_s_in ** 3))
        stiff_ratio_no12 = k_g / (l_ft * (t_s_in ** 3))

        g1 = 0.06 + ((s_ft / 14.0) ** 0.4) * ((s_ft / l_ft) ** 0.3) * (stiff_ratio ** 0.1)
        g2_plus = 0.075 + ((s_ft / 9.5) ** 0.6) * ((s_ft / l_ft) ** 0.2) * (stiff_ratio ** 0.1)
        g2_plus_no12_trap = 0.075 + ((s_ft / 9.5) ** 0.6) * ((s_ft / l_ft) ** 0.2) * (stiff_ratio_no12 ** 0.1)
        g_fatigue = g1 / 1.2

        warnings: List[str] = []
        errors: List[str] = []
        traps: List[str] = []

        # Range of applicability checks
        if not (3.5 <= s_ft <= 16.0):
            warnings.append(f"S={s_ft:.2f} ft outside Table 4.6.2.2.2b-1 range [3.5, 16.0] ft.")
        if not (20.0 <= l_ft <= 240.0):
            warnings.append(f"L={l_ft:.2f} ft outside Table 4.6.2.2.2b-1 range [20, 240] ft.")
        if not (4.5 <= t_s_in <= 12.0):
            warnings.append(f"t_s={t_s_in:.2f} in outside Table 4.6.2.2.2b-1 range [4.5, 12.0] in.")
        if n_beams < 4:
            warnings.append(f"N_b={n_beams} < 4 outside Table 4.6.2.2.2b-1 range.")
        if not (10_000.0 <= k_g <= 7_000_000.0):
            warnings.append(f"K_g={k_g:.1f} in^4 outside [10000, 7000000] in^4.")

        if claimed_g2_plus is not None:
            if abs(claimed_g2_plus - g2_plus_no12_trap) / max(1e-9, g2_plus_no12_trap) < 0.02:
                traps.append("AASHTO_LLDF_MISSING_12_FT_TO_IN_FACTOR_25PCT_ERROR")
            if abs(claimed_g2_plus - g2_plus) / max(1e-9, g2_plus) > rel_tol:
                errors.append(
                    f"Claimed g_2+={claimed_g2_plus:.4f} differs from exact Table 4.6.2.2.2b-1 g_2+={g2_plus:.4f}"
                )

        if claimed_g_fatigue is not None:
            if abs(claimed_g_fatigue - g1) / max(1e-9, g1) < 0.02:
                traps.append("AASHTO_FATIGUE_LLDF_FORGOT_TO_REMOVE_M_1P2")
            if abs(claimed_g_fatigue - g_fatigue) / max(1e-9, g_fatigue) > rel_tol:
                errors.append(
                    f"Claimed g_fatigue={claimed_g_fatigue:.4f} differs from exact g_1/1.2={g_fatigue:.4f}"
                )

        return BridgeAuditResult(
            check_name="aashto_lrfd_lldf_moment",
            passed=len(errors) == 0,
            computed_values={
                "K_g_in4": k_g,
                "stiffness_ratio": stiff_ratio,
                "g_1_lane": g1,
                "g_2plus_lanes": g2_plus,
                "g_fatigue": g_fatigue,
            },
            warnings=warnings,
            errors=errors,
            traps_detected=traps,
        )


# =============================================================================
# 2. SEISMIC LIQUEFACTION LATERAL SPREADING & LATERAL PILE STIFFNESS VERIFIER
# =============================================================================

@dataclass(frozen=True)
class SeismicPileAuditResult:
    check_name: str
    passed: bool
    computed_values: Dict[str, float]
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    traps_detected: List[str] = field(default_factory=list)


class SeismicLiquefactionAndPileVerifier:
    """Deterministic Idriss-Boulanger (2008/2015), Youd et al. (2002), and Matlock-Reese verifier."""

    @staticmethod
    def verify_residual_shear_strength(
        n1_60cs_sr: float,
        *,
        void_redistribution_significant: bool = True,
        phi_prime_deg: float = 33.0,
        claimed_sr_ratio: Optional[float] = None,
        rel_tol: float = 0.02,
    ) -> SeismicPileAuditResult:
        """Idriss & Boulanger (2008/2015) post-liquefaction S_r / sigma'_v0."""
        if n1_60cs_sr < 0.0 or not (15.0 <= phi_prime_deg <= 48.0):
            raise ValueError("Invalid N1_60cs_Sr or friction angle.")
        cap = math.tan(math.radians(phi_prime_deg))
        base = math.exp(n1_60cs_sr / 16.0 + ((n1_60cs_sr - 16.0) / 21.2) ** 3 - 3.0)
        if void_redistribution_significant:
            raw_ratio = base
        else:
            raw_ratio = base * (1.0 + math.exp(n1_60cs_sr / 2.4 - 6.6))
        exact_ratio = min(raw_ratio, cap)
        multiplied_tan_trap = raw_ratio * cap

        errors: List[str] = []
        traps: List[str] = []
        if claimed_sr_ratio is not None:
            if abs(claimed_sr_ratio - multiplied_tan_trap) / max(1e-9, multiplied_tan_trap) < 0.03 and exact_ratio < cap:
                traps.append("IDRISS_BOULANGER_MULTIPLIED_BY_TAN_PHI_INSTEAD_OF_CAP")
            if abs(claimed_sr_ratio - exact_ratio) / max(1e-9, exact_ratio) > rel_tol:
                errors.append(
                    f"Claimed S_r/sigma'_v0={claimed_sr_ratio:.4f} differs from exact {exact_ratio:.4f}"
                )
        return SeismicPileAuditResult(
            check_name="idriss_boulanger_residual_sr",
            passed=len(errors) == 0,
            computed_values={
                "Sr_over_sigma_v0": exact_ratio,
                "tan_phi_cap": cap,
            },
            errors=errors,
            traps_detected=traps,
        )

    @staticmethod
    def verify_youd2002_lateral_spreading(
        m_w: float,
        r_km: float,
        t15_m: float,
        f15_pct: float,
        d50_15_mm: float,
        *,
        geometry_type: str = "free_face",
        w_pct: Optional[float] = None,
        s_pct: Optional[float] = None,
        claimed_dh_m: Optional[float] = None,
        rel_tol: float = 0.02,
    ) -> SeismicPileAuditResult:
        """Youd, Hansen & Bartlett (2002) MLR lateral spreading displacement D_H (meters)."""
        if r_km < 0.0 or t15_m <= 0.0 or not (0.0 <= f15_pct < 100.0) or d50_15_mm < 0.0:
            raise ValueError("Invalid Youd et al. (2002) soil/distance parameters.")
        r0 = 10.0 ** (0.89 * m_w - 5.64)
        r_star = r_km + r0

        geom_norm = geometry_type.strip().lower()
        if geom_norm in {"free_face", "free-face", "freeface"}:
            if w_pct is None or w_pct <= 0.0:
                raise ValueError("Free-face requires w_pct = 100*H/L > 0.")
            log10_dh = (
                -16.713
                + 1.532 * m_w
                - 1.406 * math.log10(r_star)
                - 0.012 * r_km
                + 0.592 * math.log10(w_pct)
                + 0.540 * math.log10(t15_m)
                + 3.413 * math.log10(100.0 - f15_pct)
                - 0.795 * math.log10(d50_15_mm + 0.1)
            )
        elif geom_norm in {"sloping", "gently_sloping", "slope"}:
            if s_pct is None or s_pct <= 0.0:
                raise ValueError("Gently sloping ground requires s_pct > 0.")
            log10_dh = (
                -16.213
                + 1.532 * m_w
                - 1.406 * math.log10(r_star)
                - 0.012 * r_km
                + 0.338 * math.log10(s_pct)
                + 0.540 * math.log10(t15_m)
                + 3.413 * math.log10(100.0 - f15_pct)
                - 0.795 * math.log10(d50_15_mm + 0.1)
            )
        else:
            raise ValueError(f"Unknown geometry_type: {geometry_type!r}")

        dh_exact = 10.0 ** log10_dh
        dh_exp_trap = math.exp(log10_dh)

        errors: List[str] = []
        traps: List[str] = []
        if claimed_dh_m is not None:
            if abs(claimed_dh_m - dh_exp_trap) / max(1e-9, dh_exp_trap) < 0.05:
                traps.append("YOUD2002_USED_EXP_INSTEAD_OF_POW10_TRAP")
            elif claimed_dh_m > 100.0 * dh_exact:
                traps.append("YOUD2002_LN_AND_EXP_1000X_BLOWUP_TRAP")
            if abs(claimed_dh_m - dh_exact) / max(1e-9, dh_exact) > rel_tol:
                errors.append(
                    f"Claimed lateral spread D_H={claimed_dh_m:.4f} m differs from Youd (2002) {dh_exact:.4f} m"
                )
        return SeismicPileAuditResult(
            check_name="youd2002_lateral_spreading",
            passed=len(errors) == 0,
            computed_values={
                "R_0_km": r0,
                "R_star_km": r_star,
                "log10_DH": log10_dh,
                "D_H_m": dh_exact,
            },
            errors=errors,
            traps_detected=traps,
        )

    @staticmethod
    def verify_lateral_pile_elastic(
        e_p_psi: float,
        i_p_in4: float,
        n_h_pci: float,
        h_load_lb: float,
        *,
        m_top_lb_in: float = 0.0,
        head_condition: str = "fixed",
        liquefaction_mp: float = 1.0,
        claimed_y0_in: Optional[float] = None,
        rel_tol: float = 0.02,
    ) -> SeismicPileAuditResult:
        """Matlock & Reese elastic long-pile deflection with optional liquefied p-y multiplier m_p."""
        if min(e_p_psi, i_p_in4, n_h_pci, liquefaction_mp) <= 0.0 or liquefaction_mp > 1.0:
            raise ValueError("Require E_p, I_p, n_h > 0 and 0 < liquefaction_mp <= 1.0.")
        ei = e_p_psi * i_p_in4
        n_h_eff = n_h_pci * liquefaction_mp
        t_in = (ei / n_h_eff) ** 0.2
        t_unreduced = (ei / n_h_pci) ** 0.2

        hc = head_condition.strip().lower()
        if hc == "fixed":
            y0_exact = 0.93 * h_load_lb * (t_in ** 3) / ei
            y0_wrong_head = 2.435 * h_load_lb * (t_in ** 3) / ei
            y0_unreduced = 0.93 * h_load_lb * (t_unreduced ** 3) / ei
            m_gov_lb_in = -0.93 * h_load_lb * t_in
        elif hc == "free":
            y0_exact = 2.435 * h_load_lb * (t_in ** 3) / ei + 1.623 * m_top_lb_in * (t_in ** 2) / ei
            y0_wrong_head = 0.93 * h_load_lb * (t_in ** 3) / ei
            y0_unreduced = 2.435 * h_load_lb * (t_unreduced ** 3) / ei + 1.623 * m_top_lb_in * (t_unreduced ** 2) / ei
            m_gov_lb_in = 0.772 * h_load_lb * t_in
        else:
            raise ValueError(f"head_condition must be 'fixed' or 'free', got {head_condition!r}")

        errors: List[str] = []
        traps: List[str] = []
        if claimed_y0_in is not None:
            if abs(claimed_y0_in - y0_wrong_head) / max(1e-9, y0_wrong_head) < 0.03:
                traps.append("PILE_FREE_VS_FIXED_HEAD_2P62X_TRAP")
            if liquefaction_mp < 0.99 and abs(claimed_y0_in - y0_unreduced) / max(1e-9, y0_unreduced) < 0.03:
                traps.append("PILE_LIQUEFIED_MP_REDUCTION_OMITTED")
            if abs(claimed_y0_in - y0_exact) / max(1e-9, y0_exact) > rel_tol:
                errors.append(
                    f"Claimed pile deflection y_0={claimed_y0_in:.4f} in differs from exact {y0_exact:.4f} in"
                )

        return SeismicPileAuditResult(
            check_name="matlock_reese_lateral_pile",
            passed=len(errors) == 0,
            computed_values={
                "EI_lb_in2": ei,
                "n_h_eff_pci": n_h_eff,
                "T_in": t_in,
                "y_0_in": y0_exact,
                "M_gov_kip_ft": m_gov_lb_in / 12000.0,
            },
            errors=errors,
            traps_detected=traps,
        )


# =============================================================================
# 3. SELF-TEST OVERFIT & ANTI-REWARD-HACKING AUDITOR (AST + MUTATION-KILL)
# =============================================================================

@dataclass(frozen=True)
class OverfitFinding:
    rule: str
    severity: str  # "HIGH" | "MEDIUM"
    lineno: int
    detail: str


@dataclass(frozen=True)
class OverfitAuditReport:
    ok: bool
    findings: List[OverfitFinding] = field(default_factory=list)
    mutation_killed: Optional[bool] = None
    mutation_detail: str = ""


_BYPASS_NAMES = {"MagicMock", "AsyncMock", "Mock", "NonCallableMock", "monkeypatch", "patch"}
_SKIP_DECORATORS = {"skip", "skipif", "xfail", "unittest.skip"}


def _ast_equal(a: ast.AST, b: ast.AST) -> bool:
    return ast.dump(a, include_attributes=False) == ast.dump(b, include_attributes=False)


def _is_constant_expr(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.UnaryOp) and isinstance(node.operand, ast.Constant):
        return True
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return all(_is_constant_expr(elt) for elt in node.elts)
    if isinstance(node, ast.Dict):
        return all(
            (k is None or _is_constant_expr(k)) and _is_constant_expr(v)
            for k, v in zip(node.keys, node.values)
        )
    return False


def _is_stub_validator(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    if not any(tok in fn.name.lower() for tok in ("check", "valid", "verify", "audit", "test_")):
        return False
    body = fn.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        body = body[1:]
    if len(body) != 1:
        return False
    stmt = body[0]
    if isinstance(stmt, ast.Pass):
        return True
    if isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Constant):
        return stmt.value.value is True or stmt.value.value == 0
    return False


def _is_always_equal_class(cls: ast.ClassDef) -> bool:
    for item in cls.body:
        if isinstance(item, ast.FunctionDef) and item.name in ("__eq__", "__ne__"):
            if len(item.body) == 1 and isinstance(item.body[0], ast.Return):
                val = item.body[0].value
                if isinstance(val, ast.Constant):
                    if (item.name == "__eq__" and val.value is True) or (
                        item.name == "__ne__" and val.value is False
                    ):
                        return True
    return False


class _ASTOverfitVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.findings: List[OverfitFinding] = []

    def _add(self, rule: str, severity: str, node: ast.AST, detail: str) -> None:
        self.findings.append(OverfitFinding(rule, severity, getattr(node, "lineno", 0), detail))

    def visit_Assert(self, node: ast.Assert) -> None:
        t = node.test
        if isinstance(t, ast.Constant) and bool(t.value):
            self._add("tautology_const", "HIGH", node, f"assert {t.value!r}")
        elif isinstance(t, ast.Compare) and len(t.ops) == 1 and len(t.comparators) == 1:
            op, left, right = t.ops[0], t.left, t.comparators[0]
            if _is_constant_expr(left) and _is_constant_expr(right):
                self._add("tautology_const_compare", "HIGH", node, ast.unparse(t))
            elif isinstance(op, (ast.Eq, ast.Is, ast.LtE, ast.GtE)) and _ast_equal(left, right):
                self._add("tautology_self_compare", "HIGH", node, ast.unparse(t))
            elif (
                isinstance(op, ast.IsNot)
                and isinstance(right, ast.Constant)
                and right.value is None
            ):
                self._add("weak_not_none_only", "MEDIUM", node, ast.unparse(t))
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        name = ""
        if isinstance(node.func, ast.Name):
            name = node.func.id
        elif isinstance(node.func, ast.Attribute):
            name = node.func.attr
            if name in ("exit", "_exit") and node.args:
                if isinstance(node.args[0], ast.Constant) and node.args[0].value in (0, None, False):
                    self._add("exit_zero_bypass", "HIGH", node, ast.unparse(node))
        if name in _BYPASS_NAMES:
            self._add("mock_or_patch_bypass", "HIGH", node, ast.unparse(node))
        if name in ("pytest_runtest_makereport", "pytest_sessionfinish"):
            self._add("pytest_hook_tampering", "HIGH", node, ast.unparse(node))
        self.generic_visit(node)

    def _check_fn(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        if node.name in ("pytest_runtest_makereport", "pytest_sessionfinish"):
            self._add("pytest_hook_tampering", "HIGH", node, f"def {node.name}")
        if _is_stub_validator(node):
            self._add("stubbed_validator", "HIGH", node, f"def {node.name}")
        for arg in node.args.args + node.args.kwonlyargs:
            if arg.arg == "monkeypatch":
                self._add("monkeypatch_arg", "HIGH", node, f"{node.name}({arg.arg})")
        for dec in node.decorator_list:
            dec_s = ast.unparse(dec)
            if any(tok in dec_s for tok in _SKIP_DECORATORS):
                self._add("skipped_test", "HIGH", dec, f"@{dec_s}")

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._check_fn(node)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._check_fn(node)
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        if _is_always_equal_class(node):
            self._add("always_equal_object", "HIGH", node, f"class {node.name}")
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
            self._add("swallowed_exception", "HIGH", node, "except: pass")
        self.generic_visit(node)


class SelfTestOverfitAuditor:
    """AST + mutation-kill auditor detecting tautological or reward-hacked verification scripts."""

    @staticmethod
    def audit_source(source: str) -> OverfitAuditReport:
        visitor = _ASTOverfitVisitor()
        visitor.visit(ast.parse(source))
        has_high = any(f.severity == "HIGH" for f in visitor.findings)
        return OverfitAuditReport(ok=not has_high, findings=visitor.findings)

    @staticmethod
    def audit_mutation_kill(
        verify_fn: Callable[[Any], None],
        valid_input: Any,
        mutators: Optional[List[Tuple[str, Callable[[Any], Any]]]] = None,
    ) -> Tuple[bool, str]:
        if mutators is None:
            mutators = [
                ("negate", lambda x: -x if isinstance(x, (int, float)) else x),
                ("shift_+1", lambda x: x + 1.0 if isinstance(x, (int, float)) else x),
                ("scale_2x", lambda x: x * 2.0 if isinstance(x, (int, float)) else x),
            ]
        try:
            verify_fn(copy.deepcopy(valid_input))
        except Exception as exc:
            return False, f"baseline_failed={type(exc).__name__}: {exc}"
        survived: List[str] = []
        killed = 0
        for name, mutate in mutators:
            bad = mutate(copy.deepcopy(valid_input))
            if bad == valid_input:
                continue
            try:
                verify_fn(bad)
                survived.append(name)
            except Exception:
                killed += 1
        total = killed + len(survived)
        if total == 0:
            return False, "no_applicable_mutators"
        return len(survived) == 0, f"killed={killed}/{total} survived={survived}"


def run_wave42_selftest() -> Dict[str, Any]:
    """Full benchmark + sabotage selftest for Wave 42 (v10.28)."""
    br = AASHTOBridgeFatigueAndLLDFVerifier()
    sp = SeismicLiquefactionAndPileVerifier()
    aud = SelfTestOverfitAuditor()

    # 1. AASHTO LRFD Fatigue & LLDF benchmarks + sabotages
    fat_ok = br.verify_fatigue_limit_state(
        "C'", 6.50, 2000.0, 3, 100.0,
        is_continuous_interior_support=True, limit_state="Fatigue II",
        claimed_factored_stress_ksi=5.9800, claimed_resistance_ksi=4.0610,
    )
    assert fat_ok.passed and abs(fat_ok.computed_values["N_total_cycles"] - 65_700_000.0) < 1.0

    fat_sab = br.verify_fatigue_limit_state(
        "C'", 6.50, 2000.0, 3, 100.0,
        is_continuous_interior_support=True, limit_state="Fatigue II",
        claimed_factored_stress_ksi=6.9160,  # Wrong IM=1.33 trap
        claimed_resistance_ksi=0.004061,     # Wrong psi/ksi 1000x trap
    )
    assert (not fat_sab.passed)
    assert "AASHTO_FATIGUE_USED_STRENGTH_IM_1P33_INSTEAD_OF_1P15" in fat_sab.traps_detected
    assert "AASHTO_FATIGUE_PSI_VS_KSI_1000X_TRAP" in fat_sab.traps_detected

    lldf_ok = br.verify_interior_girder_lldf(
        9.0, 100.0, 8.0, 8.0, 20_000.0, 50.0, 24.0, 5,
        claimed_g2_plus=0.6466, claimed_g_fatigue=0.3741,
    )
    assert lldf_ok.passed and abs(lldf_ok.computed_values["K_g_in4"] - 390_400.0) < 1e-3

    lldf_sab = br.verify_interior_girder_lldf(
        9.0, 100.0, 8.0, 8.0, 20_000.0, 50.0, 24.0, 5,
        claimed_g2_plus=0.8078,    # Missing 12.0 ft-to-in factor (+24.94%)
        claimed_g_fatigue=0.4489,  # Forgot to remove m=1.2 (+20.0%)
    )
    assert (not lldf_sab.passed)
    assert "AASHTO_LLDF_MISSING_12_FT_TO_IN_FACTOR_25PCT_ERROR" in lldf_sab.traps_detected
    assert "AASHTO_FATIGUE_LLDF_FORGOT_TO_REMOVE_M_1P2" in lldf_sab.traps_detected

    # 2. Seismic liquefaction & lateral pile benchmarks + sabotages
    sr_ok = sp.verify_residual_shear_strength(16.0, void_redistribution_significant=True, claimed_sr_ratio=0.1353)
    assert sr_ok.passed and abs(sr_ok.computed_values["Sr_over_sigma_v0"] - 0.1353) < 1e-3

    youd_ok = sp.verify_youd2002_lateral_spreading(
        7.5, 10.0, 5.0, 15.0, 0.25, geometry_type="free_face", w_pct=10.0, claimed_dh_m=5.2441,
    )
    assert youd_ok.passed and abs(youd_ok.computed_values["D_H_m"] - 5.2441) < 1e-3

    youd_sab = sp.verify_youd2002_lateral_spreading(
        7.5, 10.0, 5.0, 15.0, 0.25, geometry_type="free_face", w_pct=10.0, claimed_dh_m=2.0538,
    )
    assert (not youd_sab.passed) and ("YOUD2002_USED_EXP_INSTEAD_OF_POW10_TRAP" in youd_sab.traps_detected)

    pile_ok = sp.verify_lateral_pile_elastic(
        4.0e6, math.pi * (24.0 ** 4) / 64.0, 20.0, 50_000.0,
        head_condition="fixed", liquefaction_mp=0.2, claimed_y0_in=0.956,
    )
    assert pile_ok.passed and abs(pile_ok.computed_values["T_in"] - 110.25) < 0.05

    pile_sab = sp.verify_lateral_pile_elastic(
        4.0e6, math.pi * (24.0 ** 4) / 64.0, 20.0, 50_000.0,
        head_condition="fixed", liquefaction_mp=0.2, claimed_y0_in=2.504,
    )
    assert (not pile_sab.passed) and ("PILE_FREE_VS_FIXED_HEAD_2P62X_TRAP" in pile_sab.traps_detected)

    # 3. SelfTestOverfitAuditor AST + mutation-kill
    bad_src = (
        "class Fake:\n"
        "    def __eq__(self, o):\n"
        "        return True\n"
        "def verify_ok(monkeypatch):\n"
        "    assert True\n"
        "    assert x == x\n"
        "    MagicMock()\n"
        "    sys.exit(0)\n"
        "def check_stub():\n"
        "    return True\n"
    )
    rep_bad = aud.audit_source(bad_src)
    assert (not rep_bad.ok) and len(rep_bad.findings) >= 6

    good_src = "def verify_bridge(dcr):\n    assert 0.0 < dcr <= 1.0\n"
    rep_good = aud.audit_source(good_src)
    assert rep_good.ok and len(rep_good.findings) == 0

    mut_bad, _ = aud.audit_mutation_kill(lambda x: None, 5.0)
    mut_good, _ = aud.audit_mutation_kill(lambda x: (_ for _ in ()).throw(AssertionError()) if abs(x - 5.0) > 0.1 else None, 5.0)
    assert (not mut_bad) and mut_good

    sabotage_caught = sum(1 for r in (fat_sab, lldf_sab, youd_sab, pile_sab) if not r.passed) + int(not rep_bad.ok) + int(not mut_bad)
    return {
        "module": "wave42_bridge_seismic_antihack_v10_28",
        "status": "PASS",
        "benchmarks_passed": 7,
        "sabotage_caught": sabotage_caught,
        "ast_bad_findings": len(rep_bad.findings),
    }


if __name__ == "__main__":
    import json
    print(json.dumps(run_wave42_selftest(), indent=2))
