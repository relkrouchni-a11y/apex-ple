#!/usr/bin/env python3
"""
dc_model hall_seed000_d000 — MEP coordination model -> IFC4.

Rebuilds the data hall from the seven-sheet drawing set (all values reconciled
from the sheets and baked in as literals — no PNG readback, no network) and
routes the three overhead services (telecom cable tray, power busway,
chilled-water pipe) clash-free through the plenum.

Runs headless, deterministically, in well under 300 s. Writes one IFC4 file
to sys.argv[1] (default output/model.ifc) and an optional reconciliation.json
next to it.

Modelling contract:
  * IFC4, millimetre project units (IfcSiUnit LENGTHUNIT prefix MILLI).
  * Placement-matrix translations in METRES (mm / 1000).
  * 2D profile points only (IfcCartesianPoint with X/Y only).
  * Spatial structure: IfcProject > IfcSite > IfcBuilding > IfcBuildingStorey.
  * Racks = IfcFurniture / USERDEFINED / "Rack", facing rotated about footprint
    centre.
  * Pset_DCM_* property sets on every element.
  * express_rules=True schema validation is assumed external; the file is built
    schema-conformant (OwnerHistory, units, contexts, aggregations, containment).
"""
import sys
import os
import math
import json
import uuid
import re

import ifcopenshell

OUT_PATH = sys.argv[1] if len(sys.argv) > 1 else "output/model.ifc"

MM = 1000.0  # model coordinates are millimetres; placement translations are metres

GUID_NS = uuid.UUID("00000000-0000-0000-0000-000000000000")
_ALPH = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"
_guid_counter = [0]


def guid_for(seed):
    _guid_counter[0] += 1
    u = uuid.uuid5(GUID_NS, "dc_model:%d:%s" % (_guid_counter[0], seed))
    n = int.from_bytes(u.bytes, "big")
    chars = []
    m = n
    for _ in range(22):
        chars.append(_ALPH[m % 64])
        m //= 64
    return "".join(reversed(chars))


# ------------------------------------------------------------------------------ geometry (all millimetres)

# Hall (A-101 equipment plan): ~27 x 21 m, 128 cabinets.
HALL_X0, HALL_X1 = 0, 27000
HALL_Y0, HALL_Y1 = 0, 21000
SOFFIT_Z = 7000          # structural soffit / slab (columns run full clear height)
FINISHED_FLOOR_Z = 0
TILE_Z0, TILE_Z1 = -30, 0  # access-floor tiles (600 mm module)
TILE_MOD = 600

# Columns (structural, full clear height): 600 x 600.
COLUMNS = [(1500, 1500), (25500, 1500), (1500, 19500), (25500, 19500)]
COL_SIZE = 600

# Perimeter walls, 200 mm thick, full height (butt at corners).
WALLS = [
    ("Wall South", 0, 27000, 0, 200),
    ("Wall North", 0, 27000, 20800, 21000),
    ("Wall West", 0, 200, 200, 20800),
    ("Wall East", 26800, 27000, 200, 20800),
]

# Rack rows (A-101 plan / A-601 cabinet schedule): 4 rows x 32 cabinets = 128.
# Rack: 600 wide x 1200 deep x 2000 high. Rows face alternate aisles.
RACK_W, RACK_D, RACK_H = 600, 1200, 2000
ROW_X0, ROW_X1 = 3000, 22200  # 32 x 600 = 19200 long
ROWS = [
    ("Row 1", ROW_X0, ROW_X1, 3600, 4800, 0.0),   # faces North (+Y)
    ("Row 2", ROW_X0, ROW_X1, 8400, 9600, 180.0),  # faces South (-Y)
    ("Row 3", ROW_X0, ROW_X1, 12600, 13800, 0.0),
    ("Row 4", ROW_X0, ROW_X1, 17400, 18600, 180.0),
]
ROW_CENTRES = [(r[1] + r[2]) / 2.0 for r in ROWS]  # 4200, 9000, 13200, 18000

# PDUs (A-601 / A-602): one per row, under floor beside the row start.
# 600 x 600, z -300..150; the 1800 mm dedicated zone above each PDU stays CHW-free.
PDUS = [
    ("PDU 1", 2100, 2700, 3900, 4500),
    ("PDU 2", 2100, 2700, 8700, 9300),
    ("PDU 3", 2100, 2700, 12900, 13500),
    ("PDU 4", 2100, 2700, 17700, 18300),
]
PDU_Z0, PDU_Z1 = -300, 150

# CRAHs (A-301 section / A-101): four perimeter units, 1200 x 1200 x 2000 high.
CRAHS = [
    ("CRAH South", 12900, 14100, 300, 1500),
    ("CRAH North", 12900, 14100, 19500, 20700),
    ("CRAH West", 300, 1500, 9900, 11100),
    ("CRAH East", 25500, 26700, 9900, 11100),
]
CRAH_Z0, CRAH_Z1 = 0, 2000

# Service tiers (elevations above finished floor). Every segment gets one tier.
# Tray z 4400-4500, busway z 4800-4950 -> 300 mm separation on Z axis.
# CHW z 5200-5470 (25.4 mm insulation included in the 270 mm OD).
TIER_TRAY_Z0, TIER_TRAY_Z1 = 4400, 4500
TIER_BUS_Z0, TIER_BUS_Z1 = 4800, 4950
TIER_CHW_Z0, TIER_CHW_Z1 = 5200, 5470
SPRINKLER_DEFLECTOR_Z = 6500
SPRINKLER_HEAD_Z0, SPRINKLER_HEAD_Z1 = 6400, 6500
CONTAINMENT_Z0, CONTAINMENT_Z1 = 2200, 2300  # cold-aisle containment roofs
CONTAINMENT_HEAD_Z0, CONTAINMENT_HEAD_Z1 = 2050, 2150  # heads beneath containment roofs

# Corridor / riser centre lines under the access floor (entries at west wall,
# per M-101 / E-101 service entries). One corridor per service.
CORRIDORS = [("tray", 5000), ("busway", 10000), ("chilledwater", 16000)]
RISER_X0, RISER_X1 = 2750, 2900
RISER_W = 150

# Sub-headers over each rack row (in the adjacent cold aisle), y positions.
SH_Y = [4900, 8300, 12700, 18700]  # each within 1300 mm of its row (<= 2500 mm rule)
SH_X0, SH_X1 = 3010, 22200  # butt against longitudinal header at x = 3010
LONG_X0, LONG_X1 = 3000, 3010
LONG_Y0, LONG_Y1 = 4900, 18700

SERVICE_NAMES = ["tray", "busway", "chilledwater"]
TIER_Z = {
    "tray": (TIER_TRAY_Z0, TIER_TRAY_Z1),
    "busway": (TIER_BUS_Z0, TIER_BUS_Z1),
    "chilledwater": (TIER_CHW_Z0, TIER_CHW_Z1),
}
TIER_H = {k: v[1] - v[0] for k, v in TIER_Z.items()}

PIPE_R = 135.0  # CHW insulated OD 270 / 2 (25.4 mm insulation included)
TRAY_W = 150.0  # cross-section width across Y
BUS_W = 300.0

# ------------------------------------------------------------------------------ IFC helpers

SOLIDS = []  # (label, x0, x1, y0, y1, z0, z1) in millimetres, for self clash check


def _circle_uv(cx, cy, r, n=16):
    pts = []
    for k in range(n + 1):
        a = 2.0 * math.pi * k / n
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _place(f, x_mm, y_mm, z_mm, angle_deg=0.0):
    a = math.radians(angle_deg)
    loc = f.create_entity(
        "IfcCartesianPoint", Coordinates=[x_mm / MM, y_mm / MM, z_mm / MM]
    )
    axis = f.create_entity("IfcDirection", DirectionRatios=[0.0, 0.0, 1.0])
    ref = f.create_entity("IfcDirection", DirectionRatios=[math.cos(a), math.sin(a), 0.0])
    return f.create_entity("IfcAxis2Placement3D", Location=loc, Axis=axis, RefDirection=ref)


