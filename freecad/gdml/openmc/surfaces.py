"""Surfaces and regions for the OpenMC CAD exporter.  Needs numpy only.

Lengths are mm throughout, as in FreeCAD; the conversion to OpenMC's cm is
made once, when a surface is written (Surface.openmc()).

A surface has a scalar function f(p).  Its negative half-space is f(p) < 0,
which is OpenMC's "-id"; f(p) > 0 is "+id".

    Plane    n.p - d                         (n is a unit vector)
    Quadric  p'Mp, p = (x, y, z, 1)          (M symmetric 4x4)
    Torus    circular torus: centre, axis, major and minor radius

A region is None (nothing), True (everything), a non-zero int (+/- a surface
number, counted from 1) or a tuple ('&', ...), ('|', ...), ('~', region).
"""

import math

import numpy as np


def _snap(v, eps=1e-13):
    v = np.array(v, dtype=float)
    v[np.abs(v) < eps] = 0.0
    return v


def _unit(v):
    v = np.asarray(v, dtype=float)
    v = _snap(v / np.linalg.norm(v), 1e-12)
    return v / np.linalg.norm(v)


class Surface:
    def distance(self, pts):
        """Approximate unsigned distance (exact for planes)."""
        g = np.linalg.norm(self.gradient(pts), axis=1)
        return np.abs(self.f(pts)) / np.maximum(g, 1e-300)


class Plane(Surface):
    def __init__(self, n, d):
        n = np.asarray(n, dtype=float)
        length = np.linalg.norm(n)
        self.n = _unit(n)
        self.d = float(d) / length

    def f(self, p):
        return p @ self.n - self.d

    def gradient(self, p):
        return np.broadcast_to(self.n, p.shape)

    def moved(self, R, t):
        n = R @ self.n
        return Plane(n, self.d + n @ t)

    def openmc(self):
        """(type, coefficients in cm, sign) - sign is -1 when the function
        written is minus ours, so that +id and -id must be swapped."""
        n, d = self.n, self.d / 10.0
        for i, name in enumerate(("x-plane", "y-plane", "z-plane")):
            if abs(abs(n[i]) - 1.0) < 1e-14:
                return name, (d * n[i],), 1 if n[i] > 0 else -1
        # one sign for both orientations, so that shared faces share an id
        lead = n[np.argmax(np.abs(n) > 1e-9)]
        s = 1 if lead > 0 else -1
        return "plane", tuple(s * n) + (s * d,), s


class Quadric(Surface):
    def __init__(self, M):
        M = np.asarray(M, dtype=float)
        self.M = 0.5 * (M + M.T)

    def f(self, p):
        A, b, c = self.M[:3, :3], self.M[:3, 3], self.M[3, 3]
        return np.einsum("ij,jk,ik->i", p, A, p) + 2.0 * (p @ b) + c

    def gradient(self, p):
        return 2.0 * (p @ self.M[:3, :3] + self.M[:3, 3])

    def distance(self, pts):
        """First-order distance; second-order next to a vertex or an axis,
        where the gradient vanishes."""
        f = np.abs(self.f(pts))
        g = np.linalg.norm(self.gradient(pts), axis=1)
        k = np.abs(np.linalg.eigvalsh(self.M[:3, :3])).max()
        return 2.0 * f / np.maximum(g + np.sqrt(g * g + 4.0 * k * f), 1e-300)

    def moved(self, R, t):
        T = np.eye(4)
        T[:3, :3] = R.T
        T[:3, 3] = -R.T @ t
        return Quadric(T.T @ self.M @ T)

    @staticmethod
    def sphere(c, r):
        c = np.asarray(c, dtype=float)
        M = np.eye(4)
        M[:3, 3] = M[3, :3] = -c
        M[3, 3] = c @ c - r * r
        return Quadric(M)

    @staticmethod
    def revolved(c, axis, k, m, e):
        """rho^2 = k z^2 + 2 m z + e, about the axis through c: cylinder
        (k=0, m=0), cone (k=tan^2, c the apex), paraboloid, hyperboloid."""
        a, c = _unit(axis), np.asarray(c, dtype=float)
        A = np.eye(3) - (1.0 + k) * np.outer(a, a)
        M = np.zeros((4, 4))
        M[:3, :3] = A
        b = -A @ c - m * a
        M[:3, 3] = M[3, :3] = b
        M[3, 3] = c @ A @ c + 2.0 * m * (a @ c) - e
        return Quadric(M)

    @staticmethod
    def cylinder(c, axis, r):
        return Quadric.revolved(c, axis, 0.0, 0.0, r * r)

    @staticmethod
    def cone(apex, axis, half_angle):
        return Quadric.revolved(apex, axis, math.tan(half_angle) ** 2, 0.0, 0.0)

    def openmc(self):
        S = np.diag([10.0, 10.0, 10.0, 1.0])       # mm = 10 cm
        M = S @ self.M @ S
        A, b, c = M[:3, :3], M[:3, 3], M[3, 3]
        w = np.linalg.eigvalsh(A)
        lead = w[np.argmax(np.abs(w))]
        A, b, c = A / abs(lead), b / abs(lead), c / abs(lead)
        A = np.where(np.abs(A) < 1e-13, 0.0, A)
        off = max(abs(A[0, 1]), abs(A[0, 2]), abs(A[1, 2]))
        D = np.diag(A)
        tol = 1e-12
        names = "xyz"
        if off == 0.0:
            if abs(D[0] - D[1]) < tol and abs(D[1] - D[2]) < tol:
                c0 = -b / D[0]
                r2 = c0 @ c0 - c / D[0]
                if r2 > 0:
                    return ("sphere", tuple(c0) + (math.sqrt(r2),),
                            1 if D[0] > 0 else -1)
            for i in range(3):
                j, k = [n for n in range(3) if n != i]
                if abs(D[j] - D[k]) > tol or D[j] == 0.0:
                    continue
                s = 1 if D[j] > 0 else -1
                if D[i] == 0.0 and abs(b[i]) < tol:
                    y0, z0 = -b[j] / D[j], -b[k] / D[j]
                    r2 = y0 * y0 + z0 * z0 - c / D[j]
                    if r2 > 0:
                        return (names[i] + "-cylinder",
                                (y0, z0, math.sqrt(r2)), s)
                if D[i] * D[j] < 0:
                    c0 = -b / D
                    top = c - (D * c0 * c0).sum()
                    if abs(top) < 1e-12 * max(1.0, (np.abs(D) * c0 * c0).sum()):
                        return (names[i] + "-cone",
                                tuple(c0) + (-D[i] / D[j],), s)
        # one sign for both orientations: largest eigenvalue positive
        s = 1 if lead > 0 else -1
        A, b, c = s * A, s * b, s * c
        return "quadric", (A[0, 0], A[1, 1], A[2, 2], 2 * A[0, 1],
                           2 * A[1, 2], 2 * A[0, 2],
                           2 * b[0], 2 * b[1], 2 * b[2], c), s


