"""Volumes -> OpenMC cells, universes, surfaces and materials -> XML.

A volume with daughters becomes a universe: one cell per daughter and one
cell with the volume's own material everywhere else.  The cell that is filled
with it has the volume's shape as its region.  Copies share the universe.
"""

import math
import xml.etree.ElementTree as ET

import numpy as np

from .. import GDMLLog
from . import solids as S
from .materials import MaterialError
from .scene import _matrix
from .surfaces import Plane, Torus, land, lnot, renumber, to_text


MANY = 40           # surfaces, for a universe of its own


def _num(x):
    return repr(float(x)) if x else "0.0"


def _turn(F):
    """Placement that turns the axes into the columns of F"""
    import FreeCAD
    m = FreeCAD.Matrix(F[0, 0], F[0, 1], F[0, 2], 0, F[1, 0], F[1, 1],
                       F[1, 2], 0, F[2, 0], F[2, 1], F[2, 2], 0)
    return FreeCAD.Placement(m)


class _Placed:
    def __init__(self, placement, volume, cache, deflection):
        self.placement, self.volume = placement, volume
        self.R, self.t = _matrix(placement)
        self.local = volume.convert(cache, deflection)
        self.conversion = self.local.moved(self.R, self.t)
        self.points = volume.insidePoints() @ self.R.T + self.t
        lo, hi = volume.bounds()
        c = np.array([[x, y, z] for x in (lo[0], hi[0])
                      for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
        c = c @ self.R.T + self.t
        self.lo, self.hi = c.min(axis=0), c.max(axis=0)
        self.wrapped = None             # (F, lo, hi) of its own box
        self.crowded = False            # needs one, but there is no room

    def oblique(self):
        return any(isinstance(s, Torus) and s.axis_index() is None
                   for s in self.conversion.surfaces)

    def box(self):
        F, lo, hi = self.wrapped
        planes = []
        for i in range(3):
            planes += [Plane(F[:, i], lo[i]).moved(self.R, self.t),
                       Plane(F[:, i], hi[i]).moved(self.R, self.t)]
        return S.Conversion(planes, ("&", 1, -2, 3, -4, 5, -6), "exact")

    def boxes(self):
        """Boxes round the volume, in its frame: (F, lo, hi), the columns of
        F being the box's axes.  Along the frame's axes first, then along
        the solid's own."""
        g = 1e-3 * float(np.linalg.norm(self.hi - self.lo))
        lo, hi = self.volume.bounds()
        yield np.eye(3), lo - g, hi + g
        if len(self.volume.shapes) != 1:
            return
        solid, place = self.volume.shapes[0]
        solid = solid.copy(False, False)
        solid.Placement = place
        m = solid.MatrixOfInertia
        _, F = np.linalg.eigh(np.array([[m.A11, m.A12, m.A13],
                                        [m.A21, m.A22, m.A23],
                                        [m.A31, m.A32, m.A33]]))
        if np.linalg.det(F) < 0:
            F[:, 0] = -F[:, 0]
        turned = solid.copy(False, False)
        turned.Placement = _turn(F).inverse() * place
        b = turned.BoundBox
        yield (F, np.array([b.XMin, b.YMin, b.ZMin]) - g,
               np.array([b.XMax, b.YMax, b.ZMax]) + g)


class Model:
    def __init__(self, library, deflection=None):
        self.library, self.deflection = library, deflection
        self.surfaces, self._index = [], {}
        self.cells, self.universes = [], 0
        self.materials, self.cache = {}, []
        self._universeOf = {}
        self.report = []                # (name, Conversion)

    # --- surfaces
    def _surface(self, s):
        kind, coeffs, sign = s.openmc()
        coeffs = tuple(float(c) + 0.0 for c in coeffs)
        key = round(coeffs[-1] * 1e5)
        for k in (key, key - 1, key + 1):
            for i in self._index.get((kind, k), ()):
                other = self.surfaces[i - 1]["coeffs"]
                if all(abs(a - b) <= 1e-8 * max(1.0, abs(a))
                       if j >= len(coeffs) - 1 or kind != "plane"
                       else abs(a - b) <= 1e-10
                       for j, (a, b) in enumerate(zip(coeffs, other))):
                    return i * sign
        self.surfaces.append({"type": kind, "coeffs": coeffs,
                              "boundary": None})
        i = len(self.surfaces)
        self._index.setdefault((kind, key), []).append(i)
        return i * sign

    def _numbers(self, conversion):
        return {i + 1: self._surface(s)
                for i, s in enumerate(conversion.surfaces)}

    def _region(self, conversion):
        return renumber(conversion.region, self._numbers(conversion))

    # --- materials
    def material(self, name):
        """id of the material, or 'void'"""
        if name is None:
            return "void"
        if name not in self.materials:
            try:
                m = self.library.material(name)
            except MaterialError as e:
                GDMLLog.error(f"material {name}: {e} - written as void")
                m = None
            self.materials[name] = m
        if self.materials[name] is None:
            return "void"
        used = [n for n, m in self.materials.items() if m is not None]
        return used.index(name) + 1

    # --- cells
    def _cell(self, name, universe, region, material=None, fill=None,
              placement=None):
        """region as in surfaces.py: None is nothing, True everything."""
        if region is None:
            return
        self.cells.append(dict(name=name, universe=universe, region=region,
                               material=material, fill=fill,
                               placement=placement))

    def _universe(self):
        self.universes += 1
        return self.universes

    def universe(self, volume):
        key = id(volume.children) if volume.children else id(volume)
        key = (key, volume.material)
        if key not in self._universeOf:
            u = self._universe()
            self._universeOf[key] = u
            self.fill(u, volume.children, volume.material, volume.name,
                      mother=volume.conversion)
        return self._universeOf[key]

    def fill(self, u, items, material, name, within=None, mother=None):
        """Cells of universe u: the items, and material everywhere else
        (inside the region `within`, if given)."""
        placed = []
        for placement, volume in items:
            try:
                p = _Placed(placement, volume, self.cache, self.deflection)
            except ValueError as e:
                GDMLLog.error(f"{volume.name}: not exported - {e}")
                continue
            if not len(p.points):
                GDMLLog.warning(f"{volume.name}: too thin to check for "
                                "overlaps")
            placed.append(p)
            if not any(v is volume for _, v, _ in self.report):
                self.report.append((volume.name, volume, p.local))
            if mother is not None and len(p.points):
                out = 1.0 - mother.contains(p.points).mean()
                if out > 0:
                    GDMLLog.warning(
                        f"{volume.name} sticks out of {name}: about "
                        f"{100 * out:.0f} % of it is cut off")
        self._ownBoxes(placed)
        cut = self._overlaps(placed, name)
        crowd = [i for i, p in enumerate(placed) if p.crowded]
        alone = [i for i, p in enumerate(placed) if not p.crowded]
        regions = {i: self._region(p.box() if p.wrapped else p.conversion)
                   for i, p in enumerate(placed) if i in alone
                   or any(i in cut[j] for j in alone)}
        taken = []
        for i in alone:
            p = placed[i]
            v = p.volume
            region = land(regions[i], *(lnot(regions[j]) for j in cut[i]))
            if p.wrapped:
                inner = self._universe()
                self._cell(v.name, u, region, fill=inner,
                           placement=p.placement)
                self._inOwnBox(p.local, v, inner, material)
            else:
                self._contents(v, u, region, p.placement)
            if any(j in crowd for j in cut[i]):
                taken.append(region)
            else:
                # with what was cut out: that is some other volume's
                taken.append(regions[i])
        filled = taken
        if crowd:
            filled.append(self._crowd(placed, crowd, cut, filled, u,
                                      material, name))
        rest = land(within if within is not None else True,
                    *(lnot(r) for r in filled))
        self._cell(name, u, rest, material=material)

    def _inOwnBox(self, conversion, v, u, material):
        """The volume and what is around it, block by block if it has many
        facets: OpenMC then looks at the facets of one block at a time."""
        numbers = self._numbers(conversion)
        for block, region in conversion.pieces or \
                [(True, conversion.region)]:
            block = renumber(block, numbers)
            region = renumber(region, numbers)
            self._contents(v, u, land(block, region), None)
            self._cell(v.name + " surroundings", u,
                       land(block, lnot(region)), material=material)

    def _crowd(self, placed, crowd, cut, others, u, material, name):
        """Faceted volumes too close together for a box each get one box for
        all, cut into blocks they share.  Returns its region."""
        polygons = [placed[i].conversion.polygons for i in crowd]
        surfaces, blocks = S.sharedBlocks(polygons)
        pts = np.vstack([np.vstack(p) for p in polygons])
        g = 1e-3 * float(np.linalg.norm(np.ptp(pts, axis=0)))
        lo, hi = pts.min(axis=0) - g, pts.max(axis=0) + g
        planes = []
        for i in range(3):
            planes += [Plane(np.eye(3)[i], lo[i]), Plane(np.eye(3)[i], hi[i])]
        box = self._region(S.Conversion(
            planes, ("&", 1, -2, 3, -4, 5, -6), "exact"))
        inner = self._universe()
        self._cell(name + " (faceted volumes)", u,
                   land(box, *(lnot(r) for r in others)), fill=inner)
        numbers = {k + 1: self._surface(s) for k, s in enumerate(surfaces)}
        for block, regions in blocks:
            block = renumber(block, numbers)
            here = {crowd[k]: renumber(r, numbers)
                    for k, r in regions.items() if r is not None}
            for i, r in here.items():
                self._contents(placed[i].volume, inner, land(
                    block, r, *(lnot(here[j]) for j in cut[i] if j in here)),
                    placed[i].placement)
            rest = land(block, *(lnot(r) for r in here.values()))
            self._cell(name, inner, rest, material=material)
        return box

    def _contents(self, v, u, region, placement):
        if v.children:
            self._cell(v.name, u, region, fill=self.universe(v),
                       placement=placement)
        else:
            self._cell(v.name, u, region, material=v.material)

    def _ownBoxes(self, placed):
        """A box, turned with the volume, for a universe of its own, if
        nothing else is in it.  Needed when the placement tilts a torus
        (OpenMC's have axes along x, y or z; without room it is faceted), and
        faster for volumes with many surfaces: outside the box OpenMC does
        not have to look at them."""
        for p in placed:
            tilted = p.oblique()
            if not tilted and len(p.local.surfaces) < MANY:
                continue
            if not any(isinstance(s, Torus) and s.axis_index() is None
                       for s in p.local.surfaces):
                for box in p.boxes():
                    if not any(self._reaches(p, box, q) for q in placed
                               if q is not p and len(q.points)):
                        p.wrapped = box
                        break
            if p.wrapped:
                continue
            if not tilted:
                p.crowded = p.conversion.polygons is not None
                continue
            parts = [S.facetedRegion(s, "torus with an oblique axis",
                                     self.deflection)
                     .moved(*_matrix(place)) for s, place in p.volume.shapes]
            p.local = S.union(parts)
            p.conversion = p.local.moved(p.R, p.t)
            self.report = [(n, v, p.local if v is p.volume else c)
                           for n, v, c in self.report]

    @staticmethod
    def _reaches(p, box, q):
        """Does q come into the box round p?"""
        import Part
        from FreeCAD import Vector
        F, lo, hi = box
        a, b = q.volume.bounds()
        c = np.array([[x, y, z] for x in (a[0], b[0]) for y in (a[1], b[1])
                      for z in (a[2], b[2])])
        c = (c @ q.R.T + q.t - p.t) @ p.R @ F
        if (c.max(axis=0) < lo).any() or (c.min(axis=0) > hi).any():
            return False
        if not q.volume.shapes:
            return True
        # OCC's distance is not to be trusted alone: first any point of q
        pts = [q.points] + [np.vstack(x) for x in
                            [q.conversion.polygons] if x is not None]
        c = (np.vstack(pts) - p.t) @ p.R @ F
        if ((c > lo) & (c < hi)).all(axis=1).any():
            return True
        solid = Part.makeBox(*(hi - lo), Vector(*lo))
        solid.Placement = p.placement * _turn(F) * solid.Placement
        for s, place in q.volume.shapes:
            other = s.copy(False, False)
            other.Placement = q.placement * place
            if solid.distToShape(other)[0] <= 0:
                return True
        return False

    def _overlaps(self, placed, name):
        """cut[i]: items to take out of item i"""
        cut = [[] for _ in placed]
        said = 0
        order = sorted(range(len(placed)), key=lambda i: placed[i].lo[0])
        for a, i in enumerate(order):
            p = placed[i]
            eps = 1e-6 * float(np.linalg.norm(p.hi - p.lo))
            for j in order[a + 1:]:
                q = placed[j]
                if q.lo[0] > p.hi[0] - eps:
                    break
                if (q.lo > p.hi - eps).any() or (p.lo > q.hi - eps).any():
                    continue
                inJ = q.conversion.contains(p.points).mean() \
                    if len(p.points) else 0.0
                inI = p.conversion.contains(q.points).mean() \
                    if len(q.points) else 0.0
                if inJ == 0 and inI == 0:
                    continue
                first, second = min(i, j), max(i, j)
                if inJ > 0.99 and inJ >= inI:
                    winner, loser = i, j
                elif inI > 0.99:
                    winner, loser = j, i
                else:
                    winner, loser = first, second
                cut[loser].append(winner)
                how = "lies inside" if max(inI, inJ) > 0.99 else "overlaps"
                said += 1
                if said <= 10:
                    GDMLLog.warning(
                        f"{name}: {placed[winner].volume.name} {how} "
                        f"{placed[loser].volume.name}; the shared space is "
                        f"given to {placed[winner].volume.name}")
        if said > 10:
            GDMLLog.warning(f"{name}: and {said - 10} more overlaps")
        return cut

    # --- the whole model
    def build(self, items):
        root = self._universe()
        self.root = root
        if len(items) == 1 and items[0][1].children:
            world = _Placed(*items[0], self.cache, self.deflection)
            self.report.append((world.volume.name, world.volume, world.local))
            r = world.conversion.region
            convex = isinstance(r, int) or (
                r[0] == "&" and all(isinstance(x, int) for x in r[1:]))
            if convex and not world.oblique():
                region = self._region(world.conversion)
                for k in ([region] if isinstance(region, int)
                          else region[1:]):
                    self.surfaces[abs(k) - 1]["boundary"] = "vacuum"
                self._contents(world.volume, root, region,
                               world.placement)
                self.lo, self.hi = world.lo, world.hi
                return
        if not items:
            raise ValueError("nothing to export: no solids found")
        boxes = [_bounds(p, v) for p, v in items]
        lo = np.min([b[0] for b in boxes], axis=0)
        hi = np.max([b[1] for b in boxes], axis=0)
        pad = max(10.0, 0.1 * float((hi - lo).max()))
        self.lo, self.hi = lo - pad, hi + pad
        planes = []
        for i in range(3):
            planes += [Plane(np.eye(3)[i], self.lo[i]),
                       Plane(np.eye(3)[i], self.hi[i])]
        region = self._region(S.Conversion(
            planes, ("&", 1, -2, 3, -4, 5, -6), "exact"))
        for k in region[1:]:
            self.surfaces[abs(k) - 1]["boundary"] = "vacuum"
        self.fill(root, items, None, "Outside", within=region)

    # --- XML
    def _materialsXML(self):
        out = ET.Element("materials")
        for cell in self.cells:                      # fixes the ids
            if cell["fill"] is None:
                self.material(cell["material"])
        n = 0
        for name, m in self.materials.items():
            if m is None:
                continue
            n += 1
            e = ET.SubElement(out, "material", id=str(n), name=name)
            if m.temperature is not None and \
                    abs(m.temperature - 293.15) > 0.5:
                e.set("temperature", _num(m.temperature))
            ET.SubElement(e, "density", units="g/cm3", value=_num(m.density))
            for k, v in m.nuclides.items():
                ET.SubElement(e, "nuclide", name=k, ao=f"{v:.8g}")
        return out

    def _geometryXML(self):
        out = ET.Element("geometry")
        for i, c in enumerate(self.cells, 1):
            e = ET.SubElement(out, "cell", id=str(i), name=c["name"],
                              universe=str(c["universe"]))
            if c["fill"] is None:
                e.set("material", str(self.material(c["material"])))
            else:
                e.set("fill", str(c["fill"]))
                if c["placement"] is not None:
                    R, t = _matrix(c["placement"])
                    if np.abs(R - np.eye(3)).max() > 1e-14:
                        # OpenMC turns global into local coordinates
                        e.set("rotation", " ".join(map(_num, R.T.ravel())))
                    if np.abs(t).max() > 0:
                        e.set("translation",
                              " ".join(_num(x / 10.0) for x in t))
            if c["region"] is not True:
                e.set("region", to_text(c["region"]))
        for i, s in enumerate(self.surfaces, 1):
            e = ET.SubElement(out, "surface", id=str(i), type=s["type"],
                              coeffs=" ".join(map(_num, s["coeffs"])))
            if s["boundary"]:
                e.set("boundary", s["boundary"])
        return out

    def _settingsXML(self):
        """Enough for the file to run; the physics is the user's to set."""
        out = ET.Element("settings")
        ET.SubElement(out, "run_mode").text = "fixed source"
        ET.SubElement(out, "particles").text = "1000"
        ET.SubElement(out, "batches").text = "10"
        source = ET.SubElement(out, "source", type="independent",
                               strength="1.0", particle="neutron")
        space = ET.SubElement(source, "space", type="box")
        ET.SubElement(space, "parameters").text = " ".join(
            _num(x / 10.0) for x in (*self.lo, *self.hi))
        energy = ET.SubElement(source, "energy", type="discrete")
        ET.SubElement(energy, "parameters").text = "1000000.0 1.0"
        return out

    def _plotsXML(self):
        out = ET.Element("plots")
        mid, size = 0.05 * (self.lo + self.hi), 0.1 * (self.hi - self.lo)
        for i, (basis, a, b) in enumerate((("xy", 0, 1), ("xz", 0, 2),
                                           ("yz", 1, 2)), 1):
            n = 1000.0 / max(size[a], size[b])
            e = ET.SubElement(out, "plot", id=str(i), basis=basis,
                              type="slice", color_by="material",
                              filename=f"slice_{basis}")
            ET.SubElement(e, "origin").text = " ".join(map(_num, mid))
            ET.SubElement(e, "width").text = f"{_num(size[a])} {_num(size[b])}"
            ET.SubElement(e, "pixels").text = \
                f"{max(1, math.ceil(size[a] * n))} " \
                f"{max(1, math.ceil(size[b] * n))}"
        return out

    def parts(self):
        return {"materials": self._materialsXML(),
                "geometry": self._geometryXML(),
                "settings": self._settingsXML(), "plots": self._plotsXML()}


def _bounds(placement, volume):
    R, t = _matrix(placement)
    lo, hi = volume.bounds()
    c = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1])
                  for z in (lo[2], hi[2])]) @ R.T + t
    return c.min(axis=0), c.max(axis=0)
