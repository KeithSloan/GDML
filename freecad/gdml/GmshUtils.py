# **************************************************************************
# *                                                                        *
# *   Copyright (c) 2017 Keith Sloan <keithsloan52@icloud.com>              *
# *             (c) Dam Lambert 2020                                          *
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

import os
import sys
import FreeCAD

__title__ = "FreeCAD GDML Workbench - Gmsh Utils"
__author__ = "Keith Sloan"
__url__ = ["http://www.freecadweb.org"]

"""
This Script includes the GUI Commands of the GDML module
"""

# Gmsh must be installed for the same Python interpreter that FreeCAD uses.
# If the import below fails, install gmsh with FreeCAD's Python, e.g.:
#   /path/to/freecad-python -m pip install gmsh
# The Python version in use is reported in the ImportError message below.

_py_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"


def _findPython():
    """
    Path of the Python interpreter that belongs to this FreeCAD.

    Inside FreeCAD sys.executable is often the FreeCAD binary itself
    (e.g. .../Contents/Resources/bin/freecad), which cannot run
    "-m pip", so look for the interpreter shipped next to it.
    """
    exe = sys.executable or ""
    if os.path.basename(exe).lower().startswith("python"):
        return exe
    major, minor = sys.version_info[:2]
    folders = [os.path.dirname(exe), os.path.join(sys.prefix, "bin"), sys.prefix]
    names = [f"python{major}.{minor}", f"python{major}", "python", "python.exe"]
    for folder in folders:
        for name in names:
            path = os.path.join(folder, name)
            if folder and os.path.isfile(path):
                return path
    return f"/path/to/FreeCAD/python{major}.{minor}"


_py_executable = _findPython()


def _bundledGmshVersion():
    """
    Version of the Gmsh library shipped with FreeCAD, e.g. "4.15.2",
    or None. Taken from the library file name, so it may be just "4.15".
    """
    import glob
    import re

    found = []
    for folder in ("lib", "bin", os.path.join("Library", "bin")):
        pattern = os.path.join(glob.escape(sys.prefix), folder, "*gmsh*")
        for path in glob.glob(pattern):
            match = re.match(
                r"(?:lib)?gmsh(?:\.so)?[.-](\d+\.\d+(?:\.\d+)?)(?:\.dylib|\.dll)?$",
                os.path.basename(path),
            )
            if match:
                found.append(match.group(1))
    return max(found, key=len) if found else None


def _addonPackageDir():
    """FreeCAD's per-user pip folder for this Python, if it is on sys.path."""
    name = f"py{sys.version_info.major}{sys.version_info.minor}"
    for path in sys.path:
        head, tail = os.path.split(os.path.normpath(path))
        if tail == name and os.path.basename(head) == "AdditionalPythonPackages":
            return path
    return None


def gmshInstallCommand():
    """
    pip command that installs a gmsh module suited to this FreeCAD.

    When FreeCAD ships the Gmsh library the module must match its version,
    and goes in the per-user package folder: a plain install would write
    pip's own copy of the library over FreeCAD's.
    """
    version = _bundledGmshVersion()
    target = _addonPackageDir() if version else None
    if version is None:
        spec = "gmsh<5"  # Gmsh 5 is untested with this workbench
    elif version.count(".") == 2:
        spec = f"gmsh=={version}"
    else:
        spec = f"gmsh=={version}.*"
    command = f'"{_py_executable}" -m pip install '
    if target:
        # No --upgrade: with --target it replaces the shared bin and share
        # folders, removing files that belong to other packages.
        command += f'--target "{target}" '
    else:
        command += "--upgrade "
    return command + f'"{spec}"'


def _reportGmshProblem(text):
    """Report View always, plus a dialog when the GUI is up."""
    FreeCAD.Console.PrintError(f"[GmshUtils] {text}\n")
    if FreeCAD.GuiUp:
        from PySide import QtCore, QtWidgets

        box = QtWidgets.QMessageBox()
        box.setIcon(QtWidgets.QMessageBox.Warning)
        box.setWindowTitle("Gmsh not available")
        box.setText(text)
        box.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        box.exec_() if hasattr(box, "exec_") else box.exec()


try:
    import gmsh
    import numpy as np
    _GMSH_AVAILABLE = True
except ImportError as _gmsh_import_error:
    _GMSH_AVAILABLE = False
    FreeCAD.Console.PrintError(
        f"[GmshUtils] Failed to import gmsh: {_gmsh_import_error}\n"
        f"  FreeCAD is running Python {_py_version} ({_py_executable})\n"
        f"  Install gmsh for this Python:\n"
        f"    {gmshInstallCommand()}\n"
    )


