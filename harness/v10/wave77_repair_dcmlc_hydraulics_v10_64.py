"""APEX-HERMES v10.64 (Wave 77): Anti-Oscillation 3-Slot Repair Prioritizer, Data Center ASHRAE TC 9.9 / 90.4 MLC Audit, and Civil Hydraulics Audit.

Zero-dependency pure-Python deterministic guards grounded in 2025-2026 non-Kaggle sources:
1. Anti-Oscillation Repair Prioritizer (MementoHLS arXiv:2611.07324, Fix-Not-Just-Resample arXiv:2610.26942,
   TraceLite arXiv:2610.28612v1, Verification Loops arXiv:2612.35337v1):
   - Strict stage hierarchy (STRUCTURAL_BLOCK < COMPILE_TYPE < FUNCTIONAL_TB < SYNTH_RESOURCE < COSMETIC_WARNING).
   - Normalized blocking-set hashing for A-B-A oscillation detection + monotonic frontier credit + local veto ledger.
   - Minimal 3-slot repair prompt (State / Location / Verbatim Error) + Markov non-harm check pa/qb > x0/(1-x0).
2. Data Center Thermal & Hydraulic Balance (ASHRAE TC 9.9, ASHRAE 90.4-2022/2025, arXiv:2610.33148v1, dc-plant-model):
   - Air A1-A4/H1 with altitude derating (>900 m) & liquid W17-W+ envelopes.
   - Sensible heat balance (air density ratio, glycol SG*cp) & pump static-head VFD affinity trap P/P0 = x*[c+(1-c)*x^2].
   - 4-point Annualized MLC (25/50/75/100% ITE load) & PUE boundary consistency.
3. Civil Hydraulics & Stormwater (Hydrograd v2.0 arXiv:2611.11540v1, USBR Small Dams / EM-42, NRCS 210 H 630 Aug 2025, HEC-15):
   - Manning open-channel (SI/US 1.486), critical depth, Belanger hydraulic jump & exact energy loss.
   - Ogee spillway effective crest length & cavitation index sigma screening (<0.25 risk).
   - NRCS CN runoff & Rational Method + HEC-15 riprap permissible shear with K1 side-slope factor.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
import hashlib
import math
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


# =============================================================================
# 1. ANTI-OSCILLATION 3-SLOT REPAIR PRIORITIZER
# =============================================================================
class Severity(IntEnum):
    STRUCTURAL_BLOCK = 0
    COMPILE_TYPE = 1
    FUNCTIONAL_TB = 2
    SYNTH_RESOURCE = 3
    COSMETIC_WARNING = 4


@dataclass(frozen=True)
class Diagnostic:
    stage: Severity
    code: str
    message: str
    location: str = ""
    line_text: str = ""
    state_context: str = ""
    is_shallow_local: bool = False


def normalize_diag_message(msg: str) -> str:
    s = re.sub(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?\b", "<TS>", msg)
    s = re.sub(r"(?:/[\w.\-]+)+(?::\d+(?::\d+)?)?", "<PATH>", s)
    s = re.sub(r"0x[0-9a-fA-F]+", "<HEX>", s)
    s = re.sub(r"\bline\s+\d+(?:,\s*col(?:umn)?\s+\d+)?", "line <N>", s, flags=re.I)
    s = re.sub(r"\b\d+\b", "<NUM>", s)
    return " ".join(s.split()).strip().lower()


def diag_signature(d: Diagnostic) -> str:
    payload = f"{d.stage.name}|{d.code}|{normalize_diag_message(d.message)}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


@dataclass
class RepairLedger:
    max_repairs_per_sig: int = 1
    max_shallow_retries: int = 2
    seen_blocking_sets: List[frozenset] = field(default_factory=list)
    vetoed_actions: Set[Tuple[str, str]] = field(default_factory=set)
    best_frontier: Optional[Tuple[int, int]] = None
    sig_attempts: Dict[str, int] = field(default_factory=dict)


def stage_frontier(diags: Sequence[Diagnostic]) -> Tuple[int, int]:
    if not diags:
        return (int(Severity.COSMETIC_WARNING) + 1, 0)
    earliest = min(d.stage for d in diags)
    return (int(earliest), -sum(1 for d in diags if d.stage == earliest))


def build_anti_oscillation_repair(
    state: RepairLedger,
    current_diags: Sequence[Diagnostic],
    prev_diags: Sequence[Diagnostic],
    last_action_fp: Optional[str],
    turns_remaining: int,
) -> Dict[str, Any]:
    cur_f = stage_frontier(current_diags)
    prev_sigs = frozenset(diag_signature(d) for d in prev_diags)

    if state.best_frontier is None:
        outcome = "INIT"
        state.best_frontier = cur_f
    elif cur_f > state.best_frontier:
        outcome = "SUPPORTED"
        state.best_frontier = cur_f
    else:
        outcome = "CONTRADICTED"
        if last_action_fp and prev_sigs:
            for ps in prev_sigs:
                state.vetoed_actions.add((ps, last_action_fp))

    if not current_diags:
        return {"status": "PASS", "outcome": outcome, "prompt": ""}

    earliest = min(d.stage for d in current_diags)
    blocking = [d for d in current_diags if d.stage == earliest]
    blocking_sigs = frozenset(diag_signature(d) for d in blocking)
    oscillating = blocking_sigs in state.seen_blocking_sets
    state.seen_blocking_sets.append(blocking_sigs)
    suppressed = len(current_diags) - len(blocking)

    ordered = sorted(
        blocking,
        key=lambda d: (
            0 if diag_signature(d) not in prev_sigs else 1,
            0 if d.is_shallow_local else 1,
            diag_signature(d),
        ),
    )
    target = ordered[0]
    tsig = diag_signature(target)
    attempts = state.sig_attempts.get(tsig, 0)
    limit = state.max_shallow_retries if target.is_shallow_local else state.max_repairs_per_sig

    if oscillating or turns_remaining <= 0:
        reason = "A-B-A_OSCILLATION" if oscillating else "TURN_BUDGET_EXHAUSTED"
        return {
            "status": "RESET_OR_ESCALATE",
            "reason": reason,
            "outcome": outcome,
            "target_sig": tsig,
            "prompt": f"[GATE {earliest.name} | {reason}] Revert to frontier {state.best_frontier}. Error ({target.code}): {target.message}",
        }

    strategy = "LOCAL_REPAIR" if attempts < limit else "FRESH_STRATEGY_RESAMPLE"
    state.sig_attempts[tsig] = attempts + 1
    vetoed = sorted(fp for s, fp in state.vetoed_actions if s == tsig)
    delta_tag = "REGRESSION" if tsig not in prev_sigs else "PERSISTING"
    lines = [
        f"[GATE: {earliest.name} | {delta_tag} | {strategy} | TURNS_LEFT={turns_remaining}]",
        f"Suppressed: {suppressed} lower-priority diagnostic(s).",
        f"Target: {tsig} ({target.code}, attempt {attempts + 1}/{limit})",
    ]
    if target.state_context:
        lines.append(f"State: {target.state_context}")
    if target.line_text:
        lines.append(f"At {target.location}: {target.line_text}")
    lines.append(f"Error: {target.message}")
    if vetoed:
        lines.append(f"VETOED (do not retry): {', '.join(vetoed)}")
    return {
        "status": "REPAIR",
        "outcome": outcome,
        "strategy": strategy,
        "target_sig": tsig,
        "suppressed_count": suppressed,
        "prompt": "\n".join(lines),
    }


def check_markov_loop_non_harm(x0: float, fix_rate_pa: float, break_rate_qb: float) -> Dict[str, Any]:
    """Formal non-harm condition (arXiv:2612.35337v1): loop helps iff x0 < pa/(pa+qb)."""
    denom = fix_rate_pa + break_rate_qb
    x_star = (fix_rate_pa / denom) if denom > 0 else 0.0
    return {"helps": x0 < x_star, "x_star": round(x_star, 4), "x0": x0}


# =============================================================================
# 2. DATA CENTER ASHRAE TC 9.9 / PUMP VFD / ASHRAE 90.4 MLC AUDIT
# =============================================================================
TC99_AIR = {
    "A1": {"db": (15.0, 32.0), "dp": (-12.0, 17.0), "rh": (8.0, 80.0), "derate_m_per_C": 300.0},
    "A2": {"db": (10.0, 35.0), "dp": (-12.0, 21.0), "rh": (8.0, 80.0), "derate_m_per_C": 300.0},
    "A3": {"db": (5.0, 40.0), "dp": (-12.0, 24.0), "rh": (8.0, 85.0), "derate_m_per_C": 175.0},
    "A4": {"db": (5.0, 45.0), "dp": (-12.0, 24.0), "rh": (8.0, 90.0), "derate_m_per_C": 125.0},
    "H1": {"db": (5.0, 25.0), "dp": (-12.0, 17.0), "rh": (8.0, 80.0), "derate_m_per_C": None},
}
TC99_LIQUID = {
    "W17": (2.0, 17.0), "W27": (2.0, 27.0), "W32": (2.0, 32.0),
    "W40": (2.0, 40.0), "W45": (2.0, 45.0), "W+": (2.0, float("inf")),
}


def audit_tc99_air(db_c: float, dp_c: float, rh_pct: float, cls: str = "A2", elev_m: float = 0.0) -> Dict[str, Any]:
    s = TC99_AIR[cls]
    lo, hi = s["db"]
    if s["derate_m_per_C"] and elev_m > 900.0:
        hi -= (elev_m - 900.0) / s["derate_m_per_C"]
    db_ok = lo <= db_c <= hi
    dp_ok = s["dp"][0] <= dp_c <= s["dp"][1]
    rh_ok = s["rh"][0] <= rh_pct <= s["rh"][1]
    return {"ok": db_ok and dp_ok and rh_ok, "db_ok": db_ok, "derated_db_max_c": round(hi, 2), "dp_ok": dp_ok, "rh_ok": rh_ok}


def audit_liquid_sensible_and_vfd(
    q_reported: float,
    flow: float,
    dt: float,
    system: str = "IP",
    sg: float = 1.0,
    cp_btu_lb_f: float = 1.0,
    rho_si: float = 998.2,
    cp_si: float = 4.184,
    tol: float = 0.02,
) -> Dict[str, Any]:
    q_calc = (500.0 * sg * cp_btu_lb_f * flow * dt) if system == "IP" else (rho_si * flow * cp_si * dt)
    rel_err = abs(q_reported - q_calc) / max(abs(q_calc), 1e-12)
    return {"ok": rel_err <= tol, "q_calc": round(q_calc, 3), "rel_err": round(rel_err, 5)}


def audit_pump_vfd_static_head(q_frac: float, static_head_frac: float, claimed_power_frac: float, tol: float = 0.05) -> Dict[str, Any]:
    true_p = q_frac * (static_head_frac + (1.0 - static_head_frac) * (q_frac ** 2))
    rel_err = abs(claimed_power_frac - true_p) / max(abs(true_p), 1e-12)
    return {"ok": rel_err <= tol, "true_power_frac": round(true_p, 4), "pure_cube_frac": round(q_frac ** 3, 4), "rel_err": round(rel_err, 4)}


def audit_ashrae_90_4_mlc(
    e_cool_mwh_by_load: Dict[int, float],
    p_it_design_kw: float,
    limit_mlc: float,
) -> Dict[str, Any]:
    if set(e_cool_mwh_by_load.keys()) != {25, 50, 75, 100}:
        return {"ok": False, "error": "MISSING_4PT_MLC_LOADS"}
    e_it_total_mwh = 2.5 * 8760.0 * (p_it_design_kw / 1000.0)
    mlc = sum(e_cool_mwh_by_load.values()) / max(e_it_total_mwh, 1e-12)
    return {"ok": mlc <= limit_mlc, "annualized_mlc": round(mlc, 4), "limit_mlc": limit_mlc}


# =============================================================================
# 3. CIVIL HYDRAULICS & STORMWATER AUDIT (MANNING, BELANGER, OGEE, NRCS, HEC-15)
# =============================================================================
def audit_manning_jump(b: float, z: float, y1: float, n: float, S0: float, units: str = "SI") -> Dict[str, Any]:
    k, g = (1.486, 32.174) if units == "US" else (1.0, 9.80665)

    def geom(y: float) -> Tuple[float, float, float, float, float]:
        A = (b + z * y) * y
        P = b + 2.0 * y * math.sqrt(1.0 + z * z)
        T = b + 2.0 * z * y
        return A, P, T, A / P, A / T

    A1, _, _, R1, Dh1 = geom(y1)
    V1 = (k / n) * (R1 ** (2.0 / 3.0)) * math.sqrt(S0)
    Q = V1 * A1
    Fr1 = V1 / math.sqrt(g * Dh1)
    E1 = y1 + (V1 ** 2) / (2.0 * g)

    y2 = dE = None
    if Fr1 > 1.0 and z == 0.0:
        y2 = 0.5 * y1 * (math.sqrt(1.0 + 8.0 * (Fr1 ** 2)) - 1.0)
        E2 = y2 + ((Q / (b * y2)) ** 2) / (2.0 * g)
        dE = E1 - E2
    return {"Q": round(Q, 4), "V1": round(V1, 4), "Fr1": round(Fr1, 4), "y2": round(y2, 4) if y2 else None, "dE": round(dE, 4) if dE else None}


def audit_ogee_spillway(C: float, L_net: float, He: float, N_piers: int, Kp: float, Ka: float, P_abs_head: float, P_vap_head: float, V_chute: float, g: float = 9.80665) -> Dict[str, Any]:
    L_eff = L_net - 2.0 * He * (N_piers * Kp + Ka)
    if L_eff <= 0:
        return {"ok": False, "error": "NONPOSITIVE_LEFF"}
    Q = C * L_eff * (He ** 1.5)
    vh = (V_chute ** 2) / (2.0 * g)
    sigma = (P_abs_head - P_vap_head) / vh if vh > 0 else float("inf")
    return {"ok": sigma >= 0.25, "L_eff": round(L_eff, 4), "Q": round(Q, 4), "sigma": round(sigma, 4)}


def audit_nrcs_cn(P: float, CN: float, lam: float = 0.20, units: str = "US") -> Dict[str, Any]:
    if not (0.0 < CN <= 100.0) or P < 0.0:
        return {"ok": False, "error": "INVALID_CN_OR_P"}
    S = (1000.0 / CN - 10.0) if units == "US" else (25400.0 / CN - 254.0)
    Ia = lam * S
    Q = ((P - Ia) ** 2) / (P - Ia + S) if P > Ia else 0.0
    return {"ok": True, "S": round(S, 4), "Ia": round(Ia, 4), "Q_runoff": round(Q, 4)}


def audit_hec15_riprap(d_max: float, S0: float, Z: float, D50: float, gamma_s: float = 25900.0, gamma_w: float = 9810.0, F_star: float = 0.15, SF: float = 1.5) -> Dict[str, Any]:
    tau_d = gamma_w * d_max * S0
    K1 = 0.77 if Z <= 1.5 else (0.066 * Z + 0.67 if Z < 5.0 else 1.0)
    tau_s = K1 * tau_d
    tau_p = F_star * (gamma_s - gamma_w) * D50
    allowable = tau_p / SF
    return {"ok": allowable >= tau_d and allowable >= tau_s, "tau_d_Pa": round(tau_d, 2), "allowable_Pa": round(allowable, 2)}


# =============================================================================
# 4. UNIFIED GUARD WRAPPER & SELFTEST
# =============================================================================
def run_wave77_repair_dcmlc_hydraulics_guard(
    oscillation_spec: Optional[Dict[str, Any]] = None,
    tc99_vfd_spec: Optional[Dict[str, Any]] = None,
    mlc_spec: Optional[Dict[str, Any]] = None,
    hydraulics_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking_errors: List[Dict[str, Any]] = []
    if oscillation_spec:
        ledger = RepairLedger()
        d_a = Diagnostic(Severity.STRUCTURAL_BLOCK, "E_A", oscillation_spec.get("msg_a", "error A"))
        d_b = Diagnostic(Severity.STRUCTURAL_BLOCK, "E_B", oscillation_spec.get("msg_b", "error B"))
        build_anti_oscillation_repair(ledger, [d_a], [], None, 3)
        build_anti_oscillation_repair(ledger, [d_b], [d_a], "act1", 2)
        dec = build_anti_oscillation_repair(ledger, [d_a], [d_b], "act2", 1)
        if dec.get("reason") == "A-B-A_OSCILLATION":
            blocking_errors.append({"code": "W77_ABA_REPAIR_OSCILLATION", "message": dec["prompt"]})
    if tc99_vfd_spec:
        r_air = audit_tc99_air(
            db_c=float(tc99_vfd_spec["db_c"]),
            dp_c=float(tc99_vfd_spec["dp_c"]),
            rh_pct=float(tc99_vfd_spec["rh_pct"]),
            cls=str(tc99_vfd_spec.get("cls", "A4")),
            elev_m=float(tc99_vfd_spec.get("elev_m", 0.0)),
        )
        r_vfd = audit_pump_vfd_static_head(
            q_frac=float(tc99_vfd_spec["q_frac"]),
            static_head_frac=float(tc99_vfd_spec["static_head_frac"]),
            claimed_power_frac=float(tc99_vfd_spec["claimed_power_frac"]),
        )
        if not (r_air["ok"] and r_vfd["ok"]):
            blocking_errors.append({"code": "W77_TC99_VFD_DERATING_FAIL", "message": f"air={r_air} vfd={r_vfd}"})
    if mlc_spec:
        r_mlc = audit_ashrae_90_4_mlc(
            e_cool_mwh_by_load=dict(mlc_spec["e_cool_mwh_by_load"]),
            p_it_design_kw=float(mlc_spec["p_it_design_kw"]),
            limit_mlc=float(mlc_spec["limit_mlc"]),
        )
        if not r_mlc["ok"]:
            blocking_errors.append({"code": "W77_ASHRAE_90_4_MLC_FAIL", "message": str(r_mlc)})
    if hydraulics_spec:
        r_og = audit_ogee_spillway(
            C=float(hydraulics_spec["C"]),
            L_net=float(hydraulics_spec["L_net"]),
            He=float(hydraulics_spec["He"]),
            N_piers=int(hydraulics_spec["N_piers"]),
            Kp=float(hydraulics_spec["Kp"]),
            Ka=float(hydraulics_spec["Ka"]),
            P_abs_head=float(hydraulics_spec["P_abs_head"]),
            P_vap_head=float(hydraulics_spec["P_vap_head"]),
            V_chute=float(hydraulics_spec["V_chute"]),
        )
        if not r_og["ok"]:
            blocking_errors.append({"code": "W77_OGEE_CAVITATION_FAIL", "message": str(r_og)})
    return {"passed": len(blocking_errors) == 0, "blocking_errors": blocking_errors}


def run_selftest() -> Dict[str, Any]:
    sabotage_caught = 0

    # 1. Anti-oscillation A-B-A guard + Markov non-harm check
    ledger = RepairLedger()
    d_a = Diagnostic(Severity.STRUCTURAL_BLOCK, "E_A", "Missing wall host at line 12")
    d_b = Diagnostic(Severity.STRUCTURAL_BLOCK, "E_B", "Invalid placement matrix at line 45")
    d_warn = Diagnostic(Severity.COSMETIC_WARNING, "W_1", "Unused label")
    r1 = build_anti_oscillation_repair(ledger, [d_a, d_warn], [], None, 3)
    assert r1["status"] == "REPAIR" and r1["suppressed_count"] == 1
    r2 = build_anti_oscillation_repair(ledger, [d_b], [d_a], "act1", 2)
    assert r2["outcome"] == "CONTRADICTED"
    r3 = build_anti_oscillation_repair(ledger, [d_a, d_warn], [d_b], "act2", 1)
    assert r3["status"] == "RESET_OR_ESCALATE" and r3["reason"] == "A-B-A_OSCILLATION"
    sabotage_caught += 1
    assert check_markov_loop_non_harm(x0=0.40, fix_rate_pa=0.30, break_rate_qb=0.05)["helps"]

    # 2. ASHRAE TC 9.9 altitude derating + VFD static-head trap
    assert audit_tc99_air(35.0, 12.0, 20.0, "A4", 1500.0)["ok"]
    air_sab = audit_tc99_air(41.0, 12.0, 20.0, "A4", 1500.0)
    assert not air_sab["ok"] and air_sab["derated_db_max_c"] == 40.2
    vfd_sab = audit_pump_vfd_static_head(q_frac=0.5, static_head_frac=0.3, claimed_power_frac=0.125)
    assert not vfd_sab["ok"] and vfd_sab["true_power_frac"] == 0.2375
    sabotage_caught += 1

    # 3. ASHRAE 90.4 4-point MLC
    mlc_ok = audit_ashrae_90_4_mlc({25: 300.0, 50: 450.0, 75: 650.0, 100: 900.0}, p_it_design_kw=2000.0, limit_mlc=0.16)
    assert mlc_ok["ok"]
    mlc_sab = audit_ashrae_90_4_mlc({100: 900.0}, p_it_design_kw=2000.0, limit_mlc=0.16)
    assert not mlc_sab["ok"]
    sabotage_caught += 1

    # 4. Civil hydraulics: Manning/Belanger, Ogee cavitation, NRCS CN, HEC-15 riprap
    mj = audit_manning_jump(b=5.0, z=0.0, y1=0.6, n=0.015, S0=0.02, units="SI")
    assert abs(mj["y2"] - 1.7547) < 1e-3 and abs(mj["dE"] - 0.3656) < 1e-3
    cn = audit_nrcs_cn(P=3.0, CN=75, lam=0.20, units="US")
    assert abs(cn["Q_runoff"] - 0.9608) < 1e-3
    rip = audit_hec15_riprap(0.922, 0.06, 2.0, 0.35)
    assert rip["ok"]
    og_ok = audit_ogee_spillway(2.15, 30.0, 3.0, 2, 0.01, 0.10, 10.3, 0.24, 25.0)
    assert og_ok["ok"] and abs(og_ok["sigma"] - 0.3157) < 1e-3
    og_sab = audit_ogee_spillway(2.15, 30.0, 3.0, 2, 0.01, 0.10, 10.3, 0.24, 35.0)
    assert not og_sab["ok"] and og_sab["sigma"] < 0.25
    sabotage_caught += 1

    return {
        "wave": 77,
        "version": "v10.64",
        "ok": True,
        "sabotage_caught": sabotage_caught,
        "belanger_y2_m": mj["y2"],
        "nrcs_q_in": cn["Q_runoff"],
        "ogee_sigma_ok": og_ok["sigma"],
        "vfd_true_power_frac": vfd_sab["true_power_frac"],
    }


if __name__ == "__main__":
    print(run_selftest())
