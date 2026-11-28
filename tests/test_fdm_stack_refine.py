"""Regression checks for stacked support columns and source-solid clearance."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from fdm_stack_refine import load_solids, search, support_cells


class StackSupport(unittest.TestCase):
    def test_columns_stop_at_lower_model_and_share_support(self):
        # A model at level two supports the one at five. Adjacent empty
        # columns, as well as occupied cells themselves, consume no support.
        occupied = np.array([[0b100100, 0b001000, 0]], dtype="u8")
        needs = np.array([[0b100100, 0b001000, 0]], dtype="u8")
        self.assertEqual(support_cells(occupied, needs), 7)

    def test_relocates_elevated_cube_in_a_fixed_box(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            trimesh.creation.box((4, 4, 4)).export(root / "tile.stl")
            recipe = root / "recipe.json"
            recipe.write_text(json.dumps([{"name": "tile", "path": "tile.stl"}]))
            mat = np.eye(4)
            mat[:3, 3] = [5, 5, 11]
            start = {"placements": [{"name": "tile", "matrix": mat.tolist()}]}
            size = np.array([14.0, 14.0, 16.0])
            solids, mats = load_solids(recipe, start, size, 45)
            saved = []
            search(solids, mats, size, 2, 1, 45, 0.4, 7, saved.append)
            self.assertLess(
                saved[-1]["support_proxy_mm3"], saved[0]["support_proxy_mm3"]
            )
            self.assertEqual(saved[-1]["support_proxy_mm3"], 0)
            saved.clear()
            search(solids, mats, size, 2, 1, 45, 0, 7, saved.append, ["tile"])
            self.assertEqual(saved[-1]["support_proxy_mm3"], 0)
            self.assertGreater(saved[-1]["initial_proxy_mm3"], 0)

    def test_rejects_cube_nested_inside_another_source_solid(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            rows = []
            poses = []
            for name, width in [("outer", 12), ("inner", 2)]:
                trimesh.creation.box([width] * 3).export(root / (name + ".stl"))
                rows.append({"name": name, "path": name + ".stl"})
                mat = np.eye(4)
                mat[:3, 3] = [7, 7, 7]
                poses.append({"name": name, "matrix": mat.tolist()})
            recipe = root / "recipe.json"
            recipe.write_text(json.dumps(rows))
            size = np.array([16.0, 16.0, 16.0])
            solids, mats = load_solids(recipe, {"placements": poses}, size, 45)
            with self.assertRaisesRegex(ValueError, "clearance"):
                search(solids, mats, size, 2, 1, 45, 0.01, 1, lambda _: None)


if __name__ == "__main__":
    unittest.main()