def check_python_version_match():
    """
    Verify that the gmsh package is installed for the same Python that
    FreeCAD is running.

    Mismatches are easy to create on systems with multiple Python
    installations (e.g. Homebrew Python 3.13 alongside FreeCAD's Python
    3.11).  Because gmsh is a pure-Python wrapper that loads a shared
    library via ctypes, ``import gmsh`` can succeed even when the package
    was installed for a different Python version — failures only appear
    later, at gmsh.initialize() or when the mesh API is called.

    Strategy: the gmsh install path normally embeds the Python version
    (e.g. ``.../python3.11/site-packages/gmsh.py``).  We extract that
    and compare it to sys.version_info.

    Returns True if the versions match or cannot be determined from the
    path, False if a mismatch is detected.
    """
    if not _GMSH_AVAILABLE:
        return False  # already reported at import time

    import re

    fc_major = sys.version_info.major
    fc_minor = sys.version_info.minor

    gmsh_file = getattr(gmsh, '__file__', '') or ''

    # Match patterns like:  python3.11/  python3/  python311/
    match = re.search(r'[/\\]python(\d)\.?(\d{0,2})[/\\]', gmsh_file, re.IGNORECASE)
    if match:
        gmsh_major = int(match.group(1))
        gmsh_minor_str = match.group(2)
        gmsh_minor = int(gmsh_minor_str) if gmsh_minor_str else None

        version_ok = (gmsh_major == fc_major and
                      (gmsh_minor is None or gmsh_minor == fc_minor))

        if not version_ok:
            gmsh_ver = (f"{gmsh_major}"
                        + (f".{gmsh_minor}" if gmsh_minor is not None else ""))
            FreeCAD.Console.PrintError(
                f"[GmshUtils] Python version MISMATCH detected:\n"
                f"  FreeCAD is running Python {fc_major}.{fc_minor}"
                f" ({_py_executable})\n"
                f"  gmsh appears to be installed for Python {gmsh_ver}"
                f" ({gmsh_file})\n"
                f"  Gmsh operations will likely fail."
                f" Reinstall gmsh for FreeCAD's Python:\n"
                f"    {gmshInstallCommand()}\n"
            )
            return False
        else:
            FreeCAD.Console.PrintMessage(
                f"[GmshUtils] Python version OK:"
                f" FreeCAD Python {fc_major}.{fc_minor},"
                f" gmsh installed for Python {fc_major}.{fc_minor}\n"
            )
            return True
    else:
        # Path contains no Python version string — report and continue.
        FreeCAD.Console.PrintMessage(
            f"[GmshUtils] FreeCAD Python {_py_version} —"
            f" gmsh location: {gmsh_file}"
            f" (Python version not extractable from path)\n"
        )
        return True


def Gmsh(obj):
    # Uses FreeCAD FEM
    import ObjectsFem
    from femmesh.gmshtools import GmshTools

    doc = FreeCAD.ActiveDocument
    print("Action Tessellate Mesh")
    femmesh_obj = ObjectsFem.makeMeshGmsh(doc, obj.Name + "_Mesh")
    femmesh_obj.Part = obj
    femmesh_obj.Algorithm2D = "DelQuad"
    doc.recompute()
    gm = GmshTools(femmesh_obj)
    error = gm.create_mesh()
    print(error)
    doc.recompute()


def initialize():
    """
    Start Gmsh and set the default options.

    Returns True when Gmsh is ready. On False the problem has already been
    reported and the caller must not make any further gmsh calls.
    """
    if not _GMSH_AVAILABLE:
        _reportGmshProblem(
            f"The gmsh Python library could not be loaded by FreeCAD's "
            f"Python {_py_version}.\n\n"
            f"Install it from a terminal, then restart FreeCAD:\n\n"
            f"{gmshInstallCommand()}"
        )
        return False
    check_python_version_match()
    print(f"[GmshUtils] FreeCAD Python {_py_version} — Gmsh API {gmsh.GMSH_API_VERSION}")
    try:
        if not gmsh.isInitialized():    # it stays so until FreeCAD is closed
            gmsh.initialize()
    except Exception as e:
        _reportGmshProblem(
            f"Gmsh initialize failed: {e}\n\n"
            f"The Gmsh shared library must be accessible to FreeCAD's Python."
        )
        return False
    gmsh.clear()
    gmsh.option.setNumber("Mesh.Algorithm3D", 1)
    gmsh.option.setNumber("Mesh.Algorithm", 6)
    # gmsh.option.setNumber("Geometry.OCCFixDegenerated", 1)
    gmsh.option.setNumber("Mesh.SaveGroupsOfNodes", 1)
    gmsh.option.setNumber("Mesh.SaveAll", 0)
    # gmsh.clear() keeps options, so undo any earlier quad meshing
    gmsh.option.setNumber("Mesh.RecombineAll", 0)
    gmsh.option.setNumber("Mesh.RecombinationAlgorithm", 1)  # Gmsh default
    # gmsh.option.setNumber("Mesh.OptimizeNetgen", 1)
    # Netgen crashes
    try:
        threads = max(1, os.cpu_count() - 2)
    except:
        threads = 1
    threads = 1
    print("Gmsh to use " + str(threads) + " threads")
    gmsh.option.setNumber("Mesh.MaxNumThreads2D", threads)
    gmsh.option.setNumber("Mesh.MaxNumThreads3D", threads)
    gmsh.option.setString("Geometry.OCCTargetUnit", "mm")
    import tempfile
    gmsh.option.setString(
        "General.ErrorFileName",
        os.path.join(tempfile.gettempdir(), "gdml_gmsh_error.log"),
    )
    gmsh.option.setNumber("General.Terminal", 1)
    # These are overridden per-object by the dialog / meshObject() call.
    # Set large sentinel values so they never silently constrain the mesh
    # when the caller supplies its own characteristic lengths.
    gmsh.option.setNumber("Mesh.CharacteristicLengthMax", 1e9)
    gmsh.option.setNumber("Mesh.CharacteristicLengthFromCurvature", 1e9)
    gmsh.option.setNumber("Mesh.CharacteristicLengthMin", 1.0)
    gmsh.option.setNumber("Mesh.CharacteristicLengthFromPoints", 1e9)
    return True


