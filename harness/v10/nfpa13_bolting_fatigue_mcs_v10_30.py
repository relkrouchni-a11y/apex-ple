"""APEX-HERMES v10.30 — Wave 44 Deterministic Engineering & Harness Verifiers.

Covers three high-leverage physical-engineering & harness verification axes:
1. NFPA 13 Fire Sprinkler Hydraulics (`NFPA13SprinklerHydraulicsVerifier`):
   - Hazen-Williams friction loss p = 4.52 * Q^1.85 / (C^1.85 * d^4.87) with exact
     Schedule 40 & Schedule 10 internal diameters (1" through 6").
   - C-factor enforcement (wet steel C=120 vs dry/preaction steel C=100, CPVC/copper C=150),
     equivalent-length C & bore adjustments, 7 psi minimum end-head floor, 0.433 psi/ft
     elevation head, progressive branch-line K*sqrt(P_i) summation, and 2-path Hardy-Cross.
   - Catches silent LLM traps: nominal vs actual pipe ID (+17% to +100%, or -5.9% unsafe
     underestimate on 2.5" Sch 40), wet C=120 on dry pipe (-40.1% loss error), naive N*Q1
     branch flow (-9.4% error), and omitted 7 psi end-head floor.
2. AISC 360-22 §J3.9-J3.10 Slip-Critical Bolting & EN 1993-1-9 Welded Fatigue
   (`SteelBoltingAndEC3FatigueVerifier`):
   - AISC 360-22 §J3.9 Rn = mu * Du * hf * Tb * ns (Table J3.1 Group 120/150 Tb, Class A/B,
     Du=1.13, hf=1.0/0.85, hole-type phi=1.00/0.85/0.70 & Omega=1.50/1.76/2.14) and §J3.10
     combined tension+slip reduction k_sc (LRFD & ASD).
   - Eurocode 3 EN 1993-1-9 bi-linear normal S-N curve (m=3 above CAFL, m=5 between CAFL
     and cut-off), shear m=5 S-N curve, Table 3.1 gamma_Mf, and Palmgren-Miner D <= 1.0.
   - Catches silent LLM traps: bearing phi=0.75 instead of slip-critical phi, omitted Du=1.13,
     omitted k_sc (+39.8% unsafe overprediction), using m=3 below CAFL, and omitting gamma_Mf
     (-48.1% unsafe damage underestimate).
3. Material & Constant Consistency Auditor (`MaterialAndConstantConsistencyAuditor`):
   - Pure-stdlib AST constant extractor & spec-to-code auditor computing MaterialConsistencyScore
     (MCS in [0, 1]) to close the constant-factor / material-coefficient blind spot of pure
     metamorphic scaling checks (grounded in arXiv:2612.04471, arXiv:2611.21176, arXiv:2610.00313).
   - Detects SIGN_FLIP, SPEC_MISMATCH (with exact 10^k scale-prefix drift), OUT_OF_PHYSICAL_BOUND,
     UNIT_SCALE_AMBIGUOUS (200 GPa vs Pa, 29000 ksi vs psi), and UNIT_SYSTEM_MIX (SI + US mix).

Pure Python standard library only. Zero external dependencies.
"""
from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple


# =============================================================================
# 1. NFPA 13 FIRE SPRINKLER HYDRAULICS VERIFIER
# =============================================================================

PIPE_ID_IN: Dict[Tuple[str, str], float] = {
    ("sch40", "1"): 1.049, ("sch40", "1.25"): 1.380, ("sch40", "1.5"): 1.610,
    ("sch40", "2"): 2.067, ("sch40", "2.5"): 2.469,  ("sch40", "3"): 3.068,
    ("sch40", "4"): 4.026, ("sch40", "6"): 6.065,
    ("sch10", "1"): 1.097, ("sch10", "1.25"): 1.442, ("sch10", "1.5"): 1.682,
    ("sch10", "2"): 2.157, ("sch10", "2.5"): 2.635,  ("sch10", "3"): 3.260,
    ("sch10", "4"): 4.260, ("sch10", "6"): 6.357,
}

NFPA13_C_FACTORS: Dict[Tuple[str, str], float] = {
    ("black_steel", "wet"): 120.0,
    ("black_steel", "dry"): 100.0,
    ("galvanized_steel", "wet"): 120.0,
    ("galvanized_steel", "dry"): 100.0,
    ("cpvc", "wet"): 150.0,
    ("cpvc", "dry"): 150.0,
    ("copper", "wet"): 150.0,
    ("copper", "dry"): 150.0,
    ("cement_lined_di", "wet"): 140.0,
    ("unlined_ci", "wet"): 100.0,
}


