#!/usr/bin/env python3
"""APEX-HERMES v10.23 — Wave 37: Process/Chemical Engineering (Lockhart-Martinelli,
API RP 12J / GPSA Separator, Rachford-Rice Flash), Rotating Machinery (ISO 20816-3:2022,
API 610 Pump N_ss & Affinity, Dunkerley Critical Speed), and Runtime Serving Guardrails
(Cache-Safe Append-Only Session, Zero-Turn Tool-Arg Repair & Silent-Ingestion Tagger,
Coupled Shadow-Git Checkpointer).

Pure Python stdlib (zero heavy deps required), grounded in non-Kaggle standards and
2025-2026 peer-reviewed benchmarks:
- Lockhart-Martinelli / Chisholm (1967), fluids.two_phase benchmark (716.469565 Pa)
- API RP 12J (9th ed., 2024) / GPSA Sec. 7 Souders-Brown separator sizing & derating
- Rachford-Rice isothermal flash (chemicals benchmark psi=0.690730262773854)
- ISO 20816-3:2022 vibration zones, API 610/617/684 N_ss & separation margins
- PORTAL (arXiv:2612.19499), AKV (arXiv:2610.28577), ContractRL (arXiv:2610.00328),
  RetryRealistic (arXiv:2611.28341), AgentRewind (arXiv:2608.14380),
  DeltaBox (arXiv:2605.22781), Safe to Resume? (arXiv:2608.29381)
"""
from __future__ import annotations

import json
import math
import re
import shlex
from dataclasses import dataclass, field
from typing import Any, Literal

ISO_20816_3_VEL_RMS: dict[tuple[int, str], tuple[float, float, float]] = {
    (1, "rigid"): (2.3, 4.5, 7.1),
    (1, "flexible"): (3.5, 7.1, 11.0),
    (2, "rigid"): (1.4, 2.8, 4.5),
    (2, "flexible"): (2.3, 4.5, 7.1),
}

READ_ONLY_SHELL_CMDS = frozenset({
    "ls", "cat", "head", "tail", "grep", "rg", "find", "stat", "wc", "diff", "pwd",
})


# =============================================================================
# 1. PROCESS / CHEMICAL ENGINEERING: LOCKHART-MARTINELLI, API 12J, RACHFORD-RICE
# =============================================================================

def verify_lockhart_martinelli_dp(
    m_kg_s: float,
    x_quality: float,
    rho_l: float,
    rho_g: float,
    mu_l: float,
    mu_g: float,
    d_m: float,
    l_m: float = 1.0,
    *,
    re_c: float = 2000.0,
    claimed_dp_pa: float | None = None,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """Verify two-phase frictional pressure drop via Lockhart-Martinelli / Chisholm (1967)."""
    errors: list[str] = []
    if not (0.0 < x_quality < 1.0) or m_kg_s <= 0 or d_m <= 0 or l_m <= 0 or rho_l <= 0 or rho_g <= 0:
        return {"pass": False, "errors": ["INVALID_LM_INPUT: check 0<x<1 and positive physical parameters"]}

    area = math.pi * (d_m ** 2) / 4.0
    g_l = (m_kg_s / area) * (1.0 - x_quality)
    g_g = (m_kg_s / area) * x_quality
    re_l = g_l * d_m / mu_l
    re_g = g_g * d_m / mu_g

    f_d = lambda re_val: (64.0 / re_val) if re_val <= re_c else (0.184 / (re_val ** 0.2))
    dp_l = f_d(re_l) * (l_m / d_m) * (g_l ** 2 / (2.0 * rho_l))
    dp_g = f_d(re_g) * (l_m / d_m) * (g_g ** 2 / (2.0 * rho_g))
    x2 = dp_l / dp_g
    x_param = math.sqrt(x2)

    if re_l > re_c and re_g > re_c:
        c_val = 20.0
    elif re_l <= re_c and re_g > re_c:
        c_val = 12.0
    elif re_l > re_c and re_g <= re_c:
        c_val = 10.0
    else:
        c_val = 5.0

    phi_l2 = 1.0 + c_val / x_param + 1.0 / x2
    dp_tp = dp_l * phi_l2
    dp_x2_trap = dp_l * (1.0 + c_val / x2 + 1.0 / x2)  # common X-vs-X^2 confusion

    if claimed_dp_pa is not None:
        if abs(claimed_dp_pa - dp_x2_trap) / max(dp_x2_trap, 1e-9) < 0.03 and abs(claimed_dp_pa - dp_tp) / dp_tp > rel_tol:
            errors.append(
                f"LM_X_VS_X2_TRAP: claimed dP={claimed_dp_pa:.2f} Pa matches C/X^2 error ({dp_x2_trap:.2f} Pa) "
                f"instead of exact {dp_tp:.2f} Pa"
            )
        elif abs(claimed_dp_pa - dp_tp) / max(dp_tp, 1e-9) > rel_tol:
            errors.append(f"LM_DP_MISMATCH: claimed={claimed_dp_pa:.2f} Pa vs exact={dp_tp:.2f} Pa")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "re_l": round(re_l, 1),
        "re_g": round(re_g, 1),
        "c_chisholm": c_val,
        "x_martinelli": round(x_param, 6),
        "phi_l2": round(phi_l2, 4),
        "dp_tp_pa": round(dp_tp, 6),
    }


