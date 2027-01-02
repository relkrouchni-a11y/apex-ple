"""APEX-HERMES v10.88 — Wave 101 Deterministic Guards:
1. ANSI/AISC 360-22 §J3.8 (formerly §J3.7) Combined Bolt Tension & Shear F'_nt (<= F_nt cap & phi=0.75 denominator)
2. AISC Manual Part 7 Eccentrically Loaded Bolt Group (Elastic Vector vs Crawford-Kulak Instantaneous Center IC)
3. ASHRAE Applications Ch. 49 Room Sound Pressure L_p (+10.5 dB IP constant) & Duct Silencer Regenerated Self-Noise Floor
4. ASHRAE Ch. 49 Octave-Band Noise Criterion (NC max governing band) & Logarithmic Decibel Addition
5. RoBoN (NeurIPS 2025 WS, arXiv:2512.05542 Eq. 4-6) Stable Softmax Agreement-Weighted Score & CDF [0,1] Normalization Guard
6. RoBoN (arXiv:2512.05542 Eq. 7) Online Multi-LLM Marginal Routing Protecting Consensus Against Reward Hacking

100% Python stdlib, zero external dependencies.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1 & 2. ANSI/AISC 360-22 §J3.8 Bolt Tension+Shear & Part 7 Eccentric IC
# ---------------------------------------------------------------------------
def compute_aisc_j38_bolt_fnt(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact ANSI/AISC 360-22 §J3.8 Eq. (J3-3a) LRFD / (J3-3b) ASD."""
    F_nt = float(spec["F_nt_ksi"])
    F_nv = float(spec["F_nv_ksi"])
    f_rv = float(spec["f_rv_ksi"])
    method = str(spec.get("design_method", "LRFD")).strip().upper()
    A_b = float(spec.get("A_b_in2", 0.60132))  # default 7/8-in bolt

    if method == "ASD":
        omega = float(spec.get("omega", 2.0))
        f_nt_uncapped = 1.3 * F_nt - (omega * F_nt / F_nv) * f_rv
        f_nt_prime = max(0.0, min(F_nt, f_nt_uncapped))
        avail_tension_kips = f_nt_prime * A_b / omega
        avail_shear_ksi = F_nv / omega
    else:
        phi = float(spec.get("phi", 0.75))
        f_nt_uncapped = 1.3 * F_nt - (F_nt / (phi * F_nv)) * f_rv
        f_nt_prime = max(0.0, min(F_nt, f_nt_uncapped))
        avail_tension_kips = phi * f_nt_prime * A_b
        avail_shear_ksi = phi * F_nv

    interaction_exempt = f_rv <= 0.30 * avail_shear_ksi + 1e-9
    return {
        "design_method": method,
        "F_nt_uncapped_ksi": f_nt_uncapped,
        "F_nt_prime_ksi": f_nt_prime,
        "avail_tension_kips": avail_tension_kips,
        "interaction_exempt": interaction_exempt,
    }


