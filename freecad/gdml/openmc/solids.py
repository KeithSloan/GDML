"""Turn a FreeCAD solid or mesh into an OpenMC region.

Works on the finished shape, not on how it was modelled, so Part,
PartDesign, Assembly, imported STEP and GDML solids all take the same path.

Exact   every face lies on a plane, sphere, cylinder, cone, torus or other
        quadric.  Which combination of half-spaces is the solid is worked
        out from classified points and checked against the solid with fresh
        ones (solidRegion).  Solids with flat faces only are done directly
        from their facets (polyhedronRegion).
Faceted at least one face is freeform, or the exact way did not verify: the
        solid is meshed and the mesh is converted.

Needs FreeCAD and numpy; no GUI.  All lengths in mm.
"""

import math
import time

import numpy as np

from .surfaces import (Plane, Quadric, Torus, evaluate, land, lnot, lor,
                       surface_numbers, renumber)


class Conversion:
    """surfaces + region of one solid, in the solid's own frame.

    pieces: None, or the same solid cut into blocks, [(block, region)]: the
    solid is, within each block, that region.  Outside the solid's bounding
    box the blocks go on for ever."""

    def __init__(self, surfaces, region, method, note="", error=0.0,
                 pieces=None):
        self.surfaces, self.region = list(surfaces), region
        self.pieces, self.polygons = pieces, None
        self.method, self.note, self.error = method, note, error
        self._compact()

    def _compact(self):
        used = surface_numbers(self.region)
        for block, region in self.pieces or ():
            surface_numbers(block, used)
            surface_numbers(region, used)
        used = sorted(used)
        numbers = {old: i + 1 for i, old in enumerate(used)}
        self.surfaces = [self.surfaces[i - 1] for i in used]
        self.region = renumber(self.region, numbers)
        if self.pieces:
            self.pieces = [(renumber(b, numbers), renumber(r, numbers))
                           for b, r in self.pieces]

    def moved(self, R, t):
        c = Conversion([], None, self.method, self.note, self.error)
        c.surfaces = [s.moved(R, t) for s in self.surfaces]
        c.region, c.pieces = self.region, self.pieces
        if self.polygons is not None:
            c.polygons = [np.asarray(p) @ R.T + t for p in self.polygons]
        return c

    def contains(self, pts):
        return evaluate(self.region, self.surfaces, pts)


def union(conversions):
    if len(conversions) == 1:
        return conversions[0]
    surfaces, regions = [], []
    for c in conversions:
        shift = len(surfaces)
        regions.append(renumber(c.region, {i + 1: i + 1 + shift for i in
                                           range(len(c.surfaces))}))
        surfaces += c.surfaces
    methods = {c.method for c in conversions}
    return Conversion(surfaces, lor(*regions),
                      "faceted" if "faceted" in methods else "exact",
                      "; ".join(sorted({c.note for c in conversions if c.note})),
                      max(c.error for c in conversions))


# --- the surface under a face ----------------------------------------------

def _v(vec):
    return np.array([vec.x, vec.y, vec.z])


def _facePoints(face, n=9):
    u0, u1, v0, v1 = face.ParameterRange
    pts = []
    for i in range(n):
        for j in range(n):
            u = u0 + (u1 - u0) * (i + 0.37) / n
            v = v0 + (v1 - v0) * (j + 0.61) / n
            pts.append(_v(face.valueAt(u, v)))
    return np.array(pts)


def fitQuadric(pts, tol):
    """The plane or quadric through points on a freeform face, or None.
    Scaled spheres, elliptical tubes and cones, paraboloids and hyperboloids
    reach us as B-splines that are exactly quadric."""
    centre = pts.mean(axis=0)
    size = np.abs(pts - centre).max()
    if size < 1e-6:
        return None
    q = (pts - centre) / size
    _, s, vt = np.linalg.svd(q - q.mean(axis=0), full_matrices=False)
    plane = Plane(vt[2], vt[2] @ pts.mean(axis=0))
    if np.abs(plane.f(pts)).max() < tol:
        return plane
    x, y, z = q.T
    design = np.column_stack([x * x, y * y, z * z, 2 * x * y, 2 * y * z,
                              2 * x * z, 2 * x, 2 * y, 2 * z, np.ones_like(x)])
    _, s, vt = np.linalg.svd(design, full_matrices=False)
    if s[-2] < 1e-5 * s[0]:
        return None        # more than one quadric goes through these points
    a = vt[-1]
    M = np.array([[a[0], a[3], a[5], a[6]], [a[3], a[1], a[4], a[7]],
                  [a[5], a[4], a[2], a[8]], [a[6], a[7], a[8], a[9]]])
    if np.linalg.norm(M[:3, :3]) < 1e-6 * np.linalg.norm(M):
        return None
    M[np.abs(M) < 1e-10 * np.abs(M).max()] = 0.0
    T = np.eye(4)
    T[:3, :3] /= size
    T[:3, 3] = -centre / size
    surface = Quadric(T.T @ M @ T)
    return surface if surface.distance(pts).max() < tol else None


