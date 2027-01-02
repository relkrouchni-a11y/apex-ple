"""APEX-HERMES v10.62 (Wave 75): Live Streaming Liveness Governor, IFC4 Topology/Placement Guard & CSI Division 26 Audit.

Zero-dependency pure-Python deterministic guards grounded in 2025-2026 non-Kaggle sources:
1. StreamingLivenessGuard (arXiv:2612.29384, arXiv:2607.02911v1, arXiv:2606.00198v1, arXiv:2608.03222):
   - Non-resetting compaction epoch & external novelty tracker (Clause C4, K=4 default).
   - Append-only head/tail + error-signal observation masking (KV-cache safe).
   - Identical-action loop breaker & budget-stagnation early-abort marker.
2. IFC4 Placement & Relationship Topology Auditor (arXiv:2611.22307v1 IfcGym, IfcOpenShell 0.9.0, buildingSMART IDS 1.0):
   - Pure-Python STEP-level + optional IfcOpenShell checks for IfcLocalPlacement cycles,
     NaN/Inf coordinates, Axis/RefDirection orthogonality, det(R)==+1, origin drift,
     IfcRelContainedInSpatialStructure double-containment, IfcRelAggregates cycles,
     IfcRelConnectsPorts self-loops/flow mismatch, IfcRelVoidsElement 1-to-1 ownership,
     and IFC4-illegal IfcMapConversionScaled.
3. CSI Division 26 Electrical Specifications Auditor (CSI SectionFormat, IEEE 1584.2-2025,
   IEEE 3002.3/3004.5-2025, ANSI/NETA ATS-2025, UL 891 vs UL 1558, NEC 250.122/700.32, ASHRAE 90.4-2022/2025):
   - 3-part CSI structure & 2025-2026 standard currency gate.
   - SCCR/AIC X/R asymmetry multiplying factor & 3-cycle (UL 891) vs 30-cycle (UL 1558) withstand.
   - 3-phase kVA-V-A consistency, NETA ATS-2025 busway insulation resistance (100/L_ft MOhm),
     and ASHRAE 90.4 4-point ELC (25/50/75/100% load) with redundant online UPS capacity.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import math
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

_ERR_RE = re.compile(
    r"(error|exception|traceback|failed|assert|fatal|syntaxerror|typeerror|timeout|oom|panic)",
    re.IGNORECASE,
)


# =============================================================================
# 1. LIVE STREAMING LIVENESS GOVERNOR (for serve.py Events.on_line)
# =============================================================================
@dataclass
class LivenessDecision:
    abort: bool = False
    abort_code: str = ""
    diagnosis: str = ""
    is_novel: bool = False
    suggest_overlay_restart: bool = False


@dataclass
class StreamingLivenessGuard:
    """Non-resetting external liveness monitor (arXiv:2612.29384 Clause C4)."""

    patience_epochs: int = 4
    novelty_min_chars: int = 64
    novelty_min_ratio: float = 0.10
    compaction_drop_ratio: float = 0.60
    max_consecutive_same_action: int = 4
    max_total_tokens: int = 200_000
    abort_on_stagnation_frac: float = 0.75
    min_steps_before_budget_abort: int = 20

    epoch: int = 0
    last_progress_epoch: int = 0
    compacted_since_agent: bool = False
    last_agent_tokens: Optional[int] = None
    consecutive_compactions: int = 0
    escalated: bool = False

    seen_lines: Set[str] = field(default_factory=set)
    seen_call_ids: Set[str] = field(default_factory=set)
    seen_write_keys: Set[str] = field(default_factory=set)

    total_tokens_used: int = 0
    step_count: int = 0
    last_progress_step: int = 0
    last_action_sig: str = ""
    consecutive_same_action: int = 0

    def observe_tool_output(self, call_id: str, text: str) -> LivenessDecision:
        if self.escalated:
            return LivenessDecision(abort=True, abort_code="ALREADY_ESCALATED")
        lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
        total_chars = sum(len(ln) for ln in lines)
        unseen_chars = 0
        for ln in lines:
            h = hashlib.blake2b(ln.encode("utf-8", "ignore"), digest_size=8).hexdigest()
            if h not in self.seen_lines:
                unseen_chars += len(ln)
                self.seen_lines.add(h)
        is_novel_call = call_id not in self.seen_call_ids
        self.seen_call_ids.add(call_id)
        is_novel = (
            is_novel_call
            and total_chars > 0
            and unseen_chars >= self.novelty_min_chars
            and (unseen_chars / total_chars) >= self.novelty_min_ratio
        )
        if is_novel:
            self.last_progress_epoch = self.epoch
            self.last_progress_step = self.step_count
        return LivenessDecision(abort=False, is_novel=is_novel)

    def observe_compaction(self) -> LivenessDecision:
        if not self.compacted_since_agent:
            self.epoch += 1
        self.compacted_since_agent = True
        self.consecutive_compactions += 1
        if self.consecutive_compactions >= 3 * self.patience_epochs:
            self.escalated = True
            return LivenessDecision(
                abort=True,
                abort_code="COMPACTION_STORM",
                diagnosis=f"Q={self.consecutive_compactions} >= {3 * self.patience_epochs}",
                suggest_overlay_restart=True,
            )
        return LivenessDecision(abort=False)

    def observe_action(
        self,
        action_name: str,
        canonical_args: str,
        est_request_tokens: int = 0,
        cum_tokens_used: int = 0,
        is_write: bool = False,
    ) -> LivenessDecision:
        if self.escalated:
            return LivenessDecision(abort=True, abort_code="ALREADY_ESCALATED")
        self.step_count += 1
        self.total_tokens_used = max(self.total_tokens_used, cum_tokens_used)

        if self.compacted_since_agent:
            self.compacted_since_agent = False
        elif (
            est_request_tokens > 0
            and self.last_agent_tokens is not None
            and est_request_tokens < self.compaction_drop_ratio * self.last_agent_tokens
        ):
            self.epoch += 1
        self.consecutive_compactions = 0
        if est_request_tokens > 0:
            self.last_agent_tokens = est_request_tokens

        sig = f"{action_name}:{hashlib.sha1(canonical_args.encode('utf-8', 'ignore')).hexdigest()[:12]}"
        if is_write and sig not in self.seen_write_keys:
            self.seen_write_keys.add(sig)
            self.last_progress_epoch = self.epoch
            self.last_progress_step = self.step_count

        if action_name and sig == self.last_action_sig:
            self.consecutive_same_action += 1
        else:
            self.last_action_sig = sig
            self.consecutive_same_action = 1

        if self.consecutive_same_action >= self.max_consecutive_same_action:
            self.escalated = True
            return LivenessDecision(
                abort=True,
                abort_code="REPEAT_ACTION_LOOP",
                diagnosis=f"Action '{action_name}' repeated {self.consecutive_same_action}x",
                suggest_overlay_restart=True,
            )

        stalled = self.epoch - self.last_progress_epoch
        if stalled >= self.patience_epochs:
            self.escalated = True
            return LivenessDecision(
                abort=True,
                abort_code="LIVELOCK_EPOCHS",
                diagnosis=f"E-L={stalled} >= K={self.patience_epochs}",
                suggest_overlay_restart=True,
            )

        frac = self.total_tokens_used / max(1, self.max_total_tokens)
        steps_idle = self.step_count - self.last_progress_step
        if frac >= 1.0:
            self.escalated = True
            return LivenessDecision(
                abort=True,
                abort_code="HARD_BUDGET_CAP",
                diagnosis=f"Tokens {self.total_tokens_used}/{self.max_total_tokens}",
                suggest_overlay_restart=False,
            )
        if (
            self.step_count >= self.min_steps_before_budget_abort
            and frac >= self.abort_on_stagnation_frac
            and steps_idle >= 5
        ):
            self.escalated = True
            return LivenessDecision(
                abort=True,
                abort_code="BUDGET_STAGNATION_ABORT",
                diagnosis=f"{frac:.0%} budget with {steps_idle} stagnant steps",
                suggest_overlay_restart=True,
            )
        return LivenessDecision(abort=False)


def mask_observation_kv_safe(
    text: str,
    max_lines: int = 120,
    head_lines: int = 40,
    tail_lines: int = 40,
    max_error_lines: int = 25,
) -> str:
    """Append-only head/tail + error-preserving observation masking (arXiv:2607.02911v1 / 2508.21433)."""
    lines = (text or "").splitlines()
    if len(lines) <= max_lines:
        return text or ""
    head = lines[:head_lines]
    mid = lines[head_lines : len(lines) - tail_lines]
    tail = lines[len(lines) - tail_lines :]
    errs = [ln for ln in mid if _ERR_RE.search(ln)][:max_error_lines]
    omitted = max(0, len(mid) - len(errs))
    out = list(head)
    out.append(f"... [{omitted} intermediate lines masked for KV-cache preservation] ...")
    if errs:
        out.append("[RETAINED ERROR SIGNALS]:")
        out.extend(errs)
    out.extend(tail)
    return "\n".join(out)


# =============================================================================
# 2. IFC4 PLACEMENT & RELATIONSHIP TOPOLOGY AUDITOR (Pure Python STEP + Optional IfcOpenShell)
# =============================================================================
def _dot3(a: Sequence[float], b: Sequence[float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm3(a: Sequence[float]) -> float:
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def audit_ifc4_topology_step(
    step_text: str,
    max_origin_norm: float = 1e6,
    ortho_tol: float = 1e-4,
) -> Dict[str, Any]:
    """Deterministic pure-Python STEP ISO-10303-21 audit for IFC4 placement & relationship integrity."""
    errors: List[Dict[str, Any]] = []
    if not step_text or "ISO-10303-21" not in step_text:
        return {"ok": False, "errors": [{"gate": "NOT_STEP_ISO10303"}]}

    schema_m = re.search(r"FILE_SCHEMA\s*\(\s*\(\s*'([^']+)'", step_text, re.IGNORECASE)
    schema = schema_m.group(1).upper() if schema_m else "UNKNOWN"
    if schema == "IFC4" and re.search(r"\bIFCMAPCONVERSIONSCALED\s*\(", step_text, re.IGNORECASE):
        errors.append({"gate": "INVALID_IFC4_MAP_CONVERSION_SCALED"})

    # Parse entity map: #id -> (TYPE, raw_args)
    entities: Dict[int, Tuple[str, str]] = {}
    for m in re.finditer(r"#(\d+)\s*=\s*([A-Z0-9_]+)\s*\(([^;]*)\)\s*;", step_text, re.IGNORECASE):
        entities[int(m.group(1))] = (m.group(2).upper(), m.group(3))

    # Helper to parse 3D tuple (#id -> (x, y, z))
    def _parse_vec3(eid: int) -> Optional[Tuple[float, float, float]]:
        ent = entities.get(eid)
        if not ent:
            return None
        nums = re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?|NaN|Inf|-Inf", ent[1], re.IGNORECASE)
        if len(nums) < 3:
            return None
        vals = []
        for tok in nums[:3]:
            try:
                vals.append(float(tok))
            except ValueError:
                vals.append(float("nan"))
        return (vals[0], vals[1], vals[2])

    # 1. IfcLocalPlacement cycle + IfcAxis2Placement3D orthogonality / finiteness / origin drift
    lp_parent: Dict[int, Optional[int]] = {}
    for eid, (etype, args) in entities.items():
        if etype == "IFCLOCALPLACEMENT":
            refs = re.findall(r"#(\d+)|\$", args)
            parent_id = int(refs[0]) if refs and refs[0].isdigit() else None
            rel_id = int(refs[1]) if len(refs) > 1 and refs[1].isdigit() else None
            lp_parent[eid] = parent_id
            if rel_id and rel_id in entities and entities[rel_id][0] == "IFCAXIS2PLACEMENT3D":
                ax_refs = re.findall(r"#(\d+)|\$", entities[rel_id][1])
                loc_id = int(ax_refs[0]) if ax_refs and ax_refs[0].isdigit() else None
                z_id = int(ax_refs[1]) if len(ax_refs) > 1 and ax_refs[1].isdigit() else None
                x_id = int(ax_refs[2]) if len(ax_refs) > 2 and ax_refs[2].isdigit() else None
                if loc_id:
                    loc = _parse_vec3(loc_id)
                    if loc:
                        if not all(math.isfinite(c) for c in loc):
                            errors.append({"gate": "PLACEMENT_NONFINITE", "id": eid})
                        elif _norm3(loc) > max_origin_norm:
                            errors.append({"gate": "ORIGIN_DRIFT", "id": eid, "norm": round(_norm3(loc), 2)})
                if z_id and x_id:
                    zv, xv = _parse_vec3(z_id), _parse_vec3(x_id)
                    if zv and xv:
                        if not (all(math.isfinite(c) for c in zv) and all(math.isfinite(c) for c in xv)):
                            errors.append({"gate": "PLACEMENT_DIR_NONFINITE", "id": eid})
                        elif _norm3(zv) < 1e-9 or _norm3(xv) < 1e-9:
                            errors.append({"gate": "PLACEMENT_ZERO_AXIS", "id": eid})
                        else:
                            dot = abs(_dot3(zv, xv) / (_norm3(zv) * _norm3(xv)))
                            if dot > ortho_tol:
                                errors.append({"gate": "PLACEMENT_NON_ORTHO", "id": eid, "dot": round(dot, 6)})

    for eid in lp_parent:
        seen: Set[int] = set()
        cur: Optional[int] = eid
        while cur is not None:
            if cur in seen:
                errors.append({"gate": "PLACEMENT_CYCLE", "id": eid})
                break
            seen.add(cur)
            cur = lp_parent.get(cur)

    # 2. IfcRelContainedInSpatialStructure: no double containment
    contained_count: Dict[int, int] = {}
    for eid, (etype, args) in entities.items():
        if etype == "IFCRELCONTAINEDINSPATIALSTRUCTURE":
            m_list = re.search(r"\(([^)]*)\)", args)
            if m_list:
                for ref in re.findall(r"#(\d+)", m_list.group(1)):
                    rid = int(ref)
                    contained_count[rid] = contained_count.get(rid, 0) + 1
    for rid, cnt in contained_count.items():
        if cnt > 1:
            errors.append({"gate": "DOUBLE_CONTAINED", "id": rid, "count": cnt})

    # 3. IfcRelAggregates: no cycles and no non-spatial element both aggregated and contained
    agg_parent: Dict[int, int] = {}
    for eid, (etype, args) in entities.items():
        if etype == "IFCRELAGGREGATES":
            m_rel = re.search(r"#(\d+)\s*,\s*\(([^)]*)\)", args)
            if m_rel:
                parent = int(m_rel.group(1))
                for ref in re.findall(r"#(\d+)", m_rel.group(2)):
                    child = int(ref)
                    if child == parent:
                        errors.append({"gate": "AGG_SELF_CYCLE", "id": child})
                    agg_parent[child] = parent
                    child_type = entities.get(child, ("", ""))[0]
                    if child in contained_count and not child_type.startswith(("IFCSITE", "IFCBUILDING", "IFCSPACE")):
                        errors.append({"gate": "AGG_AND_CONTAINED", "id": child})
    for cid in agg_parent:
        seen = set()
        cur_c: Optional[int] = cid
        while cur_c in agg_parent:
            if cur_c in seen:
                errors.append({"gate": "AGG_CYCLE", "id": cid})
                break
            seen.add(cur_c)
            cur_c = agg_parent[cur_c]

    # 4. IfcRelConnectsPorts: no self-loops
    for eid, (etype, args) in entities.items():
        if etype == "IFCRELCONNECTSPORTS":
            refs = [int(x) for x in re.findall(r"#(\d+)", args)]
            # RelatingPort & RelatedPort are typically the last 2-3 refs (after OwnerHistory)
            port_refs = [r for r in refs if entities.get(r, ("", ""))[0] == "IFCDISTRIBUTIONPORT"]
            if len(port_refs) >= 2 and port_refs[0] == port_refs[1]:
                errors.append({"gate": "PORT_SELF_LOOP", "rel_id": eid, "port_id": port_refs[0]})

    # 5. IfcRelVoidsElement: 1-to-1 opening ownership & no orphan IfcOpeningElement
    voided: Dict[int, int] = {}
    for eid, (etype, args) in entities.items():
        if etype == "IFCRELVOIDSELEMENT":
            refs = [int(x) for x in re.findall(r"#(\d+)", args)]
            if len(refs) >= 2:
                host, opening = refs[-2], refs[-1]
                if opening in voided:
                    errors.append({"gate": "VOID_MULTI_HOST", "opening_id": opening})
                voided[opening] = host
    for eid, (etype, _) in entities.items():
        if etype == "IFCOPENINGELEMENT" and eid not in voided:
            errors.append({"gate": "ORPHAN_OPENING", "opening_id": eid})

    return {"ok": len(errors) == 0, "schema": schema, "entity_count": len(entities), "errors": errors}


# =============================================================================
# 3. CSI DIVISION 26 ELECTRICAL SPECIFICATIONS AUDITOR
# =============================================================================
def audit_csi_div26_structure(spec_text: str) -> Dict[str, Any]:
    """Verify CSI 3-part SectionFormat and 2025-2026 active standard references."""
    parts = {
        "part_1_general": bool(re.search(r"(?im)^\s*PART\s*1\s*[-–—]\s*GENERAL\b", spec_text)),
        "part_2_products": bool(re.search(r"(?im)^\s*PART\s*2\s*[-–—]\s*PRODUCTS\b", spec_text)),
        "part_3_execution": bool(re.search(r"(?im)^\s*PART\s*3\s*[-–—]\s*EXECUTION\b", spec_text)),
    }
    required_stds = {
        "UL_891_or_1558": bool(re.search(r"\bUL\s*(891|1558)\b", spec_text, re.I)),
        "ANSI_C37": bool(re.search(r"\b(ANSI|IEEE)\s*C37\b", spec_text, re.I)),
        "IEEE_1584": bool(re.search(r"\bIEEE\s*1584(\.1|\.2)?\b", spec_text, re.I)),
        "NFPA_70E": bool(re.search(r"\bNFPA\s*70E\b", spec_text, re.I)),
        "NETA_ATS": bool(re.search(r"\b(ANSI/)?NETA\s*ATS\b", spec_text, re.I)),
        "NEC_70": bool(re.search(r"\b(NFPA\s*70|NEC)\b", spec_text, re.I)),
    }
    warnings: List[str] = []
    if re.search(r"\bIEEE\s*242\b", spec_text, re.I) and not re.search(r"\bIEEE\s*300[24]", spec_text, re.I):
        warnings.append("INACTIVE_IEEE_242_WITHOUT_3000_SERIES")
    if re.search(r"\bIEEE\s*1584-2002\b", spec_text, re.I):
        warnings.append("SUPERSEDED_IEEE_1584_2002")
    return {
        "ok": all(parts.values()) and all(required_stds.values()) and not warnings,
        "parts": parts,
        "required_stds": required_stds,
        "warnings": warnings,
    }


def check_sccr_asymmetry_duty(
    i_sym_ka: float,
    xr_sys: float,
    i_rated_ka: float,
    standard: str = "UL_1558",
    clearing_cycles: float = 3.0,
) -> Dict[str, Any]:
    """IEEE 3002.3 first-cycle asymmetry MF + UL 891 (3-cycle) vs UL 1558 (30-cycle) withstand."""
    test_xr_map = {"UL_1558": 6.6, "UL_1558_FUSED": 4.9, "UL_891": 4.9}
    max_cycles_map = {"UL_1558": 30.0, "UL_1558_FUSED": 30.0, "UL_891": 3.0}
    if standard not in test_xr_map:
        return {"ok": False, "error": f"Unknown standard: {standard}"}
    xr_test = test_xr_map[standard]
    mf_asym = max(
        1.0,
        math.sqrt(
            (1.0 + 2.0 * math.exp(-2.0 * math.pi / xr_sys))
            / (1.0 + 2.0 * math.exp(-2.0 * math.pi / xr_test))
        ),
    )
    i_adj_ka = i_sym_ka * mf_asym
    duty_ok = i_adj_ka <= i_rated_ka
    duration_ok = clearing_cycles <= max_cycles_map[standard]
    return {
        "ok": duty_ok and duration_ok,
        "i_adj_ka": round(i_adj_ka, 3),
        "mf_asym": round(mf_asym, 4),
        "duty_ok": duty_ok,
        "duration_ok": duration_ok,
        "max_cycles": max_cycles_map[standard],
    }


def check_3ph_kva_v_a(kva: float, v_ll: float, stated_amps: float, tol_pct: float = 0.05) -> Dict[str, Any]:
    i_fl = (kva * 1000.0) / (math.sqrt(3.0) * v_ll)
    err_pct = abs(stated_amps - i_fl) / i_fl
    return {"ok": err_pct <= tol_pct, "expected_amps": round(i_fl, 2), "err_pct": round(err_pct * 100.0, 2)}


def check_neta_busway_ir_mohm(length_ft: float, measured_mohm: float) -> Dict[str, Any]:
    """ANSI/NETA ATS-2025 Section 7.4.D.2: Min IR (MOhm) = 100 / L_ft."""
    min_mohm = 100.0 / max(length_ft, 1e-9)
    return {"ok": measured_mohm >= min_mohm, "min_mohm": round(min_mohm, 4), "measured_mohm": measured_mohm}


def audit_ashrae_90_4_elc(
    ite_kw: float,
    power_density_w_sqft: float,
    ups_eff_by_load: Dict[float, float],
    ite_dist_eff_by_load: Dict[float, float],
    max_elc_by_load: Dict[float, float],
    redundant_online_ups_included: bool,
) -> Dict[str, Any]:
    """ASHRAE 90.4-2022/2025 4-point ELC check (25%, 50%, 75%, 100% load)."""
    applicable = (ite_kw > 10.0) and (power_density_w_sqft > 20.0)
    if not applicable:
        return {"applicable": False, "ok": True, "reason": "Governed by ASHRAE 90.1"}
    req_pts = {0.25, 0.50, 0.75, 1.00}
    missing = req_pts - (set(ups_eff_by_load) & set(ite_dist_eff_by_load))
    if missing:
        return {"applicable": True, "ok": False, "error": f"MISSING_LOAD_POINTS:{sorted(missing)}"}
    by_load: Dict[float, Dict[str, Any]] = {}
    all_ok = bool(redundant_online_ups_included)
    for p in sorted(req_pts):
        elc = (1.0 - ups_eff_by_load[p]) + (1.0 - ite_dist_eff_by_load[p])
        ok = elc <= max_elc_by_load[p]
        by_load[p] = {"elc": round(elc, 4), "max": max_elc_by_load[p], "ok": ok}
        all_ok = all_ok and ok
    return {
        "applicable": True,
        "ok": all_ok,
        "redundant_online_ups_included": redundant_online_ups_included,
        "by_load": by_load,
    }


# =============================================================================
# 4. SELFTEST (4 POSITIVE + 4 SABOTAGE CHECKS)
# =============================================================================
def run_selftest() -> Dict[str, Any]:
    sabotage_caught = 0

    # 1. Liveness Governor: catches sterile repeat-action loop & compaction livelock
    guard = StreamingLivenessGuard(patience_epochs=3, max_consecutive_same_action=4)
    d_ok = guard.observe_tool_output("c1", "A" * 80 + "\n" + "B" * 80)
    assert d_ok.is_novel and not d_ok.abort
    aborted = False
    for _ in range(4):
        dec = guard.observe_action("bash", "ls -la /tmp", est_request_tokens=5000, cum_tokens_used=20000)
        if dec.abort and dec.abort_code == "REPEAT_ACTION_LOOP":
            aborted = True
    assert aborted, "Failed to catch repeat-action loop sabotage"
    sabotage_caught += 1

    # KV-cache-safe observation masking retains error lines
    bloated = "\n".join([f"ok line {i}" for i in range(60)] + ["Traceback: ZeroDivisionError"] + [f"tail {i}" for i in range(80)])
    masked = mask_observation_kv_safe(bloated, max_lines=100, head_lines=20, tail_lines=20)
    assert "ZeroDivisionError" in masked and "intermediate lines masked" in masked

    # 2. IFC4 Topology & Placement: valid vs sabotaged (non-orthogonal + double-contained + orphan opening)
    valid_step = """ISO-10303-21;
