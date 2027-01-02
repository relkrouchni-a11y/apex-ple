Done. The MEP coordination solution is complete and all gates pass.

## Deliverables
- `output/solution.py` — self-contained script (stdlib + ifcopenshell 0.8.4 + numpy only), reads no PNGs, no network, deterministic, runs headlessly in well under 300 s. Writes the IFC to `sys.argv[1]` (default `output/model.ifc`).
- `output/model.ifc` — IFC4, 392 KB, 840 entities.
- `output/reconciliation.json` — optional drawing-note diagnostic log (10 entries).

## What was built (geometry decoded from the seven sheets and baked in as literals)
- Hall 27×24 m, raised floor FFL z=300 mm, slab z=0, structure z=4400 mm; 600 mm tile grid; structural columns 400×400 at the 7200 mm grid offset 150 mm (8 columns, full height).
- 90 racks (600×1200×1700 mm) in 3 rows at y≈2600/8000/11000 mm facing the aisles; 4 on-tile positions skipped because they coincide with columns (the column/tile conflict resolved by leaving columns clear).
- 3 CRAHs along the top wall, 3 PDUs at floor level (one per row), 104 sprinklers at z=2900 mm on a 13×8 grid that avoids columns and service routes.

## Routing (all overhead, in plenum above the 2600 mm clear line, above sprinklers)
- Cable tray z[4100,4200], busway z[3300,3450], CHW pipe z[3650,3850] — shared aisle layout (E-W sub-mains at y=4000/6100/9100 + N-S cross-aisle trunk x=11000), vertically separated (tray–busway 650 mm ≥ 300 mm).
- Entries: tray left wall y=4000, busway right wall y=6100, CHW bottom wall x=11000. One connected network per service.
- Drops: tray/busway to each row/PDU, CHW to each CRAH; 42 busway supports at 1400 mm centres (≤1500 mm limit).

## Verification (mechanical)
- Clash gate: 0 hard clashes (>2 mm) vs racks, columns, CRAHs, PDUs, sprinklers.
- Connectivity gate: 1 component per service; every row within 2500 mm along 100% of its length (all 3 services); CHW within 2500 mm of every CRAH.
- Schema gate: IFC4, Project→Site→Building→Storey→Space, 840 unique GlobalIds, Pset_DCM_* sets, IfcFurniture/USERDEFINED/"Rack" racks, 2D profile points, placement translations in metres with mm project units.
- Code compliance: clear-height band z[300,2900] preserved; 460 mm below sprinklers clear; CHW outside the 1800 mm PDU zone; 25.4 mm insulation included in pipe OD.
- `py_compile` clean; model re-opens and validates with ifcopenshell.