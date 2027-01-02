from __future__ import annotations
# Fri Dec 1 11:59:50 AM PST 2023
# **************************************************************************
# *                                                                        *
# *   Copyright (c) 2017 Keith Sloan <keithsloan52@icloud.com>              *
# *             (c) Dam Lambert 2020                                       *
# *             (c) Munther Hindi 2023                                     *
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
# **************************************************************************

__title__ = "FreeCAD GDML Workbench - GUI Commands"
__author__ = "Keith Sloan"
__url__ = ["http://www.freecadweb.org"]

import re
from typing import Dict

from freecad.gdml.exportGDML import SurfaceManager

# Single "<fraction> <material>" token, shared by the mixture router (inputType)
# and the mixture parser (processMixture) so the two can never drift apart.
# fraction: decimal or scientific notation, must contain at least one digit
#           (so float() never sees an empty string);
# material: element symbol or material name, hyphens allowed (e.g. Al-7075).
QMAT_PATTERN = r'((?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?)\s+([A-Za-z][A-Za-z0-9_\-]*)'

"""
This Script includes the GUI Commands of the GDML module
"""

import os
import FreeCAD, FreeCADGui
import Part
from PySide import QtGui, QtCore
from PySide.QtCore import Qt

from enum import Enum


if FreeCAD.GuiUp:
    try:
        _encoding = QtGui.QApplication.UnicodeUTF8

        def translate(context, text):
            "convenience function for Qt translator"
            return QtGui.QApplication.translate(context, text, None, _encoding)

    except AttributeError:

        def translate(context, text):
            "convenience function for Qt translator"
            return QtGui.QApplication.translate(context, text, None)


class importPrompt(QtGui.QDialog):
    def __init__(self, *args):
        super(importPrompt, self).__init__()
        self.initUI()

    def initUI(self):
        importButton = QtGui.QPushButton("Import")
        importButton.clicked.connect(self.onImport)
        scanButton = QtGui.QPushButton("Scan Vol")
        scanButton.clicked.connect(self.onScan)
        #
        buttonBox = QtGui.QDialogButtonBox()
        buttonBox.setFixedWidth(400)
        # buttonBox = Qt.QDialogButtonBox(QtCore.Qt.Vertical)
        buttonBox.addButton(importButton, QtGui.QDialogButtonBox.ActionRole)
        buttonBox.addButton(scanButton, QtGui.QDialogButtonBox.ActionRole)
        #
        mainLayout = QtGui.QVBoxLayout()
        mainLayout.addWidget(buttonBox)
        self.setLayout(mainLayout)
        # self.setWindowFlag(QtCore.Qt.WindowCloseButtonHint, False)
        # define window xLoc,yLoc,xDim,yDim
        self.setGeometry(650, 650, 0, 50)
        self.setWindowTitle("Choose an Option    ")
        self.setWindowFlags(QtCore.Qt.WindowStaysOnTopHint)
        self.retStatus = 0

    def onImport(self):
        self.retStatus = 1
        self.close()

    def onScan(self):
        self.retStatus = 2
        self.close()


def getSelectedMaterial():
    from .exportGDML import nameFromLabel
    from .GDMLObjects import GDMLmaterial

    list = FreeCADGui.Selection.getSelection()
    if list is not None:
        for obj in list:
            if hasattr(obj, "Proxy"):
                if isinstance(obj.Proxy, GDMLmaterial) is True:
                    return nameFromLabel(obj.Label)

    return getDefaultMaterial()


def getObjectMaterial(obj):
    """The object's own material, else the selected or default one."""
    return getattr(obj, "material", None) or getSelectedMaterial()


def getDefaultMaterial():
    params = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/GDML")
    material = params.GetString("defaultMaterial", "").strip()
    return material if material else 0


def getSelectedPM():
    objPart = None
    material = getSelectedMaterial()
    list = FreeCADGui.Selection.getSelection()
    if list is not None:
        for obj in list:
            if obj.TypeId == "App::Part" and objPart is None:
                objPart = obj

            if objPart is not None:
                break

    if objPart is None:
        # objPart = FreeCAD.ActiveDocument.getObject('worldVOL')
        objPart = getWorldVol()

    return objPart, material


def getParent(obj):
    print(f" Get Parent {obj.Name}")
    if hasattr(obj, "InList"):
        print(f"InList {obj.InList}")
        if len(obj.InList) > 0:
            parent = obj.InList[0]
            return parent
        else:
            return None


def gmshOriginal(obj):
    """The object to mesh: for a Gmsh tessellation, the one it was made from.
    None, with a message, if that has been deleted."""
    if getattr(getattr(obj, "Proxy", None), "Type", "") != "GDMLGmshTessellated":
        return obj
    for original in obj.InList:
        if getattr(original, "tessellated", None) == obj:
            return original
    text = (f"{obj.Label} cannot be meshed again: the object it was made "
            f"from is no longer in the document.")
    FreeCAD.Console.PrintError(text + "\n")
    QtGui.QMessageBox.warning(None, "Gmsh", text)
    return None


def isGroup(obj):
    return (obj.TypeId == "App::Part"
            or obj.isDerivedFrom("App::DocumentObjectGroup"))


def solidsToMesh(selection):
    """The objects to mesh, each once: those selected and, for a volume or a
    group, the solids in it.  In a volume, what is only used by another solid
    (the parts of a boolean) and the box of the world are left out."""
    from .GDMLWorld import findWorldVol, worldSolid

    world = findWorldVol(FreeCAD.ActiveDocument)
    # None in a STEP file: there the first solid is one like the others
    worldBox = worldSolid(world) if world else None
    found = []

    def add(obj):
        if obj is not None and obj not in found:
            found.append(obj)

    def inside(group):
        for obj in group.Group:
            if isGroup(obj):
                inside(obj)
                continue
            if not getattr(getattr(obj, "Shape", None), "Faces", []):
                continue
            if obj == worldBox or any(not isGroup(user) and hasattr(user, "Shape")
                          and getattr(user, "tessellated", None) != obj
                          and getattr(user, "tetrahedra", None) != obj
                          for user in obj.InList):
                continue
            kind = getattr(getattr(obj, "Proxy", None), "Type", "")
            if kind == "GDMLGmshTessellated":
                obj = next((x for x in obj.InList
                            if getattr(x, "tessellated", None) == obj), None)
            elif kind == "GDMLTetrahedron" or (
                    getattr(obj, "exportFlag", True) is False
                    and getattr(obj, "tessellated", None) is None
                    and madeTetrahedra(obj) is None):
                continue
            add(obj)

    for obj in selection:
        kind = getattr(getattr(obj, "Proxy", None), "Type", "")
        if isGroup(obj):
            inside(obj)
        elif kind == "GDMLGmshTessellated":
            add(gmshOriginal(obj))
        elif kind == "GDMLTetrahedron":
            add(tetraOriginal(obj))
        elif getattr(getattr(obj, "Shape", None), "Faces", []):
            add(obj)
        else:
            FreeCAD.Console.PrintWarning(
                f"{obj.Label} is not meshed: it has no faces\n")
    return found


def gmshDefaults(obj):
    """What the Gmsh panel starts with: mesh type, max length, segments per
    circle and accuracy, those of the last time if there was one."""
    from .GmshUtils import SEGMENTS, defaultAccuracy

    box = obj.Shape.BoundBox
    longest = (box.XLength + box.YLength + box.ZLength) / 3
    values = ["Triangular",
              str(int(longest)) if longest >= 1 else f"{longest:.2g}",
              str(SEGMENTS), f"{defaultAccuracy(box):g}"]
    tess = getattr(obj, "tessellated", None) or obj
    if hasattr(tess, "meshType"):
        values[0] = str(tess.meshType)
    # up to 2.2.25 the segments were called a curve length
    for i, *names in ((1, "meshMaxLen"), (2, "meshSegments", "meshCurveLen"),
                      (3, "meshAccuracy")):
        for name in names:
            if hasattr(tess, name):
                value = getattr(tess, name)
                values[i] = f"{getattr(value, 'Value', value):g}"
                break
    return values


def globalOf(obj):
    """The placement of the volume that obj is in, in the document."""
    place = FreeCAD.Placement()
    holder = holderOf(obj)
    while holder is not None:
        if holder.TypeId == "App::Part":
            place = holder.Placement * place
        holder = holderOf(holder)
    return place


def setGmshParms(tess, *parms):
    """Keep what the tessellation was made with: (type, name, text, value).
    It may lack some, if the other Gmsh command made it."""
    for kind, name, text, value in parms:
        if not hasattr(tess, name):
            tess.addProperty(kind, name, "GmshParms", text)
            if name == "meshType":
                tess.meshType = ["Triangular", "Quadrangular"]
        setattr(tess, name, value)


def replaceInExport(obj):
    """Leave obj out of the GDML export: its tessellation replaces it."""
    if not hasattr(obj, "exportFlag"):
        obj.addProperty("App::PropertyBool", "exportFlag", "Base",
                        "Export to GDML")
    obj.exportFlag = False


def ensureMaterials():
    """Load the default materials and the world box if the document has none,
    as after opening a STEP file.  Done first, so that they do not go into a
    volume that is just being made."""
    from .GDMLObjects import buildDefaultGDMLDoc

    if FreeCAD.ActiveDocument.getObject("Materials") is None:
        buildDefaultGDMLDoc(FreeCAD.ActiveDocument)


def holderOf(obj):
    """The volume or group that obj is in, or None."""
    return next((x for x in obj.InList if isGroup(x)), None)


def createPartVol(obj):
    """A new volume for what replaces obj, next to it: LV-<label>."""
    from .importGDML import addSurfList

    # Create Part(GDML Vol) Shared with a number of Features
    LVname = "LV-" + obj.Label
    doc = FreeCAD.ActiveDocument
    parent = holderOf(obj)
    if parent is not None:
        vol = parent.newObject("App::Part", LVname)
    else:
        vol = doc.addObject("App::Part", LVname)
    if hasattr(vol, "Material"):
        print("Hide Material")
        vol.setEditorMode("Material", 2)
    addSurfList(doc, vol)
    return vol


def hasOwnVolume(obj):
    """True if the volume that obj is in is that of obj alone, as in a GDML
    document.  In one from a STEP file a volume holds many solids."""
    vol = holderOf(obj)
    if vol is None or vol.TypeId != "App::Part":
        return False
    replaced = [x for x in (getattr(obj, "tessellated", None),
                            getattr(obj, "tetrahedra", None)) if x]
    daughters = []
    for other in vol.Group:
        if other == obj or other in replaced:
            continue
        target = getattr(other, "LinkedObject", None) or other
        if isGroup(target):
            if any(x in replaced for x in target.Group):
                return False    # it was given a volume before
            daughters.append(other)
        elif (getattr(getattr(other, "Shape", None), "Faces", [])
                and not any(not isGroup(user) and hasattr(user, "Shape")
                            for user in other.InList)):
            return False        # another solid, not just part of a boolean
    if not daughters or hasattr(getattr(obj, "Proxy", None), "Type"):
        return True
    # Is it the solid that holds them, or are they next to each other?
    return any(obj.Shape.isInside(v.Point, 1e-4, False)
               for other in daughters
               for v in Part.getShape(other).Vertexes)


def volumeForMesh(obj):
    """Where the tessellation or the tetrahedra of obj go: (volume, placed).
    The volume of obj if it is its own (placed is False).  Otherwise one next
    to obj, with the placement of obj (placed is True), the same for both
    kinds of mesh. """
    if hasOwnVolume(obj):
        return holderOf(obj), False
    for kind in ("tessellated", "tetrahedra"):
        mesh = getattr(obj, kind, None)
        if mesh is not None and holderOf(mesh) not in (None, holderOf(obj)):
            return holderOf(mesh), True
    vol = createPartVol(obj)
    vol.Placement = obj.Shape.Placement
    return vol, True


def insertPartVol(objPart, LVname, solidName):
    from .importGDML import addSurfList

    doc = FreeCAD.ActiveDocument
    if objPart is None:
        vol = doc.addObject("App::Part", LVname)
    else:
        vol = objPart.newObject("App::Part", LVname)
    if hasattr(vol, "Material"):
        print("Hide Material")
        vol.setEditorMode("Material", 2)

    obj = vol.newObject("Part::FeaturePython", solidName)
    addSurfList(doc, vol)
    return obj


class ColourMapFeature:
    def Activated(self):

        # import sys
        from .GDMLColourMap import resetGDMLColourMap, showGDMLColourMap

        print("Add colour Map")
        resetGDMLColourMap()
        showGDMLColourMap()
        return

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDMLColourMapFeature",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDMLColourMapFeature", "Add Colour Map"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDMLColourMapFeature", "Add Colour Map"
            ),
        }


class GDMLSetSkinSurface(QtGui.QDialog):
    def __init__(self, obj):
        super(GDMLSetSkinSurface, self).__init__()
        self.obj = obj  # the volume (App::Part)
        self.initUI()

    def initUI(self):
        print("initUI")
        self.setGeometry(150, 150, 250, 250)
        self.setWindowTitle("Set Skin Surface")
        self.surfacesCombo = QtGui.QComboBox()
        from .GDMLObjects import getSurfsListFromGroup

        # labels: that is what is exported, and what the volumes list
        names = getSurfsListFromGroup(FreeCAD.ActiveDocument) or []
        self.surfList = [n for n in names if n != "None"] + ["None"]
        self.surfacesCombo.addItems(self.surfList)
        # self.surfacesCombo.currentIndexChanged.connect(self.surfaceChanged)
        self.buttonSet = QtGui.QPushButton(
            translate("GDML", "Set SkinSurface")
        )
        self.buttonSet.clicked.connect(self.onSet)
        layout = QtGui.QVBoxLayout()
        layout.addWidget(self.surfacesCombo)
        layout.addWidget(self.buttonSet)
        self.setLayout(layout)

    def onSet(self):
        surf = self.surfacesCombo.currentText()
        if not hasattr(self.obj, "SkinSurface"):
            self.obj.addProperty(
                "App::PropertyEnumeration",
                "SkinSurface",
                "GDML",
                "SkinSurface",
            )
        # all surfaces there are now: some may be newer than the volume
        self.obj.SkinSurface = self.surfList
        self.obj.SkinSurface = surf
        self.close()

    def surfaceChanged(self, index):
        self.surfacesCombo.blockSignals(True)
        self.surfacesCombo.clear()
        surface = self.surfacesCombo.currentText()
        print(surface)


class SetSkinSurfaceFeature:
    def Activated(self):

        print("Add SetSkinSurface")
        sel = FreeCADGui.Selection.getSelectionEx()
        # print(sel)
        for s in sel:
            # print(s)
            # print(dir(s))
            if hasattr(s.Object, "LinkedObject"):
                obj = s.Object.LinkedObject
            else:
                obj = s.Object
            if obj.TypeId == "App::Part":
                dialog = GDMLSetSkinSurface(obj)
                dialog.exec_()
        return

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_SetSkinSurface",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_SetSkinSurface", "Set Skin Surface"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDML_SetSkinSurface", "Set Skin Surface"
            ),
        }


class GDMLSetSensDet(QtGui.QDialog):
    """One sensitive detector name for all of the volumes vols."""

    def __init__(self, vols):
        super(GDMLSetSensDet, self).__init__()
        self.vols = vols
        self.initUI()

    def initUI(self):
        self.setGeometry(150, 150, 250, 250)
        self.setWindowTitle("Set SensDet")
        names = [v.Label for v in self.vols]
        text = ", ".join(names[:5]) + (", ..." if len(names) > 5 else "")
        if len(names) > 1:
            text = f"{len(names)} volumes: {text}"
        self.volumes = QtGui.QLabel(text)
        self.volumes.setWordWrap(True)
        self.volumes.setToolTip("\n".join(names))
        self.auxvalue = QtGui.QLineEdit()
        now = {getattr(v, "SensDet", "") for v in self.vols}
        if len(now) == 1:
            self.auxvalue.setText(now.pop())
        self.buttonSet = QtGui.QPushButton(translate("GDML", "Set SensDet"))
        self.buttonSet.clicked.connect(self.onSet)
        layout = QtGui.QVBoxLayout()
        layout.addWidget(self.volumes)
        layout.addWidget(self.auxvalue)
        layout.addWidget(self.buttonSet)
        self.setLayout(layout)

    def onSet(self):
        auxvalue = self.auxvalue.text()
        for vol in self.vols:
            if not hasattr(vol, "SensDet"):
                vol.addProperty(
                    "App::PropertyString", "SensDet", "GDML", "SensDet")
            vol.SensDet = auxvalue
        self.close()


class SetSensDetFeature:
    def Activated(self):
        vols = []
        for obj in FreeCADGui.Selection.getSelection():
            # a link stands for its volume
            vol = obj.LinkedObject if obj.TypeId == "App::Link" else obj
            if vol is None or vol.TypeId != "App::Part":
                FreeCAD.Console.PrintWarning(
                    f"Set SensDet: {obj.Label} is not a volume (Part)\n")
            elif vol not in vols:
                vols.append(vol)
        if vols:
            dialog = GDMLSetSensDet(vols)
            dialog.exec_()

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_SetSensDet",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_SetSensDet", "Set SensDet"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDML_SetSensDet", "Set SensDet"
            ),
        }


class noCommonFacePrompt(QtGui.QDialog):
    def __init__(self, *args):
        super(noCommonFacePrompt, self).__init__()
        self.initUI()

    def initUI(self):
        overrideButton = QtGui.QPushButton("Override")
        overrideButton.clicked.connect(self.onOverride)
        cancelButton = QtGui.QPushButton("Cancel")
        cancelButton.clicked.connect(self.onCancel)
        #
        buttonBox = QtGui.QDialogButtonBox()
        buttonBox.setFixedWidth(400)
        # buttonBox = Qt.QDialogButtonBox(QtCore.Qt.Vertical)
        buttonBox.addButton(overrideButton, QtGui.QDialogButtonBox.ActionRole)
        buttonBox.addButton(cancelButton, QtGui.QDialogButtonBox.ActionRole)
        #
        mainLayout = QtGui.QVBoxLayout()
        mainLayout.addWidget(buttonBox)
        self.setLayout(mainLayout)
        # self.setWindowFlag(QtCore.Qt.WindowCloseButtonHint, False)
        # define window         xLoc,yLoc,xDim,yDim
        self.setGeometry(650, 650, 0, 50)
        self.setWindowTitle("No Common Face Found")
        self.setWindowFlags(QtCore.Qt.WindowStaysOnTopHint)
        self.retStatus = 0

    def onOverride(self):
        self.retStatus = 1
        self.close()

    def onCancel(self):
        # self.retStatus = 2
        self.close()


