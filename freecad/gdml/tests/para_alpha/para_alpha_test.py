"""GDMLPara is drawn as Geant4's G4Para builds it (alpha shear y*tan(alpha)).

Run inside FreeCAD (Python console, a macro, or the FreeCAD MCP
execute_code tool):

    import os, freecad.gdml as g; exec(open(os.path.join(os.path.dirname(g.__file__), "tests", "para_alpha", "para_alpha_test.py")).read())

Builds paras with GDMLDesign.makePara and compares the shape's vertices
with G4Para's: x = +-dx +- dy tan(alpha) +- dz tan(theta) cos(phi),
y = +-dy +- dz tan(theta) sin(phi), z = +-dz.  Prints PASS/FAIL lines.
"""
import math

import FreeCAD
from freecad.gdml import GDMLDesign as gd


def g4para(x, y, z, alpha, theta, phi):
    dx, dy, dz = x / 2, y / 2, z / 2
    ta, tt = math.tan(math.radians(alpha)), math.tan(math.radians(theta))
    cp, sp = math.cos(math.radians(phi)), math.sin(math.radians(phi))
    return sorted((sx * dx + sy * dy * ta + sz * dz * tt * cp,
                   sy * dy + sz * dz * tt * sp, sz * dz)
                  for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1))


results = []
doc = gd.newDocument("Para_Alpha_Test")
for i, args in enumerate([(10, 20, 30, 10, 20, 30), (10, 20, 30, 10, 0, 0),
                          (40, 10, 5, 25, 15, -60), (10, 10, 10, 30, 0, 0)]):
    s = gd.makePara(*args[:3], alpha=args[3], theta=args[4], phi=args[5],
                    material="G4_Pb", name=f"Para{i}")
    doc.recompute()
    got = sorted((v.X, v.Y, v.Z) for v in s.Shape.Vertexes)
    want = g4para(*args)
    err = max(abs(a - b) for p, q in zip(got, want) for a, b in zip(p, q))
    ok = len(got) == 8 and err < 1e-9
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + f"para x, y, z, alpha, theta, phi = {args}: "
          f"vertices off by {err:.3g} mm")
FreeCAD.closeDocument(doc.Name)
print(f"\n{results.count(True)} passed, {results.count(False)} failed")
