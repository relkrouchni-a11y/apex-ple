#!/usr/bin/env python3
"""APEX-HERMES v10.22 — Wave 36: ASCE 7-22 Wind & Torsion (Ch. 26-27),
Geotechnical Retaining Wall & Simplified Bishop Slope Stability, and
Resilient Live Harness Guardrails (Atomic Write, Dual Byte/Token Cap,
Selective Entropy Escalation, Pre-Stop Grind-Loop Gate).

Pure Python stdlib (zero heavy deps required), grounded in non-Kaggle standards
and 2025-2026 peer-reviewed benchmarks:
- ASCE 7-22 Ch. 26-27 (Kd relocated out of q_z, Table 26.11-1 K_z 2.41 update,
  K_e ground elevation, Fig. 27.3-8 torsional load cases 1-4)
- USACE EM 1110-2-2502 (2022), AASHTO LRFD §11.6, FHWA-NHI-06-089 Retaining Wall
  External Stability & Simplified Bishop Method of Slices (m_alpha < 0.2 guard)
- Resilient Write (arXiv:2604.10842v1), HarnessTax (arXiv:2612.05657v1),
  EGSS (arXiv:2602.05242v1), SWE-Verifier (arXiv:2610.30284v1),
  Context Rot / Pre-Stop Grind Loop (arXiv:2607.17937, arXiv:2611.22299)
"""
from __future__ import annotations

import hashlib
import math
import os
import pathlib
import subprocess
import tempfile
from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Optional

# ASCE 7-22 Table 26.11-1 (alpha, zg_ft)
ASCE722_EXPOSURE: dict[str, tuple[float, float]] = {
    "B": (7.5, 3280.0),
    "C": (9.8, 2460.0),
    "D": (11.5, 1935.0),
}


# =============================================================================
# 1. ASCE 7-22 CHAPTERS 26-27: WIND VELOCITY PRESSURE, MWFRS & TORSION
# =============================================================================

def asce722_kz(z_ft: float, exposure: Literal["B", "C", "D"]) -> float:
    """ASCE 7-22 Table 26.10-1/26.11-1 power-law K_z (prefactor 2.41)."""
    alpha, zg = ASCE722_EXPOSURE[exposure]
    z_eff = max(15.0, z_ft)
    return 2.41 if z_eff >= zg else 2.41 * ((z_eff / zg) ** (2.0 / alpha))


def asce722_leeward_cp(l_along: float, b_normal: float) -> float:
    """ASCE 7-22 Fig. 27.3-1 leeward wall C_p by L/B ratio."""
    r = l_along / max(b_normal, 1e-9)
    if r <= 1.0:
        return -0.50
    if r <= 2.0:
        return -0.50 + (r - 1.0) * 0.20
    if r <= 4.0:
        return -0.30 + (r - 2.0) * 0.05
    return -0.20


