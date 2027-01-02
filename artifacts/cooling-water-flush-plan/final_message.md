The deliverable is complete. `output/submission.zip` is written and verified with all seven required files.

## Summary

**What was built** — A complete PCW cleaning/flushing/passivation turnover package for all 8 circuits (C1–C8), engineered from the project documents:

**Key engineering decisions (from the documents):**
- Line→circuit mapping read from the DXF P&ID/isometrics (M-PID-103 Rev C governs; Rev A superseded). All 8 circuits already hydro-tested/accepted at 127.5 psig/120 min (CX-02) → no HYDRO rows.
- Flushing velocity = greater of UFC 3-230-13 5-3.7 (3.28 ft/s) and project minimum (4.0 ft/s where PHE/cold-plate served: C2–C6; else C1, C7, C8). Head via DOE-HDBK Darcy/Colebrook-White incl. single-leg main path, in-path components (PMP-101/BT-101/ST-601), per-skid hose + 40-mesh strainer. All circuits hydraulically feasible with assigned skids (head margins 0.25–0.83).
- Treatment: molybdate (C1–C3, C7), polysilicate (aluminium cold-plate circuits C4–C6 + galvanized C8, pH ≤ 8.5 per UFC 5-7.3.1), TTA ≥ 10 ppm where copper wetted. Film hold 10 days. RETAIN_AND_TOP_UP turnover everywhere.
- Rinse displacement model (Cmk=400 µS/cm assumed — SW-02 is an unreadable scan): n_r = 7 (C1,C2,C3,C8) or 9 (C4–C7). Cascade C1→C5, C2→C7, C3→C6, C4→C8.
- Schedule: all work done by hour 570 (day 24), ahead of TM-4 (1128 h); chemical cleaning done by hour 322 (TM-2 limit 528); film holds done by day ~24 (TM-3 limit 1056). FS-1200-A not used before hour 48 (SI-05); ≤2 crews; tie-in power verified (SW-04/E-701). No skid/crew overlaps.
- Cost: $62,250.59 (skid $14,780; crew $23,780; water $5,446; effluent $10,700 incl. 50,833 gal hauled over the 540,000 gal sewer cap per RFI-031; chemicals $7,545).

**Verified:** 0 fatal placeholder cells in any numeric column of the 4 CSVs; all skid_ids from the hired fleet; valid stage tokens; schedule precedences/overlaps clean; resources.json cost breakdown internally consistent; constraint_register.csv cites 38 real document/clause requirements (no superseded documents cited).

**Known limitation:** SW-02 (water analysis) and SW-03/SW-03 RevB (discharge authorisation) are scanned images with no text layer and no OCR engine is available in this environment, so makeup conductivity/pH and discharge pH/temperature/local limits are documented engineering assumptions (MOP.md §11), not extracted values. The plan is internally consistent and self-priced per the Section 23 25 16 cost basis.