def verify_aisc_j38_bolt_fnt(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 1: WAVE101_AISC_J38_BOLT_FNT_FAIL."""
    res = compute_aisc_j38_bolt_fnt(spec)
    tol = float(spec.get("rel_tol", 0.015))
    issues: List[str] = []

    if "claimed_F_nt_prime_ksi" in spec:
        c_f = float(spec["claimed_F_nt_prime_ksi"])
        e_f = res["F_nt_prime_ksi"]
        if abs(c_f - e_f) / max(e_f, 1e-9) > tol:
            issues.append(
                f"claimed_F_nt_prime={c_f:.3f} != exact={e_f:.3f} ksi "
                f"(uncapped={res['F_nt_uncapped_ksi']:.3f})"
            )

    if "claimed_avail_tension_kips" in spec:
        c_t = float(spec["claimed_avail_tension_kips"])
        e_t = res["avail_tension_kips"]
        if abs(c_t - e_t) / max(e_t, 1e-9) > tol:
            issues.append(f"claimed_avail_tension={c_t:.3f} != exact={e_t:.3f} kips")

    if "T_u_kips" in spec and "claimed_passes" in spec:
        passes = float(spec["T_u_kips"]) <= res["avail_tension_kips"] + 1e-9
        if bool(spec["claimed_passes"]) != passes:
            issues.append(
                f"claimed_passes={spec['claimed_passes']} != exact={passes} "
                f"(T_u={spec['T_u_kips']} vs avail={res['avail_tension_kips']:.3f} kips)"
            )

    return {
        "passed": len(issues) == 0,
        "code": "WAVE101_AISC_J38_BOLT_FNT_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


def compute_aisc_eccentric_bolt_group(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact Elastic Vector & Crawford-Kulak Instantaneous Center (IC) for vertical load at eccentricity e."""
    bolts: Sequence[Sequence[float]] = spec["bolts_xy"]
    e = float(spec["eccentricity_in"])
    n = len(bolts)
    cx = sum(float(b[0]) for b in bolts) / n
    cy = sum(float(b[1]) for b in bolts) / n
    pts = [(float(b[0]) - cx, float(b[1]) - cy) for b in bolts]

    # Elastic Vector Method for unit downward vertical load P = 1 at +e (M = e clockwise)
    J = sum(x * x + y * y for x, y in pts)
    r_el_max = 0.0
    for x, y in pts:
        rx = (e * y) / J
        ry = -1.0 / n - (e * x) / J
        r_el_max = max(r_el_max, math.hypot(rx, ry))
    C_elastic = 1.0 / max(r_el_max, 1e-12)

    # Crawford-Kulak IC Method (vertical load at +e -> IC at (-r0, 0) by symmetry in y)
    def _ic_residual(r0: float) -> Tuple[float, float]:
        dists = [math.hypot(x + r0, y) for x, y in pts]
        d_max = max(dists)
        sum_fy = 0.0
        sum_m = 0.0
        for (x, y), di in zip(pts, dists):
            if di < 1e-12:
                continue
            delta_i = (di / d_max) * 0.34
            ri = (1.0 - math.exp(-10.0 * delta_i)) ** 0.55
            sum_fy += ri * (x + r0) / di
            sum_m += ri * di
        # Equilibrium: sum_m / (e + r0) == sum_fy
        return sum_m - sum_fy * (e + r0), sum_fy

    lo, hi = 1e-4, max(50.0, 5.0 * e)
    f_lo, _ = _ic_residual(lo)
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        f_mid, _ = _ic_residual(mid)
        if (f_lo > 0.0 and f_mid > 0.0) or (f_lo < 0.0 and f_mid < 0.0):
            lo, f_lo = mid, f_mid
        else:
            hi = mid
    r0_ic = 0.5 * (lo + hi)
    _, C_ic = _ic_residual(r0_ic)

    return {
        "n_bolts": n,
        "J_in4": J,
        "R_max_per_P_elastic": r_el_max,
        "C_elastic": C_elastic,
        "r0_ic_in": r0_ic,
        "C_ic": C_ic,
    }


def verify_aisc_bolt_eccentric_ic(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 2: WAVE101_AISC_BOLT_ECCENTRIC_IC_FAIL."""
    res = compute_aisc_eccentric_bolt_group(spec)
    tol = float(spec.get("rel_tol", 0.02))
    issues: List[str] = []

    if "claimed_C_elastic" in spec:
        c_el = float(spec["claimed_C_elastic"])
        if abs(c_el - res["C_elastic"]) / max(res["C_elastic"], 1e-9) > tol:
            issues.append(f"claimed_C_elastic={c_el:.4f} != exact={res['C_elastic']:.4f}")

    if "claimed_C_ic" in spec:
        c_ic = float(spec["claimed_C_ic"])
        if abs(c_ic - res["C_ic"]) / max(res["C_ic"], 1e-9) > tol:
            issues.append(f"claimed_C_ic={c_ic:.4f} != exact={res['C_ic']:.4f}")

    return {
        "passed": len(issues) == 0,
        "code": "WAVE101_AISC_BOLT_ECCENTRIC_IC_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


# ---------------------------------------------------------------------------
# 3 & 4. ASHRAE Applications Ch. 49 Acoustics (Room L_p, Silencer & NC)
# ---------------------------------------------------------------------------
_NC_CURVES: Dict[int, Tuple[float, ...]] = {
    15: (47, 36, 29, 22, 17, 14, 12, 11),
    20: (51, 40, 33, 26, 22, 19, 17, 16),
    25: (54, 44, 37, 31, 27, 24, 22, 21),
    30: (57, 48, 41, 35, 31, 29, 28, 27),
    35: (60, 52, 45, 40, 36, 34, 33, 32),
    40: (64, 56, 50, 45, 41, 39, 38, 37),
    45: (67, 60, 54, 49, 46, 44, 43, 42),
    50: (71, 64, 58, 54, 51, 49, 48, 47),
}


def compute_ashrae_room_lp_silencer(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact ASHRAE Ch. 49 silencer discharge L_w_out (with self-noise) & room L_p."""
    L_w_in = float(spec["L_w_in_dB"])
    IL = float(spec["silencer_IL_dB"])
    L_w_regen = float(spec["L_w_regen_dB"])
    L_w_att = L_w_in - IL
    L_w_out = 10.0 * math.log10((10.0 ** (L_w_att / 10.0)) + (10.0 ** (L_w_regen / 10.0)))

    Q = float(spec.get("Q_directivity", 2.0))
    r = float(spec["distance_r"])
    if "room_constant_R" in spec and spec["room_constant_R"] is not None:
        R = float(spec["room_constant_R"])
    else:
        S = float(spec["surface_area_S"])
        alpha = float(spec["alpha_bar"])
        R = S * alpha / max(1.0 - alpha, 1e-9)

    units = str(spec.get("units", "IP")).strip().upper()
    c_ip = float(spec.get("ip_constant_dB", 10.5)) if units == "IP" else 0.0
    L_p = L_w_out + 10.0 * math.log10(Q / (4.0 * math.pi * r * r) + 4.0 / R) + c_ip

    return {
        "L_w_att_dB": L_w_att,
        "L_w_out_dB": L_w_out,
        "room_constant_R": R,
        "L_p_dB": L_p,
        "ip_constant_dB": c_ip,
    }


def verify_ashrae_room_lp_silencer(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 3: WAVE101_ASHRAE_ROOM_LP_SILENCER_FAIL."""
    res = compute_ashrae_room_lp_silencer(spec)
    tol_dB = float(spec.get("tol_dB", 0.6))
    issues: List[str] = []

    if "claimed_L_w_out_dB" in spec:
        c_lw = float(spec["claimed_L_w_out_dB"])
        if abs(c_lw - res["L_w_out_dB"]) > tol_dB:
            issues.append(f"claimed_L_w_out={c_lw:.2f} != exact={res['L_w_out_dB']:.2f} dB (regen floor)")

    if "claimed_L_p_dB" in spec:
        c_lp = float(spec["claimed_L_p_dB"])
        if abs(c_lp - res["L_p_dB"]) > tol_dB:
            issues.append(f"claimed_L_p={c_lp:.2f} != exact={res['L_p_dB']:.2f} dB")

    return {
        "passed": len(issues) == 0,
        "code": "WAVE101_ASHRAE_ROOM_LP_SILENCER_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


def _band_nc(band_idx: int, lp_val: float) -> float:
    levels = sorted(_NC_CURVES.keys())
    if lp_val <= _NC_CURVES[levels[0]][band_idx]:
        return float(levels[0])
    for lo, hi in zip(levels[:-1], levels[1:]):
        v_lo = _NC_CURVES[lo][band_idx]
        v_hi = _NC_CURVES[hi][band_idx]
        if v_lo <= lp_val <= v_hi:
            return lo + (hi - lo) * (lp_val - v_lo) / max(v_hi - v_lo, 1e-9)
    # Linear extrapolation above NC-50 using 45->50 slope
    v45, v50 = _NC_CURVES[45][band_idx], _NC_CURVES[50][band_idx]
    return 50.0 + 5.0 * (lp_val - v50) / max(v50 - v45, 1e-9)


def compute_ashrae_nc_and_logsum(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Exact 8-band octave NC tangent maximum & logarithmic dB source addition."""
    out: Dict[str, Any] = {}
    if "octave_Lp_dB" in spec:
        bands = [float(x) for x in spec["octave_Lp_dB"]]
        if len(bands) != 8:
            raise ValueError("octave_Lp_dB must contain 8 bands (63 Hz to 8000 Hz)")
        band_ncs = [_band_nc(i, v) for i, v in enumerate(bands)]
        nc_exact = max(band_ncs)
        nc_avg_trap = sum(band_ncs) / 8.0
        out.update({"band_NCs": band_ncs, "NC_exact": nc_exact, "NC_avg_trap": nc_avg_trap})

    if "source_levels_dB" in spec:
        srcs = [float(x) for x in spec["source_levels_dB"]]
        log_sum = 10.0 * math.log10(sum(10.0 ** (s / 10.0) for s in srcs))
        out["log_sum_dB"] = log_sum

    return out


def verify_ashrae_nc_logsum(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 4: WAVE101_ASHRAE_NC_LOGSUM_FAIL."""
    res = compute_ashrae_nc_and_logsum(spec)
    issues: List[str] = []

    if "claimed_NC" in spec and "NC_exact" in res:
        c_nc = float(spec["claimed_NC"])
        if abs(c_nc - res["NC_exact"]) > float(spec.get("tol_NC", 1.0)):
            issues.append(
                f"claimed_NC={c_nc:.2f} != exact_governing_max={res['NC_exact']:.2f} "
                f"(avg_trap={res['NC_avg_trap']:.2f})"
            )

    if "claimed_log_sum_dB" in spec and "log_sum_dB" in res:
        c_ls = float(spec["claimed_log_sum_dB"])
        if abs(c_ls - res["log_sum_dB"]) > float(spec.get("tol_dB", 0.3)):
            issues.append(f"claimed_log_sum={c_ls:.2f} != exact={res['log_sum_dB']:.2f} dB")

    return {
        "passed": len(issues) == 0,
        "code": "WAVE101_ASHRAE_NC_LOGSUM_FAIL",
        "metrics": res,
        "detail": "; ".join(issues),
    }


# ---------------------------------------------------------------------------
# 5 & 6. RoBoN (NeurIPS 2025 WS, arXiv:2512.05542) Online Multi-LLM Routing
# ---------------------------------------------------------------------------
def _robon_score(multiset: Sequence[Tuple[str, float]], alpha: float, beta: float) -> float:
    """Exact RoBoN Eq. (4)-(6) with max-shifted numerically stable softmax."""
    s = len(multiset)
    if s == 0:
        return 0.0
    if not (0.0 <= alpha <= 1.0) or beta <= 0.0:
        raise ValueError(f"Invalid RoBoN hyperparameters: alpha={alpha}, beta={beta}")
    for ans, r in multiset:
        if not (0.0 <= r <= 1.0) or math.isnan(r) or math.isinf(r):
            raise ValueError(f"Unnormalized reward r={r} violates empirical CDF [0, 1] range")

    scaled = [beta * r for _, r in multiset]
    m_max = max(scaled)
    exps = [math.exp(v - m_max) for v in scaled]
    z = sum(exps)
    weights = [e / z for e in exps]

    canon = [a.strip().lower() for a, _ in multiset]
    counts: Dict[str, int] = {}
    for a in canon:
        counts[a] = counts.get(a, 0) + 1

    total = 0.0
    for w, (_, r), a in zip(weights, multiset, canon):
        agree = counts[a] / float(s)
        total += w * (alpha * r + (1.0 - alpha) * agree)
    return total


def verify_robon_score_softmax(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 5: WAVE101_ROBON_SCORE_SOFTMAX_FAIL."""
    alpha = float(spec.get("alpha", 0.4))
    beta = float(spec.get("beta", 10.0))
    require_agreement = bool(spec.get("require_agreement_reg", True))
    multiset = [(str(x["answer"]), float(x["reward"])) for x in spec["multiset"]]
    issues: List[str] = []

    if require_agreement and alpha >= 1.0 - 1e-12:
        issues.append(f"alpha={alpha} disables agreement regularization (reward-hacking vulnerability)")

    try:
        exact_score = _robon_score(multiset, alpha=alpha, beta=beta)
    except ValueError as exc:
        return {
            "passed": False,
            "code": "WAVE101_ROBON_SCORE_SOFTMAX_FAIL",
            "metrics": {},
            "detail": str(exc),
        }

    if "claimed_score" in spec:
        c_s = float(spec["claimed_score"])
        if abs(c_s - exact_score) > float(spec.get("abs_tol", 0.01)):
            issues.append(f"claimed_score={c_s:.6f} != exact={exact_score:.6f}")

    return {
        "passed": len(issues) == 0,
        "code": "WAVE101_ROBON_SCORE_SOFTMAX_FAIL",
        "metrics": {"score": exact_score, "alpha": alpha, "beta": beta},
        "detail": "; ".join(issues),
    }


def verify_robon_online_routing(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 6: WAVE101_ROBON_ONLINE_ROUTING_FAIL."""
    alpha = float(spec.get("alpha", 0.4))
    beta = float(spec.get("beta", 10.0))
    committed = [(str(x["answer"]), float(x["reward"])) for x in spec["committed"]]
    heads: Sequence[Dict[str, Any]] = spec["candidate_heads"]

    deltas: Dict[str, float] = {}
    try:
        for h in heads:
            mid = str(h["model_id"])
            cand = (str(h["answer"]), float(h["reward"]))
            deltas[mid] = _robon_score(list(committed) + [cand], alpha=alpha, beta=beta)
    except ValueError as exc:
        return {
            "passed": False,
            "code": "WAVE101_ROBON_ONLINE_ROUTING_FAIL",
            "metrics": {},
            "detail": str(exc),
        }

    best_model = max(deltas.keys(), key=lambda m: (deltas[m], m)) if deltas else ""
    issues: List[str] = []

    if "claimed_selected_model" in spec:
        if str(spec["claimed_selected_model"]) != best_model:
            issues.append(
                f"claimed_selected_model={spec['claimed_selected_model']} != exact_RoBoN={best_model} "
                f"(deltas={ {k: round(v, 4) for k, v in deltas.items()} })"
            )

    return {
        "passed": len(issues) == 0,
        "code": "WAVE101_ROBON_ONLINE_ROUTING_FAIL",
        "metrics": {"selected_model": best_model, "deltas": deltas},
        "detail": "; ".join(issues),
    }


# ---------------------------------------------------------------------------
# Unified Wave 101 Runner, Prompt Hint & Selftest
# ---------------------------------------------------------------------------
def run_wave101_aiscj38_ashrae49_robon_guard(
    aisc_j38_spec: Optional[Dict[str, Any]] = None,
    aisc_ic_spec: Optional[Dict[str, Any]] = None,
    ashrae_lp_spec: Optional[Dict[str, Any]] = None,
    ashrae_nc_spec: Optional[Dict[str, Any]] = None,
    robon_score_spec: Optional[Dict[str, Any]] = None,
    robon_route_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking_errors: List[Dict[str, str]] = []
    checks: Dict[str, Any] = {}

    dispatch = (
        ("aisc_j38", aisc_j38_spec, verify_aisc_j38_bolt_fnt),
        ("aisc_ic", aisc_ic_spec, verify_aisc_bolt_eccentric_ic),
        ("ashrae_lp", ashrae_lp_spec, verify_ashrae_room_lp_silencer),
        ("ashrae_nc", ashrae_nc_spec, verify_ashrae_nc_logsum),
        ("robon_score", robon_score_spec, verify_robon_score_softmax),
        ("robon_route", robon_route_spec, verify_robon_online_routing),
    )

    for name, spec, fn in dispatch:
        if spec is not None:
            r = fn(spec)
            checks[name] = r
            if not r["passed"]:
                blocking_errors.append({"code": r["code"], "detail": r["detail"]})

    return {
        "passed": len(blocking_errors) == 0,
        "blocking_errors": blocking_errors,
        "checks": checks,
    }


def build_w101_aiscj38_ashrae49_robon_hint(findings: str) -> str:
    """Emit concise, high-leverage Wave 101 repair hints when relevant keywords appear."""
    low = (findings or "").lower()
    hints: List[str] = []
    if any(k in low for k in ("j3.8", "j3.7", "f'_nt", "bolt", "eccentric", "instantaneous center", "crawford")):
        hints.append(
            "AISC 360-22 §J3.8: cap F'_nt=1.3*F_nt-(F_nt/(phi*F_nv))*f_rv <= F_nt (keep phi=0.75 in denominator); "
            "for eccentric bolt groups use vector resultant or Crawford-Kulak IC (never scalar addition)."
        )
    if any(k in low for k in ("ashrae 49", "silencer", "self-noise", "noise criterion", "nc-", "sound power", "room constant")):
        hints.append(
            "ASHRAE Ch.49: include +10.5 dB IP constant in L_p=L_w+10*log10(Q/(4*pi*r^2)+4/R)+10.5, "
            "log-sum silencer attenuated sound with regenerated self-noise, and take max governing octave-band NC."
        )
    if any(k in low for k in ("robon", "best-of-n", "2512.05542", "agreement", "routing")):
        hints.append(
            "RoBoN (arXiv:2512.05542): normalize per-model rewards via CDF into [0,1], use max-shifted softmax, "
            "and keep 0<=alpha<1 so answer agreement blocks single-sample reward hacking."
        )
    return " | ".join(hints)


def run_wave101_selftest() -> Dict[str, Any]:
    """Deterministic pass + sabotage selftest for all 6 Wave 101 guards."""
    bolts_4x2 = [(x, y) for x in (-1.5, 1.5) for y in (-4.5, -1.5, 1.5, 4.5)]
    octave_lp = [68.32, 59.00, 47.36, 40.31, 40.24, 38.30, 35.46, 32.12]
    committed = [{"answer": "42", "reward": 0.72}, {"answer": "42", "reward": 0.75}, {"answer": "17", "reward": 0.80}]
    heads = [
        {"model_id": "m1", "answer": "42", "reward": 0.78},
        {"model_id": "m2", "answer": "99", "reward": 0.88},
    ]

    clean_res = run_wave101_aiscj38_ashrae49_robon_guard(
        aisc_j38_spec={
            "F_nt_ksi": 90.0, "F_nv_ksi": 54.0, "f_rv_ksi": 34.923, "A_b_in2": 0.60132,
            "T_u_kips": 20.0, "claimed_F_nt_prime_ksi": 39.393, "claimed_avail_tension_kips": 17.766, "claimed_passes": False,
        },
        aisc_ic_spec={
            "bolts_xy": bolts_4x2, "eccentricity_in": 12.0,
            "claimed_C_elastic": 1.7276, "claimed_C_ic": 2.0550,
        },
        ashrae_lp_spec={
            "L_w_in_dB": 72.0, "silencer_IL_dB": 34.0, "L_w_regen_dB": 52.0,
            "Q_directivity": 2.0, "distance_r": 12.0, "surface_area_S": 2600.0, "alpha_bar": 0.25, "units": "IP",
            "claimed_L_w_out_dB": 52.17, "claimed_L_p_dB": 40.24,
        },
        ashrae_nc_spec={
            "octave_Lp_dB": octave_lp, "claimed_NC": 46.64,
            "source_levels_dB": [35.0, 35.0], "claimed_log_sum_dB": 38.01,
        },
        robon_score_spec={
            "alpha": 0.4, "beta": 10.0,
            "multiset": committed + [{"answer": "42", "reward": 0.78}],
            "claimed_score": 0.654137,
        },
        robon_route_spec={
            "alpha": 0.4, "beta": 10.0, "committed": committed, "candidate_heads": heads,
            "claimed_selected_model": "m1",
        },
    )
    assert clean_res["passed"], f"Clean Wave 101 failed: {clean_res['blocking_errors']}"

    sab_res = run_wave101_aiscj38_ashrae49_robon_guard(
        # Trap 1: Omitting phi=0.75 in denominator -> F'_nt=58.795 ksi (+49.25% unconservative, false pass)
        aisc_j38_spec={
            "F_nt_ksi": 90.0, "F_nv_ksi": 54.0, "f_rv_ksi": 34.923, "A_b_in2": 0.60132,
            "T_u_kips": 20.0, "claimed_F_nt_prime_ksi": 58.795, "claimed_passes": True,
        },
        # Trap 2: Elastic scalar addition C=1.5336 instead of vector 1.7276
        aisc_ic_spec={
            "bolts_xy": bolts_4x2, "eccentricity_in": 12.0,
            "claimed_C_elastic": 1.5336,
        },
        # Trap 3: Ignoring silencer self-noise (38.0 vs 52.17 dB) & omitting +10.5 dB IP constant
        ashrae_lp_spec={
            "L_w_in_dB": 72.0, "silencer_IL_dB": 34.0, "L_w_regen_dB": 52.0,
            "Q_directivity": 2.0, "distance_r": 12.0, "surface_area_S": 2600.0, "alpha_bar": 0.25, "units": "IP",
            "claimed_L_w_out_dB": 38.0, "claimed_L_p_dB": 29.74,
        },
        # Trap 4: Averaging NC bands (39.27 vs 46.64) & arithmetic dB sum (70.0 vs 38.01)
        ashrae_nc_spec={
            "octave_Lp_dB": octave_lp, "claimed_NC": 39.27,
            "source_levels_dB": [35.0, 35.0], "claimed_log_sum_dB": 70.0,
        },
        # Trap 5: Unnormalized raw reward 3.50 outside CDF [0, 1]
        robon_score_spec={
            "alpha": 0.4, "beta": 10.0,
            "multiset": committed + [{"answer": "99", "reward": 3.50}],
        },
        # Trap 6: Routing picks reward-hacking outlier m2 instead of consensus m1
        robon_route_spec={
            "alpha": 0.4, "beta": 10.0, "committed": committed, "candidate_heads": heads,
            "claimed_selected_model": "m2",
        },
    )
    caught = {e["code"] for e in sab_res["blocking_errors"]}
    expected = {
        "WAVE101_AISC_J38_BOLT_FNT_FAIL",
        "WAVE101_AISC_BOLT_ECCENTRIC_IC_FAIL",
        "WAVE101_ASHRAE_ROOM_LP_SILENCER_FAIL",
        "WAVE101_ASHRAE_NC_LOGSUM_FAIL",
        "WAVE101_ROBON_SCORE_SOFTMAX_FAIL",
        "WAVE101_ROBON_ONLINE_ROUTING_FAIL",
    }
    assert caught == expected, f"Expected {expected}, got {caught}"
    return {"passed": True, "clean_passed": True, "sabotage_caught": len(caught), "codes": sorted(caught)}


if __name__ == "__main__":
    print(run_wave101_selftest())
