"""Refine a feasible single-cuboid FDM layout using a voxel estimate of sacrificial support.

The recipe and starting placement use the names and rigid matrix convention of
fdm_anneal.py. Cuboid coordinates are relative to its lower left bed corner.
Candidate orientations/placements use coarse grids. Accepted poses also undergo
source-mesh distance checks. Slice finalists to measure actual support consumption.
"""

import argparse
import json
import time
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

import fcl
import numpy as np
import trimesh
from fdm_anneal import orientations
from scipy.ndimage import binary_dilation
from scipy.signal import correlate
from scipy.spatial import ConvexHull
from scipy.spatial.transform import Rotation


@dataclass
class Solid:
    name: str
    hull: np.ndarray
    visual: trimesh.Trimesh
    collision: fcl.CollisionObject
    source: trimesh.Trimesh
    component_extremes: np.ndarray
    rotations: list


@dataclass
class Pose:
    matrix: np.ndarray
    box: np.ndarray
    mask: np.ndarray
    overhang: np.ndarray


def raster(mesh, matrix, pitch, threshold):
    mesh = mesh.copy()
    mesh.apply_transform(matrix)
    grid = mesh.voxelized(pitch)
    grid.fill()
    occupied = np.rint(grid.points / pitch).astype(int)
    downward = mesh.face_normals[:, 2] < -np.cos(np.radians(threshold))
    if not downward.any():
        return occupied, np.empty((0, 3), dtype=int)
    surface = mesh.submesh([np.flatnonzero(downward)], append=True, repair=False)
    needs = np.rint(surface.voxelized(pitch).points / pitch).astype(int)
    return occupied, needs


def columns(points, shape):
    # Bits run from the build plate upwards. Each band holds up to 64 Z samples.
    result = np.zeros(shape[:2], dtype=np.uint64)
    if len(points):
        valid = np.all((points >= 0) & (points < shape), axis=1)
        x, y, z = points[valid].T
        np.bitwise_or.at(result, (x, y), np.left_shift(np.uint64(1), z.astype("u8")))
    return result


def support_cells(occupied, overhang):
    # At a downward-facing surface, trace through air until the next solid surface.
    air = ~occupied
    supports = (overhang >> 1) & air
    for stride in (1, 2, 4, 8, 16, 32):
        supports |= (supports >> stride) & air
        air &= air >> stride
    return int(np.bitwise_count(supports).sum())


