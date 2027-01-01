# insert date with Ctrl-u ESC-! date
# Sun Jul 28 06:02:04 AM PDT 2024
# Fri Dec  1 11:36:24 AM PST 2023
# Fri Sep 15 10:00:44 AM PDT 2023
# Wed Jan 26 04:44:48 PM PST 2022
#
# **************************************************************************
# *                                                                        *
# *   Copyright (c) 2017 Keith Sloan <keithsloan52@icloud.com>              *
# *             (c) Dam Lambert 2020                                       *
# *             (c) Munther Hindi 2021                                     *
# *                                                                        *
# *   This program is free software; you can redistribute it and/or modify *
# *   it under the terms of the GNU Lesser General Public License (LGPL)   *
# *   as published by the Free Software Foundation; either version 2 of    *
# *   the License, or (at your option) any later version.                  *
# *   for detail see the LICENCE text file.                                *
# *                                                                        *
# *   This program is distributed in the hope that it will be useful,      *
# *   but WITHOUT ANY WARRANTY; without even the implied warranty of       *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the        *
# *   GNU Library General Public License for more details.                 *
# *                                                                        *
# *   You should have received a copy of the GNU Library General Public    *
# *   License along with this program; if not, write to the Free Software  *
# *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307 *
# *   USA                                                                  *
# *                                                                        *
# *   Acknowledgements :                                                   *
# *                                                                        *
# *                                                                        *
# **************************************************************************
from operator import indexOf

import FreeCAD, FreeCADGui, Part
import math
import os
import tempfile
from . import GDMLShared

# Global Material List
# Used for setting material enum in GDMLObjects
# Will be lost by file save & load
# So need to be able to rebuild from Objects
global MaterialsList
MaterialsList = []
# Set True whenever a material is added/removed so the next setMaterial() does a
# full rebuild from the document; lets setMaterial() skip the rescan otherwise.
global MaterialsListDirty
MaterialsListDirty = True
global GroupedMaterials
GroupedMaterials = {}  # dictionary of material lists by type

global SurfsList
SurfsList = []

global LengthQuantityList
LengthQuantityList = ["nm", "um", "mm", "cm", "m", "km"]
# cf definition https://wiki.freecadweb.org/Quantity
# BUT, geant does not support dm (decimeter), so I removed it from above. (MMH - 2024-09-08)
AngleQuantityList = ["rad", "radian", "deg", "degree", "mrad"]
# geant also accepts mrad (for millirad), but since FreeCAD does not, we skip that.

def setLengthQuantity(obj, m):
    global LengthQuantityList
    if LengthQuantityList is not None:
        obj.lunit = LengthQuantityList
        obj.lunit = 0
        if len(LengthQuantityList) > 0:
            if not (m == 0 or m is None):
                obj.lunit = LengthQuantityList.index(m)
    else:
        obj.lunit = 2

def setAngleQuantity(obj, m):
    global AngleQuantityList
    if AngleQuantityList is not None:
        obj.aunit = AngleQuantityList
        obj.aunit = 0
        if len(AngleQuantityList) > 0:
            if not (m == 0 or m is None):
                if m == "rad":
                    obj.aunit = AngleQuantityList.index("rad")
                elif m == "radian":
                    obj.aunit = AngleQuantityList.index("radian")
                elif m=="deg":
                    obj.aunit = AngleQuantityList.index("deg")
                elif m == "degree":
                    obj.aunit = AngleQuantityList.index("degree")
                elif m=="mrad":
                    obj.aunit = AngleQuantityList.index("mrad")
                else:
                    # Unknown unit: keep the old fallback (rad) but say so,
                    # rather than silently reinterpreting the angles.
                    FreeCAD.Console.PrintWarning(
                        f"GDML: unknown angle unit '{m}' for "
                        f"{getattr(obj, 'Label', obj)} - using rad; valid "
                        f"units are {AngleQuantityList}\n"
                    )

    else:
        obj.aunit = 0  # in geant if angle is not given, it is assumed radians

def getSurfsListFromGroup(doc):
    SurfsList = ["None"]
    surfs = doc.getObject("Surfaces")
    if surfs is not None:
        if hasattr(surfs, "Group"):
            for i in surfs.Group:
                SurfsList.append(i.Label)
        return SurfsList
    return None


def addMaterialsFromGroup(doc, MatList, grpName):
    # Labels to exclude: "Geant4" is a pre-defined G4_* container handled
    # separately; "ReactorMaterials" is OpenMC-only and must not appear as a
    # selectable material for GDML objects.
    _SKIP_LABELS = {"Geant4", "ReactorMaterials"}
    mmats = doc.getObject(grpName)
    if mmats is not None:
        if hasattr(mmats, "Group"):
            for i in mmats.Group:
                if i.Label not in _SKIP_LABELS:
                    MatList.append(i.Label)
    else:
        # rebuild Materials from scratch
        buildDefaultGDMLDoc(doc)


def buildDefaultGDMLDoc(doc):
    from .importGDML import processGDML, joinDir
    from .GDMLWorld import findWorldVol, resetWorld, worldSolid
    print(f"Rebuilding Materials Structure")

    world = findWorldVol(doc) if doc is not None else None
    solid = worldSolid(world) if world else None
    before = set(world.Group) if world else None

    processGDML(
            doc,
            False,      # Open / Insert
            joinDir("Resources/Default.gdml"),
            False,      # Prompt
            1,          # Process type = 1
            True,
        )

    if world is None:
        return
    # Default.gdml has a world box: it has gone into the volume that was there
    if solid is not None:       # which has its own
        for obj in [o for o in world.Group if o not in before]:
            doc.removeObject(obj.Name)
        return
    try:
        resetWorld(doc)
    except ValueError as e:     # it is empty
        print(f"World box: {e}")


def rebuildMaterialsList():
    global MaterialsList
    print("Restore MaterialsList from Materials Lists")
    doc = FreeCAD.ActiveDocument
    addMaterialsFromGroup(doc, MaterialsList, "Materials")
    # print(MaterialsList)
    G4Materials = doc.getObject("G4Materials")
    if G4Materials is not None:
        for g in G4Materials.Group:
            # print(g.Label)
            addMaterialsFromGroup(doc, MaterialsList, g.Label)
    # print('MaterialsList')
    # print(MaterialsList)


def checkMaterialDefinitionsExist():
    doc = FreeCAD.ActiveDocument
    if doc is None:
        buildDefaultGDMLDoc(doc)
    else:
        G4Materials = doc.getObject("G4Materials")
        if G4Materials is None:
            buildDefaultGDMLDoc(doc)


def checkMaterial(material):
    global MaterialsList
    try:
        i = MaterialsList.index(material)
    except ValueError:
        return False
    return True

def markMaterialsListDirty():
    # Call whenever a material is added/removed so the next setMaterial()
    # refreshes the cached MaterialsList from the document (see setMaterial).
    global MaterialsListDirty
    MaterialsListDirty = True


def setMaterial(obj, m):
    global MaterialsList, MaterialsListDirty

    if FreeCAD.GuiUp:
        if m in ['G4_AIR', 'AIR']:
            print(f"Material {m}")
            if hasattr(obj, "ViewObject"):
                print("Set transparency")
                obj.ViewObject.Transparency = 98

    # Refresh the cached list only when a material has been added since the last
    # rebuild (MaterialsListDirty) or it was never built. setMaterial() runs once
    # per solid, so rebuilding unconditionally rescans the whole document for
    # every object - O(solids x materials) when importing a large GDML file.
    if MaterialsListDirty or len(MaterialsList) == 0:
        MaterialsList.clear()
        rebuildMaterialsList()
        MaterialsListDirty = False

    if len(MaterialsList) == 0:
        return

    obj.material = MaterialsList
    obj.material = 0
    if m == 0 or m is None:
        return

    try:
        obj.material = MaterialsList.index(m)
    except ValueError:
        # Not cached yet - a material may have been added via a path that did not
        # flag the list. Rebuild once and retry before giving up, so we never lose
        # a genuinely-present material.
        MaterialsList.clear()
        rebuildMaterialsList()
        MaterialsListDirty = False
        obj.material = MaterialsList
        try:
            obj.material = MaterialsList.index(m)
        except ValueError:
            print("Material not in List:", m)
            print(MaterialsList)
            obj.material = 0

def checkFullCircle(aunit, angle):
    # print(angle)
    if (aunit == "deg" or aunit == "degree") and angle == 360:
        return True
    if (aunit == "rad" or aunit == "radian") and angle == 2 * math.pi:
        return True
    if aunit == "mrad" and angle/1000 == 2 * math.pi:
        return True

    return False


# Get angle in Radians
def getAngleRad(aunit, angle):
    # print("aunit : "+str(aunit))
    if aunit == "deg" or aunit == "degree":  # 0 radians 1 Degrees
        return angle * math.pi / 180
    elif aunit == "mrad":
        return angle/1000.
    else:
        return angle


# Get angle in Degrees
def getAngleDeg(aunit, angle):
    # print("aunit : "+str(aunit))
    if aunit == "rad" or aunit == "radian":  # 0 radians 1 Degrees
        return angle * 180 / math.pi
    elif aunit == "mrad":
        return angle/1000. * 180 /math.pi
    else:
        return angle


def makeRegularPolygon(n, r, z):
    from math import cos, sin, pi

    vecs = [
        FreeCAD.Vector(cos(2 * pi * i / n) * r, sin(2 * pi * i / n) * r, z)
        for i in range(n + 1)
    ]
    return vecs


def printPolyVec(n, v):
    print("Polygon : " + n)
    for i in v:
        print(
            "Vertex - x : "
            + str(i[0])
            + " y : "
            + str(i[1])
            + " z : "
            + str(i[2])
        )


def translate(shape, base):
    # Input Object and displacement vector - return a transformed shape
    # return shape
    myPlacement = FreeCAD.Placement()
    myPlacement.move(base)
    mat1 = myPlacement.toMatrix()
    # print(mat1)
    mat2 = shape.Matrix
    mat = mat1.multiply(mat2)
    # print(mat)
    retShape = shape.copy()
    retShape.transformShape(mat, True)
    return retShape


def make_face3(v1, v2, v3):
    # helper method to create the faces
    wire = Part.makePolygon([v1, v2, v3, v1])
    face = Part.Face(wire)
    return face


def make_face4(v1, v2, v3, v4):
    # helper method to create the faces
    wire = Part.makePolygon([v1, v2, v3, v4, v1])
    face = Part.Face(wire)
    return face


def makeFrustrum(num, poly0, poly1):
    # return list of faces
    # print("Make Frustrum : "+str(num)+" Faces")
    faces = []
    for i in range(num):
        j = i + 1
        # print([poly0[i],poly0[j],poly1[j],poly1[i]])
        w = Part.makePolygon(
            [poly0[i], poly0[j], poly1[j], poly1[i], poly0[i]]
        )
        faces.append(Part.Face(w))
    # print("Number of Faces : "+str(len(faces)))
    return faces


def angleSectionSolid(fp, rmax, z, shape):
    # Different Solids have different rmax and height
    # print("angleSectionSolid")
    # print('rmax : '+str(rmax))
    # print('z : '+str(z))
    # print("aunit : "+fp.aunit)
    startPhiDeg = getAngleDeg(fp.aunit, fp.startphi)
    deltaPhiDeg = getAngleDeg(fp.aunit, fp.deltaphi)
    # print('delta')
    # print(deltaPhiDeg)
    # print('start')
    # print(startPhiDeg)
    v1 = FreeCAD.Vector(0, 0, 0)
    v2 = FreeCAD.Vector(rmax, 0, 0)
    v3 = FreeCAD.Vector(rmax, 0, z)
    v4 = FreeCAD.Vector(0, 0, z)

    f1 = make_face4(v1, v2, v3, v4)
    s1 = f1.revolve(v1, v4, 360 - deltaPhiDeg)
    # Problem with FreeCAD 0.18
    # s2 = s1.rotate(v1,v4,startPhiDeg)

    s2 = s1.rotate(v1, v4, deltaPhiDeg)

    # Part.show(s2)
    # return(shape.cut(s2))
    # return(s2)

    shape = shape.cut(s2)
    if startPhiDeg != 0:
        shape.rotate(
            FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), startPhiDeg
        )
    return shape


def indiceToRay(indiceIn):  # Thanks to Dam
    if indiceIn < 1:
        return 0
    else:
        lray = [0.0, 1.0]
        puissanceDown = 2
        while len(lray) <= indiceIn:
            for indiceTmp in range(1, puissanceDown, 2):
                lray.append(float(indiceTmp) / float(puissanceDown))
            puissanceDown = 2 * puissanceDown
        return lray[indiceIn]


def colorFromRay(rayIn):  # Thanks to Dam
    coeffR = coeffG = coeffB = 1.0

    if rayIn < 0.2 and rayIn >= 0.0:
        coeffR = 1.0
        coeffG = rayIn * 5.0
        coeffB = 0.0
    elif rayIn < 0.4:
        coeffR = 2.0 - (5.0 * rayIn)
        coeffG = 1.0
        coeffB = 0.0
    elif rayIn < 0.6:
        coeffR = 0.0
        coeffG = 1.0
        coeffB = rayIn * 5.0 - 2.0
    elif rayIn < 0.8:
        coeffR = 1.0
        coeffG = 4.0 - (5.0 * rayIn)
        coeffB = 1.0
    elif rayIn <= 1.0:
        coeffR = (5.0 * rayIn) - 4.0
        coeffG = 0.0
        coeffB = 1.0
    return (coeffR, coeffG, coeffB, 0.0)


def colourMaterial(m):

    if MaterialsList is None:
        return (0.5, 0.5, 0.5, 0.0)
    else:
        if m is None:
            return (0.5, 0.5, 0.5, 0.0)
        elif len(MaterialsList) <= 1:
            return (0.5, 0.5, 0.5, 0.0)
        elif m not in MaterialsList:
            return (0.5, 0.5, 0.5, 0.0)
        else:
            coeffRGB = MaterialsList.index(m)
            return colorFromRay(indiceToRay(coeffRGB))


def updateColour(obj, colour, material):
    if colour is None:
        colour = colourMaterial(material)
    obj.ViewObject.ShapeColor = colour
    # print(f'Colour {colour}')
    if colour is not None:
        obj.ViewObject.Transparency = int(colour[3] * 100)


def setTransparency(obj, value=70):
    obj.ViewObject.Transparency = value



def rotateAroundZ(nstep, z, r):
    #######################################
    # Create a polyhedron by rotation of two polylines around z-axis
    #
    # Input: nstep: number divisions along circle of revolution
    #        z   - list of z coordinates of polylines
    #        r   - list of r coordinates of polylines
    #
    verts = []
    verts.append(FreeCAD.Vector(0, 0, z[0]))
    verts.extend([FreeCAD.Vector(r[i], 0, z[i]) for i in range(0, len(z))])
    verts.append(FreeCAD.Vector(0, 0, z[len(z) - 1]))
    line = Part.makePolygon(verts)
    surf = line.revolve(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360)
    return Part.makeSolid(surf)


class GDMLColourMapEntry:
    def __init__(self, obj, colour, material):
        obj.addProperty(
            "App::PropertyColor", "colour", "GDMLColourMapEntry", "colour"
        ).colour = colour
        obj.addProperty(
            "App::PropertyEnumeration",
            "material",
            "GDMLColourMapEntry",
            "Material",
        )
        setMaterial(obj, material)


def indexBoolean(list, ln):
    # print('Length : '+str(ln))
    if ln > 3:
        # print(range(ln-3))
        for r in range(ln - 2, -1, -1):
            t = list[r].TypeId
            # print(t)
            if t == "Part::Cut" or t == "Part::Fuse" or t == "Part::Common":
                return r
    return -1


class GDMLsolid:
    def __init__(self, obj):
        """Init"""
        if hasattr(obj, "InList"):
            for j in obj.InList:
                if hasattr(j, "OutList"):
                    ln = len(j.OutList)
                    r = indexBoolean(j.OutList, ln)
                # print('index : '+str(r))
                if r >= 0:
                    if (ln - r) >= 2:
                        # print('Tool : '+obj.Label)
                        return  # Let Placement default to 0
        # obj.setEditorMode('Placement', 2)

    def getMaterial(self):
        return self.obj.material

    def scale(self, fp):
        print(f"Rescale : {fp.scale}")
        mat = FreeCAD.Matrix()
        mat.scale(fp.scale)
        fp.Shape = fp.Shape.transformGeometry(mat)
        fp.purgeTouched()

    # Diagnostic trace used while chasing recompute hangs.  OFF by default.
    # To enable, set the environment variable GDML_DEBUG_LOG=1 before
    # starting FreeCAD; lines are appended to gdml_loop.log in the system
    # temp directory (tempfile.gettempdir(), so it also works on Windows).
    # Previously this opened /tmp/gdml_loop.log on every execute and
    # mustExecute call of every GDML solid, growing the file without limit
    # (and failing on every call where /tmp does not exist, e.g. Windows).
    _logPath = (
        os.path.join(tempfile.gettempdir(), "gdml_loop.log")
        if os.environ.get("GDML_DEBUG_LOG")
        else None
    )

    @staticmethod
    def _log(msg):
        """Append a timestamped line to the debug log, if enabled."""
        if GDMLsolid._logPath is None:
            return
        import time
        try:
            with open(GDMLsolid._logPath, "a") as _f:
                _f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
        except Exception:
            pass

    def execute(self, fp):
        # The per-class execute counter that used to sit here never reset
        # after a normal run, so every 6th recompute of each solid skipped
        # createGeometry() without any message (keyed by fp.Name, so it was
        # also shared between documents).  Only the re-entry guard is kept.
        GDMLsolid._log(f"execute {self.__class__.__name__} {fp.Label}")
        if getattr(self, '_in_execute', False):
            GDMLsolid._log(f"  re-entry blocked {fp.Label}")
            fp.purgeTouched()
            return
        self._in_execute = True
        try:
            self.createGeometry(fp)
            fp.purgeTouched()
        finally:
            self._in_execute = False

    def mustExecute(self, fp=None):
        # Called for every object on every recompute - keep it free of I/O.
        return False

    def __getstate__(self):
        """When saving the document this object gets stored using Python's json
        module.
        Since we have some un-serializable parts here -- the Coin stuff --
        we must define this method\
        to return a tuple of all serializable objects or None."""
        if hasattr(self, "Type"):
            # print(f"getstate : Type {self.Type}")
            return {"type": self.Type}
        elif hasattr(self.Proxy, "Type"):
            # print(f"getstate : Type {self.Proxy.Type}")
            return {"type": self.Proxy.Type}

        else:
            print(f"Error GDMLsolid should have Type")
            #print(f" self {self}")
            pass

    def __setstate__(self, arg):
        """When restoring the serialized object from document we have the
        chance to set some internals here. Since no data were serialized
        nothing needs to be done here."""
        #print(f"setstate : arg {arg} type {type(arg)}")
        # Handle bug in FreeCAD 0.21.2 handling of json
        if arg is not None and arg != {}:
            if 'type' in arg:
                self.Type = arg["type"]
            else: #elif 'Type' in arg:
                self.Type = arg["Type"]
            #print(self.Type)


class GDMLcommon:
    def __init__(self, obj):
        """Init"""

    def __getstate__(self):
        """When saving the document this object gets stored using Python's
        json module.
        Since we have some un-serializable parts here -- the Coin stuff --
        we must define this method
        to return a tuple of all serializable objects or None."""
        if hasattr(self, "Type"):  # If not saved just return
            return {"type": self.Type}
        else:
            pass

    def __setstate__(self, arg):
        """When restoring the serialized object from document we have the
        chance to set some internals here.
        Since no data were serialized nothing needs to be done here."""
        # Handle bug in FreeCAD 0.21.2 handling of json
        #print(f"setstate : arg {arg} type {type(arg)}")
        if arg is not None and arg != {}:
            if 'type' in arg:
                self.Type = arg["type"]
            else: #elif 'Type' in arg:
                self.Type = arg["Type"]
            #print(self.Type)


class GDMLArb8(GDMLsolid):  # Thanks to Dam Lamb
    def __init__(
        self,
        obj,
        v1x,
        v1y,
        v2x,
        v2y,
        v3x,
        v3y,
        v4x,
        v4y,
        v5x,
        v5y,
        v6x,
        v6y,
        v7x,
        v7y,
        v8x,
        v8y,
        dz,
        lunit,
        material,
        colour=None,
    ):
        """Add some custom properties to our Tube feature"""
        obj.addProperty(
            "App::PropertyFloat", "v1x", "GDMLArb8", "vertex 1 x position"
        ).v1x = v1x
        obj.addProperty(
            "App::PropertyFloat", "v1y", "GDMLArb8", "vertex 1 y position"
        ).v1y = v1y
        obj.addProperty(
            "App::PropertyFloat", "v2x", "GDMLArb8", "vertex 2 x position"
        ).v2x = v2x
        obj.addProperty(
            "App::PropertyFloat", "v2y", "GDMLArb8", "vertex 2 y position"
        ).v2y = v2y
        obj.addProperty(
            "App::PropertyFloat", "v3x", "GDMLArb8", "vertex 3 x position"
        ).v3x = v3x
        obj.addProperty(
            "App::PropertyFloat", "v3y", "GDMLArb8", "vertex 3 y position"
        ).v3y = v3y
        obj.addProperty(
            "App::PropertyFloat", "v4x", "GDMLArb8", "vertex 4 x position"
        ).v4x = v4x
        obj.addProperty(
            "App::PropertyFloat", "v4y", "GDMLArb8", "vertex 4 y position"
        ).v4y = v4y
        obj.addProperty(
            "App::PropertyFloat", "v5x", "GDMLArb8", "vertex 5 x position"
        ).v5x = v5x
        obj.addProperty(
            "App::PropertyFloat", "v5y", "GDMLArb8", "vertex 5 y position"
        ).v5y = v5y
        obj.addProperty(
            "App::PropertyFloat", "v6x", "GDMLArb8", "vertex 6 x position"
        ).v6x = v6x
        obj.addProperty(
            "App::PropertyFloat", "v6y", "GDMLArb8", "vertex 6 y position"
        ).v6y = v6y
        obj.addProperty(
            "App::PropertyFloat", "v7x", "GDMLArb8", "vertex 7 x position"
        ).v7x = v7x
        obj.addProperty(
            "App::PropertyFloat", "v7y", "GDMLArb8", "vertex 7 y position"
        ).v7y = v7y
        obj.addProperty(
            "App::PropertyFloat", "v8x", "GDMLArb8", "vertex 8 x position"
        ).v8x = v8x
        obj.addProperty(
            "App::PropertyFloat", "v8y", "GDMLArb8", "vertex 8 y position"
        ).v8y = v8y
        obj.addProperty(
            "App::PropertyFloat", "dz", "GDMLArb8", "Half z Length"
        ).dz = dz
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLArb8", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLArb8", "Material"
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        obj.Proxy = self
        self.Type = "GDMLArb8"
        obj.Proxy.Type = "GDMLArb8"
        self.colour = colour

    def onChanged(self, fp, prop):
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in [
            "v1x",
            "v1y",
            "v2x",
            "v2y",
            "v3x",
            "v3y",
            "v4x",
            "v4y",
            "v5x",
            "v5y",
            "v6x",
            "v6y",
            "v7x",
            "v7y",
            "v8x",
            "v8y",
            "dz",
            "lunit",
        ]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)
            super().scale(fp)

    # def execute(self, fp): in GDMLsolid

    # http://geant4-userdoc.web.cern.ch/geant4-userdoc/UsersGuides/ForApplicationDeveloper/html/Detector/Geometry/geomSolids.html
    # The order of specification of the coordinates for the vertices in G4GenericTrap is important. The first four points are the vertices sitting on the -hz plane; the last four points are the vertices sitting on the +hz plane.
    #
    # The order of defining the vertices of the solid is the following:
    #
    #    point 0 is connected with points 1,3,4
    #    point 1 is connected with points 0,2,5
    #    point 2 is connected with points 1,3,6
    #    point 3 is connected with points 0,2,7
    #    point 4 is connected with points 0,5,7
    #    point 5 is connected with points 1,4,6
    #    point 6 is connected with points 2,5,7
    #    point 7 is connected with points 3,4,6

    def isTwisted(self, fp):
        ''' test if the upper face is twisted relative to the lower face
        Computation here mimics that in G4GenericTrap
        '''
        verts2D = [(fp.v1x, fp.v1y), (fp.v2x, fp.v2y), (fp.v3x, fp.v3y), (fp.v4x, fp.v4y),
                   (fp.v5x, fp.v5y), (fp.v6x, fp.v6y), (fp.v7x, fp.v7y), (fp.v8x, fp.v8y)]

        nv = 4

        tolerance = 1.E-03
        twisted = False
        for i in range(4):
            dx1 = verts2D[(i+1) % nv][0] - verts2D[i][0]
            dy1 = verts2D[(i+1) % nv][1] - verts2D[i][1]
            if dx1 == 0 and dy1 == 0:
                continue
            dx2 = verts2D[nv + (i+1) % nv][0] - verts2D[nv + i][0]
            dy2 = verts2D[nv + (i+1) % nv][1] - verts2D[nv + i][1]
            if dx2 == 0 and dy2 == 0:
                continue
            twist_angle = abs(dy1*dx2 - dx1*dy2)  # this is sin(angle)
            if twist_angle < tolerance:
                continue
            twisted = True
            break

        return twisted

    def createGeometry(self, fp):

        mul = GDMLShared.getMult(fp)
        subdivisions = 0
        if self.isTwisted(fp):
            subdivisions = 8

        # old construction was giving a Volume that was off by about 3%
        # compared to geant4's. So imitate geant4's construction

        pt1 = mul * FreeCAD.Vector(fp.v1x, fp.v1y, -fp.dz)
        pt2 = mul * FreeCAD.Vector(fp.v2x, fp.v2y, -fp.dz)
        pt3 = mul * FreeCAD.Vector(fp.v3x, fp.v3y, -fp.dz)
        pt4 = mul * FreeCAD.Vector(fp.v4x, fp.v4y, -fp.dz)
        pt5 = mul * FreeCAD.Vector(fp.v5x, fp.v5y, fp.dz)
        pt6 = mul * FreeCAD.Vector(fp.v6x, fp.v6y, fp.dz)
        pt7 = mul * FreeCAD.Vector(fp.v7x, fp.v7y, fp.dz)
        pt8 = mul * FreeCAD.Vector(fp.v8x, fp.v8y, fp.dz)

        verts3D = [pt1, pt2, pt3, pt4, pt5, pt6, pt7, pt8]


        faces = []
        faces.append(Part.Face(Part.makePolygon([verts3D[0], verts3D[3], verts3D[2], verts3D[1], verts3D[0]])))  # -fz plane
        # breakpoint()
        t = 0
        dt = 1./(subdivisions+1)
        u0 = verts3D[4] - verts3D[0]
        u1 = verts3D[5] - verts3D[1]
        u2 = verts3D[6] - verts3D[2]
        u3 = verts3D[7] - verts3D[3]
        for i in range(subdivisions+1):
            j = i*4
            faces.append(Part.Face(Part.makePolygon([verts3D[0] + t * u0, verts3D[1]  + t * u1, verts3D[0] + (t + dt) * u0, verts3D[0] + t * u0])))
            faces.append(Part.Face(Part.makePolygon([verts3D[0] + (t + dt) * u0, verts3D[1]  + t * u1, verts3D[1] + (t + dt) * u1, verts3D[0] + (t + dt) * u0])))

            faces.append(Part.Face(Part.makePolygon([verts3D[1] + t * u1, verts3D[2]  + t * u2, verts3D[1] + (t + dt) * u1, verts3D[1] + t * u1])))
            faces.append(Part.Face(Part.makePolygon([verts3D[1] + (t + dt) * u1, verts3D[2]  + t * u2, verts3D[2] + (t + dt) * u2, verts3D[1] + (t + dt) * u1])))

            faces.append(Part.Face(Part.makePolygon([verts3D[2] + t * u2, verts3D[3]  + t * u3, verts3D[2] + (t + dt) * u2, verts3D[2] + t * u2])))
            faces.append(Part.Face(Part.makePolygon([verts3D[2] + (t + dt) * u2, verts3D[3]  + t * u3, verts3D[3] + (t + dt) * u3, verts3D[2] + (t + dt) * u2])))

            faces.append(Part.Face(Part.makePolygon([verts3D[3] + t * u3, verts3D[0]  + t * u0, verts3D[3] + (t + dt) * u3, verts3D[3] + t * u3])))
            faces.append(Part.Face(Part.makePolygon([verts3D[3] + (t + dt) * u3, verts3D[0]  + t * u0, verts3D[0] + (t + dt) * u0, verts3D[3] + (t + dt) * u3])))

            t += dt

        faces.append(Part.Face(Part.makePolygon([verts3D[4], verts3D[5], verts3D[6], verts3D[7], verts3D[4]])))  # +fz plane

        fp.Shape = Part.makeSolid(Part.makeShell(faces))

        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLBox(GDMLsolid):
    def __init__(self, obj, x, y, z, lunit, material, colour=None):
        super().__init__(obj)
        """Add some custom properties to our Box feature"""
        GDMLShared.trace("GDMLBox init")
        # GDMLShared.trace("material : "+material)
        obj.addProperty("App::PropertyFloat", "x", "GDMLBox", "Length x").x = x
        obj.addProperty("App::PropertyFloat", "y", "GDMLBox", "Length y").y = y
        obj.addProperty("App::PropertyFloat", "z", "GDMLBox", "Length z").z = z
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLBox", "lunit"
        )
        setLengthQuantity(obj, lunit)
        #obj.lunit = LengthQuantityList.index(lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLBox", "Material"
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
            # Suppress Placement - position & Rotation via parent App::Part
            # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLBox"
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLBox"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        # Changing Shape in createGeometry will redrive onChanged
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["x", "y", "z", "lunit"]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

        # execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        # print('createGeometry')

        if (hasattr(fp,'x') and hasattr(fp,'y') and hasattr(fp,'z')) :

            mul = GDMLShared.getMult(fp)
            GDMLShared.trace("mul : " + str(mul))
            x = mul * fp.x
            y = mul * fp.y
            z = mul * fp.z
            box = Part.makeBox(x, y, z)
            base = FreeCAD.Vector(-x / 2, -y / 2, -z / 2)
            fp.Shape = translate(box, base)
        if hasattr(fp, "scale"):
            super().scale(fp)
            fp.purgeTouched()

    def OnDocumentRestored(self, obj):
        print("Doc Restored")


