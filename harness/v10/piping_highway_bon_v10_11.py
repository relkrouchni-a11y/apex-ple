#!/usr/bin/env python3
"""
APEX-HERMES v10.11 (Wave 26) — ASME B31.3 Piping & Joukowsky Water Hammer
+ AASHTO Green Book Highway Geometric Design
+ Execution-Grounded Adaptive Best-of-N, Atomic Rubric & Bias-Aware Bradley-Terry Selector.

Grounded in Cycle #11 non-Kaggle engineering & AI research:
  1. AsmeB313AndWaterHammerVerifier:
     - ASME B31.3 §304.1.2 wall thickness t = P*D / (2*(S*E*W + P*Y)), t_m = t + c,
       12.5% seamless mill under-tolerance (t_nom >= t_m / 0.875), thick-wall branch check
       (t >= D/6 or P/(S*E) > 0.385), and ASME B36.10-2022 NPS-to-OD lookup catching the
       NPS-as-OD under-design trap for NPS <= 12.
     - Joukowsky Water Hammer: elastic-pipe wave speed a, critical closure time T_c = 2*L/a,
       rapid vs slow attenuation, gauge-to-abs downsurge column-separation guard (P_min_abs <= P_vapor),
       and rigid-pipe wave-speed overestimate warning on PVC/HDPE.
  2. AashtoHighwayGeometryVerifier:
     - AASHTO Stopping Sight Distance (US & SI) with percent-vs-decimal G guard & downgrade sign-flip audit.
     - Horizontal Curve R_min (e_max in %) & exact-radian HSO = R*(1 - cos(S/(2*R))) avoiding 28.65 deg/rad trap.
     - Crest & Sag Vertical Curves with mandatory S <= L vs S > L regime switch, L_min = 3*V, & K <= 167 drainage cap.
  3. AdaptiveBestOfNSelector:
     - Semantic Voting (arXiv:2605.08680v1) execution fingerprinting & Occam's-razor cluster selection.
     - Autorubric (arXiv:2603.00077v3) atomic binary rubric scoring with CANNOT_ASSESS skip & clipped penalties.
     - Probabilistic Pivot Tournament (arXiv:2607.05391v2) + Bias-Aware Bradley-Terry (arXiv:2607.02104v1)
       with position intercept kappa & anchor-gated length covariate, plus 3-tier N=1/3/5 early-stopping (arXiv:2603.03800v1).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Literal, Optional, Sequence, Tuple


# =============================================================================
# 1. ASME B31.3 PROCESS PIPING & JOUKOWSKY WATER HAMMER VERIFIER
# =============================================================================


class AsmeB313AndWaterHammerVerifier:
    """Deterministic verifier for ASME B31.3 §304.1.2 wall thickness and Joukowsky transients."""

    # ASME B36.10-2022 Nominal Pipe Size (NPS) -> actual Outside Diameter (in)
    NPS_TO_OD_IN: Dict[float, float] = {
        0.5: 0.840, 0.75: 1.050, 1.0: 1.315, 1.5: 1.900, 2.0: 2.375,
        3.0: 3.500, 4.0: 4.500, 6.0: 6.625, 8.0: 8.625, 10.0: 10.750,
        12.0: 12.750, 14.0: 14.000, 16.0: 16.000, 18.0: 18.000, 20.0: 20.000, 24.0: 24.000,
    }

    @classmethod
    def nps_to_od(cls, nps: float, metric_mm: bool = True) -> float:
        od_in = cls.NPS_TO_OD_IN.get(nps, nps if nps >= 14.0 else None)
        if od_in is None:
            raise ValueError(f"Unsupported NPS={nps}; pass explicit OD or standard NPS.")
        return od_in * 25.4 if metric_mm else od_in

    @classmethod
    def asme_b313_wall_thickness(
        cls,
        P_design: float,
        OD: float,
        S_allow: float,
        E_weld: float = 1.0,
        W_weld: float = 1.0,
        Y_coeff: float = 0.4,
        c_allow: float = 0.0,
        mill_tol_frac: float = 0.125,
        nps_nominal_for_trap_audit: Optional[float] = None,
        metric_mm: bool = True,
    ) -> Dict[str, Any]:
        """ASME B31.3 §304.1.2 Eq. (3a) + Eq. (2) + mill under-tolerance + NPS-as-OD trap check."""
        if P_design <= 0.0 or OD <= 0.0 or S_allow <= 0.0 or not (0.0 < E_weld <= 1.0):
            raise ValueError("Require P_design > 0, OD > 0, S_allow > 0, 0 < E_weld <= 1.0.")
        if not (0.0 <= mill_tol_frac < 0.5):
            raise ValueError(f"Invalid mill_tol_frac={mill_tol_frac}")

        t_p = (P_design * OD) / (2.0 * (S_allow * E_weld * W_weld + P_design * Y_coeff))
        thick_wall_flag = (t_p >= OD / 6.0) or (P_design / (S_allow * E_weld) > 0.385)
        t_m = t_p + c_allow
        t_nom_min = t_m / (1.0 - mill_tol_frac)

        warnings: List[str] = []
        if thick_wall_flag:
            warnings.append("Thick-wall regime (t >= D/6 or P/(S*E) > 0.385): ASME B31.3 §304.1.2(b) applies.")

        trap_underdesign_pct = 0.0
        if nps_nominal_for_trap_audit is not None:
            wrong_od = nps_nominal_for_trap_audit * 25.4 if metric_mm else nps_nominal_for_trap_audit
            t_wrong = (P_design * wrong_od) / (2.0 * (S_allow * E_weld * W_weld + P_design * Y_coeff)) + c_allow
            trap_underdesign_pct = max(0.0, (t_nom_min - t_wrong) / t_nom_min * 100.0)

        return {
            "t_pressure": round(t_p, 4),
            "t_min_required": round(t_m, 4),
            "t_nom_min": round(t_nom_min, 4),
            "thick_wall_check_required": thick_wall_flag,
            "nps_and_mill_tol_trap_underdesign_pct": round(trap_underdesign_pct, 2),
            "warnings": warnings,
        }

    @staticmethod
    def joukowsky_water_hammer(
        rho: float,
        K_fluid: float,
        E_pipe: float,
        ID: float,
        t_wall: float,
        L_pipe: float,
        delta_V: float,
        T_valve: float,
        P_static_gauge: float,
        P_vapor_abs: float = 2339.0,
        P_atm_abs: float = 101325.0,
        nu: float = 0.30,
        restraint: Literal["anchored_throughout", "upstream_only", "expansion_joints"] = "anchored_throughout",
        g: float = 9.80665,
    ) -> Dict[str, Any]:
        """Elastic-pipe Joukowsky surge with critical closure time & column-separation guard."""
        if min(rho, K_fluid, E_pipe, ID, t_wall, L_pipe, T_valve) <= 0.0:
            raise ValueError("Physical pipe/fluid parameters and T_valve must be strictly positive.")
        c1_map = {
            "anchored_throughout": 1.0 - nu ** 2,
            "upstream_only": 1.0 - 0.5 * nu,
            "expansion_joints": 1.0,
        }
        c1 = c1_map[restraint]
        a_rigid = math.sqrt(K_fluid / rho)
        a = a_rigid / math.sqrt(1.0 + (K_fluid / E_pipe) * (ID / t_wall) * c1)
        T_c = 2.0 * L_pipe / a
        rapid = T_valve <= T_c
        dP_jouk = rho * a * abs(delta_V)
        dP_eff = dP_jouk if rapid else dP_jouk * (T_c / T_valve)
        P_peak_gauge = P_static_gauge + dP_eff
        P_min_abs = (P_static_gauge + P_atm_abs) - dP_eff
        col_sep = P_min_abs <= P_vapor_abs

        warnings: List[str] = []
        if col_sep:
            warnings.append(
                f"COLUMN SEPARATION / VACUUM: P_min_abs={P_min_abs/1e5:.3f} bara <= P_vapor={P_vapor_abs/1e5:.4f} bara."
            )
        rigid_overest_factor = a_rigid / a
        if rigid_overest_factor > 2.0:
            warnings.append(
                f"Flexible pipe (a={a:.1f} m/s): assuming rigid acoustic speed ({a_rigid:.0f} m/s) overstates dP by {rigid_overest_factor:.2f}x."
            )

        return {
            "a_elastic_m_s": round(a, 2),
            "a_rigid_m_s": round(a_rigid, 2),
            "rigid_overestimate_factor": round(rigid_overest_factor, 2),
            "T_c_s": round(T_c, 3),
            "regime": "RAPID" if rapid else "SLOW",
            "dP_eff_bar": round(dP_eff / 1e5, 2),
            "dH_eff_m": round((dP_eff / (rho * g)), 2),
            "P_peak_barg": round(P_peak_gauge / 1e5, 2),
            "P_min_bara": round(P_min_abs / 1e5, 3),
            "column_separation": col_sep,
            "warnings": warnings,
        }


# =============================================================================
# 2. AASHTO GREEN BOOK HIGHWAY GEOMETRIC DESIGN VERIFIER
# =============================================================================


class AashtoHighwayGeometryVerifier:
    """Deterministic verifier for AASHTO SSD, Horizontal Curves/HSO, and Crest/Sag Vertical Curves."""

    @staticmethod
    def stopping_sight_distance(
        V: float,
        G_dec: float = 0.0,
        t_s: float = 2.5,
        a: Optional[float] = None,
        units: Literal["US", "SI"] = "US",
    ) -> Dict[str, Any]:
        """AASHTO SSD. G_dec is decimal rise/run (+upgrade, -downgrade). US: mph/ft, SI: km/h/m."""
        if V <= 0.0 or t_s <= 0.0:
            raise ValueError("V and t_s must be positive.")
        if abs(G_dec) >= 0.25:
            raise ValueError(f"G_dec={G_dec} looks like percent; pass decimal rise/run (e.g. -0.06).")

        if units == "US":
            dec = 11.2 if a is None else a
            denom = (dec / 32.2) + G_dec
            if denom <= 0.0:
                raise ValueError(f"Non-positive braking denominator ({denom:.4f}) for G_dec={G_dec}.")
            ssd = 1.47 * V * t_s + (V ** 2) / (30.0 * denom)
            ssd_flipped = 1.47 * V * t_s + (V ** 2) / (30.0 * ((dec / 32.2) - G_dec))
        else:
            dec = 3.4 if a is None else a
            denom = (dec / 9.81) + G_dec
            if denom <= 0.0:
                raise ValueError(f"Non-positive braking denominator ({denom:.4f}) for G_dec={G_dec}.")
            ssd = 0.278 * V * t_s + (V ** 2) / (254.0 * denom)
            ssd_flipped = 0.278 * V * t_s + (V ** 2) / (254.0 * ((dec / 9.81) - G_dec))

        sign_flip_underdesign_pct = max(0.0, (ssd - ssd_flipped) / ssd * 100.0) if G_dec < 0.0 else 0.0
        return {
            "SSD": round(ssd, 2),
            "units": "ft" if units == "US" else "m",
            "downgrade_sign_flip_underdesign_pct": round(sign_flip_underdesign_pct, 2),
        }

    @staticmethod
    def horizontal_curve_and_hso(
        V: float,
        e_max_pct: float,
        f_max: float,
        S_sight: Optional[float] = None,
        R_provided: Optional[float] = None,
        units: Literal["US", "SI"] = "US",
    ) -> Dict[str, Any]:
        """AASHTO minimum horizontal curve radius R_min and exact-radian HSO = R*(1 - cos(S/(2*R)))."""
        if V <= 0.0 or f_max <= 0.0:
            raise ValueError("V and f_max must be positive.")
        warnings: List[str] = []
        if 0.0 < abs(e_max_pct) < 0.25:
            warnings.append(
                f"e_max_pct={e_max_pct} looks like decimal; AASHTO formula expects percent (e.g. 6.0 for 6%)."
            )
        k = 15.0 if units == "US" else 127.0
        r_min = (V ** 2) / (k * (0.01 * e_max_pct + f_max))
        out: Dict[str, Any] = {
            "R_min": round(r_min, 2),
            "units": "ft" if units == "US" else "m",
            "warnings": warnings,
        }
        if S_sight is not None:
            R_use = R_provided if R_provided is not None else r_min
            hso = R_use * (1.0 - math.cos(S_sight / (2.0 * R_use)))
            out["HSO"] = round(hso, 3)
            out["R_used_for_HSO"] = round(R_use, 2)
        return out

    @staticmethod
    def vertical_curve_length(
        G1_pct: float,
        G2_pct: float,
        S_sight: float,
        curve_type: Literal["crest", "sag"],
        V_design: Optional[float] = None,
        curbed_drainage: bool = False,
        units: Literal["US", "SI"] = "US",
    ) -> Dict[str, Any]:
        """AASHTO Crest/Sag vertical curve length with mandatory S <= L vs S > L regime switch."""
        A = abs(G2_pct - G1_pct)
        if A <= 0.0 or S_sight <= 0.0:
            raise ValueError("Algebraic grade difference A and sight distance S must be positive.")
        warnings: List[str] = []
        if A < 0.25:
            warnings.append(f"A={A:.4f} looks like decimal; pass G1_pct, G2_pct in percent (e.g. +2.0, -3.0).")

        if curve_type == "crest":
            C = 2158.0 if units == "US" else 658.0
            L_long = A * (S_sight ** 2) / C
            if S_sight <= L_long:
                L_req, regime = L_long, "S<=L"
            else:
                L_req, regime = 2.0 * S_sight - C / A, "S>L"
        else:
            denom = (400.0 if units == "US" else 120.0) + 3.5 * S_sight
            L_long = A * (S_sight ** 2) / denom
            if S_sight <= L_long:
                L_req, regime = L_long, "S<=L"
            else:
                L_req, regime = 2.0 * S_sight - denom / A, "S>L"

        L_min_speed = (3.0 * V_design) if (V_design is not None and units == "US") else (0.6 * V_design if V_design is not None else 0.0)
        L_design = max(L_req, L_min_speed, 0.0)
        K_val = L_design / A if A > 0.0 else 0.0

        drainage_cap = 167.0 if units == "US" else 51.0
        drainage_warning = curbed_drainage and K_val > drainage_cap
        if drainage_warning:
            warnings.append(
                f"Drainage check: K={K_val:.1f} exceeds curbed max K={drainage_cap:.0f}; add flanking inlets."
            )

        return {
            "A_pct": round(A, 3),
            "regime": regime,
            "L_sight_req": round(L_req, 2),
            "L_design": round(L_design, 2),
            "K": round(K_val, 2),
            "drainage_warning": drainage_warning,
            "warnings": warnings,
        }


# =============================================================================
# 3. EXECUTION-GROUNDED ADAPTIVE BEST-OF-N, ATOMIC RUBRIC & BIAS-AWARE BT
# =============================================================================


@dataclass
class BonCandidate:
    cid: str
    text: str
    det_pass: bool = False
    fingerprint: Optional[Tuple[Any, ...]] = None
    rubric_score: float = 0.0
    neg_flags: List[str] = field(default_factory=list)


class AdaptiveBestOfNSelector:
    """
    Combines Semantic Voting (arXiv:2605.08680v1), Autorubric (arXiv:2603.00077v3),
    Probabilistic Pivot Tournament (arXiv:2607.05391v2), Bias-Aware Bradley-Terry
    (arXiv:2607.02104v1), and N=1/3/5 early stopping (arXiv:2603.03800v1).
    """

    @staticmethod
    def exec_fingerprint(fn: Callable[..., Any], inputs: Sequence[Tuple[Any, ...]], round_dp: int = 6) -> Tuple[Any, ...]:
        fp = []
        for args in inputs:
            try:
                out = fn(*args)
                if isinstance(out, float):
                    out = round(out, round_dp)
                fp.append(("ok", repr(out)))
            except Exception as exc:
                fp.append(("err", type(exc).__name__))
        return tuple(fp)

    @staticmethod
    def atomic_rubric_score(
        verdicts: Dict[str, Literal["MET", "UNMET", "CANNOT_ASSESS"]],
        weights: Dict[str, float],
    ) -> float:
        """Autorubric clipped binary score with CANNOT_ASSESS SKIP and negative penalties."""
        pos_total = 0.0
        score = 0.0
        for cid, status in verdicts.items():
            if status == "CANNOT_ASSESS":
                continue
            w = weights.get(cid, 1.0)
            if w > 0.0:
                pos_total += w
                if status == "MET":
                    score += w
            elif status == "MET":
                score += w
        if pos_total <= 0.0:
            return 0.0
        return max(0.0, min(1.0, score / pos_total))

    @staticmethod
    def cluster_by_fingerprint(cands: Sequence[BonCandidate]) -> List[BonCandidate]:
        """Return shortest candidate (Occam's razor) per distinct execution cluster, all-pass preferred."""
        ok_clusters: Dict[Tuple[Any, ...], List[BonCandidate]] = {}
        all_clusters: Dict[Tuple[Any, ...], List[BonCandidate]] = {}
        for c in cands:
            key = c.fingerprint if c.fingerprint is not None else ("no_fp", c.cid)
            all_clusters.setdefault(key, []).append(c)
            if c.det_pass:
                ok_clusters.setdefault(key, []).append(c)
        pool = ok_clusters or all_clusters
        return [
            min(group, key=lambda x: len(x.text))
            for _, group in sorted(pool.items(), key=lambda kv: -len(kv[1]))
        ]

    @staticmethod
    def _sigmoid(z: float) -> float:
        if z >= 0.0:
            return 1.0 / (1.0 + math.exp(-z))
        ez = math.exp(z)
        return ez / (1.0 + ez)

    @classmethod
    def bias_aware_bt_fit(
        cls,
        n_items: int,
        comparisons: Sequence[Tuple[int, int, float]],
        lengths: Sequence[float],
        debias_length: bool = True,
        lam_theta: float = 1.0,
        lam_bias: float = 0.1,
        steps: int = 100,
        lr: float = 0.15,
    ) -> Dict[str, Any]:
        """L2-regularized Bradley-Terry with position intercept kappa and optional length covariate c_len."""
        log_len = [math.log1p(max(0.0, L)) for L in lengths]
        mean_l = sum(log_len) / max(1, len(log_len))
        x = [v - mean_l for v in log_len]

        theta = [0.0] * n_items
        kappa = 0.0
        c_len = 0.0
        for _ in range(steps):
            g_t = [lam_theta * t for t in theta]
            g_k = lam_bias * kappa
            g_c = lam_bias * c_len
            for a, b, y in comparisons:
                dx = (x[a] - x[b]) if debias_length else 0.0
                p = cls._sigmoid(theta[a] - theta[b] + c_len * dx + kappa)
                err = p - y
                g_t[a] += err
                g_t[b] -= err
                g_k += err
                if debias_length:
                    g_c += err * dx
            for i in range(n_items):
                theta[i] -= lr * g_t[i]
            kappa -= lr * g_k
            if debias_length:
                c_len -= lr * g_c
        return {"theta": theta, "kappa": kappa, "c_len": c_len}

    @classmethod
    def ring_pass_ppt_select(
        cls,
        cands: Sequence[BonCandidate],
        judge_fn: Callable[[BonCandidate, BonCandidate], float],
        k_pivots: int = 2,
        debias_length: bool = False,
        seed: int = 42,
    ) -> Tuple[BonCandidate, Dict[str, Any]]:
        """Probabilistic Pivot Tournament (Hamiltonian Ring + Top-k Pivots) + Bias-Aware BT."""
        n = len(cands)
        if n == 1:
            return cands[0], {"pairs_evaluated": 0, "theta": [0.0]}
        rng = random.Random(seed)
        order = list(range(n))
        rng.shuffle(order)

        seen: set[Tuple[int, int]] = set()
        comps: List[Tuple[int, int, float]] = []
        wins = [0.0] * n
        cnts = [0] * n

        def score_pair(a: int, b: int) -> None:
            key = (min(a, b), max(a, b))
            if a == b or key in seen:
                return
            seen.add(key)
            p_a = judge_fn(cands[a], cands[b])
            comps.append((a, b, p_a))
            wins[a] += p_a
            wins[b] += 1.0 - p_a
            cnts[a] += 1
            cnts[b] += 1

        # Hamiltonian ring pass (each candidate once in A, once in B)
        for t in range(n):
            score_pair(order[t], order[(t + 1) % n])

        if n > 2:
            k = min(k_pivots, n)
            pivots = sorted(range(n), key=lambda i: wins[i] / max(1, cnts[i]), reverse=True)[:k]
            for p in pivots:
                for j in range(n):
                    score_pair(j, p) if rng.random() < 0.5 else score_pair(p, j)

        fit = cls.bias_aware_bt_fit(n, comps, [len(c.text) for c in cands], debias_length=debias_length)
        best_idx = max(range(n), key=lambda i: fit["theta"][i])
        return cands[best_idx], {"pairs_evaluated": len(comps), **fit}

    @classmethod
    def adaptive_select(
        cls,
        generate_fn: Callable[[int], BonCandidate],
        judge_fn: Callable[[BonCandidate, BonCandidate], float],
        tau: float = 0.5,
        n_mid: int = 3,
        n_max: int = 5,
        debias_length: bool = False,
    ) -> Dict[str, Any]:
        """3-tier budget-optimal escalation: N=1 early-stop -> N=3 cluster -> N=5 PPT+BT."""
        pool = [generate_fn(0)]
        if pool[0].det_pass and not pool[0].neg_flags and pool[0].rubric_score >= tau:
            return {"winner": pool[0], "tier": "N1_EARLY_STOP", "samples_used": 1, "pairs_evaluated": 0}

        while len(pool) < n_mid:
            pool.append(generate_fn(len(pool)))
        reps = cls.cluster_by_fingerprint(pool)
        if len(reps) == 1 and reps[0].det_pass and reps[0].rubric_score >= tau:
            return {"winner": reps[0], "tier": "N3_UNANIMOUS_CLUSTER", "samples_used": len(pool), "pairs_evaluated": 0}

        while len(pool) < n_max:
            pool.append(generate_fn(len(pool)))
        reps = cls.cluster_by_fingerprint(pool)
        winner, bt_info = cls.ring_pass_ppt_select(reps, judge_fn, k_pivots=2, debias_length=debias_length)
        return {
            "winner": winner,
            "tier": "N5_PPT_BT",
            "samples_used": len(pool),
            "clusters_compared": len(reps),
            **bt_info,
        }


# =============================================================================
# SELF-TEST SUITE
# =============================================================================


def run_selftest() -> None:
    # 1. ASME B31.3 & Joukowsky Water Hammer
    od_8_mm = AsmeB313AndWaterHammerVerifier.nps_to_od(8.0, metric_mm=True)
    assert abs(od_8_mm - 219.075) < 0.01
    b313 = AsmeB313AndWaterHammerVerifier.asme_b313_wall_thickness(
        P_design=10.0, OD=od_8_mm, S_allow=138.0, E_weld=1.0, W_weld=1.0,
        Y_coeff=0.4, c_allow=3.0, mill_tol_frac=0.125, nps_nominal_for_trap_audit=8.0, metric_mm=True,
    )
    assert abs(b313["t_nom_min"] - 12.2447) < 0.01
    assert abs(b313["nps_and_mill_tol_trap_underdesign_pct"] - 17.07) < 0.1

    wh_pvc = AsmeB313AndWaterHammerVerifier.joukowsky_water_hammer(
        rho=998.2, K_fluid=2.2e9, E_pipe=2.9e9, ID=0.30, t_wall=0.017,
        L_pipe=300.0, delta_V=2.0, T_valve=0.4, P_static_gauge=4.0e5, nu=0.38,
    )
    assert abs(wh_pvc["a_elastic_m_s"] - 420.7) < 1.0
    assert wh_pvc["regime"] == "RAPID" and wh_pvc["column_separation"] is True
    assert wh_pvc["rigid_overestimate_factor"] > 3.5

    # 2. AASHTO Highway Geometric Design
    ssd_down = AashtoHighwayGeometryVerifier.stopping_sight_distance(V=55.0, G_dec=-0.06, units="US")
    assert abs(ssd_down["SSD"] - 552.45) < 0.1
    assert abs(ssd_down["downgrade_sign_flip_underdesign_pct"] - 18.66) < 0.1

    hc = AashtoHighwayGeometryVerifier.horizontal_curve_and_hso(V=55.0, e_max_pct=8.0, f_max=0.13, S_sight=495.0, units="US")
    assert abs(hc["R_min"] - 960.32) < 0.1
    hso_si = AashtoHighwayGeometryVerifier.horizontal_curve_and_hso(V=100.0, e_max_pct=6.0, f_max=0.12, S_sight=160.0, R_provided=300.0, units="SI")
    assert abs(hso_si["HSO"] - 10.604) < 0.01  # exact radians, NOT 572.94 m deg/rad bug!

    crest_short = AashtoHighwayGeometryVerifier.vertical_curve_length(G1_pct=1.0, G2_pct=-1.0, S_sight=570.0, curve_type="crest", units="US")
    assert crest_short["regime"] == "S>L" and abs(crest_short["L_sight_req"] - 61.0) < 0.1

    # 3. Adaptive Best-of-N, Atomic Rubric & Bias-Aware BT
    r_score = AdaptiveBestOfNSelector.atomic_rubric_score(
        {"unit_ok": "MET", "code_ok": "MET", "optional_na": "CANNOT_ASSESS", "incomplete": "UNMET"},
        {"unit_ok": 1.0, "code_ok": 1.0, "optional_na": 1.0, "incomplete": -0.5},
    )
    assert abs(r_score - 1.0) < 1e-9

    # Tier 0 early stop at N=1
    res_n1 = AdaptiveBestOfNSelector.adaptive_select(
        generate_fn=lambda i: BonCandidate(f"c{i}", "clean concise solution", det_pass=True, rubric_score=0.9),
        judge_fn=lambda a, b: 0.5,
    )
    assert res_n1["tier"] == "N1_EARLY_STOP" and res_n1["samples_used"] == 1

    # Tier 2 escalation to N=5 with PPT + Bias-Aware BT (true best is concise c2, verbose c0 is weaker)
    cands_n5 = [
        BonCandidate("c0", "verbose filler " * 40, det_pass=True, fingerprint=(("ok", "1"),), rubric_score=0.4),
        BonCandidate("c1", "medium answer " * 10, det_pass=True, fingerprint=(("ok", "2"),), rubric_score=0.4),
        BonCandidate("c2", "exact concise answer", det_pass=True, fingerprint=(("ok", "3"),), rubric_score=0.8),
        BonCandidate("c3", "exact concise answer + extra", det_pass=True, fingerprint=(("ok", "3"),), rubric_score=0.8),
        BonCandidate("c4", "bad", det_pass=False, fingerprint=(("err", "ValueError"),), rubric_score=0.1),
    ]
    quality = {"c0": 0.2, "c1": 0.5, "c2": 0.95, "c3": 0.9, "c4": 0.0}
    res_n5 = AdaptiveBestOfNSelector.adaptive_select(
        generate_fn=lambda i: cands_n5[i],
        judge_fn=lambda a, b: 0.9 if quality[a.cid] > quality[b.cid] else 0.1,
        debias_length=False,
    )
    assert res_n5["tier"] == "N5_PPT_BT" and res_n5["winner"].cid == "c2"

    print(
        f"wave26_piping_highway_bon_v10_11.py SELFTEST: ALL PASSED "
        f"(b313_trap=-{b313['nps_and_mill_tol_trap_underdesign_pct']:.1f}%, pvc_a={wh_pvc['a_elastic_m_s']}m/s, "
        f"ssd_flip=-{ssd_down['downgrade_sign_flip_underdesign_pct']:.1f}%, hso={hso_si['HSO']}m, "
        f"bon_n1={res_n1['samples_used']}, bon_n5_winner={res_n5['winner'].cid})"
    )


if __name__ == "__main__":
    run_selftest()