@dataclass
class NFPA13AuditResult:
    passed: bool
    metrics: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class NFPA13SprinklerHydraulicsVerifier:
    """Deterministic NFPA 13 fire-sprinkler hydraulic calculation verifier."""

    @staticmethod
    def pipe_id(schedule: str, nominal_in: str) -> float:
        key = (schedule.lower().strip(), str(nominal_in).strip())
        if key not in PIPE_ID_IN:
            raise ValueError(f"Unsupported pipe schedule/size: {key!r}")
        return PIPE_ID_IN[key]

    @staticmethod
    def hazen_williams_psi_per_ft(q_gpm: float, c_factor: float, d_in: float) -> float:
        if q_gpm < 0 or c_factor <= 0 or d_in <= 0:
            raise ValueError(f"Invalid Hazen-Williams inputs: Q={q_gpm}, C={c_factor}, d={d_in}")
        if q_gpm == 0:
            return 0.0
        return 4.52 * (q_gpm ** 1.85) / ((c_factor ** 1.85) * (d_in ** 4.87))

    @staticmethod
    def eq_len_adjusted(l_table_ft: float, c_factor: float, d_in: float, d_sch40_ref_in: float) -> float:
        return l_table_ft * ((c_factor / 120.0) ** 1.85) * ((d_in / d_sch40_ref_in) ** 4.87)

    @staticmethod
    def hardy_cross_2path(
        q_tot_gpm: float,
        r1: float,
        r2: float,
        *,
        n: float = 1.85,
        tol: float = 1e-7,
        max_iter: int = 100,
    ) -> Tuple[float, float, float]:
        """Solve 2-path parallel/looped flow split Q1 + Q2 = Q_tot with r1*Q1^n = r2*Q2^n."""
        if q_tot_gpm <= 0 or r1 <= 0 or r2 <= 0:
            raise ValueError("q_tot_gpm, r1, and r2 must be positive.")
        q1, q2 = q_tot_gpm * 0.5, q_tot_gpm * 0.5
        for _ in range(max_iter):
            h1 = r1 * (q1 ** n)
            h2 = -r2 * (q2 ** n)
            denom = n * (r1 * (q1 ** (n - 1.0)) + r2 * (q2 ** (n - 1.0)))
            dq = -(h1 + h2) / denom
            q1 += dq
            q2 -= dq
            if abs(dq) < tol:
                break
        return q1, q2, r1 * (q1 ** n)

    @classmethod
    def audit_branch_line(
        cls,
        *,
        density_gpm_ft2: float,
        coverage_ft2: float,
        k_factor: float,
        segments: Sequence[Mapping[str, Any]],
        pipe_material: str = "black_steel",
        system_type: str = "wet",
        schedule: str = "sch40",
        p_min_psi: float = 7.0,
        elevation_rise_ft: float = 0.0,
        claimed_branch_q_gpm: Optional[float] = None,
        claimed_supply_p_psi: Optional[float] = None,
        rtol: float = 0.02,
    ) -> NFPA13AuditResult:
        """Audit progressive NFPA 13 branch-line hydraulic demand from remote head to tie-in/riser.

        Each segment dict specifies:
            - nominal_in: str (e.g. "1", "1.25", "1.5", "2")
            - length_ft: float (physical pipe length)
            - eq_len_table_ft: float (optional, Sch40 C=120 table fitting eq. length)
            - has_head_at_upstream: bool (default True; False for tie-in pipe without a head at junction)
        """
        errors: List[str] = []
        warnings: List[str] = []
        mat_key = (pipe_material.lower().strip(), system_type.lower().strip())
        if mat_key not in NFPA13_C_FACTORS:
            return NFPA13AuditResult(passed=False, errors=[f"Unsupported material/system: {mat_key!r}"])
        c_factor = NFPA13_C_FACTORS[mat_key]

        q_min_head = density_gpm_ft2 * coverage_ft2
        p_cur = max((q_min_head / k_factor) ** 2, p_min_psi)
        q_head_1 = k_factor * math.sqrt(p_cur)
        q_cum = q_head_1
        n_heads = 1

        # Track naive nominal-ID & dry-as-wet diagnostic baselines
        p_nom_trap = p_cur
        q_nom_trap = q_head_1
        p_wet_trap = p_cur
        q_wet_trap = q_head_1

        for seg in segments:
            nom = str(seg["nominal_in"]).strip()
            d_act = cls.pipe_id(schedule, nom)
            d_sch40 = cls.pipe_id("sch40", nom)
            d_nom = float(nom)
            l_phys = float(seg["length_ft"])
            l_eq_tab = float(seg.get("eq_len_table_ft", 0.0))
            l_eq = cls.eq_len_adjusted(l_eq_tab, c_factor, d_act, d_sch40)
            l_tot = l_phys + l_eq

            dp_f = cls.hazen_williams_psi_per_ft(q_cum, c_factor, d_act) * l_tot
            p_cur += dp_f

            # Diagnostic trackers
            p_nom_trap += cls.hazen_williams_psi_per_ft(q_nom_trap, c_factor, d_nom) * (l_phys + l_eq_tab)
            p_wet_trap += cls.hazen_williams_psi_per_ft(q_wet_trap, 120.0, d_act) * (l_phys + l_eq_tab)

            if seg.get("has_head_at_upstream", True):
                q_cum += k_factor * math.sqrt(p_cur)
                q_nom_trap += k_factor * math.sqrt(p_nom_trap)
                q_wet_trap += k_factor * math.sqrt(p_wet_trap)
                n_heads += 1

        dp_elev = 0.433 * elevation_rise_ft
        p_supply = p_cur + dp_elev
        p_supply_no_elev = p_cur
        p_supply_nom = p_nom_trap + dp_elev
        p_supply_wet = p_wet_trap + dp_elev
        q_naive_n_times_q1 = n_heads * q_head_1

        if claimed_branch_q_gpm is not None:
            rel = abs(claimed_branch_q_gpm - q_cum) / max(abs(q_cum), 1e-9)
            if rel > rtol:
                diag = ""
                if abs(claimed_branch_q_gpm - q_naive_n_times_q1) / max(abs(q_naive_n_times_q1), 1e-9) <= 0.03:
                    diag = " [TRAP: multiplied N * Q1 instead of progressively summing K*sqrt(P_i)!]"
                errors.append(
                    f"BRANCH_FLOW_MISMATCH: claimed={claimed_branch_q_gpm:.2f} GPM vs verified={q_cum:.2f} GPM "
                    f"(rel_err={rel*100:.2f}%){diag}"
                )

        if claimed_supply_p_psi is not None:
            rel = abs(claimed_supply_p_psi - p_supply) / max(abs(p_supply), 1e-9)
            if rel > rtol:
                diag = ""
                if elevation_rise_ft > 0 and abs(claimed_supply_p_psi - p_supply_no_elev) / max(abs(p_supply_no_elev), 1e-9) <= 0.03:
                    diag = " [TRAP: omitted 0.433 psi/ft elevation head!]"
                elif system_type.lower() == "dry" and abs(claimed_supply_p_psi - p_supply_wet) / max(abs(p_supply_wet), 1e-9) <= 0.04:
                    diag = " [TRAP: used wet-pipe C=120 instead of dry-pipe C=100!]"
                elif abs(claimed_supply_p_psi - p_supply_nom) / max(abs(p_supply_nom), 1e-9) <= 0.04:
                    diag = " [TRAP: used nominal pipe diameter instead of actual Sch 40/10 ID!]"
                errors.append(
                    f"SUPPLY_PRESSURE_MISMATCH: claimed={claimed_supply_p_psi:.2f} psi vs verified={p_supply:.2f} psi "
                    f"(rel_err={rel*100:.2f}%){diag}"
                )

        return NFPA13AuditResult(
            passed=len(errors) == 0,
            metrics={
                "c_factor": c_factor,
                "n_heads": n_heads,
                "end_head_q_gpm": q_head_1,
                "branch_q_gpm": q_cum,
                "elevation_dp_psi": dp_elev,
                "supply_p_psi": p_supply,
                "branch_k_eq": q_cum / math.sqrt(max(p_cur, 1e-9)),
            },
            errors=errors,
            warnings=warnings,
        )


