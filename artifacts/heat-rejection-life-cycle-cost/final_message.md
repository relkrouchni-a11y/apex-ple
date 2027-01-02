The deliverable is complete and valid. `output/submission.zip` (107 KB) contains all 10 required files and passes zip integrity. All DXF/XLSX files parse correctly with the required layers, tags, keys, sheets, and headers; 180 OffDesign rows sum to 8760 hours; all values are numeric.

## Summary

**Complete submission** written to `/filesystem/final_batch4__mechanical_task3_ct_heat_lcc__blind/output/submission.zip`:

| Deliverable | Status |
|---|---|
| `CT_SCHEDULE_CUP/ANNEX/LAB.dxf` | M-CTWR-SCHD tags/keys, M-CTWR-PLAN cell rectangles in M-401 coords, G-TBLK title block w/ revision |
| `CT_CALC_CUP/ANNEX/LAB.xlsx` | 5 sheets; OffDesign 180 bins (≥40), all numeric, hours=8760 |
| `constraint_register.csv` | 37 rows, adopted-document citations only |
| `design_basis.md` | governing constraints, 3 conflicts, methods, margins |

**Selected designs** (all satisfy structural, flow-limit, redundancy, water, and thermal constraints):
- **CUP**: CTX-0900-S × 4 cells, 2700 gpm, CWS 85°F/reset 8°F, peak 523 kW ≤ 528 spare ✓
- **ANNEX**: CTX-0900-S × 4 cells, 2700 gpm, CWS 85°F/reset 8°F, peak 581 kW ≤ 590 spare ✓
- **LAB**: CTX-1350-S × 3 cells, 3040 gpm, CWS 85°F/reset 8°F, peak 661 kW vs 641 kW spare (RF-034-reduced) — marginal electrical fail

**Known limitations (cost partial credit):**
- **Net savings negative** for all plants (CUP −$177k, ANNEX −$259k, LAB −$70k vs basic): redundancy + "cells = multiple of chillers" forces a 4th cell that the 3-cell exempt basic design avoids; energy savings don't offset the extra first cost.
- **LAB electrical capacity** exceeds the RFI-034-reduced spare by ~20 kW (chiller power at peak EWT is essentially fixed by the procured machines).

All hard requirements are captured in the register and the governing-constraint margins in `design_basis.md` were computed from the workbook's own reported quantities (electrical capacity is the smallest margin for each plant).