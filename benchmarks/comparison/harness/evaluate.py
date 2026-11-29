import argparse
import csv
import json
import sys
from functools import lru_cache
from pathlib import Path

import fcl
import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "normalized"


def host_path(path):
    p = str(path).replace("\\", "/")
    if p.startswith("/data/"):
        return DATA / p[len("/data/"):]
    return Path(p)


@lru_cache(maxsize=None)
def geometry(path):
    mesh = trimesh.load(str(path), force="mesh", process=False)
    model = fcl.BVHModel()
    model.beginModel(len(mesh.vertices), len(mesh.faces))
    model.addSubModel(np.asarray(mesh.vertices, dtype=np.float64), np.asarray(mesh.faces, dtype=np.int32))
    model.endModel()
    components = trimesh.graph.connected_components(mesh.edges_unique, nodes=np.arange(len(mesh.vertices)))
    representatives = np.array([mesh.vertices[c[0]] for c in components])
    return mesh, model, representatives, abs(float(mesh.volume))


def penetration(mesh, points, tol):
    lo, hi = mesh.bounds
    points = points[np.all((points >= lo - tol) & (points <= hi + tol), axis=1)]
    if len(points) == 0:
        return 0.0
    points = points[mesh.contains(points)]
    depth = 0.0
    for k in range(0, len(points), 64):
        _, distance, _ = trimesh.proximity.closest_point(mesh, points[k:k + 64])
        depth = max(depth, float(distance.max()))
    return depth


def instance_items(instance_rel):
    data = json.loads((DATA / instance_rel).read_text())
    items = []
    for t in data["item-types"]:
        items += [str(DATA / t["path"])] * int(t["demand"])
    return data, items


def load_packer(run_dir):
    manifest = json.loads((run_dir / "best_manifest.json").read_text())
    placements = sorted(manifest["placements"], key=lambda p: p["input_index"])
    return [(host_path(p["input"]), np.array(p["matrix"], dtype=np.float64).reshape(3, 4), p["bin"]) for p in placements]


def load_pack3d(run_dir):
    result = json.loads((run_dir / "result.json").read_text())
    return [(host_path(p["input"]), np.array(p["matrix"], dtype=np.float64).reshape(3, 4), 0) for p in result["placements"]]


def load_sparrow(run_dir, instance):
    result = json.loads((run_dir / "result.json").read_text())
    by_name = {}
    for t in instance["item-types"]:
        by_name[Path(t["path"]).name] = DATA / t["path"]
    placements = []
    for item in result["items"]:
        m = np.array(item["transformation"]["matrix"], dtype=np.float64).T
        placements.append((by_name[item["name"]], m[:3, :], 0))
    return placements


def load_generic(run_dir):
    result = json.loads((run_dir / "placements.json").read_text())
    return [(host_path(p["input"]), np.array(p["matrix"], dtype=np.float64).reshape(3, 4), p.get("bin", 0)) for p in result["placements"]]


LOADERS = {"packer": load_packer, "packer-constructive": load_packer, "pack3d": load_pack3d, "packer-box": load_packer, "preform": load_generic}