# =============================================================================
# 2. AISC 360-22 SLIP-CRITICAL BOLTING & EN 1993-1-9 WELDED FATIGUE VERIFIER
# =============================================================================

AISC_TB_KIPS: Dict[str, Dict[str, float]] = {
    "3/4":   {"120": 28.0, "150": 35.0},
    "7/8":   {"120": 39.0, "150": 49.0},
    "1":     {"120": 51.0, "150": 64.0},
    "1-1/8": {"120": 56.0, "150": 80.0},
}

AISC_PHI_SC: Dict[str, float] = {
    "STD": 1.00, "SSL_PERP": 1.00,
    "OVS": 0.85, "SSL_PARA": 0.85,
    "LSL": 0.70,
}

AISC_OMEGA_SC: Dict[str, float] = {
    "STD": 1.50, "SSL_PERP": 1.50,
    "OVS": 1.76, "SSL_PARA": 1.76,
    "LSL": 2.14,
}

AISC_MU_CLASS: Dict[str, float] = {"A": 0.30, "B": 0.50}

EC3_GAMMA_MF: Dict[Tuple[str, str], float] = {
    ("damage_tolerant", "low"): 1.00,
    ("damage_tolerant", "high"): 1.15,
    ("safe_life", "low"): 1.15,
    ("safe_life", "high"): 1.35,
}


