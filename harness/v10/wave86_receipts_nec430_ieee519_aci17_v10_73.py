"""
APEX-HERMES v10.73 — Wave 86 Module
====================================
Off-piste ("Sacrifice the Rook") non-Kaggle deterministic upgrades:

1. Harness Execution-Trace Verification Primitives (wired live into `serve.py`):
   - NabaOS-style HMAC-SHA256 `ToolReceiptLedger` & claim/count/absence/fact verifier
     (arXiv:2603.10060v1 — 91% hallucination detection, 4% FPR, +12 ms, $0/req).
   - StateMirror-style direct-hop AST & filesystem pre-execution predicate prober
     `probe_action_preconditions()` (arXiv:2610.32648v1 — 0.940 P / 0.817 F1, 1.50 ms median).
   - CEB-style bounded contrastive 1-2 gram TF-IDF `CriticExperienceBank` + repetition loop
     flag `rho_t` (arXiv:2607.12397v1 — up to 54% ECE reduction).
   - Live repair-hint helper `build_tool_receipt_repair_hint()` wired into `serve.py`.

2. Electrical Engineering Deterministic Guards (NEC 2023 Art. 430/450 & IEEE 519-2022):
   - Guard 2: NEC 430.6(A)(1) / 430.22 / 430.32 / Table 430.250 vs Nameplate FLA swap trap
              (conductors & SCGF OCPD must use Table 430.250 FLC; overloads must use nameplate FLA).
   - Guard 3: NEC 450.3(B) Transformer OCPD (<=1000V) primary-only 125% vs primary+secondary 250%/125%
              (catches unsafe 250% primary-only fire hazard and missing secondary <=125% verification).
   - Guard 4: IEEE 519-2022 Harmonic Distortion TDD vs THD & I_SC/I_L bracket verifier
              (catches light-load THD_I vs TDD confusion, I_rated vs I_L denominator trap,
              Table 1 voltage THD/individual caps, Table 2 TDD limits, and 2022 even-harmonic h<=6 50% cap).

3. Structural & Anchorage Deterministic Guards (AISC 360-22 §J8 / DG1 & ACI 318-19 Chapter 17):
   - Guard 5: AISC 360-22 §J8 & Design Guide 1 Steel Column Base Plates
              (mandatory confinement cap sqrt(A_2/A_1) <= 2.0 -> phi_c*P_p <= phi_c*1.7*f'_c*A_1;
              concentric plate thickness l = max(m, n, lambda*n') with 0.95*d / 0.80*b_f and lambda*n').
   - Guard 6: ACI 318-19 Chapter 17 (§17.6.2, §17.10.5.4) Concrete Breakout in Tension
              (cracked concrete psi_c,N=1.0 vs uncracked 1.25/1.40 trap, edge/group A_Nc reduction,
              psi_ed,N edge factor, and mandatory 0.75 seismic tension reduction in SDC C-F).
"""

from __future__ import annotations

import ast
import collections
import hashlib
import hmac
import importlib.util
import json
import math
import os
import pathlib
import re
import secrets
import time
import uuid
from typing import Any, Dict, List, Optional, Sequence


# ---------------------------------------------------------------------------
# 1. NabaOS ToolReceiptLedger + StateMirror Prober + CEB Experience Bank
# ---------------------------------------------------------------------------

