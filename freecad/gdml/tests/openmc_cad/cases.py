"""Designs for testing the OpenMC CAD exporter, built from scratch.

Each function makes a new document and returns the objects to export.
"""

import math

import FreeCAD
import Part
from FreeCAD import Placement, Rotation, Vector


def _doc(name):
    return FreeCAD.newDocument(name)


def _add(doc, kind, name, place=None, parent=None, **props):
    o = doc.addObject(kind, name)
    for k, v in props.items():
        setattr(o, k, v)
    if place is not None:
        o.Placement = place
    if parent is not None:
        parent.addObject(o)
    return o


def _at(x, y, z, axis=(0, 0, 1), angle=0):
    return Placement(Vector(x, y, z), Rotation(Vector(*axis), angle))


def part_primitives():
    doc = _doc("part_primitives")
    out = [
        _add(doc, "Part::Box", "Box", _at(0, 0, 0), Length=10, Width=20,
             Height=5),
        _add(doc, "Part::Cylinder", "Cylinder", _at(30, 0, 0, (1, 2, 3), 40),
             Radius=5, Height=20),
        _add(doc, "Part::Cylinder", "CylinderSegment", _at(60, 0, 0),
             Radius=5, Height=20, Angle=230),
        _add(doc, "Part::Cone", "Cone", _at(90, 0, 0, (0, 1, 0), 90),
             Radius1=6, Radius2=0, Height=15),
        _add(doc, "Part::Cone", "Frustum", _at(130, 0, 0, (1, 1, 1), 77),
             Radius1=6, Radius2=2, Height=15, Angle=250),
        _add(doc, "Part::Sphere", "Sphere", _at(160, 0, 0), Radius=7),
        _add(doc, "Part::Sphere", "SphereSegment",
             _at(190, 0, 0, (1, 0, 0), 30),
             Radius=7, Angle1=-20, Angle2=50, Angle3=200),
        _add(doc, "Part::Torus", "Torus", _at(0, 50, 0), Radius1=8,
             Radius2=2),
        _add(doc, "Part::Torus", "TiltedTorus", _at(40, 50, 0, (1, 1, 0), 35),
             Radius1=8, Radius2=2),
        _add(doc, "Part::Ellipsoid", "Ellipsoid", _at(70, 50, 0, (0, 1, 1), 50),
             Radius1=4, Radius2=8, Radius3=6),
        _add(doc, "Part::Wedge", "Wedge", _at(100, 45, 0)),
        _add(doc, "Part::Prism", "Prism", _at(130, 50, 0), Polygon=6,
             Circumradius=6, Height=12),
    ]
    doc.recompute()
    return out


def part_booleans():
    doc = _doc("part_booleans")
    box = _add(doc, "Part::Box", "Block", Length=40, Width=30, Height=10)
    hole = _add(doc, "Part::Cylinder", "Hole", _at(12, 15, -1), Radius=6,
                Height=12)
    cut = _add(doc, "Part::Cut", "Plate", _at(0, 0, 0, (1, 1, 0), 25),
               Base=box, Tool=hole)
    a = _add(doc, "Part::Cylinder", "TubeA", _at(70, 0, 0, (0, 1, 0), 90),
             Radius=5, Height=40)
    b = _add(doc, "Part::Cylinder", "TubeB", _at(90, -20, 0, (1, 0, 0), -90),
             Radius=5, Height=40)
    fuse = _add(doc, "Part::MultiFuse", "Cross", Shapes=[a, b])
    c = _add(doc, "Part::Box", "Cube", _at(-60, 0, 0), Length=20, Width=20,
             Height=20)
    s = _add(doc, "Part::Sphere", "Ball", _at(-50, 10, 10), Radius=12.5)
    common = _add(doc, "Part::Common", "Die", Base=c, Tool=s)
    doc.recompute()
    return [cut, fuse, common]


def part_rounded():
    doc = _doc("part_rounded")
    out = []
    box = Part.makeBox(30, 20, 10)
    out.append(_add(doc, "Part::Feature", "Rounded",
                    Shape=box.makeFillet(2, box.Edges)))
    out.append(_add(doc, "Part::Feature", "Chamfered", _at(50, 0, 0),
                    Shape=box.makeChamfer(2, box.Edges)))
    can = Part.makeCylinder(8, 20)
    rims = [e for e in can.Edges if e.isClosed()]
    out.append(_add(doc, "Part::Feature", "Can", _at(100, 0, 0),
                    Shape=can.makeFillet(1.5, rims)))
    step = Part.makeCylinder(10, 5).fuse(
        Part.makeCylinder(5, 10, Vector(0, 0, 5))).removeSplitter()
    inner = [e for e in step.Edges if e.isClosed() and abs(e.Length
             - 2 * math.pi * 5) < 1e-6 and abs(e.CenterOfMass.z - 5) < 1e-6]
    out.append(_add(doc, "Part::Feature", "Boss", _at(130, 0, 0),
                    Shape=step.makeFillet(1, inner)))
    return out


