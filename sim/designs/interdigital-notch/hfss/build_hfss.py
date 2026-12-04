# -*- coding: utf-8 -*-
"""Ansys HFSS (AEDT) Native Construction Script: Design 1 -- Interdigital Notch Filter with Radial-Stub DC Bias (59-mil FR408)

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
oProject.InsertDesign("HFSS", "Interdigital_Notch_FR408", "DrivenModal", "")
oDesign = oProject.SetActiveDesign("Interdigital_Notch_FR408")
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

add_var("V_bias", "8.5")
add_var("Cj_var", "3.1590pF / ((1 + V_bias / 3.9440)^1.3050)")
add_var("Rs_var", "3.00ohm")
add_var("Ls_var", "0.45nH")
add_var("Cp_var", "0.075pF")
add_var("C_block", "10.00pF")
add_var("ESR_cap", "0.15ohm")
add_var("ESL_cap", "0.45nH")
add_var("R_gnd", "100kohm")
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
create_box("Substrate_FR408", -23.4250, -12.0000, 0.0, 56.2500, 47.5906, H_SUB, "Isola_FR408", "(40 130 70)", 0.4)
create_rect("Ground_Plane", -23.4250, -12.0000, 0.0, 56.2500, 47.5906, "Z", "(215 150 60)", 0.0)
create_box("AirBox", -61.4250, -50.0000, -15.0000, 132.2500, 123.5906, 54.4986, "air", "(160 210 255)", 0.92)

# --- 4. Top-Layer Copper Islands (z = 1.4986 mm, 1 oz Finite Conductivity Copper) ---
TOP_COPPER_OBJECTS = []
create_polygon_sheet("TopCopper_00", [(-1.1750, -1.6250), (-1.9250, -1.6250), (-1.9250, -1.6200), (-7.4250, -1.6200), (-23.4250, -1.6200), (-23.4250, 1.6200), (-7.4250, 1.6200), (-4.6750, 1.6200), (-4.6750, 2.1200), (-4.1750, 2.1200), (-4.1750, 1.6200), (-1.9250, 1.6200), (-1.9250, 1.6250), (-1.1750, 1.6250), (0.1750, 1.6250), (0.1750, 1.8750), (0.7250, 1.8750), (0.7250, 1.6250), (0.7250, 1.3750), (0.1750, 1.3750), (-1.1750, 1.3750), (-1.1750, 0.6250), (0.9250, 0.6250), (0.9250, 0.3750), (-1.1750, 0.3750), (-1.1750, -0.3750), (0.9250, -0.3750), (0.9250, -0.6250), (-1.1750, -0.6250), (-1.1750, -1.3750), (-0.7750, -1.3750), (-0.2250, -1.3750), (-0.2250, -1.6250), (-0.2250, -1.8750), (-0.7750, -1.8750), (-0.7750, -1.6250)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_00")
create_polygon_sheet("TopCopper_01", [(-4.0250, 2.5700), (-4.8250, 2.5700), (-4.8250, 3.3700), (-4.0250, 3.3700)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_01")
create_polygon_sheet("TopCopper_02", [(-0.9250, -1.1250), (-0.9250, -0.8750), (1.1750, -0.8750), (1.1750, -0.1250), (-0.9250, -0.1250), (-0.9250, 0.1250), (1.1750, 0.1250), (1.1750, 0.8750), (-0.9250, 0.8750), (-0.9250, 1.1250), (1.1750, 1.1250), (1.1750, 1.8750), (1.9250, 1.8750), (1.9250, 1.6200), (4.2500, 1.6200), (4.2500, 24.1200), (3.8250, 24.1200), (3.8250, 25.3200), (5.0250, 25.3200), (5.0250, 24.1200), (4.6000, 24.1200), (4.6000, 20.4386), (13.9240, 28.0906), (14.3713, 27.5248), (14.7850, 26.9339), (15.1637, 26.3200), (15.5060, 25.6851), (15.8109, 25.0314), (16.0772, 24.3610), (16.3041, 23.6764), (16.4908, 22.9796), (16.6366, 22.2732), (16.7412, 21.5596), (16.8040, 20.8410), (16.8250, 20.1200), (16.8040, 19.3990), (16.7412, 18.6804), (16.6366, 17.9668), (16.4908, 17.2604), (16.3041, 16.5636), (16.0772, 15.8790), (15.8109, 15.2086), (15.5060, 14.5549), (15.1637, 13.9200), (14.7850, 13.3061), (14.3713, 12.7152), (13.9240, 12.1494), (4.6000, 19.8014), (4.6000, 1.6200), (8.7000, 1.6200), (8.7000, -1.6200), (1.9250, -1.6200), (1.9250, -1.6250), (1.1750, -1.6250), (0.7750, -1.6250), (0.7750, -1.8750), (0.2250, -1.8750), (0.2250, -1.6250), (0.2250, -1.3750), (0.7750, -1.3750), (1.1750, -1.3750), (1.1750, -1.1250)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_02")
create_polygon_sheet("TopCopper_03", [(32.8250, -1.6200), (17.8250, -1.6200), (9.1500, -1.6200), (9.1500, 1.6200), (17.8250, 1.6200), (32.8250, 1.6200)], H_SUB, "(230 165 55)")
TOP_COPPER_OBJECTS.append("TopCopper_03")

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
create_via("Via_DC_GND", -4.4250, 2.9700, 0.3000)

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

assign_rlc("Varactor_Series", 0.7250, 1.3750, 1.1750, 1.5000, "x", "Serial", "Rs_var", "Ls_var", "Cj_var", "(220 40 40)")
assign_rlc("Varactor_Cp", 0.7250, 1.6250, 1.1750, 1.8750, "x", "Parallel", None, None, "Cp_var", "(245 150 30)")
assign_rlc("C_block_Bottom", -0.2250, -1.8750, 0.2250, -1.3750, "x", "Serial", "ESR_cap", "ESL_cap", "C_block", "(40 100 230)")
assign_rlc("C_block_Port2", 8.7000, -0.2500, 9.1500, 0.2500, "x", "Serial", "ESR_cap", "ESL_cap", "C_block", "(30 165 180)")
assign_rlc("R_gnd_100k", -4.6750, 2.1200, -4.1750, 2.5700, "y", "Parallel", "R_gnd", None, "C_par_r", "(140 70 210)")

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

assign_port("Port1_RF_In", -23.4250, -1.6200, 3.2400, 1.4986, "X", -23.4250, 0.0000)
assign_port("Port2_RF_Out", 32.8250, -1.6200, 3.2400, 1.4986, "X", 32.8250, 0.0000)
assign_port("Port3_DC_Bias", 4.4250, 24.3700, 0.7000, 1.4986, "X", 4.4250, 24.7200)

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
        "Data:=", "0.0 2.5 5.0 6.5 8.5 12.0 15.0",
        "OffsetF1:=", False,
        "Synchronize:=", 0
    ]],
    ["NAME:Sweep Operations"],
    ["NAME:Goals"],
])

oEditor.FitAll()
oDesktop.AddMessage("", "", 0, "Successfully built Interdigital_Notch_FR408 (ready to Analyze).")