def maxCord(bbox):
    maxList = [bbox.XLength, bbox.YLength, bbox.ZLength]
    # print(maxList)
    return max(maxList)


def getMeshLen(obj):
    if hasattr(obj, "Shape"):
        bbox = obj.Shape.BoundBox

    elif hasattr(obj, "Mesh"):
        bbox = obj.Mesh.BoundBox
    ml = maxCord(bbox) / 10
    print("Mesh length : " + str(ml))
    return ml


def setMinMeshParms(lm, lc, lp):
    gmsh.option.setNumber("Mesh.StlLinearDeflection", 1)
    gmsh.option.setNumber("Mesh.StlLinearDeflectionRelative", 0)
    gmsh.option.setNumber("Mesh.StlAngularDeflection", 0.5)
    gmsh.option.setNumber("Mesh.RecombinationAlgorithm", 0)
    gmsh.option.setNumber("Mesh.RecombineOptimizeTopology", 0)
    gmsh.option.setNumber("Mesh.RecombineNodeRepositioning", 0)
    gmsh.option.setNumber("Mesh.RecombineMinimumQuality", 1e-3)

    gmsh.option.setNumber("Mesh.CharacteristicLengthMax", lm)
    gmsh.option.setNumber("Mesh.CharacteristicLengthFromCurvature", lc)
    gmsh.option.setNumber("Mesh.CharacteristicLengthFromPoints", lp)


def setMeshParms(algol, lm, lc, lp):
    # algol 8 means "quads". Gmsh's own algorithm 8 cuts across curved faces
    # at coarse lengths (a cylinder lost up to half its volume), so mesh with
    # 6 and pair up the triangles. Simple recombination (0) keeps facet
    # orientation consistent; the default (1) flipped some on real parts.
    quads = algol == 8
    gmsh.option.setNumber("Mesh.Algorithm", 6 if quads else algol)
    gmsh.option.setNumber("Mesh.RecombineAll", 1 if quads else 0)
    gmsh.option.setNumber("Mesh.RecombinationAlgorithm", 0 if quads else 1)
    gmsh.option.setNumber("Mesh.CharacteristicLengthMax", lm)
    gmsh.option.setNumber("Mesh.CharacteristicLengthFromCurvature", lc)
    gmsh.option.setNumber("Mesh.CharacteristicLengthFromPoints", lp)


def setAltMeshParms(meshParms, obj, tessObj):
    if meshParms == False:
        ml = getMeshLen(obj)
        gmsh.option.setNumber("Mesh.CharacteristicLengthMax", ml)
        gmsh.option.setNumber("Mesh.CharacteristicLengthFromCurvature", ml)
        gmsh.option.setNumber("Mesh.CharacteristicLengthFromPoints", ml)
    else:
        gmsh.option.setNumber(
            "Mesh.CharacteristicLengthMax", tessObj.m_maxLength
        )
        gmsh.option.setNumber(
            "Mesh.CharacteristicLengthFromCurvature", tessObj.m_curveLen
        )
        gmsh.option.setNumber(
            "Mesh.CharacteristicLengthFromPoints", tessObj.m_pointLen
        )


def meshObjShape(obj, dim):
    import tempfile

    print("Mesh Object Shape")
    tmpFile = tempfile.NamedTemporaryFile(suffix=".brep").name
    obj.Shape.exportBrep(tmpFile)
    gmsh.open(tmpFile)
    gmsh.model.occ.synchronize()
    gmsh.model.mesh.generate(dim)
    print("Mesh Generated")
    gmsh.model.mesh.renumberNodes()
    return True


def meshObjSTL(obj, dim):
    import tempfile

    tmpFile = tempfile.NamedTemporaryFile(suffix=".stl").name
    obj.Mesh.write(tmpFile)
    # gmsh.option.setNumber("Mesh.RecombinationAlgorithm",2)
    # gmsh.option.setNumber("Mesh.Optimize",1)
    # gmsh.option.setNumber("Mesh.QualityType",2)
    gmsh.merge(tmpFile)
    n = gmsh.model.getDimension()
    s = gmsh.model.getEntities(n)
    # l = gmsh.model.geo.addSurfaceLoop([s[i][1] for i in range(len(s))])
    # gmsh.model.geo.addVolume([l])
    # print("Volume added")
    gmsh.model.geo.synchronize()
    gmsh.model.mesh.generate(dim)
    print("Mesh Generated " + str(dim))
    # gmsh.model.mesh.renumberNodes()
    return True