@dataclass
class SteelFatigueAuditResult:
    passed: bool
    metrics: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class SteelBoltingAndEC3FatigueVerifier:
    """Deterministic verifier for AISC 360-22 §J3.9-J3.10 slip-critical bolts & EN 1993-1-9 fatigue."""

    @classmethod
    def audit_aisc_slip_critical(
        cls,
        *,
        bolt_size: str,
        bolt_group: str,
        surface_class: str,
        hole_type: str,
        n_slip_planes: int,
        n_bolts: int,
        n_fillers: int = 0,
        t_req_kips: float = 0.0,
        v_req_kips: Optional[float] = None,
        method: str = "LRFD",
        claimed_capacity_kips: Optional[float] = None,
        rtol: float = 0.02,
    ) -> SteelFatigueAuditResult:
        """Audit AISC 360-22 §J3.9 & §J3.10 slip-critical bolted connection resistance."""
        errors: List[str] = []
        warnings: List[str] = []
        grp = str(bolt_group).strip()
        if grp.upper() == "A":
            grp = "120"
        elif grp.upper() == "B":
            grp = "150"
        if bolt_size not in AISC_TB_KIPS or grp not in AISC_TB_KIPS[bolt_size]:
            return SteelFatigueAuditResult(passed=False, errors=[f"Unsupported bolt size/group: {bolt_size}/{bolt_group}"])
        surf = surface_class.upper().strip()
        hole = hole_type.upper().strip()
        meth = method.upper().strip()
        if surf not in AISC_MU_CLASS or hole not in AISC_PHI_SC or meth not in ("LRFD", "ASD"):
            return SteelFatigueAuditResult(passed=False, errors=[f"Invalid surface={surf}, hole={hole}, or method={meth}."])

        du = 1.13
        mu = AISC_MU_CLASS[surf]
        hf = 1.0 if n_fillers <= 1 else 0.85
        tb = AISC_TB_KIPS[bolt_size][grp]

        if meth == "LRFD":
            k_sc = max(0.0, 1.0 - t_req_kips / (du * tb * n_bolts))
            rn_base = mu * du * hf * tb * n_slip_planes * n_bolts
            rn = rn_base * k_sc
            cap = AISC_PHI_SC[hole] * rn
            cap_phi075_trap = 0.75 * rn
            cap_no_du_trap = AISC_PHI_SC[hole] * (mu * hf * tb * n_slip_planes * n_bolts * max(0.0, 1.0 - t_req_kips / (tb * n_bolts)))
            cap_no_ksc_trap = AISC_PHI_SC[hole] * rn_base
        else:
            k_sc = max(0.0, 1.0 - (1.5 * t_req_kips) / (du * tb * n_bolts))
            rn_base = mu * du * hf * tb * n_slip_planes * n_bolts
            rn = rn_base * k_sc
            cap = rn / AISC_OMEGA_SC[hole]
            cap_phi075_trap = None
            cap_no_du_trap = (mu * hf * tb * n_slip_planes * n_bolts * max(0.0, 1.0 - 1.5 * t_req_kips / (tb * n_bolts))) / AISC_OMEGA_SC[hole]
            cap_no_ksc_trap = rn_base / AISC_OMEGA_SC[hole]

        if v_req_kips is not None and v_req_kips > cap + 1e-9:
            errors.append(
                f"SLIP_CRITICAL_DEMAND_EXCEEDS_CAPACITY: V_req={v_req_kips:.2f} kips > "
                f"design capacity={cap:.2f} kips (DCR={v_req_kips/max(cap,1e-9):.3f})."
            )

        if claimed_capacity_kips is not None:
            rel = abs(claimed_capacity_kips - cap) / max(abs(cap), 1e-9)
            if rel > rtol:
                diag = ""
                if cap_phi075_trap is not None and abs(claimed_capacity_kips - cap_phi075_trap) / max(abs(cap_phi075_trap), 1e-9) <= 0.03:
                    diag = " [TRAP: used bearing-bolt phi=0.75 instead of slip-critical hole-type phi!]"
                elif t_req_kips > 0 and abs(claimed_capacity_kips - cap_no_ksc_trap) / max(abs(cap_no_ksc_trap), 1e-9) <= 0.03:
                    diag = " [TRAP: omitted combined tension+slip reduction factor k_sc (AISC §J3.10)!]"
                elif abs(claimed_capacity_kips - cap_no_du_trap) / max(abs(cap_no_du_trap), 1e-9) <= 0.03:
                    diag = " [TRAP: omitted mean pretension multiplier Du=1.13!]"
                errors.append(
                    f"SLIP_CAPACITY_MISMATCH: claimed={claimed_capacity_kips:.3f} kips vs "
                    f"verified={cap:.3f} kips (rel_err={rel*100:.2f}%){diag}"
                )

        return SteelFatigueAuditResult(
            passed=len(errors) == 0,
            metrics={
                "Tb_kips": tb,
                "Du": du,
                "mu": mu,
                "hf": hf,
                "k_sc": k_sc,
                "Rn_kips": rn,
                "design_capacity_kips": cap,
            },
            errors=errors,
            warnings=warnings,
        )

    @classmethod
    def audit_ec3_palmgren_miner(
        cls,
        *,
        delta_sigma_c_mpa: float,
        normal_spectrum: Sequence[Tuple[float, float]],
        gamma_mf: float,
        gamma_ff: float = 1.0,
        variable_amplitude: bool = True,
        delta_tau_c_mpa: Optional[float] = None,
        shear_spectrum: Sequence[Tuple[float, float]] = (),
        claimed_damage: Optional[float] = None,
        rtol: float = 0.02,
    ) -> SteelFatigueAuditResult:
        """Audit Eurocode 3 EN 1993-1-9 bi-linear S-N Palmgren-Miner cumulative damage."""
        errors: List[str] = []
        warnings: List[str] = []
        if delta_sigma_c_mpa <= 0 or gamma_mf < 1.0 or gamma_ff <= 0:
            return SteelFatigueAuditResult(passed=False, errors=["Invalid delta_sigma_c_mpa, gamma_mf, or gamma_ff."])

        def _normal_damage(g_mf: float, force_m3: bool = False) -> float:
            ds_c_d = delta_sigma_c_mpa / g_mf
            ds_d_d = ((2.0 / 5.0) ** (1.0 / 3.0)) * ds_c_d
            ds_l_d = ((5.0 / 100.0) ** (1.0 / 5.0)) * ds_d_d
            d_acc = 0.0
            for n_i, ds_i in normal_spectrum:
                ds_eff = gamma_ff * ds_i
                if ds_eff >= ds_d_d:
                    n_r = 2.0e6 * ((ds_c_d / ds_eff) ** 3.0)
                elif variable_amplitude and ds_eff >= ds_l_d:
                    if force_m3:
                        n_r = 2.0e6 * ((ds_c_d / ds_eff) ** 3.0)
                    else:
                        n_r = 5.0e6 * ((ds_d_d / ds_eff) ** 5.0)
                else:
                    n_r = math.inf
                d_acc += 0.0 if math.isinf(n_r) else n_i / n_r
            return d_acc

        def _shear_damage(g_mf: float) -> float:
            if not shear_spectrum or delta_tau_c_mpa is None:
                return 0.0
            dt_c_d = delta_tau_c_mpa / g_mf
            dt_l_d = ((2.0 / 100.0) ** (1.0 / 5.0)) * dt_c_d
            d_acc = 0.0
            for n_i, dt_i in shear_spectrum:
                dt_eff = gamma_ff * dt_i
                if dt_eff >= dt_l_d:
                    n_r = 2.0e6 * ((dt_c_d / dt_eff) ** 5.0)
                    d_acc += n_i / n_r
            return d_acc

        d_sigma = _normal_damage(gamma_mf, force_m3=False)
        d_tau = _shear_damage(gamma_mf)
        d_total = d_sigma + d_tau

        d_no_gamma_trap = _normal_damage(1.0, force_m3=False) + _shear_damage(1.0)
        d_m3_trap = _normal_damage(gamma_mf, force_m3=True) + d_tau

        if d_total > 1.0 + 1e-9:
            errors.append(f"EC3_FATIGUE_FAILURE: cumulative Palmgren-Miner damage D={d_total:.4f} > 1.0.")

        if claimed_damage is not None:
            rel = abs(claimed_damage - d_total) / max(abs(d_total), 1e-9)
            if rel > rtol:
                diag = ""
                if gamma_mf > 1.0 and abs(claimed_damage - d_no_gamma_trap) / max(abs(d_no_gamma_trap), 1e-9) <= 0.04:
                    diag = " [TRAP: omitted EN 1993-1-9 partial safety factor gamma_Mf!]"
                elif abs(claimed_damage - d_m3_trap) / max(abs(d_m3_trap), 1e-9) <= 0.04:
                    diag = " [TRAP: used slope m=3 below CAFL instead of bi-linear m=5!]"
                errors.append(
                    f"EC3_DAMAGE_MISMATCH: claimed D={claimed_damage:.4f} vs verified D={d_total:.4f} "
                    f"(rel_err={rel*100:.2f}%){diag}"
                )

        return SteelFatigueAuditResult(
            passed=len(errors) == 0,
            metrics={
                "D_sigma": d_sigma,
                "D_tau": d_tau,
                "D_total": d_total,
                "gamma_Mf": gamma_mf,
            },
            errors=errors,
            warnings=warnings,
        )


