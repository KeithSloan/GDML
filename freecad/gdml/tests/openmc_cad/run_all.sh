#!/usr/bin/env bash
# Test the OpenMC CAD exporter: FreeCAD export -> geometry check -> OpenMC.
#
#   ./run_all.sh                      the designs in cases.py
#   ./run_all.sh DIR_OR_FILE ...      .FCStd and STEP files, e.g. FC_test_files
#                                     of FreeCAD_GDML_Test_Collection
#
# Environment:
#   FREECADCMD      default: newest /Applications/FreeCAD*.app, else freecadcmd
#   OPENMC_PYTHON   Python that can "import openmc"; without one the OpenMC
#                   stage is skipped (conda create -n openmc -c conda-forge
#                   openmc).  Default: python3
#   OMC_OUT         results (default ./openmc_cad_results/<date-time>)
#   OMC_ONLY        only these designs, comma separated, wildcards allowed
#   OMC_TIMEOUT     seconds per design (600)
#   OMC_PARTICLES   particles per design (20000)
#
# Each design gets a FreeCAD of its own, so one crash costs one design.
# Exit code 0 only if every stage passed.
set -u
here=$(cd "$(dirname "$0")" && pwd)
export OMC_HERE=$here

if [ -z "${FREECADCMD:-}" ]; then
    app=$(ls -dt /Applications/FreeCAD*.app 2>/dev/null | head -1)
    if [ -n "$app" ]; then
        FREECADCMD=$app/Contents/Resources/bin/freecadcmd
    else
        FREECADCMD=$(command -v freecadcmd || command -v FreeCADCmd || true)
    fi
fi
[ -x "$FREECADCMD" ] || { echo "set FREECADCMD to freecadcmd"; exit 2; }
py=${OPENMC_PYTHON:-python3}
out=${OMC_OUT:-openmc_cad_results/$(date +%Y%m%d-%H%M%S)}
mkdir -p "$out"
out=$(cd "$out" && pwd)
export OMC_OUT=$out
only=${OMC_ONLY:-}
echo "FreeCAD  $FREECADCMD"
echo "results  $out"

# macOS has no timeout(1)
limited() {
    perl -e 'alarm shift; exec @ARGV' "${OMC_TIMEOUT:-600}" "$@"
}

one() {     # name, file (empty for cases.py)
    [ -n "$only" ] && ! python3 - "$1" "$only" <<'PY' && return
import fnmatch, sys
sys.exit(not any(fnmatch.fnmatch(sys.argv[1], x.strip())
                 for x in sys.argv[2].split(",")))
PY
    rm -f "$out/$1.json" "$out/$1.xml"
    OMC_ONLY=$1 OMC_FILES=$2 limited "$FREECADCMD" "$here/run_freecad.py" \
        > "$out/$1.freecad.log" 2>&1
    if [ ! -f "$out/$1.json" ]; then
        printf '{"name": "%s", "error": "FreeCAD crashed or ran out of time"}' \
            "$1" > "$out/$1.json"
    fi
    grep "^OPENMC_CAD " "$out/$1.freecad.log" || echo "OPENMC_CAD $1: no result"
}

if [ $# -eq 0 ]; then
    for name in $(sed -n '/^CASES = \[/,/\]/p' "$here/cases.py" \
                  | sed 's/CASES = \[//; s/[],]/ /g'); do
        one "$name" ""
    done
else
    for arg in "$@"; do
        if [ -d "$arg" ]; then
            find "$arg" -maxdepth 1 \( -name '*.FCStd' -o -iname '*.step' \
                -o -iname '*.stp' \) | sort
        else
            echo "$arg"
        fi
    done > "$out/files.txt"
    while IFS= read -r file; do
        file=$(cd "$(dirname "$file")" && pwd)/$(basename "$file")
        name=$(basename "$file")
        one "${name%.*}" "$file" < /dev/null
    done < "$out/files.txt"
fi

status=0
"$py" "$here/check_geometry.py" "$out" || status=1
if "$py" -c "import openmc, h5py" 2>/dev/null; then
    "$py" "$here/check_openmc.py" "$out" \
        --particles "${OMC_PARTICLES:-20000}" || status=1
else
    echo "OpenMC stage skipped: $py cannot import openmc (set OPENMC_PYTHON)"
fi
echo "Reports: $out/geometry.md, $out/openmc.md"
exit $status
