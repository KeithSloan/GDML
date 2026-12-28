"""Read a FreeCAD document as nested volumes, without the GUI.

Volume      a solid with a material, in its own frame, and the volumes
            placed inside it
items(obj)  [(Placement, Volume)] for anything that can be selected:
            App::Part, Assembly, PartDesign Body, Part and GDML solids,
            arrays, App::Link, groups, meshes

What contains what is decided as in the GDML exporter: the first solid of a
Part followed by further Parts is the mother of those Parts.  A Part of
separate components is written the same way, so the daughters must also
really lie inside the solid; if not, they are placed side by side.
"""

import FreeCAD
import numpy as np
from FreeCAD import Placement

from .. import GDMLLog
from . import solids as S


def _names():
    from .. import exportGDML
    return exportGDML


class Volume:
    def __init__(self, name, material, shapes=None, mesh=None, facets=None):
        self.name, self.material = name, material
        self.shapes = shapes or []         # [(Part.Solid, Placement)]
        self.mesh, self.facets = mesh, facets
        self.children = []                 # [(Placement, Volume)]
        self.conversion = None
        self._inside = None

    def convert(self, cache, deflection=None):
        if self.conversion is not None:
            return self.conversion
        if self.mesh is not None:
            c = S.convertMesh(self.mesh)
        elif self.facets is not None:
            c = S.convertFacets(*self.facets)
        else:
            parts = []
            for solid, placement in self.shapes:
                parts.append(_convertCached(solid, cache, deflection)
                             .moved(*_matrix(placement)))
            c = S.union(parts)
        self.conversion = c
        return c

    def bounds(self):
        if self.mesh is not None:
            b = self.mesh.BoundBox
            boxes = [((b.XMin, b.YMin, b.ZMin), (b.XMax, b.YMax, b.ZMax))]
        elif self.facets is not None:
            p = np.array([[v[0], v[1], v[2]] for v in self.facets[0]])
            boxes = [(p.min(axis=0), p.max(axis=0))]
        else:
            boxes = []
            for solid, placement in self.shapes:
                s = solid.copy(False, False)
                s.Placement = placement
                b = s.BoundBox
                boxes.append(((b.XMin, b.YMin, b.ZMin),
                              (b.XMax, b.YMax, b.ZMax)))
        return (np.min([b[0] for b in boxes], axis=0),
                np.max([b[1] for b in boxes], axis=0))

    def insidePoints(self, n=150):
        """Points inside the converted solid (frame of the volume)."""
        if self._inside is None:
            lo, hi = self.bounds()
            rng = np.random.default_rng(5)
            got, tries = [], 0
            while sum(map(len, got)) < n and tries < 60:
                p = lo + rng.random((400, 3)) * (hi - lo)
                got.append(p[self.conversion.contains(p)])
                tries += 1
            self._inside = np.vstack(got)[:n]
        return self._inside


def _matrix(placement):
    """(R, t) of a placement"""
    m = placement.toMatrix()
    R = np.array([[m.A11, m.A12, m.A13], [m.A21, m.A22, m.A23],
                  [m.A31, m.A32, m.A33]])
    R[np.abs(R) < 1e-15] = 0.0
    return R, np.array([m.A14, m.A24, m.A34])


def _convertCached(solid, cache, deflection):
    """Copies of one solid share the conversion.  Links and arrays of links
    are the same shape in another place; other copies have to be recognised."""
    for known, c, _ in cache:
        if solid.isPartner(known) and solid.Orientation == known.Orientation:
            return c
    bare = solid.copy(False, False)
    bare.Placement = Placement()
    marks = _landmarks(bare)
    for known, c, old in cache:
        move = _congruent(bare, marks, old)
        if move is not None:
            return c.moved(*move)
    c = S.convertSolid(bare, deflection)
    cache.append((bare, c, marks))
    return c


