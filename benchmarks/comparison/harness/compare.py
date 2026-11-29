import argparse
import csv
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(spec):
    suite, solver = spec.rsplit("/", 1)
    runs = {}
    with open(ROOT / "results" / suite / "evaluated.csv", newline="") as f:
        for row in csv.DictReader(f):
            if row["solver"] == solver:
                runs.setdefault(row["instance"], []).append(row)
    return runs


def stats(rows):
    heights = [float(r["height"]) for r in rows if r["valid"] == "True" and r["height"]]
    return {"runs": len(rows), "valid": len(heights), "best": min(heights) if heights else None,
            "mean": sum(heights) / len(heights) if heights else None}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", help="suite/solver, e.g. strip/packer-tuned")
    parser.add_argument("candidate", help="suite/solver, e.g. dev/packer")
    args = parser.parse_args()
    base, cand = load(args.baseline), load(args.candidate)
    print(f"{'instance':24} {'base best':>10} {'cand best':>10} {'change':>8} {'base mean':>10} {'cand mean':>10} {'change':>8}  valid")
    best_ratios, mean_ratios = [], []
    for inst in sorted(set(base) & set(cand)):
        b, c = stats(base[inst]), stats(cand[inst])
        cells = []
        for key, ratios in (("best", best_ratios), ("mean", mean_ratios)):
            if b[key] and c[key]:
                ratios.append(c[key] / b[key])
                cells.append(f"{b[key]:10.3f} {c[key]:10.3f} {100 * (c[key] / b[key] - 1):+7.1f}%")
            else:
                cells.append(f"{b[key] or 0:10.3f} {c[key] or 0:10.3f} {'n/a':>8}")
        print(f"{inst:24} {cells[0]} {cells[1]}  {b['valid']}/{b['runs']} -> {c['valid']}/{c['runs']}")
    for label, ratios in (("best", best_ratios), ("mean", mean_ratios)):
        if ratios:
            gm = math.exp(sum(math.log(r) for r in ratios) / len(ratios))
            print(f"geometric mean, {label}: {100 * (gm - 1):+.1f}% over {len(ratios)} instances (negative = candidate lower)")


if __name__ == "__main__":
    main()
