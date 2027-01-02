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
w72 = _import_wave("wave72_psychro_aashto_spline_rite_v10_58", "psychro_aashto_spline_rite_v10_58")
w73 = _import_wave("wave73_mep_les_lvcable_governor_v10_60", "mep_les_lvcable_governor_v10_60")
w74 = _import_wave("wave74_shoring_roofdeck_mv_aace_abort_v10_61", "shoring_roofdeck_mv_aace_abort_v10_61")
w75 = _import_wave("wave75_liveness_ifc4_div26_v10_62", "liveness_ifc4_div26_v10_62")
w76 = _import_wave("wave76_overlay_dxf_ooxml_v10_63", "overlay_dxf_ooxml_v10_63")
w77 = _import_wave("wave77_repair_dcmlc_hydraulics_v10_64", "repair_dcmlc_hydraulics_v10_64")
w78 = _import_wave("wave78_loopstop_struct_nec_nfpa_v10_65", "loopstop_struct_nec_nfpa_v10_65")
w79 = _import_wave("wave79_ppt_seismic_asme_hvac_v10_66", "ppt_seismic_asme_hvac_v10_66")
w80 = _import_wave("wave80_context_hydro_pile_ieee80_v10_67", "context_hydro_pile_ieee80_v10_67")
w81 = _import_wave("wave81_stopping_bim_welds_hyd_nec_v10_68", "stopping_bim_welds_hyd_nec_v10_68")
w82 = _import_wave("wave82_mus_datacenter_aci_hvac_v10_69", "mus_datacenter_aci_hvac_v10_69")
w83 = _import_wave("wave83_interval_nfpa_asme_asce_v10_70", "interval_nfpa_asme_asce_v10_70")
w84 = _import_wave("wave84_buckingham_ieee1584_ug37_v10_71", "buckingham_ieee1584_ug37_v10_71")
w85 = _import_wave("wave85_xlsx_nfpa20_ashrae621_v10_72", "xlsx_nfpa20_ashrae621_v10_72")
w86 = _import_wave("wave86_receipts_nec430_ieee519_aci17_v10_73", "receipts_nec430_ieee519_aci17_v10_73")
w87 = _import_wave("wave87_bim_asce7ch13_api650_v10_74", "bim_asce7ch13_api650_v10_74")
w88 = _import_wave("wave88_hardycross_b318_iec60909_v10_75", "hardycross_b318_iec60909_v10_75")
w89 = _import_wave("wave89_dam_b313_cooling_pareto_v10_76", "dam_b313_cooling_pareto_v10_76")
w90 = _import_wave("wave90_liq_ieee141_boq_sevra_v10_77", "liq_ieee141_boq_sevra_v10_77")
w91 = _import_wave("wave91_aisc_comp_api520_uaa_scale_v10_78", "aisc_comp_api520_uaa_scale_v10_78")
w92 = _import_wave("wave92_biot_aiscf2_ces_v10_79", "biot_aiscf2_ces_v10_79")
w93 = _import_wave("wave93_aci318_ieee485_codestop_v10_80", "aci318_ieee485_codestop_v10_80")
w94 = _import_wave("wave94_diaphragm_psychro_mgb_ids_v10_81", "diaphragm_psychro_mgb_ids_v10_81")
w95 = _import_wave("wave95_hec22_c37112_adacompute_v10_82", "hec22_c37112_adacompute_v10_82")
w96 = _import_wave("wave96_geotech_b313_compcrc_v10_83", "geotech_b313_compcrc_v10_83")
w97 = _import_wave("wave97_aisch1_steam_cegis_v10_84", "aisch1_steam_cegis_v10_84")
w98 = _import_wave("wave98_aci318_c5791_tooltree_v10_85", "aci318_c5791_tooltree_v10_85")
w99 = _import_wave("wave99_aci242_ieee30027_cges_v10_86", "aci242_ieee30027_cges_v10_86")
w100 = _import_wave("wave100_uplift_spd_prmopt_v10_87", "uplift_spd_prmopt_v10_87")
w101 = _import_wave("wave101_aiscj38_ashrae49_robon_v10_88", "aiscj38_ashrae49_robon_v10_88")
w102 = _import_wave("wave102_aiscf2_b313_betastop_v10_89", "aiscj38_ashrae49_robon_v10_88")
w103 = _import_wave("wave103_aci18_ashrae170_split_v10_90", "aci18_ashrae170_split_v10_90")
w104 = _import_wave("wave104_mo_nfpa14_circuit_v10_91", "mo_nfpa14_circuit_v10_91")
w105 = _import_wave("wave105_aci226_ashrae_vib_dora_v10_92", "aci226_ashrae_vib_dora_v10_92")
w106 = _import_wave("wave106_aiscg2_nfpa92_mars_v10_93", "aiscg2_nfpa92_mars_v10_93")
w107 = _import_wave("wave107_asce722_c57110_conformal_v10_94", "asce722_c57110_conformal_v10_94")
w108 = _import_wave("wave108_asme8_hvac_sfp_paccf_v10_95", "asme8_hvac_sfp_paccf_v10_95")
w109 = _import_wave("wave109_aci25_nec250_agrapa_v10_96", "aci25_nec250_agrapa_v10_96")
w110 = _import_wave("wave110_aci24_ipc11_vrrstop_v10_97", "aci24_ipc11_vrrstop_v10_97")
w111 = _import_wave("wave111_ec3fire_nfpa72_bptd_v10_98", "ec3fire_nfpa72_bptd_v10_98")
w112 = _import_wave("wave112_nds_acoustics_4delta_v10_99", "nds_acoustics_4delta_v10_99")
w113 = _import_wave("wave113_aci17_ashrae21_csc_v10_100", "aci17_ashrae21_csc_v10_100")
w114 = _import_wave("wave114_aiscJ_iec60909_toolchaincrc_v10_101", "aiscJ_iec60909_toolchaincrc_v10_101")
w115 = _import_wave("wave115_asce7_nfpa13_evidencetree_v10_102", "asce7_nfpa13_evidencetree_v10_102")
w116 = _import_wave("wave116_geotech_iso6946_caps_v10_103", "geotech_iso6946_caps_v10_103")
w117 = _import_wave("wave117_hydraulics_lighting_pets_v10_104", "hydraulics_lighting_pets_v10_104")
w118 = _import_wave("wave118_highway_water_csc_v10_105", "highway_water_csc_v10_105")
w119 = _import_wave("wave119_elevator_nfpa54_rcpac_v10_106", "elevator_nfpa54_rcpac_v10_106")
w120 = _import_wave("wave120_glaser_villemonte_rltt_v10_107", "glaser_villemonte_rltt_v10_107")
w121 = _import_wave("wave121_solarpv_ergun_2llm_v10_108", "solarpv_ergun_2llm_v10_108")
w122 = _import_wave("wave122_prestress_gas_gcarb_v10_109", "prestress_gas_gcarb_v10_109")
w123 = _import_wave("wave123_slope_iec60949_bbedge_v10_110", "slope_iec60949_bbedge_v10_110")
w124 = _import_wave("wave124_hx_fatigue_bmagai_v10_111", "hx_fatigue_bmagai_v10_111")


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
        psychro_w72_spec: Optional[Dict[str, Any]] = None,
        aashto_w72_spec: Optional[Dict[str, Any]] = None,
        spline_w72_spec: Optional[Dict[str, Any]] = None,
        rite_w72_spec: Optional[Dict[str, Any]] = None,
        mep_w73_spec: Optional[Dict[str, Any]] = None,
        les_w73_spec: Optional[Dict[str, Any]] = None,
        lvcable_w73_spec: Optional[Dict[str, Any]] = None,
        governor_w73_spec: Optional[Dict[str, Any]] = None,
        shoring_roof_w74_spec: Optional[Dict[str, Any]] = None,
        mv_cable_w74_spec: Optional[Dict[str, Any]] = None,
        aace_w74_spec: Optional[Dict[str, Any]] = None,
        abort_w74_spec: Optional[Dict[str, Any]] = None,
        liveness_w75_spec: Optional[Dict[str, Any]] = None,
        ifc4_w75_spec: Optional[Dict[str, Any]] = None,
        div26_w75_spec: Optional[Dict[str, Any]] = None,
        elc_w75_spec: Optional[Dict[str, Any]] = None,
        restart_w76_spec: Optional[Dict[str, Any]] = None,
        dxf_w76_spec: Optional[Dict[str, Any]] = None,
        scale_w76_spec: Optional[Dict[str, Any]] = None,
        xlsx_w76_spec: Optional[Dict[str, Any]] = None,
        oscillation_w77_spec: Optional[Dict[str, Any]] = None,
        tc99_vfd_w77_spec: Optional[Dict[str, Any]] = None,
        mlc_w77_spec: Optional[Dict[str, Any]] = None,
        hydraulics_w77_spec: Optional[Dict[str, Any]] = None,
        aisc_w78_spec: Optional[Dict[str, Any]] = None,
        aci_w78_spec: Optional[Dict[str, Any]] = None,
        geotech_w78_spec: Optional[Dict[str, Any]] = None,
        nec_w78_spec: Optional[Dict[str, Any]] = None,
        nfpa13_w78_spec: Optional[Dict[str, Any]] = None,
        seismic_w79_spec: Optional[Dict[str, Any]] = None,
        timber_w79_spec: Optional[Dict[str, Any]] = None,
        vessel_w79_spec: Optional[Dict[str, Any]] = None,
        piping_w79_spec: Optional[Dict[str, Any]] = None,
        duct_w79_spec: Optional[Dict[str, Any]] = None,
        nrcs_w80_spec: Optional[Dict[str, Any]] = None,
        rational_w80_spec: Optional[Dict[str, Any]] = None,
        slope_w80_spec: Optional[Dict[str, Any]] = None,
        pile_w80_spec: Optional[Dict[str, Any]] = None,
        ieee80_w80_spec: Optional[Dict[str, Any]] = None,
        acoustics_w80_spec: Optional[Dict[str, Any]] = None,
        ifc_w81_spec: Optional[Dict[str, Any]] = None,
        dxf_w81_spec: Optional[Dict[str, Any]] = None,
        weld_w81_spec: Optional[Dict[str, Any]] = None,
        surge_w81_spec: Optional[Dict[str, Any]] = None,
        npsha_w81_spec: Optional[Dict[str, Any]] = None,
        nec_w81_spec: Optional[Dict[str, Any]] = None,
        nec110_w82_spec: Optional[Dict[str, Any]] = None,
        dc_alt_w82_spec: Optional[Dict[str, Any]] = None,
        floor_w82_spec: Optional[Dict[str, Any]] = None,
        ld_w82_spec: Optional[Dict[str, Any]] = None,
        punch_w82_spec: Optional[Dict[str, Any]] = None,
        coil_w82_spec: Optional[Dict[str, Any]] = None,
        fitting_w83_spec: Optional[Dict[str, Any]] = None,
        kfactor_w83_spec: Optional[Dict[str, Any]] = None,
        loop_w83_spec: Optional[Dict[str, Any]] = None,
        wind_w83_spec: Optional[Dict[str, Any]] = None,
        drift_w83_spec: Optional[Dict[str, Any]] = None,
        block_shear_w83_spec: Optional[Dict[str, Any]] = None,
        pi_w84_spec: Optional[Dict[str, Any]] = None,
        iarc_w84_spec: Optional[Dict[str, Any]] = None,
        cf_w84_spec: Optional[Dict[str, Any]] = None,
        ppe_w84_spec: Optional[Dict[str, Any]] = None,
        ug37_w84_spec: Optional[Dict[str, Any]] = None,
        flange_w84_spec: Optional[Dict[str, Any]] = None,
        xlsx_w85_spec: Optional[Any] = None,
        nfpa20_curve_w85_spec: Optional[Dict[str, Any]] = None,
        nfpa20_diesel_w85_spec: Optional[Dict[str, Any]] = None,
        nfpa20_jockey_w85_spec: Optional[Dict[str, Any]] = None,
        ashrae621_w85_spec: Optional[Dict[str, Any]] = None,
        ashrae901_erv_w85_spec: Optional[Dict[str, Any]] = None,
        receipt_w86_spec: Optional[Dict[str, Any]] = None,
        nec430_w86_spec: Optional[Dict[str, Any]] = None,
        nec450_w86_spec: Optional[Dict[str, Any]] = None,
        ieee519_w86_spec: Optional[Dict[str, Any]] = None,
        aisc_j8_w86_spec: Optional[Dict[str, Any]] = None,
        aci17_w86_spec: Optional[Dict[str, Any]] = None,
        bim_units_w87_spec: Optional[Dict[str, Any]] = None,
        bim_topo_w87_spec: Optional[Dict[str, Any]] = None,
        asce7_fp_w87_spec: Optional[Dict[str, Any]] = None,
        asce7_omega_w87_spec: Optional[Dict[str, Any]] = None,
        api650_shell_w87_spec: Optional[Dict[str, Any]] = None,
        api650_j_w87_spec: Optional[Dict[str, Any]] = None,
        hydraulic_w88_spec: Optional[Dict[str, Any]] = None,
        b318_w88_spec: Optional[Dict[str, Any]] = None,
        b311_w88_spec: Optional[Dict[str, Any]] = None,
        iec_ik_w88_spec: Optional[Dict[str, Any]] = None,
        iec_kt_w88_spec: Optional[Dict[str, Any]] = None,
        iec_ip_w88_spec: Optional[Dict[str, Any]] = None,
        dam_sliding_w89_spec: Optional[Dict[str, Any]] = None,
        dam_crack_w89_spec: Optional[Dict[str, Any]] = None,
        b313_sa_w89_spec: Optional[Dict[str, Any]] = None,
        b313_loop_w89_spec: Optional[Dict[str, Any]] = None,
        cooling_w89_spec: Optional[Dict[str, Any]] = None,
        pareto_w89_spec: Optional[Dict[str, Any]] = None,
        liq_csr_w90_spec: Optional[Dict[str, Any]] = None,
        liq_crr_w90_spec: Optional[Dict[str, Any]] = None,
        ieee141_w90_spec: Optional[Dict[str, Any]] = None,
        nema_w90_spec: Optional[Dict[str, Any]] = None,
        boq_w90_spec: Optional[Dict[str, Any]] = None,
        sevra_w90_spec: Optional[Dict[str, Any]] = None,
        aisc_stud_w91_spec: Optional[Dict[str, Any]] = None,
        aisc_beff_w91_spec: Optional[Dict[str, Any]] = None,
        api520_sizing_w91_spec: Optional[Dict[str, Any]] = None,
        scale_gc_w91_spec: Optional[Dict[str, Any]] = None,
        uaa_w91_spec: Optional[Dict[str, Any]] = None,
        api520_chatter_w91_spec: Optional[Dict[str, Any]] = None,
        biot_w92_spec: Optional[Dict[str, Any]] = None,
        r_cr_w92_spec: Optional[Dict[str, Any]] = None,
        dewpoint_w92_spec: Optional[Dict[str, Any]] = None,
        aisc_f2_zone2_w92_spec: Optional[Dict[str, Any]] = None,
        aisc_f2_zone3_w92_spec: Optional[Dict[str, Any]] = None,
        ces_w92_spec: Optional[Dict[str, Any]] = None,
        aci_ld_w93_spec: Optional[Dict[str, Any]] = None,
        aci_splice_hook_w93_spec: Optional[Dict[str, Any]] = None,
        ieee485_duty_w93_spec: Optional[Dict[str, Any]] = None,
        ieee485_factors_w93_spec: Optional[Dict[str, Any]] = None,
        codestop_loop_w93_spec: Optional[Dict[str, Any]] = None,
        codestop_commit_w93_spec: Optional[Dict[str, Any]] = None,
        diaphragm_fpx_w94_spec: Optional[Dict[str, Any]] = None,
        collector_chord_w94_spec: Optional[Dict[str, Any]] = None,
        altitude_psychro_w94_spec: Optional[Dict[str, Any]] = None,
        coil_bf_shr_w94_spec: Optional[Dict[str, Any]] = None,
        mgb_scheduler_w94_spec: Optional[Dict[str, Any]] = None,
        ids_disposition_w94_spec: Optional[Dict[str, Any]] = None,
        hec22_manning_w95_spec: Optional[Dict[str, Any]] = None,
        hds5_culvert_w95_spec: Optional[Dict[str, Any]] = None,
        c37112_relay_w95_spec: Optional[Dict[str, Any]] = None,
        relay_cti_w95_spec: Optional[Dict[str, Any]] = None,
        adacompute_dual_w95_spec: Optional[Dict[str, Any]] = None,
        adacompute_budget_w95_spec: Optional[Dict[str, Any]] = None,
        geotech_wt_w96_spec: Optional[Dict[str, Any]] = None,
        geotech_ecc_w96_spec: Optional[Dict[str, Any]] = None,
        b313_sa_w96_spec: Optional[Dict[str, Any]] = None,
        b313_se_w96_spec: Optional[Dict[str, Any]] = None,
        compcrc_cert_w96_spec: Optional[Dict[str, Any]] = None,
        compcrc_alloc_w96_spec: Optional[Dict[str, Any]] = None,
        aisc_h1_w97_spec: Optional[Dict[str, Any]] = None,
        aisc_b1_w97_spec: Optional[Dict[str, Any]] = None,
        steam_desup_w97_spec: Optional[Dict[str, Any]] = None,
        steam_flash_w97_spec: Optional[Dict[str, Any]] = None,
        cegis_mono_w97_spec: Optional[Dict[str, Any]] = None,
        cegis_score_w97_spec: Optional[Dict[str, Any]] = None,
        aci318_shear_w98_spec: Optional[Dict[str, Any]] = None,
        aci318_vscap_w98_spec: Optional[Dict[str, Any]] = None,
        c5791_hotspot_w98_spec: Optional[Dict[str, Any]] = None,
        c5791_aging_w98_spec: Optional[Dict[str, Any]] = None,
        tooltree_uct_w98_spec: Optional[Dict[str, Any]] = None,
        tooltree_prune_w98_spec: Optional[Dict[str, Any]] = None,
        aci_bischoff_w99_spec: Optional[Dict[str, Any]] = None,
        aci_creep_w99_spec: Optional[Dict[str, Any]] = None,
        motor_dip_w99_spec: Optional[Dict[str, Any]] = None,
        motor_torque_w99_spec: Optional[Dict[str, Any]] = None,
        cges_calib_w99_spec: Optional[Dict[str, Any]] = None,
        cges_stop_w99_spec: Optional[Dict[str, Any]] = None,
        uplift_buoyancy_w100_spec: Optional[Dict[str, Any]] = None,
        uplift_fs_w100_spec: Optional[Dict[str, Any]] = None,
        spd_lead_w100_spec: Optional[Dict[str, Any]] = None,
        spd_ref_mcov_w100_spec: Optional[Dict[str, Any]] = None,
        prm_llr_w100_spec: Optional[Dict[str, Any]] = None,
        prm_vote_w100_spec: Optional[Dict[str, Any]] = None,
        aisc_j38_w101_spec: Optional[Dict[str, Any]] = None,
        aisc_ic_w101_spec: Optional[Dict[str, Any]] = None,
        ashrae_lp_w101_spec: Optional[Dict[str, Any]] = None,
        ashrae_nc_w101_spec: Optional[Dict[str, Any]] = None,
        robon_score_w101_spec: Optional[Dict[str, Any]] = None,
        robon_route_w101_spec: Optional[Dict[str, Any]] = None,
        aisc_f2_w102_spec: Optional[Dict[str, Any]] = None,
        aisc_f3_w102_spec: Optional[Dict[str, Any]] = None,
        b313_wall_w102_spec: Optional[Dict[str, Any]] = None,
        b313_sif_w102_spec: Optional[Dict[str, Any]] = None,
        betastop_e_w102_spec: Optional[Dict[str, Any]] = None,
        betastop_budget_w102_spec: Optional[Dict[str, Any]] = None,
        aci318_scwb_w103_spec: Optional[Dict[str, Any]] = None,
        aci318_joint_w103_spec: Optional[Dict[str, Any]] = None,
        ashrae170_vent_w103_spec: Optional[Dict[str, Any]] = None,
        ashrae170_orifice_w103_spec: Optional[Dict[str, Any]] = None,
        split_alloc_w103_spec: Optional[Dict[str, Any]] = None,
        split_reverify_w103_spec: Optional[Dict[str, Any]] = None,
        mo_kae_w104_spec: Optional[Dict[str, Any]] = None,
        mo_stability_w104_spec: Optional[Dict[str, Any]] = None,
        nfpa14_hw_w104_spec: Optional[Dict[str, Any]] = None,
        nfpa14_prv_w104_spec: Optional[Dict[str, Any]] = None,
        circuit_routing_w104_spec: Optional[Dict[str, Any]] = None,
        circuit_family_w104_spec: Optional[Dict[str, Any]] = None,
        aci226_vc_w105_spec: Optional[Dict[str, Any]] = None,
        aci226_moment_w105_spec: Optional[Dict[str, Any]] = None,
        ashrae_sdof_w105_spec: Optional[Dict[str, Any]] = None,
        ashrae_floor_w105_spec: Optional[Dict[str, Any]] = None,
        dora_dir_w105_spec: Optional[Dict[str, Any]] = None,
        dora_proj_w105_spec: Optional[Dict[str, Any]] = None,
        aisc_g21_w106_spec: Optional[Dict[str, Any]] = None,
        aisc_g22_w106_spec: Optional[Dict[str, Any]] = None,
        nfpa92_door_w106_spec: Optional[Dict[str, Any]] = None,
        nfpa92_stack_w106_spec: Optional[Dict[str, Any]] = None,
        mars_cert_w106_spec: Optional[Dict[str, Any]] = None,
        mars_cal_w106_spec: Optional[Dict[str, Any]] = None,
        asce722_qz_w107_spec: Optional[Dict[str, Any]] = None,
        asce722_cc_w107_spec: Optional[Dict[str, Any]] = None,
        c57110_factors_w107_spec: Optional[Dict[str, Any]] = None,
        c57110_derating_w107_spec: Optional[Dict[str, Any]] = None,
        ct_ucb_w107_spec: Optional[Dict[str, Any]] = None,
        ct_fpr_w107_spec: Optional[Dict[str, Any]] = None,
        asme8_ug27_w108_spec: Optional[Dict[str, Any]] = None,
        asme8_ug32_w108_spec: Optional[Dict[str, Any]] = None,
        en16798_sfp_w108_spec: Optional[Dict[str, Any]] = None,
        fan_affinity_w108_spec: Optional[Dict[str, Any]] = None,
        paccf_elim_w108_spec: Optional[Dict[str, Any]] = None,
        paccf_frontier_w108_spec: Optional[Dict[str, Any]] = None,
        aci25_straight_w109_spec: Optional[Dict[str, Any]] = None,
        aci25_hook_w109_spec: Optional[Dict[str, Any]] = None,
        nec250_egc_w109_spec: Optional[Dict[str, Any]] = None,
        nec250_gec_w109_spec: Optional[Dict[str, Any]] = None,
        agrapa_pos_w109_spec: Optional[Dict[str, Any]] = None,
        agrapa_depth_w109_spec: Optional[Dict[str, Any]] = None,
        aci24_defl_w110_spec: Optional[Dict[str, Any]] = None,
        ec2_creep_w110_spec: Optional[Dict[str, Any]] = None,
        ipc11_drain_w110_spec: Optional[Dict[str, Any]] = None,
        ipc1108_scupper_w110_spec: Optional[Dict[str, Any]] = None,
        vrr_stop_w110_spec: Optional[Dict[str, Any]] = None,
        vrr_guard_w110_spec: Optional[Dict[str, Any]] = None,
        ec3_temp_w111_spec: Optional[Dict[str, Any]] = None,
        ul_sfrm_w111_spec: Optional[Dict[str, Any]] = None,
        nfpa72_bat_w111_spec: Optional[Dict[str, Any]] = None,
        nfpa72_nac_w111_spec: Optional[Dict[str, Any]] = None,
        bptd_dec_w111_spec: Optional[Dict[str, Any]] = None,
        bptd_vi_w111_spec: Optional[Dict[str, Any]] = None,
        nds_col_w112_spec: Optional[Dict[str, Any]] = None,
        nds_beam_w112_spec: Optional[Dict[str, Any]] = None,
        acoustics_tl_w112_spec: Optional[Dict[str, Any]] = None,
        acoustics_rt60_w112_spec: Optional[Dict[str, Any]] = None,
        fourdelta_budget_w112_spec: Optional[Dict[str, Any]] = None,
        fourdelta_timeout_w112_spec: Optional[Dict[str, Any]] = None,
        aci17_breakout_w113_spec: Optional[Dict[str, Any]] = None,
        aci17_pryout_w113_spec: Optional[Dict[str, Any]] = None,
        ashrae21_huebscher_w113_spec: Optional[Dict[str, Any]] = None,
        ashrae21_altitude_w113_spec: Optional[Dict[str, Any]] = None,
        csc_budget_w113_spec: Optional[Dict[str, Any]] = None,
        csc_snr_w113_spec: Optional[Dict[str, Any]] = None,
        aiscJ_bolt_w114_spec: Optional[Dict[str, Any]] = None,
        aiscJ_weld_w114_spec: Optional[Dict[str, Any]] = None,
        iec60909_tx_w114_spec: Optional[Dict[str, Any]] = None,
        iec60909_peak_w114_spec: Optional[Dict[str, Any]] = None,
        toolchain_noisyor_w114_spec: Optional[Dict[str, Any]] = None,
        toolchain_drift_w114_spec: Optional[Dict[str, Any]] = None,
        asce7_elf_w115_spec: Optional[Dict[str, Any]] = None,
        asce7_drift_w115_spec: Optional[Dict[str, Any]] = None,
        nfpa13_pipe_w115_spec: Optional[Dict[str, Any]] = None,
        nfpa13_kfactor_w115_spec: Optional[Dict[str, Any]] = None,
        evidencetree_elond_w115_spec: Optional[Dict[str, Any]] = None,
        evidencetree_ledger_w115_spec: Optional[Dict[str, Any]] = None,
        geotech_bearing_w116_spec: Optional[Dict[str, Any]] = None,
        geotech_consol_w116_spec: Optional[Dict[str, Any]] = None,
        iso6946_uvalue_w116_spec: Optional[Dict[str, Any]] = None,
        iso13788_mold_w116_spec: Optional[Dict[str, Any]] = None,
        caps_cost_w116_spec: Optional[Dict[str, Any]] = None,
        caps_stagec_w116_spec: Optional[Dict[str, Any]] = None,
        hydraulics_jump_w117_spec: Optional[Dict[str, Any]] = None,
        muskingum_w117_spec: Optional[Dict[str, Any]] = None,
        lighting_lumen_w117_spec: Optional[Dict[str, Any]] = None,
        point_cos3_w117_spec: Optional[Dict[str, Any]] = None,
        pets_greedy_w117_spec: Optional[Dict[str, Any]] = None,
        pets_kl_w117_spec: Optional[Dict[str, Any]] = None,
        aashto_ssd_w118_spec: Optional[Dict[str, Any]] = None,
        aashto_vert_w118_spec: Optional[Dict[str, Any]] = None,
        water_settling_w118_spec: Optional[Dict[str, Any]] = None,
        epa_ct_w118_spec: Optional[Dict[str, Any]] = None,
        csc_margin_w118_spec: Optional[Dict[str, Any]] = None,
        csc_policy_w118_spec: Optional[Dict[str, Any]] = None,
        elevator_uppeak_w119_spec: Optional[Dict[str, Any]] = None,
        elevator_sh_w119_spec: Optional[Dict[str, Any]] = None,
        nfpa54_lp_w119_spec: Optional[Dict[str, Any]] = None,
        nfpa54_hp_w119_spec: Optional[Dict[str, Any]] = None,
        rcpac_eq6_w119_spec: Optional[Dict[str, Any]] = None,
        rcpac_thm2_w119_spec: Optional[Dict[str, Any]] = None,
        iso10211_frsi_w120_spec: Optional[Dict[str, Any]] = None,
        iso13788_glaser_w120_spec: Optional[Dict[str, Any]] = None,
        weir_villemonte_w120_spec: Optional[Dict[str, Any]] = None,
        modified_puls_w120_spec: Optional[Dict[str, Any]] = None,
        rltt_kl_w120_spec: Optional[Dict[str, Any]] = None,
        rltt_hb_w120_spec: Optional[Dict[str, Any]] = None,
        pv_string_w121_spec: Optional[Dict[str, Any]] = None,
        pv_vdrop_w121_spec: Optional[Dict[str, Any]] = None,
        ergun_bed_w121_spec: Optional[Dict[str, Any]] = None,
        backwash_rz_w121_spec: Optional[Dict[str, Any]] = None,
        twollm_llr_w121_spec: Optional[Dict[str, Any]] = None,
        twollm_route_w121_spec: Optional[Dict[str, Any]] = None,
        prestress_friction_w122_spec: Optional[Dict[str, Any]] = None,
        prestress_fiber_w122_spec: Optional[Dict[str, Any]] = None,
        scfm_acfm_air_w122_spec: Optional[Dict[str, Any]] = None,
        isothermal_gas_w122_spec: Optional[Dict[str, Any]] = None,
        gcarb_cal_w122_spec: Optional[Dict[str, Any]] = None,
        gcarb_obs_w122_spec: Optional[Dict[str, Any]] = None,
        slope_bishop_w123_spec: Optional[Dict[str, Any]] = None,
        terzaghi_piping_w123_spec: Optional[Dict[str, Any]] = None,
        iec60949_cable_w123_spec: Optional[Dict[str, Any]] = None,
        ieee519_harmonics_w123_spec: Optional[Dict[str, Any]] = None,
        bbedge_eproc_w123_spec: Optional[Dict[str, Any]] = None,
        bbedge_eholm_w123_spec: Optional[Dict[str, Any]] = None,
        hx_ntu_ft_w124_spec: Optional[Dict[str, Any]] = None,
        ct_coc_w124_spec: Optional[Dict[str, Any]] = None,
        aashto_fatigue_w124_spec: Optional[Dict[str, Any]] = None,
        ec3_miner_w124_spec: Optional[Dict[str, Any]] = None,
        bmagai_prune_w124_spec: Optional[Dict[str, Any]] = None,
        bmagai_budget_w124_spec: Optional[Dict[str, Any]] = None,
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

        if any(x is not None for x in (psychro_w72_spec, aashto_w72_spec, spline_w72_spec, rite_w72_spec)):
            r_w72 = w72.run_wave72_psychro_aashto_spline_rite_guard(
                psychro_spec=psychro_w72_spec,
                aashto_spec=aashto_w72_spec,
                spline_spec=spline_w72_spec,
                rite_spec=rite_w72_spec,
            )
            metrics["wave72_psychro_aashto_spline_rite"] = {
                "passed": r_w72["passed"],
                "errors": len(r_w72["blocking_errors"]),
            }
            for err in r_w72["blocking_errors"]:
                blocking.append({
                    "stage": "wave72_psychro_aashto_spline_rite",
                    "code": err["code"],
                    "detail": err.get("message", err.get("subcode", "")),
                })

        if any(x is not None for x in (mep_w73_spec, les_w73_spec, lvcable_w73_spec, governor_w73_spec)):
            r_w73 = w73.run_wave73_mep_les_lvcable_governor_guard(
                mep_spec=mep_w73_spec,
                les_spec=les_w73_spec,
                lvcable_spec=lvcable_w73_spec,
                governor_spec=governor_w73_spec,
            )
            metrics["wave73_mep_les_lvcable_governor"] = {
                "passed": r_w73["passed"],
                "errors": len(r_w73["blocking_errors"]),
            }
            for err in r_w73["blocking_errors"]:
                blocking.append({
                    "stage": "wave73_mep_les_lvcable_governor",
                    "code": err["code"],
                    "detail": err.get("message", err.get("subcode", "")),
                })

        if any(x is not None for x in (shoring_roof_w74_spec, mv_cable_w74_spec, aace_w74_spec, abort_w74_spec)):
            r_w74 = w74.run_wave74_shoring_roofdeck_mv_aace_abort_guard(
                shoring_roof_spec=shoring_roof_w74_spec,
                mv_cable_spec=mv_cable_w74_spec,
                aace_spec=aace_w74_spec,
                abort_spec=abort_w74_spec,
            )
            metrics["wave74_shoring_roofdeck_mv_aace_abort"] = {
                "passed": r_w74["passed"],
                "errors": len(r_w74["blocking_errors"]),
            }
            for err in r_w74["blocking_errors"]:
                blocking.append({
                    "stage": "wave74_shoring_roofdeck_mv_aace_abort",
                    "code": err["code"],
                    "detail": err.get("message", err.get("subcode", "")),
                })

        if any(x is not None for x in (liveness_w75_spec, ifc4_w75_spec, div26_w75_spec, elc_w75_spec)):
            r_w75 = w75.run_wave75_liveness_ifc4_div26_guard(
                liveness_spec=liveness_w75_spec,
                ifc4_spec=ifc4_w75_spec,
                div26_spec=div26_w75_spec,
                elc_spec=elc_w75_spec,
            )
            metrics["wave75_liveness_ifc4_div26"] = {
                "passed": r_w75["passed"],
                "errors": len(r_w75["blocking_errors"]),
            }
            for err in r_w75["blocking_errors"]:
                blocking.append({
                    "stage": "wave75_liveness_ifc4_div26",
                    "code": err["code"],
                    "detail": err.get("message", ""),
                })

        if any(x is not None for x in (restart_w76_spec, dxf_w76_spec, scale_w76_spec, xlsx_w76_spec)):
            r_w76 = w76.run_wave76_overlay_dxf_ooxml_guard(
                restart_spec=restart_w76_spec,
                dxf_spec=dxf_w76_spec,
                scale_spec=scale_w76_spec,
                xlsx_spec=xlsx_w76_spec,
            )
            metrics["wave76_overlay_dxf_ooxml"] = {
                "passed": r_w76["passed"],
                "errors": len(r_w76["blocking_errors"]),
            }
            for err in r_w76["blocking_errors"]:
                blocking.append({
                    "stage": "wave76_overlay_dxf_ooxml",
                    "code": err["code"],
                    "detail": err.get("message", ""),
                })

        if any(x is not None for x in (oscillation_w77_spec, tc99_vfd_w77_spec, mlc_w77_spec, hydraulics_w77_spec)):
            r_w77 = w77.run_wave77_repair_dcmlc_hydraulics_guard(
                oscillation_spec=oscillation_w77_spec,
                tc99_vfd_spec=tc99_vfd_w77_spec,
                mlc_spec=mlc_w77_spec,
                hydraulics_spec=hydraulics_w77_spec,
            )
            metrics["wave77_repair_dcmlc_hydraulics"] = {
                "passed": r_w77["passed"],
                "errors": len(r_w77["blocking_errors"]),
            }
            for err in r_w77["blocking_errors"]:
                blocking.append({
                    "stage": "wave77_repair_dcmlc_hydraulics",
                    "code": err["code"],
                    "detail": err.get("message", ""),
                })

        if any(x is not None for x in (aisc_w78_spec, aci_w78_spec, geotech_w78_spec, nec_w78_spec, nfpa13_w78_spec)):
            r_w78 = w78.run_wave78_loopstop_struct_nec_nfpa_guard(
                aisc_spec=aisc_w78_spec,
                aci_spec=aci_w78_spec,
                geotech_spec=geotech_w78_spec,
                nec_spec=nec_w78_spec,
                nfpa13_spec=nfpa13_w78_spec,
            )
            metrics["wave78_loopstop_struct_nec_nfpa"] = {
                "passed": r_w78["passed"],
                "errors": len(r_w78["blocking_errors"]),
            }
            for err in r_w78["blocking_errors"]:
                blocking.append({
                    "stage": "wave78_loopstop_struct_nec_nfpa",
                    "code": err["code"],
                    "detail": err.get("message", ""),
                })

        if any(x is not None for x in (seismic_w79_spec, timber_w79_spec, vessel_w79_spec, piping_w79_spec, duct_w79_spec)):
            r_w79 = w79.run_wave79_ppt_seismic_asme_hvac_guard(
                seismic_spec=seismic_w79_spec,
                timber_spec=timber_w79_spec,
                vessel_spec=vessel_w79_spec,
                piping_spec=piping_w79_spec,
                duct_spec=duct_w79_spec,
            )
            metrics["wave79_ppt_seismic_asme_hvac"] = {
                "passed": r_w79["passed"],
                "errors": len(r_w79["blocking_errors"]),
            }
            for err in r_w79["blocking_errors"]:
                blocking.append({
                    "stage": "wave79_ppt_seismic_asme_hvac",
                    "code": err["code"],
                    "detail": err.get("message", ""),
                })
        if any(x is not None for x in (nrcs_w80_spec, rational_w80_spec, slope_w80_spec, pile_w80_spec, ieee80_w80_spec, acoustics_w80_spec)):
            r_w80 = w80.run_wave80_context_hydro_pile_ieee80_guard(
                nrcs_spec=nrcs_w80_spec,
                rational_spec=rational_w80_spec,
                slope_spec=slope_w80_spec,
                pile_spec=pile_w80_spec,
                ieee80_spec=ieee80_w80_spec,
                acoustics_spec=acoustics_w80_spec,
            )
            metrics["wave80_context_hydro_pile_ieee80"] = {
                "passed": r_w80["passed"],
                "errors": len(r_w80["blocking_errors"]),
            }
            for err in r_w80["blocking_errors"]:
                blocking.append({
                    "stage": "wave80_context_hydro_pile_ieee80",
                    "code": err["code"],
                    "detail": err.get("detail", ""),
                })
        if any(x is not None for x in (ifc_w81_spec, dxf_w81_spec, weld_w81_spec, surge_w81_spec, npsha_w81_spec, nec_w81_spec)):
            r_w81 = w81.run_wave81_stopping_bim_welds_hyd_nec_guard(
                ifc_spec=ifc_w81_spec,
                dxf_spec=dxf_w81_spec,
                weld_spec=weld_w81_spec,
                surge_spec=surge_w81_spec,
                npsha_spec=npsha_w81_spec,
                nec_spec=nec_w81_spec,
            )
            metrics["wave81_stopping_bim_welds_hyd_nec"] = {
                "passed": r_w81["passed"],
                "errors": len(r_w81["blocking_errors"]),
            }
            for err in r_w81["blocking_errors"]:
                blocking.append({
                    "stage": "wave81_stopping_bim_welds_hyd_nec",
                    "code": err["code"],
                    "detail": err.get("detail", ""),
                })
        if any(x is not None for x in (nec110_w82_spec, dc_alt_w82_spec, floor_w82_spec, ld_w82_spec, punch_w82_spec, coil_w82_spec)):
            r_w82 = w82.run_wave82_mus_datacenter_aci_hvac_guard(
                nec110_spec=nec110_w82_spec,
                dc_alt_spec=dc_alt_w82_spec,
                floor_spec=floor_w82_spec,
                ld_spec=ld_w82_spec,
                punch_spec=punch_w82_spec,
                coil_spec=coil_w82_spec,
            )
            metrics["wave82_mus_datacenter_aci_hvac"] = {
                "passed": r_w82["passed"],
                "errors": len(r_w82["blocking_errors"]),
            }
            for err in r_w82["blocking_errors"]:
                blocking.append({
                    "stage": "wave82_mus_datacenter_aci_hvac",
                    "code": err["code"],
                    "detail": err.get("detail", ""),
                })
        if any(x is not None for x in (fitting_w83_spec, kfactor_w83_spec, loop_w83_spec, wind_w83_spec, drift_w83_spec, block_shear_w83_spec)):
            r_w83 = w83.run_wave83_interval_nfpa_asme_asce_guard(
                fitting_spec=fitting_w83_spec,
                kfactor_spec=kfactor_w83_spec,
                loop_spec=loop_w83_spec,
                wind_spec=wind_w83_spec,
                drift_spec=drift_w83_spec,
                block_shear_spec=block_shear_w83_spec,
            )
            metrics["wave83_interval_nfpa_asme_asce"] = {
                "passed": r_w83["passed"],
                "errors": len(r_w83["blocking_errors"]),
            }
            for err in r_w83["blocking_errors"]:
                blocking.append({
                    "stage": "wave83_interval_nfpa_asme_asce",
                    "code": err["code"],
                    "detail": err.get("detail", ""),
                })
        if any(x is not None for x in (pi_w84_spec, iarc_w84_spec, cf_w84_spec, ppe_w84_spec, ug37_w84_spec, flange_w84_spec)):
            r_w84 = w84.run_wave84_buckingham_ieee1584_ug37_guard(
                pi_spec=pi_w84_spec,
                iarc_spec=iarc_w84_spec,
                cf_spec=cf_w84_spec,
                ppe_spec=ppe_w84_spec,
                ug37_spec=ug37_w84_spec,
                flange_spec=flange_w84_spec,
            )
            metrics["wave84_buckingham_ieee1584_ug37"] = {
                "passed": r_w84["passed"],
                "errors": len(r_w84["blocking_errors"]),
            }
            for err in r_w84["blocking_errors"]:
                blocking.append({
                    "stage": "wave84_buckingham_ieee1584_ug37",
                    "code": err["code"],
                    "detail": err.get("detail", ""),
                })
        if any(x is not None for x in (xlsx_w85_spec, nfpa20_curve_w85_spec, nfpa20_diesel_w85_spec, nfpa20_jockey_w85_spec, ashrae621_w85_spec, ashrae901_erv_w85_spec)):
            r_w85 = w85.run_wave85_xlsx_nfpa20_ashrae621_guard(
                xlsx_spec=xlsx_w85_spec,
                nfpa20_curve_spec=nfpa20_curve_w85_spec,
                nfpa20_diesel_spec=nfpa20_diesel_w85_spec,
                nfpa20_jockey_spec=nfpa20_jockey_w85_spec,
                ashrae621_spec=ashrae621_w85_spec,
                ashrae901_erv_spec=ashrae901_erv_w85_spec,
            )
            metrics["wave85_xlsx_nfpa20_ashrae621"] = {"passed": r_w85["passed"], "errors": len(r_w85["blocking_errors"])}
            for err in r_w85["blocking_errors"]:
                blocking.append({"stage": "wave85_xlsx_nfpa20_ashrae621", "code": err["code"], "detail": err.get("detail", "")})
        if any(x is not None for x in (receipt_w86_spec, nec430_w86_spec, nec450_w86_spec, ieee519_w86_spec, aisc_j8_w86_spec, aci17_w86_spec)):
            r_w86 = w86.run_wave86_receipts_nec430_ieee519_aci17_guard(
                receipt_spec=receipt_w86_spec,
                nec430_spec=nec430_w86_spec,
                nec450_spec=nec450_w86_spec,
                ieee519_spec=ieee519_w86_spec,
                aisc_j8_spec=aisc_j8_w86_spec,
                aci17_spec=aci17_w86_spec,
            )
            metrics["wave86_receipts_nec430_ieee519_aci17"] = {"passed": r_w86["passed"], "errors": len(r_w86["blocking_errors"])}
            for err in r_w86["blocking_errors"]:
                blocking.append({"stage": "wave86_receipts_nec430_ieee519_aci17", "code": err["code"], "detail": err.get("detail", "")})
        if any(x is not None for x in (bim_units_w87_spec, bim_topo_w87_spec, asce7_fp_w87_spec, asce7_omega_w87_spec, api650_shell_w87_spec, api650_j_w87_spec)):
            r_w87 = w87.run_wave87_bim_asce7ch13_api650_guard(
                bim_units_spec=bim_units_w87_spec,
                bim_topo_spec=bim_topo_w87_spec,
                asce7_fp_spec=asce7_fp_w87_spec,
                asce7_omega_spec=asce7_omega_w87_spec,
                api650_shell_spec=api650_shell_w87_spec,
                api650_j_spec=api650_j_w87_spec,
            )
            metrics["wave87_bim_asce7ch13_api650"] = {"passed": r_w87["passed"], "errors": len(r_w87["blocking_errors"])}
            for err in r_w87["blocking_errors"]:
                blocking.append({"stage": "wave87_bim_asce7ch13_api650", "code": err["code"], "detail": err.get("detail", "")})
        if any(x is not None for x in (hydraulic_w88_spec, b318_w88_spec, b311_w88_spec, iec_ik_w88_spec, iec_kt_w88_spec, iec_ip_w88_spec)):
            r_w88 = w88.run_wave88_hardycross_b318_iec60909_guard(
                hydraulic_spec=hydraulic_w88_spec,
                b318_spec=b318_w88_spec,
                b311_spec=b311_w88_spec,
                iec_ik_spec=iec_ik_w88_spec,
                iec_kt_spec=iec_kt_w88_spec,
                iec_ip_spec=iec_ip_w88_spec,
            )
            metrics["wave88_hardycross_b318_iec60909"] = {"passed": r_w88["passed"], "errors": len(r_w88["blocking_errors"])}
            for err in r_w88["blocking_errors"]:
                blocking.append({"stage": "wave88_hardycross_b318_iec60909", "code": err["code"], "detail": err.get("detail", "")})
        if any(x is not None for x in (dam_sliding_w89_spec, dam_crack_w89_spec, b313_sa_w89_spec, b313_loop_w89_spec, cooling_w89_spec, pareto_w89_spec)):
            r_w89 = w89.run_wave89_dam_b313_cooling_pareto_guard(
                dam_sliding_spec=dam_sliding_w89_spec,
                dam_crack_spec=dam_crack_w89_spec,
                b313_sa_spec=b313_sa_w89_spec,
                b313_loop_spec=b313_loop_w89_spec,
                cooling_spec=cooling_w89_spec,
                pareto_spec=pareto_w89_spec,
            )
            metrics["wave89_dam_b313_cooling_pareto"] = {"passed": r_w89["passed"], "errors": len(r_w89["blocking_errors"])}
            for err in r_w89["blocking_errors"]:
                blocking.append({"stage": "wave89_dam_b313_cooling_pareto", "code": err["code"], "detail": err.get("detail", "")})
        if any(x is not None for x in (liq_csr_w90_spec, liq_crr_w90_spec, ieee141_w90_spec, nema_w90_spec, boq_w90_spec, sevra_w90_spec)):
            r_w90 = w90.run_wave90_liq_ieee141_boq_sevra_guard(
                liq_csr_spec=liq_csr_w90_spec,
                liq_crr_spec=liq_crr_w90_spec,
                ieee141_spec=ieee141_w90_spec,
                nema_spec=nema_w90_spec,
                boq_spec=boq_w90_spec,
                sevra_spec=sevra_w90_spec,
            )
            metrics["wave90_liq_ieee141_boq_sevra"] = {"passed": r_w90["passed"], "errors": len(r_w90["blocking_errors"])}
            for err in r_w90["blocking_errors"]:
                blocking.append({"stage": "wave90_liq_ieee141_boq_sevra", "code": err["code"], "detail": err.get("detail", "")})
        if any(x is not None for x in (aisc_stud_w91_spec, aisc_beff_w91_spec, api520_sizing_w91_spec, scale_gc_w91_spec, uaa_w91_spec, api520_chatter_w91_spec)):
            r_w91 = w91.run_wave91_aisc_api520_uaa_scale_guard(
                aisc_stud_spec=aisc_stud_w91_spec,
                aisc_beff_spec=aisc_beff_w91_spec,
                api520_sizing_spec=api520_sizing_w91_spec,
                scale_gc_spec=scale_gc_w91_spec,
                uaa_spec=uaa_w91_spec,
                api520_chatter_spec=api520_chatter_w91_spec,
            )
            metrics["wave91_aisc_api520_uaa_scale"] = {"passed": r_w91["passed"], "errors": len(r_w91["blocking_errors"])}
            for err in r_w91["blocking_errors"]:
                blocking.append({"stage": "wave91_aisc_api520_uaa_scale", "code": err["code"], "detail": err.get("detail", "")})
        if any(x is not None for x in (biot_w92_spec, r_cr_w92_spec, dewpoint_w92_spec, aisc_f2_zone2_w92_spec, aisc_f2_zone3_w92_spec, ces_w92_spec)):
            r_w92 = w92.run_wave92_biot_aiscf2_ces_guard(
                biot_spec=biot_w92_spec,
                r_cr_spec=r_cr_w92_spec,
                dewpoint_spec=dewpoint_w92_spec,
                aisc_f2_zone2_spec=aisc_f2_zone2_w92_spec,
                aisc_f2_zone3_spec=aisc_f2_zone3_w92_spec,
                ces_spec=ces_w92_spec,
            )
            metrics["wave92_biot_aiscf2_ces"] = {"passed": r_w92["passed"], "errors": len(r_w92["blocking_errors"])}
            for err in r_w92["blocking_errors"]:
                blocking.append({"stage": "wave92_biot_aiscf2_ces", "code": err["code"], "detail": err.get("detail", "")})
        if any(x is not None for x in (aci_ld_w93_spec, aci_splice_hook_w93_spec, ieee485_duty_w93_spec, ieee485_factors_w93_spec, codestop_loop_w93_spec, codestop_commit_w93_spec)):
            r_w93 = w93.run_wave93_aci318_ieee485_codestop_guard(
                aci_ld_spec=aci_ld_w93_spec,
                aci_splice_hook_spec=aci_splice_hook_w93_spec,
                ieee485_duty_spec=ieee485_duty_w93_spec,
                ieee485_factors_spec=ieee485_factors_w93_spec,
                codestop_loop_spec=codestop_loop_w93_spec,
                codestop_commit_spec=codestop_commit_w93_spec,
            )
            metrics["wave93_aci318_ieee485_codestop"] = {"passed": r_w93["passed"], "errors": len(r_w93["blocking_errors"])}
            for err in r_w93["blocking_errors"]:
                blocking.append({"stage": "wave93_aci318_ieee485_codestop", "code": err["code"], "detail": err.get("detail", "")})
        if any(x is not None for x in (diaphragm_fpx_w94_spec, collector_chord_w94_spec, altitude_psychro_w94_spec, coil_bf_shr_w94_spec, mgb_scheduler_w94_spec, ids_disposition_w94_spec)):
            r_w94 = w94.run_wave94_diaphragm_psychro_mgb_ids_guard(
                diaphragm_fpx_spec=diaphragm_fpx_w94_spec,
                collector_chord_spec=collector_chord_w94_spec,
                altitude_psychro_spec=altitude_psychro_w94_spec,
                coil_bf_shr_spec=coil_bf_shr_w94_spec,
                mgb_scheduler_spec=mgb_scheduler_w94_spec,
                ids_disposition_spec=ids_disposition_w94_spec,
            )
            metrics["wave94_diaphragm_psychro_mgb_ids"] = {"passed": r_w94["passed"], "errors": len(r_w94["blocking_errors"])}
            for err in r_w94["blocking_errors"]:
                blocking.append({"stage": "wave94_diaphragm_psychro_mgb_ids", "code": err["code"], "detail": err.get("detail", "")})

        if any(x is not None for x in (hec22_manning_w95_spec, hds5_culvert_w95_spec, c37112_relay_w95_spec, relay_cti_w95_spec, adacompute_dual_w95_spec, adacompute_budget_w95_spec)):
            r_w95 = w95.run_wave95_hec22_c37112_adacompute_guard(
                hec22_manning_spec=hec22_manning_w95_spec,
                hds5_culvert_spec=hds5_culvert_w95_spec,
                c37112_relay_spec=c37112_relay_w95_spec,
                relay_cti_spec=relay_cti_w95_spec,
                adacompute_dual_spec=adacompute_dual_w95_spec,
                adacompute_budget_spec=adacompute_budget_w95_spec,
            )
            metrics["wave95_hec22_c37112_adacompute"] = {"passed": r_w95["passed"], "errors": len(r_w95["blocking_errors"])}
            for err in r_w95["blocking_errors"]:
                blocking.append({"stage": "wave95_hec22_c37112_adacompute", "code": err["code"], "detail": err.get("detail", "")})

        if any(x is not None for x in (geotech_wt_w96_spec, geotech_ecc_w96_spec, b313_sa_w96_spec, b313_se_w96_spec, compcrc_cert_w96_spec, compcrc_alloc_w96_spec)):
            r_w96 = w96.run_wave96_geotech_b313_compcrc_guard(
                geotech_wt_spec=geotech_wt_w96_spec,
                geotech_ecc_spec=geotech_ecc_w96_spec,
                b313_sa_spec=b313_sa_w96_spec,
                b313_se_spec=b313_se_w96_spec,
                compcrc_cert_spec=compcrc_cert_w96_spec,
                compcrc_alloc_spec=compcrc_alloc_w96_spec,
            )
            metrics["wave96_geotech_b313_compcrc"] = {"passed": r_w96["passed"], "errors": len(r_w96["blocking_errors"])}
            for err in r_w96["blocking_errors"]:
                blocking.append({"stage": "wave96_geotech_b313_compcrc", "code": err["code"], "detail": err.get("detail", "")})

        if any(x is not None for x in (aisc_h1_w97_spec, aisc_b1_w97_spec, steam_desup_w97_spec, steam_flash_w97_spec, cegis_mono_w97_spec, cegis_score_w97_spec)):
            r_w97 = w97.run_wave97_aisch1_steam_cegis_guard(
                aisc_h1_spec=aisc_h1_w97_spec,
                aisc_b1_spec=aisc_b1_w97_spec,
                steam_desup_spec=steam_desup_w97_spec,
                steam_flash_spec=steam_flash_w97_spec,
                cegis_mono_spec=cegis_mono_w97_spec,
                cegis_score_spec=cegis_score_w97_spec,
            )
            metrics["wave97_aisch1_steam_cegis"] = {"passed": r_w97["passed"], "errors": len(r_w97["blocking_errors"])}
            for err in r_w97["blocking_errors"]:
                blocking.append({"stage": "wave97_aisch1_steam_cegis", "code": err["code"], "detail": err.get("detail", "")})

        if any(x is not None for x in (aci318_shear_w98_spec, aci318_vscap_w98_spec, c5791_hotspot_w98_spec, c5791_aging_w98_spec, tooltree_uct_w98_spec, tooltree_prune_w98_spec)):
            r_w98 = w98.run_wave98_aci318_c5791_tooltree_guard(
                aci318_shear_spec=aci318_shear_w98_spec,
                aci318_vscap_spec=aci318_vscap_w98_spec,
                c5791_hotspot_spec=c5791_hotspot_w98_spec,
                c5791_aging_spec=c5791_aging_w98_spec,
                tooltree_uct_spec=tooltree_uct_w98_spec,
                tooltree_prune_spec=tooltree_prune_w98_spec,
            )
            metrics["wave98_aci318_c5791_tooltree"] = {"passed": r_w98["passed"], "errors": len(r_w98["blocking_errors"])}
            for err in r_w98["blocking_errors"]:
                blocking.append({"stage": "wave98_aci318_c5791_tooltree", "code": err["code"], "detail": err.get("detail", "")})

        if any(x is not None for x in (aci_bischoff_w99_spec, aci_creep_w99_spec, motor_dip_w99_spec, motor_torque_w99_spec, cges_calib_w99_spec, cges_stop_w99_spec)):
            r_w99 = w99.run_wave99_aci242_ieee30027_cges_guard(
                aci_bischoff_spec=aci_bischoff_w99_spec,
                aci_creep_spec=aci_creep_w99_spec,
                motor_dip_spec=motor_dip_w99_spec,
                motor_torque_spec=motor_torque_w99_spec,
                cges_calib_spec=cges_calib_w99_spec,
                cges_stop_spec=cges_stop_w99_spec,
            )
            metrics["wave99_aci242_ieee30027_cges"] = {"passed": r_w99["passed"], "errors": len(r_w99["blocking_errors"])}
            for err in r_w99["blocking_errors"]:
                blocking.append({"stage": "wave99_aci242_ieee30027_cges", "code": err["code"], "detail": err.get("detail", "")})

        if any(x is not None for x in (uplift_buoyancy_w100_spec, uplift_fs_w100_spec, spd_lead_w100_spec, spd_ref_mcov_w100_spec, prm_llr_w100_spec, prm_vote_w100_spec)):
            r_w100 = w100.run_wave100_uplift_spd_prmopt_guard(
                uplift_buoyancy_spec=uplift_buoyancy_w100_spec,
                uplift_fs_spec=uplift_fs_w100_spec,
                spd_lead_spec=spd_lead_w100_spec,
                spd_ref_mcov_spec=spd_ref_mcov_w100_spec,
                prm_llr_spec=prm_llr_w100_spec,
                prm_vote_spec=prm_vote_w100_spec,
            )
            metrics["wave100_uplift_spd_prmopt"] = {"passed": r_w100["passed"], "errors": len(r_w100["blocking_errors"])}
            for err in r_w100["blocking_errors"]:
                blocking.append({"stage": "wave100_uplift_spd_prmopt", "code": err["code"], "detail": err.get("detail", "")})

        if any(x is not None for x in (aisc_j38_w101_spec, aisc_ic_w101_spec, ashrae_lp_w101_spec, ashrae_nc_w101_spec, robon_score_w101_spec, robon_route_w101_spec)):
            r_w101 = w101.run_wave101_aiscj38_ashrae49_robon_guard(
                aisc_j38_spec=aisc_j38_w101_spec,
                aisc_ic_spec=aisc_ic_w101_spec,
                ashrae_lp_spec=ashrae_lp_w101_spec,
                ashrae_nc_spec=ashrae_nc_w101_spec,
                robon_score_spec=robon_score_w101_spec,
                robon_route_spec=robon_route_w101_spec,
            )
            metrics["wave101_aiscj38_ashrae49_robon"] = {"passed": r_w101["passed"], "errors": len(r_w101["blocking_errors"])}
            for err in r_w101["blocking_errors"]:
                blocking.append({"stage": "wave101_aiscj38_ashrae49_robon", "code": err["code"], "detail": err.get("detail", "")})

        # Wave 102 (v10.89): AISC 360-22 §F2-F3 LTB/FLB, ASME B31.3 §304.1.2/§319, arXiv:2612.04034v1 Beta-Mixture Stopping
        if aisc_f2_w102_spec is not None:
            r_f2 = w102.verify_aisc360_f2_ltb_flexure(**aisc_f2_w102_spec)
            metrics["wave102_aisc_f2"] = r_f2
            if not r_f2["pass"]:
                blocking.append({"stage": "wave102_aisc_f2", "code": "WAVE102_AISC_F2_LTB_FAIL", "detail": "; ".join(r_f2["errors"][:3])})
        if aisc_f3_w102_spec is not None:
            r_f3 = w102.verify_aisc360_f3_flb_and_cb(**aisc_f3_w102_spec)
            metrics["wave102_aisc_f3"] = r_f3
            if not r_f3["pass"]:
                blocking.append({"stage": "wave102_aisc_f3", "code": "WAVE102_AISC_F3_FLB_CB_FAIL", "detail": "; ".join(r_f3["errors"][:3])})
        if b313_wall_w102_spec is not None:
            r_bw = w102.verify_asme_b313_wall_thickness(**b313_wall_w102_spec)
            metrics["wave102_b313_wall"] = r_bw
            if not r_bw["pass"]:
                blocking.append({"stage": "wave102_b313_wall", "code": "WAVE102_ASME_B313_WALL_FAIL", "detail": "; ".join(r_bw["errors"][:3])})
        if b313_sif_w102_spec is not None:
            r_bs = w102.verify_asme_b313_thermal_expansion_sif(**b313_sif_w102_spec)
            metrics["wave102_b313_sif"] = r_bs
            if not r_bs["pass"]:
                blocking.append({"stage": "wave102_b313_sif", "code": "WAVE102_ASME_B313_SIF_FAIL", "detail": "; ".join(r_bs["errors"][:3])})
        if betastop_e_w102_spec is not None:
            r_be = w102.verify_beta_mixture_eprocess_stopping(**betastop_e_w102_spec)
            metrics["wave102_betastop_e"] = r_be
            if not r_be["pass"]:
                blocking.append({"stage": "wave102_betastop_e", "code": "WAVE102_BETASTOP_EPROCESS_FAIL", "detail": "; ".join(r_be["errors"][:3])})
        if betastop_budget_w102_spec is not None:
            r_bb = w102.verify_sequential_budget_and_eps_calibration(**betastop_budget_w102_spec)
            metrics["wave102_betastop_budget"] = r_bb
            if not r_bb["pass"]:
                blocking.append({"stage": "wave102_betastop_budget", "code": "WAVE102_BETASTOP_BUDGET_FAIL", "detail": "; ".join(r_bb["errors"][:3])})

        # Wave 103 (v10.90): ACI 318-19 Ch.18 SCWB/Joint Shear, ASHRAE 170-2021 Table 7-1/Orifice, SPLIT arXiv:2610.23255v1
        if aci318_scwb_w103_spec is not None:
            r_scwb = w103.verify_aci318_19_scwb_ratio(**aci318_scwb_w103_spec)
            metrics["wave103_aci318_scwb"] = r_scwb
            if not r_scwb["pass"]:
                blocking.append({"stage": "wave103_aci318_scwb", "code": "WAVE103_ACI318_SCWB_FAIL", "detail": "; ".join(r_scwb["errors"][:3])})
        if aci318_joint_w103_spec is not None:
            r_jnt = w103.verify_aci318_19_smf_joint_shear(**aci318_joint_w103_spec)
            metrics["wave103_aci318_joint"] = r_jnt
            if not r_jnt["pass"]:
                blocking.append({"stage": "wave103_aci318_joint", "code": "WAVE103_ACI318_JOINT_SHEAR_FAIL", "detail": "; ".join(r_jnt["errors"][:3])})
        if ashrae170_vent_w103_spec is not None:
            r_v170 = w103.verify_ashrae170_room_ventilation(**ashrae170_vent_w103_spec)
            metrics["wave103_ashrae170_vent"] = r_v170
            if not r_v170["pass"]:
                blocking.append({"stage": "wave103_ashrae170_vent", "code": "WAVE103_ASHRAE170_VENT_FAIL", "detail": "; ".join(r_v170["errors"][:3])})
        if ashrae170_orifice_w103_spec is not None:
            r_o170 = w103.verify_ashrae170_pressurization_orifice(**ashrae170_orifice_w103_spec)
            metrics["wave103_ashrae170_orifice"] = r_o170
            if not r_o170["pass"]:
                blocking.append({"stage": "wave103_ashrae170_orifice", "code": "WAVE103_ASHRAE170_ORIFICE_FAIL", "detail": "; ".join(r_o170["errors"][:3])})
        if split_alloc_w103_spec is not None:
            r_sa = w103.verify_split_compute_allocation(**split_alloc_w103_spec)
            metrics["wave103_split_alloc"] = r_sa
            if not r_sa["pass"]:
                blocking.append({"stage": "wave103_split_alloc", "code": "WAVE103_SPLIT_ALLOC_FAIL", "detail": "; ".join(r_sa["errors"][:3])})
        if split_reverify_w103_spec is not None:
            r_sr = w103.verify_split_correlated_reverification(**split_reverify_w103_spec)
            metrics["wave103_split_reverify"] = r_sr
            if not r_sr["pass"]:
                blocking.append({"stage": "wave103_split_reverify", "code": "WAVE103_SPLIT_REVERIFY_FAIL", "detail": "; ".join(r_sr["errors"][:3])})

        # Wave 104 (v10.91): Mononobe-Okabe/AASHTO LRFD, NFPA 14 Class I Standpipe, Circuit arXiv:2612.21581v1
        if mo_kae_w104_spec is not None:
            r_mk = w104.verify_mononobe_okabe_kae(**mo_kae_w104_spec)
            metrics["wave104_mo_kae"] = r_mk
            if not r_mk["pass"]:
                blocking.append({"stage": "wave104_mo_kae", "code": "WAVE104_MO_KAE_FAIL", "detail": "; ".join(r_mk["errors"][:3])})
        if mo_stability_w104_spec is not None:
            r_ms = w104.verify_retaining_wall_seismic_stability(**mo_stability_w104_spec)
            metrics["wave104_mo_stability"] = r_ms
            if not r_ms["pass"]:
                blocking.append({"stage": "wave104_mo_stability", "code": "WAVE104_MO_STABILITY_FAIL", "detail": "; ".join(r_ms["errors"][:3])})
        if nfpa14_hw_w104_spec is not None:
            r_nh = w104.verify_nfpa14_hazen_williams_friction(**nfpa14_hw_w104_spec)
            metrics["wave104_nfpa14_hw"] = r_nh
            if not r_nh["pass"]:
                blocking.append({"stage": "wave104_nfpa14_hw", "code": "WAVE104_NFPA14_HW_FAIL", "detail": "; ".join(r_nh["errors"][:3])})
        if nfpa14_prv_w104_spec is not None:
            r_np = w104.verify_nfpa14_standpipe_pressure_prv(**nfpa14_prv_w104_spec)
            metrics["wave104_nfpa14_prv"] = r_np
            if not r_np["pass"]:
                blocking.append({"stage": "wave104_nfpa14_prv", "code": "WAVE104_NFPA14_PRV_FAIL", "detail": "; ".join(r_np["errors"][:3])})
        if circuit_routing_w104_spec is not None:
            r_cr = w104.verify_circuit_counterfactual_routing(**circuit_routing_w104_spec)
            metrics["wave104_circuit_routing"] = r_cr
            if not r_cr["pass"]:
                blocking.append({"stage": "wave104_circuit_routing", "code": "WAVE104_CIRCUIT_ROUTING_FAIL", "detail": "; ".join(r_cr["errors"][:3])})
        if circuit_family_w104_spec is not None:
            r_cf = w104.verify_circuit_family_aggregation_and_bernstein_stop(**circuit_family_w104_spec)
            metrics["wave104_circuit_family"] = r_cf
            if not r_cf["pass"]:
                blocking.append({"stage": "wave104_circuit_family", "code": "WAVE104_CIRCUIT_FAMILY_FAIL", "detail": "; ".join(r_cf["errors"][:3])})

        # Wave 105 (v10.92): ACI 318-19 §22.6 Punching Shear, ASHRAE Ch.49 Vibration Isolation, DORA arXiv:2506.15707
        if aci226_vc_w105_spec is not None:
            r_av = w105.verify_aci318_19_punching_vc(**aci226_vc_w105_spec)
            metrics["wave105_aci226_vc"] = r_av
            if not r_av["pass"]:
                blocking.append({"stage": "wave105_aci226_vc", "code": "WAVE105_ACI226_VC_FAIL", "detail": "; ".join(r_av["errors"][:3])})
        if aci226_moment_w105_spec is not None:
            r_am = w105.verify_aci318_19_punching_moment_transfer(**aci226_moment_w105_spec)
            metrics["wave105_aci226_moment"] = r_am
            if not r_am["pass"]:
                blocking.append({"stage": "wave105_aci226_moment", "code": "WAVE105_ACI226_MOMENT_FAIL", "detail": "; ".join(r_am["errors"][:3])})
        if ashrae_sdof_w105_spec is not None:
            r_as = w105.verify_ashrae_sdof_transmissibility(**ashrae_sdof_w105_spec)
            metrics["wave105_ashrae_sdof"] = r_as
            if not r_as["pass"]:
                blocking.append({"stage": "wave105_ashrae_sdof", "code": "WAVE105_ASHRAE_SDOF_FAIL", "detail": "; ".join(r_as["errors"][:3])})
        if ashrae_floor_w105_spec is not None:
            r_af = w105.verify_ashrae_floor_deflection_and_units(**ashrae_floor_w105_spec)
            metrics["wave105_ashrae_floor"] = r_af
            if not r_af["pass"]:
                blocking.append({"stage": "wave105_ashrae_floor", "code": "WAVE105_ASHRAE_FLOOR_FAIL", "detail": "; ".join(r_af["errors"][:3])})
        if dora_dir_w105_spec is not None:
            r_dd = w105.verify_dora_direction_allocation(**dora_dir_w105_spec)
            metrics["wave105_dora_dir"] = r_dd
            if not r_dd["pass"]:
                blocking.append({"stage": "wave105_dora_dir", "code": "WAVE105_DORA_DIR_FAIL", "detail": "; ".join(r_dd["errors"][:3])})
        if dora_proj_w105_spec is not None:
            r_dp = w105.verify_dora_shifted_linear_projection(**dora_proj_w105_spec)
            metrics["wave105_dora_proj"] = r_dp
            if not r_dp["pass"]:
                blocking.append({"stage": "wave105_dora_proj", "code": "WAVE105_DORA_PROJ_FAIL", "detail": "; ".join(r_dp["errors"][:3])})

        # Wave 106 (v10.93): AISC 360-22 Ch.G, NFPA 92/IBC §909, MARS arXiv:2606.12935v1
        if aisc_g21_w106_spec is not None:
            r_ag1 = w106.verify_aisc360_22_g21_web_shear(**aisc_g21_w106_spec)
            metrics["wave106_aisc_g21"] = r_ag1
            if not r_ag1["pass"]:
                blocking.append({"stage": "wave106_aisc_g21", "code": "WAVE106_AISC_G21_FAIL", "detail": "; ".join(r_ag1["errors"][:3])})
        if aisc_g22_w106_spec is not None:
            r_ag2 = w106.verify_aisc360_22_g22_tfa_shear(**aisc_g22_w106_spec)
            metrics["wave106_aisc_g22"] = r_ag2
            if not r_ag2["pass"]:
                blocking.append({"stage": "wave106_aisc_g22", "code": "WAVE106_AISC_G22_FAIL", "detail": "; ".join(r_ag2["errors"][:3])})
        if nfpa92_door_w106_spec is not None:
            r_nd = w106.verify_nfpa92_door_opening_force(**nfpa92_door_w106_spec)
            metrics["wave106_nfpa92_door"] = r_nd
            if not r_nd["pass"]:
                blocking.append({"stage": "wave106_nfpa92_door", "code": "WAVE106_NFPA92_DOOR_FAIL", "detail": "; ".join(r_nd["errors"][:3])})
        if nfpa92_stack_w106_spec is not None:
            r_ns = w106.verify_nfpa92_stairwell_stack_effect(**nfpa92_stack_w106_spec)
            metrics["wave106_nfpa92_stack"] = r_ns
            if not r_ns["pass"]:
                blocking.append({"stage": "wave106_nfpa92_stack", "code": "WAVE106_NFPA92_STACK_FAIL", "detail": "; ".join(r_ns["errors"][:3])})
        if mars_cert_w106_spec is not None:
            r_mc = w106.verify_mars_certified_stopping(**mars_cert_w106_spec)
            metrics["wave106_mars_cert"] = r_mc
            if not r_mc["pass"]:
                blocking.append({"stage": "wave106_mars_cert", "code": "WAVE106_MARS_CERT_FAIL", "detail": "; ".join(r_mc["errors"][:3])})
        if mars_cal_w106_spec is not None:
            r_ml = w106.verify_mars_calibrated_contraction_ucb(**mars_cal_w106_spec)
            metrics["wave106_mars_cal"] = r_ml
            if not r_ml["pass"]:
                blocking.append({"stage": "wave106_mars_cal", "code": "WAVE106_MARS_CAL_FAIL", "detail": "; ".join(r_ml["errors"][:3])})

        # Wave 107 (v10.94): ASCE 7-22 Wind/C&C, IEEE C57.110-2018 Harmonics, Conformal Thinking arXiv:2602.03814v2
        if asce722_qz_w107_spec is not None:
            r_aq = w107.verify_asce722_velocity_pressure(**asce722_qz_w107_spec)
            metrics["wave107_asce722_qz"] = r_aq
            if not r_aq["pass"]:
                blocking.append({"stage": "wave107_asce722_qz", "code": "WAVE107_ASCE722_QZ_FAIL", "detail": "; ".join(r_aq["errors"][:3])})
        if asce722_cc_w107_spec is not None:
            r_ac = w107.verify_asce722_cc_roof_uplift(**asce722_cc_w107_spec)
            metrics["wave107_asce722_cc"] = r_ac
            if not r_ac["pass"]:
                blocking.append({"stage": "wave107_asce722_cc", "code": "WAVE107_ASCE722_CC_FAIL", "detail": "; ".join(r_ac["errors"][:3])})
        if c57110_factors_w107_spec is not None:
            r_cf7 = w107.verify_ieee_c57110_harmonic_factors(**c57110_factors_w107_spec)
            metrics["wave107_c57110_factors"] = r_cf7
            if not r_cf7["pass"]:
                blocking.append({"stage": "wave107_c57110_factors", "code": "WAVE107_C57110_FACTORS_FAIL", "detail": "; ".join(r_cf7["errors"][:3])})
        if c57110_derating_w107_spec is not None:
            r_cd7 = w107.verify_ieee_c57110_transformer_derating(**c57110_derating_w107_spec)
            metrics["wave107_c57110_derating"] = r_cd7
            if not r_cd7["pass"]:
                blocking.append({"stage": "wave107_c57110_derating", "code": "WAVE107_C57110_DERATING_FAIL", "detail": "; ".join(r_cd7["errors"][:3])})
        if ct_ucb_w107_spec is not None:
            r_cu = w107.verify_conformal_thinking_ucb_schedule(**ct_ucb_w107_spec)
            metrics["wave107_ct_ucb"] = r_cu
            if not r_cu["pass"]:
                blocking.append({"stage": "wave107_ct_ucb", "code": "WAVE107_CT_UCB_FAIL", "detail": "; ".join(r_cu["errors"][:3])})
        if ct_fpr_w107_spec is not None:
            r_fp = w107.verify_conformal_thinking_fpr_preservation(**ct_fpr_w107_spec)
            metrics["wave107_ct_fpr"] = r_fp
            if not r_fp["pass"]:
                blocking.append({"stage": "wave107_ct_fpr", "code": "WAVE107_CT_FPR_FAIL", "detail": "; ".join(r_fp["errors"][:3])})

        # Wave 108 (v10.95): ASME VIII UG-27/32, EN 16798-3 SFP/ASHRAE 90.1/Affinity, PAC-CF arXiv:2604.14345v6
        if asme8_ug27_w108_spec is not None:
            r_u27 = w108.verify_asme8_ug27_shell_thickness(**asme8_ug27_w108_spec)
            metrics["wave108_asme8_ug27"] = r_u27
            if not r_u27["pass"]:
                blocking.append({"stage": "wave108_asme8_ug27", "code": "WAVE108_ASME8_UG27_FAIL", "detail": "; ".join(r_u27["errors"][:3])})
        if asme8_ug32_w108_spec is not None:
            r_u32 = w108.verify_asme8_ug32_formed_head(**asme8_ug32_w108_spec)
            metrics["wave108_asme8_ug32"] = r_u32
            if not r_u32["pass"]:
                blocking.append({"stage": "wave108_asme8_ug32", "code": "WAVE108_ASME8_UG32_FAIL", "detail": "; ".join(r_u32["errors"][:3])})
        if en16798_sfp_w108_spec is not None:
            r_sfp = w108.verify_en16798_sfp_and_ashrae901_fan_limit(**en16798_sfp_w108_spec)
            metrics["wave108_en16798_sfp"] = r_sfp
            if not r_sfp["pass"]:
                blocking.append({"stage": "wave108_en16798_sfp", "code": "WAVE108_EN16798_SFP_FAIL", "detail": "; ".join(r_sfp["errors"][:3])})
        if fan_affinity_w108_spec is not None:
            r_fa = w108.verify_fan_affinity_laws_altitude(**fan_affinity_w108_spec)
            metrics["wave108_fan_affinity"] = r_fa
            if not r_fa["pass"]:
                blocking.append({"stage": "wave108_fan_affinity", "code": "WAVE108_FAN_AFFINITY_FAIL", "detail": "; ".join(r_fa["errors"][:3])})
        if paccf_elim_w108_spec is not None:
            r_pe = w108.verify_paccf_biased_elimination_guard(**paccf_elim_w108_spec)
            metrics["wave108_paccf_elim"] = r_pe
            if not r_pe["pass"]:
                blocking.append({"stage": "wave108_paccf_elim", "code": "WAVE108_PACCF_ELIM_FAIL", "detail": "; ".join(r_pe["errors"][:3])})
        if paccf_frontier_w108_spec is not None:
            r_pf = w108.verify_paccf_conformal_frontier_gate(**paccf_frontier_w108_spec)
            metrics["wave108_paccf_frontier"] = r_pf
            if not r_pf["pass"]:
                blocking.append({"stage": "wave108_paccf_frontier", "code": "WAVE108_PACCF_FRONTIER_FAIL", "detail": "; ".join(r_pf["errors"][:3])})

        # Wave 109 (v10.96): ACI 318-19 Ch.25 ld/ldh, NEC 2023 Art. 250.66/250.122, aGRAPA arXiv:2612.17256v1
        if aci25_straight_w109_spec is not None:
            r_a25s = w109.verify_aci318_19_straight_bar_ld_lap(**aci25_straight_w109_spec)
            metrics["wave109_aci25_straight"] = r_a25s
            if not r_a25s["pass"]:
                blocking.append({"stage": "wave109_aci25_straight", "code": "WAVE109_ACI25_STRAIGHT_FAIL", "detail": "; ".join(r_a25s["errors"][:3])})
        if aci25_hook_w109_spec is not None:
            r_a25h = w109.verify_aci318_19_hooked_bar_ldh(**aci25_hook_w109_spec)
            metrics["wave109_aci25_hook"] = r_a25h
            if not r_a25h["pass"]:
                blocking.append({"stage": "wave109_aci25_hook", "code": "WAVE109_ACI25_HOOK_FAIL", "detail": "; ".join(r_a25h["errors"][:3])})
        if nec250_egc_w109_spec is not None:
            r_egc = w109.verify_nec2023_egc_proportional_upsizing(**nec250_egc_w109_spec)
            metrics["wave109_nec250_egc"] = r_egc
            if not r_egc["pass"]:
                blocking.append({"stage": "wave109_nec250_egc", "code": "WAVE109_NEC250_EGC_FAIL", "detail": "; ".join(r_egc["errors"][:3])})
        if nec250_gec_w109_spec is not None:
            r_gec = w109.verify_nec2023_gec_sizing(**nec250_gec_w109_spec)
            metrics["wave109_nec250_gec"] = r_gec
            if not r_gec["pass"]:
                blocking.append({"stage": "wave109_nec250_gec", "code": "WAVE109_NEC250_GEC_FAIL", "detail": "; ".join(r_gec["errors"][:3])})
        if agrapa_pos_w109_spec is not None:
            r_agp = w109.verify_agrapa_eprocess_positivity_guard(**agrapa_pos_w109_spec)
            metrics["wave109_agrapa_pos"] = r_agp
            if not r_agp["pass"]:
                blocking.append({"stage": "wave109_agrapa_pos", "code": "WAVE109_AGRAPA_POS_FAIL", "detail": "; ".join(r_agp["errors"][:3])})
        if agrapa_depth_w109_spec is not None:
            r_agd = w109.verify_cost_aware_rollout_depth_allocation(**agrapa_depth_w109_spec)
            metrics["wave109_agrapa_depth"] = r_agd
            if not r_agd["pass"]:
                blocking.append({"stage": "wave109_agrapa_depth", "code": "WAVE109_AGRAPA_DEPTH_FAIL", "detail": "; ".join(r_agd["errors"][:3])})

        # Wave 110 (v10.97): ACI 318-19 §24.2.4.1 / EC2 Creep & Shrinkage, IPC Ch.11/§1108, VRR-Stop/Guard arXiv:2607.17641v1
        if aci24_defl_w110_spec is not None:
            r_a24 = w110.verify_aci318_19_long_term_deflection(**aci24_defl_w110_spec)
            metrics["wave110_aci24_defl"] = r_a24
            if not r_a24["pass"]:
                blocking.append({"stage": "wave110_aci24_defl", "code": "WAVE110_ACI24_DEFL_FAIL", "detail": "; ".join(r_a24["errors"][:3])})
        if ec2_creep_w110_spec is not None:
            r_ec2 = w110.verify_ec2_creep_shrinkage_deflection(**ec2_creep_w110_spec)
            metrics["wave110_ec2_creep"] = r_ec2
            if not r_ec2["pass"]:
                blocking.append({"stage": "wave110_ec2_creep", "code": "WAVE110_EC2_CREEP_FAIL", "detail": "; ".join(r_ec2["errors"][:3])})
        if ipc11_drain_w110_spec is not None:
            r_ipc = w110.verify_ipc_ch11_storm_drain_sizing(**ipc11_drain_w110_spec)
            metrics["wave110_ipc11_drain"] = r_ipc
            if not r_ipc["pass"]:
                blocking.append({"stage": "wave110_ipc11_drain", "code": "WAVE110_IPC11_DRAIN_FAIL", "detail": "; ".join(r_ipc["errors"][:3])})
        if ipc1108_scupper_w110_spec is not None:
            r_scp = w110.verify_ipc_1108_scupper_ponding(**ipc1108_scupper_w110_spec)
            metrics["wave110_ipc1108_scupper"] = r_scp
            if not r_scp["pass"]:
                blocking.append({"stage": "wave110_ipc1108_scupper", "code": "WAVE110_IPC1108_SCUPPER_FAIL", "detail": "; ".join(r_scp["errors"][:3])})
        if vrr_stop_w110_spec is not None:
            r_vs = w110.verify_vrr_stop_belief_gate(**vrr_stop_w110_spec)
            metrics["wave110_vrr_stop"] = r_vs
            if not r_vs["pass"]:
                blocking.append({"stage": "wave110_vrr_stop", "code": "WAVE110_VRR_STOP_FAIL", "detail": "; ".join(r_vs["errors"][:3])})
        if vrr_guard_w110_spec is not None:
            r_vg = w110.verify_vrr_guard_keep_best_margin(**vrr_guard_w110_spec)
            metrics["wave110_vrr_guard"] = r_vg
            if not r_vg["pass"]:
                blocking.append({"stage": "wave110_vrr_guard", "code": "WAVE110_VRR_GUARD_FAIL", "detail": "; ".join(r_vg["errors"][:3])})

        # Wave 111 (v10.98): EC3 Fire / UL SFRM, NFPA 72 Battery & NAC Vdrop, BP-TD arXiv:2611.04805v1
        if ec3_temp_w111_spec is not None:
            r_ec3 = w111.verify_ec3_steel_critical_temp(**ec3_temp_w111_spec)
            metrics["wave111_ec3_temp"] = r_ec3
            if not r_ec3["pass"]:
                blocking.append({"stage": "wave111_ec3_temp", "code": "WAVE111_EC3_TEMP_FAIL", "detail": "; ".join(r_ec3["errors"][:3])})
        if ul_sfrm_w111_spec is not None:
            r_sfrm = w111.verify_ul_ibc_sfrm_thickness(**ul_sfrm_w111_spec)
            metrics["wave111_ul_sfrm"] = r_sfrm
            if not r_sfrm["pass"]:
                blocking.append({"stage": "wave111_ul_sfrm", "code": "WAVE111_UL_SFRM_FAIL", "detail": "; ".join(r_sfrm["errors"][:3])})
        if nfpa72_bat_w111_spec is not None:
            r_bat = w111.verify_nfpa72_battery_sizing(**nfpa72_bat_w111_spec)
            metrics["wave111_nfpa72_bat"] = r_bat
            if not r_bat["pass"]:
                blocking.append({"stage": "wave111_nfpa72_bat", "code": "WAVE111_NFPA72_BAT_FAIL", "detail": "; ".join(r_bat["errors"][:3])})
        if nfpa72_nac_w111_spec is not None:
            r_nac = w111.verify_nfpa72_nac_voltage_drop(**nfpa72_nac_w111_spec)
            metrics["wave111_nfpa72_nac"] = r_nac
            if not r_nac["pass"]:
                blocking.append({"stage": "wave111_nfpa72_nac", "code": "WAVE111_NFPA72_NAC_FAIL", "detail": "; ".join(r_nac["errors"][:3])})
        if bptd_dec_w111_spec is not None:
            r_bdec = w111.verify_bptd_decorrelation_weights(**bptd_dec_w111_spec)
            metrics["wave111_bptd_dec"] = r_bdec
            if not r_bdec["pass"]:
                blocking.append({"stage": "wave111_bptd_dec", "code": "WAVE111_BPTD_DEC_FAIL", "detail": "; ".join(r_bdec["errors"][:3])})
        if bptd_vi_w111_spec is not None:
            r_bvi = w111.verify_bptd_tempered_vi_consensus(**bptd_vi_w111_spec)
            metrics["wave111_bptd_vi"] = r_bvi
            if not r_bvi["pass"]:
                blocking.append({"stage": "wave111_bptd_vi", "code": "WAVE111_BPTD_VI_FAIL", "detail": "; ".join(r_bvi["errors"][:3])})

        # Wave 112 (v10.99): AWC NDS C_P/C_L, Building Acoustics TL/Eyring RT60, 4/delta Bound arXiv:2512.02080v3
        if nds_col_w112_spec is not None:
            r_nc = w112.verify_nds_timber_column_cp(**nds_col_w112_spec)
            metrics["wave112_nds_col"] = r_nc
            if not r_nc["pass"]:
                blocking.append({"stage": "wave112_nds_col", "code": "WAVE112_NDS_COL_FAIL", "detail": "; ".join(r_nc["errors"][:3])})
        if nds_beam_w112_spec is not None:
            r_nb = w112.verify_nds_timber_beam_cl(**nds_beam_w112_spec)
            metrics["wave112_nds_beam"] = r_nb
            if not r_nb["pass"]:
                blocking.append({"stage": "wave112_nds_beam", "code": "WAVE112_NDS_BEAM_FAIL", "detail": "; ".join(r_nb["errors"][:3])})
        if acoustics_tl_w112_spec is not None:
            r_atl = w112.verify_composite_wall_tl_and_spl(**acoustics_tl_w112_spec)
            metrics["wave112_acoustics_tl"] = r_atl
            if not r_atl["pass"]:
                blocking.append({"stage": "wave112_acoustics_tl", "code": "WAVE112_ACOUSTICS_TL_FAIL", "detail": "; ".join(r_atl["errors"][:3])})
        if acoustics_rt60_w112_spec is not None:
            r_art = w112.verify_sabine_eyring_rt60(**acoustics_rt60_w112_spec)
            metrics["wave112_acoustics_rt60"] = r_art
            if not r_art["pass"]:
                blocking.append({"stage": "wave112_acoustics_rt60", "code": "WAVE112_ACOUSTICS_RT60_FAIL", "detail": "; ".join(r_art["errors"][:3])})
        if fourdelta_budget_w112_spec is not None:
            r_4b = w112.verify_4delta_stage_budget_guard(**fourdelta_budget_w112_spec)
            metrics["wave112_4delta_budget"] = r_4b
            if not r_4b["pass"]:
                blocking.append({"stage": "wave112_4delta_budget", "code": "WAVE112_4DELTA_BUDGET_FAIL", "detail": "; ".join(r_4b["errors"][:3])})
        if fourdelta_timeout_w112_spec is not None:
            r_4t = w112.verify_4delta_exact_negbin_timeout(**fourdelta_timeout_w112_spec)
            metrics["wave112_4delta_timeout"] = r_4t
            if not r_4t["pass"]:
                blocking.append({"stage": "wave112_4delta_timeout", "code": "WAVE112_4DELTA_TIMEOUT_FAIL", "detail": "; ".join(r_4t["errors"][:3])})
        # Wave 113 (v10.100): ACI 318-19 Ch.17 Anchors, ASHRAE Ch.21 Ducts/Altitude/Regain, Certified Self-Consistency arXiv:2510.17472v2
        if aci17_breakout_w113_spec is not None:
            r_a17b = w113.verify_aci17_concrete_breakout(**aci17_breakout_w113_spec)
            metrics["wave113_aci17_breakout"] = r_a17b
            if not r_a17b["passed"]:
                blocking.append({"stage": "wave113_aci17_breakout", "code": "WAVE113_ACI17_BREAKOUT_FAIL", "detail": "; ".join(r_a17b["errors"][:3])})
        if aci17_pryout_w113_spec is not None:
            r_a17p = w113.verify_aci17_pryout_interaction(**aci17_pryout_w113_spec)
            metrics["wave113_aci17_pryout"] = r_a17p
            if not r_a17p["passed"]:
                blocking.append({"stage": "wave113_aci17_pryout", "code": "WAVE113_ACI17_PRYOUT_FAIL", "detail": "; ".join(r_a17p["errors"][:3])})
        if ashrae21_huebscher_w113_spec is not None:
            r_h21 = w113.verify_ashrae21_huebscher_friction(**ashrae21_huebscher_w113_spec)
            metrics["wave113_ashrae21_huebscher"] = r_h21
            if not r_h21["passed"]:
                blocking.append({"stage": "wave113_ashrae21_huebscher", "code": "WAVE113_ASHRAE21_HUEBSCHER_FAIL", "detail": "; ".join(r_h21["errors"][:3])})
        if ashrae21_altitude_w113_spec is not None:
            r_alt21 = w113.verify_ashrae21_altitude_fitting_regain(**ashrae21_altitude_w113_spec)
            metrics["wave113_ashrae21_altitude"] = r_alt21
            if not r_alt21["passed"]:
                blocking.append({"stage": "wave113_ashrae21_altitude", "code": "WAVE113_ASHRAE21_ALTITUDE_FAIL", "detail": "; ".join(r_alt21["errors"][:3])})
        if csc_budget_w113_spec is not None:
            r_cscb = w113.verify_csc_majority_budget(**csc_budget_w113_spec)
            metrics["wave113_csc_budget"] = r_cscb
            if not r_cscb["passed"]:
                blocking.append({"stage": "wave113_csc_budget", "code": "WAVE113_CSC_BUDGET_FAIL", "detail": "; ".join(r_cscb["errors"][:3])})
        if csc_snr_w113_spec is not None:
            r_cscs = w113.verify_csc_margin_snr_consensus(**csc_snr_w113_spec)
            metrics["wave113_csc_snr"] = r_cscs
            if not r_cscs["passed"]:
                blocking.append({"stage": "wave113_csc_snr", "code": "WAVE113_CSC_SNR_FAIL", "detail": "; ".join(r_cscs["errors"][:3])})
        # Wave 114 (v10.101): AISC 360-22 Ch.J Bolts/Welds, IEC 60909-0 K_T/i_p, ToolChain-CRC arXiv:2606.18467v1
        if aiscJ_bolt_w114_spec is not None:
            r_ajb = w114.verify_aiscJ_bolt_interaction_slip(**aiscJ_bolt_w114_spec)
            metrics["wave114_aiscJ_bolt"] = r_ajb
            if not r_ajb["passed"]:
                blocking.append({"stage": "wave114_aiscJ_bolt", "code": "WAVE114_AISCJ_BOLT_FAIL", "detail": "; ".join(r_ajb["errors"][:3])})
        if aiscJ_weld_w114_spec is not None:
            r_ajw = w114.verify_aiscJ_fillet_weld_directional(**aiscJ_weld_w114_spec)
            metrics["wave114_aiscJ_weld"] = r_ajw
            if not r_ajw["passed"]:
                blocking.append({"stage": "wave114_aiscJ_weld", "code": "WAVE114_AISCJ_WELD_FAIL", "detail": "; ".join(r_ajw["errors"][:3])})
        if iec60909_tx_w114_spec is not None:
            r_ietx = w114.verify_iec60909_transformer_ik(**iec60909_tx_w114_spec)
            metrics["wave114_iec60909_tx"] = r_ietx
            if not r_ietx["passed"]:
                blocking.append({"stage": "wave114_iec60909_tx", "code": "WAVE114_IEC60909_TX_FAIL", "detail": "; ".join(r_ietx["errors"][:3])})
        if iec60909_peak_w114_spec is not None:
            r_iepk = w114.verify_iec60909_peak_ip_force(**iec60909_peak_w114_spec)
            metrics["wave114_iec60909_peak"] = r_iepk
            if not r_iepk["passed"]:
                blocking.append({"stage": "wave114_iec60909_peak", "code": "WAVE114_IEC60909_PEAK_FAIL", "detail": "; ".join(r_iepk["errors"][:3])})
        if toolchain_noisyor_w114_spec is not None:
            r_tcn = w114.verify_toolchain_crc_noisy_or(**toolchain_noisyor_w114_spec)
            metrics["wave114_toolchain_noisyor"] = r_tcn
            if not r_tcn["passed"]:
                blocking.append({"stage": "wave114_toolchain_noisyor", "code": "WAVE114_TOOLCHAIN_NOISYOR_FAIL", "detail": "; ".join(r_tcn["errors"][:3])})
        if toolchain_drift_w114_spec is not None:
            r_tcd = w114.verify_toolchain_crc_drift_margin(**toolchain_drift_w114_spec)
            metrics["wave114_toolchain_drift"] = r_tcd
            if not r_tcd["passed"]:
                blocking.append({"stage": "wave114_toolchain_drift", "code": "WAVE114_TOOLCHAIN_DRIFT_FAIL", "detail": "; ".join(r_tcd["errors"][:3])})
        # Wave 115 (v10.102): ASCE 7-22 Ch.12 ELF/Drift, NFPA 13 Hazen-Williams/K-Factor, EvidenceTree arXiv:2612.02770v1
        if asce7_elf_w115_spec is not None:
            r_a7e = w115.verify_asce7_elf_base_shear_cvx(**asce7_elf_w115_spec)
            metrics["wave115_asce7_elf"] = r_a7e
            if not r_a7e["passed"]:
                blocking.append({"stage": "wave115_asce7_elf", "code": "WAVE115_ASCE7_ELF_FAIL", "detail": "; ".join(r_a7e["errors"][:3])})
        if asce7_drift_w115_spec is not None:
            r_a7d = w115.verify_asce7_torsion_ax_drift(**asce7_drift_w115_spec)
            metrics["wave115_asce7_drift"] = r_a7d
            if not r_a7d["passed"]:
                blocking.append({"stage": "wave115_asce7_drift", "code": "WAVE115_ASCE7_DRIFT_FAIL", "detail": "; ".join(r_a7d["errors"][:3])})
        if nfpa13_pipe_w115_spec is not None:
            r_n13p = w115.verify_nfpa13_hazen_williams_pipe(**nfpa13_pipe_w115_spec)
            metrics["wave115_nfpa13_pipe"] = r_n13p
            if not r_n13p["passed"]:
                blocking.append({"stage": "wave115_nfpa13_pipe", "code": "WAVE115_NFPA13_PIPE_FAIL", "detail": "; ".join(r_n13p["errors"][:3])})
        if nfpa13_kfactor_w115_spec is not None:
            r_n13k = w115.verify_nfpa13_sprinkler_kfactor_demand(**nfpa13_kfactor_w115_spec)
            metrics["wave115_nfpa13_kfactor"] = r_n13k
            if not r_n13k["passed"]:
                blocking.append({"stage": "wave115_nfpa13_kfactor", "code": "WAVE115_NFPA13_KFACTOR_FAIL", "detail": "; ".join(r_n13k["errors"][:3])})
        if evidencetree_elond_w115_spec is not None:
            r_ete = w115.verify_evidencetree_async_elond(**evidencetree_elond_w115_spec)
            metrics["wave115_evidencetree_elond"] = r_ete
            if not r_ete["passed"]:
                blocking.append({"stage": "wave115_evidencetree_elond", "code": "WAVE115_EVIDENCETREE_ELOND_FAIL", "detail": "; ".join(r_ete["errors"][:3])})
        if evidencetree_ledger_w115_spec is not None:
            r_etl = w115.verify_evidencetree_terminal_ledger(**evidencetree_ledger_w115_spec)
            metrics["wave115_evidencetree_ledger"] = r_etl
            if not r_etl["passed"]:
                blocking.append({"stage": "wave115_evidencetree_ledger", "code": "WAVE115_EVIDENCETREE_LEDGER_FAIL", "detail": "; ".join(r_etl["errors"][:3])})
        "WAVE116_GEOTECH_BEARING_FAIL", "WAVE116_GEOTECH_CONSOL_FAIL",
        "WAVE116_ISO6946_UVALUE_FAIL", "WAVE116_ISO13788_MOLD_FAIL",
        "WAVE116_CAPS_COST_FAIL", "WAVE116_CAPS_STAGEC_FAIL",
        if geotech_bearing_w116_spec is not None:
            r_gtb = w116.verify_shallow_foundation_bearing_capacity(**geotech_bearing_w116_spec)
            metrics["wave116_geotech_bearing"] = r_gtb
            if not r_gtb["passed"]:
                blocking.append({"stage": "wave116_geotech_bearing", "code": "WAVE116_GEOTECH_BEARING_FAIL", "detail": "; ".join(r_gtb["errors"][:3])})
        if geotech_consol_w116_spec is not None:
            r_gtc = w116.verify_consolidation_settlement(**geotech_consol_w116_spec)
            metrics["wave116_geotech_consol"] = r_gtc
            if not r_gtc["passed"]:
                blocking.append({"stage": "wave116_geotech_consol", "code": "WAVE116_GEOTECH_CONSOL_FAIL", "detail": "; ".join(r_gtc["errors"][:3])})
        if iso6946_uvalue_w116_spec is not None:
            r_i69 = w116.verify_iso6946_thermal_uvalue(**iso6946_uvalue_w116_spec)
            metrics["wave116_iso6946_uvalue"] = r_i69
            if not r_i69["passed"]:
                blocking.append({"stage": "wave116_iso6946_uvalue", "code": "WAVE116_ISO6946_UVALUE_FAIL", "detail": "; ".join(r_i69["errors"][:3])})
        if iso13788_mold_w116_spec is not None:
            r_i13 = w116.verify_iso13788_condensation_mold(**iso13788_mold_w116_spec)
            metrics["wave116_iso13788_mold"] = r_i13
            if not r_i13["passed"]:
                blocking.append({"stage": "wave116_iso13788_mold", "code": "WAVE116_ISO13788_MOLD_FAIL", "detail": "; ".join(r_i13["errors"][:3])})
        if caps_cost_w116_spec is not None:
            r_cc = w116.verify_caps_cost_budget(**caps_cost_w116_spec)
            metrics["wave116_caps_cost"] = r_cc
            if not r_cc["passed"]:
                blocking.append({"stage": "wave116_caps_cost", "code": "WAVE116_CAPS_COST_FAIL", "detail": "; ".join(r_cc["errors"][:3])})
        if caps_stagec_w116_spec is not None:
            r_cs = w116.verify_caps_stage_c_and_rescue(**caps_stagec_w116_spec)
            metrics["wave116_caps_stagec"] = r_cs
            if not r_cs["passed"]:
                blocking.append({"stage": "wave116_caps_stagec", "code": "WAVE116_CAPS_STAGEC_FAIL", "detail": "; ".join(r_cs["errors"][:3])})
        "WAVE117_HYDRAULICS_JUMP_FAIL", "WAVE117_MUSKINGUM_FAIL",
        "WAVE117_LIGHTING_LUMEN_FAIL", "WAVE117_POINT_COS3_FAIL",
        "WAVE117_PETS_GREEDY_FAIL", "WAVE117_PETS_KL_FAIL",
        if hydraulics_jump_w117_spec is not None:
            r_hj = w117.verify_open_channel_manning_jump(**hydraulics_jump_w117_spec)
            metrics["wave117_hydraulics_jump"] = r_hj
            if not r_hj["passed"]:
                blocking.append({"stage": "wave117_hydraulics_jump", "code": "WAVE117_HYDRAULICS_JUMP_FAIL", "detail": "; ".join(r_hj["errors"][:3])})
        if muskingum_w117_spec is not None:
            r_mk = w117.verify_muskingum_flood_routing(**muskingum_w117_spec)
            metrics["wave117_muskingum"] = r_mk
            if not r_mk["passed"]:
                blocking.append({"stage": "wave117_muskingum", "code": "WAVE117_MUSKINGUM_FAIL", "detail": "; ".join(r_mk["errors"][:3])})
        if lighting_lumen_w117_spec is not None:
            r_ll = w117.verify_lighting_lumen_method_lpd(**lighting_lumen_w117_spec)
            metrics["wave117_lighting_lumen"] = r_ll
            if not r_ll["passed"]:
                blocking.append({"stage": "wave117_lighting_lumen", "code": "WAVE117_LIGHTING_LUMEN_FAIL", "detail": "; ".join(r_ll["errors"][:3])})
        if point_cos3_w117_spec is not None:
            r_pc = w117.verify_point_illuminance_cos3(**point_cos3_w117_spec)
            metrics["wave117_point_cos3"] = r_pc
            if not r_pc["passed"]:
                blocking.append({"stage": "wave117_point_cos3", "code": "WAVE117_POINT_COS3_FAIL", "detail": "; ".join(r_pc["errors"][:3])})
        if pets_greedy_w117_spec is not None:
            r_pg = w117.verify_pets_parity_greedy_allocation(**pets_greedy_w117_spec)
            metrics["wave117_pets_greedy"] = r_pg
            if not r_pg["passed"]:
                blocking.append({"stage": "wave117_pets_greedy", "code": "WAVE117_PETS_GREEDY_FAIL", "detail": "; ".join(r_pg["errors"][:3])})
        if pets_kl_w117_spec is not None:
            r_pk = w117.verify_pets_betabinom_kl_ratio(**pets_kl_w117_spec)
            metrics["wave117_pets_kl"] = r_pk
            if not r_pk["passed"]:
                blocking.append({"stage": "wave117_pets_kl", "code": "WAVE117_PETS_KL_FAIL", "detail": "; ".join(r_pk["errors"][:3])})
        if aashto_ssd_w118_spec is not None:
            r_as = w118.verify_aashto_ssd_horizontal_curve(**aashto_ssd_w118_spec)
            metrics["wave118_aashto_ssd"] = r_as
            if not r_as["passed"]:
                blocking.append({"stage": "wave118_aashto_ssd", "code": "WAVE118_AASHTO_SSD_FAIL", "detail": "; ".join(r_as["errors"][:3])})
        if aashto_vert_w118_spec is not None:
            r_av = w118.verify_aashto_vertical_curve(**aashto_vert_w118_spec)
            metrics["wave118_aashto_vert"] = r_av
            if not r_av["passed"]:
                blocking.append({"stage": "wave118_aashto_vert", "code": "WAVE118_AASHTO_VERT_FAIL", "detail": "; ".join(r_av["errors"][:3])})
        if water_settling_w118_spec is not None:
            r_ws = w118.verify_stokes_clarifier_settling(**water_settling_w118_spec)
            metrics["wave118_water_settling"] = r_ws
            if not r_ws["passed"]:
                blocking.append({"stage": "wave118_water_settling", "code": "WAVE118_WATER_SETTLING_FAIL", "detail": "; ".join(r_ws["errors"][:3])})
        if epa_ct_w118_spec is not None:
            r_ec = w118.verify_epa_disinfection_ct_chick_watson(**epa_ct_w118_spec)
            metrics["wave118_epa_ct"] = r_ec
            if not r_ec["passed"]:
                blocking.append({"stage": "wave118_epa_ct", "code": "WAVE118_EPA_CT_FAIL", "detail": "; ".join(r_ec["errors"][:3])})
        if csc_margin_w118_spec is not None:
            r_cm = w118.verify_csc_margin_robustness(**csc_margin_w118_spec)
            metrics["wave118_csc_margin"] = r_cm
            if not r_cm["passed"]:
                blocking.append({"stage": "wave118_csc_margin", "code": "WAVE118_CSC_MARGIN_FAIL", "detail": "; ".join(r_cm["errors"][:3])})
        if csc_policy_w118_spec is not None:
            r_cp = w118.verify_csc_conformal_action_policy(**csc_policy_w118_spec)
            metrics["wave118_csc_policy"] = r_cp
            if not r_cp["passed"]:
                blocking.append({"stage": "wave118_csc_policy", "code": "WAVE118_CSC_POLICY_FAIL", "detail": "; ".join(r_cp["errors"][:3])})
        if elevator_uppeak_w119_spec is not None:
            r_eu = w119.verify_elevator_uppeak_traffic(**elevator_uppeak_w119_spec)
            metrics["wave119_elevator_uppeak"] = r_eu
            if not r_eu["passed"]:
                blocking.append({"stage": "wave119_elevator_uppeak", "code": "WAVE119_ELEVATOR_UPPEAK_FAIL", "detail": "; ".join(r_eu["errors"][:3])})
        if elevator_sh_w119_spec is not None:
            r_es = w119.verify_elevator_stops_reversal_sensitivity(**elevator_sh_w119_spec)
            metrics["wave119_elevator_sh"] = r_es
            if not r_es["passed"]:
                blocking.append({"stage": "wave119_elevator_sh", "code": "WAVE119_ELEVATOR_SH_FAIL", "detail": "; ".join(r_es["errors"][:3])})
        if nfpa54_lp_w119_spec is not None:
            r_gl = w119.verify_nfpa54_low_pressure_gas(**nfpa54_lp_w119_spec)
            metrics["wave119_nfpa54_lp"] = r_gl
            if not r_gl["passed"]:
                blocking.append({"stage": "wave119_nfpa54_lp", "code": "WAVE119_NFPA54_LP_FAIL", "detail": "; ".join(r_gl["errors"][:3])})
        if nfpa54_hp_w119_spec is not None:
            r_gh = w119.verify_nfpa54_high_pressure_gas(**nfpa54_hp_w119_spec)
            metrics["wave119_nfpa54_hp"] = r_gh
            if not r_gh["passed"]:
                blocking.append({"stage": "wave119_nfpa54_hp", "code": "WAVE119_NFPA54_HP_FAIL", "detail": "; ".join(r_gh["errors"][:3])})
        if rcpac_eq6_w119_spec is not None:
            r_re = w119.verify_rcpac_sample_and_margin(**rcpac_eq6_w119_spec)
            metrics["wave119_rcpac_eq6"] = r_re
            if not r_re["passed"]:
                blocking.append({"stage": "wave119_rcpac_eq6", "code": "WAVE119_RCPAC_EQ6_FAIL", "detail": "; ".join(r_re["errors"][:3])})
        if rcpac_thm2_w119_spec is not None:
            r_rt = w119.verify_rcpac_threshold_and_usage_gap(**rcpac_thm2_w119_spec)
            metrics["wave119_rcpac_thm2"] = r_rt
            if not r_rt["passed"]:
                blocking.append({"stage": "wave119_rcpac_thm2", "code": "WAVE119_RCPAC_THM2_FAIL", "detail": "; ".join(r_rt["errors"][:3])})
        if iso10211_frsi_w120_spec is not None:
            r_if = w120.verify_iso10211_ueff_and_frsi(**iso10211_frsi_w120_spec)
            metrics["wave120_iso10211_frsi"] = r_if
            if not r_if["passed"]:
                blocking.append({"stage": "wave120_iso10211_frsi", "code": "WAVE120_ISO10211_FRSI_FAIL", "detail": "; ".join(r_if["errors"][:3])})
        if iso13788_glaser_w120_spec is not None:
            r_ig = w120.verify_iso13788_glaser_monthly(**iso13788_glaser_w120_spec)
            metrics["wave120_iso13788_glaser"] = r_ig
            if not r_ig["passed"]:
                blocking.append({"stage": "wave120_iso13788_glaser", "code": "WAVE120_ISO13788_GLASER_FAIL", "detail": "; ".join(r_ig["errors"][:3])})
        if weir_villemonte_w120_spec is not None:
            r_wv = w120.verify_weir_francis_villemonte(**weir_villemonte_w120_spec)
            metrics["wave120_weir_villemonte"] = r_wv
            if not r_wv["passed"]:
                blocking.append({"stage": "wave120_weir_villemonte", "code": "WAVE120_WEIR_VILLEMONTE_FAIL", "detail": "; ".join(r_wv["errors"][:3])})
        if modified_puls_w120_spec is not None:
            r_mp = w120.verify_modified_puls_routing(**modified_puls_w120_spec)
            metrics["wave120_modified_puls"] = r_mp
            if not r_mp["passed"]:
                blocking.append({"stage": "wave120_modified_puls", "code": "WAVE120_MODIFIED_PULS_FAIL", "detail": "; ".join(r_mp["errors"][:3])})
        if rltt_kl_w120_spec is not None:
            r_rk = w120.verify_rltt_kl_robust_target(**rltt_kl_w120_spec)
            metrics["wave120_rltt_kl"] = r_rk
            if not r_rk["passed"]:
                blocking.append({"stage": "wave120_rltt_kl", "code": "WAVE120_RLTT_KL_FAIL", "detail": "; ".join(r_rk["errors"][:3])})
        if rltt_hb_w120_spec is not None:
            r_rh = w120.verify_rltt_hoeffding_bentkus_fwer(**rltt_hb_w120_spec)
            metrics["wave120_rltt_hb"] = r_rh
            if not r_rh["passed"]:
                blocking.append({"stage": "wave120_rltt_hb", "code": "WAVE120_RLTT_HB_FAIL", "detail": "; ".join(r_rh["errors"][:3])})
        if pv_string_w121_spec is not None:
            r_ps = w121.verify_nec690_pv_string_sizing(**pv_string_w121_spec)
            metrics["wave121_pv_string"] = r_ps
            if not r_ps["passed"]:
                blocking.append({"stage": "wave121_pv_string", "code": "WAVE121_PV_STRING_FAIL", "detail": "; ".join(r_ps["errors"][:3])})
        if pv_vdrop_w121_spec is not None:
            r_pv = w121.verify_nec690_current_ocpd_and_dc_vdrop(**pv_vdrop_w121_spec)
            metrics["wave121_pv_vdrop"] = r_pv
            if not r_pv["passed"]:
                blocking.append({"stage": "wave121_pv_vdrop", "code": "WAVE121_PV_VDROP_FAIL", "detail": "; ".join(r_pv["errors"][:3])})
        if ergun_bed_w121_spec is not None:
            r_eb = w121.verify_ergun_clean_bed_headloss(**ergun_bed_w121_spec)
            metrics["wave121_ergun_bed"] = r_eb
            if not r_eb["passed"]:
                blocking.append({"stage": "wave121_ergun_bed", "code": "WAVE121_ERGUN_BED_FAIL", "detail": "; ".join(r_eb["errors"][:3])})
        if backwash_rz_w121_spec is not None:
            r_bw = w121.verify_filter_backwash_fluidization_rz(**backwash_rz_w121_spec)
            metrics["wave121_backwash_rz"] = r_bw
            if not r_bw["passed"]:
                blocking.append({"stage": "wave121_backwash_rz", "code": "WAVE121_BACKWASH_RZ_FAIL", "detail": "; ".join(r_bw["errors"][:3])})
        if twollm_llr_w121_spec is not None:
            r_2l = w121.verify_2llm_asymmetric_llr_stopping(**twollm_llr_w121_spec)
            metrics["wave121_2llm_llr"] = r_2l
            if not r_2l["passed"]:
                blocking.append({"stage": "wave121_2llm_llr", "code": "WAVE121_2LLM_LLR_FAIL", "detail": "; ".join(r_2l["errors"][:3])})
        if twollm_route_w121_spec is not None:
            r_2r = w121.verify_2llm_specialist_routing(**twollm_route_w121_spec)
            metrics["wave121_2llm_route"] = r_2r
            if not r_2r["passed"]:
                blocking.append({"stage": "wave121_2llm_route", "code": "WAVE121_2LLM_ROUTE_FAIL", "detail": "; ".join(r_2r["errors"][:3])})
        # Wave 122 (v10.109): ACI 318-19 Prestress, CAGI/Crane Gas Pipe Flow, G-CARB arXiv:2610.05563v1
        if prestress_friction_w122_spec is not None:
            r_pf122 = w122.verify_prestress_friction_elastic_shortening(**prestress_friction_w122_spec)
            metrics["wave122_prestress_friction"] = r_pf122
            if not r_pf122["ok"]:
                blocking.append({"stage": "wave122_prestress_friction", "code": "WAVE122_PRESTRESS_FRICTION_FAIL", "detail": "; ".join(r_pf122["errors"][:3])})
        if prestress_fiber_w122_spec is not None:
            r_fb122 = w122.verify_prestress_fiber_stresses_aci318(**prestress_fiber_w122_spec)
            metrics["wave122_prestress_fiber"] = r_fb122
            if not r_fb122["ok"]:
                blocking.append({"stage": "wave122_prestress_fiber", "code": "WAVE122_PRESTRESS_FIBER_FAIL", "detail": "; ".join(r_fb122["errors"][:3])})
        if scfm_acfm_air_w122_spec is not None:
            r_sa122 = w122.verify_scfm_acfm_compressed_air_dp(**scfm_acfm_air_w122_spec)
            metrics["wave122_scfm_acfm_air"] = r_sa122
            if not r_sa122["ok"]:
                blocking.append({"stage": "wave122_scfm_acfm_air", "code": "WAVE122_SCFM_ACFM_AIR_FAIL", "detail": "; ".join(r_sa122["errors"][:3])})
        if isothermal_gas_w122_spec is not None:
            r_ig122 = w122.verify_isothermal_compressible_weymouth_gas(**isothermal_gas_w122_spec)
            metrics["wave122_isothermal_gas"] = r_ig122
            if not r_ig122["ok"]:
                blocking.append({"stage": "wave122_isothermal_gas", "code": "WAVE122_ISOTHERMAL_GAS_FAIL", "detail": "; ".join(r_ig122["errors"][:3])})
        if gcarb_cal_w122_spec is not None:
            r_gc122 = w122.verify_gcarb_stopped_prefix_calibration(**gcarb_cal_w122_spec)
            metrics["wave122_gcarb_cal"] = r_gc122
            if not r_gc122["ok"]:
                blocking.append({"stage": "wave122_gcarb_cal", "code": "WAVE122_GCARB_CAL_FAIL", "detail": "; ".join(r_gc122["errors"][:3])})
        if gcarb_obs_w122_spec is not None:
            r_go122 = w122.verify_gcarb_episode_obstructions(**gcarb_obs_w122_spec)
            metrics["wave122_gcarb_obs"] = r_go122
            if not r_go122["ok"]:
                blocking.append({"stage": "wave122_gcarb_obs", "code": "WAVE122_GCARB_OBS_FAIL", "detail": "; ".join(r_go122["errors"][:3])})
        # Wave 123 (v10.110): USACE/EC7 Slope & Piping, IEC 60949 & IEEE 519-2022, BB-EDGE arXiv:2609.32248v1
        if slope_bishop_w123_spec is not None:
            r_sb123 = w123.verify_geotech_slope_bishop(**slope_bishop_w123_spec)
            metrics["wave123_slope_bishop"] = r_sb123
            if not r_sb123["ok"]:
                blocking.append({"stage": "wave123_slope_bishop", "code": "WAVE123_SLOPE_BISHOP_FAIL", "detail": "; ".join(r_sb123["errors"][:3])})
        if terzaghi_piping_w123_spec is not None:
            r_tp123 = w123.verify_terzaghi_piping_uplift(**terzaghi_piping_w123_spec)
            metrics["wave123_piping_terzaghi"] = r_tp123
            if not r_tp123["ok"]:
                blocking.append({"stage": "wave123_piping_terzaghi", "code": "WAVE123_PIPING_TERZAGHI_FAIL", "detail": "; ".join(r_tp123["errors"][:3])})
        if iec60949_cable_w123_spec is not None:
            r_ic123 = w123.verify_iec60949_adiabatic_cable(**iec60949_cable_w123_spec)
            metrics["wave123_iec60949_cable"] = r_ic123
            if not r_ic123["ok"]:
                blocking.append({"stage": "wave123_iec60949_cable", "code": "WAVE123_IEC60949_CABLE_FAIL", "detail": "; ".join(r_ic123["errors"][:3])})
        if ieee519_harmonics_w123_spec is not None:
            r_ih123 = w123.verify_ieee519_2022_harmonics(**ieee519_harmonics_w123_spec)
            metrics["wave123_ieee519_harmonics"] = r_ih123
            if not r_ih123["ok"]:
                blocking.append({"stage": "wave123_ieee519_harmonics", "code": "WAVE123_IEEE519_HARMONICS_FAIL", "detail": "; ".join(r_ih123["errors"][:3])})
        if bbedge_eproc_w123_spec is not None:
            r_be123 = w123.verify_bbedge_block_eprocess(**bbedge_eproc_w123_spec)
            metrics["wave123_bbedge_eproc"] = r_be123
            if not r_be123["ok"]:
                blocking.append({"stage": "wave123_bbedge_eproc", "code": "WAVE123_BBEDGE_EPROC_FAIL", "detail": "; ".join(r_be123["errors"][:3])})
        if bbedge_eholm_w123_spec is not None:
            r_bh123 = w123.verify_bbedge_eholm_dag(**bbedge_eholm_w123_spec)
            metrics["wave123_bbedge_eholm"] = r_bh123
            if not r_bh123["ok"]:
                blocking.append({"stage": "wave123_bbedge_eholm", "code": "WAVE123_BBEDGE_EHOLM_FAIL", "detail": "; ".join(r_bh123["errors"][:3])})
        # Wave 124 (v10.111): TEMA/CTI HX & Cooling Tower, AASHTO/EC3 Fatigue, BMA-GAI arXiv:2609.34322v1
        if hx_ntu_ft_w124_spec is not None:
            r_hx124 = w124.verify_heat_exchanger_ntu_ft(**hx_ntu_ft_w124_spec)
            metrics["wave124_hx_ntu_ft"] = r_hx124
            if not r_hx124["ok"]:
                blocking.append({"stage": "wave124_hx_ntu_ft", "code": "WAVE124_HX_NTU_FT_FAIL", "detail": "; ".join(r_hx124["errors"][:3])})
        if ct_coc_w124_spec is not None:
            r_ct124 = w124.verify_cooling_tower_coc_balance(**ct_coc_w124_spec)
            metrics["wave124_ct_coc"] = r_ct124
            if not r_ct124["ok"]:
                blocking.append({"stage": "wave124_ct_coc", "code": "WAVE124_CT_COC_FAIL", "detail": "; ".join(r_ct124["errors"][:3])})
        if aashto_fatigue_w124_spec is not None:
            r_af124 = w124.verify_aashto_lrfd_fatigue(**aashto_fatigue_w124_spec)
            metrics["wave124_aashto_fatigue"] = r_af124
            if not r_af124["ok"]:
                blocking.append({"stage": "wave124_aashto_fatigue", "code": "WAVE124_AASHTO_FATIGUE_FAIL", "detail": "; ".join(r_af124["errors"][:3])})
        if ec3_miner_w124_spec is not None:
            r_em124 = w124.verify_ec3_palmgren_miner_fatigue(**ec3_miner_w124_spec)
            metrics["wave124_ec3_miner"] = r_em124
            if not r_em124["ok"]:
                blocking.append({"stage": "wave124_ec3_miner", "code": "WAVE124_EC3_MINER_FAIL", "detail": "; ".join(r_em124["errors"][:3])})
        if bmagai_prune_w124_spec is not None:
            r_bp124 = w124.verify_bmagai_conjunctive_pruning(**bmagai_prune_w124_spec)
            metrics["wave124_bmagai_prune"] = r_bp124
            if not r_bp124["ok"]:
                blocking.append({"stage": "wave124_bmagai_prune", "code": "WAVE124_BMAGAI_PRUNE_FAIL", "detail": "; ".join(r_bp124["errors"][:3])})
        if bmagai_budget_w124_spec is not None:
            r_bb124 = w124.verify_bmagai_budget_coverage(**bmagai_budget_w124_spec)
            metrics["wave124_bmagai_budget"] = r_bb124
            if not r_bb124["ok"]:
                blocking.append({"stage": "wave124_bmagai_budget", "code": "WAVE124_BMAGAI_BUDGET_FAIL", "detail": "; ".join(r_bb124["errors"][:3])})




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
        psychro_w72_spec=dict(
            vol_flow_m3s=5.0, t1_c=35.0, rh1_frac=0.50, t2_c=13.0, rh2_frac=0.95,
            altitude_m=1609.34, claimed_q_tot_kw=290.0,
        ),
        aashto_w72_spec=dict(
            v_kmh=100.0, grade_frac=-0.04, a_percent=6.0, e_max_percent=6.0, f_max=0.12,
            claimed_ssd_m=175.0,
        ),
        spline_w72_spec=dict(
            mode="spline", xs=[0, 1, 2], ys=[0, 1, 4], claimed_moments=[0, "2.9", 0],
        ),
        rite_w72_spec=dict(
            pinned={"cooling_coil_kw": {"value": 230.534, "unit": "kW"}},
            final_claims={"cooling_coil_kw": 290.0},
        ),
        mep_w73_spec=dict(
            waypoints=[(0.0, 0.0, 2.0), (5.0, 0.0, 1.5), (10.0, 0.0, 2.0)],
            obstacles=[(4.0, -1.0, 0.0, 6.0, 1.0, 3.0)],
            pipe_radius=0.1, min_clearance=0.05, forbid_u_bend=True,
        ),
        les_w73_spec=dict(
            k_res=0.70, k_sgs=0.30, nu=1.5e-5, nu_t=1.2e-4, nu_num=4.0e-4,
            y_plus_max=2.4, wall_mode="WRLES",
        ),
        lvcable_w73_spec=dict(
            i_non_cont_a=0.0, i_cont_a=200.0, ampacity_90c_a=290.0, ampacity_75c_terminal_a=255.0,
            f_ambient=0.91, f_bundling=1.0, v_system_v=480.0, length_oneway_kft=0.2,
            r_ohm_per_kft=0.062, x_ohm_per_kft=0.051, power_factor=0.85, phases=3,
            claimed_vd_pct=0.50,
        ),
        governor_w73_spec=dict(
            max_compactions_no_progress=1,
            events=[{"type": "compaction"}, {"type": "compaction"}],
        ),
        shoring_roof_w74_spec=dict(
            soil_type="soft_clay", gamma_kpm3=18.0, excavation_h_m=6.0, su_kpa=40.0,
            deck_connection="weld", claimed_phi_d=0.70, filled_deck_bare_share=0.35,
        ),
        mv_cable_w74_spec=dict(
            theta_c_c=90.0, theta_amb_c=20.0, r20_dc_ohm_per_m=0.000124,
            t1=0.45, t2=0.0, t3=0.12, t4=1.20, n_cores=1, lambda1=0.05, w_d_w_per_m=0.4,
            claimed_ampacity_a=720.0,
        ),
        aace_w74_spec=dict(
            line_items=[{"qty": 100, "unit_rate": 50.0}, {"qty": 20, "unit_rate": 250.0}],
            compounded_markups=[0.10, 0.15], claimed_grand_total=12500.0, claimed_p70_additive_sum=True,
        ),
        abort_w74_spec=dict(
            success_run_scores=[[0.2], [0.3], [0.4]],
            claimed_abort_allowed=True,
        ),
        liveness_w75_spec=dict(
            actions=[{"name": "bash", "args": "ls /tmp"}] * 4,
        ),
        ifc4_w75_spec=dict(
            step_text="ISO-10303-21;HEADER;FILE_SCHEMA(('IFC4'));ENDSEC;DATA;#1=IFCCARTESIANPOINT((0.,0.,0.));#2=IFCDIRECTION((0.,0.,1.));#3=IFCDIRECTION((0.,0.5,0.866));#4=IFCAXIS2PLACEMENT3D(#1,#2,#3);#5=IFCLOCALPLACEMENT($,#4);#40=IFCOPENINGELEMENT('g5',$,'OP1',$,$,#5,$,$);ENDSEC;END-ISO-10303-21;",
        ),
        div26_w75_spec=dict(
            i_sym_ka=50.0, xr_sys=12.0, i_rated_ka=65.0, standard="UL_891", clearing_cycles=12.0,
        ),
        elc_w75_spec=dict(
            ite_kw=1500.0, power_density_w_sqft=150.0,
            ups_eff_by_load={1.00: 0.96}, ite_dist_eff_by_load={1.00: 0.975},
            max_elc_by_load={1.00: 0.08}, redundant_online_ups_included=True,
        ),
        restart_w76_spec=dict(
            q_continue=0.80, p_restart=0.10, tpr=0.80, fpr=0.20, claimed_restart=True,
        ),
        dxf_w76_spec=dict(
            dxf_text="0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n4\n9\n$MEASUREMENT\n70\n0\n0\nENDSEC\n0\nEOF\n",
        ),
        scale_w76_spec=dict(
            ratios=[10.0, 250.0, 1000.0, 39.37, 5000.0],
        ),
        xlsx_w76_spec=dict(
            xlsx_path="/nonexistent_sabotage_check.xlsx",
        ),
        oscillation_w77_spec=dict(msg_a="err A", msg_b="err B"),
        tc99_vfd_w77_spec=dict(db_c=41.0, dp_c=12.0, rh_pct=20.0, cls="A4", elev_m=1500.0, q_frac=0.5, static_head_frac=0.3, claimed_power_frac=0.125),
        mlc_w77_spec=dict(e_cool_mwh_by_load={100: 900.0}, p_it_design_kw=2000.0, limit_mlc=0.16),
        hydraulics_w77_spec=dict(C=2.15, L_net=30.0, He=3.0, N_piers=2, Kp=0.01, Ka=0.10, P_abs_head=10.3, P_vap_head=0.24, V_chute=35.0),
        aisc_w78_spec={"fy": 36.0, "fu": 58.0, "agv": 4.5, "anv": 3.4062, "ant": 0.7812, "claimed_rn": 163.85},
        aci_w78_spec={"fc": 6000.0, "claimed_beta1": 0.85},
        geotech_w78_spec={"p_load": 120.0, "moment": 90.0, "b_width": 3.0, "claimed_qmax": 100.0},
        nec_w78_spec={"amps": 350.0, "length_ft": 300.0, "r_ac": 0.029, "xl": 0.048, "pf": 0.85, "v_ll": 480.0, "claimed_vd": 4.69, "kva": 1500.0, "z_pct": 5.75, "claimed_isc_a": 313.8},
        nfpa13_w78_spec={"q_gpm": 300.0, "c_factor": 120.0, "d_id_in": 4.026, "dry_system": True},
        seismic_w79_spec={"s_ds": 1.0, "s_d1": 0.60, "s_1": 0.90, "r_factor": 8.0, "i_e": 1.0, "t_sec": 1.5418, "t_l": 8.0, "weight_w": 1000.0, "claimed_cs": 0.0486, "claimed_k": 1.0},
        timber_w79_spec={"fc_star": 805.0, "e_min_prime": 470000.0, "le_over_d": 35.20, "c_mat": 0.8, "claimed_cp": 0.714},
        vessel_w79_spec={"p_psi": 250.0, "r_inside_new": 30.0, "s_allow": 20000.0, "e_joint": 0.85, "ca": 0.125, "geometry": "ellip_2to1", "claimed_t_net": 0.22183},
        piping_w79_spec={"p_design": 6.0, "d_od": 219.1, "s_allow": 124.0, "c_allow": 3.0, "mill_tol": 0.125, "claimed_t_nom": 8.2002},
        duct_w79_spec={"a_side": 24.0, "b_side": 12.0, "velocity_fpm": 1028.57, "claimed_de": 16.0},
        nrcs_w80_spec={"cn": 60, "precip": 1.0, "claimed_q": 0.0175, "unit": "in"},
        rational_w80_spec={"c_runoff": 0.75, "intensity": 101.6, "area": 4.8562, "claimed_qp": 370.04, "unit_system": "SI_ha"},
        slope_w80_spec={"c_prime": 5.0, "phi_deg": 30.0, "beta_deg": 25.0, "depth_z": 2.5, "gamma": 19.62, "claimed_fs": 1.5043, "parallel_seepage": True},
        pile_w80_spec={"wt_depth": 2.0, "z_mid": 10.0, "gamma_above": 18.0, "gamma_sat": 20.0, "beta_coeff": 0.50, "claimed_fs": 98.00},
        ieee80_w80_spec={"rho": 400.0, "rho_s": 2500.0, "h_s_m": 0.102, "t_s": 0.5, "body_weight_kg": 50, "claimed_e_touch": 1992.02, "claimed_e_step": 621.04},
        acoustics_w80_spec={"levels_db": [80.0, 80.0], "claimed_total_db": 86.02, "distance_m": 100.0, "claimed_a_div_db": 51.00, "hemispherical": False},
        ifc_w81_spec={"nodes": {"site": {"parent": None, "location": (10000.0, 20000.0, 0.0)}, "bldg": {"parent": "site", "location": (1000.0, 0.0, 0.0), "axis": (0.0, 0.0, 1.0), "ref_dir": (0.0, 1.0, 0.0)}, "storey": {"parent": "bldg", "location": (0.0, 0.0, 3500.0)}, "col": {"parent": "storey", "location": (2000.0, 500.0, 0.0)}}, "leaf_id": "col", "claimed_world_xyz_m": (10500.0, 22000.0, 3500.0), "si_prefix": "MILLI"},
        dxf_w81_spec={"vertices_xyb": [(0.0, 0.0, 0.0), (4.0, 0.0, 0.0), (4.0, 4.0, 1.0), (0.0, 4.0, 0.0)], "insunits": 6, "claimed_area_m2": 16.0},
        weld_w81_spec={"leg_w_in": 0.3125, "f_exx_ksi": 70.0, "theta_deg": 0.0, "length_in": 1.0, "n_lines": 2, "base_t_in": 0.3125, "base_fy_ksi": 50.0, "base_fu_ksi": 65.0, "claimed_phi_rn_kip": 13.9191},
        surge_w81_spec={"rho": 1000.0, "k_bulk_pa": 2.1e9, "e_pipe_pa": 210e9, "diameter_m": 0.3, "thickness_m": 0.008, "delta_v_ms": 1.8, "claimed_delta_p_kpa": 2608.4},
        npsha_w81_spec={"p_surface_abs_pa": 101325.0, "p_vapor_abs_pa": 2339.0, "rho": 998.2, "z_s_m": -3.0, "h_f_m": 0.5, "claimed_npsha_m": 12.612},
        nec_w81_spec={"i_90c_a": 75.0, "i_term_cap_a": 65.0, "f_temp_90c": 0.91, "f_ccc": 0.80, "claimed_i_final_a": 45.76},
        nec110_w82_spec={"voltage_to_ground_v": 277.0, "condition": 3, "equip_width_in": 96.0, "equip_height_ft": 7.5, "amps": 1600.0, "claimed_depth_ft": 3.0, "claimed_dual_entrance": False, "claimed_panic_hardware": True},
        dc_alt_w82_spec={"q_kw": 100.0, "delta_t_f": 20.0, "altitude_ft": 5280.0, "claimed_cfm": 15797.0},
        floor_w82_spec={"rack_weight_lb": 4200.0, "rack_w_in": 24.0, "rack_d_in": 48.0, "aisle_front_in": 48.0, "aisle_back_in": 36.0, "n_feet": 4, "max_uniform_psf": 250.0, "max_point_lb": 1000.0, "claimed_pass": True},
        ld_w82_spec={"f_y_psi": 60000.0, "f_c_psi": 4000.0, "d_b_in": 0.625, "c_b_in": 2.5, "k_tr_in": 0.0, "psi_t": 1.0, "psi_e": 1.0, "psi_s": 0.8, "psi_g": 1.0, "lam": 1.0, "claimed_ld_in": 8.89},
        punch_w82_spec={"c1_in": 24.0, "c2_in": 24.0, "d_in": 24.0, "f_c_psi": 4000.0, "alpha_s": 40.0, "claimed_phi_vc_kips": 874.31},
        coil_w82_spec={"cfm": 10000.0, "delta_t_air_f": 25.0, "delta_h_btu_lb": 9.0, "delta_t_w_f": 10.0, "sg": 1.045, "cp_btu_lb_f": 0.875, "claimed_q_tot_btuh": 270000.0, "claimed_gpm": 81.0},
        fitting_w83_spec={"L_chart_ft": 5.0, "C_actual": 150.0, "d_actual_in": 1.101, "d_ref_in": 1.049, "reported_L_eq_ft": 4.51},
        kfactor_w83_spec={"density_gpm_ft2": 0.10, "area_per_head_ft2": 100.0, "K_factor": 5.6, "reported_P_psi": 3.19, "reported_Q_gpm": 10.0},
        loop_w83_spec={"D_in": 4.5, "L0_ft": 100.0, "delta_T_F": 300.0, "alpha_in_in_F": 6.7e-6, "E_psi": 29e6, "S_c_psi": 20000.0, "S_h_psi": 20000.0, "leg_L_in": 177.42, "elbow_sif": 2.8, "reported_S_E_psi": 30000.0},
        wind_w83_spec={"q_h_psf": 36.13, "K_d": 0.85, "G": 0.85, "C_p": -0.9, "enclosure": "partially_enclosed", "sign_gcpi": 1, "reported_p_psf": -29.02},
        drift_w83_spec={"delta_xe_in": 0.45, "C_d": 5.5, "I_e": 1.0, "P_x_kips": 4500.0, "V_x_kips": 300.0, "h_sx_in": 144.0, "beta": 1.0, "reported_Delta_in": 0.45, "reported_theta": 0.0085},
        block_shear_w83_spec={"F_y_ksi": 50.0, "F_u_ksi": 65.0, "A_gv_in2": 1.350, "A_nv_in2": 0.95625, "A_nt_in2": 0.95625, "vertical_bolt_rows": 2, "coped_beam_web": True, "reported_phi_Rn_kips": 74.59},
        pi_w84_spec={"dim_matrix": [[1, 0, 0, 1, 0], [-3, 1, 1, -1, 1], [0, -1, 0, -1, -2]], "claimed_exponents": [-1, -1, 0, 1, 0], "balance_matrix": [[1, -1, -1]], "flux_values_si": [10, 6, 3], "has_unconverted_affine_unit": True},
        iarc_w84_spec={"electrode_config": "VCB", "v_oc_kv": 0.48, "I_arc_kA": 28.793, "E_full_cal_cm2": 2.769, "E_min_cal_cm2": 12.705, "AFB_full_mm": 1029.0, "AFB_min_mm": 2669.0, "reported_I_arc_min_kA": 25.244, "reported_E_cal_cm2": 2.769, "reported_AFB_mm": 1029.0},
        cf_w84_spec={"electrode_config": "VCB", "v_oc_kv": 0.48, "H_mm": 355.6, "W_mm": 304.8, "depth_mm": 203.2, "reported_CF": 0.6654},
        ppe_w84_spec={"E_J_cm2": 53.156, "reported_E_cal_cm2": 3.036, "reported_ppe_category": 1, "arc_hood_specified": False, "restricted_escape_path": True, "two_second_cap_applied": True},
        ug37_w84_spec={"P_psi": 250.0, "R_shell_new_in": 30.0, "t_shell_new_in": 0.750, "S_v_psi": 20000.0, "OD_nozzle_in": 10.750, "t_nozzle_new_in": 0.500, "S_n_psi": 17100.0, "CA_in": 0.125, "h_inward_new_in": 0.500, "leg_41_in": 0.375, "leg_43_in": 0.250, "reported_A_req_in2": 3.7387, "reported_A_avail_in2": 5.0909},
        flange_w84_spec={"OD_gasket_in": 15.00, "ID_gasket_in": 13.50, "P_psi": 150.0, "m_factor": 3.00, "y_psi": 10000.0, "S_b_psi": 25000.0, "S_a_psi": 25000.0, "reported_b_in": 0.3062, "reported_A_m_in2": 1.4732},
        xlsx_w85_spec=w85._build_test_xlsx_bytes(sabotage=True),
        nfpa20_curve_w85_spec={"h_rated_psi": 100.0, "h_overload_150_psi": 58.0, "h_churn_net_psi": 122.0, "p_static_suction_max_psi": 65.0, "p_system_rating_psi": 175.0},
        nfpa20_diesel_w85_spec={"hp_nameplate": 200.0, "hp_peak_overload_req": 185.0, "elevation_ft": 5300.0, "ambient_temp_f": 107.0},
        nfpa20_jockey_w85_spec={"p_jockey_stop_psi": 165.0, "p_jockey_start_psi": 155.0, "p_fire_start_psi": 156.0, "q_jockey_gpm": 16.0, "sprinkler_k_factor": 5.6, "sprinkler_p_min_psi": 7.0},
        ashrae621_w85_spec={"occupant_diversity_D": 0.70, "claimed_v_ot_cfm": 1165.0, "used_table_6_3": True, "zones": [{"name": "OpenOffice", "r_p": 5.0, "p_z": 50, "r_a": 0.06, "a_z": 10000, "v_pz_cfm": 8000, "e_z_claimed": 1.0}, {"name": "PrivOffice", "r_p": 5.0, "p_z": 10, "r_a": 0.06, "a_z": 2000, "v_pz_cfm": 1600, "e_z_claimed": 1.0}, {"name": "ConfRoom", "r_p": 5.0, "p_z": 50, "r_a": 0.06, "a_z": 1000, "v_pz_cfm": 689, "e_z_claimed": 1.0, "warm_ceiling_supply_ge_15f_ceiling_return": True}]},
        ashrae901_erv_w85_spec={"h_oa_btu_lb": 41.3, "h_sa_btu_lb": 38.33, "h_ea_btu_lb": 28.1, "min_err_required": 0.50, "class2_eatr_fraction": 0.14},
        receipt_w86_spec={"tool_calls": [{"alias": "t1", "tool_name": "gate", "args": {}, "raw_output": "2 defects", "result_count": 2, "facts": {"defects": 2}}], "claims": [{"source_type": "absence", "evidence_alias": "t1"}], "loop_check": {"task": "verify", "state": "s1", "action": "run_gate --strict", "recent_actions": ["run_gate --strict"]}},
        nec430_w86_spec={"flc_table_a": 34.0, "fla_nameplate_a": 32.0, "service_factor": 1.15, "claimed_conductor_min_a": 40.0, "claimed_overload_max_a": 42.5},
        nec450_w86_spec={"kva": 75.0, "v_pri": 480.0, "v_sec": 208.0, "phases": 3, "primary_ocpd_a": 225.0, "secondary_ocpd_a": None},
        ieee519_w86_spec={"i_harm_rms_a": 120.0, "i_l_max_demand_a": 1000.0, "i_sc_a": 15000.0, "claimed_tdd_pct": 4.99, "v_pcc_kv": 13.8, "measured_thd_v_pct": 6.2},
        aisc_j8_w86_spec={"fc_ksi": 4.0, "fy_ksi": 36.0, "B_in": 16.0, "N_in": 16.0, "A2_in2": 9216.0, "d_col_in": 12.1, "bf_col_in": 12.0, "Pu_kips": 180.0, "claimed_phi_Pp_kips": 3394.56, "claimed_t_in": 0.4167},
        aci17_w86_spec={"fc_psi": 4000.0, "h_ef_in": 6.0, "post_installed": False, "cracked_concrete": True, "seismic_sdc_c_to_f": True, "phi_tension": 0.70, "n_x": 2, "n_y": 2, "s_x_in": 8.0, "s_y_in": 8.0, "c_a1_in": 6.0, "c_a2_in": 9.0, "claimed_phi_Ncbg_lbf": 25940.0},
        bim_units_w87_spec={"dxf_insunits": 4, "ifc_length_prefix": "", "claimed_dxf_to_ifc_factor": 1.0, "claimed_ifc_area_scale_m2": 1e-3},
        bim_topo_w87_spec={"polygon": {"points": [(0, 0), (10, 5), (10, 0), (0, 5)], "closed_flag": True, "declared_area": 50.0}, "z_continuity": {"slabs": [{"id": "SLB-0", "z_min": -0.2, "z_max": 0.0}, {"id": "SLB-1", "z_min": 3.0, "z_max": 3.2}], "verticals": [{"id": "WAL-FLOAT", "z_min": 0.15, "z_max": 3.0}, {"id": "COL-PEN", "z_min": 0.0, "z_max": 3.15}]}},
        asce7_fp_w87_spec={"S_DS": 1.0, "W_p_lb": 10000.0, "z_over_h": 1.0, "C_AR": 1.0, "R_po": 1.5, "life_safety_or_rc4": True, "I_p_claimed": 1.0, "claimed_Fp_lb": 7179.5},
        asce7_omega_w87_spec={"Fp_lb": 10769.23, "Omega_0p": 2.0, "non_ductile_concrete_anchor": True, "claimed_anchor_design_force_lb": 10769.23},
        api650_shell_w87_spec={"D_ft": 100.0, "H_ft": 40.0, "G": 0.72, "S_d_psi": 23200.0, "S_t_psi": 24900.0, "CA_in": 0.0625, "claimed_t_in": 0.3772},
        api650_j_w87_spec={"D_ft": 60.0, "H_ft": 48.0, "G": 1.0, "A_v": 0.14, "t_a_in": 0.50, "Fy_psi": 36000.0, "w_t_lb_ft": 900.0, "M_rw_ft_lb": 25000000.0, "claimed_J": 1.1781, "claimed_unanchored_stable": True},
        hydraulic_w88_spec={"nodes": [{"id": "A", "fixed_head_m": 50.0, "demand_m3s": -0.10}, {"id": "B", "demand_m3s": 0.03}, {"id": "C", "demand_m3s": 0.05}, {"id": "D", "demand_m3s": 0.02}], "pipes": [{"id": "AB", "u": "A", "v": "B", "L_m": 400.0, "D_m": 0.25, "C": 120.0, "Q_m3s": 0.060}, {"id": "AD", "u": "A", "v": "D", "L_m": 500.0, "D_m": 0.20, "C": 120.0, "Q_m3s": 0.040}, {"id": "BD", "u": "B", "v": "D", "L_m": 300.0, "D_m": 0.15, "C": 120.0, "Q_m3s": 0.010}, {"id": "BC", "u": "B", "v": "C", "L_m": 500.0, "D_m": 0.20, "C": 120.0, "Q_m3s": 0.020}, {"id": "DC", "u": "D", "v": "C", "L_m": 400.0, "D_m": 0.20, "C": 120.0, "Q_m3s": 0.030}], "loops": [{"id": "L1", "edges": [("AB", 1), ("BD", 1), ("AD", -1)]}, {"id": "L2", "edges": [("BC", 1), ("DC", -1), ("BD", -1)]}], "formula": "hazen_williams", "claimed_n": 2.0},
        b318_w88_spec={"S_psi": 52000.0, "D_in": 24.0, "t_in": 0.375, "class_location": "3", "temp_f": 400.0, "claimed_maop_psig": 1170.0},
        b311_w88_spec={"P_psig": 1200.0, "Do_in": 8.625, "S_psi": 15000.0, "E": 1.0, "A_in": 0.065, "temp_f": 700.0, "claimed_t_nom_in": 0.39930},
        iec_ik_w88_spec={"Un_V": 20000.0, "Zk_ohm": 0.5, "voltage_regime": "mv_hv", "mode": "max", "claimed_Ik_kA": 23.094},
        iec_kt_w88_spec={"c_max": 1.10, "x_T_pu": 0.14, "Z_T_ohm": 1.0, "claimed_Z_TK_ohm": 1.000},
        iec_ip_w88_spec={"Ik_kA": 25.0, "R_over_X": 0.10, "claimed_ip_kA": 35.355},
        dam_sliding_w89_spec={"B_m": 26.0, "H_u_m": 38.0, "H_t_m": 4.0, "x_d_m": 3.9, "drain_eff": 0.0, "gamma_w": 9.81, "V_dead_kN_m": 14880.0, "M_V_kNm_m": 253920.0, "phi_deg": 35.0, "c_kPa": 0.0, "claimed_FS_sliding": 1.4875},
        dam_crack_w89_spec={"B_m": 26.0, "H_u_m": 38.0, "H_t_m": 4.0, "x_d_m": 3.9, "drain_eff": 0.0, "gamma_w": 9.81, "V_dead_kN_m": 14880.0, "M_V_kNm_m": 253920.0, "phi_deg": 35.0, "c_kPa": 150.0, "claimed_cracked": False, "claimed_B_eff_m": 26.0, "claimed_q_max_kPa": 784.33},
        b313_sa_w89_spec={"S_c_MPa": 137.9, "S_h_MPa": 130.3, "N_eq": 100000.0, "edition": "2020", "claimed_SA_MPa": 204.95},
        b313_loop_w89_spec={"alpha_per_C": 12.6e-6, "L_m": 60.0, "T_min_C": 21.0, "T_max_C": 260.0, "E_a_MPa": 203400.0, "D_mm": 219.1, "H_mm": 8500.0, "SA_MPa": 165.591, "claimed_pass": True},
        cooling_w89_spec={"cfm": 10000.0, "T_db_in_F": 80.0, "T_db_out_F": 55.0, "W_in": 0.01120, "W_out": 0.00857, "claimed_Q_total_btuh": 270000.0},
        pareto_w89_spec={"delta_q": [-0.06, -0.05, -0.04, -0.07], "delta_c_rel": [-0.05, -0.02, 0.01, -0.04], "eps_q": 0.03, "claimed_promote": True},
        liq_csr_w90_spec={"z_m": 12.0, "gwt_m": 2.0, "gamma_t_kN_m3": 17.5, "gamma_sat_kN_m3": 19.5, "amax_g": 0.25, "M_w": 6.5, "N1_60": 15.0, "FC_pct": 15.0, "claimed_CSR": 0.1279},
        liq_crr_w90_spec={"z_m": 12.0, "gwt_m": 2.0, "gamma_t_kN_m3": 17.5, "gamma_sat_kN_m3": 19.5, "amax_g": 0.25, "M_w": 6.5, "N1_60": 15.0, "FC_pct": 15.0, "claimed_MSF": 1.3007, "claimed_FS_liq": 1.0512},
        ieee141_w90_spec={"V_LL_V": 480.0, "I_A": 300.0, "L_ft": 600.0, "R_ohm_per_kft": 0.029, "X_ohm_per_kft": 0.048, "pf": 0.85, "claimed_V_drop_V": 7.685, "claimed_nec_pass": True},
        nema_w90_spec={"V_LL_phases": [485.0, 484.0, 456.0], "nameplate_hp": 100.0, "claimed_safe_hp": 100.0},
        boq_w90_spec={"approved_rev": "REV-D", "boq_lines": [{"code": "CONC-01", "section": "STRUCT", "qty": "100.00", "unit": "m3", "unit_rate": "185.00", "extended_total": "18000.00", "rev": "REV-C"}], "subtotals": {"STRUCT": "18500.00"}, "control_total": "18500.00", "bim_elements": [{"guid": "G-001", "code": "CONC-01", "qty": "100.00", "unit": "m2", "rev": "REV-D"}]},
        sevra_w90_spec={"finish_reason": "length", "finalizer_used": True, "generated_tokens": 4096, "budget_limit": 4096, "claimed_action": "accept"},
        aisc_stud_w91_spec={"d_sa_in": 0.75, "fc_ksi": 4.0, "wc_pcf": 145.0, "fu_ksi": 65.0, "deck_orientation": "perpendicular", "studs_per_rib": 2, "e_mid_ht_in": 1.5, "claimed_Qn_kips": 26.11},
        aisc_beff_w91_spec={"L_ft": 30.0, "s_left_in": 120.0, "s_right_in": 120.0, "edge_right_in": 6.0, "tc_in": 2.5, "fc_ksi": 3.0, "Fy_ksi": 50.0, "As_in2": 10.3, "sum_Qn_kips": 515.0, "claimed_V_prime_kips": 515.0, "claimed_a_in": 3.96},
        api520_sizing_w91_spec={"W_lb_hr": 15000.0, "P_set_psig": 100.0, "overpressure_frac": 0.10, "T_F": 100.0, "M_lb_lbmol": 28.97, "k": 1.40, "Z": 1.0, "has_rupture_disc": True, "claimed_A_in2": 0.7153},
        scale_gc_w91_spec={"requires_abs_pressure": True, "pressure_unit": "psig", "requires_abs_temp": True, "temp_unit": "F", "mixes_lbm_and_lbf": True, "divided_by_gc_32_174": False},
        uaa_w91_spec={"sibling_scores_per_state": [[0.90, 0.89, 0.91, 0.88], [0.95, 0.40, 0.20, 0.85]], "has_numeric_sign_or_digit_diff": True, "pruned_by_text_similarity_only": True},
        api520_chatter_w91_spec={"P_set_psig": 100.0, "dP_inlet_psi": 4.8, "built_up_bp_psi": 14.0, "valve_type": "conventional"},
        biot_w92_spec={"geometry": "cylinder", "diameter_m": 0.040, "h_W_m2K": 120.0, "k_s_W_mK": 15.0, "claimed_Lc_m": 0.020, "claimed_Bi": 0.1600, "claimed_lumped_valid": False},
        r_cr_w92_spec={"geometry": "cylinder", "k_ins_W_mK": 0.15, "h_W_m2K": 10.0, "r1_m": 0.003, "r2_m": 0.015, "T1_C": 5.0, "T_inf_C": 25.0, "claimed_r_cr_m": 0.030, "claimed_insulation_reduces_heat_transfer": True},
        dewpoint_w92_spec={"T_air_C": 25.0, "RH_pct": 65.0, "T_surf_C": 17.34, "claimed_T_dp_C": 14.00, "claimed_condensation": False},
        aisc_f2_zone2_w92_spec={"Fy_ksi": 50.0, "E_ksi": 29000.0, "Zx_in3": 144.0, "Sx_in3": 127.0, "ry_in": 1.77, "rts_in": 2.15, "J_in4": 1.83, "ho_in": 20.4, "Lb_ft": 10.0, "M_max": 100.0, "M_A": 25.0, "M_B": 50.0, "M_C": 75.0, "claimed_Mn_kip_ft": 879.27},
        aisc_f2_zone3_w92_spec={"Fy_ksi": 50.0, "E_ksi": 29000.0, "Zx_in3": 144.0, "Sx_in3": 127.0, "ry_in": 1.77, "rts_in": 2.15, "J_in4": 1.83, "ho_in": 20.4, "Lb_ft": 25.0, "is_cantilever": True, "claimed_Cb": 1.67, "claimed_Fcr_ksi": 14.69},
        ces_w92_spec={"scores": [0.75, 0.74, 0.76], "deterministic_gates_passed": False, "claimed_action": "commit"},
        aci_ld_w93_spec={"fy_psi": 80000.0, "fc_psi": 4000.0, "db_in": 1.0, "cb_in": 2.0, "K_tr_in": 1.5, "is_top_bar": True, "is_epoxy": True, "small_cover_or_spacing": True, "claimed_psi_g": 1.00, "claimed_ld_in": 52.9907},
        aci_splice_hook_w93_spec={"fy_psi": 80000.0, "fc_psi": 4000.0, "db_in": 1.0, "ld_in": 74.1870, "pct_spliced": 100.0, "as_prov_over_req": 1.0, "claimed_lst_in": 74.1870, "applied_excess_steel_reduction_to_splice": True, "check_hook": True, "is_epoxy": True, "hook_psi_e": 1.5, "hook_confined": False, "hook_in_core": False, "claimed_ldh_in": 41.0},
        ieee485_duty_w93_spec={"c_nom_ah": 104.0, "curve_min_to_amp": [(1, 189), (15, 133), (30, 94), (60, 58), (120, 37)], "periods": [{"A": 150.0, "min": 1.0}, {"A": 60.0, "min": 59.0}, {"A": 100.0, "min": 60.0}], "K_T": 1.19, "design_margin": 1.10, "aging_factor": 1.25, "claimed_F_max_Ah": 161.50},
        ieee485_factors_w93_spec={"c_nom_ah": 104.0, "curve_min_to_amp": [(1, 189), (15, 133), (30, 94), (60, 58), (120, 37)], "periods": [{"A": 150.0, "min": 1.0}, {"A": 60.0, "min": 59.0}, {"A": 100.0, "min": 60.0}], "K_T": 1.19, "design_margin": 1.10, "aging_factor": 1.25, "claimed_K_T": 0.95, "claimed_aging_factor": 1.00, "claimed_C_corr_Ah": 317.751},
        codestop_loop_w93_spec={"confidences": [0.40, 0.35, 0.30, 0.25], "token_positions": [500, 1500, 3000, 6000], "tau": 3.5, "claimed_action": "continue"},
        codestop_commit_w93_spec={"confidences": [0.92, 0.96], "token_positions": [1000, 2200], "deterministic_gates_passed": False, "claimed_action": "commit"},
        diaphragm_fpx_w94_spec={"S_DS": 1.0, "I_e": 1.0, "weights_kips": [1200.0, 1200.0, 1200.0, 400.0], "story_forces_kips": [34.48, 137.93, 310.34, 183.91], "level_idx": 0, "claimed_fpx_eq1210_kips": 200.0},
        collector_chord_w94_spec={"F_px_kips": 240.0, "span_L_ft": 120.0, "depth_d_ft": 60.0, "Omega_0": 2.5, "drag_len_ft": 40.0, "sdc": "D", "claimed_T_u_kips": 30.0, "claimed_collector_kips": 80.0, "claimed_rho_in_omega0_combo": 1.3},
        altitude_psychro_w94_spec={"altitude_m": 1609.0, "cfm": 10000.0, "dT_F": 24.0, "dh_btu_lb": 9.40, "claimed_sigma": 1.000, "claimed_Q_t_btuh": 422992.0},
        coil_bf_shr_w94_spec={"altitude_m": 1609.0, "cfm": 10000.0, "T_db_in_F": 80.0, "T_db_out_F": 56.0, "T_adp_F": 50.0, "W_in_lb_lb": 0.01332, "W_out_lb_lb": 0.01332, "W_adp_lb_lb": 0.00929, "dh_btu_lb": 9.40, "claimed_SHR": 1.000, "claimed_condensate_lb_hr": 0.0},
        mgb_scheduler_w94_spec={"remaining_budget_tokens": 5000.0, "mu_completion": 500.0, "queries": [{"qid": "q_easy", "n": 4, "c1": 4, "c2": 0, "latest_is_leader": True, "p_bar": 300.0, "l_bar": 400.0}, {"qid": "q_tied", "n": 4, "c1": 2, "c2": 2, "latest_is_leader": False, "p_bar": 300.0, "l_bar": 400.0}], "claimed_next_qid": "q_easy"},
        ids_disposition_w94_spec={"disposition": "unsupported_feature", "claimed_pass": True, "input_sha256": "bad", "multi_pattern_mode": "AND"},
        hec22_manning_w95_spec={"D": 3.0, "n": 0.013, "S": 0.005, "unit_system": "IP", "claimed_Q": 31.738, "claimed_Q_max_gravity": 47.163},
        hds5_culvert_w95_spec={"D": 3.0, "n": 0.013, "S_0": 0.005, "L": 120.0, "Q": 55.0, "TW": 3.5, "inlet_type": "square_edge_headwall", "unit_system": "IP", "claimed_HW": 4.4121, "claimed_control": "inlet"},
        c37112_relay_w95_spec={"standard": "IEEE", "curve": "VI", "I_fault": 4800.0, "I_pickup": 400.0, "dial": 1.5, "ieee_dial_mode": "direct", "claimed_t_trip": 0.205699},
        relay_cti_w95_spec={"I_fault": 4800.0, "relay_tech": "digital", "primary": {"standard": "IEEE", "curve": "VI", "I_pickup": 400.0, "dial": 1.5}, "backup": {"standard": "IEEE", "curve": "VI", "I_pickup": 600.0, "dial": 2.5}, "claimed_CTI": 0.628133},
        adacompute_dual_w95_spec={"acc_matrix": [[0.95, 0.95, 0.95, 0.95], [0.40, 0.65, 0.80, 0.82], [0.30, 0.50, 0.72, 0.88], [0.90, 0.90, 0.90, 0.90]], "costs": [1.0, 2.0, 4.0, 8.0], "budget_B": 2.5, "claimed_lambda": 0.0, "claimed_chosen_indices": [1, 3, 3, 1]},
        adacompute_budget_w95_spec={"acc_matrix": [[0.95, 0.95, 0.95, 0.95], [0.40, 0.65, 0.80, 0.82], [0.30, 0.50, 0.72, 0.88], [0.90, 0.90, 0.90, 0.90]], "costs": [1.0, 2.0, 4.0, 8.0], "budget_B": 2.5, "chosen_indices": [1, 3, 3, 1], "imitation_error_eps": 0.0},
        geotech_wt_w96_spec={"B": 2.5, "L": 2.5, "D_f": 1.5, "c_prime": 0.0, "phi_deg": 32.0, "gamma": 19.0, "gamma_sat": 20.5, "gamma_w": 9.81, "z_w": 0.0, "e_B": 0.25, "H_over_V": 0.15, "method": "vesic", "claimed_q_u": 1154.61},
        geotech_ecc_w96_spec={"B": 2.5, "L": 2.5, "D_f": 1.5, "c_prime": 0.0, "phi_deg": 32.0, "gamma": 19.0, "gamma_sat": 20.5, "gamma_w": 9.81, "z_w": 0.0, "e_B": 0.25, "H_over_V": 0.15, "method": "vesic", "claimed_Q_u": 7136.4, "claimed_q_u": 1374.54},
        b313_sa_w96_spec={"S_c": 20000.0, "S_h": 17000.0, "S_L": 8500.0, "N_cycles": 100000.0, "edition": "2020", "use_liberal": False, "claimed_S_A": 29250.0},
        b313_se_w96_spec={"Z": 16.81, "M_i": 120000.0, "M_o": 80000.0, "M_t": 90000.0, "i_i": 2.1, "i_o": 1.75, "claimed_S_E": 17356.86, "S_A": 17550.0, "claimed_pass": True},
        compcrc_cert_w96_spec={"alpha": 0.25, "alpha_k": [0.1293, 0.0900, 0.0307], "stage_errors": [25, 21, 11], "stage_sizes": [318, 318, 384], "claimed_deploy_pass": True},
        compcrc_alloc_w96_spec={"alpha": 0.10, "alpha_k": [0.05, 0.048, 0.002], "stage_sizes": [318, 318, 384], "claimed_feasible": True},
        aisc_h1_w97_spec={"P_r": 142.5, "P_c": 950.0, "M_rx": 220.0, "M_cx": 589.0, "M_ry": 60.0, "M_cy": 284.0, "claimed_equation": "H1-1a", "claimed_IR": 0.6698},
        aisc_b1_w97_spec={"P_r": 450.0, "E": 29000.0, "I": 999.0, "L_c1": 288.0, "F_y": 50.0, "A_g": 26.5, "M1_over_M2": -1.0, "design_method": "LRFD", "use_direct_analysis": True, "claimed_B1": 1.1501},
        steam_desup_w97_spec={"m_s": 10000.0, "h_in": 3052.0, "h_out": 2829.0, "h_w": 334.9, "claimed_m_w": 820.73},
        steam_flash_w97_spec={"h_f1": 762.6, "h_f2": 419.1, "h_fg1": 2014.5, "h_fg2": 2256.5, "claimed_x_flash": 0.1705},
        cegis_mono_w97_spec={"prev_counterexamples": ["ce1", "ce2"], "new_counterexamples": ["ce3"], "claimed_next_counterexamples": ["ce3"], "candidate_failed_set": ["ce1"], "claimed_regression_free": True},
        cegis_score_w97_spec={"total_counterexamples": 10, "candidates": [{"id": "r1", "compiles": False, "failed_count": 0}, {"id": "r2", "compiles": True, "failed_count": 4}, {"id": "r3", "compiles": True, "failed_count": 1}], "claimed_best_id": "r2", "claimed_best_score": 0.80},
        aci318_shear_w98_spec={"b_w_in": 16.0, "d_in": 36.0, "fc_psi": 4000.0, "f_yt_psi": 60000.0, "lambda_concrete": 1.0, "rho_w": 0.012, "has_min_web_steel": False, "claimed_Vc_kips": 72.859},
        aci318_vscap_w98_spec={"b_w_in": 16.0, "d_in": 36.0, "fc_psi": 4000.0, "V_u_kips": 300.0, "V_c_kips": 72.859, "claimed_section_adequate": True, "provided_s_in": 16.0},
        c5791_hotspot_w98_spec={"cooling_mode": "ONAN", "K_pu": 1.25, "R_loss_ratio": 5.0, "dTheta_TO_R_C": 55.0, "dTheta_H_R_C": 25.0, "Theta_A_C": 30.0, "claimed_Theta_H_C": 129.7170, "claimed_gassing_alert": False},
        c5791_aging_w98_spec={"Theta_H_C": 140.5303, "duration_hr": 24.0, "claimed_F_AA": 6.8038, "claimed_pct_LOL": 0.0907},
        tooltree_uct_w98_spec={"N_parent": 20, "lambda_uct": 1.4, "actions": [{"id": "a1", "Q": 0.72, "N": 4, "r_pre": 0.90}, {"id": "a2", "Q": 0.75, "N": 4, "r_pre": 0.40}], "claimed_best_id": "a2"},
        tooltree_prune_w98_spec={"tau_pre": 0.3, "tau_post": 0.4, "top_k": 3, "pre_candidates": [{"id": "t1", "r_pre": 0.85}, {"id": "t4", "r_pre": 0.20}], "claimed_kept_pre_ids": ["t1", "t4"], "post_edges": [{"id": "t2", "r_post": 0.25}], "claimed_expandable_ids": ["t2"]},
        aci_bischoff_w99_spec={"I_g_in4": 343.0, "I_cr_in4": 56.56, "fc_psi": 4000.0, "y_t_in": 3.5, "M_a_lb_in": 60480.0, "claimed_I_e_in4": 186.62},
        aci_creep_w99_spec={"duration_months": 60.0, "rho_prime": 0.004, "delta_sustained_in": 0.4115, "delta_live_in": 0.4778, "L_in": 192.0, "limit_denom": 240.0, "claimed_lambda_delta": 2.0, "claimed_delta_inc_in": 1.7786, "claimed_passes_limit": True},
        motor_dip_w99_spec={"motor_hp": 500.0, "nema_code": "G", "starter_type": "DOL", "source_kVA": 1500.0, "source_Z_pu": 0.22, "max_dip_limit_pct": 20.0, "claimed_voltage_dip_pct": 6.18, "claimed_within_limit": True},
        motor_torque_w99_spec={"voltage_dip_pct": 31.57, "T_LR_rated_pu": 1.50, "T_load_breakaway_pu": 0.85, "claimed_T_start_pu": 1.0265, "claimed_starts_without_stall": True},
        cges_calib_w99_spec={"candidates": ["A", "B", "C", "OTHER"], "samples": [("A", 0.80)], "claimed_posteriors": {"A": 0.571429}},
        cges_stop_w99_spec={"candidates": ["A", "B", "C", "OTHER"], "samples": [("B", 0.40), ("B", 0.40), ("B", 0.40), ("A", 0.92), ("A", 0.92)], "gamma": 0.90, "budget": 16, "claimed_answer": "B"},
        uplift_buoyancy_w100_spec={"gamma_w": 62.4, "gamma_m": 120.0, "gamma_sat": 132.0, "A_base": 1418.25, "A_toe": 292.0, "A_ext": 1126.25, "H_w_to_base_bottom": 20.50, "h_moist_toe": 0.50, "h_sub_toe": 18.50, "h_moist_roof": 0.50, "h_sub_roof": 1.50, "W_struct": 960.30, "claimed_W_soil": 1021.16, "claimed_W_stab": 1981.46},
        uplift_fs_w100_spec={"gamma_w": 62.4, "gamma_m": 120.0, "gamma_sat": 132.0, "A_base": 1418.25, "A_toe": 292.0, "A_ext": 1126.25, "H_w_to_base_bottom": 20.50, "h_moist_toe": 0.50, "h_sub_toe": 18.50, "h_moist_roof": 0.50, "h_sub_roof": 1.50, "W_struct": 960.30, "FS_req": 1.25, "claimed_FS_uplift": 1.4445, "claimed_passes_uplift": True, "claimed_T_req": 0.0},
        spd_lead_w100_spec={"V_p_kV": 1.2, "lead_length_m": 2.5, "L_uH_per_m": 1.0, "di_dt_kA_per_us": 10.0, "BIL_kV": 6.0, "min_PM_pct": 20.0, "claimed_V_eff_kV": 1.2, "claimed_passes_PM": True},
        spd_ref_mcov_w100_spec={"V_LL_kV": 13.8, "grounding": "HRG", "selected_MCOV_kV": 8.4, "claimed_mcov_adequate": True},
        prm_llr_w100_spec={"mode": "thm32", "q_M": 0.40, "num_unique_answers": 2, "samples": [{"answer": "42", "p": 0.85, "f1": 0.72, "f0": 0.12}] * 2 + [{"answer": "17", "p": 0.30, "f1": 0.06, "f0": 0.42}] * 6, "claimed_scores": {"42": 2.7726, "17": 0.0}},
        prm_vote_w100_spec={"mode": "thm32", "q_M": 0.40, "num_unique_answers": 2, "samples": [{"answer": "42", "p": 0.85, "f1": 0.72, "f0": 0.12}] * 2 + [{"answer": "17", "p": 0.30, "f1": 0.06, "f0": 0.42}] * 6, "claimed_best_answer": "17"},
        aisc_j38_w101_spec={"F_nt_ksi": 90.0, "F_nv_ksi": 54.0, "f_rv_ksi": 34.923, "A_b_in2": 0.60132, "T_u_kips": 20.0, "claimed_F_nt_prime_ksi": 58.795, "claimed_passes": True},
        aisc_ic_w101_spec={"bolts_xy": [(x, y) for x in (-1.5, 1.5) for y in (-4.5, -1.5, 1.5, 4.5)], "eccentricity_in": 12.0, "claimed_C_elastic": 1.5336},
        ashrae_lp_w101_spec={"L_w_in_dB": 72.0, "silencer_IL_dB": 34.0, "L_w_regen_dB": 52.0, "Q_directivity": 2.0, "distance_r": 12.0, "surface_area_S": 2600.0, "alpha_bar": 0.25, "units": "IP", "claimed_L_w_out_dB": 38.0, "claimed_L_p_dB": 29.74},
        ashrae_nc_w101_spec={"octave_Lp_dB": [68.32, 59.00, 47.36, 40.31, 40.24, 38.30, 35.46, 32.12], "claimed_NC": 39.27, "source_levels_dB": [35.0, 35.0], "claimed_log_sum_dB": 70.0},
        robon_score_w101_spec={"alpha": 0.4, "beta": 10.0, "multiset": [{"answer": "42", "reward": 0.72}, {"answer": "99", "reward": 3.50}]},
        robon_route_w101_spec={"alpha": 0.4, "beta": 10.0, "committed": [{"answer": "42", "reward": 0.72}, {"answer": "42", "reward": 0.75}, {"answer": "17", "reward": 0.80}], "candidate_heads": [{"model_id": "m1", "answer": "42", "reward": 0.78}, {"model_id": "m2", "answer": "99", "reward": 0.88}], "claimed_selected_model": "m2"},
        aisc_f2_w102_spec={"F_y_ksi": 50.0, "E_ksi": 29000.0, "Z_x_in3": 101.0, "S_x_in3": 88.9, "I_y_in4": 40.1, "C_w_in6": 3040.0, "J_in4": 1.24, "h_o_in": 17.4, "r_y_in": 1.65, "L_b_ft": 12.0, "C_b": 1.6667, "claimed_Mn_kip_ft": 552.13},
        aisc_f3_w102_spec={"F_y_ksi": 50.0, "E_ksi": 29000.0, "b_f_in": 14.5, "t_f_in": 0.710, "Z_x_in3": 157.0, "S_x_in3": 143.0, "M_max": 1.0, "M_A": 0.75, "M_B": 1.0, "M_C": 0.75, "claimed_Cb": 1.0, "claimed_Mn_flb_kip_ft": 654.17, "claimed_flange_compact": True},
        b313_wall_w102_spec={"P_psig": 1200.0, "D_od_in": 8.625, "S_psi": 18900.0, "E_quality": 1.0, "W_weld": 1.0, "temp_F": 500.0, "material_class": "ferritic", "c_allowance_in": 0.125, "mill_tol_frac": 0.125, "t_nom_in": 0.406, "claimed_passes": True},
        b313_sif_w102_spec={"S_c_psi": 20000.0, "S_h_psi": 18900.0, "N_cycles": 100000.0, "F_a_lbf": 1500.0, "M_i_in_lbf": 250000.0, "M_o_in_lbf": 160000.0, "M_t_in_lbf": 60000.0, "A_p_in2": 12.7627, "Z_in3": 24.5139, "i_i": 1.7668, "i_o": 1.4724, "claimed_S_E_psi": 12468.22, "claimed_S_A_psi": 29725.00, "claimed_passes": True},
        betastop_e_w102_spec={"n_leader": 25, "n_runner": 15, "epsilon": 0.05, "claimed_stop": True},
        betastop_budget_w102_spec={"vote_stream": [(k, 0) for k in range(1, 41)], "K_cap": 40, "c_cost": 0.001, "sigma": 1.0, "alpha_loss": 1.0, "theta_1": 0.20, "claimed_eps_star": 0.05, "claimed_samples_used": 40},
        aci318_scwb_w103_spec={"sum_M_nc_kip_ft": 1040.0, "A_s_top_in2": 5.0, "A_s_bot_in2": 4.0, "A_s_slab_in2": 1.2, "b_w_in": 20.0, "d_in": 21.5, "f_c_psi": 5000.0, "f_y_psi": 60000.0, "claimed_sum_M_nb_kip_ft": 895.15, "claimed_req_M_nc_kip_ft": 895.15, "claimed_passes": True},
        aci318_joint_w103_spec={"b_c_in": 24.0, "h_c_in": 24.0, "b_w_in": 20.0, "x_in": 12.0, "f_c_psi": 5000.0, "f_y_psi": 60000.0, "A_s_top_in2": 5.0, "A_s_bot_in2": 4.0, "V_col_kips": 91.36, "col_continuous": True, "beam_continuous": True, "transverse_confined": False, "claimed_Vu_kips": 465.40, "claimed_gamma": 20.0, "claimed_phi_Vn_kips": 692.40, "claimed_passes": True},
        ashrae170_vent_w103_spec={"space_type": "AIIR", "volume_ft3": 2250.0, "oa_cfm": 75.0, "total_basis_cfm": 75.0, "recirc_room_unit_used": True, "all_exhaust_directly_outdoors": False, "claimed_passes": True},
        ashrae170_orifice_w103_spec={"supply_cfm": 2000.0, "exhaust_cfm": 100.0, "return_cfm": 1800.0, "A_eff_ft2": 0.50, "required_sign": "positive", "claimed_dp_inwg": 0.00766, "claimed_passes": True},
        split_alloc_w103_spec={"generators": [{"p": 0.25, "c": 1.0, "w": 0.5}, {"p": 0.65, "c": 8.0, "w": 0.5}], "budget_B": 4.0, "tau": 0.85, "f": 0.15, "c_v": 0.25, "k": 1, "use_verifier_at_n1": True, "claimed_S": 0.2125, "claimed_optimal": True},
        split_reverify_w103_spec={"p_gen": 0.25, "tau": 0.45, "kappa_c": 10.0, "f": 0.25, "kappa_w": 0.5, "budget_B": 12.0, "c_gen": 1.0, "c_v": 0.5, "k_votes": 3, "claimed_improves_over_k1": True, "claimed_S_k": 0.4000},
        mo_kae_w104_spec={"phi_deg": 32.0, "delta_deg": 16.0, "beta_w_deg": 0.0, "i_deg": 15.0, "gamma_kN_m3": 18.0, "H_m": 6.0, "k_h": 0.35, "k_v": 0.0, "claimed_K_AE": 0.8663, "claimed_valid": True},
        mo_stability_w104_spec={"H_m": 6.0, "B_m": 4.0, "W_wall_kN_m": 450.0, "x_w_m": 2.0, "y_cg_m": 2.4, "phi_base_deg": 30.0, "delta_deg": 17.5, "P_A_kN_m": 79.74, "P_AE_kN_m": 123.04, "k_h": 0.20, "k_v": 0.15, "non_concurrence_case": 1, "claimed_Mo_kN_m": 342.69, "claimed_FS_slide": 1.732},
        nfpa14_hw_w104_spec={"nps_in": "4", "flow_gpm": 500.0, "length_eq_ft": 120.0, "system_type": "dry", "claimed_C": 120.0, "claimed_d_in": 4.000, "claimed_pf_total_psi": 28.94},
        nfpa14_prv_w104_spec={"n_standpipes": 3, "fully_sprinklered": True, "elevation_ft": 240.0, "friction_loss_psi": 9.85, "claimed_flow_gpm": 1000.0, "claimed_base_pressure_psi": 109.85, "claimed_prv_required": False},
        circuit_routing_w104_spec={"steps": [{"id": "step3", "q0": {"A": 0.90, "B": 0.10}, "q1_list": [{"A": 0.88, "B": 0.12}, {"A": 0.92, "B": 0.08}, {"A": 0.89, "B": 0.11}, {"A": 0.91, "B": 0.09}]}, {"id": "step4", "q0": {"A": 0.85, "B": 0.15}, "q1_list": [{"A": 0.10, "B": 0.90}, {"A": 0.25, "B": 0.75}, {"A": 0.50, "B": 0.50}, {"A": 0.15, "B": 0.85}]}], "claimed_top_step_id": "step3", "claimed_formal_certificate": True},
        circuit_family_w104_spec={"families": [{"id": "f1", "votes": {"A": 100}}, {"id": "f2", "votes": {"B": 2}}, {"id": "f3", "votes": {"B": 2}}], "kappa": 2.0, "alpha": 0.05, "theta_stop": 0.90, "claimed_winner": "A", "claimed_stop": True},
        aci226_vc_w105_spec={"c1_in": 24.0, "c2_in": 24.0, "d_in": 16.0, "b0_in": 160.0, "f_c_psi": 4000.0, "column_location": "interior", "claimed_lambda_s": 1.0, "claimed_phi_vc_psi": 189.74},
        aci226_moment_w105_spec={"c1_in": 24.0, "c2_in": 24.0, "d_in": 16.0, "f_c_psi": 4000.0, "V_u_kips": 380.0, "M_sc_kip_ft": 220.0, "claimed_vu_psi": 148.44, "claimed_Jc_in4": 163840.0, "claimed_passes": True},
        ashrae_sdof_w105_spec={"f_d_rpm": 600.0, "delta_st_in": 0.15, "zeta": 0.05, "min_isolation_eff_pct": 80.0, "claimed_T": 0.35, "claimed_isolating": True},
        ashrae_floor_w105_spec={"delta_rated_in": 1.0, "load_actual_lb": 1500.0, "load_rated_lb": 2500.0, "delta_floor_in": 0.25, "min_floor_ratio": 5.0, "claimed_fn_hz": 187.6, "claimed_floor_ok": True},
        dora_dir_w105_spec={"prm_rewards": [0.70] * 6, "embeddings": [[1.0, 0.0]] * 5 + [[0.0, 1.0]], "N_budget": 64, "T_b": 1.0, "T_s": 0.05, "claimed_alloc": [11, 11, 11, 11, 11, 11]},
        dora_proj_w105_spec={"weights": [0.55, 0.30, 0.10, 0.05], "N_budget": 16, "kappa": 2.0, "true_probs": [0.0, 0.25, 0.15, 0.05], "claimed_alloc": [11.2, 5.2, 0.4, -0.8]},
        aisc_g21_w106_spec={"h_in": 60.0, "t_w_in": 0.375, "F_y_ksi": 50.0, "is_rolled_i": False, "a_in": 90.0, "claimed_phi_v": 1.00, "claimed_phi_Vn_kips": 300.35},
        aisc_g22_w106_spec={"h_in": 60.0, "t_w_in": 0.375, "a_in": 90.0, "F_y_ksi": 50.0, "is_end_panel": True, "claimed_tfa_permitted": True, "claimed_Cv2": 0.444961, "claimed_phi_Vn_kips": 370.73},
        nfpa92_door_w106_spec={"W_ft": 3.0, "H_ft": 7.0, "d_ft": 0.25, "F_dc_lbf": 12.0, "delta_P_inwg": 0.35, "sprinklered": False, "ceiling_height_ft": 15.0, "claimed_F_lbf": 19.11, "claimed_min_delta_P_inwg": 0.05, "claimed_pass": True},
        nfpa92_stack_w106_spec={"H_ft": 240.0, "T_o_F": 10.0, "T_s_F": 70.0, "bottom_margin_inwg": 0.10, "claimed_delta_P_stack_inwg": 157.17, "claimed_single_point_ok": True},
        mars_cert_w106_spec={"N_total": 512, "delta": 0.05, "active_samples": [{"answer": "A", "w": 1.0, "q": 0.30}] * 136 + [{"answer": "B", "w": 1.0, "q": 0.30}] * 136, "completed_votes": {"A": 120.0, "B": 20.0}, "claimed_stop": True, "claimed_epsilon": 0.0},
        mars_cal_w106_spec={"gamma_warmup": 0.55, "n_elig": 16, "active_samples": [{"answer": "A", "w": 1.0, "q": 0.50}] * 200 + [{"answer": "B", "w": 1.0, "q": 0.50}] * 72, "completed_votes": {"A": 0.0, "B": 28.0}, "z_ucb": 1.0, "claimed_gamma_used": 0.40, "claimed_stop": True},
        asce722_qz_w107_spec={"z_ft": 25.0, "exposure": "C", "V_mph": 120.0, "z_elev_ft": 500.0, "claimed_q_z_psf": 29.0699},
        asce722_cc_w107_spec={"q_h_psf": 34.1999, "zone": "3", "A_e_ft2": 50.0, "enclosure": "partially_enclosed", "K_d": 0.85, "claimed_GC_p": -3.0286, "claimed_GC_pi": 0.18, "claimed_p_psf": -54.65},
        c57110_factors_w107_spec={"harmonics": {1: 1.0, 5: 0.22, 7: 0.11, 11: 0.07, 13: 0.055, 17: 0.035, 19: 0.028}, "I_rms_over_I_R": 0.70, "claimed_F_HL": 2.080087, "claimed_F_HL_STR": 4.245076},
        c57110_derating_w107_spec={"kVA_rated": 1000.0, "F_HL": 4.245076, "P_EC_R_pu": 0.1005, "transformer_type": "dry_type", "claimed_I_max_pu": 0.966540, "claimed_kVA_derated": 966.54},
        ct_ucb_w107_spec={"hat_risk": 0.10, "epsilon": 0.15, "delta": 0.05, "n_cal": 40, "grid_size": 10, "claimed_ucb_risk": 0.10, "claimed_certified": True},
        ct_fpr_w107_spec={"I_incorrect": 20.0, "C_correct": 80.0, "p_i": 0.10, "p_c": 0.40, "claimed_FPR_new": 0.20, "claimed_preserved": True},
        asme8_ug27_w108_spec={"P_psi": 250.0, "D_nom_in": 72.0, "S_psi": 20000.0, "E_joint": 0.85, "CA_in": 0.125, "geometry": "cylinder", "claimed_t_req_in": 0.451562, "claimed_t_nom_min_in": 0.534125, "claimed_E_used": 1.00},
        asme8_ug32_w108_spec={"P_psi": 250.0, "D_nom_in": 72.0, "S_psi": 20000.0, "E_head": 0.85, "CA_in": 0.125, "head_type": "torispherical_fd", "t_nom_supplied_in": 0.657032, "claimed_t_req_in": 0.532032, "claimed_MAWP_psi": 250.0},
        en16798_sfp_w108_spec={"V_dot_m3s": 10.0, "delta_P_tot_Pa": 1200.0, "eta_fan": 0.72, "eta_motor": 0.92, "eta_drive": 0.95, "eta_vfd": 0.96, "system_type": "VAV", "PD_credit_inwg": 0.0, "claimed_SFP_W_m3s": 1200.0, "claimed_SFP_class": "SFP3", "claimed_opt2_bhp_limit": 19.9175, "claimed_opt2_pass": False},
        fan_affinity_w108_spec={"V1": 10.0, "dP1": 1200.0, "P1": 16666.6667, "N_ratio": 0.80, "rho1": 1.20, "rho2": 1.00, "claimed_dP2": 768.0, "claimed_P2": 10666.67},
        paccf_elim_w108_spec={"b_m": 70.0, "n_m": 1000, "b_j": 76.0, "n_j": 1000, "sigma": 2.0, "L_bias": 3.0, "num_arms": 6, "delta": 0.05, "epsilon": 0.5, "claimed_can_prune": True, "claimed_u_dist_m": 0.397933},
        paccf_frontier_w108_spec={"cal_scores": [0.0]*10 + [2.0]*5, "Q": 0.95, "candidate_scores": {"cand_A_bad1": 82.0, "cand_B_bad2": 80.0, "cand_C_valid": 76.0, "cand_D_far": 70.0}, "epsilon": 0.0, "claimed_tau_q": 8.0, "claimed_kept_keys": ["cand_A_bad1", "cand_B_bad2"]},
        aci25_straight_w109_spec={"d_b_in": 1.0, "f_y_psi": 80000.0, "f_c_psi": 4000.0, "cb_plus_ktr_over_db": 3.5, "bar_size_num": 8, "is_top_bar": True, "psi_e": 1.0, "lambda_conc": 1.0, "splice_class": "B", "claimed_ld_in": 40.5223, "claimed_lap_in": 52.6790},
        aci25_hook_w109_spec={"d_b_in": 1.0, "f_y_psi": 60000.0, "f_c_psi": 4000.0, "psi_e": 1.0, "psi_r": 1.6, "psi_o": 1.25, "claimed_ldh_in": 18.9737},
        nec250_egc_w109_spec={"ocpd_amps": 800.0, "phase_min_size": "350", "phase_actual_size": "350", "upsize_reason": "none", "num_parallel_raceways": 3, "claimed_egc_per_raceway": "4", "claimed_req_cmil": 35200.0},
        nec250_gec_w109_spec={"phase_size_per_set": "350", "parallel_sets": 3, "electrode_type": "general", "claimed_gec_cu": "1/0"},
        agrapa_pos_w109_spec={"delta_hat_plus": 0.50, "tau2_hat": 0.01, "sigma2_hat": 0.05, "J_g": 10, "gamma_g": 0.01, "Y_g": -1.0, "delta_0": 0.0, "eps": 0.001, "updates_per_task": 10, "claimed_lambda_g": 1.818182, "claimed_factor": -0.818182},
        agrapa_depth_w109_spec={"task_rollouts": [[1, 1, 0, 1], [0, 0, 1, 0], [1, 0, 0, 0], [1, 1, 1, 0]], "c0_over_c1": 10.0, "delta_0": 0.0, "claimed_J_general": 40.0, "claimed_J_ea": 10.9545, "claimed_loss_bound_pct": 0.1},
        aci24_defl_w110_spec={"L_in": 288.0, "b_in": 14.0, "d_in": 29.625, "As_prime_in2": 0.40, "I_g_in4": 38229.33, "I_cr_in4": 14203.4, "M_cr_kip_ft": 94.45, "M_D_kip_ft": 105.60, "M_DL_kip_ft": 192.00, "Ec_psi": 3604996.5, "w_D_klf": 1.4667, "w_L_klf": 1.20, "duration_months": 60.0, "limit_case": "attached_likely_damaged", "claimed_Ie_D_in4": 31392.3, "claimed_delta_inc_in": 0.8881, "claimed_pass_limit": False},
        ec2_creep_w110_spec={"f_ck_MPa": 30.0, "RH_pct": 80.0, "h0_mm": 225.0, "t0_days": 28.0, "L_mm": 5000.0, "M_qp_kNm": 38.42, "M_cr_kNm": 21.995, "inv_r_m_LT_per_mm": 3.2295e-6, "inv_r_cs_LT_per_mm": 6.3337e-7, "claimed_Ec_eff_MPa": 32836.57, "claimed_a_cs_mm": 1.646},
        ipc11_drain_w110_spec={"roof_area_ft2": 3000.0, "rainfall_in_per_hr": 4.0, "adjacent_wall_areas_ft2": [2000.0], "piping_mode": "horiz_1_4", "claimed_A_eff_ft2": 3000.0, "claimed_Q_gpm": 124.80, "claimed_pipe_size_in": 4.0},
        ipc1108_scupper_w110_spec={"roof_area_ft2": 6000.0, "rainfall_in_per_hr": 4.0, "scupper_width_in": 12.0, "scupper_height_in": 6.0, "d_s_in": 2.0, "primary_flow_credit_gpm": 100.0, "claimed_d_h_in": 6.933, "claimed_rain_load_psf": 46.45, "claimed_width_compliant": True},
        vrr_stop_w110_spec={"b_prior": 0.803, "S_k": 2, "M": 8, "rho_0": 0.358, "rho_1": 0.077, "alpha": 0.051, "beta": 0.949, "tau": 0.0, "B_k": 0.02, "J_min": 0.15, "heldout_J": 0.033, "claimed_action": "REPAIR"},
        vrr_guard_w110_spec={"M": 8, "delta": 0, "K_max": 5, "rho_0": 0.358, "rho_1": 0.609, "S_incumbent": 6, "S_candidate": 6, "claimed_replace": True, "max_allowed_1rd_tail": 0.05},
        ec3_temp_w111_spec={"mu_0": 0.80, "section_class": 1, "instability_governs": False, "claimed_theta_cr_c": 538.0},
        ul_sfrm_w111_spec={"W1_plf": 26.0, "d_in": 12.22, "b_f_in": 6.49, "t_w_in": 0.23, "A_in2": 7.65, "exposure": "3_sided_contour", "W2_over_D2": 0.80, "h2_in": 1.00, "claimed_D_in": 49.94, "claimed_h1_in": 0.8564},
        nfpa72_bat_w111_spec={"I_standby_A": 0.22, "I_alarm_A": 5.64, "T_standby_hr": 24.0, "is_evacs_voice": False, "nfpa72_edition": 2022, "claimed_C_ah": 6.9000, "claimed_sla_ah": 7.0},
        nfpa72_nac_w111_spec={"I_total_A": 1.76, "L_one_way_ft": 400.0, "awg": 16, "stranding": "solid", "V_start_vdc": 24.0, "V_min_vdc": 16.0, "method": "lumped", "claimed_V_drop": 3.4426, "claimed_V_end": 17.1149, "claimed_pass_eol": True},
        bptd_dec_w111_spec={"votes_matrix": [[1]*10 for _ in range(7)] + [[0,0,0,0,0,0,0,0,0,1],[0,0,0,0,0,0,0,0,1,0],[0,0,0,0,0,0,0,1,0,0],[0,0,0,0,0,0,1,0,0,0],[0,0,0,0,0,1,0,0,0,0]], "mode": "family", "families": ["bloc"]*7 + ["ind1","ind2","ind3","ind4","ind5"], "claimed_N_eff": 12.0, "claimed_q0_winner": 1},
        bptd_vi_w111_spec={"votes_matrix": [[1]*10 for _ in range(7)] + [[0,0,0,0,0,0,0,0,0,1],[0,0,0,0,0,0,0,0,1,0],[0,0,0,0,0,0,0,1,0,0],[0,0,0,0,0,0,1,0,0,0],[0,0,0,0,0,1,0,0,0,0]], "num_options": 4, "mode": "family", "families": ["bloc"]*7 + ["ind1","ind2","ind3","ind4","ind5"], "claimed_top_agent_idx": 0, "claimed_q0_truth": 1},
        nds_col_w112_spec={"b_actual_in": 5.5, "d_actual_in": 5.5, "L_in": 144.0, "K_e": 1.0, "Fc_star_psi": 1000.0, "E_min_prime_psi": 580000.0, "material": "sawn_lumber", "claimed_C_P": 0.8602, "claimed_P_allow_lb": 26020.7},
        nds_beam_w112_spec={"b_actual_in": 1.5, "d_actual_in": 9.25, "lu_in": 144.0, "Fb_star_psi": 990.0, "E_min_prime_psi": 580000.0, "claimed_C_L": 0.8403, "claimed_M_allow_lb_ft": 2310.8},
        acoustics_tl_w112_spec={"elements": [(6.50, 56.0), (2.52, 32.0), (0.03, 15.0)], "spl_levels_db": [70.0, 70.0], "claimed_TL_comp_db": 49.18, "claimed_L_tot_db": 140.0},
        acoustics_rt60_w112_spec={"volume": 144.0, "total_surface_area": 180.0, "alpha_bar": 0.50, "units": "SI", "claimed_rt60_s": 0.2576, "claimed_formula_used": "sabine"},
        fourdelta_budget_w112_spec={"delta_hat": 0.20, "m_stages": 4, "empirical_mean": 22.0, "budget_iters": 17, "claimed_expected_iters": 17.0, "claimed_zone": "PRACTICAL"},
        fourdelta_timeout_w112_spec={"delta_hat": 0.50, "epsilon": 0.01, "m_stages": 4, "claimed_k_max": 10},
        aci17_breakout_w113_spec={"h_ef_in": 2.25, "fc_psi": 4000.0, "anchor_type": "post_installed", "cracked": False, "A_Nc_in2": 43.03125, "c_a_min_in": 3.0, "c_ac_in": 5.0, "n_anchors": 1, "supp_reinf": False, "anchor_category": 1, "claimed_N_cb_lb": 4638.03},
        aci17_pryout_w113_spec={"h_ef_in": 2.25, "N_cp_lb": 3130.67, "N_ua_lb": 1000.0, "phi_N_n_lb": 2034.94, "V_ua_lb": 1300.0, "claimed_V_cp_lb": 6261.34, "claimed_interaction_pass": False},
        ashrae21_huebscher_w113_spec={"a_m": 0.80, "b_m": 0.20, "Q_m3_s": 1.0, "L_m": 30.0, "eps_m": 0.00009, "temp_c": 20.0, "altitude_m": 0.0, "claimed_d_e_m": 0.3200, "claimed_dp_f_pa": 148.91},
        ashrae21_altitude_w113_spec={"altitude_m": 1609.344, "temp_c": 20.0, "V1_m_s": 9.94718, "C0_fitting": 0.25, "A1_over_A2": 4.0 / 9.0, "claimed_Pv1_pa": 59.57, "claimed_dp_s_regain_pa": -15.14},
        csc_budget_w113_spec={"k_classes": 4, "delta_margin": 0.25, "epsilon": 0.05, "claimed_n_min": 96},
        csc_snr_w113_spec={"vote_counts": [14, 4, 2], "snr_accept_threshold": 0.25, "claimed_snr": 0.446429},
        aiscJ_bolt_w114_spec={"d_b_in": 0.75, "n_bolts": 4, "V_u_kips": 60.0, "T_u_kips": 72.0, "bolt_group": "120", "thread_cond": "N", "claimed_F_nt_prime_ksi": 60.412},
        aiscJ_weld_w114_spec={"F_EXX_ksi": 70.0, "weld_leg_in": 5.0 / 16.0, "L_long_in": 12.0, "L_trans_in": 8.0, "claimed_phi_R_n_kips": 167.03},
        iec60909_tx_w114_spec={"S_rT_kva": 1000.0, "U_n_lv_v": 400.0, "u_kr_pct": 6.0, "P_krT_kw": 10.5, "c_max_lv": 1.05, "S_kQ_mva": 250.0, "c_max_grid": 1.10, "R_Q_over_X_Q": 0.10, "claimed_Ik_pp_ka": 23.5377},
        iec60909_peak_w114_spec={"Ik_pp_ka": 25.0, "R_over_X": 0.10, "busbar_spacing_m": 0.20, "claimed_ip_ka": 35.355, "claimed_force_n_per_m": 1250.0},
        toolchain_noisyor_w114_spec={"step_risks": [0.85, 0.05, 0.03, 0.02, 0.02], "cal_scores": [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.52, 0.55, 0.58, 0.60, 0.65, 0.68, 0.72, 0.78, 0.85, 0.90], "cal_failures": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1], "alpha": 0.10, "lambda_grid": [0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90], "claimed_S_traj": 0.02, "claimed_accept": True},
        toolchain_drift_w114_spec={"cal_embeddings": [[0.05, 0.04], [0.10, 0.08], [0.12, 0.10], [0.15, 0.12], [0.18, 0.14], [0.20, 0.15], [0.22, 0.18], [0.25, 0.20], [0.27, 0.22], [0.30, 0.25]], "query_mean": [1.8, 1.5], "bandwidth_h": 0.25, "L_hat": 4.4721, "m_grid": 10, "delta": 0.05, "alpha": 0.10, "claimed_Delta_hat": 0.5607},
        asce7_elf_w115_spec={"S_DS": 1.00, "S_D1": 0.60, "S_1": 0.65, "T_s": 1.30, "T_L": 8.0, "R": 8.0, "I_e": 1.0, "weights_kips": [600.0, 600.0, 600.0, 450.0], "heights_ft": [15.0, 27.0, 39.0, 51.0], "claimed_roof_F_kips": 41.636},
        asce7_drift_w115_spec={"delta_max_in": 2.35, "delta_min_in": -0.15, "C_d": 5.5, "I_e": 1.25, "delta_xe_lower_in": 0.42, "delta_xe_upper_in": 0.88, "story_height_in": 144.0, "risk_category": 3, "claimed_A_x": 3.1695, "claimed_story_drift_in": 2.5300, "claimed_drift_pass": False},
        nfpa13_pipe_w115_spec={"Q_gpm": 150.0, "nominal_size_in": 2.0, "straight_length_ft": 50.0, "fitting_eq_len_c120_ft": 20.0, "system_type": "dry_steel", "claimed_p_psi_per_ft": 0.19894, "claimed_total_loss_psi": 13.93},
        nfpa13_kfactor_w115_spec={"K_factor": 5.6, "design_density_gpm_ft2": 0.10, "coverage_area_ft2": 130.0, "elevation_ft": 25.0, "friction_loss_to_riser_psi": 6.10, "claimed_P_head_psi": 5.39},
        evidencetree_elond_w115_spec={"claim_index": 5, "alpha": 0.10, "supported_count_at_activation": 0, "log_e_value": 5.20, "mode": "e-lond", "claimed_threshold_log_e": 4.9205, "claimed_supported": True, "pending_count_if_sabotaged": 2},
        evidencetree_ledger_w115_spec={"terminal_log_e_factors": [-1.15, -0.60, 2.90], "alpha_i": 0.060793, "claimed_cumulative_log_e": 2.90, "claimed_supported": True},
        geotech_bearing_w116_spec={"B_m": 2.0, "L_m": 2.0, "D_f_m": 1.5, "c_kpa": 10.0, "phi_deg": 32.0, "gamma_kn_m3": 18.0, "gamma_sat_kn_m3": 20.5, "D_w_m": 2.5, "method": "vesic", "claimed_N_gamma": 22.0225, "claimed_qu_kpa": 2267.38},
        geotech_consol_w116_spec={"H0_m": 4.0, "e0": 0.85, "C_c": 0.36, "C_r": 0.06, "sigma0_eff_kpa": 80.0, "sigma_p_eff_kpa": 130.0, "delta_sigma_kpa": 100.0, "claimed_Sc_mm": 316.29},
        iso6946_uvalue_w116_spec={"layers": [(0.015, 0.50), (0.100, 0.035), (0.200, 0.80)], "heat_flow": "horizontal", "claimed_U_si": 0.31876, "claimed_U_ip": 1.71697},
        iso13788_mold_w116_spec={"T_i_c": 20.0, "RH_i_pct": 60.0, "T_e_c": -5.0, "R_layers_si": 0.330, "claimed_T_si_c": 13.50, "claimed_f_Rsi": 0.7400, "claimed_condensation_risk": False},
        caps_cost_w116_spec={"N_prime": 16, "f_finalist": 4, "T1_cost": 120.0, "T2_cost": 1000.0, "rescue_flag": 1, "claimed_total_cost": 10960.0},
        caps_stagec_w116_spec={"comparisons": [("A", "B", 1.0, 0.01), ("A", "C", 0.0, 2.0 / 3.0), ("B", "C", 1.0, 2.0 / 3.0)], "S_c_plus": 2.0 / 9.0, "nu_c_plus": 2, "S_c_min": 4.0 / 9.0, "claimed_winner": "A", "claimed_rescue_triggered": True},
        hydraulics_jump_w117_spec={"b_width": 10.0, "y1_depth": 1.0, "n_manning": 0.013, "slope_S": 0.02, "units": "us", "claimed_Q": 96.3350, "claimed_delta_E": 3.0007},
        muskingum_w117_spec={"K_hr": 12.0, "X_weight": 0.25, "dt_hr": 4.0, "I_curr": 100.0, "I_next": 500.0, "O_curr": 100.0, "claimed_O_next": 63.6364},
        lighting_lumen_w117_spec={"L_m": 12.0, "W_m": 8.0, "H_ceil_m": 3.0, "H_wp_m": 0.85, "E_req_lux": 500.0, "Phi_lum_lm": 4000.0, "UF": 0.76, "LLMF": 0.80, "LSF": 1.00, "LMF": 0.89, "RSMF": 0.95, "P_lum_W": 32.0, "lpd_limit_w_ft2": 0.61, "claimed_K": 1.6000, "claimed_N_int": 16, "claimed_lpd_w_ft2": 8.000},
        point_cos3_w117_spec={"I_cd": 1500.0, "h_m": 2.5, "r_m": 2.0, "claimed_Eh_lux": 187.4085},
        pets_greedy_w117_spec={"thetas": {"easy": 0.90, "medium": 0.70, "hard": 0.60}, "probs": {"easy": 1.0 / 3.0, "medium": 1.0 / 3.0, "hard": 1.0 / 3.0}, "budgets": {"easy": 4, "medium": 6, "hard": 4}, "max_avg_budget": 5.0},
        pets_kl_w117_spec={"thetas": {"easy": 0.90, "medium": 0.70, "hard": 0.60}, "observed_shares": {"easy": 1.0 / 3.0, "medium": 1.0 / 3.0, "hard": 1.0 / 3.0}, "mode": "online", "l1_tol": 0.08},
        aashto_ssd_w118_spec={"V_design": 60.0, "G_decimal": -0.04, "e_decimal": 0.06, "f_side": 0.12, "R_design": 1400.0, "units": "us", "S_for_hso": 615.0, "claimed_ssd": 187.64, "claimed_R_min": 157.48, "claimed_hso": 0.2571},
        aashto_vert_w118_spec={"curve_type": "crest", "S_sight": 425.0, "G1_pct": 1.5, "G2_pct": -2.0, "units": "us", "claimed_L": 292.95, "claimed_branch": "S<=L"},
        water_settling_w118_spec={"d_m": 2.0e-4, "rho_p_kg_m3": 2650.0, "rho_w_kg_m3": 998.2, "mu_pa_s": 1.002e-3, "Q_m3_s": 0.08, "A_s_m2": 2.40, "claimed_vs_m_s": 0.035937, "claimed_eta": 1.00, "claimed_laminar_valid": True},
        epa_ct_w118_spec={"V_m3": 1200.0, "Q_m3_min": 8.0, "C_mg_L": 1.0, "CT_req": 112.0, "baffling_condition": "average", "k_prime_ln": 0.061676, "claimed_CT_calc": 150.0, "claimed_compliant": True, "claimed_log10_inact": 4.6257},
        csc_margin_w118_spec={"agent_probs": [{"A": 0.72, "B": 0.20, "C": 0.08}, {"A": 0.68, "B": 0.22, "C": 0.10}, {"A": 0.70, "B": 0.18, "C": 0.12}], "weights": [0.5, 0.3, 0.2], "epsilons": [0.30, 0.25, 0.20], "claimed_top1": "A", "claimed_certified": True},
        csc_policy_w118_spec={"cal_scores": [0.05, 0.08, 0.10, 0.12, 0.15, 0.18, 0.20, 0.22, 0.25, 0.28, 0.30, 0.33, 0.36, 0.40, 0.44, 0.48, 0.52, 0.58], "alpha": 0.05, "pooled_probs": {"A": 0.54, "B": 0.40, "C": 0.06}, "claimed_q_hat": 0.58, "claimed_action": "AUTOMATE"},
        elevator_uppeak_w119_spec={"N_floors": 12, "CC_rated": 17.0, "L_lifts": 4, "U_pop": 960.0, "d_f_m": 3.6, "v_m_s": 2.5, "t_f1_s": 4.2, "t_o_s": 1.8, "t_c_s": 3.1, "t_sd_s": 1.0, "t_p_s": 1.2, "load_factor": 0.80, "claimed_RTT_s": 138.10, "claimed_INT_s": 34.53, "claimed_HC5_pct": 12.31},
        elevator_sh_w119_spec={"N_floors": 12, "P_passengers": 13.6, "claimed_S": 13.6, "claimed_H": 12.0},
        nfpa54_lp_w119_spec={"load_btuh": 250000.0, "L_eq_ft": 100.0, "delta_H_inwc": 0.5, "gas_type": "propane", "pipe_ID_in": 1.049, "claimed_D_req_in": 1.3326, "claimed_Q_cap_cfh": 120.69},
        nfpa54_hp_w119_spec={"Q_cfh": 1500.0, "L_eq_ft": 200.0, "P1_psig": 5.0, "P2_psig": 3.5, "gas_type": "natural_gas", "pipe_ID_in": 1.049, "claimed_D_req_in": 1.3645, "claimed_Q_cap_cfh": 752.2},
        rcpac_eq6_w119_spec={"n_cal": 400, "delta_mass": 0.10, "K_sets": 7, "alpha": 0.05, "a_L": 0, "epsilon_tol": 0.10},
        rcpac_thm2_w119_spec={"emp_losses_sorted": [(0.2, 0.01), (0.5, 0.03), (0.7, 0.08), (0.9, 0.15)], "eta_n": 0.06, "epsilon_tol": 0.10, "lam_slope": 0.5, "t0_range": 0.25, "C0_margin": 0.5, "beta_exp": 1.0, "tau_star": 0.72, "b_n_small": 0.012, "exp_g_star": 0.35, "claimed_tau_hat": 0.70},
        iso10211_frsi_w120_spec={"clear_field_R_layers": 0.45, "area_m2": 10.0, "theta_i_c": 20.0, "RH_i_pct": 60.0, "theta_e_c": 0.0, "claimed_f_Rsi": 0.7903, "claimed_mould_pass": True},
        iso13788_glaser_w120_spec={"R_cum_to_interface": 3.037143, "R_total": 3.342143, "sd_1_m": 0.2250, "sd_2_m": 6.3000, "theta_i_c": 20.0, "RH_i_pct": 55.0, "theta_e_c": -5.0, "RH_e_pct": 85.0, "days_in_month": 31, "claimed_M_month_kg_m2": 0.001889},
        weir_villemonte_w120_spec={"weir_type": "rectangular", "H1_m": 0.50, "H2_m": 0.30, "L_m": 2.00, "n_contractions": 2, "C_w_si": 1.838, "claimed_Q_weir_m3s": 1.234679},
        modified_puls_w120_spec={"dt_s": 900.0, "I_t_m3s": 4.0, "I_next_m3s": 10.0, "S_t_m3": 1800.0, "O_t_m3s": 2.0, "storage_outflow_table": [(0.0, 0.0), (1800.0, 2.0), (3600.0, 4.5), (5400.0, 7.5), (7200.0, 11.0)], "claimed_SI_next_m3s": 20.0, "claimed_O_next_m3s": 7.7333},
        rltt_kl_w120_spec={"alpha_target": 0.275, "rho_kl": 0.02, "nominal_risk_t": 0.220, "claimed_certified": True},
        rltt_hb_w120_spec={"n_cal": 200, "k_errors": 30, "alpha_tilde_star": 0.192408, "delta_fwer": 0.05, "num_candidates": 5, "method": "bonferroni", "claimed_certified": True},
        pv_string_w121_spec={"V_oc_stc": 49.8, "V_mp_stc": 41.9, "beta_Voc_per_C": -0.0029, "beta_Vmp_per_C": -0.0035, "T_min_C": -15.0, "T_amb_max_C": 40.0, "dT_rise_C": 30.0, "V_sys_max": 1000.0, "V_mppt_min": 540.0, "N_s_design": 22, "claimed_V_oc_max": 968.51, "claimed_N_s_max": 22},
        pv_vdrop_w121_spec={"I_sc_A": 13.90, "I_mp_A": 13.13, "V_mp_string_V": 335.20, "L_oneway_m": 75.0, "R_ohm_per_m": 0.005242, "cond_ampacity_90C_A": 55.0, "CF_temp": 0.58, "AF_fill": 0.70, "cond_ampacity_75C_A": 50.0, "max_vdrop_pct": 2.0, "claimed_I_ocpd_A": 17.375, "claimed_dV_DC_V": 5.162},
        ergun_bed_w121_spec={"L_m": 0.70, "eps": 0.42, "d_p_m": 6.0e-4, "phi_s": 0.80, "v_s_m_s": 10.0 / 3600.0, "claimed_hL_m": 0.388992},
        backwash_rz_w121_spec={"L0_m": 0.70, "eps0": 0.42, "d_p_m": 6.0e-4, "phi_s": 0.80, "rho_p_kg_m3": 2650.0, "v_b_m_s": 60.0 / 3600.0, "v_t_m_s": 0.3234, "claimed_Le_m": 0.921720},
        twollm_llr_w121_spec={"xi_A": 0.70, "alpha": 0.05, "models": {"M1": (0.90, 0.65), "M2": (0.65, 0.92), "M3": (0.78, 0.78)}, "trace": [("M1", "B"), ("M1", "B")], "claimed_tau": 2, "claimed_decision": "B"},
        twollm_route_w121_spec={"xi_A": 0.70, "alpha": 0.05, "models": {"M1": (0.90, 0.65, 0.020, 1.0), "M2": (0.65, 0.92, 0.020, 1.0), "M3": (0.78, 0.78, 0.018, 0.9)}, "c_wait": 0.005, "rho_wait": 1.5, "trace_with_actions": [("M3", "B"), ("M3", None)]},
        prestress_friction_w122_spec={"P_pj_kips": 500.0, "mu": 0.20, "alpha_rad": 0.08, "K_per_ft": 0.0002, "l_px_ft": 50.0, "A_g_in2": 600.0, "I_g_in4": 125000.0, "e_in": 16.0, "f_ci_psi": 4500.0, "M_g_kip_ft": 625.0, "claimed_P_px_kips": 197.92},
        prestress_fiber_w122_spec={"stage": "transfer", "P_kips": 340.0, "M_kip_ft": 140.0, "A_in2": 420.0, "I_in4": 44000.0, "y_t_in": 12.0, "y_b_in": 18.0, "e_in": 11.0, "f_c_ref_psi": 4500.0, "claimed_f_top_psi": 2287.7, "claimed_f_bot_psi": -1407.8},
        scfm_acfm_air_w122_spec={"Q_scfm": 250.0, "P_gauge_psig": 100.0, "T_actual_F": 80.0, "D_in": 2.067, "L_ft": 300.0, "f_D": 0.02068, "claimed_Q_acfm": 38.154, "claimed_dp_psi": 71.30},
        isothermal_gas_w122_spec={"P1_bar_a": 60.0, "T_K": 288.15, "M_kg_mol": 0.01738, "Z": 0.90, "gamma": 1.30, "L_m": 50000.0, "D_m": 0.40, "m_dot_kg_s": 40.0, "f_D": 0.012, "claimed_P2_bar_a": 44.287, "claimed_incompressible_ok": True},
        gcarb_cal_w122_spec={"episodes_step_scores_and_harm": [[(0.10, 0.0)] for _ in range(9)], "grid": [-1.0, 0.0, 0.5, 1.0], "alpha": 0.05, "claimed_feasible": True},
        gcarb_obs_w122_spec={"alpha": 0.10, "p_harm": 0.40, "horizon_K": 10, "observed_per_step_rate": 0.10, "claimed_benign_exec_q": 0.50, "claimed_episode_safe": True},
        slope_bishop_w123_spec={"mode": "infinite_slope", "c_prime_kPa": 0.0, "phi_prime_deg": 30.0, "beta_deg": 20.0, "z_m": 3.0, "gamma_kN_m3": 20.0, "h_w_m": 3.0, "claimed_FS": 1.5863},
        terzaghi_piping_w123_spec={"G_s": 2.65, "e_void": 0.65, "i_exit": 0.25, "claimed_i_c": 2.5385},
        iec60949_cable_w123_spec={"I_sc_A": 25000.0, "t_s": 0.4, "conductor": "Al", "insulation": "XLPE", "selected_S_mm2": 120.0, "claimed_k": 143.0, "claimed_S_min_mm2": 110.57},
        ieee519_harmonics_w123_spec={"V_LL_kV": 13.8, "I_SC_A": 12500.0, "I_L_A": 400.0, "I_1_A": 150.0, "current_harmonics_A": {2: 5.0, 5: 20.0, 7: 14.0, 11: 8.0, 13: 5.5, 17: 3.5, 19: 2.5}, "claimed_TDD_pct": 18.06, "claimed_compliant": False},
        bbedge_eproc_w123_spec={"weights": [0.5, 0.3, 0.2], "stakes": [0.5, 0.5, 0.5], "y_obs": [0.30, 0.60, 0.85], "y_hat": [0.35, 0.55, 0.80], "tau": 0.0, "claimed_F": 1.131508},
        bbedge_eholm_w123_spec={"edge_evalues": {"A->B": 45.0, "B->C": 42.0, "A->C": 25.0, "C->A": 0.5}, "alpha": 0.05, "claimed_certified_edges": ["A->B", "B->C", "A->C"]},
        hx_ntu_ft_w124_spec={"C_h_W_K": 5250.0, "C_c_W_K": 6270.0, "T_hi_C": 160.0, "T_ci_C": 25.0, "U_W_m2K": 450.0, "A_m2": 18.0, "config": "1-2_shell_tube", "target_T_co_C": 110.0, "claimed_single_shell_feasible": True},
        ct_coc_w124_spec={"Q_circ_gpm": 1500.0, "T_hot_F": 95.0, "T_cold_F": 85.0, "T_wb_F": 75.0, "CoC": 5.0, "T_db_F": 90.0, "claimed_approach_F": -5.0, "claimed_blowdown_gpm": 2.55},
        aashto_fatigue_w124_spec={"category": "C", "delta_f_static_ksi": 5.80, "adtt_sl": 1000.0, "limit_state": "Fatigue_II", "claimed_factored_stress_ksi": 6.1712, "claimed_pass": False},
        ec3_miner_w124_spec={"delta_sigma_C_MPa": 80.0, "blocks": [{"delta_sigma_MPa": 75.0, "n_cycles": 800000.0}, {"delta_sigma_MPa": 50.0, "n_cycles": 4000000.0}, {"delta_sigma_MPa": 28.0, "n_cycles": 50000000.0}], "claimed_damage_D": 0.922792},
        bmagai_prune_w124_spec={"xi": [0.5, 0.5], "costs": [1.0, 4.0], "lower_bounds": {0: [0.80, 0.75], 1: [0.60, 0.60], 2: [0.85, 0.40]}, "upper_bounds": {0: [0.90, 0.85], 1: [0.85, 0.80], 2: [0.95, 0.50]}, "proposed_q": 2},
        bmagai_budget_w124_spec={"xi": [0.5, 0.5], "costs": [1.0, 4.0], "good_arm_means": [[0.90, 0.90], [0.80, 0.80], [0.70, 0.70]], "epsilon": 0.2, "b_scale": 209.0, "delta": 0.01, "cumulative_cost": 950.0, "claimed_k": 2},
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
        "WAVE72_PSYCHRO_ASHRAE_FAIL", "WAVE72_AASHTO_GEOMETRY_FAIL", "WAVE72_RATIONAL_SPLINE_FAIL", "WAVE72_RITE_OVERWRITE_FAIL",
        "WAVE73_MEP_ROUTING_FAIL", "WAVE73_LES_MESH_FAIL", "WAVE73_LV_CABLE_FAIL", "WAVE73_COMPACTION_LIVELOCK_HALT",
        "WAVE74_SHORING_ROOFDECK_FAIL", "WAVE74_MV_IEC60287_FAIL", "WAVE74_AACE_ROLLUP_FAIL", "WAVE74_UNCERTIFIED_ABORT_FAIL",
        "WAVE78_AISC_BLOCK_SHEAR_CAP_FAIL", "WAVE78_ACI318_BETA1_FAIL", "WAVE78_GEOTECH_KERN_LIFTOFF_FAIL", "WAVE78_NEC_3PH_VD_REACTANCE_FAIL", "WAVE78_IEEE141_XFMR_FAULT_FAIL", "WAVE78_NFPA13_DRY_PIPE_C_FAIL",
        "WAVE79_ASCE7_22_SEISMIC_CS_FLOOR_FAIL", "WAVE79_ASCE7_22_VERTICAL_K_FAIL", "WAVE79_NDS2024_TIMBER_CP_EMIN_FAIL", "WAVE79_ASME_VIII_HEAD_THICKNESS_FAIL", "WAVE79_ASME_B31_3_MILL_TOL_FAIL", "WAVE79_ASHRAE_HUEBSCHER_DE_FAIL",
        "WAVE80_NRCS_CN_UNGUARDED_IA_FAIL", "WAVE80_RATIONAL_SI_DIVISOR_FAIL", "WAVE80_INFINITE_SLOPE_SEEPAGE_FAIL", "WAVE80_FHWA_PILE_TOTAL_STRESS_FAIL", "WAVE80_IEEE80_TOUCH_STEP_SWAP_FAIL", "WAVE80_ISO9613_DB_ADDITION_FAIL",
        "WAVE81_IFC_LOCAL_PLACEMENT_SCALE_FAIL", "WAVE81_DXF_BULGE_AREA_FAIL", "WAVE81_AISC_J2_FILLET_WELD_FAIL", "WAVE81_JOUKOWSKY_ELASTIC_WAVE_FAIL", "WAVE81_PUMP_NPSHA_SUCTION_SIGN_FAIL", "WAVE81_NEC310_DERATING_OR_CAP_FAIL",
        "WAVE82_NEC110_26_CLEARANCE_FAIL", "WAVE82_DC_ALTITUDE_CFM_FAIL", "WAVE82_DATAHALL_FLOOR_LOAD_FAIL", "WAVE82_ACI318_LD_CAP_FAIL", "WAVE82_ACI318_PUNCHING_LAMBDAS_FAIL", "WAVE82_ASHRAE_COIL_LATENT_GLYCOL_FAIL",
        "WAVE83_NFPA13_FITTING_BORE_C_FAIL", "WAVE83_NFPA13_KFACTOR_7PSI_FLOOR_FAIL", "WAVE83_ASME_B31_3_LOOP_SIF_FAIL", "WAVE83_ASCE7_22_WIND_KD_GCPI_FAIL", "WAVE83_ASCE7_22_DRIFT_PDELTA_FAIL", "WAVE83_AISC_BLOCK_SHEAR_UBS_FAIL",
        "WAVE84_BUCKINGHAM_PI_BALANCE_FAIL", "WAVE84_IEEE1584_IARC_MIN_GOVERNING_FAIL", "WAVE84_IEEE1584_SHALLOW_CF_RECIPROCAL_FAIL", "WAVE84_NFPA70E_PPE_AND_UNIT_FAIL", "WAVE84_ASME_UG37_CORRODED_AREA_FAIL", "WAVE84_ASME_APP2_GASKET_SEATING_FAIL",
        "XLSX_FORMULA_DAG_OR_HARDCODE_ERROR", "NFPA20_CURVE_OR_CHURN_OVERPRESSURE", "NFPA20_DIESEL_DERATING_UNDERSIZED", "NFPA20_JOCKEY_STAGING_OR_MASKING_TRAP", "ASHRAE621_MULTIZONE_VRP_UNDERVENTILATION", "ASHRAE901_ERV_ERR_OR_LEAKAGE_VIOLATION",
        "WAVE86_TOOL_RECEIPT_OR_PRECONDITION_FAIL", "WAVE86_NEC430_FLC_NAMEPLATE_SWAP_FAIL", "WAVE86_NEC450_XFMR_OCPD_FAIL", "WAVE86_IEEE519_TDD_OR_THDV_FAIL", "WAVE86_AISC_J8_BASEPLATE_FAIL", "WAVE86_ACI318_CH17_ANCHOR_BREAKOUT_FAIL",
        "WAVE87_BIM_DXF_UNIT_SCALE_FAIL", "WAVE87_BIM_POLYGON_OR_Z_TOPOLOGY_FAIL", "WAVE87_ASCE7_22_CH13_FP_FAIL", "WAVE87_ASCE7_22_OMEGA0P_ANCHOR_FAIL", "WAVE87_API650_SHELL_THICKNESS_FAIL", "WAVE87_API650_ANNEX_E_ANCHORAGE_J_FAIL",
        "WAVE92_BIOT_LUMPED_CAPACITANCE_FAIL", "WAVE92_CRITICAL_INSULATION_RADIUS_FAIL", "WAVE92_DEWPOINT_CONDENSATION_FAIL", "WAVE92_AISC_F2_LTB_CB_MP_CAP_FAIL", "WAVE92_AISC_F2_LTB_ZONE3_FCR_FAIL", "WAVE92_CES_EPROCESS_STOP_FAIL",
        "WAVE93_ACI318_LD_CONFINEMENT_PSIG_FAIL", "WAVE93_ACI318_CLASSB_SPLICE_HOOK_FAIL", "WAVE93_IEEE485_DUTY_SECTION_FAIL", "WAVE93_IEEE485_KT_AGING_MARGIN_FAIL", "WAVE93_CODESTOP_DEGENERATION_LOOP_FAIL", "WAVE93_CODESTOP_PREMATURE_COMMIT_FAIL",
        "WAVE94_ASCE7_DIAPHRAGM_FPX_BOUNDS_FAIL", "WAVE94_ASCE7_COLLECTOR_OMEGA0_CHORD_FAIL", "WAVE94_ASHRAE_ALTITUDE_DENSITY_FAIL", "WAVE94_ASHRAE_COIL_BF_SHR_CONDENSATE_FAIL", "WAVE94_MARGINAL_GAIN_SCHEDULER_FAIL", "WAVE94_IDS_SIX_STATE_DISPOSITION_FAIL",
        "WAVE95_HEC22_MANNING_PARTIAL_PIPE_FAIL", "WAVE95_HDS5_CULVERT_HEADWATER_HGL_FAIL", "WAVE95_IEEE_C37112_IEC_CURVE_FAIL", "WAVE95_RELAY_CTI_COORDINATION_FAIL", "WAVE95_ADACOMPUTE_LAGRANGIAN_DUAL_FAIL", "WAVE95_ADACOMPUTE_BUDGET_FEASIBILITY_FAIL",
        "WAVE96_GEOTECH_BEARING_WT_FAIL", "WAVE96_GEOTECH_ECCENTRICITY_INCL_FAIL", "WAVE96_ASME_B313_ALLOWABLE_SA_FAIL", "WAVE96_ASME_B313_DISPLACEMENT_SE_FAIL", "WAVE96_COMPCRC_STAGE_CERT_FAIL", "WAVE96_COMPCRC_BUDGET_ALLOC_FAIL",
        "WAVE97_AISC_H1_INTERACTION_FAIL", "WAVE97_AISC_APP8_B1_CM_DAM_FAIL", "WAVE97_STEAM_DESUPERHEATER_BALANCE_FAIL", "WAVE97_STEAM_FLASH_THROTTLE_FAIL", "WAVE97_CEGIS_MONOTONIC_REGRESSION_FAIL", "WAVE97_CEGIS_REPAIR_SCORE_SELECTION_FAIL",
        "WAVE98_ACI318_SHEAR_SIZE_EFFECT_FAIL", "WAVE98_ACI318_VS_CAP_SPACING_FAIL", "WAVE98_IEEE_C5791_HOTSPOT_RISE_FAIL", "WAVE98_IEEE_C5791_AGING_FAA_LOL_FAIL", "WAVE98_TOOLTREE_UCT_BACKPROP_FAIL", "WAVE98_TOOLTREE_BIDIR_PRUNING_FAIL",
        "WAVE99_ACI318_BISCHOFF_IE_FAIL", "WAVE99_ACI318_CREEP_LIMIT_FAIL", "WAVE99_IEEE3002_7_MOTOR_DIP_FAIL", "WAVE99_IEEE3002_7_TORQUE_STALL_FAIL", "WAVE99_CGES_POSTERIOR_CALIB_FAIL", "WAVE99_CGES_EARLY_STOP_RISK_FAIL",
        "WAVE100_HYDROSTATIC_UPLIFT_BUOYANCY_FAIL", "WAVE100_UPLIFT_FS_ANCHOR_REQ_FAIL", "WAVE100_SPD_LEAD_INDUCTANCE_BIL_FAIL", "WAVE100_SPD_REFLECTION_MCOV_FAIL", "WAVE100_PRM_OPTIMAL_LLR_WEIGHT_FAIL", "WAVE100_PRM_CALIBRATED_VOTE_FAIL",
        "WAVE101_AISC_J38_BOLT_FNT_FAIL", "WAVE101_AISC_BOLT_ECCENTRIC_IC_FAIL", "WAVE101_ASHRAE_ROOM_LP_SILENCER_FAIL", "WAVE101_ASHRAE_NC_LOGSUM_FAIL", "WAVE101_ROBON_SCORE_SOFTMAX_FAIL", "WAVE101_ROBON_ONLINE_ROUTING_FAIL",
        "WAVE102_AISC_F2_LTB_FAIL", "WAVE102_AISC_F3_FLB_CB_FAIL", "WAVE102_ASME_B313_WALL_FAIL", "WAVE102_ASME_B313_SIF_FAIL", "WAVE102_BETASTOP_EPROCESS_FAIL", "WAVE102_BETASTOP_BUDGET_FAIL",
        "WAVE103_ACI318_SCWB_FAIL", "WAVE103_ACI318_JOINT_SHEAR_FAIL", "WAVE103_ASHRAE170_VENT_FAIL", "WAVE103_ASHRAE170_ORIFICE_FAIL", "WAVE103_SPLIT_ALLOC_FAIL", "WAVE103_SPLIT_REVERIFY_FAIL",
        "WAVE104_MO_KAE_FAIL", "WAVE104_MO_STABILITY_FAIL", "WAVE104_NFPA14_HW_FAIL", "WAVE104_NFPA14_PRV_FAIL", "WAVE104_CIRCUIT_ROUTING_FAIL", "WAVE104_CIRCUIT_FAMILY_FAIL",
        "WAVE105_ACI226_VC_FAIL", "WAVE105_ACI226_MOMENT_FAIL", "WAVE105_ASHRAE_SDOF_FAIL", "WAVE105_ASHRAE_FLOOR_FAIL", "WAVE105_DORA_DIR_FAIL", "WAVE105_DORA_PROJ_FAIL",
        "WAVE106_AISC_G21_FAIL", "WAVE106_AISC_G22_FAIL", "WAVE106_NFPA92_DOOR_FAIL", "WAVE106_NFPA92_STACK_FAIL", "WAVE106_MARS_CERT_FAIL", "WAVE106_MARS_CAL_FAIL",
        "WAVE107_ASCE722_QZ_FAIL", "WAVE107_ASCE722_CC_FAIL", "WAVE107_C57110_FACTORS_FAIL", "WAVE107_C57110_DERATING_FAIL", "WAVE107_CT_UCB_FAIL", "WAVE107_CT_FPR_FAIL",
        "WAVE108_ASME8_UG27_FAIL", "WAVE108_ASME8_UG32_FAIL", "WAVE108_EN16798_SFP_FAIL", "WAVE108_FAN_AFFINITY_FAIL", "WAVE108_PACCF_ELIM_FAIL", "WAVE108_PACCF_FRONTIER_FAIL",
        "WAVE109_ACI25_STRAIGHT_FAIL", "WAVE109_ACI25_HOOK_FAIL", "WAVE109_NEC250_EGC_FAIL", "WAVE109_NEC250_GEC_FAIL", "WAVE109_AGRAPA_POS_FAIL", "WAVE109_AGRAPA_DEPTH_FAIL",
        "WAVE110_ACI24_DEFL_FAIL", "WAVE110_EC2_CREEP_FAIL", "WAVE110_IPC11_DRAIN_FAIL", "WAVE110_IPC1108_SCUPPER_FAIL", "WAVE110_VRR_STOP_FAIL", "WAVE110_VRR_GUARD_FAIL",
        "WAVE111_EC3_TEMP_FAIL", "WAVE111_UL_SFRM_FAIL", "WAVE111_NFPA72_BAT_FAIL", "WAVE111_NFPA72_NAC_FAIL", "WAVE111_BPTD_DEC_FAIL", "WAVE111_BPTD_VI_FAIL",
        "WAVE112_NDS_COL_FAIL", "WAVE112_NDS_BEAM_FAIL", "WAVE112_ACOUSTICS_TL_FAIL", "WAVE112_ACOUSTICS_RT60_FAIL", "WAVE112_4DELTA_BUDGET_FAIL", "WAVE112_4DELTA_TIMEOUT_FAIL",
        "WAVE118_AASHTO_SSD_FAIL", "WAVE118_AASHTO_VERT_FAIL", "WAVE118_WATER_SETTLING_FAIL", "WAVE118_EPA_CT_FAIL", "WAVE118_CSC_MARGIN_FAIL", "WAVE118_CSC_POLICY_FAIL",
        "WAVE119_ELEVATOR_UPPEAK_FAIL", "WAVE119_ELEVATOR_SH_FAIL", "WAVE119_NFPA54_LP_FAIL", "WAVE119_NFPA54_HP_FAIL", "WAVE119_RCPAC_EQ6_FAIL", "WAVE119_RCPAC_THM2_FAIL",
        "WAVE120_ISO10211_FRSI_FAIL", "WAVE120_ISO13788_GLASER_FAIL", "WAVE120_WEIR_VILLEMONTE_FAIL", "WAVE120_MODIFIED_PULS_FAIL", "WAVE120_RLTT_KL_FAIL", "WAVE120_RLTT_HB_FAIL",
        "WAVE121_PV_STRING_FAIL", "WAVE121_PV_VDROP_FAIL", "WAVE121_ERGUN_BED_FAIL", "WAVE121_BACKWASH_RZ_FAIL", "WAVE121_2LLM_LLR_FAIL", "WAVE121_2LLM_ROUTE_FAIL",
        "WAVE122_PRESTRESS_FRICTION_FAIL", "WAVE122_PRESTRESS_FIBER_FAIL", "WAVE122_SCFM_ACFM_AIR_FAIL", "WAVE122_ISOTHERMAL_GAS_FAIL", "WAVE122_GCARB_CAL_FAIL", "WAVE122_GCARB_OBS_FAIL",
        "WAVE123_SLOPE_BISHOP_FAIL", "WAVE123_PIPING_TERZAGHI_FAIL", "WAVE123_IEC60949_CABLE_FAIL", "WAVE123_IEEE519_HARMONICS_FAIL", "WAVE123_BBEDGE_EPROC_FAIL", "WAVE123_BBEDGE_EHOLM_FAIL",
        "WAVE124_HX_NTU_FT_FAIL", "WAVE124_CT_COC_FAIL", "WAVE124_AASHTO_FATIGUE_FAIL", "WAVE124_EC3_MINER_FAIL", "WAVE124_BMAGAI_PRUNE_FAIL", "WAVE124_BMAGAI_BUDGET_FAIL",
    }
    assert not sabotaged.passed and sabotaged.route_tier == "moa_diverse"
    assert expected <= err_codes, f"Missing expected codes: {expected - err_codes}"
    assert len(sabotaged.repair_prompts) >= 2 and "VERIFIED_MECHANISM:" in sabotaged.repair_prompts[0]

    live_count = sum(1 for v in clean.oss_backends.values() if v == "OSS_LIVE")
    print(
        f"APEX-HERMES v10.111 UNIFIED ENGINE E2E PASSED "
        f"(waves=16-124, oss_live={live_count}/{len(clean.oss_backends)}, f_src={f_src}, h_src={h_src}, "
        f"sabotage_caught={len(err_codes)}, repairs={len(sabotaged.repair_prompts)})"
    )


if __name__ == "__main__":
    _run_selftests()
