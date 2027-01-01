#
# First select the World volume and then execute this macro
#

import sys
import random
import time
import math
import FreeCADGui
import FreeCAD

from PySide import QtWidgets, QtGui

import FreeCAD as App
from FreeCAD import Vector, Rotation
import Part
from FreeCAD import Matrix

from dataclasses import dataclass

@dataclass
class Moments:
    Volume: float
    cm: Vector  # center of mass location
    M: Matrix   # Inertia about the center of mass

    def inertiaAboutOrigin(self) -> Matrix:
        v = self.cm
        Ixx = self.M.A11 + self.Volume*(v.z * v.z + v.y * v.y)
        Ixy = self.M.A12 - self.Volume*v.x * v.y
        Ixz = self.M.A13 - self.Volume*v.x * v.z
        Iyy = self.M.A22 + self.Volume*(v.x * v.x + v.z * v.z)
        Iyz = self.M.A23 - self.Volume*v.y * v.z
        Izz = self.M.A33 + self.Volume*(v.x * v.x + v.y * v.y)

        mat: Matrix = Matrix(Ixx, Ixy, Ixz, 0,
                             Ixy, Iyy, Iyz, 0,
                             Ixz, Iyz, Izz, 0, 0, 0, 0, 1)

        return mat

    def inertiaRotated(self, rot: Rotation) -> Matrix:
        rinv = rot.inverted()
        return rot*self.M*rinv


def documentTree(doc):
    ''' Return the main window's document tree widget.
    FreeCAD 26.x has more than one QTreeWidget in the main window, and the
    document tree is no longer guaranteed to be the first, so pick the one
    whose top-level items include this document's label.
    '''
    trees = FreeCADGui.getMainWindow().findChildren(QtGui.QTreeWidget)
    for tree in trees:
        for i in range(tree.topLevelItemCount()):
            top = tree.topLevelItem(i)
            if top.text(0) == doc.Label:
                return tree
            for j in range(top.childCount()):
                if top.child(j).text(0) == doc.Label:
                    return tree
    return trees[0]


def buildDocTree():

    global childObjects


    # TypeIds that should not go in to the tree
    skippedTypes = ["App::Origin", "Sketcher::SketchObject", "Part::Compound"]

    def addDaughters(item: QtWidgets.QTreeWidgetItem):
        objectLabel = item.text(0)
        object = App.ActiveDocument.getObjectsByLabel(objectLabel)[0]
        if object not in childObjects:
            childObjects[object] = []
        for i in range(item.childCount()):
            childItem = item.child(i)
            treeLabel = childItem.text(0)
            try:
                childObject = App.ActiveDocument.getObjectsByLabel(treeLabel)[0]
                objType = childObject.TypeId
                if objType not in skippedTypes:
                    childObjects[object].append(childObject)
                    # print(f"added {treeLabel}")
                    addDaughters(childItem)
            except Exception as e:
                report(f"tree item '{treeLabel}' under '{objectLabel}' skipped: {e}")
        return

    # Get world volume from document tree widget
    worldObj = FreeCADGui.Selection.getSelection()[0]
    doc = FreeCAD.ActiveDocument
    tree = documentTree(doc)
    it = QtGui.QTreeWidgetItemIterator(tree)
    found = False

    for nextObject in it:
        item = nextObject.value()
        treeLabel = item.text(0)
        if not found:
            # print(f"treeLabel {treeLabel} odcLabel {doc.Label}")
            if treeLabel != doc.Label:
                continue

        found = True
        try:
            objs = doc.getObjectsByLabel(treeLabel)
            if len(objs) == 0:
                continue

            obj = objs[0]
            if obj == worldObj:
                # we presume first app part is world volume
                addDaughters(item)
                break
        except Exception as e:
            report(f"tree item '{treeLabel}' skipped: {e}")