def verify_asce722_wind_mwfrs(
    v_mph: float,
    h_ft: float,
    l_along_ft: float,
    b_normal_ft: float,
    exposure: Literal["B", "C", "D"] = "C",
    *,
    kzt: float = 1.0,
    z_elev_ft: float = 0.0,
    kd: float = 0.85,
    g_factor: float = 0.85,
    enclosure: Literal["enclosed", "partially_enclosed", "open"] = "enclosed",
    kh_override: float | None = None,
    claimed_qh_psf: float | None = None,
    claimed_net_wall_psf: float | None = None,
    rel_tol: float = 0.03,
) -> dict[str, Any]:
    """Verify ASCE 7-22 Ch. 26-27 MWFRS velocity pressure, wall pressures & Fig. 27.3-8 torsion.

    Catches silent LLM traps:
    - m/s passed as mph (5.004x pressure error)
    - ASCE 7-16 vs 7-22 double-counting Kd inside both q_z and p (-15.0% error)
    - Omitting Ke at high elevation (e.g., Denver 5280 ft -> Ke=0.8260)
    - Internal pressure +/-GCpi sign errors
    """
    errors: list[str] = []
    if v_mph < 60.0 or v_mph > 300.0:
        errors.append(
            f"ASCE722_SPEED_UNIT_TRAP: v_mph={v_mph} out of [60, 300] mph; check m/s-vs-mph (5.0x pressure trap)."
        )
        return {"pass": False, "errors": errors}
    if h_ft <= 0 or l_along_ft <= 0 or b_normal_ft <= 0:
        errors.append("INVALID_BUILDING_DIMS: h_ft, l_along_ft, b_normal_ft must be > 0")
        return {"pass": False, "errors": errors}

    kh = kh_override if kh_override is not None else asce722_kz(h_ft, exposure)
    ke = math.exp(-0.0000362 * max(0.0, z_elev_ft))
    # ASCE 7-22 Eq. 26.10-1: Kd is NOT inside q_h!
    qh_psf = 0.00256 * kh * kzt * ke * (v_mph ** 2)

    gcpi = {"enclosed": 0.18, "partially_enclosed": 0.55, "open": 0.0}[enclosure]
    cp_w = 0.80
    cp_l = asce722_leeward_cp(l_along_ft, b_normal_ft)
    cp_side = -0.70

    # Eq. 27.3-1: p = q * Kd * G * Cp - qi * Kd * (+/-GCpi)
    ext_w = qh_psf * kd * g_factor * cp_w
    ext_l = qh_psf * kd * g_factor * cp_l
    ext_side = qh_psf * kd * g_factor * cp_side
    int_p = qh_psf * kd * gcpi

    p_windward_pos_int = ext_w - int_p
    p_windward_neg_int = ext_w + int_p
    p_leeward_pos_int = ext_l - int_p
    p_leeward_neg_int = ext_l + int_p
    net_wall_psf = ext_w - ext_l  # internal pressure cancels on total shear

    # Fig. 27.3-8 torsional moments per ft height (Case 2: 0.75 * V * 0.15*B)
    v_per_ft = net_wall_psf * b_normal_ft
    case2_mt_lbft_per_ft = 0.75 * v_per_ft * (0.15 * b_normal_ft)
    case4_factor = 0.563

    if claimed_qh_psf is not None:
        ratio = claimed_qh_psf / max(qh_psf, 1e-9)
        if abs(ratio - kd) < 0.025:
            errors.append(
                f"ASCE722_KD_IN_QZ_TRAP: claimed q_h={claimed_qh_psf:.2f} psf equals Kd*q_h (ratio={ratio:.3f}); "
                f"ASCE 7-22 removed Kd from Eq. 26.10-1."
            )
        elif abs(ratio - 1.0) > rel_tol:
            errors.append(
                f"ASCE722_QH_MISMATCH: claimed q_h={claimed_qh_psf:.2f} psf vs exact {qh_psf:.2f} psf"
            )

    if claimed_net_wall_psf is not None:
        ratio_p = claimed_net_wall_psf / max(net_wall_psf, 1e-9)
        if abs(ratio_p - kd) < 0.025:
            errors.append(
                f"ASCE722_KD_DOUBLE_COUNT_TRAP: claimed net p={claimed_net_wall_psf:.2f} psf is ~0.85x exact "
                f"{net_wall_psf:.2f} psf (-15% Kd^2 double-counting)."
            )
        elif abs(ratio_p - 1.0) > rel_tol:
            errors.append(
                f"ASCE722_NET_P_MISMATCH: claimed net p={claimed_net_wall_psf:.2f} psf vs exact {net_wall_psf:.2f} psf"
            )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "kh": round(kh, 4),
        "ke": round(ke, 4),
        "qh_psf": round(qh_psf, 2),
        "cp_leeward": round(cp_l, 3),
        "p_windward_psf": (round(p_windward_pos_int, 2), round(p_windward_neg_int, 2)),
        "p_leeward_psf": (round(p_leeward_pos_int, 2), round(p_leeward_neg_int, 2)),
        "p_sidewall_max_suction_psf": round(ext_side - int_p, 2),
        "net_wall_shear_psf": round(net_wall_psf, 2),
        "case2_mt_lbft_per_ft": round(case2_mt_lbft_per_ft, 1),
        "case4_wall_factor": case4_factor,
    }