class GDMLCone(GDMLsolid):
    def __init__(
        self,
        obj,
        rmin1,
        rmax1,
        rmin2,
        rmax2,
        z,
        startphi,
        deltaphi,
        aunit,
        lunit,
        material,
        colour=None,
    ):
        super().__init__(obj)
        """Add some custom properties to our Cone feature"""
        obj.addProperty(
            "App::PropertyFloat", "rmin1", "GDMLCone", "Min Radius 1"
        ).rmin1 = rmin1
        obj.addProperty(
            "App::PropertyFloat", "rmax1", "GDMLCone", "Max Radius 1"
        ).rmax1 = rmax1
        obj.addProperty(
            "App::PropertyFloat", "rmin2", "GDMLCone", "Min Radius 2"
        ).rmin2 = rmin2
        obj.addProperty(
            "App::PropertyFloat", "rmax2", "GDMLCone", "Max Radius 2"
        ).rmax2 = rmax2
        obj.addProperty(
            "App::PropertyFloat", "z", "GDMLCone", "Height of Cone"
        ).z = z
        obj.addProperty(
            "App::PropertyFloat", "startphi", "GDMLCone", "Start Angle"
        ).startphi = startphi
        obj.addProperty(
            "App::PropertyFloat", "deltaphi", "GDMLCone", "Delta Angle"
        ).deltaphi = deltaphi
        obj.addProperty(
            "App::PropertyEnumeration", "aunit", "GDMLCone", "aunit"
        )
        setAngleQuantity(obj, aunit)
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLCone", "lunit"
        )
        setLengthQuantity(obj, lunit)

        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLCone", "Material"
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLCone"
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLCone"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in [
            "rmin1",
            "rmax1",
            "rmin2",
            "rmax2",
            "z",
            "startphi",
            "deltaphi",
            "aunit",
            "lunit",
        ]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        # print("fp : ")
        # print(vars(fp))
        # if all((fp.rmin1,fp.rmin2,fp.rmax1,fp.rmax2,fp.z)) :
        if (
            hasattr(fp, "rmin1")
            and hasattr(fp, "rmax1")
            and hasattr(fp, "rmin2")
            and hasattr(fp, "rmax2")
            and hasattr(fp, "z")
        ):
            # Need to add code to check variables will make a valid cone
            # i.e.max > min etc etc
            # print("execute cone")
            mul = GDMLShared.getMult(fp)
            rmin1 = mul * fp.rmin1
            rmin2 = mul * fp.rmin2
            rmax1 = mul * fp.rmax1
            rmax2 = mul * fp.rmax2
            z = mul * fp.z
            # print(mul)
            # print(rmax1)
            # print(rmax2)
            # print(rmin1)
            # print(rmin2)
            # print(z)
            if rmax1 != rmax2:
                cone1 = Part.makeCone(rmax1, rmax2, z)
            else:
                cone1 = Part.makeCylinder(rmax1, z)

            if rmin1 != 0 and rmin2 != 0:
                if rmin1 != rmin2:
                    cone2 = Part.makeCone(rmin1, rmin2, z)
                else:
                    cone2 = Part.makeCylinder(rmin1, z)

                if rmax1 > rmin1:
                    cone3 = cone1.cut(cone2)
                else:
                    cone3 = cone2.cut(cone1)
            else:
                cone3 = cone1
            base = FreeCAD.Vector(0, 0, -z / 2)
            if checkFullCircle(fp.aunit, fp.deltaphi) is False:
                rmax = max(rmax1, rmax2)
                cone = angleSectionSolid(fp, rmax, z, cone3)
                fp.Shape = translate(cone, base)
            else:
                fp.Shape = translate(cone3, base)
            if hasattr(fp, "scale"):
                super().scale(fp)
            fp.purgeTouched()


