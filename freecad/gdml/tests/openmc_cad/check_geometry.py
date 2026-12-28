"""Stage 2: compare the exported geometry with the truth.

    python check_geometry.py <directory> [--limit 0.002]

Any Python with numpy.  Each point must be in exactly one cell at every
level, at the right depth, and cells and solids must correspond.  "wrong" is
the share of points that are not; exact exports have none, faceted ones a few
beside curved surfaces.  Writes geometry.md; exit code 1 if anything failed.
"""

import argparse
import glob
import json
import os
import sys

import numpy as np
from openmc_xml import Geometry


def check(directory, record):
    g = Geometry(os.path.join(directory, record["name"] + ".xml"))
    pts = np.array(record["points_mm"]) / 10.0
    cells, count = g.locate(pts)
    depth = np.array(record["depth"])
    solid = np.array(record["solid"])
    inside = depth > 0
    hole = (count == 0) & inside
    overlap = count > 1
    # a cell in a universe that is used many times is a different place each
    # time: number the ways down to it
    ways = {(): 0}
    ids = np.array([ways.setdefault(tuple(x["id"] for x in c), len(ways))
                    for c in cells])
    names = range(len(ways))
    # A solid may be several cells and a cell several solids, but not solids
    # at different levels: then the inner one is missing.
    wrong = np.zeros(len(pts), dtype=bool)
    level = {}                      # cell -> depth of most points in it
    for i in names:
        mine = depth[ids == i]
        level[i] = int(np.bincount(mine).argmax()) if len(mine) else 0
    home = {}                       # cell -> solids of a good share of it
    for i in names:
        here = solid[ids == i]
        found, n = np.unique(here, return_counts=True)
        home[i] = {int(k) for k, m in zip(found, n) if m >= 0.05 * len(here)}
    for n, (i, k) in enumerate(zip(ids, solid)):
        if i == 0:
            wrong[n] = inside[n]
        elif int(k) not in home[int(i)] and level[int(i)] != depth[n]:
            wrong[n] = True
    missing = []
    for k in np.unique(solid[inside]):
        mine = ids[(solid == k) & (count == 1)]
        if len(mine) < 5:
            continue
        # none of it in a cell of its level: only in what is around it.
        # (One that overlaps another may lose most of itself, not all.)
        own = np.mean([level[int(i)] >= d for i, d in
                       zip(mine, depth[(solid == k) & (count == 1)])])
        if own < 0.01:
            missing.append(int(k))
            wrong[solid == k] = True
    off = []
    rng = np.random.default_rng(4)
    for m in record.get("meshes", []):
        if any(f" {m['name']}; the shared space" in w
               for w in record["warnings"]):
            continue                    # gave up some of its volume
        lo, hi = np.array(m["lo"]) / 10.0, np.array(m["hi"]) / 10.0
        found, _ = g.locate(lo + rng.random((20000, 3)) * (hi - lo))
        part = np.mean([bool(c) and c[-1]["name"] == m["name"]
                        for c in found])
        true = m["mm3"] / 1000.0 / np.prod(hi - lo)
        if abs(part - true) > 5 * np.sqrt(true * (1 - true) / 20000) + 1e-3:
            off.append(f"{m['name']} fills {part:.3f}, not {true:.3f}, "
                       "of its box")
    return dict(points=len(pts), wrong=int(wrong.sum()),
                holes=int(hole.sum()), overlaps=int(overlap.sum()),
                cells=sum(map(len, g.cells.values())),
                surfaces=len(g.surfaces), off=off + (
                    [f"{len(missing)} solids are missing"] if missing else []))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("directory")
    p.add_argument("--limit", type=float, default=0.002)
    a = p.parse_args()
    lines = ["| design | solids | cells | surfaces | faceted | points | wrong "
             "| holes | overlaps | s | |", "|---" * 11 + "|"]
    failed = []
    names = sorted(glob.glob(os.path.join(a.directory, "*.json")))
    for path in names:
        with open(path, encoding="utf-8") as f:
            r = json.load(f)
        if "points_mm" not in r and "error" not in r:
            continue
        if "error" in r:
            failed.append(r["name"])
            lines.append(f"| {r['name']} | | | | | | | | | | "
                         f"**ERROR** {r['error']} |")
            continue
        try:
            c = check(a.directory, r)
        except Exception as e:
            failed.append(r["name"])
            lines.append(f"| {r['name']} | | | | | | | | | | "
                         f"**ERROR** {type(e).__name__}: {e} |")
            continue
        cut = any("sticks out" in w for w in r["warnings"])
        share = c["wrong"] / c["points"]
        ok = c["overlaps"] == 0 and share <= a.limit and \
            c["holes"] <= a.limit * c["points"]
        verdict = "OK" if ok else "**FAIL**"
        if not ok and cut and c["overlaps"] == 0 \
                and c["wrong"] <= c["holes"]:
            verdict, ok = "OK, cut off by the world (warned)", True
        if c["off"]:
            verdict, ok = "**FAIL** " + "; ".join(c["off"]), False
        if not ok:
            failed.append(r["name"])
        faceted = r["summary"].split("volumes, ")[-1].split(" ")[0]
        lines.append(
            f"| {r['name']} | {r['solids']} | {c['cells']} | {c['surfaces']} "
            f"| {faceted} | {c['points']} | {c['wrong']} | {c['holes']} "
            f"| {c['overlaps']} | {r['seconds']} | {verdict} |")
    head = f"{len(lines) - 2 - len(failed)} of {len(lines) - 2} passed"
    text = "# OpenMC (CAD) export: geometry\n\n" + head + "\n\n" \
        + "\n".join(lines) + "\n"
    with open(os.path.join(a.directory, "geometry.md"), "w",
              encoding="utf-8") as f:
        f.write(text)
    print(text)
    return 1 if failed or len(lines) == 2 else 0


if __name__ == "__main__":
    sys.exit(main())