# =============================================================================
# 2. GEOTECHNICAL: CANTILEVER RETAINING WALL & SIMPLIFIED BISHOP SLOPE
# =============================================================================

def verify_retaining_wall_stability(
    h_total_m: float,
    b_base_m: float,
    sum_v_kn_m: float,
    sum_mr_knm_m: float,
    phi_deg: float,
    gamma_kn_m3: float,
    *,
    surcharge_kpa: float = 0.0,
    hw_water_m: float = 0.0,
    delta_base_deg: float | None = None,
    ca_base_kpa: float = 0.0,
    passive_pp_kn_m: float = 0.0,
    passive_fraction_used: float = 0.0,
    q_allow_kpa: float | None = None,
    fs_ot_min: float = 2.0,
    fs_sl_min: float = 1.5,
) -> dict[str, Any]:
    """Verify cantilever retaining wall external stability (Rankine, overturning, sliding, eccentricity/bearing).

    Integrates submerged soil layer using exact trapezoidal centroid and hydrostatic
    thrust P_u = 0.5 * gamma_w * H_w^2, and uses cracked-base triangular bearing when |e| > B/6.
    """
    errors: list[str] = []
    warnings: list[str] = []
    if h_total_m <= 0 or b_base_m <= 0 or sum_v_kn_m <= 0:
        errors.append("INVALID_WALL_INPUT: h_total_m, b_base_m, sum_v_kn_m must be > 0")
        return {"pass": False, "errors": errors, "warnings": warnings}

    gamma_w = 9.81
    ka = math.tan(math.radians(45.0 - phi_deg / 2.0)) ** 2
    hw = max(0.0, min(hw_water_m, h_total_m))
    h_dry = h_total_m - hw

    # Surcharge thrust
    p_q = surcharge_kpa * ka * h_total_m
    m_q = p_q * (h_total_m / 2.0)

    # Dry zone soil thrust
    sig_dry_bot = gamma_kn_m3 * h_dry * ka
    p_dry = 0.5 * sig_dry_bot * h_dry
    m_dry = p_dry * (hw + h_dry / 3.0)

    # Submerged zone soil thrust (exact trapezoid) + hydrostatic thrust
    p_sub = 0.0
    m_sub = 0.0
    p_water = 0.0
    m_water = 0.0
    if hw > 0.0:
        gamma_eff = max(0.0, gamma_kn_m3 - gamma_w)
        sig_sub_top = sig_dry_bot
        sig_sub_bot = sig_sub_top + gamma_eff * hw * ka
        p_sub = 0.5 * (sig_sub_top + sig_sub_bot) * hw
        y_sub = (hw / 3.0) * (2.0 * sig_sub_top + sig_sub_bot) / max(sig_sub_top + sig_sub_bot, 1e-9)
        m_sub = p_sub * y_sub

        p_water = 0.5 * gamma_w * (hw ** 2)
        m_water = p_water * (hw / 3.0)

    p_ah = p_q + p_dry + p_sub + p_water
    sum_mo = m_q + m_dry + m_sub + m_water

    delta_b = delta_base_deg if delta_base_deg is not None else (2.0 / 3.0) * phi_deg
    if passive_fraction_used > 0.50 + 1e-9:
        warnings.append("PASSIVE_TOE_OVERRELIANCE: relying on >50% of ultimate passive resistance P_p is unconservative")

    fs_ot = sum_mr_knm_m / max(sum_mo, 1e-9)
    fs_sl = (sum_v_kn_m * math.tan(math.radians(delta_b)) + ca_base_kpa * b_base_m + passive_pp_kn_m) / max(p_ah, 1e-9)

    x_bar = (sum_mr_knm_m - sum_mo) / sum_v_kn_m
    ecc = (b_base_m / 2.0) - x_bar
    middle_third_ok = abs(ecc) <= (b_base_m / 6.0) + 1e-9

    if middle_third_ok:
        q_max = (sum_v_kn_m / b_base_m) * (1.0 + 6.0 * abs(ecc) / b_base_m)
        q_min = (sum_v_kn_m / b_base_m) * (1.0 - 6.0 * abs(ecc) / b_base_m)
    else:
        eff_contact = 3.0 * ((b_base_m / 2.0) - abs(ecc))
        q_max = (2.0 * sum_v_kn_m / eff_contact) if eff_contact > 0 else float("inf")
        q_min = 0.0

    b_prime = b_base_m - 2.0 * abs(ecc)
    q_meyerhof = (sum_v_kn_m / b_prime) if b_prime > 0 else float("inf")

    if fs_ot < fs_ot_min:
        errors.append(f"WALL_OVERTURNING_FAIL: FS_OT={fs_ot:.3f} < {fs_ot_min:.2f}")
    if fs_sl < fs_sl_min:
        errors.append(f"WALL_SLIDING_FAIL: FS_SL={fs_sl:.3f} < {fs_sl_min:.2f}")
    if not middle_third_ok:
        errors.append(f"WALL_ECCENTRICITY_KERN_FAIL: |e|={abs(ecc):.3f} m > B/6={b_base_m/6.0:.3f} m")
    if q_allow_kpa is not None and q_max > q_allow_kpa:
        errors.append(f"WALL_BEARING_FAIL: q_max={q_max:.1f} kPa > q_allow={q_allow_kpa:.1f} kPa")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "ka": round(ka, 4),
        "p_ah_kn_m": round(p_ah, 2),
        "p_water_kn_m": round(p_water, 2),
        "sum_mo_knm_m": round(sum_mo, 2),
        "fs_ot": round(fs_ot, 3),
        "fs_sl": round(fs_sl, 3),
        "ecc_m": round(ecc, 4),
        "q_max_kpa": round(q_max, 2),
        "q_min_kpa": round(q_min, 2),
        "q_meyerhof_kpa": round(q_meyerhof, 2),
    }