class GDMLElCone(GDMLsolid):
    def __init__(self, obj, dx, dy, zmax, zcut, lunit, material, colour=None):
        super().__init__(obj)
        """Add some custom properties to our ElCone feature"""
        obj.addProperty(
            "App::PropertyFloat", "dx", "GDMLElCone", "x semi axis"
        ).dx = dx
        obj.addProperty(
            "App::PropertyFloat", "dy", "GDMLElCone", "y semi axis"
        ).dy = dy
        obj.addProperty(
            "App::PropertyFloat", "zmax", "GDMLElCone", "z length"
        ).zmax = zmax
        obj.addProperty(
            "App::PropertyFloat", "zcut", "GDMLElCone", "z cut"
        ).zcut = zcut
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLElCone", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLElCone", "Material"
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLElCone"
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLElCone"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["dx", "dy", "zmax", "zcut", "lunit"]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        # Form the Web page documentation page for elliptical cone:
        # https://geant4-userdoc.web.cern.ch/UsersGuides/ForApplicationDeveloper/html/Detector/Geometry/geomSolids.html
        # the parametric equation of the elliptical cone:
        # x = dx*(zmax - u) * cos(v), v = 0..2Pi (note, as of 2021-11-21,
        # web page mistakenly shows /u)
        # y = dy*(zmax - u) * sin(v)
        # z = u, u = -zcut..zcut
        # Therefore the bottom base of the cone (at z=u=-zcut) has
        # xmax = dxmax = dx*(zmax+zcut)
        # and ymax=dymax = dy*(zmax+zcut)
        # The ellipse at the top has simi-major axis dx*(zmax-zcut) and
        # semiminor axis dy*(zmax-zcut)
        # as per the above, the "bottom of the cone is at z = -zcut
        # Note that dx is a SCALING factor for the semi major axis,
        # NOT the actual semi major axis
        # ditto for dy

        mul = GDMLShared.getMult(fp)
        # Semi axis values so need to double
        dx = fp.dx
        dy = fp.dy
        zcut = fp.zcut * mul
        zmax = fp.zmax * mul
        a_bot = dx*(zmax + zcut)
        a_top = dx*(zmax - zcut)
        b_bot = dy*(zmax + zcut)
        b_top = dy*(zmax - zcut)

        if dx > dy:
            ellipse_bot = Part.Ellipse(FreeCAD.Vector(0, 0, 0), a_bot, b_bot)
            ellipse_top = Part.Ellipse(FreeCAD.Vector(0, 0, 0), a_top, b_top)
        else:
            ellipse_bot = Part.Ellipse(FreeCAD.Vector(0, 0, 0), b_bot, a_bot)
            ellipse_top = Part.Ellipse(FreeCAD.Vector(0, 0, 0), b_top, a_top)

        edge_bot = Part.Edge(ellipse_bot)
        edge_top = Part.Edge(ellipse_top)

        if dy > dx:
            edge_bot.rotate(FreeCAD.Vector(0,0,0), FreeCAD.Vector(0,0,1), 90)
            edge_top.rotate(FreeCAD.Vector(0,0,0), FreeCAD.Vector(0,0,1), 90)
        edge_bot.translate(FreeCAD.Vector(0, 0, -zcut))
        edge_top.translate(FreeCAD.Vector(0, 0, zcut))

        wire_bot = Part.Wire(edge_bot)
        wire_top = Part.Wire(edge_top)
        solid = Part.makeLoft([wire_bot, wire_top], True, False)

        fp.Shape = solid
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLEllipsoid(GDMLsolid):
    def __init__(
        self, obj, ax, by, cz, zcut1, zcut2, lunit, material, colour=None
    ):
        super().__init__(obj)
        """Add some custom properties to our Elliptical Tube feature"""
        obj.addProperty(
            "App::PropertyFloat", "ax", "GDMLEllipsoid", "x semi axis"
        ).ax = ax
        obj.addProperty(
            "App::PropertyFloat", "by", "GDMLEllipsoid", "y semi axis"
        ).by = by
        obj.addProperty(
            "App::PropertyFloat", "cz", "GDMLEllipsoid", "z semi axis"
        ).cz = cz
        obj.addProperty(
            "App::PropertyFloat", "zcut1", "GDMLEllipsoid", "z axis cut1"
        ).zcut1 = zcut1
        obj.addProperty(
            "App::PropertyFloat", "zcut2", "GDMLEllipsoid", "z axis1 cut2"
        ).zcut2 = zcut2
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLEllipsoid", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLEllipsoid", "Material"
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLEllipsoid"
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLEllipsoid"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["ax", "by", "cz", "zcut1", "zcut2", "lunit"]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        mul = GDMLShared.getMult(fp)
        sphere = Part.makeSphere(100)  # 100= sphere radius = 1/2 diameter
        ax = fp.ax * mul
        by = fp.by * mul
        cz = fp.cz * mul
        mat = FreeCAD.Matrix()
        mat.unity()
        mat.A11 = ax / 100
        mat.A22 = by / 100
        mat.A33 = cz / 100
        mat.A44 = 1

        if fp.zcut1 is not None:
            zcut1 = fp.zcut1 * mul
        else:
            zcut1 = -2 * cz

        if fp.zcut2 is not None:
            zcut2 = fp.zcut2 * mul
        else:
            zcut2 = 2 * cz

        # Geant4 takes both cuts at 0 (GDML's default) as no cuts
        if zcut1 == 0 and zcut2 == 0:
            zcut1, zcut2 = -cz, cz

        GDMLShared.trace("zcut2 : " + str(zcut2))
        t1ellipsoid = sphere.transformGeometry(mat)
        if zcut2 > -cz and zcut2 < cz:  # Remove from upper z
            box1 = Part.makeBox(2 * ax, 2 * by, 2 * cz)
            pl = FreeCAD.Placement()
            # Only need to move to semi axis
            pl.move(FreeCAD.Vector(-ax, -by, zcut2))
            box1.Placement = pl
            t2ellipsoid = t1ellipsoid.cut(box1)
        else:
            t2ellipsoid = t1ellipsoid
        if zcut1 < zcut2 and zcut1 > -cz and zcut1 < cz:
            box2 = Part.makeBox(2 * ax, 2 * by, 2 * cz)
            pl = FreeCAD.Placement()
            # cut with the upper edge of the box
            pl.move(FreeCAD.Vector(-ax, -by, -2 * cz + zcut1))
            box2.Placement = pl
            shape = t2ellipsoid.cut(box2)
        else:
            shape = t2ellipsoid

        base = FreeCAD.Vector(0, 0, 0)
        fp.Shape = translate(shape, base)
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLElTube(GDMLsolid):
    def __init__(self, obj, dx, dy, dz, lunit, material, colour=None):
        super().__init__(obj)
        """Add some custom properties to our Elliptical Tube feature"""
        obj.addProperty(
            "App::PropertyFloat", "dx", "GDMLElTube", "x semi axis1"
        ).dx = dx
        obj.addProperty(
            "App::PropertyFloat", "dy", "GDMLElTube", "y semi axis1"
        ).dy = dy
        obj.addProperty(
            "App::PropertyFloat", "dz", "GDMLElTube", "z half height"
        ).dz = dz
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLElTube", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLElTube", "Material"
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLElTube"
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLElTube"

    def onChanged(self, fp, prop):
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        """Do something when a property has changed"""
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["dx", "dy", "dz", "lunit"]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        mul = GDMLShared.getMult(fp)
        dx = fp.dx * mul
        dy = fp.dy * mul
        h = 2 * fp.dz * mul
        if dy > dx:
            ellipse = Part.Ellipse(FreeCAD.Vector(0, 0, 0), dy, dx)
        else:
            ellipse = Part.Ellipse(FreeCAD.Vector(0, 0, 0), dx, dy)
        edge = Part.Edge(ellipse)
        edge.translate(FreeCAD.Vector(0,0,-h/2))
        if dy > dx:
            edge.rotate(FreeCAD.Vector(0,0,0), FreeCAD.Vector(0,0,1), 90)
        wire = Part.Wire(edge)
        face = Part.Face(wire)
        solid = face.extrude(FreeCAD.Vector(0, 0, h))

        fp.Shape = solid
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLOrb(GDMLsolid):
    def __init__(self, obj, r, lunit, material, colour=None):
        super().__init__(obj)
        """Add some custom properties for Polyhedra feature"""
        obj.addProperty("App::PropertyFloat", "r", "GDMLOrb", "Radius").r = r
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLOrb", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLOrb", "Material"
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLOrb"
        self.Object = obj
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLOrb"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["r", "lunit"]:
            # print(dir(fp))
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        # GDMLShared.setTrace(True)
        GDMLShared.trace("Execute Orb")
        mul = GDMLShared.getMult(fp.lunit)
        r = mul * fp.r
        fp.Shape = Part.makeSphere(r)
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLPara(GDMLsolid):
    def __init__(
        self,
        obj,
        x,
        y,
        z,
        alpha,
        theta,
        phi,
        aunit,
        lunit,
        material,
        colour=None,
    ):
        super().__init__(obj)
        """Add some custom properties for Polyhedra feature"""
        obj.addProperty("App::PropertyFloat", "x", "GDMLParapiped", "x").x = x
        obj.addProperty("App::PropertyFloat", "y", "GDMLParapiped", "y").y = y
        obj.addProperty("App::PropertyFloat", "z", "GDMLParapiped", "z").z = z
        obj.addProperty(
            "App::PropertyFloat", "alpha", "GDMLParapiped", "Angle with y axis"
        ).alpha = alpha
        obj.addProperty(
            "App::PropertyFloat",
            "theta",
            "GDMLParapiped",
            "Polar Angle with faces",
        ).theta = theta
        obj.addProperty(
            "App::PropertyFloat",
            "phi",
            "GDMLParapiped",
            "Azimuthal Angle with faces",
        ).phi = phi
        obj.addProperty(
            "App::PropertyEnumeration", "aunit", "GDMLParapiped", "aunit"
        )
        setAngleQuantity(obj, aunit)
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLParapiped", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLParapiped", "Material"
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLPara"
        self.colour = colour
        self.Object = obj
        obj.Proxy = self
        obj.Proxy.Type = "GDMLPara"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["x", "y", "z", "alpha", "theta", "phi", "aunit", "lunit"]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        # GDMLShared.setTrace(True)
        GDMLShared.trace("Execute Polyparallepiped")
        mul = GDMLShared.getMult(fp)
        x = mul * fp.x
        y = mul * fp.y
        z = mul * fp.z
        alpha = getAngleRad(fp.aunit, fp.alpha)
        theta = getAngleRad(fp.aunit, fp.theta)
        phi = getAngleRad(fp.aunit, fp.phi)
        # Vertexes
        v1 = FreeCAD.Vector(0, 0, 0)
        v2 = FreeCAD.Vector(x, 0, 0)
        v3 = FreeCAD.Vector(x, y, 0)
        v4 = FreeCAD.Vector(0, y, 0)
        v5 = FreeCAD.Vector(0, 0, z)
        v6 = FreeCAD.Vector(x, 0, z)
        v7 = FreeCAD.Vector(x, y, z)
        v8 = FreeCAD.Vector(0, y, z)
        #
        # xy faces
        #
        vxy1 = [v1, v4, v3, v2, v1]
        vxy2 = [v5, v6, v7, v8, v5]
        #
        # zx faces
        #
        vzx1 = [v1, v2, v6, v5, v1]
        vzx2 = [v3, v4, v8, v7, v3]
        #
        # yz faces
        #
        vyz1 = [v5, v8, v4, v1, v5]
        vyz2 = [v2, v3, v7, v6, v2]

        # Apply alpha angle distortions: the face at +y is shifted along x
        # by y * tan(alpha), as in G4Para
        #
        dx = y * math.tan(alpha)
        for i in range(0, 4):
            vzx2[i][0] += dx
        #
        # apply theta, phi distortions
        #
        rho = z * math.tan(theta)
        dx = rho * math.cos(phi)
        dy = rho * math.sin(phi)
        for i in range(0, 4):
            vxy2[i][0] += dx
            vxy2[i][1] += dy

        fxy1 = Part.Face(Part.makePolygon(vxy1))
        fxy2 = Part.Face(Part.makePolygon(vxy2))
        fzx1 = Part.Face(Part.makePolygon(vzx1))
        fzx2 = Part.Face(Part.makePolygon(vzx2))
        fyz1 = Part.Face(Part.makePolygon(vyz1))
        fyz2 = Part.Face(Part.makePolygon(vyz2))

        shell = Part.makeShell([fxy1, fxy2, fzx1, fzx2, fyz1, fyz2])
        solid = Part.makeSolid(shell)

        # center is mid point of diagonal
        #
        center = (v7 - v1) / 2
        fp.Shape = translate(solid, -center)
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLHype(GDMLsolid):
    def __init__(
        self,
        obj,
        rmin,
        rmax,
        z,
        inst,
        outst,
        aunit,
        lunit,
        material,
        colour=None,
    ):
        super().__init__(obj)
        """Add some custom properties for Hyperbolic Tube feature"""
        obj.addProperty(
            "App::PropertyFloat", "rmin", "GDMLHype", "inner radius at z=0"
        ).rmin = rmin
        obj.addProperty(
            "App::PropertyFloat", "rmax", "GDMLHype", "outer radius at z=0"
        ).rmax = rmax
        obj.addProperty(
            "App::PropertyFloat", "z", "GDMLHype", "Tube length"
        ).z = z
        obj.addProperty(
            "App::PropertyFloat", "inst", "GDMLHype", "Inner stereo"
        ).inst = inst
        obj.addProperty(
            "App::PropertyFloat", "outst", "GDMLHype", "Outer stero"
        ).outst = outst
        obj.addProperty(
            "App::PropertyEnumeration", "aunit", "GDMLHype", "aunit"
        )
        setAngleQuantity(obj, aunit)
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLHype", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLHype", "Material"
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLHype"
        self.colour = colour
        self.Object = obj
        obj.Proxy = self
        obj.Proxy.Type = "GDMLHype"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["rmin", "rmax", "z", "inst", "outst", "aunit", "lunit"]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        # GDMLShared.setTrace(True)
        GDMLShared.trace("Execute Hyperbolic Tube")
        # this should probably be a global variable, but
        # for now adopt the value used in geant4.10.07.p02
        NUMBER_OF_DIVISIONS = 36
        mul = GDMLShared.getMult(fp)
        rmin = mul * fp.rmin
        rmax = mul * fp.rmax
        z = mul * fp.z
        inst = getAngleRad(fp.aunit, fp.inst)
        outst = getAngleRad(fp.aunit, fp.outst)
        sqrtan1 = math.tan(inst)
        sqrtan1 *= sqrtan1
        sqrtan2 = math.tan(outst)
        sqrtan2 *= sqrtan2

        # mirroring error checking in HepPolyhedron.cc
        k = 0
        if rmin < 0.0 or rmax < 0.0 or rmin >= rmax:
            k = 1
        if z <= 0.0:
            k += 2

        if k != 0:
            errmsg = "HepPolyhedronHype: error in input parameters: "
            if (k & 1) != 0:
                errmsg += " (radii)"
            if (k & 2) != 0:
                errmsg += " (half-length)"
            print(errmsg)
            print(f" rmin= {rmin} rmax= {rmax}  z= {z}")
            return

        # Prepare two polylines
        ns = NUMBER_OF_DIVISIONS
        if ns < 3:
            ns = 3
        if sqrtan1 == 0.0:
            nz1 = 2
        else:
            nz1 = ns + 1
        if sqrtan2 == 0.0:
            nz2 = 2
        else:
            nz2 = ns + 1

        halfZ = z / 2
        #
        # solid generated by external hyperbeloid
        dz2 = z / (nz2 - 1)
        zz = [halfZ - dz2 * i for i in range(0, nz2)]
        rr = [math.sqrt(sqrtan2 * zi * zi + rmax * rmax) for zi in zz]
        outersolid = rotateAroundZ(NUMBER_OF_DIVISIONS, zz, rr)
        fp.Shape = outersolid

        if rmin != 0:
            #
            # solid generated by internal hyperbeloid
            dz1 = z / (nz1 - 1)
            zz = [halfZ - dz1 * i for i in range(0, nz1)]
            rr = [math.sqrt(sqrtan1 * zi * zi + rmin * rmin) for zi in zz]
            innersolid = rotateAroundZ(NUMBER_OF_DIVISIONS, zz, rr)
            fp.Shape = outersolid.cut(innersolid)
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLParaboloid(GDMLsolid):
    def __init__(self, obj, rlo, rhi, dz, lunit, material, colour=None):
        super().__init__(obj)
        """Add some custom properties for the Paraboloid feature"""
        obj.addProperty(
            "App::PropertyFloat", "rlo", "GDMLParaboloid", "radius at -z/2"
        ).rlo = rlo
        obj.addProperty(
            "App::PropertyFloat", "rhi", "GDMLParaboloid", "radius at +z/2"
        ).rhi = rhi
        obj.addProperty(
            "App::PropertyFloat",
            "dz",
            "GDMLParaboloid",
            "Paraboloid half length",
        ).dz = dz
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLParaboloid", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration",
            "material",
            "GDMLParaboloid",
            "Material",
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLParaboloid"
        self.colour = colour
        self.Object = obj
        obj.Proxy = self
        obj.Proxy.Type = "GDMLParaboloid"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["rlo", "rhi", "z", "lunit"]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        # GDMLShared.setTrace(True)
        GDMLShared.trace("Execute Hyperbolic Tube")
        # this should probably be a global variable, but
        # for now adopt the value used in geant4.10.07.p02
        NUMBER_OF_DIVISIONS = 24
        mul = GDMLShared.getMult(fp)
        rlo = mul * fp.rlo
        rhi = mul * fp.rhi
        dz = mul * fp.dz
        if dz < 0 or rlo > rhi:
            errmsg = "paraboloid: error in input parameters: dz < 0 and/or rlo > rhi"
            print(errmsg)
            print(f" rlo= {rlo} rhi= {rhi}  dz= {dz}")
            return

        # Prepare polylines
        ns = NUMBER_OF_DIVISIONS
        # paraboloid given by following equation:
        # rho^2 = k1 * z + k2, (rho = distance of point on surface from z-axis)
        # k1 and k2 can be obtained from requirement:
        # rlo^2 = k1*(-dz) + k2
        # rhi^2 = k1*(dz) + k2
        k1 = (rhi * rhi - rlo * rlo) / (2 * dz)
        k2 = (rhi * rhi + rlo * rlo) / 2
        #
        # solid generated by external hyperbeloid
        deltaz = 2 * dz / (ns - 1)
        zz = [dz - deltaz * i for i in range(0, ns)]
        rr = [math.sqrt(k1 * zi + k2) for zi in zz]
        outersolid = rotateAroundZ(NUMBER_OF_DIVISIONS, zz, rr)
        fp.Shape = outersolid
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLPolyhedra(GDMLsolid):
    def __init__(
        self,
        obj,
        startphi,
        deltaphi,
        numsides,
        aunit,
        lunit,
        material,
        colour=None,
    ):
        super().__init__(obj)
        """Add some custom properties for Polyhedra feature"""
        obj.addProperty(
            "App::PropertyFloat", "startphi", "GDMLPolyhedra", "Start Angle"
        ).startphi = startphi
        obj.addProperty(
            "App::PropertyFloat", "deltaphi", "GDMLPolyhedra", "Delta Angle"
        ).deltaphi = deltaphi
        obj.addProperty(
            "App::PropertyInteger",
            "numsides",
            "GDMLPolyhedra",
            "Number of Side",
        ).numsides = numsides
        obj.addProperty(
            "App::PropertyEnumeration", "aunit", "GDMLPolyhedra", "aunit"
        )
        setAngleQuantity(obj, aunit)
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLPolyhdera", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLPolyhedra", "Material"
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLPolyhedra"
        self.colour = colour
        self.Object = obj
        obj.Proxy = self
        obj.Proxy.Type = "GDMLPolyhedra"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["startphi", "deltaphi", "numsides", "aunit", "lunit"]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        from math import sin, cos, pi

        # GDMLShared.setTrace(True)
        GDMLShared.trace("Execute Polyhedra")
        parms = fp.OutList
        GDMLShared.trace("Number of parms : " + str(len(parms)))
        numsides = fp.numsides
        GDMLShared.trace("Number of sides : " + str(numsides))
        mul = GDMLShared.getMult(fp)
        z0 = parms[0].z * mul
        rmin0 = parms[0].rmin * mul
        rmax0 = parms[0].rmax * mul
        GDMLShared.trace("Top z    : " + str(z0))
        GDMLShared.trace("Top rmin : " + str(rmin0))
        GDMLShared.trace("Top rmax : " + str(rmax0))
        fullCircle = checkFullCircle(fp.aunit, fp.deltaphi)
        faces = []
        # numsides = int(numsides * 360 / getAngleDeg(fp.aunit, fp.deltaphi))
        # Deal with Inner Top Face
        # Could be point rmin0 = rmax0 = 0
        dPhi = getAngleRad(fp.aunit, fp.deltaphi) / numsides
        phi0 = getAngleRad(fp.aunit, fp.startphi)
        rp = rmin0 / cos(dPhi / 2)
        inner_poly0 = [
            FreeCAD.Vector(
                rp * cos(phi0 + i * dPhi), rp * sin(phi0 + i * dPhi), z0
            )
            for i in range(numsides + 1)
        ]
        rp = rmax0 / cos(dPhi / 2)
        outer_poly0 = [
            FreeCAD.Vector(
                rp * cos(phi0 + i * dPhi), rp * sin(phi0 + i * dPhi), z0
            )
            for i in range(numsides + 1)
        ]
        bottom_verts = inner_poly0 + outer_poly0[::-1]
        bottom_verts.append(bottom_verts[0])
        if rmax0 > 0:
            faces.append(Part.Face(Part.makePolygon(bottom_verts)))
        for ptr in parms[1:]:
            z1 = ptr.z * mul
            rmin1 = ptr.rmin * mul
            rmax1 = ptr.rmax * mul
            GDMLShared.trace("z1    : " + str(z1))
            GDMLShared.trace("rmin1 : " + str(rmin1))
            GDMLShared.trace("rmax1 : " + str(rmax1))
            # Concat face lists
            rp = rmin1 / cos(dPhi / 2)
            inner_poly1 = [
                FreeCAD.Vector(
                    rp * cos(phi0 + i * dPhi), rp * sin(phi0 + i * dPhi), z1
                )
                for i in range(numsides + 1)
            ]
            faces = faces + makeFrustrum(numsides, inner_poly0, inner_poly1)
            inner_poly0 = inner_poly1
            # Deal with Outer
            rp = rmax1 / cos(dPhi / 2)
            outer_poly1 = [
                FreeCAD.Vector(
                    rp * cos(phi0 + i * dPhi), rp * sin(phi0 + i * dPhi), z1
                )
                for i in range(numsides + 1)
            ]
            faces = faces + makeFrustrum(numsides, outer_poly0, outer_poly1)
            # update for next zsection
            outer_poly0 = outer_poly1
            z0 = z1

        if not fullCircle:  # build side faces
            side0_verts = []
            for p in parms:
                r = p.rmax * mul / cos(dPhi / 2)
                side0_verts.append(
                    FreeCAD.Vector(r * cos(phi0), r * sin(phi0), p.z)
                )
            for p in reversed(parms):
                r = p.rmin * mul / cos(dPhi / 2)
                side0_verts.append(
                    FreeCAD.Vector(r * cos(phi0), r * sin(phi0), p.z)
                )
            side0_verts.append(side0_verts[0])
            faces.append(Part.Face(Part.makePolygon(side0_verts)))
            siden_verts = []
            phi = phi0 + numsides * dPhi
            for p in parms:
                r = p.rmax * mul / cos(dPhi / 2)
                siden_verts.append(
                    FreeCAD.Vector(r * cos(phi), r * sin(phi), p.z)
                )
            for p in reversed(parms):
                r = p.rmin * mul / cos(dPhi / 2)
                siden_verts.append(
                    FreeCAD.Vector(r * cos(phi), r * sin(phi), p.z)
                )
            siden_verts.append(siden_verts[0])
            faces.append(Part.Face(Part.makePolygon(siden_verts)))

        # add top polygon face
        top_verts = outer_poly1 + inner_poly1[::-1]
        top_verts.append(top_verts[0])
        if rmax1 > 0:
            faces.append(Part.Face(Part.makePolygon(top_verts)))
        GDMLShared.trace("Total Faces : " + str(len(faces)))
        shell = Part.makeShell(faces)
        fp.Shape = Part.makeSolid(shell)
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLGenericPolyhedra(GDMLsolid):
    def __init__(
        self,
        obj,
        startphi,
        deltaphi,
        numsides,
        aunit,
        lunit,
        material,
        colour=None,
    ):
        super().__init__(obj)
        """Add some custom properties for Generic Polyhedra feature"""
        obj.addProperty(
            "App::PropertyFloat",
            "startphi",
            "GDMLGenericPolyhedra",
            "Start Angle",
        ).startphi = startphi
        obj.addProperty(
            "App::PropertyFloat",
            "deltaphi",
            "GDMLGenericPolyhedra",
            "Delta Angle",
        ).deltaphi = deltaphi
        obj.addProperty(
            "App::PropertyInteger",
            "numsides",
            "GDMLGenericPolyhedra",
            "Number of Side",
        ).numsides = numsides
        obj.addProperty(
            "App::PropertyEnumeration",
            "aunit",
            "GDMLGenericPolyhedra",
            "aunit",
        )
        setAngleQuantity(obj, aunit)
        obj.addProperty(
            "App::PropertyEnumeration",
            "lunit",
            "GDMLGenericPolyhdera",
            "lunit",
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration",
            "material",
            "GDMLGenericPolyhedra",
            "Material",
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLGenericPolyhedra"
        self.colour = colour
        self.Object = obj
        obj.Proxy = self
        obj.Proxy.Type = "GDMLGenericPolyhedra"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["startphi", "deltaphi", "numsides", "aunit", "lunit"]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        # GDMLShared.setTrace(True)
        GDMLShared.trace("Execute GenericPolyhedra")
        rzpoints = fp.OutList
        if len(rzpoints) < 3:
            print("Error in genericPolyhedra: number of rzpoints less than 3")
            return
        GDMLShared.trace("Number of rzpoints : " + str(len(rzpoints)))
        numsides = fp.numsides
        GDMLShared.trace("Number of sides : " + str(numsides))
        mul = GDMLShared.getMult(fp)
        faces = []
        startphi = getAngleRad(fp.aunit, fp.startphi)
        dphi = getAngleRad(fp.aunit, fp.deltaphi) / numsides
        # form vertexes
        verts = []
        for ptr in rzpoints:
            z = ptr.z * mul
            r = ptr.r * mul
            phi = startphi
            for i in range(0, numsides + 1):
                v = FreeCAD.Vector(r * math.cos(phi), r * math.sin(phi), z)
                verts.append(v)
                phi += dphi

        numverts = len(verts)
        stride = numsides + 1
        # outer faces
        for k0 in range(0, numverts - stride, stride):
            for i in range(0, numsides):
                k = k0 + i
                wire = Part.makePolygon(
                    [
                        verts[k],
                        verts[k + stride],
                        verts[k + stride + 1],
                        verts[k + 1],
                        verts[k],
                    ]
                )
                f = Part.Face(wire)
                if f.Area != 0:
                    faces.append(f)

        # inner faces
        for i in range(0, numsides):
            k = numverts - stride + i
            wire = Part.makePolygon(
                [verts[i], verts[k], verts[k + 1], verts[i + 1], verts[i]]
            )
            f = Part.Face(wire)
            if f.Area != 0:
                faces.append(f)

        # side faces
        if checkFullCircle(fp.aunit, fp.deltaphi) is False:
            verts1 = [
                verts[k] for k in range(0, numverts - stride + 1, stride)
            ]
            verts1.append(verts1[0])
            wire = Part.makePolygon(verts1)
            faces.append(Part.Face(wire))
            verts1 = [verts[k] for k in range(numsides, numverts, stride)]
            verts1.append(verts1[0])
            wire = Part.makePolygon(verts1)
            f = Part.Face(wire)
            if f.Area != 0:
                faces.append(f)

        shell = Part.makeShell(faces)
        solid = Part.makeSolid(shell)
        fp.Shape = solid
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLTorus(GDMLsolid):
    def __init__(
        self,
        obj,
        rmin,
        rmax,
        rtor,
        startphi,
        deltaphi,
        aunit,
        lunit,
        material,
        colour=None,
    ):
        super().__init__(obj)
        obj.addProperty(
            "App::PropertyFloat", "rmin", "GDMLTorus", "rmin"
        ).rmin = rmin
        obj.addProperty(
            "App::PropertyFloat", "rmax", "GDMLTorus", "rmax"
        ).rmax = rmax
        obj.addProperty(
            "App::PropertyFloat", "rtor", "GDMLTorus", "rtor"
        ).rtor = rtor
        obj.addProperty(
            "App::PropertyFloat", "startphi", "GDMLTorus", "startphi"
        ).startphi = startphi
        obj.addProperty(
            "App::PropertyFloat", "deltaphi", "GDMLTorus", "deltaphi"
        ).deltaphi = deltaphi
        obj.addProperty(
            "App::PropertyString", "aunit", "GDMLTorus", "aunit"
        ).aunit = aunit
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLTorus", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLTorus", "Material"
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLTorus"
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLTorus"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("G4_AIR  - Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in [
            "rmin",
            "rmax",
            "rtor",
            "startphi",
            "deltaphi",
            "aunit",
            "lunit",
        ]:
            # print(f'Change Prop : {prop}')
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        GDMLShared.trace("Create Torus")
        mul = GDMLShared.getMult(fp)
        rmin = mul * fp.rmin
        rmax = mul * fp.rmax
        rtor = mul * fp.rtor

        spnt = FreeCAD.Vector(0, 0, 0)
        sdir = FreeCAD.Vector(0, 0, 1)

        # Tube section 0..360 (seam on the outer equator), not -180..180:
        # with -180..180 a non-uniform scale (a Draft Clone with Scale
        # (2.5, 1, 1)) fails in OpenCASCADE ("BSpline curve: Knots interval
        # values too close") and FreeCAD falls back to a uniform cube-root
        # scale (arrayTest-6_scaled, -7_scaled).  Same solid either way.
        outerTorus = Part.makeTorus(
            rtor, rmax, spnt, sdir, 0, 360, getAngleDeg(fp.aunit, fp.deltaphi)
        )
        if rmin > 0:
            innerTorus = Part.makeTorus(
                rtor,
                rmin,
                spnt,
                sdir,
                0,
                360,
                getAngleDeg(fp.aunit, fp.deltaphi),
            )
            torus = outerTorus.cut(innerTorus)
        else:
            torus = outerTorus

        if fp.startphi != 0:
            torus = torus.rotated(spnt, sdir, getAngleDeg(fp.aunit, fp.startphi))
        fp.Shape = torus
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLTwistedbox(GDMLsolid):
    def __init__(
        self, obj, PhiTwist, x, y, z, aunit, lunit, material, colour=None
    ):
        super().__init__(obj)
        """Add some custom properties to our Box feature"""
        GDMLShared.trace("GDMLTwistedbox init")
        # GDMLShared.trace("material : "+material)
        obj.addProperty(
            "App::PropertyFloat", "x", "GDMLTwistedbox", "Length x"
        ).x = x
        obj.addProperty(
            "App::PropertyFloat", "y", "GDMLTwistedbox", "Length y"
        ).y = y
        obj.addProperty(
            "App::PropertyFloat", "z", "GDMLTwistedbox", "Length z"
        ).z = z
        angle = getAngleDeg(aunit, PhiTwist)
        if angle > 90:
            print("PhiTwist angle cannot be larger than 90 deg")
            angle = 90
            aunit = "deg"
        elif angle < -90:
            print("PhiTwist angle cannot be less than -90 deg")
            angle = -90
            aunit = "deg"
        else:
            angle = PhiTwist

        obj.addProperty(
            "App::PropertyFloat", "PhiTwist", "GDMLTwistedbox", "Twist Angle"
        ).PhiTwist = angle
        obj.addProperty(
            "App::PropertyEnumeration", "aunit", "GDMLTwistedbox", "aunit"
        )
        setAngleQuantity(obj, aunit)
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLTwistedbox", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration",
            "material",
            "GDMLTwistedbox",
            "Material",
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLTwistedbox"
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLTwistedbox"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        # Changing Shape in createGeometry will redrive onChanged
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if self.colour is None:
                    fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("G4_AIR - Set Transparency 98")
                    fp.ViewObject.Transparency = 98

        if prop in ["x", "y", "z", "PhiTwist", "lunit", "aunit"]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        # print('createGeometry')
        # print(fp)

        if all((fp.x, fp.y, fp.z, fp.PhiTwist)):

            # if (hasattr(fp,'x') and hasattr(fp,'y') and hasattr(fp,'z')) :
            mul = GDMLShared.getMult(fp)
            GDMLShared.trace("mul : " + str(mul))
            x = mul * fp.x
            y = mul * fp.y
            z = mul * fp.z
            angle = getAngleDeg(fp.aunit, fp.PhiTwist)
            # lower rectangle vertexes
            v1 = FreeCAD.Vector(-x / 2, -y / 2, -z / 2)
            v2 = FreeCAD.Vector(x / 2, -y / 2, -z / 2)
            v3 = FreeCAD.Vector(x / 2, y / 2, -z / 2)
            v4 = FreeCAD.Vector(-x / 2, y / 2, -z / 2)
            pbot = Part.makePolygon([v1, v2, v3, v4, v1])
            slices = []
            N = 5
            dz = z / (N - 1)
            dPhi = angle / (N - 1)
            for i in range(0, N):
                p = pbot.translated(FreeCAD.Vector(0, 0, i * dz))
                p.rotate(
                    FreeCAD.Vector(0, 0, 0),
                    FreeCAD.Vector(0, 0, 1),
                    -angle / 2 + i * dPhi,
                )
                slices.append(p)
            loft = Part.makeLoft(slices, True, False)

            fp.Shape = loft
            if hasattr(fp, "scale"):
                super().scale(fp)
            fp.purgeTouched()

    def OnDocumentRestored(self, obj):
        print("Doc Restored")


class GDMLTwistedtrap(GDMLsolid):
    def __init__(
        self,
        obj,
        PhiTwist,
        z,
        theta,
        phi,
        x1,
        x2,
        x3,
        x4,
        y1,
        y2,
        alpha,
        aunit,
        lunit,
        material,
        colour=None,
    ):
        super().__init__(obj)
        """General Trapezoid"""
        obj.addProperty(
            "App::PropertyFloat", "PhiTwist", "GDMLTwistedtrap", "Twist angle"
        ).PhiTwist = PhiTwist
        obj.addProperty(
            "App::PropertyFloat", "z", "GDMLTwistedtrap", "z"
        ).z = z
        obj.addProperty(
            "App::PropertyFloat", "Theta", "GDMLTwistedtrap", "Theta"
        ).Theta = theta
        obj.addProperty(
            "App::PropertyFloat", "Phi", "GDMLTwistedtrap", "Phi"
        ).Phi = phi
        obj.addProperty(
            "App::PropertyFloat",
            "x1",
            "GDMLTwistedtrap",
            "Length x at y= -y1/2 of face at -z/2",
        ).x1 = x1
        obj.addProperty(
            "App::PropertyFloat",
            "x2",
            "GDMLTwistedtrap",
            "Length x at y= +y1/2 of face at -z/2",
        ).x2 = x2
        obj.addProperty(
            "App::PropertyFloat",
            "x3",
            "GDMLTwistedtrap",
            "Length x at y= -y2/2 of face at +z/2",
        ).x3 = x3
        obj.addProperty(
            "App::PropertyFloat",
            "x4",
            "GDMLTwistedtrap",
            "Length x at y= +y2/2 of face at +z/2",
        ).x4 = x4
        obj.addProperty(
            "App::PropertyFloat",
            "y1",
            "GDMLTwistedtrap",
            "Length y at face -z/2",
        ).y1 = y1
        obj.addProperty(
            "App::PropertyFloat",
            "y2",
            "GDMLTwistedtrap",
            "Length y at face +z/2",
        ).y2 = y2
        obj.addProperty(
            "App::PropertyFloat", "Alph", "GDMLTwistedtrap", "Alph"
        ).Alph = alpha
        obj.addProperty(
            "App::PropertyEnumeration", "aunit", "GDMLTwistedtrap", "aunit"
        )
        setAngleQuantity(obj, aunit)
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLTwistedtrap", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration",
            "material",
            "GDMLTwistedtrap",
            "Material",
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        obj.Proxy = self
        self.Type = "GDMLTwistedtrap"
        obj.Proxy.Type = "GDMLTwistedtrap"
        self.colour = colour

    def onChanged(self, fp, prop):
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("G4_AIR - Set Transparency 98")
                    fp.ViewObject.Transparency = 98

        if prop in [
            "PhiTwist",
            "z",
            "theta",
            "phi",
            "x1",
            "x2",
            "x3",
            "x4",
            "y1",
            "y2",
            "alpha",
            "aunit",
            "lunit",
        ]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        # Define six vetices for the shape
        alpha = getAngleRad(fp.aunit, fp.Alph)
        theta = getAngleRad(fp.aunit, fp.Theta)
        phi = getAngleRad(fp.aunit, fp.Phi)
        PhiTwist = getAngleDeg(fp.aunit, fp.PhiTwist)
        mul = GDMLShared.getMult(fp)
        y1 = mul * fp.y1
        x1 = mul * fp.x1
        x2 = mul * fp.x2
        y2 = mul * fp.y2
        x3 = mul * fp.x3
        x4 = mul * fp.x4
        z = mul * fp.z

        N = 9
        dz = z / (N - 1)
        dTwist = PhiTwist / (N - 1)

        tanalpha = math.tan(alpha)

        dt = 1.0 / (N - 1)
        t = 0
        slices = []
        tanthet = math.tan(theta)
        cosphi = math.cos(phi)
        sinphi = math.sin(phi)
        rhomax = z * tanthet
        xoffset = -rhomax * cosphi / 2
        yoffset = -rhomax * sinphi / 2
        for i in range(0, N):
            # Vertexes, counter clock wise order
            y = y1 + t * (y2 - y1)  # go continuously from y1 to y2
            dx = y * tanalpha
            x13 = x1 + t * (x3 - x1)  # go continuously from x1 to x3
            x24 = x2 + t * (x4 - x2)  # go continuously from x1 to x3
            zt = -z / 2 + t * z
            rho = i * dz * tanthet
            dxphi = xoffset + rho * cosphi
            dyphi = yoffset + rho * sinphi
            v1 = FreeCAD.Vector(-x13 / 2 - dx / 2 + dxphi, -y / 2 + dyphi, zt)
            v2 = FreeCAD.Vector(x13 / 2 - dx / 2 + dxphi, -y / 2 + dyphi, zt)
            v3 = FreeCAD.Vector(x24 / 2 + dx / 2 + dxphi, y / 2 + dyphi, zt)
            v4 = FreeCAD.Vector(-x24 / 2 + dx / 2 + dxphi, y / 2 + dyphi, zt)
            p = Part.makePolygon([v1, v2, v3, v4, v1])
            p.rotate(
                FreeCAD.Vector(0, 0, 0),
                FreeCAD.Vector(0, 0, 1),
                -PhiTwist / 2 + i * dTwist,
            )
            slices.append(p)
            t += dt

        loft = Part.makeLoft(slices, True, False)
        fp.Shape = loft
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLTwistedtrd(GDMLsolid):
    def __init__(
        self,
        obj,
        PhiTwist,
        z,
        x1,
        x2,
        y1,
        y2,
        aunit,
        lunit,
        material,
        colour=None,
    ):
        super().__init__(obj)
        "3.4.15 : Trapezoid – x & y varying along z"
        obj.addProperty("App::PropertyFloat", "z", "GDMLTwistedtrd", "z").z = z
        obj.addProperty(
            "App::PropertyFloat",
            "x1",
            "GDMLTwistedtrd",
            "Length x at face -z/2",
        ).x1 = x1
        obj.addProperty(
            "App::PropertyFloat",
            "x2",
            "GDMLTwistedtrd",
            "Length x at face +z/2",
        ).x2 = x2
        obj.addProperty(
            "App::PropertyFloat",
            "y1",
            "GDMLTwistedtrd",
            "Length y at face -z/2",
        ).y1 = y1
        obj.addProperty(
            "App::PropertyFloat",
            "y2",
            "GDMLTwistedtrd",
            "Length y at face +z/2",
        ).y2 = y2
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLTwistedtrd", "lunit"
        )
        angle = getAngleDeg(aunit, PhiTwist)
        if angle > 90:
            print("PhiTwist angle cannot be larger than 90 deg")
            angle = 90
            aunit = "deg"
        elif angle < -90:
            print("PhiTwist angle cannot be less than -90 deg")
            angle = -90
            aunit = "deg"
        else:
            angle = PhiTwist

        obj.addProperty(
            "App::PropertyFloat", "PhiTwist", "GDMLTwistedtrd", "Twist Angle"
        ).PhiTwist = angle
        obj.addProperty(
            "App::PropertyEnumeration", "aunit", "GDMLTwistedtrd", "aunit"
        )
        setAngleQuantity(obj, aunit)
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration",
            "material",
            "GDMLTwistedtrd",
            "Material",
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLTwistedtrd"
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLTwistedtrd"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        # Changing Shape in createGeometry will redrive onChanged
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if self.colour is None:
                    fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("G4_AIR - Set Transparency 98")
                    fp.ViewObject.Transparency = 98

        if prop in ["x1", "y1", "x2", "y2", "z", "PhiTwist", "lunit", "aunit"]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)
            super().scale(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        # print('createGeometry')
        # print(fp)

        if all((fp.x1, fp.x2, fp.y1, fp.y2, fp.z, fp.PhiTwist)):

            # if (hasattr(fp,'x') and hasattr(fp,'y') and hasattr(fp,'z')) :
            mul = GDMLShared.getMult(fp)
            x1 = fp.x1 * mul
            x2 = fp.x2 * mul
            y1 = fp.y1 * mul
            y2 = fp.y2 * mul
            z = fp.z * mul
            GDMLShared.trace("mul : " + str(mul))
            angle = getAngleDeg(fp.aunit, fp.PhiTwist)
            slices = []
            N = 9  # number of slices
            dz = z / (N - 1)
            dPhi = angle / (N - 1)
            for i in range(0, N):
                t = i * 1.0 / (N - 1)
                xside = x1 + t * (x2 - x1)
                yside = y1 + t * (y2 - y1)
                v1 = FreeCAD.Vector(-xside / 2, -yside / 2, -z / 2 + i * dz)
                v2 = FreeCAD.Vector(xside / 2, -yside / 2, -z / 2 + i * dz)
                v3 = FreeCAD.Vector(xside / 2, yside / 2, -z / 2 + i * dz)
                v4 = FreeCAD.Vector(-xside / 2, yside / 2, -z / 2 + i * dz)
                p = Part.makePolygon([v1, v2, v3, v4, v1])
                p.rotate(
                    FreeCAD.Vector(0, 0, 0),
                    FreeCAD.Vector(0, 0, 1),
                    -angle / 2 + i * dPhi,
                )
                slices.append(p)

            loft = Part.makeLoft(slices, True, False)
            fp.Shape = loft
            if hasattr(fp, "scale"):
                super().scale(fp)
            fp.purgeTouched()

    def OnDocumentRestored(self, obj):
        print("Doc Restored")


class GDMLTwistedtubs(GDMLsolid):
    def __init__(
        self,
        obj,
        endinnerrad,
        endouterrad,
        zlen,
        twistedangle,
        phi,
        aunit,
        lunit,
        material,
        colour=None,
    ):
        super().__init__(obj)
        """Twisted tube"""
        obj.addProperty(
            "App::PropertyFloat", "zlen", "GDMLTwistedtubs", "zlen"
        ).zlen = zlen
        obj.addProperty(
            "App::PropertyFloat",
            "endinnerrad",
            "GDMLTwistedtubs",
            "Inside radius at caps",
        ).endinnerrad = endinnerrad
        obj.addProperty(
            "App::PropertyFloat",
            "endouterrad",
            "GDMLTwistedtubs",
            "Outside radius at caps",
        ).endouterrad = endouterrad
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLTwistedtubs", "lunit"
        )
        angle = getAngleDeg(aunit, twistedangle)
        if angle > 90:
            print("PhiTwist angle cannot be larger than 90 deg")
            angle = 90
            aunit = "deg"
        elif angle < -90:
            print("PhiTwist angle cannot be less than -90 deg")
            angle = -90
            aunit = "deg"
        else:
            angle = twistedangle

        obj.addProperty(
            "App::PropertyFloat",
            "twistedangle",
            "GDMLTwistedtubs",
            "Twist Angle",
        ).twistedangle = angle
        obj.addProperty(
            "App::PropertyFloat", "phi", "GDMLTwistedtubs", "Delta phi"
        ).phi = phi
        obj.addProperty(
            "App::PropertyEnumeration", "aunit", "GDMLTwistedtubs", "aunit"
        )
        setAngleQuantity(obj, aunit)
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration",
            "material",
            "GDMLTwistedtubs",
            "Material",
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLTwistedtubs"
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLTwistedtubs"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        # Changing Shape in createGeometry will redrive onChanged
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if self.colour is None:
                    fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98
        if prop in [
            "endinnerrad",
            "endouterrad",
            "zlen",
            "twistedangle",
            "phi",
            "lunit",
            "aunit",
        ]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        # print('createGeometry')
        # print(fp)

        if all((fp.endouterrad, fp.zlen, fp.phi)):

            mul = GDMLShared.getMult(fp)
            rin = fp.endinnerrad * mul
            rout = fp.endouterrad * mul
            if rin > rout:
                print(
                    f"Error: Inner radius ({rin}) greater than outer radius ({rout})"
                )
                return
            zlen = fp.zlen * mul
            GDMLShared.trace("mul : " + str(mul))
            angle = getAngleDeg(fp.aunit, fp.twistedangle)
            phi = getAngleRad(fp.aunit, fp.phi)
            phideg = getAngleDeg(fp.aunit, fp.phi)
            slices = []
            N = 20  # number of slices
            dz = zlen / (N - 1)
            dtwist = angle / (N - 1)
            # construct base wire
            # Vertexes
            v1 = FreeCAD.Vector(rin, 0, 0)
            v2 = FreeCAD.Vector(rout, 0, 0)
            v3 = FreeCAD.Vector(rout * math.cos(phi), rout * math.sin(phi), 0)
            v4 = FreeCAD.Vector(rin * math.cos(phi), rin * math.sin(phi), 0)
            # arc center points
            vCin = FreeCAD.Vector(
                rin * math.cos(phi / 2), rin * math.sin(phi / 2), 0
            )
            vCout = FreeCAD.Vector(
                rout * math.cos(phi / 2), rout * math.sin(phi / 2), 0
            )
            # Center of twisting
            rc = (rin + rout) / 2
            vc = FreeCAD.Vector(
                rc * math.cos(phi / 2), rc * math.sin(phi / 2), 0
            )
            # wire
            arcin = Part.Arc(v1, vCin, v4)
            line1 = Part.LineSegment(v4, v3)
            arcout = Part.Arc(v3, vCout, v2)
            line2 = Part.LineSegment(v2, v1)

            s = Part.Shape([arcin, line1, arcout, line2])
            w = Part.Wire(s.Edges)
            angoffset = -angle / 2 - phideg / 2

            for i in range(0, N):
                p = w.translated(FreeCAD.Vector(0, 0, -zlen / 2 + i * dz))
                # p.rotate(vc, FreeCAD.Vector(0, 0, 1), angoffset + i * dtwist)
                p.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), angoffset + i * dtwist)
                slices.append(p)

            loft = Part.makeLoft(slices, True, False)
            fp.Shape = loft
            if hasattr(fp, "scale"):
                super().scale(fp)
            fp.purgeTouched()

    def OnDocumentRestored(self, obj):
        print("Doc Restored")


