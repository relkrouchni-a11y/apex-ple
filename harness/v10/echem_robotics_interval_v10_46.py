#!/usr/bin/env python3
"""
APEX-HERMES v10.46 — Wave 60 Deterministic Engineering Verifiers & Interval Enclosure Gate
Pure Python stdlib (zero external dependencies).

Modules:
  1. ElectrochemistryAndBatteryVerifier:
     - Nernst equation E = E0 - (R*T/(n*F))*ln(Q) & Gibbs free energy Delta_G = -n*F*E
       with CODATA R=8.314462618, F=96485.33212; traps: ln-vs-log10 (2.3026x),
       inverted Q sign flip, Celsius-vs-Kelvin.
     - Faraday's law m = (I*t*M)/(n*F) (dropped-n trap) & ASTM G102 uniform
       corrosion rate CR = 3.27e-3 * i_corr * EW / rho (mA-vs-uA 1000x trap).
     - Li-ion NsS x NpP battery pack electrical & thermal model: V_pack, Ah_pack,
       Wh_pack, R_pack=(Ns/Np)*R_cell (catches Ns*Np and Np/Ns traps), C-rate,
       discharge terminal voltage V_load=V_ocv-I*R_pack, Joule heat P_heat=I^2*R_pack.
  2. RoboticsKinematicsAndSingularityVerifier:
     - Standard Denavit-Hartenberg (DH) 4x4 homogeneous transform chain with SE(3)
       orthogonality ||R^T R - I||_F and det(R)=+1 invariants + Craig Modified-DH mixup trap.
     - Planar 2R forward kinematics, workspace reachability (|L1-L2| <= r <= L1+L2),
       clamped 2-branch analytical IK, 2x2 Jacobian J, det(J)=L1*L2*sin(q2),
       Yoshikawa manipulability w=|L1*L2*sin(q2)|, singularity detection, and
       static joint torque duality tau = J^T * F_ext (catches J^-1 * F_ext trap).
  3. IntervalArithmeticBoundVerifier:
     - Outward-padded sound interval arithmetic (math.nextafter) for +, -, *, /,
       integer **, sqrt, exp, log with division-by-zero enclosure detection
       (0 in [lo, hi]), AST-allowlisted interval expression evaluator, and
       CERTIFIED / REFUTED / UNSUPPORTED / REJECTED containment gate.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union


R_GAS_J_MOL_K = 8.314462618
FARADAY_C_MOL = 96485.33212
ASTM_G102_K1 = 3.27e-3  # mm*g / (uA*cm*yr)


# ---------------------------------------------------------------------------
# 1. Electrochemistry, ASTM G102 Corrosion & Battery Pack Verifier
# ---------------------------------------------------------------------------

class ElectrochemistryAndBatteryVerifier:
    """Deterministic verifier for Nernst/Gibbs, Faraday/ASTM G102, and Li-ion battery packs."""

    @staticmethod
    def verify_nernst_and_gibbs(
        E0_V: float,
        n_electrons: int,
        Q: float,
        T_K: float = 298.15,
        claimed: Optional[Dict[str, float]] = None,
        abs_tol_V: float = 0.005,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if T_K < 150.0:
            errors.append({
                "code": "WAVE60_ECHEM_BATTERY_FAIL",
                "subcode": "NERNST_CELSIUS_INSTEAD_OF_KELVIN",
                "message": f"Temperature T={T_K} < 150 K; expected absolute Kelvin (e.g. 298.15 K).",
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}
        if n_electrons <= 0 or Q <= 0.0:
            errors.append({
                "code": "WAVE60_ECHEM_BATTERY_FAIL",
                "subcode": "INVALID_NERNST_INPUTS",
                "message": f"Invalid Nernst inputs: n={n_electrons}, Q={Q}.",
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        E_exact = E0_V - (R_GAS_J_MOL_K * T_K / (n_electrons * FARADAY_C_MOL)) * math.log(Q)
        dG_J_mol = -n_electrons * FARADAY_C_MOL * E_exact
        dG0_J_mol = -n_electrons * FARADAY_C_MOL * E0_V

        # Trap references
        E_ln_log10_trap = E0_V - (0.05916 / n_electrons) * math.log(Q)
        E_inv_Q_trap = E0_V + (R_GAS_J_MOL_K * T_K / (n_electrons * FARADAY_C_MOL)) * math.log(Q)

        computed = {
            "E_V": E_exact,
            "delta_G_J_mol": dG_J_mol,
            "delta_G0_J_mol": dG0_J_mol,
        }

        if claimed:
            if "E_V" in claimed:
                c_E = float(claimed["E_V"])
                if abs(c_E - E_ln_log10_trap) < 0.005 and abs(E_ln_log10_trap - E_exact) > 0.01:
                    errors.append({
                        "code": "WAVE60_ECHEM_BATTERY_FAIL",
                        "subcode": "NERNST_LN_VS_LOG10_TRAP",
                        "message": (
                            f"Claimed E={c_E:.4f} V mixes 0.05916/n with ln(Q) instead of log10(Q) "
                            f"(2.3026x error; exact E={E_exact:.4f} V)."
                        ),
                    })
                elif abs(c_E - E_inv_Q_trap) < 0.005 and abs(E_inv_Q_trap - E_exact) > 0.01:
                    errors.append({
                        "code": "WAVE60_ECHEM_BATTERY_FAIL",
                        "subcode": "NERNST_INVERTED_Q_SIGN_TRAP",
                        "message": f"Claimed E={c_E:.4f} V inverted reaction quotient Q (exact E={E_exact:.4f} V).",
                    })
                elif abs(c_E - E_exact) > abs_tol_V:
                    errors.append({
                        "code": "WAVE60_ECHEM_BATTERY_FAIL",
                        "subcode": "NERNST_E_MISMATCH",
                        "message": f"Nernst E mismatch: claimed={c_E:.4f} V, exact={E_exact:.4f} V.",
                    })
            if "delta_G_J_mol" in claimed:
                c_dg = float(claimed["delta_G_J_mol"])
                if abs(c_dg - dG_J_mol) / max(abs(dG_J_mol), 1e-6) > 0.02:
                    errors.append({
                        "code": "WAVE60_ECHEM_BATTERY_FAIL",
                        "subcode": "GIBBS_DG_MISMATCH",
                        "message": f"Delta_G mismatch: claimed={c_dg:.2f} J/mol, exact={dG_J_mol:.2f} J/mol.",
                    })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}

    @staticmethod
    def verify_faraday_and_corrosion(
        faraday: Optional[Dict[str, float]] = None,
        corrosion: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        computed: Dict[str, Any] = {}

        if faraday:
            I = float(faraday["I_A"])
            t = float(faraday["t_s"])
            M = float(faraday["M_g_mol"])
            n = int(faraday["n_electrons"])
            eta = float(faraday.get("eta_F", 1.0))
            m_g = eta * (I * t * M) / (n * FARADAY_C_MOL)
            computed["faraday"] = {"charge_C": I * t, "mass_g": m_g}
            c_m = faraday.get("claimed_mass_g")
            if c_m is not None:
                c_m = float(c_m)
                if n > 1 and abs(c_m - n * m_g) / max(n * m_g, 1e-9) < 0.02:
                    errors.append({
                        "code": "WAVE60_ECHEM_BATTERY_FAIL",
                        "subcode": "FARADAY_DROPPED_N_TRAP",
                        "message": f"Claimed mass {c_m:.4f} g omits electron stoichiometry n={n} (exact={m_g:.4f} g).",
                    })
                elif abs(c_m - m_g) / max(m_g, 1e-9) > rel_tol:
                    errors.append({
                        "code": "WAVE60_ECHEM_BATTERY_FAIL",
                        "subcode": "FARADAY_MASS_MISMATCH",
                        "message": f"Faraday mass mismatch: claimed={c_m:.4f} g, exact={m_g:.4f} g.",
                    })

        if corrosion:
            i_corr = float(corrosion["i_corr_uA_cm2"])
            ew = float(corrosion["EW_g_eq"])
            rho = float(corrosion["rho_g_cm3"])
            cr_mm_yr = ASTM_G102_K1 * i_corr * ew / rho
            computed["corrosion"] = {"CR_mm_yr": cr_mm_yr, "CR_mpy": cr_mm_yr * 39.370079}
            c_cr = corrosion.get("claimed_CR_mm_yr")
            if c_cr is not None:
                c_cr = float(c_cr)
                if abs(c_cr - 1000.0 * cr_mm_yr) / max(1000.0 * cr_mm_yr, 1e-9) < 0.03 or abs(c_cr - cr_mm_yr / 1000.0) / max(cr_mm_yr / 1000.0, 1e-9) < 0.03:
                    errors.append({
                        "code": "WAVE60_ECHEM_BATTERY_FAIL",
                        "subcode": "ASTM_G102_UNIT_1000X_TRAP",
                        "message": f"Claimed CR={c_cr:.6g} mm/yr is off by 1000x (mA vs uA/cm^2 trap; exact={cr_mm_yr:.6g} mm/yr).",
                    })
                elif abs(c_cr - cr_mm_yr) / max(cr_mm_yr, 1e-9) > rel_tol:
                    errors.append({
                        "code": "WAVE60_ECHEM_BATTERY_FAIL",
                        "subcode": "ASTM_G102_CR_MISMATCH",
                        "message": f"Corrosion rate mismatch: claimed={c_cr:.6g}, exact={cr_mm_yr:.6g} mm/yr.",
                    })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}

    @staticmethod
    def verify_battery_pack(
        Ns: int,
        Np: int,
        V_cell_V: float,
        Ah_cell: float,
        R_cell_ohm: float,
        C_rate: float = 1.0,
        claimed: Optional[Dict[str, float]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if Ns <= 0 or Np <= 0 or V_cell_V <= 0 or Ah_cell <= 0 or R_cell_ohm < 0 or C_rate < 0:
            errors.append({
                "code": "WAVE60_ECHEM_BATTERY_FAIL",
                "subcode": "INVALID_BATTERY_INPUTS",
                "message": "Battery pack parameters must be positive.",
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        V_ocv = Ns * V_cell_V
        Ah_pack = Np * Ah_cell
        Wh_pack = V_ocv * Ah_pack
        R_pack = (Ns / float(Np)) * R_cell_ohm
        I_load = C_rate * Ah_pack
        V_load = V_ocv - I_load * R_pack
        P_heat = (I_load ** 2) * R_pack
        P_out = V_load * I_load

        computed = {
            "V_ocv_V": V_ocv,
            "Ah_pack": Ah_pack,
            "Wh_pack": Wh_pack,
            "R_pack_ohm": R_pack,
            "I_load_A": I_load,
            "V_load_V": V_load,
            "P_heat_W": P_heat,
            "P_out_W": P_out,
        }

        if claimed:
            R_wrong_mul = (Ns * Np) * R_cell_ohm
            R_wrong_inv = (Np / float(Ns)) * R_cell_ohm
            if "R_pack_ohm" in claimed:
                c_r = float(claimed["R_pack_ohm"])
                if Np > 1 and abs(c_r - R_wrong_mul) / max(R_wrong_mul, 1e-9) < 0.03:
                    errors.append({
                        "code": "WAVE60_ECHEM_BATTERY_FAIL",
                        "subcode": "PACK_RESISTANCE_NS_TIMES_NP_TRAP",
                        "message": f"Claimed R_pack={c_r:.4f} ohm used Ns*Np*R_cell instead of (Ns/Np)*R_cell={R_pack:.4f} ohm.",
                    })
                elif Ns != Np and abs(c_r - R_wrong_inv) / max(R_wrong_inv, 1e-9) < 0.03:
                    errors.append({
                        "code": "WAVE60_ECHEM_BATTERY_FAIL",
                        "subcode": "PACK_RESISTANCE_INVERTED_TRAP",
                        "message": f"Claimed R_pack={c_r:.4f} ohm used (Np/Ns)*R_cell instead of (Ns/Np)*R_cell={R_pack:.4f} ohm.",
                    })
            if "V_load_V" in claimed:
                c_v = float(claimed["V_load_V"])
                V_charge_sign = V_ocv + I_load * R_pack
                if I_load * R_pack > 0.1 and abs(c_v - V_charge_sign) / V_charge_sign < 0.01:
                    errors.append({
                        "code": "WAVE60_ECHEM_BATTERY_FAIL",
                        "subcode": "BATTERY_DISCHARGE_SIGN_FLIP_TRAP",
                        "message": f"Claimed discharge V_load={c_v:.2f} V added +I*R instead of subtracting -I*R (exact={V_load:.2f} V).",
                    })
            for key, c_val in claimed.items():
                if key in computed:
                    ref = float(computed[key])
                    c_f = float(c_val)
                    if abs(c_f - ref) / max(abs(ref), 1e-9) > rel_tol:
                        errors.append({
                            "code": "WAVE60_ECHEM_BATTERY_FAIL",
                            "subcode": f"BATTERY_MISMATCH_{key.upper()}",
                            "message": f"Battery {key} mismatch: claimed={c_f:.6g}, exact={ref:.6g}.",
                        })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}


# ---------------------------------------------------------------------------
# 2. Robotics Forward/Inverse Kinematics & Singularity Verifier
# ---------------------------------------------------------------------------

class RoboticsKinematicsAndSingularityVerifier:
    """Deterministic verifier for Standard DH SE(3) chains, planar 2R IK/Jacobian, and statics."""

    @staticmethod
    def _mat4_mul(A: List[List[float]], B: List[List[float]]) -> List[List[float]]:
        return [
            [sum(A[i][k] * B[k][j] for k in range(4)) for j in range(4)]
            for i in range(4)
        ]

    @staticmethod
    def _dh_standard(a: float, alpha: float, d: float, theta: float) -> List[List[float]]:
        ct, st = math.cos(theta), math.sin(theta)
        ca, sa = math.cos(alpha), math.sin(alpha)
        return [
            [ct, -st * ca, st * sa, a * ct],
            [st, ct * ca, -ct * sa, a * st],
            [0.0, sa, ca, d],
            [0.0, 0.0, 0.0, 1.0],
        ]

    @staticmethod
    def _dh_modified(a: float, alpha: float, d: float, theta: float) -> List[List[float]]:
        ct, st = math.cos(theta), math.sin(theta)
        ca, sa = math.cos(alpha), math.sin(alpha)
        return [
            [ct, -st, 0.0, a],
            [st * ca, ct * ca, -sa, -sa * d],
            [st * sa, ct * sa, ca, ca * d],
            [0.0, 0.0, 0.0, 1.0],
        ]

    @classmethod
    def verify_dh_chain(
        cls,
        links: Sequence[Dict[str, float]],
        claimed_pos: Optional[Sequence[float]] = None,
        abs_tol_m: float = 0.005,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        T_std = [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
        T_mod = [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
        for lk in links:
            a, alpha, d, theta = float(lk["a"]), float(lk["alpha"]), float(lk["d"]), float(lk["theta"])
            T_std = cls._mat4_mul(T_std, cls._dh_standard(a, alpha, d, theta))
            T_mod = cls._mat4_mul(T_mod, cls._dh_modified(a, alpha, d, theta))

        R = [[T_std[i][j] for j in range(3)] for i in range(3)]
        # R^T R - I Frobenius norm
        rtr_err_sq = 0.0
        for i in range(3):
            for j in range(3):
                dot = sum(R[k][i] * R[k][j] for k in range(3))
                target = 1.0 if i == j else 0.0
                rtr_err_sq += (dot - target) ** 2
        ortho_err = math.sqrt(rtr_err_sq)
        det_R = (
            R[0][0] * (R[1][1] * R[2][2] - R[1][2] * R[2][1])
            - R[0][1] * (R[1][0] * R[2][2] - R[1][2] * R[2][0])
            + R[0][2] * (R[1][0] * R[2][1] - R[1][1] * R[2][0])
        )
        pos_std = [T_std[0][3], T_std[1][3], T_std[2][3]]
        pos_mod = [T_mod[0][3], T_mod[1][3], T_mod[2][3]]

        if ortho_err > 1e-6 or abs(det_R - 1.0) > 1e-6:
            errors.append({
                "code": "WAVE60_ROBOTICS_KINEMATICS_FAIL",
                "subcode": "SE3_ROTATION_INVARIANT_FAIL",
                "message": f"SE(3) invariant violated: ||R^TR-I||_F={ortho_err:.3e}, det(R)={det_R:.6f}.",
            })

        if claimed_pos is not None:
            cp = [float(v) for v in claimed_pos]
            dist_std = math.sqrt(sum((cp[i] - pos_std[i]) ** 2 for i in range(3)))
            dist_mod = math.sqrt(sum((cp[i] - pos_mod[i]) ** 2 for i in range(3)))
            if dist_mod < abs_tol_m and dist_std > 0.02:
                errors.append({
                    "code": "WAVE60_ROBOTICS_KINEMATICS_FAIL",
                    "subcode": "DH_MODIFIED_VS_STANDARD_MIXUP_TRAP",
                    "message": (
                        f"Claimed position {cp} matches Craig Modified DH {pos_mod} "
                        f"instead of Standard DH {pos_std}."
                    ),
                })
            elif dist_std > abs_tol_m:
                errors.append({
                    "code": "WAVE60_ROBOTICS_KINEMATICS_FAIL",
                    "subcode": "DH_FK_POSITION_MISMATCH",
                    "message": f"DH position mismatch: claimed={cp}, exact={pos_std} (err={dist_std:.4f} m).",
                })

        return {
            "passed": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "computed": {"pos_m": pos_std, "ortho_err": ortho_err, "det_R": det_R},
        }

    @staticmethod
    def verify_planar_2r(
        L1: float,
        L2: float,
        q1_rad: Optional[float] = None,
        q2_rad: Optional[float] = None,
        target_xy: Optional[Tuple[float, float]] = None,
        F_ext_N: Optional[Tuple[float, float]] = None,
        require_nonsingular: bool = True,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []
        computed: Dict[str, Any] = {}

        if L1 <= 0 or L2 <= 0:
            errors.append({
                "code": "WAVE60_ROBOTICS_KINEMATICS_FAIL",
                "subcode": "INVALID_LINK_LENGTHS",
                "message": f"Link lengths must be positive: L1={L1}, L2={L2}.",
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {}}

        r_min, r_max = abs(L1 - L2), L1 + L2
        if target_xy is not None:
            tx, ty = float(target_xy[0]), float(target_xy[1])
            r = math.hypot(tx, ty)
            computed["target_r_m"] = r
            if r < r_min - 1e-9 or r > r_max + 1e-9:
                errors.append({
                    "code": "WAVE60_ROBOTICS_KINEMATICS_FAIL",
                    "subcode": "IK_UNREACHABLE_WORKSPACE",
                    "message": f"Target ({tx}, {ty}) at r={r:.4f} m outside workspace [{r_min:.4f}, {r_max:.4f}] m.",
                })
            else:
                c2 = max(-1.0, min(1.0, (tx * tx + ty * ty - L1 * L1 - L2 * L2) / (2.0 * L1 * L2)))
                s2 = math.sqrt(max(0.0, 1.0 - c2 * c2))
                q2_down = math.atan2(s2, c2)
                q1_down = math.atan2(ty, tx) - math.atan2(L2 * s2, L1 + L2 * c2)
                q2_up = math.atan2(-s2, c2)
                q1_up = math.atan2(ty, tx) - math.atan2(-L2 * s2, L1 + L2 * c2)
                computed["ik_elbow_down_rad"] = (q1_down, q2_down)
                computed["ik_elbow_up_rad"] = (q1_up, q2_up)

        if q1_rad is not None and q2_rad is not None:
            x = L1 * math.cos(q1_rad) + L2 * math.cos(q1_rad + q2_rad)
            y = L1 * math.sin(q1_rad) + L2 * math.sin(q1_rad + q2_rad)
            j11 = -L1 * math.sin(q1_rad) - L2 * math.sin(q1_rad + q2_rad)
            j12 = -L2 * math.sin(q1_rad + q2_rad)
            j21 = L1 * math.cos(q1_rad) + L2 * math.cos(q1_rad + q2_rad)
            j22 = L2 * math.cos(q1_rad + q2_rad)
            det_J = L1 * L2 * math.sin(q2_rad)
            w_yosh = abs(det_J)
            singular = abs(math.sin(q2_rad)) < 1e-3

            computed.update({
                "x_m": x, "y_m": y,
                "det_J": det_J, "manipulability_w": w_yosh, "singular": singular,
            })

            if require_nonsingular and singular:
                errors.append({
                    "code": "WAVE60_ROBOTICS_KINEMATICS_FAIL",
                    "subcode": "MANIPULATOR_SINGULARITY",
                    "message": f"Planar 2R manipulator at singularity: sin(q2)={math.sin(q2_rad):.3e}, det(J)={det_J:.3e}.",
                })

            if F_ext_N is not None:
                fx, fy = float(F_ext_N[0]), float(F_ext_N[1])
                tau1 = j11 * fx + j21 * fy
                tau2 = j12 * fx + j22 * fy
                computed["tau_Nm"] = (tau1, tau2)

                if claimed and "tau_Nm" in claimed:
                    ct1, ct2 = float(claimed["tau_Nm"][0]), float(claimed["tau_Nm"][1])
                    # Check J^-1 * F_ext trap
                    if abs(det_J) > 1e-6:
                        inv1 = (j22 * fx - j12 * fy) / det_J
                        inv2 = (-j21 * fx + j11 * fy) / det_J
                        if abs(ct1 - inv1) < 0.25 and abs(ct2 - inv2) < 0.25 and (abs(ct1 - tau1) > 0.5 or abs(ct2 - tau2) > 0.5):
                            errors.append({
                                "code": "WAVE60_ROBOTICS_KINEMATICS_FAIL",
                                "subcode": "STATICS_J_INV_INSTEAD_OF_JT_TRAP",
                                "message": (
                                    f"Claimed torque ({ct1:.2f}, {ct2:.2f}) matches J^-1*F_ext=({inv1:.2f}, {inv2:.2f}) "
                                    f"instead of virtual-work J^T*F_ext=({tau1:.2f}, {tau2:.2f}) N*m."
                                ),
                            })
                    if (
                        abs(ct1 - tau1) / max(abs(tau1), 1e-6) > rel_tol
                        or abs(ct2 - tau2) / max(abs(tau2), 1e-6) > rel_tol
                    ):
                        errors.append({
                            "code": "WAVE60_ROBOTICS_KINEMATICS_FAIL",
                            "subcode": "STATICS_TORQUE_MISMATCH",
                            "message": f"Joint torque mismatch: claimed=({ct1:.3f}, {ct2:.3f}), exact=({tau1:.3f}, {tau2:.3f}) N*m.",
                        })

            if claimed:
                for key in ("x_m", "y_m", "det_J", "manipulability_w"):
                    if key in claimed:
                        ref = float(computed[key])
                        c_f = float(claimed[key])
                        if abs(c_f - ref) / max(abs(ref), 1e-6) > rel_tol:
                            errors.append({
                                "code": "WAVE60_ROBOTICS_KINEMATICS_FAIL",
                                "subcode": f"PLANAR2R_MISMATCH_{key.upper()}",
                                "message": f"Planar 2R {key} mismatch: claimed={c_f:.6g}, exact={ref:.6g}.",
                            })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}


# ---------------------------------------------------------------------------
# 3. Sound Outward-Padded Interval Arithmetic Bound Verifier
# ---------------------------------------------------------------------------

def _pad_down(x: float) -> float:
    return math.nextafter(x, -math.inf) if math.isfinite(x) else x


def _pad_up(x: float) -> float:
    return math.nextafter(x, math.inf) if math.isfinite(x) else x


@dataclass(frozen=True)
class Interval:
    """Outward-padded IEEE-754 interval enclosure [lo, hi]."""
    lo: float
    hi: float

    def __post_init__(self) -> None:
        if math.isnan(self.lo) or math.isnan(self.hi) or self.lo > self.hi:
            raise ValueError(f"Invalid interval: [{self.lo}, {self.hi}]")

    @classmethod
    def exact(cls, val: float) -> Interval:
        return cls(float(val), float(val))

    def contains(self, value: float) -> bool:
        return self.lo <= value <= self.hi

    def width(self) -> float:
        return _pad_up(self.hi - self.lo)

    def _to_iv(self, other: Union[Interval, float, int]) -> Interval:
        return other if isinstance(other, Interval) else Interval.exact(float(other))

    def __add__(self, other: Union[Interval, float, int]) -> Interval:
        o = self._to_iv(other)
        return Interval(_pad_down(self.lo + o.lo), _pad_up(self.hi + o.hi))

    def __radd__(self, other: Union[float, int]) -> Interval:
        return self._to_iv(other) + self

    def __sub__(self, other: Union[Interval, float, int]) -> Interval:
        o = self._to_iv(other)
        return Interval(_pad_down(self.lo - o.hi), _pad_up(self.hi - o.lo))

    def __rsub__(self, other: Union[float, int]) -> Interval:
        return self._to_iv(other) - self

    def __neg__(self) -> Interval:
        return Interval(-self.hi, -self.lo)

    def __mul__(self, other: Union[Interval, float, int]) -> Interval:
        o = self._to_iv(other)
        prods = (self.lo * o.lo, self.lo * o.hi, self.hi * o.lo, self.hi * o.hi)
        return Interval(_pad_down(min(prods)), _pad_up(max(prods)))

    def __rmul__(self, other: Union[float, int]) -> Interval:
        return self._to_iv(other) * self

    def __truediv__(self, other: Union[Interval, float, int]) -> Interval:
        o = self._to_iv(other)
        if o.lo <= 0.0 <= o.hi:
            raise ZeroDivisionError(f"Division by interval containing zero: [{o.lo}, {o.hi}]")
        quots = (self.lo / o.lo, self.lo / o.hi, self.hi / o.lo, self.hi / o.hi)
        return Interval(_pad_down(min(quots)), _pad_up(max(quots)))

    def __rtruediv__(self, other: Union[float, int]) -> Interval:
        return self._to_iv(other) / self

    def __pow__(self, exponent: int) -> Interval:
        if not isinstance(exponent, int):
            raise TypeError("Integer exponent required for **; use exp(log(x)*y) for x > 0.")
        if exponent == 0:
            return Interval(1.0, 1.0)
        if exponent < 0:
            return Interval.exact(1.0) / (self ** (-exponent))
        vals = (self.lo ** exponent, self.hi ** exponent)
        if exponent % 2 == 0 and self.lo <= 0.0 <= self.hi:
            return Interval(0.0, _pad_up(max(vals)))
        return Interval(_pad_down(min(vals)), _pad_up(max(vals)))

    def sqrt(self) -> Interval:
        if self.lo < 0.0:
            raise ValueError(f"sqrt domain error on [{self.lo}, {self.hi}]")
        return Interval(_pad_down(math.sqrt(self.lo)), _pad_up(math.sqrt(self.hi)))

    def exp(self) -> Interval:
        return Interval(max(0.0, _pad_down(math.exp(self.lo))), _pad_up(math.exp(self.hi)))

    def log(self) -> Interval:
        if self.lo <= 0.0:
            raise ValueError(f"log domain error on [{self.lo}, {self.hi}]")
        return Interval(_pad_down(math.log(self.lo)), _pad_up(math.log(self.hi)))


_IV_ALLOWED_AST = (
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Call, ast.Name, ast.Load,
    ast.Constant, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.USub, ast.UAdd,
)


class IntervalArithmeticBoundVerifier:
    """Evaluates an engineering expression over Interval inputs and certifies/refutes claimed outputs."""

    @staticmethod
    def evaluate_expression(expr: str, intervals: Mapping[str, Tuple[float, float]]) -> Interval:
        tree = ast.parse(expr, mode="eval")
        iv_funcs = {
            "sqrt": lambda iv: (iv if isinstance(iv, Interval) else Interval.exact(iv)).sqrt(),
            "exp": lambda iv: (iv if isinstance(iv, Interval) else Interval.exact(iv)).exp(),
            "log": lambda iv: (iv if isinstance(iv, Interval) else Interval.exact(iv)).log(),
        }
        iv_vars = {k: Interval(float(v[0]), float(v[1])) for k, v in intervals.items()}
        for node in ast.walk(tree):
            if not isinstance(node, _IV_ALLOWED_AST):
                raise ValueError(f"Disallowed AST node in interval expr: {type(node).__name__}")
            if isinstance(node, ast.Name) and node.id not in iv_vars and node.id not in iv_funcs:
                raise ValueError(f"Unknown variable/func in interval expr: {node.id!r}")
        code = compile(tree, "<interval_expr>", "eval")
        res = eval(code, {"__builtins__": {}}, {**iv_funcs, **iv_vars})
        return res if isinstance(res, Interval) else Interval.exact(float(res))

    @classmethod
    def verify_enclosure(
        cls,
        expr: str,
        intervals: Mapping[str, Tuple[float, float]],
        claimed: float,
        max_rel_width: Optional[float] = None,
    ) -> Dict[str, Any]:
        errors: List[Dict[str, Any]] = []
        warnings: List[str] = []

        if not math.isfinite(claimed):
            errors.append({
                "code": "WAVE60_INTERVAL_BOUND_FAIL",
                "subcode": "REJECTED_NONFINITE_CLAIM",
                "message": f"REJECTED: claimed value {claimed} is non-finite.",
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {"status": "REJECTED"}}

        try:
            enclosure = cls.evaluate_expression(expr, intervals)
        except ZeroDivisionError as exc:
            errors.append({
                "code": "WAVE60_INTERVAL_BOUND_FAIL",
                "subcode": "INTERVAL_ZERO_DIVISION_ENCLOSURE",
                "message": f"REJECTED: {exc}",
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {"status": "REJECTED"}}
        except (ValueError, TypeError, SyntaxError, OverflowError) as exc:
            errors.append({
                "code": "WAVE60_INTERVAL_BOUND_FAIL",
                "subcode": "INTERVAL_EVAL_ERROR",
                "message": f"REJECTED: {exc}",
            })
            return {"passed": False, "errors": errors, "warnings": warnings, "computed": {"status": "REJECTED"}}

        denom = max(abs(enclosure.lo), abs(enclosure.hi), math.nextafter(0.0, 1.0))
        rel_w = enclosure.width() / denom
        computed = {
            "lo": enclosure.lo,
            "hi": enclosure.hi,
            "width": enclosure.width(),
            "rel_width": rel_w,
            "status": "CERTIFIED",
        }

        if not enclosure.contains(claimed):
            computed["status"] = "REFUTED"
            errors.append({
                "code": "WAVE60_INTERVAL_BOUND_FAIL",
                "subcode": "REFUTED_OUTSIDE_ENCLOSURE",
                "message": f"REFUTED: claim {claimed:.10g} outside sound enclosure [{enclosure.lo:.10g}, {enclosure.hi:.10g}].",
            })
        elif max_rel_width is not None and rel_w > max_rel_width:
            computed["status"] = "UNSUPPORTED"
            errors.append({
                "code": "WAVE60_INTERVAL_BOUND_FAIL",
                "subcode": "UNSUPPORTED_WIDE_ENCLOSURE",
                "message": f"UNSUPPORTED: enclosure relative width {rel_w:.3e} exceeds {max_rel_width:.3e}.",
            })

        return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "computed": computed}


# ---------------------------------------------------------------------------
# 4. Unified Wave 60 Entry Point
# ---------------------------------------------------------------------------

def run_wave60_echem_robotics_interval_guard(
    nernst_spec: Optional[Dict[str, Any]] = None,
    faraday_corrosion_spec: Optional[Dict[str, Any]] = None,
    battery_pack_spec: Optional[Dict[str, Any]] = None,
    dh_chain_spec: Optional[Dict[str, Any]] = None,
    planar_2r_spec: Optional[Dict[str, Any]] = None,
    interval_bound_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Wave 60 gate runner for APEX-HERMES v10.46."""
    blocking_errors: List[Dict[str, Any]] = []
    warnings: List[str] = []
    metrics: Dict[str, Any] = {}

    if nernst_spec:
        res = ElectrochemistryAndBatteryVerifier.verify_nernst_and_gibbs(**nernst_spec)
        metrics["nernst_gibbs"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if faraday_corrosion_spec:
        res = ElectrochemistryAndBatteryVerifier.verify_faraday_and_corrosion(**faraday_corrosion_spec)
        metrics["faraday_corrosion"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if battery_pack_spec:
        res = ElectrochemistryAndBatteryVerifier.verify_battery_pack(**battery_pack_spec)
        metrics["battery_pack"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if dh_chain_spec:
        res = RoboticsKinematicsAndSingularityVerifier.verify_dh_chain(**dh_chain_spec)
        metrics["dh_chain"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if planar_2r_spec:
        res = RoboticsKinematicsAndSingularityVerifier.verify_planar_2r(**planar_2r_spec)
        metrics["planar_2r"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    if interval_bound_spec:
        res = IntervalArithmeticBoundVerifier.verify_enclosure(**interval_bound_spec)
        metrics["interval_bound"] = res["computed"]
        blocking_errors.extend(res["errors"])
        warnings.extend(res["warnings"])

    return {
        "passed": len(blocking_errors) == 0,
        "blocking_errors": blocking_errors,
        "warnings": warnings,
        "metrics": metrics,
    }


# ---------------------------------------------------------------------------
# 5. Self-Tests (Clean Benchmarks + Adversarial Sabotage Traps)
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    # 1. Nernst & Gibbs (Daniell cell clean vs ln-vs-log10 trap)
    r_n_ok = ElectrochemistryAndBatteryVerifier.verify_nernst_and_gibbs(
        E0_V=1.103, n_electrons=2, Q=39.0, T_K=298.15,
        claimed={"E_V": 1.0559, "delta_G_J_mol": -203764.83},
    )
    assert r_n_ok["passed"], f"Clean Nernst failed: {r_n_ok}"

    r_n_sab = ElectrochemistryAndBatteryVerifier.verify_nernst_and_gibbs(
        E0_V=1.103, n_electrons=2, Q=39.0, T_K=298.15,
        claimed={"E_V": 0.9946},
    )
    assert not r_n_sab["passed"]
    assert any(e["subcode"] == "NERNST_LN_VS_LOG10_TRAP" for e in r_n_sab["errors"])

    # 2. Faraday & ASTM G102 (clean vs dropped n & 1000x unit trap)
    r_fc_ok = ElectrochemistryAndBatteryVerifier.verify_faraday_and_corrosion(
        faraday={"I_A": 2.5, "t_s": 3600.0, "M_g_mol": 63.546, "n_electrons": 2, "claimed_mass_g": 2.9637},
        corrosion={"i_corr_uA_cm2": 10.0, "EW_g_eq": 27.9225, "rho_g_cm3": 7.874, "claimed_CR_mm_yr": 0.11596},
    )
    assert r_fc_ok["passed"], f"Clean Faraday/ASTM failed: {r_fc_ok}"

    r_fc_sab = ElectrochemistryAndBatteryVerifier.verify_faraday_and_corrosion(
        faraday={"I_A": 2.5, "t_s": 3600.0, "M_g_mol": 63.546, "n_electrons": 2, "claimed_mass_g": 5.9275},
        corrosion={"i_corr_uA_cm2": 10.0, "EW_g_eq": 27.9225, "rho_g_cm3": 7.874, "claimed_CR_mm_yr": 115.96},
    )
    assert not r_fc_sab["passed"]
    sub_fc = {e["subcode"] for e in r_fc_sab["errors"]}
    assert "FARADAY_DROPPED_N_TRAP" in sub_fc and "ASTM_G102_UNIT_1000X_TRAP" in sub_fc

    # 3. 14S4P Li-ion battery pack (clean vs R_pack = Ns*Np*R_cell trap)
    r_bp_ok = ElectrochemistryAndBatteryVerifier.verify_battery_pack(
        Ns=14, Np=4, V_cell_V=3.60, Ah_cell=5.0, R_cell_ohm=0.020, C_rate=1.5,
        claimed={"V_ocv_V": 50.40, "Ah_pack": 20.0, "Wh_pack": 1008.0, "R_pack_ohm": 0.070, "V_load_V": 48.30, "P_heat_W": 63.0},
    )
    assert r_bp_ok["passed"], f"Clean battery pack failed: {r_bp_ok}"

    r_bp_sab = ElectrochemistryAndBatteryVerifier.verify_battery_pack(
        Ns=14, Np=4, V_cell_V=3.60, Ah_cell=5.0, R_cell_ohm=0.020, C_rate=1.5,
        claimed={"R_pack_ohm": 1.120},
    )
    assert not r_bp_sab["passed"]
    assert any(e["subcode"] == "PACK_RESISTANCE_NS_TIMES_NP_TRAP" for e in r_bp_sab["errors"])

    # 4. Standard DH chain (clean vs Craig Modified-DH mixup)
    dh_link = [{"a": 0.45, "alpha": math.pi / 2.0, "d": 0.12, "theta": math.radians(35.0)}]
    r_dh_ok = RoboticsKinematicsAndSingularityVerifier.verify_dh_chain(
        links=dh_link, claimed_pos=[0.368618, 0.258109, 0.12],
    )
    assert r_dh_ok["passed"], f"Clean DH failed: {r_dh_ok}"

    r_dh_sab = RoboticsKinematicsAndSingularityVerifier.verify_dh_chain(
        links=dh_link, claimed_pos=[0.45, -0.12, 0.0],
    )
    assert not r_dh_sab["passed"]
    assert any(e["subcode"] == "DH_MODIFIED_VS_STANDARD_MIXUP_TRAP" for e in r_dh_sab["errors"])

    # 5. Planar 2R kinematics, Jacobian, static torque J^T*F (clean vs J^-1*F trap + singularity)
    r_2r_ok = RoboticsKinematicsAndSingularityVerifier.verify_planar_2r(
        L1=1.0, L2=0.6, q1_rad=math.pi / 6.0, q2_rad=math.pi / 3.0,
        target_xy=(math.sqrt(3.0) / 2.0, 1.1), F_ext_N=(10.0, -5.0),
        claimed={"x_m": 0.866025, "y_m": 1.1, "det_J": 0.519615, "tau_Nm": (-15.3301, -6.0)},
    )
    assert r_2r_ok["passed"], f"Clean 2R failed: {r_2r_ok}"

    r_2r_sab = RoboticsKinematicsAndSingularityVerifier.verify_planar_2r(
        L1=1.0, L2=0.6, q1_rad=math.pi / 6.0, q2_rad=math.pi / 3.0,
        F_ext_N=(10.0, -5.0), claimed={"tau_Nm": (-5.7735, -6.0819)},
    )
    assert not r_2r_sab["passed"]
    assert any(e["subcode"] == "STATICS_J_INV_INSTEAD_OF_JT_TRAP" for e in r_2r_sab["errors"])

    # 6. Interval arithmetic bound verifier (clean certified, refuted, and zero-division enclosure)
    r_iv_ok = IntervalArithmeticBoundVerifier.verify_enclosure(
        expr="F / A", intervals={"F": (995.0, 1005.0), "A": (0.0099, 0.0101)}, claimed=100000.0, max_rel_width=0.05
    )
    assert r_iv_ok["passed"] and r_iv_ok["computed"]["status"] == "CERTIFIED"

    r_iv_ref = IntervalArithmeticBoundVerifier.verify_enclosure(
        expr="F / A", intervals={"F": (995.0, 1005.0), "A": (0.0099, 0.0101)}, claimed=105000.0
    )
    assert not r_iv_ref["passed"] and r_iv_ref["computed"]["status"] == "REFUTED"

    r_iv_zdiv = IntervalArithmeticBoundVerifier.verify_enclosure(
        expr="1.0 / x", intervals={"x": (-0.1, 0.1)}, claimed=5.0
    )
    assert not r_iv_zdiv["passed"]
    assert any(e["subcode"] == "INTERVAL_ZERO_DIVISION_ENCLOSURE" for e in r_iv_zdiv["errors"])

    # 7. Unified E2E clean
    r_u = run_wave60_echem_robotics_interval_guard(
        nernst_spec=dict(E0_V=1.103, n_electrons=2, Q=39.0, T_K=298.15, claimed={"E_V": 1.0559}),
        battery_pack_spec=dict(Ns=14, Np=4, V_cell_V=3.60, Ah_cell=5.0, R_cell_ohm=0.020, C_rate=1.5),
        planar_2r_spec=dict(L1=1.0, L2=0.6, q1_rad=math.pi / 6.0, q2_rad=math.pi / 3.0, F_ext_N=(10.0, -5.0)),
        interval_bound_spec=dict(expr="F / A", intervals={"F": (995.0, 1005.0), "A": (0.0099, 0.0101)}, claimed=100000.0),
    )
    assert r_u["passed"], f"Unified clean failed: {r_u}"

    print("WAVE 60 (v10.46) ECHEM_BATTERY + ROBOTICS_DH_2R + INTERVAL_ENCLOSURE SELFTEST PASSED")


if __name__ == "__main__":
    _run_selftests()