def MonteCarloMoments(shape, nsim: int) -> Moments:
    moments = Moments(0, Vector(0, 0, 0), Matrix())
    b = shape.BoundBox
    print(f"xmin={b.XMin} xmax={b.XMax}")
    pmin = Vector(b.XMin, b.YMin, b.ZMin)
    pmax = Vector(b.XMax, b.YMax, b.ZMax)

    cm = Vector(0, 0, 0)
    Ixx = 0.
    Ixy = 0.
    Ixz = 0.
    Iyy = 0.
    Iyz = 0.
    Izz = 0.

    numIn: int = 0

    start = time.perf_counter()
    for i in range(nsim):
        x = pmin.x + random.random() * (pmax.x - pmin.x)
        y = pmin.y + random.random() * (pmax.y - pmin.y)
        z = pmin.z + random.random() * (pmax.z - pmin.z)
        r = Vector(x, y, z)
        if shape.isInside(r, 0.1, True):
            numIn += 1
            cm += r

            Ixx += z * z + y * y
            Ixy += -x * y
            Ixz += -x * z
            Iyy += x * x + z * z
            Iyz += -y * z
            Izz += x * x + y * y
    end = time.perf_counter()
    print(f" Monte Carlo time = {end-start} seconds")

    # calculate moments about center of mass, using parallel axis theorem.
    cm /= numIn
    Ixx -= numIn * (cm.y * cm.y + cm.z * cm.z)
    Iyy -= numIn * (cm.x * cm.x + cm.z * cm.z)
    Izz -= numIn * (cm.x * cm.x + cm.y * cm.y)
    Ixy += numIn * cm.x * cm.y
    Ixz += numIn * cm.x * cm.z
    Iyz += numIn * cm.y * cm.z

    moments.cm = cm
    moments.M = Matrix(Ixx, Ixy, Ixz, 0,
                       Ixy, Iyy, Iyz, 0,
                       Ixz, Iyz, Izz, 0,
                       0, 0, 0, 1)

    A = moments.M.A
    B = (A[i] / numIn for i in range(len(A)))
    moments.M = Matrix(*B)

    MCVolume = b.XLength * b.YLength * b.ZLength
    print(f"numIn= {numIn} nsim={nsim}")
    MCVolume *= float(numIn) / nsim
    moments.Volume = MCVolume

    return moments


problems: list = []


def report(msg):
    ''' Record a problem that may make the result wrong. It goes to FreeCAD's
    error output (red in the Report view), so an automated run flags it
    instead of silently producing a wrong centre of mass.
    '''
    problems.append(msg)
    try:
        FreeCAD.Console.PrintError(f"COG: {msg}\n")
    except Exception:
        print(f"ERROR - COG: {msg}")


def isArrayOfParts(obj) -> bool:
    ''' A Draft array whose base is an App::Part. Its geometry is rebuilt
    from the base Part's children and PlacementList, as the exporter writes
    it (one copy of every child per element): in FreeCAD 1.1 the array's
    Shape is null, and in 26.x with Fuse it is the fusion, which hides the
    children that lie inside others (orthoArray-of-Container: 4 % less
    volume than the exported geometry).
    '''
    base = getattr(obj, 'Base', None)
    return (base is not None and getattr(base, 'TypeId', '') == 'App::Part'
            and hasattr(obj, 'PlacementList'))


def localShape(obj):
    ''' Shape of obj in its parent's coordinates (i.e. including
    obj.Placement), built from the document tree for App::Parts and for
    arrays of Parts.
    '''
    if obj.TypeId == 'App::Part':
        shapes = [localShape(child) for child in topObjects(obj)]
        comp = Part.makeCompound([sh for sh in shapes if sh is not None and not sh.isNull()])
        comp.Placement = obj.Placement
        return comp
    if isArrayOfParts(obj):
        base = localShape(obj.Base)
        copies = []
        for pla in obj.PlacementList:   # as Draft does: each copy placed at pla
            copy = base.copy()
            copy.Placement = pla
            copies.append(copy)
        comp = Part.makeCompound(copies)
        comp.Placement = obj.Placement
        return comp
    if hasattr(obj, 'Shape'):
        if obj.Shape.isNull() or not obj.Shape.isValid():
            raise RuntimeError(f"'{obj.Label}' has no valid shape")
        return obj.Shape.copy()
    return None


def solidsOf(shape) -> list:
    """ The solids of a shape; closed shells (e.g. a shape made from a mesh)
    count as solids too.
    """
    solids = list(shape.Solids)
    if not solids:
        for shell in shape.Shells:
            if shell.isClosed():
                try:
                    solids.append(Part.Solid(shell))
                except Exception:
                    pass
    for solid in solids:
        if solid.Volume < 0:      # inside-out shell
            solid.reverse()
    return solids


# surfaces OpenCASCADE integrates exactly; for others its volume is checked
ANALYTIC_SURFACES = ("Plane", "Cylinder", "Cone", "Sphere", "Toroid")


