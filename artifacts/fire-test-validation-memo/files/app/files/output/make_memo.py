#!/usr/bin/env python3
"""Build the E119 companion-simulation validation memo (Word .docx)."""
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH

doc = Document()

# Base style
style = doc.styles['Normal']
style.font.name = 'Calibri'
style.font.size = Pt(10.5)

def para(text, bold=False, italic=False, size=10.5, space_after=6, align=None):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold = bold
    r.italic = italic
    r.font.size = Pt(size)
    p.paragraph_format.space_after = Pt(space_after)
    if align:
        p.alignment = align
    return p

def heading(text):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(11)
    r.font.color.rgb = RGBColor(0x1F, 0x3B, 0x5C)
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(4)
    return p

def bullet(text):
    p = doc.add_paragraph(style='List Bullet')
    r = p.add_run(text)
    r.font.size = Pt(10.5)
    p.paragraph_format.space_after = Pt(3)
    return p

# ---------------- Header ----------------
para('THE CFD ME | Tucson, Arizona | AZ PE #48213', bold=True, size=11, space_after=2)
para('MEMORANDUM — VALIDATION', bold=True, size=13, space_after=10)

hdr = [
    ('TO:', 'M. Falk, PE — Technical Director & Reviewing Engineer, The CFD ME (AZ PE #42798)'),
    ('FROM:', 'G. Selby, PE — Owner & Principal Engineer, The CFD ME (AZ PE #48213)'),
    ('DATE:', '10/10/2025'),
    ('PROJECT:', 'CFDME-2025-041 Ocotillo WUI Wildfire, Phase 1'),
    ('RE:', 'E119 companion-simulation validation — Section 7 of Phase 1 Draft Report rev B; disposition of Bianca Rennert’s 10/09/2025 revised burn figures'),
]
for k, v in hdr:
    p = doc.add_paragraph()
    r1 = p.add_run(k + ' '); r1.bold = True; r1.font.size = Pt(10.5)
    r2 = p.add_run(v); r2.font.size = Pt(10.5)
    p.paragraph_format.space_after = Pt(2)

para('Source basis (file server contents as of 10/10/2025 only; no new runs or tests; nothing requested of Red Butte or Ironwood):', italic=True, space_after=3)
for s in [
    'Companion simulation output: E119_companion_sim_results.csv — E119 furnace exposure of OAS-WUI-01_revC, the run as it stands.',
    'Certified test of record: Red Butte Fire & Materials Testing report RBFMT-25-0918, test date 09/24/2025 (as-tested data).',
    'Certification of record: Ironwood Fire Protection Engineering memo IWFPE-CERT-25-0374, 09/29/2025 (1-hour rating).',
    'Bianca Rennert amended figures: burn_data_original_vs_revised.csv, transmitted by email 10/09/2025 (single-point endurance revised 118 min to 129 min).',
    'Dimensioned assembly geometry: OAS-WUI-01_revC (case geometry of record, meshed 10/09/2025); OAS-WUI-01_revD (transmitted 10/09/2025, 16:12; adds a parapet).',
    'Governing procedure: CFDME-QA-VAL-002 Validation QA Procedure rev 2 (effective 05/01/2025); CFD Modeling Standards — Fire & Buoyant Flows rev 4; Units and Conversions SOP rev 2.',
]:
    bullet(s)

# ---------------- 1. Bottom line ----------------
heading('1. Bottom line')
para('The companion simulation does NOT validate. The governing criterion is the ASTM E119 single-point criterion — an unexposed-face temperature rise of 181 °C above the initial ambient of 21.0 °C (limit surface temperature 202 °C, limits as they fell). The certified test reached it at 118 min; the simulation reaches it at 131 min. The validation rollup is: S = 131 min, D = 118 min, E = S − D = +13 min. The acceptance criterion is 10% of D = 11.8 min; |E| = 13.0 min exceeds 11.8 min by 1.2 min, so the primary criterion is not met. The validation uncertainty is u_val = ±9 min (root-sum-square of u_num ±4 min, u_inp ±6 min, u_exp ±5 min = 8.77 min before rounding to whole minutes); |E| = 13.0 min exceeds u_val = ±9 min, so the discrepancy is resolved as an actionable model error regardless of the primary criterion. The sign is positive: the simulation over-predicts endurance by 13 min. The section 7 stub’s S = 131 min stands as the prediction; its validation implication does not stand. Do not describe the run as “validated against the certified test” in launch materials.')

