#!/usr/bin/env python3
"""
APEX-HERMES v10.38 — Wave 52: Classical Control Stability, ODE/PDE Numerical Stability,
and Roache 3-Grid Convergence Index (GCI) Deterministic Verifiers.

Pure Python standard library (zero external dependencies).

Verified Non-Kaggle Sources (Wave 52 — 2026-12-26):
1. Classical Control Stability (Routh-Hurwitz, 2nd-Order Step, Bode GM/PM, Nyquist):
   - UW ME 545 Lecture 10 (Xu Chen, citing Nise 6th ed. §6.1-6.5)
   - LibreTexts Mechatronics (Zhu §3.3, Example 3.10) & Control Systems (Iqbal §6.2, Ex. 6.2.3)
   - MIT OCW 2.004 Lecture 32; UMich EECS 206 Lecture 20; python-control docs & Issues #195/#1267
2. ODE/PDE Numerical Stability (CFL, Acoustic CFL, d-D FTCS Fourier, Crank-Nicolson, Cell Peclet, RK4/FE Stiffness):
   - Trefethen Ch. 4; MIT OCW 2.29 Lecture 10; NASA NAS Intro to CFD (Pulliam 2018)
   - Missouri S&T MATH 301 Lesson 13; Liu.se NumComp Notes; Bohrium CDS Limitations
3. Grid/Time-Step Convergence (Roache GCI / Celik et al. 2008 ASME JFE) & 2025-2026 Scientific Agent Papers:
   - CodePDE (arXiv:2505.08783v2), Re4 (arXiv:2508.20729v3), Foam-Agent 2.0 (arXiv:2509.18178),
     AutoNumerics (arXiv:2602.17607), ALL-FEM (arXiv:2603.21011v2), AI CFD Scientist (arXiv:2605.06607v2),
     PDEAgent-Bench (arXiv:2605.09636), PDE-Agents (arXiv:2606.07850v2), AutoPDE (arXiv:2606.10752v1),
     AutoFOAM (arXiv:2608.00003), Rules to Tools (arXiv:2610.00313), CFD Forge (arXiv:2610.14104),
     Verifying Outputs of PDE Solvers (arXiv:2611.31211v2).
"""
from __future__ import annotations

import cmath
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ============================================================================
# 1. Classical Control Systems Stability Verifier
# ============================================================================


@dataclass
class ControlStabilityAuditResult:
    passed: bool
    violations: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)