def load_solids(recipe, start, size, threshold):
    records = json.loads(recipe.read_text())
    placements = {p["name"]: p for p in start["placements"]}
    if len(placements) != len(start["placements"]):
        raise ValueError("Duplicate placement names")
    names, solids, matrices = set(), [], []
    for row in records:
        src = trimesh.load(recipe.parent / row["path"], force="mesh", process=False)
        src.merge_vertices()
        unit = float(row.get("unit_mm", 1))
        count = row.get("copies", 1)
        if not np.isfinite(unit) or unit <= 0 or type(count) is not int or count < 1:
            raise ValueError("Invalid unit or quantity")
        src.apply_scale(unit)
        verts = np.asarray(src.vertices)
        hull = verts[ConvexHull(verts).vertices]
        # A separated connected surface can only be inside another solid if
        # every extremal witness fits within the other solid’s bounding box.
        labels = trimesh.graph.connected_component_labels(src.edges, len(verts))
        groups = np.argsort(labels)
        extremes = []
        for ids in np.split(groups, np.flatnonzero(np.diff(labels[groups])) + 1):
            xyz = verts[ids]
            extremes.append(xyz[np.r_[xyz.argmin(0), xyz.argmax(0)]])
        extremes = np.asarray(extremes)
        mesh = fcl.BVHModel()
        mesh.beginModel(len(src.faces), len(verts))
        mesh.addSubModel(verts, np.ascontiguousarray(src.faces, dtype=np.int32))
        mesh.endModel()
        vis = (
            src.simplify_quadric_decimation(face_count=4500)
            if len(src.faces) > 4500
            else src
        )
        vis.remove_unreferenced_vertices()
        # Keep several low-support up directions, then vary the in-plane rotation.
        lib = orientations(
            vis, np.repeat(np.max(size) * 3, 3), 0.2, threshold, 90, row.get("up_axes")
        )
        axes = []
        for p in sorted(
            lib, key=lambda p: p.support + 800 * max(0, 1 - p.contact / 12) ** 2
        ):
            rot = p.matrix[:3, :3]
            if not any(np.dot(rot[2], a[2]) > 0.999 for a in axes):
                axes.append(rot)
            if len(axes) >= 10:
                break
        for k in range(count):
            name = row["name"] + (f"-{k + 1}" if count > 1 else "")
            if name in names or name not in placements:
                raise ValueError(f"Invalid placement for {name}")
            rec = placements[name]
            if rec.get("bin", 0) != 0:
                raise ValueError("A single source cuboid is required")
            mat = np.asarray(rec["matrix"], dtype=float)
            if (
                mat.shape != (4, 4)
                or not np.isfinite(mat).all()
                or not np.allclose(mat[3], [0, 0, 0, 1])
                or not np.allclose(mat[:3, :3].T @ mat[:3, :3], np.eye(3))
                or not np.isclose(np.linalg.det(mat[:3, :3]), 1)
            ):
                raise ValueError(f"Expected a rigid transform for {name}")
            if row.get("up_axes") and not any(
                mat[2, :3] @ pose.matrix[2, :3] > 1 - 1e-6 for pose in lib
            ):
                raise ValueError(
                    f"Initial orientation outside allowed up axes for {name}"
                )
            names.add(name)
            matrices.append(mat)
            solids.append(
                Solid(
                    name,
                    hull,
                    vis,
                    fcl.CollisionObject(mesh),
                    src,
                    extremes,
                    [mat[:3, :3], *axes],
                )
            )
    if set(placements) != names or not solids:
        raise ValueError("Recipe and placement names must match")
    return solids, matrices


def set_pose(obj, mat):
    obj.setTransform(fcl.Transform(np.ascontiguousarray(mat[:3, :3]), mat[:3, 3]))


def contains_component(outer, outer_matrix, box, inner, inner_matrix):
    witnesses = inner.component_extremes @ inner_matrix[:3, :3].T + inner_matrix[:3, 3]
    enclosed = np.all((witnesses >= box[0]) & (witnesses <= box[1]), axis=(1, 2))
    if not enclosed.any():
        return False
    local = (witnesses[enclosed, 0] - outer_matrix[:3, 3]) @ outer_matrix[:3, :3]
    return bool(outer.source.contains(local).any())


def clear(i, mat, box, solids, poses, gap):
    movable = solids[i]
    set_pose(movable.collision, mat)
    for j, p in enumerate(poses):
        if i == j:
            continue
        other = p.box
        separation = np.maximum(other[0] - box[1], box[0] - other[1])
        lower_bound = np.linalg.norm(np.maximum(0, separation))
        if lower_bound > 0 and lower_bound >= gap:
            continue
        fixed = solids[j]
        distance = fcl.distance(
            movable.collision,
            fixed.collision,
            fcl.DistanceRequest(),
            fcl.DistanceResult(),
        )
        if distance <= 0 or distance < gap:
            return False
        if lower_bound == 0 and (
            contains_component(fixed, p.matrix, other, movable, mat)
            or contains_component(movable, mat, box, fixed, p.matrix)
        ):
            return False
    return True


def make_pose(solid, mat, grid, pitch, threshold):
    xyz = solid.hull @ mat[:3, :3].T + mat[:3, 3]
    occ, need = raster(solid.visual, mat, pitch, threshold)
    return Pose(
        mat, np.array([xyz.min(0), xyz.max(0)]), columns(occ, grid), columns(need, grid)
    )


