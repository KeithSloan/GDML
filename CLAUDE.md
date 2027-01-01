# GDML Workbench — Developer Guide (CLAUDE.md)

This file is the primary orientation document for AI coding assistants working in this repo.

---

## Project Overview

A FreeCAD workbench for viewing, creating, editing, and exporting geometry described in GDML (Geometry Description Markup Language) for use in GEANT4, ROOT, and OpenMC Monte Carlo simulation frameworks.

All Python lives under `freecad/gdml/`.

---

## Key Files

| File | Role |
|------|------|
| `importGDML.py` | GDML import, document structure creation, `processGDML`, `processGEANT4`, `processReactor`, `migrateReactorSubGroups` |
| `exportGDML.py` | GDML export — solids, materials, tessellation, Gmsh shapes. `exportWorld(world, path)` / `exportDocument(fcstd, path)` export without the GUI or the selection; `_beginExport()` resets all per-export state (add any new module/class-level cache there) |
| `exportOpenMC.py` | OpenMC XML export (alpha) |
| `GDMLObjects.py` | Proxy classes for all GDML solid types; `MaterialsList`, `GroupedMaterials`, `addMaterialsFromGroup`, `rebuildMaterialsList` |
| `GDMLMaterials.py` | `getMaterialsList`, `newGetGroupedMaterials` — material lists for UI |
| `GDMLCommands.py` | All FreeCAD GUI commands and dialogs (toolbar, menus) |
| `GmshUtils.py` | Gmsh tessellation helpers (`GmshTessellate`, `GmshMinTessellate`) |
| `GDMLMeshSize.py` | Size of a mesh (elements, edges, volume against the original) for the **Mesh Size** command and the Tetrahedron panel; `meshReport(objs)` works without the GUI |
| `GDMLOverlaps.py` | **Check Overlaps**: `checkOverlaps()`, on the facets that are exported; works without the GUI. Which solid holds the others follows `isContainer()` in `exportGDML.py` |
| `GDMLWorld.py` | Which App::Part is the world (`findWorldVol`), its box, and `resetWorld()`; works without the GUI. Do not take the first App::Part of a document: a STEP file makes the inner ones first |
| `init_gui.py` | Workbench activation, toolbar/menu registration, `MyObserver` |
| `GDMLShared.py` | Shared globals (trace, define, printverbose) |
| `GDMLLog.py` | Export warnings/errors → Report View and `<file>.gdml.log` (`start`/`stop` around an export; `warning`, `error`, `info`) |
| `GDMLDesign.py` | Scripting API for building geometry from Python / AI tools (`newDocument`, `make*`, booleans, `placeCopy`, materials, optical properties, `designTree`, `exportGDML`). Use it rather than creating PartFeatures by hand; `apiSummary()` lists it. The `make*` functions live at the end of `GDMLObjects.py`. Self-tests: `tests/ai_functions/smoke_test.py`, `tests/ai_functions/optical_test.py` |
| `Resources/` | Icons, `Default.gdml`, `Geant4Materials.xml`, `NIST_Isotopes.xml`, `ReactorMaterials.xml` |

---

## FreeCAD Document Structure

When a GDML document is created or opened the workbench populates these top-level FreeCAD groups:

```
Isotopes/
    ReactorMaterials/    ← OpenMC-only: U234, U235, U238
Elements/
    ReactorMaterials/    ← OpenMC-only: enriched_U1 … enriched_U20
Materials/
    Geant4/              ← G4_* NIST / HEP / Space pre-defined materials
    ReactorMaterials/    ← OpenMC-only: TMZ, U_Cr, LBE, Tungsten_Carbide …
```

User-defined materials sit directly inside `Materials/` (not in a sub-group).

---

## Materials Architecture — Critical Rules

**Geant4 GDML export (`exportGDML.py`)**

1. `createIsotopes()`, `createElements()`, `createMaterials()` each **skip** any child whose label is `"ReactorMaterials"`.
2. `createMaterials()` also skips `"Geant4"` — Geant4 resolves `G4_*` materials internally; no explicit definitions are needed in the GDML file.
3. `getMaterial(obj)` classifies each solid's material:
   - `G4_*` prefix → adds to `usedGeant4Materials`
   - label `"ReactorMaterials"` (the container, not a material) → substitutes default with a warning
   - found inside `Materials/ReactorMaterials` → adds to `usedReactorMaterials`
4. `postCreateGeantMaterials()` emits `<material name="G4_…">` tags (no element/isotope decomposition — Geant4 NIST manager handles that internally).
5. `postCreateReactorMaterials()` runs only when `usedReactorMaterials` is non-empty — exports reactor material definitions on demand.
6. `_fixMissingIsotopes()` post-pass fills any isotope gaps from `NIST_Isotopes.xml`.

**OpenMC export (`exportOpenMC.py`)**

- `elementGroup()`, `materialGroup()`, and `createElement()` all **recurse into sub-groups**, so they find reactor elements/materials inside their `ReactorMaterials` sub-groups transparently.
- `FreeCAD.ActiveDocument.getObject(name)` is sub-group-transparent (FreeCAD stores all objects in a flat internal namespace even when grouped in the UI).

**UI material selectors**

