# ***************************************************************************
# *   Copyright (c) 2026 Keith Sloan <keithsloan52@icloud.com>              *
# *                                                                         *
# *   This program is free software; you can redistribute it and/or modify  *
# *   it under the terms of the GNU Lesser General Public License (LGPL)    *
# *   as published by the Free Software Foundation; either version 2 of     *
# *   the License, or (at your option) any later version.                   *
# *   for detail see the LICENCE text file.                                 *
# ***************************************************************************
"""OpenMC export of any FreeCAD design (beta).

Separate from exportOpenMC.py, Munther Hindi's exporter, which it does not
use or change.  That one writes surfaces from each object's parameters; this
one works from the finished solids, so it takes Part, PartDesign, Assembly,
Link and GDML objects alike, and needs neither the GUI nor a GDML document.

    File > Export > "OpenMC from CAD, beta (*.xml)"

    from freecad.gdml.exportOpenMC_CAD import exportObjects, exportDocument
    exportObjects([obj, ...], "/path/model.xml")
    exportDocument("/path/design.FCStd", "/path/model.xml")

The file is a complete OpenMC model (materials, geometry, starter settings,
three slice plots): run it with "openmc model.xml", plot it with
"openmc -p model.xml".  splitFiles=True writes materials.xml, geometry.xml,
settings.xml and plots.xml to a directory instead.  See openmc/README.md.
"""

import os
import sys
import xml.etree.ElementTree as ET

import FreeCAD

from . import GDMLLog

VERSION = "0.1"


def _defaultMaterial():
    params = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/GDML")
    return params.GetString("defaultMaterial", "").strip() \
        or "G4_STAINLESS-STEEL"


def _write(root, path):
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def buildModel(objects, defaultMaterial=None, deflection=None,
               crossSections=None):
    """openmc.model.Model of the objects, not yet written."""
    from .openmc.materials import Library, nuclidesInLibrary
    from .openmc.model import Model
    from .openmc.scene import Reader

    if not objects:
        raise ValueError("nothing selected to export")
    crossSections = crossSections or os.environ.get("OPENMC_CROSS_SECTIONS")
    available = nuclidesInLibrary(crossSections) if crossSections else None
    default = defaultMaterial or _defaultMaterial()
    reader = Reader(default)
    items = [i for o in objects for i in reader.items(o)]
    library = Library(objects[0].Document, available)
    model = Model(library, deflection)
    model.build(items)
    model.guessed = sorted(reader.guessed)
    model.default = default
    return model


def exportObjects(objects, filepath, defaultMaterial=None, deflection=None,
                  crossSections=None, splitFiles=False):
    """Export the objects and everything in them.  Returns the path.

    A single GDML world volume (a Part whose first solid contains the rest)
    becomes the OpenMC world.  Anything else is put in a box of void.

    defaultMaterial  for objects without one (default: the GDML preference,
                     else G4_STAINLESS-STEEL)
    deflection       mm, for freeform solids that have to be faceted
                     (default: 0.1 % of the solid's size)
    crossSections    cross_sections.xml, to write only nuclides it has
                     (default: $OPENMC_CROSS_SECTIONS)
    """
    filepath = os.path.abspath(os.path.expanduser(str(filepath)))
    GDMLLog.start(filepath)
    recursion = sys.getrecursionlimit()
    try:
        # the region of a faceted solid is a deeply nested expression
        sys.setrecursionlimit(max(recursion, 20000))
        model = buildModel(objects, defaultMaterial, deflection,
                           crossSections)
        parts = model.parts()
        if splitFiles:
            os.makedirs(filepath, exist_ok=True)
            for name, element in parts.items():
                _write(element, os.path.join(filepath, name + ".xml"))
        else:
            root = ET.Element("model")
            root.extend(parts.values())
            _write(root, filepath)
        _report(model)
        return filepath
    except Exception as e:
        GDMLLog.error(f"OpenMC export failed: {e}")
        raise
    finally:
        sys.setrecursionlimit(recursion)
        GDMLLog.stop()


def _report(model):
    faceted = 0
    for name, _, c in model.report:
        GDMLLog.info(f"{name}: {c.method}, {len(c.surfaces)} surfaces"
                     + (f" - {c.note}" if c.note else ""))
        if c.method == "faceted":
            faceted += 1
            if c.error > 0.01:
                GDMLLog.warning(f"{name}: volume is {100 * c.error:.1f} % "
                                "out after faceting; use a smaller deflection")
    for note in sorted(set(model.library.notes)):
        GDMLLog.info(note)
    if model.guessed:
        names = ", ".join(model.guessed[:10]) + \
            (" ..." if len(model.guessed) > 10 else "")
        GDMLLog.warning(f"no material set, {model.default} used for: {names}")
    text = (f"OpenMC (CAD) export {VERSION}: {len(model.cells)} cells, "
            f"{len(model.surfaces)} surfaces, {model.universes} universes; "
            f"{len(model.report)} volumes, {faceted} of them faceted")
    GDMLLog.info(text)
    FreeCAD.Console.PrintMessage(text + "\n")


def exportDocument(docPath, filepath, objects=None, **options):
    """Open a saved document and export it: the named objects, or everything
    at the top level of the tree."""
    doc = FreeCAD.openDocument(os.path.realpath(os.path.expanduser(docPath)))
    try:
        if objects:
            chosen = [o for n in objects for o in
                      ([doc.getObject(n)] if doc.getObject(n)
                       else doc.getObjectsByLabel(n))]
        else:
            chosen = topLevel(doc)
        return exportObjects(chosen, filepath, **options)
    finally:
        FreeCAD.closeDocument(doc.Name)


def topLevel(doc):
    """Root objects, without those another object is made from."""
    from . import exportGDML
    from .openmc.scene import ingredient, withMirrored
    used = set()
    for o in doc.RootObjects:
        if not o.isDerivedFrom("App::Part"):
            used.update(exportGDML._modelChildren(o))
    return withMirrored(
        [o for o in doc.RootObjects if o not in used and not ingredient(o)
         and o.TypeId != "App::DocumentObjectGroupPython"])


def export(exportList, filepath):
    "called when FreeCAD exports a file"
    exportObjects(list(exportList), filepath)