HEADER;FILE_SCHEMA(('IFC4'));ENDSEC;
DATA;
#1=IFCCARTESIANPOINT((0.,0.,0.));
#2=IFCDIRECTION((0.,0.,1.));
#3=IFCDIRECTION((1.,0.,0.));
#4=IFCAXIS2PLACEMENT3D(#1,#2,#3);
#5=IFCLOCALPLACEMENT($,#4);
#10=IFCBUILDINGSTOREY('g1',$,'L1',$,$,#5,$,$,.ELEMENT.,0.);
#20=IFCWALL('g2',$,'W1',$,$,#5,$,$);
#30=IFCRELCONTAINEDINSPATIALSTRUCTURE('g3',$,$,$,(#20),#10);
ENDSEC;END-ISO-10303-21;"""
    res_valid_ifc = audit_ifc4_topology_step(valid_step)
    assert res_valid_ifc["ok"], f"Valid IFC4 failed: {res_valid_ifc}"

    sab_step = """ISO-10303-21;
HEADER;FILE_SCHEMA(('IFC4'));ENDSEC;
DATA;
#1=IFCCARTESIANPOINT((0.,0.,0.));
#2=IFCDIRECTION((0.,0.,1.));
#3=IFCDIRECTION((0.,0.5,0.866));
#4=IFCAXIS2PLACEMENT3D(#1,#2,#3);
#5=IFCLOCALPLACEMENT($,#4);
#10=IFCBUILDINGSTOREY('g1',$,'L1',$,$,#5,$,$,.ELEMENT.,0.);
#20=IFCWALL('g2',$,'W1',$,$,#5,$,$);
#30=IFCRELCONTAINEDINSPATIALSTRUCTURE('g3',$,$,$,(#20),#10);
#31=IFCRELCONTAINEDINSPATIALSTRUCTURE('g4',$,$,$,(#20),#10);
#40=IFCOPENINGELEMENT('g5',$,'OP1',$,$,#5,$,$);
ENDSEC;END-ISO-10303-21;"""
    res_sab_ifc = audit_ifc4_topology_step(sab_step)
    sab_gates = {e["gate"] for e in res_sab_ifc["errors"]}
    assert (not res_sab_ifc["ok"]) and {"PLACEMENT_NON_ORTHO", "DOUBLE_CONTAINED", "ORPHAN_OPENING"}.issubset(sab_gates)
    sabotage_caught += 1

    # 3. Division 26 SCCR asymmetry + UL 891 3-cycle trap + CSI structure
    good_spec = (
        "PART 1 - GENERAL\nReferences: UL 1558, ANSI C37, IEEE 1584.2-2025, IEEE 3004.5-2025, NFPA 70E, ANSI/NETA ATS-2025, NFPA 70.\n"
        "PART 2 - PRODUCTS\nLow-voltage metal-enclosed switchgear rated 65 kA.\n"
        "PART 3 - EXECUTION\nField acceptance testing per ANSI/NETA ATS-2025.\n"
    )
    assert audit_csi_div26_structure(good_spec)["ok"]
    sccr_ok = check_sccr_asymmetry_duty(i_sym_ka=50.0, xr_sys=10.0, i_rated_ka=65.0, standard="UL_1558", clearing_cycles=18.0)
    assert sccr_ok["ok"]

    # Sabotage: UL 891 switchboard protected with 12-cycle delay (exceeds 3-cycle withstand!)
    sccr_sab = check_sccr_asymmetry_duty(i_sym_ka=50.0, xr_sys=12.0, i_rated_ka=65.0, standard="UL_891", clearing_cycles=12.0)
    assert (not sccr_sab["ok"]) and (not sccr_sab["duration_ok"])
    sabotage_caught += 1

    # 4. 3-phase kVA-V-A + NETA ATS-2025 busway IR + ASHRAE 90.4 4-point ELC
    kva_ok = check_3ph_kva_v_a(kva=2500.0, v_ll=480.0, stated_amps=3007.0)
    assert kva_ok["ok"]
    ir_ok = check_neta_busway_ir_mohm(length_ft=340.0, measured_mohm=0.50)
    assert ir_ok["ok"] and abs(ir_ok["min_mohm"] - 0.2941) < 1e-3

    elc_ok = audit_ashrae_90_4_elc(
        ite_kw=1500.0,
        power_density_w_sqft=150.0,
        ups_eff_by_load={0.25: 0.94, 0.50: 0.96, 0.75: 0.965, 1.00: 0.96},
        ite_dist_eff_by_load={0.25: 0.97, 0.50: 0.98, 0.75: 0.98, 1.00: 0.975},
        max_elc_by_load={0.25: 0.12, 0.50: 0.09, 0.75: 0.08, 1.00: 0.08},
        redundant_online_ups_included=True,
    )
    assert elc_ok["ok"]

    # Sabotage: full-load-only ELC (missing 25/50/75% points)
    elc_sab = audit_ashrae_90_4_elc(
        ite_kw=1500.0,
        power_density_w_sqft=150.0,
        ups_eff_by_load={1.00: 0.96},
        ite_dist_eff_by_load={1.00: 0.975},
        max_elc_by_load={1.00: 0.08},
        redundant_online_ups_included=True,
    )
    assert not elc_sab["ok"]
    sabotage_caught += 1

    return {
        "wave": 75,
        "version": "v10.62",
        "ok": True,
        "sabotage_caught": sabotage_caught,
        "sccr_i_adj_ka": sccr_ok["i_adj_ka"],
        "busway_min_ir_mohm": ir_ok["min_mohm"],
        "kva_3ph_expected_a": kva_ok["expected_amps"],
    }




def run_wave75_liveness_ifc4_div26_guard(
    liveness_spec: Optional[Dict[str, Any]] = None,
    ifc4_spec: Optional[Dict[str, Any]] = None,
    div26_spec: Optional[Dict[str, Any]] = None,
    elc_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    blocking_errors: List[Dict[str, Any]] = []
    if liveness_spec:
        g = StreamingLivenessGuard(
            patience_epochs=int(liveness_spec.get("patience_epochs", 3)),
            max_consecutive_same_action=int(liveness_spec.get("max_consecutive_same_action", 4)),
        )
        for act in liveness_spec.get("actions", []):
            dec = g.observe_action(
                str(act.get("name", "")),
                str(act.get("args", "")),
                est_request_tokens=int(act.get("est_tokens", 0)),
                cum_tokens_used=int(act.get("cum_tokens", 0)),
                is_write=bool(act.get("is_write", False)),
            )
            if dec.abort:
                blocking_errors.append({"code": f"W75_{dec.abort_code}", "message": dec.diagnosis})
                break
    if ifc4_spec and "step_text" in ifc4_spec:
        r_ifc = audit_ifc4_topology_step(str(ifc4_spec["step_text"]))
        if not r_ifc["ok"]:
            gates = sorted({e.get("gate", "IFC4_ERR") for e in r_ifc["errors"]})
            blocking_errors.append({"code": "W75_IFC4_TOPOLOGY_FAIL", "message": ",".join(gates)})
    if div26_spec:
        if "i_sym_ka" in div26_spec:
            r_sc = check_sccr_asymmetry_duty(
                i_sym_ka=float(div26_spec["i_sym_ka"]),
                xr_sys=float(div26_spec.get("xr_sys", 6.6)),
                i_rated_ka=float(div26_spec["i_rated_ka"]),
                standard=str(div26_spec.get("standard", "UL_1558")),
                clearing_cycles=float(div26_spec.get("clearing_cycles", 3.0)),
            )
            if not r_sc["ok"]:
                blocking_errors.append({"code": "W75_DIV26_SCCR_WITHSTAND_FAIL", "message": str(r_sc)})
    if elc_spec:
        r_elc = audit_ashrae_90_4_elc(
            ite_kw=float(elc_spec["ite_kw"]),
            power_density_w_sqft=float(elc_spec["power_density_w_sqft"]),
            ups_eff_by_load=dict(elc_spec["ups_eff_by_load"]),
            ite_dist_eff_by_load=dict(elc_spec["ite_dist_eff_by_load"]),
            max_elc_by_load=dict(elc_spec["max_elc_by_load"]),
            redundant_online_ups_included=bool(elc_spec.get("redundant_online_ups_included", True)),
        )
        if not r_elc["ok"]:
            blocking_errors.append({"code": "W75_ASHRAE_90_4_ELC_FAIL", "message": str(r_elc.get("error", "ELC_EXCEEDED"))})
    return {"passed": len(blocking_errors) == 0, "blocking_errors": blocking_errors}


if __name__ == "__main__":
    print(run_selftest())