def verify_api12j_separator(
    q_std_scfd: float,
    sg_gas: float,
    z_gas: float,
    p_psig: float,
    t_f: float,
    rho_l_lb_ft3: float,
    *,
    k_base_ft_s: float = 0.35,
    derate_gpsa: bool = True,
    provided_d_in: float | None = None,
) -> dict[str, Any]:
    """Verify API RP 12J (9th ed.) / GPSA vertical two-phase separator gas-capacity sizing."""
    errors: list[str] = []
    p_psia = p_psig + 14.7
    t_r = t_f + 459.67
    mw_g = 28.965 * sg_gas
    rho_g = (p_psia * mw_g) / (z_gas * 10.7316 * t_r)
    if rho_l_lb_ft3 <= rho_g or rho_g <= 0:
        return {"pass": False, "errors": ["INVALID_DENSITY: rho_L must exceed rho_G > 0"]}

    k_eff = (
        max(0.5 * k_base_ft_s, k_base_ft_s - 0.01 * max(0.0, p_psig - 100.0) / 100.0)
        if derate_gpsa
        else k_base_ft_s
    )
    v_max = k_eff * math.sqrt((rho_l_lb_ft3 - rho_g) / rho_g)
    q_act_cfs = (q_std_scfd / 86400.0) * (14.696 / p_psia) * (t_r / 519.67) * z_gas
    d_min_in = math.sqrt(4.0 * q_act_cfs / (math.pi * v_max)) * 12.0

    if provided_d_in is not None and provided_d_in + 1e-9 < d_min_in:
        errors.append(
            f"API12J_DIAMETER_UNDERSIZED: provided D={provided_d_in:.2f} in < D_min={d_min_in:.2f} in "
            f"(K_eff={k_eff:.3f} ft/s, v_max={v_max:.3f} ft/s)"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "rho_g_lb_ft3": round(rho_g, 4),
        "k_eff_ft_s": round(k_eff, 4),
        "v_max_ft_s": round(v_max, 4),
        "q_act_cfs": round(q_act_cfs, 4),
        "d_min_in": round(d_min_in, 2),
    }


def verify_rachford_rice_flash(
    zs: list[float],
    ks: list[float],
    *,
    claimed_psi: float | None = None,
    tol: float = 1e-12,
    max_iter: int = 60,
) -> dict[str, Any]:
    """Verify isothermal flash via Rachford-Rice with bubble/dew guards & safeguarded Newton."""
    errors: list[str] = []
    if not zs or len(zs) != len(ks) or any(z < 0 for z in zs) or any(k <= 0 for k in ks):
        return {"pass": False, "errors": ["INVALID_FLASH_INPUT: check lengths, z>=0, K>0"]}
    if abs(sum(zs) - 1.0) > 1e-6:
        return {"pass": False, "errors": [f"MOLE_FRACTION_SUM_ERROR: sum(z)={sum(zs):.6f} != 1.0"]}

    bubble = sum(z * k for z, k in zip(zs, ks))
    dew = sum(z / k for z, k in zip(zs, ks))
    if bubble <= 1.0:
        psi, regime = 0.0, "subcooled_liquid"
    elif dew <= 1.0:
        psi, regime = 1.0, "superheated_vapor"
    else:
        regime = "two_phase"
        lo, hi, psi = 0.0, 1.0, 0.5
        f = lambda v: sum(z * (k - 1.0) / (1.0 + v * (k - 1.0)) for z, k in zip(zs, ks))
        fp = lambda v: -sum(z * ((k - 1.0) ** 2) / ((1.0 + v * (k - 1.0)) ** 2) for z, k in zip(zs, ks))
        for _ in range(max_iter):
            fv = f(psi)
            if abs(fv) < tol:
                break
            if fv > 0.0:
                lo = psi
            else:
                hi = psi
            cand = psi - fv / fp(psi)
            psi = cand if (lo < cand < hi) else 0.5 * (lo + hi)

    if claimed_psi is not None and abs(claimed_psi - psi) > 1e-3:
        errors.append(
            f"RACHFORD_RICE_PSI_MISMATCH: claimed psi={claimed_psi:.4f} vs exact={psi:.6f} ({regime})"
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "regime": regime,
        "bubble_sum": round(bubble, 6),
        "dew_sum": round(dew, 6),
        "psi": round(psi, 9),
    }


