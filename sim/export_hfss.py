"""Generate Ansys HFSS import files (multi-layer DXF, native AEDT Python scripts,
and step-by-step HFSS construction guides) directly from the active designs'
geometry builders.

Outputs:
- sim/designs/interdigital-notch/hfss/
    * interdigital_notch_fr408.dxf
    * build_hfss.py
    * HFSS_GUIDE.md
- sim/designs/split-ring-resonator/hfss/
    * split_ring_resonator_fr408.dxf
    * build_hfss.py
    * HFSS_GUIDE.md

Uses shapely to merge overlapping top-layer copper rectangles/polygons into clean,
non-overlapping closed copper islands for trouble-free HFSS DXF import and AEDT
CreatePolyline scripting.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import ezdxf
import matplotlib.patches as patches
import matplotlib.pyplot as plt
import numpy as np
from shapely.geometry import MultiPolygon, Polygon, box as sbox
from shapely.ops import unary_union

SIM_ROOT = Path(__file__).resolve().parent
if str(SIM_ROOT) not in sys.path:
    sys.path.insert(0, str(SIM_ROOT))

from constraints import (
    COPPER_T_MM,
    FEED_W50_MM,
    SUBSTRATE_ER,
    SUBSTRATE_H_MIL,
    SUBSTRATE_H_MM,
    SUBSTRATE_MATERIAL,
    SUBSTRATE_TAND,
    get_varactor,
)


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _rect_um_to_mm_poly(rect: tuple[float, float, float, float]) -> Polygon:
    x0, y0, x1, y1 = rect
    return sbox(min(x0, x1) / 1000.0, min(y0, y1) / 1000.0, max(x0, x1) / 1000.0, max(y0, y1) / 1000.0)


def _merge_copper_islands_mm(
    rects_um: list[tuple[float, float, float, float]],
    polys_um: list[tuple[np.ndarray, np.ndarray]],
) -> list[Polygon]:
    shapes: list[Polygon] = [_rect_um_to_mm_poly(r) for r in rects_um]
    for xs, ys in polys_um:
        pts = [(float(x) / 1000.0, float(y) / 1000.0) for x, y in zip(xs, ys)]
        p = Polygon(pts)
        if not p.is_valid:
            p = p.buffer(0)
        shapes.append(p)
    merged = unary_union(shapes)
    if isinstance(merged, Polygon):
        islands = [merged]
    elif isinstance(merged, MultiPolygon):
        islands = list(merged.geoms)
    else:
        islands = [g for g in merged.geoms if isinstance(g, Polygon)]
    # Sort deterministically by centroid (x, y)
    islands.sort(key=lambda g: (round(g.centroid.x, 3), round(g.centroid.y, 3)))
    return islands


def _clean_ring_coords(ring) -> list[tuple[float, float]]:
    """Return deduplicated vertex list (excluding closing duplicate) in mm."""
    coords = [(round(float(x), 4), round(float(y), 4)) for x, y in ring.coords[:-1]]
    cleaned: list[tuple[float, float]] = []
    for pt in coords:
        if not cleaned or (abs(pt[0] - cleaned[-1][0]) > 1e-4 or abs(pt[1] - cleaned[-1][1]) > 1e-4):
            cleaned.append(pt)
    if len(cleaned) > 1 and (
        abs(cleaned[0][0] - cleaned[-1][0]) < 1e-4 and abs(cleaned[0][1] - cleaned[-1][1]) < 1e-4
    ):
        cleaned.pop()
    return cleaned


def _write_dxf(
    out_path: Path,
    board_bounds_mm: tuple[float, float, float, float],
    copper_islands: list[Polygon],
    vias_mm: list[dict],
    lumped_sheets_mm: list[dict],
    ports_2d_mm: list[dict],
) -> None:
    """Write an AutoCAD R2000 DXF (units = mm) cleanly structured by HFSS layer."""
    doc = ezdxf.new("R2000")
    doc.header["$INSUNITS"] = 4  # millimeters
    msp = doc.modelspace()

    layers = {
        "TOP_COPPER": 3,      # green
        "TOP_COPPER_HOLES": 6,
        "BOARD_OUTLINE": 7,   # white/black
        "VIAS": 5,            # blue
        "LUMPED_RLC": 1,      # red
        "PORTS_2D": 2,        # yellow
        "ANNOTATIONS": 8,     # gray
    }
    for lname, color in layers.items():
        if lname not in doc.layers:
            doc.layers.add(lname, color=color)

    # Board outline
    bx0, by0, bx1, by1 = board_bounds_mm
    msp.add_lwpolyline(
        [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)],
        close=True,
        dxfattribs={"layer": "BOARD_OUTLINE"},
    )

    # Merged top copper islands
    for idx, poly in enumerate(copper_islands):
        ext = _clean_ring_coords(poly.exterior)
        msp.add_lwpolyline(ext, close=True, dxfattribs={"layer": "TOP_COPPER"})
        for hole in poly.interiors:
            msp.add_lwpolyline(_clean_ring_coords(hole), close=True, dxfattribs={"layer": "TOP_COPPER_HOLES"})

    # Cylindrical vias (drill circles)
    for v in vias_mm:
        msp.add_circle(
            (round(v["cx"], 4), round(v["cy"], 4)),
            radius=round(v["diameter"] / 2.0, 4),
            dxfattribs={"layer": "VIAS"},
        )

    # Lumped RLC component rectangles + labels
    for item in lumped_sheets_mm:
        x0, y0, x1, y1 = item["rect_mm"]
        msp.add_lwpolyline(
            [(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
            close=True,
            dxfattribs={"layer": "LUMPED_RLC"},
        )
        cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        msp.add_text(
            item["name"],
            dxfattribs={"layer": "ANNOTATIONS", "height": 0.25, "insert": (cx, cy)},
        )

    # 2D Port location markers
    for p in ports_2d_mm:
        x0, y0, x1, y1 = p["footprint_mm"]
        if abs(x1 - x0) < 1e-4 or abs(y1 - y0) < 1e-4:
            msp.add_line((x0, y0), (x1, y1), dxfattribs={"layer": "PORTS_2D"})
        else:
            msp.add_lwpolyline(
                [(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
                close=True,
                dxfattribs={"layer": "PORTS_2D"},
            )
        msp.add_text(
            p["name"],
            dxfattribs={"layer": "ANNOTATIONS", "height": 0.6, "insert": (0.5 * (x0 + x1), 0.5 * (y0 + y1))},
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(str(out_path))


def _format_aedt_script(
    design_name: str,
    title: str,
    board_bounds_mm: tuple[float, float, float, float],
    copper_islands: list[Polygon],
    vias_mm: list[dict],
    lumped_sheets_mm: list[dict],
    ports_3d_mm: list[dict],
    variables: list[tuple[str, str]],
    sweep_voltages: list[float],
    air_pad_mm: float = 38.0,
) -> str:
    """Build a standalone Ansys Electronics Desktop (AEDT / HFSS) Python script.

    Compatible with both IronPython 2.7 (AEDT 2021-2023) and CPython 3.x (AEDT 2023 R2+).
    Run inside Ansys Electronics Desktop via: Tools -> Run Script...
    """
    bx0, by0, bx1, by1 = board_bounds_mm
    bx_len = bx1 - bx0
    by_len = by1 - by0

    # Serialize islands (exterior + any holes)
    island_data = []
    for idx, poly in enumerate(copper_islands):
        ext = _clean_ring_coords(poly.exterior)
        holes = [_clean_ring_coords(h) for h in poly.interiors]
        island_data.append((f"TopCopper_{idx:02d}", ext, holes))

    lines: list[str] = []
    lines.append("# -*- coding: utf-8 -*-")
    lines.append('"""Ansys HFSS (AEDT) Native Construction Script: %s' % title)
    lines.append("")
    lines.append("Generated directly from sim/export_hfss.py (exact openEMS geometry).")
    lines.append("How to run:")
    lines.append("  1. Open Ansys Electronics Desktop (HFSS).")
    lines.append("  2. Click Tools -> Run Script... and select this file.")
    lines.append("  3. Wait ~5-15 s for 3D geometry, materials, ports, RLCs, and sweeps to build.")
    lines.append("  4. Right-click Optimetrics -> ParametricSetup1 -> Analyze (or Setup1 -> Analyze).")
    lines.append('"""')
    lines.append("")
    lines.append("import ScriptEnv")
    lines.append("")
    lines.append('ScriptEnv.Initialize("Ansoft.ElectronicsDesktop")')
    lines.append("oDesktop.RestoreWindow()")
    lines.append("oProject = oDesktop.NewProject()")
    lines.append('oProject.InsertDesign("HFSS", "%s", "DrivenModal", "")' % design_name)
    lines.append('oDesign = oProject.SetActiveDesign("%s")' % design_name)
    lines.append('oEditor = oDesign.SetActiveEditor("3D Modeler")')
    lines.append('oBoundary = oDesign.GetModule("BoundarySetup")')
    lines.append('oAnalysis = oDesign.GetModule("AnalysisSetup")')
    lines.append('oOpti = oDesign.GetModule("Optimetrics")')
    lines.append("oDefMgr = oProject.GetDefinitionManager()")
    lines.append("")
    lines.append("# --- 1. Custom Material: Isola FR408 (er = %.2f, tanD = %.4f) ---" % (SUBSTRATE_ER, SUBSTRATE_TAND))
    lines.append('if not oDefMgr.DoesMaterialExist("Isola_FR408"):')
    lines.append("    oDefMgr.AddMaterial([")
    lines.append('        "NAME:Isola_FR408",')
    lines.append('        "CoordinateSystemType:=", "Cartesian",')
    lines.append('        "BulkOrSurfaceType:=", 1,')
    lines.append('        "permittivity:=", "%.4f",' % SUBSTRATE_ER)
    lines.append('        "dielectric_loss_tangent:=", "%.5f",' % SUBSTRATE_TAND)
    lines.append("    ])")
    lines.append("")
    lines.append("# --- 2. Parameterized Design Variables (Skyworks SMV2202-040LF, 0-15 V) ---")
    lines.append("def add_var(name, value):")
    lines.append("    oDesign.ChangeProperty([")
    lines.append('        "NAME:AllTabs",')
    lines.append("        [")
    lines.append('            "NAME:LocalVariableTab",')
    lines.append('            ["NAME:PropServers", "LocalVariables"],')
    lines.append('            ["NAME:NewProps", [')
    lines.append('                "NAME:" + name,')
    lines.append('                "PropType:=", "VariableProp",')
    lines.append('                "UserDef:=", True,')
    lines.append('                "Value:=", value')
    lines.append("            ]]")
    lines.append("        ]")
    lines.append("    ])")
    lines.append("")
    for vname, vval in variables:
        lines.append('add_var("%s", "%s")' % (vname, vval))
    lines.append("")
    lines.append("# --- Helper Geometry Builders (units = mm) ---")
    lines.append("H_SUB = %.4f" % SUBSTRATE_H_MM)
    lines.append("")
    lines.append("def create_box(name, x0, y0, z0, dx, dy, dz, material, color, transp=0.0):")
    lines.append("    oEditor.CreateBox(")
    lines.append("        [")
    lines.append('            "NAME:BoxParameters",')
    lines.append('            "XPosition:=", "%.4fmm" % x0,')
    lines.append('            "YPosition:=", "%.4fmm" % y0,')
    lines.append('            "ZPosition:=", "%.4fmm" % z0,')
    lines.append('            "XSize:=", "%.4fmm" % dx,')
    lines.append('            "YSize:=", "%.4fmm" % dy,')
    lines.append('            "ZSize:=", "%.4fmm" % dz,')
    lines.append("        ],")
    lines.append("        [")
    lines.append('            "NAME:Attributes",')
    lines.append('            "Name:=", name,')
    lines.append('            "Flags:=", "",')
    lines.append('            "Color:=", color,')
    lines.append('            "Transparency:=", transp,')
    lines.append('            "PartCoordinateSystem:=", "Global",')
    lines.append('            "MaterialValue:=", \'"\' + material + \'"\',')
    lines.append('            "SolveInside:=", (material != "copper"),')
    lines.append("        ]")
    lines.append("    )")
    lines.append("")
    lines.append("def create_rect(name, x0, y0, z0, w, h, plane, color, transp=0.0):")
    lines.append("    oEditor.CreateRectangle(")
    lines.append("        [")
    lines.append('            "NAME:RectangleParameters",')
    lines.append('            "IsCovered:=", True,')
    lines.append('            "XStart:=", "%.4fmm" % x0,')
    lines.append('            "YStart:=", "%.4fmm" % y0,')
    lines.append('            "ZStart:=", "%.4fmm" % z0,')
    lines.append('            "Width:=", "%.4fmm" % w,')
    lines.append('            "Height:=", "%.4fmm" % h,')
    lines.append('            "WhichAxis:=", plane,')
    lines.append("        ],")
    lines.append("        [")
    lines.append('            "NAME:Attributes",')
    lines.append('            "Name:=", name,')
    lines.append('            "Flags:=", "",')
    lines.append('            "Color:=", color,')
    lines.append('            "Transparency:=", transp,')
    lines.append('            "PartCoordinateSystem:=", "Global",')
    lines.append('            "MaterialValue:=", \'"vacuum"\',')
    lines.append('            "SolveInside:=", True,')
    lines.append("        ]")
    lines.append("    )")
    lines.append("")
    lines.append("def create_polygon_sheet(name, pts_xy, z_mm, color):")
    lines.append("    # Closed covered 2D sheet at z = z_mm")
    lines.append("    closed_pts = list(pts_xy) + [pts_xy[0]]")
    lines.append('    pl_points = ["NAME:PolylinePoints"]')
    lines.append("    for (px, py) in closed_pts:")
    lines.append('        pl_points.append(["NAME:PLPoint", "X:=", "%.4fmm" % px, "Y:=", "%.4fmm" % py, "Z:=", "%.4fmm" % z_mm])')
    lines.append('    pl_segs = ["NAME:PolylineSegments"]')
    lines.append("    for i in range(len(closed_pts) - 1):")
    lines.append('        pl_segs.append(["NAME:PLSegment", "SegmentType:=", "Line", "StartIndex:=", i, "NoOfPoints:=", 2])')
    lines.append("    oEditor.CreatePolyline(")
    lines.append("        [")
    lines.append('            "NAME:PolylineParameters",')
    lines.append('            "IsPolylineCovered:=", True,')
    lines.append('            "IsPolylineClosed:=", True,')
    lines.append("            pl_points,")
    lines.append("            pl_segs,")
    lines.append('            ["NAME:PolylineXSection", "XSectionType:=", "None", "XSectionOrient:=", "Auto", "XSectionWidth:=", "0mm", "XSectionTopWidth:=", "0mm", "XSectionHeight:=", "0mm", "XSectionNumSegments:=", "0", "XSectionBendType:=", "Corner"],')
    lines.append("        ],")
    lines.append("        [")
    lines.append('            "NAME:Attributes",')
    lines.append('            "Name:=", name,')
    lines.append('            "Flags:=", "",')
    lines.append('            "Color:=", color,')
    lines.append('            "Transparency:=", 0.0,')
    lines.append('            "PartCoordinateSystem:=", "Global",')
    lines.append('            "MaterialValue:=", \'"vacuum"\',')
    lines.append('            "SolveInside:=", True,')
    lines.append("        ]")
    lines.append("    )")
    lines.append("")
    lines.append("def create_via(name, cx, cy, diam_mm):")
    lines.append("    oEditor.CreateCylinder(")
    lines.append("        [")
    lines.append('            "NAME:CylinderParameters",')
    lines.append('            "XCenter:=", "%.4fmm" % cx,')
    lines.append('            "YCenter:=", "%.4fmm" % cy,')
    lines.append('            "ZCenter:=", "0mm",')
    lines.append('            "Radius:=", "%.4fmm" % (0.5 * diam_mm),')
    lines.append('            "Height:=", "%.4fmm" % H_SUB,')
    lines.append('            "WhichAxis:=", "Z",')
    lines.append('            "NumSides:=", "0",')
    lines.append("        ],")
    lines.append("        [")
    lines.append('            "NAME:Attributes",')
    lines.append('            "Name:=", name,')
    lines.append('            "Flags:=", "",')
    lines.append('            "Color:=", "(200 130 50)",')
    lines.append('            "Transparency:=", 0.0,')
    lines.append('            "PartCoordinateSystem:=", "Global",')
    lines.append('            "MaterialValue:=", \'"copper"\',')
    lines.append('            "SolveInside:=", False,')
    lines.append("        ]")
    lines.append("    )")
    lines.append("")
    lines.append("# --- 3. Substrate, Ground Plane, and Airbox (>= lambda0/4 at 2.0 GHz) ---")
    lines.append('create_box("Substrate_FR408", %.4f, %.4f, 0.0, %.4f, %.4f, H_SUB, "Isola_FR408", "(40 130 70)", 0.4)' % (bx0, by0, bx_len, by_len))
    lines.append('create_rect("Ground_Plane", %.4f, %.4f, 0.0, %.4f, %.4f, "Z", "(215 150 60)", 0.0)' % (bx0, by0, bx_len, by_len))
    lines.append('create_box("AirBox", %.4f, %.4f, %.4f, %.4f, %.4f, %.4f, "air", "(160 210 255)", 0.92)' % (
        bx0 - air_pad_mm, by0 - air_pad_mm, -15.0,
        bx_len + 2.0 * air_pad_mm, by_len + 2.0 * air_pad_mm, 15.0 + SUBSTRATE_H_MM + air_pad_mm
    ))
    lines.append("")
    lines.append("# --- 4. Top-Layer Copper Islands (z = %.4f mm, 1 oz Finite Conductivity Copper) ---" % SUBSTRATE_H_MM)
    lines.append("TOP_COPPER_OBJECTS = []")
    for name, ext, holes in island_data:
        pts_literal = "[" + ", ".join("(%.4f, %.4f)" % (x, y) for x, y in ext) + "]"
        lines.append('create_polygon_sheet("%s", %s, H_SUB, "(230 165 55)")' % (name, pts_literal))
        for h_idx, hole in enumerate(holes):
            hname = "%s_Hole_%d" % (name, h_idx)
            hpts = "[" + ", ".join("(%.4f, %.4f)" % (x, y) for x, y in hole) + "]"
            lines.append('create_polygon_sheet("%s", %s, H_SUB, "(100 100 100)")' % (hname, hpts))
            lines.append('oEditor.Subtract(["NAME:Selections", "Blank Parts:=", "%s", "Tool Parts:=", "%s"], ["NAME:SubtractParameters", "KeepOriginals:=", False])' % (name, hname))
        lines.append('TOP_COPPER_OBJECTS.append("%s")' % name)
    lines.append("")
    lines.append("# Assign Finite Conductivity (1 oz = 35 um copper) to ground and all top copper")
    lines.append("oBoundary.AssignFiniteCond([")
    lines.append('    "NAME:Copper_1oz",')
    lines.append('    "Objects:=", ["Ground_Plane"] + TOP_COPPER_OBJECTS,')
    lines.append('    "UseMaterial:=", True,')
    lines.append('    "Material:=", "copper",')
    lines.append('    "Roughness:=", "0.5um",')
    lines.append('    "UseThickness:=", True,')
    lines.append('    "Thickness:=", "%.0fum",' % (COPPER_T_MM * 1000.0))
    lines.append('    "InfGroundPlane:=", False,')
    lines.append("])")
    lines.append("")
    lines.append("# Assign Radiation boundary to AirBox")
    lines.append("oBoundary.AssignRadiation([")
    lines.append('    "NAME:Rad1",')
    lines.append('    "Objects:=", ["AirBox"],')
    lines.append('    "IsFssReference:=", False,')
    lines.append('    "IsForPML:=", False,')
    lines.append("])")
    lines.append("")
    lines.append("# --- 5. Plated Copper Ground Vias (0.30 mm drill, z = 0 -> %.4f mm) ---" % SUBSTRATE_H_MM)
    for v in vias_mm:
        lines.append('create_via("%s", %.4f, %.4f, %.4f)' % (v["name"], v["cx"], v["cy"], v["diameter"]))
    lines.append("")
    lines.append("# --- 6. Lumped RLC Component Sheets (Series/Parallel SPICE Models) ---")
    lines.append("def assign_rlc(name, x0, y0, x1, y1, axis, rlc_type, r_expr, l_expr, c_expr, color):")
    lines.append('    create_rect(name, x0, y0, H_SUB, x1 - x0, y1 - y0, "Z", color, 0.25)')
    lines.append('    if axis == "x":')
    lines.append("        p_start = [\"%.4fmm\" % x0, \"%.4fmm\" % (0.5 * (y0 + y1)), \"%.4fmm\" % H_SUB]")
    lines.append("        p_end   = [\"%.4fmm\" % x1, \"%.4fmm\" % (0.5 * (y0 + y1)), \"%.4fmm\" % H_SUB]")
    lines.append("    else:")
    lines.append("        p_start = [\"%.4fmm\" % (0.5 * (x0 + x1)), \"%.4fmm\" % y0, \"%.4fmm\" % H_SUB]")
    lines.append("        p_end   = [\"%.4fmm\" % (0.5 * (x0 + x1)), \"%.4fmm\" % y1, \"%.4fmm\" % H_SUB]")
    lines.append("    args = [")
    lines.append('        "NAME:" + name + "_RLC",')
    lines.append('        "Objects:=", [name],')
    lines.append('        ["NAME:CurrentLine", "Start:=", p_start, "End:=", p_end],')
    lines.append('        "RLC Type:=", rlc_type,')
    lines.append('        "UseResist:=", (r_expr is not None),')
    lines.append("    ]")
    lines.append("    if r_expr is not None:")
    lines.append('        args.extend(["Resistance:=", r_expr])')
    lines.append('    args.extend(["UseInduct:=", (l_expr is not None)])')
    lines.append("    if l_expr is not None:")
    lines.append('        args.extend(["Inductance:=", l_expr])')
    lines.append('    args.extend(["UseCap:=", (c_expr is not None)])')
    lines.append("    if c_expr is not None:")
    lines.append('        args.extend(["Capacitance:=", c_expr])')
    lines.append("    oBoundary.AssignLumpedRLC(args)")
    lines.append("")
    for item in lumped_sheets_mm:
        x0, y0, x1, y1 = item["rect_mm"]
        r_s = '"%s"' % item["r_expr"] if item["r_expr"] is not None else "None"
        l_s = '"%s"' % item["l_expr"] if item["l_expr"] is not None else "None"
        c_s = '"%s"' % item["c_expr"] if item["c_expr"] is not None else "None"
        lines.append(
            'assign_rlc("%s", %.4f, %.4f, %.4f, %.4f, "%s", "%s", %s, %s, %s, "%s")'
            % (item["name"], x0, y0, x1, y1, item["axis"], item["rlc_type"], r_s, l_s, c_s, item["color"])
        )
    lines.append("")
    lines.append("# --- 7. Lumped Ports (50 Ohm, Ground -> Top Copper Integration Lines) ---")
    lines.append("def assign_port(name, x0, y0, w, h, plane, int_x, int_y):")
    lines.append('    create_rect(name + "_Sheet", x0, y0, 0.0, w, h, plane, "(255 215 0)", 0.35)')
    lines.append("    oBoundary.AssignLumpedPort([")
    lines.append('        "NAME:" + name,')
    lines.append('        "Objects:=", [name + "_Sheet"],')
    lines.append('        "DoDeembed:=", False,')
    lines.append('        "RenormalizeAllTerminals:=", True,')
    lines.append('        ["NAME:Modes", [')
    lines.append('            "NAME:Mode1",')
    lines.append('            "ModeNum:=", 1,')
    lines.append('            "UseIntLine:=", True,')
    lines.append('            ["NAME:IntLine", "Coordinate System:=", "Global",')
    lines.append('             "Start:=", ["%.4fmm" % int_x, "%.4fmm" % int_y, "0mm"],')
    lines.append('             "End:=", ["%.4fmm" % int_x, "%.4fmm" % int_y, "%.4fmm" % H_SUB]],')
    lines.append('            "AlignmentGroup:=", 0,')
    lines.append('            "CharImp:=", "Zpi",')
    lines.append('            "RenormImp:=", "50ohm"')
    lines.append("        ]],")
    lines.append('        "ShowReporterFilter:=", False,')
    lines.append('        "ReporterFilter:=", [True],')
    lines.append('        "Impedance:=", "50ohm",')
    lines.append("    ])")
    lines.append("")
    for p in ports_3d_mm:
        # Note: in HFSS CreateRectangle:
        #   WhichAxis="X" (YZ sheet): Width is along Y, Height is along Z
        #   WhichAxis="Y" (XZ sheet): Width is along Z, Height is along X
        lines.append(
            'assign_port("%s", %.4f, %.4f, %.4f, %.4f, "%s", %.4f, %.4f)'
            % (p["name"], p["x0"], p["y0"], p["w"], p["h"], p["plane"], p["int_x"], p["int_y"])
        )
    lines.append("")
    lines.append("# --- 8. Driven Modal Setup (2.5 GHz, MaxDeltaS=0.01) & 1-5 GHz Sweep ---")
    lines.append('oAnalysis.InsertSetup("HfssDriven", [')
    lines.append('    "NAME:Setup1",')
    lines.append('    "SolveType:=", "Single",')
    lines.append('    "Frequency:=", "2.5GHz",')
    lines.append('    "MaxDeltaS:=", 0.01,')
    lines.append('    "MaximumPasses:=", 20,')
    lines.append('    "MinimumPasses:=", 3,')
    lines.append('    "MinimumConvergedPasses:=", 2,')
    lines.append('    "PercentRefinement:=", 30,')
    lines.append('    "BasisOrder:=", 1,')
    lines.append("])")
    lines.append('oAnalysis.InsertFrequencySweep("Setup1", [')
    lines.append('    "NAME:Sweep_1_5GHz",')
    lines.append('    "IsEnabled:=", True,')
    lines.append('    "RangeType:=", "LinearStep",')
    lines.append('    "RangeStart:=", "1.0GHz",')
    lines.append('    "RangeEnd:=", "5.0GHz",')
    lines.append('    "RangeStep:=", "0.005GHz",')
    lines.append('    "Type:=", "Interpolating",')
    lines.append('    "SaveFields:=", False,')
    lines.append('    "ExtrapToDC:=", False,')
    lines.append("])")
    lines.append("")
    lines.append("# --- 9. Parametric V_bias Sweep (0-15 V) ---")
    v_list_str = " ".join("%.1f" % v for v in sweep_voltages)
    lines.append('oOpti.InsertSetup("OptiParametric", [')
    lines.append('    "NAME:ParametricSetup1",')
    lines.append('    "IsEnabled:=", True,')
    lines.append('    ["NAME:ProdOptiSetupDataV2", "SaveFields:=", False, "CopyMesh:=", True, "SolveWithCopiedMeshOnly:=", False],')
    lines.append('    ["NAME:StartingPoint"],')
    lines.append('    "Sim. Setups:=", ["Setup1"],')
    lines.append('    ["NAME:Sweeps", [')
    lines.append('        "NAME:SweepDefinition",')
    lines.append('        "Variable:=", "V_bias",')
    lines.append('        "Data:=", "%s",' % v_list_str)
    lines.append('        "OffsetF1:=", False,')
    lines.append('        "Synchronize:=", 0')
    lines.append("    ]],")
    lines.append('    ["NAME:Sweep Operations"],')
    lines.append('    ["NAME:Goals"],')
    lines.append("])")
    lines.append("")
    lines.append('oEditor.FitAll()')
    lines.append('oDesktop.AddMessage("", "", 0, "Successfully built %s (ready to Analyze).")' % design_name)
    lines.append("")
    return "\n".join(lines)