class SetBorderSurfaceFeature:

    NEED = ("Need to select One Surface from \n     <opticals | Surfaces>\n"
            "and two Parts with a common surface")

    def Activated(self):
        from .exportGDML import buildDocTree, SurfaceManager

        print("Add SetBorderSurface")
        sel = FreeCADGui.Selection.getSelectionEx()
        # print(len(sel))
        if len(sel) != 3:
            self.popup(self.NEED)
            return

        # Attempt at fix need to buildDocTree ?
        # buildTree now sets global childObjects
        worldObj = self.getWorldVol()
        if worldObj is None:
            return
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(worldObj)
        buildDocTree(worldObj)

        surfaceObj = None
        partList = []
        for s in sel:
            if hasattr(s, "Object"):
                # print(s.Object)
                obj = s.Object
                # print(obj.TypeId)
                if obj.TypeId == "App::Part":
                    # print('Part Added')
                    partList.append(obj)

                elif obj.TypeId == "App::Link":
                    if obj.LinkedObject.TypeId == "App::Part":
                        # print('Linked Part Added')
                        partList.append(obj)

                elif obj.TypeId == "App::DocumentObjectGroupPython":
                    # print(dir(obj))
                    if hasattr(obj, "InList"):
                        # print(obj.InList)
                        parent = obj.InList[0]
                        # print(parent.Name)
                        if parent.Name == "Surfaces":
                            surfaceObj = obj

        doc = FreeCAD.ActiveDocument
        if surfaceObj is None or len(partList) != 2:
            self.popup(self.NEED)
            return
        print("Action set Border Surface")
        #            commonFaceFlag, commonFaces = self.checkCommonFace(partList)
        dict1, dict2 = (
            SurfaceManager.getSubVols(
                p, SurfaceManager.globalPlacement(p))
            for p in partList)
        commonFaceFlag = any(
            SurfaceManager.checkFaces(pair1, pair2)
            for list1 in dict1.values() for pair1 in list1
            for list2 in dict2.values() for pair2 in list2)
        if commonFaceFlag is True:
            self.SetBorderSurface(
                doc, surfaceObj, partList, commonFaceFlag
            )

        else:
            print("No Valid common Face")
            dialog = noCommonFacePrompt()
            dialog.exec_()
            if dialog.retStatus == 1:
                self.SetBorderSurface(doc, surfaceObj, partList, False)

        return

    def getWorldVol(self):
        for obj in FreeCAD.ActiveDocument.RootObjects:
            if obj.TypeId == "App::Part":
                return obj

    def popup(self, msg):
        from PySide import QtWidgets
        msg_box = QtWidgets.QMessageBox()
        msg_box.setIcon(QtWidgets.QMessageBox.Information)
        msg_box.setText(msg)
        msg_box.setWindowTitle("Information")
        msg_box.setStandardButtons(QtWidgets.QMessageBox.Ok)
        msg_box.exec_()


    def SetBorderSurface(self, doc, surfaceObj, partList, commonFaceFlg):
        from .GDMLObjects import GDMLbordersurface

        print("Action set Border Surface")
        print(f"Generate Name from {surfaceObj.Name}")
        surfaceName = self.SurfaceName(doc, surfaceObj.Name)
        print(f"Surface Name {surfaceName}")
        obj = doc.addObject("App::FeaturePython", surfaceName)
        GDMLbordersurface(
            obj,
            surfaceName,
            surfaceObj.Label,  # the name it is exported with
            partList[0],
            partList[1],
            commonFaceFlg,
        )

    def SurfaceName(self, doc, name):
        index = 1
        while doc.getObject(name + str(index)) is not None:
            index += 1
        return name + str(index)

    def checkCommonFace(self, partList):
        print("Check Common Face")
        shape0 = self.adjustShape(partList[0])
        shape1 = self.adjustShape(partList[1])
        return self.commonFace(shape0, shape1)

    def commonFace(self, shape0, shape1):
        print(f"Common Face : {len(shape0.Faces)} : {len(shape1.Faces)}")
        tolerence = 1e-7
        commonList = []
        for i, face0 in enumerate(shape0.Faces):
            for j, face1 in enumerate(shape1.Faces):
                comShape = face0.common(face1, tolerence)
                if len(comShape.Faces) > 0:
                    # Append Tuple
                    commonList.append((i, j))
                    print(f"Common Face shape0 {i} shape1 {j}")
        num = len(commonList)
        print(f"{num} common Faces")
        if num > 0:
            return True, commonList
        else:
            return False, None

    def getGDMLObject(self, list):
        # need to make more robust check types etc
        if len(list) > 1:
            return list[1]
        else:
            return list[0]

    def adjustShape(self, part):
        # print("Adjust Shape")
        # print(part.Name)
        # print(part.OutList)
        # print(f'Placement {part.Placement.Base}')
        # Use Matrix rather than Placement in case rotated
        # placement = part.Placement.Base
        matrix = part.Placement.toMatrix()
        if hasattr(part, "LinkedObject"):
            # print(f'Linked Object {part.LinkedObject}')
            part = part.getLinkedObject()
            # print(part.Name)
            # print(part.OutList)
            # print(f'Linked Placement {part.Placement.Base}')
        obj = self.getGDMLObject(part.OutList)
        obj.recompute()
        # Shape is immutable so have to copy
        # Realthunder recommends avoid deep copy
        shape = Part.Shape(obj.Shape)
        # print(f'Shape Valid {shape.isValid()}')
        # print(dir(shape))
        # Use saved Matrix in case of linked Object
        return shape.transformGeometry(matrix)

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_SetBorderSurface",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_SetBorderSurface", "Set Border Surface"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDML_SetBorderSurface", "Set Border Surface"
            ),
        }


class AddMaterial(QtGui.QDialog):

    def __init__(self):
        super(AddMaterial, self).__init__()
        self.initUI()
        self.exportGeant4Materials = False
        self.cursorPosition = 0  # for log messages QTextEdit

    def initUI(self):
        print("initUI")
        self.setGeometry(150, 150, 500, 600)
        self.setWindowTitle("Add New Material")
        self.setMouseTracking(True)  # not sure this is needed

        nameLabel = QtGui.QLabel(translate("GDML", "Material Name: "))
        self.materialName = QtGui.QLineEdit()
        self.materialName.setFixedWidth(200)
        self.materialName.setPlaceholderText(translate("GDML", "Type material name"))
        densityLabel = QtGui.QLabel(translate("GDML", "Material density: "))
        self.density = QtGui.QLineEdit()
        self.density.setFixedWidth(200)
        self.density.setPlaceholderText(translate("GDML", "Enter density and unit"))

        formulaLabel = QtGui.QLabel(translate("GDML", "Formula/Mixture: "))
        self.formulaEdit = QtGui.QLineEdit()
        self.formulaEdit.setPlaceholderText(translate("GDML", "Enter formula or mixture"))
        self.formulaEdit.setFixedWidth(400)

        helpText = QtGui.QTextEdit()
        helpText.setPlainText(translate("GDML",
                                        "Define a material by\n" +
                                        "1. A chemical formula, for example H2O or (CH3)2(C8H8)5\n" +
                                        "2. A mixture of predefined materials, or elements e.g. \n" +
                                        "       0.5 G4_DNA_A + 0.5 G4_DNA_B\n ") +
                                        "    or 0.89 Cu + 0.09 Zn + 0.02 Pb \n" +
                                        "3. A single Isotope, e.g. 13C\n"
                                        "4. An element (a mixture of isotopes), e.g.\n" +
                                        "       0.25 235U + 0.75 238U\n" +
                                        "   In cases 3 and 4 material with that element will be created.")
        helpText.setReadOnly(True)
        helpText.setFixedWidth(400)
        self.resultLog = QtGui.QTextEdit()
        self.resultLog.setFixedWidth(400)
        self.resultLog.setReadOnly(True)


        self.buttonAdd = QtGui.QPushButton(translate("GDML", "Add"))
        self.buttonAdd.clicked.connect(self.onAdd)

        self.buttonClear = QtGui.QPushButton(translate("GDML", "Clear"))
        self.buttonClear.clicked.connect(self.onClear)

        self.buttonClose = QtGui.QPushButton(translate("GDML", "Done"))
        self.buttonClose.clicked.connect(self.onClose)

        mainLayout = QtGui.QGridLayout()

        row = 0
        mainLayout.addWidget(nameLabel, row, 0, alignment=Qt.AlignRight)
        mainLayout.addWidget(self.materialName, row, 1, alignment=Qt.AlignLeft)

        row += 1
        mainLayout.addWidget(densityLabel, row, 0, alignment=Qt.AlignRight)
        mainLayout.addWidget(self.density, row, 1, alignment=Qt.AlignLeft)

        row += 1
        mainLayout.addWidget(formulaLabel, row, 0, alignment=Qt.AlignRight)
        mainLayout.addWidget(self.formulaEdit, row, 1, alignment=Qt.AlignLeft)

        row += 1
        mainLayout.addWidget(helpText, row, 1, 4, 2, alignment=Qt.AlignLeft)

        row += 4

        mainLayout.addWidget(self.resultLog, row, 1, 2, 2, alignment=Qt.AlignLeft)
        row += 2

        hbox = QtGui.QHBoxLayout()
        hbox.addWidget(self.buttonAdd)
        hbox.insertSpacing(1, 20)
        hbox.addWidget(self.buttonClear)
        hbox.insertSpacing(3, 20)
        hbox.addWidget(self.buttonClose)

        mainLayout.addItem(hbox, row, 0, 1, 2, Qt.AlignCenter)

        self.setLayout(mainLayout)

        self.show()

    def onClear(self):
        self.materialName.setText("")
        self.density.setText("")
        self.formulaEdit.setText("")

    def inputType(self, inputStr: str) -> str:
        import re
        ''' Get type of formulat user entered: 4 possibilities:
        1. formula: H2(SO4)2 -> "formula'
        2. mixtures: 0.1 Water +0.3 Steel -> 'mixture'
        3. Element: 0.9 235U + 0.1 238U
        4. Single Isotope: 14C
        5. None of the above -> 'error'
        '''

        # Regular expression to find elements and their counts
        formulaPattern = r'^([A-Z][a-z]?)(\d*)|(\()|(\))(\d*)$'

        qmat = QMAT_PATTERN  # quantified material - shared with processMixture
        mixture = r'^' + qmat + r'\s+[+]?\s+' + qmat + r'(?:' + r'\s+[+]?\s+' + qmat + r')*' + r'$'
        self.mixturePattern = mixture

        # capturing group of Isotope: 1-3 digits followed by Capital letter followed by 0 or one small letters
        iso = r'(\d{1,3})([A-Z][a-z]?)'
        self.isotopePattern = r'^' + iso + r'$'

        qiso = r'(\d*\.?\d*(?:[Ee][+-]?\d{1,2})*)\s+' + iso
        element = r'^' + qiso + r'(?:\s+[+]\s+' + qiso + r')*$'

        self.elementPattern = element

        if re.match(formulaPattern, inputStr):
            return 'formula'
        elif re.match(self.mixturePattern, inputStr):
            return 'mixture'
        elif re.match(self.elementPattern, inputStr):
            return 'element'
        elif re.match(self.isotopePattern, inputStr):
            return 'isotope'
        else:
            return 'error'

    def onAdd(self):
        from .formula_parser import parse_chemical_formula

        formula = self.formulaEdit.text().strip()
        expressionType = self.inputType(formula)
        self.logWarning(f"Expression type: {expressionType}")

        if expressionType == 'formula':
            self.processFormula(formula)
        elif expressionType == 'mixture':
            self.processMixture(formula)
        elif expressionType == 'element':
            self.processElement(formula)
        elif expressionType == 'isotope':
            formula = '1.0 ' + formula
            self.processElement(formula)
        elif expressionType == 'error':
            self.logErr(f" illegal expression: {formula}")

        if self.exportGeant4Materials:
            params = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/GDML")
            params.SetBool('exportG4Materials', True)

        return

    def processFormula(self, expr: str):
        from .formula_parser import parse_chemical_formula
        try:
            result = parse_chemical_formula(expr)
            self.logMsg(str(result))
            self.addFormulaMaterial(result)
        except Exception as e:
            self.logErr(str(e))

    def checkGDMLDoc(self) -> bool:
        if not hasattr(FreeCAD.ActiveDocument, "Materials"):
            self.logErr("No Materials Group found. Is this a GDML Document?")
            return False

        matGrp = FreeCAD.ActiveDocument.Materials
        if not hasattr(matGrp, "Group"):
            self.logErr("Materials is empty. Is this a GDML Document?")
            return False

        materialsGrp = matGrp.Group
        Geant4grp = None
        for grp in materialsGrp:
            if grp.Label == "Geant4":
                Geant4grp = grp
                break

        if Geant4grp is None:
            self.logErr("Geant4 not in Materials Group. Is this a GDML Document?")
            return False

        return True

    def processMixture(self, expr: str):
        from .GDMLObjects import (
            GDMLmaterial,
            GDMLfraction,
            GDMLcomposite,
            MaterialsList,
            markMaterialsListDirty,
        )
        from .importGDML import newGroupPython
        from .formula_parser import recognized_elements

        if not self.checkGDMLDoc():
            return

        mixtureDict = {}

        # Parse every fraction/material pair independently, using the same token
        # pattern the router used to classify this string as a mixture, so any
        # input the router accepts is parsed identically here (hyphenated names
        # and scientific-notation fractions included).
        pairs = re.findall(QMAT_PATTERN, expr)
        if not pairs:
            self.logErr(f"Could not parse any fraction/material pairs from:\n{expr}")
            return

        for frac, material in pairs:
            mixtureDict[material] = float(frac)

        # step 1: verify that all materials already exist
        exportGeant4Materials = False
        for mat in dict(mixtureDict):  # parse a copy, since we may need to change the material name
            if len(FreeCAD.ActiveDocument.getObjectsByLabel(mat)) == 0:
                # Maybe an element symbol is being used, check that
                if mat in recognized_elements:
                    mixtureDict[mat+"_element"] = mixtureDict[mat]
                    del mixtureDict[mat]  # delete the entry in terms of just the element symbol
                    exportGeant4Materials = True
                else:
                    self.logErr(f"material {mat} does not exist.\nPlease create it first.")
                    return

        materials = FreeCAD.ActiveDocument.Materials
        matGrp = FreeCAD.ActiveDocument.Materials
        matName = self.materialName.text().strip()

        # Check if the material name already exists
        if len(FreeCAD.ActiveDocument.getObjectsByLabel(matName)) > 0:
            self.logErr(f"New material name {matName} already exists.")
            self.logErr(f"FreeCAD will modify the name. You probably don't want that.")
            self.logErr(f"Please delete the existing name, or choose a different one.")
            return

        MaterialsList.append(matName)
        markMaterialsListDirty()
        materialObj = newGroupPython(matGrp, matName)
        GDMLmaterial(materialObj, matName)

        self.setDensity(materialObj)

        # nromalize fractions to unity
        ftot = 0
        for mat in mixtureDict:
            f = float(mixtureDict[mat])
            ftot += f

        if ftot != 1.0:
            self.logWarning(f"Sum of fractions ({ftot:.4f}) is not 1.0")
            self.logWarning("Renormalizing to add to 1.0")

        for mat in mixtureDict:
            f = float(mixtureDict[mat]) / ftot
            fractionObj = newGroupPython(materialObj, mat)
            GDMLfraction(fractionObj, mat, f)
            # problems with changing labels if more than one
            fractionObj.Label = mat + " : " + "{0:0.3f}".format(f)

        self.exportGeant4Materials |= exportGeant4Materials

    def processElement(self, expr: str):
        from .GDMLObjects import (
            GDMLelement,
            GDMLfraction,
            GDMLmaterial,
            MaterialsList,
            markMaterialsListDirty)

        from .importGDML import newGroupPython
        from .formula_parser import recognized_elements

        if not self.checkGDMLDoc():
            return

        match = re.match(self.elementPattern, expr)
        groups = match.groups()

        mixtureDict = {}
        fTot = 0
        i = 0  # 0 means the item is a fraction, 1 means the item is Isotope name
        for s in groups:
            if s is None:
                continue
            if i == 0:
                frac = float(s)
                i = 1
                continue
            if i == 1:
                N = int(s)
                i = 2
                continue
            if i == 2:
                symbol = s
                #  change Isotope to isotope name, e.q. 235U to U235
                isotopeName = s + str(N)
                mixtureDict[isotopeName] = frac
                fTot += frac
                i = 0

        # step 1: verify that all Isotopes already exist
        zSet = set()
        missingIsotopes = []
        for isotope in dict(mixtureDict):  # parse a copy, since we may need to change the material name
            if len(FreeCAD.ActiveDocument.getObjectsByLabel(isotope)) == 0:
                self.logWarning(f"Isotope {isotope} does not exist.\nWill read from NIST_Isotopes file.")
                missingIsotopes.append(isotope)

        if len(missingIsotopes) > 0:
            self.readIsotopes(missingIsotopes)

        # just check again that the requested isotopes have been read
        for isotope in dict(mixtureDict):  # parse a copy, since we may need to change the material name
            if len(FreeCAD.ActiveDocument.getObjectsByLabel(isotope)) == 0:
                self.logErr(f"Isotope {isotope} does not exist.\nMaterial not added.")
                return
            # the name should not only exist, but it should be an isotope
            obj = FreeCAD.ActiveDocument.getObjectsByLabel(isotope)[0]
            if not (hasattr(obj, 'N') and hasattr(obj, 'Z')):
                self.logErr(f"Isotope {isotope} does not exist.\nPlease check the name or create it.")
                return
            Z = obj.Z
            zSet.add(Z)

        # all isotopes must have the same Z
        if len(zSet) > 1:
            self.logErr(f"All isotopes must be of same element. Found {len(zSet)} different element")
            return

        elementsGrp = FreeCAD.ActiveDocument.Elements
        elementName = self.materialName.text().strip()

        # Check if the element name already exists
        if len(FreeCAD.ActiveDocument.getObjectsByLabel(elementName)) > 0:
            self.logErr(f"New element name {elementName} already exists.")
            self.logErr(f"FreeCAD will modify the name. You probably don't want that.")
            self.logErr(f"Please delete the existing name, or choose a different one.")
            return

        # if a density is given, then create a material from the element
        # give the material name, the element name
        # and make the element name materialName + '_element'
        dstr = self.density.text()
        if dstr != '':
            matGrp = FreeCAD.ActiveDocument.Materials
            matName = elementName
            elementName = matName+'_element'
            MaterialsList.append(matName)
            markMaterialsListDirty()
            materialObj = newGroupPython(matGrp, matName)
            GDMLmaterial(materialObj, matName)
            fractionObj = newGroupPython(materialObj, elementName)
            GDMLfraction(fractionObj, elementName, 1)
            # problems with changing labels if more than one
            fractionObj.Label = elementName + " : " + "1"

            self.setDensity(materialObj)
            self.logWarning(f"\nAdded an element {elementName} to the list,")
            self.logWarning(f"and created a material {matName} from the element")

        elementObj = newGroupPython(elementsGrp, elementName)
        GDMLelement(elementObj, elementName)
        for isotope in mixtureDict:
            frac = mixtureDict[isotope]/fTot
            fracObj = newGroupPython(elementObj, isotope)
            GDMLfraction(fracObj, isotope, frac)
            fracObj.Label = isotope + " : " + "{0:0.3f}".format(frac)

        self.exportGeant4Materials |= True

    def onClose(self):
        self.hide()

    def logColor(self, color: QtGui.QColor, startPos: int, endPos: int) -> None:
        cursor = self.resultLog.textCursor()
        cursor.setPosition(startPos)
        cursor.setPosition(endPos, QtGui.QTextCursor.KeepAnchor)
        format = QtGui.QTextCharFormat()
        format.setForeground(color)
        cursor.mergeCharFormat(format)

    def logErr(self, msg) -> None:
        self.logMsg(msg, color=QtGui.QColor("red"))

    def logWarning(self, msg) -> None:
        self.logMsg(msg, color=QtGui.QColor("orange"))

    def logMsg(self, msg, color=QtGui.QColor("green")) -> None:
        #  current_text = self.resultLog.toPlainText()
        # updated_text = current_text + "\n" + msg
        # self.resultLog.setPlainText(updated_text)
        self.resultLog.insertPlainText('\n')
        self.resultLog.insertPlainText(msg)
        p0 = self.cursorPosition
        p1 = p0 + len(msg) + 1
        self.logColor(color, p0, p1)
        self.cursorPosition = p1

    def setDensity(self, matObj):
        # get density
        dstr = self.density.text()
        dstrwords = dstr.strip().split()
        if len(dstrwords) < 2:
            self.logWarning("Density unit not given.\n Will default to g/cm3")
            dunit = 'g/cm3'
        else:
            dunit = dstrwords[1]
            self.validateDensityUnits(dunit)
        D = float(dstrwords[0])

        matObj.addProperty("App::PropertyFloat", "Dvalue", "GDMLmaterial", "value").Dvalue = D
        matObj.addProperty("App::PropertyString", "Dunit", "GDMLmaterial", "Dunit").Dunit = dunit

    def validateDensityUnits(self, dstr: str) -> None:
        massUnits = ["kg", "g", "mg"]
        volumeUnits = ["mm3", "cm3", "m3"]
        dstrWords = dstr.strip().split('/')
        mass = dstrWords[0]
        volume = dstrWords[1]
        if mass not in massUnits:
            self.logWarning(f"density mass not in accepted units: {str(massUnits)}")
        if volume not in volumeUnits:
            self.logWarning(f"density volume not in accepted units: {str(volumeUnits)}")

    #def addFormulaMaterial(self, compositionDict: dict[str, int]):
    def addFormulaMaterial(self, compositionDict):
        from .GDMLObjects import (
            GDMLmaterial,
            GDMLfraction,
            GDMLcomposite,
            MaterialsList,
            markMaterialsListDirty,
        )
        from .importGDML import newGroupPython

        if not self.checkGDMLDoc():
            return

        matGrp = FreeCAD.ActiveDocument.Materials
        matName = self.materialName.text()

        MaterialsList.append(matName)
        markMaterialsListDirty()
        materialObj = newGroupPython(matGrp, matName)
        GDMLmaterial(materialObj, matName)
        formula = self.formulaEdit.text()
        materialObj.addProperty("App::PropertyString", "formula", matName).formula = formula

        self.setDensity(materialObj)

        for elem in compositionDict:
            # use geant4 elements
            ref = elem+"_element"
            n = int(compositionDict[elem])
            compObj = newGroupPython(materialObj, ref)
            GDMLcomposite(compObj, "comp", n, ref)
            compObj.Label = ref + " : " + str(n)

    def readIsotopes(self, iotopeList):
        from .importGDML import (
            processIsotopes,
            joinDir,
            setupEtree)

        doc = FreeCAD.ActiveDocument
        filename = joinDir("Resources/NIST_Isotopes.xml")
        etree, root = setupEtree(filename)
        mats_xml = root.find("materials")
        isotopesGrp = FreeCAD.ActiveDocument.Isotopes
        processIsotopes(isotopesGrp, mats_xml, isotopelist=iotopeList)


# Children of a logical volume (App::Part) that never carry a material:
# child volumes / physvols have their own, the rest are not solids.
_NO_MATERIAL_TYPES = {
    "App::Origin",
    "App::Part",
    "App::Link",
    "App::DocumentObjectGroup",
    "Sketcher::SketchObject",
}