def faceSurface(face, tol):
    """(Surface or None, [auxiliary surfaces])"""
    s = face.Surface
    kind = type(s).__name__
    if kind == "Plane":
        n = _v(s.Axis)
        return Plane(n, n @ _v(s.Position)), []
    if kind == "Sphere":
        return Quadric.sphere(_v(s.Center), s.Radius), []
    if kind == "Cylinder":
        return Quadric.cylinder(_v(s.Center), _v(s.Axis), s.Radius), []
    if kind == "Cone":
        a, apex = _v(s.Axis), _v(s.Apex)
        return Quadric.cone(apex, a, s.SemiAngle), [Plane(a, a @ apex)]
    if kind == "Toroid":
        if s.MinorRadius >= s.MajorRadius:
            return None, []
        a, c = _v(s.Axis), _v(s.Center)
        return (Torus(c, a, s.MajorRadius, s.MinorRadius),
                [Plane(a, a @ c), Quadric.cylinder(c, a, s.MajorRadius)])
    surface = fitQuadric(_facePoints(face), tol)
    aux = []
    if isinstance(surface, Quadric):
        A, b = surface.M[:3, :3], surface.M[:3, 3]
        w, vec = np.linalg.eigh(A)
        # hyperboloids and elliptical cones: planes through the centre
        if w[0] < 0 < w[2] and np.abs(w).min() > 1e-9 * np.abs(w).max():
            c = -np.linalg.solve(A, b)
            odd = 0 if w[1] > 0 else 2
            aux.append(Plane(vec[:, odd], vec[:, odd] @ c))
    return surface, aux


class _SurfaceSet:
    """Surfaces of one solid, without duplicates."""

    def __init__(self, probe, tol):
        self.items, self.probe, self.tol = [], probe, tol

    def add(self, s):
        """Number (from 1) of this surface, negative if the one already
        there has its sides the other way round."""
        for i, t in enumerate(self.items):
            if type(s) is not type(t):
                continue
            k = 1
            if isinstance(s, Plane):
                k = np.sign(s.n @ t.n)
                same = (np.abs(s.n - k * t.n).max() < 1e-9
                        and np.abs(s.f(self.probe) - k * t.f(self.probe)).max()
                        < self.tol)
            elif isinstance(s, Torus):
                same = (np.abs(s.c - t.c).max() < self.tol
                        and abs(abs(s.a @ t.a) - 1) < 1e-12
                        and abs(s.major - t.major) < self.tol
                        and abs(s.minor - t.minor) < self.tol)
            else:
                a, b = s.M / np.linalg.norm(s.M[:3, :3]), \
                    t.M / np.linalg.norm(t.M[:3, :3])
                k = 1.0 if np.sum(a * b) >= 0 else -1.0
                d = np.abs(Quadric(a - k * b).f(self.probe)).max()
                same = d < self.tol * max(1.0, np.abs(self.probe).max())
            if same:
                return int(k) * (i + 1)
        self.items.append(s)
        return len(self.items)


def _auxiliary(solid, diag):
    """Surfaces that are not faces but may be needed to tell two places
    apart: chords of rounded edges, planes and cylinders through circular
    edges, and last the bounding box."""
    planes = []
    for face in solid.Faces:
        if type(face.Surface).__name__ == "Plane":
            continue
        ends = []
        for e in face.Edges:
            try:
                kind = type(e.Curve).__name__
            except Exception:
                continue           # degenerate edge (pole of a sphere)
            if kind in ("Circle", "Ellipse"):
                c, a = _v(e.Curve.Center), _v(e.Curve.Axis)
                planes.append(Plane(a, a @ c))
                if kind == "Circle":
                    planes.append(Quadric.cylinder(c, a, e.Curve.Radius))
            elif kind in ("Line", "LineSegment") and e.Length > 1e-6:
                ends.append((_v(e.Vertexes[0].Point), _v(e.Vertexes[-1].Point)))
        corners = [_v(v.Point) for v in face.Vertexes]
        for i in range(len(ends)):
            for j in range(i + 1, len(ends)):
                (p, q), (r, _) = ends[i], ends[j]
                n = np.cross(q - p, r - p)
                if np.linalg.norm(n) > 1e-6 * diag * np.linalg.norm(q - p):
                    planes.append(Plane(n, n @ p))
        if 3 <= len(corners) <= 6:
            for i in range(len(corners)):
                p, q, r = (corners[(i + k) % len(corners)] for k in range(3))
                n = np.cross(q - p, r - p)
                if np.linalg.norm(n) > 1e-9 * diag * diag:
                    planes.append(Plane(n, n @ p))
    return planes


def _territories(solid, found, diag, limit):
    """For each face, the surfaces through its edges that fence it in, with
    the side of its own surface that is outside the solid (and the other
    side) - e.g. for a rounded edge: beyond the cylinder and between the two
    planes where the rounding starts.  [(signed surface numbers), ...]"""
    out = []
    tol = 1e-6 * diag
    for face in solid.Faces:
        own, _ = faceSurface(face, 1e-5 + 1e-8 * diag)
        pts = _facePoints(face, 7)
        u0, u1, v0, v1 = face.ParameterRange
        uv = [(u0 + (u1 - u0) * (i + 0.5) / 9, v0 + (v1 - v0) * (j + 0.5) / 9)
              for i in range(9) for j in range(9)]
        uv = [q for q in uv if face.isPartOfDomain(*q)]
        if not uv:
            continue
        pts = np.array([_v(face.valueAt(*q)) for q in uv])
        fences = []
        for e in face.Edges:
            try:
                kind = type(e.Curve).__name__
                if e.isSeam(face):
                    continue
                a, b = e.ParameterRange
                mid = _v(e.valueAt(0.5 * (a + b)))
            except Exception:
                continue
            if kind in ("Circle", "Ellipse", "Hyperbola", "Parabola"):
                n = _v(e.Curve.Axis)
                options = [Plane(n, n @ _v(e.Curve.Center))]
                if kind == "Circle":
                    options.append(Quadric.cylinder(
                        _v(e.Curve.Center), n, e.Curve.Radius))
            elif kind in ("Line", "LineSegment"):
                try:
                    uvm = face.Surface.parameter(e.valueAt(0.5 * (a + b)))
                    n = np.cross(_v(e.valueAt(b)) - _v(e.valueAt(a)),
                                 _v(face.normalAt(*uvm)))
                except Exception:
                    continue
                if np.linalg.norm(n) == 0:
                    continue
                options = [Plane(n, n @ mid)]
            else:
                continue
            for plane in options:
                f = plane.f(pts) / np.maximum(
                    np.linalg.norm(plane.gradient(pts), axis=1), 1e-300)
                if f.min() > -tol and f.max() > tol:
                    side = 1
                elif f.max() < tol and f.min() < -tol:
                    side = -1
                else:
                    continue
                fences.append(side * found.add(plane))
                break
        k = found.add(own)
        fences = [f for f in dict.fromkeys(fences) if abs(f) != abs(k)]
        if fences:
            out += [(k, *fences), (-k, *fences)]
        if len(out) >= limit:
            break
    return out


