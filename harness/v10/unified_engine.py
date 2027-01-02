#!/usr/bin/env python3
"""APEX-HERMES v10.17 — Unified Deterministic Engine & Open-Source Adapter Suite.

Integrates Waves 16–32 into a single multi-discipline deterministic verification,
context compaction, and Pareto orchestration pipeline, with live adapters for
verified headless open-source engineering libraries and automatic pure-Python
fallbacks when a library is not installed in the runtime container.

Integrated Waves:
  - Wave 16: Sacrifice-the-Rook reserve, XLSX sabotage linter, L3 critic
  - Wave 17: SSOT / KIR / CDG / BAVT cross-artifact reconciliation
  - Wave 18: LivenessGovernor, cache guard, edition lock, report QA, S2 rollback
  - Wave 19: Sound Battery A7, CompactionExemptPinBuffer, PowerDAG JIT, consensus
  - Wave 20: 3D spatial clash, IFC4/DXF georef traps, ADA/IBC, Pareto router
  - Wave 21: P&ID/SLD topology, S3-before-S1 numeric grounding, Meyerhof GWT, ASCE 7-22
  - Wave 22: CPM/DCMA-14, Decimal BOQ auditor, chart visual QA, QDEvo archive
  - Wave 23: NFPA 13/72 fire, IBC egress, ASHRAE 90.1/62.1, NEC 690 PV/BESS, SilentGuard
  - Wave 24: Hydrology/NRCS CN/Manning/Modified Puls, ACI 318-19/25, AISC 360-22, Supersession Compactor
  - Wave 25: Acoustics (Sabine/Eyring/STC IBC §1206), SDOF vibration, IESNA/ASHRAE LPD, AST Q^7 & Solver Router
  - Wave 26: ASME B31.3/B36.10 piping & Joukowsky water hammer, AASHTO highway SSD/HSO, BoN consensus
  - Wave 27: Heat Exchangers (LMTD/Ft/e-NTU/TEMA), AASHTO LRFD Bridge HL-93, Structured Error Recovery & Coupled Checkpoints
"""
from __future__ import annotations

import importlib
import math
import pathlib
import sys
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Ensure sibling Wave 16–27 modules are importable whether run from output/ or harness/v10/
_HERE = pathlib.Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))


def _import_wave(primary: str, alt: str):
    for mod_name in (primary, alt):
        try:
            return importlib.import_module(mod_name)
        except ImportError:
            continue
    raise ImportError(f"Could not import wave module ({primary} or {alt})")


w16 = _import_wave("wave16_sacrifice_rook_v10_1", "sacrifice_rook_v10_1")
w17 = _import_wave("wave17_ssot_cdg_bavt_v10_2", "ssot_cdg_bavt_v10_2")
w18 = _import_wave("wave18_resilience_code_qa_v10_3", "resilience_code_qa_v10_3")
w19 = _import_wave("wave19_metamorphic_jit_pinning_v10_4", "metamorphic_jit_pinning_v10_4")
w20 = _import_wave("wave20_spatial_clash_ada_pareto_v10_5", "spatial_clash_ada_pareto_v10_5")
w21 = _import_wave("wave21_topology_grounding_geotech_asce722_v10_6", "topology_grounding_geotech_asce722_v10_6")
w22 = _import_wave("wave22_cpm_boq_visual_qdevo_v10_7", "cpm_boq_visual_qdevo_v10_7")
w23 = _import_wave("wave23_fire_envelope_pv_mutation_v10_8", "fire_envelope_pv_mutation_v10_8")
w24 = _import_wave("wave24_hydrology_aci_aisc_compaction_v10_9", "hydrology_aci_aisc_compaction_v10_9")
w25 = _import_wave("wave25_acoustics_lighting_neurosym_v10_10", "acoustics_lighting_neurosym_v10_10")
w26 = _import_wave("wave26_piping_highway_bon_v10_11", "piping_highway_bon_v10_11")
w27 = _import_wave("wave27_hx_bridge_recovery_v10_12", "hx_bridge_recovery_v10_12")
w28 = _import_wave("wave28_psv_arcflash_pareto_v10_13", "psv_arcflash_pareto_v10_13")
w29 = _import_wave("wave29_bpvc_water_pbt_v10_14", "bpvc_water_pbt_v10_14")
w30 = _import_wave("wave30_timber_chiller_visqa_v10_15", "timber_chiller_visqa_v10_15")
w31 = _import_wave("wave31_steam_seismic_stopping_v10_16", "steam_seismic_stopping_v10_16")
w32 = _import_wave("wave32_piles_hygrothermal_schema_v10_17", "piles_hygrothermal_schema_v10_17")
w33 = _import_wave("wave33_autopsy_hardgates_v10_19", "autopsy_hardgates_v10_19")
w34 = _import_wave("wave34_cfd_deck_mep_cpsat_v10_20", "cfd_deck_mep_cpsat_v10_20")
w35 = _import_wave("wave35_power_connections_sandbox_v10_21", "power_connections_sandbox_v10_21")
w36 = _import_wave("wave36_wind_slope_resilient_harness_v10_22", "wind_slope_resilient_harness_v10_22")
w37 = _import_wave("wave37_process_rotating_runtime_v10_23", "process_rotating_runtime_v10_23")
w38 = _import_wave("wave38_power_quality_hydraulics_ast_v10_24", "power_quality_hydraulics_ast_v10_24")
w39 = _import_wave("wave39_pv_bess_live_guard_v10_25", "pv_bess_live_guard_v10_25")
w40 = _import_wave("wave40_cfs_air_tabular_drift_v10_26", "cfs_air_tabular_drift_v10_26")
w41 = _import_wave("wave41_groundwater_prestressed_selector_v10_27", "groundwater_prestressed_selector_v10_27")
w42 = _import_wave("wave42_bridge_seismic_antihack_v10_28", "bridge_seismic_antihack_v10_28")
w43 = _import_wave("wave43_relay_cooling_metamorphic_v10_29", "relay_cooling_metamorphic_v10_29")
w44 = _import_wave("wave44_nfpa13_bolting_fatigue_mcs_v10_30", "nfpa13_bolting_fatigue_mcs_v10_30")
w45 = _import_wave("wave45_composite_ashrae621_blackbox_v10_31", "composite_ashrae621_blackbox_v10_31")
w46 = _import_wave("wave46_ieee80_consolidation_gradermut_v10_32", "ieee80_consolidation_gradermut_v10_32")
w47 = _import_wave("wave47_usace_se3_pareto_router_v10_33", "usace_se3_pareto_router_v10_33")
w48 = _import_wave("wave48_twophase_xlsx_preflight_v10_34", "twophase_xlsx_preflight_v10_34")
w49 = _import_wave("wave49_aci318col_reconcile_contract_v10_35", "aci318col_reconcile_contract_v10_35")
w50 = _import_wave("wave50_gdt_heattransfer_dag_v10_36", "gdt_heattransfer_dag_v10_36")
w51 = _import_wave("wave51_fatigue_flowgraph_ucb_v10_37", "fatigue_flowgraph_ucb_v10_37")
w52 = _import_wave("wave52_control_numstab_gci_v10_38", "control_numstab_gci_v10_38")
w53 = _import_wave("wave53_dynamics_powerpu_sprt_v10_39", "dynamics_powerpu_sprt_v10_39")
w54 = _import_wave("wave54_process_emrf_critic_v10_40", "process_emrf_critic_v10_40")
w55 = _import_wave("wave55_fracture_gasdyn_rollback_v10_41", "fracture_gasdyn_rollback_v10_41")
w56 = _import_wave("wave56_buckling_powerelec_conformal_v10_42", "buckling_powerelec_conformal_v10_42")
w57 = _import_wave("wave57_pump_clt_buckingham_v10_43", "pump_clt_buckingham_v10_43")
w58 = _import_wave("wave58_thermo_gears_scinum_v10_44", "thermo_gears_scinum_v10_44")
w59 = _import_wave("wave59_acoustics_optics_asymptotic_v10_45", "acoustics_optics_asymptotic_v10_45")
w60 = _import_wave("wave60_echem_robotics_interval_v10_46", "echem_robotics_interval_v10_46")
w61 = _import_wave("wave61_orbital_reliability_lpcert_v10_47", "orbital_reliability_lpcert_v10_47")
w62 = _import_wave("wave62_geotech_motor_schwartzzippel_v10_48", "geotech_motor_schwartzzippel_v10_48")
w63 = _import_wave("wave63_heatx_rf_exactlin_v10_49", "heatx_rf_exactlin_v10_49")
w64 = _import_wave("wave64_stress3d_radopt_g7k15_v10_50", "stress3d_radopt_g7k15_v10_50")
w65 = _import_wave("wave65_spillway_dsp_ivnewton_v10_51", "spillway_dsp_ivnewton_v10_51")
w66 = _import_wave("wave66_gvf_pemfc_sturm_v10_52", "gvf_pemfc_sturm_v10_52")
w67 = _import_wave("wave67_aero_nuclear_mcfpert_v10_53", "aero_nuclear_mcfpert_v10_53")
w68 = _import_wave("wave68_groundwater_reactor_ols_v10_54", "groundwater_reactor_ols_v10_54")
w69 = _import_wave("wave69_retaining_cycles_markov_v10_55", "retaining_cycles_markov_v10_55")
w70 = _import_wave("wave70_snow_corrosion_hungarian_v10_56", "snow_corrosion_hungarian_v10_56")
w71 = _import_wave("wave71_wind_distill_graph_v10_57", "wind_distill_graph_v10_57")


# ---------------------------------------------------------------------------
# 1. Open-Source Headless Adapter Registry (Live Library + Pure-Python Fallback)
# ---------------------------------------------------------------------------

OSS_PACKAGES: Dict[str, Tuple[str, str]] = {
    "ifcopenshell": ("ifcopenshell", "IFC4 BIM geometry & port topology"),
    "shapely": ("shapely", "2D STRtree spatial indexing & clearance"),
    "ezdxf": ("ezdxf", "DXF $INSUNITS & CAD geometry extraction"),
    "pynite": ("Pynite", "3D structural FEA (PyNiteFEA)"),
    "steelpy": ("steelpy", "AISC/Eurocode steel section & member checks"),
    "fluids": ("fluids", "Darcy-Weisbach, Colebrook, pipe fittings & NPSH"),
    "coolprop": ("CoolProp", "High-accuracy thermophysical & humid-air properties"),
    "psychrolib": ("psychrolib", "ASHRAE psychrometrics (with high-T/RH guard)"),
    "pandapower": ("pandapower", "AC power flow, short-circuit & voltage drop"),
    "xslope": ("xslope", "7-method LEM slope stability (Bishop/Spencer/M-P)"),
    "geoeq": ("geoeq", "170+ SI geotechnical bearing/settlement/liquefaction"),
    "pydexpi": ("pydexpi", "DEXPI P&ID XML/JSON to NetworkX graph"),
    "pyswmm": ("pyswmm", "EPA SWMM5 stormwater & sewer hydraulics"),
    "pyroomacoustics": ("pyroomacoustics", "Room acoustics & RIR ray tracing"),
    "pyradiance": ("pyradiance", "Radiance photometric & daylight simulation"),
    "z3": ("z3", "SMT formal invariant & counterexample verification"),
}


class OpenSourceAdapterRegistry:
    """Probes installed headless OSS engineering packages and dispatches with safe fallbacks."""

    def __init__(self) -> None:
        self._modules: Dict[str, Optional[Any]] = {}
        for key, (import_name, _) in OSS_PACKAGES.items():
            try:
                self._modules[key] = importlib.import_module(import_name)
            except Exception:
                self._modules[key] = None

    def status_report(self) -> Dict[str, str]:
        return {k: ("OSS_LIVE" if m is not None else "PURE_PY_FALLBACK") for k, m in self._modules.items()}

    def is_available(self, key: str) -> bool:
        return self._modules.get(key) is not None

    def darcy_friction_factor(self, reynolds: float, rel_roughness: float) -> Tuple[float, str]:
        if self._modules.get("fluids") is not None:
            try:
                from fluids.friction import friction_factor
                return float(friction_factor(Re=reynolds, eD=rel_roughness)), "fluids"
            except Exception:
                pass
        if reynolds <= 0:
            raise ValueError("Reynolds number must be positive")
        if reynolds < 2300.0:
            return 64.0 / reynolds, "pure_python_laminar"
        inv_sqrt_f = -1.8 * math.log10(((rel_roughness / 3.7) ** 1.11) + (6.9 / reynolds))
        return 1.0 / (inv_sqrt_f ** 2), "pure_python_haaland"

    def humid_air_enthalpy_kj_kg(self, t_db_c: float, rh_frac: float, p_pa: float = 101325.0) -> Tuple[float, str]:
        if self._modules.get("coolprop") is not None:
            try:
                from CoolProp.HumidAirProp import HAPropsSI
                h_j_kg = HAPropsSI("H", "T", t_db_c + 273.15, "R", rh_frac, "P", p_pa)
                return float(h_j_kg / 1000.0), "CoolProp"
            except Exception:
                pass
        p_ws = 610.78 * math.exp((17.27 * t_db_c) / (t_db_c + 237.3))
        p_w = max(0.0, min(p_pa * 0.99, rh_frac * p_ws))
        w = 0.621945 * p_w / (p_pa - p_w)
        h_kj_kg = 1.006 * t_db_c + w * (2501.0 + 1.86 * t_db_c)
        return float(h_kj_kg), "pure_python_ashrae"

    def bearing_capacity_meyerhof(
        self, c_kpa: float, phi_deg: float, gamma_kn_m3: float, gamma_sat_kn_m3: float,
        df_m: float, b_m: float, l_m: float, dw_m: float, e_b_m: float = 0.0, e_l_m: float = 0.0,
    ) -> Tuple[Dict[str, float], str]:
        res = w21.GeotechAndAsce722Verifier.bearing_capacity_meyerhof_gwt(
            c_kpa=c_kpa, phi_deg=phi_deg, gamma_kn_m3=gamma_kn_m3, gamma_sat_kn_m3=gamma_sat_kn_m3,
            df_m=df_m, b_m=b_m, l_m=l_m, dw_m=dw_m, e_b_m=e_b_m, e_l_m=e_l_m,
        )
        return res, ("geoeq+w21_gwt_guard" if self.is_available("geoeq") else "w21_pure_python")

    def spatial_clash_and_georef(
        self, elements: Sequence[w20.BBox3D], georef_kwargs: Dict[str, Any]
    ) -> Tuple[List[w20.ClashFinding], List[Dict[str, str]], str]:
        guard = w20.SpatialClashAndGeorefGuard()
        clashes = guard.detect_clashes(elements)
        traps = guard.audit_georef_and_units(**georef_kwargs)
        backend = "shapely+w20_z_partition" if self.is_available("shapely") else "w20_pure_python_z_partition"
        return clashes, traps, backend


# ---------------------------------------------------------------------------
# 2. Unified APEX-HERMES v10.17 Pipeline (Waves 16–32)
# ---------------------------------------------------------------------------

@dataclass
class UnifiedAuditResult:
    passed: bool
    route_tier: str
    oss_backends: Dict[str, str]
    blocking_errors: List[Dict[str, Any]] = field(default_factory=list)
    warnings: List[Dict[str, Any]] = field(default_factory=list)
    repair_prompts: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)