def _materialHolder(obj):
    # The object whose 'material' the exporter reads for obj.
    # Mirrors exportGDML.getMaterial: own property, else boolean Base,
    # else Objects[0], else obj itself (the property gets added to it).
    for _ in range(50):  # guard against link cycles
        if hasattr(obj, "material"):
            return obj
        if hasattr(obj, "Tool") or hasattr(obj, "Base"):
            nxt = getattr(obj, "Base", None)
        elif getattr(obj, "Objects", None):
            nxt = obj.Objects[0]
        else:
            return obj
        if not isinstance(nxt, FreeCAD.DocumentObject):
            return obj
        obj = nxt
    return obj


def _volumeSolids(part):
    # Top-level shapes directly in a logical volume - the same children
    # exportGDML.buildDocTree() walks (claimChildren, else Group).
    kids = []
    vo = getattr(part, "ViewObject", None)
    if vo is not None:
        try:
            kids = vo.claimChildren() or []
        except Exception:
            kids = []
    if not kids:
        # No GUI: Group holds boolean Base/Tool too - keep only the roots,
        # as claimChildren() does
        group = getattr(part, "Group", []) or []
        inner = {o for g in group for o in g.OutList}
        kids = [g for g in group if g not in inner]
    return [
        k
        for k in kids
        if k is not None
        and k.TypeId not in _NO_MATERIAL_TYPES
        and (hasattr(k, "Shape") or hasattr(k, "Mesh"))
    ]


def _resolveMaterialTargets(objs):
    # Issue #182: a GDML logical volume (App::Part) has no material of its
    # own - its <volume> takes <materialref> from its solid.  App::Part also
    # answers hasattr(obj, "Shape") (FreeCAD's Part.getShape hook), so Set
    # Material used to add a 'material' property to the LV that the
    # exporter never reads.  Redirect volumes to their solid(s).
    # Returns (targets, volumes): objects to set, App::Parts resolved.
    targets = []
    volumes = []
    for obj in objs:
        if obj.TypeId == "App::Link":
            linked = obj.getLinkedObject(True)
            if linked is not None and linked.TypeId == "App::Part":
                obj = linked
        if obj.TypeId == "App::Part":
            if obj not in volumes:
                volumes.append(obj)
            found = [_materialHolder(s) for s in _volumeSolids(obj)]
        else:
            found = [obj]
        for t in found:
            if t not in targets:
                targets.append(t)
    return targets, volumes


class GDMLSetMaterial(QtGui.QDialog):
    def __init__(self, selList):
        super(GDMLSetMaterial, self).__init__()
        self.SelList = selList
        self.Targets, self.Volumes = _resolveMaterialTargets(
            [s.Object for s in selList]
        )
        self.initUI()


    def initUI(self):
        from .GDMLMaterials import GDMLMaterial, newGetGroupedMaterials

        print("initUI")
        self.setGeometry(150, 150, 250, 250)
        self.setWindowTitle("Set GDML Material")
        self.setMouseTracking(True)
        self.buttonSet = QtGui.QPushButton(translate("GDML", "Set Material"))
        self.buttonSet.clicked.connect(self.onSet)
        self.groupedMaterials = (
            newGetGroupedMaterials()
        )  # this build, then returns all materials
        self.groupsCombo = QtGui.QComboBox()
        groups = [group for group in self.groupedMaterials]
        self.groupsCombo.addItems(groups)
        self.groupsCombo.currentIndexChanged.connect(self.groupChanged)
        self.materialComboBox = QtGui.QComboBox()
        self.materialComboBox.addItems(self.groupedMaterials[groups[0]])
        self.matList = []
        for group in self.groupedMaterials:
            print(group)
            self.matList += self.groupedMaterials[group]
        # print(len(self.matList))
        self.completer = QtGui.QCompleter(self.matList, self)
        self.completer.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
        self.materialComboBox.setEditable(True)
        self.materialComboBox.setCompleter(self.completer)
        #self.materialComboBox.setEditable(True)
        self.materialComboBox.currentTextChanged.connect(self.materialChanged)
        self.lineedit = QtGui.QLineEdit()
        self.lineedit.setCompleter(self.completer)
        self.completer.activated.connect(self.completionActivated)
        # self.materialComboBox.setEditable(False)
        combosLayout = QtGui.QHBoxLayout()
        combosLayout.addWidget(self.groupsCombo)
        combosLayout.addWidget(self.materialComboBox)
        mainLayout = QtGui.QVBoxLayout()
        mainLayout.addWidget(self.lineedit)
        mainLayout.addItem(combosLayout)
        mainLayout.addWidget(self.buttonSet)
        self.setLayout(mainLayout)
        # Pre-fill from the object that will actually be changed
        # (for a logical volume that is its solid, not the App::Part)
        obj = self.Targets[0] if self.Targets else self.SelList[0].Object
        if hasattr(obj, "material"):
            mat = obj.material
            self.lineedit.setText(mat)
            self.setMaterial(mat)
        self.show()

    def setMaterial(self, text):
        from .GDMLObjects import GroupedMaterials

        for i, group in enumerate(GroupedMaterials):
            if text in GroupedMaterials[group]:
                self.groupsCombo.blockSignals(True)
                self.groupsCombo.setCurrentIndex(i)
                self.groupsCombo.blockSignals(False)
                self.groupChanged(i)
                self.materialComboBox.blockSignals(True)
                self.materialComboBox.setCurrentText(text)
                self.materialComboBox.blockSignals(False)
                # groupChanged() put the group's FIRST material in the line
                # edit (e.g. G4_H) - restore the one actually chosen, else
                # pressing Set applies the wrong material.
                self.lineedit.setText(text)

    def completionActivated(self, text):
        self.setMaterial(text)

    def groupChanged(self, index):
        print("Group Changed")
        from .GDMLObjects import GroupedMaterials

        print(self.materialComboBox.currentText())
        self.materialComboBox.blockSignals(True)
        self.materialComboBox.clear()
        group = self.groupsCombo.currentText()
        self.materialComboBox.addItems(GroupedMaterials[group])
        print(self.materialComboBox.currentText())
        self.lineedit.setText(self.materialComboBox.currentText())
        self.materialComboBox.blockSignals(False)

    def materialChanged(self, text):
        self.lineedit.setText(text)

    def onSet(self):
        # mat = self.materialComboBox.currentText()
        mat = self.lineedit.text()
        if mat not in self.matList:
            print(f"Material {mat} not defined")
            return

        print(f"Set Material {mat}")
        doc = FreeCAD.ActiveDocument
        doc.openTransaction("Set Material")
        try:
            for obj in self.Targets:
                self.setObjMaterial(obj, mat)
            # Drop the dead 'material' an earlier Set Material added to a
            # logical volume (#182): export ignores it, so it only misleads.
            # App::Part's own 'Material' (capital M) is a different property.
            for vol in self.Volumes:
                if "material" in vol.PropertiesList:
                    vol.removeProperty("material")
                    print(f"Removed unused 'material' from {vol.Label}")
        finally:
            doc.commitTransaction()

    def setObjMaterial(self, obj, mat):
        if hasattr(obj, "material"):
            #  May have an invalid enumeration from previous versions
            try:
                obj.material = self.matList
                obj.material = mat

            except ValueError:
                print(f"Value Error {mat} for {obj.Label}")
                return

        else:
            obj.addProperty(
                "App::PropertyEnumeration", "material", "GDML", "Material"
            )
            obj.material = self.matList
            obj.material = self.matList.index(mat)
        print(f"  {obj.Label} : {mat}")


class GDMLScale(QtGui.QDialog):
    def __init__(self, selList):
        super(GDMLScale, self).__init__()
        self.SelList = selList
        self.initialState = {}
        self.saveState()
        self.setupUi()
        self.xScale.valueChanged.connect(self.scaleChanged)
        self.yScale.valueChanged.connect(self.scaleChanged)
        self.zScale.valueChanged.connect(self.scaleChanged)
        self.scaleButton.clicked.connect(self.onSet)
        self.cancelButton.clicked.connect(self.onCancel)
        self.initUI()

    def initUI(self):
        self.setWindowFlags(QtCore.Qt.WindowStaysOnTopHint)
        self.setMouseTracking(True)
        self.show()

    def setupUi(self):
        self.setGeometry(150, 150, 400, 250)
        self.checkBox = QtGui.QCheckBox(self)
        self.checkBox.setGeometry(QtCore.QRect(40, 160, 141, 22))
        self.checkBox.setObjectName("checkBox")
        self.verticalLayoutWidget = QtGui.QWidget(self)
        self.verticalLayoutWidget.setGeometry(QtCore.QRect(40, 20, 341, 116))
        self.verticalLayout = QtGui.QVBoxLayout(self.verticalLayoutWidget)
        self.verticalLayout.setContentsMargins(0, 0, 0, 0)
        self.horizontalLayout = QtGui.QHBoxLayout()
        self.xlabel = QtGui.QLabel(self.verticalLayoutWidget)
        self.horizontalLayout.addWidget(self.xlabel)
        self.xScale = QtGui.QDoubleSpinBox(self.verticalLayoutWidget)
        self.xScale.setMinimum(0.01)
        self.xScale.setMaximum(100.0)
        self.xScale.setProperty("value", 1.0)
        self.horizontalLayout.addWidget(self.xScale)
        self.verticalLayout.addLayout(self.horizontalLayout)
        self.horizontalLayout_3 = QtGui.QHBoxLayout()
        self.yLabel = QtGui.QLabel(self.verticalLayoutWidget)
        self.horizontalLayout_3.addWidget(self.yLabel)
        self.yScale = QtGui.QDoubleSpinBox(self.verticalLayoutWidget)
        self.yScale.setMinimum(0.01)
        self.yScale.setMaximum(100.0)
        self.yScale.setProperty("value", 1.0)
        self.horizontalLayout_3.addWidget(self.yScale)
        self.verticalLayout.addLayout(self.horizontalLayout_3)
        self.horizontalLayout_4 = QtGui.QHBoxLayout()
        self.zLabel = QtGui.QLabel(self.verticalLayoutWidget)
        self.horizontalLayout_4.addWidget(self.zLabel)
        self.zScale = QtGui.QDoubleSpinBox(self.verticalLayoutWidget)
        self.zScale.setMinimum(0.01)
        self.zScale.setMaximum(100.0)
        self.zScale.setProperty("value", 1.0)
        self.horizontalLayout_4.addWidget(self.zScale)
        self.verticalLayout.addLayout(self.horizontalLayout_4)
        self.scaleButton = QtGui.QPushButton(self)
        self.scaleButton.setGeometry(QtCore.QRect(90, 210, 88, 34))
        self.cancelButton = QtGui.QPushButton(self)
        self.cancelButton.setGeometry(QtCore.QRect(200, 210, 88, 34))

        self.retranslateUi()
        QtCore.QMetaObject.connectSlotsByName(self)

    def retranslateUi(self):
        _translate = QtCore.QCoreApplication.translate
        self.setWindowTitle(_translate("GDMLScale", "Scale GDML solids"))
        self.checkBox.setText(_translate("GDMLScale", "Uniform scaling"))
        self.xlabel.setText(_translate("GDMLScale", "X factor"))
        self.yLabel.setText(_translate("GDMLScale", "Y factor"))
        self.zLabel.setText(_translate("GDMLScale", "Z factor"))
        self.xScale.setToolTip(
            _translate("GDMLScale", "Scaling factor (0.01 to 100)")
        )
        self.yScale.setToolTip(
            _translate("GDMLScale", "Scaling factor (0.01 to 100)")
        )
        self.zScale.setToolTip(
            _translate("GDMLScale", "Scaling factor (0.01 to 100)")
        )
        self.scaleButton.setText(_translate("GDMLScale", "OK"))
        self.cancelButton.setText(_translate("GDMLScale", "Cancel"))

    def scaleChanged(self, value):
        self.xScale.blockSignals(True)
        self.yScale.blockSignals(True)
        self.zScale.blockSignals(True)
        if self.checkBox.isChecked():
            self.xScale.setValue(value)
            self.yScale.setValue(value)
            self.zScale.setValue(value)
        self.setScales()

        self.xScale.blockSignals(False)
        self.yScale.blockSignals(False)
        self.zScale.blockSignals(False)

    def setScales(self):
        from .GDMLObjects import GDMLsolid

        scale = FreeCAD.Vector(
            self.xScale.value(), self.yScale.value(), self.zScale.value()
        )
        print(f"Set scale {scale}")
        errShown = False
        for sel in self.SelList:
            obj = sel.Object
            if hasattr(obj, "Proxy") and isinstance(obj.Proxy, GDMLsolid):
                if hasattr(obj, "scale"):
                    obj.scale = scale
                else:
                    obj.addProperty(
                        "App::PropertyVector", "scale", "Base", "scale"
                    ).scale = scale
                    obj.recompute()
            else:
                if not errShown:
                    QtGui.QMessageBox.critical(
                        None,
                        "Not a GDML solid",
                        f"{obj.Label} is not a GDML Solid.\nUse Draft scale instead",
                    )
                    errShown = True

    def onSet(self):
        self.setScales()
        self.accept()
        return

    def onCancel(self):
        # should undo any scaling we have set here
        self.restoreState()
        self.reject()
        return

    def closeEvent(self, event):
        print("Close button")
        self.restoreState()
        event.accept()

    def saveState(self):
        from .GDMLObjects import GDMLsolid

        for sel in self.SelList:
            obj = sel.Object
            if hasattr(obj, "Proxy") and isinstance(obj.Proxy, GDMLsolid):
                if hasattr(obj, "scale"):
                    self.initialState[obj] = {
                        "hadScale": True,
                        "scale": obj.scale,
                    }
                else:
                    self.initialState[obj] = {"hadScale": False}

    def restoreState(self):
        from .GDMLObjects import GDMLsolid

        for sel in self.SelList:
            obj = sel.Object
            if hasattr(obj, "Proxy") and isinstance(obj.Proxy, GDMLsolid):
                savedPars = self.initialState[obj]
                if savedPars["hadScale"] is True:
                    obj.scale = savedPars["scale"]
                else:
                    obj.removeProperty("scale")
                obj.recompute()


class atVertexFeature:
    def Activated(self):
        sel = FreeCADGui.Selection.getSelectionEx()
        if len(sel) == 2:
            print(sel)
            selObj = "Gui::SelectionObject"
            gdml = None
            solid = None
            for s in sel:
                # print(dir(s))
                if hasattr(s, "Object"):
                    print(s.Object.Label)
                    if hasattr(s.Object, "Proxy"):
                        if hasattr(s.Object.Proxy, "Type"):
                            if s.Object.Proxy.Type[0:4] == "GDML":
                                print("found GDML Object")
                                gdml = s.Object
                    # print(dir(s.Object))
                    if hasattr(s.Object, "Shape"):
                        # print(dir(s.Object.Shape))
                        if hasattr(s.Object.Shape, "Vertexes"):
                            print("Found Solid")
                            solid = s.Object
            if gdml is not None and solid is not None:
                print("Attach at Vertex")
                if hasattr(solid, "InList"):
                    if len(solid.InList) > 0:
                        parent = solid.InList[0]
                    else:
                        doc = FreeCAD.ActiveDocument
                        parent = doc.addObject("App::Part", "LV-" + solid.Name)
                for v in solid.Shape.Vertexes:
                    print(f"v {v}")
                    print(dir(v))
                    new = parent.newObject("App::Link", "Link_" + solid.Name)
                    new.LinkedObject = gdml
                    new.LinkPlacement.Base = FreeCAD.Vector(v.X, v.Y, v.Z)

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDMLatVertex",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "gdmlBooleanFeature", "GDML atVertex"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "gdmlBooleanFeature", "GDML atVertex"
            ),
        }


class SetMaterialFeature:
    def Activated(self):

        print("Add SetMaterial")
        cnt = 0
        sel = FreeCADGui.Selection.getSelectionEx()
        # print(sel)
        set = []
        for s in sel:
            # print(s)
            # print(dir(s))
            if hasattr(s.Object, "Shape") or hasattr(s.Object, "Mesh"):
                cnt += 1
                set.append(s)
        if cnt > 0:
            targets, _ = _resolveMaterialTargets([s.Object for s in set])
            if not targets:
                FreeCAD.Console.PrintWarning(
                    "Set Material: no solid found in the selected volume(s); "
                    "select the volume (LV) or its solid\n"
                )
                return
            dialog = GDMLSetMaterial(set)
            dialog.exec_()
        return

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_SetMaterial",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_SetMaterial", "Set Material"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDML_SetMaterial", "Set Material"
            ),
        }


class AddMaterialFeature:
    def Activated(self):
        dialog = AddMaterial()
        dialog.exec_()
        return

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_AddMaterial",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_AddMaterial", "Add Material"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDML_AddMaterial", "Add Material"
            ),
        }


class SetScaleFeature:
    def Activated(self):

        print("Set scale")
        cnt = 0
        sel = FreeCADGui.Selection.getSelectionEx()
        # print(sel)
        validSelections = []
        for s in sel:
            # print(s)
            # print(dir(s))
            if hasattr(s.Object, "Shape"):
                cnt += 1
                validSelections.append(s)
        if cnt > 0:
            dialog = GDMLScale(validSelections)
            dialog.exec_()
        return

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_Scale",
            "MenuText": QtCore.QT_TRANSLATE_NOOP("GDMLScale", "Scale"),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDMLScale", "Scales the selected GDML solids"
            ),
        }


class BooleanOperation(Enum):
    Cut = "Cut"
    Intersection = "Common"
    Union = "Fuse"


class BooleanFeature:

    ''' Base class for all boolean features '''
    # def IsActive(self):
    #    return FreeCADGui.Selection.countObjectsOfType('Part::Feature') > 0

    def __init__(self, operation):
        self.op = operation.value

    def Activated(self):

        sel = FreeCADGui.Selection.getSelectionEx()
        if len(sel) == 2:
            print(sel)
            selObj = "Gui::SelectionObject"
            if sel[0].TypeId == selObj and sel[1].TypeId == selObj:
                if (
                    sel[0].Object.TypeId == "App::Part"
                    and sel[1].Object.TypeId == "App::Part"
                ):
                    print(f"Boolean {self.op}")
                    if len(sel[0].Object.InList) > 0:
                        parent = sel[0].Object.InList[0]
                        print("Parent : " + parent.Label)
                        baseVol = sel[0].Object
                        print("Base Vol : " + baseVol.Name)
                        print(f"Base Vol Placement {baseVol.Placement}")
                        print(sel[0].Object.OutList)
                        base = sel[0].Object.OutList[-1]
                        base.Placement = baseVol.Placement * base.Placement
                        print("base : " + base.Name)
                        print(f"base Placement {base.Placement}")
                        toolVol = sel[1].Object
                        print("Tool Vol : " + toolVol.Name)
                        print(f"Tool Vol Placement {toolVol.Placement}")
                        tool = sel[1].Object.OutList[-1]
                        tool.Placement = toolVol.Placement * tool.Placement
                        print(f"tool Placement {tool.Placement}")
                        volName = "Bool-" + self.op
                        boolVol = parent.newObject("App::Part", volName)
                        boolVol.addObject(base)
                        boolVol.addObject(tool)
                        boolObj = boolVol.newObject("Part::" + self.op,
                                                    self.op)
                        boolObj.Base = base
                        boolObj.Tool = tool
                        boolObj.Tool.setEditorMode("Placement", 0)
                        print("Tool : " + tool.Name)
                        print("Remove Base")
                        baseVol.removeObject(base)
                        print("Adjust Base Links")
                        base.adjustRelativeLinks(baseVol)
                        toolVol.removeObject(tool)
                        print("Remove Base Vol")
                        FreeCAD.ActiveDocument.removeObject(baseVol.Name)
                        FreeCAD.ActiveDocument.removeObject(toolVol.Name)
                        FreeCAD.ActiveDocument.recompute()
                        # boolObj.recompute()
                else:
                    print("No Parent Volume/Part")

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        pixFile = {"Cut": "GDML_Cut",
                   "Common": "GDML_Intersection",
                   "Fuse": "GDML_Union"}
        gdmlOpName = {"Cut": "GDML Cut",
                      "Common": "GDML Intersection",
                      "Fuse": "GDML Union"}
        return {
            "Pixmap": pixFile[self.op],
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "gdmlBooleanFeature", gdmlOpName[self.op]
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "gdmlBooleanFeature", gdmlOpName[self.op]
            )
        }


class BooleanCutFeature(BooleanFeature):
    def __init__(self):
        super().__init__(BooleanOperation.Cut)


class BooleanIntersectionFeature(BooleanFeature):
    def __init__(self):
        super().__init__(BooleanOperation.Intersection)


class BooleanUnionFeature(BooleanFeature):

    # def IsActive(self):
    #    return FreeCADGui.Selection.countObjectsOfType('Part::Feature') > 0
    def __init__(self):
        super().__init__(BooleanOperation.Union)


class BoxFeature:
    #    def IsActive(self):
    #    return FreeCADGui.Selection.countObjectsOfType('Part::Feature') > 0

    def Activated(self):
        from .GDMLObjects import GDMLBox, ViewProvider

        objPart, material = getSelectedPM()
        if objPart is None:
            vol = FreeCAD.ActiveDocument.addObject("App::Part", "LV-Box")
        else:
            vol = objPart.newObject("App::Part", "LV-Box")
        obj = vol.newObject("Part::FeaturePython", "GDMLBox_Box")
        # print("GDMLBox Object - added")
        # obj, x, y, z, lunits, material
        GDMLBox(obj, 10.0, 10.0, 10.0, "mm", material)
        # print("GDMLBox initiated")
        ViewProvider(obj.ViewObject)
        FreeCAD.ActiveDocument.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDMLBoxFeature",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDMLBoxFeature", "Box Object"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDMLBoxFeature", "Box Object"
            ),
        }