def part_freeform():
    """Faces that are not quadrics: these have to be faceted."""
    doc = _doc("part_freeform")
    wires = []
    for z, r in ((0, 10), (10, 6), (20, 9)):
        wires.append(Part.Wire(Part.makeCircle(r, Vector(0, 0, z))))
    vase = Part.makeLoft(wires, True)
    twist = Part.makeLoft([
        Part.makePolygon([Vector(5 * math.cos(a + t), 5 * math.sin(a + t), z)
                          for a in (0, math.pi / 2, math.pi, 3 * math.pi / 2,
                                    2 * math.pi)])
        for t, z in ((0, 0), (0.6, 15))], True)
    return [_add(doc, "Part::Feature", "Vase", Shape=vase),
            _add(doc, "Part::Feature", "Twist", _at(30, 0, 0), Shape=twist)]


def _bracket(doc, name="Bracket"):
    """PartDesign: pad, pocket, polar pattern of holes, revolved boss"""
    import Sketcher
    body = doc.addObject("PartDesign::Body", name)
    plane = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]

    def sketch(label, z=0.0):
        s = body.newObject("Sketcher::SketchObject", label)
        s.AttachmentSupport = [(plane, "")]
        s.MapMode = "FlatFace"
        s.AttachmentOffset = Placement(Vector(0, 0, z), Rotation())
        return s

    s = sketch("Outline")
    pts = [Vector(-25, -15), Vector(25, -15), Vector(25, 15), Vector(-25, 15)]
    for i in range(4):
        s.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]), False)
    for i in range(4):
        s.addConstraint(Sketcher.Constraint("Coincident", i, 2,
                                            (i + 1) % 4, 1))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = s, 8

    s2 = sketch("Slot", 8)
    s2.addGeometry(Part.Circle(Vector(0, 0), Vector(0, 0, 1), 6), False)
    pocket = body.newObject("PartDesign::Pocket", "Pocket")
    pocket.Profile, pocket.Length, pocket.Type = s2, 5, "Length"

    s3 = sketch("Holes", 8)
    for x, y in ((-20, -10), (20, -10), (20, 10), (-20, 10)):
        s3.addGeometry(Part.Circle(Vector(x, y), Vector(0, 0, 1), 2), False)
    holes = body.newObject("PartDesign::Pocket", "HolesThrough")
    holes.Profile, holes.Type = s3, "ThroughAll"
    doc.recompute()
    edges = [f"Edge{i + 1}" for i, e in enumerate(holes.Shape.Edges)
             if type(e.Curve).__name__ == "Line"
             and abs(e.Vertexes[0].Z - e.Vertexes[-1].Z) > 7.9
             and abs(e.Vertexes[0].X) > 24.9]
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base, fillet.Radius = (holes, edges), 4
    body.Tip = fillet
    doc.recompute()
    if not body.Shape.isValid() or not body.Shape.Solids:
        raise RuntimeError("the PartDesign test body did not build")
    return body


def partdesign_body():
    doc = _doc("partdesign_body")
    return [_bracket(doc)]


def partdesign_in_parts():
    """Bodies in nested, turned App::Parts - no GDML objects"""
    doc = _doc("partdesign_in_parts")
    top = _add(doc, "App::Part", "Machine", _at(5, 6, 7, (0, 0, 1), 30))
    sub = _add(doc, "App::Part", "Sub", _at(0, 60, 0, (1, 0, 0), 90),
               parent=top)
    body = _bracket(doc)
    sub.addObject(body)
    _add(doc, "Part::Cylinder", "Pin", _at(-50, 0, 0, (0, 1, 0), 20), top,
         Radius=4, Height=30)
    doc.recompute()
    return [top]


