# Testing the GDML Workbench

Testing uses the companion repository
[FreeCAD_GDML_Test_Collection](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection):
FreeCAD test files, GDML test files, committed baselines (exported GDML and
centres of gravity), and an automated harness under
[`autotest/`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/main/autotest)
(see its README for every option). Each FreeCAD version is tested on its own
branch of the test repo:

| FreeCAD | test repo branch | results below |
|---|---|---|
| 1.1.3 | [`test_FC_1.1.3`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_FC_1.1.3) | [FreeCAD 1.1.3](#freecad-113--october-2026) |
| 1.1.4 | [`test_FC_1.1.4`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_FC_1.1.4) | [FreeCAD 1.1.4](#freecad-114--october-2026) |
| 1.1.4, GDML 2.2.13 | [`test_GDML_2.2.13`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_GDML_2.2.13) | [GDML 2.2.13](#gdml-2213-on-freecad-114--november-2026) |
| 26.3, GDML 2.2.18 | [`test_FC_26.3`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_FC_26.3) | [GDML 2.2.18 on FreeCAD 26.3](#gdml-2218-on-freecad-263--december-2026) |
| 26.3, GDML 2.2.22 | [`test_FC_26.3`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_FC_26.3) | [GDML 2.2.22](#gdml-2222--menu-commands-and-tessellation-30-december-2026) |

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

From GDML 2.2.18 each release is also exported twice in one FreeCAD session
(the second export must give the same bytes) and with `freecadcmd`, without
the GUI (the result must match the GUI export). The three runs are listed in
the test repo's
[`autotest/CHECKLISTS.md`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/blob/test_FC_26.3/autotest/CHECKLISTS.md).

**Rule:** a change that involves the export, or a new or changed test file, is
merged or pushed only after all three have passed. One command does them and
ends with `PASS` or `FAIL`:

```sh
AT_GEANT4=1 autotest/run_export_check.sh fc-26.3 <id>
```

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

### Repeated and headless export (GDML export 2.3)

```bash
# freecadcmd: two exports in a row and two documents - same bytes; a saved
# file - the same design; an empty world
FREECAD_EXECUTABLE=/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd \
    python3 freecad/gdml/tests/export_rerun/test_export_rerun.py
```

Over the whole test collection (from the test repo):

```bash
AT_RUN_ID=<id>-shared AT_SHARED_SESSION=1 AT_STAGES=open,export,export2,import \
    autotest/run_versions.sh fc-26.3                       # GUI, all files in one session
autotest/run_headless.sh fc-26.3 autotest_results/<id>     # freecadcmd, compared with GUI run <id>
```

In the FreeCAD GUI, `freecad/gdml/tests/export_rerun/gui_compare.py` exports
the active document (or every `.gdml` in a folder) twice with the GUI tree
and once with the tree used without the GUI, and lists any difference.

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

## GDML 2.2.18 on FreeCAD 26.3 — December 2026

macOS 26.1 arm64, FreeCAD 26.3.0 (Python 3.13.18, OCC 8.0.2), Geant4 from the
conda-forge environment above; GDML branch `ExportReRun` (2.2.18), test repo
branch [`test_FC_26.3`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_FC_26.3), whose
test files were re-saved with 26.3 (run `resave-26.3`: 80/80 saved, no
invalid objects).

**FreeCAD side** (run `gdml-2.2.18f`, a fresh FreeCAD per file, GDML
`384f9736`): 98/98 files exported; 93 `OK`, 5 `OK_WITH_WARNINGS`, all real:

| file | warning |
|---|---|
| `COG_Expanded_simple_array` | border surface `ScintWrap01` left out: its physvols are not exported (`exportFlag` False) |
| `PathArray`, `array-of-array-of-solid`, `assembly.gdml` | the model extends outside its world volume (see FreeCAD 1.1.4 above) |
| `PathArray2` | the Draft circle is not a solid, so it is not exported |

**Geant4:** all 80 FreeCAD exports load (73 before). **79 MATCH, 1 DIFF**:
`Sweep`, tessellated at 0.5 mm deflection, has 1.06 % less volume.

**Second export** (run `gdml-2.2.18f-shared`, all files in one FreeCAD
session): the same statuses, and every file's second export
byte-identical to the first.

**Without the GUI** (run `headless-20261219-164220`, `freecadcmd`, all 80
files in one process, GDML with the link-colour fix): every file exported
twice with the same bytes, and 80/80 byte-identical to the GUI export.

**Baselines** (`FC_exported_gdml/`, `FC_COGs/`) on `test_FC_26.3` were
replaced with this run's exports and COGs (the old ones dated from FreeCAD
1.0.0); `compare.py` now flags only the five files above.

How the Geant4 comparison went during the round:

| run | GDML / test repo | MATCH | DIFF | not compared |
|---|---|---|---|---|
| `gdml-2.2.18` | export 2.3 (repeat and headless export) | 49 | 24 | 7 (Geant4 rejected) |
| `gdml-2.2.18b` | + exporter fixes, COG script fixes | 60 | 19 | 1 |
| `gdml-2.2.18d` | + checker rebuilt, mirrors, MultiCommon, GDMLTorus 0..360 | 71 | 7 | 2 |
| `gdml-2.2.18e` | + COG script links and mirrors; files re-saved with 26.3 | 78 | 2 | 0 |
| `gdml-2.2.18f` | + mirror of a rotated source | 79 | 1 | 0 |

Fixed during this round:

| problem | fix |
|---|---|
| A second export in a session could lose tessellated solids (Fillet, Chamfer, Loft, Sweep, gears) and leave dangling `solidref`s; only a FreeCAD restart helped | every export starts from a clean state (`_beginExport`) and takes the world volume it is given, not the GUI selection |
| Export needed the GUI | `exportWorld()`, `exportDocument()`, `CommandLine/fcstd2gdml.py`; tree, colours and mesh deviation worked out from the saved document |
| `Target-Unmeshed`, `COG_TestExtrudeSketchBox`: plain Part / PartDesign solids left out of the export (an empty world; 64 % of the volume missing) | tessellated |
| `MultiCommon`: no exporter | written as the solid FreeCAD shows (26.3: first shape ∩ union of the others) |
| `COG_Expanded_simple_array`: Geant4 aborted on a border surface | border surfaces use the physvol names actually written, dangling ones dropped; referenced physvols named `<lv>_PV`, the name Geant4's GDML reader gives them, so they are not renamed (Geant4 can lose a renamed physvol) |
| `UnionTest`: boolean rotations about two axes wrong | Geant4 reads a boolean's rotation as Rz·Ry·Rx, not inverted; exporter and importer (`GDMLShared.setPlacement`) follow it |
| `extrudeLimitation-1`, `extrudedParabola-2`: 1-3 % volume lost | curves discretised keeping the area (`discretiseKeepVolume`) |
| `mirrorTest-*`: mirrors tessellated (regression in this round); mirror of a turned mirror placed wrong | mirrors kept as reflected placements; the source's rotation kept (`mirrorTest-3c`) |
| `arrayTest-6_scaled`, `-7_scaled`: Draft Clone with Scale (2.5,1,1) scaled uniformly | FreeCAD bug [#35168](https://github.com/FreeCAD/FreeCAD/issues/35168) for tori with a -180..180 section; GDMLTorus built 0..360 |
| Headless export of Draft link arrays: Base not claimed, extra colours | link arrays treated as in the GUI; no colour from a link's view provider |
| Checker: daughters of rotated mothers misplaced; sparse solids up to 30 mm out (fixed 10⁶ throws); division by zero on reflected solids | placements composed explicitly; Monte Carlo to 10⁶ hits with standard errors, 60 s per solid; `geant4_cog.py --sigmas 4` |
| COG script: compound inertia, rebuilt meshes, curves counted, arrays of Parts, links, mirror sources | moments summed per solid in world coordinates; exact mesh moments; non-solids skipped; links and mirror chains as exported |
| OpenCASCADE: volume of an extruded parabola 4 % low (`extrudedParabola-2`) | COG script checks such solids against a fine mesh |
| Harness: `recompute()` rebuilt nothing in a freshly opened file; `compare.py` compared some files with another file's baseline | test files re-saved once per FreeCAD release (stage `resave`); baseline matched by file name |

## GDML 2.2.19 — empty worlds, 22 December 2026

A world volume with nothing in it but its own box was exported inside a
made-up 1000 mm air box of the same name, with a reference to a volume
`dummy` that was never defined; Geant4 rejected the file. It is now written
as one volume, with its own box and material.

Exporter checklist, run on Main `712de2c8` with the test collection's branch
`test_FC_26.3`. Linux x86_64, FreeCAD 26.3.0 (conda-forge, OCC 8.0.2) under
`xvfb`, Geant4 11.5.0 (conda-forge):

| run | result |
|---|---|
| A. fresh FreeCAD per file (`gdml-2.2.19-clean`) | 98 files: 90 `OK`, 5 `OK_WITH_WARNINGS` (the same five as with 2.2.18), 3 `MISSING_ADDON`; no failures or crashes |
| Geant4 on run A | 80/80 load; 79 MATCH, 1 DIFF (`Sweep`, 1.06 % less volume), as with 2.2.18 |
| B. all files in one session (`gdml-2.2.19-shared`) | the same statuses |
| C. `freecadcmd` (`gdml-2.2.19-headless`) | 80/80 the same as the GUI export; every second export the same |
| 2.2.18 through run C (`gdml-2.2.18-headless`) | 80/80 byte-identical to 2.2.19 |

`MISSING_ADDON`: `InvoluteGear` is `OK` with freecad.gears installed. The
Fasteners workbench could not be loaded on this machine, so `duplicated_bolts`
and `duplicated_nuts` were exported from their saved shapes, which match in
Geant4, but got no COG status. Against the macOS baselines `Loft`, `Sweep` and
`Target-Unmeshed` have a few more facets; so they have with 2.2.18 on Linux.

`tests/export_rerun` has a test for empty worlds, which fails on 2.2.18 and
passes on Linux and macOS (FreeCAD 26.3). Geant4 loads the empty worlds.

The same suite's check of a saved and re-opened document compared the two
exports byte for byte, and failed on macOS and Linux, with 2.2.18 too:
FreeCAD meshes the re-opened fillet again, giving the same shape with the
points in another order, rounded differently (1e-16 mm), and the flat ends cut
into other triangles. It now compares the meshes' corners, facet count and
volume, and everything else exactly.

## GDML 2.2.22 — menu commands and tessellation, 30 December 2026

The commands of the GDML menu, from Set Material down, have tests of their own
(`autotest/run_commands.sh` in the test collection, after
[issue 185](https://github.com/KeithSloan/GDML/issues/185)). They found 23
failing tests in 2.2.21; 13 of them pass in this release:

| Problem | Now |
|---|---|
| Ellipsoid with both cuts at 0: half of it in FreeCAD, all of it in Geant4 | whole in both; five test files `Ellipsoid-cuts_*` |
| Tessellate: moved the original, misplaced the copy of a turned object | both stay in place |
| Tessellate, Mesh 2 Tess: the original was exported as well (`exportFlag` was ignored for the first solid of a volume) | only the tessellation is exported |
| Gmsh commands: the material was lost; Quadrangular stopped half way; a tessellated object could not be meshed again | fixed |
| Quads made by Gmsh: a turned or curved object could have the wrong volume in Geant4 | exported as two triangles each |
| Gmsh Min, Gmsh Min Quad: slower in Geant4, not faster | disabled, see [benchmark/BENCHMARK.md](benchmark/BENCHMARK.md) |

GDMLTrap and GDMLArb8 are exported once
([issue 186](https://github.com/KeithSloan/GDML/issues/186)).

macOS (Apple silicon), FreeCAD 26.3.0, Geant4 11.4.3, commit `bbf409eb`; the
release only adds version numbers and documentation to it:

| run | result |
|---|---|
| A. fresh FreeCAD per file (`gdml-2.2.22`) | 104 files: 102 `OK`, 2 `OK_WITH_WARNINGS` (`COG_Expanded_simple_array`, `PathArray2`, both expected); nothing differs from the baselines |
| Geant4 on run A | 86/86 load; 84 MATCH, 1 EMPTY (`EmptyWorld`), 1 DIFF (`Sweep`, 1.06 % less volume, as before) |
| A with every shape rebuilt (`gdml-2.2.22-rebuild`, `AT_REBUILD=1`) | the same statuses, in Geant4 too; the exports are the same to 1e-12 mm, four of them with their corners in another order |
| Menu commands | 84 tests: no `FAIL`, 10 known bugs (`autotest/commands/known_bugs.py`) |

Linux x86_64, FreeCAD 26.3.0 (conda-forge):

| run | result |
|---|---|
| C. `freecadcmd` | 86/86 the same as the GUI export |
| `tests/export_rerun` | passes |

Run B (all files in one session) was not repeated for this release.

## GDML 2.2.23 — the last known bugs of the menu commands, December 2026

| Command | Now |
|---|---|
| Set Skin Surface | works on a volume without the property, and for a surface newer than the volume |
| Set Border Surface | the volumes are compared where they are in the world; says what to select |
| Decimate | Decimate To Size does something; works on a mesh |
| Tess2Mesh | works on facets with four corners and on Gmsh tessellations |
| Gmsh Tessellate | works on several objects, and on a selected volume or group (issue 185); small round parts keep their shape (a 6 mm pin lost 15 % of its volume with the default lengths); the tessellation of a boolean is shown; meshed again with fewer facets, the 3D view no longer keeps some of the old ones |
| Tetrahedron | the GDML file can be read by Geant4; the tetrahedra are saved with the document; a panel for the mesh size, with a coarser default; meshing again replaces them; works on several objects, and on a volume or group |
| Gmsh Min, Gmsh Min Quad | dropped from the menu and the toolbar; documents made with them still open, mesh again and export |
| Mesh Size | new: number of elements, edge lengths and volume of a mesh |
| Add Compound | finds the solids, each in its place, with the density of its material |
| Mesh 2 Tess Group | no empty Recombine entry |

Linux x86_64, FreeCAD 26.3.0 (conda-forge), Geant4 11.5.0 (conda-forge):

| run | result |
|---|---|
| Menu commands | 107 tests, all `OK`; no known bugs left |
| A. fresh FreeCAD per file | 104 files: 102 `OK`, 2 `OK_WITH_WARNINGS`, as with 2.2.22; every export byte for byte the same |
| Tetrahedra in Geant4 | a 30 x 20 x 10 mm block: 1310 tetrahedra, no overlaps, 6000 mm³, in the right place; test files `Tetrahedra-block` (18) and `Tetrahedra-block_with_hole` (77): MATCH |
| Tetrahedra at the default size | block 30 x 20 x 10 mm: 150; plate 100 x 60 x 5 mm with 15 holes: 4212 (about 38000 with the size used before); same volume in Geant4 as in FreeCAD, 35088.8 mm³ for the two |

macOS arm64, FreeCAD 26.3.0. The full runs are from before Gmsh Tessellate and Tetrahedron took several objects, which does not touch the export:

| run | result |
|---|---|
| Menu commands (31 December, as released) | 107 tests, all `OK` |
| A. fresh FreeCAD per file (`gdml-2.2.23`) | 106 files: 104 `OK`, 2 `OK_WITH_WARNINGS`, as with 2.2.22 |
| A with every shape rebuilt (`gdml-2.2.23-rebuild`, `AT_REBUILD=1`) | the same |
| Geant4, both runs | 86 `MATCH`, Sweep `DIFF` (1.06 %, as before), EmptyWorld `EMPTY` |

## GDML 2.2.24 — Gmsh Tessellate on STEP models, January 2027

Gmsh Tessellate on a STEP model (issue 185, second report): the tessellations
were put next to the originals, without a volume of their own, so they could
not be made sensitive detectors. Each now gets a volume `LV-<name>`, as with
Tessellate, unless the solid has a volume to itself or holds other volumes.
The command tests now import a real STEP file with an assembly in an assembly.
The exporter is unchanged.

| check (Linux, FreeCAD 26.3) | result |
|---|---|
| Menu commands | 110 tests, all `OK` |
| The same STEP model by Tessellate and by Gmsh Tessellate | the same volumes, positions and rotations in the GDML files |

## GDML 2.2.25 — world volume of a STEP model, January 2027

| fixed | now |
|---|---|
| Reset World failed on a STEP model ("no attribute 'x'") | it finds the outer volume and its box; it also moves a box that an earlier version had put in an inner volume |
| Reset World made the world 1.3 times larger each time | the old box no longer counts: the same size each time, and it can shrink |
| The first use of a tessellation command on a STEP model put the world box in an inner volume | it goes in the outer one, sized to contain everything |
| Gmsh Tessellate on a whole STEP model left out its first solid | all are tessellated |
| A STEP file imported next to the world: its volumes stayed outside, and Reset World found nothing | Tessellate, Gmsh Tessellate and Reset World put them in the world, where they were |
| Set SensDet with several volumes selected set only the first | one dialog sets all |

| check (Linux, FreeCAD 26.3) | result |
|---|---|
| Menu commands | 118 tests, all `OK` |
| A. fresh FreeCAD per file | 106 files, no regressions; every export byte for byte as with 2.2.23 |

## GDML 2.2.26 — overlaps, January 2027

| new | |
|---|---|
| Gmsh Tessellate can mesh touching objects together (an option, off by default); each keeps its volume and material | round parts that touch no longer overlap in Geant4 |
| Accuracy in mm in place of "Curve Length" and "Length from Point" | facets stay within it, checked on a cylinder, sphere, cone and torus; more facets than before on large round parts |
| Check Overlaps | finds what Geant4 finds |

Overlaps in the STEP files of the test repo, in mm, by Geant4 11.5 (`CheckOverlaps`, 100 000 points per volume) and by Check Overlaps:

| file | settings | Geant4 | Check Overlaps |
|---|---|---|---|
| calorimeter, shielded_detector | default | none | none |
| rods_in_block | together | none | none |
| shielded_detector | accuracy 1 mm | 0.058 | 0.064 |
| rods_in_block | default | 0.044 | 0.046 |
| rods_in_block | accuracy 1 mm | 0.208 | 0.209 |
| overlaps (wrong on purpose) | default | 1 | 1 |

| check (Linux, FreeCAD 26.3) | result |
|---|---|
| Menu commands | 123 tests, all `OK`; on macOS too |
| Export check (`run_export_check.sh`) | `PASS`: 106 files with a fresh FreeCAD each, and all in one FreeCAD; 88 without the GUI; all exports the same, byte for byte |
| Geant4 | 88 of 88 load; 87 the same as FreeCAD, `Sweep` differs as before (1.06 %) |

The exporter is unchanged.

## GDML 2.2.27 — where Gmsh tessellations are drawn, January 2027

Reported on issue 185 (and like the old issue 81): parts seemed to move when
tessellated with Gmsh. The GDML was right; the 3D view was not. The facets were
put at the top of the 3D scene, so the placement of the volume and of those it is
in was left out, and hiding or deleting the object did not remove them. They are
now drawn with the object, with its colour and display mode.

A command test checks where the facets are drawn: after tessellating, after
saving and opening again, and after moving the volume. It fails with 2.2.26.

| check (Linux, FreeCAD 26.3) | result |
|---|---|
| Menu commands | 124 tests, all `OK`; on macOS too |
| Export check (`run_export_check.sh`) | `PASS`; the exports are the same as those of 2.2.26, byte for byte |
| Geant4 | 88 of 88 load; 87 the same as FreeCAD, `Sweep` differs as before |

Added to the test repo after that: `Screws`, six screws in one volume, each moved
and turned, like the file from the issue, and `Screws_Gmshed`, the same after Gmsh
Tessellate, the first test file with Gmsh tessellations in it; and a command test
with the first. Both are exported the same in the three ways and match FreeCAD in
Geant4. `calcCenterOfMass.py` now measures Gmsh tessellations.

## GDML 2.2.28 — smaller files, and volumes for tetrahedra, January 2027

- The corners of the facets of a Gmsh tessellation were written again for each
  facet. Each point is now written once, for tetrahedra too. The solids are the
  same.
- **Tetrahedron** on a STEP model gives each solid a volume of its own,
  `LV-<name>`, as Gmsh Tessellate does, so that it can be a sensitive detector.
  Both meshes of a solid go in the same one. Meshing again adds it to a document
  made before.

| check (Linux, FreeCAD 26.3) | result |
|---|---|
| Menu commands | 129 tests, all `OK` |
| Export check (`run_export_check.sh`) | `PASS`, 108 files |
| Geant4 | 90 of 90 load; 89 the same as FreeCAD, `Sweep` differs as before |
| Against 2.2.27 | 105 exports the same, byte for byte; `Screws_Gmshed` 4.0 MB, now 1.5 MB, and the two `Tetrahedra-*` files about half the size, each with the same facets and tetrahedra |

## TODO

- [x] **FreeCAD 1.1.4**: full run, Geant4 comparison, compare with 1.1.3.
- [x] **GDML 2.2.13** on FreeCAD 1.1.4: full run, Geant4 comparison, compare
      with 1 November; scripting API self-test.
- [x] **FreeCAD 26.3** with GDML 2.2.18: full run, Geant4 comparison,
      second-export and headless runs.
- [x] Enlarge the world boxes of `PathArray` and `array-of-array-of-solid`.
- [x] **GDML 2.2.22** on FreeCAD 26.3: full run, rebuilt run, Geant4
      comparison, menu commands.
- [x] The 10 known bugs in the menu commands (2.2.23).
- [ ] Export log on Windows (written to be portable; not yet run there).
- [x] Resolve the open items of the 1.1.3 round; refresh the committed
      baselines once the exports are confirmed against Geant4 (done on
      `test_FC_26.3`).
- [ ] Drop the GDMLTorus 0..360 workaround once FreeCAD
      [#35168](https://github.com/FreeCAD/FreeCAD/issues/35168) is fixed.
- [ ] `COG_Expanded_simple_array`: decide whether the volumes of border
      surface `ScintWrap01` should be exported.
- [ ] Move the remaining exporter `print()` diagnostics to `GDMLLog`.