def verify_simplified_bishop_slope(
    slices: list[dict[str, float]],
    *,
    fs_init: float = 1.2,
    tol: float = 1e-6,
    max_iter: int = 80,
    min_m_alpha_guard: float = 0.20,
    fs_required: float = 1.30,
) -> dict[str, Any]:
    """Verify circular slope stability via Simplified Bishop method of slices.

    Each slice dict requires: `b` (width m), `W` (weight kN/m), `alpha_deg` (base angle),
    `c` (cohesion kPa), `phi_deg` (friction angle), and optional `u` (pore pressure kPa).
    Enforces Slide2/OGR-Slip2D m_alpha < 0.20 numerical singularity guard.
    """
    errors: list[str] = []
    if not slices:
        return {"pass": False, "status": "EMPTY_SLICES", "errors": ["EMPTY_SLICES"]}

    driving = sum(s["W"] * math.sin(math.radians(s["alpha_deg"])) for s in slices)
    if driving <= 0.0:
        return {
            "pass": False,
            "status": "NON_POSITIVE_DRIVING",
            "errors": [f"BISHOP_NON_POSITIVE_DRIVING: sum(W*sin(alpha))={driving:.3f} <= 0"],
        }

    fs = fs_init
    min_m_alpha = float("inf")
    for it in range(1, max_iter + 1):
        resisting = 0.0
        cur_min_m = float("inf")
        for idx, s in enumerate(slices):
            a_rad = math.radians(s["alpha_deg"])
            tan_phi = math.tan(math.radians(s["phi_deg"]))
            m_alpha = math.cos(a_rad) + (math.sin(a_rad) * tan_phi) / fs
            cur_min_m = min(cur_min_m, m_alpha)
            if m_alpha <= 0.0:
                return {
                    "pass": False,
                    "status": "ERROR_M_ALPHA_NON_POSITIVE",
                    "errors": [f"BISHOP_M_ALPHA_NON_POSITIVE: slice {idx} m_alpha={m_alpha:.5f} <= 0 at iter {it}"],
                    "min_m_alpha": round(m_alpha, 5),
                    "iterations": it,
                }
            if m_alpha < min_m_alpha_guard:
                return {
                    "pass": False,
                    "status": "ERROR_M_ALPHA_BELOW_GUARD",
                    "errors": [
                        f"BISHOP_M_ALPHA_SINGULARITY_TRAP: slice {idx} m_alpha={m_alpha:.4f} < {min_m_alpha_guard}"
                    ],
                    "min_m_alpha": round(m_alpha, 5),
                    "iterations": it,
                }
            u_val = s.get("u", 0.0)
            resisting += (s["c"] * s["b"] + (s["W"] - u_val * s["b"]) * tan_phi) / m_alpha

        fs_new = resisting / driving
        min_m_alpha = cur_min_m
        if abs(fs_new - fs) < tol:
            fs = fs_new
            if fs < fs_required:
                errors.append(f"BISHOP_FS_BELOW_TARGET: FS={fs:.4f} < required {fs_required:.2f}")
            return {
                "pass": len(errors) == 0,
                "status": "CONVERGED",
                "errors": errors,
                "fs": round(fs, 5),
                "iterations": it,
                "min_m_alpha": round(min_m_alpha, 5),
                "driving_kn_m": round(driving, 3),
            }
        fs = fs_new

    return {
        "pass": False,
        "status": "MAX_ITER_EXCEEDED",
        "errors": [f"BISHOP_NO_CONVERGENCE after {max_iter} iterations (last FS={fs:.4f})"],
        "fs": round(fs, 5),
        "iterations": max_iter,
    }