class ConeFeature:
    # def IsActive(self):
    #    return FreeCADGui.Selection.countObjectsOfType('Part::Feature') > 0

    def Activated(self):
        from .GDMLObjects import GDMLCone, ViewProvider

        objPart, material = getSelectedPM()
        obj = insertPartVol(objPart, "LV-Cone", "GDMLCone")
        # print("GDMLCone Object - added")
        #  obj,rmin1,rmax1,rmin2,rmax2,z,startphi,deltaphi,aunit,lunits,material
        GDMLCone(obj, 1, 3, 4, 7, 10.0, 0, 2, "rad", "mm", material)
        # print("GDMLCone initiated")
        ViewProvider(obj.ViewObject)
        # print("GDMLCone ViewProvided - added")
        FreeCAD.ActiveDocument.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDMLConeFeature",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDMLConeFeature", "Cone Object"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDMLConeFeature", "Cone Object"
            ),
        }


class EllispoidFeature:
    # def IsActive(self):
    #    return FreeCADGui.Selection.countObjectsOfType('Part::Feature') > 0

    def Activated(self):
        from .GDMLObjects import GDMLEllipsoid, ViewProvider

        objPart, material = getSelectedPM()
        obj = insertPartVol(objPart, "LV-Ellipsoid", "GDMLEllipsoid")
        # print("GDMLEllipsoid Object - added")
        #  obj,ax, by, cz, zcut1, zcut2, lunit,material
        GDMLEllipsoid(obj, 10, 20, 30, 0, 0, "mm", material)
        # print("GDMLEllipsoid initiated")
        ViewProvider(obj.ViewObject)
        # print("GDMLEllipsoid ViewProvided - added")
        FreeCAD.ActiveDocument.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDMLEllipsoidFeature",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDMLEllipsoidFeature", "Ellipsoid Object"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDMLEllipsoidFeature", "Ellipsoid Object"
            ),
        }


class ElliTubeFeature:
    # def IsActive(self):
    #    return FreeCADGui.Selection.countObjectsOfType('Part::Feature') > 0

    def Activated(self):
        from .GDMLObjects import GDMLElTube, ViewProvider

        objPart, material = getSelectedPM()
        obj = insertPartVol(objPart, "LV-EllipticalTube", "GDMLElTube")
        # print("GDMLElTube Object - added")
        #  obj,dx, dy, dz, lunit, material
        GDMLElTube(obj, 10, 20, 30, "mm", material)
        # print("GDMLElTube initiated")
        ViewProvider(obj.ViewObject)
        # print("GDMLElTube ViewProvided - added")
        FreeCAD.ActiveDocument.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDMLElTubeFeature",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDMLElTubeFeature", "ElTube Object"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDMLElTubeFeature", "ElTube Object"
            ),
        }


class SphereFeature:
    # def IsActive(self):
    #    return FreeCADGui.Selection.countObjectsOfType('Part::Feature') > 0

    def Activated(self):
        from .GDMLObjects import GDMLSphere, ViewProvider

        objPart, material = getSelectedPM()
        # print(objPart)
        # print(material)
        obj = insertPartVol(objPart, "LV-Sphere", "GDMLSphere")
        # print("GDMLSphere Object - added")
        # obj, rmin, rmax, startphi, deltaphi, starttheta, deltatheta,
        #       aunit, lunits, material
        GDMLSphere(
            obj, 10.0, 20.0, 0.0, 2.02, 0.0, 2.02, "rad", "mm", material
        )
        # print("GDMLSphere initiated")
        ViewProvider(obj.ViewObject)
        # print("GDMLSphere ViewProvided - added")
        FreeCAD.ActiveDocument.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDMLSphereFeature",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDMLSphereFeature", "Sphere Object"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDMLSphereFeature", "Sphere Object"
            ),
        }


class TorusFeature:
    # def IsActive(self):
    #    return FreeCADGui.Selection.countObjectsOfType('Part::Feature') > 0

    def Activated(self):
        from .GDMLObjects import GDMLTorus, ViewProvider

        objPart, material = getSelectedPM()
        obj = insertPartVol(objPart, "LV-Torus", "GDMLTorus")
        GDMLTorus(obj, 10, 50, 50, 10, 360, "deg", "mm", material)
        if FreeCAD.GuiUp:
            obj.ViewObject.Visibility = True
            ViewProvider(obj.ViewObject)

            FreeCAD.ActiveDocument.recompute()
            FreeCADGui.SendMsgToActiveView("ViewFit")

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDMLTorusFeature",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDMLTorusFeature", "Torus Object"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDMLTorusFeature", "Torus Object"
            ),
        }


class TrapFeature:
    # def IsActive(self):
    #    return FreeCADGui.Selection.countObjectsOfType('Part::Feature') > 0

    def Activated(self):
        from .GDMLObjects import GDMLTrap, ViewProvider

        objPart, material = getSelectedPM()
        obj = insertPartVol(objPart, "LV-Trap", "GDMLTrap")
        print("GDMLTrap Object - added")
        # obj z, theta, phi, x1, x2, x3, x4, y1, y2,
        # pAlp2, aunits, lunits, material
        GDMLTrap(
            obj,
            10.0,
            0.0,
            0.0,
            6.0,
            6.0,
            6.0,
            6.0,
            7.0,
            7.0,
            0.0,
            "rad",
            "mm",
            material,
        )
        print("GDMLTrap initiated")
        ViewProvider(obj.ViewObject)
        print("GDMLTrap ViewProvided - added")
        FreeCAD.ActiveDocument.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDMLTrapFeature",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDMLTrapFeature", "Trap Object"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDMLTrapFeature", "Trap Object"
            ),
        }


class TubeFeature:
    # def IsActive(self):
    #    return FreeCADGui.Selection.countObjectsOfType('Part::Feature') > 0

    def Activated(self):
        from .GDMLObjects import GDMLTube, ViewProvider

        objPart, material = getSelectedPM()
        obj = insertPartVol(objPart, "LV-Tube", "GDMLTube")
        # print("GDMLTube Object - added")
        # obj, rmin, rmax, z, startphi, deltaphi, aunit, lunits, material
        GDMLTube(obj, 5.0, 8.0, 10.0, 0.52, 1.57, "rad", "mm", material)
        # print("GDMLTube initiated")
        ViewProvider(obj.ViewObject)
        # print("GDMLTube ViewProvided - added")
        FreeCAD.ActiveDocument.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDMLTubeFeature",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDMLTubeFeature", "Tube Object"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDMLTubeFeature", "Tube Object"
            ),
        }


class CutTubeFeature:
    # def IsActive(self):
    #    return FreeCADGui.Selection.countObjectsOfType('Part::Feature') > 0

    def Activated(self):
        from .GDMLObjects import GDMLcutTube, ViewProvider

        objPart, material = getSelectedPM()
        obj = insertPartVol(objPart, "LV-CutTube", "GDMLCutTube")
        # print("GDMLTube Object - added")
        # obj, rmin, rmax, z, startphi, deltaphi, aunit, 
        # lowX, lowY, lowZ, highX, highY, highZ lunits, material
        GDMLcutTube(obj, 12.0, 20.0, 30.0, 0, 4.713, "rad",
                    0, -0.7, -0.71, 0.7, 0, 0.71,  "mm", material)
        # print("GDMLCutTube initiated")
        ViewProvider(obj.ViewObject)
        # print("GDMLCutTube ViewProvided - added")
        FreeCAD.ActiveDocument.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDMLCutTubeFeature",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDMLCutTubeFeature", "Cut Tube Object"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDMLCutTubeFeature", "Cut Tube Object"
            ),
        }


class PolyHedraFeature:
    def Activated(self):

        for obj in FreeCADGui.Selection.getSelection():
            # if len(obj.InList) == 0: # allowed only for for top level objects
            print("Action Poly")
            if hasattr(obj, "Shape"):
                print(obj.Shape.ShapeType)
                if hasattr(obj.Shape, "Vertexes"):
                    numVert = len(obj.Shape.Vertexes)
                    print("Number of Vertex : " + str(numVert))
                    print(obj.Shape.Vertexes)
                if hasattr(obj.Shape, "Faces"):
                    print("Faces")
                    # print(dir(obj.Shape.Faces[0]))
                    print(obj.Shape.Faces)
                    planar = self.checkPlanar(obj.Shape.Faces)
                    print(planar)
                if hasattr(obj.Shape, "Edges"):
                    print("Edges")
                    # print(dir(obj.Shape.Edges[0]))
                    print(obj.Shape.Edges)

    def checkPlanar(self, faces):
        import Part

        print("Check Planar")
        for f in faces:
            if not isinstance(f.Surface, Part.Plane):
                return False
        return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_Polyhedra",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_PolyGroup", "Poly Group"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDML_PolyGroup", "PolyHedra Selected Object"
            ),
        }


class iField(QtGui.QWidget):
    def __init__(self, label, len, value, parent=None):
        super(iField, self).__init__(parent)
        self.label = QtGui.QLabel(label)
        self.value = QtGui.QLineEdit()
        self.value.setMaxLength(len)
        self.value.setGeometry(QtCore.QRect(10, 20, 25, 15))
        self.value.setTextMargins(0, 0, 10, 5)
        self.value.setText(value)
        self.label.setBuddy(self.value)
        layout = QtGui.QHBoxLayout()
        layout.addWidget(self.label)
        layout.addWidget(self.value)
        self.setLayout(layout)


class oField(QtGui.QWidget):
    def __init__(self, label, len, value, parent=None):
        super(oField, self).__init__(parent)
        self.label = QtGui.QLabel(label)
        self.value = QtGui.QLineEdit()
        self.value.setMaxLength(len)
        self.value.setGeometry(QtCore.QRect(0, 0, 10, 5))
        self.value.setReadOnly(True)
        self.value.setText(value)
        self.label.setBuddy(self.value)
        layout = QtGui.QHBoxLayout()
        layout.addWidget(self.label)
        layout.addWidget(self.value)
        self.setLayout(layout)

    def sizeHint(self):
        return QtCore.QSize(10, 5)


class AddDecimateWidget(QtGui.QWidget):
    def __init__(self, Obj, *args):
        QtGui.QWidget.__init__(self, *args)
        # bboxGroup  = QtGui.QGroupBox('Objects Bounding Box')
        # laybbox = QtGui.QHBoxLayout()
        # laybbox.addWidget(QtGui.QLabel('Width : '+str(Shape.BoundBox.XLength)))
        # laybbox.addWidget(QtGui.QLabel('Height : '+str(Shape.BoundBox.YLength)))
        # laybbox.addWidget(QtGui.QLabel('Depth : '+str(Shape.BoundBox.ZLength) ))
        # bboxGroup.setLayout(laybbox)
        # maxl = int((Shape.BoundBox.XLength + Shape.BoundBox.YLength + \
        #            Shape.BoundBox.ZLength) / 15)
        self.type = QtGui.QComboBox()
        # self.type.addItems(['sp4cerat','MeshLab','Blender'])
        self.type.addItems(["sp4cerat"])
        self.group1 = QtGui.QGroupBox("Decimate Reduction")
        self.tolerance = iField("Tolerance", 5, "5.0")
        self.reduction = iField("Reduction", 5, "0.8")
        self.parms1layout = QtGui.QHBoxLayout()
        self.parms1layout.addWidget(self.tolerance)
        self.parms1layout.addWidget(self.reduction)
        self.grpLay1 = QtGui.QVBoxLayout()
        self.grpLay1.addLayout(self.parms1layout)
        self.buttonReduction = QtGui.QPushButton(
            translate("GDML", "Decimate Reduction")
        )
        self.grpLay1.addWidget(self.buttonReduction)
        self.group1.setLayout(self.grpLay1)
        self.group2 = QtGui.QGroupBox("Decimate to Size")
        self.targetSize = iField("Target Size", 5, "100")
        self.grpLay2 = QtGui.QVBoxLayout()
        self.grpLay2.addWidget(self.targetSize)
        self.buttonToSize = QtGui.QPushButton(
            translate("GDML", "Decimate To Size")
        )
        self.grpLay2.addWidget(self.buttonToSize)
        self.group2.setLayout(self.grpLay2)
        self.Vlayout = QtGui.QVBoxLayout()
        self.Vlayout.addWidget(self.type)
        self.Vlayout.addWidget(self.group1)
        self.Vlayout.addWidget(self.group2)
        self.setLayout(self.Vlayout)
        self.setWindowTitle(translate("GDML", "Decimate"))

    def leaveEvent(self, event):
        print("Leave Event")
        QtCore.QTimer.singleShot(0, lambda: FreeCADGui.Control.closeDialog())

    def retranslateUi(self, widget=None):
        self.buttonMesh.setText(translate("GDML", "Decimate"))
        self.setWindowTitle(translate("GDML", "Decimate"))


class AddDecimateTask:
    def __init__(self, Obj):
        self.obj = Obj
        self.form = AddDecimateWidget(Obj)
        self.form.buttonReduction.clicked.connect(self.actionReduction)
        self.form.buttonToSize.clicked.connect(self.actionToSize)

    def getStandardButtons(self):
        btn = QtGui.QDialogButtonBox.Close
        return btn.value if hasattr(btn, 'value') else int(btn)

    def isAllowedAlterSelection(self):
        return True

    def isAllowedAlterView(self):
        return True

    def isAllowedAlterDocument(self):
        return True

    def decimate(self, *parms):
        """Replace the facets: parms are those of Mesh.decimate()."""
        import Mesh
        from .GmshUtils import TessellatedShape2Mesh

        if hasattr(self.obj, "Mesh"):
            mesh = Mesh.Mesh(self.obj.Mesh)
            mesh.decimate(*parms)
            self.obj.Mesh = mesh
        else:
            mesh = TessellatedShape2Mesh(self.obj)
            mesh.decimate(*parms)
            self.obj.Proxy.updateParams(
                mesh.Topology[0], mesh.Topology[1], False)
            # FreeCAD 1.1+: obj.recompute() triggers a full document recompute.
            # Call createGeometry() directly then purgeTouched() to update the
            # Shape without re-queuing the object.
            self.obj.Proxy.createGeometry(self.obj)
            self.obj.purgeTouched()
        self.obj.ViewObject.Visibility = True
        FreeCADGui.SendMsgToActiveView("ViewFit")
        FreeCADGui.updateGui()

    def values(self, kind, *fields):
        """The numbers in the fields, or None and a message."""
        try:
            return [kind(f.value.text()) for f in fields]
        except ValueError as e:
            FreeCAD.Console.PrintError(f"Decimate: {e}\n")
            return None

    def actionReduction(self):
        print("Action Decimate Reduction : " + self.obj.Name)
        parms = self.values(float, self.form.tolerance, self.form.reduction)
        if parms:
            self.decimate(*parms)

    def actionToSize(self):
        print("Action Decimate To Size : " + self.obj.Name)
        parms = self.values(int, self.form.targetSize)
        if parms:
            self.decimate(*parms)

    def leaveEvent(self, event):
        print("Leave Event II")

    def focusOutEvent(self, event):
        print("Out of Focus II")

#class RecombineFeature:
#
#    def Activated(self):
#        from .GDMLObjects import (
#            GDMLGmshTessellated,
#            #GDMLTriangular,
#            ViewProvider,
#            ViewProviderExtension,
#        )
#        from .GmshUtils import recombineMeshObject, getFacets, getVertex, \
#                getMeshLen


#        for obj in FreeCADGui.Selection.getSelection():
#            # if len(obj.InList) == 0: # allowed only for for top level objects
#            print(f"Action Gmsh Recombine {obj.TypeId}")
#            if obj.TypeId == "Mesh::Feature":
#                print(f"Recombine Mesh")
#                recombineMeshObject(obj.Mesh)
#                vol = createPartVol(obj)
#                if hasattr(obj, "material"):
#                    mat = obj.material
#                else:
#                    mat = getSelectedMaterial()
#                recombObj = vol.newObject("Part::FeaturePython",
#                             "GDMLTessellated_RecombinedMesh"+obj.Label)

#                vertex = getVertex()
#                facets = getFacets()
#                meshLen = 0.1   # We don't know Mesh parameters
#                GDMLGmshTessellated(recombObj, obj,
#                         meshLen, vertex, facets,
#                        "mm", getSelectedMaterial())
#                if FreeCAD.GuiUp:
#                   obj.ViewObject.Visibility = False
#                   ViewProvider(recombObj.ViewObject)
#                   recombObj.ViewObject.DisplayMode = "Wireframe"
#                   recombObj.recompute()
#                   FreeCADGui.SendMsgToActiveView("ViewFit")

#    def IsActive(self):
#        if FreeCAD.ActiveDocument is None:
#            return False
#        else:
#            return True
#
#    def GetResources(self):
#        return {
#            "Pixmap": "GDML_Recombine",
#            "MenuText": QtCore.QT_TRANSLATE_NOOP(
#                "GDML_TessGroup", "Recombine Mesh to GDML Tessellation"
#            ),
#            "Decimate": QtCore.QT_TRANSLATE_NOOP(
#                "GDML_TessGroup", "Recombine Selected Mesh"
#            ),
#        }



class DecimateFeature:
    def Activated(self):
        from .GDMLObjects import (
            GDMLTessellated,
            GDMLTriangular,
            ViewProvider,
            ViewProviderExtension,
        )

        for obj in FreeCADGui.Selection.getSelection():
            # if len(obj.InList) == 0: # allowed only for for top level objects
            print("Action Decimate")
            if self.isDecimatable(obj):
                if FreeCADGui.Control.activeDialog() is False:
                    print("Build panel for Decimate")
                    panel = AddDecimateTask(obj)
                    FreeCADGui.Control.showDialog(panel)
                else:
                    print("Already an Active Task")
            return

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_Decimate",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_TessGroup", "Decimate Selected Object"
            ),
            "Decimate": QtCore.QT_TRANSLATE_NOOP(
                "GDML_TessGroup", "Decimate Selected  Object"
            ),
        }

    def isDecimatable(self, obj):
        if getattr(getattr(obj, "Proxy", None), "Type", None) in (
                "GDMLGmshTessellated", "GDMLTessellated"):
            return True
        if hasattr(obj, "Mesh"):
            return True
        return False