class ClassicalControlStabilityVerifier:
    """Deterministic classical control verifier: Routh-Hurwitz, 2nd-order step, Bode GM/PM, Nyquist."""

    def routh_hurwitz(
        self,
        coeffs: Sequence[float],
        *,
        eps: float = 1e-9,
        tol: float = 1e-12,
    ) -> Dict[str, Any]:
        """Construct Routh array for closed-loop polynomial a_n s^n + ... + a_0 = 0.

        Handles both textbook special cases:
          (a) Zero in column 1 of a non-zero row -> epsilon > 0 substitution (verified at eps and eps/100).
          (b) Entire row of zeros -> auxiliary polynomial A(s) and derivative dA(s)/ds.
        """
        c = [float(x) for x in coeffs]
        while len(c) > 1 and abs(c[0]) <= tol:
            c.pop(0)
        if not c or abs(c[0]) <= tol:
            return {
                "valid": False,
                "status": "degenerate",
                "rhp_poles": 0,
                "reason": "degenerate characteristic polynomial",
            }
        if c[0] < 0.0:
            c = [-x for x in c]

        n = len(c) - 1
        all_positive = all(x > tol for x in c)

        def _build_array(eps_val: float) -> Tuple[List[List[float]], bool, bool, Optional[List[float]], Optional[int]]:
            width = (n + 2) // 2
            row0 = [c[i] for i in range(0, len(c), 2)]
            row1 = [c[i] for i in range(1, len(c), 2)]
            row0 += [0.0] * (width - len(row0))
            row1 += [0.0] * (width - len(row1))
            table: List[List[float]] = [row0, row1]
            used_eps = False
            has_zero_row = False
            aux_row: Optional[List[float]] = None
            aux_deg: Optional[int] = None

            for r_idx in range(2, n + 1):
                u = table[r_idx - 2]
                l = table[r_idx - 1]
                # Check if previous row l is all zeros (special case b)
                if all(abs(v) <= tol for v in l):
                    has_zero_row = True
                    prev_deg = n - (r_idx - 2)
                    aux_row = list(u)
                    aux_deg = prev_deg
                    # Differentiate A(s): terms have powers prev_deg, prev_deg-2, ...
                    deriv = []
                    for k, val in enumerate(u):
                        pwr = prev_deg - 2 * k
                        deriv.append(val * pwr if pwr > 0 else 0.0)
                    table[r_idx - 1] = deriv
                    l = deriv

                pivot = l[0]
                if abs(pivot) <= tol:
                    # Special case (a): zero in first column of non-zero row
                    used_eps = True
                    pivot = eps_val
                    table[r_idx - 1][0] = pivot

                new_row: List[float] = []
                for k in range(width - 1):
                    val = (pivot * u[k + 1] - u[0] * l[k + 1]) / pivot
                    if abs(val) <= tol:
                        val = 0.0
                    new_row.append(val)
                new_row.append(0.0)
                table.append(new_row)

            return table, used_eps, has_zero_row, aux_row, aux_deg

        table1, used_eps, has_zero_row, aux_row, aux_deg = _build_array(eps)
        col1 = [row[0] for row in table1]

        # Count sign changes in column 1 (ignoring exact zeros only if trailed)
        def _count_sign_changes(col: Sequence[float]) -> int:
            signs = [1 if x > 0.0 else -1 for x in col if abs(x) > tol]
            return sum(1 for i in range(len(signs) - 1) if signs[i] != signs[i + 1])

        rhp_poles = _count_sign_changes(col1)

        # If epsilon substitution was used, verify consistency at smaller eps -> 0+
        if used_eps:
            table2, _, _, _, _ = _build_array(eps * 1e-2)
            rhp_poles_2 = _count_sign_changes([row[0] for row in table2])
            rhp_poles = rhp_poles_2

        # Compute exact marginal oscillation frequency if auxiliary polynomial is degree 2 (c2*s^2 + c0 = 0)
        omega_osc: Optional[float] = None
        if has_zero_row and aux_row is not None and aux_deg == 2 and len(aux_row) >= 2:
            c2, c0 = aux_row[0], aux_row[1]
            if abs(c2) > tol and (c0 / c2) > 0.0:
                omega_osc = math.sqrt(c0 / c2)

        if rhp_poles > 0 or (not all_positive and not has_zero_row):
            status = "unstable"
        elif has_zero_row:
            status = "marginally_stable_or_symmetric"
        else:
            status = "asymptotically_stable"

        return {
            "valid": True,
            "degree": n,
            "all_positive_coeffs": all_positive,
            "col1": col1,
            "rhp_poles": rhp_poles,
            "used_epsilon_case": used_eps,
            "has_all_zero_row": has_zero_row,
            "omega_osc_rad_s": omega_osc,
            "status": status,
        }

    def verify_second_order_step(
        self,
        zeta: float,
        omega_n: float,
        reported: Optional[Dict[str, float]] = None,
        *,
        rel_tol: float = 0.02,
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        rep = reported or {}
        if omega_n <= 0.0:
            return ["SECOND_ORDER_INVALID_OMEGA_N: omega_n must be > 0"], {}

        if zeta <= 0.0:
            regime = "undamped_or_unstable"
            metrics: Dict[str, Any] = {"regime": regime, "zeta": zeta, "omega_n": omega_n}
            if zeta < 0.0 and rep.get("stable", False):
                violations.append("SECOND_ORDER_UNSTABLE_MISREPORTED: zeta < 0 is unstable")
            return violations, metrics

        if zeta >= 1.0:
            regime = "critically_damped" if abs(zeta - 1.0) <= 1e-9 else "overdamped"
            metrics = {
                "regime": regime,
                "zeta": zeta,
                "omega_n": omega_n,
                "pct_os": 0.0,
                "t_p": math.inf,
            }
            if "pct_os" in rep and rep["pct_os"] > 1e-6:
                violations.append(
                    f"OVERDAMPED_UNDERDAMPED_FORMULA_TRAP: zeta={zeta:.3f} >= 1 has 0% overshoot, "
                    f"but reported %OS={rep['pct_os']:.3f}%"
                )
            if "t_p" in rep and math.isfinite(rep["t_p"]):
                violations.append(
                    f"OVERDAMPED_UNDERDAMPED_FORMULA_TRAP: zeta={zeta:.3f} >= 1 has infinite peak time, "
                    f"but reported t_p={rep['t_p']:.4f} s"
                )
            return violations, metrics

        # Underdamped: 0 < zeta < 1
        s_term = math.sqrt(1.0 - zeta * zeta)
        omega_d = omega_n * s_term
        pct_os = 100.0 * math.exp(-math.pi * zeta / s_term)
        t_p = math.pi / omega_d
        t_s_2pct = 4.0 / (zeta * omega_n)
        t_s_5pct = 3.0 / (zeta * omega_n)

        metrics = {
            "regime": "underdamped",
            "zeta": zeta,
            "omega_n": omega_n,
            "omega_d": omega_d,
            "pct_os": pct_os,
            "t_p": t_p,
            "t_s_2pct": t_s_2pct,
            "t_s_5pct": t_s_5pct,
        }

        checks = [
            ("omega_d", omega_d),
            ("pct_os", pct_os),
            ("t_p", t_p),
            ("t_s_2pct", t_s_2pct),
            ("t_s_5pct", t_s_5pct),
        ]
        for key, exact in checks:
            if key in rep:
                val = float(rep[key])
                err = abs(val - exact) / max(abs(exact), 1e-12)
                if err > rel_tol:
                    # Detect 2*pi rad/s vs Hz confusion on t_p or t_s
                    ratio = val / exact if abs(exact) > 1e-12 else 0.0
                    if key in ("t_p", "t_s_2pct", "t_s_5pct") and (
                        abs(ratio - 2.0 * math.pi) / (2.0 * math.pi) < 0.05
                        or abs(ratio - 1.0 / (2.0 * math.pi)) / (1.0 / (2.0 * math.pi)) < 0.05
                    ):
                        violations.append(
                            f"OMEGA_VS_HZ_2PI_TRAP: reported {key}={val:.5g} vs exact {exact:.5g} (off by ~2*pi)"
                        )
                    else:
                        violations.append(
                            f"SECOND_ORDER_{key.upper()}_MISMATCH: reported {val:.5g} vs exact {exact:.5g}"
                        )
        return violations, metrics

    @staticmethod
    def _eval_tf(num: Sequence[float], den: Sequence[float], w: float) -> complex:
        s = complex(0.0, w)
        n_val = 0j
        for c in num:
            n_val = n_val * s + c
        d_val = 0j
        for c in den:
            d_val = d_val * s + c
        return n_val / d_val

    def verify_bode_margins(
        self,
        num_coeffs: Sequence[float],
        den_coeffs: Sequence[float],
        reported: Optional[Dict[str, float]] = None,
        *,
        w_min: float = 1e-4,
        w_max: float = 1e4,
        n_pts: int = 4000,
        rel_tol: float = 0.03,
    ) -> Tuple[List[str], Dict[str, Any]]:
        """Compute Bode gain/phase margins with continuous unwrapped phase and detect classic LLM traps."""
        violations: List[str] = []
        rep = reported or {}

        log_min = math.log10(w_min)
        log_max = math.log10(w_max)
        ws = [10.0 ** (log_min + (log_max - log_min) * i / (n_pts - 1)) for i in range(n_pts)]

        # Determine low-frequency asymptotic phase offset from poles/zeros at origin
        z_origin = 0
        for c in reversed(num_coeffs):
            if abs(c) <= 1e-15:
                z_origin += 1
            else:
                break
        p_origin = 0
        for c in reversed(den_coeffs):
            if abs(c) <= 1e-15:
                p_origin += 1
            else:
                break
        dc_sign = 1.0
        for c in reversed(num_coeffs):
            if abs(c) > 1e-15:
                dc_sign *= 1.0 if c > 0 else -1.0
                break
        for c in reversed(den_coeffs):
            if abs(c) > 1e-15:
                dc_sign *= 1.0 if c > 0 else -1.0
                break

        base_phase = (z_origin - p_origin) * 90.0 + (0.0 if dc_sign > 0 else -180.0)

        mags: List[float] = []
        phases: List[float] = []
        prev_raw = None
        acc_phase = base_phase

        for idx, w in enumerate(ws):
            val = self._eval_tf(num_coeffs, den_coeffs, w)
            mags.append(abs(val))
            raw_deg = math.degrees(cmath.phase(val))
            if idx == 0:
                # Align initial unwrapped phase near asymptotic base_phase
                diff = (raw_deg - base_phase + 180.0) % 360.0 - 180.0
                acc_phase = base_phase + diff
            else:
                delta = (raw_deg - prev_raw + 180.0) % 360.0 - 180.0
                acc_phase += delta
            prev_raw = raw_deg
            phases.append(acc_phase)

        # Find gain crossover (|L| crosses 1) and phase crossover (phase crosses -180 deg)
        w_gc: Optional[float] = None
        phase_at_gc: Optional[float] = None
        for i in range(len(ws) - 1):
            if (mags[i] - 1.0) * (mags[i + 1] - 1.0) <= 0.0 and mags[i] != mags[i + 1]:
                lo, hi = ws[i], ws[i + 1]
                f_lo = mags[i] - 1.0
                for _ in range(50):
                    mid = 0.5 * (lo + hi)
                    f_mid = abs(self._eval_tf(num_coeffs, den_coeffs, mid)) - 1.0
                    if f_lo * f_mid <= 0.0:
                        hi = mid
                    else:
                        lo, f_lo = mid, f_mid
                w_gc = 0.5 * (lo + hi)
                # Interpolate unwrapped phase cleanly
                frac = (w_gc - ws[i]) / max(ws[i + 1] - ws[i], 1e-15)
                phase_at_gc = phases[i] + frac * (phases[i + 1] - phases[i])
                break

        w_pc: Optional[float] = None
        mag_at_pc: Optional[float] = None
        for i in range(len(ws) - 1):
            if (phases[i] + 180.0) * (phases[i + 1] + 180.0) <= 0.0 and phases[i] != phases[i + 1]:
                frac = (-180.0 - phases[i]) / (phases[i + 1] - phases[i])
                w_pc = ws[i] + frac * (ws[i + 1] - ws[i])
                # Refine via bisection on local continuous phase
                lo, hi = ws[i], ws[i + 1]
                p_lo = phases[i] + 180.0
                for _ in range(50):
                    mid = 0.5 * (lo + hi)
                    raw_m = math.degrees(cmath.phase(self._eval_tf(num_coeffs, den_coeffs, mid)))
                    p_mid = phases[i] + ((raw_m - math.degrees(cmath.phase(self._eval_tf(num_coeffs, den_coeffs, ws[i]))) + 180.0) % 360.0 - 180.0) + 180.0
                    if p_lo * p_mid <= 0.0:
                        hi = mid
                    else:
                        lo, p_lo = mid, p_mid
                w_pc = 0.5 * (lo + hi)
                mag_at_pc = abs(self._eval_tf(num_coeffs, den_coeffs, w_pc))
                break

        pm_deg = (180.0 + phase_at_gc) if phase_at_gc is not None else None
        dm_sec = (math.radians(pm_deg) / w_gc) if (pm_deg is not None and w_gc and w_gc > 0) else None
        gm_linear = (1.0 / mag_at_pc) if (mag_at_pc is not None and mag_at_pc > 0) else math.inf
        gm_db = (-20.0 * math.log10(mag_at_pc)) if (mag_at_pc is not None and mag_at_pc > 0) else math.inf

        metrics: Dict[str, Any] = {
            "w_gc": w_gc,
            "phase_at_gc_deg": phase_at_gc,
            "pm_deg": pm_deg,
            "delay_margin_s": dm_sec,
            "w_pc": w_pc,
            "mag_at_pc": mag_at_pc,
            "gm_linear": gm_linear,
            "gm_db": gm_db,
        }

        if "gm_db" in rep and math.isfinite(gm_db):
            r_gm = float(rep["gm_db"])
            if abs(r_gm - gm_db) / max(abs(gm_db), 1e-9) > rel_tol:
                half_gm = 0.5 * gm_db  # -10*log10(|L|) trap
                if abs(r_gm - half_gm) / max(abs(half_gm), 1e-9) < 0.05:
                    violations.append(
                        f"BODE_GM_10LOG10_TRAP: reported GM={r_gm:.4f} dB matches 10*log10 instead of "
                        f"20*log10 (exact GM={gm_db:.4f} dB)"
                    )
                else:
                    violations.append(
                        f"BODE_GM_DB_MISMATCH: reported GM={r_gm:.4f} dB vs exact {gm_db:.4f} dB"
                    )

        if "pm_deg" in rep and pm_deg is not None and phase_at_gc is not None:
            r_pm = float(rep["pm_deg"])
            if abs(r_pm - pm_deg) > max(1.5, rel_tol * abs(pm_deg)):
                wrong_sign_pm = 180.0 - phase_at_gc
                if abs(r_pm - wrong_sign_pm) < 3.0:
                    violations.append(
                        f"BODE_PM_SIGN_TRAP: reported PM={r_pm:.2f} deg used 180 - phi instead of "
                        f"180 + phi (exact PM={pm_deg:.2f} deg)"
                    )
                else:
                    violations.append(
                        f"BODE_PM_MISMATCH: reported PM={r_pm:.2f} deg vs exact {pm_deg:.2f} deg"
                    )

        return violations, metrics

    def verify_nyquist_sampling(
        self,
        f_max_hz: float,
        f_s_hz: float,
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        nyquist_rate = 2.0 * f_max_hz
        f_nyquist = 0.5 * f_s_hz
        aliased_hz = abs(f_max_hz - round(f_max_hz / f_s_hz) * f_s_hz) if f_s_hz > 0 else math.inf
        if f_s_hz <= nyquist_rate:
            violations.append(
                f"NYQUIST_ALIASING_VIOLATION: f_s={f_s_hz:.3g} Hz <= 2*f_max={nyquist_rate:.3g} Hz "
                f"(folds to {aliased_hz:.3g} Hz)"
            )
        return violations, {
            "f_max_hz": f_max_hz,
            "f_s_hz": f_s_hz,
            "nyquist_rate_hz": nyquist_rate,
            "nyquist_freq_hz": f_nyquist,
            "aliased_hz": aliased_hz,
        }

    def audit(self, spec: Dict[str, Any]) -> ControlStabilityAuditResult:
        violations: List[str] = []
        metrics: Dict[str, Any] = {}

        if "routh_coeffs" in spec:
            rh = self.routh_hurwitz(spec["routh_coeffs"])
            metrics["routh"] = rh
            if spec.get("expected_stable", False) and rh["status"] != "asymptotically_stable":
                violations.append(
                    f"ROUTH_HURWITZ_UNSTABLE: status={rh['status']}, rhp_poles={rh['rhp_poles']}"
                )
            if "reported_rhp_poles" in spec and int(spec["reported_rhp_poles"]) != rh["rhp_poles"]:
                violations.append(
                    f"ROUTH_RHP_COUNT_MISMATCH: reported {spec['reported_rhp_poles']} vs exact {rh['rhp_poles']}"
                )

        if "second_order" in spec:
            so = spec["second_order"]
            v, m = self.verify_second_order_step(
                zeta=float(so["zeta"]),
                omega_n=float(so["omega_n"]),
                reported=so.get("reported"),
            )
            violations.extend(v)
            metrics["second_order"] = m

        if "bode" in spec:
            bd = spec["bode"]
            v, m = self.verify_bode_margins(
                num_coeffs=bd["num"],
                den_coeffs=bd["den"],
                reported=bd.get("reported"),
            )
            violations.extend(v)
            metrics["bode"] = m

        if "nyquist" in spec:
            nq = spec["nyquist"]
            v, m = self.verify_nyquist_sampling(
                f_max_hz=float(nq["f_max_hz"]),
                f_s_hz=float(nq["f_s_hz"]),
            )
            violations.extend(v)
            metrics["nyquist"] = m

        return ControlStabilityAuditResult(passed=not violations, violations=violations, metrics=metrics)


# ============================================================================
# 2. ODE / PDE Numerical Stability Verifier
# ============================================================================


@dataclass
class NumericalStabilityAuditResult:
    passed: bool
    violations: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)


class NumericalStabilityVerifier:
    """Deterministic verifier for CFL, acoustic CFL, d-D FTCS Fourier, Crank-Nicolson,
    Cell Peclet, and explicit ODE stability / stiffness ratio."""

    RK4_REAL_LIMIT = 2.785293563405
    RK4_IMAG_LIMIT = 2.0 * math.sqrt(2.0)  # 2.828427124746

    def check_cfl(
        self,
        velocities: Sequence[float],
        spacings: Sequence[float],
        dt: float,
        *,
        scheme: str = "upwind",
        compressible: bool = False,
        gamma: float = 1.4,
        r_gas: float = 287.12,
        temp_k: Optional[float] = None,
        cfl_limit: float = 1.0,
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        if len(velocities) != len(spacings) or not velocities or dt <= 0.0:
            return ["CFL_INVALID_INPUTS: non-empty matching velocities/spacings and dt > 0 required"], {}

        c_axes = [abs(float(u)) * dt / float(dx) for u, dx in zip(velocities, spacings)]
        c_sum = sum(c_axes)
        dt_max_conv = cfl_limit / max(sum(abs(float(u)) / float(dx) for u, dx in zip(velocities, spacings)), 1e-15)

        metrics: Dict[str, Any] = {
            "dim": len(velocities),
            "cfl_axes": c_axes,
            "cfl_sum": c_sum,
            "dt_max_conv": dt_max_conv,
            "scheme": scheme,
        }

        if scheme.lower() in ("ftcs", "ftcs_advection"):
            violations.append(
                f"FTCS_ADVECTION_UNCONDITIONALLY_UNSTABLE: explicit FTCS on linear advection is unstable "
                f"even at CFL={c_sum:.4f} (use upwind, Lax-Friedrichs, or Lax-Wendroff)"
            )
        elif c_sum > cfl_limit + 1e-12:
            violations.append(
                f"CFL_HYPERBOLIC_VIOLATION: multi-D CFL_sum={c_sum:.4f} > {cfl_limit:.2f} "
                f"(dt_max={dt_max_conv:.6g} s)"
            )

        if compressible:
            if temp_k is None or temp_k <= 0.0:
                violations.append("CFL_ACOUSTIC_MISSING_TEMP: compressible check requires temp_k > 0")
            else:
                c_sound = math.sqrt(gamma * r_gas * temp_k)
                c_ac_1d = (abs(float(velocities[0])) + c_sound) * dt / float(spacings[0])
                c_ac_sum = sum((abs(float(u)) + c_sound) * dt / float(dx) for u, dx in zip(velocities, spacings))
                dt_max_ac_1d = cfl_limit * float(spacings[0]) / (abs(float(velocities[0])) + c_sound)
                metrics.update({
                    "c_sound_m_s": c_sound,
                    "cfl_acoustic_1d": c_ac_1d,
                    "cfl_acoustic_sum": c_ac_sum,
                    "dt_max_acoustic_1d": dt_max_ac_1d,
                })
                if c_ac_1d > cfl_limit + 1e-12:
                    violations.append(
                        f"CFL_ACOUSTIC_VIOLATION: compressible acoustic CFL={(c_ac_1d):.4f} > {cfl_limit:.2f} "
                        f"(c={c_sound:.2f} m/s, dt_max_ac={dt_max_ac_1d:.6g} s)"
                    )

        return violations, metrics

    def check_diffusion(
        self,
        alpha: float,
        spacings: Sequence[float],
        dt: float,
        *,
        scheme: str = "ftcs",
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        if alpha <= 0.0 or dt <= 0.0 or not spacings:
            return ["DIFFUSION_INVALID_INPUTS: alpha > 0, dt > 0, and non-empty spacings required"], {}

        fo_axes = [alpha * dt / (float(dx) ** 2) for dx in spacings]
        fo_sum = sum(fo_axes)
        dim = len(spacings)
        dt_max_ftcs = 0.5 / sum(alpha / (float(dx) ** 2) for dx in spacings)

        metrics: Dict[str, Any] = {
            "dim": dim,
            "fo_axes": fo_axes,
            "fo_sum": fo_sum,
            "dt_max_ftcs": dt_max_ftcs,
            "scheme": scheme,
        }

        sc = scheme.lower()
        if sc == "ftcs":
            g_worst = 1.0 - 4.0 * fo_sum
            metrics["amplification_worst"] = g_worst
            if fo_sum > 0.5 + 1e-12:
                violations.append(
                    f"FTCS_DIFFUSION_UNSTABLE: {dim}D Fo_sum={fo_sum:.4f} > 0.50 "
                    f"(isotropic limit 1/{2*dim}={1.0/(2*dim):.4f}; G_worst={g_worst:.3f}, "
                    f"dt_max={dt_max_ftcs:.6g} s)"
                )
        elif sc in ("crank_nicolson", "cn"):
            g_pi = (1.0 - 2.0 * fo_sum) / (1.0 + 2.0 * fo_sum)
            metrics["cn_g_pi"] = g_pi
            if fo_sum > 1.0 + 1e-12:
                violations.append(
                    f"CRANK_NICOLSON_NON_MONOTONE: Fo_sum={fo_sum:.4f} > 1.0 "
                    f"(G(pi)={g_pi:.3f} < 0; A-stable but not L-stable — high-freq oscillations)"
                )
        return violations, metrics

    def check_cell_peclet(
        self,
        velocity: float,
        dx: float,
        alpha: float,
        *,
        scheme: str = "central",
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        pe_cell = abs(float(velocity)) * float(dx) / max(float(alpha), 1e-15)
        dx_max = 2.0 * float(alpha) / max(abs(float(velocity)), 1e-15)
        metrics = {"pe_cell": pe_cell, "dx_max_central": dx_max, "scheme": scheme}
        if scheme.lower() in ("central", "cds", "central_diff") and pe_cell > 2.0 + 1e-12:
            violations.append(
                f"CELL_PECLET_VIOLATION: Pe_cell={pe_cell:.2f} > 2.0 under central differencing "
                f"(spatial wiggles; refine dx <= {dx_max:.4g} or switch to upwind/QUICK)"
            )
        return violations, metrics

    def check_ode_stability(
        self,
        eigenvalues: Sequence[complex],
        dt: float,
        *,
        method: str = "rk4",
        stiffness_threshold: float = 1000.0,
    ) -> Tuple[List[str], Dict[str, Any]]:
        violations: List[str] = []
        if not eigenvalues or dt <= 0.0:
            return ["ODE_INVALID_INPUTS: non-empty eigenvalues and dt > 0 required"], {}

        m = method.lower()
        max_amp = 0.0
        unstable_eigs: List[Tuple[complex, float]] = []
        neg_reals = [abs(complex(lam).real) for lam in eigenvalues if complex(lam).real < -1e-15]
        stiffness_ratio = (max(neg_reals) / min(neg_reals)) if len(neg_reals) >= 2 else 1.0

        for lam in eigenvalues:
            z = complex(lam) * dt
            if m in ("forward_euler", "fe", "euler"):
                r_z = 1.0 + z
            elif m == "rk4":
                r_z = 1.0 + z + (z ** 2) / 2.0 + (z ** 3) / 6.0 + (z ** 4) / 24.0
            elif m in ("backward_euler", "be"):
                r_z = 1.0 / (1.0 - z)
            elif m in ("trapezoidal", "crank_nicolson", "cn"):
                r_z = (1.0 + 0.5 * z) / (1.0 - 0.5 * z)
            else:
                return [f"ODE_UNKNOWN_METHOD: {method}"], {}

            amp = abs(r_z)
            max_amp = max(max_amp, amp)
            if amp > 1.0 + 1e-9:
                unstable_eigs.append((complex(lam), amp))

        max_neg = max(neg_reals) if neg_reals else 0.0
        dt_max_fe = (2.0 / max_neg) if max_neg > 0 else math.inf
        dt_max_rk4 = (self.RK4_REAL_LIMIT / max_neg) if max_neg > 0 else math.inf

        metrics = {
            "method": m,
            "dt": dt,
            "max_amplification": max_amp,
            "stiffness_ratio": stiffness_ratio,
            "dt_max_fe": dt_max_fe,
            "dt_max_rk4": dt_max_rk4,
        }

        if unstable_eigs:
            worst_lam, worst_amp = max(unstable_eigs, key=lambda item: item[1])
            violations.append(
                f"ODE_EXPLICIT_STABILITY_VIOLATION: method={m} unstable at dt={dt:.6g} "
                f"(lambda={worst_lam}, |R(z)|={worst_amp:.4f} > 1.0; dt_max_fe={dt_max_fe:.6g}, "
                f"dt_max_rk4={dt_max_rk4:.6g})"
            )
        if stiffness_ratio > stiffness_threshold and m in ("forward_euler", "fe", "euler", "rk4") and unstable_eigs:
            violations.append(
                f"STIFF_ODE_EXPLICIT_TRAP: stiffness ratio SR={stiffness_ratio:.1f} > {stiffness_threshold:.0f} "
                f"requires implicit solver (BDF / Radau / Rosenbrock)"
            )
        return violations, metrics

    def audit(self, spec: Dict[str, Any]) -> NumericalStabilityAuditResult:
        violations: List[str] = []
        metrics: Dict[str, Any] = {}

        if "cfl" in spec:
            c = spec["cfl"]
            v, m = self.check_cfl(
                velocities=c["velocities"],
                spacings=c["spacings"],
                dt=float(c["dt"]),
                scheme=c.get("scheme", "upwind"),
                compressible=bool(c.get("compressible", False)),
                gamma=float(c.get("gamma", 1.4)),
                r_gas=float(c.get("r_gas", 287.12)),
                temp_k=c.get("temp_k"),
                cfl_limit=float(c.get("cfl_limit", 1.0)),
            )
            violations.extend(v)
            metrics["cfl"] = m

        if "diffusion" in spec:
            d = spec["diffusion"]
            v, m = self.check_diffusion(
                alpha=float(d["alpha"]),
                spacings=d["spacings"],
                dt=float(d["dt"]),
                scheme=d.get("scheme", "ftcs"),
            )
            violations.extend(v)
            metrics["diffusion"] = m

        if "peclet" in spec:
            p = spec["peclet"]
            v, m = self.check_cell_peclet(
                velocity=float(p["velocity"]),
                dx=float(p["dx"]),
                alpha=float(p["alpha"]),
                scheme=p.get("scheme", "central"),
            )
            violations.extend(v)
            metrics["peclet"] = m

        if "ode" in spec:
            o = spec["ode"]
            v, m = self.check_ode_stability(
                eigenvalues=o["eigenvalues"],
                dt=float(o["dt"]),
                method=o.get("method", "rk4"),
                stiffness_threshold=float(o.get("stiffness_threshold", 1000.0)),
            )
            violations.extend(v)
            metrics["ode"] = m

        return NumericalStabilityAuditResult(passed=not violations, violations=violations, metrics=metrics)


# ============================================================================
# 3. Roache 3-Grid Convergence Index (GCI) Validator (Celik et al. 2008)
# ============================================================================


@dataclass(frozen=True)
class GCIReport:
    passed: bool
    regime: str  # monotonic_convergence | oscillatory_convergence | monotonic_divergence | oscillatory_divergence | exact_or_stagnant | degenerate
    p_observed: Optional[float]
    f_richardson: Optional[float]
    e21_rel_pct: Optional[float]
    gci_fine_pct: Optional[float]
    gci_coarse_pct: Optional[float]
    asymptotic_ratio: Optional[float]
    reasons: Tuple[str, ...]
    repair_advice: Tuple[str, ...] = ()


class GridConvergenceGCIValidator:
    """Black-box 3-grid Richardson Extrapolation / Roache GCI verifier (Celik et al. 2008)."""

    def __init__(
        self,
        *,
        fs: float = 1.25,
        min_order_p: float = 1.0,
        max_order_p: float = 8.0,
        max_gci_pct: float = 5.0,
        min_refinement_ratio: float = 1.1,
        eps: float = 1e-12,
        check_asymptotic: bool = False,
        asymptotic_tol: float = 0.25,
    ) -> None:
        self.fs = fs
        self.min_order_p = min_order_p
        self.max_order_p = max_order_p
        self.max_gci_pct = max_gci_pct
        self.min_refinement_ratio = min_refinement_ratio
        self.eps = eps
        self.check_asymptotic = check_asymptotic
        self.asymptotic_tol = asymptotic_tol

    def _solve_order_celik(self, e32: float, e21: float, r21: float, r32: float) -> Optional[float]:
        s = 1.0 if (e32 / e21) > 0.0 else -1.0
        log_r21 = math.log(r21)
        ratio = abs(e32 / e21)
        if ratio <= 0.0:
            return None
        p = abs(math.log(ratio)) / log_r21
        if abs(r21 - r32) <= 1e-9:
            return p
        for _ in range(100):
            num = (r21 ** p) - s
            den = (r32 ** p) - s
            if num <= 0.0 or den <= 0.0:
                return None
            p_next = abs(math.log(ratio) + math.log(num / den)) / log_r21
            if not math.isfinite(p_next):
                return None
            if abs(p_next - p) < 1e-8:
                return p_next
            p = 0.5 * p + 0.5 * p_next
        return p

    def validate(
        self,
        f3: float,
        f2: float,
        f1: float,
        r: float = 2.0,
        *,
        r32: Optional[float] = None,
    ) -> GCIReport:
        reasons: List[str] = []
        advice: List[str] = []
        r21 = float(r)
        r_coarse = float(r32) if r32 is not None else r21

        if not all(math.isfinite(x) for x in (f3, f2, f1, r21, r_coarse)):
            return GCIReport(False, "degenerate", None, None, None, None, None, None, ("non-finite input",))
        if r21 < self.min_refinement_ratio or r_coarse < self.min_refinement_ratio:
            return GCIReport(
                False,
                "degenerate",
                None,
                None,
                None,
                None,
                None,
                None,
                (f"refinement ratio < {self.min_refinement_ratio}",),
            )

        e32 = f3 - f2
        e21 = f2 - f1
        if abs(e21) <= self.eps:
            if abs(e32) <= self.eps:
                return GCIReport(
                    True,
                    "exact_or_stagnant",
                    None,
                    f1,
                    0.0,
                    0.0,
                    0.0,
                    1.0,
                    (),
                    ("Verify PDE residual/conservation independently (convergence != correctness).",),
                )
            return GCIReport(
                False,
                "exact_or_stagnant",
                None,
                f1,
                0.0,
                None,
                None,
                None,
                ("|f2 - f1| ~ 0 while |f3 - f2| > 0; check iterative stagnation or round-off",),
            )

        conv_ratio = e21 / e32 if abs(e32) > self.eps else math.inf
        if conv_ratio < 0.0:
            regime = "oscillatory_convergence" if abs(conv_ratio) < 1.0 else "oscillatory_divergence"
        elif 0.0 < conv_ratio < 1.0:
            regime = "monotonic_convergence"
        else:
            regime = "monotonic_divergence"

        if regime == "monotonic_divergence":
            return GCIReport(
                False,
                regime,
                None,
                None,
                None,
                None,
                None,
                None,
                (f"monotonic divergence: R=(f2-f1)/(f3-f2)={conv_ratio:.4f} >= 1",),
                ("Audit discretization stability (CFL/Fo/Pe) and boundary conditions before refining mesh.",),
            )
        if regime == "oscillatory_divergence":
            return GCIReport(
                False,
                regime,
                None,
                None,
                None,
                None,
                None,
                None,
                (f"oscillatory divergence: R={conv_ratio:.4f} <= -1",),
                ("Switch to stabilized/upwind or implicit time-stepping; mesh refinement alone will diverge.",),
            )

        p = self._solve_order_celik(e32, e21, r21, r_coarse)
        if p is None or not math.isfinite(p) or p <= 0.0:
            return GCIReport(False, regime, p, None, None, None, None, None, ("invalid observed order p",))

        denom_f = (r21 ** p) - 1.0
        denom_c = (r_coarse ** p) - 1.0
        if denom_f <= self.eps or denom_c <= self.eps:
            return GCIReport(False, regime, p, None, None, None, None, None, ("degenerate r^p - 1 denominator",))

        f_ext = f1 + (f1 - f2) / denom_f
        e21_rel = abs(f2 - f1) / max(abs(f1), self.eps)
        e32_rel = abs(f3 - f2) / max(abs(f2), self.eps)
        gci_fine_pct = 100.0 * self.fs * e21_rel / denom_f
        gci_coarse_pct = 100.0 * self.fs * e32_rel / denom_c
        asym_ratio = ((r21 ** p) * gci_fine_pct / gci_coarse_pct) if gci_coarse_pct > self.eps else None

        if regime == "oscillatory_convergence":
            reasons.append(f"oscillatory convergence detected (R={conv_ratio:.4f})")
            advice.append("Inspect mesh skewness/limiters; do not rely on single-point Richardson extrapolation.")
        if p < self.min_order_p:
            reasons.append(f"sub-first-order accuracy degradation: p={p:.3f} < {self.min_order_p:.2f}")
            advice.append("Upgrade discretization/flux scheme (AutoPDE: refinement alone cannot fix a broken scheme).")
        if p > self.max_order_p:
            reasons.append(f"suspiciously high observed order: p={p:.3f} > {self.max_order_p:.2f}")
        if gci_fine_pct > self.max_gci_pct:
            reasons.append(f"excessive discretization error: GCI_fine={gci_fine_pct:.3f}% > {self.max_gci_pct:.2f}%")
            advice.append("Refine mesh or upgrade scheme order until GCI_fine <= target tolerance.")
        if self.check_asymptotic and asym_ratio is not None and abs(asym_ratio - 1.0) > self.asymptotic_tol:
            reasons.append(f"outside asymptotic range: ratio={asym_ratio:.3f}")

        if not reasons:
            advice.append("Pair GCI pass with independent PDE residual / conservation check (arXiv:2611.31211).")

        return GCIReport(
            passed=not reasons,
            regime=regime,
            p_observed=p,
            f_richardson=f_ext,
            e21_rel_pct=100.0 * e21_rel,
            gci_fine_pct=gci_fine_pct,
            gci_coarse_pct=gci_coarse_pct,
            asymptotic_ratio=asym_ratio,
            reasons=tuple(reasons),
            repair_advice=tuple(advice),
        )


# ============================================================================
# 4. Live Guard Hook for APEX-HERMES v10 / v12 gate_verifier & unified_engine
# ============================================================================


def run_wave52_control_numstab_gci_guard(
    *,
    control_spec: Optional[Dict[str, Any]] = None,
    numstab_spec: Optional[Dict[str, Any]] = None,
    gci_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Wave 52 deterministic guard for control stability, ODE/PDE stability, and Roache GCI."""
    blocking_errors: List[Dict[str, Any]] = []
    repair_hints: List[str] = []
    metrics: Dict[str, Any] = {}

    if control_spec is not None:
        c_res = ClassicalControlStabilityVerifier().audit(control_spec)
        metrics["control"] = c_res.metrics
        if not c_res.passed:
            blocking_errors.append({
                "code": "CONTROL_STABILITY_OR_BODE_FAIL",
                "details": c_res.violations,
            })
            repair_hints.append(
                "VERIFIED_MECHANISM: Verify closed-loop Routh-Hurwitz (1+G(s)H(s)=0), use 20*log10 for Bode GM (dB), "
                "PM = 180 + angle(L(jw_gc)), and guard underdamped formulas to 0 < zeta < 1."
            )

    if numstab_spec is not None:
        n_res = NumericalStabilityVerifier().audit(numstab_spec)
        metrics["numstab"] = n_res.metrics
        if not n_res.passed:
            blocking_errors.append({
                "code": "ODE_PDE_NUMERICAL_STABILITY_FAIL",
                "details": n_res.violations,
            })
            repair_hints.append(
                "VERIFIED_MECHANISM: Enforce multi-D/acoustic CFL <= 1.0, d-D FTCS Fo_sum <= 0.5 (1/(2d) isotropic), "
                "Cell Peclet <= 2.0 for central differencing, and implicit solvers for stiff ODEs (SR > 1000)."
            )

    if gci_spec is not None:
        validator = GridConvergenceGCIValidator(
            fs=float(gci_spec.get("fs", 1.25)),
            min_order_p=float(gci_spec.get("min_order_p", 1.0)),
            max_gci_pct=float(gci_spec.get("max_gci_pct", 5.0)),
            check_asymptotic=bool(gci_spec.get("check_asymptotic", False)),
        )
        g_rep = validator.validate(
            f3=float(gci_spec["f3"]),
            f2=float(gci_spec["f2"]),
            f1=float(gci_spec["f1"]),
            r=float(gci_spec.get("r", 2.0)),
            r32=gci_spec.get("r32"),
        )
        metrics["gci"] = {
            "passed": g_rep.passed,
            "regime": g_rep.regime,
            "p_observed": g_rep.p_observed,
            "f_richardson": g_rep.f_richardson,
            "gci_fine_pct": g_rep.gci_fine_pct,
            "asymptotic_ratio": g_rep.asymptotic_ratio,
        }
        if not g_rep.passed:
            blocking_errors.append({
                "code": "GRID_CONVERGENCE_GCI_FAIL",
                "details": list(g_rep.reasons),
            })
            repair_hints.append(
                "VERIFIED_MECHANISM: " + (" ".join(g_rep.repair_advice) or "Fix discretization convergence before accepting solution.")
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
    ctrl = ClassicalControlStabilityVerifier()

    # 1A. Routh-Hurwitz Benchmark (UW ME 545 / Nise §6.1-6.5): s^3 + 18s^2 + 77s + K = 0
    rh_stable = ctrl.routh_hurwitz([1, 18, 77, 1000])
    assert rh_stable["status"] == "asymptotically_stable" and rh_stable["rhp_poles"] == 0
    rh_marg = ctrl.routh_hurwitz([1, 18, 77, 1386])
    assert rh_marg["status"] == "marginally_stable_or_symmetric" and rh_marg["has_all_zero_row"]
    assert abs(rh_marg["omega_osc_rad_s"] - math.sqrt(77.0)) < 1e-6
    rh_unstab = ctrl.routh_hurwitz([1, 18, 77, 1800])
    assert rh_unstab["status"] == "unstable" and rh_unstab["rhp_poles"] == 2
    # Special case (a): zero in first column -> s^5 + 2s^4 + 3s^3 + 6s^2 + 5s + 3 = 0 -> 2 RHP poles
    rh_eps = ctrl.routh_hurwitz([1, 2, 3, 6, 5, 3])
    assert rh_eps["used_epsilon_case"] and rh_eps["rhp_poles"] == 2 and rh_eps["status"] == "unstable"

    # 1B. 2nd-Order Step Response Benchmark (Zhu Ex. 3.10, K=10): wn=sqrt(825), zeta=5/sqrt(825)
    wn10 = math.sqrt(825.0)
    z10 = 5.0 / wn10
    v_so, m_so = ctrl.verify_second_order_step(
        z10,
        wn10,
        reported={"pct_os": 57.39, "t_p": 0.1111, "t_s_2pct": 0.80, "t_s_5pct": 0.60},
    )
    assert not v_so and abs(m_so["pct_os"] - 57.3865) < 0.01
    # Sabotage: overdamped zeta=1.2 claiming 15% overshoot
    v_over, _ = ctrl.verify_second_order_step(1.2, 10.0, reported={"pct_os": 15.0})
    assert any("OVERDAMPED_UNDERDAMPED_FORMULA_TRAP" in x for x in v_over)

    # 1C. Bode GM/PM Benchmark (Iqbal Ex. 6.2.3): L(s) = 2 / (s(s+1)(s+2)) = 2 / (s^3 + 3s^2 + 2s)
    v_bd, m_bd = ctrl.verify_bode_margins(
        [2.0], [1.0, 3.0, 2.0, 0.0], reported={"gm_db": 9.5424, "pm_deg": 32.6131}
    )
    assert not v_bd
    assert abs(m_bd["w_pc"] - math.sqrt(2.0)) < 1e-3
    assert abs(m_bd["gm_db"] - 9.5424) < 0.02
    assert abs(m_bd["pm_deg"] - 32.6131) < 0.05
    # Sabotage: 10*log10 GM trap (4.7712 dB) + PM sign trap (327.39 deg)
    v_bd_bad, _ = ctrl.verify_bode_margins(
        [2.0], [1.0, 3.0, 2.0, 0.0], reported={"gm_db": 4.7712, "pm_deg": 327.39}
    )
    assert any("BODE_GM_10LOG10_TRAP" in x for x in v_bd_bad)
    assert any("BODE_PM_SIGN_TRAP" in x for x in v_bd_bad)

    # 1D. Nyquist aliasing trap (1110 Hz sampled at 1000 Hz folds to 110 Hz)
    v_nq, m_nq = ctrl.verify_nyquist_sampling(1110.0, 1000.0)
    assert any("NYQUIST_ALIASING_VIOLATION" in x for x in v_nq) and abs(m_nq["aliased_hz"] - 110.0) < 1e-6

    # 2. Numerical Stability Benchmarks (Trefethen / MIT 2.29 / NASA NAS)
    ns = NumericalStabilityVerifier()
    # 2A. Air at 20C compressible acoustic CFL trap
    v_cfl, m_cfl = ns.check_cfl(
        velocities=[30.0, 10.0], spacings=[0.003, 0.003], dt=60e-6, compressible=True, temp_k=293.15
    )
    assert abs(m_cfl["cfl_sum"] - 0.8) < 1e-6
    assert abs(m_cfl["cfl_acoustic_1d"] - 7.4655) < 0.01
    assert any("CFL_ACOUSTIC_VIOLATION" in x for x in v_cfl)
    # 2B. 3D Copper FTCS Fourier trap (k=400, rho=8960, cp=385, dx=0.005)
    alpha_cu = 400.0 / (8960.0 * 385.0)
    v_diff_ok, m_diff_ok = ns.check_diffusion(alpha_cu, [0.005, 0.005, 0.005], dt=0.035)
    assert not v_diff_ok and abs(m_diff_ok["dt_max_ftcs"] - 0.035933) < 1e-4
    v_diff_bad, _ = ns.check_diffusion(alpha_cu, [0.005, 0.005, 0.005], dt=0.1078)
    assert any("FTCS_DIFFUSION_UNSTABLE" in x for x in v_diff_bad)
    # 2C. Cell Peclet trap (Pe = 4285.7 >> 2.0)
    v_pe, m_pe = ns.check_cell_peclet(30.0, 0.003, 2.1e-5, scheme="central")
    assert any("CELL_PECLET_VIOLATION" in x for x in v_pe) and abs(m_pe["pe_cell"] - 4285.71) < 0.1
    # 2D. Stiff 2-mode ODE (lambda = -1, -1800, SR=1800): RK4 fails at dt=2ms, passes at dt=1.5ms
    v_ode_ok, m_ode_ok = ns.check_ode_stability([-1.0, -1800.0], dt=1.5e-3, method="rk4")
    assert not v_ode_ok and abs(m_ode_ok["stiffness_ratio"] - 1800.0) < 1e-6
    v_ode_bad, _ = ns.check_ode_stability([-1.0, -1800.0], dt=2.0e-3, method="rk4")
    assert any("ODE_EXPLICIT_STABILITY_VIOLATION" in x for x in v_ode_bad)
    assert any("STIFF_ODE_EXPLICIT_TRAP" in x for x in v_ode_bad)

    # 3. Roache 3-Grid Convergence Index (GCI) Benchmarks (Celik et al. 2008 Table 1)
    gci = GridConvergenceGCIValidator()
    r1 = gci.validate(5.863, 5.972, 6.063, r=1.5, r32=4.0 / 3.0)
    assert r1.passed and abs(r1.p_observed - 1.534) < 0.01 and abs(r1.gci_fine_pct - 2.175) < 0.02
    r2 = gci.validate(10.6050, 10.7250, 10.7880, r=2.0, r32=2.143)
    assert not r2.passed and abs(r2.p_observed - 0.752) < 0.01
    r3 = gci.validate(1.16, 1.04, 1.01, r=2.0)
    assert r3.passed and abs(r3.p_observed - 2.0) < 1e-6 and abs(r3.f_richardson - 1.0) < 1e-6
    r_div = gci.validate(1.0, 1.2, 0.8, r=2.0)
    assert not r_div.passed and r_div.regime == "oscillatory_divergence"

    # 4. Unified Wave 52 Guard E2E (clean + sabotaged)
    clean_guard = run_wave52_control_numstab_gci_guard(
        control_spec={
            "routh_coeffs": [1, 18, 77, 1000],
            "expected_stable": True,
            "bode": {"num": [2.0], "den": [1.0, 3.0, 2.0, 0.0], "reported": {"gm_db": 9.5424, "pm_deg": 32.6131}},
        },
        numstab_spec={
            "diffusion": {"alpha": alpha_cu, "spacings": [0.005, 0.005, 0.005], "dt": 0.035},
            "ode": {"eigenvalues": [-1.0, -1800.0], "dt": 1.5e-3, "method": "rk4"},
        },
        gci_spec={"f3": 1.16, "f2": 1.04, "f1": 1.01, "r": 2.0},
    )
    assert clean_guard["passed"], f"Clean guard failed: {clean_guard}"

    sab_guard = run_wave52_control_numstab_gci_guard(
        control_spec={
            "routh_coeffs": [1, 18, 77, 1800],
            "expected_stable": True,
            "bode": {"num": [2.0], "den": [1.0, 3.0, 2.0, 0.0], "reported": {"gm_db": 4.7712, "pm_deg": 327.39}},
        },
        numstab_spec={
            "cfl": {"velocities": [30.0, 10.0], "spacings": [0.003, 0.003], "dt": 60e-6, "compressible": True, "temp_k": 293.15},
            "diffusion": {"alpha": alpha_cu, "spacings": [0.005, 0.005, 0.005], "dt": 0.1078},
            "peclet": {"velocity": 30.0, "dx": 0.003, "alpha": 2.1e-5, "scheme": "central"},
            "ode": {"eigenvalues": [-1.0, -1800.0], "dt": 2.0e-3, "method": "rk4"},
        },
        gci_spec={"f3": 10.6050, "f2": 10.7250, "f1": 10.7880, "r": 2.0, "r32": 2.143},
    )
    codes = {e["code"] for e in sab_guard["blocking_errors"]}
    assert not sab_guard["passed"] and codes == {
        "CONTROL_STABILITY_OR_BODE_FAIL",
        "ODE_PDE_NUMERICAL_STABILITY_FAIL",
        "GRID_CONVERGENCE_GCI_FAIL",
    }
    print("WAVE 52 SELFTESTS PASSED (Control Routh/Bode/2ndOrder/Nyquist + ODE/PDE CFL/Fo/Pe/Stiff + Roache GCI)")


if __name__ == "__main__":
    _run_selftests()
