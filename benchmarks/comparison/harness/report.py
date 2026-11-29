import argparse
import csv
import json
import math
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "normalized"
PUBLISHED = ROOT / "third_party" / "sparrow-3d" / "solutions"
ORDER = ["packer", "packer-box", "sparrow", "packer-tuned", "packer-par4", "packer-long", "packer-constructive", "preform", "pack3d",
         "sparrow-fixed"]
COLORS = {"packer": "#2a78d6", "packer-box": "#2a78d6", "sparrow": "#eb6834", "packer-tuned": "#1baf7a", "packer-par4": "#eda100",
          "packer-long": "#e87ba4", "packer-constructive": "#008300", "preform": "#6250d6", "pack3d": "#e34948", "sparrow-fixed": "#898781"}
LABELS = {"packer": "packer (1 core)", "packer-box": "packer (1 core)", "sparrow": "sparrow-3d (4 threads)",
          "packer-tuned": "packer, T0 0.15 (1 core)", "packer-par4": "packer, T0 0.15 (4 cores)", "packer-long": "packer, T0 0.15, 60 min",
          "packer-constructive": "packer constructive (1 core)", "preform": "PreForm", "pack3d": "pack3d (1 core)"}
SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"
BASELINES = ("release", "default")

plt.rcParams.update({"figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
                     "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "text.color": INK, "xtick.color": MUTED,
                     "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False, "grid.color": GRID,
                     "grid.linewidth": 0.6, "legend.frameon": False, "font.size": 9})


def ordered(solvers):
    return sorted(solvers, key=lambda s: ORDER.index(s) if s in ORDER else len(ORDER))


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def catalog():
    return {i["name"]: i for i in json.loads((DATA / "catalog.json").read_text())["instances"]}


def published_sparrow():
    out = {}
    names = {i["source"]: i["name"] for i in catalog().values() if "source" in i}
    for kind, file in (("fixed", "fixed/benchmark_results_Fixed_Apple_M5.csv"), ("discrete", "discrete/benchmark_results_Discrete_Apple_M5.csv")):
        rows = list(csv.reader(open(PUBLISHED / file), delimiter=";"))
        header = rows[0]
        for r in rows[1:]:
            name = names.get(r[0])
            if name is None:
                continue
            rot = r[1] if kind == "discrete" else "0"
            h5 = float(r[header.index("Best height 05 minutes")].replace(",", "."))
            h10 = float(r[header.index("Best height 10 minutes")].replace(",", "."))
            out.setdefault((name, kind, rot), []).append((h5, h10))
    return out


def run_dir(r):
    return ROOT / "results" / r["suite"] / r["solver"] / r["instance"] / f"seed{r['seed']}"


def time_scale(path):
    job = path / "job.json"
    if job.exists():
        return float(json.loads(job.read_text()).get("speed_ratio") or 1.0)
    return 1.0


def trace(path):
    file = path / "trace.csv"
    if not file.exists():
        return []
    rows = read_csv(file)
    if not rows:
        return []
    key = "ms" if "ms" in rows[0] else "seconds"
    scale = (1000.0 if key == "ms" else 1.0) * time_scale(path)
    return [(float(r[key]) / scale, float(r["height"])) for r in rows]


def trace_value_at(path, seconds):
    values = [h for t, h in trace(path) if t <= seconds]
    return min(values) if values else None


def fmt(x, digits=2):
    return "—" if x is None else f"{x:.{digits}f}"


def stats(values):
    values = [v for v in values if v is not None]
    if not values:
        return None, None, None
    return min(values), statistics.mean(values), max(values)


def load_rows(suites):
    rows = []
    for suite in suites:
        path = ROOT / "results" / suite / "evaluated.csv"
        if path.exists():
            for r in read_csv(path):
                r["suite"] = suite
                rows.append(r)
    return rows


def valid_heights(rows, name, solver):
    return [float(r["height"]) for r in rows if r["instance"] == name and r["solver"] == solver and r["valid"] == "True" and r["height"]]