def solidMoments(solid, label) -> tuple:
    """ (volume, volume-weighted centre, inertia about the origin) of one
    solid in world coordinates.  OpenCASCADE's volume integration can be
    wrong on other surfaces (extrudedParabola-2: 2977 mm^3 for a prism whose
    faces give 310.86 mm^2 x 10 mm = 3108.6 mm^3), so for those the solid's
    fine mesh is integrated too, and used when the volumes differ by > 0.5 %
    or the centres by > 0.1 % of the solid's diagonal. """
    v = solid.Volume
    cm = solid.CenterOfMass
    result = (v, v * cm, Moments(v, cm, solid.MatrixOfInertia).inertiaAboutOrigin())
    if all(type(f.Surface).__name__ in ANALYTIC_SURFACES for f in solid.Faces):
        return result
    try:
        import MeshPart
        d = max(solid.BoundBox.DiagonalLength * 2e-4, 1e-4)
        mesh = MeshPart.meshFromShape(Shape=solid, LinearDeflection=d,
                                      AngularDeflection=0.05, Relative=False)
        points, facets = mesh.Topology
        mv, mfirst, mII = topologyMoments(points, facets)
    except Exception as e:
        print(f"COG: '{label}': volume not cross-checked ({e})")
        return result
    if mv <= 0:
        return result
    mcm = mfirst * (1.0 / mv)
    diag = solid.BoundBox.DiagonalLength
    if abs(mv - v) > 0.005 * mv or (mcm - cm).Length > 1e-3 * diag:
        msg = (f"COG: '{label}': OpenCASCADE volume {v:.6g} mm^3, centre "
               f"{tuple(round(x, 3) for x in cm)}; its mesh {mv:.6g} mm^3, "
               f"{tuple(round(x, 3) for x in mcm)} - using the mesh\n")
        try:
            FreeCAD.Console.PrintWarning(msg)
        except Exception:
            print(msg, end="")
        return (mv, mfirst, mII)
    return result


