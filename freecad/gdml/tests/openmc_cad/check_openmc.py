"""Stage 3: let OpenMC judge the exported files.

    python check_openmc.py <directory> [--particles 20000]

Needs OpenMC's Python package and program; no nuclear data:

load       OpenMC reads the file (in plotting mode, which skips the data)
points     openmc.lib.find_cell agrees with openmc_xml.py, the evaluator the
           geometry check relies on
transport  neutrons are followed through the model with made-up one-group
           cross sections.  Any lost particle is a failure: it means two
           cells overlap or leave a gap.
materials  the G4_* compositions agree with openmc.Material's own arithmetic

Writes openmc.md; exit code 1 if anything failed.
"""

import argparse
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

import numpy as np
from openmc_xml import Geometry

HERE = os.path.dirname(os.path.abspath(__file__))


def points(path):
    """Run in a process of its own: openmc.lib can exit on a bad file."""
    import openmc.lib
    with open(path[:-4] + ".json", encoding="utf-8") as f:
        record = json.load(f)
    pts = np.array(record["points_mm"]) / 10.0
    rng = np.random.default_rng(2)
    if len(pts) > 2000:
        pts = pts[rng.choice(len(pts), 2000, replace=False)]
    cells, _ = Geometry(path).locate(pts)
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        os.symlink(path, "model.xml") if hasattr(os, "symlink") else None
        openmc.lib.init(args=["-p"], output=False)
        differ = 0
        for p, c in zip(pts, cells):
            expected = int(c[-1]["id"]) if c else None
            try:
                got = openmc.lib.find_cell(p)[0].id
            except Exception:
                got = None
            differ += got != expected
        openmc.lib.finalize()
    print(f"RESULT {len(pts)} {differ}")


def oneGroupLibrary(path):
    import h5py
    with h5py.File(path, "w") as f:
        f.attrs["filetype"] = np.bytes_("mgxs")
        f.attrs["version"] = np.array([1, 0])
        f.attrs["energy_groups"] = 1
        f.attrs["delayed_groups"] = 0
        f.attrs["group structure"] = np.array([0.0, 20.0e6])
        g = f.create_group("anything")
        g.attrs["atomic_weight_ratio"] = 10.0
        g.attrs["fissionable"] = False
        g.attrs["representation"] = np.bytes_("isotropic")
        g.attrs["scatter_format"] = np.bytes_("legendre")
        g.attrs["scatter_shape"] = np.bytes_("[G][G'][Order]")
        g.attrs["order"] = 0
        g.create_group("kTs").create_dataset("294K", data=0.0253)
        t = g.create_group("294K")
        # 2 cm mean free path: straight tracks across many surfaces
        t.create_dataset("total", data=np.array([0.5]))
        t.create_dataset("absorption", data=np.array([0.05]))
        s = t.create_group("scatter_data")
        s.create_dataset("g_min", data=np.array([1]))
        s.create_dataset("g_max", data=np.array([1]))
        s.create_dataset("scatter_matrix", data=np.array([0.45]))