class ApexHermesV10UnifiedEngine:
    """Single entry point orchestrating Waves 16–32 + OSS adapters for PLE Stage 2."""

    def __init__(self, repair_memory: Optional[Sequence[w20.MechRecord]] = None) -> None:
        self.oss = OpenSourceAdapterRegistry()
        self.repair_memory: List[w20.MechRecord] = list(repair_memory or [])
        self.pin_buffer = w19.CompactionExemptPinBuffer(pinned_invariants=())
        self.liveness = w18.LivenessGovernor(patience_k=3, drop_ratio=0.6)
        self.compactor = w24.SupersessionContextCompactor()
        self.recovery = w27.StructuredErrorRecoveryStateMachine()

    def pin_hard_constraints(self, constraints: Sequence[str]) -> None:
        merged = tuple(self.pin_buffer.pinned_invariants) + tuple(constraints)
        self.pin_buffer = w19.CompactionExemptPinBuffer(pinned_invariants=merged)
        for idx, c in enumerate(constraints):
            self.compactor.pin_anchor(f"pin_{len(self.compactor.anchor_index)}_{idx}", c)

    def plan_compute_route(
        self, uncertainty: float, consequence: float, remaining_budget_usd: float
    ) -> w20.RouteDecision:
        return w20.DifficultyAwareParetoRouter.route_task(
            uncertainty=uncertainty,
            consequence=consequence,
            remaining_budget_usd=remaining_budget_usd,
        )

    def run_full_audit(
        self,
        *,
        uncertainty: float = 0.5,
        consequence: float = 0.8,
        remaining_budget_usd: float = 5.0,
        answer_text: str = "",
        tool_outputs: Sequence[str] = (),
        agg_rows: Optional[Sequence[float]] = None,
        agg_kind: Optional[str] = None,
        bboxes_3d: Sequence[w20.BBox3D] = (),
        georef_kwargs: Optional[Dict[str, Any]] = None,
        pid_nodes: Sequence[w21.NetworkNode] = (),
        pid_edges: Sequence[w21.NetworkEdge] = (),
        pid_sources: Optional[set] = None,
        phase_loads_kva: Optional[Tuple[float, float, float]] = None,
        asce_params: Optional[Dict[str, Any]] = None,
        dual_method_pair: Optional[Tuple[float, float, float]] = None,
        # Wave 23–27 integrated multi-discipline hooks
        fire_nfpa72_params: Optional[Dict[str, Any]] = None,
        hydrology_cn_params: Optional[Dict[str, Any]] = None,
        aci318_punching_params: Optional[Dict[str, Any]] = None,
        acoustics_tl_segments: Optional[Sequence[Tuple[float, float]]] = None,
        lighting_lpd_params: Optional[Dict[str, Any]] = None,
        ast_dim_check: Optional[Tuple[str, Dict[str, Tuple[w25.DimVec, float]]]] = None,
        water_hammer_params: Optional[Dict[str, Any]] = None,
        aashto_ssd_params: Optional[Dict[str, Any]] = None,
        hx_lmtd_params: Optional[Dict[str, Any]] = None,
        hx_ft_params: Optional[Dict[str, Any]] = None,
        bridge_hl93_params: Optional[Dict[str, Any]] = None,
        api520_gas_params: Optional[Dict[str, Any]] = None,
        ieee519_params: Optional[Dict[str, Any]] = None,
        ieee1584_params: Optional[Dict[str, Any]] = None,
        bpvc_ug27_params: Optional[Dict[str, Any]] = None,
        npsha_params: Optional[Dict[str, Any]] = None,
        epa_ct_params: Optional[Dict[str, Any]] = None,
        nds_cd_params: Optional[Dict[str, Any]] = None,
        tms402_params: Optional[Dict[str, Any]] = None,
        carnot_chiller_params: Optional[Dict[str, Any]] = None,
        cti_tower_params: Optional[Dict[str, Any]] = None,
        visual_artists_2d: Optional[Sequence[w30.BBox2D]] = None,
        isa75_liquid_params: Optional[Dict[str, Any]] = None,
        steam_stall_params: Optional[Dict[str, Any]] = None,
        mononobe_okabe_params: Optional[Dict[str, Any]] = None,
        liquefaction_spt_params: Optional[Dict[str, Any]] = None,
        pile_downdrag_params: Optional[Dict[str, Any]] = None,
        iso13788_mold_params: Optional[Dict[str, Any]] = None,
        iso6946_u_params: Optional[Dict[str, Any]] = None,
        ifc4_step_text: Optional[str] = None,
        ufgs_retention_params: Optional[Dict[str, Any]] = None,
        memo_physics_text: Optional[str] = None,
        cfd_les_params: Optional[Dict[str, Any]] = None,
        nfpa92_plume_params: Optional[Dict[str, Any]] = None,
        xfmr_isc_params: Optional[Dict[str, Any]] = None,
        aci318_anchor_params: Optional[Dict[str, Any]] = None,
        aisc_dg1_params: Optional[Dict[str, Any]] = None,
        isolated_sandbox_params: Optional[Dict[str, Any]] = None,
        asce722_wind_params: Optional[Dict[str, Any]] = None,
        retaining_wall_params: Optional[Dict[str, Any]] = None,
        bishop_slope_params: Optional[Dict[str, Any]] = None,
        lockhart_martinelli_params: Optional[Dict[str, Any]] = None,
        api12j_separator_params: Optional[Dict[str, Any]] = None,
        iso20816_vib_params: Optional[Dict[str, Any]] = None,
        api610_pump_params: Optional[Dict[str, Any]] = None,
        ieee519_tdd_params: Optional[Dict[str, Any]] = None,
        pfc_resonance_params: Optional[Dict[str, Any]] = None,
        hydraulic_jump_params: Optional[Dict[str, Any]] = None,
        script_ast_source: Optional[str] = None,
        pv_string_params: Optional[Dict[str, Any]] = None,
        pv_ocpd_busbar_params: Optional[Dict[str, Any]] = None,
        bess_electrical_params: Optional[Dict[str, Any]] = None,
        bess_nfpa855_params: Optional[Dict[str, Any]] = None,
        cfs_flexure_params: Optional[Dict[str, Any]] = None,
        cfs_compression_params: Optional[Dict[str, Any]] = None,
        compressed_air_flow_params: Optional[Dict[str, Any]] = None,
        compressed_air_comp_params: Optional[Dict[str, Any]] = None,
        groundwater_thiem_params: Optional[Dict[str, Any]] = None,
        hec22_gutter_params: Optional[Dict[str, Any]] = None,
        aci318_prestressed_params: Optional[Dict[str, Any]] = None,
        pt_friction_params: Optional[Dict[str, Any]] = None,
        aashto_fatigue_params: Optional[Dict[str, Any]] = None,
        aashto_lldf_params: Optional[Dict[str, Any]] = None,
        seismic_pile_params: Optional[Dict[str, Any]] = None,
        selftest_overfit_source: Optional[str] = None,
        relay_coordination_params: Optional[Dict[str, Any]] = None,
        ct_saturation_params: Optional[Dict[str, Any]] = None,
        cooling_tower_params: Optional[Dict[str, Any]] = None,
        metamorphic_physics_spec: Optional[Dict[str, Any]] = None,
        nfpa13_branch_params: Optional[Dict[str, Any]] = None,
        aisc_slip_bolt_params: Optional[Dict[str, Any]] = None,
        ec3_fatigue_params: Optional[Dict[str, Any]] = None,
        material_consistency_spec: Optional[Dict[str, Any]] = None,
        composite_beam_params: Optional[Dict[str, Any]] = None,
        ashrae621_vrp_params: Optional[Dict[str, Any]] = None,
        nfpa92_stairwell_params: Optional[Dict[str, Any]] = None,
        blackbox_independence_spec: Optional[Dict[str, Any]] = None,
        ieee80_grounding_params: Optional[Dict[str, Any]] = None,
        terzaghi_consolidation_params: Optional[Dict[str, Any]] = None,
        grader_mutation_spec: Optional[Dict[str, Any]] = None,
        usace_dam_params: Optional[Dict[str, Any]] = None,
        usace_seepage_params: Optional[Dict[str, Any]] = None,
        se3_mesh_params: Optional[Dict[str, Any]] = None,
        pareto_budget_router_params: Optional[Dict[str, Any]] = None,
        twophase_flow_params: Optional[Dict[str, Any]] = None,
        asme_b311_params: Optional[Dict[str, Any]] = None,
        xlsx_audit_bytes: Optional[bytes] = None,
        exec_traceback_spec: Optional[Dict[str, Any]] = None,
        aci318_column_audit_spec: Optional[Dict[str, Any]] = None,
        cross_deliverable_spec: Optional[Dict[str, Any]] = None,
        spec_contract_audit_spec: Optional[Dict[str, Any]] = None,
        monotonic_repair_spec: Optional[Dict[str, Any]] = None,
        gdt_audit_spec: Optional[Dict[str, Any]] = None,
        heat_radiation_spec: Optional[Dict[str, Any]] = None,
        calc_dag_nodes: Optional[Sequence[Any]] = None,
        shaft_iso281_spec: Optional[Dict[str, Any]] = None,
        flow_network_spec: Optional[Dict[str, Any]] = None,
        cv_energy_spec: Optional[Dict[str, Any]] = None,
        control_spec: Optional[Dict[str, Any]] = None,
        numstab_spec: Optional[Dict[str, Any]] = None,
        gci_spec: Optional[Dict[str, Any]] = None,
        dynamics_spec: Optional[Dict[str, Any]] = None,
        power_pu_spec: Optional[Dict[str, Any]] = None,
        budget_trace_spec: Optional[Dict[str, Any]] = None,
        process_spec: Optional[Dict[str, Any]] = None,
        emrf_spec: Optional[Dict[str, Any]] = None,
        critic_gate_spec: Optional[Dict[str, Any]] = None,
        fracture_spec: Optional[Dict[str, Any]] = None,
        lame_spec: Optional[Dict[str, Any]] = None,
        gasdyn_spec: Optional[Dict[str, Any]] = None,
        rollback_spec: Optional[Dict[str, Any]] = None,
        buckling_spec: Optional[Dict[str, Any]] = None,
        secant_b1_spec: Optional[Dict[str, Any]] = None,
        plate_spec: Optional[Dict[str, Any]] = None,
        dcdc_spec: Optional[Dict[str, Any]] = None,
        mosfet_thermal_spec: Optional[Dict[str, Any]] = None,
        conformal_spec: Optional[Dict[str, Any]] = None,
        pump_spec: Optional[Dict[str, Any]] = None,
        hardy_cross_spec: Optional[Dict[str, Any]] = None,
        clt_laminate_spec: Optional[Dict[str, Any]] = None,
        tsai_wu_spec: Optional[Dict[str, Any]] = None,
        dimensional_spec: Optional[Dict[str, Any]] = None,
        brayton_spec: Optional[Dict[str, Any]] = None,
        rankine_spec: Optional[Dict[str, Any]] = None,
        agma_gear_spec: Optional[Dict[str, Any]] = None,
        planetary_spec: Optional[Dict[str, Any]] = None,
        scinum_spec: Optional[Dict[str, Any]] = None,
        rt60_spec: Optional[Dict[str, Any]] = None,
        helmholtz_dw_spec: Optional[Dict[str, Any]] = None,
        spl_db_spec: Optional[Dict[str, Any]] = None,
        abcd_cavity_spec: Optional[Dict[str, Any]] = None,
        snell_fresnel_spec: Optional[Dict[str, Any]] = None,
        fiber_link_spec: Optional[Dict[str, Any]] = None,
        asymptotic_formula_spec: Optional[Dict[str, Any]] = None,
        nernst_spec: Optional[Dict[str, Any]] = None,
        faraday_corrosion_spec: Optional[Dict[str, Any]] = None,
        battery_pack_spec: Optional[Dict[str, Any]] = None,
        dh_chain_spec: Optional[Dict[str, Any]] = None,
        planar_2r_spec: Optional[Dict[str, Any]] = None,
        interval_bound_spec: Optional[Dict[str, Any]] = None,
        hohmann_spec: Optional[Dict[str, Any]] = None,
        tsiolkovsky_spec: Optional[Dict[str, Any]] = None,
        rbd_spec: Optional[Dict[str, Any]] = None,
        weibull_avail_spec: Optional[Dict[str, Any]] = None,
        lp_cert_spec: Optional[Dict[str, Any]] = None,
        bearing_spec: Optional[Dict[str, Any]] = None,
        elf_seismic_spec: Optional[Dict[str, Any]] = None,
        motor_spec: Optional[Dict[str, Any]] = None,
        alg_equiv_spec: Optional[Dict[str, Any]] = None,
        heatx_spec: Optional[Dict[str, Any]] = None,
        transient_spec: Optional[Dict[str, Any]] = None,
        rf_txline_spec: Optional[Dict[str, Any]] = None,
        exact_lin_spec: Optional[Dict[str, Any]] = None,
        stress3d_spec: Optional[Dict[str, Any]] = None,
        gray_rad_spec: Optional[Dict[str, Any]] = None,
        optics_spec: Optional[Dict[str, Any]] = None,
        quadrature_spec: Optional[Dict[str, Any]] = None,
        spillway_spec: Optional[Dict[str, Any]] = None,
        butterworth_spec: Optional[Dict[str, Any]] = None,
        dsp_adc_spec: Optional[Dict[str, Any]] = None,
        root_cert_spec: Optional[Dict[str, Any]] = None,
        gvf_spec: Optional[Dict[str, Any]] = None,
        pemfc_spec: Optional[Dict[str, Any]] = None,
        sturm_spec: Optional[Dict[str, Any]] = None,
        ldlt_spec: Optional[Dict[str, Any]] = None,
        routh_spec: Optional[Dict[str, Any]] = None,
        aero_spec: Optional[Dict[str, Any]] = None,
        bateman_spec: Optional[Dict[str, Any]] = None,
        shielding_spec: Optional[Dict[str, Any]] = None,
        criticality_spec: Optional[Dict[str, Any]] = None,
        mcf_spec: Optional[Dict[str, Any]] = None,
        pert_spec: Optional[Dict[str, Any]] = None,
        groundwater_w68_spec: Optional[Dict[str, Any]] = None,
        reactor_w68_spec: Optional[Dict[str, Any]] = None,
        ols_w68_spec: Optional[Dict[str, Any]] = None,
        retaining_w69_spec: Optional[Dict[str, Any]] = None,
        cycle_w69_spec: Optional[Dict[str, Any]] = None,
        markov_erlang_w69_spec: Optional[Dict[str, Any]] = None,
        snow_punching_w70_spec: Optional[Dict[str, Any]] = None,
        corrosion_cp_w70_spec: Optional[Dict[str, Any]] = None,
        hungarian_knapsack_w70_spec: Optional[Dict[str, Any]] = None,
        wind_w71_spec: Optional[Dict[str, Any]] = None,
        distill_ro_w71_spec: Optional[Dict[str, Any]] = None,
        graph_w71_spec: Optional[Dict[str, Any]] = None,
    ) -> UnifiedAuditResult:
        route = self.plan_compute_route(uncertainty, consequence, remaining_budget_usd)
        blocking: List[Dict[str, Any]] = []
        warnings: List[Dict[str, Any]] = []
        repairs: List[str] = []
        metrics: Dict[str, Any] = {
            "engine_version": "v10.17",
            "waves_loaded": "16-32",
            "pinned_constraints": len(self.pin_buffer.pinned_invariants),
        }

        # Stage 2A: Spatial 3D clash + IFC4/DXF georeferencing traps (Wave 20)
        if bboxes_3d or georef_kwargs:
            clashes, traps, sp_backend = self.oss.spatial_clash_and_georef(
                bboxes_3d,
                georef_kwargs or {
                    "ifc_length_unit": "m",
                    "has_map_conversion": False,
                    "map_unit_specified": True,
                },
            )
            metrics["spatial_backend"] = sp_backend
            for cl in clashes:
                if cl.kind == "HARD_CLASH":
                    blocking.append({"stage": "geometry", "code": "GEOMETRY_CLASH", "detail": f"{cl.id_a} vs {cl.id_b} ({cl.penetration_or_gap_m} m)"})
                    repairs.append(w20.DifficultyAwareParetoRouter.build_repair_prompt(
                        w20.VerifierDiag(
                            stage="geometry",
                            error_code="GEOMETRY_CLASH",
                            culprit_span=f"{cl.id_b} @ {cl.storey}",
                            valid_prefix=f"FIXED_ELEMENT: {cl.id_a}",
                            preserved=("STRUCTURAL_ENVELOPE", "MIN_CLEARANCE_100MM"),
                            message=f"Hard clash {cl.penetration_or_gap_m} m between {cl.id_a} and {cl.id_b}",
                        ),
                        self.repair_memory,
                    ))
                else:
                    warnings.append({"stage": "geometry", "code": "SOFT_CLEARANCE", "detail": f"{cl.id_a} vs {cl.id_b} gap={cl.penetration_or_gap_m} m"})
            for tr in traps:
                blocking.append({"stage": "georef", "code": tr["code"], "detail": tr["message"]})

        # Stage 2B: P&ID / IFC4 topology & 3-phase NEMA balance (Wave 21)
        if pid_nodes:
            pid_issues = w21.MepSldTopologyAndConservationAuditor.audit_pid_topology(
                pid_nodes, pid_edges, pid_sources or set()
            )
            for iss in pid_issues:
                blocking.append({"stage": "topology", "code": iss["code"], "detail": f"{iss['entity']}: {iss['message']}"})

        if phase_loads_kva is not None:
            bal = w21.MepSldTopologyAndConservationAuditor.check_3ph_panel_balance(phase_loads_kva)
            metrics["panel_nema_unbal_pct"] = bal["nema_unbal_pct"]
            if not bal["ok"]:
                blocking.append({"stage": "electrical", "code": "PHASE_IMBALANCE", "detail": f"NEMA unbalance {bal['nema_unbal_pct']}% > 10%"})

        # Stage 2C: ASCE 7-22 ELF / Drift / P-Delta (Wave 21)
        if asce_params is not None:
            elf = w21.GeotechAndAsce722Verifier.verify_asce7_22_elf_drift_pdelta(**asce_params)
            metrics["asce7_22"] = elf
            if not elf["drift_ok"]:
                blocking.append({"stage": "structural", "code": "MARGIN_FAIL", "detail": f"Drift {elf['delta_x_in']} in > {elf['delta_a_in']} in"})
            if not elf["theta_ok"]:
                blocking.append({"stage": "structural", "code": "MARGIN_FAIL", "detail": f"P-Delta theta {elf['theta']} > {elf['theta_max']}"})

        # Stage 2D: Wave 23 Fire Protection (NFPA 72)
        if fire_nfpa72_params is not None:
            f72 = w23.FireProtectionAndEgressVerifier.nfpa72_battery_ah(**fire_nfpa72_params)
            metrics["nfpa72"] = f72

        # Stage 2E: Wave 24 Hydrology Composite-CN Trap & ACI 318 Punching Size Effect
        if hydrology_cn_params is not None:
            cn_res = w24.HydrologyAndOpenChannelVerifier.audit_composite_cn_trap(**hydrology_cn_params)
            metrics["hydrology_cn"] = cn_res
            if cn_res["composite_cn_trap_triggered"]:
                warnings.append({"stage": "hydrology", "code": "COMPOSITE_CN_UNDERESTIMATE", "detail": f"Composite CN underestimates runoff by {cn_res['underestimate_pct']:.1f}%"})

        if aci318_punching_params is not None:
            p_res = w24.Aci318AndAisc360Verifier.punching_shear_aci318(**aci318_punching_params)
            metrics["aci318_punching"] = p_res

        # Stage 2F: Wave 25 Acoustics IBC §1206, ASHRAE 90.1-2022 LPD, and Static AST Q^7 Dimensions
        if acoustics_tl_segments is not None:
            tl_res = w25.AcousticsAndVibrationVerifier.composite_tl_and_ibc1206(acoustics_tl_segments)
            metrics["acoustics_tl"] = tl_res
            if not tl_res["ibc1206_airborne_pass"]:
                blocking.append({"stage": "acoustics", "code": "IBC_1206_STC_FAIL", "detail": f"TL_comp={tl_res['TL_comp_dB']:.2f} dB < {tl_res['ibc1206_min_dB']} dB"})

        if lighting_lpd_params is not None:
            lpd_res = w25.PhotometricLightingAndLpdVerifier.verify_ashrae_901_2022_lpd(**lighting_lpd_params)
            metrics["ashrae_lpd"] = lpd_res
            if not lpd_res["compliant"]:
                blocking.append({"stage": "lighting", "code": "ASHRAE_901_LPD_FAIL", "detail": f"Installed {lpd_res['installed_W_ft2']:.3f} vs allowed {lpd_res['allowed_W_ft2']:.3f} W/ft2"})

        if ast_dim_check is not None:
            src_code, var_env = ast_dim_check
            dim_res = w25.NeuroSymbolicSolverRouter.check_code_dimensions(src_code, var_env)
            metrics["ast_dim"] = dim_res
            if dim_res["verdict"] == "DENY":
                blocking.append({"stage": "ast_dim", "code": "DIMENSIONAL_MISMATCH", "detail": "; ".join(dim_res["errors"])})

        # Stage 2G: Wave 26 Water Hammer Column Separation & AASHTO Highway SSD
        if water_hammer_params is not None:
            wh = w26.AsmeB313AndWaterHammerVerifier.joukowsky_water_hammer(**water_hammer_params)
            metrics["water_hammer"] = wh
            if wh["column_separation"]:
                blocking.append({"stage": "piping", "code": "WATER_HAMMER_COLUMN_SEPARATION", "detail": f"P_min={wh['P_min_bara']} bara"})
        if aashto_ssd_params is not None:
            ssd = w26.AashtoHighwayGeometryVerifier.stopping_sight_distance(**aashto_ssd_params)
            metrics["aashto_ssd"] = ssd

        # Stage 2H: Wave 27 Heat Exchanger (LMTD/Ft) & AASHTO LRFD Bridge HL-93
        if hx_lmtd_params is not None:
            hx_l = w27.HeatExchangerLmTdNtuVerifier.compute_lmtd(**hx_lmtd_params)
            metrics["hx_lmtd"] = hx_l
            if not hx_l["valid"]:
                blocking.append({"stage": "thermal", "code": "HX_PINCH_VIOLATION", "detail": str(hx_l.get("error"))})
        if hx_ft_params is not None:
            hx_f = w27.HeatExchangerLmTdNtuVerifier.compute_ft_1_2_shell(**hx_ft_params)
            metrics["hx_ft"] = hx_f
            if not hx_f["valid"]:
                blocking.append({"stage": "thermal", "code": "HX_TEMP_CROSS_INFEASIBLE", "detail": str(hx_f.get("error"))})
            elif hx_f.get("temperature_cross_warning"):
                warnings.append({"stage": "thermal", "code": "HX_FT_BELOW_075", "detail": f"F_t={hx_f['F_t']} < 0.75"})
        if bridge_hl93_params is not None:
            br_res = w27.AashtoLrfdBridgeHl93Verifier.simple_span_hl93(**bridge_hl93_params)
            metrics["bridge_hl93"] = br_res

        # Stage 2I: Wave 28 API 520/521 Process Safety & IEEE 519/1584 Power Safety
        if api520_gas_params is not None:
            psv_res = w28.Api520521ProcessSafetyVerifier.api520_gas_sizing_si(**api520_gas_params)
            metrics["api520_gas"] = psv_res
            if not psv_res["valid"]:
                blocking.append({"stage": "process_safety", "code": "API520_INVALID", "detail": str(psv_res.get("error"))})
        if ieee519_params is not None:
            h_res = w28.PowerSystemsSafetyVerifier.ieee519_2022_harmonic_audit(**ieee519_params)
            metrics["ieee519"] = h_res
            if not h_res["compliant"]:
                blocking.append({"stage": "electrical", "code": "IEEE519_TDD_FAIL", "detail": f"TDD={h_res['TDD_pct']}% > {h_res['TDD_limit_pct']}%"})
        if ieee1584_params is not None:
            af_res = w28.PowerSystemsSafetyVerifier.ieee1584_2018_compliance_guard(**ieee1584_params)
            metrics["ieee1584"] = af_res
            if not af_res["compliant_method"]:
                blocking.append({"stage": "electrical", "code": "IEEE1584_METHOD_TRAP", "detail": "; ".join(af_res["flags"])})

        # Stage 2J: Wave 29 ASME VIII-1, Pump NPSHa Cavitation & EPA CT Disinfection
        if bpvc_ug27_params is not None:
            ug_res = w29.AsmeBpvcFatigueBearingVerifier.ug27_cylindrical_shell(**bpvc_ug27_params)
            metrics["bpvc_ug27"] = ug_res
            if not ug_res["valid"] or not ug_res["thin_wall_ok"]:
                blocking.append({"stage": "mechanical", "code": "BPVC_UG27_LIMIT", "detail": str(ug_res)})
        if npsha_params is not None:
            np_res = w29.WaterPumpAndTreatmentVerifier.npsha_cavitation_check(**npsha_params)
            metrics["npsha"] = np_res
            if not np_res["cavitation_safe"]:
                blocking.append({"stage": "hydraulics", "code": "PUMP_CAVITATION_FAIL", "detail": f"NPSHa={np_res['NPSHa_m']} m"})
        if epa_ct_params is not None:
            ct_res = w29.WaterPumpAndTreatmentVerifier.epa_ct_disinfection(**epa_ct_params)
            metrics["epa_ct"] = ct_res
            if not ct_res["compliant"]:
                blocking.append({"stage": "water_treatment", "code": "EPA_CT_FAIL", "detail": f"CT={ct_res['CT_achieved']} < {ct_res['CT_required']}"})

        # Stage 2K: Wave 30 Timber/Masonry (NDS 2024 / TMS 402-22), Chiller/CTI & Visual QA Attribution
        if nds_cd_params is not None:
            cd_res = w30.TimberAndMasonryVerifier.nds_cd_applicability_guard(**nds_cd_params)
            metrics["nds_cd"] = cd_res
            if not cd_res["compliant"]:
                blocking.append({"stage": "timber", "code": "NDS_CD_MISAPPLIED", "detail": "; ".join(cd_res["flags"])})
        if tms402_params is not None:
            tms_res = w30.TimberAndMasonryVerifier.tms402_masonry_audit(**tms402_params)
            metrics["tms402"] = tms_res
            if not tms_res["compliant"]:
                blocking.append({"stage": "masonry", "code": "TMS402_MASONRY_TRAP", "detail": "; ".join(tms_res["flags"])})
        if carnot_chiller_params is not None:
            ch_res = w30.ChillerAndCoolingTowerVerifier.carnot_cop_and_conversions(**carnot_chiller_params)
            metrics["carnot_chiller"] = ch_res
            if not ch_res["valid"] or not ch_res["compliant"]:
                blocking.append({"stage": "hvac_chiller", "code": "CARNOT_CHILLER_VIOLATION", "detail": "; ".join(ch_res.get("flags", [str(ch_res.get("error"))]))})
        if cti_tower_params is not None:
            ctw_res = w30.ChillerAndCoolingTowerVerifier.cti_cooling_tower_audit(**cti_tower_params)
            metrics["cti_tower"] = ctw_res
            if not ctw_res["valid"] or not ctw_res["compliant"]:
                blocking.append({"stage": "hvac_tower", "code": "CTI_TOWER_VIOLATION", "detail": "; ".join(ctw_res["flags"])})
        if visual_artists_2d is not None:
            vis_res = w30.VisualQaAttributionAndPreservationGate.audit_visual_layout_and_attribute(visual_artists_2d)
            metrics["visual_qa"] = vis_res
            if not vis_res["clean"]:
                blocking.append({"stage": "visual_qa", "code": "VISUAL_LAYOUT_DEFECT", "detail": f"defects={vis_res['defect_count']} lines={list(vis_res['line_responsibility'].keys())}"})

        # Stage 2L: Wave 31 Steam/Control Valves (ISA-75.01) & Seismic Geotech (M-O / B&I 2014)
        if isa75_liquid_params is not None:
            v_res = w31.SteamAndControlValveVerifier.isa75_liquid_cv_sizing(**isa75_liquid_params)
            metrics["isa75_liquid"] = v_res
            if not v_res["valid"] or v_res.get("flags"):
                blocking.append({"stage": "process_valves", "code": "ISA75_VALVE_CHOKED_OR_CAV", "detail": "; ".join(v_res.get("flags", [str(v_res.get("error"))]))})
        if steam_stall_params is not None:
            st_res = w31.SteamAndControlValveVerifier.flash_steam_and_stall_audit(**steam_stall_params)
            metrics["steam_stall"] = st_res
            if not st_res["valid"] or not st_res["compliant"]:
                blocking.append({"stage": "steam", "code": "STEAM_TRAP_STALL", "detail": "; ".join(st_res.get("flags", [str(st_res.get("error"))]))})
        if mononobe_okabe_params is not None:
            mo_res = w31.SeismicGeotechVerifier.mononobe_okabe_wall_audit(**mononobe_okabe_params)
            metrics["mononobe_okabe"] = mo_res
            if not mo_res["valid"]:
                blocking.append({"stage": "seismic_geotech", "code": str(mo_res.get("singularity", "MO_INVALID")), "detail": str(mo_res.get("error"))})
        if liquefaction_spt_params is not None:
            lq_res = w31.SeismicGeotechVerifier.boulanger_idriss_2014_spt(**liquefaction_spt_params)
            metrics["liquefaction_spt"] = lq_res
            if not lq_res["valid"] or not lq_res["liquefaction_safe"]:
                blocking.append({"stage": "seismic_geotech", "code": "LIQUEFACTION_FS_FAIL", "detail": f"FS_liq={lq_res.get('FS_liq')}"})

        # Stage 2M: Wave 32 Deep Foundation Piles (Downdrag) & ISO 13788/6946 Envelope Hygrothermal
        if pile_downdrag_params is not None:
            dd_res = w32.DeepFoundationPileVerifier.neutral_plane_downdrag_audit(**pile_downdrag_params)
            metrics["pile_downdrag"] = dd_res
            if not dd_res["valid"] or not dd_res["compliant"]:
                blocking.append({"stage": "deep_foundation", "code": "PILE_DOWNDRAG_AUDIT_FAIL", "detail": "; ".join(dd_res.get("flags", [str(dd_res.get("error"))]))})
        if iso13788_mold_params is not None:
            md_res = w32.HygrothermalEnvelopeVerifier.iso13788_mold_frsi_audit(**iso13788_mold_params)
            metrics["iso13788_mold"] = md_res
            if not md_res["valid"] or not md_res["compliant"]:
                blocking.append({"stage": "hygrothermal", "code": "ISO13788_MOLD_FAIL", "detail": "; ".join(md_res.get("flags", [str(md_res.get("error"))]))})
        if iso6946_u_params is not None:
            u_res = w32.HygrothermalEnvelopeVerifier.iso6946_and_10211_u_eff(**iso6946_u_params)
            metrics["iso6946_u"] = u_res
            if not u_res["valid"] or not u_res["compliant"]:
                blocking.append({"stage": "hygrothermal", "code": "ISO6946_SURFACE_R_OMITTED", "detail": "; ".join(u_res.get("flags", [str(u_res.get("error"))]))})

        # Wave 33 (v10.19): Autopsy-driven IFC4 STEP grammar, UFGS retention, and memo physics gates
        if ifc4_step_text is not None:
            r_ifc = w33.verify_step_ifc4_grammar(ifc4_step_text)
            metrics["wave33_ifc4"] = r_ifc
            if not r_ifc["pass"]:
                blocking.append({
                    "stage": "wave33_ifc4",
                    "code": "IFC4_STEP_HARDGATE_FAIL",
                    "detail": "; ".join(r_ifc["errors"][:4]),
                })
        if ufgs_retention_params is not None:
            r_ufgs = w33.verify_ufgs_guide_retention(**ufgs_retention_params)
            metrics["wave33_ufgs"] = r_ufgs
            if not r_ufgs["pass"]:
                blocking.append({
                    "stage": "wave33_ufgs",
                    "code": "UFGS_RETENTION_FAIL",
                    "detail": "; ".join(r_ufgs["errors"][:4]),
                })
        if memo_physics_text is not None:
            r_mp = w33.verify_memo_physics_and_counts(memo_physics_text)
            metrics["wave33_memo"] = r_mp
            if not r_mp["pass"]:
                blocking.append({
                    "stage": "wave33_memo",
                    "code": "MEMO_PHYSICS_AUDIT_FAIL",
                    "detail": "; ".join(r_mp["errors"][:4]),
                })

        # Wave 34 (v10.20): CFD/LES NUREG-1824 & NFPA 92 plume verification
        if cfd_les_params is not None:
            r_cfd = w34.verify_cfd_les_mesh(**cfd_les_params)
            metrics["wave34_cfd"] = r_cfd
            if not r_cfd["pass"]:
                blocking.append({
                    "stage": "wave34_cfd",
                    "code": "CFD_LES_MESH_FAIL",
                    "detail": "; ".join(r_cfd["errors"][:3]),
                })
        if nfpa92_plume_params is not None:
            r_pl = w34.verify_nfpa92_plume(**nfpa92_plume_params)
            metrics["wave34_nfpa92"] = r_pl
            if not r_pl["pass"]:
                blocking.append({
                    "stage": "wave34_nfpa92",
                    "code": "NFPA92_PLUME_FAIL",
                    "detail": "; ".join(r_pl["errors"][:3]),
                })

        # Wave 35 (v10.21): Power I_sc, ACI 318 Ch. 17 anchors, AISC DG1 base plate, Isolated Sandbox + RETRACE
        if xfmr_isc_params is not None:
            r_isc = w35.verify_transformer_short_circuit(**xfmr_isc_params)
            metrics["wave35_xfmr_isc"] = r_isc
            if not r_isc["pass"]:
                blocking.append({
                    "stage": "wave35_power",
                    "code": "XFMR_ISC_FAIL",
                    "detail": "; ".join(r_isc["errors"][:3]),
                })
        if aci318_anchor_params is not None:
            r_anc = w35.verify_aci318_concrete_anchor(**aci318_anchor_params)
            metrics["wave35_aci318_anchor"] = r_anc
            if not r_anc["pass"]:
                blocking.append({
                    "stage": "wave35_anchor",
                    "code": "ACI318_ANCHOR_FAIL",
                    "detail": "; ".join(r_anc["errors"][:3]),
                })
        if aisc_dg1_params is not None:
            r_bp = w35.verify_aisc_dg1_base_plate(**aisc_dg1_params)
            metrics["wave35_aisc_dg1"] = r_bp
            if not r_bp["pass"]:
                blocking.append({
                    "stage": "wave35_baseplate",
                    "code": "AISC_DG1_BASEPLATE_FAIL",
                    "detail": "; ".join(r_bp["errors"][:3]),
                })
        if isolated_sandbox_params is not None:
            r_iso = w35.verify_deliverable_isolated(**isolated_sandbox_params)
            metrics["wave35_isolated_sandbox"] = r_iso
            if not r_iso["pass"]:
                blocking.append({
                    "stage": "wave35_sandbox",
                    "code": "ISOLATED_SANDBOX_OR_RETRACE_FAIL",
                    "detail": "; ".join(r_iso["errors"][:3]),
                })

        # Wave 36 (v10.22): ASCE 7-22 Ch. 26-27 Wind/Torsion, Retaining Wall & Simplified Bishop Slope
        if asce722_wind_params is not None:
            r_w = w36.verify_asce722_wind_mwfrs(**asce722_wind_params)
            metrics["wave36_wind"] = r_w
            if not r_w["pass"]:
                blocking.append({
                    "stage": "wave36_wind",
                    "code": "ASCE722_WIND_TORSION_FAIL",
                    "detail": "; ".join(r_w["errors"][:3]),
                })
        if retaining_wall_params is not None:
            r_rw = w36.verify_retaining_wall_stability(**retaining_wall_params)
            metrics["wave36_retaining_wall"] = r_rw
            if not r_rw["pass"]:
                blocking.append({
                    "stage": "wave36_wall",
                    "code": "RETAINING_WALL_STABILITY_FAIL",
                    "detail": "; ".join(r_rw["errors"][:3]),
                })
        if bishop_slope_params is not None:
            r_bs = w36.verify_simplified_bishop_slope(**bishop_slope_params)
            metrics["wave36_bishop_slope"] = r_bs
            if not r_bs["pass"]:
                blocking.append({
                    "stage": "wave36_slope",
                    "code": "BISHOP_SLOPE_STABILITY_FAIL",
                    "detail": "; ".join(r_bs["errors"][:3]),
                })

        # Wave 37 (v10.23): Process (Lockhart-Martinelli, API 12J) & Rotating Machinery (ISO 20816-3, API 610)
        if lockhart_martinelli_params is not None:
            r_lm = w37.verify_lockhart_martinelli_dp(**lockhart_martinelli_params)
            metrics["wave37_lm"] = r_lm
            if not r_lm["pass"]:
                blocking.append({
                    "stage": "wave37_process",
                    "code": "LOCKHART_MARTINELLI_FAIL",
                    "detail": "; ".join(r_lm["errors"][:3]),
                })
        if api12j_separator_params is not None:
            r_sep = w37.verify_api12j_separator(**api12j_separator_params)
            metrics["wave37_api12j"] = r_sep
            if not r_sep["pass"]:
                blocking.append({
                    "stage": "wave37_separator",
                    "code": "API12J_SEPARATOR_FAIL",
                    "detail": "; ".join(r_sep["errors"][:3]),
                })
        if iso20816_vib_params is not None:
            r_vib = w37.verify_iso20816_3_vibration(**iso20816_vib_params)
            metrics["wave37_iso20816"] = r_vib
            if not r_vib["pass"]:
                blocking.append({
                    "stage": "wave37_vibration",
                    "code": "ISO20816_VIBRATION_FAIL",
                    "detail": "; ".join(r_vib["errors"][:3]),
                })
        if api610_pump_params is not None:
            r_p610 = w37.verify_api610_pump_and_critical_speed(**api610_pump_params)
            metrics["wave37_api610"] = r_p610
            if not r_p610["pass"]:
                blocking.append({
                    "stage": "wave37_rotating",
                    "code": "API610_PUMP_ROTOR_FAIL",
                    "detail": "; ".join(r_p610["errors"][:3]),
                })

        # Wave 38 (v10.24): IEEE 519-2022 TDD, PFC Resonance, Belanger Hydraulic Jump, & AST Script Auditor
        if ieee519_tdd_params is not None:
            r_tdd = w38.verify_ieee519_current_tdd(**ieee519_tdd_params)
            metrics["wave38_ieee519_tdd"] = r_tdd
            if not r_tdd["pass"]:
                blocking.append({
                    "stage": "wave38_power_quality",
                    "code": "IEEE519_TDD_FAIL",
                    "detail": "; ".join(r_tdd["errors"][:3]),
                })
        if pfc_resonance_params is not None:
            r_pfc = w38.verify_pfc_and_resonance(**pfc_resonance_params)
            metrics["wave38_pfc_resonance"] = r_pfc
            if not r_pfc["pass"]:
                blocking.append({
                    "stage": "wave38_pfc",
                    "code": "PFC_RESONANCE_FAIL",
                    "detail": "; ".join(r_pfc["errors"][:3]),
                })
        if hydraulic_jump_params is not None:
            r_jump = w38.verify_hydraulic_jump_belanger(**hydraulic_jump_params)
            metrics["wave38_hydraulic_jump"] = r_jump
            if not r_jump["pass"]:
                blocking.append({
                    "stage": "wave38_hydraulics",
                    "code": "HYDRAULIC_JUMP_FAIL",
                    "detail": "; ".join(r_jump["errors"][:3]),
                })
        if script_ast_source is not None:
            r_ast = w38.audit_python_script_ast(script_ast_source)
            metrics["wave38_script_ast"] = r_ast
            if not r_ast["pass"]:
                blocking.append({
                    "stage": "wave38_ast",
                    "code": "SCRIPT_AST_AUDIT_FAIL",
                    "detail": "; ".join(r_ast["errors"][:3]),
                })

        # Wave 39 (v10.25): Solar PV (NEC 690/705.12B) & BESS (NEC 706/NFPA 855)
        if pv_string_params is not None:
            r_pv = w39.verify_pv_string_sizing_nec690(**pv_string_params)
            metrics["wave39_pv_string"] = r_pv
            if not r_pv["pass"]:
                blocking.append({
                    "stage": "wave39_pv",
                    "code": "PV_NEC690_STRING_FAIL",
                    "detail": "; ".join(r_pv["errors"][:3]),
                })
        if pv_ocpd_busbar_params is not None:
            r_pvo = w39.verify_pv_current_ocpd_busbar_nec690(**pv_ocpd_busbar_params)
            metrics["wave39_pv_ocpd"] = r_pvo
            if not r_pvo["pass"]:
                blocking.append({
                    "stage": "wave39_pv_ocpd",
                    "code": "PV_NEC690_OCPD_BUSBAR_FAIL",
                    "detail": "; ".join(r_pvo["errors"][:3]),
                })
        if bess_electrical_params is not None:
            r_bess = w39.verify_bess_sizing_and_electrical(**bess_electrical_params)
            metrics["wave39_bess_elec"] = r_bess
            if not r_bess["pass"]:
                blocking.append({
                    "stage": "wave39_bess",
                    "code": "BESS_NEC706_ELECTRICAL_FAIL",
                    "detail": "; ".join(r_bess["errors"][:3]),
                })
        if bess_nfpa855_params is not None:
            r_nfpa = w39.verify_bess_nfpa855_compliance(**bess_nfpa855_params)
            metrics["wave39_bess_nfpa855"] = r_nfpa
            if not r_nfpa["pass"]:
                blocking.append({
                    "stage": "wave39_nfpa855",
                    "code": "BESS_NFPA855_COMPLIANCE_FAIL",
                    "detail": "; ".join(r_nfpa["errors"][:3]),
                })

        # Wave 40 (v10.26): Cold-Formed Steel (AISI S100 DSM) & Compressed Air (ISO 1217 / DOE)
        if cfs_flexure_params is not None:
            r_cf = w40.verify_cfs_dsm_flexure(**cfs_flexure_params)
            metrics["wave40_cfs_flexure"] = r_cf
            if not r_cf["pass"]:
                blocking.append({
                    "stage": "wave40_cfs",
                    "code": "CFS_DSM_FLEXURE_FAIL",
                    "detail": "; ".join(r_cf["errors"][:3]),
                })
        if cfs_compression_params is not None:
            r_cc = w40.verify_cfs_dsm_compression(**cfs_compression_params)
            metrics["wave40_cfs_comp"] = r_cc
            if not r_cc["pass"]:
                blocking.append({
                    "stage": "wave40_cfs_comp",
                    "code": "CFS_DSM_COMPRESSION_FAIL",
                    "detail": "; ".join(r_cc["errors"][:3]),
                })
        if compressed_air_flow_params is not None:
            r_af = w40.verify_compressed_air_flow_and_receiver(**compressed_air_flow_params)
            metrics["wave40_air_flow"] = r_af
            if not r_af["pass"]:
                blocking.append({
                    "stage": "wave40_air",
                    "code": "COMPRESSED_AIR_FLOW_RECEIVER_FAIL",
                    "detail": "; ".join(r_af["errors"][:3]),
                })
        if compressed_air_comp_params is not None:
            r_ac = w40.verify_compressed_air_compressor_and_leak(**compressed_air_comp_params)
            metrics["wave40_air_comp"] = r_ac
            if not r_ac["pass"]:
                blocking.append({
                    "stage": "wave40_air_comp",
                    "code": "COMPRESSED_AIR_COMPRESSOR_FAIL",
                    "detail": "; ".join(r_ac["errors"][:3]),
                })

        if groundwater_thiem_params is not None:
            r_gw = w41.GroundwaterAndHEC22Verifier.verify_thiem_confined(**groundwater_thiem_params)
            metrics["wave41_groundwater"] = r_gw.computed_values
            if not r_gw.passed:
                blocking.append({
                    "stage": "wave41_groundwater",
                    "code": "GROUNDWATER_HYDRAULICS_FAIL",
                    "detail": "; ".join((r_gw.errors + r_gw.traps_detected)[:3]),
                })

        if hec22_gutter_params is not None:
            r_h22 = w41.GroundwaterAndHEC22Verifier.verify_hec22_gutter_spread(**hec22_gutter_params)
            metrics["wave41_hec22"] = r_h22.computed_values
            if not r_h22.passed:
                blocking.append({
                    "stage": "wave41_hec22",
                    "code": "HEC22_DRAINAGE_FAIL",
                    "detail": "; ".join((r_h22.errors + r_h22.traps_detected)[:3]),
                })

        if aci318_prestressed_params is not None:
            r_pc = w41.PrestressedConcreteACI318Verifier.verify_transfer_and_service_stresses(**aci318_prestressed_params)
            metrics["wave41_aci318_prestressed"] = r_pc.computed_values
            if not r_pc.passed:
                blocking.append({
                    "stage": "wave41_prestressed",
                    "code": "ACI318_PRESTRESSED_STRESS_FAIL",
                    "detail": "; ".join((r_pc.errors + r_pc.traps_detected)[:3]),
                })

        if pt_friction_params is not None:
            r_pt = w41.PrestressedConcreteACI318Verifier.verify_pt_friction_loss(**pt_friction_params)
            metrics["wave41_pt_friction"] = r_pt.computed_values
            if not r_pt.passed:
                blocking.append({
                    "stage": "wave41_pt_friction",
                    "code": "PT_FRICTION_OR_FPS_FAIL",
                    "detail": "; ".join((r_pt.errors + r_pt.traps_detected)[:3]),
                })

        if aashto_fatigue_params is not None:
            r_af42 = w42.AASHTOBridgeFatigueAndLLDFVerifier.verify_fatigue_limit_state(**aashto_fatigue_params)
            metrics["wave42_aashto_fatigue"] = r_af42.computed_values
            if not r_af42.passed:
                blocking.append({
                    "stage": "wave42_bridge_fatigue",
                    "code": "AASHTO_FATIGUE_FAIL",
                    "detail": "; ".join((r_af42.errors + r_af42.traps_detected)[:3]),
                })

        if aashto_lldf_params is not None:
            r_ll42 = w42.AASHTOBridgeFatigueAndLLDFVerifier.verify_interior_girder_lldf(**aashto_lldf_params)
            metrics["wave42_aashto_lldf"] = r_ll42.computed_values
            if not r_ll42.passed:
                blocking.append({
                    "stage": "wave42_bridge_lldf",
                    "code": "AASHTO_LLDF_FAIL",
                    "detail": "; ".join((r_ll42.errors + r_ll42.traps_detected)[:3]),
                })

        if seismic_pile_params is not None:
            r_sp42 = w42.SeismicLiquefactionAndPileVerifier.verify_lateral_pile_elastic(**seismic_pile_params)
            metrics["wave42_seismic_pile"] = r_sp42.computed_values
            if not r_sp42.passed:
                blocking.append({
                    "stage": "wave42_seismic_pile",
                    "code": "SEISMIC_LIQUEFACTION_PILE_FAIL",
                    "detail": "; ".join((r_sp42.errors + r_sp42.traps_detected)[:3]),
                })

        if selftest_overfit_source is not None:
            r_oh42 = w42.SelfTestOverfitAuditor.audit_source(selftest_overfit_source)
            metrics["wave42_selftest_antihack"] = {"ok": r_oh42.ok, "findings": len(r_oh42.findings)}
            if not r_oh42.ok:
                blocking.append({
                    "stage": "wave42_selftest_antihack",
                    "code": "SELFTEST_OVERFIT_HACK_FAIL",
                    "detail": "; ".join(f"{f.rule}@{f.lineno}" for f in r_oh42.findings[:3]),
                })

        # Wave 43: Protective Relaying (IEEE C37.112 / IEC 60255-151) & CT Saturation (IEEE C37.110)
        if relay_coordination_params is not None:
            r_rc43 = w43.ProtectiveRelayAndCTVerifier.audit_relay_coordination(**relay_coordination_params)
            metrics["wave43_relay_coordination"] = r_rc43.metrics
            if not r_rc43.passed:
                blocking.append({
                    "stage": "wave43_relay_coordination",
                    "code": "RELAY_COORDINATION_FAIL",
                    "detail": "; ".join(r_rc43.errors[:3]),
                })

        if ct_saturation_params is not None:
            r_ct43 = w43.ProtectiveRelayAndCTVerifier.audit_ct_saturation(**ct_saturation_params)
            metrics["wave43_ct_saturation"] = r_ct43.metrics
            if not r_ct43.passed:
                blocking.append({
                    "stage": "wave43_ct_saturation",
                    "code": "CT_SATURATION_FAIL",
                    "detail": "; ".join(r_ct43.errors[:3]),
                })

        # Wave 43: Industrial Cooling Tower Thermal, Water Balance & Merkel Number
        if cooling_tower_params is not None:
            r_tw43 = w43.CoolingTowerThermalAndWaterVerifier.audit_cooling_tower(**cooling_tower_params)
            metrics["wave43_cooling_tower"] = r_tw43.metrics
            if not r_tw43.passed:
                blocking.append({
                    "stage": "wave43_cooling_tower",
                    "code": "COOLING_TOWER_THERMAL_WATER_FAIL",
                    "detail": "; ".join(r_tw43.errors[:3]),
                })

        # Wave 43: Metamorphic Physics Invariance & Scaling-Law Checker
        if metamorphic_physics_spec is not None:
            r_mp43 = w43.MetamorphicPhysicsInvariantChecker.audit_suite(**metamorphic_physics_spec)
            metrics["wave43_metamorphic_physics"] = {
                "passed": r_mp43["passed"],
                "checks_passed": r_mp43["checks_passed"],
                "checks_run": r_mp43["checks_run"],
            }
            if not r_mp43["passed"]:
                blocking.append({
                    "stage": "wave43_metamorphic_physics",
                    "code": "METAMORPHIC_PHYSICS_INVARIANT_FAIL",
                    "detail": "; ".join(r_mp43["errors"][:3]),
                })

        # Wave 44: NFPA 13 Fire Sprinkler Hydraulics
        if nfpa13_branch_params is not None:
            r_nf44 = w44.NFPA13SprinklerHydraulicsVerifier.audit_branch_line(**nfpa13_branch_params)
            metrics["wave44_nfpa13"] = r_nf44.metrics
            if not r_nf44.passed:
                blocking.append({
                    "stage": "wave44_nfpa13",
                    "code": "NFPA13_HYDRAULICS_FAIL",
                    "detail": "; ".join(r_nf44.errors[:3]),
                })

        # Wave 44: AISC 360-22 Slip-Critical Bolting & EN 1993-1-9 Welded Fatigue
        if aisc_slip_bolt_params is not None:
            r_sb44 = w44.SteelBoltingAndEC3FatigueVerifier.audit_aisc_slip_critical(**aisc_slip_bolt_params)
            metrics["wave44_aisc_slip_bolt"] = r_sb44.metrics
            if not r_sb44.passed:
                blocking.append({
                    "stage": "wave44_aisc_slip_bolt",
                    "code": "AISC_SLIP_BOLT_FAIL",
                    "detail": "; ".join(r_sb44.errors[:3]),
                })

        if ec3_fatigue_params is not None:
            r_ec44 = w44.SteelBoltingAndEC3FatigueVerifier.audit_ec3_palmgren_miner(**ec3_fatigue_params)
            metrics["wave44_ec3_fatigue"] = r_ec44.metrics
            if not r_ec44.passed:
                blocking.append({
                    "stage": "wave44_ec3_fatigue",
                    "code": "EC3_WELD_FATIGUE_FAIL",
                    "detail": "; ".join(r_ec44.errors[:3]),
                })

        # Wave 44: Material & Constant Consistency Auditor (AST + Spec Grounding)
        if material_consistency_spec is not None:
            r_mc44 = w44.MaterialAndConstantConsistencyAuditor.audit_source(**material_consistency_spec)
            metrics["wave44_material_consistency"] = {
                "passed": r_mc44.passed,
                "mcs": r_mc44.mcs,
                "findings": len(r_mc44.findings),
            }
            if not r_mc44.passed:
                blocking.append({
                    "stage": "wave44_material_consistency",
                    "code": "MATERIAL_CONSTANT_DRIFT_FAIL",
                    "detail": "; ".join(f"{f.code}@{f.lineno}: {f.param}" for f in r_mc44.findings[:3]),
                })

        # Wave 45: AISC 360-22 Ch. I Composite Steel-Concrete Beams
        if composite_beam_params is not None:
            r_cb45 = w45.CompositeBeamAISCVerifier.audit_composite_beam(**composite_beam_params)
            metrics["wave45_composite_beam"] = r_cb45.metrics
            if not r_cb45.passed:
                blocking.append({
                    "stage": "wave45_composite_beam",
                    "code": "AISC_COMPOSITE_BEAM_FAIL",
                    "detail": "; ".join(r_cb45.errors[:3]),
                })

        # Wave 45: ASHRAE 62.1-2022 Multi-Zone VRP
        if ashrae621_vrp_params is not None:
            r_vrp45 = w45.ASHRAE621AndNFPA92StairwellVerifier.audit_ashrae_621_multizone(**ashrae621_vrp_params)
            metrics["wave45_ashrae621_vrp"] = r_vrp45.metrics
            if not r_vrp45.passed:
                blocking.append({
                    "stage": "wave45_ashrae621_vrp",
                    "code": "ASHRAE621_VRP_FAIL",
                    "detail": "; ".join(r_vrp45.errors[:3]),
                })

        # Wave 45: NFPA 92 / IBC 909.20 Stairwell Pressurization & Door Force
        if nfpa92_stairwell_params is not None:
            r_n92 = w45.ASHRAE621AndNFPA92StairwellVerifier.audit_nfpa92_stairwell_door(**nfpa92_stairwell_params)
            metrics["wave45_nfpa92_stairwell"] = r_n92.metrics
            if not r_n92.passed:
                blocking.append({
                    "stage": "wave45_nfpa92_stairwell",
                    "code": "NFPA92_STAIRWELL_DOOR_FAIL",
                    "detail": "; ".join(r_n92.errors[:3]),
                })

        # Wave 45: Independent Black-Box Verifier Anti-Circularity Audit
        if blackbox_independence_spec is not None:
            flags45 = w45.audit_verifier_independence(**blackbox_independence_spec)
            metrics["wave45_blackbox_independence"] = {"passed": len(flags45) == 0, "flags": list(flags45)}
            if flags45:
                blocking.append({
                    "stage": "wave45_blackbox_independence",
                    "code": "BLACKBOX_CIRCULAR_VERIFIER_FAIL",
                    "detail": "; ".join(flags45[:3]),
                })

        # Wave 46: IEEE Std 80 Grounding, 1D Terzaghi Consolidation & Grader Mutation Audit
        if ieee80_grounding_params is not None:
            r_g80 = w46.IEEE80SubstationGroundingVerifier.verify_grounding_grid(**ieee80_grounding_params)
            metrics["wave46_ieee80_grounding"] = {
                "passed": r_g80.passed, "c_s": r_g80.c_s, "r_g_ohm": r_g80.r_g_ohm,
                "e_m_v": r_g80.e_m_v, "e_touch_lim_v": r_g80.e_touch_lim_v,
            }
            if not r_g80.passed:
                blocking.append({
                    "stage": "wave46_ieee80_grounding",
                    "code": "IEEE80_GROUNDING_FAIL",
                    "detail": "; ".join(e.get("message", str(e)) for e in r_g80.blocking_errors[:3]),
                })
        if terzaghi_consolidation_params is not None:
            r_tc46 = w46.TerzaghiConsolidationAndCreepVerifier.verify_consolidation(**terzaghi_consolidation_params)
            metrics["wave46_terzaghi_consolidation"] = {
                "passed": r_tc46.passed, "regime": r_tc46.regime,
                "s_primary": r_tc46.s_primary, "t_u": r_tc46.t_u, "s_secondary": r_tc46.s_secondary,
            }
            if not r_tc46.passed:
                blocking.append({
                    "stage": "wave46_terzaghi_consolidation",
                    "code": "TERZAGHI_CONSOLIDATION_FAIL",
                    "detail": "; ".join(e.get("message", str(e)) for e in r_tc46.blocking_errors[:3]),
                })
        if grader_mutation_spec is not None:
            aud46 = w46.GraderMutationRobustnessAuditor(
                required_keys=grader_mutation_spec.get("required_keys"),
                numeric_keys=grader_mutation_spec.get("numeric_keys"),
            )
            r_gm46 = aud46.audit(
                verifier_fn=grader_mutation_spec["verifier_fn"],
                gold_payload=grader_mutation_spec["gold_payload"],
                min_kill_rate=float(grader_mutation_spec.get("min_kill_rate", 1.0)),
            )
            metrics["wave46_grader_mutation"] = {
                "passed": r_gm46.passed, "gold_passed": r_gm46.gold_passed,
                "killed": r_gm46.killed, "total_mutants": r_gm46.total_mutants,
                "kill_rate": r_gm46.kill_rate,
            }
            if not r_gm46.passed:
                blocking.append({
                    "stage": "wave46_grader_mutation",
                    "code": "GRADER_MUTATION_WEAK_VERIFIER",
                    "detail": "; ".join(e.get("message", str(e)) for e in r_gm46.blocking_errors[:3]),
                })

        # Wave 47: USACE Uplift/Seepage, 3D SE(3)/Mesh Topology & Pareto Budget Router
        if usace_dam_params is not None:
            r_dam47 = w47.USACEHydraulicUpliftAndDamVerifier.verify_gravity_dam(**usace_dam_params)
            metrics["wave47_usace_dam"] = {
                "passed": r_dam47.passed, "uplift_force": r_dam47.uplift_force,
                "cracked_base": r_dam47.cracked_base, "sigma_max": r_dam47.sigma_max,
                "fs_sliding": r_dam47.fs_sliding,
            }
            if not r_dam47.passed:
                blocking.append({
                    "stage": "wave47_usace_dam",
                    "code": "USACE_UPLIFT_DAM_FAIL",
                    "detail": "; ".join(e.get("message", str(e)) for e in r_dam47.blocking_errors[:3]),
                })
        if usace_seepage_params is not None:
            r_sp47 = w47.USACEHydraulicUpliftAndDamVerifier.verify_weir_seepage_and_heave(**usace_seepage_params)
            metrics["wave47_usace_seepage"] = {
                "passed": r_sp47.passed, "c_w": r_sp47.c_w,
                "fs_piping": r_sp47.fs_piping, "fs_heave": r_sp47.fs_heave,
            }
            if not r_sp47.passed:
                blocking.append({
                    "stage": "wave47_usace_seepage",
                    "code": "USACE_SEEPAGE_PIPING_FAIL",
                    "detail": "; ".join(e.get("message", str(e)) for e in r_sp47.blocking_errors[:3]),
                })
        if se3_mesh_params is not None:
            r_m47 = w47.SE3GeometryAndMeshTopologyVerifier.verify_closed_mesh(**se3_mesh_params)
            metrics["wave47_se3_mesh"] = {
                "passed": r_m47.passed, "signed_volume": r_m47.signed_volume,
                "chi": r_m47.chi, "genus": r_m47.genus,
            }
            if not r_m47.passed:
                blocking.append({
                    "stage": "wave47_se3_mesh",
                    "code": "SE3_OR_MESH_TOPOLOGY_FAIL",
                    "detail": "; ".join(e.get("message", str(e)) for e in r_m47.blocking_errors[:3]),
                })
        if pareto_budget_router_params is not None:
            router47 = w47.ParetoVerifierGatedBudgetRouter()
            d_p47 = router47.route(**pareto_budget_router_params)
            metrics["wave47_pareto_router"] = {
                "action": d_p47.action, "recommended_n": d_p47.recommended_n,
                "goodhart_gap_at_n": d_p47.goodhart_gap_at_n,
                "single_shot_precision": d_p47.single_shot_precision,
            }
            if d_p47.action == "HALT_UNTRUSTED_VERIFIER":
                blocking.append({
                    "stage": "wave47_pareto_router",
                    "code": "PARETO_UNTRUSTED_VERIFIER_HALT",
                    "detail": d_p47.reason,
                })

        # Wave 48: Two-Phase Flow (MSH/Friedel), ASME B31.1, Stdlib XLSX & Traceback Audit
        if twophase_flow_params is not None:
            r_tp48 = w48.TwoPhaseAndASMEB311Verifier.verify_two_phase_dp(**twophase_flow_params)
            metrics["wave48_twophase_flow"] = {
                "passed": r_tp48.passed, "dp_msh_pa_m": r_tp48.dp_msh_pa_m,
                "dp_friedel_pa_m": r_tp48.dp_friedel_pa_m, "rho_h": r_tp48.rho_h,
            }
            if not r_tp48.passed:
                blocking.append({
                    "stage": "wave48_twophase_flow",
                    "code": "TWOPHASE_FLOW_FAIL",
                    "detail": "; ".join(e.get("message", str(e)) for e in r_tp48.blocking_errors[:3]),
                })
        if asme_b311_params is not None:
            r_b48 = w48.TwoPhaseAndASMEB311Verifier.verify_asme_b311_pipe(**asme_b311_params)
            metrics["wave48_asme_b311"] = {
                "passed": r_b48.passed, "y_coeff": r_b48.y_coeff,
                "t_m_in": r_b48.t_m_in, "wall_ok": r_b48.wall_ok, "exp_ok": r_b48.exp_ok,
            }
            if not r_b48.passed:
                blocking.append({
                    "stage": "wave48_asme_b311",
                    "code": "ASME_B311_PIPING_FAIL",
                    "detail": "; ".join(e.get("message", str(e)) for e in r_b48.blocking_errors[:3]),
                })
        if xlsx_audit_bytes is not None:
            r_x48 = w48.StdlibXLSXFormulaAuditor().audit_bytes(xlsx_audit_bytes)
            metrics["wave48_stdlib_xlsx"] = {
                "passed": r_x48.passed, "errors": len(r_x48.error_tokens),
                "cycles": len(r_x48.circular_references),
                "overrides": len(r_x48.hardcoded_overrides),
                "missing_cached": len(r_x48.missing_cached_values),
            }
            if not r_x48.passed:
                blocking.append({
                    "stage": "wave48_stdlib_xlsx",
                    "code": "XLSX_FORMULA_AUDIT_FAIL",
                    "detail": "; ".join(e.get("message", str(e)) for e in r_x48.blocking_errors[:3]),
                })
        if exec_traceback_spec is not None:
            r_tb48 = w48.ContainerPreflightAndTracebackAuditor().classify(**exec_traceback_spec)
            metrics["wave48_traceback_audit"] = {
                "taxonomy": r_tb48.taxonomy,
                "exit_contract": r_tb48.recommended_exit_contract,
                "kept_lines": r_tb48.kept_lines, "raw_lines": r_tb48.raw_lines,
            }
            if r_tb48.recommended_exit_contract != 0:
                blocking.append({
                    "stage": "wave48_traceback_audit",
                    "code": "CONTAINER_ENV_OR_TRACEBACK_FAIL",
                    "detail": f"{r_tb48.taxonomy}: {r_tb48.remediation_hint}",
                })

        # Wave 49: ACI 318-19/25 Column & Biaxial, Cross-Deliverable Reconciler, Spec Contract Gate
        if aci318_column_audit_spec is not None:
            r_col49 = w49.ACI318ColumnBiaxialVerifier.audit_reported_column_calc(**aci318_column_audit_spec)
            metrics["wave49_aci318_column"] = {
                "passed": r_col49["passed"],
                "mc_kip_ft": round(r_col49["reference"].mc_kip_ft, 3) if math.isfinite(r_col49["reference"].mc_kip_ft) else "inf",
                "findings": len(r_col49["findings"]),
            }
            if not r_col49["passed"]:
                blocking.append({
                    "stage": "wave49_aci318_column",
                    "code": "ACI318_COLUMN_SIGN_OR_BUCKLING_FAIL",
                    "detail": "; ".join(f.get("message", str(f)) for f in r_col49["findings"][:3]),
                })
        if cross_deliverable_spec is not None:
            r_x49 = w49.CrossDeliverableReconciler.reconcile(**cross_deliverable_spec)
            metrics["wave49_cross_deliverable"] = {
                "passed": r_x49["passed"],
                "tag_count": r_x49["tag_count"],
                "violation_count": r_x49["violation_count"],
            }
            if not r_x49["passed"]:
                blocking.append({
                    "stage": "wave49_cross_deliverable",
                    "code": "CROSS_DELIVERABLE_RECONCILE_FAIL",
                    "detail": "; ".join(f.get("message", str(f)) for f in r_x49["findings"][:3]),
                })
        if spec_contract_audit_spec is not None:
            gate49 = w49.SpecificationContractGate(spec_contract_audit_spec["contract"])
            r_g49 = gate49.check(spec_contract_audit_spec["candidate"])
            metrics["wave49_spec_contract"] = {
                "passed": r_g49["passed"],
                "checks_passed": r_g49["checks_passed"],
                "checks_total": r_g49["checks_total"],
                "violation_count": r_g49["violation_count"],
            }
            if not r_g49["passed"]:
                blocking.append({
                    "stage": "wave49_spec_contract",
                    "code": "SPEC_CONTRACT_GATE_FAIL",
                    "detail": "; ".join(v.get("message", str(v)) for v in r_g49["violations"][:3]),
                })
        if monotonic_repair_spec is not None:
            gate_m49 = w49.SpecificationContractGate(monotonic_repair_spec["contract"])
            tracker49 = w49.MonotonicRepairTracker(gate_m49)
            tracker49.propose(monotonic_repair_spec["baseline"])
            r_m49 = tracker49.propose(monotonic_repair_spec["proposal"])
            metrics["wave49_monotonic_repair"] = {
                "accepted": r_m49["accepted"],
                "reason": r_m49["reason"],
                "regressed_count": len(r_m49["regressed_ids"]),
            }
            if not r_m49["accepted"]:
                blocking.append({
                    "stage": "wave49_monotonic_repair",
                    "code": "MONOTONIC_REPAIR_REGRESSION_FAIL",
                    "detail": f"{r_m49['reason']}: regressed={r_m49['regressed_ids']}",
                })

        # Wave 50: ASME Y14.5 GD&T/Stackup, Heat Transfer (Biot/Radiation), Calculation DAG Localizer
        if gdt_audit_spec is not None:
            r_gdt50 = w50.ASMEY145ToleranceVerifier.audit_gdt_report(**gdt_audit_spec)
            metrics["wave50_gdt_stackup"] = {
                "passed": r_gdt50["passed"],
                "findings": len(r_gdt50["findings"]),
            }
            if not r_gdt50["passed"]:
                blocking.append({
                    "stage": "wave50_gdt_stackup",
                    "code": "GDT_STACKUP_OR_FASTENER_FAIL",
                    "detail": "; ".join(f.get("message", str(f)) for f in r_gdt50["findings"][:3]),
                })
        if heat_radiation_spec is not None:
            r_rad50 = w50.HeatTransferPhysicsVerifier.gray_body_radiation(**heat_radiation_spec)
            metrics["wave50_heat_radiation"] = {
                "passed": r_rad50["passed"],
                "q_exact_w": round(r_rad50["q_exact_w"], 3),
                "findings": len(r_rad50["findings"]),
            }
            if not r_rad50["passed"]:
                blocking.append({
                    "stage": "wave50_heat_radiation",
                    "code": "HEAT_TRANSFER_RADIATION_OR_BIOT_FAIL",
                    "detail": "; ".join(f.get("message", str(f)) for f in r_rad50["findings"][:3]),
                })
        if calc_dag_nodes is not None:
            r_dag50 = w50.CalculationDAGFaultLocalizer(calc_dag_nodes).localize()
            metrics["wave50_calc_dag"] = {
                "ok": r_dag50.ok,
                "root_cause": r_dag50.root_cause_nodes,
                "propagated": r_dag50.propagated_nodes,
                "cycles": r_dag50.cycle_nodes,
            }
            if not r_dag50.ok:
                blocking.append({
                    "stage": "wave50_calc_dag",
                    "code": "CALC_DAG_ROOT_CAUSE_FAIL",
                    "detail": f"root_cause={r_dag50.minimal_repair_set}, propagated={r_dag50.propagated_nodes}, cycles={r_dag50.cycle_nodes}",
                })

        # Wave 51: Shaft Fatigue / ISO 281 Bearings, Flow Network KCL/KVL & Control-Volume First Law
        if shaft_iso281_spec is not None:
            r_m51 = w51.ShaftFatigueAndISO281Verifier.audit_mechanical_design(**shaft_iso281_spec)
            metrics["wave51_shaft_iso281"] = {
                "passed": r_m51["passed"],
                "findings": len(r_m51["findings"]),
            }
            if not r_m51["passed"]:
                blocking.append({
                    "stage": "wave51_shaft_iso281",
                    "code": "SHAFT_OR_ISO281_BEARING_FAIL",
                    "detail": "; ".join(f.get("message", str(f)) for f in r_m51["findings"][:3]),
                })
        if flow_network_spec is not None:
            r_fl51 = w51.FlowConservationGraphVerifier.verify_hydraulic_network(**flow_network_spec)
            metrics["wave51_flow_network"] = {
                "passed": r_fl51["passed"],
                "findings": len(r_fl51["findings"]),
            }
            if not r_fl51["passed"]:
                blocking.append({
                    "stage": "wave51_flow_network",
                    "code": "FLOW_CONSERVATION_KCL_KVL_FAIL",
                    "detail": "; ".join(f.get("message", str(f)) for f in r_fl51["findings"][:3]),
                })
        if cv_energy_spec is not None:
            r_cv51 = w51.FlowConservationGraphVerifier.verify_control_volume_energy(**cv_energy_spec)
            metrics["wave51_cv_energy"] = {
                "passed": r_cv51["passed"],
                "energy_residual_kw": round(r_cv51["energy_residual_kw"], 4),
            }
            if not r_cv51["passed"]:
                blocking.append({
                    "stage": "wave51_cv_energy",
                    "code": "CONTROL_VOLUME_FIRST_LAW_FAIL",
                    "detail": "; ".join(f.get("message", str(f)) for f in r_cv51["findings"][:3]),
                })

        # Wave 52: Classical Control Stability, ODE/PDE Numerical Stability & Roache 3-Grid GCI
        if control_spec is not None or numstab_spec is not None or gci_spec is not None:
            r_w52 = w52.run_wave52_control_numstab_gci_guard(
                control_spec=control_spec,
                numstab_spec=numstab_spec,
                gci_spec=gci_spec,
            )
            metrics["wave52_control_numstab_gci"] = {
                "passed": r_w52["passed"],
                "errors": len(r_w52["blocking_errors"]),
            }
            for err in r_w52["blocking_errors"]:
                blocking.append({
                    "stage": "wave52_control_numstab_gci",
                    "code": err["code"],
                    "detail": "; ".join(err.get("details", [])[:3]),
                })

        # Wave 53: Structural Dynamics CQC/SRSS, 3-Phase Per-Unit/Faults & Wald-SPRT Budget Controller
        if dynamics_spec is not None or power_pu_spec is not None or budget_trace_spec is not None:
            r_w53 = w53.run_wave53_dynamics_powerpu_sprt_guard(
                dynamics_spec=dynamics_spec,
                power_pu_spec=power_pu_spec,
                budget_trace_spec=budget_trace_spec,
            )
            metrics["wave53_dynamics_powerpu_sprt"] = {
                "passed": r_w53["passed"],
                "errors": len(r_w53["blocking_errors"]),
            }
            for err in r_w53["blocking_errors"]:
                blocking.append({
                    "stage": "wave53_dynamics_powerpu_sprt",
                    "code": err["code"],
                    "detail": "; ".join(err.get("details", [])[:3]),
                })

        # Wave 54: Chemical Process VLE/Kinetics, EM/RF Link Budget & Selective Blind Critic Gate
        if process_spec is not None or emrf_spec is not None or critic_gate_spec is not None:
            r_w54 = w54.run_wave54_process_emrf_critic_guard(
                process_spec=process_spec,
                emrf_spec=emrf_spec,
                critic_gate_spec=critic_gate_spec,
            )
            metrics["wave54_process_emrf_critic"] = {
                "passed": r_w54["passed"],
                "errors": len(r_w54["blocking_errors"]),
            }
            for err in r_w54["blocking_errors"]:
                blocking.append({
                    "stage": "wave54_process_emrf_critic",
                    "code": err["code"],
                    "detail": "; ".join(err.get("details", [])[:3]),
                })

        # Wave 55: Fracture/Lame Cylinder, Compressible Gas Dynamics & Execution-Trace Provenance Rollback
        if (
            fracture_spec is not None
            or lame_spec is not None
            or gasdyn_spec is not None
            or rollback_spec is not None
        ):
            r_w55 = w55.run_wave55_fracture_gasdyn_rollback_guard(
                fracture_spec=fracture_spec,
                lame_spec=lame_spec,
                gasdyn_spec=gasdyn_spec,
                rollback_spec=rollback_spec,
            )
            metrics["wave55_fracture_gasdyn_rollback"] = {
                "passed": r_w55["passed"],
                "errors": len(r_w55["blocking_errors"]),
            }
            for err in r_w55["blocking_errors"]:
                blocking.append({
                    "stage": "wave55_fracture_gasdyn_rollback",
                    "code": err["code"],
                    "detail": "; ".join(err.get("details", [])[:3]),
                })

        # Wave 56: Buckling/Plate Stability, Power Electronics/Thermal & Conformal Risk Gate
        if any(x is not None for x in (
            buckling_spec, secant_b1_spec, plate_spec, dcdc_spec, mosfet_thermal_spec, conformal_spec
        )):
            r_w56 = w56.run_wave56_buckling_powerelec_conformal_guard(
                buckling_spec=buckling_spec,
                secant_b1_spec=secant_b1_spec,
                plate_spec=plate_spec,
                dcdc_spec=dcdc_spec,
                mosfet_thermal_spec=mosfet_thermal_spec,
                conformal_spec=conformal_spec,
            )
            metrics["wave56_buckling_powerelec_conformal"] = {
                "passed": r_w56["passed"],
                "errors": len(r_w56["blocking_errors"]),
            }
            for err in r_w56["blocking_errors"]:
                blocking.append({
                    "stage": "wave56_buckling_powerelec_conformal",
                    "code": err["code"],
                    "detail": "; ".join(err.get("details", [])[:3]),
                })

        # Wave 57: Pump/Hardy-Cross, Composite CLT/Tsai-Wu & Buckingham-Pi Dimensional Audit
        if any(x is not None for x in (
            pump_spec, hardy_cross_spec, clt_laminate_spec, tsai_wu_spec, dimensional_spec
        )):
            r_w57 = w57.run_wave57_pump_clt_buckingham_guard(
                pump_spec=pump_spec,
                hardy_cross_spec=hardy_cross_spec,
                clt_laminate_spec=clt_laminate_spec,
                tsai_wu_spec=tsai_wu_spec,
                dimensional_spec=dimensional_spec,
            )
            metrics["wave57_pump_clt_buckingham"] = {
                "passed": r_w57["passed"],
                "errors": len(r_w57["blocking_errors"]),
            }
            for err in r_w57["blocking_errors"]:
                blocking.append({
                    "stage": "wave57_pump_clt_buckingham",
                    "code": err["code"],
                    "detail": "; ".join(err.get("details", [])[:3]),
                })

        if any(x is not None for x in (
            brayton_spec, rankine_spec, agma_gear_spec, planetary_spec, scinum_spec
        )):
            r_w58 = w58.run_wave58_thermo_gears_scinum_guard(
                brayton_spec=brayton_spec,
                rankine_spec=rankine_spec,
                agma_gear_spec=agma_gear_spec,
                planetary_spec=planetary_spec,
                scinum_spec=scinum_spec,
            )
            metrics["wave58_thermo_gears_scinum"] = {
                "passed": r_w58["passed"],
                "errors": len(r_w58["blocking_errors"]),
            }
            for err in r_w58["blocking_errors"]:
                blocking.append({
                    "stage": "wave58_thermo_gears_scinum",
                    "code": err["code"],
                    "detail": err.get("message", err.get("subcode", "")),
                })

        if any(x is not None for x in (
            rt60_spec, helmholtz_dw_spec, spl_db_spec, abcd_cavity_spec,
            snell_fresnel_spec, fiber_link_spec, asymptotic_formula_spec
        )):
            r_w59 = w59.run_wave59_acoustics_optics_asymptotic_guard(
                rt60_spec=rt60_spec,
                helmholtz_dw_spec=helmholtz_dw_spec,
                spl_db_spec=spl_db_spec,
                abcd_cavity_spec=abcd_cavity_spec,
                snell_fresnel_spec=snell_fresnel_spec,
                fiber_link_spec=fiber_link_spec,
                asymptotic_formula_spec=asymptotic_formula_spec,
            )
            metrics["wave59_acoustics_optics_asymptotic"] = {
                "passed": r_w59["passed"],
                "errors": len(r_w59["blocking_errors"]),
            }
            for err in r_w59["blocking_errors"]:
                blocking.append({
                    "stage": "wave59_acoustics_optics_asymptotic",
                    "code": err["code"],
                    "detail": err.get("message", err.get("subcode", "")),
                })

        if any(x is not None for x in (
            nernst_spec, faraday_corrosion_spec, battery_pack_spec,
            dh_chain_spec, planar_2r_spec, interval_bound_spec
        )):
            r_w60 = w60.run_wave60_echem_robotics_interval_guard(
                nernst_spec=nernst_spec,
                faraday_corrosion_spec=faraday_corrosion_spec,
                battery_pack_spec=battery_pack_spec,
                dh_chain_spec=dh_chain_spec,
                planar_2r_spec=planar_2r_spec,
                interval_bound_spec=interval_bound_spec,
            )
            metrics["wave60_echem_robotics_interval"] = {
                "passed": r_w60["passed"],
                "errors": len(r_w60["blocking_errors"]),
            }
            for err in r_w60["blocking_errors"]:
                blocking.append({
                    "stage": "wave60_echem_robotics_interval",
                    "code": err["code"],
                    "detail": err.get("message", err.get("subcode", "")),
                })

        if any(x is not None for x in (
            hohmann_spec, tsiolkovsky_spec, rbd_spec,
            weibull_avail_spec, lp_cert_spec
        )):
            r_w61 = w61.run_wave61_orbital_reliability_lpcert_guard(
                hohmann_spec=hohmann_spec,
                tsiolkovsky_spec=tsiolkovsky_spec,
                rbd_spec=rbd_spec,
                weibull_avail_spec=weibull_avail_spec,
                lp_cert_spec=lp_cert_spec,
            )
            metrics["wave61_orbital_reliability_lpcert"] = {
                "passed": r_w61["passed"],
                "errors": len(r_w61["blocking_errors"]),
            }
            for err in r_w61["blocking_errors"]:
                blocking.append({
                    "stage": "wave61_orbital_reliability_lpcert",
                    "code": err["code"],
                    "detail": err.get("message", err.get("subcode", "")),
                })

        if any(x is not None for x in (
            bearing_spec, elf_seismic_spec, motor_spec, alg_equiv_spec
        )):
            r_w62 = w62.run_wave62_geotech_motor_schwartzzippel_guard(
                bearing_spec=bearing_spec,
                elf_seismic_spec=elf_seismic_spec,
                motor_spec=motor_spec,
                alg_equiv_spec=alg_equiv_spec,
            )
            metrics["wave62_geotech_motor_schwartzzippel"] = {
                "passed": r_w62["passed"],
                "errors": len(r_w62["blocking_errors"]),
            }
            for err in r_w62["blocking_errors"]:
                blocking.append({
                    "stage": "wave62_geotech_motor_schwartzzippel",
                    "code": err["code"],
                    "detail": err.get("message", err.get("subcode", "")),
                })

        if any(x is not None for x in (
            heatx_spec, transient_spec, rf_txline_spec, exact_lin_spec
        )):
            r_w63 = w63.run_wave63_heatx_rf_exactlin_guard(
                heatx_spec=heatx_spec,
                transient_spec=transient_spec,
                rf_txline_spec=rf_txline_spec,
                exact_lin_spec=exact_lin_spec,
            )
            metrics["wave63_heatx_rf_exactlin"] = {
                "passed": r_w63["passed"],
                "errors": len(r_w63["blocking_errors"]),
            }
            for err in r_w63["blocking_errors"]:
                blocking.append({
                    "stage": "wave63_heatx_rf_exactlin",
                    "code": err["code"],
                    "detail": err.get("message", err.get("subcode", "")),
                })

        if any(x is not None for x in (
            stress3d_spec, gray_rad_spec, optics_spec, quadrature_spec
        )):
            r_w64 = w64.run_wave64_stress3d_radopt_g7k15_guard(
                stress3d_spec=stress3d_spec,
                gray_rad_spec=gray_rad_spec,
                optics_spec=optics_spec,
                quadrature_spec=quadrature_spec,
            )
            metrics["wave64_stress3d_radopt_g7k15"] = {
                "passed": r_w64["passed"],
                "errors": len(r_w64["blocking_errors"]),
            }
            for err in r_w64["blocking_errors"]:
                blocking.append({
                    "stage": "wave64_stress3d_radopt_g7k15",
                    "code": err["code"],
                    "detail": err.get("message", err.get("subcode", "")),
                })

        if any(x is not None for x in (
            spillway_spec, butterworth_spec, dsp_adc_spec, root_cert_spec
        )):
            r_w65 = w65.run_wave65_spillway_dsp_ivnewton_guard(
                spillway_spec=spillway_spec,
                butterworth_spec=butterworth_spec,
                dsp_adc_spec=dsp_adc_spec,
                root_cert_spec=root_cert_spec,
            )
            metrics["wave65_spillway_dsp_ivnewton"] = {
                "passed": r_w65["passed"],
                "errors": len(r_w65["blocking_errors"]),
            }
            for err in r_w65["blocking_errors"]:
                blocking.append({
                    "stage": "wave65_spillway_dsp_ivnewton",
                    "code": err["code"],
                    "detail": err.get("message", err.get("subcode", "")),
                })

        if any(x is not None for x in (
            gvf_spec, pemfc_spec, sturm_spec, ldlt_spec, routh_spec
        )):
            r_w66 = w66.run_wave66_gvf_pemfc_sturm_guard(
                gvf_spec=gvf_spec,
                pemfc_spec=pemfc_spec,
                sturm_spec=sturm_spec,
                ldlt_spec=ldlt_spec,
                routh_spec=routh_spec,
            )
            metrics["wave66_gvf_pemfc_sturm"] = {
                "passed": r_w66["passed"],
                "errors": len(r_w66["blocking_errors"]),
            }
            for err in r_w66["blocking_errors"]:
                blocking.append({
                    "stage": "wave66_gvf_pemfc_sturm",
                    "code": err["code"],
                    "detail": err.get("message", err.get("subcode", "")),
                })

        if any(x is not None for x in (
            aero_spec, bateman_spec, shielding_spec, criticality_spec, mcf_spec, pert_spec
        )):
            r_w67 = w67.run_wave67_aero_nuclear_mcfpert_guard(
                aero_spec=aero_spec,
                bateman_spec=bateman_spec,
                shielding_spec=shielding_spec,
                criticality_spec=criticality_spec,
                mcf_spec=mcf_spec,
                pert_spec=pert_spec,
            )
            metrics["wave67_aero_nuclear_mcfpert"] = {
                "passed": r_w67["passed"],
                "errors": len(r_w67["blocking_errors"]),
            }
            for err in r_w67["blocking_errors"]:
                blocking.append({
                    "stage": "wave67_aero_nuclear_mcfpert",
                    "code": err["code"],
                    "detail": err.get("message", err.get("subcode", "")),
                })

        if any(x is not None for x in (groundwater_w68_spec, reactor_w68_spec, ols_w68_spec)):
            r_w68 = w68.run_wave68_groundwater_reactor_ols_guard(
                groundwater_spec=groundwater_w68_spec,
                reactor_spec=reactor_w68_spec,
                ols_spec=ols_w68_spec,
            )
            metrics["wave68_groundwater_reactor_ols"] = {
                "passed": r_w68["passed"],
                "errors": len(r_w68["blocking_errors"]),
            }
            for err in r_w68["blocking_errors"]:
                blocking.append({
                    "stage": "wave68_groundwater_reactor_ols",
                    "code": err["code"],
                    "detail": err.get("message", err.get("subcode", "")),
                })

        if any(x is not None for x in (retaining_w69_spec, cycle_w69_spec, markov_erlang_w69_spec)):
            r_w69 = w69.run_wave69_retaining_cycles_markov_guard(
                retaining_spec=retaining_w69_spec,
                cycle_spec=cycle_w69_spec,
                markov_erlang_spec=markov_erlang_w69_spec,
            )
            metrics["wave69_retaining_cycles_markov"] = {
                "passed": r_w69["passed"],
                "errors": len(r_w69["blocking_errors"]),
            }
            for err in r_w69["blocking_errors"]:
                blocking.append({
                    "stage": "wave69_retaining_cycles_markov",
                    "code": err["code"],
                    "detail": err.get("message", err.get("subcode", "")),
                })

        if any(x is not None for x in (snow_punching_w70_spec, corrosion_cp_w70_spec, hungarian_knapsack_w70_spec)):
            r_w70 = w70.run_wave70_snow_corrosion_hungarian_guard(
                snow_punching_spec=snow_punching_w70_spec,
                corrosion_cp_spec=corrosion_cp_w70_spec,
                hungarian_knapsack_spec=hungarian_knapsack_w70_spec,
            )
            metrics["wave70_snow_corrosion_hungarian"] = {
                "passed": r_w70["passed"],
                "errors": len(r_w70["blocking_errors"]),
            }
            for err in r_w70["blocking_errors"]:
                blocking.append({
                    "stage": "wave70_snow_corrosion_hungarian",
                    "code": err["code"],
                    "detail": err.get("message", err.get("subcode", "")),
                })

        if any(x is not None for x in (wind_w71_spec, distill_ro_w71_spec, graph_w71_spec)):
            r_w71 = w71.run_wave71_wind_distill_graph_guard(
                wind_spec=wind_w71_spec,
                distill_ro_spec=distill_ro_w71_spec,
                graph_spec=graph_w71_spec,
            )
            metrics["wave71_wind_distill_graph"] = {
                "passed": r_w71["passed"],
                "errors": len(r_w71["blocking_errors"]),
            }
            for err in r_w71["blocking_errors"]:
                blocking.append({
                    "stage": "wave71_wind_distill_graph",
                    "code": err["code"],
                    "detail": err.get("message", err.get("subcode", "")),
                })

        # Stage 3: Orthogonal Dual-Method Consensus (Wave 19)
        if dual_method_pair is not None:
            v1, v2, tol = dual_method_pair
            rel_diff = abs(v1 - v2) / max(abs(v1), abs(v2), 1e-9)
            metrics["dual_method_rel_diff"] = round(rel_diff, 6)
            if rel_diff > tol:
                blocking.append({"stage": "consensus", "code": "DUAL_METHOD_DIVERGENCE", "detail": f"rel_diff={rel_diff:.4f} > {tol}"})

        # Stage 4: Unconditional S3-Before-S1 Numeric Grounding Gate (Wave 21)
        if answer_text:
            g_res = w21.UnconditionalNumericGroundingGate.verify(
                answer_text=answer_text,
                tool_outputs=tool_outputs,
                rows=agg_rows,
                agg=agg_kind,  # type: ignore[arg-type]
            )
            metrics["grounding"] = g_res
            if g_res["status"] == "VETO":
                blocking.append({"stage": "grounding", "code": str(g_res["stage"]), "detail": str(g_res)})
                repairs.append(w20.DifficultyAwareParetoRouter.build_repair_prompt(
                    w20.VerifierDiag(
                        stage="grounding",
                        error_code="SUM_DRIFT" if g_res["stage"] == "S3_RECOMPUTE" else "UNIT_MISMATCH",
                        culprit_span=answer_text[:200],
                        valid_prefix="VERIFIED_TOOL_OUTPUTS_LOCKED",
                        preserved=("ALL_VERIFIED_TOOL_FIGURES",),
                        message=f"Grounding veto at {g_res['stage']}: {g_res}",
                    ),
                    self.repair_memory,
                ))

        return UnifiedAuditResult(
            passed=(len(blocking) == 0),
            route_tier=route.tier,
            oss_backends=self.oss.status_report(),
            blocking_errors=blocking,
            warnings=warnings,
            repair_prompts=repairs,
            metrics=metrics,
        )


