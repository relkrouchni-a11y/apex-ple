#!/usr/bin/env python3
"""
APEX-HERMES v10.40 — Wave 54: Chemical Process Engineering (Rachford-Rice Flash VLE,
Fenske Minimum Stages, Arrhenius Kinetics, CSTR vs PFR), Electromagnetics & RF Link Budget
(Reflection Gamma, VSWR, Return/Mismatch Loss, Lossless Z_in, Skin Depth, Friis FSPL),
and Anti-Sycophancy Selective Independent Critic Gate for Gemini 4 Neon.

Pure Python standard library (zero external dependencies).

Verified Non-Kaggle Sources (Wave 54 — 2026-12-26):
1. Chemical Process Engineering & Flash VLE:
   - Engineering LibreTexts / Penn State 17.3 (VLE Algorithms); MIT OCW 10.213 & 10.37 Lec 9
   - Fogler 5e Ch. 17; NIST CODATA 2022 (R = 8.314462618 J/(mol*K)); Fenske & Rachford-Rice references
2. Electromagnetics, Transmission Lines & RF Link Budget:
   - Engineering LibreTexts Zahn Sec. 8.4; ITU-R P.525-5 (11/2024); Microwaves101; NDE-Ed.org; SiberSci; rftools.io
3. Selective Independent Critics & Anti-Sycophancy Multi-Agent Literature (2025-2026 arXiv):
   - Inter-Agent Sycophancy (2509.23055), AgentDebug (2509.25370), ColMAD (2510.20963),
     PARROT (2511.17220), CAUSALT3 / Regulated Causal Anchoring (2601.08258), CSO (2602.03412),
     Debate Collapse Uncertainty (2602.07186), MAS Error Cascades (2603.04474), Stance Flips (2606.00820),
     Cost-Stratified Thresholding (2606.15841), Delayed Verification Stability (2606.27409),
     Rosetta Independent Critics (2609.19376), Residual-Stream Dissent (2610.02702),
     EMFA (2610.11600), Multi-Agent Comm Failures (2610.32060), SafeCache (2611.10418).
"""
from __future__ import annotations

import cmath
import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple


# ============================================================================
# 1. Chemical Process Engineering, Flash VLE & Reaction Kinetics Verifier
# ============================================================================


@dataclass
class ProcessEngineeringAuditResult:
    passed: bool
    violations: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)


