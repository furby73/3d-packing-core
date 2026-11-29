import argparse
import os
import subprocess
from pathlib import Path

from common import load_instance, manifest_matrices, transformed_bounds, write_json
from strip_packer import run_probe


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--instance", required=True)
    parser.add_argument("--data-root", default="/data")
    parser.add_argument("--height", type=float, required=True)
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--gap", type=float, default=0.0)
    parser.add_argument("--algorithm", default="anneal")
    parser.add_argument("--kill-grace", type=float, default=30.0)
    args = parser.parse_args()

    out = Path(args.out)
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    instance, items = load_instance(args.instance, args.data_root)
    width = float(instance["container"]["size-x"])
    length = float(instance["container"]["size-y"])
    code, stderr, wall, data, manifest = run_probe(args, items, width, length, args.height, args.seconds, args.seed, work, 0)
    success = data is not None and data["bin_count"] == 1
    achieved = None
    if success:
        paths, matrices = manifest_matrices(data)
        achieved = float(transformed_bounds(paths, matrices)[1][2])
        manifest.replace(out / "manifest.json")
    elif manifest.exists():
        manifest.unlink()
    work.rmdir()
    write_json(out / "summary.json", {
        "instance": args.instance, "target_height": args.height, "seconds": args.seconds, "seed": args.seed, "gap": args.gap,
        "exit": code, "success": success, "achieved_height": achieved, "wall_s": wall,
        "search_seconds": data["search_seconds"] if data else None, "baseline_seconds": data["baseline_seconds"] if data else None,
        "preparation_seconds": data["preparation_seconds"] if data else None, "iterations": data["iterations"] if data else None,
        "restarts": data.get("restarts") if data else None, "bin_count": data["bin_count"] if data else None,
        "stderr": stderr.strip()[-500:] if code != 0 else "", "items": len(items),
        "tuning_env": {k: v for k, v in os.environ.items() if k.startswith("PACKER_")},
        "packer_version": subprocess.run(["packer", "--version"], capture_output=True, text=True).stdout.strip()})


if __name__ == "__main__":
    main()
