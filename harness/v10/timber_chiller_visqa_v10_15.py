#!/usr/bin/env python3
"""APEX-HERMES v10.15 — Wave 30: Timber/Masonry (NDS 2024 & TMS 402-22),
Chillers/Cooling Towers (AHRI 550/590 & CTI), and Multimodal Visual QA Attribution Gate.

Pure-Python stdlib deterministic verifiers distilled from Cycle #15 worldwide
non-Kaggle research (AWC NDS 2024, TMS 402/602-22, NIST SP 811, AHRI 550/590,
CTI STD-201 / DOE FEMP, Visual-SDPO arXiv:2606.10334v1, VisAudit arXiv:2610.02399v1,
DIP-CAD arXiv:2609.22688v4, CADDesigner arXiv:2508.01031v6).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. Wood / Timber (AWC NDS 2024) & Reinforced Masonry (TMS 402/602-22)
# ---------------------------------------------------------------------------

# Standard US dressed sawn lumber sizes (nominal_in -> actual_in, AWC NDS Table 1B)
_NDS_DRESSED_IN: Dict[int, float] = {
    1: 0.75,
    2: 1.50,
    3: 2.50,
    4: 3.50,
    6: 5.50,
    8: 7.25,
    10: 9.25,
    12: 11.25,
    14: 13.25,
    16: 15.25,
}

# NDS 2024 Column stability parameter c (§3.7.1)
_NDS_YLINEN_C: Dict[str, float] = {
    "sawn_lumber": 0.80,
    "round_timber": 0.85,
    "glulam": 0.90,
    "scl": 0.90,
}

# NDS 2024 LRFD format conversion factors K_F & resistance factors phi
_NDS_LRFD_KF_PHI: Dict[str, Tuple[float, float]] = {
    "Fb": (2.54, 0.85),
    "Ft": (2.70, 0.80),
    "Fv": (2.88, 0.75),
    "Fc": (2.40, 0.90),
    "Fc_perp": (1.67, 0.90),
    "Emin": (1.76, 0.85),
    "Fs": (2.88, 0.85),
}


class TimberAndMasonryVerifier:
    """Deterministic AWC NDS 2024 timber & TMS 402/602-22 masonry silent-trap auditor."""

    @staticmethod
    def nds_dressed_section_audit(nominal_b_in: int, nominal_d_in: int) -> Dict[str, Any]:
        """Return actual dressed section properties and quantify the nominal-dimension trap."""
        if nominal_b_in not in _NDS_DRESSED_IN or nominal_d_in not in _NDS_DRESSED_IN:
            return {"valid": False, "error": f"Unsupported nominal lumber size {nominal_b_in}x{nominal_d_in}"}
        b = _NDS_DRESSED_IN[nominal_b_in]
        d = _NDS_DRESSED_IN[nominal_d_in]
        area_act = b * d
        s_act = (b * d * d) / 6.0
        i_act = (b * d * d * d) / 12.0

        area_nom = float(nominal_b_in * nominal_d_in)
        s_nom = float(nominal_b_in * nominal_d_in * nominal_d_in) / 6.0
        i_nom = float(nominal_b_in * nominal_d_in * nominal_d_in * nominal_d_in) / 12.0

        return {
            "valid": True,
            "nominal": f"{nominal_b_in}x{nominal_d_in}",
            "actual_b_in": b,
            "actual_d_in": d,
            "A_in2": round(area_act, 4),
            "S_in3": round(s_act, 4),
            "I_in4": round(i_act, 4),
            "nominal_A_overstate_pct": round((area_nom / area_act - 1.0) * 100.0, 2),
            "nominal_S_overstate_pct": round((s_nom / s_act - 1.0) * 100.0, 2),
            "nominal_I_overstate_pct": round((i_nom / i_act - 1.0) * 100.0, 2),
            "nominal_defl_underpredict_pct": round((i_act / i_nom - 1.0) * 100.0, 2),
        }

    @staticmethod
    def nds_ylinen_column_cp(
        Fc_star_psi: float,
        Emin_prime_psi: float,
        le_in: float,
        d_in: float,
        material: str = "sawn_lumber",
    ) -> Dict[str, Any]:
        """Compute AWC NDS 2024 §3.7.1 Ylinen column stability factor C_P & c-swap trap."""
        if Fc_star_psi <= 0 or Emin_prime_psi <= 0 or le_in <= 0 or d_in <= 0:
            return {"valid": False, "error": "Positive Fc*, Emin', le, d required"}
        if material not in _NDS_YLINEN_C:
            return {"valid": False, "error": f"Unknown material '{material}'"}

        slenderness = le_in / d_in
        if slenderness > 50.0:
            return {
                "valid": False,
                "slenderness": round(slenderness, 4),
                "error": f"NDS §3.7.1.4 slenderness le/d={slenderness:.2f} exceeds maximum 50.0",
            }

        c = _NDS_YLINEN_C[material]
        FcE = 0.822 * Emin_prime_psi / (slenderness ** 2)
        alpha = FcE / Fc_star_psi

        def _cp(c_val: float) -> float:
            term = (1.0 + alpha) / (2.0 * c_val)
            disc = max(0.0, term * term - alpha / c_val)
            return term - math.sqrt(disc)

        cp = _cp(c)
        cp_glulam_c09 = _cp(0.90)
        c_swap_overstate_pct = ((cp_glulam_c09 / cp) - 1.0) * 100.0 if cp > 0 else 0.0

        return {
            "valid": True,
            "material": material,
            "c": c,
            "slenderness": round(slenderness, 4),
            "FcE_psi": round(FcE, 3),
            "alpha": round(alpha, 5),
            "C_P": round(cp, 5),
            "Fc_prime_psi": round(Fc_star_psi * cp, 3),
            "c09_swap_overstate_pct": round(c_swap_overstate_pct, 2),
        }

    @staticmethod
    def nds_beam_stability_cl(
        Fb_star_psi: float,
        Emin_prime_psi: float,
        le_in: float,
        d_in: float,
        b_in: float,
    ) -> Dict[str, Any]:
        """Compute AWC NDS 2024 §3.3.3 beam stability factor C_L (c = 0.95 form)."""
        if Fb_star_psi <= 0 or Emin_prime_psi <= 0 or le_in <= 0 or d_in <= 0 or b_in <= 0:
            return {"valid": False, "error": "Positive Fb*, Emin', le, d, b required"}
        rb = math.sqrt((le_in * d_in) / (b_in * b_in))
        if rb > 50.0:
            return {"valid": False, "R_B": round(rb, 4), "error": f"NDS §3.3.3.7 R_B={rb:.2f} > 50.0"}
        FbE = 1.20 * Emin_prime_psi / (rb * rb)
        alpha = FbE / Fb_star_psi
        term = (1.0 + alpha) / 1.90
        cl = term - math.sqrt(max(0.0, term * term - alpha / 0.95))
        return {
            "valid": True,
            "R_B": round(rb, 4),
            "FbE_psi": round(FbE, 3),
            "alpha": round(alpha, 5),
            "C_L": round(cl, 5),
            "Fb_prime_psi": round(Fb_star_psi * cl, 3),
        }

    @staticmethod
    def nds_cd_applicability_guard(
        C_D: float,
        design_basis: str = "ASD",
        applied_to_property: str = "Fb",
    ) -> Dict[str, Any]:
        """Catch ASD-only C_D misapplied to E, Emin, deflection, Fc_perp, or LRFD."""
        basis = design_basis.upper()
        prop = applied_to_property
        flags: List[str] = []
        defl_err_pct = 0.0

        if basis == "LRFD" and abs(C_D - 1.0) > 1e-6:
            flags.append(f"NDS_CD_IN_LRFD: C_D={C_D} is ASD-only; LRFD must use K_F, phi, and lambda.")
        if prop in ("E", "Emin", "deflection", "Fc_perp") and abs(C_D - 1.0) > 1e-6:
            defl_err_pct = round(((1.0 / C_D) - 1.0) * 100.0, 2) if C_D > 0 else 0.0
            flags.append(
                f"NDS_CD_ON_STIFFNESS_OR_BEARING: C_D={C_D} must NEVER be applied to {prop} "
                f"(deflection bias {defl_err_pct}%)."
            )
        return {
            "compliant": len(flags) == 0,
            "design_basis": basis,
            "property": prop,
            "C_D": C_D,
            "deflection_error_pct": defl_err_pct,
            "flags": flags,
        }

    @staticmethod
    def tms402_masonry_audit(
        fm_psi: float,
        unit_type: str = "cmu",
        nominal_thickness_in: float = 8.0,
        claimed_Em_psi: Optional[float] = None,
        claimed_eps_mu: Optional[float] = None,
        claimed_thickness_in: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Audit TMS 402/602-22 E_m (900 vs 700), eps_mu (0.0025 vs 0.0035), and actual CMU thickness."""
        ut = unit_type.lower()
        if fm_psi <= 0 or ut not in ("cmu", "clay"):
            return {"valid": False, "error": "fm_psi > 0 and unit_type in ('cmu','clay') required"}

        em_mult = 900.0 if ut == "cmu" else 700.0
        em_true = em_mult * fm_psi
        eps_true = 0.0025 if ut == "cmu" else 0.0035
        t_act = nominal_thickness_in - 0.375 if ut == "cmu" else nominal_thickness_in

        flags: List[str] = []
        if claimed_Em_psi is not None and abs(claimed_Em_psi - em_true) / em_true > 0.02:
            bias = ((claimed_Em_psi / em_true) - 1.0) * 100.0
            flags.append(f"TMS402_EM_MISMATCH: claimed {claimed_Em_psi:.0f} vs {em_true:.0f} psi ({bias:+.2f}%)")
        if claimed_eps_mu is not None and abs(claimed_eps_mu - eps_true) / eps_true > 0.02:
            bias = ((claimed_eps_mu / eps_true) - 1.0) * 100.0
            flags.append(f"TMS402_EPS_MU_TRAP: claimed {claimed_eps_mu:.4f} vs {eps_true:.4f} ({bias:+.2f}%)")
        if claimed_thickness_in is not None and abs(claimed_thickness_in - t_act) / t_act > 0.01:
            t_bias = ((claimed_thickness_in / t_act) - 1.0) * 100.0
            i_bias = (((claimed_thickness_in / t_act) ** 3) - 1.0) * 100.0
            flags.append(
                f"TMS402_NOMINAL_THICKNESS_TRAP: claimed {claimed_thickness_in:.3f} in vs actual {t_act:.3f} in "
                f"(t {t_bias:+.2f}%, solid I {i_bias:+.2f}%)"
            )

        return {
            "valid": True,
            "compliant": len(flags) == 0,
            "unit_type": ut,
            "Em_psi": round(em_true, 2),
            "eps_mu": eps_true,
            "actual_thickness_in": round(t_act, 3),
            "clay_900_swap_overstate_pct": round(((900.0 / 700.0) - 1.0) * 100.0, 2),
            "aci_0030_cmu_strain_overstate_pct": round(((0.0030 / 0.0025) - 1.0) * 100.0, 2),
            "cmu_8in_solid_I_nominal_overstate_pct": round((((8.0 / 7.625) ** 3) - 1.0) * 100.0, 2),
            "flags": flags,
        }


