import argparse
import json
import subprocess
import time
from itertools import groupby
from pathlib import Path

from common import load_instance, mesh_volume, write_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--instance", required=True)
    parser.add_argument("--data-root", default="/data")
    parser.add_argument("--budget", type=float, required=True)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    out = Path(args.out)
    instance, items = load_instance(args.instance, args.data_root)
    cmd = ["pack3dcli", "-t", f"{args.budget:g}", "-seed", str(args.seed), "-o", str(out / "result.json"),
           "-trace", str(out / "trace.csv")]
    for path, group in groupby(items):
        cmd += [str(len(list(group))), path]
    started = time.monotonic()
    code = subprocess.run(cmd, stdout=subprocess.DEVNULL).returncode
    elapsed = time.monotonic() - started
    result = json.loads((out / "result.json").read_text())
    total_volume = sum(mesh_volume(p) for p in items)
    summary = {"solver": "pack3d", "mode": "box", "instance": args.instance, "seed": args.seed, "budget_s": args.budget,
               "items": len(items), "total_volume": total_volume, "exit": code, "elapsed_s": elapsed,
               "box_volume": result["box_volume"], "box_density": total_volume / result["box_volume"] if result["box_volume"] else None,
               "best_found_s": result["best_found_seconds"], "completed_pack_runs": result["completed_pack_runs"],
               "improvements": result["improvements"], "preparation_s": result["preparation_seconds"], "command": cmd}
    write_json(out / "summary.json", summary)
    print(json.dumps({k: summary[k] for k in ("instance", "seed", "box_volume", "box_density", "elapsed_s")}))
    raise SystemExit(code)


if __name__ == "__main__":
    main()
