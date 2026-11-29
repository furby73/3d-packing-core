import argparse
import datetime
import itertools
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

from common import obj_mesh

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "normalized"
BASE = "http://localhost:44388"
MACHINES = {"Fuse 1": "PILK-1-0", "Fuse X1": "FUSX-1-0"}


def call(method, path, body=None, timeout=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as err:
        raise RuntimeError(f"{method} {path} -> {err.code}: {err.read().decode(errors='replace')}") from None


def rotation(order, angles, degrees):
    a = np.radians(angles) if degrees else np.asarray(angles, dtype=float)
    mats = {
        "x": lambda t: np.array([[1, 0, 0], [0, np.cos(t), -np.sin(t)], [0, np.sin(t), np.cos(t)]]),
        "y": lambda t: np.array([[np.cos(t), 0, np.sin(t)], [0, 1, 0], [-np.sin(t), 0, np.cos(t)]]),
        "z": lambda t: np.array([[np.cos(t), -np.sin(t), 0], [np.sin(t), np.cos(t), 0], [0, 0, 1]]),
    }
    angle = {"x": a[0], "y": a[1], "z": a[2]}
    r = np.eye(3)
    for axis in order:
        r = mats[axis](angle[axis]) @ r
    return r


def corners(box):
    lo = np.array([box["min_corner"][k] for k in "xyz"], dtype=float)
    hi = np.array([box["max_corner"][k] for k in "xyz"], dtype=float)
    return lo, hi


def fit_conventions(models, paths):
    scores = {}
    for order in ("".join(p) for p in itertools.permutations("xyz")):
        for degrees in (True, False):
            err = 0.0
            for model in models:
                v, _ = obj_mesh(paths[model["id"]])
                r = rotation(order, [model["orientation"][k] for k in "xyz"], degrees)
                w = v @ r.T
                lo, hi = corners(model["bounding_box"])
                err = max(err, float(np.abs((w.max(0) - w.min(0)) - (hi - lo)).max()))
            scores[(order, degrees)] = err
    return min(scores.items(), key=lambda kv: kv[1]), scores


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--instance", required=True)
    parser.add_argument("--machine", default="Fuse 1")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--spacing", type=float, default=0.0)
    parser.add_argument("--wall", type=float, default=0.0)
    parser.add_argument("--mode", default="PACK_HEIGHT")
    parser.add_argument("--repair", default="IGNORE")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    instance = json.loads((DATA / args.instance).read_text())
    version = call("GET", "/")
    scene = call("POST", "/scene/", {"machine_type": MACHINES[args.machine], "material_code": "FLP12G01",
                                     "print_setting": "DEFAULT", "layer_thickness_mm": 0.11})
    scene_id = scene["id"]
    paths = {}
    import_started = time.monotonic()
    for t in instance["item-types"]:
        path = (DATA / t["path"]).resolve()
        before = {m["id"] for m in call("GET", f"/scene/{scene_id}/")["models"]}
        call("POST", f"/scene/{scene_id}/import-model/", {"file": str(path), "units": "MILLIMETERS",
                                                           "repair_behavior": args.repair, "name": Path(t["path"]).stem})
        new = [m for m in call("GET", f"/scene/{scene_id}/")["models"] if m["id"] not in before]
        if len(new) != 1:
            raise RuntimeError(f"import of {path} produced {len(new)} models")
        paths[new[0]["id"]] = str(path)
        if t["demand"] > 1:
            before = {m["id"] for m in call("GET", f"/scene/{scene_id}/")["models"]}
            call("POST", f"/scene/{scene_id}/models/{new[0]['id']}/duplicate/", {"count": t["demand"] - 1})
            for m in call("GET", f"/scene/{scene_id}/")["models"]:
                if m["id"] not in before:
                    paths[m["id"]] = str(path)
    import_s = time.monotonic() - import_started
    body = {"model_spacing_mm": args.spacing, "distance_from_wall_mm": args.wall, "seed": args.seed, "packing_mode": args.mode}
    started_at = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    started = time.monotonic()
    pack_response = call("POST", f"/scene/{scene_id}/auto-pack/", body)
    pack_s = time.monotonic() - started
    final = call("GET", f"/scene/{scene_id}/")
    (out / "scene.json").write_text(json.dumps(final, indent=2), newline="\n")
    try:
        interferences = call("POST", f"/scene/{scene_id}/interferences/", {})
    except RuntimeError as err:
        interferences = {"error": str(err)}
    (out / "interferences.json").write_text(json.dumps(interferences, indent=2), newline="\n")
    try:
        call("POST", f"/scene/{scene_id}/save-screenshot/", {"file": str((out / "screenshot.png").resolve()), "image_size_px": 1200})
    except RuntimeError:
        pass
    models = final["models"]
    (best, best_err), scores = fit_conventions(models, paths)
    order, degrees = best
    placements = []
    for model in models:
        v, _ = obj_mesh(paths[model["id"]])
        r = rotation(order, [model["orientation"][k] for k in "xyz"], degrees)
        lo, _ = corners(model["bounding_box"])
        t = lo - (v @ r.T).min(axis=0)
        placements.append({"input": paths[model["id"]], "model_id": model["id"], "in_bounds": model.get("in_bounds"),
                           "matrix": np.hstack([r, t[:, None]]).reshape(-1).tolist(), "bin": 0})
    los = np.array([corners(m["bounding_box"])[0] for m in models])
    his = np.array([corners(m["bounding_box"])[1] for m in models])
    lo, hi = los.min(0), his.max(0)
    width, length = instance["container"]["size-x"], instance["container"]["size-y"]
    shift = np.array([-lo[0] if lo[0] < 0 else 0.0, -lo[1] if lo[1] < 0 else 0.0, -lo[2]])
    if lo[0] < 0 or lo[1] < 0:
        shift[0] = width / 2.0 if lo[0] < 0 else 0.0
        shift[1] = length / 2.0 if lo[1] < 0 else 0.0
    for p in placements:
        m = np.array(p["matrix"]).reshape(3, 4)
        m[:, 3] += shift
        p["matrix"] = m.reshape(-1).tolist()
    (out / "placements.json").write_text(json.dumps({"placements": placements, "shift": shift.tolist()}, indent=2), newline="\n")
    summary = {"solver": "preform", "instance": args.instance, "seed": args.seed, "machine": args.machine,
               "preform_version": version, "settings": vars(args), "auto_pack_body": body, "auto_pack_response": pack_response,
               "started": started_at, "auto_pack_s": pack_s, "import_s": import_s, "models": len(models),
               "out_of_bounds": sum(1 for m in models if m.get("in_bounds") is False),
               "bbox_min": lo.tolist(), "bbox_max": hi.tolist(), "packed_height": float(hi[2] - lo[2]),
               "material_usage": final.get("material_usage"), "layer_count": final.get("layer_count"),
               "build_volume": final.get("build_volume"), "orientation_convention": {"order": order, "degrees": degrees,
                                                                                      "max_extent_error_mm": best_err},
               "convention_scores": {f"{k[0]}-{'deg' if k[1] else 'rad'}": v for k, v in scores.items()}}
    (out / "summary.json").write_text(json.dumps(summary, indent=2), newline="\n")
    try:
        call("POST", f"/scene/{scene_id}/save-form/", {"file": str((out / "scene.form").resolve())})
    except RuntimeError:
        pass
    call("DELETE", f"/scene/{scene_id}/")
    print(json.dumps({k: summary[k] for k in ("instance", "seed", "auto_pack_s", "packed_height", "out_of_bounds", "orientation_convention")}))


if __name__ == "__main__":
    main()