def assembly():
    """Assembly workbench: links to Bodies and Parts in an AssemblyObject"""
    doc = _doc("assembly")
    body = _bracket(doc)
    pin = _add(doc, "App::Part", "PinPart")
    _add(doc, "Part::Cylinder", "PinSolid", _at(0, 0, 3), pin, Radius=1.9,
         Height=20)
    try:
        asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
    except Exception:            # FreeCAD without the Assembly workbench
        asm = doc.addObject("App::Part", "Assembly")
    asm.Placement = _at(100, 0, 0, (0, 0, 1), 15)
    for i, place in enumerate((_at(0, 0, 0), _at(0, 0, 40, (1, 0, 0), 180))):
        link = doc.addObject("App::Link", f"BracketLink{i}")
        link.LinkedObject = body
        asm.addObject(link)
        link.Placement = place
    for i, (x, y) in enumerate(((-20, -10), (20, 10))):
        link = doc.addObject("App::Link", f"PinLink{i}")
        link.LinkedObject = pin
        asm.addObject(link)
        link.Placement = _at(x, y, 5)
    doc.recompute()
    return [asm]


def links():
    """Link arrays, scaled links, links to links"""
    doc = _doc("links")
    part = _add(doc, "App::Part", "Cell")
    _add(doc, "Part::Box", "Can", _at(0, 0, 0), part, Length=8, Width=8,
         Height=8)
    _add(doc, "Part::Sphere", "Seed", _at(4, 4, 14), part, Radius=3)
    row = doc.addObject("App::Link", "Row")
    row.LinkedObject = part
    row.ElementCount = 4
    row.ShowElement = False
    row.PlacementList = [_at(12 * i, 0, 0, (0, 0, 1), 5 * i) for i in range(4)]
    row.Placement = _at(0, 40, 0, (0, 0, 1), 10)
    single = doc.addObject("App::Link", "Again")
    single.LinkedObject = row
    single.Placement = _at(0, 80, 0, (1, 0, 0), 30)
    shown = doc.addObject("App::Link", "Shown")
    shown.LinkedObject = part
    shown.ElementCount = 2
    shown.Placement = _at(0, 120, 0)
    doc.recompute()
    for i, e in enumerate(shown.ElementList):
        e.Placement = _at(0, 15 * i, 0, (0, 0, 1), 20 * i)
    ball = _add(doc, "Part::Sphere", "Big", _at(-40, 0, 0), Radius=5)
    scaled = doc.addObject("App::Link", "Scaled")
    scaled.LinkedObject = ball
    scaled.Scale = 2.0
    scaled.Placement = _at(-40, 40, 0)
    doc.recompute()
    return [part, row, single, shown, scaled]


def draft_arrays():
    import Draft
    doc = _doc("draft_arrays")
    part = _add(doc, "App::Part", "Unit", _at(3, 0, 0, (0, 0, 1), 20))
    _add(doc, "Part::Box", "Foot", _at(0, 0, 0), part, Length=6, Width=4,
         Height=3)
    _add(doc, "Part::Cone", "Top", _at(3, 2, 3), part, Radius1=2, Radius2=1,
         Height=5)
    doc.recompute()
    polar = Draft.make_polar_array(part, 5, 360, Vector(30, 0, 0),
                                   use_link=False)
    cyl = _add(doc, "Part::Cylinder", "Rod", _at(0, 80, 0), Radius=2,
               Height=9)
    doc.recompute()
    ortho = Draft.make_ortho_array(cyl, Vector(7, 0, 0), Vector(0, 8, 0),
                                   Vector(0, 0, 12), 3, 2, 2, use_link=False)
    linked = Draft.make_ortho_array(part, Vector(0, 0, 20), Vector(0, 1, 0),
                                    Vector(1, 0, 0), 3, 1, 1, use_link=True)
    linked.Placement = _at(100, 0, 0, (0, 1, 0), 30)
    doc.recompute()
    return [polar, ortho, linked]


def nested_arrays():
    """An array of an array of Parts"""
    import Draft
    doc = _doc("nested_arrays")
    part = _add(doc, "App::Part", "Unit", _at(3, 0, 0, (0, 0, 1), 20))
    _add(doc, "Part::Box", "Foot", _at(0, 0, 0), part, Length=6, Width=4,
         Height=3)
    _add(doc, "Part::Cone", "Top", _at(3, 2, 3), part, Radius1=2, Radius2=1,
         Height=5)
    doc.recompute()
    ring = Draft.make_polar_array(part, 5, 360, Vector(20, 0, 0),
                                  use_link=False)
    doc.recompute()
    grid = Draft.make_ortho_array(ring, Vector(70, 0, 0), Vector(0, 60, 0),
                                  Vector(0, 0, 1), 3, 2, 1, use_link=False)
    grid.Placement = _at(0, 0, 50, (1, 0, 0), 25)
    doc.recompute()
    return [grid]