class GDMLXtru(GDMLsolid):
    def __init__(self, obj, lunit, material, colour=None):
        super().__init__(obj)
        obj.addExtension("App::GroupExtensionPython")
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLXtru", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLXtru", "Material"
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLXtru"
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLXtru"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["startphi", "deltaphi", "aunit", "lunit"]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def layerPoints(self, polyList, sf, xOffset, yOffset, zPosition):
        vl = []
        for p in polyList:
            # print(p)
            vl.append(
                FreeCAD.Vector(
                    p[0] * sf + xOffset, p[1] * sf + yOffset, zPosition
                )
            )
        # Close list
        vl.append(vl[0])
        return vl

    def createGeometry(self, fp):
        # GDMLShared.setTrace(True)
        # print("Create Geometry")
        parms = fp.OutList
        # print("OutList")
        # print(parms)
        GDMLShared.trace("Number of parms : " + str(len(parms)))
        polyList = []
        faceList = []
        sections = []
        mul = GDMLShared.getMult(fp)
        for ptr in parms:
            if hasattr(ptr, "x"):
                x = ptr.x * mul
                y = ptr.y * mul
                GDMLShared.trace("x : " + str(x))
                GDMLShared.trace("y : " + str(y))
                polyList.append([x, y])
            if hasattr(ptr, "zOrder"):
                zOrder = ptr.zOrder
                xOffset = ptr.xOffset * mul
                yOffset = ptr.yOffset * mul
                zPosition = ptr.zPosition * mul
                sf = ptr.scalingFactor
                s = [zOrder, xOffset, yOffset, zPosition, sf]
                sections.append(s)
        # print('sections : '+str(len(sections)))
        #
        # Deal with Base Face
        #
        # baseList = layerPoints(polyList,sf,xOffset,yOffset,zPosition):
        # form all vertexes
        verts = []
        for s in sections:
            verts += self.layerPoints(polyList, s[4], s[1], s[2], s[3])

        numverts = len(verts)
        numsides = len(polyList)
        stride = numsides + 1
        # side faces
        for k0 in range(0, numverts - stride, stride):
            for i in range(0, numsides):
                k = k0 + i
                wire = Part.makePolygon(
                    [
                        verts[k],
                        verts[k + stride],
                        verts[k + stride + 1],
                        verts[k + 1],
                        verts[k],
                    ]
                )
                faceList.append(Part.Face(wire))
        # bottom face
        wire = Part.makePolygon(verts[0 : numsides + 1])
        faceList.append(Part.Face(wire))
        # Top face
        wire = Part.makePolygon(verts[numverts - numsides - 1 :])
        faceList.append(Part.Face(wire))

        shell = Part.makeShell(faceList)
        solid = Part.makeSolid(shell)
        fp.Shape = solid
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDML2dVertex(GDMLcommon):
    def __init__(self, obj, x, y):
        super().__init__(obj)
        obj.addProperty(
            "App::PropertyString", "Type", "Vertex", "twoDimVertex"
        ).Type = "twoDimVertex"
        obj.addProperty("App::PropertyFloat", "x", "Vertex", "x").x = x
        obj.addProperty("App::PropertyFloat", "y", "Vertex", "y").y = y
        obj.setEditorMode("Type", 1)
        self.Type = "Vertex"
        self.Object = obj
        obj.Proxy = self
        obj.Proxy.Type = "Vertex"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        # if prop in ['x','y'] :
        #   self.execute(fp)
        # GDMLShared.trace("Change property: " + str(prop) + "\n")
        pass

    def execute(self, fp):
        pass


class GDMLSection(GDMLcommon):
    def __init__(
        self, obj, zOrder, zPosition, xOffset, yOffset, scalingFactor
    ):
        super().__init__(obj)
        obj.addProperty(
            "App::PropertyString", "Type", "section", "section"
        ).Type = "section"
        obj.addProperty(
            "App::PropertyInteger", "zOrder", "section", "zOrder"
        ).zOrder = zOrder
        obj.addProperty(
            "App::PropertyFloat", "zPosition", "section", "zPosition"
        ).zPosition = zPosition
        obj.addProperty(
            "App::PropertyFloat", "xOffset", "section", "xOffset"
        ).xOffset = xOffset
        obj.addProperty(
            "App::PropertyFloat", "yOffset", "section", "yOffset"
        ).yOffset = yOffset
        obj.addProperty(
            "App::PropertyFloat", "scalingFactor", "section", "scalingFactor"
        ).scalingFactor = scalingFactor
        obj.setEditorMode("Type", 1)
        self.Type = "section"
        obj.Proxy = self
        obj.Proxy.Type = "section"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        # if prop in ['zOrder','zPosition','xOffset','yOffset','scaleFactor'] :
        #   self.execute(fp)
        # GDMLShared.trace("Change property: " + str(prop) + "\n")
        pass

    def execute(self, fp):
        pass


class GDMLzplane(GDMLcommon):
    def __init__(self, obj, rmin, rmax, z):
        super().__init__(obj)
        obj.addProperty(
            "App::PropertyFloat", "rmin", "zplane", "Inside Radius"
        ).rmin = rmin
        obj.addProperty(
            "App::PropertyFloat", "rmax", "zplane", "Outside Radius"
        ).rmax = rmax
        obj.addProperty("App::PropertyFloat", "z", "zplane", "z").z = z
        self.Type = "zplane"
        obj.Proxy = self
        obj.Proxy.Type = "zplane"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        # if not ('Restore' in fp.State) :
        # if prop in ['rmin','rmax','z'] :
        #   self.execute(fp)
        # GDMLShared.trace("Change property: " + str(prop) + "\n")
        pass

    def execute(self, fp):
        pass


class GDMLrzpoint(GDMLcommon):
    def __init__(self, obj, r, z):
        super().__init__(obj)
        obj.addProperty(
            "App::PropertyFloat", "r", "rzpoint", "r-coordinate"
        ).r = r
        obj.addProperty(
            "App::PropertyFloat", "z", "rzpoint", "z-coordinate"
        ).z = z
        self.Type = "zplane"
        obj.Proxy = self
        obj.Proxy.Type = "zplane"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        # if not ('Restore' in fp.State) :
        # if prop in ['rmin','rmax','z'] :
        #   self.execute(fp)
        # GDMLShared.trace("Change property: " + str(prop) + "\n")
        pass

    def execute(self, fp):
        pass


class GDMLPolycone(GDMLsolid):  # Thanks to Dam Lamb
    def __init__(
        self, obj, startphi, deltaphi, aunit, lunit, material, colour=None
    ):
        super().__init__(obj)
        """Add some custom properties to our Polycone feature"""
        obj.addExtension("App::GroupExtensionPython")
        obj.addProperty(
            "App::PropertyFloat", "startphi", "GDMLPolycone", "Start Angle"
        ).startphi = startphi
        obj.addProperty(
            "App::PropertyFloat", "deltaphi", "GDMLPolycone", "Delta Angle"
        ).deltaphi = deltaphi
        obj.addProperty(
            "App::PropertyEnumeration", "aunit", "GDMLPolycone", "aunit"
        )
        setAngleQuantity(obj, aunit)
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLPolycone", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLPolycone", "Material"
        )
        setMaterial(obj, material)
        # For debugging
        # obj.setEditorMode('Placement',0)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLPolycone"
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLPolycone"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["startphi", "deltaphi", "aunit", "lunit"]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):

        zplanes = fp.OutList
        # GDMLShared.trace("Number of zplanes : "+str(len(zplanes)))
        mul = GDMLShared.getMult(fp.lunit)
        offset = zplanes[0].z * mul
        angleDeltaPhiDeg = 360.0
        if hasattr(fp, "deltaphi"):
            angleDeltaPhiDeg = min(
                [getAngleDeg(fp.aunit, fp.deltaphi), angleDeltaPhiDeg]
            )
            if angleDeltaPhiDeg <= 0.0:
                return

        listShape = [0 for i in range((len(zplanes) - 1))]

        sinPhi = 0.0
        cosPhi = 1.0
        if fp.startphi != 0:
            angleRad = getAngleRad(fp.aunit, fp.startphi)
            sinPhi = math.sin(angleRad)
            cosPhi = math.cos(angleRad)

        # loops on each z level
        for i in range(len(zplanes) - 1):
            GDMLShared.trace("index : " + str(i))
            if i == 0:
                rmin1 = zplanes[i].rmin * mul
                rmax1 = zplanes[i].rmax * mul
                z1 = zplanes[i].z * mul
            else:
                rmin2 = rmin1  # for i > 0, rmin2 will have been defined below
                rmax2 = rmax1
                z2 = z1

            rmin2 = zplanes[i + 1].rmin * mul
            rmax2 = zplanes[i + 1].rmax * mul
            z2 = zplanes[i + 1].z * mul

            # def of one face to rotate
            face = Part.Face(
                Part.makePolygon(
                    [
                        FreeCAD.Vector(rmin1 * cosPhi, rmin1 * sinPhi, z1),
                        FreeCAD.Vector(rmax1 * cosPhi, rmax1 * sinPhi, z1),
                        FreeCAD.Vector(rmax2 * cosPhi, rmax2 * sinPhi, z2),
                        FreeCAD.Vector(rmin2 * cosPhi, rmin2 * sinPhi, z2),
                        FreeCAD.Vector(rmin1 * cosPhi, rmin1 * sinPhi, z1),
                    ]
                )
            )
            # rotation of the face
            listShape[i] = face.revolve(
                FreeCAD.Vector(0, 0, 0),
                FreeCAD.Vector(0, 0, 1),
                angleDeltaPhiDeg,
            )
        # compound of all faces
        fp.Shape = Part.makeCompound(listShape)
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLGenericPolycone(GDMLsolid):  # Thanks to Dam Lamb
    def __init__(
        self, obj, startphi, deltaphi, aunit, lunit, material, colour=None
    ):
        super().__init__(obj)
        """Add some custom properties to our GenericPolycone feature"""
        obj.addExtension("App::GroupExtensionPython")
        obj.addProperty(
            "App::PropertyFloat", "startphi", "GDMLPolycone", "Start Angle"
        ).startphi = startphi
        obj.addProperty(
            "App::PropertyFloat", "deltaphi", "GDMLPolycone", "Delta Angle"
        ).deltaphi = deltaphi
        obj.addProperty(
            "App::PropertyEnumeration", "aunit", "GDMLPolycone", "aunit"
        )
        setAngleQuantity(obj, aunit)
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLPolycone", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLPolycone", "Material"
        )
        setMaterial(obj, material)
        # For debugging
        # obj.setEditorMode('Placement',0)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
            # Suppress Placement - position & Rotation via parent App::Part
            # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLGenericPolycone"
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLGenericPolycone"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["startphi", "deltaphi", "aunit", "lunit"]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):

        rzpoints = fp.OutList
        if len(rzpoints) < 3:
            print("Error in genericPolycone: number of rzpoints less than 3")
            return

        deltaphi = getAngleDeg(fp.aunit, fp.deltaphi)
        startphi = getAngleDeg(fp.aunit, fp.startphi)

        mul = GDMLShared.getMult(fp.lunit)
        verts = [FreeCAD.Vector(rz.r * mul, 0, rz.z * mul) for rz in rzpoints]
        verts.append(
            FreeCAD.Vector(rzpoints[0].r * mul, 0, rzpoints[0].z * mul)
        )
        line = Part.makePolygon(verts)
        line.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), startphi)
        face = Part.Face(line)
        surf = face.revolve(
            FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), deltaphi
        )
        solid = Part.makeSolid(surf)

        fp.Shape = solid
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


# --- _GDML_SAFE_BOOL_ : boolean cut/common with removeSplitter() retry -------
#  FreeCAD's Part layer can return a NULL shape for booleans on thin, large-
#  radius spherical shells (e.g. RICH mirror tiles - a 6 mm shell at 3000 mm
#  radius) where the raw OCCT kernel does the same operation fine.  Retrying
#  after removeSplitter() matches the kernel result.  The plain cut/common is
#  tried first, so behaviour is unchanged whenever it already works; if neither
#  path yields a valid shape the original operation is returned (raising as
#  before) so genuinely-degenerate cases are not silently masked.
def _gdmlSafeCut(base, tool):
    try:
        r = base.cut(tool)
        if not r.isNull():
            return r
    except Exception:
        pass
    try:
        r = base.removeSplitter().cut(tool)
        if not r.isNull():
            return r
    except Exception:
        pass
    return base.cut(tool)


def _gdmlSafeCommon(base, tool):
    try:
        r = base.common(tool)
        if not r.isNull():
            return r
    except Exception:
        pass
    try:
        r = base.removeSplitter().common(tool)
        if not r.isNull():
            return r
    except Exception:
        pass
    return base.common(tool)


class GDMLSphere(GDMLsolid):
    def __init__(
        self,
        obj,
        rmin,
        rmax,
        startphi,
        deltaphi,
        starttheta,
        deltatheta,
        aunit,
        lunit,
        material,
        colour=None,
    ):
        super().__init__(obj)
        """Add some custom properties to our Sphere feature"""
        GDMLShared.trace("GDMLSphere init")
        obj.addProperty(
            "App::PropertyFloat", "rmin", "GDMLSphere", "Inside Radius"
        ).rmin = rmin
        obj.addProperty(
            "App::PropertyFloat", "rmax", "GDMLSphere", "Outside Radius"
        ).rmax = rmax
        obj.addProperty(
            "App::PropertyFloat", "startphi", "GDMLSphere", "Start Angle"
        ).startphi = startphi
        obj.addProperty(
            "App::PropertyFloat", "deltaphi", "GDMLSphere", "Delta Angle"
        ).deltaphi = deltaphi
        obj.addProperty(
            "App::PropertyFloat", "starttheta", "GDMLSphere", "Start Theta pos"
        ).starttheta = starttheta
        obj.addProperty(
            "App::PropertyFloat", "deltatheta", "GDMLSphere", "Delta Angle"
        ).deltatheta = deltatheta
        obj.addProperty(
            "App::PropertyEnumeration", "aunit", "GDMLSphere", "aunit"
        )
        setAngleQuantity(obj, aunit)
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLSphere", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLSphere", "Material"
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        obj.Proxy = self
        self.Type = "GDMLSphere"
        obj.Proxy.Type = "GDMLSphere"
        self.colour = colour

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in [
            "rmin",
            "rmax",
            "startphi",
            "deltaphi",
            "starttheta",
            "deltatheta",
            "aunit",
            "lunit",
        ]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        # Based on code by Dam Lamb
        mul = GDMLShared.getMult(fp)
        rmax = mul * fp.rmax
        if rmax <= 0.0:
            return
        rmin = mul * fp.rmin
        spos = FreeCAD.Vector(0, 0, 0)
        sdir = FreeCAD.Vector(0, 0, 1)
        HalfPi = math.pi / 2.0
        deltaphi_deg = getAngleDeg(fp.aunit, fp.deltaphi)
        if deltaphi_deg < 360.0 and deltaphi_deg > 0:
            sphere2 = Part.makeSphere(
                rmax, spos, sdir, -90.0, 90.0, deltaphi_deg
            )
            if fp.startphi != 0:
                sphere2.rotate(spos, sdir, getAngleDeg(fp.aunit, fp.startphi))
        else:
            sphere2 = Part.makeSphere(rmax)

        # if starttheta > 0 cut the upper cone
        startthetaRad = getAngleRad(fp.aunit, fp.starttheta)
        startthetaDeg = getAngleDeg(fp.aunit, fp.starttheta)

        if startthetaDeg > 0.0:
            if startthetaDeg == 90.0:
                cylToCut = Part.makeCylinder(
                    2.0 * rmax, rmax, FreeCAD.Vector(0, 0, 0)
                )
                sphere2 = _gdmlSafeCut(sphere2, cylToCut)
            elif startthetaDeg < 90.0:
                sphere2 = _gdmlSafeCut(sphere2, 
                    Part.makeCone(
                        0.0,
                        rmax * math.sin(startthetaRad),
                        rmax * math.cos(startthetaRad),
                    )
                )

                cylToCut = Part.makeCylinder(
                    2.0 * rmax,
                    rmax,
                    FreeCAD.Vector(0, 0, rmax * math.cos(startthetaRad)),
                )
                sphere2 = _gdmlSafeCut(sphere2, cylToCut)

            elif startthetaDeg < 180.0:
                sphere2 = _gdmlSafeCommon(sphere2, 
                    Part.makeCone(
                        0.0,
                        rmax / math.cos(math.pi - startthetaRad),
                        rmax,
                        spos,
                        FreeCAD.Vector(0, 0, -1.0),
                    )
                )

        # if deltatheta -> cut the down cone
        deltathetaRad = getAngleRad(fp.aunit, fp.deltatheta)
        thetaSumRad = startthetaRad + deltathetaRad
        if thetaSumRad < math.pi:
            if thetaSumRad > HalfPi:

                sphere2 = _gdmlSafeCut(sphere2, 
                    Part.makeCone(
                        0.0,
                        rmax * math.sin(math.pi - thetaSumRad),
                        rmax * math.cos(math.pi - thetaSumRad),
                        spos,
                        FreeCAD.Vector(0, 0, -1.0),
                    )
                )

                cylToCut = Part.makeCylinder(
                    2.0 * rmax,
                    rmax,
                    FreeCAD.Vector(
                        0, 0, rmax * (-1.0 + math.cos(thetaSumRad))
                    ),
                )
                sphere2 = _gdmlSafeCut(sphere2, cylToCut)

            elif thetaSumRad == HalfPi:
                cylToCut = Part.makeCylinder(
                    2.0 * rmax, rmax, FreeCAD.Vector(0, 0, -rmax)
                )
                sphere2 = _gdmlSafeCut(sphere2, cylToCut)
            elif thetaSumRad > 0:
                sphere2 = _gdmlSafeCommon(sphere2, 
                    Part.makeCone(
                        0.0, 2 * rmax * math.tan(thetaSumRad), 2 * rmax
                    )
                )

        if rmin <= 0 or rmin > rmax:
            fp.Shape = sphere2
        else:
            fp.Shape = _gdmlSafeCut(sphere2, Part.makeSphere(rmin))
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLTrap(GDMLsolid):
    def __init__(
        self,
        obj,
        z,
        theta,
        phi,
        x1,
        x2,
        x3,
        x4,
        y1,
        y2,
        alpha,
        aunit,
        lunit,
        material,
        colour=None,
    ):
        super().__init__(obj)
        "General Trapezoid"
        obj.addProperty("App::PropertyFloat", "z", "GDMLTrap", "z").z = z
        obj.addProperty(
            "App::PropertyFloat", "theta", "GDMLTrap", "theta"
        ).theta = theta
        obj.addProperty(
            "App::PropertyFloat", "phi", "GDMLTrap", "phi"
        ).phi = phi
        obj.addProperty(
            "App::PropertyFloat",
            "x1",
            "GDMLTrap",
            "Length x at y= -y1/2 of face at -z/2",
        ).x1 = x1
        obj.addProperty(
            "App::PropertyFloat",
            "x2",
            "GDMLTrap",
            "Length x at y= +y1/2 of face at -z/2",
        ).x2 = x2
        obj.addProperty(
            "App::PropertyFloat",
            "x3",
            "GDMLTrap",
            "Length x at y= -y2/2 of face at +z/2",
        ).x3 = x3
        obj.addProperty(
            "App::PropertyFloat",
            "x4",
            "GDMLTrap",
            "Length x at y= +y2/2 of face at +z/2",
        ).x4 = x4
        obj.addProperty(
            "App::PropertyFloat", "y1", "GDMLTrap", "Length y at face -z/2"
        ).y1 = y1
        obj.addProperty(
            "App::PropertyFloat", "y2", "GDMLTrap", "Length y at face +z/2"
        ).y2 = y2
        obj.addProperty(
            "App::PropertyFloat", "alpha", "GDMLTrap", "alpha"
        ).alpha = alpha
        obj.addProperty(
            "App::PropertyEnumeration", "aunit", "GDMLTrap", "aunit"
        )
        setAngleQuantity(obj, aunit)
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLTrap", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLTrap", "Material"
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        obj.Proxy = self
        self.Type = "GDMLTrap"
        obj.Proxy.Type = "GDMLTrap"
        self.colour = colour

    def onChanged(self, fp, prop):
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in [
            "z",
            "theta",
            "phi",
            "x1",
            "x2",
            "x3",
            "x4",
            "y1",
            "y2",
            "alpha",
            "aunit",
            "lunit",
        ]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        # Define six vetices for the shape
        alpha = getAngleRad(fp.aunit, fp.alpha)
        theta = getAngleRad(fp.aunit, fp.theta)
        phi = getAngleRad(fp.aunit, fp.phi)
        mul = GDMLShared.getMult(fp)
        y1 = mul * fp.y1
        x1 = mul * fp.x1
        x2 = mul * fp.x2
        y2 = mul * fp.y2
        x3 = mul * fp.x3
        x4 = mul * fp.x4
        z = mul * fp.z
        dx1 = y1 * math.tan(alpha)
        dx2 = y2 * math.tan(alpha)

        # Vertexes, counter clock wise order
        v1 = FreeCAD.Vector(-x1 / 2 - dx1 / 2, -y1 / 2, -z / 2)
        v2 = FreeCAD.Vector(x1 / 2 - dx1 / 2, -y1 / 2, -z / 2)
        v3 = FreeCAD.Vector(x2 / 2 + dx1 / 2, y1 / 2, -z / 2)
        v4 = FreeCAD.Vector(-x2 / 2 + dx1 / 2, y1 / 2, -z / 2)
        v5 = FreeCAD.Vector(-x3 / 2 - dx2 / 2, -y2 / 2, z / 2)
        v6 = FreeCAD.Vector(x3 / 2 - dx2 / 2, -y2 / 2, z / 2)
        v7 = FreeCAD.Vector(x4 / 2 + dx2 / 2, y2 / 2, z / 2)
        v8 = FreeCAD.Vector(-x4 / 2 + dx2 / 2, y2 / 2, z / 2)
        #
        # xy faces
        #
        vxy1 = [v1, v4, v3, v2, v1]
        vxy2 = [v5, v6, v7, v8, v5]
        #
        # zx faces
        #
        vzx1 = [v1, v2, v6, v5, v1]
        vzx2 = [v3, v4, v8, v7, v3]
        #
        # yz faces
        #
        vyz1 = [v5, v8, v4, v1, v5]
        vyz2 = [v2, v3, v7, v6, v2]
        #
        # apply theta, phi distortions
        #
        rho = z * math.tan(theta)
        dx = rho * math.cos(phi)
        dy = rho * math.sin(phi)
        for i in range(0, 4):
            vxy1[i][0] -= dx / 2
            vxy1[i][1] -= dy / 2
            vxy2[i][0] += dx / 2
            vxy2[i][1] += dy / 2

        try:
            fxy1 = Part.Face(Part.makePolygon(vxy1))
            fxy2 = Part.Face(Part.makePolygon(vxy2))
            fzx1 = Part.Face(Part.makePolygon(vzx1))
            fzx2 = Part.Face(Part.makePolygon(vzx2))
            fyz1 = Part.Face(Part.makePolygon(vyz1))
            fyz2 = Part.Face(Part.makePolygon(vyz2))

            shell = Part.makeShell([fxy1, fxy2, fzx1, fzx2, fyz1, fyz2])
            solid = Part.makeSolid(shell)
            if not solid.isValid():
                raise ValueError("makeShell/makeSolid produced an invalid solid")
        except Exception as e:
            # A trap that tapers almost to an edge (x2/x4 ~ 0, e.g. the CERN
            # lhcbvelo MSILO2 solid with x2=0.0001, x4=0.0002) yields sliver /
            # slightly non-planar faces that Part.Face/makeShell cannot sew into
            # a valid solid.  Fall back to lofting the two end caps: a ruled
            # loft tolerates the collapsed edge and the twisted side faces.
            GDMLShared.trace(
                "GDMLTrap.createGeometry: face/shell build failed (%s); "
                "using loft fallback" % e
            )
            wireBot = Part.makePolygon([v1, v2, v3, v4, v1])
            wireTop = Part.makePolygon([v5, v6, v7, v8, v5])
            solid = Part.makeLoft([wireBot, wireTop], True, True)

        # center is mid point of diagonal
        #
        botCenter = ((v3 + v4) + (v1 + v2)) / 2
        topCenter = ((v7 + v8) + (v5 + v6)) / 2
        center = (topCenter + botCenter) / 2

        fp.Shape = translate(solid, -center)
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLTrd(GDMLsolid):
    def __init__(self, obj, z, x1, x2, y1, y2, lunit, material, colour=None):
        super().__init__(obj)
        "3.4.15 : Trapezoid – x & y varying along z"
        obj.addProperty("App::PropertyFloat", "z", "GDMLTrd", "z").z = z
        obj.addProperty(
            "App::PropertyFloat", "x1", "GDMLTrd", "Length x at face -z/2"
        ).x1 = x1
        obj.addProperty(
            "App::PropertyFloat", "x2", "GDMLTrd", "Length x at face +z/2"
        ).x2 = x2
        obj.addProperty(
            "App::PropertyFloat", "y1", "GDMLTrd", "Length y at face -z/2"
        ).y1 = y1
        obj.addProperty(
            "App::PropertyFloat", "y2", "GDMLTrd", "Length y at face +z/2"
        ).y2 = y2
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLTrd", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLTrd", "Material"
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        obj.Proxy = self
        self.Type = "GDMLTrd"
        obj.Proxy.Type = "GDMLTrd"
        self.colour = colour

    def onChanged(self, fp, prop):
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["z", "x1", "x2", "y1", "y2", "lunit"]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        GDMLShared.trace("x2  : " + str(fp.x2))

        mul = GDMLShared.getMult(fp)
        x1 = (fp.x1 * mul) / 2
        x2 = (fp.x2 * mul) / 2
        y1 = (fp.y1 * mul) / 2
        y2 = (fp.y2 * mul) / 2
        z = (fp.z * mul) / 2
        v1 = FreeCAD.Vector(-x1, -y1, -z)
        v2 = FreeCAD.Vector(-x1, +y1, -z)
        v3 = FreeCAD.Vector(x1, +y1, -z)
        v4 = FreeCAD.Vector(x1, -y1, -z)

        v5 = FreeCAD.Vector(-x2, -y2, z)
        v6 = FreeCAD.Vector(-x2, +y2, z)
        v7 = FreeCAD.Vector(x2, +y2, z)
        v8 = FreeCAD.Vector(x2, -y2, z)
        # Make the wires/faces
        f1 = make_face4(v1, v2, v3, v4)
        f2 = make_face4(v1, v2, v6, v5)
        f3 = make_face4(v2, v3, v7, v6)
        f4 = make_face4(v3, v4, v8, v7)
        f5 = make_face4(v1, v4, v8, v5)
        f6 = make_face4(v5, v6, v7, v8)
        shell = Part.makeShell([f1, f2, f3, f4, f5, f6])
        solid = Part.makeSolid(shell)

        # solid = Part.makePolygon([v1,v2,v3,v4,v5,v6,v7,v1])

        fp.Shape = solid
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLTube(GDMLsolid):
    def __init__(
        self,
        obj,
        rmin,
        rmax,
        z,
        startphi,
        deltaphi,
        aunit,
        lunit,
        material,
        colour=None,
    ):
        super().__init__(obj)
        """Add some custom properties to our Tube feature"""
        obj.addProperty(
            "App::PropertyFloat", "rmin", "GDMLTube", "Inside Radius"
        ).rmin = rmin
        obj.addProperty(
            "App::PropertyFloat", "rmax", "GDMLTube", "Outside Radius"
        ).rmax = rmax
        obj.addProperty(
            "App::PropertyFloat", "z", "GDMLTube", "Length z"
        ).z = z
        obj.addProperty(
            "App::PropertyFloat", "startphi", "GDMLTube", "Start Angle"
        ).startphi = startphi
        obj.addProperty(
            "App::PropertyFloat", "deltaphi", "GDMLTube", "Delta Angle"
        ).deltaphi = deltaphi
        obj.addProperty(
            "App::PropertyEnumeration", "aunit", "GDMLTube", "aunit"
        )
        setAngleQuantity(obj, aunit)
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLTube", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLTube", "Material"
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        obj.Proxy = self
        self.Type = "GDMLTube"
        obj.Proxy.Type = "GDMLTube"
        self.colour = colour

    def onChanged(self, fp, prop):
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in [
            "rmin",
            "rmax",
            "z",
            "startphi",
            "deltaphi",
            "aunit",
            "lunit",
        ]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        mul = GDMLShared.getMult(fp)
        rmax = mul * fp.rmax
        rmin = mul * fp.rmin
        z = mul * fp.z
        spos = FreeCAD.Vector(0, 0, 0)
        sdir = FreeCAD.Vector(0, 0, 1)
        # print('mul : '+str(mul))
        # print('rmax : '+str(rmax))
        # print('z    : '+str(z))
        # print('deltaPhi : '+str(fp.deltaphi))
        tube = Part.makeCylinder(
            rmax, z, spos, sdir, getAngleDeg(fp.aunit, fp.deltaphi)
        )

        if fp.startphi != 0:
            tube.rotate(spos, sdir, getAngleDeg(fp.aunit, fp.startphi))

        if rmin > 0:
            tube = tube.cut(Part.makeCylinder(rmin, z))

        base = FreeCAD.Vector(0, 0, -z / 2)
        fp.Shape = translate(tube, base)
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLcutTube(GDMLsolid):
    def __init__(
        self,
        obj,
        rmin,
        rmax,
        z,
        startphi,
        deltaphi,
        aunit,
        lowX,
        lowY,
        lowZ,
        highX,
        highY,
        highZ,
        lunit,
        material,
        colour=None,
    ):
        super().__init__(obj)
        """Add some custom properties to our Tube feature"""
        obj.addProperty(
            "App::PropertyFloat", "rmin", "GDMLcutTube", "Inside Radius"
        ).rmin = rmin
        obj.addProperty(
            "App::PropertyFloat", "rmax", "GDMLcutTube", "Outside Radius"
        ).rmax = rmax
        obj.addProperty(
            "App::PropertyFloat", "z", "GDMLcutTube", "Length z"
        ).z = z
        obj.addProperty(
            "App::PropertyFloat", "startphi", "GDMLcutTube", "Start Angle"
        ).startphi = startphi
        obj.addProperty(
            "App::PropertyFloat", "deltaphi", "GDMLcutTube", "Delta Angle"
        ).deltaphi = deltaphi
        obj.addProperty(
            "App::PropertyEnumeration", "aunit", "GDMLcutTube", "aunit"
        )
        setAngleQuantity(obj, aunit)
        obj.addProperty(
            "App::PropertyFloat", "lowX", "GDMLcutTube", "low X"
        ).lowX = lowX
        obj.addProperty(
            "App::PropertyFloat", "lowY", "GDMLcutTube", "low Y"
        ).lowY = lowY
        obj.addProperty(
            "App::PropertyFloat", "lowZ", "GDMLcutTube", "low Z"
        ).lowZ = lowZ
        obj.addProperty(
            "App::PropertyFloat", "highX", "GDMLcutTube", "high X"
        ).highX = highX
        obj.addProperty(
            "App::PropertyFloat", "highY", "GDMLcutTube", "high Y"
        ).highY = highY
        obj.addProperty(
            "App::PropertyFloat", "highZ", "GDMLcutTube", "high Z"
        ).highZ = highZ
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLcutTube", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLcutTube", "Material"
        )
        # print('Add material')
        # print(material)
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # print(MaterialsList)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        obj.Proxy = self
        self.Type = "GDMLcutTube"
        obj.Proxy.Type = "GDMLcutTube"
        self.colour = colour

    def onChanged(self, fp, prop):
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in [
            "rmin",
            "rmax",
            "z",
            "startphi",
            "deltaphi",
            "aunit",
            "lowX",
            "lowY",
            "lowZ",
            "highX",
            "highY",
            "highZ",
            "lunit",
        ]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def cutShapeWithPlane(self, shape, plane, depth):
        "Cut a shape with a plane"
        # print('Cut Shape with Plane')
        # print('depth : '+str(depth))
        # so = plane.extrude(plane.*1e10)
        # so = plane.extrude(plane.normalAt(1,1)*1e10)
        # so = plane.extrude(plane.normalAt(1,1)*100)
        so = plane.extrude(plane.normalAt(1, 1) * depth)
        print('Plane extruded')
        # print('Plane extruded')
        # print(plane.normalAt(1,1))
        print(f" Normal {plane.normalAt(1,1)}")
        # return so
        # print('Extrude made - Now Cut')
        cut = shape.cut(so)
        # print('Return Cut')
        return cut

    def createGeometry(self, fp):
        # Munther improved version Sep 23
        angle = getAngleDeg(fp.aunit, fp.deltaphi)
        pntC = FreeCAD.Vector(0, 0, 0)
        dirC = FreeCAD.Vector(0, 0, 1)
        mul = GDMLShared.getMult(fp)
        rmin = mul * fp.rmin
        rmax = mul * fp.rmax
        z = mul * fp.z
        depth = 2 * max(rmax, z)
        botDir = FreeCAD.Vector(fp.lowX, fp.lowY, fp.lowZ)
        botDir.normalize()
        topDir = FreeCAD.Vector(fp.highX, fp.highY, fp.highZ)
        topDir.normalize()

        k = FreeCAD.Vector(0, 0, 1)  # vector along z -axis
        u = k - (k.dot(topDir))*topDir  # component of k vector along plane
        u.normalize()  # unit vector along major axis

        v = k.cross(u)  # unit vector along minor axis
        v.normalize()
        # print(f'u={u}, v={v}')

        costhet = k.dot(topDir)
        thet_top = math.acos(costhet)

        corner_top = u*rmax/costhet + v*rmax + z/2*k
        a = rmax/costhet  # semi-major axis
        b = rmax          # semi-minor axis

        # print(f'corner_top = {corner_top}, topDir = {topDir}')
        topPlane = Part.makePlane(
            2*a, 2*b, corner_top, topDir, -u
        )
        # Part.show(topPlane)

        k = -FreeCAD.Vector(0, 0, 1)  # vector along -z -axis
        u = k - (k.dot(botDir))*botDir  # componentof k vector along plane
        u.normalize()  # unit vector along major axis

        v = k.cross(u)  # unit vector along minor axis
        v.normalize()
        # print(f'u={u}, v={v}')

        costhet = k.dot(botDir)
        thet_bot = math.acos(costhet)

        corner_bot = u*rmax/costhet + v*rmax + z/2*k  # remember this k points down
        a = rmax/costhet  # semi-major axis
        b = rmax          # semi-minor axis
        # print(f'corner_bot = {corner_bot}, botDir = {botDir}')

        botPlane = Part.makePlane(
            2*a, 2*b, corner_bot, botDir, -u
        )
        # Part.show(botPlane)

        tube_height = z + rmax*math.tan(thet_top) + rmax*math.tan(thet_bot)

        tube1 = Part.makeCylinder(rmax, tube_height, pntC, dirC, angle)
        tube2 = Part.makeCylinder(rmin, tube_height, pntC, dirC, angle)
        tube = tube1.cut(tube2)
        tube.translate(FreeCAD.Vector(0, 0, -z/2 - rmax*math.tan(thet_bot)))

        cutTube1 = self.cutShapeWithPlane(tube, topPlane, depth)
        cutTube2 = self.cutShapeWithPlane(cutTube1, botPlane, depth)
        fp.Shape = cutTube2
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()

    def createGeometry_hardcoded(self, fp):
        angle = getAngleDeg(fp.aunit, fp.deltaphi)
        pntC = FreeCAD.Vector(0, 0, 0)
        dirC = FreeCAD.Vector(0, 0, 1)

        tube1 = Part.makeCylinder(20, 60, pntC, dirC, angle)
        tube2 = Part.makeCylinder(12, 60, pntC, dirC, angle)
        tube = tube1.cut(tube2)
        topPlane = Part.makePlane(
            100,
            100,
            FreeCAD.Vector(-20, -20, 60),
            FreeCAD.Vector(0.7, 0, 0.71),
        )
        cutTube1 = self.cutShapeWithPlane(tube, topPlane, 120)
        botPlane = Part.makePlane(
            100, 100, FreeCAD.Vector(20, 20, 0), FreeCAD.Vector(0, -0.7, -0.71)
        )
        Part.show(botPlane)
        cutTube2 = self.cutShapeWithPlane(cutTube1, botPlane, 120)
        print("Return result")
        fp.Shape = cutTube2