def shapeMoments(shape, label) -> tuple:
    """ (volume, volume-weighted centre, inertia about the origin) summed over
    the solids of a shape that is already in world coordinates.  Each solid's
    own Volume, CenterOfMass and MatrixOfInertia are exact (but see
    solidMoments); the MatrixOfInertia of a whole compound, or of a mesh
    rebuilt from it, was not (arrayTest-5, -7: inertia 2-3 % low;
    arrayTest-6_scaled: centre of mass 77 mm out).
    """
    vol: float = 0
    cmSum: Vector = Vector(0, 0, 0)
    II: Matrix = Matrix(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    solids = solidsOf(shape)
    if not solids:
        report(f"'{label}' contains no solids")
    for solid in solids:
        v, first, IIorigin = solidMoments(solid, label)
        II += IIorigin
        cmSum += first
        vol += v
    return (vol, cmSum, II)


def parentPlacement(obj):
    """ World placement of the Part(s) obj sits in (identity at top level).
    An App::Link has no getGlobalPlacement() (COG_Expanded_simple_array:
    AttributeError), so go through the parent group instead. """
    getParent = getattr(obj, "getParentGeoFeatureGroup", None)
    parent = getParent() if getParent is not None else None
    return parent.getGlobalPlacement() if parent is not None else FreeCAD.Placement()


def worldShape(obj):
    """ Copy of obj's shape in world coordinates: the shape with obj's own
    placement (Part.getShape also applies an App::Link's placement) and the
    placements of the Parts above obj. """
    try:
        shape = Part.getShape(obj).copy()
    except Exception:
        shape = obj.Shape.copy()
    shape.Placement = parentPlacement(obj).multiply(shape.Placement)
    return shape


def topologyMoments(points, facets) -> tuple:
    """ Exact (volume, volume-weighted centre, inertia about the origin) of a
    closed triangle mesh, from signed tetrahedra on its triangles. """
    import numpy as np
    if len(facets) == 0:
        return (0.0, Vector(0, 0, 0), Matrix(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0))
    P = np.array([tuple(p) for p in points], dtype=float)
    F = np.array(facets, dtype=int)
    a, b, c = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
    v = np.einsum('ij,ij->i', a, np.cross(b, c)) / 6.0     # tetra (0, a, b, c)
    s = a + b + c
    vol = v.sum()
    first = (v[:, None] * s).sum(axis=0) / 4.0
    # int x_i x_j over tetra (0,a,b,c) = v/20 (a_i a_j + b_i b_j + c_i c_j + s_i s_j)
    S = (np.einsum('k,ki,kj->ij', v, a, a) + np.einsum('k,ki,kj->ij', v, b, b)
         + np.einsum('k,ki,kj->ij', v, c, c) + np.einsum('k,ki,kj->ij', v, s, s)) / 20.0
    if vol < 0:      # facets point inwards
        vol, first, S = -vol, -first, -S
    II = Matrix(S[1, 1] + S[2, 2], -S[0, 1], -S[0, 2], 0,
                -S[0, 1], S[0, 0] + S[2, 2], -S[1, 2], 0,
                -S[0, 2], -S[1, 2], S[0, 0] + S[1, 1], 0,
                0, 0, 0, 0)
    return (float(vol), Vector(*[float(x) for x in first]), II)


def isGmshTessellated(obj) -> bool:
    """ True for a GDML solid made by Gmsh Tessellate whose facets are in its
    Proxy.  In older documents they are in its Shape, as for other solids
    (fillet_Gmshed). """
    proxy = getattr(obj, 'Proxy', None)
    return (getattr(proxy, 'Type', '') == 'GDMLGmshTessellated'
            and bool(getattr(proxy, 'vertex', None))
            and bool(getattr(proxy, 'facets', None)))


def gmshMoments(obj) -> tuple:
    """ (volume, volume-weighted centre, inertia about the origin) of a GDML
    solid made by Gmsh Tessellate, in world coordinates.  Its Shape is empty:
    the facets are in its Proxy. """
    place = parentPlacement(obj).multiply(obj.Placement)
    scale = FreeCAD.Units.Quantity(f"1 {obj.lunit}").getValueAs("mm").Value
    points = [place.multVec(FreeCAD.Vector(v) * scale)
              for v in obj.Proxy.vertex]
    triangles = []
    for f in obj.Proxy.facets:      # quads as two triangles, as exported
        triangles += [(f[0], f[k], f[k + 1]) for k in range(1, len(f) - 1)]
    return topologyMoments(points, triangles)


def meshMoments(obj) -> tuple:
    """ Moments of a Mesh::Feature in world coordinates, exactly from its
    triangles.  Rebuilding a solid with makeShapeFromMesh(..., 0.5) merged
    vertices of small meshes (importObjTest: centre of mass 1 mm out). """
    parentPl = parentPlacement(obj)
    points, facets = obj.Mesh.Topology    # points include obj.Placement
    if len(facets) == 0:
        report(f"'{obj.Label}' mesh has no facets")
    return topologyMoments([parentPl.multVec(p) for p in points], facets)


def exported(obj) -> bool:
    ''' False for objects the GDML exporter skips (exportFlag = False),
    e.g. the hidden original of an expanded array, so the COG covers
    exactly what is exported (same test as exportGDML.checkExportFlag) '''
    return getattr(obj, "exportFlag", True) is not False


def topObjects(part) -> list:
    ''' return a list containing the top shapes contained in part
    a top shape may contain other shapes, but cannot be contained in
    other shapes within Part
    '''
    if part in childObjects:
        return childObjects[part]
    else:
        return []


def withMirrorSources(objs) -> list:
    """ objs plus the source of every Part::Mirroring among them, and the
    sources of a chain of mirrors.  The exporter writes each of them as a
    volume of its own (exportGDML.processMultiPlacement places the source
    solid and every mirror), but in the tree a mirror claims its source, so
    only the last mirror was counted (mirrorTest-1b: half the exported
    volume, mirrorTest-3: a third). """
    out = []
    for obj in objs:
        chain = [obj]
        src = obj
        while getattr(src, "TypeId", "") == "Part::Mirroring":
            src = getattr(src, "Source", None)
            if src is None:
                break
            chain.append(src)
        for o in chain:
            if o not in out:
                out.append(o)
    return out


def partCM(part) -> tuple:
    '''
    Note, what we are calling the total moment of inertia is NOT the total moment
    of inertia at all!
    So as not to over-emphasize large bodies compared to small ones in the "total",
    we actually calculate the moment of inertia PER UNIT VOLUME for each object
    The sum of the moments of inertia per unit volume is a useful tool to see
    if the setup in geant matches the setup in FreeCAD, but IT IS NOT a moment of
    inertia, not even, per unit volume. The latter would be sum( volume_i * inertia_density_i)/total volume
    '''
    outerObjects = withMirrorSources(topObjects(part))
    cm: Vector = Vector(0, 0, 0)
    totVol: float = 0
    II: Matrix = Matrix(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)

    for obj in outerObjects:
        if not exported(obj):
            continue
        if isArrayOfParts(obj):
            # Rebuild from the base Part: world placement of the array's parent
            # times the array's shape in parent coordinates.
            parentPl = parentPlacement(obj)
            shape = localShape(obj)
            shape.Placement = parentPl.multiply(shape.Placement)
            vol, cmSum, IIorigin = shapeMoments(shape, obj.Label)
            II += IIorigin
            cm += cmSum
            totVol += vol

        elif obj.TypeId == 'App::Part':
            partVol, cm0, II0 = partCM(obj)
            cm += partVol * cm0
            totVol += partVol
            II += II0
            prettyPrint(obj.Label, partVol, cm0, II0, sys.stdout)

        elif obj.TypeId == "Mesh::Feature":
            vol, cmSum, IIorigin = meshMoments(obj)
            II += IIorigin
            cm += cmSum
            totVol += vol

        elif isGmshTessellated(obj):
            vol, cmSum, IIorigin = gmshMoments(obj)
            II += IIorigin
            cm += cmSum
            totVol += vol

        elif hasattr(obj, 'Shape'):
            if obj.Shape.isNull() or not obj.Shape.isValid():
                raise RuntimeError(f"'{obj.Label}' ({obj.TypeId}) has no valid shape")
            if not solidsOf(obj.Shape):
                # sketches, Draft wires, helices ...: not exported, and the
                # MatrixOfInertia of a curve is not a volume's (PathArray2)
                print(f"COG: '{obj.Label}' ({obj.TypeId}) has no solid - skipped")
                continue
            vol, cmSum, IIorigin = shapeMoments(worldShape(obj), obj.Label)
            II += IIorigin
            cm += cmSum
            totVol += vol

    if totVol == 0:
        raise RuntimeError(f"'{part.Label}': no volume found")
    cm /= totVol

    return (totVol, cm, II)


def prettyPrint(name, vol, cm0, II0, outfile):
    volunit = "mm^3"
    if vol > 1e9:
        vol /= 1e9
        volunit = " m^3"
    elif vol > 1000:
        vol /= 1000
        volunit = "cm^3"

    cmunit = "mm"
    cm = cm0
    if cm0.Length >= 1000.0:
        cm /= 1000
        cmunit = " m"
    elif cm0.Length >= 100.0:
        cm /= 10
        cmunit = "cm"

    # inertia unit: either powers of cm^5, or powers of mm^5
    # If maxInertia > 0.1 cm^5, unit is cm^5
    # otherwise unit is mm^5
    # 0.1 cm^5 = 0.1*(10^5 mm^5) = 10^4 mm^5
    maxInertia = max(II0.A)  # this is in base unit of freecad = mm^5
    if math.log10(maxInertia) >= 4:
        inertiaUnit = "cm^5"
        maxInertia /= 1e5
    else:
        inertiaUnit = "mm^5"

    k = 0
    while maxInertia > 10:
        k += 1
        maxInertia /= 10

    if inertiaUnit == "mm^5":
        power = k
    else:
        power = 5 + k

    if k > 0:
        inertiaUnit = f"x10^{k} {inertiaUnit}"

    B = (II0.A[i] / 10 ** power for i in range(len(II0.A)))
    II0 = Matrix(*B)

    s = f'{name:20s} Volume: {vol:8.2f} {volunit}'
    s += f' --> center of "mass": ({cm.x:7.2f},{cm.y:7.2f},{cm.z:7.2f}) {cmunit}, '
    s += f'moments of inetria: ({II0.A11:#6.4g}, {II0.A22:#6.4g}, {II0.A33:#6.4g})'
    s += f' {inertiaUnit}'

    print(s, file=outfile)
    if outfile != sys.stdout:
        print(s)


def calcCenterOfMass(outfile=sys.stdout):
    global childObjects

    if outfile != sys.stdout:
        outfile = open(outfile, 'w')

    wv = App.Gui.Selection.getSelection()[0]
    cm = Vector(0, 0, 0)
    totVol = 0
    II: Matrix = Matrix(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    childObjects = {}
    problems.clear()
    buildDocTree()
    if wv not in childObjects:
        raise RuntimeError(f"'{wv.Label}' not found in the document tree")

    # for debugging doc tree
    for obj in childObjects:
        s = ""
        for child in childObjects[obj]:
            s += child.Label + ", "
        print(f"{obj.Label} [{s}]")

    for part in childObjects[wv]:
        if part.TypeId == 'App::Part' and exported(part):
            vol, cm0, II0 = partCM(part)
            prettyPrint(part.Label, vol, cm0, II0, outfile)

            cm += vol * cm0
            totVol += vol
            II += II0

    if totVol == 0:
        raise RuntimeError(f"'{wv.Label}': no volume found")
    cm = cm / totVol

    print(file=outfile)
    prettyPrint("Total ", totVol, cm, II, outfile)
    if outfile is not sys.stdout:
        outfile.close()

if __name__ == '__main__':
    calcCenterOfMass()


