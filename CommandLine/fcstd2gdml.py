"""Export the world volume of a saved FreeCAD document to GDML, without the GUI.

With freecadcmd (FreeCAD's command-line program) give the files in
environment variables - freecadcmd tries to open any file named on its own
command line:

    GDML_IN=/path/design.FCStd GDML_OUT=/path/design.gdml \
        freecadcmd /path/to/GDML/CommandLine/fcstd2gdml.py

    optional:  GDML_WORLD=<label or name of the world App::Part>
               (default: the document's only root App::Part)
               GDML_NO_VIEWDATA=1  ignore the colours and mesh deviation
               saved in the file (no colours, Part's default deviation)
               GDML_REPO=/path/to/GDML  use this checkout instead of the
               installed workbench

    macOS:  /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd
    Linux:  freecadcmd (or FreeCADCmd);  Windows: bin\\FreeCADCmd.exe

With a Python that can import FreeCAD, arguments also work:

    python fcstd2gdml.py design.FCStd design.gdml [world]

The output may end in .gdml, .GDML (directory of per-section files) or .xml.
A log is written next to a .gdml file (<name>.gdml.log).  Exit status 0 when
the file was written, 1 otherwise.
"""

import os
import sys
import traceback


def _arguments():
    inPath = os.environ.get("GDML_IN")
    outPath = os.environ.get("GDML_OUT")
    world = os.environ.get("GDML_WORLD") or None
    if not (inPath and outPath):
        args = [a for a in sys.argv[1:] if not a.endswith(".py")]
        if "--pass" in sys.argv:
            args = sys.argv[sys.argv.index("--pass") + 1:]
        if len(args) >= 2:
            inPath, outPath = args[0], args[1]
            if len(args) >= 3:
                world = args[2]
    return inPath, outPath, world


def main():
    inPath, outPath, world = _arguments()
    if not (inPath and outPath):
        print(__doc__)
        return 1

    repo = os.environ.get("GDML_REPO")
    if repo:
        sys.path.insert(0, os.path.join(repo, "freecad"))
    import FreeCAD  # noqa: F401  (FreeCAD must load before the workbench)
    import freecad
    if repo:
        path = os.path.join(repo, "freecad")
        try:
            freecad.__path__.insert(0, path)   # prefer the checkout
        except AttributeError:                 # namespace package path
            freecad.__path__.append(path)
    from freecad.gdml.exportGDML import exportDocument

    viewData = os.environ.get("GDML_NO_VIEWDATA", "") in ("", "0")
    try:
        written = exportDocument(inPath, outPath, world=world, viewData=viewData)
    except Exception as e:
        traceback.print_exc()
        print(f"fcstd2gdml: FAILED - {e}", flush=True)
        return 1
    print(f"fcstd2gdml: wrote {written}", flush=True)
    return 0


status = main()
if status:
    sys.exit(status)
