"""Bed-resting FDM packing with simulated annealing. All input units are mm.

Input JSON: [{"name": "part", "path": "part.stl", "copies": 1, "unit_mm": 1}].
Recipe paths are relative to the JSON file. unit_mm converts source units to mm.
Outputs rigid matrices acting on already unit-converted vertices, in plate-local mm.
"""

import argparse
import json
import math
import random
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import trimesh
from scipy.spatial import ConvexHull
from scipy.spatial.transform import Rotation


@dataclass
class Pose:
    matrix: np.ndarray
    size: np.ndarray
    support: float
    contact: float


def orientations(mesh, plate, layer, threshold, yaw_step, up_axes=None):
    vertices = np.asarray(mesh.vertices)
    hull = vertices[ConvexHull(vertices).vertices]
    tri = mesh.triangles
    area = mesh.area_faces
    normal = mesh.face_normals
    centers = tri.mean(axis=1)
    if up_axes is not None:
        axes = np.asarray(up_axes, dtype=float)
        if (
            axes.ndim != 2
            or axes.shape[0] == 0
            or axes.shape[1] != 3
            or not np.isfinite(axes).all()
        ):
            raise ValueError("up_axes must contain finite 3D vectors")
        lengths = np.linalg.norm(axes, axis=1, keepdims=True)
        if np.any(lengths == 0):
            raise ValueError("up_axes contains a zero direction")
        directions = -axes / lengths
    else:
        # In addition to six cardinal directions, use normals of large planar faces.
        # Group by direction to recognize a tessellated flat base. Opposite normals
        # are distinct. Derive rotations from true triangle normals in each group.
        _, inv = np.unique(np.round(normal, 2), axis=0, return_inverse=True)
        weights = np.bincount(inv, weights=area)
        directions = [
            np.array(v, dtype=float)
            for v in (
                (0, 0, -1),
                (0, 0, 1),
                (0, -1, 0),
                (0, 1, 0),
                (-1, 0, 0),
                (1, 0, 0),
            )
        ]
        for idx in np.argsort(weights)[::-1][:18]:
            fac = np.flatnonzero(inv == idx)
            vec = normal[fac[area[fac].argmax()]]
            if np.linalg.norm(vec) > 0.99 and all(vec @ d < 0.998 for d in directions):
                directions.append(vec)
    poses = []
    for down in directions:
        z = -down
        ref = np.eye(3)[np.argmin(abs(z))]
        x = ref - z * (z @ ref)
        x /= np.linalg.norm(x)
        basis = np.stack([x, np.cross(z, x), z])
        bottom = (hull @ z).min()
        nz = normal @ z
        vertical = centers @ z - bottom
        projected = area * np.maximum(-nz, 0)
        # Projected downward area times distance to bed is a proxy (mm³). Bridges
        # and self-support require the subsequent slicer comparison.
        support = np.sum(
            projected
            * (nz < -math.cos(math.radians(threshold)))
            * np.maximum(vertical - layer, 0)
        )
        contact = np.sum(projected[(vertical <= layer) & (nz < -0.5)])
        for yaw in range(0, 360, yaw_step):
            r = Rotation.from_euler("z", yaw, degrees=True).as_matrix() @ basis
            xyz = hull @ r.T
            lo = xyz.min(axis=0)
            size = xyz.max(axis=0) - lo
            if np.all(size <= plate + 1e-8):
                m = np.eye(4)
                m[:3, :3] = r
                m[:3, 3] = -lo
                poses.append(Pose(m, size, float(support), float(contact)))
    if not poses:
        raise ValueError("No candidate orientation fits the usable plate")
    return poses