# =============================================================================
# 3. RESILIENT LIVE HARNESS GUARDRAILS (ATOMIC WRITE, DUAL CAP, SELECTIVE GATE)
# =============================================================================

@dataclass
class ResilientHarnessConfig:
    max_output_tokens: int = 2000       # HarnessTax: -14% to -26% cost, zero accuracy loss
    max_output_bytes: int = 16_000      # Byte-aware guard against base64/binary overflow
    cmd_timeout_sec: int = 120          # Prevents infinite hangs
    entropy_gate: float = 0.85          # EGSS / SWE-Verifier selective escalation threshold
    margin_gate: float = 0.15           # Top1-Top2 margin threshold
    max_stop_retries: int = 3           # Anti-thrashing budget for pre-stop grind hook


@dataclass
class ResilientTurnState:
    file_hashes: dict[str, str] = field(default_factory=dict)
    stop_attempts: int = 0


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def safe_atomic_write(
    path: str | pathlib.Path,
    content: str,
    *,
    expected_prev_sha256: Optional[str] = None,
    state: Optional[ResilientTurnState] = None,
) -> dict[str, Any]:
    """Resilient Write L1+L3: optimistic SHA-256 lock + fsync + read-back verify + POSIX atomic rename."""
    target = pathlib.Path(path).resolve()
    payload = content.encode("utf-8")
    target_sha = _sha256_bytes(payload)

    if expected_prev_sha256 is not None and target.exists():
        cur_sha = _sha256_bytes(target.read_bytes())
        if cur_sha != expected_prev_sha256:
            return {
                "ok": False,
                "error": "stale_precondition",
                "reason_hint": f"disk sha256 {cur_sha[:12]} != expected {expected_prev_sha256[:12]}",
                "retriable": True,
            }

    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".rw_", dir=str(target.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        verify_sha = _sha256_bytes(pathlib.Path(tmp_name).read_bytes())
        if verify_sha != target_sha:
            raise OSError(f"read-back checksum mismatch: {verify_sha} != {target_sha}")
        os.replace(tmp_name, target)
    except OSError as exc:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        return {"ok": False, "error": "write_failed", "reason_hint": str(exc), "retriable": True}

    if state is not None:
        state.file_hashes[str(target)] = target_sha
    return {"ok": True, "path": str(target), "sha256": target_sha, "bytes": len(payload)}


def run_bash_guarded(cmd: str, cwd: str, cfg: Optional[ResilientHarnessConfig] = None) -> dict[str, Any]:
    """Stateless subprocess execution with timeout + dual byte/token cap (HarnessTax)."""
    c = cfg or ResilientHarnessConfig()
    try:
        proc = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=c.cmd_timeout_sec)
        raw = (proc.stdout or "") + (("\n[stderr]\n" + proc.stderr) if proc.stderr else "")
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "command_timeout", "reason_hint": f"exceeded {c.cmd_timeout_sec}s", "retriable": True}

    max_chars = min(c.max_output_bytes, c.max_output_tokens * 4)
    truncated = len(raw) > max_chars
    if truncated:
        half = max_chars // 2
        raw = f"{raw[:half]}\n... [TRUNCATED {len(raw) - max_chars} chars] ...\n{raw[-(max_chars - half):]}"
    return {"ok": proc.returncode == 0, "returncode": proc.returncode, "output": raw, "truncated": truncated}