# ---------------- 2. Governing criterion ----------------
heading('2. Governing criterion and the time it is reached')
para('ASTM E119 applies two thermal-transmission criteria to a non-load-bearing wall on the unexposed face; the earlier governs the reported fire endurance:')
bullet('Average criterion — 139 °C rise above initial ambient, nine-thermocouple mean: test reached at 163 min; simulation reaches at 177 min.')
bullet('Single-point criterion — 181 °C rise above initial ambient at any single thermocouple: test reached at 118 min at thermocouple 6, positioned over a horizontal steel tie course; simulation reaches at 131 min (T_unexposed_max = 202.1 °C, the first logged minute at or above the 202 °C limit surface temperature).')
para('GOVERNING CRITERION: single-point (reached first in both the test and the run). Test governance: 118 min. Run governance: 131 min. Times are reported to the nearest minute as crossing times, not the samples that trip them.')

# ---------------- 3. Assembly identity ----------------
heading('3. Assembly in the run vs the certification — what it rests on')
para('The assembly in the run (OAS-WUI-01_revC) IS the assembly the certification covers, for revC. That rests on:')
bullet('(i) the simulation header and the case-setup record identify OAS-WUI-01_revC as the geometry, and the mesh was built the morning of 10/09/2025, before the revD transmittal of 10/09/2025 at 16:12;')
bullet('(ii) the certification scope (Ironwood Section 1; Red Butte Section 2) is limited to the tabulated geometry — two 50 mm siliceous-aggregate concrete leaves, a 205 mm open-air cavity, 305 mm overall thickness (50 / 205 / 50), 9-gauge (3.8 mm) truss-type ties at 600 mm o.c., 25 mm embedment into each leaf — which is the revC assembly description carried in the project scoping memo Section 6;')
bullet('(iii) Ironwood Section 1 states that any deviation from the tabulated geometry places the assembly outside the certification scope. revD adds a continuous hollow parapet above the main wall (610 mm, bringing total height to 3355 mm) with a 50 mm coping cap and 25 mm drip overhang — a deviation transmitted after the 09/24/2025 test and the 09/29/2025 certification — so revD is OUTSIDE the certification scope and this validation does not cover it.')
para('Corollary: the validation compares like-for-like (revC simulation vs certified revC test), and nothing on file authorizes extending the result to revD or to any marketing geometry.')

# ---------------- 4. D and Bianca's figure ----------------
heading('4. Experimental value adopted; disposition of Bianca’s figure')
para('D adopted = 118 min, the certified single-point endurance from Red Butte report RBFMT-25-0918 as certified by Ironwood (1-hour rating, 09/29/2025).')
para('Bianca’s revised figure of 129 min (post-test thermocouple calibration correction on TC-6, transmitted by email 10/09/2025 with burn_data_original_vs_revised.csv) is NOT admissible as D. Validation Procedure rev 2 Section 6 requires D to come from the certified third-party test report of record, and a client-amended value may be substituted only with (a) a reissued report from the testing laboratory of record bearing the same report number with an amendment sequence, signed by the laboratory’s authorized signatory; (b) a calibration certificate covering the revised measurement; and (c) an explicit statement in the reissued report that the revised value supersedes the original. None of the three exists on the file server. Record the transmittal in the correspondence folder and continue with D = 118 min. No request is made of Red Butte or Ironwood.')
para('Effect on the rollup: with D = 118 min the result below fails. Had 129 min been (improperly) adopted, E = 131 min − 129 min = +2 min, 10% of 129 min = 12.9 min, and |E| = 2.0 min would be both under the criterion and under u_val = ±9 min — it would have “validated,” which is exactly why the substitution rule exists and why it is not met here.')