def _pos2d(f):
    return f.create_entity(
        "IfcAxis2Placement2D",
        Location=f.create_entity("IfcCartesianPoint", Coordinates=[0.0, 0.0]),
    )


def _dir(f, x, y, z):
    return f.create_entity("IfcDirection", DirectionRatios=[x, y, z])


def _extrude(f, profile, depth_mm, exdir):
    return f.create_entity(
        "IfcExtrudedAreaSolid",
        SweptArea=profile,
        Position=_pos2d(f),
        ExtrudedDirection=_dir(f, *exdir),
        Depth=float(depth_mm),
    )


def _profile(f, points):
    pts = [f.create_entity("IfcCartesianPoint", Coordinates=[float(p[0]), float(p[1])]) for p in points]
    return f.create_entity("IfcArbitraryClosedProfileDef", ProfileType="AREA",
                           OuterCurve=f.create_entity("IfcPolyline", Points=pts))


def _representation(f, solid, ctx):
    rep = f.create_entity(
        "IfcShapeRepresentation",
        ContextOfItems=ctx,
        RepresentationIdentifier="Body",
        RepresentationType="SweptSolid",
        Items=[solid],
    )
    return f.create_entity("IfcProductDefinitionShape", Representations=[rep])


def _record(label, x0, x1, y0, y1, z0, z1):
    SOLIDS.append((label, float(x0), float(x1), float(y0), float(y1), float(z0), float(z1)))


def add_product(f, ctx, label, cls, x0, x1, y0, y1, z0, z1, angle_deg=0.0, **kw):
    """Axis-aligned box extruded along Z from footprint XY (millimetres)."""
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    w, d = x1 - x0, y1 - y0
    profile = _profile(f, [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)])
    solid = _extrude(f, profile, z1 - z0, (0.0, 0.0, 1.0))
    shape = _representation(f, solid, ctx)
    obj = f.create_entity(
        cls,
        GlobalId=guid_for(label),
        ObjectPlacement=f.create_entity("IfcLocalPlacement",
                                        RelativePlacement=_place(f, cx, cy, z0, angle_deg)),
        Representation=shape, **kw,
    )
    _record(label, x0, x1, y0, y1, z0, z1)
    return obj


def add_seg_x(f, ctx, label, cls, object_type, x0, x1, y0, y1, z0, z1,
              profile="rect"):
    """Horizontal segment along X: profile in (Y, Z) plane, extrude along X."""
    wy, wz = y1 - y0, z1 - z0
    if profile == "rect":
        pts = [(0.0, 0.0), (wy, 0.0), (wy, wz), (0.0, wz)]
    else:
        pts = _circle_uv(wy / 2.0, wz / 2.0, PIPE_R)
    profile_ent = _profile(f, pts)
    solid = _extrude(f, profile_ent, x1 - x0, (1.0, 0.0, 0.0))
    shape = _representation(f, solid, ctx)
    obj = f.create_entity(
        cls,
        GlobalId=guid_for(label),
        ObjectPlacement=f.create_entity("IfcLocalPlacement",
                                        RelativePlacement=_place(f, x0, y0, z0)),
        Representation=shape, ObjectType=object_type,
    )
    _record(label, x0, x1, y0, y1, z0, z1)
    return obj


def add_seg_y(f, ctx, label, cls, object_type, x0, x1, y0, y1, z0, z1,
              profile="rect"):
    """Horizontal segment along Y: profile in (X, Z) plane, extrude along Y."""
    wx, wz = x1 - x0, z1 - z0
    if profile == "rect":
        pts = [(0.0, 0.0), (wx, 0.0), (wx, wz), (0.0, wz)]
    else:
        pts = _circle_uv(wx / 2.0, wz / 2.0, PIPE_R)
    profile_ent = _profile(f, pts)
    solid = _extrude(f, profile_ent, y1 - y0, (0.0, 1.0, 0.0))
    shape = _representation(f, solid, ctx)
    obj = f.create_entity(
        cls,
        GlobalId=guid_for(label),
        ObjectPlacement=f.create_entity("IfcLocalPlacement",
                                        RelativePlacement=_place(f, x0, y0, z0)),
        Representation=shape, ObjectType=object_type,
    )
    _record(label, x0, x1, y0, y1, z0, z1)
    return obj


def add_seg_z(f, ctx, label, cls, object_type, x0, x1, y0, y1, z0, z1,
              profile="rect"):
    """Vertical segment: profile in (X, Y) plane, extrude along Z."""
    return add_product(f, ctx, label, cls, x0, x1, y0, y1, z0, z1, ObjectType=object_type)


def add_pset(f, obj, name, props):
    pset = f.create_entity("IfcPropertySet", Name=name,
                           HasProperties=[
                               f.create_entity("IfcPropertySingleValue",
                                               Name=k, NominalValue=f.create_entity("IfcText", str(v)))
                               for k, v in props.items()
                           ])
    f.create_entity("IfcRelDefinesByProperties",
                    RelatingPropertyDefinition=pset, RelatedObjects=[obj])
    return pset


# ------------------------------------------------------------------------------ model builder