def _landmarks(solid):
    """volume, points that move with the solid, and labelled test points"""
    pts = [v.Point for v in solid.Vertexes]
    for x in list(solid.Edges) + list(solid.Faces):
        try:
            pts.append(x.CenterOfMass)
        except Exception:
            pass
    pts.append(solid.CenterOfMass)
    counts = (len(solid.Vertexes), len(solid.Edges), len(solid.Faces))
    b = solid.BoundBox
    rng = np.random.default_rng(9)
    lo = np.array([b.XMin, b.YMin, b.ZMin])
    test = lo + rng.random((40, 3)) * [b.XLength, b.YLength, b.ZLength]
    return dict(volume=solid.Volume, counts=counts, test=test, solid=solid,
                diag=b.DiagonalLength,
                pts=np.array([[p.x, p.y, p.z] for p in pts]))


def _congruent(solid, new, old):
    """(R, t) that takes the old solid to the new one, or None"""
    if new["counts"] != old["counts"] or len(new["pts"]) != len(old["pts"]) \
            or abs(new["volume"] - old["volume"]) > 1e-7 * old["volume"]:
        return None
    a, b = old["pts"], new["pts"]
    ca, cb = a.mean(axis=0), b.mean(axis=0)
    U, _, Vt = np.linalg.svd((a - ca).T @ (b - cb))
    fix = np.diag([1.0, 1.0, np.sign(np.linalg.det(Vt.T @ U.T))])
    R = Vt.T @ fix @ U.T
    if np.abs(R - np.eye(3)).max() < 1e-10:
        R = np.eye(3)
    R[np.abs(R) < 1e-15] = 0.0
    t = cb - R @ ca
    if np.abs(a @ R.T + t - b).max() > 1e-7 * old["diag"] + 1e-7:
        return None
    from FreeCAD import Vector
    if "labels" not in old:
        old["labels"] = [old["solid"].isInside(Vector(*p), 1e-7, True)
                         for p in old["test"]]
    for p, label in zip(old["test"] @ R.T + t, old["labels"]):
        if solid.isInside(Vector(*p), 1e-7, True) != label:
            return None
    return R, t


def solidsOf(shape):
    """[(solid without placement, placement)]"""
    import Part
    found = list(shape.Solids)
    # some STEP files have closed surfaces in place of solids
    used = {shell.hashCode() for s in found for shell in s.Shells}
    for shell in shape.Shells:
        if shell.isClosed() and shell.hashCode() not in used:
            try:
                found.append(Part.Solid(shell))
            except Exception:
                pass
    out = []
    for solid in found:
        if solid.Volume == 0:
            continue
        placement = solid.Placement
        bare = solid.copy(False, False)
        bare.Placement = Placement()
        out.append((bare, placement))
    return out


SKIPPED = ("App::Origin", "App::Plane", "App::Line", "App::Point",
           "Sketcher::SketchObject", "App::FeaturePython",
           "Spreadsheet::Sheet")


def ingredient(obj):
    """A hidden solid that another one is made from, perhaps by way of an
    array or a mirror that is itself out of sight."""
    if getattr(obj, "Visibility", True) or obj.isDerivedFrom("App::Part"):
        return False
    for user in obj.InList:
        if user.isDerivedFrom("Part::Feature") and \
                not user.isDerivedFrom("PartDesign::Body") and \
                not hasattr(user, "LinkedObject"):
            GDMLLog.info(f"{obj.Label}: hidden and used to make "
                         f"{user.Label}, not exported itself")
            return True
    return False


def withMirrored(objects):
    """Mirroring something does not use it up: what is mirrored stays, if it
    can be seen, although the tree shows it under its mirror image."""
    out = []
    for o in objects:
        chain = [o]
        while chain[-1].isDerivedFrom("Part::Mirroring") and \
                chain[-1].Source is not None:
            chain.append(chain[-1].Source)
        for source in reversed(chain[1:]):
            if getattr(source, "Visibility", True) and source not in out \
                    and source not in objects:
                out.append(source)
        out.append(o)
    return out


