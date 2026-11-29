import argparse
import csv
import json
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np

from common import load_instance, manifest_matrices, mesh_volume, obj_mesh, transformed_bounds, write_json
from strip_packer import run_probe


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--instance", required=True)
    parser.add_argument("--data-root", default="/data")
    parser.add_argument("--budget", type=float, required=True)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", required=True)
    parser.add_argument("--gap", type=float, default=0.0)
    parser.add_argument("--algorithm", default="anneal")
    parser.add_argument("--initial-step", type=float, default=0.05)
    parser.add_argument("--min-step", type=float, default=0.002)
    parser.add_argument("--reset-step", type=float, default=0.02)
    parser.add_argument("--probe-fraction", type=float, default=0.05)
    parser.add_argument("--min-probe", type=float, default=5.0)
    parser.add_argument("--max-probe", type=float, default=60.0)
    parser.add_argument("--kill-grace", type=float, default=30.0)
    args = parser.parse_args()

    start = time.monotonic()
    out = Path(args.out)
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    _, items = load_instance(args.instance, args.data_root)
    total_volume = sum(mesh_volume(p) for p in items)
    lower = total_volume ** (1.0 / 3.0)
    largest = max(float(np.ptp(obj_mesh(p)[0], axis=0).max()) for p in items)
    side = max(largest, 2.0 * sum(float(np.prod(np.ptp(obj_mesh(p)[0], axis=0))) for p in items) ** (1.0 / 3.0))
    probe = min(max(args.budget * args.probe_fraction, args.min_probe), args.max_probe)
    step = args.initial_step
    overhead = 1.0
    best = None
    best_side = None
    rows, trace = [], []
    index = 0
    while True:
        elapsed = time.monotonic() - start
        available = args.budget - elapsed - overhead
        if available < 0.5:
            break
        if best_side is not None:
            side = max(lower, best_side * (1.0 - step))
        seconds = min(probe, available)
        seed = args.seed * 100000 + index
        code, stderr, wall, data, manifest = run_probe(args, items, side, side, side, seconds, seed, work, index)
        success = data is not None and data["bin_count"] == 1
        extents = None
        volume = None
        if data is not None:
            overhead = max(overhead, wall - data["search_seconds"])
        if success:
            paths, matrices = manifest_matrices(data)
            lo, hi = transformed_bounds(paths, matrices)
            extents = hi - lo
            volume = float(np.prod(extents))
            best_side = float(extents.max()) if best_side is None else min(best_side, float(extents.max()))
        improved = success and (best is None or volume < best["box_volume"])
        finished = time.monotonic() - start
        rows.append({"probe": index, "start_s": round(elapsed, 3), "end_s": round(finished, 3), "cube_side": side,
                     "budget_s": round(seconds, 3), "wall_s": round(wall, 3), "exit": code,
                     "bin_count": data["bin_count"] if data else None,
                     "search_seconds": data["search_seconds"] if data else None,
                     "preparation_seconds": data["preparation_seconds"] if data else None,
                     "extents": " ".join(f"{x:.6g}" for x in extents) if extents is not None else None,
                     "box_volume": volume, "success": success, "improved": improved, "seed": seed, "step": step,
                     "probe_s": probe, "stderr": stderr.strip().replace("\n", " | ") if code != 0 else ""})
        if improved:
            if best is not None and Path(best["manifest"]).exists():
                Path(best["manifest"]).unlink()
            best = {"box_volume": volume, "extents": extents.tolist(), "manifest": str(manifest), "found_s": finished, "probe": index}
            trace.append({"seconds": round(finished, 3), "box_volume": volume})
        elif manifest.exists():
            manifest.unlink()
        if not success:
            if best_side is None:
                side *= 1.5
            else:
                step /= 2.0
                if step < args.min_step:
                    step = args.reset_step
                    probe = min(probe * 2.0, args.max_probe * 4.0)
        index += 1

    with open(out / "probes.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["probe"])
        writer.writeheader()
        writer.writerows(rows)
    with open(out / "trace.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["seconds", "box_volume"])
        writer.writeheader()
        writer.writerows(trace)
    if best is not None:
        shutil.copy(best["manifest"], out / "best_manifest.json")
    shutil.rmtree(work, ignore_errors=True)
    summary = {"solver": "packer-box", "mode": "box", "instance": args.instance, "seed": args.seed, "budget_s": args.budget,
               "items": len(items), "total_volume": total_volume, "elapsed_s": time.monotonic() - start, "probes": len(rows),
               "successful_probes": sum(r["success"] for r in rows), "overhead_s_estimate": overhead,
               "best_box_volume": best["box_volume"] if best else None, "best_extents": best["extents"] if best else None,
               "best_found_s": best["found_s"] if best else None,
               "box_density": total_volume / best["box_volume"] if best else None, "settings": vars(args),
               "packer_version": subprocess.run(["packer", "--version"], capture_output=True, text=True).stdout.strip()}
    write_json(out / "summary.json", summary)
    print(json.dumps({k: summary[k] for k in ("instance", "seed", "best_box_volume", "box_density", "probes", "elapsed_s")}))


if __name__ == "__main__":
    main()
