"""Stage 1, in FreeCAD's Python (freecadcmd): export and record the truth.

Environment:
    OMC_OUT    output directory
    OMC_FILES  .FCStd or STEP files to export, one per line; unset: the
               designs in cases.py
    OMC_ONLY   comma separated names (wildcards allowed)

Writes <name>.xml, <name>.xml.log and <name>.json.  The truth comes from
FreeCAD's own global shapes (Part.getShape), not from the exporter: points
with the number of solids they are in and the smallest of those solids.
"""

import fnmatch
import json
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(
    globals().get("__file__") or os.environ["OMC_HERE"]))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))

import FreeCAD                                               # noqa: E402
import numpy as np                                           # noqa: E402
import Part                                                  # noqa: E402

for p in (HERE, REPO):
    if p not in sys.path:
        sys.path.append(p)
import freecad                                               # noqa: E402
# always the checkout this file is in, not an installed workbench
freecad.__path__ = [os.path.join(REPO, "freecad")] + \
    [p for p in freecad.__path__]
for name in [m for m in sys.modules if m.startswith("freecad.gdml")]:
    del sys.modules[name]

from freecad.gdml import exportGDML                          # noqa: E402
from freecad.gdml.exportOpenMC_CAD import (exportObjects,    # noqa: E402
                                           topLevel)


def truth(objects, n=4000, seed=11, seconds=60):
    solids, meshes = [], []
    for o in objects:
        if o.isDerivedFrom("Mesh::Feature"):
            meshes.append(Part.Solid(_shell(o.Mesh)))
            continue
        shape = Part.getShape(o, "", needSubElement=False)
        solids += [s for s in shape.Solids if s.Volume > 0]
        # some STEP files have closed surfaces in place of solids
        used = {h.hashCode() for s in shape.Solids for h in s.Shells}
        solids += [Part.Solid(h) for h in shape.Shells
                   if h.isClosed() and h.hashCode() not in used]
    solids += meshes
    boxes = np.array([[b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax]
                      for b in (s.BoundBox for s in solids)])
    rng = np.random.default_rng(seed)
    lo, hi = boxes[:, :3].min(axis=0), boxes[:, 3:].max(axis=0)
    pts = [lo + rng.random((n // 3, 3)) * (hi - lo)]
    pick = range(len(solids)) if len(solids) <= 200 else \
        rng.choice(len(solids), 200, replace=False)
    each = max(30, 2 * n // 3 // len(pick))
    for k in pick:
        a, d = boxes[k, :3], boxes[k, 3:] - boxes[k, :3]
        pts.append(a - 0.05 * d + rng.random((each, 3)) * 1.1 * d)
    pts = np.vstack(pts)
    depth = np.zeros(len(pts), dtype=int)
    small = np.full(len(pts), np.inf)
    which = np.full(len(pts), -1)
    pts = pts[rng.permutation(len(pts))]
    volumes = [s.Volume for s in solids]
    end = time.time() + seconds          # B-spline faces can take 10 ms each
    for i, p in enumerate(pts):
        near = ((p > boxes[:, :3]) & (p < boxes[:, 3:])).all(axis=1)
        for k in np.flatnonzero(near):
            if solids[k].isInside(FreeCAD.Vector(*p), 1e-7, False):
                depth[i] += 1
                if volumes[k] < small[i]:
                    small[i], which[i] = volumes[k], k
        if time.time() > end and i >= 300:
            pts, depth, which = pts[:i + 1], depth[:i + 1], which[:i + 1]
            break
    return {"points_mm": pts.round(9).tolist(), "depth": depth.tolist(),
            "solid": which.tolist(),
            "solids": len(solids),
            "volumes_mm3": volumes}


def meshes(objects):
    """Name, volume and place of the meshes: Part.getShape has none of
    them."""
    found, todo, seen = [], list(objects), set()
    while todo:
        o = todo.pop()
        if o in seen or getattr(o, "exportFlag", True) is False:
            continue
        seen.add(o)
        if o.isDerivedFrom("Mesh::Feature") and o.Mesh.CountFacets:
            parent = o.getParentGeoFeatureGroup()
            place = o.getGlobalPlacement() if parent else o.Placement
            m = o.Mesh.copy()
            m.Placement = place
            b = m.BoundBox
            found.append({"name": o.Label, "mm3": abs(m.Volume),
                          "lo": [b.XMin, b.YMin, b.ZMin],
                          "hi": [b.XMax, b.YMax, b.ZMax]})
        todo += getattr(o, "Group", []) or []
    return found


def _shell(mesh):
    shape = Part.Shape()
    shape.makeShapeFromMesh(mesh.Topology, 1e-6)
    return shape.Shells[0]


def run(name, objects, out):
    path = os.path.join(out, name + ".xml")
    start = time.time()
    exportObjects(objects, path)
    seconds = time.time() - start
    with open(path + ".log", encoding="utf-8", errors="replace") as f:
        log = f.read().splitlines()
    record = truth(objects)
    record.update(name=name, seconds=round(seconds, 2),
                  meshes=meshes(objects),
                  summary=next((l for l in log if "of them faceted" in l), ""),
                  warnings=[l for l in log
                            if l.startswith(("WARNING", "ERROR"))])
    return record


def main():
    out = os.environ["OMC_OUT"]
    os.makedirs(out, exist_ok=True)
    only = [x.strip() for x in os.environ.get("OMC_ONLY", "").split(",")
            if x.strip()]
    files = [f for f in os.environ.get("OMC_FILES", "").splitlines() if f]
    if files:
        jobs = [(os.path.splitext(os.path.basename(f))[0], f) for f in files]
    else:
        import cases
        jobs = [(c.__name__, c) for c in cases.CASES]
    for name, job in jobs:
        if only and not any(fnmatch.fnmatch(name, x) for x in only):
            continue
        doc = None
        try:
            if callable(job):
                objects = job()
                doc = objects[0].Document
            else:
                if job.lower().endswith((".step", ".stp")):
                    import Import
                    doc = FreeCAD.newDocument("step")
                    Import.insert(job, doc.Name)
                else:
                    doc = FreeCAD.openDocument(job)
                try:
                    objects = [exportGDML.findWorld(doc)]
                except ValueError:
                    objects = topLevel(doc)
            record = run(name, objects, out)
        except Exception as e:
            record = {"name": name, "error": f"{type(e).__name__}: {e}",
                      "trace": traceback.format_exc()}
        with open(os.path.join(out, name + ".json"), "w",
                  encoding="utf-8") as f:
            json.dump(record, f)
        print(f"OPENMC_CAD {name}: "
              + record.get("error", f"{record.get('seconds')} s"), flush=True)
        if doc is not None:
            FreeCAD.closeDocument(doc.Name)
    print("OPENMC_CAD=COMPLETE", flush=True)


main()
if not FreeCAD.GuiUp:
    sys.stdout.flush()
    os._exit(0)             # freecadcmd would go to its prompt
