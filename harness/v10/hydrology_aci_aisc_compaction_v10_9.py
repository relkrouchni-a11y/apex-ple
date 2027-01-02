#!/usr/bin/env python3
"""
APEX-HERMES v10.9 (Wave 24) — Hydrology/Hydraulics + ACI 318-19/25 & AISC 360-22
+ Zero-LLM Supersession Context Compactor (TokenPilot + Contexture + Compact-Bench).

Grounded in Cycle #9 non-Kaggle engineering & AI research:
  1. HydrologyAndOpenChannelVerifier:
     - Rational Method (US exact 1.008333 vs rounded 1.0 vs SI /360; FHWA HEC-22 <200 ac guard).
     - NRCS/SCS Curve Number (NEH Part 630 Subpart H, Aug 2025): mandatory P <= Ia => Q = 0 guard,
       Woodward CN_0.20 -> CN_0.05 conversion, and subarea-volume vs composite-CN trap audit.
     - Manning's circular pipe partial-full hydraulics (US 1.485919 vs SI 1.0, exact Q_max/Q_full=1.07571
       at y/D=0.9382, V_max/V_full=1.14003 at y/D=0.8128, non-monotonic two-root / surcharge detector,
       self-cleansing >= 2.0-3.0 ft/s and scour <= 10.0 ft/s checks).
     - Modified Puls (Storage-Indication) level-pool detention routing with mass-balance & receding-limb checks.
  2. Aci318AndAisc360Verifier:
     - ACI 318-19/25 RC: Whitney beta_1, net tensile strain epsilon_t & Grade-60/80/100 phi transition
       (catching legacy ACI 318-14 fixed 0.005 trap), optional ACI 318-25 §21.2.2.3 axial phi cap,
       As,min check, and two-way punching shear with size-effect lambda_s = min(sqrt(2/(1+d/10)), 1.0)
       plus ACI 318-25 closely-spaced pile-cap/mat exemption.
     - AISC 360-22 Steel Connections (LRFD): Block shear rupture (§J4.3 Eq. J4-5, effective hole db+1/8 in),
       bolt bearing & tearout (§J3.11 Eq. J3-6a..f, standard hole db+1/16 in), and fillet weld effective
       throat (0.707*w*L, §J2.4, conservative kds=1.0 default).
  3. SupersessionContextCompactor:
     - TokenPilot (arXiv:2606.17016v2): 600/400 head/tail truncation + SHA-256 artifact registry with recovery.
     - Contexture (arXiv:2611.26980v1): zero-LLM tool-operation supersession (failed tests retained until
       same target passes; grace_rounds=2; KV-cache batch eviction gate).
     - Compact-Bench (arXiv:2610.31710v2) & Lost in Compaction (arXiv:2603.01423): compaction-exempt
       mechanical anchor_index preserving negative constraints and critical engineering numbers.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple


# =============================================================================
# 1. HYDROLOGY, STORMWATER & OPEN-CHANNEL HYDRAULICS VERIFIER
# =============================================================================


class HydrologyAndOpenChannelVerifier:
    """Deterministic verifier for Rational Method, NRCS CN, Manning circular pipes, and Modified Puls."""

    US_EXACT_RATIONAL = 43560.0 / (12.0 * 3600.0)  # 1.0083333333...
    MANNING_K_US = 1.485919
    MANNING_K_SI = 1.0
    CIRCULAR_Y_OVER_D_QMAX = 0.9382
    CIRCULAR_QMAX_RATIO = 1.07571
    CIRCULAR_Y_OVER_D_VMAX = 0.8128
    CIRCULAR_VMAX_RATIO = 1.14003

    @classmethod
    def rational_peak(
        cls,
        C: float,
        intensity: float,
        area: float,
        units: str = "US_exact",
    ) -> Dict[str, Any]:
        if not (0.0 < C <= 1.0):
            raise ValueError(f"Runoff coefficient C out of (0, 1]: {C}")
        if intensity < 0.0 or area < 0.0:
            raise ValueError("Intensity and area must be non-negative.")

        warnings: List[str] = []
        if units == "US_std":
            q = C * intensity * area
            q_unit = "cfs"
            if area > 200.0:
                warnings.append(f"Area {area} ac exceeds FHWA HEC-22 200 ac Rational Method limit.")
        elif units == "US_exact":
            q = cls.US_EXACT_RATIONAL * C * intensity * area
            q_unit = "cfs"
            if area > 200.0:
                warnings.append(f"Area {area} ac exceeds FHWA HEC-22 200 ac Rational Method limit.")
        elif units == "SI":
            q = (C * intensity * area) / 360.0
            q_unit = "m3/s"
            if area > 80.0:
                warnings.append(f"Area {area} ha exceeds FHWA HEC-22 80 ha Rational Method limit.")
        else:
            raise ValueError(f"Unknown units '{units}'; expected 'US_exact', 'US_std', or 'SI'.")

        return {
            "Q": q,
            "units": q_unit,
            "exact_vs_std_delta_pct": ((cls.US_EXACT_RATIONAL - 1.0) * 100.0) if units.startswith("US") else 0.0,
            "warnings": warnings,
        }

    @staticmethod
    def convert_cn_020_to_005(cn_020: float) -> float:
        """Woodward et al. (2012) conversion from standard lambda=0.20 CN to lambda=0.05 CN."""
        if not (0.0 < cn_020 <= 100.0):
            raise ValueError(f"CN out of (0, 100]: {cn_020}")
        if cn_020 == 100.0:
            return 100.0
        return 100.0 / (1.879 * ((100.0 / cn_020 - 1.0) ** 1.15) + 1.0)

    @staticmethod
    def nrcs_cn_runoff(
        P: float,
        CN: float,
        lam: float = 0.20,
        si_mm: bool = False,
    ) -> Dict[str, Any]:
        """NRCS/SCS CN runoff with mandatory P <= Ia => Q = 0 guard."""
        if P < 0.0:
            raise ValueError(f"Rainfall P must be >= 0, got {P}")
        if not (0.0 < CN <= 100.0):
            raise ValueError(f"CN out of (0, 100]: {CN}")
        if CN == 100.0:
            return {"Q": P, "S": 0.0, "Ia": 0.0, "below_Ia_guarded": False, "spurious_unguarded_Q": P}

        S = (25400.0 / CN - 254.0) if si_mm else (1000.0 / CN - 10.0)
        Ia = lam * S
        denom = P - Ia + S
        unguarded_q = ((P - Ia) ** 2 / denom) if abs(denom) > 1e-12 else float("nan")

        if P <= Ia:
            return {
                "Q": 0.0,
                "S": S,
                "Ia": Ia,
                "below_Ia_guarded": True,
                "spurious_unguarded_Q": unguarded_q,
            }
        return {
            "Q": unguarded_q,
            "S": S,
            "Ia": Ia,
            "below_Ia_guarded": False,
            "spurious_unguarded_Q": unguarded_q,
        }

    @classmethod
    def audit_composite_cn_trap(
        cls,
        P: float,
        areas: Sequence[float],
        cns: Sequence[float],
        lam: float = 0.20,
        si_mm: bool = False,
    ) -> Dict[str, Any]:
        """Compare true area-weighted runoff volume vs naive composite-CN runoff."""
        if len(areas) != len(cns) or not areas:
            raise ValueError("areas and cns must be non-empty sequences of equal length.")
        total_area = sum(areas)
        if total_area <= 0.0:
            raise ValueError("Total area must be positive.")

        cn_weighted = sum(a * cn for a, cn in zip(areas, cns)) / total_area
        q_true_vol = sum(
            a * cls.nrcs_cn_runoff(P, cn, lam=lam, si_mm=si_mm)["Q"]
            for a, cn in zip(areas, cns)
        ) / total_area
        q_composite_cn = cls.nrcs_cn_runoff(P, cn_weighted, lam=lam, si_mm=si_mm)["Q"]

        if q_true_vol > 1e-12:
            underestimate_pct = max(0.0, (q_true_vol - q_composite_cn) / q_true_vol * 100.0)
        else:
            underestimate_pct = 0.0

        cn_spread = max(cns) - min(cns)
        trap_triggered = (underestimate_pct > 5.0) or (cn_spread > 5.0 and P < (101.6 if si_mm else 4.0))
        return {
            "Q_true_subarea_weighted": q_true_vol,
            "Q_naive_composite_CN": q_composite_cn,
            "CN_weighted": cn_weighted,
            "CN_spread": cn_spread,
            "underestimate_pct": underestimate_pct,
            "composite_cn_trap_triggered": trap_triggered,
        }

    @classmethod
    def manning_circular_pipe(
        cls,
        D: float,
        y: float,
        n: float,
        S0: float,
        si: bool = False,
        service: str = "storm",
    ) -> Dict[str, Any]:
        """Partial-full circular pipe Manning hydraulics with surcharge & velocity checks."""
        if D <= 0.0 or n <= 0.0 or S0 <= 0.0:
            raise ValueError("D, n, and S0 must be strictly positive.")
        if y < 0.0 or y > D + 1e-12:
            raise ValueError(f"Flow depth y={y} outside gravity range [0, D={D}] (surcharged or negative).")
        y_clamped = min(y, D)
        k = cls.MANNING_K_SI if si else cls.MANNING_K_US

        # Full-pipe reference
        A_full = math.pi * (D ** 2) / 4.0
        P_full = math.pi * D
        R_full = D / 4.0
        V_full = (k / n) * (R_full ** (2.0 / 3.0)) * math.sqrt(S0)
        Q_full = A_full * V_full

        if y_clamped == 0.0:
            return {
                "y_over_D": 0.0, "theta_rad": 0.0, "A": 0.0, "P": 0.0, "R": 0.0,
                "V": 0.0, "Q": 0.0, "Q_full": Q_full, "V_full": V_full,
                "Q_ratio": 0.0, "V_ratio": 0.0, "non_monotonic_zone": False,
                "warnings": ["Zero flow depth."],
            }

        if abs(y_clamped - D) <= 1e-12:
            theta = 2.0 * math.pi
            A, P, R, V, Q = A_full, P_full, R_full, V_full, Q_full
        else:
            cos_arg = max(-1.0, min(1.0, 1.0 - 2.0 * y_clamped / D))
            theta = 2.0 * math.acos(cos_arg)
            A = (D ** 2 / 8.0) * (theta - math.sin(theta))
            P = 0.5 * D * theta
            R = A / P
            V = (k / n) * (R ** (2.0 / 3.0)) * math.sqrt(S0)
            Q = A * V

        y_over_D = y_clamped / D
        warnings: List[str] = []
        if S0 > 0.25:
            warnings.append(f"Slope S0={S0} unusually steep — verify slope was not entered as percent.")
        non_monotonic = y_over_D > 0.82
        if y_over_D > cls.CIRCULAR_Y_OVER_D_QMAX:
            warnings.append(
                f"y/D={y_over_D:.4f} > 0.9382: beyond peak gravity capacity (Q_max = 1.0757*Q_full); unstable/surcharge zone."
            )

        # Velocity checks
        v_min_fps = {"sanitary": 2.0, "combined": 2.5, "storm": 3.0}.get(service, 2.0)
        v_min = v_min_fps * 0.3048 if si else v_min_fps
        v_max = 3.0 if si else 10.0
        if V < v_min:
            warnings.append(f"Velocity V={V:.3f} below {service} self-cleansing min ({v_min:.2f}).")
        if V > v_max:
            warnings.append(f"Velocity V={V:.3f} exceeds typical scour/abrasion cap ({v_max:.2f}).")

        return {
            "y_over_D": y_over_D,
            "theta_rad": theta,
            "A": A,
            "P": P,
            "R": R,
            "V": V,
            "Q": Q,
            "Q_full": Q_full,
            "V_full": V_full,
            "Q_max_gravity": Q_full * cls.CIRCULAR_QMAX_RATIO,
            "Q_ratio": Q / Q_full,
            "V_ratio": V / V_full,
            "non_monotonic_zone": non_monotonic,
            "warnings": warnings,
        }

    @staticmethod
    def modified_puls_route(
        inflow: Sequence[float],
        dt_s: float,
        S_table_vol: Sequence[float],
        O_table_flow: Sequence[float],
        S0_vol: float = 0.0,
        O0_flow: float = 0.0,
    ) -> Dict[str, Any]:
        """Pure-Python Modified Puls (Storage-Indication) level-pool detention routing."""
        if len(inflow) < 2:
            raise ValueError("Inflow hydrograph needs at least 2 points.")
        if len(S_table_vol) != len(O_table_flow) or len(S_table_vol) < 2:
            raise ValueError("S_table_vol and O_table_flow must have equal length >= 2.")
        if dt_s <= 0.0:
            raise ValueError("dt_s must be positive.")

        ind_table = [2.0 * s / dt_s + o for s, o in zip(S_table_vol, O_table_flow)]
        for i in range(1, len(ind_table)):
            if ind_table[i] <= ind_table[i - 1]:
                raise ValueError("Storage-indication curve (2S/dt + O) must be strictly increasing.")

        def _interp(x: float, xs: List[float], ys: Sequence[float]) -> float:
            if x <= xs[0]:
                return float(ys[0])
            if x >= xs[-1]:
                raise ValueError(f"Storage-indication {x:.3f} exceeds table max {xs[-1]:.3f} (overtopping).")
            for idx in range(len(xs) - 1):
                if xs[idx] <= x <= xs[idx + 1]:
                    frac = (x - xs[idx]) / (xs[idx + 1] - xs[idx])
                    return float(ys[idx] + frac * (ys[idx + 1] - ys[idx]))
            return float(ys[-1])

        outflow: List[float] = [float(O0_flow)]
        rhs_prev = 2.0 * S0_vol / dt_s - O0_flow
        for t in range(len(inflow) - 1):
            ind_next = inflow[t] + inflow[t + 1] + rhs_prev
            o_next = _interp(ind_next, ind_table, O_table_flow)
            outflow.append(o_next)
            rhs_prev = ind_next - 2.0 * o_next

        S_end = 0.5 * dt_s * (rhs_prev + outflow[-1])
        vol_in = sum(0.5 * (inflow[i] + inflow[i + 1]) * dt_s for i in range(len(inflow) - 1))
        vol_out = sum(0.5 * (outflow[i] + outflow[i + 1]) * dt_s for i in range(len(outflow) - 1))
        mass_err_pct = abs(vol_in - (vol_out + S_end - S0_vol)) / max(vol_in, 1e-12) * 100.0

        peak_in = max(inflow)
        peak_out = max(outflow)
        t_peak_in = inflow.index(peak_in)
        t_peak_out = outflow.index(peak_out)
        peak_attenuated = (peak_out <= peak_in + 1e-9) and (t_peak_out >= t_peak_in)

        return {
            "outflow": outflow,
            "peak_inflow": peak_in,
            "peak_outflow": peak_out,
            "attenuation_pct": ((peak_in - peak_out) / max(peak_in, 1e-12)) * 100.0,
            "S_end_vol": S_end,
            "mass_balance_error_pct": mass_err_pct,
            "receding_limb_peak_ok": peak_attenuated,
        }


# =============================================================================
# 2. ACI 318-19/25 REINFORCED CONCRETE & AISC 360-22 STEEL CONNECTIONS VERIFIER
# =============================================================================


class Aci318AndAisc360Verifier:
    """Deterministic structural code verifier catching silent ACI 318-19/25 & AISC 360-22 traps."""

    @staticmethod
    def beta1_aci318(fc_psi: float) -> float:
        """ACI 318-19/25 Table 22.2.2.4.3 (psi)."""
        if fc_psi <= 0.0:
            raise ValueError(f"f'c must be positive (psi), got {fc_psi}")
        if fc_psi <= 4000.0:
            return 0.85
        if fc_psi >= 8000.0:
            return 0.65
        return 0.85 - 0.05 * ((fc_psi - 4000.0) / 1000.0)

    @staticmethod
    def phi_flexure_aci318(
        et: float,
        fy_psi: float,
        Es_psi: float = 29_000_000.0,
        spiral: bool = False,
        edition: str = "318-19",
        Pn_kips: Optional[float] = None,
        Pn_bal_kips: Optional[float] = None,
        fc_psi: Optional[float] = None,
        Ag_in2: Optional[float] = None,
    ) -> Dict[str, Any]:
        """ACI 318-19/25 Table 21.2.2 phi factor with legacy 318-14 fixed-0.005 trap detector."""
        phi_cc = 0.75 if spiral else 0.65
        ety = fy_psi / Es_psi
        et_tc = ety + 0.003

        if et <= ety:
            phi = phi_cc
            zone = "compression-controlled"
        elif et >= et_tc:
            phi = 0.90
            zone = "tension-controlled"
        else:
            phi = phi_cc + (0.90 - phi_cc) * (et - ety) / 0.003
            zone = "transition"

        # Legacy ACI 318-14 fixed 0.005 comparison
        if et <= 0.002:
            phi_legacy = phi_cc
        elif et >= 0.005:
            phi_legacy = 0.90
        else:
            phi_legacy = phi_cc + (0.90 - phi_cc) * (et - 0.002) / 0.003
        legacy_overestimate_pct = max(0.0, (phi_legacy - phi) / phi * 100.0)

        # Optional ACI 318-25 §21.2.2.3 axial upper cap
        aci25_cap_applied = False
        if edition == "318-25" and None not in (Pn_kips, Pn_bal_kips, fc_psi, Ag_in2):
            p_low = 0.10 * (fc_psi / 1000.0) * Ag_in2  # kips
            if p_low <= Pn_kips <= Pn_bal_kips and Pn_bal_kips > p_low:
                phi_cap = 0.90 - (0.90 - phi_cc) * (Pn_kips - p_low) / (Pn_bal_kips - p_low)
                if phi > phi_cap:
                    phi = phi_cap
                    aci25_cap_applied = True

        return {
            "phi": phi,
            "zone": zone,
            "epsilon_ty": ety,
            "epsilon_tc": et_tc,
            "phi_legacy_318_14": phi_legacy,
            "legacy_318_14_overestimate_pct": legacy_overestimate_pct,
            "aci318_25_axial_cap_applied": aci25_cap_applied,
            "beam_min_strain_ok": et >= 0.004,
        }

    @staticmethod
    def as_min_flexure_aci318(fc_psi: float, fy_psi: float, bw_in: float, d_in: float) -> float:
        """ACI 318-19 Cl. 9.6.1.2 minimum flexural reinforcement (in^2)."""
        return max(3.0 * math.sqrt(fc_psi) / fy_psi, 200.0 / fy_psi) * bw_in * d_in

    @staticmethod
    def punching_shear_aci318(
        fc_psi: float,
        d_in: float,
        beta: float,
        b0_in: float,
        alpha_s: int = 40,
        lam: float = 1.0,
        phi: float = 0.75,
        edition: str = "318-19",
        closely_spaced_piles_exempt: bool = False,
    ) -> Dict[str, Any]:
        """ACI 318-19/25 Table 22.6.5.2 two-way punching shear with size-effect lambda_s audit."""
        if fc_psi <= 0.0 or d_in <= 0.0 or b0_in <= 0.0 or beta < 1.0:
            raise ValueError("Require fc_psi > 0, d_in > 0, b0_in > 0, beta >= 1.0.")

        if edition == "318-25" and closely_spaced_piles_exempt:
            lambda_s = 1.0
        else:
            lambda_s = min(math.sqrt(2.0 / (1.0 + d_in / 10.0)), 1.0)

        root_fc = math.sqrt(fc_psi)
        base_factor = min(4.0, 2.0 + 4.0 / beta, 2.0 + alpha_s * d_in / b0_in)
        vc_psi = base_factor * lambda_s * lam * root_fc
        vc_no_size_psi = base_factor * 1.0 * lam * root_fc
        phi_Vc_kips = phi * vc_psi * b0_in * d_in / 1000.0
        omission_overestimate_pct = ((vc_no_size_psi / vc_psi) - 1.0) * 100.0

        return {
            "lambda_s": lambda_s,
            "vc_psi": vc_psi,
            "phi_Vc_kips": phi_Vc_kips,
            "omitting_lambda_s_overestimate_pct": omission_overestimate_pct,
        }

    @staticmethod
    def aisc_block_shear_lrfd(
        Fy_ksi: float,
        Fu_ksi: float,
        Agv_in2: float,
        Anv_in2: float,
        Ant_in2: float,
        Ubs: float = 1.0,
        phi: float = 0.75,
    ) -> Dict[str, Any]:
        """AISC 360-22 §J4.3 Eq. J4-5. Net areas must deduct dh = db + 1/8 in (§B4.3b)."""
        rn_rupture = 0.60 * Fu_ksi * Anv_in2 + Ubs * Fu_ksi * Ant_in2
        rn_yielding = 0.60 * Fy_ksi * Agv_in2 + Ubs * Fu_ksi * Ant_in2
        rn = min(rn_rupture, rn_yielding)
        governing = "shear_rupture" if rn_rupture <= rn_yielding else "shear_yielding"
        return {
            "Rn_kips": rn,
            "phi_Rn_kips": phi * rn,
            "governing_mode": governing,
            "effective_hole_rule": "dh = db + 1/8 in (AISC 360-22 §B4.3b)",
        }

    @staticmethod
    def aisc_bearing_tearout_lrfd(
        d_in: float,
        t_in: float,
        Fu_ksi: float,
        lc_in: float,
        deformation_considered: bool = True,
        long_slot_perp: bool = False,
        phi: float = 0.75,
    ) -> Dict[str, Any]:
        """AISC 360-22 §J3.11 Eq. J3-6a..f. lc uses standard hole dh_std = db + 1/16 in."""
        if long_slot_perp:
            c_tear, c_bear = 1.0, 2.0
        elif deformation_considered:
            c_tear, c_bear = 1.2, 2.4
        else:
            c_tear, c_bear = 1.5, 3.0

        rn_tearout = c_tear * lc_in * t_in * Fu_ksi
        rn_bearing = c_bear * d_in * t_in * Fu_ksi
        rn = min(rn_tearout, rn_bearing)
        return {
            "Rn_kips": rn,
            "phi_Rn_kips": phi * rn,
            "governing_mode": "tearout" if rn_tearout < rn_bearing else "bearing",
            "lc_crossover_2d_in": 2.0 * d_in,
            "hole_rule_for_lc": "dh_std = db + 1/16 in (AISC 360-22 Table J3.3)",
        }

    @staticmethod
    def aisc_fillet_weld_lrfd(
        w_in: float,
        L_in: float,
        FEXX_ksi: float = 70.0,
        theta_deg: float = 0.0,
        allow_kds: bool = False,
        phi: float = 0.75,
    ) -> Dict[str, Any]:
        """AISC 360-22 §J2.4 Eq. J2-4/J2-5. Defaults conservatively to allow_kds=False (kds=1.0)."""
        a_we = 0.707 * w_in * L_in
        k_ds = (1.0 + 0.50 * (math.sin(math.radians(theta_deg)) ** 1.5)) if allow_kds else 1.0
        rn = 0.60 * FEXX_ksi * k_ds * a_we
        return {
            "A_we_in2": a_we,
            "k_ds": k_ds,
            "Rn_kips": rn,
            "phi_Rn_kips": phi * rn,
        }


# =============================================================================
# 3. ZERO-LLM SUPERSESSION CONTEXT COMPACTOR (TokenPilot + Contexture + Compact-Bench)
# =============================================================================


@dataclass
class ToolTurnRecord:
    round_idx: int
    op_type: str       # "read", "edit", "test", "shell", "search"
    target: str        # file path, test suite name, or logical key
    content: str
    passed: Optional[bool] = None  # used when op_type == "test"
    pinned: bool = False
    superseded_by_round: Optional[int] = None
    artifact_id: Optional[str] = None


class SupersessionContextCompactor:
    """
    Zero-LLM deterministic context compactor for long-horizon Gemini 4 Neon trajectories:
      - TokenPilot (arXiv:2606.17016v2): head/tail truncation (600/400 chars) + hash artifact registry.
      - Contexture (arXiv:2611.26980v1): tool-operation supersession; failed tests are NEVER evicted
        until a later test on the same target passes; grace_rounds=2; KV-cache batch eviction gate.
      - Compact-Bench (arXiv:2610.31710v2): mechanical anchor_index pinned outside compaction zone.
    """

    def __init__(
        self,
        head_chars: int = 600,
        tail_chars: int = 400,
        grace_rounds: int = 2,
        min_evict_chars: int = 2000,
    ) -> None:
        self.head_chars = head_chars
        self.tail_chars = tail_chars
        self.grace_rounds = grace_rounds
        self.min_evict_chars = min_evict_chars
        self.records: List[ToolTurnRecord] = []
        self.artifact_registry: Dict[str, str] = {}
        self.anchor_index: Dict[str, str] = {}  # compaction-exempt key-value constraints/numbers

    def pin_anchor(self, key: str, value: str) -> None:
        """Pin a critical negative constraint or verified numerical anchor outside compaction."""
        self.anchor_index[key] = value

    def _store_artifact(self, text: str) -> str:
        aid = "art_" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
        self.artifact_registry[aid] = text
        return aid

    def recover_artifact(self, artifact_id: str) -> Optional[str]:
        """Lossless TokenPilot recovery of any truncated/evicted tool output."""
        return self.artifact_registry.get(artifact_id)

    def _truncate_head_tail(self, text: str, artifact_id: str) -> str:
        limit = self.head_chars + self.tail_chars + 80
        if len(text) <= limit:
            return text
        omitted = len(text) - self.head_chars - self.tail_chars
        return (
            f"{text[:self.head_chars]}\n"
            f"... [TRUNCATED {omitted} chars | recover('{artifact_id}')] ...\n"
            f"{text[-self.tail_chars:]}"
        )

    def append_turn(
        self,
        round_idx: int,
        op_type: str,
        target: str,
        content: str,
        passed: Optional[bool] = None,
        pinned: bool = False,
    ) -> ToolTurnRecord:
        aid = self._store_artifact(content)
        rec = ToolTurnRecord(
            round_idx=round_idx,
            op_type=op_type,
            target=target,
            content=content,
            passed=passed,
            pinned=pinned,
            artifact_id=aid,
        )
        # Apply Contexture supersession rules against earlier records
        for prev in self.records:
            if prev.pinned or prev.superseded_by_round is not None:
                continue
            if prev.target != target:
                continue
            if op_type in ("read", "edit") and prev.op_type in ("read", "edit"):
                prev.superseded_by_round = round_idx
            elif op_type == "test" and prev.op_type == "test":
                # Failed test is ONLY superseded when the same test target later PASSES
                if prev.passed is False:
                    if passed is True:
                        prev.superseded_by_round = round_idx
                else:
                    prev.superseded_by_round = round_idx

        self.records.append(rec)
        return rec

    def build_active_context(self, current_round: int) -> Dict[str, Any]:
        """
        Produce compacted active context respecting grace_rounds & KV-cache batch gate.
        Never mutates anchor_index or drops un-resolved failed tests.
        """
        evictable_indices: List[int] = []
        evictable_chars = 0
        for idx, rec in enumerate(self.records):
            if rec.pinned:
                continue
            age = current_round - rec.round_idx
            if rec.superseded_by_round is not None and age >= self.grace_rounds:
                evictable_indices.append(idx)
                evictable_chars += len(rec.content)

        # KV-cache batch gate: only trigger eviction rewrite once savings >= min_evict_chars
        apply_eviction = evictable_chars >= self.min_evict_chars
        evict_set = set(evictable_indices) if apply_eviction else set()

        rendered_turns: List[Dict[str, Any]] = []
        raw_chars = 0
        kept_chars = 0
        for idx, rec in enumerate(self.records):
            raw_chars += len(rec.content)
            if idx in evict_set:
                stub = (
                    f"[EVICTED round={rec.round_idx} {rec.op_type}:{rec.target} "
                    f"superseded_by={rec.superseded_by_round} | recover('{rec.artifact_id}')]"
                )
                kept_chars += len(stub)
                rendered_turns.append({"round": rec.round_idx, "evicted": True, "text": stub})
            else:
                text = rec.content if rec.pinned else self._truncate_head_tail(rec.content, rec.artifact_id or "")
                kept_chars += len(text)
                rendered_turns.append({"round": rec.round_idx, "evicted": False, "text": text})

        savings_pct = ((raw_chars - kept_chars) / max(raw_chars, 1)) * 100.0
        return {
            "anchor_index": dict(self.anchor_index),
            "turns": rendered_turns,
            "eviction_batch_triggered": apply_eviction,
            "evicted_count": len(evict_set),
            "raw_chars": raw_chars,
            "kept_chars": kept_chars,
            "savings_pct": savings_pct,
        }


# =============================================================================
# SELF-TEST SUITE
# =============================================================================


def run_selftest() -> None:
    # 1. Hydrology & Open-Channel Hydraulics
    rat_us = HydrologyAndOpenChannelVerifier.rational_peak(0.65, 4.0, 12.0, units="US_exact")
    rat_si = HydrologyAndOpenChannelVerifier.rational_peak(0.65, 100.0, 5.0, units="SI")
    assert abs(rat_us["Q"] - 31.46) < 0.01, f"Unexpected US exact Q: {rat_us}"
    assert abs(rat_si["Q"] - (0.65 * 100.0 * 5.0 / 360.0)) < 1e-9

    # NRCS P <= Ia guard (CN=74, P=0.5 in -> Ia=0.7027 in -> Q MUST be 0.0, unguarded ~0.01241)
    cn_low = HydrologyAndOpenChannelVerifier.nrcs_cn_runoff(0.50, 74.0)
    assert cn_low["Q"] == 0.0 and cn_low["below_Ia_guarded"] is True
    assert abs(cn_low["spurious_unguarded_Q"] - 0.01241) < 0.0002

    # Woodward CN 0.20 -> 0.05 conversion (74.0 -> ~63.93)
    cn05 = HydrologyAndOpenChannelVerifier.convert_cn_020_to_005(74.0)
    assert abs(cn05 - 63.93) < 0.05, f"Unexpected CN_0.05: {cn05}"

    # Composite CN trap (30% CN=98 + 70% CN=74 at P=1.0 in -> ~60.1% underestimate)
    comp = HydrologyAndOpenChannelVerifier.audit_composite_cn_trap(1.0, [0.30, 0.70], [98.0, 74.0])
    assert comp["composite_cn_trap_triggered"] is True
    assert abs(comp["underestimate_pct"] - 60.1) < 0.3, f"Unexpected underestimate: {comp}"

    # Manning circular pipe peak at 93.82% depth -> Q_ratio ~ 1.0757
    pipe_peak = HydrologyAndOpenChannelVerifier.manning_circular_pipe(D=2.0, y=2.0 * 0.9382, n=0.013, S0=0.005, si=False)
    assert abs(pipe_peak["Q_ratio"] - 1.0757) < 0.001, f"Unexpected Q_ratio: {pipe_peak}"
    pipe_vmax = HydrologyAndOpenChannelVerifier.manning_circular_pipe(D=2.0, y=2.0 * 0.8128, n=0.013, S0=0.005, si=False)
    assert abs(pipe_vmax["V_ratio"] - 1.1400) < 0.001, f"Unexpected V_ratio: {pipe_vmax}"

    # Modified Puls routing mass balance & attenuation
    inflow = [0.0, 20.0, 60.0, 100.0, 70.0, 40.0, 20.0, 10.0, 0.0]
    S_tab = [0.0, 20000.0, 50000.0, 100000.0, 200000.0]
    O_tab = [0.0, 15.0, 35.0, 65.0, 120.0]
    puls = HydrologyAndOpenChannelVerifier.modified_puls_route(inflow, dt_s=600.0, S_table_vol=S_tab, O_table_flow=O_tab)
    assert puls["mass_balance_error_pct"] < 1e-6, f"Mass balance error: {puls}"
    assert puls["receding_limb_peak_ok"] is True and puls["peak_outflow"] < puls["peak_inflow"]

    # 2. ACI 318-19/25 & AISC 360-22
    assert abs(Aci318AndAisc360Verifier.beta1_aci318(4000.0) - 0.85) < 1e-9
    assert abs(Aci318AndAisc360Verifier.beta1_aci318(6000.0) - 0.75) < 1e-9
    assert abs(Aci318AndAisc360Verifier.beta1_aci318(9000.0) - 0.65) < 1e-9

    # Grade 80 at et=0.005: ACI 318-19 phi=0.8368 vs legacy 0.90 (+7.6% overestimate)
    phi_g80 = Aci318AndAisc360Verifier.phi_flexure_aci318(et=0.005, fy_psi=80_000.0)
    assert abs(phi_g80["phi"] - 0.83678) < 0.0005
    assert abs(phi_g80["legacy_318_14_overestimate_pct"] - 7.55) < 0.1

    # Punching shear size effect at d=24 in: lambda_s=sqrt(2/3.4)=0.7670 -> omitting overestimates +30.4%
    punch = Aci318AndAisc360Verifier.punching_shear_aci318(fc_psi=4000.0, d_in=24.0, beta=1.0, b0_in=144.0)
    assert abs(punch["lambda_s"] - math.sqrt(2.0 / 3.4)) < 1e-6
    assert abs(punch["omitting_lambda_s_overestimate_pct"] - 30.38) < 0.1

    # AISC 360-22 block shear, bearing/tearout, fillet weld
    bs = Aci318AndAisc360Verifier.aisc_block_shear_lrfd(Fy_ksi=36.0, Fu_ksi=58.0, Agv_in2=3.0, Anv_in2=2.0, Ant_in2=0.75)
    assert bs["governing_mode"] == "shear_yielding"
    assert abs(bs["phi_Rn_kips"] - 0.75 * (0.60 * 36.0 * 3.0 + 58.0 * 0.75)) < 1e-6

    bt = Aci318AndAisc360Verifier.aisc_bearing_tearout_lrfd(d_in=0.75, t_in=0.5, Fu_ksi=58.0, lc_in=1.0)
    assert bt["governing_mode"] == "tearout"  # lc=1.0 < 2*d=1.5
    assert abs(bt["phi_Rn_kips"] - 0.75 * 1.2 * 1.0 * 0.5 * 58.0) < 1e-6

    fw = Aci318AndAisc360Verifier.aisc_fillet_weld_lrfd(w_in=0.25, L_in=1.0, FEXX_ksi=70.0, theta_deg=90.0, allow_kds=False)
    assert abs(fw["phi_Rn_kips"] - 5.567625) < 0.001

    # 3. Zero-LLM Supersession Context Compactor
    compactor = SupersessionContextCompactor(head_chars=120, tail_chars=80, grace_rounds=2, min_evict_chars=1000)
    compactor.pin_anchor("model_lock", "google-cloud/gemini-4-neon | APEX_ENABLE_REDTEAM=1")
    compactor.pin_anchor("no_composite_cn", "Never average CN across impervious+pervious when P < 4 in")

    r0 = compactor.append_turn(0, "read", "beam.py", "A" * 2500)
    r1 = compactor.append_turn(1, "test", "pytest_beam", "FAIL: lambda_s missing\n" + "E" * 1500, passed=False)
    compactor.append_turn(2, "edit", "beam.py", "B" * 400)  # supersedes r0
    # At round 3: r0 is superseded & age=3 >= grace_rounds=2 & 2500 >= 1000 -> evicted!
    # r1 is FAILED test -> NOT superseded yet!
    ctx3 = compactor.build_active_context(current_round=3)
    assert ctx3["eviction_batch_triggered"] is True
    assert ctx3["evicted_count"] == 1
    assert ctx3["turns"][0]["evicted"] is True
    assert ctx3["turns"][1]["evicted"] is False  # failed test protected!
    assert compactor.recover_artifact(r0.artifact_id or "") == "A" * 2500
    assert "no_composite_cn" in ctx3["anchor_index"]

    # Now pytest_beam passes at round 4 -> supersedes r1; by round 6 both r0 & r1 are evicted
    compactor.append_turn(4, "test", "pytest_beam", "PASS: all 12 checks ok", passed=True)
    ctx6 = compactor.build_active_context(current_round=6)
    assert ctx6["evicted_count"] == 2
    assert ctx6["turns"][1]["evicted"] is True
    assert ctx6["savings_pct"] > 80.0

    print(
        f"wave24_hydrology_aci_aisc_compaction_v10_9.py SELFTEST: ALL PASSED "
        f"(cn_trap={comp['underestimate_pct']:.1f}%, pipe_Qratio={pipe_peak['Q_ratio']:.4f}, "
        f"g80_trap=+{phi_g80['legacy_318_14_overestimate_pct']:.1f}%, "
        f"punch_ls={punch['lambda_s']:.4f}, ctx_savings={ctx6['savings_pct']:.1f}%)"
    )


if __name__ == "__main__":
    run_selftest()