def evaluate(placements, footprint=None, gap=0.0, rel_tol=1e-5):
    objects = []
    lo = np.full(3, np.inf)
    hi = np.full(3, -np.inf)
    total_volume = 0.0
    nonrigid = 0
    for path, m, b in placements:
        mesh, model, reps, volume = geometry(str(path))
        r, t = m[:, :3], m[:, 3]
        if not np.allclose(r @ r.T, np.eye(3), atol=1e-5) or abs(np.linalg.det(r) - 1) > 1e-5:
            nonrigid += 1
        w = np.asarray(mesh.vertices) @ r.T + t
        box = (w.min(axis=0), w.max(axis=0))
        lo = np.minimum(lo, box[0])
        hi = np.maximum(hi, box[1])
        total_volume += volume
        objects.append({"path": str(path), "mesh": mesh, "obj": fcl.CollisionObject(model, fcl.Transform(r, t)), "r": r, "t": t,
                        "reps": reps, "box": box, "bin": b})
    scale = float(max(hi - lo))
    tol = rel_tol * scale
    bounds_violation = 0.0
    if footprint is not None:
        width, length = footprint
        bounds_violation = float(max(-lo[0], -lo[1], -lo[2], hi[0] - width, hi[1] - length, 0.0))
    colliding, overlapping, contained = 0, 0, 0
    details = []
    max_penetration = 0.0
    min_distance = None
    pairs = 0
    for i, a in enumerate(objects):
        for j in range(i):
            b = objects[j]
            if a["bin"] != b["bin"]:
                continue
            if np.any(a["box"][0] > b["box"][1] + tol + gap) or np.any(b["box"][0] > a["box"][1] + tol + gap):
                continue
            pairs += 1
            hit = fcl.collide(a["obj"], b["obj"], fcl.CollisionRequest(), fcl.CollisionResult())
            if gap > 0 and not hit:
                d = fcl.distance(a["obj"], b["obj"], fcl.DistanceRequest(), fcl.DistanceResult())
                min_distance = d if min_distance is None else min(min_distance, d)
            if hit:
                colliding += 1
                depth = 0.0
                for inner, outer in ((a, b), (b, a)):
                    if not outer["mesh"].is_watertight:
                        continue
                    local = ((np.asarray(inner["mesh"].vertices) @ inner["r"].T + inner["t"]) - outer["t"]) @ outer["r"]
                    depth = max(depth, penetration(outer["mesh"], local, tol))
                max_penetration = max(max_penetration, depth)
                if depth > tol:
                    overlapping += 1
                    details.append({"kind": "overlap", "i": i, "j": j, "a": Path(a["path"]).name, "b": Path(b["path"]).name, "depth": depth})
            else:
                for inner, outer in ((a, b), (b, a)):
                    if not outer["mesh"].is_watertight:
                        continue
                    local = ((inner["reps"] @ inner["r"].T + inner["t"]) - outer["t"]) @ outer["r"]
                    if outer["mesh"].contains(local).any():
                        contained += 1
                        details.append({"kind": "contained", "i": i, "j": j, "a": Path(a["path"]).name, "b": Path(b["path"]).name})
    bins = len({o["bin"] for o in objects})
    extents = hi - lo
    result = {"items": len(objects), "bins": bins, "total_volume": total_volume,
              "min": lo.tolist(), "max": hi.tolist(), "extents": extents.tolist(),
              "box_volume": float(np.prod(extents)), "box_density": total_volume / float(np.prod(extents)),
              "bounds_violation": bounds_violation, "tolerance": tol, "checked_pairs": pairs,
              "colliding_pairs": colliding, "overlapping_pairs": overlapping, "contained_pairs": contained,
              "max_penetration": max_penetration, "min_distance": min_distance, "nonrigid": nonrigid,
              "violations": details}
    if footprint is not None:
        width, length = footprint
        height = float(hi[2])
        result["height"] = height
        result["strip_density"] = total_volume / (width * length * height)
    result["overlap_free"] = overlapping == 0 and contained == 0
    result["spacing_ok"] = gap == 0 or min_distance is None or min_distance + tol >= gap
    result["valid"] = nonrigid == 0 and result["overlap_free"] and bounds_violation <= tol and result["spacing_ok"]
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("suite_dir")
    parser.add_argument("--catalog", default=str(DATA / "catalog.json"))
    parser.add_argument("--mode", choices=["strip", "box"], default="strip")
    parser.add_argument("--gap", type=float, default=0.0)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    suite = Path(args.suite_dir)
    catalog = json.loads(Path(args.catalog).read_text())
    instances = {i["name"]: i for i in catalog["instances"]}
    rows = []
    for meta_path in sorted(suite.glob("*/*/seed*/job.json")):
        run_dir = meta_path.parent
        job = json.loads(meta_path.read_text())
        sparrow_infeasible = job["solver"].startswith("sparrow") and job.get("exit") == 2
        if job.get("exit") not in (0, "0") and not sparrow_infeasible:
            rows.append({**{k: job.get(k) for k in ("solver", "instance", "seed", "budget_s")}, "valid": False, "error": f"exit {job.get('exit')}"})
            continue
        if job["solver"].startswith("packer"):
            output = "best_manifest.json"
        else:
            output = {"pack3d": "result.json", "preform": "placements.json"}.get(job["solver"], "result.json")
        if not (run_dir / output).exists():
            rows.append({**{k: job.get(k) for k in ("solver", "instance", "seed", "budget_s")}, "valid": False, "error": "no layout"})
            print(f"{job['solver']:14s} {job['instance']:22s} seed={job['seed']} no layout", flush=True)
            continue
        cached = run_dir / "evaluation.json"
        if cached.exists() and not args.force:
            evaluation = json.loads(cached.read_text())
        else:
            spec = instances[job["instance"]]
            instance, _ = instance_items(spec["instance"])
            solver = job["solver"]
            if solver.startswith("sparrow"):
                placements = load_sparrow(run_dir, instance)
            elif solver.startswith("packer"):
                placements = load_packer(run_dir)
            else:
                placements = LOADERS[solver](run_dir)
            footprint = (spec["width"], spec["length"]) if args.mode == "strip" else None
            evaluation = evaluate(placements, footprint, args.gap)
            cached.write_text(json.dumps(evaluation, indent=2), newline="\n")
        rows.append({"solver": job["solver"], "instance": job["instance"], "seed": job["seed"], "budget_s": job["budget_s"],
                     "wall_s": job.get("wall_s"), "valid": evaluation["valid"], "height": evaluation.get("height"),
                     "strip_density": evaluation.get("strip_density"), "box_volume": evaluation["box_volume"],
                     "box_density": evaluation["box_density"], "extents": " ".join(f"{x:.4f}" for x in evaluation["extents"]),
                     "colliding_pairs": evaluation["colliding_pairs"], "overlapping_pairs": evaluation["overlapping_pairs"],
                     "contained_pairs": evaluation["contained_pairs"], "max_penetration": evaluation["max_penetration"],
                     "bounds_violation": evaluation["bounds_violation"], "bins": evaluation["bins"],
                     "overlap_free": evaluation.get("overlap_free"), "spacing_ok": evaluation.get("spacing_ok"),
                     "min_distance": evaluation.get("min_distance"), "solver_exit": job.get("exit"), "error": ""})
        print(f"{job['solver']:14s} {job['instance']:22s} seed={job['seed']} valid={evaluation['valid']} "
              f"h={evaluation.get('height')} box={evaluation['box_volume']:.4g} coll={evaluation['colliding_pairs']} "
              f"ovl={evaluation['overlapping_pairs']} pen={evaluation['max_penetration']:.3g}", flush=True)
    if rows:
        keys = list(dict.fromkeys(k for r in rows for k in r))
        with open(suite / "evaluated.csv", "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    sys.exit(main())
