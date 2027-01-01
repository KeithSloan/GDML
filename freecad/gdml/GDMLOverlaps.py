# -*- coding: utf-8 -*-
"""
Find volumes that overlap, or stick out of the volume they are in, before
Geant4 does.  Looks at what is exported: for a tessellated solid its facets.

Works without the GUI:

    from freecad.gdml.GDMLOverlaps import overlapReport
    print(overlapReport(FreeCAD.ActiveDocument))
"""

import FreeCAD
import numpy as np

__title__ = "FreeCAD GDML Workbench - Check overlaps"
__author__ = "Keith Sloan"
__url__ = ["https://github.com/KeithSloan/GDML"]

TOLERANCE = 0.001       # mm: less is not reported
FINE = 0.01             # mm: facets made here of what is not tessellated


def _type(obj):
    return getattr(getattr(obj, "Proxy", None), "Type", "") or ""


class _Solid:
    """A solid where it is in the document, as triangles."""

    def __init__(self, obj, matrix, volume, path):
        self.obj = obj
        self.volume = volume                # the App::Part it is in
        self.label = (volume or obj).Label
        self.path = path
        self.matrix = matrix
        self.exact = True                   # no facets of its own
        points, facets = self._mesh(obj)
        points = np.array([tuple(matrix.multVec(FreeCAD.Vector(p)))
                           for p in points], dtype=float).reshape(-1, 3)
        self.corners = points[np.array(facets, dtype=int).reshape(-1, 3)]
        self.low = self.corners.min(axis=(0, 1))
        self.high = self.corners.max(axis=(0, 1))
        self.boxes = self.inner = None      # made when needed

    def _mesh(self, obj):
        from . import GDMLShared

        kind = _type(obj)
        if kind == "GDMLGmshTessellated":
            self.exact = False
            mul = GDMLShared.getMult(obj)
            points = [mul * FreeCAD.Vector(p) for p in obj.Proxy.vertex]
            facets = []
            for f in obj.Proxy.facets:
                f = [int(i) for i in f]
                if len(f) == 4:             # as it is exported
                    facets += [[f[i] for i in t] for t in
                               GDMLShared.splitQuad([points[i] for i in f])]
                else:
                    facets.append(f)
            place = obj.Placement
            return [place.multVec(p) for p in points], facets
        shape = obj.Shape
        if kind == "GDMLTetrahedron":       # has walls inside
            source = next((x for x in obj.InList
                           if getattr(x, "tetrahedra", None) == obj), None)
            shape = source.Shape if source else shape
        if kind == "GDMLTessellated":
            self.exact = False
        return shape.copy(True, False).tessellate(FINE)

    def original(self):
        """The shape it was made from, in the document, or None."""
        shape = None
        if self.exact:
            shape = self.obj.Shape.copy()
            matrix = self.matrix
        else:
            source = next((x for x in self.obj.InList
                           if getattr(x, "tessellated", None) == self.obj),
                          None) or self._byName()
            if source is not None:
                from .GDMLCommands import globalOf
                shape = source.Shape.copy()
                matrix = globalOf(source).Matrix
        if shape is not None:
            shape.Placement = (FreeCAD.Placement(matrix) * shape.Placement)
        return shape

    def _byName(self):
        """Tessellate leaves no link to the original, but it is next to the
        new volume and has the name."""
        name = self.obj.Label.partition("GDMLTessellate_")[2]
        for holder in self.volume.InList if self.volume and name else ():
            for x in getattr(holder, "Group", []):
                if (x.Label == name and hasattr(x, "Shape")
                        and getattr(x, "exportFlag", True) is False):
                    return x
        return None

    def surfacePoints(self, low=-np.inf, high=np.inf):
        """Points on all facets, of those between low and high."""
        near = ((self.corners.max(axis=1) >= low)
                & (self.corners.min(axis=1) <= high)).all(axis=1)
        a, b, c = (self.corners[near, i] for i in range(3))
        n = 4                   # a grid of 15: corners, edges and inside
        points = np.concatenate([
            (i * a + j * b + (n - i - j) * c) / n
            for i in range(n + 1) for j in range(n + 1 - i)])
        return np.unique(np.round(points, 9), axis=0)

    def innerPoints(self, number=60):
        """Some points well inside: half way to the other side from facets.
        Two parts in the same place have no corner inside each other."""
        normals = np.cross(self.corners[:, 1] - self.corners[:, 0],
                           self.corners[:, 2] - self.corners[:, 0])
        area = np.linalg.norm(normals, axis=1)
        found = []
        for i in np.argsort(-area)[:number]:
            if area[i] == 0:
                continue
            start = self.corners[i].mean(axis=0)
            for way in (-1, 1):     # inward, if it is not known which that is
                ray = way * normals[i] / area[i]
                far = _hits(self.corners, start, ray)
                far = far[far > 1e-6]
                if len(far) % 2:
                    found.append(start + ray * far.min() / 2)
                    break
        return np.array(found).reshape(-1, 3)

    def inside(self, points):
        """True for each point that is inside."""
        result = np.zeros(len(points), dtype=bool)
        # a ray in a direction that no edge is likely to have
        ray = np.array((0.8147236863931789, 0.3057918689783813,
                        0.4926394163911637))
        ray /= np.linalg.norm(ray)
        e1 = np.cross(ray, (0.0, 0.0, 1.0))
        e1 /= np.linalg.norm(e1)
        frame = np.array((e1, np.cross(ray, e1), ray))
        tri = self.corners @ frame.T
        low, high = tri.min(axis=1), tri.max(axis=1)
        a, ab, ac = tri[:, 0], tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
        det = ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]
        for n, p in enumerate(points @ frame.T):
            k = np.nonzero((low[:, 0] <= p[0]) & (high[:, 0] >= p[0])
                           & (low[:, 1] <= p[1]) & (high[:, 1] >= p[1])
                           & (high[:, 2] >= p[2]) & (det != 0))[0]
            if not len(k):
                continue
            d = p[:2] - a[k, :2]
            u = (d[:, 0] * ac[k, 1] - d[:, 1] * ac[k, 0]) / det[k]
            v = (ab[k, 0] * d[:, 1] - ab[k, 1] * d[:, 0]) / det[k]
            z = a[k, 2] + u * ab[k, 2] + v * ac[k, 2]
            result[n] = np.count_nonzero(
                (u >= 0) & (v >= 0) & (u + v <= 1) & (z > p[2])) % 2
        return result

    def distance(self, point, enough=0):
        """From a point to the surface; or, sooner, something that is not more
        than enough, if the distance is not either."""
        if self.boxes is None:
            self.boxes = self.corners.min(axis=1), self.corners.max(axis=1)
        box = np.maximum(self.boxes[0] - point, point - self.boxes[1])
        near = np.linalg.norm(np.maximum(box, 0), axis=1)
        best = np.inf
        order = np.argsort(near)
        start, number = 0, 10
        while start < len(order):               # nearest boxes first
            some = order[start:start + number]
            if near[some[0]] >= best:
                break
            best = min(best, _toTriangles(point, self.corners[some]))
            if best <= enough:
                break
            start, number = start + number, 200
        return best


