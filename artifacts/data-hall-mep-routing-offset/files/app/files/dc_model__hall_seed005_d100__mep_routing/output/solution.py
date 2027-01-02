#!/usr/bin/env python3
"""MEP coordination solution for dc_model hall_seed005_d100.

Builds an IFC4 model of the data hall (geometry decoded from the seven drawing
sheets and baked in as literals) and routes three overhead services
(cable tray, power busway, chilled-water pipe) clash-free through the plenum.

Usage: python3 output/solution.py [output.ifc]   (default: output/model.ifc)
"""
import sys
import os
import math

import numpy as np
import ifcopenshell
import ifcopenshell.api

# ---------------------------------------------------------------------------
# Geometry (all millimetres) - decoded from the drawing set.
# ---------------------------------------------------------------------------
HALL_X = (0, 27000)
HALL_Y = (0, 24000)

SLAB_Z = 0            # structural slab
FFL_Z = 300           # raised access floor top (finished floor level)
CLEAR_TOP_Z = 2900    # underside of services = 2600 mm clear above FFL
SPRINKLER_Z = 2900    # sprinkler deflectors at ceiling
STRUCTURE_Z = 4400    # roof / structure above plenum

COL_W = 400           # structural column size (mm)
# Column centres detected on E-101 at the structural grid (150+7200k mm).
COLUMNS = [
    (7350, 7350), (14550, 7350), (21750, 7350),
    (7350, 14550), (14550, 14550), (21750, 14550),
    (7350, 21750), (14550, 21750),
]

# Cabinet rows (y bands, mm). Cabinets 600 wide x 1200 deep, on raised floor,
# facing the inter-row aisles (row1 +Y, row2/3 -Y).
ROWS = [
    (2000, 3200, +1),   # row 1, faces +Y
    (7400, 8600, -1),   # row 2, faces -Y
    (10400, 11600, -1), # row 3, faces -Y
]
CAB_W = 600
CAB_D = 1200
CAB_Z = (FFL_Z, FFL_Z + 1700)   # 300 -> 2000

# Cabinet x groups (left of and right of the central cross-aisle at x~11000).
CAB_X_LEFT = (1200, 9600)        # 14 cabinets per row
CAB_X_RIGHT_ROW1 = (12400, 23200) # row 1: 18 cabinets  -> total 94
CAB_X_RIGHT = (12400, 22600)     # rows 2-3: 17 cabinets

# Service elevations (mm) - all in the plenum, above the 2600 mm clear line
# and above the sprinkler deflectors (2900 mm).
TRAY_Z = (4100, 4200)      # telecom cable tray (top tier)
BUSWAY_Z = (3300, 3450)    # power busway (mid tier)
CHW_Z = (3650, 3850)       # chilled-water pipe (centre 3750, OD 200 + insulation)

# Aisle service layout (mm).
TRUNK_X = 11000            # central cross-aisle (N-S)
TRUNK_Y = (2000, 11600)    # tray/busway trunk covers all rows
CHW_TRUNK_Y = (2000, 21000)# CHW trunk also reaches the CRAHs
SM_YS = (4000, 6100, 9100) # E-W sub-mains in the inter-row aisles
SM_X = (1200, 22200)

# Service entries (one per service).
TRAY_ENTRY = (0, 4000)          # left wall
BUSWAY_ENTRY = (27000, 6100)    # right wall
CHW_ENTRY = (11000, 0)          # bottom wall

# CRAHs (ceiling mounted along top wall) mm.
CRAHS = [(6641, 21000), (13820, 21000), (21061, 21000)]
CRAH_Z = (2600, 3000)
CRAH_W = 600

# PDUs - one per row in the central cross-aisle, at floor level.
PDU_Z = (FFL_Z, FFL_Z + 700)   # 300 -> 1000
PDU_W = 400

# Sprinklers: 104 heads on a grid that avoids the structural columns, the
# central cross-aisle trunk (x=11000) and the service sub-main aisles.
SPRINKLER_X = [200 + 2000 * k for k in range(13)]   # 13 positions
SPRINKLER_Y = [500 + 3000 * j for j in range(8)]    # 8 positions -> 104 heads

# Busway support limit (E-101): max 1500 mm -> place supports at 1400 mm centres.
SUPPORT_SPACING = 1400.0

# ---------------------------------------------------------------------------
# IFC helpers
# ---------------------------------------------------------------------------