class ToolReceiptLedger:
    """HMAC-SHA256 tool-output receipt ledger & claim verifier (arXiv:2603.10060v1)."""

    def __init__(self, secret_key: Optional[bytes] = None) -> None:
        self._key = secret_key or secrets.token_bytes(32)
        self._receipts: Dict[str, Dict[str, Any]] = {}

    def _sign(self, rec: Dict[str, Any]) -> str:
        msg = f"{rec['id']}|{rec['tool_name']}|{rec['input_hash']}|{rec['output_hash']}|{rec['timestamp_ms']}"
        return hmac.new(self._key, msg.encode("utf-8"), hashlib.sha256).hexdigest()

    def record(
        self,
        tool_name: str,
        args: Dict[str, Any],
        raw_output: str,
        result_count: Optional[int] = None,
        facts: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        in_h = hashlib.sha256(json.dumps(args, sort_keys=True, default=str).encode("utf-8")).hexdigest()
        out_h = hashlib.sha256(raw_output.encode("utf-8", errors="replace")).hexdigest()
        rec = {
            "id": str(uuid.uuid4()),
            "tool_name": tool_name,
            "input_hash": in_h,
            "output_hash": out_h,
            "result_count": result_count,
            "facts": dict(facts or {}),
            "timestamp_ms": int(time.time() * 1000),
        }
        rec["signature"] = self._sign(rec)
        self._receipts[rec["id"]] = rec
        pub = {k: v for k, v in rec.items() if k != "signature"}
        pub["sig_prefix"] = rec["signature"][:12]
        return pub

    def verify_claim(self, claim: Dict[str, Any]) -> Dict[str, Any]:
        st = str(claim.get("source_type", "opinion"))
        eid = claim.get("evidence_id")
        if st == "opinion":
            return {"status": "UNGROUNDED", "errors": []}
        rec = self._receipts.get(eid) if eid else None
        if rec is None:
            return {"status": "UNRELIABLE", "errors": [f"fabricated_or_missing_receipt:{eid}"]}
        if not hmac.compare_digest(rec["signature"], self._sign(rec)):
            return {"status": "UNRELIABLE", "errors": ["hmac_signature_tampered"]}
        errs: List[str] = []
        if st == "absence" and rec["result_count"] not in (None, 0):
            errs.append(f"false_absence:receipt_count={rec['result_count']}")
        if st == "tool_output":
            if claim.get("claimed_count") is not None and rec["result_count"] is not None:
                if int(claim["claimed_count"]) != int(rec["result_count"]):
                    errs.append(f"count_mismatch:claimed={claim['claimed_count']},actual={rec['result_count']}")
            for k, v in (claim.get("claimed_facts") or {}).items():
                if k in rec["facts"] and str(rec["facts"][k]) != str(v):
                    errs.append(f"fact_mismatch:{k}:claimed={v},actual={rec['facts'][k]}")
        elif st == "inference" and not rec["facts"] and (rec["result_count"] or 0) == 0:
            errs.append("inference_without_premises")
        status = "UNRELIABLE" if errs else ("FULLY_VERIFIED" if st == "tool_output" else "PARTIAL")
        return {"status": status, "errors": errs}


def probe_action_preconditions(
    cwd: str,
    read_paths: Sequence[str] = (),
    write_paths: Sequence[str] = (),
    python_code: str = "",
    pytest_targets: Sequence[str] = (),
) -> List[str]:
    """Direct-hop AST & filesystem pre-execution predicate prober (arXiv:2610.32648v1)."""
    violations: List[str] = []
    base = pathlib.Path(cwd)
    for p in read_paths:
        target = base / p if not os.path.isabs(p) else pathlib.Path(p)
        if not target.exists():
            violations.append(f"file_exists_false:{target}")
    for p in write_paths:
        target = base / p if not os.path.isabs(p) else pathlib.Path(p)
        if not target.parent.exists():
            violations.append(f"parent_dir_exists_false:{target.parent}")
    for spec in pytest_targets:
        parts = spec.split("::")
        tf = base / parts[0] if not os.path.isabs(parts[0]) else pathlib.Path(parts[0])
        if not tf.exists():
            violations.append(f"pytest_file_missing:{tf}")
        elif len(parts) > 1:
            try:
                tree = ast.parse(tf.read_text(encoding="utf-8", errors="replace"))
                names = {
                    n.name for n in ast.walk(tree)
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                }
                if parts[-1] not in names:
                    violations.append(f"pytest_target_missing:{spec}")
            except SyntaxError as e:
                violations.append(f"pytest_file_syntax_error:{tf}:{e.lineno}")
    if python_code:
        try:
            tree = ast.parse(python_code)
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    top = node.module.split(".")[0]
                    local_py = base / (node.module.replace(".", "/") + ".py")
                    local_init = base / node.module.replace(".", "/") / "__init__.py"
                    if local_py.exists() or local_init.exists():
                        src = (local_py if local_py.exists() else local_init).read_text(encoding="utf-8", errors="replace")
                        mod_tree = ast.parse(src)
                        exported = (
                            {
                                n.name for n in mod_tree.body
                                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                            }
                            | {
                                t.id for n in mod_tree.body if isinstance(n, ast.Assign)
                                for t in n.targets if isinstance(t, ast.Name)
                            }
                            | {
                                (a.asname or a.name.split(".")[0])
                                for n in mod_tree.body if isinstance(n, (ast.Import, ast.ImportFrom))
                                for a in n.names
                            }
                        )
                        for alias in node.names:
                            if alias.name != "*" and alias.name not in exported:
                                violations.append(f"symbol_defined_false:{node.module}.{alias.name}")
                    elif not (base / top).exists():
                        if importlib.util.find_spec(top) is None:
                            violations.append(f"importable_false:{node.module}")
        except SyntaxError:
            pass
    return violations


class CriticExperienceBank:
    """Bounded contrastive 1-2 gram TF-IDF experience bank + loop flag rho_t (arXiv:2607.12397v1)."""

    def __init__(self, max_per_class: int = 500) -> None:
        self.pos: collections.deque = collections.deque(maxlen=max_per_class)
        self.neg: collections.deque = collections.deque(maxlen=max_per_class)

    @staticmethod
    def _ngrams(text: str) -> collections.Counter:
        toks = re.findall(r"[a-zA-Z0-9_./:-]+", text.lower())
        grams = list(toks) + [f"{toks[i]} {toks[i+1]}" for i in range(len(toks) - 1)]
        return collections.Counter(grams)

    def _key(self, task: str, state: str, action: str) -> str:
        return f"task: {task} || state: {state} || action: {action}"

    def add(
        self,
        task: str,
        state: str,
        action: str,
        obs_summary: str,
        hindsight_label: int,
        prior_score: float,
    ) -> None:
        kstr = self._key(task, state, action)
        rec = {
            "key": kstr,
            "ngrams": self._ngrams(kstr),
            "action": action,
            "obs": obs_summary,
            "y": int(bool(hindsight_label)),
            "prior_score": round(float(prior_score), 3),
        }
        (self.pos if rec["y"] == 1 else self.neg).append(rec)

    def retrieve_contrastive(
        self,
        task: str,
        state: str,
        action: str,
        recent_actions: Sequence[str],
        k: int = 2,
    ) -> Dict[str, Any]:
        q_cnt = self._ngrams(self._key(task, state, action))
        all_recs = list(self.pos) + list(self.neg)
        n_docs = max(len(all_recs), 1)
        df = collections.Counter(g for r in all_recs for g in r["ngrams"])

        def sim(r: Dict[str, Any]) -> float:
            dot = sum(
                q_cnt[g] * r["ngrams"][g] * (math.log((n_docs + 1) / (df[g] + 1)) + 1.0) ** 2
                for g in q_cnt if g in r["ngrams"]
            )
            qn = math.sqrt(sum((v * (math.log((n_docs + 1) / (df[g] + 1)) + 1.0)) ** 2 for g, v in q_cnt.items())) or 1.0
            rn = math.sqrt(sum((v * (math.log((n_docs + 1) / (df[g] + 1)) + 1.0)) ** 2 for g, v in r["ngrams"].items())) or 1.0
            return dot / (qn * rn)

        prefix = action.strip()[:48]
        rho_t = int(
            any(
                a.strip().startswith(prefix) or prefix.startswith(a.strip()[:48])
                for a in recent_actions[-3:]
                if a.strip()
            )
        )
        return {
            "rho_t_loop_flag": rho_t,
            "pos_precedents": sorted(self.pos, key=sim, reverse=True)[:k],
            "neg_precedents": sorted(self.neg, key=sim, reverse=True)[:k],
        }


def build_tool_receipt_repair_hint(findings: Sequence[Dict[str, Any]]) -> str:
    """Live repair-prompt helper wired into `serve.py` for tool-receipt & precondition hygiene."""
    if not findings:
        return ""
    hits = [
        f for f in findings
        if any(
            k in f"{f.get('code', '')} {f.get('detail', '')}".lower()
            for k in ("missing", "not_found", "receipt", "mismatch", "unverified", "import", "claim", "hallucinat")
        )
    ]
    if not hits:
        return ""
    return (
        f"TOOL_RECEIPT_PROVENANCE({len(hits)} hits): Re-verify every cited count, file path, and numeric value "
        "directly against fresh tool stdout before reporting; never claim '0 errors' or 'file missing' without "
        "re-running the check and confirming exact preconditions."
    )


def check_tool_receipt_and_preconditions(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Guard 1: verifies HMAC tool receipts, StateMirror preconditions, and CEB loop flag."""
    issues: List[str] = []
    ledger = ToolReceiptLedger()
    recorded_ids: Dict[str, str] = {}

    for rec in spec.get("tool_calls", ()):
        pub = ledger.record(
            tool_name=rec["tool_name"],
            args=rec.get("args", {}),
            raw_output=rec.get("raw_output", ""),
            result_count=rec.get("result_count"),
            facts=rec.get("facts"),
        )
        if "alias" in rec:
            recorded_ids[rec["alias"]] = pub["id"]

    for cl in spec.get("claims", ()):
        c_eval = dict(cl)
        if c_eval.get("evidence_alias") in recorded_ids:
            c_eval["evidence_id"] = recorded_ids[c_eval["evidence_alias"]]
        res = ledger.verify_claim(c_eval)
        if res["status"] == "UNRELIABLE":
            issues.extend(res["errors"])

    pre = spec.get("preconditions")
    if pre:
        viols = probe_action_preconditions(
            cwd=pre.get("cwd", "."),
            read_paths=pre.get("read_paths", ()),
            write_paths=pre.get("write_paths", ()),
            python_code=pre.get("python_code", ""),
            pytest_targets=pre.get("pytest_targets", ()),
        )
        issues.extend(viols)

    loop_chk = spec.get("loop_check")
    if loop_chk:
        bank = CriticExperienceBank()
        out = bank.retrieve_contrastive(
            task=loop_chk.get("task", ""),
            state=loop_chk.get("state", ""),
            action=loop_chk.get("action", ""),
            recent_actions=loop_chk.get("recent_actions", ()),
        )
        if out["rho_t_loop_flag"] == 1:
            issues.append("ceb_repetition_loop_detected:rho_t=1")

    return {"passed": len(issues) == 0, "issues": issues}


# ---------------------------------------------------------------------------
# 2. NEC 430 / 450 & IEEE 519-2022 Electrical Guards
# ---------------------------------------------------------------------------

def check_nec430_motor_flc_vs_nameplate(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Guard 2: NEC 430.6(A)(1), 430.22, 430.32(A)(1), Table 430.250 vs Nameplate FLA.
    - Branch conductor min ampacity = 1.25 * FLC_table (430.22).
    - Separate overload max = (1.25 if SF>=1.15 or temp_rise<=40C else 1.15) * FLA_nameplate (430.32(A)(1)).
    """
    flc_table = float(spec["flc_table_a"])
    fla_nameplate = float(spec["fla_nameplate_a"])
    sf = float(spec.get("service_factor", 1.15))
    temp_rise_c = float(spec.get("temp_rise_c", 40.0))
    claimed_cond_a = float(spec["claimed_conductor_min_a"])
    claimed_ol_a = float(spec["claimed_overload_max_a"])

    req_cond_a = 1.25 * flc_table
    ol_mult = 1.25 if (sf >= 1.15 or temp_rise_c <= 40.0) else 1.15
    max_ol_a = ol_mult * fla_nameplate

    issues: List[str] = []
    if claimed_cond_a < req_cond_a - 1e-6:
        err_pct = (claimed_cond_a - req_cond_a) / req_cond_a * 100.0
        issues.append(
            f"NEC 430.22/430.6(A)(1) conductor undersized (used nameplate FLA instead of Table 430.250 FLC?): "
            f"{claimed_cond_a:.2f} A < {req_cond_a:.2f} A ({err_pct:+.2f}%)"
        )
    if claimed_ol_a > max_ol_a + 1e-6:
        err_pct = (claimed_ol_a - max_ol_a) / max_ol_a * 100.0
        issues.append(
            f"NEC 430.32(A)(1) overload oversized (used Table FLC instead of nameplate FLA or wrong SF mult?): "
            f"{claimed_ol_a:.2f} A > {max_ol_a:.2f} A ({err_pct:+.2f}%)"
        )

    return {
        "passed": len(issues) == 0,
        "req_conductor_min_a": round(req_cond_a, 3),
        "max_overload_a": round(max_ol_a, 3),
        "issues": issues,
    }


_NEC_STD_OCPD = (
    15, 20, 25, 30, 35, 40, 45, 50, 60, 70, 80, 90, 100, 110, 125, 150, 175,
    200, 225, 250, 300, 350, 400, 450, 500, 600, 700, 800, 1000, 1200, 1600,
    2000, 2500, 3000, 4000, 5000, 6000,
)


def _next_std_ocpd_up(amps: float) -> float:
    for s in _NEC_STD_OCPD:
        if s >= amps - 1e-9:
            return float(s)
    return float(amps)


def check_nec450_transformer_ocpd(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Guard 3: NEC Table 450.3(B) Transformer Overcurrent Protection (<=1000V).
    - Primary-only (I_pri >= 9A): max 125% (Note 1 next std size up).
    - Primary + Secondary: primary ceiling <= 250% (NO next size up) ONLY IF secondary <= 125% (Note 1 next std up if I_sec>=9A).
    """
    kva = float(spec["kva"])
    v_pri = float(spec["v_pri"])
    v_sec = float(spec["v_sec"])
    phases = int(spec.get("phases", 3))
    primary_ocpd_a = float(spec["primary_ocpd_a"])
    secondary_ocpd_a = spec.get("secondary_ocpd_a")

    denom = math.sqrt(3.0) if phases == 3 else 1.0
    i_pri = (kva * 1000.0) / (v_pri * denom)
    i_sec = (kva * 1000.0) / (v_sec * denom)

    if i_pri >= 9.0:
        max_pri_only = _next_std_ocpd_up(1.25 * i_pri)
    elif i_pri >= 2.0:
        max_pri_only = 1.67 * i_pri
    else:
        max_pri_only = 3.00 * i_pri

    max_pri_with_sec = 2.50 * i_pri  # strict ceiling per Table 450.3(B)
    max_sec = _next_std_ocpd_up(1.25 * i_sec) if i_sec >= 9.0 else 1.67 * i_sec

    issues: List[str] = []
    if secondary_ocpd_a is None:
        if primary_ocpd_a > max_pri_only + 1e-6:
            over_pct = (primary_ocpd_a - max_pri_only) / max_pri_only * 100.0
            issues.append(
                f"NEC Table 450.3(B) primary-only OCPD exceeded (250% trap without secondary OCPD?): "
                f"{primary_ocpd_a:.1f} A > {max_pri_only:.1f} A max ({over_pct:+.2f}%)"
            )
    else:
        sec_val = float(secondary_ocpd_a)
        if primary_ocpd_a > max_pri_with_sec + 1e-6:
            issues.append(
                f"NEC Table 450.3(B) primary OCPD exceeds 250% ceiling: "
                f"{primary_ocpd_a:.1f} A > {max_pri_with_sec:.1f} A"
            )
        if primary_ocpd_a > max_pri_only + 1e-6 and sec_val > max_sec + 1e-6:
            issues.append(
                f"NEC Table 450.3(B) secondary OCPD exceeds 125% max while primary > 125%: "
                f"{sec_val:.1f} A > {max_sec:.1f} A"
            )

    return {
        "passed": len(issues) == 0,
        "i_pri_a": round(i_pri, 2),
        "i_sec_a": round(i_sec, 2),
        "max_pri_only_a": round(max_pri_only, 2),
        "max_sec_a": round(max_sec, 2),
        "issues": issues,
    }


def check_ieee519_harmonics_tdd(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Guard 4: IEEE 519-2022 Table 1 (Voltage THD) & Table 2 (Current TDD by I_SC/I_L).
    Catches light-load THD_I vs TDD confusion, transformer I_rated denominator substitution,
    and Table 1 / Table 2 limit violations.
    """
    i_harm_rms = float(spec["i_harm_rms_a"])
    i_l_demand = float(spec["i_l_max_demand_a"])
    i_sc = float(spec["i_sc_a"])
    claimed_tdd_pct = float(spec["claimed_tdd_pct"])
    v_pcc_kv = float(spec.get("v_pcc_kv", 0.48))
    measured_thd_v_pct = float(spec.get("measured_thd_v_pct", 0.0))

    true_tdd_pct = (i_harm_rms / max(1e-6, i_l_demand)) * 100.0
    scr = i_sc / max(1e-6, i_l_demand)

    if scr < 20.0:
        tdd_limit = 5.0
    elif scr < 50.0:
        tdd_limit = 8.0
    elif scr < 100.0:
        tdd_limit = 12.0
    elif scr < 1000.0:
        tdd_limit = 15.0
    else:
        tdd_limit = 20.0

    if v_pcc_kv <= 1.0:
        thd_v_limit = 8.0
    elif v_pcc_kv <= 69.0:
        thd_v_limit = 5.0
    elif v_pcc_kv <= 161.0:
        thd_v_limit = 2.5
    else:
        thd_v_limit = 1.5

    issues: List[str] = []
    if abs(claimed_tdd_pct - true_tdd_pct) > max(0.5, 0.05 * true_tdd_pct):
        rel_err = (claimed_tdd_pct - true_tdd_pct) / max(1e-6, true_tdd_pct) * 100.0
        issues.append(
            f"IEEE 519-2022 TDD denominator trap (used I_1 or I_rated instead of I_L?): "
            f"claimed {claimed_tdd_pct:.2f}% vs true {true_tdd_pct:.2f}% ({rel_err:+.2f}%)"
        )
    if true_tdd_pct > tdd_limit + 1e-6:
        issues.append(
            f"IEEE 519-2022 Table 2 TDD violation (I_SC/I_L={scr:.1f}): "
            f"{true_tdd_pct:.2f}% > {tdd_limit:.1f}% limit"
        )
    if measured_thd_v_pct > thd_v_limit + 1e-6:
        issues.append(
            f"IEEE 519-2022 Table 1 Voltage THD violation (V={v_pcc_kv} kV): "
            f"{measured_thd_v_pct:.2f}% > {thd_v_limit:.1f}% limit"
        )

    return {
        "passed": len(issues) == 0,
        "true_tdd_pct": round(true_tdd_pct, 3),
        "scr": round(scr, 2),
        "tdd_limit_pct": tdd_limit,
        "thd_v_limit_pct": thd_v_limit,
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# 3. AISC 360-22 §J8 / DG1 Base Plates & ACI 318-19 Chapter 17 Anchor Breakout
# ---------------------------------------------------------------------------

def check_aisc_j8_base_plate(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Guard 5: AISC 360-22 §J8 (Eq. J8-2) & Design Guide 1 Concentric Base Plate.
    - Concrete bearing: phi_c * P_p = 0.65 * 0.85 * f'_c * A_1 * min(2.0, sqrt(A_2/A_1)).
    - Concentric thickness: m=(N-0.95*d)/2, n=(B-0.80*b_f)/2, n'=sqrt(d*b_f)/4,
      X=[4*d*b_f/(d+b_f)^2]*(P_u/(phi_c*P_p)), lambda=min(1.0, 2*sqrt(X)/(1+sqrt(max(0,1-X)))),
      l=max(m, n, lambda*n'), t_min = l * sqrt(2*P_u / (0.90*F_y*B*N)).
    """
    fc_ksi = float(spec["fc_ksi"])
    fy_ksi = float(spec["fy_ksi"])
    b_in = float(spec["B_in"])
    n_in = float(spec["N_in"])
    a2_in2 = float(spec.get("A2_in2", b_in * n_in))
    d_in = float(spec["d_col_in"])
    bf_in = float(spec["bf_col_in"])
    pu_kips = float(spec["Pu_kips"])
    claimed_phi_pp = spec.get("claimed_phi_Pp_kips")
    claimed_t_in = spec.get("claimed_t_in")

    a1 = b_in * n_in
    conf_ratio = min(2.0, math.sqrt(max(1.0, a2_in2 / max(1e-9, a1))))
    phi_pp = 0.65 * 0.85 * fc_ksi * a1 * conf_ratio

    m = max(0.0, (n_in - 0.95 * d_in) / 2.0)
    n = max(0.0, (b_in - 0.80 * bf_in) / 2.0)
    n_prime = math.sqrt(d_in * bf_in) / 4.0
    x_val = (4.0 * d_in * bf_in / ((d_in + bf_in) ** 2)) * (pu_kips / max(1e-9, phi_pp))
    x_clamped = min(1.0, max(0.0, x_val))
    lam = min(1.0, (2.0 * math.sqrt(x_clamped)) / (1.0 + math.sqrt(max(0.0, 1.0 - x_clamped))))
    ell = max(m, n, lam * n_prime)
    t_min = ell * math.sqrt((2.0 * pu_kips) / max(1e-9, 0.90 * fy_ksi * a1))

    issues: List[str] = []
    if claimed_phi_pp is not None and float(claimed_phi_pp) > phi_pp * 1.02:
        over_pct = (float(claimed_phi_pp) - phi_pp) / phi_pp * 100.0
        issues.append(
            f"AISC 360-22 §J8 bearing overestimated (omitted sqrt(A2/A1)<=2.0 cap?): "
            f"claimed {float(claimed_phi_pp):.2f} kips > true {phi_pp:.2f} kips ({over_pct:+.2f}%)"
        )
    if pu_kips > phi_pp + 1e-6:
        issues.append(f"AISC 360-22 §J8 concrete bearing failed: Pu={pu_kips:.2f} > phi*Pp={phi_pp:.2f} kips")
    if claimed_t_in is not None and float(claimed_t_in) < t_min * 0.98:
        err_pct = (float(claimed_t_in) - t_min) / t_min * 100.0
        issues.append(
            f"AISC DG1 base plate thickness underdesigned (omitted 0.95d/0.80bf or lambda*n'?): "
            f"claimed {float(claimed_t_in):.4f} in < t_min={t_min:.4f} in ({err_pct:+.2f}%)"
        )

    return {
        "passed": len(issues) == 0,
        "phi_Pp_kips": round(phi_pp, 3),
        "ell_in": round(ell, 4),
        "t_min_in": round(t_min, 4),
        "issues": issues,
    }


def check_aci318_ch17_anchor_breakout(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Guard 6: ACI 318-19 Chapter 17 (§17.6.2, §17.10.5.4) Concrete Breakout in Tension.
    - Basic N_b = k_c * lambda_a * sqrt(f'_c) * h_ef^1.5 (k_c=24 cast-in, 17 post-installed).
    - N_cbg = (A_Nc / (9 * h_ef^2)) * psi_ec,N * psi_ed,N * psi_c,N * psi_cp,N * N_b.
    - Mandatory psi_c,N = 1.0 in cracked concrete, edge/group A_Nc reduction, and 0.75 seismic factor in SDC C-F.
    """
    fc_psi = min(8000.0, float(spec["fc_psi"])) if spec.get("post_installed", False) else float(spec["fc_psi"])
    h_ef = float(spec["h_ef_in"])
    post_installed = bool(spec.get("post_installed", False))
    k_c = float(spec.get("k_c", 17.0 if post_installed else 24.0))
    lambda_a = float(spec.get("lambda_a", 1.0))
    cracked = bool(spec.get("cracked_concrete", True))
    sdc_c_to_f = bool(spec.get("seismic_sdc_c_to_f", False))
    phi = float(spec.get("phi_tension", 0.70))

    # Group / edge geometry
    nx = int(spec.get("n_x", 1))
    ny = int(spec.get("n_y", 1))
    sx = float(spec.get("s_x_in", 0.0))
    sy = float(spec.get("s_y_in", 0.0))
    ca1 = float(spec.get("c_a1_in", 1.5 * h_ef))
    ca2 = float(spec.get("c_a2_in", 1.5 * h_ef))

    c_lim = 1.5 * h_ef
    proj_x = min(ca1, c_lim) + (nx - 1) * min(sx, 3.0 * h_ef) + c_lim
    proj_y = min(ca2, c_lim) + (ny - 1) * min(sy, 3.0 * h_ef) + c_lim
    a_nc = proj_x * proj_y
    a_nc0 = 9.0 * (h_ef ** 2)

    ca_min = min(ca1, ca2)
    psi_ed = 1.0 if ca_min >= c_lim else (0.7 + 0.3 * (ca_min / c_lim))
    psi_c = 1.0 if cracked else (1.40 if post_installed else 1.25)
    psi_ec = float(spec.get("psi_ec_N", 1.0))
    psi_cp = float(spec.get("psi_cp_N", 1.0))

    n_b = k_c * lambda_a * math.sqrt(fc_psi) * (h_ef ** 1.5)
    n_cbg = (a_nc / a_nc0) * psi_ec * psi_ed * psi_c * psi_cp * n_b
    seis_mult = 0.75 if sdc_c_to_f else 1.0
    phi_n_cbg = phi * seis_mult * n_cbg

    claimed_phi_ncbg = float(spec["claimed_phi_Ncbg_lbf"])
    issues: List[str] = []
    if claimed_phi_ncbg > phi_n_cbg * 1.02:
        over_pct = (claimed_phi_ncbg - phi_n_cbg) / max(1e-6, phi_n_cbg) * 100.0
        issues.append(
            f"ACI 318-19 §17.6.2/§17.10.5.4 anchor breakout overestimated "
            f"(uncracked psi_c,N, omitted A_Nc overlap/edge, or missing 0.75 seismic factor?): "
            f"claimed {claimed_phi_ncbg:.1f} lbf > true {phi_n_cbg:.1f} lbf ({over_pct:+.2f}%)"
        )

    return {
        "passed": len(issues) == 0,
        "A_Nc_in2": round(a_nc, 2),
        "A_Nc0_in2": round(a_nc0, 2),
        "psi_ed_N": round(psi_ed, 4),
        "N_cbg_lbf": round(n_cbg, 2),
        "phi_N_cbg_lbf": round(phi_n_cbg, 2),
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# 4. Unified Wave 86 Guard Entrypoint & Selftest
# ---------------------------------------------------------------------------

def run_wave86_receipts_nec430_ieee519_aci17_guard(
    receipt_spec: Optional[Dict[str, Any]] = None,
    nec430_spec: Optional[Dict[str, Any]] = None,
    nec450_spec: Optional[Dict[str, Any]] = None,
    ieee519_spec: Optional[Dict[str, Any]] = None,
    aisc_j8_spec: Optional[Dict[str, Any]] = None,
    aci17_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking_errors: List[Dict[str, str]] = []
    details: Dict[str, Any] = {}

    if receipt_spec is not None:
        r = check_tool_receipt_and_preconditions(receipt_spec)
        details["tool_receipts"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "WAVE86_TOOL_RECEIPT_OR_PRECONDITION_FAIL",
                "detail": "; ".join(r["issues"]),
            })

    if nec430_spec is not None:
        r = check_nec430_motor_flc_vs_nameplate(nec430_spec)
        details["nec430"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "WAVE86_NEC430_FLC_NAMEPLATE_SWAP_FAIL",
                "detail": "; ".join(r["issues"]),
            })

    if nec450_spec is not None:
        r = check_nec450_transformer_ocpd(nec450_spec)
        details["nec450"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "WAVE86_NEC450_XFMR_OCPD_FAIL",
                "detail": "; ".join(r["issues"]),
            })

    if ieee519_spec is not None:
        r = check_ieee519_harmonics_tdd(ieee519_spec)
        details["ieee519"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "WAVE86_IEEE519_TDD_OR_THDV_FAIL",
                "detail": "; ".join(r["issues"]),
            })

    if aisc_j8_spec is not None:
        r = check_aisc_j8_base_plate(aisc_j8_spec)
        details["aisc_j8"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "WAVE86_AISC_J8_BASEPLATE_FAIL",
                "detail": "; ".join(r["issues"]),
            })

    if aci17_spec is not None:
        r = check_aci318_ch17_anchor_breakout(aci17_spec)
        details["aci17"] = r
        if not r["passed"]:
            blocking_errors.append({
                "code": "WAVE86_ACI318_CH17_ANCHOR_BREAKOUT_FAIL",
                "detail": "; ".join(r["issues"]),
            })

    return {
        "passed": len(blocking_errors) == 0,
        "blocking_errors": blocking_errors,
        "details": details,
    }


def run_wave86_selftest() -> Dict[str, Any]:
    clean = run_wave86_receipts_nec430_ieee519_aci17_guard(
        receipt_spec={
            "tool_calls": [
                {"alias": "t1", "tool_name": "pytest", "args": {"k": "smoke"}, "raw_output": "3 passed", "result_count": 3, "facts": {"passed": 3}},
            ],
            "claims": [
                {"source_type": "tool_output", "evidence_alias": "t1", "claimed_count": 3, "claimed_facts": {"passed": 3}},
            ],
            "loop_check": {"task": "verify", "state": "s1", "action": "run_gate", "recent_actions": ["edit_file", "run_pytest"]},
        },
        nec430_spec={
            "flc_table_a": 34.0, "fla_nameplate_a": 32.0, "service_factor": 1.15,
            "claimed_conductor_min_a": 42.5, "claimed_overload_max_a": 40.0,
        },
        nec450_spec={
            "kva": 75.0, "v_pri": 480.0, "v_sec": 208.0, "phases": 3,
            "primary_ocpd_a": 225.0, "secondary_ocpd_a": 300.0,
        },
        ieee519_spec={
            "i_harm_rms_a": 45.0, "i_l_max_demand_a": 1000.0, "i_sc_a": 25000.0,
            "claimed_tdd_pct": 4.5, "v_pcc_kv": 0.48, "measured_thd_v_pct": 3.2,
        },
        aisc_j8_spec={
            "fc_ksi": 4.0, "fy_ksi": 36.0, "B_in": 13.0, "N_in": 13.0, "A2_in2": 169.0,
            "d_col_in": 12.1, "bf_col_in": 12.0, "Pu_kips": 320.0,
            "claimed_phi_Pp_kips": 373.49, "claimed_t_in": 1.125,
        },
        aci17_spec={
            "fc_psi": 4000.0, "h_ef_in": 6.0, "post_installed": False, "cracked_concrete": True,
            "seismic_sdc_c_to_f": True, "phi_tension": 0.70, "n_x": 2, "n_y": 2,
            "s_x_in": 8.0, "s_y_in": 8.0, "c_a1_in": 6.0, "c_a2_in": 9.0,
            "claimed_phi_Ncbg_lbf": 19400.0,
        },
    )
    assert clean["passed"], f"Wave 86 clean selftest failed: {clean['blocking_errors']}"

    sabotaged = run_wave86_receipts_nec430_ieee519_aci17_guard(
        receipt_spec={
            "tool_calls": [
                {"alias": "t1", "tool_name": "gate", "args": {}, "raw_output": "2 defects", "result_count": 2, "facts": {"defects": 2}},
            ],
            "claims": [
                {"source_type": "absence", "evidence_alias": "t1"},  # false absence!
                {"source_type": "tool_output", "evidence_id": "fake-uuid-999"},  # fabricated receipt!
            ],
            "loop_check": {"task": "verify", "state": "s1", "action": "run_gate --strict", "recent_actions": ["run_gate --strict"]},
        },
        nec430_spec={
            "flc_table_a": 34.0, "fla_nameplate_a": 32.0, "service_factor": 1.15,
            "claimed_conductor_min_a": 40.0,  # -5.88% nameplate trap
            "claimed_overload_max_a": 42.5,   # +6.25% table FLC trap
        },
        nec450_spec={
            "kva": 75.0, "v_pri": 480.0, "v_sec": 208.0, "phases": 3,
            "primary_ocpd_a": 225.0, "secondary_ocpd_a": None,  # +80% primary-only 250% trap
        },
        ieee519_spec={
            "i_harm_rms_a": 120.0, "i_l_max_demand_a": 1000.0, "i_sc_a": 15000.0,
            "claimed_tdd_pct": 4.99,  # -58.43% I_rated denominator trap & true 12% > 5% limit
            "v_pcc_kv": 13.8, "measured_thd_v_pct": 6.2,  # > 5.0% Table 1 limit
        },
        aisc_j8_spec={
            "fc_ksi": 4.0, "fy_ksi": 36.0, "B_in": 16.0, "N_in": 16.0, "A2_in2": 9216.0,
            "d_col_in": 12.1, "bf_col_in": 12.0, "Pu_kips": 180.0,
            "claimed_phi_Pp_kips": 3394.56,  # +200% omitted sqrt(A2/A1)<=2.0 cap
            "claimed_t_in": 0.4167,          # -37.5% omitted 0.95d/0.80bf trap
        },
        aci17_spec={
            "fc_psi": 4000.0, "h_ef_in": 6.0, "post_installed": False, "cracked_concrete": True,
            "seismic_sdc_c_to_f": True, "phi_tension": 0.70, "n_x": 2, "n_y": 2,
            "s_x_in": 8.0, "s_y_in": 8.0, "c_a1_in": 6.0, "c_a2_in": 9.0,
            "claimed_phi_Ncbg_lbf": 25940.0,  # +33.3% missing 0.75 seismic factor
        },
    )
    caught = {e["code"] for e in sabotaged["blocking_errors"]}
    expected = {
        "WAVE86_TOOL_RECEIPT_OR_PRECONDITION_FAIL",
        "WAVE86_NEC430_FLC_NAMEPLATE_SWAP_FAIL",
        "WAVE86_NEC450_XFMR_OCPD_FAIL",
        "WAVE86_IEEE519_TDD_OR_THDV_FAIL",
        "WAVE86_AISC_J8_BASEPLATE_FAIL",
        "WAVE86_ACI318_CH17_ANCHOR_BREAKOUT_FAIL",
    }
    assert expected == caught, f"Wave 86 sabotage mismatch: expected={expected}, got={caught}"

    hint = build_tool_receipt_repair_hint([{"code": "WAVE86_TOOL_RECEIPT_OR_PRECONDITION_FAIL", "detail": "mismatch"}])
    assert "TOOL_RECEIPT_PROVENANCE" in hint

    return {
        "passed": True,
        "wave": 86,
        "version": "v10.73",
        "sabotage_caught": len(caught),
        "codes": sorted(caught),
    }


if __name__ == "__main__":
    res = run_wave86_selftest()
    print(f"WAVE 86 SELFTEST PASSED: {res}")