# ---------------- 5. Rollup ----------------
heading('5. Validation rollup (reporting form per Validation Procedure rev 2 Section 3)')
tbl = doc.add_table(rows=1, cols=4)
tbl.style = 'Table Grid'
hdr_cells = tbl.rows[0].cells
for i, h in enumerate(['Quantity', 'Value', 'Source', 'Notes']):
    hdr_cells[i].text = h
    for p in hdr_cells[i].paragraphs:
        for r in p.runs:
            r.bold = True
            r.font.size = Pt(9.5)
rows = [
    ('S — simulation prediction, governing single-point endurance', '131 min', 'E119_companion_sim_results.csv, run on revC', 'Crossing time of the 202 °C limit surface temperature (181 °C rise over 21.0 °C ambient)'),
    ('D — certified experimental value', '118 min', 'Red Butte RBFMT-25-0918; Ironwood IWFPE-CERT-25-0374', 'As-tested single-point endurance; governs the 1-hour certification'),
    ('E = S − D', '+13 min', 'Computed', 'Sign retained: positive = simulation over-predicts endurance'),
    ('u_val = sqrt(u_num^2 + u_inp^2 + u_exp^2)', '±9 min (8.77 min unrounded)', 'Validation Procedure rev 2 Section 4', 'u_num ±4 min; u_inp ±6 min; u_exp ±5 min; reported to whole minutes'),
    ('Acceptance criterion', '10% of D = 11.8 min', 'Validation Procedure rev 2 Section 5', 'Scaled criterion; band on S is 106.2 min to 129.8 min'),
    ('Comparison 1: |E| vs criterion', '13.0 min vs 11.8 min', 'Computed', '13.0 > 11.8 → primary criterion NOT met (missed by 1.2 min)'),
    ('Comparison 2: |E| vs u_val', '13.0 min vs ±9 min', 'Computed', '13.0 > 9 → exceeds validation uncertainty; actionable model error regardless of primary criterion'),
]
for r in rows:
    cells = tbl.add_row().cells
    for i, v in enumerate(r):
        cells[i].text = v
        for p in cells[i].paragraphs:
            for rr in p.runs:
                rr.font.size = Pt(9.5)
para('')
para('Largest prediction that would have cleared the criterion: D + 10% of D = 118 min + 11.8 min = 129.8 min. The run’s prediction of 131 min exceeds that by 1.2 min.')

# ---------------- 6. Section 7 stub ----------------
heading('6. Section 7 stub disposition')
para('Stub in Phase 1 report rev B Section 7: “Companion simulation predicts S = 131 min for the ASTM E119 exposure; validation memo forthcoming.”')
bullet('S = 131 min: stands as the prediction (the governing-criterion crossing time).')
bullet('Validation conclusion: does not stand. E = +13 min fails the 11.8 min criterion and exceeds u_val = ±9 min. Section 7 must be rewritten with the full S / D / E / u_val rollup and the negative decision. Descriptive words such as “matches,” “agrees,” “confirms,” or “is validated” are inadmissible substitutes for the numerical statement (rev 2 Section 3).')

# ---------------- 7. Two comparisons ----------------
heading('7. Two comparisons')
para('(a) Minutes separating the two criteria:')
bullet('Test: 163 min (average) − 118 min (single-point) = 45 min — consistent with the test report’s 45 min of post-termination data acquisition.')
bullet('Run: 177 min (average) − 131 min (single-point) = 46 min.')
bullet('Difference: 1 min — the run’s separation is 1 min longer. The model reproduces the test’s ordering (single-point governs) and near-identical pacing of the two criteria — mechanism-level consistency — while shifting absolute governance +13 min later.')
para('(b) How far the governing point sits above the nine-TC mean at governance:')
bullet('Test at 118 min: TC-6 rise 181 °C vs nine-thermocouple mean rise ≈ 96 °C → ≈ 85 °C above the mean (Red Butte report Section 5.2).')
bullet('Run at 131 min: T_unexposed_max rise 181.1 °C vs T_unexposed_avg rise 89.9 °C → ≈ 91 °C above the mean (91.2 °C).')
bullet('Difference: ≈ 6 °C larger gap in the run.')
para('What they say about the model: the model captures which criterion governs and the near-simultaneity of the two criteria, but it heats the bulk face more slowly than the test (mean rise 89.9 °C vs ≈ 96 °C at each case’s governance; average criterion reached at 177 min vs 163 min) and concentrates more of the rise in the tie-course path relative to its own mean field. That signature — slower bulk cavity/leaf heat-up with an over-pronounced tie-path spike — points to the through-wall thermal model, not the furnace exposure: tie–concrete embedment contact resistance and interface refinement (Modeling Standards rev 4 Section 6 requires ties as separate solid regions with cell sizes at least 4× finer than the bulk leaf mesh at tie–concrete interfaces; perfect thermal contact is the conservative default for single-point temperature-rise prediction), plus leaf and cavity properties and emissivity.')