class Reader:
    def __init__(self, defaultMaterial):
        self.default = defaultMaterial
        self.cache = {}
        self.guessed = set()

    # --- materials
    def material(self, obj, depth=0):
        """As the GDML exporter: the object's own material, else that of
        what it was made from; then FreeCAD's own material; else default."""
        m = self._material(obj, depth)
        if m is None:
            self.guessed.add(obj.Label)
            return self.default
        return m

    def _material(self, obj, depth):
        if obj is None or depth > 30:
            return None
        m = getattr(obj, "material", None)
        if isinstance(m, str) and m and not \
                _names()._isReactorContainer(m):
            return m
        own = self._shapeMaterial(obj)
        if own:
            return own
        linked = getattr(obj, "LinkedObject", None)
        if linked is not None and not isinstance(linked, (tuple, list)):
            return self._material(linked, depth + 1)
        for prop in ("Base", "Source", "Shapes", "Objects", "Links",
                     "Sections", "BaseFeature"):
            try:
                value = getattr(obj, prop)
            except Exception:
                continue
            if isinstance(value, (tuple, list)):
                value = value[0] if value else None
            if hasattr(value, "TypeId"):
                m = self._material(value, depth + 1)
                if m:
                    return m
        return None

    @staticmethod
    def _shapeMaterial(obj):
        """FreeCAD's material card, for the few with a clear G4_* match."""
        try:
            name = obj.ShapeMaterial.Name
        except Exception:
            return None
        for start, g4 in (("Aluminum", "G4_Al"), ("Aluminium", "G4_Al"),
                          ("Copper", "G4_Cu"), ("Iron", "G4_Fe"),
                          ("Lead", "G4_Pb"), ("Titanium", "G4_Ti"),
                          ("Tungsten", "G4_W"), ("Gold", "G4_Au"),
                          ("Silver", "G4_Ag"), ("Water", "G4_WATER"),
                          ("Concrete", "G4_CONCRETE"),
                          ("Stainless", "G4_STAINLESS-STEEL"),
                          ("Brass", "G4_BRASS"), ("PTFE", "G4_TEFLON")):
            if name.startswith(start):
                return g4
        return None

    # --- structure
    def items(self, obj):
        """What obj contributes to the frame of its parent."""
        if obj is None or getattr(obj, "exportFlag", True) is False \
                or obj.Label.startswith("NOT_Expanded") \
                or obj.TypeId in SKIPPED:
            return []
        G = _names()
        if G._isPlainLink(obj):
            return self._link(obj)
        if obj.isDerivedFrom("App::Part") or (
                G._hasExtension(obj, "App::GeoFeatureGroupExtension")
                and not obj.isDerivedFrom("PartDesign::Body")):
            return [(obj.Placement * p, v) for p, v in self.contents(obj)]
        if obj.TypeId in ("App::DocumentObjectGroup",
                          "App::DocumentObjectGroupPython") \
                or obj.TypeId.startswith("Assembly::"):
            return [i for o in getattr(obj, "Group", []) or []
                    for i in self.items(o)]
        if G.isArrayType(obj) and self._baseIsPart(obj):
            return self._arrayOfParts(obj)
        if obj.isDerivedFrom("Part::Mirroring") and obj.Source is not None \
                and obj.Source.isDerivedFrom("App::Part"):
            return self._mirrorOfPart(obj)
        return self._solid(obj)

    @staticmethod
    def _baseIsPart(array):
        base = getattr(array, "Base", None)
        for _ in range(20):
            if base is None:
                return False
            if base.TypeId == "App::Link":
                base = base.LinkedObject
            elif base.isDerivedFrom("App::Part"):
                return True
            elif _names().isArrayType(base):
                base = getattr(base, "Base", None)
            else:
                return False
        return False

    def contents(self, part):
        """Items in the part's own frame (without its Placement)."""
        if part in self.cache:
            return self.cache[part]
        self.cache[part] = []                    # against cycles
        members = [m for m in _names()._modelChildren(part)
                   if m is not None and m.TypeId not in SKIPPED
                   and not ingredient(m)]
        members = withMirrored(members)
        groups = [(m, self.items(m)) for m in members]
        groups = [(m, i) for m, i in groups if i]
        out = [i for _, g in groups for i in g]
        if len(groups) > 1 and self._isMother(groups):
            mother = groups[0][1][0][1]
            P = groups[0][1][0][0]
            back = P.inverse()
            copy = Volume(part.Label, mother.material, mother.shapes,
                          mother.mesh, mother.facets)
            copy.children = [(back * p, v) for _, g in groups[1:]
                             for p, v in g]
            out = [(P, copy)]
        elif len(out) == 1 and not out[0][1].children:
            # one solid in a Part: the Part is the volume
            P, v = out[0]
            one = Volume(part.Label, v.material, v.shapes, v.mesh, v.facets)
            out = [(P, one)]
        self.cache[part] = out
        return out

    def _isMother(self, groups):
        first, items = groups[0]
        if len(items) != 1 or items[0][1].children \
                or first.isDerivedFrom("App::Part") \
                or _names()._isPlainLink(first):
            return False
        P, mother = items[0]
        if not mother.shapes:
            return False
        second = groups[1][0]
        if not (second.isDerivedFrom("App::Part")
                or second.TypeId == "App::Link"
                or _names().isArrayType(second)):
            return False
        # do the others lie in the material of the first?
        inside = total = 0
        rng = np.random.default_rng(3)
        for _, group in groups[1:]:
            for p, v in group[:20]:
                for q in _samplePoints(v, rng, 6):
                    w = p.multVec(q)
                    total += 1
                    inside += any(
                        s.isInside((P * sp).inverse().multVec(w), 1e-6, True)
                        for s, sp in mother.shapes)
        return total == 0 or inside >= 0.2 * total

    def _link(self, obj):
        target = obj.LinkedObject
        if isinstance(target, (tuple, list)):
            target = target[0] if target else None
        count = getattr(obj, "ElementCount", 0) or 0
        scale = getattr(obj, "Scale", 1.0)
        vector = getattr(obj, "ScaleVector", None)
        scaled = scale != 1.0 or (vector is not None and
                                  tuple(vector) != (1.0, 1.0, 1.0))
        if target is None:                       # App::LinkGroup
            return [(obj.Placement * p, v)
                    for e in getattr(obj, "ElementList", []) or []
                    for p, v in self.items(e)]
        if scaled or (count and getattr(obj, "ScaleList", None) and any(
                tuple(s) != (1.0, 1.0, 1.0) for s in obj.ScaleList)):
            return self._solid(obj)              # its shape has the scale
        if count:
            # elements shown in the tree have placements of their own
            places = [e.Placement for e in
                      getattr(obj, "ElementList", []) or []]
            if len(places) != count:
                places = list(getattr(obj, "PlacementList", []) or [])
            places = [obj.Placement * p for p in places]
        else:
            places = [obj.Placement]
        base = self.items(target)
        if not getattr(obj, "LinkTransform", False):
            undo = target.Placement.inverse()
            base = [(undo * p, v) for p, v in base]
        out = []
        for i, place in enumerate(places):
            for p, v in base:
                named = Volume(obj.Label + (f"_{i}" if count else ""),
                               v.material, v.shapes, v.mesh, v.facets)
                named.children = v.children
                out.append((place * p, named if len(base) == 1 else v))
        return out

    def _arrayOfParts(self, array):
        """The contents come from the Part (or the inner array of Parts), the
        copies' placements from the solids in the array's shape: copy k of
        solid 0 is solid 0 moved by the placement wanted."""
        import Part
        base = array.Base
        items = self.items(base)
        copies = array.Shape.Solids
        try:
            original = Part.getShape(base).Solids
        except Exception:
            original = []
        m = len(original)
        # The array's shape can be older than the Part, or lack what was
        # hidden: use it only if every copy is all there.
        if m and copies and len(copies) % m == 0 and all(
                abs(c.Volume - original[k % m].Volume)
                <= 1e-6 * abs(c.Volume) for k, c in enumerate(copies)):
            undo = original[0].Placement.inverse()
            moves = [copies[k].Placement * undo
                     for k in range(0, len(copies), m)]
        else:
            # hidden or changed since the array was made: work the
            # placements out from its settings, as the GDML exporter does
            from .. import arrayUtils
            where, turn = base.Placement.Base, base.Placement.Rotation
            if arrayUtils.typeOfArray(array) == "polar":
                where = turn.inverted() * where
            undo = base.Placement.inverse()
            moves = [array.Placement * q * undo for q in
                     arrayUtils.placementList(array, offsetVector=where,
                                              rot=turn) or []]
        return [(move * p, v) for move in moves for p, v in items]

    def _mirrorOfPart(self, obj):
        """The mirror image of each solid, with its own material"""
        import Part
        base = getattr(obj, "Base", FreeCAD.Vector())
        out = []

        def add(items, above):
            for p, v in items:
                place = above * p
                shapes = []
                for solid, q in v.shapes:
                    s = solid.copy()
                    s.Placement = place * q
                    shapes += solidsOf(Part.Shape(
                        s.mirror(base, obj.Normal)))
                if shapes:
                    out.append((obj.Placement, Volume(
                        f"{obj.Label}_{v.name}", v.material, shapes)))
                else:
                    GDMLLog.warning(f"{obj.Label}: cannot mirror the mesh "
                                    f"{v.name}")
                add(v.children, place)

        add(self.items(obj.Source), Placement())
        return out

    def _solid(self, obj):
        import Part
        name = obj.Label
        kind = getattr(getattr(obj, "Proxy", None), "Type", "")
        if kind == "GDMLGmshTessellated":
            vertex = getattr(obj.Proxy, "vertex", None)
            facets = getattr(obj.Proxy, "facets", None)
            if vertex and facets:
                mul = _names().GDMLShared.getMult(obj)
                pts = [(v[0] * mul, v[1] * mul, v[2] * mul) for v in vertex]
                v = Volume(name, self.material(obj), facets=(pts, facets))
                return [(obj.Placement, v)]
        if obj.isDerivedFrom("Mesh::Feature"):
            mesh = obj.Mesh.copy()
            mesh.Placement = Placement()
            if not mesh.CountFacets:
                return []
            return [(obj.Placement, Volume(name, self.material(obj),
                                           mesh=mesh))]
        if not hasattr(obj, "Shape") and not hasattr(obj, "LinkedObject"):
            return []
        try:
            shape = Part.getShape(obj)
        except Exception:
            shape = getattr(obj, "Shape", None)
        if shape is None or shape.isNull():
            return []
        found = solidsOf(shape)
        if not found:
            if shape.Faces:
                GDMLLog.warning(f"{name}: not a solid (open surface), "
                                "not exported")
            return []
        material = self.material(obj)
        if len(found) > 1 and _names().isArrayType(obj):
            return [(p, Volume(f"{name}_{i}", material, [(s, Placement())]))
                    for i, (s, p) in enumerate(found)]
        place = obj.Placement if hasattr(obj, "Placement") else Placement()
        back = place.inverse()
        return [(place, Volume(name, material,
                               [(s, back * p) for s, p in found]))]


def _samplePoints(volume, rng, n):
    """A few points in the material of a volume that is not converted yet."""
    from FreeCAD import Vector
    if not volume.shapes:
        lo, hi = volume.bounds()
        return [Vector(*(0.5 * (lo + hi)))]
    solid, place = volume.shapes[0]
    b = solid.BoundBox
    lo = np.array([b.XMin, b.YMin, b.ZMin])
    hi = np.array([b.XMax, b.YMax, b.ZMax])
    out = []
    for _ in range(200):
        q = Vector(*(lo + rng.random(3) * (hi - lo)))
        if solid.isInside(q, 1e-6, False):
            out.append(place.multVec(q))
            if len(out) == n:
                break
    return out