@dataclass
class GridPose:
    origin: np.ndarray
    size: np.ndarray
    occupied: np.ndarray
    overhang: np.ndarray
    cells: np.ndarray

    def place(self, location, pitch, grid):
        x, y, z = location
        width, length = self.occupied.shape
        area = np.s_[x : x + width, y : y + length]
        pos = np.array(location) * pitch
        matrix = self.origin.copy()
        matrix[:3, 3] += pos
        occupied = np.zeros(grid[:2], dtype="u8")
        overhang = np.zeros_like(occupied)
        occupied[area] = self.occupied << np.uint64(z)
        overhang[area] = self.overhang << np.uint64(z)
        return Pose(matrix, np.array([pos, pos + self.size]), occupied, overhang)


def grid_pose(solid, rotation, size, pitch, threshold):
    points = solid.hull @ rotation.T
    lower = points.min(0)
    extent = points.max(0) - lower
    if np.any(extent > size + 1e-7):
        return None
    matrix = np.eye(4)
    matrix[:3, :3] = rotation
    matrix[:3, 3] = -lower
    points, needs = raster(solid.visual, matrix, pitch, threshold)
    shape = np.maximum(points.max(0), np.rint(extent / pitch).astype(int)) + 1
    occupied, hang = columns(points, shape), columns(needs, shape)
    cells = ((occupied[:, :, None] >> np.arange(shape[2], dtype="u8")) & 1).astype("f4")
    return GridPose(matrix, extent, occupied, hang, cells)


def obstacles(occupied, grid, gap, pitch):
    cells = ((occupied[:, :, None] >> np.arange(grid[2], dtype="u8")) & 1).astype(bool)
    radius = max(0, int(np.floor(gap / pitch)) - 1)
    if radius:
        c = np.arange(-radius, radius + 1)
        x, y, z = np.ix_(c, c, c)
        cells = binary_dilation(cells, structure=x * x + y * y + z * z <= radius**2)
    return cells.astype("f4")


def translations(
    pose,
    cells,
    occupied,
    needs,
    size,
    pitch,
    rng,
    low_count,
    random_count,
    vertical_jitter=2,
):
    # FFT correlation enumerates feasible grid translations, including gaps below
    # existing parts. Source geometry is used before accepting a placement.
    if pose is None or np.any(np.array(pose.cells.shape) > cells.shape):
        return
    hits = correlate(cells, pose.cells, mode="valid", method="fft")
    limit = np.floor((size - pose.size + 1e-7) / pitch).astype(int) + 1
    locations = np.argwhere(hits[: limit[0], : limit[1], : limit[2]] < 0.5)
    if len(locations) > low_count + random_count:
        low = np.argpartition(
            locations[:, 2] + rng.uniform(0, vertical_jitter, len(locations)),
            low_count - 1,
        )[:low_count]
        locations = locations[
            np.unique(
                np.r_[low, rng.choice(len(locations), random_count, replace=False)]
            )
        ]
    width, length = pose.occupied.shape
    for x, y, z in locations:
        region = np.s_[x : x + width, y : y + length]
        old, req = occupied[region], needs[region]
        added = support_cells(
            old | (pose.occupied << np.uint64(z)), req | (pose.overhang << np.uint64(z))
        ) - support_cells(old, req)
        yield added, (x, y, z)