# ---------------------------------------------------------------------------
# 2. Industrial Chillers (AHRI 550/590) & Cooling Towers (CTI STD-201)
# ---------------------------------------------------------------------------

KW_PER_TR_NIST = 3.5168528420667  # NIST SP 811 Appendix B.8: 12,000 Btu_IT/h


class ChillerAndCoolingTowerVerifier:
    """Deterministic AHRI 550/590 chiller & CTI cooling tower thermodynamic auditor."""

    @staticmethod
    def carnot_cop_and_conversions(
        T_evap_C: float,
        T_cond_C: float,
        claimed_cop: Optional[float] = None,
        claimed_kw_per_ton: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Verify Carnot refrigeration ceiling strictly in Kelvin & catch Celsius/2nd-Law traps."""
        T_L = T_evap_C + 273.15
        T_H = T_cond_C + 273.15
        if T_L <= 0.0 or T_H <= T_L:
            return {"valid": False, "error": f"Invalid temperatures: T_cond ({T_cond_C} C) must exceed T_evap ({T_evap_C} C)"}

        cop_carnot = T_L / (T_H - T_L)
        kw_ton_floor = KW_PER_TR_NIST / cop_carnot
        # Quantify the classic Celsius-in-Carnot trap
        cop_celsius_bug = T_evap_C / (T_cond_C - T_evap_C)
        celsius_trap_pct = ((cop_celsius_bug / cop_carnot) - 1.0) * 100.0

        flags: List[str] = []
        if claimed_cop is not None:
            if claimed_cop <= 0.0 or claimed_cop > cop_carnot:
                flags.append(f"CARNOT_2ND_LAW_VIOLATION: claimed COP {claimed_cop:.3f} > Carnot ceiling {cop_carnot:.3f}")
        if claimed_kw_per_ton is not None:
            if claimed_kw_per_ton <= 0.0 or claimed_kw_per_ton < kw_ton_floor:
                flags.append(
                    f"CARNOT_KW_TON_VIOLATION: claimed {claimed_kw_per_ton:.4f} kW/ton < Carnot floor {kw_ton_floor:.4f}"
                )

        return {
            "valid": True,
            "compliant": len(flags) == 0,
            "T_L_K": round(T_L, 2),
            "T_H_K": round(T_H, 2),
            "COP_Carnot": round(cop_carnot, 4),
            "kW_per_ton_Carnot_floor": round(kw_ton_floor, 4),
            "EER_Carnot": round(12.0 / kw_ton_floor, 3),
            "celsius_trap_COP": round(cop_celsius_bug, 4),
            "celsius_trap_pct": round(celsius_trap_pct, 2),
            "flags": flags,
        }

    @staticmethod
    def ahri_550_590_iplv(
        A: float,
        B: float,
        C: float,
        D: float,
        metric: str = "kw_per_ton",
    ) -> Dict[str, Any]:
        """Compute exact AHRI 550/590 IPLV.IP (harmonic for kW/ton, linear for COP/EER)."""
        if min(A, B, C, D) <= 0.0:
            return {"valid": False, "error": "All AHRI part-load values A, B, C, D must be > 0"}
        weights = (0.01, 0.42, 0.45, 0.12)
        vals = (A, B, C, D)
        m = metric.lower()
        linear_val = sum(w * v for w, v in zip(weights, vals))
        harmonic_val = 1.0 / sum(w / v for w, v in zip(weights, vals))

        if m == "kw_per_ton":
            iplv = harmonic_val
            linear_trap_pct = ((linear_val / harmonic_val) - 1.0) * 100.0
            return {
                "valid": True,
                "metric": "kw_per_ton",
                "IPLV": round(iplv, 5),
                "IPLV_COP_equiv": round(KW_PER_TR_NIST / iplv, 4),
                "naive_linear_kW_ton": round(linear_val, 5),
                "linear_trap_overstate_pct": round(linear_trap_pct, 2),
            }
        if m in ("cop", "eer"):
            return {
                "valid": True,
                "metric": m,
                "IPLV": round(linear_val, 5),
                "harmonic_misuse_val": round(harmonic_val, 5),
                "harmonic_misuse_pct": round(((harmonic_val / linear_val) - 1.0) * 100.0, 2),
            }
        return {"valid": False, "error": f"Unsupported metric '{metric}'"}

    @staticmethod
    def cti_cooling_tower_audit(
        T_in_C: float,
        T_out_C: float,
        T_wb_C: float,
        flow_gpm: float,
        CoC: float,
        evap_factor_used_celsius: bool = False,
        used_naive_blowdown_E_over_CoC: bool = False,
    ) -> Dict[str, Any]:
        """Audit CTI cooling tower Range/Approach/wet-bulb barrier, blowdown & makeup."""
        if flow_gpm <= 0.0 or CoC <= 1.0:
            return {"valid": False, "error": "flow_gpm > 0 and CoC > 1.0 required"}
        range_C = T_in_C - T_out_C
        approach_C = T_out_C - T_wb_C
        flags: List[str] = []

        if range_C <= 0.0:
            flags.append(f"CTI_INVALID_RANGE: T_in ({T_in_C} C) must exceed T_out ({T_out_C} C)")
        if approach_C <= 0.0:
            flags.append(
                f"CTI_WETBULB_BARRIER_VIOLATION: T_out ({T_out_C} C) <= T_wb ({T_wb_C} C); "
                "evaporative cooling cannot reach or go below wet-bulb."
            )

        range_F = range_C * 1.8
        approach_F = approach_C * 1.8
        eta_pct = (range_C / (range_C + approach_C) * 100.0) if (range_C > 0 and approach_C > 0) else 0.0

        evap_gpm = 0.00085 * flow_gpm * max(0.0, range_F)
        evap_celsius_trap_gpm = 0.00085 * flow_gpm * max(0.0, range_C)
        blowdown_gpm = evap_gpm / (CoC - 1.0)
        blowdown_naive_gpm = evap_gpm / CoC
        makeup_gpm = evap_gpm * CoC / (CoC - 1.0)

        # Heat rejection: 500 * GPM * Range_F Btu/h -> tower tons (15,000) vs TR (12,000)
        q_btuh = 500.0 * flow_gpm * max(0.0, range_F)
        tower_tons = q_btuh / 15000.0
        refrig_tons_equiv = q_btuh / 12000.0

        if evap_factor_used_celsius:
            flags.append("CTI_EVAP_CELSIUS_TRAP: 0.00085 factor requires Range in degF (-44.44% error in degC)")
        if used_naive_blowdown_E_over_CoC:
            flags.append(
                f"CTI_BLOWDOWN_COC_TRAP: B=E/CoC understates blowdown by "
                f"{((blowdown_naive_gpm / max(blowdown_gpm, 1e-9)) - 1.0) * 100.0:.2f}%"
            )

        return {
            "valid": len([f for f in flags if "BARRIER" in f or "RANGE" in f]) == 0,
            "compliant": len(flags) == 0,
            "range_C": round(range_C, 3),
            "approach_C": round(approach_C, 3),
            "range_F": round(range_F, 3),
            "approach_F": round(approach_F, 3),
            "thermal_efficiency_pct": round(eta_pct, 2),
            "evap_gpm": round(evap_gpm, 4),
            "blowdown_gpm": round(blowdown_gpm, 4),
            "makeup_gpm": round(makeup_gpm, 4),
            "blowdown_naive_trap_pct": round(((blowdown_naive_gpm / max(blowdown_gpm, 1e-9)) - 1.0) * 100.0, 2),
            "evap_celsius_trap_pct": round(((evap_celsius_trap_gpm / max(evap_gpm, 1e-9)) - 1.0) * 100.0, 2),
            "tower_tons_15k": round(tower_tons, 3),
            "refrig_tons_12k_mismatch_pct": round(((refrig_tons_equiv / max(tower_tons, 1e-9)) - 1.0) * 100.0, 2),
            "flags": flags,
        }


# ---------------------------------------------------------------------------
# 3. Multimodal Visual QA Attribution & Preservation Gate
#    (Visual-SDPO 2606.10334v1 + VisAudit 2610.02399v1 + CADDesigner 2508.01031v6)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BBox2D:
    artist_id: str
    kind: str  # "title", "legend", "axis_label", "callout", "data_series"
    x0: float
    y0: float
    x1: float
    y1: float
    source_line: int
    label: str = ""

    def area(self) -> float:
        return max(0.0, self.x1 - self.x0) * max(0.0, self.y1 - self.y0)


@dataclass(frozen=True)
class StructuredErrorTriple:
    err_cau: str   # CADDesigner ErrCau: deterministic root cause
    err_loc: str   # CADDesigner ErrLoc: source line & artist IDs
    corr_act: str  # CADDesigner CorrAct: concrete surgical fix


class VisualQaAttributionAndPreservationGate:
    """Visual-SDPO line attribution + VisAudit no-op/preservation gate + CADDesigner triples."""

    @staticmethod
    def iou(a: BBox2D, b: BBox2D) -> float:
        ix0 = max(a.x0, b.x0)
        iy0 = max(a.y0, b.y0)
        ix1 = min(a.x1, b.x1)
        iy1 = min(a.y1, b.y1)
        inter = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
        if inter <= 0.0:
            return 0.0
        union = a.area() + b.area() - inter
        return inter / union if union > 0.0 else 0.0

    @classmethod
    def audit_visual_layout_and_attribute(
        cls,
        artists: Sequence[BBox2D],
        canvas_box: Tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
        min_iou_defect: float = 0.05,
    ) -> Dict[str, Any]:
        """Detect text/legend collisions & canvas clipping; map defects to source lines via Visual-SDPO."""
        cx0, cy0, cx1, cy1 = canvas_box
        defects: List[Dict[str, Any]] = []
        triples: List[StructuredErrorTriple] = []
        line_resp: Dict[int, float] = {}

        # 1. Canvas clipping check
        for art in artists:
            clipped = (art.x0 < cx0) or (art.y0 < cy0) or (art.x1 > cx1) or (art.y1 > cy1)
            if clipped:
                sev = 1.0
                line_resp[art.source_line] = max(line_resp.get(art.source_line, 0.0), sev)
                defects.append({
                    "code": "VISUAL_CANVAS_CLIP",
                    "artist_id": art.artist_id,
                    "source_line": art.source_line,
                    "severity": sev,
                })
                triples.append(StructuredErrorTriple(
                    err_cau=f"Artist '{art.artist_id}' ({art.kind}) extends outside canvas {canvas_box}.",
                    err_loc=f"line {art.source_line} ({art.artist_id})",
                    corr_act=f"Expand figure margins (constrained_layout=True / bbox_inches='tight') or reposition '{art.artist_id}' inside {canvas_box}.",
                ))

        # 2. Pairwise artist collision check (non-data text/legend/callout overlaps)
        n = len(artists)
        for i in range(n):
            for j in range(i + 1, n):
                a, b = artists[i], artists[j]
                if a.kind == "data_series" and b.kind == "data_series":
                    continue
                ov = cls.iou(a, b)
                if ov >= min_iou_defect:
                    sev = round(min(1.0, ov * 2.0), 4)
                    score = round(ov * sev, 4)
                    for art in (a, b):
                        line_resp[art.source_line] = max(line_resp.get(art.source_line, 0.0), score)
                    defects.append({
                        "code": "VISUAL_ARTIST_OVERLAP",
                        "pair": (a.artist_id, b.artist_id),
                        "iou": round(ov, 4),
                        "source_lines": (a.source_line, b.source_line),
                        "severity": sev,
                    })
                    triples.append(StructuredErrorTriple(
                        err_cau=f"Overlap (IoU={ov:.3f}) between '{a.artist_id}' ({a.kind}) and '{b.artist_id}' ({b.kind}).",
                        err_loc=f"lines {a.source_line}, {b.source_line}",
                        corr_act=f"Offset '{b.artist_id}' outside '{a.artist_id}' bbox (e.g. legend bbox_to_anchor=(1.02, 1.0) or adjust xytext).",
                    ))

        ranked_lines = sorted(line_resp.items(), key=lambda kv: (-kv[1], kv[0]))
        return {
            "clean": len(defects) == 0,
            "defect_count": len(defects),
            "defects": defects,
            "line_responsibility": dict(ranked_lines),
            "structured_triples": [
                {"ErrCau": t.err_cau, "ErrLoc": t.err_loc, "CorrAct": t.corr_act} for t in triples
            ],
        }

    @staticmethod
    def preservation_noop_gate(
        prev_defect_count: int,
        curr_defect_count: int,
        preserved_props_prev: Dict[str, bool],
        preserved_props_curr: Dict[str, bool],
        round_idx: int,
        max_rounds: int = 2,
    ) -> Dict[str, Any]:
        """VisAudit Recovery-vs-Preservation dual gate + DIP-CAD max-2-retry cap.

        Prevents Clean-Chart Corruption (CCR 32.7%-72.0%) by short-circuiting with
        NOOP_ACCEPT whenever an artifact already has 0 deterministic defects.
        """
        if prev_defect_count == 0 and curr_defect_count == 0 and all(preserved_props_prev.values()):
            return {
                "decision": "NOOP_ACCEPT",
                "reason": "Artifact already passed deterministic visual checks; skip redraw to prevent clean-artifact corruption.",
                "broken_preserved": [],
            }

        broken = [k for k, was_ok in preserved_props_prev.items() if was_ok and not preserved_props_curr.get(k, False)]
        if broken:
            return {
                "decision": "ROLLBACK_PRESERVATION_REGRESSION",
                "reason": f"Repair broke {len(broken)} previously clean property(ies): {broken}",
                "broken_preserved": broken,
            }

        if curr_defect_count == 0:
            return {
                "decision": "ACCEPT_REPAIRED",
                "reason": "All visual defects resolved with 100% preservation of clean properties.",
                "broken_preserved": [],
            }

        if curr_defect_count < prev_defect_count and round_idx < max_rounds:
            return {
                "decision": "CONTINUE_TARGETED_EDIT",
                "reason": f"Defects reduced {prev_defect_count}->{curr_defect_count} (round {round_idx}/{max_rounds}).",
                "broken_preserved": [],
            }

        return {
            "decision": "STOP_MAX_ROUNDS_OR_STALL",
            "reason": f"Stopped at round {round_idx}/{max_rounds} (defects {prev_defect_count}->{curr_defect_count}).",
            "broken_preserved": [],
        }


# ---------------------------------------------------------------------------
# Self-Tests (Cycle #15)
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    # 1. AWC NDS 2024 dressed lumber nominal-vs-actual trap (2x10 = 1.5 x 9.25 in)
    sec = TimberAndMasonryVerifier.nds_dressed_section_audit(2, 10)
    assert sec["valid"] and sec["A_in2"] == 13.875
    assert abs(sec["nominal_A_overstate_pct"] - 44.14) < 0.05
    assert abs(sec["nominal_S_overstate_pct"] - 55.83) < 0.05
    assert abs(sec["nominal_I_overstate_pct"] - 68.47) < 0.05
    assert abs(sec["nominal_defl_underpredict_pct"] - (-40.64)) < 0.05

    # 2. AWC NDS 2024 Ylinen C_P at alpha=1.0 (sawn lumber c=0.80 vs glulam c=0.90 trap = +9.95%)
    cp_sawn = TimberAndMasonryVerifier.nds_ylinen_column_cp(
        Fc_star_psi=822.0, Emin_prime_psi=100_000.0, le_in=100.0, d_in=10.0, material="sawn_lumber"
    )
    assert cp_sawn["valid"] and abs(cp_sawn["alpha"] - 1.0) < 1e-4
    assert abs(cp_sawn["C_P"] - 0.69098) < 1e-4
    assert abs(cp_sawn["c09_swap_overstate_pct"] - 9.95) < 0.05
    cp_slender = TimberAndMasonryVerifier.nds_ylinen_column_cp(1000.0, 500_000.0, 180.0, 3.5)
    assert not cp_slender["valid"]

    # 3. NDS 2024 beam stability C_L & C_D-on-E deflection trap (-37.50% wind, -13.04% snow)
    cl_ok = TimberAndMasonryVerifier.nds_beam_stability_cl(1500.0, 600_000.0, 96.0, 9.25, 1.5)
    assert cl_ok["valid"] and 0.5 < cl_ok["C_L"] < 1.0
    cd_wind = TimberAndMasonryVerifier.nds_cd_applicability_guard(1.6, "ASD", "E")
    assert not cd_wind["compliant"] and abs(cd_wind["deflection_error_pct"] - (-37.50)) < 0.05
    cd_snow = TimberAndMasonryVerifier.nds_cd_applicability_guard(1.15, "ASD", "deflection")
    assert not cd_snow["compliant"] and abs(cd_snow["deflection_error_pct"] - (-13.04)) < 0.05
    cd_lrfd = TimberAndMasonryVerifier.nds_cd_applicability_guard(1.6, "LRFD", "Fb")
    assert not cd_lrfd["compliant"]

    # 4. TMS 402/602-22 masonry traps (Em 900 vs 700, eps_mu 0.0025 vs 0.0030 ACI, 8" vs 7.625")
    tms_bad = TimberAndMasonryVerifier.tms402_masonry_audit(
        fm_psi=2000.0, unit_type="cmu", nominal_thickness_in=8.0,
        claimed_Em_psi=1_800_000.0, claimed_eps_mu=0.0030, claimed_thickness_in=8.0,
    )
    assert not tms_bad["compliant"] and len(tms_bad["flags"]) == 2
    assert abs(tms_bad["clay_900_swap_overstate_pct"] - 28.57) < 0.05
    assert abs(tms_bad["aci_0030_cmu_strain_overstate_pct"] - 20.00) < 0.05
    assert abs(tms_bad["cmu_8in_solid_I_nominal_overstate_pct"] - 15.49) < 0.05

    # 5. Carnot COP Kelvin guard & Celsius trap (-98.20% at 5->35C, -107.90% at -20->35C)
    c1 = ChillerAndCoolingTowerVerifier.carnot_cop_and_conversions(5.0, 35.0, claimed_cop=6.0)
    assert c1["valid"] and c1["compliant"]
    assert abs(c1["COP_Carnot"] - 9.2717) < 1e-3
    assert abs(c1["kW_per_ton_Carnot_floor"] - 0.3793) < 1e-3
    assert abs(c1["celsius_trap_pct"] - (-98.20)) < 0.05
    c2 = ChillerAndCoolingTowerVerifier.carnot_cop_and_conversions(-20.0, 35.0, claimed_cop=10.0)
    assert not c2["compliant"] and abs(c2["celsius_trap_pct"] - (-107.90)) < 0.1

    # 6. AHRI 550/590 IPLV.IP harmonic kW/ton vs linear trap (+1.37% and +6.66%)
    ip1 = ChillerAndCoolingTowerVerifier.ahri_550_590_iplv(0.60, 0.48, 0.40, 0.55, "kw_per_ton")
    assert ip1["valid"] and abs(ip1["IPLV"] - 0.44747) < 1e-4 and abs(ip1["linear_trap_overstate_pct"] - 1.37) < 0.05
    ip2 = ChillerAndCoolingTowerVerifier.ahri_550_590_iplv(0.60, 0.45, 0.40, 0.90, "kw_per_ton")
    assert ip2["valid"] and abs(ip2["IPLV"] - 0.45283) < 1e-4 and abs(ip2["linear_trap_overstate_pct"] - 6.66) < 0.05

    # 7. CTI Cooling Tower Range/Approach/wet-bulb barrier + blowdown & Celsius traps
    ct_ok = ChillerAndCoolingTowerVerifier.cti_cooling_tower_audit(
        T_in_C=35.0, T_out_C=29.4, T_wb_C=25.6, flow_gpm=1000.0, CoC=4.0
    )
    assert ct_ok["valid"] and ct_ok["compliant"]
    assert abs(ct_ok["blowdown_naive_trap_pct"] - (-25.00)) < 0.05
    assert abs(ct_ok["evap_celsius_trap_pct"] - (-44.44)) < 0.05
    assert abs(ct_ok["refrig_tons_12k_mismatch_pct"] - 25.00) < 0.05
    ct_wb_fail = ChillerAndCoolingTowerVerifier.cti_cooling_tower_audit(
        T_in_C=32.0, T_out_C=25.0, T_wb_C=25.6, flow_gpm=1000.0, CoC=4.0
    )
    assert not ct_wb_fail["valid"] and not ct_wb_fail["compliant"]

    # 8. Visual-SDPO bbox attribution + VisAudit no-op/preservation gate + CADDesigner triples
    artists_bad = [
        BBox2D("title_main", "title", 0.10, 0.92, 0.90, 0.99, source_line=42),
        BBox2D("legend_box", "legend", 0.65, 0.88, 0.95, 0.98, source_line=67),
        BBox2D("callout_max", "callout", 0.85, 0.40, 1.06, 0.50, source_line=88),
    ]
    vis = VisualQaAttributionAndPreservationGate.audit_visual_layout_and_attribute(artists_bad)
    assert not vis["clean"] and vis["defect_count"] == 2
    assert 88 in vis["line_responsibility"] and 67 in vis["line_responsibility"]
    assert len(vis["structured_triples"]) == 2

    noop = VisualQaAttributionAndPreservationGate.preservation_noop_gate(
        prev_defect_count=0, curr_defect_count=0,
        preserved_props_prev={"axes": True, "legend": True},
        preserved_props_curr={"axes": True, "legend": True},
        round_idx=0,
    )
    assert noop["decision"] == "NOOP_ACCEPT"
    regr = VisualQaAttributionAndPreservationGate.preservation_noop_gate(
        prev_defect_count=2, curr_defect_count=1,
        preserved_props_prev={"axes": True, "legend": True},
        preserved_props_curr={"axes": False, "legend": True},
        round_idx=1,
    )
    assert regr["decision"] == "ROLLBACK_PRESERVATION_REGRESSION"

    print(
        f"WAVE 30 TIMBER/MASONRY + CHILLER/CTI + VISQA SELF-TESTS PASSED "
        f"(2x10_I_trap=+{sec['nominal_I_overstate_pct']}%, cp_c09_trap=+{cp_sawn['c09_swap_overstate_pct']}%, "
        f"cd_wind_trap={cd_wind['deflection_error_pct']}%, carnot_C_trap={c1['celsius_trap_pct']}%, "
        f"iplv_lin_trap=+{ip2['linear_trap_overstate_pct']}%, ct_bd_trap={ct_ok['blowdown_naive_trap_pct']}%, "
        f"vis_defects={vis['defect_count']}, noop={noop['decision']})"
    )


if __name__ == "__main__":
    _run_selftests()
