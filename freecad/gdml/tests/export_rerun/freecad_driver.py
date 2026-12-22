"""Repeated GDML exports must give the same, complete file - in one session,
across documents, and from a saved file without the GUI.

Run by test_export_rerun.py with freecadcmd (no view providers; a file
saved without the GUI has no view data, so no colours are exported).
"""

import os
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


repository_root = Path(os.environ["GDML_REPOSITORY_ROOT"])
sys.path.insert(0, str(repository_root / "freecad"))

import FreeCAD as App
import freecad

freecad.__path__.append(str(repository_root / "freecad"))

from freecad.gdml import exportGDML, importGDML
from freecad.gdml.GDMLObjects import GDMLBox, GDMLTube


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def new_gdml_document(name):
    doc = App.newDocument(name)
    importGDML.processGDML(
        doc, True,
        str(repository_root / "freecad/gdml/Resources/Default.gdml"),
        False, 1, True,
    )
    return doc, doc.getObject("worldVOL")


def add_fillet_volume(world, name, x):
    # Part::Fillet goes through AutoTessellateExporter, whose shape cache was
    # never cleared: the 2nd export wrote no <tessellated> for it
    lv = world.newObject("App::Part", name)
    box = lv.newObject("Part::Box", name + "_box")
    box.Length = box.Width = box.Height = 10
    fillet = lv.newObject("Part::Fillet", name + "_fillet")
    fillet.Base = box
    fillet.Edges = [(1, 1.0, 1.0)]
    lv.Placement.Base = App.Vector(x, 0, 0)
    return lv


def build_design(doc, world):
    lv_box = world.newObject("App::Part", "LV_Box")
    box = lv_box.newObject("Part::FeaturePython", "GDMLBox_Box")
    GDMLBox(box, 10.0, 10.0, 10.0, "mm", "G4_Pb")
    lv_box.Placement.Base = App.Vector(-30, 0, 0)

    # LV -> Cut(Base, Tool): Base and Tool are in the Part's Group too; they
    # must be read as the boolean's operands, not as three volumes
    lv_cut = world.newObject("App::Part", "LV_Cut")
    base = lv_cut.newObject("Part::FeaturePython", "GDMLBox_A")
    GDMLBox(base, 20.0, 20.0, 20.0, "mm", "G4_WATER")
    tool = lv_cut.newObject("Part::FeaturePython", "GDMLTube_B")
    GDMLTube(tool, 0.0, 4.0, 40.0, 0.0, 360.0, "deg", "mm", "G4_WATER")
    cut = lv_cut.newObject("Part::Cut", "Cut")
    cut.Base = base
    cut.Tool = tool
    lv_cut.Placement.Base = App.Vector(0, 30, 0)

    add_fillet_volume(world, "LV_Fillet", 30)

    link = world.newObject("App::Link", "LinkToBox")
    link.LinkedObject = lv_box
    link.Placement.Base = App.Vector(-30, -30, 0)
    doc.recompute()


def check_complete(path):
    """Every reference in the file points at something the file defines."""
    root = ET.parse(path).getroot()
    solids = {e.get("name") for e in root.find("solids")}
    structure = root.find("structure")
    volumes = {e.get("name") for e in structure if e.tag in ("volume", "assembly")}
    materials = {e.get("name") for e in root.find("materials")}
    for vol in structure.iter("volume"):
        ref = vol.find("solidref").get("ref")
        check(ref in solids, f"{path.name}: volume {vol.get('name')} uses "
                             f"solid {ref}, which is not in <solids>")
        mat = vol.find("materialref").get("ref")
        check(mat in materials or mat.startswith("G4_"),
              f"{path.name}: material {mat} not defined")
    for ref in structure.iter("volumeref"):
        check(ref.get("ref") in volumes,
              f"{path.name}: volumeref {ref.get('ref')} not defined")
    return root


def export(world, name):
    out = OUT / name
    written = exportGDML.exportWorld(world, out)
    check(Path(written) == out, f"exportWorld returned {written}")
    return out


OUT = Path(tempfile.mkdtemp(prefix="gdml_rerun_"))
print(f"output in {OUT}", flush=True)

doc, world = new_gdml_document("ExportRerun")
build_design(doc, world)
fillet = doc.getObjectsByLabel("LV_Fillet_fillet")[0]
check(not fillet.Shape.isNull() and fillet.Shape.isValid(), "fillet failed")

# 1. Two exports in a row are identical and complete
a = export(world, "a.gdml")
b = export(world, "b.gdml")
root = check_complete(a)
check_complete(b)
check(a.read_bytes() == b.read_bytes(), "2nd export differs from the 1st")

structure = root.find("structure")
check(any(e.tag == "volume" and e.get("name") == "LV_Cut" for e in structure),
      "LV_Cut should be one <volume> holding the boolean")
check(not any(e.tag == "assembly" and e.get("name") == "LV_Cut" for e in structure),
      "LV_Cut was exported as an assembly (Base/Tool read as volumes)")
check(root.find("solids").find("tessellated") is not None,
      "no <tessellated> for the fillet")

# 2. Another document with an identical fillet, then the first one again
doc2, world2 = new_gdml_document("ExportRerunOther")
add_fillet_volume(world2, "LV_Other", 0)
doc2.recompute()
App.setActiveDocument(doc.Name)          # export must use world2's document
c = export(world2, "c.gdml")
root_c = check_complete(c)
check(root_c.find("solids").find("tessellated") is not None,
      "document 2: fillet missing (shape cache from document 1)")
check(export(world, "a2.gdml").read_bytes() == a.read_bytes(),
      "document 1 exported after document 2 differs")
App.closeDocument(doc2.Name)

# 3. Saved file, exported the freecadcmd way, matches the in-session export
fcstd = OUT / "ExportRerun.FCStd"
doc.saveAs(str(fcstd))
App.closeDocument(doc.Name)
d = OUT / "d.gdml"
exportGDML.exportDocument(fcstd, d)
check_complete(d)
check(d.read_bytes() == a.read_bytes(),
      "export of the saved file differs from the in-session export")
check(not App.listDocuments(), "exportDocument left the document open")

# 4. an .xml export (solids + structure) of the saved file
xml = OUT / "s.xml"
exportGDML.exportDocument(fcstd, xml)
check(xml.is_file() and ET.parse(xml).getroot().find("solids") is not None,
      ".xml export")

# 5. A world with nothing in it is one volume: its own box and material (it
# used to be placed in an air box of the same name, beside an undefined
# volume "dummy")
doc3, world3 = new_gdml_document("ExportEmptyWorld")
box3 = next(o for o in world3.OutList if hasattr(o, "Proxy"))
box3.x, box3.y, box3.z = 300.0, 400.0, 500.0
box3.material = "G4_WATER"
doc3.recompute()
root3 = check_complete(export(world3, "empty.gdml"))
volumes3 = root3.findall("structure/volume")
check([v.get("name") for v in volumes3] == ["worldVOL"],
      f"empty world: volumes {[v.get('name') for v in volumes3]}")
check(volumes3[0].find("physvol") is None, "empty world: something placed in it")
check(volumes3[0].find("materialref").get("ref") == "G4_WATER",
      "empty world: not its own material")
boxes3 = root3.findall("solids/box")
check(len(boxes3) == 1 and [float(boxes3[0].get(k)) for k in "xyz"]
      == [300.0, 400.0, 500.0], "empty world: not its own box")
check(root3.find("setup/world").get("ref") == "worldVOL", "empty world: setup")
App.closeDocument(doc3.Name)

print("GDML_EXPORT_RERUN=COMPLETE", flush=True)