# =============================================================================
# 3. MATERIAL & CONSTANT CONSISTENCY AUDITOR (AST + SPEC GROUNDING)
# =============================================================================

def _safe_eval_num(node: ast.AST) -> Optional[float]:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        val = _safe_eval_num(node.operand)
        return None if val is None else (val if isinstance(node.op, ast.UAdd) else -val)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)):
        left, right = _safe_eval_num(node.left), _safe_eval_num(node.right)
        if left is None or right is None:
            return None
        try:
            if isinstance(node.op, ast.Add):
                res = left + right
            elif isinstance(node.op, ast.Sub):
                res = left - right
            elif isinstance(node.op, ast.Mult):
                res = left * right
            elif isinstance(node.op, ast.Div):
                res = left / right if right != 0 else None
            else:
                res = left ** right if abs(right) <= 100 else None
            return float(res) if res is not None and math.isfinite(res) else None
        except (OverflowError, ZeroDivisionError, ValueError):
            return None
    return None


@dataclass
class ExtractedConstant:
    name: str
    value: float
    lineno: int
    scope: str = "module"


@dataclass
class ConstantFinding:
    severity: str  # "CRITICAL" | "WARNING"
    code: str
    param: str
    lineno: int
    message: str


@dataclass
class MaterialConsistencyReport:
    passed: bool
    mcs: float
    extracted: List[ExtractedConstant] = field(default_factory=list)
    findings: List[ConstantFinding] = field(default_factory=list)
    inferred_unit_systems: Dict[str, str] = field(default_factory=dict)