def createGmshModelFromFC(fcMesh):
    print("CreateGsmhModelFromFC")
    # Not currently used
    gmsh.model.add("X2")
    gmsh.logger.start()
    #print(dir(fcMesh.Points[0]))
    print(fcMesh.Points)
    nodes = range(0, fcMesh.CountPoints)
    coords = []
    for p in fcMesh.Points:
        coords.append([p.x, p.y, p.z])

    # gmsh.model.mesh.addNodes(2, 1, nodes, coords)
    for v in fcMesh.Facets:
        print("\n Facet")
        #print(dir(v))
        print("Index : " + str(v.Index))
        print("PointIndices : " + str(v.PointIndices))
        print(v.Points)
        #print(dir(v.Points))
        # Type 2 for 3-node triangle elements:
        try:
            gmsh.model.mesh.addElementsByType(v.Index, 2, [], v.PointIndices)
        except:
            log = gmsh.logger.get()
            print("Logger has recorded " + str(len(log)) + " lines")
            print(log)
            gmsh.logger.stop()


def meshObjMesh(obj, dim):
    "Create GMSH from Mesh"
    print("Create gmsh from Mesh")
    meshObjSTL(obj, dim)
    return True


#def minMeshObject(obj, lm, lc, lp):
def minMeshObject(obj, sd, ad):
    import gmsh, math, MeshPart, tempfile

    # Create gmsh from shape or mesh
    # Clear any previous models
    print(f"minMeshObject sd {sd} ad {ad}")
    gmsh.clear()
    if hasattr(obj, "Shape"):
        print("minMesh Shape")
        tmpFile = tempfile.NamedTemporaryFile(suffix=".stl").name
        shape = obj.Shape.copy(False)
        #mesh = MeshPart.meshFromShape( Shape=shape, Fineness=2,
        #    SecondOrder=0, Optimize=1, AllowQuad=0,)
        mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=sd,
               AngularDeflection = math.radians(ad), Relative=False)
        mesh.write(tmpFile)
        #mesh.write("/tmp/meshFile.stl")
        if not gmsh.isInitialized():
            gmsh.initialize()
        #gmsh.open(tmpFile)
        #setMinMeshParms(lm, lc, lp)
        #gmsh.model.mesh.importStl()
        gmsh.merge(tmpFile)
        gmsh.model.mesh.removeDuplicateNodes()  # standard since Gmsh 4.7
        gmsh.model.mesh.recombine()
        # gmsh.finalize()
        return True


def recombineMeshObject(fcMesh):
    import gmsh, tempfile

    # Create gmsh from shape or mesh
    # Clear any previous models
    print(f"Recombine Mesh Object")
    gmsh.clear()
    tmpFile = tempfile.NamedTemporaryFile(suffix=".stl").name
    fcMesh.write(tmpFile)
    #fcMesh.write("/tmp/Rmesh.stl")
    gmsh.initialize()
    #gmsh.open(tmpFile)
    #gmsh.model.mesh.importStl()
    gmsh.merge(tmpFile)
    gmsh.model.mesh.removeDuplicateNodes()  # standard since Gmsh 4.7
    gmsh.option.setNumber("Mesh.RecombinationAlgorithm", 1)
    #gmsh.option.setNumber("Mesh.RecombineOptimizeTopology", 0)
    #gmsh.option.setNumber("Mesh.RecombineNodeRepositioning", 0)
    #gmsh.option.setNumber("Mesh.RecombineMinimumQuality", 1e-3)
    gmsh.model.mesh.recombine()
    # gmsh.finalize()
    return True


def meshObj(obj, dim, meshParms=False, tessObj=None):
    # Used by Tetrahedron - Retire
    # Create gmsh from shape or mesh
    # Clear any previous models
    gmsh.clear()
    setAltMeshParms(meshParms, obj, tessObj)
    if hasattr(obj, "Shape"):
        return meshObjShape(obj, dim)

    elif hasattr(obj, "Mesh"):
        return meshObjMesh(obj, dim)


TETRA_SEGMENTS = 12         # default number of elements round a full circle


def tetraMeshSize(obj):
    """Default element size for the tetrahedra of obj, in mm: a quarter of
    its longest side, which gives some hundreds for a plain solid.  Each is a
    volume in Geant4, so there should not be thousands."""
    return float(f"{maxCord(obj.Shape.BoundBox) / 4:.3g}")


def meshTetrahedra(obj, size, segments=TETRA_SEGMENTS):
    """Cut the shape of obj into tetrahedra: lists of four corners, or None.
    size is the largest element size in mm, segments the least number of
    elements round a full circle.  Call initialize() first."""
    import tempfile

    gmsh.clear()
    options = {
        "Mesh.MeshSizeMin": 0,
        "Mesh.MeshSizeMax": size,
        "Mesh.MeshSizeFromPoints": 1,
        "Mesh.MeshSizeFromCurvature": segments,
        # Keep the small elements round a hole near the hole: with 1, the
        # default, a plate with 15 holes gets 60000 tetrahedra, not 4000
        "Mesh.MeshSizeExtendFromBoundary": 0,
    }
    before = {name: gmsh.option.getNumber(name) for name in options}
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "shape.brep")
    try:
        for name, value in options.items():
            gmsh.option.setNumber(name, value)
        obj.Shape.exportBrep(path)
        gmsh.open(path)
        # without it Gmsh never goes above a tenth of the whole
        gmsh.model.mesh.setSize(gmsh.model.getEntities(0), size)
        gmsh.model.mesh.generate(3)
        gmsh.model.mesh.renumberNodes()
        return getTetrahedrons()
    finally:
        for name, value in before.items():
            gmsh.option.setNumber(name, value)
        if os.path.exists(path):
            os.remove(path)
        os.rmdir(folder)