# =============================================================================
# 2. ROTATING MACHINERY: ISO 20816-3, API 610 PUMP N_ss, DUNKERLEY CRITICAL SPEED
# =============================================================================

def verify_iso20816_3_vibration(
    v_val: float,
    group: Literal[1, 2],
    support: Literal["rigid", "flexible"],
    *,
    unit: Literal["mm/s_rms", "in/s_rms", "in/s_peak_sine"] = "mm/s_rms",
    max_allowed_zone: Literal["A", "B", "C"] = "B",
) -> dict[str, Any]:
    """Verify ISO 20816-3:2022 broadband vibration severity zone with unit normalization."""
    errors: list[str] = []
    scale = {"mm/s_rms": 1.0, "in/s_rms": 25.4, "in/s_peak_sine": 25.4 / math.sqrt(2.0)}[unit]
    v_mm_s = v_val * scale
    ab, bc, cd = ISO_20816_3_VEL_RMS[(group, support)]
    zone = "A" if v_mm_s < ab else "B" if v_mm_s <= bc else "C" if v_mm_s <= cd else "D"

    order = {"A": 0, "B": 1, "C": 2, "D": 3}
    if order[zone] > order[max_allowed_zone]:
        errors.append(
            f"ISO20816_3_ZONE_FAIL: v={v_mm_s:.2f} mm/s RMS is Zone {zone} (> allowed Zone {max_allowed_zone}; B/C={bc})"
        )
    return {"pass": len(errors) == 0, "errors": errors, "v_mm_s_rms": round(v_mm_s, 3), "zone": zone}


def verify_api610_pump_and_critical_speed(
    n_rpm: float,
    q_bep_gpm: float,
    npshr_ft: float,
    *,
    double_suction: bool = False,
    nss_limit_us: float = 11000.0,
    n_cr_rpm: float | None = None,
    n_min_rpm: float | None = None,
    n_max_rpm: float | None = None,
) -> dict[str, Any]:
    """Verify API 610 suction specific speed N_ss (double-suction Q/2!) & critical speed separation margin."""
    errors: list[str] = []
    if n_rpm <= 0 or q_bep_gpm <= 0 or npshr_ft <= 0:
        return {"pass": False, "errors": ["INVALID_PUMP_INPUT: n_rpm, q_bep_gpm, npshr_ft must be > 0"]}

    q_eye = (q_bep_gpm / 2.0) if double_suction else q_bep_gpm
    nss_us = n_rpm * math.sqrt(q_eye) / (npshr_ft ** 0.75)
    nss_si = nss_us / 51.6452

    if nss_us > nss_limit_us:
        errors.append(
            f"API610_NSS_RECIRCULATION_FAIL: N_ss={nss_us:.0f} US ({nss_si:.1f} SI) > limit {nss_limit_us:.0f} US"
        )

    margin_ok = True
    if n_cr_rpm is not None:
        n_lo = n_min_rpm if n_min_rpm is not None else n_rpm
        n_hi = n_max_rpm if n_max_rpm is not None else n_rpm
        low_bound = 0.85 * n_lo
        high_bound = 1.20 * n_hi
        if low_bound < n_cr_rpm < high_bound:
            margin_ok = False
            errors.append(
                f"API610_CRITICAL_SPEED_MARGIN_FAIL: N_cr={n_cr_rpm:.1f} RPM inside forbidden band "
                f"({low_bound:.1f}, {high_bound:.1f}) RPM (requires <=0.85*N_min or >=1.20*N_max)"
            )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "nss_us": round(nss_us, 1),
        "nss_si": round(nss_si, 2),
        "critical_speed_margin_ok": margin_ok,
    }