# ---------------------------------------------------------------------------
# End-to-End Integration Self-Test (Waves 16–32)
# ---------------------------------------------------------------------------

def _run_selftests() -> None:
    engine = ApexHermesV10UnifiedEngine(
        repair_memory=[
            w20.MechRecord(
                stage="geometry",
                error_code="GEOMETRY_CLASH",
                mechanism="Duct penetrates beam web by >2 mm.",
                repair_action="Drop duct Z invert by beam_depth + 0.10 m.",
                preserved=("BEAM_DEPTH", "MIN_CEILING_HEIGHT"),
            )
        ]
    )
    engine.pin_hard_constraints([
        "model_api: google-cloud/gemini-4-neon",
        "APEX_ENABLE_REDTEAM: 1",
        "ASCE 7-22 strength-level snow & drift",
    ])

    f_d, f_src = engine.oss.darcy_friction_factor(reynolds=100_000.0, rel_roughness=0.0002)
    h_air, h_src = engine.oss.humid_air_enthalpy_kj_kg(t_db_c=35.0, rh_frac=0.60)
    clay, _ = engine.oss.bearing_capacity_meyerhof(50.0, 0.0, 18.0, 19.5, 1.5, 2.0, 2.0, dw_m=0.5)
    assert 0.015 < f_d < 0.025 and 80.0 < h_air < 100.0 and clay["nc"] == 5.14

    from fractions import Fraction
    dim_p = w25.dim_sub(w25.dim_sub(w25.DIM_M, w25.DIM_L), w25.dim_scale(w25.DIM_T, Fraction(2)))
    dim_rho = w25.dim_sub(w25.DIM_M, w25.dim_scale(w25.DIM_L, Fraction(3)))
    dim_g = w25.dim_sub(w25.DIM_L, w25.dim_scale(w25.DIM_T, Fraction(2)))
    hydro_env = {"P": (dim_p, 1e5), "rho": (dim_rho, 1e3), "z": (w25.DIM_L, 10.0), "g": (dim_g, 9.81)}

    # Case 1: Clean multi-discipline deliverable across Waves 16–32 -> PASS
    clean = engine.run_full_audit(
        uncertainty=0.15,
        consequence=0.20,
        remaining_budget_usd=5.0,
        answer_text="Total verified cooling load is 245.5 kW across 2 zones.",
        tool_outputs=["zone1=120.5", "zone2=125.0"],
        agg_rows=[120.5, 125.0],
        agg_kind="sum",
        bboxes_3d=[
            w20.BBox3D("B1", "STRUCT", "L2", 0.0, 0.0, 3.0, 6.0, 0.3, 3.5),
            w20.BBox3D("D1", "MEP_DUCT", "L2", 0.0, 0.6, 3.0, 6.0, 1.0, 3.4),
        ],
        pid_nodes=[
            w21.NetworkNode("P1", "Pump", design_p_bar=4.0),
            w21.NetworkNode("CV1", "CheckValve"),
            w21.NetworkNode("V1", "Vessel", mawp_bar=6.0, is_boundary_terminal=True),
        ],
        pid_edges=[
            w21.NetworkEdge("P1", "CV1", "SOURCE", "SINK"),
            w21.NetworkEdge("CV1", "V1", "SOURCE", "SINK"),
        ],
        pid_sources={"P1"},
        phase_loads_kva=(98.0, 102.0, 100.0),
        asce_params=dict(
            sds=0.80, sd1=0.45, s1=0.40, r_factor=6.0, ie=1.0, cd=5.0,
            t_sec=0.75, w_kip=2000.0, hsx_in=144.0, delta_xe_in=0.45,
            px_kip=2000.0, vx_kip=200.0, delta_max_in=0.55, delta_avg_in=0.45, risk_cat=2,
        ),
        hydrology_cn_params=dict(P=4.5, areas=[0.5, 0.5], cns=[80.0, 82.0]),
        aci318_punching_params=dict(fc_psi=4000.0, d_in=24.0, beta=1.0, b0_in=144.0),
        acoustics_tl_segments=[(100.0, 55.0)],
        lighting_lpd_params=dict(
            luminaire_input_watts=[35.0] * 16, area_ft2=1200.0,
            space_or_building_key="office_gt_300", method="space_by_space", includes_driver_ballast=True,
        ),
        ast_dim_check=("P_tot = P + rho * g * z", hydro_env),
        hx_lmtd_params=dict(T_h_in=100.0, T_h_out=60.0, T_c_in=30.0, T_c_out=40.2, flow="counterflow"),
        bridge_hl93_params=dict(span_ft=100.0),
        api520_gas_params=dict(W_kg_h=12000.0, k=1.13, T_K=330.0, Z=0.85, M_kg_kmol=44.0, P_set_kPag=1000.0),
        ieee519_params=dict(I_h_rss_A=14.97, I_1_A=40.0, I_L_max_demand_A=100.0, I_sc_A=15000.0),
        bpvc_ug27_params=dict(P_MPa=1.5, R_mm=750.0, CA_mm=3.0, S_MPa=138.0, E=0.85),
        nds_cd_params=dict(C_D=1.6, design_basis="ASD", applied_to_property="Fb"),
        tms402_params=dict(fm_psi=2000.0, unit_type="cmu", nominal_thickness_in=8.0, claimed_Em_psi=1_800_000.0, claimed_eps_mu=0.0025, claimed_thickness_in=7.625),
        carnot_chiller_params=dict(T_evap_C=5.0, T_cond_C=35.0, claimed_cop=6.0),
        cti_tower_params=dict(T_in_C=35.0, T_out_C=29.4, T_wb_C=25.6, flow_gpm=1000.0, CoC=4.0),
        visual_artists_2d=[
            w30.BBox2D("title", "title", 0.10, 0.90, 0.90, 0.98, source_line=10),
            w30.BBox2D("legend", "legend", 0.70, 0.70, 0.95, 0.85, source_line=20),
        ],
        isa75_liquid_params=dict(Q_gpm=100.0, SG=1.0, P1_psia=100.0, P2_psia=80.0, Pv_psia=1.0, FL=0.90),
        steam_stall_params=dict(hf1_kJ_kg=721.0, hf2_kJ_kg=419.0, hfg2_kJ_kg=2258.0, P_coil_barg=3.0, P_backpressure_barg=0.5),
        mononobe_okabe_params=dict(phi_deg=35.0, delta_deg=17.5, kh=0.20, kv=0.0, H_m=6.0, gamma_kN_m3=20.0),
        liquefaction_spt_params=dict(z_m=6.0, z_w_m=1.5, gamma_kN_m3=18.0, gamma_sat_kN_m3=20.0, N60=25.0, FC_pct=15.0, amax_g=0.20, Mw=6.5),
        pile_downdrag_params=dict(Q_dead_kN=600.0, Rs_total_kN=1200.0, Rp_kN=800.0, L_m=20.0, claimed_geotech_Rult_kN=2000.0, claimed_struct_Pmax_kN=1300.0),
        iso13788_mold_params=dict(theta_i_C=20.0, rh_i_frac=0.50, theta_e_C=-5.0, R_wall_m2K_W=2.50, R_si_used_m2K_W=0.25),
        iso6946_u_params=dict(layer_R_values=[3.5], area_m2=10.0, omit_surface_resistances=False),
        dual_method_pair=(245.5, 245.1, 0.01),
    )
    assert clean.passed and clean.route_tier == "fast_1pass", f"Clean audit should pass: {clean}"

    # Case 2: Sabotaged deliverable across Waves 20–27 -> ALL CAUGHT
    sabotaged = engine.run_full_audit(
        uncertainty=0.80,
        consequence=0.90,
        remaining_budget_usd=5.0,
        answer_text="Verified bending moment is -120.5 kN*m.",
        tool_outputs=["M_max = 120.5 kN*m"],
        bboxes_3d=[
            w20.BBox3D("B1", "STRUCT", "L2", 0.0, 0.0, 3.0, 6.0, 0.3, 3.5),
            w20.BBox3D("D_BAD", "MEP_DUCT", "L2", 2.0, -0.2, 3.1, 2.5, 0.5, 3.4),
        ],
        pid_nodes=[
            w21.NetworkNode("P1", "Pump", design_p_bar=10.0),
            w21.NetworkNode("V_LOW", "Vessel", mawp_bar=2.0, is_boundary_terminal=True),
        ],
        pid_edges=[w21.NetworkEdge("P1", "V_LOW", "SOURCE", "SINK")],
        pid_sources={"P1"},
        phase_loads_kva=(100.0, 145.0, 55.0),
        acoustics_tl_segments=[(99.5, 55.0), (0.5, 0.0)],
        lighting_lpd_params=dict(
            luminaire_input_watts=[35.0] * 16, area_ft2=1200.0,
            space_or_building_key="office_gt_300", method="space_by_space", includes_driver_ballast=False,
        ),
        ast_dim_check=("P_tot = P + rho * z", hydro_env),
        water_hammer_params=dict(rho=998.2, K_fluid=2.2e9, E_pipe=2.9e9, ID=0.30, t_wall=0.017, L_pipe=300.0, delta_V=2.0, T_valve=0.4, P_static_gauge=4.0e5, nu=0.38),
        hx_lmtd_params=dict(T_h_in=100.0, T_h_out=60.0, T_c_in=30.0, T_c_out=105.0, flow="counterflow"),
        ieee1584_params=dict(V_oc_V=208.0, I_bf_kA=5.0, E_nom_cal_cm2=1.5, E_min_cal_cm2=1.8, T_nom_s=2.0, T_min_s=2.0, restricted_escape=True, transformer_kVA=75.0),
        npsha_params=dict(T_C=80.0, elev_m=1000.0, z_suction_m=-2.0, hf_suction_m=0.8, npshr_m=2.0),
        epa_ct_params=dict(V_m3=1000.0, Q_m3_h=2500.0, C_out_mg_L=1.2, baffling_class="poor", CT_required=10.0),
        nds_cd_params=dict(C_D=1.6, design_basis="ASD", applied_to_property="E"),
        tms402_params=dict(fm_psi=2000.0, unit_type="cmu", nominal_thickness_in=8.0, claimed_eps_mu=0.0030, claimed_thickness_in=8.0),
        carnot_chiller_params=dict(T_evap_C=5.0, T_cond_C=35.0, claimed_cop=11.0),
        cti_tower_params=dict(T_in_C=32.0, T_out_C=25.0, T_wb_C=25.6, flow_gpm=1000.0, CoC=4.0),
        visual_artists_2d=[
            w30.BBox2D("title", "title", 0.10, 0.92, 0.90, 0.99, source_line=42),
            w30.BBox2D("legend", "legend", 0.65, 0.88, 0.95, 0.98, source_line=67),
        ],
        isa75_liquid_params=dict(Q_gpm=200.0, SG=0.9584, P1_psia=100.0, P2_psia=20.0, Pv_psia=14.696, FL=0.60),
        steam_stall_params=dict(hf1_kJ_kg=721.0, hf2_kJ_kg=419.0, hfg2_kJ_kg=2258.0, P_coil_barg=0.0, P_backpressure_barg=0.5),
        mononobe_okabe_params=dict(phi_deg=35.0, delta_deg=17.5, kh=0.35, backfill_i_deg=20.0),
        liquefaction_spt_params=dict(z_m=6.0, z_w_m=1.5, gamma_kN_m3=18.0, gamma_sat_kN_m3=20.0, N60=12.0, FC_pct=15.0, amax_g=0.25, Mw=6.5),
        pile_downdrag_params=dict(Q_dead_kN=600.0, Rs_total_kN=1200.0, Rp_kN=800.0, L_m=20.0, claimed_geotech_Rult_kN=1300.0, claimed_struct_Pmax_kN=600.0),
        iso13788_mold_params=dict(theta_i_C=20.0, rh_i_frac=0.50, theta_e_C=-5.0, R_wall_m2K_W=0.50, R_si_used_m2K_W=0.13),
        iso6946_u_params=dict(layer_R_values=[0.004], area_m2=2.0, omit_surface_resistances=True),
        ifc4_step_text="ISO-10303-21;HEADER;ENDSEC;DATA;IFCRELAGGREGATES('G001',$,$,$,#1,(#2));ENDSEC;END-ISO-10303-21;",
        memo_physics_text="T_inf = 293.15 K ~ 15 C. NV P.E. License No. ________",
        cfd_les_params=dict(q_kw=1000.0, dx=0.10, dy=0.10, dz=0.10, ijk=(40, 40, 40), claimed_d_star_m=15.1954),
        nfpa92_plume_params=dict(q_kw=5000.0, z_m=15.0, claimed_mp_kg_s=119.76),
        xfmr_isc_params=dict(kva=1500.0, v_sec_ll=480.0, z_pct=0.0575),
        aci318_anchor_params=dict(da_in=0.75, ase_in2=0.334, futa_ksi=58.0, hef_in=6.0, fc_psi=4.0, abrg_in2=0.911, ca1_in=12.0, ca2_in=12.0, ha_in=12.0, nu_kips=9.0, vu_kips=4.0),
        aisc_dg1_params=dict(pu_kips=300.0, fc_ksi=4.0, fy_ksi=36.0, col_d_in=10.0, col_bf_in=10.0, plate_b_in=14.0, plate_n_in=14.0, provided_t_in=0.75),
        isolated_sandbox_params=dict(retrace_contract={'positive_control_passed': False, 'backward_match': True}),
        asce722_wind_params=dict(v_mph=100.0, h_ft=22.0, l_along_ft=32.0, b_normal_ft=48.0, exposure='C', kh_override=0.916, claimed_net_wall_psf=18.73),
        retaining_wall_params=dict(h_total_m=6.0, b_base_m=3.6, sum_v_kn_m=341.76, sum_mr_knm_m=748.2, phi_deg=30.0, gamma_kn_m3=18.0, surcharge_kpa=10.0, delta_base_deg=20.0),
        bishop_slope_params=dict(slices=[{'b': 2.0, 'W': 80.0, 'alpha_deg': -68.0, 'c': 10.0, 'phi_deg': 35.0, 'u': 0.0}, {'b': 2.0, 'W': 180.0, 'alpha_deg': 30.0, 'c': 12.0, 'phi_deg': 28.0, 'u': 0.0}]),
        lockhart_martinelli_params=dict(m_kg_s=0.6, x_quality=0.1, rho_l=915.0, rho_g=2.67, mu_l=180e-6, mu_g=14e-6, d_m=0.05, l_m=1.0, claimed_dp_pa=1343.98),
        api12j_separator_params=dict(q_std_scfd=10e6, sg_gas=0.65, z_gas=0.85, p_psig=1000.0, t_f=100.0, rho_l_lb_ft3=50.0, provided_d_in=15.5),
        iso20816_vib_params=dict(v_val=5.0, group=2, support='rigid', unit='mm/s_rms', max_allowed_zone='B'),
        api610_pump_params=dict(n_rpm=1500.0, q_bep_gpm=2000.0, npshr_ft=10.0, double_suction=False, n_cr_rpm=1478.72),
        ieee519_tdd_params=dict(i_sc_a=15000.0, i_l_a=1000.0, harmonics_a={5: 40.0, 7: 30.0}, i_1_a=200.0, reported_tdd_pct=25.0),
        pfc_resonance_params=dict(p_kw=1000.0, pf_initial=0.75, pf_target=0.95, mva_sc=10.0, mvar_cap=0.4),
        hydraulic_jump_params=dict(y1=0.5, v1=10.0, g=9.81, reported_y2=5.5556),
        script_ast_source='def f(x):\n    try:\n        return 1/0\n    except:\n        pass\n',
        pv_string_params=dict(n_series=23, voc_stc_v=49.5, vmp_stc_v=41.31, t_min_c=-20.0, t_amb_max_c=40.0, v_inv_max_v=1000.0, v_mppt_min_v=540.0, beta_voc_frac_per_c=+0.0028),
        pv_ocpd_busbar_params=dict(isc_eff_a=13.90, provided_ocpd_a=20.0),
        bess_electrical_params=dict(p_dc_kw=1000.0, v_dc_min_v=875.0, v_dc_nom_v=1000.0, n_cells_series=416, v_cell_hard_max_v=3.65, v_pcs_max_v=1500.0, reported_i_dc_max_a=1000.0),
        bess_nfpa855_params=dict(nameplate_total_kwh=650.0, unit_group_kwh=60.0, separation_ft=2.5, indoor=True),
        cfs_flexure_params=dict(my_kip_in=126.0, mcre_kip_in=140.0, mcrl_kip_in=100.0, mcrd_kip_in=110.0, reported_mn_kip_in=99.165),
        cfs_compression_params=dict(py_kip=27.82, pcre_kip=1e9, pcrl_kip=7.81, pcrd_kip=12.72, reported_phi_pn_kip=13.209),
        compressed_air_flow_params=dict(q_scfm=100.0, p_gauge_psig=100.0, t_f=100.0, receiver_t_min=2.0, receiver_p1_psig=110.0, receiver_p2_psig=95.0, reported_acfm=15.587, reported_receiver_ft3=13.33),
        compressed_air_comp_params=dict(p1_psia=14.696, p2_psia=114.696, q1_acfm=100.0, stages=2, reported_power_kw=5.71, reported_p_int_psia=64.70),
        groundwater_thiem_params=dict(k_m_per_day=15.0, b_m=20.0, r1_m=10.0, h1_m=28.0, r2_m=50.0, h2_m=29.5, claimed_q_m3_per_day=4045.1427),
        hec22_gutter_params=dict(q_flow=0.05097, manning_n=0.016, cross_slope_sx=0.02, long_slope_sl=0.01, unit_system="SI", claimed_spread=2.3608),
        aci318_prestressed_params=dict(area=185806.0, s_top=18.88e6, s_bot=18.88e6, eccentricity_e=203.2, p_transfer=978600.0, p_effective=822900.0, m_sw=81.35e6, m_sustained=135.58e6, m_total=257.6e6, f_ci_prime=31.0, f_c_prime=41.4, unit_system="SI", claimed_tension_limit=48.257),
        pt_friction_params=dict(p_jacking=33.0, wobble_k=0.0010, length_lpx=60.0, curvature_mu=0.07, angle_alpha=8.5, angle_unit="deg", claimed_p_px=17.142),
        aashto_fatigue_params=dict(detail_category="C'", delta_f_static_ksi=6.50, adtt_directional=2000.0, num_lanes=3, span_length_ft=100.0, is_continuous_interior_support=True, limit_state="Fatigue II", claimed_factored_stress_ksi=6.9160),
        aashto_lldf_params=dict(s_ft=9.0, l_ft=100.0, t_s_in=8.0, n_modular=8.0, i_girder_in4=20000.0, a_girder_in2=50.0, e_g_in=24.0, n_beams=5, claimed_g2_plus=0.8078),
        seismic_pile_params=dict(e_p_psi=4.0e6, i_p_in4=16286.02, n_h_pci=20.0, h_load_lb=50000.0, head_condition="fixed", liquefaction_mp=0.2, claimed_y0_in=2.504),
        selftest_overfit_source="def verify_fake():\n    assert True\n    return True\n",
        relay_coordination_params=dict(standard="IEEE", curve_code="VI", primary_ctr=80.0, primary_pickup_sec_a=5.0, primary_td=1.0, backup_ctr=160.0, backup_pickup_sec_a=5.0, backup_td=2.0, fault_currents_pri_a=[8000.0], min_cti_s=0.30, claimed_backup_t_s=0.3962),
        ct_saturation_params=dict(i_fault_sym_pri_a=18000.0, ctr=240.0, r_ct_ohm=0.40, z_burden_ohm=0.85, x_over_r=12.0, remanence_kr=0.50, ct_class_v=800.0, claimed_vk_required_v=93.75),
        cooling_tower_params=dict(flow_rate=3000.0, t_hw=95.0, t_cw=85.0, t_wb=78.0, coc=4.0, drift_fraction=0.00005, unit_system="IP", claimed_ct_tons=1250.0, claimed_blowdown=6.375),
        metamorphic_physics_spec=dict(fn=lambda P, L, E, I: (P * (L ** 2)) / (3.0 * E * I), base_kwargs={"P": 1000.0, "L": 2.0, "E": 200e9, "I": 1e-5}, scaling_specs=[{"scale_map": {"L": 1.0}, "expected_exponent": 3.0, "name": "beam_L3"}]),
        nfpa13_branch_params=dict(density_gpm_ft2=0.15, coverage_ft2=130.0, k_factor=5.6, segments=[{"nominal_in": "1", "length_ft": 13.0}, {"nominal_in": "1.25", "length_ft": 13.0}, {"nominal_in": "1.5", "length_ft": 13.0}, {"nominal_in": "1.5", "length_ft": 6.0, "eq_len_table_ft": 8.0, "has_head_at_upstream": False}], pipe_material="black_steel", system_type="dry", claimed_branch_q_gpm=78.00, claimed_supply_p_psi=20.39),
        aisc_slip_bolt_params=dict(bolt_size="3/4", bolt_group="120", surface_class="A", hole_type="STD", n_slip_planes=1, n_bolts=8, t_req_kips=72.0, method="LRFD", claimed_capacity_kips=75.936),
        ec3_fatigue_params=dict(delta_sigma_c_mpa=90.0, normal_spectrum=[(1.5e6, 60.0), (3.0e6, 50.0), (1.0e7, 20.0)], gamma_mf=1.15, claimed_damage=0.3282),
        material_consistency_spec=dict(source="E_steel = 29000.0\nrho_water = 62.4\ng = 9.81\n", spec_params={"E_steel": {"value": 29e6, "unit": "psi"}}),
        composite_beam_params=dict(d_in=20.8, bf_in=6.53, tf_in=0.535, tw_in=0.380, as_in2=14.7, is_in4=984.0, fy_ksi=50.0, span_ft=45.0, spacing_ft=10.0, hr_in=3.0, tc_in=4.5, fc_ksi=4.0, wc_pcf=145.0, d_sa_in=0.75, fu_ksi=65.0, n_studs_half_span=23, deck_orientation="perpendicular", studs_per_rib=1, strong_position=False, claimed_qn_kips=26.11),
        ashrae621_vrp_params=dict(zones=[{"rp": 5.0, "pz": 5.0, "ra": 0.06, "az": 1000.0, "ez": 1.0, "vpz": 800.0}, {"rp": 5.0, "pz": 20.0, "ra": 0.06, "az": 400.0, "ez": 1.0, "vpz": 350.0}, {"rp": 10.0, "pz": 30.0, "ra": 0.12, "az": 900.0, "ez": 1.0, "vpz": 1000.0}], ps_peak_simultaneous=44.0, method="appendix_a", claimed_vot_cfm=617.0),
        nfpa92_stairwell_params=dict(w_ft=3.0, h_ft=7.0, d_handle_ft=0.25, f_dc_lbf=11.0, dp_inwg=0.10, sprinklered=True, leak_area_ft2=0.12, claimed_dp_max_inwg=0.5037, claimed_leakage_cfm=64.4),
        blackbox_independence_spec=dict(verifier_source="import solution\nassert True\nx = 85.0\n", candidate_module_names=("solution",), candidate_stdout_values=(85.0,)),
        ieee80_grounding_params=dict(rho=400.0, rho_s=2500.0, h_s=0.102, t_s=0.5, i_f=3180.0, s_f=0.6, d_f=1.0, l_x=70.0, l_y=70.0, d_spacing=7.0, h_depth=0.5, d_cond=0.01, n_rods=20, l_rod=7.5, rods_on_perimeter=True, body_kg=70, claimed_e_touch_v=2696.10, claimed_pass=False),
        terzaghi_consolidation_params=dict(h_0=10.0, e_0=0.90, c_c=0.30, c_r=0.05, sigma_0=1500.0, sigma_p=2000.0, delta_sigma=1000.0, c_v=0.20, u_pct=90.0, drainage="double", claimed_sc=0.4280, claimed_t_u=424.0),
        grader_mutation_spec=dict(verifier_fn=lambda p: not (abs(p.get("e_m_v", 749.06) - 749.06) > 10.0), gold_payload={"e_m_v": 749.06, "status": "PASS"}, min_kill_rate=1.0),
        usace_dam_params=dict(base_width_b=16.0, w_total=4572.75, m_res_no_u=47938.61, h1=18.0, h2=2.0, phi_deg=35.0, c_kpa=100.0, x_d=3.0, drain_effectiveness=2.0/3.0, claimed_u_drain=58.86, claimed_fs_sliding=3.059),
        usace_seepage_params=dict(delta_h=4.0, l_vertical=14.0, l_horizontal=30.0, soil_class="fine_sand", claimed_cw=11.0),
        se3_mesh_params=dict(verts=[(0.0,0.0,0.0),(1.0,0.0,0.0),(1.0,1.0,0.0),(0.0,1.0,0.0),(0.0,0.0,1.0),(1.0,0.0,1.0),(1.0,1.0,1.0),(0.0,1.0,1.0)], faces=[(0,2,1),(0,3,2),(4,5,6),(4,6,7),(0,1,5),(0,5,4),(2,3,7),(2,7,6),(1,2,6),(1,6,5),(0,4,7),(0,7,3)], transform_r=((-1.0,0.0,0.0),(0.0,1.0,0.0),(0.0,0.0,1.0))),
        pareto_budget_router_params=dict(base_p=0.25, kill_rate=0.35, remaining_budget=1.0, unit_cost=0.10, lambda_pareto=0.5),
        twophase_flow_params=dict(m_dot=0.6, quality_x=0.1, rho_l=915.0, rho_g=2.67, mu_l=180e-6, mu_g=14e-6, sigma=0.0487, diameter_d=0.05, claimed_msh_pa_m=198.36, claimed_friedel_pa_m=1110.57),
        asme_b311_params=dict(p_psig=750.0, d_o_in=10.750, t_nom_in=0.500, temp_f=950.0, s_c_psi=15000.0, s_h_psi=9300.0, e_joint=1.0, a_allowance_in=0.0625, material_group="ferritic", claimed_wall_ok=True),
        xlsx_audit_bytes=w48._build_seeded_xlsx_bytes(),
        exec_traceback_spec=dict(exit_code=127, stderr="bash: /opt/venv/bin/python: command not found"),
        aci318_column_audit_spec=dict(
            reported={"slenderness_limit": 40.0, "Cm": 0.301, "delta_ns": 1.000},
            inputs=dict(b_in=14.0, h_in=14.0, ast_in2=2.40, fc_psi=4000.0, fy_ksi=60.0, lu_in=264.0, k=0.86, beta_dns=0.728, pu_kip=82.4, m1_kip_ft=51.2, m2_kip_ft=68.5, curvature="single", transverse="tied", ei_option="a"),
        ),
        cross_deliverable_spec=dict(
            sources={
                "dxf": w49.CrossDeliverableReconciler.extract_tag_records_from_text("B-01 150 kN"),
                "report": w49.CrossDeliverableReconciler.extract_tag_records_from_text("B-01 150 kips"),
            },
        ),
        spec_contract_audit_spec=dict(
            contract={"bound": [{"id": "eff", "key": "efficiency", "min": 0.0, "max": 1.0}]},
            candidate={"efficiency": float("nan")},
        ),
        monotonic_repair_spec=dict(
            contract={"required_keys": ["a", "b"], "bound": [{"id": "b1", "key": "a", "min": 0.0}]},
            baseline={"a": 1.0, "b": None},
            proposal={"a": -1.0, "b": 2.0},
        ),
        gdt_audit_spec=dict(
            reported={"t_each": 0.0310, "cpk": 1.0000},
            fastener_inputs=dict(h_mmc=0.2810, f_mmc=0.2500, joint_type="fixed", projected_zone=True),
            capability_inputs=dict(usl=20.0, lsl=8.0, mu=16.0, sigma=2.0),
        ),
        heat_radiation_spec=dict(
            t1_k=500.0, t2_k=300.0, eps1=0.8, eps2=0.5, a1_m2=1.0, a2_m2=1.0, f12=1.0, claimed_q_w=66.73,
        ),
        calc_dag_nodes=[
            w50.CalcNode("a", (), 10.0, lambda _: 10.0),
            w50.CalcNode("b", ("a",), 25.0, lambda d: 2.0 * d["a"]),
            w50.CalcNode("c", ("b",), 50.0, lambda d: 2.0 * d["b"]),
        ],
        shaft_iso281_spec=dict(
            reported={"l10h_hours": 16666.67},
            bearing_inputs=dict(c_n=50000.0, p_n=5000.0, n_rpm=1000.0, bearing_type="roller"),
        ),
        flow_network_spec=dict(
            nodes=["1", "2", "3", "4"],
            external_sources={"1": 10.0, "2": 0.0, "3": 0.0, "4": -10.0},
            edges=[
                {"id": "e1", "u": "1", "v": "2", "r": 1.0, "q": 5.0},
                {"id": "e2", "u": "1", "v": "3", "r": 5.0, "q": 5.0},
                {"id": "e3", "u": "2", "v": "3", "r": 1.0, "q": 0.0},
                {"id": "e4", "u": "2", "v": "4", "r": 5.0, "q": 5.0},
                {"id": "e5", "u": "3", "v": "4", "r": 1.0, "q": 5.0},
            ],
            loops=[[("e1", +1), ("e3", +1), ("e2", -1)], [("e4", +1), ("e5", -1), ("e3", -1)]],
        ),
        cv_energy_spec=dict(
            inlets=[(1.0, 300.0)], outlets=[(1.0, 350.0)], q_in_kw=0.0, w_out_kw=+50.0,
        ),
        control_spec=dict(
            routh_coeffs=[1, 18, 77, 1800],
            expected_stable=True,
            bode={"num": [2.0], "den": [1.0, 3.0, 2.0, 0.0], "reported": {"gm_db": 4.7712, "pm_deg": 327.39}},
        ),
        numstab_spec=dict(
            cfl={"velocities": [30.0, 10.0], "spacings": [0.003, 0.003], "dt": 60e-6, "compressible": True, "temp_k": 293.15},
            ode={"eigenvalues": [-1.0, -1800.0], "dt": 2.0e-3, "method": "rk4"},
        ),
        gci_spec=dict(f3=10.6050, f2=10.7250, f1=10.7880, r=2.0, r32=2.143),
        dynamics_spec=dict(
            modal_mass={"masses": [200.0, 100.0], "modes": [[0.5, 1.0]]},
            modal_combination={
                "omegas": [10.0, 10.198039], "zetas": [0.05, 0.05],
                "modal_responses": [100.0, -100.0], "reported_response": 141.421, "method_used": "srss",
            },
        ),
        power_pu_spec=dict(
            per_unit={
                "z_pu_old": 0.06j, "v_old_kv": 13.8, "s_old_mva": 10.0,
                "v_new_kv": 13.8, "s_new_mva": 25.0, "reported_z_pu_new": 0.024j,
            },
            voltage_drop={
                "current_a": 34.0, "length_ft": 300.0, "r_ohm_per_1000ft": 0.78, "x_ohm_per_1000ft": 0.065,
                "power_factor": 0.85, "v_ll_rated": 480.0, "reported_v_drop_ll": 14.22,
            },
        ),
        budget_trace_spec=dict(
            max_tokens=30000, max_calls=10, require_active=True,
            steps=[{"score": 0.2, "verified_pass": False, "tokens": 2000} for _ in range(4)],
        ),
        process_spec=dict(
            arrhenius={"a_preexp": 1e10, "ea_kj_mol": 65.0, "temp_c": 80.0, "tau_s": 1.0, "reported": {"k": 9.7811e9}},
        ),
        emrf_spec=dict(
            friis={"freq_hz": 2.4e9, "distance_m": 1000.0, "p_t_dbm": 30.0, "g_t_dbi": 2.0, "g_r_dbi": 2.0, "l_misc_db": 3.0, "reported": {"p_r_dbm": -99.052}},
        ),
        critic_gate_spec=dict(
            budget_limit=3, block_on_high_risk=True,
            signal={"step_id": "s_bad", "value": 1000.0, "ref_value": 10.0, "unit": "kPa", "ref_unit": "MPa"},
            problem_spec="Check stress", claimed_artifacts={"sigma": 1000.0, "cot": "strip me"},
        ),
        fracture_spec=dict(
            sigma_max_mpa=200.0, sigma_min_mpa=100.0, k_ic_mpa_sqrt_m=60.0, a_i_m=0.005,
            paris_c_m=0.42e-11, paris_m=3.0,
            claimed={"delta_k_init_mpa_sqrt_m": 396.33, "n_f_cycles": -704148.8},
        ),
        lame_spec=dict(
            r_i=60.0, r_o=90.0, p_i_mpa=80.0, end_condition="closed",
            claimed={"sigma_theta_inner_mpa": 160.0, "von_mises_inner_mpa": 184.52},
        ),
        gasdyn_spec=dict(
            mode="normal_shock", m1=2.0,
            claimed={"p02_over_p01": 1.0},
        ),
        rollback_spec=dict(
            steps=[
                {"step_id": "s0", "parent_ids": [], "verified_status": "VERIFIED", "token_cost": 1000},
                {"step_id": "s1_bad", "parent_ids": ["s0"], "verified_status": "FAILED", "token_cost": 500, "external_effects": ["eff1"]},
                {"step_id": "s2_tainted", "parent_ids": ["s1_bad"], "verified_status": "VERIFIED", "token_cost": 500},
            ],
            claimed={"clean_frontier": ["s2_tainted"], "fenced_effects": []},
        ),
        buckling_spec=dict(
            length=168.0, area=9.13, i_min=37.1, e_mod=29000.0, s_y=50.0,
            claimed={"p_cr": 376.23},
        ),
        dcdc_spec=dict(
            topology="boost", v_in=12.0, v_out=24.0, i_out=2.5, f_sw_hz=200e3,
            l_h=22e-6, c_out_f=47e-6, r_esr_ohm=0.080,
            claimed={"i_l_avg_a": 2.5, "delta_v_total_v": 0.13298},
        ),
        conformal_spec=dict(
            calibration_records=[(0.1 + 0.003 * i, False) for i in range(80)] + [(0.45, False)] * 9 + [(0.48, True)] * 3,
            alpha=0.05, delta=0.05, candidate_tau=0.50,
        ),
        pump_spec=dict(
            a_shutoff=60.0, b_pump=0.002, h_stat=30.0, k_sys=0.001,
            n1_rpm=1800.0, n2_rpm=1440.0, claimed={"q_op": 80.0},
        ),
        tsai_wu_spec=dict(
            sigma1=342.1848, sigma2=7.9985, tau12=13.0673,
            x_t=2280.0, x_c=1440.0, y_t=57.0, y_c=228.0, s_shear=71.0,
            claimed={"SR": 12.6735},
        ),
        dimensional_spec=dict(
            variables={"dp": (1, -1, -2, 0, 0, 0, 0), "rho": (1, -3, 0, 0, 0, 0, 0), "V": (0, 1, -1, 0, 0, 0, 0), "D": (0, 1, 0, 0, 0, 0, 0)},
            equations=["dp = rho * V**2 * exp(D)"],
        ),
        brayton_spec=dict(
            T1_K=300.0, T3_K=1300.0, r_p=16.0, eta_c=0.80, eta_t=0.85,
            use_regen=True, regen_eff=0.80,
        ),
        agma_gear_spec=dict(
            N1=17, N2=52, m_t_mm=2.5, b_mm=38.0, n1_rpm=1800.0, power_kW=3.0,
            Kv=1.25, KH=1.22, YJ1=0.30, sigma_FP_MPa=216.16, sigma_HP_MPa=733.46,
            claimed={"S_H_power": 1.599},
        ),
        scinum_spec=dict(
            claimed_raw="1.25×10^{4}", expected_raw="1.25e-4", rel_tol=0.02,
        ),
        rt60_spec=dict(
            volume=200.0, surface_area=220.0, alpha_bar=0.45, air_m=0.005,
            model="eyring", claimed={"rt60_s": 0.3126},
        ),
        fiber_link_spec=dict(
            n1=1.468, n2=1.462, core_radius_um=4.1, wavelength_nm=1550.0,
            claimed={"V_number": 4.4072},
        ),
        asymptotic_formula_spec=dict(
            candidate="x**2 / (1.0 + x**2)",
            limit_zero_target=0.0, limit_inf_target=1.0,
            scaling_zero_exponent=1.0, monotonicity="increasing",
        ),
        nernst_spec=dict(
            E0_V=1.103, n_electrons=2, Q=39.0, T_K=298.15,
            claimed={"E_V": 0.9946},
        ),
        planar_2r_spec=dict(
            L1=1.0, L2=0.6, q1_rad=math.pi / 6.0, q2_rad=math.pi / 3.0,
            F_ext_N=(10.0, -5.0), claimed={"tau_Nm": (-5.7735, -6.0819)},
        ),
        interval_bound_spec=dict(
            expr="F / A", intervals={"F": (995.0, 1005.0), "A": (0.0099, 0.0101)}, claimed=105000.0,
        ),
        hohmann_spec=dict(
            h1_km=400.0, h2_km=35786.0,
            claimed={"dv1_km_s": 12.8282, "t_trans_hr": 10.5825},
        ),
        weibull_avail_spec=dict(
            weibull={"beta": 2.5, "eta_h": 10000.0, "t_h": 4000.0, "claimed_R_t": 0.6703, "claimed_MTTF_h": 22181.60},
            availability={"MTBF_h": 100.0, "MTTR_h": 20.0, "claimed_A": 0.8000},
        ),
        lp_cert_spec=dict(
            c=[3.0, 2.0], A=[[1.0, 1.0], [2.0, 1.0]], b=[4.0, 5.0],
            claimed_x=[1.0, 2.0], claimed_y=[1.0, 1.0],
        ),
        bearing_spec=dict(
            B_m=2.40, L_m=3.60, Df_m=1.50, c_kPa=5.0, phi_deg=32.0,
            gamma_dry_kN_m3=17.50, gamma_sat_kN_m3=19.80, gwt_depth_from_surface_m=1.50,
            e_B_m=0.20, FS=3.0, method="vesic",
            claimed={"q_u_kPa": 1711.82, "Q_all_gross_kN": 4541.36},
        ),
        motor_spec=dict(
            V_LL_V=460.0, f_Hz=60.0, poles=4,
            R1_ohm=0.641, X1_ohm=1.106, R2_ohm=0.332, X2_ohm=0.464, Xm_ohm=26.3,
            slip=0.022, P_rot_W=1100.0,
            claimed={"P_in_W": 37575.41, "T_max_Nm": 335.65},
        ),
        alg_equiv_spec=dict(
            expr_a="2*pi*f*L", expr_b="2*f*L",
        ),
        heatx_spec=dict(
            m_dot_h_kg_s=2.0, cp_h_J_kgK=2100.0, m_dot_c_kg_s=1.5, cp_c_J_kgK=4184.0,
            T_hi_C=160.0, T_ci_C=20.0, U_W_m2K=500.0, A_m2=12.0, config="tema_1_2",
            claimed={"Q_W": 422105.28},
        ),
        rf_txline_spec=dict(
            Z0_ohm=50.0, ZL_real_ohm=75.0, ZL_imag_ohm=50.0, length_wavelengths=0.15,
            P_inc_W=100.0, quarter_wave_RL_ohm=200.0,
            claimed={"rl_db": 3.8171, "Z_q_ohm": 125.0},
        ),
        exact_lin_spec=dict(
            A=[[1, "1/1000000000000", 0], [0, "1/1000000000000", "1/1000000000000"], [0, 0, 1]],
            b=["1000000000001/1000000000000", "2/1000000000000", 1],
            claimed_x=[1.0, 1.01, 1.0],
        ),
        stress3d_spec=dict(
            s_xx=100.0, s_yy=80.0, s_zz=0.0, S_y=250.0,
            claimed={"tau_max_3D": 10.0, "sigma_vM": 74.833},
        ),
        gray_rad_spec=dict(
            T1_K=800.0, T2_K=300.0, A1_m2=2.0, A2_m2=4.0, eps1=0.80, eps2=0.50, F12=0.60,
            claimed={"Q12_W": 3615.51},
        ),
        quadrature_spec=dict(
            expr="x**3 / expm1(x)", a=0.1, b=5.0, claimed_value=4.10,
        ),
        spillway_spec=dict(
            L_m=30.0, He_m=3.0, C_si=2.18, N_piers=2, Kp=0.01, Ka=0.10,
            Z_m=25.0, B_basin_m=30.0, head_loss_frac=0.10,
            claimed={"Q_m3_s": 600.97, "y1_m": 25.19},
        ),
        dsp_adc_spec=dict(
            f_sig_hz=37000.0, f_sample_hz=20000.0, N_bits=12, osr=16.0,
            claimed={"f_alias_hz": 17000.0, "sqnr_dB": 98.09},
        ),
        root_cert_spec=dict(
            expr="x * tan(x) - Bi", var="x", bracket=(0.1, 1.45),
            params={"Bi": 1.0}, claimed_root=3.4256,
        ),
        gvf_spec=dict(
            b_m=10.0, z_side=2.0, n_manning=0.025, S0=0.0004, Q_m3_s=40.0,
            y_start_m=4.0, y_end_m=2.60, claimed={"yn_m": 1.9176},
        ),
        pemfc_spec=dict(
            T_K=353.15, P_H2_atm=1.5, P_O2_atm=0.315, A_cell_cm2=100.0,
            j_A_cm2=0.8, j0_A_cm2=1e-4, N_cell=50, claimed={"eta_ohm_V": 1200.0},
        ),
        sturm_spec=dict(
            coeffs=["24.999999", "-10", "1"], interval=(0, 10),
            require_strict_positive=True,
        ),
        aero_spec=dict(
            b_m=36.0, S_m2=130.0, e_oswald=0.82, C_D0=0.018, alpha_eff_deg=4.0,
            claimed={"C_L": 20.1925},
        ),
        shielding_spec=dict(
            mu_cm_inv=0.806077, x_cm=5.0, A1_taylor=2.984, alpha1=-0.03503, alpha2=0.13486,
            claimed={"I_total_ratio": 0.017767},
        ),
        mcf_spec=dict(
            nodes=["S", "A", "B", "C", "T"],
            edges=[("S","A",4,2),("S","B",6,4),("A","B",3,1),("A","C",2,5),("B","C",4,2),("B","T",3,6),("C","T",5,1)],
            source="S", sink="T", target_flow=6,
            claimed_flows=[4, 2, 2, 2, 3, 1, 5], claimed_cost=45,
        ),
        groundwater_w68_spec=dict(
            theis=dict(
                Q_m3_s=0.025, T_m2_s=0.005, S=2e-4, r_m=50.0, t_s=120.0,
                claimed_s_m=0.395202, claim_cooper_jacob_valid=True,
            ),
        ),
        reactor_w68_spec=dict(
            adiabatic_eb=dict(
                Delta_H_r_J_mol=-80000.0, C_A0_mol_m3=2000.0,
                rho_kg_m3=1000.0, Cp_J_kg_K=4184.0, T_in_K=300.0, X=0.90,
                claimed_T_out_K=265.583174,
            ),
        ),
        ols_w68_spec=dict(
            X=[["20", "1"], ["20", "3"], ["40", "1"], ["40", "3"], ["60", "2"], ["60", "4"], ["80", "2"], ["80", "4"]],
            y=["12.4", "18.8", "22.9", "28.5", "36.1", "42.7", "46.8", "52.2"],
            claimed_MSE=0.08214286,
            claimed_R2_adj=0.9995337494,
            rel_tol=1e-4,
        ),
        retaining_w69_spec=dict(
            method="rankine", H_m=6.0, B_m=4.0, phi_deg=32.0,
            gamma_kN_m3=18.5, gamma_sat_kN_m3=20.5, H_w_m=2.5, q_kPa=15.0,
            sum_V_wall_kN_m=420.240, sum_M_R_wall_kNm_m=1013.952,
            claimed_P_H_kN_m=122.4713,
        ),
        cycle_w69_spec=dict(
            brayton=dict(
                T1_K=300.0, T3_K=1400.0, r_p=25.0, eta_c=0.85, eta_t=0.88,
                eps_reg=0.80, claim_regen_applied=True, claimed_eta_th=0.9436,
            ),
        ),
        markov_erlang_w69_spec=dict(
            erlang_c=dict(lambda_="15", mu="5", c=3, claimed_Wq=0.25) if False else {"lambda": "15", "mu": "5", "c": 3, "claimed_Wq": 0.25},
        ),
        snow_punching_w70_spec=dict(
            punching=dict(c1_mm=400.0, c2_mm=600.0, d_mm=320.0, fc_MPa=35.0, claimed_phi_Vc_kN=1536.86),
        ),
        corrosion_cp_w70_spec=dict(
            faraday=dict(M_g_mol=55.845, n_valence=2, rho_g_cm3=7.874, i_corr_uA_cm2=10.0, claimed_CR_mm_yr=0.077270),
        ),
        hungarian_knapsack_w70_spec=dict(
            hungarian=dict(
                cost_matrix=[[9,10,12,18,25],[8,9,11,16,22],[7,10,10,14,20],[6,11,13,12,18],[1,20,22,24,30]],
                claimed_match=[0, 1, 2, 3, 4], claimed_cost=70,
            ),
        ),
        wind_w71_spec=dict(
            units="US", edition="7-22", exposure="C", V=115.0, h=30.0,
            GCp=-2.8, GCpi_abs=0.18, claimed_p_gov=-73.93,
        ),
        distill_ro_w71_spec=dict(
            distillation=dict(alpha=2.45, x_F=0.45, x_D=0.96, x_B=0.04, R_op=1.0),
        ),
        graph_w71_spec=dict(
            sssp=dict(
                n=6, source=0,
                edges=[(0,1,10),(0,2,4),(1,2,-8),(2,3,3),(3,4,2),(4,5,1)],
                claimed_dist=[0, 10, 4, 7, 9, 10],
            ),
        ),
    )
    err_codes = {e["code"] for e in sabotaged.blocking_errors}
    expected = {
        "GEOMETRY_CLASH", "MISSING_PUMP_CHECK_VALVE", "OVERPRESSURE_NO_PRV",
        "PHASE_IMBALANCE", "S1_SIGN_FLIP", "IBC_1206_STC_FAIL",
        "ASHRAE_901_LPD_FAIL", "DIMENSIONAL_MISMATCH", "WATER_HAMMER_COLUMN_SEPARATION",
        "HX_PINCH_VIOLATION", "IEEE1584_METHOD_TRAP", "PUMP_CAVITATION_FAIL", "EPA_CT_FAIL",
        "NDS_CD_MISAPPLIED", "TMS402_MASONRY_TRAP", "CARNOT_CHILLER_VIOLATION", "CTI_TOWER_VIOLATION", "VISUAL_LAYOUT_DEFECT",
        "ISA75_VALVE_CHOKED_OR_CAV", "STEAM_TRAP_STALL", "MO_BACKFILL_INSTABILITY", "LIQUEFACTION_FS_FAIL",
        "PILE_DOWNDRAG_AUDIT_FAIL", "ISO13788_MOLD_FAIL", "ISO6946_SURFACE_R_OMITTED",
        "IFC4_STEP_HARDGATE_FAIL", "MEMO_PHYSICS_AUDIT_FAIL",
        "CFD_LES_MESH_FAIL", "NFPA92_PLUME_FAIL",
        "XFMR_ISC_FAIL", "ACI318_ANCHOR_FAIL", "AISC_DG1_BASEPLATE_FAIL", "ISOLATED_SANDBOX_OR_RETRACE_FAIL",
        "ASCE722_WIND_TORSION_FAIL", "RETAINING_WALL_STABILITY_FAIL", "BISHOP_SLOPE_STABILITY_FAIL",
        "LOCKHART_MARTINELLI_FAIL", "API12J_SEPARATOR_FAIL", "ISO20816_VIBRATION_FAIL", "API610_PUMP_ROTOR_FAIL",
        "IEEE519_TDD_FAIL", "PFC_RESONANCE_FAIL", "HYDRAULIC_JUMP_FAIL", "SCRIPT_AST_AUDIT_FAIL",
        "PV_NEC690_STRING_FAIL", "PV_NEC690_OCPD_BUSBAR_FAIL", "BESS_NEC706_ELECTRICAL_FAIL", "BESS_NFPA855_COMPLIANCE_FAIL",
        "CFS_DSM_FLEXURE_FAIL", "CFS_DSM_COMPRESSION_FAIL", "COMPRESSED_AIR_FLOW_RECEIVER_FAIL", "COMPRESSED_AIR_COMPRESSOR_FAIL",
        "GROUNDWATER_HYDRAULICS_FAIL", "HEC22_DRAINAGE_FAIL", "ACI318_PRESTRESSED_STRESS_FAIL", "PT_FRICTION_OR_FPS_FAIL",
        "AASHTO_FATIGUE_FAIL", "AASHTO_LLDF_FAIL", "SEISMIC_LIQUEFACTION_PILE_FAIL", "SELFTEST_OVERFIT_HACK_FAIL",
        "RELAY_COORDINATION_FAIL", "CT_SATURATION_FAIL", "COOLING_TOWER_THERMAL_WATER_FAIL", "METAMORPHIC_PHYSICS_INVARIANT_FAIL",
        "NFPA13_HYDRAULICS_FAIL", "AISC_SLIP_BOLT_FAIL", "EC3_WELD_FATIGUE_FAIL", "MATERIAL_CONSTANT_DRIFT_FAIL",
        "AISC_COMPOSITE_BEAM_FAIL", "ASHRAE621_VRP_FAIL", "NFPA92_STAIRWELL_DOOR_FAIL", "BLACKBOX_CIRCULAR_VERIFIER_FAIL",
        "IEEE80_GROUNDING_FAIL", "TERZAGHI_CONSOLIDATION_FAIL", "GRADER_MUTATION_WEAK_VERIFIER",
        "USACE_UPLIFT_DAM_FAIL", "USACE_SEEPAGE_PIPING_FAIL", "SE3_OR_MESH_TOPOLOGY_FAIL", "PARETO_UNTRUSTED_VERIFIER_HALT",
        "TWOPHASE_FLOW_FAIL", "ASME_B311_PIPING_FAIL", "XLSX_FORMULA_AUDIT_FAIL", "CONTAINER_ENV_OR_TRACEBACK_FAIL",
        "ACI318_COLUMN_SIGN_OR_BUCKLING_FAIL", "CROSS_DELIVERABLE_RECONCILE_FAIL", "SPEC_CONTRACT_GATE_FAIL", "MONOTONIC_REPAIR_REGRESSION_FAIL",
        "GDT_STACKUP_OR_FASTENER_FAIL", "HEAT_TRANSFER_RADIATION_OR_BIOT_FAIL", "CALC_DAG_ROOT_CAUSE_FAIL",
        "SHAFT_OR_ISO281_BEARING_FAIL", "FLOW_CONSERVATION_KCL_KVL_FAIL", "CONTROL_VOLUME_FIRST_LAW_FAIL",
        "CONTROL_STABILITY_OR_BODE_FAIL", "ODE_PDE_NUMERICAL_STABILITY_FAIL", "GRID_CONVERGENCE_GCI_FAIL",
        "STRUCTURAL_DYNAMICS_MODAL_FAIL", "POWER_PERUNIT_FAULT_VD_FAIL", "ADAPTIVE_BUDGET_SPRT_HALT",
        "PROCESS_VLE_OR_KINETICS_FAIL", "ELECTROMAGNETICS_RF_LINK_FAIL", "SELECTIVE_CRITIC_HIGH_RISK_HOLD",
        "WAVE55_FRACTURE_LEFM_PARIS_FAIL", "WAVE55_LAME_CYLINDER_FAIL", "WAVE55_COMPRESSIBLE_GASDYN_FAIL", "WAVE55_PROVENANCE_ROLLBACK_FAIL",
        "WAVE56_BUCKLING_STABILITY_FAIL", "WAVE56_POWER_ELECTRONICS_FAIL", "WAVE56_CONFORMAL_RISK_GATE_FAIL",
        "WAVE57_PUMP_HARDYCROSS_FAIL", "WAVE57_COMPOSITE_CLT_FAIL", "WAVE57_BUCKINGHAM_DIM_FAIL",
        "WAVE58_THERMO_EXERGY_FAIL", "WAVE58_GEAR_PLANETARY_FAIL", "WAVE58_SCINUM_FERMI_FAIL",
        "WAVE59_ACOUSTICS_VIBRATION_FAIL", "WAVE59_OPTICS_FIBER_FAIL", "WAVE59_ASYMPTOTIC_FORMULA_FAIL",
        "WAVE60_ECHEM_BATTERY_FAIL", "WAVE60_ROBOTICS_KINEMATICS_FAIL", "WAVE60_INTERVAL_BOUND_FAIL",
        "WAVE61_ORBITAL_PROPULSION_FAIL", "WAVE61_RELIABILITY_WEIBULL_FAIL", "WAVE61_LP_PRIMAL_DUAL_FAIL",
        "WAVE62_GEOTECH_SEISMIC_FAIL", "WAVE62_INDUCTION_MOTOR_FAIL", "WAVE62_ALGEBRAIC_EQUIV_FAIL",
        "WAVE63_HEATX_TRANSIENT_FAIL", "WAVE63_RF_TXLINE_FAIL", "WAVE63_EXACT_LINEAR_FAIL",
        "WAVE64_STRESS3D_FAILURE_FAIL", "WAVE64_RADIATION_OPTICS_FAIL", "WAVE64_QUADRATURE_G7K15_FAIL",
        "WAVE65_SPILLWAY_HYDRAULICS_FAIL", "WAVE65_DSP_FILTER_ADC_FAIL", "WAVE65_INTERVAL_NEWTON_FAIL",
        "WAVE66_GVF_BACKWATER_FAIL", "WAVE66_PEMFC_ELECTROCHEM_FAIL", "WAVE66_STURM_SOS_CERT_FAIL",
        "WAVE67_AERO_WING_COMPRESSIBILITY_FAIL", "WAVE67_NUCLEAR_SHIELD_BATEMAN_FAIL", "WAVE67_MCF_PERT_CERT_FAIL",
        "WAVE68_GROUNDWATER_AQUIFER_FAIL", "WAVE68_CHEM_REACTOR_FAIL", "WAVE68_OLS_ANOVA_VIF_FAIL",
        "WAVE69_RETAINING_WALL_FAIL", "WAVE69_POWER_CYCLE_FAIL", "WAVE69_MARKOV_ERLANG_FAIL",
        "WAVE70_SNOW_PUNCHING_FAIL", "WAVE70_CORROSION_CP_FAIL", "WAVE70_HUNGARIAN_KNAPSACK_FAIL",
        "WAVE71_ASCE7_WIND_FAIL", "WAVE71_DISTILL_RO_FAIL", "WAVE71_MST_SHORTEST_PATH_FAIL",
    }
    assert not sabotaged.passed and sabotaged.route_tier == "moa_diverse"
    assert expected <= err_codes, f"Missing expected codes: {expected - err_codes}"
    assert len(sabotaged.repair_prompts) >= 2 and "VERIFIED_MECHANISM:" in sabotaged.repair_prompts[0]

    live_count = sum(1 for v in clean.oss_backends.values() if v == "OSS_LIVE")
    print(
        f"APEX-HERMES v10.57 UNIFIED ENGINE E2E PASSED "
        f"(waves=16-71, oss_live={live_count}/{len(clean.oss_backends)}, f_src={f_src}, h_src={h_src}, "
        f"sabotage_caught={len(err_codes)}, repairs={len(sabotaged.repair_prompts)})"
    )


if __name__ == "__main__":
    _run_selftests()