SEGMENTS = 12               # default number of facets round a full circle


def defaultAccuracy(box):
    """How far facets may be from a curved face by default, in mm: 0.1, and
    1/5000 of the longest side for what is larger than half a metre."""
    return float(f"{max(0.1, maxCord(box) / 5000):.3g}")


def _facetSize(radius, accuracy, segments, smallest):
    """Length of an edge on a surface with this radius of curvature, so that
    it is no further than accuracy from the surface, and there are at least
    so many segments round a circle, unless they get very small."""
    if radius > accuracy:
        size = 2 * (2 * radius * accuracy - accuracy ** 2) ** 0.5
    else:
        size = 2 * accuracy     # the whole circle is as small as that
    # edges come out longer than asked for: with 0.7 a cylinder, a sphere, a
    # cone and a torus all stay within the accuracy
    return min(0.7 * size, max(2 * np.pi * radius / segments, smallest))


def _outward(points, groups, volume):
    """The facets of all groups, one group for each face of a solid, turned so
    that they look outward.  Those of one face agree; whether two faces do is
    seen from an edge they share, which has to run in opposite directions."""
    edges = {}
    for g, facets in enumerate(groups):
        for f in facets:
            for a, b in zip(f, f[1:] + f[:1]):
                edges.setdefault((min(a, b), max(a, b)), []).append((g, a < b))
    near = [[] for _g in groups]
    for uses in edges.values():
        if len(uses) == 2 and uses[0][0] != uses[1][0]:
            (g, up), (h, alsoUp) = uses
            near[g].append((h, up == alsoUp))
            near[h].append((g, up == alsoUp))

    turn, shells = {}, []
    for start in range(len(groups)):
        if start in turn:
            continue
        turn[start], shell, todo = False, [], [start]
        while todo:
            g = todo.pop()
            shell += [f[::-1] if turn[g] else f for f in groups[g]]
            for h, differ in near[g]:
                if h not in turn:
                    turn[h] = turn[g] != differ
                    todo.append(h)
        shells.append((sum(
            points[f[0]].dot(points[f[i]].cross(points[f[i + 1]]))
            for f in shell for i in range(1, len(f) - 1)) / 6, shell))

    # the largest is the outside; others are cavities if the volume says so
    result, total = [], 0
    for size, shell in sorted(shells, key=lambda x: -abs(x[0])):
        want = 1 if total < volume or not result else -1
        total += want * abs(size)
        result += shell if size * want >= 0 else [f[::-1] for f in shell]
    return result


def _meshCluster(shapes, maxLens, accuracy, segments, quads):
    """Mesh the surfaces of shapes in one Gmsh model.  Solids that touch share
    the face between them, so it has one mesh: two meshes of a round face
    would cut into each other.  Returns [(points, facets)] in the order of
    shapes, or raises an exception."""
    import shutil
    import tempfile
    from collections import Counter

    perRadian = 1000            # only to get the curvature from Gmsh
    options = {
        "Mesh.Algorithm": 6,
        "Mesh.RecombineAll": 1 if quads else 0,     # see setMeshParms()
        "Mesh.RecombinationAlgorithm": 0 if quads else 1,
        "Mesh.MeshSizeMin": 0,
        "Mesh.MeshSizeMax": 1e22,
        "Mesh.MeshSizeFromPoints": 0,
        "Mesh.MeshSizeFromCurvature": perRadian,
        "Mesh.MeshSizeExtendFromBoundary": 0,
    }
    before = {name: gmsh.option.getNumber(name) for name in options}
    folder = tempfile.mkdtemp()
    model = gmsh.model
    try:
        gmsh.clear()
        for name, value in options.items():
            gmsh.option.setNumber(name, value)
        made = []
        for i, shape in enumerate(shapes):
            path = os.path.join(folder, f"{i}.brep")
            shape.exportBrep(path)
            made.append(model.occ.importShapes(path))
        if len(shapes) > 1:
            _all, pieces = model.occ.fragment(
                [x for tags in made for x in tags], [])
            pieces = iter(pieces)
            made = [[x for _tag in tags for x in next(pieces)]
                    for tags in made]
            for shape, tags in zip(shapes, made):
                volume = sum(model.occ.getMass(*x) for x in tags)
                if abs(volume - shape.Volume) > 1e-3 * shape.Volume:
                    raise RuntimeError("the parts could not be joined")
        model.occ.synchronize()

        size, curved, faces = {}, set(), []
        for shape, maxLen, tags in zip(shapes, maxLens, made):
            if tags[0][0] == 3:
                # one by one: the directions are not right with combined=True
                mine = []
                for x in tags:
                    mine += model.getBoundary([x], combined=False,
                                              oriented=True)
                # without what is inside a solid that was cut by another
                count = Counter(abs(tag) for _dim, tag in mine)
                mine = [x for x in mine if count[abs(x[1])] == 1]
            else:
                mine = [x for x in tags if x[0] == 2]
            faces.append(mine)
            smallest = min(1.0, maxCord(shape.BoundBox) / 100)
            for dim, tag in mine:
                face = (dim, abs(tag))
                parts = [face] + model.getBoundary(
                    [face], combined=False, oriented=False)
                parts += model.getBoundary(
                    [face], combined=False, oriented=False, recursive=True)
                flat = model.getType(*face) == "Plane"
                for x in parts:
                    old = size.get(x, (1e22, 1e22))
                    size[x] = (min(old[0], maxLen), min(old[1], smallest))
                    if not flat or (x[0] == 1 and model.getType(*x) != "Line"):
                        curved.add(x)
        x0, y0, z0, x1, y1, z1 = model.getBoundingBox(-1, -1)
        noCurve = 0.9 * max(x1 - x0, y1 - y0, z1 - z0)

        def sizeAt(dim, tag, x, y, z, lc):
            largest, smallest = size.get((dim, tag), (lc, 0))
            if (dim, tag) in curved and lc < noCurve:
                radius = lc * perRadian / (2 * np.pi)
                return min(largest, _facetSize(radius, accuracy, segments,
                                               smallest))
            return largest

        model.mesh.setSizeCallback(sizeAt)
        try:
            model.mesh.generate(2)
        finally:
            model.mesh.removeSizeCallback()

        tags, coords, _ = model.mesh.getNodes()
        where = {int(t): i for i, t in enumerate(tags)}
        coords = np.asarray(coords).reshape(-1, 3)
        result = []
        for shape, mine in zip(shapes, faces):
            number, points, groups = {}, [], []
            for dim, tag in mine:
                group = []
                for kind, corners in ((2, 3), (3, 4)):
                    _t, nodes = model.mesh.getElementsByType(kind, abs(tag))
                    for i in range(0, len(nodes), corners):
                        f = [int(n) for n in nodes[i:i + corners]]
                        if len(set(f)) < corners:
                            continue        # at the tip of a cone
                        for n in f:
                            if n not in number:
                                number[n] = len(points)
                                points.append(FreeCAD.Vector(
                                    *(float(c) for c in coords[where[n]])))
                        group.append([number[n] for n in f])
                groups.append(group)
            facets = _outward(points, groups, shape.Volume)
            result.append((points, facets))
        return result
    finally:
        for name, value in before.items():
            gmsh.option.setNumber(name, value)
        shutil.rmtree(folder, ignore_errors=True)