def reinsert(solids, starting, names, size, grid, gap, pitch, threshold, rng):
    indices = {s.name: i for i, s in enumerate(solids)}
    if len(set(names)) != len(names) or not set(names) <= indices.keys():
        raise ValueError("Reinsertion order must contain unique recipe part names")
    order = [i for i, s in enumerate(solids) if s.name not in names] + [
        indices[name] for name in names
    ]
    fixed = len(solids) - len(names)
    occupied = np.zeros(grid[:2], dtype="u8")
    needs = np.zeros_like(occupied)
    result = starting.copy()
    for k, i in enumerate(order):
        part = solids[i]
        if k >= fixed:
            cells = obstacles(occupied, grid, gap, pitch)
            rotations = [starting[i].matrix[:3, :3]]
            for base in part.rotations[:7]:
                for yaw in rng.choice(
                    np.arange(0, 360, 15), size=7 if k < 9 else 4, replace=False
                ):
                    rotations.append(
                        Rotation.from_euler("z", yaw, degrees=True).as_matrix() @ base
                    )
            proposals = []
            seen = set()
            for rot in rotations:
                key = np.round(rot, 6).tobytes()
                if key in seen:
                    continue
                seen.add(key)
                pose = grid_pose(part, rot, size, pitch, threshold)
                scores = []
                for added, loc in translations(
                    pose, cells, occupied, needs, size, pitch, rng, 80, 50, 3
                ):
                    # Bias ties towards the bed, preserving upper space for later parts.
                    score = (
                        added
                        + loc[2] * max(2, pose.occupied.size * 0.018)
                        + rng.random() * 0.3
                    )
                    scores.append((score, loc))
                proposals.extend(
                    (score, rng.random(), pose, loc)
                    for score, loc in sorted(scores)[:8]
                )
            previous = order[: k + 1]
            for _, __, pose, loc in sorted(proposals, key=lambda p: p[:2]):
                candidate = pose.place(loc, pitch, grid)
                if clear(
                    k,
                    candidate.matrix,
                    candidate.box,
                    [solids[j] for j in previous],
                    [result[j] for j in previous],
                    gap + 0.04,
                ):
                    result[i] = candidate
                    break
            else:
                return starting
        set_pose(part.collision, result[i].matrix)
        occupied |= result[i].mask
        needs |= result[i].overhang
    return result