def solve(names, libraries, plate, gap, seconds, seed, support_weight=1.0):
    rng = random.Random(seed)

    # Normalize the two terms against a flat, low-support orientation for each
    # part. A minimum first-layer contact discourages balancing on a single tip.
    def penalty(p):
        return p.support + 800 * max(0, 1 - p.contact / 12) ** 2

    refs = [
        min(range(len(lib)), key=lambda k: (penalty(lib[k]), lib[k].size[2]))
        for lib in libraries
    ]
    support_scale = max(100.0, sum(penalty(lib[k]) for lib, k in zip(libraries, refs)))
    volume_scale = max(
        100.0, sum(np.prod(lib[k].size) for lib, k in zip(libraries, refs))
    )
    initial_order = tuple(
        sorted(
            range(len(names)), key=lambda i: -np.prod(libraries[i][refs[i]].size[:2])
        )
    )

    # Restrict placement to separated XY rectangles. This is conservative for
    # interlocking silhouettes, but preserves a clear gap at every printed layer.
    def layout(order, choices):
        plates = []
        placements = [None] * len(names)
        proxy = 0.0
        for i in order:
            pose = libraries[i][choices[i]]
            w, l, h = pose.size
            proxy += penalty(pose)
            best = None
            for b, rects in enumerate(plates):
                right = max(t[2] for t in rects)
                back = max(t[3] for t in rects)
                top = max(t[4] for t in rects)
                for y in {0.0, *(t[3] + gap for t in rects)}:
                    if y + l > plate[1] + 1e-7:
                        continue
                    for x in {0.0, *(t[2] + gap for t in rects)}:
                        if x + w > plate[0] + 1e-7:
                            continue
                        if any(
                            x < t[2] + gap - 1e-8
                            and x + w + gap > t[0] + 1e-8
                            and y < t[3] + gap - 1e-8
                            and y + l + gap > t[1] + 1e-8
                            for t in rects
                        ):
                            continue
                        delta = (
                            max(right, x + w) * max(back, y + l) * max(top, h)
                            - right * back * top
                        )
                        pos = (delta, b, y, x)
                        if best is None or pos < best:
                            best = pos
            if best is None:
                b = len(plates)
                plates.append([])
                x = y = 0.0
            else:
                _, b, y, x = best
            plates[b].append((x, y, x + w, y + l, h))
            placements[i] = (b, x, y)
        sizes = [[max(r[a] for r in rs) for a in (2, 3, 4)] for rs in plates]
        volume = sum(np.prod(s) for s in sizes)
        quality = float(volume / volume_scale + support_weight * proxy / support_scale)
        return (len(plates), quality), placements, sizes, float(proxy), float(volume)

    @lru_cache(maxsize=4096)
    def rank(order, choices):
        return layout(order, choices)[0]

    order = initial_order
    choices = tuple(refs)
    curr = rank(order, choices)
    best = curr
    best_state = (order, choices)
    start = time.monotonic()
    iterations = 0
    improvements = 0

    def serialize(state):
        order, choices = state
        score, places, sizes, proxy, volume = layout(order, choices)
        parts = []
        for i, (b, x, y) in enumerate(places):
            p = libraries[i][choices[i]]
            m = p.matrix.copy()
            m[:2, 3] += [x, y]
            parts.append(
                {
                    "name": names[i],
                    "bin": b,
                    "matrix": m.tolist(),
                    "contact_proxy_mm2": p.contact,
                    "support_proxy_mm3": p.support,
                }
            )
        return {
            "plates": sizes,
            "volume_mm3": volume,
            "support_with_contact_penalty": proxy,
            "score": score[1],
            "placements": parts,
        }

    yaws = []
    for lib in libraries:
        groups = {}
        for k, p in enumerate(lib):
            groups.setdefault((p.support, p.contact), []).append(k)
        yaws.append(groups)
    initial = serialize(best_state)
    while time.monotonic() - start < seconds:
        if iterations and iterations % 1800 == 0:
            order, choices = best_state
            curr = best
        new_order = list(order)
        new_choices = list(choices)
        i = rng.randrange(len(names))
        roll = rng.random()
        if roll < 0.35 and len(names) > 1:
            j = rng.randrange(len(names))
            new_order[i], new_order[j] = new_order[j], new_order[i]
        elif roll < 0.65:
            # Try a different in-plane angle with identical overhangs and contact.
            p = libraries[i][choices[i]]
            same = yaws[i][(p.support, p.contact)]
            new_choices[i] = rng.choice(same)
        else:
            new_choices[i] = rng.randrange(len(libraries[i]))
        candidate = (tuple(new_order), tuple(new_choices))
        new = rank(*candidate)
        delta = new[1] - curr[1] if new[0] == curr[0] else (new[0] - curr[0]) * 10.0
        temp = 0.30 * 0.002 ** ((iterations % 1800) / 1800.0)
        if delta <= 0 or rng.random() < math.exp(-min(700, delta / temp)):
            order, choices = candidate
            curr = new
            if curr < best:
                best = curr
                best_state = candidate
                improvements += 1
        iterations += 1
    return {
        "initial": initial,
        "best": serialize(best_state),
        "search_seconds": time.monotonic() - start,
        "iterations": iterations,
        "improvements": improvements,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("recipe", type=Path)
    p.add_argument("--plate", type=float, nargs=3, required=True)
    p.add_argument("--gap", type=float, default=6)
    p.add_argument("--seconds", type=float, default=600)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--layer", type=float, default=0.2)
    p.add_argument("--threshold", type=float, default=45)
    p.add_argument("--yaw-step", type=int, default=30)
    p.add_argument(
        "--support-weight",
        type=float,
        default=1.0,
        help="Relative weight of support and contact costs. Use 0 for a volume-only comparison.",
    )
    a = p.parse_args()
    plate = np.array(a.plate)
    if (
        not np.isfinite(
            [*plate, a.gap, a.seconds, a.layer, a.threshold, a.support_weight]
        ).all()
        or min(plate) <= 0
        or min(a.seconds, a.layer) <= 0
        or a.support_weight < 0
        or a.gap < 0
        or not 0 < a.threshold < 90
        or a.yaw_step <= 0
        or 360 % a.yaw_step
    ):
        p.error("invalid dimensions, time or angle")
    names = []
    libs = []
    recipe = json.loads(a.recipe.read_text())
    for item in recipe:
        path = a.recipe.parent / item["path"]
        unit = float(item.get("unit_mm", 1))
        copies = item.get("copies", 1)
        if (
            not math.isfinite(unit)
            or unit <= 0
            or not isinstance(copies, int)
            or copies < 1
        ):
            raise ValueError("Invalid unit or quantity")
        m = trimesh.load(path, force="mesh", process=False)
        m.apply_scale(unit)
        lib = orientations(
            m, plate, a.layer, a.threshold, a.yaw_step, item.get("up_axes")
        )
        for i in range(copies):
            names.append(item["name"] + (f"-{i + 1}" if copies > 1 else ""))
            libs.append(lib)
        print(item["name"], len(lib), "orientations", flush=True)
    if not libs or len(set(names)) != len(names):
        raise ValueError("Need at least one part with unique output names")
    result = solve(names, libs, plate, a.gap, a.seconds, a.seed, a.support_weight)
    result.update(
        plate=a.plate,
        gap=a.gap,
        seed=a.seed,
        layer=a.layer,
        threshold=a.threshold,
        support_weight=a.support_weight,
    )
    a.output.write_text(json.dumps(result, indent=2) + "\n")
    print(
        "Done",
        result["iterations"],
        "proposals",
        result["search_seconds"],
        "seconds",
        flush=True,
    )


if __name__ == "__main__":
    main()