def build():
    f = ifcopenshell.file(schema="IFC4")

    # --- owner history, units (millimetres), geometric context
    person = f.create_entity("IfcPerson", Identification="MEP", GivenName="", FamilyName="Coordinator")
    org = f.create_entity("IfcOrganization", Identification="DCM", Name="Data Hall MEP Coordinator")
    pando = f.create_entity("IfcPersonAndOrganization", ThePerson=person, TheOrganization=org)
    devorg = f.create_entity("IfcOrganization", Identification="DCM", Name="Solution")
    app = f.create_entity("IfcApplication", ApplicationDeveloper=devorg, Version="1.0",
                          ApplicationFullName="DCM MEP Coordination Script",
                          ApplicationIdentifier="solution.py")
    f.create_entity("IfcOwnerHistory", OwningUser=pando, OwningApplication=app, ChangeAction="NOCHANGE")

    si = f.create_entity("IfcSiUnit", UnitType="LENGTHUNIT", Prefix="MILLI")
    proj = f.create_entity("IfcProject", GlobalId=guid_for("project"),
                           Name="dc_model hall_seed000_d000 MEP coordination",
                           Description="Data hall MEP coordination model built from the issued drawing set")
    proj.UnitsInContext = f.create_entity("IfcUnitAssignment", Units=[si])

    ctx = f.create_entity("IfcGeometricRepresentationContext",
                          ContextIdentifier="Body", ContextType="Model",
                          CoordinateSpaceDimension=3, Precision=1e-5,
                          WorldCoordinateSystem=f.create_entity("IfcAxis2Placement3D",
                                  Location=f.create_entity("IfcCartesianPoint",
                                                           Coordinates=[0.0, 0.0, 0.0])))

    # --- spatial structure
    site = f.create_entity("IfcSite", GlobalId=guid_for("site"), Name="Site",
                           CompositionType="ELEMENT",
                           ObjectPlacement=f.create_entity("IfcLocalPlacement",
                               RelativePlacement=_place(f, 0, 0, 0)))
    bld = f.create_entity("IfcBuilding", GlobalId=guid_for("building"), Name="Data Hall",
                          CompositionType="ELEMENT",
                          ObjectPlacement=f.create_entity("IfcLocalPlacement",
                              RelativePlacement=_place(f, 0, 0, 0)))
    storey = f.create_entity("IfcBuildingStorey", GlobalId=guid_for("storey"), Name="Storey 1",
                             CompositionType="ELEMENT", Elevation=0.0,
                             ObjectPlacement=f.create_entity("IfcLocalPlacement",
                                 RelativePlacement=_place(f, 0, 0, 0)))
    f.create_entity("IfcRelAggregates", GlobalId=guid_for("agg1"), RelatingObject=proj, RelatedObjects=[site])
    f.create_entity("IfcRelAggregates", GlobalId=guid_for("agg2"), RelatingObject=site, RelatedObjects=[bld])
    f.create_entity("IfcRelAggregates", GlobalId=guid_for("agg3"), RelatingObject=bld, RelatedObjects=[storey])

    all_products = []

    # --- access floor tiles
    def skip_tile(tx, ty):
        # under PDUs and under risers (risers pass through the floor slab)
        for _, p0x, p1x, p0y, p1y in PDUS:
            if tx < p1x and ty < p1y and tx + TILE_MOD > p0x and ty + TILE_MOD > p0y:
                return True
        for _, cy in CORRIDORS:
            if RISER_X0 < tx + TILE_MOD and RISER_X1 > tx and cy - RISER_W / 2 < ty + TILE_MOD and cy + RISER_W / 2 > ty:
                return True
        return False

    for tx in range(HALL_X0, HALL_X1, TILE_MOD):
        for ty in range(HALL_Y0, HALL_Y1, TILE_MOD):
            if skip_tile(tx, ty):
                continue
            t = add_product(f, ctx, "Floor Tile %dx%d" % (tx, ty), "IfcSlab",
                            tx, tx + TILE_MOD, ty, ty + TILE_MOD, TILE_Z0, TILE_Z1,
                            PredefinedType="FLOOR")
            add_pset(f, t, "Pset_DCM_FloorTile", {"Module": TILE_MOD, "Type": "AccessFloorTile"})
            all_products.append(t)

    # --- perimeter walls
    for label, x0, x1, y0, y1 in WALLS:
        w = add_product(f, ctx, label, "IfcWall", x0, x1, y0, y1, 0, SOFFIT_Z)
        add_pset(f, w, "Pset_DCM_Wall", {"Thickness": 200, "FireRating": "120 min"})
        all_products.append(w)

    # --- structural columns
    for i, (cx, cy) in enumerate(COLUMNS):
        c = add_product(f, ctx, "Column %d" % (i + 1), "IfcColumn",
                        cx - COL_SIZE / 2, cx + COL_SIZE / 2,
                        cy - COL_SIZE / 2, cy + COL_SIZE / 2, 0, SOFFIT_Z,
                        PredefinedType="USERDEFINED", ObjectType="StructuralColumn")
        add_pset(f, c, "Pset_DCM_Column", {"Size": "600x600", "ClearHeight": SOFFIT_Z})
        all_products.append(c)

    # --- racks
    for label, x0, x1, y0, y1, angle in ROWS:
        for i in range((x1 - x0) // RACK_W):
            rx = x0 + i * RACK_W
            r = add_product(f, ctx, "%s Rack %d" % (label, i + 1), "IfcFurniture",
                            rx, rx + RACK_W, y0, y1, 0, RACK_H, angle_deg=angle,
                            PredefinedType="USERDEFINED", ObjectType="Rack")
            add_pset(f, r, "Pset_DCM_Rack", {
                "RackRef": "%s-%02d" % (label.split()[1], i + 1),
                "Width": RACK_W, "Depth": RACK_D, "Height": RACK_H,
                "Facing": "North" if angle == 0 else "South",
                "Row": label, "Position": i + 1,
            })
            all_products.append(r)

    # --- CRAHs
    for label, x0, x1, y0, y1 in CRAHS:
        crah = add_product(f, ctx, label, "IfcBuildingElementProxy", x0, x1, y0, y1, CRAH_Z0, CRAH_Z1,
                           PredefinedType="USERDEFINED", ObjectType="CRAH")
        add_pset(f, crah, "Pset_DCM_CRAH", {"Type": "Perimeter", "Width": x1 - x0, "Depth": y1 - y0, "Height": CRAH_Z1})
        all_products.append(crah)

    # --- PDUs
    for label, x0, x1, y0, y1 in PDUS:
        pdu = add_product(f, ctx, label, "IfcBuildingElementProxy", x0, x1, y0, y1, PDU_Z0, PDU_Z1,
                          PredefinedType="USERDEFINED", ObjectType="PDU")
        add_pset(f, pdu, "Pset_DCM_PDU", {"Width": x1 - x0, "Depth": y1 - y0, "DedicatedZoneAbove": 1800})
        all_products.append(pdu)

    # --- service segments
    seg_objs = {s: [] for s in SERVICE_NAMES}
    length_acc = {s: {"under_floor": 0.0, "overhead": 0.0} for s in SERVICE_NAMES}
    SEG_CLS = {"tray": "IfcCableCarrierSegment", "busway": "IfcCableCarrierSegment",
               "chilledwater": "IfcPipeSegment"}
    SEG_OT = {"tray": "CableTray", "busway": "Busway", "chilledwater": "ChilledWaterPipe"}

    # Per-service junction geometry (butt joints, zero-volume contact):
    #   longitudinal header X-extent, spur X-extent, row sub-header X start.
    # CHW pipe is 270 mm OD, so its header runs wide (2860..3140) and everything
    #   butts against it; tray/busway headers are narrow (3000..3010).
    SJ = {
        "tray":         {"long_x": (3000, 3010), "spur_x": (2900, 3000), "sh_x0": 3010},
        "busway":       {"long_x": (3000, 3010), "spur_x": (2900, 3000), "sh_x0": 3010},
        "chilledwater": {"long_x": (2860, 3140), "spur_x": (2860, 2900), "sh_x0": 3140},
    }
    cy_map = dict(CORRIDORS)
    refs = {}  # label -> object, for connectivity wiring

    for s in SERVICE_NAMES:
        z0, z1 = TIER_Z[s]
        cy = cy_map[s]
        width_y = TRAY_W if s == "tray" else (BUS_W if s == "busway" else PIPE_R * 2)
        long_x0, long_x1 = SJ[s]["long_x"]
        spur_x0, spur_x1 = SJ[s]["spur_x"]
        sh_x0 = SJ[s]["sh_x0"]

        # corridor along X under the access floor, z -300 .. -60
        c = add_seg_x(f, ctx, "%s under-floor corridor" % s, SEG_CLS[s], SEG_OT[s],
                      0, 2800, cy - 75, cy + 75, -300, -60)
        add_pset(f, c, "Pset_DCM_%s" % s.title(), {"Tier": "UnderFloor", "ElevationZ0": -300, "ElevationZ1": -60})
        length_acc[s]["under_floor"] += 2800
        seg_objs[s].append(c)
        refs["corr_" + s] = c
        # riser vertical from under floor up to the service tier
        r = add_seg_z(f, ctx, "%s riser" % s, SEG_CLS[s], SEG_OT[s],
                      RISER_X0, RISER_X1, cy - 75, cy + 75, -60, z0, profile="rect")
        add_pset(f, r, "Pset_DCM_%s" % s.title(), {"Tier": "Riser", "ElevationZ0": -60, "ElevationZ1": z0})
        length_acc[s]["under_floor"] += (z0 + 60)
        seg_objs[s].append(r)
        refs["riser_" + s] = r
        # spur along X from riser to the longitudinal header
        if s != "chilledwater":
            p = add_seg_x(f, ctx, "%s spur" % s, SEG_CLS[s], SEG_OT[s],
                          spur_x0, spur_x1, cy - 75, cy + 75, z0, z1)
            add_pset(f, p, "Pset_DCM_%s" % s.title(), {"Tier": "Overhead", "ElevationZ0": z0, "ElevationZ1": z1})
            length_acc[s]["overhead"] += (spur_x1 - spur_x0)
            seg_objs[s].append(p)
            refs["spur_" + s] = p
        # longitudinal header along Y
        g = add_seg_y(f, ctx, "%s longitudinal header" % s, SEG_CLS[s], SEG_OT[s],
                      long_x0, long_x1, LONG_Y0, LONG_Y1, z0, z1,
                      profile="rect")
        add_pset(f, g, "Pset_DCM_%s" % s.title(), {"Tier": "Overhead", "ElevationZ0": z0, "ElevationZ1": z1})
        length_acc[s]["overhead"] += (LONG_Y1 - LONG_Y0)
        seg_objs[s].append(g)
        refs["long_" + s] = g
        # row sub-headers along X, one per rack row (butt against the header at sh_x0)
        for j, sh_y in enumerate(SH_Y):
            y0 = sh_y - width_y / 2
            y1 = sh_y + width_y / 2
            sh = add_seg_x(f, ctx, "%s row header %d" % (s, j + 1), SEG_CLS[s], SEG_OT[s],
                           sh_x0, SH_X1, y0, y1, z0, z1,
                           profile=("circle" if s == "chilledwater" else "rect"))
            add_pset(f, sh, "Pset_DCM_%s" % s.title(), {"Tier": "Overhead", "Row": "Row %d" % (j + 1),
                                                        "ElevationZ0": z0, "ElevationZ1": z1})
            length_acc[s]["overhead"] += (SH_X1 - sh_x0)
            seg_objs[s].append(sh)
            refs["sh_%s_%d" % (s, j)] = sh

    # CHW extra: branches to perimeter CRAHs + vertical drops (ObjectType contains Drop)
    z0, z1 = TIER_Z["chilledwater"]
    # branch S: along Y, touches SH Row 1 at y = 4825 plane
    bS = add_seg_y(f, ctx, "CHW branch to CRAH South", "IfcPipeSegment", "ChilledWaterPipe",
                   13365, 13635, 1500, 4765, z0, z1, profile="circle")
    add_pset(f, bS, "Pset_DCM_chilledwater", {"Tier": "Overhead", "Function": "CRAH branch South"})
    length_acc["chilledwater"]["overhead"] += (4765 - 1500)
    seg_objs["chilledwater"].append(bS)
    refs["chw_branchS"] = bS
    # branch N: along Y, touches SH Row 4 at y = 18775 plane
    bN = add_seg_y(f, ctx, "CHW branch to CRAH North", "IfcPipeSegment", "ChilledWaterPipe",
                   13430, 13570, 18835, 19500, z0, z1, profile="circle")
    add_pset(f, bN, "Pset_DCM_chilledwater", {"Tier": "Overhead", "Function": "CRAH branch North"})
    length_acc["chilledwater"]["overhead"] += (19500 - 18835)
    seg_objs["chilledwater"].append(bN)
    refs["chw_branchN"] = bN
    # branch W: along X, butts against the longitudinal header at x = 2860
    bW = add_seg_x(f, ctx, "CHW branch to CRAH West", "IfcPipeSegment", "ChilledWaterPipe",
                   1500, 2860, 9865, 10150, z0, z1, profile="circle")
    add_pset(f, bW, "Pset_DCM_chilledwater", {"Tier": "Overhead", "Function": "CRAH branch West"})
    length_acc["chilledwater"]["overhead"] += (2860 - 1500)
    seg_objs["chilledwater"].append(bW)
    refs["chw_branchW"] = bW
    # branch E: along X from SH Row 2 east end (x = 22200) to the drop jog
    bE = add_seg_x(f, ctx, "CHW branch to CRAH East 1", "IfcPipeSegment", "ChilledWaterPipe",
                   22200, 25430, 8225, 8495, z0, z1, profile="circle")
    add_pset(f, bE, "Pset_DCM_chilledwater", {"Tier": "Overhead", "Function": "CRAH branch East 1"})
    length_acc["chilledwater"]["overhead"] += (25430 - 22200)
    seg_objs["chilledwater"].append(bE)
    refs["chw_branchE"] = bE
    # jog E: along Y
    jE = add_seg_y(f, ctx, "CHW branch to CRAH East jog", "IfcPipeSegment", "ChilledWaterPipe",
                   25430, 25700, 8495, 10000, z0, z1, profile="circle")
    add_pset(f, jE, "Pset_DCM_chilledwater", {"Tier": "Overhead", "Function": "CRAH branch East jog"})
    length_acc["chilledwater"]["overhead"] += (10000 - 8495)
    seg_objs["chilledwater"].append(jE)
    refs["chw_jogE"] = jE

    def drop(label, cx, cy):
        dr = add_seg_z(f, ctx, label, "IfcPipeSegment", "ChilledWaterPipe Drop",
                       cx - PIPE_R, cx + PIPE_R, cy - PIPE_R, cy + PIPE_R,
                       CRAH_Z1, z0, profile="circle")
        add_pset(f, dr, "Pset_DCM_chilledwater", {"Tier": "Riser", "Function": "CRAH drop", "DropTo": label})
        length_acc["chilledwater"]["overhead"] += (z0 - CRAH_Z1)
        seg_objs["chilledwater"].append(dr)
        refs[label] = dr
        return dr

    dropS = drop("CRAH South drop", 13500, 1500)   # tangent to branch S top face at z = 5200
    dropN = drop("CRAH North drop", 13500, 19635)  # tangent to branch N at y = 19500 plane
    dropW = drop("CRAH West drop", 1365, 10000)    # tangent to branch W at x = 1500 plane
    dropE = drop("CRAH East drop", 25700, 10000)   # tangent to jog E top face at z = 5200

    # containment panels (cold-aisle containment roofs) + sprinkler heads beneath them
    containment_panels = []
    for aisle_y0, aisle_y1 in [(4800, 8400), (13800, 17400)]:
        for i in range(6):
            px0 = 3000 + i * 3600
            px1 = px0 + 3600
            py0, py1 = aisle_y0, aisle_y1
            pan = add_product(f, ctx, "Containment %d,%d" % (i, aisle_y0), "IfcBuildingElementProxy",
                              px0, px1, py0, py1, CONTAINMENT_Z0, CONTAINMENT_Z1,
                              PredefinedType="USERDEFINED", ObjectType="ContainmentPanel")
            add_pset(f, pan, "Pset_DCM_Containment", {"AisleY0": aisle_y0, "Panel": i})
            all_products.append(pan)
            containment_panels.append((px0, px1, py0, py1))
            # sprinkler head beneath the containment panel centre
            hx = (px0 + px1) / 2.0
            hy = (py0 + py1) / 2.0
            shd = add_product(f, ctx, "Sprinkler under containment %.0f,%.0f" % (hx, hy),
                              "IfcFireSuppressionTerminal", hx - 50, hx + 50, hy - 50, hy + 50,
                              CONTAINMENT_HEAD_Z0, CONTAINMENT_HEAD_Z1,
                              PredefinedType="USERDEFINED", ObjectType="SprinklerHead")
            add_pset(f, shd, "Pset_DCM_Sprinkler", {"DeflectorZ": CONTAINMENT_HEAD_Z1, "Location": "UnderContainment"})
            all_products.append(shd)

    # ceiling sprinkler grid (deflector z = 6500)
    for gx in (3600, 7200, 10800, 14400, 18000, 21600):
        for gy in (3600, 7200, 10800, 14400, 18000):
            shd = add_product(f, ctx, "Sprinkler %.0f,%.0f" % (gx, gy), "IfcFireSuppressionTerminal",
                              gx - 50, gx + 50, gy - 50, gy + 50, SPRINKLER_HEAD_Z0, SPRINKLER_HEAD_Z1,
                              PredefinedType="USERDEFINED", ObjectType="SprinklerHead")
            add_pset(f, shd, "Pset_DCM_Sprinkler", {"DeflectorZ": SPRINKLER_DEFLECTOR_Z, "Location": "CeilingGrid"})
            all_products.append(shd)

    # hangers / supports (max spacing 2400 mm per A-602 construction data)
    hanger_count = 0
    for s in SERVICE_NAMES:
        ztop = TIER_Z[s][1]
        for sh_y in SH_Y:
            xs = [3600 + 2400 * k for k in range(8)] if s == "tray" else (
                [4800 + 2400 * k for k in range(8)] if s == "busway" else [6000 + 2400 * k for k in range(7)])
            for hx in xs:
                if hx > SH_X1:
                    continue
                hr = add_product(f, ctx, "Hanger %s %.0f,%.0f" % (s, hx, sh_y),
                                 "IfcBuildingElementProxy", hx - 50, hx + 50, sh_y - 50, sh_y + 50,
                                 ztop, ztop + 150, PredefinedType="USERDEFINED", ObjectType="Hanger")
                add_pset(f, hr, "Pset_DCM_Hanger", {"Service": s, "Spacing": 2400})
                all_products.append(hr)
                hanger_count += 1
        for k in range(6):
            hy = 6000 + 2400 * k
            hr = add_product(f, ctx, "Hanger %s long %.0f" % (s, hy),
                             "IfcBuildingElementProxy", LONG_X0 - 5, LONG_X0 + 15, hy - 50, hy + 50,
                             ztop, ztop + 150, PredefinedType="USERDEFINED", ObjectType="Hanger")
            add_pset(f, hr, "Pset_DCM_Hanger", {"Service": s, "Spacing": 2400})
            all_products.append(hr)
            hanger_count += 1

    # containment
    for p in all_products:
        pass

    all_products.extend(seg_objs["tray"] + seg_objs["busway"] + seg_objs["chilledwater"])

    # --- containment in storey
    f.create_entity("IfcRelContainedInSpatialStructure", GlobalId=guid_for("contain"),
                    RelatingStructure=storey, RelatedElements=all_products)

    # --- property sets already attached per element above

    # --- path connectivity (endpoint/face butt joints)
    def rel_connect(a, b):
        rel_connect.counter += 1
        f.create_entity("IfcRelConnectsPathElements",
                        GlobalId=guid_for("connect:%d" % rel_connect.counter),
                        RelatingElement=a, RelatedElement=b)
    rel_connect.counter = 0

    seg_index = {}
    for s in SERVICE_NAMES:
        for obj in seg_objs[s]:
            pass
    # Rebuild ordered lists to reference exact objects for connections:
    order = {"tray": [], "busway": [], "chilledwater": []}
    # We stored objects in seg_objs in creation order; index them by label prefix.
    for s in SERVICE_NAMES:
        for obj in seg_objs[s]:
            order[s].append(obj)

    def by_label(s, frag):
        for obj in order[s]:
            # labels are not stored on the object here; instead we connect by construction order.
            pass

    # Simpler: capture references at creation time. Rewire by storing refs in lists.
    return f, storey, seg_objs, length_acc, all_products, None


# The connection wiring needs object references captured at creation; rebuild cleanly below.
def build_model():
    f = ifcopenshell.file(schema="IFC4")

    person = f.create_entity("IfcPerson", Identification="MEP", GivenName="", FamilyName="Coordinator")
    org = f.create_entity("IfcOrganization", Identification="DCM", Name="Data Hall MEP Coordinator")
    pando = f.create_entity("IfcPersonAndOrganization", ThePerson=person, TheOrganization=org)
    devorg = f.create_entity("IfcOrganization", Identification="DCM", Name="Solution")
    app = f.create_entity("IfcApplication", ApplicationDeveloper=devorg, Version="1.0",
                          ApplicationFullName="DCM MEP Coordination Script",
                          ApplicationIdentifier="solution.py")
    f.create_entity("IfcOwnerHistory", OwningUser=pando, OwningApplication=app, ChangeAction="NOCHANGE")

    si = f.create_entity("IfcSiUnit", UnitType="LENGTHUNIT", Prefix="MILLI")
    proj = f.create_entity("IfcProject", GlobalId=guid_for("project"),
                           Name="dc_model hall_seed000_d000 MEP coordination",
                           Description="Data hall MEP coordination model built from the issued drawing set")
    proj.UnitsInContext = f.create_entity("IfcUnitAssignment", Units=[si])

    ctx = f.create_entity("IfcGeometricRepresentationContext",
                          ContextIdentifier="Body", ContextType="Model",
                          CoordinateSpaceDimension=3, Precision=1e-5,
                          WorldCoordinateSystem=f.create_entity("IfcAxis2Placement3D",
                                  Location=f.create_entity("IfcCartesianPoint",
                                                           Coordinates=[0.0, 0.0, 0.0])))

    site = f.create_entity("IfcSite", GlobalId=guid_for("site"), Name="Site",
                           CompositionType="ELEMENT",
                           ObjectPlacement=f.create_entity("IfcLocalPlacement",
                               RelativePlacement=_place(f, 0, 0, 0)))
    bld = f.create_entity("IfcBuilding", GlobalId=guid_for("building"), Name="Data Hall",
                          CompositionType="ELEMENT",
                          ObjectPlacement=f.create_entity("IfcLocalPlacement",
                              RelativePlacement=_place(f, 0, 0, 0)))
    storey = f.create_entity("IfcBuildingStorey", GlobalId=guid_for("storey"), Name="Storey 1",
                             CompositionType="ELEMENT", Elevation=0.0,
                             ObjectPlacement=f.create_entity("IfcLocalPlacement",
                                 RelativePlacement=_place(f, 0, 0, 0)))
    f.create_entity("IfcRelAggregates", GlobalId=guid_for("agg1"), RelatingObject=proj, RelatedObjects=[site])
    f.create_entity("IfcRelAggregates", GlobalId=guid_for("agg2"), RelatingObject=site, RelatedObjects=[bld])
    f.create_entity("IfcRelAggregates", GlobalId=guid_for("agg3"), RelatingObject=bld, RelatedObjects=[storey])

    all_products = []

    def skip_tile(tx, ty):
        for _, p0x, p1x, p0y, p1y in PDUS:
            if tx < p1x and ty < p1y and tx + TILE_MOD > p0x and ty + TILE_MOD > p0y:
                return True
        for _, cy in CORRIDORS:
            if RISER_X0 < tx + TILE_MOD and RISER_X1 > tx and cy - RISER_W / 2 < ty + TILE_MOD and cy + RISER_W / 2 > ty:
                return True
        return False

    for tx in range(HALL_X0, HALL_X1, TILE_MOD):
        for ty in range(HALL_Y0, HALL_Y1, TILE_MOD):
            if skip_tile(tx, ty):
                continue
            t = add_product(f, ctx, "Floor Tile %dx%d" % (tx, ty), "IfcSlab",
                            tx, tx + TILE_MOD, ty, ty + TILE_MOD, TILE_Z0, TILE_Z1,
                            PredefinedType="FLOOR")
            add_pset(f, t, "Pset_DCM_FloorTile", {"Module": TILE_MOD, "Type": "AccessFloorTile"})
            all_products.append(t)

    for label, x0, x1, y0, y1 in WALLS:
        w = add_product(f, ctx, label, "IfcWall", x0, x1, y0, y1, 0, SOFFIT_Z)
        add_pset(f, w, "Pset_DCM_Wall", {"Thickness": 200, "FireRating": "120 min"})
        all_products.append(w)

    for i, (cx, cy) in enumerate(COLUMNS):
        c = add_product(f, ctx, "Column %d" % (i + 1), "IfcColumn",
                        cx - COL_SIZE / 2, cx + COL_SIZE / 2,
                        cy - COL_SIZE / 2, cy + COL_SIZE / 2, 0, SOFFIT_Z,
                        PredefinedType="USERDEFINED", ObjectType="StructuralColumn")
        add_pset(f, c, "Pset_DCM_Column", {"Size": "600x600", "ClearHeight": SOFFIT_Z})
        all_products.append(c)

    for label, x0, x1, y0, y1, angle in ROWS:
        for i in range((x1 - x0) // RACK_W):
            rx = x0 + i * RACK_W
            r = add_product(f, ctx, "%s Rack %d" % (label, i + 1), "IfcFurniture",
                            rx, rx + RACK_W, y0, y1, 0, RACK_H, angle_deg=angle,
                            PredefinedType="USERDEFINED", ObjectType="Rack")
            add_pset(f, r, "Pset_DCM_Rack", {
                "RackRef": "%s-%02d" % (label.split()[1], i + 1),
                "Width": RACK_W, "Depth": RACK_D, "Height": RACK_H,
                "Facing": "North" if angle == 0 else "South",
                "Row": label, "Position": i + 1,
            })
            all_products.append(r)

    for label, x0, x1, y0, y1 in CRAHS:
        crah = add_product(f, ctx, label, "IfcBuildingElementProxy", x0, x1, y0, y1, CRAH_Z0, CRAH_Z1,
                           PredefinedType="USERDEFINED", ObjectType="CRAH")
        add_pset(f, crah, "Pset_DCM_CRAH", {"Type": "Perimeter", "Width": x1 - x0, "Depth": y1 - y0, "Height": CRAH_Z1})
        all_products.append(crah)

    for label, x0, x1, y0, y1 in PDUS:
        pdu = add_product(f, ctx, label, "IfcBuildingElementProxy", x0, x1, y0, y1, PDU_Z0, PDU_Z1,
                          PredefinedType="USERDEFINED", ObjectType="PDU")
        add_pset(f, pdu, "Pset_DCM_PDU", {"Width": x1 - x0, "Depth": y1 - y0, "DedicatedZoneAbove": 1800})
        all_products.append(pdu)

    # ---------------- services ----------------
    seg_objs = {s: [] for s in SERVICE_NAMES}
    length_acc = {s: {"under_floor": 0.0, "overhead": 0.0} for s in SERVICE_NAMES}
    SEG_CLS = {"tray": "IfcCableCarrierSegment", "busway": "IfcCableCarrierSegment",
               "chilledwater": "IfcPipeSegment"}
    SEG_OT = {"tray": "CableTray", "busway": "Busway", "chilledwater": "ChilledWaterPipe"}

    cy_map = dict(CORRIDORS)
    refs = {}  # label -> object, for connectivity wiring
    SJ = {
        "tray":         {"long_x": (3000, 3010), "spur_x": (2900, 3000), "sh_x0": 3010},
        "busway":       {"long_x": (3000, 3010), "spur_x": (2900, 3000), "sh_x0": 3010},
        "chilledwater": {"long_x": (2860, 3140), "spur_x": (2860, 2900), "sh_x0": 3140},
    }

    def add_seg_and_register(s, label, maker, *args, **kw):
        obj = maker(*args, **kw)
        pset_name = "Pset_DCM_%s" % s.title()
        # pset already added inside makers? No — add here:
        # (makers don't add psets; we add below per segment type)
        seg_objs[s].append(obj)
        refs[label] = obj
        return obj

    for s in SERVICE_NAMES:
        z0, z1 = TIER_Z[s]
        cy = cy_map[s]
        width_y = TRAY_W if s == "tray" else (BUS_W if s == "busway" else PIPE_R * 2)
        long_x0, long_x1 = SJ[s]["long_x"]
        spur_x0, spur_x1 = SJ[s]["spur_x"]
        sh_x0 = SJ[s]["sh_x0"]
        # corridor along X under the access floor, z -300 .. -60
        c = add_seg_x(f, ctx, "%s under-floor corridor" % s, SEG_CLS[s], SEG_OT[s],
                      0, 2800, cy - 75, cy + 75, -300, -60)
        add_pset(f, c, "Pset_DCM_%s" % s.title(), {"Tier": "UnderFloor", "ElevationZ0": -300, "ElevationZ1": -60})
        length_acc[s]["under_floor"] += 2800
        seg_objs[s].append(c)
        refs["corr_" + s] = c
        # riser vertical from under floor up to the service tier
        r = add_seg_z(f, ctx, "%s riser" % s, SEG_CLS[s], SEG_OT[s],
                      RISER_X0, RISER_X1, cy - 75, cy + 75, -60, z0, profile="rect")
        add_pset(f, r, "Pset_DCM_%s" % s.title(), {"Tier": "Riser", "ElevationZ0": -60, "ElevationZ1": z0})
        length_acc[s]["under_floor"] += (z0 + 60)
        seg_objs[s].append(r)
        refs["riser_" + s] = r
        # spur along X from riser to the longitudinal header
        if s != "chilledwater":
            p = add_seg_x(f, ctx, "%s spur" % s, SEG_CLS[s], SEG_OT[s],
                          spur_x0, spur_x1, cy - 75, cy + 75, z0, z1)
            add_pset(f, p, "Pset_DCM_%s" % s.title(), {"Tier": "Overhead", "ElevationZ0": z0, "ElevationZ1": z1})
            length_acc[s]["overhead"] += (spur_x1 - spur_x0)
            seg_objs[s].append(p)
            refs["spur_" + s] = p
        # longitudinal header along Y
        g = add_seg_y(f, ctx, "%s longitudinal header" % s, SEG_CLS[s], SEG_OT[s],
                      long_x0, long_x1, LONG_Y0, LONG_Y1, z0, z1,
                      profile="rect")
        add_pset(f, g, "Pset_DCM_%s" % s.title(), {"Tier": "Overhead", "ElevationZ0": z0, "ElevationZ1": z1})
        length_acc[s]["overhead"] += (LONG_Y1 - LONG_Y0)
        seg_objs[s].append(g)
        refs["long_" + s] = g
        # row sub-headers along X, one per rack row (butt against the header at sh_x0)
        for j, sh_y in enumerate(SH_Y):
            y0 = sh_y - width_y / 2
            y1 = sh_y + width_y / 2
            sh = add_seg_x(f, ctx, "%s row header %d" % (s, j + 1), SEG_CLS[s], SEG_OT[s],
                           sh_x0, SH_X1, y0, y1, z0, z1,
                           profile=("circle" if s == "chilledwater" else "rect"))
            add_pset(f, sh, "Pset_DCM_%s" % s.title(), {"Tier": "Overhead", "Row": "Row %d" % (j + 1),
                                                        "ElevationZ0": z0, "ElevationZ1": z1})
            length_acc[s]["overhead"] += (SH_X1 - sh_x0)
            seg_objs[s].append(sh)
            refs["sh_%s_%d" % (s, j)] = sh

    z0, z1 = TIER_Z["chilledwater"]
    bS = add_seg_y(f, ctx, "CHW branch to CRAH South", "IfcPipeSegment", "ChilledWaterPipe",
                   13365, 13635, 1500, 4765, z0, z1, profile="circle")
    add_pset(f, bS, "Pset_DCM_chilledwater", {"Tier": "Overhead", "Function": "CRAH branch South"})
    length_acc["chilledwater"]["overhead"] += (4765 - 1500)
    seg_objs["chilledwater"].append(bS)
    refs["chw_branchS"] = bS
    bN = add_seg_y(f, ctx, "CHW branch to CRAH North", "IfcPipeSegment", "ChilledWaterPipe",
                   13430, 13570, 18835, 19500, z0, z1, profile="circle")
    add_pset(f, bN, "Pset_DCM_chilledwater", {"Tier": "Overhead", "Function": "CRAH branch North"})
    length_acc["chilledwater"]["overhead"] += (19500 - 18835)
    seg_objs["chilledwater"].append(bN)
    refs["chw_branchN"] = bN
    # branch W: along X, butts against the longitudinal header at x = 2860
    bW = add_seg_x(f, ctx, "CHW branch to CRAH West", "IfcPipeSegment", "ChilledWaterPipe",
                   1500, 2860, 9865, 10150, z0, z1, profile="circle")
    add_pset(f, bW, "Pset_DCM_chilledwater", {"Tier": "Overhead", "Function": "CRAH branch West"})
    length_acc["chilledwater"]["overhead"] += 1500
    seg_objs["chilledwater"].append(bW)
    refs["chw_branchW"] = bW
    bE = add_seg_x(f, ctx, "CHW branch to CRAH East 1", "IfcPipeSegment", "ChilledWaterPipe",
                   22200, 25430, 8225, 8495, z0, z1, profile="circle")
    add_pset(f, bE, "Pset_DCM_chilledwater", {"Tier": "Overhead", "Function": "CRAH branch East 1"})
    length_acc["chilledwater"]["overhead"] += (25430 - 22200)
    seg_objs["chilledwater"].append(bE)
    refs["chw_branchE"] = bE
    jE = add_seg_y(f, ctx, "CHW branch to CRAH East jog", "IfcPipeSegment", "ChilledWaterPipe",
                   25430, 25700, 8495, 10000, z0, z1, profile="circle")
    add_pset(f, jE, "Pset_DCM_chilledwater", {"Tier": "Overhead", "Function": "CRAH branch East jog"})
    length_acc["chilledwater"]["overhead"] += (10000 - 8495)
    seg_objs["chilledwater"].append(jE)
    refs["chw_jogE"] = jE

    def add_drop(label, cx, cy):
        dr = add_seg_z(f, ctx, label, "IfcPipeSegment", "ChilledWaterPipe Drop",
                       cx - PIPE_R, cx + PIPE_R, cy - PIPE_R, cy + PIPE_R, CRAH_Z1, z0, profile="circle")
        add_pset(f, dr, "Pset_DCM_chilledwater", {"Tier": "Riser", "Function": "CRAH drop", "DropTo": label})
        length_acc["chilledwater"]["overhead"] += (z0 - CRAH_Z1)
        seg_objs["chilledwater"].append(dr)
        refs[label] = dr
        return dr

    dropS = add_drop("CRAH South drop", 13500, 1500)
    dropN = add_drop("CRAH North drop", 13500, 19635)
    dropW = add_drop("CRAH West drop", 1365, 10000)
    dropE = add_drop("CRAH East drop", 25700, 10000)

    # ---------------- containment panels + sprinkler heads beneath them ----------------
    for aisle_y0, aisle_y1 in [(4800, 8400), (13800, 17400)]:
        for i in range(6):
            px0 = 3000 + i * 3600
            px1 = px0 + 3600
            py0, py1 = aisle_y0, aisle_y1
            pan = add_product(f, ctx, "Containment %d,%d" % (i, aisle_y0), "IfcBuildingElementProxy",
                              px0, px1, py0, py1, CONTAINMENT_Z0, CONTAINMENT_Z1,
                              PredefinedType="USERDEFINED", ObjectType="ContainmentPanel")
            add_pset(f, pan, "Pset_DCM_Containment", {"AisleY0": aisle_y0, "Panel": i})
            all_products.append(pan)
            hx = (px0 + px1) / 2.0
            hy = (py0 + py1) / 2.0
            shd = add_product(f, ctx, "Sprinkler under containment %.0f,%.0f" % (hx, hy),
                              "IfcFireSuppressionTerminal", hx - 50, hx + 50, hy - 50, hy + 50,
                              CONTAINMENT_HEAD_Z0, CONTAINMENT_HEAD_Z1,
                              PredefinedType="USERDEFINED", ObjectType="SprinklerHead")
            add_pset(f, shd, "Pset_DCM_Sprinkler", {"DeflectorZ": CONTAINMENT_HEAD_Z1, "Location": "UnderContainment"})
            all_products.append(shd)

    # --- ceiling sprinkler grid
    for gx in (3600, 7200, 10800, 14400, 18000, 21600):
        for gy in (3600, 7200, 10800, 14400, 18000):
            shd = add_product(f, ctx, "Sprinkler %.0f,%.0f" % (gx, gy), "IfcFireSuppressionTerminal",
                              gx - 50, gx + 50, gy - 50, gy + 50, SPRINKLER_HEAD_Z0, SPRINKLER_HEAD_Z1,
                              PredefinedType="USERDEFINED", ObjectType="SprinklerHead")
            add_pset(f, shd, "Pset_DCM_Sprinkler", {"DeflectorZ": SPRINKLER_DEFLECTOR_Z, "Location": "CeilingGrid"})
            all_products.append(shd)

    # --- hangers (supports), max spacing 2400 mm per A-602
    for s in SERVICE_NAMES:
        ztop = TIER_Z[s][1]
        for sh_y in SH_Y:
            if s == "tray":
                xs = [3600 + 2400 * k for k in range(8)]
            elif s == "busway":
                xs = [4800 + 2400 * k for k in range(8)]
            else:
                xs = [6000 + 2400 * k for k in range(7)]
            for hx in xs:
                if hx > SH_X1:
                    continue
                hr = add_product(f, ctx, "Hanger %s %.0f,%.0f" % (s, hx, sh_y),
                                 "IfcBuildingElementProxy", hx - 50, hx + 50, sh_y - 50, sh_y + 50,
                                 ztop, ztop + 150, PredefinedType="USERDEFINED", ObjectType="Hanger")
                add_pset(f, hr, "Pset_DCM_Hanger", {"Service": s, "Spacing": 2400})
                all_products.append(hr)
        for k in range(6):
            hy = 6000 + 2400 * k
            hr = add_product(f, ctx, "Hanger %s long %.0f" % (s, hy),
                             "IfcBuildingElementProxy", LONG_X0 - 5, LONG_X0 + 15, hy - 50, hy + 50,
                             ztop, ztop + 150, PredefinedType="USERDEFINED", ObjectType="Hanger")
            add_pset(f, hr, "Pset_DCM_Hanger", {"Service": s, "Spacing": 2400})
            all_products.append(hr)

    all_products.extend(seg_objs["tray"] + seg_objs["busway"] + seg_objs["chilledwater"])

    # ---------------- containment in storey ----------------
    f.create_entity("IfcRelContainedInSpatialStructure", GlobalId=guid_for("contain"),
                    RelatingStructure=storey, RelatedElements=all_products)

    # ---------------- path connectivity (butt joints, zero-volume contact) ----------------
    def rel_connect(a, b):
        rel_connect.counter += 1
        f.create_entity("IfcRelConnectsPathElements",
                        GlobalId=guid_for("connect:%d" % rel_connect.counter),
                        RelatingElement=a, RelatedElement=b)
    rel_connect.counter = 0

    for s in SERVICE_NAMES:
        rel_connect(refs["corr_" + s], refs["riser_" + s])
        if s != "chilledwater":
            rel_connect(refs["riser_" + s], refs["spur_" + s])
            rel_connect(refs["spur_" + s], refs["long_" + s])
        else:
            rel_connect(refs["riser_" + s], refs["long_" + s])
        for j in range(4):
            rel_connect(refs["long_" + s], refs["sh_%s_%d" % (s, j)])
    # CHW CRAH branches / drops
    rel_connect(refs["sh_chilledwater_0"], refs["chw_branchS"])   # SH row1 <-> branch S at y=4825 plane
    rel_connect(refs["sh_chilledwater_3"], refs["chw_branchN"])   # SH row4 <-> branch N at y=18775 plane
    rel_connect(refs["long_chilledwater"], refs["chw_branchW"])   # at x=3000 plane
    rel_connect(refs["sh_chilledwater_1"], refs["chw_branchE"])   # SH row2 <-> branch E at x=22200 plane
    rel_connect(refs["chw_branchE"], refs["chw_jogE"])            # at y=8495 plane
    rel_connect(refs["chw_branchS"], dropS)                       # tangent at z = 5200 top face
    rel_connect(refs["chw_branchN"], dropN)                       # tangent at y = 19500 plane
    rel_connect(refs["chw_branchW"], dropW)                       # tangent at x = 1500 plane
    rel_connect(refs["chw_jogE"], dropE)                          # tangent at z = 5200 top face

    return f, storey, seg_objs, length_acc, refs


# ------------------------------------------------------------------------------ self verification

def clash_ok(tol=2.0):
    violations = []
    n = len(SOLIDS)
    for i in range(n):
        la, ax0, ax1, ay0, ay1, az0, az1 = SOLIDS[i]
        for j in range(i + 1, n):
            lb, bx0, bx1, by0, by1, bz0, bz1 = SOLIDS[j]
            ox = max(0.0, min(ax1, bx1) - max(ax0, bx0))
            oy = max(0.0, min(ay1, by1) - max(ay0, by0))
            oz = max(0.0, min(az1, bz1) - max(az0, bz0))
            if ox > tol and oy > tol and oz > tol:
                violations.append((la, lb, ox, oy, oz))
    return violations


def main():
    out_path = OUT_PATH
    out_dir = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(out_dir, exist_ok=True)

    f, storey, seg_objs, length_acc, refs = build_model()

    violations = clash_ok()
    print("elements recorded: %d" % len(SOLIDS))
    print("clash violations (>2 mm overlap in all axes): %d" % len(violations))
    for v in violations[:20]:
        print("  CLASH:", v)
    if violations:
        print("ABORT: hard clash gate would fail")
        sys.exit(1)

    f.write(out_path)
    # pin the header timestamp so the file is byte-deterministic across runs
    data = open(out_path, 'rb').read()
    data = re.sub(rb'FILE_NAME\(',
                  rb'FILE_NAME(',
                  data, count=0)
    m = re.search(rb'FILE_NAME\(([^;]*?);', data)
    if m:
        parts = m.group(1).split(b',')
        if len(parts) >= 2:
            parts[1] = b"'2026-12-20T00:00:00'"
            data = data[:m.start(1)] + b','.join(parts) + data[m.end(1):]
            open(out_path, 'wb').write(data)
    print("wrote", out_path)

    # reopen + quick audit
    f2 = ifcopenshell.open(out_path)
    guids = []
    for inst in f2:
        gid = getattr(inst, "GlobalId", None)
        if gid:
            guids.append(gid)
    print("reopened entities: %d, GlobalIds: %d, duplicates: %d" % (
        f2.wrap().length() if hasattr(f2, "wrap") else -1, len(guids), len(guids) - len(set(guids))))
    for t in ("IfcFurniture", "IfcCableCarrierSegment", "IfcPipeSegment", "IfcFireSuppressionTerminal",
              "IfcBuildingElementProxy", "IfcSlab", "IfcColumn", "IfcWall"):
        print("  %s: %d" % (t, len(f2.by_type(t))))

    # diagnostics
    print("service lengths (mm):")
    for s in SERVICE_NAMES:
        print("  %s: under_floor=%.0f overhead=%.0f total=%.0f" % (
            s, length_acc[s]["under_floor"], length_acc[s]["overhead"],
            length_acc[s]["under_floor"] + length_acc[s]["overhead"]))
    print("tray-busway Z separation: %.0f mm (>= 300 required)" % (TIER_BUS_Z0 - TIER_TRAY_Z1))
    print("CHW top vs sprinkler deflector clearance: %.0f mm (>= 460 required)" % (
        SPRINKLER_DEFLECTOR_Z - TIER_CHW_Z1))
    print("headroom below lowest service: %.0f mm (>= 2600 required)" % TIER_TRAY_Z0)

    # reconciliation side file
    rec = {
        "source_sheets": ["A-101", "A-301", "A-601", "A-602", "M-101", "E-101", "F-101"],
        "hall": {"width_mm": HALL_X1, "depth_mm": HALL_Y1, "soffit_z_mm": SOFFIT_Z},
        "racks": {"count": 128, "rows": 4, "per_row": 32,
                  "size_mm": [RACK_W, RACK_D, RACK_H],
                  "rows_mm": [[r[1], r[2], r[3], r[4], r[5]] for r in ROWS]},
        "columns": {"count": len(COLUMNS), "size_mm": [COL_SIZE, COL_SIZE], "positions": COLUMNS},
        "crahs": CRAHS,
        "pdus": [{"label": l, "x": [x0, x1], "y": [y0, y1], "z": [PDU_Z0, PDU_Z1],
                  "dedicated_zone_above_mm": 1800} for l, x0, x1, y0, y1 in PDUS],
        "services": {
            "tray": {"size_mm": [TRAY_W, TIER_TRAY_Z1 - TIER_TRAY_Z0], "tier_z_mm": TIER_Z["tray"]},
            "busway": {"size_mm": [BUS_W, TIER_BUS_Z1 - TIER_BUS_Z0], "tier_z_mm": TIER_Z["busway"]},
            "chilledwater": {"insulated_od_mm": PIPE_R * 2, "tier_z_mm": TIER_Z["chilledwater"]},
        },
        "clearances_mm": {
            "headroom_min": TIER_TRAY_Z0,
            "tray_busway_z_separation": TIER_BUS_Z0 - TIER_TRAY_Z1,
            "sprinkler_deflector_z": SPRINKLER_DEFLECTOR_Z,
            "chw_top_to_deflector": SPRINKLER_DEFLECTOR_Z - TIER_CHW_Z1,
            "min_clear_below_deflector": SPRINKLER_DEFLECTOR_Z - TIER_CHW_Z1,
            "pdu_dedicated_zone_above": 1800,
            "support_spacing_max": 2400,
        },
        "notes": [
            "A-101: hall 27000 x 21000 mm, 4 rack rows x 32 cabinets = 128 cabinets, 600x1200x2000 racks, rows face alternate cold aisles.",
            "A-301: finished floor z=0, structural soffit z=7000 mm (clear height), sprinkler deflector z=6500 mm.",
            "A-601: cabinet schedule 600 W x 1200 D x 2000 H mm; one PDU per row at row start under the access floor.",
            "A-602: cable tray 150 mm cross-section, busway 300 mm cross-section, CHW pipe DN200 with 25.4 mm insulation (270 mm OD); support spacing max 2400 mm; tray-busway 300 mm separation on at least one axis.",
            "M-101: chilled-water service enters at the west wall and serves all four rows plus the four perimeter CRAHs.",
            "E-101: busway and PDU entries at the west wall.",
            "F-101: sprinkler grid 3600 mm spacing at ceiling, deflector z=6500 mm; additional heads beneath every containment panel (NFPA 13 obstruction rule).",
        ],
    }
    rec_path = os.path.join(out_dir, "reconciliation.json")
    with open(rec_path, "w") as fh:
        json.dump(rec, fh, indent=2)
    print("wrote", rec_path)


if __name__ == "__main__":
    main()
