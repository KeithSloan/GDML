"""Check, inside the FreeCAD GUI, that GDML export is repeatable and that the
export tree used without the GUI matches the GUI's.

Run from the FreeCAD Python console (or Macro -> Execute):

    exec(open("/path/to/GDML/freecad/gdml/tests/export_rerun/gui_compare.py").read())

With FOLDER = None it checks the world volume of the active document.  Set
FOLDER to a directory of .gdml files (e.g. the FreeCAD_GDML_Test_Collection)
to import each file into a new document, check it and close it.

For each world volume it:
  1. exports it twice with the GUI tree (claimChildren)   -> "rerun"
  2. exports it with GDML_MODEL_TREE=1 - the tree that freecadcmd and
     scripts without the GUI use                         -> "model"
  3. lists every object whose children differ between the two trees.
Files go to a temporary folder (printed); nothing in the document changes.
"""

import glob
import os
import tempfile

import FreeCAD

from freecad.gdml import exportGDML as E

FOLDER = None          # e.g. "/Users/me/Workbenches/FreeCAD_GDML_Test_Collection/..."


def _tree(world, model):
    if model:
        os.environ["GDML_MODEL_TREE"] = "1"
    try:
        E.buildDocTree(world)
        return {o: [c for c in kids] for o, kids in E.childObjects.items()}
    finally:
        os.environ.pop("GDML_MODEL_TREE", None)


def treeDifferences(world):
    gui = _tree(world, False)
    model = _tree(world, True)
    out = []
    for obj in list(gui) + [o for o in model if o not in gui]:
        g = [c.Label for c in gui.get(obj, [])]
        m = [c.Label for c in model.get(obj, [])]
        if g != m:
            out.append(f"    {obj.Label} ({obj.TypeId}): GUI {g} / model {m}")
    return out


def checkWorld(world, outDir):
    os.makedirs(outDir, exist_ok=True)
    first = E.exportWorld(world, os.path.join(outDir, "gui1.gdml"))
    second = E.exportWorld(world, os.path.join(outDir, "gui2.gdml"))
    os.environ["GDML_MODEL_TREE"] = "1"
    try:
        model = E.exportWorld(world, os.path.join(outDir, "model.gdml"))
    finally:
        os.environ.pop("GDML_MODEL_TREE", None)
    with open(first, "rb") as f:
        a = f.read()
    with open(second, "rb") as f:
        b = f.read()
    with open(model, "rb") as f:
        c = f.read()
    return a == b, a == c, treeDifferences(world)


def _report(name, rerun, model, diffs):
    print(f"{name:40s} rerun {'SAME' if rerun else 'DIFFERENT'}   "
          f"model tree {'SAME' if model else 'DIFFERENT'}")
    for line in diffs:
        print(line)


def run(folder=FOLDER):
    outRoot = tempfile.mkdtemp(prefix="gdml_compare_")
    print(f"GDML export compare - files in {outRoot}")
    results = []
    if folder is None:
        doc = FreeCAD.ActiveDocument
        world = E.findWorld(doc)
        r = checkWorld(world, os.path.join(outRoot, doc.Name))
        _report(doc.Name, *r)
        results.append(r)
    else:
        from freecad.gdml import importGDML

        for path in sorted(glob.glob(os.path.join(folder, "**", "*.gdml"),
                                     recursive=True)):
            name = os.path.splitext(os.path.basename(path))[0]
            doc = FreeCAD.newDocument("cmp_" + name.replace("-", "_"))
            try:
                importGDML.processGDML(doc, True, path, False, 1, True)
                world = E.findWorld(doc)
                r = checkWorld(world, os.path.join(outRoot, name))
            except Exception as e:
                print(f"{name:40s} ERROR {e}")
                continue
            finally:
                FreeCAD.closeDocument(doc.Name)
            _report(name, *r)
            results.append(r)
    bad = sum(1 for r in results if not (r[0] and r[1]))
    print(f"{len(results)} checked, {bad} with differences")
    return results


run()
