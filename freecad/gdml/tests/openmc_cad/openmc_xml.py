"""Read an OpenMC geometry and say which cell each point is in.

Independent of the exporters it checks: only the XML file goes in (either
exporter's).  Needs numpy; neither FreeCAD nor OpenMC.  check_openmc.py
confirms it against OpenMC itself.  Lengths in cm, as in the file.
"""

import re
import xml.etree.ElementTree as ET

import numpy as np


def _axes(name):
    i = "xyz".index(name[0])
    return (i,) + tuple(k for k in range(3) if k != i)


def surface(kind, c):
    """Function whose sign is OpenMC's sense of the surface."""
    if kind == "plane":
        return lambda p: p @ np.array(c[:3]) - c[3]
    if kind in ("x-plane", "y-plane", "z-plane"):
        i = _axes(kind)[0]
        return lambda p: p[:, i] - c[0]
    if kind == "sphere":
        return lambda p: ((p - c[:3]) ** 2).sum(axis=1) - c[3] ** 2
    if kind.endswith("-cylinder"):
        _, j, k = _axes(kind)
        return lambda p: (p[:, j] - c[0]) ** 2 + (p[:, k] - c[1]) ** 2 \
            - c[2] ** 2
    if kind.endswith("-cone"):
        i, j, k = _axes(kind)
        return lambda p: (p[:, j] - c[j]) ** 2 + (p[:, k] - c[k]) ** 2 \
            - c[3] * (p[:, i] - c[i]) ** 2
    if kind == "quadric":
        a, b, cc, d, e, f, g, h, j, k = c

        def q(p):
            x, y, z = p.T
            return (x * (a * x + d * y + g) + y * (b * y + e * z + h)
                    + z * (cc * z + f * x + j) + k)
        return q
    if kind.endswith("-torus"):
        i, j, k = _axes(kind)

        def t(p):
            q = p - c[:3]
            rho = np.hypot(q[:, j], q[:, k])
            return (q[:, i] / c[4]) ** 2 + ((rho - c[3]) / c[5]) ** 2 - 1
        return t
    raise ValueError("surface type " + kind)


class Geometry:
    def __init__(self, path):
        root = ET.parse(path).getroot()
        geometry = root if root.tag == "geometry" else root.find("geometry")
        self.surfaces, self.types = {}, {}
        for s in geometry.iter("surface"):
            self.surfaces[int(s.get("id"))] = surface(
                s.get("type"), [float(x) for x in s.get("coeffs").split()])
            self.types[int(s.get("id"))] = s.get("type")
        materials = root.find("materials") if root.tag != "geometry" else None
        self.materials = {} if materials is None else {
            m.get("id"): m.get("name") for m in materials.iter("material")}
        self.cells = {}
        for c in geometry.iter("cell"):
            cell = dict(c.attrib)
            cell["tokens"] = re.findall(r"[()|~]|[+-]?\d+",
                                        c.get("region") or "")
            self.cells.setdefault(int(c.get("universe", 0)), []).append(cell)
        filled = {int(c["fill"]) for u in self.cells.values() for c in u
                  if c.get("fill")}
        self.root = next(u for u in self.cells if u not in filled)

    def _region(self, tokens, pts):
        sense = {}

        def half(k):
            if abs(k) not in sense:
                sense[abs(k)] = self.surfaces[abs(k)](pts) > 0
            return sense[abs(k)] if k > 0 else ~sense[abs(k)]

        pos = 0

        def union():
            nonlocal pos
            r = intersection()
            while pos < len(tokens) and tokens[pos] == "|":
                pos += 1
                r = r | intersection()
            return r

        def intersection():
            nonlocal pos
            r = np.ones(len(pts), dtype=bool)
            while pos < len(tokens) and tokens[pos] not in ")|":
                r = r & factor()
            return r

        def factor():
            nonlocal pos
            t = tokens[pos]
            pos += 1
            if t == "~":
                return ~factor()
            if t == "(":
                r = union()
                pos += 1
                return r
            return half(int(t))

        r = union()
        if pos != len(tokens):
            raise ValueError("cannot read region " + " ".join(tokens))
        return r

    def locate(self, pts, universe=None):
        """(cells, count): for each point the list of cells from the root
        down, and how many cells of one universe it is in at most (1 is
        right; 0 is a hole, 2 an overlap)."""
        universe = self.root if universe is None else universe
        pts = np.asarray(pts, dtype=float).reshape(-1, 3)
        found = [[] for _ in pts]
        worst = np.ones(len(pts), dtype=int)
        count = np.zeros(len(pts), dtype=int)
        for cell in self.cells[universe]:
            inside = self._region(cell["tokens"], pts)
            new = inside & (count == 0)
            count += inside
            idx = np.flatnonzero(new)
            if not len(idx):
                continue
            for i in idx:
                found[i].append(cell)
            if cell.get("fill"):
                p = pts[idx]
                if cell.get("translation"):
                    p = p - [float(x) for x in cell["translation"].split()]
                if cell.get("rotation"):
                    r = [float(x) for x in cell["rotation"].split()]
                    if len(r) != 9:
                        raise ValueError("rotation angles are not supported")
                    p = p @ np.reshape(r, (3, 3)).T
                below, w = self.locate(p, int(cell["fill"]))
                for i, b, k in zip(idx, below, w):
                    found[i] += b
                    if k != 1:
                        worst[i] = k
        bad = count != 1
        worst[bad] = count[bad]
        return found, worst