def mirrors():
    """What is mirrored stays; mirrors of mirrors and of Parts"""
    doc = _doc("mirrors")
    top = _add(doc, "App::Part", "Top", _at(5, 0, 0, (0, 0, 1), 15))
    wedge = _add(doc, "Part::Wedge", "Wedge", _at(12, 5, 0), top)
    first = _add(doc, "Part::Mirroring", "First", None, top, Source=wedge,
                 Normal=Vector(1, 0, 0))
    _add(doc, "Part::Mirroring", "Second", _at(0, 0, 3), top, Source=first,
         Normal=Vector(0, 1, 0))
    pair = _add(doc, "App::Part", "Pair", _at(60, 10, 0, (0, 0, 1), 30))
    _add(doc, "Part::Cone", "Tip", _at(0, 0, 0), pair, Radius1=5, Radius2=1,
         Height=12, Angle=200)
    _add(doc, "Part::Box", "Bar", _at(10, 0, 0), pair, Length=4, Width=9,
         Height=5)
    doc.recompute()
    image = _add(doc, "Part::Mirroring", "PairMirrored", None, None,
                 Source=pair, Base=Vector(0, 40, 0), Normal=Vector(0, 1, 0))
    doc.recompute()
    return [top, pair, image]


def housing():
    """Parts in the cavity of a housing: the housing is not their mother"""
    doc = _doc("housing")
    top = _add(doc, "App::Part", "Device")
    shell = Part.makeBox(60, 60, 60).cut(
        Part.makeBox(50, 50, 50, Vector(5, 5, 5)))
    _add(doc, "Part::Feature", "Housing", None, top, Shape=shell)
    core = _add(doc, "App::Part", "Core", _at(30, 30, 10), top)
    _add(doc, "Part::Cylinder", "Rod", None, core, Radius=8, Height=40)
    return [top]


def overlaps():
    """Solids inside or across each other, side by side in the tree"""
    doc = _doc("overlaps")
    out = [_add(doc, "Part::Box", "Water", Length=50, Width=50, Height=50),
           _add(doc, "Part::Sphere", "Target", _at(25, 25, 25), Radius=10),
           _add(doc, "Part::Box", "Slab", _at(80, 0, 0), Length=20, Width=20,
                Height=20),
           _add(doc, "Part::Cylinder", "Pipe", _at(70, 10, 10, (0, 1, 0), 90),
                Radius=5, Height=25)]
    doc.recompute()
    return out


def overlap_chain():
    """Each solid overlaps the next ones: regions must not pile up"""
    doc = _doc("overlap_chain")
    out = [_add(doc, "Part::Cylinder", f"Disc{i}", _at(3 * i, 0, i),
                Radius=20, Height=30) for i in range(24)]
    doc.recompute()
    return out


def mesh():
    import MeshPart
    doc = _doc("mesh")
    shape = Part.makeSphere(10).cut(Part.makeBox(20, 20, 20))
    m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=1.0,
                               AngularDeflection=1.0, Relative=False)
    o = doc.addObject("Mesh::Feature", "Mesh")
    o.Mesh = m
    o.Placement = _at(5, 0, 0, (1, 0, 0), 45)
    return [o]


def interlocked():
    """Faceted rings through each other: no room for a box each"""
    import MeshPart
    doc = _doc("interlocked")
    out = []
    for i, place in enumerate((_at(0, 0, 0), _at(20, 0, 0, (1, 0, 0), 90),
                               _at(40, 0, 0))):
        o = doc.addObject("Mesh::Feature", f"Ring{i}")
        o.Mesh = MeshPart.meshFromShape(
            Shape=Part.makeTorus(15, 3), LinearDeflection=0.4,
            AngularDeflection=0.6, Relative=False)
        o.Placement = place
        out.append(o)
    return out


def overlapping_meshes():
    """Faceted solids that share space"""
    import MeshPart
    doc = _doc("overlapping_meshes")
    out = []
    for i in range(3):
        o = doc.addObject("Mesh::Feature", f"Ball{i}")
        o.Mesh = MeshPart.meshFromShape(
            Shape=Part.makeSphere(15), LinearDeflection=0.3,
            AngularDeflection=0.6, Relative=False)
        o.Placement = _at(9 * i, 2 * i, 0)
        out.append(o)
    return out


