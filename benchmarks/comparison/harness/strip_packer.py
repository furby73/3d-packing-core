import argparse
import csv
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np

from common import load_instance, manifest_matrices, mesh_volume, obj_mesh, transformed_bounds, write_json


def run_probe(args, items, width, length, height, seconds, seed, work, index):
    manifest = work / f"probe-{index:03d}.json"
    transforms = work / f"probe-{index:03d}.txt"
    cmd = ["packer", "-w", repr(width), "-l", repr(length), "-H", repr(height), "-g", repr(args.gap),
           "-t", f"{seconds:.3f}", "--algorithm", args.algorithm, "--seed", str(seed),
           "-m", str(transforms), "--manifest", str(manifest)] + items
    started = time.monotonic()
    try:
        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                              timeout=seconds + args.kill_grace)
        code = proc.returncode
        stderr = proc.stderr[-2000:]
    except subprocess.TimeoutExpired:
        code, stderr = "timeout", ""
    wall = time.monotonic() - started
    data = json.loads(manifest.read_text()) if code == 0 and manifest.exists() else None
    if transforms.exists():
        transforms.unlink()
    return code, stderr, wall, data, manifest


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
    parser.add_argument("--grow-probe-until-fit", action="store_true")
    args = parser.parse_args()

    start = time.monotonic()
    out = Path(args.out)
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    instance, items = load_instance(args.instance, args.data_root)
    width = float(instance["container"]["size-x"])
    length = float(instance["container"]["size-y"])
    total_volume = sum(mesh_volume(p) for p in items)
    lower = total_volume / (width * length)
    initial = 1.05 * sum(float(np.ptp(obj_mesh(p)[0], axis=0).max()) for p in items)
    probe = min(max(args.budget * args.probe_fraction, args.min_probe), args.max_probe)
    step = args.initial_step
    overhead = 1.0
    best = None
    rows, trace = [], []
    index = 0
    target = initial
    while True:
        elapsed = time.monotonic() - start
        available = args.budget - elapsed - overhead
        if available < 0.5:
            break
        if best is not None:
            target = max(lower, best["height"] * (1.0 - step))
        seconds = min(probe, available)
        seed = args.seed * 100000 + index
        code, stderr, wall, data, manifest = run_probe(args, items, width, length, target, seconds, seed, work, index)
        success = data is not None and data["bin_count"] == 1
        achieved = None
        if data is not None:
            overhead = max(overhead, wall - data["search_seconds"])
        if success:
            paths, matrices = manifest_matrices(data)
            lo, hi = transformed_bounds(paths, matrices)
            achieved = float(hi[2])
        improved = success and (best is None or achieved < best["height"])
        finished = time.monotonic() - start
        rows.append({"probe": index, "start_s": round(elapsed, 3), "end_s": round(finished, 3), "target_height": target,
                     "budget_s": round(seconds, 3), "wall_s": round(wall, 3), "exit": code,
                     "bin_count": data["bin_count"] if data else None,
                     "baseline_bin_count": data["baseline_bin_count"] if data else None,
                     "baseline_seconds": data["baseline_seconds"] if data else None,
                     "search_seconds": data["search_seconds"] if data else None,
                     "preparation_seconds": data["preparation_seconds"] if data else None,
                     "attempted_bin_counts": " ".join(map(str, data["attempted_bin_counts"])) if data else None,
                     "used_fallback": data["used_fallback"] if data else None,
                     "iterations": data["iterations"] if data else None,
                     "achieved_height": achieved, "success": success, "improved": improved, "seed": seed,
                     "step": step, "probe_s": probe, "stderr": stderr.strip().replace("\n", " | ") if code != 0 else ""})
        if improved:
            if best is not None and Path(best["manifest"]).exists():
                Path(best["manifest"]).unlink()
            best = {"height": achieved, "manifest": str(manifest), "found_s": finished, "probe": index}
            trace.append({"seconds": round(finished, 3), "height": achieved})
        else:
            if manifest.exists():
                manifest.unlink()
            if best is None:
                if args.grow_probe_until_fit:
                    probe = min(probe * 2.0, args.budget)
                else:
                    target *= 1.5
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
        writer = csv.DictWriter(f, fieldnames=["seconds", "height"])
        writer.writeheader()
        writer.writerows(trace)
    if best is not None:
        shutil.copy(best["manifest"], out / "best_manifest.json")
    shutil.rmtree(work, ignore_errors=True)
    summary = {"solver": "packer", "mode": "strip", "instance": args.instance, "seed": args.seed, "budget_s": args.budget,
               "gap": args.gap, "algorithm": args.algorithm, "width": width, "length": length, "items": len(items),
               "total_volume": total_volume, "volume_lower_bound_height": lower, "initial_height": initial,
               "elapsed_s": time.monotonic() - start, "probes": len(rows),
               "successful_probes": sum(r["success"] for r in rows),
               "overhead_s_estimate": overhead,
               "search_s_total": sum(r["search_seconds"] or 0 for r in rows),
               "best_height": best["height"] if best else None, "best_found_s": best["found_s"] if best else None,
               "best_probe": best["probe"] if best else None,
               "density": total_volume / (width * length * best["height"]) if best else None,
               "settings": vars(args), "packer_version": subprocess.run(["packer", "--version"], capture_output=True, text=True).stdout.strip()}
    write_json(out / "summary.json", summary)
    print(json.dumps({k: summary[k] for k in ("instance", "seed", "best_height", "density", "probes", "elapsed_s")}))


if __name__ == "__main__":
    main()
