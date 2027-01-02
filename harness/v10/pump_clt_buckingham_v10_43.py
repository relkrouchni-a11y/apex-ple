"""
APEX-HERMES v10.43 — Wave 57 Deterministic Verifiers & Buckingham-Pi Dimensional Auditor
========================================================================================
Pure Python stdlib (zero external dependencies). Three orthogonal Stage-2 guards:
  1. PumpNetworkHardyCrossVerifier:
     - Centrifugal pump affinity laws + static-head system curve intersection
       (H_p(Q) = a*(N2/N1)^2 - b*Q^2 vs H_sys(Q) = H_stat + K*Q^2), deadhead check,
       parallel/series identical pumps, and multi-loop Hardy-Cross pipe network
       balancing (Darcy-Weisbach n=2.0 & Hazen-Williams n=1.852) with KCL node check.
     - Catches: Q2 = Q1*(N2/N1) trap when H_stat > 0, Q_par = 2*Q1 trap when K > 0,
       P ~ N^2 vs N^3 trap, and KCL/loop-closure violations on shared pipes.
  2. CompositeLaminateCLTVerifier:
     - Orthotropic lamina [Q] with Maxwell-Betti reciprocity (nu_21/E_2 == nu_12/E_1),
       off-axis [Q_bar(theta)] with Reuter engineering-shear factor (gamma_12 = 2*eps_12),
       Classical Lamination Theory [A], [B], [D] matrices ([B]==0 for symmetric stacks),
       and Tsai-Wu first-ply failure (exact FI + quadratic Strength Ratio SR).
     - Catches: reciprocity violations, dropped Reuter factor of 2, non-zero [B] on
       symmetric stacks, negative X_c/Y_c sign trap, and 1/FI vs true quadratic SR trap.
  3. BuckinghamPiDimensionalVerifier:
     - Exact rational (fractions.Fraction) 7-SI-dimension [M, L, T, I, Theta, N, J]
       AST formula homogeneity checker & Buckingham-Pi nullspace rank/group verifier
       (AI Buckingham 2611.33961, ASTRA 2610.36144, Deliberate Evolution 2606.04360,
       Neuro-symbolic PRM 2608.26329, 2612.01742).
     - Catches: addition/equality dimensional mismatches, non-dimensionless arguments
       to exp/log/sin/cos/tan, wrong Pi-group count, and non-dimensionless claimed Pi.
"""
from __future__ import annotations

import ast
from fractions import Fraction
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


# =============================================================================
# 1. Centrifugal Pump Affinity, Parallel/Series & Hardy-Cross Network Verifier
# =============================================================================

