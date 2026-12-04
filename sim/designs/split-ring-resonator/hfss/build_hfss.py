# -*- coding: utf-8 -*-
"""Ansys HFSS (AEDT) Native Construction Script: Design 2 -- 3-Stage Single-Sided Double-Split SRR with Butterfly Bias Choke (59-mil FR408)

Generated directly from sim/export_hfss.py (exact openEMS geometry).
How to run:
  1. Open Ansys Electronics Desktop (HFSS).
  2. Click Tools -> Run Script... and select this file.
  3. Wait ~5-15 s for 3D geometry, materials, ports, RLCs, and sweeps to build.
  4. Right-click Optimetrics -> ParametricSetup1 -> Analyze (or Setup1 -> Analyze).
"""

import ScriptEnv

ScriptEnv.Initialize("Ansoft.ElectronicsDesktop")
oDesktop.RestoreWindow()
oProject = oDesktop.NewProject()
oProject.InsertDesign("HFSS", "SRR_3Stage_FR408", "DrivenModal", "")
oDesign = oProject.SetActiveDesign("SRR_3Stage_FR408")
oEditor = oDesign.SetActiveEditor("3D Modeler")
oBoundary = oDesign.GetModule("BoundarySetup")
oAnalysis = oDesign.GetModule("AnalysisSetup")
oOpti = oDesign.GetModule("Optimetrics")
oDefMgr = oProject.GetDefinitionManager()

# --- 1. Custom Material: Isola FR408 (er = 3.68, tanD = 0.0110) ---
if not oDefMgr.DoesMaterialExist("Isola_FR408"):
    oDefMgr.AddMaterial([
        "NAME:Isola_FR408",
        "CoordinateSystemType:=", "Cartesian",
        "BulkOrSurfaceType:=", 1,
        "permittivity:=", "3.6800",
        "dielectric_loss_tangent:=", "0.01100",
    ])

# --- 2. Parameterized Design Variables (Skyworks SMV2202-040LF, 0-15 V) ---
def add_var(name, value):
    oDesign.ChangeProperty([
        "NAME:AllTabs",
        [
            "NAME:LocalVariableTab",
            ["NAME:PropServers", "LocalVariables"],
            ["NAME:NewProps", [
                "NAME:" + name,
                "PropType:=", "VariableProp",
                "UserDef:=", True,
                "Value:=", value
            ]]
        ]
    ])

add_var("V_bias", "8.0")
add_var("V_s0", "V_bias")
add_var("V_s1", "V_bias")
add_var("V_s2", "V_bias")
add_var("Cj_s0", "3.1590pF / ((1 + V_s0 / 3.9440)^1.3050)")
add_var("Cj_s1", "3.1590pF / ((1 + V_s1 / 3.9440)^1.3050)")
add_var("Cj_s2", "3.1590pF / ((1 + V_s2 / 3.9440)^1.3050)")
add_var("Rs_var", "3.00ohm")
add_var("Ls_var", "0.45nH")
add_var("Cp_var", "0.075pF")
add_var("C_block", "0.56pF")
add_var("C_dec", "10.00pF")
add_var("ESR_cap", "0.15ohm")
add_var("ESL_cap", "0.45nH")
add_var("R_bias", "100kohm")
add_var("C_par_r", "0.04pF")

# --- Helper Geometry Builders (units = mm) ---
H_SUB = 1.4986

def create_box(name, x0, y0, z0, dx, dy, dz, material, color, transp=0.0):
    oEditor.CreateBox(
        [
            "NAME:BoxParameters",
            "XPosition:=", "%.4fmm" % x0,
            "YPosition:=", "%.4fmm" % y0,
            "ZPosition:=", "%.4fmm" % z0,
            "XSize:=", "%.4fmm" % dx,
            "YSize:=", "%.4fmm" % dy,
            "ZSize:=", "%.4fmm" % dz,
        ],
        [
            "NAME:Attributes",
            "Name:=", name,
            "Flags:=", "",
            "Color:=", color,
            "Transparency:=", transp,
            "PartCoordinateSystem:=", "Global",
            "MaterialValue:=", '"' + material + '"',
            "SolveInside:=", (material != "copper"),
        ]
    )

