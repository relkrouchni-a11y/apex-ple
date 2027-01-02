"""
APEX-HERMES v10.144 (Wave 157) — Deterministic Pressure-Vessel, Photometric & Buckingham-Pi Guards
==================================================================================================
Pure Python 3 stdlib module implementing six zero-dependency deterministic
verification guards derived from verified non-Kaggle authoritative sources:

1. asme8_shell_head_thickness_guard
   - ASME BPVC Section VIII Div. 1: UG-27(c)(1) hoop & UG-27(c)(2) longitudinal
     shell thickness, Mandatory App. 1-2 Lamé thick-wall switch (P > 0.385*S*E
     or t > 0.5*R), UG-32(d) 2:1 ellipsoidal & UG-32(f) hemispherical heads,
     corroded radius R_corr = R_new + CA, and SA-20 plate undertolerance.

2. asme8_mawp_hydrotest_guard
   - ASME VIII-1 corroded MAWP (shell hoop/longitudinal & formed head) and
     UG-99(b) hydrostatic test pressure P_test = 1.3 * MAWP * (S_test/S_design),
     catching the obsolete pre-1999 1.5x hydrotest factor trap (+15.38%).

3. lighting_lumen_rcr_guard
   - IESNA Zonal Cavity RCR = 5*h_rc*(L+W)/(L*W), EN 12464-1 Room Index K = 5/RCR,
     Lumen Method N = ceil((E_target*A)/(Phi*CU*LLF)), and maintained E_actual,
     catching omitted CU*LLF (-42.4% lux), int(N) truncation, and RCR/K swaps.

4. ashrae90_1_2022_lpd_guard
   - ASHRAE/IES 90.1-2022 Tables 9.5.2.1-1 / 9.5.2.1-2 Space-by-Space LPD limits
     (Open/Enclosed Office, Classroom, Warehouse) with NIST SP 811 10.7639104167
     conversion and Section 9.5.2.4 +20% RCR Room Geometry Adjustment.

5. ai_buckingham_dimensional_guard
   - AI Buckingham (Cheng, Zhang & He, Nov 2026, arXiv:2611.33961 §4.1 & §4.3):
     exact Fraction Buckingham-Pi dimensional homogeneity residual D*w == 0
     and pairwise cosine collinearity check c_ij <= 0.7.

6. ai_buckingham_gating_guard
   - AI Buckingham (arXiv:2611.33961 §4.3-4.4): adaptive group-count stopping
     (Delta_eps_k >= 0.08), Type I/II similarity screening (L_out <= 0.15),
     bounded-denominator rationalization (Q_max=5, err<=0.05, MI drop<=0.10),
     and sparsification acceptance gate (eps_sparse - eps_orig <= 0.05).
"""

from __future__ import annotations

from fractions import Fraction
import math
from typing import Any, Dict, List, Optional, Sequence


NIST_LUX_PER_FC = 1.0 / (0.3048 ** 2)  # exact 10.763910416709722

ASHRAE_90_1_2022_LPD: Dict[str, Dict[str, float]] = {
    "office_open_gt300": {"lpd_w_ft2": 0.56, "rcr_threshold": 4.0},
    "office_150_300": {"lpd_w_ft2": 0.66, "rcr_threshold": 8.0},
    "office_le150": {"lpd_w_ft2": 0.73, "rcr_threshold": 8.0},
    "classroom": {"lpd_w_ft2": 0.72, "rcr_threshold": 4.0},
    "classroom_shop": {"lpd_w_ft2": 1.17, "rcr_threshold": 6.0},
    "warehouse_bulky": {"lpd_w_ft2": 0.33, "rcr_threshold": 4.0},
    "warehouse_picking": {"lpd_w_ft2": 0.69, "rcr_threshold": 6.0},
}


# ---------------------------------------------------------------------------
# 1. ASME VIII Div. 1 Shell & Head Required Thickness Guard
# ---------------------------------------------------------------------------