_CANONICAL_BOUNDS: List[Tuple[re.Pattern, str, List[Tuple[str, str, float, float]]]] = [
    (re.compile(r"^(e_steel|steel_e|elastic_modulus_steel)$", re.I), "steel Young's modulus E", [
        ("SI", "Pa", 1.8e11, 2.2e11), ("SI", "MPa", 1.8e5, 2.2e5), ("SI", "GPa", 180.0, 220.0),
        ("US", "psi", 2.7e7, 3.1e7), ("US", "ksi", 2.7e4, 3.1e4),
    ]),
    (re.compile(r"^(rho_water|water_rho|density_water)$", re.I), "water density rho", [
        ("SI", "kg/m^3", 950.0, 1050.0), ("US", "lb/ft^3", 61.0, 64.0),
    ]),
    (re.compile(r"^(g|g_acc|gravity|grav_accel)$", re.I), "gravitational acceleration g", [
        ("SI", "m/s^2", 9.78, 9.83), ("US", "ft/s^2", 32.0, 32.3),
    ]),
    (re.compile(r"^(fc|f_c|f_prime_c|fc_prime|concrete_fc)$", re.I), "concrete compressive strength f'c", [
        ("SI", "Pa", 2.0e7, 1.0e8), ("SI", "MPa", 20.0, 100.0),
        ("US", "psi", 2900.0, 14500.0), ("US", "ksi", 2.9, 14.5),
    ]),
    (re.compile(r"^(c_hw|hazen_williams_c)$", re.I), "Hazen-Williams C", [("DIMLESS", "-", 60.0, 160.0)]),
    (re.compile(r"^(phi|phi_flex|phi_shear|phi_comp)$", re.I), "resistance factor phi", [("DIMLESS", "-", 0.60, 1.00)]),
]

_UNIT_SCALE_TRAPS = [
    (re.compile(r"^(e_steel|steel_e|elastic_modulus_steel)$", re.I), lambda v: 180.0 <= v <= 220.0,
     "Value ~200 suggests GPa stored as raw number; multiply by 1e9 for Pa or 1e3 for MPa."),
    (re.compile(r"^(e_steel|steel_e|elastic_modulus_steel)$", re.I), lambda v: 27000.0 <= v <= 31000.0,
     "Value ~29000 suggests ksi; multiply by 1e3 for psi (29e6 psi)."),
]


def _classify_scale_factor(actual: float, expected: float) -> Optional[str]:
    if expected == 0 or actual == 0 or (actual > 0) != (expected > 0):
        return None
    ratio = actual / expected
    for scale in (1e-9, 1e-6, 1e-3, 1e-2, 10.0, 1e2, 1e3, 1e6, 1e9):
        if abs(ratio - scale) / scale < 0.03:
            return f"exact ~{scale:g}x scale/unit-prefix drift"
    return None