def transport(path, particles, seconds=300):
    """(lost particles, problem)"""
    root = ET.parse(path).getroot()
    for m in root.iter("material"):
        for n in m.findall("nuclide"):
            m.remove(n)
        m.attrib.pop("temperature", None)
        d = m.find("density")
        d.attrib = {"units": "macro", "value": "1.0"}
        ET.SubElement(m, "macroscopic", name="anything")
    settings = root.find("settings")
    ET.SubElement(settings, "energy_mode").text = "multi-group"
    settings.find("particles").text = str(particles // 5)
    settings.find("batches").text = "5"
    ET.SubElement(settings, "max_lost_particles").text = str(10 * particles)
    ET.SubElement(settings, "rel_max_lost_particles").text = "0.99"
    with tempfile.TemporaryDirectory() as tmp:
        oneGroupLibrary(os.path.join(tmp, "mgxs.h5"))
        materials = root.find("materials")
        ET.SubElement(materials, "cross_sections").text = "mgxs.h5"
        ET.ElementTree(root).write(os.path.join(tmp, "model.xml"))
        env = dict(os.environ, OPENMC_MG_CROSS_SECTIONS=os.path.join(
            tmp, "mgxs.h5"))
        exe = os.path.join(os.path.dirname(sys.executable), "openmc")
        r = subprocess.run([exe if os.path.exists(exe) else "openmc"],
                           cwd=tmp, env=env, capture_output=True, text=True,
                           timeout=seconds)
    text = r.stdout + r.stderr
    lost = len(re.findall(r"(?i)WARNING:.*(?:could not be located|"
                          r"no intersections? found|could not find the cell|"
                          r"undefined|infinite)", text))
    if r.returncode:
        tail = [l for l in text.splitlines() if l.strip()][-3:]
        return lost, "OpenMC stopped: " + " ".join(tail)[:200]
    return lost, ""


def materials():
    """Largest relative difference between our atom fractions and
    openmc.Material's, over every G4_* material."""
    import importlib.util
    import openmc
    folder = os.path.join(HERE, "..", "..", "openmc")
    spec = importlib.util.spec_from_file_location(
        "gdml_openmc_materials", os.path.join(folder, "materials.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    library = module.Library()
    source = os.path.join(folder, "..", "Resources", "Geant4Materials.xml")
    natural = {re.match(r"[A-Z][a-z]?", k).group(0)
               for k in openmc.data.NATURAL_ABUNDANCE}
    worst, who, n, bad = 0.0, "", 0, []
    for m in ET.parse(source).iter("material"):
        name = m.get("name")
        parts = m.findall("fraction") + m.findall("composite")
        parts = [(p.tag, p.get("ref")[:-8], float(p.get("n"))) for p in parts
                 if p.get("ref", "").endswith("_element")]
        if not parts or any(symbol not in natural for _, symbol, _ in parts):
            continue                     # e.g. Pu: no natural isotopes
        ref = openmc.Material()
        for tag, symbol, amount in parts:
            ref.add_element(symbol, amount,
                            "wo" if tag == "fraction" else "ao")
        ref.set_density("g/cm3", 1.0)
        try:
            ours = library.material(name)
        except module.MaterialError as e:
            bad.append(f"{name}: {e}")
            continue
        if ours is None:
            continue
        n += 1
        theirs = {}
        for nuclide, a in ref.get_nuclide_atom_densities().items():
            z = re.match(r"[A-Z][a-z]?", nuclide).group(0)
            theirs[z] = theirs.get(z, 0.0) + a
        mine = {}
        for nuclide, a in ours.nuclides.items():
            z = re.match(r"[A-Z][a-z]?", nuclide).group(0)
            mine[z] = mine.get(z, 0.0) + a
        total = sum(theirs.values())
        d = max(abs(mine.get(z, 0) - a / total) / (a / total)
                for z, a in theirs.items())
        if d > worst:
            worst, who = d, name
        if d > 0.005:
            bad.append(f"{name}: {100 * d:.1f} %")
    return n, worst, who, bad


def main():
    p = argparse.ArgumentParser()
    p.add_argument("directory")
    p.add_argument("--particles", type=int, default=20000)
    p.add_argument("--points", help=argparse.SUPPRESS)
    a = p.parse_args()
    if a.points:
        points(os.path.abspath(a.points))
        return 0
    failed = []
    lines = ["| design | points | differ | particles | lost | s | |",
             "|---|---|---|---|---|---|---|"]
    for path in sorted(glob.glob(os.path.join(a.directory, "*.json"))):
        name = os.path.basename(path)[:-5]
        xml = os.path.abspath(path[:-5] + ".xml")
        with open(path, encoding="utf-8") as f:
            record = json.load(f)
        if "points_mm" not in record or not os.path.isfile(xml):
            continue
        try:
            r = subprocess.run([sys.executable, os.path.abspath(__file__),
                                a.directory, "--points", xml],
                               capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired:
            r = subprocess.CompletedProcess([], 1, "", "took over 600 s")
        found = re.search(r"RESULT (\d+) (\d+)", r.stdout)
        if not found:
            tail = [l for l in (r.stdout + r.stderr).splitlines()
                    if l.strip()][-2:]
            lines.append(f"| {name} | | | | | | **does not load** "
                         f"{' '.join(tail)[:200]} |")
            failed.append(name)
            continue
        n, differ = map(int, found.groups())
        start = time.time()
        particles, note = a.particles, ""
        try:
            lost, problem = transport(xml, particles)
        except subprocess.TimeoutExpired:
            particles, note = max(100, particles // 200), "slow in OpenMC"
            try:
                lost, problem = transport(xml, particles)
            except subprocess.TimeoutExpired:
                lost, problem = 0, "too slow"
        seconds = time.time() - start
        ok = differ == 0 and lost == 0 and not problem
        if not ok:
            failed.append(name)
        lines.append(f"| {name} | {n} | {differ} | {particles} | {lost} | "
                     f"{seconds:.0f} | "
                     f"{'OK ' + note if ok else '**FAIL** ' + problem} |")
        print(lines[-1], flush=True)
    n, worst, who, bad = materials()
    material = (f"Materials: {n} G4_* compositions against openmc.Material, "
                f"largest difference {100 * worst:.2f} % ({who})")
    if bad:
        failed.append("materials")
        material += "; **FAIL**: " + ", ".join(bad[:10])
    count = len(lines) - 2
    text = "# OpenMC (CAD) export: OpenMC's verdict\n\n" \
        f"{count - len([f for f in failed if f != 'materials'])} of {count} " \
        f"passed\n\n{material}\n\n" + "\n".join(lines) + "\n"
    with open(os.path.join(a.directory, "openmc.md"), "w",
              encoding="utf-8") as f:
        f.write(text)
    print(text)
    return 1 if failed or not count else 0


if __name__ == "__main__":
    sys.exit(main())
