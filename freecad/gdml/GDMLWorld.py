# -*- coding: utf-8 -*-
"""
The world volume of a document, its box, and the size that box needs.

Works without the GUI:

    from freecad.gdml.GDMLWorld import resetWorld
    resetWorld(FreeCAD.ActiveDocument)
"""

import FreeCAD

__title__ = "FreeCAD GDML Workbench - World volume"
__author__ = "Keith Sloan"
__url__ = ["https://github.com/KeithSloan/GDML"]

MARGIN = 1.3        # the world is this much larger than what is in it


def _type(obj):
    return getattr(getattr(obj, "Proxy", None), "Type", "") or ""


def _isGroup(obj):
    return (obj.TypeId == "App::Part"
            or obj.isDerivedFrom("App::DocumentObjectGroup"))


def findWorldVol(doc=None):
    """The App::Part that is the world: of those that are in no other, the
    first with a GDML solid of its own, or else the first.  Not just the first
    App::Part: a STEP file makes the inner ones before the outer one."""
    doc = doc or FreeCAD.ActiveDocument
    roots = [o for o in doc.Objects if o.TypeId == "App::Part"
             and not any(_isGroup(x) for x in o.InList)]
    return next((r for r in roots if worldSolid(r)), roots[0] if roots
                else None)


def _firstSolid(vol):
    return next((o for o in vol.Group
                 if not _isGroup(o) and hasattr(o, "Shape")), None)


def worldSolid(world):
    """The GDML solid of the world volume, which is the first thing in it,
    or None if it has none, as a volume from a STEP file."""
    solid = _firstSolid(world)
    return solid if solid and _type(solid).startswith("GDML") else None


def _strayBox(doc):
    """A world box in the wrong place: one that is not the first solid of the
    volume it is in, where versions before 2.2.25 put it in a STEP model."""
    for obj in doc.Objects:
        if _type(obj) == "GDMLBox" and obj.Name.startswith("GDMLBox_WorldBox"):
            vol = next((x for x in obj.InList if _isGroup(x)), None)
            if vol is not None and _firstSolid(vol) != obj:
                return obj
    return None


def giveWorldBox(doc):
    """Make sure the first thing in the world volume is its own solid: move a
    world box that is elsewhere, or make one.  Returns (world, solid)."""
    world = findWorldVol(doc)
    if world is None:
        return None, None
    solid = worldSolid(world)
    if solid is None:
        solid = _strayBox(doc)
        if solid is None:
            from .GDMLObjects import GDMLBox, ViewProvider

            solid = world.newObject("Part::FeaturePython", "GDMLBox_WorldBox")
            GDMLBox(solid, 100, 100, 100, "mm", "G4_AIR")
            if FreeCAD.GuiUp:
                ViewProvider(solid.ViewObject)
                solid.ViewObject.DisplayMode = "Wireframe"
        else:
            for vol in [x for x in solid.InList if _isGroup(x)]:
                if vol != world:
                    vol.removeObject(solid)
            if solid not in world.Group:
                world.addObject(solid)
        world.Group = [solid] + [o for o in world.Group if o != solid]
    return world, solid


def intoWorld(obj):
    """Put the outermost volume that obj is in, or obj itself, in the world
    volume, if the document has one, where it stays in the same place.  Only
    what is in the world is exported, and a STEP file is imported next to it.
    Returns what was moved, or None."""
    world = findWorldVol(obj.Document)
    if world is None or worldSolid(world) is None:
        return None
    top, inner = None, obj
    while inner is not None:
        if inner == world:
            return None
        if inner.TypeId == "App::Part":
            top = inner
        inner = next((x for x in inner.InList if _isGroup(x)), None)
    if (top is None or worldSolid(top) is not None and top != obj
            or any(x.TypeId == "App::Link" for x in top.InList)):
        return None             # a world of its own, or the source of links
    top.Placement = world.Placement.inverse() * top.Placement
    world.addObject(top)
    FreeCAD.Console.PrintMessage(
        f"{top.Label} was outside the world and is now in {world.Label}\n")
    return top


def _addBox(total, box, matrix):
    if box.isValid():
        total.add(box.transformed(matrix))


def _extent(obj, matrix, total, leaveOut):
    """Add what obj takes up to the BoundBox total."""
    from . import GDMLShared

    if obj == leaveOut:
        return
    if obj.TypeId == "App::Link":
        target = obj.LinkedObject
        if target is None:
            return
        places = [obj.Placement.Matrix]
        if getattr(obj, "ElementCount", 0):
            places = [places[0] * p.Matrix for p in obj.PlacementList]
        for place in places:
            if not obj.LinkTransform:   # in place of that of the target
                place = place * target.Placement.Matrix.inverse()
            _extent(target, matrix * place, total, leaveOut)
        return
    if _isGroup(obj):
        if obj.TypeId == "App::Part":
            matrix = matrix * obj.Placement.Matrix
        for child in obj.Group:
            _extent(child, matrix, total, leaveOut)
        return
    if getattr(obj, "exportFlag", True) is False:
        return                  # what replaces it counts
    if any(not _isGroup(x) and hasattr(x, "Shape") and
           x.TypeId not in ("App::Link", "Part::Compound")
           for x in obj.InList if getattr(x, "exportFlag", True)):
        return                  # only a part of a boolean
    if _type(obj) == "GDMLGmshTessellated":
        mul = GDMLShared.getMult(obj)     # its Shape may be empty
        box = FreeCAD.BoundBox()
        for v in obj.Proxy.vertex:
            box.add(mul * FreeCAD.Vector(v))
        _addBox(total, box, matrix * obj.Placement.Matrix)
    elif hasattr(obj, "Shape") and not obj.Shape.isNull():
        _addBox(total, obj.Shape.BoundBox, matrix)


def resetWorld(doc=None):
    """Size the box of the world so that it contains all volumes, with some
    room to spare.  Gives the world a box if it has none.  Returns the box;
    raises ValueError if it cannot be done."""
    from . import GDMLShared

    doc = doc or FreeCAD.ActiveDocument
    world, solid = giveWorldBox(doc)
    if world is None:
        raise ValueError("there is no volume (Part) in the document")
    if _type(solid) != "GDMLBox":
        raise ValueError(f"the world {world.Label} is not a box: its solid "
                         f"is {solid.Label}")
    outside = [o for o in doc.Objects if o != world and hasattr(o, "Shape")
               and not any(_isGroup(x) or hasattr(x, "Shape")
                           for x in o.InList)
               and getattr(o, "exportFlag", True) and o.Shape.Faces]
    for vol in [o for o in doc.Objects if o.TypeId == "App::Part"
                and not any(_isGroup(x) for x in o.InList)]:
        if vol != world:
            intoWorld(vol)
    total = FreeCAD.BoundBox()
    for child in world.Group:
        _extent(child, FreeCAD.Matrix(), total, solid)
    loose = ", ".join(o.Label for o in outside[:5])
    if not total.isValid():
        raise ValueError(f"there is nothing in the world {world.Label}"
                         + (f". Drag into it: {loose}" if loose else ""))
    if loose:
        FreeCAD.Console.PrintWarning(
            f"Reset World: not in {world.Label}, and not exported: {loose}\n")
    # GDML puts the box round the origin
    mul = GDMLShared.getMult(solid)
    for name, low, high in (("x", total.XMin, total.XMax),
                            ("y", total.YMin, total.YMax),
                            ("z", total.ZMin, total.ZMax)):
        setattr(solid, name, MARGIN * 2 * max(abs(low), abs(high)) / mul)
    solid.recompute()
    return solid