class PumpNetworkHardyCrossVerifier:
    """Deterministic verifier for pump-system curves (static head, parallel/series) and Hardy-Cross loops."""

    @staticmethod
    def verify_pump_system(
        a_shutoff: float,
        b_pump: float,
        h_stat: float,
        k_sys: float,
        n1_rpm: float = 1800.0,
        n2_rpm: Optional[float] = None,
        arrangement: str = "single",  # "single" | "parallel" | "series"
        n_pumps: int = 1,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors: List[str] = []
        if a_shutoff <= 0.0 or b_pump <= 0.0 or k_sys < 0.0 or h_stat < 0.0 or n1_rpm <= 0.0 or n_pumps < 1:
            errors.append("PUMP_INVALID_PARAMS: invalid pump/system curve parameters")
            return {"passed": False, "errors": errors, "computed": {}}

        # Baseline single pump at N1
        if a_shutoff <= h_stat:
            q1 = 0.0
            h1 = a_shutoff
        else:
            q1 = math.sqrt((a_shutoff - h_stat) / (b_pump + k_sys))
            h1 = h_stat + k_sys * (q1 ** 2)

        r_speed = (float(n2_rpm) / n1_rpm) if n2_rpm is not None else 1.0
        a_scaled = a_shutoff * (r_speed ** 2)
        arr = arrangement.lower()

        if arr == "parallel":
            eff_a = a_scaled
            eff_b = b_pump / (n_pumps ** 2)
        elif arr == "series":
            eff_a = n_pumps * a_scaled
            eff_b = n_pumps * b_pump
        else:
            eff_a = a_scaled
            eff_b = b_pump

        deadhead = eff_a <= h_stat
        if deadhead:
            q_op = 0.0
            h_op = eff_a
        else:
            q_op = math.sqrt((eff_a - h_stat) / (eff_b + k_sys))
            h_op = h_stat + k_sys * (q_op ** 2)

        r_dead = math.sqrt(h_stat / a_shutoff) if h_stat < a_shutoff else 1.0
        n_dead_rpm = n1_rpm * r_dead

        computed: Dict[str, Any] = {
            "q1_baseline": q1,
            "h1_baseline": h1,
            "speed_ratio": r_speed,
            "q_op": q_op,
            "h_op": h_op,
            "deadhead": deadhead,
            "n_deadhead_rpm": n_dead_rpm,
        }

        if claimed:
            if "q_op" in claimed:
                c_q = float(claimed["q_op"])
                if abs(c_q - q_op) > rel_tol * max(abs(q_op), 1e-9):
                    naive_speed_q = q1 * r_speed
                    naive_par_q = q1 * n_pumps
                    if n2_rpm is not None and abs(r_speed - 1.0) > 1e-4 and h_stat > 0.0 and abs(c_q - naive_speed_q) <= 0.03 * max(naive_speed_q, 1e-9):
                        errors.append(
                            f"PUMP_STATIC_HEAD_AFFINITY_TRAP: claimed Q={c_q:.4g} used naive Q1*(N2/N1) "
                            f"despite H_stat={h_stat:.4g} > 0 (exact Q_op={q_op:.4g})"
                        )
                    elif arr == "parallel" and n_pumps > 1 and k_sys > 0.0 and abs(c_q - naive_par_q) <= 0.03 * max(naive_par_q, 1e-9):
                        errors.append(
                            f"PUMP_PARALLEL_DOUBLE_FLOW_TRAP: claimed Q={c_q:.4g} assumed {n_pumps}*Q1 "
                            f"on a friction curve K={k_sys:.4g} > 0 (exact Q_par={q_op:.4g})"
                        )
                    else:
                        errors.append(f"PUMP_Q_OP_MISMATCH: claimed={c_q:.4g} vs exact={q_op:.4g}")

            if "power_ratio" in claimed and n2_rpm is not None:
                c_pr = float(claimed["power_ratio"])
                exact_pr = r_speed ** 3
                if abs(c_pr - exact_pr) > rel_tol * max(exact_pr, 1e-9):
                    if abs(c_pr - (r_speed ** 2)) <= 0.03 * (r_speed ** 2):
                        errors.append(
                            f"PUMP_POWER_SQUARE_TRAP: claimed P2/P1={c_pr:.4f} used (N2/N1)^2 instead of "
                            f"(N2/N1)^3={exact_pr:.4f}"
                        )
                    else:
                        errors.append(f"PUMP_POWER_RATIO_MISMATCH: claimed={c_pr:.4f} vs exact={exact_pr:.4f}")

        return {"passed": len(errors) == 0, "errors": errors, "computed": computed}

    @staticmethod
    def verify_hardy_cross(
        pipes: Dict[str, Dict[str, Any]],
        loops: Sequence[Sequence[Tuple[str, int]]],
        node_demands: Dict[str, float],
        n_exp: float = 2.0,
        claimed_flows: Optional[Dict[str, float]] = None,
        max_iter: int = 100,
        tol: float = 1e-7,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        """Solve Hardy-Cross loop flows and verify claimed flows against KCL + loop head-loss closure."""
        errors: List[str] = []
        q = {pid: float(pdata["q_init"]) for pid, pdata in pipes.items()}
        r_map = {pid: float(pdata["r"]) for pid, pdata in pipes.items()}

        # Check KCL on initial flows
        def _kcl_residuals(flow_map: Dict[str, float]) -> Dict[str, float]:
            res = {nd: float(dem) for nd, dem in node_demands.items()}
            for pid, pdata in pipes.items():
                u, v = pdata["u"], pdata["v"]
                qv = flow_map[pid]
                res[u] = res.get(u, 0.0) - qv
                res[v] = res.get(v, 0.0) + qv
            return res

        init_res = _kcl_residuals(q)
        if max((abs(v) for v in init_res.values()), default=0.0) > 1e-4:
            errors.append(f"HARDY_CROSS_INITIAL_KCL_VIOLATION: residuals={init_res}")
            return {"passed": False, "errors": errors, "computed": {}}

        converged = False
        iters = 0
        for it in range(1, max_iter + 1):
            iters = it
            max_loop_hf = 0.0
            for loop in loops:
                num = 0.0
                den = 0.0
                for pid, sign in loop:
                    qi = q[pid] * sign
                    ri = r_map[pid]
                    num += ri * qi * (abs(qi) ** (n_exp - 1.0))
                    den += n_exp * ri * (abs(qi) ** (n_exp - 1.0))
                max_loop_hf = max(max_loop_hf, abs(num))
                if den > 1e-18:
                    dq = -num / den
                    for pid, sign in loop:
                        q[pid] += sign * dq
            if max_loop_hf < tol:
                converged = True
                break

        computed = {"flows": {k: round(v, 6) for k, v in q.items()}, "iterations": iters, "converged": converged}
        if not converged:
            errors.append(f"HARDY_CROSS_NO_CONVERGENCE: did not converge in {max_iter} iterations")

        if claimed_flows is not None:
            c_res = _kcl_residuals(claimed_flows)
            max_c_kcl = max((abs(v) for v in c_res.values()), default=0.0)
            if max_c_kcl > 1e-3:
                errors.append(
                    f"HARDY_CROSS_CLAIMED_KCL_TRAP: claimed flows violate node continuity (max residual={max_c_kcl:.4g})"
                )
            for idx, loop in enumerate(loops):
                hf_sum = sum(
                    r_map[pid] * (claimed_flows[pid] * sign) * (abs(claimed_flows[pid]) ** (n_exp - 1.0))
                    for pid, sign in loop
                )
                if abs(hf_sum) > 0.05:
                    errors.append(
                        f"HARDY_CROSS_LOOP_CLOSURE_TRAP: loop {idx+1} has unbalanced sum(h_f)={hf_sum:.4f} != 0"
                    )
            for pid, q_ex in q.items():
                if pid in claimed_flows:
                    if abs(claimed_flows[pid] - q_ex) > max(rel_tol * max(abs(q_ex), 1.0), 0.1):
                        errors.append(
                            f"HARDY_CROSS_FLOW_MISMATCH({pid}): claimed={claimed_flows[pid]:.4f} vs exact={q_ex:.4f}"
                        )

        return {"passed": len(errors) == 0, "errors": errors, "computed": computed}


# =============================================================================
# 2. Composite Laminate Mechanics (CLT [A][B][D] & Tsai-Wu FPF) Verifier
# =============================================================================

class CompositeLaminateCLTVerifier:
    """Deterministic verifier for orthotropic [Q], off-axis [Q_bar], CLT [A][B][D], and Tsai-Wu FPF."""

    @staticmethod
    def compute_q_and_qbar(
        e1: float, e2: float, g12: float, nu12: float, theta_deg: float = 0.0, nu21_claimed: Optional[float] = None
    ) -> Tuple[List[str], Dict[str, Any]]:
        errors: List[str] = []
        if e1 <= 0.0 or e2 <= 0.0 or g12 <= 0.0:
            return ["CLT_INVALID_MODULI: E1, E2, G12 must be > 0"], {}

        nu21 = nu12 * (e2 / e1)
        if nu21_claimed is not None and abs(nu21_claimed - nu21) > max(0.02 * abs(nu21), 1e-4):
            errors.append(
                f"CLT_MAXWELL_BETTI_RECIPROCITY_TRAP: claimed nu21={nu21_claimed:.6f} violates "
                f"nu21 = nu12*(E2/E1) = {nu21:.6f}"
            )
        delta = 1.0 - nu12 * nu21
        if delta <= 0.0:
            errors.append(f"CLT_NON_POSITIVE_DEFINITE: 1 - nu12*nu21 = {delta:.6f} <= 0")
            return errors, {}

        q11 = e1 / delta
        q22 = e2 / delta
        q12 = (nu12 * e2) / delta
        q66 = g12

        rad = math.radians(theta_deg)
        c, s = math.cos(rad), math.sin(rad)
        c2, s2, c4, s4 = c * c, s * s, c ** 4, s ** 4
        qb11 = q11 * c4 + 2.0 * (q12 + 2.0 * q66) * s2 * c2 + q22 * s4
        qb22 = q11 * s4 + 2.0 * (q12 + 2.0 * q66) * s2 * c2 + q22 * c4
        qb12 = (q11 + q22 - 4.0 * q66) * s2 * c2 + q12 * (s4 + c4)
        qb66 = (q11 + q22 - 2.0 * q12 - 2.0 * q66) * s2 * c2 + q66 * (s4 + c4)
        qb16 = (q11 - q12 - 2.0 * q66) * s * (c ** 3) + (q12 - q22 + 2.0 * q66) * (s ** 3) * c
        qb26 = (q11 - q12 - 2.0 * q66) * (s ** 3) * c + (q12 - q22 + 2.0 * q66) * s * (c ** 3)

        return errors, {
            "nu21": nu21,
            "delta": delta,
            "Q": {"Q11": q11, "Q22": q22, "Q12": q12, "Q66": q66},
            "Q_bar": {"Q11": qb11, "Q22": qb22, "Q12": qb12, "Q66": qb66, "Q16": qb16, "Q26": qb26},
        }

    @classmethod
    def verify_laminate_abd(
        cls,
        e1: float,
        e2: float,
        g12: float,
        nu12: float,
        ply_angles_deg: Sequence[float],
        ply_thickness: float,
        nu21_claimed: Optional[float] = None,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.02,
    ) -> Dict[str, Any]:
        errors, base = cls.compute_q_and_qbar(e1, e2, g12, nu12, 0.0, nu21_claimed=nu21_claimed)
        if not base:
            return {"passed": False, "errors": errors, "computed": {}}

        n = len(ply_angles_deg)
        h = n * ply_thickness
        keys = ("Q11", "Q22", "Q12", "Q66", "Q16", "Q26")
        a_mat = {k: 0.0 for k in keys}
        b_mat = {k: 0.0 for k in keys}
        d_mat = {k: 0.0 for k in keys}

        for idx, ang in enumerate(ply_angles_deg):
            z0 = -0.5 * h + idx * ply_thickness
            z1 = z0 + ply_thickness
            _, qb_res = cls.compute_q_and_qbar(e1, e2, g12, nu12, ang)
            qb = qb_res["Q_bar"]
            for k in keys:
                a_mat[k] += qb[k] * (z1 - z0)
                b_mat[k] += 0.5 * qb[k] * (z1 ** 2 - z0 ** 2)
                d_mat[k] += (1.0 / 3.0) * qb[k] * (z1 ** 3 - z0 ** 3)

        is_symmetric = all(
            abs(ply_angles_deg[i] - ply_angles_deg[n - 1 - i]) < 1e-9 for i in range(n // 2)
        )
        max_abs_b = max(abs(v) for v in b_mat.values())

        computed = {
            "A": a_mat, "B": b_mat, "D": d_mat,
            "is_symmetric": is_symmetric, "max_abs_B": max_abs_b,
        }

        if claimed:
            if "A11" in claimed and abs(float(claimed["A11"]) - a_mat["Q11"]) > rel_tol * abs(a_mat["Q11"]):
                errors.append(f"CLT_A11_MISMATCH: claimed={claimed['A11']} vs exact={a_mat['Q11']:.4f}")
            if "D11" in claimed and abs(float(claimed["D11"]) - d_mat["Q11"]) > rel_tol * abs(d_mat["Q11"]):
                if abs(float(claimed["D11"]) - 3.0 * d_mat["Q11"]) <= 0.03 * (3.0 * d_mat["Q11"]):
                    errors.append(
                        f"CLT_D_OMITTED_ONE_THIRD_TRAP: claimed D11={claimed['D11']} omitted 1/3 factor (exact={d_mat['Q11']:.4f})"
                    )
                else:
                    errors.append(f"CLT_D11_MISMATCH: claimed={claimed['D11']} vs exact={d_mat['Q11']:.4f}")
            if "B11" in claimed:
                c_b11 = float(claimed["B11"])
                if is_symmetric and abs(c_b11) > 1e-3:
                    errors.append(
                        f"CLT_SYMMETRIC_NONZERO_B_TRAP: symmetric laminate must have B_ij == 0 (claimed B11={c_b11})"
                    )
                elif not is_symmetric and abs(c_b11 - b_mat["Q11"]) > rel_tol * max(abs(b_mat["Q11"]), 1e-6):
                    errors.append(f"CLT_B11_MISMATCH: claimed={c_b11} vs exact={b_mat['Q11']:.4f}")

        return {"passed": len(errors) == 0, "errors": errors, "computed": computed}

    @staticmethod
    def verify_tsai_wu(
        sigma1: float,
        sigma2: float,
        tau12: float,
        x_t: float,
        x_c: float,
        y_t: float,
        y_c: float,
        s_shear: float,
        f12_star: float = -0.5,
        claimed: Optional[Dict[str, Any]] = None,
        rel_tol: float = 0.025,
    ) -> Dict[str, Any]:
        errors: List[str] = []
        if x_t <= 0.0 or y_t <= 0.0 or s_shear <= 0.0:
            errors.append("TSAI_WU_INVALID_STRENGTH: X_t, Y_t, S must be > 0")
            return {"passed": False, "errors": errors, "computed": {}}
        if x_c <= 0.0 or y_c <= 0.0:
            errors.append(
                f"TSAI_WU_NEGATIVE_COMPRESSIVE_SIGN_TRAP: X_c={x_c}, Y_c={y_c} must be passed as "
                "positive magnitudes (> 0) for F_1 = 1/X_t - 1/X_c"
            )
            return {"passed": False, "errors": errors, "computed": {}}
        if abs(f12_star) >= 1.0:
            errors.append(f"TSAI_WU_ELLIPSOID_INSTABILITY: |F_12^*|={abs(f12_star)} >= 1.0 violates closed surface")
            return {"passed": False, "errors": errors, "computed": {}}

        f1 = (1.0 / x_t) - (1.0 / x_c)
        f2 = (1.0 / y_t) - (1.0 / y_c)
        f11 = 1.0 / (x_t * x_c)
        f22 = 1.0 / (y_t * y_c)
        f66 = 1.0 / (s_shear ** 2)
        f12 = f12_star * math.sqrt(f11 * f22)

        a_quad = f11 * (sigma1 ** 2) + f22 * (sigma2 ** 2) + f66 * (tau12 ** 2) + 2.0 * f12 * sigma1 * sigma2
        b_lin = f1 * sigma1 + f2 * sigma2
        fi = a_quad + b_lin

        if a_quad > 1e-18:
            sr = (-b_lin + math.sqrt(b_lin * b_lin + 4.0 * a_quad)) / (2.0 * a_quad)
        elif b_lin > 1e-18:
            sr = 1.0 / b_lin
        else:
            sr = math.inf

        computed = {
            "FI": fi, "SR": sr, "safe": fi < 1.0,
            "stability_discriminant": f11 * f22 - f12 * f12,
        }

        if claimed:
            if "FI" in claimed and abs(float(claimed["FI"]) - fi) > max(rel_tol * max(abs(fi), 1e-6), 0.01):
                errors.append(f"TSAI_WU_FI_MISMATCH: claimed FI={claimed['FI']} vs exact={fi:.6f}")
            if "SR" in claimed and math.isfinite(sr):
                c_sr = float(claimed["SR"])
                if abs(c_sr - sr) > rel_tol * sr:
                    inv_fi = (1.0 / fi) if fi > 1e-9 else math.inf
                    if math.isfinite(inv_fi) and abs(c_sr - inv_fi) <= 0.04 * inv_fi and abs(inv_fi - sr) > 0.05 * sr:
                        errors.append(
                            f"TSAI_WU_1_OVER_FI_TRAP: claimed SR={c_sr:.4f} used naive 1/FI={inv_fi:.4f} "
                            f"instead of exact quadratic root SR={sr:.4f}"
                        )
                    else:
                        errors.append(f"TSAI_WU_SR_MISMATCH: claimed SR={c_sr:.4f} vs exact={sr:.4f}")

        return {"passed": len(errors) == 0, "errors": errors, "computed": computed}


# =============================================================================
# 3. Buckingham-Pi Symbolic Dimensional Homogeneity & Nullspace Verifier
# =============================================================================

DimVec = Tuple[Fraction, Fraction, Fraction, Fraction, Fraction, Fraction, Fraction]
DIM_ZERO: DimVec = (Fraction(0),) * 7


class BuckinghamPiDimensionalVerifier:
    """Exact rational 7-SI-dimension [M, L, T, I, Theta, N, J] AST homogeneity & Buckingham-Pi verifier."""

    TRANSCENDENTAL_FUNCS = frozenset({"exp", "log", "ln", "sin", "cos", "tan", "sinh", "cosh", "tanh"})

    @staticmethod
    def to_dimvec(raw: Sequence[Any]) -> DimVec:
        if len(raw) != 7:
            raise ValueError(f"Dimension vector must have 7 SI exponents [M,L,T,I,Theta,N,J], got {len(raw)}")
        return tuple(Fraction(x) for x in raw)  # type: ignore[return-value]

    @staticmethod
    def _add(a: DimVec, b: DimVec) -> DimVec:
        return tuple(x + y for x, y in zip(a, b))  # type: ignore[return-value]

    @staticmethod
    def _sub(a: DimVec, b: DimVec) -> DimVec:
        return tuple(x - y for x, y in zip(a, b))  # type: ignore[return-value]

    @staticmethod
    def _scale(a: DimVec, k: Fraction) -> DimVec:
        return tuple(x * k for x in a)  # type: ignore[return-value]

    @classmethod
    def eval_expr_dim(cls, expr: str, var_dims: Dict[str, DimVec]) -> Tuple[Optional[DimVec], List[str]]:
        errors: List[str] = []
        try:
            tree = ast.parse(expr, mode="eval")
        except SyntaxError as exc:
            return None, [f"DIM_SYNTAX_ERROR: {exc}"]

        def _visit(node: ast.AST) -> Optional[DimVec]:
            if isinstance(node, ast.Expression):
                return _visit(node.body)
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
                return DIM_ZERO
            if isinstance(node, ast.Name):
                if node.id not in var_dims:
                    errors.append(f"DIM_UNKNOWN_VAR: '{node.id}' not in variable dimension table")
                    return None
                return var_dims[node.id]
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
                return _visit(node.operand)
            if isinstance(node, ast.BinOp):
                ld = _visit(node.left)
                rd = _visit(node.right)
                if ld is None or rd is None:
                    return None
                if isinstance(node.op, (ast.Add, ast.Sub)):
                    if ld != rd:
                        errors.append(
                            f"DIM_HOMOGENEITY_ADD_MISMATCH: incompatible dimensions {[str(x) for x in ld]} "
                            f"vs {[str(x) for x in rd]} in '{ast.unparse(node)}'"
                        )
                        return None
                    return ld
                if isinstance(node.op, ast.Mult):
                    return cls._add(ld, rd)
                if isinstance(node.op, ast.Div):
                    return cls._sub(ld, rd)
                if isinstance(node.op, ast.Pow):
                    if rd != DIM_ZERO:
                        errors.append(f"DIM_NON_DIMENSIONLESS_EXPONENT_TRAP: exponent '{ast.unparse(node.right)}' is dimensional")
                        return None
                    # Extract numeric constant exponent
                    try:
                        val = ast.literal_eval(node.right)
                        exp_frac = Fraction(val).limit_denominator(1000)
                    except Exception:
                        if isinstance(node.right, ast.BinOp) and isinstance(node.right.op, ast.Div):
                            exp_frac = Fraction(ast.literal_eval(node.right.left), ast.literal_eval(node.right.right))
                        else:
                            errors.append(f"DIM_NON_CONSTANT_EXPONENT: cannot infer rational exponent '{ast.unparse(node.right)}'")
                            return None
                    return cls._scale(ld, exp_frac)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                fname = node.func.id
                if len(node.args) != 1:
                    errors.append(f"DIM_UNSUPPORTED_ARITY: {fname} expects 1 arg")
                    return None
                ad = _visit(node.args[0])
                if ad is None:
                    return None
                if fname == "sqrt":
                    return cls._scale(ad, Fraction(1, 2))
                if fname == "abs":
                    return ad
                if fname in cls.TRANSCENDENTAL_FUNCS:
                    if ad != DIM_ZERO:
                        errors.append(
                            f"DIM_TRANSCENDENTAL_ARG_TRAP: {fname}({ast.unparse(node.args[0])}) "
                            f"requires dimensionless argument, got {[str(x) for x in ad]}"
                        )
                        return None
                    return DIM_ZERO
            errors.append(f"DIM_UNSUPPORTED_NODE: {type(node).__name__}")
            return None

        res = _visit(tree)
        return res, errors

    @staticmethod
    def dimensional_matrix_rank(dims: Sequence[DimVec]) -> int:
        """Exact rational rank over Q of the 7 x n dimensional matrix."""
        if not dims:
            return 0
        rows = [[dims[c][r] for c in range(len(dims))] for r in range(7)]
        n_cols = len(dims)
        rank = 0
        for col in range(n_cols):
            pivot = None
            for r in range(rank, 7):
                if rows[r][col] != 0:
                    pivot = r
                    break
            if pivot is None:
                continue
            rows[rank], rows[pivot] = rows[pivot], rows[rank]
            pv = rows[rank][col]
            rows[rank] = [x / pv for x in rows[rank]]
            for r in range(7):
                if r != rank and rows[r][col] != 0:
                    fac = rows[r][col]
                    rows[r] = [rows[r][c] - fac * rows[rank][c] for c in range(n_cols)]
            rank += 1
            if rank == 7:
                break
        return rank

    @classmethod
    def verify_dimensional_spec(cls, spec: Dict[str, Any]) -> Dict[str, Any]:
        errors: List[str] = []
        raw_vars = spec.get("variables", {})
        var_dims: Dict[str, DimVec] = {k: cls.to_dimvec(v) for k, v in raw_vars.items()}

        rank = cls.dimensional_matrix_rank(list(var_dims.values()))
        expected_pi_count = len(var_dims) - rank
        computed: Dict[str, Any] = {
            "n_vars": len(var_dims),
            "dim_rank": rank,
            "buckingham_pi_count": expected_pi_count,
            "checked_equations": {},
            "checked_pi_groups": {},
        }

        if "claimed_pi_count" in spec and int(spec["claimed_pi_count"]) != expected_pi_count:
            errors.append(
                f"BUCKINGHAM_PI_COUNT_MISMATCH: claimed {spec['claimed_pi_count']} Pi groups vs exact "
                f"n-r = {len(var_dims)}-{rank} = {expected_pi_count}"
            )

        for eq in spec.get("equations", []):
            if "=" in eq:
                lhs, rhs = eq.split("=", 1)
                ld, le = cls.eval_expr_dim(lhs.strip(), var_dims)
                rd, re_ = cls.eval_expr_dim(rhs.strip(), var_dims)
                errors.extend(le)
                errors.extend(re_)
                if ld is not None and rd is not None and ld != rd:
                    errors.append(
                        f"DIM_EQUATION_LHS_RHS_MISMATCH: '{eq}' has LHS {[str(x) for x in ld]} != RHS {[str(x) for x in rd]}"
                    )
                computed["checked_equations"][eq] = (ld == rd) if (ld is not None and rd is not None) else False
            else:
                d, e = cls.eval_expr_dim(eq.strip(), var_dims)
                errors.extend(e)
                computed["checked_equations"][eq] = (d is not None)

        for pi_name, pi_expr in (spec.get("claimed_pi_groups") or {}).items():
            pd, pe = cls.eval_expr_dim(pi_expr, var_dims)
            errors.extend(pe)
            if pd is not None and pd != DIM_ZERO:
                errors.append(
                    f"BUCKINGHAM_NON_DIMENSIONLESS_PI_TRAP: claimed Pi group '{pi_name}={pi_expr}' "
                    f"has non-zero dimensions {[str(x) for x in pd]}"
                )
            computed["checked_pi_groups"][pi_name] = (pd == DIM_ZERO)

        return {"passed": len(errors) == 0, "errors": errors, "computed": computed}


# =============================================================================
# 4. Unified Wave 57 Guard Entry Point
# =============================================================================

def run_wave57_pump_clt_buckingham_guard(
    pump_spec: Optional[Dict[str, Any]] = None,
    hardy_cross_spec: Optional[Dict[str, Any]] = None,
    clt_laminate_spec: Optional[Dict[str, Any]] = None,
    tsai_wu_spec: Optional[Dict[str, Any]] = None,
    dimensional_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run all active Wave 57 deterministic checks and return standardized guard report."""
    blocking_errors: List[Dict[str, Any]] = []
    details: Dict[str, Any] = {}

    if pump_spec is not None or hardy_cross_spec is not None:
        errs: List[str] = []
        if pump_spec is not None:
            r_p = PumpNetworkHardyCrossVerifier.verify_pump_system(**pump_spec)
            details["pump_system"] = r_p
            errs.extend(r_p["errors"])
        if hardy_cross_spec is not None:
            r_hc = PumpNetworkHardyCrossVerifier.verify_hardy_cross(**hardy_cross_spec)
            details["hardy_cross"] = r_hc
            errs.extend(r_hc["errors"])
        if errs:
            blocking_errors.append({"code": "WAVE57_PUMP_HARDYCROSS_FAIL", "details": errs})

    if clt_laminate_spec is not None or tsai_wu_spec is not None:
        errs_c: List[str] = []
        if clt_laminate_spec is not None:
            r_clt = CompositeLaminateCLTVerifier.verify_laminate_abd(**clt_laminate_spec)
            details["clt_laminate"] = r_clt
            errs_c.extend(r_clt["errors"])
        if tsai_wu_spec is not None:
            r_tw = CompositeLaminateCLTVerifier.verify_tsai_wu(**tsai_wu_spec)
            details["tsai_wu"] = r_tw
            errs_c.extend(r_tw["errors"])
        if errs_c:
            blocking_errors.append({"code": "WAVE57_COMPOSITE_CLT_FAIL", "details": errs_c})

    if dimensional_spec is not None:
        r_dim = BuckinghamPiDimensionalVerifier.verify_dimensional_spec(dimensional_spec)
        details["buckingham_pi_dim"] = r_dim
        if not r_dim["passed"]:
            blocking_errors.append({"code": "WAVE57_BUCKINGHAM_DIM_FAIL", "details": r_dim["errors"]})

    return {
        "passed": len(blocking_errors) == 0,
        "blocking_errors": blocking_errors,
        "details": details,
    }


# =============================================================================
# 5. Self-Test Suite (Verified Benchmarks + Sabotage Traps)
# =============================================================================

def _selftest() -> None:
    # --- 1A. Pump Static-Head Affinity & Parallel Benchmark ---
    r1 = PumpNetworkHardyCrossVerifier.verify_pump_system(
        a_shutoff=60.0, b_pump=0.002, h_stat=30.0, k_sys=0.001,
        n1_rpm=1800.0, n2_rpm=1440.0,
        claimed={"q_op": 52.915, "power_ratio": 0.512},
    )
    assert r1["passed"], f"Pump speed benchmark failed: {r1}"

    # Sabotage 1A-i: Naive Q1*(N2/N1)=80 with H_stat=30 > 0 + P~N^2 trap
    r1_bad = PumpNetworkHardyCrossVerifier.verify_pump_system(
        a_shutoff=60.0, b_pump=0.002, h_stat=30.0, k_sys=0.001,
        n1_rpm=1800.0, n2_rpm=1440.0,
        claimed={"q_op": 80.0, "power_ratio": 0.64},
    )
    assert not r1_bad["passed"]
    assert any("STATIC_HEAD_AFFINITY_TRAP" in e for e in r1_bad["errors"])
    assert any("POWER_SQUARE_TRAP" in e for e in r1_bad["errors"])

    # Sabotage 1A-ii: Parallel double flow trap (200 vs 141.42)
    r1_par_bad = PumpNetworkHardyCrossVerifier.verify_pump_system(
        a_shutoff=60.0, b_pump=0.002, h_stat=30.0, k_sys=0.001,
        arrangement="parallel", n_pumps=2,
        claimed={"q_op": 200.0},
    )
    assert not r1_par_bad["passed"] and any("PARALLEL_DOUBLE_FLOW_TRAP" in e for e in r1_par_bad["errors"])

    # --- 1B. 2-Loop Hardy-Cross Benchmark (7 pipes, 6 nodes, Darcy-Weisbach n=2) ---
    hc_pipes = {
        "p1": {"u": "A", "v": "B", "r": 0.0020, "q_init": 60.0},
        "p2": {"u": "B", "v": "C", "r": 0.0030, "q_init": 45.0},
        "p3": {"u": "C", "v": "D", "r": 0.0040, "q_init": 5.0},
        "p4": {"u": "E", "v": "D", "r": 0.0025, "q_init": 55.0},
        "p5": {"u": "B", "v": "E", "r": 0.0035, "q_init": 15.0},
        "p6": {"u": "A", "v": "F", "r": 0.0015, "q_init": 40.0},
        "p7": {"u": "F", "v": "E", "r": 0.0020, "q_init": 40.0},
    }
    hc_loops = [
        [("p1", 1), ("p5", 1), ("p7", -1), ("p6", -1)],
        [("p2", 1), ("p3", 1), ("p4", -1), ("p5", -1)],
    ]
    hc_demands = {"A": 100.0, "B": 0.0, "C": -40.0, "D": -60.0, "E": 0.0, "F": 0.0}
    r_hc = PumpNetworkHardyCrossVerifier.verify_hardy_cross(
        pipes=hc_pipes, loops=hc_loops, node_demands=hc_demands, n_exp=2.0,
        claimed_flows={"p1": 56.4515, "p2": 47.7645, "p3": 7.7645, "p4": 52.2355, "p5": 8.6870, "p6": 43.5485, "p7": 43.5485},
    )
    assert r_hc["passed"], f"Hardy-Cross benchmark failed: {r_hc}"

    # --- 2A. Composite Laminate T300/5208 [0/90]_s + AS4/3501-6 Tsai-Wu Benchmark ---
    r_clt = CompositeLaminateCLTVerifier.verify_laminate_abd(
        e1=181000.0, e2=10300.0, g12=7170.0, nu12=0.28,
        ply_angles_deg=[0.0, 90.0, 90.0, 0.0], ply_thickness=0.125,
        claimed={"A11": 48039.32, "B11": 0.0, "D11": 1670.60},
    )
    assert r_clt["passed"], f"CLT T300/5208 benchmark failed: {r_clt}"

    # Sabotage 2A: Maxwell-Betti reciprocity + non-zero B on symmetric stack + omitted 1/3 in D
    r_clt_bad = CompositeLaminateCLTVerifier.verify_laminate_abd(
        e1=181000.0, e2=10300.0, g12=7170.0, nu12=0.28,
        ply_angles_deg=[0.0, 90.0, 90.0, 0.0], ply_thickness=0.125,
        nu21_claimed=0.28,
        claimed={"B11": 150.0, "D11": 5011.81},
    )
    assert not r_clt_bad["passed"]
    assert any("RECIPROCITY_TRAP" in e for e in r_clt_bad["errors"])
    assert any("SYMMETRIC_NONZERO_B_TRAP" in e for e in r_clt_bad["errors"])
    assert any("OMITTED_ONE_THIRD_TRAP" in e for e in r_clt_bad["errors"])

    # Tsai-Wu AS4/3501-6 0-deg ply benchmark + 1/FI trap
    r_tw = CompositeLaminateCLTVerifier.verify_tsai_wu(
        sigma1=342.1848, sigma2=7.9985, tau12=13.0673,
        x_t=2280.0, x_c=1440.0, y_t=57.0, y_c=228.0, s_shear=71.0,
        claimed={"FI": 0.078905, "SR": 3.9000},
    )
    assert r_tw["passed"], f"Tsai-Wu benchmark failed: {r_tw}"

    r_tw_bad = CompositeLaminateCLTVerifier.verify_tsai_wu(
        sigma1=342.1848, sigma2=7.9985, tau12=13.0673,
        x_t=2280.0, x_c=1440.0, y_t=57.0, y_c=228.0, s_shear=71.0,
        claimed={"SR": 12.6735},
    )
    assert not r_tw_bad["passed"] and any("1_OVER_FI_TRAP" in e for e in r_tw_bad["errors"])

    # --- 3. Buckingham-Pi Pipe Flow Dimensional Homogeneity Benchmark ---
    # Dimensions: [M, L, T, I, Theta, N, J]
    pipe_vars = {
        "dp": (1, -1, -2, 0, 0, 0, 0),   # Pa = kg/(m*s^2)
        "rho": (1, -3, 0, 0, 0, 0, 0),   # kg/m^3
        "V": (0, 1, -1, 0, 0, 0, 0),     # m/s
        "D": (0, 1, 0, 0, 0, 0, 0),      # m
        "L": (0, 1, 0, 0, 0, 0, 0),      # m
        "mu": (1, -1, -1, 0, 0, 0, 0),   # Pa*s = kg/(m*s)
        "eps": (0, 1, 0, 0, 0, 0, 0),    # m
    }
    r_dim = BuckinghamPiDimensionalVerifier.verify_dimensional_spec({
        "variables": pipe_vars,
        "claimed_pi_count": 4,  # 7 vars - rank 3 (M, L, T) = 4 Pi groups
        "equations": ["dp = 0.5 * rho * V**2 * (L / D)"],
        "claimed_pi_groups": {"Re": "rho * V * D / mu", "rel_rough": "eps / D", "Eu": "dp / (rho * V**2)"},
    })
    assert r_dim["passed"], f"Buckingham Pi benchmark failed: {r_dim}"

    # Sabotage 3: Transcendental dimensional arg exp(D) + addition mismatch dp + rho*V + non-dimensionless Pi
    r_dim_bad = BuckinghamPiDimensionalVerifier.verify_dimensional_spec({
        "variables": pipe_vars,
        "equations": ["dp = rho * V**2 + rho * V", "dp = rho * V**2 * exp(D)"],
        "claimed_pi_groups": {"bad_Re": "rho * V / mu"},
    })
    assert not r_dim_bad["passed"]
    assert any("HOMOGENEITY_ADD_MISMATCH" in e for e in r_dim_bad["errors"])
    assert any("TRANSCENDENTAL_ARG_TRAP" in e for e in r_dim_bad["errors"])
    assert any("NON_DIMENSIONLESS_PI_TRAP" in e for e in r_dim_bad["errors"])

    print("WAVE 57 SELFTEST PASS: Pump/Hardy-Cross + Composite CLT/Tsai-Wu + Buckingham-Pi Dim Audit (all benchmarks & sabotage traps verified)")


if __name__ == "__main__":
    _selftest()
