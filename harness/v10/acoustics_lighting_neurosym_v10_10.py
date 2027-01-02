#!/usr/bin/env python3
"""
APEX-HERMES v10.10 (Wave 25) — Building Acoustics & SDOF Vibration Isolation
+ IESNA Zonal Cavity Photometric Lighting & ASHRAE 90.1-2022 LPD
+ Static AST Q^7 Dimensional/Buckingham-Pi Checker & Neuro-Symbolic Solver Router.

Grounded in Cycle #10 non-Kaggle engineering & AI research:
  1. AcousticsAndVibrationVerifier:
     - Sabine vs Eyring RT60 (ISO 3382 / ASTM E2235, SI 0.161 vs US 0.049, optional 4*m*V air absorption,
       alpha_bar >= 1.0 guard, Sabine overestimation audit for alpha_bar > 0.20).
     - Composite Wall Transmission Loss (STC aperture/door leak collapse) & IBC §1206 (STC/IIC >= 50 lab, >= 45 field).
     - dB logarithmic addition (incoherent 10*log10 vs coherent 20*log10) & point (-6 dB) vs line (-3 dB) spreading.
     - SDOF Vibration Isolation (fn from static deflection, transmissibility T, insertion loss -20*log10(T),
       amplification zone r < sqrt(2) and high-frequency damping degradation warnings).
  2. PhotometricLightingAndLpdVerifier:
     - IESNA Zonal Cavity / Lumen Method (RCR, LLF = LLD*LDD*BF*RSDD, E_fc / E_lux exact 10.7639104167,
       omitted-LLF under-design trap & h_ceil vs h_rc RCR inflation trap).
     - Spacing-to-Mounting-Height (S / h_mh <= SC) uniformity check.
     - ASHRAE 90.1-2022 LPD (Table 9.5.1 Building Area & Tables 9.5.2.1-1/2 Space-by-Space, §9.5.2.4 +20%
       RCR/corridor adjustment, §9.1.3/9.1.4 luminaire input watts vs nominal lamp watts driver-loss guard).
  3. NeuroSymbolicAstInvariantGuard:
     - dolfiny.units (arXiv:2601.06535v1) post-order AST Q^7 dimensional homogeneity + Level-2 scale cancellation guard.
     - Pure-Python exact rational Buckingham Pi nullspace extractor over Q (zero external deps).
     - Fail-closed neuro-symbolic solver router (AMTFV arXiv:2607.29549v1, VeriMed arXiv:2605.13817v1,
       A-CEGIS arXiv:2609.02892v1 RER monitor, SKILLFORGE arXiv:2608.29841v1 frozen-spec anti-gaming hash).
"""

from __future__ import annotations

import ast
import hashlib
import math
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple


# =============================================================================
# 1. BUILDING ACOUSTICS & SDOF VIBRATION ISOLATION VERIFIER
# =============================================================================