def export_interdigital_notch() -> dict:
    mod = _load_module(
        "interdigital_sim",
        SIM_ROOT / "designs" / "interdigital-notch" / "simulate.py",
    )
    params = mod.DesignParams()
    geom = mod.build_geometry(params)
    var = get_varactor(params.varactor_part)

    # Full copper rects including the Port 1 & Port 2 uniform 50-ohm MSL extensions
    w_feed = FEED_W50_MM * 1000.0
    p1_msl = (geom["x_port_l"], -w_feed / 2.0, geom["x_msl_end_l"], w_feed / 2.0)
    p2_msl = (geom["x_msl_end_r"], -w_feed / 2.0, geom["x_port_r"], w_feed / 2.0)

    all_rects = list(geom["body_rects"]) + list(geom["feed_rects"]) + [p1_msl, p2_msl] + list(geom["bias_rects"])
    poly_rad = geom["poly_rad_r"]
    copper_islands = _merge_copper_islands_mm(all_rects, [(poly_rad[0], poly_rad[1])])

    bx0 = geom["x_port_l"] / 1000.0
    bx1 = geom["x_port_r"] / 1000.0
    by0 = geom["y_dom_neg"] / 1000.0
    by1 = geom["y_dom_pos"] / 1000.0
    board_bounds_mm = (bx0, by0, bx1, by1)

    # Left DC GND via (0.30 mm cylindrical copper barrel centered in 0.80 x 0.80 mm pad)
    vx0, vy0, vx1, vy1 = geom["gnd_via_box"]
    vias_mm = [
        {
            "name": "Via_DC_GND",
            "cx": 0.5 * (vx0 + vx1) / 1000.0,
            "cy": 0.5 * (vy0 + vy1) / 1000.0,
            "diameter": 0.30,
            "pad_mm": params.gnd_via_pad_mm,
        }
    ]

    def _box_mm(b):
        return tuple(round(float(v) / 1000.0, 4) for v in b)

    lumped_sheets_mm = [
        {
            "name": "Varactor_Series",
            "rect_mm": _box_mm(geom["var_series_box"]),
            "axis": "x",
            "rlc_type": "Serial",
            "r_expr": "Rs_var",
            "l_expr": "Ls_var",
            "c_expr": "Cj_var",
            "color": "(220 40 40)",
            "notes": f"{var.part} series branch: Rs={var.r_s_ohm} Ohm, Ls={var.l_s_nh} nH, Cj(V_bias)",
        },
        {
            "name": "Varactor_Cp",
            "rect_mm": _box_mm(geom["var_cp_box"]),
            "axis": "x",
            "rlc_type": "Parallel",
            "r_expr": None,
            "l_expr": None,
            "c_expr": "Cp_var",
            "color": "(245 150 30)",
            "notes": f"{var.part} parallel package capacitance Cp={var.c_p_pf} pF",
        },
        {
            "name": "C_block_Bottom",
            "rect_mm": _box_mm(geom["dc_block_box"]),
            "axis": "x",
            "rlc_type": "Serial",
            "r_expr": "ESR_cap",
            "l_expr": "ESL_cap",
            "c_expr": "C_block",
            "color": "(40 100 230)",
            "notes": "Bottom bridge DC-block: 10 pF, 0.15 Ohm ESR, 0.45 nH ESL (SRF 2.37 GHz)",
        },
        {
            "name": "C_block_Port2",
            "rect_mm": _box_mm(geom["p2_dcblock_box"]),
            "axis": "x",
            "rlc_type": "Serial",
            "r_expr": "ESR_cap",
            "l_expr": "ESL_cap",
            "c_expr": "C_block",
            "color": "(30 165 180)",
            "notes": "Port 2 series DC-block: 10 pF, 0.15 Ohm ESR, 0.45 nH ESL (0 V on Port 2 SMA)",
        },
        {
            "name": "R_gnd_100k",
            "rect_mm": _box_mm(geom["r_gnd_box"]),
            "axis": "y",
            "rlc_type": "Parallel",
            "r_expr": "R_gnd",
            "l_expr": None,
            "c_expr": "C_par_r",
            "color": "(140 70 210)",
            "notes": "Left 0 V DC ground return: 100 kOhm || 0.04 pF (0402)",
        },
    ]

    # 3D Lumped Ports (HFSS CreateRectangle axis conventions: X->(W=dy, H=dz), Y->(W=dz, H=dx))
    p3x0, p3y0, p3x1, p3y1 = _box_mm(geom["port3_box"])
    p3_cx = 0.5 * (p3x0 + p3x1)
    p3_cy = 0.5 * (p3y0 + p3y1)
    ports_3d_mm = [
        {
            "name": "Port1_RF_In",
            "x0": bx0,
            "y0": -FEED_W50_MM / 2.0,
            "w": FEED_W50_MM,
            "h": SUBSTRATE_H_MM,
            "plane": "X",
            "int_x": bx0,
            "int_y": 0.0,
            "footprint_mm": (bx0, -FEED_W50_MM / 2.0, bx0, FEED_W50_MM / 2.0),
        },
        {
            "name": "Port2_RF_Out",
            "x0": bx1,
            "y0": -FEED_W50_MM / 2.0,
            "w": FEED_W50_MM,
            "h": SUBSTRATE_H_MM,
            "plane": "X",
            "int_x": bx1,
            "int_y": 0.0,
            "footprint_mm": (bx1, -FEED_W50_MM / 2.0, bx1, FEED_W50_MM / 2.0),
        },
        {
            "name": "Port3_DC_Bias",
            "x0": p3_cx,
            "y0": p3y0,
            "w": p3y1 - p3y0,
            "h": SUBSTRATE_H_MM,
            "plane": "X",
            "int_x": p3_cx,
            "int_y": p3_cy,
            "footprint_mm": (p3x0, p3y0, p3x1, p3y1),
        },
    ]

    variables = [
        ("V_bias", "8.5"),
        ("Cj_var", "%.4fpF / ((1 + V_bias / %.4f)^%.4f)" % (var.c_j0_pf, var.v_j_v, var.m)),
        ("Rs_var", "%.2fohm" % var.r_s_ohm),
        ("Ls_var", "%.2fnH" % var.l_s_nh),
        ("Cp_var", "%.3fpF" % var.c_p_pf),
        ("C_block", "%.2fpF" % params.c_block_pf),
        ("ESR_cap", "%.2fohm" % params.c_block_esr_ohm),
        ("ESL_cap", "%.2fnH" % params.c_block_esl_nh),
        ("R_gnd", "100kohm"),
        ("C_par_r", "0.04pF"),
    ]

    hfss_dir = SIM_ROOT / "designs" / "interdigital-notch" / "hfss"
    dxf_path = hfss_dir / "interdigital_notch_fr408.dxf"
    script_path = hfss_dir / "build_hfss.py"
    guide_path = hfss_dir / "HFSS_GUIDE.md"

    _write_dxf(dxf_path, board_bounds_mm, copper_islands, vias_mm, lumped_sheets_mm, ports_3d_mm)
    script_text = _format_aedt_script(
        design_name="Interdigital_Notch_FR408",
        title="Design 1 -- Interdigital Notch Filter with Radial-Stub DC Bias (59-mil FR408)",
        board_bounds_mm=board_bounds_mm,
        copper_islands=copper_islands,
        vias_mm=vias_mm,
        lumped_sheets_mm=lumped_sheets_mm,
        ports_3d_mm=ports_3d_mm,
        variables=variables,
        sweep_voltages=mod.DEFAULT_VOLTAGES,
    )
    script_path.write_text(script_text)

    # Build step-by-step HFSS_GUIDE.md
    rlc_rows = "\n".join(
        f"| `{it['name']}` | `{it['rect_mm'][0]:.3f}` to `{it['rect_mm'][2]:.3f}` | "
        f"`{it['rect_mm'][1]:.3f}` to `{it['rect_mm'][3]:.3f}` | `{it['axis'].upper()}` | "
        f"`{it['rlc_type']}` | {it['notes']} |"
        for it in lumped_sheets_mm
    )
    guide = f"""# Ansys HFSS Construction & Import Guide — Design 1 (`interdigital-notch`)

Exact HFSS handoff package generated directly from `sim/designs/interdigital-notch/simulate.py` on **59-mil Isola FR408** (`εr = {SUBSTRATE_ER}`, `tanδ = {SUBSTRATE_TAND}`, `h = {SUBSTRATE_H_MM:.4f} mm`, `W_50 = {FEED_W50_MM} mm`, board **`{bx1 - bx0:.2f} × {by1 - by0:.2f} mm`**).

---

## Option A: One-Click Automated Build in HFSS (Recommended)

1. Open **Ansys Electronics Desktop (HFSS)**.
2. Go to **Tools → Run Script...** and select **`build_hfss.py`** in this folder.
3. HFSS automatically creates:
   - Custom material **`Isola_FR408`** (`εr = {SUBSTRATE_ER}`, `tanδ = {SUBSTRATE_TAND}`)
   - Parameterized design variable **`V_bias`** (`0–15 V`) with the exact Skyworks **`SMV2202-040LF`** `C_J(V_bias)` equation
   - `Substrate_FR408` (`{bx1 - bx0:.2f} × {by1 - by0:.2f} × {SUBSTRATE_H_MM:.4f} mm`), `Ground_Plane`, **{len(copper_islands)} unioned top-copper islands** (including the 80° `12.40 mm` radial stub) assigned **`Finite Conductivity: copper, 35 µm`**, plated `Ø0.30 mm` `Via_DC_GND`, and `≥ 38 mm` `AirBox` (`Radiation`)
   - All **5 lumped RLC sheets** (`Varactor_Series`, `Varactor_Cp`, `C_block_Bottom`, `C_block_Port2`, `R_gnd_100k`) with exact `Serial` / `Parallel` types and `CurrentLine` vectors
   - **3 Lumped Ports** (`Port1_RF_In`, `Port2_RF_Out`, `Port3_DC_Bias` — `50 Ω`, `+z` integration lines)
   - `Setup1` (`2.5 GHz`, `MaxDeltaS = 0.01`), `Sweep_1_5GHz` (`1.0–5.0 GHz`, `5 MHz` step), and `ParametricSetup1` (`V_bias = 0, 2.5, 5, 6.5, 8.5, 12, 15 V`)
4. Right-click **Optimetrics → ParametricSetup1 → Analyze** (or **Analysis → Setup1 → Analyze** to solve the `8.5 V` center state first).

---

## Option B: Import 2D Geometry via DXF

If you prefer setting up boundaries manually in an existing HFSS project:

1. Create an **HFSS → Driven Modal** design and set units to **mm** (`Modeler → Units → mm`).
2. Go to **Modeler → Import...**, select **`interdigital_notch_fr408.dxf`**, set Import Units to **mm**, and import all layers:
   - **`BOARD_OUTLINE`** (`z = 0`): Duplicate once; sweep one copy along `+Z` by **`{SUBSTRATE_H_MM:.4f} mm`** → assign material `Isola_FR408`. Keep the `z = 0` sheet as `Ground_Plane` (`Finite Conductivity: copper, 35 µm`).
   - **`TOP_COPPER`** ({len(copper_islands)} already-unioned closed polygons): Move to **`z = {SUBSTRATE_H_MM:.4f} mm`** → assign `Finite Conductivity: copper, 35 µm`.
   - **`VIAS`**: Sweep the `Ø0.30 mm` circle at `({vias_mm[0]['cx']:.3f}, {vias_mm[0]['cy']:.3f}) mm` from `z = 0` to `z = {SUBSTRATE_H_MM:.4f} mm` → assign solid material **`copper`**.
   - **`LUMPED_RLC`**: Move all 5 sheets to **`z = {SUBSTRATE_H_MM:.4f} mm`** and assign Lumped RLC boundaries per the table below.
   - **`PORTS_2D`**: Reference markers for building vertical `z = 0 → {SUBSTRATE_H_MM:.4f} mm` lumped port sheets.

---

## Exact Geometry, Port & Lumped Component Tables (All Coordinates in mm)

### Stackup & Board Outline
- **Substrate bounds:** `x ∈ [{bx0:.3f}, {bx1:.3f}] mm` (`{bx1 - bx0:.2f} mm`), `y ∈ [{by0:.3f}, {by1:.3f}] mm` (`{by1 - by0:.2f} mm`), `z ∈ [0, {SUBSTRATE_H_MM:.4f}] mm`
- **Resonator body (`7` strips):** `l_body = {params.l_body_mm:.2f} mm`, `h_body = 3.25 mm` (`3.75 mm` with outward 0402 pads), `w_pad = {params.w_pad_mm:.2f} mm`, `w_f = g_f = g_tip = {params.w_f_mm:.2f} mm`, `g_var = g_dc = {params.g_var_mm:.2f} mm`, 0402 pads `0.55 × 0.50 mm` (`0.25 mm` clearance to adjacent fingers)
- **Right `+V_bias` Radial Stub Choke:** tap at `x = {geom['x_tap_r']/1e3:.3f} mm`, `W_bias = {params.w_bias_mm:.2f} mm`, `L_qw = {params.l_qw_mm:.2f} mm` (apex `y = {geom['y_apex']/1e3:.3f} mm`), radial stub **`R = {params.r_rad_mm:.2f} mm`, `80°` fanning `+x`**, `L_dc = {params.l_dc_trace_mm:.2f} mm` to `1.20 × 1.20 mm` DC pad
- **Left `0 V` DC GND Return:** tap at `x = {geom['x_tap_l']/1e3:.3f} mm`, `0.50 mm` stub → `R_gnd_100k` (`0.45 mm` gap) → `0.80 × 0.80 mm` pad + `Ø0.30 mm` via at `({vias_mm[0]['cx']:.3f}, {vias_mm[0]['cy']:.3f}) mm`
- **Airbox:** Extend `≥ 38 mm` (`> λ0/4` at `2.0 GHz`) past board edges in `±x`, `±y`, `+z` and `15 mm` below ground in `-z`; assign **Radiation** boundary.

### Lumped RLC Boundaries (`z = {SUBSTRATE_H_MM:.4f} mm`)
| Sheet Name | `x` Range (mm) | `y` Range (mm) | Current Line | HFSS RLC Type | Values & Role |
|---|---|---|---|---|---|
{rlc_rows}

### Lumped Ports (`50 Ω`, Integration Line `z = 0 → {SUBSTRATE_H_MM:.4f} mm`)
| Port | Plane | Location (mm) | Size (`W × H` mm) | DC Potential |
|---|---|---|---|---|
| `Port1_RF_In` | `YZ` (`x = {bx0:.3f}`) | `y ∈ [-1.620, +1.620]` | `3.240 × {SUBSTRATE_H_MM:.4f}` | `0 V` (DC-grounded via `100 kΩ`) |
| `Port2_RF_Out` | `YZ` (`x = {bx1:.3f}`) | `y ∈ [-1.620, +1.620]` | `3.240 × {SUBSTRATE_H_MM:.4f}` | `0 V` (series `10 pF` DC-blocked) |
| `Port3_DC_Bias` | `YZ` (`x = {p3_cx:.3f}`) | `y ∈ [{p3y0:.3f}, {p3y1:.3f}]` | `{p3y1 - p3y0:.3f} × {SUBSTRATE_H_MM:.4f}` | `+V_bias` (`0–15 V` DC; measures `|S31|, |S32|`) |

---

## Pre-Fabrication HFSS Verification Checklist (From Round 2 Review)
1. **Re-center radial stub in FEM:** Smooth curved radial stub + finite copper may shift the `−51 dB` isolation null by `~50–150 MHz`; trim `R_rad` (`±0.5–1.0 mm`) if needed to re-center at `2.50 GHz`.
2. **Verify full 3-port passivity & `|S32|` at band edges:** HFSS excites all 3 ports automatically, ensuring strictly passive `.s3p` exports (`σ_max ≤ 1.0`). Check `|S32| ≤ −20 dB` at `5.0 V` and `12.0 V` in addition to `8.5 V`.
3. **Replace Port 3 `50 Ω` probe with real bypass network:** Before PCB release, terminate Port 3 in circuit co-sim (or HFSS) with your actual `100 pF–10 nF` decoupling cap + `1–10 kΩ` series DAC isolation resistor to confirm no reactive bias-line resonance.
4. **Finite copper depth & varactor sourcing:** `SMV2202-040LF` (`R_S = 3.0 Ω`) is marked **DISCONTINUED**; qualifying an active drop-in with lower `R_S` (`~1.0–1.5 Ω`) recovers `+4 to +7 dB` of notch depth under lossy 1 oz copper.
5. **PCB DFM polish:** Add a `0.55 × 0.50 mm` solder-mask-defined opening on the right end pad to prevent 0402 varactor tombstoning, and consider a short 45° taper into the `0.50 mm`-wide `C_block_Port2` pad to improve `S22` above `3.5 GHz`.
"""
    guide_path.write_text(guide)

    return {
        "name": "interdigital-notch",
        "dxf": dxf_path,
        "script": script_path,
        "guide": guide_path,
        "board_bounds_mm": board_bounds_mm,
        "copper_islands": copper_islands,
        "vias_mm": vias_mm,
        "lumped_sheets_mm": lumped_sheets_mm,
        "ports_3d_mm": ports_3d_mm,
    }


