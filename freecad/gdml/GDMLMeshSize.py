# -*- coding: utf-8 -*-
"""
How big a mesh is: number of elements and points, length of the edges, and
the volume compared with the solid it was made from.

Works without the GUI:

    from freecad.gdml.GDMLMeshSize import meshReport
    print(meshReport(FreeCAD.ActiveDocument.Objects))
"""

import FreeCAD

__title__ = "FreeCAD GDML Workbench - Mesh size report"
__author__ = "Keith Sloan"
__url__ = ["https://github.com/KeithSloan/GDML"]

_TESSELLATED = ("GDMLTessellated", "GDMLGmshTessellated")
_LINKS = ("tessellated", "tetrahedra")      # from a solid to its meshes


def _type(obj):
    return getattr(getattr(obj, "Proxy", None), "Type", "")


def isMesh(obj):
    return (_type(obj) in _TESSELLATED + ("GDMLTetrahedron",)
            or obj.isDerivedFrom("Mesh::Feature"))


def meshObjects(objs):
    """The meshes among objs, in the volumes and groups among them, and made
    from the solids among them."""
    found, seen = [], set()

    def add(obj):
        if obj is None or obj in seen:
            return
        seen.add(obj)
        if isMesh(obj):
            found.append(obj)
        for name in _LINKS:
            add(getattr(obj, name, None))
        for child in getattr(obj, "Group", []):
            add(child)

    for obj in objs:
        add(obj)
    return found


def meshSource(mesh):
    """The solid a mesh was made from, or None if that is not known."""
    for obj in mesh.InList:
        if any(getattr(obj, name, None) == mesh for name in _LINKS):
            return obj
    return None


def tetraVolume(tetra):
    """Total volume of tetrahedra, each with four corners."""
    return sum(abs((b - a).cross(c - a).dot(d - a))
               for a, b, c, d in tetra) / 6


def _cells(obj):
    """(kind, corners of each element in mm, volume)"""
    from . import GDMLShared

    if _type(obj) == "GDMLTetrahedron":
        mul = GDMLShared.getMult(obj)
        tetra = [[mul * p for p in t] for t in obj.Proxy.getTetra(obj)]
        return "Tetrahedra", tetra, tetraVolume(tetra)
    if obj.isDerivedFrom("Mesh::Feature"):
        mesh = obj.Mesh
        cells = [[FreeCAD.Vector(*p) for p in f.Points] for f in mesh.Facets]
        return "Mesh", cells, mesh.Volume

    from .GmshUtils import TessellatedShape2Mesh, facets2Mesh

    if _type(obj) == "GDMLGmshTessellated":
        mul = GDMLShared.getMult(obj)
        points = [mul * FreeCAD.Vector(p) for p in obj.Proxy.vertex]
        facets = obj.Proxy.facets
        cells = [[points[int(i)] for i in f] for f in facets]
        return "Facets", cells, facets2Mesh(points, facets).Volume
    cells = [[v.Point for v in f.OuterWire.OrderedVertexes]
             for f in obj.Shape.Faces]
    return "Facets", cells, TessellatedShape2Mesh(obj).Volume


def meshSize(obj):
    """What there is to know about the size of a mesh, as a dictionary.
    Lengths are in mm; what is not known is None."""
    kind, cells, volume = _cells(obj)
    points, edges = {}, {}
    # points of a FreeCAD mesh are single precision: 6 digits are the same
    big = max((abs(x) for c in cells for p in c for x in p), default=0) or 1

    def number(p):
        key = tuple(round(x / big, 6) for x in p)
        return points.setdefault(key, len(points))

    for cell in cells:
        n = [number(p) for p in cell]
        if kind == "Tetrahedra":
            pairs = ((0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3))
        else:
            pairs = [(i, (i + 1) % len(n)) for i in range(len(n))]
        for i, j in pairs:
            edge = (min(n[i], n[j]), max(n[i], n[j]))
            if edge not in edges:
                edges[edge] = cell[i].distanceToPoint(cell[j])

    source = meshSource(obj)
    was = getattr(getattr(source, "Shape", None), "Volume", 0)
    lengths = edges.values()
    return {
        "label": obj.Label,
        "kind": kind,
        "elements": len(cells),
        "points": len(points),
        "edgeMin": min(lengths, default=None),
        "edgeMean": sum(lengths) / len(lengths) if lengths else None,
        "edgeMax": max(lengths, default=None),
        "volume": volume,
        "source": source.Label if source else None,
        # in %; + 0.0 makes -0.0 plain 0
        "volumeChange":
            round(100 * (volume / was - 1), 4) + 0.0 if was else None,
    }


HEADINGS = ("Object", "Kind", "Elements", "Points",
            "Min edge (mm)", "Mean edge (mm)", "Max edge (mm)",
            "Volume (mm³)", "Made from", "Volume change")


def percent(x):
    return "-" if x is None else f"{round(x, 2) + 0.0:+.2f} %"


def meshRow(size):
    """One mesh as text, in the order of HEADINGS."""
    def length(x):
        return "-" if x is None else f"{x:.4g}"

    return (size["label"], size["kind"], str(size["elements"]),
            str(size["points"]), length(size["edgeMin"]),
            length(size["edgeMean"]), length(size["edgeMax"]),
            f"{size['volume']:.6g}", size["source"] or "-",
            percent(size["volumeChange"]))


def meshReport(objs):
    """The meshes among objs as a table, or None if there are none."""
    rows = [meshRow(meshSize(o)) for o in meshObjects(objs)]
    if not rows:
        return None
    rows.insert(0, HEADINGS)
    widths = [max(map(len, column)) for column in zip(*rows)]
    return "\n".join("  ".join(x.ljust(w) for x, w in zip(row, widths)).rstrip()
                     for row in rows)