def asme8_shell_head_thickness_guard(
    p_design: float,
    s_allow: float,
    e_joint: float,
    r_new: float,
    ca: float = 0.0,
    head_type: str = "ellipsoidal_2_1",
    t_mill: float = 0.30,
    claimed_t_shell: Optional[float] = None,
    claimed_t_head: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    ASME VIII-1 UG-27(c)(1)/(2), Mandatory App. 1-2 Lamé thick-wall switch,
    and UG-32(d) 2:1 ellipsoidal / UG-32(f) hemispherical head thickness.
    Consistent units (e.g. MPa & mm, or psi & in).
    """
    if p_design <= 0.0 or s_allow <= 0.0 or not (0.0 < e_joint <= 1.0) or r_new <= 0.0 or ca < 0.0:
        raise ValueError("Invalid pressure, stress, joint efficiency, radius, or corrosion allowance")
    ht = head_type.lower()
    if ht not in ("ellipsoidal_2_1", "hemispherical"):
        raise ValueError("head_type must be 'ellipsoidal_2_1' or 'hemispherical'")

    se = s_allow * e_joint
    r_corr = r_new + ca
    d_corr = 2.0 * r_corr
    p_over_se = p_design / se

    # UG-27(c)(1) & (c)(2)
    if se - 0.6 * p_design <= 0.0:
        raise ValueError("Pressure exceeds UG-27 denominator limit (S*E <= 0.6*P)")
    t_hoop_ug27 = (p_design * r_corr) / (se - 0.6 * p_design)
    t_long_ug27 = (p_design * r_corr) / (2.0 * se + 0.4 * p_design)

    thin_wall_valid = (p_over_se <= 0.385) and (t_hoop_ug27 <= 0.5 * r_corr)
    if p_design < se:
        z_lame = (se + p_design) / (se - p_design)
        t_lame = r_corr * (math.sqrt(z_lame) - 1.0)
    else:
        z_lame = float("inf")
        t_lame = float("inf")

    t_shell_min = t_hoop_ug27 if thin_wall_valid else t_lame
    t_shell_total = t_shell_min + ca
    t_shell_with_mill = t_shell_total + t_mill

    # UG-32(d) 2:1 ellipsoidal vs UG-32(f) hemispherical
    if ht == "ellipsoidal_2_1":
        t_head_min = (p_design * d_corr) / (2.0 * se - 0.2 * p_design)
        head_clause = "UG-32(d)"
    else:
        t_head_min = (p_design * r_corr) / (2.0 * se - 0.2 * p_design)
        head_clause = "UG-32(f)"
    t_head_total = t_head_min + ca

    # Trap references
    t_shell_no_06p_trap = (p_design * r_corr) / se
    t_shell_no_e_trap = (p_design * r_corr) / (s_allow - 0.6 * p_design)
    t_shell_d_for_r_trap = (p_design * d_corr) / (se - 0.6 * p_design)
    t_head_r_for_d_trap = (p_design * r_corr) / (2.0 * se - 0.2 * p_design)

    warnings: List[str] = []
    if not thin_wall_valid:
        warnings.append("THIN_WALL_LIMIT_EXCEEDED_MANDATORY_APP_1_2_LAME_GOVERNS")

    passed = True
    rel_err_shell: Optional[float] = None
    if claimed_t_shell is not None:
        rel_err_shell = abs(claimed_t_shell - t_shell_min) / max(t_shell_min, 1e-15)
        if rel_err_shell > rel_tol:
            passed = False
            warnings.append(
                f"CLAIMED_T_SHELL_MISMATCH(claimed={claimed_t_shell:.4f},true={t_shell_min:.4f},rel_err={rel_err_shell:.4%})"
            )
            if abs(claimed_t_shell - t_shell_no_06p_trap) / t_shell_no_06p_trap <= 0.02:
                warnings.append("TRAP_OMITTED_0_6P_DENOMINATOR_TERM")
            if e_joint < 0.99 and abs(claimed_t_shell - t_shell_no_e_trap) / t_shell_no_e_trap <= 0.02:
                warnings.append("TRAP_FORGOT_JOINT_EFFICIENCY_E")
            if abs(claimed_t_shell - t_shell_d_for_r_trap) / t_shell_d_for_r_trap <= 0.02:
                warnings.append("TRAP_USED_DIAMETER_D_INSTEAD_OF_RADIUS_R_IN_UG27")

    if claimed_t_head is not None:
        rel_err_head = abs(claimed_t_head - t_head_min) / max(t_head_min, 1e-15)
        if rel_err_head > rel_tol:
            passed = False
            warnings.append(
                f"CLAIMED_T_HEAD_MISMATCH(claimed={claimed_t_head:.4f},true={t_head_min:.4f},rel_err={rel_err_head:.4%})"
            )
            if ht == "ellipsoidal_2_1" and abs(claimed_t_head - t_head_r_for_d_trap) / t_head_r_for_d_trap <= 0.02:
                warnings.append("TRAP_USED_RADIUS_R_INSTEAD_OF_DIAMETER_D_IN_UG32D")

    return {
        "guard": "asme8_shell_head_thickness_guard",
        "pass": passed,
        "head_clause": head_clause,
        "r_corr": round(r_corr, 4),
        "p_over_se": round(p_over_se, 6),
        "thin_wall_valid": thin_wall_valid,
        "t_hoop_ug27": round(t_hoop_ug27, 4),
        "t_long_ug27": round(t_long_ug27, 4),
        "t_lame_app1_2": round(t_lame, 4),
        "t_shell_min": round(t_shell_min, 4),
        "t_shell_total": round(t_shell_total, 4),
        "t_shell_with_mill": round(t_shell_with_mill, 4),
        "t_head_min": round(t_head_min, 4),
        "t_head_total": round(t_head_total, 4),
        "rel_err_shell": round(rel_err_shell, 6) if rel_err_shell is not None else None,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 2. ASME VIII Div. 1 Corroded MAWP & UG-99(b) Hydrostatic Test Pressure Guard
# ---------------------------------------------------------------------------

def asme8_mawp_hydrotest_guard(
    t_nom_shell: float,
    t_nom_head: float,
    r_new: float,
    ca: float,
    s_design: float,
    s_test: float,
    e_joint: float,
    head_type: str = "ellipsoidal_2_1",
    claimed_mawp: Optional[float] = None,
    claimed_p_test: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    ASME VIII-1 corroded MAWP (shell UG-27 + head UG-32) and UG-99(b) standard
    hydrostatic test pressure P_test = 1.3 * MAWP * (S_test / S_design).
    """
    t_avail_shell = t_nom_shell - ca
    t_avail_head = t_nom_head - ca
    if t_avail_shell <= 0.0 or t_avail_head <= 0.0 or s_design <= 0.0 or s_test <= 0.0:
        raise ValueError("Corroded available thicknesses and stresses must be > 0")
    ht = head_type.lower()
    if ht not in ("ellipsoidal_2_1", "hemispherical"):
        raise ValueError("head_type must be 'ellipsoidal_2_1' or 'hemispherical'")

    r_corr = r_new + ca
    d_corr = 2.0 * r_corr
    se = s_design * e_joint

    mawp_shell_hoop = (se * t_avail_shell) / (r_corr + 0.6 * t_avail_shell)
    mawp_shell_long = (2.0 * se * t_avail_shell) / (r_corr - 0.4 * t_avail_shell)
    if ht == "ellipsoidal_2_1":
        mawp_head = (2.0 * se * t_avail_head) / (d_corr + 0.2 * t_avail_head)
    else:
        mawp_head = (2.0 * se * t_avail_head) / (r_corr + 0.2 * t_avail_head)

    mawp_gov = min(mawp_shell_hoop, mawp_shell_long, mawp_head)
    lsr = s_test / s_design
    p_test = 1.3 * mawp_gov * lsr
    p_test_obsolete_15_trap = 1.5 * mawp_gov * lsr

    warnings: List[str] = []
    passed = True
    if claimed_mawp is not None and abs(claimed_mawp - mawp_gov) / mawp_gov > rel_tol:
        passed = False
        warnings.append(f"CLAIMED_MAWP_MISMATCH(claimed={claimed_mawp:.4f},true={mawp_gov:.4f})")

    if claimed_p_test is not None and abs(claimed_p_test - p_test) / p_test > rel_tol:
        passed = False
        warnings.append(f"CLAIMED_PTEST_MISMATCH(claimed={claimed_p_test:.4f},true={p_test:.4f})")
        if abs(claimed_p_test - p_test_obsolete_15_trap) / p_test_obsolete_15_trap <= 0.02:
            warnings.append("TRAP_USED_OBSOLETE_PRE_1999_1_5X_HYDROTEST_FACTOR")

    return {
        "guard": "asme8_mawp_hydrotest_guard",
        "pass": passed,
        "mawp_shell_hoop": round(mawp_shell_hoop, 4),
        "mawp_shell_long": round(mawp_shell_long, 4),
        "mawp_head": round(mawp_head, 4),
        "mawp_gov": round(mawp_gov, 4),
        "lsr": round(lsr, 4),
        "p_test_ug99": round(p_test, 4),
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 3. IESNA Zonal Cavity RCR / EN 12464-1 Room Index K & Lumen Method Guard
# ---------------------------------------------------------------------------

def lighting_lumen_rcr_guard(
    length_m: float,
    width_m: float,
    h_rc_m: float,
    e_target_lux: float,
    phi_lum_lm: float,
    cu: float,
    llf: float,
    claimed_n: Optional[int] = None,
    claimed_rcr: Optional[float] = None,
    rel_tol: float = 0.015,
) -> Dict[str, Any]:
    """
    SI indoor photometric design: RCR = 5*h_rc*(L+W)/(L*W), Room Index K = 5/RCR,
    Lumen Method N = ceil((E_target*A)/(Phi*CU*LLF)), and maintained E_actual.
    """
    if min(length_m, width_m, h_rc_m, e_target_lux, phi_lum_lm) <= 0.0:
        raise ValueError("Room geometry, E_target, and phi_lum must be > 0")
    if not (0.0 < cu <= 1.2) or not (0.0 < llf <= 1.0):
        raise ValueError("cu must be in (0, 1.2] and llf in (0, 1.0]")

    area_m2 = length_m * width_m
    rcr = (5.0 * h_rc_m * (length_m + width_m)) / area_m2
    room_index_k = area_m2 / (h_rc_m * (length_m + width_m))

    n_exact = (e_target_lux * area_m2) / (phi_lum_lm * cu * llf)
    n_ceil = math.ceil(n_exact)
    n_floor_trap = math.floor(n_exact)
    n_no_cullf_trap = math.ceil((e_target_lux * area_m2) / phi_lum_lm)

    e_actual_lux = (n_ceil * phi_lum_lm * cu * llf) / area_m2
    e_actual_fc = e_actual_lux / NIST_LUX_PER_FC

    warnings: List[str] = []
    passed = True

    if claimed_n is not None and claimed_n != n_ceil:
        passed = False
        e_claimed = (claimed_n * phi_lum_lm * cu * llf) / area_m2
        warnings.append(
            f"CLAIMED_N_MISMATCH(claimed={claimed_n},true={n_ceil},e_claimed={e_claimed:.2f}_lux)"
        )
        if claimed_n == n_floor_trap and n_floor_trap < n_ceil:
            warnings.append("TRAP_TRUNCATED_INT_N_BELOW_TARGET_ILLUMINANCE")
        if abs(claimed_n - n_no_cullf_trap) <= 1:
            warnings.append("TRAP_OMITTED_CU_TIMES_LLF_IN_DENOMINATOR")

    if claimed_rcr is not None and abs(claimed_rcr - rcr) / max(rcr, 1e-15) > rel_tol:
        passed = False
        warnings.append(f"CLAIMED_RCR_MISMATCH(claimed={claimed_rcr:.4f},true={rcr:.4f})")
        if abs(claimed_rcr - room_index_k) / max(room_index_k, 1e-15) <= 0.02:
            warnings.append("TRAP_CONFUSED_ROOM_INDEX_K_WITH_RCR")

    return {
        "guard": "lighting_lumen_rcr_guard",
        "pass": passed,
        "area_m2": round(area_m2, 4),
        "rcr": round(rcr, 6),
        "room_index_k": round(room_index_k, 6),
        "rcr_times_k": round(rcr * room_index_k, 6),
        "n_exact": round(n_exact, 6),
        "n_ceil": n_ceil,
        "e_actual_lux": round(e_actual_lux, 4),
        "e_actual_fc": round(e_actual_fc, 4),
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 4. ASHRAE/IES 90.1-2022 Lighting Power Density (LPD) Compliance Guard
# ---------------------------------------------------------------------------

def ashrae90_1_2022_lpd_guard(
    n_luminaires: int,
    w_per_luminaire: float,
    area_m2: float,
    space_type: str,
    rcr: Optional[float] = None,
    claimed_compliant: Optional[bool] = None,
) -> Dict[str, Any]:
    """
    ASHRAE/IES 90.1-2022 Space-by-Space LPD compliance check with NIST SP 811
    conversion and Section 9.5.2.4 +20% RCR Room Geometry Adjustment (RGA).
    """
    if n_luminaires <= 0 or w_per_luminaire <= 0.0 or area_m2 <= 0.0:
        raise ValueError("n_luminaires, w_per_luminaire, area_m2 must be > 0")
    st = space_type.lower()
    if st not in ASHRAE_90_1_2022_LPD:
        raise ValueError(f"Unknown space_type '{space_type}'. Supported: {list(ASHRAE_90_1_2022_LPD.keys())}")

    entry = ASHRAE_90_1_2022_LPD[st]
    base_limit_w_ft2 = entry["lpd_w_ft2"]
    rcr_thr = entry["rcr_threshold"]
    rga_applied = (rcr is not None) and (rcr > rcr_thr)
    eff_limit_w_ft2 = base_limit_w_ft2 * (1.20 if rga_applied else 1.0)
    eff_limit_w_m2 = eff_limit_w_ft2 * NIST_LUX_PER_FC

    total_w = n_luminaires * w_per_luminaire
    lpd_w_m2 = total_w / area_m2
    lpd_w_ft2 = lpd_w_m2 / NIST_LUX_PER_FC
    compliant = lpd_w_ft2 <= eff_limit_w_ft2 + 1e-9

    warnings: List[str] = []
    if not compliant:
        warnings.append(
            f"ASHRAE_90_1_2022_LPD_EXCEEDED(actual={lpd_w_ft2:.4f}_W/ft2,limit={eff_limit_w_ft2:.4f}_W/ft2)"
        )
    passed = True
    if claimed_compliant is not None and claimed_compliant != compliant:
        passed = False
        warnings.append(f"CLAIMED_COMPLIANCE_MISMATCH(claimed={claimed_compliant},true={compliant})")

    return {
        "guard": "ashrae90_1_2022_lpd_guard",
        "pass": passed,
        "space_type": st,
        "total_watts": round(total_w, 2),
        "lpd_w_m2": round(lpd_w_m2, 4),
        "lpd_w_ft2": round(lpd_w_ft2, 4),
        "limit_w_ft2": round(eff_limit_w_ft2, 4),
        "limit_w_m2": round(eff_limit_w_m2, 4),
        "rga_20pct_applied": rga_applied,
        "compliant": compliant,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 5. AI Buckingham Dimensional Homogeneity & Collinearity Guard (arXiv:2611.33961)
# ---------------------------------------------------------------------------

def ai_buckingham_dimensional_guard(
    dim_matrix: Sequence[Sequence[float]],
    exponent_vectors: Sequence[Sequence[float]],
    gamma_vectors: Optional[Sequence[Sequence[float]]] = None,
    c_max: float = 0.7,
) -> Dict[str, Any]:
    """
    AI Buckingham (Cheng, Zhang & He, Nov 2026, arXiv:2611.33961 §4.1 & §4.3):
      - Exact Fraction dimensional residual r = D * w == 0 for every group w.
      - Pairwise cosine collinearity c_ij = |g_i . g_j| / (||g_i|| ||g_j||) <= c_max.
    """
    if not dim_matrix or not exponent_vectors:
        raise ValueError("dim_matrix and exponent_vectors must be non-empty")

    n_dims = len(dim_matrix)
    n_vars = len(dim_matrix[0])
    d_frac = [[Fraction(str(val)) for val in row] for row in dim_matrix]

    residuals: List[List[float]] = []
    homogeneous_all = True
    warnings: List[str] = []

    for idx, w in enumerate(exponent_vectors):
        if len(w) != n_vars:
            raise ValueError(f"exponent vector {idx} length {len(w)} != {n_vars}")
        w_frac = [Fraction(str(val)) for val in w]
        r_vec = [sum(d_frac[r][c] * w_frac[c] for c in range(n_vars)) for r in range(n_dims)]
        residuals.append([float(val) for val in r_vec])
        if any(val != 0 for val in r_vec):
            homogeneous_all = False
            warnings.append(f"DIMENSIONAL_INHOMOGENEITY_GROUP_{idx}(residual={[float(v) for v in r_vec]})")

    max_collinearity = 0.0
    collinear_ok = True
    if gamma_vectors is not None and len(gamma_vectors) >= 2:
        k = len(gamma_vectors)
        for i in range(k):
            for j in range(i + 1, k):
                gi, gj = gamma_vectors[i], gamma_vectors[j]
                norm_i = math.sqrt(sum(x * x for x in gi))
                norm_j = math.sqrt(sum(x * x for x in gj))
                if norm_i <= 0.0 or norm_j <= 0.0:
                    raise ValueError("Zero-norm gamma vector")
                c_ij = abs(sum(a * b for a, b in zip(gi, gj))) / (norm_i * norm_j)
                max_collinearity = max(max_collinearity, c_ij)
                if c_ij > c_max:
                    collinear_ok = False
                    warnings.append(f"COLLINEARITY_EXCEEDED_PAIR_{i}_{j}(c_ij={c_ij:.6f}>c_max={c_max})")

    return {
        "guard": "ai_buckingham_dimensional_guard",
        "pass": homogeneous_all and collinear_ok,
        "homogeneous_all": homogeneous_all,
        "collinear_ok": collinear_ok,
        "residuals": residuals,
        "max_collinearity": round(max_collinearity, 6),
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 6. AI Buckingham Adaptive Stopping, Similarity & Simplification Gate
#    (Cheng, Zhang & He, Nov 2026, arXiv:2611.33961 §4.3-4.4)
# ---------------------------------------------------------------------------

def ai_buckingham_gating_guard(
    mi_sequence: Optional[Sequence[float]] = None,
    mi_type1: Optional[float] = None,
    mi_type2: Optional[float] = None,
    gamma_to_rationalize: Optional[float] = None,
    mi_original: Optional[float] = None,
    mi_rationalized: Optional[float] = None,
    eps_original: Optional[float] = None,
    eps_sparse: Optional[float] = None,
    delta_eps_min: float = 0.08,
    tau_mi: float = 0.15,
    q_max: int = 5,
    delta_3: float = 0.05,
    delta_4: float = 0.10,
    delta_2: float = 0.05,
) -> Dict[str, Any]:
    """
    AI Buckingham §4.3-4.4 deterministic gates:
      - Adaptive group-count stopping (Delta_eps_k >= 0.08)
      - Similarity-type screening (L_out <= 0.15 -> Type I else Type II)
      - Bounded-denominator continued-fraction rationalization & MI-drop check
      - Sparsification acceptance check (eps_sparse - eps_orig <= 0.05)
    """
    out: Dict[str, Any] = {"guard": "ai_buckingham_gating_guard", "warnings": []}
    passed = True

    if mi_sequence is not None and len(mi_sequence) >= 2:
        eps_seq = [math.exp(-max(val, 0.0)) for val in mi_sequence]
        k_star = 0
        deltas: List[float] = []
        for k in range(1, len(eps_seq)):
            d_eps = eps_seq[k - 1] - eps_seq[k]
            deltas.append(round(d_eps, 6))
            if d_eps >= delta_eps_min:
                k_star = k
            else:
                break
        out["eps_sequence"] = [round(e, 6) for e in eps_seq]
        out["delta_eps"] = deltas
        out["k_star"] = k_star

    if mi_type1 is not None and mi_type2 is not None:
        l_out = max(mi_type2 - mi_type1, 0.0) / max(abs(mi_type2), 1e-12)
        out["l_out"] = round(l_out, 6)
        out["similarity_type"] = "TYPE_I" if l_out <= tau_mi else "TYPE_II"

    if gamma_to_rationalize is not None:
        frac = Fraction(gamma_to_rationalize).limit_denominator(q_max)
        rat_err = abs(gamma_to_rationalize - float(frac))
        rat_approx_ok = rat_err <= delta_3
        out["rational_approx"] = f"{frac.numerator}/{frac.denominator}" if frac.denominator != 1 else str(frac.numerator)
        out["rational_err"] = round(rat_err, 6)
        out["rational_approx_ok"] = rat_approx_ok
        if not rat_approx_ok:
            passed = False
            out["warnings"].append(f"RATIONALIZATION_ERR_EXCEEDED({rat_err:.4f}>{delta_3})")

    if mi_original is not None and mi_rationalized is not None:
        mi_drop = max(mi_original - mi_rationalized, 0.0) / max(abs(mi_original), 1e-12)
        rat_mi_ok = mi_drop <= delta_4
        out["rational_mi_drop"] = round(mi_drop, 6)
        out["rational_mi_ok"] = rat_mi_ok
        if not rat_mi_ok:
            passed = False
            out["warnings"].append(f"RATIONALIZATION_MI_DROP_REJECTED({mi_drop:.4f}>{delta_4})")

    if eps_original is not None and eps_sparse is not None:
        sparse_inc = eps_sparse - eps_original
        sparse_ok = sparse_inc <= delta_2
        out["sparsification_eps_inc"] = round(sparse_inc, 6)
        out["sparsification_ok"] = sparse_ok
        if not sparse_ok:
            passed = False
            out["warnings"].append(f"SPARSIFICATION_REJECTED({sparse_inc:.4f}>{delta_2})")

    out["pass"] = passed
    return out


# ---------------------------------------------------------------------------
# Unified Wave 157 Dispatcher
# ---------------------------------------------------------------------------

def run_wave157_guards(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch one or more Wave 157 guards by key."""
    results: Dict[str, Any] = {}
    if "asme8_thickness" in payload:
        results["asme8_thickness"] = asme8_shell_head_thickness_guard(**payload["asme8_thickness"])
    if "asme8_hydrotest" in payload:
        results["asme8_hydrotest"] = asme8_mawp_hydrotest_guard(**payload["asme8_hydrotest"])
    if "lighting_lumen" in payload:
        results["lighting_lumen"] = lighting_lumen_rcr_guard(**payload["lighting_lumen"])
    if "ashrae90_1_lpd" in payload:
        results["ashrae90_1_lpd"] = ashrae90_1_2022_lpd_guard(**payload["ashrae90_1_lpd"])
    if "buckingham_dim" in payload:
        results["buckingham_dim"] = ai_buckingham_dimensional_guard(**payload["buckingham_dim"])
    if "buckingham_gate" in payload:
        results["buckingham_gate"] = ai_buckingham_gating_guard(**payload["buckingham_gate"])
    all_pass = all(v.get("pass", False) for v in results.values()) if results else True
    return {"wave": "157", "version": "v10.144", "all_pass": all_pass, "results": results}


# ---------------------------------------------------------------------------
# Self-Test Suite (12 Deterministic Unit Tests)
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    passed = 0
    total = 12

    # T1: ASME VIII-1 BM1 SA-516 Gr.70 shell + 2:1 ellipsoidal head exact benchmark
    r1 = asme8_shell_head_thickness_guard(
        p_design=1.50, s_allow=138.0, e_joint=0.85, r_new=747.0, ca=3.0,
        head_type="ellipsoidal_2_1", claimed_t_shell=9.6649, claimed_t_head=9.6031,
    )
    assert r1["pass"] and r1["thin_wall_valid"] and abs(r1["t_shell_total"] - 12.6649) < 1e-3
    assert abs(r1["t_shell_with_mill"] - 12.9649) < 1e-3
    passed += 1

    # T2: ASME VIII-1 traps — forgot E (-15.10%), used R for D in UG-32(d) (-50%), & Lamé thick-wall switch
    r2_trap = asme8_shell_head_thickness_guard(
        p_design=1.50, s_allow=138.0, e_joint=0.85, r_new=747.0, ca=3.0,
        head_type="ellipsoidal_2_1", claimed_t_shell=8.2057, claimed_t_head=4.8015,
    )
    r2_hp = asme8_shell_head_thickness_guard(
        p_design=55.0, s_allow=138.0, e_joint=1.00, r_new=300.0, ca=0.0,
        head_type="hemispherical", claimed_t_shell=157.4682, claimed_t_head=62.2642,
    )
    assert (not r2_trap["pass"]) and ("TRAP_FORGOT_JOINT_EFFICIENCY_E" in r2_trap["warnings"])
    assert "TRAP_USED_RADIUS_R_INSTEAD_OF_DIAMETER_D_IN_UG32D" in r2_trap["warnings"]
    assert r2_hp["pass"] and (not r2_hp["thin_wall_valid"]) and abs(r2_hp["t_lame_app1_2"] - 157.4682) < 1e-3
    passed += 1

    # T3: ASME VIII-1 BM1 corroded MAWP & UG-99(b) hydrotest (15.88 mm plate) + obsolete 1.5x trap
    r3_ok = asme8_mawp_hydrotest_guard(
        t_nom_shell=15.88, t_nom_head=15.88, r_new=747.0, ca=3.0,
        s_design=138.0, s_test=138.0, e_joint=0.85, claimed_mawp=1.9939, claimed_p_test=2.5921,
    )
    r3_trap = asme8_mawp_hydrotest_guard(
        t_nom_shell=15.88, t_nom_head=15.88, r_new=747.0, ca=3.0,
        s_design=138.0, s_test=138.0, e_joint=0.85, claimed_p_test=2.9908,
    )
    assert r3_ok["pass"] and abs(r3_ok["p_test_ug99"] - 2.5921) < 1e-3
    assert (not r3_trap["pass"]) and ("TRAP_USED_OBSOLETE_PRE_1999_1_5X_HYDROTEST_FACTOR" in r3_trap["warnings"])
    passed += 1

    # T4: High-pressure omitted -0.6*P trap (-21.74% at 50 MPa)
    r4 = asme8_shell_head_thickness_guard(
        p_design=50.0, s_allow=138.0, e_joint=1.00, r_new=300.0, ca=0.0,
        head_type="hemispherical", claimed_t_shell=108.6957,
    )
    assert (not r4["pass"]) and ("TRAP_OMITTED_0_6P_DENOMINATOR_TERM" in r4["warnings"])
    passed += 1

    # T5: Lighting BM1 open-plan office exact benchmark (RCR=1.40, K=3.5714, N=44, E=506.88 lux)
    r5 = lighting_lumen_rcr_guard(
        length_m=20.0, width_m=12.0, h_rc_m=2.1, e_target_lux=500.0,
        phi_lum_lm=4800.0, cu=0.72, llf=0.80, claimed_n=44, claimed_rcr=1.40,
    )
    assert r5["pass"] and abs(r5["rcr_times_k"] - 5.0) < 1e-5 and abs(r5["e_actual_lux"] - 506.88) < 1e-2
    passed += 1

    # T6: Lighting traps — int(N) truncation (43), omitted CU*LLF (25), & RCR/K swap (3.5714)
    r6_int = lighting_lumen_rcr_guard(
        length_m=20.0, width_m=12.0, h_rc_m=2.1, e_target_lux=500.0,
        phi_lum_lm=4800.0, cu=0.72, llf=0.80, claimed_n=43, claimed_rcr=3.5714,
    )
    r6_cu = lighting_lumen_rcr_guard(
        length_m=20.0, width_m=12.0, h_rc_m=2.1, e_target_lux=500.0,
        phi_lum_lm=4800.0, cu=0.72, llf=0.80, claimed_n=25,
    )
    assert (not r6_int["pass"]) and ("TRAP_TRUNCATED_INT_N_BELOW_TARGET_ILLUMINANCE" in r6_int["warnings"])
    assert "TRAP_CONFUSED_ROOM_INDEX_K_WITH_RCR" in r6_int["warnings"]
    assert (not r6_cu["pass"]) and ("TRAP_OMITTED_CU_TIMES_LLF_IN_DENOMINATOR" in r6_cu["warnings"])
    passed += 1

    # T7: ASHRAE 90.1-2022 LPD compliance — BM1 Office FAIL (0.6132 > 0.56) & BM2 Warehouse PASS (0.2508 <= 0.33)
    r7_off = ashrae90_1_2022_lpd_guard(
        n_luminaires=44, w_per_luminaire=36.0, area_m2=240.0,
        space_type="office_open_gt300", rcr=1.40, claimed_compliant=False,
    )
    r7_wh = ashrae90_1_2022_lpd_guard(
        n_luminaires=18, w_per_luminaire=150.0, area_m2=1000.0,
        space_type="warehouse_bulky", rcr=2.7625, claimed_compliant=True,
    )
    assert r7_off["pass"] and (not r7_off["compliant"]) and abs(r7_off["lpd_w_ft2"] - 0.6132) < 1e-3
    assert r7_wh["pass"] and r7_wh["compliant"] and abs(r7_wh["lpd_w_ft2"] - 0.2508) < 1e-3
    passed += 1

    # T8: ASHRAE 90.1-2022 +20% RGA when RCR > threshold (4.5 > 4 -> 0.56 * 1.2 = 0.672 W/ft2 -> PASS)
    r8 = ashrae90_1_2022_lpd_guard(
        n_luminaires=44, w_per_luminaire=36.0, area_m2=240.0,
        space_type="office_open_gt300", rcr=4.50, claimed_compliant=True,
    )
    assert r8["pass"] and r8["rga_20pct_applied"] and r8["compliant"]
    passed += 1

    # T9: AI Buckingham PASS — Rayleigh-Bénard Ra & Pr exact D*w=0 & orthogonal gammas (c_12=0.0)
    d_rb = [
        [0, 1, 0, 0, 0, 0, 0],
        [1, 1, 0, 1, 0, 2, 2],
        [0, -3, 0, -2, 0, -1, -1],
        [0, -1, 1, 0, -1, 0, 0],
    ]
    w_ra = [3, 0, 1, 1, 1, -1, -1]
    w_pr = [0, 0, 0, 0, 0, 1, -1]
    r9 = ai_buckingham_dimensional_guard(
        dim_matrix=d_rb, exponent_vectors=[w_ra, w_pr],
        gamma_vectors=[[1.0, -1.0, -1.0], [0.0, 1.0, -1.0]],
    )
    assert r9["pass"] and r9["homogeneous_all"] and r9["collinear_ok"] and r9["max_collinearity"] == 0.0
    passed += 1

    # T10: AI Buckingham Trap A (h^2 instead of h^3 -> residual L^-1) & Trap B (collinear gammas c_12=0.9959)
    w_ra_bad = [2, 0, 1, 1, 1, -1, -1]
    r10_a = ai_buckingham_dimensional_guard(dim_matrix=d_rb, exponent_vectors=[w_ra_bad])
    r10_b = ai_buckingham_dimensional_guard(
        dim_matrix=d_rb, exponent_vectors=[w_ra, w_pr],
        gamma_vectors=[[1.0, -1.0, -1.0], [0.9, -0.8, -1.0]],
    )
    assert (not r10_a["pass"]) and (not r10_a["homogeneous_all"]) and r10_a["residuals"][0] == [0.0, -1.0, 0.0, 0.0]
    assert (not r10_b["pass"]) and r10_b["homogeneous_all"] and (not r10_b["collinear_ok"])
    assert abs(r10_b["max_collinearity"] - 0.995910) < 1e-4
    passed += 1

    # T11: AI Buckingham adaptive stopping, Type I/II screening, rationalization & sparsification gates
    r11_ok = ai_buckingham_gating_guard(
        mi_sequence=[0.0, 2.20, 2.35], mi_type1=1.60, mi_type2=2.10, gamma_to_rationalize=0.98,
    )
    r11_fail = ai_buckingham_gating_guard(
        mi_original=2.20, mi_rationalized=1.90, eps_original=0.11, eps_sparse=0.18,
    )
    assert r11_ok["pass"] and r11_ok["k_star"] == 1 and r11_ok["similarity_type"] == "TYPE_II"
    assert r11_ok["rational_approx"] == "1"
    assert (not r11_fail["pass"]) and (not r11_fail["rational_mi_ok"]) and (not r11_fail["sparsification_ok"])
    passed += 1

    # T12: Unified dispatcher smoke test across all 6 guards
    r12 = run_wave157_guards({
        "asme8_thickness": {"p_design": 1.50, "s_allow": 138.0, "e_joint": 0.85, "r_new": 747.0, "ca": 3.0},
        "asme8_hydrotest": {
            "t_nom_shell": 15.88, "t_nom_head": 15.88, "r_new": 747.0, "ca": 3.0,
            "s_design": 138.0, "s_test": 138.0, "e_joint": 0.85,
        },
        "lighting_lumen": {
            "length_m": 20.0, "width_m": 12.0, "h_rc_m": 2.1,
            "e_target_lux": 500.0, "phi_lum_lm": 4800.0, "cu": 0.72, "llf": 0.80,
        },
        "ashrae90_1_lpd": {"n_luminaires": 18, "w_per_luminaire": 150.0, "area_m2": 1000.0, "space_type": "warehouse_bulky"},
        "buckingham_dim": {"dim_matrix": d_rb, "exponent_vectors": [w_ra, w_pr]},
        "buckingham_gate": {"mi_sequence": [0.0, 2.20, 2.35], "gamma_to_rationalize": 0.98},
    })
    assert r12["all_pass"] and len(r12["results"]) == 6
    passed += 1

    print(f"wave157_asme8_lighting_buckingham_v10_144 selftests: {passed}/{total} PASS")


if __name__ == "__main__":
    _run_selftests()