def _clusters(shapes):
    """Numbers of the shapes that may touch, together: their boxes do."""
    boxes = []
    for shape in shapes:
        box = FreeCAD.BoundBox(shape.BoundBox)
        box.enlarge(1e-4)
        boxes.append(box)
    found = []
    for i, shape in enumerate(shapes):
        together = [i]
        if shape.Solids:
            for c in [c for c in found if shapes[c[0]].Solids and
                      any(boxes[j].intersect(boxes[i]) for j in c)]:
                together += c
                found.remove(c)
        found.append(sorted(together))
    return found


def meshTogether(shapes, maxLens, accuracy, segments=SEGMENTS, quads=False,
                 step=None, together=True):
    """Mesh the surfaces of shapes, all in the same coordinates, so that those
    that touch have the same mesh where they do; with together False each is
    meshed by itself.  maxLens: the largest facet
    edge for each, in mm; accuracy: how far facets may be from a curved face,
    in mm; segments: the least number of facets round a circle.  step(n) is
    called after each n shapes.  Call initialize() first.

    Returns for each shape (points, facets), or the exception if it failed."""
    result = [None] * len(shapes)
    clusters = (_clusters(shapes) if together
                else [[i] for i in range(len(shapes))])
    for cluster in clusters:
        tries = [cluster]
        if len(cluster) > 1:
            tries += [[i] for i in cluster]
        for some in tries:
            try:
                made = _meshCluster([shapes[i] for i in some],
                                    [maxLens[i] for i in some],
                                    accuracy, segments, quads)
            except Exception as e:      # Gmsh raises a plain Exception
                made = [e] * len(some)
                if len(some) > 1:
                    FreeCAD.Console.PrintWarning(
                        f"Gmsh: {len(some)} parts that touch could not be "
                        f"meshed together ({e}): each is meshed by itself. "
                        f"Use Check Overlaps\n")
                    continue
            for i, m in zip(some, made):
                result[i] = m
            if some is cluster and len(some) > 1:
                break
        if step:
            step(len(cluster))
    return result


def meshObject(obj, dim, algol, lm, lc, lp):
    # Create gmsh from shape or mesh
    # Clear any previous models
    print(f"mesh Object dim {dim} algol {algol} lm {lm} lc {lc} lp {lp}")
    gmsh.clear()
    setMeshParms(algol, lm, lc, lp)
    # initialize() sets 1 mm, too much for the curves of a small object
    gmsh.option.setNumber("Mesh.CharacteristicLengthMin",
                          min(1.0, getMeshLen(obj) / 10))
    if hasattr(obj, "Shape"):
        return meshObjShape(obj, dim)

    elif hasattr(obj, "Mesh"):
        return meshObjMesh(obj, dim)