def strip_report(suites, title, checkpoints):
    specs = catalog()
    rows = load_rows(suites)
    solvers = ordered({r["solver"] for r in rows})
    instances = [n for n in specs if any(r["instance"] == n for r in rows)]
    lines = [f"## {title}", ""]
    if not rows:
        return lines, {}, rows
    lines += ["Best and mean height over seeds, and the density of the best layout (part volume / (W × L × height)). "
              "`valid` counts the runs whose final layout passed the independent check (§6 of `METHODOLOGY.md`).", ""]
    lines += ["| Instance | W×L | items | " + " | ".join(f"{LABELS.get(s, s)}: best / mean (density)" for s in solvers) + " | valid |",
              "|" + "---|" * (4 + len(solvers))]
    summary = {}
    for name in instances:
        spec = specs[name]
        cells, valid = [], []
        for s in solvers:
            rs = [r for r in rows if r["instance"] == name and r["solver"] == s]
            lo, mean, hi = stats(valid_heights(rows, name, s))
            dens = spec["total_volume"] / (spec["width"] * spec["length"] * lo) if lo else None
            valid.append(f"{sum(r['valid'] == 'True' for r in rs)}/{len(rs)}")
            summary.setdefault(name, {})[s] = {"best": lo, "mean": mean, "worst": hi, "density_best": dens, "runs": len(rs)}
            cells.append(f"{fmt(lo)} / {fmt(mean)} ({fmt(dens * 100 if dens else None, 1)}%)")
        lines.append(f"| {name} | {spec['width']:g}×{spec['length']:g} | {spec['items']} | " + " | ".join(cells) + f" | {' '.join(valid)} |")
    lines.append("")
    if checkpoints:
        lines += ["### Best height reached by time (mean over valid seeds)", ""]
        lines += ["| Instance | " + " | ".join(f"{s} @{c}s" for s in solvers for c in checkpoints) + " |",
                  "|---|" + "---|" * (len(solvers) * len(checkpoints))]
        for name in instances:
            cells = []
            for s in solvers:
                for c in checkpoints:
                    vals = [trace_value_at(run_dir(r), c) for r in rows if r["instance"] == name and r["solver"] == s and r["valid"] == "True"]
                    cells.append(fmt(stats(vals)[1]))
            lines.append(f"| {name} | " + " | ".join(cells) + " |")
        lines.append("")
    return lines, summary, rows


def relative_table(summary, reference="sparrow"):
    solvers = ordered({s for per in summary.values() for s in per if s != reference})
    if not solvers or not any(reference in per for per in summary.values()):
        return []
    lines = ["### How much taller than sparrow-3d (best height / sparrow-3d best height − 1)", "",
             "| Instance | " + " | ".join(LABELS.get(s, s) for s in solvers) + " |", "|---|" + "---|" * len(solvers)]
    logs = {s: [] for s in solvers}
    for name, per in summary.items():
        ref = per.get(reference, {}).get("best")
        cells = []
        for s in solvers:
            best = per.get(s, {}).get("best")
            if ref and best:
                logs[s].append(math.log(best / ref))
                cells.append(f"{(best / ref - 1) * 100:+.0f}%")
            else:
                cells.append("—")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    lines.append("| **geometric mean** | " + " | ".join(
        f"**{(math.exp(statistics.mean(v)) - 1) * 100:+.0f}%**" if v else "—" for v in logs.values()) + " |")
    lines.append("")
    return lines


