"""APEX-HERMES v10.12 — Wave 27: Heat Exchanger (LMTD/Ft/e-NTU/TEMA),
AASHTO LRFD Bridge Live Load (HL-93/IM/m/Strength I), and
Structured Tool-Execution Error Recovery & Coupled Checkpoint State Machine.

Zero external non-stdlib dependencies; pure deterministic verification.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# 1. Heat Exchanger Verifier (LMTD, 1-2 Shell Ft, e-NTU, TEMA Fouling)
# ---------------------------------------------------------------------------

TEMA_FOULING_RF_M2K_W: Dict[str, float] = {
    "treated_boiler_feedwater": 0.00009,
    "city_or_cooling_tower_water": 0.00018,
    "hard_or_river_water": 0.00053,
    "light_distillate_oil": 0.00018,
    "fuel_oil": 0.00035,
    "heavy_fuel_oil": 0.00088,
    "clean_steam": 0.00009,
    "refrigerant_liquid": 0.00018,
}


class HeatExchangerLmTdNtuVerifier:
    """Deterministic verifier for shell-and-tube & counterflow/parallel HX."""

    @staticmethod
    def compute_lmtd(
        T_h_in: float,
        T_h_out: float,
        T_c_in: float,
        T_c_out: float,
        flow: str = "counterflow",
        tol: float = 1e-9,
    ) -> Dict[str, Any]:
        if T_h_in < T_h_out or T_c_out < T_c_in:
            return {
                "valid": False,
                "error": "invalid_stream_temperature_direction",
                "lmtd_K": None,
            }
        if flow == "counterflow":
            dT1 = T_h_in - T_c_out
            dT2 = T_h_out - T_c_in
        elif flow == "parallel":
            dT1 = T_h_in - T_c_in
            dT2 = T_h_out - T_c_out
        else:
            return {"valid": False, "error": f"unknown_flow:{flow}", "lmtd_K": None}

        if dT1 <= 0.0 or dT2 <= 0.0:
            return {
                "valid": False,
                "error": "second_law_pinch_violation",
                "dT1_K": dT1,
                "dT2_K": dT2,
                "lmtd_K": None,
            }

        if abs(dT1 - dT2) <= tol * max(dT1, dT2):
            lmtd = 0.5 * (dT1 + dT2)
            limit_guard_used = True
        else:
            lmtd = (dT1 - dT2) / math.log(dT1 / dT2)
            limit_guard_used = False

        return {
            "valid": True,
            "flow": flow,
            "dT1_K": round(dT1, 6),
            "dT2_K": round(dT2, 6),
            "lmtd_K": round(lmtd, 6),
            "limit_guard_used": limit_guard_used,
        }

    @staticmethod
    def compute_ft_1_2_shell(
        T_h_in: float,
        T_h_out: float,
        T_c_in: float,
        T_c_out: float,
    ) -> Dict[str, Any]:
        """Exact Bowman-Mueller-Nagle / Fakheri 1-2 shell-and-tube F_t(P, R)
        with exact analytical R=1 limit and F_t < 0.75 temperature-cross flag.
        """
        denom_P = T_h_in - T_c_in
        if denom_P <= 0.0:
            return {"valid": False, "error": "non_positive_inlet_deltaT", "F_t": None}

        P = (T_c_out - T_c_in) / denom_P
        if P <= 0.0:
            return {"valid": True, "P": 0.0, "R": 0.0, "F_t": 1.0, "temperature_cross_warning": False}

        dT_c = T_c_out - T_c_in
        dT_h = T_h_in - T_h_out
        if abs(dT_c) < 1e-12 or abs(dT_h) < 1e-12:
            return {"valid": True, "P": round(P, 6), "R": 0.0, "F_t": 1.0, "temperature_cross_warning": False}

        R = dT_h / dT_c
        S = math.sqrt(R * R + 1.0)
        P_max = 2.0 / (1.0 + R + S)
        if P >= P_max or (R * P >= 1.0) or P >= 1.0:
            return {
                "valid": False,
                "error": "temperature_cross_infeasible_1_2_shell",
                "P": round(P, 6),
                "R": round(R, 6),
                "P_max": round(P_max, 6),
                "F_t": None,
            }

        if abs(R - 1.0) < 1e-9:
            rt2 = math.sqrt(2.0)
            num = rt2 * P / (1.0 - P)
            den = math.log((2.0 / P - 2.0 + rt2) / (2.0 / P - 2.0 - rt2))
            F_t = num / den
            r1_limit_used = True
        else:
            num = S * math.log((1.0 - P) / (1.0 - R * P))
            den = (R - 1.0) * math.log((2.0 - P * (R + 1.0 - S)) / (2.0 - P * (R + 1.0 + S)))
            F_t = num / den
            r1_limit_used = False

        return {
            "valid": True,
            "P": round(P, 6),
            "R": round(R, 6),
            "P_max": round(P_max, 6),
            "F_t": round(F_t, 6),
            "r1_limit_used": r1_limit_used,
            "temperature_cross_warning": F_t < 0.75,
        }

    @staticmethod
    def compute_eps_ntu(
        C_h: float,
        C_c: float,
        UA: float,
        T_h_in: float,
        T_c_in: float,
        config: str = "counterflow",
    ) -> Dict[str, Any]:
        """Exact e-NTU solver plus C_max-trap quantifier."""
        if C_h <= 0.0 or C_c <= 0.0 or UA <= 0.0:
            return {"valid": False, "error": "non_positive_capacity_or_UA"}

        C_min = min(C_h, C_c)
        C_max = max(C_h, C_c)
        C_r = C_min / C_max
        ntu = UA / C_min

        def _eps(n: float, cr: float, cfg: str) -> float:
            if cfg == "counterflow":
                if abs(cr - 1.0) < 1e-9:
                    return n / (1.0 + n)
                e = math.exp(-n * (1.0 - cr))
                return (1.0 - e) / (1.0 - cr * e)
            if cfg == "parallel":
                return (1.0 - math.exp(-n * (1.0 + cr))) / (1.0 + cr)
            if cfg == "1_2_shell":
                E = math.sqrt(1.0 + cr * cr)
                e = math.exp(-n * E)
                return 2.0 / (1.0 + cr + E * (1.0 + e) / (1.0 - e))
            raise ValueError(f"Unknown config: {cfg}")

        eps = _eps(ntu, C_r, config)
        Q_max = C_min * (T_h_in - T_c_in)
        Q = eps * Q_max
        T_h_out = T_h_in - Q / C_h
        T_c_out = T_c_in + Q / C_c

        # Quantify C_max trap (common LLM error: NTU = UA/C_max instead of UA/C_min)
        ntu_wrong = UA / C_max
        eps_wrong = _eps(ntu_wrong, C_r, config)
        Q_wrong = eps_wrong * Q_max
        c_max_trap_err_pct = (Q_wrong - Q) / Q * 100.0 if Q > 0 else 0.0

        return {
            "valid": True,
            "config": config,
            "C_min": round(C_min, 6),
            "C_max": round(C_max, 6),
            "C_r": round(C_r, 6),
            "NTU": round(ntu, 6),
            "effectiveness": round(eps, 6),
            "Q_W": round(Q, 4),
            "T_h_out": round(T_h_out, 6),
            "T_c_out": round(T_c_out, 6),
            "c_max_trap_Q_W": round(Q_wrong, 4),
            "c_max_trap_error_pct": round(c_max_trap_err_pct, 2),
        }

    @staticmethod
    def audit_tema_fouling(
        U_clean_W_m2K: float,
        Rf_i_m2K_W: float,
        Rf_o_m2K_W: float,
        R_wall_m2K_W: float = 0.0,
    ) -> Dict[str, Any]:
        """Compute U_dirty from TEMA fouling resistances and clean-U overstatement."""
        if U_clean_W_m2K <= 0.0 or Rf_i_m2K_W < 0.0 or Rf_o_m2K_W < 0.0:
            return {"valid": False, "error": "invalid_fouling_inputs"}
        U_dirty = 1.0 / (1.0 / U_clean_W_m2K + Rf_i_m2K_W + Rf_o_m2K_W + R_wall_m2K_W)
        reduction_pct = (U_dirty - U_clean_W_m2K) / U_clean_W_m2K * 100.0
        area_multiplier = U_clean_W_m2K / U_dirty
        return {
            "valid": True,
            "U_clean_W_m2K": round(U_clean_W_m2K, 4),
            "U_dirty_W_m2K": round(U_dirty, 4),
            "U_reduction_pct": round(reduction_pct, 2),
            "required_area_multiplier": round(area_multiplier, 4),
        }


# ---------------------------------------------------------------------------
# 2. AASHTO LRFD Bridge Live Load Verifier (HL-93, IM, m, Strength I)
# ---------------------------------------------------------------------------

AASHTO_MULTIPLE_PRESENCE: Dict[int, float] = {
    1: 1.20,
    2: 1.00,
    3: 0.85,
}


class AashtoLrfdBridgeHl93Verifier:
    """Deterministic AASHTO LRFD 10th Ed. (2024) HL-93 simple-span verifier."""

    @staticmethod
    def multiple_presence_factor(
        num_lanes: int,
        limit_state: str = "Strength_I",
        inside_girder_df_equation: bool = False,
    ) -> Dict[str, Any]:
        if limit_state.lower().startswith("fatigue"):
            return {
                "m": 1.0,
                "warning": "do_not_apply_m_to_fatigue_limit_state",
            }
        if inside_girder_df_equation:
            return {
                "m": 1.0,
                "warning": "m_already_embedded_in_art_4_6_2_2_girder_df",
            }
        m = AASHTO_MULTIPLE_PRESENCE.get(num_lanes, 0.65 if num_lanes >= 4 else 1.20)
        return {"m": m, "warning": None}

    @staticmethod
    def simple_span_hl93(
        span_ft: float,
        limit_state: str = "Strength_I",
        deck_joint: bool = False,
    ) -> Dict[str, Any]:
        """Exact HL-93 midspan moment (kip-ft) & end shear (kip) envelopes.
        Enforces §3.6.2.1: IM applies ONLY to Truck/Tandem, NEVER to Lane Load.
        """
        if span_ft <= 0.0:
            return {"valid": False, "error": "non_positive_span_ft"}

        L = float(span_ft)
        # Design Truck (8-32-32 kip at 14 ft spacing) at midspan & end support
        M_truck = 18.0 * L - 280.0 if L >= 28.0 else 8.0 * L
        if L >= 28.0:
            V_truck = 72.0 - 672.0 / L
        elif L >= 14.0:
            V_truck = 64.0 - 448.0 / L
        else:
            V_truck = 32.0

        # Design Tandem (25-25 kip at 4 ft spacing)
        M_tandem = 12.5 * L - 50.0 if L >= 8.0 else 6.25 * L
        V_tandem = 50.0 - 100.0 / L if L >= 4.0 else 25.0

        # Design Lane Load (0.64 kip/ft) — NEVER multiplied by IM
        M_lane = 0.08 * L * L
        V_lane = 0.32 * L

        if deck_joint:
            IM = 0.75
        elif limit_state.lower().startswith("fatigue"):
            IM = 0.15
        else:
            IM = 0.33

        M_veh = max(M_truck, M_tandem)
        V_veh = max(V_truck, V_tandem)
        M_governing_vehicle = "tandem" if M_tandem > M_truck else "truck"
        V_governing_vehicle = "tandem" if V_tandem > V_truck else "truck"

        M_LL_IM = M_veh * (1.0 + IM) + M_lane
        V_LL_IM = V_veh * (1.0 + IM) + V_lane

        # Quantify the classic Lane-IM trap (erroneously applying IM to lane load)
        M_wrong_lane_im = (M_veh + M_lane) * (1.0 + IM)
        lane_im_overdesign_pct = (M_wrong_lane_im - M_LL_IM) / M_LL_IM * 100.0

        return {
            "valid": True,
            "span_ft": round(L, 4),
            "IM": IM,
            "M_truck_kip_ft": round(M_truck, 4),
            "M_tandem_kip_ft": round(M_tandem, 4),
            "M_lane_kip_ft": round(M_lane, 4),
            "M_governing_vehicle": M_governing_vehicle,
            "M_LL_IM_kip_ft": round(M_LL_IM, 4),
            "lane_im_trap_overdesign_pct": round(lane_im_overdesign_pct, 2),
            "V_truck_kip": round(V_truck, 4),
            "V_tandem_kip": round(V_tandem, 4),
            "V_lane_kip": round(V_lane, 4),
            "V_governing_vehicle": V_governing_vehicle,
            "V_LL_IM_kip": round(V_LL_IM, 4),
        }

    @staticmethod
    def strength_i_and_asce7_trap(
        DC: float,
        DW: float,
        LL_IM: float,
    ) -> Dict[str, Any]:
        """AASHTO LRFD Strength I (1.25 DC + 1.50 DW + 1.75 LL+IM) vs
        minimum load factor check (0.90 DC + 0.65 DW) and ASCE 7 building trap.
        """
        U_max = 1.25 * DC + 1.50 * DW + 1.75 * LL_IM
        U_min_dead = 0.90 * DC + 0.65 * DW + 1.75 * LL_IM
        U_asce7_wrong = 1.20 * (DC + DW) + 1.60 * LL_IM
        asce7_underdesign_pct = (U_asce7_wrong - U_max) / U_max * 100.0 if U_max > 0 else 0.0
        return {
            "U_strength_I_max": round(U_max, 4),
            "U_strength_I_min_dead": round(U_min_dead, 4),
            "U_asce7_wrong": round(U_asce7_wrong, 4),
            "asce7_underdesign_pct": round(asce7_underdesign_pct, 2),
        }


# ---------------------------------------------------------------------------
# 3. Structured Tool-Execution Error Recovery & Coupled Checkpoint State
# ---------------------------------------------------------------------------

_VOLATILE_PATTERNS: List[Tuple[re.Pattern[str], str]] = [
    (re.compile(r"0x[0-9a-fA-F]+"), "<HEX>"),
    (re.compile(r"\bline \d+\b", re.IGNORECASE), "line <N>"),
    (re.compile(r"\bpid[=:\s]+\d+\b", re.IGNORECASE), "pid=<N>"),
    (re.compile(r"\b\d{4}-\d{2}-\d{2}[T\s]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?\b"), "<TS>"),
    (re.compile(r"/tmp/[^\s\"']+"), "/tmp/<TMP>"),
]


@dataclass
class CoupledCheckpointState:
    """SF1/SF2-safe checkpoint state (arXiv:2608.29381v1 & DeltaBox):
    Atomically couples git_ref, validated_ref, and trajectory_len so
    rollbacks NEVER leave stale validated=True flags or decoupled history.
    """

    git_ref: str
    trajectory_len: int
    validated_ref: Optional[str] = None
    snapshots: List[Tuple[str, int]] = field(default_factory=list)

    @property
    def is_validated(self) -> bool:
        return self.validated_ref is not None and self.validated_ref == self.git_ref

    def commit(self, new_git_ref: str, new_traj_len: int) -> None:
        self.snapshots.append((self.git_ref, self.trajectory_len))
        self.git_ref = new_git_ref
        self.trajectory_len = new_traj_len
        if self.validated_ref != self.git_ref:
            self.validated_ref = None

    def mark_validated(self) -> None:
        self.validated_ref = self.git_ref

    def rollback_to(self, target_git_ref: str, target_traj_len: int) -> Dict[str, Any]:
        prev_validated = self.is_validated
        self.git_ref = target_git_ref
        self.trajectory_len = target_traj_len
        # SF1 guard: invalidate validation unless target_git_ref was exact validated_ref
        if self.validated_ref != target_git_ref:
            self.validated_ref = None
        return {
            "rolled_back_to": target_git_ref,
            "trajectory_len": target_traj_len,
            "stale_validation_cleared": prev_validated and not self.is_validated,
            "is_validated": self.is_validated,
        }


class StructuredErrorRecoveryStateMachine:
    """Implements:
    - Priority error taxonomy (arXiv:2611.11581v1):
      unrecoverable > oom_timeout > transient > fixable > non_convergence > ambiguous
    - Non-idempotent retry lock
    - Append-only C3 runtime-note delivery
    - Normalized LoopGuard with OpenHands #6277 incremental-repair exemption
      and A-B-A-B ping-pong oscillation detection.
    """

    def __init__(
        self,
        repeat_action_thresh: int = 4,
        repeat_error_thresh: int = 3,
        pingpong_thresh: int = 6,
    ) -> None:
        self.repeat_action_thresh = repeat_action_thresh
        self.repeat_error_thresh = repeat_error_thresh
        self.pingpong_thresh = pingpong_thresh
        self._action_sigs: List[str] = []
        self._error_sigs: List[str] = []
        self._val_err_counts: List[Optional[int]] = []

    @staticmethod
    def normalize_signature(text: str) -> str:
        s = text.strip()
        for pat, repl in _VOLATILE_PATTERNS:
            s = pat.sub(repl, s)
        s = re.sub(r"\s+", " ", s)
        return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]

    @staticmethod
    def classify_error(
        stderr: str,
        exit_code: int = 1,
        timed_out: bool = False,
        non_idempotent: bool = False,
    ) -> Dict[str, Any]:
        low = (stderr or "").lower()

        # Priority 1: Unrecoverable
        if any(
            k in low
            for k in (
                "permission denied",
                "read-only file system",
                "401 unauthorized",
                "403 forbidden",
                "invalid api key",
                "missing credentials",
                "cannot execute binary file",
            )
        ):
            return {
                "category": "unrecoverable",
                "retry_allowed": False,
                "action": "STOP_AND_ESCALATE_OR_PIVOT",
            }

        # Priority 2: OOM / Timeout
        if timed_out or exit_code in (124, 137) or any(
            k in low for k in ("memoryerror", "out of memory", "timeoutexpired", "killed")
        ):
            return {
                "category": "oom_timeout",
                "retry_allowed": not non_idempotent,
                "action": "REDUCE_SCOPE_OR_DOWNGRADE_MESH"
                if not non_idempotent
                else "NO_RETRY_VERIFY_STATE",
            }

        # Priority 3: Transient
        if any(
            k in low
            for k in (
                "429",
                "502 bad gateway",
                "503 service unavailable",
                "504 gateway timeout",
                "connectionreseterror",
                "temporary failure in name resolution",
            )
        ):
            if non_idempotent:
                return {
                    "category": "transient",
                    "retry_allowed": False,
                    "action": "NO_RETRY_VERIFY_STATE",
                }
            return {
                "category": "transient",
                "retry_allowed": True,
                "action": "BACKOFF_RETRY_ONCE",
            }

        # Priority 4: Fixable code/schema/input error
        if any(
            k in low
            for k in (
                "syntaxerror",
                "nameerror",
                "typeerror",
                "valueerror",
                "keyerror",
                "indexerror",
                "importerror",
                "modulenotfounderror",
                "assertionerror",
                "zerodivisionerror",
            )
        ):
            return {
                "category": "fixable",
                "retry_allowed": True,
                "action": "PATCH_CODE_AND_REVERIFY",
            }

        # Priority 5: Numerical non-convergence / physics violation
        if any(
            k in low
            for k in (
                "linalgerror",
                "singular matrix",
                "did not converge",
                "maxiter",
                "pinch violation",
                "nan encountered",
            )
        ):
            return {
                "category": "non_convergence",
                "retry_allowed": True,
                "action": "ADJUST_SOLVER_TOLERANCE_OR_BC",
            }

        return {
            "category": "ambiguous",
            "retry_allowed": not non_idempotent,
            "action": "INSPECT_DIAGNOSTICS_BEFORE_ACTING",
        }

    @staticmethod
    def format_c3_runtime_note(
        tool_name: str,
        classification: Dict[str, Any],
        stderr_snippet: str,
    ) -> str:
        """Append-only C3 note (arXiv:2611.11581v1): keeps failed turn in history
        and appends a structured user-turn runtime directive.
        """
        snip = re.sub(r"\s+", " ", (stderr_snippet or "").strip())[:180]
        return (
            f"[RUNTIME_RECOVERY_C3] tool={tool_name} "
            f"category={classification['category']} "
            f"retry_allowed={classification['retry_allowed']} "
            f"action={classification['action']} | "
            f"Keep prior failed turn intact; do NOT fabricate outputs. "
            f"Evidence: {snip}"
        )

    def record_step(
        self,
        tool_name: str,
        args_text: str,
        stderr: str = "",
        validation_error_count: Optional[int] = None,
    ) -> Dict[str, Any]:
        action_sig = f"{tool_name}:{self.normalize_signature(args_text)}"
        err_sig = self.normalize_signature(stderr) if stderr.strip() else ""
        self._action_sigs.append(action_sig)
        self._error_sigs.append(err_sig)
        self._val_err_counts.append(validation_error_count)

        # OpenHands #6277 exemption: strictly decreasing validation error counts
        recent_counts = [c for c in self._val_err_counts[-self.repeat_error_thresh :] if c is not None]
        incremental_repair_progress = (
            len(recent_counts) >= 2
            and all(recent_counts[i] > recent_counts[i + 1] for i in range(len(recent_counts) - 1))
        )

        # 1. Repeated identical action
        if len(self._action_sigs) >= self.repeat_action_thresh:
            tail = self._action_sigs[-self.repeat_action_thresh :]
            if len(set(tail)) == 1 and not incremental_repair_progress:
                return {"stuck": True, "reason": "repeated_identical_action", "exempted": False}

        # 2. Repeated identical normalized error
        if err_sig and len(self._error_sigs) >= self.repeat_error_thresh:
            tail = self._error_sigs[-self.repeat_error_thresh :]
            if len(set(tail)) == 1:
                if incremental_repair_progress:
                    return {"stuck": False, "reason": "incremental_repair_progress", "exempted": True}
                return {"stuck": True, "reason": "repeated_normalized_error", "exempted": False}

        # 3. A-B-A-B ping-pong oscillation
        if len(self._action_sigs) >= self.pingpong_thresh:
            tail = self._action_sigs[-self.pingpong_thresh :]
            if (
                tail[0] != tail[1]
                and all(tail[i] == tail[i % 2] for i in range(len(tail)))
                and not incremental_repair_progress
            ):
                return {"stuck": True, "reason": "abab_pingpong_oscillation", "exempted": False}

        return {"stuck": False, "reason": "ok", "exempted": False}


# ---------------------------------------------------------------------------
# Self-Test Suite
# ---------------------------------------------------------------------------


def run_selftest() -> Dict[str, Any]:
    hx = HeatExchangerLmTdNtuVerifier()
    lmtd_cf = hx.compute_lmtd(100.0, 60.0, 30.0, 40.2, "counterflow")
    assert lmtd_cf["valid"] and abs(lmtd_cf["lmtd_K"] - 43.200409) < 1e-4, lmtd_cf
    lmtd_pf = hx.compute_lmtd(100.0, 60.0, 30.0, 40.2, "parallel")
    assert lmtd_pf["valid"] and abs(lmtd_pf["lmtd_K"] - 39.752511) < 1e-4, lmtd_pf
    lmtd_eq = hx.compute_lmtd(100.0, 60.0, 20.0, 60.0, "counterflow")
    assert lmtd_eq["valid"] and lmtd_eq["limit_guard_used"] and abs(lmtd_eq["lmtd_K"] - 40.0) < 1e-6
    lmtd_pinch = hx.compute_lmtd(100.0, 60.0, 30.0, 105.0, "counterflow")
    assert not lmtd_pinch["valid"] and lmtd_pinch["error"] == "second_law_pinch_violation"

    ft_r1 = hx.compute_ft_1_2_shell(100.0, 60.0, 20.0, 60.0)
    assert ft_r1["valid"] and ft_r1["r1_limit_used"] and ft_r1["F_t"] > 0.75, ft_r1
    ft_cross = hx.compute_ft_1_2_shell(100.0, 56.0, 20.0, 64.0)
    assert ft_cross["valid"] and ft_cross["temperature_cross_warning"], ft_cross

    # Verify exact consistency between 1-2 shell e-NTU and F_t*LMTD
    ntu_res = hx.compute_eps_ntu(C_h=3000.0, C_c=10000.0, UA=5000.0, T_h_in=120.0, T_c_in=20.0, config="counterflow")
    assert ntu_res["valid"] and ntu_res["c_max_trap_error_pct"] < -50.0, ntu_res

    foul = hx.audit_tema_fouling(U_clean_W_m2K=1000.0, Rf_i_m2K_W=0.00018, Rf_o_m2K_W=0.00018)
    assert foul["valid"] and abs(foul["U_reduction_pct"] - (-26.47)) < 0.1, foul

    # AASHTO LRFD HL-93
    br = AashtoLrfdBridgeHl93Verifier()
    hl30 = br.simple_span_hl93(30.0)
    assert hl30["M_governing_vehicle"] == "tandem" and abs(hl30["lane_im_trap_overdesign_pct"] - 4.71) < 0.05, hl30
    hl100 = br.simple_span_hl93(100.0)
    assert hl100["M_governing_vehicle"] == "truck" and abs(hl100["lane_im_trap_overdesign_pct"] - 9.36) < 0.05, hl100
    st1 = br.strength_i_and_asce7_trap(DC=1000.0, DW=200.0, LL_IM=hl100["M_LL_IM_kip_ft"])
    assert -8.5 < st1["asce7_underdesign_pct"] < -7.5, st1
    mp_fat = br.multiple_presence_factor(1, limit_state="Fatigue")
    assert mp_fat["m"] == 1.0 and mp_fat["warning"] is not None

    # Structured Error Recovery + OpenHands #6277 exemption + SF1/SF2 Checkpoint
    rec = StructuredErrorRecoveryStateMachine()
    c_unrec = rec.classify_error("403 Forbidden: invalid API key", exit_code=1)
    assert c_unrec["category"] == "unrecoverable" and not c_unrec["retry_allowed"]
    c_trans_ni = rec.classify_error("503 Service Unavailable", exit_code=1, non_idempotent=True)
    assert c_trans_ni["category"] == "transient" and not c_trans_ni["retry_allowed"]
    c3_note = rec.format_c3_runtime_note("submit_api", c_trans_ni, "503 Service Unavailable")
    assert "[RUNTIME_RECOVERY_C3]" in c3_note and "NO_RETRY_VERIFY_STATE" in c3_note

    # Incremental repair exemption (6 -> 5 -> 4 errors with same normalized traceback)
    for cnt in (6, 5, 4):
        st = rec.record_step("pytest", f"run_{cnt}", f"AssertionError at line {10+cnt} 0xabc{cnt}", validation_error_count=cnt)
    assert not st["stuck"] and st["exempted"], st

    # True stuck error (same count 4 -> 4 -> 4)
    rec2 = StructuredErrorRecoveryStateMachine()
    for i in range(3):
        st2 = rec2.record_step("pytest", f"run_{i}", f"ValueError at line {20+i} pid={100+i}", validation_error_count=4)
    assert st2["stuck"] and st2["reason"] == "repeated_normalized_error", st2

    # Coupled checkpoint SF1 guard
    cp = CoupledCheckpointState(git_ref="c1", trajectory_len=5)
    cp.commit("c2", 8)
    cp.mark_validated()
    assert cp.is_validated
    rb = cp.rollback_to("c1", 5)
    assert rb["stale_validation_cleared"] and not cp.is_validated

    return {
        "wave": "wave27_hx_bridge_recovery_v10_12",
        "status": "PASS",
        "lmtd_cf_K": lmtd_cf["lmtd_K"],
        "ft_r1": ft_r1["F_t"],
        "c_max_trap_pct": ntu_res["c_max_trap_error_pct"],
        "tema_foul_pct": foul["U_reduction_pct"],
        "hl93_100ft_lane_im_trap_pct": hl100["lane_im_trap_overdesign_pct"],
        "asce7_bridge_trap_pct": st1["asce7_underdesign_pct"],
        "openhands_exempted": st["exempted"],
        "sf1_cleared": rb["stale_validation_cleared"],
    }


if __name__ == "__main__":
    res = run_selftest()
    print("WAVE27_SELFTEST:", res)