def export_split_ring_resonator() -> dict:
    mod = _load_module(
        "srr_sim",
        SIM_ROOT / "designs" / "split-ring-resonator" / "simulate.py",
    )
    var = get_varactor(mod.DEFAULT_VARACTOR_PART)
    w_feed_um = FEED_W50_MM * 1000.0
    geo = mod.build_srr_geometry(
        outer_side_x_um=mod.DEFAULT_OUTER_SIDE_X_MM * 1e3,
        outer_side_y_um=mod.DEFAULT_OUTER_SIDE_Y_MM * 1e3,
        w_feed_um=w_feed_um,
        w_ring_um=mod.DEFAULT_W_RING_MM * 1e3,
        g_couple_um=mod.DEFAULT_G_COUPLE_MM * 1e3,
        g_split_um=mod.DEFAULT_G_SPLIT_MM * 1e3,
        dual=mod.DEFAULT_DUAL_RING,
        n_stages=mod.DEFAULT_N_STAGES,
        stage_pitch_um=mod.DEFAULT_STAGE_PITCH_MM * 1e3,
        include_bias_network=True,
    )

    feed_len = 20000.0
    y_margin_neg = 10000.0
    x_port_l = geo["x_lo"] - feed_len
    x_port_r = geo["x_ro"] + feed_len
    y_min_dom = geo["y_extent_neg"] - y_margin_neg
    y_max_dom = geo["y_extent_pos"]

    bx0 = x_port_l / 1000.0
    bx1 = x_port_r / 1000.0
    by0 = y_min_dom / 1000.0
    by1 = y_max_dom / 1000.0
    board_bounds_mm = (bx0, by0, bx1, by1)

    # Apply Round 2 DFM fix: widen the 3 C_dec GND via pads from 0.40 mm to 0.80 x 0.80 mm
    # so every 0.30 mm copper drill has >= 0.25 mm annular ring!
    gnd_pads_fixed: list[tuple[float, float, float, float]] = []
    for pad in geo["gnd_pads"]:
        px0, py0, px1, py1 = pad
        w = px1 - px0
        if w < 799.0:  # the 3 narrow 0.40 mm C_dec GND pads -> widen symmetrically to 0.80 mm
            cx = 0.5 * (px0 + px1)
            gnd_pads_fixed.append((cx - 400.0, py0, cx + 400.0, py1))
        else:
            gnd_pads_fixed.append(pad)

    # Through 50-ohm line + Port 3 50-ohm launch strip + ring copper + bias traces + widened GND pads
    through_line = (x_port_l, -w_feed_um / 2.0, x_port_r, w_feed_um / 2.0)
    port3_strip = (-w_feed_um / 2.0, geo["p3_y0_um"], w_feed_um / 2.0, geo["p3_y1_um"])
    all_rects = (
        [through_line, port3_strip]
        + list(geo["copper_rects"])
        + list(geo["bias_rects"])
        + gnd_pads_fixed
    )
    copper_islands = _merge_copper_islands_mm(all_rects, list(geo["radial_polygons"]))

    # 6 cylindrical 0.30 mm copper vias (3 left R_gnd vias + 3 bus C_dec vias)
    vias_mm: list[dict] = []
    for idx, vb in enumerate(geo["gnd_vias"]):
        vx0, vy0, vx1, vy1 = vb
        cx = 0.5 * (vx0 + vx1) / 1000.0
        cy = 0.5 * (vy0 + vy1) / 1000.0
        role = "Rgnd" if cy < 8.0 else "Cdec"
        stage = idx // 2
        vias_mm.append(
            {
                "name": f"Via_{role}_S{stage}",
                "cx": round(cx, 4),
                "cy": round(cy, 4),
                "diameter": 0.30,
                "pad_mm": 1.00 if role == "Rgnd" else 0.80,
            }
        )

    def _box_mm(b):
        return tuple(round(float(v) / 1000.0, 4) for v in b)

    lumped_sheets_mm: list[dict] = []
    for s_idx, vs in enumerate(geo["varactor_sites"]):
        lumped_sheets_mm.append(
            {
                "name": f"Varactor_S{s_idx}_Series",
                "rect_mm": _box_mm(vs["series_box"]),
                "axis": "x",
                "rlc_type": "Serial",
                "r_expr": "Rs_var",
                "l_expr": "Ls_var",
                "c_expr": f"Cj_s{s_idx}",
                "color": "(220 40 40)",
                "notes": f"Stage {s_idx} {var.part} series: Rs={var.r_s_ohm} Ohm, Ls={var.l_s_nh} nH, Cj(V_s{s_idx})",
            }
        )
        lumped_sheets_mm.append(
            {
                "name": f"Varactor_S{s_idx}_Cp",
                "rect_mm": _box_mm(vs["parallel_box"]),
                "axis": "x",
                "rlc_type": "Parallel",
                "r_expr": None,
                "l_expr": None,
                "c_expr": "Cp_var",
                "color": "(245 150 30)",
                "notes": f"Stage {s_idx} {var.part} parallel Cp={var.c_p_pf} pF",
            }
        )
    for s_idx, cb in enumerate(geo["cblock_sites"]):
        lumped_sheets_mm.append(
            {
                "name": f"C_block_S{s_idx}",
                "rect_mm": _box_mm(cb["box"]),
                "axis": "x",
                "rlc_type": "Serial",
                "r_expr": "ESR_cap",
                "l_expr": "ESL_cap",
                "c_expr": "C_block",
                "color": "(40 100 230)",
                "notes": f"Stage {s_idx} DC-block / Q-booster: 0.56 pF (+/-0.02 pF NP0), 0.15 Ohm, 0.45 nH",
            }
        )
    for s_idx, rg in enumerate(geo["r_gnd_sites"]):
        lumped_sheets_mm.append(
            {
                "name": f"R_gnd_S{s_idx}",
                "rect_mm": _box_mm(rg["box"]),
                "axis": "x",
                "rlc_type": "Parallel",
                "r_expr": "R_bias",
                "l_expr": None,
                "c_expr": "C_par_r",
                "color": "(140 70 210)",
                "notes": f"Stage {s_idx} Left-Half 0 V DC GND return: 100 kOhm || 0.04 pF (0402)",
            }
        )
    for s_idx, rb in enumerate(geo["r_bias_sites"]):
        lumped_sheets_mm.append(
            {
                "name": f"R_bias_S{s_idx}",
                "rect_mm": _box_mm(rb["box"]),
                "axis": "x",
                "rlc_type": "Parallel",
                "r_expr": "R_bias",
                "l_expr": None,
                "c_expr": "C_par_r",
                "color": "(175 60 190)",
                "notes": f"Stage {s_idx} Right-Half +V_bias isolation: 100 kOhm || 0.04 pF (0402)",
            }
        )
    for s_idx, cd in enumerate(geo["cdec_sites"]):
        lumped_sheets_mm.append(
            {
                "name": f"C_dec_S{s_idx}",
                "rect_mm": _box_mm(cd["box"]),
                "axis": "y",
                "rlc_type": "Serial",
                "r_expr": "ESR_cap",
                "l_expr": "ESL_cap",
                "c_expr": "C_dec",
                "color": "(30 165 180)",
                "notes": f"Stage {s_idx} +V_bias bus RF bypass: 10 pF, 0.15 Ohm, 0.45 nH (SRF 2.37 GHz)",
            }
        )

    # 3D Lumped Ports:
    # Port1 (x = bx0, YZ sheet -> plane="X", w=dy=3.24, h=dz=1.4986)
    # Port2 (x = bx1, YZ sheet -> plane="X", w=dy=3.24, h=dz=1.4986)
    # Port3 (y = by1, XZ sheet -> plane="Y", w=dz=1.4986, h=dx=3.24)
    ports_3d_mm = [
        {
            "name": "Port1_RF_In",
            "x0": bx0,
            "y0": -FEED_W50_MM / 2.0,
            "w": FEED_W50_MM,
            "h": SUBSTRATE_H_MM,
            "plane": "X",
            "int_x": bx0,
            "int_y": 0.0,
            "footprint_mm": (bx0, -FEED_W50_MM / 2.0, bx0, FEED_W50_MM / 2.0),
        },
        {
            "name": "Port2_RF_Out",
            "x0": bx1,
            "y0": -FEED_W50_MM / 2.0,
            "w": FEED_W50_MM,
            "h": SUBSTRATE_H_MM,
            "plane": "X",
            "int_x": bx1,
            "int_y": 0.0,
            "footprint_mm": (bx1, -FEED_W50_MM / 2.0, bx1, FEED_W50_MM / 2.0),
        },
        {
            "name": "Port3_DC_Bias",
            "x0": -FEED_W50_MM / 2.0,
            "y0": by1,
            "w": SUBSTRATE_H_MM,   # HFSS WhichAxis="Y": Width is along Z, Height is along X
            "h": FEED_W50_MM,
            "plane": "Y",
            "int_x": 0.0,
            "int_y": by1,
            "footprint_mm": (-FEED_W50_MM / 2.0, by1, FEED_W50_MM / 2.0, by1),
        },
    ]

    variables = [
        ("V_bias", "8.0"),
        ("V_s0", "V_bias"),
        ("V_s1", "V_bias"),
        ("V_s2", "V_bias"),
        ("Cj_s0", "%.4fpF / ((1 + V_s0 / %.4f)^%.4f)" % (var.c_j0_pf, var.v_j_v, var.m)),
        ("Cj_s1", "%.4fpF / ((1 + V_s1 / %.4f)^%.4f)" % (var.c_j0_pf, var.v_j_v, var.m)),
        ("Cj_s2", "%.4fpF / ((1 + V_s2 / %.4f)^%.4f)" % (var.c_j0_pf, var.v_j_v, var.m)),
        ("Rs_var", "%.2fohm" % var.r_s_ohm),
        ("Ls_var", "%.2fnH" % var.l_s_nh),
        ("Cp_var", "%.3fpF" % var.c_p_pf),
        ("C_block", "%.2fpF" % mod.DEFAULT_C_BLOCK_PF),
        ("C_dec", "%.2fpF" % mod.DEFAULT_C_DEC_PF),
        ("ESR_cap", "%.2fohm" % mod.DEFAULT_C_BLOCK_ESR_OHM),
        ("ESL_cap", "%.2fnH" % mod.DEFAULT_C_BLOCK_ESL_NH),
        ("R_bias", "100kohm"),
        ("C_par_r", "0.04pF"),
    ]

    hfss_dir = SIM_ROOT / "designs" / "split-ring-resonator" / "hfss"
    dxf_path = hfss_dir / "split_ring_resonator_fr408.dxf"
    script_path = hfss_dir / "build_hfss.py"
    guide_path = hfss_dir / "HFSS_GUIDE.md"

    _write_dxf(dxf_path, board_bounds_mm, copper_islands, vias_mm, lumped_sheets_mm, ports_3d_mm)
    script_text = _format_aedt_script(
        design_name="SRR_3Stage_FR408",
        title="Design 2 -- 3-Stage Single-Sided Double-Split SRR with Butterfly Bias Choke (59-mil FR408)",
        board_bounds_mm=board_bounds_mm,
        copper_islands=copper_islands,
        vias_mm=vias_mm,
        lumped_sheets_mm=lumped_sheets_mm,
        ports_3d_mm=ports_3d_mm,
        variables=variables,
        sweep_voltages=mod.DEFAULT_VOLTAGES,
    )
    script_path.write_text(script_text)

    rlc_rows = "\n".join(
        f"| `{it['name']}` | `{it['rect_mm'][0]:.3f}` to `{it['rect_mm'][2]:.3f}` | "
        f"`{it['rect_mm'][1]:.3f}` to `{it['rect_mm'][3]:.3f}` | `{it['axis'].upper()}` | "
        f"`{it['rlc_type']}` | {it['notes']} |"
        for it in lumped_sheets_mm
    )
    via_rows = "\n".join(
        f"| `{v['name']}` | `{v['cx']:.3f}` | `{v['cy']:.3f}` | `0.30 mm` | `{v['pad_mm']:.2f} mm` |"
        for v in vias_mm
    )
    guide = f"""# Ansys HFSS Construction & Import Guide — Design 2 (`split-ring-resonator`)

Exact HFSS handoff package generated directly from `sim/designs/split-ring-resonator/simulate.py` on **59-mil Isola FR408** (`εr = {SUBSTRATE_ER}`, `tanδ = {SUBSTRATE_TAND}`, `h = {SUBSTRATE_H_MM:.4f} mm`, `W_50 = {FEED_W50_MM} mm`, board **`{bx1 - bx0:.2f} × {by1 - by0:.2f} mm`**), including the Round 2 DFM fix widening all 3 `C_dec` GND via pads to **`0.80 × 0.80 mm`** around `Ø0.30 mm` drills.

---

## Option A: One-Click Automated Build in HFSS (Recommended)

1. Open **Ansys Electronics Desktop (HFSS)**.
2. Go to **Tools → Run Script...** and select **`build_hfss.py`** in this folder.
3. HFSS automatically creates:
   - Custom material **`Isola_FR408`** (`εr = {SUBSTRATE_ER}`, `tanδ = {SUBSTRATE_TAND}`)
   - Parameterized design variables **`V_bias`** (`0–15 V`) plus per-stage **`V_s0`, `V_s1`, `V_s2`** (defaulting to `V_bias`, ready for 3-channel independent DAC trim & mismatch studies!) with Skyworks **`SMV2202-040LF`** `C_J(V)` equations
   - `Substrate_FR408` (`{bx1 - bx0:.2f} × {by1 - by0:.2f} × {SUBSTRATE_H_MM:.4f} mm`), `Ground_Plane`, **{len(copper_islands)} unioned top-copper islands** (50 Ω through-line, 6 DC-isolated ring halves, `+V_bias` bus + smooth 60° butterfly radial stub + Port 3 launch, and 6 widened GND via pads) assigned **`Finite Conductivity: copper, 35 µm`**, `6×` plated `Ø0.30 mm` copper vias, and `≥ 38 mm` `AirBox` (`Radiation`)
   - All **18 lumped RLC sheets** (`3× Varactor Series`, `3× Varactor Cp`, `3× C_block 0.56 pF`, `3× R_gnd 100 kΩ`, `3× R_bias 100 kΩ`, `3× C_dec 10 pF`) with exact `Serial` / `Parallel` types and `CurrentLine` vectors
   - **3 Lumped Ports** (`Port1_RF_In`, `Port2_RF_Out`, `Port3_DC_Bias` — `50 Ω`, `+z` integration lines)
   - `Setup1` (`2.5 GHz`, `MaxDeltaS = 0.01`), `Sweep_1_5GHz` (`1.0–5.0 GHz`, `5 MHz` step), and `ParametricSetup1` (`V_bias = 0, 2.2, 5, 8, 12, 15 V`)
4. Right-click **Optimetrics → ParametricSetup1 → Analyze** (or **Analysis → Setup1 → Analyze** to solve the `8.0 V` center state first).

---

## Option B: Import 2D Geometry via DXF

If you prefer setting up boundaries manually in an existing HFSS project:

1. Create an **HFSS → Driven Modal** design and set units to **mm** (`Modeler → Units → mm`).
2. Go to **Modeler → Import...**, select **`split_ring_resonator_fr408.dxf`**, set Import Units to **mm**, and import all layers:
   - **`BOARD_OUTLINE`** (`z = 0`): Duplicate once; sweep one copy along `+Z` by **`{SUBSTRATE_H_MM:.4f} mm`** → assign material `Isola_FR408`. Keep the `z = 0` sheet as `Ground_Plane` (`Finite Conductivity: copper, 35 µm`).
   - **`TOP_COPPER`** ({len(copper_islands)} already-unioned DC-isolated copper islands): Move to **`z = {SUBSTRATE_H_MM:.4f} mm`** → assign `Finite Conductivity: copper, 35 µm`.
   - **`VIAS`**: Sweep all 6 `Ø0.30 mm` circles from `z = 0` to `z = {SUBSTRATE_H_MM:.4f} mm` → assign solid material **`copper`**.
   - **`LUMPED_RLC`**: Move all 18 sheets to **`z = {SUBSTRATE_H_MM:.4f} mm`** and assign Lumped RLC boundaries per the table below.
   - **`PORTS_2D`**: Reference markers for building vertical `z = 0 → {SUBSTRATE_H_MM:.4f} mm` lumped port sheets.

---

## Exact Geometry, Via, Port & Lumped Component Tables (All Coordinates in mm)

### Stackup & Ring Geometry
- **Substrate bounds:** `x ∈ [{bx0:.3f}, {bx1:.3f}] mm` (`{bx1 - bx0:.2f} mm`), `y ∈ [{by0:.3f}, {by1:.3f}] mm` (`{by1 - by0:.2f} mm`), `z ∈ [0, {SUBSTRATE_H_MM:.4f}] mm`
- **3 Cascaded Single-Sided (`+y`) Double-Split Rings:**
  - Stage centers: `x = -17.50, 0.00, +17.50 mm` (`pitch = {mod.DEFAULT_STAGE_PITCH_MM:.2f} mm ≈ λg/4`)
  - Outer dimensions: **`{mod.DEFAULT_OUTER_SIDE_X_MM:.2f} × {mod.DEFAULT_OUTER_SIDE_Y_MM:.2f} mm`**, ring trace width **`{mod.DEFAULT_W_RING_MM:.2f} mm`**
  - Coupling gap to `3.24 mm` 50 Ω line: **`g_couple = {mod.DEFAULT_G_COUPLE_MM:.2f} mm`** (`7.1 mil`, `y = 1.62 → 1.80 mm`)
  - Both splits (far bar for varactor, near bar for `C_block = 0.56 pF`): **`g_split = {mod.DEFAULT_G_SPLIT_MM:.2f} mm`**
- **DC Bias Network (`+y` only, zero crossings over 50 Ω line):**
  - Per-ring left & right taps at RF voltage null `y_mid = 4.10 mm` (`W = 0.40 mm`, `0.50 mm` stub → `0.40 mm` 0402 resistor gap)
  - Horizontal `+V_bias` bus at `y = {mod.DEFAULT_BUS_Y_MM:.2f} mm` (`W = 0.40 mm`) with `3×` shunt `10 pF` decoupling caps + GND vias
  - Symmetric **60° butterfly radial stub** at `(0, {mod.DEFAULT_STUB_Y_MM:.2f}) mm`, **`r_o = {mod.DEFAULT_STUB_RO_MM:.2f} mm`** → `50 Ω` Port 3 launch (`y = {mod.DEFAULT_PORT3_START_Y_MM:.1f} → {mod.DEFAULT_PORT3_END_Y_MM:.1f} mm`)
- **Airbox:** Extend `≥ 38 mm` (`> λ0/4` at `2.0 GHz`) past board edges in `±x`, `±y`, `+z` and `15 mm` below ground in `-z`; assign **Radiation** boundary.

### Plated Ground Vias (`z = 0 → {SUBSTRATE_H_MM:.4f} mm`, Solid `copper`)
| Via Name | `cx` (mm) | `cy` (mm) | Drill Diameter | Pad Size |
|---|---:|---:|---:|---:|
{via_rows}

### Lumped RLC Boundaries (`z = {SUBSTRATE_H_MM:.4f} mm`)
| Sheet Name | `x` Range (mm) | `y` Range (mm) | Current Line | HFSS RLC Type | Values & Role |
|---|---|---|---|---|---|
{rlc_rows}

### Lumped Ports (`50 Ω`, Integration Line `z = 0 → {SUBSTRATE_H_MM:.4f} mm`)
| Port | Plane | Location (mm) | Size (`W × H` mm) | DC Potential |
|---|---|---|---|---|
| `Port1_RF_In` | `YZ` (`x = {bx0:.3f}`) | `y ∈ [-1.620, +1.620]` | `3.240 × {SUBSTRATE_H_MM:.4f}` | **`0 V`** (air-gap coupled) |
| `Port2_RF_Out` | `YZ` (`x = {bx1:.3f}`) | `y ∈ [-1.620, +1.620]` | `3.240 × {SUBSTRATE_H_MM:.4f}` | **`0 V`** (air-gap coupled) |
| `Port3_DC_Bias` | `XZ` (`y = {by1:.3f}`) | `x ∈ [-1.620, +1.620]` | `3.240 × {SUBSTRATE_H_MM:.4f}` | **`+V_bias`** (`0–15 V` DC; measures `|S31|`) |

---

## Pre-Fabrication HFSS Verification Checklist (From Round 2 Review)
1. **Commit to `±0.02 pF` NP0/C0G `C_block` (`0.56 pF`) + 3 independent ESP32 DAC channels:** Because `0.56 pF < C_var`, `±0.05 pF` shifts `f0` by `±64–81 MHz`. Use tight `±0.02 pF` high-Q 0402 NP0 caps (e.g., Murata GJM / Johanson / ATC) and split the horizontal `+V_bias` bus into 3 independent DAC-trimmed rails (`V_s0`, `V_s1`, `V_s2`) so software calibration cancels both `C_block` and `SMV2202` lot spread.
2. **Check `2.20 GHz` depth under lossy 1 oz copper:** PEC `openEMS` gave `18.02 dB` at `2.20 GHz` (`≥ 20 dB` from `2.28–2.92 GHz`). With `35 µm` finite copper + `0.5 µm` roughness in HFSS, expect `~14.5–16 dB` at `2.20 GHz`; if strict `≥ 20 dB` is required down to `2.20 GHz`, tighten `g_couple` slightly (`0.15–0.16 mm`) or qualify an active drop-in varactor with lower `R_S` (`~1.5–2.0 Ω`, also resolving `SMV2202-040LF`'s discontinued status).
3. **Check worst-case `+18% C_J` + `C_block` upper corner at `15 V`:** If worst-case high-capacitance corners fall slightly below `2.80 GHz` at `15 V`, trim `outer_side_x` by `~0.3–0.4 mm` (`~3%`) in HFSS to add extra high-end margin.
4. **Full 3-port passive Touchstone export & `4.34 GHz` check:** HFSS solves all 3 ports automatically (yielding strictly passive `.s3p` files). Note the out-of-band spurious dip near `4.34 GHz` (`|S21| ≈ −6 dB`); verify off-board DC filtering if strong C-band signals exist.
"""
    guide_path.write_text(guide)

    return {
        "name": "split-ring-resonator",
        "dxf": dxf_path,
        "script": script_path,
        "guide": guide_path,
        "board_bounds_mm": board_bounds_mm,
        "copper_islands": copper_islands,
        "vias_mm": vias_mm,
        "lumped_sheets_mm": lumped_sheets_mm,
        "ports_3d_mm": ports_3d_mm,
    }


