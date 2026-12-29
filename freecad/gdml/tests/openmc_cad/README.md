# Tests for the OpenMC CAD exporter

```bash
cd freecad/gdml/tests/openmc_cad
./run_all.sh                                          # designs in cases.py
./run_all.sh ~/Workbenches/FreeCAD_GDML_Test_Collection/FC_test_files
./run_all.sh part.step "another part.stp"             # STEP files work too
```

## Before you start

- **FreeCAD:** on macOS the newest one in /Applications is used; set
  `FREECADCMD` for another.
- **Test files:** `FC_test_files` is in
  [FreeCAD_GDML_Test_Collection](https://github.com/KeithSloan/FreeCAD_GDML_Test_Collection).
  Use the branch saved with your FreeCAD, e.g. `git switch test_FC_26.3`. The
  designs in `cases.py` need no files.
- **A Python with numpy**, named by `OPENMC_PYTHON`, for the checks. The OpenMC
  stage needs OpenMC in it as well, but **no nuclear data**. One of these:

```bash
# with OpenMC: all three stages (Linux, macOS; Windows needs WSL)
conda create -n openmc -c conda-forge openmc
export OPENMC_PYTHON=$(conda run -n openmc which python)

# without OpenMC: FreeCAD's own Python; the third stage is skipped (macOS)
export OPENMC_PYTHON="$(ls -dt /Applications/FreeCAD*.app | head -1)/Contents/Resources/bin/python"
```

Try one file first. All 81 take a quarter of an hour or so on a MacBook Air
without the OpenMC stage; `caffeinate -i ./run_all.sh ...` keeps a Mac awake.

Results go to `openmc_cad_results/<date-time>/` (40 MB for a full run, ignored
by git; delete them when you like). Other settings are listed at the top of
`run_all.sh`.

## Stages

| Stage | Script | Passes when |
|---|---|---|
| 1 export | `run_freecad.py` | every design exports. Also records points and which of FreeCAD's own global solids they are in |
| 2 geometry | `check_geometry.py` | each point is in the right cell: no overlaps, and at most 0.2 % wrong or in a gap (faceting). Meshes have the right volume |
| 3 OpenMC | `check_openmc.py` | OpenMC loads the file, agrees with stage 2 about the cells, loses no particle, and G4 materials match `openmc.Material` |

`openmc_xml.py` reads the geometry on its own, without exporter code. Results are
`geometry.md` and `openmc.md`; the exit code is 0 only if everything passed.

To add a design, write a function in `cases.py` that returns the objects to
export, and put it in `CASES`.