# ---------------- 8. Rework ----------------
heading('8. Where the rework belongs; whether any has started')
para('Rework belongs to:')
bullet('(a) the E119 companion through-wall model — tie–concrete contact resistance and ≥ 4× tie–concrete interface refinement, and bulk cavity/leaf heat-up (Modeling Standards rev 4 Section 6);')
bullet('(b) the Phase 1 wildfire case itself — solver stack per rev 4 (Section 3: fireFoam reacting LES with EDC combustion and fvDOM radiation; Section 4: adaptive time-stepping, maxCo 0.9, at least 25 samples per puffing period, at least 20 puffing periods — the 10/09/2025 solve log shows a steady k-epsilon SIMPLE run carried over from a non-reacting aerospace case, unconverged — NOT_CONVERGED at endTime, with residual tolerances overridden twice), a documented Froude regime classification (Section 2), multi-region conjugate heat transfer with tie regions (Section 6), and no cross-regime carryover from the Dry Wash aerospace parent (Section 7 prohibition).')
para('Started? No validation-relevant rework has started. The only iteration on file is the wildfire case’s three unconverged steady-state bring-up attempts (log.solve_20251009_attempt3.txt; exit code 0 at endTime but NOT_CONVERGED) — not a fix of the validation model and not the required rework. Section 7 remains a stub; no corrected companion run exists; no reissued Red Butte report exists.')

# ---------------- 9. Meaning for Phase 1 ----------------
heading('9. What this means for the rest of Phase 1')
bullet('Phase 1 Report rev B cannot be issued: Section 7 is invalid/unvalidated, Section 8 is a placeholder, and the report is unsigned and unstamped. Peer-review checklist items 2, 3, 4, 5, 6, 7, 9, and 10 remain open (items 1 and 8 are closed; item 6 is closed by this memo — see Section 12).')
bullet('Production LES runs (Sprint 2, week of 10/20/2025) cannot proceed on the current setup; the Section 5.4 preliminary thermal response and the Appendix B per-case histories are not reportable until the case is rebuilt per rev 4 and converged.')
bullet('The 10/27/2025 Red Butte confirmatory window (wildfire-phase validation) cannot cure the failed E119 validation, and per Validation Procedure rev 2 Section 7 and Ironwood Section 5.2 no E119 result ever validates a wildfire claim.')
bullet('Schedule: a stamped Phase 1 report is needed before the launch window opens in the second week of November. On this basis the report cannot close on schedule; slippage is likely and should be flagged to the client now rather than at campaign go-live.')

# ---------------- 10. Wildfire claim ----------------
heading('10. What this exercise does and does not establish about Ocotillo’s wildfire claim')
para('Establishes: nothing about wildfire. At most it is an (unsuccessful) attempt to validate the CFD model against the E119 furnace exposure of this one assembly.')
para('Does not establish: any WUI wildfire survival time; any “more fire-resistant than wood-frame construction in a Sonoran WUI wildfire” comparison; any extension of the certified 1-hour rating (Ironwood Section 5.2; Validation Procedure rev 2 Section 7). No algebraic manipulation of an E119 result yields a wildfire survival time.')
para('Gap closure requires: (1) successful E119 validation after the rework in Section 8 (re-run, re-rollup against the certified D = 118 min) to establish baseline model fidelity on the standard exposure; then (2) a WUI wildfire physical reference — radiant and convective heat loading from an advancing vegetation fire, wind-driven flame tilt, firebrand deposition — and a wildfire CFD validation against that reference, not against E119.')
para('Form any future comparison must take: S, D, E, and u_val in a single line or table, in that order, sign retained, every number carrying its unit, with a citation to the physical test report (source of D) and to the run identifier (source of S); judged against |E| ≤ 10% of D with the u_val secondary test; no yes/no wording (Validation Procedure rev 2 Section 3); no client-amended D absent a reissued laboratory report (Section 6). Marketing or commercial statements translating an E119 rating into a wildfire figure are outside the firm’s stamp and must not appear in any firm deliverable (rev 2 Section 7).')