class AddTessellateWidget(QtGui.QWidget):
    def __init__(self, objs, GmshType, *args):
        QtGui.QWidget.__init__(self, *args)
        Obj = self.Obj = objs[0]
        self.setWindowTitle(translate("GDML", "Tessellate with Gmsh"))
        bboxGroup = QtGui.QGroupBox("Objects Bounding Box")
        laybbox = QtGui.QHBoxLayout()
        laybbox.addWidget(
            QtGui.QLabel("Width : " + str(Obj.Shape.BoundBox.XLength))
        )
        laybbox.addWidget(
            QtGui.QLabel("Height : " + str(Obj.Shape.BoundBox.YLength))
        )
        laybbox.addWidget(
            QtGui.QLabel("Depth : " + str(Obj.Shape.BoundBox.ZLength))
        )
        bboxGroup.setLayout(laybbox)
        # With several objects: their names, and whether each has its own size
        self.objects = QtGui.QLabel()
        self.ownSize = QtGui.QCheckBox(
            translate("GDML", "Max Length to suit the size of each object"))
        self.ownSize.setToolTip(translate(
            "GDML", "Untick it to use the Max Length above for all of them"))
        self.together = QtGui.QCheckBox(
            translate("GDML", "Mesh touching objects together"))
        self.together.setToolTip(translate(
            "GDML", "Objects that touch get the same facets where they do, so "
            "that round faces do not overlap in Geant4. They stay separate "
            "objects, each with its own volume and material"))
        self.together.setChecked(False)
        if len(objs) > 1:
            bboxGroup.setVisible(False)
            names = [o.Label for o in objs]
            text = ", ".join(names[:5]) + (", ..." if len(names) > 5 else "")
            self.objects.setText(f"{len(objs)} objects: {text}")
            self.objects.setWordWrap(True)
            self.objects.setToolTip("\n".join(names))
            self.ownSize.setChecked(True)
        else:
            self.objects.setVisible(False)
            self.ownSize.setVisible(False)
            self.together.setVisible(False)
        mshType, mshMaxLen, segments, accuracy = gmshDefaults(Obj)
        if len(objs) > 1:       # one accuracy for all: that of the largest
            accuracy = max((gmshDefaults(o)[3] for o in objs), key=float)
        # Current Mesh Info
        self.meshInfoGroup = QtGui.QGroupBox("Mesh Info")
        meshInfo = QtGui.QHBoxLayout()
        vertex = facets = ""
        meshCounts = False
        self.tess = self.Obj
        if hasattr(self.Obj, 'tessellated'):
            if self.Obj.tessellated is not None:
                self.tess = self.Obj.tessellated
        if hasattr(self.tess, 'vertex'):
            vertex = str(self.tess.vertex)
            meshCounts = True
        if hasattr(self.tess, 'facets'):
            facets = str(self.tess.facets)
            meshCounts = True
        if hasattr(self.tess, 'numFacets'):  # made by a Gmsh command
            vertex = str(self.tess.numVertex)
            facets = str(self.tess.numFacets)
            meshCounts = True
        self.Vertex = oField("Vertex", 6, vertex)
        self.Facets = oField("Facets", 6, facets)
        meshInfo.addWidget(self.Vertex)
        meshInfo.addWidget(self.Facets)
        self.meshInfoGroup.setLayout(meshInfo)
        #self.maxLen = iField("Max Length", 5, str(maxl))
        # Mesh Parameters
        self.meshParmsGroup = QtGui.QGroupBox("Mesh Characteristics")
        self.meshType = QtGui.QComboBox()
        # Gmsh's Parallelograms algorithm (9) is not offered: it can segfault,
        # which takes FreeCAD down with it.
        self.meshType.addItems(["Triangular", "Quadrangular"])
        self.meshType.setCurrentText(mshType)
        self.maxLen = iField("Max Length", 5, mshMaxLen)
        self.maxLen.setToolTip(translate(
            "GDML", "Largest edge of a facet, in mm"))
        self.accuracy = iField("Accuracy (mm)", 6, accuracy)
        self.accuracy.setToolTip(translate(
            "GDML", "How far facets may be from a curved face, in mm. "
            "Less than the gaps between round parts, or they can overlap"))
        self.segments = iField("Segments per Circle", 5, segments)
        self.segments.setToolTip(translate(
            "GDML", "Least number of facets round a circle, "
            "for small round parts"))
        self.meshParmsLayout = QtGui.QGridLayout()
        self.meshParmsLayout.addWidget(self.meshType, 0, 0)
        self.meshParmsLayout.addWidget(self.maxLen, 0, 1)
        self.meshParmsLayout.addWidget(self.accuracy, 1, 0)
        self.meshParmsLayout.addWidget(self.segments, 1, 1)
        self.meshParmsLayout.addWidget(self.ownSize, 2, 0, 1, 2)
        self.meshParmsLayout.addWidget(self.together, 3, 0, 1, 2)
        self.meshParmsGroup.setLayout(self.meshParmsLayout)
        self.ownSize.toggled.connect(self.lengthsEnabled)
        self.lengthsEnabled(self.ownSize.isChecked())
        self.buttonMesh = QtGui.QPushButton(translate("GDML", GmshType))
        layoutAction = QtGui.QHBoxLayout()
        layoutAction.addWidget(self.buttonMesh)
        self.Vlayout = QtGui.QVBoxLayout()
        self.Vlayout.addWidget(self.objects)
        self.Vlayout.addWidget(bboxGroup)
        self.Vlayout.addWidget(self.meshInfoGroup)
        self.Vlayout.addWidget(self.meshParmsGroup)
        self.Vlayout.addLayout(layoutAction)
        self.setLayout(self.Vlayout)
        if len(objs) > 1:
            meshCounts = False
        if meshCounts == False:
            print(f"Not previously Tessellated")
            self.meshInfoGroup.setVisible(False)

    def lengthsEnabled(self, ownSize):
        self.maxLen.setEnabled(not ownSize)

    def leaveEvent(self, event):
        print("Leave Event")
        # FreeCADGui.Control.closeDialog()
        # closeDialog()
        # QtCore.QMetaObject.invokeMethod(FreeCADGui.Control, 'closeDialog', QtCore.Qt.QueuedConnection)
        # QtCore.QTimer.singleShot(0, FreeCADGui.Control, SLOT('closeDialog()'))
        # QtCore.QTimer.singleShot(0, FreeCADGui.Control, QtCore.SLOT('closeDialog()'))
        QtCore.QTimer.singleShot(0, lambda: FreeCADGui.Control.closeDialog())

    def retranslateUi(self, widget=None):
        self.buttonMesh.setText(translate("GDML", "Mesh"))
        self.setWindowTitle(translate("GDML", "Tessellate with Gmsh"))

class AddMinTessellateWidget(QtGui.QWidget):
    def __init__(self, Obj, GmshType, *args):
        QtGui.QWidget.__init__(self, *args)
        self.Obj = Obj
        self.setWindowTitle(translate("GDML", "Tessellate with Gmsh Min"))
        # Bounding Box Infp
        bboxGroup = QtGui.QGroupBox("Objects Bounding Box")
        laybbox = QtGui.QHBoxLayout()
        laybbox.addWidget(
            QtGui.QLabel("Width : " + str(Obj.Shape.BoundBox.XLength))
            )
        laybbox.addWidget(
            QtGui.QLabel("Height : " + str(Obj.Shape.BoundBox.YLength))
            )
        laybbox.addWidget(
            QtGui.QLabel("Depth : " + str(Obj.Shape.BoundBox.ZLength))
            )
        bboxGroup.setLayout(laybbox)
        maxl = int( ( Obj.Shape.BoundBox.XLength + Obj.Shape.BoundBox.YLength \
             + Obj.Shape.BoundBox.ZLength) / 15
        )
        # Current Mesh Info
        self.meshInfoGroup = QtGui.QGroupBox("Mesh Info")
        meshInfo = QtGui.QHBoxLayout()
        vertex = facets = ""
        meshCounts = False
        self.tess = self.Obj
        if hasattr(self.Obj, 'tessellated'):
            if self.Obj.tessellated is not None:
                self.tess = self.Obj.tessellated
        if hasattr(self.tess, 'vertex'):
            vertex = str(self.tess.vertex)
            meshCounts = True
        if hasattr(self.tess, 'facets'):
            facets = str(self.tess.facets)
            meshCounts = True
        if hasattr(self.tess, 'numFacets'):  # made by a Gmsh command
            vertex = str(self.tess.numVertex)
            facets = str(self.tess.numFacets)
            meshCounts = True
        self.Vertex = oField("Vertex", 6, vertex)
        self.Facets = oField("Facets", 6, facets)
        meshInfo.addWidget(self.Vertex)
        meshInfo.addWidget(self.Facets)
        self.meshInfoGroup.setLayout(meshInfo)
        #self.maxLen = iField("Max Length", 5, str(maxl))
        # Mesh Parameters
        self.meshParmsGroup = QtGui.QGroupBox("Mesh Characteristics")
        # self.tess is set to Obj or Obj.tessellated or
        if hasattr(self.tess, "surfaceDev"):
            sd = str(self.tess.surfaceDev)
        else:
            sd = ".10"    
        self.surfaceDeviation = iField("Surface Deviation", 5, sd)
        if hasattr(self.tess, "angularDev"):
            ad = str(self.tess.angularDev)
        else:
            ad = "30"
        self.angularDeviation = iField("Angular Deviation", 5, ad)
        self.meshParmsLayout = QtGui.QGridLayout()
        #self.meshParmsLayout.addWidget(self.type, 0, 0)
        #self.meshParmsLayout.addWidget(self.maxLen, 0, 1)
        self.meshParmsLayout.addWidget(self.surfaceDeviation, 1, 0)
        self.meshParmsLayout.addWidget(self.angularDeviation, 1, 1)
        self.meshParmsGroup.setLayout(self.meshParmsLayout)
        # Action Buttons
        self.buttonMesh = QtGui.QPushButton(translate("GDML", GmshType))
        layoutAction = QtGui.QHBoxLayout()
        layoutAction.addWidget(self.buttonMesh)
        # Panel Layout
        self.Vlayout = QtGui.QVBoxLayout()
        self.Vlayout.addWidget(bboxGroup)
        self.Vlayout.addWidget(self.meshInfoGroup)
        self.Vlayout.addWidget(self.meshParmsGroup)
        self.Vlayout.addLayout(layoutAction)
        self.setLayout(self.Vlayout)
        if meshCounts == False:
            print(f"Not previously Tessellated")
            self.meshInfoGroup.setVisible(False)


    def leaveEvent(self, event):
        print("Leave Event")
        # FreeCADGui.Control.closeDialog()
        # closeDialog()
        # QtCore.QMetaObject.invokeMethod(FreeCADGui.Control, 'closeDialog', QtCore.Qt.QueuedConnection)
        # QtCore.QTimer.singleShot(0, FreeCADGui.Control, SLOT('closeDialog()'))
        # QtCore.QTimer.singleShot(0, FreeCADGui.Control, QtCore.SLOT('closeDialog()'))
        QtCore.QTimer.singleShot(0, lambda: FreeCADGui.Control.closeDialog())

    def retranslateUi(self, widget=None):
        self.buttonMesh.setText(translate("GDML", "Mesh"))
        self.setWindowTitle(translate("GDML", "Tessellate with Gmsh Min"))


class AddMinTessellateTask:
    def __init__(self, Obj):
        # Operation Types
        #   1 Mesh      - Object or GDML Object
        #   2 reMesh    - Object or GDML Object
        #   3 reMesh    - GmshTessellate or Tessellated
        self.obj = Obj
        self.form = AddMinTessellateWidget(Obj, "Min Gmsh")
        self.form.buttonMesh.clicked.connect(self.actionMesh)
        # self.form.buttonload.clicked.connect(self.loadelement)
        # self.form.buttonsave.clicked.connect(self.saveelement)
        # self.form.buttonrefresh.clicked.connect(self.refreshelement)

    def getStandardButtons(self):
        btn = QtGui.QDialogButtonBox.Close
        return btn.value if hasattr(btn, 'value') else int(btn)

    def isAllowedAlterSelection(self):
        return True

    def isAllowedAlterView(self):
        return True

    def isAllowedAlterDocument(self):
        return True

    def processMesh(self, vertex, facets):
        from .GDMLObjects import ViewProvider

        print(f"Update Tessellated Object Operation Type {self.operationType}")
        #print(dir(self))
        #print("Object Name " + self.obj.Name)
        print("Object Name " + self.obj.Label)
        print("Object Type " + self.obj.TypeId)
        if hasattr(self.obj, "Proxy"):
            print("Proxy")
            if hasattr(self.obj.Proxy, "Type"):
                print(self.obj.Proxy.Type)
                if ( self.obj.Proxy.Type == "GDMLGmshTessellated"
                    or self.obj.Proxy.Type == "GDMLTessellated"):
                    self.tess = self.obj.Proxy
                    #self.tess = self.obj
                    self.obj.Proxy.updateParams(vertex, facets, False)
        # print(dir(self.form))
        print("Vertex : " + str(len(vertex)))
        print("Facets : " + str(len(facets)))
        # Update Info of GDML Tessellated Object
        self.tess = None
        if hasattr(self.obj, "tessellated"):
            if self.obj.tessellated is not None:
                self.tess = self.obj.tessellated
                #print("Tessellated Name " + self.tess.Name)
                #print("Update parms : " + self.tess.Name)
                print("Tessellated Name " + self.tess.Label)
                print("Update parms : " + self.tess.Label)
                if getattr(self.tess, "keepQuads", False):
                    self.tess.keepQuads = False  # the quad command sets it
                if hasattr(self.tess, "Proxy"):  # If GDML object has Proxy
                    #print(dir(self.tess.Proxy))
                    self.tess.Proxy.updateParams(vertex, facets, False)
                else:
                    self.tess.updateParams(vertex, facets, False)
            # print('Update parms : '+self.tess.Name)
            # self.tess.updateParams(vertex,facets,False)
        self.form.Vertex.value.setText(str(len(vertex)))
        self.form.Facets.value.setText(str(len(facets)))

        if FreeCAD.GuiUp:
            if self.operationType in [1, 2]:
                self.obj.ViewObject.Visibility = False
                if self.tess is not None:
                    # Do NOT overwrite ViewProviderGmshTessellated here.
                    # FreeCAD 1.1+: avoid recompute() loop — call directly.
                    self.tess.Proxy.createGeometry(self.tess)
                    # Re-set DisplayMode *after* createGeometry so it fires
                    # on the (possibly reinstalled) VP that was registered
                    # with addDisplayMode during createGeometry.
                    self.tess.ViewObject.DisplayMode = "Flat Lines"
                    self.tess.purgeTouched()
            else:
                print("Recompute : " + self.obj.Label)
                # Same FreeCAD 1.1+ fix — avoid recompute() loop
                if hasattr(self.obj, 'Proxy') and \
                        hasattr(self.obj.Proxy, 'createGeometry'):
                    self.obj.Proxy.createGeometry(self.obj)
                    self.obj.purgeTouched()
                self.obj.ViewObject.Visibility = True
            print(f"View Fit Gmsh Min")
            FreeCADGui.SendMsgToActiveView("ViewFit")
            FreeCADGui.updateGui()

    def actionMesh(self):
        from .GmshUtils import (
            minMeshObject,
            getVertex,
            getFacets,
            getMeshLen,
            printMeshInfo,
            printMyInfo,
            initialize,
        )
        from .GDMLObjects import GDMLGmshTessellated, GDMLTriangular, \
                setLengthQuantity

        #print("Action Min Gmsh : " + self.obj.Name)
        print("Action Min Gmsh : " + self.obj.Label)
        if not initialize():
            return
        #print("Object " + self.obj.Name)
        print("Object " + self.obj.Label)
        self.operationType = 1
        obj2Mesh = self.obj
        self.tess = None
        if hasattr(self.obj, 'tessellated'):
            if self.obj.tessellated is not None:
                self.tess = self.obj.tessellated
                self.operationType = 2
        surfaceDev = self.form.surfaceDeviation.value.text()
        angularDev = self.form.angularDeviation.value.text()
        if hasattr(self.obj, "Proxy"):
            print(f"Has proxy {self.obj.Proxy}")
            #print(dir(self.obj.Proxy))
            #print(dir(self.obj))
            # Is this a remesh of GDMLGmshTessellated
            if hasattr(self.obj.Proxy, "Type"):
                if self.obj.Proxy.Type == "GDMLGmshTessellated":
                    if hasattr(self.obj.Proxy, "SourceObj"):
                        print("Has source Object - ReMesh")
                        obj2Mesh = self.obj.Proxy.SourceObj
                    self.operationType = 3    
        if minMeshObject(obj2Mesh, float(surfaceDev), float(angularDev)):
            print("get facets and vertex")
            self.facets = getFacets()
            self.vertex = getVertex()
            if getattr(obj2Mesh, "tessellated", None) is None:
                #name = "GDMLTessellate_" + self.obj.Name
                name = "GDMLTessellate_" + self.obj.Label
                parent = None
                if hasattr(self.obj, "InList"):
                    if len(self.obj.InList) > 0:
                        parent = self.obj.InList[0]
                        if parent.TypeId != "PartDesign::Body" and \
                                parent is not None:
                            self.tess = parent.newObject(
                                "Part::FeaturePython", name)
                        else:
                            self.tess = FreeCAD.ActiveDocument.addObject(
                                "Part::FeaturePython", name)
                    else:
                        # No parent container — add directly to the document
                        self.tess = FreeCAD.ActiveDocument.addObject(
                            "Part::FeaturePython", name)
                    GDMLGmshTessellated( self.tess, self.obj,
                         getMeshLen(self.obj), self.vertex, self.facets,
                        "mm", getObjectMaterial(self.obj))
                    #setLengthQuantity(self.tess, self.obj.lunit)
                    #setLengthQuantity(self.tess, "mm")
                    # Make Mesh Info Visible
                    self.form.meshInfoGroup.setVisible(True)
                    # Indicate that Object has been Tessellated
                    if not hasattr(self.obj, "tessellated"):
                        self.obj.addProperty("App::PropertyLinkGlobal","tessellated","Base")
                    self.obj.tessellated = self.tess
                    # Suppress original from GDML export — tessellated version replaces it
                    replaceInExport(self.obj)
            #else:
            #    self.processMesh(self.vertex, self.facets)
            self.processMesh(self.vertex, self.facets)
            print(f"MinMsh Operation {self.operationType}")
            setGmshParms(
                self.obj.tessellated,
                ("App::PropertyFloat", "surfaceDev", "Surface Deviation",
                 float(surfaceDev)),
                ("App::PropertyFloat", "angularDev", "Angular Deviation",
                 float(angularDev)))
            if self.operationType == 1:
                FreeCADGui.Selection.clearSelection()
                FreeCADGui.Selection.addSelection(self.tess)
            

    def leaveEvent(self, event):
        print("Leave Event II")

    def focusOutEvent(self, event):
        print("Out of Focus II")


class AddTessellateTask:
    def __init__(self, objs):
        self.objs = objs
        self.obj = objs[0]          # the one being meshed
        self.tess = None
        self.form = AddTessellateWidget(objs, "Gmsh")
        self.form.buttonMesh.clicked.connect(self.actionMesh)
        # self.form.buttonload.clicked.connect(self.loadelement)
        # self.form.buttonsave.clicked.connect(self.saveelement)
        # self.form.buttonrefresh.clicked.connect(self.refreshelement)

    def getStandardButtons(self):
        btn = QtGui.QDialogButtonBox.Close
        return btn.value if hasattr(btn, 'value') else int(btn)

    def isAllowedAlterSelection(self):
        return True

    def isAllowedAlterView(self):
        return True

    def isAllowedAlterDocument(self):
        return True

    def processMesh(self, vertex, facets):
        from .GDMLObjects import ViewProvider

        print("Update Tessellated Object")
        #print(dir(self))
        print("Object Name " + self.obj.Name)
        print("Object Type " + self.obj.TypeId)
        if hasattr(self.obj, "Proxy"):
            print("Proxy")
            kind = getattr(self.obj.Proxy, "Type", "")
            print(kind)
            if (
                kind == "GDMLGmshTessellated"
                or kind == "GDMLTessellated"):
                self.tess = self.obj.Proxy
                self.obj.Proxy.updateParams(vertex, facets, False)
        # print(dir(self.form))
        print("Vertex : " + str(len(vertex)))
        print("Facets : " + str(len(facets)))
        # Update Info of GDML Tessellated Object
        if hasattr(self.obj, "tessellated"):
            if self.obj.tessellated is not None:
                self.tess = self.obj.tessellated
                print("Tessellated Name " + self.tess.Name)
                print("Update parms : " + self.tess.Name)
                if getattr(self.tess, "keepQuads", False):
                    self.tess.keepQuads = False  # the quad command sets it
                if hasattr(self.tess, "Proxy"):  # If GDML object has Proxy
                    self.tess.Proxy.updateParams(vertex, facets, False)
                else:
                    self.tess.updateParams(vertex, facets, False)
        self.counts[0] += len(vertex)
        self.counts[1] += len(facets)

        if FreeCAD.GuiUp:
            if self.operationType in [1, 2]:
                self.obj.ViewObject.Visibility = False
                if self.tess is not None:
                    # ViewProviderGmshTessellated is set in __init__ — don't
                    # overwrite it with the generic ViewProvider here.
                    # FreeCAD 1.1+: avoid recompute() loop — call directly.
                    self.tess.Proxy.createGeometry(self.tess)
                    # Re-set DisplayMode *after* createGeometry so it fires
                    # on the (possibly reinstalled) VP.
                    self.tess.ViewObject.DisplayMode = "Flat Lines"
                    # hiding a boolean hides it too
                    self.tess.ViewObject.Visibility = True
                    self.tess.purgeTouched()
            else:
                print("Recompute : " + self.obj.Name)
                # FreeCAD 1.1+: avoid recompute() loop — call directly
                if hasattr(self.obj, 'Proxy') and \
                        hasattr(self.obj.Proxy, 'createGeometry'):
                    self.obj.Proxy.createGeometry(self.obj)
                    self.obj.purgeTouched()
                self.obj.ViewObject.Visibility = True

    def actionMesh(self):
        """Mesh all, then make or update the tessellation of each.  One that
        fails does not stop the others."""
        from .GmshUtils import initialize, meshTogether

        if not initialize():
            return
        ensureMaterials()
        self.counts = [0, 0]        # points and facets of all
        made, failed = [], []
        # all in the same coordinates, as those that touch share a mesh
        places = [globalOf(obj) for obj in self.objs]
        shapes = []
        for obj, place in zip(self.objs, places):
            shape = obj.Shape.copy(False)
            shape.Placement = place * shape.Placement
            shapes.append(shape)
        if self.form.ownSize.isChecked():
            maxLens = [float(gmshDefaults(obj)[1]) for obj in self.objs]
        else:
            maxLens = [float(self.form.maxLen.value.text())] * len(self.objs)
        accuracy = float(self.form.accuracy.value.text())
        segments = float(self.form.segments.value.text())
        quads = self.form.meshType.currentText() == "Quadrangular"
        if min(maxLens + [accuracy, segments]) <= 0:
            FreeCAD.Console.PrintError(
                "Gmsh Tessellate: the values have to be larger than 0\n")
            return
        progress = FreeCAD.Base.ProgressIndicator()
        progress.start("Gmsh Tessellate", len(self.objs))
        try:
            meshes = meshTogether(
                shapes, maxLens, accuracy, segments, quads,
                lambda n: [progress.next() for _i in range(n)],
                self.form.together.isChecked())
        finally:
            progress.stop()
        for self.obj, place, maxLen, mesh in zip(
                self.objs, places, maxLens, meshes):
            self.tess = None
            try:
                if isinstance(mesh, Exception):
                    raise mesh
                points, self.facets = mesh
                if not self.facets:
                    raise RuntimeError("Gmsh made no facets")
                place = place.inverse()
                self.vertex = [place.multVec(p) for p in points]
                new = self.useMesh(maxLen, accuracy, segments)
            except Exception as e:      # Gmsh raises a plain Exception
                failed.append(f"{self.obj.Label}: {e}")
            else:
                if new:
                    made.append(self.tess)
        self.form.Vertex.value.setText(str(self.counts[0]))
        self.form.Facets.value.setText(str(self.counts[1]))
        self.form.meshInfoGroup.setVisible(True)
        if made and FreeCAD.GuiUp:
            FreeCADGui.Selection.clearSelection()
            for tess in made:
                FreeCADGui.Selection.addSelection(tess)
        FreeCADGui.SendMsgToActiveView("ViewFit")
        FreeCADGui.updateGui()
        if failed:
            text = "Not tessellated:\n" + "\n".join(failed)
            FreeCAD.Console.PrintError(text + "\n")
            QtGui.QMessageBox.warning(None, "Gmsh Tessellate", text)

    def useMesh(self, maxLen, accuracy, segments):
        """Put self.vertex and self.facets in the tessellation of self.obj.
        True if it is new, False if it was there and has been updated."""
        from .GmshUtils import getMeshLen
        from .GDMLObjects import GDMLGmshTessellated
        from .GDMLWorld import intoWorld

        self.operationType = 1
        if getattr(self.obj, "tessellated", None) is not None:
            self.operationType = 2
        vol, placed = volumeForMesh(self.obj)
        if placed:
            # the volume has the placement of the solid
            place = self.obj.Shape.Placement.inverse()
            self.vertex = [place.multVec(v) for v in self.vertex]
        if getattr(self.obj, "tessellated", None) is None:
            name = "GDMLTessellate_" + self.obj.Label
            self.tess = vol.newObject("Part::FeaturePython", name)
            GDMLGmshTessellated(
                self.tess, self.obj, getMeshLen(self.obj), self.vertex,
                self.facets, "mm", getObjectMaterial(self.obj))
            # Indicate that Object has been Tessellated
            if not hasattr(self.obj, "tessellated"):
                self.obj.addProperty("App::PropertyLinkGlobal","tessellated","Base")
            self.obj.tessellated = self.tess
            # Suppress original from GDML export — tessellated version replaces it
            replaceInExport(self.obj)
        elif holderOf(self.obj.tessellated) != vol:
            # made by 2.2.23 or before, which did not give it a volume
            vol.addObject(self.obj.tessellated)
        intoWorld(holderOf(self.obj.tessellated))
        print(f"Number of Facets {len(self.facets)}")
        self.processMesh(self.vertex, self.facets)
        print(f"Operation {self.operationType}")
        setGmshParms(
            self.obj.tessellated,
            ("App::PropertyEnumeration", "meshType", "Mesh Type",
             self.form.meshType.currentText()),
            ("App::PropertyLength", "meshMaxLen", "Mesh Max Len", maxLen),
            ("App::PropertyLength", "meshAccuracy",
             "How far facets may be from a curved face", accuracy),
            ("App::PropertyInteger", "meshSegments", "Segments per circle",
             int(segments)))
        if getattr(self.obj, "tetrahedra", None) is not None:
            exportOnly(self.obj, self.obj.tessellated)
        return self.operationType == 1


    def leaveEvent(self, event):
        print("Leave Event II")

    def focusOutEvent(self, event):
        print("Out of Focus II")