# --- points and labels -----------------------------------------------------

def _winding(tris, p):
    # written out by component: 20 times faster than np.cross and norm
    ax, ay, az, bx, by, bz, cx, cy, cz = \
        (tris - p).reshape(-1, 9).T
    la = np.sqrt(ax * ax + ay * ay + az * az)
    lb = np.sqrt(bx * bx + by * by + bz * bz)
    lc = np.sqrt(cx * cx + cy * cy + cz * cz)
    det = (ax * (by * cz - bz * cy) + ay * (bz * cx - bx * cz)
           + az * (bx * cy - by * cx))
    den = (la * lb * lc + (ax * bx + ay * by + az * bz) * lc
           + (bx * cx + by * cy + bz * cz) * la
           + (cx * ax + cy * ay + cz * az) * lb)
    return np.arctan2(det, den).sum() / (2 * math.pi)


class _Labeller:
    """Which points are inside the solid?  Every point near a face, edge or
    corner is classified; of the points spread over the volume, those on the
    same side of every surface (auxiliary ones too) are classified by a few
    of them.

    A mesh of the solid decides for points clear of it by more than the mesh
    is out: the winding number is quick, and it is right.  OCC's classifier
    takes 0.1 to 10 ms a point and can be wrong next to an edge, but is all
    there is for the others."""

    def __init__(self, solid, surfaces, natural, margin):
        self.solid, self.surfaces, self.margin = solid, surfaces, margin
        self.natural = natural
        self.flat = all(type(f.Surface).__name__ == "Plane"
                        for f in solid.Faces)
        self.deflection = 3e-4 * solid.BoundBox.DiagonalLength
        self.tris = np.array(_facets(solid, self.deflection))
        volume = np.einsum("ij,ij->i", self.tris[:, 0], np.cross(
            self.tris[:, 1], self.tris[:, 2])).sum() / 6
        self.closed = abs(volume / solid.Volume - 1) < 0.02
        self.fine, self.quick = None, False
        if self.closed and not self.flat:
            # is the winding number of the finer mesh quicker than OCC?
            self.fine = np.array(_facets(solid, self.deflection / 15))
            probe = 0.5 * (self.tris[::len(self.tris) // 7 + 1, 0]
                           + _v(solid.BoundBox.Center))
            t0 = time.perf_counter()
            for p in probe:
                _winding(self.fine, p)
            t1 = time.perf_counter()
            for p in probe:
                self.inside(p)
            self.quick = t1 - t0 < time.perf_counter() - t1

    def inside(self, p):
        from FreeCAD import Vector
        return self.solid.isInside(Vector(*p), 1e-7, False)

    def usable(self, pts):
        ok = np.ones(len(pts), dtype=bool)
        for s in self.surfaces[:self.natural]:
            ok &= s.distance(pts) > self.margin
        return ok

    def each(self, pts):
        if not len(pts):
            return np.zeros(0, dtype=bool)
        if not self.closed:
            return np.array([self.inside(p) for p in pts], dtype=bool)
        out, sure = self.referee(pts) if self.quick else self.vote(pts)
        for i in np.flatnonzero(~sure):
            out[i] = self.inside(pts[i])
        return out

    def signs(self, pts):
        return np.column_stack([s.f(pts) > 0 for s in self.surfaces])

    def vote(self, pts, finer=False):
        """The labels according to the mesh, and which of them can be relied
        on.  finer: a second mesh for the points the first is not sure of."""
        room = np.min([s.distance(pts)
                       for s in self.surfaces[:self.natural]], axis=0)
        sure = (room > 2 * self.deflection) | self.flat
        out = np.zeros(len(pts), dtype=bool)
        for i in np.flatnonzero(sure):
            out[i] = _winding(self.tris, pts[i]) > 0.5
        if finer and not sure.all():
            if self.fine is None:
                self.fine = np.array(_facets(self.solid,
                                             self.deflection / 15))
            for i in np.flatnonzero(~sure
                                    & (room > 2 * self.deflection / 15)):
                sure[i] = True
                out[i] = _winding(self.fine, pts[i]) > 0.5
        return out, sure

    def referee(self, pts):
        return self.vote(pts, finer=True)

    def settle(self, pts, labels):
        """Ask again about points that disagree with most of the others on
        the same side of every surface, or that have hardly any others."""
        _, group, count = np.unique(np.packbits(self.signs(pts), axis=1),
                                    axis=0, return_inverse=True,
                                    return_counts=True)
        group = np.asarray(group).reshape(-1)
        share = np.bincount(group, weights=labels) / count
        odd = np.flatnonzero((count[group] <= 2)
                             | ((share[group] > 0) & (share[group] < 1)
                                & (labels != (share[group] > 0.5))))
        if len(odd):
            labels[odd], sure = self.vote(pts[odd], finer=self.quick)
            keep = np.ones(len(pts), dtype=bool)
            keep[odd[~sure]] = False
            return pts[keep], labels[keep]
        return pts, labels

    def grouped(self, pts, sample=5):
        if not len(pts):
            return np.zeros(0, dtype=bool)
        _, group = np.unique(np.packbits(self.signs(pts), axis=1), axis=0,
                             return_inverse=True)
        group = np.asarray(group).reshape(-1)
        labels = np.zeros(len(pts), dtype=bool)
        order = np.argsort(group, kind="stable")
        for idx in np.split(order, np.flatnonzero(np.diff(group[order])) + 1):
            k = max(sample, len(idx) // 15)
            pick = idx[np.unique(np.linspace(0, len(idx) - 1, k).astype(int))]
            got = self.each(pts[pick])
            if got.all() or not got.any():
                labels[idx] = got[0]
            else:
                labels[idx] = self.each(pts[idx])
        return labels


def _points(solid, box, diag, rng, n):
    lo, hi = box
    size = np.maximum(hi - lo, 1e-3 * diag)
    out = [lo - 0.1 * size + rng.random((n, 3)) * 1.2 * size,
           lo - 2.0 * size + rng.random((n // 6, 3)) * 5.0 * size]
    dirs = rng.normal(size=(n // 10, 3))
    dirs /= np.linalg.norm(dirs, axis=1)[:, None]
    out.append(0.5 * (lo + hi) + dirs * diag * 10 ** (1 + rng.random(
        (len(dirs), 1)) * 2))
    spread, out = np.vstack(out), []
    per = max(3, min(8, int(math.sqrt(0.4 * n / max(1, len(solid.Faces))))))
    for face in solid.Faces:
        u0, u1, v0, v1 = face.ParameterRange
        if not all(map(math.isfinite, (u0, u1, v0, v1))):
            continue
        for _ in range(per * per):
            u = u0 + (u1 - u0) * rng.random()
            v = v0 + (v1 - v0) * rng.random()
            try:
                if not face.isPartOfDomain(u, v):
                    continue
                p, k = _v(face.valueAt(u, v)), _v(face.normalAt(u, v))
            except Exception:
                continue
            h = diag * 10 ** (-3.5 + 2.5 * rng.random())
            out.append(np.array([p + h * k, p - h * k]))
    seeds = [_v(v.Point) for v in solid.Vertexes]
    for e in solid.Edges:
        try:
            a, b = e.ParameterRange
            for t in (0.13, 0.5, 0.81):
                seeds.append(_v(e.valueAt(a + (b - a) * t)))
        except Exception:
            pass
    if seeds:
        seeds = np.array(seeds)
        k = max(2, min(10, n // (2 * len(seeds))))
        d = rng.normal(size=(len(seeds), k, 3))
        r = diag * 10 ** (-3.5 + 2.5 * rng.random((len(seeds), k, 1)))
        out.append((seeds[:, None, :] + d * r / 1.7).reshape(-1, 3))
    return spread, np.vstack(out)


# --- from labelled points to a region --------------------------------------

class _NotSeparable(Exception):
    pass


class _Doubtful(Exception):
    """args[0]: points whose labels should be checked again"""


class _Learner:
    """Columns of S: the faces' surfaces, then one "territory" per face, then
    the auxiliary surfaces.  literal[j] is the region where column j is true."""

    def __init__(self, surfaces, natural, territories, pts, labels,
                 checked):
        self.checked = checked
        self.surfaces, self.pts, self.y = surfaces, pts, labels
        S = np.column_stack([s.f(pts) > 0 for s in surfaces])
        extra = [np.logical_and.reduce([S[:, abs(k) - 1] == (k > 0)
                                        for k in t]) for t in territories]
        self.natural = natural
        self.main = natural + len(extra)
        self.S = np.column_stack([S[:, :natural]] + extra + [S[:, natural:]])
        self.literal = ([i + 1 for i in range(natural)]
                        + [land(*t) for t in territories]
                        + [i + 1 for i in range(natural, len(surfaces))])

    def region(self):
        return self._node(np.arange(len(self.pts)), 0)

    def _cover(self, idx, y):
        """Half-spaces holding all points of class y that between them shut
        out as many of the others as possible (greedy)."""
        S = self.S[idx][:, :self.main]
        good = self.y[idx] == y
        want = S[good]
        npos = want.sum(axis=0)
        few = np.minimum(npos, len(want) - npos)
        if len(want) > 50:
            # a surface that would do but for a point or two: check those
            for j in np.flatnonzero((few > 0) & (few <= 2)):
                odd = npos[j] <= 2
                if (S[~good][:, j] == odd).sum() < 10:
                    continue
                who = [i for i in idx[good][want[:, j] == odd]
                       if i not in self.checked]
                if who:
                    raise _Doubtful(who)
        allpos, allneg = npos == len(want), npos == 0
        cand = np.flatnonzero(allpos ^ allneg)
        weight = np.where(cand < self.natural, 1.0, 0.5)
        chosen, left = [], S[~good]
        keep = idx[~good]
        while len(left) and len(cand):
            shut = weight * np.where(allpos[cand],
                                     (~left[:, cand]).sum(axis=0),
                                     left[:, cand].sum(axis=0))
            k = int(np.argmax(shut))
            if shut[k] == 0:
                break
            j = cand[k]
            chosen.append(self.literal[j] if allpos[j]
                          else lnot(self.literal[j]))
            stay = left[:, j] == allpos[j]
            left, keep = left[stay], keep[stay]
        return chosen, np.concatenate([idx[good], keep])

    def _node(self, idx, depth):
        y = self.y[idx]
        if y.all():
            return True
        if not y.any():
            return None
        if depth > 60:
            raise _NotSeparable("too deep")
        chosen, rest = self._cover(idx, True)
        if chosen:
            return land(*chosen, self._node(rest, depth + 1))
        chosen, rest = self._cover(idx, False)
        if chosen:
            # everything outside lies on one side: the other side is inside
            return lor(*(lnot(c) for c in chosen), self._node(rest, depth + 1))
        j = self._split(idx, y)
        pos, lit = self.S[idx, j], self.literal[j]
        return lor(land(lit, self._node(idx[pos], depth + 1)),
                   land(lnot(lit), self._node(idx[~pos], depth + 1)))

    def _split(self, idx, y):
        S = self.S[idx]
        n = len(idx)
        npos = S.sum(axis=0)
        ypos = S[y].sum(axis=0)
        yneg = y.sum() - ypos
        nneg = n - npos
        with np.errstate(divide="ignore", invalid="ignore"):
            cost = (np.where(npos, ypos * (npos - ypos) / npos, 0)
                    + np.where(nneg, yneg * (nneg - yneg) / nneg, 0))
        cost = cost / n
        cost[(npos == 0) | (nneg == 0)] = np.inf
        # auxiliary surfaces only when they are much better
        cost[self.main:] = 2.0 * cost[self.main:] + 0.02
        if np.isfinite(cost).any():
            return int(np.argmin(cost))
        return self._separator(idx, y)

    def _separator(self, idx, y):
        """A plane through the gap between the two classes."""
        few = idx[y] if y.sum() <= (~y).sum() else idx[~y]
        few = [i for i in few if i not in self.checked]
        if few:
            raise _Doubtful(few)
        a, b = self.pts[idx[y]], self.pts[idx[~y]]
        n = a.mean(axis=0) - b.mean(axis=0)
        for _ in range(200):
            if np.linalg.norm(n) == 0:
                break
            n = n / np.linalg.norm(n)
            p, q = a[np.argmin(a @ n)], b[np.argmax(b @ n)]
            if p @ n > q @ n:
                d = 0.5 * (p @ n + q @ n)
                self.surfaces.append(Plane(n, d))
                self.S = np.column_stack([self.S, self.pts @ n - d > 0])
                self.literal.append(len(self.surfaces))
                return self.S.shape[1] - 1
            step = p - q
            n = n + 0.5 * step / np.linalg.norm(step)
        raise _NotSeparable("no surface separates inside from outside")


def _thorough(surfaces, natural, region, labeller, lo, hi, rng, n=40000):
    """Last check, for slivers the others miss: many points, of which only a
    few on the same side of every surface need to be classified.  None if
    all is well, else the points that are wrong and their labels."""
    size = hi - lo
    pts = lo - 0.02 * size + rng.random((n, 3)) * 1.04 * size
    pts = pts[labeller.usable(pts)]
    used = sorted(surface_numbers(region) | set(range(1, natural + 1)))
    signs = np.column_stack([surfaces[k - 1].f(pts) > 0 for k in used])
    _, first, group = np.unique(np.packbits(signs, axis=1), axis=0,
                                return_index=True, return_inverse=True)
    group = np.asarray(group).reshape(-1)
    order = np.argsort(group, kind="stable")
    starts = np.flatnonzero(np.r_[True, np.diff(group[order]) > 0])
    ends = np.r_[starts[1:], len(order)]
    each = max(1, min(4, 4000 // len(starts)))
    pick = np.unique(np.concatenate(
        [order[np.linspace(a, b - 1, each).astype(int)]
         for a, b in zip(starts, ends)]))
    pts = pts[pick]
    said = evaluate(region, surfaces, pts)
    bad = np.flatnonzero(labeller.each(pts) != said)
    if not len(bad):
        return None
    truth, sure = labeller.referee(pts[bad])
    bad = bad[sure & (truth != said[bad])]
    if not len(bad):
        return None
    return pts[bad], ~said[bad]


def solidRegion(solid, rounds=40, points=None, seed=1):
    """Exact region of a solid whose faces all lie on planes, quadrics or
    tori.  Raises ValueError when that is not possible."""
    box = solid.BoundBox
    lo = np.array([box.XMin, box.YMin, box.ZMin])
    hi = np.array([box.XMax, box.YMax, box.ZMax])
    diag = float(np.linalg.norm(hi - lo))
    tol = 1e-5 + 1e-8 * diag
    # not the corners of the box: crossed cylinders agree on those
    probe = lo + np.random.default_rng(0).random((16, 3)) * (hi - lo)
    found = _SurfaceSet(probe, tol)
    aux = []
    for face in solid.Faces:
        s, extra = faceSurface(face, tol)
        if s is None:
            raise ValueError("freeform face ("
                             + type(face.Surface).__name__ + ")")
        found.add(s)
        aux += extra
    natural = len(found.items)
    if natural > 400:
        raise ValueError(f"{natural} different surfaces")
    if natural > 60:
        from FreeCAD import Console
        Console.PrintMessage(
            f"OpenMC: working out an exact region for a solid with {natural} "
            f"surfaces, {MAX_SECONDS} s at most\n")
    territories = _territories(solid, found, diag, 400)
    for s in aux + _auxiliary(solid, diag):
        found.add(s)
        if len(found.items) > natural + 400:
            break
    for i in range(3):
        n = np.eye(3)[i]
        found.add(Plane(n, lo[i]))
        found.add(Plane(n, hi[i]))
    surfaces = found.items
    rng = np.random.default_rng(seed)
    labeller = _Labeller(solid, surfaces, natural, 1e-6 * diag + 2e-5)
    n = points or min(3000, 700 + 40 * len(solid.Faces))
    start = time.perf_counter()
    labeller.each(probe)
    each = (time.perf_counter() - start) / len(probe)
    n = max(200, min(n, int(0.8 / each)))

    def draw():
        spread, near = _points(solid, (lo, hi), diag, rng, n)
        spread = spread[labeller.usable(spread)]
        near = near[labeller.usable(near)]
        pts = np.vstack([near, spread])
        labels = np.concatenate([labeller.each(near),
                                 labeller.grouped(spread)])
        return labeller.settle(pts, labels)

    pts, y = draw()
    if not y.any():
        raise ValueError("no point found inside the solid")
    clean, wrong, checked = 0, np.zeros(0, dtype=bool), set()
    for _ in range(rounds):
        while True:
            if time.perf_counter() - start > MAX_SECONDS:
                raise ValueError(f"too complex, {natural} surfaces")
            learner = _Learner(list(surfaces), natural, territories, pts, y,
                               checked)
            try:
                region = learner.region()
                break
            except _NotSeparable as e:
                raise ValueError(str(e))
            except _Doubtful as e:
                few = np.array(e.args[0])
                y[few], sure = labeller.referee(pts[few])
                checked.update(few.tolist())
                # an undecidable point is moved out of the way
                pts[few[~sure]], y[few[~sure]] = pts[0], y[0]
        fresh, truth = draw()
        said = evaluate(region, learner.surfaces, fresh)
        wrong = said != truth
        if wrong.any():
            check = np.flatnonzero(wrong)
            truth[check], sure = labeller.referee(fresh[check])
            keep = np.ones(len(fresh), dtype=bool)
            keep[check[~sure]] = False
            fresh, truth, said = fresh[keep], truth[keep], said[keep]
            wrong = said != truth
        if wrong.any():
            clean = 0
            bad = fresh[wrong][:40]
            near = bad[:, None, :] + rng.normal(size=(len(bad), 10, 3)) \
                * 2e-3 * diag
            near = near.reshape(-1, 3)
            near = near[labeller.usable(near)]
            pts = np.vstack([pts, fresh, near])
            y = np.concatenate([y, truth, labeller.each(near)])
        else:
            clean += 1
            if clean < 2:
                continue
            found = _thorough(learner.surfaces, natural, region, labeller,
                              lo, hi, rng)
            if found is None:
                return Conversion(learner.surfaces, region, "exact")
            clean, wrong = 0, np.ones(len(found[0]), dtype=bool)
            pts, y = np.vstack([pts, found[0]]), np.concatenate([y, found[1]])
    raise ValueError(f"did not verify ({int(wrong.sum())} of {len(wrong)} "
                     "points wrong)")


# --- polyhedra -------------------------------------------------------------

def _normal(poly):
    n = np.zeros(3)
    o = poly[0]
    for i in range(1, len(poly) - 1):
        n += np.cross(poly[i] - o, poly[i + 1] - o)
    return n


class _Facets:
    """BSP trees from closed sets of flat polygons, sharing their planes.

    A facet is (points, normal, area, owner)."""

    def __init__(self, everything):
        pts = np.vstack(everything)
        self.centre = 0.5 * (pts.min(axis=0) + pts.max(axis=0))
        self.diag = float(np.linalg.norm(np.ptp(pts, axis=0)))
        self.eps = 1e-7 * self.diag + 1e-7
        self.planes, self.keyed = [], {}
        self.rng = np.random.default_rng(1)

    def facets(self, polygons, owner=0):
        """(facets with their normals pointing out, volume)"""
        out, volume = [], 0.0
        for p in polygons:
            p = np.asarray(p, dtype=float) - self.centre
            n = _normal(p)
            area = np.linalg.norm(n)
            volume += p[0] @ n / 6.0
            if area > 1e-14 * self.diag ** 2:
                out.append((p, n / area, area, owner))
        if volume < 0:
            out = [(p[::-1], -n, a, o) for p, n, a, o in out]
        return out, abs(volume)

    def surfaces(self):
        return [Plane(n, d + n @ self.centre) for n, d in self.planes]

    def plane(self, n, d):
        """number (from 1) of this plane, signed so that -number is inside"""
        for s in (1, -1):
            k = self.keyed.get(tuple(np.round(s * n, 8) + 0.0)
                               + (round(s * d / self.eps / 4),))
            if k:
                return s * k
        self.planes.append((n, d))
        self.keyed[tuple(np.round(n, 8) + 0.0)
                   + (round(d / self.eps / 4),)] = len(self.planes)
        return len(self.planes)

    def _choose(self, polys):
        eps = self.eps
        if len(polys) > 12:
            areas = np.array([f[2] for f in polys])
            pick = set(np.argsort(-areas)[:6].tolist())
            pick |= set(self.rng.choice(len(polys), 10,
                                        replace=False).tolist())
        else:
            pick = range(len(polys))
        allp = np.vstack([f[0] for f in polys])
        starts = np.cumsum([0] + [len(f[0]) for f in polys[:-1]])
        best = None
        for i in pick:
            p, n = polys[i][:2]
            d = float((p @ n).mean())
            f = allp @ n - d
            hi = np.maximum.reduceat(f, starts)
            lo = np.minimum.reduceat(f, starts)
            front = int(((hi > eps) & (lo >= -eps)).sum())
            back = int(((lo < -eps) & (hi <= eps)).sum())
            both = int(((hi > eps) & (lo < -eps)).sum())
            score = 3 * both + abs(front - back)
            if front == 0 and both == 0:
                score = -1        # everything behind: a face of the hull
            if best is None or score < best[0]:
                best = (score, n, d)
        return best[1], best[2]

    def split(self, polys, n, d):
        eps = self.eps
        allf = np.vstack([f[0] for f in polys]) @ n - d
        sizes = np.array([len(f[0]) for f in polys])
        starts = np.r_[0, np.cumsum(sizes)[:-1]]
        hi = np.maximum.reduceat(allf, starts)
        lo = np.minimum.reduceat(allf, starts)
        front = [polys[i] for i in np.flatnonzero((hi > eps) & (lo >= -eps))]
        back = [polys[i] for i in np.flatnonzero((lo < -eps) & (hi <= eps))]
        for k in np.flatnonzero((hi > eps) & (lo < -eps)):
            p, m, _, owner = polys[k]
            f = allf[starts[k]:starts[k] + sizes[k]]
            fp, bp = [], []
            for i in range(len(p)):
                j = (i + 1) % len(p)
                if f[i] >= -eps:
                    fp.append(p[i])
                if f[i] <= eps:
                    bp.append(p[i])
                if (f[i] > eps and f[j] < -eps) or \
                        (f[i] < -eps and f[j] > eps):
                    x = p[i] + (p[j] - p[i]) * f[i] / (f[i] - f[j])
                    fp.append(x)
                    bp.append(x)
            for part, side in ((fp, front), (bp, back)):
                if len(part) >= 3:
                    q = np.array(part)
                    area = np.linalg.norm(_normal(q))
                    if area > 1e-14 * self.diag ** 2:
                        side.append((q, m, area, owner))
        return front, back

    def region(self, polys, depth=0):
        """BSP tree of the facets of one solid"""
        chain = []
        while True:
            if depth > 900:
                raise ValueError("facets too deeply nested")
            n, d = self._choose(polys)
            front, back = self.split(polys, n, d)
            k = self.plane(n, d)
            if front:
                f = self.region(front, depth + 1)
                b = self.region(back, depth + 1) if back else True
                rest = lor(-k, f) if b is True else \
                    lor(land(-k, b), land(k, f))
                return land(*chain, rest)
            chain.append(-k)
            if not back:
                return land(*chain)
            polys = back

    def blocks(self, polys, solids):
        """Cut by planes along x, y and z until few facets are left in each
        block: [(block, {owner: region})].  solids: {owner: all its facets}"""
        tris = {o: np.array([[f[0][0], f[0][i], f[0][i + 1]] for f in facets
                             for i in range(1, len(f[0]) - 1)])
                for o, facets in solids.items()}
        spans = {o: (t.min(axis=(0, 1)), t.max(axis=(0, 1)))
                 for o, t in tris.items()}
        out = []

        def leaf(polys, path, lo, hi):
            mine = {}
            for f in polys:
                mine.setdefault(f[3], []).append(f)
            regions = {}
            for o in solids:
                if o in mine:
                    regions[o] = self.region(mine[o])
                    continue
                a, b = spans[o]
                c = 0.5 * (lo + hi)
                if (c > a).all() and (c < b).all() \
                        and _winding(tris[o], c) > 0.5:
                    regions[o] = True
            out.append((path, regions))

        def cut(polys, path, lo, hi, depth):
            best = None
            if len(polys) > FACETS_IN_BLOCK and depth < 24:
                mid = np.array([f[0].mean(axis=0) for f in polys])
                for axis in range(3):
                    d = float(np.median(mid[:, axis])) + 0.137e-3 * self.diag
                    n = np.eye(3)[axis]
                    if not lo[axis] + 10 * self.eps < d \
                            < hi[axis] - 10 * self.eps:
                        continue
                    front, back = self.split(polys, n, d)
                    score = max(len(front), len(back))
                    if best is None or score < best[0]:
                        best = (score, axis, n, d, front, back)
            if best is None or best[0] > 0.85 * len(polys):
                leaf(polys, path, lo, hi)
                return
            _, axis, n, d, front, back = best
            k = self.plane(n, d)
            up, down = lo.copy(), hi.copy()
            up[axis] = down[axis] = d
            cut(front, land(path, k), up, hi, depth + 1)
            cut(back, land(path, -k), lo, down, depth + 1)

        lo = np.min([a for a, _ in spans.values()], axis=0)
        hi = np.max([b for _, b in spans.values()], axis=0)
        cut(polys, True, lo, hi, 0)
        return out


def polyhedronRegion(polygons, note="", method="exact"):
    """Region bounded by a closed set of flat polygons (lists of points in
    order round the facet)."""
    f = _Facets(polygons)
    items, volume = f.facets(polygons)
    if not items:
        raise ValueError("no facets")
    pieces = None
    if len(items) > FACETS_IN_BLOCK:
        pieces = [(b, r.get(0)) for b, r in f.blocks(items, {0: items})]
    if pieces and len(pieces) > 1:
        region = lor(*(land(b, r) for b, r in pieces))
    else:
        region, pieces = f.region(items), None
    c = Conversion(f.surfaces(), region, method, note, pieces=pieces)
    c.volume, c.polygons = volume, polygons
    return c


def sharedBlocks(polygonSets):
    """Several faceted solids cut into the same blocks:
    (surfaces, [(block, {index of the solid: region})])"""
    f = _Facets([p for polygons in polygonSets for p in polygons])
    solids = {i: f.facets(polygons, i)[0]
              for i, polygons in enumerate(polygonSets)}
    found = f.blocks([x for facets in solids.values() for x in facets],
                     solids)
    return f.surfaces(), found


def _mesh(shape, deflection, angle=0.3):
    """Points and triangles.  Shape.tessellate has a fixed, small angle: it
    makes thousands of facets of a small fillet."""
    import MeshPart
    pts, tris = MeshPart.meshFromShape(
        Shape=shape.copy(True, False),       # without any display mesh
        LinearDeflection=deflection, AngularDeflection=angle,
        Relative=False).Topology
    return np.array([_v(p) for p in pts]), np.array(tris)


def _facets(shape, deflection):
    pts, tris = _mesh(shape, deflection)
    return list(pts[tris])


FACETS_IN_BLOCK = 40       # OpenMC looks at one block at a time
MAX_FACETS = 5000          # unless a deflection is asked for
MAX_SECONDS = 300          # for an exact region, else the solid is faceted


def _keepVolume(pts, tris, volume, deflection):
    """Flat facets cut the bulge off a curved face.  Move the points on
    smooth, curved parts of the surface along its normal to get the volume
    back; points on edges and flat faces stay where they are."""
    moved = pts.copy()
    for _ in range(3):
        a, b, c = (moved[tris[:, i]] for i in range(3))
        n = 0.5 * np.cross(b - a, c - a)
        area = np.linalg.norm(n, axis=1)
        now = np.einsum("ij,ij->i", a, n).sum() / 3.0
        unit = n / np.maximum(area, 1e-300)[:, None]
        total, weight = np.zeros_like(pts), np.zeros(len(pts))
        for i in range(3):
            np.add.at(total, tris[:, i], n / 3.0)
            np.add.at(weight, tris[:, i], area / 3.0)
        length = np.linalg.norm(total, axis=1)
        mean = total / np.maximum(length, 1e-300)[:, None]
        least = np.ones(len(pts))            # cosine to the furthest facet
        for i in range(3):
            np.minimum.at(least, tris[:, i],
                          np.einsum("ij,ij->i", unit, mean[tris[:, i]]))
        smooth = (least > 0.8) & (least < 1 - 1e-9)
        room = length[smooth].sum()
        if room <= 0 or np.sign(now) != np.sign(volume):
            return moved
        step = (volume - now) / room
        if abs(step) > 2 * deflection:
            return moved
        moved[smooth] += step * mean[smooth]
    return moved


def facetedRegion(solid, reason, deflection=None):
    if deflection:
        pts, tris = _mesh(solid, deflection)
        if len(tris) > 50000:
            raise ValueError(f"{len(tris)} facets with a deflection of "
                             f"{deflection:g} mm")
    else:
        deflection = 1e-3 * solid.BoundBox.DiagonalLength
        for angle in (0.3, 0.5, 0.8):
            pts, tris = _mesh(solid, deflection, angle)
            if len(tris) <= MAX_FACETS:
                break
        while len(tris) > MAX_FACETS:
            deflection *= 1.4
            pts, tris = _mesh(solid, deflection, 0.8)
            if deflection > solid.BoundBox.DiagonalLength:
                break
    facets = list(_keepVolume(pts, tris, solid.Volume, deflection)[tris])
    c = polyhedronRegion(facets, method="faceted")
    c.error = abs(c.volume - solid.Volume) / max(solid.Volume, 1e-300)
    c.note = (f"{reason}: {len(facets)} flat facets, "
              f"at most {deflection:.2g} mm out, "
              f"volume {100 * (c.volume / solid.Volume - 1):+.2f} %")
    return c


def convertSolid(solid, deflection=None):
    """Conversion of one Part.Solid, in its own frame (placement removed)."""
    if solid.Volume < 0:
        solid = solid.copy()
        solid.reverse()
    if all(type(f.Surface).__name__ == "Plane" for f in solid.Faces):
        try:
            c = polyhedronRegion(_facets(solid, 1.0))
            if abs(c.volume - solid.Volume) <= 1e-6 * solid.Volume:
                return c
        except ValueError:
            pass
    try:
        return solidRegion(solid)
    except ValueError as e:
        return facetedRegion(solid, str(e), deflection)


def convertMesh(mesh):
    pts = np.array([[p.x, p.y, p.z] for p in mesh.Points])
    facets = [pts[list(f.PointIndices)] for f in mesh.Facets]
    c = polyhedronRegion(facets, method="exact")
    if hasattr(mesh, "isSolid") and not mesh.isSolid():
        c.note = "the mesh is not closed"
    return c


def convertFacets(vertices, facets):
    pts = np.array([[p[0], p[1], p[2]] for p in vertices], dtype=float)
    polygons = []
    for f in facets:
        f = [int(i) for i in f]
        if len(f) == 3:
            polygons.append(pts[f])
        else:                     # a quad need not be flat: two triangles
            polygons += [pts[[f[0], f[i], f[i + 1]]] for i in
                         range(1, len(f) - 1)]
    return polyhedronRegion(polygons)


__all__ = ["Conversion", "convertSolid", "convertMesh", "convertFacets",
           "union", "lnot", "land", "lor"]