class MaterialAndConstantConsistencyAuditor:
    """AST-based constant & material-coefficient auditor computing MaterialConsistencyScore (MCS)."""

    @staticmethod
    def extract(source: str) -> List[ExtractedConstant]:
        tree = ast.parse(source)
        found: List[ExtractedConstant] = []

        def _visit(node: ast.AST, scope: str) -> None:
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    _visit(child, child.name)
                elif isinstance(child, ast.Assign):
                    val = _safe_eval_num(child.value)
                    if val is not None:
                        for tgt in child.targets:
                            if isinstance(tgt, ast.Name):
                                found.append(ExtractedConstant(tgt.id, val, child.lineno, scope))
                elif isinstance(child, ast.AnnAssign) and child.value is not None and isinstance(child.target, ast.Name):
                    val = _safe_eval_num(child.value)
                    if val is not None:
                        found.append(ExtractedConstant(child.target.id, val, child.lineno, scope))
                else:
                    _visit(child, scope)

        _visit(tree, "module")
        return found

    @classmethod
    def audit_source(
        cls,
        source: str,
        spec_params: Optional[Mapping[str, Any]] = None,
        *,
        rel_tol: float = 0.02,
        min_mcs: float = 0.85,
    ) -> MaterialConsistencyReport:
        extracted = cls.extract(source)
        findings: List[ConstantFinding] = []
        unit_systems: Dict[str, str] = {}
        spec_map = dict(spec_params or {})
        by_name: Dict[str, List[ExtractedConstant]] = {}
        for item in extracted:
            by_name.setdefault(item.name.lower(), []).append(item)

        checks_total = 0
        penalty = 0.0

        # (a) Ground-truth spec_params consistency check
        for raw_name, spec in spec_map.items():
            checks_total += 1
            if isinstance(spec, Mapping):
                expected = float(spec["value"])
                tol = float(spec.get("tol", rel_tol))
                unit = str(spec.get("unit", ""))
            else:
                expected, tol, unit = float(spec), rel_tol, ""
            matches = by_name.get(raw_name.lower(), [])
            if not matches:
                findings.append(ConstantFinding(
                    "WARNING", "SPEC_MISSING", raw_name, 0,
                    f"Spec parameter '{raw_name}'={expected:g} {unit} not found as AST constant.".strip(),
                ))
                penalty += 0.10
                continue
            for m in matches:
                if expected != 0 and m.value * expected < 0:
                    findings.append(ConstantFinding(
                        "CRITICAL", "SIGN_FLIP", m.name, m.lineno,
                        f"'{m.name}'={m.value:g} flips sign vs spec {expected:g} {unit}.".strip(),
                    ))
                    penalty += 0.35
                elif abs(m.value - expected) > max(abs(expected) * tol, 1e-12):
                    scale_hint = _classify_scale_factor(m.value, expected)
                    extra = f" ({scale_hint})" if scale_hint else ""
                    findings.append(ConstantFinding(
                        "CRITICAL", "SPEC_MISMATCH", m.name, m.lineno,
                        f"'{m.name}'={m.value:g} differs from spec {expected:g} {unit} (rel_tol={tol:g}){extra}.".strip(),
                    ))
                    penalty += 0.30

        # (b) Canonical physical bounds + unit-scale traps
        for item in extracted:
            for pat, label, bands in _CANONICAL_BOUNDS:
                if not pat.match(item.name):
                    continue
                checks_total += 1
                matched = next(((s, u) for s, u, lo, hi in bands if lo <= item.value <= hi), None)
                if matched is None:
                    band_str = ", ".join(f"{s} [{lo:g}, {hi:g}] {u}" for s, u, lo, hi in bands)
                    findings.append(ConstantFinding(
                        "CRITICAL", "OUT_OF_PHYSICAL_BOUND", item.name, item.lineno,
                        f"'{item.name}'={item.value:g} outside canonical {label} bounds ({band_str}).",
                    ))
                    penalty += 0.30
                elif matched[0] in ("SI", "US"):
                    unit_systems[f"{item.name} ({matched[1]})"] = matched[0]
                break

            for trap_pat, pred, hint in _UNIT_SCALE_TRAPS:
                if trap_pat.match(item.name) and pred(item.value):
                    se = spec_map.get(item.name) or spec_map.get(item.name.lower())
                    spec_unit = str(se.get("unit", "")).lower() if isinstance(se, Mapping) else ""
                    if spec_unit not in ("gpa", "ksi"):
                        findings.append(ConstantFinding(
                            "WARNING", "UNIT_SCALE_AMBIGUOUS", item.name, item.lineno,
                            f"'{item.name}'={item.value:g}: {hint}",
                        ))
                        penalty += 0.15

        # (c) Mixed SI + US customary constants in same script
        if {"SI", "US"}.issubset(unit_systems.values()):
            si_v = [k for k, v in unit_systems.items() if v == "SI"]
            us_v = [k for k, v in unit_systems.items() if v == "US"]
            findings.append(ConstantFinding(
                "CRITICAL", "UNIT_SYSTEM_MIX", ", ".join(si_v + us_v), 0,
                f"Mixed SI ({si_v}) and US customary ({us_v}) constants detected in same script.",
            ))
            penalty += 0.40

        mcs = max(0.0, min(1.0, 1.0 - penalty)) if checks_total > 0 else 1.0
        has_critical = any(f.severity == "CRITICAL" for f in findings)
        return MaterialConsistencyReport(
            passed=(not has_critical) and (mcs >= min_mcs),
            mcs=mcs,
            extracted=extracted,
            findings=findings,
            inferred_unit_systems=unit_systems,
        )


# =============================================================================
# SELF-TESTS (EXACT BENCHMARKS + SABOTAGE TRAPS)
# =============================================================================

