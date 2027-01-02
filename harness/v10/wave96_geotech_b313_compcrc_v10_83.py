"""APEX-HERMES v10.83 — Wave 96 Deterministic Guards:
1. Shallow Foundation Bearing Capacity (Vesic 1973 / Meyerhof 1963 / Hansen 1970) & Groundwater Table Correction
2. Shallow Foundation Eccentricity Effective Area (B'=B-2e, Kern Check, Q_u=q_u*A') & Load Inclination Factors
3. ASME B31.3 / B31.1 Allowable Displacement Stress Range S_A (2020 vs 2022 f-factor), Liberal Credit & Sustained S_L <= S_h
4. ASME B31.3 Eq.(17) Computed Displacement Stress Range S_E (SIFs i_i/i_o & 4*S_t^2 torsion factor)
5. CompCRC (arXiv:2611.11114v1) Finite-Sample Stage-Wise Conformal Risk Certification (m_k+1)/(n_k+1) <= alpha_k
6. CompCRC Additive Budget Decomposition, Infeasibility Floor alpha_k < 1/(n_k+1) & CEI Selection Guard

100% Python stdlib, zero external dependencies.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence


# ---------------------------------------------------------------------------
# 1 & 2. Shallow Foundation Bearing Capacity (Vesic / Meyerhof / Hansen)
# ---------------------------------------------------------------------------
def bearing_capacity_n_factors(phi_deg: float, method: str = "vesic") -> Dict[str, float]:
    """Exact Prandtl-Reissner N_q, N_c and method-specific N_gamma."""
    phi_rad = math.radians(phi_deg)
    if phi_deg <= 0.0:
        return {"N_q": 1.0, "N_c": math.pi + 2.0, "N_gamma": 0.0}
    tan_phi = math.tan(phi_rad)
    N_q = math.exp(math.pi * tan_phi) * (math.tan(math.radians(45.0 + 0.5 * phi_deg)) ** 2)
    N_c = (N_q - 1.0) / tan_phi
    m = method.strip().lower()
    if m == "vesic":
        N_gamma = 2.0 * (N_q + 1.0) * tan_phi
    elif m == "meyerhof":
        N_gamma = (N_q - 1.0) * math.tan(math.radians(1.4 * phi_deg))
    elif m == "hansen":
        N_gamma = 1.5 * (N_q - 1.0) * tan_phi
    else:
        raise ValueError(f"Unsupported bearing capacity method: {method}")
    return {"N_q": N_q, "N_c": N_c, "N_gamma": N_gamma}


def compute_shallow_foundation_bearing(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Full Vesic/Meyerhof/Hansen shallow foundation bearing capacity with WT, eccentricity, inclination."""
    B = float(spec["B"])
    L = float(spec.get("L", B))
    D_f = float(spec["D_f"])
    c_prime = float(spec.get("c_prime", 0.0))
    phi_deg = float(spec["phi_deg"])
    gamma = float(spec["gamma"])
    gamma_sat = float(spec.get("gamma_sat", gamma))
    gamma_w = float(spec.get("gamma_w", 9.81))
    method = str(spec.get("method", "vesic")).strip().lower()

    e_B = float(spec.get("e_B", 0.0))
    e_L = float(spec.get("e_L", 0.0))
    B_eff = B - 2.0 * abs(e_B)
    L_eff = L - 2.0 * abs(e_L)
    if B_eff <= 0.0 or L_eff <= 0.0:
        raise ValueError("Eccentricity exceeds foundation half-width (B' <= 0 or L' <= 0)")
    A_eff = B_eff * L_eff
    kern_ratio = 6.0 * abs(e_B) / B + 6.0 * abs(e_L) / L
    kern_ok = kern_ratio <= 1.0 + 1e-9

    # Groundwater table correction (3 cases)
    # Specify either d_w (depth below ground surface) or z_w (depth below footing base)
    gamma_prime = gamma_sat - gamma_w
    if "d_w" in spec and spec["d_w"] is not None:
        d_w = float(spec["d_w"])
        z_w = d_w - D_f
    elif "z_w" in spec and spec["z_w"] is not None:
        z_w = float(spec["z_w"])
        d_w = D_f + z_w
    else:
        z_w = 1e9
        d_w = 1e9

    if d_w <= D_f:
        wt_case = 1
        q_eff = gamma * max(0.0, d_w) + gamma_prime * (D_f - max(0.0, d_w))
        gamma_eff = gamma_prime
    elif 0.0 < z_w < B:
        wt_case = 2
        q_eff = gamma * D_f
        gamma_eff = gamma_prime + (z_w / B) * (gamma - gamma_prime)
    else:
        wt_case = 3
        q_eff = gamma * D_f
        gamma_eff = gamma

    nf = bearing_capacity_n_factors(phi_deg, method=method)
    N_c, N_q, N_gamma = nf["N_c"], nf["N_q"], nf["N_gamma"]
    phi_rad = math.radians(phi_deg)
    tan_phi = math.tan(phi_rad)
    sin_phi = math.sin(phi_rad)

    # Shape & depth factors (using B'/L' for shape, actual B for depth)
    ratio_BL = B_eff / L_eff
    df_B = D_f / B
    k_d = df_B if df_B <= 1.0 else math.atan(df_B)

    if method == "meyerhof":
        K_p = math.tan(math.radians(45.0 + 0.5 * phi_deg)) ** 2
        s_c = 1.0 + 0.2 * K_p * ratio_BL
        s_q = 1.0 + 0.1 * K_p * ratio_BL if phi_deg > 10.0 else 1.0
        s_gamma = s_q
        d_c = 1.0 + 0.2 * math.sqrt(K_p) * df_B
        d_q = 1.0 + 0.1 * math.sqrt(K_p) * df_B if phi_deg > 10.0 else 1.0
        d_gamma = d_q
    else:
        # Vesic (1973) / Hansen (1970)
        s_c = 1.0 + ratio_BL * (N_q / N_c)
        s_q = 1.0 + ratio_BL * tan_phi
        s_gamma = max(0.6, 1.0 - 0.4 * ratio_BL)
        d_q = 1.0 + 2.0 * tan_phi * ((1.0 - sin_phi) ** 2) * k_d
        d_c = 1.0 + 0.4 * k_d if phi_deg == 0.0 else d_q - (1.0 - d_q) / (N_c * tan_phi)
        d_gamma = 1.0

    # Load inclination factors (H/V ratio or theta_deg)
    if "H_over_V" in spec and spec["H_over_V"] is not None:
        hv = abs(float(spec["H_over_V"]))
        theta_deg = math.degrees(math.atan(hv))
    elif "theta_deg" in spec and spec["theta_deg"] is not None:
        theta_deg = abs(float(spec["theta_deg"]))
        hv = math.tan(math.radians(theta_deg))
    else:
        hv = 0.0
        theta_deg = 0.0

    if hv <= 1e-12:
        i_c, i_q, i_gamma = 1.0, 1.0, 1.0
    elif method == "meyerhof":
        i_c = (1.0 - theta_deg / 90.0) ** 2
        i_q = i_c
        i_gamma = max(0.0, (1.0 - theta_deg / phi_deg)) ** 2 if phi_deg > 0.0 else 1.0
    else:
        # Vesic (1973), H parallel to B (c_a = 0 for cohesionless / conservative)
        m_B = (2.0 + ratio_BL) / (1.0 + ratio_BL)
        base = max(0.0, 1.0 - hv)
        i_q = base ** m_B
        i_gamma = base ** (m_B + 1.0)
        i_c = i_q - (1.0 - i_q) / (N_c * tan_phi) if phi_deg > 0.0 else max(0.0, 1.0 - m_B * hv)

    term1 = c_prime * N_c * s_c * d_c * i_c
    term2 = q_eff * N_q * s_q * d_q * i_q
    term3 = 0.5 * gamma_eff * B_eff * N_gamma * s_gamma * d_gamma * i_gamma
    q_u = term1 + term2 + term3
    Q_u = q_u * A_eff

    return {
        "method": method,
        "wt_case": wt_case,
        "q_eff": q_eff,
        "gamma_eff": gamma_eff,
        "B_eff": B_eff,
        "L_eff": L_eff,
        "A_eff": A_eff,
        "kern_ratio": kern_ratio,
        "kern_ok": kern_ok,
        "N_c": N_c, "N_q": N_q, "N_gamma": N_gamma,
        "s_q": s_q, "s_gamma": s_gamma, "d_q": d_q, "d_gamma": d_gamma,
        "i_c": i_c, "i_q": i_q, "i_gamma": i_gamma,
        "term1": term1, "term2": term2, "term3": term3,
        "q_u": q_u, "Q_u": Q_u,
    }