class TessellateFeature:
    def Activated(self):
        import MeshPart
        from .GDMLWorld import intoWorld
        from .GDMLObjects import (
            GDMLTessellated,
            GDMLTriangular,
            ViewProvider,
            ViewProviderExtension,
        )

        if FreeCADGui.Selection.getSelection():
            ensureMaterials()
        for obj in FreeCADGui.Selection.getSelection():
            # if len(obj.InList) == 0: # allowed only for for top level objects
            print("Action Tessellate")
            if hasattr(obj, "Shape"):
                shape = obj.Shape.copy(False)
                # Mesh it where it was drawn: the new volume gets its placement
                placement = shape.Placement
                shape.Placement = FreeCAD.Placement()
                #mesh = MeshPart.meshFromShape( Shape=shape, Fineness=2,
                #    SecondOrder=0, Optimize=1, AllowQuad=0,)
                mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.1,
                    AngularDeflection=0.523599, Relative=False)
                print("Points : " + str(mesh.CountPoints))
                # print(mesh.Points)
                print("Facets : " + str(mesh.CountFacets))
                # print(mesh.Facets)
                name = "GDMLTessellate_" + obj.Label
                vol = createPartVol(obj)
                print(obj.Label)
                print(obj.Placement)
                mat = getObjectMaterial(obj)
                myTess = vol.newObject("Part::FeaturePython", name)
                # GDMLTessellated(myTess,mesh.Topology[0],mesh.Topology[1], \
                GDMLTessellated(
                    myTess, mesh.Topology[0], mesh.Facets, True, "mm", mat
                )
                # execute() is now a no-op, so build the Shape explicitly
                # (matches the Gmsh path). Without this fp.Shape stays null
                # and the object is invisible in the 3D view.
                myTess.Proxy.createGeometry(myTess)
                vol.Placement = placement
                intoWorld(vol)
                replaceInExport(obj)
                FreeCAD.ActiveDocument.recompute()
                if FreeCAD.GuiUp:
                    ViewProvider(myTess.ViewObject)
                    obj.ViewObject.Visibility = False
                    myTess.ViewObject.DisplayMode = "Flat Lines"
                    FreeCADGui.SendMsgToActiveView("ViewFit")

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_Tessellate",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_TessGroup", "GDML Tessellate Selected Object"
            ),
            "Tessellate_Planar": QtCore.QT_TRANSLATE_NOOP(
                "GDML_PolyGroup", "Tessellate Selected Planar Object"
            ),
        }


class GmshMinDisabled:
    """Gmsh Min and Gmsh Min Quad are no longer commands: they are not
    registered, and not in the menu or the toolbar. They make fewer facets, but Geant4 is slower with quads, not faster, and gets the volume
    wrong if they are not flat: see benchmark/BENCHMARK.md.  The code stays
    for reference and for the command tests."""

    TOOLTIP = QtCore.QT_TRANSLATE_NOOP(
        "GDML_TessGroup",
        "Disabled: Geant4 is slower with quads than with triangles. "
        "Use Tessellate or Gmsh & Tessellate"
    )

    def IsActive(self):
        return False


class TessGmshMinFeature(GmshMinDisabled):
    def Activated(self):

        from .GmshUtils import (
            initialize,
            meshObject,
            getVertex,
            getFacets,
            getMeshLen,
            printMeshInfo,
            printMyInfo,
        )

        from .GDMLObjects import (
            GDMLGmshTessellated,
            GDMLTriangular,
            ViewProvider,
            ViewProviderExtension,
        )

        print("Action Min Gmsh Activated")
        for obj in FreeCADGui.Selection.getSelection():
            # if len(obj.InList) == 0: # allowed only for for top level objects
            print("Action Min Gmsh Tessellate")
            # print(dir(obj))
            #print(obj.Name)
            print(obj.Label)
            obj = gmshOriginal(obj)
            if obj is None:
                return
            if hasattr(obj, "Shape") and obj.TypeId != "App::Part":
                if FreeCADGui.Control.activeDialog() is False:
                    print("Build panel for TO BE Gmeshed")
                    panel = AddMinTessellateTask(obj)
                    FreeCADGui.Control.showDialog(panel)
                else:
                    print("Already an Active Task")
            return

    def GetResources(self):
        return {
            "Pixmap": "GDML_Tess_Gmsh_Min",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_TessGroup", "Gmsh Min & Tessellate"
            ),
            "ToolTip": self.TOOLTIP,
        }


class TessellateGmshFeature:
    """Mesh the selected objects, and the solids in selected volumes and
    groups, with one panel for all of them."""

    def Activated(self):
        objs = solidsToMesh(FreeCADGui.Selection.getSelection())
        if not objs:
            FreeCAD.Console.PrintWarning(
                "Gmsh Tessellate: there is nothing to mesh in the "
                "selection\n")
            return
        if FreeCADGui.Control.activeDialog():
            FreeCAD.Console.PrintWarning(
                "Gmsh Tessellate: close the open task panel first\n")
            return
        FreeCADGui.Control.showDialog(AddTessellateTask(objs))

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_Tessellate_Gmsh",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_TessGroup", "Gmsh & Tessellate"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDML_TessGroup",
                "Tessellate the selected objects, or the solids in the "
                "selected volume or group, with Gmsh"
            ),
        }


class Mesh2TessDialog(QtGui.QDialog):
    def __init__(self, selList):
        super(Mesh2TessDialog, self).__init__()
        self.selList = selList
        self.setupUi()
        self.initUI()

    def initUI(self):
        self.setWindowFlags(QtCore.Qt.WindowStaysOnTopHint)
        self.setMouseTracking(True)
        self.show()

    def setupUi(self):
        self.setObjectName("Dialog")
        self.resize(400, 362)
        self.buttonBox = QtGui.QDialogButtonBox(self)
        self.buttonBox.setGeometry(QtCore.QRect(30, 320, 341, 32))
        self.buttonBox.setOrientation(QtCore.Qt.Horizontal)
        self.buttonBox.setStandardButtons(
            QtGui.QDialogButtonBox.Cancel | QtGui.QDialogButtonBox.Ok
        )
        self.buttonBox.setObjectName("buttonBox")
        self.textEdit = QtGui.QTextEdit(self)
        self.textEdit.setGeometry(QtCore.QRect(10, 10, 381, 141))
        self.textEdit.setLocale(
            QtCore.QLocale(
                QtCore.QLocale.English, QtCore.QLocale.UnitedKingdom
            )
        )
        self.textEdit.setReadOnly(True)
        self.textEdit.setObjectName("textEdit")
        self.verticalLayoutWidget = QtGui.QWidget(self)
        self.verticalLayoutWidget.setGeometry(QtCore.QRect(60, 150, 271, 151))
        self.verticalLayoutWidget.setObjectName("verticalLayoutWidget")
        self.verticalLayout = QtGui.QVBoxLayout(self.verticalLayoutWidget)
        self.verticalLayout.setContentsMargins(0, 0, 0, 0)
        self.verticalLayout.setObjectName("verticalLayout")
        self.groupBox = QtGui.QGroupBox(self.verticalLayoutWidget)
        self.groupBox.setObjectName("groupBox")
        self.fullDisplayRadioButton = QtGui.QRadioButton(self.groupBox)
        self.fullDisplayRadioButton.setGeometry(QtCore.QRect(10, 30, 105, 22))
        self.fullDisplayRadioButton.setChecked(True)
        self.fullDisplayRadioButton.setObjectName("fullDisplayRadioButton")
        self.samplesRadioButton = QtGui.QRadioButton(self.groupBox)
        self.samplesRadioButton.setGeometry(QtCore.QRect(10, 60, 105, 22))
        self.samplesRadioButton.setObjectName("samplesRadioButton")
        self.horizontalLayoutWidget = QtGui.QWidget(self.groupBox)
        self.horizontalLayoutWidget.setGeometry(QtCore.QRect(10, 100, 231, 41))
        self.horizontalLayoutWidget.setObjectName("horizontalLayoutWidget")
        self.horizontalLayout = QtGui.QHBoxLayout(self.horizontalLayoutWidget)
        self.horizontalLayout.setContentsMargins(0, 0, 0, 0)
        self.horizontalLayout.setObjectName("horizontalLayout")
        self.fractionsLabel = QtGui.QLabel(self.horizontalLayoutWidget)
        self.fractionsLabel.setEnabled(False)
        self.fractionsLabel.setObjectName("fractionsLabel")
        self.horizontalLayout.addWidget(self.fractionsLabel)
        self.fractionSpinBox = QtGui.QSpinBox(self.horizontalLayoutWidget)
        self.fractionSpinBox.setEnabled(False)
        self.fractionSpinBox.setSuffix("")
        self.fractionSpinBox.setMaximum(100)
        self.fractionSpinBox.setSingleStep(5)
        self.fractionSpinBox.setObjectName("fractionSpinBox")
        self.horizontalLayout.addWidget(self.fractionSpinBox)
        self.verticalLayout.addWidget(self.groupBox)

        self.retranslateUi()
        self.buttonBox.accepted.connect(self.tessellate)  # type: ignore
        self.buttonBox.rejected.connect(self.onCancel)  # type: ignore
        self.fullDisplayRadioButton.toggled.connect(
            self.fullDisplayRadioButtonToggled
        )

    def fullDisplayRadioButtonToggled(self):
        self.fullDisplayRadioButton.blockSignals(True)

        if self.fullDisplayRadioButton.isChecked():
            self.fractionSpinBox.setEnabled(False)
            self.fractionsLabel.setEnabled(False)
        else:
            self.fractionSpinBox.setEnabled(True)
            self.fractionsLabel.setEnabled(True)

        self.fullDisplayRadioButton.blockSignals(False)

    def tessellate(self):
        from .GDMLObjects import (
            GDMLTessellated,
            GDMLTriangular,
            ViewProvider,
            ViewProviderExtension,
            GDMLSampledTessellated,
        )

        import cProfile, pstats

        solidFlag = self.fullDisplayRadioButton.isChecked()
        sampledFraction = self.fractionSpinBox.value()

        profiler = cProfile.Profile()
        profiler.enable()
        for obj in self.selList:
            # if len(obj.InList) == 0: # allowed only for for top level objects
            print(obj.TypeId)
            if hasattr(obj, "Mesh"):
                # Mesh Object difficult to determine parent
                print("Action Mesh 2 Tessellate")
                print("Points : " + str(obj.Mesh.CountPoints))
                print("Facets : " + str(obj.Mesh.CountFacets))
                # print(obj.Mesh.Topology[0])
                # print(obj.Mesh.Topology[1])
                vol = createPartVol(obj)
                if hasattr(obj, "material"):
                    mat = obj.material
                else:
                    mat = getSelectedMaterial()
                m2t = vol.newObject(
                    "Part::FeaturePython", "GDMLTessellate_Mesh2Tess"
                )
                GDMLSampledTessellated(
                    m2t,
                    obj.Mesh.Topology[0],
                    obj.Mesh.Facets,
                    "mm",
                    mat,
                    solidFlag,
                    sampledFraction,
                )
                # execute() is a no-op, so build the Shape explicitly, else
                # fp.Shape stays null -> invisible in 3D view and empty GDML
                # export (the exporter reads fp.Shape). Matches the
                # TessellateFeature / Gmsh paths.
                m2t.Proxy.createGeometry(m2t)
                # Suppress the source mesh from GDML export - the tessellated
                # solid replaces it (as the Gmsh paths do). Otherwise it is
                # exported as an extra volume with the default material,
                # named LV_<label> like the new volume.
                if not hasattr(obj, "exportFlag"):
                    obj.addProperty("App::PropertyBool", "exportFlag",
                                    "Base", "Export to GDML")
                obj.exportFlag = False
                if FreeCAD.GuiUp:
                    obj.ViewObject.Visibility = False
                    # print(dir(obj.ViewObject))
                    ViewProvider(m2t.ViewObject)

                FreeCAD.ActiveDocument.recompute()
                FreeCADGui.SendMsgToActiveView("ViewFit")
        profiler.disable()
        stats = pstats.Stats(profiler).sort_stats("cumtime")
        stats.print_stats()

        self.accept()

    def onCancel(self):
        self.reject()

    def retranslateUi(self):
        _translate = QtCore.QCoreApplication.translate
        self.setWindowTitle(_translate("Mesh2TessellateDialog", "Mesh2Tess"))
        self.textEdit.setHtml(
            _translate(
                "Mesh2TessellateDialog",
                '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.0//EN" "http://www.w3.org/TR/REC-html40/strict.dtd">\n'
                '<html><head><meta name="qrichtext" content="1" /><style type="text/css">\n'
                "p, li { white-space: pre-wrap; }\n"
                "</style></head><body style=\" font-family:'Noto Sans'; font-size:10pt; font-weight:400; font-style:normal;\">\n"
                '<p style=" margin-top:0px; margin-bottom:0px; margin-left:0px; margin-right:0px; -qt-block-indent:0; text-indent:0px;">Convert a mesh to a GDML Tessellated solid. For very large meshes, the building of a full solid in python might take a <span style=" font-weight:600;">very long</span> time. To speed up conversion, a sampling of the facets can be displayed, instead of creating a full solid. <span style=" font-weight:600;">On export to GDML, the full solid will be exported</span>. The fraction of faces displayed can be later changed in the Properties paenl.</p></body></html>',
            )
        )
        self.groupBox.setTitle(
            _translate("Mesh2TessellateDialog", "Tessellation display")
        )
        self.fullDisplayRadioButton.setToolTip(
            _translate("Mesh2TessellateDialog", "Display full solid")
        )
        self.fullDisplayRadioButton.setText(
            _translate("Mesh2TessellateDialog", "Full solid")
        )
        self.samplesRadioButton.setToolTip(
            _translate("Mesh2TessellateDialog", "Sample facets")
        )
        self.samplesRadioButton.setText(
            _translate("Mesh2TessellateDialog", "Samples only")
        )
        self.fractionsLabel.setText(
            _translate("Mesh2TessellateDialog", "Sampled fraction (%)")
        )
        self.fractionSpinBox.setToolTip(
            _translate("Mesh2TessellateDialog", "Percent of facets sampled")
        )


class Mesh2TessGroup:
    """Group of Gmsh Commands"""

    def GetCommands(self):
        """Tuple of Commands"""
        # "RecombineCommand" is commented out: it gave an empty entry
        return ("Mesh2TessCommand",)

    def GetResources(self):
        """Set icon, menu and tooltip."""

        return {
            "Pixmap": "Mesh2Tess_Group",
            "MenuText": QtCore.QT_TRANSLATE_NOOP("Mesh 2 Tess Group", "Mesh 2 Tess Group"),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "Mesh 2 Tess Group", " Group of Mesh to Tess Commands"
            ),
        }

    def IsActive(self):
        """Return True when this command should be available."""
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True    


class Mesh2TessFeature:
    def Activated(self):
        sel = FreeCADGui.Selection.getSelection()
        dialog = Mesh2TessDialog(sel)
        dialog.exec_()

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_Mesh2Tess",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_TessGroup", "Mesh 2 Tess"
            ),
            "Mesh2Tess": QtCore.QT_TRANSLATE_NOOP(
                "GDML_TessyGroup", "Create GDML Tessellate from FC Mesh"
            ),
        }


class Tess2MeshFeature:
    def Activated(self):

        from .GDMLObjects import (
            GDMLTessellated,
            GDMLTriangular,
            ViewProvider,
            ViewProviderExtension,
        )

        from .GmshUtils import TessellatedShape2Mesh, Tetrahedron2Mesh

        for obj in FreeCADGui.Selection.getSelection():
            import MeshPart

            print("Action Tessellate 2 Mesh")
            if hasattr(obj, "Proxy"):
                if hasattr(obj.Proxy, "Type"):
                    if obj.Proxy.Type in [
                        "GDMLTessellated",
                        "GDMLSampledTessellated",
                        "GDMLGmshTessellated",
                        "GDMLTetrahedron",
                    ]:
                        parent = None
                        if hasattr(obj, "InList"):
                            if len(obj.InList) > 0:
                                parent = obj.InList[0]
                                mshObj = parent.newObject(
                                    "Mesh::Feature", obj.Name
                                )
                        if parent is None:
                            mshObj = FreeCAD.ActiveDocument.addObject(
                                "Mesh::Feature", obj.Name
                            )
                        if obj.Proxy.Type == "GDMLSampledTessellated":
                            mshObj.Mesh = obj.Proxy.toMesh(obj)
                        elif obj.Proxy.Type == "GDMLGmshTessellated":
                            mshObj.Mesh = TessellatedShape2Mesh(obj)
                        else:
                            mshObj.Mesh = MeshPart.meshFromShape(obj.Shape)

                        if FreeCAD.GuiUp:
                            obj.ViewObject.Visibility = False
                            mshObj.ViewObject.DisplayMode = "Wireframe"
                            FreeCAD.ActiveDocument.recompute()
                            FreeCADGui.SendMsgToActiveView("ViewFit")

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_Tess2Mesh",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_TessGroup", "Tess2Mesh"
            ),
            "Tess 2 Mesh": QtCore.QT_TRANSLATE_NOOP(
                "GDML_TessGroup", "Create FC Mesh from GDML Tessellate"
            ),
        }


def tetraOriginal(tetra):
    """The solid that tetrahedra were made from. None, with a message, if
    that has been deleted."""
    for obj in tetra.InList:
        if getattr(obj, "tetrahedra", None) == tetra:
            return obj
    # made before 2.2.23: there is no link, but the name tells
    name = tetra.Name.partition("GDMLTetrahedron_")[2]
    for name in (name, name[:-3]):
        obj = tetra.Document.getObject(name) if name else None
        if obj is not None and madeTetrahedra(obj) == tetra:
            return obj
    text = (f"{tetra.Label} cannot be meshed again: the object it was made "
            f"from is no longer in the document.")
    FreeCAD.Console.PrintWarning(text + "\n")
    QtGui.QMessageBox.warning(None, "Gmsh", text)
    return None


