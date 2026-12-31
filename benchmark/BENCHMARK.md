# GDML Tessellation Benchmark

## Summary: the Gmsh Min experiment

**The idea (2022):** Geant4 would run faster with fewer facets, so Gmsh Min
Tessellate joined pairs of triangles into quads: 6 quads for a cube, not 12
triangles.

**The result:** it does not help. Use triangles.

- **Slower (June 2026, below):** 4 to 58 times slower than triangles, with up
  to 43 % fewer facets.
- **Wrong (December 2026):** a quad has to be flat to 1e-11 mm or Geant4
  refuses it. Quads of a turned object were not, because of rounding, and
  Geant4 then got the solid wrong. A turned cube came out 58 % too small.

**What was done:** Gmsh Min and Gmsh Min Quad were greyed out in 2.2.22 and
dropped from the menu and the toolbar in 2.2.23. Objects made with them still open, and every quad of a Gmsh
tessellation is now exported as two triangles, so exporting an old document
again gives a right GDML file. GDML files exported before that still hold the
quads: export them again.

See [December 2026](#december-2026-why-and-what-else-was-wrong) for the details.

---

## The benchmark (June 2026)

Performance comparison of four GDML tessellation strategies, simulated in GEANT4
with a 1 MeV gamma beam. Two geometries are tested: a complex real-world STEP geometry
(1485 tubs) and a synthetic geometry designed to favour quads (plate + cylinders).

---

## Geometry 1 — 1485 Tubs (complex STEP geometry)

Two STEP files (`1485 Top Tub.STEP`, `1485 Bottom Tub.STEP`) tessellated four ways and
exported as GDML tessellated solids. All Gmsh variants use:

- `CharacteristicLengthMax = maxCord / 10` (≈ 48.7 mm for these parts)
- `CharacteristicLengthFromCurvature = 10` elements per 2π
- `CharacteristicLengthMin = 1.0 mm`
- Post-mesh edge-collapse repair to remove CAD seam artifacts < 0.1 mm

| Variant | Tri | Quad | Total facets | File (MB) | Wall (s) | Steps/evt | ms/evt |
|---|---:|---:|---:|---:|---:|---:|---:|
| FreeCAD default (tri) | 88 018 | 0 | 88 018 | 13.7 | 0.415 | 79.4 | 0.415 |
| Gmsh full | 88 018 | 0 | 88 018 | 13.7 | 0.418 | 79.4 | 0.418 |
| Gmsh Min (quads→tri) | 45 992 | 20 970 | 66 962 | 11.9 | 24.247 | 94.9 | 24.247 |
| Gmsh Min Keep Quads | 13 518 | 37 158 | 50 676 | 10.5 | 13.750 | 64.4 | 13.750 |

GEANT4 11.3.2 · FTFP\_BERT physics · 1 MeV gamma · 1 000 events · Apple M-series (macOS)

---

## Geometry 2 — Rect/Cyl (synthetic, designed to favour quads)

Nine logical volumes created directly in Gmsh OCC (no STEP files): a rectangular plate,
four full cylinders, two half-cylinders (180°), and two quarter-cylinders (90°). These
shapes were chosen because their faces are either flat or regularly curved — exactly the
case where quads should be most efficient.

| Variant | Tri | Quad | Total facets | File (MB) | Wall (s) | Steps/evt | ms/evt |
|---|---:|---:|---:|---:|---:|---:|---:|
| FreeCAD default (tri) | 5 452 | 0 | 5 452 | 0.8 | 0.023 | 9.5 | 0.023 |
| Gmsh full (tri) | 5 452 | 0 | 5 452 | 0.8 | 0.023 | 9.5 | 0.023 |
| Gmsh Min (quads→tri) | 3 056 | 1 198 | 4 254 | 0.7 | 0.099 | 9.5 | 0.099 |
| Gmsh Min Keep Quads | 784 | 2 334 | 3 118 | 0.6 | 0.112 | 12.1 | 0.112 |

GEANT4 11.3.2 · FTFP\_BERT physics · 1 MeV gamma · 1 000 events · Apple M-series (macOS)

---

## Why are quad variants slower in GEANT4?

### Theory vs reality

One might expect quads to be faster for flat rectangular faces and regularly curved
cylinders: fewer total facets, tighter bounding boxes in the voxelisation tree, and
guaranteed planarity. The rect/cyl benchmark was designed specifically to test this.

In practice, **quads are slower in every case**, even with 43% fewer total facets
(3 118 quads-dominant vs 5 452 triangles, yet 4.9× slower).

### Why the theory fails

*(As written in June 2026. The cause of most of the slowness was found in
December: see the next section.)*

**GEANT4 converts quads to triangles internally anyway.**
`G4QuadrangularFacet` splits each quad into two triangles for the actual ray–surface
intersection test. So the navigation cost is proportional to triangle count regardless —
the facet-count reduction gives no benefit, and the quad bookkeeping is pure overhead.

**Voxelisation bounding boxes are larger per quad.**
`G4TessellatedSolid` builds an internal bounding-box tree over facets. A quad's bounding
box encloses the same space as *both* its constituent triangles combined, so more candidates
pass the broad-phase filter and reach the expensive exact test. Fewer quads does not mean
fewer voxelisation candidates.

**Navigation instability near quad boundaries.**
The rect/cyl Keep Quads result shows 12.1 steps/event vs 9.5 for triangles — the same
geometry, but GEANT4 takes more navigation steps per track. Adjacent quads sharing a vertex
can produce subtly inconsistent surface normals at the shared edge, causing the navigator to
take extra steps to resolve boundary crossings. This effect adds up over 1 000 events.

### Conclusion

For GEANT4 `G4TessellatedSolid`, **all-triangle meshes are universally faster** regardless
of geometry type. The FreeCAD default triangle mesh is the recommended choice. Gmsh Min and
Gmsh Min Keep Quads produce smaller GDML files but impose a significant navigation penalty.

---

## December 2026: why, and what else was wrong

### Geant4 bug: the size of a quad

Splitting quads inside Geant4 does not explain a factor of 58. Most of it comes
from `G4QuadrangularFacet::Extent()`, which starts its maximum at 0 in place of
the first corner. For a facet on the negative side of the solid's origin it
returns 0, so the facet is taken to reach the origin and is listed in far too
many voxels. `G4TriangularFacet` does it right. The results are right, only slow.

`quad_extent.cc` in this folder shows it. The same torus, Geant4 11.5.0, Linux:

| | Facets | `DistanceToIn(p,v)` |
|---|---:|---:|
| Quads | 1152 | 25 us |
| Triangles | 2304 | 0.7 us |

With that line corrected in a test program, quads take about as long as
triangles. The line is the same in every version looked at, from 10.0 to 11.5.0
(the benchmark used 11.3.2).

Whole runs, Geant4 11.5.0, one thread, CPU seconds:

| Shape | Facets, with quads / triangles | 400 000 geantinos | 4000 e-, 2 MeV |
|---|---|---|---|
| Cube | 6 / 12 | 0.72 / 0.76 | 0.28 / 0.33 |
| Cylinder | 67 / 124 | 1.72 / 1.71 | 0.64 / 0.72 |
| Block with hole | 76 / 112 | 1.25 / 1.27 | 0.50 / 0.52 |
| Filleted box | 494 / 572 | 2.25 / 2.35 | 0.98 / 1.06 |
| Torus | 2464 / 4928 | **17.6 / 5.7** | 1.70 / 1.95 |

So even without the bug quads would gain little: at most about 15 % here.

### Quads that are not flat

Gmsh Min passed the shape to Gmsh through a FreeCAD mesh and an STL file, which
both hold single precision numbers. After that the four corners of a turned
face are no longer in one plane: up to 1e-4 mm off. Gmsh's recombine is not to
blame; it moves no points. Spheres and fillets have quads that really are not
flat, whatever the precision.

Volume in Geant4 compared with the exact one, turned objects:

| Shape | Gmsh Min, quads | Gmsh Min Quad, quads | Both, as triangles |
|---|---:|---:|---:|
| Cube | -57.8 % | no result | 0 |
| Block with hole | -0.5 % | -91.3 % | +0.1 % |
| Cylinder | -52.8 % | no result | -3.0 % |
| Filleted box | -39.2 % | -92.8 % | -0.1 % |
| Torus | -49.9 % | no result | -0.8 % |
| Cut sphere | -5.2 % | -98.5 % | -1.2 % |

(What is left in the last column is the tessellation itself, at 0.1 mm and
30 degrees.) Refused quads are probably also why the steps per event differ in
the benchmark above.

### If Geant4 is fixed

Quads would then cost nothing, but gain little. To make them safe, give Gmsh
the points in double precision, one surface per face
(`face.tessellate()` and `gmsh.model.mesh.addNodes()`, not an STL file), and
split the quads that are not flat to 1e-11 mm.

---

## Reproduction

### Prerequisites

- GEANT4 ≥ 11.2 installed with GDML support, e.g. `~/geant4-v11.3.2-install`
- Qt5: `brew install qt@5`
- Xerces-C: `brew install xerces-c`
- Python ≥ 3.10 with gmsh and numpy: `pip install gmsh numpy`

### Geometry 1 — 1485 Tubs

Requires the two STEP files in `STEP_DIR` (default: `~/github/CAD_Files_Git/GDML/1485_step/`).

```bash
cd benchmark
python3 gen_all_gdml.py        # generates GDML + mesh_stats.json
./build_and_run.sh             # builds gdml_bench, runs all 4 variants
# results → benchmark/results.txt
```

### Geometry 2 — Rect/Cyl

No STEP files needed — geometry is created in Gmsh OCC.

```bash
cd benchmark
python3 gen_rect_cyl_gdml.py   # generates GDML + rc_mesh_stats.json
./run_rect_cyl_bench.sh        # runs all 4 variants (requires gdml_bench built above)
# results → benchmark/rc_results.txt
```

### The Extent() bug

```bash
g++ quad_extent.cc $(geant4-config --cflags --libs) -o quad_extent && ./quad_extent
```

### Adjusting parameters

Edit the top of `build_and_run.sh` or `run_rect_cyl_bench.sh`:

```bash
N_EVENTS=1000     # simulated events (plus 1 warm-up)
PARTICLE="gamma"  # gamma | geantino | e-
ENERGY_MEV=1      # kinetic energy in MeV
```

---

## Mesh repair

The 1485 STEP files contain short CAD edges (~0.0002 mm) at surface seams. Gmsh must place
mesh nodes at every CAD vertex regardless of `CharacteristicLengthMin`, producing tiny
near-degenerate triangles that GEANT4 rejects.

The preferred fix is `gmsh.model.occ.healShapes(fixSmallEdges=True, tolerance=0.1)` before
`synchronize()`, but this corrupts surface 58 of the BottomTub geometry on these particular
STEP files. The fallback `_repair_mesh()` in `gen_all_gdml.py` performs a single-pass
edge-collapse: all edges shorter than 0.1 mm are sorted by length and collapsed shortest-first
to their midpoints using a union-find structure. Neighbour facets are automatically remapped
to the new midpoint vertex so the mesh remains closed with no holes.