def verify_geotech_bearing_wt(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 1: WAVE96_GEOTECH_BEARING_WT_FAIL."""
    res = compute_shallow_foundation_bearing(spec)
    tol = float(spec.get("rel_tol", 0.02))
    issues: List[str] = []

    if "claimed_q_u" in spec:
        cqu = float(spec["claimed_q_u"])
        if res["q_u"] > 0 and abs(cqu - res["q_u"]) / res["q_u"] > tol:
            # Check if groundwater submergence was omitted
            no_wt_spec = dict(spec)
            no_wt_spec.pop("d_w", None)
            no_wt_spec.pop("z_w", None)
            no_wt = compute_shallow_foundation_bearing(no_wt_spec)
            if abs(cqu - no_wt["q_u"]) / no_wt["q_u"] <= 0.02 and res["wt_case"] in (1, 2):
                issues.append(
                    f"Groundwater table submergence omitted (WT Case {res['wt_case']}): "
                    f"claimed q_u={cqu:.2f} vs true q_u={res['q_u']:.2f} "
                    f"(gamma_eff={res['gamma_eff']:.2f} vs dry gamma={spec['gamma']})"
                )
            else:
                issues.append(f"Bearing capacity q_u mismatch: claimed={cqu:.2f} vs true={res['q_u']:.2f}")

    if "claimed_gamma_eff" in spec:
        cge = float(spec["claimed_gamma_eff"])
        if abs(cge - res["gamma_eff"]) / max(1e-9, res["gamma_eff"]) > tol:
            issues.append(
                f"Effective unit weight mismatch: claimed gamma_eff={cge:.2f} vs true={res['gamma_eff']:.2f} (WT Case {res['wt_case']})"
            )

    if issues:
        return {
            "passed": False,
            "code": "WAVE96_GEOTECH_BEARING_WT_FAIL",
            "detail": "; ".join(issues),
            "computed": res,
        }
    return {"passed": True, "computed": res}


def verify_geotech_eccentricity_incl(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 2: WAVE96_GEOTECH_ECCENTRICITY_INCL_FAIL."""
    res = compute_shallow_foundation_bearing(spec)
    tol = float(spec.get("rel_tol", 0.02))
    issues: List[str] = []

    if "claimed_B_eff" in spec:
        cbe = float(spec["claimed_B_eff"])
        if abs(cbe - res["B_eff"]) / res["B_eff"] > tol:
            issues.append(f"Effective width mismatch: claimed B'={cbe:.3f} vs true B'=B-2*e_B={res['B_eff']:.3f}")

    if "claimed_Q_u" in spec:
        cQu = float(spec["claimed_Q_u"])
        if res["Q_u"] > 0 and abs(cQu - res["Q_u"]) / res["Q_u"] > tol:
            # Check no-eccentricity or gross-area A = B*L trap
            gross_Qu = res["q_u"] * float(spec["B"]) * float(spec.get("L", spec["B"]))
            if abs(cQu - gross_Qu) / gross_Qu <= 0.02:
                issues.append(
                    f"Ultimate load Q_u multiplied by gross area A instead of effective area A'={res['A_eff']:.2f}: "
                    f"claimed Q_u={cQu:.1f} vs true Q_u={res['Q_u']:.1f}"
                )
            else:
                issues.append(f"Ultimate vertical load Q_u mismatch: claimed={cQu:.1f} vs true={res['Q_u']:.1f}")

    if "claimed_q_u" in spec:
        cqu = float(spec["claimed_q_u"])
        if res["q_u"] > 0 and abs(cqu - res["q_u"]) / res["q_u"] > tol:
            no_incl_spec = dict(spec, H_over_V=0.0)
            no_incl_spec.pop("theta_deg", None)
            no_incl = compute_shallow_foundation_bearing(no_incl_spec)
            if abs(cqu - no_incl["q_u"]) / no_incl["q_u"] <= 0.02:
                issues.append(
                    f"Load inclination factors (i_q={res['i_q']:.4f}, i_gamma={res['i_gamma']:.4f}) omitted: "
                    f"claimed q_u={cqu:.2f} vs true q_u={res['q_u']:.2f}"
                )
            else:
                issues.append(f"Eccentric/inclined q_u mismatch: claimed={cqu:.2f} vs true={res['q_u']:.2f}")

    if spec.get("require_kern_ok", False) and not res["kern_ok"]:
        issues.append(f"Footing kern violation (uplift/tension): 6e_B/B + 6e_L/L = {res['kern_ratio']:.3f} > 1.0")

    if issues:
        return {
            "passed": False,
            "code": "WAVE96_GEOTECH_ECCENTRICITY_INCL_FAIL",
            "detail": "; ".join(issues),
            "computed": res,
        }
    return {"passed": True, "computed": res}


# ---------------------------------------------------------------------------
# 3 & 4. ASME B31.3 / B31.1 Piping Thermal Flexibility & Sustained Stress
# ---------------------------------------------------------------------------
def compute_b313_f_factor(N_cycles: float, edition: str = "2020", f_max: float = 1.0) -> float:
    """ASME B31.3 fatigue stress-range reduction factor f (2020: 6*N^-0.2 vs 2022+: 20*N^-0.333)."""
    if N_cycles <= 0.0:
        raise ValueError("N_cycles must be > 0")
    ed = str(edition).strip()
    if ed in ("2022", "2024", "2022+"):
        f_raw = 20.0 * (N_cycles ** (-0.333))
    else:
        f_raw = 6.0 * (N_cycles ** (-0.2))
    return max(0.15, min(f_max, f_raw))


def verify_asme_b313_allowable_sa(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 3: WAVE96_ASME_B313_ALLOWABLE_SA_FAIL."""
    S_c = float(spec["S_c"])
    S_h = float(spec["S_h"])
    S_L = float(spec["S_L"])
    N_cycles = float(spec.get("N_cycles", 7000.0))
    edition = str(spec.get("edition", "2020"))
    f_max = float(spec.get("f_max", 1.0))
    use_liberal = bool(spec.get("use_liberal", False))
    tol = float(spec.get("rel_tol", 0.02))

    f_val = compute_b313_f_factor(N_cycles, edition=edition, f_max=f_max)
    sustained_pass = S_L <= S_h + 1e-9
    S_A_basic = f_val * (1.25 * S_c + 0.25 * S_h)
    S_A_liberal = f_val * (1.25 * (S_c + S_h) - S_L) if sustained_pass else S_A_basic
    S_A_ref = S_A_liberal if (use_liberal and sustained_pass) else S_A_basic

    issues: List[str] = []
    if not sustained_pass:
        if spec.get("claimed_sustained_pass") is True:
            diag = " (checked S_L <= S_c instead of hot S_h!)" if S_L <= S_c else ""
            issues.append(f"Sustained stress S_L={S_L:.1f} > S_h={S_h:.1f} FAILS{diag}")
        if use_liberal:
            issues.append(f"Cannot apply liberal S_A credit when sustained stress S_L={S_L:.1f} > S_h={S_h:.1f}")

    if "claimed_S_A" in spec:
        csa = float(spec["claimed_S_A"])
        if abs(csa - S_A_ref) / S_A_ref > tol:
            # Diagnose f=1.0 omission
            sa_no_f = S_A_ref / f_val if f_val > 0 else S_A_ref
            if abs(csa - sa_no_f) / sa_no_f <= 0.02 and f_val < 0.98:
                issues.append(
                    f"Fatigue factor f={f_val:.4f} (N={N_cycles:.0f}, B31.3-{edition}) omitted: "
                    f"claimed S_A={csa:.1f} vs true S_A={S_A_ref:.1f}"
                )
            else:
                issues.append(f"Allowable S_A mismatch: claimed={csa:.1f} vs true={S_A_ref:.1f}")

    computed = {
        "f": f_val,
        "S_A_basic": S_A_basic,
        "S_A_liberal": S_A_liberal,
        "S_A_ref": S_A_ref,
        "sustained_pass": sustained_pass,
    }
    if issues:
        return {
            "passed": False,
            "code": "WAVE96_ASME_B313_ALLOWABLE_SA_FAIL",
            "detail": "; ".join(issues),
            "computed": computed,
        }
    return {"passed": True, "computed": computed}


def verify_asme_b313_displacement_se(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 4: WAVE96_ASME_B313_DISPLACEMENT_SE_FAIL."""
    Z = float(spec["Z"])
    M_i = float(spec["M_i"])
    M_o = float(spec["M_o"])
    M_t = float(spec.get("M_t", 0.0))
    i_i = float(spec.get("i_i", 1.0))
    i_o = float(spec.get("i_o", 1.0))
    i_a = float(spec.get("i_a", 1.0))
    F_a = float(spec.get("F_a", 0.0))
    A = float(spec.get("A", 1.0))
    tol = float(spec.get("rel_tol", 0.02))

    S_b = math.sqrt((i_i * M_i) ** 2 + (i_o * M_o) ** 2) / Z
    S_t = abs(M_t) / (2.0 * Z)
    S_a = abs(i_a * F_a) / A if F_a != 0.0 else 0.0
    S_E = math.sqrt((S_a + S_b) ** 2 + 4.0 * (S_t ** 2))

    issues: List[str] = []
    if "claimed_S_E" in spec:
        cse = float(spec["claimed_S_E"])
        if S_E > 0 and abs(cse - S_E) / S_E > tol:
            se_no4 = math.sqrt((S_a + S_b) ** 2 + (S_t ** 2))
            sb_nosif = math.sqrt(M_i ** 2 + M_o ** 2) / Z
            se_nosif = math.sqrt((S_a + sb_nosif) ** 2 + 4.0 * (S_t ** 2))
            if abs(cse - se_no4) / se_no4 <= 0.015:
                issues.append(f"Dropped factor 4 on S_t^2 in Eq.(17): claimed S_E={cse:.2f} vs true S_E={S_E:.2f}")
            elif abs(cse - se_nosif) / se_nosif <= 0.02:
                issues.append(f"Omitted SIFs (i_i={i_i}, i_o={i_o}) in S_b: claimed S_E={cse:.2f} vs true S_E={S_E:.2f}")
            else:
                issues.append(f"Displacement stress S_E mismatch: claimed={cse:.2f} vs true={S_E:.2f}")

    if "S_A" in spec and "claimed_pass" in spec:
        S_A = float(spec["S_A"])
        true_pass = S_E <= S_A + 1e-9
        if bool(spec["claimed_pass"]) != true_pass:
            issues.append(
                f"Expansion qualification verdict mismatch: claimed_pass={spec['claimed_pass']} "
                f"but S_E={S_E:.2f} vs S_A={S_A:.2f}"
            )

    computed = {"S_b": S_b, "S_t": S_t, "S_a": S_a, "S_E": S_E}
    if issues:
        return {
            "passed": False,
            "code": "WAVE96_ASME_B313_DISPLACEMENT_SE_FAIL",
            "detail": "; ".join(issues),
            "computed": computed,
        }
    return {"passed": True, "computed": computed}


# ---------------------------------------------------------------------------
# 5 & 6. CompCRC (arXiv:2611.11114v1) Multi-Stage Conformal Risk Control
# ---------------------------------------------------------------------------
def evaluate_compcrc_stages(
    stage_errors: Sequence[int],
    stage_sizes: Sequence[int],
    alpha_k: Sequence[float],
) -> Dict[str, Any]:
    """Exact CompCRC Eqs.(11-13): z_tilde_k = (m_k + 1) / (n_k + 1) <= alpha_k."""
    if not (len(stage_errors) == len(stage_sizes) == len(alpha_k)):
        raise ValueError("stage_errors, stage_sizes, and alpha_k must have equal length")
    z_hat: List[float] = []
    z_tilde: List[float] = []
    stage_pass: List[bool] = []
    failed_stages: List[int] = []

    for idx, (m_k, n_k, ak) in enumerate(zip(stage_errors, stage_sizes, alpha_k)):
        if n_k < 1:
            z_hat.append(1.0)
            z_tilde.append(1.0)
            stage_pass.append(False)
            failed_stages.append(idx)
            continue
        zh = m_k / float(n_k)
        zt = (m_k + 1.0) / float(n_k + 1.0)
        ok = zt <= ak + 1e-12
        z_hat.append(zh)
        z_tilde.append(zt)
        stage_pass.append(ok)
        if not ok:
            failed_stages.append(idx)

    return {
        "z_hat": z_hat,
        "z_tilde": z_tilde,
        "sum_z_tilde": sum(z_tilde),
        "stage_pass": stage_pass,
        "failed_stages": failed_stages,
        "deploy_gate_A": all(stage_pass),
    }


def verify_compcrc_stage_cert(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 5: WAVE96_COMPCRC_STAGE_CERT_FAIL."""
    stage_errors = [int(x) for x in spec["stage_errors"]]
    stage_sizes = [int(x) for x in spec["stage_sizes"]]
    alpha_k = [float(x) for x in spec["alpha_k"]]
    alpha_total = float(spec.get("alpha", sum(alpha_k)))

    res = evaluate_compcrc_stages(stage_errors, stage_sizes, alpha_k)
    issues: List[str] = []

    if "claimed_deploy_pass" in spec:
        cpass = bool(spec["claimed_deploy_pass"])
        if cpass != res["deploy_gate_A"]:
            if cpass and not res["deploy_gate_A"] and res["sum_z_tilde"] <= alpha_total + 1e-12:
                issues.append(
                    f"CompCRC local stage failure masked by global sum: sum(z_tilde)={res['sum_z_tilde']:.4f} <= alpha={alpha_total:.4f}, "
                    f"yet stage(s) {res['failed_stages']} violated z_tilde_k <= alpha_k (must set A=0)"
                )
            else:
                issues.append(
                    f"CompCRC deployment gate mismatch: claimed={cpass} vs true A={res['deploy_gate_A']} "
                    f"(z_tilde={[round(v, 4) for v in res['z_tilde']]}, alpha_k={alpha_k})"
                )

    if "claimed_z_tilde" in spec:
        czt = [float(x) for x in spec["claimed_z_tilde"]]
        for idx, (c_val, t_val, zh_val) in enumerate(zip(czt, res["z_tilde"], res["z_hat"])):
            if abs(c_val - t_val) > 1e-3:
                if abs(c_val - zh_val) <= 1e-3:
                    issues.append(
                        f"Stage {idx} omitted CompCRC finite-sample +1/(n_k+1) correction: "
                        f"claimed {c_val:.4f} (=z_hat) vs true z_tilde={t_val:.4f}"
                    )
                else:
                    issues.append(f"Stage {idx} z_tilde mismatch: claimed={c_val:.4f} vs true={t_val:.4f}")

    if issues:
        return {
            "passed": False,
            "code": "WAVE96_COMPCRC_STAGE_CERT_FAIL",
            "detail": "; ".join(issues),
            "computed": res,
        }
    return {"passed": True, "computed": res}


def verify_compcrc_budget_alloc(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 6: WAVE96_COMPCRC_BUDGET_ALLOC_FAIL."""
    alpha = float(spec["alpha"])
    alpha_k = [float(x) for x in spec["alpha_k"]]
    stage_sizes = [int(x) for x in spec["stage_sizes"]]
    issues: List[str] = []

    if any(ak < 0.0 for ak in alpha_k):
        issues.append(f"Negative stage risk budget in alpha_k={alpha_k}")
    if abs(sum(alpha_k) - alpha) > 1e-6:
        issues.append(f"Additive budget decomposition violated: sum(alpha_k)={sum(alpha_k):.6f} != alpha={alpha:.6f}")

    infeasible_stages: List[int] = []
    for idx, (ak, n_k) in enumerate(zip(alpha_k, stage_sizes)):
        if n_k < 1:
            issues.append(f"Stage {idx} has n_k={n_k} < 1 (certification set must be non-empty)")
            infeasible_stages.append(idx)
        elif ak < (1.0 / float(n_k + 1.0)) - 1e-12:
            infeasible_stages.append(idx)

    if infeasible_stages and spec.get("claimed_feasible") is True:
        issues.append(
            f"CompCRC infeasibility floor violated at stage(s) {infeasible_stages}: "
            f"alpha_k < 1/(n_k+1) makes A_k=0 even with m_k=0 errors"
        )

    # Optional CEI = AvgCost / Accuracy rule selection check
    if "candidates" in spec and "claimed_best_rule" in spec:
        best_rule = None
        best_cei = math.inf
        for cand in spec["candidates"]:
            acc = float(cand["accuracy"])
            cost = float(cand["avg_cost"])
            cei = cost / acc if acc > 0.0 else math.inf
            if cei < best_cei - 1e-12:
                best_cei = cei
                best_rule = cand["rule"]
        if str(spec["claimed_best_rule"]) != str(best_rule):
            issues.append(
                f"CEI selection mismatch: claimed '{spec['claimed_best_rule']}' vs optimal '{best_rule}' (CEI={best_cei:.4f})"
            )

    computed = {"sum_alpha_k": sum(alpha_k), "infeasible_stages": infeasible_stages}
    if issues:
        return {
            "passed": False,
            "code": "WAVE96_COMPCRC_BUDGET_ALLOC_FAIL",
            "detail": "; ".join(issues),
            "computed": computed,
        }
    return {"passed": True, "computed": computed}


# ---------------------------------------------------------------------------
# Unified Wave 96 Guard Runner & Repair Hint
# ---------------------------------------------------------------------------
def run_wave96_geotech_b313_compcrc_guard(
    geotech_wt_spec: Optional[Dict[str, Any]] = None,
    geotech_ecc_spec: Optional[Dict[str, Any]] = None,
    b313_sa_spec: Optional[Dict[str, Any]] = None,
    b313_se_spec: Optional[Dict[str, Any]] = None,
    compcrc_cert_spec: Optional[Dict[str, Any]] = None,
    compcrc_alloc_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking_errors: List[Dict[str, Any]] = []
    checks: Dict[str, Any] = {}

    dispatch = [
        ("geotech_wt", geotech_wt_spec, verify_geotech_bearing_wt),
        ("geotech_ecc", geotech_ecc_spec, verify_geotech_eccentricity_incl),
        ("b313_sa", b313_sa_spec, verify_asme_b313_allowable_sa),
        ("b313_se", b313_se_spec, verify_asme_b313_displacement_se),
        ("compcrc_cert", compcrc_cert_spec, verify_compcrc_stage_cert),
        ("compcrc_alloc", compcrc_alloc_spec, verify_compcrc_budget_alloc),
    ]
    for name, sp, fn in dispatch:
        if sp is not None:
            r = fn(sp)
            checks[name] = r
            if not r["passed"]:
                blocking_errors.append({"code": r["code"], "detail": r["detail"]})

    return {"passed": len(blocking_errors) == 0, "blocking_errors": blocking_errors, "checks": checks}


def build_w96_geotech_b313_compcrc_hint(findings: Any) -> str:
    text = str(findings)
    hints: List[str] = []
    if "WAVE96_GEOTECH_BEARING_WT_FAIL" in text:
        hints.append(
            "Geotech Bearing WT: apply 3-case groundwater table correction (gamma'=gamma_sat-gamma_w when d_w<=D_f; linear interpolation for 0<z_w<B)."
        )
    if "WAVE96_GEOTECH_ECCENTRICITY_INCL_FAIL" in text:
        hints.append(
            "Geotech Eccentricity/Inclination: use B'=B-2*e_B, L'=L-2*e_L, Q_u=q_u*A' (not gross A), kern 6e_B/B+6e_L/L<=1, and Vesic/Meyerhof inclination factors i_c,i_q,i_gamma."
        )
    if "WAVE96_ASME_B313_ALLOWABLE_SA_FAIL" in text:
        hints.append(
            "ASME B31.3 S_A: check sustained S_L<=S_h (not S_c), apply fatigue factor f (6*N^-0.2 B31.3-2020 or 20*N^-0.333 B31.3-2022+), and only take liberal credit when S_L<S_h."
        )
    if "WAVE96_ASME_B313_DISPLACEMENT_SE_FAIL" in text:
        hints.append(
            "ASME B31.3 Eq.(17) S_E: include SIFs i_i,i_o in S_b=sqrt((i_i*M_i)^2+(i_o*M_o)^2)/Z and keep factor 4 on S_t^2."
        )
    if "WAVE96_COMPCRC" in text:
        hints.append(
            "CompCRC (arXiv:2611.11114v1): certify every cascade stage independently with z_tilde_k=(m_k+1)/(n_k+1)<=alpha_k, sum(alpha_k)=alpha, and enforce fallback if any stage fails or alpha_k<1/(n_k+1)."
        )
    return " | ".join(hints)


# ---------------------------------------------------------------------------
# Self-Test Suite (6/6 Clean PASS + 6/6 Sabotage CAUGHT)
# ---------------------------------------------------------------------------
def run_wave96_selftest() -> Dict[str, Any]:
    # --- 1. Geotech Vesic Bearing Capacity w/ WT at base (q_u = 1041.90 kPa) ---
    base_geo = {
        "B": 2.5, "L": 2.5, "D_f": 1.5, "c_prime": 0.0, "phi_deg": 32.0,
        "gamma": 19.0, "gamma_sat": 20.5, "gamma_w": 9.81, "z_w": 0.0,
        "e_B": 0.25, "H_over_V": 0.15, "method": "vesic",
    }
    c1 = verify_geotech_bearing_wt({**base_geo, "claimed_q_u": 1041.90, "claimed_gamma_eff": 10.69})
    assert c1["passed"], f"Clean 1 failed: {c1}"
    s1 = verify_geotech_bearing_wt({**base_geo, "claimed_q_u": 1154.61})  # ignored WT
    assert not s1["passed"] and s1["code"] == "WAVE96_GEOTECH_BEARING_WT_FAIL"

    # --- 2. Geotech Eccentricity & Inclination (B'=2.0m, Q_u=5209.5 kN) ---
    c2 = verify_geotech_eccentricity_incl({
        **base_geo, "claimed_B_eff": 2.0, "claimed_Q_u": 5209.5, "claimed_q_u": 1041.90, "require_kern_ok": True,
    })
    assert c2["passed"], f"Clean 2 failed: {c2}"
    s2 = verify_geotech_eccentricity_incl({
        **base_geo, "claimed_Q_u": 7136.4, "claimed_q_u": 1374.54,  # ignored ecc + incl
    })
    assert not s2["passed"] and s2["code"] == "WAVE96_GEOTECH_ECCENTRICITY_INCL_FAIL"

    # --- 3. ASME B31.3 Allowable S_A & Sustained S_L <= S_h ---
    c3 = verify_asme_b313_allowable_sa({
        "S_c": 20000.0, "S_h": 17000.0, "S_L": 8500.0, "N_cycles": 100000.0,
        "edition": "2020", "use_liberal": False, "claimed_S_A": 17550.0, "claimed_sustained_pass": True,
    })
    assert c3["passed"], f"Clean 3 failed: {c3}"
    s3 = verify_asme_b313_allowable_sa({
        "S_c": 20000.0, "S_h": 17000.0, "S_L": 8500.0, "N_cycles": 100000.0,
        "edition": "2020", "use_liberal": False, "claimed_S_A": 29250.0,  # omitted f=0.60
    })
    assert not s3["passed"] and s3["code"] == "WAVE96_ASME_B313_ALLOWABLE_SA_FAIL"

    # --- 4. ASME B31.3 Eq.(17) Computed S_E (17,965.50 psi vs Basic S_A=17,550 FAIL) ---
    c4 = verify_asme_b313_displacement_se({
        "Z": 16.81, "M_i": 120000.0, "M_o": 80000.0, "M_t": 90000.0,
        "i_i": 2.1, "i_o": 1.75, "claimed_S_E": 17965.50, "S_A": 17550.0, "claimed_pass": False,
    })
    assert c4["passed"], f"Clean 4 failed: {c4}"
    s4 = verify_asme_b313_displacement_se({
        "Z": 16.81, "M_i": 120000.0, "M_o": 80000.0, "M_t": 90000.0,
        "i_i": 2.1, "i_o": 1.75, "claimed_S_E": 17356.86, "S_A": 17550.0, "claimed_pass": True,  # dropped factor 4!
    })
    assert not s4["passed"] and s4["code"] == "WAVE96_ASME_B313_DISPLACEMENT_SE_FAIL"

    # --- 5. CompCRC Stage-Wise Conformal Risk Certification ---
    c5 = verify_compcrc_stage_cert({
        "alpha": 0.25, "alpha_k": [0.12, 0.09, 0.04],
        "stage_errors": [25, 20, 10], "stage_sizes": [318, 318, 384],
        "claimed_deploy_pass": True,
    })
    assert c5["passed"], f"Clean 5 failed: {c5}"
    # Paper GSM8K alpha=0.25 example: sum(z_tilde)=0.1816 < 0.25 yet L3 fails (0.0312 > 0.0307)
    s5 = verify_compcrc_stage_cert({
        "alpha": 0.25, "alpha_k": [0.1293, 0.0900, 0.0307],
        "stage_errors": [25, 21, 11], "stage_sizes": [318, 318, 384],
        "claimed_deploy_pass": True,
    })
    assert not s5["passed"] and s5["code"] == "WAVE96_COMPCRC_STAGE_CERT_FAIL"

    # --- 6. CompCRC Budget Allocation, Infeasibility Floor & CEI Selection ---
    c6 = verify_compcrc_budget_alloc({
        "alpha": 0.45, "alpha_k": [0.20, 0.15, 0.10], "stage_sizes": [318, 318, 384],
        "claimed_feasible": True,
        "candidates": [
            {"rule": "Uniform", "avg_cost": 1.6573, "accuracy": 0.6633},
            {"rule": "Cost", "avg_cost": 1.1069, "accuracy": 0.6500},
        ],
        "claimed_best_rule": "Cost",
    })
    assert c6["passed"], f"Clean 6 failed: {c6}"
    s6 = verify_compcrc_budget_alloc({
        "alpha": 0.10, "alpha_k": [0.05, 0.048, 0.002], "stage_sizes": [318, 318, 384],
        "claimed_feasible": True,  # 0.002 < 1/385 = 0.002597!
    })
    assert not s6["passed"] and s6["code"] == "WAVE96_COMPCRC_BUDGET_ALLOC_FAIL"

    return {
        "passed": True,
        "wave": 96,
        "version": "v10.83",
        "guards_verified": 6,
        "clean_passed": 6,
        "sabotage_caught": 6,
        "vesic_qu_kpa": round(c1["computed"]["q_u"], 2),
        "b313_se_psi": round(c4["computed"]["S_E"], 2),
    }


if __name__ == "__main__":
    print(run_wave96_selftest())