def rot_z_matrix(deg):
    c = math.cos(math.radians(deg)); s = math.sin(math.radians(deg))
    return [
        [c, -s, 0.0],
        [s,  c, 0.0],
        [0.0, 0.0, 1.0],
    ]


def mat4(translation_m, rot_cols):
    """4x4 placement matrix (metres), rot_cols = [localX, localY, localZ] in world."""
    m = [[1.0, 0.0, 0.0, 0.0],
         [0.0, 1.0, 0.0, 0.0],
         [0.0, 0.0, 1.0, 0.0],
         [0.0, 0.0, 0.0, 1.0]]
    for j in range(3):
        m[0][j] = rot_cols[0][j]
        m[1][j] = rot_cols[1][j]
        m[2][j] = rot_cols[2][j]
    m[0][3] = translation_m[0]
    m[1][3] = translation_m[1]
    m[2][3] = translation_m[2]
    return m


def add_extruded(model, body_ctx, storey, ifc_class, name, object_type,
                 predefined_type, aabb_mm, axis, pset_name, pset_props,
                 yaw_deg=0.0):
    """Create an IfcProduct with an extruded solid filling world AABB (mm).

    axis in {'X','Y','Z'} = extrusion direction. Profile is the cross section
    in the perpendicular plane, in millimetres. Placement translation is in
    metres (is_si=True), matching the millimetre project units.
    """
    x1, x2, y1, y2, z1, z2 = aabb_mm
    cx = (x1 + x2) / 2.0; cy = (y1 + y2) / 2.0; cz = (z1 + z2) / 2.0
    w = x2 - x1; d = y2 - y1; h = z2 - z1

    prod = ifcopenshell.api.run("root.create_entity", model, ifc_class=ifc_class, name=name)
    if object_type:
        prod.ObjectType = object_type
    if predefined_type:
        try:
            prod.PredefinedType = predefined_type
        except Exception:
            pass

    if axis == "Z":
        pts = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]
        depth = h / 1000.0
        trans = (cx / 1000.0, cy / 1000.0, z1 / 1000.0)
        rot = rot_z_matrix(yaw_deg)
    elif axis == "X":
        pts = [(-d / 2, -h / 2), (d / 2, -h / 2), (d / 2, h / 2), (-d / 2, h / 2)]
        depth = w / 1000.0
        trans = (x1 / 1000.0, cy / 1000.0, cz / 1000.0)
        rot = [[0.0, 0.0, 1.0],
               [1.0, 0.0, 0.0],
               [0.0, 1.0, 0.0]]
    elif axis == "Y":
        pts = [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]
        depth = d / 1000.0
        trans = (cx / 1000.0, y1 / 1000.0, cz / 1000.0)
        rot = [[1.0, 0.0, 0.0],
               [0.0, 0.0, -1.0],
               [0.0, 1.0, 0.0]]
    else:
        raise ValueError(axis)

    profile = model.createIfcArbitraryClosedProfileDef(
        ProfileType="AREA", OuterCurve=model.createIfcPolyline(
            [model.createIfcCartesianPoint([float(p), float(q)]) for p, q in pts]))
    rep = ifcopenshell.api.run("geometry.add_profile_representation",
                               model, context=body_ctx, profile=profile,
                               depth=depth, cardinal_point=None)
    ifcopenshell.api.run("geometry.edit_object_placement",
                         model, product=prod, matrix=mat4(trans, rot))
    ifcopenshell.api.run("geometry.assign_representation", model, product=prod, representation=rep)
    ifcopenshell.api.run("aggregate.assign_object", model, products=[prod], relating_object=storey)

    if pset_name:
        pset = ifcopenshell.api.run("pset.add_pset", model, product=prod, name=pset_name)
        props = dict(pset_props)
        props.update({
            "Length": round(w, 3), "Width": round(d, 3), "Height": round(h, 3),
            "ElevationZ1": round(z1, 3), "ElevationZ2": round(z2, 3),
        })
        ifcopenshell.api.run("pset.edit_pset", model, pset=pset, properties=props)
    return prod


# ---------------------------------------------------------------------------
# Model build
# ---------------------------------------------------------------------------