class GDMLVertex(GDMLcommon):
    def __init__(self, obj, x, y, z, lunit):
        super().__init__(obj)
        obj.addProperty("App::PropertyFloat", "x", "GDMLVertex", "x").x = x
        obj.addProperty("App::PropertyFloat", "y", "GDMLVertex", "y").y = y
        obj.addProperty("App::PropertyFloat", "z", "GDMLVertex", "z").z = z
        self.Type = "GDMLVertex"
        self.Object = obj
        obj.Proxy = self
        obj.Proxy.Type = "GDMLVertex"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        # if not ('Restore' in fp.State) :
        #   if prop in ['x','y', 'z'] :
        #      self.execute(fp)
        # GDMLShared.trace("Change property: " + str(prop) + "\n")
        pass

    def execute(self, fp):
        pass


class GDMLTriangular(GDMLcommon):
    def __init__(self, obj, v1, v2, v3, vtype):
        super().__init__(obj)
        obj.addProperty(
            "App::PropertyVector", "v1", "Triangular", "v1"
        ).v1 = v1
        obj.addProperty(
            "App::PropertyVector", "v2", "Triangular", "v1"
        ).v2 = v2
        obj.addProperty(
            "App::PropertyVector", "v3", "Triangular", "v1"
        ).v3 = v3
        obj.addProperty(
            "App::PropertyEnumeration", "vtype", "Triangular", "vtype"
        )
        obj.vtype = ["ABSOLUTE", "RELATIVE"]
        obj.vtype = ["ABSOLUTE", "RELATIVE"].index(vtype)
        self.Type = "GDMLTriangular"
        obj.Proxy = self
        obj.Proxy.Type = "GDMLTriangular"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        pass

    def execute(self, fp):
        pass


class GDMLQuadrangular(GDMLcommon):
    def __init__(self, obj, v1, v2, v3, v4, vtype):
        super().__init__(obj)
        obj.addProperty("App::PropertyVector", "v1", "Quadrang", "v1").v1 = v1
        obj.addProperty("App::PropertyVector", "v2", "Quadrang", "v2").v2 = v2
        obj.addProperty("App::PropertyVector", "v3", "Quadrang", "v3").v3 = v3
        obj.addProperty("App::PropertyVector", "v4", "Quadrang", "v4").v4 = v4
        obj.addProperty(
            "App::PropertyEnumeration", "vtype", "Quadrang", "vtype"
        )
        obj.vtype = ["ABSOLUTE", "RELATIVE"]
        obj.vtype = 0
        self.Type = "GDMLQuadrangular"
        obj.Proxy = self
        obj.Proxy.Type = "GDMLQuadrangular"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        if "Restore" in fp.State:
            return

        pass

    def execute(self, fp):
        pass


class GDMLGmshTessellated(GDMLsolid):
    def __init__(
        self,
        obj,
        sourceObj,
        meshLen,
        vertex,
        facets,
        lunit,
        material,
        colour=None,
    ):
        super().__init__(obj)
        obj.addProperty(
            "App::PropertyInteger", "numFacets", "GDMLGmshTessellated", "Facets"
        ).numFacets = len(facets)
        obj.setEditorMode("numFacets", 1)
        obj.addProperty(
            "App::PropertyInteger", "numVertex", "GDMLGmshTessellated", "Vertex"
        ).numVertex = len(vertex)
        obj.setEditorMode("numVertex", 1)
        # Properties NOT the same GmshTessellate GmshMinTessellate
        #obj.addProperty(
        #    "App::PropertyFloat",
        #    "m_maxLength",
        #    "GDMLGmshTessellated",
        #    "Max Length",
        #).m_maxLength = meshLen
        #obj.addProperty(
        #    "App::PropertyFloat",
        #    "m_curveLen",
        #    "GDMLGmshTessellated",
        #    "Curve Length",
        #).m_curveLen = meshLen
        #obj.addProperty(
        #    "App::PropertyFloat",
        #    "m_pointLen",
        #    "GDMLGmshTessellated",
        #    "Point Length",
        #).m_pointLen = meshLen
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLGmshTessellated", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration",
            "material",
            "GDMLTessellated",
            "Material",
        )
        setMaterial(obj, material)
        # GmshShape holds the full Part compound (tri + genuine quad faces).
        # Stored here rather than in fp.Shape so FreeCAD's C++ ViewProvider
        # does NOT call BRepMesh_IncrementalMesh (it only watches "Shape").
        obj.addProperty(
            "Part::PropertyPartShape", "GmshShape",
            "GDMLGmshTessellated", "Full tessellation shape (triangles and quads)"
        )
        obj.addProperty(
            "App::PropertyBool", "keepQuads",
            "GDMLGmshTessellated", "Keep all Gmsh quads as-is (no flatness check)"
        ).keepQuads = False
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        self.Type = "GDMLGmshTessellated"
        self.SourceObj = sourceObj
        self.vertex = vertex
        self.facets = facets
        self.Object = obj
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLGmshTessellated"
        if FreeCAD.GuiUp:
            ViewProviderGmshTessellated(obj.ViewObject)

    def updateParams(self, vertex, facets, flag):
        self.vertex = vertex
        self.facets = facets
        self.numFacets = len(self.facets)
        self.numVertex = len(self.vertex)
        print(f"Vertex : {self.numVertex} Facets : {self.numFacets}")

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["editable"]:
            if fp.editable is True:
                self.addProperties()

        if prop in ["m_Remesh"]:
            if fp.m_Remesh is True:
                self.reMesh(fp)
                self.createGeometry(fp)
                fp.purgeTouched()

        if prop in ["scale"]:
            self.createGeometry(fp)
            fp.purgeTouched()

    def execute(self, fp):
        # Shape is built ONLY by explicit createGeometry() calls from
        # processMesh (actionMesh/actionRemesh) and onChanged.
        # FreeCAD's auto-execute must never rebuild the shape.
        GDMLsolid._log(f"GDMLGmshTessellated execute (no-op) {fp.Label}")
        fp.purgeTouched()

    def addProperties(self):
        print("Add Properties")

    def reMesh(self, fp):
        from .GmshUtils import initialize, meshObj, getVertex, getFacets

        if not initialize():
            return
        meshObj(fp.Proxy.SourceObj, 2, True, fp.Proxy.Object)
        self.facets = getFacets()
        self.vertex = getVertex()
        fp.Proxy.vertex = self.vertex
        self.Object.numVertex = len(self.vertex)
        fp.Proxy.facets = self.facets
        self.Object.numFacets = len(self.facets)
        FreeCADGui.updateGui()

    # def execute(self, fp): in GDMLsolid

    def _ensure_vp(self, fp):
        """Re-install ViewProviderGmshTessellated if FreeCAD replaced it."""
        if not FreeCAD.GuiUp:
            return
        try:
            if not isinstance(fp.ViewObject.Proxy, ViewProviderGmshTessellated):
                print(f"[GDML] Reinstalling ViewProviderGmshTessellated"
                      f" (was {type(fp.ViewObject.Proxy).__name__})")
                ViewProviderGmshTessellated(fp.ViewObject)
        except Exception:
            pass

    def createGeometry(self, fp):
        GDMLsolid._log(f"createGeometry START {fp.Label} facets={len(self.facets)} vertex={len(self.vertex)}")
        if fp.numFacets != len(self.facets) or fp.numVertex != len(self.vertex):
            fp.numFacets = len(self.facets)   # meshed again
            fp.numVertex = len(self.vertex)
        # Re-install VP if FreeCAD's recompute cycle replaced it.
        self._ensure_vp(fp)

        # keepQuads mode: skip BRep build entirely.  Coin3D display reads
        # proxy.vertex / proxy.facets directly via _rebuild(), so no BRep
        # compound is needed.  GmshShape stays empty; the exporter reads
        # vertex/facets directly too (see GDMLTessellatedExporter).
        if getattr(fp, "keepQuads", False):
            GDMLsolid._log(f"createGeometry keepQuads=True — BRep skipped")
            if FreeCAD.GuiUp:
                try:
                    vp_proxy = fp.ViewObject.Proxy if fp.ViewObject is not None else None
                    if hasattr(vp_proxy, "_rebuild"):
                        vp_proxy._rebuild(fp)
                except Exception as exc:
                    print(f"[GDML] VP rebuild (keepQuads) failed: {exc}")
            fp.purgeTouched()
            GDMLsolid._log(f"createGeometry END (keepQuads) {fp.Label}")
            return

        mul = GDMLShared.getMult(fp)
        FCfaces = []
        quad_fail = 0
        for f in self.facets:
            if len(f) == 3:
                face = GDMLShared.triangle(
                    mul * self.vertex[f[0]],
                    mul * self.vertex[f[1]],
                    mul * self.vertex[f[2]]
                )
                if face is not None:
                    FCfaces.append(face)
            else:  # quad
                quadFace = GDMLShared.quad(
                    mul * self.vertex[f[0]],
                    mul * self.vertex[f[1]],
                    mul * self.vertex[f[2]],
                    mul * self.vertex[f[3]]
                )
                if quadFace is not None:
                    FCfaces.append(quadFace)
                else:
                    quad_fail += 1
                    face = GDMLShared.triangle(
                        mul * self.vertex[f[0]],
                        mul * self.vertex[f[1]],
                        mul * self.vertex[f[2]]
                    )
                    if face is not None:
                        FCfaces.append(face)
                    face = GDMLShared.triangle(
                        mul * self.vertex[f[0]],
                        mul * self.vertex[f[2]],
                        mul * self.vertex[f[3]]
                    )
                    if face is not None:
                        FCfaces.append(face)

        quad_ok = sum(1 for f in self.facets if len(f) == 4) - quad_fail
        GDMLsolid._log(f"createGeometry loop done: FCfaces={len(FCfaces)} quad_fail={quad_fail}")
        if quad_fail:
            print(f"[GDML] Gmsh quads → BRep: {quad_ok} kept as quads,"
                  f" {quad_fail} non-planar split to triangles"
                  f" ({len(FCfaces)} total BRep faces)."
                  f" Coin3D display uses original Gmsh topology.")

        shape = Part.makeCompound(FCfaces)
        GDMLsolid._log(f"createGeometry compound done: {len(FCfaces)} faces")

        # Store the compound in GmshShape (not fp.Shape).
        #
        # FreeCAD 1.1+'s C++ ViewProvider (PartGui::ViewProviderPart) calls
        # BRepMesh_IncrementalMesh whenever the property named "Shape" changes.
        # For 15 000+ faces this hangs the UI.  The C++ code compares the
        # changed property by pointer to pcObject->Shape specifically, so a
        # Part shape stored under any other name does NOT trigger BRepMesh.
        #
        # GmshShape is used by:
        #   - GDMLTessellatedExporter  (GDML export, reads .Faces / .Vertexes)
        #   - ViewProviderGmshTessellated (Coin3D display, genuine tri + quad)
        #
        # fp.Shape is kept empty so BRepMesh is called on a null shape → instant.
        if hasattr(fp, "GmshShape"):
            fp.GmshShape = shape
            GDMLsolid._log(f"createGeometry GmshShape assigned")
        else:
            # Fallback for objects created before GmshShape was added
            fp.Shape = shape
            GDMLsolid._log(f"createGeometry fp.Shape assigned (GmshShape not present)")

        fp.Shape = Part.Shape()
        GDMLsolid._log(f"createGeometry fp.Shape set to empty (BRepMesh bypass)")
        if hasattr(fp, "scale"):
            super().scale(fp)

        # FreeCAD batches property-change notifications; updateData("GmshShape")
        # fires before the shape is populated, then never again.  Drive the
        # Coin3D rebuild explicitly so the display is always up to date.
        if FreeCAD.GuiUp:
            try:
                vp = fp.ViewObject
                vp_proxy = vp.Proxy if vp is not None else None
                print(f"[GDML] VP proxy type: {type(vp_proxy).__name__}")
                if hasattr(vp_proxy, "_rebuild"):
                    vp_proxy._rebuild(fp)
                else:
                    print(f"[GDML] VP has no _rebuild — VP class: {type(vp_proxy).__name__}")
            except Exception as exc:
                import traceback
                print(f"[GDML] VP rebuild failed: {exc}")
                traceback.print_exc()

        fp.purgeTouched()
        GDMLsolid._log(f"createGeometry END {fp.Label}")

    # ------------------------------------------------------------------
    # Serialisation — vertex/facets are Python lists and are NOT saved by
    # FreeCAD's C++ property system, so we must handle them ourselves.
    # GmshShape (Part::PropertyPartShape) is saved automatically by FreeCAD.
    # ------------------------------------------------------------------

    def __getstate__(self):
        state = {"type": self.Type}
        if hasattr(self, "vertex") and self.vertex:
            state["vertex"] = [[v.x, v.y, v.z] for v in self.vertex]
        if hasattr(self, "facets") and self.facets:
            state["facets"] = [[int(i) for i in f] for f in self.facets]
        if hasattr(self, "colour") and self.colour is not None:
            c = self.colour
            state["colour"] = list(c) if hasattr(c, "__iter__") else c
        if hasattr(self, "SourceObj") and self.SourceObj is not None:
            try:
                state["sourceObjName"] = self.SourceObj.Name
            except Exception:
                pass
        return state

    def __setstate__(self, state):
        if state is None:
            return
        self.Type = state.get("type") or state.get("Type", "GDMLGmshTessellated")
        # keepQuads is stored as an App::PropertyBool on the FP object itself,
        # not in the proxy state, so nothing extra needed here.
        if "vertex" in state:
            self.vertex = [FreeCAD.Vector(v[0], v[1], v[2])
                           for v in state["vertex"]]
        else:
            self.vertex = []
        if "facets" in state:
            self.facets = state["facets"]
        else:
            self.facets = []
        self.colour = state.get("colour")
        # SourceObj is a live document object; stash the name and resolve it
        # in onDocumentRestored once the full document is loaded.
        self._sourceObjName = state.get("sourceObjName", "")
        self.SourceObj = None

    def onDocumentRestored(self, fp):
        """Resolve SourceObj after full document load."""
        if self._sourceObjName:
            try:
                self.SourceObj = FreeCAD.ActiveDocument.getObject(
                    self._sourceObjName)
            except Exception:
                pass