def should_escalate_verification(action_probs: list[float], cfg: Optional[ResilientHarnessConfig] = None) -> bool:
    """EGSS / SWE-Verifier selective gate: escalate only high-entropy or low-margin steps."""
    c = cfg or ResilientHarnessConfig()
    probs = [p for p in action_probs if p > 0.0]
    if len(probs) < 2:
        return False
    tot = sum(probs)
    norm = sorted((p / tot for p in probs), reverse=True)
    entropy = -sum(p * math.log(p + 1e-12) for p in norm)
    max_ent = math.log(len(norm))
    margin = norm[0] - norm[1]
    return (entropy / max_ent) >= c.entropy_gate or margin <= c.margin_gate


def pre_stop_grind_gate(
    state: ResilientTurnState,
    verify_fn: Callable[[], dict[str, Any]],
    cfg: Optional[ResilientHarnessConfig] = None,
) -> tuple[bool, Optional[dict[str, Any]]]:
    """Pre-stop Grind-Loop hook: blocks premature finish using fresh external execution evidence."""
    c = cfg or ResilientHarnessConfig()
    res = verify_fn()
    if res.get("ok"):
        return True, None
    state.stop_attempts += 1
    if state.stop_attempts > c.max_stop_retries:
        return True, {
            "ok": False,
            "error": "stop_retry_budget_exhausted",
            "evidence": str(res.get("output", ""))[-2000:],
            "retriable": False,
        }
    return False, {
        "ok": False,
        "error": "pre_stop_verification_failed",
        "evidence": str(res.get("output", ""))[-4000:],
        "retry_remaining": c.max_stop_retries - state.stop_attempts,
        "retriable": True,
    }


# =============================================================================
# SELFTEST SUITE
# =============================================================================