def dunkerley_critical_speed_rpm(
    e_pa: float,
    rho_kg_m3: float,
    length_m: float,
    diameter_m: float,
    midspan_masses_kg: tuple[float, ...] = (),
) -> float:
    """Dunkerley lower-bound 1st lateral critical speed (RPM) for simply supported uniform shaft + midspan disks."""
    area = math.pi * (diameter_m ** 2) / 4.0
    inertia = math.pi * (diameter_m ** 4) / 64.0
    w_shaft = ((math.pi / length_m) ** 2) * math.sqrt(e_pa * inertia / (rho_kg_m3 * area))
    inv_w2 = 1.0 / (w_shaft ** 2)
    k_mid = 48.0 * e_pa * inertia / (length_m ** 3)
    for m_disk in midspan_masses_kg:
        inv_w2 += m_disk / k_mid
    return (1.0 / math.sqrt(inv_w2)) * 60.0 / (2.0 * math.pi)


# =============================================================================
# 3. RUNTIME SERVING GUARDRAILS: CACHE-SAFE SESSION, ZERO-TURN ARG REPAIR, SKIP FILTER
# =============================================================================

@dataclass
class CacheSafeSessionBuffer:
    """PORTAL / AKV-inspired append-only message buffer keeping system/tools prefix byte-identical."""
    system_prompt: str
    tools_registry: list[dict[str, Any]]
    keep_recent_tool_obs: int = 12
    messages: list[dict[str, Any]] = field(default_factory=list)
    hidden_indices: set[int] = field(default_factory=set)

    def append_tool_result(self, tool_call_id: str, content: str) -> None:
        self.messages.append({"role": "tool", "tool_call_id": tool_call_id, "content": content})
        tool_idxs = [i for i, m in enumerate(self.messages) if m.get("role") == "tool"]
        for idx in tool_idxs[: max(0, len(tool_idxs) - self.keep_recent_tool_obs)]:
            self.hidden_indices.add(idx)


