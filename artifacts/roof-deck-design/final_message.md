All deliverables are complete and verified. Final summary:

**Submission: `/filesystem/final_batch4__structural_task7_roof_deck_design__blind/output/submission.zip`** (root contains `deck_design.xlsx`, `roof_deck_plan.dxf`, `constraint_register.xlsx`, `design_basis.md`)

## Design
Two zones, 14 rectangles (limit), 2 gages (limit), 1 attachment pattern (limit `36/9`, SCREW-10, ns=4), all on the 6 ft module, roof openings excluded from deck:

| Zone | Gage | Rects | Area (sf) | Use |
|---|---|---|---|---|
| ZH | 18 | 11 | 35,184 | drift zones (>53 psf), zone-3 corners (uplift 101.2), stiff-frame edges |
| ZL | 22 | 3 | 7,128 | remaining perimeter strips |

## Verification (in-plane model per LAT-2026-003: G′ panels, EA joist/girder/edge bars, k/2 frame springs, tributary seismic + 5% torsion, wind Case 1+2)
- **Shear**: S05 407.7 / S06 645.3 / S07 657.6 / S08 841.0 plf — all ≤ capacity (694.4 ZL / 1,039.5 ZH); max utilization 95% (S07 ZL)
- **Deflection**: 0.39–1.03 in ≤ 1.60 in limit; diaphragm classified **semi-rigid** (computed vs 2× storey drift)
- **Chord**: ≤ 27.79 kip < 38 kip splice; **S10 collector**: 27.79 × 2.0 = 55.57 kip < 58 kip splice
- **Gravity (ASD)**: ZH max D+S drift 168.4 psf ≤ 177 (Δ 0.17 ≤ 0.30); ZL 89.8 ≤ 130 (Δ 0.14)
- **Uplift (LRFD)**: ZL net 68.7 ≤ 74.5 psf; ZH net 94.9 ≤ 119.75 psf; 36/9 ≥ 36/7 boundary/opening-edge minimum; ns=4 ≥ 3
- **Procurement**: 16 gage excluded (14-wk lead > 9-wk allowance); 18/22 ex stock

## BOM / cost
Deck 42,312 sf net; fasteners 21,156 ea; sidelaps 9,403 ea; estimated installed cost ≈ **$233,067** at cost-plan rates (2 zone set-ups, 14 rectangles, 2 gages, 1 pattern).

## Drifts sheet (per contract)
MEP-PH-1 face W 104.3 psf (x 41.2–60); SCR-N face S 89.5 psf (y 135.0–163.7); PARAPET face N 34.0 psf (y 167.7–180); RTU-1 face E 111.7 psf (x 36–63.7).

## Verification
`_apex_gate.py audit` on the output directory: 5 files audited, 0 findings; zip integrity OK. `design_basis.md` documents governing documents (EOR Rev 2 supersedes Rev 1; IFC RevC and drawings Rev C consistent), snow/seismic/wind bases, diaphragm analysis and classification, zoning drivers, and cost basis.