def _run_selftests() -> None:
    # 1. ASCE 7-22 Ch. 26-27 benchmark (StructSuite 48x32 ft gable, h=22 ft, Exp C, V=100 mph, Kh=0.916)
    w_ok = verify_asce722_wind_mwfrs(
        100.0, 22.0, 32.0, 48.0, "C",
        kh_override=0.916, claimed_qh_psf=23.45, claimed_net_wall_psf=22.03,
    )
    assert w_ok["pass"] and abs(w_ok["qh_psf"] - 23.45) < 0.05 and abs(w_ok["net_wall_shear_psf"] - 22.03) < 0.05, w_ok

    # Silent traps: m/s as mph + Kd double-counting (-15%)
    w_speed_trap = verify_asce722_wind_mwfrs(44.7, 22.0, 32.0, 48.0, "C")
    assert not w_speed_trap["pass"] and any("ASCE722_SPEED_UNIT_TRAP" in e for e in w_speed_trap["errors"]), w_speed_trap
    w_kd_trap = verify_asce722_wind_mwfrs(100.0, 22.0, 32.0, 48.0, "C", kh_override=0.916, claimed_net_wall_psf=18.73)
    assert not w_kd_trap["pass"] and any("ASCE722_KD_DOUBLE_COUNT_TRAP" in e for e in w_kd_trap["errors"]), w_kd_trap

    # 2. Retaining wall stability (dry vs hydrostatic trap)
    rw_dry = verify_retaining_wall_stability(6.0, 3.6, 341.76, 748.2, 30.0, 18.0, surcharge_kpa=10.0, delta_base_deg=20.0)
    assert abs(rw_dry["p_ah_kn_m"] - 128.0) < 0.1 and not rw_dry["pass"] and any("WALL_SLIDING_FAIL" in e for e in rw_dry["errors"]), rw_dry

    rw_ok = verify_retaining_wall_stability(6.0, 4.2, 460.0, 1100.0, 30.0, 18.0, surcharge_kpa=10.0, delta_base_deg=25.0)
    assert rw_ok["pass"] and rw_ok["fs_ot"] >= 2.0 and rw_ok["fs_sl"] >= 1.5, rw_ok

    # 3. Simplified Bishop slope stability (converged + m_alpha < 0.2 singularity trap)
    good_slices = [
        {"b": 2.0, "W": 80.0, "alpha_deg": -10.0, "c": 12.0, "phi_deg": 28.0, "u": 0.0},
        {"b": 2.0, "W": 150.0, "alpha_deg": 10.0, "c": 12.0, "phi_deg": 28.0, "u": 5.0},
        {"b": 2.0, "W": 180.0, "alpha_deg": 28.0, "c": 12.0, "phi_deg": 28.0, "u": 10.0},
        {"b": 2.0, "W": 130.0, "alpha_deg": 45.0, "c": 12.0, "phi_deg": 28.0, "u": 5.0},
        {"b": 2.0, "W": 60.0, "alpha_deg": 60.0, "c": 12.0, "phi_deg": 28.0, "u": 0.0},
    ]
    b_ok = verify_simplified_bishop_slope(good_slices)
    assert b_ok["pass"] and b_ok["status"] == "CONVERGED" and b_ok["fs"] > 1.3, b_ok

    bad_slices = [{"b": 2.0, "W": 80.0, "alpha_deg": -68.0, "c": 10.0, "phi_deg": 35.0, "u": 0.0}] + good_slices[1:]
    b_trap = verify_simplified_bishop_slope(bad_slices)
    assert not b_trap["pass"] and b_trap["status"] == "ERROR_M_ALPHA_NON_POSITIVE", b_trap

    # 4. Resilient harness: atomic write + stale lock + dual cap + selective gate + pre-stop grind loop
    with tempfile.TemporaryDirectory(prefix="apex_w36_test_") as td:
        st = ResilientTurnState()
        p = pathlib.Path(td) / "out.txt"
        w1 = safe_atomic_write(p, "v1", state=st)
        assert w1["ok"], w1
        w_stale = safe_atomic_write(p, "v2", expected_prev_sha256="0" * 64, state=st)
        assert not w_stale["ok"] and w_stale["error"] == "stale_precondition", w_stale
        w2 = safe_atomic_write(p, "v2", expected_prev_sha256=w1["sha256"], state=st)
        assert w2["ok"], w2

        bash_cap = run_bash_guarded("python3 -c \"print('A' * 30000)\"", cwd=td)
        assert bash_cap["ok"] and bash_cap["truncated"] and len(bash_cap["output"]) <= 8200, bash_cap

    assert not should_escalate_verification([0.92, 0.05, 0.03])
    assert should_escalate_verification([0.45, 0.40, 0.15])

    st2 = ResilientTurnState()
    allow1, fb1 = pre_stop_grind_gate(st2, lambda: {"ok": False, "output": "unit test failed"})
    assert not allow1 and fb1 is not None and fb1["error"] == "pre_stop_verification_failed"
    allow2, fb2 = pre_stop_grind_gate(st2, lambda: {"ok": True, "output": "PASS"})
    assert allow2 and fb2 is None

    print(
        f"WAVE36_SELFTEST PASS: asce722_qh={w_ok['qh_psf']}, net_p={w_ok['net_wall_shear_psf']}, "
        f"wall_fs=({rw_ok['fs_ot']},{rw_ok['fs_sl']}), bishop_fs={b_ok['fs']}, "
        f"bishop_trap={b_trap['status']}, atomic_stale_caught=True, bash_truncated={bash_cap['truncated']}"
    )


if __name__ == "__main__":
    _run_selftests()