- `addMaterialsFromGroup()` (`GDMLObjects.py`) — skips `"Geant4"` and `"ReactorMaterials"` containers. This populates the `material` `App::PropertyEnumeration` on GDMLObjects (the Properties panel dropdown).
- `getMaterialsList()` (`GDMLMaterials.py`) — skips `"Geant4"` and `"ReactorMaterials"`. Used by `exportOpenMC.getMaterial()`.
- `newGetGroupedMaterials()` (`GDMLMaterials.py`) — includes reactor materials as a separate group (`GroupedMaterials["ReactorMaterials"]`). Used by the **Set Material** command dialog. Normal user-defined materials appear under `"Normal"` — the `"ReactorMaterials"` container label is excluded from `"Normal"` via `_NORMAL_SKIP`.

**The result:** Reactor materials can never accidentally become the default material for a new GDML object. They remain accessible for deliberate assignment via the Set Material dialog (for OpenMC workflows).

---

## Reactor Sub-Group Migration

Documents saved before May 2026 may have reactor isotopes/elements directly in the top-level `Isotopes` and `Elements` groups rather than in the `ReactorMaterials` sub-groups. Detection and repair:

- `MyObserver._checkReactorMigration(doc)` in `init_gui.py` — fires on `Activated`, `slotOpenDocument`, `slotActivateDocument`, and `slotFinishRestoreDocument`. Detects `enriched_U1` directly in `Elements`. Shows a warning dialog at most once per doc per session.
- **GDML → Migrate Reactor Sub-Groups** (`MigrateReactorSubGroupsCommand`) — calls `importGDML.migrateReactorSubGroups()` to move objects into sub-groups. Safe to re-run on already-correct documents.

---

## Gmsh Tessellation

- **Gmsh Tessellate** — full Gmsh panel; user controls mesh type and characteristic lengths, iterative re-meshing before commit.
- **Gmsh Min Tessellate** and **Gmsh Min Quad** — dropped in 2.2.23: not registered, not in the menu or toolbar. The code stays for reference and for the command tests. Fewer facets made Geant4 slower, not faster, and quads that are not flat gave wrong volumes: `benchmark/BENCHMARK.md`.

**Gmsh Tessellate** meshes with `GmshUtils.meshTogether()`: touching solids in one model (`occ.fragment`), edge lengths from the radius of curvature and the accuracy (`_facetSize`), facets turned outward by `_outward()` (the signs of `getBoundary` are not reliable).

**Never write quads made by Gmsh to GDML:** `GDMLTessellatedExporter._addFacet()` splits them. Geant4 refuses a quad that is not flat to 1e-11 mm and is slower with quads. Quads from an imported GDML file are kept as they are.

`GmshUtils.initialize()` returns `False` (after telling the user) when gmsh is unusable; callers must stop. Do not offer Gmsh algorithm 9 (it segfaults), and do not use algorithm 8 for quads (it cuts across curved faces): see `setMeshParms()`.

The Gmsh commands:
1. Create a `GmshTessellated` sibling object in the document tree.
2. Set `exportFlag = False` on the original source object so it is suppressed from GDML export.
3. Re-running on the same source object updates the existing tessellation in place.

`GmshUtils.py` contains the shared helpers. Gmsh must be installed for the **same Python interpreter that FreeCAD uses** — a version mismatch will produce a clear error message with the correct install command.

---

## Python Version Constraint

The project instructions require that Gmsh be installed for the same Python version that FreeCAD uses. When adding Gmsh-related code, check that the Python version used by both matches. The workbench enforces this at runtime and shows the correct `pip install` command if a mismatch is detected.

---

## Export Flag

Every GDMLObject has an `exportFlag` boolean property. When `False` the object (and its sub-tree) is skipped during GDML export. Gmsh tessellation sets this on the source object automatically. Users can also set it manually to exclude objects from export without deleting them.

---

## Export Log and Testing

- Report problems found during export with `GDMLLog.warning()` /
  `GDMLLog.error()`, not `FreeCAD.Console` or `print`: they reach the Report
  View **and** `<file>.gdml.log`, which the test harness reads
  (`OK_WITH_WARNINGS`). Keep it cross-platform: `pathlib`, UTF-8, always
  `stop()` in a `finally`.
- Tests live in the separate repo
  [FreeCAD_GDML_Test_Collection](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection)
  (`autotest/`), including the Geant4 centre-of-mass comparison. See
  `TESTING.md` for how to run it and the current results. Test a fix on the
  affected files first (`AT_ONLY`), then a full run.
- **Rule: the export check.** Before a change that involves the export
  (`exportGDML.py`, `GDMLObjects.py`, `GDMLShared.py` or anything else the
  export calls; if in doubt, it counts), or new or changed test files, is
  merged or pushed, run `AT_GEANT4=1 autotest/run_export_check.sh <fc> <id>` in
  the test repo. It exports every test file in three ways: a fresh FreeCAD for
  each file, all in one FreeCAD, and `freecadcmd` without the GUI, and compares
  the files. It must end with `PASS`. Report the result; if a part could not be
  run, say which.
- Fixes go on a branch, not directly on `Main`.
- Commits made by an AI assistant for Keith name him as the author, and the
  assistant in a `Co-authored-by:` line, so that GitHub credits both.

---

## Coding Style Observed in This Project

- Short, focused functions; logic shared via module-level helpers.
- Skip-list pattern: `_SKIP_LABELS = {"Geant4", "ReactorMaterials"}` before loops.
- Recursive inner functions (`_search`, `_findElement`) for sub-group traversal.
- `global` declarations at the top of functions that modify module-level state.
- FreeCAD `App::PropertyEnumeration` for material dropdowns; set allowed values by assigning a list, then set current value by assigning the string.
- Avoid diagnostic `print` calls in shipped code unless they serve as meaningful progress indicators.
