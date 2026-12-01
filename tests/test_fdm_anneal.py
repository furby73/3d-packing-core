"""Check exported bed-resting transforms, clearances and plate assignments."""

import itertools
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import trimesh

SCRIPT = Path(__file__).resolve().parents[1] / "tools/fdm_anneal.py"


class PrintBedAnnealing(unittest.TestCase):
    def test_fixed_up_axis(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            trimesh.creation.box(extents=(2, 8, 3)).export(root / "blade.stl")
            recipe = [{"name": "blade", "path": "blade.stl", "up_axes": [[0, 2, 0]]}]
            (root / "recipe.json").write_text(json.dumps(recipe))
            args = [
                sys.executable,
                str(SCRIPT),
                "recipe.json",
                "--plate",
                "4",
                "4",
                "8",
                "--seconds",
                ".02",
                "--output",
                "result.json",
            ]
            subprocess.run(args, cwd=root, check=True, capture_output=True)
            result = json.loads((root / "result.json").read_text())
            matrix = np.array(result["best"]["placements"][0]["matrix"])
            np.testing.assert_allclose(matrix[2, :3], [0, 1, 0])
            recipe[0]["up_axes"] = [[0, 0, 1]]
            (root / "recipe.json").write_text(json.dumps(recipe))
            failed = subprocess.run(
                args, cwd=root, capture_output=True, text=True, check=False
            )
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("No candidate orientation fits", failed.stderr)

    def test_plate_count_and_clearance(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            mesh = trimesh.creation.box(extents=(5, 5, 5))
            mesh.apply_translation((42, 23, -12))
            mesh.export(root / "cube.stl")
            (root / "recipe.json").write_text(
                json.dumps(
                    [{"name": "cube", "path": "cube.stl", "unit_mm": 2, "copies": 3}]
                )
            )
            for width, expected_count in ((32, 1), (25, 2), (10, 3)):
                with self.subTest(width=width):
                    args = [
                        sys.executable,
                        str(SCRIPT),
                        "recipe.json",
                        "--plate",
                        str(width),
                        "10",
                        "10",
                        "--gap",
                        "1",
                        "--seconds",
                        ".02",
                        "--output",
                        "result.json",
                    ]
                    subprocess.run(args, cwd=root, check=True, capture_output=True)
                    run = json.loads((root / "result.json").read_text())
                    layout = run["best"]
                    self.assertEqual(len(layout["plates"]), expected_count)
                    self.assertGreaterEqual(run["search_seconds"], 0.02)
                    self.assertGreater(run["iterations"], 0)
                    self.assertEqual(
                        {p["name"] for p in layout["placements"]},
                        {"cube-1", "cube-2", "cube-3"},
                    )
                    boxes = []
                    for p in layout["placements"]:
                        m = np.array(p["matrix"])
                        np.testing.assert_allclose(
                            m[:3, :3] @ m[:3, :3].T, np.eye(3), atol=1e-8
                        )
                        self.assertAlmostEqual(np.linalg.det(m[:3, :3]), 1)
                        xyz = trimesh.transform_points(mesh.vertices * 2, m)
                        lo, hi = xyz.min(axis=0), xyz.max(axis=0)
                        self.assertAlmostEqual(lo[2], 0)
                        self.assertTrue(
                            np.all(lo >= -1e-7)
                            and np.all(hi <= [width + 1e-7, 10.0000001, 10.0000001])
                        )
                        boxes.append((p["bin"], lo, hi))
                    for (a, al, ah), (b, bl, bh) in itertools.combinations(boxes, 2):
                        if a == b:
                            self.assertGreaterEqual(
                                max((bl - ah)[:2].max(), (al - bh)[:2].max()), 1 - 1e-7
                            )


if __name__ == "__main__":
    unittest.main()