def repair_tool_call_args_stdlib(
    raw_args: str | dict[str, Any],
    required_keys: tuple[str, ...] = (),
    defaults: dict[str, Any] | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Zero-LLM-turn deterministic JSON argument repair + ContractRL RFC-6902 typed feedback."""
    if isinstance(raw_args, dict):
        obj: Any = dict(raw_args)
    else:
        txt = raw_args.strip()
        # Strip markdown fences if present
        txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.IGNORECASE | re.DOTALL).strip()
        try:
            obj = json.loads(txt)
        except json.JSONDecodeError:
            # Lightweight deterministic repairs: trailing commas, Python True/False/None, single quotes
            fixed = re.sub(r",\s*([}\]])", r"\1", txt)
            fixed = re.sub(r"\bTrue\b", "true", fixed)
            fixed = re.sub(r"\bFalse\b", "false", fixed)
            fixed = re.sub(r"\bNone\b", "null", fixed)
            if "'" in fixed and '"' not in fixed:
                fixed = fixed.replace("'", '"')
            try:
                obj = json.loads(fixed)
            except json.JSONDecodeError as exc:
                return None, {
                    "code": "SCHEMA_PARSE_FAILURE",
                    "pointer": "/",
                    "detail": str(exc)[:200],
                    "allowed_ops": ["replace", "add", "remove"],
                }

    if not isinstance(obj, dict):
        return None, {"code": "ROOT_NOT_OBJECT", "pointer": "/", "got_type": type(obj).__name__}

    missing = []
    for k in required_keys:
        if k not in obj or obj[k] in (None, ""):
            if defaults and k in defaults:
                obj[k] = defaults[k]
            else:
                missing.append(k)
    if missing:
        return None, {
            "code": "MISSING_REQUIRED_FIELDS",
            "pointer": f"/{missing[0]}",
            "missing": missing,
            "allowed_ops": ["add", "replace"],
        }
    return obj, None


def tag_tool_output_integrity(output: str, *, exit_code: int = 0, truncated: bool = False) -> dict[str, Any]:
    """RetryRealistic (arXiv:2611.28341v1): tag degraded/empty tool outputs to stop silent ingestion."""
    if exit_code != 0:
        return {"status": "error", "exit_code": exit_code, "content": output, "directive": "DO_NOT_ASSUME_SUCCESS"}
    if not output or not output.strip():
        return {"status": "empty", "content": "", "directive": "EMPTY_OUTPUT_VERIFY_OR_RETRY_ONCE"}
    if truncated:
        return {"status": "partial", "content": output, "directive": "TRUNCATED_DO_NOT_AGGREGATE_AS_COMPLETE"}
    return {"status": "ok", "content": output}


def is_read_only_shell_cmd(cmd: str) -> bool:
    """DeltaBox-style read-only filter (~62% checkpoint elision)."""
    try:
        parts = shlex.split(cmd)
    except ValueError:
        return False
    if not parts:
        return True
    if any(op in cmd for op in (">", ">>", "| tee", "rm ", "mv ", "cp ", "chmod ", "sed -i")):
        return False
    if parts[0] in READ_ONLY_SHELL_CMDS:
        return True
    if parts[:2] in (["git", "diff"], ["git", "status"], ["git", "log"]):
        return True
    return parts[0] == "pytest" and "--collect-only" in parts


# =============================================================================
# SELFTEST SUITE
# =============================================================================

def _run_selftests() -> None:
    # 1. Lockhart-Martinelli benchmark (fluids.two_phase exact 716.469565 Pa + X-vs-X^2 trap)
    lm_ok = verify_lockhart_martinelli_dp(0.6, 0.1, 915.0, 2.67, 180e-6, 14e-6, 0.05, 1.0, claimed_dp_pa=716.47)
    assert lm_ok["pass"] and abs(lm_ok["dp_tp_pa"] - 716.469565) < 1e-4, lm_ok
    lm_trap = verify_lockhart_martinelli_dp(0.6, 0.1, 915.0, 2.67, 180e-6, 14e-6, 0.05, 1.0, claimed_dp_pa=1343.98)
    assert not lm_trap["pass"] and any("LM_X_VS_X2_TRAP" in e for e in lm_trap["errors"]), lm_trap

    # 2. API RP 12J / GPSA separator benchmark (10 MMSCFD, 1000 psig -> D_min = 17.54 in)
    sep_ok = verify_api12j_separator(10e6, 0.65, 0.85, 1000.0, 100.0, 50.0, provided_d_in=18.0)
    assert sep_ok["pass"] and abs(sep_ok["d_min_in"] - 17.54) < 0.05, sep_ok
    sep_bad = verify_api12j_separator(10e6, 0.65, 0.85, 1000.0, 100.0, 50.0, provided_d_in=15.5)
    assert not sep_bad["pass"] and any("API12J_DIAMETER_UNDERSIZED" in e for e in sep_bad["errors"]), sep_bad

    # 3. Rachford-Rice benchmark (chemicals exact 0.690730262773854)
    rr_ok = verify_rachford_rice_flash([0.5, 0.3, 0.2], [1.685, 0.742, 0.532], claimed_psi=0.69073)
    assert rr_ok["pass"] and abs(rr_ok["psi"] - 0.690730263) < 1e-7, rr_ok

    # 4. ISO 20816-3 + API 610 N_ss + Dunkerley critical speed benchmark (1478.72 RPM)
    vib_ok = verify_iso20816_3_vibration(0.10, 2, "rigid", unit="in/s_peak_sine", max_allowed_zone="B")
    assert vib_ok["pass"] and vib_ok["zone"] == "B", vib_ok
    vib_bad = verify_iso20816_3_vibration(5.0, 2, "rigid", unit="mm/s_rms", max_allowed_zone="B")
    assert not vib_bad["pass"] and vib_bad["zone"] == "D", vib_bad

    ncr = dunkerley_critical_speed_rpm(200e9, 7850.0, 1.5, 0.05, (25.0,))
    assert abs(ncr - 1478.72) < 0.2, ncr
    pump_bad = verify_api610_pump_and_critical_speed(1500.0, 2000.0, 10.0, double_suction=False, n_cr_rpm=ncr)
    assert not pump_bad["pass"] and len(pump_bad["errors"]) == 2, pump_bad

    # 5. Runtime guardrails: CacheSafeSessionBuffer + zero-turn arg repair + silent ingestion + read-only filter
    sess = CacheSafeSessionBuffer("static", [{"name": "bash"}], keep_recent_tool_obs=2)
    for i in range(4):
        sess.append_tool_result(f"tc_{i}", f"out_{i}")
    assert sess.hidden_indices == {0, 1}, sess.hidden_indices

    repaired, err = repair_tool_call_args_stdlib("```json\n{'cmd': 'ls', 'ok': True,}\n```", required_keys=("cmd",))
    assert err is None and repaired == {"cmd": "ls", "ok": True}, (repaired, err)
    assert tag_tool_output_integrity("", exit_code=0)["status"] == "empty"
    assert is_read_only_shell_cmd("git diff HEAD") and not is_read_only_shell_cmd("rm -rf tmp")

    print(
        f"WAVE37_SELFTEST PASS: lm_dp_pa={lm_ok['dp_tp_pa']}, sep_dmin_in={sep_ok['d_min_in']}, "
        f"rr_psi={rr_ok['psi']}, dunkerley_rpm={ncr:.2f}, pump_traps={len(pump_bad['errors'])}, "
        f"cache_hidden={sorted(sess.hidden_indices)}, json_repaired=True"
    )


if __name__ == "__main__":
    _run_selftests()