def render_dxf_verification(designs: list[dict], out_png: Path) -> None:
    """Read back the actual exported DXF files with ezdxf and plot every layer to verify fidelity."""
    fig, axes = plt.subplots(1, 2, figsize=(15, 6.2), dpi=150)
    layer_styles = {
        "BOARD_OUTLINE": ("#334155", "none", 1.2, "--"),
        "TOP_COPPER": ("#b45309", "#f59e0b", 0.8, "-"),
        "LUMPED_RLC": ("#dc2626", "#ef4444", 1.0, "-"),
        "VIAS": ("#1d4ed8", "#3b82f6", 1.0, "-"),
        "PORTS_2D": ("#ca8a04", "#facc15", 2.2, "-"),
    }

    for ax, d in zip(axes, designs):
        doc = ezdxf.readfile(str(d["dxf"]))
        msp = doc.modelspace()
        counts: dict[str, int] = {}
        for ent in msp:
            layer = ent.dxf.layer
            counts[layer] = counts.get(layer, 0) + 1
            if layer not in layer_styles:
                continue
            ec, fc, lw, ls = layer_styles[layer]
            if ent.dxftype() == "LWPOLYLINE":
                pts = [(p[0], p[1]) for p in ent.get_points()]
                alpha = 0.78 if layer == "TOP_COPPER" else (0.85 if layer == "LUMPED_RLC" else 1.0)
                poly = patches.Polygon(pts, closed=True, edgecolor=ec, facecolor=fc, lw=lw, ls=ls, alpha=alpha)
                ax.add_patch(poly)
            elif ent.dxftype() == "CIRCLE":
                c = ent.dxf.center
                r = ent.dxf.radius
                circ = patches.Circle((c.x, c.y), r, edgecolor=ec, facecolor=fc, lw=lw, zorder=10)
                ax.add_patch(circ)
            elif ent.dxftype() == "LINE":
                s, e = ent.dxf.start, ent.dxf.end
                ax.plot([s.x, e.x], [s.y, e.y], color=ec, lw=lw + 1.0, zorder=12)

        bx0, by0, bx1, by1 = d["board_bounds_mm"]
        ax.set_xlim(bx0 - 3, bx1 + 3)
        ax.set_ylim(by0 - 3, by1 + 3)
        ax.set_aspect("equal")
        ax.set_xlabel("x (mm)")
        ax.set_ylabel("y (mm)")
        ax.set_title(
            f"DXF Read-Back: {d['name']}\n"
            f"Board {bx1 - bx0:.2f}×{by1 - by0:.2f} mm | "
            f"{counts.get('TOP_COPPER', 0)} copper islands, {counts.get('LUMPED_RLC', 0)} RLCs, {counts.get('VIAS', 0)} vias"
        )
        ax.grid(True, alpha=0.25)

    handles = [
        patches.Patch(facecolor="#f59e0b", edgecolor="#b45309", label="TOP_COPPER (merged islands)"),
        patches.Patch(facecolor="#ef4444", edgecolor="#dc2626", label="LUMPED_RLC sheets"),
        patches.Patch(facecolor="#3b82f6", edgecolor="#1d4ed8", label="VIAS (Ø0.30 mm drills)"),
        patches.Patch(facecolor="none", edgecolor="#334155", ls="--", label="BOARD_OUTLINE"),
        patches.Patch(facecolor="#facc15", edgecolor="#ca8a04", label="PORTS_2D"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=5, fontsize=9, frameon=True)
    plt.tight_layout(rect=(0, 0.06, 1, 1))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png)
    plt.close(fig)


def main() -> None:
    d1 = export_interdigital_notch()
    d2 = export_split_ring_resonator()
    preview = SIM_ROOT / "out" / "hfss_dxf_verification.png"
    render_dxf_verification([d1, d2], preview)
    for d in (d1, d2):
        print(
            f"[{d['name']}] islands={len(d['copper_islands'])}, vias={len(d['vias_mm'])}, "
            f"rlcs={len(d['lumped_sheets_mm'])}, ports={len(d['ports_3d_mm'])}\n"
            f"  DXF:    {d['dxf']}\n"
            f"  Script: {d['script']}\n"
            f"  Guide:  {d['guide']}"
        )
    print(f"Verification plot: {preview}")


if __name__ == "__main__":
    main()