def getVertex():
    # Attempt at bulk getting coordinate
    print("Gmsh - GetNodes")
    nodes, coordLst, pcords = gmsh.model.mesh.getNodes()
    # print('coords datatype : '+str(coordLst.dtype))
    # int does not work needs to be float at once
    # coordLst = coordLst.astype('int32')
    coords = [coordLst[x : x + 3] for x in range(0, len(coordLst), 3)]
    print("Number coords : " + str(len(coords)))
    vertex = []
    # print('Coords')
    for n in coords:
        # print(n)
        # print(n[0],n[1],n[2])
        vertex.append(FreeCAD.Vector(n[0], n[1], n[2]))
    return vertex


def getFacetsByType0(elementType):
    print(f"Get Facets By Type {elementType}")
    # Element type 0 point, 1 line, 2 triangle 3 quadrangle 4 tetrahedron
    # Face types 3 triangle 4 quadrangle
    # Get Triangle Facets
    # Get Elements
    # eTypes, tags, faceNodes = gmsh.model.mesh.getElements(-1,-1)
    # print(eTypes[0:3])
    tags, faceNodes = gmsh.model.mesh.getElementsByType(elementType)
    # print('faceNodes datatype : '+str(faceNodes.dtype))
    # nodes, coords are numpy arrays
    faceNodes = faceNodes.astype("int32")
    print(faceNodes)
    if len(faceNodes) > 1:
        maxIdx = np.amax(faceNodes)
        print("Max : " + str(np.amax(faceNodes)))
        minIdx = int(np.amin(faceNodes))
        print("Min : " + str(minIdx))
        print("faceNodes : " + str(len(faceNodes)))
        # gmsh index starts 1
        # fc index starts 0
        # if minIdx > 1 :
        #   facetList = np.subtract(faceNodes,minIdx-1)
        # else :
        #   facetList = faceNodes
        #
        facetList = np.subtract(faceNodes, minIdx)
        facePoints = elementType + 1

        facets = [
            facetList[x : x + facePoints]
            for x in range(0, len(facetList), facePoints)
        ]
        print("Number of facets : " + str(len(facets)))
        # print('Facets')
        # for f in facets :
        #   print(f)
        return facets

    else:
        return []


def getFacetsByType(elementType):
    print(f"Get Facets By Type {elementType}")
    # Element type 0 point, 1 line, 2 triangle 3 quadrangle 4 tetrahedron
    # Face types 3 triangle 4 quadrangle
    # Get Triangle Facets
    # Get Elements
    # eTypes, tags, faceNodes = gmsh.model.mesh.getElements(-1,-1)
    # print(eTypes[0:3])
    tags, faceNodes = gmsh.model.mesh.getElementsByType(elementType)
    # print('faceNodes datatype : '+str(faceNodes.dtype))
    # nodes, coords are numpy arrays
    faceNodes = faceNodes.astype("int32")
    #print(faceNodes)
    if len(faceNodes) > 1:
        maxIdx = np.amax(faceNodes)
        print("Max : " + str(np.amax(faceNodes)))
        minIdx = int(np.amin(faceNodes))
        print("Min : " + str(minIdx))
        print("faceNodes : " + str(len(faceNodes)))
        # gmsh index starts 1
        # fc index starts 0
        if minIdx > 0:
            facetList = np.subtract(faceNodes, 1)
        else:
            facetList = faceNodes

        # facetList = np.subtract(faceNodes, minIdx)
        facePoints = elementType + 1

        facets = [
            facetList[x : x + facePoints]
            for x in range(0, len(facetList), facePoints)
        ]
        print("Number of facets : " + str(len(facets)))
        # print('Facets')
        # for f in facets :
        #   print(f)
        return facets

    else:
        return []


def getFacets():
    fct2 = getFacetsByType(2)
    print(f"type 2 {type(fct2)} {len(fct2)}")
    fct3 = getFacetsByType(3)
    print(f"type 3 {type(fct3)} {len(fct3)}")
    return fct2 + fct3


def getTetrahedrons():
    print("Get Tetrahedrons")
    tags, nodesLst = gmsh.model.mesh.getElementsByType(4)
    nodes = np.subtract(nodesLst, 1)

    vertex = getVertex()
    if len(nodes) > 0:
        print("nodes : " + str(len(nodes)))
        FCnodes = []
        for n in nodes:
            # print('n : '+str(n))
            FCnodes.append(vertex[n])
        TetList = [FCnodes[x : x + 4] for x in range(0, len(FCnodes), 4)]
        return TetList
    else:
        FreeCAD.Console.PrintWarning(
            "Gmsh made no tetrahedra: the shape has to be a solid\n"
        )
        return None


def vertex2Vector(v):
    return FreeCAD.Vector(v.X, v.Y, v.Z)


def addFacet(msh, v0, v1, v2):
    # print('Add Facet')
    # msh.addFacet(v0[0],v0[1],v0[2],v1[0],v1[1],v1[2],v2[0],v2[1],v2[2])
    # print(v0)
    # print(v1)
    # print(v2)
    # msh.addFacet(FreeCAD.Vector(v0),FreeCAD.Vector(v1),FreeCAD.Vector(v2))
    msh.addFacet(vertex2Vector(v0), vertex2Vector(v1), vertex2Vector(v2))