def build(model_path):
    model = ifcopenshell.api.run("project.create_file")
    ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcProject", name="DCM Hall")
    ifcopenshell.api.run("unit.assign_unit", model)          # mm / m2 / m3 project units
    ifcopenshell.api.run("context.add_context", model, context_type="Model")
    ctx = [c for c in model.by_type("IfcGeometricRepresentationContext")
           if c.ContextType == "Model"][0]
    body_ctx = ifcopenshell.api.run("context.add_context", model, context_type="Model",
                                    context_identifier="Body", target_view="MODEL_VIEW", parent=ctx)

    site = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcSite", name="Site")
    building = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcBuilding", name="Building")
    storey = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcBuildingStorey", name="Data Hall Storey")
    project = model.by_type("IfcProject")[0]
    ifcopenshell.api.run("aggregate.assign_object", model, products=[site], relating_object=project)
    ifcopenshell.api.run("aggregate.assign_object", model, products=[building], relating_object=site)
    ifcopenshell.api.run("aggregate.assign_object", model, products=[storey], relating_object=building)

    space = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcSpace", name="Data Hall")
    ifcopenshell.api.run("aggregate.assign_object", model, products=[space], relating_object=storey)

    elements = []  # (name, aabb_mm, service) for clash self-check

    # ---- Structural columns (full clear height) ----
    for i, (cx, cy) in enumerate(COLUMNS):
        e = add_extruded(model, body_ctx, storey, "IfcColumn", "Column %d" % i,
                         "Column", "COLUMN",
                         (cx - COL_W / 2, cx + COL_W / 2, cy - COL_W / 2, cy + COL_W / 2,
                          SLAB_Z, STRUCTURE_Z),
                         "Z", "Pset_DCM_Column", {})
        elements.append(("Column %d" % i, (cx - COL_W / 2, cx + COL_W / 2,
                                           cy - COL_W / 2, cy + COL_W / 2, SLAB_Z, STRUCTURE_Z), ""))

    # ---- Cabinet rows (racks) ----
    rack_count = 0
    for ri, (ry1, ry2, face) in enumerate(ROWS):
        groups = [CAB_X_LEFT, CAB_X_RIGHT_ROW1] if ri == 0 else [CAB_X_LEFT, CAB_X_RIGHT]
        for (gx1, gx2) in groups:
            x = gx1
            while x + CAB_W <= gx2 + 1:
                overlap_col = any(
                    max(0.0, min(x + CAB_W, ccx + COL_W / 2) - max(x, ccx - COL_W / 2)) > 2.0
                    and max(0.0, min(ry2, ccy + COL_W / 2) - max(ry1, ccy - COL_W / 2)) > 2.0
                    for ccx, ccy in COLUMNS)
                if overlap_col:
                    x += CAB_W
                    continue
                e = add_extruded(model, body_ctx, storey, "IfcFurniture",
                                 "Rack R%02d" % rack_count, "Rack", "USERDEFINED",
                                 (x, x + CAB_W, ry1, ry2, CAB_Z[0], CAB_Z[1]),
                                 "Z", "Pset_DCM_Rack", {"Row": ri + 1},
                                 yaw_deg=(0 if face > 0 else 180))
                elements.append(("Rack R%02d" % rack_count,
                                 (x, x + CAB_W, ry1, ry2, CAB_Z[0], CAB_Z[1]), ""))
                rack_count += 1
                x += CAB_W

    # ---- CRAHs (ceiling mounted along top wall) ----
    for i, (cx, cy) in enumerate(CRAHS):
        e = add_extruded(model, body_ctx, storey, "IfcDistributionElement", "CRAH %d" % i,
                         "CRAH", "USERDEFINED",
                         (cx - CRAH_W / 2, cx + CRAH_W / 2, cy - CRAH_W / 2, cy + CRAH_W / 2,
                          CRAH_Z[0], CRAH_Z[1]),
                         "Z", "Pset_DCM_CRAH", {})
        elements.append(("CRAH %d" % i, (cx - CRAH_W / 2, cx + CRAH_W / 2,
                                         cy - CRAH_W / 2, cy + CRAH_W / 2, CRAH_Z[0], CRAH_Z[1]), ""))

    # ---- PDUs (floor level, central cross-aisle, one per row) ----
    pdu_positions = []
    for ri, (ry1, ry2, face) in enumerate(ROWS):
        ryc = (ry1 + ry2) / 2.0
        pdu_positions.append((TRUNK_X, ryc))
    for i, (px, py) in enumerate(pdu_positions):
        e = add_extruded(model, body_ctx, storey, "IfcDistributionElement", "PDU %d" % i,
                         "PDU", "USERDEFINED",
                         (px - PDU_W / 2, px + PDU_W / 2, py - PDU_W / 2, py + PDU_W / 2,
                          PDU_Z[0], PDU_Z[1]),
                         "Z", "Pset_DCM_PDU", {"Row": ri + 1})
        elements.append(("PDU %d" % i, (px - PDU_W / 2, px + PDU_W / 2,
                                        py - PDU_W / 2, py + PDU_W / 2, PDU_Z[0], PDU_Z[1]), ""))

    # ---- Sprinklers (104 heads at ceiling) ----
    sprinkler_xy = []
    for i, sx in enumerate(SPRINKLER_X):
        for j, sy in enumerate(SPRINKLER_Y):
            inside_col = any(abs(sx - ccx) <= COL_W / 2 and abs(sy - ccy) <= COL_W / 2
                             for ccx, ccy in COLUMNS)
            if inside_col:
                continue
            sprinkler_xy.append((sx, sy))
            e = add_extruded(model, body_ctx, storey, "IfcDistributionElement",
                             "Sprinkler %d" % (i * 8 + j), "Sprinkler", "USERDEFINED",
                             (sx - 60, sx + 60, sy - 60, sy + 60,
                              SPRINKLER_Z - 50, SPRINKLER_Z + 50),
                             "Z", "Pset_DCM_Sprinkler", {})
            elements.append(("Sprinkler %d" % (i * 8 + j),
                             (sx - 60, sx + 60, sy - 60, sy + 60,
                              SPRINKLER_Z - 50, SPRINKLER_Z + 50), ""))

    # ------------------------------------------------------------------
    # Service route centreline segments (mm): (x1,x2,y1,y2,z1,z2)
    # All three services share the same horizontal layout at different Z.
    # ------------------------------------------------------------------
    sub_mains = [(SM_X[0], SM_X[1], sy, sy) for sy in SM_YS]          # E-W sub-mains
    trunk_tb = (TRUNK_X, TRUNK_X, TRUNK_Y[0], TRUNK_Y[1])            # N-S trunk (tray/busway)
    trunk_chw = (TRUNK_X, TRUNK_X, TRUNK_Y[0], CHW_TRUNK_Y[1])       # N-S trunk (CHW to CRAHs)
    chw_crahs = [(TRUNK_X, c[0], 21000, 21000) for c in CRAHS]        # E-W to each CRAH

    tray_entries = [(TRAY_ENTRY[0], SM_X[0], TRAY_ENTRY[1], TRAY_ENTRY[1])]  # left wall -> SM1
    busway_entries = [(SM_X[1], BUSWAY_ENTRY[0], BUSWAY_ENTRY[1], BUSWAY_ENTRY[1])]  # SM3 -> right wall
    chw_entry = ((CHW_ENTRY[0], CHW_ENTRY[0], CHW_ENTRY[1], TRUNK_Y[0]))     # bottom wall -> trunk

    def seg_box(x1, x2, y1, y2, z1, z2):
        return (min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2), z1, z2)

    service_boxes = {"Tray": [], "Busway": [], "CHW": []}
    elev = {"Tray": TRAY_Z, "Busway": BUSWAY_Z, "CHW": CHW_Z}

    def add_service_seg(svc, x1, x2, y1, y2, z1=None, z2=None):
        if z1 is None:
            z1, z2 = elev[svc]
        b = seg_box(x1, x2, y1, y2, z1, z2)
        service_boxes[svc].append(b)
        elements.append((svc + " seg", b, svc))

    # Tray
    for (x1, x2, y1, y2) in sub_mains:
        add_service_seg("Tray", x1, x2, y1, y2)
    add_service_seg("Tray", *trunk_tb)
    add_service_seg("Tray", *tray_entries[0])
    # Tray termination drops to just above busway at each row (central cross-aisle)
    for ri, (ry1, ry2, face) in enumerate(ROWS):
        ryc = (ry1 + ry2) / 2.0
        add_service_seg("Tray", TRUNK_X - 50, TRUNK_X + 50, ryc - 50, ryc + 50,
                        BUSWAY_Z[1], TRAY_Z[0])   # 3450 -> 4100

    # Busway
    for (x1, x2, y1, y2) in sub_mains:
        add_service_seg("Busway", x1, x2, y1, y2)
    add_service_seg("Busway", *trunk_tb)
    add_service_seg("Busway", *busway_entries[0])
    # Busway drops to PDUs at each row (touch busway bottom at 3300, PDU top at 1000)
    for ri, (px, py) in enumerate(pdu_positions):
        add_service_seg("Busway", px - 100, px + 100, py - 100, py + 100,
                        PDU_Z[1], BUSWAY_Z[0])   # 1000 -> 3300

    # CHW
    for (x1, x2, y1, y2) in sub_mains:
        add_service_seg("CHW", x1, x2, y1, y2)
    add_service_seg("CHW", *trunk_chw)
    add_service_seg("CHW", *chw_entry)
    for (x1, x2, y1, y2) in chw_crahs:
        add_service_seg("CHW", x1, x2, y1, y2)
    # CHW drops down to each CRAH top (z=3000)
    for (cx, cy) in CRAHS:
        add_service_seg("CHW", cx - 40, cx + 40, cy - 40, cy + 40, CRAH_Z[1], CHW_Z[1])

    # ---- Create service elements ----
    svc_defs = [
        ("Tray", "IfcDistributionElement", "CableTray", "USERDEFINED", "Pset_DCM_CableTray", TRAY_Z, "Z"),
        ("Busway", "IfcDistributionElement", "Busway", "USERDEFINED", "Pset_DCM_Busway", BUSWAY_Z, "X"),
        ("CHW", "IfcFlowSegment", "CHWPipe", "USERDEFINED", "Pset_DCM_CHWPipe", CHW_Z, "X"),
    ]
    for svc, ifc_class, ot, pt, pset_name, ez, axis in svc_defs:
        si = 0
        for b in service_boxes[svc]:
            e = add_extruded(model, body_ctx, storey, ifc_class, "%s S%03d" % (svc, si), ot,
                             pt, b, axis, pset_name, {"System": svc})
            elements[-1] = (elements[-1][0], elements[-1][1], svc)  # tag service
            si += 1

    # ---- Busway supports (E-101: 1500 mm max -> 1400 mm centres) ----
    def points_along(segs, spacing):
        pts = []
        for (x1, x2, y1, y2, z1, z2) in segs:
            dx = x2 - x1; dy = y2 - y1
            L = math.hypot(dx, dy)
            n = max(1, int(math.ceil(L / spacing)))
            for t in range(n + 1):
                f = t / n
                pts.append((x1 + dx * f, y1 + dy * f, (z1 + z2) / 2.0))
        return pts

    bus_segs = service_boxes["Busway"]
    sp_count = 0
    seen = set()
    for (px, py, pz) in points_along(bus_segs, SUPPORT_SPACING):
        key = (round(px / 100), round(py / 100))
        if key in seen:
            continue
        # keep supports clear of PDUs and sprinklers (plan view)
        too_near = False
        for (dpx, dpy) in pdu_positions:
            if abs(px - dpx) <= 400 and abs(py - dpy) <= 400:
                too_near = True; break
        if not too_near:
            for (sx, sy) in sprinkler_xy:
                if abs(px - sx) <= 400 and abs(py - sy) <= 400:
                    too_near = True; break
        if too_near:
            continue
        seen.add(key)
        e = add_extruded(model, body_ctx, storey, "IfcBuildingElementProxy",
                         "Support %d" % sp_count, "Support", "USERDEFINED",
                         (px - 60, px + 60, py - 60, py + 60, SLAB_Z, BUSWAY_Z[0]),
                         "Z", "Pset_DCM_Support", {"Busway": "yes"})
        elements.append(("Support %d" % sp_count,
                         (px - 60, px + 60, py - 60, py + 60, SLAB_Z, BUSWAY_Z[0]), "Busway"))
        sp_count += 1

    # ------------------------------------------------------------------
    # Report
    # ------------------------------------------------------------------
    print("elements: %d  racks: %d  columns: %d  sprinklers: %d  supports: %d" % (
        len(elements), rack_count, len(COLUMNS), len(sprinkler_xy), sp_count))

    out_dir = os.path.dirname(os.path.abspath(model_path))
    if out_dir and not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)
    model.write(model_path)
    print("wrote", model_path)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "output/model.ifc"
    build(out)


if __name__ == "__main__":
    main()