def create_rect(name, x0, y0, z0, w, h, plane, color, transp=0.0):
    oEditor.CreateRectangle(
        [
            "NAME:RectangleParameters",
            "IsCovered:=", True,
            "XStart:=", "%.4fmm" % x0,
            "YStart:=", "%.4fmm" % y0,
            "ZStart:=", "%.4fmm" % z0,
            "Width:=", "%.4fmm" % w,
            "Height:=", "%.4fmm" % h,
            "WhichAxis:=", plane,
        ],
        [
            "NAME:Attributes",
            "Name:=", name,
            "Flags:=", "",
            "Color:=", color,
            "Transparency:=", transp,
            "PartCoordinateSystem:=", "Global",
            "MaterialValue:=", '"vacuum"',
            "SolveInside:=", True,
        ]
    )

def create_polygon_sheet(name, pts_xy, z_mm, color):
    # Closed covered 2D sheet at z = z_mm
    closed_pts = list(pts_xy) + [pts_xy[0]]
    pl_points = ["NAME:PolylinePoints"]
    for (px, py) in closed_pts:
        pl_points.append(["NAME:PLPoint", "X:=", "%.4fmm" % px, "Y:=", "%.4fmm" % py, "Z:=", "%.4fmm" % z_mm])
    pl_segs = ["NAME:PolylineSegments"]
    for i in range(len(closed_pts) - 1):
        pl_segs.append(["NAME:PLSegment", "SegmentType:=", "Line", "StartIndex:=", i, "NoOfPoints:=", 2])
    oEditor.CreatePolyline(
        [
            "NAME:PolylineParameters",
            "IsPolylineCovered:=", True,
            "IsPolylineClosed:=", True,
            pl_points,
            pl_segs,
            ["NAME:PolylineXSection", "XSectionType:=", "None", "XSectionOrient:=", "Auto", "XSectionWidth:=", "0mm", "XSectionTopWidth:=", "0mm", "XSectionHeight:=", "0mm", "XSectionNumSegments:=", "0", "XSectionBendType:=", "Corner"],
        ],
        [
            "NAME:Attributes",
            "Name:=", name,
            "Flags:=", "",
            "Color:=", color,
            "Transparency:=", 0.0,
            "PartCoordinateSystem:=", "Global",
            "MaterialValue:=", '"vacuum"',
            "SolveInside:=", True,
        ]
    )

def create_via(name, cx, cy, diam_mm):
    oEditor.CreateCylinder(
        [
            "NAME:CylinderParameters",
            "XCenter:=", "%.4fmm" % cx,
            "YCenter:=", "%.4fmm" % cy,
            "ZCenter:=", "0mm",
            "Radius:=", "%.4fmm" % (0.5 * diam_mm),
            "Height:=", "%.4fmm" % H_SUB,
            "WhichAxis:=", "Z",
            "NumSides:=", "0",
        ],
        [
            "NAME:Attributes",
            "Name:=", name,
            "Flags:=", "",
            "Color:=", "(200 130 50)",
            "Transparency:=", 0.0,
            "PartCoordinateSystem:=", "Global",
            "MaterialValue:=", '"copper"',
            "SolveInside:=", False,
        ]
    )

# --- 3. Substrate, Ground Plane, and Airbox (>= lambda0/4 at 2.0 GHz) ---
create_box("Substrate_FR408", -45.0000, -11.6200, 0.0, 89.4000, 51.6200, H_SUB, "Isola_FR408", "(40 130 70)", 0.4)
create_rect("Ground_Plane", -45.0000, -11.6200, 0.0, 89.4000, 51.6200, "Z", "(215 150 60)", 0.0)
create_box("AirBox", -83.0000, -49.6200, -15.0000, 165.4000, 127.6200, 54.4986, "air", "(160 210 255)", 0.92)