class AcousticsAndVibrationVerifier:
    """Deterministic verifier for Sabine/Eyring RT60, composite STC, dB math, and SDOF isolation."""

    K_SI = 0.161
    K_US = 0.049
    G_MM_S2 = 9806.65
    G_IN_S2 = 386.0886

    @classmethod
    def rt60_sabine_vs_eyring(
        cls,
        V: float,
        S: float,
        alpha_bar: float,
        si: bool = True,
        air_m: float = 0.0,
    ) -> Dict[str, Any]:
        """Compare Sabine vs Eyring RT60 and flag Sabine overestimation when alpha_bar > 0.20."""
        if V <= 0.0 or S <= 0.0 or not (0.0 < alpha_bar <= 1.0):
            raise ValueError(f"Invalid inputs: V={V}, S={S}, alpha_bar={alpha_bar}")
        k = cls.K_SI if si else cls.K_US
        t_sabine = k * V / (S * alpha_bar + 4.0 * air_m * V)
        if alpha_bar >= 1.0:
            t_eyring = 0.0
            overest_pct = float("inf")
        else:
            denom_eyr = 4.0 * air_m * V - S * math.log(1.0 - alpha_bar)
            t_eyring = k * V / denom_eyr
            overest_pct = ((t_sabine / t_eyring) - 1.0) * 100.0

        warnings: List[str] = []
        if alpha_bar > 0.20:
            warnings.append(
                f"alpha_bar={alpha_bar:.2f} > 0.20: Sabine overestimates RT60 by +{overest_pct:.1f}% vs Eyring."
            )
        return {
            "T60_sabine_s": t_sabine,
            "T60_eyring_s": t_eyring,
            "sabine_overestimate_pct": overest_pct,
            "prefer_eyring": alpha_bar > 0.20,
            "warnings": warnings,
        }

    @staticmethod
    def composite_tl_and_ibc1206(
        segments: Sequence[Tuple[float, float]],
        is_field_test: bool = False,
        iic_rating: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Composite Transmission Loss TL_comp = -10*log10(sum(A_i * 10^(-TL_i/10)) / sum(A_i)).
        Checks IBC §1206 thresholds (lab >= 50, field >= 45).
        """
        if not segments:
            raise ValueError("segments must be non-empty list of (area, TL_dB).")
        total_a = sum(a for a, _ in segments)
        if total_a <= 0.0:
            raise ValueError("Total area must be positive.")

        tau_bar = sum(a * (10.0 ** (-tl / 10.0)) for a, tl in segments) / total_a
        tl_comp = -10.0 * math.log10(tau_bar)
        tl_max_seg = max(tl for _, tl in segments)
        tl_linear_wrong = sum(a * tl for a, tl in segments) / total_a
        collapse_db = tl_max_seg - tl_comp

        ibc_min = 45.0 if is_field_test else 50.0
        stc_pass = tl_comp >= ibc_min
        iic_pass = (iic_rating >= ibc_min) if iic_rating is not None else None

        warnings: List[str] = []
        if collapse_db >= 10.0:
            warnings.append(
                f"Aperture/door leak collapses composite TL by -{collapse_db:.2f} dB "
                f"(from {tl_max_seg:.1f} dB down to {tl_comp:.2f} dB)."
            )
        if not stc_pass:
            warnings.append(f"Composite TL {tl_comp:.2f} dB fails IBC §1206 minimum ({ibc_min:.0f} dB).")
        if iic_pass is False:
            warnings.append(f"IIC {iic_rating:.1f} fails IBC §1206.3 minimum ({ibc_min:.0f}).")

        return {
            "TL_comp_dB": tl_comp,
            "TL_max_segment_dB": tl_max_seg,
            "TL_naive_linear_avg_dB": tl_linear_wrong,
            "aperture_collapse_dB": collapse_db,
            "ibc1206_min_dB": ibc_min,
            "ibc1206_airborne_pass": stc_pass,
            "ibc1206_impact_pass": iic_pass,
            "warnings": warnings,
        }

    @staticmethod
    def db_add_and_spread(
        levels_db: Sequence[float],
        coherent: bool = False,
        r1: Optional[float] = None,
        r2: Optional[float] = None,
        source_type: Literal["point", "line"] = "point",
    ) -> Dict[str, Any]:
        """Logarithmic dB addition (incoherent/coherent) + optional geometric spreading attenuation."""
        if not levels_db:
            raise ValueError("levels_db must be non-empty.")
        div = 20.0 if coherent else 10.0
        l_tot = div * math.log10(sum(10.0 ** (lvl / div) for lvl in levels_db))
        out: Dict[str, Any] = {"L_total_dB": l_tot, "coherent": coherent}
        if r1 is not None and r2 is not None:
            if r1 <= 0.0 or r2 <= 0.0:
                raise ValueError("Distances r1, r2 must be strictly positive.")
            factor = 20.0 if source_type == "point" else 10.0
            delta_db = -factor * math.log10(r2 / r1)
            out["L_at_r2_dB"] = l_tot + delta_db
            out["spreading_delta_dB"] = delta_db
        return out

    @classmethod
    def sdof_vibration_isolation(
        cls,
        f_exc_hz: float,
        delta_st: float,
        zeta: float = 0.05,
        si_mm: bool = True,
    ) -> Dict[str, Any]:
        """SDOF vibration isolator natural frequency, transmissibility, and trap checks."""
        if f_exc_hz <= 0.0 or delta_st <= 0.0 or zeta < 0.0:
            raise ValueError("Require f_exc_hz > 0, delta_st > 0, zeta >= 0.")
        g = cls.G_MM_S2 if si_mm else cls.G_IN_S2
        fn_hz = (1.0 / (2.0 * math.pi)) * math.sqrt(g / delta_st)
        r = f_exc_hz / fn_hz

        num = 1.0 + (2.0 * zeta * r) ** 2
        den = (1.0 - r ** 2) ** 2 + (2.0 * zeta * r) ** 2
        T = math.inf if den == 0.0 else math.sqrt(num / den)
        iso_pct = -math.inf if math.isinf(T) else (1.0 - T) * 100.0
        il_db = -math.inf if math.isinf(T) else -20.0 * math.log10(T)

        # Undamped reference at same r for damping trade-off check
        T_undamped = math.inf if abs(1.0 - r ** 2) < 1e-12 else 1.0 / abs(1.0 - r ** 2)
        amplifying = r < math.sqrt(2.0)

        warnings: List[str] = []
        if amplifying:
            warnings.append(
                f"AMPLIFICATION ZONE: r={r:.3f} < sqrt(2)=1.414 -> T={T:.3f} (isolator amplifies vibration!)."
            )
        elif zeta > 0.10 and T > T_undamped * 1.25:
            warnings.append(
                f"High damping zeta={zeta:.2f} at r={r:.2f} degrades high-frequency isolation "
                f"(T={T:.4f} vs undamped {T_undamped:.4f})."
            )

        return {
            "fn_hz": fn_hz,
            "r_ratio": r,
            "transmissibility_T": T,
            "isolation_efficiency_pct": iso_pct,
            "insertion_loss_dB": il_db,
            "in_amplification_zone": amplifying,
            "warnings": warnings,
        }


# =============================================================================
# 2. PHOTOMETRIC LIGHTING (IESNA ZONAL CAVITY) & ASHRAE 90.1-2022 LPD VERIFIER
# =============================================================================


class PhotometricLightingAndLpdVerifier:
    """Deterministic verifier for IESNA Zonal Cavity Lumen Method, Spacing Criterion, and ASHRAE 90.1-2022 LPD."""

    FT2_PER_M2 = (1.0 / 0.3048) ** 2  # 10.7639104167... exact international foot

    # Verified ASHRAE 90.1-2022 Ch. 9 limits (W/ft^2, RCR threshold for +20% adj. or None)
    ASHRAE_901_2022_BUILDING_AREA: Dict[str, float] = {
        "office": 0.62,
        "school_university": 0.70,
        "retail": 0.78,
        "warehouse": 0.45,
    }
    ASHRAE_901_2022_SPACE_BY_SPACE: Dict[str, Tuple[float, Optional[float]]] = {
        "office_le_150": (0.73, 8.0),
        "office_150_to_300": (0.66, 8.0),
        "office_gt_300": (0.56, 4.0),
        "classroom": (0.72, 4.0),
        "retail_sales": (0.85, 6.0),
        "corridor": (0.44, None),  # corridor width < 8 ft triggers +20%
        "warehouse_bulky": (0.33, 4.0),
        "warehouse_picking": (0.69, 6.0),
    }

    @classmethod
    def verify_zonal_cavity(
        cls,
        length_ft: float,
        width_ft: float,
        h_ceil_ft: float,
        h_cc_ft: float,
        h_wp_ft: float,
        n_luminaires: int,
        phi_lum_lm: float,
        cu: float,
        lld: float,
        ldd: float,
        bf: float = 1.0,
        rsdd: float = 0.98,
        spacing_ft: Optional[float] = None,
        sc: Optional[float] = None,
    ) -> Dict[str, Any]:
        """IESNA Zonal Cavity illuminance + LLF omission trap + h_ceil RCR trap + S/MH check."""
        h_rc = h_ceil_ft - h_cc_ft - h_wp_ft
        if h_rc <= 0.0 or length_ft <= 0.0 or width_ft <= 0.0:
            raise ValueError(f"Invalid room geometry: L={length_ft}, W={width_ft}, h_rc={h_rc}")
        if not (0.0 < cu <= 1.2) or not (0.0 < lld <= 1.0) or not (0.0 < ldd <= 1.0):
            raise ValueError("CU, LLD, and LDD must be in valid positive ranges.")

        area_ft2 = length_ft * width_ft
        perim_ft = 2.0 * (length_ft + width_ft)
        rcr = 2.5 * h_rc * perim_ft / area_ft2
        rcr_if_h_ceil_used = 2.5 * h_ceil_ft * perim_ft / area_ft2
        rcr_ceil_trap_pct = ((rcr_if_h_ceil_used / rcr) - 1.0) * 100.0

        llf = lld * ldd * bf * rsdd
        e_fc = (n_luminaires * phi_lum_lm * cu * llf) / area_ft2
        e_fc_no_llf = (n_luminaires * phi_lum_lm * cu) / area_ft2
        under_design_if_llf_omitted_pct = (1.0 - llf) * 100.0

        warnings: List[str] = []
        spacing_pass: Optional[bool] = None
        s_max_ft: Optional[float] = None
        if spacing_ft is not None and sc is not None:
            s_max_ft = sc * h_rc
            spacing_pass = spacing_ft <= s_max_ft
            if not spacing_pass:
                warnings.append(
                    f"Spacing {spacing_ft:.2f} ft exceeds S_max={s_max_ft:.2f} ft (SC={sc} * h_mh={h_rc:.2f} ft): dark spots risk."
                )

        return {
            "h_rc_ft": h_rc,
            "rcr": rcr,
            "rcr_if_h_ceil_used": rcr_if_h_ceil_used,
            "rcr_ceil_trap_inflation_pct": rcr_ceil_trap_pct,
            "llf": llf,
            "E_fc": e_fc,
            "E_lux": e_fc * cls.FT2_PER_M2,
            "E_fc_if_llf_omitted": e_fc_no_llf,
            "under_design_if_llf_omitted_pct": under_design_if_llf_omitted_pct,
            "S_max_ft": s_max_ft,
            "spacing_pass": spacing_pass,
            "warnings": warnings,
        }

    @classmethod
    def verify_ashrae_901_2022_lpd(
        cls,
        luminaire_input_watts: Sequence[float],
        area_ft2: float,
        space_or_building_key: str,
        method: Literal["space_by_space", "building_area"] = "space_by_space",
        rcr: Optional[float] = None,
        corridor_width_ft: Optional[float] = None,
        includes_driver_ballast: bool = True,
    ) -> Dict[str, Any]:
        """Verify ASHRAE 90.1-2022 LPD compliance with §9.5.2.4 geometry adj. & §9.1.3 driver-watts guard."""
        if area_ft2 <= 0.0:
            raise ValueError("area_ft2 must be positive.")

        geom_adj = False
        if method == "building_area":
            if space_or_building_key not in cls.ASHRAE_901_2022_BUILDING_AREA:
                raise ValueError(f"Unknown building_area key: {space_or_building_key}")
            base_lpd = cls.ASHRAE_901_2022_BUILDING_AREA[space_or_building_key]
        else:
            if space_or_building_key not in cls.ASHRAE_901_2022_SPACE_BY_SPACE:
                raise ValueError(f"Unknown space_by_space key: {space_or_building_key}")
            base_lpd, rcr_thr = cls.ASHRAE_901_2022_SPACE_BY_SPACE[space_or_building_key]
            if rcr is not None and rcr_thr is not None and rcr > rcr_thr:
                geom_adj = True
            elif space_or_building_key == "corridor" and corridor_width_ft is not None and corridor_width_ft < 8.0:
                geom_adj = True

        allowed_ft2 = base_lpd * (1.20 if geom_adj else 1.0)
        total_w = sum(luminaire_input_watts)
        installed_ft2 = total_w / area_ft2

        warnings: List[str] = []
        if not includes_driver_ballast:
            warnings.append(
                "ASHRAE 90.1-2022 §9.1.3 violation: nominal lamp watts used without driver/ballast losses (typically +8–15%)."
            )

        compliant = (installed_ft2 <= allowed_ft2) and includes_driver_ballast
        return {
            "installed_W_ft2": installed_ft2,
            "installed_W_m2": installed_ft2 * cls.FT2_PER_M2,
            "allowed_W_ft2": allowed_ft2,
            "allowed_W_m2": allowed_ft2 * cls.FT2_PER_M2,
            "geometry_adj_applied": geom_adj,
            "includes_driver_ballast": includes_driver_ballast,
            "compliant": compliant,
            "warnings": warnings,
        }


# =============================================================================
# 3. STATIC AST Q^7 DIMENSIONAL CHECKER, BUCKINGHAM PI & NEURO-SYMBOLIC ROUTER
# =============================================================================

# SI Q^7 order: (N, I, L, J, M, Theta, T)
DimVec = Tuple[Fraction, ...]
DIM_ZERO: DimVec = (Fraction(0),) * 7
DIM_L: DimVec = (Fraction(0), Fraction(0), Fraction(1), Fraction(0), Fraction(0), Fraction(0), Fraction(0))
DIM_M: DimVec = (Fraction(0), Fraction(0), Fraction(0), Fraction(0), Fraction(1), Fraction(0), Fraction(0))
DIM_T: DimVec = (Fraction(0), Fraction(0), Fraction(0), Fraction(0), Fraction(0), Fraction(0), Fraction(1))


def dim_add(a: DimVec, b: DimVec) -> DimVec:
    return tuple(x + y for x, y in zip(a, b))


def dim_sub(a: DimVec, b: DimVec) -> DimVec:
    return tuple(x - y for x, y in zip(a, b))


def dim_scale(a: DimVec, s: Fraction) -> DimVec:
    return tuple(x * s for x in a)


class StaticDimensionalAstChecker(ast.NodeVisitor):
    """
    Post-order AST Q^7 dimensional homogeneity + Level-2 scale cancellation checker
    inspired by dolfiny.units (arXiv:2601.06535v1).
    """

    DIMENSIONLESS_FUNCS = {"exp", "log", "log10", "sin", "cos", "tan", "sinh", "cosh", "tanh"}

    def __init__(
        self,
        var_env: Dict[str, Tuple[DimVec, float]],
        scale_warn_ratio: float = 1e12,
    ) -> None:
        self.var_env = dict(var_env)
        self.scale_warn_ratio = scale_warn_ratio
        self.errors: List[str] = []
        self.warnings: List[str] = []

    def _eval_expr(self, node: ast.AST) -> Tuple[DimVec, float]:
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            val = abs(float(node.value))
            return (DIM_ZERO, val if val > 0.0 else 1.0)
        if isinstance(node, ast.Name):
            if node.id in self.var_env:
                return self.var_env[node.id]
            self.warnings.append(f"L{node.lineno}: unknown var '{node.id}', treated as dimensionless.")
            return (DIM_ZERO, 1.0)
        if isinstance(node, ast.UnaryOp):
            return self._eval_expr(node.operand)
        if isinstance(node, ast.BinOp):
            dL, sL = self._eval_expr(node.left)
            dR, sR = self._eval_expr(node.right)
            if isinstance(node.op, (ast.Add, ast.Sub)):
                if dL != dR:
                    self.errors.append(f"L{node.lineno}: Level-1 dim mismatch in +/-: {dL} vs {dR}")
                elif min(sL, sR) > 0.0 and (max(sL, sR) / min(sL, sR)) > self.scale_warn_ratio:
                    self.warnings.append(
                        f"L{node.lineno}: Level-2 cancellation risk (scale ratio {max(sL, sR)/min(sL, sR):.2e})"
                    )
                return (dL, max(sL, sR))
            if isinstance(node.op, ast.Mult):
                return (dim_add(dL, dR), sL * sR)
            if isinstance(node.op, ast.Div):
                return (dim_sub(dL, dR), sL / sR if sR > 0.0 else sL)
            if isinstance(node.op, ast.Pow):
                if dR != DIM_ZERO:
                    self.errors.append(f"L{node.lineno}: exponent must be dimensionless, got {dR}")
                    return (dL, sL)
                if isinstance(node.right, ast.Constant) and isinstance(node.right.value, (int, float)):
                    exp = Fraction(str(node.right.value)).limit_denominator(100)
                    return (dim_scale(dL, exp), sL ** float(exp))
                self.errors.append(f"L{node.lineno}: non-constant exponent blocks static Q^7 check.")
                return (dL, sL)
        if isinstance(node, ast.Call):
            fname = (
                node.func.id
                if isinstance(node.func, ast.Name)
                else (node.func.attr if isinstance(node.func, ast.Attribute) else "")
            )
            if fname in self.DIMENSIONLESS_FUNCS and node.args:
                dA, _ = self._eval_expr(node.args[0])
                if dA != DIM_ZERO:
                    self.errors.append(f"L{node.lineno}: {fname}() requires dimensionless arg, got {dA}")
                return (DIM_ZERO, 1.0)
            if fname == "sqrt" and node.args:
                dA, sA = self._eval_expr(node.args[0])
                return (dim_scale(dA, Fraction(1, 2)), math.sqrt(max(sA, 0.0)))
        return (DIM_ZERO, 1.0)

    def visit_Assign(self, node: ast.Assign) -> None:
        d_rhs, s_rhs = self._eval_expr(node.value)
        for tgt in node.targets:
            if isinstance(tgt, ast.Name):
                if tgt.id in self.var_env and self.var_env[tgt.id][0] != d_rhs:
                    self.errors.append(
                        f"L{node.lineno}: assignment to '{tgt.id}' expects {self.var_env[tgt.id][0]}, got {d_rhs}"
                    )
                else:
                    self.var_env[tgt.id] = (d_rhs, s_rhs)


def buckingham_pi_nullspace(var_dims: Dict[str, Sequence[int | Fraction]]) -> List[Dict[str, int]]:
    """
    Pure-Python exact rational Buckingham Pi nullspace over Q (zero external deps).
    Given variable -> dimension exponent tuple, returns integer-exponent dimensionless Pi groups.
    """
    names = list(var_dims.keys())
    if not names:
        return []
    n_vars = len(names)
    k_dims = len(var_dims[names[0]])
    # Build k_dims x n_vars matrix M over Fraction
    M: List[List[Fraction]] = [
        [Fraction(var_dims[names[c]][r]) for c in range(n_vars)]
        for r in range(k_dims)
    ]

    # Exact RREF over Q
    pivots: List[int] = []
    row = 0
    for col in range(n_vars):
        if row >= k_dims:
            break
        piv = None
        for r in range(row, k_dims):
            if M[r][col] != 0:
                piv = r
                break
        if piv is None:
            continue
        M[row], M[piv] = M[piv], M[row]
        pv = M[row][col]
        M[row] = [x / pv for x in M[row]]
        for r in range(k_dims):
            if r != row and M[r][col] != 0:
                fac = M[r][col]
                M[r] = [M[r][c] - fac * M[row][c] for c in range(n_vars)]
        pivots.append(col)
        row += 1

    pivot_set = set(pivots)
    free_cols = [c for c in range(n_vars) if c not in pivot_set]
    groups: List[Dict[str, int]] = []
    for fc in free_cols:
        vec = [Fraction(0)] * n_vars
        vec[fc] = Fraction(1)
        for r_idx, pc in enumerate(pivots):
            vec[pc] = -M[r_idx][fc]
        # Scale to smallest integer vector
        lcm_den = 1
        for q in vec:
            lcm_den = math.lcm(lcm_den, q.denominator)
        int_vec = [int(q * lcm_den) for q in vec]
        groups.append({names[i]: e for i, e in enumerate(int_vec) if e != 0})
    return groups


RouteName = Literal["ast_dim", "sympy", "z3", "cp_sat", "numeric_iv"]


@dataclass
class CegisRepairLedger:
    """
    Tracks A-CEGIS Refinement Efficiency Ratio (RER = sum(fixes) / max(1, sum(breaks)))
    and SKILLFORGE frozen-spec hash so the LLM cannot weaken postconditions during repair.
    """

    frozen_spec_sha256: str
    max_iters: int = 5
    min_rer_after_turn2: float = 1.0
    total_fixes: int = 0
    total_breaks: int = 0
    iters: int = 0

    @classmethod
    def from_spec(cls, spec_text: str, max_iters: int = 5) -> "CegisRepairLedger":
        h = hashlib.sha256(spec_text.encode("utf-8")).hexdigest()
        return cls(frozen_spec_sha256=h, max_iters=max_iters)

    def record_turn(self, current_spec_text: str, fixes: int, breaks: int) -> Dict[str, Any]:
        self.iters += 1
        self.total_fixes += fixes
        self.total_breaks += breaks
        rer = self.total_fixes / max(1, self.total_breaks)
        spec_intact = hashlib.sha256(current_spec_text.encode("utf-8")).hexdigest() == self.frozen_spec_sha256
        abort_reason: Optional[str] = None
        if not spec_intact:
            abort_reason = "SPEC_TAMPERED: postcondition hash changed (SKILLFORGE anti-gaming guard)."
        elif self.iters >= 2 and rer < self.min_rer_after_turn2:
            abort_reason = f"OSCILLATORY_REPAIR: RER={rer:.2f} < {self.min_rer_after_turn2:.2f}."
        elif self.iters > self.max_iters:
            abort_reason = f"MAX_ITERS_EXCEEDED ({self.iters} > {self.max_iters})."
        return {
            "iter": self.iters,
            "rer": rer,
            "spec_intact": spec_intact,
            "continue_repair": abort_reason is None,
            "abort_reason": abort_reason,
        }


class NeuroSymbolicSolverRouter:
    """Fail-closed neuro-symbolic solver router for Gemini 4 Neon (AMTFV + VeriMed + MathKernel)."""

    @staticmethod
    def select_route(
        kind: str,
        is_linear: bool = True,
        is_discrete: bool = False,
        has_transcendental: bool = False,
    ) -> Dict[str, Any]:
        if kind in {"unit_check", "equation_ast", "buckingham_pi"}:
            return {"route": "ast_dim", "timeout_s": 0.05, "evidence": "static_Q7_proof"}
        if kind in {"algebra_identity", "symbolic_deriv", "exact_rational"}:
            return {"route": "sympy", "timeout_s": 2.0, "evidence": "symbolic_equivalence"}
        if is_discrete and kind in {"scheduling", "combinatorial", "allocation"}:
            return {"route": "cp_sat", "timeout_s": 10.0, "evidence": "optimal_or_infeasible"}
        if has_transcendental or not is_linear:
            # Avoid raw Z3 NRA timeouts; route to certified interval arithmetic / scipy
            return {"route": "numeric_iv", "timeout_s": 15.0, "evidence": "interval_enclosure"}
        return {"route": "z3", "timeout_s": 5.0, "evidence": "unsat_or_counterexample_witness"}

    @staticmethod
    def check_code_dimensions(
        source_code: str,
        var_env: Dict[str, Tuple[DimVec, float]],
        scale_warn_ratio: float = 1e12,
    ) -> Dict[str, Any]:
        tree = ast.parse(source_code)
        checker = StaticDimensionalAstChecker(var_env=var_env, scale_warn_ratio=scale_warn_ratio)
        checker.visit(tree)
        verdict = "ADMIT" if not checker.errors else "DENY"
        return {
            "route": "ast_dim",
            "verdict": verdict,
            "errors": checker.errors,
            "warnings": checker.warnings,
        }


# =============================================================================
# SELF-TEST SUITE
# =============================================================================


def run_selftest() -> None:
    # 1. Acoustics & Vibration Isolation
    rt = AcousticsAndVibrationVerifier.rt60_sabine_vs_eyring(V=100.0, S=145.0, alpha_bar=0.40, si=True)
    assert rt["prefer_eyring"] is True
    assert abs(rt["sabine_overestimate_pct"] - 27.71) < 0.2

    # STC 55 wall + 0.5% open slit (TL=0) collapses to ~23.01 dB (-31.99 dB) & fails IBC §1206
    tl = AcousticsAndVibrationVerifier.composite_tl_and_ibc1206([(99.5, 55.0), (0.5, 0.0)], is_field_test=False)
    assert abs(tl["TL_comp_dB"] - 23.01) < 0.05
    assert tl["ibc1206_airborne_pass"] is False

    # dB addition & spreading: two 80 dB incoherent = 83.01 dB, doubling distance point source = -6.02 dB
    db = AcousticsAndVibrationVerifier.db_add_and_spread([80.0, 80.0], coherent=False, r1=5.0, r2=10.0, source_type="point")
    assert abs(db["L_total_dB"] - 83.0103) < 0.01
    assert abs(db["spreading_delta_dB"] + 6.0206) < 0.01

    # SDOF isolator: r=1.0 -> amplification; 1750 rpm (29.17 Hz) on 1 in spring -> fn=3.127 Hz, T=0.0159 at zeta=0.05
    vib_amp = AcousticsAndVibrationVerifier.sdof_vibration_isolation(f_exc_hz=3.5, delta_st=1.0, zeta=0.05, si_mm=False)
    assert vib_amp["in_amplification_zone"] is True
    vib_iso = AcousticsAndVibrationVerifier.sdof_vibration_isolation(f_exc_hz=1750.0 / 60.0, delta_st=1.0, zeta=0.05, si_mm=False)
    assert vib_iso["in_amplification_zone"] is False
    assert abs(vib_iso["fn_hz"] - 3.1273) < 0.01
    assert abs(vib_iso["isolation_efficiency_pct"] - 98.41) < 0.1

    # 2. Photometric Lighting & ASHRAE 90.1-2022 LPD
    zc = PhotometricLightingAndLpdVerifier.verify_zonal_cavity(
        length_ft=40.0, width_ft=30.0, h_ceil_ft=10.0, h_cc_ft=0.0, h_wp_ft=2.5,
        n_luminaires=16, phi_lum_lm=5000.0, cu=0.65, lld=0.88, ldd=0.90, bf=1.0, rsdd=0.95,
        spacing_ft=12.0, sc=1.2,
    )
    assert abs(zc["rcr"] - 2.1875) < 1e-4
    assert abs(zc["rcr_ceil_trap_inflation_pct"] - 33.33) < 0.1
    assert abs(zc["E_fc"] - 32.604) < 0.05
    assert abs(zc["under_design_if_llf_omitted_pct"] - 24.76) < 0.1
    assert zc["spacing_pass"] is False  # 12 ft > S_max = 1.2 * 7.5 = 9.0 ft

    lpd_ok = PhotometricLightingAndLpdVerifier.verify_ashrae_901_2022_lpd(
        luminaire_input_watts=[35.0] * 16, area_ft2=1200.0, space_or_building_key="office_gt_300",
        method="space_by_space", rcr=2.19, includes_driver_ballast=True,
    )
    assert lpd_ok["compliant"] is True
    lpd_trap = PhotometricLightingAndLpdVerifier.verify_ashrae_901_2022_lpd(
        luminaire_input_watts=[35.0] * 16, area_ft2=1200.0, space_or_building_key="office_gt_300",
        method="space_by_space", rcr=2.19, includes_driver_ballast=False,
    )
    assert lpd_trap["compliant"] is False  # caught §9.1.3 driver-watts omission

    # 3. Static AST Q^7 Dimensional Checker, Buckingham Pi & Neuro-Symbolic Router
    # Pressure [M L^-1 T^-2], rho [M L^-3], z [L], g [L T^-2]
    dim_p = dim_sub(dim_sub(DIM_M, DIM_L), dim_scale(DIM_T, Fraction(2)))
    dim_rho = dim_sub(DIM_M, dim_scale(DIM_L, Fraction(3)))
    dim_g = dim_sub(DIM_L, dim_scale(DIM_T, Fraction(2)))
    env = {"P": (dim_p, 1e5), "rho": (dim_rho, 1e3), "z": (DIM_L, 10.0), "g": (dim_g, 9.81)}

    bad_hydrostatic = "P_tot = P + rho * z"  # missing g!
    res_bad = NeuroSymbolicSolverRouter.check_code_dimensions(bad_hydrostatic, env)
    assert res_bad["verdict"] == "DENY" and len(res_bad["errors"]) == 1

    good_hydrostatic = "P_tot = P + rho * g * z"
    res_good = NeuroSymbolicSolverRouter.check_code_dimensions(good_hydrostatic, env)
    assert res_good["verdict"] == "ADMIT" and len(res_good["errors"]) == 0

    # Level-2 cancellation warning (u_ref/l_ref = 1e-16 added to 1.0)
    res_cancel = NeuroSymbolicSolverRouter.check_code_dimensions(
        "F = 1.0 + strain", {"strain": (DIM_ZERO, 1e-16)}
    )
    assert res_cancel["verdict"] == "ADMIT" and len(res_cancel["warnings"]) == 1

    # Buckingham Pi on Navier-Stokes (rho, U, L, mu, g, p) -> 3 exact dimensionless groups (Re, Fr, Eu)
    pi_groups = buckingham_pi_nullspace({
        "rho": (-3, 1, 0), "U": (1, 0, -1), "L": (1, 0, 0),
        "mu": (-1, 1, -1), "g": (1, 0, -2), "p": (-1, 1, -2),
    })
    assert len(pi_groups) == 3

    # Router & CEGIS anti-gaming + RER check
    assert NeuroSymbolicSolverRouter.select_route("safety_bounds", is_linear=True)["route"] == "z3"
    assert NeuroSymbolicSolverRouter.select_route("nonlinear_ode", is_linear=False)["route"] == "numeric_iv"
    ledger = CegisRepairLedger.from_spec("TL_comp >= 50 and E_fc >= 30")
    t1 = ledger.record_turn("TL_comp >= 50 and E_fc >= 30", fixes=3, breaks=1)
    assert t1["continue_repair"] is True and t1["rer"] == 3.0
    t_tamper = ledger.record_turn("TL_comp >= 35 and E_fc >= 30", fixes=1, breaks=0)
    assert t_tamper["continue_repair"] is False and "SPEC_TAMPERED" in (t_tamper["abort_reason"] or "")

    print(
        f"wave25_acoustics_lighting_neurosym_v10_10.py SELFTEST: ALL PASSED "
        f"(sabine_err=+{rt['sabine_overestimate_pct']:.1f}%, slit_TL={tl['TL_comp_dB']:.2f}dB, "
        f"vib_iso={vib_iso['isolation_efficiency_pct']:.1f}%, llf_trap=-{zc['under_design_if_llf_omitted_pct']:.1f}%, "
        f"pi_groups={len(pi_groups)}, ast_missing_g=DENY)"
    )


if __name__ == "__main__":
    run_selftest()