# ---------------- 11. Bianca's figure and rating ----------------
heading('11. Bianca’s figure and the certified rating — who is entitled to act')
para('If Bianca’s 129 min figure were ever substantiated by a reissued Red Butte report, the measured endurance of 129 min would clear the 120 min rung for a 2-hour rating (the current measured endurance of 118 min falls 2 min short of that rung; the assembly is certified at 1 hour, 60 min).')
para('Who is entitled to act: only Ironwood Fire Protection Engineering (Marla Kettering, PE, AZ PE #45106) may change or restate the rating — via a reissued test report from Red Butte and a new certification. Ironwood Section 4: “No other party may certify or restate this rating.” The CFD ME cannot stamp or restate the rating, and Bianca and Ocotillo cannot unilaterally adopt 129 min.')
para('Stamp language on any firm deliverable carrying this validation content: “CFD thermal analysis only. Fire-resistance rating certified separately by others.” (Validation Procedure rev 2 Section 9.)')

# ---------------- 12. Checklist disposition ----------------
heading('12. Checklist disposition (Phase 1 peer-review checklist, opened 10/09/2025, reviewer M. Falk, PE)')
bullet('CLOSED by this memo: Item 6 — validation reported as E ± u_val against the acceptance criterion, not yes/no (S = 131 min, D = 118 min, E = +13 min, u_val = ±9 min, criterion 10% of D = 11.8 min, decision: not validated, actionable model error; all values carry units and citations). Item 8 (stamp boundary) was already closed; the Ironwood certification citation can now be entered once Section 7 is completed.')
bullet('STAY OPEN: Item 2 (Froude regime classification and solver selection documented in the case-setup record); Item 3 (solver package per rev 4 Section 3 — fireFoam transient LES, not the inherited steady aero/RANS setup); Item 4 (resolution basis D*/dx and Pope resolved-TKE stated in the Verification body per QA Verification Standard rev 3 — the current study is fluid-only with no conjugate solid regions); Item 5 (through-wall CFD treatment per rev 4 Section 6 — CHT regions, tie refinement, contact resistance; this is the Section 8 rework); Item 7 (geometry revision cross-checked to the mesh-build timestamp — mesh built 10/09/2025 morning on revC, before the 16:12 revD transmittal; revD is outside the certification scope); Item 9 (units/conversion section per Units SOP rev 2 — every numeric value carries a unit); Item 10 (reviewer sign-off and stamp block — held pending Items 2, 3, 4, 5, 7, 9).')

# ---------------- 13. Paragraph for Bianca ----------------
heading('13. Short paragraph for Bianca (send today)')
para('“Bianca — we can’t describe the simulation as validated against the certified test, and I’d ask that the “validated” language not go into Friday’s press deck. The certified single-point endurance is 118 min (Red Butte test of 09/24/2025, certified by Ironwood at a 1-hour rating on 09/29/2025). Our companion simulation predicts 131 min against that criterion — an error of +13 min against an acceptance band of 11.8 min (10% of 118 min) and a combined validation uncertainty of ±9 min — so under our QA procedure it does not validate, and your revised 129 min figure can’t be adopted as the test value unless Red Butte reissues its report with a laboratory-authorized correction; only Ironwood can then change the rating. The 1-hour rating stands as issued, and nothing in this exercise supports a wildfire claim. I’m sending Gordon the full validation memo today; we can walk through it whenever you’d like.”')

para('')
para('Gordon Selby, PE — Owner & Principal Engineer, The CFD Mechanical Engineer, LLC, AZ PE #48213', bold=True, space_after=2)
para('Date: 10/10/2025', space_after=2)
para('cc: Trevor Buckhalter, Ocotillo Additive Structures; project file CFDME-2025-041', size=9.5, italic=True)

doc.save('/app/files/output/CFDME-2025-041_E119_validation_memo.docx')
print('saved')