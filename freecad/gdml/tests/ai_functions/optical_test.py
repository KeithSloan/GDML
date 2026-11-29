"""Test of the GDMLDesign optical-property functions: addMatrix,
setMaterialProperty, makeOpticalSurface, setSkinSurface, setBorderSurface.

Run inside FreeCAD with the GUI (Python console, a macro, or the FreeCAD
MCP execute_code tool):

    import os, freecad.gdml as g; exec(open(os.path.join(os.path.dirname(g.__file__), "tests", "ai_functions", "optical_test.py")).read())

It builds a wrapped scintillation crystal with grease and a window behind
it, exports ai_functions_optical.gdml to the system temp folder, and checks
in the GDML that every material and surface <property> refers to a defined
<matrix> of the right shape (two columns for a table, one value for a
constant), that the skin and border surfaces refer to existing surfaces,
volumes and physvols, and that <property> comes first in <material>.
Prints PASS/FAIL lines.  Whether Geant4 reads the file is checked
separately (load it with G4GDMLParser).
"""
import os
import tempfile
import xml.etree.ElementTree as ET

from freecad.gdml import GDMLDesign as gd

results = []


def check(label, cond):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + label)


def raises(label, fn, exc=ValueError):
    try:
        fn()
    except exc as e:
        check(f"{label} -> {str(e)[:100]}", True)
        return
    check(f"{label} (no exception)", False)


doc = gd.newDocument("AI_Functions_Optical", worldSize=(300, 300, 300),
                     worldMaterial="G4_Galactic")

# --- materials and their optical properties ----------------------------
gd.addMaterial("LYSO_opt", "7.1 g/cm3", formula="Lu9Y1Si5O25")
gd.addMaterial("Grease", "1.06 g/cm3", formula="C2H6OSi")
rindex = gd.addMatrix("LYSO_RINDEX", [("2.0*eV", 1.82), ("3.0*eV", 1.83),
                                      ("3.5*eV", 1.84)])
check("table stored as a spreadsheet", rindex.TypeId == "Spreadsheet::Sheet")
gd.addMatrix("LYSO_ABSL", [("2.0*eV", "40*cm"), ("3.5*eV", "40*cm")])
gd.addMatrix("LYSO_EMIT", [("2.5*eV", 0.5), ("2.9*eV", 1.0), ("3.2*eV", 0.3)])
yld = gd.addMatrix("LYSO_YIELD", "27000/MeV")
check("constant stored as a GDMLmatrix", hasattr(yld, "coldim"))
gd.addMatrix("LYSO_RES", 1.0)
gd.addMatrix("LYSO_TAU", "40*ns")
for prop, m in [("RINDEX", "LYSO_RINDEX"), ("ABSLENGTH", "LYSO_ABSL"),
                ("SCINTILLATIONCOMPONENT1", "LYSO_EMIT"),
                ("SCINTILLATIONYIELD", "LYSO_YIELD"),
                ("RESOLUTIONSCALE", "LYSO_RES"),
                ("SCINTILLATIONTIMECONSTANT1", "LYSO_TAU")]:
    gd.setMaterialProperty("LYSO_opt", prop, m)
gd.addMatrix("Grease_RINDEX", [("2.0*eV", 1.46), ("3.5*eV", 1.46)])
gd.setMaterialProperty("Grease", "RINDEX", "Grease_RINDEX")

raises("constant matrix for a table property",
       lambda: gd.setMaterialProperty("LYSO_opt", "RINDEX", "LYSO_YIELD"))
raises("table matrix for a constant property",
       lambda: gd.setMaterialProperty("LYSO_opt", "SCINTILLATIONYIELD",
                                      "LYSO_RINDEX"))
raises("misspelt property suggests names",
       lambda: gd.setMaterialProperty("LYSO_opt", "RINDX", "LYSO_RINDEX"))
raises("undefined matrix",
       lambda: gd.setMaterialProperty("LYSO_opt", "RINDEX", "NoSuchMatrix"))
raises("energies must increase",
       lambda: gd.addMatrix("Bad", [("3.0*eV", 1), ("2.0*eV", 1)]))
raises("value with a space", lambda: gd.addMatrix("Bad2", "2 eV"))
raises("duplicate matrix name", lambda: gd.addMatrix("LYSO_RES", 2.0))

# --- surfaces -------------------------------------------------------------
gd.addMatrix("Teflon_R", [("2.0*eV", 0.95), ("3.5*eV", 0.95)])
teflon = gd.makeOpticalSurface("Teflon", model="unified",
                               finish="groundbackpainted", value=0.1,
                               properties={"REFLECTIVITY": "Teflon_R"})