class GDMLTessellated(GDMLsolid):
    def __init__(
        self, obj, vertex, facets, flag, lunit, material, colour=None
    ):
        super().__init__(obj)
        # ########################################
        # if flag == True  - facets is Mesh.Facets - with Normals
        # if flag == False - facets is Faces i.e. from import GDMLTessellated
        # ########################################
        obj.addProperty(
            "App::PropertyInteger", "facets", "GDMLTessellated", "Facets"
        ).facets = len(facets)
        obj.setEditorMode("facets", 1)
        obj.addProperty(
            "App::PropertyInteger", "vertex", "GDMLTessellated", "Vertex"
        ).vertex = len(vertex)
        obj.setEditorMode("vertex", 1)
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLTessellated", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration",
            "material",
            "GDMLTessellated",
            "Material",
        )
        setMaterial(obj, material)
        self.updateParams(vertex, facets, flag)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        self.Type = "GDMLTessellated"
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLTessellated"

    def updateParams(self, vertex, facets, flag):
        # print('Update Params & Shape')
        self.pshape = self.createShape(vertex, facets, flag)
        # print(f"Pshape vertex {len(self.pshape.Vertexes)}")
        self.facets = len(facets)
        self.vertex = len(vertex)
        # print(f"Vertex : {self.vertex} Facets : {self.facets}")

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["editable"]:
            if fp.editable is True:
                self.addProperties()

        if prop in ["scale"]:
            self.createGeometry(fp)
            fp.purgeTouched()

    def addProperties(self):
        print("Add Properties")

    def execute(self, fp):
        # Same as GDMLGmshTessellated: shape is built only by explicit
        # createGeometry() calls. FreeCAD auto-execute just clears the flag.
        fp.purgeTouched()

    def createGeometry(self, fp):
        if hasattr(self, "pshape"):
            # print('Update Shape')
            fp.Shape = self.pshape
            if hasattr(fp, "pshape"):
                fp.pshape = self.pshape
            fp.vertex = self.vertex
            fp.facets = self.facets
        if hasattr(fp, "scale"):
            super().scale(fp)
            fp.purgeTouched()

    def createShape(self, vertex, facets, flag):
        # Viewing outside of face vertex must be counter clockwise
        # if flag == True  - facets is Mesh.Facets
        # if flag == False - factes is Faces i.e. from import GDMLTessellated
        # mul = GDMLShared.getMult(fp)
        mul = GDMLShared.getMult(self)
        # print('Create Shape')
        FCfaces = []
        for f in facets:
            # print('Facet')
            # print(f)
            if flag is True:
                FCfaces.append(GDMLShared.facet(f))
            else:
                if len(f) == 3:
                    FCfaces.append(
                        GDMLShared.triangle(
                            mul * vertex[f[0]],
                            mul * vertex[f[1]],
                            mul * vertex[f[2]]
                        )
                    )
                else:  # len should then be 4
                    try:
                        face = GDMLShared.quad(
                            mul * vertex[f[0]],
                            mul * vertex[f[1]],
                            mul * vertex[f[2]],
                            mul * vertex[f[3]]
                        )
                        FCfaces.append(face)
                    except:
                        face = GDMLShared.triangle(
                            mul * vertex[f[0]],
                            mul * vertex[f[1]],
                            mul * vertex[f[2]]
                        )
                        FCfaces.append(face)
                        face = GDMLShared.triangle(
                            mul * vertex[f[0]],
                            mul * vertex[f[2]],
                            mul * vertex[f[3]]
                        )
                        FCfaces.append(face)
        shell = Part.makeShell(FCfaces)
        if shell.isValid is False:
            FreeCAD.Console.PrintWarning("Not a valid Shell/n")

        # shell.check()
        # solid=Part.Solid(shell).removeSplitter()
        try:
            solid = Part.Solid(shell)
        except:
            # make compound rather than just barf
            # visually able to view at least
            FreeCAD.Console.PrintWarning("Problem making Solid/n")
            solid = Part.makeCompound(FCfaces)

        return solid