# --- 4. Top-Layer Copper Islands (z = 1.4986 mm, 1 oz Finite Conductivity Copper) ---
TOP_COPPER_OBJECTS = []
create_polygon_sheet("TopCopper_00", [(-25.0000, 3.6000), (-25.0000, 4.6000), (-24.0000, 4.6000), (-24.0000, 3.6000)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_00")
create_polygon_sheet("TopCopper_01", [(-23.1000, 1.8000), (-23.1000, 2.8000), (-23.1000, 3.9000), (-23.6000, 3.9000), (-23.6000, 4.3000), (-23.1000, 4.3000), (-23.1000, 6.4000), (-22.1000, 6.4000), (-17.7000, 6.4000), (-17.7000, 5.4000), (-22.1000, 5.4000), (-22.1000, 2.8000), (-17.7000, 2.8000), (-17.7000, 1.8000)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_01")
create_polygon_sheet("TopCopper_02", [(-17.3000, 1.8000), (-17.3000, 2.8000), (-12.9000, 2.8000), (-12.9000, 5.4000), (-17.3000, 5.4000), (-17.3000, 6.4000), (-12.9000, 6.4000), (-11.9000, 6.4000), (-11.9000, 4.3000), (-11.4000, 4.3000), (-11.4000, 3.9000), (-11.9000, 3.9000), (-11.9000, 2.8000), (-11.9000, 1.8000)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_02")
create_polygon_sheet("TopCopper_03", [(-11.2000, 12.1000), (-11.2000, 12.9000), (-10.4000, 12.9000), (-10.4000, 12.1000)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_03")
create_polygon_sheet("TopCopper_04", [(-7.5000, 4.6000), (-6.5000, 4.6000), (-6.5000, 3.6000), (-7.5000, 3.6000)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_04")
create_polygon_sheet("TopCopper_05", [(-5.6000, 1.8000), (-5.6000, 2.8000), (-5.6000, 3.9000), (-6.1000, 3.9000), (-6.1000, 4.3000), (-5.6000, 4.3000), (-5.6000, 6.4000), (-4.6000, 6.4000), (-0.2000, 6.4000), (-0.2000, 5.4000), (-4.6000, 5.4000), (-4.6000, 2.8000), (-0.2000, 2.8000), (-0.2000, 1.8000)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_05")
create_polygon_sheet("TopCopper_06", [(-45.0000, -1.6200), (-45.0000, 1.6200), (44.4000, 1.6200), (44.4000, -1.6200)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_06")
create_polygon_sheet("TopCopper_07", [(-11.0000, 3.9000), (-11.0000, 11.3000), (-11.0000, 11.7000), (-10.6000, 11.7000), (-0.2000, 11.7000), (-0.2000, 21.3845), (-10.7387, 15.3000), (-11.1212, 16.0156), (-11.4561, 16.7547), (-11.7419, 17.5142), (-11.9775, 18.2906), (-12.1617, 19.0809), (-12.2939, 19.8815), (-12.3735, 20.6890), (-12.4000, 21.5000), (-12.3735, 22.3110), (-12.2939, 23.1185), (-12.1617, 23.9191), (-11.9775, 24.7094), (-11.7419, 25.4858), (-11.4561, 26.2453), (-11.1212, 26.9844), (-10.7387, 27.7000), (-0.2000, 21.6155), (-0.2000, 25.0000), (-1.6200, 25.0000), (-1.6200, 40.0000), (1.6200, 40.0000), (1.6200, 25.0000), (0.2000, 25.0000), (0.2000, 21.6155), (10.7387, 27.7000), (11.1212, 26.9844), (11.4561, 26.2453), (11.7419, 25.4858), (11.9775, 24.7094), (12.1617, 23.9191), (12.2939, 23.1185), (12.3735, 22.3110), (12.4000, 21.5000), (12.3735, 20.6890), (12.2939, 19.8815), (12.1617, 19.0809), (11.9775, 18.2906), (11.7419, 17.5142), (11.4561, 16.7547), (11.1212, 16.0156), (10.7387, 15.3000), (0.2000, 21.3845), (0.2000, 11.7000), (6.5000, 11.7000), (6.9000, 11.7000), (24.0000, 11.7000), (24.4000, 11.7000), (24.4000, 11.3000), (24.4000, 3.9000), (24.0000, 3.9000), (24.0000, 11.3000), (6.9000, 11.3000), (6.9000, 3.9000), (6.5000, 3.9000), (6.5000, 11.3000), (-10.6000, 11.3000), (-10.6000, 3.9000)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_07")
create_polygon_sheet("TopCopper_08", [(0.2000, 5.4000), (0.2000, 6.4000), (4.6000, 6.4000), (5.6000, 6.4000), (5.6000, 4.3000), (6.1000, 4.3000), (6.1000, 3.9000), (5.6000, 3.9000), (5.6000, 2.8000), (5.6000, 1.8000), (0.2000, 1.8000), (0.2000, 2.8000), (4.6000, 2.8000), (4.6000, 5.4000)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_08")
create_polygon_sheet("TopCopper_09", [(6.3000, 12.1000), (6.3000, 12.9000), (7.1000, 12.9000), (7.1000, 12.1000)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_09")
create_polygon_sheet("TopCopper_10", [(10.0000, 3.6000), (10.0000, 4.6000), (11.0000, 4.6000), (11.0000, 3.6000)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_10")
create_polygon_sheet("TopCopper_11", [(11.9000, 1.8000), (11.9000, 2.8000), (11.9000, 3.9000), (11.4000, 3.9000), (11.4000, 4.3000), (11.9000, 4.3000), (11.9000, 6.4000), (12.9000, 6.4000), (17.3000, 6.4000), (17.3000, 5.4000), (12.9000, 5.4000), (12.9000, 2.8000), (17.3000, 2.8000), (17.3000, 1.8000)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_11")
create_polygon_sheet("TopCopper_12", [(17.7000, 2.8000), (22.1000, 2.8000), (22.1000, 5.4000), (17.7000, 5.4000), (17.7000, 6.4000), (22.1000, 6.4000), (23.1000, 6.4000), (23.1000, 4.3000), (23.6000, 4.3000), (23.6000, 3.9000), (23.1000, 3.9000), (23.1000, 2.8000), (23.1000, 1.8000), (17.7000, 1.8000)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_12")
create_polygon_sheet("TopCopper_13", [(23.8000, 12.9000), (24.6000, 12.9000), (24.6000, 12.1000), (23.8000, 12.1000)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_13")

# Assign Finite Conductivity (1 oz = 35 um copper) to ground and all top copper
oBoundary.AssignFiniteCond([
    "NAME:Copper_1oz",
    "Objects:=", ["Ground_Plane"] + TOP_COPPER_OBJECTS,
    "UseMaterial:=", True,
    "Material:=", "copper",
    "Roughness:=", "0.5um",
    "UseThickness:=", True,
    "Thickness:=", "35um",
    "InfGroundPlane:=", False,
])

# Assign Radiation boundary to AirBox
oBoundary.AssignRadiation([
    "NAME:Rad1",
    "Objects:=", ["AirBox"],
    "IsFssReference:=", False,
    "IsForPML:=", False,
])

# --- 5. Plated Copper Ground Vias (0.30 mm drill, z = 0 -> 1.4986 mm) ---
create_via("Via_Rgnd_S0", -24.5000, 4.1000, 0.3000)
create_via("Via_Cdec_S0", -10.8000, 12.5000, 0.3000)
create_via("Via_Rgnd_S1", -7.0000, 4.1000, 0.3000)
create_via("Via_Cdec_S1", 6.7000, 12.5000, 0.3000)
create_via("Via_Rgnd_S2", 10.5000, 4.1000, 0.3000)
create_via("Via_Cdec_S2", 24.2000, 12.5000, 0.3000)

# --- 6. Lumped RLC Component Sheets (Series/Parallel SPICE Models) ---
def assign_rlc(name, x0, y0, x1, y1, axis, rlc_type, r_expr, l_expr, c_expr, color):
    create_rect(name, x0, y0, H_SUB, x1 - x0, y1 - y0, "Z", color, 0.25)
    if axis == "x":
        p_start = ["%.4fmm" % x0, "%.4fmm" % (0.5 * (y0 + y1)), "%.4fmm" % H_SUB]
        p_end   = ["%.4fmm" % x1, "%.4fmm" % (0.5 * (y0 + y1)), "%.4fmm" % H_SUB]
    else:
        p_start = ["%.4fmm" % (0.5 * (x0 + x1)), "%.4fmm" % y0, "%.4fmm" % H_SUB]
        p_end   = ["%.4fmm" % (0.5 * (x0 + x1)), "%.4fmm" % y1, "%.4fmm" % H_SUB]
    args = [
        "NAME:" + name + "_RLC",
        "Objects:=", [name],
        ["NAME:CurrentLine", "Start:=", p_start, "End:=", p_end],
        "RLC Type:=", rlc_type,
        "UseResist:=", (r_expr is not None),
    ]
    if r_expr is not None:
        args.extend(["Resistance:=", r_expr])
    args.extend(["UseInduct:=", (l_expr is not None)])
    if l_expr is not None:
        args.extend(["Inductance:=", l_expr])
    args.extend(["UseCap:=", (c_expr is not None)])
    if c_expr is not None:
        args.extend(["Capacitance:=", c_expr])
    oBoundary.AssignLumpedRLC(args)

assign_rlc("Varactor_S0_Series", -17.7000, 5.4000, -17.3000, 5.8000, "x", "Serial", "Rs_var", "Ls_var", "Cj_s0", "(220 40 40)")
assign_rlc("Varactor_S0_Cp", -17.7000, 6.0000, -17.3000, 6.4000, "x", "Parallel", None, None, "Cp_var", "(245 150 30)")
assign_rlc("Varactor_S1_Series", -0.2000, 5.4000, 0.2000, 5.8000, "x", "Serial", "Rs_var", "Ls_var", "Cj_s1", "(220 40 40)")
assign_rlc("Varactor_S1_Cp", -0.2000, 6.0000, 0.2000, 6.4000, "x", "Parallel", None, None, "Cp_var", "(245 150 30)")
assign_rlc("Varactor_S2_Series", 17.3000, 5.4000, 17.7000, 5.8000, "x", "Serial", "Rs_var", "Ls_var", "Cj_s2", "(220 40 40)")
assign_rlc("Varactor_S2_Cp", 17.3000, 6.0000, 17.7000, 6.4000, "x", "Parallel", None, None, "Cp_var", "(245 150 30)")
assign_rlc("C_block_S0", -17.7000, 1.8000, -17.3000, 2.8000, "x", "Serial", "ESR_cap", "ESL_cap", "C_block", "(40 100 230)")
assign_rlc("C_block_S1", -0.2000, 1.8000, 0.2000, 2.8000, "x", "Serial", "ESR_cap", "ESL_cap", "C_block", "(40 100 230)")
assign_rlc("C_block_S2", 17.3000, 1.8000, 17.7000, 2.8000, "x", "Serial", "ESR_cap", "ESL_cap", "C_block", "(40 100 230)")
assign_rlc("R_gnd_S0", -24.0000, 3.9000, -23.6000, 4.3000, "x", "Parallel", "R_bias", None, "C_par_r", "(140 70 210)")
assign_rlc("R_gnd_S1", -6.5000, 3.9000, -6.1000, 4.3000, "x", "Parallel", "R_bias", None, "C_par_r", "(140 70 210)")
assign_rlc("R_gnd_S2", 11.0000, 3.9000, 11.4000, 4.3000, "x", "Parallel", "R_bias", None, "C_par_r", "(140 70 210)")
assign_rlc("R_bias_S0", -11.4000, 3.9000, -11.0000, 4.3000, "x", "Parallel", "R_bias", None, "C_par_r", "(175 60 190)")
assign_rlc("R_bias_S1", 6.1000, 3.9000, 6.5000, 4.3000, "x", "Parallel", "R_bias", None, "C_par_r", "(175 60 190)")
assign_rlc("R_bias_S2", 23.6000, 3.9000, 24.0000, 4.3000, "x", "Parallel", "R_bias", None, "C_par_r", "(175 60 190)")
assign_rlc("C_dec_S0", -11.0000, 11.7000, -10.6000, 12.1000, "y", "Serial", "ESR_cap", "ESL_cap", "C_dec", "(30 165 180)")
assign_rlc("C_dec_S1", 6.5000, 11.7000, 6.9000, 12.1000, "y", "Serial", "ESR_cap", "ESL_cap", "C_dec", "(30 165 180)")
assign_rlc("C_dec_S2", 24.0000, 11.7000, 24.4000, 12.1000, "y", "Serial", "ESR_cap", "ESL_cap", "C_dec", "(30 165 180)")

# --- 7. Lumped Ports (50 Ohm, Ground -> Top Copper Integration Lines) ---
def assign_port(name, x0, y0, w, h, plane, int_x, int_y):
    create_rect(name + "_Sheet", x0, y0, 0.0, w, h, plane, "(255 215 0)", 0.35)
    oBoundary.AssignLumpedPort([
        "NAME:" + name,
        "Objects:=", [name + "_Sheet"],
        "DoDeembed:=", False,
        "RenormalizeAllTerminals:=", True,
        ["NAME:Modes", [
            "NAME:Mode1",
            "ModeNum:=", 1,
            "UseIntLine:=", True,
            ["NAME:IntLine", "Coordinate System:=", "Global",
             "Start:=", ["%.4fmm" % int_x, "%.4fmm" % int_y, "0mm"],
             "End:=", ["%.4fmm" % int_x, "%.4fmm" % int_y, "%.4fmm" % H_SUB]],
            "AlignmentGroup:=", 0,
            "CharImp:=", "Zpi",
            "RenormImp:=", "50ohm"
        ]],
        "ShowReporterFilter:=", False,
        "ReporterFilter:=", [True],
        "Impedance:=", "50ohm",
    ])

assign_port("Port1_RF_In", -45.0000, -1.6200, 3.2400, 1.4986, "X", -45.0000, 0.0000)
assign_port("Port2_RF_Out", 44.4000, -1.6200, 3.2400, 1.4986, "X", 44.4000, 0.0000)
assign_port("Port3_DC_Bias", -1.6200, 40.0000, 1.4986, 3.2400, "Y", 0.0000, 40.0000)

# --- 8. Driven Modal Setup (2.5 GHz, MaxDeltaS=0.01) & 1-5 GHz Sweep ---
oAnalysis.InsertSetup("HfssDriven", [
    "NAME:Setup1",
    "SolveType:=", "Single",
    "Frequency:=", "2.5GHz",
    "MaxDeltaS:=", 0.01,
    "MaximumPasses:=", 20,
    "MinimumPasses:=", 3,
    "MinimumConvergedPasses:=", 2,
    "PercentRefinement:=", 30,
    "BasisOrder:=", 1,
])
oAnalysis.InsertFrequencySweep("Setup1", [
    "NAME:Sweep_1_5GHz",
    "IsEnabled:=", True,
    "RangeType:=", "LinearStep",
    "RangeStart:=", "1.0GHz",
    "RangeEnd:=", "5.0GHz",
    "RangeStep:=", "0.005GHz",
    "Type:=", "Interpolating",
    "SaveFields:=", False,
    "ExtrapToDC:=", False,
])

# --- 9. Parametric V_bias Sweep (0-15 V) ---
oOpti.InsertSetup("OptiParametric", [
    "NAME:ParametricSetup1",
    "IsEnabled:=", True,
    ["NAME:ProdOptiSetupDataV2", "SaveFields:=", False, "CopyMesh:=", True, "SolveWithCopiedMeshOnly:=", False],
    ["NAME:StartingPoint"],
    "Sim. Setups:=", ["Setup1"],
    ["NAME:Sweeps", [
        "NAME:SweepDefinition",
        "Variable:=", "V_bias",
        "Data:=", "0.0 2.2 5.0 8.0 12.0 15.0",
        "OffsetF1:=", False,
        "Synchronize:=", 0
    ]],
    ["NAME:Sweep Operations"],
    ["NAME:Goals"],
])

oEditor.FitAll()
oDesktop.AddMessage("", "", 0, "Successfully built SRR_3Stage_FR408 (ready to Analyze).")
