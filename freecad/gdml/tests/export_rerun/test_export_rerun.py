"""Repeated GDML exports, and exports without the GUI, using a real FreeCAD.

    FREECAD_EXECUTABLE=/path/to/freecadcmd python -m unittest \
        freecad/gdml/tests/export_rerun/test_export_rerun.py
"""

import os
import subprocess
import unittest
from pathlib import Path


class ExportRerunTest(unittest.TestCase):
    def run_driver(self, viewdata):
        repository_root = Path(__file__).resolve().parents[4]
        driver = Path(__file__).resolve().parent / "freecad_driver.py"
        executable = os.environ.get("FREECAD_EXECUTABLE")
        self.assertTrue(executable, "FREECAD_EXECUTABLE must point to freecadcmd")

        environment = os.environ.copy()
        environment["GDML_REPOSITORY_ROOT"] = str(repository_root)
        environment["GDML_TEST_VIEWDATA"] = "1" if viewdata else "0"
        result = subprocess.run(
            [executable, str(driver)],
            cwd=repository_root,
            env=environment,
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        message = f"stdout:\n{result.stdout}\n\nstderr:\n{result.stderr}"
        self.assertEqual(result.returncode, 0, msg=message)
        self.assertIn("GDML_EXPORT_RERUN=COMPLETE", result.stdout, msg=message)

    def test_without_view_providers(self):
        self.run_driver(viewdata=False)

    def test_with_view_data(self):
        self.run_driver(viewdata=True)


if __name__ == "__main__":
    unittest.main()