def _hits(tri, start, ray):
    """Distances along a ray at which it goes through triangles."""
    ab, ac = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    p = np.cross(ray, ac)
    det = np.einsum("ij,ij->i", ab, p)
    ok = np.abs(det) > 1e-14
    inv = np.zeros_like(det)
    inv[ok] = 1 / det[ok]
    s = start - tri[:, 0]
    u = np.einsum("ij,ij->i", s, p) * inv
    q = np.cross(s, ab)
    v = (q @ ray) * inv
    far = np.einsum("ij,ij->i", ac, q) * inv
    return far[ok & (u >= 0) & (v >= 0) & (u + v <= 1)]


def _toTriangles(p, tri):
    """The smallest distance from a point to triangles."""
    best = np.inf
    for i in range(3):                          # to the edges
        a, b = tri[:, i], tri[:, (i + 1) % 3]
        d = b - a
        length = np.maximum(np.einsum("ij,ij->i", d, d), 1e-300)
        t = np.clip(np.einsum("ij,ij->i", p - a, d) / length, 0, 1)
        best = min(best, np.linalg.norm(
            p - a - t[:, None] * d, axis=1).min())
    ab, ac = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    n = np.cross(ab, ac)                        # straight down on the inside
    nn = np.einsum("ij,ij->i", n, n)
    ok = nn > 0
    if ok.any():
        ab, ac, n, nn, ap = ab[ok], ac[ok], n[ok], nn[ok], p - tri[ok, 0]
        v = np.einsum("ij,ij->i", np.cross(ap, ac), n) / nn
        w = np.einsum("ij,ij->i", np.cross(ab, ap), n) / nn
        over = (v >= 0) & (w >= 0) & (v + w <= 1)
        if over.any():
            best = min(best, (np.abs(np.einsum("ij,ij->i", ap, n))[over]
                              / np.sqrt(nn[over])).min())
    return best