class GDMLSampledTessellated(GDMLsolid):
    def __init__(
        self,
        obj,
        vertex,
        facets,
        lunit,
        material,
        solidFlag,
        sampledFraction,
        colour=None,
        flag=True,
    ):
        super().__init__(obj)
        from random import random

        # ########################################
        # if flag == True  - facets is Mesh.Facets - with Normals
        # if flag == False - facets is Faces i.e. from import GDMLTessellated
        # ########################################
        obj.addProperty(
            "App::PropertyInteger",
            "facets",
            "GDMLSampledTessellated",
            "Facets",
        ).facets = len(facets)
        obj.setEditorMode("facets", 1)
        obj.addProperty(
            "App::PropertyInteger",
            "vertex",
            "GDMLSampledTessellated",
            "Vertex",
        ).vertex = len(vertex)
        obj.setEditorMode("vertex", 1)
        obj.addProperty(
            "App::PropertyEnumeration",
            "lunit",
            "GDMLSampledTessellated",
            "lunit",
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration",
            "material",
            "GDMLSampledTessellated",
            "Material",
        )

        if flag is True:
            nList = [len(f.Points) for f in facets]
        else:
            nList = [len(f) for f in facets]

        obj.addProperty(
            "App::PropertyIntegerList",
            "vertsPerFacet",
            "GDMLSampledTessellated",
            "Number of vertexes in each facet",
        ).vertsPerFacet = nList
        obj.setEditorMode("vertsPerFacet", 2)

        obj.addProperty(
            "App::PropertyBool",
            "solidFlag",
            "GDMLSampledTessellated",
            "Facets",
        ).solidFlag = solidFlag

        percentageList = [str(i) for i in range(0, 105, 5)]
        obj.addProperty(
            "App::PropertyEnumeration",
            "sampledFraction",
            "GDMLSampledTessellated",
            "Sampled percentage",
        ).sampledFraction = percentageList
        obj.sampledFraction = str(sampledFraction)

        # we use a set first to get rid of duplicate points
        vertsSet = set()
        for f in facets:
            if flag is True:
                for p in f.Points:
                    vertsSet.add(p)
            else:
                vertsSet.add(vertex[f[0]])
                vertsSet.add(vertex[f[1]])
                vertsSet.add(vertex[f[2]])
                if len(f) == 4:
                    vertsSet.add(vertex[f[3]])

        vertsList = list(vertsSet)
        obj.addProperty(
            "App::PropertyVectorList",
            "vertsList",
            "GDMLSampledTessellated",
            "Vertex list",
        ).vertsList = vertsList
        obj.setEditorMode("vertsList", 2)

        # create list of indexes for each face
        Dict = {}
        for i, v in enumerate(vertsList):
            Dict[v] = i

        # now create a list of vert number references for each face
        # there is probably a way to have lists of lists as a property;
        # I just don't know about it, so we list the indexs in order
        # and rely on the nList to get the number of points
        indexList = []
        for f in facets:
            if flag is True:
                for v in f.Points:
                    indexList.append(Dict[v])
            else:
                indexList.append(Dict[vertex[f[0]]])
                indexList.append(Dict[vertex[f[1]]])
                indexList.append(Dict[vertex[f[2]]])
                if len(f) == 4:
                    indexList.append(Dict[vertex[f[3]]])

        obj.addProperty(
            "App::PropertyIntegerList",
            "indexList",
            "GDMLSampledTessellated",
            "Index List",
        ).indexList = indexList
        obj.setEditorMode("indexList", 2)

        setMaterial(obj, material)
        self.updateParams(vertex, facets, solidFlag, sampledFraction, flag)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
            if sampledFraction == 0 and solidFlag is False:
                ViewProvider(obj.ViewObject)
                modes = obj.ViewObject.Proxy.getDisplayModes(obj)
                if "Points" in modes:
                    obj.ViewObject.DisplayMode = "Points"
                obj.ViewObject.PointColor = (random(), random(), random(), 0.0)
        self.Type = "GDMLSampledTessellated"
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLSampledTessellated"

    def updateParams(self, vertex, facets, solidFlag, sampledFraction, flag):
        # print('Update Params & Shape')
        self.pshape = self.createShape(
            vertex, facets, solidFlag, sampledFraction, flag
        )
        # print(f"Pshape vertex {len(self.pshape.Vertexes)}")
        self.facets = len(facets)
        self.vertex = len(vertex)
        # print(f"Vertex : {self.vertex} Facets : {self.facets}")

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["editable"]:
            if fp.editable is True:
                self.addProperties()

        if prop in ["scale"]:
            self.createGeometry(fp)
            fp.purgeTouched()

    def addProperties(self):
        print("Add Properties")

    def execute(self, fp):
        # Same as GDMLGmshTessellated: shape is built only by explicit
        # createGeometry() calls. FreeCAD auto-execute just clears the flag.
        fp.purgeTouched()

    def createGeometry(self, fp):
        if hasattr(self, "pshape"):
            # print('Update Shape')
            fp.Shape = self.pshape
            if hasattr(fp, "pshape"):
                fp.pshape = self.pshape
            fp.vertex = self.vertex
            fp.facets = self.facets
        if hasattr(fp, "scale"):
            super().scale(fp)
            fp.purgeTouched()

    def createShape(self, vertex, facets, solidFlag, sampledFraction, flag):
        # Viewing outside of face vertex must be counter clockwise
        # if flag == True  - facets is Mesh.Facets
        # if flag == False - factes is Faces i.e. from import GDMLTessellated
        # mul = GDMLShared.getMult(fp)
        mul = GDMLShared.getMult(self)
        if sampledFraction == 0 and solidFlag is False:
            shape = self.cloud(vertex, facets, flag)
            return shape
        # print('Create Shape')
        if solidFlag is False:
            NMax = sampledFraction * len(facets) / 100
            nskip = int(len(facets) / NMax)
            if nskip < 1:
                nskip = 1
        else:
            nskip = 1

        FCfaces = []
        skipped = 0
        split = 0
        for i in range(0, len(facets), nskip):
            f = facets[i]
            # print('Facet')
            # print(f)
            if flag is True:
                face = GDMLShared.facet(f)
                if face is None:
                    skipped += 1
                    continue
                FCfaces.append(face)
                continue
            if len(f) == 3:
                face = GDMLShared.triangle(
                    mul * vertex[f[0]], mul * vertex[f[1]], mul * vertex[f[2]]
                )
                if face is None:
                    skipped += 1
                    continue
                FCfaces.append(face)
                continue
            # quadrangular
            v0 = mul * vertex[f[0]]
            v1 = mul * vertex[f[1]]
            v2 = mul * vertex[f[2]]
            v3 = mul * vertex[f[3]]
            face = GDMLShared.quad(v0, v1, v2, v3)
            if face is not None:
                FCfaces.append(face)
                continue
            # Non-planar quad: BRep can't build a single planar face, so split it
            # into two triangles (v0,v1,v2)+(v0,v2,v3) rather than dropping it and
            # leaving a hole in the mesh.
            added = False
            for tri in (GDMLShared.triangle(v0, v1, v2),
                        GDMLShared.triangle(v0, v2, v3)):
                if tri is not None:
                    FCfaces.append(tri)
                    added = True
            if added:
                split += 1
            else:
                skipped += 1
        if split > 0:
            FreeCAD.Console.PrintMessage(
                f"GDML: split {split} non-planar quad(s) into triangles\n"
            )
        if skipped > 0:
            FreeCAD.Console.PrintWarning(
                f"GDML: skipped {skipped} degenerate facet(s) building "
                f"tessellated solid\n"
            )
        if len(FCfaces) == 0:
            FreeCAD.Console.PrintError(
                "GDML: tessellated solid has no valid facets\n"
            )
            return Part.Shape()
        if solidFlag is False:
            solid = Part.makeCompound(FCfaces)
        else:
            shell = Part.makeShell(FCfaces)
            if shell.isValid is False:
                FreeCAD.Console.PrintWarning("Not a valid Shell/n")

            # shell.check()
            # solid=Part.Solid(shell).removeSplitter()
            try:
                solid = Part.Solid(shell)
            except:
                # make compound rather than just barf
                # visually able to view at least
                FreeCAD.Console.PrintWarning("Problem making Solid/n")
                solid = Part.makeCompound(FCfaces)

        return solid

    def toMesh(self, obj):
        from .GmshUtils import facets2Mesh

        mul = GDMLShared.getMult(self)
        verts = [mul * v for v in obj.vertsList]
        facets = []
        i = 0
        for nVerts in obj.vertsPerFacet:
            facets.append(obj.indexList[i:i + nVerts])
            i += nVerts
        return facets2Mesh(verts, facets)

    def cloud(self, vertex, facets, flag):
        print("Cloud called")
        import random

        mul = GDMLShared.getMult(self)
        pts = []
        if flag is True:
            frac = 0.01
            Npts = int(frac * (len(facets)))
            while Npts < 1000 and frac < 1:
                frac += 0.01
                Npts = int(frac * (len(facets)))
            jmax = len(facets)
            for i in range(Npts):
                j = random.randrange(jmax)
                f = facets[j]
                v = Part.Vertex(f.Points[0])
                pts.append(v)
        else:
            frac = 0.01
            Npts = int(frac * len(vertex))
            while Npts < 1000 and frac < 1:
                frac += 0.01
                Npts = int(frac * (len(vertex)))
            jmax = len(vertex)
            for i in range(Npts):
                j = random.randrange(jmax)
                v = vertex[j]
                pts.append(Part.Vertex(mul * v[0], mul * v[1], mul * v[2]))

        ret = Part.makeCompound(pts)
        return ret

    def onChanged0(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["scale", "solidFlag", "sampledFraction"]:
            self.createGeometry(fp)

    def createGeometry0(self, fp):
        import time

        mul = GDMLShared.getMult(fp)
        if int(fp.sampledFraction) == 0:
            return
        # print('Create Shape')

        # The vertex index list, is not uniform, because some facets
        # could have four vertexes, instead of three:
        # indexList =     [i00, i01, i02,  i10, i11, i12, i13, i20, i21, i22, ....]
        # vertsPerFacet = [2,              3,                , 2, ...]
        # if one traverses the facets in order, as we do on export, there is no
        # problem finding the starting index for each facet. Bit if skip facets,
        # as we do below, then we must build a list of the starting indexes of
        # each facet
        """
        i0List = []
        i = 0
        for j, nVerts in enumerate(fp.vertsPerFacet):
            i0List.append(i)
            i += nVerts
        """

        FCfaces = []
        if fp.solidFlag is False:
            NMax = int(fp.sampledFraction) * fp.facets / 100
            nskip = int(fp.facets / NMax)
            if nskip < 1:
                nskip = 1
        else:
            nskip = 1

        print(f"nskip {nskip}")
        indexList = fp.indexList
        start = time.perf_counter()
        i = 0
        for j, nVerts in enumerate(fp.vertsPerFacet):
            if nVerts == 3:
                i0 = indexList[i]
                i1 = indexList[i + 1]
                i2 = indexList[i + 2]
                if j % nskip == 0:
                    FCfaces.append(
                        GDMLShared.triangle(
                            mul * fp.vertsList[i0],
                            mul * fp.vertsList[i1],
                            mul * fp.vertsList[i2]
                        )
                    )
            else:  # len should then be 4
                i0 = indexList[i]
                i1 = indexList[i + 1]
                i2 = indexList[i + 2]
                i3 = indexList[i + 3]
                if j % nskip == 0:
                    FCfaces.append(
                        GDMLShared.quad(
                            mul * fp.vertsList[i0],
                            mul * fp.vertsList[i1],
                            mul * fp.vertsList[i2],
                            mul * fp.vertsList[i3],
                        )
                    )
            i += nVerts
        end = time.perf_counter()
        print(f"time to generate faces {(end-start)}")

        start = time.perf_counter()
        if fp.solidFlag is False:
            solid = Part.makeCompound(FCfaces)
        else:
            shell = Part.makeShell(FCfaces)
            if shell.isValid is False:
                FreeCAD.Console.PrintWarning("Not a valid Shell/n")

            # shell.check()
            # solid=Part.Solid(shell).removeSplitter()
            try:
                solid = Part.Solid(shell)
            except:
                # make compound rather than just barf
                # visually able to view at least
                FreeCAD.Console.PrintWarning("Problem making Solid/n")
                solid = Part.makeCompound(FCfaces)
        end = time.perf_counter()
        print(f"time to make solid {(end-start)}")

        fp.Shape = solid
        if hasattr(fp, "scale"):
            super().scale(fp)


class GDMLTetra(GDMLsolid):  # 4 point Tetrahedron
    def __init__(self, obj, v1, v2, v3, v4, lunit, material, colour=None):
        super().__init__(obj)
        obj.addProperty("App::PropertyVector", "v1", "GDMLTra", "v1").v1 = v1
        obj.addProperty("App::PropertyVector", "v2", "GDMLTra", "v2").v2 = v2
        obj.addProperty("App::PropertyVector", "v3", "GDMLTra", "v3").v3 = v3
        obj.addProperty("App::PropertyVector", "v4", "GDMLTra", "v4").v4 = v4
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLTra", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration", "material", "GDMLTra", "Material"
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        self.Type = "GDMLTetra"
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLTetra"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["v1", "v2", "v3", "v4", "lunit"]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    def createGeometry(self, fp):
        mul = GDMLShared.getMult(fp)
        pt1 = mul * fp.v1
        pt2 = mul * fp.v2
        pt3 = mul * fp.v3
        pt4 = mul * fp.v4
        face1 = Part.Face(Part.makePolygon([pt1, pt2, pt3, pt1]))
        face2 = Part.Face(Part.makePolygon([pt1, pt2, pt4, pt1]))
        face3 = Part.Face(Part.makePolygon([pt4, pt2, pt3, pt4]))
        face4 = Part.Face(Part.makePolygon([pt1, pt3, pt4, pt1]))
        fp.Shape = Part.makeSolid(Part.makeShell([face1, face2, face3, face4]))
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLTetrahedron(GDMLsolid):

    """Does not exist as a GDML solid, but export as an Assembly of G4Tet"""

    """ See paper Poole at al - Fast Tessellated solid navigation in GEANT4 """

    def __init__(self, obj, tetra, lunit, material, colour=None):
        super().__init__(obj)
        obj.addProperty(
            "App::PropertyInteger", "tetra", "GDMLTetrahedron", "Tetra"
        ).tetra = len(tetra)
        obj.setEditorMode("tetra", 1)
        obj.addProperty(
            "App::PropertyEnumeration", "lunit", "GDMLTetrahedron", "lunit"
        )
        setLengthQuantity(obj, lunit)
        obj.addProperty(
            "App::PropertyEnumeration",
            "material",
            "GDMLTetrahedron",
            "Material",
        )
        setMaterial(obj, material)
        if FreeCAD.GuiUp:
            updateColour(obj, colour, material)
        # Suppress Placement - position & Rotation via parent App::Part
        # this makes Placement via Phyvol easier and allows copies etc
        # obj.addExtension('App::GroupExtensionPython')
        self.Tetra = tetra
        self.Object = obj
        self.Type = "GDMLTetrahedron"
        self.colour = colour
        obj.Proxy = self
        obj.Proxy.Type = "GDMLTetrahedron"

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        if "Restore" in fp.State:
            return

        if prop in ["material"]:
            if FreeCAD.GuiUp:
                if hasattr(self, "colour"):
                    if self.colour is None:
                        fp.ViewObject.ShapeColor = colourMaterial(fp.material)
                if fp.material == "G4_AIR":
                    print("Set Transparency")
                    fp.ViewObject.Transparency = 98

        if prop in ["lunit"]:
            self.createGeometry(fp)

        if prop in ["scale"]:
            self.createGeometry(fp)

    # def execute(self, fp): in GDMLsolid

    # The tetrahedra are Python lists, which FreeCAD does not save
    def __getstate__(self):
        state = {"type": self.Type}
        if hasattr(self, "Tetra"):
            state["tetra"] = [[[p.x, p.y, p.z] for p in t] for t in self.Tetra]
        return state

    def __setstate__(self, state):
        super().__setstate__(state)
        if state and "tetra" in state:
            self.Tetra = [[FreeCAD.Vector(*p) for p in t]
                          for t in state["tetra"]]

    def getTetra(self, fp):
        """The four corners of each tetrahedron.  A document saved before
        2.2.23 has them only in the shape."""
        if not hasattr(self, "Tetra"):
            mul = GDMLShared.getMult(fp)
            self.Tetra = []
            for shell in fp.Shape.Shells:
                corners = []         # each is there once for every face
                for v in shell.Vertexes:
                    if all(v.Point.distanceToPoint(c) > 1e-7
                           for c in corners):
                        corners.append(v.Point)
                self.Tetra.append([c / mul for c in corners])
        return self.Tetra

    def setTetra(self, fp, tetra):
        """Other tetrahedra in place of these; corners in mm."""
        self.Tetra = tetra
        fp.tetra = len(tetra)
        fp.lunit = "mm"
        self.createGeometry(fp)

    def makeTetra(self, pt1, pt2, pt3, pt4):
        face1 = Part.Face(Part.makePolygon([pt1, pt2, pt3, pt1]))
        face2 = Part.Face(Part.makePolygon([pt1, pt2, pt4, pt1]))
        face3 = Part.Face(Part.makePolygon([pt4, pt2, pt3, pt4]))
        face4 = Part.Face(Part.makePolygon([pt1, pt3, pt4, pt1]))
        return Part.makeShell([face1, face2, face3, face4])

    def createGeometry(self, fp):
        print("Tetrahedron")
        mul = GDMLShared.getMult(fp)
        tetraShells = []
        for t in self.getTetra(fp):
            pt1 = mul * t[0]
            pt2 = mul * t[1]
            pt3 = mul * t[2]
            pt4 = mul * t[3]
            tetraShells.append(self.makeTetra(pt1, pt2, pt3, pt4))
        fp.Shape = Part.makeCompound(tetraShells)
        if hasattr(fp, "scale"):
            super().scale(fp)
        fp.purgeTouched()


class GDMLFiles(GDMLcommon):
    def __init__(self, obj, FilesEntity, sectionDict):
        super().__init__(obj)
        """Add some custom properties to our Cone feature"""
        GDMLShared.trace("GDML Files")
        GDMLShared.trace(FilesEntity)
        obj.addProperty(
            "App::PropertyBool", "active", "GDMLFiles", "split option"
        ).active = FilesEntity
        obj.addProperty(
            "App::PropertyString", "define", "GDMLFiles", "define section"
        ).define = sectionDict.get("define", "")
        obj.addProperty(
            "App::PropertyString",
            "materials",
            "GDMLFiles",
            "materials section",
        ).materials = sectionDict.get("materials", "")
        obj.addProperty(
            "App::PropertyString", "solids", "GDMLFiles", "solids section"
        ).solids = sectionDict.get("solids", "")
        obj.addProperty(
            "App::PropertyString",
            "structure",
            "GDMLFiles",
            "structure section",
        ).structure = sectionDict.get("structure", "")
        self.Type = "GDMLFiles"
        obj.Proxy = self
        obj.Proxy.Type = "GDMLFiles"

    def execute(self, fp):
        """Do something when doing a recomputation, this method is mandatory"""
        pass

    def onChanged(self, fp, prop):
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        # if not ('Restore' in fp.State) :
        #   if not hasattr(fp,'onchange') or not fp.onchange : return
        pass


class GDMLvolume:
    def __init__(self, obj):
        obj.Proxy = self
        self.Object = obj


class GDMLconstant(GDMLcommon):
    def __init__(self, obj, name, value):
        super().__init__(obj)
        obj.addProperty(
            "App::PropertyString", "name", "GDMLconstant", "name"
        ).name = name
        obj.addProperty(
            "App::PropertyString", "value", "GDMLconstant", "value"
        ).value = value
        obj.Proxy = self
        self.Object = obj


class GDMLvariable(GDMLcommon):
    def __init__(self, obj, name, value):
        super().__init__(obj)
        obj.addProperty(
            "App::PropertyString", "name", "GDMLvariable", "name"
        ).name = name
        obj.addProperty(
            "App::PropertyString", "value", "GDMLvariable", "value"
        ).value = value
        obj.Proxy = self
        self.Object = obj


class GDMLquantity(GDMLcommon):
    def __init__(self, obj, name, type, unit, value):
        super().__init__(obj)
        obj.addProperty(
            "App::PropertyString", "name", "GDMLvariable", "name"
        ).name = name
        obj.addProperty(
            "App::PropertyString", "type", "GDMLvariable", "type"
        ).type = type
        obj.addProperty(
            "App::PropertyString", "unit", "GDMLvariable", "unit"
        ).unit = unit
        obj.addProperty(
            "App::PropertyString", "value", "GDMLvariable", "value"
        ).value = value
        obj.Proxy = self
        self.Object = obj


class GDMLmaterial(GDMLcommon):
    def __init__(
        self, obj, name, density=1.0, conduct=2.0, expand=3.0, specific=4.0
    ):
        super().__init__(obj)
        # Add most properties later
        obj.addProperty(
            "App::PropertyString", "name", "GDMLmaterial", "name"
        ).name = name
        obj.addProperty(
            "App::PropertyFloat", "density", "GDMLmaterial", "Density kg/m^3"
        ).density = density
        obj.addProperty(
            "App::PropertyFloat",
            "conduct",
            "GDMLmaterial",
            "Thermal Conductivity W/m/K",
        ).conduct = conduct
        obj.addProperty(
            "App::PropertyFloat",
            "expand",
            "GDMLmaterial",
            "Expansion Coefficient m/m/K",
        ).expand = expand
        obj.addProperty(
            "App::PropertyFloat",
            "specific",
            "GDMLmaterial",
            "Specific Heat J/kg/K",
        ).specific = specific

        obj.Proxy = self
        self.Object = obj


class GDMLfraction(GDMLcommon):
    def __init__(self, obj, ref, n):
        super().__init__(obj)
        obj.addProperty("App::PropertyFloat", "n", ref).n = n
        obj.Proxy = self
        self.Object = obj


class GDMLcomposite(GDMLcommon):
    def __init__(self, obj, name, n, ref):
        super().__init__(obj)
        obj.addProperty("App::PropertyInteger", "n", name).n = n
        obj.addProperty("App::PropertyString", "ref", name).ref = ref
        obj.Proxy = self
        self.Object = obj


class GDMLelement(GDMLcommon):
    def __init__(self, obj, name):
        super().__init__(obj)
        obj.addProperty("App::PropertyString", "name", name).name = name
        obj.Proxy = self
        self.Object = obj


class GDMLisotope(GDMLcommon):
    def __init__(self, obj, name, N, Z):
        super().__init__(obj)
        obj.addProperty("App::PropertyString", "name", name).name = name
        obj.addProperty("App::PropertyInteger", "N", name).N = N
        obj.addProperty("App::PropertyInteger", "Z", name).Z = Z
        # Name, N and Z are minimum other values are added by import
        # obj.addProperty("App::PropertyString","unit",name).unit = unit
        # obj.addProperty("App::PropertyFloat","value",name).value = value
        obj.Proxy = self
        self.Object = obj


class GDMLmatrix(GDMLcommon):
    def __init__(self, obj, name, coldim, values):
        super().__init__(obj)
        obj.addProperty(
            "App::PropertyInteger", "coldim", "GDMLmatrix", "coldin"
        ).coldim = coldim
        obj.addProperty(
            "App::PropertyString", "values", "GDMLmatrix", "values"
        ).values = values
        obj.Proxy = self
        self.Object = obj


class GDMLopticalsurface(GDMLcommon):
    def __init__(self, obj, name, model, finish, typeVal, value):
        super().__init__(obj)
        print(f"passed name {name} model {model} finish {finish} type {typeVal}")
        obj.addProperty(
            "App::PropertyEnumeration", "model", "GDMLoptical", "model"
        )
        self.modelList = [
            "glisur",   # 0 original GEANT3 model
            "unified",  # 1 UNIFIED model
            "LUT",      # 2 Look-Up-Table model (LBNL model)
            "DAVIS",    # 3 DAVIS model
            "dichroic"  # 4 dichroic filter
        ]
        obj.model = self.modelList
        # Set passed value
        if model.isnumeric():
            obj.model = self.modelList[int(model)]
        else:
            obj.model = model

        # finish    
        obj.addProperty(
            "App::PropertyEnumeration", "finish", "GDMLoptical" "finish"
        )
        self.finish = [
            "polished",             # 0  smooth perfectly polished  surface
            "polishedfrontpainted", # 1  smooth top - layer(front)  paint
            "polishedbackpainted",  # 2  same is 'polished' but with a back-paint

            "ground",               # 3 rough surface
            "groundfrontpainted",   # 4 rough top-layer (front) paint
            "groundbackpainted",    # 5 same as 'ground' but with a back-paint

            # for LBNL LUT model
            "polishedlumirrorair",  # 6 mechanically polished surface, with lumirror
            "polishedlumirrorglue", # 7 mechanically polished surface, with lumirror & meltmount
            "polishedair",          # 8 mechanically polished surface
            "polishedteflonair",    # 9 mechanically polished surface, with teflon
            "polishedtioair",       # 10 mechanically polished surface, with tio paint
            "polishedtyvekair",     # 11 mechanically polished surface, with tyvek
            "polishedvm2000air",    # 12 mechanically polished surface, with esr film
            "polishedvm2000glue",   # 13 mechanically polished surface, with esr film & meltmount

            "etchedlumirrorair",    # 14 chemically etched surface, with lumirror
            "etchedlumirrorglue",   # 15 chemically etched surface, with lumirror & meltmount
            "etchedair",            # 16 chemically etched surface
            "etchedteflonair",      # 17 chemically etched surface, with teflon
            "etchedtioair",         # 18 chemically etched surface, with tio paint
            "etchedtyvekair",       # 19 chemically etched surface, with tyvek
            "etchedvm2000air",      # 20 chemically etched surface, with esr film
            "etchedvm2000glue",     # 21 chemically etched surface, with esr film & meltmount

            "groundlumirrorair",    # 22 rough-cut surface, with lumirror
            "groundlumirrorglue",   # 23 rough-cut surface, with lumirror & meltmount
            "groundair",            # 24 rough-cut surface
            "groundteflonair",      # 25 rough-cut surface, with teflon
            "groundtioair",         # 26 rough-cut surface, with tio paint
            "groundtyvekair",       # 27 rough-cut surface, with tyvek
            "groundvm2000air",      # 28 rough-cut surface, with esr film
            "groundvm2000glue",     # 29 rough-cut surface, with esr film & meltmount

            # for DAVIS model
            "Rough_LUT",            # 30 rough surface
            "RoughTeflon_LUT",      # 31 rough surface wrapped in Teflon tape
            "RoughESR_LUT",         # 32 rough surface wrapped with ESR
            "RoughESRGrease_LUT",   # 33 rough surface wrapped with ESR
                                    # and coupled with optical grease
            "Polished_LUT",         # 34 polished surface
            "PolishedTeflon_LUT",   # 35 polished surface wrapped in Teflon tape
            "PolishedESR_LUT",      # 36 polished surface wrapped with ESR
            "PolishedESRGrease_LUT", # 37 polished surface wrapped with ESR
                                     # and coupled with optical grease
            "Detector_LUT"           # 38 polished surface with optical grease
        ]
        obj.finish = self.finish
        if finish.isnumeric():
            idx = int(finish)
            obj.finish = self.finish[idx] if 0 <= idx < len(self.finish) else self.finish[0]
        elif finish in self.finish:
            obj.finish = finish
        else:
            # Non-standard finish value (e.g. the typo 'polishlumirrorair' for
            # 'polishedlumirrorair' found in some real GDML files, or a value from
            # a newer Geant4). Keep it rather than crashing the import: extend the
            # enumeration so the exact value survives round-trip export.
            print(f"GDML Warning: optical surface finish '{finish}' is not a standard value - keeping as-is")
            self.finish = self.finish + [finish]
            obj.finish = self.finish
            obj.finish = finish

        obj.addProperty(
            "App::PropertyEnumeration", "type", "GDMLoptical", "type"
        )
        self.type = [                  # enum G4SurfaceType
            "dielectric_metal",       # dielectric-metal interface
            "dielectric_dielectric",  # dielectric-dielectric interface
            "dielectric_LUT",         # dielectric-Look-Up-Table interface
            "dielectric_LUTDAVIS",    # dielectric-Look-Up-Table DAVIS interface
            "dielectric_dichroic",    # dichroic filter interface
            "firsov",                 # for Firsov Process
            "x_ray",                  # for x-ray mirror process
            "coated",                 # coated_dielectric-dielectric interface
        ]
        obj.type = self.type
        if typeVal.isnumeric():
            obj.type = self.type[int(typeVal)]
        else:
            obj.type = typeVal

        obj.addProperty(
            "App::PropertyFloat", "value", "GDMLoptical"
        ).value = value
        obj.Proxy = self

    def onChanged(self, fp, prop):
        if prop in ["finishNum", "typeNum", "modelNum"]:
            print(f"property {prop} is no longer supported. Please adjust property {prop[:-3]}")

class GDMLskinsurface(GDMLcommon):
    def __init__(self, obj, name, prop):
        super().__init__(obj)
        obj.addProperty(
            "App::PropertyString", "surface", "GDMLskin", "surface property"
        ).surface = prop
        obj.Proxy = self
        self.Object = obj


# ??? need for GDMLcommon ???
class GDMLbordersurface(GDMLcommon):
    '''
    In gdml the bordersurface takes the name of a surface and the name of two physvols
    that are the placement of two volumes that contain the solids whose surfaces have
    a common border. In FreeCAD we do not have an object that corresponds directly
    to a physvol. We have an App::Part object that results in the creation of two gdml
    objects: (1) a <volume and (2) a <physvol. Usually, but not always, the name of the
    <volume is the Label of the App::Part. Usually, but not always, the name of the physvol
    is PV- + App::Part.Label. Because it is not always the case that the physvols do not have
    the usual names, the GDMLbordersurface does NOT store the physvol name, but rather
    the App::Part object that will, eventually, on export, result in a <physvol. We do not
    apriori know the name of that physvol. So the properties PV1 and PV2 below are NOT,
    strictly speaking physvols, they are the App::Parts that will result in the export of a physvol
    '''
    def __init__(self, obj, name, surface, pv1, pv2, check):
        super().__init__(obj)
        # print(f'pv1 : {pv1} pv2 : {pv2}')
        obj.addProperty(
            "App::PropertyString", "Surface", "GDMLborder", "surface property"
        ).Surface = surface
        obj.addProperty(
            "App::PropertyBool",
            "CheckCommonFaces",
            "GDMLborder",
            "Perform check of common faces on export",
        )
        obj.CheckCommonFaces = check
        obj.addProperty(
            "App::PropertyLinkGlobal", "PV1", "GDMLborder", "physvol PV1"
        ).PV1 = pv1
        obj.setEditorMode("PV1", 1)
        obj.addProperty(
            "App::PropertyLinkGlobal", "PV2", "GDMLborder", "physvol PV2"
        ).PV2 = pv2
        obj.setEditorMode("PV2", 1)
        obj.Proxy = self
        self.Object = obj

class GDMLPartStep(GDMLsolid):  # GDMLsolid ?

    def __init__(self, obj, path):
        super().__init__(obj)
        import os
        obj.addProperty(
            "App::PropertyString", "path", "GDMLStepPart", "directory path"
        ).path = path
        obj.Proxy = self
        self.Object = obj
        self.Type = "GDMLPartStep"
        obj.Proxy.Type = "GDMLPartStep"
        loadShape = Part.Shape()
        loadShape.read(path)
        self.Object.Shape = loadShape


    # def execute(self, fp): in GDMLsolid

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        # Changing Shape in createGeometry will redrive onChanged
        if "Restore" in fp.State:
            return

        if prop in ["path"]:
            print(f"path changed : {fp.path}")

    def createGeometry(self, fp):
        print('createGeometry')

class GDMLPartBrep(GDMLsolid):  # GDMLsolid ?

    def __init__(self, obj, path):
        super().__init__(obj)
        import os
        obj.addProperty(
            "App::PropertyString", "path", "GDMLBrepPart", "directory path"
        ).path = path
        obj.Proxy = self
        self.Type = "GDMLPartBrep"
        obj.Proxy.Type = "GDMLPartBrep"
        self.Object = obj
        loadShape = Part.Shape()
        loadShape.read(path)
        self.Object.Shape = loadShape


    # def execute(self, fp): in GDMLsolid

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        # Changing Shape in createGeometry will redrive onChanged
        if "Restore" in fp.State:
            return

        if prop in ["path"]:
            print(f"path changed : {fp.path}")

    def createGeometry(self, fp):
        print('createGeometry')


class GDMLPartShell(GDMLsolid):  # GDMLsolid ?

    def __init__(self, obj, path):
        super().__init__(obj)
        import os
        obj.addProperty(
            "App::PropertyString", "path", "GDMLShellPart", "directory path"
        ).path = path
        obj.Proxy = self
        self.Type = "GDMLPartShell"
        obj.Proxy.Type = "GDMLPartShell"
        self.Object = obj
        loadShape = Part.Shape()
        loadShape.read(path)
        self.Object.Shape = loadShape


    # def execute(self, fp): in GDMLsolid

    def onChanged(self, fp, prop):
        """Do something when a property has changed"""
        # print(fp.Label+" State : "+str(fp.State)+" prop : "+prop)
        # Changing Shape in createGeometry will redrive onChanged
        if "Restore" in fp.State:
            return

        if prop in ["path"]:
            print(f"path changed : {fp.path}")

    def createGeometry(self, fp):
        print('createGeometry')


class ViewProviderExtension(GDMLcommon):
    def __init__(self, obj):
        super().__init__(obj)
        obj.addExtension("Gui::ViewProviderGroupExtensionPython")
        obj.Proxy = self

    def getDisplayModes(self, obj):
        """Return a list of display modes."""
        modes = []
        modes.append("Shaded")
        modes.append("Wireframe")
        modes.append("Points")
        return modes

    def updateData(self, fp, prop):
        """If a property of the handled feature has changed we have the chance to handle this here"""
        # fp is the handled feature, prop is the name of the property that has changed
        # l = fp.getPropertyByName("Length")
        # w = fp.getPropertyByName("Width")
        # h = fp.getPropertyByName("Height")
        # self.scale.scaleFactor.setValue(float(l),float(w),float(h))
        pass

    def getDefaultDisplayMode(self):
        """Return the name of the default display mode. It must be defined in getDisplayModes."""
        return "Shaded"


# use general ViewProvider if poss
class ViewProvider(GDMLcommon):
    def __init__(self, obj):
        super().__init__(obj)
        """Set this object to the proxy object of the actual view provider"""
        obj.Proxy = self

    def updateData(self, fp, prop):
        """If a property of the handled feature has changed we have the chance to handle this here"""
        # print("updateData")
        # fp is the handled feature, prop is the name of the property that has changed
        # l = fp.getPropertyByName("Length")
        # w = fp.getPropertyByName("Width")
        # h = fp.getPropertyByName("Height")
        # self.scale.scaleFactor.setValue(float(l),float(w),float(h))
        pass

    def setTransparency(self, obj, value):
        obj.ViewObject.Transparency = value

    def getDisplayModes(self, obj):
        """Return a list of display modes."""
        # print("getDisplayModes")
        modes = []
        modes.append("Shaded")
        modes.append("Wireframe")
        modes.append("Points")
        return modes

    def getDefaultDisplayMode(self):
        """Return the name of the default display mode. It must be defined in getDisplayModes."""
        return "Shaded"

    def setDisplayMode(self, mode):
        """Map the display mode defined in attach with those defined in getDisplayModes.\
               Since they have the same names nothing needs to be done. This method is optional"""
        return mode

    def onChanged(self, vp, prop):
        """Here we can do something when a single property got changed"""
        # if hasattr(vp,'Name') :
        #   print("View Provider : "+vp.Name+" State : "+str(vp.State)+" prop : "+prop)
        # else :
        #   print("View Provider : prop : "+prop)
        # GDMLShared.trace("Change property: " + str(prop) + "\n")
        # if prop == "Color":
        #    c = vp.getPropertyByName("Color")
        #    self.color.rgb.setValue(c[0],c[1],c[2])

    def getIcon(self):
        """Return the icon in XPM format which will appear in the tree view. This method is\
               optional and if not defined a default icon is shown."""
        return """
           /* XPM */
           static const char * ViewProviderBox_xpm[] = {
           "16 16 6 1",
           "   c None",
           ".  c #141010",
           "+  c #615BD2",
           "@  c #C39D55",
           "#  c #000000",
           "$  c #57C355",
           "        ........",
           "   ......++..+..",
           "   .@@@@.++..++.",
           "   .@@@@.++..++.",
           "   .@@  .++++++.",
           "  ..@@  .++..++.",
           "###@@@@ .++..++.",
           "##$.@@$#.++++++.",
           "#$#$.$$$........",
           "#$$#######      ",
           "#$$#$$$$$#      ",
           "#$$#$$$$$#      ",
           "#$$#$$$$$#      ",
           " #$#$$$$$#      ",
           "  ##$$$$$#      ",
           "   #######      "};
           """

    def __getstate__(self):
        """When saving the document this object gets stored using Python's json module.\
               Since we have some un-serializable parts here -- the Coin stuff -- we must define this method\
               to return a tuple of all serializable objects or None."""
        return None

    def __setstate__(self, state):
        """When restoring the serialized object from document we have the chance to set some internals here.\
               Since no data were serialized nothing needs to be done here."""
        return None


class ViewProviderGmshTessellated(ViewProvider):
    """
    Coin3D-based ViewProvider for GDMLGmshTessellated.

    Renders the tessellation mesh directly via SoIndexedFaceSet, preserving
    genuine triangle AND quad faces as produced by Gmsh.

    Design rationale
    ----------------
    FreeCAD 1.1+'s C++ ViewProvider (PartGui::ViewProviderPart) calls
    BRepMesh_IncrementalMesh whenever the property named "Shape" changes.
    For meshes with 15 000+ faces this hangs the UI.  The C++ code
    identifies the Shape property by pointer comparison, so any Part shape
    stored under a different name bypasses BRepMesh entirely.

    GDMLGmshTessellated stores the compound in fp.GmshShape (not fp.Shape).
    fp.Shape is kept as an empty Part.Shape() so BRepMesh is called on a
    null shape and returns immediately.  This ViewProvider watches GmshShape
    and rebuilds the Coin3D scene graph whenever it changes.
    """

    def _init_coin_nodes(self):
        """Create Coin3D nodes if not already present.

        Called from __init__, attach(), and _rebuild() so the nodes always
        exist regardless of whether __init__ was called before attach() during
        document restore.
        """
        if hasattr(self, "_sep"):
            return
        from pivy import coin
        self._sep = coin.SoSeparator()
        # SoShapeHints UNKNOWN_ORDERING disables back-face culling.
        self._hints = coin.SoShapeHints()
        self._hints.vertexOrdering.setValue(coin.SoShapeHints.UNKNOWN_ORDERING)
        self._hints.shapeType.setValue(coin.SoShapeHints.UNKNOWN_SHAPE_TYPE)
        # SoDrawStyle LINES renders polygon edges only (wireframe mesh view).
        self._draw_style = coin.SoDrawStyle()
        self._draw_style.style.setValue(coin.SoDrawStyle.LINES)
        self._coords = coin.SoCoordinate3()
        self._face_set = coin.SoIndexedFaceSet()
        self._sep.addChild(self._hints)
        self._sep.addChild(self._draw_style)
        self._sep.addChild(self._coords)
        self._sep.addChild(self._face_set)

    def __init__(self, obj):
        self._init_coin_nodes()
        super().__init__(obj)   # sets obj.Proxy = self; FreeCAD calls attach()

    def _inject_into_sg(self):
        """Add _sep directly to the active 3D view scene graph.

        addDisplayMode() alone does not reliably activate the Coin3D node
        in FreeCAD 1.1+, so we bypass the mode-switch and add the separator
        directly to the root scene graph.  Guard with _in_sg so it's done
        at most once per VP instance.
        """
        if getattr(self, "_in_sg", False):
            return
        try:
            import FreeCADGui
            view = FreeCADGui.ActiveDocument.ActiveView
            sg = view.getSceneGraph()
            sg.addChild(self._sep)
            self._in_sg = True
        except Exception:
            pass

    def attach(self, obj):
        """Register Coin3D nodes with the scene graph display modes."""
        self._init_coin_nodes()
        obj.addDisplayMode(self._sep, "Flat Lines")
        obj.addDisplayMode(self._sep, "Shaded")
        obj.addDisplayMode(self._sep, "Wireframe")
        obj.addDisplayMode(self._sep, "Points")
        self._inject_into_sg()
        self._rebuild(obj.Object)

    def updateData(self, fp, prop):
        """Rebuild Coin3D nodes when relevant properties change."""
        if prop not in ("GmshShape", "Shape"):
            return
        self._rebuild(fp)

    def _rebuild(self, fp):
        """Populate Coin3D nodes from proxy vertex/facet data.

        Reads proxy.vertex and proxy.facets directly rather than traversing
        fp.GmshShape.Faces, so genuine Gmsh quads (including non-planar ones
        that cannot be represented as BRep planar faces) are displayed correctly.
        """
        self._init_coin_nodes()
        if not hasattr(self, "_coords"):
            return  # coin nodes unavailable (shouldn't happen after _init)
        proxy = getattr(fp, "Proxy", None)
        if proxy is None:
            return
        vertex = getattr(proxy, "vertex", None)
        facets = getattr(proxy, "facets", None)
        if not vertex or not facets:
            return
        try:
            from pivy import coin
            mul = GDMLShared.getMult(fp)
            # Build SbVec3f list — explicit type avoids silent pivy no-ops
            # that can occur when passing plain Python tuples in some builds.
            pts = [coin.SbVec3f(float(mul * v.x if hasattr(v, 'x') else (mul * v)[0]),
                                float(mul * v.y if hasattr(v, 'y') else (mul * v)[1]),
                                float(mul * v.z if hasattr(v, 'z') else (mul * v)[2]))
                   for v in vertex]
            # setNum: setValues keeps what is left of a larger mesh before
            self._coords.point.setNum(len(pts))
            self._coords.point.setValues(0, len(pts), pts)
            n_pts = self._coords.point.getNum()
            # Convert every index to Python int — numpy int32 can silently
            # fail with some pivy SoMFInt32.setValues builds.
            indices = []
            for f in facets:
                for idx in f:
                    indices.append(int(idx))
                indices.append(-1)   # Coin3D face terminator
            self._face_set.coordIndex.setNum(len(indices))
            self._face_set.coordIndex.setValues(0, len(indices), indices)
            n_idx = self._face_set.coordIndex.getNum()
            print(f"[GDML] Tessellation: {len(pts)} verts → Coin3D has {n_pts},"
                  f" {len(facets)} faces, {len(indices)} indices → Coin3D has {n_idx}")
        except Exception as exc:
            import traceback
            print(f"[GDML] ViewProviderGmshTessellated display error: {exc}")
            traceback.print_exc()

    def onDocumentRestored(self, fp):
        """Re-populate Coin3D nodes after document load.

        attach() may have been called before the feature proxy's __setstate__
        restored vertex/facets, leaving the Coin3D nodes empty.  By the time
        onDocumentRestored fires, all proxies are fully restored, so _rebuild
        can actually populate the mesh.  Also redo the scene-graph injection
        because the 3D view's SG is rebuilt on document load.
        """
        if not FreeCAD.GuiUp:
            return
        self._init_coin_nodes()
        self._in_sg = False      # force re-injection into the fresh SG
        self._inject_into_sg()
        self._rebuild(fp)

    def getDisplayModes(self, obj):
        return ["Flat Lines", "Shaded", "Wireframe", "Points"]

    def getDefaultDisplayMode(self):
        return "Flat Lines"

    def setDisplayMode(self, mode):
        """Map display mode names — required by some FreeCAD versions."""
        return mode

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


#
# ---------------------------------------------------------------------------
#   Scripting / AI construction helpers
# ---------------------------------------------------------------------------
#
#   The make* functions below create a GDML solid *inside its own logical
#   volume* (an App::Part), placed in a parent volume (the world by default).
#   That is the structure exportGDML expects:
#
#       worldVOL (App::Part)
#           WorldBox (GDMLBox)          <- the world's own solid, first child
#           Absorber (App::Part)        <- logical volume / physvol placement
#               GDMLBox_Absorber_solid  <- the solid, carries the material
#
#   Conventions (shared by every make* function):
#     * Dimensions follow the GDML element of the same name (e.g. box x/y/z
#       are FULL lengths, eltube dx/dy/dz are HALF lengths).
#     * lunit defaults to "mm", aunit defaults to "deg".
#     * material must be a known material name (e.g. "G4_Pb"); unknown names
#       raise ValueError with close matches, they are never silently replaced.
#       If omitted, the GDML preference "Default material" is used.
#     * Keyword-only options:
#         name     - volume name (GDML <volume name>); solid is "<name>_solid"
#         parent   - volume to place in: App::Part, a solid inside one, or a
#                    Label string.  Default: the world volume.
#         position - (x, y, z) in the same lunit as the solid, or a
#                    FreeCAD.Placement (then rotation must be None)
#         rotation - (rx, ry, rz) degrees about the fixed X, then Y, then Z
#                    axes; or ((ax, ay, az), angle_deg); or FreeCAD.Rotation.
#                    This is the rotation you see in FreeCAD - exportGDML
#                    converts it to GDML's (inverse) physvol convention.
#         doc      - document or document name (default: active document)
#     * Every function returns the created solid feature.  Use getVolume(solid)
#       to get its logical volume (App::Part).
#

import re  # noqa: E402

_LUNIT_TO_MM = {
    "nm": 1e-6,
    "um": 1e-3,
    "mm": 1.0,
    "cm": 10.0,
    "m": 1000.0,
    "km": 1e6,
}

_COLOUR_NAMES = {
    "black": (0.0, 0.0, 0.0),
    "blue": (0.0, 0.0, 1.0),
    "brown": (0.45, 0.25, 0.0),
    "cyan": (0.0, 1.0, 1.0),
    "gray": (0.5, 0.5, 0.5),
    "grey": (0.5, 0.5, 0.5),
    "green": (0.0, 1.0, 0.0),
    "magenta": (1.0, 0.0, 1.0),
    "orange": (1.0, 0.5, 0.0),
    "red": (1.0, 0.0, 0.0),
    "white": (1.0, 1.0, 1.0),
    "yellow": (1.0, 1.0, 0.0),
}

_BOOLEAN_TYPES = ("Part::Cut", "Part::Fuse", "Part::Common")


def _isGDMLSolid(obj):
    proxy = getattr(obj, "Proxy", None)
    typ = getattr(proxy, "Type", "")
    return isinstance(typ, str) and typ.startswith("GDML") \
        and obj.TypeId == "Part::FeaturePython"


def _isSolidLike(obj):
    return _isGDMLSolid(obj) or obj.TypeId in _BOOLEAN_TYPES


def _getDoc(doc=None):
    """Return the target document, make it active and make sure it is a
    GDML document (Materials groups + world volume)."""
    if doc is None:
        doc = FreeCAD.ActiveDocument
        if doc is None:
            raise RuntimeError(
                "No active document - create one with "
                "GDMLDesign.newDocument('MyDesign')"
            )
    elif isinstance(doc, str):
        doc = FreeCAD.getDocument(doc)
    if FreeCAD.ActiveDocument is not doc:
        # setMaterial()/rebuildMaterialsList() work on the active document
        FreeCAD.setActiveDocument(doc.Name)
        if FreeCAD.GuiUp:
            FreeCADGui.setActiveDocument(doc.Name)
    _ensureGDMLDoc(doc)
    return doc


def _ensureGDMLDoc(doc):
    if doc.getObject("Materials") is not None and getWorld(doc) is not None:
        return
    if doc.getObject("Materials") is None and getWorld(doc) is None:
        # Empty (non GDML) document - give it the default GDML structure
        from .importGDML import processGDML, joinDir

        processGDML(doc, True, joinDir("Resources/Default.gdml"),
                    False, 1, True)
        markMaterialsListDirty()
        return
    raise RuntimeError(
        f"Document '{doc.Name}' is not a GDML document (it has "
        + ("no Materials group" if getWorld(doc) is not None
           else "no world volume")
        + "). Use GDMLDesign.newDocument() to start a GDML design."
    )


def getWorld(doc=None):
    """Return the world volume (first root App::Part) of doc, or None."""
    if doc is None:
        doc = FreeCAD.ActiveDocument
    if doc is None:
        return None
    for obj in doc.RootObjects:
        if obj.TypeId == "App::Part":
            return obj
    return None


def getVolume(obj):
    """Return the logical volume (App::Part) that holds solid obj.
    An App::Part is returned unchanged."""
    if obj.TypeId == "App::Part":
        return obj
    vol = obj.getParentGeoFeatureGroup()
    if vol is None or vol.TypeId != "App::Part":
        raise ValueError(
            f"{obj.Label} is not inside a GDML volume (App::Part)")
    return vol


def getSolid(volume):
    """Return the solid (GDML solid or boolean) that defines a logical
    volume, or None for an assembly / empty volume."""
    vol = getVolume(volume)
    claimed = set()
    for o in vol.Group:
        if o.TypeId in _BOOLEAN_TYPES:
            claimed.update([o.Base, o.Tool])
    # The defining solid is the top-level one, i.e. not a boolean operand
    for o in vol.Group:
        if _isSolidLike(o) and o not in claimed:
            return o
    return None


def _resolveVolume(parent, doc):
    """parent: None (world), App::Part, solid inside a volume, or Label."""
    if parent is None:
        world = getWorld(doc)
        if world is None:
            raise RuntimeError("Document has no world volume")
        return world
    if isinstance(parent, str):
        objs = doc.getObjectsByLabel(parent)
        if not objs:
            obj = doc.getObject(parent)
            objs = [obj] if obj is not None else []
        if not objs:
            raise ValueError(f"No volume with Label or Name '{parent}'")
        parent = objs[0]
    if parent.TypeId == "App::Link":
        raise ValueError(
            f"'{parent.Label}' is a placed copy (App::Link); add daughters "
            f"to the original volume '{parent.LinkedObject.Label}' instead"
        )
    return getVolume(parent)


def _checkUnit(lunit=None, aunit=None):
    if lunit is not None and lunit not in LengthQuantityList:
        raise ValueError(f"lunit '{lunit}' not one of {LengthQuantityList}")
    if aunit is not None and aunit not in AngleQuantityList:
        raise ValueError(f"aunit '{aunit}' not one of {AngleQuantityList}")


def _checkPositive(**kw):
    for k, v in kw.items():
        if v is None or float(v) <= 0:
            raise ValueError(f"{k} must be > 0 (got {v})")


def _vec(v, mul=1.0):
    if isinstance(v, FreeCAD.Vector):
        return FreeCAD.Vector(v) * mul
    x, y, z = v
    return FreeCAD.Vector(float(x), float(y), float(z)) * mul


def _toRotation(rotation):
    if rotation is None:
        return FreeCAD.Rotation()
    if isinstance(rotation, FreeCAD.Rotation):
        return FreeCAD.Rotation(rotation.Q)
    if len(rotation) == 2:          # ((ax, ay, az), angle_deg)
        axis, angle = rotation
        return FreeCAD.Rotation(_vec(axis), float(angle))
    if len(rotation) == 3:          # (rx, ry, rz) deg, fixed axes X,Y,Z
        rx, ry, rz = (float(a) for a in rotation)
        return FreeCAD.Rotation(rz, ry, rx)  # yaw(Z), pitch(Y), roll(X)
    raise ValueError(
        "rotation must be (rx, ry, rz), ((ax, ay, az), angle) "
        "or FreeCAD.Rotation"
    )


def _toPlacement(position=None, rotation=None, lunit="mm"):
    if isinstance(position, FreeCAD.Placement):
        if rotation is not None:
            raise ValueError("Give either a Placement or position+rotation")
        return FreeCAD.Placement(position)
    _checkUnit(lunit=lunit)
    base = FreeCAD.Vector()
    if position is not None:
        base = _vec(position, _LUNIT_TO_MM[lunit])
    return FreeCAD.Placement(base, _toRotation(rotation))


def _normColour(colour):
    """None, (r,g,b), (r,g,b,transparency), '#RRGGBB' or a colour name ->
    None or a 4-tuple (r, g, b, transparency) with values 0..1."""
    if colour is None:
        return None
    if isinstance(colour, str):
        c = colour.strip()
        if c.startswith("#") and len(c) == 7:
            rgb = tuple(int(c[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
        elif c.lower() in _COLOUR_NAMES:
            rgb = _COLOUR_NAMES[c.lower()]
        else:
            raise ValueError(
                f"Unknown colour '{colour}': use '#RRGGBB', (r, g, b) or "
                f"one of {sorted(_COLOUR_NAMES)}"
            )
        return rgb + (0.0,)
    vals = tuple(float(v) for v in colour)
    if any(v > 1.0 for v in vals[:3]):  # 0..255 given
        vals = tuple(v / 255.0 for v in vals[:3]) + vals[3:]
    if len(vals) == 3:
        return vals + (0.0,)
    if len(vals) == 4:
        return vals
    raise ValueError("colour must have 3 or 4 components")


def _refreshMaterialsList():
    global MaterialsListDirty
    MaterialsList.clear()
    rebuildMaterialsList()
    MaterialsListDirty = False


def _resolveMaterial(material):
    """Validate a material name against the active document's materials."""
    if material in (None, 0, ""):
        params = FreeCAD.ParamGet(
            "User parameter:BaseApp/Preferences/Mod/GDML")
        material = params.GetString("defaultMaterial", "").strip()
        if not material:
            raise ValueError(
                "material is required, e.g. material='G4_Pb' "
                "(see GDMLDesign.listMaterials())"
            )
    material = str(material)
    _refreshMaterialsList()
    if material not in MaterialsList:
        import difflib

        close = difflib.get_close_matches(material, MaterialsList, n=5,
                                          cutoff=0.6)
        hint = f" Did you mean: {', '.join(close)}?" if close else ""
        raise ValueError(
            f"Unknown material '{material}'.{hint} "
            "Use GDMLDesign.listMaterials('pattern') to search or "
            "GDMLDesign.addMaterial(...) to define one."
        )
    return material


_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.\-]*$")


def _checkName(name):
    if not isinstance(name, str) or not _NAME_RE.match(name):
        raise ValueError(
            f"Invalid name {name!r}: use letters, digits, '_', '-', '.' "
            "and start with a letter or '_'"
        )
    return name


def _uniqueName(doc, base):
    if not doc.getObjectsByLabel(base):
        return base
    i = 1
    while doc.getObjectsByLabel(f"{base}_{i}"):
        i += 1
    return f"{base}_{i}"


def _newVolume(doc, parent, name, placement):
    """Create a logical volume (App::Part) called name inside parent."""
    from .importGDML import addSurfList

    _checkName(name)
    parentVol = _resolveVolume(parent, doc)
    if doc.getObjectsByLabel(name):
        raise ValueError(
            f"'{name}' is already used in {doc.Name}; "
            "choose another name (GDML names must be unique)"
        )
    vol = parentVol.newObject("App::Part", "LV")
    vol.Label = name
    if hasattr(vol, "Material"):
        vol.setEditorMode("Material", 2)
    addSurfList(doc, vol)
    vol.Placement = placement
    return vol


def _removeVolume(vol):
    try:
        doc = vol.Document
        vol.removeObjectsFromDocument()
        doc.removeObject(vol.Name)
    except Exception:
        pass


def _build(typeName, defaultName, material, colour, lunit, aunit,
           name, parent, position, rotation, doc, init, children=None):
    """Shared body of every make* function.

    Validates everything first, then creates the volume and the
    Part::FeaturePython, calls init(obj, material, colour) - the unchanged
    PartFeature class constructor - and adds children (zplanes, rzpoints,
    2D vertices, sections) for group-extension solids.  If anything fails
    the half-built volume is removed again so a retry starts clean."""
    _checkUnit(lunit, aunit)
    doc = _getDoc(doc)
    material = _resolveMaterial(material)
    colour = _normColour(colour)
    placement = _toPlacement(position, rotation, lunit)
    name = _uniqueName(doc, defaultName) if name is None else name
    vol = _newVolume(doc, parent, name, placement)
    try:
        obj = vol.newObject("Part::FeaturePython", typeName)
        # exportGDML strips the leading "GDMLxxx_" so the solid is exported
        # as "<volume>_solid" - solid and volume names stay distinct.
        obj.Label = f"{typeName}_{vol.Label}_solid"
        if children:
            # Solids built from child objects (zplanes, rzpoints, 2D vertices,
            # sections) need the group extension.  GDMLPolycone,
            # GDMLGenericPolycone and GDMLXtru add it in __init__;
            # GDMLPolyhedra and GDMLGenericPolyhedra do not, so add it here
            # first, exactly as importGDML does before creating them.
            obj.addExtension("App::GroupExtensionPython")
        init(obj, material, colour)
        if children:
            _addChildren(obj, children)
        if FreeCAD.GuiUp:
            if children:
                ViewProviderExtension(obj.ViewObject)
            else:
                ViewProvider(obj.ViewObject)
        obj.recompute()
        if obj.Shape.isNull() and hasattr(obj.Proxy, "createGeometry"):
            obj.Proxy.createGeometry(obj)
    except Exception:
        _removeVolume(vol)
        raise
    return obj


def _addChildren(obj, items):
    """Add helper objects (zplane, rzpoint, 2D vertex, section) to a
    group-extension solid. items: list of (objName, initFunc, args)."""
    doc = obj.Document
    for objName, initFunc, args in items:
        child = doc.addObject("App::FeaturePython", objName)
        obj.addObject(child)
        initFunc(child, *args)


#
#   Box, cone, sphere, trap, tube, arb8 keep their original positional
#   argument order so existing scripts keep working.
#
def makeBox(x, y, z, lunit="mm", material=None, colour=None, *,
            name=None, parent=None, position=None, rotation=None, doc=None):
    """GDML <box>: x, y, z are FULL lengths, centred on the origin."""
    _checkPositive(x=x, y=y, z=z)
    return _build(
        "GDMLBox", "Box", material, colour, lunit, None,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLBox(o, x, y, z, lunit, m, c))


def makeCone(rmin1, rmax1, rmin2, rmax2, z, startphi=0.0, deltaphi=360.0,
             aunit="deg", lunit="mm", material=None, colour=None, *,
             name=None, parent=None, position=None, rotation=None, doc=None):
    """GDML <cone>: radii at -z/2 (rmin1, rmax1) and +z/2 (rmin2, rmax2);
    z is the FULL length."""
    _checkPositive(z=z, deltaphi=deltaphi)
    if rmax1 <= rmin1 and rmax2 <= rmin2:
        raise ValueError("rmax must exceed rmin at one end at least")
    return _build(
        "GDMLCone", "Cone", material, colour, lunit, aunit,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLCone(o, rmin1, rmax1, rmin2, rmax2, z, startphi,
                                 deltaphi, aunit, lunit, m, c))


def makeSphere(rmin, rmax, startphi=0.0, deltaphi=360.0, starttheta=0.0,
               deltatheta=180.0, aunit="deg", lunit="mm", material=None,
               colour=None, *, name=None, parent=None, position=None,
               rotation=None, doc=None):
    """GDML <sphere>: shell rmin..rmax; phi is azimuth, theta polar angle
    measured from +z."""
    _checkPositive(rmax=rmax, deltaphi=deltaphi, deltatheta=deltatheta)
    if rmin < 0 or rmin >= rmax:
        raise ValueError("need 0 <= rmin < rmax")
    return _build(
        "GDMLSphere", "Sphere", material, colour, lunit, aunit,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLSphere(o, rmin, rmax, startphi, deltaphi,
                                   starttheta, deltatheta, aunit, lunit, m, c))


def makeTrap(z, theta, phi, x1, x2, x3, x4, y1, y2, alpha, aunit="deg",
             lunit="mm", material=None, colour=None, *, name=None,
             parent=None, position=None, rotation=None, doc=None):
    """GDML <trap> (single alpha used for both ends): z, y1, y2, x1..x4 are
    FULL lengths; x1, x2 at -z/2 (y1), x3, x4 at +z/2 (y2)."""
    _checkPositive(z=z, x1=x1, x2=x2, x3=x3, x4=x4, y1=y1, y2=y2)
    return _build(
        "GDMLTrap", "Trap", material, colour, lunit, aunit,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLTrap(o, z, theta, phi, x1, x2, x3, x4, y1, y2,
                                 alpha, aunit, lunit, m, c))


def makeTube(rmin, rmax, z, startphi=0.0, deltaphi=360.0, aunit="deg",
             lunit="mm", material=None, colour=None, *, name=None,
             parent=None, position=None, rotation=None, doc=None):
    """GDML <tube>: cylinder along z, z is the FULL length; rmin=0 for a
    solid cylinder."""
    _checkPositive(rmax=rmax, z=z, deltaphi=deltaphi)
    if rmin < 0 or rmin >= rmax:
        raise ValueError("need 0 <= rmin < rmax")
    return _build(
        "GDMLTube", "Tube", material, colour, lunit, aunit,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLTube(o, rmin, rmax, z, startphi, deltaphi, aunit,
                                 lunit, m, c))


def makeArb8(v1x, v1y, v2x, v2y, v3x, v3y, v4x, v4y, v5x, v5y, v6x,
             v6y, v7x, v7y, v8x, v8y, dz, lunit="mm", material=None,
             colour=None, *, name=None, parent=None, position=None,
             rotation=None, doc=None):
    """GDML <arb8>: v1..v4 (x, y) at z=-dz, v5..v8 at z=+dz (dz is the
    HALF length); vertices clockwise seen from +z."""
    _checkPositive(dz=dz)
    return _build(
        "GDMLArb8", "Arb8", material, colour, lunit, None,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLArb8(o, v1x, v1y, v2x, v2y, v3x, v3y, v4x, v4y,
                                 v5x, v5y, v6x, v6y, v7x, v7y, v8x, v8y, dz,
                                 lunit, m, c))


#
#   Solids that previously had no make* function: arguments follow the
#   attribute order of the GDML element.
#
def makeOrb(r, lunit="mm", material=None, colour=None, *, name=None,
            parent=None, position=None, rotation=None, doc=None):
    """GDML <orb>: full solid sphere of radius r."""
    _checkPositive(r=r)
    return _build(
        "GDMLOrb", "Orb", material, colour, lunit, None,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLOrb(o, r, lunit, m, c))


def makeEllipsoid(ax, by, cz, zcut1=None, zcut2=None, lunit="mm",
                  material=None, colour=None, *, name=None, parent=None,
                  position=None, rotation=None, doc=None):
    """GDML <ellipsoid>: semi-axes ax, by, cz; optional cuts below zcut1
    and above zcut2 (default: no cut)."""
    _checkPositive(ax=ax, by=by, cz=cz)
    zcut1 = -cz if zcut1 is None else zcut1
    zcut2 = cz if zcut2 is None else zcut2
    if zcut1 >= zcut2:
        raise ValueError("need zcut1 < zcut2")
    return _build(
        "GDMLEllipsoid", "Ellipsoid", material, colour, lunit, None,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLEllipsoid(o, ax, by, cz, zcut1, zcut2, lunit, m,
                                      c))


def makeElTube(dx, dy, dz, lunit="mm", material=None, colour=None, *,
               name=None, parent=None, position=None, rotation=None,
               doc=None):
    """GDML <eltube>: elliptical cylinder, semi-axes dx, dy and HALF
    length dz."""
    _checkPositive(dx=dx, dy=dy, dz=dz)
    return _build(
        "GDMLElTube", "ElTube", material, colour, lunit, None,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLElTube(o, dx, dy, dz, lunit, m, c))


def makeElCone(dx, dy, zmax, zcut, lunit="mm", material=None, colour=None,
               *, name=None, parent=None, position=None, rotation=None,
               doc=None):
    """GDML <elcone>: elliptical cone, dx, dy are dimensionless semi-axis
    slopes, apex at zmax, cut at +/-zcut (zcut <= zmax)."""
    _checkPositive(dx=dx, dy=dy, zmax=zmax, zcut=zcut)
    if zcut > zmax:
        raise ValueError("need zcut <= zmax")
    return _build(
        "GDMLElCone", "ElCone", material, colour, lunit, None,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLElCone(o, dx, dy, zmax, zcut, lunit, m, c))


def makeParaboloid(rlo, rhi, dz, lunit="mm", material=None, colour=None,
                   *, name=None, parent=None, position=None, rotation=None,
                   doc=None):
    """GDML <paraboloid>: radius rlo at -dz, rhi at +dz (dz HALF length)."""
    _checkPositive(rhi=rhi, dz=dz)
    return _build(
        "GDMLParaboloid", "Paraboloid", material, colour, lunit, None,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLParaboloid(o, rlo, rhi, dz, lunit, m, c))


def makeHype(rmin, rmax, z, inst=0.0, outst=0.0, aunit="deg", lunit="mm",
             material=None, colour=None, *, name=None, parent=None,
             position=None, rotation=None, doc=None):
    """GDML <hype>: hyperbolic tube, inner/outer stereo angles inst, outst;
    z is the FULL length."""
    _checkPositive(rmax=rmax, z=z)
    return _build(
        "GDMLHype", "Hype", material, colour, lunit, aunit,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLHype(o, rmin, rmax, z, inst, outst, aunit, lunit,
                                 m, c))


def makePara(x, y, z, alpha=0.0, theta=0.0, phi=0.0, aunit="deg",
             lunit="mm", material=None, colour=None, *, name=None,
             parent=None, position=None, rotation=None, doc=None):
    """GDML <para>: parallelepiped, x, y, z FULL lengths."""
    _checkPositive(x=x, y=y, z=z)
    return _build(
        "GDMLPara", "Para", material, colour, lunit, aunit,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLPara(o, x, y, z, alpha, theta, phi, aunit, lunit,
                                 m, c))


def makeTrd(x1, x2, y1, y2, z, lunit="mm", material=None, colour=None, *,
            name=None, parent=None, position=None, rotation=None, doc=None):
    """GDML <trd>: x1, y1 at -z/2 and x2, y2 at +z/2; all FULL lengths."""
    _checkPositive(x1=x1, x2=x2, y1=y1, y2=y2, z=z)
    return _build(
        "GDMLTrd", "Trd", material, colour, lunit, None,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLTrd(o, z, x1, x2, y1, y2, lunit, m, c))


def makeTorus(rmin, rmax, rtor, startphi=0.0, deltaphi=360.0, aunit="deg",
              lunit="mm", material=None, colour=None, *, name=None,
              parent=None, position=None, rotation=None, doc=None):
    """GDML <torus>: tube radii rmin..rmax swept at radius rtor."""
    _checkPositive(rmax=rmax, rtor=rtor, deltaphi=deltaphi)
    if rmin < 0 or rmin >= rmax or rmax > rtor:
        raise ValueError("need 0 <= rmin < rmax <= rtor")
    return _build(
        "GDMLTorus", "Torus", material, colour, lunit, aunit,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLTorus(o, rmin, rmax, rtor, startphi, deltaphi,
                                  aunit, lunit, m, c))


def makeCutTube(rmin, rmax, z, lowNormal=(0, 0, -1), highNormal=(0, 0, 1),
                startphi=0.0, deltaphi=360.0, aunit="deg", lunit="mm",
                material=None, colour=None, *, name=None, parent=None,
                position=None, rotation=None, doc=None):
    """GDML <cutTube>: tube (z FULL length) with end faces cut by planes
    with outward normals lowNormal (at -z/2) and highNormal (at +z/2)."""
    _checkPositive(rmax=rmax, z=z, deltaphi=deltaphi)
    lx, ly, lz = (float(v) for v in lowNormal)
    hx, hy, hz = (float(v) for v in highNormal)
    if lz >= 0 or hz <= 0:
        raise ValueError("lowNormal needs z < 0 and highNormal z > 0")
    return _build(
        "GDMLcutTube", "CutTube", material, colour, lunit, aunit,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLcutTube(o, rmin, rmax, z, startphi, deltaphi,
                                    aunit, lx, ly, lz, hx, hy, hz, lunit, m,
                                    c))


def makeTwistedBox(PhiTwist, x, y, z, aunit="deg", lunit="mm",
                   material=None, colour=None, *, name=None, parent=None,
                   position=None, rotation=None, doc=None):
    """GDML <twistedbox>: box (FULL lengths) twisted by PhiTwist about z."""
    _checkPositive(x=x, y=y, z=z)
    return _build(
        "GDMLTwistedbox", "TwistedBox", material, colour, lunit, aunit,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLTwistedbox(o, PhiTwist, x, y, z, aunit, lunit, m,
                                       c))


def makeTwistedTrd(PhiTwist, x1, x2, y1, y2, z, aunit="deg", lunit="mm",
                   material=None, colour=None, *, name=None, parent=None,
                   position=None, rotation=None, doc=None):
    """GDML <twistedtrd>: trd (FULL lengths) twisted by PhiTwist."""
    _checkPositive(x1=x1, x2=x2, y1=y1, y2=y2, z=z)
    return _build(
        "GDMLTwistedtrd", "TwistedTrd", material, colour, lunit, aunit,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLTwistedtrd(o, PhiTwist, z, x1, x2, y1, y2, aunit,
                                       lunit, m, c))


def makeTwistedTrap(PhiTwist, z, theta, phi, x1, x2, x3, x4, y1, y2,
                    alpha, aunit="deg", lunit="mm", material=None,
                    colour=None, *, name=None, parent=None, position=None,
                    rotation=None, doc=None):
    """GDML <twistedtrap>: as makeTrap, twisted by PhiTwist."""
    _checkPositive(z=z, x1=x1, x2=x2, x3=x3, x4=x4, y1=y1, y2=y2)
    return _build(
        "GDMLTwistedtrap", "TwistedTrap", material, colour, lunit, aunit,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLTwistedtrap(o, PhiTwist, z, theta, phi, x1, x2, x3,
                                        x4, y1, y2, alpha, aunit, lunit, m, c))


def makeTwistedTubs(twistedangle, endinnerrad, endouterrad, zlen,
                    phi=90.0, aunit="deg", lunit="mm", material=None,
                    colour=None, *, name=None, parent=None, position=None,
                    rotation=None, doc=None):
    """GDML <twistedtubs>: tube segment of opening angle phi, radii at the
    ends endinnerrad..endouterrad, FULL length zlen, twisted by
    twistedangle."""
    _checkPositive(endouterrad=endouterrad, zlen=zlen, phi=phi)
    return _build(
        "GDMLTwistedtubs", "TwistedTubs", material, colour, lunit, aunit,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLTwistedtubs(o, endinnerrad, endouterrad, zlen,
                                        twistedangle, phi, aunit, lunit, m, c))




def makePolycone(zplanes, startphi=0.0, deltaphi=360.0, aunit="deg",
                 lunit="mm", material=None, colour=None, *, name=None,
                 parent=None, position=None, rotation=None, doc=None):
    """GDML <polycone>: zplanes is a list of (rmin, rmax, z), z ascending,
    at least 2 planes."""
    planes = [tuple(float(v) for v in p) for p in zplanes]
    if len(planes) < 2 or any(len(p) != 3 for p in planes):
        raise ValueError("polycone needs >= 2 zplanes of (rmin, rmax, z)")
    return _build(
        "GDMLPolycone", "Polycone", material, colour, lunit, aunit,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLPolycone(o, startphi, deltaphi, aunit, lunit,
                                     m, c),
        children=[("zplane", GDMLzplane, p) for p in planes])


def makePolyhedra(numsides, zplanes, startphi=0.0, deltaphi=360.0,
                  aunit="deg", lunit="mm", material=None, colour=None, *,
                  name=None, parent=None, position=None, rotation=None,
                  doc=None):
    """GDML <polyhedra>: numsides-sided polygonal cross section; zplanes
    list of (rmin, rmax, z), z ascending."""
    planes = [tuple(float(v) for v in p) for p in zplanes]
    if int(numsides) < 3 or len(planes) < 2 \
            or any(len(p) != 3 for p in planes):
        raise ValueError("polyhedra needs numsides >= 3 and >= 2 zplanes "
                         "of (rmin, rmax, z)")
    return _build(
        "GDMLPolyhedra", "Polyhedra", material, colour, lunit, aunit,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLPolyhedra(o, startphi, deltaphi, int(numsides),
                                      aunit, lunit, m, c),
        children=[("zplane", GDMLzplane, p) for p in planes])


def makeGenericPolycone(rzpoints, startphi=0.0, deltaphi=360.0,
                        aunit="deg", lunit="mm", material=None,
                        colour=None, *, name=None, parent=None,
                        position=None, rotation=None, doc=None):
    """GDML <genericPolycone>: closed (r, z) outline revolved about z;
    rzpoints is a list of (r, z), at least 3."""
    pts = [tuple(float(v) for v in p) for p in rzpoints]
    if len(pts) < 3 or any(len(p) != 2 for p in pts):
        raise ValueError("genericPolycone needs >= 3 (r, z) points")
    return _build(
        "GDMLGenericPolycone", "GenericPolycone", material, colour, lunit,
        aunit, name, parent, position, rotation, doc,
        lambda o, m, c: GDMLGenericPolycone(o, startphi, deltaphi, aunit,
                                            lunit, m, c),
        children=[("rzpoint", GDMLrzpoint, p) for p in pts])


def makeGenericPolyhedra(numsides, rzpoints, startphi=0.0, deltaphi=360.0,
                         aunit="deg", lunit="mm", material=None,
                         colour=None, *, name=None, parent=None,
                         position=None, rotation=None, doc=None):
    """GDML <genericPolyhedra>: as makeGenericPolycone with numsides
    flat sides."""
    pts = [tuple(float(v) for v in p) for p in rzpoints]
    if int(numsides) < 3 or len(pts) < 3 or any(len(p) != 2 for p in pts):
        raise ValueError("needs numsides >= 3 and >= 3 (r, z) points")
    return _build(
        "GDMLGenericPolyhedra", "GenericPolyhedra", material, colour,
        lunit, aunit, name, parent, position, rotation, doc,
        lambda o, m, c: GDMLGenericPolyhedra(o, startphi, deltaphi,
                                             int(numsides), aunit, lunit,
                                             m, c),
        children=[("rzpoint", GDMLrzpoint, p) for p in pts])


def makeXtru(vertices, sections, lunit="mm", material=None, colour=None,
             *, name=None, parent=None, position=None, rotation=None,
             doc=None):
    """GDML <xtru>: extrusion of a 2D polygon.
    vertices: list of (x, y), clockwise, at least 3.
    sections: list of zPosition or (zPosition, xOffset, yOffset,
              scalingFactor), z ascending, at least 2.
    Simple prism of length L: makeXtru(poly, [-L/2, L/2])."""
    verts = [tuple(float(v) for v in p) for p in vertices]
    secs = []
    for s in sections:
        if isinstance(s, (int, float)):
            s = (s,)
        s = tuple(float(v) for v in s)
        if not 1 <= len(s) <= 4:
            raise ValueError(f"bad section {s}")
        secs.append(s + (0.0, 0.0, 1.0)[len(s) - 1:])
    if len(verts) < 3 or any(len(v) != 2 for v in verts) or len(secs) < 2:
        raise ValueError("xtru needs >= 3 (x, y) vertices and >= 2 sections")
    children = [("GDML2DVertex", GDML2dVertex, v) for v in verts]
    children += [("GDMLSection", GDMLSection, (i, z, xo, yo, sf))
                 for i, (z, xo, yo, sf) in enumerate(secs)]
    return _build(
        "GDMLXtru", "Xtru", material, colour, lunit, None,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLXtru(o, lunit, m, c),
        children=children)


def makeTetra(v1, v2, v3, v4, lunit="mm", material=None, colour=None, *,
              name=None, parent=None, position=None, rotation=None,
              doc=None):
    """GDML <tet>: tetrahedron from four (x, y, z) vertices."""
    vs = [_vec(v) for v in (v1, v2, v3, v4)]
    return _build(
        "GDMLTetra", "Tetra", material, colour, lunit, None,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLTetra(o, vs[0], vs[1], vs[2], vs[3], lunit,
                                  m, c))


def makeTessellated(vertices, facets, lunit="mm", material=None,
                    colour=None, *, name=None, parent=None, position=None,
                    rotation=None, doc=None):
    """GDML <tessellated>: vertices list of (x, y, z); facets list of
    vertex-index triples or quads, counter-clockwise seen from outside."""
    # Plain (x, y, z) tuples, as importGDML passes: GDMLSampledTessellated
    # puts vertices in a set, and FreeCAD.Vector is not hashable.
    verts = [tuple(float(c) for c in v) for v in vertices]
    if any(len(v) != 3 for v in verts):
        raise ValueError("each vertex must be (x, y, z)")
    faces = [tuple(int(i) for i in f) for f in facets]
    for f in faces:
        if len(f) not in (3, 4) or max(f) >= len(verts) or min(f) < 0:
            raise ValueError(f"bad facet {f}: need 3 or 4 valid indices")
    # Same class and arguments as importGDML.createTessellated (full solid)
    return _build(
        "GDMLTessellated", "Tessellated", material, colour, lunit, None,
        name, parent, position, rotation, doc,
        lambda o, m, c: GDMLSampledTessellated(o, verts, faces, lunit, m,
                                               True, 0, c, flag=False))