class Torus(Surface):
    def __init__(self, c, axis, major, minor):
        self.c, self.a = np.asarray(c, dtype=float), _unit(axis)
        self.major, self.minor = float(major), float(minor)

    def _local(self, p):
        q = p - self.c
        z = q @ self.a
        rad = q - np.outer(z, self.a)
        return z, rad, np.linalg.norm(rad, axis=1)

    def f(self, p):
        z, _, rho = self._local(p)
        return (z / self.minor) ** 2 + ((rho - self.major) / self.minor) ** 2 - 1.0

    def gradient(self, p):
        z, rad, rho = self._local(p)
        e = rad / np.maximum(rho, 1e-300)[:, None]
        return 2.0 / self.minor ** 2 * (np.outer(z, self.a)
                                        + (rho - self.major)[:, None] * e)

    def distance(self, p):
        z, _, rho = self._local(p)
        return np.abs(np.hypot(z, rho - self.major) - self.minor)

    def moved(self, R, t):
        return Torus(R @ self.c + t, R @ self.a, self.major, self.minor)

    def axis_index(self):
        i = int(np.argmax(np.abs(self.a)))
        return i if abs(abs(self.a[i]) - 1.0) < 1e-12 else None

    def openmc(self):
        i = self.axis_index()
        if i is None:
            raise ValueError("OpenMC has no torus with an oblique axis")
        r = self.minor / 10.0
        return ("xyz"[i] + "-torus",
                tuple(self.c / 10.0) + (self.major / 10.0, r, r), 1)


# --- regions ---------------------------------------------------------------

def land(*regions):
    out = []
    for r in regions:
        if r is None:
            return None
        if r is True:
            continue
        for x in (r[1:] if isinstance(r, tuple) and r[0] == "&" else (r,)):
            if x not in out:
                out.append(x)
    return True if not out else out[0] if len(out) == 1 else ("&",) + tuple(out)


def lor(*regions):
    out = []
    for r in regions:
        if r is True:
            return True
        if r is None:
            continue
        for x in (r[1:] if isinstance(r, tuple) and r[0] == "|" else (r,)):
            if x not in out:
                out.append(x)
    return None if not out else out[0] if len(out) == 1 else ("|",) + tuple(out)


def lnot(r):
    if r is None:
        return True
    if r is True:
        return None
    if isinstance(r, int):
        return -r
    if r[0] == "~":
        return r[1]
    if all(isinstance(x, int) for x in r[1:]):
        return ({"&": "|", "|": "&"}[r[0]],) + tuple(-x for x in r[1:])
    return ("~", r)


def surface_numbers(region, out=None):
    out = set() if out is None else out
    if isinstance(region, tuple):
        for x in region[1:]:
            surface_numbers(x, out)
    elif region is not None and region is not True:
        out.add(abs(region))
    return out


def renumber(region, numbers):
    """numbers: old surface number -> new signed number."""
    if isinstance(region, tuple):
        return (region[0],) + tuple(renumber(x, numbers) for x in region[1:])
    if region is None or region is True:
        return region
    return numbers[region] if region > 0 else -numbers[-region]


def evaluate(region, surfaces, pts):
    """Boolean array: which of the points are inside the region."""
    pts = np.asarray(pts, dtype=float).reshape(-1, 3)
    positive = {}

    def ev(r, idx):
        if r is None or r is True:
            return np.full(len(idx), r is True)
        if isinstance(r, tuple):
            if r[0] == "~":
                return ~ev(r[1], idx)
            conj = r[0] == "&"
            res = np.full(len(idx), conj)
            live = np.arange(len(idx))
            for x in r[1:]:
                if not len(live):
                    break
                v = ev(x, idx[live])
                res[live] = v
                live = live[v] if conj else live[~v]
            return res
        k = abs(r)
        if k not in positive:
            positive[k] = surfaces[k - 1].f(pts) > 0
        return positive[k][idx] == (r > 0)

    return ev(region, np.arange(len(pts)))


def to_text(region):
    """OpenMC region expression; the numbers must be final surface ids."""
    if region is None or region is True:
        raise ValueError("a region needs at least one surface")

    def tx(r, inside):
        if isinstance(r, int):
            return str(r)
        if r[0] == "~":
            return "~(" + tx(r[1], None) + ")"
        s = (" " if r[0] == "&" else " | ").join(tx(x, r[0]) for x in r[1:])
        return s if inside in (None, r[0]) else "(" + s + ")"

    return tx(region, None)