def bar_chart(summary, solvers, path, ylabel, key="density_best"):
    names = list(summary)
    solvers = ordered(solvers)
    fig, ax = plt.subplots(figsize=(max(8, len(names) * 0.9), 4.5))
    width = 0.8 / max(1, len(solvers))
    for k, s in enumerate(solvers):
        vals = [(summary[n].get(s, {}).get(key) or 0) * 100 for n in names]
        ax.bar([i + k * width for i in range(len(names))], vals, width, label=LABELS.get(s, s), color=COLORS.get(s),
               edgecolor=SURFACE, linewidth=1.0)
    ax.set_xticks([i + width * (len(solvers) - 1) / 2 for i in range(len(names))])
    ax.set_xticklabels(names, rotation=45, ha="right", fontsize=8, color=INK2)
    ax.set_ylabel(ylabel)
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    ax.legend(loc="upper left", bbox_to_anchor=(1.0, 1.0), fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def anytime_chart(rows, instances, solvers, path, ylabel="height"):
    solvers = ordered(solvers)
    cols = min(4, len(instances))
    nrows = (len(instances) + cols - 1) // cols
    fig, axes = plt.subplots(nrows, cols, figsize=(4 * cols, 3 * nrows), squeeze=False)
    for ax, name in zip(axes.flat, instances):
        finals = []
        for s in solvers:
            first = True
            for r in rows:
                if r["instance"] != name or r["solver"] != s:
                    continue
                points = trace(run_dir(r))
                if not points:
                    continue
                end = max(points[-1][0], float(r.get("budget_s") or 0))
                points = points + [(end, points[-1][1])]
                finals.append(points[-1][1])
                ax.step([t for t, _ in points], [h for _, h in points], where="post", color=COLORS.get(s), alpha=0.8,
                        linewidth=1.5, label=LABELS.get(s, s) if first else None)
                first = False
        if finals:
            ax.set_ylim(min(finals) * 0.95, min(finals) * 1.8)
        ax.set_title(name, fontsize=8, color=INK)
        ax.set_xscale("log")
        ax.tick_params(labelsize=7)
        ax.set_ylabel(ylabel, fontsize=7)
        ax.set_xlabel("seconds (local)", fontsize=7)
        ax.grid()
    for ax in list(axes.flat)[len(instances):]:
        ax.axis("off")
    handles = {}
    for ax in axes.flat:
        for h, l in zip(*ax.get_legend_handles_labels()):
            handles.setdefault(l, h)
    fig.legend(list(handles.values()), list(handles), loc="lower center", ncol=min(5, max(1, len(handles))), fontsize=8)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(path, dpi=110)
    plt.close(fig)


def tuning_section(out):
    rounds = []
    for k in (1, 2, 3):
        path = ROOT / "results" / "tune" / f"round{k}" / "screen.csv"
        if path.exists():
            rounds.append((k, read_csv(path)))
    if not rounds:
        return []
    instances = [c.replace(" fits/trials", "") for c in rounds[0][1][0] if c.endswith(" fits/trials")]
    lines = ["## Annealing schedule screen", "",
             "How often one packer run fits the target height (1.02 × packer's best 10-minute height) within 90 s. "
             "Score = success rate averaged over the five instances. `release` is the published binary, `default` the "
             "tunable build at the release values; every other row changes the listed knob(s) from `default`. "
             "Setup and reading in `METHODOLOGY.md` §7.1; rounds 2 and 3 use fresh seeds.", ""]
    for k, rows in rounds:
        lines += [f"### Round {k}", "",
                  "| Setting | T0 | T_END | phase per item | score | " + " | ".join(instances) + " | mean time to fit |",
                  "|---|---|---|---|---|" + "---|" * len(instances) + "---|"]
        for r in rows:
            env = json.loads(r["env"]) if r["env"] not in ("", "null") else None
            knobs = [f"{env[k]:g}" for k in ("PACKER_T0", "PACKER_T_END", "PACKER_PHASE_PER_ITEM")] if env else ["0.5", "0.001", "500"]
            mean = f"{float(r['mean_time_to_fit']):.0f} s" if r["mean_time_to_fit"] else "—"
            lines.append(f"| {r['config']} | " + " | ".join(knobs) + f" | {float(r['score']):.2f} | "
                         + " | ".join(r[f"{i} fits/trials"] or "—" for i in instances) + f" | {mean} |")
        lines.append("")
    fig, axes = plt.subplots(1, len(rounds), figsize=(4.6 * len(rounds), 3.6), squeeze=False)
    for ax, (k, rows) in zip(axes.flat, rounds):
        rows = list(reversed(rows))
        scores = [float(r["score"]) for r in rows]
        colors = [MUTED if r["config"] in BASELINES else COLORS["packer"] for r in rows]
        ax.barh(range(len(rows)), scores, color=colors, edgecolor=SURFACE, linewidth=1.0, height=0.7)
        for y, v in enumerate(scores):
            ax.text(v + 0.01, y, f"{v:.2f}", va="center", fontsize=7, color=INK2)
        ax.set_yticks(range(len(rows)))
        ax.set_yticklabels([r["config"] for r in rows], fontsize=7, color=INK2)
        ax.set_xlim(0, 1)
        ax.set_xlabel("score (share of runs that fit)")
        ax.set_title(f"Round {k}", fontsize=9)
        ax.grid(axis="x")
        ax.set_axisbelow(True)
    fig.suptitle("Annealing settings: grey = release schedule, blue = changed", fontsize=9, color=INK2)
    fig.tight_layout()
    fig.savefig(out / "tune-screen.png", dpi=130)
    plt.close(fig)
    lines += ["![schedule screen](tune-screen.png)", ""]
    return lines


def long_section(out, strip_rows):
    long_rows = load_rows(["strip-long"])
    if not long_rows:
        return []
    names = [n for n in catalog() if any(r["instance"] == n for r in long_rows)]
    lines = ["## Sixty-minute runs", "",
             "packer with the selected schedule (`T0` 0.15) for 60 minutes, two seeds per instance, on Kaggle with the budget "
             "scaled by the measured speed ratio (1.1) and times reported in local-equivalent minutes (§7.4–7.5). The 10-minute "
             "columns come from the strip suite on the local machine. Heights at 10 and 30 minutes are read from the 60-minute "
             "trace; those runs use 120 s probes from the start, so they are not 10-minute runs.", "",
             "| Instance | sparrow-3d 10 min best | packer 10 min best | packer T0 0.15 10 min best | packer 4 cores 10 min best "
             "| 60-min run @10 / @30 / @60 min (mean) | 60-min run best | best 60 min / sparrow-3d best |",
             "|---|---|---|---|---|---|---|---|"]
    for name in names:
        def best(solver):
            return stats(valid_heights(strip_rows, name, solver))[0]
        runs = [r for r in long_rows if r["instance"] == name and r["solver"] == "packer-long" and r["valid"] == "True"]
        at = [fmt(stats([trace_value_at(run_dir(r), m * 60) for r in runs])[1]) for m in (10, 30, 60)]
        lo = stats([float(r["height"]) for r in runs])[0]
        ref = best("sparrow")
        rel = f"{(lo / ref - 1) * 100:+.0f}%" if lo and ref else "—"
        lines.append(f"| {name} | {fmt(ref)} | {fmt(best('packer'))} | {fmt(best('packer-tuned'))} | {fmt(best('packer-par4'))} | "
                     f"{' / '.join(at)} | {fmt(lo)} | {rel} |")
    lines.append("")
    anytime_chart(long_rows + [r for r in strip_rows if r["instance"] in names and r["solver"] in ("sparrow", "packer-tuned")],
                  names, {"packer-long", "sparrow", "packer-tuned"}, out / "long-anytime.png")
    lines += ["![sixty-minute runs](long-anytime.png)", ""]
    return lines


def layouts(suite, out):
    folder = out / "layouts" / suite
    if not folder.exists():
        return []
    specs = list(catalog())
    images = sorted(folder.glob("*.png"), key=lambda p: specs.index(p.stem) if p.stem in specs else len(specs))
    if not images:
        return []
    lines = ["### Layouts", "", "The best valid layout of each solver, at the same scale within an instance. Top: perspective "
             "view. Bottom: front view along Y. Images from `harness/render.py`.", ""]
    for image in images:
        lines += [f"![{suite} {image.stem}](layouts/{suite}/{image.name})", ""]
    return lines


def box_section(out):
    path = ROOT / "results" / "box" / "evaluated.csv"
    if not path.exists():
        return []
    rows = read_csv(path)
    specs = catalog()
    solvers = ordered({r["solver"] for r in rows})
    names = [n for n in specs if any(r["instance"] == n for r in rows)]
    lines = ["## Box suite (smallest bounding box)", "",
             "| Instance | items | " + " | ".join(f"{LABELS.get(s, s)}: best / mean box volume (density)" for s in solvers) + " | valid |",
             "|---|---|" + "---|" * (len(solvers) + 1)]
    summary = {}
    for name in names:
        cells, valid = [], []
        for s in solvers:
            rs = [r for r in rows if r["instance"] == name and r["solver"] == s]
            lo, mean, _ = stats([float(r["box_volume"]) for r in rs if r["valid"] == "True"])
            dens = specs[name]["total_volume"] / lo if lo else None
            valid.append(f"{sum(r['valid'] == 'True' for r in rs)}/{len(rs)}")
            summary.setdefault(name, {})[s] = {"density_best": dens}
            cells.append(f"{fmt(lo, 1)} / {fmt(mean, 1)} ({fmt(dens * 100 if dens else None, 1)}%)")
        lines.append(f"| {name} | {specs[name]['items']} | " + " | ".join(cells) + f" | {' '.join(valid)} |")
    lines.append("")
    bar_chart(summary, solvers, out / "box-density.png", "best box density (%)")
    return lines + ["![box density](box-density.png)", ""] + layouts("box", out)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "results" / "report"))
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    lines = ["# Results", "", "How every number was produced: `METHODOLOGY.md`. Exact commands: `results/COMMANDS.md`. "
             "Problems found along the way: `FINDINGS.md`.", ""]
    strip_lines, strip_summary, strip_rows = strip_report(["strip"], "Strip suite (ESICUP, fixed footprint, lowest height)", [60, 300, 600])
    if strip_summary:
        strip_lines += relative_table(strip_summary)
        published = published_sparrow()
        specs = catalog()
        strip_lines += ["### Published sparrow-3d (Apple M5, 15 seeds, best / mean at 10 min) and literature", "",
                        "| Instance | literature fixed | sparrow fixed (pub.) | literature rot. | sparrow rot. (pub.) |", "|---|---|---|---|---|"]
        for name in strip_summary:
            spec = specs[name]
            pf = stats([h10 for _, h10 in published.get((name, "fixed", "0"), [])])
            pr = stats([h10 for _, h10 in published.get((name, "discrete", str(spec.get("rotations"))), [])])
            strip_lines.append(f"| {name} | {fmt(spec.get('lit_fixed'))} | {fmt(pf[0])} / {fmt(pf[1])} | {fmt(spec.get('lit_rotation'))} | {fmt(pr[0])} / {fmt(pr[1])} |")
        strip_lines.append("")
        solvers = {r["solver"] for r in strip_rows}
        bar_chart(strip_summary, solvers, out / "strip-density.png", "best strip density (%)")
        anytime_chart(strip_rows, list(strip_summary), solvers, out / "strip-anytime.png")
        strip_lines += ["![strip density](strip-density.png)", "", "![strip anytime](strip-anytime.png)", ""]
        strip_lines += layouts("strip", out)
    sections = strip_lines
    sections += tuning_section(out)
    sections += long_section(out, strip_rows)
    pl, ps, _ = strip_report(["strip-growprobe"], "Engine rerun (probes grow until the first fit)", [])
    if ps:
        sections += pl
    for suite, title in (("print-gap0", "Print suite, gap 0"), ("print-gap2", "Print suite, 2 mm spacing")):
        pl, ps, pr = strip_report([suite], title, [10, 60, 600])
        if ps:
            bar_chart(ps, {r["solver"] for r in pr}, out / f"{suite}-density.png", "best strip density (%)")
            sections += pl + [f"![{suite}]({suite}-density.png)", ""] + layouts(suite, out)
    sections += box_section(out)
    (out / "RESULTS.md").write_text("\n".join(lines + sections) + "\n", newline="\n", encoding="utf-8")
    print(f"wrote {out / 'RESULTS.md'}")


if __name__ == "__main__":
    main()