def _deepest(points, solid, inside=True, depth=0):
    """(depth, where) of the point furthest inside solid, or outside, if that
    is more than depth."""
    if inside:
        near = np.all((points > solid.low) & (points < solid.high), axis=1)
        points = points[near]
    points = points[solid.inside(points) == inside]
    where = None
    if len(points) > 5000:          # spread over all of them
        points = points[:: len(points) // 5000 + 1]
    for p in points:
        d = solid.distance(p, max(depth, 1e-6))
        if d > depth:
            depth, where = d, p
    return (depth, where) if where is not None else (0, None)


def _collect(doc, selection):
    """[(mother or None, [solids in it])] of what is exported."""
    from .GDMLWorld import findWorldVol

    groups = []

    def solidsIn(vol):
        """Its solids, and whether the first holds what else is in vol: the
        exporter's rule, see isContainer() in exportGDML.py."""
        found, kinds = [], []
        group = list(vol.Group)
        for o in group:
            if getattr(o, "exportFlag", True) is False:
                # a Gmsh tessellation takes the place of its original
                o = getattr(o, "tessellated", None)
                if o not in group or o in found:
                    continue
            if o.TypeId in ("App::Part", "App::Link"):
                kinds.append(False)
                continue
            if o in found or (not hasattr(o, "Shape") or o.TypeId == "App::Part"
                    or o.TypeId in ("App::Link", "Part::Compound")
                    or getattr(o, "exportFlag", True) is False):
                continue
            if any(hasattr(x, "Shape") and x.TypeId != "Part::Compound"
                   and getattr(x, "exportFlag", True)
                   for x in o.InList if x.TypeId not in
                   ("App::Part", "App::Link")):
                continue                        # part of a boolean
            if _type(o) != "GDMLGmshTessellated" and not o.Shape.Faces:
                continue
            found.append(o)
            kinds.append(True)
        return found, kinds[:2] == [True, False]

    def add(vol, matrix, into, path):
        """Put the solids of a volume in the list into."""
        solids, holds = solidsIn(vol)
        solids = [_Solid(o, matrix, vol, path) for o in solids]
        if len(solids) > 1:
            for solid in solids:
                solid.label = solid.obj.Label
        inner = []
        for o in vol.Group:
            walk(o, matrix, inner, path)
        if holds and inner:
            groups.append((solids[0], solids[1:] + inner))
            into.append(solids[0])
        else:
            into.extend(solids + inner)

    def walk(obj, matrix, into, path):
        if obj.TypeId == "App::Link":
            target = obj.LinkedObject
            if target is None:
                return
            places = [obj.Placement.Matrix]
            if getattr(obj, "ElementCount", 0):
                places = [places[0] * p.Matrix for p in obj.PlacementList]
            for place in places:
                if not obj.LinkTransform:
                    place = place * target.Placement.Matrix.inverse()
                before = len(into)
                if target.TypeId == "App::Part":
                    walk(target, matrix * place, into, path + [obj])
                elif getattr(target, "Shape", None) and target.Shape.Faces:
                    into.append(_Solid(target, matrix * place, None, path))
                for solid in into[before:]:
                    solid.label += f" ({obj.Label})"
        elif obj.TypeId == "App::Part":
            add(obj, matrix * obj.Placement.Matrix, into, path + [obj])
        elif obj.isDerivedFrom("App::DocumentObjectGroup"):
            for child in obj.Group:
                walk(child, matrix, into, path)

    top = []
    volumes = [o for o in selection if o.TypeId in ("App::Part", "App::Link")]
    if volumes:
        from .GDMLCommands import globalOf
        for vol in volumes:
            walk(vol, globalOf(vol).Matrix, top, [])
    else:
        world = findWorldVol(doc)
        if world is None:
            return []
        solids, _holds = solidsIn(world)
        mother = _Solid(solids[0], FreeCAD.Matrix(), world, []) \
            if solids and _type(solids[0]).startswith("GDML") else None
        top += [_Solid(o, FreeCAD.Matrix(), None, [])
                for o in solids[1 if mother else 0:]]
        for o in world.Group:
            walk(o, FreeCAD.Matrix(), top, [])
        if mother:
            groups.append((mother, top))
            return groups
    groups.append((None, top))
    return groups


def _cause(a, b):
    """Are the originals wrong already, or only the facets?"""
    try:
        one, two = a.original(), b.original()
        if one is None or two is None:
            return "not known: no link to the original"
        common = one.common(two).Volume
        small = min(one.Volume, two.Volume)
        if common > 0.999 * small and abs(one.Volume - two.Volume) \
                < 1e-3 * small:
            return "the same part twice"
        if common > 0.999 * small:
            return "one is inside the other"
        # a layer of TOLERANCE on a tenth of the smaller one
        if common > 0.1 * TOLERANCE * small ** (2 / 3):
            return f"in the model: {common:.4g} mm³ in common"
        return "made by the facets"
    except Exception as e:          # OpenCASCADE can fail on a boolean
        return f"not known: {e}"


def checkOverlaps(doc=None, selection=(), tolerance=TOLERANCE, step=None):
    """What overlaps in the world volume, or among the selected volumes, as
    [{"a", "b": names, "kind": "overlap" or "sticks out", "depth": mm,
    "where": Vector, "cause": text, "objects": (a, b)}], deepest first, and
    the number of solids looked at.  step() is called for each pair."""
    doc = doc or FreeCAD.ActiveDocument
    found, number = [], 0
    for mother, solids in _collect(doc, selection):
        number += len(solids)

        def innerOf(s):
            if s.inner is None:
                s.inner = s.innerPoints()
            return s.inner

        def report(kind, a, b, depth, where):
            # facets made here of a round solid are up to FINE off
            limit = tolerance + (FINE if a.exact else 0) + (
                FINE if b.exact else 0)
            if depth > limit:
                found.append({
                    "a": a.label, "b": b.label, "kind": kind, "depth": depth,
                    "where": FreeCAD.Vector(*where),
                    "cause": _cause(a, b) if kind == "overlap" else "",
                    "objects": (a.volume or a.obj, b.volume or b.obj)})

        if mother is not None:
            for s in solids:
                report("sticks out", s, mother,
                       *_deepest(s.surfacePoints(), mother, False))
        for i, a in enumerate(solids):
            for b in solids[i + 1:]:
                if step:
                    step()
                low = np.maximum(a.low, b.low)
                high = np.minimum(a.high, b.high)
                if (high - low <= tolerance).any():
                    continue
                best = (0, None)
                # what is on both surfaces is not inside: leave it out, as it
                # is nearly all of it for parts that were meshed together
                points = [s.surfacePoints(low, high) for s in (a, b)]
                keys = [[tuple(k) for k in np.round(p, 6) + 0.0]
                        for p in points]
                both = set(keys[0]) & set(keys[1])
                for one, two, p, key in ((a, b, points[0], keys[0]),
                                         (b, a, points[1], keys[1])):
                    if both:
                        p = p[[k not in both for k in key]]
                    for some in (innerOf(one), p):
                        best = max(best, _deepest(some, two, True, best[0]),
                                   key=lambda x: x[0])
                if best[1] is not None:
                    report("overlap", a, b, *best)
    found.sort(key=lambda f: -f["depth"])
    return found, number


HEADINGS = ("Volume", "Problem", "With", "Depth (mm)", "At", "Cause")


def overlapRow(f):
    """One of what checkOverlaps() found, in the order of HEADINGS."""
    return (f["a"], f["kind"] if f["kind"] == "overlap" else "sticks out of",
            f["b"], f"{f['depth']:.3g}",
            ", ".join(f"{x:.4g}" for x in f["where"]), f["cause"])


def overlapReport(doc=None, selection=()):
    """What checkOverlaps() finds, as text."""
    found, number = checkOverlaps(doc, selection)
    if not found:
        return f"No overlaps among {number} solids"
    rows = [HEADINGS] + [overlapRow(f) for f in found]
    widths = [max(map(len, column)) for column in zip(*rows)]
    return "\n".join("  ".join(x.ljust(w) for x, w in zip(row, widths)).rstrip()
                     for row in rows)
