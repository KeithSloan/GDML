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

### Running it in OpenMC

OpenMC is separate from FreeCAD and is not needed for the export. With conda
(Linux and macOS; on Windows use WSL):

```bash
conda create -n openmc -c conda-forge openmc
conda activate openmc
openmc -p model.xml      # draw the slices; no nuclear data needed
```

To run it you need nuclear data. Download an HDF5 library from
[openmc.org](https://openmc.org) (ENDF/B-VIII.0, for example; they are large),
unpack it and say where it is:

```bash
export OPENMC_CROSS_SECTIONS=/path/to/library/cross_sections.xml
openmc model.xml
```

See OpenMC's guide on
[data](https://docs.openmc.org/en/latest/usersguide/data.html). The library has
to have every nuclide in your materials.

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
  solids), and any that fail the check, are meshed and written as planes, 5000
  facets at most. The log gives their number, how far they are out at most
  (normally 0.1 % of the diagonal) and the change in volume, which is close to
  zero because the points on curved faces are moved to make up for it. Pass
  `deflection` (mm) for a finer mesh. A solid with many facets is written block
  by block, as several cells with the same name, so that OpenMC stays fast;
  tally it by material, or by all of those cells.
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

**Geometry**

- One freeform face (spline, other surface of revolution, self-crossing torus)
  is enough for the whole solid to be faceted. Many STEP files of real parts
  have one.
- A solid with a hundred or so different surfaces can take minutes. After five
  (`MAX_SECONDS` in `solids.py`) it is faceted. How far it gets depends on the
  computer, so another one may give facets where this one gives an exact
  region. Set it to 0 to facet all such solids at once.
- "Exact" is learnt and checked with points, not proved. A sliver that none of
  the 40,000 points falls in goes unnoticed.
- Open surfaces, wires and sketches are not exported; the log lists open
  surfaces. Closed surfaces are taken as solids, as some STEP files need.
- Overlaps are looked for with 150 points per solid; very thin ones can be
  missed. Which solid gets the shared space may not be what you want: cut one
  from the other in the design if it matters.
- **An exact solid that overlaps a faceted one makes OpenMC very slow:** the
  whole faceted region is cut out of it. mps_dcdc_mtu1_mc_a.step managed 100
  particles in 5 minutes. Remove such overlaps in the design (the log lists
  them).
- Coincident faces of different solids share a surface only if they agree to
  1e-7 mm. Facets of touching curved solids do not match: expect thin gaps or
  overlaps there, up to the deflection. Overlaps are settled, gaps are filled
  with what is around.
- OpenMC has no tilted torus. One gets a universe of its own; if something else
  is in the way, it is faceted.
- What sticks out of the world volume is cut off, with a warning.

**Materials**

- FreeCAD's STEP import brings no materials, even if the file has them.
  Everything gets the default (G4_STAINLESS-STEEL unless you changed it in the
  preferences) until you use **GDML → Set Material**. The log lists what got it.
- Elements with no natural isotopes (Pu, Po, Ra, ...) need an element with
  isotopes defined in the document. Otherwise the material is reported as an
  error and written as void.
- No thermal scattering data, no depletion data. Temperatures only if the
  material has one.

**Model**

- The settings are a placeholder; no tallies, no real source.
- The boundary is always vacuum: no reflecting or periodic boundaries.
- No use of symmetry: repeated copies share a definition, but arrays are
  written as separate cells and not as OpenMC lattices.
- No DAGMC output, which suits large freeform models better.
- No OpenMC import.

Problems of the older exporter:
[`Developer_Notes/exportOpenMC_problems.md`](../../../Developer_Notes/exportOpenMC_problems.md).

Tests: [`../tests/openmc_cad`](../tests/openmc_cad/README.md).
