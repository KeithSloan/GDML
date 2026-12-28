# Tests for the OpenMC CAD exporter

```bash
cd freecad/gdml/tests/openmc_cad
./run_all.sh                                          # designs in cases.py
./run_all.sh ~/Workbenches/FreeCAD_GDML_Test_Collection/FC_test_files
./run_all.sh part.step "another part.stp"             # STEP files work too
```

On macOS the newest FreeCAD in /Applications is used; set `FREECADCMD` for
another. The OpenMC stage needs OpenMC, but **no nuclear data**:

```bash
conda create -n openmc -c conda-forge openmc
OPENMC_PYTHON=$(conda run -n openmc which python) ./run_all.sh
```

Other settings are listed at the top of `run_all.sh`.

| Stage | Script | Passes when |
|---|---|---|
| 1 export | `run_freecad.py` | every design exports. Also records points and which of FreeCAD's own global solids they are in |
| 2 geometry | `check_geometry.py` | each point is in the right cell: no overlaps, and at most 0.2 % wrong or in a gap (faceting). Meshes have the right volume |
| 3 OpenMC | `check_openmc.py` | OpenMC loads the file, agrees with stage 2 about the cells, loses no particle, and G4 materials match `openmc.Material` |

`openmc_xml.py` reads the geometry on its own, without exporter code. Results are
`geometry.md` and `openmc.md`; the exit code is 0 only if everything passed.

To add a design, write a function in `cases.py` that returns the objects to
export, and put it in `CASES`.
