# Known problems in `exportOpenMC.py`

Notes for whoever works on Munther Hindi's OpenMC exporter next, Munther first
of all. 28 December 2026, GDML 2.2.21, FreeCAD 26.3.0.

It is an alpha, written for GDML volumes. It has been left as it is but for
outright errors. `exportOpenMC_CAD.py` is a separate exporter for any FreeCAD
design and does not touch it.

## Fixed (branch `OpenMC_CAD_export`)

| Problem | Effect |
|---|---|
| G4 mixtures have a `formula` property and were read as chemical formulas, weight fractions as numbers of atoms | 71 of 302 G4 materials wrong, e.g. 1 % hydrogen atoms in G4_CONCRETE in place of 17 % |
| Fractions read from labels, which FreeCAD changes to keep them unique | wrong or unreadable fractions |
| `merge_lists` dropped the second amount of a nuclide that occurs twice | too little of it |
| Mean atomic weight of an element ignored the abundances | element and mixture fractions out |
| Materials within materials weighted twice | component fractions too small |
| Names with a dot, e.g. `G4_1.2-DICHLOROBENZENE` | AttributeError |
| MultiFuse and MultiCommon took the default material: they have `Shapes`, not `Objects` | wrong material, no warning |
| Surfaces of different kinds with the same coefficients were merged | wrong geometry |
| `GDMLOrb` read `rmin`, it has `r` | AttributeError |
| `GDMLTwistedtrap` had the wrong base class | AttributeError |
| `GDMLHype`: a misplaced quote, text passed for regions, cutting planes facing the wrong way | TypeError |
| `GDMLElTube`: `getMult` called with an argument | TypeError |

With these, `solids.FCStd`, which has every kind of GDML solid, exports and is
right.

## Not fixed: materials

- **Elements with no natural isotopes** (Pm, Po, At, Rn, Fr, Ra, Ac, Np, Pu, Am,
  Cm, ...; 15 G4 materials). Some are written with a fraction of 0 (Po), others
  raise a KeyError (Np, Pu, Am, Cm). **G4_PLUTONIUM_DIOXIDE is written as oxygen
  alone**; one line among the printed ones says so. They need an element with
  isotopes in the document.
- Nuclides with an abundance of 0 are written too (e.g. Pb205). OpenMC then asks
  for cross sections it may not have.
- A document without material definitions (Target-Unmeshed: G4_AIR used, nothing
  under Materials) stops with `'NoneType' object has no attribute 'Group'`.
- The default material is fixed as G4_STAINLESS-STEEL; the preference is ignored.

## Not fixed: structure

- **Needs the GUI and a selection.** The volumes are read from the tree widget,
  so there is no headless export and no automatic test without a display.
- **Objects are looked up by label** (`getObjectsByLabel(...)[0]`). Two objects
  with the same label: the first is used for both.
- **PartDesign bodies are skipped** (`SolidExporter.isSolid`). Assemblies made
  with FreeCAD's Assembly workbench are not handled.
- **Overlaps are not settled.** Where solids overlap, several cells claim the
  same place and OpenMC's answer depends on their order.

## Not fixed: the files

- The combined file has the root `<openmc>`. OpenMC reads `<model>`.
- The separate files are called `<name>_geometry.xml` and
  `<name>_materials.xml`; OpenMC looks for `geometry.xml` and `materials.xml`.
- No settings are written, so OpenMC does not start until you add them.
- No log: problems are printed among the progress lines.

## Not fixed: geometry

The 81 files of `FC_test_files` were exported from the GUI, fixes above
included, and compared with FreeCAD's own solids at 4,000 points each. Up to 1 %
of the points were allowed to be wrong.

| | files |
|---|---|
| right | 32 |
| written, but wrong | 34 |
| nothing written | 15 |

**Written, but wrong**

| Files | |
|---|---|
| COG_Expanded_simple_array, COG_TestExtrudeSketchBox, array-of-mother-daughter-vols-correct | cells overlap |
| arrayTest-1, -1-a, -5, -7, polarArray, polarArray-7-\* (4), polarArray-of-Part-base-xformed, polarArrray-of-orthoArray-of-Assembly, orthoArray-of-polarArray-of-Part, orthoArray_of_Cut, PathArray, pathArray-of-part, daughter_in_array | copies missing or in the wrong place |
| mirrorTest-1c, -3, -3b, -3c | mirrored or original solids missing |
| Loft | about 3 times too big |
| Chamfer_and_fillet, Sweep, UnionTest, revolveTest-xaxis, revolveTester-5, -5-a, duplicated_bolts | part of the volume wrong; causes not looked into |
| importObjTest-MMH, -edited, fillet_Gmshed | meshes missing |

**Nothing written**

| Files | |
|---|---|
| orthoArray-of-Container, polarArray-of-Part-array-xformed, -base-xformed-offcenter | unit mismatch in `translate` |
| MultiCommon | number with a unit ("mm") among the coefficients, in `mykey` |
| revolveTester-6, -6-a, -7, -7-a, -7_scaled, -7_scaled-a | `RevolutionExporter` has no `_position` |
| arrayTest-6_scaled, -7_scaled | a scaled Clone has no `Base`, in `isSolid` |
| PointArray | `Points` missing |
| Target-Unmeshed | no material definitions, see above |
| duplicated_nuts | not finished after 4 minutes |

`exportOpenMC_CAD.py` gets all 81 right.

## To repeat this

The comparison is `freecad/gdml/tests/openmc_cad/check_geometry.py`; it reads
any OpenMC geometry, also this exporter's. The export itself has to be done from
the GUI.
