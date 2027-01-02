#!/usr/bin/env python3
"""APEX-HERMES v10.17 — Wave 32: Deep Foundations & Piles (FHWA GEC-10/12 & API RP 2GEO),
Building Envelope Hygrothermal Physics (ISO 13788 Glaser/f_Rsi, ISO 6946, ISO 10211 Psi),
and Tool-Call Schema/Provenance/Quiet-Failure Guard (2026).

Pure-Python stdlib deterministic verifiers distilled from Cycle #17 worldwide
non-Kaggle research (FHWA GEC-10/12, API RP 2GEO, AASHTO LRFD, ISO 13788, ISO 6946,
ISO 10211, SchemaShield-Lite arXiv:2610.23342v1, Formal RV arXiv:2610.09793v1,
Verify-Before-Retry arXiv:2608.02645, Loud/Quiet Failures arXiv:2610.10062v1).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple


# ---------------------------------------------------------------------------
# 1. Deep Foundations & Piles (FHWA GEC-10/12, API RP 2GEO, AASHTO LRFD)
# ---------------------------------------------------------------------------

class DeepFoundationPileVerifier:
    """Deterministic API RP 2GEO / FHWA GEC-10/12 pile capacity, downdrag & group efficiency auditor."""

    @staticmethod
    def api_rp2geo_clay_alpha(su_kPa: float, sigma_v_eff_kPa: float) -> Dict[str, Any]:
        """Compute API RP 2GEO adhesion factor alpha for driven piles in clay & naive alpha=1 trap."""
        if su_kPa <= 0 or sigma_v_eff_kPa <= 0:
            return {"valid": False, "error": "su_kPa and sigma_v_eff_kPa must be > 0"}
        psi = su_kPa / sigma_v_eff_kPa
        alpha = min(1.0, 0.5 * (psi ** -0.5) if psi <= 1.0 else 0.5 * (psi ** -0.25))
        qs_kPa = alpha * su_kPa
        naive_overstate_pct = ((1.0 / alpha) - 1.0) * 100.0
        return {
            "valid": True,
            "psi": round(psi, 4),
            "alpha": round(alpha, 4),
            "qs_kPa": round(qs_kPa, 3),
            "naive_alpha1_overstate_pct": round(naive_overstate_pct, 2),
        }

    @staticmethod
    def gec10_drilled_shaft_alpha(su_kPa: float, pa_kPa: float = 101.325) -> Dict[str, Any]:
        """Compute FHWA GEC-10 / AASHTO 10.8.3.5.1b adhesion factor alpha for drilled shafts in clay."""
        if su_kPa <= 0 or pa_kPa <= 0:
            return {"valid": False, "error": "su_kPa and pa_kPa must be > 0"}
        ratio = su_kPa / pa_kPa
        if ratio <= 1.5:
            alpha = 0.55
        elif ratio <= 2.5:
            alpha = 0.55 - 0.10 * (ratio - 1.5)
        else:
            alpha = 0.45
        return {
            "valid": True,
            "su_over_pa": round(ratio, 4),
            "alpha": round(alpha, 4),
            "qs_kPa": round(alpha * su_kPa, 3),
            "naive_alpha1_overstate_pct": round(((1.0 / alpha) - 1.0) * 100.0, 2),
        }

    @staticmethod
    def neutral_plane_downdrag_audit(
        Q_dead_kN: float,
        Rs_total_kN: float,
        Rp_kN: float,
        L_m: float,
        claimed_geotech_Rult_kN: Optional[float] = None,
        claimed_struct_Pmax_kN: Optional[float] = None,
    ) -> Dict[str, Any]:
        """FHWA GEC-12 §7.3.6.1 Neutral Plane Method for uniform shaft resistance.

        Equilibrium: Q_d + R_s(z_n) = R_p + (R_s(L) - R_s(z_n)) => Q_n = 0.5*(R_s(L) + R_p - Q_d).
        Key rule: Q_n is an internal structural/settlement load, NOT subtracted from R_ult at plunging failure.
        """
        if Rs_total_kN <= 0 or L_m <= 0 or Q_dead_kN < 0 or Rp_kN < 0:
            return {"valid": False, "error": "Invalid neutral-plane inputs"}

        R_ult = Rs_total_kN + Rp_kN
        Q_n = max(0.0, min(Rs_total_kN, 0.5 * (Rs_total_kN + Rp_kN - Q_dead_kN)))
        z_n = L_m * (Q_n / Rs_total_kN)
        P_max_struct = Q_dead_kN + Q_n

        true_geotech_dcr = Q_dead_kN / R_ult if R_ult > 0 else float("inf")
        trap_sub_dcr = Q_dead_kN / max(1e-9, R_ult - Q_n)
        trap_double_dcr = (Q_dead_kN + Q_n) / max(1e-9, R_ult - Q_n)

        flags: List[str] = []
        if claimed_geotech_Rult_kN is not None and claimed_geotech_Rult_kN < R_ult * 0.95:
            flags.append(
                f"DOWNDRAG_SUBTRACTED_FROM_RULT: claimed R_ult={claimed_geotech_Rult_kN:.1f} kN < true {R_ult:.1f} kN "
                "(FHWA GEC-12: dragload does not reduce ultimate geotechnical plunging resistance)."
            )
        if claimed_struct_Pmax_kN is not None and claimed_struct_Pmax_kN < P_max_struct * 0.95:
            flags.append(
                f"DOWNDRAG_OMITTED_IN_STRUCTURAL: claimed P_max={claimed_struct_Pmax_kN:.1f} kN < Q_d+Q_n={P_max_struct:.1f} kN."
            )

        return {
            "valid": True,
            "compliant": len(flags) == 0,
            "R_ult_kN": round(R_ult, 2),
            "z_neutral_m": round(z_n, 3),
            "Q_dragload_kN": round(Q_n, 2),
            "P_max_structural_kN": round(P_max_struct, 2),
            "geotech_DCR_true": round(true_geotech_dcr, 4),
            "trap_subtract_DCR_inflation_pct": round(((trap_sub_dcr / max(true_geotech_dcr, 1e-9)) - 1.0) * 100.0, 2),
            "trap_double_count_DCR_inflation_pct": round(((trap_double_dcr / max(true_geotech_dcr, 1e-9)) - 1.0) * 100.0, 2),
            "trap_omit_struct_err_pct": round(((Q_dead_kN / max(P_max_struct, 1e-9)) - 1.0) * 100.0, 2),
            "flags": flags,
        }

    @staticmethod
    def pile_group_efficiency_and_block(
        m_rows: int,
        n_cols: int,
        D_m: float,
        s_m: float,
        L_m: float,
        su_shaft_kPa: float,
        su_base_kPa: float,
        Q_single_kN: float,
    ) -> Dict[str, Any]:
        """Compute Converse-Labarre efficiency eta & clay block-failure capacity Q_block."""
        if m_rows < 1 or n_cols < 1 or D_m <= 0 or s_m <= D_m or L_m <= 0 or Q_single_kN <= 0:
            return {"valid": False, "error": "Invalid pile group geometry/capacity inputs"}

        theta_deg = math.degrees(math.atan(D_m / s_m))
        eta_cl = 1.0 - theta_deg * ((n_cols - 1) * m_rows + (m_rows - 1) * n_cols) / (90.0 * m_rows * n_cols)
        n_piles = m_rows * n_cols
        Q_sum = n_piles * Q_single_kN
        Q_cl = eta_cl * Q_sum

        Bg = (n_cols - 1) * s_m + D_m
        Lg = (m_rows - 1) * s_m + D_m
        B_min, L_max = min(Bg, Lg), max(Bg, Lg)
        Nc_star = min(9.0, 5.0 * (1.0 + 0.2 * min(L_m / B_min, 2.5)) * (1.0 + 0.2 * (B_min / L_max)))
        Q_block = 2.0 * (Bg + Lg) * L_m * su_shaft_kPa + (Bg * Lg) * Nc_star * su_base_kPa

        Q_gov = min(Q_cl, Q_block)
        gov_mode = "BLOCK_FAILURE" if Q_block < Q_cl else "CONVERSE_LABARRE_GROUP"
        return {
            "valid": True,
            "s_over_D": round(s_m / D_m, 3),
            "theta_deg": round(theta_deg, 3),
            "eta_converse_labarre": round(eta_cl, 4),
            "Q_sum_individual_kN": round(Q_sum, 2),
            "Q_converse_labarre_kN": round(Q_cl, 2),
            "Nc_star_block": round(Nc_star, 3),
            "Q_block_kN": round(Q_block, 2),
            "Q_governing_kN": round(Q_gov, 2),
            "governing_mode": gov_mode,
            "ignore_eta_overstate_pct": round(((Q_sum / Q_cl) - 1.0) * 100.0, 2),
        }


# ---------------------------------------------------------------------------
# 2. Building Envelope Hygrothermal Physics (ISO 13788, ISO 6946, ISO 10211)
# ---------------------------------------------------------------------------

DELTA_0_ISO13788 = 2.0e-10  # kg / (m * s * Pa)


class HygrothermalEnvelopeVerifier:
    """Deterministic ISO 13788 surface mold/Glaser & ISO 6946/10211 thermal bridge auditor."""

    @staticmethod
    def psat_iso13788_pa(temp_C: float) -> float:
        if temp_C >= 0.0:
            return 610.5 * math.exp((17.269 * temp_C) / (237.3 + temp_C))
        return 610.5 * math.exp((21.875 * temp_C) / (265.5 + temp_C))

    @staticmethod
    def inv_psat_iso13788_C(p_pa: float) -> float:
        if p_pa <= 0:
            raise ValueError("Vapor pressure must be positive")
        ln_r = math.log(p_pa / 610.5)
        if p_pa >= 610.5:
            return (237.3 * ln_r) / (17.269 - ln_r)
        return (265.5 * ln_r) / (21.875 - ln_r)

    @classmethod
    def iso13788_mold_frsi_audit(
        cls,
        theta_i_C: float,
        rh_i_frac: float,
        theta_e_C: float,
        R_wall_m2K_W: float,
        R_se_m2K_W: float = 0.04,
        R_si_used_m2K_W: float = 0.25,
        phi_si_cr: float = 0.80,
    ) -> Dict[str, Any]:
        """Audit ISO 13788 mold risk f_Rsi >= f_Rsi_min (80% RH & R_si=0.25 m2K/W)."""
        if theta_i_C <= theta_e_C or not (0.0 < rh_i_frac <= 1.0) or R_wall_m2K_W <= 0:
            return {"valid": False, "error": "Invalid ISO 13788 inputs"}

        p_i = rh_i_frac * cls.psat_iso13788_pa(theta_i_C)
        # 80% RH mold criterion vs 100% RH dew-point trap
        p_sat_mold = p_i / phi_si_cr
        theta_si_min_mold = cls.inv_psat_iso13788_C(p_sat_mold)
        frsi_min_mold = (theta_si_min_mold - theta_e_C) / (theta_i_C - theta_e_C)

        theta_dew_100 = cls.inv_psat_iso13788_C(p_i)
        frsi_min_dew100 = (theta_dew_100 - theta_e_C) / (theta_i_C - theta_e_C)

        # Actual surface factor with ISO 13788 R_si=0.25 vs ISO 6946 R_si=0.13 trap
        Rt_true = 0.25 + R_wall_m2K_W + R_se_m2K_W
        frsi_actual_true = 1.0 - (0.25 / Rt_true)
        theta_si_actual_true = theta_e_C + frsi_actual_true * (theta_i_C - theta_e_C)

        Rt_used = R_si_used_m2K_W + R_wall_m2K_W + R_se_m2K_W
        frsi_actual_used = 1.0 - (R_si_used_m2K_W / Rt_used)

        flags: List[str] = []
        if abs(R_si_used_m2K_W - 0.25) > 0.02:
            flags.append(
                f"ISO13788_RSI_TRAP: used R_si={R_si_used_m2K_W} instead of mandatory 0.25 m2K/W "
                f"(inflates f_Rsi by {((frsi_actual_used / frsi_actual_true) - 1.0) * 100.0:+.2f}%)."
            )
        if frsi_actual_true < frsi_min_mold:
            flags.append(
                f"ISO13788_MOLD_RISK_FAIL: true f_Rsi={frsi_actual_true:.4f} < f_Rsi_min={frsi_min_mold:.4f} "
                f"(theta_si={theta_si_actual_true:.2f} C < {theta_si_min_mold:.2f} C)."
            )

        return {
            "valid": True,
            "compliant": len(flags) == 0,
            "theta_si_min_80pct_C": round(theta_si_min_mold, 2),
            "theta_dew_100pct_C": round(theta_dew_100, 2),
            "f_Rsi_min_80pct": round(frsi_min_mold, 4),
            "f_Rsi_min_100pct_trap": round(frsi_min_dew100, 4),
            "dew100_frsi_err_pct": round(((frsi_min_dew100 / frsi_min_mold) - 1.0) * 100.0, 2),
            "f_Rsi_actual_true": round(frsi_actual_true, 4),
            "f_Rsi_actual_used": round(frsi_actual_used, 4),
            "flags": flags,
        }

    @classmethod
    def glaser_condensation_plane_audit(
        cls,
        p_i_pa: float,
        p_e_pa: float,
        T_plane_C: float,
        sd_warm_to_plane_m: float,
        sd_plane_to_cold_m: float,
    ) -> Dict[str, Any]:
        """Compute ISO 13788 Glaser condensation rate g_c [g/(m2*day)] at a critical interface."""
        if sd_warm_to_plane_m <= 0 or sd_plane_to_cold_m <= 0:
            return {"valid": False, "error": "Positive sd thicknesses required"}
        p_sat_c = cls.psat_iso13788_pa(T_plane_C)
        # Linear interpolated vapor pressure without condensation
        p_lin = p_i_pa - (p_i_pa - p_e_pa) * (sd_warm_to_plane_m / (sd_warm_to_plane_m + sd_plane_to_cold_m))
        condensing = p_lin > p_sat_c
        conv = DELTA_0_ISO13788 * 1000.0 * 86400.0  # 0.01728 g/(m2*day) per (Pa/m)
        g_in = conv * (p_i_pa - p_sat_c) / sd_warm_to_plane_m
        g_out = conv * (p_sat_c - p_e_pa) / sd_plane_to_cold_m
        g_c = max(0.0, g_in - g_out) if condensing else 0.0
        return {
            "valid": True,
            "condensing": condensing,
            "p_sat_plane_pa": round(p_sat_c, 2),
            "p_linear_plane_pa": round(p_lin, 2),
            "g_in_g_m2_day": round(g_in, 3),
            "g_out_g_m2_day": round(g_out, 3),
            "g_cond_g_m2_day": round(g_c, 3),
        }

    @staticmethod
    def iso6946_and_10211_u_eff(
        layer_R_values: Sequence[float],
        area_m2: float,
        heat_flow_dir: str = "horizontal",
        psi_bridges: Sequence[Tuple[float, float]] = (),
        omit_surface_resistances: bool = False,
    ) -> Dict[str, Any]:
        """Compute ISO 6946 U_0 + ISO 10211 thermal bridge U_eff and quantify omitted-R_s/Psi traps."""
        rsi_map = {"horizontal": 0.13, "upward": 0.10, "downward": 0.17}
        if heat_flow_dir not in rsi_map or area_m2 <= 0 or not layer_R_values:
            return {"valid": False, "error": "Invalid ISO 6946/10211 inputs"}
        R_layers = sum(layer_R_values)
        R_si, R_se = rsi_map[heat_flow_dir], 0.04
        U_0 = 1.0 / (R_si + R_layers + R_se)
        U_no_Rs = 1.0 / max(1e-9, R_layers)
        delta_U_psi = sum(psi * length for psi, length in psi_bridges) / area_m2
        U_eff = U_0 + delta_U_psi

        flags: List[str] = []
        if omit_surface_resistances:
            flags.append(f"ISO6946_OMITTED_SURFACE_R: U={U_no_Rs:.3f} vs true U_0={U_0:.3f} W/(m2*K) ({U_no_Rs/U_0:.1f}x error)")

        return {
            "valid": True,
            "compliant": len(flags) == 0,
            "U_0_W_m2K": round(U_0, 4),
            "U_eff_W_m2K": round(U_eff, 4),
            "U_no_surface_R_trap": round(U_no_Rs, 4),
            "omit_surface_R_ratio": round(U_no_Rs / U_0, 2),
            "omit_psi_err_pct": round(((U_0 / U_eff) - 1.0) * 100.0, 2) if U_eff > 0 else 0.0,
            "flags": flags,
        }


# ---------------------------------------------------------------------------
# 3. Tool-Call SchemaShield-Lite, Provenance & Quiet-Failure Guard (2026)
#    arXiv:2610.23342v1 + 2610.09793v1 + 2608.02645 + 2610.10062v1
# ---------------------------------------------------------------------------

_READ_ONLY_PREFIXES = ("get_", "list_", "read_", "search_", "view_", "fetch_", "query_")


@dataclass
class ToolSchemaSpec:
    name: str
    required_fields: Dict[str, type]
    is_mutating: bool = False


class ToolSchemaProvenanceGuard:
    """SchemaShield-Lite validator + Formal RV provenance + Verify-Before-Retry + Quiet-Failure cap."""

    def __init__(self, schemas: Sequence[ToolSchemaSpec], max_same_tool_streak: int = 3) -> None:
        self.schemas: Dict[str, ToolSchemaSpec] = {s.name: s for s in schemas}
        self.max_same_tool_streak = max_same_tool_streak
        self.verified_lookup_values: Set[str] = set()
        self.recent_tools: List[str] = []

    @staticmethod
    def is_read_only_tool(tool_name: str) -> bool:
        return tool_name.startswith(_READ_ONLY_PREFIXES)

    def record_lookup_result(self, tool_name: str, returned_ids: Sequence[str]) -> None:
        """Formal RV call-answer provenance binding: known(p) <-> once(lookup(t) & result(t, p))."""
        if self.is_read_only_tool(tool_name):
            self.verified_lookup_values.update(str(v) for v in returned_ids)

    def validate_tool_call(
        self,
        tool_name: str,
        args: Dict[str, Any],
        provenance_fields: Sequence[str] = (),
    ) -> Dict[str, Any]:
        """SchemaShield-Lite deterministic pre-execution validator + streak & provenance guard."""
        errors: List[str] = []

        # 1. Tool visibility check (candidate-set retry trigger)
        if tool_name not in self.schemas:
            errors.append(
                f"UNKNOWN_TOOL: '{tool_name}' not in visible_tools={sorted(self.schemas.keys())}. "
                "Run candidate-set retry over visible tool names."
            )
            return {"valid": False, "needs_candidate_retry": True, "errors": errors, "repair_min_tokens": 512}

        spec = self.schemas[tool_name]

        # 2. Required fields & strict type validation
        for fname, ftype in spec.required_fields.items():
            if fname not in args or args[fname] is None:
                errors.append(f"MISSING_FIELD: '{fname}' (expected {ftype.__name__})")
            elif not isinstance(args[fname], ftype) or (ftype is int and isinstance(args[fname], bool)):
                errors.append(f"TYPE_MISMATCH: '{fname}' got {type(args[fname]).__name__}, expected {ftype.__name__}")

        # 3. Formal RV lookup-bound provenance check for mutating calls
        if spec.is_mutating and not self.is_read_only_tool(tool_name):
            for pf in provenance_fields:
                val = args.get(pf)
                if val is not None and str(val) not in self.verified_lookup_values:
                    errors.append(
                        f"UNVERIFIED_PROVENANCE: '{pf}={val}' was not returned by a prior read-only lookup."
                    )

        # 4. Quiet-Failure same-tool retry streak circuit breaker (>= 3 consecutive calls)
        self.recent_tools.append(tool_name)
        streak = 0
        for t in reversed(self.recent_tools):
            if t == tool_name:
                streak += 1
            else:
                break
        if streak >= self.max_same_tool_streak:
            errors.append(
                f"SAME_TOOL_STREAK_BREAKER: '{tool_name}' called {streak} times consecutively (>= {self.max_same_tool_streak})."
            )

        return {
            "valid": len(errors) == 0,
            "needs_candidate_retry": False,
            "errors": errors,
            "repair_min_tokens": 512,
        }

    @staticmethod
    def verify_before_retry(
        postcondition_check: Callable[[], bool],
        mutate_fn: Callable[[str], Any],
        idempotency_key: str,
        max_retries: int = 2,
    ) -> Dict[str, Any]:
        """arXiv:2608.02645 Algorithm 1: query read-only postcondition V_a(S') before retrying."""
        attempts = 0
        for _ in range(max_retries):
            if postcondition_check():
                return {"committed": True, "retries_executed": attempts, "duplicate_prevented": attempts == 0}
            attempts += 1
            mutate_fn(idempotency_key)
        return {"committed": postcondition_check(), "retries_executed": attempts, "duplicate_prevented": False}


# ---------------------------------------------------------------------------
# Self-Tests (Cycle #17)
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    # 1. API RP 2GEO & FHWA GEC-10 clay alpha-method (+100% & +81.8% naive alpha=1 traps)
    a1 = DeepFoundationPileVerifier.api_rp2geo_clay_alpha(su_kPa=100.0, sigma_v_eff_kPa=100.0)
    assert a1["valid"] and a1["alpha"] == 0.5 and abs(a1["naive_alpha1_overstate_pct"] - 100.0) < 0.05
    g10 = DeepFoundationPileVerifier.gec10_drilled_shaft_alpha(su_kPa=100.0)
    assert g10["valid"] and g10["alpha"] == 0.55 and abs(g10["naive_alpha1_overstate_pct"] - 81.82) < 0.05

    # 2. Neutral plane downdrag audit (+53.85% subtract trap, +233.33% double-count, -53.85% struct omit)
    dd = DeepFoundationPileVerifier.neutral_plane_downdrag_audit(
        Q_dead_kN=600.0, Rs_total_kN=1200.0, Rp_kN=800.0, L_m=20.0,
        claimed_geotech_Rult_kN=1300.0, claimed_struct_Pmax_kN=600.0,
    )
    assert dd["valid"] and not dd["compliant"] and len(dd["flags"]) == 2
    assert abs(dd["Q_dragload_kN"] - 700.0) < 0.1
    assert abs(dd["trap_subtract_DCR_inflation_pct"] - 53.85) < 0.1
    assert abs(dd["trap_double_count_DCR_inflation_pct"] - 233.33) < 0.1

    # 3. Pile group Converse-Labarre & block failure (4x4, s/D=2.5 -> eta=0.6366, +57.1% trap)
    pg = DeepFoundationPileVerifier.pile_group_efficiency_and_block(
        m_rows=4, n_cols=4, D_m=0.5, s_m=1.25, L_m=18.0, su_shaft_kPa=40.0, su_base_kPa=40.0, Q_single_kN=975.46
    )
    assert pg["valid"] and abs(pg["eta_converse_labarre"] - 0.6366) < 1e-3
    assert abs(pg["ignore_eta_overstate_pct"] - 57.08) < 0.1
    assert abs(pg["Q_block_kN"] - 18742.5) < 1.0

    # 4. ISO 13788 mold f_Rsi (80% RH vs 100% dew -19.04%, R_si=0.13 false-pass trap)
    mold = HygrothermalEnvelopeVerifier.iso13788_mold_frsi_audit(
        theta_i_C=20.0, rh_i_frac=0.50, theta_e_C=-5.0, R_wall_m2K_W=0.50, R_si_used_m2K_W=0.13
    )
    assert mold["valid"] and not mold["compliant"] and len(mold["flags"]) == 2
    assert abs(mold["theta_si_min_80pct_C"] - 12.62) < 0.05
    assert abs(mold["f_Rsi_min_80pct"] - 0.7050) < 1e-3
    assert abs(mold["dew100_frsi_err_pct"] - (-19.04)) < 0.1

    # 5. ISO 13788 Glaser cold-side vs warm-side vapor barrier (99.6x condensation multiplier!)
    p_i = 0.50 * HygrothermalEnvelopeVerifier.psat_iso13788_pa(20.0)
    p_e = 0.80 * HygrothermalEnvelopeVerifier.psat_iso13788_pa(-5.0)
    gl_warm = HygrothermalEnvelopeVerifier.glaser_condensation_plane_audit(p_i, p_e, -3.37, 20.27, 16.20)
    gl_cold = HygrothermalEnvelopeVerifier.glaser_condensation_plane_audit(p_i, p_e, -3.37, 0.27, 36.20)
    ratio_cold_warm = gl_cold["g_cond_g_m2_day"] / gl_warm["g_cond_g_m2_day"]
    assert gl_cold["condensing"] and abs(ratio_cold_warm - 99.6) < 1.0

    # 6. ISO 6946 / 10211 U_eff (4mm glazing 43.5x error + balcony Psi -42.9% error)
    u_glaz = HygrothermalEnvelopeVerifier.iso6946_and_10211_u_eff([0.004], area_m2=2.0, omit_surface_resistances=True)
    assert not u_glaz["compliant"] and abs(u_glaz["omit_surface_R_ratio"] - 43.5) < 0.2
    u_balc = HygrothermalEnvelopeVerifier.iso6946_and_10211_u_eff([4.83], area_m2=10.0, psi_bridges=[(0.50, 3.0)])
    assert abs(u_balc["U_eff_W_m2K"] - 0.350) < 1e-3 and abs(u_balc["omit_psi_err_pct"] - (-42.86)) < 0.2

    # 7. SchemaShield-Lite + Formal RV provenance + Verify-Before-Retry + streak breaker
    guard = ToolSchemaProvenanceGuard([
        ToolSchemaSpec("get_beam_id", {"query": str}, is_mutating=False),
        ToolSchemaSpec("update_beam_load", {"beam_id": str, "load_kN": float}, is_mutating=True),
    ])
    bad_prov = guard.validate_tool_call("update_beam_load", {"beam_id": "FAKE_99", "load_kN": 120.0}, provenance_fields=("beam_id",))
    assert not bad_prov["valid"] and any("UNVERIFIED_PROVENANCE" in e for e in bad_prov["errors"])
    guard.record_lookup_result("get_beam_id", ["B-104"])
    ok_call = guard.validate_tool_call("update_beam_load", {"beam_id": "B-104", "load_kN": 120.0}, provenance_fields=("beam_id",))
    assert ok_call["valid"]
    # Trigger 3-streak circuit breaker
    streak_hit = guard.validate_tool_call("update_beam_load", {"beam_id": "B-104", "load_kN": 125.0}, provenance_fields=("beam_id",))
    assert not streak_hit["valid"] and any("SAME_TOOL_STREAK_BREAKER" in e for e in streak_hit["errors"])

    vbr = ToolSchemaProvenanceGuard.verify_before_retry(lambda: True, lambda _k: None, "idem-1")
    assert vbr["committed"] and vbr["duplicate_prevented"] and vbr["retries_executed"] == 0

    print(
        f"WAVE 32 PILES + HYGROTHERMAL + SCHEMASHIELD SELF-TESTS PASSED "
        f"(api_alpha1_trap=+{a1['naive_alpha1_overstate_pct']}%, dd_dbl_trap=+{dd['trap_double_count_DCR_inflation_pct']}%, "
        f"cl_4x4_trap=+{pg['ignore_eta_overstate_pct']}%, mold_dew_trap={mold['dew100_frsi_err_pct']}%, "
        f"glaser_cold_mult={ratio_cold_warm:.1f}x, psi_balc_trap={u_balc['omit_psi_err_pct']}%, vbr_dup_prevented={vbr['duplicate_prevented']})"
    )


if __name__ == "__main__":
    _run_selftests()