def madeTetrahedra(obj):
    """The tetrahedra that were made from obj, or None."""
    if hasattr(obj, "tetrahedra"):
        return obj.tetrahedra
    for other in obj.Document.Objects:
        if (other.Name.startswith("GDMLTetrahedron_" + obj.Name)
                and getattr(getattr(other, "Proxy", None), "Type",
                            "") == "GDMLTetrahedron"
                and set(other.InList) & set(obj.InList)):
            return other
    return None


def exportOnly(obj, mesh):
    """Of obj and the meshes made from it, export and show just this mesh."""
    if getattr(mesh, "exportFlag", True) is False:
        mesh.exportFlag = True
    for other in (obj, getattr(obj, "tessellated", None),
                  getattr(obj, "tetrahedra", None)):
        if other is not None and other != mesh:
            replaceInExport(other)
            if FreeCAD.GuiUp:
                other.ViewObject.Visibility = False
    if FreeCAD.GuiUp:
        mesh.ViewObject.Visibility = True


class AddTetrahedronWidget(QtGui.QWidget):
    def __init__(self, objs):
        from .GmshUtils import TETRA_SEGMENTS

        super().__init__()
        self.setWindowTitle(translate("GDML", "Tetrahedra with Gmsh"))
        obj = objs[0]
        made = madeTetrahedra(obj)
        box = obj.Shape.BoundBox
        self.size = QtGui.QDoubleSpinBox()
        self.size.setDecimals(4)
        self.size.setRange(0.0001, 1e7)
        self.size.setSuffix(" mm")
        self.size.setValue(self.sizeFor(obj))
        self.size.setToolTip(translate(
            "GDML", "Largest size of an element. "
            "The default is a quarter of the longest side"))
        self.segments = QtGui.QSpinBox()
        self.segments.setRange(3, 360)
        self.segments.setValue(
            getattr(made, "meshSegments", 0) or TETRA_SEGMENTS)
        self.segments.setToolTip(translate(
            "GDML", "Least number of elements round a full circle. "
            "More follow curved faces better, but there are many more "
            "tetrahedra"))
        self.info = QtGui.QLabel()
        self.info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.buttonMesh = QtGui.QPushButton(translate("GDML", "Mesh"))
        # With several objects: whether each has its own size
        self.ownSize = QtGui.QCheckBox(
            translate("GDML", "Size to suit each object"))
        self.ownSize.setToolTip(translate(
            "GDML", "Untick it to use the element size above for all"))
        layout = QtGui.QFormLayout(self)
        if len(objs) > 1:
            names = [o.Label for o in objs]
            title = QtGui.QLabel(
                f"{len(objs)} objects: " + ", ".join(names[:5])
                + (", ..." if len(names) > 5 else ""))
            title.setWordWrap(True)
            title.setToolTip("\n".join(names))
            self.ownSize.toggled.connect(self.size.setDisabled)
            self.ownSize.setChecked(True)
        else:
            title = QtGui.QLabel(
                f"{obj.Label}: {box.XLength:.4g} x {box.YLength:.4g} x "
                f"{box.ZLength:.4g} mm")
        layout.addRow(title)
        layout.addRow(translate("GDML", "Element size"), self.size)
        if len(objs) > 1:
            layout.addRow("", self.ownSize)
        layout.addRow(translate("GDML", "Segments per circle"), self.segments)
        layout.addRow(self.buttonMesh)
        layout.addRow(self.info)
        if made is not None and len(objs) == 1:
            self.showSize(made)

    @staticmethod
    def sizeFor(obj):
        """The element size used last time, or else the default."""
        from .GmshUtils import tetraMeshSize

        size = getattr(madeTetrahedra(obj), "meshSize", None)
        return size.Value if size else tetraMeshSize(obj)

    def elementSize(self, obj):
        if self.ownSize.isChecked():
            return self.sizeFor(obj)
        return self.size.value()

    def showSize(self, tetra):
        from .GDMLMeshSize import meshSize, percent

        size = meshSize(tetra)
        text = (f"{size['elements']} tetrahedra, {size['points']} points\n"
                f"Edges {size['edgeMin']:.4g} to {size['edgeMax']:.4g} mm, "
                f"mean {size['edgeMean']:.4g} mm")
        if size["volumeChange"] is not None:
            text += (f"\nVolume {size['volume']:.6g} mm³, "
                     f"{percent(size['volumeChange'])} from the original")
        self.info.setText(text)


class AddTetrahedronTask:
    MANY = 5000         # ask first: slow in FreeCAD and in Geant4

    def __init__(self, objs):
        self.objs = objs
        self.form = AddTetrahedronWidget(objs)
        self.form.buttonMesh.clicked.connect(self.actionMesh)

    def getStandardButtons(self):
        btn = QtGui.QDialogButtonBox.Close
        return btn.value if hasattr(btn, 'value') else int(btn)

    def isAllowedAlterSelection(self):
        return True

    def isAllowedAlterView(self):
        return True

    def isAllowedAlterDocument(self):
        return True

    def tooMany(self, number):
        if number <= self.MANY:
            return False
        text = (f"This makes {number} tetrahedra. Each one is a volume in "
                f"Geant4, and FreeCAD will be slow with them.\n\n"
                f"For fewer, use a larger element size or fewer segments per "
                f"circle.\n\nMake them anyway?")
        return QtGui.QMessageBox.question(
            self.form, "Tetrahedra", text,
            QtGui.QMessageBox.Yes | QtGui.QMessageBox.No,
            QtGui.QMessageBox.No) != QtGui.QMessageBox.Yes

    def actionMesh(self):
        """Mesh all, ask if there are very many, then make the objects.
        One that fails does not stop the others."""
        from .GmshUtils import initialize, meshTetrahedra

        if not initialize():
            return
        ensureMaterials()
        segments = self.form.segments.value()
        meshes, failed = [], []
        progress = FreeCAD.Base.ProgressIndicator()
        progress.start("Tetrahedra", len(self.objs))
        try:
            for obj in self.objs:
                size = self.form.elementSize(obj)
                try:
                    tetra = meshTetrahedra(obj, size, segments)
                except Exception as e:      # Gmsh raises a plain Exception
                    failed.append(f"{obj.Label}: {e}")
                else:
                    if tetra:
                        meshes.append((obj, tetra, size))
                    else:
                        failed.append(f"{obj.Label}: Gmsh made no tetrahedra")
                progress.next()
        finally:
            progress.stop()
        total = sum(len(tetra) for _obj, tetra, _size in meshes)
        if self.tooMany(total):
            self.form.info.setText(f"Not made: {total} tetrahedra")
            return
        for obj, tetra, size in meshes:
            made = self.makeObject(obj, tetra)
            setGmshParms(
                made,
                ("App::PropertyLength", "meshSize", "Element size", size),
                ("App::PropertyInteger", "meshSegments",
                 "Segments per circle", segments))
            exportOnly(obj, made)
        if len(meshes) == 1:
            self.form.showSize(made)
        else:
            self.form.info.setText(
                f"{total} tetrahedra in {len(meshes)} objects")
        self.objs[0].Document.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        if failed:
            text = "Not cut into tetrahedra:\n" + "\n".join(failed)
            FreeCAD.Console.PrintError(text + "\n")
            QtGui.QMessageBox.warning(None, "Tetrahedron", text)

    def makeObject(self, obj, tetra):
        """Put the tetrahedra in the object made before, or in a new one."""
        from .GDMLObjects import GDMLTetrahedron, ViewProvider
        from .GDMLWorld import intoWorld

        made = madeTetrahedra(obj)
        if made is not None and not hasattr(obj, "tetrahedra"):
            # made before 2.2.23: link them
            obj.addProperty("App::PropertyLinkGlobal", "tetrahedra", "Base")
            obj.tetrahedra = made
        vol, placed = volumeForMesh(obj)
        if placed:
            # the volume has the placement of the solid
            place = obj.Shape.Placement.inverse()
            tetra = [[place.multVec(FreeCAD.Vector(*corner))
                      for corner in corners] for corners in tetra]
        if made is not None:
            made.Proxy.setTetra(made, tetra)
            if holderOf(made) != vol:
                # made by 2.2.27 or before, which did not give them a volume
                vol.addObject(made)
        else:
            made = vol.newObject("Part::FeaturePython",
                                 "GDMLTetrahedron_" + obj.Name)
            GDMLTetrahedron(made, tetra, "mm", getObjectMaterial(obj))
            ViewProvider(made.ViewObject)
            made.ViewObject.DisplayMode = "Wireframe"
        if not hasattr(obj, "tetrahedra"):
            obj.addProperty("App::PropertyLinkGlobal", "tetrahedra", "Base")
        obj.tetrahedra = made
        intoWorld(vol)
        return made


class TetrahedronFeature:
    """Cut the selected solids, and those in selected volumes and groups,
    into tetrahedra, with one panel for all of them."""

    def Activated(self):
        found = solidsToMesh(FreeCADGui.Selection.getSelection())
        objs = [obj for obj in found if obj.Shape.Solids]
        for obj in found:
            if obj not in objs:
                FreeCAD.Console.PrintWarning(
                    f"{obj.Label} is not cut into tetrahedra: it is not a "
                    f"solid\n")
        if not objs:
            if found:
                QtGui.QMessageBox.warning(
                    None, "Tetrahedron",
                    "Select a solid: " + ", ".join(o.Label for o in found)
                    + " is not one.")
            else:
                FreeCAD.Console.PrintWarning(
                    "Tetrahedron: there is no solid in the selection\n")
            return
        if FreeCADGui.Control.activeDialog():
            FreeCAD.Console.PrintWarning(
                "Tetrahedron: close the open task panel first\n")
            return
        FreeCADGui.Control.showDialog(AddTetrahedronTask(objs))

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_Tetrahedron",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_TessGroup", "Tetrahedron"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDML_TessGroup",
                "Cut the selected solids, or those in the selected volume or "
                "group, into tetrahedra with Gmsh"
            ),
        }


class OverlapsDialog(QtGui.QDialog):
    """What checkOverlaps() found.  A row that is clicked is selected in the
    document."""

    def __init__(self, found, number):
        from .GDMLOverlaps import HEADINGS, overlapRow

        super().__init__(FreeCADGui.getMainWindow())
        self.setWindowTitle(translate("GDML", "Check Overlaps"))
        self.found = found
        self.text = QtGui.QLabel(
            f"{len(found)} overlaps among {number} solids. Click one to "
            f"select its volumes." if found else
            f"No overlaps among {number} solids")
        if any(f["cause"] == "made by the facets" for f in found):
            self.text.setText(
                self.text.text() + "\nFor those made by the facets: select the "
                "parts, and use Gmsh Tessellate with Mesh touching objects "
                "together, or a smaller Accuracy.")
        self.table = QtGui.QTableWidget(len(found), len(HEADINGS))
        self.table.setHorizontalHeaderLabels(HEADINGS)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QtGui.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QtGui.QAbstractItemView.SelectRows)
        for r, f in enumerate(found):
            for c, text in enumerate(overlapRow(f)):
                self.table.setItem(r, c, QtGui.QTableWidgetItem(text))
        self.table.resizeColumnsToContents()
        self.table.itemSelectionChanged.connect(self.select)
        self.table.setVisible(bool(found))
        buttons = QtGui.QDialogButtonBox(QtGui.QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout = QtGui.QVBoxLayout(self)
        layout.addWidget(self.text)
        layout.addWidget(self.table)
        layout.addWidget(buttons)
        if found:
            width = sum(self.table.columnWidth(c)
                        for c in range(len(HEADINGS)))
            self.resize(min(width + 60, 1400), min(180 + 30 * len(found), 600))

    def select(self):
        FreeCADGui.Selection.clearSelection()
        for r in {i.row() for i in self.table.selectedItems()}:
            for obj in self.found[r]["objects"]:
                FreeCADGui.Selection.addSelection(obj)


class CheckOverlapsFeature:
    """Look for volumes that overlap: all in the world, or those selected."""

    def Activated(self):
        from .GDMLOverlaps import checkOverlaps, overlapRow

        doc = FreeCAD.ActiveDocument
        progress = FreeCAD.Base.ProgressIndicator()
        progress.start("Check Overlaps", 0)
        try:
            found, number = checkOverlaps(
                doc, FreeCADGui.Selection.getSelection(), step=progress.next)
        finally:
            progress.stop()
        if not number:
            QtGui.QMessageBox.information(
                None, "Check Overlaps", "There are no volumes to check.")
            return
        for f in found:
            volume, kind, other, depth, where, cause = overlapRow(f)
            FreeCAD.Console.PrintWarning(
                f"Check Overlaps: {volume} {kind} {other}: {depth} mm at "
                f"({where}) {cause}\n")
        if not found:
            FreeCAD.Console.PrintMessage(
                f"Check Overlaps: none among {number} solids\n")
        dlg = OverlapsDialog(found, number)
        (getattr(dlg, "exec", None) or dlg.exec_)()

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def GetResources(self):
        return {
            "Pixmap": "GDML_CheckOverlaps",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_TessGroup", "Check Overlaps"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDML_TessGroup",
                "Find volumes that overlap, which Geant4 cannot handle: of "
                "the selected volumes, or of all in the world"
            ),
        }


class MeshSizeDialog(QtGui.QDialog):
    def __init__(self, rows, headings):
        super().__init__(FreeCADGui.getMainWindow())
        self.setWindowTitle(translate("GDML", "Mesh Size"))
        self.table = QtGui.QTableWidget(len(rows), len(headings))
        self.table.setHorizontalHeaderLabels(headings)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QtGui.QAbstractItemView.NoEditTriggers)
        for r, row in enumerate(rows):
            for c, text in enumerate(row):
                self.table.setItem(r, c, QtGui.QTableWidgetItem(text))
        self.table.resizeColumnsToContents()
        buttons = QtGui.QDialogButtonBox(QtGui.QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout = QtGui.QVBoxLayout(self)
        layout.addWidget(self.table)
        layout.addWidget(buttons)
        width = sum(self.table.columnWidth(c) for c in range(len(headings)))
        self.resize(min(width + 60, 1400), min(150 + 30 * len(rows), 600))


class MeshSizeFeature:
    """Report the size of the selected meshes, or of all in the document."""

    def Activated(self):
        from .GDMLMeshSize import HEADINGS, meshObjects, meshRow, meshSize

        selected = FreeCADGui.Selection.getSelection()
        meshes = meshObjects(selected or FreeCAD.ActiveDocument.Objects)
        if not meshes:
            QtGui.QMessageBox.information(
                None, "Mesh Size",
                f"There is no mesh in the "
                f"{'selection' if selected else 'document'}: no tessellated "
                f"solid, tetrahedra or FreeCAD mesh.")
            return
        rows = [meshRow(meshSize(m)) for m in meshes]
        for row in rows:
            FreeCAD.Console.PrintMessage("Mesh Size: " + ", ".join(
                f"{h} {x}" for h, x in zip(HEADINGS, row)) + "\n")
        dlg = MeshSizeDialog(rows, HEADINGS)
        (getattr(dlg, "exec", None) or dlg.exec_)()

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def GetResources(self):
        return {
            "Pixmap": "GDML_MeshSize",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_TessGroup", "Mesh Size"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDML_TessGroup",
                "Number of elements, edge lengths and volume of the selected "
                "meshes, or of all in the document"
            ),
        }


class CycleFeature:
    def Activated(self):
        def toggle(obj):
            # print ("Toggle "+obj.Label)
            # print (obj.ViewObject.DisplayMode)
            # print (obj.ViewObject.Visibility)
            if obj.ViewObject.Visibility is False:
                try:
                    obj.ViewObject.DisplayMode = "Shaded"
                except:
                    print(obj.Label + " No Shaded")
                obj.ViewObject.Visibility = True
            else:
                if obj.ViewObject.DisplayMode == "Shaded":
                    obj.ViewObject.DisplayMode = "Wireframe"
                else:
                    obj.ViewObject.Visibility = False

        def cycle(obj):
            # print ("Toggle : "+ obj.Label)
            # print (dir(obj))
            # print("TypeId : "+str(obj.TypeId))
            if obj.TypeId == "App::Part":
                for i in obj.OutList:
                    # print(i)
                    # print(dir(i))
                    # print (i.TypeId)
                    if i.TypeId != "App::Origin":
                        cycle(i)
            elif obj.TypeId == "App::Origin":
                return
            # print obj.isDerivedFrom('App::DocumentObjectGroupPython')
            # Is this a genuine group i.e. Volumes
            # Not Parts with Groups i.e. GDMLPolycone
            elif obj.isDerivedFrom("App::DocumentObjectGroupPython"):
                # print "Toggle Group"
                for s in obj.Group:
                    # print s
                    cycle(s)

            # Cycle through display options
            elif hasattr(obj, "ViewObject"):
                toggle(obj)

            if hasattr(obj, "Base") and hasattr(obj, "Tool"):
                print("Boolean")
                cycle(obj.Base)
                cycle(obj.Tool)

        for obj in FreeCADGui.Selection.getSelection():
            # if len(obj.InList) == 0: # allowed only for for top level objects
            cycle(obj)

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_Cycle",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_CycleGroup", "Cycle Group"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDML_CycleGroup", "Cycle Object and all children display"
            ),
        }

def getParent(obj):
    parent = None
    if hasattr(obj, "InList"):
        if len(obj.InList) > 0:
            parent = obj.InList[0]
    return parent


def expandFunction(obj, eNum):
    from .importGDML import expandVolume
    from .PhysVolDict import physVolDict

    if 'volDict' not in globals():
        volDict = physVolDict()
        volDict.reBuild()

    print("Expand Function")
    # Get original volume name i.e. loose _ or _nnn
    name = obj.Label[13:]
    if hasattr(obj, "VolRef"):
        volRef = obj.VolRef
    else:
        volRef = name
    if obj.TypeId != "App::Link":
        expandVolume(FreeCAD.ActiveDocument, volDict, obj, volRef, eNum, 3)
        obj.Label = name


def recomputeVol(obj):
    if hasattr(obj, "OutList"):
        for o in obj.OutList:
            o.recompute()
        obj.recompute()


def replaceObj(obj, newObj):
    """ Need to handle situation that old Obj had Links
    """
    if newObj is not None:
        print(f"Replace Object old {obj.Name} new {newObj.Name}")
        if hasattr(obj, "InList"):
            print(f"Obj {obj.Name} InList {obj.InList}")
            #saveInList = obj.InList
            print(f"Attempt at updating newObj InList")
            newObj.InList.append(obj.InList)
    # inExprs = []
    #inobjs = [o for o in obj.InList]
    #for inobj in inobjs:
    #    for expr in inobj.ExpressionEngine:
    #        if prop in expr[1]:
    #            inExprs.append(tuple([inobj, expr[0], expr[1]]))
    #for inExpr in inExprs:
    #        inExpr[0].setExpression(inExpr[1], inExpr[2].replace(prop,newName))
            

def expandBrepStepObj(obj, processType):
    # Used by expand and expand Max
    from .importGDML import processXMLDefines, processXMLMaterials, processXMLSolids, processXMLStruct

    processLabels = ["", "Brep", "Step"]
    print(f"Expand processLabels[processType] Obj {obj.Name} Path{obj.path}")
    parent = getParent(obj)
    # pathDet = os.path.split(obj.path)
    #print(f"Directory is {pathDet[0]} fileName{pathDet[1].split('.')[0]}")
    xmlPath = obj.path.split(".")[0]
    print(f"Parents {obj.Parents} xml Path {xmlPath}")
    doc = FreeCAD.ActiveDocument
    processXMLDefines(doc, xmlPath + '_define.xml')
    processXMLMaterials(doc, xmlPath + '_materials.xml')
    xml_solids = processXMLSolids(doc, xmlPath + '_solids.xml')
    newObj = processXMLStruct(doc, parent, xmlPath + '_struct.xml', xml_solids, processType)
    if newObj is not None:
        replaceObj(obj, newObj)
        print(f"Remove Object {obj.Name}")
        doc.removeObject(obj.Name)
        # Updates need to be parent ?
        return parent
    else:
        print(f"newObj is None")
        doc.removeObject(obj.Name)
        return obj    

class ExpandFeature:
    def Activated(self):

        print("Expand Feature")
        for obj in FreeCADGui.Selection.getSelection():
            # if len(obj.InList) == 0: # allowed only for for top level objects
            #   add check for Part i.e. Volume
            print("Selected")
            print(obj.Label[:13])
            if obj.TypeId == "Part::FeaturePython":
                if hasattr(obj,"Proxy"):
                    if hasattr(obj.Proxy,"Type"):
                        if obj.Proxy.Type == "GDMLPartBrep":
                            obj = expandBrepStepObj(obj, 2)

                        elif obj.Proxy.Type == "GDMLPartStep":
                            obj = expandBrepStepObj(obj, 3)

            elif obj.Label[:13] == "NOT_Expanded_":
                expandFunction(obj, 0)
            elif obj.Label[:5] == "Link_":
                if hasattr(obj, "LinkedObject"):
                    if obj.LinkedObject.Label[0:13] == "NOT_Expanded_":
                        expandFunction(obj.LinkedObject, 0)
            print(f"Recompute {obj.Name}")
            recomputeVol(obj)


    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_Expand_One",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_Expand_One", "Expand Function"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDML_Expand_One", "Expand Function"
            ),
        }


