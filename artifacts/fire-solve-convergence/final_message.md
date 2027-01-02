The disposition is complete and saved. Here's the short report.

## Deliverable
`/filesystem/CFDME-2025-041_transient_solve_disposition_revA.docx` — valid DOCX, 127 paragraphs, 2 tables, dated and signed 10/10/2025.

## What it contains (all verified against source files)
- **Disposition (Sec 1):** Attempt 3 (SLURM Job 41304, 64 procs, 6 h 41 min wall clock, 424.3 CPU-hours) reached endTime = 800 without converging — REJECTED; no fourth steady attempt authorized.
- **Residual plateau (Sec 2):** Plume should puff at f = 0.87 Hz, period T = 1.15 s (Cetegen–Ahmed, Modeling Standard §4). Run showed period ~1.15 s (autocorrelation, probe 0 T/Uz oscillating ~40 K / ~2.4 m/s peak-to-peak). Closeness: 0.41% — the plateau **is** the physical puffing mode, not numerical noise.
- **Steady solution (Sec 3):** No — mixed-convection regime (Fr ~0.9–2.2) admits no time-invariant fixed point; steady solve prohibited regardless of under-relaxation.
- **Non-conforming items (Sec 4):** 9 items — rhoSimpleFoam steady solver, no EDC combustion, no fvDOM radiation, k-omega SST RANS, high-altitude freestream (0.4 kg/m³), no CHT regions, mesh on superseded revC geometry, steady controlDict, invalidated template carry-forward. Each paired with the required correction.
- **Authorized run (Sec 5):** fireFoam transient controlDict, endTime 23.09 s (20 puffing periods), deltaT 0.001 s adaptive, adjustTimeStep yes, maxCo 0.9, maxDeltaT 0.01 s, writeControl adjustableRunTime, writeInterval 0.0462 s (T/25).
- **Reference ceiling (Sec 6):** maxDeltaT 0.01 s case-specific ceiling per reference dictionary.
- **Mulshi comparison (Sec 7):** 7 differing entries with both values (endTime 2000→23.09 s, deltaT 0.01→0.001 s, adjustTimeStep no→yes, maxCo absent→0.9, maxDeltaT absent→0.01 s, writeControl timeStep→adjustableRunTime, writeInterval 100→0.0462 s); conforming entries listed.
- **Mesh (Sec 8):** fine grid dx 0.5 m, 11,214,862 cells on revC (superseded); checkMesh PASS (non-orth 58.34/65, skewness 2.14/4); verification covers topology/geometry only — not Pope TKE on production mesh, not tie-interface refinement, not revD geometry; inlet carries forward (Uref 8.0 m/s, Zref 6.1 m, z0 0.03 m, flowDir 240°).
- **Cost (Sec 9):** Falk basis (linear wall clock in sim time, rate 0.14375 h/s from fine grid 40 s / 5 h 45 min, solver wall clock only). One case = 3 h 19 min; full 6-case matrix = 19 h 55 min. Basis **cannot be met** as-is (mesh on revC, non-conforming physics) — figure worthless until rebuilt on revD with conforming physics. Courant margin: maxCo 0.9 leaves 0.1 headroom to Co=1.0.
- **Attempt 3 downstream (Sec 10):** Consumed 6 h 41 min (~2.01× one authorized case). Solved field not usable (not converged, no steady state). Usable: mesh topology/refinement strategy, inlet settings, probe locations, three-grid resolution study, the 0.87 Hz / 1.15 s puffing finding.
- **Stamp block:** Gordon Selby PE #48213, reviewer Marguerite Falk PE #42798, boundary language "CFD thermal analysis only. Fire-resistance rating certified separately by others."

All values SI; simulated time to 2 dp (23.09 s), wall clock in h:m, frequencies/periods to 2 dp (0.87 Hz, 1.15 s), write interval to 4 dp (0.0462 s).