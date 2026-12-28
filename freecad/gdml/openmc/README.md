# OpenMC export from CAD (beta)

`exportOpenMC_CAD.py` and this folder export **any FreeCAD design** to OpenMC:
Part, PartDesign, Assembly, Links, arrays, meshes and GDML volumes, with or
without the GUI. It is separate from Munther Hindi's `exportOpenMC.py`, which
is still there as "OpenMC (*.xml)".

## Use

Select one or more objects, **File → Export → OpenMC from CAD, beta (\*.xml)**.
Or:

```python
from freecad.gdml.exportOpenMC_CAD import exportObjects, exportDocument
exportObjects([obj], "/path/model.xml")
exportDocument("/path/design.FCStd", "/path/model.xml")
```

The file is a complete model: materials, geometry, starter settings and three
slice plots.

```bash
openmc -p model.xml      # draw the slices
openmc model.xml         # run; needs nuclear data
```

The settings are only a placeholder (1 MeV neutrons, uniform source): set the
source, tallies and temperatures for your problem. Thermal scattering data
(`c_H_in_H2O` and so on) are **not** added.

Read `model.xml.log` after an export. It says how each volume was converted and
warns about missing materials, overlaps and volumes that stick out.

## How it works

| File | |
|---|---|
| `scene.py` | document → nested volumes with materials and placements |
| `solids.py` | one solid → surfaces and a region |
| `surfaces.py` | planes, quadrics, tori; region expressions |
| `materials.py` | GDML/G4 materials → density and nuclides |
| `model.py` | cells, universes, overlaps, XML |

- **Exact:** faces on planes, spheres, cylinders, cones, tori and other quadrics
  become OpenMC surfaces. Fillets, chamfers and scaled shapes are included. How
  the half-spaces combine is learnt from points classified by FreeCAD, then
  checked with about 40,000 fresh ones.
- **Faceted:** solids with freeform faces (lofts, sweeps, gears, twisted GDML
  solids), and any that fail the check, are meshed and written as planes. The
  log gives the number of facets and the change in volume. Pass `deflection`
  (mm) for a finer mesh. A solid with many facets is written block by block, as
  several cells with the same name, so that OpenMC stays fast; tally it by
  material, or by all of those cells.
- **Structure:** a Part whose first solid contains its other Parts is a mother
  volume, as in GDML, and becomes a universe. Parts inside a hollow housing are
  not its daughters. Without a world volume, the design is put in a box of void.
- **Overlaps:** a solid inside another takes its space; otherwise the first in
  the tree does. Both are logged.
- **Mirrors:** what is mirrored is exported too if it is visible. A hidden solid
  that another is made from is not exported.
- **Materials:** the object's `material`, else FreeCAD's own material if it
  clearly matches a G4 one, else the default in the GDML preferences. Set them
  with **GDML → Set Material**.

## Limits

- Overlaps are looked for with 150 points per solid; very thin ones can be missed.
- Coincident faces of different solids share a surface only if they agree to
  1e-7 mm.
- OpenMC has no tilted torus. One gets a universe of its own; if something else
  is in the way, it is faceted.
- Elements with no natural isotopes (Pu, Po, Ra, ...) need an element with
  isotopes defined in the document. Otherwise the material is reported as an
  error and written as void.
- DAGMC output, better for large freeform models, is not there yet.

Tests: [`../tests/openmc_cad`](../tests/openmc_cad/README.md).
