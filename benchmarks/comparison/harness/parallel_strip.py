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


def launch(args, items, width, length, height, seconds, seed, work, index):
    manifest = work / f"probe-{index:04d}.json"
    transforms = work / f"probe-{index:04d}.txt"
    err = work / f"probe-{index:04d}.err"
    cmd = ["packer", "-w", repr(width), "-l", repr(length), "-H", repr(height), "-g", repr(args.gap),
           "-t", f"{seconds:.3f}", "--algorithm", args.algorithm, "--seed", str(seed),
           "-m", str(transforms), "--manifest", str(manifest)] + items
    handle = open(err, "w")
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=handle, text=True)
    return {"proc": proc, "handle": handle, "manifest": manifest, "transforms": transforms, "err": err,
            "started": time.monotonic(), "seconds": seconds, "seed": seed, "index": index, "target": height}


def collect(probe, killed):
    proc = probe["proc"]
    if killed:
        proc.kill()
    code = proc.wait()
    probe["handle"].close()
    wall = time.monotonic() - probe["started"]
    data = None
    if killed:
        code = killed
    elif code == 0 and probe["manifest"].exists():
        data = json.loads(probe["manifest"].read_text())
    stderr = probe["err"].read_text(errors="replace")[-2000:] if code != 0 else ""
    for path in (probe["transforms"], probe["err"]):
        if path.exists():
            path.unlink()
    return code, stderr, wall, data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--instance", required=True)
    parser.add_argument("--data-root", default="/data")
    parser.add_argument("--budget", type=float, required=True)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--gap", type=float, default=0.0)
    parser.add_argument("--algorithm", default="anneal")
    parser.add_argument("--initial-step", type=float, default=0.05)
    parser.add_argument("--min-step", type=float, default=0.002)
    parser.add_argument("--reset-step", type=float, default=0.02)
    parser.add_argument("--probe-fraction", type=float, default=0.15)
    parser.add_argument("--min-probe", type=float, default=5.0)
    parser.add_argument("--max-probe", type=float, default=120.0)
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
    first_probe = min(max(args.budget * args.probe_fraction, args.min_probe), args.max_probe)
    workers = max(1, args.workers)
    lanes = []
    for k in range(workers):
        spread = 1.0 if workers == 1 else 0.5 + k / (workers - 1)
        lanes.append({"step": args.initial_step * spread, "probe": first_probe, "target": initial})
    running = [None] * workers
    overhead = 1.0
    best = None
    rows, trace = [], []
    index = 0

    def next_target(k):
        if best is None:
            return lanes[k]["target"]
        return max(lower, best["height"] * (1.0 - lanes[k]["step"]))

    while True:
        elapsed = time.monotonic() - start
        available = args.budget - elapsed - overhead
        for k in range(workers):
            if running[k] is None and available >= 0.5:
                seconds = min(lanes[k]["probe"], available)
                probe = launch(args, items, width, length, next_target(k), seconds, args.seed * 100000 + index, work, index)
                probe["slot"] = k
                probe["start_s"] = elapsed
                probe["step"] = lanes[k]["step"]
                probe["probe_s"] = lanes[k]["probe"]
                running[k] = probe
                index += 1
        if all(p is None for p in running):
            break
        finished = []
        for k, probe in enumerate(running):
            if probe is None:
                continue
            if probe["proc"].poll() is not None:
                finished.append((k, None))
            elif time.monotonic() - probe["started"] > probe["seconds"] + args.kill_grace:
                finished.append((k, "timeout"))
        if not finished:
            time.sleep(0.05)
            continue
        for k, killed in finished:
            probe = running[k]
            if probe is None:
                continue
            running[k] = None
            code, stderr, wall, data = collect(probe, killed)
            success = data is not None and data["bin_count"] == 1
            achieved = None
            if data is not None:
                overhead = max(overhead, wall - data["search_seconds"])
            if success:
                paths, matrices = manifest_matrices(data)
                lo, hi = transformed_bounds(paths, matrices)
                achieved = float(hi[2])
            improved = success and (best is None or achieved < best["height"])
            end = time.monotonic() - start
            rows.append({"probe": probe["index"], "slot": k, "start_s": round(probe["start_s"], 3), "end_s": round(end, 3),
                         "target_height": probe["target"], "budget_s": round(probe["seconds"], 3), "wall_s": round(wall, 3),
                         "exit": code, "bin_count": data["bin_count"] if data else None,
                         "baseline_bin_count": data["baseline_bin_count"] if data else None,
                         "search_seconds": data["search_seconds"] if data else None,
                         "preparation_seconds": data["preparation_seconds"] if data else None,
                         "iterations": data["iterations"] if data else None,
                         "restarts": data.get("restarts") if data else None,
                         "achieved_height": achieved, "success": success, "improved": improved, "seed": probe["seed"],
                         "step": probe["step"], "probe_s": probe["probe_s"],
                         "stderr": stderr.strip().replace("\n", " | ") if code not in (0, "superseded") else ""})
            if improved:
                if best is not None and Path(best["manifest"]).exists():
                    Path(best["manifest"]).unlink()
                best = {"height": achieved, "manifest": str(probe["manifest"]), "found_s": end, "probe": probe["index"], "slot": k}
                trace.append({"seconds": round(end, 3), "height": achieved})
                for j, other in enumerate(running):
                    if other is not None and other["target"] > best["height"] and other["proc"].poll() is None:
                        running[j] = None
                        ocode, _, owall, _ = collect(other, "superseded")
                        rows.append({"probe": other["index"], "slot": j, "start_s": round(other["start_s"], 3),
                                     "end_s": round(time.monotonic() - start, 3), "target_height": other["target"],
                                     "budget_s": round(other["seconds"], 3), "wall_s": round(owall, 3), "exit": ocode,
                                     "success": False, "improved": False, "seed": other["seed"], "step": other["step"],
                                     "probe_s": other["probe_s"]})
                        if other["manifest"].exists():
                            other["manifest"].unlink()
                continue
            if probe["manifest"].exists():
                probe["manifest"].unlink()
            lane = lanes[k]
            if best is None:
                if args.grow_probe_until_fit:
                    lane["probe"] = min(lane["probe"] * 2.0, args.budget)
                else:
                    lane["target"] *= 1.5
            else:
                lane["step"] /= 2.0
                if lane["step"] < args.min_step:
                    lane["step"] = args.reset_step
                    lane["probe"] = min(lane["probe"] * 2.0, args.max_probe * 4.0)

    rows.sort(key=lambda r: r["probe"])
    fields = list(dict.fromkeys(key for r in rows for key in r)) if rows else ["probe"]
    with open(out / "probes.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    with open(out / "trace.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["seconds", "height"])
        writer.writeheader()
        writer.writerows(trace)
    if best is not None:
        shutil.copy(best["manifest"], out / "best_manifest.json")
    shutil.rmtree(work, ignore_errors=True)
    tuning = {k: v for k, v in os.environ.items() if k.startswith("PACKER_")}
    summary = {"solver": "packer-par", "mode": "strip", "instance": args.instance, "seed": args.seed, "budget_s": args.budget,
               "workers": workers, "gap": args.gap, "algorithm": args.algorithm, "width": width, "length": length,
               "items": len(items), "total_volume": total_volume, "volume_lower_bound_height": lower, "initial_height": initial,
               "elapsed_s": time.monotonic() - start, "probes": len(rows),
               "successful_probes": sum(bool(r["success"]) for r in rows),
               "superseded_probes": sum(r["exit"] == "superseded" for r in rows),
               "probe_wall_s_total": sum(r["wall_s"] for r in rows), "overhead_s_estimate": overhead,
               "search_s_total": sum(r.get("search_seconds") or 0 for r in rows),
               "best_height": best["height"] if best else None, "best_found_s": best["found_s"] if best else None,
               "best_probe": best["probe"] if best else None, "best_slot": best["slot"] if best else None,
               "density": total_volume / (width * length * best["height"]) if best else None,
               "settings": vars(args), "tuning_env": tuning,
               "packer_version": subprocess.run(["packer", "--version"], capture_output=True, text=True).stdout.strip()}
    write_json(out / "summary.json", summary)
    print(json.dumps({k: summary[k] for k in ("instance", "seed", "best_height", "density", "probes", "elapsed_s")}))


if __name__ == "__main__":
    main()