def gdml_solids():
    """Every GDML solid type, on a grid in a world volume"""
    from freecad.gdml import GDMLDesign as D
    doc = D.newDocument("gdml_solids")
    n = [0]

    def at():
        i = n[0]
        n[0] += 1
        return dict(material="G4_Fe", rotation=(10 * i, 7 * i, 3 * i),
                    position=(50 * (i % 6) - 125, 50 * (i // 6) - 100, 0))

    D.makeBox(20, 15, 10, **at())
    D.makeCone(2, 8, 1, 5, 20, 0, 300, **at())
    D.makeTube(3, 8, 20, 20, 140, **at())
    D.makeSphere(5, 10, **at())
    D.makeSphere(2, 10, 10, 200, 30, 80, **at())
    D.makeOrb(5, **at())
    D.makeEllipsoid(10, 8, 6, **at())
    D.makeEllipsoid(10, 8, 6, -3, 4, **at())
    D.makeElTube(10, 5, 8, **at())
    D.makeElCone(0.5, 0.3, 20, 10, **at())
    D.makeParaboloid(2, 8, 10, **at())
    D.makeHype(2, 8, 20, 10, 20, **at())
    D.makePara(10, 10, 10, alpha=10, **at())
    D.makeTrd(10, 5, 10, 5, 20, **at())
    D.makeTrap(20, 0, 0, 10, 10, 5, 5, 8, 4, 0, **at())
    D.makeTorus(0, 2, 10, **at())
    D.makeTorus(1, 3, 10, 0, 120, **at())
    D.makeCutTube(1, 5, 20, lowNormal=(0, -0.7, -0.71),
                  highNormal=(0.7, 0, 0.71), **at())
    D.makeTwistedBox(30, 10, 10, 20, **at())
    D.makeTwistedTrd(30, 10, 5, 10, 5, 20, **at())
    D.makeTwistedTrap(30, 20, 0, 0, 10, 10, 5, 5, 8, 4, 0, **at())
    D.makeTwistedTubs(30, 5, 10, 20, 90, **at())
    D.makePolycone([(0, 5, -10), (0, 10, 0), (0, 3, 10)], **at())
    D.makePolyhedra(6, [(0, 5, -10), (0, 10, 10)], **at())
    D.makeGenericPolycone([(1, -5), (6, -5), (3, 5)], **at())
    D.makeGenericPolyhedra(6, [(1, -5), (6, -5), (3, 5)], **at())
    D.makeXtru([(-5, -5), (-5, 5), (5, 5), (5, -5)], [-10, (10, 0, 0, 0.5)],
               **at())
    D.makeArb8(-5, -5, -5, 5, 5, 5, 5, -5, -3, -3, -3, 3, 3, 3, 3, -3, 10,
               **at())
    D.makeTetra((0, 0, 0), (10, 0, 0), (0, 10, 0), (0, 0, 10), **at())
    D.makeTessellated([(0, 0, 0), (10, 0, 0), (0, 10, 0), (0, 0, 10)],
                      [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)], **at())
    doc.recompute()
    D.fitWorld(doc=doc)
    return [D.getWorld(doc)]


def gdml_nested():
    """Volumes in volumes, turned and shared"""
    from freecad.gdml import GDMLDesign as D
    doc = D.newDocument("gdml_nested")
    tank = D.getVolume(D.makeTube(0, 40, 80, material="G4_WATER", name="Tank",
                                  position=(20, 0, 0), rotation=(0, 30, 0)))
    rod = D.getVolume(D.makeBox(10, 10, 60, material="G4_Pb", name="Rod",
                                parent=tank, position=(10, 5, 0),
                                rotation=(0, 0, 25)))
    D.makeOrb(4, material="G4_Al", name="Bead", parent=rod,
              position=(0, 0, 20))
    link = doc.addObject("App::Link", "SecondRod")
    link.LinkedObject = rod
    tank.addObject(link)
    link.Placement = _at(-20, 0, 0, (1, 0, 0), 15)
    doc.recompute()
    D.fitWorld(doc=doc)
    return [D.getWorld(doc)]


CASES = [part_primitives, part_booleans, part_rounded, part_freeform,
         partdesign_body, partdesign_in_parts, assembly, links, draft_arrays,
         nested_arrays, mirrors, housing, overlaps, overlap_chain, mesh,
         interlocked, overlapping_meshes, gdml_solids, gdml_nested]