class ProcessEngineeringVLEVerifier:
    """Deterministic verifier for Rachford-Rice isothermal flash VLE, Fenske stages, Arrhenius & CSTR/PFR."""

    R_GAS_J_MOL_K = 8.314462618  # Exact 2022 CODATA

    def verify_rachford_rice_flash(
        self,
        *,
        z: Sequence[float],
        k_vals: Sequence[float],
        reported_beta: Optional[float] = None,
        reported_x: Optional[Sequence[float]] = None,
        reported_y: Optional[Sequence[float]] = None,
        rel_tol: float = 0.02,
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        if len(z) != len(k_vals) or not z:
            return ["FLASH_INVALID_INPUTS: non-empty matching z and K arrays required"], {}
        zf = [float(v) for v in z]
        kf = [float(v) for v in k_vals]
        if abs(sum(zf) - 1.0) > 1e-4 or any(v < 0.0 for v in zf) or any(v <= 0.0 for v in kf):
            return ["FLASH_INVALID_FEED: sum(z_i) must be 1.0 with z_i >= 0 and K_i > 0"], {}

        bubble_sum = sum(zi * ki for zi, ki in zip(zf, kf))
        dew_sum = sum(zi / ki for zi, ki in zip(zf, kf))

        if bubble_sum <= 1.0 + 1e-12:
            regime = "subcooled_or_saturated_liquid"
            beta = 0.0
            x_exact = list(zf)
            y_exact = [ki * xi for ki, xi in zip(kf, x_exact)]
        elif dew_sum <= 1.0 + 1e-12:
            regime = "superheated_or_saturated_vapor"
            beta = 1.0
            y_exact = list(zf)
            x_exact = [yi / ki for ki, yi in zip(kf, y_exact)]
        else:
            regime = "two_phase"
            k_max = max(kf)
            k_min = min(kf)
            beta_min = max(0.0, 1.0 / (1.0 - k_max) + 1e-12)
            beta_max = min(1.0, 1.0 / (1.0 - k_min) - 1e-12)

            def _rr(b: float) -> Tuple[float, float]:
                f_val = 0.0
                df_val = 0.0
                for zi, ki in zip(zf, kf):
                    km1 = ki - 1.0
                    den = 1.0 + b * km1
                    f_val += zi * km1 / den
                    df_val -= zi * (km1 * km1) / (den * den)
                return f_val, df_val

            lo, hi = beta_min, beta_max
            b = 0.5 * (lo + hi)
            for _ in range(80):
                fv, dfv = _rr(b)
                if abs(fv) < 1e-13:
                    break
                if fv > 0.0:
                    lo = b
                else:
                    hi = b
                b_new = b - fv / dfv if abs(dfv) > 1e-15 else 0.5 * (lo + hi)
                if not (lo < b_new < hi):
                    b_new = 0.5 * (lo + hi)
                b = b_new
            beta = b
            x_exact = [zi / (1.0 + beta * (ki - 1.0)) for zi, ki in zip(zf, kf)]
            y_exact = [ki * xi for ki, xi in zip(kf, x_exact)]

        metrics = {
            "regime": regime,
            "bubble_sum": bubble_sum,
            "dew_sum": dew_sum,
            "beta_exact": beta,
            "x_exact": x_exact,
            "y_exact": y_exact,
        }

        if reported_beta is not None:
            rb = float(reported_beta)
            if regime != "two_phase" and 0.01 < rb < 0.99:
                violations.append(
                    f"RACHFORD_RICE_SINGLE_PHASE_TRAP: feed is {regime} "
                    f"(sum zK={bubble_sum:.3f}, sum z/K={dew_sum:.3f}), exact beta={beta:.1f} "
                    f"but reported two-phase beta={rb:.4f}"
                )
            elif abs(rb - beta) > max(0.01, rel_tol * max(abs(beta), 0.1)):
                violations.append(f"RACHFORD_RICE_BETA_MISMATCH: reported beta={rb:.4f} vs exact {beta:.4f}")

        if reported_x is not None:
            sx = sum(float(v) for v in reported_x)
            if abs(sx - 1.0) > 0.01 or any(float(v) < -1e-6 for v in reported_x):
                violations.append(f"FLASH_LIQUID_CLOSURE_FAIL: sum(x_i)={sx:.4f} != 1.0 or negative mole fraction")
        if reported_y is not None:
            sy = sum(float(v) for v in reported_y)
            if abs(sy - 1.0) > 0.01 or any(float(v) < -1e-6 for v in reported_y):
                violations.append(f"FLASH_VAPOR_CLOSURE_FAIL: sum(y_i)={sy:.4f} != 1.0 or negative mole fraction")

        return violations, metrics

    def verify_arrhenius_and_reactor(
        self,
        *,
        a_preexp: float,
        ea_kj_mol: float,
        temp_c: float,
        tau_s: Optional[float] = None,
        reported: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.03,
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        rep = reported or {}
        t_k = temp_c + 273.15
        if t_k <= 0.0 or a_preexp <= 0.0 or ea_kj_mol < 0.0:
            return ["ARRHENIUS_INVALID_INPUTS: T_K > 0, A > 0, Ea >= 0 required"], {}

        ea_j = ea_kj_mol * 1000.0
        k_exact = a_preexp * math.exp(-ea_j / (self.R_GAS_J_MOL_K * t_k))
        k_kj_trap = a_preexp * math.exp(-ea_kj_mol / (self.R_GAS_J_MOL_K * t_k))
        k_celsius_trap = (
            a_preexp * math.exp(-ea_j / (self.R_GAS_J_MOL_K * temp_c)) if temp_c > 0.0 else 0.0
        )

        metrics: Dict[str, Any] = {"temp_k": t_k, "k_exact": k_exact}
        if tau_s is not None and tau_s > 0.0:
            da = k_exact * tau_s
            x_cstr = da / (1.0 + da)
            x_pfr = 1.0 - math.exp(-da)
            metrics.update({"damkohler": da, "x_cstr": x_cstr, "x_pfr": x_pfr})

        if "k" in rep:
            rk = float(rep["k"])
            if abs(rk - k_exact) / max(k_exact, 1e-30) > rel_tol:
                if abs(rk - k_kj_trap) / max(k_kj_trap, 1e-30) < 0.05:
                    violations.append(
                        f"ARRHENIUS_KJ_VS_J_TRAP: reported k={rk:.4g} omitted *1000 on Ea={ea_kj_mol} kJ/mol "
                        f"(exact k={k_exact:.4g})"
                    )
                elif k_celsius_trap > 0.0 and abs(rk - k_celsius_trap) / max(k_celsius_trap, 1e-30) < 0.05:
                    violations.append(
                        f"ARRHENIUS_CELSIUS_VS_KELVIN_TRAP: reported k={rk:.4g} used T={temp_c} C instead of "
                        f"T={t_k:.2f} K (exact k={k_exact:.4g})"
                    )
                else:
                    violations.append(f"ARRHENIUS_K_MISMATCH: reported k={rk:.4g} vs exact {k_exact:.4g}")

        if "x_cstr" in rep and "x_pfr" in rep:
            if float(rep["x_cstr"]) > float(rep["x_pfr"]) + 1e-6:
                violations.append(
                    f"CSTR_EXCEEDS_PFR_POSITIVE_ORDER_TRAP: reported X_CSTR={rep['x_cstr']:.4f} > "
                    f"X_PFR={rep['x_pfr']:.4f} (impossible for positive-order isothermal kinetics)"
                )
        return violations, metrics

    def verify_fenske_min_stages(
        self,
        *,
        alpha: float,
        x_d: float,
        x_b: float,
        reported_n_min: Optional[float] = None,
        rel_tol: float = 0.03,
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        if alpha <= 1.0 or not (0.0 < x_b < x_d < 1.0):
            return ["FENSKE_INVALID_INPUTS: alpha > 1 and 0 < x_b < x_d < 1 required"], {}
        sep_factor = (x_d / (1.0 - x_d)) * ((1.0 - x_b) / x_b)
        n_min = math.log(sep_factor) / math.log(alpha)
        metrics = {"sep_factor": sep_factor, "n_min_incl_reboiler": n_min, "min_trays_shell": n_min - 1.0}
        if reported_n_min is not None:
            rn = float(reported_n_min)
            if abs(rn - n_min) / max(n_min, 1e-9) > rel_tol:
                violations.append(f"FENSKE_NMIN_MISMATCH: reported N_min={rn:.3f} vs exact {n_min:.3f}")
        return violations, metrics

    def audit(self, spec: Dict[str, Any]) -> ProcessEngineeringAuditResult:
        violations: List[str] = []
        metrics: Dict[str, Any] = {}
        if "flash" in spec:
            v, m = self.verify_rachford_rice_flash(**spec["flash"])
            violations.extend(v)
            metrics["flash"] = m
        if "arrhenius" in spec:
            v, m = self.verify_arrhenius_and_reactor(**spec["arrhenius"])
            violations.extend(v)
            metrics["arrhenius"] = m
        if "fenske" in spec:
            v, m = self.verify_fenske_min_stages(**spec["fenske"])
            violations.extend(v)
            metrics["fenske"] = m
        return ProcessEngineeringAuditResult(passed=not violations, violations=violations, metrics=metrics)


# ============================================================================
# 2. Electromagnetics, Transmission Lines & RF Link Budget Verifier
# ============================================================================


@dataclass
class ElectromagneticsRFAuditResult:
    passed: bool
    violations: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)


class ElectromagneticsRFVerifier:
    """Deterministic verifier for transmission-line Gamma/VSWR/RL/ML/Z_in, skin depth, and Friis RF link."""

    C0_M_S = 299792458.0
    MU0_H_M = 4.0 * math.pi * 1e-7

    def verify_transmission_line(
        self,
        *,
        z0: float,
        z_load: complex,
        freq_hz: Optional[float] = None,
        length_m: Optional[float] = None,
        eps_r: float = 1.0,
        reported: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.03,
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        rep = reported or {}
        zl = complex(z_load)
        gamma = (zl - z0) / (zl + z0)
        g_mag = abs(gamma)
        vswr = (1.0 + g_mag) / (1.0 - g_mag) if g_mag < 1.0 - 1e-12 else math.inf
        rl_db = (-20.0 * math.log10(g_mag)) if g_mag > 1e-15 else math.inf
        rl_10log_trap = (-10.0 * math.log10(g_mag)) if g_mag > 1e-15 else math.inf
        p_del = max(0.0, 1.0 - g_mag * g_mag)
        ml_db = (-10.0 * math.log10(p_del)) if p_del > 1e-15 else math.inf

        metrics: Dict[str, Any] = {
            "gamma": gamma,
            "gamma_mag": g_mag,
            "vswr": vswr,
            "rl_db": rl_db,
            "ml_db": ml_db,
            "power_delivered_frac": p_del,
        }

        z_in: Optional[complex] = None
        z_in_c0_trap: Optional[complex] = None
        if freq_hz is not None and length_m is not None:
            v_p = self.C0_M_S / math.sqrt(eps_r)
            lam_g = v_p / freq_hz
            beta = 2.0 * math.pi / lam_g
            bl = beta * length_m
            t = math.tan(bl)
            z_in = z0 * (zl + 1j * z0 * t) / (z0 + 1j * zl * t)
            # Trap: forgetting sqrt(eps_r) -> using free-space c0
            t0 = math.tan((2.0 * math.pi * freq_hz / self.C0_M_S) * length_m)
            z_in_c0_trap = z0 * (zl + 1j * z0 * t0) / (z0 + 1j * zl * t0)
            metrics.update({"lambda_g_m": lam_g, "beta_l_rad": bl, "z_in": z_in})

        if "rl_db" in rep and math.isfinite(rl_db):
            r_rl = abs(float(rep["rl_db"]))
            if abs(r_rl - rl_db) / max(rl_db, 1e-9) > rel_tol:
                if abs(r_rl - rl_10log_trap) / max(rl_10log_trap, 1e-9) < 0.05:
                    violations.append(
                        f"RF_RETURN_LOSS_10LOG10_TRAP: reported RL={r_rl:.3f} dB used 10*log10 instead of "
                        f"20*log10 (exact RL={rl_db:.3f} dB)"
                    )
                else:
                    violations.append(f"RF_RETURN_LOSS_MISMATCH: reported {r_rl:.3f} dB vs exact {rl_db:.3f} dB")

        if "ml_db" in rep and math.isfinite(ml_db):
            r_ml = float(rep["ml_db"])
            if abs(r_ml - ml_db) / max(ml_db, 1e-6) > rel_tol:
                violations.append(f"RF_MISMATCH_LOSS_MISMATCH: reported ML={r_ml:.4f} dB vs exact {ml_db:.4f} dB")

        if "z_in" in rep and z_in is not None:
            r_zin = complex(rep["z_in"])
            if abs(r_zin - z_in) / max(abs(z_in), 1e-9) > rel_tol:
                if z_in_c0_trap is not None and abs(r_zin - z_in_c0_trap) / max(abs(z_in_c0_trap), 1e-9) < 0.05:
                    violations.append(
                        f"TLINE_EPSR_OMITTED_TRAP: reported Z_in={r_zin:.2f} used free-space c instead of "
                        f"v_p=c/sqrt(eps_r={eps_r}) (exact Z_in={z_in:.2f})"
                    )
                else:
                    violations.append(f"TLINE_ZIN_MISMATCH: reported {r_zin:.2f} vs exact {z_in:.2f}")

        return violations, metrics

    def verify_friis_link_and_skin_depth(
        self,
        *,
        freq_hz: float,
        distance_m: float,
        p_t_dbm: float,
        g_t_dbi: float,
        g_r_dbi: float,
        l_misc_db: float = 0.0,
        sigma_s_m: Optional[float] = None,
        mu_r: float = 1.0,
        reported: Optional[Dict[str, float]] = None,
        tol_db: float = 0.5,
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        rep = reported or {}
        lam = self.C0_M_S / freq_hz
        fspl_db = 20.0 * math.log10(4.0 * math.pi * distance_m / lam)
        p_r_dbm = p_t_dbm + g_t_dbi + g_r_dbi - fspl_db - l_misc_db
        metrics: Dict[str, Any] = {"lambda_m": lam, "fspl_db": fspl_db, "p_r_dbm": p_r_dbm}

        if sigma_s_m is not None and sigma_s_m > 0.0:
            delta_m = 1.0 / math.sqrt(math.pi * freq_hz * self.MU0_H_M * mu_r * sigma_s_m)
            metrics["skin_depth_m"] = delta_m
            metrics["skin_depth_um"] = delta_m * 1e6

        if "p_r_dbm" in rep:
            r_pr = float(rep["p_r_dbm"])
            diff = abs(r_pr - p_r_dbm)
            if diff > tol_db:
                if abs(abs(r_pr - p_r_dbm) - 30.0) < 1.0:
                    violations.append(
                        f"RF_DBM_VS_DBW_30DB_TRAP: reported P_r={r_pr:.2f} dBm is off by 30 dB "
                        f"(dBm vs dBW mixup; exact P_r={p_r_dbm:.2f} dBm)"
                    )
                else:
                    violations.append(f"RF_LINK_PR_MISMATCH: reported P_r={r_pr:.2f} dBm vs exact {p_r_dbm:.2f} dBm")

        if "fspl_db" in rep:
            r_fspl = float(rep["fspl_db"])
            if abs(r_fspl - fspl_db) > tol_db:
                if abs(r_fspl - 0.5 * fspl_db) < 1.0:
                    violations.append(
                        f"RF_FSPL_10LOG10_TRAP: reported FSPL={r_fspl:.2f} dB used 10*log10 instead of "
                        f"20*log10 (exact FSPL={fspl_db:.2f} dB)"
                    )
                else:
                    violations.append(f"RF_FSPL_MISMATCH: reported {r_fspl:.2f} dB vs exact {fspl_db:.2f} dB")

        return violations, metrics

    def audit(self, spec: Dict[str, Any]) -> ElectromagneticsRFAuditResult:
        violations: List[str] = []
        metrics: Dict[str, Any] = {}
        if "tline" in spec:
            v, m = self.verify_transmission_line(**spec["tline"])
            violations.extend(v)
            metrics["tline"] = m
        if "friis" in spec:
            v, m = self.verify_friis_link_and_skin_depth(**spec["friis"])
            violations.extend(v)
            metrics["friis"] = m
        return ElectromagneticsRFAuditResult(passed=not violations, violations=violations, metrics=metrics)


# ============================================================================
# 3. Anti-Sycophancy Selective Independent Critic Gate (Gemini 4 Neon)
# ============================================================================


_FORBIDDEN_KEYS = frozenset({
    "cot", "chain_of_thought", "reasoning", "rationale", "justification",
    "explanation", "thought", "thoughts", "scratchpad", "trace", "draft",
    "self_critique", "confidence_reason", "why", "derivation_notes",
    "prior_verdict", "peer_answers", "majority_vote", "agent_votes",
})

_THINK_TAG_RE = re.compile(
    r"<(think|thinking|reasoning|rationale|scratchpad|analysis)>.*?</\1>",
    flags=re.IGNORECASE | re.DOTALL,
)
_ASSERTIVE_CUE_RE = re.compile(
    r"\b(obviously|clearly|undoubtedly|certainly|therefore I am confident|"
    r"as we can see|proved above|verified by consensus)\b[^.\n]*\.?",
    flags=re.IGNORECASE,
)


@dataclass(frozen=True)
class StepSignal:
    step_id: str
    value: Optional[float] = None
    ref_value: Optional[float] = None
    unit: Optional[str] = None
    ref_unit: Optional[str] = None
    design_margin: Optional[float] = None
    regime: Optional[str] = None
    ref_regime: Optional[str] = None
    solver_values: Tuple[float, ...] = ()
    solver_labels: Tuple[str, ...] = ()
    criticality: float = 1.0


@dataclass(frozen=True)
class GateDecision:
    invoke_critic: bool
    risk_score: float
    reasons: Tuple[str, ...]
    budget_remaining: int
    severity: str


@dataclass
class SelectiveCriticGate:
    """Anti-sycophancy step-level risk gate for blind stateless independent critic calls."""

    budget_limit: int
    oom_threshold: float = 1.0
    margin_threshold: float = 0.05
    disagree_rel_tol: float = 0.05
    soft_score_threshold: float = 1.0
    reserve_fraction: float = 0.25
    budget_used: int = field(default=0, init=False)

    @property
    def budget_remaining(self) -> int:
        return max(0, self.budget_limit - self.budget_used)

    def evaluate(self, signal: StepSignal, *, consume_budget: bool = True) -> GateDecision:
        reasons: List[str] = []
        score = 0.0
        high_severity = False

        if signal.unit is not None and signal.ref_unit is not None:
            if signal.unit.strip().lower() != signal.ref_unit.strip().lower():
                reasons.append(f"unit_mismatch:{signal.ref_unit}->{signal.unit}")
                score += 2.0
                high_severity = True
        if signal.value is not None and signal.ref_value is not None:
            v, r = abs(signal.value), abs(signal.ref_value)
            if v > 0 and r > 0:
                oom_delta = abs(math.log10(v / r))
                if oom_delta >= self.oom_threshold:
                    reasons.append(f"oom_jump:{oom_delta:.2f}dec")
                    score += 1.5
                    high_severity = True
            elif (v == 0) != (r == 0):
                reasons.append("zero_nonzero_discontinuity")
                score += 1.5
                high_severity = True

        if signal.design_margin is not None:
            if not math.isfinite(signal.design_margin):
                reasons.append("nonfinite_margin")
                score += 2.0
                high_severity = True
            elif abs(signal.design_margin) < self.margin_threshold:
                reasons.append(f"near_boundary_margin:{signal.design_margin:+.3%}")
                score += 1.25
                if abs(signal.design_margin) < self.margin_threshold * 0.4:
                    high_severity = True

        if signal.value is not None and signal.ref_value is not None:
            if (signal.value > 0 > signal.ref_value) or (signal.value < 0 < signal.ref_value):
                reasons.append("sign_flip")
                score += 1.75
                high_severity = True
        if signal.regime is not None and signal.ref_regime is not None:
            if signal.regime.strip().lower() != signal.ref_regime.strip().lower():
                reasons.append(f"regime_shift:{signal.ref_regime}->{signal.regime}")
                score += 1.5
                high_severity = True

        if len(signal.solver_values) >= 2:
            sv = sorted(signal.solver_values)
            mid = sv[len(sv) // 2]
            rel_spread = (sv[-1] - sv[0]) / max(abs(mid), 1e-12)
            if rel_spread >= self.disagree_rel_tol:
                reasons.append(f"solver_numeric_disagreement:{rel_spread:.2%}")
                score += 1.75
                high_severity = True
        if len(signal.solver_labels) >= 2:
            norm_labels = {lbl.strip().lower() for lbl in signal.solver_labels}
            if len(norm_labels) > 1:
                reasons.append(f"solver_label_disagreement:{len(norm_labels)}_distinct")
                score += 1.5
                high_severity = True

        weighted_score = score * max(0.0, signal.criticality)
        severity = "high" if high_severity else ("low" if weighted_score > 0 else "none")
        rem = self.budget_remaining
        if rem <= 0:
            return GateDecision(False, round(weighted_score, 4), tuple(reasons + ["budget_exhausted"]), 0, severity)

        reserve_floor = math.ceil(self.budget_limit * self.reserve_fraction)
        in_reserve = rem <= reserve_floor
        invoke = (weighted_score >= self.soft_score_threshold) and (not in_reserve or high_severity)
        if not invoke and weighted_score >= self.soft_score_threshold and in_reserve:
            reasons.append("held_by_budget_reserve")

        if invoke and consume_budget:
            self.budget_used += 1
            rem = self.budget_remaining
        return GateDecision(invoke, round(weighted_score, 4), tuple(reasons), rem, severity)

    @staticmethod
    def strip_cot(payload: Mapping[str, Any]) -> Dict[str, Any]:
        def _clean(obj: Any) -> Any:
            if isinstance(obj, Mapping):
                return {
                    str(k): _clean(v)
                    for k, v in obj.items()
                    if str(k).strip().lower() not in _FORBIDDEN_KEYS
                }
            if isinstance(obj, (list, tuple)):
                return [_clean(item) for item in obj]
            if isinstance(obj, str):
                s = _THINK_TAG_RE.sub("", obj)
                return _ASSERTIVE_CUE_RE.sub("", s).strip()
            return obj

        cleaned = _clean(payload)
        return cleaned if isinstance(cleaned, dict) else {"value": cleaned}

    @classmethod
    def build_blind_prompt(
        cls,
        problem_spec: str,
        claimed_artifacts: Mapping[str, Any],
    ) -> str:
        clean_spec = _THINK_TAG_RE.sub("", problem_spec).strip()
        clean_artifacts = cls.strip_cot(claimed_artifacts)
        artifact_lines = "\n".join(f"- {k}: {v}" for k, v in sorted(clean_artifacts.items()))
        return (
            "INDEPENDENT BLIND AUDIT (do not assume the claimed values are correct).\n"
            "You have NOT been given the solver's reasoning trace, peer votes, or confidence.\n\n"
            f"### Problem Specification\n{clean_spec}\n\n"
            f"### Claimed Final Artifacts\n{artifact_lines}\n\n"
            "Recompute independently from the specification. Return PASS or FAIL with the "
            "exact discrepancy (value, unit, sign, or constraint violated) or ABSTAIN if underdetermined."
        )


# ============================================================================
# 4. Live Guard Hook for APEX-HERMES v10 / v12 gate_verifier & unified_engine
# ============================================================================


def run_wave54_process_emrf_critic_guard(
    *,
    process_spec: Optional[Dict[str, Any]] = None,
    emrf_spec: Optional[Dict[str, Any]] = None,
    critic_gate_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Wave 54 guard for chemical process VLE/kinetics, EM/RF link, and selective blind critic."""
    blocking_errors: List[Dict[str, Any]] = []
    repair_hints: List[str] = []
    metrics: Dict[str, Any] = {}

    if process_spec is not None:
        p_res = ProcessEngineeringVLEVerifier().audit(process_spec)
        metrics["process_vle"] = p_res.metrics
        if not p_res.passed:
            blocking_errors.append({
                "code": "PROCESS_VLE_OR_KINETICS_FAIL",
                "details": p_res.violations,
            })
            repair_hints.append(
                "VERIFIED_MECHANISM: Check bubble/dew bounds before Rachford-Rice, enforce Ea in J/mol and T in K "
                "for Arrhenius, and enforce X_PFR > X_CSTR for positive-order isothermal kinetics."
            )

    if emrf_spec is not None:
        e_res = ElectromagneticsRFVerifier().audit(emrf_spec)
        metrics["em_rf"] = e_res.metrics
        if not e_res.passed:
            blocking_errors.append({
                "code": "ELECTROMAGNETICS_RF_LINK_FAIL",
                "details": e_res.violations,
            })
            repair_hints.append(
                "VERIFIED_MECHANISM: Use 20*log10 for Return Loss & Friis FSPL, keep dBm = dBW + 30 consistent, "
                "and use guided wavelength lambda_g = c/(f*sqrt(eps_r)) on dielectric transmission lines."
            )

    if critic_gate_spec is not None:
        gate = SelectiveCriticGate(budget_limit=int(critic_gate_spec.get("budget_limit", 4)))
        sig = StepSignal(**critic_gate_spec["signal"])
        dec = gate.evaluate(sig)
        blind_prompt = None
        if dec.invoke_critic and "problem_spec" in critic_gate_spec and "claimed_artifacts" in critic_gate_spec:
            blind_prompt = SelectiveCriticGate.build_blind_prompt(
                critic_gate_spec["problem_spec"], critic_gate_spec["claimed_artifacts"]
            )
        metrics["selective_critic"] = {
            "invoke_critic": dec.invoke_critic,
            "severity": dec.severity,
            "risk_score": dec.risk_score,
            "reasons": list(dec.reasons),
            "blind_prompt_built": blind_prompt is not None,
        }
        if dec.invoke_critic and dec.severity == "high" and critic_gate_spec.get("block_on_high_risk", False):
            blocking_errors.append({
                "code": "SELECTIVE_CRITIC_HIGH_RISK_HOLD",
                "details": list(dec.reasons),
            })
            repair_hints.append(
                "VERIFIED_MECHANISM: High-severity step anomaly detected; run blind stateless independent critic "
                "(CoT & peer votes stripped) before accepting step."
            )

    return {
        "passed": not blocking_errors,
        "blocking_errors": blocking_errors,
        "repair_hints": repair_hints,
        "metrics": metrics,
    }


# ============================================================================
# 5. Self-Tests (Textbook Benchmarks + Sabotage Traps)
# ============================================================================


def _run_selftests() -> None:
    # 1. Chemical Process Engineering Benchmarks
    proc = ProcessEngineeringVLEVerifier()
    # 1A. 3-Component Rachford-Rice Flash (z=[0.3, 0.4, 0.3], K=[3.0, 1.0, 0.3] -> beta = 13/28 = 0.464286)
    v_fl_ok, m_fl_ok = proc.verify_rachford_rice_flash(
        z=[0.30, 0.40, 0.30], k_vals=[3.00, 1.00, 0.30], reported_beta=13.0 / 28.0
    )
    assert not v_fl_ok and abs(m_fl_ok["beta_exact"] - 13.0 / 28.0) < 1e-9
    # Sabotage: single-phase subcooled feed K=[0.8, 0.5, 0.2] claiming beta=0.4
    v_fl_bad, _ = proc.verify_rachford_rice_flash(
        z=[0.30, 0.40, 0.30], k_vals=[0.80, 0.50, 0.20], reported_beta=0.40
    )
    assert any("RACHFORD_RICE_SINGLE_PHASE_TRAP" in x for x in v_fl_bad)

    # 1B. Arrhenius + CSTR/PFR (A=1e10, Ea=65 kJ/mol, T=80 C, tau=1s -> k=2.4322, X_CSTR=0.7086, X_PFR=0.9122)
    v_ar_ok, m_ar_ok = proc.verify_arrhenius_and_reactor(
        a_preexp=1e10, ea_kj_mol=65.0, temp_c=80.0, tau_s=1.0,
        reported={"k": 2.4322, "x_cstr": 0.7086, "x_pfr": 0.9122},
    )
    assert not v_ar_ok and abs(m_ar_ok["k_exact"] - 2.432185) < 1e-4
    v_ar_bad, _ = proc.verify_arrhenius_and_reactor(
        a_preexp=1e10, ea_kj_mol=65.0, temp_c=80.0, tau_s=1.0,
        reported={"k": 9.7811e9, "x_cstr": 0.92, "x_pfr": 0.70},
    )
    assert any("ARRHENIUS_KJ_VS_J_TRAP" in x for x in v_ar_bad)
    assert any("CSTR_EXCEEDS_PFR_POSITIVE_ORDER_TRAP" in x for x in v_ar_bad)

    # 1C. Fenske (alpha=2.25, x_D=0.98, x_B=0.01 -> N_min=10.4657)
    v_fn_ok, m_fn_ok = proc.verify_fenske_min_stages(alpha=2.25, x_d=0.98, x_b=0.01, reported_n_min=10.466)
    assert not v_fn_ok and abs(m_fn_ok["n_min_incl_reboiler"] - 10.465685) < 1e-4

    # 2. Electromagnetics & RF Link Budget Benchmarks
    em = ElectromagneticsRFVerifier()
    # 2A. Transmission line (Z0=50, ZL=75+j25, f=1 GHz, eps_r=4.0, l=0.025 m)
    v_tl_ok, m_tl_ok = em.verify_transmission_line(
        z0=50.0, z_load=75.0 + 25.0j, freq_hz=1e9, length_m=0.025, eps_r=4.0,
        reported={"rl_db": 11.1394, "ml_db": 0.3476, "z_in": 44.2924 - 26.5637j},
    )
    assert not v_tl_ok and abs(m_tl_ok["vswr"] - 1.767592) < 1e-4
    # Sabotage: 10*log10 RL trap (5.5697 dB) + omitted eps_r (79.5944 - j21.2307)
    v_tl_bad, _ = em.verify_transmission_line(
        z0=50.0, z_load=75.0 + 25.0j, freq_hz=1e9, length_m=0.025, eps_r=4.0,
        reported={"rl_db": 5.5697, "z_in": 79.5944 - 21.2307j},
    )
    assert any("RF_RETURN_LOSS_10LOG10_TRAP" in x for x in v_tl_bad)
    assert any("TLINE_EPSR_OMITTED_TRAP" in x for x in v_tl_bad)

    # 2B. Friis RF Link + Copper Skin Depth (2.4 GHz, 1 km, Pt=30 dBm, Gt=Gr=2 dBi, L=3 dB -> Pr=-69.05 dBm)
    v_fr_ok, m_fr_ok = em.verify_friis_link_and_skin_depth(
        freq_hz=2.4e9, distance_m=1000.0, p_t_dbm=30.0, g_t_dbi=2.0, g_r_dbi=2.0, l_misc_db=3.0,
        sigma_s_m=5.8e7, reported={"fspl_db": 100.052, "p_r_dbm": -69.052},
    )
    assert not v_fr_ok and abs(m_fr_ok["skin_depth_um"] - 1.3490) < 0.002
    v_fr_bad, _ = em.verify_friis_link_and_skin_depth(
        freq_hz=2.4e9, distance_m=1000.0, p_t_dbm=30.0, g_t_dbi=2.0, g_r_dbi=2.0, l_misc_db=3.0,
        reported={"p_r_dbm": -99.052},
    )
    assert any("RF_DBM_VS_DBW_30DB_TRAP" in x for x in v_fr_bad)

    # 3. Anti-Sycophancy Selective Critic Gate
    gate = SelectiveCriticGate(budget_limit=3)
    d_nom = gate.evaluate(StepSignal(step_id="s0", value=10.0, ref_value=10.2, unit="MPa", ref_unit="MPa", design_margin=0.25))
    assert not d_nom.invoke_critic and gate.budget_remaining == 3
    d_hi = gate.evaluate(StepSignal(step_id="s1", value=1000.0, ref_value=10.0, unit="kPa", ref_unit="MPa"))
    assert d_hi.invoke_critic and d_hi.severity == "high" and gate.budget_remaining == 2
    bp = SelectiveCriticGate.build_blind_prompt(
        "Compute stress.<think>secret</think>",
        {"sigma_mpa": 10.0, "cot": "Obviously 10.0", "peer_answers": [10.0, 10.0]},
    )
    assert "sigma_mpa: 10.0" in bp and "secret" not in bp and "Obviously" not in bp and "peer_answers" not in bp

    # 4. Unified Wave 54 Guard E2E
    sab = run_wave54_process_emrf_critic_guard(
        process_spec={"arrhenius": {"a_preexp": 1e10, "ea_kj_mol": 65.0, "temp_c": 80.0, "tau_s": 1.0, "reported": {"k": 9.7811e9}}},
        emrf_spec={"friis": {"freq_hz": 2.4e9, "distance_m": 1000.0, "p_t_dbm": 30.0, "g_t_dbi": 2.0, "g_r_dbi": 2.0, "l_misc_db": 3.0, "reported": {"p_r_dbm": -99.052}}},
        critic_gate_spec={
            "budget_limit": 3, "block_on_high_risk": True,
            "signal": {"step_id": "s_bad", "value": 1000.0, "ref_value": 10.0, "unit": "kPa", "ref_unit": "MPa"},
            "problem_spec": "Check stress", "claimed_artifacts": {"sigma": 1000.0, "cot": "strip me"},
        },
    )
    codes = {e["code"] for e in sab["blocking_errors"]}
    assert not sab["passed"] and codes == {
        "PROCESS_VLE_OR_KINETICS_FAIL",
        "ELECTROMAGNETICS_RF_LINK_FAIL",
        "SELECTIVE_CRITIC_HIGH_RISK_HOLD",
    }
    print("WAVE 54 SELFTESTS PASSED (Process VLE/Arrhenius/Fenske + EM/RF TLine/Friis/Skin + Selective Blind Critic)")


if __name__ == "__main__":
    _run_selftests()
