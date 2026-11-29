import json
import os
from functools import lru_cache
from pathlib import Path

import numpy as np


@lru_cache(maxsize=None)
def obj_mesh(path):
    vertices, faces = [], []
    with open(path) as f:
        for line in f:
            if line.startswith("v "):
                vertices.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("f "):
                idx = [int(tok.split("/")[0]) for tok in line.split()[1:]]
                for k in range(1, len(idx) - 1):
                    faces.append([idx[0] - 1, idx[k] - 1, idx[k + 1] - 1])
    return np.asarray(vertices, dtype=np.float64), np.asarray(faces, dtype=np.int64)


def mesh_volume(path):
    v, f = obj_mesh(path)
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    return abs(float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum()) / 6.0)


def load_instance(instance_path, data_root):
    data = json.loads(Path(instance_path).read_text())
    items = []
    for t in data["item-types"]:
        items += [str(Path(data_root) / t["path"])] * int(t["demand"])
    return data, items


def transformed_bounds(items, matrices):
    lo = np.full(3, np.inf)
    hi = np.full(3, -np.inf)
    for path, m in zip(items, matrices):
        v, _ = obj_mesh(path)
        w = v @ m[:, :3].T + m[:, 3]
        lo = np.minimum(lo, w.min(axis=0))
        hi = np.maximum(hi, w.max(axis=0))
    return lo, hi


def manifest_matrices(manifest):
    placements = sorted(manifest["placements"], key=lambda p: p["input_index"])
    return [p["input"] for p in placements], [np.array(p["matrix"], dtype=np.float64).reshape(3, 4) for p in placements]


def write_json(path, data):
    tmp = str(path) + ".tmp"
    with open(tmp, "w", newline="\n") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)