def facets2Mesh(vertex, facets):
    """A FreeCAD mesh of facets with 3 or 4 corners (vertex numbers)."""
    import Mesh
    from .GDMLShared import splitQuad

    triangles = []
    for f in facets:
        p = [FreeCAD.Vector(vertex[int(i)]) for i in f]
        for t in splitQuad(p) if len(p) == 4 else ((0, 1, 2),):
            triangles += [p[i] for i in t]
    return Mesh.Mesh(triangles)


def TessellatedShape2Mesh(obj):
    """A FreeCAD mesh of a GDMLTessellated or GDMLGmshTessellated solid."""
    if getattr(obj.Proxy, "Type", None) == "GDMLGmshTessellated":
        return facets2Mesh(obj.Proxy.vertex, obj.Proxy.facets)  # no Shape
    points, facets = [], []
    for f in obj.Shape.Faces:
        corners = [v.Point for v in f.OuterWire.OrderedVertexes]
        facets.append(range(len(points), len(points) + len(corners)))
        points += corners
    return facets2Mesh(points, facets)


def Tessellated2Mesh(obj):
    # Should now be redundant as replaced by TessellatedShape2Mesh
    import Mesh

    print("Tessellated 2 Mesh : " + obj.Label)
    if hasattr(obj.Proxy, "Facets"):
        print("Has proxy - Create Mesh")
        msh = Mesh.Mesh()
        v = obj.Proxy.Vertex
        # print(v)
        for f in obj.Proxy.Facets:
            # print(f)
            # print(type(v[0]))
            addFacet(msh, v[f[0]], v[f[1]], v[f[2]])
            if len(f) == 4:
                addFacet(msh, v[f[0]], v[f[2]], v[f[3]])
        return msh
    else:
        print(dir(obj))


def Tetrahedron2Mesh(obj):
    import Mesh

    print("Tetrahedron 2 Mesh")
    #print(dir(obj.Proxy))
    print(obj.Proxy.Tetra[:10])
    tetList = obj.Proxy.Tetra
    # print('Len tetra : '+str(len(tetList)))
    # print(tetList[:8])
    # print('Create Mesh')
    msh = Mesh.Mesh()
    for tet in tetList:
        # print('tet')
        # print(tet)
        addFacet(msh, tet[0], tet[1], tet[2])
        if len(tet) == 4:
            addFacet(msh, tet[0], tet[2], tet[3])
    return msh


def printMyInfo():
    # Element type 0 point, 1 line, 2 triangle 3 quadrangle 4 tetrahedron
    # 5 pyramid, 6 hexahedron
    # Face types 3 triangle 4 quadrangle
    faces = gmsh.model.mesh.getElementFaceNodes(2, 3)
    print("Face Nodes")
    print(len(faces))
    nodes, coords, parm = gmsh.model.mesh.getNodes(-1, 2)
    print("Nodes with tag = 2")
    print(len(nodes))
    enodes, coords, parms = gmsh.model.mesh.getNodesByElementType(2)
    print("Nodes of type 2")
    print(len(enodes))
    # print(enodes)
    faceNodes = gmsh.model.mesh.getElementFaceNodes(0, 3)
    print("Face Node")
    print(len(faceNodes))
    nodeTags, nodeCoords, _ = gmsh.model.mesh.getNodes(2)
    print("Get Nodes 2")
    print(len(nodeTags))
    # print(nodeTags)
    # print('Get Elements')
    elem, tags = gmsh.model.mesh.getElementsByType(2)
    # print(len(elem))
    # print(elem)
    # print(len(tags))
    # print(tags)


def printMeshInfo():
    entities = gmsh.model.getEntities()
    for e in entities:
        print(
            "Entity " + str(e) + " of type " + gmsh.model.getType(e[0], e[1])
        )
        # get the mesh nodes for each elementary entity
        nodeTags, nodeCoords, nodeParams = gmsh.model.mesh.getNodes(e[0], e[1])
        # get the mesh elements for each elementary entity
        elemTypes, elemTags, elemNodeTags = gmsh.model.mesh.getElements(
            e[0], e[1]
        )
        # count number of elements
        numElem = sum(len(i) for i in elemTags)
        print(
            " - mesh has "
            + str(len(nodeTags))
            + " nodes and "
            + str(numElem)
            + " elements"
        )
        boundary = gmsh.model.getBoundary([e])
        print(" - boundary entities " + str(boundary))
        partitions = gmsh.model.getPartitions(e[0], e[1])
        if len(partitions):
            print(
                " - Partition tag(s): "
                + str(partitions)
                + " - parent entity "
                + str(gmsh.model.getParent(e[0], e[1]))
            )
        for t in elemTypes:
            (
                name,
                dim,
                order,
                numv,
                parv,
                _,
            ) = gmsh.model.mesh.getElementProperties(t)
            print(
                " - Element type: "
                + name
                + ", order "
                + str(order)
                + " ("
                + str(numv)
                + " nodes in param coord: "
                + str(parv)
                + ")"
            )

    # all mesh node coordinates
    nodeTags, nodeCoords, _ = gmsh.model.mesh.getNodes()
    x = dict(zip(nodeTags, nodeCoords[0::3]))
    y = dict(zip(nodeTags, nodeCoords[1::3]))
    z = dict(zip(nodeTags, nodeCoords[2::3]))
    # print(x)
    # print(y)
    # print(z)