gd.addMatrix("PC_EFF", [("2.0*eV", 0.25), ("3.5*eV", 0.25)])
gd.addMatrix("PC_R", [("2.0*eV", 0.0), ("3.5*eV", 0.0)])
pc = gd.makeOpticalSurface("Photocathode", type="dielectric_metal",
                           properties={"EFFICIENCY": "PC_EFF",
                                       "REFLECTIVITY": "PC_R"})
raises("unknown finish",
       lambda: gd.makeOpticalSurface("S2", finish="polish"))
raises("unknown model", lambda: gd.makeOpticalSurface("S3", model="unifed"))

xtal = gd.makeBox(20, 20, 50, material="LYSO_opt", name="Crystal")
gd.setSensitive(xtal, "Crystal")
gd.setSkinSurface(xtal, teflon)
check("skin surface set", gd.getVolume(xtal).SkinSurface == "Teflon")
grease = gd.makeBox(20, 20, 0.1, material="Grease", name="Coupling",
                    position=(0, 0, 25.05))
window = gd.makeBox(20, 20, 2, material="G4_GLASS_PLATE", name="Window",
                    position=(0, 0, 26.1))
border = gd.setBorderSurface("GreaseToWindow", pc, grease, window)
check("border surface links the placements",
      border.PV1 is gd.getVolume(grease) and border.PV2 is gd.getVolume(window))
raises("unknown surface", lambda: gd.setSkinSurface(grease, "NoSuch"))
raises("border surface needs two placements",
       lambda: gd.setBorderSurface("Same", pc, grease, grease))

# --- export and check the GDML ----------------------------------------------
path = gd.exportGDML(os.path.join(tempfile.gettempdir(),
                                  "ai_functions_optical.gdml"))
root = ET.parse(path).getroot()
matrices = {m.get("name"): m for m in root.iter("matrix")}
check("all 10 matrices exported", len(matrices) == 10)


def shape(m):
    cols = int(m.get("coldim"))
    n = len(m.get("values").split())
    return cols, n // cols, n % cols


def check_ref(owner, prop, table):
    ref = prop.get("ref")
    if ref not in matrices:
        check(f"{owner} {prop.get('name')} -> {ref} defined", False)
        return
    cols, rows, rem = shape(matrices[ref])
    ok = rem == 0 and ((cols == 2 and rows >= 2) if table else (cols, rows) == (1, 1))
    check(f"{owner} {prop.get('name')} -> {ref} ({cols} x {rows})", ok)


constants = {"SCINTILLATIONYIELD", "RESOLUTIONSCALE", "SCINTILLATIONTIMECONSTANT1"}
mats = {m.get("name"): m for m in root.iter("material")}
for name, n in (("LYSO_opt", 6), ("Grease", 1)):
    m = mats.get(name)
    check(f"material {name} exported", m is not None)
    if m is None:
        continue
    props = m.findall("property")
    check(f"{name} has {n} properties", len(props) == n)
    check(f"{name}: <property> first", [c.tag for c in m][0] == "property")
    for p in props:
        check_ref(name, p, p.get("name") not in constants)
surfaces = {s.get("name"): s for s in root.iter("opticalsurface")}
check("two optical surfaces", set(surfaces) == {"Teflon", "Photocathode"})
check("Teflon attributes",
      surfaces["Teflon"].attrib == {"name": "Teflon", "model": "unified",
                                    "finish": "groundbackpainted",
                                    "type": "dielectric_dielectric",
                                    "value": "0.1"})
for s in surfaces.values():
    for p in s.findall("property"):
        check_ref("surface " + s.get("name"), p, True)
vols = {v.get("name") for v in root.iter("volume")}
pvs = {p.get("name") for p in root.iter("physvol")}
skins = list(root.iter("skinsurface"))
check("one skin surface on Crystal",
      len(skins) == 1 and skins[0].get("surfaceproperty") == "Teflon"
      and skins[0].find("volumeref").get("ref") == "Crystal" and "Crystal" in vols)
borders = list(root.iter("bordersurface"))
check("one border surface", len(borders) == 1)
if borders:
    refs = [r.get("ref") for r in borders[0].findall("physvolref")]
    check("border surface physvols exist", len(refs) == 2 and set(refs) <= pvs)
    check("border surface is Photocathode",
          borders[0].get("surfaceproperty") == "Photocathode")

print(f"\n{results.count(True)} passed, {results.count(False)} failed")
print(f"GDML written to {path}")