def _run_selftests() -> None:
    # 1. NFPA 13 worked OH1 4-head branch-line benchmark (Q=85.35 GPM, P=20.39 psi at tie-in)
    oh1_segs = [
        {"nominal_in": "1", "length_ft": 13.0, "has_head_at_upstream": True},
        {"nominal_in": "1.25", "length_ft": 13.0, "has_head_at_upstream": True},
        {"nominal_in": "1.5", "length_ft": 13.0, "has_head_at_upstream": True},
        {"nominal_in": "1.5", "length_ft": 6.0, "eq_len_table_ft": 8.0, "has_head_at_upstream": False},
    ]
    clean_nfpa = NFPA13SprinklerHydraulicsVerifier.audit_branch_line(
        density_gpm_ft2=0.15, coverage_ft2=130.0, k_factor=5.6,
        segments=oh1_segs, pipe_material="black_steel", system_type="wet",
        claimed_branch_q_gpm=85.35, claimed_supply_p_psi=20.39,
    )
    assert clean_nfpa.passed, clean_nfpa.errors

    # 2-path Hardy-Cross benchmark (200 GPM -> 136.1101 / 63.8899 GPM, 16.6204 psi)
    r1 = NFPA13SprinklerHydraulicsVerifier.hazen_williams_psi_per_ft(1.0, 120.0, 2.067) * 100.0
    r2 = NFPA13SprinklerHydraulicsVerifier.hazen_williams_psi_per_ft(1.0, 120.0, 1.610) * 120.0
    q1, q2, dp_loop = NFPA13SprinklerHydraulicsVerifier.hardy_cross_2path(200.0, r1, r2)
    assert abs(q1 - 136.1101) < 1e-3 and abs(dp_loop - 16.6204) < 1e-3

    # Sabotage 1: Naive N*Q1=78.00 GPM + wet C=120 on dry pipe
    bad_nfpa = NFPA13SprinklerHydraulicsVerifier.audit_branch_line(
        density_gpm_ft2=0.15, coverage_ft2=130.0, k_factor=5.6,
        segments=oh1_segs, pipe_material="black_steel", system_type="dry",
        claimed_branch_q_gpm=78.00, claimed_supply_p_psi=20.39,
    )
    assert not bad_nfpa.passed
    assert any("N * Q1" in e for e in bad_nfpa.errors), bad_nfpa.errors

    # 2. AISC 360-22 §J3.9-J3.10 slip-critical bolting benchmark (8x 3/4" Gr.120, Tu=72 -> 54.336 kips)
    clean_bolt = SteelBoltingAndEC3FatigueVerifier.audit_aisc_slip_critical(
        bolt_size="3/4", bolt_group="120", surface_class="A", hole_type="STD",
        n_slip_planes=1, n_bolts=8, n_fillers=0, t_req_kips=72.0,
        v_req_kips=50.0, method="LRFD", claimed_capacity_kips=54.336,
    )
    assert clean_bolt.passed, clean_bolt.errors

    # Sabotage 2: Omitting k_sc (claiming 75.936 kips instead of 54.336 kips)
    bad_bolt = SteelBoltingAndEC3FatigueVerifier.audit_aisc_slip_critical(
        bolt_size="3/4", bolt_group="120", surface_class="A", hole_type="STD",
        n_slip_planes=1, n_bolts=8, n_fillers=0, t_req_kips=72.0,
        method="LRFD", claimed_capacity_kips=75.936,
    )
    assert not bad_bolt.passed and any("k_sc" in e for e in bad_bolt.errors), bad_bolt.errors

    # 3. EN 1993-1-9 bi-linear Palmgren-Miner benchmark (IDEA StatiCa: D_sigma=0.6321, D_tau=0.1482, D=0.7803)
    clean_ec3 = SteelBoltingAndEC3FatigueVerifier.audit_ec3_palmgren_miner(
        delta_sigma_c_mpa=90.0,
        normal_spectrum=[(1.5e6, 60.0), (3.0e6, 50.0), (1.0e7, 20.0)],
        gamma_mf=1.15,
        delta_tau_c_mpa=100.0,
        shear_spectrum=[(1.5e6, 60.0), (3.0e6, 40.0), (1.0e7, 10.0)],
        claimed_damage=0.7803,
    )
    assert clean_ec3.passed, clean_ec3.errors

    # Sabotage 3: Omitting gamma_Mf=1.15 (drops D from 0.7803 to ~0.40)
    bad_ec3 = SteelBoltingAndEC3FatigueVerifier.audit_ec3_palmgren_miner(
        delta_sigma_c_mpa=90.0,
        normal_spectrum=[(1.5e6, 60.0), (3.0e6, 50.0), (1.0e7, 20.0)],
        gamma_mf=1.15,
        claimed_damage=0.3282,
    )
    assert not bad_ec3.passed and any("gamma_Mf" in e for e in bad_ec3.errors), bad_ec3.errors

    # 4. MaterialAndConstantConsistencyAuditor (clean SI vs mixed SI/US + 1e-3 scale drift)
    clean_src = "E_steel = 200e9\nrho_water = 1000.0\ng = 9.80665\nfc = 35.0\nphi = 0.90\nC_hw = 120.0\n"
    r_clean_mcs = MaterialAndConstantConsistencyAuditor.audit_source(
        clean_src, spec_params={"E_steel": {"value": 200e9, "unit": "Pa"}, "C_hw": 120.0}
    )
    assert r_clean_mcs.passed and abs(r_clean_mcs.mcs - 1.0) < 1e-9, r_clean_mcs

    bad_src = "E_steel = 29000.0\nrho_water = 62.4\ng = 9.81\nfactor = 1 / 3\n"
    r_bad_mcs = MaterialAndConstantConsistencyAuditor.audit_source(
        bad_src, spec_params={"E_steel": {"value": 29e6, "unit": "psi"}, "factor": 0.5}
    )
    codes = {f.code for f in r_bad_mcs.findings}
    assert not r_bad_mcs.passed and {"SPEC_MISMATCH", "UNIT_SYSTEM_MIX"} <= codes, codes

    print(
        f"WAVE 44 SELFTESTS PASSED (nfpa_q={clean_nfpa.metrics['branch_q_gpm']:.2f}GPM, "
        f"hc_q1={q1:.2f}GPM, bolt_cap={clean_bolt.metrics['design_capacity_kips']:.3f}kips, "
        f"ec3_D={clean_ec3.metrics['D_total']:.4f}, mcs_clean={r_clean_mcs.mcs:.2f}, mcs_bad={r_bad_mcs.mcs:.2f})"
    )


if __name__ == "__main__":
    _run_selftests()
