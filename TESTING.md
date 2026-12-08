# Testing the GDML Workbench

Testing uses the companion repository
[FreeCAD_GDML_Test_Collection](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection):
FreeCAD test files, GDML test files, committed baselines (exported GDML and
centres of gravity), and an automated harness under
[`autotest/`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_FC_26.3/autotest)
(see its README for every option). Each FreeCAD version is tested on its own
branch of the test repo:

| FreeCAD | test repo branch | results below |
|---|---|---|
| 1.1.3 | [`test_FC_1.1.3`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_FC_1.1.3) | [FreeCAD 1.1.3](#freecad-113--october-2026) |
| 1.1.4 | [`test_FC_1.1.4`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_FC_1.1.4) | [FreeCAD 1.1.4](#freecad-114--october-2026) |
| 1.1.4, GDML 2.2.13 | [`test_GDML_2.2.13`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_GDML_2.2.13) | [GDML 2.2.13](#gdml-2213-on-freecad-114--november-2026) |
| 26.3rc2 | [`test_FC_26.3rc`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_FC_26.3rc) | [FreeCAD 26.3](#freecad-263--december-2026) |
| 26.3 | [`test_FC_26.3`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_FC_26.3) | [FreeCAD 26.3](#freecad-263--december-2026) |

## What is tested

For each FreeCAD test file (`FC_test_files/`), in a fresh FreeCAD instance:

1. **open** and recompute; flag missing addons (Fasteners, Gears), invalid
   objects and red Report View errors;
2. **export** to GDML; read the export log (see below);
3. **COG**: volume, centre of mass and moments of inertia of every exported
   volume with `calcCenterOfMass.py` (objects with `exportFlag = False` are
   skipped, as in export).

For each GDML test file (`test_gdml_files/`): **import**, then **re-export**
(round trip).

Results are compared with the committed baselines and between FreeCAD
versions (`report.md`).

### Geant4

Every exported GDML file is then loaded into Geant4 with Munther Hindi's
`load_gdml_color -printCM` (source in the test repo,
`MH_G4_Example/MH_G01`), which estimates each placed volume's volume, centre
of mass and inertia by Monte Carlo. `autotest/geant4_cog.py` compares the
totals with FreeCAD's (`geant4_cog.md`):

| | tolerance |
|---|---|
| volume | 1 % |
| centre of mass | 1 % of the radius of gyration (never tighter than the printed precision) |
| inertia (diagonal, about the origin) | 2 % of the largest term |

Status per file: `MATCH`, `DIFF`, or `NO_GEANT4` (Geant4 rejected the file or
the checker failed; the reason is in `geant4_out/<file>.out`).

### Export log

Since `fix-export-refs`, every `.gdml` export writes `<file>.gdml.log` beside
the exported file (module `GDMLLog`): start/finish lines plus any warnings
and errors, which also appear in the Report View. If the folder is not
writable the log goes to `<FreeCAD user data>/GDML/logs/`. It can be turned
off with the GDML preference `ExportLogFile`. The harness reads it and marks
files that export with warnings as `OK_WITH_WARNINGS`.

The first warning it carries: a daughter volume extending outside its
mother's solid, which Geant4 would otherwise reject with *Overlap with mother
volume*.

## Running the tests

macOS and Linux (bash). Windows is not supported by the harness yet.

```bash
# 1. FreeCAD's Mod/GDML must be this checkout (symlink), so a test run uses
#    whatever branch is checked out here
cd FreeCAD_GDML_Test_Collection
GDML_REPO=~/Workbenches/GDML autotest/check_setup.sh --link

# 2. list FreeCAD versions in autotest/versions.conf ("label | path"), then
autotest/run_versions.sh                       # all files, all versions
AT_ONLY='Loft*,arrayTest-1.FCStd' autotest/run_versions.sh   # a few files
# Linux without a display: AT_HEADLESS_X=1

# 3. Geant4 load + COG comparison on a finished run
autotest/run_geant4.sh autotest_results/<run>
```

### Geant4 for the comparison

conda-forge has Geant4 with its data sets (macOS arm64 and Linux):

```bash
conda create -n g4 -c conda-forge geant4 cmake make cxx-compiler expat zlib freetype
conda activate g4
cd FreeCAD_GDML_Test_Collection/MH_G4_Example/MH_G01
cmake -S . -B build-conda -DGeant4_DIR=$CONDA_PREFIX/lib/cmake/Geant4 \
      -DCMAKE_PREFIX_PATH=$CONDA_PREFIX -DCMAKE_FIND_FRAMEWORK=LAST \
      -DCMAKE_BUILD_TYPE=Release
cmake --build build-conda -j 8
```

`expat`, `zlib` and `freetype` are needed for the headers (conda-forge splits
them from the runtime libraries); without them CMake finds older copies in the
macOS SDK and stops. With conda's Geant4 the data paths are set by
`conda activate`, not `geant4.sh`; `run_geant4.sh` activates
`~/miniconda3/envs/g4` itself (override with `AT_G4_CONDA`, or `AT_G4_ENV`
for a `geant4.sh` install).

## FreeCAD 1.1.3 — October 2026

macOS 26.1 arm64, FreeCAD 1.1.3 (Python 3.11, OCC 7.8.1), Geant4 11.4.3
(conda-forge); test repo branch
[`test_FC_1.1.3`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_FC_1.1.3), GDML branch
`fix-export-refs`. A subset was also run on Linux (conda-forge FreeCAD 1.1.3,
Python 3.14, OCC 7.9.3) with identical results.

**FreeCAD side:** 98/98 files OK (open, export, COG, import, round trip), no
Report View errors. 17 files differ from the committed baselines, which
predate current GDML; the Geant4 comparison is the reference for those.

**Geant4:** 49 MATCH, 24 DIFF, 7 not compared.

Fixed during this round:

| problem | fix |
|---|---|
| `matricesandloops.gdml` import: `KeyError: 'm'` (matrix references in sheet expressions) | GDML `fix-sheet-expression-matrix` |
| `AssemblyTest`: assembly named `Tube1`, placed as `Tube` | assembly named with `getVolumeName()` |
| `arrayTest-1` (array of an array of a Part): multiUnion referring to an unwritten solid | arrays of arrays of Parts exported as nested assemblies |
| `importObjTest-edited`: labels ending in a carriage return gave `solidref "X&#13;"` for solid `X` | names cleaned with `cleanGDMLname()` everywhere |
| `COG_Expanded_simple_array`: glass plate 2 mm above its LYSO mother | test file corrected; exporter now warns |
| `arrayTest-1-a`: Draft array of a Part has no shape in 1.1 | test file repaired; COG script handles arrays of Parts |
| COG counted objects with `exportFlag = False` | COG script skips them |
| `arrayTest-7_scaled`: COG depended on files opened earlier in the session (OCC) | harness uses a fresh FreeCAD per file |

Open:

- `COG_Expanded_simple_array`: duplicated array element, and border surfaces
  that refer to physvols which are not exported or are named differently
  inside assemblies (to discuss with Munther).
- `mirrorTest-*` (reflected placements) and `Target-Unmeshed`: Munther's
  checker divides by zero; geometry loads.
- Large Geant4 differences to investigate: `COG_TestExtrudeSketchBox`
  (volume 64 %), `MultiCommon` (60 %), `orthoArray-of-polarArray-of-Part`
  (13 %), `orthoArray-of-Container` (4 %), the scaled clones
  `arrayTest-6_scaled` / `arrayTest-7_scaled`, `PathArray2` (inertia).
- 0.5–1 mm centre-of-mass differences on nested placements
  (`polarArray-of-Part*`, `importObjTest-*`): check whether the checker
  composes nested transforms (`getMoments()` passes only the local
  transform to daughters) before treating them as export errors.
- Smaller differences (1–3 %) on tessellated / Monte Carlo cases are probably
  within noise; tolerances may need loosening.

## FreeCAD 1.1.4 — October 2026

Same Mac, FreeCAD 1.1.4 (Python 3.11, OCC 7.8.1, as 1.1.3), GDML `Main`
`3b44c561`, test repo branch
[`test_FC_1.1.4`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_FC_1.1.4), run `fc114`, compared file by
file with the 1.1.3 run (`fix-refs-all`).

**Same as 1.1.3.** 98/98 files OK, no Report View errors; exported GDML and
COGs byte-identical to 1.1.3 except `COG_Expanded_simple_array` (test file
and COG script changed in between) and last-digit float noise in
`extrudedParabola-2`. Geant4: 49 MATCH, 24 DIFF, 7 not compared, no file
changed status.

**New warnings (from the overlap check, not from 1.1.4):** five files were
`OK_WITH_WARNINGS`. The check was then tightened (branch
`fix-overlap-check`: daughter solids only, confirmed by a boolean cut), which
removed two false warnings (`PathArray2`, where a 2D path was counted as a
daughter, and bounding-box slack on `scaledTube.gdml`). The remaining ones
are real:

| file | warning | confirmed by |
|---|---|---|
| `PathArray` | `Part` 6.4 mm outside the world (25 mm³) | exported world 26×26×31.2 mm; array reaches z = 22 |
| `array-of-array-of-solid` | `Part001` 105 mm outside the world (24 320 mm³) | world ±50 mm; array reaches 155 mm |
| `assembly.gdml` (round trip) | `AssemblyVol` 137.5 mm outside `World` | Geant4: protrusion 13.749 cm, also in the original file |

Geant4 loads `PathArray` and `array-of-array-of-solid` without reporting the
overlap: its check samples surface points and misses these multiUnions, so
the warning is the only signal. Their world boxes need enlarging in the test
files. `assembly.gdml` and `scaledTube.gdml` (sibling overlaps) have the
overlaps in the original files, so the round trip is faithful.

## GDML 2.2.13 on FreeCAD 1.1.4 — November 2026

A regression run for the GDML changes since 1 November, on the same Mac and
FreeCAD 1.1.4 as above: GDML Main `cc28775f` (2.2.13), test repo branch
[`test_GDML_2.2.13`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_GDML_2.2.13)
(from `test_FC_1.1.4`), run `gdml-2.2.13`, compared file by file with the
1 November run `overlap-main-fc114` (GDML Main `ff23b2bf`). Changes covered:
Fix #182 and Mesh 2 Tess (2.2.9); debug log off by default and `execute` no
longer skipping every 6th recompute (2.2.10); the scripting API (2.2.11);
Cone command angle unit, zplane/rzpoint view providers and element
definitions for formula materials (2.2.12); import/export banners (2.2.13).

**FreeCAD side: unchanged.** 98/98 files OK. Against 1 November: COGs 80/80
byte-identical, exported GDML 79/80 identical (`extrudedParabola-2`
differs by 6×10⁻¹⁴ mm), round trips 18/18 identical, and the same three
overlap warnings (`PathArray`, `array-of-array-of-solid`, `assembly.gdml`).

22 files first came out `OK_WITH_DIALOGS`, every one FreeCAD's *Document
Recovery* box: another FreeCAD was open when the run started
(`run_versions.sh` warns about this). Re-run with no other FreeCAD open
(run `gdml-2.2.13-recheck`, GDML 2.2.14): no dialogs.

**Geant4: unchanged.** 49 MATCH, 24 DIFF, 7 not compared; the same 7 files
rejected as before (`mirrorTest-*`, `Target-Unmeshed`,
`COG_Expanded_simple_array`).

**Scripting API self-test** (`freecad/gdml/tests/ai_functions/smoke_test.py`),
run in the same FreeCAD through the FreeCAD MCP server:

- It found two bugs in the new API, fixed in 2.2.14: `makePolyhedra` /
  `makeGenericPolyhedra` did not add the group extension their classes need,
  and `makeTessellated` passed unhashable `FreeCAD.Vector` vertices. With
  them fixed: 57/57 checks pass.
- Its export defines `C_element` and `H_element` for a material made from a
  formula (the 2.2.12 fix), and Geant4 loads it.
- Geant4 reported 22 overlap warnings because the self-test put most of its
  solids at the origin; it now places them 50 mm apart (2.2.15).

## FreeCAD 26.3 — December 2026

Same Mac, FreeCAD 26.3.0 release (build 20261203; Python 3.13.18, OCC 8.0.2),
GDML Main `bbef4a5e` (2.2.17), test repo branch
[`test_FC_26.3`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_FC_26.3),
run `fc263`. Compared file by file with 26.3rc2 (run `fc263rc2-b`, 1 November:
26.3.0rc2, Python 3.13.15, OCC 8.0.1, GDML `ff23b2bf`, test repo branch
[`test_FC_26.3rc`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_FC_26.3rc))
and with 1.1.4 (run `gdml-2.2.13`); report in
`autotest_results/fc263-vs-rc2-114`.

**FreeCAD side: same as 1.1.4 apart from the items below.** 98 files tested:
95 OK, 3 `OK_WITH_WARNINGS`, the three real overlaps listed under 1.1.4
(`PathArray`, `array-of-array-of-solid`, the `assembly.gdml` round trip). No
Report View errors.

**Geant4: unchanged.** 49 MATCH, 24 DIFF, 7 not compared. Every file has the
same status as on 26.3rc2 and 1.1.4: `COG_Expanded_simple_array` aborts, and
Munther's checker fails on `mirrorTest-*` and `Target-Unmeshed`.

Differences from 1.1.4:

| file | difference | cause |
|---|---|---|
| `extrudedParabola-2` | FreeCAD volume 3.11 → 2.98 cm³ (−4.1 %), centre of mass (21.54, −20.05) → (21.35, −19.57) mm; rc2 and release | **FreeCAD 26.3's volume calculation is wrong; the geometry is right.** The profile is an arc of parabola closed by two lines, extruded 10 mm; its exact volume is 3108.6 mm³ with the centre at (21.539, −20.052, 5) mm, which is what 1.1.4 gives. In 26.3 the end faces have the exact area (310.860 mm²) and a fine mesh of the solid has 3108.4 mm³, but `Shape.Volume` is 2976.2 mm³, also for the shape saved in the file by the older FreeCAD. It is OCC 8's volume integration over the extruded parabola face, and depends on the direction of the parabola's axis: for the same arc closed by its chord (4980 mm³) it is exact at 0°, 45°–135° and 180°, and 40–140 mm³ short at 15°, 30°, 150° and 165° (period 180°; this file's axis is at −149.7°). Only the COG reference is affected: the GDML export takes points on the edge and is unchanged. To report to FreeCAD. |
| `InvoluteGear` | release only: exported tessellation 1046 → 1136 facets | no GDML export change since rc2, so OCC 8.0.2 meshing or a Gears addon update. Volume and centre of mass unchanged; Geant4 still MATCH. |
| `Sweep` | 362 → 364 facets | OCC 8 meshing; Geant4 status unchanged |
| `Chamfer_and_fillet`, `fillet`, `duplicated_bolts`, `duplicated_nuts`, `extrudeAllShapes` | exported points differ in the last digits, same facet counts | OCC 8; Geant4 status unchanged |

`extrudedParabola-2` is also a Geant4 DIFF on every version for a reason of
GDML's own: the exporter writes the parabola as 12 `xtru` vertices, whose
polygon has 3057 mm³, 1.6 % below the exact volume, and Geant4 measures that
polygon (3.06 cm³). More points on curved edges would bring it within
tolerance.

From rc2 to the release: the rc2 `CONSOLE_ERRORS` on `assembly.gdml`
(Python 3.13 `SyntaxWarning: invalid escape sequence '\['` in
`preProcessLoops.py`) is gone with the raw-string fix in GDML 2.2.16;
otherwise only `InvoluteGear` (above) and last-digit differences.

Setup notes: 26.3 keeps its own user `Mod` directory
(`~/Library/Application Support/FreeCAD/v26-3/Mod`). For rc2 its `GDML`
symlink pointed at an old checkout and Fasteners / Gears were missing; the
release reused that directory after they were fixed. `autotest/check_setup.sh`
shows all three. `run_versions.sh` now refuses to start while another FreeCAD
is open (the cause of the 22 Document Recovery dialogs in the 2.2.13 run).

## TODO

- [x] **FreeCAD 1.1.4**: full run, Geant4 comparison, compare with 1.1.3.
- [x] **GDML 2.2.13** on FreeCAD 1.1.4: full run, Geant4 comparison, compare
      with 1 November; scripting API self-test.
- [x] **FreeCAD 26.3** (rc2, then release): full run, Geant4 comparison,
      compare with 1.1.4.
- [ ] Report the FreeCAD 26.3 / OCC 8 `Shape.Volume` error on extruded parabola
      arcs (`extrudedParabola-2`); reproducer in the issue draft.
- [ ] Export curved `xtru` edges with more points (`extrudedParabola-2`
      is 1.6 % small in Geant4).
- [ ] Enlarge the world boxes of `PathArray` and `array-of-array-of-solid`.
- [ ] Export log on Windows (written to be portable; not yet run there).
- [ ] Resolve the open items above; refresh the committed baselines once the
      exports are confirmed against Geant4.
- [ ] Move the remaining exporter `print()` diagnostics to `GDMLLog`.
