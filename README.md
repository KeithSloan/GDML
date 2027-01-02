# FreeCAD GDML Workbench

[![DOI](Documentation/DOImage.png)](https://doi.org/10.5281/zenodo.3787318)

A [FreeCAD](https://freecad.org) workbench for viewing, creating, and editing geometry described in **GDML** — the standard geometry format used by GEANT4, ROOT, and OpenMC Monte Carlo simulation frameworks.

---

## Who is this for?

This workbench bridges two communities that need to work together:

**Physicists and simulation engineers** who build detector or experiment geometries in GEANT4/ROOT using GDML can open those geometries in FreeCAD to visualise, inspect, and modify them — without needing deep CAD expertise.

**Mechanical engineers and CAD designers** who work in FreeCAD can design components and assemblies and export them directly to GDML, making the geometry immediately usable in GEANT4, ROOT, or OpenMC simulations — without needing to know the simulation frameworks.

The workbench also supports the reverse path described by L. Helary et al.: starting from a GEANT4 geometry, generating a STEP file for use in mechanical CAD workflows.

---

## What is GDML?

**GDML** (Geometry Description Markup Language) is an XML-based, application-independent format for describing 3D geometry. It is the primary geometry language for:

- **[GEANT4](https://geant4.org)** — the widely used particle physics Monte Carlo simulation toolkit
- **[ROOT](https://root.cern)** — CERN's data analysis and simulation framework
- **[OpenMC](https://openmc.org)** — an open-source Monte Carlo particle transport code popular in nuclear engineering

---

## Screenshots

Viewing CERN's LHCb Velo detector geometry:

![LHCB1](Images/LHCBVelo1.jpg) ![LHCB2](Images/LHCBVelo2.jpg) ![LHCB3](Images/LHCBVelo3.jpg)

---

## Capabilities

- **Import** GDML files from GEANT4, ROOT, or OpenMC — including large, complex detector geometries
- **View and navigate** volume hierarchies with display mode cycling (solid / wireframe / hidden)
- **Create** GDML geometry from scratch using native GDML solid types within FreeCAD
- **Edit** solid parameters, materials, placements, and rotations interactively
- **Export** to GDML for use in Monte Carlo simulations, from the GUI or (beta) from the command line (`freecadcmd`)
- **Tessellate** complex CAD shapes for GDML using FreeCAD's built-in mesher or [Gmsh](https://gmsh.info)
- **Convert** between GDML and STEP/STL/OBJ for exchange with mechanical CAD tools
- **FEM preparation** — create compound objects and material assignments for finite element analysis
- **Script** geometry from Python or AI tools with the experimental `GDMLDesign` API — see [Experimental Features](#experimental-features)

---

## Installation

### Recommended: FreeCAD Addon Manager

The easiest way to install the workbench:

1. Open FreeCAD
2. Go to **Tools → Addon Manager**
3. Search for **GDML** and click **Install**

### Prerequisites

| Library | Status | Notes |
|---------|--------|-------|
| `lxml`  | Bundled in FreeCAD 0.19+ | No action needed for modern FreeCAD |
| `gmsh`  | Must be installed manually | See below |

### Installing gmsh

The gmsh module must be installed for **the same Python interpreter that FreeCAD uses**, and must match the Gmsh library if FreeCAD ships one.

**Easiest way:** run any Gmsh command, for example **Gmsh Tessellate**. If gmsh is missing, the workbench shows a dialog with the exact install command for your FreeCAD. Copy it into a terminal, run it, then restart FreeCAD.

The sections below are for installing by hand. FreeCAD's `sys.executable` can be the FreeCAD program itself, which cannot run `-m pip`; use the `python` in the same folder.

#### macOS (FreeCAD 26.3 / Python 3.13)

FreeCAD 26.3 ships the Gmsh 4.15.2 library, so install the matching module into FreeCAD's own package folder:

```bash
/Applications/FreeCAD_26.3.app/Contents/Resources/bin/python -m pip install \
  --target "$HOME/Library/Application Support/FreeCAD/v26-3/AdditionalPythonPackages/py313" \
  "gmsh==4.15.2"
```

Do not leave out `--target` here: a plain install can overwrite FreeCAD's copy of the Gmsh library.

#### macOS (FreeCAD 1.0.0 / Python 3.11)

```bash
/Applications/FreeCAD\ 1.0.0.app/Contents/Resources/bin/python3.11 -m pip install "gmsh<5"
```

#### Windows (FreeCAD installed on D:\\)

```bat
D:\FreeCAD\bin\python -m pip install --upgrade pip
D:\FreeCAD\bin\python -m pip install --target="D:\FreeCAD\bin\Lib\site-packages" "gmsh<5"
```

> Gmsh 5 has not been tested with this workbench.

#### Verifying gmsh is correctly installed

Paste the following into FreeCAD's Python console:

```python
import gmsh
gmsh.initialize()
print(gmsh.option.getString("General.BuildInfo"))
gmsh.finalize()
```

---

## Quick Start

### Opening a GDML file (physicist's workflow)

1. Select the **GDML workbench** from the workbench dropdown
2. **File → Open** and select your `.gdml` file
3. A dialog will appear with two options:
   - **Import** — load the full geometry (suitable for small to medium files)
   - **Scan Vol** — load volume names only, expanding individual volumes on demand (recommended for large files like `alice.gdml`)
4. Use the **tree view** to navigate the volume hierarchy
5. Click the **cycle display icon** (first icon on the GDML toolbar) to toggle a selected volume between solid, wireframe, and hidden

> **Large files:** For complex detectors, use Scan Vol mode. Volumes not yet expanded are prefixed with `NOT_Expanded_`. Select one and click an Expand icon to process it.

### Creating geometry for simulation (engineer's workflow)

1. Select the **GDML workbench** and choose **File → New**
   — this loads a default GDML document with materials and a World Volume
2. Click a **GDML solid icon** on the toolbar to create a solid (Box, Tube, Sphere, etc.)
   — the solid is created inside a Part (GDML Volume) automatically
3. Select the object in the tree and edit its **properties** (dimensions, material, placement)
4. Drag volumes into the correct position in the tree hierarchy
5. When ready, select the **World Volume** and use **File → Export**, choosing GDML as the file type

---

## Usage

Full documentation is available on the [GDML Workbench Wiki](https://github.com/KeithSloan/GDML/wiki), including:

- [Converting STEP files to GDML](https://github.com/KeithSloan/GDML/wiki/Step2Tessellate)
- [Tessellating Part Design objects](https://github.com/KeithSloan/GDML/wiki/Tessellating-Part-Design-Objects)
- [Extruded sketches](https://github.com/KeithSloan/GDML/wiki#extruded-sketches)
- [Revolved sketches](https://github.com/KeithSloan/GDML/wiki#revolved-sketches)
- [Arrays of objects](https://github.com/KeithSloan/GDML/wiki#arrays-of-objects)
- [Mirrored objects](https://github.com/KeithSloan/GDML/wiki#mirrored-objects)
- [Scaled objects](https://github.com/KeithSloan/GDML/wiki#scaled-objects)
- [Optical properties](https://github.com/KeithSloan/GDML/wiki/Optical-Support)
- [Import of OBJ files](https://github.com/KeithSloan/GDML/wiki/Import-of-OBJ-file)
- [The Gmsh Min experiment](https://github.com/KeithSloan/GDML/wiki/Gmsh---Min-Tessellate): why fewer facets were not faster

---

## Tessellation

When a FreeCAD shape cannot be represented exactly as a GDML primitive solid, it is tessellated — broken into triangular or quadrilateral facets — and exported as a GDML `<tessellated>` solid.

### Tessellate (FreeCAD mesher)
![GDML Tessellate icon](freecad/gdml/Resources/icons/GDML_Tessellate.svg)

Creates a GDML tessellated solid from any FreeCAD shape using FreeCAD's built-in mesher.

### Tessellate with Gmsh
![GDML Tessellate Gmsh icon](freecad/gdml/Resources/icons/GDML_Tessellate_Gmsh.svg)

Opens a Gmsh panel. **Gmsh** can be pressed again with other values: the mesh is replaced.

- **Max Length** — the largest edge of a facet, in mm.
- **Accuracy** — how far facets may be from a curved face: 0.1 mm by default, more for objects larger than half a metre. Take less than the gaps between round parts.
- **Segments per Circle** — the least number of facets round a circle, for small round parts.
- **Mesh touching objects together** — with several objects, off by default: those that touch get the same facets where they do. They stay separate objects, each with its own volume and material. Without it the facets of a round part and its hole can cut into each other, which Geant4 sees as an overlap; flat faces are no problem. Select the parts that touch at the same time.

The mesh types:


- **Triangular** — triangles only.
- **Quadrangular** — mostly quads, with triangles where facets do not pair up. On export each quad is written as two triangles, so for Geant4 there is nothing to gain: use Triangular. Before 2.2.21 this option produced only triangles and could cut across curved faces at coarse settings, so re-mesh curved parts made with it.

Select one object, several, or a volume or group for all the solids in it. With several, one panel meshes them all, and each gets a Max Length to suit its own size; untick **Max Length to suit the size of each object** to use the same for all. The tessellations keep the names of the originals. Where a volume holds several solids, as after importing a STEP file, each tessellation gets a volume of its own, `LV-<name>`, which can be given a material or made a sensitive detector. If one object cannot be meshed, the others still are, and a message says which was not.

The Parallelograms option was removed in 2.2.21 because it could crash Gmsh, and FreeCAD with it.

A new **GmshTessellated** object is created in the volume of the source object, or in a new `LV-<name>` volume next to it if that volume holds other solids. Running the command again on a document made with 2.2.23 or before adds the volumes that are missing. On export, **only the GmshTessellated object is written to GDML** — the source object is suppressed (its `exportFlag` property is set to `False`). Running the command again, on either of them, updates the existing tessellation in place.

### Gmsh Min Tessellate (dropped)

An experiment: join triangles into quads, so that Geant4 has fewer facets and runs faster. It does not work out. Geant4 is slower with quads (4 to 58 times in our benchmark), and it refuses quads that are not exactly flat, which gave wrong volumes for turned objects. The two commands (Gmsh Min and Gmsh Min Quad) were dropped in 2.2.23. Use **Tessellate** or **Tessellate with Gmsh**.

Documents with objects made by them still open. **Export them again:** quads made by Gmsh are now written as triangles, which puts the GDML file right.

The tests and the reasons are in [benchmark/BENCHMARK.md](benchmark/BENCHMARK.md) and on the [wiki](https://github.com/KeithSloan/GDML/wiki/Gmsh---Min-Tessellate).

### Mesh ↔ Tessellated conversion
- **FC Mesh → GDML Tessellated** ![icon](freecad/gdml/Resources/icons/GDML_Mesh2Tess.svg) — converts any FreeCAD mesh (STL, PLY, etc.) to a GDML tessellated solid
- **GDML Tessellated → FC Mesh** ![icon](freecad/gdml/Resources/icons/GDML_Tess2Mesh.svg) — converts back for use with FreeCAD's mesh tools

### GDML Tetrahedron
![GDML Tetrahedron icon](freecad/gdml/Resources/icons/GDML_Tetrahedron.svg)

Creates a tetrahedral mesh of a shape using Gmsh and exports it as a GDML Assembly of GDML Tetra elements, in place of the original shape. A panel sets the size of the mesh:

- **Element size** — the largest element. The default is a quarter of the longest side of the shape, which gives some hundreds of tetrahedra for a plain solid.
- **Segments per circle** — how closely curved faces are followed; 12 by default. This decides the number for a shape with many holes: a plate with 15 holes gets about 4000.

**Mesh** can be pressed again with other values: the tetrahedra are replaced. The panel shows how many there are and how far their volume is from the original. Keep the number low, as each tetrahedron is a volume in Geant4; above 5000 the command asks first.

As with Gmsh Tessellate, select one object, several, or a volume or group for all the solids in it. With several, each gets an element size to suit it, unless **Size to suit each object** is unticked, and the 5000 are for all together.

Where a volume holds several solids, as after importing a STEP file, each gets a volume of its own for its tetrahedra, `LV-<name>`, the same one as for Gmsh Tessellate. Use **Set SensDet** on that volume to make all its tetrahedra a sensitive detector.

Documents with a tetrahedral mesh have to be exported again with 2.2.23 or later: Geant4 could not read the GDML files written before.

### Check Overlaps
![Check Overlaps icon](freecad/gdml/Resources/icons/GDML_CheckOverlaps.svg)

Geant4 gives wrong results if volumes overlap, or stick out of the volume they are in. This lists those that do, how deep, where, and why: because the model is like that, because a part is there twice, or because of the facets. It checks all volumes in the world, or those selected. Click a line to select the two volumes. Depths below 0.001 mm are not reported, or 0.01 mm where a solid that is not tessellated is round. From Python: `freecad.gdml.GDMLOverlaps.overlapReport(document)`.

If the facets are the cause, mesh those parts again with **Mesh touching objects together**, or with a smaller Accuracy.

### Mesh Size
![Mesh Size icon](freecad/gdml/Resources/icons/GDML_MeshSize.svg)

Reports, for each selected mesh, the number of elements and points, the shortest, mean and longest edge, the volume, and how far that is from the solid it was made from. It takes GDML tessellated solids, tetrahedra and FreeCAD meshes; select a volume for all the meshes in it, or nothing for all in the document. The figures are written to the Report View too. From Python: `freecad.gdml.GDMLMeshSize.meshReport(objects)`.

## World volume and sensitive detectors

- **Resize World to contain all volumes** makes the box of the world 1.3 times what its contents need. The world is the outer volume (Part) of the document. In a STEP model that has no world box it makes one. Volumes that are next to the world, where a STEP file is imported, are put in it.
- **Set SensDet** makes the selected volumes sensitive detectors: one name for all that are selected. In a STEP model, tessellate first, then select the `LV-<name>` volumes.

---

## Import / Export

### Supported GDML → FreeCAD solid types

All standard GDML primitives are supported on import, including all solids used in the CERN Alice and LHCb detector geometries.

### FreeCAD → GDML automatic mapping

| FreeCAD object | GDML solid |
|----------------|-----------|
| Cube | Box |
| Cone | Cone |
| Cylinder | Tube |
| Sphere | Sphere |

Objects that do not map to a GDML primitive are automatically tessellated on export. Planar objects produce 3- or 4-vertex facets; curved objects are meshed to triangular facets.

Other FreeCAD objects:

- **Booleans** (Cut, Fuse, Common, MultiFuse, MultiCommon) become GDML
  boolean solids or a `multiUnion`. A MultiCommon is written as the solid
  FreeCAD shows (FreeCAD 26.3 intersects the first shape with the union of
  the others).
- **Mirror** (Part Mirroring) becomes a placement with a reflection.
- **Draft arrays** (ortho, polar, path, point, link arrays) and **clones**
  become a `multiUnion`; an array of Parts becomes one placement per element.
- **Extrusions and revolutions** of sketches: curved edges are replaced by
  straight segments placed so the area (and so the volume) stays the same.
  To place the segment ends on the curve instead (as before 2.2.18), set the
  boolean parameter `discretiseKeepVolume` to false in
  `BaseApp/Preferences/Mod/GDML` (Tools → Edit parameters).

### Exporting to GDML

1. Select the **World Volume** in the tree (default name: `WorldVol`)
2. **File → Export**
3. Set file type to **GDML**
4. Give the file a `.gdml` extension

Warnings and errors from the export appear in the Report View and are also
written to `<file>.gdml.log` beside the exported file (turn off with the GDML
preference `ExportLogFile`).

Exporting again in the same FreeCAD session gives the same file: every export
starts from a clean state. (Before 2.2.18 a second export could lose
tessellated solids, and only a FreeCAD restart fixed it.) To export without
the GUI, see [Export without the GUI](#export-without-the-gui).

### Export without the GUI

> **Beta** - new in GDML export 2.3 (workbench 2.2.18). Tested with the
> test collection on branch [`test_FC_26.3`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_FC_26.3): on FreeCAD 26.3 the
> headless export of each of its 80 FreeCAD files is byte-for-byte the same
> as the GUI export, and exporting it a second time gives the same file.
> Please report any document where the two differ.

A saved document can be exported to GDML with `freecadcmd` (FreeCAD's
command-line program), for batch runs and CI. The files are given in
environment variables, because `freecadcmd` tries to open any file named on
its own command line:

```bash
GDML_IN=~/designs/detector.FCStd GDML_OUT=~/designs/detector.gdml \
    /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd \
    /path/to/GDML/CommandLine/fcstd2gdml.py
```

`GDML_WORLD=<label>` picks the world volume when the document has more than
one root App::Part. From Python (a macro, a script, or `freecadcmd`):

```python
from freecad.gdml import exportGDML
exportGDML.exportWorld(world, "~/out.gdml")              # an open document
exportGDML.exportDocument("~/in.FCStd", "~/out.gdml")     # a saved file
```

Neither uses the GUI selection. Without the GUI the export works out the
volume tree from the document itself (what the tree view shows) and reads the
shape colours and mesh deviation saved in the `.FCStd` (Part's defaults for
anything not saved). Every export,
with or without the GUI, starts from a clean state, so exporting again in the
same session gives the same file.

### Known FreeCAD issue: scaled tori

FreeCAD 26.3 (OpenCASCADE 8.0.2) scales a torus whose tube section runs from
-180° to 180° uniformly when asked for a non-uniform scale, for example a
Draft Clone with Scale (2.5, 1, 1): the result is scaled by the cube root of
2.5 on every axis, with no warning
([FreeCAD #35168](https://github.com/FreeCAD/FreeCAD/issues/35168)). GDML
tori are built with a 0° to 360° section from 2.2.18 and are not affected;
other tori built with a -180° to 180° section may be.

### Materials export/import

Select the **Materials Group** in the tree view and use File → Export to save material definitions as an XML file (use `.xml` extension, not `.gdml`). This file can be imported into another FreeCAD document to transfer material definitions.

The `Materials/` directory includes pre-built material XML files including the full NIST materials database.

---

## Experimental Features

Experimental features are included so that people can try them and report
back before they are finished. For each one, **experimental** means:

- **Limited testing.** It works in the cases the developers have tried, but
  it has not been tested widely, and some paths have not been tested at all —
  each feature below says what is untested.
- **It may change.** Commands, function names, parameters and output may
  change between releases without notice, and files or scripts that rely on
  them may need updating.
- **Check the results.** Before using its output in a production simulation,
  check it — for example, load the exported GDML into Geant4 and compare
  volumes and positions.
- **Opt in only.** Nothing else in the workbench depends on these features;
  they do nothing unless you use them.
- **Feedback is the point.** Please report problems, and things that work
  well, as a [GitHub issue](https://github.com/KeithSloan/GDML/issues) with
  the feature name in the title, your FreeCAD version and operating system,
  the steps to reproduce, and a sample file if you can.

When a feature is considered stable it moves out of this section.

| Feature | How to use it | Status |
|---------|---------------|--------|
| [Shapes2GDML](#shapes2gdml) | **GDML → Analyse Shape → GDML** | GDML export to Geant4 untested |
| [Scripting API](#scripting-api) | Python: `freecad.gdml.GDMLDesign` | New in 2.2.11; not yet tested by users or checked in Geant4 |
| [OpenMC export](#openmc-export) | **File → Export → OpenMC (\*.xml)** | Alpha: basic geometry and materials |

### Shapes2GDML

> **Untested:** GDML export to Geant4 — it assumes the existing exporter
> suffices; treat output as provisional. Needs more test cases and Geant4
> performance-comparison runs.

Converts imported CAD solids (STEP/IGES/BREP) into native GDML.

Imported parts are boundary-representation solids; GDML/Geant4 prefer
constructive solid geometry from analytic primitives. Shapes2GDML analyses a
selected solid and rebuilds it from native primitives where possible,
falling back to tessellation only for genuinely freeform geometry.

**GDML → Analyse Shape → GDML** (also on the GDML toolbar): select solids, run
it, and the dialog reports the analysis and offers **Convert to Native**,
**Recover CSG**, and **Tessellate**, enabled by what was found.

Guiding principle: **prefer native primitives — cylinders and spheres
especially — over tessellation**, even when the surrounding body must itself
be tessellated. Analytic solids are exact and cheaper for Geant4 navigation;
tessellation introduces faceting error and is slower.

See [`Documentation/Shapes2GDML.md`](Documentation/Shapes2GDML.md) for the
recovery pipeline, the tessellate-vs-boolean trade-offs, accuracy notes, and
current limitations.

### Scripting API

> **Untested:** new in 2.2.11 and not yet tested by users; GDML files written
> through it have not yet been loaded into Geant4. Function names and
> defaults may still change.

`freecad.gdml.GDMLDesign` builds GDML geometry from Python: the FreeCAD
Python console, a macro, or an AI assistant driving FreeCAD (for example
through an MCP server). Every call checks its input and raises an error
saying what to do instead — an unknown material, for example, lists the
closest matches rather than silently substituting another.

```python
from freecad.gdml import GDMLDesign as gd

gd.newDocument("Demo")
shield = gd.makeBox(100, 100, 50, material="G4_Pb", name="Shield")
hole = gd.makeTube(0, 5, 60, material="G4_Pb")
gd.makeSubtraction(shield, hole)          # hole keeps its placement
det = gd.makeTube(0, 20, 10, material="G4_SODIUM_IODIDE", name="Detector",
                  position=(0, 0, 100))
gd.setSensitive(det, "DetSD")
print(gd.designTree())                     # text outline of what was built
gd.exportGDML("~/demo.gdml")               # grows the world box to fit
```

- Every GDML solid type has a `make*` function; each solid goes in its own
  logical volume, placed in the world or in the `parent=` volume.
- Dimensions follow the GDML element of the same name (box `x`, `y`, `z` are
  full lengths; eltube `dx`, `dy`, `dz` are half lengths). Lengths default to
  mm and angles to degrees; `position` uses the same length unit as the solid.
- `rotation` is the rotation as seen in FreeCAD — `(rx, ry, rz)` degrees about
  the fixed X, then Y, then Z axes — and the exporter converts it to GDML's
  convention.
- Also: `listMaterials`, `addMaterial` (formula or mixture),
  `assignMaterial`, `makeUnion` / `makeIntersection`, `makeAssembly`,
  `placeCopy` (another physvol of a volume), `describe`, `fitWorld`.
- Optical properties, for Geant4's optical physics: `addMatrix` (a
  constant or a table such as `[("2.0*eV", 1.82), ("3.5*eV", 1.84)]`),
  `setMaterialProperty` (e.g. RINDEX, SCINTILLATIONYIELD on a material),
  `makeOpticalSurface`, `setSkinSurface` (a wrapping round a volume) and
  `setBorderSurface` (between two placements).  New in 2.2.17; the GDML
  they write has not yet been loaded into Geant4.
- `print(gd.apiSummary())` lists every function; `help(gd.makeCone)` shows
  its parameters.
- `exportGDML` works with or without the GUI (see [Export without the GUI](#export-without-the-gui)).

**Trying it out** — after installing or updating the workbench with the
Addon Manager, paste this line into the FreeCAD Python console
(**View → Panels → Python console**):

```python
import os, freecad.gdml as g; exec(open(os.path.join(os.path.dirname(g.__file__), "tests", "ai_functions", "smoke_test.py")).read())
```

It opens a new document, builds every solid type, a boolean and an assembly
with copies, exports a GDML file to your temp folder and prints PASS/FAIL
lines. Please include that output when reporting a problem.

### OpenMC export

> **Alpha:** basic geometry and materials work; reactor materials are
> supported through the `ReactorMaterials` sub-groups (see
> [Materials Architecture](#materials-architecture)).

Select the **World Volume** in the tree, then **File → Export** and choose
the file type **OpenMC (\*.xml)**.

---

## Materials Architecture

The workbench maintains a structured hierarchy of material groups in each document:

```
Materials/
    Geant4/              ← G4_* NIST pre-defined materials (GEANT4 resolves these internally)
    ReactorMaterials/    ← OpenMC-only reactor materials (TMZ, LBE, enriched uranium alloys…)
Elements/
    ReactorMaterials/    ← OpenMC-only enriched uranium elements
Isotopes/
    ReactorMaterials/    ← OpenMC-only isotopes (U234, U235, U238)
```

**For GDML/GEANT4 workflows:** only user-defined materials and `G4_*` NIST materials appear in the material selector. Reactor materials are intentionally excluded from GDML export to avoid invalid GEANT4 geometry.

**For OpenMC workflows:** reactor materials are accessible via the **Set Material** command dialog (select the object, GDML menu → Set Material, choose the ReactorMaterials group). The OpenMC exporter finds them automatically through the sub-group structure.

### Migrating older documents

Documents created before May 2026 may have reactor elements placed directly in the top-level `Elements` group rather than in a `ReactorMaterials` sub-group. When the workbench detects this on opening a file it will prompt you to run:

**GDML menu → Migrate Reactor Sub-Groups**

This command moves the reactor isotopes and elements into the correct sub-groups and is safe to re-run on already-correct documents.

---

## FEM (Finite Element Analysis)

Use the **Compound icon** ![Compound icon](freecad/gdml/Resources/icons/GDML_Compound.svg) to prepare a GDML geometry for FEM analysis:

1. Select the World Volume and click the Compound icon — this creates a Compound object and an FEM Analysis object, with all GDML materials added automatically
2. Switch to the **FEM Workbench** to proceed with meshing and analysis

GDML material objects carry thermal parameters that can be edited before creating the compound, enabling thermal FEM analysis on simulation geometries.

---

## Standalone Utilities

Command-line utilities for working with GDML files outside FreeCAD are maintained in a separate repository: [GDML_Command_Line_Utils](https://github.com/KeithSloan/GDML_Command_Line_Utils).

The `Utils/` directory also contains `gdml2step.py` for converting a GDML file to STEP format:

```bash
python3 gdml2step.py <input.gdml> <output.step>
```

---

## Sample Files

The `SampleFiles/` directory contains example GDML files. Notable examples:

- **`lhcbvelo.gdml`** — the LHCb Velo detector. This is a large, complex file that takes over a minute to import. Use the volume toggle icon (first GDML icon) to selectively display volumes as solid or wireframe.

---

## Citing

If this workbench contributed to published research, please cite it:

[![DOI](Documentation/DOImage.png)](https://doi.org/10.5281/zenodo.3787318)

**Selected publications using this workbench:**

- Helary et al. — GEANT4 → STEP → CAD workflow: http://doi.org/10.1140/epjs/s11734-021-00249-z

- Le, Hashemi, Ottensmeyer, Sabet — *Flexible and Generic Framework for Complex Nuclear Medicine Scanners using FreeCAD/GDML Workbench*
  [arXiv:2411.12751](https://arxiv.org/abs/2411.12751) | [CAD Journal Vol. 23 No. 1](https://www.cad-journal.net/files/vol_23/Vol23No1.html)

- VPG4 — *Versatile Parallelizable Geant4 Interface*
  [ResearchGate](https://www.researchgate.net/publication/372909610_VPG4_Versatile_Parallelizable_Geant4_Interface_A_Novel_Platform_for_Modeling_Complex_Nuclear_Medicine_Imaging_Scanners)

- Munther Hindi — presentation at the 15th GEANT4 Space Users Workshop, NASA Pasadena:
  [Video](https://www.youtube.com/watch?v=VrcFnbr1HLQ) | [PDF](https://github.com/KeithSloan/GDML/blob/Main/Presentation/GDML_Workbench_Pasadena_without_animation.pdf)

---

## Roadmap

**Core:**
- [~] OpenMC export (alpha — basic geometry and materials working; reactor materials sub-group support complete — see [Experimental Features](#openmc-export))
- [ ] Change XML handling to use Python classes rather than global variables
- [ ] Add support for GDML `quantity` elements
- [ ] Add facility to edit Materials, Isotopes, and Elements interactively
- [ ] Add further GDML solid types

**Testing** (see [TESTING.md](TESTING.md)):
- [x] FreeCAD 1.1.3, with Geant4 centre-of-mass comparison
- [x] FreeCAD 1.1.4
- [x] FreeCAD 26.3, with Geant4 centre-of-mass comparison (79 of 80 match; Sweep differs by its tessellation) - test repo branch [`test_FC_26.3`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_FC_26.3)

**Workbench:**
- [ ] Dialog for setting initial GDML object parameter values
- [ ] Analyse FreeCAD file to identify objects that convert directly vs. require tessellation
- [ ] Provide mesh preview for objects that will be tessellated on export
- [ ] Controls to tune tessellation quality per object before export

---

## Acknowledgements

**Core developers:** Keith Sloan · Munther Hindi · Damian Lambert

**Graphic icons:** GDML shapes by Jim Austin (jmaustpc) · Cycle icon by Flaticon (www.flaticon.com)

**Special thanks:** Munther Hindi for extensive problem solving · Luzpaz for documentation help

**Contributors:** Louis Helary · Emmanuel Delage · Ami Hashemi · Wouter Deconnink · Hilden Timo · Atanu Quant · Masaki Morita

**Joint work of Keith Sloan and Claude:** from 25 November 2026 changes were made together with Claude, Anthropic's AI assistant. Keith decided what was needed, tested it and released it; Claude wrote most of the code, tests and documentation. Git names only Claude as the author of the 83 commits from `dfc6aaf1` (25 November 2026) to `6a786944` (1 January 2027), versions 2.2.10 to 2.2.26: they are joint work. Later ones name both. To list them: `git log --author="Claude <" 6a786944`.

**FreeCAD forum:** wmayer · Joel_graff · chrisb · DeepSOIC · ickby · edwilliams16 · looooo · easyw-fc · bernd · vocx · sgrogan · onekk (Carlo D) · OpenBrain · Roy_043 · TheMarkster · jeno

**OpenCASCADE forum:** Sergey Slyadnev · **Stack Overflow:** Daniel Haley

---

## Testing

Every release is tested against the
[FreeCAD_GDML_Test_Collection](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection):
each test file is opened, exported to GDML (with and without the GUI, and
twice in one session) and its centre of mass computed, then each export is
loaded into Geant4 and the volumes and centres of mass are compared with
FreeCAD's. Each FreeCAD version has its own branch of the test repo, holding
the test files re-saved with that version and its baselines; FreeCAD 26.3 is
tested on [`test_FC_26.3`](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection/tree/test_FC_26.3). How to run it, the results for each FreeCAD
version and the open items are in [TESTING.md](TESTING.md).

The centre-of-mass script is `Macros/calcCenterOfMass.py` (a copy is in
`Utils/`): run it as a FreeCAD macro with the world volume selected. It is
the same file the test collection uses; keep the copies identical.

---

## Feedback and Contributing

- **Bug reports:** [Open an issue](https://github.com/KeithSloan/GDML/issues)
- **Test files:** Small to medium GDML files for testing are always welcome
- **Contact:** keith[at]sloan-home[dot]co[dot]uk

---

## Development Notes

Based on `gdml.xsd`. Key structural constraints:

- Volumes **must** have a solid ref and a material ref
- PhysVol **must** contain a volref (or file); the volref must not be the same as the current volume name; may contain position/rotation or refs to defined position/rotation

NIST materials database: https://www.nist.gov/pml/productsservices/physical-reference-data