class ExpandMaxFeature:
    def Activated(self):

        for obj in FreeCADGui.Selection.getSelection():
            # if len(obj.InList) == 0: # allowed only for for top level objects
            #  add check for Part i.e. Volume
            print("Selected")
            print(obj.Label[:13])
            if obj.TypeId == "Part::FeaturePython":
                if hasattr(obj,"Proxy"):
                    if hasattr(obj.Proxy,"Type"):
                        if obj.Proxy.Type == "GDMLPartBrep":
                            obj = expandBrepStepObj(obj, 1)

                        elif obj.Proxy.Type == "GDMLPartStep":
                            obj = expandBrepStepObj(obj, 1)

                        FreeCAD.ActiveDocument.recompute()
                        return

            elif obj.Label[:13] == "NOT_Expanded_":
                expandFunction(obj, -1)
            elif obj.Label[:5] == "Link_":
                if hasattr(obj, "LinkedObject"):
                    if obj.LinkedObject.Label[0:13] == "NOT_Expanded_":
                        expandFunction(obj.LinkedObject, -1)
            print(f"Recompute {obj.Name}")
            recomputeVol(obj)

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_Expand_Max",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_Expand_Max", "Max Expand Function"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDML_Expand_Max", "Max Expand Function"
            ),
        }


def getWorldVol():
    from .GDMLWorld import findWorldVol

    if FreeCAD.ActiveDocument is not None:
        return findWorldVol(FreeCAD.ActiveDocument)


class ResetWorldFeature:
    def Activated(self):
        from .GDMLWorld import resetWorld

        try:
            box = resetWorld(FreeCAD.ActiveDocument)
        except ValueError as e:
            FreeCAD.Console.PrintWarning(f"Reset World: {e}\n")
            QtGui.QMessageBox.warning(None, "Reset World", str(e))
            return
        FreeCAD.Console.PrintMessage(
            f"Reset World: {box.Label} is {box.x:.6g} x {box.y:.6g} x "
            f"{box.z:.6g} {box.lunit}\n")
        FreeCADGui.SendMsgToActiveView("ViewFit")

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_ResetWorld",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_ResetWorld", "Resize World to contain all volumes"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDML_ResetWorld", "Resize World to contain all volumes"
            ),
        }


class CompoundFeature:
    def Activated(self):

        from .exportGDML import checkGDML
        import ObjectsFem

        def findMaterial(group, name):
            """The material called name, also if it is in a group (Geant4)"""
            for n in group.OutList:
                if n.Label == name and hasattr(n, "density"):
                    return n
                found = findMaterial(n, name)
                if found is not None:
                    return found

        def density(n):
            """Of the GDML material, for FEM: Dvalue is in g/cm3 or Dunit"""
            if hasattr(n, "Dvalue"):
                unit = getattr(n, "Dunit", "") or "g/cm3"
                try:
                    q = FreeCAD.Units.Quantity(
                        f"{n.Dvalue} {unit.replace('cm3', 'cm^3')}"
                        .replace("m3", "m^3"))
                    return f"{q.getValueAs('kg/m^3').Value} kg/m^3"
                except Exception as e:
                    FreeCAD.Console.PrintWarning(
                        f"Density of {n.Label}: {e}\n")
            return f"{n.density} kg/m^3"

        def allocateMaterial(doc, analObj, materials, material):
            n = findMaterial(materials, material)
            if n is None:
                FreeCAD.Console.PrintWarning(
                    f"Material {material} not found: not in the analysis\n")
                return
            matObj = ObjectsFem.makeMaterialSolid(doc, material)
            mat = matObj.Material
            mat["Name"] = material
            mat["Density"] = density(n)
            mat["ThermalConductivity"] = str(n.conduct) + " W/m/K"
            mat["ThermalExpansionCoefficient"] = str(n.expand) + " m/m/K"
            mat["SpecificHeat"] = str(n.specific) + " J/kg/K"
            matObj.Material = mat
            analObj.addObject(matObj)

        def addMaterials(matList, obj):
            """The materials of the solids in obj, each once"""
            if checkGDML(obj) and hasattr(obj, "material"):
                if obj.material not in matList:
                    matList.append(obj.material)
            elif hasattr(obj, "OutList"):
                for i in obj.OutList:
                    addMaterials(matList, i)

        def myaddCompound(obj, count):
            # count == 0 World Volume
            print("Add Compound " + obj.Label)
            doc = obj.Document
            # The volumes in obj, not the solids in them: a compound takes the
            # place of a volume into account, but not that of the volume that
            # a solid is in, so all solids ended up at the origin.
            parts = [o for o in obj.Group
                     if o.TypeId in ("App::Part", "App::Link")]
            if count != 0:           # the solid of the world is left out
                parts = [o for o in obj.Group if checkGDML(o)] + parts
            if not parts:
                FreeCAD.Console.PrintError(
                    f"{obj.Label} has no volumes for a compound\n")
                return
            matList = []
            for p in parts:
                addMaterials(matList, p)
            analysis_object = ObjectsFem.makeAnalysis(doc, "Analysis")
            for m in matList:
                allocateMaterial(doc, analysis_object, doc.Materials, m)
            comp = obj.newObject("Part::Compound", "Compound")
            comp.Links = parts
            doc.recompute()

        objs = FreeCADGui.Selection.getSelection()
        # if len(obj.InList) == 0: # allowed only for for top level objects
        print(len(objs))
        if len(objs) > 0:
            obj = objs[0]
            if obj.TypeId == "App::Part":
                myaddCompound(obj, len(obj.InList))

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        return {
            "Pixmap": "GDML_Compound",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_Compound", "Add compound to Volume"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "GDML_Compound", "Add a Compound of Volume"
            ),
        }


class MigrateReactorSubGroupsFeature:
    """Repair documents saved before the ReactorMaterials sub-group fix.

    Moves reactor isotopes/elements that were incorrectly placed at the top
    level of the 'Isotopes'/'Elements' groups into 'ReactorMaterials'
    sub-groups, so that GDML export no longer emits them.
    """

    def Activated(self):
        from .importGDML import migrateReactorSubGroups
        n_iso, n_elem = migrateReactorSubGroups()
        msg = (f"Migration complete: {n_iso} isotope(s), "
               f"{n_elem} element(s) moved to ReactorMaterials sub-groups.")
        print(msg)
        from PySide import QtWidgets
        QtWidgets.QMessageBox.information(None, "Migrate Reactor Sub-Groups", msg)

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def GetResources(self):
        return {
            "Pixmap": "GDML_Compound",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "MigrateReactorSubGroups", "Migrate Reactor Sub-Groups"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "MigrateReactorSubGroups",
                "Move reactor isotopes/elements from top-level groups into "
                "ReactorMaterials sub-groups (fixes documents saved before "
                "the sub-group structure was introduced)",
            ),
        }


# --------------------------------------------------------------------------
# Shapes2GDML : analyse a selected shape and convert to GDML
# --------------------------------------------------------------------------


class AnalyseShapeDialog(QtGui.QDialog):
    """Analyse selected object(s) and offer conversion actions."""

    def __init__(self, objs):
        super().__init__(FreeCADGui.getMainWindow())
        self.objs = objs
        self.setWindowTitle("Analyse Shape → GDML")
        self.resize(620, 500)
        lay = QtGui.QVBoxLayout(self)
        self.report = QtGui.QTextEdit()
        self.report.setReadOnly(True)
        try:
            self.report.setFontFamily("Monospace")
        except Exception:
            pass
        lay.addWidget(self.report)
        row = QtGui.QHBoxLayout()
        self.btnNative = QtGui.QPushButton("Convert to Native")
        self.btnCSG = QtGui.QPushButton("Recover CSG")
        self.btnTess = QtGui.QPushButton("Tessellate")
        self.btnClose = QtGui.QPushButton("Close")
        for b in (self.btnNative, self.btnCSG, self.btnTess, self.btnClose):
            row.addWidget(b)
        lay.addLayout(row)
        self.btnNative.clicked.connect(self.onNative)
        self.btnCSG.clicked.connect(self.onCSG)
        self.btnTess.clicked.connect(self.onTess)
        self.btnClose.clicked.connect(self.accept)
        self._recovered = []
        self._csg_mode = False
        self._runAnalysis()

    def _log(self, text):
        self.report.append(text)
        FreeCAD.Console.PrintMessage(text + "\n")

    def _gather(self):
        """Return [(owner, solid), ...] for every solid under the selection,
        recursing into containers (App::Part / Std_Part / compounds that carry
        no direct solids) so Part::Compound and grouped imports work too."""
        pairs = []
        visited = set()

        def rec(obj):
            if id(obj) in visited:
                return
            visited.add(id(obj))
            shape = getattr(obj, "Shape", None)
            if shape is not None and not shape.isNull():
                if shape.Solids:
                    for sol in shape.Solids:
                        pairs.append((obj, sol))
                    return
                # Compound of closed shells but no Solids: solidify each shell.
                made = False
                for sh in shape.Shells:
                    try:
                        sol = Part.Solid(sh)
                        if not sol.isNull():
                            pairs.append((obj, sol))
                            made = True
                    except Exception:
                        pass
                if made:
                    return
            for child in (getattr(obj, "Group", None)
                          or getattr(obj, "OutList", None) or []):
                if child is not obj:
                    rec(child)

        for o in self.objs:
            rec(o)
        return pairs

    def _eachSolid(self):
        return self._gather()

    def _runAnalysis(self):
        from freecad.gdml import shapeAnalysis
        self.report.clear()
        pairs = self._gather()
        if not pairs:
            self.report.append(
                "No solids found in selection (empty container or no Shape)."
            )
            self._setButtonStates([])
            return
        by_owner, order = {}, []
        for owner, sol in pairs:
            if owner not in by_owner:
                by_owner[owner] = []
                order.append(owner)
            by_owner[owner].append(sol)
        verdicts = []
        for owner in order:
            sols = by_owner[owner]
            st = getattr(getattr(owner, "Shape", None), "ShapeType", "-")
            self.report.append(
                "Object: " + owner.Label + " (" + owner.Name + ")  shape="
                + str(st) + "  solids=" + str(len(sols))
            )
            for i, sol in enumerate(sols):
                info = shapeAnalysis.analyse_solid(sol, i)
                hist = ", ".join(f"{k}:{v}" for k, v in sorted(info["hist"].items()))
                self.report.append(
                    f"    Solid {i}: {info['n_faces']} faces [{hist}]  "
                    f"primitive={info['primitive'] or '-'}  "
                    f"verdict={info['verdict']}"
                )
                verdicts.append(info["verdict"])
            self.report.append("")
        self._setButtonStates(verdicts)

    def _setButtonStates(self, verdicts):
        """Enable actions by scan verdict: Convert-to-Native only when every
        solid maps directly to a GDML primitive; Recover-CSG when there is a
        composite analytic solid to decompose; Tessellate whenever there is a
        solid (universal fallback)."""
        has_solid = len(verdicts) > 0
        all_native = has_solid and all(v == "primitive" for v in verdicts)
        any_csg = any(v == "analytic" for v in verdicts)
        self.btnNative.setEnabled(all_native)
        self.btnCSG.setEnabled(any_csg)
        self.btnTess.setEnabled(has_solid)
        self.btnNative.setToolTip(
            "" if all_native else
            "Enabled only when every solid maps directly to a GDML primitive "
            "(box / tube / cone)."
        )
        self.btnCSG.setToolTip(
            "Decompose composite analytic solids into a body + array/multiUnion "
            "of holes." if any_csg else
            "No composite analytic solids to recover."
        )
        self.btnTess.setToolTip("Tessellate (universal fallback).")
        actions = []
        if all_native:
            actions.append("Convert-to-Native")
        if any_csg:
            actions.append("Recover-CSG")
        if has_solid:
            actions.append("Tessellate")
        self.report.append("")
        self.report.append("  Available actions: " + (", ".join(actions) or "none"))

    def onNative(self):
        from freecad.gdml import BRepdeconstruction as brep
        doc = FreeCAD.ActiveDocument
        if self._csg_mode and self._recovered:
            built = 0
            for structure in self._recovered:
                try:
                    nb = structure.get("name_base", "GDML_Solid")
                    if brep._build_subtraction_tree(doc, structure, nb) is not None:
                        built += 1
                except Exception as exc:
                    self._log(f"  [native/csg] build failed: {exc}")
            doc.recompute()
            self._log(
                f"[Shapes2GDML] Convert to Native (CSG): built {built} "
                "subtraction solid(s). Body = native primitive if the filled "
                "envelope is one, else a tessellated de-bossed core; bosses and "
                "holes are kept as native cylinders."
            )
            return
        made = tried = 0
        for obj, sol in self._eachSolid():
            tried += 1
            try:
                if brep.deconstruct_solid(doc, sol) is not None:
                    made += 1
            except Exception as exc:
                self._log(f"  [native] solid failed: {exc}")
        doc.recompute()
        self._log(
            f"[Shapes2GDML] Convert to Native: {made}/{tried} solid(s) produced "
            "a GDML primitive (others need CSG or tessellation)."
        )

    def onCSG(self):
        from freecad.gdml import BRepdeconstruction as brep
        doc = FreeCAD.ActiveDocument
        self._recovered = []
        self._namecount = {}
        analysed = tried = 0
        for obj, sol in self._eachSolid():
            tried += 1
            hist = brep._face_type_histogram(sol)
            try:
                res = brep.recover_csg_tree(doc, sol, hist)
            except Exception as exc:
                self._log(f"  [csg] solid failed: {exc}")
                res = None
            if res is not None:
                analysed += 1
                self.report.append(res["report"])
                base = "GDML_" + getattr(obj, "Label", "Solid")
                seen = self._namecount.get(base, 0)
                self._namecount[base] = seen + 1
                res["name_base"] = base if seen == 0 else base + "_" + str(seen)
                self._recovered.append(res)
        if self._recovered:
            self._csg_mode = True
            self.btnNative.setEnabled(True)
            self.btnNative.setToolTip(
                "Build the CSG-recovered structure (body minus holes) as native "
                "GDML objects."
            )
        self._log(
            f"[Shapes2GDML] Recover CSG: analysed {analysed}/{tried} solid(s); "
            "hierarchy printed above. Convert to Native is now enabled to build "
            "the recovered structure."
        )

    def onTess(self):
        try:
            FreeCADGui.Selection.clearSelection()
            for obj in self.objs:
                FreeCADGui.Selection.addSelection(obj)
            FreeCADGui.runCommand("TessellateCommand", 0)
            self._log("[Shapes2GDML] Tessellate: handed off to TessellateCommand.")
        except Exception as exc:
            self._log(f"[Shapes2GDML] Tessellate failed: {exc}")


class AnalyseShapeFeature:
    def Activated(self):
        sel = FreeCADGui.Selection.getSelection()
        if not sel:
            FreeCAD.Console.PrintWarning(
                "[Shapes2GDML] Select one or more objects with a Shape first.\n"
            )
            return
        dlg = AnalyseShapeDialog(sel)
        (getattr(dlg, "exec", None) or dlg.exec_)()

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def GetResources(self):
        return {
            "Pixmap": "GDMLAnalyseShape",
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "Shapes2GDML", "Analyse Shape → GDML"
            ),
            "ToolTip": QtCore.QT_TRANSLATE_NOOP(
                "Shapes2GDML",
                "Analyse selected shape(s) and convert to GDML "
                "(native primitive / CSG / tessellate)",
            ),
        }


FreeCADGui.addCommand("CycleCommand", CycleFeature())
FreeCADGui.addCommand("AnalyseShapeCommand", AnalyseShapeFeature())
FreeCADGui.addCommand("ExpandCommand", ExpandFeature())
FreeCADGui.addCommand("ExpandMaxCommand", ExpandMaxFeature())
FreeCADGui.addCommand("ResetWorldCommand", ResetWorldFeature())
FreeCADGui.addCommand("MigrateReactorSubGroupsCommand", MigrateReactorSubGroupsFeature())
FreeCADGui.addCommand("ColourMapCommand", ColourMapFeature())
FreeCADGui.addCommand("AddMaterialCommand", AddMaterialFeature())
FreeCADGui.addCommand("SetMaterialCommand", SetMaterialFeature())
FreeCADGui.addCommand("SetSensDetCommand", SetSensDetFeature())
FreeCADGui.addCommand("SetSkinSurfaceCommand", SetSkinSurfaceFeature())
FreeCADGui.addCommand("SetBorderSurfaceCommand", SetBorderSurfaceFeature())
FreeCADGui.addCommand("atVertexCommand", atVertexFeature())
FreeCADGui.addCommand("BooleanCutCommand", BooleanCutFeature())
FreeCADGui.addCommand(
    "BooleanIntersectionCommand", BooleanIntersectionFeature()
)
FreeCADGui.addCommand("BooleanUnionCommand", BooleanUnionFeature())
FreeCADGui.addCommand("BoxCommand", BoxFeature())
FreeCADGui.addCommand("EllipsoidCommand", EllispoidFeature())
FreeCADGui.addCommand("ElTubeCommand", ElliTubeFeature())
FreeCADGui.addCommand("ConeCommand", ConeFeature())
FreeCADGui.addCommand("SphereCommand", SphereFeature())
FreeCADGui.addCommand("TorusCommand", TorusFeature())
FreeCADGui.addCommand("TrapCommand", TrapFeature())
FreeCADGui.addCommand("TubeCommand", TubeFeature())
FreeCADGui.addCommand("CutTubeCommand", CutTubeFeature())
FreeCADGui.addCommand("PolyHedraCommand", PolyHedraFeature())
FreeCADGui.addCommand("AddCompound", CompoundFeature())
class AddMinTessellateQuadTask(AddMinTessellateTask):
    """Like AddMinTessellateTask but sets keepQuads=True on the new object.

    All quads produced by Gmsh are kept as-is (no flatness check / tri
    fallback).  The Coin3D display reads proxy.vertex/facets directly, so
    non-planar quads display correctly.  GDML export likewise reads
    vertex/facets directly, and writes each quad as two triangles.
    """

    def actionMesh(self):
        # Delegate to the parent implementation which creates the tessellated
        # object and calls processMesh.
        super().actionMesh()
        # After the object is created, flip keepQuads on.
        tess = self.tess
        if tess is None and hasattr(self.obj, "tessellated"):
            tess = self.obj.tessellated
        if tess is not None and hasattr(tess, "keepQuads"):
            tess.keepQuads = True
            # Re-drive display so the Coin3D VP fires (BRep not built).
            if hasattr(tess, "Proxy") and hasattr(tess.Proxy, "createGeometry"):
                tess.Proxy.createGeometry(tess)
            print(f"[GDML] keepQuads=True set on {tess.Label}")


class TessGmshMinQuadFeature(GmshMinDisabled):
    """Gmsh Min Tessellate — keep all quads (no non-planar split to triangles).

    Produces the same STL → recombine mesh as Gmsh Min, but skips the BRep
    flatness check entirely.  On export each quad becomes two triangles.
    Coin3D display uses
    proxy.vertex/facets directly, so non-planar quads display correctly.
    """

    def Activated(self):
        print("Action Gmsh Min Quad Activated")
        for obj in FreeCADGui.Selection.getSelection():
            obj = gmshOriginal(obj)
            if obj is None:
                return
            if hasattr(obj, "Shape") and obj.TypeId != "App::Part":
                if FreeCADGui.Control.activeDialog() is False:
                    panel = AddMinTessellateQuadTask(obj)
                    FreeCADGui.Control.showDialog(panel)
                else:
                    print("Already an Active Task")
            return

    def GetResources(self):
        return {
            "Pixmap": "GDML_Tess_Gmsh_Min",   # reuse existing icon
            "MenuText": QtCore.QT_TRANSLATE_NOOP(
                "GDML_TessGroup", "Gmsh Min Quad & Tessellate"
            ),
            "ToolTip": self.TOOLTIP,
        }


FreeCADGui.addCommand("TessellateCommand", TessellateFeature())
FreeCADGui.addCommand("TessellateGmshCommand", TessellateGmshFeature())
FreeCADGui.addCommand("DecimateCommand", DecimateFeature())
FreeCADGui.addCommand("Mesh2TessGroupCommand", Mesh2TessGroup())
#FreeCADGui.addCommand("RecombineCommand", RecombineFeature())
FreeCADGui.addCommand("Mesh2TessCommand", Mesh2TessFeature())
FreeCADGui.addCommand("Tess2MeshCommand", Tess2MeshFeature())
FreeCADGui.addCommand("TetrahedronCommand", TetrahedronFeature())
FreeCADGui.addCommand("MeshSizeCommand", MeshSizeFeature())
FreeCADGui.addCommand("CheckOverlapsCommand", CheckOverlapsFeature())
FreeCADGui.addCommand("SetScaleCommand", SetScaleFeature())