def search(
    solids, matrices, size, gap, pitch, threshold, seconds, seed, save, rebuild_order=()
):
    rng = np.random.default_rng(seed)
    grid = np.ceil(size / pitch).astype(int) + 1
    if grid[2] > 64:
        raise ValueError(
            "Increase voxel pitch so the cuboid height fits 64 voxel layers"
        )
    poses = [make_pose(s, m, grid, pitch, threshold) for s, m in zip(solids, matrices)]
    for i, p in enumerate(poses):
        set_pose(solids[i].collision, p.matrix)
    for i, p in enumerate(poses):
        if (
            (p.box[0] < -0.0001).any()
            or (p.box[1] > size + 0.0001).any()
            or not clear(i, p.matrix, p.box, solids, poses, gap - 0.00001)
        ):
            raise ValueError(
                f"Invalid initial bounds or clearance for {solids[i].name}"
            )

    def total(ps):
        return support_cells(
            np.bitwise_or.reduce([p.mask for p in ps]),
            np.bitwise_or.reduce([p.overhang for p in ps]),
        )

    score = best = total(poses)
    best_poses = poses.copy()
    initial = score
    if rebuild_order:
        candidate = reinsert(
            solids, poses, rebuild_order, size, grid, gap, pitch, threshold, rng
        )
        candidate_score = total(candidate)
        if candidate_score < score:
            poses, score = candidate, candidate_score
            best_poses, best = poses.copy(), score
        for solid, pose in zip(solids, poses):
            set_pose(solid.collision, pose.matrix)
    seed_score = score
    started = time.monotonic()
    trials = accepted = 0
    cache = {}

    def checkpoint():
        save(
            {
                "initial_proxy_mm3": initial * pitch**3,
                "seed_proxy_mm3": seed_score * pitch**3,
                "support_proxy_mm3": best * pitch**3,
                "elapsed_seconds": time.monotonic() - started,
                "iterations": trials,
                "accepted": accepted,
                "seed": seed,
                "pitch_mm": pitch,
                "gap_mm": gap,
                "placements": [
                    {"name": s.name, "bin": 0, "matrix": p.matrix.tolist()}
                    for s, p in zip(solids, best_poses)
                ],
            }
        )

    checkpoint()
    while time.monotonic() - started < seconds:
        if trials and trials % 90 == 0:
            poses = best_poses.copy()
            score = best
            for s, p in zip(solids, poses):
                set_pose(s.collision, p.matrix)
        trials += 1
        # Prioritize parts whose removal eliminates a substantial support column.
        remaining = np.array(
            [
                max(0, score - total(poses[:i] + poses[i + 1 :]))
                if len(poses) > 1
                else score
                for i in range(len(poses))
            ]
        )
        weights = 1 + np.sqrt(remaining)
        i = rng.choice(len(poses), p=weights / weights.sum())
        solid = solids[i]
        old = poses[i]
        others = [p for j, p in enumerate(poses) if i != j]
        obstacle = (
            np.bitwise_or.reduce([p.mask for p in others], axis=0)
            if others
            else np.zeros(grid[:2], dtype="u8")
        )
        required = (
            np.bitwise_or.reduce([p.overhang for p in others], axis=0)
            if others
            else np.zeros_like(obstacle)
        )
        cells = obstacles(obstacle, grid, gap, pitch)
        proposal = []
        for mode in range(3):
            if mode == 0:
                rot = old.matrix[:3, :3]
            else:
                base = solid.rotations[
                    rng.integers(len(solid.rotations))
                    if mode == 2
                    else rng.integers(min(4, len(solid.rotations)))
                ]
                yaw = int(rng.integers(24)) * 15
                rot = Rotation.from_euler("z", yaw, degrees=True).as_matrix() @ base
            key = (i, np.round(rot, 6).tobytes())
            if key not in cache:
                if len(cache) > 500:
                    cache.clear()
                cache[key] = grid_pose(solid, rot, size, pitch, threshold)
            pose = cache[key]
            for delta, loc in translations(
                pose, cells, obstacle, required, size, pitch, rng, 50, 100
            ):
                proposal.append((delta, rng.random(), loc, pose))
        rest = support_cells(obstacle, required)
        temperature = max(2, initial * 0.014 * (1 - (trials % 90) / 90) ** 2)
        proposal.sort(key=lambda item: item[:2])
        for delta, _, location, grid_placement in proposal[:45]:
            new = rest + delta
            if new > score and rng.random() >= np.exp(
                -min(500, (new - score) / temperature)
            ):
                continue
            candidate = grid_placement.place(location, pitch, grid)
            if not clear(
                i, candidate.matrix, candidate.box, solids, poses, gap + 0.025
            ):
                continue
            poses[i] = candidate
            score = new
            accepted += 1
            if new < best:
                best = new
                best_poses = poses.copy()
                checkpoint()
            break
        set_pose(solid.collision, poses[i].matrix)
    checkpoint()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("recipe", type=Path)
    ap.add_argument("start", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--size", type=float, nargs=3, required=True)
    ap.add_argument("--gap", type=float, default=6)
    ap.add_argument("--seconds", type=float, default=600)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--pitch", type=float, default=3)
    ap.add_argument("--threshold", type=float, default=45)
    ap.add_argument(
        "--reinsert",
        nargs="+",
        default=[],
        metavar="PART",
        help="Rebuild the seed by reinserting these parts in order before annealing",
    )
    args = ap.parse_args()
    size = np.array(args.size)
    if (
        not np.isfinite(
            [*size, args.seconds, args.gap, args.pitch, args.threshold]
        ).all()
        or min(*size, args.seconds, args.pitch) <= 0
        or args.gap < 0
        or not 0 < args.threshold < 90
    ):
        ap.error("invalid search bounds or parameters")
    start = json.loads(args.start.read_text())
    solids, mats = load_solids(
        args.recipe, start.get("best", start), size, args.threshold
    )

    def save(result):
        with NamedTemporaryFile(mode="w", dir=args.output.parent, delete=False) as tmp:
            json.dump(result, tmp, indent=2)
            tmp.write("\n")
        Path(tmp.name).replace(args.output)

    search(
        solids,
        mats,
        size,
        args.gap,
        args.pitch,
        args.threshold,
        args.seconds,
        args.seed,
        save,
        args.reinsert,
    )


if __name__ == "__main__":
    main()
